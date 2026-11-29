const base = process.argv[2];
const expr = `(()=>{const R=e=>{const r=e.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]};
const rows=[...document.querySelectorAll('yt-icon-button,yt-button-renderer,.yt-icon-button')].map(row=>{
 const kids=[...row.querySelectorAll('yt-button-container')].map(k=>({l:(k.getAttribute('aria-label')||'').slice(0,18),r:R(k),attrs:[k.getAttribute('hybridnavfocusable')?'hbn':'',k.getAttribute('aria-hidden')?'ah':'',k.getAttribute('tabindex')||''].join(',')}));
 return {rowTag:row.tagName,cl:String(row.className).slice(0,40),r:R(row),kids:kids};
}).filter(x=>x.kids.length||x.r[2]>0);
const cc=[...document.querySelectorAll('yt-button-container')].filter(k=>/субтитр|subtitl/i.test(k.getAttribute('aria-label')||''));
return JSON.stringify({ccCount:cc.length,cc:cc.map(k=>({l:k.getAttribute('aria-label'),r:R(k),parentTag:k.parentElement&&k.parentElement.tagName,parentCl:k.parentElement&&String(k.parentElement.className).slice(0,40),sibs:k.parentElement?[...k.parentElement.children].map(e=>e.getAttribute('aria-label')||e.tagName):[]})),rows})})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
