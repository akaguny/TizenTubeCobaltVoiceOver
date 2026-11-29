const base='http://127.0.0.1:9345';
const dur=Number(process.argv[2]||60000);
(async()=>{
 const t=(await (await fetch(base+'/json/list')).json()).filter(x=>x.url.includes('youtube.com'))[0];
 const ws=new WebSocket(t.webSocketDebuggerUrl);
 const pend=new Map();let id=0;
 const send=(m,p)=>{const i=++id;return new Promise(r=>{pend.set(i,r);ws.send(JSON.stringify({id:i,method:m,params:p}))})};
 await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
 let nreq=0,nresp=0;
 ws.onmessage=m=>{const d=JSON.parse(m.data);
  if(d.id&&pend.has(d.id)){pend.get(d.id)(d);pend.delete(d.id);return}
  if(d.method==='Network.requestWillBeSent'){nreq++;const p=d.params.request;let u;try{u=new URL(p.url)}catch(e){return}
   if(!/google|gstatic|ytimg|googlevideo/.test(u.hostname))console.log('REQ',p.method,u.hostname+u.pathname.slice(0,70))}
  if(d.method==='Network.responseReceived'){nresp++;const p=d.params.response;let u;try{u=new URL(p.url)}catch(e){return}
   if(!/google|gstatic|ytimg|googlevideo/.test(u.hostname))console.log('RESP',p.status,(p.mimeType||'').slice(0,20),u.hostname+u.pathname.slice(0,70))}}
 await send('Network.enable',{});
 console.log('enabled');
 for(let k=0;k<2;k++){
   await send('Runtime.evaluate',{expression:`(()=>{try{__votVideoHandler.uiManager.handleTranslationBtnClick().catch(()=>{});return 'toggle'}catch(e){return 'ERR'+e}})()`,returnByValue:true,awaitPromise:true});
   console.log('toggle',k); await new Promise(r=>setTimeout(r,12000));
 }
 console.log('total req/resp',nreq,nresp);
 process.exit(0);
})();
