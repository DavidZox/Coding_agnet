# Agent Harness（本地模型；目前重點：調度系統的資訊統整）

以本地 Ollama 模型（預設 `gemma4:e4b`）為核心的 agent harness，有 CLI 與 Web 兩種介面；決策模型只用本地模型（離線的工廠環境）。

- **目前的重點**（2026-12-17 起）：調度系統的資訊統整——使用者問的、或調度系統推來的狀況，照調度系統自己的文件把散在各處的紀錄整合成人一眼看得懂的幾件事（不是找根因）。
  規劃與現在的狀態在〈[調度系統資訊統整規劃書](docs/調度系統資訊統整規劃書.md)〉；接手開發（新的 session）先讀〈[接續開發說明](docs/接續開發說明.md)〉。
- **框架**（2026-11-23 起；討論與決定在〈[框架討論紀錄](docs/框架討論紀錄.md)〉）：主 session 把要用技能的事「交辦」給**領域 session**
  （`agent_core/domain_session.py`）——它先選領域（`skills_system/DOMAIN.md`，可以多個），再從那些領域的技能清單一次用一個技能：
  有骨架的技能（`agent_core/composite.py`；`skills_system/repo_analysis/` 的 `py_usage`、`count_in_scope`、`find_lines`、`doc_lookup`、
  `cpp_symbol`、`config_trace`：參數附原文由程式核對，程式照骨架執行（低階執行器 `agent_core/edg.py`：照收據守門、第 1 級修正）、照收據套用回退），
  或單步的工具（跟主對話同一條路：確認關卡、存檔 `#編號`、收據）。太長的結果分段提煉；看了結果再決定下一步（再用一個技能、再選領域或回報），
  每一步的狀態由程式管、全部存檔（`logs/domain_jobs/`）。回報的每一項附出處、由程式核對，報告交回主 session，主 session 照項目回答
  （程式核對、附出處那一行的原文）。模型做不穩的情境先問使用者（`agent_core/limits.py`、`config.MODEL_LIMITS`：e4b 收到好幾個檔案裡的數量時這一回合第一次動手之前先問、領域 session 用完上限時照實說做不完；26b 沒有；設計筆記 2.123、2.124）。凍結的工具登記成四個領域（`robotics_infra` 容器與 ROS 2、`rmf_dispatch` 調度系統、`data_analysis`
  錄製的數據、`multimodal` 音檔與影像檔；現在的做法寫在各領域 `SKILLS.md` 的〈做法〉；`/analyze` 是使用者直接指定的，照舊直接執行）。
  2026-11-18～23 的三階層（高階分工、中階、子工作階段）試過的與教訓在〈[設計筆記](doc/設計筆記與已知限制.md)〉2.55。
- **harness 本身**（框架沿用的基礎；目標是找檔案、文件與程式分析做到穩定）：一次一個動作的主對話迴圈、會改變狀態的動作先問使用者
  （確認關卡）、**多段處理長內容**（太長的工具輸出由程式切段、每段一個 worker 提煉、每條事實附行號由程式核對）、**存檔與回顧**（每次的
  原文存成 `#編號`，之後用 `result_recall` 等回到原文）。要用領域的技能的事交辦給領域 session；主對話自己留著的工具（共用的工具、change_dir、file_ops、csv_query、host_runcmd）照舊一次一個動作。
