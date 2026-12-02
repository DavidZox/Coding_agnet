# orchestrtor 的畫面快照，發布於 /orchestrtor_ui_state，取代原本 JSON 物件字串。
# orchestrtor 每個週期（orchestrtor.timer_period_sec，預設 0.5 秒）發布；web_console 訂閱。

int64 step_counter
string[] events                              # 最近 20 筆 "[HH:MM:SS] 訊息"
fih_rmf_msgs/WorkPackageStatus[] packages    # 全部工作包，包括已完成的，依加入順序
