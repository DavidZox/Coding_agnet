# 車隊狀態清單，取代原本 JSON 陣列字串（std_msgs/String）的兩個 topic：
#   /fleet_states（原 /fleet_states_json）：registry 每 1 秒發布，只放在線而且 sequence.state 是 "running" 的機器人；supervisor 訂閱
#   /predictor_input：supervisor 發布（第一次的快照與重排請求）；predictor 訂閱
# 每台一筆 RobotState，依 robots.yaml 的順序。
# /predictor_input：supervisor 會把 sequence.timestamp 改成 current_state.sim_timestamp×1000（毫秒；2026-11-26 起第一次也改，之前只有重排時），
# sequence.workstations 可能已剪掉做完的站點。

fih_rmf_msgs/RobotState[] robots
fih_rmf_msgs/StaticOccupancy[] occupancies   # 2026-11-26 起（整合 4-1b）：停著的車（靜態佔用），只有 /predictor_input 有；registry 發的 /fleet_states 是空陣列
string request_id                            # 2026-11-26 起（整合 4-1b2）：只有 /predictor_input 有：supervisor 這一次請求的 id（「<run>-<序號>」），
                                             # predictor 照抄到計畫的 header（PlanHeader.request_id）；registry 發的 /fleet_states 是空字串
fih_rmf_msgs/YieldOrder[] yield_orders       # 2026-11-30 起（整合 6-1b）：只有 /predictor_input 有：自動調度的 H 開著時，車隊裡手上拿著工作項的車的讓路順序；
                                             # H 關著、registry 發的 /fleet_states 是空陣列
