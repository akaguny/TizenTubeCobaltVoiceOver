const base = process.argv[2];
const expr = `(async()=>{
const arr=(window.__audios||[]).map(a=>String(a.currentSrc||a.src||'')).filter(s=>s.length>200);
const url=arr[arr.length-1];
if(!url) return JSON.stringify({err:'no-url',seen:(window.__audios||[]).map(a=>String(a.src).slice(0,40))});
const out={urlLen:url.length,tail:url.slice(-40)};
try{const r=await fetch(url,{mode:'cors'});const b=await r.blob();
 out.fetch={status:r.status,type:r.type,ct:r.headers.get('content-type'),size:b.size};
 const head=new Uint8Array(await b.slice(0,80).arrayBuffer());
 out.head=Array.from(head.slice(0,20)).map(c=>c.toString(16).padStart(2,'0')).join(' ');
}catch(e){out.fetch='ERR '+(e&&e.name)+': '+(e&&e.message)}
const a=document.createElement('audio');a.crossOrigin='anonymous';a.preload='auto';a.src=url;
const res=await new Promise(r=>{let done=false;const f=()=>{if(!done){done=true;r('evt')}};
 a.addEventListener('loadedmetadata',f);a.addEventListener('error',f);setTimeout(()=>{if(!done){done=true;r('timeout')}},8000);try{a.load()}catch(e){}});
out.audio={elapsed:res,err:a.error?a.error.code+':'+(a.error&&a.error.message):null,networkState:a.networkState,readyState:a.readyState,dur:a.duration};
return JSON.stringify(out)})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result ? d.result.result.value : JSON.stringify(d)); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true, awaitPromise: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 40000);
})();
