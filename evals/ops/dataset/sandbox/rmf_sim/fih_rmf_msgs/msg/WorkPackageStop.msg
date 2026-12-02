# 工作包的一個站點，為 WorkPackage.msg 的元素。

string station       # 拓譜圖節點 id；網頁的預設是 "home"；空字串的站點會被 orchestrtor 略過
string description   # 給人看的說明；網頁送 null 時是空字串
string station_id    # 平台的工站 id（事件換回平台用）；網頁的派工是空字串（2026-11-16 起，下同）
string subtask       # 平台的 subtask
string on_failure    # pause 或 abort；調度系統暫時不用（失敗處理暫緩），跟著步驟轉送
fih_rmf_msgs/StationStep[] steps   # 這一站的步驟；網頁的派工是空的
