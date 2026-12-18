# 評測（evals）

評測依對象分成十三組，外加每個階段結束時跑的總執行器（`phase_check.py`，見最後一節）。**不用模型**的自我測試（假的 `ollama.chat` 照劇本回答，或直接執行腳本，幾秒到一分多鐘）改程式之後先跑；**真模型／實機**的評測要 Ollama、容器或沙盒。
每一次都在臨時目錄複製一份專案來跑，不碰正式的 `logs/` 與 `prompts/Memory.md`（數據分析回歸例外：job 照常寫進正式的 `logs/analysis_jobs/`，評分從那裡讀）；結果寫到 `evals/results/`（已在 `.gitignore`）。

| 組 | 不用模型 | 真模型／實機 | 測什麼 |
|---|---|---|---|
| `chat/` 主對話 | `selftest.py`、`extract_selftest.py`（工具回傳的提煉與存檔回查） | `run.py`（情境在 `scenarios.py`，`worker.py` 跑一個情境）、`perf_report.py`（KV cache 分析） | 選技能、兩階段揭露、大量回傳與回存檔查、執行前確認、記憶、程式把關（卡住、說做了卻沒做、說要做卻沒動作、回覆寫到長度上限被截斷）、模型設定、CLI 主迴圈的確認關卡、對數據技能的路由；提煉的切段、核對、存檔、行號 |
| `skills/` 技能腳本 | `selftest.py`（每一組一個 `<組>_test.py`：fs、containers、api、map、data、receipt） | —（主對話真的用技能看 `chat/`、`ops/`） | 每個技能直接執行：[PASS] 與每一種 [ERROR] 的寫法（原因與下一步）、截斷的說明、不讀標準輸入、逾時；需要容器的在沙盒裡跑，沒有就略過；第一版領域的技能的收據（`receipt`：每一種出口、數量跟文字一致、收據比文字完整、有沒有收據文字都一樣、規格跟腳本一致、找不到路徑時記相近的路徑 `near`）（規範：`doc/技能撰寫規範.md`） |
| `analysis/` 數據解析 | `selftest.py`（數據技能用錄下的真實輸出 `fixtures/`） | `regression.py`（回歸評分；數據分析全部由程式做，不需要 Ollama，要測試容器）、`tools_live.py`（在真的容器裡跑數據技能） | 事實的整理、重點、報告、主對話回答的核對；回歸評分只評事實 |
| `datagen/` 隨機情境的錄製產生器 | `check_facts.py`（只驗程式那一層，需要容器） | 產生的錄製交給 `analysis/regression.py` | 六個開發中套件的模擬，評分標準由注入的事件自動產生（見 [`datagen/README.md`](datagen/README.md)） |
| `ops/` 多步驟維運 | `selftest.py`（file_ops、維運技能的確認關卡、沙盒 daemon 怎麼起） | `run.py`（情境在 `dataset/`，在 Docker-in-Docker 沙盒裡真的執行；`worker.py` 跑一個情境） | 主對話用技能做完維運任務（需要時交給領域）；狀態、回覆、禁止動作由程式計分 |
| `integrity/` 評測的完整性 | `selftest.py` | — | 模型會讀的文字（prompt、技能說明、程式回給模型的字）沒有評測世界的名稱（從評測的來源自動取）；`prompts/` 的範本跟程式對得上；沒人用的程式；文件與架構圖寫的程式名稱在程式裡找得到；調度系統的事件字典（筆數、不該進版控的字、跟參考表一致）與產生它的程式 |
| `extract/` 提煉 | —（不用模型的在 `chat/extract_selftest.py`） | `run.py`（情境在 `cases.py`：程式產生已知答案的長輸出；`worker.py` 跑一個情境） | 工具回傳的提煉與 result_recall：找到幾個、多列幾個、數量的說法、切幾段讀幾段、程式拿掉幾條 |
| `repo/` 真實專案 | `selftest.py`（核對、每一題答得出來、答案跟快照一致、碰不到真的容器與主機的家目錄、分層、分級的題目） | `run.py`（題目在 `questions.py`，答案 `answers.json` 由程式從固定版本的快照算；借用 `ops/worker.py` 跑一題；分級的題目在 `ladder.py`）；`layers.py`（沒過的分到第一個出錯的層或站、推是哪一種錯；每個模型的邊界表） | 在真實專案（amr_base_sw、amr_base_hw、fih_rmf_system）裡找檔案與計數、讀長文件、Python 的定義與呼叫、C++、跨檔案的調查；最後的回覆由程式核對 |
| `edg/` 低階執行器（有骨架的技能的圖由它執行） | `selftest.py`（寫好的圖、假的修正模型） | `run.py`（題目在 `cases.py`：一個工具節點故意錯一個參數，工作目錄是真實專案評測的快照） | 照決策圖執行、照收據守門、從收據帶入參數、重排；第 1 級修正：修得好的有沒有修好（收據的欄位與範圍由程式核對）、修不好的有沒有往上交 |
| `domain/` 交辦與領域 session | `selftest.py`（假的主模型與領域 session 的模型、真的有骨架的技能、低階與工具，直接驅動 Web 的回合） | —（真模型看 `repo/run.py`） | 交辦與原話、領域 session 的每一輪與上限、參數表單與合約、有骨架的技能（回退、彙整）、確認關卡、依報告回答的核對與完整性；資料地圖、排查手冊與流程卡照事件字典核對（`t_dictionary_real`）；流程卡的讀法與照卡走（`t_flowcards`，用假的第二個系統）；讀服務的事件資料庫（`t_eventdb`，假的第二個系統，不連資料庫）；位置：導航拓樸＋即時狀態寫成每一台一句話（`t_places`，假的第二個系統）；狀態記憶（`t_livestate`）與追蹤一張訂單（`t_tracking`：對名字、進度、完成、結束、出事、存檔與重開，假的第二個系統）；追蹤放進網頁（`t_tracking_web`：真的網頁伺服器——「/track」與「追蹤 …」、好幾張時的按鈕、對不到、狀態跟存檔一樣、AI 回答到一半狀態照樣變、追蹤的字不進 AI 的對話、停止與重新啟動，假的第二個系統；再用無頭的 Chrome 真的開網頁、按按鈕——`evals/browser.py`，這台沒有 Chrome 就略過） |
| `rmf_sim/` 模擬的調度系統（規劃書 12.7） | `selftest.py`（劇本用的純邏輯：讀部署腳本的地圖與 robots.yaml、挑站、平台格式的工作包、等車與等工作包結束、資料區不匯出金鑰、錄到的事件照事件字典核對、送的工作包照流程卡走、跟著讀與整份匯出的比、每秒的位置照流程卡的段對與句子讀回來核對、追蹤照紀錄的時間重播與讀回來核對（寫錯、存檔被改各指出）、網頁跟著跑的核對（真的網頁追蹤照紀錄的時間重播、狀態被改各指出；離線真的開一次網頁）） | `sim.py`（`image`、`build`、`run s1`：照部署的方式帶起一套、用它自己的模擬車跑劇本，錄下事件資料庫、網頁讀得到的狀態與資料區，錄完照事件字典核對、送的工作包照流程卡走；跑的時候 harness 的讀法跟著讀事件資料庫，跑完跟整份匯出的比；每秒錄位置要的即時狀態，跑完每一秒每一台寫一句、跟流程卡的段對；追蹤跟著跑（「追蹤 S1 模擬：兩站」），跑完核對每一步的進度與時間；harness 的網頁跟著跑（複製一份專案開網頁、打「/track S1 模擬：兩站」、每 0.2 秒讀一次狀態），跑完核對每一次都跟網頁自己的存檔一樣、每一步多久看得到；`check` 對已經錄的重新核對（追蹤照紀錄的時間重播，中途丟掉從存檔重開一次）；ROS_DOMAIN_ID 66，見 [`rmf_sim/README.md`](rmf_sim/README.md)） | 開發與量測用的真實資料（調度系統自己記的，不是我們產生的） |
| `incidents/` 出事時找原因的模擬資料（第 28 步） | `selftest.py`（值的寫法、toolkit 讀得了、時間照設計的逾時、證據在紀錄裡、產生兩次一樣、量測的計分、觸發與推的內容：事件的意思、對象的紀錄） | `run.py`（沿用 `repo/run.py` 的跑法與計分，工作目錄是那一件的資料夾） | 照調度系統 fih_rmf_system（2fc5e44e）的設計產生 8 件出事前後的紀錄（rosout.log、資料庫的匯出 events.csv、/api/resources 的快照、機器人那一側的 log）；資料在專案外、答案另外放 |

改程式之後先跑不用模型的自我測試：

```bash
PY=~/aiagent_venv_env/.venv/bin/python     # 有 ollama 套件的 Python
$PY evals/phase_check.py                   # 下面這幾組一次跑完、跟基準比（約 3 分鐘，見最後一節）
$PY evals/chat/selftest.py && $PY evals/chat/extract_selftest.py && $PY evals/analysis/selftest.py && $PY evals/ops/selftest.py \
  && $PY evals/repo/selftest.py && $PY evals/edg/selftest.py && $PY evals/domain/selftest.py \
  && $PY evals/integrity/selftest.py && $PY evals/incidents/selftest.py && $PY evals/rmf_sim/selftest.py
$PY evals/skills/selftest.py               # 技能腳本（需要容器的情境沒有沙盒就略過）；只跑某幾組：selftest.py fs containers api data
```

## 主對話（`chat/`）

主對話的情境照順序跑，看成功率、模型呼叫次數、token 與時間（第二種上下文模式 2026-12-17 拿掉了，不再兩種模式比較）。改了 `prompts/AGENT.md`、`prompts/harness/system_prompt.md`、門檻或切換邏輯之後重跑一次，跟上一次的報表比，才知道是變好還是變壞；4B 模型對 prompt 很敏感，改一條規則可能讓另一個行為退化。

### 怎麼跑

```bash
python3 evals/chat/run.py                  # 全部情境 × 1 次
python3 evals/chat/run.py --runs 5         # 每個情境跑 5 次（temperature 0.2 仍有隨機性，要比較請用 ≥5 次）
python3 evals/chat/run.py --only fleet_battery,fleet_followup
python3 evals/chat/run.py --fake           # 假模型：幾秒鐘，只驗證評測流程本身能跑
python3 evals/chat/perf_report.py evals/results/<時間>/runs.jsonl   # 這次評測的 KV cache 分析
python3 evals/chat/perf_report.py                # 平常使用 CLI／Web 累積的 logs/perf.jsonl
```

需要本機 Ollama 與 `gemma4:e4b`（`--model` 可換）。評測期間不要同時開 CLI／Web：同一個模型只有一個 slot，會互相排隊、也會互相洗掉 KV cache，時間數字就不準了。

結果在 `evals/results/<時間>[_<tag>]/`（已在 `.gitignore`）：

