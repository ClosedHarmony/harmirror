# Interactive outer HarmonyOS window

The default `outer` viewer is now Qt, not ffplay. Container mode still uses
upstream scrcpy; Android and outer HarmonyOS remain separate backends.

## Start

```sh
~/.local/share/harmirror/venv/bin/python -m pip install -r harmony/requirements-outer.txt
python3 harmony/install-launcher.py
harmirror outer --hdc-target USB_SERIAL
```

For video and input through an authenticated LAN or NetBird HDC endpoint:

```sh
harmirror outer --hdc-target USB_SERIAL --video-hdc-target NETBIRD_IP:9711
```

USB or an authenticated network HDC can deploy and start the local DevEco SDK
payloads. Only the explicit TCP endpoint is reconnected. There is no subnet
scan or system wireless-debugging change. Connection failure is displayed in
the GUI.

Normal and protected sessions have no default time limit. Use `--duration N`
only when a bounded session is wanted; `--duration 0` means unlimited.
`重新连接` explicitly starts a clean session. `断开连接` cancels capture/input
without closing the window.

## Controls

- Left click/hold and drag: native touch down/move/up, including long press.
- Right click / Escape: Back. Wheel: bounded swipe at the pointer location.
- Toolbar: Back, Home, Recent Tasks, display wake/suspend and volume.
- ASCII keyboard, Enter, Backspace, Delete, Tab and arrows: native key events.
- `输入文本`: explicit batch/Unicode into the last focused field.
- `粘贴` or Ctrl/Command+V: local clipboard is read only for that explicit action.
- Screenshot: user-selected PNG, disabled in protected sessions.
- Recording: user-selected raw `.h264`, refuses overwrite, requests/waits for
  an IDR before writing video; disabled in protected sessions.

No automatic clipboard synchronization is performed. Ctrl+C is forwarded to
the phone, not copied back to the computer. Audio, automatic phone-to-host
clipboard retrieval and fully wireless initialization remain unsupported.

Recent Tasks uses `KEYCODE_APPSELECT=2720`, not the unsuccessful `2210` virtual
multitask key. Power buttons query the current state and call explicit
`power-shell wakeup`/`suspend` through the authorized setup HDC shell.

## Connection state

Input starts disabled. Normal control mode needs both a decoded frame and a
connected SDK input channel. View-only mode never enables input.

Display power buttons are the narrow exception while waiting for the first
frame: they require an already-live control connection, allowing a sleeping
phone to be woken. A disconnected/finished session disables them too.

Disconnect covers the last frame with a dark overlay and message. Input, text,
screenshot and record buttons are disabled; unsent input is dropped, and held
touch is released by connection cleanup. Recovery only enables controls if the
video/session is active. A late callback cannot revive a finished session.

Static screens legitimately send few/no new frames and are not declared
disconnected just for being static. Transport failure, expiry and explicit
disconnect cause the overlay.

If HDC disconnects during cleanup, the tool cannot verify device-daemon removal
and reports the exact session directory for inspection after reconnection. An
owned forward already removed by HDC is treated as cleaned; permissions and
other cleanup failures remain errors. A capture RPC `UNAVAILABLE` is still a
disconnection, not a successful recording/session completion.

## Protected-window mode

Click `启用锁屏调试` and confirm explicitly. The GUI selects only main-display
SCB lockscreen windows from metadata, validates a unique PID, stops recording,
reconnects without adding a time limit. It does not exempt other
apps or change global security/lockscreen authentication. `关闭锁屏调试` starts
ordinary capture again. This setting is off in each fresh ordinary command.

Protected mode disables screenshot, recording, clipboard, text entry and ASCII
typing. Use the visible phone keypad via pointer input if needed. No password
is requested or should be supplied in terminal arguments/chat. The SDK may log
its own metadata, so this is not a claim that system logs never contain input
details. The user confirmed previously black lockscreen content was visible.

If a protected page is black in ordinary mode, that is expected privacy
enforcement, not necessarily a decoder or connection failure.

## Implementation and boundaries

Video uses a bounded latest-frame PyAV decoder and Qt painting. GUI work is on
the main thread; capture/input have separate workers. Coordinates map into the
actual letterboxed frame, adapt to resizing and reject black-bar clicks. Input
queues are bounded and motion events are coalesced.

Input uses the person's signed SDK `uitest_agent_1.2.6.so`, deployed with a
unique extension argument, and its abstract Unix `uitest_socket`. Forwarding is
only to host loopback or authenticated overlay-bound althdc-HDC. Text goes in
socket RPC data, never a remote shell command line. The GUI does not print text
or poll the clipboard. A custom wrapper was rejected by XPM and was removed
from the shipping path; no XPM/SELinux/code-signing protection was disabled.

SDK binaries, credentials, screenshots and recordings are excluded from Git.
The legacy view-only player remains selectable with `--viewer ffplay`.

## Validation

- User confirmed video, pointer click/drag, Back/Home, wake/suspend, disconnect
  overlay, disabled controls and reconnection.
- User confirmed `uitest uiInput keyEvent 2720` opened Recent Tasks; Qt now uses
  that code via the SDK API.
- SDK Driver creation and read-only queries passed on-device; PyAV decoded
  actual 1256x2760 frames into Qt images.
- Tests cover coordinates, RPC/bounds, protected text denial, state transitions
  and a real offscreen Qt button/overlay lifecycle.
- Unicode/paste, screenshot/record and prolonged suspension are implemented but
  do not have separate comprehensive device acceptance yet.

```sh
~/.local/share/harmirror/venv/bin/python -m unittest discover -s harmony -p 'test_*.py'
```
