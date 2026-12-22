#!/usr/bin/env python3
"""Explicit HarmonyOS/Android-container selection for upstream scrcpy.

No freezer writes, container restarts, key injection, or system debugging
changes are performed. This launcher never substitutes a host shell for an
Android device merely because an ADB connection succeeded.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import ipaddress

CONFIG = Path.home() / ".config/harmirror/config.json"
DEVECO_HDC = "/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains/hdc"
SDK_ADB = Path.home() / "Library/Android/sdk/platform-tools/adb"


class Failure(RuntimeError):
    pass


def load_config(path=CONFIG):
    if not path.exists():
        return {}
    config = json.loads(path.read_text())
    allowed = {"hdc", "adb", "scrcpy", "hdc_target", "adb_target", "adb_server_port", "bridge_port"}
    if not isinstance(config, dict) or set(config) - allowed:
        raise Failure("Unknown harmirror configuration fields")
    return config


def tool(name, configured, fallback):
    path = configured or os.environ.get("HARMIRROR_" + name.upper()) or shutil.which(name)
    if not path and Path(fallback).is_file():
        path = str(fallback)
    if not path or not os.access(path, os.X_OK):
        raise Failure("Missing executable: " + name)
    return str(path)


def port(value):
    value = int(value)
    if not 1024 <= value <= 65535:
        raise Failure("Ports must be between 1024 and 65535")
    return value


def run(command, timeout=20, env=None):
    try:
        result = subprocess.run(command, text=True, capture_output=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired as error:
        raise Failure("Command timed out; the Android container may be sleeping") from error
    output = result.stdout + result.stderr
    if result.returncode or "[Fail]" in output:
        raise Failure(output.strip() or "Command failed: " + command[0])
    return result.stdout


def connected_hdc_devices(output):
    devices = []
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[2] == "Connected":
            devices.append((fields[0], fields[1]))
    return devices


def choose_hdc(output, requested=None):
    devices = connected_hdc_devices(output)
    if requested:
        if requested not in [key for key, _ in devices]:
            raise Failure("Requested HDC target is not connected: " + requested)
        return requested
    usb = [key for key, kind in devices if kind == "USB"]
    candidates = usb or [key for key, _ in devices]
    if len(candidates) != 1:
        raise Failure("Choose one connected device explicitly with --hdc-target")
    return candidates[0]


def select_hdc(output, input_fn=input, output_fn=print):
    """List connected HDC targets and let the operator choose one."""
    devices = connected_hdc_devices(output)
    if not devices:
        raise Failure("No connected HDC devices found")
    if len(devices) == 1:
        return devices[0][0]
    output_fn("Connected HDC devices:")
    for index, (target, kind) in enumerate(devices, 1):
        output_fn("  %d) %s (%s)" % (index, target, kind))
    try:
        answer = input_fn("Select a device number or enter an HDC address (IP:port): ").strip()
    except (EOFError, KeyboardInterrupt) as error:
        raise Failure("Choose one connected device with --hdc-target") from error
    if answer.isdigit() and 1 <= int(answer) <= len(devices):
        return devices[int(answer) - 1][0]
    if answer and answer in [target for target, _ in devices]:
        return answer
    raise Failure("Unknown HDC selection: " + answer)


def resolve_hdc(hdc, requested=None, gui=False, interactive=None):
    output=run([hdc,"list","targets","-v"])
    if not requested:
        if interactive is None:
            interactive = sys.stdin.isatty()
        devices = connected_hdc_devices(output)
        if interactive and len(devices) > 1:
            return select_hdc(output)
    try:
        return choose_hdc(output,requested)
    except Failure:
        if not requested:
            if interactive:
                return select_hdc(output)
            raise
        host,separator,number=requested.rpartition(":")
        tcp=False
        if separator and number.isdigit() and 0<int(number)<=65535:
            try:
                ipaddress.IPv4Address(host)
                tcp=True
            except ValueError:
                pass
        if tcp:
            try:
                # Reconnect only the explicitly supplied IP:port, never scan
                # a subnet or toggle device wireless-debugging settings.
                run([hdc,"tconn",requested],timeout=15)
                return choose_hdc(run([hdc,"list","targets","-v"]),requested)
            except Failure:
                pass
        if gui:
            # Show a disconnected GUI instead of silently exiting before a
            # window appears. The capture worker still fails closed on HDC.
            return requested
        raise Failure("Requested HDC endpoint is not connected: "+requested)


def choose_hdc_gui(hdc, requested=None):
    """Choose a connected HDC target or enter a LAN/NetBird IPv4 endpoint."""
    from PySide6.QtWidgets import (
        QApplication, QComboBox, QDialog, QDialogButtonBox, QLabel,
        QLineEdit, QMessageBox, QVBoxLayout,
    )

    app = QApplication.instance() or QApplication([])
    output = run([hdc, "list", "targets", "-v"])
    devices = connected_hdc_devices(output)
    if requested:
        return requested
    if len(devices) == 1:
        default_target = devices[0][0]
    else:
        default_target = ""

    dialog = QDialog()
    dialog.setWindowTitle("选择 HarmonyOS 设备")
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel("选择已连接设备，或输入同一网络中的 HDC 地址（例如 192.168.1.20:9711）。"))
    combo = QComboBox()
    combo.addItem("手动输入网络地址", "")
    for target, kind in devices:
        combo.addItem("%s（%s）" % (target, kind), target)
    if default_target:
        combo.setCurrentIndex(1)
    layout.addWidget(combo)
    address = QLineEdit()
    address.setPlaceholderText("局域网 HDC 地址，例如 192.168.1.20:9711")
    layout.addWidget(address)
    def update_address_mode(index):
        manual = combo.itemData(index) == ""
        address.setVisible(manual)
        address.setEnabled(manual)
        if not manual:
            address.clear()
    combo.currentIndexChanged.connect(update_address_mode)
    update_address_mode(combo.currentIndex())
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    layout.addWidget(buttons)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)

    if dialog.exec() != QDialog.DialogCode.Accepted:
        raise Failure("未选择 HDC 设备")
    selected = combo.currentData() or address.text().strip() or default_target
    if not selected:
        QMessageBox.warning(dialog, "缺少设备地址", "请输入手机的 IP:端口，例如 192.168.1.20:9711。")
        return choose_hdc_gui(hdc)
    try:
        # Verify the address here so an offline TCP target is reported in the
        # chooser instead of failing later inside the capture daemon.
        return resolve_hdc(hdc, selected)
    except Failure as error:
        QMessageBox.warning(
            dialog, "HDC 连接失败",
            "%s\n\n请确认手机端 HDC 仍在监听，且电脑和手机位于同一 Wi‑Fi。" % error,
        )
        return choose_hdc_gui(hdc)


def android_release(output):
    release = output.strip()
    if not release or len(release) > 64 or any(c not in "0123456789.abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-" for c in release):
        raise Failure("Selected ADB endpoint is not a verified Android container; refusing scrcpy server startup")
    return release


def mirror(args, extra, config):
    adb = tool("adb", args.adb or config.get("adb"), SDK_ADB)
    scrcpy = tool("scrcpy", args.scrcpy or config.get("scrcpy"), "/opt/homebrew/bin/scrcpy")
    server = port(args.adb_server_port or config.get("adb_server_port", 5041))
    bridge = port(args.bridge_port or config.get("bridge_port", 5038))
    target = args.adb_target or config.get("adb_target")
    hdc = None
    selected = None
    owned_forward = False
    try:
        if not target:
            hdc = tool("hdc", args.hdc or config.get("hdc"), DEVECO_HDC)
            selected = resolve_hdc(hdc, args.hdc_target or config.get("hdc_target"))
            if args.start_relay:
                run([hdc, "-t", selected, "shell", "/data/local/harmony-services/bin/hsvc start container-adb"])
            forward = "tcp:%d tcp:5556" % bridge
            existing = run([hdc, "-t", selected, "fport", "ls"])
            found = any(selected in line and forward in line for line in existing.splitlines())
            if not found:
                run([hdc, "-t", selected, "fport", "tcp:%d" % bridge, "tcp:5556"])
                owned_forward = True
            target = "127.0.0.1:%d" % bridge
        if not isinstance(target, str) or not target or any(c.isspace() for c in target):
            raise Failure("Invalid ADB endpoint")
        run([adb, "-P", str(server), "connect", target])
        release = android_release(run([adb, "-P", str(server), "-s", target, "shell", "getprop ro.build.version.release"]))
        print("harmirror: Android %s container, ADB %s (server %d)" % (release, target, server), flush=True)
        environment = os.environ.copy()
        environment["ADB"] = adb
        environment["ADB_SERVER_SOCKET"] = "tcp:localhost:%d" % server
        command = [scrcpy, "-s", target]
        if not args.enable_audio:
            command.append("--no-audio")
        if extra and extra[0] == "--":
            extra = extra[1:]
        # Endpoint selection belongs to this launcher, not pass-through flags.
        if any(x in {"-s", "--serial", "-d", "--select-usb", "-e", "--select-tcpip", "--tcpip", "--otg"} or x.startswith(("--serial=", "--tcpip=")) for x in extra):
            raise Failure("Pass device selection to harmirror, not scrcpy")
        return subprocess.call(command + extra, env=environment)
    finally:
        if owned_forward:
            try:
                run([hdc, "-t", selected, "fport", "rm", "tcp:%d" % bridge, "tcp:5556"])
            except Failure as error:
                print("harmirror: forward cleanup failed: " + str(error), file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="outer", choices=["container", "doctor", "outer", "outer-sdk", "control"])
    parser.add_argument("--hdc-target", help="HDC serial or network address such as 100.99.52.94:9711")
    parser.add_argument("--adb-target")
    parser.add_argument("--hdc")
    parser.add_argument("--adb")
    parser.add_argument("--scrcpy")
    parser.add_argument("--adb-server-port", type=port)
    parser.add_argument("--bridge-port", type=port)
    parser.add_argument("--start-relay", action="store_true", help="explicitly start the installed container relay (does not enable boot)")
    parser.add_argument("--enable-audio", action="store_true", help="opt into unverified container audio forwarding")
    parser.add_argument("--sdk-jar", help="locally installed DevEco hosScrcpy archive; never bundled")
    parser.add_argument("--sdk-entry", help="explicit native SDK variant")
    parser.add_argument("--duration", type=int, default=0, help="optional session seconds; 0 means no time limit (default)")
    parser.add_argument("--scale", type=float, default=0.5)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--record", help="outer-sdk raw .h264 output, never overwritten")
    parser.add_argument("--play", action="store_true", help="outer-sdk view-only ffplay window")
    parser.add_argument("--video-hdc-target", help="optional separate connected HDC endpoint for video forwarding")
    parser.add_argument("--tap", nargs=2, type=int, metavar=("X", "Y"))
    parser.add_argument("--swipe", nargs=4, type=int, metavar=("X1", "Y1", "X2", "Y2"))
    parser.add_argument("--velocity", type=int, default=600)
    parser.add_argument("--key", choices=["Home", "Back", "Power"])
    parser.add_argument("--text", help="explicit text input; never reads the clipboard")
    parser.add_argument("--protected-window-debug", action="store_true", help="experimental root, view-only, scoped privacy exemption")
    parser.add_argument("--capture-app-pid", type=int)
    parser.add_argument("--capture-window-id", type=int, action="append")
    parser.add_argument("--viewer", choices=["qt", "ffplay"], default="qt", help="interactive Qt (default) or legacy view-only ffplay")
    parser.add_argument("--view-only", action="store_true", help="disable all input in the Qt window")
    args, extra = parser.parse_known_args(argv)
    if args.mode in ("outer", "outer-sdk") and not args.record and not args.play:
        args.play = True
    config = load_config()
    if args.mode != "control" and any(value is not None for value in (args.tap, args.swipe, args.key, args.text)):
        raise Failure("Input requires a separate harmirror control command; the ffplay window is view-only")
    if args.mode not in ("outer", "outer-sdk") and (args.protected_window_debug or args.capture_app_pid is not None or args.capture_window_id):
        raise Failure("Protected-window options are supported only by outer SDK capture")
    if args.mode == "control":
        if extra:
            raise Failure("Unexpected control arguments")
        from outer_control import control_command, ControlError
        try:
            command = control_command(args)
        except ControlError as error:
            raise Failure(str(error)) from error
        hdc = tool("hdc", args.hdc or config.get("hdc"), DEVECO_HDC)
        target = resolve_hdc(hdc,args.hdc_target or config.get("hdc_target"))
        run([hdc, "-t", target, "shell", command], timeout=20)
        print("harmirror: outer input command completed (content not logged)")
        return 0
    if args.mode in ("outer", "outer-sdk"):
        if extra:
            raise Failure("outer-sdk does not accept scrcpy pass-through flags")
        from outer_sdk import capture, CaptureError
        hdc = tool("hdc", args.hdc or config.get("hdc"), DEVECO_HDC)
        requested_target = args.hdc_target or config.get("hdc_target")
        if args.play and args.viewer == "qt" and not requested_target:
            target = choose_hdc_gui(hdc)
        else:
            target = resolve_hdc(hdc, requested_target, gui=args.play and args.viewer=="qt")
        if not args.hdc_target and not config.get("hdc_target"):
            args.hdc_target = target
        if args.video_hdc_target:
            args.video_hdc_target = resolve_hdc(hdc,args.video_hdc_target,gui=args.play and args.viewer=="qt")
        try:
            if args.play and args.viewer == "qt":
                from gui import launch
                while True:
                    target=resolve_hdc(hdc,args.hdc_target or config.get("hdc_target"),gui=True)
                    if args.video_hdc_target:
                        args.video_hdc_target=resolve_hdc(hdc,args.video_hdc_target,gui=True)
                    result = launch(args, hdc, target)
                    if result != 77:
                        return result
            return capture(args, hdc, target)
        except CaptureError as error:
            raise Failure(str(error)) from error
    if args.mode == "doctor":
        if extra:
            raise Failure("Unexpected doctor arguments")
        for name, configured, fallback in [
            ("adb", args.adb or config.get("adb"), SDK_ADB),
            ("scrcpy", args.scrcpy or config.get("scrcpy"), "/opt/homebrew/bin/scrcpy"),
            ("hdc", args.hdc or config.get("hdc"), DEVECO_HDC),
        ]:
            print(name + ": " + tool(name, configured, fallback))
        print("container: upstream scrcpy through installed relay; outer: interactive Qt + local DevEco SDK (GUI requirements needed)")
        return 0
    return mirror(args, extra, config)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Failure, ValueError, OSError, RuntimeError, ImportError) as error:
        print("harmirror: " + str(error), file=sys.stderr)
        if len(sys.argv) > 1 and sys.argv[1] == "container":
            print("If Android sleeps, open the Android app normally. Never thaw freezer cgroups to run scrcpy.", file=sys.stderr)
        sys.exit(1)
