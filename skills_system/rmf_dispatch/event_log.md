---
type: Skill
title: 讀事件紀錄（唯讀）
description: 讀登記過的服務（例如調度系統）的事件紀錄：給對象（車、工作的名字或編號）、代碼、往前多久、最多幾筆，程式照時間一筆一行列出來（編號、時間、哪個程式記的、原文），附代碼在字典裡的意思；只讀，不改系統，系統沒有記的不自己推論
version: 1.0.0
dependencies: ["服務的說明檔有事件資料庫的讀法（skills_system/<領域>/<服務>.service.json 的 events_db）", "說明檔 track 一節寫的字典（代碼的意思；沒有字典的服務不附、代碼也不核對）"]
answers: ["內容", "數量"]
topology: {"depends_on": [], "sub_skills": ["event_log"]}
parameters: [{"name": "service", "type": "option", "options_from": {"files": "*.service.json"}, "desc": "讀哪一個系統（這個領域登記的服務；只有一個時不用填）"}, {"name": "target", "type": "text", "desc": "只看某一個對象：車、工作、站的名字或編號（照原文或前面結果裡寫的；不給是全部）"}, {"name": "code", "type": "text", "desc": "只看某幾種事件：代碼（字典裡的寫法，好幾個用「,」隔開；不知道時不給）"}, {"name": "minutes", "type": "number", "min": 1, "max": 10080, "desc": "往前讀幾分鐘（原文說了多久才寫；不給照系統的設定）"}, {"name": "last", "type": "number", "min": 1, "max": 200, "desc": "最多列幾筆（原文說了才寫；不給 20 筆）"}]
receipt: {"counts": ["rows"], "items": [], "fields": ["service", "who?", "codes?", "last_id?"]}
live: true
review: {"source": "登記過的服務的事件紀錄（事件資料庫）", "kind": "通用"}
---

# 什麼時候用
人要看某一個對象（車、工作）最近記了哪些事件、某一種事件最近幾筆時用：程式照時間一筆一行列出來，回答照原文的編號、時間與內容。
問車現在在哪、工作走到哪用 status_check；系統已經算好的判斷（停滯、失效、暫停派遣）用 api_query。

# 骨架
```json
{"nodes": [
  {"id": "read", "tool": "event_log",
   "args": ["{service}", {"if": "target", "args": ["{target}"]}, {"if": "code", "args": ["--code", "{code}"]},
            {"if": "minutes", "args": ["--minutes", "{minutes}"]}, {"if": "last", "args": ["--last", "{last}"]}],
   "expect": ["pass", "empty"], "report": "事件紀錄", "why": "照時間列系統記的事件"}
]}
```

# 回退
```json
[]
```

# 策略與 SOP
1. 回答照列出來的原文：編號、時間、代碼與欄位不改；代碼的意思照附的字典說，字典沒寫的不自己解釋。
2. 讀到 0 筆：名字或代碼可能跟系統記的寫法不一樣——不給對象或代碼再讀一次，看系統記了哪些名字，再問使用者是哪一個；不要說成「沒有發生」。
3. 讀滿了（第一行寫更早的沒有列）：照實說只列了最後幾筆，不要自己猜更早發生了什麼。
4. 只列紀錄、不判斷原因：系統沒有記的原因不要自己補。

# 用途
使用者要看**某一個對象最近記了哪些事**（「<名稱> 最近記了什麼？」）、**某一種事件最近幾筆**，或要看某一段時間的原始紀錄時用。程式照說明檔的讀法讀事件資料庫，
照時間一筆一行列出來（舊→新），附讀到的代碼在字典裡的意思。只讀，不改系統。排查手冊（handbook_check）的每一步也照這個讀法讀。

# 語法
`EXECUTE: scripts/event_log_cmd.py <服務> [對象] [--code 代碼,代碼] [--minutes 分鐘] [--last 筆數] [--fields 欄位,欄位] [--upto 編號]`

# 參數
- 服務：登記過的服務名稱（說明檔要有事件資料庫的讀法）。
- 對象：名稱或編號，照系統紀錄裡的寫法（任一個欄位的值是它就算，值是好幾個用「,」連起來的、其中一個是它也算；不給是全部）。
- `--code`：只讀這幾種代碼（字典裡的寫法；字典沒有的回 `[ERROR]` 附相近的）。
- `--minutes`：往前讀幾分鐘（不給照說明檔的往前看多久）。
- `--last`：照時間列最後幾筆（不給 20 筆，最多 200 筆）。
- `--fields`、`--upto`：程式（排查手冊）與人打「/」用的：對象只看這幾個欄位；讀到這一筆為止（含，事件的編號）。

# 範例
`EXECUTE: scripts/event_log_cmd.py fleet_mgr amr_07`
`EXECUTE: scripts/event_log_cmd.py fleet_mgr amr_07 --code AMR_HALTED,AMR_RESUMED --last 5`
`EXECUTE: scripts/event_log_cmd.py fleet_mgr --minutes 30`

# 回傳
`[PASS] 「<服務>」的事件紀錄（往前 N 小時；對象「<對象>」；代碼 …）：讀到 M 筆，照時間列（舊→新）`，下面一筆一行 `編號 N　時:分:秒.毫秒 [等級] 記的程式：原文`，
接著 `## 讀到的代碼的意思（字典）` 每一種一行，最後一行是讀法。讀滿了第一行會寫更早的沒有列。讀到 0 筆：`[PASS] …：讀到 0 筆。下一步：…`。

# 異常
- 服務沒有登記、說明檔沒有事件資料庫的讀法：`[ERROR]` 列出有讀法的服務。
- 代碼不在字典：`[ERROR] 字典裡沒有 <代碼> 這種代碼（相近的：…）`，照字典的寫法再讀。
- 讀不到事件資料庫（沒開、連線設定、帳號）：`[ERROR] 讀不到「<服務>」的事件資料庫：…`，把原因照實告訴使用者。
