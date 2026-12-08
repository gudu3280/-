#!/bin/bash
# 板端→PLC Modbus 链路诊断: 连续5次读 D681 + 1次写0读回 (只写0, 安全)
cd /home/mic-711on/shi_yan_shi_an_qun1
./backend/venv/bin/python - <<'PY'
import socket, time
def txn(pdu):
    with socket.create_connection(('192.168.10.200', 502), timeout=2) as s:
        adu = (1).to_bytes(2,'big') + b'\x00\x00' + len(pdu).to_bytes(2,'big') + pdu
        s.sendall(adu)
        return s.recv(256)
def rd(reg):
    try:
        r = txn(bytes([1,3]) + reg.to_bytes(2,'big') + (1).to_bytes(2,'big'))
        return int.from_bytes(r[9:11],'big') if len(r)>=11 and r[7]==3 else f'bad:{r.hex()}'
    except Exception as e:
        return f'ERR:{e}'
def wr(reg, val):
    try:
        r = txn(bytes([1,6]) + reg.to_bytes(2,'big') + (val&0xFFFF).to_bytes(2,'big'))
        return len(r)>=12 and r[7]==6
    except Exception as e:
        return f'ERR:{e}'
for i in range(5):
    print(f'board read D681 #{i}:', rd(681)); time.sleep(0.5)
print('board write D681=0:', wr(681,0), 'readback:', rd(681))
PY
