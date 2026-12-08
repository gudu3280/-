#!/bin/bash
# 精确定位 Jetson Orin GPU 频率/governor 的 sysfs 节点
echo "=== ga10b devfreq 节点 ==="
ls -d /sys/devices/platform/17000000.ga10b/devfreq/* 2>/dev/null
D=$(ls -d /sys/devices/platform/17000000.ga10b/devfreq/* 2>/dev/null | head -1)
if [ -n "$D" ]; then
  echo "node=$D"
  echo "cur_freq=$(cat $D/cur_freq 2>/dev/null)"
  echo "min_freq=$(cat $D/min_freq 2>/dev/null)"
  echo "max_freq=$(cat $D/max_freq 2>/dev/null)"
  echo "governor=$(cat $D/governor 2>/dev/null)"
  echo "available_governors=$(cat $D/available_governors 2>/dev/null)"
  echo "available_frequencies=$(cat $D/available_frequencies 2>/dev/null)"
fi
echo "=== /sys/class/devfreq 全部 ==="
ls /sys/class/devfreq/ 2>/dev/null
echo "=== gpu.0 目录内容 ==="
ls /sys/devices/gpu.0/ 2>/dev/null
echo "=== jetson_clocks --show (GPU 段) ==="
sudo jetson_clocks --show 2>/dev/null | sed -n '/GPU/,/^$/p' | head -15
echo "=== jetson_clocks --show (SOC/Max) ==="
sudo jetson_clocks --show 2>/dev/null | grep -iE 'Max|SOC' | head -10
echo "=== PROBE2_DONE ==="
