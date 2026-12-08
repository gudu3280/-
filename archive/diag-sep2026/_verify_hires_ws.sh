#!/bin/bash
# 方案一生效验证: WS 连生产进程 25s, 统计检出(类,置信度)分布
# 判读: >=0.5=主路; 0.20~0.40工具/拖鞋/吸烟=v13路; <0.5 的 head/helmet/fall 等=高分路(全局x0.55)
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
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
        print("CONNECT FAIL:", repr(e)[:150]); return
    loop = asyncio.get_event_loop()
    t0 = loop.time(); n = 0; total_msgs = 0
    det_hist = {}
    try:
        while loop.time() - t0 < 25:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=15)
            except asyncio.TimeoutError:
                break
            if not isinstance(msg, str):
                continue
            d = json.loads(msg)
            total_msgs += 1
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
    dt = loop.time() - t0
    print(f"total_msgs={total_msgs} frames_with_dets={n} elapsed={dt:.0f}s")
    print("detections(class, conf) x count:")
    for (cls, conf), cnt in sorted(det_hist.items(), key=lambda kv: -kv[1])[:20]:
        print(f"  {cls} {conf} x{cnt}")

asyncio.run(main())
PYEOF
echo "=== journal [Infer] 样本(生产进程实际用阈值) ==="
sudo journalctl -u lab-safety-backend --since "2 min ago" --no-pager 2>/dev/null | grep -E "\[Infer\]|拒绝并发" | tail -4
echo "WS_VERIFY_DONE"
