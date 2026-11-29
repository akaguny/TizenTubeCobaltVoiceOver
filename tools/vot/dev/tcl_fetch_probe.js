const base = process.argv[2];
const mode = process.argv[3] || 'read';
const install = `(()=>{window.__flog=window.__flog||[];
const of=window.fetch;window.fetch=function(...a){const u=String(a[0]&&a[0].url||a[0]);const p=of.apply(this,a);
 if(/yandex/.test(u)){window.__flog.push('fetch '+u);
  p.then(r=>{window.__flog.push('resp '+r.status+' '+r.type+' ct='+r.headers.get('content-type')+' '+u.slice(-24))}).catch(e=>window.__flog.push('rej '+(e&&e.message)));}
 return p};return 'ok'})()`;
const read = `(()=>JSON.stringify({flog:(window.__flog||[]).slice(-6),audios:(window.__audios||[]).map(a=>({ct:+a.currentTime.toFixed(1),paused:a.paused,rs:a.readyState,err:a.error?a.error.code:null,src:String(a.currentSrc||a.src).slice(0,50)}))}))()`;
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
