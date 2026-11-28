#!/usr/bin/env python3
"""A Chromium page (libwebrtc, as in the app) as the phone, for rigor: one session that runs for
SECS seconds with video and paced audio reads, optional ICE restarts, optional hard kill.
chrome_soak.py CHROME NAME SECS [tcp] [restart=T1,T2] [kill=T]   (beside the rig's pairing.json)
Prints one line per 5 s and a final PASS/FAIL line."""
import asyncio, json, os, sys, subprocess, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from carterkit.client import CarterClient
from aiohttp import web

PAGE = r"""<!doctype html><video id=v autoplay muted playsinline></video><script>
const q = new URLSearchParams(location.search), tcp = q.get('tcp')==='1', SECS = +q.get('secs');
const restarts = (q.get('restart')||'').split(',').filter(x=>x).map(Number);
const t0 = performance.now(), now = () => (performance.now()-t0)/1000;
const post = (p,b) => fetch(p,{method:'POST',body:b});
const strip = s => tcp ? s.split('\r\n').filter(l=>!(l.startsWith('a=candidate')&&/ udp /i.test(l))).join('\r\n') : s;
async function stats(pc){ const m=await pc.getStats(); let o={decoded:0,packets:0,lost:0,freezes:0,pair:'?'}; m.forEach(r=>{
  if(r.type==='inbound-rtp'&&r.kind==='video'){o.decoded=r.framesDecoded;o.packets=r.packetsReceived;o.lost=r.packetsLost;o.freezes=r.freezeCount||0;o.dropped=r.framesDropped;}
  if(r.type==='candidate-pair'&&r.nominated&&r.state==='succeeded'){const a=m.get(r.localCandidateId),b=m.get(r.remoteCandidateId);o.pair=(a?a.protocol+' '+a.candidateType:'?')+' / '+(b?b.protocol+' '+b.candidateType+' '+b.address:'?');}
  }); return o; }
const gathered = pc => new Promise(r=>{ if(pc.iceGatheringState==='complete') r(); const f=()=>pc.iceGatheringState==='complete'&&r(); pc.addEventListener('icegatheringstatechange',f); setTimeout(r,3000); });
(async()=>{ const fails=[]; let reads=0, bytes=0, readFails=0, maxRead=0, states=[];
 try{
  const pc = new RTCPeerConnection(); const dc = pc.createDataChannel('rpc'); dc.binaryType='arraybuffer';
  pc.addTransceiver('video',{direction:'recvonly'}); pc.ontrack = e => { document.getElementById('v').srcObject = new MediaStream([e.track]); };
  pc.onconnectionstatechange = () => states.push(now().toFixed(1)+':'+pc.connectionState);
  const negotiate = async restart => { if(restart) pc.restartIce(); await pc.setLocalDescription(await pc.createOffer(restart?{iceRestart:true}:{})); await gathered(pc);
    const ans = await (await post('/offer?restart='+(restart?1:0), strip(pc.localDescription.sdp))).text();
    if(!ans.startsWith('v=')) throw 'offer refused: '+ans; await pc.setRemoteDescription({type:'answer',sdp:strip(ans)}); };
  await negotiate(false);
  await new Promise((r,j)=>{ if(dc.readyState==='open') r(); dc.onopen=r; setTimeout(()=>j('data channel did not open in 15 s'),15000); });
  const tConn = now(); const waiting = new Map();
  dc.onmessage = e => { const d=new DataView(e.data), n=d.getUint32(0); const h=JSON.parse(new TextDecoder().decode(new Uint8Array(e.data,4,n))); const w=waiting.get(h.replyTo||h.id||h.reply_to); bytes+=e.data.byteLength-4-n; if(w){waiting.delete(h.replyTo||h.id||h.reply_to); w(h);} else if(waiting.size){ const [k,f]=waiting.entries().next().value; waiting.delete(k); f(h);} };
  const item = q.get('item'); let off=0, i=0;
  const read = () => new Promise(r=>{ const id='c'+(i++), t=performance.now(); const h=new TextEncoder().encode(JSON.stringify({id,type:'audio_read',payload:{msg_type:'audio_read',item,rendition:'main',offset:off,length:131072}}));
    const m=new Uint8Array(4+h.length); new DataView(m.buffer).setUint32(0,h.length); m.set(h,4);
    const to=setTimeout(()=>{waiting.delete(id); readFails++; r(null);},8000);
    waiting.set(id, h=>{clearTimeout(to); reads++; maxRead=Math.max(maxRead,performance.now()-t); const p=h.payload||{}; if(p.error) readFails++; off = p.eof ? 0 : off+131072; r(h);});
    try{ dc.send(m); }catch(e){ clearTimeout(to); waiting.delete(id); readFails++; r(null); } });
  let last=await stats(pc), stalls=0, tick=0, firstFrame=null; const pending=[...restarts];
  while(now()-tConn < SECS){
    for(let k=0;k<20;k++){ await read(); await new Promise(r=>setTimeout(r,250)); if(firstFrame===null){ const s=await stats(pc); if(s.decoded>0) firstFrame=now()-tConn; } }
    if(pending.length && now()-tConn >= pending[0]){ pending.shift(); const t=now(); await negotiate(true); await post('/log','restart done in '+(now()-t).toFixed(2)+' s'); }
    const s=await stats(pc); const d=s.decoded-last.decoded; if(d<=0) stalls++; tick++;
    await post('/log', now().toFixed(0)+'s decoded +'+d+' ('+s.decoded+') lost '+s.lost+' freezes '+s.freezes+' reads '+reads+' readFails '+readFails+' maxRead '+maxRead.toFixed(0)+'ms '+pc.connectionState+' '+s.pair); last=s; }
  if(firstFrame===null) fails.push('no video frame decoded'); else if(firstFrame>10) fails.push('first frame after '+firstFrame.toFixed(1)+' s');
  if(stalls) fails.push(stalls+' of '+tick+' 5 s windows without a new frame');
  if(readFails) fails.push(readFails+' audio reads failed');
  if(pc.connectionState!=='connected') fails.push('ended '+pc.connectionState);
  if(states.filter(s=>/failed|disconnected/.test(s)).length) fails.push('states '+states.join(' '));
  await post('/result',(fails.length?'FAIL ':'PASS ')+JSON.stringify({connect:tConn.toFixed(2),firstFrame:firstFrame&&firstFrame.toFixed(2),decoded:last.decoded,lost:last.lost,freezes:last.freezes,reads,MB:(bytes/1048576).toFixed(0),maxReadMs:maxRead.toFixed(0),pair:last.pair,fails}));
 }catch(e){ await post('/result','FAIL '+e+' states '+states.join(' ')); } })();
</script>"""

