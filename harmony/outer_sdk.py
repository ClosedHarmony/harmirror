"""Opt-in outer HarmonyOS capture using a locally installed DevEco extension.

SDK binaries are never bundled. HDC stays on an explicitly selected device;
only our uniquely named extension/forward is cleaned up. No input is injected.
"""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
import tempfile
import time
import uuid
import threading
from zipfile import ZipFile

SOCKET_NAME = "scrcpy_grpc_socket"
DEFAULT_JAR = Path("/Applications/DevEco-Studio.app/Contents/plugins/screen-mirroring/lib/hosScrcpy-1.0.20-beta.jar")
DEFAULT_ENTRY = "libscrcpy/libscrcpy_server_unix_6.8-20260801.z.so"
MAX_MESSAGE = 8 * 1024 * 1024


class CaptureError(RuntimeError):
    pass


def read_varint(data, position):
    value = 0
    for shift in range(0, 70, 7):
        if position >= len(data):
            raise CaptureError("Truncated protobuf varint")
        byte = data[position]
        position += 1
        if shift == 63 and byte > 1:
            raise CaptureError("Protobuf varint overflow")
        value |= (byte & 127) << shift
        if not byte & 128:
            return value, position
    raise CaptureError("Invalid protobuf varint")


def parse_fields(data):
    if len(data) > MAX_MESSAGE:
        raise CaptureError("Oversized capture message")
    position = 0
    result = []
    while position < len(data):
        if len(result) >= 256:
            raise CaptureError("Too many protobuf fields")
        tag, position = read_varint(data, position)
        number, wire = tag >> 3, tag & 7
        if number == 0:
            raise CaptureError("Invalid protobuf field")
        if wire == 0:
            value, position = read_varint(data, position)
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            if size > len(data) - position:
                raise CaptureError("Truncated protobuf fixed field")
            value = data[position:position + size]
            position += size
        elif wire == 2:
            size, position = read_varint(data, position)
            if size > len(data) - position:
                raise CaptureError("Truncated protobuf byte field")
            value = data[position:position + size]
            position += size
        else:
            raise CaptureError("Unsupported protobuf wire type")
        result.append((number, wire, value))
    return result


def decode_frame(message):
    payload = {}
    for number, wire, entry in parse_fields(message):
        if number != 3 or wire != 2:
            continue
        key, value = None, None
        for field, kind, item in parse_fields(entry):
            if field == 1 and kind == 2:
                key = item.decode("utf-8")
            elif field == 2 and kind == 2:
                value = item
        if key is None or value is None or key in payload:
            raise CaptureError("Invalid capture map entry")
        values = {}
        for field, kind, item in parse_fields(value):
            if (field, kind) in ((1, 0), (5, 2)):
                if field in values:
                    raise CaptureError("Duplicate capture value")
                values[field] = item
        payload[key] = values
    data = payload.get("data", {}).get(5)
    if not isinstance(data, bytes) or not data:
        raise CaptureError("Capture response has no H.264 data")
    length = payload.get("len", {}).get(1)
    if length is not None and length != len(data):
        raise CaptureError("Capture data length mismatch")
    return data, payload.get("pts", {}).get(1), payload.get("flags", {}).get(1)


def extension_pids(output, library):
    result = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 9 or not fields[1].isdigit():
            continue
        command = fields[7:]
        if Path(command[0]).name != "uitest":
            continue
        if "--extension-name" in command:
            index = command.index("--extension-name")
            if index + 1 < len(command) and command[index + 1] == library:
                result.add(int(fields[1]))
    return result


def harmirror_process_pids(output):
    """Return only SDK processes launched from harmirror's private directory."""
    result = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 8 or not fields[1].isdigit():
            continue
        if "uitest" in fields[7:] and any(
            "/data/local/tmp/harmirror_" in token or
            token.startswith("harmirror_") or
            "/harmirror_" in token
            for token in fields[7:]
        ):
            result.add(int(fields[1]))
    return result


