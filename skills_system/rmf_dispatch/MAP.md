---
type: Map
title: 調度系統（fih_rmf_system）的資料地圖
description: 調度系統有哪些東西、記在哪、欄位的意思、跟誰有關——追蹤、流程卡與定期檢查照它把紀錄串到對象，人問一個對象出了什麼事時照它查那一件事件之前改了什麼；什麼情況是什麼原因寫在手冊（rmf_dispatch/HANDBOOK.md）
version: 0.4.7
review: {"source": "fih_rmf_system 的設計文件與程式（只讀，701a1774b）：docs/specs/nodes/resource_monitor.md 的 RSM-D08（資源監控的快照）、RSM-F34（站點）；docs/specs/overview.md 的事件目錄、SYS-D14（參數）、SYS-D15（地圖與名冊）、SYS-D18～D19（重新啟動）；各 node 的參數表；web_console 的系統參數與自動調度；機器人端導航程式的 GlobalPlanner、TaskAgent；導航拓樸的對法照 f9bd6c614 的 web_console/map_routes.py（/api/topology）、site_map.py（resources）與 resource_monitor/resource_ledger.py（占用）", "kind": "專用", "why": "調度系統的資料長什麼樣是這套系統專用的知識，只寫在這份地圖；讀地圖、照一節查的骨架是通用的", "bound": "fih_rmf_system 的資源監控快照與事件目錄"}
---

# 寫法

一種東西一節（`## 名稱`）。每一節：
- 是什麼：一兩句。
- 查法：問系統的哪一種。
- 資料：程式查的地方——資源監控快照的哪一份清單（例：`stations`），或「事件」（系統自己的事件那幾行），或「事件 代碼、代碼」（只有那幾種事件），
  或「log 裡含「字」、「字」的那幾行」（只記在車自己的 log 的東西），或「{車} 的 log」（那台車自己的紀錄）。
- 欄位：要解釋的欄位與意思（其他欄位照字面）。
- 種類：哪幾個欄位是「種類」（值看系統的資料，這裡不寫）。
- 關係：`欄位 → 另一節`（這個欄位的值是另一節的哪一個），程式照它把一節一節連起來。
- 影響：`代碼、代碼`（這一節管哪幾種事件的行為；只寫在資料是指定的那幾行的節）。人問的那一件是那幾種事件時，程式一開始就把這一節那一件之前的紀錄與
  設定頁現在的值放進已知（那一件之前改了什麼）。
- 同一次：`欄位、欄位`（只寫在資料是事件的節）：同一個程式記的、這個欄位的值一樣的行，是系統同一次處理記的，誰先記不一定
  （例：排程先記停車、晚幾毫秒才記計畫發布）。
- 依據：設計文件的出處。

不寫：什麼情況是什麼原因（手冊的事）、個體（哪幾台車、哪幾站，程式從資料列）。

## 車
- 是什麼：車隊裡的一台機器人：資源監控對它的判斷（在做什麼、有沒有停住、手上的工作）
- 查法：api_query rmf robots [車]（在做什麼、停滯、手上的工作、位置、電量；被暫停派遣、判失效、定位不到時也列）
- 資料：robots
- 欄位：state 車自己回報的狀態；activity 資源監控分的四類（moving 在走、idle 閒著、working 在站上作業、stalled 停住了）；stall_reason 停住的原因；is_charging 正在充電；battery_pct 電量（百分比，沒有回報是 -1）；item_id、package_id、target_station 手上的工作項、它的工作包、要去的站；held、hold_reason 被暫停派遣與原因（只指平台或操作員按的暫停派遣；電量低時 distribute 不配工作不是這一欄，看事件 DST_BATTERY_HOLD）；fault_state、fault_reason 失效的判斷；unlocated、nearest 定位不到與最近的點
- 種類：state、activity
- 關係：item_id → 工作項；target_station → 站
- 依據：resource_monitor.md RSM-D08 的 robots

