"""
S7协议HTTP代理服务 - 简化版
电脑作为中继，RK3588通过HTTP请求访问PLC

使用Python内置http.server，无需额外依赖
"""

import json
import socket
from http.server import HTTPServer, BaseHTTPRequestHandler
import snap7


def get_local_ips():
    """获取本机所有IP地址"""
    ips = []
    try:
        hostname = socket.gethostname()
        # 获取所有网络接口的IP
        for info in socket.getaddrinfo(hostname, None):
            ip = info[4][0]
            if ip not in ips and not ip.startswith('127.') and not ip.startswith('169.254.'):
                ips.append(ip)
    except Exception:
        pass
    return ips

# PLC配置
PLC_IP = "192.168.10.30"
DB_NUMBER = 16

# 告警类型对应的偏移量 (字节偏移)
ALARM_OFFSETS = {
    # 危险行为告警
    1: 0,   # 火焰 → DBW0 (偏移0)
    2: 2,   # 跌倒 → DBW2 (偏移2)
    3: 4,   # 吸烟 → DBW4 (偏移4)
    4: 6,   # 安全着装 → DBW6
    5: 8,   # 工具未归位 → DBW8 (独立地址，避免冲突)
}

class PLCProxyHandler(BaseHTTPRequestHandler):
    """PLC代理请求处理器"""
    
    def do_GET(self):
        """处理GET请求"""
        if self.path == '/plc/status':
            self.handle_status()
        else:
            self.send_error(404, 'Not Found')
    
    def do_POST(self):
        """处理POST请求"""
        if self.path == '/plc/alarm':
            self.handle_alarm()
        else:
            self.send_error(404, 'Not Found')
    
    def handle_status(self):
        """获取PLC状态"""
        try:
            plc = snap7.client.Client()
            plc.connect(PLC_IP, 0, 1)
            connected = plc.get_connected()
            if connected:
                plc.disconnect()
            
            self.send_json({
                'success': True,
                'connected': connected,
                'plc_ip': PLC_IP
            })
        except Exception as e:
            self.send_json({'success': False, 'error': str(e)})
    
    def handle_alarm(self):
        """发送告警到PLC"""
        try:
            # 读取请求体
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length)
            data = json.loads(body.decode('utf-8'))
            
            alarm_type = data.get('alarm_type', 0)  # 1=火焰, 2=跌倒, 3=吸烟...
            alarm_value = data.get('alarm_value', 1)  # 1=触发, 0=停止
            
            # 获取偏移量
            offset = ALARM_OFFSETS.get(alarm_type, 0)
            
            # 连接PLC
            plc = snap7.client.Client()
            plc.connect(PLC_IP, 0, 1)
            
            if not plc.get_connected():
                self.send_json({'success': False, 'error': 'PLC连接失败'})
                return
            
            # 写入对应偏移量 (1=触发报警, 0=停止报警)
            write_data = alarm_value.to_bytes(2, byteorder='big', signed=False)
            print(f'[PLC] 写入 DB{DB_NUMBER}.DBW{offset} = {alarm_value}, 数据: {write_data.hex()}')
            plc.db_write(DB_NUMBER, offset, write_data)
            
            # 读取确认
            result = plc.db_read(DB_NUMBER, offset, 2)
            read_value = int.from_bytes(result, byteorder='big', signed=False)
            print(f'[PLC] 读回 DB{DB_NUMBER}.DBW{offset} = {read_value}, 数据: {result.hex()}')
            
            plc.disconnect()
            
            self.send_json({
                'success': True,
                'alarm_type': alarm_type,
                'alarm_value': alarm_value,
                'offset': offset,
                'confirmed_value': read_value
            })
            
        except Exception as e:
            self.send_json({'success': False, 'error': str(e)})
    
    def send_json(self, data):
        """发送JSON响应"""
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
    
    def log_message(self, format, *args):
        """自定义日志格式"""
        print(f"[{self.log_date_time_string()}] {args[0]}")

def main():
    HOST = '0.0.0.0'
    PORT = 5000
    
    # 获取本机所有IP地址
    local_ips = get_local_ips()
    
    print("=" * 60)
    print("S7协议HTTP代理服务 (智能IP版)")
    print("=" * 60)
    
    # 显示所有可用IP
    if local_ips:
        print("本机可用IP地址:")
        for ip in local_ips:
            print(f"  → http://{ip}:{PORT}")
    else:
        print(f"服务地址: http://0.0.0.0:{PORT}")
    
    print(f"PLC地址: {PLC_IP}:102")
    print(f"DB块: DB{DB_NUMBER}")
    print("-" * 60)
    print("API接口:")
    print("  GET  /plc/status - 获取PLC状态")
    print("  POST /plc/alarm  - 发送告警")
    print("-" * 60)
    
    # 显示RK3588调用示例（使用第一个非WSL IP）
    example_ip = None
    for ip in local_ips:
        if not ip.startswith('172.'):  # 排除WSL IP
            example_ip = ip
            break
    if not example_ip and local_ips:
        example_ip = local_ips[0]
    
    if example_ip:
        print(f"RK3588调用示例 (使用 {example_ip}):")
        print(f"  curl -X POST http://{example_ip}:{PORT}/plc/alarm \\")
        print("       -H 'Content-Type: application/json' \\")
        print("       -d '{\"alarm_type\": 1, \"alarm_value\": 1}'")
    print("-" * 60)
    print("提示: RK3588已配置自动发现，无需手动修改IP")
    print("=" * 60)
    print("等待请求... (Ctrl+C 停止)")
    print()
    
    server = HTTPServer((HOST, PORT), PLCProxyHandler)
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
        server.shutdown()

if __name__ == '__main__':
    main()
