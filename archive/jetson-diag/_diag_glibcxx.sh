#!/bin/bash
# 诊断 GLIBCXX_3.4.29 缺失问题：系统 libstdc++ 版本 / 是否有更新副本 / apt 候选
echo "=== A) 系统 libstdc++.so.6 的最高 GLIBCXX ==="
for f in /usr/lib/aarch64-linux-gnu/libstdc++.so.6 /lib/aarch64-linux-gnu/libstdc++.so.6; do
  if [ -e "$f" ]; then
    real=$(readlink -f "$f")
    echo "-- $f -> $real --"
    strings "$real" 2>/dev/null | grep -E '^GLIBCXX_[0-9]' | sort -V | tail -6
  fi
done

echo ""
echo "=== B) 在常见目录查找含 GLIBCXX_3.4.29+ 的 libstdc++.so.6 ==="
FOUND29=""
for root in /usr /lib /opt /home; do
  while read -r f; do
    real=$(readlink -f "$f" 2>/dev/null || echo "$f")
    [ -f "$real" ] || continue
    if strings "$real" 2>/dev/null | grep -q 'GLIBCXX_3.4.29'; then
      echo "  OK-29: $f -> $real"
      FOUND29="$real"
    fi
  done < <(find "$root" -name 'libstdc++.so.6*' 2>/dev/null)
done
[ -z "$FOUND29" ] && echo "  (系统中未找到含 3.4.29 的 libstdc++)"

echo ""
echo "=== C) GCC 工具链 ==="
gcc --version 2>/dev/null | head -1
echo "gcc 目录:"; ls -d /usr/lib/gcc/aarch64-linux-gnu/* 2>/dev/null

echo ""
echo "=== D) apt libstdc++6 现状/候选 ==="
apt-cache policy libstdc++6 2>/dev/null | head -14

echo ""
echo "=== E) 是否已配置 ubuntu-toolchain-r PPA ==="
grep -rl 'ubuntu-toolchain-r' /etc/apt/sources.list.d/ 2>/dev/null || echo "  未配置"

echo ""
echo "=== F) 网络: ppa.launchpadcontent.net 可达性 ==="
curl -sI --max-time 12 -o /dev/null -w 'launchpad code=%{http_code}\n' "https://ppa.launchpadcontent.net/" 2>&1 || echo "  launchpad 不可达"
echo "=== DIAG_GLIBCXX_DONE ==="