## 站
- 是什麼：業務站點與充電站、待命位這類點：誰停著、誰要來、誰拿到使用權、誰在排隊；是導航拓樸（〈調度端的地圖〉）上的點，station_id 就是拓樸上那一點的 id
- 查法：api_query rmf stations [站]（種類、停著、要來、使用權、排隊；只列有車停著、要來或排隊的站）；全部的點與種類看拓樸 api_query rmf /api/topology --select nodes --fields id,name,object_type
- 資料：stations
- 欄位：object_type 站的種類；capacity 同時能停幾台；occupants 停在站上的車；users 手上工作的目標站是這一站的車；granted 拿到這一站使用權的工作項（這一站已經留給它的車，車可能還在路上，離開才放）；queue 排隊等這一站的工作項（依序）
- 種類：object_type
- 關係：occupants → 車；users → 車；granted → 工作項；queue → 工作項
- 依據：resource_monitor.md RSM-D08 的 stations、RSM-F34

## 占用
- 是什麼：停著的車占著哪一個點或路段（在走的車不算占用）
- 查法：api_query rmf resources [車]
- 資料：occupancies
- 欄位：kind 占的是點（node）還是路段（edge）；resource_id 點的 id（kind node：導航拓樸上的點，也是站的 id），或「起點->終點」（kind edge：edge_ids 是導航拓樸上連這兩點的路段 id）；basis 怎麼認的（到站、推估…）；confirmed 確認過；since 從什麼時候
- 種類：kind、basis
- 關係：robot_id → 車；resource_id → 站
- 依據：resource_monitor.md RSM-D08 的 occupancies

## 交通管制區
- 是什麼：同時只能進幾台的一塊區域（交通管制區、互斥群組）；交通管制區是導航拓樸上框的區域（area_id 就是拓樸上那一區的 id，入口、進入的順序、嚴重阻塞門檻寫在拓樸的欄位），互斥群組是 resource_group_id 一樣的點與路段（拓樸上沒有框）
- 查法：api_query rmf zones [區]
- 資料：areas
- 欄位：kind 交通管制區（traffic_zone）或互斥群組（mutex_group）；capacity 同時能進幾台；robots 在裡面的車
- 種類：kind
- 關係：robots → 車
- 依據：resource_monitor.md RSM-D08 的 areas

## 工作包
- 是什麼：一次送出的一串站（平台格式；網頁「任務派發」直接送的也是）：任務協調一站一站派，一站一個工作項；狀態有送出中、已接受、已指派、執行中、暫停（等處置）、拒收、已完成、已取消、中止，暫停時等人在「工作包」分頁處置（重試此站、略過此站、中止）；調度系統也會自己開（自動調度的去充電、回待命區、回最近的點、失效去檢查點：一站、指定那台車，編號是 AUTO- 開頭，沒有送出、收下）
- 查法：api_query rmf packages（即時畫面的工作包：名字、狀態、走到第幾站、目前的工作項、負責的車；名字的開頭也找得到）
- 資料：事件 WEB_PLATFORM_SENT、ORC_PACKAGE_RECEIVED、ORC_AUTO_CHARGE、ORC_IDLE_RETURN、ORC_REJOIN、ORC_FAULT_PARK、ORC_ITEM_DISPATCHED、ORC_ITEM_DONE、ORC_PACKAGE_PAUSED、ORC_PACKAGE_RESOLVED、ORC_PACKAGE_DONE、ORC_PACKAGE_ABORTED、ORC_PACKAGE_CANCELLED
- 欄位：package 工作包的編號；task 送出那一筆是工作包的名字；stations 要去的站；item 這一站的工作項；station 這一站要去的站；decision 處置（retry 重試此站、skip 略過此站、abort 中止）
- 依據：參考表的〈工作包狀態〉與〈事件〉（fih_rmf_system 的 docs/manual，f9bd6c614）；12.7 模擬調度系統 S1 錄到的工作包（送出那一筆的 task 是送的工作包的 task）；自己開的工作包讀 8af642c33 的任務協調、2026-12-31 錄的去充電與回待命區；一步一步等哪一筆寫在流程卡（rmf_dispatch/FLOWS.md）

## 工作項
- 是什麼：工作包裡的一站一站的工作：要去哪一站、配給哪台車、走到哪一步
- 查法：api_query rmf resources；工作包與 distribute 的佇列看 api_query rmf snapshot
- 資料：items
- 欄位：station 要去的站；robot_id 配到的車；stage 走到哪一步（waiting 申請了、authorizing 授權中、confirmed 確認了）；requested_at 第一次申請的時間（排隊的順位）；held 被扣住
- 種類：stage
- 關係：robot_id → 車；station → 站
- 依據：resource_monitor.md RSM-D08 的 items；overview.md 的業務站點使用權

