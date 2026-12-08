#!/bin/bash
# 只读：从 elinux Jetson Zoo 解析 JetPack 5.1.2 / Python3.8 的 onnxruntime wheel 直链并检查可达性
cd /tmp
echo "=== 抓取 elinux Jetson Zoo ==="
curl -sL --max-time 45 "https://elinux.org/Jetson_Zoo" -o zoo.html
echo "  HTML 大小: $(wc -c < zoo.html) bytes"

python3 - <<'PY'
import re
html = open('/tmp/zoo.html', encoding='utf-8', errors='replace').read()
i = html.find('ONNX Runtime')
seg = html[i:i+30000] if i >= 0 else html
j = seg.find('JetPack 5.1.2')
k = seg.find('JetPack 5.1.1', j+10)
sub = seg[j:k] if (j >= 0 and k > j) else (seg[j:j+5000] if j >= 0 else '')
links = re.findall(r'href="(https://nvidia\.box\.com/shared/static/[^"]+\.whl)"', sub)
print("JP5.1.2 段 wheel 链接(按表格顺序):")
labels = ["1.17.0/py3.8","1.17.0/py3.9","1.17.0/py3.10","1.17.0/py3.11","1.17.0/py3.12",
          "1.18.0/py3.8","1.18.0/py3.9","1.18.0/py3.10","1.18.0/py3.11"]
for idx, u in enumerate(links):
    tag = labels[idx] if idx < len(labels) else f"#{idx}"
    print(f"  [{tag}] {u}")
# 写出 py3.8 的两个候选
with open('/tmp/ort_urls.txt','w') as f:
    if len(links) >= 1: f.write("1.17.0 " + links[0] + "\n")
    if len(links) >= 6: f.write("1.18.0 " + links[5] + "\n")
print("候选已写入 /tmp/ort_urls.txt")
PY

echo ""
echo "=== 候选 URL 可达性(HEAD, 跟随重定向) ==="
if [ -f /tmp/ort_urls.txt ]; then
  while read -r ver url; do
    [ -z "$url" ] && continue
    code=$(curl -sIL --max-time 30 -o /dev/null -w '%{http_code} size=%{size_download} final=%{url_effective}' "$url" 2>&1)
    echo "  [$ver] $code"
  done < /tmp/ort_urls.txt
else
  echo "  未解析到候选 URL"
fi
echo "=== FIND_DONE ==="
