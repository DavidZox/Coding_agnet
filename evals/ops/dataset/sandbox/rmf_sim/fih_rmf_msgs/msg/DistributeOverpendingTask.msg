# distribute 快照裡 OverPending 佇列的一筆任務，為 DistributeUiState.msg 的元素。

string id
float64 wait   # 進 OverPending 後的秒數，小數 1 位；還沒記開始時間時是 0
