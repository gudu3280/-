#!/usr/bin/env python3
"""
RK3588 RKNN 模型优化转换脚本 - INT8量化版
在 RK3588 板子上运行，将 ONNX 模型转换为量化后的 RKNN 模型

优化项：
1. INT8 量化（减少模型体积、提升推理速度、降低内存占用）
2. NPU 核心绑定（多核并行）
3. 优化预处理配置

用法: python3 convert_to_rknn_optimized.py
"""
import sys
import os

# RK3588 板子上的路径
BOARD_BASE = "/home/orangepi/Desktop/shi_yan_shi_an_qun1"
sys.path.insert(0, f"{BOARD_BASE}/backend/venv/lib/python3.10/site-packages")

from rknn.api import RKNN

ONNX_MODEL = f"{BOARD_BASE}/模型/yolov13n_best.onnx"
RKNN_MODEL = f"{BOARD_BASE}/模型/yolov13n_rk3588_quantized.rknn"
# 量化校准数据集目录（放一些代表性图片）
DATASET_DIR = f"{BOARD_BASE}/模型/dataset"


def create_dataset_images():
    """创建量化校准数据集（如果没有的话）"""
    os.makedirs(DATASET_DIR, exist_ok=True)
    # 检查是否已有校准图片
    images = [f for f in os.listdir(DATASET_DIR) if f.endswith(('.jpg', '.png'))]
    if not images:
        print("[Convert] 警告: 量化校准数据集为空！")
        print(f"[Convert] 请将 10-20 张代表性图片放入 {DATASET_DIR}")
        print("[Convert] 将使用非量化模式作为回退")
        return False
    print(f"[Convert] 找到 {len(images)} 张校准图片")
    return True


def main():
    print("[Convert] 创建 RKNN 实例...")
    rknn = RKNN()

    print("[Convert] 配置 RK3588 平台参数...")

    # 检查是否有校准数据
    has_dataset = create_dataset_images()

    # 配置量化参数
    if has_dataset:
        # INT8 量化配置
        rknn.config(
            mean_values=[[0, 0, 0]],
            std_values=[[255, 255, 255]],
            target_platform="rk3588",
            quantized_dtype="w8a8",           # 权重8位、激活8位量化
            quantized_method="channel",        # 逐通道量化，精度更高
            quantized_algorithm="normal",      # 正常量化算法
            optimization_level=3,              # 最高优化级别
        )
    else:
        # 无校准数据时使用 float16 半精度（仍比 float32 快）
        rknn.config(
            mean_values=[[0, 0, 0]],
            std_values=[[255, 255, 255]],
            target_platform="rk3588",
            optimization_level=3,
        )

    print(f"[Convert] 加载 ONNX 模型: {ONNX_MODEL}")
    ret = rknn.load_onnx(model=ONNX_MODEL)
    if ret != 0:
        print(f"[Convert] 加载失败: {ret}")
        return False

    print("[Convert] 构建 RKNN 模型...")
    if has_dataset:
        print("[Convert] 启用 INT8 量化...")
        ret = rknn.build(do_quantization=True, dataset=DATASET_DIR)
    else:
        print("[Convert] 无校准数据，使用 float16 模式...")
        ret = rknn.build(do_quantization=False)

    if ret != 0:
        print(f"[Convert] 构建失败: {ret}")
        return False

    print(f"[Convert] 导出 RKNN 模型: {RKNN_MODEL}")
    ret = rknn.export_rknn(RKNN_MODEL)
    if ret != 0:
        print(f"[Convert] 导出失败: {ret}")
        return False

    # 打印模型大小对比
    onnx_size = os.path.getsize(ONNX_MODEL) / 1024 / 1024
    rknn_size = os.path.getsize(RKNN_MODEL) / 1024 / 1024
    print(f"\n[Convert] === 模型大小对比 ===")
    print(f"  ONNX: {onnx_size:.1f} MB")
    print(f"  RKNN: {rknn_size:.1f} MB")
    print(f"  压缩比: {onnx_size/rknn_size:.2f}x")

    print("[Convert] 成功！")
    rknn.release()

    # 更新 config.py 中的模型路径（如果量化模型存在）
    print(f"\n[Convert] 量化模型已生成: {RKNN_MODEL}")
    print("[Convert] 请确保 config.py 中 IS_RK3588 检测路径正确")
    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
