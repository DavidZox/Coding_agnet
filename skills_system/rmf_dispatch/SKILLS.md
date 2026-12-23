# rmf_dispatch：調度系統

調度系統的工作包、站點與機器人（唯讀）：工作包的進度、機器人在做什麼與停在哪、站點的占用與排隊、資源監控的判斷與事件，場域地圖（站點、路網、交通管制區）；在背景追蹤一個工作包、到了某個時機提醒使用者（網頁）。
管的東西：工作包、站點、機器人、場域地圖
現在做不到的：派工（叫機器人去某一站）、取消或改工作包、換一台機器人做、叫機器人停下、替機器人回交握或補發完成訊號——現在只能看調度系統，不能改；請使用者在調度系統的網頁操作
名單：[即時狀態的車、有名字的站、最近的工作包](rmf.service.json)
不包含：容器本身的狀態、log 與啟停，ROS 2 的 node 與參數（robotics_infra）；工作目錄裡的檔案（repo_analysis）。

## 做法
- **先讀調度系統已經算好的**：`api_query rmf <查法> [對象]`（調度系統的服務叫 `rmf`，查法列在下一條，不用先查一次），
  不要自己從座標、topic 推論。這個服務沒有的才用 ROS2_topic_echo（電量 `/<機器人>/robot_state` 的 `battery_level` 是 0～1；機器人回的交握
  `/<機器人>/handshake_states`；機器人 id 裡的 `-` `.` `:` 在 topic 名稱換成 `_`）。
- **查法**（對象寫 id 或名稱只看相關的）：resources 資源監控一次看（機器人、站點、交通管制區、最近的事件）；robots 每台在做什麼、停滯與原因、
  工作項到哪一步、目標站、停在哪、暫停派遣、失效判斷、定位不到；stations 站的種類、被誰占、誰要來、誰持有使用權、排隊；zones 交通管制區裡有誰；events 資源監控最近的事件；
  snapshot 即時畫面一次看（工作包、distribute 的佇列與名冊、事件）；packages 每個工作包的名字、狀態、第幾站、目前的工作項與負責的車；
  queue distribute 佇列裡的每一筆工作項；fleet distribute 名冊上每台的在線與心跳；log orchestrtor 與 distribute 最近的事件文字。
- **常見情況的做法**（照順序做，查到原因就回報）：
  - 工作包卡住／沒開始／不往下一站：`api_query rmf snapshot <工作包>`（工作包、它的工作項在 distribute 的哪個佇列、配到的車、事件）→
    `api_query rmf resources <機器人>`（資源監控的判斷：在做什麼、停滯與原因、工作項到哪一步、排隊與擋著的車、最近的事件）→ 有授權逾時、
    或工作項還在授權中時，用 ROS2_topic_echo 聽 `/<機器人>/handshake_states` 幾秒，分出是根本沒有訊息、還是一直回 no（兩種的原因不同）。
    回報原因與根據。
  - 機器人現在在哪、要去哪一站：`status_check rmf <機器人>`（要每一台時寫 `status_check rmf 全部`，一次回每一台；程式寫的一句：停在哪一點或在哪兩點之間的路上、在哪一區、手上的工作包與要去的點，下一行寫還要多久到；開頭寫資料是幾點的）；回報照那一句，號碼、站名不改。停滯、失效、暫停派遣這些資源監控的判斷：`api_query rmf robots <機器人>`。
  - 一個站現在能不能用、有沒有車、誰在用、誰在排隊：同一個技能 `status_check rmf <使用者說的站名或編號>`（程式先寫能不能用、再寫為什麼；空著的站也查得到）；回報照第一句，不自己再判一次。哪幾站有車、有人在排隊：`status_check rmf 全部的站`。
  - 工作包走到哪、做完了沒：同一個技能 `status_check rmf <使用者說的名字或編號>`（照流程卡寫做完的步驟、還沒到的那一步、機器人在哪、照排程還要多久到站）；對到好幾個時照它列的問使用者是哪一個。
  - 一段時間有沒有在動、怎麼變：同一個查法加 `--watch 秒`。
  - 站名與 id、點的種類、管制區裡有哪些點：`api_query rmf /api/topology --select nodes --where 欄位=值 --fields id,name,object_type`
    （或 `--select zones`）；路網的形狀（分支、窄路、跟標記不一致的地方、某一點附近的障礙）用 site_map。
  - 使用者要一直看著一個工作包、做完或出事要被通知：`track <使用者說的名字或編號>`；要在某個時機被叫（到站、做完一站…）：`remind <使用者的原話>`
    （一字不改；提醒掛在在追的工作包上，還沒在追先 track）。兩個都在網頁的背景跑、只讀：開始追、列按鈕、問「對嗎？」都由程式在網頁上做，回報照工具的回傳寫。
- **讀法**：distribute 的佇列——raw 是等配對；processing 是配到了車，那台車「手上是這一筆」才是正在對它授權，配到的車手上不是這一筆代表它在忙或
  離線、distribute 還沒對它授權；OverPending 是授權逾時之後的冷卻區（待滿 threshold_recovery_sec 回流 raw）。工作項只有已交給派工與已回報完成兩種；
  工作包是 RUNNING 或 COMPLETED，取消的從清單消失。授權：「授權逾時（某台 未回應）」是時限內這台沒有接受這一筆的授權（沒回 yes 都算，一直回 no
  也是）；這時資源監控常把那台算「在動或拿著工作項」（手上有工作項、還沒出發，滿停滯的秒數才算停滯），同一筆也會一再核准又收回站點
  （`GRANT_DROPPED` expired）——都不代表在走。機器人的狀態訊息（`/<機器人>/robot_state`）：`sequence.workstations` 是這台的路線（閒著時是空的），
  `current_state.target_id` 是路線上的下一個點（不一定是站）——停在哪、要去哪一站用 status_check。

## 複合技能
（還沒有：領域 session 直接用下面的工具）

## 工具
- [api_query](../tools/api_query.md)
- [status_check](../tools/status_check.md)
- [site_map](../tools/site_map.md)
- [ROS2_topic_echo](../tools/ROS2_topic_echo.md)
- [docker_containers](../tools/docker_containers.md)
- [docker_open](../tools/docker_open.md)
- [ROS2_workspace_env](../tools/ROS2_workspace_env.md)
- [track](../tools/track.md)
- [remind](../tools/remind.md)
