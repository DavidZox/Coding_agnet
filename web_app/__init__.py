"""網頁（2026-09-26 從 web_console.py 拆出）：純標準庫（不需要 flask／fastapi）的網頁介面。

設計原則：
- 重用 agent_core 的 SkillAgent 與共用函式，不重新定義任何核心規則。
- 左側選單六頁：對話、記住的事、原始文本、定期檢查、模型、系統參數（樣子照調度系統的網頁）。對話那一頁分左右兩側：左邊是使用者與 agent 的對話，右邊是執行過程
  （技能的說明、執行的結果、思考、AI 實際收到的內容）；輸入框旁的「記住」另外叫一次 AI 看整段對話整理成一張卡，按「存」才存（agent_core/main_session/remember.py）。
- 斜線指令沿用命令列的字串（/auto on、/compress…），/menu 列出全部。
- 即時串流：後端每完成一次推論或工具執行，就把該筆事件以 NDJSON（一行一個 JSON）寫回並 flush，前端邊收邊畫；
  流程函式的 events 參數實際上是 EventStream，append 即送出。

模組：state（全域狀態）；flows（回合流程）、commands（斜線指令）、track（追蹤與提醒）、params（模型與系統參數兩頁）都只依賴 state 與 agent_core；
server（HTTP 與 main）把它們接起來；網頁在 static/index.html。
"""
