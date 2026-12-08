"""
PLC TCP代理服务
让RK3588通过电脑中继连接PLC

架构:
RK3588 (192.168.10.113) → 电脑 (192.168.10.107:10202) → PLC (192.168.10.20:102)
"""

import socket
import threading
import time

# 配置
PROXY_HOST = "0.0.0.0"      # 监听所有网卡
PROXY_PORT = 10202          # 代理端口（避免需要管理员权限）
PLC_HOST = "192.168.10.30"  # PLC IP
PLC_PORT = 102              # PLC S7协议端口

def forward(src, dst, direction):
    """转发数据"""
    try:
        while True:
            data = src.recv(4096)
            if not data:
                break
            dst.send(data)
    except Exception as e:
        pass
    finally:
        try:
            src.close()
            dst.close()
        except:
            pass

def handle_client(client_socket, client_addr):
    """处理客户端连接"""
    print(f"[{time.strftime('%H:%M:%S')}] 新连接: {client_addr}")
    
    # 连接PLC
    plc_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    plc_socket.settimeout(5)
    
    try:
        plc_socket.connect((PLC_HOST, PLC_PORT))
        print(f"[{time.strftime('%H:%M:%S')}] 已连接到PLC: {PLC_HOST}:{PLC_PORT}")
    except Exception as e:
        print(f"[{time.strftime('%H:%M:%S')}] 连接PLC失败: {e}")
        client_socket.close()
        return
    
    # 双向转发
    client_to_plc = threading.Thread(target=forward, args=(client_socket, plc_socket, "C→P"))
    plc_to_client = threading.Thread(target=forward, args=(plc_socket, client_socket, "P→C"))
    
    client_to_plc.daemon = True
    plc_to_client.daemon = True
    
    client_to_plc.start()
    plc_to_client.start()
    
    client_to_plc.join()
    plc_to_client.join()
    
    print(f"[{time.strftime('%H:%M:%S')}] 连接关闭: {client_addr}")

def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        server.bind((PROXY_HOST, PROXY_PORT))
        server.listen(5)
        print("=" * 60)
        print("PLC TCP代理服务已启动")
        print("=" * 60)
        print(f"代理地址: 192.168.10.107:{PROXY_PORT}")
        print(f"转发目标: {PLC_HOST}:{PLC_PORT}")
        print("-" * 60)
        print("RK3588配置:")
        print(f"  PLC_IP = '192.168.10.107'")
        print(f"  PLC_PORT = {PROXY_PORT}")
        print("-" * 60)
        print("等待连接... (Ctrl+C 停止)")
        print("=" * 60)
        
        while True:
            client_socket, client_addr = server.accept()
            handler = threading.Thread(target=handle_client, args=(client_socket, client_addr))
            handler.daemon = True
            handler.start()
            
    except KeyboardInterrupt:
        print("\n代理服务已停止")
    except Exception as e:
        print(f"错误: {e}")
    finally:
        server.close()

if __name__ == "__main__":
    main()
