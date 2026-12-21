"""GUI-side unlock coordination: credential, keypad discovery, pacing."""
import threading

from PySide6.QtCore import QObject, Signal

import keychain
import unlock


class UnlockEvents(QObject):
    status = Signal(str)
    finished = Signal(str)


class UnlockController:
    """Reads the Keychain only for the duration of one explicit unlock."""

    def __init__(self, events, control, dump_layout, session_active):
        self.events = events
        self.control = control
        self.dump_layout = dump_layout
        self.session_active = session_active
        self.unlock_events = UnlockEvents()
        self.busy = False
        self.auto = False

    def credential_stored(self):
        try:
            return keychain.exists()
        except keychain.KeychainError:
            return False

    def store(self, secret):
        keychain.store(secret)

    def forget(self):
        return keychain.forget()

    def start(self, reason="manual"):
        if self.busy:
            self.unlock_events.status.emit("解锁正在进行中")
            return False
        if not self.session_active():
            self.unlock_events.status.emit("控制通道未连接，暂不能解锁")
            return False
        if not self.credential_stored():
            self.unlock_events.status.emit("尚未录入锁屏密码")
            return False
        self.busy = True
        threading.Thread(target=self._run, args=(reason,), daemon=True).start()
        return True

    def _run(self, reason):
        try:
            layout = self.dump_layout()
            if not layout:
                raise unlock.UnlockError("无法读取锁屏键盘布局；需要 root USB HDC 通道")
            typed = unlock.unlock(
                keychain.load,
                lambda: layout,
                self.control.submit,
            )
            self.unlock_events.finished.emit("已输入 %d 位密码" % typed)
        except (unlock.UnlockError, keychain.KeychainError) as error:
            self.unlock_events.finished.emit("解锁失败：%s" % error)
        except Exception:
            self.unlock_events.finished.emit("解锁失败：未知错误")
        finally:
            self.busy = False
