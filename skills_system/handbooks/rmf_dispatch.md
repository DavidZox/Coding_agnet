---
type: Handbook
title: 調度系統排查手冊
review: {"source": "fih_rmf_system 2fc5e44e 的設計文件（只讀）", "kind": "專用", "why": "調度系統推來的事件該查哪裡、怎麼處理是這套系統專用的知識，只寫在這份手冊；照表查的骨架是通用的（agent_core/playbook.py）", "bound": "fih_rmf_system 的事件目錄"}
---

# 調度系統排查手冊

調度系統推來的事件，先照這份手冊查；手冊沒有對上、或查不到原因，才交給 AI 從查過的地方往下找。一類事件一節，照調度系統的設計文件寫
（fih_rmf_system 2fc5e44e，只讀），不照某一次的事件寫。程式（`agent_core/playbook.py`）照下面的寫法讀，寫錯時自我測試會指出是哪一節、哪一列。

**每一節的寫法**
- `## 名稱`；下面三行：「- 適用：」推來的事件的代碼與欄位的值（好幾種用「；」隔開）、「- 說明：」、「- 依據：」設計文件的出處。
- **查法**表：`| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |`，程式照列的順序查，取推來的那一刻之前（含）的紀錄。
  - 查哪裡：`事件 代碼、代碼，欄位=值，最後 N 筆`（key=value 的事件行；欄位是用逗號接的清單時，裡面有這個值就算），或 `{對象} 的 log，最後 N 行`（檔名寫著這個對象的 log）。
  - 只在這時候查、查到：`①.欄位=值、值`（那一步記下的值是其中之一）、`② 查到`、`② 沒有`；好幾個條件用「，」隔開，都要對上。
  - 記下：那一步最後一筆的欄位（`code` 是代碼本身），之後寫 `{①.欄位}`。
- **建議**表：`| 查到 | 種類 | 建議 | 怎麼做 |`；種類是「做」（處理的做法，給人看）、「查（固定）」（下一步查哪裡：怎麼做跟查法表的「查哪裡」同一種寫法，AI 選了就由程式去查、查到的行加進已知）或「查（開放）」（怎麼做寫 `範圍：…；查到：…；最多 N 步；技能：…`）。有條件的列對上了只給對上的，都沒對上才給「其他」那幾列；有條件的「做」對上了＝手冊查到原因。舊的兩欄 `| 查到 | 建議的做法 |` 都讀成「做」。
- `{robot}`、`{task}` 這種是推來的那一行的欄位；值不在的那一步不查、那一列建議不給。

## 停住：沒有前進

- 適用：RSM_STALLED reason=no_progress
- 說明：機器人在跑、還沒到、不是在等站點，30 秒沒有前進。最常見的是排程要它讓路——一邊是停著的車時，不比優先級，一律是有計畫的那一台讓；停著的車一直不走，每一次重排都再延一次。
- 依據：scheduler.md SCH-F15-B09；supervisor.md 3.12 節；resource_monitor.md RSM-F30-B08

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 排程要它讓誰（最近一筆衝突） | 事件 SCH_CONFLICT，robot={robot}，最後 1 筆 | | other、kind |
| ② | 停著的 {①.other} 最近的狀態與放掉工作的原因 | 事件 REG_ROBOT_STATUS、REG_ROBOT_OFFLINE、DST_ROBOT_RELEASED，robot={①.other}，最後 3 筆 | ①.kind=static | |
| ③ | {①.other} 自己的 log | {①.other} 的 log，最後 4 行 | ①.kind=static | |
| ④ | 這台的限速（0% 是排程要它等） | 事件 ADP_SPEED_CHANGED，robot={robot}，最後 1 筆 | | pct |
| ⑤ | 這台自己的 log | {robot} 的 log，最後 4 行 | | |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ①.kind=static | 做 | {robot} 被停著的 {①.other} 擋住：把 {①.other} 派走（派去待命位或給它下一個工作包），排程遇到停著的車一律是有計畫的那一台讓 | |
| ①.kind=static | 查（固定） | 看 {①.other} 自己的 log 更早的紀錄 | {①.other} 的 log，最後 10 行 |
| ①.kind=same、head_on、follow | 做 | {robot} 在讓有計畫的 {①.other}：看 {①.other} 為什麼不動（照同一份手冊查它） | |
| ①.kind=same、head_on、follow | 查（固定） | 看 {①.other} 最近的狀態、限速與停滯 | 事件 REG_ROBOT_STATUS、ADP_SPEED_CHANGED、RSM_STALLED，robot={①.other}，最後 3 筆 |
| 其他 | 做 | 沒有排程衝突、限速也不是 0：看 {robot} 自己的 log（導航被擋、定位） | |
| 其他 | 查（固定） | 看 {robot} 的排程衝突與限速怎麼變 | 事件 SCH_CONFLICT、ADP_SPEED_CHANGED，robot={robot}，最後 4 筆 |

