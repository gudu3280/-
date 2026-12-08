"""RK3588 实验室安全检测板 - IP发现工具 (TCP扫描版)
用法: python find_board.py [子网]
例:   python find_board.py                  # 自动检测子网
      python find_board.py 192.168.10       # 指定子网
      python find_board.py 192.168.1        # 另一个子网
"""
import socket
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BOARD_PORT = 8000
SCAN_TIMEOUT = 1.5  # 每个IP的连接超时

def get_local_subnet():
    """自动检测本机所在子网"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
        parts = local_ip.split('.')
        return f"{parts[0]}.{parts[1]}.{parts[2]}"
    except:
        return "192.168.10"

def check_ip(ip):
    """检查IP是否运行了后端服务"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(SCAN_TIMEOUT)
        result = sock.connect_ex((ip, BOARD_PORT))
        sock.close()
        if result == 0:
            # 端口开放，尝试获取信息
            try:
                url = f"http://{ip}:{BOARD_PORT}/api/camera/list"
                req = urllib.request.Request(url)
                with urllib.request.urlopen(req, timeout=2) as resp:
                    if resp.status == 200:
                        return {"ip": ip, "port": BOARD_PORT, "verified": True}
            except:
                return {"ip": ip, "port": BOARD_PORT, "verified": False}
    except:
        pass
    return None

def find_board(subnet=None):
    """扫描子网，找到开发板"""
    if not subnet:
        subnet = get_local_subnet()
    
    print(f"扫描子网 {subnet}.0/24 (端口 {BOARD_PORT})...")
    print("=" * 50)
    
    boards = []
    start_time = time.time()
    
    ips = [f"{subnet}.{i}" for i in range(1, 255)]
    
    with ThreadPoolExecutor(max_workers=50) as executor:
        futures = {executor.submit(check_ip, ip): ip for ip in ips}
        done_count = 0
        for future in as_completed(futures):
            done_count += 1
            result = future.result()
            if result:
                boards.append(result)
                status = "已确认" if result["verified"] else "端口开放"
                print(f"  [{done_count}/254] 发现: {result['ip']}:{result['port']} ({status})")
    
    elapsed = time.time() - start_time
    print(f"\n扫描完成，耗时 {elapsed:.1f}秒")
    
    # 过滤出已确认的板子
    verified = [b for b in boards if b["verified"]]
    
    if verified:
        print(f"\n找到 {len(verified)} 个检测板:")
        for b in verified:
            ip = b["ip"]
            print(f"\n  IP: {ip}:{b['port']}")
            print(f"  SSH:    ssh orangepi@{ip}")
            print(f"  后端:   http://{ip}:{b['port']}")
            print(f"  前端:   http://{ip}:{b['port']}/camera")
        return verified
    elif boards:
        print(f"\n发现 {len(boards)} 个开放端口的主机（未确认是否为检测板）:")
        for b in boards:
            print(f"  {b['ip']}:{b['port']}")
        return boards
    else:
        print(f"\n在 {subnet}.0/24 未发现检测板")
        return None


if __name__ == '__main__':
    subnet = sys.argv[1] if len(sys.argv) > 1 else None
    result = find_board(subnet)
    if not result:
        sys.exit(1)
