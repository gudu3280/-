#!/bin/bash
# 服务级铁证：连运行中服务的 detection WS，抓真实下发消息，看是否含 v13 补充的工具类(万用表)。
BASE=/home/mic-711on/shi_yan_shi_an_qun1
cd $BASE/backend || exit 1
./venv/bin/python - <<'PY'
import asyncio
import json
import websockets


async def main():
    uri = "ws://127.0.0.1:8000/api/detection/stream/d205bac8"
    async with websockets.connect(uri, open_timeout=10) as ws:
        for i in range(15):
            msg = await asyncio.wait_for(ws.recv(), timeout=10)
            d = json.loads(msg)
            if i == 0:
                print("msg0 keys:", list(d.keys()))
            if "error" in d:
                print("SERVER ERROR:", d["error"])
                return
            dets = d.get("detections") or d.get("results") or []
            names = [(x.get("class_name_zh"), round(float(x.get("confidence", 0)), 2)) for x in dets]
            print(f"msg{i}: detections={names}")
            if any(n[0] in ("万用表", "螺丝刀", "尖嘴钳", "剥线钳") for n in names):
                print(">>> SERVICE ENSEMBLE CONFIRMED: 服务实时下发中含 v13 补充的工具类")
                return
    print("15 条消息内未出现工具类(可能当前画面无工具)")


asyncio.run(main())
PY
echo "=== WS_CHECK_DONE ==="
