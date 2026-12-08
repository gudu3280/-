"""聚焦推送前端构建产物: frontend/dist -> /tmp/lab-frontend-dist
只推前端，不碰后端/模型（后端用 _push_opt.py）。推送前清空远端目录避免陈旧 assets 累积。
复用 _push.py 的连接/上传函数。用法: python _push_dist.py
"""
import os
from _push import connect, put_dir, REPO


def main():
    dist = os.path.join(REPO, "frontend", "dist")
    if not os.path.isdir(dist) or not os.path.isfile(os.path.join(dist, "index.html")):
        print("[ABORT] frontend/dist 不存在或不完整，请先运行: cd frontend; npm run build")
        return

    c, sftp = connect()

    print("=== 1) 清空远端 /tmp/lab-frontend-dist ===")
    _, o, e = c.exec_command("rm -rf /tmp/lab-frontend-dist && mkdir -p /tmp/lab-frontend-dist && echo CLEARED")
    print("  " + o.read().decode(errors="replace").strip())

    print("\n=== 2) 推送 frontend/dist -> /tmp/lab-frontend-dist ===")
    put_dir(sftp, dist, "/tmp/lab-frontend-dist")

    print("\n=== 3) 远端校验 ===")
    _, o, e = c.exec_command(
        "ls -la /tmp/lab-frontend-dist/ /tmp/lab-frontend-dist/assets/ 2>/dev/null | head -30; "
        "echo '--- index.html 引用 ---'; "
        "grep -oE 'assets/[^\"]+\\.(js|css)' /tmp/lab-frontend-dist/index.html")
    print(o.read().decode(errors="replace").strip())

    sftp.close()
    c.close()
    print("\nDIST_PUSH_DONE")


if __name__ == "__main__":
    main()
