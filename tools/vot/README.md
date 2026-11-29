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

The button is a `cloneNode(true)` of a real player-panel button, so it inherits
the panel's styling and glyph layout. Its anchor is the first match by priority
(trimmed, case-insensitive `aria-label`):

1. "Субтитры" / "Subtitles" (`/субтитр|subtitles?|(^|\W)cc(\W|$)/i`),
2. "Настройки" / "Settings",
3. "Мини-плеер" / "Miniplayer",
4. otherwise the clone is inserted **after** the rightmost tile of the candidate
   row (play/pause, when present, only hints which row that is).

An anchor must be visible (`width>0 && height>0`), its centre must be right of
the left group (further than `vw*0.35`), and its top must be in the lower half
of the screen (`top>=vh*0.5`), so the left group ("Канал", "Подписаться", channel
avatar) and top bars are never eligible. Play/pause is **not** required: on the
Xiaomi panel its centre is exactly `vw/2`, which defeated the earlier "right
half" test. The row is picked with play/pause as a hint when present, otherwise
the row holding the most candidates wins; only a screen with no candidate at all
is "no anchor" (`__votTv.mountState="no-anchor"`) and the next tick retries. A
button in the left group is worse than no button. There is never more than one
`[data-vot-tv-button]` node: extra copies are removed and the same node is
re-positioned against the current anchor every tick.

