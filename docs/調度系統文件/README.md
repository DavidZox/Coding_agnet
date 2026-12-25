# 調度系統的原始文件

使用者 2026-12-17 給的調度系統（fih_rmf_system）文件，用在**資訊整合**（不是找根因）：事件字典（程式把每一筆紀錄翻成系統自己的說法）、
狀況卡（手冊的節：`skills_system/rmf_dispatch/HANDBOOK.md`）、資料地圖（`skills_system/rmf_dispatch/MAP.md`）照這些寫，每一節的「依據」寫是哪一份、
哪一章或哪一張表。怎麼用、做到哪裡見〈[調度系統資訊統整規劃書](../調度系統資訊統整規劃書.md)〉第 4 節。

| 檔案 | 是什麼 | 用在哪裡 |
|---|---|---|
| `2026-12-03_調度系統現行功能說明.pptx`（59 張） | 系統內部怎麼運作：任務層與交通層、派工與挑車、資源監控、交通管制區、讓路的方法、停車告警、異常監督、工作包的狀態與事件、失敗處理（卡片 M）、遙控交接（卡片 N）、總覽「要人處理的」清單 | 地圖的關係與影響；狀況卡的「說明」（系統會怎麼處理） |
| `web_console_guide.pptx`（143 張，〈調度系統網頁 使用說明〉） | 網頁每一個分頁看得到什麼、按得到什麼、誰能按；自動調度 A～N；系統參數；第 6 章常見狀況（看到什麼 → 為什麼 → 怎麼處理）；第 7 章圖資 | 狀況卡（第 6 章：看到什麼、系統會怎麼處理、人要做什麼）；地圖每一節在哪個分頁看得到；建議寫到哪一頁、按什麼、要什麼角色 |
| `system_reference.xlsx`（19 張表） | 事件 470 種（代碼、哪一個部分、等級、什麼時候記、欄位；使用中 464 種）、HTTP 路由 94 個（誰能用、request、response、錯誤）、webhook、錯誤代碼、工作包狀態、MQTT、MQTT 與 ROS 2 對應、ROS 2、節點執行週期與觸發明細（新版多的兩張）、系統參數 178 個、部署設定、憑證（只寫用途，不寫密碼） | 事件字典（`skills_system/rmf_dispatch/dictionary.json`，`make_dictionary.py` 產生：事件、工作包狀態、錯誤代碼、HTTP 路由、系統參數）；狀況卡的「適用」與查法表的代碼、欄位；地圖的事件與欄位；查法（`skills_system/rmf_dispatch/rmf.service.json`） |
| `fields.json`（拓譜欄位表，41 個欄位） | 導航拓樸（拓譜圖的點、路段、區域）每一個欄位的中文名稱、型別、值的說法（例：工位功能 PICKUP＝取貨、進入的順序 FIFO＝先到先進）、指到哪一種物件（例：入口指到點）、什麼物件才有、說明。從 fih_rmf_system 的 `docs/design/resource_monitor/BadeMap1020/rm_requirements/fields.json` 取出（`git show`，f9bd6c614；資源監控器需求的設計文件，地圖編輯器照它產生欄位） | 字典的 `topology`（`make_dictionary.py` 一起產生）：程式把車停的點、所在的區域翻成系統自己的說法（規劃書第 13 節「位置」） |

- **版本**：參考表 2026-12-25 換成 fih_rmf_system 最新的（最後改在 fb300fca1，2026-12-24；使用者把本機的 fih_humanoid_amr pull 到 a0863a5ec，
  用 `git show` 取）：事件 470 種、HTTP 路由 94 個、系統參數 178 個（上一版 456、87、174；多的 14 種事件、改了的 12 種見框架討論紀錄第八十次）。
  產生字典的程式寫的位置改成 `skills_system/rmf_dispatch/dictionary.json`（第四十九次搬過去時沒改，照這一節跑會失敗）。
  上一版：參考表 2026-12-21 換成 fih_rmf_system 最新的（最後改在 55195a090，2026-12-20；使用者把本機的 fih_humanoid_amr pull 到 a1a62c5ff，
  用 `git show` 取）：事件 456 種、HTTP 路由 87 個、系統參數 174 個（上一版 421、84、169；多的 35 種事件、改了的 22 種見設計筆記 2.248）。
  兩份簡報還是使用者 12-17 給的那一版；拓譜欄位表跟最新的一樣。
- **來源**：fih_rmf_system 的 `docs/manual/`：說明書 0～7 章的 markdown（簡報是它的摘要）、簡報與參考表的產生程式（參考表照
  `docs/manual/scripts/reference/` 的 JSON 產生）。fih_rmf_system 只有維護者能改，這邊只讀（`git show`）。
- **不進版控**：這個 repo 推到 GitHub，這四份是公司內部的文件（有內網的位址、平台 API 與憑證的做法），原本就在公司的 GitLab；
  只留在本機（`.gitignore`），這份說明進版控。
- **換新版**：使用者給新版時換掉同名的檔、改上面的版本（拓譜欄位表照上面的路徑從新版的 fih_rmf_system 用 `git show` 取）；在專案根目錄跑 `python3 docs/調度系統文件/make_dictionary.py` 重新產生事件字典
  （只用標準函式庫讀 xlsx；收的每一格有 IP、網址、email、密碼或 token 的值，或表頭、筆數跟〈怎麼讀〉對不上就不產生，印出哪一張哪一格），
  再跑完整的離線測試：地圖與手冊寫的代碼、欄位照新的字典核對（`evals/domain/selftest.py` 的 `t_dictionary_real`），字典跟本機的參考表要一致
  （`evals/integrity/selftest.py` 的 `t_dictionary`）；錄過的模擬資料用 `evals/rmf_sim/sim.py check` 重新核對。
- **字典裡沒有的**：webhook、MQTT、ROS 2、部署設定、憑證那幾張，與「給維護的人」那一欄（規格編號、程式的位置）——要用時改 `make_dictionary.py` 的 `TABLES`，
  照樣過擋的那一關。
