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


def func_text(name):
    start = text.index("function " + name)
    nxt = text.find("\n  function ", start + 1)
    return text[start : nxt if nxt != -1 else len(text)]


# --- D1: anchor priority, right-cluster only, explicit placement ----------
check(
    "anchor priority list (subtitles, settings, miniplayer)",
    "ANCHOR_PRIORITIES=[" in text
    and "субтитр|subtitles?|(^|\\W)cc(\\W|$)" in text
    and "настройк|settings" in text
    and "мини-плеер|miniplayer" in text,
)
check(
    "candidates sit right of the left cluster and in the lower half",
    "function anchorCandidate(el)" in text
    and "(r.left+r.width/2)>vw*0.35" in text
    and "r.top>=vh*0.5" in text
    and "function viewportHeight()" in text,
)
check(
    "findAnchor never requires play/pause",
    "function findAnchor()" in text
    and "PLAY_PAUSE.test(labelOf(el))" in text
    and "if(!pp) return null;" not in text
    and "if(!allCands.length) return null;" in text,
)
check(
    "play/pause is only a hint for the row",
    "hintRow=rowFromSlot(anchorSlot(el))" in text
    and "rowCands=hintRow?candidates(hintRow):[]" in text,
)
check(
    "fallback uses the row with the most candidates",
    'mode:"after"' in text
    and "const list=rowCands.length?rowCands:allCands;" in text
    and "byRow.values()" in text,
)
check(
    "first-cluster fallback removed (no .IyOmLc / cluster insert)",
    ".IyOmLc" not in text and "cluster.insertBefore" not in text,
)
check(
    "clone is made from the resolved anchor",
    "info.el.cloneNode(true)" in text,
)
check(
    "clone keeps hybridnavfocusable + tabindex -1",
    'el.setAttribute("hybridnavfocusable","true")' in text
    and 'el.setAttribute("tabindex","-1")' in text,
)
check(
    "overlay size and slot are taken from the anchor box",
    "function placeOverlay(el,info)" in text
    and "info.el.getBoundingClientRect()" in func_text("placeOverlay")
    and 'S.width=r.width+"px"' in func_text("placeOverlay")
    and 'S.height=r.height+"px"' in func_text("placeOverlay"),
)
check(
    "tile-size matching against row siblings is gone",
    "function enforceTileSize(el)" not in text
    and "Math.abs(r.width-ref.width)>2" not in text,
)

# --- D2: the clone is a fixed overlay in <body>, never a row child --------
check(
    "anchorSlot only groups candidates into rows now",
    "function anchorSlot(el)" in text
    and "slot.parentElement.children.length===1" in text
    and "slot.parentElement.firstElementChild===slot" in text,
)
check(
    "clone is appended to document.body",
    "try{document.body.appendChild(el)}catch(_)" in func_text("mountNative"),
)
check(
    "overlay is position:fixed with z-index, zero margin, border-box",
    'S.position="fixed"' in func_text("placeOverlay")
    and 'S.zIndex="2147482000"' in func_text("placeOverlay")
    and 'S.margin="0"' in func_text("placeOverlay")
    and 'S.boxSizing="border-box"' in func_text("placeOverlay"),
)
check(
    "overlay sits one anchor width to the left, clamped at 0",
    'S.left=Math.max(0,r.left-r.width)+"px"' in func_text("placeOverlay")
    and 'S.top=r.top+"px"' in func_text("placeOverlay"),
)
check(
    "row insertion helpers are gone (no put/insertBefore into the row)",
    "function put(el,info)" not in text
    and "row.insertBefore(el,slot);" not in text
    and "row.insertBefore(el,slot.nextSibling);" not in text
    and "parent.insertBefore(el,anchor)" not in text,
)

