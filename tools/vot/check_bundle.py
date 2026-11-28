#!/usr/bin/env python3
"""Static self-check for the generated VOT TV bundle (no device available)."""
import re
import sys
from pathlib import Path

BUNDLE = Path(
    "/home/qwe/orca/TizenTubeCobaltVoiceOver/cobalt/shell/embedded_resources/"
    "cobalt_java_script_polyfill/vot_android_tv.user.js"
)
ADAPTER_SRC = Path("/home/qwe/orca/TizenTubeCobaltVoiceOver/tools/vot/build_vot_bundle.py")

text = BUNDLE.read_text(encoding="utf-8")
gen = ADAPTER_SRC.read_text(encoding="utf-8")
checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))


# 1. clone insertion
check(
    "clones the CC button and inserts it before it",
    'cc.cloneNode(true)' in text and 'cluster.insertBefore(el,cc)' in text,
)
check("button marker attribute", 'BTN_ATTR="data-vot-tv-button"' in text)
check(
    "searches native yt-button-container with hybridnavfocusable",
    'yt-button-container[role="button"]' in text
    and 'hybridnavfocusable="true"' in text
    and "findCcButton" in text,
)
# 2. aria-label / caption
check('aria-label "Озвучка" is set', 'el.setAttribute("aria-label","Озвучка")' in text)
check(
    "aria-label is re-asserted every sync",
    'setAttr(btnEl,"aria-label","Озвучка")' in text,
)
check("caption text replaced with Озвучка", 'n.nodeValue=labelOk?"":"Озвучка"' in text)
# 3. icon
check("neutral volume_up glyph swapped in", 'const ICON_PATH=' in text and '"volume_up"' in text)
check("stale CC path cleared before swapping", "while(svg.firstChild) svg.removeChild(svg.firstChild)" in text)
# 4. activation uses the direct VOT API
check(
    "direct handleTranslationBtnClick call kept",
    "vh.uiManager.handleTranslationBtnClick()" in text,
)
check(
    "fallbacks still present (overlay button, hotkey)",
    'findTranslateButton()' in text and "pressHotkey()" in text,
)
# 5. state reflection from VOT
check("state read from VOT data-status", 'seg.getAttribute("data-status")' in text)
check(
    "aria-pressed updated from votStatus()",
    'setAttr(btnEl,"aria-pressed",s.on?"true":"false")' in text,
)
check("audio-track cross-check", "function votAudioPlaying" in text)
check("MutationObserver on VOT status", "attributeFilter:[\"data-status\"]" in text)
# 6. focus model
check("clone is hybridnavfocusable + tabindex -1", 'el.setAttribute("hybridnavfocusable","true")' in text and 'el.setAttribute("tabindex","-1")' in text)
check("own focus ring painted", "function paintFocus" in text)
# 7. pill is legacy-only
check("legacy query gate", 'const LEGACY_PILL=/[?&]votbtn=legacy(?:&|=|$)/.test(location.search)' in text)
pill_calls = [m.start() for m in re.finditer(r"mountPill\(\)", text)]
tick_section = text[text.index("function tick()"):text.index("function tick()") + 400]
check(
    "no default pill creation (only inside LEGACY_PILL branch)",
    "if(LEGACY_PILL){" in tick_section and "mountPill()" in tick_section,
    f"mountPill occurrences: {len(pill_calls)}",
)
# 8. double-OK fallback kept
check("double-OK fallback kept", "now-lastEnter<800&&now-lastEnter>30" in text)
# 9. unchanged upstream fixes still in the bundle
for needle, label in [
    ("globalThis.__votVideoHandler=h", "VideoHandler export kept"),
    ("selector:`.html5-video-player`", "TV mount selector kept"),
    ("SR(`RU`)", "country probe static"),
    ("createVideoHandler", "createVideoHandler present"),
]:
    check(label, needle in text)
# 11. panel re-anchor: YouTube rebuilds the row under the clone, which drops
# hybridnavfocusable and leaves the tile in a stale slot (seen on TCL).
check(
    "re-anchors the clone when the panel row is rebuilt",
    "function ensurePlacement()" in text
    and "btnEl.parentElement!==cc.parentElement" in text
    and "ensurePlacement();return true" in text,
)
check(
    "hybridnavfocusable re-asserted with the state",
    'setAttr(btnEl,"hybridnavfocusable","true")' in text,
)
# 10. generator is the source of truth
check("adapter lives in the generator", "ADAPTER = r'''" in gen)
check("bundle was produced by the generator", "Generated from VOT" in text[:200])

failed = [c for c in checks if not c[1]]
width = max(len(c[0]) for c in checks)
for name, ok, detail in checks:
    print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}  {detail}")
print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
sys.exit(1 if failed else 0)