- **凍結的工具**（照現在的樣子保留、能用，不再開發；〈[架構說明 §14](doc/架構說明.md#14-凍結的工具2026-11-17-起不再開發)〉）：
  ROS 2／MCAP 的數據解析（`analysis_run`：程式整理的事實報告）、機器人維運（Docker 容器、容器內的 ROS 2；fih_rmf_system 的調度系統 2026-12-17 起解凍、先只讀，見上面的規劃書）、
  視覺（Web 附圖、`image_inspect`、框選小工具）與語音轉文字。登記成領域，交辦給領域 session 用。

核心想法是**模型不寫程式、只挑技能**：可用的能力是一份技能索引，加上按需載入的規格與既有腳本；會改變實體狀態的動作（派工單、
建容器、容器內非唯讀的指令…）執行前一律由程式請使用者確認。

## 快速開始

**需要**：已在執行的 [Ollama](https://ollama.com/)（先 `ollama pull gemma4:e4b`）、Python 3.10+ 與 `pip install ollama`；附圖需要 `Pillow`。
容器、ROS 2 與數據技能需要宿主機的 `docker` CLI；數據技能另外需要一個有 ROS 2、`python3-mcap`（`pip install mcap`）與 PyYAML 的容器
（要讀自訂訊息型別時，容器裡要有建好的 Workspace）。調度系統技能需要 fih_rmf_system 的 web_console（:8020），離線時可以用
`skills_system/scripts/mock_server.py` 代替。

```bash
python3 web_console.py      # Web：http://127.0.0.1:8765（只綁本機）
python3 Agent_Runner.py     # CLI
python3 -m vision.sniper    # 獨立的「截圖 → 框選 → 視覺推論」小工具：http://127.0.0.1:8766
```

Web 左欄是對話，右欄是系統與工具回傳（另一個分頁是「📊 數據分析」面板）：每次工具回傳有兩張卡，一張是完整原文（附 `#編號`），一張是
「AI 實際收到的內容」。輸入框打 `/` 會跳出指令與技能選單，旁邊有附圖（📷）與 📊 分析模式按鈕；標題列顯示目前的
目標容器、ROS 2 Workspace 與目前分析的數據，🧠 設定主對話的模型。交辦之後領域 session 碰到會改狀態的工具時，左欄出現要確認的卡片，
下方按是／否或取消。

| 常用指令 | 作用 |
|---|---|
| `/auto on`、`/hybrid on` | 工具結果自動加入、連續執行到做完（Web 最多 25 輪）／每次問要不要加入 |
| `/analyze [問題]`、`/analysis_help` | 數據分析（見下面）／數據分析的全部指令 |
| `/guard on`、`/guard off` | 執行前確認的開關（預設開；關閉只限這次執行） |
| `/skill <名稱>`、`/skills` | 手動載入某技能的規格／列出所有技能 |
| `/compress`、`/clear`、`/menu` | 手動壓縮上下文／清空對話／列出全部指令 |

常用的環境變數：`WEB_CONSOLE_MODEL`（Web 的主模型，預設 `gemma4:e4b`；在 🧠 設定過之後以畫面上的為準）、`AGENT_NUM_CTX`（context
上限，預設 32768）、`RMF_WEB_CONSOLE_URL`（預設 `http://localhost:8020`）、`VISION_MODEL`。全部的常數與環境變數見
〈[架構說明 §10](doc/架構說明.md#10-常數與環境變數)〉。

## 數據解析（`analysis_run`；凍結）

**怎麼用**
1. **設定**：右欄「📊 數據分析」→ ⚙️ 設定：預設容器（數據技能都在容器內執行）、數據根目錄（空白＝在容器的 /workspace 底下找
   `experiment_logs`）。
2. **數據**：跟 AI 說「錄 30 秒的核心 Topic」（mcap_recorder），或用現有的實驗資料夾（「看一下 exp_20261014_084506」）。一次最多分析
   3 分鐘，更長的先用 mcap_slicer 切出要看的那段。
3. **問問題**：直接跟 AI 說（「底盤在錄製中途停下來的前後發生了什麼？」，它會選 analysis_run；只問一個值或 Log 時直接用對應的技能），
   或 `/analyze <問題>`，或按 **📊 分析** 進入分析模式。
4. **看結果**：左欄是 AI 依報告的回答（可以接著追問、要它細看某個 Topic 或某段時間）；「📊 數據分析」面板有去重後的 Log、全部 Topic 的事實
   與事實報告。

| 數據分析指令 | 作用 |
|---|---|
| `/analyze [--data 數據] [--topic T] [問題]` | 直接交給 analysis_run（問題省略＝這段錄製期間發生了哪些狀態變化）；報告進主對話，可以接著追問（CLI 與 Web 一樣） |
| `/analysis`、`/analysis jobs` | 看最近一次的報告／列出最近的 job |
| `/analysis_data`、`/analysis_root`、`/analysis_container` | 目前的數據、數據根目錄、預設容器（`-` 清除） |

**怎麼運作**

```
① 事實（程式）　　Log 去重成 L#；量全部 Topic 的全部 Key，整理成 T#＝Topic、E#＝事件、時間線與前後 1 秒的對照
② 重點（程式）　　每個重要的時間點一則（那一刻全部的 Log 與事件），加上到最後跟開頭不同的值、沒有變化的 Topic
③ 報告（程式）　　report.md、主對話的 #編號；一次約 2 秒，不呼叫模型，同一份數據每次一樣
④ 主對話（模型）　依報告回答、討論，要細看時用數據技能；程式核對回答不把先後寫成因果、寫的變化與值跟事實一致（追問的回合也核對）
```

![數據分析的流程](doc/images/數據診斷的流程.png)

| 誰 | 做什麼 |
|---|---|
| 程式（不呼叫模型） | Log 去重、量全部 Topic 的全部 Key、事實的整理（編號、類別、事件、到最後的值、時間線、時間上的對照、同時發生）、重要的時間點與重點、報告組合 |
| 程式核對 | 主對話依報告的回答不寫因果、寫的變化與值（從 A 變成 B、到最後的值、沒有變化、回到初始）跟事實對得上；執行報告的那一回合核對整個回答，之後的回合核對寫到報告的那幾行 |
| 模型 | 主對話：理解問題、依報告回答與討論、用數據技能細看某個 Topic、某段時間或某則 Log |

細節：每一步做什麼、產物存在哪裡、報告的範例見〈[架構說明 §13](doc/架構說明.md#13-數據分析agent_coreanalysis_jobpy全部由程式做2026-11-17-起凍結第-14-節)〉；
設計理由與實測（為什麼全部由程式做）見〈[設計筆記 2.15](doc/設計筆記與已知限制.md)〉。**已知的限制**：一次最多分析
3 分鐘；時間上的對照不代表誰造成誰；主對話的回答只核對寫得出主詞的說法（Key 或 Topic 名稱：從 A 變成 B、到最後的值、沒有變化、
回到初始），中文主詞的說法不核對；字串裡的 JSON 要抽樣八成以上是 JSON 物件才展開成 Key（其他的字串只量訊息流）；固定頻率的 Topic
頻率中途改變不會列成事件。完整的在〈設計筆記〉第 6 節。

## harness 怎麼運作

![架構圖](doc/images/AI_agent_harness的說明.png)

1. 主 session 每輪回一個 JSON `{thought, reply, action}`，harness **只看 `action`**，`reply` 裡的文字不會被執行。
2. `action` 填技能名稱 → 回傳該技能的規格文件（這一輪不執行）；填規格標明的腳本路徑 → 才真的執行。
3. 每次執行的完整原文都存成 `#編號`。回傳超過 500 tokens 時交給獨立 session 依問題提煉——
   長的輸出由程式依結構切段、每段一個 worker、再整合，每條事實附原文的行號、由程式核對，全部的中間產物存在 `logs/extract_jobs/`。
   使用者之後追問舊資料時，模型用 `result_recall <編號>` 回到原文重新提煉。
4. system prompt 只放不常變的內容（KV cache 才能重用）；工作目錄、目標容器、Objective 這些常變的小東西，每次接在送出內容的最後面。
5. 上下文超過水位時，舊對話融合成一份滾動摘要；使用者的原話由程式逐字保留，被壓掉的對話也存成 `#編號`。
6. 主對話的程式把關（`turn_guard.py`）：同樣的動作一直得到同樣的結果時提醒、第四次停下；沒有執行卻宣稱做完時提醒一次；依數據分析的
   報告回答時把先後寫成因果、或寫錯事實時提醒一次。

每一步對應到哪個函式、狀態存在哪裡、要改某件事該看哪裡，見〈[架構說明](doc/架構說明.md)〉。

## 系統推來的事件（第 28 步；2026-12-16 先告一段落）

調度系統推來一件事（推來的那一行、已知、要查的一句「為什麼」），不經過主 session：程式先照排查手冊的查法表查、照資料地圖查推來之前改了什麼，
手冊查到原因時原因由程式照手冊寫（AI 先核對一次）；沒查到時 AI 列猜測、程式先查、
一個一個交辦查證，判根據、往下一層一次，都沒成立就交給值班的人（`agent_core/pushed.py` 的 `investigate`）。量到的：程式做的那幾段穩，要 AI 自己猜沒看過的原因只說對四、五成（設計筆記已知限制 99）；
使用者決定先停在這裡，接下來做調度系統自己的資訊統整（〈[調度系統資訊統整規劃書](docs/調度系統資訊統整規劃書.md)〉，第 0 階段是收斂：2026-12-17 推來的事件只留上面這一條路、評測用的開關與第二種上下文模式拿掉；框架討論紀錄第 4 節）。第 28 步接回來從待辦 #80 開始。

| 想知道的 | 看哪裡 |
|---|---|
| 一站一站怎麼走、每一次叫 AI 看哪一段、所有可能的路 | 〈[流程剪報](docs/流程剪報/README.md)〉（.pptx，用真的演練紀錄走一遍；有短例子） |
| 程式 | `agent_core/pushed.py`（推來的事件）、`agent_core/playbook.py`（排查手冊）、`agent_core/datamap.py`（資料地圖）；給模型的字在 `prompts/harness/pushed.md` |
| 手冊與地圖 | `skills_system/handbooks/rmf_dispatch.md`、`skills_system/maps/rmf_dispatch.md` |
| 演練（不用真的系統） | `evals/incidents/`（觸發表、事件目錄、模擬資料）、`evals/rehearsal/`（`replay.py` 重播、`short_check.py` 短量：跑、打亂成代號判、總表）；資料在 `~/cah_eval/rehearsal/` |
| 為什麼這樣、量到的數字 | 設計筆記 2.155～2.222、已知限制 98、99；框架討論紀錄第 4 節（草案與定案）、第 5 節（每一次量的規則與結果） |

## 技能一覽

| 分類 | 技能 |
|---|---|
| ROS 2 數據解析（凍結；領域 `data_analysis`） | `analysis_run`（程式整理的事實報告）、`mcap_recorder`、`rosout_parser`、`mcap_analyzer`、`mcap_feature_measure`、`mcap_slicer` |
| 檔案系統 | `list_dir`、`search_text`、`find_file`、`change_dir`、`view_file`、`code_ast_reader`、`code_defs`、`host_runcmd`、`file_ops`、`csv_query`（`search_text`、`view_file`、`code_ast_reader`、`code_defs` 是領域 `repo_analysis` 的工具，領域 session 用） |
| 容器（凍結；領域 `robotics_infra`） | `docker_containers`、`docker_images`、`docker_est`、`docker_open`、`docker_runcmd`、`docker_ctl`、`ROS2_workspace_env` |
| ROS 2（容器內，凍結；領域 `robotics_infra`） | `ROS2_domain_id`、`ROS2_topic_list`、`ROS2_topic_echo`、`ROS2_node_list`、`ROS2_node_info`、`ROS2_param`、`ROS2_topic_pub` |
| 系統的 API（唯讀；調度系統的領域 `rmf_dispatch` 用） | `api_query`（讀登記過的服務已經算好的結果：每個服務一份說明檔 `skills_system/services/<服務>.json` 寫查法，系統自己公開的 API 說明列出端點；程式本身不綁任何一套系統。調度系統是 `rmf`：工作包的進度、資源監控的判斷——每台在做什麼、停滯與原因、停在哪，每站的占用與排隊）；會改狀態的（派工、取消、手動交握）先拿掉 |
| 調度系統（領域 `rmf_dispatch`） | `site_map`（場域地圖，讀地圖檔） |
| 多模態（凍結；領域 `multimodal`） | `stt_engine`、`image_inspect`、`image_zoom`（切塊放大：找小東西、看清楚某一部分） |
| 工具結果存檔 | `result_recall`、`result_grep`、`result_view`、`result_list` |
| 記憶 | `modify_memory`（用法寫在 `prompts/AGENT.md` 的記憶協議，不列在索引） |

索引在 [`skills_system/SKILLS.md`](skills_system/SKILLS.md)，每個技能的規格在 `skills_system/tools/<name>.md`；各技能的參數與重點見
〈[設計筆記 §3](doc/設計筆記與已知限制.md#3-技能清單全部功能)〉。

## 評測

| 對象 | 不用模型（改程式之後先跑） | 真模型或真的容器 |
|---|---|---|
| 主對話 | `evals/chat/selftest.py` | `evals/chat/run.py`（情境 × 次數） |
| 技能腳本 | `evals/skills/selftest.py`（需要容器的在沙盒裡跑，沒有就略過） | — |
| 數據解析 | `evals/analysis/selftest.py`、`evals/datagen/check_facts.py` | `evals/analysis/regression.py`（這台的實錄與隨機情境產生器 `evals/datagen/` 的錄製；不呼叫模型，要容器）、`evals/analysis/tools_live.py` |
| 多步驟維運 | `evals/ops/selftest.py`（維運技能） | `evals/ops/run.py`（Docker-in-Docker 沙盒裡真的執行） |
| 提煉 | `evals/chat/extract_selftest.py` | `evals/extract/run.py`（已知答案的長輸出） |
| 真實專案 | `evals/repo/selftest.py`（核對、答案跟固定版本的快照一致） | `evals/repo/run.py`（amr_base 三個套件的 30 題，答案由程式算） |
| 低階執行器 | `evals/edg/selftest.py`（寫好的圖、假的修正模型） | `evals/edg/run.py`（第 1 級修正：故意錯一個參數，看修好或往上交） |
| 交辦與領域 session | `evals/domain/selftest.py`（假的主模型與領域 session 的模型、真的有骨架的技能、低階與工具） | —（真模型看 `evals/repo/run.py`） |
| 評測的完整性 | `evals/integrity/selftest.py`（模型會讀的文字沒有評測世界的名稱） | — |
| 每個階段結束 | `evals/phase_check.py`（離線） | `evals/phase_check.py --model`（harness 的真模型評測，跟 `evals/baselines/` 逐項比；凍結的工具加 `--tools`） |

怎麼跑、情境清單、怎麼讀報表見〈[評測](evals/README.md)〉。

## 目錄結構

```
Coding_agnet/            （資料夾名稱沿用；原本的 coding agent 已移到 ~/Coding_agent_harness）
├── Agent_Runner.py      CLI 入口（實作在 agent_core/cli.py）
├── web_console.py       Web 入口（實作在 web_app/）
├── agent_core/          核心：SkillAgent（由各 mixin 組成）、回覆協議、常數；analysis_job.py＝數據解析、extract.py＝工具回傳的提煉、orchestrator.py＝主 session 這一側的交辦、domain_session.py＝領域 session、composite.py＝有骨架的技能、edg.py＝低階執行器、answers.py＝依報告回答的核對
├── web_app/             Web 介面（純標準庫）：回合流程、slash 指令、HTTP、static/index.html；analysis.py＝📊 面板的後端
├── prompts/             給模型的文字，全部在這裡（可以直接改，不用改程式；README.md＝每個檔案給誰、範本的寫法）
│   ├── AGENT.md         主對話的 system prompt
│   ├── Memory.md        長期記憶（modify_memory 寫入，每輪常駐）
│   ├── harness/         程式組進主對話的字：system prompt 各節、檢索清單、動態區、工具結果的包裝、提醒、下一步建議…
│   ├── summary/         滾動摘要
│   ├── extract/         工具回傳的提煉：worker、整合、user 訊息的標籤
│   ├── domain/          領域 session：system prompt、技能清單、每一步的結果、擋下與交回改的說明、合約的核對
│   ├── edg/             低階執行器的第 1 級修正
│   └── vision/          附圖的影像提取
├── skills_system/       技能：SKILLS.md（索引）、tools/（規格）、scripts/（腳本與共用模組）、DOMAIN.md（領域清單）、repo_analysis/（領域：索引與有骨架的技能）、robotics_infra/、rmf_dispatch/、data_analysis/、multimodal/（凍結的工具登記成的領域：索引與〈做法〉）
├── vision/              視覺模態：擷取、推論、提取、切塊放大（zoom.py）、Web 的框選（web/）、sniper.py（獨立的框選小工具）
├── evals/               評測：chat/、skills/、analysis/、datagen/、ops/、extract/、repo/、edg/、domain/、integrity/、phase_check.py、baselines/；
│                        results/（.gitignore）
├── doc/                 文件（現在的程式）；diagrams/（圖的 .puml）、images/（產生的 PNG）、archive/（第一～九輪的根因版本，只供閱讀）
├── docs/                〈框架討論紀錄.md〉：單一迴圈的框架的討論與決定；〈調度系統資訊統整規劃書.md〉；〈視覺模態說明.md〉：看圖的能力（圖在 images/、來源在 diagrams/）
├── test_data/           實機錄製、正確答案、回歸工具（只在本機，.gitignore）
└── logs/                執行時產生：工具回傳存檔、檢索清單、軌跡、摘要、extract_jobs/、analysis_jobs/、
                         domain_jobs/、edg_jobs/（.gitignore）
```

## 文件

- 〈[架構說明](doc/架構說明.md)〉：每個模組負責什麼、一回合怎麼跑、狀態存在哪裡、要改某件事該看哪裡；數據解析在 §13、凍結的工具在 §14、低階執行器在 §15、有骨架的技能在 §16、交辦與領域 session 在 §17
- 〈[設計筆記與已知限制](doc/設計筆記與已知限制.md)〉：各機制的理由與實測數據、完整技能清單、已知限制、未來方向
- 〈[技能撰寫規範](doc/技能撰寫規範.md)〉：新增或修改技能腳本的規則與怎麼測
- 〈[待辦清單](doc/待辦清單.md)〉：已記錄、還沒做的——框架的步驟（目前的重點）、凍結的工具的下一步
- 〈[長期願景](doc/長期願景.md)〉：AGV/AMR 車隊調度場景的構想、心跳機制與定時任務要注意的事
- 〈[調度系統資訊統整規劃書](docs/調度系統資訊統整規劃書.md)〉：打算怎麼走到調度系統——第 0 階段收斂（開關拿掉、一條路），接著對齊最新的調度系統、有人問才統整、總覽有狀況時主動統整、旁觀試跑、一步一步加上操作（之後會改）
- 〈[視覺模態說明](docs/視覺模態說明.md)〉：看圖的能力做到哪裡——切塊放大走一遍、真實工廠照片的測試、佔據地圖與拓撲圖的整合、26b 與 e4b 的比較（有圖；程式改了就更新）
- 〈[評測](evals/README.md)〉、〈[隨機情境的錄製產生器](evals/datagen/README.md)〉
- 圖的來源在 `doc/diagrams/`，怎麼重新產生見〈[文件導覽](doc/README.md)〉