async def go(chrome, name, secs, opts):
    p = json.load(open("pairing.json"))
    ph = CarterClient(p["url"], p.get("token") or "", p["channel"], role="controller", name=name,
                      can_route=True, can_monitor=True)
    await ph.connect(); await asyncio.sleep(0.5)
    async def ask(mtype, payload, timeout=20):
        r = await ph._sock.request("route_msg", {"target_name": "rtc-rig", "type": mtype,
                                                 "payload": {"msg_type": mtype, **payload}}, timeout=timeout)
        if isinstance(r, dict) and "msg_type" not in r and "error" not in r and "v" not in r and "sdp" not in r:
            r = ph._open(r)
        return r
    st = await ask("audio_command", {"verb": "hello"}); item = (st.get("item") or {}).get("id")
    await ask("direct_hello", {"v": 1})
    done = asyncio.Event(); sess = name + "-" + os.urandom(3).hex(); out = {"line": None}
    async def page(req): return web.Response(text=PAGE, content_type="text/html")
    async def offer(req):
        r = await ask("direct_offer", {"v": 1, "session": sess, "sdp": await req.text(),
                                       "want": {"video": ["cam"], "data": True}, "restart": req.query.get("restart") == "1"})
        return web.Response(text=(r or {}).get("sdp") or json.dumps(r))
    async def log(req):
        if "quiet" not in opts: print(f"{name}: {await req.text()}", flush=True)
        return web.Response(text="ok")
    async def result(req):
        out["line"] = await req.text(); print(f"{name}: {out['line']}", flush=True); done.set(); return web.Response(text="ok")
    app = web.Application(client_max_size=1 << 22)
    app.add_routes([web.get("/", page), web.post("/offer", offer), web.post("/log", log), web.post("/result", result)])
    runner = web.AppRunner(app); await runner.setup(); site = web.TCPSite(runner, "127.0.0.1", 0); await site.start()
    port = site._server.sockets[0].getsockname()[1]
    q = f"secs={secs}&item={item}&tcp={'1' if 'tcp' in opts else '0'}&restart={opts.get('restart', '')}"
    proc = subprocess.Popen([chrome, "--headless", "--disable-gpu", "--no-first-run", f"--user-data-dir={tempfile.mkdtemp()}",
                             "--autoplay-policy=no-user-gesture-required", "--remote-debugging-port=0",
                             f"http://127.0.0.1:{port}/?{q}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    kill = float(opts["kill"]) if "kill" in opts else None
    try:
        await asyncio.wait_for(done.wait(), kill if kill else secs + 60)
    except asyncio.TimeoutError:
        print(f"{name}: " + ("killed hard, no close sent" if kill else "FAIL no result"), flush=True)
    proc.kill()
    if not kill:
        await ask("direct_close", {"session": sess}, 5)
    await ph.close(); await runner.cleanup()
    return 0 if (kill or (out["line"] or "").startswith("PASS")) else 1

a = sys.argv
opts = dict((x.split("=", 1) + [""])[:2] for x in a[4:])
sys.exit(asyncio.run(go(a[1], a[2], float(a[3]), opts)))
