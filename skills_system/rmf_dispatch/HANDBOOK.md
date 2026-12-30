---
type: Handbook
title: 調度系統手冊
description: 調度系統的事該怎麼做，一件事一節；第一部分「排查手冊」（人問一個對象出了什麼事時，照它最近的那一件事件查），第二部分「人問的事」
review: {"source": "fih_rmf_system 的設計文件與程式（只讀）：每一節的「依據」寫出處與版本（2fc5e44e 的設計文件；離線、讀不到地圖、沒有計畫三節照 89104f649 的程式）", "kind": "專用", "why": "調度系統的事件該查哪裡、怎麼處理是這套系統專用的知識，只寫在這份手冊；照表查的骨架是通用的（agent_core/domain_session/playbook.py）", "bound": "fih_rmf_system 的事件目錄"}
---

# 調度系統手冊

調度系統這個領域的事該怎麼做，一件事一節，兩部分寫在同一本：
- **第一部分：排查手冊**（下面每一節）：人問一個對象出了什麼事時，程式找它最近的那一件事件，照事件的代碼（每一節的「適用」）找到那一節，照查法表一步一步查。
- **第二部分：人問的事**（最後面那幾節）：人用說的問、請它看著或到了叫他時，AI 只挑是哪一節，程式照那一節做。

有哪些東西、怎麼相連、去哪裡讀，寫在同一個資料夾的知識拓樸（資料地圖 `MAP.md`、流程卡 `FLOWS.md`、事件字典 `dictionary.json`）；這裡只寫該怎麼做。

# 第一部分的寫法

人問一個對象出了什麼事，程式找到它最近的那一件事件，先照這份手冊查；手冊沒有對上、或查不到原因，就照實說系統的紀錄只到這裡，交給值班的人。一類事件一節，照調度系統的設計文件與程式寫
（fih_rmf_system，只讀；每一節的「依據」寫出處與版本），不照某一次的事件寫。程式（`agent_core/domain_session/playbook.py`）照下面的寫法讀，寫錯時自我測試會指出是哪一節、哪一列。

**每一節的寫法**
- `## 名稱`；下面三行：「- 適用：」事件的代碼與欄位的值（好幾種用「；」隔開）、「- 說明：」、「- 依據：」設計文件或程式的出處（附版本）。
  可以多一行「- 結束：」：這一類事件結束時記的代碼與欄位（寫法同適用；選填）——人問某個對象出了什麼事時（handbook_check），程式照它算每一次多久結束、還沒結束的照實說；沒有結束的那一種事件（例如一次就完的）不寫。
- **查法**表：`| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |`，程式照列的順序查，取那一件事件之前（含）的紀錄。
  - 查哪裡：`事件 代碼、代碼，欄位=值，最後 N 筆`（key=value 的事件行；欄位是用逗號接的清單時，裡面有這個值就算），或 `{對象} 的 log，最後 N 行`（檔名寫著這個對象的 log）。
  - 只在這時候查、查到：`①.欄位=值、值`（那一步記下的值是其中之一）、`② 查到`、`② 沒有`；好幾個條件用「，」隔開，都要對上。
  - 記下：那一步最後一筆的欄位（`code` 是代碼本身），之後寫 `{①.欄位}`。
- **建議**表：`| 查到 | 種類 | 建議 | 怎麼做 |`；種類是「做」（處理的做法，給人看）、「查（固定）」（下一步查哪裡：怎麼做跟查法表的「查哪裡」同一種寫法，AI 選了就由程式去查、查到的行加進已知）或「查（開放）」（怎麼做寫 `範圍：…；查到：…；最多 N 步；技能：…`）。有條件的列對上了只給對上的，都沒對上才給「其他」那幾列；有條件的「做」對上了＝手冊查到原因。舊的兩欄 `| 查到 | 建議的做法 |` 都讀成「做」。
- `{robot}`、`{task}` 這種是那一件事件（那一行）的欄位；值不在的那一步不查、那一列建議不給。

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

## 離線

