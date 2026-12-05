# -*- coding: utf-8 -*-
"""可视化设置窗口：播报方式/音色/音量/唤醒词/麦克风/跟随网易云。"""
import json
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import sounddevice as sd

import tts

APP_TITLE = "切歌助手设置"
BG = "#f4f6f9"
FG = "#24303f"
ACCENT = "#1f5fbf"
FONT = ("Microsoft YaHei UI", 10)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_T = ("Microsoft YaHei UI", 15, "bold")

BACKEND_FIELDS = {
    "breeze": [("api_key", "API Key"), ("voice", "音色 ID")],
    "openai": [("base_url", "Base URL"), ("api_key", "API Key"), ("model", "模型"), ("voice", "音色")],
    "volcano": [("appid", "AppID"), ("token", "Access Token"), ("cluster", "Cluster"), ("voice", "音色")],
    "azure": [("region", "Region"), ("key", "Key"), ("voice", "音色")],
    "gptsovits": [("url", "接口 URL"), ("ref_audio", "参考音频路径"), ("prompt_text", "参考文本")],
    "custom": [("url", "URL"), ("method", "方法"), ("headers", "请求头 JSON"), ("body", "请求体模板"),
               ("response", "返回类型 audio/json_base64/json_url")],
}


def _config_path(app_dir):
    return os.path.join(app_dir, "config.json")


