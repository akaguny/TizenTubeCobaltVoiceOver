const base = 'http://127.0.0.1:9345';
const expr = `(()=>{
 const all=[...document.querySelectorAll('audio,video')].map(e=>({tag:e.tagName,ct:+e.currentTime.toFixed(1),paused:e.paused,rs:e.readyState,err:e.error?e.error.code:null,src:String(e.currentSrc||e.src).slice(-40),inDom:!!e.isConnected}));
 const shRoots=[];
 const walk=(root)=>{for(const el of root.querySelectorAll('*')){if(el.shadowRoot){shRoots.push(el);walk(el.shadowRoot)}}};
 walk(document);
 const inShadow=shRoots.flatMap(h=>[...h.shadowRoot.querySelectorAll('audio')]).map(a=>({ct:+a.currentTime.toFixed(1),paused:a.paused,rs:a.readyState,err:a.error?a.error.code:null,src:String(a.currentSrc||a.src).slice(-40)}));
 const vh=globalThis.__votVideoHandler||{};
 const st={};
 for(const k of ['uiManager','data','player','videoHandler','audio']) st[k]=typeof vh[k];
 let ui={}; try{const u=vh.uiManager||{};ui={keys:Object.keys(u).slice(0,20),playing:u.isPlaying,status:u.status,seg:u.segmentedButton&&u.segmentedButton.getAttribute&&u.segmentedButton.getAttribute('data-status')}}catch(e){ui={err:String(e)}}
 const hosts=[...document.querySelectorAll('vot-shadow-host')];
 const perHost=hosts.map((h,i)=>{const r=h.shadowRoot;if(!r)return {i,noRoot:true};const aud=[...r.querySelectorAll('audio')];const seg=r.querySelector('.vot-segmented-button');return {i,audios:aud.map(a=>({ct:+a.currentTime.toFixed(1),paused:a.paused,err:a.error?a.error.code:null,src:String(a.currentSrc||a.src).slice(-50)})),seg:seg?seg.getAttribute('data-status'):null,html:r.innerHTML.slice(0,120)}});
 const ac=globalThis.__votAudio||null;
 return JSON.stringify({media:all,inShadow,st,ui,perHost,shadowHosts:shRoots.length,ctx:ac?String(ac):null})})()`;
(async () => {
  const t = (await (await fetch(base + '/json/list')).json()).filter(x => x.url.includes('youtube.com'))[0];
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws')); });
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) { console.log(d.result.result.value); process.exit(0); } };
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true } }));
  setTimeout(() => { console.log('timeout'); process.exit(1); }, 15000);
})();
