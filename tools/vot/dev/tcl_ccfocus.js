const base = process.argv[2];
const expr = `(()=>{const cc=[...document.querySelectorAll('yt-button-container')].find(k=>/субтитр|subtitl/i.test(k.getAttribute('aria-label')||''));
if(!cc) return JSON.stringify({err:'no-cc'});
try{cc.focus({preventScroll:true})}catch(e){return JSON.stringify({err:String(e)})}
const a=document.activeElement;
const ours=document.querySelector('[data-vot-tv-button]');
return JSON.stringify({focused:(a.getAttribute&&a.getAttribute('aria-label'))||a.tagName,
 ccRect:(r=>[Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)])(cc.getBoundingClientRect()),
 btnRect:ours?(r=>[Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)])(ours.getBoundingClientRect()):null,
 btnHbn:ours?ours.getAttribute('hybridnavfocusable'):null})})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
