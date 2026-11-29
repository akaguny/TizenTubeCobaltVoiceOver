#!/usr/bin/env python3
"""Build the TizenTube VOT userscript bundle for Cobalt/Android TV.

Source-of-truth for vot_android_tv.user.js: takes the upstream VOT bundle,
wraps it with a Greasemonkey compatibility shim and a TV adapter, and writes
the result into cobalt/shell/embedded_resources/cobalt_java_script_polyfill/.

The TV adapter adds what upstream VOT lacks on a TV:
  * a native-looking "Озвучка" button inside the player control panel, cloned
    from the "Субтитры" button so it inherits the TV focus engine (D-pad),
  * a hotkey fallback (double-press OK on the remote),
  * an opt-in floating pill (`?votbtn=legacy`) for debugging only,
  * sane TV defaults (button position, hotkey code).

Usage:
    python3 tools/vot/build_vot_bundle.py <upstream VOT .user.js> <out .user.js>
"""
import argparse
import re
from pathlib import Path

# --- Greasemonkey compatibility layer -------------------------------------
# Network prefers the native `votNet` bridge exposed by the browser process
# (it is not subject to CORS); it falls back to XMLHttpRequest if the bridge
# is absent. Storage goes through localStorage, GM.* is the promise flavour.
SHIM = r'''
/* TizenTube VOT GM compatibility layer (TV). */
(function(){
  const PREFIX="tizentube-vot:";
  const key=x=>PREFIX+String(x);
  const parse=(raw,fallback)=>{try{return raw===null?fallback:JSON.parse(raw)}catch(_){return fallback}};
  const store={
    get:(k,d)=>parse(localStorage.getItem(key(k)),d),
    set:(k,v)=>localStorage.setItem(key(k),JSON.stringify(v)),
    del:k=>localStorage.removeItem(key(k)),
    list:()=>Object.keys(localStorage).filter(k=>k.startsWith(PREFIX)).map(k=>k.slice(PREFIX.length)),
  };
  // Seed TV defaults before VOT boots (it reads settings from storage).
  try{
    // ingest.nirel.cc is intentionally blocked; sending reports only wastes time.
    store.set("sendErrorReports",false);
    // Use api.browser.yandex.ru directly. The vtrans worker used by proxy mode
    // 1 times out on this device, and api.browser.yandex.ru is allowlisted by
    // the native bridge, so it still bypasses renderer CORS.
    store.set("translateProxyEnabled",0);
    store.set("translateProxyEnabledDefault",false);
    // There is no mouse on a TV, so VOT's auto-hide leaves the overlay at
    // opacity 0 forever (no pointermove can bring it back). Keep it visible.
    store.set("autoHideButtonDelay",86400000);
    if(store.get("tvDefaultsSeeded",false)!==__VQ__){
      store.set("translationHotkey","V");
      store.set("buttonPos","right");
      store.set("localeLangOverride","ru");
      store.set("tvDefaultsSeeded",__VQ__);
    }
  }catch(_){}

  globalThis.GM_getValue=(k,d)=>store.get(k,d);
  globalThis.GM_setValue=(k,v)=>store.set(k,v);
  globalThis.GM_deleteValue=k=>store.del(k);
  globalThis.GM_listValues=()=>store.list();
  // YouTube TV ships a CSP without 'unsafe-inline', so a <style> element is
  // dropped with a console violation. A constructable stylesheet is not.
  const adopted=[];
  globalThis.GM_addStyle=css=>{
    const text=String(css||"");
    try{
      if(typeof CSSStyleSheet==="function"&&"adoptedStyleSheets" in document){
        const sheet=new CSSStyleSheet();
        sheet.replaceSync(text);
        document.adoptedStyleSheets=[...document.adoptedStyleSheets,sheet];
        adopted.push(sheet);
        return sheet;
      }
    }catch(_){}
    const s=document.createElement("style");
    s.textContent=text;
    (document.head||document.documentElement).appendChild(s);
    return s;
  };

  function base64ToBytes(b64){
    const bin=atob(b64||"");
    const out=new Uint8Array(bin.length);
    for(let i=0;i<bin.length;i++) out[i]=bin.charCodeAt(i);
    return out;
  }
  function bytesToBase64(bytes){
    let binary="";
    const chunk=0x8000;
    for(let i=0;i<bytes.length;i+=chunk){
      binary+=String.fromCharCode.apply(null,bytes.subarray(i,i+chunk));
    }
    return btoa(binary);
  }
  function toBytes(data){
    if(data instanceof ArrayBuffer) return new Uint8Array(data);
    if(ArrayBuffer.isView(data)) return new Uint8Array(data.buffer,data.byteOffset,data.byteLength);
    return null;
  }
  function headerValue(headers,name){
    if(!headers) return "";
    const m=new RegExp("^"+name+":\\s*(.*)$","im").exec(headers);
    return m?m[1].trim():"";
  }
  function buildResponse(o,req,r){
    const text=typeof r.responseText==="string"?r.responseText:"";
    const headers=typeof r.responseHeaders==="string"?r.responseHeaders:"";
    let body=text;
    if(o.responseType==="arraybuffer"||o.responseType==="blob"){
      const bytes=r.responseBase64?base64ToBytes(r.responseBase64):new TextEncoder().encode(text);
      if(o.responseType==="arraybuffer") body=bytes.buffer;
      else body=new Blob([bytes],{type:headerValue(headers,"content-type")||"application/octet-stream"});
    }
    return {finalUrl:r.url||req.url,readyState:4,status:r.status,statusText:r.statusText||"",response:body,responseText:text,responseHeaders:headers};
  }
  let netSeq=0;
  function votNetRequest(o){
    const net=globalThis.votNet;
    if(!net||typeof net.postMessage!=="function"||typeof net.addEventListener!=="function") return null;
    const id=++netSeq;
    const headers={};
    if(o.headers) for(const k of Object.keys(o.headers)) headers[k]=String(o.headers[k]);
    const req={id,method:String(o.method||"GET").toUpperCase(),url:String(o.url||""),headers,timeoutMs:Number(o.timeout)||30000,
      wantBase64:o.responseType==="arraybuffer"||o.responseType==="blob"};
    let done=false,timer=null;
    const cleanup=()=>{
      if(timer){clearTimeout(timer);timer=null}
      try{net.removeEventListener("message",onMessage)}catch(_){}
    };
    const finish=(kind,payload)=>{
      if(done)return;
      done=true;
      cleanup();
      if(kind==="load")(o.onload||(()=>{}))(payload);
      else if(kind==="timeout")(o.ontimeout||o.onerror||(()=>{}))(payload);
      else (o.onerror||(()=>{}))(payload);
    };
    const onMessage=e=>{
      let r;
      try{r=typeof e.data==="string"?JSON.parse(e.data):e.data}catch(_){return}
      if(!r||r.id!==id)return;
      if(r.error){
        if(r.error==="timeout") finish("timeout",{status:0,error:"timeout",statusText:"timeout"});
        else finish("error",{status:0,error:r.error,statusText:r.error});
        return;
      }
      finish("load",buildResponse(o,req,r));
    };
    net.addEventListener("message",onMessage);
    // Safety net in case the browser side never answers.
    timer=setTimeout(()=>finish("timeout",{status:0,error:"timeout",statusText:"timeout"}),req.timeoutMs+5000);
    const post=()=>{try{net.postMessage(JSON.stringify(req))}catch(e){finish("error",{status:0,error:String(e)})}};
    if(typeof Blob!=="undefined"&&o.data instanceof Blob){
      // VOT wraps protobuf payloads in a Blob; JSON.stringify would send
      // "[object Blob]" and the backend answers 400. Read it as bytes.
      o.data.arrayBuffer().then(buf=>{
        if(done)return;
        req.bodyBase64=bytesToBase64(new Uint8Array(buf));
        post();
      },e=>finish("error",{status:0,error:String(e)}));
    }else{
      if(o.data!==undefined&&o.data!==null){
        if(typeof o.data==="string"){
          req.body=o.data;
        }else{
          const bytes=toBytes(o.data);
          if(bytes) req.bodyBase64=bytesToBase64(bytes);
          else req.body=String(o.data);
        }
      }
      post();
    }
    return {abort:()=>{
      if(done)return;
      done=true;
      cleanup();
      (o.onabort||(()=>{}))({status:0,error:"abort",statusText:"abort"});
    }};
  }
  // Cache hints are not CORS-safelisted. Sending them turns a simple request
  // into a preflight, and the VOT backends answer OPTIONS with 405.
  const PREFLIGHT_ONLY_HEADERS=new Set(["cache-control","pragma","user-agent","host","connection","content-length"]);
  const isCrossOrigin=url=>{try{return new URL(url,location.href).origin!==location.origin}catch(_){return true}};
  function xhrRequest(o){
    const url=String(o.url||"");
    const xhr=new XMLHttpRequest();
    xhr.open(o.method||"GET",url,true);
    if(o.responseType==="arraybuffer"||o.responseType==="blob") xhr.responseType=o.responseType;
    if(o.timeout) xhr.timeout=o.timeout;
    if(o.headers) for(const h of Object.keys(o.headers)) {
      if(isCrossOrigin(url)&&PREFLIGHT_ONLY_HEADERS.has(String(h).toLowerCase())) continue;
      try{xhr.setRequestHeader(h,o.headers[h])}catch(_){}
    }
    xhr.onload=()=>{
      const binary=xhr.responseType==="arraybuffer"||xhr.responseType==="blob";
      const body=binary?xhr.response:xhr.responseText;
      const res={finalUrl:xhr.responseURL,readyState:4,status:xhr.status,statusText:xhr.statusText,response:body,responseText:binary?"":xhr.responseText,responseHeaders:xhr.getAllResponseHeaders()};
      (o.onload||(()=>{}))(res);
      if(o.onreadystatechange) o.onreadystatechange(res);
    };
    xhr.onerror=()=>(o.onerror||(()=>{}))({status:0,error:"xhr error"});
    xhr.ontimeout=()=>(o.ontimeout||o.onerror||(()=>{}))({status:0,error:"timeout"});
    xhr.onabort=()=>(o.onabort||(()=>{}))({status:0,error:"abort"});
    try{xhr.send(o.data===undefined?null:o.data)}catch(e){(o.onerror||(()=>{}))({status:0,error:String(e)})}
    return {abort:()=>{try{xhr.abort()}catch(_){}}};
  }
  function request(o){return votNetRequest(o)||xhrRequest(o)}
  globalThis.GM_xmlhttpRequest=request;
  globalThis.GM_fetch=(u,o)=>fetch(u,o);
  globalThis.GM={
    getValue:async(...a)=>store.get(...a),
    setValue:async(...a)=>store.set(...a),
    deleteValue:async(...a)=>store.del(...a),
    listValues:async()=>store.list(),
    getValues:async o=>Object.fromEntries(Object.entries(o||{}).map(([k,v])=>[k,store.get(k,v)])),
    notification:x=>console.info("[VOT]",x),
    xmlHttpRequest:o=>new Promise((resolve,reject)=>request({...o,onload:resolve,onerror:reject})),
  };
  globalThis.GM_info={script:{name:"VOT Android TV",version:"__V__"},scriptHandler:"TizenTube Cobalt"};
})();
'''

