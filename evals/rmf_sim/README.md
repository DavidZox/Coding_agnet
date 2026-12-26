# 模擬的調度系統（`evals/rmf_sim/`）

在這台用調度系統自己的模擬車跑一套調度系統，錄下**真實的**事件與資料區，給資訊統整的開發與量測用
（[規劃書 12.7](../../docs/調度系統資訊統整規劃書.md)）：資料是調度系統自己記的，不是我們照設計產生的。

## 不碰的東西

- **調度系統一個檔都不改**：原始碼用 `git archive` 從 `~/fih_humanoid_amr` 匯出一份（只讀 git，不 checkout、不 pull），唯讀掛進容器。
- 映像照它的 `amr_base/rmf_env_deployment/Dockerfile` 另建，叫 `cah_rmf_sim:<Dockerfile 最後改的 commit>`，不蓋掉 `fih_rmf_system:latest`。
- 主機上別人的東西：自己的 docker 網路 `cah-rmf-sim`（不用主機的網路）、**ROS_DOMAIN_ID 66**（98、11 測試人員常用；77、78 是調度系統自己的測試用的）、
  port 只開在 127.0.0.1 的 18020（網頁）與 15432（資料庫）。容器 `cah_rmf_pg`、`cah_rmf_sim` 用完就關（`run` 跑完自己關）。
- 建置、資料區、紀錄都在 `~/cah_eval/rmf_sim/`（不進版控）；容器用自己的 uid 執行，檔案不用 sudo 就能刪。
- 資料區裡的金鑰、憑證（`credentials/`、`dispatch_api/keys/`、`dispatch_api/clients.yaml`）不匯出。

## 怎麼跑

