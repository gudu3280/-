#!/bin/bash
# 确认板端 nginx 部署的前端是含"可调阈值"新版
echo "== index.html 引用的 JS =="
grep -oE 'assets/index-[A-Za-z0-9]+\.js' /var/www/html/index.html | head -1
echo "== 部署的 JS 里是否含新接口调用 detection/thresholds =="
JS=$(grep -oE 'assets/index-[A-Za-z0-9]+\.js' /var/www/html/index.html | head -1)
grep -c "detection/thresholds" "/var/www/html/$JS"
echo "== 是否含新按钮文案 保存为全局阈值 =="
grep -c "保存为全局阈值" "/var/www/html/$JS"
echo "== 是否含 v13补充阈值 滑块文案 =="
grep -c "v13补充阈值" "/var/www/html/$JS"
echo "== JS 部署时间 =="
stat -c '%y %n' "/var/www/html/$JS"
echo "DONE"
