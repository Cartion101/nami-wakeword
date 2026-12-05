# -*- coding: utf-8 -*-
"""
切歌助手（可分享版）
本地中文唤醒词 + 网易云媒体键；可随网易云音乐自动启停。

用法：
    切歌助手.exe                # 直接跑唤醒
    切歌助手.exe --watch        # 监听网易云，自动启停唤醒进程
    切歌助手.exe --list-devices # 看麦克风编号
配置：同目录 config.json（见 config.example.json）
唤醒词：config.json 的 wake_words，启动时自动转拼音生成关键词
"""
import argparse
import asyncio
import ctypes
import json
import os
import queue
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

import numpy as np
import sherpa_onnx
import soundfile as sf

try:
    from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager
except Exception:
    GlobalSystemMediaTransportControlsSessionManager = None

try:
    import pythoncom
    import win32com.client
except Exception:
    pythoncom = None
    win32com = None

try:
    import sounddevice as sd
except ImportError:
    sd = None

try:
    import psutil
except Exception:
    psutil = None

import keywords_builder
import tts

FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)
MODEL_DIR = os.path.join(RES_DIR, "models")
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
LOG_FILE = os.path.join(APP_DIR, "assistant.log")
DEFAULT_KEYWORDS = os.path.join(RES_DIR, "keywords.txt")
GEN_KEYWORDS = os.path.join(APP_DIR, "keywords.generated.txt")
LOCK_FILE = os.path.join(APP_DIR, "watch.lock")
CREATE_NO_WINDOW = 0x08000000

BREEZE_BASE = "https://api.breeze.blue/v1/text-to-speech/"

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002

ACTIONS = {
    "下一首": VK_MEDIA_NEXT_TRACK,
    "切歌": VK_MEDIA_NEXT_TRACK,
    "换一首": VK_MEDIA_NEXT_TRACK,
    "上一首": VK_MEDIA_PREV_TRACK,
    "暂停": VK_MEDIA_PLAY_PAUSE,
    "继续": VK_MEDIA_PLAY_PAUSE,
    "播放": VK_MEDIA_PLAY_PAUSE,
    "停一下": VK_MEDIA_PLAY_PAUSE,
    "继续放": VK_MEDIA_PLAY_PAUSE,
}


def log(msg):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}


def press_media_key(vk):
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


async def _read_track_async():
    if GlobalSystemMediaTransportControlsSessionManager is None:
        return None
    manager = await GlobalSystemMediaTransportControlsSessionManager.request_async()
    session = manager.get_current_session()
    if session is None:
        return None
    props = await session.try_get_media_properties_async()
    title = str(props.title or "").strip()
    artist = str(props.artist or "").strip()
    if not title:
        return None
    return {"title": title, "artist": artist}


def read_track():
    try:
        return asyncio.run(_read_track_async())
    except Exception as e:
        log(f"读取媒体信息失败：{type(e).__name__}: {e}")
        return None


def announce_switch(announcer, kind, before, timeout=4.0):
    deadline = time.time() + timeout
    after = None
    while time.time() < deadline:
        time.sleep(0.25)
        after = read_track()
        if after and (not before or after["title"] != before["title"] or after["artist"] != before["artist"]):
            break
    if not after:
        return
    if before and after["title"] == before["title"] and after["artist"] == before["artist"]:
        return
    prefix = "下一首" if kind == "next" else "上一首"
    line = f"{prefix}，{after['title']}"
    if after["artist"]:
        line += f"，{after['artist']}"
    announcer.speak(line)


