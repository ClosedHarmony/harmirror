# harmirror v0.2.0

本版本将 HarmonyOS 外层投屏、网络 HDC、锁屏调试和会话电源控制整理为可用版本，
并补充完整使用手册。

## 主要更新

- 根 README 改为 harmirror 产品说明，明确区分外层 HarmonyOS 和 Android 容器。
- 外层 HDC 支持 USB、局域网 IPv4 和 NetBird IPv4 地址。
- 受保护窗口调试接受任意已认证的 root HDC 端点。
- 增加设备自动选择和 USB/TCP 多设备选择。
- 增加 Keychain 锁屏密码存储、自动解锁和唤醒后解锁。
- 增加锁屏布局识别和解锁完成状态检测。
- 增加「唤醒锁定」开关。开启后使用临时超时覆盖和 5 秒唤醒心跳，退出会话时恢复设置。
- 增加 [完整使用手册](USAGE.md)，涵盖安装、网络连接、安全边界和故障排查。

## 安装

本版本提供源码和启动器使用方式，不包含 DevEco Studio 的 HarmonyOS SDK。

```sh
python3.13 -m venv ~/.local/share/harmirror/venv
~/.local/share/harmirror/venv/bin/python -m pip install -r harmony/requirements-outer.txt
python3 harmony/install-launcher.py
harmirror doctor
```

外层镜像需要本地 DevEco SDK 的 `hosScrcpy` JAR。网络 HDC 需要设备端已认证的
HDC 服务。锁屏调试需要 root HDC。

## 验证

当前测试套件共 80 项测试，覆盖 HDC 目标选择、GUI 状态、电源控制、锁屏布局、
Keychain 和解锁流程。
