---
type: Tool
title: ROS 2 發布訊息
description: 對 ROS 2 topic 發布訊息（預設一次）；會影響正在跑的系統，執行前會請使用者確認。
version: 1.3.0
dependencies: ["docker", "ros2"]
receipt: {"counts": ["sent", "subscribers"], "items": [], "fields": ["topic", "type", "container"]}
review: {"source": "ROS 2 的 topic（發布）", "kind": "通用"}
---

# 用途
使用者明確要求「發一則訊息」時用（例如送一個指令）。型別用 `ROS2_topic_list --types` 查。
發布前先核對內容跟型別的欄位（欄位不存在、型別不對就不發）；再看訂閱者：最多等 20 秒（`--times N` 再加 N 秒）配對，等不到就不發、說是「沒有訂閱者」還是「QoS 不相容」；訂閱端要求 TRANSIENT_LOCAL 時自動用 transient_local。整體逾時 60 秒。

# 語法
`EXECUTE: scripts/ROS2_topic_pub_cmd.py [容器名稱] <topic> <訊息型別> '<YAML 內容>' [--times N] [--qos 設定]`
* 型別寫完整（`std_msgs/msg/String`、`fih_rmf_msgs/msg/HandshakeState`）；內容是 YAML，用單引號包住（預設值寫 `'{}'`）；字串欄位的值加雙引號（`'{data: "off"}'`——沒加引號的 on／off／yes／no／true／false 在 YAML 是布林）。topic 少了開頭的 / 會自動補。
* `--times N`：每秒一次共 N 次，上限 30（超過回 `[ERROR]`、不發）。`--qos`：`transient_local`、`volatile`、`reliable`、`best_effort`、`sensor_data`（逗號合併）。

# 範例
`EXECUTE: scripts/ROS2_topic_pub_cmd.py ros_box /camera/enable std_msgs/msg/Bool '{data: true}'`

# 回傳
`[PASS] 已對 /topic（型別）發布 N 次（訂閱者 M 個；QoS…；容器…，ROS_DOMAIN_ID…）：內容`。

# 異常
* 不認得訊息型別 → `ROS2_topic_list --types` 看型別；自訂型別先 `ROS2_workspace_env` 確認 Workspace。內容跟欄位對不上（沒有這個欄位、字串欄位給了布林或數字…）→ `[ERROR]` 列出這個型別的欄位與型別、沒有發布，照它改內容。
* 沒有訂閱者 → 確認接收端 node 在跑、topic 名稱對；有訂閱者但型別跟你給的不同 → `[ERROR]` 寫出訂閱端的型別，改用那個型別的欄位重新發布；型別一樣卻配對不上 → 加 `--qos transient_local` 或 `--qos reliable` 重試。
* 第一個參數不是容器 → `[ERROR]` 附相近的容器。使用者拒絕確認就不會發布，不要原樣重送。
