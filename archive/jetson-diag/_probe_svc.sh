#!/bin/bash
# 运行系统优化脚本前的现场勘查（只读）
echo "=== A) lab-safety-backend.service 定义 (systemctl cat) ==="
systemctl cat lab-safety-backend.service 2>/dev/null || echo "  (cat 失败/无此服务)"

echo ""
echo "=== B) 服务状态 ==="
systemctl is-active lab-safety-backend.service 2>/dev/null
systemctl status lab-safety-backend.service --no-pager 2>/dev/null | head -8

echo ""
echo "=== C) 是否已有 drop-in 覆盖 ==="
ls -la /etc/systemd/system/lab-safety-backend.service.d/ 2>/dev/null || echo "  无 drop-in 目录"

echo ""
echo "=== D) CUDA 库是否在默认 ld.so 路径 (决定服务是否必须 LD_LIBRARY_PATH) ==="
ldconfig -p 2>/dev/null | grep -E 'libcudart\.so\.11\.0|libcudnn\.so\.8' | head
echo "  ld.so.conf.d 里 cuda/tegra 相关:"
grep -rhoE '/[^ ]*cuda[^ ]*|/[^ ]*tegra[^ ]*' /etc/ld.so.conf.d/ 2>/dev/null | sort -u | head

echo ""
echo "=== E) nginx 与前端目录 ==="
systemctl is-active nginx 2>/dev/null || echo "  nginx 非 active"
ls -la /var/www/html/ 2>/dev/null | head -12

echo ""
echo "=== F) uvicorn 进程 & venv python ==="
pgrep -af "uvicorn app.main" 2>/dev/null || echo "  无 uvicorn 进程"
echo "  venv python: $(ls /home/mic-711on/shi_yan_shi_an_qun1/backend/venv/bin/python* 2>/dev/null | head -1)"
echo "=== PROBE_SVC_DONE ==="