# --- D2: exactly one clone, stable placement, navigation ------------------
check(
    "single-instance check before inserting",
    "for(const n of ourTiles())" in func_text("mountNative")
    and "if(n!==btnEl) n.remove()" in func_text("mountNative"),
)
check(
    "ensurePlacement re-anchors the same node every tick",
    "function ensurePlacement()" in text
    and "placeOverlay(btnEl,info)" in func_text("ensurePlacement")
    and 'if(btnEl.parentElement!==document.body){' in func_text("ensurePlacement"),
)
check(
    "href change and yt-navigate-finish reset the clone",
    "location.href!==lastHref" in text
    and "function removeClone()" in text
    and "yt-navigate-finish" in text,
)
check(
    "MutationObserver on childList/subtree still drives a tick",
    "function observeDom()" in text and "childList:true,subtree:true" in text,
)
check(
    "mountState reports no-anchor / no-icon / mounted",
    'mountState="no-anchor"' in text
    and 'mountState="no-icon"' in text
    and 'mountState="mounted"' in text,
)

# --- D3: marker survives a YouTube re-render ------------------------------
check(
    "marker re-asserted in both ensurePlacement and syncState",
    'setAttr(btnEl,BTN_ATTR,"1")' in func_text("ensurePlacement")
    and 'setAttr(btnEl,BTN_ATTR,"1")' in func_text("syncState"),
)
check(
    "tick restores the marker on a connected clone before remounting",
    'if(!btnEl.hasAttribute(BTN_ATTR)) setAttr(btnEl,BTN_ATTR,"1");' in text,
)

# --- D3: own volume_up glyph, always centered -----------------------------
check("neutral volume_up glyph defined", 'const ICON_PATH=' in text and '"volume_up"' in text)
check(
    "glyph is built in a [data-vot-tv-glyph] box inside yt-button-graphic",
    'const GLYPH_ATTR="data-vot-tv-glyph"' in text
    and "function glyphBox()" in text
    and 'wrap.setAttribute(GLYPH_ATTR,"1")' in text
    and "const graphic=icon.parentElement||el;" in text
    and "graphic.appendChild(glyphBox())" in text,
)
check(
    "yt-icon font glyph is hidden instead of rebuilt inside",
    'icon.style.display="none"' in text
    and "applyIconBox" not in text
    and "while(icon.firstChild)" not in text
    and "glyphSvg" not in text,
)
check(
    "alreadyDecorated looks at the glyph box and the hidden icon",
    "glyphIsMounted" in func_text("alreadyDecorated")
    and 'el.querySelector("["+GLYPH_ATTR+"] svg path["+ICON_ATTR+\'="volume_up"]\')' in text
    and 'icon.style.display!=="none"' in func_text("alreadyDecorated"),
)
check(
    "avatar / channel-logo nodes are removed from the clone",
    "yt-avatar-icon" in text
    and "yt-avatar-stack" in text
    and "yt-img-shadow" in text,
)
check(
    "svg is 36x36 with viewBox and the icon marker",
    'svg.setAttribute("viewBox","0 0 24 24")' in text
    and 'svg.setAttribute("width","36")' in text
    and 'p.setAttribute(ICON_ATTR,"volume_up")' in text,
)
check(
    "36x36 glyph wrapper is centered through CSSOM",
    'wrap.style.width="36px"' in text
    and 'wrap.style.alignItems="center"' in text
    and 'wrap.style.justifyContent="center"' in text
    and 'svg.style.width="36px"' in text,
)
check("legacy cc_inherited marker is gone", "cc_inherited" not in text)
check(
    "no icon means no button (mountState no-icon)",
    "if(!decorate(el))" in text and 'mountState="no-icon"' in text,
)

# --- D5: marker survives a re-render as a JS property ----------------------
check(
    "__votTile is set on the clone",
    'const TILE_PROP="__votTile"' in text
    and "el[TILE_PROP]=true" in text,
)
check(
    "uniqueness counts __votTile plus the attribute",
    "function ourTiles()" in text
    and "el[TILE_PROP]===true||el.hasAttribute(BTN_ATTR)" in text
    and "const clones=ourTiles();" in text,
)
check(
    "isOurs prefers focusNode and still accepts an event target",
    "focusNode()" in func_text("isOurs")
    and 'e.target.closest("[data-vot-tv-button]")' in func_text("isOurs")
    and 'e.target.closest("#"+PILL_ID)' in func_text("isOurs"),
)
check(
    "anchorCandidate excludes our tiles by property and attribute",
    "el[TILE_PROP]===true||el.hasAttribute(BTN_ATTR)" in func_text("anchorCandidate"),
)

