#!/bin/bash
# UI-navigation lag benchmark for YouTube TV (Cobalt) on the Xiaomi stick.
# Usage: ./ui_bench.sh <label> <N keys>
# Measures: wall time of adb key events, post-key DOM reaction, fps, long tasks.
set -uo pipefail
ADB=~/Android/Sdk/platform-tools/adb
ART=/home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27
LABEL=${1:-run}
N=${2:-10}
OUT="$ART/lag-$LABEL.json"
WS=$(curl -s http://127.0.0.1:9333/json/list | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['webSocketDebuggerUrl'])")

node "$ART/cdp_eval.js" "$WS" "(()=>{window.__b={react:[],lag:[],last:0,raf:0,t0:performance.now(),lt:[]};document.addEventListener('keydown',()=>{window.__b.last=performance.now()},{capture:true,passive:true});const mo=new MutationObserver(()=>{if(window.__b.last){window.__b.react.push(performance.now()-window.__b.last);window.__b.last=0}});mo.observe(document.body,{subtree:true,childList:true,attributes:true,characterData:true});const f=()=>{window.__b.raf++;requestAnimationFrame(f)};requestAnimationFrame(f);try{new PerformanceObserver(l=>{for(const e of l.getEntries())window.__b.lt.push(Math.round(e.duration))}).observe({entryTypes:['longtask']})}catch(e){};return 'bench probe ready'})()" >/dev/null
sleep 1

SEQ=$([ "$LABEL" = "playback" ] && echo KEYCODE_DPAD_UP || echo KEYCODE_DPAD_DOWN)
for i in $(seq 1 "$N"); do
  S=$(date +%s%N)
  $ADB shell input keyevent "$SEQ"
  E=$(date +%s%N)
  echo "adb_ms $(( (E-S)/1000000 ))" >> "$OUT.tmp"
  sleep 1.2
done

node "$ART/cdp_eval.js" "$WS" "(()=>{const b=window.__b;const r=b.react.slice().sort((x,y)=>x-y);const p=v=>Math.round(r[Math.min(r.length-1,Math.floor(r.length*v))]);return JSON.stringify({label:'$LABEL',fps:Math.round(b.raf/((performance.now()-b.t0)/1000)*10)/10,react_ms:{p50:p(0.5),p90:p(0.9),max:Math.round(Math.max(0,...r))},longtasks:b.lt.length,longtask_ms:b.lt.reduce((a,c)=>a+c,0)})})()" >> "$OUT"
ADB_MS=$(awk '{print $2}' "$OUT.tmp" | sort -n | awk '{a[NR]=$1} END {print "adb_p50="a[int(NR/2)]" adb_max="a[NR]}')
echo "$ADB_MS" >> "$OUT"
rm -f "$OUT.tmp"
cat "$OUT"
