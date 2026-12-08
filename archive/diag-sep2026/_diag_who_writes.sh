#!/bin/bash
# 排查"无检测却写1": 进程清单 + 报警落盘日志(实时flush, 时间戳可信) + 寄存器现值
echo "== backend 相关进程 =="
ps -eo pid,ppid,etime,cmd | grep -E "uvicorn|app\.main|lab.safety" | grep -v grep
echo "-- systemctl MainPID --"
systemctl show lab-safety-backend -p MainPID
echo
echo "== alarms.log 最近25条 (真实报警事件时间线) =="
tail -25 /home/mic-711on/shi_yan_shi_an_qun1/logs/alarms.log 2>/dev/null || echo "(无日志文件)"
echo
echo "== 板端读寄存器现值 =="
cd /home/mic-711on/shi_yan_shi_an_qun1
./backend/venv/bin/python - <<'PY'
import socket
def rd(reg):
    with socket.create_connection(('192.168.10.200', 502), timeout=2) as s:
        pdu = bytes([1,3]) + reg.to_bytes(2,'big') + (1).to_bytes(2,'big')
        s.sendall((1).to_bytes(2,'big')+b'\x00\x00'+len(pdu).to_bytes(2,'big')+pdu)
        r = s.recv(256)
        return int.from_bytes(r[9:11],'big') if len(r)>=11 and r[7]==3 else f'bad:{r.hex()}'
print('D680/D681/D682 =', rd(680), rd(681), rd(682))
PY
