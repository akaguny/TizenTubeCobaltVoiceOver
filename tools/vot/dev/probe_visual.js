const base='http://127.0.0.1:9345';
const expr=`(()=>{const R=e=>{const r=e.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]};
const btn=document.querySelector('[aria-label="Озвучка"]');
const cs=btn?getComputedStyle(btn):null;
const at=(x,y)=>{const e=document.elementFromPoint(x,y);return e?{tag:e.tagName,lbl:(e.getAttribute&&e.getAttribute('aria-label'))||'',cls:String(e.className).slice(0,30)}:null};
const chain=[];let e=btn;while(e&&chain.length<6){const c=getComputedStyle(e);chain.push({tag:e.tagName,cls:String(e.className).slice(0,28),op:c.opacity,disp:c.display,vis:c.visibility,zi:c.zIndex,pos:c.position,rect:R(e)});e=e.parentElement}
return JSON.stringify({btn:btn?{rect:R(btn),op:cs.opacity,vis:cs.visibility,disp:cs.display,zi:cs.zIndex,color:cs.color,html:btn.innerHTML.slice(0,300)}:null,
at96at789:at(132,789),at96at753:at(100,760),at168at789:at(200,789),
chain,
iconBtns:[...document.querySelectorAll('yt-icon-button')].map(b=>({l:(b.getAttribute('aria-label')||'').slice(0,15),r:R(b)}))})})()`;
(async()=>{const t=(await (await fetch(base+'/json/list')).json()).filter(x=>x.url.includes('youtube.com'))[0];
const ws=new WebSocket(t.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id===1){console.log(d.result.result.value);process.exit(0)}};
ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:expr,returnByValue:true}}));
setTimeout(()=>{console.log('timeout');process.exit(1)},15000)})();
