// Evaluate JS expressions in the Cobalt page over CDP (Node >= 22 has global WebSocket).
// usage: node cdp_eval.js ws://127.0.0.1:9333/devtools/page/<id> "expr1" "expr2" ...
const url = process.argv[2];
const exprs = process.argv.slice(3);
const ws = new WebSocket(url);
let id = 0;
const pending = new Map();
ws.onopen = () => {
  (async () => {
    for (const e of exprs) {
      const r = await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true });
      const v = r.result;
      if (v && v.exceptionDetails) {
        console.log(JSON.stringify({ expr: e, error: v.exceptionDetails.text, desc: v.result && v.result.description }));
      } else {
        console.log(JSON.stringify({ expr: e, value: v && v.result ? v.result.value : null, type: v && v.result ? v.result.type : null }));
      }
    }
    ws.close();
  })();
};
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
};
ws.onerror = (e) => { console.error('WS_ERROR', e.message || e); process.exit(1); };
function send(method, params) {
  const myId = ++id;
  return new Promise((resolve) => { pending.set(myId, resolve); ws.send(JSON.stringify({ id: myId, method, params })); });
}
