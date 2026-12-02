# distribute 快照裡一台機器人的狀態，為 DistributeUiState.msg 的元素（只有啟動時名冊裡的機器人）。
# 原 JSON 的 robots 是以 robot_id 為鍵的物件；值是 null 的欄位，在這裡用 has_* 旗標表示。

string robot_id
string state               # "duty"：手上有任務（配對到放開）；"standby"：沒有（2026-11-16 起跟著手上的任務）
string real_state          # 在線時是機器人回報的 sequence.state；其他是 "OFFLINE"
string last_task_id        # 手上的那一筆；沒有時是 "None"（2026-11-16 起；之前是最後 confirm 的任務）
string status              # "ONLINE" 或 "OFFLINE"
bool has_last_known        # 這台在 distribute 的機器人狀態表裡時為 true；false 時下面兩個欄位是原 JSON 的 null
string last_known_state    # 最後一次回報的 sequence.state
float64 delay              # 距上次心跳的秒數，小數 1 位
bool has_position          # 在線時為 true；false 時下面五個欄位是原 JSON 的 null
float64 x
float64 y
float64 theta
string current_edge
string target_id
string reserved_for        # 保留給哪個工作包（平台格式，2026-11-16 起）；沒有時是空字串
