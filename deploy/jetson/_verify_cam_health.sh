#!/bin/bash
# 确认后端采集流健康(ONVIF配置变更后): 服务active + 摄像头connected + 快照可取 + 无捕获错误
CID=314e937a
echo "=== 后端服务状态 ==="
echo "  is-active: $(systemctl is-active lab-safety-backend)"

echo ""
echo "=== 摄像头连接状态 (/api/camera/$CID) ==="
curl -s --max-time 5 "http://127.0.0.1:8000/api/camera/$CID" 2>/dev/null \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print('  status=',d.get('status'),' name=',d.get('name'),' connected_at=',d.get('connected_at'))" 2>/dev/null || echo "  (查询失败)"

echo ""
echo "=== 抓快照确认采集循环存活 (连抓3次) ==="
for i in 1 2 3; do
  code=$(curl -s --max-time 6 -o /tmp/snap_$i.jpg -w '%{http_code}' "http://127.0.0.1:8000/api/camera/$CID/snapshot" 2>/dev/null)
  sz=$(wc -c </tmp/snap_$i.jpg 2>/dev/null | tr -d ' ')
  dim=$(python3 -c "import cv2;im=cv2.imread('/tmp/snap_$i.jpg');print(f'{im.shape[1]}x{im.shape[0]}' if im is not None else 'decode-fail')" 2>/dev/null)
  echo "  第$i次: HTTP=$code bytes=$sz 尺寸=$dim"
  sleep 1
done

echo ""
echo "=== 后端近期日志 (找捕获错误/断流/线程结束) ==="
sudo journalctl -u lab-safety-backend --no-pager -n 40 2>/dev/null \
  | grep -iE '捕获错误|捕获线程结束|camera|stream2|重连|断开|error|traceback' | tail -12 | sed 's/^/  /'
echo "  (若无上方输出=无捕获错误)"
echo "=== CAM_HEALTH_DONE ==="
