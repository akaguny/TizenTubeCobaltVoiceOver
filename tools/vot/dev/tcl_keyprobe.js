const base = process.argv[2];
const mode = process.argv[3] || 'read';
const expr = mode === 'install'
  ? `(()=>{window.__kprobe=[];window.addEventListener('keydown',e=>{try{window.__kprobe.push({t:e.target.tagName,l:(e.target.getAttribute&&e.target.getAttribute('aria-label'))||'',code:e.code,kc:e.keyCode,def:e.defaultPrevented})}catch(_){window.__kprobe.push({err:1})}},true);return 'installed'})()`
  : `(()=>{const c=[...document.querySelectorAll('yt-button-container')].find(k=>/субтитр|subtitl/i.test(k.getAttribute('aria-label')||''));
const a=document.activeElement;
return JSON.stringify({active:(a.getAttribute&&a.getAttribute('aria-label'))||a.tagName,keys:window.__kprobe||[],ccFocused:!!(c&&document.activeElement===c)})})()`;
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
