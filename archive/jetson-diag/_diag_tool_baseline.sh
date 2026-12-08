#!/bin/bash
# 重启后端恢复卡死采集线程 + 测量健康基线(真实推送fps/帧大小/CPU)
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

echo "===== 1) 重启 lab-safety-backend ====="
sudo systemctl restart lab-safety-backend 2>/dev/null || systemctl restart lab-safety-backend 2>/dev/null || { echo "  [ERR] 无权限重启(需sudo)"; }
echo "  已发起重启,等待服务就绪(模型预加载+RTSP连接)..."

CID=""
for i in $(seq 1 40); do
  sleep 2
  R=$(curl -s --max-time 4 http://127.0.0.1:8000/api/camera/list 2>/dev/null)
  CID=$(echo "$R" | $VENV/bin/python -c "import sys,json;
try:
    d=json.load(sys.stdin);c=d if isinstance(d,list) else d.get('cameras',[]);c=[x for x in c if x.get('status')=='connected'] or c;print(c[0]['id'] if c else '')
except Exception: print('')" 2>/dev/null)
  if [ -n "$CID" ]; then echo "  就绪(耗时~$((i*2))s) camera_id=$CID"; break; fi
done
if [ -z "$CID" ]; then echo "  [ERR] 80s 内未就绪"; systemctl status lab-safety-backend --no-pager -n 15 2>/dev/null | tail -15; exit 1; fi

echo ""
echo "===== 2) 采集线程是否恢复(debug/frame 两次,间隔3s,看 frame_count 推进) ====="
A=$(curl -s --max-time 5 "http://127.0.0.1:8000/api/tool-detection/debug/frame/$CID")
echo "  $A"
sleep 3
B=$(curl -s --max-time 5 "http://127.0.0.1:8000/api/tool-detection/debug/frame/$CID")
echo "  $B"
echo "$A$B" | grep -oE '"frame_count":[0-9]+' | tr '\n' ' '; echo ""

echo ""
echo "===== 3) 健康基线: WS 工具检测流 (15s) + 期间后端CPU ====="
BPID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
( for k in $(seq 1 16); do ps -o %cpu= -p "$BPID" 2>/dev/null; sleep 1; done > /tmp/cpu_tool.txt ) &
CPUPID=$!
$VENV/bin/python - "$CID" <<'PY'
import asyncio, json, time, sys
import numpy as np, websockets
cid=sys.argv[1]
async def bench(dur=15):
    uri="ws://127.0.0.1:8000/api/tool-detection/stream/%s"%cid
    t_c=time.perf_counter()
    ws=await websockets.connect(uri,max_size=None,ping_interval=None)
    print("  连接建立=%.0fms"%((time.perf_counter()-t_c)*1000))
    await ws.send(json.dumps({"type":"config","config":{"confidence":0.3,"scale":1.0,"link_mode":0,"timeout_seconds":15,"short_memory_frames":5,"max_memory_frames":100,"width_ratio":0}}))
    n=0;sizes=[];iv=[];lt=None;types={};ff=None;t0=time.perf_counter()
    while time.perf_counter()-t0<dur:
        try: msg=await asyncio.wait_for(ws.recv(),timeout=8)
        except asyncio.TimeoutError: print("  [warn]8s无消息");break
        except Exception as e: print("  [warn]",e);break
        now=time.perf_counter()
        if lt is not None: iv.append((now-lt)*1000)
        lt=now
        try: data=json.loads(msg)
        except Exception: continue
        t=data.get('type');types[t]=types.get(t,0)+1
        if t in('tool_detection','frame'):
            if ff is None: ff=now-t0
            n+=1;sizes.append(len(msg))
    dR=time.perf_counter()-t0
    await ws.close()
    print("  消息类型:",types)
    if n==0: print("  [关键]仍无视频帧");return
    print("  首帧延迟=%.0fms"%(ff*1000))
    print("  >>> 交付 %.2f fps (%d帧/%.1fs)"%(n/dR,n,dR))
    s=np.array(sizes)
    print("  >>> 单帧体积 均值=%.1fKB 中位=%.1fKB 最大=%.1fKB"%(s.mean()/1024,np.median(s)/1024,s.max()/1024))
    print("  >>> 下行 %.2fMB/s (%.1fMbps)"%(s.mean()*n/dR/1024/1024,s.mean()*n/dR*8/1e6))
    if len(iv)>1:
        a=np.array(iv[1:]);print("  >>> 帧间隔 均值=%.1fms 中位=%.1fms p95=%.1fms 抖动std=%.1fms"%(a.mean(),np.median(a),np.percentile(a,95),a.std()))
asyncio.run(bench())
PY
wait $CPUPID 2>/dev/null
echo "  期间后端进程CPU%(采样): $(awk '{s+=$1;n++;if($1>m)m=$1}END{if(n)printf "均值=%.0f%% 峰值=%.0f%%",s/n,m}' /tmp/cpu_tool.txt)"
echo "BASELINE_DONE"