## 停住：安全模式

- 適用：RSM_STALLED reason=safety_stopped
- 說明：機器人端回報 safety（偵測到故障，有機會自行恢復，或底座還能動）而且停住，滿 10 秒判停滯；連續 safety 滿門檻會判失效、換車重做（開關開著時）。
- 依據：resource_monitor.md RSM-F30-B03、B07；docs/design/fail_safety_handling/README.md 第 0 節

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 什麼時候進安全模式 | 事件 REG_ROBOT_STATUS，robot={robot}，最後 2 筆 | | next |
| ② | 這台自己的 log（保護區、障礙物） | {robot} 的 log，最後 6 行 | | |
| ③ | 這台的限速 | 事件 ADP_SPEED_CHANGED、ADP_FALLBACK_START，robot={robot}，最後 2 筆 | | |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ①.next=SAFETY | 做 | 照 {robot} 自己 log 裡觸發保護的原因排除（前方障礙物、保護區）；safety 有機會自己恢復，連續滿門檻會判失效、換車重做（開關開著時），那台要現場復位 | |
| ①.next=SAFETY | 查（固定） | 看 {robot} 進安全模式之前更早的 log | {robot} 的 log，最後 15 行 |
| 其他 | 做 | 到現場看 {robot} 前方有沒有障礙物、保護區有沒有被觸發 | |
| 其他 | 查（固定） | 看 {robot} 進安全模式之前更早的 log | {robot} 的 log，最後 15 行 |

## 停住：離線

- 適用：RSM_STALLED reason=offline
- 說明：調度端收不到這台的 robot_state。離線超過 60 秒會被 distribute 從狀態表除名，指定給它的工作項冷卻之後停在 OverPending。
- 依據：resource_monitor.md RSM-F30-B05；distribute.md DST-F13-B01、DST-F27-B13；overview.md 事件目錄

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 這台的狀態變化 | 事件 REG_ROBOT_OFFLINE、REG_ROBOT_STATUS，robot={robot}，最後 3 筆 | | code |
| ② | 這台自己的 log 最後幾行 | {robot} 的 log，最後 4 行 | | |
| ③ | 派工有沒有因為它離線被擋、除名、扣住 | 事件 DST_ASSIGN_BLOCKED、DST_ROBOT_EVICTED、DST_TASK_HELD，robot={robot}，最後 3 筆 | | code |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ①.code=REG_ROBOT_OFFLINE | 做 | 調度端從離線那一刻起收不到 {robot} 的 robot_state：查它的電源、網路與 ROS 的連線 | |
| ①.code=REG_ROBOT_OFFLINE | 查（固定） | 看 {robot} 離線之前手上的工作 | 事件 DST_TASK_ASSIGNED、DST_TASK_CONFIRMED，robot={robot}，最後 2 筆 |
| ①.code=REG_ROBOT_OFFLINE | 查（固定） | 看 {robot} 離線之前更早的 log | {robot} 的 log，最後 12 行 |
| ③.code=DST_ROBOT_EVICTED、DST_TASK_HELD | 做 | {robot} 離線超過 60 秒已被除名，指定給它的工作項扣在 OverPending：恢復連線之後重新指定或改派 | |
| 其他 | 做 | 查 {robot} 的電源、網路與 ROS 的連線 | |
| 其他 | 查（固定） | 看 {robot} 離線之前更早的 log | {robot} 的 log，最後 12 行 |

## 停住：拿著工作卻待命

- 適用：RSM_STALLED reason=standby_with_item
- 說明：distribute 收到機器人的 yes 之後發 confirm、任務離開佇列（那台仍算手上有這一筆）；confirm 沒有送到，機器人就不會開始走，一直待命。
- 依據：distribute.md 第 1 節（AUTHORIZATION）；resource_monitor.md RSM-F30-B04、B09

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | distribute 有沒有對它發 confirm | 事件 DST_TASK_CONFIRMED，robot={robot}，最後 1 筆 | | task |
| ② | 它最近的握手 | 事件 DST_HANDSHAKE，robot={robot}，最後 2 筆 | | is_authored |
| ③ | 這台自己的 log（有沒有收到任務、開始走） | {robot} 的 log，最後 4 行 | | |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ① 查到 | 做 | confirm 已經發給 {robot}（{①.task}）、它沒有開始：收到 yes 之後 confirm 只發一次、任務就離開佇列——取消這個工作項讓它重派，查調度端到 {robot} 的通訊（allocator_status、網路） | |
| ① 查到 | 查（固定） | 看授權的經過 | 事件 DST_AUTH_START、DST_AUTH_TIMEOUT、DST_TASK_ASSIGNED，robot={robot}，最後 4 筆 |
| ① 查到 | 查（固定） | 看 {robot} 收到 confirm 前後更早的 log | {robot} 的 log，最後 10 行 |
| 其他 | 做 | 查 distribute 對 {robot} 的授權與 confirm | |
| 其他 | 查（固定） | 看授權的經過 | 事件 DST_AUTH_START、DST_AUTH_TIMEOUT、DST_TASK_ASSIGNED，robot={robot}，最後 4 筆 |

