#!/bin/bash
# 板端确认 hires(1280) 会话加载状态
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1
./venv/bin/python - <<'PY'
from app.services.detector import get_detector
det = get_detector()
print("main:", det.input_size, "tool:", det.tool_input_size,
      "hires_session:", det.hires_session is not None, "hires:", det.hires_input_size)
PY
echo "--- journal ensemble lines ---"
journalctl -u lab-safety-backend --since "-10 min" --no-pager 2>/dev/null | grep -iE "ensemble|高分" | tail -6
echo "DONE"