```bash
PY=~/aiagent_venv_env/.venv/bin/python
$PY evals/rmf_sim/sim.py image      # 建映像、下載 postgres:17（第一次約 10 分鐘；有了就略過）
$PY evals/rmf_sim/sim.py build      # 匯出原始碼、建置 fih_rmf_msgs、fih_rmf_maps、fih_rmf_system（原始碼沒變就略過；--force 重建）
$PY evals/rmf_sim/sim.py run s1     # 起一套、跑劇本 S1、錄下來，跑完關掉（--keep 留著）；跑的時候 harness 的讀法跟著讀事件資料庫、每秒錄位置要的即時狀態與即時畫面、追蹤跟著跑（列出來的提醒都點）、harness 的網頁跟著跑（點「第 2 站到站」的提醒）；問現況（技能 status_check）跟著跑：每一站在路上問一次、做完 3 秒問一次（`status_asks.jsonl`，〈問現況〉規則 9）
$PY evals/rmf_sim/sim.py run s1 --rebuild   # 同上，但跟著跑的追蹤與網頁都讀到第一站到站之後，把資料庫的容器連資料刪掉、照同樣的設定重建（調度系統自己重連、建資料表），唯讀帳號照部署的方式重建（同一個密碼）；這一次不跟著讀（編號重新算）。框架討論紀錄第 5 節〈st4d〉規則 4
$PY evals/rmf_sim/sim.py run s1 --say gemma4:26b   # 同 run s1，但網頁的提醒改成用說的設：網頁選這個模型、對話框打「/remind 第二站車一到就跟我說」（沒有按鈕上的字，程式對不出來、叫 AI 挑），挑到「第 2 站到站」就按「對」，看到了說一次、附人說的那一句。〈st4r2〉規則 6
$PY evals/rmf_sim/remind_ask.py --model gemma4:26b --runs 3   # 用說的設提醒：remind_ask.json 的每一句（答案跑之前寫好）一句一句問，看挑到的時機、該程式對到的有沒有叫 AI、多久；--fake 是假的 AI 照答案挑（只驗證評測本身）。〈st4r2〉規則 3、4
$PY evals/rmf_sim/look.py site      # 看圖用現在的調度系統再看一次（框架討論紀錄〈v1〉）A：現在部署用的那一張地圖的局部圖，8 個位置照名稱排序再挑最遠的，框站的紅點、框機器人（26b，4 輪）；--fake 不叫模型
$PY evals/rmf_sim/look.py capture   # 〈v1〉B 之一：起一套跑 S1，無頭的 Chrome 開調度系統自己的「即時地圖」（1920×1080、全圖），每 2 秒拍一張整頁，拍之前、之後各記一次頁面畫的車（一樣才留）；跑完關掉
$PY evals/rmf_sim/look.py web       # 〈v1〉B 之二：照規則挑 capture 拍的幾張（停在站旁邊、在走的每一段的中間那一張），每張三題（在哪一站旁邊、車頭朝哪、在哪一個交通管制區；答案由程式從同一刻的車與拓樸算），切塊放大與一次看整張各 4 輪；--shots 給拍的那一次（預設最新）；--fake 不叫模型
$PY evals/rmf_sim/page_live.py --model gemma4:26b   # 真的網頁走一輪：起一套跑 S1，無頭的 Chrome 打字、按按鈕（追蹤與提醒、手冊每一節問一句、按一次「中止」、等通知、開記住的事、模型、系統參數、原始文本、推來的事件那幾頁；走完之後才打開自動推播——不補發、只說一次關著的時候來了幾件），每一步拍一張、收網頁自己丟的錯；改了網頁就跑一次，約 4 分鐘
$PY evals/rmf_sim/sim.py up         # 只起一套（開發時讀它用）；down 關掉；status 看現在的狀態
$PY evals/rmf_sim/sim.py check      # 錄到的事件照事件字典重新核對、送的工作包照流程卡再走一次、每秒的位置重寫重對、追蹤照紀錄的時間重播（含提醒、改成取消的那一次、資料庫重建的那兩次、用說的設的那兩次）、網頁跟著跑的重新核對、問現況照紀錄的時間重播每一秒問每一台車與那一包（〈問現況〉規則 1；跑的時候問的也重新比）（預設最新的一次，可以給紀錄的資料夾；字典、卡、位置或追蹤的程式改了之後用）
$PY evals/rmf_sim/incidents.py run all     # 出事的劇本（推來的事件第 2 段，下面〈出事的劇本〉）：一個一個起一套、讓評測自己的模擬車出事、錄調度系統真的記下的事件、關；也可以只給劇本的名字（list 列出來）
$PY evals/rmf_sim/incidents.py check       # 照現在的規則、事件字典、推來的事件表重新核對錄好的（預設最新的一次）
$PY evals/rmf_sim/incidents.py watch       # 推來的事件監看照錄好的重播（推來的事件第 3 段；不用 docker、不叫 AI；預設每一個劇本最新的一次）：合成幾件、每一件有哪幾筆、為什麼合在一起、怎麼結束；核對不漏不重複、通知的時間；--on-at 秒＝開關晚幾秒才打開
$PY evals/rmf_sim/incidents.py checks      # 定期檢查照錄好的清單重播（第 3 段之 ③b；不用 docker、不叫 AI；預設每一個劇本錄了清單的最新一次）：對話裡寫了哪幾則、推來的每一件怎麼結束、比不接清單早幾秒；核對量法 B′～E（C′；列不到一個週期的算觀察）
$PY evals/rmf_sim/selftest.py       # 自我測試（不用 docker，幾秒；phase_check 的 rmf_sim_selftest）
```

帶起的方式照部署：`deploy_manager/scripts/rmf_deploy.sh`（資料庫的 migration、event_recorder、RMF 的各部分），開事件紀錄
（`RMF_ENABLE_EVENT_RECORDER=true`）；資料庫是一次性的 PostgreSQL 17。唯讀帳號 `ai_agent` 照 fih_rmf_system 的
`docs/design/postgresql/guide.md` 第 4 節建（rmf_reader 群組、預設唯讀、30 秒逾時、最多 5 個連線），harness 也用這種帳號讀。
harness 的讀法（`agent_core/retrieval/eventdb.py`，讀法檔 `skills_system/rmf_dispatch/rmf.service.json` 的 `events_db`）照連線設定檔裡的名稱連（guide.md 5.2）：
`up` 在 `~/cah_eval/rmf_sim/` 寫這一套的 `pg_service.conf` 與 `pgpass`（權限 600，`down` 刪），用的時候設
`PGSERVICEFILE=~/cah_eval/rmf_sim/pg_service.conf PGPASSFILE=~/cah_eval/rmf_sim/pgpass`。
車用 fih_rmf_system 自己的 `docs/hw_spec_analysis/scripts/load/fleet_sim.py`。

