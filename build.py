# -*- coding: utf-8 -*-
"""一键打包：PyInstaller -> dist/切歌助手/切歌助手.exe"""
import os
import shutil
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))

args = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm", "--clean", "--noconsole", "--onedir",
    "--name", "WakeWord",
    "--icon", "app.ico",
    "--version-file", "version_info.txt",
    "--add-data", "models;models",
    "--add-data", "keywords.txt;.",
    "--add-data", "app.ico;.",
    "--collect-all", "sherpa_onnx",
    "--collect-all", "onnxruntime",
    "--collect-all", "sounddevice",
    "--collect-all", "soundfile",
    "--collect-all", "pypinyin",
    "--collect-all", "edge_tts",
    "--collect-all", "tkinter",
    "--hidden-import", "psutil",
    "--hidden-import", "winsdk",
    "--hidden-import", "win32com",
    "--hidden-import", "tts",
    "--hidden-import", "settings",
    "assistant.py",
]
subprocess.check_call(args, cwd=HERE)

dist = os.path.join(HERE, "dist")
src_dir = os.path.join(dist, "WakeWord")
dst_dir = os.path.join(dist, "切歌助手")
if os.path.exists(dst_dir):
    shutil.rmtree(dst_dir)
os.rename(src_dir, dst_dir)
os.rename(os.path.join(dst_dir, "WakeWord.exe"), os.path.join(dst_dir, "切歌助手.exe"))
print("done:", dst_dir)
