# distribute 的畫面快照，發布於 /distribute_ui_state，取代原本 JSON 物件字串。
# distribute 每個週期（resource_allocator.timer_period_sec，預設 0.5 秒）發布；orchestrtor、web_console 訂閱。
# 原 JSON 的 params（初值 {}，從不寫入）不放進訊息。

int64 step_counter         # 快照被組出的次數
string state               # REPORT、UPDATE、GROUP、EVALUATION、PRIORITIZATION、AUTHORIZATION
string[] events            # 最近 10 筆 "[HH:MM:SS] 訊息"
fih_rmf_msgs/DistributeBufferTask[] buffer_tasks
fih_rmf_msgs/DistributeRawTask[] raw_tasks
fih_rmf_msgs/DistributeOverpendingTask[] overpending_tasks
fih_rmf_msgs/DistributeProcessingTask[] processing_tasks
fih_rmf_msgs/DistributeRobotState[] robots   # 依名冊順序
