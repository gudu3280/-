"""可复用远程执行器（上传脚本→执行，规避 stdin 吞噬与 CRLF 问题）
用法: python _rexec.py <host> <user> <localscript.sh>
密钥免密登录；脚本以 UTF-8/LF 上传到远端 /tmp 后用 bash 执行。
"""
import sys
import os
import paramiko

# Windows 控制台默认 GBK，无法编码脚本输出里的 ✓/✗ 等字符 → 强制 UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

KEY = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")


def main():
    host, user, script = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(script, "r", encoding="utf-8", newline="") as f:
        body = f.read().replace("\r\n", "\n").replace("\r", "\n")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, username=user, key_filename=KEY, timeout=15,
              look_for_keys=False, allow_agent=False)

    remote = "/tmp/_rexec_" + os.path.basename(script)
    sftp = c.open_sftp()
    with sftp.file(remote, "w") as rf:
        rf.write(body)
    sftp.chmod(remote, 0o755)
    sftp.close()

    _, stdout, stderr = c.exec_command(f"bash {remote}", timeout=3600, get_pty=False)
    out = stdout.read().decode(errors="replace")
    err = stderr.read().decode(errors="replace")
    rc = stdout.channel.recv_exit_status()
    sys.stdout.write(out)
    if err.strip():
        sys.stdout.write("\n--- STDERR ---\n" + err)
    print(f"\n[exit={rc}]")
    c.close()
    sys.exit(rc)


if __name__ == "__main__":
    main()
