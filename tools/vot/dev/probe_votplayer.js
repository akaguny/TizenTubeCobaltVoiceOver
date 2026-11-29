const base = 'http://127.0.0.1:9345';
const expr = `(()=>{
 const vh=globalThis.__votVideoHandler; if(!vh) return JSON.stringify({err:'no-vh'});
 let out={};
 try{const ui=vh.uiManager; const h=ui.videoHandler||vh; out.hasVideoHandler=!!h;
  const ap=h.audioPlayer||(h.chimera&&null);
  if(ap){const p=ap.player; out.player=p?{ct:+p.currentTime.toFixed(2),paused:p.paused,rs:p.readyState,err:p.error?p.error.code:null,vol:p.volume,muted:p.muted,src:String(p.currentSrc||p.src).slice(-60),dur:p.duration}:null;
   out.apKeys=Object.keys(ap).slice(0,25); out.src=String(ap.src||'').slice(-60); out.status=ap.status; out.isPlaying=ap.isPlaying;}
  else out.ap='none';
  out.aiKeys=Object.keys(ui).slice(0,30);
  const data=ui.data||{}; out.data={status:data.status,translationStatus:data.translationStatus,fromLang:data.fromLang,toLang:data.toLang,defaultVolume:data.defaultVolume};
 }catch(e){out.err=String(e)+' '+(e&&e.stack||'').slice(0,200)}
 return JSON.stringify(out)})()`;
(async () => {
  const t = (await (await fetch(base + '/json/list')).json()).filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
