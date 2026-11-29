const base = process.argv[2];
const mode = process.argv[3] || 'read';
const install = `(()=>{
window.__audios=window.__audios||[];
window.__alog=window.__alog||[];
const OrigAudio=window.Audio;
const Wrapped=new Proxy(OrigAudio,{construct(t,args){const a=new t(...args);window.__audios.push(a);
 window.__alog.push('new '+String(args[0]||'').slice(0,60));
 try{a.addEventListener('error',()=>window.__alog.push('err '+(a.error&&a.error.code)))}catch(_){}
 try{a.addEventListener('playing',()=>window.__alog.push('playing'))}catch(_){}
 return a}});
try{window.Audio=Wrapped}catch(e){window.__alog.push('Audio-patch-fail '+e)}
const oc=document.createElement.bind(document);
document.createElement=function(n,...rest){const el=oc(n,...rest);if(String(n).toLowerCase()==='audio'){window.__audios.push(el);window.__alog.push('createElement audio')}return el};
return 'installed '+window.__audios.length})()`;
const read = `(()=>{const list=(window.__audios||[]).map((a,i)=>({i,ct:+a.currentTime.toFixed(1),paused:a.paused,rs:a.readyState,vol:a.volume,muted:a.muted,err:a.error?a.error.code:null,src:String(a.currentSrc||a.src).slice(-34)}));
const v=document.querySelector('video');
return JSON.stringify({audios:list,log:(window.__alog||[]).slice(-8),video:{ct:v?+v.currentTime.toFixed(1):null,vol:v?v.volume:null,muted:v?v.muted:null,paused:v?v.paused:null}})})()`;
const expr = mode === 'install' ? install : read;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
