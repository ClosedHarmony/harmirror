"""GUI-side unlock coordination: credential, keypad discovery, pacing."""
import threading
import time

from PySide6.QtCore import QObject, Signal

import keychain
import unlock


class UnlockEvents(QObject):
    status = Signal(str)
    finished = Signal(str)


def wait_until_unlocked(is_locked, timeout=4.0, sleep=time.sleep):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_locked():
            return True
        sleep(0.25)
    return not is_locked()


class UnlockController:
    """Reads the Keychain only for the duration of one explicit unlock."""

    def __init__(self, events, control, dump_layout, session_active,
                 is_locked=None, wake=None, power_state=None):
        self.events = events
        self.control = control
        self.dump_layout = dump_layout
        self.session_active = session_active
        self.is_locked = is_locked or (lambda: True)
        self.wake = wake
        self.power_state = power_state
        self.unlock_events = UnlockEvents()
        self.busy = False
        self.auto = False
        self.attempted_lock = False

    def credential_stored(self):
        try:
            return keychain.exists()
        except keychain.KeychainError:
            return False

    def store(self, secret):
        keychain.store(secret)

    def forget(self):
        return keychain.forget()

    def reset_auto_attempt(self):
        self.attempted_lock = False

    def start(self, reason="manual"):
        if self.busy:
            self.unlock_events.status.emit("解锁正在进行中")
            return False
        if reason == "automatic" and self.attempted_lock:
            return False
        if not self.session_active():
            self.unlock_events.status.emit("控制通道未连接，暂不能解锁")
            return False
        self.busy = True
        threading.Thread(target=self._run, args=(reason,), daemon=True).start()
        return True

    def _run(self, reason):
        try:
            if self.power_state and self.power_state() in {"INACTIVE", "SLEEP", "DOZE"}:
                if self.wake:
                    self.wake()
                    time.sleep(0.5)
            if not self.is_locked():
                self.attempted_lock = False
                self.unlock_events.finished.emit("设备已解锁")
                return
            if not self.credential_stored():
                self.unlock_events.finished.emit("尚未录入锁屏密码")
                return
            layout = self.dump_layout()
            if not layout:
                raise unlock.UnlockError("无法读取锁屏布局")
            try:
                buttons = unlock.keypad_buttons(layout)
            except unlock.UnlockError:
                unlock.reveal_keypad(layout, self.control.submit)
                layout = self.dump_layout()
                buttons = unlock.keypad_buttons(layout)
            secret = keychain.load()
            if not secret:
                raise unlock.UnlockError("尚未录入锁屏密码")
            if reason == "automatic":
                self.attempted_lock = True
            steps = unlock.plan(secret, buttons)
            unlock.run_plan(steps, self.control.submit)
            unlocked = wait_until_unlocked(self.is_locked)
            if unlocked:
                self.attempted_lock = False
            self.unlock_events.finished.emit(
                "设备已解锁" if unlocked else "已输入 %d 位密码，设备仍处于锁定状态" % len(secret)
            )
        except (unlock.UnlockError, keychain.KeychainError) as error:
            self.unlock_events.finished.emit("解锁失败：%s" % error)
        except Exception:
            self.unlock_events.finished.emit("解锁失败：未知错误")
        finally:
            self.busy = False
