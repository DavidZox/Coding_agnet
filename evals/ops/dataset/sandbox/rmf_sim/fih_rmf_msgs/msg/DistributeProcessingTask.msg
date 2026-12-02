# distribute 快照裡處理中（processing）的一筆任務，為 DistributeUiState.msg 的元素。

string id
string type
string robot      # 配到的機器人；還沒配到時是空字串（原 JSON 的 null）
string station    # 站名（拓譜圖有名稱時換成名稱，否則是 id）
