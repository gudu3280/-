#!/bin/bash
# 模型切换性能基准：候选 ONNX vs 生产 ONNX 单帧推理耗时对比
#
# 用法: 先把候选 onnx 推到板端 /tmp/bench_candidate.onnx，再执行本脚本
#   python tools/_push_file.py <local.onnx> /tmp/bench_candidate.onnx
#   python tools/_rexec.py 192.168.10.36 mic-711on deploy/jetson/_bench_model_switch.sh
#
# 安全约束(重要):
#   1) providers 只含 CUDAExecutionProvider + CPUExecutionProvider，
#      严禁 TensorrtExecutionProvider —— 本项目已实测 yolov13 注意力模块的 TRT
#      冷构建挂起 >10min 且吃掉 3.7GB 内存，导致 12.7min 生产宕机；
#      yolov26 同样含 C2PSA 注意力，冷构建风险更高。
#   2) 独立进程运行，不重启/不触碰 lab-safety-backend 生产服务。
#   3) 只读 /tmp 下的候选模型，绝不覆盖 模型/ 目录里的生产权重。
set -u
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
PY=$RROOT/backend/venv/bin/python
CAND=/tmp/bench_candidate.onnx

echo "=== 环境 ==="
echo "  python: $($PY -V 2>&1)"
$PY -c "import onnxruntime as o;print('  ort:',o.__version__);print('  available:',o.get_available_providers())"
echo "  候选: $(ls -la $CAND 2>&1 | tail -1)"
echo "  基线(板端 模型/ 下全部 onnx, 含历代生产模型):"
ls -la "$RROOT/模型/"*.onnx 2>/dev/null | awk '{printf "    %10d  %s\n",$5,$9}'

echo ""
echo "=== 生产推理是否同时在跑(会争抢GPU,基准数字偏保守) ==="
echo "  backend is-active=$(systemctl is-active lab-safety-backend.service)"
awk '{printf "  GPU load=%.1f%%\n",$1/10}' /sys/devices/gpu.0/load 2>/dev/null
grep -c . /proc/loadavg >/dev/null && echo "  loadavg=$(cat /proc/loadavg)"

echo ""
echo "=== 基准测试 (CUDA EP 优先, 绝不启用 TensorRT) ==="
$PY - <<'PYEOF'
import os
import time

import numpy as np
import onnxruntime as ort

import glob

RROOT = "/home/mic-711on/shi_yan_shi_an_qun1"
CAND = "/tmp/bench_candidate.onnx"
# 基线不硬编码：扫板端 模型/ 下所有 onnx，保证对比对象始终是当前真实生产模型
BASELINES = sorted(glob.glob(os.path.join(RROOT, "模型", "*.onnx")))

# 只允许 CUDA + CPU。加 TensorRT 会触发数分钟冷构建（历史事故：生产宕机 12.7min）
PROVIDERS = [
    ("CUDAExecutionProvider", {
        "device_id": 0,
        "arena_extend_strategy": "kNextPowerOfTwo",
        "cudnn_conv_algo_search": "EXHAUSTIVE",
        "do_copy_in_default_stream": True,
    }),
    "CPUExecutionProvider",
]

WARMUP, RUNS = 8, 40


def bench(tag, path):
    """加载模型并计时纯推理耗时(ms)，返回平均值；失败返回 None。"""
    if not os.path.isfile(path):
        print(f"  [{tag}] SKIP 文件不存在: {path}")
        return None
    size_mb = os.path.getsize(path) / 1024 / 1024
    t0 = time.time()
    try:
        s = ort.InferenceSession(path, providers=PROVIDERS)
    except Exception as e:
        print(f"  [{tag}] LOAD_FAIL {type(e).__name__}: {e}")
        return None
    load_s = time.time() - t0

    active = s.get_providers()
    inp = s.get_inputs()[0]
    shape = [d if isinstance(d, int) and d > 0 else 1 for d in inp.shape]
    x = np.random.rand(*shape).astype(np.float32)

    for _ in range(WARMUP):
        s.run(None, {inp.name: x})

    ts = []
    out = None
    for _ in range(RUNS):
        t = time.time()
        out = s.run(None, {inp.name: x})
        ts.append((time.time() - t) * 1000)
    ts.sort()
    avg = sum(ts) / len(ts)
    print(f"  [{tag}] size={size_mb:.1f}MB load={load_s:.1f}s ep={active[0]}")
    print(f"         input={shape} output={np.asarray(out[0]).shape}")
    print(f"         avg={avg:.1f}ms p50={ts[len(ts) // 2]:.1f}ms "
          f"min={ts[0]:.1f}ms max={ts[-1]:.1f}ms -> 纯推理 {1000 / avg:.1f}fps")
    return avg


base = {}
for p in BASELINES:
    tag = os.path.basename(p).replace(".onnx", "")
    print(f"--- 基线 {tag} ---")
    ms = bench(tag, p)
    if ms:
        base[tag] = ms
print("--- 候选模型 /tmp/bench_candidate.onnx ---")
cand_ms = bench("CAND", CAND)

print("")
print("=== 结论 ===")
BUDGET = 1000.0 / 15.0  # 海康摄像头硬件上限 15fps -> 单帧预算 66.7ms
print(f"  摄像头 15fps 单帧预算 = {BUDGET:.1f}ms")
for tag, ms in base.items():
    print(f"  基线 {tag:<20} = {ms:6.1f}ms ({1000 / ms:5.1f}fps)")
if cand_ms:
    print(f"  候选 {'CANDIDATE':<20} = {cand_ms:6.1f}ms ({1000 / cand_ms:5.1f}fps)")
    print(f"  满足 15fps 预算: {'YES 可以切换' if cand_ms <= BUDGET else 'NO 会导致掉帧卡顿'}")
    # config.py 里当前 MODEL_PATH 指向的才是真·生产模型，从代码里读出来做基准
    cur = None
    try:
        import re
        cfg = open(os.path.join(RROOT, "backend/app/config.py"), encoding="utf-8").read()
        m = re.search(r'MODEL_PATH\s*=.*?"([^"]+\.onnx)"', cfg)
        if m:
            cur = base.get(m.group(1).replace(".onnx", ""))
            print(f"  当前 MODEL_PATH = {m.group(1)}")
    except Exception as e:
        print(f"  [WARN] 读取 MODEL_PATH 失败: {e}")
    if cur:
        print(f"  相对当前生产: {cand_ms / cur:.2f}x  ({cand_ms - cur:+.1f}ms/帧)")
else:
    print("  [WARN] 候选模型未能完成基准，无法给出切换结论")
PYEOF
echo "=== BENCH_DONE ==="
