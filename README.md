# Agent Harness（本地模型；目前重點：調度系統的資訊統整）

以本地 Ollama 模型（預設 `gemma4:e4b`）為核心的 agent harness，有 CLI 與 Web 兩種介面；決策模型只用本地模型（離線的工廠環境）。

- **目前的重點**（2026-12-17 起）：調度系統的資訊統整——使用者問的、或調度系統推來的狀況，照調度系統自己的文件把散在各處的紀錄整合成人一眼看得懂的幾件事（不是找根因）。
  規劃與現在的狀態在〈[調度系統資訊統整規劃書](docs/調度系統資訊統整規劃書.md)〉；接手開發（新的 session）先讀〈[接續開發說明](docs/接續開發說明.md)〉。
- **第一關**（2026-12-19 起，12-20 第三版；`agent_core/gate.py`、對話手冊 `skills_system/conversation.md`；框架討論紀錄第 5 節〈role〉）：人說的每一句，程式先做它確定的（「/」開頭、按鈕、網頁在等「對嗎？」時打的對／不對），其他的先查再挑：程式先查這一句裡的名字在各領域現在的名單上是什麼（例：哪個系統的哪一個工作、哪一台車、主機上的哪一個容器、哪一個檔案），接在使用者那一句後面，再由**主 session 在同一段對話裡的第一次回覆**挑對話手冊的一種——一般對話、問先前的、主 session 自己做、哪個領域的事、不清楚（列按鈕）——程式照挑的做，不照它說的做；不另外叫看不到這段對話的 AI。一般對話、自己做的第一次回覆能用就是這一回合的回覆；挑到領域時交辦單由程式寫，要做什麼用第一次回覆寫的 goal（程式核對名字，沒過照原話）。問先前的：主 session 只看對話知識拓樸（`skills_system/conversation_map.md`）的目錄（每一節有幾行），挑了程式先翻手冊「要看」的那幾節——一行都沒有、或沒有人說的名字，交回一次重挑；有就在同一段對話裡照那幾行答、程式核對出處——答到了程式直接回，答案在存過的結果裡交給主模型打開，沒寫到列按鈕問交給哪裡查；所有按鈕附理由。每一句存一筆（`logs/gate_jobs/`）。
- **先照領域手冊做**（2026-12-23 起；`agent_core/handbook.py`、`skills_system/<領域>/HANDBOOK.md` 第二部分〈人問的事〉，現在只有調度系統寫了）：挑到的領域有手冊時，AI 只從目錄挑是哪一節（車在哪、工作包走到哪、一直看著、到了叫我、站能不能用、要改的做不到），程式照那一節查或做，AI 看著結果用一兩句回答、程式核對，直接回給人，下面附系統查到的原文與「不是問這個」按鈕。一句叫 AI 三次、2～3 秒；手冊沒有的、找原因的（為什麼卡住）、照手冊查不到的，才照下面的框架看技能清單自己查。
- **框架**（2026-11-23 起；討論與決定在〈[框架討論紀錄](docs/框架討論紀錄.md)〉）：主 session 把要用技能的事「交辦」給**領域 session**
  （`agent_core/domain_session.py`）——它先選領域（`skills_system/DOMAIN.md`，可以多個），再從那些領域的技能清單一次用一個技能：
  有骨架的技能（`agent_core/composite.py`；`skills_system/repo_analysis/` 的 `py_usage`、`count_in_scope`、`find_lines`、`doc_lookup`、
  `cpp_symbol`、`config_trace`：參數附原文由程式核對，程式照骨架執行（低階執行器 `agent_core/edg.py`：照收據守門、第 1 級修正）、照收據套用回退），
  或單步的工具（跟主對話同一條路：確認關卡、存檔 `#編號`、收據）。太長的結果分段提煉；看了結果再決定下一步（再用一個技能、再選領域或回報），
  每一步的狀態由程式管、全部存檔（`logs/domain_jobs/`）。回報的每一項附出處、由程式核對，報告交回主 session，主 session 照項目回答
  （程式核對、附出處那一行的原文）。模型做不穩的情境先問使用者（`agent_core/limits.py`、`config.MODEL_LIMITS`：e4b 收到好幾個檔案裡的數量時這一回合第一次動手之前先問、領域 session 用完上限時照實說做不完；26b 沒有；設計筆記 2.123、2.124）。凍結的工具登記成三個領域（`robotics_infra` 容器與 ROS 2、`rmf_dispatch` 調度系統、
  `multimodal` 音檔與影像檔；現在的做法寫在各領域 `SKILLS.md` 的〈做法〉）。
  2026-11-18～23 的三階層（高階分工、中階、子工作階段）試過的與教訓在〈[設計筆記](doc/設計筆記與已知限制.md)〉2.55。