- 適用：REG_ROBOT_OFFLINE；RSM_STALLED reason=offline；DST_ROBOT_EVICTED；DST_TASK_HELD
- 說明：registry 每 1 秒分類一次：超過 timeout_threshold（預設 3 秒，調參設定的 registry.timeout_threshold）沒收到這台的 robot_state（訂閱 /<ROS 名稱>/robot_state，ROS 名稱照名冊 robots.yaml）就記 REG_ROBOT_OFFLINE（從沒收到過的是 WAITING，不算離線）。心跳超過 evict_after_sec（預設 60 秒）distribute 把它從狀態表除名（DST_ROBOT_EVICTED），手上那一筆放掉（DST_ROBOT_RELEASED reason=evicted；order 已經送出的照樣留著，回來接得上）；手動指定給它、冷卻完的工作停在 OverPending（DST_TASK_HELD），等刪除或它重新上線。收不到的原因在機器人那一邊：電量用完、程式停了、網路或 ROS 的連線、發布的 topic 名稱跟名冊的 ROS 名稱不一樣。
- 依據：fih_rmf_system 89104f649 的程式（registry 每 1 秒的分類與逾時、distribute 的除名與 OverPending）；docs/specs/overview.md 事件目錄

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 這台的分類怎麼變（離線之前在做什麼） | 事件 REG_ROBOT_STATUS、REG_ROBOT_OFFLINE，robot={robot}，最後 3 筆 | | code、prev |
| ② | 這台自己的 log 最後幾行（停之前的電量、錯誤、程式結束） | {robot} 的 log，最後 6 行 | | |
| ③ | 電量低：自動充電扣住、找不到充電站 | 事件 DST_BATTERY_HOLD、RSM_AUTO_CHARGE、RSM_AUTO_CHARGE_NONE，robot={robot}，最後 2 筆 | | code、reason、battery_pct |
| ④ | 派工因為它離線被擋、除名、放掉、扣住 | 事件 DST_ASSIGN_BLOCKED、DST_ROBOT_EVICTED、DST_ROBOT_RELEASED、DST_TASK_HELD，robot={robot}，最後 4 筆 | | code |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ③.reason=critical | 做 | {robot} 離線之前電量已經低於最低門檻（{③.battery_pct}%，distribute 不再配新的工作）：電量用完機器人就不再發 robot_state——充電或換電池；自動充電開著卻沒去充的，看充電站是不是被占、到不了 | |
| ③.reason=critical | 查（固定） | 看 {robot} 電量與充電的經過 | 事件 DST_BATTERY_HOLD、RSM_AUTO_CHARGE、RSM_AUTO_CHARGE_NONE、DST_ASSIGN_BLOCKED，robot={robot}，最後 6 筆 |
| ③.code=RSM_AUTO_CHARGE_NONE | 做 | {robot} 離線之前要去充電（{③.battery_pct}%）卻沒有空著、到得了、路線沒被擋的充電站，原地等：電量用完機器人就不再發 robot_state——充電或換電池，看充電站為什麼都不能用 | |
| ③.code=RSM_AUTO_CHARGE_NONE | 查（固定） | 看 {robot} 電量與充電的經過 | 事件 DST_BATTERY_HOLD、RSM_AUTO_CHARGE、RSM_AUTO_CHARGE_NONE、DST_ASSIGN_BLOCKED，robot={robot}，最後 6 筆 |
| 其他 | 做 | registry 超過 3 秒（registry.timeout_threshold）收不到 {robot} 的 robot_state 就判離線：照它 log 的最後幾行看停之前在做什麼，查電源、程式、網路與 ROS 的連線，以及它發布 robot_state 的 topic 名稱跟名冊（robots.yaml）的 ROS 名稱一不一樣；離線超過 60 秒（evict_after_sec）會被除名、手上那一筆放掉，手動指定給它的工作停在 OverPending——恢復之後重新指定，或刪除改派 | |
| 其他 | 查（固定） | 看 {robot} 離線之前更早的 log | {robot} 的 log，最後 15 行 |
| 其他 | 查（固定） | 看 {robot} 離線之前手上的工作 | 事件 DST_TASK_ASSIGNED、DST_TASK_CONFIRMED，robot={robot}，最後 2 筆 |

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
- 依據：distribute.md 第 1 節（AUTHORIZATION）；overview.md 事件目錄；skills_system/rmf_dispatch/SKILLS.md 的常見情況；完全沒有回的原因照 docs/design/MQTT_req/handshake/mqtt_handshake.md 第 4 節第 4 點（TaskAgent 不回：急停、暫停、保護停車、還在忙、站點查不到、對樁的服務有問題，跟走 DDS 的車一樣）與 handshake_exceptions.puml 的 D；系統不記是哪一種（待辦 #191）

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 對它授權的經過 | 事件 DST_AUTH_START、DST_AUTH_TIMEOUT，task={task}，最後 4 筆 | | |
| ② | 它有沒有回過握手 | 事件 DST_HANDSHAKE，robot={robot}，最後 2 筆 | | is_authored |
| ③ | 這台自己的 log（TaskAgent 有沒有在跑） | {robot} 的 log，最後 6 行 | | |
| ④ | 冷卻之後是不是又派回它 | 事件 DST_TASK_ASSIGNED，task={task}，最後 2 筆 | | mode |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ② 沒有 | 做 | {robot} 完全沒有回過握手，系統沒有記原因：可能是它的 TaskAgent 不回（急停、暫停、保護停車、還在忙、站點查不到、對樁的服務有問題），也可能是 TaskAgent 沒在跑（當掉、讀不到設定）——看 {robot} 自己的狀態與 log 才分得出是哪一種；排除之後確認 handshake_states 有回應 | |
| ② 沒有 | 查（固定） | 看 {robot} 自己的 log 更早的紀錄（啟動時） | {robot} 的 log，最後 20 行 |
| ② 沒有 | 查（固定） | 看 {robot} 在 registry 的狀態 | 事件 REG_ROBOT_STATUS、REG_ROBOT_OFFLINE，robot={robot}，最後 2 筆 |
| ②.is_authored=no | 做 | {robot} 一直回 no：它在忙或狀態不對，查它目前的任務與狀態 | |
| ②.is_authored=no | 查（固定） | 看 {robot} 手上是不是有別的工作 | 事件 DST_TASK_ASSIGNED、DST_TASK_CONFIRMED，robot={robot}，最後 3 筆 |
| ④.mode=keep | 做 | 冷卻之後一直派回 {robot}（mode=keep）：急的話取消這個工作包或改派給別台 | |
| 其他 | 做 | 查 {robot} 的 TaskAgent 與 handshake_states | |
| 其他 | 查（固定） | 看 {robot} 在 registry 的狀態 | 事件 REG_ROBOT_STATUS、REG_ROBOT_OFFLINE，robot={robot}，最後 2 筆 |

