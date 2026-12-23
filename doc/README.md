# 文件導覽

| 文件 | 給誰看 | 內容 |
|---|---|---|
| [架構說明](架構說明.md) | 想看懂或修改程式的人 | `agent_core/`、`web_app/` 由哪幾個模組組成、其他資料夾（§4.3）、上下文怎麼管、一回合怎麼跑、工具回傳管線、執行前關卡、給程式讀的收據（3.8）、狀態與持久化、CLI／Web 對照、常數、「要改什麼看哪裡」、評測（§12）、凍結的工具（§14）、單一迴圈（§15～§17，§15 開頭是從問題到答案的流程圖）：低階執行器（照收據執行工具節點的圖、第 1 級修正）、有骨架的技能（領域與技能的規格、合約、骨架、回退、need 交回領域 session）、交辦與領域 session（選領域、一次用一個技能、太長的結果提煉、回報的核對、依報告回答的核對與照項目排、帶著上一次的經過再交） |
| [設計筆記與已知限制](設計筆記與已知限制.md) | 想知道某個機制為什麼長這樣的人 | 每個機制現在的做法、理由與實測數據（主對話的程式把關在 2.12，工具回傳的提煉在 2.16，持續驗證在 2.17，給模型的字搬進 prompts/ 在 2.22，拿掉的功能在 2.25、2.26；三階層（2026-11-18～23）試過的與教訓在 2.55，單一迴圈（交辦與領域 session，含有骨架的技能、低階執行器、收據、依報告回答的核對、真實專案評測）在 2.56，跟 A 比與參數表單在 2.57、2.58，兩個模型各適合的場景在 2.59，彙整加回與工具表單的寫法在 2.60，調度系統的資訊統整從 2.223 起；中間空的編號是刪掉的舊紀錄，只剩標題與「收起來了」一行的是 2026-12-18 收起來的，原文在 git 7eca157）；完整技能清單（§3）；驗證方法；已知限制（§6）；未來方向 |
| [技能撰寫規範](技能撰寫規範.md) | 寫技能、改技能的人 | 規格文件的格式（給程式看的欄位 1.1、有骨架的技能 1.2）；腳本輸出的結構（第一行、章節、截斷的說明、狀態標記放最後；給程式讀的收據 2.1）；[ERROR] 要寫原因與下一步；可以自己用（不讀標準輸入、逾時、不留背景程序）；測試放 `evals/skills/` |
| [待辦清單](待辦清單.md) | 要決定下一步做什麼的人 | 已記錄、還沒做的：單一迴圈的步驟、每一步看到還沒做的與接下來的方向、架構整合驗證過要沿用的做法、凍結的工具的項目 |
| [框架討論紀錄](../docs/框架討論紀錄.md) | 參與定框架的人 | 單一迴圈（主 session、領域 session）的方向、已定與待討論的問題、步驟、每一輪的討論紀錄 |
| [收起來的部分](收起來的部分.md) | 想把收起來的功能接回來的人 | 2026-12-18 整理 repo 收起來的數據解析、找原因的列猜測與程式查證、演練：原文在 git 的哪個 commit、收了哪些程式與文件、怎麼接回來；沒收、照舊凍結的有哪些 |
| [長期願景](長期願景.md) | 關心延伸方向的人 | AGV/AMR 車隊調度場景的構想（尚未實作）、實作心跳機制與定時任務時要注意的事 |
| [評測](../evals/README.md) | 改了程式或 prompt、想知道有沒有變好的人 | 主對話、技能腳本、多步驟維運、提煉、真實專案、低階執行器、交辦與領域 session、評測的完整性各組，與每個階段結束時的 `phase_check.py`：怎麼跑、怎麼加情境、怎麼讀報表 |
| [調度系統文件](../docs/調度系統文件/README.md)（原始文件只在本機） | 寫排查手冊、資料地圖的人 | 調度系統的功能說明簡報、網頁使用說明、參考表（事件、API、參數）；版本與來源 |

## 圖

圖的來源（`.puml`）在 `diagrams/`，產生的 PNG 在 `images/`。

