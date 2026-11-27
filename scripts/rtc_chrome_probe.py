#!/usr/bin/env python3
"""A Chromium page (libwebrtc, as in the app) as the phone: video + big audio reads on one link.
python3 scripts/rtc_chrome_probe.py CHROME tcp|udp N   (beside the rig's pairing.json; needs aiohttp)"""
import asyncio, json, os, sys, subprocess, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from carterkit.client import CarterClient
from aiohttp import web

PAGE = r"""<!doctype html><video id=v autoplay muted playsinline></video><script>
const q = new URLSearchParams(location.search), mode = q.get('mode'), N = +q.get('n');
const log = [], t0 = performance.now(); const say = s => log.push(((performance.now()-t0)/1000).toFixed(2)+' '+s);
async function stats(pc){ let o={}; (await pc.getStats()).forEach(r=>{
  if(r.type==='inbound-rtp'&&r.kind==='video') o.video={packets:r.packetsReceived,decoded:r.framesDecoded,bytes:r.bytesReceived,codec:r.codecId};
  if(r.type==='candidate-pair'&&r.nominated&&r.state==='succeeded') o.pairId=[r.localCandidateId,r.remoteCandidateId];
  }); if(o.pairId){ const m=await pc.getStats(); o.pair=o.pairId.map(i=>{const c=m.get(i);return c?c.protocol+' '+c.candidateType:'?'}).join(' / '); } return o; }
(async()=>{ try{
  const pc = new RTCPeerConnection(); const dc = pc.createDataChannel('rpc'); dc.binaryType='arraybuffer';
  pc.addTransceiver('video',{direction:'recvonly'}); pc.ontrack = e => { document.getElementById('v').srcObject = new MediaStream([e.track]); say('track'); };
  pc.onconnectionstatechange = () => say('pc '+pc.connectionState);
  await pc.setLocalDescription(await pc.createOffer());
  await new Promise(r=>{ if(pc.iceGatheringState==='complete') r(); pc.onicegatheringstatechange=()=>pc.iceGatheringState==='complete'&&r(); setTimeout(r,3000); });
  let offer = pc.localDescription.sdp; if(mode==='tcp') offer = offer.split('\r\n').filter(l=>!(l.startsWith('a=candidate')&&/ udp /i.test(l))).join('\r\n'); say('offer h264='+/H264/.test(offer));
  let ans = await (await fetch('/offer',{method:'POST',body:offer})).text();
  if(mode==='tcp') ans = ans.split('\r\n').filter(l=>!(l.startsWith('a=candidate')&&/ udp /i.test(l))).join('\r\n');
  say('answer candidates '+ans.split('\r\n').filter(l=>l.startsWith('a=candidate')).length);
  await pc.setRemoteDescription({type:'answer',sdp:ans});
  await new Promise((r,j)=>{ dc.onopen=r; setTimeout(()=>j('dc open timeout'),15000); }); say('dc open');
  const item = q.get('item'); let got=0, bytes=0, wait=null;
  dc.onmessage = e => { const d=new DataView(e.data); bytes += e.data.byteLength-4-d.getUint32(0); got++; if(wait) wait(); };
  const read = i => new Promise((r,j)=>{ const h=new TextEncoder().encode(JSON.stringify({id:'c'+i,type:'audio_read',payload:{msg_type:'audio_read',item,rendition:'main',offset:0,length:131072}}));
    const m=new Uint8Array(4+h.length); new DataView(m.buffer).setUint32(0,h.length); m.set(h,4); wait=r; dc.send(m); setTimeout(()=>j('read '+i+' timed out after '+got+' replies'),8000); });
  for(let i=0;i<10;i++) await read(i); say('10 reads before video, bytes '+bytes);
  for(let k=0;k<40;k++){ const s=await stats(pc); if(s.video&&s.video.packets>100) break; await new Promise(r=>setTimeout(r,500)); }
  say('video '+JSON.stringify(await stats(pc)));
  const t=performance.now(); for(let i=10;i<N;i++) await read(i);
  say('reads '+got+' bytes '+bytes+' in '+((performance.now()-t)/1000).toFixed(2)+' s with video');
  await new Promise(r=>setTimeout(r,3000)); say('end '+JSON.stringify(await stats(pc)));
 }catch(e){ say('FAILED '+e); }
 await fetch('/result',{method:'POST',body:log.join('\n')}); })();
</script>"""

async def go(chrome, mode, n):
    p = json.load(open("pairing.json"))
    ph = CarterClient(p["url"], p.get("token") or "", p["channel"], role="controller", name="probe",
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
    done = asyncio.Event(); sess = "chrome-" + mode
    async def page(req): return web.Response(text=PAGE, content_type="text/html")
    async def offer(req):
        r = await ask("direct_offer", {"v": 1, "session": sess, "sdp": await req.text(),
                                       "want": {"video": ["cam"], "data": True}, "restart": False})
        return web.Response(text=r.get("sdp") or json.dumps(r))
    async def result(req):
        for line in (await req.text()).splitlines(): print(f"chrome {mode}: {line}", flush=True)
        done.set(); return web.Response(text="ok")
    app = web.Application(client_max_size=1 << 22)
    app.add_routes([web.get("/", page), web.post("/offer", offer), web.post("/result", result)])
    runner = web.AppRunner(app); await runner.setup(); site = web.TCPSite(runner, "127.0.0.1", 0); await site.start()
    port = site._server.sockets[0].getsockname()[1]
    prof = tempfile.mkdtemp()
    proc = subprocess.Popen([chrome, "--headless", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}",
                             "--autoplay-policy=no-user-gesture-required", "--remote-debugging-port=0",
                             f"http://127.0.0.1:{port}/?mode={mode}&n={n}&item={item}"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try: await asyncio.wait_for(done.wait(), 120)
    except asyncio.TimeoutError: print(f"chrome {mode}: no result in 120 s", flush=True)
    proc.kill(); await ask("direct_close", {"session": sess}, 5); await ph.close(); await runner.cleanup()
asyncio.run(go(sys.argv[1], sys.argv[2], int(sys.argv[3])))
