const base = process.argv[2];
const pollMs = Number(process.argv[3] || 30000);
(async () => {
  const list = await (await fetch(base + "/json/list")).json();
  const t = list.filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  const pending = new Map(); let id = 0;
  const send = (m, p) => { const i = ++id; return new Promise(r => { pending.set(i, r); ws.send(JSON.stringify({ id: i, method: m, params: p })); }); };
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  const logs = [];
  ws.onmessage = m => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); return; }
    if (d.method === 'Log.entryAdded' && /yandex|media-src|connect-src|AudioPlayer|Refused/i.test(d.params.entry.text || '')) logs.push(String(d.params.entry.text).slice(0, 160));
  };
  await send('Log.enable', {});
  const ev = async e => { const r = await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true }); return r.result && r.result.result ? r.result.result.value : null; };
  console.log('trigger', await ev(`(()=>{try{const vh=globalThis.__votVideoHandler;if(!vh)return 'no-vh';vh.uiManager.handleTranslationBtnClick().catch(()=>{});return 'called'}catch(e){return 'ERR '+e}})()`));
  const STATE = `(()=>{const v=document.querySelector('video');const hosts=[...document.querySelectorAll('vot-shadow-host')];
const auds=hosts.flatMap(h=>h.shadowRoot?[...h.shadowRoot.querySelectorAll('audio')]:[]).map(a=>({t:+a.currentTime.toFixed(1),paused:a.paused,rs:a.readyState,err:a.error?a.error.code:null,src:String(a.currentSrc||a.src).slice(-30)}));
const seg=hosts.map(h=>h.shadowRoot&&h.shadowRoot.querySelector('.vot-segmented-button')).filter(Boolean).map(s=>s.getAttribute('data-status'));
const b=document.querySelector('[data-vot-tv-button]');
return JSON.stringify({vt:v?+v.currentTime.toFixed(1):null,vmute:v?v.muted:null,auds,seg,btn:b?{p:b.getAttribute('aria-pressed'),st:b.getAttribute('data-vot-status')}:null})})()`;
  const t0 = Date.now();
  while (Date.now() - t0 < pollMs) { await new Promise(r => setTimeout(r, 3000)); console.log(await ev(STATE)); }
  if (logs.length) console.log('LOGS ' + JSON.stringify(logs.slice(-6), null, 1));
  process.exit(0);
})();
