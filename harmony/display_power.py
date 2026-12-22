"""Idempotent display power actions, never a blind Power-key toggle."""
import re

WAKE_LOCK_TIMEOUT = 2147483647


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
