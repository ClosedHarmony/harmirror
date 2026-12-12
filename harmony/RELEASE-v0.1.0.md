# harmirror v0.1.0

首个 HarmonyOS 兼容版本，主要验证环境为 macOS Apple Silicon 与 root HarmonyOS 7 工程机。

## 功能

- 外层鸿蒙 Qt 投屏窗口：点击、长按、拖动、滚轮、键盘与导航按钮。
- 明确的亮屏/熄屏操作、断开遮罩、按钮禁用和重新连接。
- 普通会话与锁屏调试默认无时限；可选 `--duration N`。
- 显式、指定窗口的锁屏调试，禁止截图/录制/文本/剪贴板。
- 内部 Android 容器使用标准 scrcpy，通过独立 ADB 端口连接。
- 外层视频/输入可经配套 althdc 的认证 HDC 连接通过 NetBird 转发。

## 安装

本版本提供源码与启动器归档，不是独立 macOS App；依赖需自行安装。

```sh
brew install scrcpy python@3.13
python3.13 -m venv ~/.local/share/harmirror/venv
~/.local/share/harmirror/venv/bin/python -m pip install -r harmony/requirements-outer.txt
python3 harmony/install-launcher.py
harmirror doctor
harmirror outer --hdc-target YOUR_USB_SERIAL
```

请保留解压后的目录；用户级命令指向该位置。PATH 需要包含 `~/.local/bin`、
Homebrew 和 Android platform-tools。详细文档见 `harmony/README.md` 与 `harmony/GUI.md`。

## 依赖和限制

- 外层投屏依赖用户本地 DevEco SDK 的 hosScrcpy/输入 agent，**发布包不包含华为 SDK**。
- SDK 部署/启动仍需原生 USB HDC；不是完全无线初始化。
- 独立视频/输入转发需要最新 `ClosedHarmony/althdc`，只开放指定 SDK socket。
- 内层容器需要已部署中继并由平台正常唤醒；不修改 freezer。
- 音频、自动双向剪贴板、完整跨平台安装包尚未提供。
- 普通文本/粘贴、截图/录制已有实现，但尚无全面真机验收。
- root 工程机上的锁屏调试验证不代表零售机或全部受保护窗口均可使用。

## 验证

47 项启动器、协议、状态与 Qt 测试通过。用户真机确认点按/拖动、返回/主页、
亮屏/熄屏、断开遮罩和重连；标准任务键 2720 已确认触发。
上游 scrcpy 源码、许可证和历史保留；本 fork 的版本从 `harmirror-v0.1.0` 开始。
