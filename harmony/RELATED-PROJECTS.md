# Outer HarmonyOS mirroring: related-project review

Source review: 2026-12-10. This is architectural research, not device validation
of these third-party projects. No third-party device daemon, HAP, or input
extension was installed or started during this review.

## Findings

| Project | Reviewed license | Backend | Fit for harmirror |
| --- | --- | --- | --- |
| [jiumooo/hdc-mirror](https://github.com/jiumooo/hdc-mirror) | MIT for its own source | hosScrcpy native extension loaded by uitest; gRPC H.264; uitest input | Closest low-installation outer-host backend, but requires locally supplied Huawei SDK components |
| [uboy/scr_hdc](https://github.com/uboy/scr_hdc) | GPL-3.0 | Screenshot polling, OpenCV display, uinput | Useful experimental fallback, not the streaming backend; do not copy into Apache-only code without addressing GPL obligations |
| [yzc881108/HLink](https://github.com/yzc881108/HLink) | Apache-2.0 | Signed HAP, OH_AVScreenCapture, OH_VideoEncoder, loopback TCP | Best source-available phone backend for a controlled long-term implementation |
| [taxiao213/uniscrcpy](https://github.com/taxiao213/uniscrcpy) | Apache-2.0 for its own source; explicit exceptions for bundled components | JavaFX platform adapters, hosScrcpy for HarmonyOS, FFmpeg decode | Useful cross-platform design and protocol reference; do not redistribute its Huawei binaries under the project license |
| [virogu/ComposeScrcpyTool](https://github.com/virogu/ComposeScrcpyTool) | Apache-2.0 | Android scrcpy GUI plus device utilities | Not an outer HarmonyOS mirroring backend; README expressly says HarmonyOS mirroring is unsupported |

### hdc-mirror: not zero deployed components

The README says no phone app is installed and describes device-provided
mirroring services. `src/HdcMirror.Core/Hdc/ScrcpyDaemon.cs` is more specific:

- Opens a user-supplied hosScrcpy JAR and selects `libscrcpy/*.z.so` variants.
- Pushes the selected library to a device temporary directory.
- Runs `uitest start-daemon singleness --extension-name ...` with scaling,
  frame-rate and bitrate parameters.
- Uses abstract socket `scrcpy_grpc_socket` for the video service.

Therefore "no installed App" does not mean "no deployed native component".
Its MIT license is not by itself a license grant for the Huawei SDK payload.
Its broad stale-daemon cleanup should not be adopted: harmirror should stop only
processes it created and preserve any existing DevEco mirroring session.

`src/HdcMirror.Core/Scrcpy/scrcpy.proto` documents an independently reconstructed
contract: `/ScrcpyService/onStart` is server-streaming, with `onEnd` and
`onRequestIDRFrame` unary methods. `ReplyMessage.payload` uses field 3; data
entries carry Annex-B H.264, timestamps, flags and lengths. These field numbers
are upstream observations, not verified on this phone.

### Official SDK already available on this Mac

Read-only inspection found:

```text
/Applications/DevEco-Studio.app/Contents/plugins/screen-mirroring/lib/hosScrcpy-1.0.20-beta.jar
```

The archive has `libscrcpy_server_unix_6.8-20260801.z.so`, a 6.9 variant,
and additional variants. The device exposes `uitest start-daemon`, `screenCap`
and `uiInput`. Library presence and help output do not prove ABI compatibility
or capture functionality. Variant names must not be equated to the device's
reported HongMeng kernel version without testing.

A possible implementation can locate this user-installed SDK at runtime and
keep it out of Git and releases. Review the SDK's actual terms before any
redistribution; third-party MIT/Apache notices do not grant those rights.

### HLink: self-contained source, but capture consent and signing required

Reviewed files under `harmonyos/HLink/entry/src/main/`:

- `cpp/napi_init.cpp`: home-screen capture configuration, capture-state/privacy
  callbacks, hardware encoding, canvas size/frame-rate management.
- `cpp/tcp_stream.cpp`: video listener explicitly binds `127.0.0.1`. Video has a
  24-byte big-endian header with type/flags, length, PTS and send timestamp.
- `cpp/input_control_server.cpp`: separate input request/reply frames and native
  injection authorization through `OH_Input_RequestInjection`.
- `module.json5`: background running and other permissions. The README requires
  a locally signed HAP and the phone's screen-recording approval.

Its Windows Media Foundation/WPF frontend is not portable to macOS as-is. The
phone-side source and wire protocol can be adapted with preserved Apache notices,
while harmirror supplies a macOS decoder/UI. Secure/privacy window restrictions
and capture/injection prompts must remain intact, even on a rooted phone.

### uniscrcpy and scr_hdc caveats

uniscrcpy's README explicitly excludes bundled `hosScrcpy` and HDC binaries from
its Apache grant and says it has no Huawei redistribution authorization. Use
the source adapter design, not its bundled proprietary tools as release inputs.

scr_hdc's default branch is `master`, not `main`. Its README says the project has
not been updated since late 2024, while GitHub metadata reports a repository push
in August 2026. That discrepancy does not establish current device compatibility.
The README also describes changing SELinux to Permissive and patched screenshot
tools. Do not reproduce those defaults: harmirror must not weaken device security
or change sleep/lock state merely to obtain screenshots.

## Recommended implementation order

1. Keep the already validated Android-container scrcpy backend unchanged.
2. Implement an opt-in `outer-sdk` backend using the person's installed DevEco
   SDK, with explicit HDC target selection and loopback video transport. Test a
   bounded recording before adding controls; stop only our own daemon/forwards.
3. Keep HLink's public-API HAP design as the source-available alternative if SDK
   ABI or licensing is unsuitable. Signing and user capture approval remain
   explicit prerequisites.
4. For independent HDC over NetBird, first add authenticated forwarding to
   `althdc-hdc`, or an explicitly authenticated overlay channel. The current HDC
   prototype supports command shells only: it cannot forward the video socket.
   Do not turn on system wireless debugging just to hide that limitation.

Subsequent implementation added opt-in `harmirror outer` / `outer-sdk` with the
local DevEco backend. Bounded capture and decoding were verified; see README.
This does not implement HLink's HAP backend. A later milestone added narrowly
scoped independent HDC video forwarding and explicit uitest input commands;
see README for its hybrid initialization/data-path boundary.
Neither an HDC shell nor the existence of a library alone proves mirroring.

## Reviewed upstream revisions

- hdc-mirror: `72c87c4b81a713e73ed154b5ab4f353cd72e5d3b`
- scr_hdc: `18de1b12c1052115de9c5f232199b7b62b9b117c`
- HLink: `0267794444f5b53f0d53de85daf4bbae1b30bb8a`
- uniscrcpy: `df3598905613cb1422bd9bfc65ebbdabccb57c7e`
- ComposeScrcpyTool: `5a41349e2aa35338f06f0013dabd7cb81a33d4a5`
