// Run a list of JS expressions over CDP and print JSON results.
// usage: node cdp_multi.js <ws-url>
const url = process.argv[2];
const T = "AbortSignal.timeout(8000)";
const probe = (u, extra = "") =>
  `(async()=>{try{const r=await fetch('${u}',{signal:${T}${extra}});return 'OK type='+r.type+' status='+r.status}catch(e){return 'BLOCKED/ERR: '+e.name+': '+e.message}})()`;
const EXPRS = [
  ["href", "location.href"],
  ["gm_xhr", "typeof GM_xmlhttpRequest"],
  ["vot_boot", "JSON.stringify(globalThis.__VOT_MAIN_BOOT_STATE__||null)"],
  ["vot_nodes", "document.querySelectorAll('[class*=vot]').length"],
  ["btn_toggle", "!!document.getElementById('vot-tv-toggle')"],
  ["video_dur", "(()=>{const v=document.querySelector('video');return v?(isFinite(v.duration)?v.duration:'nonfinite'):'no video'})()"],
  ["video_state", "(()=>{const v=document.querySelector('video');return v?JSON.stringify({paused:v.paused,t:Math.round(v.currentTime),rs:v.readyState}):'none'})()"],
  ["f_yandex", probe("https://api.browser.yandex.ru/", ",mode:'no-cors'")],
  ["f_github_raw", `(async()=>{try{const r=await fetch('https://raw.githubusercontent.com/ilyhalight/voice-over-translation/master/package.json',{signal:${T}});const t=await r.text();return 'OK status='+r.status+' len='+t.length}catch(e){return 'BLOCKED/ERR: '+e.name+': '+e.message}})()`],
  ["f_cfdns", `(async()=>{try{const r=await fetch('https://cloudflare-dns.com/cdn-cgi/trace',{signal:${T}});const t=await r.text();return 'OK status='+r.status+' ip='+((t.match(/^ip=(.*)$/m)||[])[1]||'?')+' loc='+((t.match(/^loc=(.*)$/m)||[])[1]||'?')}catch(e){return 'BLOCKED/ERR: '+e.name+': '+e.message}})()`],
  ["f_nirel", probe("https://ingest.nirel.cc/api/1/envelope/")],
  ["f_toil", probe("https://vot-worker.toil.cc/", ",mode:'no-cors'")],
  ["f_vtrans", probe("https://vot-worker.vtrans.eu.cc/", ",mode:'no-cors'")],
];
const ws = new WebSocket(url);
let id = 0;
const pending = new Map();
function send(method, params) {
  const i = ++id;
  return new Promise((r) => { pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
}
ws.onopen = async () => {
  for (const [name, expr] of EXPRS) {
    const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    const res = r.result || {};
    let v = res.result ? res.result.value : null;
    if (res.exceptionDetails) v = 'EXC: ' + (res.exceptionDetails.exception?.description || res.exceptionDetails.text);
    console.log(name + ' = ' + JSON.stringify(v));
  }
  ws.close();
  process.exit(0);
};
ws.onerror = (e) => { console.error('WS_ERROR', e.message || e); process.exit(1); };
setTimeout(() => { console.error('TIMEOUT'); process.exit(2); }, 120000);
