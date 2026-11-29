# VOT on Android TV (Cobalt)

VOT (Yandex "озвучка" / video translation) is shipped as a userscript embedded in
the Cobalt APK. There is no browser extension host on the TV, so the script is
generated into the binary's embedded resources.

## Files

| Path | Role |
| --- | --- |
| `tools/vot/vot_upstream.body.js` | Upstream VOT bundle, checked in verbatim. |
| `tools/vot/build_vot_bundle.py` | **Source of truth.** Greasemonkey shim, TV patches to upstream, and the TV adapter. |
| `tools/vot/check_bundle.py` | Static self-check for the generated artifact (no device needed). |
| `cobalt/shell/embedded_resources/cobalt_java_script_polyfill/vot_android_tv.user.js` | Generated artifact. **Never edit by hand.** |

## Regenerating

```bash
cd /home/qwe/orca/TizenTubeCobaltVoiceOver
python3 tools/vot/build_vot_bundle.py tools/vot/vot_upstream.body.js \
  cobalt/shell/embedded_resources/cobalt_java_script_polyfill/vot_android_tv.user.js
node --check cobalt/shell/embedded_resources/cobalt_java_script_polyfill/vot_android_tv.user.js
python3 tools/vot/check_bundle.py
```

Then rebuild the APK (see below). The bundle is compiled into the binary, so a
JS-only change still needs a full `cobalt_apk` build.

## The TV adapter

Upstream VOT assumes a desktop: a mouse, a floating overlay button, and a
keyboard hotkey. None of that works on a TV remote, so `ADAPTER` in
`build_vot_bundle.py` adds:

### A native-looking "Озвучка" button in the player panel

The button is a `cloneNode(true)` of the panel's own "Субтитры" button, so it
inherits the panel's layout, styling, and show/hide behaviour for free.

* It is inserted **before** "Субтитры", i.e. left of it and before "Настройки",
  so the panel row ends up `Озвучка | Субтитры | Настройки`.
* `id`, `jsaction`, `jscontroller`, `jsdata` and every `data-*` hook are stripped
  from the clone. `cloneNode` never copies listeners, but leaving the declarative
  ones in place would let the page re-bind YouTube's own handlers to our button.
* The caption is replaced with "Озвучка" (exactly one text node, so the tile does
  not read "Озвучка Озвучка") and `aria-label` is set to "Озвучка".
* The glyph is swapped for a Material `volume_up` path drawn inside the existing
  `<yt-icon><svg>`, so the tile keeps its native 24×24 box. This is a synthetic
  glyph, not a YouTube icon font id — see the report for `data-vot-tv-icon`
  (`volume_up` when swapped, `cc_inherited` if no icon could be rewritten).

### Focus

The panel's buttons carry `tabindex="-1"`; reachability comes from YouTube's
closed-source `hybridnav` engine, which does not know about injected nodes.
Chrome's own spatial navigation cannot reach such elements either (verified
experimentally: it only walks `tabindex>=0`). The adapter therefore bridges
exactly one hop in each direction, and only while the panel is actually visible:

* `ArrowLeft` on "Субтитры" focuses the clone.
* `ArrowRight` on the clone focuses "Субтитры".

YouTube re-renders the panel when it opens and may replace the row that held the
clone. A replaced row drops `hybridnavfocusable` and leaves the tile in a stale
slot (seen on TCL BeyondTV: the tile stayed at the old x while "Субтитры" moved),
so `ensurePlacement()` re-anchors the clone into the current CC row on every tick
and `syncState()` re-asserts the focus attribute.

All other arrow presses are left to the page, so panel and page navigation are
untouched. The clone also sets `hybridnavfocusable="true"` and `tabindex="-1"` so
it looks identical to its siblings, and paints its own focus ring on
`focus`/`blur` (YouTube would draw one for its own controls).

### Activation

`Enter`/`Space`/`click` on the clone call
`__votVideoHandler.uiManager.handleTranslationBtnClick()` directly — the same
path the previous adapter used, not a synthetic hotkey. Fallbacks, in order:

1. the direct VOT UI-manager call,
2. a real `PointerEvent` on VOT's own shadow-DOM button,
3. a synthetic `KeyV` keydown for upstream's hotkey handler.

The key is grabbed at `window` capture and propagated no further, because the
player toggles play/pause on `Enter` at `document` capture. Pressing OK on our
button must not do both.

### State reflection

`aria-pressed`, `data-vot-status`, `title` and the icon colour are driven by
VOT's actual state, read from `.vot-segmented-button[data-status]` in VOT's
shadow root (plus a cross-check on its `<audio>` element — a live track means the
dub is really playing). A `MutationObserver` on that attribute updates the button
immediately; a 1.2 s timer is only a safety net. `error` shows the icon in a
light red, `loading`/`success` in red, `none` in the inherited colour.

The button is remounted automatically: after SPA navigation
(`yt-navigate-finish`), when YouTube re-renders the panel, and whenever the
cluster appears for the first time. A `childList` observer plus a 1.2 s poll
cover both cold start and rebuilds.

### Fallbacks

* **Double-press OK** anywhere on the page still starts the translation, for
  remotes that cannot reach injected nodes at all. It is skipped when the OK
  came from our own button.
* **`?votbtn=legacy`** brings back the old floating pill
  (`#vot-tv-toggle`) for debugging. Without that query parameter no pill is
  created at all.

