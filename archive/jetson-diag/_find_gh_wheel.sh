#!/bin/bash
# 查 ultralytics/assets 的 GitHub release 里是否有 JP5/cp38 的 onnxruntime-gpu aarch64 wheel
echo "=== 拉取 release v0.0.0 资产清单 ==="
curl -sL --max-time 60 "https://api.github.com/repos/ultralytics/assets/releases/tags/v0.0.0" -o /tmp/rel.json
echo "  JSON 大小: $(wc -c < /tmp/rel.json) bytes"

echo ""
echo "=== 所有 onnxruntime_gpu wheel ==="
grep -oE 'https://[^"]*onnxruntime_gpu[^"]*\.whl' /tmp/rel.json | sort -u

echo ""
echo "=== 其中 cp38 (Python3.8 / JetPack5) ==="
grep -oE 'https://[^"]*onnxruntime_gpu[^"]*cp38[^"]*\.whl' /tmp/rel.json | sort -u

echo ""
echo "=== 其中 linux_aarch64 全部(看py版本分布) ==="
grep -oE 'onnxruntime_gpu-[0-9.]+-cp[0-9]+-cp[0-9]+-linux_aarch64\.whl' /tmp/rel.json | sort -u

echo ""
echo "=== 顺带: torch cp38 aarch64 (JP5) 是否存在 ==="
grep -oE 'https://[^"]*torch[^"]*cp38[^"]*linux_aarch64\.whl' /tmp/rel.json | sort -u | head
echo "=== REL_DONE ==="
