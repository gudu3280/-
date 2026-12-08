#!/bin/bash
# GET-range 实测 box.com wheel 是否存活（HEAD 在 box.com 常返回404）
U117="https://nvidia.box.com/shared/static/zostg6agm00fb6t5uisw51qi6kpcuwzd.whl"
U118="https://nvidia.box.com/shared/static/3fechcaiwbtblznlchl6dh8uuat3dp5r.whl"

test_url() {
  local ver="$1" url="$2"
  echo "=== [$ver] GET-range 前4KB ==="
  curl -sL --max-time 45 -r 0-4096 -o /tmp/orttest.bin \
       -w 'code=%{http_code} type=%{content_type} size=%{size_download}\n' "$url"
  echo "  文件类型: $(file -b /tmp/orttest.bin 2>/dev/null)"
  echo "  前16字节(hex): $(head -c 16 /tmp/orttest.bin | xxd -p 2>/dev/null)"
  echo "  是否ZIP(PK头): $(head -c 2 /tmp/orttest.bin | grep -q 'PK' && echo YES || echo NO)"
}

test_url "1.17.0/py3.8" "$U117"
test_url "1.18.0/py3.8" "$U118"
echo "=== GETTEST_DONE ==="