# --- TV adapter: native player-panel button + remote hotkey ---------------
# The remote cannot reach a floating div, and a floating div does not look
# like part of YouTube TV. So the button is a clone of the native "Субтитры"
# button inside the player control panel: it inherits the panel layout, the
# show/hide behaviour and the tile styling. D-pad reachability is NOT inherited
# (focus is a closed component model); the virtual-focus bridge further down
# provides it.
ADAPTER = r'''
/* VOT TV adapter: "Озвучка" in the player panel + remote hotkey fallback. */
(function(){
  const HOTKEY="KeyV";          // must match translationHotkey seeded above ("V")
  const HOTKEY_KEY="v";
  const PILL_ID="vot-tv-toggle";// floating pill, debug only (?votbtn=legacy)
  const BTN_ATTR="data-vot-tv-button";
  const ICON_ATTR="data-vot-tv-icon";
  const GLYPH_ATTR="data-vot-tv-glyph";
  const TILE_PROP="__votTile";
  const LEGACY_PILL=/[?&]votbtn=legacy(?:&|=|$)/.test(location.search);
  // Focus-ring mode. "class" copies YouTube's own `zylon-focus` class onto the
  // clone (default), "css" is the old CSSOM outline kept for A/B via
  // `?votring=css` so the ring can be compared on a device without a rebuild.
  const RING=/[?&]votring=css(?:&|=|$)/.test(location.search)?"css":"class";
  // Material "volume_up" glyph: a neutral stand-in for "audio track".
  const ICON_PATH="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z";
  const SVG_NS="http://www.w3.org/2000/svg";
  // Anchor priority inside the bottom control row. The overlay always stands
  // one tile LEFT of the first matching button; the fallback uses the rightmost
  // button of the play/pause row and still draws one width to its left.
  const ANCHOR_PRIORITIES=[
    /субтитр|subtitles?|(^|\W)cc(\W|$)/i,
    /настройк|settings/i,
    /мини-плеер|miniplayer/i,
  ];
  const PLAY_PAUSE=/приостановить|воспроизвести|pause|play/i;
  let btnEl=null,pillEl=null,timer=null,lastEnter=0,lastEnterUp=0,lastActivate=0;
  let currentAnchor=null,lastHref=location.href,domObserver=null;
  // Virtual-focus state: while `vf` is true the engine keeps focus on the real
  // anchor and we treat the clone as focused (ring + swallowed keys).
  let vf=false,vfAnchorEls=[],vfObs=null;

  // A same-value setAttribute still emits a MutationRecord. Our own DOM
  // observer listens for childList only, but comparing first also keeps the
  // panel clean for YouTube's own observers.
  function setAttr(el,name,value){
    if(el.getAttribute(name)===value) return;
    el.setAttribute(name,value);
  }
  globalThis.__votTv={lastEnter:0,lastTrigger:null,lastTriggerAt:0,legacyPill:LEGACY_PILL,
    native:false,status:"none",playing:false,st:"none",anchor:null,
    mountState:"idle",audio:{count:0,advancing:0},
    placement:"overlay",visible:false,
    virtualFocus:false,vfEnters:0,ringMode:RING};

  function pressHotkey(){
    const opts={code:HOTKEY,key:HOTKEY_KEY,bubbles:true,cancelable:true,composed:true};
    document.dispatchEvent(new KeyboardEvent("keydown",opts));
    setTimeout(()=>document.dispatchEvent(new KeyboardEvent("keyup",opts)),40);
  }

  function findTranslateButton(){
    for(const host of document.querySelectorAll("vot-shadow-host")){
      const root=host.shadowRoot;
      if(!root) continue;
      const btn=root.querySelector(".vot-overlay .vot-segment.vot-translate-button")||
                root.querySelector(".vot-translate-button");
      if(btn) return btn;
    }
    return null;
  }

  function votStatus(){
    for(const host of document.querySelectorAll("vot-shadow-host")){
      const root=host.shadowRoot;
      if(!root) continue;
      const seg=root.querySelector(".vot-overlay .vot-segmented-button")||
                root.querySelector(".vot-segmented-button");
      if(seg) return seg.getAttribute("data-status")||"none";
    }
    return "none";
  }

  // VOT's own `data-status` lies on builds without an mp3 decoder: it reports
  // "success" while no dub is audible. Count only tracks whose `currentTime`
  // advanced by at least 0.1 s over a >=400 ms window. A single nonzero
  // `currentTime` or a paused leftover track is not enough.
  function audioAdvancing(){
    let count=0,advancing=0;
    for(const host of document.querySelectorAll("vot-shadow-host")){
      const root=host.shadowRoot;
      if(!root) continue;
      for(const a of root.querySelectorAll("audio")){
        count++;
        if(a.paused||a.ended||a.readyState<2){a.__votAdv=null;continue}
        const now=Date.now(),t=a.currentTime;
        const prev=a.__votAdv;
        if(!prev){a.__votAdv={t,ts:now};continue}
        if(now-prev.ts<400) continue;
        if(t-prev.t>=0.1) advancing++;
        a.__votAdv={t,ts:now};
      }
    }
    return {count,advancing};
  }

  function stateNow(){
    const st=votStatus();
    const audio=audioAdvancing();
    const playing=audio.advancing>0;
    // `success` only with an audible, advancing track. VOT saying `success`
    // without sound is downgraded to `error` (the mp3-decoder case).
    const status=playing?"success":
      st==="loading"?"loading":
      (st==="error"||st==="success")?"error":"none";
    return {st,playing,status,audio};
  }

  // VOT's translate button reacts to pointerup, not click (and click() does
  // nothing). Dispatching a real PointerEvent drives its own handler.
  function dispatchPointer(el,type){
    const opts={bubbles:true,cancelable:true,composed:true,button:0,
      buttons:type==="pointerdown"?1:0,pointerId:1,pointerType:"mouse",isPrimary:true};
    try{el.dispatchEvent(new PointerEvent(type,opts))}
    catch(_){el.dispatchEvent(new MouseEvent(type,opts))}
  }

  function triggerVot(){
    // Preferred: drive VOT's own action directly. The overlay button itself is
    // often invisible/unclickable on TV, and its pointer handlers are flaky.
    const vh=globalThis.__votVideoHandler;
    try{
      if(vh?.uiManager?.votOverlayView?.isInitialized?.()){
        vh.uiManager.handleTranslationBtnClick().catch(()=>{});
        globalThis.__votTv.lastTrigger="api";
        setTimeout(syncState,300);
        return "api";
      }
    }catch(_){}
    const btn=findTranslateButton();
    if(btn){
      try{btn.focus({preventScroll:true})}catch(_){}
      dispatchPointer(btn,"pointerdown");
      dispatchPointer(btn,"pointerup");
      globalThis.__votTv.lastTrigger="ui";
      setTimeout(syncState,300);
      return "ui";
    }
    pressHotkey();
    globalThis.__votTv.lastTrigger="hotkey";
    return "hotkey";
  }

  // --- the native-looking panel button ------------------------------------
  // Attributes that would either leak the CC button's identity or re-attach
  // YouTube's own handlers to the clone. Listener functions themselves are
  // never copied by cloneNode(true), only these declarative hooks are.
  const DROP_ATTRS=["id","jsaction","jscontroller","jsdata","jsshadow","jsname",
    "for","name","value","aria-controls","aria-owns","aria-haspopup",
    "aria-expanded","aria-keyshortcuts","aria-describedby","aria-labelledby",
    "aria-activedescendant","aria-label"];
  // Descendants keep their structural hooks (jsshadow/jsslot drive the
  // component stylesheet); only duplicate ids and stale aria wiring go.
  const DROP_DESC=["id","for","aria-controls","aria-owns","aria-activedescendant",
    "aria-describedby","aria-labelledby","aria-label","jsaction","jscontroller","jsdata"];
  function strip(el,names){
    const all=names.slice();
    const attrs=el.attributes;
    for(let i=0;i<attrs.length;i++){
      // Stale data-* hooks from the CC button would be re-read by the page.
      if(attrs[i].name.indexOf("data-")===0) all.push(attrs[i].name);
    }
    for(const n of all){try{el.removeAttribute(n)}catch(_){}}
  }
  function sanitize(root){
    strip(root,DROP_ATTRS);
    for(const el of root.querySelectorAll("*")) strip(el,DROP_DESC);
  }

  // Give the clone our own audio glyph and the caption "Озвучка". The clone
  // may come from ANY panel button (avatars included), so the icon node is
  // fully emptied and rebuilt; no foreign glyph/logo may survive. If there is
  // no icon node to rebuild, refuse to mount (better no button than a logo).
  // Cobalt paints YouTube's native glyphs with an icon font pseudo-element,
  // not an SVG child: a light <svg> placed inside yt-icon gets computed width
  // 0 and drifts right/down. Keep the glyph next to yt-icon (in
  // yt-button-graphic) and hide the icon node so its font glyph disappears.
  function iconNode(el){
    return el.querySelector("yt-icon")||el.querySelector("c3-icon");
  }

  function glyphIsMounted(el){
    return !!el.querySelector("["+GLYPH_ATTR+"] svg path["+ICON_ATTR+'="volume_up"]');
  }

  function alreadyDecorated(el){
    if(!glyphIsMounted(el)) return false;
    const icon=iconNode(el);
    if(!icon||icon.style.display!=="none") return false;
    if(el.querySelector("img,yt-img-shadow,yt-avatar-icon,yt-avatar-stack")) return false;
    // The page may re-render the caption without touching our glyph: the tile
    // must not read "Субтитры" again.
    const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT,null);
    while(walker.nextNode()){
      const v=(walker.currentNode.nodeValue||"").trim();
      if(v&&v.length<120&&v!=="Озвучка") return false;
    }
    return true;
  }

  function glyphBox(){
    const wrap=document.createElement("div");
    wrap.setAttribute(GLYPH_ATTR,"1");
    wrap.style.width="36px";
    wrap.style.height="36px";
    wrap.style.display="flex";
    wrap.style.alignItems="center";
    wrap.style.justifyContent="center";
    const svg=document.createElementNS(SVG_NS,"svg");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("width","36");
    svg.setAttribute("height","36");
    svg.setAttribute("aria-hidden","true");
    svg.setAttribute("focusable","false");
    svg.style.display="block";
    svg.style.width="36px";
    svg.style.height="36px";
    const p=document.createElementNS(SVG_NS,"path");
    p.setAttribute("d",ICON_PATH);
    p.setAttribute("fill","currentColor");
    p.setAttribute(ICON_ATTR,"volume_up");
    svg.appendChild(p);
    wrap.appendChild(svg);
    return wrap;
  }

  function decorate(el){
    const icon=iconNode(el);
    if(!icon) return false;
    // A cloned avatar/caption button must never keep the channel logo.
    for(const bad of el.querySelectorAll("img,yt-img-shadow,yt-avatar-icon,yt-avatar-stack")){
      try{bad.remove()}catch(_){}
    }
    // The icon-font glyph must go; the visible glyph lives in yt-button-graphic.
    try{icon.style.display="none"}catch(_){}
    const graphic=icon.parentElement||el;
    if(!el.querySelector("["+GLYPH_ATTR+"]")){
      try{graphic.appendChild(glyphBox())}catch(_){return false}
    }
    el.setAttribute(ICON_ATTR,"volume_up");
    let labelOk=false;
    const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT,null);
    const nodes=[];
    while(walker.nextNode()) nodes.push(walker.currentNode);
    for(const n of nodes){
      const t=(n.nodeValue||"").trim();
      if(!t||t.length>=120) continue;
      // Keep exactly one visible caption to avoid "Озвучка Озвучка".
      n.nodeValue=labelOk?"":"Озвучка";
      labelOk=true;
    }
    el.setAttribute("data-vot-tv-label",labelOk?"text":"aria-only");
    return true;
  }

  function activate(e){
    if(e){
      if(e.preventDefault)e.preventDefault();
      if(e.stopPropagation)e.stopPropagation();
    }
    const now=Date.now();
    if(now-lastActivate<500) return;
    lastActivate=now;
    globalThis.__votTv.lastTriggerAt=now;
    triggerVot();
  }

  const isActivateKey=e=>
    e.key==="Enter"||e.key===" "||e.key==="Spacebar"||
    e.code==="Enter"||e.code==="NumpadEnter"||e.code==="Space"||
    e.keyCode===13||e.keyCode===32;

  // YouTube draws the focus ring itself for its own controls; a clone is not
  // in its focus model, so paint the ring ourselves. CSSOM writes survive the
  // page CSP, a style attribute would not.
  function paintFocus(el,on){
    const S=el.style;
    S.outline=on?"3px solid rgba(255,255,255,.95)":"none";
    S.outlineOffset=on?"-3px":"";
    S.borderRadius=on?"6px":"";
    S.backgroundColor=on?"rgba(255,255,255,.16)":"";
  }

  function bind(el){
    if(el.__votBound) return;
    el.__votBound=true;
    // Only the CSSOM fallback ring follows DOM focus. In "class" mode the ring
    // is YouTube's own `zylon-focus`, applied by the virtual-focus bridge; a
    // second outline on focus/blur would double it.
    if(RING==="css"){
      el.addEventListener("focus",()=>paintFocus(el,true));
      el.addEventListener("blur",()=>paintFocus(el,false));
    }
    // Capture phase: the player also listens for Enter (play/pause), so our
    // activation must not reach it.
    el.addEventListener("click",activate,true);
    el.addEventListener("keydown",e=>{if(isActivateKey(e)) activate(e)},true);
    el.addEventListener("keyup",e=>{
      if(isActivateKey(e)){
        if(e.preventDefault)e.preventDefault();
        if(e.stopPropagation)e.stopPropagation();
      }
    },true);
  }

  function labelOf(el){
    if(!el) return "";
    const own=el.getAttribute&&el.getAttribute("aria-label");
    if(own&&own.trim()) return own.trim();
    const inner=el.querySelector&&el.querySelector("[aria-label]");
    if(inner){
      const v=inner.getAttribute("aria-label")||"";
      if(v.trim()) return v.trim();
    }
    return (el.textContent||"").replace(/\s+/g," ").trim();
  }

  function viewportWidth(){
    return window.innerWidth||document.documentElement.clientWidth||0;
  }

  function viewportHeight(){
    return window.innerHeight||document.documentElement.clientHeight||0;
  }

  // The left group ("Канал", "Подписаться", avatar) is not transport control.
  // A panel candidate is visible, its centre sits right of that group
  // (vw*0.35) and it lives in the lower half of the screen (vh*0.5), which
  // rules out top bars. Play/pause is NOT required: on the measured Xiaomi
  // panel its centre is exactly vw/2, so a "right half" test dropped it.
  function anchorCandidate(el){
    if(!el||el[TILE_PROP]===true||el.hasAttribute(BTN_ATTR)) return false;
    const r=el.getBoundingClientRect();
    if(!(r.width>0&&r.height>0)) return false;
    const vw=viewportWidth(),vh=viewportHeight();
    return vw>0&&vh>0&&(r.left+r.width/2)>vw*0.35&&r.top>=vh*0.5;
  }

  // A yt-button-container is nested inside YouTube's own single-renderer
  // wrappers (YTLR-*-BUTTON > YTLR-*-BUTTON-RENDERER > YT-ICON-BUTTON). Those
  // wrappers are one slot in the panel row. Climbing the chain of single-child
  // parents finds the element that actually sits in the row, which is what
  // groups candidates into rows in findAnchor(); the clone itself is never
  // inserted there any more (it would join the engine's focus model).
  function anchorSlot(el){
    let slot=el;
    while(slot.parentElement&&slot.parentElement!==document.body&&
          slot.parentElement!==document.documentElement&&
          slot.parentElement.children.length===1&&
          slot.parentElement.firstElementChild===slot) slot=slot.parentElement;
    return slot;
  }

  function rowFromSlot(slot){
    return slot&&slot.parentElement;
  }

  function candidates(scope){
    const out=[];
    if(!scope) return out;
    for(const el of scope.querySelectorAll("yt-button-container")){
      if(anchorCandidate(el)) out.push(el);
    }
    return out;
  }

  // Fixed priority by aria-label, then the rightmost tile of the busiest row.
  // The row is picked with play/pause as a hint when it exists, but never
  // required: if no play/pause is found the row with the most candidates is
  // used. A screen with no candidate at all is the only "no anchor" case. The
  // overlay is always drawn one anchor width to the LEFT of `el`.
  function findAnchor(){
    const allCands=candidates(document);
    if(!allCands.length) return null;
    let hintRow=null;
    for(const el of allCands){
      if(PLAY_PAUSE.test(labelOf(el))){hintRow=rowFromSlot(anchorSlot(el));break}
    }
    let rowCands=hintRow?candidates(hintRow):[];
    if(!rowCands.length){
      const byRow=new Map();
      for(const el of allCands){
        const row=rowFromSlot(anchorSlot(el));
        if(!row) continue;
        const list=byRow.get(row)||[];
        list.push(el);
        byRow.set(row,list);
      }
      for(const list of byRow.values()){
        if(!rowCands||list.length>rowCands.length) rowCands=list;
      }
    }
    for(const re of ANCHOR_PRIORITIES){
      for(const el of rowCands){
        if(re.test(labelOf(el))) return {el,mode:"before"};
      }
      for(const el of allCands){
        if(re.test(labelOf(el))) return {el,mode:"before"};
      }
    }
    const list=rowCands.length?rowCands:allCands;
    let last=list[0];
    for(const el of list){
      if(el.getBoundingClientRect().left>=last.getBoundingClientRect().left) last=el;
    }
    return {el:last,mode:"after"};
  }

  // Cobalt's yt-button-container re-render drops data-* attributes, so a probe
  // can momentarily see zero [data-vot-tv-button] nodes. The JS property
  // survives re-renders and is the authoritative "this is ours" marker.
  function ourTiles(){
    const out=[];
    for(const el of document.querySelectorAll("yt-button-container")){
      if(el[TILE_PROP]===true||el.hasAttribute(BTN_ATTR)) out.push(el);
    }
    return out;
  }

  function removeClone(){
    exitVirtual();
    for(const n of ourTiles()){
      if(n!==btnEl) n.remove();
    }
    if(btnEl&&btnEl.isConnected){try{btnEl.remove()}catch(_){}}
    btnEl=null;
    currentAnchor=null;
    globalThis.__votTv.native=false;
    globalThis.__votTv.anchor=null;
    globalThis.__votTv.visible=false;
  }

  // Size and slot both come from the anchor, so nothing has to be measured
  // against the row: the overlay is `position:fixed` in <body> and simply
  // copies the anchor's box, shifted one tile to the left.
  function placeOverlay(el,info){
    let r=null;
    try{r=info.el.getBoundingClientRect()}catch(_){}
    if(!r||!(r.width>0&&r.height>0)) return false;
    const S=el.style;
    S.position="fixed";
    S.left=Math.max(0,r.left-r.width)+"px";
    S.top=r.top+"px";
    S.width=r.width+"px";
    S.height=r.height+"px";
    S.zIndex="2147482000";
    S.margin="0";
    S.boxSizing="border-box";
    return true;
  }

  // YouTube rebuilds the panel row on every show/hide and the panel itself
  // only fades out (`opacity:0`) or gets `zylon-hidden`. Re-derive the overlay
  // geometry from the current anchor on every tick; no anchor means the
  // overlay leaves the DOM entirely.
  function ensurePlacement(){
    if(!btnEl||!btnEl.isConnected) return false;
    const info=findAnchor();
    if(!info){
      try{btnEl.remove()}catch(_){}
      currentAnchor=null;
      globalThis.__votTv.mountState="no-anchor";
      globalThis.__votTv.anchor=null;
      globalThis.__votTv.visible=false;
      return false;
    }
    const anchor=info.el;
    currentAnchor=anchor;
    // The overlay must stay a child of <body>. Anything inside the row becomes
    // part of the engine's walk (see the note above panelVisible()).
    if(btnEl.parentElement!==document.body){
      try{document.body.appendChild(btnEl)}catch(_){return false}
    }
    btnEl[TILE_PROP]=true;
    setAttr(btnEl,"role","button");
    setAttr(btnEl,"hybridnavfocusable","true");
    setAttr(btnEl,"tabindex","-1");
    setAttr(btnEl,"aria-label","Озвучка");
    // A yt-button-container re-render drops unknown data-* attributes; without
    // the marker the tile would be mistaken for an anchor and the OK/LEFT
    // handlers (which look the marker up from the event target) would stop
    // matching. Re-assert it with the rest of our attributes.
    setAttr(btnEl,BTN_ATTR,"1");
    const placed=placeOverlay(btnEl,info);
    const visible=placed&&panelVisible();
    btnEl.style.display=visible?"":"none";
    globalThis.__votTv.mountState="mounted";
    globalThis.__votTv.anchor=labelOf(anchor);
    globalThis.__votTv.visible=visible;
    return placed;
  }

  function mountNative(){
    // Exactly one instance: any extra clone is a leftover from an older mount.
    for(const n of ourTiles()){
      if(n!==btnEl) n.remove();
    }
    const info=findAnchor();
    if(!info){
      if(btnEl&&btnEl.isConnected){try{btnEl.remove()}catch(_){}}
      globalThis.__votTv.mountState="no-anchor";
      globalThis.__votTv.anchor=null;
      globalThis.__votTv.visible=false;
      return false;
    }
    let el=btnEl;
    if(!el){
      el=info.el.cloneNode(true);
      el.__votBound=false;
      el[TILE_PROP]=true;
      // cloneNode(true) drops listeners; sanitize() drops the declarative ones.
      sanitize(el);
      el.setAttribute(BTN_ATTR,"1");
      el.setAttribute("role","button");
      el.setAttribute("aria-label","Озвучка");
      el.setAttribute("aria-pressed","false");
      el.setAttribute("hybridnavfocusable","true");
      el.setAttribute("tabindex","-1");
    }
    // The engine takes ANY child of the panel row into its focus model, so a
    // clone placed in the row can be reached by ArrowRight and then swallow
    // every later key (measured on TCL). Attaching it to <body> and drawing it
    // as a fixed overlay is the only way to sit in the panel visually while
    // staying invisible to the engine's walk.
    try{document.body.appendChild(el)}catch(_){
      try{el.remove()}catch(_){}
      btnEl=null;
      currentAnchor=null;
      globalThis.__votTv.mountState="no-anchor";
      globalThis.__votTv.anchor=null;
      globalThis.__votTv.visible=false;
      return false;
    }
    btnEl=el;
    if(!placeOverlay(el,info)){
      try{el.remove()}catch(_){}
      btnEl=null;
      currentAnchor=null;
      globalThis.__votTv.mountState="no-anchor";
      globalThis.__votTv.anchor=null;
      globalThis.__votTv.visible=false;
      return false;
    }
    if(!decorate(el)){
      // A tile with a foreign glyph (avatar/logo) must not be shown.
      try{el.remove()}catch(_){}
      btnEl=null;
      currentAnchor=null;
      globalThis.__votTv.mountState="no-icon";
      globalThis.__votTv.anchor=null;
      globalThis.__votTv.visible=false;
      return false;
    }
    currentAnchor=info.el;
    bind(el);
    globalThis.__votTv.mountState="mounted";
    globalThis.__votTv.anchor=labelOf(info.el);
    globalThis.__votTv.visible=panelVisible();
    el.style.display=globalThis.__votTv.visible?"":"none";
    syncState();
    // A custom element re-upgrades after insertion and may re-render its own
    // template, wiping the swapped glyph. Re-apply once the dust settles.
    setTimeout(()=>{if(btnEl===el){try{decorate(el);syncState()}catch(_){}}},250);
    setTimeout(()=>{if(btnEl===el){try{decorate(el);syncState()}catch(_){}}},1000);
    return true;
  }

  // --- legacy floating pill (?votbtn=legacy) ------------------------------
  function mountPill(){
    if(pillEl&&pillEl.isConnected) return true;
    const player=document.querySelector(".html5-video-player")||document.querySelector("video")?.parentElement;
    if(!player) return false;
    let btn=document.getElementById(PILL_ID);
    if(btn){pillEl=btn;return true}
    btn=document.createElement("div");
    btn.id=PILL_ID;
    btn.textContent="Озвучка VOT";
    btn.setAttribute("role","button");
    btn.setAttribute("tabindex","0");
    btn.setAttribute("aria-label","Включить или выключить озвучку VOT");
    // Individual CSSOM writes: a style attribute would be refused by the CSP.
    const S=btn.style;
    S.position="fixed";S.right="48px";S.bottom="96px";S.zIndex="2147483000";
    S.padding="10px 18px";S.borderRadius="24px";S.fontFamily="sans-serif";
    S.fontSize="20px";S.fontWeight="600";S.lineHeight="1.2";
    S.backgroundColor="rgba(0,0,0,.65)";S.color="#fff";
    S.border="2px solid rgba(255,255,255,.35)";
    S.pointerEvents="auto";S.userSelect="none";
    S.transition="background .15s,border-color .15s";
    btn.addEventListener("focus",()=>{btn.style.background="rgba(200,40,40,.85)"});
    btn.addEventListener("blur",()=>{btn.style.background="rgba(0,0,0,.65)"});
    btn.addEventListener("click",activate);
    btn.addEventListener("keydown",e=>{if(isActivateKey(e)) activate(e)});
    (player.parentElement||player).appendChild(btn);
    pillEl=btn;
    syncPillVisibility();
    if(!timer) timer=setInterval(tick,1200);
    syncState();
    for(const ev of ["play","pause","loadedmetadata","emptied","durationchange"]){
      document.addEventListener(ev,e=>{
        if(e.target&&e.target.tagName==="VIDEO") syncPillVisibility();
      },true);
    }
    return true;
  }

  function syncPillVisibility(){
    if(!pillEl) return;
    const v=document.querySelector("video");
    const hasVideo=!!v&&isFinite(v.duration)&&v.duration>0;
    pillEl.style.display=hasVideo?"block":"none";
  }

  // --- state reflection ---------------------------------------------------
  function syncState(){
    const s=stateNow();
    if(btnEl&&btnEl.isConnected){
      setAttr(btnEl,"data-vot-status",s.status);
      setAttr(btnEl,"aria-pressed",s.playing?"true":"false");
      setAttr(btnEl,"title","Озвучка VOT: "+
        (s.status==="success"?"включена":
         s.status==="loading"?"перевод…":
         s.status==="error"?"звук недоступен":"выключена"));
      const glyph=btnEl.querySelector("["+GLYPH_ATTR+"]");
      if(glyph){
        // CSSOM write: the page CSP rejects a style attribute on TV.
        try{glyph.style.color=s.playing?"#ff5252":s.status==="error"?"#ff8a80":""}catch(_){}
      }
      if(!alreadyDecorated(btnEl)) decorate(btnEl);
      btnEl[TILE_PROP]=true;
      setAttr(btnEl,"aria-label","Озвучка");
      // YouTube's re-render drops unknown attributes from the tile; the D-pad
      // bridge relies on this one, so re-assert it with the state.
      setAttr(btnEl,"hybridnavfocusable","true");
      setAttr(btnEl,BTN_ATTR,"1");
    }
    if(pillEl&&pillEl.isConnected){
      const t=s.playing?"Озвучка: вкл":"Озвучка VOT";
      if(pillEl.textContent!==t) pillEl.textContent=t;
      setAttr(pillEl,"data-vot-status",s.status);
      pillEl.style.borderColor=s.playing?"#ff5252":"rgba(255,255,255,.35)";
    }
    const g=globalThis.__votTv;
    g.status=s.status;
    g.playing=s.playing;
    g.st=s.st;
    g.audio={count:s.audio.count,advancing:s.audio.advancing};
    g.native=!!(btnEl&&btnEl.isConnected);
    g.placement="overlay";
    g.visible=!!(btnEl&&btnEl.isConnected&&btnEl.style.display!=="none");
    g.virtualFocus=vf;
    g.ringMode=RING;
  }

  // React to VOT's own state changes instead of waiting for the next tick.
  function watchVot(){
    for(const host of document.querySelectorAll("vot-shadow-host")){
      if(host.__votWatched) continue;
      const root=host.shadowRoot;
      if(!root) continue;
      const seg=root.querySelector(".vot-overlay .vot-segmented-button")||
                root.querySelector(".vot-segmented-button");
      if(!seg) continue;
      host.__votWatched=true;
      try{
        new MutationObserver(()=>syncState()).observe(seg,{attributes:true,attributeFilter:["data-status"]});
      }catch(_){}
      for(const a of root.querySelectorAll("audio")){
        if(a.__votWatched) continue;
        a.__votWatched=true;
        for(const ev of ["play","pause","ended","emptied"]){
          a.addEventListener(ev,()=>syncState());
        }
      }
    }
  }

  function tick(){
    // SPA navigation can swap the watch page without yt-navigate-finish.
    if(!LEGACY_PILL&&location.href!==lastHref){
      lastHref=location.href;
      removeClone();
    }
    vfTick();
    // Exactly one instance, even if an older mount left an extra clone.
    const clones=ourTiles();
    if(clones.length>1){
      for(const n of clones){if(n!==btnEl) n.remove()}
    }
    watchVot();
    if(LEGACY_PILL){
      if(!mountPill()){syncState();return}
    }else if(btnEl&&btnEl.isConnected){
      // A re-rendered clone is still ours even though its data-* attributes
      // were dropped: restore the marker instead of creating a second node.
      if(!btnEl.hasAttribute(BTN_ATTR)) setAttr(btnEl,BTN_ATTR,"1");
      if(!ensurePlacement()){syncState();return}
      // YouTube may re-render the tile's internals (caption, glyph) without
      // replacing the node, so re-assert our look.
      if(!alreadyDecorated(btnEl)&&!decorate(btnEl)){
        try{btnEl.remove()}catch(_){}
        btnEl=null;
        currentAnchor=null;
        globalThis.__votTv.mountState="no-icon";
        globalThis.__votTv.anchor=null;
        syncState();
        return;
      }
    }else if(!mountNative()){
      syncState();
      return;
    }
    syncState();
  }

  function ensureTimer(){if(!timer) timer=setInterval(tick,1200)}

  // --- double-press OK fallback -------------------------------------------
  function fireToggle(){
    const now=Date.now();
    if(now-(globalThis.__votTv.lastTriggerAt||0)<1000) return;
    globalThis.__votTv.lastTriggerAt=now;
    if(!LEGACY_PILL&&!(btnEl&&btnEl.isConnected)){mountNative()}
    triggerVot();
  }

  const isOkKey=e=>e.code==="Enter"||e.code==="NumpadEnter"||e.keyCode===13||e.key==="Enter";

  // --- D-pad focus bridge: virtual focus ---------------------------------
  // Focus in YouTube TV is a closed "zylon" component model, not DOM focus. A
  // component with `props.focused=true` gets the `zylon-focus` class on render
  // and its DOM node becomes `document.activeElement`; the class is painted
  // along the whole focus path (measured on TCL BeyondTV, Cobalt 27.lts.10).
  // An injected node cannot enter that model, so `btnEl.focus()` does not hold
  // and no ring appears. Because the overlay lives outside the panel row, no row
  // walk can reach it either, so RIGHT from "Сохранить" never lands on our tile
  // and the engine cannot get stuck there (a row child did exactly that on TCL).
  // Therefore the clone gets a *virtual* focus: the engine stays on the real
  // anchor, we copy the engine's own `zylon-focus` class onto the clone, strip
  // it from the anchor, and swallow the keys while focus is "ours".
  // On this TV e.code is empty for the D-pad and keyCode is sometimes missing
  // from the second event of a pair, so e.key is the only reliable direction
  // source (with keyCode 37/39/38/40 as fallback).
  const arrowDir=e=>{
    const k=e.key||"",c=e.code||"";
    if(k==="ArrowLeft"||c==="ArrowLeft"||e.keyCode===37) return "left";
    if(k==="ArrowRight"||c==="ArrowRight"||e.keyCode===39) return "right";
    if(k==="ArrowUp"||c==="ArrowUp"||e.keyCode===38) return "up";
    if(k==="ArrowDown"||c==="ArrowDown"||e.keyCode===40) return "down";
    return "";
  };
  // Only bridge while the panel is actually on screen: YouTube hides it with
  // opacity 0 / pointer-events none rather than removing it, and stealing
  // arrows from a hidden panel would break page navigation.
  //
  // The overlay lives in <body>, so climbing the ancestors from the clone says
  // nothing about the panel. Walk the chain from `currentAnchor` instead (the
  // chain includes the panel container, which is where `opacity:0` and
  // `zylon-hidden` are applied) and require a non-zero anchor box.
  function panelVisible(){
    const anchor=currentAnchor;
    if(!anchor||!anchor.isConnected) return false;
    let r=null;
    try{r=anchor.getBoundingClientRect()}catch(_){}
    if(!r||!(r.width>0&&r.height>0)) return false;
    let el=anchor;
    while(el&&el!==document.documentElement){
      let cs=null;
      try{cs=getComputedStyle(el)}catch(_){}
      if(cs){
        if(cs.display==="none"||cs.visibility==="hidden") return false;
        if(cs.opacity!==""&&Number(cs.opacity)===0) return false;
      }
      // No `zylon-hidden` test: the panel's own actions container carries that
      // class while the panel is on screen (measured on TCL), so treating it as
      // hidden hides the tile whenever the panel actually shows.
      el=el.parentElement;
    }
    return true;
  }
  function swallow(e){
    if(e.preventDefault)e.preventDefault();
    if(e.stopImmediatePropagation)e.stopImmediatePropagation();
    else if(e.stopPropagation)e.stopPropagation();
  }

  // The real anchor, resolved to a yt-button-container. `currentAnchor` is the
  // resolved anchor itself (the bridge must also work when "Субтитры" is
  // absent and the anchor is "Настройки"/"Мини-плеер").
  function anchorContainer(){
    const a=currentAnchor;
    if(!a||!a.isConnected) return null;
    if(a.tagName==="YT-BUTTON-CONTAINER") return a;
    return a.querySelector("yt-button-container");
  }
  // True when the engine itself considers `el` focused. On this platform DOM
  // focus alone is not proof (it is replaced on every render), hence the class.
  function engineFocus(el){
    if(!el) return false;
    try{
      if(el.classList&&el.classList.contains("zylon-focus")) return true;
    }catch(_){}
    const a=document.activeElement;
    return !!a&&(a===el||(el.contains&&el.contains(a)));
  }
  // Ring abstraction: YouTube's own class in "class" mode, the CSSOM outline
  // in "css" mode (`?votring=css`) for A/B without a rebuild.
  function ringOn(el,on){
    if(!el) return;
    try{
      if(RING==="class"){
        if(on) el.classList.add("zylon-focus");
        else el.classList.remove("zylon-focus");
      }else{
        paintFocus(el,on);
      }
    }catch(_){}
  }
  // The engine returns `zylon-focus` to the anchor whenever it re-renders (it
  // believes it still owns focus). Keep peeling it off while `vf` so the ring
  // never appears twice.
  function unringAnchors(){
    for(const el of vfAnchorEls){
      try{el.classList.remove("zylon-focus")}catch(_){}
    }
  }
  function enterVirtual(){
    if(vf||!btnEl) return;
    vf=true;
    const ac=anchorContainer();
    vfAnchorEls=[];
    if(ac){
      // The class lives on the whole focus path; remember every node we strip
      // so the exit can put it back exactly where it was.
      const path=[ac];
      const rr=ac.closest&&ac.closest("ytlr-button-renderer");
      const cb=ac.closest&&ac.closest("ytlr-captions-button");
      if(rr) path.push(rr);
      if(cb) path.push(cb);
      for(const el of path){
        if(el.classList&&el.classList.contains("zylon-focus")){
          try{el.classList.remove("zylon-focus")}catch(_){}
          vfAnchorEls.push(el);
        }
      }
      try{
        vfObs=new MutationObserver(()=>{if(vf) unringAnchors()});
        vfObs.observe(ac,{attributes:true,attributeFilter:["class"],subtree:true});
      }catch(_){vfObs=null}
    }
    ringOn(btnEl,true);
    // The acceptance check reads `document.activeElement`, so it must be the
    // clone; this is cosmetic only and may be reverted by the next render.
    try{btnEl.focus({preventScroll:true})}catch(_){}
    try{globalThis.__votTv.vfEnters=(globalThis.__votTv.vfEnters||0)+1}catch(_){}
  }
  function exitVirtual(){
    try{if(vfObs) vfObs.disconnect()}catch(_){}
    vfObs=null;
    if(!vf){
      try{ringOn(btnEl,false)}catch(_){}
      return;
    }
    vf=false;
    ringOn(btnEl,false);
    for(const el of vfAnchorEls){
      try{
        if(el.isConnected&&el.classList&&!el.classList.contains("zylon-focus")){
          el.classList.add("zylon-focus");
        }
      }catch(_){}
    }
    if(btnEl&&document.activeElement===btnEl){try{btnEl.blur()}catch(_){}}
    vfAnchorEls=[];
  }

  // Keep the virtual focus honest between key presses. The panel auto-hides
  // ~5.5 s after the last key the app saw; the engine then moves focus to
  // YTLR-PROGRESS-BAR and our tick removes the clone (no anchor). Either way
  // the virtual focus must end, otherwise a stale ring or a stuck key gate
  // survives the panel. In "class" mode also re-assert the ring on the clone
  // and peel it off the anchor, because the engine re-renders its own class
  // back onto the anchor whenever it still believes it owns focus.
  function vfTick(){
    if(!vf) return;
    try{
      if(!btnEl||!btnEl.isConnected||!panelVisible()){exitVirtual();return}
      if(RING==="class"){
        if(!btnEl.classList.contains("zylon-focus")) ringOn(btnEl,true);
        unringAnchors();
      }
    }catch(_){
      try{exitVirtual()}catch(_){}
    }
  }

  function bridgeFocus(e){
    try{
      if(!panelVisible()){if(vf) exitVirtual();return}
      const ac=anchorContainer();
      if(!ac){if(vf) exitVirtual();return}
      const dir=arrowDir(e);
      // LEFT from the engine-focused anchor enters the virtual focus. Note the
      // engine never lands on the clone by itself.
      if(dir==="left"&&!vf&&engineFocus(ac)){
        swallow(e);
        enterVirtual();
        return;
      }
      if(!vf) return;
      if(dir==="right"){
        // Stay in the model: hand focus back to the anchor, whose own class is
        // restored by exitVirtual(), so RIGHT never falls through to
        // "Управление скоростью"/"Настройки".
        swallow(e);
        exitVirtual();
        return;
      }
      if(dir==="left"){swallow(e);return}
      if(dir==="up"||dir==="down"){exitVirtual();return}
      // BACK / Escape leaves the panel: let the engine handle it.
      if(e.keyCode===4||e.key==="GoBack"||e.key==="Escape"||e.key==="Backspace"){
        exitVirtual();
      }
    }catch(_){}
  }
  window.addEventListener("keydown",bridgeFocus,true);
  // The JS property survives a re-render, the data-* attribute does not, so
  // the property is the primary marker and the attribute is compatibility.
  // Under virtual focus DOM focus may have drifted away from the clone, but the
  // key still belongs to us: report the clone so activation sees it.
  function focusNode(){
    if(vf&&btnEl&&btnEl.isConnected) return btnEl;
    const a=document.activeElement;
    if(!a) return null;
    if(a.__votTile) return a;
    if(a.closest&&a.closest("[data-vot-tv-button]")) return a;
    return null;
  }
  function isOurs(e){
    return !!(focusNode()||(e&&e.target&&e.target.closest&&
      (e.target.closest("[data-vot-tv-button]")||e.target.closest("#"+PILL_ID))));
  }

  // The player listens for OK on `document` in the capture phase (play/pause),
  // which runs before any listener on our own button. Grab the key at `window`
  // capture -- the earliest point -- so pressing OK on our button only toggles
  // the dub. Registered before the double-OK fallback so that fallback never
  // sees this same event.
  window.addEventListener("keydown",e=>{
    if(e.repeat||!isActivateKey(e)||!isOurs(e)) return;
    if(e.preventDefault)e.preventDefault();
    if(e.stopImmediatePropagation)e.stopImmediatePropagation();
    else if(e.stopPropagation)e.stopPropagation();
    activate(null);
  },true);
  window.addEventListener("keyup",e=>{
    if(!isActivateKey(e)||!isOurs(e)) return;
    if(e.preventDefault)e.preventDefault();
    if(e.stopImmediatePropagation)e.stopImmediatePropagation();
    else if(e.stopPropagation)e.stopPropagation();
  },true);

  // Double-press OK anywhere on the page is the fallback for remotes that
  // cannot move focus onto injected elements. YouTube toggles play/pause
  // twice, which nets out to no change; nothing is cancelled here.
  window.addEventListener("keydown",e=>{
    if(e.repeat||!isOkKey(e)||isOurs(e)) return;
    const now=Date.now();
    globalThis.__votTv.lastEnter=now;
    if(now-lastEnter<800&&now-lastEnter>30){lastEnter=0;fireToggle();}
    else lastEnter=now;
  },true);
  document.addEventListener("keyup",e=>{
    if(!isOkKey(e)||isOurs(e)) return;
    const now=Date.now();
    if(now-lastEnterUp<800&&now-lastEnterUp>30){lastEnterUp=0;fireToggle();}
    else lastEnterUp=now;
  },false);

  // YouTube rebuilds the control panel on every show/hide and on SPA
  // navigation; a 1.2 s poll alone would leave a visible gap. Watch the DOM
  // and remount on the first mutation that mentions a button container.
  let domTimer=null,lastDomTick=0;
  function observeDom(){
    if(domObserver) return;
    try{
      domObserver=new MutationObserver(()=>{
        if(domTimer) return;
        const wait=Math.max(0,500-(Date.now()-lastDomTick));
        domTimer=setTimeout(()=>{domTimer=null;lastDomTick=Date.now();try{tick()}catch(_){}},wait);
      });
      domObserver.observe(document.documentElement,{childList:true,subtree:true});
      // No `attributes:true`: our own state writes would feed the observer.
    }catch(_){domObserver=null}
  }

  function boot(){tick();ensureTimer();observeDom()}
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",boot,{once:true});
  else boot();
  // YouTube TV swaps pages without a reload.
  globalThis.addEventListener("yt-navigate-finish",()=>{
    lastHref=location.href;
    if(!LEGACY_PILL) removeClone();
    boot();
  });
})();
'''


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path, help="upstream VOT .user.js")
    ap.add_argument("output", type=Path, help="bundle to write")
    args = ap.parse_args()

    src = args.source.read_text(encoding="utf-8")
    m = re.search(r"^//\s*@version\s+([^\s]+)", src, re.M)
    version = m.group(1) if m else None
    if not version:
        m = re.search(r"LostConnection|VOT\s+(\d+\.\d+\.\d+)", src)
        version = m.group(1) if m else None
    if not version:
        version = "1.12.10"
    mark = "// ==/UserScript=="
    body = src[src.find(mark) + len(mark):].lstrip() if mark in src else src

    # Upstream mounts its UI on `#container` for YouTube TV. On the TV DOM that
    # element exists but does not contain the <video>, so VOT's video observer
    # never finds a container and the overlay is never created. Mount on the
    # player element that actually wraps the video instead.
    tv_selector_old = "startsWith(`/tv`),selector:`#container`"
    tv_selector_new = "startsWith(`/tv`),selector:`.html5-video-player`"
    tv_selector_count = body.count(tv_selector_old)
    if tv_selector_count != 1:
        raise SystemExit(
            "expected exactly one YouTube TV site selector in the upstream "
            f"bundle, found {tv_selector_count}; update build_vot_bundle.py"
        )
    body = body.replace(tv_selector_old, tv_selector_new)

    # VOT ignores sites whose URL contains localhost/private hosts, to avoid
    # treating direct video URLs as pages it can inject into. The TizenTube TV
    # app passes a `http://localhost:8012/apps/YouTube` query parameter, which
    # makes VOT skip every site and never create its overlay. Only the origin
    # and path should decide whether the page is local.
    local_url_old = "if(o.exec(window.location.href))return[];"
    local_url_new = (
        "if(o.exec(window.location.origin+window.location.pathname))return[];"
    )
    local_url_count = body.count(local_url_old)
    if local_url_count != 1:
        raise SystemExit(
            "expected exactly one local-URL site guard in the upstream "
            f"bundle, found {local_url_count}; update build_vot_bundle.py"
        )
    body = body.replace(local_url_old, local_url_new)

    # Expose the VideoHandler so the TV adapter can invoke VOT's own
    # translation action directly. On TV the overlay button has a zero-size
    # box and its pointer handlers are not reliable.
    video_handler_old = "createVideoHandler:(e,t,n)=>new AR(e,t,n)"
    video_handler_new = (
        "createVideoHandler:(e,t,n)=>{const h=new AR(e,t,n);"
        "globalThis.__votVideoHandler=h;return h}"
    )
    video_handler_count = body.count(video_handler_old)
    if video_handler_count != 1:
        raise SystemExit(
            "expected exactly one VideoHandler factory in the upstream "
            f"bundle, found {video_handler_count}; update build_vot_bundle.py"
        )
    body = body.replace(video_handler_old, video_handler_new)

    # YouTube TV has no #movie_player, so VOT's YouTube adapter cannot read
    # videoData and translates fail with "No video ID found". The watch hash
    # always carries v=<id>; use it as the authoritative source on TV.
    video_data_old = (
        "async function WP(e){if(!e.videoData?.videoId||(GP(e)&&"
        "(e.videoData=await e.getVideoData()),!e.videoData?.videoId))"
        "throw new xw(`VOTNoVideoIDFound`);return e.videoData}"
    )
    video_data_new = (
        "async function WP(e){if(/(^|\\.)youtube(-nocookie|kids)?\\.com$/i.test("
        "location.hostname)){const m=/(?:[?&#]v=)([\\w-]{11})/.exec("
        "location.hash+location.search);if(m&&e.videoData?.videoId!==m[1])"
        "e.videoData={...(e.videoData||{}),videoId:m[1],isStream:false}}"
        "if(!e.videoData?.videoId||(GP(e)&&(e.videoData=await e.getVideoData()),"
        "!e.videoData?.videoId))throw new xw(`VOTNoVideoIDFound`);"
        "return e.videoData}"
    )
    video_data_count = body.count(video_data_old)
    if video_data_count != 1:
        raise SystemExit(
            "expected exactly one video-ID guard in the upstream bundle, "
            f"found {video_data_count}; update build_vot_bundle.py"
        )
    body = body.replace(video_data_old, video_data_new)

    # VOT forces translateProxyEnabled=1 when it does not recognize the script
    # handler, which routes requests to vot-worker.vtrans.eu.cc. That host is
    # unreachable from this device (timeouts); api.browser.yandex.ru works and
    # is still routed through the native bridge by VOT's host policy.
    proxy_force_old = (
        "!this.data.translateProxyEnabled&&ls&&"
        "(this.data.translateProxyEnabled=1)"
    )
    proxy_force_count = body.count(proxy_force_old)
    if proxy_force_count != 1:
        raise SystemExit(
            "expected exactly one forced proxy-mode branch in the upstream "
            f"bundle, found {proxy_force_count}; update build_vot_bundle.py"
        )
    body = body.replace(proxy_force_old, "0")

    # VOT asks cloudflare-dns.com for the country (used for proxy heuristics).
    # That probe is unreachable on this device and only logs an error. The
    # result lives in a closure variable, not in GM storage, so seed it
    # statically instead of issuing the request.
    country_probe_old = (
        "SR((await(await ws(`https://cloudflare-dns.com/cdn-cgi/trace`,"
        "{timeout:7e3})).text()).split(`\n`).find(e=>e.startsWith(`loc=`))"
        "?.slice(4,6).toUpperCase())"
    )
    country_probe_new = "SR(`RU`)"
    country_probe_count = body.count(country_probe_old)
    if country_probe_count != 1:
        raise SystemExit(
            "expected exactly one country probe in the upstream bundle, "
            f"found {country_probe_count}; update build_vot_bundle.py"
        )
    body = body.replace(country_probe_old, country_probe_new)

    out = (
        f"// Generated from VOT {version} + TV adapter\n"
        "(function(){\n"
        'if(!/(^|\\.)youtube(-nocookie|kids)?\\.com$/i.test(location.hostname||""))return;\n'
        + SHIM.replace("__VQ__", f'"{version}"').replace("__V__", version)
        + "\n"
        + body
        + "\n"
        + ADAPTER
        + "\n})();\n"
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(out, encoding="utf-8")
    print(f"wrote {args.output} ({len(out)} bytes, VOT {version})")


if __name__ == "__main__":
    main()