def load_config(app_dir):
    try:
        with open(_config_path(app_dir), encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(app_dir, cfg):
    with open(_config_path(app_dir), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def _startup_vbs():
    startup = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
    return os.path.join(startup, "watch-music.vbs")


def write_autostart(app_dir):
    exe = sys.executable
    if getattr(sys, "frozen", False):
        args = f'"{exe}" --watch'
    else:
        args = f'"{exe}" "{os.path.join(app_dir, "assistant.py")}" --watch'
    vbs = _startup_vbs()
    try:
        os.makedirs(os.path.dirname(vbs), exist_ok=True)
        with open(vbs, "w", encoding="ascii") as f:
            f.write('CreateObject("WScript.Shell").Run ' + json.dumps(args) + ', 0, False\n')
        return True
    except OSError:
        return False


def remove_autostart():
    try:
        os.remove(_startup_vbs())
    except OSError:
        pass


def watch_running():
    try:
        import psutil
    except Exception:
        return False
    for p in psutil.process_iter(["cmdline"]):
        try:
            cmd = " ".join(p.info["cmdline"] or [])
        except Exception:
            continue
        if "--watch" in cmd and "切歌助手" in cmd:
            return True
    return False


def start_watch(app_dir):
    if watch_running():
        return
    if getattr(sys, "frozen", False):
        argv = [sys.executable, "--watch"]
    else:
        argv = [sys.executable, os.path.join(app_dir, "assistant.py"), "--watch"]
    subprocess.Popen(argv, cwd=app_dir, creationflags=0x08000000)


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def open_window(cfg, app_dir):
    cfg = dict(cfg or {})
    tcfg = dict(cfg.get("tts") or {})
    backend = str(tcfg.get("backend") or "edge").lower()
    if backend not in tts.BACKEND_ORDER:
        backend = "edge"
    edge_voice = str((tcfg.get("edge") or {}).get("voice") or "zh-CN-XiaoxiaoNeural")
    volume = int(tcfg.get("volume", 80))
    mute = bool(tcfg.get("mute"))

    root = tk.Tk()
    root.title(APP_TITLE)
    root.geometry("580x760")
    root.minsize(540, 700)
    try:
        root.iconbitmap(resource_path("app.ico"))
    except Exception:
        pass
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    root.configure(bg=BG)
    style.configure(".", font=FONT, background=BG, foreground=FG)
    style.configure("TFrame", background=BG)
    style.configure("TLabelframe", background=BG, bordercolor="#d6dce7")
    style.configure("TLabelframe.Label", font=FONT_B, foreground="#1f3a5f", background=BG)
    style.configure("TLabel", background=BG, foreground=FG)
    style.configure("TButton", padding=(12, 6))
    style.configure("Accent.TButton", padding=(14, 7))
    style.configure("TCheckbutton", background=BG, foreground=FG)
    style.configure("TEntry", padding=4)
    style.configure("TCombobox", padding=3)
    style.configure("Status.TLabel", foreground="#2a7a4a")

    backend_var = tk.StringVar()
    volume_var = tk.IntVar(value=volume)
    mute_var = tk.BooleanVar(value=mute)
    wake_var = tk.StringVar(value="、".join(cfg.get("wake_words") or ["娜米"]))
    autostart_var = tk.BooleanVar(value=os.path.exists(_startup_vbs()))
    adv = {}

    tk.Label(root, text="切歌助手", font=FONT_T, bg=BG, fg="#1f3a5f").pack(anchor="w", padx=18, pady=(14, 0))
    tk.Label(root, text="本地唤醒词控制网易云，可随音乐自动启停", font=("Microsoft YaHei UI", 9),
             bg=BG, fg="#7a8699").pack(anchor="w", padx=18, pady=(0, 6))

    # ---------------- 播报 ----------------
    brow = ttk.LabelFrame(root, text="  播报  ")
    brow.pack(fill="x", padx=16, pady=6)

    ttk.Label(brow, text="播报方式").grid(row=0, column=0, sticky="w", padx=10, pady=5)
    backend_box = ttk.Combobox(brow, state="readonly", width=30,
                               values=[tts.BACKEND_LABELS[k] for k in tts.BACKEND_ORDER])
    backend_box.current(tts.BACKEND_ORDER.index(backend))
    backend_box.grid(row=0, column=1, sticky="w", pady=5)

    ttk.Label(brow, text="音色").grid(row=1, column=0, sticky="w", padx=10, pady=5)
    edge_box = ttk.Combobox(brow, state="readonly", width=30,
                            values=[f"{n}｜{v}" for n, v in tts.EDGE_VOICES])
    for i, (n, v) in enumerate(tts.EDGE_VOICES):
        if v == edge_voice:
            edge_box.current(i)
            break
    else:
        edge_box.current(0)
    edge_box.grid(row=1, column=1, sticky="w", pady=5)

    adv_frame = ttk.Frame(brow)
    adv_frame.grid(row=2, column=0, columnspan=2, sticky="we", padx=10, pady=2)

    ttk.Label(brow, text="播报音量").grid(row=3, column=0, sticky="w", padx=10, pady=5)
    vol_frame = ttk.Frame(brow)
    vol_frame.grid(row=3, column=1, sticky="w", pady=5)
    vol_label = ttk.Label(vol_frame, text=str(volume), width=4)
    vol_scale = ttk.Scale(vol_frame, from_=0, to=100, orient="horizontal", length=240,
                          command=lambda v: vol_label.configure(text=f"{int(float(v))}"))
    vol_scale.set(volume)
    vol_scale.pack(side="left")
    vol_label.pack(side="left")

    mute_box = ttk.Checkbutton(brow, text="静音（不播报，只切歌）", variable=mute_var)
    mute_box.grid(row=4, column=0, columnspan=2, sticky="w", padx=10, pady=4)

    # ---------------- 唤醒 ----------------
    wrow = ttk.LabelFrame(root, text="  唤醒  ")
    wrow.pack(fill="x", padx=16, pady=6)

    ttk.Label(wrow, text="唤醒词").grid(row=0, column=0, sticky="w", padx=10, pady=5)
    ttk.Entry(wrow, textvariable=wake_var, width=32).grid(row=0, column=1, sticky="w", pady=5)
    tk.Label(wrow,
             text="建议 2~4 个常用汉字，避开生僻字、多音字和英文；模型词表里没有的拼音会跳过。多个用「、」分隔。",
             font=("Microsoft YaHei UI", 8), bg=BG, fg="#8a94a6", wraplength=500, justify="left"
             ).grid(row=1, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 4))

    ttk.Label(wrow, text="麦克风").grid(row=2, column=0, sticky="w", padx=10, pady=5)
    dev_values = ["默认"]
    try:
        for i, d in enumerate(sd.query_devices()):
            if d.get("max_input_channels", 0) > 0:
                dev_values.append(f"{i}｜{d['name']}")
    except Exception:
        pass
    device_box = ttk.Combobox(wrow, state="readonly", width=34, values=dev_values)
    cur_dev = cfg.get("device")
    if cur_dev is None:
        device_box.current(0)
    else:
        for i, v in enumerate(dev_values):
            if v.startswith(f"{cur_dev}｜"):
                device_box.current(i)
                break
        else:
            device_box.current(0)
    device_box.grid(row=2, column=1, sticky="w", pady=5)

    # ---------------- 运行 ----------------
    rrow = ttk.LabelFrame(root, text="  运行  ")
    rrow.pack(fill="x", padx=16, pady=6)
    ttk.Checkbutton(rrow, text="开机自启（后台随网易云启停）", variable=autostart_var).grid(
        row=0, column=0, sticky="w", padx=10, pady=8)

    # ---------------- 按钮 ----------------
    btn = ttk.Frame(root)
    btn.pack(fill="x", padx=16, pady=(10, 4))
    ttk.Button(btn, text="试听", command=lambda: do_preview()).pack(side="left", padx=(0, 8))
    ttk.Button(btn, text="保存", command=lambda: do_save(False)).pack(side="left", padx=(0, 8))
    ttk.Button(btn, text="保存并启动", style="Accent.TButton",
               command=lambda: do_save(True)).pack(side="right")

    status = ttk.Label(root, text="", style="Status.TLabel")
    status.pack(anchor="w", padx=20, pady=(0, 10))

    # ---------------- 逻辑 ----------------
    def rebuild_adv():
        for w in adv_frame.winfo_children():
            w.destroy()
        adv.clear()
        b = tts.BACKEND_ORDER[backend_box.current()]
        if b == "edge":
            edge_box.configure(state="readonly")
            return
        edge_box.configure(state="disabled")
        if b in ("sapi", "off"):
            return
        fields = BACKEND_FIELDS.get(b) or []
        sec = tcfg.get(b) or {}
        for i, (key, label) in enumerate(fields):
            ttk.Label(adv_frame, text=label).grid(row=i, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=str(sec.get(key) or ""))
            ttk.Entry(adv_frame, textvariable=var, width=46).grid(row=i, column=1, sticky="w", pady=2)
            adv[key] = var

    def collect_cfg():
        b = tts.BACKEND_ORDER[backend_box.current()]
        new_tcfg = dict(tcfg)
        new_tcfg["backend"] = b
        new_tcfg["volume"] = int(float(vol_scale.get()))
        new_tcfg["mute"] = bool(mute_var.get())
        if b == "edge":
            new_tcfg["edge"] = {"voice": tts.EDGE_VOICES[edge_box.current()][1]}
        if b in BACKEND_FIELDS:
            sec = dict(new_tcfg.get(b) or {})
            for key, var in adv.items():
                sec[key] = var.get()
            new_tcfg[b] = sec
        new_cfg = dict(cfg)
        new_cfg["tts"] = new_tcfg
        words = [w.strip() for w in wake_var.get().replace("，", "、").replace(",", "、")
                 .replace(" ", "、").split("、") if w.strip()]
        new_cfg["wake_words"] = words or ["娜米"]
        idx = device_box.current()
        if idx <= 0:
            new_cfg["device"] = None
        else:
            try:
                new_cfg["device"] = int(dev_values[idx].split("｜")[0])
            except ValueError:
                new_cfg["device"] = None
        return new_cfg

    def do_preview():
        status.configure(text="合成中…")
        root.update_idletasks()
        try:
            c = collect_cfg()
            t = tts.TTS(c, app_dir, logf=lambda m: print(m))
            def job():
                ok = t.speak("下一首，晴天，周杰伦。")
                root.after(0, lambda: status.configure(text="试听完成" if ok else "试听失败，看日志"))
            threading.Thread(target=job, daemon=True).start()
        except Exception as e:
            status.configure(text=f"失败：{e}")

    def do_save(start=False):
        try:
            c = collect_cfg()
            save_config(app_dir, c)
            if autostart_var.get():
                write_autostart(app_dir)
            else:
                remove_autostart()
            if start:
                start_watch(app_dir)
                status.configure(text="已保存，监听已启动")
                root.after(700, root.destroy)
            else:
                status.configure(text="已保存")
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"保存失败：{e}")

    backend_box.bind("<<ComboboxSelected>>", lambda e: rebuild_adv())
    rebuild_adv()
    root.mainloop()
    return 0
