# VOT dev tooling (Android TV)

## What this is

These are operator scripts for live-debugging VOT on a TV set-top box over CDP.
They are not part of CI, they build nothing from the repository, and they need
`adb` and `node` on the operator's machine, not in the build container.

## Device

| Fact | Value |
| --- | --- |
| Device | `MiTV-AYFR0`, Android TV 14 |
| Address | `192.168.0.146:5555` |
| Package | `io.gh.reisxd.tizentube.cobalt.vot` |
| App UID | `10114` |
| Build | `Cobalt/27.lts.10.1041864-devel`, `Xiaomi_ATV_s4_2021` |
| APK | `Cobalt.apk` from `/home/qwe/build/cobalt-vot/src/out/android-arm_devel/apks/` |
| APK sha256 | `e8b83b95e48441d8414cc5c911437276278b8ca8cd869fd37f4e49546d84d741` |
| APK size | 120 645 849 bytes |
| VOT bundle | 1.12.10 |

## Bring-up

Diagnose in this order; it is also the order to use when CDP "disappears".

1. `adb connect 192.168.0.146:5555`
2. Stay awake during a run:
   `adb shell settings put global stay_on_while_plugged_in 3`
   Check with `adb shell settings get global stay_on_while_plugged_in` (expect
   `3`); do not re-run the command if it is already `3`.
3. ByeByeDPI: UID `10114` must be allow-listed, otherwise the VOT bridge to
   `vtrans.s3-private.mds.yandex.net` is cut. Check the UID with
   `adb shell dumpsys package io.gh.reisxd.tizentube.cobalt.vot | grep -i userId=`.
4. **hash** — verify the APK before launch: compare `sha256sum` of the local
   `.../apks/Cobalt.apk` with the file on the device
   (`adb shell pm path io.gh.reisxd.tizentube.cobalt.vot` → `base.apk` path →
   `adb shell sha256sum <path>`). The hashes must match; otherwise the device
   runs a different build and every conclusion below is invalid.
5. **reload** — restart with the devtools socket open:
   `adb shell am force-stop io.gh.reisxd.tizentube.cobalt.vot`
   `adb shell am start -n io.gh.reisxd.tizentube.cobalt.vot/dev.cobalt.app.MainActivity --esa commandLineArgs '--remote-debugging-socket-name=cobalt_vot_devtools'`
6. `adb forward tcp:9345 localabstract:cobalt_vot_devtools`
7. `curl -s http://127.0.0.1:9345/json/version` must report
   `Android-Package: io.gh.reisxd.tizentube.cobalt.vot`,
   `Cobalt/27.lts.10.1041864-devel`, `Xiaomi_ATV_s4_2021`.
8. **reconnect WS** only after 6–7: every `reload`/`force-stop` drops the
   websocket, so the order is fixed `hash → reload → forward → /json/version →
   WS`. `cdp_eval.js` / `cdp_multi.js` connect to
   `ws://127.0.0.1:9345/devtools/page/<id>` taken from `/json/list`. If the WS
   fails with `connection refused` or an empty list, repeat 6–7 instead of
   restarting the app.

## Scripts

