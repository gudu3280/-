#!/bin/bash
# 单链路(仅 tool_detection)卡顿深度诊断:
#   1) 采集线程断流/重开日志频率(验证重连机制是否反复触发→周期性冻结)
#   2) 采集端frame_count推进率 vs WS交付帧率(区分卡在采集端还是推流端)
#   3) 所有 >300ms 冻结点(时刻+时长) + CPU
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
SVC=lab-safety-backend
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

CID=$(curl -s --max-time 4 http://127.0.0.1:8000/api/camera/list | $VENV/bin/python -c "import sys,json
try:
    d=json.load(sys.stdin);c=d if isinstance(d,list) else d.get('cameras',[]);c=[x for x in c if x.get('status')=='connected'] or c;print(c[0]['id'] if c else '')
except Exception: print('')" 2>/dev/null)
echo "camera_id=$CID"
[ -z "$CID" ] && { echo NO_CAMERA; exit 1; }
BPID=$(systemctl show -p MainPID --value $SVC 2>/dev/null)
echo "backend_pid=$BPID"

echo ""
echo "===== 1) 采集线程断流/重开日志频率 ====="
JL=$(journalctl -u $SVC -n 3000 --no-pager 2>/dev/null)
[ -z "$JL" ] && JL=$(sudo journalctl -u $SVC -n 3000 --no-pager 2>/dev/null)
if [ -n "$JL" ]; then
  echo "$JL" | grep -cE "检测到断流" | xargs echo "  [检测到断流]:"
  echo "$JL" | grep -cE "流重开成功" | xargs echo "  [流重开成功]:"
  echo "$JL" | grep -cE "流已恢复"   | xargs echo "  [流已恢复]:"
  echo "$JL" | grep -cE "捕获异常"   | xargs echo "  [捕获异常]:"
  echo "  --- 最近8条采集相关日志 ---"
  echo "$JL" | grep -E "CameraManager|断流|重开|恢复|捕获异常" | tail -8
else
  echo "  [warn] 读不到 journal(权限?)"
fi

echo ""
echo "===== 2) 单链路 tool WS 40s: 采集推进 vs 交付 + 冻结点 ====="
$VENV/bin/python - "$CID" "$BPID" <<'PY'
import asyncio, json, time, sys, subprocess, urllib.request
import numpy as np, websockets
cid, bpid = sys.argv[1], sys.argv[2]
DUR = 40
loop = asyncio.get_event_loop()

def _probe():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/tool-detection/debug/frame/%s"%cid, timeout=3) as r:
            fc = json.loads(r.read().decode()).get('frame_count', 0)
    except Exception: fc = -1
    try: cpu = float(subprocess.check_output(["ps","-o","%cpu=","-p",bpid]).decode().strip())
    except Exception: cpu = 0.0
    return fc, cpu

async def monitor(stop, probes, cpus):
    while not stop['s']:
        fc, cpu = await loop.run_in_executor(None, _probe)
        probes.append((time.perf_counter(), fc)); cpus.append(cpu)
        await asyncio.sleep(0.5)

async def main():
    stop={'s':False}; probes=[]; cpus=[]
    mt=asyncio.ensure_future(monitor(stop, probes, cpus))
    uri="ws://127.0.0.1:8000/api/tool-detection/stream/%s"%cid
    t0=time.perf_counter()
    ws=await websockets.connect(uri,max_size=None,ping_interval=None)
    await ws.send(json.dumps({"type":"config","config":{"confidence":0.3,"scale":1.0,"link_mode":0,"timeout_seconds":15,"short_memory_frames":5,"max_memory_frames":100,"width_ratio":0}}))
    n=0; iv=[]; lt=None; ff=None; big=[]
    while time.perf_counter()-t0<DUR:
        try: msg=await asyncio.wait_for(ws.recv(),timeout=8)
        except Exception as e:
            big.append(((lt or t0)-t0,(time.perf_counter()-(lt or t0))*1000,"recv超时:%s"%e)); break
        now=time.perf_counter()
        try: d=json.loads(msg)
        except Exception: continue
        if d.get('type')=='tool_detection':
            if ff is None: ff=now-t0
            if lt is not None:
                gap=(now-lt)*1000; iv.append(gap)
                if gap>300: big.append((lt-t0,gap,"帧间隔"))
            lt=now; n+=1
    try: await ws.close()
    except Exception: pass
    stop['s']=True
    try: await mt
    except Exception: pass
    dR=time.perf_counter()-t0

    a=np.array(iv) if iv else np.array([0.0])
    print("  [交付端] WS: %.2f fps (%d帧/%.0fs) 首帧=%.0fms"%(n/dR,n,dR,(ff or 0)*1000))
    print("  [交付端] 帧间隔: 均值=%.0f 中位=%.0f p95=%.0f 抖动std=%.0f 最大=%.0fms"%(a.mean(),np.median(a),np.percentile(a,95),a.std(),a.max()))
    fps=[]
    for i in range(1,len(probes)):
        (tp,cp),(tq,cq)=probes[i-1],probes[i]
        if cp>=0 and cq>=0 and tq>tp: fps.append((cq-cp)/(tq-tp))
    stalls=sum(1 for i in range(1,len(probes)) if probes[i][1]>=0 and probes[i-1][1]>=0 and probes[i][1]==probes[i-1][1])
    if fps:
        f=np.array(fps)
        print("  [采集端] frame_count推进: 均值=%.2f 最小=%.2f fps; 0.5s内零增长(停顿)次数=%d/%d"%(f.mean(),f.min(),stalls,len(probes)-1))
    print("  [资源] 后端CPU 均值=%.0f%% 峰值=%.0f%%"%(np.mean(cpus) if cpus else 0,np.max(cpus) if cpus else 0))
    print("  --- 冻结点(>300ms)共%d个 ---"%len(big))
    for tm,gap,tag in big[:25]: print("    t=%.1fs 间隔=%.0fms (%s)"%(tm,gap,tag))
asyncio.run(main())
PY
echo "SINGLE_DIAG_DONE"
