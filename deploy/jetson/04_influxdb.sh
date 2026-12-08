#!/bin/bash
# ============================================================
# [04] InfluxDB 1.8.10 (arm64) 时序库 + labsafety 数据库
# Jetson 为 aarch64，与旧板同款 arm64 包通用
# ============================================================
set -e
cd /tmp

echo "[04] 下载 InfluxDB 1.8.10 arm64 (48MB)..."
if [ ! -f influxdb_1.8.10_arm64.deb ]; then
    wget --tries=2 --timeout=30 https://dl.influxdata.com/influxdb/releases/influxdb_1.8.10_arm64.deb
fi
ls -la influxdb_1.8.10_arm64.deb

echo "[04] 安装 InfluxDB ..."
sudo dpkg -i influxdb_1.8.10_arm64.deb || sudo apt-get install -f -y

echo "[04] 启用并启动 influxdb ..."
sudo systemctl enable --now influxdb
sleep 5

echo "[04] 创建 labsafety 数据库 ..."
influx -execute 'CREATE DATABASE labsafety' || true
echo "[04] 现有数据库:"
influx -execute 'SHOW DATABASES'
echo "  influxdb active: $(sudo systemctl is-active influxdb)"
echo "[04] INFLUX_DONE"
