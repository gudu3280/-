#!/bin/bash
# NPU驱动升级脚本
set -e

LOG_FILE="/home/orangepi/npu_upgrade.log"
exec > >(tee -a "$LOG_FILE") 2>&1

echo "=========================================="
echo "开始NPU驱动升级 - $(date)"
echo "=========================================="

# 检查磁盘空间
echo "[1/6] 检查磁盘空间..."
df -h /
free -h

# 安装依赖
echo "[2/6] 安装编译依赖..."
apt-get update -qq
apt-get install -y -qq build-essential libssl-dev flex bison libelf-dev bc rsync cpio

# 克隆项目
echo "[3/6] 克隆 ubuntu-rockchip 项目..."
cd /home/orangepi
rm -rf ubuntu-rockchip
git clone --depth 1 https://github.com/Joshua-Riek/ubuntu-rockchip.git
cd ubuntu-rockchip
echo "克隆完成: $(ls -la | head -5)"

# 下载NPU 0.9.8驱动
echo "[4/6] 下载 RKNPU 0.9.8 驱动..."
cd build/linux-rockchip/ 2>/dev/null || mkdir -p build/linux-rockchip/
wget -q https://github.com/airockchip/rknn-llm/raw/refs/heads/main/rknpu-driver/rknpu_driver_0.9.8_20241009.tar.bz2 -O rknpu_driver.tar.bz2
tar -xvf rknpu_driver.tar.bz2
echo "驱动下载完成"

# 应用补丁
echo "[5/6] 应用驱动补丁..."
# 备份原始文件
cp drivers/rknpu/rknpu_devfreq.c drivers/rknpu/rknpu_devfreq.c.bak 2>/dev/null || true
# 注释掉问题行
sed -i 's/\.set_soc_info = rockchip_opp_set_low_length,/\/\/ \.set_soc_info = rockchip_opp_set_low_length,/' drivers/rknpu/rknpu_devfreq.c 2>/dev/null || echo "补丁已应用或不需要"

echo "[6/6] 开始编译内核..."
echo "编译可能需要1-2小时，请耐心等待..."
cd /home/orangepi/ubuntu-rockchip
./build.sh -b orangepi5plus -s jammy -f desktop -ko

echo "=========================================="
echo "编译完成! 检查生成的deb包:"
ls -la build/*.deb 2>/dev/null || echo "未找到deb包，请检查编译日志"
echo "=========================================="
echo "日志保存在: $LOG_FILE"
