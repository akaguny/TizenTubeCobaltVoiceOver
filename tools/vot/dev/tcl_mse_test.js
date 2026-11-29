const base = process.argv[2];
const expr = `(async()=>{
const arr=(window.__audios||[]).map(a=>String(a.currentSrc||a.src||'')).filter(s=>s.length>200);
const url=arr[arr.length-1]; if(!url) return JSON.stringify({err:'no-url'});
const out={};
const buf=await (await fetch(url)).arrayBuffer(); out.bytes=buf.byteLength;
const a=document.createElement('audio'); a.muted=true; document.body.appendChild(a);
const Ctor=window.ManagedMediaSource||window.MediaSource;
const types=['audio/mpeg','audio/mpeg; codecs="mp3"','audio/mp4; codecs="mp4a.69"'];
const ms=new Ctor();
const opened=new Promise(r=>ms.addEventListener('sourceopen',r,{once:true}));
out.supported=types.map(t=>t+'='+Ctor.isTypeSupported(t));
const done=new Promise(res=>{let n=0;const f=()=>{if(n++)return;res()};
 a.addEventListener('loadedmetadata',f);a.addEventListener('error',f);setTimeout(f,8000)});
a.src=URL.createObjectURL(ms);
await Promise.race([opened,new Promise(r=>setTimeout(r,3000))]);
out.readyState=ms.readyState;
let idx=-1;
for(const t of types){ if(!Ctor.isTypeSupported(t)) continue;
  try{ const sb=ms.addSourceBuffer(t); idx=types.indexOf(t); 
    await new Promise((res,rej)=>{sb.addEventListener('updateend',res,{once:true});sb.addEventListener('error',rej,{once:true});try{sb.appendBuffer(buf)}catch(e){rej(e)}});
    out.appended=t; break;
  }catch(e){ out['append_'+t]='ERR '+(e&&e.name)+': '+(e&&e.message) }
}
if(!out.appended){ out.result='no-sourcebuffer'; return JSON.stringify(out) }
try{await a.play()}catch(e){out.playErr=String(e&&e.name)}
await done;
out.media={err:a.error?a.error.code+':'+(a.error&&a.error.message):null,rs:a.readyState,dur:a.duration,ct:a.currentTime};
return JSON.stringify(out)})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result ? d.result.result.value : JSON.stringify(d)); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true, awaitPromise: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 60000);
})();