# --- D4: honest status, success only while audio advances -----------------
check("audioAdvancing() counts advancing shadow-DOM tracks", "function audioAdvancing()" in text)
check(
    "advance window >=400 ms and >=0.1 s, per element",
    "a.__votAdv" in text and "now-prev.ts<400" in text and "t-prev.t>=0.1" in text,
)
check(
    "paused/ended/readyState<2 tracks are not playing",
    "a.paused||a.ended||a.readyState<2" in text,
)
check(
    "status machine: success only when playing",
    'playing?"success"' in text
    and 'st==="loading"?"loading"' in text
    and '(st==="error"||st==="success")?"error":"none"' in text,
)
check(
    "aria-pressed follows playing, not VOT data-status",
    'setAttr(btnEl,"aria-pressed",s.playing?"true":"false")' in text,
)
check(
    "data-vot-status follows the computed status",
    'setAttr(btnEl,"data-vot-status",s.status)' in text,
)
check(
    "title uses honest wording",
    '"включена"' in text and '"звук недоступен"' in text and '"выключена"' in text,
)
check(
    "__votTv exposes status/playing/st/anchor/mountState/audio",
    "playing:false" in text
    and "mountState:" in text
    and "g.audio={count:s.audio.count,advancing:s.audio.advancing}" in text,
)
check("MutationObserver on VOT status", "attributeFilter:[\"data-status\"]" in text)

# --- D5: activation, focus bridge, fallbacks, upstream patches ------------
check(
    "direct handleTranslationBtnClick call kept",
    "vh.uiManager.handleTranslationBtnClick()" in text,
)
check(
    "fallbacks still present (overlay button, hotkey)",
    "findTranslateButton()" in text and "pressHotkey()" in text,
)
check(
    "focus bridge enters virtual focus from the engine-focused anchor",
    "function anchorContainer()" in text
    and "function engineFocus(el)" in text
    and "function enterVirtual()" in text
    and "function exitVirtual()" in text
    and 'if(dir==="left"&&!vf&&engineFocus(ac)){' in func_text("bridgeFocus")
    and "enterVirtual();" in func_text("bridgeFocus"),
)
check(
    "virtual focus borrows YouTube's own ring class",
    'const RING=/[?&]votring=css(?:&|=|$)/.test(location.search)?"css":"class";' in text
    and "function ringOn(el,on)" in text
    and 'el.classList.add("zylon-focus")' in func_text("ringOn")
    and 'el.classList.remove("zylon-focus")' in func_text("ringOn"),
)
check(
    "anchor ring is stripped on enter and restored on exit",
    "vfAnchorEls=[]" in text
    and 'closest("ytlr-button-renderer")' in func_text("enterVirtual")
    and 'closest("ytlr-captions-button")' in func_text("enterVirtual")
    and "unringAnchors()" in func_text("enterVirtual")
    and "for(const el of vfAnchorEls){" in func_text("exitVirtual")
    and 'el.classList.add("zylon-focus")' in func_text("exitVirtual"),
)
check(
    "enterVirtual focuses the clone and counts entries",
    "btnEl.focus({preventScroll:true})" in func_text("enterVirtual")
    and "vfEnters" in func_text("enterVirtual")
    and "virtualFocus:false,vfEnters:0,ringMode:RING" in text,
)
check(
    "exitVirtual clears the ring, observer and DOM focus",
    "vfObs.disconnect()" in func_text("exitVirtual")
    and "ringOn(btnEl,false)" in func_text("exitVirtual")
    and "if(btnEl&&document.activeElement===btnEl){try{btnEl.blur()}catch(_){}}" in func_text("exitVirtual")
    and "vfAnchorEls=[];" in func_text("exitVirtual"),
)
check(
    "MutationObserver re-strips the anchor ring while vf",
    "vfObs=new MutationObserver" in func_text("enterVirtual")
    and 'attributeFilter:["class"]' in func_text("enterVirtual"),
)
check(
    "RIGHT is swallowed and releases the virtual focus",
    'if(dir==="right"){' in func_text("bridgeFocus")
    and "exitVirtual();" in func_text("bridgeFocus")
    and "swallow(e);" in func_text("bridgeFocus"),
)
check(
    "LEFT is swallowed while virtual focus holds the tile",
    'if(dir==="left"){swallow(e);return}' in func_text("bridgeFocus"),
)
check(
    "UP/DOWN leave without swallowing the key",
    'if(dir==="up"||dir==="down"){exitVirtual();return}' in func_text("bridgeFocus"),
)
check(
    "BACK hands focus back to the engine",
    'e.keyCode===4||e.key==="GoBack"||e.key==="Escape"||e.key==="Backspace"' in func_text("bridgeFocus"),
)
check(
    "tick ends a stale virtual focus and re-asserts the ring",
    "vfTick();" in func_text("tick")
    and "function vfTick()" in text
    and "if(!btnEl||!btnEl.isConnected||!panelVisible()){exitVirtual();return}" in func_text("vfTick")
    and 'if(!btnEl.classList.contains("zylon-focus")) ringOn(btnEl,true);' in func_text("vfTick")
    and "unringAnchors();" in func_text("vfTick"),
)
check(
    "panel visibility is read from the anchor, not from the overlay",
    "function panelVisible()" in text
    and "function panelReady()" not in text
    and "const anchor=currentAnchor;" in func_text("panelVisible")
    and "anchor.getBoundingClientRect()" in func_text("panelVisible")
    and 'el.classList.contains("zylon-hidden")' not in func_text("panelVisible")
    and "panelVisible()" in func_text("bridgeFocus")
    and "panelVisible();" in func_text("ensurePlacement"),
)
check(
    "__votTv reports placement and visibility for probes",
    'placement:"overlay",visible:false' in text
    and 'g.placement="overlay";' in text
    and 'g.visible=!!(btnEl&&btnEl.isConnected&&btnEl.style.display!=="none");' in text,
)
check(
    "focusNode reports the clone while virtual focus holds",
    "if(vf&&btnEl&&btnEl.isConnected) return btnEl;" in func_text("focusNode"),
)
check(
    "paintFocus is wired to focus/blur only in css mode",
    'if(RING==="css"){' in func_text("bind")
    and 'el.addEventListener("focus",()=>paintFocus(el,true));' in func_text("bind"),
)
check(
    "removing the clone also ends the virtual focus",
    "exitVirtual();" in func_text("removeClone"),
)

