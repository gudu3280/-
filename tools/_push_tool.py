"""聚焦推送 tool_detection.py 性能修复(1080p不缩放+质量90 -> 960x540+质量72)
推送 -> 板端 py_compile 校验 -> grep 确认新常量。语法错立即中止(不重启)。
重启后端请另行运行 deploy/jetson/_restart_backend.sh (规避MJPEG长连接挂起)。
"""
import os
from _push import connect, put_file, REPO, RROOT


def main():
    c, sftp = connect()

    local_rel = "backend/app/routers/tool_detection.py"
    remote_rel = "/backend/app/routers/tool_detection.py"
    print("=== 1) 推送 tool_detection.py ===")
    lp = os.path.join(REPO, *local_rel.split("/"))
    rp = RROOT + remote_rel
    put_file(sftp, lp, rp)
    print(f"  pushed {local_rel} -> {rp} ({os.path.getsize(lp)} B)")

    print("\n=== 2) 板端 py_compile 校验 ===")
    _, o, e = c.exec_command(
        f"cd {RROOT}/backend && ./venv/bin/python -m py_compile "
        f"app/routers/tool_detection.py && echo PYCOMPILE_OK || echo PYCOMPILE_FAIL")
    out = o.read().decode(errors="replace").strip()
    err = e.read().decode(errors="replace").strip()
    print(out)
    if err:
        print("STDERR:", err)

    if "PYCOMPILE_OK" not in out:
        sftp.close(); c.close()
        print("\nABORT(语法错误, 未推送成功, 请勿重启)")
        return

    print("\n=== 3) 确认新常量已落盘(应为 960 / 72) ===")
    _, o, e = c.exec_command(
        f"grep -nE 'TOOL_DISPLAY_WIDTH =|TOOL_JPEG_QUALITY =' "
        f"{RROOT}/backend/app/routers/tool_detection.py")
    print(o.read().decode(errors="replace").strip())

    sftp.close()
    c.close()
    print("\nPUSH_TOOL_DONE (下一步: 运行 _restart_backend.sh 重启生效)")


if __name__ == "__main__":
    main()
