# harmirror

harmirror 是面向 HarmonyOS 7 的桌面镜像与交互工具。它通过已认证的 HDC
连接投屏和控制 HarmonyOS 外层界面，也可以把 Android 容器交给独立的
scrcpy/ADB 入口处理。

## 主要能力

- Qt 交互式 HarmonyOS 外层投屏
- USB、局域网 IPv4 HDC 和 NetBird HDC 连接
- USB/TCP 设备自动选择或显式目标选择
- 返回、主页、任务、音量、亮屏和熄屏控制
- 显式窗口范围的受保护锁屏调试
- macOS Keychain 保存锁屏密码和快捷自动解锁
- 自动解锁、唤醒后解锁和会话级唤醒锁定
- 独立的 Android 容器 scrcpy/ADB 模式

受保护锁屏调试只接受已认证的 root HDC，且不会修改 XPM、SELinux、全局隐私
设置或锁屏认证。锁屏密码不会写入文件、命令行或日志。

## 快速开始

在 macOS 上安装 Python 依赖和启动器。

```sh
python3.13 -m venv ~/.local/share/harmirror/venv
~/.local/share/harmirror/venv/bin/python -m pip install -r harmony/requirements-outer.txt
python3 harmony/install-launcher.py
harmirror doctor
```

启动外层 HarmonyOS 镜像。

```sh
# 无参数启动也会进入这个 GUI
harmirror

harmirror outer --sdk-jar /path/to/hosScrcpy.jar
```

无参数启动时，GUI 会先打开「选择 HarmonyOS 设备」窗口。选择列表中的 USB/TCP
设备，或在输入框填写手机的局域网地址，例如 `192.168.1.20:9711`，点击确定后
harmirror 会尝试通过 HDC 连接手机。电脑和手机需要在同一个 Wi‑Fi 网络中，手机端
HDC 服务也必须已经监听该地址并完成主机认证。

`--hdc-target` 省略时，单个已连接设备会自动选择，多个 USB/TCP 设备会显示列表。
也可以直接指定连接方式。

```sh
# USB
harmirror outer --hdc-target USB_SERIAL --sdk-jar /path/to/hosScrcpy.jar

# 局域网 HDC
harmirror outer --hdc-target 192.168.1.20:9711 --sdk-jar /path/to/hosScrcpy.jar

# NetBird HDC
harmirror outer --hdc-target 100.99.52.94:9711 --sdk-jar /path/to/hosScrcpy.jar
```

网络 HDC 必须已经监听目标地址，并完成主机密钥认证。harmirror 不扫描子网，也不
自动修改设备无线调试设置。

## Android 容器

Android 容器使用独立的 ADB 入口，和外层 HarmonyOS 的 HDC 连接分开。

```sh
harmirror container --hdc-target USB_SERIAL --start-relay
harmirror container --adb-target 192.168.1.20:5556
```

## 受保护锁屏调试

使用显式 PID 和窗口 ID 启动受保护调试。

```sh
harmirror outer \
  --hdc-target 192.168.1.20:9711 \
  --protected-window-debug \
  --capture-app-pid 3525 \
  --capture-window-id 16 \
  --sdk-jar /path/to/hosScrcpy.jar
```

该模式会限制截图、录制、文本输入和剪贴板，并在会话结束时清理临时资源。

## 完整文档

- [完整使用手册](harmony/USAGE.md)
- [交互式 GUI](harmony/GUI.md)
- [锁屏解锁说明](harmony/UNLOCK.md)
- [HarmonyOS launcher README](harmony/README.md)

## 版本

harmirror 当前版本为 **0.2.0**。Android 容器使用仓库内保留的上游 scrcpy
媒体和服务组件，当前上游组件版本为 5.0.1。DevEco Studio 的 HarmonyOS SDK
组件不随发布包分发。

## 许可证

项目保留上游 scrcpy 的 Apache License 2.0 许可证。HarmonyOS launcher、文档和
新增代码也在该许可证范围内。
