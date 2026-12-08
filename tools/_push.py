"""迁移文件推送器：Windows -> Jetson(192.168.10.36) via SFTP(密钥免密)
推送清单：
  backend/app        -> /home/mic-711on/shi_yan_shi_an_qun1/backend/app
  labels.yaml        -> 项目根
  模型/yolov26n_best.onnx -> 项目根/模型/
  deploy/jetson/*    -> 项目根/deploy/jetson/
  frontend/dist      -> /tmp/lab-frontend-dist
  ~/.cloudflared/cert.pem -> /home/mic-711on/.cloudflared/cert.pem
"""
import os
import sys
import paramiko

KEY = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")
HOST = "192.168.10.36"
USER = "mic-711on"
REPO = r"d:\python_project\shi_yan_shi_an_qun1"
RROOT = "/home/mic-711on/shi_yan_shi_an_qun1"

EXCLUDE_DIRS = {"__pycache__", ".git", "venv", "node_modules", ".pytest_cache", ".vite"}
EXCLUDE_EXT = {".pyc", ".pyo"}

_count = 0
_bytes = 0


def connect():
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, key_filename=KEY, timeout=20,
              look_for_keys=False, allow_agent=False)
    return c, c.open_sftp()


def mkdirs(sftp, remote_dir):
    parts = [p for p in remote_dir.split("/") if p]
    cur = ""
    for p in parts:
        cur += "/" + p
        try:
            sftp.stat(cur)
        except IOError:
            try:
                sftp.mkdir(cur)
            except IOError:
                pass


def put_file(sftp, local, remote):
    global _count, _bytes
    mkdirs(sftp, os.path.dirname(remote))
    sftp.put(local, remote)
    sz = os.path.getsize(local)
    _count += 1
    _bytes += sz
    print(f"  [{_count}] {remote}  ({sz} B)")


def put_dir(sftp, local_dir, remote_dir):
    mkdirs(sftp, remote_dir)
    for entry in sorted(os.listdir(local_dir)):
        lp = os.path.join(local_dir, entry)
        rp = remote_dir + "/" + entry
        if os.path.isdir(lp):
            if entry in EXCLUDE_DIRS:
                continue
            put_dir(sftp, lp, rp)
        else:
            if os.path.splitext(entry)[1] in EXCLUDE_EXT:
                continue
            put_file(sftp, lp, rp)


def main():
    c, sftp = connect()

    print("=== 1) 后端代码 backend/app ===")
    put_dir(sftp, os.path.join(REPO, "backend", "app"), RROOT + "/backend/app")

    print("=== 2) labels.yaml ===")
    put_file(sftp, os.path.join(REPO, "labels.yaml"), RROOT + "/labels.yaml")

    print("=== 3) ONNX 模型 (YOLO26n, 11类) ===")
    put_file(sftp, os.path.join(REPO, "模型", "yolov26n_best.onnx"),
             RROOT + "/模型/yolov26n_best.onnx")

    print("=== 4) 部署脚本与配置 deploy/jetson ===")
    put_dir(sftp, os.path.join(REPO, "deploy", "jetson"), RROOT + "/deploy/jetson")

    print("=== 5) 前端 dist -> /tmp/lab-frontend-dist ===")
    dist = os.path.join(REPO, "frontend", "dist")
    if os.path.isdir(dist):
        put_dir(sftp, dist, "/tmp/lab-frontend-dist")
    else:
        print("  [WARN] 本地 frontend/dist 不存在，跳过（请先构建）")

    print("=== 6) cloudflared cert.pem ===")
    cert = os.path.join(os.path.expanduser("~"), ".cloudflared", "cert.pem")
    if os.path.isfile(cert):
        put_file(sftp, cert, "/home/mic-711on/.cloudflared/cert.pem")
        sftp.chmod("/home/mic-711on/.cloudflared/cert.pem", 0o600)
    else:
        print("  [WARN] 本机 cert.pem 不存在，隧道步骤将无法创建命名隧道")

    print(f"\n=== 推送完成: {_count} 个文件, 合计 {_bytes/1024/1024:.2f} MB ===")

    # 远端结构校验
    print("\n=== 远端目录校验 ===")
    for cmd in [
        f"ls -la {RROOT}",
        f"ls -la {RROOT}/backend/app",
        f"ls -la {RROOT}/模型",
        f"ls -la {RROOT}/deploy/jetson",
        "ls -la /tmp/lab-frontend-dist | head",
        "ls -la /home/mic-711on/.cloudflared",
    ]:
        _, o, e = c.exec_command(cmd)
        print(f"\n$ {cmd}\n{o.read().decode(errors='replace').strip()}")

    sftp.close()
    c.close()


if __name__ == "__main__":
    main()