## 請求
- 是什麼：資源監控請車去等待位、回待命區、去充電、回最近的點（這幾個開關開著時才有）
- 查法：api_query rmf resources
- 資料：wait_requests
- 欄位：reason 為什麼請（例：battery 電量低）
- 種類：reason
- 關係：robot_id → 車
- 依據：resource_monitor.md RSM-D21、RSM-D23、RSM-D25、RSM-D27、RSM-D33

## 事件
- 是什麼：系統自己記的事件（代碼＋欄位，一行一件）
- 查法：api_query rmf events（資源監控最近的事件）；完整的在紀錄資料夾的 rosout.log（`<來源>.event` 那幾行）
- 資料：事件
- 欄位：robot 哪一台；other 另一台（衝突、讓路的對象）；with 擋在前面的那一台（停車告警）；robots 有關的幾台（逗號分開）；resource 哪一個點、路段或站；at 車現在所在的點（例：要去充電時 resource 是充電站、at 是車停的地方）；station 工作項要去的站；task、item 工作項（送出工作包那一筆 WEB_PLATFORM_SENT 的 task 是工作包的名字）；tasks 哪幾筆工作項（逗號分開，例：進逾時冷卻的那幾筆）；package 工作包；reason 原因
- 種類：代碼
- 關係：robot → 車；other → 車；with、robots → 車；resource → 站；at → 站；station → 站；item、task、tasks → 工作項；package → 工作包
- 同一次：request
- 依據：overview.md 的事件目錄（例：RSM_AUTO_CHARGE 的 resource 是充電站、at 是車所在的點；SCH_CONFLICT 的 other 是另一台；RSM_TRAFFIC_HOLD 的 with 是擋在前面的車；RSM_AREA_OVER_CAPACITY、SCH_WAIT_CYCLE 的 robots 是有關的車；DST_OVERPENDING 的 tasks 是哪幾筆工作）；排程（scheduler）發布計畫的那一段程式：同一次排程先記 SCH_TRAFFIC_HOLD、再記 SCH_PLAN_PUBLISHED，兩行帶同一個 request（註解寫明用它對上 predictor 的原始計畫與這一份）；supervisor 收到、丟掉那一份計畫也帶它，是之後的事

## 車自己的紀錄
- 是什麼：機器人端自己寫的紀錄：收到工作、取消、到站、充電、安全模式、網路斷線
- 查法：紀錄資料夾裡檔名寫著車名的 log
- 資料：{車} 的 log
- 依據：toolkit 錄的機器人端紀錄

# 變更與設定

最近改了什麼：設定、重新啟動、連線、地圖、名冊、人的處置。車與站身上看不到，照「影響」連到受它管的那幾種事件。
「影響」是照設計文件與程式寫的這一節管哪幾種事件（整節的，不分哪一個參數）；什麼情況是什麼原因不寫（手冊的事）。

## 系統參數
- 是什麼：系統參數檔裡部署中的程式在讀的參數（排程的衝突與讓路、預測與異常、派工與逾時、資源監控的停滯與定位、速度、MQTT），在網頁的系統參數頁整頁存檔，各 node 約 5 秒內讀到；只有現在的值，沒有歷史
- 查法：api_query rmf /api/tuning（現在的值）；什麼時候改的看事件
- 資料：事件 WEB_TUNING_UPDATED、ADP_TIMER_RELOAD、DST_TIMER_RELOAD、ORC_TIMER_RELOAD
- 欄位：changes 寫進檔案的「參數:值」（整頁存檔，沒改的一般參數也會列，要跟上一筆比才知道改了哪個）；直接改參數檔、重新建置蓋掉參數檔不會記
- 影響：SCH_CONFLICT、SCH_PLAN_PUBLISHED、SCH_TRAFFIC_HOLD、RSM_TRAFFIC_HOLD、SCH_WAIT_CYCLE、SCH_SLOW_EDGE、SCH_L1_SLOW、SCH_L3_NO_WAIT_SPOT、SCH_STOP_TOO_CLOSE、SCH_YIELD_SWAPPED、SCH_DELAY_TRIMMED、SUP_ANOMALY、SUP_STRIKE_LIMIT、SUP_PREDICT_REQUEST、SUP_STATE、SUP_PLAN_WAIT_TIMEOUT、SUP_L3_DUE、SUP_WAIT_LONG、SUP_ROBOT_LEFT、ADP_SPEED_CHANGED、ADP_FALLBACK_START、REG_ROBOT_OFFLINE、RSM_STALLED、RSM_STATION_ARRIVED、RSM_UNLOCATED、RSM_LOCATED、RSM_ROUTE_BLOCKED、RSM_STATION_QUEUED、RSM_STATION_GRANTED、RSM_WAIT_SPOT、DST_TASK_RECEIVED、DST_OVERPENDING、DST_RECOVERED、DST_AUTH_TIMEOUT、DST_AUTH_ABORTED、DST_ASSIGN_BLOCKED、DST_ROBOT_EVICTED、DST_ROBOT_RELEASED、DST_TASK_HELD、API_DISPATCH_HOLD、MQT_ORDER_ABANDONED、MQT_CANCEL_SENT、MQT_ORDER_HELD、MQR_LINK_DOWN、MQT_LINK_DOWN
- 依據：overview.md SYS-D14、SYS-P07；web_console/tuning_routes.py:28-30、:67-235、:406-430；web_console.md WEB-F32-B03～B08；各 node 的參數表（PRD-P04～05、SCH-P04～24、REG-P03、SUP-P01～12、ADP-P01～06、DST-P04～13、DST-P21～22、ORC-P03、RSM-P05～10、RSM-P33～34、MQT-P04～12、MQR-P04～06）；ADP-F06-B01、DST-F26-B01、ORC-F14-B01；設定讀取的規格第 1 節（重讀不記事件）

