#!/bin/bash
# UI-navigation lag benchmark on an arbitrary CDP port (native vs VOT build).
set -uo pipefail
ADB=~/Android/Sdk/platform-tools/adb
ART=/home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27
PORT=${1:?cdp port}; LABEL=${2:?label}; N=${3:-10}
WS=$(curl -s http://127.0.0.1:$PORT/json/list | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['webSocketDebuggerUrl'])")
node "$ART/cdp_eval.js" "$WS" "(()=>{window.__b={react:[],last:0,raf:0,t0:performance.now(),lt:[]};document.addEventListener('keydown',()=>{window.__b.last=performance.now()},{capture:true,passive:true});const mo=new MutationObserver(()=>{if(window.__b.last){window.__b.react.push(performance.now()-window.__b.last);window.__b.last=0}});mo.observe(document.body,{subtree:true,childList:true,attributes:true,characterData:true});const f=()=>{window.__b.raf++;requestAnimationFrame(f)};requestAnimationFrame(f);try{new PerformanceObserver(l=>{for(const e of l.getEntries())window.__b.lt.push(Math.round(e.duration))}).observe({entryTypes:['longtask']})}catch(e){};return 'ok'})()" >/dev/null
sleep 1
for i in $(seq 1 $N); do $ADB shell input keyevent KEYCODE_DPAD_DOWN; sleep 1.3; done
node "$ART/cdp_eval.js" "$WS" "(()=>{const b=window.__b;const r=b.react.slice().sort((x,y)=>x-y);const p=v=>Math.round(r[Math.min(r.length-1,Math.floor(r.length*v))]);return JSON.stringify({label:'$LABEL',path:location.pathname,fps:Math.round(b.raf/((performance.now()-b.t0)/1000)*10)/10,react:{p50:p(0.5),p90:p(0.9),max:Math.round(Math.max(0,...r))},longtasks:b.lt.length,longtask_ms:b.lt.reduce((a,c)=>a+c,0),top5:b.lt.sort((a,c)=>c-a).slice(0,5)})})()" | sed 's/.*"value":"//;s/","type".*//' | python3 -c "import sys,json;print(json.dumps(json.loads(sys.stdin.read().replace('\\\\\"','\"')) if False else json.loads(sys.stdin.read() or '{}'),ensure_ascii=False))" 2>/dev/null || true
