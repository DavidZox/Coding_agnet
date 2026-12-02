# 一台車手上那一筆工作項的讓路順序，為 FleetStates.msg、FleetPredictionPlans.msg 的元素（2026-11-30 起，整合 6-1b）。
# 自動調度的 H（tuning.yaml 的 auto_dispatch.task_priority）開著時，supervisor 要計畫時從 RM 的快照（/resource_states 的 items）
# 取「這次請求的車隊裡、手上拿著工作項（held）」的車，放進 /predictor_input；predictor 照抄到 /fleet_prediction_plans；
# scheduler 照（priority 大的先, requested_at 早的先, item_id）決定兩台碰到時誰讓（設計文件 docs/design/resource_monitor/README.md
# 7.26、7.27 節）。H 關著時是空陣列。
string robot_id        # 拿著它的那台
string item_id         # 工作項 id（ResourceWorkItem.item_id）
int32 priority         # 工作項的優先順序（ResourceWorkItem.priority：distribute 的權重，工作包的 priority + 1；不加等待時間）
float64 requested_at   # 第一次配到車、申請目標站的時間（ResourceWorkItem.requested_at，distribute 的 node clock，秒）
