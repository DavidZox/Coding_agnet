---
type: Map
title: 調度系統（fih_rmf_system）的資料地圖
description: 調度系統有哪些東西、記在哪、欄位的意思、跟誰有關——查證時找證據用；什麼情況是什麼原因寫在手冊（handbooks/rmf_dispatch.md）
version: 0.3.0
review: {"source": "fih_rmf_system 的設計文件（只讀，701a1774b）：docs/specs/nodes/resource_monitor.md 的 RSM-D08（資源監控的快照）、RSM-F34（站點）；docs/specs/overview.md 的事件目錄", "kind": "專用", "why": "調度系統的資料長什麼樣是這套系統專用的知識，只寫在這份地圖；讀地圖、照一節查的骨架是通用的", "bound": "fih_rmf_system 的資源監控快照與事件目錄"}
---

# 寫法

一種東西一節（`## 名稱`）。每一節：
- 是什麼：一兩句。
- 查法：問系統的哪一種（上線與演練一樣）。
- 資料：程式查的地方——資源監控快照的哪一份清單（例：`stations`），或「事件」（系統自己的事件那幾行），或「{車} 的 log」（那台車自己的紀錄）。
  給模型看的時候程式把這一行換成資料在哪（有推來那一刻的快照時寫檔名與清單），「種類」後面附這一次資料裡實際的值與筆數；「寫法」這一節與「依據」不給。
- 欄位：要解釋的欄位與意思（其他欄位照字面）。
- 種類：哪幾個欄位是「種類」（值由程式從這一次的資料列，這裡不寫）。
- 關係：`欄位 → 另一節`（這個欄位的值是另一節的哪一個），程式照它把一節一節連起來。
- 依據：設計文件的出處。

不寫：什麼情況是什麼原因（手冊的事）、個體（哪幾台車、哪幾站，程式從資料列）。

## 車
- 是什麼：車隊裡的一台機器人：資源監控對它的判斷（在做什麼、有沒有停住、手上的工作）
- 查法：api_query rmf robots [車]（在做什麼、停滯、手上的工作、位置；被暫停派遣、判失效、定位不到時也列）
- 資料：robots
- 欄位：state 車自己回報的狀態；activity 資源監控分的四類（moving 在走、idle 閒著、working 在站上作業、stalled 停住了）；stall_reason 停住的原因；is_charging 正在充電；item_id、package_id、target_station 手上的工作項、它的工作包、要去的站；held、hold_reason 被暫停派遣與原因（只指平台或操作員按的暫停派遣；電量低時 distribute 不配工作不是這一欄，看事件 DST_BATTERY_HOLD）；fault_state、fault_reason 失效的判斷；unlocated、nearest 定位不到與最近的點
- 種類：state、activity
- 關係：item_id → 工作項；target_station → 站
- 依據：resource_monitor.md RSM-D08 的 robots

## 站
- 是什麼：業務站點與充電站、待命位這類點：誰停著、誰要來、誰拿到使用權、誰在排隊
- 查法：api_query rmf stations [站]（種類、停著、要來、使用權、排隊；只列有車停著、要來或排隊的站）；全部的點與種類看拓樸 api_query rmf /api/topology --select nodes --fields id,name,object_type
- 資料：stations
- 欄位：object_type 站的種類；capacity 同時能停幾台；occupants 停在站上的車；users 手上工作的目標站是這一站的車；granted 拿到這一站使用權的工作項；queue 排隊等這一站的工作項（依序）
- 種類：object_type
- 關係：occupants → 車；users → 車；granted → 工作項；queue → 工作項
- 依據：resource_monitor.md RSM-D08 的 stations、RSM-F34

## 占用
- 是什麼：停著的車占著哪一個點或路段（在走的車不算占用）
- 查法：api_query rmf resources [車]
- 資料：occupancies
- 欄位：kind 占的是點（node）還是路段（edge）；resource_id 點或站的 id；basis 怎麼認的（到站、推估…）；confirmed 確認過；since 從什麼時候
- 種類：kind、basis
- 關係：robot_id → 車；resource_id → 站
- 依據：resource_monitor.md RSM-D08 的 occupancies

## 交通管制區
- 是什麼：同時只能進幾台的一塊區域（交通管制區、互斥群組）
- 查法：api_query rmf zones [區]
- 資料：areas
- 欄位：kind 交通管制區（traffic_zone）或互斥群組（mutex_group）；capacity 同時能進幾台；robots 在裡面的車
- 種類：kind
- 關係：robots → 車
- 依據：resource_monitor.md RSM-D08 的 areas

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
- 是什麼：系統自己記的事件（代碼＋欄位，一行一件），推來的那一行也是
- 查法：api_query rmf events（資源監控最近的事件）；完整的在紀錄資料夾的 rosout.log（`<來源>.event` 那幾行）
- 資料：事件
- 欄位：robot 哪一台；other 另一台（衝突、讓路的對象）；resource 哪一個點、路段或站；at 車現在所在的點（例：要去充電時 resource 是充電站、at 是車停的地方）；task、item 工作項；package 工作包；reason 原因
- 種類：代碼
- 關係：robot → 車；other → 車；resource → 站；at → 站；item → 工作項
- 依據：overview.md 的事件目錄（例：RSM_AUTO_CHARGE 的 resource 是充電站、at 是車所在的點；SCH_CONFLICT 的 other 是另一台）

## 車自己的紀錄
- 是什麼：機器人端自己寫的紀錄：收到工作、取消、到站、充電、安全模式、網路斷線
- 查法：紀錄資料夾裡檔名寫著車名的 log
- 資料：{車} 的 log
- 依據：toolkit 錄的機器人端紀錄
