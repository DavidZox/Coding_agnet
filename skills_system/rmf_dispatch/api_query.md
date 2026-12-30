---
type: Skill
title: 讀系統的 API（唯讀）
description: 讀登記過的服務（例如調度系統）已經算好的結果，不改任何東西：挑一種查法看一筆一行（帶 id 或名稱只看相關的，帶秒數看一段時間的變化），查法沒有的查系統公開的 GET 端點；系統沒有算的不自己推論，照實說沒有
version: 2.0.0
dependencies: ["服務的說明檔（skills_system/<領域>/<服務>.service.json）"]
answers: ["內容", "數量", "位置"]
topology: {"depends_on": [], "sub_skills": ["api_query"]}
parameters: [{"name": "service", "type": "option", "options_from": {"files": "*.service.json"}, "desc": "讀哪一個系統（這個領域登記的服務；只有一個時不用填）"}, {"name": "view", "type": "option", "options_from": {"file": "*.service.json", "key": "views"}, "desc": "查法：要看哪一種（每一種在查什麼寫在下面）"}, {"name": "target", "type": "text", "desc": "只看相關的：車、站、工作包的名字或 id（照原文或前面結果裡寫的）"}, {"name": "watch", "type": "number", "min": 1, "max": 300, "desc": "看一段時間的變化：秒數（原文說要看多久時才寫；跟查法一起用）"}, {"name": "endpoint", "type": "command", "desc": "查法沒有的才用：系統公開的 GET 端點（/ 開頭；有哪些：查法與端點都不寫，跑一次就列出來）"}, {"name": "select", "type": "command", "desc": "跟端點一起用：選到回應裡的哪一份清單或物件（欄位名）"}, {"name": "where", "type": "command", "desc": "跟端點一起用：篩，寫成 欄位=值（好幾個用 , 接）"}, {"name": "fields", "type": "command", "desc": "跟端點一起用：只留這些欄位（用 , 接）"}, {"name": "limit", "type": "number", "min": 1, "max": 200, "desc": "最多列幾筆（查法照說明檔，端點預設 30）"}]
receipt: {"counts": ["rows?", "total?", "shown?", "reads?", "events?", "fields?", "services?", "views?", "endpoints?", "streams?"], "items": [], "fields": ["service?", "view?", "target?", "query?", "ready?", "seconds?"]}
live: true
review: {"source": "登記過的服務的 API（REST 的 GET、WebSocket 的推送）", "kind": "通用"}
---

# 什麼時候用
要看系統自己已經算好的狀態、判斷、清單（例如車在做什麼、有沒有停住與原因、站的占用、事件、要人處理的）時用：挑一種查法，系統的結果一筆一行（代號換成字、id 換成名稱、時間寫成幾秒前）。
只問一台車在哪、一個工作走到哪、一個站能不能用，用 status_check（程式寫好一句）；路網的形狀用 site_map。

# 骨架
```json
{"nodes": [
  {"id": "query", "tool": "api_query",
   "args": ["{service}", {"if": "view", "args": ["{view}"]}, {"if": "endpoint", "args": ["{endpoint}"]}, {"if": "target", "args": ["{target}"]},
            {"if": "watch", "args": ["--watch", "{watch}"]}, {"if": "select", "args": ["--select", "{select}"]}, {"if": "where", "args": ["--where", "{where}"]},
            {"if": "fields", "args": ["--fields", "{fields}"]}, {"if": "limit", "args": ["--limit", "{limit}"]}],
   "expect": ["pass", "empty"], "report": "系統的結果", "why": "讀系統已經算好的結果"}
]}
```

# 回退
```json
[]
```

# 策略與 SOP
1. 只讀系統已經算好的，不要自己從座標或別的欄位推論；系統沒有提供的（說明檔的提醒寫了不在這個服務的），照實說沒有，不改用別的方法湊。
2. 查法照表單上每一種的說明挑；帶對象（id 或名稱）只看相關的；一段時間有沒有在動、怎麼變：同一個查法加秒數。
3. 查法沒有的才用端點：查法與端點都不寫跑一次，會列出每一種查法、系統公開的 GET 端點與提醒；選、篩、欄位只跟端點一起用。
4. 結果裡「（讀法：…）」是那種資料的意思（說明檔寫的），回答照它解釋，不自己猜。
5. 位址照說明檔（環境變數或預設值）；要換位址，請人自己打「/api_query <服務> … --url <位址>」。
6. 只讀：POST、PUT、DELETE 不提供——使用者要改東西，請他在那個系統的介面操作。

