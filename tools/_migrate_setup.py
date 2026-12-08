"""迁移第1步：建立免密SSH + 探测目标板架构 + 拉取旧板权威配置蓝本
密码仅从环境变量读取(SSHPASS_TARGET / SSHPASS_OLD)，不落盘。
"""
import os
import paramiko

HOME = os.path.expanduser("~")
KEY = os.path.join(HOME, ".ssh", "id_ed25519")
PUBKEY = open(os.path.join(HOME, ".ssh", "id_ed25519.pub")).read().strip()

TARGET = ("192.168.10.36", "mic-711on", os.environ.get("SSHPASS_TARGET", ""))
OLD = ("192.168.10.38", "orangepi", os.environ.get("SSHPASS_OLD", ""))


def connect_pw(host, user, pw):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, username=user, password=pw, timeout=12,
              look_for_keys=False, allow_agent=False)
    return c


def connect_key(host, user):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, username=user, key_filename=KEY, timeout=12,
              look_for_keys=False, allow_agent=False)
    return c


def run(c, cmd, timeout=40):
    _, out, err = c.exec_command(cmd, timeout=timeout)
    return out.read().decode(errors="replace"), err.read().decode(errors="replace")


def install_key(host, user, pw):
    print(f"\n=== 安装公钥到 {user}@{host} ===")
    try:
        c = connect_pw(host, user, pw)
    except Exception as e:
        print(f"[FAIL] 密码登录失败: {e}")
        return False
    cmd = (
        "mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys && "
        f"(grep -qxF '{PUBKEY}' ~/.ssh/authorized_keys || echo '{PUBKEY}' >> ~/.ssh/authorized_keys) && "
        "chmod 600 ~/.ssh/authorized_keys && echo INSTALL_OK"
    )
    o, e = run(c, cmd)
    c.close()
    print(o.strip() or e.strip())
    # 验证免密
    try:
        c2 = connect_key(host, user)
        o2, _ = run(c2, "echo KEYAUTH_OK && whoami && hostname")
        c2.close()
        print("[验证免密]", o2.strip().replace("\n", " | "))
        return "KEYAUTH_OK" in o2
    except Exception as ex:
        print(f"[FAIL] 免密验证失败: {ex}")
        return False


def detect_target():
    print("\n\n########## 目标板架构探测 (192.168.10.36) ##########")
    c = connect_key(TARGET[0], TARGET[1])
    probes = [
        ("CPU架构 uname -m", "uname -m"),
        ("内核 uname -a", "uname -a"),
        ("设备型号 device-tree", "cat /proc/device-tree/model 2>/dev/null; echo"),
        ("OS版本", "cat /etc/os-release | grep -E '^(PRETTY_NAME|VERSION)=' "),
        ("RKNN运行时", "ls -la /usr/lib/librknnrt.so /usr/lib/*/librknnrt.so 2>/dev/null; echo done"),
        ("CPU核数", "nproc"),
        ("内存", "free -h"),
        ("磁盘/", "df -h /"),
        ("Python3", "python3 --version 2>&1; which python3"),
        ("pip/venv", "python3 -m venv --help >/dev/null 2>&1 && echo venv_ok || echo venv_missing"),
        ("已装服务", "for s in nginx influxdb cloudflared; do echo -n \"$s:\"; (command -v $s || echo none); done"),
        ("CPU信息", "grep -m1 'model name' /proc/cpuinfo 2>/dev/null; lscpu 2>/dev/null | grep -E 'Architecture|Model name|Vendor' "),
    ]
    for label, cmd in probes:
        o, e = run(c, cmd)
        print(f"\n--- {label} ---")
        print((o.strip() or e.strip()))
    c.close()


def pull_old_configs():
    print("\n\n########## 旧板权威配置蓝本 (192.168.10.38) ##########")
    c = connect_key(OLD[0], OLD[1])
    sections = [
        ("nginx sites-enabled", "for f in /etc/nginx/sites-enabled/*; do echo \"===== $f =====\"; cat \"$f\" 2>/dev/null; done"),
        ("nginx conf.d", "for f in /etc/nginx/conf.d/*.conf; do echo \"===== $f =====\"; cat \"$f\" 2>/dev/null; done"),
        ("lab-safety-backend.service", "cat /etc/systemd/system/lab-safety-backend.service 2>/dev/null"),
        ("cloudflared-lab.service(板上)", "cat /etc/systemd/system/cloudflared-lab.service 2>/dev/null"),
        ("cloudflared config.yml(板上)", "cat /etc/cloudflared/config.yml 2>/dev/null"),
        ("后端代码目录", "ls -la /home/orangepi/Desktop/shi_yan_shi_an_qun1/ 2>/dev/null"),
        ("venv位置探测", "ls -d /home/orangepi/Desktop/shi_yan_shi_an_qun1/backend/venv 2>/dev/null; ls -d /home/orangepi/venv* 2>/dev/null; echo done"),
        ("前端dist(nginx root)", "ls -la /var/www/ 2>/dev/null; ls -la /home/orangepi/Desktop/shi_yan_shi_an_qun1/frontend/dist 2>/dev/null | head -5"),
        ("influx版本", "influx --version 2>&1; dpkg -l | grep influxdb 2>/dev/null"),
        ("cloudflared隧道列表", "cloudflared tunnel list 2>/dev/null | head -20"),
    ]
    for label, cmd in sections:
        o, e = run(c, cmd)
        print(f"\n===== {label} =====")
        print((o.strip() or e.strip()))
    c.close()


if __name__ == "__main__":
    ok_t = install_key(*TARGET)
    ok_o = install_key(*OLD)
    if ok_t:
        detect_target()
    else:
        print("\n[SKIP] 目标板免密未建立，跳过探测")
    if ok_o:
        pull_old_configs()
    else:
        print("\n[SKIP] 旧板免密未建立，跳过配置拉取")
    print("\n\n### STEP1 DONE ###")
