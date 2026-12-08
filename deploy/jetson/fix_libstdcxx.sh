#!/bin/bash
# ============================================================
# 修复 GLIBCXX_3.4.29 缺失（onnxruntime-gpu 1.18 需要 GCC11+ 的 libstdc++）
# 方案: ubuntu-toolchain-r/test PPA 升级 libstdc++6（向后兼容，仅动这一个库）
# 自守卫: 先确认 PPA focal/arm64 存在 >=11 版 libstdc++6 再动手，否则中止不破坏系统
# ============================================================
set -u
export DEBIAN_FRONTEND=noninteractive
BASE="https://ppa.launchpadcontent.net/ubuntu-toolchain-r/test/ubuntu"

echo "=== [0] 探测 PPA focal/arm64 的 libstdc++6 版本 ==="
code=$(curl -sL --max-time 40 -o /tmp/ppa_arm64.gz -w '%{http_code}' "$BASE/dists/focal/main/binary-arm64/Packages.gz" 2>/dev/null)
echo "  http=$code  size=$(wc -c < /tmp/ppa_arm64.gz 2>/dev/null)"
if [ "$code" != "200" ]; then
  echo "  PPA arm64 Packages 不可用 → 放弃此路径(不动系统)"
  echo "=== FIX_ABORT ==="; exit 2
fi
VER=$(zcat /tmp/ppa_arm64.gz 2>/dev/null | grep -A30 '^Package: libstdc++6$' | grep -m1 '^Version:' | awk '{print $2}')
MAJ=$(echo "$VER" | grep -oE '^[0-9]+')   # 兼容 "16-20260315-..." 快照版与 "13.2.0-..." 版
echo "  PPA libstdc++6 版本: ${VER:-<无>}  (主版本=${MAJ:-?})"
if [ -z "${MAJ:-}" ] || [ "${MAJ:-0}" -lt 11 ]; then
  echo "  版本 <11 → 不含 GLIBCXX_3.4.29 → 放弃(不动系统)"
  echo "=== FIX_ABORT ==="; exit 2
fi
echo "  OK: 版本 >=11，含 GLIBCXX_3.4.29+"

echo ""
echo "=== [1] 确保 add-apt-repository 可用 ==="
command -v add-apt-repository >/dev/null 2>&1 || sudo apt-get install -y software-properties-common >/dev/null 2>&1 || true

echo "=== [2] 添加 PPA ==="
sudo add-apt-repository -y ppa:ubuntu-toolchain-r/test 2>&1 | tail -4

echo "=== [3] apt update ==="
sudo apt-get update 2>&1 | tail -6

echo "=== [4] 升级 libstdc++6 (仅此库) ==="
sudo apt-get install -y libstdc++6 2>&1 | tail -14

echo ""
echo "=== [5] 校验新 libstdc++ ==="
apt-cache policy libstdc++6 2>/dev/null | grep -E 'Installed|Candidate'
NR=$(readlink -f /usr/lib/aarch64-linux-gnu/libstdc++.so.6)
echo "  libstdc++.so.6 -> $NR"
echo "  最高 GLIBCXX:"; strings "$NR" 2>/dev/null | grep -E '^GLIBCXX_[0-9]' | sort -V | tail -5
if strings "$NR" 2>/dev/null | grep -q 'GLIBCXX_3.4.29'; then
  echo "RESULT: OK - GLIBCXX_3.4.29 已可用"
else
  echo "RESULT: FAIL - 仍缺 GLIBCXX_3.4.29"
fi
echo "=== FIX_DONE ==="