## 讀不到地圖

- 適用：PRD_MAP_ERROR；SCH_MAP_ERROR
- 說明：predictor 在 configure 時、scheduler 在每一則預測進來時，照 map_package、map_scenario、map_filename 三個參數（fih_rmf_maps 的 loader 組出路徑）讀拓譜圖 GeoJSON；讀不到記 PRD_MAP_ERROR／SCH_MAP_ERROR（err 是例外的種類，detail 是訊息，常帶著路徑）。predictor 讀不到時站點與路段是空的（之後的 PRD_STARTED stations=0）、算不出計畫，要重新 configure（重啟）才再讀；scheduler 讀不到時這一則不發布，下一則再讀。車拿不到計畫時 adapter 改用保底速度（ADP_FALLBACK_START），supervisor 等計畫逾時（SUP_PLAN_WAIT_TIMEOUT）。
- 依據：fih_rmf_system 89104f649 的程式（predictor 在 configure 時讀地圖、scheduler 每一則預測進來時讀地圖）；docs/specs/overview.md 事件目錄

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | 錯誤的種類與訊息（路徑） | 事件 PRD_MAP_ERROR、SCH_MAP_ERROR，最後 2 筆 | | err、detail |
| ② | predictor 讀到幾個站點與路段 | 事件 PRD_STARTED、PRD_MAP_LOADED，最後 2 筆 | | stations |
| ③ | 讀不到之前有沒有發布過計畫 | 事件 SCH_PLAN_PUBLISHED，最後 1 筆 | | |
| ④ | 車有沒有因此沒有計畫 | 事件 ADP_FALLBACK_START、SUP_PLAN_WAIT_TIMEOUT，最後 3 筆 | | |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ①.err=FileNotFoundError | 做 | 地圖檔不在訊息寫的路徑（{①.detail}）：確認 fih_rmf_maps 有建置、安裝（install 底下有那個場域的資料夾與檔案），map_package、map_scenario、map_filename 是現在要用的場域與檔名；檔案補好之後 scheduler 下一則就會再讀，predictor 要重新 configure（重啟） | |
| ①.err=FileNotFoundError | 查（固定） | 看讀不到之前 predictor 與 scheduler 的啟動與發布 | 事件 PRD_STARTED、PRD_MAP_LOADED、SCH_STARTED、SCH_PLAN_PUBLISHED，最後 4 筆 |
| 其他 | 做 | 照錯誤的訊息（{①.detail}）查地圖檔的路徑與內容（GeoJSON：Point 要有 properties.id、name 與座標，LineString 要有 startid、endid）；三個參數照現在的場域設定；改好之後 predictor 要重新 configure（重啟） | |
| 其他 | 查（固定） | 看讀不到之前 predictor 與 scheduler 的啟動與發布 | 事件 PRD_STARTED、PRD_MAP_LOADED、SCH_STARTED、SCH_PLAN_PUBLISHED，最後 4 筆 |