## 自動調度的設定
- 是什麼：系統參數檔的 auto_dispatch 段：自動調度分頁每張卡片的開關、門檻與每台車固定的點（路線檢查、等待點、閒置回位、自動充電、循環充電、最近的車、任務優先、讓路方式、重新啟動時接回工作包、重新連線的對帳、失效處理、暫停派遣），只能在自動調度分頁改（要 admin），一次改一個；各 node 約 5 秒內讀到（接回工作包只在 orchestrtor 的 configure 讀）
- 查法：api_query rmf /api/auto_dispatch（開關、門檻、固定的點）
- 資料：事件 WEB_AUTO_DISPATCH_UPDATED、RSM_ROUTE_CHECK、RSM_ROUTE_REASSIGN_SWITCH、RSM_WAITING_SPOT、RSM_IDLE_RETURN_SWITCH、RSM_AUTO_CHARGE_SWITCH、RSM_CYCLE_CHARGE_SWITCH、RSM_FIXED_SPOTS、RSM_FIXED_SPOT_INVALID、RSM_NEAREST_ROBOT_SWITCH、RSM_FAULT_SWITCH、RSM_HOLD_BUSY_SWITCH、RSM_REJOIN_SWITCH、RSM_FAULT_REJOIN_SWITCH、SCH_YIELD_METHODS、ORC_RECONNECT_SWITCH、ORC_FAULT_SWITCH、ORC_STEP_SWITCH、ORC_OVERTIME_SWITCH、ORC_RESTORE_OFF
- 欄位：actor 誰改的（登入的帳號）；changes 這一次改的（一次一個：開關:true、門檻:數字、fixed_chargers:車:點,…）；其他幾種是各 node 讀到時記的、實際在用的值——node 重新啟動時也會記，不一定有人改；chargers、parking 每台車固定的充電站與待命位（車:點）——指定了的車只去那一點（被占了就原地等）；沒指定的車挑的時候跳過別台指定的點，空著也不挑
- 影響：RSM_ROUTE_BLOCKED、RSM_ROUTE_UNKNOWN、DST_ROUTE_REASSIGN、DST_ROBOT_RELEASED、RSM_WAIT_SPOT、RSM_WAIT_SPOT_NONE、ORC_WAIT_ITEM、ORC_WAIT_ITEM_DONE、ORC_RELEASE_SENT、RSM_IDLE_RETURN、RSM_IDLE_RETURN_NONE、ORC_IDLE_RETURN、ORC_IDLE_RETURN_DROPPED、RSM_AUTO_CHARGE、RSM_AUTO_CHARGE_NONE、ORC_AUTO_CHARGE、ORC_AUTO_CHARGE_DROPPED、DST_BATTERY_HOLD、DST_ASSIGN_BLOCKED、RSM_CYCLE_CHARGE、RSM_CYCLE_CHARGE_NONE、ORC_CYCLE_HOLD、ORC_CYCLE_CHARGE、ORC_CYCLE_CHARGE_DONE、ORC_CYCLE_RESUME、RSM_NEAREST_ROBOTS、SUP_PREDICT_REQUEST、SCH_CONFLICT、SCH_PLAN_PUBLISHED、SCH_L3_NO_WAIT_SPOT、SCH_WAIT_CYCLE、SCH_DELAY_TRIMMED、SCH_YIELD_SWAPPED、SCH_HEAD_ON_UNRESOLVED、SCH_L1_NO_EFFECT、SCH_STOP_TOO_CLOSE、SCH_TRAFFIC_HOLD、SCH_TRAFFIC_HOLD_CLEARED、RSM_TRAFFIC_HOLD、RSM_TRAFFIC_HOLD_END、SUP_L3_DUE、ORC_PACKAGE_RESTORED、ORC_RESTORED、ORC_ITEM_ASSUMED_DONE、ORC_ITEM_REDISPATCHED、API_WP_RESTORED、API_WP_ABORTED、ORC_RECONNECT_WATCH、ORC_RECONNECT_KEPT、ORC_RECONNECT_ASSUMED_DONE、ORC_RECONNECT_REDISPATCHED、ORC_RECONNECT_RELEASED、RSM_FAULT、RSM_FAULT_RESET、DST_FAULT_ROBOTS、DST_FAIL_KEPT、DST_FAULT_CANCEL、ORC_FAULT_RESTART、ORC_FAULT_DROPPED、ORC_FAULT_HELD、ORC_FAULT_REPEAT、ORC_STEP_RETRY、ORC_PACKAGE_PAUSED、ORC_FAULT_PAUSED、ORC_STATION_DROPPED、ORC_STEP_IGNORED、ORC_OVERTIME、ORC_OVERTIME_PAUSED、DST_OVERTIME_CANCEL、RSM_REJOIN、RSM_REJOIN_NONE、ORC_REJOIN、DST_REJOIN_ROBOTS、API_DISPATCH_HOLD、RSM_DISPATCH_HOLD、ORC_HOLD_PAUSED、ORC_HOLD_DROPPED、ORC_HOLD_RELEASED、DST_HOLD_CANCEL
- 依據：overview.md SYS-D14 的 auto_dispatch、事件目錄（自動調度的四段流程）；web_console/auto_dispatch_routes.py:48-100、:229-254；web_console.md WEB-F608、WEB-F648、WEB-F724（一次送一個）；RSM-P11～32、RSM-P35、DST-P14～20、SUP-P13、SCH-P25～34、ORC-P06～20；dispatch_api.md API-P20～21、API-F197-B01～B06；RSM-F38-B15、RSM-F95-B01～B03、ORC-F86-B01、ORC-F96-B01、ORC-F107-B01、ORC-F134；每台車固定的點：RSM-F104（B01、B02）、資源監控設計 Q97～Q98、手冊 04_auto_dispatch 的每台車的充電站與待命位