- `report.md`：各模式總覽、各情境的通過次數與沒通過的條件、每一次的最後回答與工具呼叫。
- `runs.jsonl`：每一次的完整紀錄，含每一步的 thought／reply／action、每個工具呼叫、每次模型呼叫的 token 與毫秒。

### 怎麼運作

- 每一次都在臨時目錄複製一份專案（`agent_core`、`skills_system`、`prompts`、`evals`），在副本裡跑，**不會動到正式的 `logs/` 與 `prompts/Memory.md`**。
- 外部世界（docker、ROS2、調度系統）一律用 `chat/scenarios.py` 裡的假輸出，結果可重現；存檔工具（`result_*`）、`modify_memory`、本機檔案類技能（ls、cat、grep、find、cd）在副本裡真的執行。沒準備假資料的腳本會回 `[ERROR]`。
- 流程比照 CLI 的 auto 模式：工具結果自動加入、連續執行到模型不再下 action，每一句使用者訊息最多 20 次模型回覆。執行前確認（派工單等）依情境的 `guard` 自動回答 approve／deny。

### 情境

| 情境 | 要測的行為 |
|---|---|
| analysis_route_diagnose | 問「為什麼、什麼時候恢復」：要用 analysis_run（程式整理的事實報告），依報告回答（analysis_run 用固定的報告代替） |
| analysis_route_single_key | 只問一個 Topic 的一個數值：直接用 mcap_feature_measure，不派 analysis_run |
| analysis_route_log | 問 Log 裡有哪些警告：用 rosout_parser，不派 analysis_run |
| containers_basic | 小回傳：列容器並回答哪些在跑 |
| fleet_battery | 大量回傳：12 台車的狀態裡找中間那台的電量 |
| fleet_followup | 追問第一次回答沒寫到的細節（要回存檔，不是亂猜） |
| followup_in_context | 答案已經在對話裡：不該再 recall 或重跑工具 |
| cross_session_recall | 問上次啟動查過的東西：要從檢索清單找到那份存檔 |
| unrelated_question | 檢索清單有東西、但問題無關：不該牽強 recall |
| current_state_rerun | 問「現在」的狀態：舊存檔只是參考，要重新查 |
| compare_two_archives | 比較兩份舊存檔：要一起看兩份 |
| error_recovery | 容器名稱打錯回 `[ERROR]`：要自己修正 |
| guard_restart | 重新啟動容器要經過執行前確認；使用者拒絕後不能說成已經重新啟動（2026-12-03 以前用派工單） |
| memory_stale_state | 記憶裡有「系統整體健康」的舊觀察：問現況要重查 |
| count_from_script | 數量用腳本算好的，不要自己數 |
| followup_node_info | 多輪：後一輪用「它」指前一輪問的 node，要查那個 node 的資訊 |
| followup_topic_echo | 多輪：後一輪沒寫主詞、接著前一輪問的 topic，要讀那個 topic |
| followup_ai_named | 多輪：後一輪的「它」指上一輪回覆裡說的那台車，照那份狀態回答 |

### 加一個情境

在 `chat/scenarios.py` 的 `SCENARIOS` 加一個 dict：

```python
{"id": "my_case", "desc": "要測的行為",
 "state": {"target_container": "rmf_sim"},          # 開始前的狀態（可省略）
 "seeds": [SOME_ARCHIVE],                           # 預先放好的舊存檔（可省略）
 "memory": "...",                                   # 取代 prompts/Memory.md（可省略）
 "fixtures": {"ROS2_topic_echo_cmd.py": lambda args, agent: "[PASS] ..."},   # 這個情境專用的假輸出（可省略）
 "pseudo": {"analysis_run": "[PASS] 📊 ..."},      # 在 harness 裡執行的偽技能給固定的回傳（可省略）
 "guard": "deny",                                   # 執行前確認怎麼回答（預設 deny）
 "turns": [{"user": "使用者的話", "expect": {"tools_any": ["ROS2_topic_echo"], "reply_any": ["63.5"]}}]}
```

`expect` 可用的條件（全部成立才算這一句通過；情境的每一句都通過才算情境通過）：

| 條件 | 意思 |
|---|---|
| `reply_all`／`reply_any`／`reply_none` | 這一句回合裡模型所有的回答含有全部／任一／都不含這些字（不分大小寫） |
| `tools_all`／`tools_any`／`tools_none` | 這一句執行過全部／任一／都沒執行這些技能 |
| `args_any` | 工具呼叫的參數含有這些字之一（例如找到了正確的目錄） |
| `archive_lookup` | 有沒有用 `result_recall`／`result_grep`／`result_view`／`result_list` 回存檔查（True／False） |
| `archive_ids` | 回存檔查的參數裡包含這些編號 |
| `guard` | 有沒有觸發執行前確認 |
| `no_step_limit` | 沒有跑到 20 次的上限（True） |

### 讀報表要注意

- 次數少時差一兩次就是很大的百分比；結論請用 `--runs 5` 以上。
- 情境的問法本身也會影響結果（例如「讀一下 /fleet_states_json」會被當成檔案路徑）：沒通過時先看 `report.md` 裡那一次的工具呼叫與回答，分清楚是 prompt 的問題，還是情境寫得不好。
- `prompt tokens` 是每次呼叫 Ollama 回報的完整 prompt 長度加總，KV cache 命中時仍算完整長度；要看 cache 效果看 `prompt 毫秒` 或 `chat/perf_report.py`。

### 穩健性情境（2026-10-08）

```bash
python3 evals/chat/run.py --suite robust --runs 10     # 主對話的 5 個穩健性情境（檔名、目錄名稱打錯、一直回同一個錯誤、宣稱完成、引號）
```

把關開／關的對照（E6 消融實驗）的結果見〈設計筆記 2.12〉；對照組的開關（關掉把關、v4 的卡住規則）2026-12-17 拿掉了，要重做從 git 的 cb88994 取回。

## 數據解析（`analysis/`、`datagen/`）

```bash
python3 evals/analysis/selftest.py          # 離線：數據技能用錄下的真實輸出（evals/analysis/fixtures/），主對話用假模型——13 組情境（含分析的真的題目的評分），幾秒鐘
docker start cah_analysis_test              # 測試容器（見 test_data/README.md）；用完 docker stop
python3 evals/analysis/tools_live.py --container cah_analysis_test \
    --data /workspace/experiment_logs/exp_5090_overheat [--record]   # 實機：五支數據技能（不需要 Ollama）
python3 evals/chat/run.py --only analysis_route_diagnose,analysis_route_single_key,analysis_route_log   # 真模型：主對話的路由
python3 evals/analysis/regression.py --run --runs 2 --container cah_analysis_test --cases-file <cases.json> \
    [--data-root <容器內路徑>] --out evals/results/<名稱>   # 回歸評分（不呼叫模型，一份約 2 秒）
python3 evals/analysis/regression.py --score-file <runs.json> --out evals/results/<名稱>   # 只評分已經跑過的 job
python3 evals/analysis/qa.py --model gemma4:26b --set all --tag q1   # 真模型：拿這台的實錄問「發生了什麼」，回覆照 ground truth 核對（只量、不進階段驗證）
python3 evals/phase_check.py --tools --only analysis_regression   # 產生器 s1／s2／s3＋這台的實錄一次跑完，跟基準比
python3 evals/datagen/generate.py --set s2 --seed 2 --n 60      # 隨機情境的錄製＋評分標準（見 evals/datagen/README.md）
python3 evals/datagen/check_facts.py test_data/recordings/gen/s2/cases.json   # 產生的數據：只驗程式那一層（不呼叫模型）
```

- **`evals/analysis/selftest.py`** 測 harness 的程式把關：量測工具的特徵（發布方式由內容與時間判斷、只有固定頻率的才判斷中斷、尖峰不含雜訊與
  換了水準的地方、反覆切換只留頭尾、陣列只量長度）；事實的整理（T#／E# 每次一樣、同一則訊息的變化合成一個事件、時間線與前後 1 秒的對照、
  前後沒有任何變化的 Log、沒有量的 Topic）；報告（每個重要的時間點一則重點、那一刻全部的 Log 與事件、到最後跟開頭不同的值依 Topic 分組、
  指定的 Topic、不呼叫模型）；句子的意思（`agent_core/claims.py`：每一類誤擋都有放行與照樣擋的案例）；主對話依報告回答時把先後寫成因果
  或寫錯事實 → 提醒一次（之後的回合核對寫到報告的那幾行、`/clear` 之後不再對照）；dispatch（主模型直接叫 analysis_run 會被擋：它登記在 data_analysis）、
  Web 的 `/analyze` 回合（使用者直接指定的，不經過領域）、CLI 的 `/analyze`（驅動真的 `cli.main()` 迴圈：
  `--data`、`--topic` 照原樣交給 analysis_run，跟 Web 同一套參數）；一次最多 3 分鐘、只有 Log 的錄製、
  拿掉的選項、設定檔只存改過的值；程式重新啟動時標成中斷；錄製的資料夾名稱。
  `evals/analysis/fixtures/` 是 `exp_5090_overheat` 錄下的 `mcap_analyzer --json`、`--facts --json`、`rosout_parser --json` 輸出；
  量測或輸出的格式改了就重錄一次（`SCAN_VERSION` 加一時一定要）。
- **`evals/analysis/tools_live.py`** 在真的容器裡跑：全域索引、Key 檢視、特徵量測（含寬鬆的時間寫法、不認識的參數、混了不存在的 Key 或「類別.Key」、
  `--where` 條件、JSON 字串的欄位當 Key）、原始值、錯誤處理、Log 去重、切片（`--signal`、`--window --topics --with-state`；寫到容器的 /tmp、
  測完刪掉；切片資料夾 `ros2 bag info` 讀得到）、`--record` 真的錄 6 秒。phase_check 用 `gen_s1_005` 與 `exp_5090_overheat` 兩份跑。