## 劇本

| 劇本 | 做什麼 | 狀態 |
|---|---|---|
| S1 照預期走 | 名冊從 robots.yaml 帶入（admin01）→ 一台模擬車在線 → 送一個兩站的工作包（operator01，平台格式 schema 2.0，網頁「直接送」的路）→ 等它結束 → 在系統參數頁改一個參數（engineer01） | 跑過（2026-12-17：事件 208 筆，約 1.5 分鐘做完；規劃書 12.7〈現在的狀態〉） |
| S2 出事 | 改成〈出事的劇本〉（`incidents.py`）：一種事一個劇本 | 見下面 |

劇本扮演在網頁按的人，只對這一套模擬；站與車從這一套自己讀（部署腳本的地圖、robots.yaml、`/api/stations`、`/api/map_info`），不寫死。

## 出事的劇本（`incidents.py`，推來的事件第 2 段；框架討論紀錄第八十五次）

讓車出事、錄調度系統**真的**記下的事件（推來的事件第 3 段的監看、第 4 段的 AI 都拿它重播量）。調度系統一個檔都不改；調度系統自己的模擬車也不改：
評測自己的 `bad_fleet.py` 沿用它的 `FleetSim`、`Robot`（外面包一層），平常跟它一模一樣，被叫出事才不一樣——停發（像斷線：收發不到、手上那一站照樣開完，做完的回報送不出去——真的車也只發一次——記 `fin_dropped`）、
授權不回、走不動、回報 fail（收到取消改回報 recovery、等現場復位）、到站時回報步驟失敗。複製進這一次紀錄的 `logs/`（容器裡看得到）從那裡跑，紀錄留著用的那一份；主機的劇本把指令一行一個寫進紀錄資料夾的
`logs/bad_fleet_cmd.jsonl`，車每 0.1 秒讀新的那幾行，做了什麼寫進 `logs/bad_fleet.jsonl`。要調度系統的開關時照現場的人在網頁「自動調度」改（admin01，只改這一套模擬）：每個劇本先套 `incidents.json` 的 `_現場`（現場的開關；現在只有「離線回來對帳」K 打開，現場真的開了哪幾個還不知道，待辦 #183），劇本自己的再蓋上去。車開機時每台報「能取消」（robot_capabilities，跟真的機器人端一樣）。

劇本與「錄成功要看到的事件」寫在 `incidents.json`（跑之前寫）：`core` 照順序都要有才算錄成（`$fault` 出事的車、`$package` 送的工作包、`$muted` 停發的那幾台）；
`chain` 是推來的事件表〈組合〉那一列寫的鏈，只拿來比對（對不上的回去改 Excel、手冊，不算錄壞）。

| 劇本 | 出什麼事 | 劇本自己改的開關（現場的先套） |
|---|---|---|
| `offline` | 車接下第一站之後斷線約 70 秒，被除名（60 秒）之後回來、停在那一站；K 打開時待命 10 秒後調度系統當成做完（ORC_RECONNECT_ASSUMED_DONE）、派下一站、整包做完。斷線時做完的回報丟了（模擬車記 `fin_dropped`）。恢復之後最多再看 120 秒（`observe_end`；K 關著的現場會一直等，沒結束記一筆觀察，不算錄壞） | — |
| `fault` | 兩台都可以接；接下的那台回報 fail → 換車重做 → 做完之後現場復位 | 「fail 時換車重做」 |
| `step_skip` | 第一站的步驟失敗兩次（自動重試一次）→ 暫停 → 網頁按略過（暫停中的處置 `/resolve`） | 「站點失敗照平台需求處理」 |
| `auth_skip`、`auth_resend` | 車收到授權都不回，逾時兩次 → 網頁按略過此站、重送此站（執行中的處置 `/station`）→ 車恢復 | — |
| `overtime` | 車接下卻走不動，到站超過 20 秒 → 轉暫停 | 「做太久轉暫停」、到站 20 秒 |
| `storm` | 多 4 台（st01～st04）、一起停發（一次 4 台離線）→ 送一個只能給它們的工作包 → 被除名之後一起恢復；恢復之後再看 120 秒（同 `offline`）。調度系統開機時才讀一次車隊清單（robots.yaml），網頁名冊加的車它不訂閱，所以開機前把寫了 6 台的清單（`sim.fleet_list`，存在那一次紀錄的 `robots.yaml`）掛在這一套模擬容器裡建置好的那一份上面（`cmd_up(extra_robots=…)`；原始碼與使用者的資料夾不動）。多加的車只停在路網盡頭（只連一個點）的停車位、臨時停靠位、充電站、工作站，不停路口、路上的點、排隊位；交通管制區不超過容量，有那兩站的那一區留一個位置（`place`、`traffic_zones`）——這張圖只放得下 6 台，放不下就停。第八十六次照名單順序擺了 10 台，一台擋在路口、三台擠進容量 2 的區，工作包被擋住（第八十七次更正） | — |