| 圖 | 來源 | 內容 |
|---|---|---|
| ![架構](images/AI_agent_harness的說明.png) | `diagrams/AI_agent_harness的說明.puml` | 元件與資料流；第一關（`gate.py`，〈role〉第三版：AI 看到這一句之前程式先查裡面的名字，主 session 在同一段對話裡的第一次回覆先從對話手冊的清單挑一種，程式照挑的做——直接回、自己做由主 session 回，問先前的照對話知識拓樸載入那幾行答（名字在存過的結果的內容裡就交給主 session 打開那一筆；那一則會變、背景也沒在追時，先問這一句是回顧還是往下），挑到領域的事由程式照 goal 組交辦單，看不出來的列按鈕；`logs/gate_jobs/`）；主 session 管對話與存檔回想，目標容器與 ROS 2 Workspace 只在領域 session 的動態區；`vision/`（框選／上傳 → 結構化提取 → `[vision result]`）與使用者介面、SkillAgent、技能、偽技能（result_recall）、一次性 session（提煉、滾動摘要、視覺）、`logs/` 底下各種存檔（含收據 `<存檔>.receipt.json`、檔頭記的記憶種類與動作的紀錄 `actions_index.md`、領域 session 的 `domain_jobs/` 與低階的 `edg_jobs/`）、確認關卡的範圍；交辦：主 session 把子目標與要回答的項目（每一項是使用者的原話）連同前文交給領域 session（`domain_session.py`）→ 程式核對 → 選領域、一次用一個技能（只寫名稱，下一輪填程式給的參數表單；有骨架的技能由 `composite.py` 照骨架與回退、`edg.py` 執行；工具走主 session 同一條路）、太長的結果分段提煉、決定回報或再選 → 報告 #編號交回、停在確認關卡時程式直接問使用者；系統推來的事件（`pushed.py`）先照排查手冊（`playbook.py`、`skills_system/<領域>/HANDBOOK.md`）查、再交給領域 session，回覆由程式組（不經過主 session）；網頁的 📍 追蹤（`web_app/track.py` 背景每秒讀事件資料庫與系統網頁，照流程卡寫進度與通知到 `logs/tracking/`，網頁每 1 秒讀 `/api/tracking/state`；⏰ 提醒：點還沒到的時機，到了另外說一次；事件資料庫重建或還原過說一次、照新的編號接著追，讀不到時車的位置照樣更新；伺服器重新啟動照存檔接著追（`rows.jsonl`）；全部是程式、不叫 AI，不經過主 session）；問車在哪、工作走到哪的技能 `status_check`；一句話一份（`cases.py`，人可以按 👍／👎）；推來的事件手冊沒查到時不叫 AI |
| ![一回合](images/AI_agent_harness的狀態轉移.png) | `diagrams/AI_agent_harness的狀態轉移.puml` | 一回合的狀態機；第一關（1c：在等「對嗎？」時打的對／不對程式照做、先查這一句裡的名字、主 session 在同一段對話裡的第一次回覆先挑一種、列按鈕等人按、直接回／自己做到 2、問先前的先翻那幾行（那一則會變時先問是回顧還是往下，往下的到 5d；名字在存過的結果的內容裡就打開那一筆，到 2；照別的節答到了程式直接回）、交辦由程式照 goal 組直接到 5d）；動態區：主 session 的只有工作目錄、Objective、先前的東西的目錄（2），容器與 ROS 2 Workspace 在領域 session 的（5f）；「/<技能名> <參數>」程式直接叫那個技能、不進模型，你打的那一句與結果寫進對話紀錄（/track、/remind 也是，在網頁的背景跑；追蹤的按鈕——停止、提醒——不經過一回合）；確認關卡擋哪些（同樣的動作之前做過時說明多一行「之前做過」）；Dispatch 的偽技能；交辦（5d：整理（三欄只留使用者說過的原話、問句整句放進項目）與核對（最新這一則的每一句都放進了一欄）、交給領域 session（附前文：這一則之前的對話；背景與限制不交下去）、再交辦時帶著上一次的經過、報告存成 #編號交回）、領域 session（5f：每一輪回一個狀態——選領域、用一個技能、回報；選了技能的下一輪填參數表單、有骨架的技能的合約與 need、太長的結果提煉、上限與擋重複（用到上限時，回報過的照最後一次回報收尾，沒回報過的先請它照做到的回報一次）、第一次回報裡還沒查清楚的地方由程式寫成問句、照項目分組交回（交回過的，下一次回報再看一次、只問新的：往下一層，最多兩次）、回報的核對——出處是這一回合之前的即時狀態、動作或改過的檔案時附事實交回）與領域 session 停在確認關卡（5e：程式轉問、接回同一步；這個模型做不穩的問題——e4b 收到好幾個檔案裡的數量——在 4 這一回合第一次動手就同樣 5e 先問；e4b 用完上限說做不完）；回覆寫到長度上限被截斷的重問（3）；回答前的核對（3c：沒動作卻說做了、依數據分析的報告回答、依交辦的報告回答的 answers（含報告的編號與數字沒漏），沒過的交回修一次；依交辦的報告回答由程式照項目排、附出處那一行的原文；引用之前存的即時狀態或動作不交回，模型照清單與讀回的事實判斷）；system prompt 的檢索清單附程式算的事實、另列最近執行過的動作（2）；附圖時的視覺提取（1b），以及附圖分析在 prompt、壓縮、下一句話裡的位置；回合結束時把這一句串成一份紀錄、設的提醒還沒按的補一句（7） |
| ![從問題到答案](images/從問題到答案的流程.png) | `diagrams/從問題到答案的流程.puml` | 單一迴圈的動態流程（2026-11-23，泳道的活動圖；第一關 2026-12-19、第三版 12-20、先查 12-22、回顧／往下 12-23）：使用者 → 程式先查這一句裡的名字 → 主 session 在同一段對話裡的第一次回覆從對話手冊的清單挑一種 → 程式核對、存一筆 → 問先前的：那一則會變時先問是回顧還是往下（往下的交給查它的領域查最新的），其他的程式翻那幾行（名字在存過的結果的內容裡就交給主 session 打開那一筆、哪裡都沒有就交回重挑、其他照那幾行答）→ 挑到領域的事由程式照 goal 組交辦單（直接回、自己做交給主 session；看不出來的列按鈕）→ 這個模型做不穩的問題（e4b 收到好幾個檔案裡的數量）這一回合第一次動手之前先問使用者 → 主 session 交辦（子目標、背景、限制與要回答的項目，每一筆是使用者的原話）→ 程式整理與核對交辦（只留原話、問句整句放進項目、每一句都放進了一欄）→ 領域 session（附前文）選領域（程式載入這些領域的技能清單）→ 每一輪用一個技能（只寫名稱，下一輪填程式給的參數表單）：有骨架的技能（每個參數一欄、附原文，程式核對、沒過的重填一次；`composite.py` 照〈骨架〉排圖、`edg.py` 執行工具節點、〈回退〉加節點或換技能，缺參數、要縮小範圍時 need 交回領域 session；程式照收據算的彙整存成 #編號）或工具（args 寫成 JSON、照抄佔位符的交回重填；確認關卡、存檔 #編號、收據）→ 太長的結果分段提煉（錨點是子目標、項目與使用者前面的話）→ 看了結果再用技能、再選領域或回報（answers；第一次回報裡還沒查清楚的地方由程式寫成問句、照項目分組交回，查到的只改那幾項，交回過的下一次回報再看一次、只問新的（最多兩次）；程式核對；出處是之前存的即時狀態、動作或改過的檔案時附事實交回）→ 報告存成 #編號交回（e4b 用完上限時說做不完）→ 主 session 照報告一項一項回答（或只帶沒答到的再交辦）→ 程式核對 answers（含報告的編號與數字沒漏）、照項目排好給使用者；會改狀態的工具停下來由程式問使用者；藍＝程式、橘＝模型、綠＝程式核對、黃＝回退、紅＝問使用者、紫＝存檔；最後一句話一份與 👍／👎 |
| ![系統推來的事件與排查手冊](images/系統推來的事件與排查手冊.png) | `diagrams/系統推來的事件與排查手冊.puml` | 系統推來的事件（第 28 步，泳道的活動圖；2026-12-18 整理）：推的一邊分好推來的那一行、要查的、已知與其他附上的 → 沒有要查的那一題不叫模型 → 程式讀排查手冊（一類事件一節，查法表＋建議表）、對上事件代碼與欄位的那一節照表查（推來的那一刻之前的行、後面的列接前面記下的值、沒查到記「查過、沒有」）、查到的行加進已知、挑出建議 → 程式查推來之前改了什麼（照資料地圖的「影響」，管推來那種事件的設定、重新啟動、操作…推來之前的紀錄與設定頁現在的值，放進已知）→ 那一節有「查（固定）」的選項時 AI 一次選一個、程式照它查 → 手冊查到原因時原因由程式照手冊說、交辦一次只問處理建議（領域 session 的回報由程式核對：一定要答、寫查不到的交回、程式給的行可以直接當出處）；手冊沒查到時不叫 AI：照實說系統的紀錄只到這裡、列手冊寫的做法、請值班的人確認 → 回覆由程式組、存檔；建議只給人看，AI 不自己動手；藍＝程式、橘＝模型、綠＝程式核對、紫＝存檔／手冊（列猜測、判根據、往下一層與核對手冊收起來，以前的圖在 git 7eca157） |
| ![工具回傳管線](images/AI_agent_harness的工具回傳管線.png) | `diagrams/AI_agent_harness的工具回傳管線.puml` | 原文存檔（檔頭記記憶的種類：動作、即時狀態、檔案內容；第一版領域的腳本另外寫收據給程式讀）→ 規格文件、提煉過的、程式整理好的報告（交辦的結果）直接給原文 → 太長的提煉（程式切段 → 每段一個 worker（程式核對）→ 程式列出核對過的事實、整合只寫回答，程式核對回答與行號；照收據對得到檔案的事實附 `檔案:行號`、回答把存檔的行號寫成檔案的行號交回修）→ 檢索清單（每一行附程式算的事實：之前的 session、技能、即時狀態或動作的紀錄；另列最近執行過的動作）→ result_recall（好幾份加起來放得進一段時合成一段、一個 worker 一起讀；開頭寫那幾份的事實）；退路（`/summarize off`、提煉沒成功、重點不比原文短）；領域 session 的結果也走這一套（錨點換成交辦的子目標與項目，下一步建議只寫它能用的 result_grep／result_view）；中段是附圖的影像分析（提取 → 存成 #編號 → 〔附圖分析〕進清單 → 併進訊息），同一套 recall |
| ![prompts 與流程的對應](images/prompts與流程的對應.png) | `diagrams/prompts與流程的對應.puml` | 給模型的字都在 `prompts/`：第一關 `harness/gate.md` 與對話手冊 `skills_system/conversation.md`（第一關的清單）、主對話（AGENT.md、Memory.md、harness/，含 `system_prompt.md` 的工具回傳怎麼進上下文的規則與「交辦」一節、交辦的結果與 answers 沒有通過核對的說明 `domain.md`、檢索清單每一行的事實與最近執行過的動作 `tool_use_index.md`、動態區 `state_tail.md`（主 session 的：工作目錄、Objective、先前的東西的目錄；領域 session 的：工作目錄、容器、ROS 2 Workspace）、直接叫技能寫進對話紀錄的字 `direct.md`）與各種獨立 session（summary/、extract/、vision/、低階執行器的第 1 級修正 edg/、用說的設提醒叫 AI 挑的 `harness/hear.md`、領域 session `domain/session.md`（含對照限制、拒絕過的不再問、第一次回報的問句 `gaps`）；領域 session 的提煉與截斷說明 `followup.md` 的 `sub_*`、`reduced_sub`）各用哪些檔案，誰組 prompt、輸出的 schema（主對話的回覆在有交辦的報告時多 answers、action 一律最後；領域 session 每一輪一個 state：domains／skill／report，選了技能的下一輪填那個技能的參數表單）；`skills_system/` 的 SKILLS.md（拿掉領域的工具）、`DOMAIN.md`（給程式讀）、技能規格、領域與有骨架的技能（領域的說明也組進主對話的「交辦」一節；說明、〈什麼時候用〉、參數給領域 session，〈骨架〉〈回退〉給程式）也是模型會讀的；留在程式裡的只有程式的輸出（工具結果、報告、[ERROR]）與程式認的標記；各 session 用哪個模型；領域 session 的動態區多現在在背景追的（`state_tail.md` 的 background） |
| ![py_usage](images/複合技能_py_usage.png) | `diagrams/複合技能_py_usage.puml` | 複合技能 py_usage（2026-11-23）：Python 的名稱用在哪裡：搜 .py（整個字）→ AST 分出定義、呼叫、import；回退：0 筆先看範圍裡的 C++ 檔（有就換成 cpp_symbol），沒有就搜整個工作目錄；太多行、太多檔案時 need 交回領域 session 縮小範圍（附各子目錄的筆數）；結果交回領域 session |
| ![count_in_scope](images/複合技能_count_in_scope.png) | `diagrams/複合技能_count_in_scope.puml` | 複合技能 count_in_scope（2026-11-23）：範圍裡的數量：檔名符合的檔案（find_file）、每個檔案提到一段文字的筆數（search_text）；數量是腳本算好的（files 含 / 時兩個節點都比對整個路徑）；兩個參數都沒寫、搜尋逾時時 need 交回領域 session |
| ![find_lines](images/複合技能_find_lines.png) | `diagrams/複合技能_find_lines.puml` | 複合技能 find_lines（2026-11-23）：提到一段文字的每一行與前後兩行、每個檔案幾筆（search_text）；逾時時 need 交回領域 session 縮小範圍 |
| ![doc_lookup](images/複合技能_doc_lookup.png) | `diagrams/複合技能_doc_lookup.puml` | 複合技能 doc_lookup（2026-11-23）：照一份文件回答：在指定的那一份文件裡搜問題提到的名稱（同一行含最多個名稱的先列）；0 筆時 need 交回領域 session 換字；看前後、照結果裡的名稱接著找由領域 session 決定 |
| ![cpp_symbol](images/複合技能_cpp_symbol.png) | `diagrams/複合技能_cpp_symbol.puml` | 複合技能 cpp_symbol（2026-11-23，11-26 先列有本體的定義）：C++ 的名稱與設定：先列有本體的定義（code_defs `--has`：名稱或所屬的類別有這些名稱，附第幾行到第幾行；宣告不列），再搜 C++ 檔（同一行含最多個名稱的先列，附前後 2 行）；0 筆搜整個工作目錄；看整個函式、接著找別的名稱由領域 session 決定 |
| ![config_trace](images/複合技能_config_trace.png) | `diagrams/複合技能_config_trace.puml` | 複合技能 config_trace（2026-11-23）：沿著 launch、設定檔、程式追一個名稱：在這幾種檔裡搜（附前後 2 行）；0 筆搜整個工作目錄；用一次查一站，下一站由領域 session 照結果裡的名稱再用 |
| ![node_params](images/複合技能_node_params.png) | `diagrams/複合技能_node_params.puml` | 複合技能 node_params（2026-11-27）：ROS 節點的參數與預設值：在節點所在的套件或目錄的 C++ 與 Python 檔搜宣告參數的寫法，每一行就是一個參數與預設值；沒有一處交回決定目錄或改用 config_trace |