## 服務的啟停與重新啟動
- 是什麼：rmf_lifecycle_manager 管的 node（registry、supervisor、predictor、scheduler、adapter、distribute、orchestrtor、resource_monitor；開 MQTT 時加 mqtt_rx、mqtt_tx）的開機、手動重新啟動（soft 不換行程、hard 換行程）與行程當掉被帶回之後的補救；configure 會清掉記憶體裡的佇列、工作包與人工處理（web_console、dispatch_api 不歸它管）
- 查法：看紀錄（事件）
- 資料：事件 RLM_STARTED、RLM_RESTART_REQUESTED、RLM_RESTART_REJECTED、RLM_SEQUENCE_STARTED、RLM_TRANSITION、RLM_PROCESS_SIGNALED、RLM_NODE_DONE、RLM_SEQUENCE_DONE、RLM_RESPAWN_DETECTED、RLM_NODE_UNHEALTHY、LND_TRANSITION_FAILED、REG_STARTED、SUP_STARTED、PRD_STARTED、SCH_STARTED、ADP_STARTED、DST_STARTED、ORC_STARTED、RSM_STARTED、MQR_STARTED、MQT_STARTED、WEB_STARTED、API_STARTED、ERC_STARTED
- 欄位：kind 哪一種（startup 開機、restart 手動、recover 當掉之後的補救）；mode（soft、hard）；reason 呼叫的人寫的原因；node、nodes 哪幾個；outcome 結果（active 是成功，其他是失敗的原因）；problem（unresponsive 沒回應、not_active 不在 active）——RLM_NODE_UNHEALTHY 只記、不會重新啟動；*_STARTED 是那個 node configure 成功（每次重新啟動都記），欄位寫啟動時的設定（store、platform、plan_source、hz、broker、robots）
- 種類：kind、mode、outcome
- 影響：ORC_RELEASE_SENT、DST_RELEASE_RECEIVED、DST_TASK_WITHDRAWN、API_WP_ABORTED、ORC_RESTORED、API_WP_RESTORED、RSM_DISTRIBUTE_SYNCED、ORC_ITEM_RESENT、DST_RM_SYNCED、RSM_STALLED、API_HOLD_RESTORED、SUP_PREDICT_REQUEST、SUP_PLAN_STALE、ADP_FALLBACK_START、MQT_ORDER_RECOVERED、MQT_RECOVER_FAILED
- 依據：overview.md SYS-D18、SYS-D19、SYS-P11、事件目錄的 lifecycle 段；lifecycle_manager.md RLM-F13-B04～B08、RLM-F22；docs/system_recovery/current_state.md 第 6、7 節（supervisor 重新啟動後先用保底速度是 GAP-08 的推論）；launch/rmf_launch.py:74-77

