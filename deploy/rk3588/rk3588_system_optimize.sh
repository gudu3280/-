#!/bin/bash
# ============================================================
# RK3588 系统级优化脚本 - 实验室安全检测系统
# 在 RK3588 板子上以 root 权限运行
# 用法: sudo bash rk3588_system_optimize.sh
# ============================================================

set -e

LOG_FILE="/home/orangepi/system_optimize.log"
exec > >(tee -a "$LOG_FILE") 2>&1

echo "=========================================="
echo "RK3588 系统级优化 - $(date)"
echo "=========================================="

# ============================================================
# 1. CPU 调度策略优化
# RK3588: cpu0-3 = Cortex-A55 (小核), cpu4-7 = Cortex-A76 (大核)
# 策略: 大核 performance (AI推理), 小核 schedutil (省电)
# ============================================================
echo ""
echo "[1/8] CPU 调度策略优化..."

for i in 0 1 2 3; do
    GOV="/sys/devices/system/cpu/cpu$i/cpufreq/scaling_governor"
    if [ -f "$GOV" ]; then
        # 小核使用 schedutil 动态调频，省电
        echo "schedutil" > "$GOV" 2>/dev/null || echo "performance" > "$GOV"
        echo "  cpu$i (小核): $(cat $GOV)"
    fi
done

for i in 4 5 6 7; do
    GOV="/sys/devices/system/cpu/cpu$i/cpufreq/scaling_governor"
    if [ -f "$GOV" ]; then
        # 大核 performance，保证 AI 推理性能
        echo "performance" > "$GOV"
        echo "  cpu$i (大核): $(cat $GOV)"
    fi
done

# 设置小核最高频率限制（A55 最高 1.8GHz，限制到 1.4GHz 省电）
for i in 0 1 2 3; do
    MAXF="/sys/devices/system/cpu/cpu$i/cpufreq/scaling_max_freq"
    if [ -f "$MAXF" ]; then
        echo 1400000 > "$MAXF" 2>/dev/null || true
        echo "  cpu$i 最大频率: $(cat $MAXF) Hz"
    fi
done

# ============================================================
# 2. GPU 频率优化
# ============================================================
echo ""
echo "[2/8] GPU 频率优化..."

GPU_DEV="/sys/class/devfreq/fb000000.gpu"
if [ -d "$GPU_DEV" ]; then
    # GPU 设为 performance，保证视频编码性能
    echo "performance" > "$GPU_DEV/governor" 2>/dev/null || true
    echo "  GPU 调度策略: $(cat $GPU_DEV/governor)"
    echo "  GPU 当前频率: $(cat $GPU_DEV/cur_freq) Hz"
    echo "  GPU 最大频率: $(cat $GPU_DEV/max_freq) Hz"
fi

# ============================================================
# 3. NPU 频率优化
# ============================================================
echo ""
echo "[3/8] NPU 频率优化..."

NPU_DEV="/sys/class/devfreq/fdab0000.npu"
if [ -d "$NPU_DEV" ]; then
    # NPU 设为 performance，保证 AI 推理性能
    echo "performance" > "$NPU_DEV/governor" 2>/dev/null || true
    echo "  NPU 调度策略: $(cat $NPU_DEV/governor)"
    echo "  NPU 当前频率: $(cat $NPU_DEV/cur_freq) Hz"
    echo "  NPU 最大频率: $(cat $NPU_DEV/max_freq) Hz"
fi

# ============================================================
# 4. 内存优化
# ============================================================
echo ""
echo "[4/8] 内存优化..."

# 降低 swappiness（服务器不需要频繁交换，默认100太高）
echo 10 > /proc/sys/vm/swappiness
echo "  swappiness: $(cat /proc/sys/vm/swappiness)"

