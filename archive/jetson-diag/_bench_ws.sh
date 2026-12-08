#!/bin/bash
# 端到端验证: 用真实 WebSocket 检测流客户端连上去, 测实际交付帧率/帧间隔抖动/负载
# 此时 auto-detect 会让位给该流(生产单流场景), 是最真实的流畅度测量
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

echo "=== 直播流客户端基准 (连 10 秒) ==="
$VENV/bin/python - <<'PY'
import asyncio, json, time, urllib.request, sys
import numpy as np
try:
    import websockets
except ImportError:
    print("[ERR] venv 无 websockets 库, 无法做客户端验证"); sys.exit(0)

d = json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/camera/list", timeout=6))
cams = d if isinstance(d, list) else d.get('cameras', [])
cid = cams[0]['id']
print(f"[info] 连接摄像头 {cams[0].get('name')} id={cid}")

async def main():
    uri = f"ws://127.0.0.1:8000/api/detection/stream/{cid}"
    async with websockets.connect(uri, max_size=None, ping_interval=None) as ws:
        n = 0; intervals = []; last_t = None; sizes = []
        det_snapshots = set()
        t_start = time.perf_counter()
        while time.perf_counter() - t_start < 10:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
            except asyncio.TimeoutError:
                print("[warn] 5s 未收到帧"); break
            now = time.perf_counter()
            if last_t is not None:
                intervals.append((now - last_t) * 1000)
            last_t = now
            try:
                data = json.loads(msg)
            except Exception:
                continue
            if data.get('type') == 'detection':
                n += 1
                sizes.append(len(msg))
                dets = data.get('detections', [])
                det_snapshots.add(json.dumps([(x.get('class_id'), round(x.get('confidence',0),2)) for x in dets]))
        dur = time.perf_counter() - t_start
        print(f"  交付帧数={n} / {dur:.1f}s  => 实际 {n/dur:.1f} fps")
        if intervals:
            iv = np.array(intervals)
            print(f"  帧间隔: 均值={iv.mean():.1f}ms 中位={np.median(iv):.1f}ms p95={np.percentile(iv,95):.1f}ms 抖动(std)={iv.std():.1f}ms")
        if sizes:
            print(f"  单帧消息体积: 均值={np.mean(sizes)/1024:.0f}KB  => 下行≈{np.mean(sizes)*n/dur/1024/1024:.1f}MB/s")
        print(f"  不同检测结果快照数={len(det_snapshots)} (当前场景目标少属正常)")

asyncio.run(main())
PY

echo ""
echo "=== 直播期间后端 CPU (再采样一次, 此时有推理负载) ==="
PID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
top -bn2 -d 1 -p "$PID" 2>/dev/null | grep -E '^ *'"$PID" | tail -1 | awk '{print "  后端进程 %CPU="$9"  %MEM="$10}'
top -bn2 -d 1 2>/dev/null | grep -E '^%Cpu' | tail -1 | sed 's/^/  整机: /'
echo "WS_BENCH_DONE"
