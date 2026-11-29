const base = process.argv[2];
const waitMs = Number(process.argv[3] || 20000);
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  const pending = new Map(); let id = 0;
  const send = (m, p) => { const i = ++id; return new Promise(r => { pending.set(i, r); ws.send(JSON.stringify({ id: i, method: m, params: p })); }); };
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  const ev = [];
  const urls = new Map();
  ws.onmessage = m => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); return; }
    if (d.method === 'Network.requestWillBeSent') { const u = d.params.request.url; if (u.includes('yandex')) urls.set(d.params.requestId, u); }
    if (d.method === 'Network.loadingFailed') {
      const u = urls.get(d.params.requestId) || '';
      if (u.includes('yandex') || /ORB|csp/i.test(String(d.params.blockedReason))) ev.push({type: 'fail', blocked: d.params.blockedReason, err: d.params.errorText, cors: d.params.corsErrorDetails, url: u.slice(-60)});
    }
    if (d.method === 'Network.responseReceived') { const u = d.params.response.url; if (u.includes('yandex')) ev.push({type: 'resp', status: d.params.response.status, mime: d.params.response.mimeType, url: u.slice(-40)}); }
    if (d.method === 'Log.entryAdded' && /yandex/i.test(d.params.entry.text || '')) ev.push({type: 'log', text: String(d.params.entry.text).slice(0, 220)});
  };
  await send('Network.enable', {});
  await send('Log.enable', {});
  const call = `(()=>{try{const vh=globalThis.__votVideoHandler;if(!vh)return 'no-vh';vh.uiManager.handleTranslationBtnClick().catch(()=>{});return 'called'}catch(e){return 'ERR '+e}})()`;
  console.log('call1', (await send('Runtime.evaluate', { expression: call, returnByValue: true })).result.result.value);
  await new Promise(r => setTimeout(r, 3000));
  console.log('call2', (await send('Runtime.evaluate', { expression: call, returnByValue: true })).result.result.value);
  await new Promise(r => setTimeout(r, waitMs));
  console.log(JSON.stringify(ev, null, 1));
  process.exit(0);
})();