錄在 `~/cah_eval/rmf_sim/incidents/<時間>_<劇本>/`（不進版控）：`events.jsonl`（全部的事件）、`logs/`（車做了什麼、劇本下的指令、部署與車的輸出）、
`api/before/`、`api/end/`、`api/live.jsonl`（第八十九次起：跑的時候每 1 秒錄一次 `/api/interruptions` 與 `/api/resources`，同一行的 `ws` 是即時畫面最新的一幀；定期檢查照它重播）、`meta.json`（劇本每一步 `steps`、每秒錄了什麼 `live`、出事的車與工作包 `who`、核對的結果 `check`：`core` 要看到的、`chain` 跟 Excel〈組合〉比、
`others` 規則沒寫到的 WARN、ERROR、`pushed` 出事之後每一筆 WARN、ERROR 照推來的事件表分——對到哪一列、代碼在表上但條件不合、不在表上、`dictionary`、`problems`）。

錄好的拿來量推來的事件監看（`incidents.py watch`；框架討論紀錄第八十八次）：照錄的時間一秒一秒交給 `agent_core/background/watch.py`（假的時鐘每秒一圈、假的資料庫照編號放出，寫進去的時間到了才看得到），內容照現在的推來的事件表、資料地圖、字典、流程卡；最後一筆之後再看 quiet＋60 秒，收起來的都收完。核對：對到表的 WARN、ERROR 每一筆只在一件裡出現一次、表上「是」的都在某一件裡；開的時候開關開著的每一件，第一則在看到第一筆之後 wait～wait＋1 秒、兩則至少隔 update 秒、結束與收起來的那一則有出。印每一件與為什麼合在一起，寫回那一次的 `meta.json`（`watch`）。第八十八次七段：82 筆合成 15 件、都對；第八十九次推來的事件表 SUP 的兩列改成「否」之後 8 件（重錄的七段也是 8 件；設計筆記 2.295）。

錄好的拿來量定期檢查（`incidents.py checks`；框架討論紀錄第八十九、九十次）：照每 1 秒錄的清單（`api/live.jsonl`）一秒一秒交給 `agent_core/background/checks.py`（假的時鐘、假的 API 照錄到的回答給），推來的事件同時交給監看、接上清單（待辦 #185）；同一份再跑不接清單的、全程關著、中途打開、中途重新開（存檔還在）。核對（量法寫在動程式之前）：清單上每一筆的出現、解除都說到、最晚週期＋1 秒，同一筆不說兩次，只是告知的（等級 info）不說——列了（或中間不在）不到一個週期的，每一次讀都看不到，算觀察、不算沒過，觀察寫推來的事件有沒有說到同一個東西（前後一個週期內有一筆）（B′，第九十次；原本照字面算沒說到）；推來的一件說到的東西在清單上出現過、後來都不在了，最晚在 max(清單沒有它之後下一次讀, 最後一筆)＋60＋1 秒結束，結束之後 60 秒內不再開一件說到同一個東西的（C′）；關著對話 0 則、中途打開說一次幾件不補發（D）；重新開寫的一樣（E）。印對話裡的每一則、推來的每一件怎麼結束（不接清單的怎麼結束、早幾秒），寫回那一次的 `meta.json`（`checks`，觀察在 `observed`）。第九十次七段都過；auth_resend 有一筆觀察：冷卻只列了 1 秒（模擬的人在第二次逾時後 1 秒就按了重送），每 5 秒讀一次看不到，推來的事件有說到（設計筆記 2.296、2.297）。你加的那幾種（③b 後半：某個東西的現況、太久沒動、系統推來時馬上看一次）由模擬調度系統的自我測試 `t_checks_mine_real` 照錄到的車斷線的樣子量（`replay_checks` 帶 `mine`：重播之前先加的幾項；監看也接上「系統推來時馬上看一次」，跟網頁的背景一樣；設計筆記 2.299）。

