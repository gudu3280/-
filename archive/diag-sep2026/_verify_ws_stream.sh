#!/bin/bash
# 验证检测流新参数: WS连板端检测流12s, 统计帧率/帧大小/JPEG分辨率
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
$RROOT/backend/venv/bin/python - <<'PYEOF'
import asyncio, json, base64, struct
import websockets

URI = "ws://127.0.0.1:8000/api/detection/stream/078fa2e9"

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
    try:
        ws = await websockets.connect(URI, max_size=50*1024*1024, open_timeout=10)
    except Exception as e:
        print("CONNECT FAIL:", repr(e)[:200])
        return
    loop = asyncio.get_event_loop()
    t0 = loop.time(); n = 0; sizes = []; dims = set(); intervals = []; last = None
    try:
        while loop.time() - t0 < 12:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=15)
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
                intervals.append(now - last)
            last = now
            n += 1
            sizes.append(len(raw))
            dims.add(jpeg_size(raw))
    finally:
        await ws.close()
    dt = loop.time() - t0
    if n:
        iv = sorted(intervals) if intervals else []
        print(f"[WS-LAN] frames={n} fps={n/dt:.1f} avg_frame={sum(sizes)/len(sizes)/1024:.0f}KB")
        print(f"[WS-LAN] jpeg_dims={sorted(dims)}")
        if iv:
            print(f"[WS-LAN] interval_p50={iv[len(iv)//2]*1000:.0f}ms max={max(iv)*1000:.0f}ms")
    else:
        print("[WS-LAN] 12s 内未收到帧")

asyncio.run(main())
PYEOF
echo "VERIFY_DONE"
