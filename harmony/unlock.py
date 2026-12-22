"""Lock-screen unlock by injecting touches on the on-screen keypad.

The PIN is read from the Keychain only for the duration of one unlock and is
never logged, written to disk, or sent as text. Keypad geometry is discovered
from the device layout dump rather than hard-coded, because lock-screen keypad
coordinates differ by device and orientation.
"""
import json
import re
import struct
import time

KEYCODE_ENTER = 2054


class UnlockError(RuntimeError):
    pass


def layout_is_locked(layout):
    if isinstance(layout, (dict, list)):
        layout = json.dumps(layout, ensure_ascii=False)
    return any(marker in str(layout) for marker in (
        "MainPageView_Screen_Lock_Home",
        "BouncerView_Screen_Lock_Home",
        "ScreenLockRootComponent",
    ))


def layout_size(layout):
    if isinstance(layout, str):
        try:
            layout = json.loads(layout)
        except ValueError as error:
            raise UnlockError("layout dump is not valid JSON") from error
    attributes = layout.get("attributes", {}) if isinstance(layout, dict) else {}
    match = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]",
                         str(attributes.get("bounds", "")).replace(" ", ""))
    if not match:
        raise UnlockError("screen bounds not found in layout dump")
    _, _, x2, y2 = map(int, match.groups())
    if x2 <= 0 or y2 <= 0:
        raise UnlockError("invalid screen bounds in layout dump")
    return x2, y2


def reveal_keypad(layout, submit, sleep=time.sleep):
    """Swipe up from the lock screen home page to reveal its PIN keypad."""
    width, height = layout_size(layout)
    x = width // 2
    start = height - max(60, height // 24)
    end = max(height // 3, height // 2)
    submit(1, struct.pack("!III", 1, x, start))
    sleep(0.06)
    submit(1, struct.pack("!III", 2, x, end))
    sleep(0.12)
    submit(1, struct.pack("!III", 3, x, end))
    sleep(0.35)


def keypad_buttons(layout):
    """Map keypad digit -> (x, y) centre from a uitest layout dump.

    Lock-screen keys expose their digit as text or accessible name. Only nodes
    that look like keypad digit keys are accepted; anything ambiguous is an
    error, because guessing would type the wrong PIN.
    """
    if isinstance(layout, str):
        try:
            layout = json.loads(layout)
        except ValueError as error:
            raise UnlockError("layout dump is not valid JSON") from error
    found = {}
    candidates = []

    def visit(node):
        if isinstance(node, list):
            for item in node:
                visit(item)
            return
        if not isinstance(node, dict):
            return
        attributes = node.get("attributes", node)
        label = " ".join(
            str(attributes.get(key, ""))
            for key in ("text", "accessibilityText", "name")
            if attributes.get(key) is not None
        ).strip()
        bounds = attributes.get("bounds") or attributes.get("rect") or ""
        match = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", str(bounds).replace(" ", ""))
        if match and str(attributes.get("clickable", "")).lower() == "true":
            x1, y1, x2, y2 = map(int, match.groups())
            if x2 > x1 and y2 > y1:
                candidates.append((x1, y1, x2, y2))
        if match and re.search(r"(?<!\d)(\d)(?!\d)", label):
            x1, y1, x2, y2 = map(int, match.groups())
            digits = set(re.findall(r"(?<!\d)(\d)(?!\d)", label))
            if len(digits) == 1 and x2 > x1 and y2 > y1:
                digit = int(digits.pop())
                centre = ((x1 + x2) // 2, (y1 + y2) // 2)
                if digit in found and found[digit] != centre:
                    raise UnlockError("ambiguous keypad layout for digit %d" % digit)
                found[digit] = centre
        for child_key in ("children", "childNodes"):
            if node.get(child_key):
                visit(node[child_key])

    visit(layout)
    if len(found) != 10:
        sizes = {}
        for x1, y1, x2, y2 in candidates:
            sizes.setdefault((x2 - x1, y2 - y1), []).append((x1, y1, x2, y2))
        for group in sizes.values():
            columns = sorted({item[0] for item in group})
            rows = sorted({item[1] for item in group})
            if len(group) != 12 or len(columns) != 3 or len(rows) != 4:
                continue
            if any(sum(item[0] == x for item in group) != 4 for x in columns):
                continue
            if any(sum(item[1] == y for item in group) != 3 for y in rows):
                continue
            ordered = sorted(group, key=lambda item: (item[1], item[0]))
            for digit, item in zip((1, 2, 3, 4, 5, 6, 7, 8, 9, None, 0, None), ordered):
                if digit is not None:
                    x1, y1, x2, y2 = item
                    found[digit] = ((x1 + x2) // 2, (y1 + y2) // 2)
            break
    missing = set(range(10)) - set(found)
    if missing:
        raise UnlockError("keypad digit keys not found in layout (missing %s)" % sorted(missing))
    return found


def plan(secret, buttons, enter_point=None):
    """Build the touch sequence without exposing the secret in any message."""
    if not secret or not secret.isdigit():
        raise UnlockError("a numeric PIN is required")
    steps = []
    for digit in secret:
        x, y = buttons[int(digit)]
        steps.append(("down", x, y))
        steps.append(("up", x, y))
        steps.append(("pause", 90))
    if enter_point:
        x, y = enter_point
        steps += [("down", x, y), ("up", x, y)]
    else:
        steps.append(("key", KEYCODE_ENTER))
    return steps


def run_plan(steps, submit, sleep=time.sleep):
    for step in steps:
        kind = step[0]
        if kind == "down":
            submit(1, struct.pack("!III", 1, step[1], step[2]))
        elif kind == "up":
            submit(1, struct.pack("!III", 3, step[1], step[2]))
        elif kind == "key":
            submit(2, struct.pack("!I", step[1]))
        elif kind == "pause":
            sleep(step[1] / 1000.0)


def unlock(load_secret, dump_layout, submit, sleep=time.sleep):
    """Full unlock. Returns the number of digits typed, never the digits."""
    secret = load_secret()
    if not secret:
        raise UnlockError("no lock-screen credential is stored")
    buttons = keypad_buttons(dump_layout())
    steps = plan(secret, buttons)
    run_plan(steps, submit, sleep)
    return len(secret)