## 資料庫與外部連線
- 是什麼：PostgreSQL（選用，各元件各自開：事件紀錄、工作包、暫停派遣、網頁的名冊）、MQTT broker、平台這幾種連線斷了或恢復
- 查法：看紀錄（事件）
- 資料：事件 ERC_DB_CONNECTED、ERC_DB_UNAVAILABLE、ERC_DB_LOST、ERC_QUEUE_FULL、ERC_RECORDS_REJECTED、WEB_DB_CONNECTED、WEB_DB_UNAVAILABLE、WEB_DB_LOST、API_DB_CONNECTED、API_DB_UNAVAILABLE、API_DB_LOST、API_DB_BACKLOG_FULL、API_DB_BACKLOG_DRAINED、ORC_STORE_FAILED、ORC_STORE_RECOVERED、ORC_RESTORE_FAILED、API_HOLD_SAVE_FAILED、MQR_LINK_UP、MQR_LINK_DOWN、MQT_LINK_UP、MQT_LINK_DOWN、API_PLATFORM_UNREACHABLE
- 欄位：err、error、detail 錯在哪；backlog、pending 還沒寫進去的筆數；dropped 丟掉的；target 連到哪（user@host:port/db）；broker——事件紀錄寫不進資料庫時延後補寫，佇列滿了（ERC_QUEUE_FULL）才真的丟（rosout.log 不受影響）
- 影響：API_WP_ABORTED、ORC_RESTORED、API_HOLD_RESTORED、WEB_ROSTER_STORE_FAILED、REG_ROBOT_OFFLINE、API_WP_UNAVAILABLE
- 依據：overview.md 事件目錄、SYS-P13、SYS-P23；current_state.md 第 4 節；web_console.md WEB-F164-B07；dispatch_api.md API-F16-B03

## 部署設定與時鐘
- 是什麼：.env 的環境變數（RMF_ENABLE_DISPATCH_API、RMF_ENABLE_MQTT、RMF_ENABLE_EVENT_RECORDER、RMF_USE_SIM_TIME、三個 *_STORE、MQTT 與平台的連線設定）與 launch 參數，改了要重建容器；dispatch_api 每 10 秒重讀的憑證；系統不記跑的是哪一版程式
- 查法：看紀錄（啟動時的設定寫在服務那一節的 *_STARTED 的欄位）
- 資料：事件 ORC_STORE_INVALID、API_CONFIG_INVALID、REG_CLOCK_MISMATCH、WEB_CLOCK_JUMP_BACK、WEB_MOCK_STARTED、API_CREDENTIALS_RELOADED、API_CREDENTIALS_INVALID
- 欄位：store（memory、postgres）；robot_time、node_time、diff_sec 機器人與調度系統的時間差；source（sim 模擬重開、system 系統時間往回調）——元件沒開時那一類事件完全不會出現
- 種類：source
- 影響：ORC_RESTORED、API_WP_ABORTED、API_HOLD_RESTORED、REG_ROBOT_OFFLINE、API_AUTH_FAILED、API_TOKEN_REJECTED、WEB_DISPATCH_FAILED
- 依據：overview.md SYS-P10、SYS-P15、SYS-P21～P23；current_state.md 第 3 節、GAP-09；docs/reports/2026-12-03-sim-restart-robot-stays-online.md；deploy_manager/scripts/rmf_deploy.sh

