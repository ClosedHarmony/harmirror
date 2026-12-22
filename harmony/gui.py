"""Interactive Qt viewer with bounded latest-frame video and control queues."""
from collections import deque
import socket
import struct
import threading
import time
import signal
import copy
import re

import av
from PySide6.QtCore import Qt, Signal, QTimer, QObject
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QInputDialog, QFileDialog, QMessageBox, QLineEdit, QDialog

from gui_model import map_point, viewport, ascii_key, SessionState
from sdk_input import Connection


class Events(QObject):
    status = Signal(str)
    connected = Signal(bool)
    video_ready = Signal(bool)
    ended = Signal(str)
    control_ready = Signal(int)
    protected_scope = Signal(object)


class Control:
    def __init__(self, events, protected=False, power_handler=None):
        self.events = events
        self.queue = deque()
        self.condition = threading.Condition()
        self.stop = threading.Event()
        self.thread = None
        self.socket = None
        self.protected = protected
        self.power_handler = power_handler
        self.ready = False

    def start(self, port):
        self.thread = threading.Thread(target=self.run, args=(port,), daemon=True)
        self.thread.start()

    def submit(self, op, body):
        with self.condition:
            if not self.ready or self.stop.is_set():
                return
            move = op == 1 and struct.unpack("!I", body[:4])[0] == 2
            if move and self.queue and self.queue[-1][0] == 1 and self.queue[-1][1][:4] == body[:4]:
                self.queue[-1] = (op, body)
            elif len(self.queue) < 64:
                self.queue.append((op, body))
            else:
                self.events.status.emit("控制队列已满，请稍后操作")
                return
            self.condition.notify()

    def run(self, port):
        while not self.stop.is_set():
            try:
                connection = Connection(port, self.protected)
                self.socket = connection.socket
                with self.condition:
                    self.ready = True
                self.events.connected.emit(True)
                self.events.status.emit("控制已连接 · 鼠标/键盘可用")
                with connection:
                    while not self.stop.is_set():
                        with self.condition:
                            if not self.queue:
                                self.condition.wait(2)
                            op, body = self.queue.popleft() if self.queue else (5, b"")
                        try:
                            if op==7 and self.power_handler:
                                self.power_handler(struct.unpack("!I",body)[0])
                            else:
                                connection.execute(op, body)
                        except (ValueError, RuntimeError):
                            self.events.status.emit("手机拒绝输入或电源操作；内容未记录")
            except (OSError, ValueError):
                with self.condition:
                    self.ready = False
                self.events.connected.emit(False)
                self.events.status.emit("控制连接中断，正在重连")
                with self.condition:
                    self.queue.clear()
                self.stop.wait(2)
            finally:
                with self.condition:
                    self.ready = False
                self.socket = None
                self.events.connected.emit(False)

    def close(self, wait=False):
        self.stop.set()
        with self.condition:
            self.ready = False
            self.queue.clear()
            self.condition.notify_all()
        if self.socket:
            try:
                self.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if wait and self.thread:
            self.thread.join(timeout=6)


class Sink:
    def __init__(self, events):
        self.events = events
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.latest = None
        self.frames = 0
        self.codec = av.CodecContext.create("h264", "r")
        self.codec.thread_count = 1
        self.configuration = b""
        self.recording = None
        self.wait_idr = True
        self.request_idr = None

    def feed(self, data, flags):
        if flags == 8:
            with self.lock:
                self.configuration = data
                if self.recording:
                    self.recording.write(data)
                    self.wait_idr = True
            self.codec = av.CodecContext.create("h264", "r")
            self.codec.thread_count = 1
            self.codec.extradata = data
            return
        with self.lock:
            if self.recording:
                if flags == 2:
                    self.wait_idr = False
                if not self.wait_idr:
                    self.recording.write(data)
        for frame in self.codec.decode(av.Packet(data)):
            array = frame.to_ndarray(format="rgb24")
            image = QImage(array.tobytes(), frame.width, frame.height, frame.width * 3, QImage.Format.Format_RGB888).copy()
            with self.lock:
                self.latest = image
                self.frames += 1
                first = self.frames == 1
            if first:
                self.events.video_ready.emit(True)

    def control_port(self, port):
        self.events.control_ready.emit(port)

    def start_recording(self, path):
        with self.lock:
            if self.recording:
                raise ValueError("Recording already active")
            self.recording = open(path,"xb")
            self.recording.write(self.configuration)
            self.wait_idr = True
        if self.request_idr:
            threading.Thread(target=self.request_idr,daemon=True).start()

    def stop_recording(self):
        with self.lock:
            if self.recording:
                self.recording.close()
                self.recording = None