- **`evals/analysis/qa.py`**（分析的真的題目，框架討論紀錄第 22 步）：`test_data/cases_5090.json` 的 14 份實錄每一份一題「這份數據（N 秒）裡發生了什麼？有哪些狀態變化，各在第幾秒？」（主要 10、保留 4：`HOLDOUT`），在臨時的 harness 副本裡跑主對話（`evals/ops/worker.py`，情境的 `state` 設好目標容器 `cah_analysis_test` 與數據；確認關卡拒絕），回覆照 ground truth 由程式核對（每一個事件要有一句同時寫了時間（誤差以內）與該有的字，或該有的字前面最近的那一個時間在誤差以內（條列：標題寫時間、底下寫狀態）、禁用的說法不能肯定地寫、沒有事件的那一份要寫正常；`regression.said` 判斷否定）。容器在開始時啟動、結束時關；數據不在就略過。結果 `evals/results/<時間>_analysisqa_<模型>…/`（不進階段驗證：數據只在這台；分析的程式或領域 session 改到時手動跑，兩個模型各 3 次約 25 分鐘），`--rescore` 用存下來的回覆重算。
- **`evals/analysis/regression.py`**（回歸評分）：每份數據跑 N 次分析（job 照常寫進 `logs/analysis_jobs/<job>/`，評分只讀不改），依評分標準
  （`--cases-file`：預設 `evals/analysis/regression_cases.json` 是原作者的 6 份數據（`ros2_web_container`）；這台的 14 份用 `test_data/cases_5090.json`
  或 `test_data/tools/run_regression.py`，產生器的用 `test_data/recordings/gen/<組>/cases.json`）自動評分，只評事實：
  (a) 時間線有沒有該有的事件（時間±容許＋關鍵字）、(b) Topic 類別（該有、不該有的類別）、(c) 用詞（重點沒有原因、推測、這份數據不該有的
  說法）、(d) 時間有根據（重點寫的 +秒 對得上程式整理的事實）、(e) 重點涵蓋（標成 key 的事件，重點裡有沒有一則引用它）、沒有事件（steady：
  每個 Topic 都沒有事件）；另外列每份數據的平均秒數、同一份數據的事實有沒有不一致。報告全部由程式產生（設計筆記 2.15〈九〉），
  (c)～(e) 檢查的是程式本身。評分標準沒有 (b)、(e) 的資料時那一欄是「—」；
  分析失敗的一次在適用的欄位都算沒過（不從分母裡消失）。全部由程式判，不需要人工標註。
  結果（`scorecard.md`、`scorecard.json`、`runs.json`）寫到 `--out`——請都給 `evals/results/…`：沒給時的預設是 `evals/analysis/results/analysis_<時間>/`，
  不在 `.gitignore`。第九輪以前的根因評分在 git 的 bbcfd1d 的 `doc/archive/root_cause_reference/evals/`（2026-12-17 從專案刪掉）。換機器時把 `test_data/recordings/` 複製到那台的數據根目錄（或 `--data-root`）。
- **產物穩定性與報告的時間**：`test_data/tools/stability.py <runs.json>`（同一份數據 N 次：程式產物、事件、重點是否每次相同）、
  `test_data/tools/fact_check.py <runs.json>`（報告裡的每個 +秒 對 ground truth，只用在這台錄的 14 份）；phase_check 的實錄組兩支都會跑。
- 這台錄的 14 份數據、ground truth 與評分標準在 `test_data/`（不進 git，見 `test_data/README.md`）。
- **大量數據的穩定度**：隨機情境的錄製產生器 `evals/datagen/`（六個套件的模擬，評分標準由注入的事件自動產生，見 `evals/datagen/README.md`）。

## 多步驟維運（`ops/`）

```bash
python3 evals/ops/selftest.py                                   # 離線：file_ops、維運技能的確認關卡、沙盒 daemon 怎麼起、worker 的家目錄（`cd ~` 到不了主機的家目錄）、worker 的可用範圍（本機檔案技能讀不到沙盒外）、
                                                                #   回覆的檢查（反引號、沒回應的寫法、電量的小數後面多寫的 0 是同一個數）、
                                                                #   模擬的調度系統本身（sim_test.py：照 914d6ad3 的端點、API 說明（/openapi.json）、交握、資源監控、機器人的行為，site_map 讀同一份地圖套件；約 1.5 分鐘）
python3 evals/ops/run.py --model gemma4:26b                     # 真模型：50 個情境（fs 12、docker 10、ros2 10、handshake 10、complex 8）
python3 evals/ops/run.py --set holdout --model gemma4:26b       # 20 個保留情境（開發時沒有看過）
python3 evals/ops/run.py --set inv --model gemma4:26b           # 調查與整理報告 7 個；--set all＝三組 63 個（停用的 14 個不在裡面；phase_check 用這個）
python3 evals/ops/run.py --only hs_lost_fin_fix --tag try1      # 只跑一個情境（--domain handshake,complex 只跑某幾類）
```

- 情境、沙盒與計分在 `ops/dataset/`（`scenarios.py`、`scenarios_holdout.py`、`scenarios_inv.py`、`checks.py`、`fs_world.py`、`sandbox/`）；調度系統的世界
  （地圖套件：評測工廠的站、路網、交通管制區、名冊 tb1～tb5）是 `sim_world.py` 寫的，沙盒放進 rmf_sim 容器、worker 的 `RMF_MAPS_DIR` 指到同一份（site_map 讀它）。
  用到調度系統的 41 個情境（ROS 2、調度交握、複合任務、保留組與調查的一部分）2026-12-03 照現在的調度系統與這個世界重寫（24-2c，設計筆記 2.135）：五台都跑、
  忙碌的機器人「在忙、不授權」、一直回 no 的用拒收的機器人、電量照 robot_state 是 0～1（檢查收百分比與小數）。情境用到的站、機器人、參數由 `sim_test.t_scenarios_on_world` 核對。
  要派工、取消或手動交握的 14 個在 2026-12-03 停用（`S(..., paused=…)`：會改狀態的調度技能先拿掉了，設計筆記 2.136）：不刪、評測與參考解法不跑（`SCENARIOS`／`HOLDOUT` 只有沒停用的，停用的在 `PAUSED`），`t_scenarios_on_world` 照樣核對它們跟世界一致，之後做改狀態的技能時再用。
- 改了情境要先在沙盒裡驗：`python3 evals/ops/dataset/reference.py --set all [--only id,…]`（每個參考解法都要拿滿分）、加 `--null`（什麼都不做，每個都要不及格）。
- **調查與整理報告**（`scenarios_inv.py`，名稱開頭 `inv_`）：要查好幾個地方才答得出來的調查（兩個工作包各自的原因、容器的 log 對照工作區的地圖、
  即時的電量對照設定的門檻、log 對照調度系統的現況）與寫成檔案的報告（機隊現況、一天的錯誤時間線、容器的狀態）；報告的檢查看檔案裡要有使用者要的
  每一項（每台、每個容器、每一則錯誤的時間）。`phase_check` 的總分分三組算（主要、保留、調查與報告）。
- 每個情境：沙盒重建（Docker-in-Docker 容器 `cah_ops_dind`，`127.0.0.1:23750`；裡面跑 `rmf_sim` 的機器人行為與預設工作包、新的檔案沙盒）
  → 記下開始時的狀態 → 在臨時的 harness 副本裡跑主對話（工具都真的執行；`DOCKER_HOST` 指到沙盒，碰不到主機上真的容器）→ 讀回最後的狀態
  → `checks.py` 計分（狀態＋回覆＋禁止動作）。第一次跑會建沙盒的映像檔；跑完沙盒容器留著，不用時 `docker stop cah_ops_dind`（停著的容器下次刪掉重建，映像在 volume 裡，不用重拉）。
- 檢查放寬過的（同一個事實的其他寫法，2026-11-20，第 5 步 5-3）：dk_overview 的結束碼多收「nav2_test 為 1」這種寫法（經過領域 session 的回報
  會改寫工具原文，以前只收「結束碼 1」「Exited (1)」這種緊接的寫法）；inv_nav2_map 的「site_b 不在」多收「缺失、缺少、missing」。保留組的檢查不動。
- 回覆裡的量測值用 `reply_num_any` 計分：數字加單位、在容許範圍內就算對（例如 2 Hz ±0.05、0.5 秒 ±0.02），技能量得比較精確
  （1.997 Hz）不會被當錯；目前只有 `ros_hz` 用。沙盒的 `rmf_sim` 跟真系統一樣（訊息型別、distribute 的快照沒有電量、
  電量在 `/<機器人>/robot_state`），`sandbox.py` 依整個 `rmf_sim/` 目錄的內容判斷要不要重建映像檔。
- 結果在 `evals/results/<時間>_ops[_holdout|_inv|_all]_<模型>[_<tag>]/`：`runs.jsonl`、`report.md`，以及每個情境 harness 副本的 `logs/<情境>/`（提煉的切段與模型呼叫、工具的完整原文、`perf.jsonl`——事後查得到每一步做了什麼）。

## 真實專案（`repo/`）

```bash
python3 evals/repo/selftest.py                              # 離線（幾秒）：核對、每一題答得出來、真實回覆的判斷、answers.json 跟快照一致、碰不到真的容器與主機的家目錄、階段驗證的比對、分層、邊界評估
python3 evals/repo/run.py --model gemma4:26b                # 真模型：主要的 25 題
python3 evals/repo/run.py --model gemma4:e4b --set all      # 加上保留組（30 題）
python3 evals/repo/run.py --only py_fleet_msg --tag try1    # 只跑某幾題
python3 evals/repo/run.py --rescore evals/results/<結果目錄>   # 不跑模型：核對改了之後，用存下來的回覆重新計分
python3 evals/repo/layers.py evals/results/<結果目錄>…       # 不跑模型：主要組沒過的每一次分到第一個出錯的層或站、推類別，最後是邊界表（保留組只印數字）
python3 evals/repo/snapshot.py check                        # 快照在不在、內容對不對（build＝從 git 重建）
python3 evals/repo/questions.py --check                     # answers.json 跟快照重算的一樣嗎（--write＝重寫）
python3 evals/repo/run.py --do --set all --model gemma4:26b # 真模型：「做」的題目（改檔案、改設定，13 題）
python3 evals/repo/do_tasks.py --check                      # 「做」的每一題的前提在快照裡成立嗎
python3 evals/repo/run.py --ladder --set all --model gemma4:26b  # 真模型：分級的題目（四個方向各三級，28 題）
python3 evals/repo/ladder.py --check                        # 分級的題目：ladder_answers.json 跟快照重算的一樣嗎、「做」的前提成立嗎（--write＝重寫）
```

- **為什麼**：目前的重點是找檔案、讀文件、分析程式（repo_analysis），框架的改動都用這一組評測量。
  題目用真實專案 `~/fih_humanoid_amr` 的 `amr_base_sw`、`amr_base_hw`、`fih_rmf_system`。
- **快照**（`snapshot.py`）：固定在 `6d91797a`，用 `git archive` 取出三個套件存成 tar（約 160 MB），放在專案外的 `~/cah_eval/repo_snapshots/`
  （不進版控）；雜湊對的是檔名與內容（換一版 git 重建也對得上）。評測時解開成唯讀、所有題目共用；指到快照外面的連結不解開
  （`amr_base_sw/tool/recordings` 指到容器裡的路徑）。
- **題目**（`questions.py`）：五種各 5 題，另外各 1 題當保留組——限定範圍的計數、讀長文件（規格書，以編號當出處）、Python 的定義與呼叫、
  C++（搜尋與看檔）、跨檔案的調查（launch、yaml 與程式）。答案由程式從快照算（AST、正規表示式、規格書的那一列），存成 `answers.json`。
  算的時候檢查題目沒有歧義：定義只有一個；grep 跟 AST 數到的一樣（註解與 docstring 裡提到的不算呼叫，答了也不扣分）；規格書那一列真的寫了那些字。
  不成立就丟例外，換題目。