## 沒有計畫、改用保底速度

- 適用：ADP_FALLBACK_START reason=no_plan
- 結束：ADP_FALLBACK_END
- 說明：adapter 每收到一則 scheduler 排好的計畫逐台看：這一則有這台、它的那一份計畫是空的（reason=no_plan），就把限速改成 adapter.fallback_speed_pct（pct）、停靠點清掉；第一次進入時記一次，回到有計畫、找得到目前的路段時記 ADP_FALLBACK_END。計畫是空的多半在 predictor 那一段：序列裡的站點地圖上沒有（PRD_UNKNOWN_STATION：predictor 把它剔掉，剔完沒有站可走時這台的計畫是空的）、這台預測失敗（PRD_ROBOT_FAILED）；整則失敗（PRD_ALL_FAILED、SCH_ERROR）或地圖讀不到（PRD_MAP_ERROR、SCH_MAP_ERROR）時整個車隊都拿不到計畫。
- 依據：fih_rmf_system 89104f649 的程式（adapter 的限速與保底速度、predictor 剔掉地圖上沒有的站點、scheduler 的發布）；docs/specs/overview.md 事件目錄

| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |
|---|---|---|---|---|
| ① | predictor 有沒有剔掉這台的站點、這台預測失敗 | 事件 PRD_UNKNOWN_STATION、PRD_ROBOT_FAILED，robot={robot}，最後 3 筆 | | code、station |
| ② | 這一輪有沒有整則失敗、地圖讀不到 | 事件 PRD_ALL_FAILED、PRD_MAP_ERROR、SCH_MAP_ERROR、SCH_ERROR，最後 2 筆 | | code |
| ③ | 最近發布的計畫有哪幾台 | 事件 SCH_PLAN_PUBLISHED，最後 1 筆 | | robots |
| ④ | 這台自己的 log（目前的路段與目標） | {robot} 的 log，最後 4 行 | | |

| 查到 | 種類 | 建議 | 怎麼做 |
|---|---|---|---|
| ①.code=PRD_UNKNOWN_STATION | 做 | {robot} 的序列裡有地圖上沒有的站點（{①.station}）：predictor 把它剔掉，剔完沒有站可走就沒有計畫——確認任務的站點在現在的地圖（場域的 GeoJSON）上，或改用地圖上有的站重新下任務 | |
| ①.code=PRD_UNKNOWN_STATION | 查（固定） | 看 {robot} 拿到的任務與握手 | 事件 DST_TASK_ASSIGNED、DST_TASK_CONFIRMED，robot={robot}，最後 2 筆 |
| ①.code=PRD_ROBOT_FAILED | 做 | predictor 算 {robot} 的預測時出錯：照錯誤的訊息查它回報的序列與目前的路段 | |
| ②.code=PRD_MAP_ERROR、SCH_MAP_ERROR | 做 | 地圖讀不到，整個車隊都拿不到計畫：照「讀不到地圖」那一節查 | |
| ②.code=PRD_ALL_FAILED、SCH_ERROR | 做 | predictor 或 scheduler 這一則整個失敗、沒有發布：照錯誤的訊息查 | |
| 其他 | 做 | 計畫裡有 {robot}、它那一份是空的：看 supervisor 送給 predictor 的請求有沒有它、它的序列與目前的路段 | |
| 其他 | 查（固定） | 看送給 predictor 的請求與計畫的發布 | 事件 SUP_PREDICT_REQUEST、PRD_PLAN_PUBLISHED、SCH_PLAN_PUBLISHED，最後 3 筆 |

# 第二部分：人問的事

人問調度系統的事，先照這裡做，這裡沒有的才讓 AI 看技能清單自己查。程式（`agent_core/domain_session/handbook.py`）照下面的寫法讀，寫錯時自我測試會指出是哪一節；執行時有寫錯的地方，那一句就照沒有手冊的方式做。