| File | What it does | When to run |
| --- | --- | --- |
| `tcl_nav.js` | Sets the watch hash for a video id, reloads, reconnects and polls player/host/button state to a log file. | After a reload, to watch VOT come up on a chosen video. |
| `tcl_state.js` | Prints one state snapshot: video, shadow hosts, `<audio>` elements, VOT button, CC buttons, boot state. | Generic "what is on screen now" probe. |
| `tcl_rows.js` | Dumps panel rows and their `yt-button-container` children with rects, plus every CC button and its siblings. | Investigating where the cloned button lands. |
| `tcl_act.js` | Prints `document.activeElement`, its nearest `aria-label` and rect. | Checking what the D-pad currently focuses. |
| `tcl_focus.js` | Lists every `yt-button-container` with rect, focus-related classes, `aria-pressed`, `data-vot-tv-button`. | Focus-ring and press-state checks. |
| `tcl_ccfocus.js` | Focuses the "Субтитры" button programmatically and reports focus + CC/our-button rects. | Establishing whether the CC anchor exists on this video. |
| `tcl_keyprobe.js` | `install` records every `keydown` (target, code, keyCode, defaultPrevented); `read` dumps them. | Verifying that real remote keys reach the injected node. |
| `tcl_adapter.js` | Prints `__votTv` adapter flags and the computed-style chain (opacity/display/visibility) above our button. | Button invisible or missing from the panel. |
| `tcl_audio_probe.js` | `install` wraps `Audio`/`createElement('audio')` and logs construction/error/playing; `read` dumps the audio list. | Watching VOT's own audio element lifecycle. |
| `tcl_media.js` | `install` monkey-patches `HTMLMediaElement.play` and media error events; `read` dumps the log and button status. | Media errors during translation. |
| `tcl_media_net.js` | Creates an `<audio>` for a given URL and records `Network.*`/`Log` events for yandex hosts. | Testing one mp3 URL against the page's network stack. |
| `tcl_vot_on.js` | Calls `__votVideoHandler.uiManager.handleTranslationBtnClick()` and polls audio/segment/button state. | Triggering translation without the remote. |
| `tcl_vot_net.js` | Same trigger twice and records `Network`/`Log` events for yandex URLs. | Checking whether page-level network sees the VOT requests. |
| `tcl_mp3check.js` | Takes the last long `<audio>` src, fetches it (status, content-type, size, first bytes) and loads it into a fresh `<audio>`. | Confirming what the CDN returns and whether the element accepts it. |
| `tcl_audiotest.js` | Fetches one URL with a `Range` header and reports `<audio>` error/readyState/duration. | Ad-hoc single-URL audio test. |
| `tcl_decode_test.js` | Downloads the current mp3 and runs `AudioContext.decodeAudioData`, printing duration or error. | Proving whether the decoder itself is missing. |
| `tcl_mse_test.js` | Feeds the current mp3 through `MediaSource`/`ManagedMediaSource` for `audio/mpeg` and `audio/mp4` flavours. | Testing the MSE path as an mp3 workaround. |
| `tcl_fetch_probe.js` | `install` wraps `fetch` and logs yandex requests/responses; `read` dumps the log and audio state. | Checking fetch-level access to the CDN. |
| `cdp_eval.js` | Evaluates JS expressions in the page over CDP and prints JSON per expression. | Main transport: any one-off `Runtime.evaluate`. |
| `cdp_multi.js` | Runs a fixed suite: href, GM shim, VOT boot state, node count, video state, reachability of yandex/github/toil/vtrans hosts. | Quick health check of a freshly loaded page. |
| `cdp_click.js` | Finds `.vot-translate-button` in the shadow DOM, dispatches real mouse events and captures console/log to a file. | Clicking VOT's own button with real input events. |
| `bench_ui.js` | Measures fps, post-keydown DOM reaction and long tasks while sending D-pad keys through `adb`. | UI responsiveness benchmark on the device. |
| `ui_bench.sh` | Shell wrapper for the same benchmark on port 9333, writes `lag-<label>.json`. | Quick navigation-lag run. |
| `ui_bench2.sh` | Same benchmark on an arbitrary CDP port, with a label and key count. | Comparing builds side by side. |
| `measure_react.sh` | Sends alternating D-pad keys and reports DOM update timings, saves a screenshot. | One-off reaction-time measurement. |
| `install_and_test.sh` | Connects over adb, prints APK badging, installs it, launches, collects focus/crash/logcat lines and a screenshot. | Installing a freshly built APK on the device. |
| `wait_and_install.sh` | Pings the device until it is back, then runs `install_and_test.sh` on the recorded APK. | Unattended install after the box reboots. |
| `probe_btn.js` | Finds every `[aria-label="Озвучка"]` node, dumps attributes, rect, parent and HTML, plus VOT status. | MiTV session: is the button in the panel at all. |
| `probe_audio.js` | Dumps all `<audio>/<video>` (including shadow roots), `__votVideoHandler` fields and per-host audio state. | MiTV session: why there is no sound. |
| `probe_votplayer.js` | Introspects `__votVideoHandler.uiManager`/audio player: src, status, playing state, translation data. | MiTV session: VOT's internal playback state. |
| `probe_codec2.js` | Fetches the current mp3, reports status/mime/size/`ID3`, then plain `audio`, `blob:` audio and `decodeAudioData`, plus `canPlayType` matrix. | MiTV session: full mp3 capability matrix. |
| `probe_caps.js` | Lists `MediaSource.isTypeSupported` for audio/video types and decodes a generated WAV to prove `decodeAudioData` works. | MiTV session: separating "no decoder" from "broken WebAudio". |
| `probe_visual.js` | Reports our button's rect, computed style, ancestor chain and `elementFromPoint` at the expected coordinates. | MiTV session: button visually clipped/covered. |
| `focus_state.js` | Prints the active element, its rect/classes, and whether our "Озвучка" button is focused and has a focus class. | MiTV session: D-pad focus verification. |
| `net_capture2.js` | Triggers translation twice and prints all non-Google requests/responses for a given duration. | MiTV session: what the page's Network API actually sees. |

### Artifact directory baked into the wrappers

`ui_bench.sh`, `ui_bench2.sh`, `measure_react.sh`, `install_and_test.sh` and
`wait_and_install.sh` are kept byte-identical to the session that produced them,
so they still point at the original artifact directory:

```
ART=/home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27
```

They load `cdp_eval.js` from `$ART` (not from this directory) and write their
outputs there (`lag-*.json`, `logs/device-test.log`, screenshots). Either create
that directory again or copy a script and rewrite `ART` before running it.
`bench_ui.js`, `install_and_test.sh` and `wait_and_install.sh` also carry the
device address `192.168.0.146:5555` literally.

## Known blockers

* mp3 does not decode in this build — see
  `../docs/handoffs/2026-11-29-handoff-6-xiaomi.md` and the tracking card
  `t_54461e75` (board `tizentube-vot`).
* There are no `media-src` / `connect-src` CSP errors; VOT requests go through the
  native bridge `cobalt/shell/browser/vot_net_bridge.cc`, so they are invisible
  to the page-level Network API.

## Rules

* Never commit logs, dumps or screenshots from a run.
* Never paste presigned URLs (they carry a signature query parameter).
* Never run these scripts from CI.
