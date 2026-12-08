#!/bin/bash
# 验证Host判别逻辑: 伪造 Host: lab2.chegjiaxi.xyz 直连本机后端, 应判公网档(960×540)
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
    hdrs = {"Host": "lab2.chegjiaxi.xyz"}
    try:
        ws = await websockets.connect(URI, max_size=50*1024*1024,
                                      open_timeout=10, extra_headers=hdrs)
    except TypeError:
        ws = await websockets.connect(URI, max_size=50*1024*1024,
                                      open_timeout=10, additional_headers=hdrs)
    except Exception as e:
        print("CONNECT FAIL:", repr(e)[:150]); return
    loop = asyncio.get_event_loop()
    t0 = loop.time(); n = 0; dims = set(); sizes = []
    try:
        while loop.time() - t0 < 8:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=12)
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
            n += 1; sizes.append(len(raw)); dims.add(jpeg_size(raw))
    finally:
        await ws.close()
    dt = loop.time() - t0
    print(f"[HOST=域名] frames={n} fps={n/dt:.1f} dims={sorted(dims)} avgKB={sum(sizes)/max(n,1)/1024:.0f}")

asyncio.run(main())
PYEOF
echo "HOSTSWITCH_DONE"
