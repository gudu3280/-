#!/bin/bash
# 板端验证运行时阈值 API: GET 默认 -> PUT 修改 -> GET 确认+持久化文件 -> 还原
B=http://127.0.0.1:8000/api/detection/thresholds
echo "== 1. GET 默认 =="
curl -s $B
echo; echo "== 2. PUT fall=0.6, v13conf=0.25 =="
curl -s -X PUT $B -H 'Content-Type: application/json' \
  -d '{"class_thresholds": {"5": 0.6}, "ensemble_tool_conf": 0.25}'
echo; echo "== 3. GET 确认 =="
curl -s $B
echo; echo "== 4. 持久化文件 =="
cat /home/mic-711on/shi_yan_shi_an_qun1/backend/data/thresholds.json
echo; echo "== 5. detector 读到新 v13 阈值 =="
cd /home/mic-711on/shi_yan_shi_an_qun1/backend
./venv/bin/python -c "
from app.services.runtime_thresholds import get_class_thresholds, get_ensemble_tool_conf
print('ct[5]=', get_class_thresholds()[5], 'etc=', get_ensemble_tool_conf())"
echo "== 6. 还原默认 =="
curl -s -X PUT $B -H 'Content-Type: application/json' \
  -d '{"class_thresholds": {"5": 0.5}, "ensemble_tool_conf": 0.2}'
echo; echo "== 7. 经 nginx(80) 读写(前端实际路径) =="
curl -s http://127.0.0.1:80/api/detection/thresholds
echo
curl -s -X PUT http://127.0.0.1:80/api/detection/thresholds -H 'Content-Type: application/json' \
  -d '{"class_thresholds": {"5": 0.45}}'
echo
curl -s http://127.0.0.1:80/api/detection/thresholds
echo; echo "== 8. 还原 5=0.5 =="
curl -s -X PUT http://127.0.0.1:8000/api/detection/thresholds -H 'Content-Type: application/json' \
  -d '{"class_thresholds": {"5": 0.5}}'
echo; echo "== 9. 服务健康 =="
systemctl is-active lab-safety-backend
curl -s -o /dev/null -w "http=%{http_code}\n" http://127.0.0.1:8000/api/camera/list
echo "DONE"
