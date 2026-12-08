#!/bin/bash
# 拉取后端 [PROF] 分相耗时探针日志：定位单链路"周期性冻结"卡在 produce / send / gap 哪一段。
# produce=纯后端计算(取帧+推理+process+渲染)  send=await send_json(隧道背压)  gap=后端生产节奏
set -u
SVC=lab-safety-backend.service
echo "=== [1] [PROF] 周期汇总(每100帧一行) 最近 ==="
sudo journalctl -u "$SVC" --since "-10min" --no-pager 2>/dev/null | grep -E '\[PROF\] n=' | tail -n 40
echo ""
echo "=== [2] send_json 阻塞告警(>150ms) 最近 ==="
sudo journalctl -u "$SVC" --since "-10min" --no-pager 2>/dev/null | grep -E '\[PROF\] send_json阻塞' | tail -n 40
echo ""
echo "=== [3] 计数 ==="
ALL=$(sudo journalctl -u "$SVC" --since "-10min" --no-pager 2>/dev/null | grep -E '\[PROF\]')
echo "  汇总行数: $(echo "$ALL" | grep -c 'n=')"
echo "  send阻塞告警数: $(echo "$ALL" | grep -c 'send_json阻塞')"
echo "PROF_PULL_DONE"
