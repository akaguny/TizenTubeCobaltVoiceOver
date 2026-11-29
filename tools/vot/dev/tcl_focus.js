const base = process.argv[2];
const expr = `(()=>{const out=[...document.querySelectorAll('yt-button-container')].map(c=>{const r=c.getBoundingClientRect();
const f=[...c.querySelectorAll('*')].map(e=>e.className&&String(e.className)).filter(s=>/focus/i.test(s));
return {l:(c.getAttribute('aria-label')||'').slice(0,20),x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),focus:f.slice(0,2),press:c.getAttribute('aria-pressed'),attr:c.getAttribute('data-vot-tv-button')};});
return JSON.stringify({act:document.activeElement.tagName,out})})()`;
(async()=>{
 const list=await (await fetch(base+"/json/list")).json();
 const t=list.filter(x=>x.url.includes('youtube.com'))[0];
 const ws=new WebSocket(t.webSocketDebuggerUrl);
 await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=()=>rej(new Error('ws'))});
 ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id===1){console.log(d.result.result.value);process.exit(0)}};
 ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:expr,returnByValue:true}}));
 setTimeout(()=>{console.log('timeout');process.exit(1)},15000);
})();
