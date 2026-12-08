#!/bin/bash
# 诊断 box.com wheel 下载失败原因
U117="https://nvidia.box.com/shared/static/zostg6agm00fb6t5uisw51qi6kpcuwzd.whl"

echo "=== A) wget 详细(1次,30s超时) ==="
wget --tries=1 --timeout=30 -O /tmp/t117.whl "$U117" 2>&1 | head -25
echo "wget_rc=$?"
ls -la /tmp/t117.whl 2>/dev/null

echo ""
echo "=== B) curl -L 完整GET, 打印响应头 ==="
curl -sL --max-time 45 -D /tmp/hdr.txt -o /tmp/t117c.bin "$U117" -w 'code=%{http_code} size=%{size_download} final=%{url_effective}\n' 2>&1
echo "--- 响应头(前30行) ---"
head -30 /tmp/hdr.txt 2>/dev/null
echo "--- 下载内容类型 ---"
ls -la /tmp/t117c.bin 2>/dev/null; file -b /tmp/t117c.bin 2>/dev/null
echo "前80字节:"; head -c 80 /tmp/t117c.bin 2>/dev/null | xxd 2>/dev/null | head -4

echo ""
echo "=== C) box.com 根可达性 ==="
curl -sI --max-time 20 -o /dev/null -w 'box根 code=%{http_code} time=%{time_total}s\n' "https://nvidia.box.com/" 2>&1
curl -sI --max-time 20 -o /dev/null -w 'app.box code=%{http_code} time=%{time_total}s\n' "https://app.box.com/" 2>&1

echo ""
echo "=== D) 对照: 其它国外站点可达性 ==="
curl -sI --max-time 15 -o /dev/null -w 'github code=%{http_code} time=%{time_total}s\n' "https://github.com/" 2>&1
curl -sI --max-time 15 -o /dev/null -w 'pypi.org code=%{http_code} time=%{time_total}s\n' "https://pypi.org/" 2>&1
echo "=== DIAG4_DONE ==="
