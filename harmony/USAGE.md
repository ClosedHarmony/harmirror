# harmirror 使用手册

这份手册覆盖外层 HarmonyOS 镜像、设备选择、网络连接、锁屏调试、快捷解锁和唤醒锁定。

## 1. 准备环境

在 macOS 上准备以下组件。

- DevEco Studio 提供的 HDC
- 本地安装的 `hosScrcpy` SDK JAR
- Python 3.13 和外层依赖
- 设备上的已认证 `althdc-HDC`
- 需要交互控制时使用 Qt 依赖

安装 Python 环境。

```sh
python3.13 -m venv ~/.local/share/harmirror/venv
~/.local/share/harmirror/venv/bin/python -m pip install -r harmony/requirements-outer.txt
```

运行环境检查。

```sh
~/.local/share/harmirror/venv/bin/python harmony/harmirror.py doctor
```

## 2. 选择 HDC 设备

`--hdc-target` 是可选的。

```sh
harmirror outer
```

直接运行 `harmirror` 也会默认启动外层 GUI。GUI 首先显示设备选择窗口，可从已连接
列表选择设备，或输入局域网地址，例如 `192.168.1.20:9711`。确定后会执行 HDC
连接，再打开镜像窗口。

启动时会读取 HDC 的 Connected 列表。

- 只有一个设备时自动选择
- 有多个 USB 或 TCP 设备时显示编号并等待选择
- 选择结果会用于后续重连

也可以直接指定设备。

```sh
# USB
harmirror outer --hdc-target USB_SERIAL

# 局域网 HDC
harmirror outer --hdc-target 192.168.1.20:9711

# NetBird HDC
harmirror outer --hdc-target 100.99.52.94:9711
```

指定的 IPv4 HDC 地址不在线时，harmirror 会只对这个地址执行 `hdc tconn`，不会扫描局域网或修改设备调试设置。局域网和 NetBird 的前提都是设备端 HDC 已监听对应地址，且主机密钥已经认证。

同一 Wi‑Fi 连接的使用流程如下。

1. 让手机端 HDC 监听局域网地址，并确认端口，当前设备通常使用 `9711`
2. 确认电脑和手机连接同一个 Wi‑Fi，且防火墙允许该端口
3. 在电脑上直接运行 `harmirror`
4. 在 GUI 输入手机的局域网 IPv4 地址和端口，例如 `192.168.1.20:9711`
5. 点击确定，等待 HDC 认证和镜像启动

## 3. 启动外层镜像

Qt 是默认的交互窗口。

```sh
harmirror outer --sdk-jar /Applications/DevEco-Studio.app/Contents/plugins/screen-mirroring/lib/hosScrcpy-1.0.20-beta.jar
```

视频可以使用独立的 HDC 端点。

```sh
harmirror outer \
  --hdc-target USB_SERIAL \
  --video-hdc-target 192.168.1.20:9711 \
  --sdk-jar /path/to/hosScrcpy.jar
```

`--hdc-target` 负责 SDK 部署、输入 daemon 和设备操作。`--video-hdc-target` 负责视频和控制 forward。使用受保护窗口调试时，两个端点都必须是已认证的 root HDC。

常用选项如下。

```sh
--viewer qt             # 交互 Qt 窗口，默认值
--viewer ffplay         # 只查看视频
--view-only             # 禁用 Qt 输入
--duration 60           # 运行 60 秒，默认无时限
--scale 0.5             # 视频缩放
--fps 30                # 视频帧率
```

## 4. 窗口控制

Qt 窗口提供返回、主页、任务、亮屏、熄屏和音量控制。

电源操作使用实际的操作 HDC。USB setup 和网络视频分离时，亮屏和熄屏会走 `--video-hdc-target`。

## 5. 锁屏保护调试

锁屏调试只对明确指定的锁屏窗口申请本次虚拟屏豁免。

```sh
harmirror outer \
  --hdc-target 100.99.52.94:9711 \
  --protected-window-debug \
  --capture-app-pid 3525 \
  --capture-window-id 16 \
  --sdk-jar /path/to/hosScrcpy.jar
```

也可以在 GUI 中启用「锁屏调试」，由窗口元数据选择当前主屏锁屏窗口。

受保护模式会禁用截图、录制、文本输入和剪贴板。不会修改 XPM、SELinux、全局隐私设置或锁屏认证。目标 HDC 必须返回 UID 0，USB、局域网和 NetBird 都可以作为传输方式。

## 6. 保存锁屏密码和快捷解锁

点击「录入密码」，密码会保存到 macOS Keychain，服务名为 `harmirror-unlock`，账号名为 `lockscreen`。密码不会写入配置文件、命令行、日志或仓库。

点击「解锁」时，harmirror 会按以下顺序处理。

1. 已解锁时直接结束
2. 熄屏时先唤醒
3. 锁屏首页上滑唤起密码键盘
4. 从布局树识别数字键中心点
5. 通过已认证控制通道逐键输入
6. 等待锁屏布局消失后再报告解锁结果

「自动解锁」开启后会周期性检查锁屏状态。点击「亮屏」时会执行亮屏并在短暂等待后自动解锁。错误密码不会在同一轮锁屏中反复输入。

## 7. 唤醒锁定

「唤醒锁定」是会话级开关。

开启后会设置临时超时覆盖，并每 5 秒发送一次唤醒命令，适合测试期间保持屏幕亮起。关闭开关、断开连接、会话结束或窗口关闭时会停止心跳并恢复系统休眠设置。

该功能不会写入持久化电源配置。

## 8. 外层输入命令

需要一次性执行外层输入时使用 `control`。

```sh
harmirror control --hdc-target 192.168.1.20:9711 --key Home
harmirror control --hdc-target 192.168.1.20:9711 --tap 600 1200
harmirror control --hdc-target 192.168.1.20:9711 --swipe 600 2400 600 1300
```

普通文本输入不用于锁屏密码。

## 9. 容器 Android 镜像

外层 HarmonyOS 和 Android 容器使用不同入口。

```sh
harmirror container --hdc-target USB_SERIAL --start-relay
harmirror container --adb-target 192.168.1.20:5556
```

容器连接使用 ADB 端点。外层镜像使用 HDC 端点，两者不要混用。

## 10. 常见问题

### `Device not found or connected`

先运行以下命令查看实时设备列表。

```sh
hdc list targets -v
```

不要复用已经离线的序列号或旧 TCP 地址。省略 `--hdc-target` 让 harmirror 重新列出设备，或者直接指定当前在线的 LAN/NetBird 地址。

### 受保护调试无法启动

确认目标 HDC 的 shell 是 UID 0。

```sh
hdc -t 192.168.1.20:9711 shell id
```

确认 PID 和窗口 ID 仍然存在。锁屏窗口变化后重新读取 WindowManager metadata。

### 解锁找不到数字键

先确认设备已经亮屏。锁屏首页需要一次上滑才能显示数字键盘。当前实现支持有标签的数字键，也支持 HarmonyOS 当前使用的无标签 3×4 数字键布局。

### 退出后设备仍保持唤醒

重新连接后运行以下命令恢复系统休眠策略。

```sh
hdc -t 192.168.1.20:9711 shell 'power-shell timeout -r'
```

## 11. 安全边界

- 网络 HDC 必须使用已认证主机密钥
- 受保护窗口只接受显式 PID 和窗口 ID
- 锁屏密码只在解锁线程短暂存在于内存
- harmirror 不记录密码内容
- 自动解锁和唤醒锁定默认关闭
- 关闭镜像时会清理会话 daemon、forward 和唤醒覆盖
