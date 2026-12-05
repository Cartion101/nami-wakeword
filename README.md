# 切歌助手（Nami WakeWord）

本地中文唤醒词控制网易云音乐，支持随音乐自动启停、可视化设置窗口、多种 TTS 播报。

识别全程在本地完成，不上传音频。播报默认用 Edge TTS（免费在线），失败自动回退系统语音。

## 功能

- **本地唤醒词**：sherpa-onnx KWS 模型（约 5MB），中文自定义唤醒词
- **语音命令**：下一首 / 上一首 / 暂停 / 继续 / 播放 / 切歌 / 换一首 / 停一下 / 继续放
- **随网易云启停**：`cloudmusic.exe` 启动就拉起助手，退出就停掉
- **设置窗口**：播报方式、音色、音量、静音、唤醒词、麦克风、开机自启
- **多 TTS 后端**：Edge / Windows 系统语音 / Breeze / OpenAI 兼容 / 火山 / Azure / GPT-SoVITS / 自定义 HTTP / 静音
- **音量统一**：所有后端在播放端调 0~100

## 使用

1. 下载 Release 里的 zip，解压
2. 双击 `切歌助手.exe` 打开设置窗口
3. 选播报方式和音色（默认 Edge / 晓晓），填唤醒词（默认「娜米」）
4. 点「试听」确认声音，点「保存并启动」
5. 说「娜米，下一首」

> 未签名的 exe 第一次运行可能被 SmartScreen 拦：点「更多信息」→「仍要运行」，
> 或先运行包里的 `unblock.bat`。签名方案见 [docs/SIGNPATH.md](docs/SIGNPATH.md)。

## 命令行

```bat
切歌助手.exe            :: 打开设置窗口
切歌助手.exe --watch    :: 后台随网易云启停
切歌助手.exe --list-devices
切歌助手.exe --test xx.wav
```

## 构建

```bash
pip install -r requirements.txt
pip install pyinstaller
python build.py
```

产物在 `dist/切歌助手/`。模型已内置，不需要额外下载。

## 目录

```
assistant.py        主程序（唤醒/监听/播报）
tts.py              TTS 后端
settings.py         设置窗口
keywords_builder.py 唤醒词转拼音
models/             sherpa-onnx KWS 模型
build.py            PyInstaller 打包脚本
docs/SIGNPATH.md    免费代码签名接入说明
```

## 配置

`config.json` 由设置窗口生成；也可以复制 `config.example.json` 自己改。

| 键 | 说明 |
|---|---|
| `device` | 麦克风编号，`null` = 默认 |
| `threshold` | 唤醒灵敏度，默认 0.25 |
| `music_exe` | 跟随的进程名 |
| `wake_words` | 唤醒词，中文 |
| `tts.backend` | 播报方式 |
| `tts.volume` | 播报音量 0~100 |
| `tts.mute` | 静音 |
| `tts.edge.voice` | Edge 音色 id |

## 许可证

代码 MIT；`models/` 下的唤醒词模型来自 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)（Apache-2.0）。
