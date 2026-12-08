#!/bin/bash
# 验证"两条链路并发争抢共享detector+CPU/GPU"假设:
#   A) 仅摄像头检测(detection)   B) 仅工具检测(tool)   C) 两条并发
# 对比各场景 fps / 首帧 / 单帧体积 / 后端进程CPU
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

CID=$(curl -s --max-time 4 http://127.0.0.1:8000/api/camera/list | $VENV/bin/python -c "import sys,json
try:
    d=json.load(sys.stdin);c=d if isinstance(d,list) else d.get('cameras',[]);c=[x for x in c if x.get('status')=='connected'] or c;print(c[0]['id'] if c else '')
except Exception: print('')" 2>/dev/null)
echo "camera_id=$CID"
[ -z "$CID" ] && { echo "NO_CAMERA"; exit 1; }
BPID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
echo "backend_pid=$BPID"

$VENV/bin/python - "$CID" "$BPID" <<'PY'
import asyncio, json, time, sys, subprocess
import numpy as np, websockets
cid, bpid = sys.argv[1], sys.argv[2]
DUR = 12

def cpu_now():
    try: return float(subprocess.check_output(["ps","-o","%cpu=","-p",bpid]).decode().strip())
    except Exception: return 0.0

class CpuMon:
    def __init__(self): self.vals=[]; self._stop=False
    async def run(self):
        while not self._stop:
            self.vals.append(cpu_now()); await asyncio.sleep(0.4)
    def stop(self): self._stop=True
    def summary(self):
        if not self.vals: return "n/a"
        a=np.array(self.vals); return "均值=%.0f%% 峰值=%.0f%%"%(a.mean(),a.max())

async def _run_ws(uri, want_type, send_cfg, dur):
    t0=time.perf_counter(); n=0; sizes=[]; ff=None; iv=[]; lt=None
    try:
        ws=await websockets.connect(uri,max_size=None,ping_interval=None)
    except Exception as e:
        return {"err":str(e)}
    try:
        if send_cfg:
            await ws.send(json.dumps({"type":"config","config":{"confidence":0.3,"scale":1.0,"link_mode":0,"timeout_seconds":15,"short_memory_frames":5,"max_memory_frames":100,"width_ratio":0}}))
        while time.perf_counter()-t0<dur:
            try: msg=await asyncio.wait_for(ws.recv(),timeout=8)
            except Exception: break
            try: d=json.loads(msg)
            except Exception: continue
            if d.get('type')==want_type:
                now=time.perf_counter()
                if ff is None: ff=now-t0
                if lt is not None: iv.append((now-lt)*1000)
                lt=now; n+=1; sizes.append(len(msg))
    finally:
        try: await ws.close()
        except Exception: pass
    dR=time.perf_counter()-t0
    jit = float(np.array(iv[1:]).std()) if len(iv)>2 else 0.0
    return {"n":n,"fps":n/dR,"ff":ff or 0,"kb":(np.mean(sizes)/1024 if sizes else 0),"jit":jit}

async def stream_det(dur): return await _run_ws("ws://127.0.0.1:8000/api/detection/stream/%s"%cid,"detection",False,dur)
async def stream_tool(dur): return await _run_ws("ws://127.0.0.1:8000/api/tool-detection/stream/%s"%cid,"tool_detection",True,dur)

async def scenario(name, *coros):
    mon=CpuMon(); mt=asyncio.ensure_future(mon.run()); await asyncio.sleep(0.3)
    res=await asyncio.gather(*[c(DUR) for c in coros])
    mon.stop()
    try: await mt
    except Exception: pass
    print("\n===== %s ====="%name)
    for i,r in enumerate(res):
        lbl=coros[i].__name__.replace("stream_","")
        if "err" in r: print("  %-5s ERR %s"%(lbl,r["err"]))
        else: print("  %-5s %5.2f fps (%3d帧) 首帧=%4.0fms 单帧=%5.1fKB 抖动std=%5.1fms"%(lbl,r["fps"],r["n"],r["ff"]*1000,r["kb"],r["jit"]))
    print("  后端CPU: %s"%mon.summary())

async def main():
    await scenario("A) 仅摄像头检测 detection", stream_det)
    await asyncio.sleep(3)
    await scenario("B) 仅工具检测 tool", stream_tool)
    await asyncio.sleep(3)
    await scenario("C) 并发两条链路 detection+tool", stream_det, stream_tool)
asyncio.run(main())
PY
echo "CONCURRENT_DONE"
