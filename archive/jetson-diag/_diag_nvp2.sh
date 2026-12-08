#!/bin/bash
# 安全诊断: 捕获 nvpmodel -m 1 的完整输出。
# 防重启措施: (1) stdin 喂 "no" 拒绝任何 reboot 确认; (2) 结尾强制恢复 performance/15W;
#            (3) 已启用 jetson-maxperf.service 开机会强制 nvpmodel -m 0，双保险。
echo "=== nvpmodel.conf POWER_MODEL 定义 ==="
grep -iE 'POWER_MODEL' /etc/nvpmodel.conf 2>/dev/null

echo ""
echo "=== 当前模式 ==="
sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode'

echo ""
echo "=== nvpmodel -m 1 完整输出 (stdin=no, 防重启) ==="
printf 'no\n' | sudo nvpmodel -m 1 2>&1
echo "  ---- rc=$? ----"
sleep 1
echo "  切换后: $(sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode')"

echo ""
echo "=== 强制恢复生产态: nvpmodel -m 0 + jetson_clocks ==="
printf 'no\n' | sudo nvpmodel -m 0 2>&1 | head -6
sudo jetson_clocks 2>&1 | head -2
# 恢复 CPU/GPU performance governor
for i in 0 1 2 3 4 5; do echo performance | sudo tee /sys/devices/system/cpu/cpu$i/cpufreq/scaling_governor >/dev/null 2>&1; done
GPU=/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b
echo performance | sudo tee $GPU/governor >/dev/null 2>&1
MAXF=$(cat $GPU/max_freq 2>/dev/null); [ -n "$MAXF" ] && echo "$MAXF" | sudo tee $GPU/min_freq >/dev/null 2>&1
sleep 1
echo "  最终 nvpmodel: $(sudo nvpmodel -q 2>&1 | grep -iE 'Power Mode')"
echo "  最终 GPU gov=$(cat $GPU/governor 2>/dev/null) curF=$(( $(cat $GPU/cur_freq 2>/dev/null||echo 0)/1000000 ))MHz  CPU0=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"
echo "=== DIAG_NVP2_DONE ==="
