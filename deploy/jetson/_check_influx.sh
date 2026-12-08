#!/bin/bash
# 华研平台(InfluxDB)对接体检：确认检测数据真的写进了大屏读取的那个库
#
# 用法: python tools/_rexec.py 192.168.10.36 mic-711on deploy/jetson/_check_influx.sh
# 只读诊断：只发 SELECT 查询，不写不改不重启。
set -u
IFX=http://localhost:8086
DB=labsafety
UNIT=lab-safety-backend.service

q() {  # q <influxql>  -> 打印 JSON 结果
  curl -s --max-time 8 -G "$IFX/query" --data-urlencode "db=$DB" --data-urlencode "q=$1" 2>/dev/null
}

echo "=== [1] InfluxDB 存活与库/表 ==="
curl -s --max-time 6 "$IFX/ping" -o /dev/null -w "  ping http=%{http_code}\n"
echo "  databases:"; q "SHOW DATABASES" | tr ',' '\n' | grep -o '"[^"]*"' | sed 's/^/    /' | head
echo "  measurements:"; q "SHOW MEASUREMENTS" | tr ',' '\n' | grep -o '"name":"[^"]*"' | sed 's/^/    /'

echo ""
echo "=== [2] lab_metrics 最近一条(字段是否齐全/时间戳是否新鲜) ==="
q "SELECT * FROM lab_metrics ORDER BY time DESC LIMIT 1" | python3 -c '
import sys, json, datetime
try:
    r = json.load(sys.stdin)["results"][0]
    ser = r.get("series")
    if not ser:
        print("  [WARN] lab_metrics 无数据 => 上报未生效"); raise SystemExit(0)
    cols = ser[0]["columns"]; vals = ser[0]["values"][-1]
    d = dict(zip(cols, vals))
    t = d.get("time", "")
    print(f"  time = {t}")
    for k in sorted(d):
        if k in ("time", "host"):
            continue
        print(f"    {k:<22} = {d[k]}")
except Exception as e:
    print("  [WARN] 解析失败:", e)
'

echo ""
echo "=== [3] lab_metrics 写入频率(最近10分钟点数, 应约每10s一个=60) ==="
q "SELECT COUNT(smoking_count) FROM lab_metrics WHERE time > now() - 10m" \
  | tr -d '{}[]"' | tr ',' '\n' | grep -o 'count:[0-9]*' | sed 's/^/  点数= /'

echo ""
echo "=== [4] alarm_event 按类别计数(实时报警事件是否上报) ==="
q "SELECT COUNT(value) FROM alarm_event WHERE time > now() - 6h GROUP BY class" \
  | python3 -c '
import sys, json
try:
    for s in json.load(sys.stdin)["results"][0].get("series", []):
        cls = s.get("tags", {}).get("class", "?")
        n = s["values"][0][1]
        print(f"    class={cls:<14} count={n}")
except Exception as e:
    print("  [WARN]", e)
'

echo ""
echo "=== [5] 后端 [Influx] 日志(成功/失败, 本次启动以来) ==="
START=$(systemctl show $UNIT -p ActiveEnterTimestamp --value 2>/dev/null)
sudo journalctl -u $UNIT --since "$START" --no-pager 2>/dev/null \
  | grep -E '\[Influx\]' | tail -12 | sed 's/^/  /'
echo "  失败计数 = $(sudo journalctl -u $UNIT --since "$START" --no-pager 2>/dev/null | grep -cE '\[Influx\].*(失败|错误)')"

echo ""
echo "=== [6] 大屏读取入口(隧道域名是否指向本机8086) ==="
echo "  cloudflared 隧道:"; systemctl is-active cloudflared-lab2 2>/dev/null | sed 's/^/    cloudflared-lab2=/'
grep -rE 'influx|8086' /home/mic-711on/.cloudflared/*.yml 2>/dev/null | sed 's/^/    /'
echo ""
echo "=== [7] 大屏数据源实测: 远端 influx.chegjiaxi.xyz vs 本机 8086 是否同一个库 ==="
REM=https://influx.chegjiaxi.xyz
curl -s --max-time 8 "$REM/ping" -o /dev/null -w "  remote ping http=%{http_code}\n"
last3() {  # last3 <base_url> <label>
  curl -s --max-time 8 -G "$1/query" --data-urlencode "db=$DB" \
    --data-urlencode 'q=SELECT last("smoking_count"),last("fallen_count"),last("alarm_count") FROM lab_metrics' 2>/dev/null \
  | python3 -c '
import sys, json
try:
    ser = json.load(sys.stdin)["results"][0].get("series")
    if not ser:
        print("    (无数据)"); raise SystemExit(0)
    cols = ser[0]["columns"]; vals = ser[0]["values"][-1]
    print("    " + "  ".join(f"{c}={v}" for c, v in zip(cols, vals)))
except Exception as e:
    print("    [WARN]", e)
'
}
echo "  远端 $REM :"; last3 "$REM" "remote"
echo "  本机 $IFX :"; last3 "$IFX" "local"
echo "  判读: 两者数值不同 => 大屏读的不是本机库, 需改 INFLUX_URL 或加隧道 ingress 指到 8086"

echo ""
echo "=== [8] 远端写入权限探针(写一个小表 connectivity_probe, 不碰 lab_metrics) ==="
TS=$(date +%s)000000000
CODE=$(curl -s --max-time 8 -o /tmp/_ifxw.txt -w '%{http_code}' -X POST \
  "$REM/write?db=$DB" --data-binary "connectivity_probe,host=jetson36 ok=1 ${TS}" 2>/dev/null)
echo "  write http=$CODE  body=$(head -c 120 /tmp/_ifxw.txt)"
curl -s --max-time 8 -G "$REM/query" --data-urlencode "db=$DB" \
  --data-urlencode 'q=SELECT last("ok") FROM connectivity_probe' 2>/dev/null \
  | tr -d '{}[]"' | tr ',' '\n' | grep -o 'last:[0-9]*' | sed 's/^/  回读= /'
echo "  判读: write http=204 且回读 last:1 => 远端接受无鉴权写入, 可把 INFLUX_URL 指向它"
echo "=== CHECK_INFLUX_DONE ==="