- **harness 本身**（框架沿用的基礎；目標是找檔案、文件與程式分析做到穩定）：一次一個動作的主對話迴圈、會改變狀態的動作先問使用者
  （確認關卡）、**多段處理長內容**（太長的工具輸出由程式切段、每段一個 worker 提煉、每條事實附行號由程式核對）、**存檔與回顧**（每次的
  原文存成 `#編號`，之後用 `result_recall` 等回到原文）。要用領域的技能的事交辦給領域 session；主對話自己留著的工具（共用的工具、change_dir、file_ops、csv_query、host_runcmd）照舊一次一個動作。
- **凍結的工具**（照現在的樣子保留、能用，不再開發；〈[架構說明 §14](doc/架構說明.md#14-凍結的工具2026-11-17-起不再開發)〉）：
  機器人維運（Docker 容器、容器內的 ROS 2；fih_rmf_system 的調度系統 2026-12-17 起解凍、先只讀，見上面的規劃書）、
  視覺（Web 附圖、`image_inspect`、框選小工具）與語音轉文字。登記成領域，交辦給領域 session 用。

核心想法是**模型不寫程式、只挑技能**：可用的能力是一份技能索引，加上按需載入的規格與既有腳本；會改變實體狀態的動作（派工單、
建容器、容器內非唯讀的指令…）執行前一律由程式請使用者確認。

## 快速開始

**需要**：已在執行的 [Ollama](https://ollama.com/)（先 `ollama pull gemma4:e4b`）、Python 3.10+ 與 `pip install ollama`；附圖需要 `Pillow`。
容器與 ROS 2 的技能需要宿主機的 `docker` CLI（ROS 2 的技能在容器裡執行；要讀自訂訊息型別時，容器裡要有建好的 Workspace）。調度系統技能需要 fih_rmf_system 的 web_console（:8020），離線時可以用
`skills_system/scripts/mock_server.py` 代替。

```bash
python3 web_console.py      # Web：http://127.0.0.1:8765（只綁本機）
python3 Agent_Runner.py     # CLI
python3 -m vision.sniper    # 獨立的「截圖 → 框選 → 視覺推論」小工具：http://127.0.0.1:8766
```

Web 左欄是對話，右欄是系統與工具回傳：每次工具回傳有兩張卡，一張是完整原文（附 `#編號`），一張是
「AI 實際收到的內容」。AI 最後那一則回覆下面有 👍／👎（👎 可以寫哪裡不對）：每一句的過程串成一份記在 `logs/cases/`，
有問題的另外整包留著，之後整理經驗用。處理中「送出」會變成「⏹ 中止」，再按一次就停：AI 正在寫的馬上斷，正在跑的技能等它跑完，左欄寫做到哪裡，可以直接接著問。
輸入框打 `/` 會跳出指令與技能選單，旁邊有附圖（📷）；標題列顯示目前的
目標容器與 ROS 2 Workspace，🧠 設定主對話的模型。交辦之後領域 session 碰到會改狀態的工具時，左欄出現要確認的卡片，
下方按是／否或取消。

| 常用指令 | 作用 |
|---|---|
| `/auto on`、`/hybrid on` | 工具結果自動加入、連續執行到做完（Web 最多 25 輪）／每次問要不要加入 |
| `/guard on`、`/guard off` | 執行前確認的開關（預設開；關閉只限這次執行） |
| `/<技能名> <參數>`、`/skills` | 直接叫一個技能（程式照技能的規格讀參數、會改東西的先問、結果存成 `#編號` 也寫進對話；不叫 AI；打 `/` 點一個技能會填好名字、輸入框上面寫用法）／列出可以直接叫的技能與用法 |
| `/compress`、`/clear`、`/menu` | 手動壓縮上下文／清空對話／列出全部指令 |
| `/status_check rmf <車、工作包或站的名字>`（平常直接問「某一台在哪」「某一包到哪了」「某一站可以用了嗎」就好，照領域手冊用這個技能） | 問車在哪、工作包走到哪、站能不能用：程式看名字決定是哪一種，人常問的一件一行直接說，開頭寫資料是幾點的；每一台寫「全部」、每一站寫「全部的站」；不用先追蹤 |
| `/track <名字或編號的開頭>`（用自己的話說的交給 AI，它會選這個技能） | 📍 追蹤一包工作包：伺服器在背景每秒讀，左欄一則進度一直更新，做完、結束、出事另外說；對到好幾包時列按鈕；進度那一則的「⏰ 提醒我」列還沒到的時機（流程卡寫的，例：每一站的到站、這站做完），點一個，到了另外說一則、等不到了說一次「沒等到」；也可以用說的：`/remind <什麼時候提醒你>`（程式先對按鈕上的字，對不出來才請 AI 從列的挑，你按「對」才等）；除了這一步全部是程式，追的時候照樣可以跟 AI 對話，AI 每一輪看得到背景在追什麼、在等什麼 |

常用的環境變數：`WEB_CONSOLE_MODEL`（Web 的主模型，預設 `gemma4:e4b`；在 🧠 設定過之後以畫面上的為準）、`AGENT_NUM_CTX`（context
上限，預設 32768）、`RMF_WEB_CONSOLE_URL`（預設 `http://localhost:8020`）、`VISION_MODEL`。全部的常數與環境變數見
〈[架構說明 §10](doc/架構說明.md#10-常數與環境變數)〉。

## harness 怎麼運作

![架構圖](doc/images/AI_agent_harness的說明.png)

人說的每一句先過第一關（上面〈第一關〉）；照它挑的做法，主 session 接著這樣跑：

1. 主 session 每輪回一個 JSON `{thought, reply, action}`，harness **只看 `action`**，`reply` 裡的文字不會被執行。
2. `action` 填技能名稱 → 回傳該技能的規格文件（這一輪不執行）；填規格標明的腳本路徑 → 才真的執行。
3. 每次執行的完整原文都存成 `#編號`。回傳超過 500 tokens 時交給獨立 session 依問題提煉——
   長的輸出由程式依結構切段、每段一個 worker、再整合，每條事實附原文的行號、由程式核對，全部的中間產物存在 `logs/extract_jobs/`。
   使用者之後追問舊資料時，模型用 `result_recall <編號>` 回到原文重新提煉。
4. system prompt 只放不常變的內容（KV cache 才能重用）；工作目錄、Objective、先前的東西的目錄這些常變的小東西，每次接在送出內容的最後面（目標容器與 ROS 2 Workspace 只接在領域 session 的：主 session 管對話與存檔回想）。
5. 上下文超過水位時，舊對話融合成一份滾動摘要；使用者的原話由程式逐字保留，被壓掉的對話也存成 `#編號`。
6. 主對話的程式把關（`turn_guard.py`）：同樣的動作一直得到同樣的結果時提醒、第四次停下；沒有執行卻宣稱做完時提醒一次。

每一步對應到哪個函式、狀態存在哪裡、要改某件事該看哪裡，見〈[架構說明](doc/架構說明.md)〉。

## 系統推來的事件（第 28 步；2026-12-16 先告一段落，2026-12-18 整理）

調度系統推來一件事（推來的那一行、已知、要查的一句「為什麼」），不經過主 session：程式先照排查手冊的查法表查、照資料地圖查推來之前改了什麼；
手冊查到原因時，原因由程式照手冊寫、AI 只寫處理建議；手冊沒查到時不叫 AI，程式照實說系統的紀錄只到這裡、列手冊寫的做法，交給值班的人
（`agent_core/pushed.py` 的 `investigate`；系統沒記的原因不補）。以前沒查到時讓 AI 列猜測、程式查證，量到要 AI 猜沒看過的原因只說對四、五成
（git 7eca157 的設計筆記已知限制 99），2026-12-18 整理 repo 時連同演練一起收起來（〈[收起來的部分](doc/收起來的部分.md)〉第 2 節，要接回來也看那一節）。接下來做調度系統自己的資訊統整
（〈[調度系統資訊統整規劃書](docs/調度系統資訊統整規劃書.md)〉）。

| 想知道的 | 看哪裡 |
|---|---|
| 程式 | `agent_core/pushed.py`（推來的事件）、`agent_core/playbook.py`（排查手冊）、`agent_core/datamap.py`（資料地圖）；給模型的字在 `prompts/harness/pushed.md` |
| 手冊與地圖 | `skills_system/rmf_dispatch/HANDBOOK.md`、`skills_system/rmf_dispatch/MAP.md` |
| 為什麼這樣、量到的數字 | 設計筆記：已知與要查 2.169、建議 2.170、手冊 2.175、2.182、2.183、2.186，資料地圖 2.198～2.200、2.206，推來之前改了什麼 2.214，收斂 2.223；收起來的列猜測與演練在 git 7eca157 的設計筆記 2.155～2.222 |

## 技能一覽

| 分類 | 技能 |
|---|---|
| 檔案系統 | `list_dir`、`search_text`、`find_file`、`change_dir`、`view_file`、`code_ast_reader`、`code_defs`、`host_runcmd`、`file_ops`、`csv_query`（`search_text`、`view_file`、`code_ast_reader`、`code_defs` 是領域 `repo_analysis` 的工具，領域 session 用） |
| 容器（凍結；領域 `robotics_infra`） | `docker_containers`、`docker_images`、`docker_est`、`docker_open`、`docker_runcmd`、`docker_ctl`、`ROS2_workspace_env` |
| ROS 2（容器內，凍結；領域 `robotics_infra`） | `ROS2_domain_id`、`ROS2_topic_list`、`ROS2_topic_echo`、`ROS2_node_list`、`ROS2_node_info`、`ROS2_param`、`ROS2_topic_pub` |
| 系統的 API（唯讀；調度系統的領域 `rmf_dispatch` 用） | `api_query`（讀登記過的服務已經算好的結果：每個服務一份說明檔 `skills_system/<領域>/<服務>.service.json` 寫查法，系統自己公開的 API 說明列出端點；程式本身不綁任何一套系統。調度系統是 `rmf`：工作包的進度、資源監控的判斷——每台在做什麼、停滯與原因、停在哪，每站的占用與排隊）、`status_check`（問車在哪、工作包走到哪：`agent_core/status.py`）；會改狀態的（派工、取消、手動交握）先拿掉 |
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
├── agent_core/          核心：SkillAgent（由各 mixin 組成）、回覆協議、常數；extract.py＝工具回傳的提煉、orchestrator.py＝主 session 這一側的交辦、domain_session.py＝領域 session、composite.py＝有骨架的技能、edg.py＝低階執行器、answers.py＝依報告回答的核對
├── web_app/             Web 介面（純標準庫）：回合流程、slash 指令、HTTP、static/index.html
├── prompts/             給模型的文字，全部在這裡（可以直接改，不用改程式；README.md＝每個檔案給誰、範本的寫法）
│   ├── AGENT.md         主對話的 system prompt
│   ├── Memory.md        長期記憶（modify_memory 寫入，每輪常駐）
│   ├── harness/         程式組進主對話的字：system prompt 各節、檢索清單、動態區、工具結果的包裝、提醒、下一步建議…
│   ├── summary/         滾動摘要
│   ├── extract/         工具回傳的提煉：worker、整合、user 訊息的標籤
│   ├── domain/          領域 session：system prompt、技能清單、每一步的結果、擋下與交回改的說明、合約的核對
│   ├── edg/             低階執行器的第 1 級修正
│   └── vision/          附圖的影像提取
├── skills_system/       技能：SKILLS.md（索引）、tools/（規格）、scripts/（腳本與共用模組）、DOMAIN.md（領域清單）、repo_analysis/（領域：索引與有骨架的技能）、robotics_infra/、rmf_dispatch/、multimodal/（凍結的工具登記成的領域：索引與〈做法〉）；
│                        一個領域一個資料夾、檔名固定：SKILLS.md、HANDBOOK.md（領域手冊）、MAP.md 與 FLOWS.md（知識拓樸）、<服務>.service.json（從哪裡讀）
├── vision/              視覺模態：擷取、推論、提取、切塊放大（zoom.py）、Web 的框選（web/）、sniper.py（獨立的框選小工具）
├── evals/               評測：chat/、skills/、ops/、extract/、repo/、edg/、domain/、integrity/、phase_check.py、baselines/；
│                        results/（.gitignore）
├── doc/                 文件（現在的程式）；diagrams/（圖的 .puml）、images/（產生的 PNG）
├── docs/                〈框架討論紀錄.md〉：單一迴圈的框架的討論與決定；〈調度系統資訊統整規劃書.md〉；〈視覺模態說明.md〉：看圖的能力（圖在 images/、來源在 diagrams/）；
│                        harness說明/（系統說明簡報與產生它的腳本）；參考資料/（業界做法與論文）
└── logs/                執行時產生：工具回傳存檔、檢索清單、軌跡、摘要、extract_jobs/、
                         domain_jobs/、edg_jobs/、cases/（一句話一份）（.gitignore）
```

## 文件

- 〈[架構說明](doc/架構說明.md)〉：每個模組負責什麼、一回合怎麼跑、狀態存在哪裡、要改某件事該看哪裡；凍結的工具在 §14、低階執行器在 §15、有骨架的技能在 §16、交辦與領域 session 在 §17
- 〈[設計筆記與已知限制](doc/設計筆記與已知限制.md)〉：各機制的理由與實測數據、完整技能清單、已知限制、未來方向
- 〈[技能撰寫規範](doc/技能撰寫規範.md)〉：新增或修改技能腳本的規則與怎麼測
- 〈[待辦清單](doc/待辦清單.md)〉：已記錄、還沒做的——框架的步驟（目前的重點）、凍結的工具的下一步
- 〈[長期願景](doc/長期願景.md)〉：AGV/AMR 車隊調度場景的構想、心跳機制與定時任務要注意的事
- 〈[調度系統資訊統整規劃書](docs/調度系統資訊統整規劃書.md)〉：打算怎麼走到調度系統——第 0 階段收斂（開關拿掉、一條路），接著對齊最新的調度系統、有人問才統整、總覽有狀況時主動統整、旁觀試跑、一步一步加上操作（之後會改）
- 〈[視覺模態說明](docs/視覺模態說明.md)〉：看圖的能力做到哪裡——切塊放大走一遍、真實工廠照片的測試、佔據地圖與拓撲圖的整合、26b 與 e4b 的比較（有圖；程式改了就更新）
- 〈[harness 系統說明簡報](docs/harness說明/README.md)〉：整個 harness 怎麼運作——走一遍真的例子、每一站照的是哪幾行，相關的那一張後面附業界對照
- 〈[參考資料](docs/參考資料/README.md)〉：討論時查過的業界做法與論文——每一份說了什麼、跟我們的哪一塊對照（簡報的業界對照讀同一份）
- 〈[評測](evals/README.md)〉
- 圖的來源在 `doc/diagrams/`，怎麼重新產生見〈[文件導覽](doc/README.md)〉
