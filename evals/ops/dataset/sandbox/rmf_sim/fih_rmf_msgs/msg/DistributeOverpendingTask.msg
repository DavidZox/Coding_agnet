# distribute 快照裡 OverPending 佇列的一筆任務，為 DistributeUiState.msg 的元素。

string id
float64 wait   # 進 OverPending 後的秒數，小數 1 位；還沒記開始時間時是 0
string reason          # 2026-12-05 起，平台遙控 1b-2a：為什麼進來：auth_timeout（車沒回應授權）、wait_timeout（排太久）
string robot           # 配到或指定的那台（assigned_to）；沒有是空字串
bool held              # 停住：指定的那台被除名，等它回來或有人刪掉（不照冷卻的秒數回去）
float64 cooldown_sec   # 冷卻多久回去重排（resource_allocator.threshold_recovery_sec）；停住的是 0
