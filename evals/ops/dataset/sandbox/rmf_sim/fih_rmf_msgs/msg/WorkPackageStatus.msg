# orchestrtor 快照裡一個工作包的狀態，為 OrchestratorUiState.msg 的元素。

string package_id
string status              # "RUNNING"、"COMPLETED" 或 "CANCELLED"（2026-11-16 起：平台格式的工作包被取消）
bool loop
int64 loop_count           # has_loop_count 為 false 時無意義
bool has_loop_count        # 原 JSON 的 loop_count 是 null（循環到手動刪除）時為 false
int32 iteration            # 已跑完的輪數
int32 station_index        # 從 0 起；完成時歸 0
int32 station_count
string[] stations
bool has_current_item      # 原 JSON 的 current_item 是 null 時為 false
fih_rmf_msgs/WorkItemStatus current_item
int32 items_done
int32 items_total          # 包括前幾輪
float64 updated_at         # orchestrtor 的 node clock，秒；建立、確認完成、全部完成時更新，派工時不更新
bool platform              # 2026-11-17 起：平台格式（schema 2.0）的工作包；網頁舊格式的是 false
string task                # 平台格式的任務名稱（task）；網頁舊格式的是空字串