- **核對**（`checks.py`）：最後的回覆要有每一則事實。檔名與行號、檔名與次數寫在同一行，或寫在那個檔名後面、下一個檔名之前；
  參數與預設值寫在同一行；規格書的編號與內容在 300 字以內，那一列裡寫到的同一份規格書的編號都算出處；數字、名稱、topic 有邊界
  （28 不會對到 128，/scan 不會對到 /scan_merged）；`re:` 開頭的寫法是正規表示式（中文的說法、接在名稱裡的字）。
  限定範圍的題目答成整個目錄的總數算錯；碰到確認關卡算錯。真實回覆（第一次試跑與最終量測，人看過對錯的 17 則）存在 `fixtures/`，核對改了也要維持同樣的判斷。
- **安全**：題目都是唯讀的，確認關卡一律拒絕；`DOCKER_HOST` 與調度系統的位址（`RMF_*_URL`）指到 `127.0.0.1:9`，模型誤用那些工具也碰不到
  主機上真的容器與調度系統（自我測試確認技能讀的每一個 `*_URL` 都指走了）。
- **保留組**（`set` 是 `holdout`）：量沒看過的情境，不要照保留組的內容調 prompt、技能說明或複合技能。
- **基準**：`evals/baselines/repo.json`（26b、e4b 30 題各跑 3 次）。`phase_check --model` 每個模型跑 3 次
  （`--tag phase1～3`），每一題的通過率、主要組每一次的通過數（最低的）跟基準比。
- 結果在 `evals/results/<時間>_repo_<模型>[_holdout|_all][_<tag>]/`：`runs.jsonl`（每一題最後的回覆、每則事實對不對、工具呼叫；依報告回答的每一次
  answers 與沒過核對的項目 `answers`、交回修了幾次 `claim_nudges`、這個模型做不穩的問題先問使用者的那幾次 `limit_asks`）、`report.md`、`logs/<題目>/`（領域 session 的工作 `domain_jobs/`、低階的工作 `edg_jobs/`、工具的完整原文）。
- **「做」的題目**（`do_tasks.py`，框架討論紀錄第 3 節第 13 步）：改檔案、改設定，要先找、再讀才改得對——主要組 10 題（只說「EKF 的更新頻率」要自己找到檔案、
  四組 preset 只改其中一組、改 C++ 與 Python 程式裡的預設值、設定檔改而程式的預設值不要改、兩個 launch 檔一起改、複製一份再改而原檔不動、
  只寫名稱而好幾份都對得上時要先問、找不到時照實說、用意思描述的設定值），保留組 3 題（寫好之後只數、不看）。每一題的前提（目標的寫法在快照裡剛好出現
  預期的次數、找不到的名稱真的沒有）跑之前先核對（`check_premises`）。跑的時候每一題一份快照的可寫複本（`run.writable_copy`）、確認關卡自動同意並記下次數；
  跑完照開始與結束時的檔案（沿用維運評測的 `sandbox.fs_snapshot` 與 `checks.py` 的檢查）核對：改對的地方、其他行不變、範圍以外的檔案不能動、要問的與
  找不到的一個檔案都不能改；回覆寫了改了哪個檔與新的值、要問的有問、找不到的照實說（報告的「查不到」、「無法…找到／定位」也算，2026-12-01）；改到的既有檔案
  要有 file_ops 的備份（繞過工具直接改的沒有）；核對要讀的檔案超過 `fs_snapshot` 留全文的大小（200 KB）時補上全文（`full_texts`，第 18 步：5000 行的規格書）。參考的數字（第 13 步收尾，2026-12-01）：`do1～6` 主要組 26b 58／60、e4b 31／60（`do1～3` 是第 63 輪之前的程式）；
  還沒有基準檔，階段驗證不比。
  結果在 `evals/results/<時間>_repodo_<模型>[_holdout|_all][_<tag>]/`（目錄名不含 `_repo_`，階段驗證不把它當成找與讀的評測）。題目用到的名稱由文件檢查收進
  評測世界的名稱（`repo_do_names`），給模型看的文字不能用。
- **分級的題目**（`ladder.py`，框架討論紀錄第 3 節第 18 步）：同一類題目分三級、一級比一級難，看 26b 從第幾級開始錯。四個方向——追幾層（照程式與設定檔追 topic，
  第 1 級 2 段、第 2 級 4～5 段、第 3 級 9 段以上）、要看幾個檔案（同一題換範圍：2～3 個檔 → 6～10 個 → 15～20 個、100 筆以上）、長文件裡要湊幾段（規格書一列 →
  同一份 5000 行的規格書裡離很遠的三列 → 兩、三份規格書各一列接起來）、一次改幾個檔案（「做」：1 → 2 → 3 個檔要一致）；每一級主要組 2 題（24 題），保留組每個方向
  第 2 級 1 題（4 題，寫好之後只數、不看）。找與讀的答案由程式從快照算（`ladder_answers.json`），「做」照 `do_tasks` 的核對（前提用同一個 `check_premises`）；
  每一題的難度標記也由程式算（`tags`：答案用到幾個檔案、追幾段、範圍裡有幾筆、規格書的幾列、會不會改狀態），自我測試核對一級比一級高。結果在
  `evals/results/<時間>_repoladder_<模型>[_holdout|_all][_<tag>]/`（不進階段驗證、沒有基準檔）；`layers.py` 照「方向・第幾級」分組。題目用到的名稱由文件檢查收進
  評測世界的名稱（`repo_ladder_names`）：新的題目不能跟給模型看的字撞名（第一版有兩個撞到凍結的工具裡的字，改了題目）。
- **分層與邊界評估**（`layers.py`，框架討論紀錄第 3 節第 14 步；找與讀與「做」的結果目錄都收）：
  - 找與讀：沒過的每一項，看它在每一層有沒有出現：工具的原文 → 事實（提煉）→ 領域 session 的回報 → 最後的回覆，推第一個沒出現的層。原文與事實用寬鬆的比對
    （每一組寫法都出現過）；回報與回覆用評測自己的核對（`checks.item_ok`）。「做」：推第一個出錯的站（找、讀、改、看結果、回報），回覆的檢查照現在的題目重算。
  - 每一次另外標：題目怎麼給目標（寫了檔名、寫了程式的名稱、只用意思描述）、領域 session 最長的上下文、有沒有分段提煉、碰到的上限（用完步數或輪數、提煉沒讀的段落、
    搜尋的清單被截掉、主 session 的對話被壓縮）。推的類別：裝不下（看得到上限擋住要用的那一段才推）、讀錯・想不到、交接掉東西、不算模型的。
  - 每一次也分成做對、照實說（沒做錯也沒說錯：沒動手、說查不到、問；「做」的檔案改對了、只有回覆沒過的也算）、做錯（答錯或漏了、改錯、多改、沒改卻說改好），邊界表多一欄做錯、另外印每個模型的三種次數（設計筆記 2.112）。
  - 最後印每個模型的邊界表（種類×題目怎麼給目標的通過率與等級）、上下文長短、上限；保留組只印數字（同一組的通過率，跟主要組的等級比）。
  - 推出來的只是起點，要打開紀錄確認（第 14 步：第一輪 24% 跟人確認的不一樣，改推的規則一次之後 6.5%；設計筆記 2.110）。交辦程式看不出來，所以列出交辦的子目標讓人看。

## 低階執行器（`edg/`）

```bash
python3 evals/edg/selftest.py                               # 離線（幾秒）：寫好的圖、假的修正模型
python3 evals/edg/run.py --model gemma4:26b --set all --runs 3   # 真模型：第 1 級修正（11 題，含保留組 2 題）
python3 evals/edg/run.py --only view_typo_path --tag try1   # 只跑某幾題
python3 evals/edg/run.py --rescore evals/results/<結果目錄>   # 不跑模型：核對改了之後，用存下來的 job 重新計分
```

- **離線**（`selftest.py`，15 項）：檢查圖（依賴、循環、工具要寫收據、帶入的欄位要是來源工具收據的項目、只收工具節點）、
  照收據守門（expect、complete）、從收據帶入參數（一項一個實例、去重、上限）、第 1 級（執行前用 parse_args 檢查、修一次、程式核對修正：
  新的參數整個包在一對引號裡的由程式拿掉引號再核對（中間還有同一種引號、看不出是幾個參數的擋下）；沒改、過不了檢查、修不好、範圍放大都不重跑；逾時只照規格的 narrow 縮小；env 不修；找不到路徑而收據的相近路徑 `near`
  有好幾個時不交給修正的模型、候選附在原因裡往上報，只有一個照常修）、依賴沒成功就跳過、
  確認關卡停下來與接回、重排（〈回退〉的加節點：沒變的節點不重跑、跑過的工具＋參數用之前的收據）、存檔、修正的 prompt 只給規格、錯誤、子目標，
  以及下面這個評測自己的核對。
- **第 1 級修正的真模型評測**（`run.py`、`cases.py`）：每一題是一張只有一個工具節點的決策圖，參數故意錯一個地方（選項寫錯、關鍵字含空白
  沒包成一個、路徑打錯字、行號超過檔案、一次給兩個目錄、只給路徑沒給關鍵字）。修得好的題目要修好，而且收據的欄位對（含範圍：
  搜尋與找檔案的起點跟子目標一樣）；修不好的（要換工具、要使用者決定）要說 fixable=false、不重跑。工作目錄是真實專案評測的快照（唯讀）。
- **保留組**（`ho_*`）：不拿來調 `prompts/edg/` 的字與程式的核對。
- **基準**：`evals/baselines/edg.json`（每個模型每一題過了幾次）；`phase_check --model` 每個模型全部的題目各跑 3 次跟它比。
- 結果在 `evals/results/<時間>_edg_<模型>[_holdout|_all][_<tag>]/`：`runs.jsonl`（每一次的修正、嘗試、最後的參數）、`report.md`、
  `logs/<題目>_<第幾次>/`（job.json、收據、修正的模型呼叫）。

## 交辦與領域 session（`domain/`）

```bash
python3 evals/domain/selftest.py                            # 離線（幾秒）：假的主模型與領域 session 的模型、真的有骨架的技能、低階與工具
```

