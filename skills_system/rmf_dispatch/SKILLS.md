# rmf_dispatch：調度系統

調度系統的工作包、站點與機器人（唯讀）：工作包的進度、機器人在做什麼與停在哪、站點的占用與排隊、資源監控的判斷與事件，場域地圖（站點、路網、交通管制區）。
不包含：容器本身的狀態、log 與啟停，ROS 2 的 node 與參數（robotics_infra）；工作目錄裡的檔案（repo_analysis）。

## 做法
- **先讀調度系統已經算好的**（rmf_status，走 web_console 的 REST），不要自己從座標、topic 推論；REST 沒有的才用 ROS2_topic_echo（電量 `/<機器人>/robot_state` 的
  `battery_level` 是 0～1；機器人回的交握 `/<機器人>/handshake_states`；機器人 id 裡的 `-` `.` `:` 在 topic 名稱換成 `_`）。
- **常見情況的做法**（照順序做，查到原因就回報）：
  - 工作包卡住／沒開始／不往下一站：`rmf_status <工作包>`（目前的工作項、機器人）→ `rmf_status --resources <機器人>`（系統的判斷：在做什麼、停滯與原因、
    工作項到哪一步、排隊與擋著的車、最近的事件）→ 要分「沒回應」還是「回 no」時，用 ROS2_topic_echo 聽 `/<機器人>/handshake_states` 幾秒。回報原因與建議。
  - 機器人在哪一站、在做什麼：`rmf_status --resources <機器人>`（位置、目標站、停滯）；站被誰占、誰在等：`rmf_status --resources <站>`。
  - 站名與 id、點的種類、管制區裡有哪些點：`rmf_status --api topology --select nodes --where 欄位=值`（或 `--select zones`）；路網的形狀（分支、窄路、
    跟標記不一致的地方、某一點附近的障礙）用 site_map。
  - 使用者要派工、取消工作包、替機器人回交握或補發完成訊號：現在沒有這些技能（先做唯讀），照實說，請使用者在調度系統的網頁操作；可以先查清楚現況給他參考。

## 複合技能
（還沒有：領域 session 直接用下面的工具）

## 工具
- [rmf_status](../tools/rmf_status.md)
- [site_map](../tools/site_map.md)
- [ROS2_topic_echo](../tools/ROS2_topic_echo.md)
- [docker_containers](../tools/docker_containers.md)
- [docker_open](../tools/docker_open.md)
- [ROS2_workspace_env](../tools/ROS2_workspace_env.md)
