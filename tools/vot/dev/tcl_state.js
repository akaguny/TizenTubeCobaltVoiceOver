const expr = `(()=>{const v=document.querySelector('video');
const hosts=[...document.querySelectorAll('vot-shadow-host')];
const btn=document.querySelector('[data-vot-tv-button]');
const ccs=[...document.querySelectorAll('yt-button-container')];
const rect=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)};
return JSON.stringify({href:location.href.slice(-60),ready:document.readyState,text:document.body.innerText.replace(/\\s+/g,' ').slice(0,180),
v:v?{rs:v.readyState,ct:+v.currentTime.toFixed(1),dur:v.duration,muted:v.muted,paused:v.paused,w:v.videoWidth,h:v.videoHeight}:null,
hosts:hosts.length,auds:hosts.flatMap(h=>h.shadowRoot?[...h.shadowRoot.querySelectorAll('audio')]:[]).map(a=>({src:String(a.src).slice(-40),ct:+a.currentTime.toFixed(1),paused:a.paused,rs:a.readyState,err:a.error?a.error.code:null})),
btn:btn?{label:btn.getAttribute('aria-label'),pressed:btn.getAttribute('aria-pressed'),rect:rect(btn),focus:btn.hasAttribute('hybridnavfocusable')||btn.getAttribute('is-hybridnavfocusable')}:null,
ccs:ccs.map(c=>({l:c.getAttribute('aria-label'),r:rect(c)})).slice(0,8),
vot:JSON.stringify(window.__VOT_MAIN_BOOT_STATE__)})})()`;
const base = process.argv[2];
(async()=>{
 const list = await (await fetch(base+"/json/list")).json();
 const t = list.filter(x=>x.url.includes('youtube.com'))[0];
 if(!t){console.log('no target');process.exit(1);}
 const ws = new WebSocket(t.webSocketDebuggerUrl);
 await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=()=>rej(new Error('ws'))});
 ws.onmessage=m=>{const d=JSON.parse(m.data); if(d.id===1){console.log(d.result.result.value);process.exit(0)}};
 ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:expr,returnByValue:true}}));
 setTimeout(()=>{console.log('timeout');process.exit(1)},15000);
})();
