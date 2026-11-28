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
# show/hide behaviour and (critically) `hybridnavfocusable`, the attribute
# the TV spatial-navigation engine uses to make an element D-pad reachable.
ADAPTER = r'''
/* VOT TV adapter: "Озвучка" in the player panel + remote hotkey fallback. */
(function(){
  const HOTKEY="KeyV";          // must match translationHotkey seeded above ("V")
  const HOTKEY_KEY="v";
  const PILL_ID="vot-tv-toggle";// floating pill, debug only (?votbtn=legacy)
  const BTN_ATTR="data-vot-tv-button";
  const ICON_ATTR="data-vot-tv-icon";
  const LEGACY_PILL=/[?&]votbtn=legacy(?:&|=|$)/.test(location.search);
  // Material "volume_up" glyph: a neutral stand-in for "audio track".
  const ICON_PATH="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z";
  const SVG_NS="http://www.w3.org/2000/svg";
  let btnEl=null,pillEl=null,timer=null,lastEnter=0,lastEnterUp=0,lastActivate=0;

  // A same-value setAttribute still emits a MutationRecord. Our own DOM
  // observer listens for childList only, but comparing first also keeps the
  // panel clean for YouTube's own observers.
  function setAttr(el,name,value){
    if(el.getAttribute(name)===value) return;
    el.setAttribute(name,value);
  }
  globalThis.__votTv={lastEnter:0,lastTrigger:null,lastTriggerAt:0,legacyPill:LEGACY_PILL,native:false,status:"none"};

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

  // Second, independent "is it really on" signal: VOT plays a separate audio
  // track element inside its shadow root while the dub is active. Status alone
  // can lag behind reality. Require an actually advancing track, otherwise a
  // leftover <audio> from a previous translation would report "on" forever.
  function votAudioPlaying(){
    for(const host of document.querySelectorAll("vot-shadow-host")){
      const root=host.shadowRoot;
      if(!root) continue;
      const a=root.querySelector("audio");
      if(a&&!a.paused&&!a.ended&&a.currentTime>0) return true;
    }
    return false;
  }

  function stateNow(){
    const st=votStatus();
    const playing=votAudioPlaying();
    const on=st==="loading"||st==="success"||(st!=="error"&&playing);
    return {st,on,playing};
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
    "aria-describedby","aria-labelledby","jsaction","jscontroller","jsdata"];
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

  // Give the clone an audio glyph and the caption "Озвучка". Sibling buttons
  // are icon-only 72x72 tiles, so text nodes are only rewritten when the
  // source button actually had a caption; nothing is added to the layout.
  // Rewriting the glyph on every tick would make it flicker, so bail out when
  // the DOM already shows exactly our icon and caption.
  function alreadyDecorated(el){
    const svg=el.querySelector("yt-icon svg");
    if(!svg||svg.children.length!==1) return false;
    const only=svg.firstElementChild;
    if(!only||only.getAttribute(ICON_ATTR)!=="volume_up") return false;
    // The page may re-render the caption without touching our glyph: the tile
    // must not read "Субтитры" again.
    const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT,null);
    while(walker.nextNode()){
      const v=(walker.currentNode.nodeValue||"").trim();
      if(v&&v.length<120&&v!=="Озвучка") return false;
    }
    return true;
  }

  function glyphSvg(){
    const svg=document.createElementNS(SVG_NS,"svg");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("focusable","false");
    svg.setAttribute("aria-hidden","true");
    const p=document.createElementNS(SVG_NS,"path");
    p.setAttribute("d",ICON_PATH);
    p.setAttribute("fill","currentColor");
    p.setAttribute(ICON_ATTR,"volume_up");
    svg.appendChild(p);
    return svg;
  }

  function decorate(el){
    if(alreadyDecorated(el)) return true;
    let iconOk=false;
    for(const icon of el.querySelectorAll("yt-icon")){
      const svg=icon.querySelector("svg");
      try{
        if(svg){
          svg.setAttribute("viewBox","0 0 24 24");
          while(svg.firstChild) svg.removeChild(svg.firstChild);
          const p=document.createElementNS(SVG_NS,"path");
          p.setAttribute("d",ICON_PATH);
          p.setAttribute("fill","currentColor");
          p.setAttribute(ICON_ATTR,"volume_up");
          svg.appendChild(p);
          iconOk=true;
        }else{
          const c3=icon.querySelector("c3-icon");
          if(c3){c3.setAttribute("icon-name","volume_up");iconOk=true}
        }
      }catch(_){}
    }
    if(!iconOk){
      // Third markup variant: no <svg> at all. Put our own glyph inside the
      // existing <yt-icon> so the tile keeps its native box and alignment.
      const icon=el.querySelector("yt-icon");
      if(icon){
        try{icon.appendChild(glyphSvg());iconOk=true}catch(_){}
      }
    }
    el.setAttribute(ICON_ATTR,iconOk?"volume_up":"cc_inherited");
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
    return iconOk;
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

  const isActivateKey=e=>e.code==="Enter"||e.code==="NumpadEnter"||e.code==="Space"||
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
    el.addEventListener("focus",()=>paintFocus(el,true));
    el.addEventListener("blur",()=>paintFocus(el,false));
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

  function findCcButton(){
    const nodes=document.querySelectorAll('yt-button-container[role="button"],yt-button-container[hybridnavfocusable="true"]');
    for(const el of nodes){
      // Never match our own clone (it carries the CC classes by design).
      if(el.hasAttribute(BTN_ATTR)) continue;
      const label=(el.getAttribute("aria-label")||"")+" "+(el.textContent||"");
      if(/субтитр|subtitles?|cc\b/i.test(label)) return el;
    }
    // Fallback from the CDP snapshot: the right-hand cluster is
    // `.IyOmLc.jwtBef.RRVukb` and its first button is "Субтитры".
    const cluster=document.querySelector(".IyOmLc.jwtBef,.jwtBef.RRVukb,.IyOmLc.RRVukb");
    if(cluster){
      const kids=cluster.querySelectorAll("yt-button-container");
      for(const k of kids){if(!k.hasAttribute(BTN_ATTR)) return k}
    }
    return null;
  }

  // YouTube rebuilds the panel rows (a tile can be replaced by a fresh row).
  // The clone then stays in a stale row: it is painted far from «Субтитры» and
  // the re-render drops hybridnavfocusable, so the D-pad bridge has nothing to
  // focus. Re-anchor to the current CC tile's row on every tick — cheap when
  // the parent already matches.
  function ensurePlacement(){
    if(!btnEl||!btnEl.isConnected) return false;
    const cc=findCcButton();
    if(!cc||!cc.parentElement) return false;
    if(btnEl.parentElement!==cc.parentElement){
      try{cc.parentElement.insertBefore(btnEl,cc)}catch(_){return false}
    }
    setAttr(btnEl,"role","button");
    setAttr(btnEl,"hybridnavfocusable","true");
    setAttr(btnEl,"tabindex","-1");
    setAttr(btnEl,"aria-label","Озвучка");
    return true;
  }

  function mountNative(){
    if(btnEl&&btnEl.isConnected){ensurePlacement();return true}
    const cc=findCcButton();
    if(!cc||!cc.parentElement) return false;
    const cluster=cc.parentElement;
    let el=cluster.querySelector("["+BTN_ATTR+"]");
    if(!el){
      el=cc.cloneNode(true);
      el.__votBound=false;
      // cloneNode(true) drops listeners; sanitize() drops the declarative ones.
      sanitize(el);
      el.setAttribute(BTN_ATTR,"1");
      el.setAttribute("role","button");
      el.setAttribute("aria-label","Озвучка");
      el.setAttribute("aria-pressed","false");
      el.setAttribute("hybridnavfocusable","true");
      el.setAttribute("tabindex","-1");
      cluster.insertBefore(el,cc);
    }
    btnEl=el;
    bind(el);
    decorate(el);
    syncState();
    // A custom element re-upgrades after insertion and may re-render its own
    // template, wiping the swapped glyph. Re-apply once the dust settles.
    setTimeout(()=>{try{decorate(el);syncState()}catch(_){}},250);
    setTimeout(()=>{try{decorate(el);syncState()}catch(_){}},1000);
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
      setAttr(btnEl,"aria-pressed",s.on?"true":"false");
      setAttr(btnEl,"data-vot-status",s.st);
      setAttr(btnEl,"title","Озвучка VOT: "+(s.st==="loading"?"перевод…":
        s.on?"включена":s.st==="error"?"ошибка":"выключена"));
      const glyph=btnEl.querySelector("["+ICON_ATTR+"]");
      const icon=btnEl.querySelector("yt-icon")||glyph&&glyph.closest("yt-icon");
      if(icon){
        // CSSOM write: the page CSP rejects a style attribute on TV.
        try{icon.style.color=s.st==="error"?"#ff8a80":s.on?"#ff5252":""}catch(_){}
      }
      if(!glyph) decorate(btnEl);
      setAttr(btnEl,"aria-label","Озвучка");
      // YouTube's re-render drops unknown attributes from the tile; the D-pad
      // bridge relies on this one, so re-assert it with the state.
      setAttr(btnEl,"hybridnavfocusable","true");
    }
    if(pillEl&&pillEl.isConnected){
      const t=s.on?"Озвучка: вкл":"Озвучка VOT";
      if(pillEl.textContent!==t) pillEl.textContent=t;
      setAttr(pillEl,"data-vot-status",s.st);
      pillEl.style.borderColor=s.on?"#ff5252":"rgba(255,255,255,.35)";
    }
    globalThis.__votTv.status=s.st;
    globalThis.__votTv.native=!!(btnEl&&btnEl.isConnected);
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
    watchVot();
    if(LEGACY_PILL){
      if(!mountPill()) return;
    }else{
      if(!mountNative()) return;
      // YouTube may re-render the tile's internals (caption, glyph) without
      // replacing the node, so re-assert our look; decorate() is a no-op when
      // the DOM already matches.
      if(!alreadyDecorated(btnEl)) decorate(btnEl);
    }
    syncState();
  }

  function ensureTimer(){if(!timer) timer=setInterval(tick,1200)}

  // --- double-press OK fallback -------------------------------------------
  function fireToggle(){
    const now=Date.now();
    if(now-(globalThis.__votTv.lastTriggerAt||0)<1000) return;
    globalThis.__votTv.lastTriggerAt=now;
    if(!LEGACY_PILL&&!btnEl){mountNative()}
    triggerVot();
  }

  const isOkKey=e=>e.code==="Enter"||e.code==="NumpadEnter"||e.keyCode===13||e.key==="Enter";

  // --- D-pad focus bridge -------------------------------------------------
  // The panel's own buttons are `tabindex="-1"`; YouTube's closed-source
  // "hybridnav" engine decides what is reachable from them, and a clone is not
  // in that model. Chrome's spatial navigation cannot reach them either (it
  // only walks focusable tabindex>=0 elements - verified), so the clone would
  // be visible but unreachable. Bridge exactly one hop on each side: LEFT from
  // "Субтитры" enters our button, RIGHT returns to it. Everything else is left
  // to the page.
  const arrowDir=e=>{
    const c=e.code;
    if(c==="ArrowLeft"||e.keyCode===37) return "left";
    if(c==="ArrowRight"||e.keyCode===39) return "right";
    return "";
  };
  // Only bridge while the panel is actually on screen: YouTube hides it with
  // opacity 0 / pointer-events none rather than removing it, and stealing
  // arrows from a hidden panel would break page navigation.
  function panelReady(){
    if(!btnEl||!btnEl.isConnected) return false;
    const r=btnEl.getBoundingClientRect();
    if(!(r.width>0&&r.height>0)) return false;
    let el=btnEl;
    while(el&&el!==document.body){
      let cs=null;
      try{cs=getComputedStyle(el)}catch(_){}
      if(cs){
        if(cs.display==="none"||cs.visibility==="hidden") return false;
        if(cs.opacity!==""&&Number(cs.opacity)===0) return false;
      }
      el=el.parentElement;
    }
    return true;
  }
  function bridgeFocus(e){
    if(!panelReady()) return;
    const dir=arrowDir(e);
    if(!dir) return;
    const t=e.target;
    const onOurs=!!(t&&(t===btnEl||(t.closest&&t.closest("["+BTN_ATTR+"]")===btnEl)));
    const cc=findCcButton();
    if(onOurs&&dir==="right"&&cc){
      if(e.preventDefault)e.preventDefault();
      if(e.stopImmediatePropagation)e.stopImmediatePropagation();
      else if(e.stopPropagation)e.stopPropagation();
      try{cc.focus({preventScroll:true})}catch(_){}
      paintFocus(btnEl,false);
      return;
    }
    if(!onOurs&&dir==="left"&&cc&&(t===cc||(t.closest&&t.closest("yt-button-container")===cc))){
      if(e.preventDefault)e.preventDefault();
      if(e.stopImmediatePropagation)e.stopImmediatePropagation();
      else if(e.stopPropagation)e.stopPropagation();
      try{btnEl.focus({preventScroll:true})}catch(_){}
    }
  }
  window.addEventListener("keydown",bridgeFocus,true);
  // Deliberately target-based only. DOM focus can linger on the clone after
  // the TV focus engine has moved elsewhere (it does not always blur), and
  // swallowing every OK key from then on would break play/pause.
  const isOurs=e=>{
    const t=e.target;
    return !!(t&&t.closest&&(t.closest("["+BTN_ATTR+"]")||t.closest("#"+PILL_ID)));
  };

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
    try{
      new MutationObserver(()=>{
        if(domTimer) return;
        const wait=Math.max(0,500-(Date.now()-lastDomTick));
        domTimer=setTimeout(()=>{domTimer=null;lastDomTick=Date.now();try{tick()}catch(_){}},wait);
      }).observe(document.documentElement,{childList:true,subtree:true});
      // No `attributes:true`: our own state writes would feed the observer.
    }catch(_){}
  }

  function boot(){tick();ensureTimer();observeDom()}
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",boot,{once:true});
  else boot();
  // YouTube TV swaps pages without a reload.
  globalThis.addEventListener("yt-navigate-finish",()=>{
    if(!LEGACY_PILL) btnEl=null;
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
