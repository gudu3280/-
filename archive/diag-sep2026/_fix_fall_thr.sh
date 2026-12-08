#!/bin/bash
# 证据: 板端 detector 的 v13 补充路门限来源 + 止血: fall 运行时阈值 0.26->0.50
echo "== 板端 detector.py 补充路门限来源 =="
grep -n "ensemble_tool_conf\|ENSEMBLE_TOOL_CONF" /home/mic-711on/shi_yan_shi_an_qun1/backend/app/services/detector.py
echo "== 板端 config.py ENSEMBLE_TOOL_CONF =="
grep -n "ENSEMBLE_TOOL_CONF" /home/mic-711on/shi_yan_shi_an_qun1/backend/app/config.py
echo
echo "== PUT class_thresholds: fall(5) 0.26->0.50 =="
curl -s -X PUT localhost:8000/api/detection/thresholds \
  -H 'Content-Type: application/json' \
  -d '{"class_thresholds": {"5": 0.5}}'
echo
echo "== 确认生效 =="
curl -s localhost:8000/api/detection/thresholds
