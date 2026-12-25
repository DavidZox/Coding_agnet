# 刪除工作包的要求，發布於 /cancel_work_package，取代原本 std_msgs/String（data 是工作包 id）。
# web_console 收到 DELETE /api/work_packages/{id}（2026-12-08 起也有 admin 的強制取消 POST /api/work_packages/{id}/force_cancel）、
# dispatch_api 收到平台的 R4（2026-11-18 起）時發布；orchestrtor 訂閱，停止派工：
# 執行中、等處置的（平台格式、自動開的）轉成已取消、留在清單，已經結束的從清單移除（orchestrator.py 的 cancel_package；2026-12-19 起沒有舊格式了）。

string package_id   # 前後的空白會被 orchestrtor 去掉；空字串不處理
# 2026-12-08 起（平台遙控的 1c-2，Q189 甲）：為什麼、誰取消的；orchestrtor 把 reason 帶進 cancelled 事件（dispatch_api 轉給平台），三個都記進事件 log
string reason       # 平台 R4 的 reason、網頁 ✕ 的原因（可以空白）；強制取消是「調度系統網頁的強制取消（帳號）：原因」
string actor        # R4 的 X-Actor、網頁登入的帳號
string actor_role   # R4 的 X-Actor-Role、網頁登入的角色
