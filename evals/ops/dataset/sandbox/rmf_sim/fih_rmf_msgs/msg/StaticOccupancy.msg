# 停著的車佔的一個點或路段（靜態佔用），為 FleetStates.msg、FleetPredictionPlans.msg 的元素（2026-11-26 起，整合 4-1b）。
# supervisor 要計畫時，從 RM 的快照（/resource_states 的 occupancies）取「不在這次請求的車隊裡」的車，放進 /predictor_input；
# predictor 照抄到 /fleet_prediction_plans；scheduler 當成從這一則的現在時間起、hold_ms 那麼久不會動、不會被延後的預約
# （設計文件 docs/design/resource_monitor/README.md 7.6 節）。
string robot_id    # 停著的那台
string kind        # node（點）或 edge（路段）
string node_id     # kind 是 node：點的 id；edge：空字串
string from_id     # kind 是 edge：路段的一端（RM 的 resource_id，也就是機器人回報的 current_edge "a->b" 的 a）；node：空字串
string to_id       # kind 是 edge：另一端（b）；scheduler 兩個方向都算；node：空字串
string activity    # RM 的四類（moving、idle、working、stalled；停著、手上有工作項還沒出發的是 moving）；只顯示，排程不看
int64 hold_ms      # 從這一則的現在時間起佔多久（毫秒；tuning.yaml 的 supervisor.static_hold_ms）
