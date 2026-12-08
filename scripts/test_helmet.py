import asyncio, json, collections, sys
import websockets

CAM = sys.argv[1] if len(sys.argv) > 1 else "7b8c29c5"
DUR = int(sys.argv[2]) if len(sys.argv) > 2 else 60

async def main():
    tally = collections.Counter()
    url = f"ws://127.0.0.1:8000/api/detection/stream/{CAM}"
    async with websockets.connect(url, max_size=None) as ws:
        loop = asyncio.get_event_loop()
        end = loop.time() + DUR
        while loop.time() < end:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
            except asyncio.TimeoutError:
                continue
            data = json.loads(msg)
            if data.get("type") != "detection":
                print("MSG", msg[:300], flush=True)
            if data.get("type") == "detection":
                for d in data.get("detections", []):
                    tally[d.get("class_name_zh", d.get("class_name"))] += 1
                if data.get("has_danger"):
                    tally["__danger_frames__"] += 1
    print("TALLY", json.dumps(dict(tally), ensure_ascii=False), flush=True)

asyncio.run(main())
