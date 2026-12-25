# 機器人授權握手狀態，發布於 /{robot_id}/handshake_states
# 取代原本手動組的 JSON 字串：{"is_authored": "yes"/"no"}
# 2026-11-25 起（fih_rmf_system 的 MQTT 發送 bridge mqtt_tx，設計文件 docs/design/MQTT_req/README.md 5.14 節）多一個值 "sent"：
# order 已經送出、還沒看到機器人的回音。distribute 收到時跟 "no" 一樣（只有 "yes" 才 confirm）；機器人端的 TaskAgent 不會發。
# 2026-12-08 起（L 甲）"sent" 已不用：mqtt_tx 改成兩段（先問、再放行，跟 ROS 2 一樣），不再發；欄位照留。

string is_authored
