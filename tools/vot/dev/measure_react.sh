#!/bin/bash
# Measure how fast YouTube TV reacts to a D-pad press on the Xiaomi stick.
# Requires: adb device online, devtools forwarded (tcp:9333), Cobalt app in foreground.
set -uo pipefail
ADB=~/Android/Sdk/platform-tools/adb
ART=/home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27
WS=$(curl -s http://127.0.0.1:9333/json/list | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['webSocketDebuggerUrl'])")
N=${1:-5}

# install probe: record DOM change timestamps after each keydown
node "$ART/cdp_eval.js" "$WS" "(()=>{window.__probe={press:[],dom:[]};document.addEventListener('keydown',e=>{if(e.key.startsWith('Arrow')){window.__probe.last=performance.now();window.__probe.press.push(Math.round(window.__probe.last))}},{capture:true,passive:true});const mo=new MutationObserver(()=>{if(window.__probe.last){window.__probe.dom.push(Math.round(performance.now()-window.__probe.last));window.__probe.last=0}});mo.observe(document.body,{subtree:true,childList:true,attributes:true,characterData:true});return 'probe ready'})()"
sleep 1
for i in $(seq 1 "$N"); do
  KEY=$([ $((i % 2)) -eq 0 ] && echo KEYCODE_DPAD_UP || echo KEYCODE_DPAD_DOWN)
  $ADB shell input keyevent "$KEY"
  sleep 2.5
done
node "$ART/cdp_eval.js" "$WS" "(()=>{const p=window.__probe;const arr=p.dom.filter(x=>x>=0);arr.sort((a,b)=>a-b);return JSON.stringify({presses:p.press.length,domUpdates:arr,total_first_dom:arr.slice(0,10)})})()"
$ADB exec-out screencap -p > "$ART/react-$N.png" && echo "screenshot: $ART/react-$N.png"
