#!/bin/bash
# 直接验证 nvpmodel -m 1 (7W) 能否切换 + jetson_clocks 锁频/解锁的影响 + conf 解析
echo "=== nvpmodel.conf 里的 POWER_MODEL 定义 ==="
grep -iE 'POWER_MODEL' /etc/nvpmodel.conf 2>/dev/null | head

echo ""
echo "=== 初始 ==="
sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode'

echo ""
echo "=== A) 锁频状态下直接 nvpmodel -m 1 ==="
sudo nvpmodel -m 1 2>&1; echo "  rc=$?"
sleep 2
sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode'

echo ""
echo "=== B) 先 jetson_clocks --restore 再 nvpmodel -m 1 ==="
sudo jetson_clocks --restore 2>&1; echo "  restore rc=$?"
sleep 1
sudo nvpmodel -m 1 2>&1; echo "  rc=$?"
sleep 2
sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode'

echo ""
echo "=== C) nvpmodel -p 1 (部分平台用 -p) ==="
sudo nvpmodel -p 1 2>&1 | head -3; echo "  rc=$?"
sleep 1
sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode'

echo ""
echo "=== 恢复生产态: nvpmodel -m 0 + jetson_clocks 锁频 ==="
sudo nvpmodel -m 0 2>&1; echo "  rc=$?"
sudo jetson_clocks 2>&1; echo "  jetson_clocks rc=$?"
sleep 1
echo "最终: $(sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode')"
echo "CPU0 gov: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)"
echo "GPU  gov: $(cat /sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b/governor)"
echo "=== NVPTEST_DONE ==="
