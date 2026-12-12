"""Pure coordinate/key/protocol helpers shared by the interactive window."""
from dataclasses import dataclass


@dataclass
class SessionState:
    view_only: bool = False
    protected: bool = False
    video_ready: bool = False
    control_ready: bool = False
    control_seen: bool = False
    finished: bool = False

    def control(self, ready):
        if self.finished:
            return
        self.control_ready = ready
        self.control_seen = self.control_seen or ready

    def video(self, ready):
        if not self.finished:
            self.video_ready = ready

    def end(self):
        self.finished = True
        self.video_ready = self.control_ready = False

    @property
    def phase(self):
        if self.finished:
            return "disconnected"
        if self.video_ready and (self.view_only or self.control_ready):
            return "connected"
        if self.control_seen and not self.control_ready and not self.view_only:
            return "disconnected"
        return "connecting"

    @property
    def input_enabled(self):
        return self.phase == "connected" and not self.view_only

    @property
    def media_enabled(self):
        return self.phase == "connected" and not self.protected

    @property
    def power_enabled(self):
        # A sleeping panel may not yield a first decoded frame; wake still
        # needs a live control connection, never a disconnected session.
        return self.control_ready and not self.finished and not self.view_only

    @property
    def text_enabled(self):
        return self.input_enabled and not self.protected


def viewport(width, height, remote_width, remote_height):
    if min(width, height, remote_width, remote_height) <= 0:
        raise ValueError("Invalid viewport dimensions")
    scale = min(width / remote_width, height / remote_height)
    w, h = remote_width * scale, remote_height * scale
    return (width - w) / 2, (height - h) / 2, w, h


def map_point(x, y, width, height, remote_width, remote_height, clamp=False):
    left, top, w, h = viewport(width, height, remote_width, remote_height)
    if not clamp and not (left <= x < left + w and top <= y < top + h):
        return None
    x = max(left, min(x, left + w - 0.001))
    y = max(top, min(y, top + h - 0.001))
    return min(remote_width - 1, int((x - left) * remote_width / w)), min(remote_height - 1, int((y - top) * remote_height / h))


def ascii_key(char):
    if len(char) != 1:
        return None
    if "a" <= char.lower() <= "z":
        return (2017 + ord(char.lower()) - ord("a"), char.isupper())
    if "0" <= char <= "9":
        return (2000 + ord(char) - ord("0"), False)
    if char == " ":
        return (2050, False)
    return None
