const base='http://127.0.0.1:9345';
const expr=`(()=>{const a=document.activeElement;const R=e=>{const r=e.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]};
const btn=document.querySelector('[aria-label="Озвучка"]');
const lbl=(e)=>e?((e.getAttribute&&e.getAttribute('aria-label'))||e.tagName):null;
return JSON.stringify({act:lbl(a),actCls:String(a&&a.className).slice(0,40),actRect:a?R(a):null,
btnFocused:btn?document.activeElement===btn:null,btnRect:btn?R(btn):null,btnCls:btn?String(btn.className).slice(0,60):null,
btnFocusRing:btn?/focus/i.test(String(btn.className)):null,panelRow:!!btn&&btn.getBoundingClientRect().width>0})})()`;
(async()=>{const t=(await (await fetch(base+'/json/list')).json()).filter(x=>x.url.includes('youtube.com'))[0];
const ws=new WebSocket(t.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id===1){console.log(d.result.result.value);process.exit(0)}};
ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:expr,returnByValue:true}}));
setTimeout(()=>{console.log('timeout');process.exit(1)},12000)})();