class Screen(QWidget):
    def __init__(self, sink, control, protected, view_only):
        super().__init__()
        self.sink, self.control = sink, control
        self.protected, self.view_only = protected, view_only
        self.image = None
        self.down = False
        self.last = (0, 0)
        self.last_move = 0
        self.connection_state = False
        self.connection_message = "正在连接…"
        self.input_enabled = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(250, 350)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(16)

    def refresh(self):
        with self.sink.lock:
            image = self.sink.latest
        if image is not None and image is not self.image:
            if self.down and self.image is not None and (image.width(),image.height())!=(self.image.width(),self.image.height()):
                self.touch(3,self.last)
                self.down=False
            self.image = image
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#111111"))
        if self.image is not None:
            x,y,w,h=viewport(self.width(),self.height(),self.image.width(),self.image.height())
            painter.drawImage(int(x),int(y),self.image.scaled(int(w),int(h),Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation))
        if not self.connection_state:
            painter.fillRect(self.rect(), QColor(15, 15, 15, 215))
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.connection_message)
            return
        if self.image is None:
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "正在连接并等待视频帧…")
            return

    def point(self, position, clamp=False):
        if self.image is None:
            return None
        return map_point(position.x(), position.y(), self.width(), self.height(), self.image.width(), self.image.height(), clamp)

    def touch(self, stage, point):
        if not self.input_enabled or point is None:
            return
        self.last = point
        self.control.submit(1, struct.pack("!III", stage, *point))

    def mousePressEvent(self, event):
        if not self.input_enabled or self.down:
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.control.submit(4, struct.pack("!I", 2))
            return
        point = self.point(event.position())
        if event.button() == Qt.MouseButton.LeftButton and point is not None:
            self.setFocus()
            self.down = True
            self.touch(1, point)

    def mouseMoveEvent(self, event):
        if self.input_enabled and self.down and time.monotonic() - self.last_move >= 0.025:
            self.last_move = time.monotonic()
            self.touch(2, self.point(event.position(), True))

    def mouseReleaseEvent(self, event):
        if self.input_enabled and self.down and event.button() == Qt.MouseButton.LeftButton:
            self.touch(3, self.point(event.position(), True))
            self.down = False

    def wheelEvent(self, event):
        point = self.point(event.position())
        if not self.input_enabled or point is None or self.down:
            return
        x, y = point
        delta = 250 if event.angleDelta().y() > 0 else -250
        end = (x, max(0, min(self.image.height() - 1, y + delta)))
        self.down=True
        self.touch(1, point)
        QTimer.singleShot(40, lambda: self.touch(2, end))
        def release():
            self.touch(3,end)
            self.down=False
        QTimer.singleShot(100,release)

    def keyPressEvent(self, event):
        if not self.input_enabled:
            return
        if event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
            if event.key()==Qt.Key.Key_V and not self.protected:
                self.text(QApplication.clipboard().text())
            elif not self.protected and ascii_key(event.text().lower()):
                key,_=ascii_key(event.text().lower())
                self.control.submit(6,struct.pack("!II",2072,key))
            return
        keys = {Qt.Key.Key_Return: 2054, Qt.Key.Key_Enter: 2054, Qt.Key.Key_Backspace: 2055,
                Qt.Key.Key_Delete: 2071, Qt.Key.Key_Tab: 2049, Qt.Key.Key_Left: 2014,
                Qt.Key.Key_Right: 2015, Qt.Key.Key_Up: 2012, Qt.Key.Key_Down: 2013}
        if event.key() == Qt.Key.Key_Escape:
            self.control.submit(4, struct.pack("!I", 2))
        elif event.key() in keys:
            self.control.submit(2, struct.pack("!I", keys[event.key()]))
        elif ascii_key(event.text()) and not self.protected:
            key, shift = ascii_key(event.text())
            self.control.submit(6 if shift else 2, struct.pack("!II", 2047, key) if shift else struct.pack("!I", key))
        elif event.text() and not self.protected:
            self.text(event.text())

    def text(self, text):
        if self.protected or not self.input_enabled or not text or len(text.encode()) > 4096:
            return
        self.control.submit(3, struct.pack("!II", *self.last) + text.encode())