一句話怎麼走：① 程式先查這一句裡的名字是什麼（車、工作包、站），只把有關的那幾節列給 AI 挑；② 挑到一節，程式照「做法」做——AI 不選技能、不填參數；③ 問的事：AI 看著查到的結果用一兩句回答，程式核對數字與名字，下面附系統查到的原文；請它做的事（在背景跑的技能）：系統直接說做了什麼、還要按什麼。
這幾節都是查一次就有答案、或開始等一件事的。為什麼卡住、為什麼沒動這種要查好幾步的也寫成一節，做法寫「自己查」：挑到它就照沒有手冊的方式做（之後接第一部分）。
照做法查了、可是有一邊讀不到（例如事件資料庫沒開，網頁還在）：不在這裡結束，帶著試過的結果，照沒有手冊的方式接著找。整個系統連不到（網頁沒開）：直接照實說，不去別的地方翻——翻得到的不是它現在的樣子。

**每一節的寫法**：`## 名稱`（AI 挑的時候看到的就是名稱，寫清楚是哪一件事），下面每一行「- 標籤：內容」：
- 編號：這一節固定的編號，名稱改了也不改、拿掉的不再用；守著這一節的題目（`evals/anchors/rmf_dispatch.md`）照它編號。AI 看不到這一行。
- 人會怎麼說：常見的幾種說法，用「；」隔開（給 AI 看的例子；名字用這套系統沒有的）。
- 認得的字：人這樣說就是在要這一件事（用「、」隔開；選填）。這一句有其中一個字、又說到這個領域的東西（名單上的名字，或下面「對象」的字）時，程式在主 session 挑之前寫明這是手冊的哪一節。
  請它做的事（做法是在背景跑的技能）一定要寫：話裡沒有這幾個字，程式就不做（只是問「到了嗎？」，不是要你叫他）。
  請它做的事與寫「做不到」的節，說到這幾個字（不是問句）就是在要這個領域做事：程式不給主 session 挑直接回、問先前的、不清楚，只挑了自己做也改交給這個領域。
- 對象：這一節跟哪一種東西有關（車、工作包、站，好幾種用「、」隔開）：這一句說到名字時，只列有那一種的節；沒有這一行的每一句都列。
- 查得到：這一節查得到哪些事（用「、」隔開）：AI 挑的時候看它知道問的事在不在這一節。照技能的結果寫，結果沒有的不寫。
- 做法：照順序做，用「；」隔開，一個是「技能 參數」（前一步沒做成，後面的就不做）：{車}、{工作包}、{站} 換成這一句說的那一種名字（說了好幾個就一個做一次、各答各的；這一句沒說到那一種的，那一個就不做），{原話} 換成人說的那一句（拿整句的那一步自己讀名字與條件：這一節的格子不填名單讀到了、上面沒有的名字——那一種的名單讀不到的照樣填，讓那一步照實說讀不到；AI 寫的問的是哪一個東西也不核對、同一項別的寫的不是東西的不算，都交給它照實說）。只能寫查的、在背景跑的技能，不能寫會改變系統的。
  沒有固定做法、要看好幾個地方才找得到的（找原因的），整行寫「自己查」。
- 沒說是哪一個：這一句沒說名字、「做法」一個都做不了時做的（寫法同做法，不寫名字的格子）。
- 做不到：現在做不到的事，直接回這一句（寫了這一行就不寫做法）。

手冊不寫「回答要說到什麼」：寫了小的模型會照著抄、不答人問的那一件（問「第一站做完了嗎？」它回「目前在第 2 站」）。人常問的事，技能的結果要有一行直接說（例：「開始了沒：…」「還要多久：…」）；沒有的補在技能，不寫在這裡。

## 車在哪、要去哪、在做什麼
- 編號：RMF-Q1
- 人會怎麼說：amr_07 在哪；amr_07 要去哪一站；amr_07 有沒有在動；amr_07 現在在幹嘛；車子都在哪
- 對象：車
- 查得到：在哪、有沒有在動、要去哪一站、還要多久到、幾點到、手上是哪一包、有沒有工作、在不在線
- 做法：status_check rmf {車}
- 沒說是哪一個：status_check rmf 全部

