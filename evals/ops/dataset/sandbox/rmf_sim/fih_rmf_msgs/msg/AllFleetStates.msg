# 全部機器人的狀態清單，發布於 /all_fleet_states（原 /all_fleet_states_json），取代原本 JSON 陣列字串。
# registry 每 1 秒發布：名冊裡曾經回報過的每一台都放，包括已逾時的（快取從不清除），依 robots.yaml 的順序。
# distribute 訂閱，用 age_sec 算心跳、判斷在線與除名。

fih_rmf_msgs/TrackedRobotState[] robots
