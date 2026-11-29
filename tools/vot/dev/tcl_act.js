const base = process.argv[2];
const expr = `(()=>{let e=document.activeElement;const R=x=>{const r=x.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]};
const own=(e.getAttribute&&e.getAttribute('aria-label'))||'';
const c=e.closest&&e.closest('[aria-label]');
return JSON.stringify({tag:e.tagName,own:own,nearest:c?(c.getAttribute('aria-label')||'').slice(0,24):null,nrect:c?R(c):R(e),cls:String(e.className).slice(0,40)})})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
