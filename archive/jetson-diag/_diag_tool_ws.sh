#!/bin/bash
# 工具检测 WS 无帧问题定位 + 干净基准
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

CID=$(curl -s --max-time 6 http://127.0.0.1:8000/api/camera/list | $VENV/bin/python -c "import sys,json;d=json.load(sys.stdin);c=d if isinstance(d,list) else d.get('cameras',[]);c=[x for x in c if x.get('status')=='connected'] or c;print(c[0]['id'] if c else '')")
echo "camera_id=$CID"

echo ""
echo "===== A) 后端采集线程是否存活(debug/frame 两次,间隔3s,看 frame_count 是否推进) ====="
curl -s --max-time 6 "http://127.0.0.1:8000/api/tool-detection/debug/frame/$CID"; echo ""
sleep 3
curl -s --max-time 6 "http://127.0.0.1:8000/api/tool-detection/debug/frame/$CID"; echo ""

echo ""
echo "===== B) 最近后端日志中的 [ToolDetection] (最近120条相关) ====="
journalctl -u lab-safety-backend -n 4000 --no-pager 2>/dev/null | grep -a "ToolDetection" | tail -60 | sed 's/^/  /'
echo "  --- 若上面为空,看最近通用日志尾部 ---"
journalctl -u lab-safety-backend -n 25 --no-pager 2>/dev/null | tail -25 | sed 's/^/  /'

echo ""
echo "===== C) 干净 WS 工具检测流基准 (15s, 不与后端争抢摄像头) ====="
$VENV/bin/python - "$CID" <<'PY'
import asyncio, json, time, sys
import numpy as np
try:
    import websockets
except ImportError:
    print("  [ERR] no websockets"); sys.exit(0)
cid = sys.argv[1]
if not cid:
    print("  [ERR] no cid"); sys.exit(0)
async def bench(dur=15):
    uri = "ws://127.0.0.1:8000/api/tool-detection/stream/%s" % cid
    t_conn=time.perf_counter()
    try:
        ws = await websockets.connect(uri, max_size=None, ping_interval=None)
    except Exception as e:
        print("  [ERR] connect:", e); return
    print("  连接建立耗时=%.0fms" % ((time.perf_counter()-t_conn)*1000))
    await ws.send(json.dumps({"type":"config","config":{"confidence":0.3,"scale":1.0,
        "link_mode":0,"timeout_seconds":15,"short_memory_frames":5,"max_memory_frames":100,"width_ratio":0}}))
    n=0;sizes=[];intervals=[];last_t=None;types={};first_frame_t=None
    t0=time.perf_counter()
    while time.perf_counter()-t0<dur:
        try:
            msg=await asyncio.wait_for(ws.recv(),timeout=8)
        except asyncio.TimeoutError:
            print("  [warn] 8s 无消息"); break
        except Exception as e:
            print("  [warn] recv:", e); break
        now=time.perf_counter()
        if last_t is not None: intervals.append((now-last_t)*1000)
        last_t=now
        try: data=json.loads(msg)
        except Exception: continue
        t=data.get('type');types[t]=types.get(t,0)+1
        if t in ('tool_detection','frame'):
            if first_frame_t is None: first_frame_t=now-t0
            n+=1;sizes.append(len(msg))
    dR=time.perf_counter()-t0
    try: await ws.close()
    except Exception: pass
    print("  消息类型:",types)
    if n==0:
        print("  [关键] 仍未收到视频帧! 说明后端 get_frame 为 None 或 frame_count 未推进")
        return
    print("  首帧到达延迟=%.0fms" % (first_frame_t*1000))
    print("  视频帧=%d/%.1fs => 交付 %.2f fps"%(n,dR,n/dR))
    s=np.array(sizes)
    print("  单帧体积: 均值=%.1fKB 中位=%.1fKB 最大=%.1fKB => 下行 %.2fMB/s (%.1fMbps)"
          %(s.mean()/1024,np.median(s)/1024,s.max()/1024,s.mean()*n/dR/1024/1024,s.mean()*n/dR*8/1e6))
    if len(intervals)>1:
        iv=np.array(intervals[1:])
        print("  帧间隔: 均值=%.1fms 中位=%.1fms p95=%.1fms 抖动std=%.1fms"%(iv.mean(),np.median(iv),np.percentile(iv,95),iv.std()))
asyncio.run(bench())
PY
echo "WS_DIAG_DONE"