錄好的拿來量推來的一件交給 AI 寫（`incident_ai.py`；第 4 段之 ④a，框架討論紀錄第九十三、九十四次）：同一份重播（`replay_checks`，監看接上定期檢查，跟網頁的背景一樣），每一次排出來要交給 AI 的那一秒，跟網頁同一支（`agent_core/background/pushed_ai.py`）；程式先查用真的兩支技能（status_check、handbook_check），只把外面的系統換成假的、只看得到那一秒（含）之前的（事件照寫進去的時間、資源監控與要人處理的照每秒錄的、拓樸照開始前錄的；排程沒有每秒錄，照實讀不到）。答案表 `pushed_answers.json` 在動程式之前寫：每一次通知要問的題目、每一題要答到的點（must，寫在哪一句）與不能說的（never；程式判不了的交給盲判）。`facts` 不叫模型：題目跟答案表一樣嗎、要答到的點卡片上與程式查的各有幾點、叫不到模型只出程式查的；`ai --model 模型 --runs 3`：量法 1～8（每一題都答、只用查到的、答案表的點、人要做的照手冊、卡片照樣準時出與 AI 多久、一次通知最多叫一次（加一次交回）且同一題不問第二次、叫不到模型只出程式查的、卡片與通知跟不接 AI 的一樣），寫 `blind.json`（只有代號）與 `blind_key.json`；`overlay` 把七段照每一段開頭那一件對齊疊在一起（車與站的名字各段分開），開著超過「最多自動問 AI 幾件」時只問排在前面的、按鈕問的只問還沒問的（假的模型，只數叫了誰）。三種都照評測自己的 `AI_MAX`（3）自動問前幾件，不跟網頁的出廠值（0，答案表那一條過了才打開），結果記 `ai_max`。結果在 `~/cah_eval/rmf_sim/incident_ai/<時間>_<做什麼>/`。

## 錄下來的（`~/cah_eval/rmf_sim/runs/<時間>/`）

