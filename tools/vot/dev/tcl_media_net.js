const base = process.argv[2];
const url = process.argv[3];
const waitMs = Number(process.argv[4] || 12000);
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  const pending = new Map(); let id = 0;
  const send = (m, p) => { const i = ++id; return new Promise(r => { pending.set(i, r); ws.send(JSON.stringify({ id: i, method: m, params: p })); }); };
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  const events = [];
  ws.onmessage = m => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); return; }
    if (d.method === 'Network.requestWillBeSent' && String(d.params.request.url).includes('yandex')) events.push(['req', d.params.request.url.slice(0, 90)]);
    if (d.method === 'Network.responseReceived' && String(d.params.response.url).includes('yandex')) events.push(['resp', d.params.response.status + ' ' + d.params.response.url.slice(0, 70)]);
    if (d.method === 'Network.loadingFailed' && String(d.params.errorText || '')) events.push(['fail', 'blocked=' + d.params.blockedReason + ' err=' + d.params.errorText + ' cors=' + JSON.stringify(d.params.corsErrorDetails || '')]);
    if (d.method === 'Log.entryAdded' && /yandex|media-src|Refused/i.test(d.params.entry.text || '')) events.push(['log', String(d.params.entry.text).slice(0, 200)]);
  };
  await send('Network.enable', {});
  await send('Log.enable', {});
  const expr = `(()=>{const a=document.createElement('audio');a.src=${JSON.stringify(url)};a.preload='auto';try{a.play()}catch(e){};document.body.appendChild(a);return 'started'})()`;
  await send('Runtime.evaluate', { expression: expr, returnByValue: true });
  await new Promise(r => setTimeout(r, waitMs));
  console.log(JSON.stringify(events, null, 1));
  process.exit(0);
})();
