# orchestrtor 快照裡一個工作包的狀態，為 OrchestratorUiState.msg 的元素。

string package_id
string status              # "RUNNING"、"COMPLETED" 或 "CANCELLED"（2026-11-16 起：平台格式的工作包被取消）；2026-12-02 起
                           # （fail_safety 的 FS-2a）多 "PAUSED"（步驟失敗、等平台處置）、"ABORTED"（中止）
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
float64 updated_at         # orchestrtor 的 node clock，秒；工作包的狀態或進度變了就更新（建立、做完一站、全部完成、取消、接回、失效、重連的處理、暫停、中止、處置），派工時不更新
bool platform              # 2026-11-17 起：平台格式（schema 2.0）的工作包；自動開的是 false（2026-12-19 起沒有網頁舊格式了）
string task                # 平台格式的任務名稱（task）；自動開的是它的名字（回待命區等）
# 2026-12-02 起（fail_safety 的 FS-1b）：
int32 fault_restarts       # 連續換車重做幾次（換車之後有一站做完就歸零）
string replaced_robot      # 最近一次換車重做換掉的車；沒換過是空字串
string fault_held          # 不換車、在等的那台（平台格式過了第一站；2026-12-19 起沒有舊網頁的工作包了）；沒有是空字串
# 2026-12-02 起（fail_safety 的 FS-2a）：等平台處置（PAUSED）時停在哪裡；其他是空字串、false
string pause_station_id    # 停的工站 id
string pause_step_id       # 失敗的那一步
string pause_error_code    # 失敗的錯誤碼
bool pause_retryable       # 能不能重試
string pause_reason        # 為什麼停（2026-12-03 起，平台遙控的 PRC-3b）：step_failed（步驟失敗，FS-2a）、dispatch_hold（暫停派遣：遙控交接）、robot_fault（過了第一站才失效）、
                           # station_dropped（已接下的那一站被丟掉；這兩個 2026-12-07 起，FS-2b-1）、timeout（做太久，同一天起，FS-2b-2）；沒停是空字串
float64 pause_since        # 2026-12-05 起，平台遙控 1b-2a：轉暫停（PAUSED）的時間（orchestrtor 的 node clock，秒）；沒停、或接回的舊資料沒有時 0
string pause_robot         # 同上：停的時候的那台車（暫停派遣是暫停派遣的那一台，步驟失敗是這一站的車）；不知道是空字串
# 2026-12-07 起（fail_safety 的 FS-2b-2）：執行中、目前這一站還沒做完時記過做太久的段（快照的 overtime；網頁「中斷」的 S13）；沒有是空陣列
fih_rmf_msgs/OvertimeSpan[] overtime
# 2026-12-08 起（平台遙控的 1c-2，Q187 甲）：誰送的（orchestrtor 記在工作包、存進資料庫）；網頁照它決定誰能取消、處置
string source              # platform、web、auto（自動開的：回待命區、去充電、回最近的點）
string submitted_by        # 平台的 client id、網頁的帳號；自動的是空字串
# 2026-12-22 起（工作包的取消 CR-Q2 甲；規格先行）：已取消、車上還留著那一站時，拿著它的那台（這時不能從清單拿掉：等它做完，
# 或用資源監控的「放開手上的工作」）；沒有是空字串
string kept_robot