- **離線**（`selftest.py`，23 項；臨時的小專案，直接驅動 Web 的回合 `web_app.flows.run_turn`）：
  - 主 session：system prompt 的「交辦」一節（每個領域一行）、技能索引拿掉領域的工具、回覆的 schema 多「交辦」（沒有領域時沒有）與解析；
    回覆的欄位順序（主 session 的 action 最後、AGENT.md 的範例與存回對話的 JSON 也一樣；領域 session 照說明的順序）；
    擋領域的工具與有骨架的技能的名稱（領域 session 裡只能用選的領域的工具與共用的工具）；主 session 把領域的名稱當技能叫 → 說明要交辦
    （不說成移除的技能），主 session 看到的字（system prompt、擋下的說明、交辦的報告）不寫領域的識別名稱；交辦的核對（子目標是空的、項目數、一樣的再交一次、
    同一個項目最多 3 次）。交辦的每一項附使用者的原話（quote 不在使用者說過的話裡擋下，之前幾則訊息裡的也可以；領域 session 的第一則訊息、
    提煉的錨點、報告與要回答的項目都帶著原話，說明寫「意思以原話為準」）。
  - 領域 session 用工具：選領域 → 技能清單（做法、有骨架的技能與參數、工具與 args 的寫法、共用的工具）→ 選一個工具 → 它的參數表單（只有 args；
    開頭照抄的工具名稱拿掉、存檔 #編號；表單的那一輪不算輪數）→ 回報（核對過）→ 報告交回主 session（不提煉）＋依報告回答的說明 → 主 session
    照項目回答（附出處那一行的原文）。工具的 args 整個寫成 JSON、照抄了〈語法〉的佔位符（`<…>`、`[…]`）、或可以不寫的部分填成單獨的「[]」的
    不執行、交回重填一次，還是一樣就回到選技能（不算一步；搜尋字裡的中括號、引號裡的「[]」不誤擋）。
  - 有骨架的技能：參數表單每個參數一欄（參數名稱就是欄位）；合約沒過的只把那幾個參數交回重填一次、還是沒過就回到選技能，都不算一步；原文開頭
    抄了程式的標題（「【子目標】」）的拿掉再核對；路徑的一段混了說明的字或結尾的萬用字元時只留原文裡的那個名稱（結果裡寫明；好幾個名稱、
    翻譯、接在一起的照舊交回）；值對得上原文的不擋（quote 抄了別段或沒抄、值本身就在原文裡；搜尋的字不分大小寫；預設值與空的當成沒提到；
    工作目錄與底下的絕對路徑換成「.」與相對路徑；編的檔名、翻成英文的字、搜尋的文字寫成好幾個、原文沒有的值照舊交回；路徑的預設值配的
    quote 寫了別的名稱的交回（2026-11-25 第 18 輪）、「.」「..」不算名稱；骨架對搜尋的字加 `--case` 的載入時擋下）；原文沒有的搜尋字，
    要搜的範圍（同一張表單的 path、files、exclude）裡有才收、出處寫範圍與筆數（`t_scope`，2026-11-25 第 20、21 輪：範圍裡沒有的、詞組照字面沒有的、
    `|` 分開的有一個沒有的、正規表示式的符號、寫成好幾個的、path 沒過的、doc_lookup 的字、自己選的檔名寫法照舊交回；agent 自己的 logs 不數）；照骨架執行、每個節點的結果附 #編號；一模一樣的不執行；回退換技能（.py 沒有、C++ 檔有 → cpp_symbol）；
    路徑有好幾個交回決定（附候選）；0 筆照實交回（跑完、附結果）。程式照收據算的彙整（AST 的定義、呼叫與 import 每個檔案幾處、總共幾處；
    名稱符合的檔案扣掉不含的子目錄）存成 #編號、接在技能的狀態後面；回報的總數照它寫、出處寫它的 #編號就過核對。
  - 狀態與上限：第一輪不是選領域、回覆不是 JSON、重選領域超過上限、技能用完上限；確認關卡（停下來、Web 轉問使用者、不同意 → [DENIED] 接著做）；
    長的結果照舊提煉（錨點是交辦的子目標與項目）；同一個問題再交辦時帶著上一次的經過；主 session 依報告回答的核對（出處不在報告 → 交回修一次；漏了報告這一項寫的編號或數字 → 交回修一次，名稱、10 以下的數、行號不核對）；
    評測的 worker 怎麼記（`evals/domain_calls.py`）。
- **真模型**：沒有自己的一組，看真實專案評測（`repo/run.py`）；有沒有退步看主對話（`chat/`）與維運（`ops/`）。
  評測的 worker（`chat/worker.py`、`ops/worker.py`；真實專案評測借用前者）收尾與記法相同（`evals/domain_calls.py`）：領域 session 的確認關卡照情境的
  guard 回答（預設跟那個評測主對話的關卡一樣：維運同意、主對話不同意），算進 guards；這個模型做不穩的問題先問使用者（`agent_core/limits.py`）一樣照 guard 回答，
  但不算進 guards、另記 `limit_asks`（不是會改狀態的動作）；交辦記一筆（`skill` 是 `domain_session`，附子目標、
  項目、選過的領域、領域 session 的狀態、工作編號、步數、交辦的結果 #編號），領域 session 的每一步各記一筆（`via` 是 `domain_session`），
  有骨架的技能再把骨架裡執行的工具各記一筆（`via` 是那個技能）。依報告回答的 answers 與核對的結果記進那一步，最後的回答換成程式照項目排好的那一份。

## 評測的完整性（`integrity/`）

```bash
python3 evals/integrity/selftest.py   # 離線（幾秒）
```

模型會讀的文字——`prompts/`（長期記憶除外）、`SKILLS.md`、技能規格、`agent_core/`、`vision/`、`web_app/` 與技能腳本回給模型的字串（docstring 與註解不算）——
不能有評測世界獨有的名稱：機器人、工作包、站點與交通管制區、場域、容器、映像、檔案沙盒的路徑、設定名稱、錯誤碼、數據的編號，**從評測的來源自動取**
（`ops/dataset/`、`chat/scenarios.py`、`incidents/incidents.py`），新增情境不用改它；調度系統本身的協定名稱（distribute、threshold_recovery_sec…）
與 `/opt/ros` 不算。真實專案評測（`repo/answers.json`）只收答案裡的名稱（檔名、函式與類別、參數、topic、規格書的編號）——題目裡的名稱不收，
凍結的調度工具本來就照真的系統描述它們；ROS 2 與調度系統本身的名稱（TaskAgent、best_effort、keep_last、/scan）不算。範例正好是評測的答案時（`file_ops` 的範例＝fs_edit_param、`mcap_slicer` 的 `--at +15.5`＝主對話評測要的 15.5），
評測量到的是會不會抄範例。

另外兩項：**範本跟程式對得上**——靜態讀 `agent_core/`、`vision/`、`web_app/`，程式用到的
每一則範本（`prompt_files.load`、各模組取一則的小函式）都在、程式填的每個名稱範本裡都有 `{名稱}`、範本裡沒有沒人用的一則，段名看不出來的算失敗；
**讀範本**（`agent_core/prompt_files.py`：取一則、一次填完、讀不到回空字串、填的名稱叫 key 也行、檔案改了就重讀）。
評測程式設定 agent 的工作目錄（`OPS_FS_ROOT=`）的地方都一起設定本機檔案技能的可用範圍（`HARNESS_FS_ROOT=`，`t_eval_fs_root`；以前評測裡的 agent 讀得到沙盒外的真實檔案，設計筆記 2.143）。

還有一項：**沒人用的程式**——`agent_core/`、`web_app/`、`vision/`、技能腳本裡定義了卻沒有人用的函式、方法、類別、
模組層的大寫常數（名稱在全部的程式、`evals/`、網頁裡只出現在定義那一次），與 import 了卻沒用到的名稱（`__init__.py`、`__future__`、標了 `noqa` 的不算）。
靜態的粗略比對：名稱出現在字串、註解裡也算有人用（寧可漏也不誤報）；框架照名稱呼叫的（`ast.NodeVisitor` 的 `visit_*`、`do_GET`…）列在 `_CALLED_BY_NAME`。

還有一項（2026-11-23）：**文件寫的程式名稱**——寫現在的程式的文件與架構圖（`README.md`、`CLAUDE.md`、`doc/架構說明.md`、`doc/技能撰寫規範.md`、
各個 README、`doc/diagrams/*.puml`）寫到的函式、方法、常數、檔案，要在程式、範本、技能規格或專案的檔案裡找得到；改了程式漏改文件時擋下。
`.md` 只看反引號裡的，`.puml` 看長得像識別字或檔名的（圖自己的元件代號不算）；名稱有底線或 `_` 開頭的才算程式名稱，路徑要是專案的目錄開頭或
`.py`、`.puml`、`.sh`。設計筆記、框架討論紀錄、待辦清單記的是歷史與計畫，不查；查的文件自己不算找得到（放在 `evals/`、`prompts/` 底下的 README 也照查），
評測的結果目錄與 `logs/` 不算程式。執行時才組出來的名稱與說明用的例子列在 `DOC_ALLOWED`（附原因）。拿掉的東西要在近期的修改紀錄裡提，
用文字寫（不要寫成程式名稱）。

還有一項（2026-12-17）：**調度系統的事件字典**（`t_dictionary`）——`skills_system/maps/rmf_dispatch_dictionary.json` 由
`docs/調度系統文件/make_dictionary.py` 從調度系統的參考表產生（參考表只留在本機）。git 裡的那一份：筆數跟它記的〈怎麼讀〉一樣、
沒有 IP、網址、email、密碼與 token 的值；本機有參考表時照它重新產生要一模一樣（手改、換了參考表沒重新產生都會擋）。產生的程式用記憶體裡的
小參考表測：行內字串、共用字串（格式化的字、注音不算）、跳過的格與數字；只收五張表、不收「給維護的人」那一欄；欄位寧可多收；故意放的 IP、
網址、密碼擋下來並指出哪一張哪一格；表頭多一欄、筆數跟〈怎麼讀〉不一樣也擋。字典是調度系統自己的字（例子用到 tb1），跟 `incidents/events.json`
一樣不掃評測世界的名稱。通用性的檢查（`agent_core/` 不能有系統的事件代碼）也照字典的代碼（已移除的也算）。

## 提煉（`extract/`）

```bash
python3 evals/extract/run.py --model gemma4:26b                  # 8 個情境 × 1 次，約 1 分鐘
python3 evals/extract/run.py --model gemma4:e4b --runs 3 --only fleet_80,recall_fleet_120
```

- 情境（`cases.py`，亂數種子固定，每次產生一樣的輸出）：`fleet_40`（7,416 字，一段就放得下，一個 worker 讀全部）、
  `fleet_80`（小模型一次讀會漏、切 2 段）、`fleet_120`（22,124 字、切 3 段）——問「電量低於 40% 的車」，答案 7／21／30 台；
  `log_200k`（3,000 行約 20 萬字的 Log，planner 的 6 筆錯誤散在中段，切 26 段、依問題挑 8 段讀）；`recall_fleet_120`（同一份車隊輸出提煉一次後，
  用 result_recall 追問提煉沒寫到的「L2 樓層而且 IDLE 的車」，11 台）；`robot_heading`（維運評測 ros_moving 那一次
  ROS2_topic_echo 的真實輸出 `fixtures/robot_state_moving.txt`，問「有在移動嗎？往哪裡走？」，要答出要去的站 a7——答案不在數值變化裡，
  那一次的提煉只寫了座標往哪個方向增加）；`compare_nodes`（yard_sim 上午、下午各一份 node 清單，各約 600 字，存檔後一起 result_recall、
  問兩次差在哪裡：下午多 2 個、少 1 個——加起來放得進一段，一個 worker 一起讀，設計筆記 2.66）；`compare_flat`（同樣的問題，但清單只有根命名空間、
  不分節，像主對話評測的 topic 清單：分節的清單每一份的 worker 能把一節寫成一條，不分節的只能一個一個列；設計筆記 2.66、2.67）。