# 降低 dirty_ratio，减少突发 I/O 卡顿
echo 10 > /proc/sys/vm/dirty_background_ratio
echo 20 > /proc/sys/vm/dirty_ratio
echo "  dirty_background_ratio: $(cat /proc/sys/vm/dirty_background_ratio)"
echo "  dirty_ratio: $(cat /proc/sys/vm/dirty_ratio)"

# 启用透明大页（THP），减少 TLB miss
echo always > /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null || true
echo "  透明大页: $(cat /sys/kernel/mm/transparent_hugepage/enabled)"

# 预分配 20 个 2MB 大页（共 40MB，供 AI 模型使用）
echo 20 > /proc/sys/vm/nr_hugepages 2>/dev/null || true
echo "  预分配大页: $(cat /proc/sys/vm/nr_hugepages) x 2MB"

# 减少 vfs_cache_pressure，减少文件系统缓存回收压力
echo 50 > /proc/sys/vm/vfs_cache_pressure
echo "  vfs_cache_pressure: $(cat /proc/sys/vm/vfs_cache_pressure)"

# ============================================================
# 5. I/O 调度器优化
# ============================================================
echo ""
echo "[5/8] I/O 调度器优化..."

# eMMC/SD 卡使用 none 或 mq-deadline 调度器
for dev in mmcblk0 sda nvme0n1; do
    SCHED="/sys/block/$dev/queue/scheduler"
    if [ -f "$SCHED" ]; then
        # 优先使用 none (noop)，减少调度开销
        if grep -q "none" "$SCHED" 2>/dev/null; then
            echo "none" > "$SCHED" 2>/dev/null || echo "mq-deadline" > "$SCHED"
        else
            echo "mq-deadline" > "$SCHED" 2>/dev/null || true
        fi
        echo "  $dev 调度器: $(cat $SCHED)"
    fi
done

# 增加队列深度
for dev in mmcblk0 sda nvme0n1; do
    NR_REQ="/sys/block/$dev/queue/nr_requests"
    if [ -f "$NR_REQ" ]; then
        echo 256 > "$NR_REQ" 2>/dev/null || true
        echo "  $dev 队列深度: $(cat $NR_REQ)"
    fi
done

# ============================================================
# 6. 网络优化
# ============================================================
echo ""
echo "[6/8] 网络优化..."

# 启用 BBR 拥塞控制（比 cubic 更适合高带宽局域网）
if modprobe tcp_bbr 2>/dev/null; then
    echo "  tcp_bbr 模块已加载"
fi
if grep -q "bbr" /proc/sys/net/ipv4/tcp_available_congestion_control; then
    echo "bbr" > /proc/sys/net/ipv4/tcp_congestion_control
    echo "  拥塞控制: $(cat /proc/sys/net/ipv4/tcp_congestion_control)"
else
    echo "  BBR 不可用，保持 cubic"
fi

# 增大 TCP 缓冲区（适配视频流传输）
echo 16777216 > /proc/sys/net/core/rmem_max          # 16MB 接收缓冲区最大值
echo 16777216 > /proc/sys/net/core/wmem_max          # 16MB 发送缓冲区最大值
echo 262144 > /proc/sys/net/core/rmem_default         # 256KB 接收缓冲区默认值
echo 262144 > /proc/sys/net/core/wmem_default         # 256KB 发送缓冲区默认值
echo "  TCP 缓冲区: rmem_max=$(cat /proc/sys/net/core/rmem_max), wmem_max=$(cat /proc/sys/net/core/wmem_max)"

# TCP 自动调优参数
echo "4096 87380 16777216" > /proc/sys/net/ipv4/tcp_rmem  # 接收缓冲区最小/默认/最大
echo "4096 65536 16777216" > /proc/sys/net/ipv4/tcp_wmem  # 发送缓冲区最小/默认/最大
echo "  TCP rmem: $(cat /proc/sys/net/ipv4/tcp_rmem)"
echo "  TCP wmem: $(cat /proc/sys/net/ipv4/tcp_wmem)"

