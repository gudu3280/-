#!/bin/bash
# 查看检测流连接的访问路径判别日志
sudo journalctl -u lab-safety-backend --since "15 min ago" --no-pager 2>/dev/null | grep -E "访问路径|开始检测流|客户端断开|拒绝并发" | tail -15
echo "LOG_DONE"