## 工作包走到哪、要去哪幾站、做完了沒
- 編號：RMF-Q2
- 人會怎麼說：WP_0815 到哪了；WP_0815 開始了沒；WP_0815 做完了沒；WP_0815 還要多久才到；還有幾包沒跑完
- 對象：工作包
- 查得到：走到哪一站、開始了沒、每一站做完沒、哪一台車在做、在等什麼、等多久了、還要多久到、要去哪幾站、總共幾站、誰送的、幾點送的、幾點做完的、有沒有取消或中止
- 做法：status_check rmf {工作包}
- 沒說是哪一個：status_check rmf 還沒做完的工作包

## 一直看著一個工作包，做完或出事通知我
- 編號：RMF-Q3
- 人會怎麼說：幫我盯著 WP_0815；WP_0815 有狀況告訴我；我不在的時候幫我顧 WP_0815；WP_0815 跑完通知我
- 認得的字：盯、顧一下、幫我顧、看著、追蹤、追、監控、監看、注意、留意、有狀況、有什麼狀況、有問題、有事
- 對象：工作包
- 做法：track {工作包}
- 沒說是哪一個：track 還沒做完的工作包

## 到了某一站、某一步，或某個條件成立時叫我
- 編號：RMF-Q4
- 人會怎麼說：到第三站叫我；車到 p0 叫我一聲；WP_0815 做完第一站提醒我去備料；WP_0815 到第二站跟我說，我要去卸貨；amr_07 電量低於 20 叫我；amr_07 有警告就告訴我；amr_07 充電狀態變了跟我說
- 認得的字：叫我、跟我說、跟我講、告訴我、通知我、提醒我、讓我知道、說一聲
- 對象：工作包、站、車
- 做法：track {工作包}；remind {原話}

## 站能不能用、被誰占、誰在排隊
- 編號：RMF-Q5
- 人會怎麼說：p0 現在有沒有車；p0 可以用了嗎；p0 誰在用；p0 空了沒；哪一站塞車
- 認得的字：有車、有沒有車、可以用、能用、能不能用、可以停、誰在用、空了、空的、有空、排隊、塞車
- 對象：站
- 查得到：有沒有車、能不能用、留給誰、誰在排隊、什麼時候空出來、是幾號點
- 做法：status_check rmf {站}
- 沒說是哪一個：status_check rmf 全部的站

## 為什麼：怎麼卡住、怎麼一直沒動、出了什麼問題
- 編號：RMF-Q6
- 人會怎麼說：WP_0815 一直沒有開始，幫我查一下原因；amr_07 為什麼停住了；WP_0815 卡住了，查一下是什麼問題
- 對象：車、工作包、站
- 查得到：原因
- 做法：自己查
- 提示：
  - 工作包卡住、沒開始、不往下一站：照順序查，查到原因就回報原因與根據——
    ① api_query 查法 snapshot、對象寫工作包（工作包、它的工作項在 distribute 的哪個佇列、配到的車、事件）→
    ② api_query 查法 resources、對象寫配到的車（資源監控的判斷：在做什麼、停滯與原因、工作項到哪一步、排隊與擋著的車、最近的事件）→
    ③ 有授權逾時、或工作項還在授權中：照實寫是時限內這台沒有接受授權（根本沒回還是一直回 no，調度系統分不出：交握只在 ROS 2）。
  - 車停滯、失效、暫停派遣這些資源監控的判斷：api_query 查法 robots、對象寫車；只讀調度系統已經算好的，不要自己從座標推論。

## 要改調度系統的：派工、取消、改派、叫車停下來
- 編號：RMF-Q7
- 人會怎麼說：派 amr_07 去 p0；取消 WP_0815；WP_0815 換別台車做；叫 amr_07 先停；先送 WP_0815 再送 WP_0816
- 認得的字：取消、派工、派車、改派、換別台、先停、先送
- 對象：車、工作包、站
- 做不到：只能看調度系統，不能改；請在調度系統的網頁操作。要先看現在的狀況，我可以查。

## 電量與充電：剩多少電、有沒有在充電
- 編號：RMF-Q8
- 人會怎麼說：amr_07 還有多少電；amr_07 在充電嗎；每台車的電量剩多少；哪台車快沒電了
- 認得的字：電量、電池、沒電、多少電、充電中
- 對象：車
- 查得到：電量（百分比）、有沒有在充電、哪幾台沒有回報電量
- 做法：api_query rmf robots {車}
- 沒說是哪一個：api_query rmf robots
