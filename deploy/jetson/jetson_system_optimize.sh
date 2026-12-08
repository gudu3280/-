#!/bin/bash
# ============================================================
# Jetson Orin Nano 系统级优化脚本 - 实验室安全检测系统
# 目标: 让 GPU(CUDA)/CPU/内存/IO/网络 满负荷运行，最低推理延迟
# 用法: sudo bash jetson_system_optimize.sh  (非root会自动sudo)
# 蓝本: rk3588_system_optimize.sh，针对 JetPack 5.1.x / L4T R35.4.1 适配
# ============================================================

# 非 root 自动提权（板子已配置 NOPASSWD sudo）
if [ "$(id -u)" -ne 0 ]; then
    exec sudo bash "$0" "$@"
fi

HOME_DIR="${SUDO_USER:+/home/$SUDO_USER}"
HOME_DIR="${HOME_DIR:-/home/mic-711on}"
LOG_FILE="$HOME_DIR/system_optimize.log"
exec > >(tee -a "$LOG_FILE") 2>&1

echo "=========================================="
echo "Jetson Orin Nano 系统级优化 - $(date)"
echo "=========================================="

# ---- 平台信息探测 ----
NCPU=$(nproc)
NVPMODEL=$(command -v nvpmodel || echo /usr/sbin/nvpmodel)
JETSON_CLOCKS=$(command -v jetson_clocks || echo /usr/bin/jetson_clocks)
GPU_DEV=$(ls -d /sys/devices/platform/*ga10b/devfreq/*ga10b 2>/dev/null | head -1)
[ -z "$GPU_DEV" ] && GPU_DEV="/sys/class/devfreq/17000000.ga10b"
# 最高性能功耗模型 ID（nvpmodel.conf 中最小 ID，Orin Nano=0 → 15W）
MAXPM=$(grep -oE 'POWER_MODEL[[:space:]]+ID=[0-9]+' /etc/nvpmodel.conf 2>/dev/null | grep -oE '[0-9]+$' | sort -n | head -1)
[ -z "$MAXPM" ] && MAXPM=0
echo "  CPU核心=$NCPU  nvpmodel=$NVPMODEL  jetson_clocks=$JETSON_CLOCKS"
echo "  GPU节点=$GPU_DEV  最高功耗模型ID=$MAXPM"

# ============================================================
# 1. 电源模型 + 时钟锁定（Jetson 核心：满负荷性能）
#    nvpmodel 切到最高功耗(15W)，jetson_clocks 锁定 CPU/GPU/EMC 最高频
# ============================================================
echo ""
echo "[1/8] 电源模型 + 时钟锁定 (nvpmodel + jetson_clocks)..."
if [ -x "$NVPMODEL" ]; then
    "$NVPMODEL" -m "$MAXPM" 2>/dev/null && echo "  nvpmodel -> mode $MAXPM ($("$NVPMODEL" -q 2>/dev/null | grep -oE 'NV Power Mode:.*' || echo '?'))"
fi
if [ -x "$JETSON_CLOCKS" ]; then
    "$JETSON_CLOCKS" 2>/dev/null && echo "  jetson_clocks 已锁定最高频率(CPU/GPU/EMC)" || echo "  jetson_clocks 执行返回非0(可忽略)"
fi

# ============================================================
# 2. CPU 调度策略（6 核同构 A78，全部 performance）
# ============================================================
echo ""
echo "[2/8] CPU 调度策略优化 (全部核心 performance)..."
for i in $(seq 0 $((NCPU - 1))); do
    GOV="/sys/devices/system/cpu/cpu$i/cpufreq/scaling_governor"
    if [ -f "$GOV" ]; then
        echo "performance" > "$GOV" 2>/dev/null || echo "schedutil" > "$GOV" 2>/dev/null || true
        echo "  cpu$i: $(cat "$GOV" 2>/dev/null)"
    fi
done

# ============================================================
# 3. GPU 调度策略（Ampere ga10b → performance，锁定最高频推理）
# ============================================================
echo ""
echo "[3/8] GPU 调度策略优化..."
if [ -d "$GPU_DEV" ]; then
    echo "performance" > "$GPU_DEV/governor" 2>/dev/null || true
    echo "  GPU 调度策略: $(cat "$GPU_DEV/governor" 2>/dev/null)"
    echo "  GPU 当前频率: $(( $(cat "$GPU_DEV/cur_freq" 2>/dev/null || echo 0) / 1000000 )) MHz"
    echo "  GPU 最大频率: $(( $(cat "$GPU_DEV/max_freq" 2>/dev/null || echo 0) / 1000000 )) MHz"
    # 将 GPU 最低频拉到最高，避免推理间隙降频
    MAXF=$(cat "$GPU_DEV/max_freq" 2>/dev/null || echo 0)
    [ "$MAXF" -gt 0 ] && echo "$MAXF" > "$GPU_DEV/min_freq" 2>/dev/null || true
else
    echo "  未找到 GPU devfreq 节点: $GPU_DEV"
fi

# ============================================================
# 4. 内存优化
# ============================================================
echo ""
echo "[4/8] 内存优化..."
echo 10 > /proc/sys/vm/swappiness 2>/dev/null || true
echo "  swappiness: $(cat /proc/sys/vm/swappiness)"
echo 10 > /proc/sys/vm/dirty_background_ratio 2>/dev/null || true
echo 20 > /proc/sys/vm/dirty_ratio 2>/dev/null || true
echo "  dirty_background_ratio=$(cat /proc/sys/vm/dirty_background_ratio) dirty_ratio=$(cat /proc/sys/vm/dirty_ratio)"
echo always > /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null || true
echo "  透明大页: $(cat /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null)"
echo 50 > /proc/sys/vm/vfs_cache_pressure 2>/dev/null || true
echo "  vfs_cache_pressure: $(cat /proc/sys/vm/vfs_cache_pressure)"

# ============================================================
# 5. I/O 调度器优化（NVMe/eMMC → none，减少调度开销）
# ============================================================
echo ""
echo "[5/8] I/O 调度器优化..."
for dev in /sys/block/*; do
    name=$(basename "$dev")
    case "$name" in
        nvme*|mmcblk*|sd*) ;;
        *) continue ;;
    esac
    SCHED="$dev/queue/scheduler"
    if [ -f "$SCHED" ]; then
        if grep -q "none" "$SCHED" 2>/dev/null; then
            echo "none" > "$SCHED" 2>/dev/null || true
        else
            echo "mq-deadline" > "$SCHED" 2>/dev/null || true
        fi
        echo "  $name 调度器: $(cat "$SCHED" 2>/dev/null)"
    fi
    NR_REQ="$dev/queue/nr_requests"
    [ -f "$NR_REQ" ] && echo 256 > "$NR_REQ" 2>/dev/null || true
done

# ============================================================
# 6. 网络优化（BBR + 大缓冲，适配实时视频流）
# ============================================================
echo ""
echo "[6/8] 网络优化..."
modprobe tcp_bbr 2>/dev/null || true
if grep -q "bbr" /proc/sys/net/ipv4/tcp_available_congestion_control 2>/dev/null; then
    echo "bbr" > /proc/sys/net/ipv4/tcp_congestion_control 2>/dev/null || true
    echo "  拥塞控制: $(cat /proc/sys/net/ipv4/tcp_congestion_control)"
fi
echo 16777216 > /proc/sys/net/core/rmem_max 2>/dev/null || true
echo 16777216 > /proc/sys/net/core/wmem_max 2>/dev/null || true
echo 262144 > /proc/sys/net/core/rmem_default 2>/dev/null || true
echo 262144 > /proc/sys/net/core/wmem_default 2>/dev/null || true
echo "4096 87380 16777216" > /proc/sys/net/ipv4/tcp_rmem 2>/dev/null || true
echo "4096 65536 16777216" > /proc/sys/net/ipv4/tcp_wmem 2>/dev/null || true
echo 5000 > /proc/sys/net/core/netdev_max_backlog 2>/dev/null || true
echo 5000 > /proc/sys/net/core/somaxconn 2>/dev/null || true
echo 3 > /proc/sys/net/ipv4/tcp_fastopen 2>/dev/null || true
echo "  TCP缓冲 rmem_max=$(cat /proc/sys/net/core/rmem_max) somaxconn=$(cat /proc/sys/net/core/somaxconn) fastopen=$(cat /proc/sys/net/ipv4/tcp_fastopen)"

# ============================================================
# 7. 进程优先级优化（提升 uvicorn 推理进程）
# ============================================================
echo ""
echo "[7/8] 进程优先级优化..."
UVICORN_PID=$(pgrep -f "uvicorn app.main" | head -1)
if [ -n "$UVICORN_PID" ]; then
    renice -n -5 -p "$UVICORN_PID" 2>/dev/null || true
    taskset -pc "0-$((NCPU - 1))" "$UVICORN_PID" 2>/dev/null || true
    ionice -c 2 -n 0 -p "$UVICORN_PID" 2>/dev/null || true
    echo "  uvicorn (PID=$UVICORN_PID) nice=$(ps -p "$UVICORN_PID" -o ni= 2>/dev/null | tr -d ' ') 亲和性=0-$((NCPU-1)) IO=best-effort-high"
else
    echo "  uvicorn 进程未找到，跳过(服务启动后可重跑本脚本)"
fi

# ============================================================
# 8. systemd 服务优化（资源限制 + CUDA 库路径 + 自动重启）
# ============================================================
echo ""
echo "[8/8] systemd 服务优化..."
SERVICE_FILE="/etc/systemd/system/lab-safety-backend.service"
if [ -f "$SERVICE_FILE" ]; then
    cp "$SERVICE_FILE" "${SERVICE_FILE}.bak.$(date +%s)"
    grep -q "LimitNOFILE" "$SERVICE_FILE" || sed -i '/\[Service\]/a LimitNOFILE=65536' "$SERVICE_FILE"
    grep -q "^Nice" "$SERVICE_FILE" || sed -i '/\[Service\]/a Nice=-5' "$SERVICE_FILE"
    grep -q "IOSchedulingClass" "$SERVICE_FILE" || sed -i '/\[Service\]/a IOSchedulingClass=2\nIOSchedulingPriority=0' "$SERVICE_FILE"
    grep -q "CPUWeight" "$SERVICE_FILE" || sed -i '/\[Service\]/a CPUWeight=100' "$SERVICE_FILE"
    grep -q "Restart=" "$SERVICE_FILE" || sed -i '/\[Service\]/a Restart=always\nRestartSec=3' "$SERVICE_FILE"
    # CUDA/cuDNN 运行时库路径（onnxruntime-gpu 需要 libcudart/libcudnn）
    grep -q "LD_LIBRARY_PATH" "$SERVICE_FILE" || sed -i '/\[Service\]/a Environment="LD_LIBRARY_PATH=/usr/local/cuda/lib64:/usr/lib/aarch64-linux-gnu"' "$SERVICE_FILE"
    systemctl daemon-reload
    echo "  已优化服务配置并重载 daemon"
else
    echo "  服务文件不存在: $SERVICE_FILE (跳过)"
fi

# ============================================================
# 持久化配置（重启后自动生效）
# ============================================================
echo ""
echo "=== 持久化系统参数 ==="

# (a) sysctl 参数
SYSCTL_CONF="/etc/sysctl.d/99-jetson-optimize.conf"
cat > "$SYSCTL_CONF" << 'EOF'
# Jetson Orin Nano 实验室安全检测系统 - 系统优化参数
vm.swappiness = 10
vm.dirty_background_ratio = 10
vm.dirty_ratio = 20
vm.vfs_cache_pressure = 50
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
net.ipv4.tcp_keepalive_time = 600
net.ipv4.tcp_keepalive_probes = 3
net.ipv4.tcp_keepalive_intvl = 10
EOF
sysctl -p "$SYSCTL_CONF" >/dev/null 2>&1 || true
echo "  已写入: $SYSCTL_CONF"

# (b) CPU/GPU governor 持久化（tmpfiles.d 开机写 sysfs）
CPU_CONF="/etc/tmpfiles.d/jetson-perf.conf"
{
    echo "# Jetson 性能模式: CPU 全核 performance + GPU performance"
    for i in $(seq 0 $((NCPU - 1))); do
        echo "w /sys/devices/system/cpu/cpu$i/cpufreq/scaling_governor - - - - performance"
    done
    echo "w /sys/kernel/mm/transparent_hugepage/enabled - - - - always"
} > "$CPU_CONF"
echo "  已写入: $CPU_CONF"

# (c) 开机自动锁定最高时钟（jetson_clocks 不持久，需 systemd 服务）
PERF_SERVICE="/etc/systemd/system/jetson-maxperf.service"
cat > "$PERF_SERVICE" << EOF
[Unit]
Description=Jetson Orin max performance (nvpmodel ${MAXPM} + jetson_clocks)
After=multi-user.target nvfancontrol.service
Wants=multi-user.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=${NVPMODEL} -m ${MAXPM}
ExecStart=${JETSON_CLOCKS}

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable jetson-maxperf.service >/dev/null 2>&1 || true
echo "  已创建并启用开机锁频服务: jetson-maxperf.service"

echo ""
echo "=========================================="
echo "Jetson 系统级优化完成！"
echo "=========================================="
echo "优化摘要:"
echo "  - 电源: nvpmodel mode $MAXPM (最高功耗) + jetson_clocks 锁定最高频"
echo "  - CPU: $NCPU 核全部 performance"
echo "  - GPU: ga10b governor=performance, min_freq=max_freq (满频推理)"
echo "  - 内存: swappiness=10, THP=always, vfs_cache_pressure=50"
echo "  - 网络: BBR + 16MB TCP 缓冲"
echo "  - 进程: uvicorn nice=-5, IO 高优先, 全核亲和"
echo "  - 服务: LimitNOFILE=65536, Nice=-5, CPUWeight=100, CUDA库路径, 自动重启"
echo "  - 持久化: sysctl.d + tmpfiles.d + jetson-maxperf.service(开机锁频)"
echo ""
echo "日志: $LOG_FILE"
