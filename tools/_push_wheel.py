"""把本地已下载的 onnxruntime-gpu wheel 推送到板子 /tmp（复用 _push 连接）"""
import os
from _push import connect

WHEEL_LOCAL = r"d:\python_project\shi_yan_shi_an_qun1\archive\wheels\onnxruntime_gpu-1.18.0-cp38-cp38-linux_aarch64.whl"
WHEEL_REMOTE = "/tmp/onnxruntime_gpu-1.18.0-cp38-cp38-linux_aarch64.whl"


def main():
    sz = os.path.getsize(WHEEL_LOCAL)
    print(f"本地 wheel: {WHEEL_LOCAL}  ({sz/1024/1024:.2f} MB)")
    c, sftp = connect()
    print(f"推送 -> {WHEEL_REMOTE} ...")
    sftp.put(WHEEL_LOCAL, WHEEL_REMOTE)
    st = sftp.stat(WHEEL_REMOTE)
    print(f"远端大小: {st.st_size} B  ({'OK' if st.st_size == sz else 'SIZE_MISMATCH!'})")
    # 校验远端确为 ZIP/PK 头
    _, o, _e = c.exec_command(f"head -c 2 {WHEEL_REMOTE} | grep -q PK && echo PK_OK || echo PK_BAD")
    print("远端文件头:", o.read().decode().strip())
    sftp.close()
    c.close()
    print("DONE")


if __name__ == "__main__":
    main()