The clone is **not** inserted into the panel row. It lives in `document.body` as a
`position:fixed` overlay whose box is copied from the anchor every tick
(`left = anchor.left - anchor.width`, clamped at `0`; same `top`, `width`,
`height`; `z-index: 2147482000`), so it stands one 72×72 tile to the left of
"Субтитры" on the same y level while the row itself stays untouched. The reason
is the focus model: YouTube's engine takes *any* child of the row into its
component walk, so a row child was reachable with `ArrowRight` and, once the
engine had focused it, every further arrow was dead (measured on TCL) — the
user could get stuck on our tile. Outside the row no engine walk can reach it,
which is why the D-pad is driven by the virtual focus below instead. Visibility
comes from `panelVisible()`, which walks the ancestor chain of the **anchor**
(the clone's ancestors are just `body`): `display:none`/`visibility:hidden`,
`opacity:0` and `zylon-hidden` on the panel container hide the overlay, and a
zero-size or missing anchor removes it from the DOM.

* `id`, `jsaction`, `jscontroller`, `jsdata` and every `data-*` hook are stripped
  from the clone. `cloneNode` never copies listeners, but leaving the declarative
  ones in place would let the page re-bind YouTube's own handlers to our button.
* The caption is replaced with "Озвучка" (exactly one text node, so the tile does
  not read "Озвучка Озвучка") and `aria-label` is set to "Озвучка".
* The glyph is always our own Material `volume_up`. Cobalt paints YouTube's
  native glyphs with an icon-font pseudo-element, not an SVG child: a light
  `<svg>` placed inside `yt-icon` gets computed width 0 and drifts right/down.
  So the icon node is hidden (`display="none"`, its font glyph disappears) and a
  36×36 `[data-vot-tv-glyph]` box (`viewBox="0 0 24 24"`, centred by CSSOM) is
  appended to `yt-button-graphic`, next to the hidden icon. `img`,
  `yt-img-shadow`, `yt-avatar-icon` and `yt-avatar-stack` nodes are removed from
  the clone, so a channel logo can never survive.
  `data-vot-tv-icon="volume_up"` is mandatory; if no icon node exists the button
  is not mounted (`mountState="no-icon"`).

### Focus

Focus on YouTube TV is **not** DOM focus. It is a component model inside the
closed-source "zylon" incremental-DOM framework: a component with
`props.focused=true` gets the `zylon-focus` class on render and its DOM node is
pushed into `document.activeElement`. The class appears along the whole focus
path (`ytlr-app` → `ytlr-watch-page` → … → `ytlr-button-renderer` →
`yt-button-container`). Measured on the TCL BeyondTV (Android TV 11, Cobalt
27.lts.10):

* `btnEl.focus()` on an injected node does not hold — the next render replaces
  `document.activeElement` and no ring appears.
* The panel row (`DIV.clJQEe` inside `ytlr-player-actions-container`) is walked
  by the engine over *components*. A clone inserted there is taken into that
  model: it got `zylon-focus` on `ArrowRight` and then swallowed every arrow
  (measured on TCL). So the clone is a `position:fixed` overlay in `body`
  instead (see above); the engine never sees it and the row keeps only YouTube's
  own buttons.
* Adding `zylon-ve` or `hybridnavfocusable` to the clone changes nothing; the
  attribute is not read by anything on this platform (a grep of the Cobalt tree
  finds only our own bundle). It is still set, because it is harmless and may be
  used elsewhere.

So the adapter implements a **virtual focus**: the engine keeps its focus on the
real anchor ("Субтитры", or "Настройки"/"Мини-плеер"), while the adapter treats
the clone as focused.

* `ArrowLeft` while the anchor is engine-focused (`zylon-focus` on it, or
  `document.activeElement` inside it) calls `enterVirtual()`: `zylon-focus` is
  removed from the anchor and its `ytlr-button-renderer`/
  `ytlr-captions-button` wrappers (remembered in `vfAnchorEls`), the class is
  put on the clone, and the clone is `focus()`ed so probes see it as
  `document.activeElement`. A `MutationObserver` keeps peeling the class off the
  anchor if the engine re-renders it back.
* `ArrowRight` while virtual focus holds is swallowed and `exitVirtual()`
  restores `zylon-focus` on the remembered anchor nodes, so the ring returns to
  "Субтитры" instead of jumping to "Управление скоростью"/"Настройки".
* `ArrowLeft` is swallowed (stay put); `ArrowUp`/`ArrowDown` and BACK/Escape end
  the virtual focus *without* swallowing the key, so the engine leaves the panel
  itself.
* `Enter`/`Space` are handled by the existing activation path: `focusNode()`
  returns the clone whenever `vf` is set, so OK toggles the dub and never reaches
  the player's play/pause handler (the key is still grabbed at `window` capture).

The clone gets the same style classes as the anchor's container, so the class
`zylon-focus` draws YouTube's **native** focus ring — no custom outline. A 1.2 s
tick (`vfTick()`) also ends the virtual focus when the clone/anchor is gone or
the panel auto-hides (it hides ~5.5 s after the last key the app saw, then the
engine moves focus to `YTLR-PROGRESS-BAR`), and re-asserts the ring.

`?votring=css` switches the ring to the old CSSOM outline (`paintFocus()`) for an
A/B on a device without a rebuild; in that mode `focus`/`blur` handlers paint it.
`__votTv` exposes `virtualFocus`, `vfEnters` (how many times the bridge engaged)
and `ringMode` for CDP probes.

On the Xiaomi remote, `e.code` is empty for the D-pad and `keyCode` is missing
from one event of a pair, so the direction comes from `e.key`
(`ArrowLeft`/`ArrowRight`/`ArrowUp`/`ArrowDown`, with `keyCode` 37/39/38/40 as a
fallback). The event `target` is often `YTLR-WATCH-DEFAULT`/`YTLR-PROGRESS-BAR`,
so the bridge never trusts it and reads the anchor/`document.activeElement`
instead.

YouTube may re-render the panel when it opens, and the anchor moves with it.
Because the overlay has no layout ties to the row, `ensurePlacement()` simply
re-copies the anchor box on every tick (`left`, `top`, `width`, `height`) and
re-appends the node to `body` if anything moved it; `syncState()` re-asserts the
focus attribute. A YouTube re-render also drops unknown `data-*` attributes from
the tile, so both functions (and the tick) re-assert `data-vot-tv-button="1"`;
the authoritative marker is the JS property `__votTile` (set on the clone,
survives the re-render). `focusNode()` checks it on `document.activeElement`
(and returns the clone outright under virtual focus), and `isOurs()` accepts
either that focus or an event target inside our tile/pill, so a probe that
momentarily sees no `[data-vot-tv-button]` still cannot mistake the clone for an
anchor. A connected, placed clone without the attribute gets it restored, never
duplicated. When the anchor disappears the clone is removed from the DOM instead
of being left at `0×0` or drifting into the left cluster.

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
whether sound is *actually* heard, not by VOT's own status alone. The adapter
reads `.vot-segmented-button[data-status]` and also every `<audio>` in VOT's
shadow roots: a track counts as playing only when it is not paused/ended,
`readyState>=2`, and its `currentTime` advanced by at least 0.1 s over a window
of at least 400 ms (`audioAdvancing()`). A VOT `data-status="success"` without an
advancing track is reported as `error` ("звук недоступен") — this is the
mp3-decoder case on this build. `status` is `success` only while the audio
advances; `loading` is forwarded; `aria-pressed="true"` appears only together
with `success`. The icon is red only when playing, a muted red for `error`, and
inherits the panel colour otherwise. A `MutationObserver` on the VOT status and
`play`/`pause`/`ended` events update the button immediately; a 1.2 s timer is the
safety net.

`__votTv` exposes the CDP probe fields `status`, `playing`, `st`, `anchor`,
`mountState` and `audio:{count,advancing}`; they are refreshed on every tick.

The button is remounted automatically: after SPA navigation
(`yt-navigate-finish` or an `href` change), when YouTube re-renders the panel,
and whenever the anchor appears for the first time. A `childList` observer plus
a 1.2 s poll cover both cold start and rebuilds. On a page without a player panel
no clone remains in the DOM.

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
  `aria-pressed="false"`, `data-vot-status="none"`. (Measured while the clone
  still lived in the panel row; it is a `position:fixed` overlay in `body` now,
  see `__votTv.placement="overlay"` / `__votTv.visible`.)
* **Focus is reachable with a real D-pad.** From "Подписаться",
  4×`KEYCODE_DPAD_LEFT` puts our button into `document.activeElement`, the focus
  outline class (`… lu66D`) appears, rect `[96,753,72,72]`. Measured with the
  old in-row placement: the engine could *land* on the clone that way but then
  no arrow worked again, which is why the clone is now out of the row and only
  the virtual focus (LEFT from the anchor) drives it.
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
* **Placement without "Субтитры" (adapter fixed, not yet device-verified).** On
  the checked videos (`iG9CE55wbtY`, `dQw4w9WgXcQ`) the panel has no "Субтитры"
  button, and an old first-cluster fallback dropped the clone at `x=96`, left of
  "Канал"; on `iG9CE55wbtY` it was even cloned from the channel avatar. The
  adapter now uses the fixed anchor priority ("Субтитры" → "Настройки" →
  "Мини-плеер" → rightmost candidate) without requiring play/pause, rejects
  anchors left of `vw*0.35` or above `vh*0.5`, draws the tile as a fixed overlay
  one anchor width left of the anchor, removes avatar nodes, and refuses to mount
  without a candidate or an icon. The new placement still has to be confirmed on
  the Xiaomi device.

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
