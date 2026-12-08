#!/bin/bash
# 止血: v13 补充路全局阈值 0.20 -> 0.60 (杀吸烟低置信误报), 然后验证报警停摆+寄存器回落
echo "== 当前运行时阈值 =="
curl -s localhost:8000/api/detection/thresholds
echo
echo "== PUT ensemble_tool_conf=0.6 =="
curl -s -X PUT localhost:8000/api/detection/thresholds \
  -H 'Content-Type: application/json' \
  -d '{"ensemble_tool_conf": 0.6}'
echo
echo "== 等待15秒观察 =="
sleep 15
echo "== alarms.log 最后3条时间戳 (应停在PUT之前) =="
tail -3 /home/mic-711on/shi_yan_shi_an_qun1/logs/alarms.log
date '+now: %F %T'
echo "== 寄存器现值 =="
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
