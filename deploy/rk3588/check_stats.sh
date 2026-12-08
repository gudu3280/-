PY=/home/orangepi/Desktop/shi_yan_shi_an_qun1/backend/venv/bin/python
$PY - <<'EOF'
import sqlite3, json
c = sqlite3.connect("/home/orangepi/Desktop/shi_yan_shi_an_qun1/backend/data/detection.db")
print("== daily_statistics all rows ==")
for row in c.execute("select date, total_count, danger_count, category_stats from daily_statistics order by date"):
    print(row[0], "total=", row[1], "danger=", row[2], "cats=", row[3])
print("== detection_records flame by date ==")
for row in c.execute("select date(timestamp), class_name_zh, count(*) from detection_records group by 1,2 order by 1"):
    print(row)
EOF
echo "== influx last =="
curl -s 'http://127.0.0.1:8086/query?db=labsafety&q=SELECT+last(flame_count),last(no_helmet_count),last(alarm_count)+FROM+lab_metrics'
