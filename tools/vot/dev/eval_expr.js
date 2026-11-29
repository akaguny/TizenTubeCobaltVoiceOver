// Evaluate the contents of a JS file (or stdin) in the Cobalt page over CDP.
// usage: node eval_expr.js <ws-url> <file.js>
// Node >= 22 (global WebSocket, no deps).
const fs = require('fs');
const url = process.argv[2];
const file = process.argv[3];
const expr = file ? fs.readFileSync(file, 'utf8') : fs.readFileSync(0, 'utf8');
const ws = new WebSocket(url);
const pending = new Map();
let id = 0;
function send(method, params) {
  const myId = ++id;
  return new Promise((resolve) => { pending.set(myId, resolve); ws.send(JSON.stringify({ id: myId, method, params })); });
}
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
};
ws.onerror = (e) => { console.error('WS_ERROR', e && (e.message || e)); process.exit(1); };
ws.onopen = async () => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true, timeout: 60000 });
  if (r.result && r.result.exceptionDetails) {
    console.log(JSON.stringify({ error: r.result.exceptionDetails.text, desc: r.result.result && r.result.result.description }, null, 1));
    process.exitCode = 2;
  } else {
    const v = r.result && r.result.result;
    const out = v && 'value' in v ? v.value : (v && v.description) || null;
    console.log(typeof out === 'string' ? out : JSON.stringify(out, null, 1));
  }
  ws.close();
};