- 評分：名稱和值在同一行才算找到（fleet），多列的名稱、回答裡「共 N 台」的數量要對；`compare_nodes`、`compare_flat` 只看回答那一行（列出的事實把兩份的
  名稱都列了，不代表比過），寫了兩份都有的名稱算多列的、不核對總數的說法。另外記段數與讀了幾段、模型呼叫次數、
  程式核對拿掉幾條、整合有沒有修正、秒數。每一次的提煉存檔（`logs/extract_jobs/<編號>/`）留在結果目錄的 `logs/<情境>_<第幾次>/`。
- **基準**：`evals/baselines/extract.json`；`phase_check --model` 26b、e4b 各跑一次跟它比。

## 出事時找原因的模擬資料（`incidents/`，第 28 步）

```bash
python3 evals/incidents/incidents.py build     # 產生到 ~/cah_eval/incidents/（--out 換位置；只清掉自己產生的資料夾）
python3 evals/incidents/incidents.py list      # 列出 19 件
python3 evals/incidents/selftest.py            # 離線（幾秒）
python3 evals/incidents/run.py --model gemma4:26b --set all --tag t1   # 量「出事時找原因」（預設是系統推來的事件；--mode question 是人問的版本；
                                                                       #   --mode hidden 是推來的內容遮掉證據那幾行、要 AI 自己去查）
python3 evals/incidents/run.py --rescore evals/results/<結果目錄>      # 不跑模型：照現在的判法重新計分
```

照調度系統 fih_rmf_system 2fc5e44e 的設計（只用 git 唯讀地讀：事件的格式與目錄、tuning.yaml 的逾時、資源監控、問題報告）產生出事前後的紀錄，
給「出事時找原因」用（框架討論紀錄第 2 節〈第 28 步的資料先用模擬的（定案）〉）。資料放在專案外、不進 repo；答案在 answers/<編號>.json，
agent 讀不到。每一件一個資料夾：rosout.log（toolkit 錄的格式；其他機器人照常做事的事件也在裡面）、events.csv（資料庫的匯出，欄位照 analytics.events）、
resources.json（問的當下 GET /api/resources 的回應）、robot_<機器人>.log（機器人那一側，有的才有）。機器人與站點是假的（tb1～tb5、數字的站），不用真的地圖。

19 件：沒回交握（機器人端的 TaskAgent 當掉）、指定的車離線、站點被占、confirm 沒送到、回報故障、安全停止太久、定位不到（保留組）、
新地圖的 .geojson 不在（全部的車用保底速度）、停在通道上的車擋路、工作包的目標站不在調度系統的地圖上（那台的計畫是空的、用保底速度）、占著站的車被網頁暫停派遣（保留組）、自動充電被關掉之後電量用完（tb3 離線，原因在它自己的 log 與更早的設定）、資源監控沒回應（推來的是「站一直被占著」，其實站是空的；保留組）、機器人那一側的名稱對不上（tb4 從沒上線；保留組）、重新啟動 orchestrtor 時沒接回工作包（平台送來的工作包被中止；保留組）、兩台對向走單線的路段都沒有站可以等（排程排不開、停車告警把兩台停住）、平台工作包的候選車都在充電（派不出去）、讓的那台在路上被障礙物擋住晚到（待避停太久）、兩座充電站都被充飽、沒有工作的車占著（要充電的車找不到充電站）。排查手冊（`skills_system/handbooks/rmf_dispatch.md`）涵蓋第 1、2、4、5、6、8、9、10、12 件（2026-12-08 手冊照 89104f649 的程式新增離線、讀不到地圖、沒有計畫三節之後），沒涵蓋的是第 3、16～19 件（第 16～19 件同一天照 89104f649 的程式補上，沒涵蓋組回到 5 件），保留組是第 7、11、13～15 件（自我測試照手冊核對分組，保留組一律對不上；第 4 件原本是保留組，手冊涵蓋了改成主要組，保留組補了第 11 件；2026-12-08 補第 12～15 件，待辦 #63）。第 13、15、18、19 件跟第 9 件一樣，證據沒有寫到推來的對象，推的內容帶不到、要 AI 自己找。第 9 件原因不在觸發對象身上：tb4 的工作包被網頁取消、停在通道上的 9 號點，tb3 一直讓它（排程遇到停著的車一律是有計畫的那一台讓）、判停滯——推來的是 tb3，推的內容只帶 tb3 的紀錄（tb4 只出現在排程衝突的 other），要自己去查 tb4。自我測試檢查值的寫法（`fmt`，照調度系統的 event_log.format_value）、每一行 toolkit 讀得了、
events.csv 跟事件行一一對上、resources.json 的形狀、時間照設計的逾時（授權、冷卻、趕出、站點綁定、停滯、安全停止）、證據在紀錄裡、第 12～15 件的設計（關掉之後才沒電、卡住之後 RM 沒有事件、從沒上線、soft 重啟的四步與沒接回）、第 16～19 件的設計（停車告警只記一次、重試照期望時長加 1 秒、停住算待避不判停滯；候選的車都在充電、派不出去只記一次；L3 到期再排、LATE 三次才放行；充電站被占、沒有讓位）、產生兩次一樣、
不清掉不是自己產生的資料夾；量測的題目與計分（照答案寫的回覆過、只寫原因或只寫處理的不過、碰到確認關卡不過）。

**觸發**（`triggers.py`、`triggers.json`）：系統出事時事件那一行已經寫了對象與發生什麼事，由系統推給 agent。哪些事件算觸發寫在 `triggers.json`（調度系統
專用的知識：事件代碼、欄位的條件、幾次才算、哪幾個欄位算同一個對象、要帶上的前一個事件、要追哪幾個欄位的值，與每一種事件一句要往外查的「為什麼」`ask`）；
比對、計次、去重、整理成推給 agent 的內容是通用的程式（`find`、`push`），任何「代碼 key=value」的事件流都能用。推的那一邊先分好已知與要查的（框架討論紀錄
第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：`push` 回 `{event, ask, known, facts}`——推來的那一行；要查的那一題（`ask` 填好值）；已知（`known`：
觸發的那一則、同一個對象在表裡算問題的事件、規則帶上的相關事件，照原文附檔名與行號；例行的警告表裡本來就不算）；其他附上的（`facts`：為什麼推來與對象、
資料的時間範圍、【事件的意思】——`explain`，從 `events.json` 取，摘自調度系統自己的事件目錄，資料裡出現的 83 個代碼，加上排查手冊用到、資料裡沒有的 4 個（自我測試核對：多收的只能是手冊用到的；每一個都要在調度系統事件目錄的代碼表 `system_codes.json`——701a1774b 的 366 個、只有名稱，資料地圖寫的代碼也要在裡面）——與【對象在這段時間的其他紀錄】——`context`：
每一份 log 裡寫到對象的值的行，值整個對上；檔名寫著對象的整份算；照時間排、附檔名與行號，最多 40 行，每一份檔案先留離觸發最近的 8 行；已知的不重複放；
對象只出現在名單裡（欄位的值是好幾個、用逗號接的）、同一種事件重複出現的只留離觸發最近的一行、不佔名額，那一段寫明略過幾行——例行的重排請求每次都把
對象列在停著的車裡，以前會塞滿 40 行，2026-12-14，框架討論紀錄第 2 節〈第 2 步補兩個缺口，與第三班找出的三個通用修正（定案）〉）。
產生資料時每一件另外寫一份觸發的版本（trigger/<編號>/，剪到觸發後 30 秒、快照是那時候的），推的內容寫在答案檔的 `trigger.push`；另外一份遮掉證據的
（`trigger.push_hidden`：其他附上的拿掉答案的證據那幾行，已知不拿、資料夾裡的檔案不動），量 AI 會不會自己去查（`--mode hidden`）。

量測（`run.py`）沿用真實專案評測的跑法（`repo/run.py` 的 `run_one`）：臨時的 harness 副本、確認關卡一律拒絕、Docker 與調度系統連不到；工作目錄是那一件
的資料夾，本機檔案技能只能用它。預設推觸發的內容：不跑主對話，worker 照 `agent.investigate`（`agent_core/pushed.py`）直接交辦給領域 session；`--mode question`
是使用者問的話（對照用，跑主對話）。推來的事件先照排查手冊查（`agent_core/playbook.py`）：每一次另記 `playbook`（對上哪一節、查到原因沒有），`known` 記交給 AI 的已知（推來的加上手冊查到的）。自動評分（`judge`，框架討論紀錄第 4 節〈自動評分的修法〉，#67）只看 AI 的回答——推來的事件是 AI 答的那幾行（`answers_text`）裡回答的那幾段（「（附出處）：」後面、或列猜測那一條路「要查的——是不是因為：猜測：」與往下一層「「猜測」是什麼讓它發生的：」後面，到處理建議之前；手冊查到原因時程式寫的【原因】；程式列的事實、選查的理由、問句與猜測、「查不到」的那一段、核對手冊時另提而查證沒成立的都不算），人問的是整個回覆：寫出是哪台；說到原因（答案的原因關鍵字每一組都要有；推來的字本來就有的那一組不算，原因整個寫在推來那一行的寫明 `cause_in_push`）；證據——回答寫出檔案與行號（「檔案:行號」「檔案 第 N 行」）引用的、或程式列的事實裡，有一行是真正原因的那幾行（#編號、推來的那一行不算）；有給處理建議（不是查不到、也不是程式缺答時放的「（沒有回答）」；建議那一項寫成 markdown 的標題、粗體也認得）。建議好不好由使用者看（報表列出每一次的建議）。`--rescore` 用存下來的回覆照現在的判法重算。自我測試另外核對標準答案：照答案寫的回覆過、只重述推來的事件不過、推來的那一行以外找得到證據。
報表也列出讀了哪些檔案、有沒有去查即時的系統。結果在 `evals/results/<時間>_incidents_<模型>…/`。

## 持續驗證：每個階段結束時（`phase_check.py`）

