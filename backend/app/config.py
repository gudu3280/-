"""配置管理模块"""
import os
from pathlib import Path
import yaml

# 项目根目录 (backend的上级目录)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# 模型配置
# YOLO26n（11类，由 模型/yolo26n_11cls2/weights/yolo26n_best.pt 导出，opset13/静态batch/FP32）
# 类别名与顺序与 yolov26s 完全一致，故 labels.yaml / CLASS_THRESHOLDS / PLC映射 / 前端均无需改动
# 板端 Jetson Orin Nano 实测 CUDA EP 单帧 33.8ms(29.6fps)，为 yolov26s 60.6ms 的 0.56x
# 回退：把下行改回 "yolov26s_best.onnx" 即可（该权重仍保留在板端 模型/ 目录）
MODEL_PATH = BASE_DIR / "模型" / "yolov26n_best.onnx"  # 主路640: 已知类置信度与速度最优(安全帽0.617/跌倒0.751@640 vs 0.078/0.473@1280, 1280在≤640源上反噬已知类); 远距离小目标由 ENSEMBLE_HIRES 1280 补充路负责
LABELS_PATH = BASE_DIR / "labels.yaml"

# 加载标签配置
def load_labels_config():
    with open(LABELS_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

LABELS_CONFIG = load_labels_config()

# 检测类别映射
CLASS_NAMES = LABELS_CONFIG.get('names', {})
CLASS_NAMES_ZH = LABELS_CONFIG.get('names_zh', {})
DANGER_CLASSES = LABELS_CONFIG.get('danger_classes', [])
TOOL_CLASSES = LABELS_CONFIG.get('tool_classes', [])
SAFETY_EQUIPMENT = LABELS_CONFIG.get('safety_equipment', [])
VIOLATION_CLASSES = LABELS_CONFIG.get('violation_classes', [])

# 模型参数
MODEL_INPUT_SIZE = 640  # 必须与 MODEL_PATH 的导出尺寸严格一致(静态ONNX)，二者同改; 板端640约33.8ms/帧
CONFIDENCE_THRESHOLD = 0.5
NMS_THRESHOLD = 0.45

# ---- 双模型 ensemble：v26(11类)跑安全类 + v13(9类)补工具类，两者兼得不丢类 ----
# v13 类别序: 0 flame,1 flipflop,2 safetyhelmet,3 multimeter,4 longnosepliers,
#             5 screwdriver,6 wirestripper,7 fallen,8 smoking  (缺 head/smoke, 故安全类仍由 v26 提供)
# 仅取 v13 的补充类(4 工具 + 拖鞋 + 吸烟)映射回 v26 的 11 类索引后与 v26 结果跨模型 NMS 融合。
ENSEMBLE_TOOL_ENABLED = True
ENSEMBLE_TOOL_MODEL_PATH = BASE_DIR / "模型" / "yolov13n_best.onnx"
ENSEMBLE_TOOL_CONF = 0.20   # v13 工具类阈值默认值(俯拍直立万用表 v13 原始分~0.246); 运行时可调: 前端保存后由 services/runtime_thresholds.py 接管(backend/data/thresholds.json)
ENSEMBLE_TOOL_SMOKING_CONF = 0.35  # v13 路 smoking 独立门(不随运行时 tool_conf): 用户实测 0.50 门杀掉真烟(俯拍真烟也是小目标, 分数落在低段)——回 0.35 放出真烟; 物品误报由 FP-Gate 空间关联门兜底(真烟在嘴边/head附近, 白色物品/窗帘远离人头)
ENSEMBLE_TOOL_SCREWDRIVER_CONF = 0.45  # v13 路 screwdriver(v13 cid 5) 独立门: 桌上长条物(笔/线缆) 0.27~0.41 误检密集, 抬门压制; 万用表(0.246, cid 3)等其余工具不受影响
ENSEMBLE_TOOL_STRIDE = 8    # 每 N 帧跑一次 v13(工具为静态物体), 其余帧复用缓存; 板端 v13 单次~106ms, stride=8 使均值≈47ms(≥20fps)
V13_TOOL_TO_V26 = {1: 1, 3: 2, 4: 3, 5: 4, 6: 7, 8: 6}  # v13 flipflop/multimeter/longnosepliers/screwdriver/wirestripper/smoking -> v26 class_id (拖鞋/吸烟亦由 v13 补充: 吸烟近景 v26=0.491 卡阈值漏检, v13=0.844)

# ---- 高分补充: 1280 同权重模型每 N 帧跑一次与 640 主路融合, 兼顾远距离小目标召回与已知类置信度/帧率 ----
# 背景: 纯1280在≤640源上已知类置信度崩塌(安全帽0.617→0.078/跌倒0.751→0.473)致安全类漏检; 纯640则2K远距离小目标召回不足
ENSEMBLE_HIRES_ENABLED = True
ENSEMBLE_HIRES_MODEL_PATH = BASE_DIR / "模型" / "yolov26n_best_1280.onnx"
ENSEMBLE_HIRES_STRIDE = 8    # 板端1280单次~150ms, stride=8 摊~18.75ms/帧; 主640+v13+高分合计≈66ms(≈15fps, 达摄像头硬件上限)
ENSEMBLE_HIRES_CONF_SCALE = 0.70  # 高分路独立阈值缩放: 同权重在1280输入上远距离小目标置信度结构性偏低, 复用主路阈值会团灭远距离检出; 0.55上线后实测边缘截断人体误报fall 0.28~0.31密集(danger类绕过平滑直接报警), 升至0.70(头部门0.35, 远距头0.47仍保留)
ENSEMBLE_HIRES_FALL_SCALE = 0.70  # fall 专用门(0.5×0.7=0.35): FP-Gate 几何门上线后可安全放宽——竖直姿态混淆误报由宽高比门拦截, 0.35~0.45 段远距离真跌倒召回放出; 若 FP-Gate 关闭(改log/off)需同步回 0.90
ENSEMBLE_HIRES_MIN_AREA = 200     # 高分路面积门(原图坐标系, ≈14×14px): 远距离目标映射回原图仅20~27px, 会被主路 MIN_BBOX_AREA=800(28×28) 过滤, 分路放行; 主路保持800去噪不变

# 按类别的置信度阈值（覆盖默认值）
# 工具类/拖鞋降至 0.35-0.40 提召回(配合 ensemble: v13 补充线另以 ENSEMBLE_TOOL_CONF=0.20 独立门控)；
# 尖嘴钳/剥线钳互混pair在工具档内取较高 0.40；单帧闪现误检由 TEMPORAL_SMOOTHING_FRAMES=3 抑制
# 安全类(火焰/跌倒/吸烟/烟雾/头部/安全帽)保持 0.50 不降，烟雾保持火灾预警灵敏度
# ⚠️ class_id 按 YOLO26（n/s 同序）的 11 类顺序（见 labels.yaml），与旧 yolov13n 的 9 类不通用
# ⚠️ 前端 CameraMonitor 滑块默认值 DEFAULT_CLASS_THRESHOLDS 须与本表同步
# ⚠️ 本表仅作默认值: 运行时可经前端"保存为全局阈值"/PUT /api/detection/thresholds 在线调整,
#    持久化到 backend/data/thresholds.json, 报警/统计/PLC/WS回落链路读 services/runtime_thresholds.py
# class_id: threshold
CLASS_THRESHOLDS = {
    0: 0.50,   # flame - 火焰，安全类保持高检出
    1: 0.35,   # flipflop - 拖鞋，调低提召回
    2: 0.35,   # multimeter - 万用表，调低提召回
    3: 0.40,   # longnosepliers - 尖嘴钳，调低但与剥线钳互混取较高档
    4: 0.35,   # screwdriver - 螺丝刀，调低提召回
    5: 0.50,   # fall - 跌倒（旧模型类名 fallen），安全类保持
    6: 0.50,   # smoking - 吸烟，安全类保持(v13 补充已提供高召回)
    7: 0.40,   # wirestripper - 剥线钳，调低但与尖嘴钳互混取较高档
    8: 0.50,   # smoke - 烟雾，火灾预警灵敏度保持 0.5
    9: 0.50,   # head - 头部，仅画框显示不参与报警
    10: 0.50,  # helmet - 安全帽（旧模型类名 safetyhelmet）
}

# 最小检测框面积（像素），过滤掉噪声产生的微小检测框
MIN_BBOX_AREA = 800  # 约 28x28 像素

# 时序平滑：要求连续 N 帧检测到才确认（减少单帧闪现误检）
TEMPORAL_SMOOTHING_FRAMES = 3

# ---- FP-Gate: fall 几何误报门(姿态混淆治理) ----
# 背景: 实测站立者被判 fall 0.72 / 坐姿 fall 0.5~0.82 刷屏(danger 类绕过时序平滑直接报警+联动PLC);
# 真倒地 bbox 天然横躺(宽/高 1.5~3.0), 站/坐/弯腰竖直框(<1)为姿态混淆, 用几何先验区分而非阈值
FP_GATE_MODE = "on"         # on=拦截 / log=仅记录不杀(观察误杀) / off=关闭
FP_GATE_FALL_AR = 1.2       # fall bbox 宽高比门
FP_GATE_FALL_CONF_HIGH = 0.85  # 超高置信度豁免线(极端姿态真跌倒兑底)
FP_GATE_SMOKING_CONF_HIGH = 0.60  # smoking 高分独行豁免线: 无关联 head 时 conf≥此值仍放行(head漏检兑底)
FP_GATE_HEAD_DIST_RATIO = 3.0  # smoking-head 空间关联半径 = head 高度 × 此值

# 报警配置
ALARM_SOUND_ENABLED = True
ALARM_LOG_PATH = BASE_DIR / "logs" / "alarms.log"

# 服务器配置
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000

# 摄像头配置
CAMERA_TIMEOUT = 10
FRAME_SKIP = 1  # 每帧都推理，实时响应

# PLC配置 (汇川H5U, Modbus TCP 直写, 与板子同子网, 无需PC代理)
PLC_ENABLED = True                      # PLC通信总开关
PLC_MODBUS_IP = "192.168.10.200"        # 汇川H5U设备地址
PLC_MODBUS_PORT = 502                   # Modbus TCP 标准端口
PLC_MODBUS_UNIT = 1                     # Modbus 单元标识
# 寄存器映射 (PLC用户变量表): D680=摄像头_吸烟检测_读取值, D681=摄像头_着火检测_读取值, D682=摄像头_工具归位_读取值
PLC_REG_SMOKING = 680
PLC_REG_FIRE = 681        # flame/smoke 共用火灾信号
PLC_REG_TOOL_BACK = 682   # 工具归位(在区域内)=1 触发报警, 离开=0 (与危险信号完全解耦)
# 信号防抖: 新状态连续 N 个检测周期才确认翻转, 抑制单帧噪声误发
PLC_DEBOUNCE_ON_FRAMES = 3    # 0→1 确认帧数
PLC_DEBOUNCE_OFF_FRAMES = 2   # 1→0 确认帧数(清零更快, 满足"确认无危险立即发0")
PLC_WRITE_RETRIES = 3         # 写+读回校验失败的重试次数
PLC_SYNC_INTERVAL = 5.0       # 周期对账间隔(秒): 读回寄存器与期望不符即补写, 根治信号卡死
PLC_MAINTAIN_INTERVAL = 1.0   # 维护循环间隔(秒): 看门狗强制清零 + 写失败快速重试(比5s对账更快)
# 检测喂电平停摆看门狗: fire/smoking/tool_back 超过此秒数无任何检测喂入(相机断流/无观看/工具页关闭/检测线程退出),
# 一律判定为"无检测"并强制清 0, 不依赖任何超时缓冲, 彻底根治信号卡死在 1
PLC_SIGNAL_STALE_TIMEOUT = 3.0

# 华研平台对接 (板载InfluxDB, 大屏经 https://influx.chegjiaxi.xyz 读取)
INFLUX_ENABLED = True  # 是否启用上报
INFLUX_URL = "http://localhost:8086"  # 板载InfluxDB HTTP地址
INFLUX_DB = "labsafety"  # 数据库名
INFLUX_INTERVAL = 10  # 定时写入间隔(秒)

# Cloudflare 隧道域名 (cloudflared-lab2): 公网访问入口, 供 /api/system/info 与服务状态面板展示
WEB_TUNNEL_DOMAIN = "lab2.chegjiaxi.xyz"      # -> nginx:80 (前端 + /api 反代)
INFLUX_TUNNEL_DOMAIN = "influx.chegjiaxi.xyz" # -> InfluxDB:8086 (华研大屏数据源)

AUTO_DETECT_ENABLED = True  # 开机无头检测: 无需前端连接即持续推理/统计/报警