## 調度端的地圖
- 是什麼：調度系統用的拓撲圖（路網、站點、交通管制區），由 launch 參數 map_package、map_scenario、map_filename 決定；scheduler 每一則計畫都重讀，predictor、resource_monitor、distribute 只在 configure 讀（換了檔案、沒重新啟動的照舊用舊的），網頁每次請求讀；dispatch_api 設了平台網址時每 60 秒比對一次版本；地圖裡有點（站、路口、路網點）、路段（兩端的點、單雙向、限速）與區域（交通管制區、禁行區），每一個欄位與值的中文說法在事件字典的 topology 一節（從調度系統的拓譜欄位表產生）
- 查法：api_query rmf /api/map_info（map_id、version、map_filename）；api_query rmf /api/topology
- 資料：事件 WEB_SCENE、PRD_MAP_LOADED、RSM_MAP_WARNING、API_MAP_RECORDED、API_MAP_UPDATED、PRD_MAP_ERROR、SCH_MAP_ERROR、RSM_MAP_ERROR、MQR_MAP_ERROR、MQT_MAP_ERROR、DST_STATION_NAMES_ERROR、API_SITE_UNREADABLE
- 欄位：version、previous_version 地圖庫的版號；stations、edges、nodes、zones 讀到幾個（predictor 啟動時讀到的寫在 PRD_STARTED）；err、detail——地圖庫的選用（history.jsonl、active.yaml）不會讓調度端換圖；沒有 API_MAP_UPDATED 不代表地圖沒改
- 影響：PRD_UNKNOWN_STATION、PRD_NO_EDGE、MQT_ORDER_HELD、ADP_FALLBACK_START、SUP_PLAN_WAIT_TIMEOUT、SUP_ANOMALY、RSM_ZONE_WAIT、RSM_STATION_QUEUED、RSM_FIXED_SPOT_INVALID、RSM_UNLOCATED
- 依據：overview.md SYS-D15、SYS-P01；SCH-P01～03、SCH-F19-B03；PRD-P01～03；RSM-F03、RSM-F11；dispatch_api/map_watch.py:1-13、:36-64；current_state.md 第 3 節；fih_rmf_maps/map_console/map_library.py

## 車上的地圖與軟體
- 是什麼：機器人導航（GlobalPlanner、TaskAgent）開機時載入的拓撲圖；換圖時要叫每台車的 GlobalPlanner 重新讀站點檔（~/reload_map；在跑任務時會拒絕），調度端不知道車上用的是哪一版（/map_version 調度端沒訂閱）；機器人軟體的版本沒有地方記
- 查法：看每台車自己的 log（紀錄資料夾裡檔名寫著車名的）
- 資料：log 裡含「[GP] 地圖載入完成」、「[GP] 地圖檔案未找到」、「[GP] /map_version」、「[GP] 重新讀站點檔」、「[GP] /station_list」、「[GP] 無法透過 fih_rmf_maps 載入拓譜圖」、「GeoJSON 載入」、「已啟動，狀態」的那幾行
- 欄位：map_id、版本、雜湊、站點數寫在那幾行的字裡；調度端看得到的只有 MQT_ORDER_HELD reason=map、REG_ROBOT_ID_MISMATCH、MQR_UNKNOWN_ROBOT
- 影響：RSM_UNLOCATED、PRD_UNKNOWN_STATION、PRD_NO_EDGE、MQT_ORDER_HELD、REG_ROBOT_ID_MISMATCH、MQR_UNKNOWN_ROBOT、REG_ROBOT_OFFLINE、REG_ROBOT_STATUS、RSM_REJOIN
- 依據：機器人端導航程式的 GlobalPlanner（載入地圖、重新讀站點檔、/map_version）與 TaskAgent（GeoJSON 載入、啟動）；fih_rmf_maps/maps/active.yaml；mqtt_tx.md MQT-F42-B05、B06