def make_spotter(keywords_file, threshold=0.25, score=1.0):
    base = MODEL_DIR
    return sherpa_onnx.KeywordSpotter(
        tokens=os.path.join(base, "tokens.txt"),
        encoder=os.path.join(base, "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
        decoder=os.path.join(base, "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
        joiner=os.path.join(base, "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
        keywords_file=keywords_file,
        num_threads=2,
        provider="cpu",
        keywords_score=score,
        keywords_threshold=threshold,
    )


def handle_keyword(word, armed, action_window=5.0, announcer=None):
    if word in keywords_builder.WAKE_WORDS_ATTR or word in ("娜米", "小羽"):
        log(f"听到「{word}」，等命令")
        return time.time()
    if not armed or time.time() - armed > action_window:
        return armed
    vk = ACTIONS.get(word)
    if vk is None:
        log(f"未知命令：{word}")
        return armed
    log(f"执行：{word}")
    before = read_track() if vk in (VK_MEDIA_NEXT_TRACK, VK_MEDIA_PREV_TRACK) else None
    press_media_key(vk)
    time.sleep(0.4)
    if announcer and vk in (VK_MEDIA_NEXT_TRACK, VK_MEDIA_PREV_TRACK):
        kind = "next" if vk == VK_MEDIA_NEXT_TRACK else "prev"
        announce_switch(announcer, kind, before)
    return 0.0


def pick_keywords(cfg):
    """优先按 config 的 wake_words 生成；失败回退自带 keywords.txt。"""
    cfg = cfg or {}
    wake_words = cfg.get("wake_words") or []
    tokens_path = os.path.join(MODEL_DIR, "tokens.txt")
    if wake_words:
        ok, words = keywords_builder.build(wake_words, tokens_path, GEN_KEYWORDS)
        if ok:
            keywords_builder.WAKE_WORDS_ATTR = set(words)
            log(f"关键词已生成：唤醒词 {words}")
            return GEN_KEYWORDS
        log("唤醒词生成失败，回退默认 keywords.txt")
    if os.path.exists(DEFAULT_KEYWORDS):
        keywords_builder.WAKE_WORDS_ATTR = set()
        return DEFAULT_KEYWORDS
    return GEN_KEYWORDS


def list_devices():
    if sd is None:
        return "未安装 sounddevice"
    lines = ["索引 | 设备名 | 通道 | 采样率"]
    default = sd.default.device[0]
    for i, d in enumerate(sd.query_devices()):
        if d.get("max_input_channels", 0) > 0:
            mark = " *默认" if i == default else ""
            lines.append(f"{i:>3} | {d['name']} | {d['max_input_channels']}ch | {d['default_samplerate']:.0f}Hz{mark}")
    return "\n".join(lines)


def show_message(text, title="切歌助手"):
    if FROZEN:
        try:
            ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
            return
        except Exception:
            pass
    print(text)


def run(device, threshold, cfg):
    if sd is None:
        log("缺少 sounddevice：pip install sounddevice")
        return 1
    keywords_file = pick_keywords(cfg)
    if not keywords_file or not os.path.exists(keywords_file):
        log("没有可用的 keywords，请检查 config.json 的 wake_words")
        return 1
    announcer = tts.TTS(cfg, APP_DIR, log)
    spotter = make_spotter(keywords_file, threshold=threshold)
    audio_q = queue.Queue(maxsize=200)

    def callback(indata, frames, t, status):
        if status:
            log(f"音频状态：{status}")
        try:
            audio_q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    kwargs = dict(
        samplerate=16000, channels=1, dtype="int16",
        blocksize=1600, latency="low", callback=callback,
    )
    if device is not None:
        try:
            sd.query_devices(device)
        except Exception:
            log(f"麦克风设备 {device} 不存在，改用默认")
            device = None
    if device is not None:
        kwargs["device"] = device

    log(f"启动语音助手，设备={device if device is not None else '默认'}；说唤醒词")
    armed = 0.0
    stream = spotter.create_stream()
    try:
        with sd.InputStream(**kwargs):
            while True:
                chunk = audio_q.get()
                samples = chunk.astype(np.float32).reshape(-1) / 32768.0
                stream.accept_waveform(16000, samples)
                while spotter.is_ready(stream):
                    spotter.decode_stream(stream)
                    r = spotter.get_result(stream)
                    if not r:
                        continue
                    armed = handle_keyword(r, armed, announcer=announcer)
                    if r not in keywords_builder.WAKE_WORDS_ATTR and r not in ("娜米", "小羽"):
                        spotter.reset_stream(stream)
    except KeyboardInterrupt:
        log("退出")
        return 0
    except Exception as e:
        log(f"麦克风错误：{type(e).__name__}: {e}")
        log("用 --list-devices 看设备编号")
        return 1


def test_file(path, threshold=0.25, cfg=None):
    keywords_file = pick_keywords(cfg or {})
    samples, sr = sf.read(path, dtype="float32")
    if samples.ndim > 1:
        samples = samples[:, 0]
    if sr != 16000:
        n = int(len(samples) * 16000 / sr)
        idx = np.linspace(0, len(samples) - 1, n)
        samples = np.interp(idx, np.arange(len(samples)), samples).astype("float32")
    spotter = make_spotter(keywords_file, threshold=threshold)
    stream = spotter.create_stream()
    hits = []
    for i in range(0, len(samples), 1600):
        chunk = samples[i:i + 1600]
        stream.accept_waveform(16000, chunk)
        while spotter.is_ready(stream):
            spotter.decode_stream(stream)
            r = spotter.get_result(stream)
            if r:
                hits.append(r)
    log(f"测试结果：{hits}（只检测，不执行媒体键）")
    return hits


# ---------------- 随网易云启停 ----------------

def music_running(music_exe):
    if psutil is None:
        return False
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() == music_exe:
                return True
        except psutil.Error:
            continue
    return False


def assistant_procs():
    if psutil is None:
        return []
    exe = os.path.basename(sys.executable).lower()
    out = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if (p.info["name"] or "").lower() != exe:
                continue
            cmd = p.info["cmdline"] or []
        except psutil.Error:
            continue
        if "--assistant" in cmd:
            out.append(p)
    return out


def stop_assistant():
    procs = assistant_procs()
    if not procs:
        return
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(procs, timeout=3)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    log(f"已停止切歌助手（{len(procs)} 个进程）")


def assistant_argv():
    if FROZEN:
        return [sys.executable, "--assistant"]
    return [sys.executable, os.path.abspath(__file__), "--assistant"]


def start_assistant():
    subprocess.Popen(assistant_argv(), cwd=APP_DIR, creationflags=CREATE_NO_WINDOW)
    log("已启动切歌助手")


def other_watch():
    if not os.path.exists(LOCK_FILE) or psutil is None:
        return 0
    try:
        with open(LOCK_FILE, encoding="utf-8") as f:
            pid = int(f.read().strip())
    except Exception:
        return 0
    try:
        p = psutil.Process(pid)
        cmd = " ".join(p.cmdline() or [])
        exe = os.path.basename(sys.executable).lower()
        if (p.name() or "").lower() == exe and "--watch" in cmd:
            return pid
    except psutil.Error:
        return 0
    return 0


def watch(interval=3.0, cfg=None):
    if psutil is None:
        log("缺少 psutil：pip install psutil")
        return 1
    cfg = cfg or {}
    music_exe = str(cfg.get("music_exe") or "cloudmusic.exe").lower()
    other = other_watch()
    if other:
        log(f"已有监听进程 PID {other}，本次退出")
        return 0
    try:
        with open(LOCK_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    log("监听启动：随网易云音乐开/关同步切歌助手")
    assistant_on = False
    try:
        while True:
            on = music_running(music_exe)
            if on and not assistant_on:
                start_assistant()
                assistant_on = True
            elif not on and assistant_on:
                stop_assistant()
                assistant_on = False
            time.sleep(interval)
    except KeyboardInterrupt:
        log("监听退出")
    finally:
        if assistant_on:
            stop_assistant()
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass
    return 0


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", type=int, default=cfg.get("device"))
    ap.add_argument("--threshold", type=float, default=float(cfg.get("threshold") or 0.25))
    ap.add_argument("--test", help="测试一个 16k wav 文件")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--settings", action="store_true")
    ap.add_argument("--assistant", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.list_devices:
        text = list_devices()
        log(text)
        show_message(text)
        return 0
    if args.test:
        test_file(args.test, args.threshold, cfg)
        return 0
    if args.watch:
        return watch(cfg=cfg)
    if args.settings or not sys.argv[1:]:
        import settings
        return settings.open_window(cfg, APP_DIR)
    return run(args.device, args.threshold, cfg)


if __name__ == "__main__":
    raise SystemExit(main())