## Android TV devices

Checked on a Xiaomi `MiTV-AYFR0` (Android TV 14), the second reference device
after the TCL BeyondTV. Scripts and the step-by-step bring-up live in
[`dev/README.md`](dev/README.md); the session write-up is
[`docs/handoffs/2026-11-29-handoff-6-xiaomi.md`](docs/handoffs/2026-11-29-handoff-6-xiaomi.md).

### Device

* `MiTV-AYFR0`, Android TV 14, `192.168.0.146:5555`.
* Package `io.gh.reisxd.tizentube.cobalt.vot`, app UID `10114` in the
  ByeByeDPI allow-list.
* Verified build: `Cobalt.apk` from
  `/home/qwe/build/cobalt-vot/src/out/android-arm_devel/apks/`, sha256
  `e8b83b95e48441d8414cc5c911437276278b8ca8cd869fd37f4e49546d84d741`,
  120 645 849 bytes; the on-device sha256 matched. VOT bundle 1.12.10.

### CDP bring-up

1. Launch with
   `--remote-debugging-socket-name=cobalt_vot_devtools`.
2. `adb forward tcp:9345 localabstract:cobalt_vot_devtools`.
3. `http://127.0.0.1:9345/json/version` reports
   `Android-Package: io.gh.reisxd.tizentube.cobalt.vot`,
   `Cobalt/27.lts.10.1041864-devel`, `Xiaomi_ATV_s4_2021`.
4. Reconnect the websocket only after these steps; the full order is in
   `dev/README.md`.

### Confirmed

* **The button is in the player panel.**
  `yt-button-container[aria-label="Озвучка"]`: 72×72,
  `hybridnavfocusable="true"`, `data-vot-tv-icon="volume_up"`,
  `aria-pressed="false"`, `data-vot-status="none"`.
* **Focus is reachable with a real D-pad.** From "Подписаться",
  4×`KEYCODE_DPAD_LEFT` puts our button into `document.activeElement`, the focus
  outline class (`… lu66D`) appears, rect `[96,753,72,72]`.
* **Activation works.** `KEYCODE_DPAD_CENTER` sets `aria-pressed="true"`,
  `data-vot-status="success"`, and VOT's own
  `segmented-button[data-status]="success"`; a second press returns
  `aria-pressed="false"` and `status="none"`. The video does **not** pause
  (`video.paused=false`, `currentTime` keeps growing).

### Blockers

* **No sound: the mp3 blocker.** An `<audio>` element is created
  (`new Audio(url)`, `crossOrigin="anonymous"`, src
  `vtrans.s3-private.mds.yandex.net/tts/prod/<id>.mp3`) but reports
  `error.code=4` (`MEDIA_ERR_SRC_NOT_SUPPORTED`), `readyState=0`,
  `currentTime` does not grow, `paused=false`. The same file via `fetch` gives
  HTTP 200, `content-type: audio/mpeg`, 19 256 259 bytes, first bytes `ID3`; a
  `blob:` URL in the same document still gives `error.code=4`;
  `AudioContext.decodeAudioData` on those bytes throws `EncodingError`. WAV
  decodes (`ok 0.50s`), `MediaSource.isTypeSupported('audio/mpeg')=true`,
  `audio/mp4; codecs="mp4a.40.2"` = true, `audio/ogg; codecs="vorbis"` = false;
  `canPlayType('audio/mpeg')='probably'` lies. Conclusion: this build has no
  mp3 decoder, exactly as on TCL. See the handoff and the tracking card
  `t_54461e75` on the `tizentube-vot` board.
* **CSP is clean for media.** There are no `media-src`/`connect-src` errors in
  the console (only `style-src` and YouTube's own errors). VOT requests
  (`session/create`, `video-translation/translate`) go through the native bridge
  `cobalt/shell/browser/vot_net_bridge.cc` and are invisible to the page-level
  Network API; success shows up as `data-status="success"` and a valid mp3 (200, 19 MB) on the CDN.
* **Placement defect without "Субтитры".** The clone drifts into the left
  cluster of the row (`x=96`), left of "Канал"; on the checked videos
  (`iG9CE55wbtY`, `dQw4w9WgXcQ`) the panel has no "Субтитры", so
  `ensurePlacement()` finds no CC anchor. On `iG9CE55wbtY` the clone was taken
  from the channel avatar button (inside `yt-avatar-icon`, visually the channel
  logo), on `dQw4w9WgXcQ` from a `yt-icon`+svg (`volume_up` glyph). Without the
  CC button the button's appearance is unstable.

## Build

```bash
cd /home/qwe/build/cobalt-vot/src
git fetch -q orca vot-android-tv && git reset --hard -q orca/vot-android-tv
systemd-run --user --unit=cobalt-vot-build-pb --collect \
  -p WorkingDirectory=/home/qwe/build/cobalt-vot/src \
  -p Environment=PATH=/home/qwe/tools/gperf/usr/bin:/home/qwe/tools/depot_tools:/usr/local/bin:/usr/bin:/bin \
  -p StandardOutput=append:/tmp/ninja-pb.log -p StandardError=append:/tmp/ninja-pb.log \
  /bin/bash -c 'exec autoninja -C out/android-arm_devel cobalt/android:cobalt_apk'
```

`sudo`, `gclient sync` and `third_party/` are off limits.