## 名冊
- 是什麼：兩份不同的名冊：調度端的 robots.yaml（場域資料夾裡，各 node 只在 configure 讀）；網頁「機隊名冊」分頁的模擬平台機器人清單（序號、啟用；DISPATCH_PLATFORM_URL 指到網頁時 dispatch_api 每分鐘查一次）——平台格式的工作包只派給已啟用、符合 robot_requirements、又在 robots.yaml 裡的車
- 查法：api_query rmf /api/roster；調度端的名冊看服務那一節的 *_STARTED 的 robots
- 資料：事件 WEB_ROSTER_SAVED、WEB_ROSTER_REJECTED、WEB_ROSTER_STORE_FAILED、API_PLATFORM_ROBOTS、API_PLATFORM_ROBOTS_RESTORED
- 欄位：op（import、upsert、remove、from_robots_yaml）；actor 誰改的；serials、count；enabled 啟用的序號
- 種類：op
- 影響：WEB_PLATFORM_SENT、WEB_PLATFORM_REJECTED、API_WP_REJECTED、API_WP_UNAVAILABLE、REG_ROBOT_ID_MISMATCH、MQR_UNKNOWN_ROBOT、API_DISPATCH_HOLD、RSM_COMMAND_REJECTED
- 依據：overview.md SYS-D15 的 robots.yaml；web_console.md 第 1 節（機隊名冊與兼任模擬平台）；platform_package.py:254-274；API-F197-B02；RSM-F38-B01；current_state.md GAP-13

## 操作員的處置
- 是什麼：人對車與工作包做的事：資源監控分頁的人工處理（處理 BLOCKED、清掉離線車的保守佔用、對失效的車按已排除，要 admin）；暫停、恢復派遣（網頁名冊的按鈕或平台，經 dispatch_api 送到資源監控）；取消工作包（網頁、admin 強制取消、平台）、處置（retry、skip、abort）、刪 OverPending 的任務——人工處理與暫停派遣只在資源監控的記憶體，它重新啟動就不見
- 查法：api_query rmf robots <車>（held、hold_reason、fault_state）；api_query rmf packages
- 資料：事件 WEB_RESOURCE_COMMAND、RSM_BLOCK_ACK、RSM_OFFLINE_CLEARED、RSM_FAULT_CONFIRM、RSM_COMMAND_REJECTED、WEB_DISPATCH_HOLD、WEB_DISPATCH_RELEASE、API_DISPATCH_HOLD、API_DISPATCH_RELEASE、RSM_DISPATCH_HOLD、RSM_DISPATCH_RELEASE、API_HOLD_RESTORED、API_HOLD_RESTORE_FAILED、WEB_PACKAGE_CANCEL、WEB_PACKAGE_FORCE_CANCEL、WEB_DISPATCH_CANCEL、API_WP_CANCEL、ORC_PACKAGE_CANCELLED、WEB_PACKAGE_RESOLVE、WEB_DISPATCH_RESOLVE、API_WP_RESOLVE、ORC_PACKAGE_RESOLVED、ORC_RESOLVE_IGNORED、WEB_OVERPENDING_CANCEL、DST_TASK_CANCELLED
- 欄位：account、actor、operator 誰按的；action（ack_blocked 處理 BLOCKED、clear_offline 清離線車的保守佔用、confirm_reset 已排除）；result（held、disabled、not_found、unavailable、in_dispatch、timeout、released）；work=true 手上的工作也停——處理 BLOCKED 只拿掉 blocked 標記；取消只撤還沒確認的工作，車不會停
- 種類：action、result
- 影響：DST_HELD_ROBOTS、DST_ASSIGN_BLOCKED、DST_ROBOT_RELEASED、DST_HOLD_CANCEL、ORC_HOLD_PAUSED、ORC_HOLD_DROPPED、ORC_HOLD_RELEASED、MQT_FAULT_CANCEL、RSM_REJOIN、ORC_REJOIN、RSM_FAULT_RESET、RSM_STATION_QUEUED、DST_STATION_WAIT、RSM_ZONE_WAIT、ORC_RELEASE_SENT、DST_RELEASE_RECEIVED、DST_TASK_WITHDRAWN、DST_ABORT_CANCEL、ORC_PACKAGE_ABORTED
- 依據：resource_monitor.md RSM-F38-B01～B24、RSM-F26-B08～B09、RSM-F32-B01、RSM-F95-B02；dispatch_api.md API-F197、API-F209、API-F219；web_console/resource_routes.py:65-77；current_state.md 第 5 節；ORC-F09-B03～B14；DST-F60-B10～B15