# 增大网络积压队列
echo 5000 > /proc/sys/net/core/netdev_max_backlog
echo 5000 > /proc/sys/net/core/somaxconn
echo "  netdev_max_backlog: $(cat /proc/sys/net/core/netdev_max_backlog)"
echo "  somaxconn: $(cat /proc/sys/net/core/somaxconn)"

# 启用 TCP 快速打开
echo 3 > /proc/sys/net/ipv4/tcp_fastopen
echo "  tcp_fastopen: $(cat /proc/sys/net/ipv4/tcp_fastopen)"

# 启用窗口缩放和时间戳
echo 1 > /proc/sys/net/ipv4/tcp_window_scaling
echo 1 > /proc/sys/net/ipv4/tcp_timestamps
echo "  tcp_window_scaling: $(cat /proc/sys/net/ipv4/tcp_window_scaling)"

# 减少保活探测时间（更快检测断连）
echo 600 > /proc/sys/net/ipv4/tcp_keepalive_time      # 10分钟
echo 3 > /proc/sys/net/ipv4/tcp_keepalive_probes
echo 10 > /proc/sys/net/ipv4/tcp_keepalive_intvl
echo "  tcp_keepalive_time: $(cat /proc/sys/net/ipv4/tcp_keepalive_time)"

# ============================================================
# 7. 进程优先级优化
# ============================================================
echo ""
echo "[7/8] 进程优先级优化..."

# 找到 uvicorn 进程并提升优先级
UVICORN_PID=$(pgrep -f "uvicorn app.main" | head -1)
if [ -n "$UVICORN_PID" ]; then
    # 提升到高优先级（-5，范围 -20 到 19，越低越高）
    renice -n -5 -p "$UVICORN_PID" 2>/dev/null || true
    echo "  uvicorn (PID=$UVICORN_PID) 优先级: $(nice -n 0 ps -p $UVICORN_PID -o ni= 2>/dev/null || echo 'N/A')"

    # 允许使用所有 CPU 核心
    taskset -pc 0-7 "$UVICORN_PID" 2>/dev/null || true
    echo "  CPU 亲和性: 0-7"

    # 设置 I/O 优先级为高
    ionice -c 2 -n 0 -p "$UVICORN_PID" 2>/dev/null || true
    echo "  I/O 优先级: best-effort high"
else
    echo "  uvicorn 进程未找到，跳过"
fi

# ============================================================
# 8. systemd 服务优化
# ============================================================
echo ""
echo "[8/8] systemd 服务优化..."

SERVICE_FILE="/etc/systemd/system/lab-safety-backend.service"
if [ -f "$SERVICE_FILE" ]; then
    # 备份原始文件
    cp "$SERVICE_FILE" "${SERVICE_FILE}.bak"

    # 添加资源限制（如果尚未添加）
    if ! grep -q "LimitNOFILE" "$SERVICE_FILE"; then
        sed -i '/\[Service\]/a LimitNOFILE=65536' "$SERVICE_FILE"
        echo "  已添加 LimitNOFILE=65536"
    fi

    if ! grep -q "MemoryLimit" "$SERVICE_FILE"; then
        sed -i '/\[Service\]/a MemoryLimit=2G' "$SERVICE_FILE"
        echo "  已添加 MemoryLimit=2G"
    fi

    if ! grep -q "Nice" "$SERVICE_FILE"; then
        sed -i '/\[Service\]/a Nice=-5' "$SERVICE_FILE"
        echo "  已添加 Nice=-5"
    fi

    if ! grep -q "IOSchedulingClass" "$SERVICE_FILE"; then
        sed -i '/\[Service\]/a IOSchedulingClass=2\nIOSchedulingPriority=0' "$SERVICE_FILE"
        echo "  已添加 I/O 调度优先级"
    fi

    # 自动重启配置
    if ! grep -q "Restart" "$SERVICE_FILE"; then
        sed -i '/\[Service\]/a Restart=always\nRestartSec=3' "$SERVICE_FILE"
        echo "  已添加自动重启"
    fi

    systemctl daemon-reload
    echo "  systemd 配置已重载"
