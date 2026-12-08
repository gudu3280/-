"""部署方案一(远距离小目标召回): 推送 config.py + detector.py 到板端
板端先备份(.bak_20260908)再覆盖, 推送后 py_compile 校验, 失败非零退出。"""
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
LROOT = r"d:\python_project\shi_yan_shi_an_qun1"

FILES = [
    (os.path.join(LROOT, r"backend\app\config.py"),
     f"{RROOT}/backend/app/config.py"),
    (os.path.join(LROOT, r"backend\app\services\detector.py"),
     f"{RROOT}/backend/app/services/detector.py"),
]

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username=USER, key_filename=KEY, timeout=15,
          look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()

for local, remote in FILES:
    backup = remote + ".bak_20260908"
    _, out, _ = c.exec_command(f"cp -n {remote} {backup} && echo OK")  # -n: 保留首次的原始备份
    print(f"backup {remote}: {out.read().decode().strip()}")
    sftp.put(local, remote)
    print(f"pushed {remote}")

sftp.close()

_, out, err = c.exec_command(
    f"{RROOT}/backend/venv/bin/python -m py_compile "
    f"{RROOT}/backend/app/config.py {RROOT}/backend/app/services/detector.py && echo COMPILE_OK")
o = out.read().decode(errors="replace")
e = err.read().decode(errors="replace")
print(o.strip())
if e.strip():
    print("COMPILE_ERR:", e.strip())
c.close()
sys.exit(0 if "COMPILE_OK" in o else 1)