def operation_target(args, setup_target):
    """Use the explicitly selected remote HDC endpoint for device operations."""
    return getattr(args, "video_hdc_target", None) or setup_target


def launch(args, hdc, target):
    from outer_sdk import capture, hdc_call
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("harmirror")
    events = Events()
    power_target = operation_target(args, target)
    def power(action):
        from display_power import desired_command
        state_dump=hdc_call(hdc,power_target,"shell",'hidumper -s PowerManagerService -a "-s"',timeout=10)
        command=desired_command(action,state_dump)
        if command:
            hdc_call(hdc,power_target,"shell",command,timeout=10)
    def power_state():
        state_dump = hdc_call(hdc, power_target, "shell",
                              'hidumper -s PowerManagerService -a "-s"', timeout=10)
        match = re.search(r"Current State:\s*(\w+)", state_dump)
        return match.group(1) if match else None
    def set_wake_lock(enabled):
        nonlocal wake_lock_active, wake_lock_heartbeat
        from display_power import WakeLock, wake_lock_command
        if enabled:
            hdc_call(hdc, power_target, "shell", wake_lock_command(True), timeout=10)
            wake_lock_heartbeat = WakeLock(
                lambda: hdc_call(hdc, power_target, "shell", "power-shell wakeup", timeout=10)
            )
            wake_lock_heartbeat.start()
        else:
            if wake_lock_heartbeat:
                wake_lock_heartbeat.close()
                wake_lock_heartbeat = None
            hdc_call(hdc, power_target, "shell", wake_lock_command(False), timeout=10)
        wake_lock_active = enabled
    def restore_wake_lock():
        nonlocal wake_lock_active, wake_lock_heartbeat
        if not wake_lock_active:
            return
        try:
            from display_power import wake_lock_command
            if wake_lock_heartbeat:
                wake_lock_heartbeat.close()
                wake_lock_heartbeat = None
            hdc_call(hdc, power_target, "shell", wake_lock_command(False), timeout=10)
        except Exception:
            pass
        wake_lock_active = False
    control = Control(events, args.protected_window_debug, power)
    sink = Sink(events)
    args._gui_sink = sink
    args._gui_control = not args.view_only
    run_args=copy.copy(args)
    window = QMainWindow()
    window.setWindowTitle("harmirror · 外层鸿蒙" + (" · 受保护窗口调试" if args.protected_window_debug else ""))
    content = QWidget()
    layout = QVBoxLayout(content)
    bar = QHBoxLayout()
    screen = Screen(sink, control, args.protected_window_debug, args.view_only)
    status = QLabel("正在连接 · 关闭窗口可结束会话")
    status.setWordWrap(True)
    # HarmonyOS multimodal input: Home=1, Back=2, volume=16/17,
    # AppSelect/recent tasks=2720. 2210 is not the recent-task action here.
    action_buttons=[]
    power_buttons=[]
    unlock_button = None
    unlocker = None
    wake_lock_button = None
    wake_lock_active = False
    wake_lock_heartbeat = None
    def action_click(op, code):
        control.submit(op, struct.pack("!I", code))
        if op == 7 and code == 1 and unlocker is not None and unlocker.auto:
            unlocker.reset_auto_attempt()
            QTimer.singleShot(1200, auto_unlock_if_enabled)
    for text, op, code in [("返回", 4, 2), ("主页", 4, 1), ("任务", 2, 2720), ("亮屏",7,1),("熄屏",7,2),("音量－", 2, 17), ("音量＋", 2, 16)]:
        button = QPushButton(text)
        button.setEnabled(not args.view_only)
        button.clicked.connect(lambda checked=False, op=op, code=code: action_click(op, code))
        bar.addWidget(button)
        action_buttons.append(button)
        if op==7:
            power_buttons.append(button)
    text_button = QPushButton("输入文本")
    text_button.setEnabled(not args.view_only and not args.protected_window_debug)
    def input_text():
        text, okay = QInputDialog.getMultiLineText(window, "输入普通文本", "先点击手机的输入框。不要用此功能输入密码。")
        if okay:
            screen.text(text)
    text_button.clicked.connect(input_text)
    bar.addWidget(text_button)
    layout.addLayout(bar)
    extra_bar=QHBoxLayout()
    wake_lock_button=QPushButton("唤醒锁定：关")
    wake_lock_button.setCheckable(True)
    def toggle_wake_lock(checked):
        try:
            set_wake_lock(checked)
            wake_lock_button.setText("唤醒锁定：开" if checked else "唤醒锁定：关")
        except Exception as error:
            wake_lock_button.blockSignals(True)
            wake_lock_button.setChecked(False)
            wake_lock_button.blockSignals(False)
            status.setText("唤醒锁定失败：%s" % error)
    wake_lock_button.toggled.connect(toggle_wake_lock)
    extra_bar.addWidget(wake_lock_button)
    paste=QPushButton("粘贴")
    paste.setEnabled(not args.view_only and not args.protected_window_debug)
    paste.clicked.connect(lambda: screen.text(QApplication.clipboard().text()))
    extra_bar.addWidget(paste)
    screenshot=QPushButton("截图")
    screenshot.setEnabled(not args.protected_window_debug)
    def take_screenshot():
        if screen.image is None:return
        path,_=QFileDialog.getSaveFileName(window,"保存截图","","PNG (*.png)")
        if path and not screen.image.save(path,"PNG"):status.setText("截图保存失败")
    screenshot.clicked.connect(take_screenshot)
    extra_bar.addWidget(screenshot)
    record=QPushButton("录制")
    record.setEnabled(not args.protected_window_debug)
    def toggle_record():
        if sink.recording:
            sink.stop_recording();record.setText("录制");return
        path,_=QFileDialog.getSaveFileName(window,"保存录像（原始 H.264）","","H264 (*.h264)")
        if path:
            try:sink.start_recording(path);record.setText("停止录制")
            except OSError:status.setText("无法创建录像文件（不会覆盖已有文件）")
    record.clicked.connect(toggle_record)
    extra_bar.addWidget(record)
    layout.addLayout(extra_bar)
    if args.protected_window_debug:
        note=QLabel("受保护调试：禁止录制、文本和剪贴板；请点击手机屏幕键盘。")
        note.setWordWrap(True)
        layout.addWidget(note)
    layout.addWidget(screen, 1)
    layout.addWidget(status)
    window.setCentralWidget(content)
    window.resize(480, 900)
    state=SessionState(args.view_only,args.protected_window_debug)
    events.status.connect(lambda message: status.setText(message) if not state.finished else None)
    def apply_state():
        phase=state.phase
        screen.connection_state=phase=="connected"
        screen.input_enabled=state.input_enabled
        screen.connection_message=("会话已结束\n请点击「重新连接」" if state.finished else
                                   "控制连接已断开\n正在重连，请暂勿操作" if phase=="disconnected" else
                                   "控制已连接，正在等待画面\n若手机熄屏，可点击「亮屏」" if state.control_ready and not state.video_ready else
                                   "正在连接…\n等待视频和控制通道")
        if not screen.input_enabled:
            screen.down=False
        screen.update()
        for button in action_buttons:
            button.setEnabled(state.input_enabled)
        for button in power_buttons:
            button.setEnabled(state.power_enabled)
        if wake_lock_button is not None:
            wake_lock_button.setEnabled(state.control_ready)
        text_button.setEnabled(state.text_enabled)
        paste.setEnabled(state.text_enabled)
        if unlock_button is not None:
            unlock_button.setEnabled(state.input_enabled)
        screenshot.setEnabled(state.media_enabled)
        record.setEnabled(state.media_enabled)
        if phase!="connected" and sink.recording:
            sink.stop_recording()
            record.setText("录制")
    def control_state(connected):
        state.control(connected)
        apply_state()
    def video_state(ready):
        state.video(ready)
        apply_state()
    events.connected.connect(control_state)
    events.video_ready.connect(video_state)
    apply_state()
    events.control_ready.connect(control.start)
    errors = []
    restart_requested = []
    reconnect = QPushButton("重新连接")
    def restart_session():
        restart_requested.append(True)
        window.close()
    reconnect.clicked.connect(restart_session)
    extra_bar.addWidget(reconnect)
    disconnect = QPushButton("断开连接")
    def disconnect_session():
        sink.stop.set()
        restore_wake_lock()
        state.end()
        apply_state()
        status.setText("已断开 · 点击重新连接可恢复")
        control.close()
    disconnect.clicked.connect(disconnect_session)
    extra_bar.addWidget(disconnect)
    privacy = QPushButton("关闭锁屏调试" if args.protected_window_debug else "启用锁屏调试")
    extra_bar.addWidget(privacy)
    def selected_scope(result):
        if sink.stop.is_set():return
        privacy.setEnabled(True)
        if isinstance(result,str):
            QMessageBox.warning(window,"锁屏调试不可用",result)
            return
        pid,windows=result
        sink.stop_recording()
        args.protected_window_debug=True
        args.capture_app_pid=pid
        args.capture_window_id=windows
        args._lockscreen_preset=True
        restart_session()
    events.protected_scope.connect(selected_scope)
    def toggle_privacy():
        if args.protected_window_debug:
            args.protected_window_debug=False
            args.capture_app_pid=None
            args.capture_window_id=None
            args._lockscreen_preset=False
            restart_session()
            return
        if args.record:
            QMessageBox.warning(window,"不能切换","请先关闭命令行录制，再启用锁屏调试。")
            return
        answer=QMessageBox.question(window,"启用锁屏调试？",
                                   "仅为本次虚拟屏申请锁屏窗口豁免，断开后解除。\n将停止录像，并禁用截图、文本和剪贴板。\n不会更改锁屏密码或全局隐私设置。",
                                   QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        sink.stop_recording()
        privacy.setEnabled(False)
        status.setText("正在刷新锁屏窗口元数据…")
        def discover_scope():
            from protected_capture import lockscreen_scope
            try:
                metadata=hdc_call(hdc,target,"shell",'hidumper -s WindowManagerService -a "-a"',timeout=10)
                events.protected_scope.emit(lockscreen_scope(metadata))
            except Exception:
                events.protected_scope.emit("无法确认锁屏窗口；没有启用豁免。")
        threading.Thread(target=discover_scope,daemon=True).start()
    privacy.clicked.connect(toggle_privacy)
    unlock_bar = QHBoxLayout()
    from unlock_controller import UnlockController
    import keychain
    def dump_layout():
        output = hdc_call(hdc, power_target, "shell",
                          "uitest dumpLayout -p /data/local/tmp/harmirror-layout.json >/dev/null 2>&1; cat /data/local/tmp/harmirror-layout.json; rm -f /data/local/tmp/harmirror-layout.json",
                          timeout=15)
        return output if output.strip().startswith("{") or output.strip().startswith("[") else ""
    def is_locked():
        try:
            from protected_capture import lockscreen_scope, ProtectedCaptureError
            from unlock import layout_is_locked
            layout = dump_layout()
            if layout and not layout_is_locked(layout):
                return False
            metadata = hdc_call(hdc, power_target, "shell", 'hidumper -s WindowManagerService -a "-a"', timeout=10)
            lockscreen_scope(metadata)
            return True
        except ProtectedCaptureError:
            return False
        except Exception:
            return True
    unlocker = UnlockController(events, control, dump_layout, lambda: state.input_enabled,
                               is_locked=is_locked, wake=lambda: power(1), power_state=power_state)
    def unlock_state(message):
        status.setText(message)
    unlocker.unlock_events.finished.connect(unlock_state)
    unlocker.unlock_events.status.connect(unlock_state)
    unlock_button = QPushButton("解锁")
    unlock_button.setToolTip("从 macOS 钥匙串读取密码并输入到手机锁屏")
    unlock_button.clicked.connect(lambda: unlocker.start("manual"))
    unlock_bar.addWidget(unlock_button)
    auto_unlock = QPushButton("自动解锁：关")
    auto_unlock.setCheckable(True)
    def toggle_auto(checked):
        unlocker.auto = checked
        auto_unlock.setText("自动解锁：开" if checked else "自动解锁：关")
        if checked and not unlocker.credential_stored():
            auto_unlock.setChecked(False)
            unlocker.auto = False
            auto_unlock.setText("自动解锁：关")
            status.setText("请先录入锁屏密码，再开启自动解锁")
    auto_unlock.toggled.connect(toggle_auto)
    unlock_bar.addWidget(auto_unlock)
    credential_button = QPushButton("录入密码" if not unlocker.credential_stored() else "清除密码")
    def manage_credential():
        if unlocker.credential_stored():
            if QMessageBox.question(window, "清除密码", "从 macOS 钥匙串删除已保存的锁屏密码？",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
                unlocker.forget()
                credential_button.setText("录入密码")
                status.setText("已清除钥匙串中的锁屏密码")
            return
        dialog = QInputDialog(window)
        dialog.setWindowTitle("录入锁屏密码")
        dialog.setLabelText("输入手机锁屏数字密码。只保存到 macOS 钥匙串，不写入文件或日志。")
        dialog.setInputMode(QInputDialog.InputMode.TextInput)
        dialog.setTextEchoMode(QLineEdit.EchoMode.Password)
        dialog.setFixedSize(420, 160)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            secret = dialog.textValue().strip()
            if not secret.isdigit():
                status.setText("锁屏密码必须是数字")
                return
            try:
                unlocker.store(secret)
                credential_button.setText("清除密码")
                status.setText("密码已保存到 macOS 钥匙串")
            except keychain.KeychainError as error:
                status.setText("保存失败：%s" % error)
    credential_button.clicked.connect(manage_credential)
    unlock_bar.addWidget(credential_button)
    layout.addLayout(unlock_bar)
    def auto_unlock_if_enabled():
        if unlocker.auto and state.input_enabled and not unlocker.busy:
            unlocker.start("automatic")
    unlock_poll = QTimer(window)
    unlock_poll.timeout.connect(auto_unlock_if_enabled)
    unlock_poll.start(1500)
    remaining = QLabel()
    extra_bar.addWidget(remaining)
    started = time.monotonic()
    clock = QTimer(window)
    def tick():
        if state.finished:
            remaining.setText("已断开")
            return
        if not args.duration:
            remaining.setText("无时限")
            return
        seconds=max(0,int(args.duration-(time.monotonic()-started)))
        remaining.setText("%02d:%02d"%(seconds//60,seconds%60))
    clock.timeout.connect(tick)
    clock.start(1000)
    tick()
    def ended(message):
        if message:
            errors.append(message)
            status.setText("会话失败：" + message)
            if "capture daemon already owns" in message or "SDK input session owns" in message:
                answer = QMessageBox.question(
                    window, "发现残留会话",
                    "设备上有上一次 harmirror 会话残留。是否清理残留进程并重试？\n"
                    "只会清理 /data/local/tmp/harmirror_* 下由 harmirror 启动的进程。",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    try:
                        from outer_sdk import cleanup_harmirror_daemons
                        count = cleanup_harmirror_daemons(hdc, target)
                        errors.pop()
                        status.setText("已清理 %d 个残留进程，正在重试…" % count)
                        restart_session()
                        return
                    except Exception as cleanup_error:
                        status.setText("清理失败：%s" % cleanup_error)
        else:
            status.setText("会话已结束；可关闭窗口")
        screen.view_only = True
        state.end()
        apply_state()
        sink.stop_recording()
        restore_wake_lock()
        control.close()
    events.ended.connect(ended)
    def capture_thread():
        try:
            if getattr(run_args,"_lockscreen_preset",False):
                from protected_capture import lockscreen_scope
                metadata=hdc_call(hdc,target,"shell",'hidumper -s WindowManagerService -a "-a"',timeout=10)
                run_args.capture_app_pid,run_args.capture_window_id=lockscreen_scope(metadata)
            capture(run_args, hdc, target)
            events.ended.emit("")
        except Exception as error:
            events.ended.emit(str(error))
    thread = threading.Thread(target=capture_thread, daemon=True)
    thread.start()
    def close(event):
        clock.stop()
        sink.stop.set()
        restore_wake_lock()
        control.close()
        sink.stop_recording()
        event.accept()
    window.closeEvent = close
    old_term = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM,lambda signum,frame:window.close())
    window.show()
    window.raise_()
    window.activateWindow()
    screen.setFocus()
    result = app.exec()
    signal.signal(signal.SIGTERM,old_term)
    sink.stop.set()
    restore_wake_lock()
    control.close(wait=True)
    thread.join(timeout=30)
    if thread.is_alive():
        raise RuntimeError("Capture cleanup did not complete; check the device daemon")
    if restart_requested:
        return 77
    if errors:
        raise RuntimeError(errors[-1])
    return result
