"""通用单文件推送器：把本地任意文件推到板端指定路径。

用法: python tools/_push_file.py <local_path> <remote_path>
示例: python tools/_push_file.py 模型/yolov26_best.onnx /tmp/bench_candidate.onnx

复用 _push.py 的连接与推送逻辑（同目录 import），推送后校验远端大小与本地一致。
典型用途：把候选模型/临时文件推到 /tmp 做验证，不触碰生产路径。
"""
import os
import sys

from _push import connect, put_file


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    local, remote = sys.argv[1], sys.argv[2]

    if not os.path.isfile(local):
        print(f"[ABORT] 本地文件不存在: {local}")
        sys.exit(2)

    local_size = os.path.getsize(local)
    print(f"=== 推送 {local} ({local_size / 1024 / 1024:.2f} MB) -> {remote} ===")

    c, sftp = connect()
    try:
        put_file(sftp, local, remote)
        st = sftp.stat(remote)
        if st.st_size != local_size:
            print(f"[FAIL] 远端大小 {st.st_size} != 本地 {local_size}")
            sys.exit(3)
        print(f"\n远端校验通过: {remote} size={st.st_size}")
    finally:
        sftp.close()
        c.close()
    print("=== PUSH_FILE_OK ===")


if __name__ == "__main__":
    main()