複合技能（有骨架的技能）的七張圖照 `skills_system/repo_analysis/<名稱>.md` 的 parameters、〈骨架〉與〈回退〉畫：橘＝模型（領域 session 填參數）、綠＝程式核對、藍＝程式照骨架做、黃＝回退（程式照條件自動改做）、紅＝交回領域 session 決定（need）、紫＝交回領域 session 的結果。改了技能要一起改圖。

改完 `.puml` 後重新產生 PNG，一律用本機離線渲染（不要用線上的 PlantUML 伺服器：圖的內容會離開這台機器）。`~/tools/plantuml/` 放了 Temurin JRE 21 與
plantuml.jar（1.2026.8，從 Maven Central 下載）；這台機器沒有 Microsoft JhengHei，字型換成系統的 Noto Sans CJK TC 再渲染
（`.puml` 本身不改，照舊寫 JhengHei）：

```bash
cd doc && T=$(mktemp -d)
sed 's/"Microsoft JhengHei"/"Noto Sans CJK TC"/' diagrams/AI_agent_harness的說明.puml > $T/AI_agent_harness的說明.puml
~/tools/plantuml/jre/bin/java -Djava.awt.headless=true -DPLANTUML_LIMIT_SIZE=16384 -jar ~/tools/plantuml/plantuml.jar \
  -tpng -charset UTF-8 -failfast2 $T/AI_agent_harness的說明.puml && cp $T/AI_agent_harness的說明.png images/
```

有 Microsoft JhengHei 的機器（原作者的環境：`/home/david/Software_quality_checking_pipeline/tools` 有 PlantUML、字型與 fontconfig）：

```bash
cd doc
PH=/home/david/Software_quality_checking_pipeline/tools
FONTCONFIG_FILE=$PH/fontconfig/fonts.conf GRAPHVIZ_DOT=/usr/bin/dot \
  $PH/jre/bin/java -Djava.awt.headless=true -DPLANTUML_LIMIT_SIZE=16384 -jar $PH/plantuml.jar \
  -tpng -charset UTF-8 -failfast2 -o ../images diagrams/AI_agent_harness的說明.puml
```

寫 `.puml` 時注意：字型沒有 emoji（會變成方框，請用文字）、Noto Sans CJK 也沒有 ✗；同一行有兩個 `--`（例如 `--from --lines`）會被當成刪除線，要寫成 `~--`。
