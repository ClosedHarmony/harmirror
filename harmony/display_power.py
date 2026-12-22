"""Idempotent display power actions, never a blind Power-key toggle."""
import re
import threading

WAKE_LOCK_TIMEOUT = 2147483647
WAKE_LOCK_INTERVAL = 5.0


class WakeLock:
    """Session-scoped wake heartbeat for devices that ignore timeout override."""
    def __init__(self, wake, interval=WAKE_LOCK_INTERVAL):
        self.wake = wake
        self.interval = interval
        self.stop = threading.Event()
        self.thread = None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop.clear()
        self.thread = threading.Thread(target=self._run, name="harmirror-wake-lock", daemon=True)
        self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                self.wake()
            except Exception:
                pass
            self.stop.wait(self.interval)

    def close(self):
        self.stop.set()
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=self.interval + 1)
        self.thread = None


def desired_command(action, state_dump):
    if action not in (1, 2):
        raise ValueError("Unknown display power action")
    match = re.search(r"Current State:\s*(\w+)", state_dump)
    state = match.group(1) if match else None
    if action == 1 and state == "AWAKE":
        return None
    if action == 2 and state in {"INACTIVE", "SLEEP", "DOZE"}:
        return None
    return "power-shell " + ("wakeup" if action == 1 else "suspend")


def wake_lock_command(enabled):
    return "power-shell timeout -o %d" % WAKE_LOCK_TIMEOUT if enabled else "power-shell timeout -r"
