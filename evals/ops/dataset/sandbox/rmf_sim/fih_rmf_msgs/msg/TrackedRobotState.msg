# registry 追蹤的單台機器人狀態：最近一次收到的 RobotState，加上新鮮度。
# 為 AllFleetStates.msg 的元素。

fih_rmf_msgs/RobotState state   # 最近一次收到的 /{rid}/robot_state（state.robot_id 取自訊息內容，不是 topic 的 rid）
bool online                     # 閒置時間 < registry.timeout_threshold（預設 3.0 秒）
float64 age_sec                 # 距離上次收到的秒數（registry 的 node clock），小數 3 位