def cleanup_harmirror_daemons(hdc, target):
    """Stop stale daemons owned by this tool and remove their private files."""
    pids = harmirror_process_pids(hdc_call(hdc, target, "shell", "ps -ef"))
    for pid in pids:
        hdc_call(hdc, target, "shell", "kill -9 %d" % pid)
    if pids:
        hdc_call(hdc, target, "shell", "rm -rf /data/local/tmp/harmirror_*")
    return len(pids)


def verify_owner(hdc, target, pids, socket_name=SOCKET_NAME):
    # /proc/net/unix inode must be open by one of our extension processes.
    # This prevents invoking onEnd on another client's capture service.
    listing = hdc_call(hdc, target, "shell", "cat /proc/net/unix")
    inodes = set()
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[-1] in ("@" + socket_name, socket_name):
            inodes.add(parts[6])
    if len(inodes) != 1:
        return False
    inode = next(iter(inodes))
    if not inode.isdigit():
        return False
    for pid in pids:
        output = hdc_call(hdc, target, "shell", "ls -l /proc/%d/fd" % pid)
        if "socket:[%s]" % inode in output:
            return True
    return False


def hdc_call(hdc, target, *arguments, timeout=20):
    try:
        result = subprocess.run([hdc, "-t", target, *arguments], text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise CaptureError("HDC timed out") from error
    if result.returncode or "[Fail]" in result.stdout:
        raise CaptureError((result.stdout + result.stderr).strip())
    return result.stdout


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def remove_forward(hdc, target, port, socket_name):
    """An already-removed owned rule is success; other errors stay visible."""
    local, remote = "tcp:%d" % port, "localabstract:" + socket_name
    try:
        hdc_call(hdc, target, "fport", "rm", local, remote)
    except CaptureError as error:
        expected = "[Fail]Remove forward ruler failed, ruler is not exist %s %s" % (local, remote)
        if str(error).strip() != expected:
            raise


def disconnected_device(error):
    return str(error).strip() in {
        "[Fail][E001005] Device not found or connected",
        "[Fail]No target available",
    }


def protected_endpoint_rows(hdc, target):
    """Validate the selected HDC endpoint for scoped protected capture."""
    listing = hdc_call(hdc, target, "list", "targets", "-v")
    if hdc_call(hdc, target, "shell", "id -u").strip() != "0":
        raise CaptureError("Protected-window debug requires an authenticated root HDC endpoint")
    return [line.split() for line in listing.splitlines()]


def capture(args, hdc, target):
    from protected_capture import options, check_window_owner, ProtectedCaptureError, SUPPORTED_EXTENSION_SHA256
    try:
        protected_options = options(args)
    except ProtectedCaptureError as error:
        raise CaptureError(str(error)) from error
    try:
        import grpc
    except ImportError as error:
        raise CaptureError("Install harmony/requirements-outer.txt into the harmirror virtualenv before using outer-sdk") from error
    jar = Path(args.sdk_jar or os.environ.get("HARMIRROR_HOS_SCRCPY_JAR", DEFAULT_JAR))
    if not jar.is_file():
        raise CaptureError("Local DevEco hosScrcpy JAR not found: " + str(jar))
    duration = args.duration
    if duration < 0 or not 0.2 <= args.scale <= 1 or not 1 <= args.fps <= 60:
        raise CaptureError("Capture duration/scale/fps out of range")
    destination = Path(args.record).resolve() if args.record else None
    if destination is None and not args.play:
        raise CaptureError("Choose --record FILE.h264 or --play explicitly")
    if destination and destination.suffix.lower() not in (".h264", ".264"):
        raise CaptureError("outer-sdk records raw Annex-B H.264; use a .h264 suffix")
    sink = getattr(args, "_gui_sink", None)
    gui_control = getattr(args, "_gui_control", False)
    ffplay = shutil.which("ffplay") or "/opt/homebrew/bin/ffplay"
    if args.play and sink is None and not os.access(ffplay, os.X_OK):
        raise CaptureError("ffplay is required for outer-sdk --play")
    cleanup_harmirror_daemons(hdc, target)
    existing = hdc_call(hdc, target, "shell", "cat /proc/net/unix")
    if SOCKET_NAME in existing:
        raise CaptureError("A capture daemon already owns scrcpy_grpc_socket; close its session yourself")
    if gui_control and "uitest_socket" in existing:
        raise CaptureError("An existing SDK input session owns uitest_socket; close it before interactive use")
    token = uuid.uuid4().hex
    remote = "/data/local/tmp/harmirror_" + token
    library = "libharmirror_" + token + ".z.so"
    # uitest resolves --extension-name relative to /data/local/tmp, not cwd.
    extension_arg = Path(remote).name + "/" + library
    port = available_port()
    video_target = args.video_hdc_target or target
    if protected_options:
        device_rows = protected_endpoint_rows(hdc, target)
        if video_target != target:
            if not any(len(row) >= 3 and row[0] == video_target and row[2] == "Connected"
                       for row in device_rows):
                raise CaptureError("Protected video HDC endpoint is not connected")
            if hdc_call(hdc, video_target, "shell", "id -u").strip() != "0":
                raise CaptureError("Protected video requires an authenticated root HDC endpoint")
        metadata = hdc_call(hdc, target, "shell", 'hidumper -s WindowManagerService -a "-a"')
        try:
            check_window_owner(metadata, args.capture_app_pid, args.capture_window_id)
        except ProtectedCaptureError as error:
            raise CaptureError(str(error)) from error
    owns_forward = False
    owns_control_forward = False
    control_name = "uitest_socket"
    control_port = available_port() if gui_control else None
    stop_done = threading.Event()
    owns_directory = False
    channel = None
    stream = None
    output = None
    player = None
    pids = set()
    input_pids = set()
    input_extension_arg = Path(remote).name + "/agent.z.so"
    stats = {"frames": 0, "bytes": 0, "configuration_frames": 0, "keyframes": 0}
    try:
        if destination:
            output = destination.open("xb")
        with tempfile.TemporaryDirectory(prefix="harmirror-sdk-") as directory:
            local = Path(directory) / library
            with ZipFile(jar) as archive:
                entry = archive.getinfo(args.sdk_entry or DEFAULT_ENTRY)
                if entry.file_size > 64 * 1024 * 1024:
                    raise CaptureError("SDK extension exceeds size bound")
                local.write_bytes(archive.read(entry))
            stats["extension_sha256"] = hashlib.sha256(local.read_bytes()).hexdigest()
            if protected_options and stats["extension_sha256"] != SUPPORTED_EXTENSION_SHA256:
                raise CaptureError("Protected-window parameters are not verified for this SDK extension; refusing unknown binary")
            hdc_call(hdc, target, "shell", "mkdir -m 700 " + shlex.quote(remote))
            owns_directory = True
            hdc_call(hdc, target, "file", "send", str(local), remote + "/" + library)
            if gui_control:
                agent = Path(directory) / "agent.z.so"
                with ZipFile(jar) as archive:
                    try:
                        agent_entry=archive.getinfo("uitest_agent_1.2.6.so")
                    except KeyError as error:
                        raise CaptureError("Local SDK archive has no supported uitest input agent") from error
                    if agent_entry.file_size>64*1024*1024:
                        raise CaptureError("SDK input agent exceeds size bound")
                    agent.write_bytes(archive.read(agent_entry))
                hdc_call(hdc, target, "file", "send", str(agent), remote + "/agent.z.so")
        command = (
            "cd %s && exec uitest start-daemon singleness --extension-name %s "
            "-scale %s -frameRate %d -bitRate 8000000 -p 5000 -iFrameInterval 2000"
        ) % (shlex.quote(remote), shlex.quote(extension_arg), args.scale, args.fps)
        if protected_options:
            command += " " + " ".join(shlex.quote(value) for value in protected_options)
        launch = "setsid /bin/sh -c %s >%s 2>&1 </dev/null &" % (
            shlex.quote(command), shlex.quote(remote + "/daemon.log"))
        hdc_call(hdc, target, "shell", launch)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if sink and sink.stop.is_set():
                return 0
            pids |= extension_pids(hdc_call(hdc, target, "shell", "ps -ef"), extension_arg)
            if SOCKET_NAME in hdc_call(hdc, target, "shell", "cat /proc/net/unix"):
                break
            time.sleep(0.3)
        else:
            log = hdc_call(hdc, target, "shell", "cat " + shlex.quote(remote + "/daemon.log"))
            raise CaptureError("SDK daemon did not become ready: " + log[-4000:])
        owner_verified = False
        owner_deadline = time.monotonic() + 2.0
        while time.monotonic() < owner_deadline:
            pids |= extension_pids(hdc_call(hdc, target, "shell", "ps -ef"), extension_arg)
            if pids and verify_owner(hdc, target, pids):
                owner_verified = True
                break
            time.sleep(0.2)
        if not owner_verified:
            raise CaptureError("Capture socket appeared without a verified daemon owner")
        hdc_call(hdc, video_target, "fport", "tcp:%d" % port, "localabstract:" + SOCKET_NAME)
        owns_forward = True
        if gui_control:
            input_command = "exec uitest start-daemon singleness --extension-name " + shlex.quote(input_extension_arg)
            hdc_call(hdc, target, "shell", "setsid /bin/sh -c %s >%s 2>&1 </dev/null &" % (
                shlex.quote(input_command), shlex.quote(remote + "/input.log")))
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if sink and sink.stop.is_set():
                    return 0
                input_pids |= extension_pids(hdc_call(hdc, target, "shell", "ps -ef"), input_extension_arg)
                if control_name in hdc_call(hdc, target, "shell", "cat /proc/net/unix"):
                    break
                time.sleep(0.3)
            else:
                raise CaptureError("SDK input agent did not become ready")
            input_owner_verified = False
            input_owner_deadline = time.monotonic() + 2.0
            while time.monotonic() < input_owner_deadline:
                input_pids |= extension_pids(hdc_call(hdc, target, "shell", "ps -ef"), input_extension_arg)
                if input_pids and verify_owner(hdc, target, input_pids, control_name):
                    input_owner_verified = True
                    break
                time.sleep(0.2)
            if not input_owner_verified:
                raise CaptureError("SDK input socket has no verified owner")
            hdc_call(hdc, video_target, "fport", "tcp:%d" % control_port, "localabstract:" + control_name)
            owns_control_forward = True
            sink.control_port(control_port)
        if args.play and sink is None:
            # Static screens may send only one IDR and a few tiny frames. Do
            # not discard the probe's IDR with nobuffer, or await megabytes.
            player = subprocess.Popen([ffplay, "-loglevel", "warning", "-probesize", "32", "-analyzeduration", "0", "-flags", "low_delay",
                                       "-framedrop", "-vf", "scale=-2:900", "-window_title", "harmirror — outer HarmonyOS", "-f", "h264", "-i", "pipe:0"],
                                      stdin=subprocess.PIPE)
        channel = grpc.insecure_channel("127.0.0.1:%d" % port, options=[("grpc.max_receive_message_length", MAX_MESSAGE)])
        try:
            grpc.channel_ready_future(channel).result(timeout=10)
        except grpc.FutureTimeoutError as error:
            raise CaptureError("SDK gRPC channel did not become ready") from error
        method = channel.unary_stream("/ScrcpyService/onStart", request_serializer=lambda b: b, response_deserializer=lambda b: b)
        if sink:
            def request_idr():
                try:
                    channel.unary_unary("/ScrcpyService/onRequestIDRFrame",request_serializer=lambda b:b,response_deserializer=lambda b:b)(b"",timeout=3)
                except Exception:
                    sink.events.status.emit("关键帧请求失败，正在等待下一关键帧")
            sink.request_idr = request_idr
        stream = method(b"", timeout=duration or None)
        if sink:
            def cancel_on_stop():
                while not stop_done.wait(0.1):
                    if sink.stop.is_set():
                        stream.cancel()
                        return
            threading.Thread(target=cancel_on_stop, daemon=True).start()
        print("harmirror: outer SDK capture, %s; %s" % ("no time limit" if not duration else "%ds" % duration,"interactive input" if gui_control else "view-only"), flush=True)
        if protected_options:
            print("harmirror: requested a scoped virtual-screen exemption; effectiveness is experimental, recording disabled", flush=True)
        try:
            for message in stream:
                data, pts, flags = decode_frame(message)
                if protected_options and stats["frames"] == 0:
                    for pid in pids:
                        log = hdc_call(hdc, target, "shell", "hilog -x -P %d" % pid)
                        if "set virtual screen skip privacy windows failed" in log:
                            raise CaptureError("Platform rejected the requested privacy exemption")
                stats["frames"] += 1
                stats["bytes"] += len(data)
                stats["configuration_frames"] += int(flags == 8)
                stats["keyframes"] += int(flags == 2)
                if output:
                    output.write(data)
                if sink:
                    if sink.stop.is_set():
                        break
                    sink.feed(data, flags)
                if player:
                    if player.poll() is not None:
                        break
                    player.stdin.write(data)
                    player.stdin.flush()
        except grpc.RpcError as error:
            if error.code() not in (grpc.StatusCode.DEADLINE_EXCEEDED, grpc.StatusCode.CANCELLED):
                raise CaptureError("Capture RPC failed: " + error.code().name) from error
        if not stats["frames"] and not (sink and sink.stop.is_set()):
            raise CaptureError("No video frames received; SDK compatibility is not established")
        print(json.dumps(stats, indent=2), flush=True)
        return 0
    finally:
        stop_done.set()
        if stream:
            stream.cancel()
        if channel:
            try:
                if verify_owner(hdc, target, pids):
                    channel.unary_unary("/ScrcpyService/onEnd", request_serializer=lambda b: b, response_deserializer=lambda b: b)(b"", timeout=3)
            except Exception:
                pass
            channel.close()
        if output:
            output.close()
        if player:
            try:
                try:
                    player.stdin.close()
                except BrokenPipeError:
                    pass
                try:
                    player.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    player.terminate()
                    player.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired) as error:
                print("Player cleanup failed:", error, flush=True)
        if owns_forward:
            try:
                remove_forward(hdc, video_target, port, SOCKET_NAME)
            except CaptureError as error:
                print("Forward cleanup failed:", error, flush=True)
        if owns_control_forward:
            try:
                remove_forward(hdc, video_target, control_port, control_name)
            except CaptureError as error:
                print("Control forward cleanup failed:", error, flush=True)
        if owns_directory:
            try:
                # Re-identify by our unique extension argument. Never kill all
                # uitest processes or a different tool's existing daemon.
                current = extension_pids(hdc_call(hdc, target, "shell", "ps -ef"), extension_arg)
                for pid in current:
                    hdc_call(hdc, target, "shell", "kill -9 %d" % pid)
                input_current = extension_pids(hdc_call(hdc, target, "shell", "ps -ef"), input_extension_arg)
                for pid in input_current:
                    hdc_call(hdc, target, "shell", "kill -9 %d" % pid)
                hdc_call(hdc, target, "shell", "rm -f %s %s %s %s; rmdir %s" % (
                    shlex.quote(remote + "/" + library), shlex.quote(remote + "/daemon.log"), shlex.quote(remote + "/agent.z.so"),
                    shlex.quote(remote + "/input.log"), shlex.quote(remote)))
            except (CaptureError, OSError) as error:
                if disconnected_device(error):
                    print("Device disconnected: SDK daemon cleanup could not be verified. "
                          "Reconnect the device and inspect the session directory: " + remote, flush=True)
                else:
                    print("SDK daemon cleanup failed:", error, flush=True)