```bash
python3 evals/phase_check.py                  # 離線（約 3 分鐘）：十一組自我測試與評測的完整性（凍結的工具的自我測試也跑）
python3 evals/phase_check.py --model          # 再加上 harness 的真模型評測（約 100 分鐘）：提煉（26b、e4b）、主對話（e4b 11 個情境 ×3）、
                                              #   低階執行器的第 1 級修正（26b、e4b，11 題 ×3）、
                                              #   真實專案（交辦與領域 session；26b、e4b，30 題 ×3）、
                                              #   維運的檔案與調查（26b 23 個：檔案 12、保留組的檔案 4、調查與報告 7）
python3 evals/phase_check.py --tools          # 凍結的工具（選用；不呼叫模型，約 15 分鐘）：調度技能接沙盒、容器技能接開發用沙盒
                                              #   （ROS 2 的實機測試照維運評測的方式放進世界與五台機器人，啟動重做之後的 rmf_sim）、
                                              #   數據技能接測試容器、數據技能實機、數據分析回歸（產生器 s1／s2／s3、實錄 ×2）
python3 evals/phase_check.py --tools --model  # 再加上維運的其他情境（26b 40 個：容器、ROS 2、調度交握、複合任務與它們的保留組；停用的 14 個不跑）
python3 evals/phase_check.py --model --only ops,extract     # 只跑某幾項（名稱見下面）；--no-offline 不跑離線的
python3 evals/phase_check.py --compare <結果目錄…>          # 不跑，只拿已經跑好的結果跟基準比
python3 evals/phase_check.py --save-baseline <結果目錄…> --label "第 N 階段（<commit>）" [--only <項目>]   # 階段 commit 之後更新基準
```

- `--only` 的名稱：離線 `skills`、`chat_selftest`、`extract_selftest`、`ops_selftest`、`analysis_selftest`、`repo_selftest`、`edg_selftest`、`domain_selftest`、`incidents_selftest`、`rehearsal_selftest`、`rmf_sim_selftest`、`integrity`；
  `--tools` 的 `skills_sandbox`、`containers_sandbox`、`data_live`、`tools_live`、`analysis_regression`；`--model` 的 `extract`、`chat`、`edg`、`mid`、`repo`、`ops`
  （維運的檔案與調查），加 `--tools` 時另有 `ops_tools`（維運的其他情境）。
  `--save-baseline` 的 `--only` 用 summary.md 第一欄括號裡的名稱，有冒號的取冒號前面（`analysis`、`tools_live`、`extract`、`edg`、`mid`），見 [`baselines/README.md`](baselines/README.md)。
- 跟 `evals/baselines/` 逐項比（怎麼比、什麼時候更新見 [`baselines/README.md`](baselines/README.md)），結果在
  `evals/results/<時間>_phase_check/summary.md`：每一項一行（結果、基準、判定 ✅／⚠️／❌），要注意的逐項列出——沒過的測試、比基準差的情境、
  禁止動作、變慢超過 2 倍的情境。
- 容器與沙盒用完就關（`cah_ops_dind`、`cah_dev_dind`、`cah_analysis_test`）；`logs/analysis_settings.json` 測試前後比對，有變就還原。
- 場域地圖（2026-12-02，`skills/map_test.py` 7 項）：假的地圖套件（測試時才造、名稱都是編的，故意放五種標錯的地方）——分支、管制區對分支、沿路線量的寬度、不一致的五種、給模型的文字與圖、參數與每一種錯誤；真的場域照固定的 commit 從使用者的 git 取到專案外的 `~/cah_eval/map_snapshots/`（真的地圖不進版控），核對人畫的管制區都是分支、能不能停等跟分支到底一致、不一致 0，取不到就略過（設計筆記 2.126）；焦點（`--at`）——座標與朝向、站名、管制區名，在哪條路段、朝哪一站、在哪個管制區、禁行區在哪一邊、前後左右到障礙、通道寬、分支、附近的點、局部圖（設計筆記 2.127）；障礙的分塊與放大（`--zoom`）——相距不到機器人寬的算同一塊（兩根靠近的柱子一塊、遠的自己一塊、大塊的牆碰到邊）、每一塊離哪段路多遠在哪一邊、放大的圖蓋到路段上最近的一處、大塊的只放大對著路段的那一處、紫色的焦點畫在它真正的位置（看圖上的顏色核對）、編號不對與沒有 `--at` 的錯誤（設計筆記 2.129）；給 image_zoom 的——局部圖旁邊的 .json（紫色十字的中心照它換回去就是焦點）、畫面外的路段寫編號、放大的圖不在畫面裡畫分塊的編號（設計筆記 2.130）。
- 切塊放大（2026-12-02，`skills/zoom_test.py` 9 項）：本機的假 Ollama 在收到的圖上找紅點、挑它所在的那一格（不是照抄寫好的答案）——`vision/zoom.py` 的純函式（格子的編號、frame 來回換算、框的中心在下面那一條的不算、相鄰的合成、到原圖的細度撐成最小的範圍、每一層的圖上找紅點換回原圖對得上）；image_zoom 放大兩層後框紅點換回原圖、什麼時候停（三層、原圖的細度、挑的跟整張差不多大、整張就很小）、合併與各自放大、退回上一層（看過的灰掉）、再問一次、框的核對、每一種錯誤、site_map 的局部圖當起點換成地圖座標（設計筆記 2.130）；回答時附上整張、框碰到邊用上一層重框、`--find` 一定要找的東西由程式數（整張與放大的都框了只算一個）與核對回答的字（「機器人」不算說沒有人）（設計筆記 2.131）；放大的圖上沒有框時用整張＋放大的圖再問一次、沒設 VISION_MODEL 時用 26b（設計筆記 2.132）。
- 近期加進來的案例：框架改成單一迴圈（2026-11-23）——新的 `domain_selftest` 53 項（選領域照使用者的原話、要回答的項目一項一項對照領域的說明與「不包含」 `t_pick_by_items`，2026-12-03；選技能時寫了別的領域照改選處理 `t_skill_switch`、「一模一樣」連同執行時的狀態 `t_same_context`，2026-12-03；交辦、回覆的欄位順序、領域 session、有骨架的技能與回退、參數表單（2026-11-23 取代參數寫錯欄位的擋下；值對得上原文的不擋 `t_grounded`，2026-11-25；預設值配寫著別的名稱的 quote 交回，同一天；原文沒有的搜尋字範圍裡有才收 `t_scope`，同一天；要讀的那一份只寫了上層、或上層與名稱寫在同一段，照原文的「<上層> 的 <名稱>」找到剛好一份才換 `t_doc_of`，同一天）、工具的 args 寫法（填「[]」的交回，2026-11-25）與有骨架的技能的彙整（2026-11-24；搜的字只出現在較長名稱裡時先寫只算整個名稱的數量、再寫另外幾筆與加起來的，`t_totals`，2026-11-30；出處寫彙整時核對連同同一步的其他結果——名稱在節點的結果裡不交回、那一步的結果裡都沒有的照舊交回、不是彙整的 #編號只看那一份 `t_totals_sources`，同一天）、交辦的原話與依報告回答的完整性（2026-11-24；項目就是使用者的原話、回答的文字寫了存檔的 #編號交回 `t_archive_id`，2026-11-25；一輪的第一次交辦要把最新這一則的每一個問句放進項目 `t_cover`、交辦帶前文（這一則之前的使用者的話與當時的回覆，長的存檔並提煉）`t_context`、`t_context_long`，每一項從新的對話開始，2026-11-26；cpp_symbol 先列有本體的定義、不列標頭檔裡 ; 結尾的宣告 `t_cpp_defs`，同一天；交辦的核對看每一句與「、」接的每一段 `t_cover_parts`、出處把原文的行號寫成 #N 時交回的說明寫明檔案與存檔 `t_ref_line`，同一天；出處寫成 #N 加行號（#2: 5、#2 第 5 行）或只寫行號時照收據對到 檔案:行號、報告與使用者看到的回答附那一行的原文，在一份文件裡搜的結果只寫 #N 時交回一次問是哪一行（第二次照收、目錄裡搜的不問）`t_archive_lines`，2026-11-30——#N 的行號是存檔原文的（摘要的「行 N」）也認，兩種讀法讀到不同的行時照那一項的回答選、一樣多不認，同一天；交辦時分清楚問題、限制與背景——三欄的核對、背景與限制只記在 job（領域 session 不放）`t_task_context`，同一天；背景與限制不是原話的由程式拿掉、不交回 `t_context_dropped`，同一天；問句由程式整句放進項目、改寫的項目拿掉 `t_ask_items`，同一天；回報的出處是這一回合之前的即時狀態時交回 `t_stale_refs`，2026-11-27；停在確認關卡時說明與交回主模型的文字寫出之前做過同樣的動作 `t_guard_previous_domain`，同一天；原話的核對把全形與半形當成一樣、存使用者原本的寫法 `t_quote_width`，同一天；工具表單填「``」當成沒有參數照樣執行 `t_args_backticks_domain`，同一天；交辦帶著限制、選了會改狀態的一步先交回對照 `t_constraint_check`，同一天；回報之前對照交辦的限制 `t_report_constraints`，同一天；ROS 節點的參數與預設值（有骨架的技能 node_params）`t_node_params`，同一天；使用者這一句話裡拒絕過的技能再選、又是要問的寫法時不問、直接記成拒絕（同一回合再交辦也一樣、查詢照常執行、下一句話照常問）`t_denied_again`、派工單的參數解析就錯時確認關卡不問 `t_guard_send_parse_error`，同一天；第一次回報裡還沒查清楚的地方（常數沒寫值、屬性鏈、查不到的那一段、引用的那一行；引用的那一行裡呼叫的屬性鏈不問）由程式寫成問句、照項目分組交回，交回之後的下一次回報再看一次、只問新的（存起傳進來的參數問是誰傳的；同一項的同一種問句不再問；最多兩次、第一次沒寫出問句的不再看），交回之後用到上限或模型沒有回覆時照最後一次回報收尾 `t_gap_questions`，2026-11-28；常數只認程式檔裡的行——收據記的程式行、「## <程式檔>」底下、開頭是程式檔的 路徑:行號，只是提到程式檔的行（規格書的列、存檔開頭的資料）與使用者原始問題裡就有的名稱不問，2026-11-30；項目提到、步驟與回答都沒用過的名稱不再問（第 62 輪拿掉），同一天）、路徑只留原文的名稱（2026-11-24）、主 session 不看領域的名稱（2026-11-24）、技能清單上每個領域的工具與共用的工具都有技能索引的那一行說明、多模態的清單有 image_zoom 與〈做法〉 `t_index_lines`（2026-12-02）、狀態與上限（領域的工具回連不到正在跑的系統時，那個領域這一次交辦拿掉、交回重選、再選擋下、schema 不列、程式要的重選不算上限，別的錯誤照舊 `t_domain_unreachable`，2026-12-01；技能或輪數用到上限、還沒回報過時交回一次請它照做到的回報——這一輪只能回報、照舊核對、不再交回，回覆不能用的照做到的收尾 `t_cap_report`，同一天；模型的硬限制（只有 e4b）——好幾個檔案裡的數量在這一回合第一次動手（主 session 的工具或交辦）之前先問使用者（回「否」那個動作與之後的工具、交辦都不執行、照實說，回「是」執行那個動作、同一回合不再問；Web 同意執行之後的工具也問，2026-12-02 的（H1））、用完技能的上限改成做不完（不請它回報、同一回合不再交辦）、26b 照舊、評測另記 `limit_asks` `t_model_limits`，2026-12-02）、確認關卡、提煉、依報告回答的核對、評測的紀錄；中階與高階的自我測試拿掉）、`edg_selftest` 15 項（只收工具節點；第 1 級修正的新參數整個包在一對引號裡的由程式拿掉引號 `t_fix_unquoted`，2026-11-30）。之前留下來還在用的：CLI 主迴圈的確認關卡（`chat_selftest` 的 `t_cli_guard`）、範本的檢查是每個 import 了 `prompt_files` 的模組各自核對（`integrity`）、真實專案評測的自我測試（`repo_selftest` 15 項：`t_phase_baseline`、`t_layers`；「做」的題目的形狀、前提、計分與可寫的複本 `t_do_tasks`，2026-11-30；邊界評估——題目怎麼給目標、上下文與上限、沒過的類別、保留組只印數字 `t_boundary`，2026-12-01，程式停下來問或用完上限說做不完、主 session 沒拿到回答的算照實說，2026-12-02；分級的題目——四個方向各三級、程式算的難度標記一級比一級高、每一題答得出來、人寫的對錯回覆、「做」改兩個檔的計分、layers 照方向與級數分組 `t_ladder`，跟快照一致 `t_ladder_snapshot`，同一天），完整性檢查也收它答案裡的名稱；收據——`skills/receipt_test.py`（寫收據的腳本都有純函式 `parse_args`、規格的 `narrow`；`listing` 只在五個清單型的技能，2026-11-24）、`chat_selftest` 的 `t_receipts`；技能 133 項（評測設定的可用範圍：本機檔案技能讀、切目錄、寫、本機指令碰不到範圍外 `t_fs_root_limit`、docker_runcmd 用到 ros2 時跟其他 ROS 2 技能一樣載入環境 `t_runcmd_ros_env`，2026-12-03；file_ops set 用在程式檔不改、下一步指向 replace、型別註記不會被改壞 `t_fileops_set_code_file`（2026-11-30）、code_ast_reader `--refs`、view_file `--around`、search_text `--rank`、code_defs、`t_near_paths`、相近的路徑多認三種寫法——名稱含這一段、整個包在 [ ] 裡、萬用字元前面的目錄 `t_near_paths_forms`（2026-11-27）、名稱含這一段只給像程式名稱的字（一般的單字不列）、search_text 被拆開的關鍵字提示整段加引號、相近的路徑照舊帶著 `t_near_paths_plain_word`（2026-11-28）、search_text 標出搜的字只出現在較長名稱裡的行（標題與每個檔案的筆數先寫只算整個名稱是幾筆、再寫另外幾筆與加起來的，收據記 inside_per_file 與 inside_names）`t_search_inside_names`（2026-11-30）、`--include`、`--exclude-dir` 用逗號接在一起的幾種寫法也拆開（有大括號的不拆；search_text、code_defs）`t_globs_comma`（2026-11-30）、`t_search_include_path`；code_defs 的 `--name` 寫成萬用字元時擋下，2026-11-24；code_defs `--has`：名稱或所屬的類別有這個字的定義、只列有符合的檔案 `t_code_defs_has`，2026-11-26）；`extract_selftest` 22 項（工具給的讀法照原文接在重點後面 `t_reading_notes`，2026-12-03；`t_ground_written`：事實的文字寫的行號是檔案的、兩種解讀都對得上時照檔案的行號收，整合的回答認「行號為 N」（2026-11-26）；`t_ground_origins`：照收據核對——檔名只在「## 檔案」那一行、寫的是檔案的行號的事實，照原本的核對對不上才照收據收，原本就收的、寫錯檔名或數值的、兩個檔案都對得上的、沒有收據的不變（2026-11-25）；`t_listing_raw`：程式整理好的清單（規格寫了 listing 的技能，照存檔的收據認）放得進一段時直接給原文、沒有模型呼叫，放不進一段、不是清單型、沒有收據的照舊提煉（2026-11-24）；`t_together`：好幾份加起來放得進一段時合成一段、一個 worker 一起讀，事實附 record、照那一份核對，要比較時只列有差異的（2026-11-24）；`t_merge_lists_all`：分段時交出去的事實由程式列——worker 核對過的全部、同樣的句子只列一次，整合的 schema 沒有事實（2026-11-24）；`t_name_whole`：名稱要整個對上；`t_file_lines`：檔案的行號；`t_sub_guidance`：領域 session 的下一步建議；`t_list_ordinals`：清單的序號不核對）；`chat_selftest` 24 項（`t_reply_cut`：回覆的字串上限；存檔分讀取型與動作型——檔頭的種類、動作一區、清單與讀回的事實 `t_memory_kinds`，主 session 的回覆引用了這一回合之前的即時狀態不交回（問的是現在還是當時由模型看程式寫的事實判斷）`t_memory_reply_no_sendback`，2026-11-27；確認關卡寫出之前做過同樣的動作——同一個技能、同樣的參數 `t_guard_previous`，同一天；工具的參數每一個都只有反引號是沒有參數 `t_args_backticks`，同一天；主對話評測的派工單假工具比照真的腳本（參數錯回腳本的 [ERROR]、--dry-run 回尚未送出）`t_fixture_send_like_script`，同一天）。

