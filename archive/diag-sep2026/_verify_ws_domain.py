"""域名(wss)检测流验证: 经Cloudflare隧道收帧12s, 统计到达帧率/间隔停顿, 与板上基线对比"""
import asyncio, json, base64, struct, sys

import websockets

URI = "wss://lab2.chegjiaxi.xyz/api/detection/stream/078fa2e9"

def jpeg_size(raw):
    i = 2
    while i + 9 < len(raw):
        if raw[i] != 0xFF:
            i += 1; continue
        m = raw[i+1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3):
            h, w = struct.unpack(">HH", raw[i+5:i+9])
            return w, h
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2; continue
        i += 2 + struct.unpack(">H", raw[i+2:i+4])[0]
    return None, None

async def main():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0"}
    try:
        ws = await websockets.connect(URI, max_size=50*1024*1024,
                                      open_timeout=20, extra_headers=headers)
    except TypeError:
        ws = await websockets.connect(URI, max_size=50*1024*1024,
                                      open_timeout=20, additional_headers=headers)
    except Exception as e:
        print("CONNECT FAIL:", repr(e)[:200]); sys.exit(1)

    loop = asyncio.get_event_loop()
    t0 = loop.time(); n = 0; sizes = []; dims = set(); intervals = []; last = None; stuck = 0
    try:
        while loop.time() - t0 < 12:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=20)
            except asyncio.TimeoutError:
                break
            if not isinstance(msg, str):
                continue
            try:
                d = json.loads(msg)
            except Exception:
                continue
            if "error" in d:
                print("SERVER MSG:", d.get("error")); return
            b64 = d.get("frame")
            if not b64:
                continue
            raw = base64.b64decode(b64)
            now = loop.time()
            if last is not None:
                iv = now - last
                intervals.append(iv)
                if iv > 0.5:
                    stuck += 1
            last = now
            n += 1
            sizes.append(len(raw))
            dims.add(jpeg_size(raw))
    finally:
        await ws.close()

    dt = loop.time() - t0
    if n:
        iv = sorted(intervals) if intervals else []
        bw = sum(sizes) * 8 / dt / 1e6
        print(f"[WS-DOMAIN] frames={n} fps={n/dt:.1f} avg_frame={sum(sizes)/len(sizes)/1024:.0f}KB 带宽≈{bw:.1f}Mbps")
        print(f"[WS-DOMAIN] jpeg_dims={sorted(dims)}")
        if iv:
            print(f"[WS-DOMAIN] interval_p50={iv[len(iv)//2]*1000:.0f}ms p95={iv[int(len(iv)*0.95)]*1000:.0f}ms "
                  f"max={max(iv)*1000:.0f}ms 停顿>500ms={stuck}次")
    else:
        print("[WS-DOMAIN] 12s 内未收到帧")

asyncio.run(main())
