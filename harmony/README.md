# harmirror

HarmonyOS-aware launcher for this scrcpy fork. The Android server and media
protocol remain upstream scrcpy. The launcher distinguishes the Android
container from the outer HarmonyOS ADB/HDC endpoints before deploying a server.

## Install and run (macOS)

```sh
brew install scrcpy
python3 harmony/harmirror.py doctor
python3 harmony/harmirror.py container --hdc-target USB_SERIAL
```

Install a convenient user-local command (the repository must remain at its
current location):

```sh
python3 harmony/install-launcher.py
harmirror container --hdc-target USB_SERIAL
```

This uses the existing container relay at outer loopback port 5556 and HDC
forwarding to host loopback 5038. The ADB server is isolated on 5041. An installed
`ClosedHarmony/althdc` relay is required. Start it explicitly if necessary:

```sh
python3 harmony/harmirror.py container --hdc-target USB_SERIAL --start-relay
```

The flag starts the relay but does not enable its boot entry, start Android,
change system debugging settings, inject authorization keys, or write freezer
state. Open an Android app through Zhuoyitong normally before connecting.

For an existing direct container ADB endpoint:

```sh
python3 harmony/harmirror.py container --adb-target NETBIRD_IP:5556
```

Only use a verified container endpoint, not the outer althdc ADB port.
Pass upstream scrcpy options after `--`:

```sh
python3 harmony/harmirror.py container --hdc-target USB_SERIAL -- \
  --max-size=720 --max-fps=15
```

Audio is disabled by default because it is not yet verified on this container.
`--enable-audio` opts in. The launcher leaves an existing HDC forward untouched;
only a forward it creates is removed when scrcpy exits. Do not stop the global
ADB server to clean up a single device.

## Configuration and PATH

Optional `~/.config/harmirror/config.json`:

```json
{
  "hdc_target": "USB_SERIAL",
  "adb_server_port": 5041,
  "bridge_port": 5038
}
```

Optional executable fields: `hdc`, `adb`, `scrcpy`. Environment overrides are
`HARMIRROR_HDC`, `HARMIRROR_ADB`, and `HARMIRROR_SCRCPY`. Credentials do not
belong in this file. On macOS, PATH needs `/opt/homebrew/bin` and
`$HOME/Library/Android/sdk/platform-tools` in the terminal environment.

## Scope and validation

Validated: Homebrew scrcpy 5.0.1, Android 16 container, hardware H.264 encoding,
display 0, and an 8-second bounded recording. The recording contains decodable
326x720 H.264 frames showing an actual Android app, not a black screen. Static
screens may emit few frames; the container is not the outer HarmonyOS desktop.

Not verified: audio, interactive mouse/key injection, long-term suspension,
multiple virtual displays, and direct NetBird container ADB mirroring. Tests do
not change platform sleep state, reboot Android, or stop unrelated services.

## Outer HarmonyOS SDK backend (view-only)

`outer` / `outer-sdk` now uses the person's locally installed DevEco hosScrcpy
extension, not Android scrcpy server. It requires the native system HDC path
with `fport`; the current independent `althdc-hdc` command-shell prototype does
not yet implement video-socket forwarding.

Install gRPC in a private environment (Python 3.13 tested):

```sh
python3.13 -m venv ~/.local/share/harmirror/venv
~/.local/share/harmirror/venv/bin/python -m pip install -r harmony/requirements-outer.txt
python3 harmony/install-launcher.py
harmirror outer --hdc-target USB_SERIAL --play --duration 60
```

For a bounded raw Annex-B recording:

```sh
harmirror outer --hdc-target USB_SERIAL --duration 10 --record outer.h264
ffprobe outer.h264
```

`--record` refuses to overwrite an existing file. `--sdk-jar` or
`HARMIRROR_HOS_SCRCPY_JAR` locates a different local archive. Default location:
`/Applications/DevEco-Studio.app/Contents/plugins/screen-mirroring/lib/hosScrcpy-1.0.20-beta.jar`.
`--sdk-entry` selects an explicit native variant; the tested 6.8 variant is the
default, without assuming its name equals the phone's kernel version.

The launcher first refuses an already-running capture service. It deploys a
uniquely named library in its own temporary directory, verifies the native
daemon owns `scrcpy_grpc_socket`, forwards only to host loopback, and decodes
bounded gRPC H.264 frames. `uitest` resolves extension names relative to
`/data/local/tmp`, not cwd. Cleanup only stops this unique extension and removes
this session's forward/files; it does not kill other uitest or DevEco sessions.

Validated on the root HarmonyOS 7 engineering phone: 10-second capture yielded
17 messages/150162 bytes; FFmpeg decoded actual outer-host application content
as 1256x2760 H.264. An 8-second ffplay run yielded 14 messages/126959 bytes.
Static screens are update-driven, so these counts are not a measured live FPS.
The SDK retained full-resolution output even with `--scale=0.5`; scale/fps flags
are requested parameters, not verified guarantees. ffplay scales the desktop
view to 900 pixels high.

No HAP was installed, input injected, security setting changed, or container
freezer manipulated. Audio and outer-host control are not implemented. The
SDK payload is proprietary/local and is excluded from Git and releases; retain
and follow the SDK's own terms. Normal privacy/capture restrictions still apply.

See [RELATED-PROJECTS.md](RELATED-PROJECTS.md) for the source review of HdcMirror,
HLink, uniscrcpy and other outer-host approaches, including the official DevEco
hosScrcpy archive already available locally and its redistribution boundary.

Run launcher tests with `python3 -m unittest discover -s harmony -p 'test_*.py'`.
