// UI lag benchmark for the Cobalt TV app over CDP: fps, DOM reaction to remote keys,
// long tasks. Keys are sent through adb, exactly like a real remote.
// usage: node bench_ui.js <cdpPort> <label> [keys=10] [dir=down|up]
const { execFileSync } = require("child_process");
const fs = require("fs");

const ADB = process.env.HOME + "/Android/Sdk/platform-tools/adb";
const ART = "/home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27";
const port = process.argv[2];
const label = process.argv[3] || "run";
const keys = Number(process.argv[4] || 10);
const dir = (process.argv[5] || "down").toUpperCase() === "UP" ? "KEYCODE_DPAD_UP" : "KEYCODE_DPAD_DOWN";

const adb = (args) => execFileSync(ADB, args, { encoding: "utf8" }).trim();
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

const PROBE = `(()=>{window.__b={react:[],last:0,raf:0,t0:performance.now(),lt:[]};
document.addEventListener('keydown',()=>{window.__b.last=performance.now()},{capture:true,passive:true});
const mo=new MutationObserver(()=>{if(window.__b.last){window.__b.react.push(performance.now()-window.__b.last);window.__b.last=0}});
mo.observe(document.body,{subtree:true,childList:true,attributes:true,characterData:true});
const f=()=>{window.__b.raf++;requestAnimationFrame(f)};requestAnimationFrame(f);
try{new PerformanceObserver(l=>{for(const e of l.getEntries())window.__b.lt.push(Math.round(e.duration))}).observe({entryTypes:['longtask']})}catch(e){}
return 'probe ready'})()`;

const REPORT = `(()=>{const b=window.__b;const r=b.react.slice().sort((x,y)=>x-y);const p=v=>r.length?Math.round(r[Math.min(r.length-1,Math.floor(r.length*v))]):null;
const lt=b.lt.slice().sort((a,c)=>c-a);const secs=(performance.now()-b.t0)/1000;
return JSON.stringify({label:${JSON.stringify(label)},path:location.pathname,fps:Math.round(b.raf/secs*10)/10,frames:b.raf,secs:Math.round(secs*10)/10,react_p50:p(0.5),react_p90:p(0.9),react_max:r.length?Math.round(r[r.length-1]):null,samples:r.length,longtasks:b.lt.length,longtask_ms:b.lt.reduce((a,c)=>a+c,0),top5:lt.slice(0,5)})})()`;

(async () => {
  const list = JSON.parse(execFileSync("curl", ["-s", "--max-time", "10", `http://127.0.0.1:${port}/json/list`], { encoding: "utf8" }));
  const page = list.find(t => t.url.includes("youtube")) || list[0];
  if (!page) throw new Error("no page target on port " + port);
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  const send = (method, params) => { const i = ++id; return new Promise(r => { pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); }); };
  const evalJs = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
    const res = (r && r.result) || {};
    if (res.exceptionDetails) throw new Error(JSON.stringify(res.exceptionDetails).slice(0, 300));
    return res.result ? res.result.value : null;
  };
  ws.onmessage = (m) => { const msg = JSON.parse(m.data); if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); } };
  ws.onerror = (e) => { console.error("WS_ERROR", e.message || e); process.exit(1); };
  ws.onopen = async () => {
    await send("Runtime.enable", {});
    const url = await evalJs("location.href");
    console.log("page:", url);
    console.log(await evalJs(PROBE));
    await sleep(1000);
    const adbMs = [];
    for (let i = 0; i < keys; i++) {
      const t0 = Date.now();
      adb(["-s", "192.168.0.146:5555", "shell", "input", "keyevent", dir]);
      adbMs.push(Date.now() - t0);
      await sleep(1200);
    }
    const report = JSON.parse(await evalJs(REPORT));
    adbMs.sort((a, b) => a - b);
    report.adb_p50 = adbMs[Math.floor(adbMs.length / 2)];
    report.adb_max = adbMs[adbMs.length - 1];
    report.keys = keys;
    report.dir = dir;
    report.when = new Date().toISOString();
    const file = `${ART}/bench-${label}-${new Date().toISOString().slice(11, 19).replace(/:/g, "")}.json`;
    fs.writeFileSync(file, JSON.stringify(report, null, 2) + "\n");
    console.log(JSON.stringify(report));
    console.log("saved:", file);
    ws.close();
    process.exit(0);
  };
  setTimeout(() => { console.error("TIMEOUT"); process.exit(2); }, 180000);
})();
