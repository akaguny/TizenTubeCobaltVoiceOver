// Click an element inside VOT's shadow DOM with real CDP input events, capture console.
// usage: node cdp_click.js <ws-url> <outfile> <captureMs>
const fs = require("fs");
const [url, outfile, msArg] = process.argv.slice(2);
const capMs = Number(msArg || 30000);
const ws = new WebSocket(url);
let id = 0;
const pending = new Map();
const send = (method, params) => { const i = ++id; return new Promise(r => { pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); }); };
const log = (k, t) => { if (t) fs.appendFileSync(outfile, k + " " + String(t).slice(0, 400).replace(/\n/g, " | ") + "\n"); };
ws.onopen = async () => {
  await send("Runtime.enable", {});
  await send("Log.enable", {});
  const finder = `(()=>{const h=document.querySelector('vot-shadow-host');const b=h&&h.shadowRoot.querySelector('.vot-translate-button');if(!b)return null;const r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,w:r.width,h:r.height,cls:b.className}})()`;
  const r = await send("Runtime.evaluate", { expression: finder, returnByValue: true });
  const box = r.result && r.result.result && r.result.result.value;
  log("BOX", JSON.stringify(box));
  if (box) {
    for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) {
      await send("Input.dispatchMouseEvent", { type, x: Math.round(box.x), y: Math.round(box.y), button: "left", clickCount: 1 });
      await new Promise(r2 => setTimeout(r2, 80));
    }
    log("CLICK", "dispatched at " + Math.round(box.x) + "," + Math.round(box.y));
  }
  setTimeout(() => { log("END", new Date().toISOString()); ws.close(); process.exit(0); }, capMs);
};
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id) { if (pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); } return; }
  if (msg.method === "Runtime.consoleAPICalled") {
    const t = (msg.params.args || []).map(a => a.value ?? a.description ?? "").join(" ");
    if (true) log("CONSOLE." + msg.params.type, t);
  } else if (msg.method === "Log.entryAdded") {
    const t = msg.params.entry.text || "";
    if (true) log("LOG." + msg.params.entry.level, t);
  }
};
ws.onerror = (e) => { log("WS_ERROR", e.message || e); process.exit(1); };
setTimeout(() => { log("HARD_TIMEOUT", ""); process.exit(2); }, capMs + 20000);
