"""聚焦推送本次检测流水线优化: detector.py(向量化postprocess) + detection.py(发送限速)
推送后板端 py_compile 校验，语法错立即中止（不重启）。复用 _push.py 的连接/上传函数。
"""
import os
from _push import connect, put_file, REPO, RROOT


def main():
    c, sftp = connect()

    files = [
        ("backend/app/services/detector.py", "/backend/app/services/detector.py"),
        ("backend/app/routers/detection.py", "/backend/app/routers/detection.py"),
        ("backend/app/services/auto_detection.py", "/backend/app/services/auto_detection.py"),
    ]
    print("=== 1) 推送 detector.py + detection.py + auto_detection.py ===")
    for local_rel, remote_rel in files:
        lp = os.path.join(REPO, *local_rel.split("/"))
        rp = RROOT + remote_rel
        put_file(sftp, lp, rp)
        print(f"  pushed {local_rel} -> {rp} ({os.path.getsize(lp)} B)")

    print("\n=== 2) 板端 py_compile 校验 ===")
    _, o, e = c.exec_command(
        f"cd {RROOT}/backend && ./venv/bin/python -m py_compile "
        f"app/services/detector.py app/routers/detection.py app/services/auto_detection.py && echo PYCOMPILE_OK || echo PYCOMPILE_FAIL")
    out = o.read().decode(errors="replace").strip()
    err = e.read().decode(errors="replace").strip()
    print(out)
    if err:
        print("STDERR:", err)

    sftp.close()
    c.close()
    print("\nDONE" if "PYCOMPILE_OK" in out else "\nABORT(语法错误, 未重启)")


if __name__ == "__main__":
    main()
