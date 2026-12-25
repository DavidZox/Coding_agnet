# 單站任務，發布於 /incoming_tasks，取代原本逗號分隔的一行文字（task_id,task_type,level,weight,assign_amr,station）。
# orchestrtor 每個週期，每個執行中的工作包最多派一站；distribute 訂閱，挑選機器人並授權。

string task_id      # orchestrtor 的 item_id："{package_id}::{iteration}::{station_index}::{run_id}-{seq}"（run_id：orchestrtor 每次 configure 取的 8 個 16 進位字元）
string task_type    # 照抄工作包的 task_type
string level        # 照抄工作包的 level
int64 weight        # 照抄工作包的 weight；distribute 只採用大於 0 的值
string assign_amr   # 指定的機器人；空字串（或只有空白）表示不指定，由 distribute 自動配對
string station      # 目標站點；空字串（或只有空白）時 distribute 授權填 "none"
# 2026-11-16 起（下面都是）：
string run_id                 # orchestrtor 這次 configure 的代號（task_id 裡的那一段）
string work_package_id        # 工作包 id（orchestrtor 的 package_id）
bool reserve_robot            # 平台格式：第一站 confirm 的那台保留給這個工作包，之後各站只配給它
string[] candidate_robots     # 只在這些機器人裡配；空的表示不限
string task                   # 平台的 task；網頁的派工是空字串
int32 cycle                   # 第幾輪，從 1 起
string station_id             # 平台的工站 id；網頁的派工是空字串
string subtask
string on_failure
fih_rmf_msgs/StationStep[] steps   # 這一站的步驟；空的時 distribute 不送 /{rid}/station_steps
# 2026-12-02 起（fail_safety 的 FS-1b）：
int32 attempt                # 這一輪這一站第幾次派（第一次是 0；換車重做、離線回來之後、重新啟動之後重新派各加一）；mqtt_tx 組 actionId 的 r<n>
