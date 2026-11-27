#!/usr/bin/env python3
"""Build the TizenTube VOT userscript bundle for Cobalt/Android TV.

Source-of-truth for vot_android_tv.user.js: takes the upstream VOT bundle,
wraps it with a Greasemonkey compatibility shim and a TV adapter, and writes
the result into cobalt/shell/embedded_resources/cobalt_java_script_polyfill/.

The TV adapter adds what upstream VOT lacks on a TV:
  * a focusable "Озвучка" button inside the player (D-pad reachable),
  * a hotkey fallback (double-press OK on the remote),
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
    if(store.get("tvDefaultsSeeded",false)!==__VQ__){
      store.set("translationHotkey","V");
      store.set("buttonPos","right");
      store.set("autoHideButtonDelay",2000);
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
    if(o.data!==undefined&&o.data!==null){
      if(typeof o.data==="string"){
        req.body=o.data;
      }else{
        const bytes=toBytes(o.data);
        if(bytes) req.bodyBase64=bytesToBase64(bytes);
        else req.body=String(o.data);
      }
    }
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
    try{net.postMessage(JSON.stringify(req))}catch(e){finish("error",{status:0,error:String(e)})}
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

# --- TV adapter: focusable button + remote hotkey -------------------------
ADAPTER = r'''
/* VOT TV adapter: player button reachable with the remote (no mouse). */
(function(){
  const HOTKEY="KeyV";          // must match translationHotkey seeded above ("V")
  const HOTKEY_KEY="v";
  const BTN_ID="vot-tv-toggle";
  let started=false,btnEl=null,statusTimer=null,lastEnter=0;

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

  // VOT's translate button reacts to pointerup, not click (and click() does
  // nothing). Dispatching a real PointerEvent drives its own handler.
  function dispatchPointer(el,type){
    const opts={bubbles:true,cancelable:true,composed:true,button:0,
      buttons:type==="pointerdown"?1:0,pointerId:1,pointerType:"mouse",isPrimary:true};
    try{el.dispatchEvent(new PointerEvent(type,opts))}
    catch(_){el.dispatchEvent(new MouseEvent(type,opts))}
  }

  function triggerVot(){
    const btn=findTranslateButton();
    if(btn){
      try{btn.focus({preventScroll:true})}catch(_){}
      dispatchPointer(btn,"pointerdown");
      dispatchPointer(btn,"pointerup");
      setTimeout(syncState,300);
      return "ui";
    }
    pressHotkey();
    return "hotkey";
  }

  function syncState(){
    if(!btnEl) return;
    const st=votStatus();
    const on=st==="loading"||st==="success";
    btnEl.textContent=on?"Озвучка: вкл":"Озвучка VOT";
    btnEl.setAttribute("data-vot-status",st);
    btnEl.style.borderColor=on?"#ff5252":"rgba(255,255,255,.35)";
  }

  function mount(){
    const player=document.querySelector(".html5-video-player")||document.querySelector("video")?.parentElement;
    if(!player) return false;
    if(document.getElementById(BTN_ID)){btnEl=document.getElementById(BTN_ID);return true}
    const btn=document.createElement("div");
    btn.id=BTN_ID;
    btn.textContent="Озвучка VOT";
    btn.setAttribute("role","button");
    btn.setAttribute("tabindex","0");
    btn.setAttribute("aria-label","Включить или выключить озвучку VOT");
    // Individual CSSOM writes: a style attribute would be refused by the page CSP.
    const S=btn.style;
    S.position="fixed";S.right="48px";S.bottom="96px";S.zIndex="2147483000";
    S.padding="10px 18px";S.borderRadius="24px";S.fontFamily="sans-serif";
    S.fontSize="20px";S.fontWeight="600";S.lineHeight="1.2";
    S.backgroundColor="rgba(0,0,0,.65)";S.color="#fff";
    S.border="2px solid rgba(255,255,255,.35)";
    S.pointerEvents="auto";S.userSelect="none";
    S.transition="background .15s,border-color .15s";
    const onFocus=()=>{btn.style.background="rgba(200,40,40,.85)"};
    const onBlur=()=>{btn.style.background="rgba(0,0,0,.65)"};
    btn.addEventListener("focus",onFocus);
    btn.addEventListener("blur",onBlur);
    btn.addEventListener("click",triggerVot);
    btn.addEventListener("keydown",e=>{
      if(e.code==="Enter"||e.code==="Space"||e.code==="NumpadEnter"){
        e.preventDefault();e.stopPropagation();triggerVot();
      }
    });
    (player.parentElement||player).appendChild(btn);
    btnEl=btn;
    syncVisibility(btn);
    if(!statusTimer) statusTimer=setInterval(syncState,1000);
    syncState();
    // Cheap: only react to media events, no polling for visibility.
    for(const ev of ["play","pause","loadedmetadata","emptied","durationchange"]){
      document.addEventListener(ev,e=>{
        if(e.target&&e.target.tagName==="VIDEO") syncVisibility(btn);
      },true);
    }
    return true;
  }

  function syncVisibility(btn){
    const v=document.querySelector("video");
    const hasVideo=!!v&&isFinite(v.duration)&&v.duration>0;
    btn.style.display=hasVideo?"block":"none";
  }

  // Double-press OK anywhere on the page is a fallback for remotes that cannot
  // move focus onto injected elements. YouTube toggles play/pause twice, which
  // nets out to no change; the events are never cancelled here.
  window.addEventListener("keydown",e=>{
    if(e.repeat) return;
    const isOk=e.code==="Enter"||e.code==="NumpadEnter"||e.keyCode===13;
    if(!isOk) return;
    const now=Date.now();
    if(now-lastEnter<600){lastEnter=0;triggerVot();}
    else lastEnter=now;
  },true);

  function boot(){
    if(started) return;
    if(mount()){started=true;return}
    const mo=new MutationObserver(()=>{if(mount()){mo.disconnect();started=true}});
    mo.observe(document.documentElement,{childList:true,subtree:true});
    setTimeout(()=>mo.disconnect(),60000);
  }
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",boot,{once:true});
  else boot();
  // YouTube TV swaps pages without a reload.
  globalThis.addEventListener("yt-navigate-finish",()=>{started=false;boot()});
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
