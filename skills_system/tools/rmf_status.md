---
type: Tool
title: 調度系統的現況（唯讀：工作包、機器人與站點、其他查詢）
description: 讀調度系統（web_console 的 REST 與快照）已經算好的現況：工作包的進度與一段時間的變化；資源監控的判斷——每台機器人在做什麼、有沒有停滯與原因、手上的工作項到哪一步、停在哪個點，每站停著誰、誰要來、誰在排隊，最近的事件；其他查詢（拓譜圖、調參、名冊…）照欄位挑與篩。不改任何東西。
version: 2.0.0
dependencies: ["fih_rmf_system web_console (port 8020)"]
live: true
---

# 用途
調度系統自己已經判斷好的事直接讀它的結果，不用自己推論：
* **工作包的進度**（不帶參數或帶工作包）：WebSocket `/api/ws` 一幀快照——`## work package`（每個一行：狀態、第幾站、目前工作項在 distribute 的哪裡、機器人）、`## distribute 佇列`、`## 機器人`、`## 最近事件`。**一幀只是瞬間**：問「一段時間、有沒有在動、變化」加 `--watch 秒`（每個工作包、工作項、機器人的每次變遷、次數與時間占比，結束時的狀態在前）。
* **機器人與站點的現況**（`--resources`，資源監控 `GET /api/resources`）：每台在做什麼（在動或拿著工作項／閒著／在目標站作業／停滯）、停滯的原因與多久（離線、走不動、閒著拿著工作項不在目標站…）、手上的工作項到哪一步（等站點、授權中、已確認）與目標站、停在哪個點（到站、在點上、在路段上）；每站停著誰、誰要來、誰持有使用權、誰在排隊（第幾位）；交通管制區裡的車；最近的事件（停滯、恢復、排隊與擋著的車、拿到站、到站、離站…）。帶機器人或站只看它。「卡住、沒開始、在等什麼、停在哪一站」先看這個。
* **其他查詢**（`--api 路徑`）：拓譜圖（`topology`：點的 id、名稱、種類、管制區）、調參（`tuning`）、場域（`map_info`）、名冊（`robots`）、站點（`stations`）、排程（`schedule`）、工作包的紀錄（`work_packages/<工作包>`）等；`--select` 選到裡面的清單、`--where 欄位=值` 篩，一筆一行。
* REST 沒有的：電量在 `/<機器人>/robot_state` 的 `battery_level`（0～1）、機器人回的交握在 `/<機器人>/handshake_states`——用 ROS2_topic_echo。

# 語法
`EXECUTE: scripts/rmf_status_cmd.py [工作包或工作項] [--watch 秒]`
`EXECUTE: scripts/rmf_status_cmd.py --resources [機器人或站]`
`EXECUTE: scripts/rmf_status_cmd.py --api 路徑 [--select 欄位] [--where 欄位=值[,欄位=值]] [--limit N]`
* `--watch` 1～300 秒（不加＝一幀）。工作項 id 含 `::`。
* `--resources` 的對象寫機器人 id、站名或站的 id。
* `--api` 的路徑：resources、schedule、topology、stations、robots、map_info、tuning、auto_dispatch、dispatch/work_packages、work_packages/<工作包>（只讀）；`--select` 用 `.` 分層（例如 `nodes`），`--where` 的值照回應的寫法（文字照原樣；true、false、null、數字照 JSON），`--limit` 預設 30（1～200）。
* `--url`：web_console（預設環境變數 `RMF_WEB_CONSOLE_URL` 或 http://localhost:8020）。

# 範例
`EXECUTE: scripts/rmf_status_cmd.py`　`EXECUTE: scripts/rmf_status_cmd.py WP_0815 --watch 30`　`EXECUTE: scripts/rmf_status_cmd.py --resources amr_07`　`EXECUTE: scripts/rmf_status_cmd.py --resources p0`　`EXECUTE: scripts/rmf_status_cmd.py --api topology --select nodes --where object_type=WORKSTATION`

# 回傳
一幀：`[PASS] 目前狀態：work package N 個（RUNNING a、COMPLETED b）…` + 各節。`--watch`：`[PASS] 觀察 N 秒…` + `## 結束時` + 各類變化；中途斷線時第一行是 `⚠️ 只觀察到 N 秒就中斷`。
`--resources`：`[PASS] 資源監控（N 秒前的快照）：機器人 M 台（…）；…` + `## 機器人`（每台一行：`- amr_07：在動或拿著工作項（moving）｜自報 standby｜在線｜手上 <工作項>（等站點，目標 p0）｜位置 p3（在點上，12 秒）`；停滯時寫原因、多久、BLOCKED）+ `## 站點`（`- p0（id 5）：停著 amr_12｜要來 amr_07｜持有使用權 —｜排隊 1. <工作項>（amr_07）`）+ `## 最近的事件`（新的在前：`- 8 秒前 STATION_QUEUED p0｜amr_07｜相關的車 amr_12｜item=… position=1`）。
`--api`：清單一筆一行（JSON），物件列每個欄位（清單與物件只寫筆數）；`--where` 篩不到時寫「篩過沒有符合的」與每個欄位有哪些值。

# 異常
* 找不到工作包、機器人或站（`[ERROR]`，附相近的）：確認 id；取消過的工作包會從清單消失。
* `--api` 的路徑不在清單、`--select` 選不到、`--where` 的欄位每一筆都沒有或用在不是清單的地方：照 `[ERROR]` 列出的名稱改。
* 資源監控還沒有資料（`available false`）：稍等再看；一直沒有就請使用者確認 resource_monitor 節點。
* 連不上 web_console、握手或快照逾時：回報使用者（或用 `--url` 指到正確位址）。觀察中斷：照第二行再跑一次。
* 這個技能不改任何東西：派工、取消、手動交握現在不提供（之後另外做），使用者要做就請他在調度系統的網頁操作。
