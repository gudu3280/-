"""快检: 板子连通性 + 当前 onnxruntime 状态 + GPU 节点存在性"""
import os
import paramiko

KEY = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")
HOST = "192.168.10.36"
USER = "mic-711on"
VENV = "/home/mic-711on/shi_yan_shi_an_qun1/backend/venv"

CMDS = [
    ("uname", "uname -a"),
    ("ort_now", f"{VENV}/bin/python -c \"import onnxruntime as o; print(o.__version__, o.get_available_providers())\" 2>&1 || echo NO_ORT"),
    ("gpu_devfreq", "ls -d /sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b 2>/dev/null || echo NO_GPU_NODE"),
    ("cuda_lib", "ls /usr/local/cuda/lib64/libcudart.so* 2>/dev/null | head -1 || echo NO_CUDART"),
    ("cudnn_lib", "ls /usr/lib/aarch64-linux-gnu/libcudnn.so* 2>/dev/null | head -1 || echo NO_CUDNN"),
    ("backend_svc", "systemctl is-active lab-safety-backend 2>/dev/null || echo NO_SVC"),
    ("github_reach", "curl -sI --max-time 15 -o /dev/null -w '%{http_code}' https://github.com/ 2>&1 || echo GH_FAIL"),
]


def main():
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, key_filename=KEY, timeout=15,
              look_for_keys=False, allow_agent=False)
    print(f"=== 已连接 {HOST} ===")
    for name, cmd in CMDS:
        _, o, e = c.exec_command(cmd, timeout=40)
        out = o.read().decode(errors="replace").strip()
        err = e.read().decode(errors="replace").strip()
        print(f"[{name}] {out or err}")
    c.close()


if __name__ == "__main__":
    main()
