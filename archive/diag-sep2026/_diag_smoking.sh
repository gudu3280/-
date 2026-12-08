#!/bin/bash
# 吸烟误报溯源: journal 历史检出分数 + WS 实测
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== journal 最近2h 吸烟检出样本(分数段判定来源: <0.5=v13路, >=0.5=主路) ==="
sudo journalctl -u lab-safety-backend --since "2 hours ago" --no-pager 2>/dev/null | grep "Infer" | grep "吸烟" | tail -12
echo "--- (若无样本则用户未开页期间无触发) ---"
echo ""
echo "=== WS 实测 40s ==="
$RROOT/backend/venv/bin/python - <<'PYEOF'
import asyncio, json
import websockets

URI = "ws://127.0.0.1:8000/api/detection/stream/078fa2e9"

async def main():
    try:
        ws = await websockets.connect(URI, max_size=50*1024*1024, open_timeout=10)
    except TypeError:
        ws = await websockets.connect(URI, max_size=50*1024*1024, open_timeout=10)
    except Exception as e:
        print("CONNECT FAIL:", repr(e)[:120]); return
    loop = asyncio.get_event_loop()
    t0 = loop.time(); n = 0
    det_hist = {}
    try:
        while loop.time() - t0 < 40:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=15)
            except asyncio.TimeoutError:
                break
            if not isinstance(msg, str):
                continue
            d = json.loads(msg)
            if "error" in d:
                print("SERVER MSG:", d.get("error")); return
            dets = d.get("detections") or []
            if dets:
                n += 1
                for x in dets:
                    key = (x["class_name"], round(x["confidence"], 2))
                    det_hist[key] = det_hist.get(key, 0) + 1
    finally:
        await ws.close()
    print(f"frames_with_dets={n} elapsed=40s")
    for (cls, conf), cnt in sorted(det_hist.items(), key=lambda kv: -kv[1])[:15]:
        print(f"  {cls} {conf} x{cnt}")

asyncio.run(main())
PYEOF
echo "SMOKE_DIAG_DONE"
