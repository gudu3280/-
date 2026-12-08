"""抓取检测流带框画面: 板端 WS 收 3 帧存 /tmp, sftp 拉回本地供查看误检形态"""
import sys
import os
import paramiko

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

KEY = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")
HOST, USER = "192.168.10.36", "mic-711on"
RROOT = "/home/mic-711on/shi_yan_shi_an_qun1"
LDIR = r"d:\python_project\shi_yan_shi_an_qun1\artifacts\tmp"

GRAB = r'''
import asyncio, json, base64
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
    t0 = loop.time(); saved = 0; i = 0; last_i = -100
    try:
        while saved < 3 and loop.time() - t0 < 30:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=15)
            except asyncio.TimeoutError:
                break
            if not isinstance(msg, str):
                continue
            d = json.loads(msg)
            if "error" in d:
                print("SERVER MSG:", d.get("error")); return
            b64 = d.get("frame")
            if not b64:
                continue
            i += 1
            dets = d.get("detections") or []
            if dets and (saved == 0 or i - last_i >= 40):
                raw = base64.b64decode(b64)
                with open(f"/tmp/ws_f{saved}.jpg", "wb") as f:
                    f.write(raw)
                print(f"saved /tmp/ws_f{saved}.jpg dets={[(x['class_name'], round(x['confidence'],2)) for x in dets]}")
                saved += 1; last_i = i
    finally:
        await ws.close()
    print(f"done saved={saved}")
asyncio.run(main())
'''

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username=USER, key_filename=KEY, timeout=15,
          look_for_keys=False, allow_agent=False)

sftp = c.open_sftp()
with sftp.file("/tmp/_grab_ws.py", "w") as rf:
    rf.write(GRAB)
sftp.close()

_, out, err = c.exec_command(f"{RROOT}/backend/venv/bin/python /tmp/_grab_ws.py",
                             timeout=60)
print(out.read().decode(errors="replace"))
e = err.read().decode(errors="replace")
if e.strip():
    print("STDERR:", e.strip()[:300])

sftp = c.open_sftp()
for i in range(3):
    remote = f"/tmp/ws_f{i}.jpg"
    local = os.path.join(LDIR, f"ws_f{i}.jpg")
    try:
        sftp.get(remote, local)
        print(f"pulled {local}")
    except IOError:
        print(f"skip {remote} (not found)")
sftp.close()
c.close()
