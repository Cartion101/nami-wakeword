# -*- coding: utf-8 -*-
"""TTS 后端：edge（默认）/ sapi / breeze / openai / volcano / azure / gptsovits / custom / off

所有后端统一：synthesize(text) -> 音频文件 -> play(path, volume)。
播放音量统一在客户端做（ffplay 不需要，直接用 soundfile 解码 + winsound）。
"""
import asyncio
import base64
import json
import os
import time
import urllib.parse
import urllib.request

import soundfile as sf

try:
    import winsound
except Exception:
    winsound = None

try:
    import pythoncom
    import win32com.client
except Exception:
    pythoncom = None
    win32com = None

# 设置窗口里用的音色表
EDGE_VOICES = [
    ("晓晓（女）", "zh-CN-XiaoxiaoNeural"),
    ("晓伊（女）", "zh-CN-XiaoyiNeural"),
    ("云希（男）", "zh-CN-YunxiNeural"),
    ("云健（男）", "zh-CN-YunjianNeural"),
    ("云扬（男·新闻）", "zh-CN-YunyangNeural"),
    ("晓北（东北话）", "zh-CN-liaoning-XiaobeiNeural"),
    ("晓妮（陕西话）", "zh-CN-shaanxi-XiaoniNeural"),
    ("七海（日）", "ja-JP-NanamiNeural"),
    ("Aria（英）", "en-US-AriaNeural"),
    ("Svetlana（俄）", "ru-RU-SvetlanaNeural"),
    ("Ava（多语种）", "en-US-AvaMultilingualNeural"),
]

BACKEND_LABELS = {
    "edge": "Edge TTS（免费在线）",
    "sapi": "Windows 系统语音",
    "breeze": "Breeze（自己的 key）",
    "openai": "OpenAI 兼容 TTS",
    "volcano": "火山引擎 TTS",
    "azure": "Azure 语音",
    "gptsovits": "GPT-SoVITS 本地",
    "custom": "自定义 HTTP",
    "off": "静音（不播报）",
}
BACKEND_ORDER = ["edge", "sapi", "breeze", "openai", "volcano", "azure", "gptsovits", "custom", "off"]


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


