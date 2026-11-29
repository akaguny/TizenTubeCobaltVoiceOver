const base = process.argv[2];
const expr = `(async()=>{
const arr=(window.__audios||[]).map(a=>String(a.currentSrc||a.src||'')).filter(s=>s.length>200);
const url=arr[arr.length-1];
const out={urlLen:url?url.length:0};
if(!url) return JSON.stringify({err:'no-url'});
try{
 const t0=performance.now();
 const r=await fetch(url);const buf=await r.arrayBuffer();
 out.bytes=buf.byteLength; out.fetchMs=Math.round(performance.now()-t0);
 const AC=window.AudioContext||window.webkitAudioContext;
 const ctx=new AC();
 const t1=performance.now();
 try{
   const ab=await ctx.decodeAudioData(buf.slice(0));
   out.decode='ok dur='+ab.duration.toFixed(2)+' ch='+ab.numberOfChannels+' sr='+ab.sampleRate+' ms='+Math.round(performance.now()-t1);
 }catch(e){out.decode='ERR '+(e&&e.name)+': '+(e&&e.message)}
 try{await ctx.close()}catch(_){}
}catch(e){out.fetchErr=String(e)}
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
