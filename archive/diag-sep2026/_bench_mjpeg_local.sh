#!/bin/bash
# 局域网基线: 摄像头连接状态 + 本机(绕开隧道)拉 MJPEG 统计帧率/帧间隔 —— 与域名链路对比定位卡顿来源
RROOT=/home/mic-711on/shi_yan_shi_an_qun1

echo "=== 1. 摄像头连接状态 ==="
curl -s --max-time 6 http://localhost:8000/api/camera/list | python3 -m json.tool 2>/dev/null | head -30
echo ""

echo "=== 2. 局域网 MJPEG 基线 (localhost:8000, 20s, 绕开隧道) ==="
$RROOT/backend/venv/bin/python - <<'PYEOF'
import json, urllib.request, time, statistics

# 找一个已连接的摄像头
try:
    cams = json.load(urllib.request.urlopen("http://localhost:8000/api/camera/list", timeout=6))
    items = cams if isinstance(cams, list) else cams.get("cameras", [])
    cid = None
    for c in items:
        st = (c.get("status") or "").lower()
        if st in ("connected", "online", "ok"):
            cid = c.get("camera_id") or c.get("id")
            break
    if not cid and items:
        cid = items[0].get("camera_id") or items[0].get("id")
    print("target camera:", cid)
except Exception as e:
    print("list cameras fail:", e); cid = None
if not cid:
    raise SystemExit(1)

url = f"http://localhost:8000/api/camera/{cid}/mjpeg"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
t0 = time.time(); n = 0; gaps = []; sizes = []; last = None; buf = b""
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        while time.time() - t0 < 20:
            chunk = r.read(4096)
            if not chunk: break
            buf += chunk
            while True:
                i = buf.find(b"\xff\xd8")
                if i < 0: break
                j = buf.find(b"\xff\xd9", i)
                if j < 0: break
                now = time.time()
                if last is not None: gaps.append(now - last)
                sizes.append(j + 2 - i)
                buf = buf[j+2:]; last = now; n += 1
except Exception as e:
    print("stream err:", e)

dt = time.time() - t0
if gaps:
    g = sorted(gaps)
    print(f"[LAN] frames={n} dur={dt:.1f}s avg_fps={n/dt:.2f} "
          f"gap_p50={g[len(g)//2]*1000:.0f}ms gap_p95={g[int(len(g)*0.95)]*1000:.0f}ms "
          f"gap_max={max(g)*1000:.0f}ms frame_avg={sum(sizes)/len(sizes)/1024:.1f}KB")
else:
    print(f"[LAN] frames={n} dur={dt:.1f}s (无完整帧)")
PYEOF
echo "=== done ==="
