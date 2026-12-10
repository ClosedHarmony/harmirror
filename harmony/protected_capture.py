"""Opt-in, session-scoped SDK privacy exemptions; never a global flag toggle."""

SUPPORTED_EXTENSION_SHA256 = "05ba3a6893bf518ff7e01ef6dc9ca96a325db2374e36dce80ff22eb179fbc458"


class ProtectedCaptureError(RuntimeError):
    pass


def options(args):
    requested = args.capture_app_pid is not None or bool(args.capture_window_id)
    if not args.protected_window_debug:
        if requested:
            raise ProtectedCaptureError("Window exemptions require --protected-window-debug")
        return []
    if not args.play or args.record:
        raise ProtectedCaptureError("Protected-window debugging is view-only: require --play and do not use --record")
    if not 1 <= args.duration <= 300:
        raise ProtectedCaptureError("Protected-window debugging is limited to 300 seconds per session")
    pid = args.capture_app_pid
    windows = args.capture_window_id or []
    if pid is None or not 1 < pid <= 2147483647 or not 1 <= len(windows) <= 16:
        raise ProtectedCaptureError("Supply one --capture-app-pid and 1 to 16 --capture-window-id values")
    if any(not 0 < window <= 2147483647 for window in windows) or len(windows) != len(set(windows)):
        raise ProtectedCaptureError("Window IDs must be positive, unique 32-bit values")
    # These are parsed by the installed SDK and passed to the platform's
    # SetVirtualScreenSecurityExemption. No application flags are modified.
    return ["-appPid", str(pid), "-windowsId", ",".join(map(str, windows))]


def window_pairs(output):
    pairs = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 4 and all(x.isdigit() for x in fields[1:4]):
            pairs.add((int(fields[2]), int(fields[3])))
    return pairs


def check_window_owner(output, pid, windows):
    present = window_pairs(output)
    if any((pid, window) not in present for window in windows):
        raise ProtectedCaptureError("Requested PID/window pair is not present in WindowManager metadata; refresh IDs")