## 回報故障

- 適用：REG_ROBOT_STATUS next=FAIL；RSM_STALLED reason=fail
- 說明：fail 是底座已經無法移動的故障。判失效之後記「等現場復位」，看到它回報 standby 才清；「fail 時換車重做」開著時，工作包整包從頭換車重做。
- 依據：docs/design/fail_safety_handling/README.md 第 0、5 節；resource_monitor.md RSM-F30-B06；distribute.md 第 1 節（失效的換車重做）

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 這台自己的 log（故障前後的錯誤） | {robot} 的 log，最後 6 行 | | |
| ② | 它從什麼狀態變 FAIL | 事件 REG_ROBOT_STATUS，robot={robot}，最後 2 筆 | | |
| ③ | distribute 放掉哪一筆、原因 | 事件 DST_ROBOT_RELEASED，robot={robot}，最後 1 筆 | | task、reason |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ① 查到 | 做 | 照 {robot} 自己 log 裡的錯誤到現場排除（fail 是底座已經不能動的故障），復位回到 standby 才會接新工作 | |
| ① 查到 | 查（固定） | 看 {robot} 故障之前更早的 log | {robot} 的 log，最後 15 行 |
| ③.reason=failed、fault | 做 | {robot} 手上的 {③.task} 已經放掉（{③.reason}）：看工作包有沒有換車重做（「fail 時換車重做」開關），沒有就手動改派 | |
| ③.reason=failed、fault | 查（固定） | 看 {robot} 故障前的限速與排程衝突 | 事件 ADP_SPEED_CHANGED、SCH_CONFLICT，robot={robot}，最後 3 筆 |
| 其他 | 做 | 到現場確認 {robot} 的錯誤，排除之後復位 | |
| 其他 | 查（固定） | 看 {robot} 故障之前更早的 log | {robot} 的 log，最後 15 行 |

## 授權逾時

- 適用：DST_AUTH_TIMEOUT
- 說明：時限內這台沒有接受這一筆的授權（完全沒回、一直回 no 都算）：工作項退回佇列、進冷卻，冷卻之後常又派回同一台（mode=keep）。完全沒有回應與一直回 no 的原因不同。
- 依據：distribute.md 第 1 節（AUTHORIZATION）；overview.md 事件目錄；skills_system/rmf_dispatch/SKILLS.md 的常見情況

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 對它授權的經過 | 事件 DST_AUTH_START、DST_AUTH_TIMEOUT，task={task}，最後 4 筆 | | |
| ② | 它有沒有回過握手 | 事件 DST_HANDSHAKE，robot={robot}，最後 2 筆 | | is_authored |
| ③ | 這台自己的 log（TaskAgent 有沒有在跑） | {robot} 的 log，最後 6 行 | | |
| ④ | 冷卻之後是不是又派回它 | 事件 DST_TASK_ASSIGNED，task={task}，最後 2 筆 | | mode |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ② 沒有 | 做 | {robot} 完全沒有回過握手：它的 TaskAgent 沒在跑（看它自己的 log：當掉、讀不到設定）——修好之後重新啟動，確認 handshake_states 有回應 | |
| ② 沒有 | 查（固定） | 看 {robot} 自己的 log 更早的紀錄（啟動時） | {robot} 的 log，最後 20 行 |
| ② 沒有 | 查（固定） | 看 {robot} 在 registry 的狀態 | 事件 REG_ROBOT_STATUS、REG_ROBOT_OFFLINE，robot={robot}，最後 2 筆 |
| ②.is_authored=no | 做 | {robot} 一直回 no：它在忙或狀態不對，查它目前的任務與狀態 | |
| ②.is_authored=no | 查（固定） | 看 {robot} 手上是不是有別的工作 | 事件 DST_TASK_ASSIGNED、DST_TASK_CONFIRMED，robot={robot}，最後 3 筆 |
| ④.mode=keep | 做 | 冷卻之後一直派回 {robot}（mode=keep）：急的話取消這個工作包或改派給別台 | |
| 其他 | 做 | 查 {robot} 的 TaskAgent 與 handshake_states | |
| 其他 | 查（固定） | 看 {robot} 在 registry 的狀態 | 事件 REG_ROBOT_STATUS、REG_ROBOT_OFFLINE，robot={robot}，最後 2 筆 |
