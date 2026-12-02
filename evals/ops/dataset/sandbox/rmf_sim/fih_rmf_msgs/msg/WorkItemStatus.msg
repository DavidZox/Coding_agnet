# orchestrtor 快照裡工作包目前派出的那一站，為 WorkPackageStatus.msg 的欄位。

string item_id
string station
string status             # "DISPATCHED" 或 "CONFIRMED"
string robot_id           # 配到或回報完成的機器人；還不知道時是空字串（原 JSON 的 null）
bool waiting_for_robot    # 純顯示：distribute 還沒配到機器人時為 true
string assign_amr         # 這一站指定的機器人；沒指定是空字串（2026-11-16 起，網頁顯示「等待指定的 …」用）
