"""华研平台对接 - InfluxDB 写入服务

将检测统计/报警事件实时写入板载 InfluxDB(labsafety)，
供华研 WISE-IoT 大屏(Grafana) 通过 https://influx.chegjiaxi.xyz 读取。
"""
import json
import time
import threading
import urllib.request
from datetime import date

from ..config import INFLUX_ENABLED, INFLUX_URL, INFLUX_DB, INFLUX_INTERVAL
from ..database import SessionLocal, DailyStatistics

# 大屏指标字段
FIELD_NAMES = [
    'flame_count', 'tool_reset', 'smoking_count',
    'no_helmet_count', 'flipflop_count', 'fallen_count', 'alarm_count',
    'multimeter_count', 'longnosepliers_count', 'screwdriver_count',
    'wirestripper_count',
    # yolo26 新类(纯追加, 不影响既有面板): 烟雾计数 / 头部计数
    'smoke_count', 'head_count',
]

# 中文类别 -> InfluxDB 字段（附英文键别名兼容）
# 注: FIELD_NAMES 是华研 WISE-IoT 大屏(Grafana)读取的字段集。
#     yolo26 新增的 smoke(烟雾)/head(头部) 已加入 FIELD_NAMES 一并上报(smoke_count/head_count)，
#     数据已写入 lab_metrics；大屏是否新增对应面板由平台侧决定(纯追加字段不影响既有面板)。
ZH_TO_FIELD = {
    '火焰': 'flame_count',
    '吸烟': 'smoking_count',
    '安全帽': 'no_helmet_count',
    '拖鞋': 'flipflop_count',
    '跌倒': 'fallen_count',
    '万用表': 'multimeter_count',
    '尖嘴钳': 'longnosepliers_count',
    '螺丝刀': 'screwdriver_count',
    '剥线钳': 'wirestripper_count',
    # 英文键别名（防止统计键为英文名时漏映射）
    # YOLO26s 类名: fall(原 fallen)、helmet(原 safetyhelmet)；新旧键均保留以兼容历史数据
    'flame': 'flame_count',
    'smoking': 'smoking_count',
    'helmet': 'no_helmet_count',
    'safetyhelmet': 'no_helmet_count',  # 旧 yolov13n 类名，保留兼容
    'flipflop': 'flipflop_count',
    'fall': 'fallen_count',
    'fallen': 'fallen_count',           # 旧 yolov13n 类名，保留兼容
    'multimeter': 'multimeter_count',
    'longnosepliers': 'longnosepliers_count',
    'screwdriver': 'screwdriver_count',
    'wirestripper': 'wirestripper_count',
    # 新类(yolo26): 烟雾/头部 —— 中文名优先, 英文名为兼容兜底
    '烟雾': 'smoke_count',
    '头部': 'head_count',
    'smoke': 'smoke_count',
    'head': 'head_count',
}


def _post_write(line: str):
    """以 line protocol 写入 InfluxDB"""
    url = f"{INFLUX_URL}/write?db={INFLUX_DB}"
    req = urllib.request.Request(url, data=line.encode('utf-8'), method='POST')
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status


def write_metrics(fields: dict):
    """写入一条 lab_metrics 指标点"""
    parts = ','.join(f"{k}={float(v)}" for k, v in fields.items() if k in FIELD_NAMES)
    if not parts:
        return
    line = f"lab_metrics,host=rk3588 {parts}"
    return _post_write(line)


def push_alarm_event(alarm):
    """报警触发时实时写入一条 alarm_event（作为 AlarmService 回调）"""
    if not INFLUX_ENABLED:
        return
    try:
        cls = alarm.class_name.replace(' ', '_')
        line = (f"alarm_event,host=rk3588,class={cls} "
                f"value=1,confidence={float(alarm.confidence):.2f}")
        _post_write(line)
        print(f"[Influx] 报警事件已上报: {alarm.class_name_zh}")
    except Exception as e:
        print(f"[Influx] 报警事件上报失败: {e}")


def _gather() -> dict:
    """汇总今日各类别计数 + 报警总数"""
    fields = {f: 0 for f in FIELD_NAMES}

    try:
        with SessionLocal() as db:
            stats = db.query(DailyStatistics).filter(
                DailyStatistics.date == date.today().isoformat()
            ).first()
            if stats and stats.category_stats:
                cats = json.loads(stats.category_stats)
                for zh, cnt in cats.items():
                    field = ZH_TO_FIELD.get(zh)
                    if field:
                        fields[field] = float(cnt)
    except Exception as e:
        print(f"[Influx] 读取统计失败: {e}")

    try:
        from .alarm_service import get_alarm_service
        fields['alarm_count'] = float(get_alarm_service().get_alarm_count())
    except Exception as e:
        print(f"[Influx] 读取报警数失败: {e}")

    return fields


def _loop():
    """定时写入循环"""
    while True:
        try:
            fields = _gather()
            write_metrics(fields)
        except Exception as e:
            print(f"[Influx] 定时写入失败: {e}")
        time.sleep(INFLUX_INTERVAL)


def start_influx_writer():
    """启动定时写入线程（幂等）"""
    if not INFLUX_ENABLED:
        print("[Influx] 已禁用，跳过启动")
        return
    if getattr(start_influx_writer, '_started', False):
        return
    start_influx_writer._started = True
    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    print(f"[Influx] 定时写入已启动: {INFLUX_URL} db={INFLUX_DB} 间隔={INFLUX_INTERVAL}s")