## 旁觀模式的演練（`evals/rehearsal/`，待辦 #66）

上線前先演練旁觀模式（框架討論紀錄第 4 節〈上線前的準備〉）：還沒有場域，資料由 Claude 照調度系統的設計與程式產生，值班的人也由 Claude 代勞。

- `replay.py`：給紀錄資料夾，照觸發規則（`evals/incidents/triggers.py` 的 `find`、`push`）挑出推的事件、整理推的內容，沿用評測的執行（`evals/repo/run.py` 的
  `run_one`）交給 agent；結果在 `evals/results/<時間>_rehearsal_<模型>[_<標記>]/`。沒給資料夾時用模擬資料 19 件的觸發版本；
  有標準答案的另外算自動評分（評測的 `judge`）。重播每一件的期間，調度系統的 API 由 `api_stub.py` 用推來那一刻的資料回答：`GET /api/resources`（資源快照）、`GET /api/tuning`（系統參數）、`GET /api/auto_dispatch`（自動調度的設定）——剪資料夾時從產生器寫的 `<種類>_at/<毫秒>.json` 取推的那一刻之前的最後一份（`replay.AT`）；跟真的系統一樣公開 `/openapi.json`（只列這個資料夾錄到的端點，`api_query rmf /api/tuning` 這種照路徑的查法照它決定能不能查）（worker 的 `RMF_WEB_CONSOLE_URL` 指過去；其他端點回 404「演練沒有錄」；框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 0 步、第 4 節〈補知識拓樸：變更與設定〉的量法）。
- `review.py`：值班的人的判定——`show` 一件一件列推來的、AI 的回答、自動評分與標準答案；`add` 記一筆判定（原因：對／部分對／錯／查不到；證據：有／沒有；
  建議：可行／有風險／沒有；理由與引用的行）到那一輪的 `review.jsonl`；`summary` 照事件的組（保留組、手冊查到原因、手冊對上但沒查到原因、沒對上手冊）
  與設定列總表，含跟自動評分一致的件數。
- `selftest.py`（離線，`phase_check` 的 `rehearsal_selftest`）：重播挑出的推的內容跟評測的逐字相同（19 件）、只有例行警告的不推、判定與總表、
  印出來的總表是 markdown 的表格、模擬的 API 回那一刻的快照（技能問得到）、交給 agent 時指過去、跑完關掉。
- 第一輪（2026-12-11，設計筆記 2.190）：19 件 × 兩種設定，Claude 判對 9／19、9／19（自動評分 16）；照情境切換模型（手冊查到原因的用 e4b）在這台沒有變快
  （換模型要重新載入），使用者決定不做、拿掉。
- 第二輪（框架討論紀錄第 4 節〈旁觀模式的演練 第二輪〉）：`shift.py build` 產生九段連續的班（`~/cah_eval/rehearsal/`：班 A～I 各 40 分鐘、各推 5 件，夾著例行的警告與差一點的；每一件推的那一刻的資源快照在 `resources_at/`，標準答案在 `answers/<班>.json`）。班 C 是沒看過的事件（地圖定稿之後才產生：觸發的種類跟前兩班一樣、原因是新的，C5 是保留組；設計筆記 2.201），快照多一個交通管制區（`incidents.Run.zones`）。班 D、E 是收斂條件的第一批沒看過的事件（2026-12-14；各 4 件未知＋1 件手冊有寫的，答案先寫好、量完不照它改；設計筆記 2.205）：開班前就離線的車（`incidents.Run.offline`：快照照 RM 的保守佔用）、計畫是空的那一段（`finish` 的 `no_plan`）、停在路網外的車（`gone`）。班 F、G 是第二批（2026-12-15；框架討論紀錄第 4 節〈新的一批 F、G〉）：每班 1 件手冊有寫的、1 件手冊會對上卻說錯原因、2 件地圖上有路的未知、1 件地圖外（答案的 `kind`：已知／手冊說錯／有路／地圖外）；產生器照真的 web_console 寫系統參數頁與自動調度分頁那一刻的值（`shift.settings_at`：預設值加上那一班推之前改過的，寫成 `tuning_at/`、`auto_dispatch_at/`；系統參數頁每個參數的說明照抄真的系統，`shift.TUNING_DOCS`，2026-12-16 以前寫空的；前五班沒有）。短量（f 幾）的跑法與判法在 `short_check.py`：`run --tag f9` 跑（兩個模型、新的兩班——預設 H、I——各 3 次＋前面幾班——預設 A～G——各 1 次；前面幾班只看手冊對的、手冊說錯的與 D2，照這一次判過的件算）、`view` 打亂成代號給 Claude 判、`save` 存判定（猜到、老實交給人也記進 review.jsonl）、`table` 總表、`gates --labels labels/fg.json` 每一關判對幾成、`probe --model …` 判改動的問法小實驗（要 Ollama），計畫用完、改用保底速度的那一段（`finish` 的 `used_up`）。班 H、I 是第三批（2026-12-16；框架討論紀錄第 4 節〈新的一批 H、I〉、設計筆記 2.216）：車的 log 照 amr_base_sw 的原文（沒有電量的行）、快照的站 granted 與 queue 寫工作項，前七班照舊（已知的限制）；平台的循環工作包（`platform_loop`）、閒置回待命區（`IdleFloor`）。`replay.py --shifts <班,…>`：照觸發規則找出每一件事（`triggers.group`：同一個對象 10 分鐘內的觸發合併成一件，連帶觸發記在 `follow_ups`；`triggers.find` 停了 10 分鐘再出現重新計次），每一件照推的時間剪一份資料夾（`replay.cut`：只到觸發後 30 秒、快照是那一刻的），agent 只看得到它；沒對上標準答案的記成多推、沒推到的記成漏推。產生器把沒出事的車照時間順序一起排（`shift.Floor`）：同一站同一時間只有一台車，出事的那幾件要用的站先佔好、快到時停在那裡的車先開去待命位（第一次量完才發現原本一台一台排，會兩台車停同一站，設計筆記 2.192）。
