"""
汇川H5U PLC 写入/读回验证脚本 (Modbus TCP 直写, 无第三方依赖)

验证 scripts 对应 PLC 用户变量表:
  D680 = 摄像头_吸烟检测_读取值
  D681 = 摄像头_着火检测_读取值
  D682 = 摄像头_工具归位_读取值

测试项:
  1. 读初始值
  2. 每个寄存器 写1→读回=1, 写0→读回=0 (写入/读回闭环)
  3. 防卡死翻转测试: D681 连续 1→0→1→0 四步, 每步读回必须等于目标值
  4. 冗余写跳过演示: 连续两次写同值, 第二次读回仍一致 (控制器层面写前读避冗余)

用法: python scripts/send_real_alarm.py [plc_ip]
"""
import socket
import sys
import time

PLC_IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.10.200"
PLC_PORT = 502
UNIT = 1

REGS = {
    "吸烟检测": 680,
    "着火检测": 681,
    "工具归位": 682,
}

_tid = 0


def _next_tid() -> int:
    global _tid
    _tid = (_tid + 1) & 0xFFFF
    return _tid


def _transact(pdu: bytes) -> bytes:
    """发送 Modbus TCP ADU 并返回响应 PDU 部分前的完整响应"""
    adu = _next_tid().to_bytes(2, 'big') + b'\x00\x00' + len(pdu).to_bytes(2, 'big') + pdu
    with socket.create_connection((PLC_IP, PLC_PORT), timeout=2) as s:
        s.sendall(adu)
        return s.recv(256)


def write_register(reg: int, value: int) -> bool:
    """FC06 写单个保持寄存器"""
    pdu = bytes([UNIT, 0x06]) + reg.to_bytes(2, 'big') + (value & 0xFFFF).to_bytes(2, 'big')
    resp = _transact(pdu)
    return len(resp) >= 12 and resp[7] == 0x06


def read_register(reg: int):
    """FC03 读单个保持寄存器, 失败返回 None"""
    pdu = bytes([UNIT, 0x03]) + reg.to_bytes(2, 'big') + (1).to_bytes(2, 'big')
    resp = _transact(pdu)
    if len(resp) >= 11 and resp[7] == 0x03:
        return int.from_bytes(resp[9:11], 'big')
    return None


def write_and_verify(reg: int, value: int) -> bool:
    """写 + 读回校验"""
    if not write_register(reg, value):
        print(f"  [FAIL] D{reg} 写{value} 失败(无有效响应)")
        return False
    back = read_register(reg)
    ok = back == value
    print(f"  [{'OK' if ok else 'FAIL'}] D{reg} 写={value} 读回={back}")
    return ok


def main():
    print("=" * 56)
    print(f"汇川H5U Modbus TCP 写入/读回验证  ->  {PLC_IP}:{PLC_PORT}")
    print("=" * 56)

    # 连通性
    try:
        initial = {name: read_register(reg) for name, reg in REGS.items()}
    except Exception as e:
        print(f"[FAIL] 连接失败: {e}")
        sys.exit(1)
    print("\n[1] 初始值:")
    for name, reg in REGS.items():
        print(f"  D{reg} {name} = {initial[name]}")

    print("\n[2] 写入/读回闭环 (1→0):")
    ok_all = True
    for name, reg in REGS.items():
        print(f"  -- {name} (D{reg})")
        ok_all &= write_and_verify(reg, 1)
        time.sleep(0.2)
        ok_all &= write_and_verify(reg, 0)
        time.sleep(0.2)

    print("\n[3] 防卡死翻转测试 (D681: 1→0→1→0):")
    reg = REGS["着火检测"]
    for step, v in enumerate([1, 0, 1, 0], 1):
        ok = write_and_verify(reg, v)
        ok_all &= ok
        if not ok:
            print(f"  [FAIL] 第{step}步翻转后读回不符 => 存在卡死风险!")
        time.sleep(0.2)

    print("\n[4] 冗余写演示 (D682 连续写0两次):")
    reg = REGS["工具归位"]
    ok_all &= write_and_verify(reg, 0)
    ok_all &= write_and_verify(reg, 0)

    # 报警寄存器空闲态=0: 测试结束统一归零, 避免残留 1 触发现场报警
    print("\n[5] 全部归零:")
    for name, reg in REGS.items():
        cur = read_register(reg)
        if cur != 0:
            ok_all &= write_and_verify(reg, 0)
        else:
            print(f"  - D{reg} 已=0, 跳过")

    print("\n" + "=" * 56)
    print("[OK] 全部通过: 写入/读回一致, 无卡死" if ok_all else "[FAIL] 存在失败项, 检查PLC连接与变量表地址")
    print("=" * 56)
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