# --- D7: keys arrive with e.key only, target is not focus ------------------
check(
    "arrowDir reads e.key before e.code/keyCode",
    'const k=e.key||"",c=e.code||"";' in text
    and 'if(k==="ArrowLeft"||c==="ArrowLeft"||e.keyCode===37) return "left";' in text
    and 'if(k==="ArrowRight"||c==="ArrowRight"||e.keyCode===39) return "right";' in text,
)
check(
    "focusNode() reads document.activeElement and __votTile",
    "function focusNode()" in text
    and "const a=document.activeElement;" in func_text("focusNode")
    and "if(a.__votTile) return a;" in func_text("focusNode"),
)
check(
    "bridgeFocus is driven by engineFocus, not document.activeElement alone",
    "engineFocus(ac)" in func_text("bridgeFocus")
    and "function engineFocus(el)" in text
    and 'el.classList.contains("zylon-focus")' in func_text("engineFocus"),
)
activate_def = re.search(r"const isActivateKey=e=>(.*?);", text, re.S)
check(
    "isActivateKey accepts e.key===\"Enter\"",
    bool(activate_def) and 'e.key==="Enter"' in activate_def.group(1),
)

# 7. pill is legacy-only
check("legacy query gate", 'const LEGACY_PILL=/[?&]votbtn=legacy(?:&|=|$)/.test(location.search)' in text)
pill_calls = [m.start() for m in re.finditer(r"mountPill\(\)", text)]
tick_section = text[text.index("function tick()"):text.index("function tick()") + 900]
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
# 10. generator is the source of truth
check(
    "key helpers are defined exactly once",
    all(text.count("function " + n + "(") == 1 for n in
        ("removeClone", "placeOverlay", "panelVisible", "ensurePlacement")),
)
check("adapter lives in the generator", "ADAPTER = r'''" in gen)
check("bundle was produced by the generator", "Generated from VOT" in text[:200])

failed = [c for c in checks if not c[1]]
width = max(len(c[0]) for c in checks)
for name, ok, detail in checks:
    print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}  {detail}")
print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
sys.exit(1 if failed else 0)
