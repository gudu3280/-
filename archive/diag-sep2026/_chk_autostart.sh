#!/bin/bash
# 只读诊断: 后端/隧道服务是否开机自启 + 当前活跃状态
echo "=== lab-safety-backend ==="
echo -n "  enabled: "; systemctl is-enabled lab-safety-backend.service 2>&1
echo -n "  active:  "; systemctl is-active lab-safety-backend.service 2>&1
echo "=== cloudflared-lab2 (lab2 隧道) ==="
echo -n "  enabled: "; systemctl is-enabled cloudflared-lab2.service 2>&1
echo -n "  active:  "; systemctl is-active cloudflared-lab2.service 2>&1
echo "=== nginx ==="
echo -n "  enabled: "; systemctl is-enabled nginx.service 2>&1
echo -n "  active:  "; systemctl is-active nginx.service 2>&1
echo "=== 全部 enabled 服务里相关项 ==="
systemctl list-unit-files --type=service --state=enabled --no-pager 2>/dev/null | grep -Ei "lab|cloudflared|nginx|influx"
