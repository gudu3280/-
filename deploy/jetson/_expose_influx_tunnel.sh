#!/bin/bash
# 把大屏数据源域名 influx.chegjiaxi.xyz 经 lab2 隧道指向本机 InfluxDB:8086
# 让华研大屏(URL 不变)直接读到 Jetson 的实时检测统计。
#
# 步骤: 备份 -> 追加 ingress(幂等) -> 校验 -> route dns(覆盖旧CNAME) -> 重启 -> 验证 remote==local
# 用法: python tools/_rexec.py 192.168.10.36 mic-711on deploy/jetson/_expose_influx_tunnel.sh
# 可逆: 删除新增 ingress 两行 + 在老板上重新 route dns 即可还原。
set -u
CFG=/etc/cloudflared/config-lab2.yml
TID=dd91645e-5871-439f-ba1b-3211aa86507c
HOST=influx.chegjiaxi.xyz
CERT=/home/mic-711on/.cloudflared/cert.pem
DB=labsafety
UNIT=cloudflared-lab2.service

echo "=== [0] cloudflared 版本 ==="
cloudflared --version 2>&1 | sed 's/^/  /'

echo "=== [1] 备份配置 ==="
sudo cp "$CFG" "$CFG.bak.$(date +%Y%m%d%H%M%S)"
ls -1 /etc/cloudflared/config-lab2.yml* 2>/dev/null | sed 's/^/  /'

echo "=== [2] 追加 8086 ingress(幂等) ==="
if sudo grep -q "$HOST" "$CFG"; then
  echo "  已存在 $HOST ingress, 跳过"
else
  sudo awk -v h="$HOST" '
    /^[[:space:]]*-[[:space:]]*service:[[:space:]]*http_status:404/ && !ins {
      printf "  - hostname: %s\n", h
      print  "    service: http://localhost:8086"
      ins=1
    }
    { print }
  ' "$CFG" | sudo tee /tmp/_cf.new >/dev/null
  sudo cp /tmp/_cf.new "$CFG"
  echo "  已追加"
fi
echo "  --- 现配置 ---"; sudo cat "$CFG" | sed 's/^/    /'

echo "=== [3] 校验 ingress 语法 ==="
sudo cloudflared tunnel ingress validate --config "$CFG" 2>&1 | sed 's/^/  /'

echo "=== [4] 路由 DNS: $HOST -> lab2 隧道(覆盖旧 CNAME) ==="
cloudflared --origincert "$CERT" tunnel route dns --overwrite-dns "$TID" "$HOST" 2>&1 | sed 's/^/  /'

echo "=== [5] 重启隧道服务 ==="
sudo systemctl restart "$UNIT"
sleep 5
systemctl is-active "$UNIT" | sed 's/^/  active=/'

echo "=== [6] 验证: 远端域名现在是否返回本机数据 ==="
sleep 3
lastv() {
  curl -s --max-time 12 -G "$1/query" --data-urlencode "db=$DB" \
    --data-urlencode 'q=SELECT last("smoking_count"),last("fallen_count"),last("alarm_count") FROM lab_metrics' 2>/dev/null \
  | python3 -c 'import sys,json
try:
    s=json.load(sys.stdin)["results"][0].get("series")
    if not s: print("    (无数据)"); raise SystemExit
    c=s[0]["columns"]; v=s[0]["values"][-1]
    print("    "+"  ".join(f"{a}={b}" for a,b in zip(c,v)))
except Exception as e: print("    [WARN]",e)'
}
curl -s --max-time 8 "https://$HOST/ping" -o /dev/null -w "  remote ping=%{http_code}\n"
echo "  远端 https://$HOST :"; lastv "https://$HOST"
echo "  本机 http://localhost:8086 :"; lastv "http://localhost:8086"
echo "  lab2 网站仍存活(http_code): $(curl -s --max-time 8 -o /dev/null -w '%{http_code}' https://lab2.chegjiaxi.xyz/)"
echo "  判读: 远端与本机三值一致 => 对接成功, 大屏现在读的就是本机实时数据"
echo "=== EXPOSE_DONE ==="
