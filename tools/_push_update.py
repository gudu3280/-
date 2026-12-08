"""定向推送本次 Jetson GPU 加速改动（复用 _push.py 的连接/上传函数）
推送清单:
  backend/app/routers/system.py
  backend/app/services/detector.py
  deploy/jetson/jetson_system_optimize.sh   (+x)
  deploy/jetson/install_onnxruntime_gpu.sh  (+x)
  frontend/dist -> /tmp/lab-frontend-dist   (先清空远端旧文件)
"""
import os
from _push import connect, put_file, put_dir, REPO, RROOT


def main():
    c, sftp = connect()

    # 清空远端旧 dist（vite 哈希文件名会变，避免残留）
    _, o, _e = c.exec_command("rm -rf /tmp/lab-frontend-dist; mkdir -p /tmp/lab-frontend-dist; echo cleared")
    o.channel.recv_exit_status()
    print("=== 0) 已清空远端 /tmp/lab-frontend-dist ===")

    print("=== 1) 后端改动 system.py / detector.py ===")
    put_file(sftp, os.path.join(REPO, "backend", "app", "routers", "system.py"),
             RROOT + "/backend/app/routers/system.py")
    put_file(sftp, os.path.join(REPO, "backend", "app", "services", "detector.py"),
             RROOT + "/backend/app/services/detector.py")

    print("=== 2) 新脚本 jetson_system_optimize.sh / install_onnxruntime_gpu.sh ===")
    for name in ("jetson_system_optimize.sh", "install_onnxruntime_gpu.sh"):
        put_file(sftp, os.path.join(REPO, "deploy", "jetson", name),
                 RROOT + "/deploy/jetson/" + name)
        sftp.chmod(RROOT + "/deploy/jetson/" + name, 0o755)

    print("=== 3) 前端 dist -> /tmp/lab-frontend-dist ===")
    put_dir(sftp, os.path.join(REPO, "frontend", "dist"), "/tmp/lab-frontend-dist")

    # 校验后端 py 语法（板端 venv）
    print("\n=== 4) 板端 py_compile 校验后端改动 ===")
    _, o, e = c.exec_command(
        f"cd {RROOT}/backend && ./venv/bin/python -m py_compile "
        f"app/routers/system.py app/services/detector.py && echo PYCOMPILE_OK || echo PYCOMPILE_FAIL")
    print(o.read().decode(errors="replace").strip())
    err = e.read().decode(errors="replace").strip()
    if err:
        print("STDERR:", err)

    sftp.close()
    c.close()
    print("\nDONE")


if __name__ == "__main__":
    main()
