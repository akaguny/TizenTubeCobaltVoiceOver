const base='http://127.0.0.1:9345';
const expr=`(async()=>{
 const r={};
 const list=(window.__audios||[]).filter(a=>a&&a.src);
 r.n=list.length;
 let url=null;
 for(const a of list){if(/yandex|vtrans/.test(a.src)) url=a.src}
 if(!url&&list.length) url=list[list.length-1].src;
 r.urlHost=url?new URL(url).host:null;
 r.elState=list.map(a=>({ct:+a.currentTime.toFixed(1),rs:a.readyState,err:a.error?a.error.code:null,co:a.crossOrigin,src:String(a.src).slice(0,38)}));
 if(!url) return JSON.stringify(r);
 let buf=null;
 try{const resp=await fetch(url);r.fetchStatus=resp.status;r.fetchMime=resp.headers.get('content-type');r.bytes=(buf=await resp.arrayBuffer()).byteLength;r.id3=[...new Uint8Array(buf.slice(0,3))].map(x=>String.fromCharCode(x)).join('')}catch(e){r.fetchErr=String(e)}
 const wait=(el)=>new Promise(res=>{let done=false;const f=v=>{if(!done){done=true;res(v)}};el.onloadedmetadata=()=>f('meta rs'+el.readyState);el.oncanplay=()=>f('canplay');el.onerror=()=>f('err'+(el.error&&el.error.code));setTimeout(()=>f('timeout rs'+el.readyState),9000)});
 try{const c=document.createElement('audio');c.src=url;r.plain=await wait(c)}catch(e){r.plain='throw '+e}
 if(buf){try{const b=document.createElement('audio');b.src=URL.createObjectURL(new Blob([buf],{type:'audio/mpeg'}));r.blob=await wait(b);r.blobErr=b.error?b.error.code:null}catch(e){r.blob='throw '+e}}
 if(buf){try{const ctx=new (window.AudioContext||window.webkitAudioContext)();const dec=await ctx.decodeAudioData(buf.slice(0));r.decode='ok '+dec.duration.toFixed(2)+'s'}catch(e){r.decode='fail '+(e&&e.name)}}
 r.canPlay=['audio/mpeg','audio/mpeg; codecs="mp3"','audio/mp3','audio/mp4; codecs="mp4a.40.2"'].map(t=>t+'='+(new Audio()).canPlayType(t));
 return JSON.stringify(r)})()`;
(async()=>{const t=(await (await fetch(base+'/json/list')).json()).filter(x=>x.url.includes('youtube.com'))[0];
const ws=new WebSocket(t.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id===1){console.log(JSON.stringify(d.result).slice(0,4000));process.exit(0)}};
ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:expr,returnByValue:true,awaitPromise:true}}));
setTimeout(()=>{console.log('timeout');process.exit(1)},45000)})();
