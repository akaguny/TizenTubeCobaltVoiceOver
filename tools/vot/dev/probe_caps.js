const base='http://127.0.0.1:9345';
const expr=`(async()=>{
 const r={};
 r.AudioContext=typeof AudioContext; r.webkitAudio=typeof webkitAudioContext; r.MediaSource=typeof MediaSource; r.MediaSourceExt=typeof ManagedMediaSource;
 try{const ms=window.MediaSource;if(ms)r.msTypes=['audio/mp4; codecs="mp4a.40.2"','audio/mpeg','audio/mp3','video/mp4; codecs="avc1.42E01E, mp4a.40.2"','audio/webm; codecs="opus"','audio/ogg; codecs="vorbis"','audio/wav'].map(t=>t+'='+ms.isTypeSupported(t))}catch(e){r.msErr=String(e)}
 // WAV decode test: proves whether decodeAudioData works at all
 try{
  const ctx=new (window.AudioContext||window.webkitAudioContext)();
  const sr=8000,n=sr/2;const buf=new ArrayBuffer(44+n*2);const dv=new DataView(buf);
  const w=(o,s)=>{for(let i=0;i<s.length;i++)dv.setUint8(o+i,s.charCodeAt(i))};
  w(0,'RIFF');dv.setUint32(4,36+n*2,true);w(8,'WAVEfmt ');dv.setUint32(16,16,true);dv.setUint16(20,1,true);dv.setUint16(22,1,true);dv.setUint32(24,sr,true);dv.setUint32(28,sr*2,true);dv.setUint16(32,2,true);dv.setUint16(34,16,true);w(36,'data');dv.setUint32(40,n*2,true);
  for(let i=0;i<n;i++)dv.setInt16(44+i*2,Math.sin(i/10)*8000,true);
  const d=await ctx.decodeAudioData(buf);r.wavDecode='ok '+d.duration.toFixed(2);
  // play a buffer through WebAudio and report state
  const src=ctx.createBufferSource();src.buffer=d;src.connect(ctx.destination);src.start();
  r.ctxState=ctx.state;
 }catch(e){r.wavDecode='fail '+(e&&e.name)+' '+(e&&e.message)}
 return JSON.stringify(r)})()`;
(async()=>{const t=(await (await fetch(base+'/json/list')).json()).filter(x=>x.url.includes('youtube.com'))[0];
const ws=new WebSocket(t.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id===1){console.log(JSON.stringify(d.result).slice(0,3000));process.exit(0)}};
ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:expr,returnByValue:true,awaitPromise:true}}));
setTimeout(()=>{console.log('timeout');process.exit(1)},30000)})();