class TTS:
    def __init__(self, cfg, app_dir, logf=print):
        self.cfg = cfg or {}
        self.app_dir = app_dir
        self.log = logf
        t = self.cfg.get("tts") or {}
        self.backend = str(t.get("backend") or "edge").lower()
        self.volume = _clamp(int(t.get("volume", 80)), 0, 100)
        self.mute = bool(t.get("mute"))
        self.out_dir = os.path.join(app_dir, "voice_out")

    def _t(self):
        return self.cfg.get("tts") or {}

    def speak(self, text):
        if not text:
            return False
        if self.mute or self.backend == "off":
            self.log(f"播报（静音）：{text}")
            return True
        self.log(f"播报：{text}")
        try:
            if self.backend == "sapi":
                return self._sapi(text)
            path = self._synth(text)
            if not path or not os.path.exists(path):
                raise RuntimeError("没有生成音频")
            return self._play(path)
        except Exception as e:
            self.log(f"TTS 失败（{self.backend}）：{type(e).__name__}: {e}")
            try:
                return self._sapi(text)
            except Exception as e2:
                self.log(f"SAPI 兜底也失败：{type(e2).__name__}: {e2}")
                return False

    def _synth(self, text):
        fn = getattr(self, "_synth_" + self.backend, None)
        if fn is None:
            raise RuntimeError("未知后端 " + self.backend)
        return fn(text)

    def _tmp(self, ext):
        os.makedirs(self.out_dir, exist_ok=True)
        return os.path.join(self.out_dir, f"tts-{int(time.time() * 1000)}.{ext}")

    # ---------- 合成 ----------
    def _synth_edge(self, text):
        import edge_tts
        voice = (self._t().get("edge") or {}).get("voice") or "zh-CN-XiaoxiaoNeural"
        out = self._tmp("mp3")
        asyncio.run(edge_tts.Communicate(text, voice).save(out))
        return out

    def _synth_breeze(self, text):
        t = self._t().get("breeze") or {}
        key = str(t.get("api_key") or "").strip()
        voice = str(t.get("voice") or "").strip()
        if not key or not voice:
            raise RuntimeError("Breeze 没配置 api_key / voice")
        body = json.dumps({
            "text": text, "model_id": "breeze-tts-2", "language_code": "zh",
            "voice_settings": {"stability": 0.30, "style": 0.70},
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.breeze.blue/v1/text-to-speech/" + voice, data=body, method="POST",
            headers={"xi-api-key": key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        out = self._tmp("mp3")
        with open(out, "wb") as f:
            f.write(data)
        return out

    def _synth_openai(self, text):
        t = self._t().get("openai") or {}
        base = str(t.get("base_url") or "https://api.openai.com").rstrip("/")
        body = json.dumps({
            "model": str(t.get("model") or "tts-1"),
            "input": text,
            "voice": str(t.get("voice") or "alloy"),
            "response_format": "wav",
        }).encode("utf-8")
        req = urllib.request.Request(
            base + "/v1/audio/speech", data=body, method="POST",
            headers={"Authorization": "Bearer " + str(t.get("api_key") or ""),
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        out = self._tmp("wav")
        with open(out, "wb") as f:
            f.write(data)
        return out

    def _synth_volcano(self, text):
        t = self._t().get("volcano") or {}
        if not t.get("appid") or not t.get("token"):
            raise RuntimeError("火山没配置 appid / token")
        body = json.dumps({
            "app": {"appid": t.get("appid"), "token": t.get("token"),
                    "cluster": t.get("cluster") or "volcano_tts"},
            "user": {"uid": "wakeword"},
            "audio": {"voice_type": t.get("voice") or "BV700_streaming",
                      "encoding": "mp3", "speed_ratio": 1.0},
            "request": {"reqid": str(int(time.time() * 1000)), "text": text, "operation": "query"},
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://openspeech.bytedance.com/api/v1/tts", data=body, method="POST",
            headers={"Authorization": "Bearer;" + str(t.get("token")),
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.loads(r.read())
        data = base64.b64decode(res.get("data") or "")
        if not data:
            raise RuntimeError("火山返回无音频：" + str(res.get("message")))
        out = self._tmp("mp3")
        with open(out, "wb") as f:
            f.write(data)
        return out

    def _synth_azure(self, text):
        t = self._t().get("azure") or {}
        region = str(t.get("region") or "").strip()
        key = str(t.get("key") or "").strip()
        if not region or not key:
            raise RuntimeError("Azure 没配置 region / key")
        voice = str(t.get("voice") or "zh-CN-XiaoxiaoNeural")
        escaped = (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="zh-CN">'
                f'<voice name="{voice}">{escaped}</voice></speak>')
        req = urllib.request.Request(
            f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
            data=ssml.encode("utf-8"), method="POST",
            headers={"Ocp-Apim-Subscription-Key": key,
                     "Content-Type": "application/ssml+xml",
                     "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        out = self._tmp("mp3")
        with open(out, "wb") as f:
            f.write(data)
        return out

    def _synth_gptsovits(self, text):
        t = self._t().get("gptsovits") or {}
        base = str(t.get("url") or "http://127.0.0.1:9880").rstrip("/")
        params = {
            "text": text,
            "text_lang": t.get("text_lang") or "zh",
            "ref_audio_path": t.get("ref_audio") or "",
            "prompt_text": t.get("prompt_text") or "",
            "prompt_lang": t.get("prompt_lang") or "zh",
            "media_type": "wav",
        }
        url = base + "/tts?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read()
        out = self._tmp("wav")
        with open(out, "wb") as f:
            f.write(data)
        return out

    def _synth_custom(self, text):
        t = self._t().get("custom") or {}
        url = str(t.get("url") or "").strip()
        if not url:
            raise RuntimeError("自定义 HTTP 没配置 url")
        method = str(t.get("method") or "POST").upper()
        headers = dict(t.get("headers") or {})
        body = str(t.get("body") or "").replace("{text}", text)
        req = urllib.request.Request(
            url, data=body.encode("utf-8") if body else None, method=method, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
        rtype = str(t.get("response") or "audio").lower()
        if rtype == "json_base64":
            j = json.loads(raw)
            data = base64.b64decode(str(j.get(t.get("audio_path") or "data") or ""))
            ext = "wav"
        elif rtype == "json_url":
            j = json.loads(raw)
            audio_url = str(j.get(t.get("audio_path") or "url") or "")
            with urllib.request.urlopen(audio_url, timeout=60) as r2:
                data = r2.read()
            ext = "mp3"
        else:
            data = raw
            ext = "mp3"
        out = self._tmp(ext)
        with open(out, "wb") as f:
            f.write(data)
        return out

    # ---------- 播放 ----------
    def _play(self, path):
        data, sr = sf.read(path, dtype="float32", always_2d=False)
        try:
            os.remove(path)
        except OSError:
            pass
        if data.ndim > 1:
            data = data.mean(axis=1)
        vol = self.volume / 100.0
        if vol < 1.0:
            data = data * vol
        wav = self._tmp("wav")
        sf.write(wav, data, sr)
        try:
            if winsound is None:
                raise RuntimeError("winsound 不可用")
            winsound.PlaySound(wav, winsound.SND_FILENAME)
        finally:
            try:
                os.remove(wav)
            except OSError:
                pass
        return True

    def _sapi(self, text):
        if pythoncom is None or win32com is None:
            return False
        try:
            pythoncom.CoInitialize()
            v = win32com.client.Dispatch("SAPI.SpVoice")
            v.Volume = self.volume
            v.Rate = 2
            v.Speak(text)
            return True
        except Exception as e:
            self.log(f"SAPI 播报失败：{type(e).__name__}: {e}")
            return False