| 檔案 | 內容 |
|---|---|
| `meta.json` | 劇本做了什麼、什麼時候（`steps`）、送的工作包、結束的代碼、資料庫重建的那一次（`rebuilt`，`run s1 --rebuild`：刪掉資料庫的容器 `at`、新的接受連線 `ready`、唯讀帳號建好 `reader` 的時間，重建之前 `before`、之後 `after`、合起來 `merged` 幾筆）、事件的筆數與每種代碼幾筆、照事件字典核對的結果（`dictionary`：字典沒有的代碼、已移除的代碼、那一種事件沒有的欄位；都對上時三個都是空的）、送的工作包照流程卡走到哪（`flow`：`agent_core/retrieval/flowcards.py` 的 `walk` 加 `problems`——S1 要走到「完成」、一站一輪、站照送的順序、車是模擬的那一台、沒有出事）、跟著讀的結果（`read`：harness 的讀法從送之前的最後一筆每秒往後讀——每次最多 5 筆（故意小：S1 最忙的一秒約 20 筆）、讀滿了接著讀、讀到 50 筆斷線重連一次——跟整份匯出的比；`most` 一次最多讀到幾筆、`paged` 幾次讀滿接著讀；`history` 從這一包的第一筆往後讀；`blocked` 同一個連線設定檔寫入與讀內部的資料表有沒有被擋；`problems` 對不上的地方）、位置（`places`：每秒錄的即時狀態，harness 的 `agent_core/retrieval/places.py` 每一台寫一句，照流程卡走出來的段對——第一輪車接下之前停在出發點、車接下到到站在往這一站的路上、到站之後停在這一站，第一輪配到車到完成之間手上有這一包或保留給它、之前與之後沒有工作，切換的前 1 秒到後 3 秒不判；句子讀回來跟拓樸與字典核對；`watched` 錄了幾次、`judged` 判了幾次、`skipped` 切換前後不判的、`unseen` 車開始回報之前的、`segments` 每一段判了幾次與例句、`problems`；框架討論紀錄第 5 節〈st3p〉）、追蹤（`tracking`：`live` 是跑的時候 harness 的 `agent_core/background/tracking.py` 跟著跑——送出之後每秒試「追蹤 S1 模擬：兩站」、對到就每秒讀一次新的紀錄與網頁（狀態記憶 `agent_core/retrieval/livestate.py`），開始、走完的時間、讀網頁幾次與第一次、最後一次的時間、送出到開始追花了多久（`sent_to_start`）、每一筆第一次讀到的時間差（`read_lag`）、每一步從事件到進度裡第一次有它的秒數（`lags`：最少、最多、幾次）；`replay` 照紀錄的時間重播一次（每一筆在事件的時間加 1 秒之後才看得到、每一秒餵那一秒錄的網頁）；`restart` 重播到第一站到站之後 2 秒把追蹤丟掉、只從存檔重新開；每一份都讀回來核對——照卡走的跟整份紀錄的一樣、完成只說一次、到過的步驟只多不少、每一步都出現過、名字與站數與站名與花多久與已等幾秒對得上紀錄與拓樸、車是資源監控列的、位置那一段跟那一秒的網頁或存的記憶一樣、讀網頁只在追的時候，實際跑的每一步最慢 3 秒；提醒（框架討論紀錄第 5 節〈st4r〉）：跑的時候與重播都把列出來的時機一列出來就點（`reminded` 點過的，要是卡寫的那幾步×送的每一站），`reminders` 每一個的狀態、`remind_lags` 從事件到說了的秒數——每一個說一次、在進度第一次有那一步的那一次讀、字照送的站與拓樸；`cancel` 是紀錄改成第一站到站與做完的中間之後被取消（3 秒後加一筆取消，改的是錄下來的紀錄）再重播一次：沒等到的各說一次（跟結束同一次讀、寫停在哪）、點下去馬上取消的不說、過了才點的「第 1 站到站」點的那一刻直接說幾點到（`late`）；資料庫重建（〈st4d〉）：`rebuild` 是重播到沒改號的那一次進度第一次有第一站到站的那一次讀完，資料庫連資料重建（那時看得到的之後都不見、之後才看得到的從 1 重新編號，改的是錄下來的紀錄）、`rebuild_restart` 是重建的時候沒在跑、2 秒後才重新開——「資料庫重建」說一次（`reset`；`reset_lag` 從重新編號的第一筆看得到、或重新開算）、其他的通知與最後一則進度與提醒的狀態跟沒改號的一樣；沒有重建的每一份都不能說「資料庫重建」；`spoken`、`spoken_restart` 是用說的設的兩次重播（照跑、跟 `restart` 同一刻丟掉重新開），跟點按鈕的同一種比（`asked` 每一個時機說的那一句、誰挑的、挑到哪一個，照按鈕的字說的要程式對到；`notices`）——說過的時機跟點過的一樣、通知的編號與時間一樣、字一樣只多附「｜你說：「那一句」」、最後一則進度與提醒的狀態一樣（〈st4r2〉規則 5）；`live.missed` 跟著跑讀不到的那幾次（沒有重建的不能有；重建的那一次只能在刪掉到唯讀帳號建好之後 3 秒之間，`live.reset_lag` 唯讀帳號建好到說「資料庫重建」，那之前的事件從唯讀帳號建好算慢了幾秒）；`problems`；框架討論紀錄第 5 節〈st4t〉）、網頁跟著跑（`tracking_web`：複製一份專案開 harness 的網頁（`web_console.py`，模型連不到），還沒開始時每秒在對話框打「/track S1 模擬：兩站」，開始之後每 0.2 秒讀一次 `/api/tracking/state`；`polls` 讀了幾次、`started`、`finished`、`slowest_poll` 最慢的一次讀了多久、`lags` 每一步從事件到狀態裡第一次有它的秒數（最少、最多、幾次）、`done_lag` 完成的通知、`notices`、`saved_lags` 網頁自己的存檔照追蹤第一段的規則核對的、`last` 最後讀到的那一則、`error`、`answer` 最後一次打 /track 回的、`reminded` 狀態裡列出「第 2 站到站」時點的（時間與回的；`--say` 的那一次是說的那一句 `said`、回的那一張 `card`、從送出到那一張幾毫秒 `ask_ms`、按「對」回的 `answer`）、`remind_lag` 從那一步的事件到提醒出現在狀態裡的秒數、`blind` 網頁說讀不到事件資料庫的那幾次（第一次、最後一次、幾次；沒有重建的不能有）、`reset_lag` 唯讀帳號建好到「資料庫重建」出現在狀態裡、`problems`——每一次讀到的那一則跟網頁自己的存檔最新的一則一樣（只差「已等幾秒」，那是讀的時候算的）、通知一個一則、每一步、完成與提醒最慢 3 秒；框架討論紀錄第 5 節〈st4w〉〈st4r〉）、原始碼與映像的版本、錄到的資料區檔案 |
| `events.jsonl` | 事件資料庫的全部事件（唯讀帳號用 psql 讀 `analytics.events`，一行一筆；跟 harness 的讀法是兩條路，拿來比）。資料庫重建的那一次：重建之前匯出的（`events_before.jsonl`）照原本的編號、之後的（`events_after.jsonl`）編號接在後面，同一筆（時間、程式、原文都一樣）只留一次 |
| `api/before/`、`api/done/`、`api/after/` | 送工作包前、結束後、改參數後，網頁 GET 讀得到的狀態（資源、中斷、排程、車、站、地圖、導航拓樸、系統參數、自動調度、名冊、工作包） |
| `api/live.jsonl` | 跑的時候每秒錄一次讀法檔 `places` 說的即時狀態（`/api/resources`、`/api/schedule`），一個時間點一行（`at` 是 epoch 秒）；2026-12-21 起同一行多一格 `ws`：即時畫面（`/api/ws`，跑的時候一直開著，約每 0.5 秒一幀）最新的一幀，`age` 是收到之後過了幾秒，還沒收到、斷了寫原因（`error`；斷了照樣給最後那一幀）——api_query 的工作包、佇列那幾種查法讀它，主對話評測〈錄下來的那一秒〉（`evals/chat/run.py --suite now`）用 |
| `tracking/`、`tracking_replay/`、`tracking_restart/`、`tracking_cancel/`、`tracking_rebuild/`、`tracking_rebuild_restart/`、`tracking_spoken/`、`tracking_spoken_restart/` | 追蹤的存檔（跑的時候、重播、中途重新開、改成取消的重播、資料庫重建的兩次重播、用說的設的兩次重播——單數的時機打按鈕上的字（程式對到）、雙數的打「<那一步>的時候叫我」（假的 AI 照答案挑），說的每一句存在旁邊的 `tracking_spoken_asks/`、`tracking_spoken_restart_asks/`（格式同網頁的 `logs/remind_jobs/`）；`check` 重寫後七個）：`<編號>/track.json`（追的是哪一包、從第幾號、讀到第幾號與那一筆的時間、別人的重複的值、最新的那一則、送過的通知、設的提醒）、`rows.jsonl`（這一包留下的紀錄：重新開時照它接著讀）、`progress.jsonl`（每一則進度：時間、句子、走到哪、位置那一段、資料是幾點的）、`notices.jsonl`（完成、結束、出事、提醒、沒等到、資料庫重建） |
| `tracking_web/` | 網頁跟著跑（`run s1`）：`states.jsonl`（每 0.2 秒讀到的 `/api/tracking/state`，`at` 是讀到的時間）、`files/`（網頁自己的存檔，格式同 `tracking/`）、`server.log`（網頁的輸出） |
| `tracking_status/`、`status_asks.jsonl` | 問現況（技能 status_check，〈問現況〉）：`check` 的重播（規則 1，格式同 `tracking/`）；`run s1` 跑的時候問的（規則 9，一次一行：哪一刻、問車與那一包的回答、技能的腳本另外跑一次的回答與多久）。結果寫在 meta.json 的 `status` |
| `appdata/` | 資料區（`/root/.fih_rmf`）照原本的路徑，金鑰、憑證除外：`settings/overrides.yaml`（誰改的、什麼時候）、`startup/<次>/`、`fleet_roster.json`… |
| `logs/deploy.log`、`logs/fleet.log` | 部署腳本與模擬車的輸出（一般的 log 不進事件資料庫，要看就看這裡） |
