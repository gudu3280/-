"""一次性为目标板配置 NOPASSWD sudo（满足免密执行）。
sudo 密码从环境变量 SUDO_PW 读取，不硬编码、不落盘。
"""
import os
import sys
import paramiko

KEY = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")
HOST = "192.168.10.36"
USER = "mic-711on"


def main():
    pw = os.environ.get("SUDO_PW", "")
    if not pw:
        print("[ERR] 需要环境变量 SUDO_PW")
        sys.exit(1)
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, key_filename=KEY, timeout=15,
              look_for_keys=False, allow_agent=False)
    line = f"{USER} ALL=(ALL) NOPASSWD:ALL"
    cmd = (
        f"echo '{pw}' | sudo -S bash -c \""
        f"echo '{line}' > /etc/sudoers.d/{USER} && "
        f"chmod 440 /etc/sudoers.d/{USER} && "
        f"visudo -cf /etc/sudoers.d/{USER}\" ; "
        f"sudo -n true 2>/dev/null && echo NOPASSWD_SUDO_OK || echo NOPASSWD_SUDO_FAIL"
    )
    _, out, err = c.exec_command(cmd, timeout=30)
    o = out.read().decode(errors="replace")
    e = err.read().decode(errors="replace")
    print(o.strip())
    if e.strip():
        print("[stderr]", e.strip())
    c.close()


if __name__ == "__main__":
    main()
