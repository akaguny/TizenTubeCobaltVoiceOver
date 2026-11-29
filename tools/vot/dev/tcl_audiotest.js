const base = process.argv[2];
const url = process.argv[3];
const expr = `(async()=>{const url=${JSON.stringify(url)};
const out={url:url.slice(0,80)};
try{const r=await fetch(url,{method:'GET',headers:{Range:'bytes=0-1023'}});out.fetch='status '+r.status+' type '+r.type}catch(e){out.fetch='ERR '+(e&&e.name)+': '+(e&&e.message)}
const a=document.createElement('audio');
const done=new Promise(res=>{let n=0;const fin=()=>{if(n++)return;res()};a.addEventListener('error',fin);a.addEventListener('loadedmetadata',fin);setTimeout(fin,6000)});
a.src=url;a.preload='auto';
try{a.play()}catch(e){out.playThrow=String(e&&e.name)}
await done;
out.audio={err:a.error?a.error.code+':'+(a.error&&a.error.message):null,networkState:a.networkState,readyState:a.readyState,dur:a.duration,currentSrc:String(a.currentSrc).slice(0,60)};
return JSON.stringify(out)})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result ? d.result.result.value : JSON.stringify(d)); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true, awaitPromise: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 25000);
})();
