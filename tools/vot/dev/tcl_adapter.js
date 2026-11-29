const base = process.argv[2];
const expr = `(()=>{const ours=document.querySelector('[data-vot-tv-button]');
const info={adapter:typeof globalThis.__votTv,st:globalThis.__votTv&&globalThis.__votTv.status,native:globalThis.__votTv&&globalThis.__votTv.native,
legacy:globalThis.__votTv&&globalThis.__votTv.legacyPill,hasBtn:!!ours};
if(ours){const chain=[];let el=ours;let i=0;while(el&&el!==document.body&&i<12){const cs=getComputedStyle(el);chain.push({tag:el.tagName,cl:String(el.className).slice(0,28),op:cs.opacity,disp:cs.display,vis:cs.visibility});el=el.parentElement;i++}info.chain=chain}
return JSON.stringify(info)})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