# 用途
系統自己已經算好的（狀態、判斷、清單）直接讀它的結果，不要自己推論。每個服務有一份說明檔寫好常用的查法；系統自己公開的 API 說明列出其他可以查的端點。
* `api_query`：列出登記的服務。
* `api_query <服務>`：這個服務的查法（每個在查什麼）、REST 的 GET 端點、推送、提醒（哪些資料不在這個服務、要用哪個技能）。**第一次用某個服務先看這個。**
* `api_query <服務> <查法> [對象]`：整理好的一筆一行（代號換成字、id 換成名稱、時間寫成幾秒前）；對象寫 id 或名稱，只看相關的。好幾段一起的查法一次讀完。
* `--watch 秒`：一段時間裡每一筆的變化（哪個欄位、什麼時候、從什麼變成什麼、時間占比；期間新增的事件）。不加只是一瞬間。
* `api_query <服務> <路徑>`：查法沒有的，查系統公開的 GET 端點（以 / 開頭）：`--select` 選到裡面的清單或物件、`--where 欄位=值` 篩、`--fields` 只留這些欄位，一筆一行。

# 語法
`EXECUTE: scripts/api_query_cmd.py [服務]`
`EXECUTE: scripts/api_query_cmd.py <服務> <查法> [對象] [--watch 秒]`
`EXECUTE: scripts/api_query_cmd.py <服務> <路徑> [--select 欄位] [--where 欄位=值[,欄位=值]] [--fields 欄位,欄位] [--limit N]`
* `--watch` 1～300 秒，只能用在查法；`--select`、`--where`、`--fields` 只能用在路徑。`--where` 的值照回應的寫法（文字照原樣；true、false、null、數字照 JSON）。
* `--limit` 1～200（查法照說明檔，路徑預設 30）。`--url`：服務的位址（預設照說明檔寫的環境變數或預設值）。

# 範例
`EXECUTE: scripts/api_query_cmd.py fleet_mgr`　`EXECUTE: scripts/api_query_cmd.py fleet_mgr robots amr_07`　`EXECUTE: scripts/api_query_cmd.py fleet_mgr robots amr_07 --watch 30`　`EXECUTE: scripts/api_query_cmd.py fleet_mgr /api/topology --select nodes --where object_type=WORKSTATION --fields id,name`

# 回傳
查法：`[PASS] <服務>｜<查法>：N 筆（各類幾筆）；幾秒前的資料` + 一筆一行（`- amr_07：閒著（idle）｜自報 standby｜位置 p0｜…`）；好幾段的分 `## 段落`。
`--watch`：`[PASS] …觀察 N 秒…` + `## 結束時` + `## <段落>的變化`（`--- #1 amr_07：變化 3 次`、`  +5.0s 位置：p3 → p0`）+ `## 期間新增的事件`；中途斷線時第一行是 `⚠️ 只觀察到 N 秒就中斷`。
路徑：清單一筆一行（JSON），物件列欄位（清單與物件只寫筆數）；`--where` 篩不到時列出那個欄位有哪些值。

# 異常
* 沒有這個服務、查法，對象找不到：`[ERROR]` 附相近的與有的名稱，照著改。
* 路徑不在系統公開的 GET 端點：`[ERROR]`。這個技能只讀，POST、PUT、DELETE 不提供——使用者要改東西，請他在那個系統的介面操作。
* `--select` 選不到、`--where` 的欄位每一筆都沒有：照 `[ERROR]` 列出的名稱改。
* 服務還沒有資料：`[PASS]` 寫原因與下一步（稍等再看）。
* 連不上、逾時、握手失敗：回報使用者（或用 `--url` 指到正確位址）。觀察中斷：照第二行再跑一次。
