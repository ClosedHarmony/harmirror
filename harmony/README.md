# harmirror

**The default outer viewer is now interactive Qt.** See [GUI.md](GUI.md) for
mouse/keyboard control, power/navigation, connection masks, screenshot/record
and the lockscreen-debug switch. `--viewer ffplay` keeps the legacy view-only
path described in older validation notes below.

See [USAGE.md](USAGE.md) for the complete USB, LAN, NetBird, protected-window,
unlock and wake-lock procedures.

HarmonyOS-aware launcher for this scrcpy fork. The Android server and media
protocol remain upstream scrcpy. The launcher distinguishes the Android
container from the outer HarmonyOS ADB/HDC endpoints before deploying a server.

## Install and run (macOS)

```sh
brew install scrcpy
python3 harmony/harmirror.py doctor
python3 harmony/harmirror.py container --hdc-target USB_SERIAL
```

When `--hdc-target` is omitted, harmirror lists connected USB and TCP HDC
devices. One connected device is selected automatically. If several are
connected, choose a numbered entry at the prompt. A NetBird endpoint can be
specified directly, for example `--hdc-target 100.99.52.94:9711`.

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

## Outer HarmonyOS SDK backend

`outer` / `outer-sdk` now uses the person's locally installed DevEco hosScrcpy
extension, not Android scrcpy server. It requires the native system HDC path
with file transfer for SDK deployment. The latest independent `althdc-hdc`
implements video-socket forwarding for the known SDK capture endpoint.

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
freezer manipulated during the capture-only tests. Audio is not implemented. The
SDK payload is proprietary/local and is excluded from Git and releases; retain
and follow the SDK's own terms. Normal privacy/capture restrictions still apply.

## Explicit outer-host input

Separate commands use `uitest uiInput` through the selected HDC endpoint:

```sh
harmirror control --hdc-target NETBIRD_IP:9711 --key Home
harmirror control --hdc-target NETBIRD_IP:9711 --tap 600 1200
harmirror control --hdc-target NETBIRD_IP:9711 --swipe 600 2400 600 1300
harmirror control --hdc-target NETBIRD_IP:9711 --text 'ordinary text'
```

Exactly one operation is required. Coordinates/velocity/text lengths are
bounded; text is shell-quoted as one argument and the launcher does not print
its contents or read the clipboard. HDC/uitest may have their own logs: do not
use this prototype to type secrets. Home and a Settings-page swipe were verified
over independent HDC, including a capture showing the scrolled page.
Tap/text/Power code paths have unit tests but are not yet device-validated.

These are standalone commands. Qt now integrates pointer/keyboard input as
described in [GUI.md](GUI.md); ffplay remains view-only.

## Protected-window debugging (root engineering device only)

An experimental, default-off mode requests the platform's **per-virtual-screen,
per-window** privacy exemption. It is not Android FLAG_SECURE removal and does
not modify app window flags, lockscreen authentication, SELinux, or a global
privacy setting. The installed DevEco SDK passes `-appPid` and `-windowsId` to
`DisplayManager::SetVirtualScreenSecurityExemption`.

```sh
# Metadata only; do not dump password fields or provide password screenshots.
hdc -t USB_SERIAL shell 'hidumper -s WindowManagerService -a "-a"'

harmirror outer --hdc-target USB_SERIAL --play --duration 180 \
  --protected-window-debug --capture-app-pid PID --capture-window-id WINDOW_ID
```

Window IDs change after reboot or window recreation. Supply the owning PID and
each desired window explicitly (at most 16). The launcher validates ownership
against WindowManager metadata, requires an authenticated root HDC endpoint, limits the
session to the selected windows, pins the tested SDK extension hash, and rejects recording.
An optional separate video endpoint must be the authenticated althdc endpoint
on the current NetBird interface. No wildcard/global exemption is offered.

The user confirmed that this mode displayed previously invisible lockscreen
content on the HarmonyOS 7 engineering phone. The test did not request or inject
a PIN, and recording was disabled. This does not establish support
for all password keyboards, private app windows, DRM surfaces, or retail devices.
Privacy-mask mode 0/1 alone only chooses full-screen versus regional blacking;
it is not an exemption.

Exemptions live only in the capture virtual screen and disappear when that
screen/daemon is destroyed. Cleanup stops only our own SDK daemon and removes
our forwards/files. The SDK may itself log PID/window metadata; the launcher
does not log image contents. Keep this opt-in feature confined to your own
authorized engineering/debugging sessions.

The ffplay window is still **not clickable remote control**. Use the default
Qt viewer for pointer input. Do not type a password into a terminal command or
send one in chat for testing.

Static screens need small probe sizes and must retain their initial IDR. The
player uses `-probesize 32 -analyzeduration 0` and deliberately avoids FFmpeg's
`nobuffer`, which previously discarded the only useful startup frame and showed
only a Dock icon. The user confirmed an actual visible window after this change.

## Video over independent HDC

With current `ClosedHarmony/althdc`, a hybrid setup avoids system HDC for the
video stream:

```sh
hdc tconn NETBIRD_IP:9711
harmirror outer --hdc-target USB_SERIAL --video-hdc-target NETBIRD_IP:9711 \
  --play --duration 60
```

The USB target still performs SDK file deployment/launch/ownership checks; the
NetBird HDC target carries the gRPC video data through the abstract capture
socket. No system wireless debugging is enabled. The supervised 9711 backend
was updated and verified with bounded playback and recording, and temporary
test forwards/daemons were removed. Fully wireless SDK initialization and
integrated mouse control are future work.

See [RELATED-PROJECTS.md](RELATED-PROJECTS.md) for the source review of HdcMirror,
HLink, uniscrcpy and other outer-host approaches, including the official DevEco
hosScrcpy archive already available locally and its redistribution boundary.

Run launcher tests with `python3 -m unittest discover -s harmony -p 'test_*.py'`.
