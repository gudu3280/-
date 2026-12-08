"""运行时可调检测阈值存储（进程级单例 + JSON 持久化）

背景: CLASS_THRESHOLDS(报警/统计/PLC 链路) 与 ENSEMBLE_TOOL_CONF(v13 补充路)
原先写死在 config.py, 改动需重启后端。本模块把两者变为运行时可调:
- 启动时从 backend/data/thresholds.json 加载覆盖 config.py 默认值(文件缺失/损坏则用默认)
- set_* 更新内存值并立即持久化, 重启后仍生效
- 所有读取方(auto_detection / detection WS 回落 / detector v13 路 / tool_detection)
  必须走 get_* 而非直接 import config 常量, 否则调整不生效
"""
import json
import logging
import threading

from ..config import BASE_DIR, CLASS_THRESHOLDS, ENSEMBLE_TOOL_CONF

logger = logging.getLogger("thresholds")

# 与 detection.db 同目录(板端该目录已存在且有写权限)
THRESHOLDS_PATH = BASE_DIR / "backend" / "data" / "thresholds.json"

_lock = threading.Lock()
_class_thresholds = dict(CLASS_THRESHOLDS)   # {int(class_id): float}
_ensemble_tool_conf = float(ENSEMBLE_TOOL_CONF)


def _load():
    """启动加载持久化值; 任何异常都回退 config 默认, 不影响服务启动"""
    global _class_thresholds, _ensemble_tool_conf
    try:
        if not THRESHOLDS_PATH.exists():
            return
        with open(THRESHOLDS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        ct = data.get("class_thresholds")
        if isinstance(ct, dict):
            # JSON 键是字符串, 还原为 int; 只接受合法类别与 [0,1] 范围
            loaded = {int(k): min(1.0, max(0.0, float(v)))
                      for k, v in ct.items()
                      if str(k).lstrip("-").isdigit() and int(k) in CLASS_THRESHOLDS}
            if loaded:
                _class_thresholds.update(loaded)
        etc = data.get("ensemble_tool_conf")
        if isinstance(etc, (int, float)) and 0.0 <= float(etc) <= 1.0:
            _ensemble_tool_conf = float(etc)
        logger.info(f"[Thresholds] 已加载运行时阈值: {THRESHOLDS_PATH} "
                    f"class_thresholds={_class_thresholds} ensemble_tool_conf={_ensemble_tool_conf}")
    except Exception as e:
        logger.warning(f"[Thresholds] 运行时阈值加载失败(用 config 默认): {e}")


def _save():
    """持久化到 JSON(调用方已持锁); 失败仅告警, 内存值仍生效"""
    try:
        THRESHOLDS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = THRESHOLDS_PATH.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({
                "class_thresholds": {str(k): round(v, 3) for k, v in _class_thresholds.items()},
                "ensemble_tool_conf": round(_ensemble_tool_conf, 3),
            }, f, ensure_ascii=False, indent=2)
        tmp.replace(THRESHOLDS_PATH)  # 原子替换, 避免写一半被读到
    except Exception as e:
        logger.warning(f"[Thresholds] 运行时阈值持久化失败: {e}")


def get_class_thresholds() -> dict:
    """报警/统计/PLC/WS回落 链路的当前按类别阈值(返回副本)"""
    with _lock:
        return dict(_class_thresholds)


def get_ensemble_tool_conf() -> float:
    """v13 补充路当前阈值"""
    with _lock:
        return _ensemble_tool_conf


def set_class_thresholds(values: dict) -> dict:
    """整体更新按类别阈值(仅接受已知类别, 值裁剪到 [0,1]), 持久化并返回生效后的全量"""
    global _class_thresholds
    with _lock:
        merged = dict(_class_thresholds)
        for k, v in (values or {}).items():
            try:
                cid = int(k)
            except (TypeError, ValueError):
                continue
            if cid in CLASS_THRESHOLDS:
                merged[cid] = min(1.0, max(0.0, float(v)))
        _class_thresholds = merged
        _save()
        logger.info(f"[Thresholds] class_thresholds 已更新: {_class_thresholds}")
        return dict(_class_thresholds)


def set_ensemble_tool_conf(value: float) -> float:
    """更新 v13 补充路阈值(裁剪到 [0.01,1]), 持久化并返回生效值"""
    global _ensemble_tool_conf
    with _lock:
        _ensemble_tool_conf = min(1.0, max(0.01, float(value)))
        _save()
        logger.info(f"[Thresholds] ensemble_tool_conf 已更新: {_ensemble_tool_conf}")
        return _ensemble_tool_conf


_load()  # import 即完成加载(模块单例)
