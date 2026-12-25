# 多站點工作包，發布於 /incoming_work_packages，取代原本 JSON 物件字串。
# web_console 收到 POST /api/work_packages、dispatch_api 收到 R1 時，每個平台格式的工作包發一則；orchestrtor 訂閱，逐站拆成 /incoming_tasks。
# 2026-12-19 起（G5）只收平台格式：platform 不是 true 的 orchestrtor 不收（記 ORC_PACKAGE_REJECTED）；只有舊格式才用的欄位（assign_amr、task_type、level、
# 無限循環）照留，之後跟命名統一一起清。
# 2026-11-16 起多了平台格式（dispatch_api 送，platform 為 true）；網頁現有的派工不填最後三個欄位與站點的新欄位，行為照舊。

string task_id        # 工作包 id（orchestrtor 的 package_id）；網頁空白時填 "T-AUTO"
string task_type      # 預設 "regular"；網頁選單有 regular、charge、park
string level          # 預設 "normal"；網頁選單有 normal、middle、emergency
int64 weight          # 預設 0；原 JSON 是 null 時為 0
string assign_amr     # 指定的機器人；網頁預設 "tb1"
bool loop             # 跑完全部站點後是否從頭循環
int64 loop_count      # 循環幾輪；has_loop_count 為 false 時無意義
bool has_loop_count   # 原 JSON 的 loop_count 是 null（循環到手動刪除）時為 false
fih_rmf_msgs/WorkPackageStop[] stops
bool platform                 # 平台格式：保留機器人、只在候選機器人裡配、轉送步驟、發 /work_package_events、取消時留在清單標 CANCELLED
string task                   # 平台的 task（顯示用，跟著步驟轉送）；網頁的派工是空字串
string[] candidate_robots     # 候選機器人的 robot id（dispatch_api 依 robot_requirements 與 robots.yaml 的序號換算）；空的表示不限
# 2026-12-08 起（平台遙控的 1c-2，Q187 甲）：誰送的。沒填（空字串）時 orchestrtor 照格式推：平台格式當 platform，其他當 web
string source                 # platform（dispatch_api 的 R1）、web（網頁「任務派發」，平台格式）、auto（orchestrtor 自己開的，不經這個訊息）
string submitted_by           # 平台的 client id（R1 的 token）、網頁登入的帳號；自動的是空字串
