const base = 'http://127.0.0.1:9345';
const expr = `(()=>{const R=e=>{const r=e.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]};
const all=[...document.querySelectorAll('[aria-label]')].filter(e=>/Озвучка/.test(e.getAttribute('aria-label')||''));
const out=all.map(e=>({tag:e.tagName,attrs:[...e.attributes].map(a=>a.name+'='+String(a.value).slice(0,40)),rect:R(e),parent:e.parentElement?e.parentElement.tagName+'.'+String(e.parentElement.className).slice(0,40):null,html:e.outerHTML.slice(0,400)}));
return JSON.stringify({count:all.length,els:out,vh:typeof globalThis.__votVideoHandler,pill:!!document.querySelector('#vot-tv-toggle'),hosts:document.querySelectorAll('vot-shadow-host').length,shim:typeof GM_info,status:[...document.querySelectorAll('vot-shadow-host')].map(h=>h.shadowRoot&&h.shadowRoot.querySelector('.vot-segmented-button')?h.shadowRoot.querySelector('.vot-segmented-button').getAttribute('data-status'):null)})})()`;
(async () => {
  const t = (await (await fetch(base + '/json/list')).json()).filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
