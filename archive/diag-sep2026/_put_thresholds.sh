#!/bin/bash
# P0-A: 走 API 统一阈值(内存单例+磁盘一致), 消除重启漂移
# 目标值 = config.py 默认值; tool_conf=0.20(config默认, 覆盖俯拍万用表实测分0.246)
echo "=== PUT 统一阈值 ==="
curl -s -X PUT http://127.0.0.1:8000/api/detection/thresholds \
  -H "Content-Type: application/json" \
  -d '{"class_thresholds":{"0":0.50,"1":0.35,"2":0.35,"3":0.40,"4":0.35,"5":0.50,"6":0.50,"7":0.40,"8":0.50,"9":0.50,"10":0.50},"ensemble_tool_conf":0.20}'
echo ""
echo "=== GET 验证(内存单例当前值) ==="
curl -s http://127.0.0.1:8000/api/detection/thresholds
echo ""
echo "=== 盘上 thresholds.json ==="
cat /home/mic-711on/shi_yan_shi_an_qun1/backend/data/thresholds.json
echo "PUT_DONE"