else
    echo "  服务文件不存在: $SERVICE_FILE"
fi

# ============================================================
# 持久化配置（重启后生效）
# ============================================================
echo ""
echo "=== 持久化系统参数 ==="

SYSCTL_CONF="/etc/sysctl.d/99-rk3588-optimize.conf"
cat > "$SYSCTL_CONF" << 'EOF'
# RK3588 实验室安全检测系统 - 系统优化参数

# 内存优化
vm.swappiness = 10
vm.dirty_background_ratio = 10
vm.dirty_ratio = 20
vm.vfs_cache_pressure = 50
vm.nr_hugepages = 20

# 网络优化
net.core.rmem_max = 16777216
net.core.wmem_max = 16777216
net.core.rmem_default = 262144
net.core.wmem_default = 262144
net.core.netdev_max_backlog = 5000
net.core.somaxconn = 5000
net.ipv4.tcp_congestion_control = bbr
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 65536 16777216
net.ipv4.tcp_fastopen = 3
net.ipv4.tcp_window_scaling = 1
net.ipv4.tcp_timestamps = 1
net.ipv4.tcp_keepalive_time = 600
net.ipv4.tcp_keepalive_probes = 3
net.ipv4.tcp_keepalive_intvl = 10
EOF

echo "  已写入: $SYSCTL_CONF"
sysctl -p "$SYSCTL_CONF" 2>/dev/null || true

# CPU 调度策略持久化（通过 rc.local 或 systemd）
CPU_CONF="/etc/tmpfiles.d/rk3588-cpu-governor.conf"
cat > "$CPU_CONF" << 'EOF'
# 小核 schedutil 省电，大核 performance 高性能
w /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor - - - - schedutil
w /sys/devices/system/cpu/cpu1/cpufreq/scaling_governor - - - - schedutil
w /sys/devices/system/cpu/cpu2/cpufreq/scaling_governor - - - - schedutil
w /sys/devices/system/cpu/cpu3/cpufreq/scaling_governor - - - - schedutil
w /sys/devices/system/cpu/cpu4/cpufreq/scaling_governor - - - - performance
w /sys/devices/system/cpu/cpu5/cpufreq/scaling_governor - - - - performance
w /sys/devices/system/cpu/cpu6/cpufreq/scaling_governor - - - - performance
w /sys/devices/system/cpu/cpu7/cpufreq/scaling_governor - - - - performance
# 小核限频 1.4GHz
w /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq - - - - 1400000
w /sys/devices/system/cpu/cpu1/cpufreq/scaling_max_freq - - - - 1400000
w /sys/devices/system/cpu/cpu2/cpufreq/scaling_max_freq - - - - 1400000
w /sys/devices/system/cpu/cpu3/cpufreq/scaling_max_freq - - - - 1400000
# GPU performance
w /sys/class/devfreq/fb000000.gpu/governor - - - - performance
# NPU performance
w /sys/class/devfreq/fdab0000.npu/governor - - - - performance
# 透明大页
w /sys/kernel/mm/transparent_hugepage/enabled - - - - always
EOF

echo "  已写入: $CPU_CONF"

echo ""
echo "=========================================="
echo "系统级优化完成！"
echo "=========================================="
echo ""
echo "优化摘要:"
echo "  - CPU: 小核 schedutil + 限频1.4GHz, 大核 performance"
echo "  - GPU: performance 模式"
echo "  - NPU: performance 模式"
echo "  - 内存: swappiness=10, 20个大页, THP=always"
echo "  - 网络: BBR拥塞控制, 16MB TCP缓冲区"
echo "  - 进程: uvicorn 优先级-5, I/O高优先"
echo "  - 服务: LimitNOFILE=65536, MemoryLimit=2G, 自动重启"
echo ""
echo "日志: $LOG_FILE"
