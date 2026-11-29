// usage: node tcl_nav.js <base> <out> <videoId> <pollMs>
// Sets the watch hash, reloads (TV player keeps the old video otherwise), reconnects and polls state.
const fs = require('fs');
const [base, out, vid, pollArg] = process.argv.slice(2);
const pollMs = Number(pollArg || 60000);
const log = (k, t) => fs.appendFileSync(out, k + ' ' + String(t).replace(/\n/g, ' | ').slice(0, 900) + '\n');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const STATE = `(()=>{const v=document.querySelector('video');
const hosts=[...document.querySelectorAll('vot-shadow-host')];
const btn=document.querySelector('[data-vot-tv-button]');
const R=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)};
const ccs=[...document.querySelectorAll('yt-button-container')];
const focused=document.activeElement;
return JSON.stringify({v:v?{rs:v.readyState,ct:+v.currentTime.toFixed(1),dur:v.duration,muted:v.muted,paused:v.paused}:null,
sh:hosts.length,auds:hosts.flatMap(h=>h.shadowRoot?[...h.shadowRoot.querySelectorAll('audio')]:[]).map(a=>({src:String(a.src).slice(-30),ct:+a.currentTime.toFixed(1),paused:a.paused,rs:a.readyState,err:a.error?a.error.code:null})),
seg:hosts.map(h=>h.shadowRoot&&h.shadowRoot.querySelector('.vot-segmented-button')).filter(Boolean).map(s=>s.getAttribute('data-status')),
btn:btn?{label:btn.getAttribute('aria-label'),pressed:btn.getAttribute('aria-pressed'),rect:R(btn),hbn:btn.hasAttribute('hybridnavfocusable'),cl:String(btn.className).slice(0,60)}:null,
ccs:ccs.map(c=>({l:(c.getAttribute('aria-label')||'').slice(0,24),r:R(c)})),
act:focused?((focused.getAttribute&&(focused.getAttribute('aria-label')||focused.tagName))||'').slice(0,30):null})})()`;
let id = 0;
const pending = new Map();
async function conn(url) {
  const ws = new WebSocket(url);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); return; }
    if (d.method === 'Log.entryAdded') log('LOG.' + d.params.entry.level, d.params.entry.text || '');
    if (d.method === 'Runtime.exceptionThrown') log('EXC', d.params.exceptionDetails?.exception?.description || '');
  };
  const send = (method, params = {}) => { const i = ++id; return new Promise(r => { pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); }); };
  const ev = async e => {
    const r = await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true });
    const res = (r && r.result) || {};
    if (res.exceptionDetails) return 'EXC ' + (res.exceptionDetails.exception?.description || res.exceptionDetails.text);
    return res.result ? res.result.value : null;
  };
  return { ws, send, ev };
}
const target = async () => { const list = await (await fetch(base + '/json/list')).json(); return list.filter(x => x.url.includes('youtube.com'))[0]; };
(async () => {
  let t = await target(); if (!t) { log('FATAL', 'no target'); process.exit(1); }
  log('TARGET', t.id + ' ' + t.url.slice(-40));
  let c = await conn(t.webSocketDebuggerUrl);
  await c.send('Runtime.enable'); await c.send('Log.enable');
  log('SETHASH', await c.ev(`location.hash='#/watch?v=${vid}'; location.hash`));
  await sleep(1500);
  log('RELOAD', await c.ev('location.reload(); "reload"'));
  try { c.ws.close(); } catch (_) {}
  await sleep(25000);
  t = await target(); if (!t) { log('FATAL', 'no target'); process.exit(1); }
  c = await conn(t.webSocketDebuggerUrl);
  await c.send('Runtime.enable'); await c.send('Log.enable');
  log('NEWTARGET', t.id + ' ' + t.url.slice(-40));
  const t0 = Date.now();
  while (Date.now() - t0 < pollMs) { await sleep(3000); log('STATE', await c.ev(STATE)); }
  log('END', new Date().toISOString()); process.exit(0);
})().catch(e => { log('FATAL', e && (e.stack || e.message) || e); process.exit(1); });
