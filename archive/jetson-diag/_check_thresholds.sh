#!/bin/bash
# 板端校验: 部署后的 config.py CLASS_THRESHOLDS 实际值 + 后端服务状态
BASE=/home/mic-711on/shi_yan_shi_an_qun1
cd $BASE/backend || exit 1
./venv/bin/python -c "from app.config import CLASS_THRESHOLDS as C, ENSEMBLE_TOOL_CONF as E; print('board CLASS_THRESHOLDS:', C); print('board ENSEMBLE_TOOL_CONF:', E)"
echo "service: $(systemctl is-active lab-safety-backend)"
echo "=== CHECK_THRESHOLDS_DONE ==="
