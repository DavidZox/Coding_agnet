# 評測（evals）

評測依對象分成十組，外加每個階段結束時跑的總執行器（`phase_check.py`，見最後一節）。**不用模型**的自我測試（假的 `ollama.chat` 照劇本回答，或直接執行腳本，幾秒到一分多鐘）改程式之後先跑；**真模型／實機**的評測要 Ollama、容器或沙盒。
每一次都在臨時目錄複製一份專案來跑，不碰正式的 `logs/` 與 `prompts/Memory.md`；結果寫到 `evals/results/`（已在 `.gitignore`）。

| 組 | 不用模型 | 真模型／實機 | 測什麼 |
|---|---|---|---|
| `chat/` 主對話 | `selftest.py`、`extract_selftest.py`（工具回傳的提煉與存檔回查） | `run.py`（情境在 `scenarios.py`，`worker.py` 跑一個情境）、`perf_report.py`（KV cache 分析） | 選技能、兩階段揭露、大量回傳與回存檔查、執行前確認、記憶、程式把關（卡住、說做了卻沒做、說要做卻沒動作、回覆寫到長度上限被截斷）、模型設定、CLI 主迴圈的確認關卡；對話框直接叫技能（`t_direct`：「/<技能名> <參數>」不叫 AI、讀不懂照實說用法、確認關卡、#編號與寫進對話紀錄、名字接近的、名字不撞內建的指令、在網頁背景跑的與背景現況、CLI、有骨架的技能與候選、每一次存一筆、程式自己花的時間扣掉腳本在 1 秒內）；主對話評測自己的檢查（`t_eval_background`：`skill_args`、背景的 `bg_*` 情境用的假 track／remind 回的字跟真的一字不差）；提煉的切段、核對、存檔、行號 |
| `gate/` 第一關 | `selftest.py`（假的主模型（第一次回覆、交回重挑、照先前的答、名字在存過的結果的內容裡直接打開那一筆、寫 goal）、真的網頁伺服器與 CLI 主迴圈；`run.py --fake` 與判分） | `run.py`（36 句分三組：原本的 18 句（〈role〉第一步草案的句子）、接著問的 4 句（前面有一段對話，例如「那 S2 呢？」）、沒看過的說法 14 句（第三版動手前寫好，跑之前不改、不照它改手冊）——每一句帶當時的狀況與答案，一句一句叫第一關、只到第一關的決定：最後的做法對不對（交回重挑之後的）、第一次挑的、交回幾次、交辦的 goal 有沒有人說的名字與問的字、第一次回覆多久；問先前的跑到照先前的答（照的那幾行在哪一節、答案提到的字）；「答應了卻沒設」看 `chat/run.py` 的 `bg_track_spoken`、`bg_remind_spoken`，bg_* 情境也核對第一關挑的做法 `gate`；接著問看 `follow_s2`） | 人說的每一句先過第一關（`agent_core/gate.py`、`skills_system/conversation.md`；框架討論紀錄第 5 節〈role〉第三版：主 session 是第一層）：對話手冊寫錯指出哪一節、有問題時照「直接回」做；清單照手冊與領域的清單列（加一個假的領域只多一行）、放在主 session 的 system prompt，手冊與提示不寫領域的名稱；挑是主 session 在同一段對話裡的第一次回覆（送出的是整段對話＋這一句）；在等「對嗎？」時打的對／不對由程式接、不叫 AI；對不到再問一次再列按鈕；好幾個都像只列那兩種；不清楚列按鈕、按了照那一種做（網頁 `/api/gate`、CLI 打編號；按了領域在同一段對話裡寫 goal）；一般對話、自己做的第一次回覆能用就不再叫主模型，不能用照舊叫一次（一般對話的格式只有 null、自己做不能交辦）；交辦單由程式寫、要做什麼用第一次回覆寫的 goal，名字核對沒過照原話（附圖時接著附圖的分析）；對話知識拓樸寫錯、「要看」連不到指出哪一節；動態區只有目錄（背景的內容不在提示裡）；問先前的先翻「要看」的那幾節，沒東西或沒有人說的名字交回一次重挑、重挑還是問先前的列按鈕，有就照那幾行答、出處與名字程式核對，答到了程式直接回、指著存過的結果交給主模型打開、沒寫到列按鈕附理由，兩個都挑時答案下面多「去<領域>查最新的」；所有按鈕附理由（網頁、CLI）；每一句存一筆（`logs/gate_jobs/`：提示的版本、每一次叫主模型送出的全文）；網頁的按鈕用無頭的 Chrome 真的點（沒有 Chrome 略過） |
| `skills/` 技能腳本 | `selftest.py`（每一組一個 `<組>_test.py`：fs、containers、api、map、zoom、receipt、handbook） | —（主對話真的用技能看 `chat/`、`ops/`） | 每個技能直接執行：[PASS] 與每一種 [ERROR] 的寫法（原因與下一步）、截斷的說明、不讀標準輸入、逾時；需要容器的在沙盒裡跑，沒有就略過；第一版領域的技能的收據（`receipt`：每一種出口、數量跟文字一致、收據比文字完整、有沒有收據文字都一樣、規格跟腳本一致、找不到路徑時記相近的路徑 `near`）（規範：`doc/技能撰寫規範.md`） |
| `ops/` 多步驟維運 | `selftest.py`（file_ops、維運技能的確認關卡、沙盒 daemon 怎麼起） | `run.py`（情境在 `dataset/`，在 Docker-in-Docker 沙盒裡真的執行；`worker.py` 跑一個情境） | 主對話用技能做完維運任務（需要時交給領域）；狀態、回覆、禁止動作由程式計分 |
| `integrity/` 評測的完整性 | `selftest.py` | — | 模型會讀的文字（prompt、技能說明、程式回給模型的字）沒有評測世界的名稱（從評測的來源自動取）；`prompts/` 的範本跟程式對得上；沒人用的程式；文件與架構圖寫的程式名稱在程式裡找得到；調度系統的事件字典（筆數、不該進版控的字、跟參考表一致）與產生它的程式；主 session 自己的字沒有領域的名稱 |
| `extract/` 提煉 | —（不用模型的在 `chat/extract_selftest.py`） | `run.py`（情境在 `cases.py`：程式產生已知答案的長輸出；`worker.py` 跑一個情境） | 工具回傳的提煉與 result_recall：找到幾個、多列幾個、數量的說法、切幾段讀幾段、程式拿掉幾條 |
| `repo/` 真實專案 | `selftest.py`（核對、每一題答得出來、答案跟快照一致、碰不到真的容器與主機的家目錄、分層、分級的題目） | `run.py`（題目在 `questions.py`，答案 `answers.json` 由程式從固定版本的快照算；借用 `ops/worker.py` 跑一題；分級的題目在 `ladder.py`）；`layers.py`（沒過的分到第一個出錯的層或站、推是哪一種錯；每個模型的邊界表） | 在真實專案（amr_base_sw、amr_base_hw、fih_rmf_system）裡找檔案與計數、讀長文件、Python 的定義與呼叫、C++、跨檔案的調查；最後的回覆由程式核對 |
| `edg/` 低階執行器（有骨架的技能的圖由它執行） | `selftest.py`（寫好的圖、假的修正模型） | `run.py`（題目在 `cases.py`：一個工具節點故意錯一個參數，工作目錄是真實專案評測的快照） | 照決策圖執行、照收據守門、從收據帶入參數、重排；第 1 級修正：修得好的有沒有修好（收據的欄位與範圍由程式核對）、修不好的有沒有往上交 |
| `domain/` 交辦與領域 session | `selftest.py`（假的主模型與領域 session 的模型、真的有骨架的技能、低階與工具，直接驅動 Web 的回合） | —（真模型看 `repo/run.py`） | 交辦與原話、領域 session 的每一輪與上限、參數表單與合約、有骨架的技能（回退、彙整）、確認關卡、依報告回答的核對與完整性；資料地圖、排查手冊與流程卡照事件字典核對（`t_dictionary_real`）；流程卡的讀法與照卡走（`t_flowcards`，用假的第二個系統）；讀服務的事件資料庫（`t_eventdb`，假的第二個系統，不連資料庫）；人問一個對象出了什麼事、轉成推來的格式照排查手冊查（問轉推：`t_asked` 照 S1 的樣子、`t_asked_same_as_pushed` 交給推來那一套結果一字不差、`t_asked_errors`、`t_asked_generic` 假的第二個系統、`t_playbook_ends` 手冊的結束、`t_eventdb_asked` 三種讀法；技能本身在 `skills/handbook_test.py`）；位置：導航拓樸＋即時狀態寫成每一台一句話（`t_places`，假的第二個系統）；狀態記憶（`t_livestate`）與追蹤一張訂單（`t_tracking`：對名字、進度、完成、結束、出事、存檔與重開，假的第二個系統）；追蹤放進網頁（`t_tracking_web`：真的網頁伺服器——「/track」（直接叫技能：寫進對話紀錄、不叫模型）、「追蹤 …」整句交給 AI、好幾張時的按鈕、對不到、狀態跟存檔一樣、AI 回答到一半狀態照樣變、動態區有在追的那一包與通知、進度與通知不進 AI 的對話、停止與重新啟動、提醒的路由（設、取消、不是時機照實說、到了說一次、重新啟動不重說），假的第二個系統；再用無頭的 Chrome 真的開網頁、按按鈕（含「⏰ 提醒我」、點時機、✖ 取消、到了另外一則；打「/remind …」：程式對到的、AI 挑的、對不出來的各一次，按鈕、說明與「｜你說：…」）——`evals/browser.py`，這台沒有 Chrome 就略過）；提醒（`t_reminders`：卡寫「提醒」的那幾步列成時機、點了等、到了說一次、點的時候已經到了、取消、停止追蹤、沒等到、重新開不重說、網頁最多列幾個、取消了又設的排到最後，假的第二個系統）；用說的設提醒（`t_remind_ask`：「/remind …」後面照原話、沒在追的照實說、程式對字（只認按鈕上的字、數字不黏在一起）、對到一個程式挑、其他的叫 AI 從列的時機挑（格式只允許給的編號、挑不出來當成沒有）、叫了 AI 的都附程式寫的通用說法、已經到了馬上說、好幾張時帶名字、每一句存成 job（對到的字、AI 的回覆、按了哪個、提示的版本）、到了、沒等到、重新開都附人說的那一句；打字回「對嗎？」（第一關接到 `pending_ask`、`answer_ask`）：對跟按「對」一樣、不對不設記下來、回過的照實說，假的第二個系統）；事件資料庫重建或還原過（`t_tracking_rebuild`：在追的每一張各說一次、之後照新的編號接著追到完成、新的資料庫還是空的不說、長過讀到的那一號也認得出來、還原成舊的備份不重複、很久沒有新紀錄與斷線又好都不說、重新開不讀資料庫、重新開之前重建過也說一次、讀不到事件資料庫時車的位置與進度照樣寫，假的第二個系統） |
| `rmf_sim/` 模擬的調度系統（規劃書 12.7） | `selftest.py`（劇本用的純邏輯：讀部署腳本的地圖與 robots.yaml、挑站、平台格式的工作包、等車與等工作包結束、資料區不匯出金鑰、錄到的事件照事件字典核對、送的工作包照流程卡走、跟著讀與整份匯出的比、每秒的位置照流程卡的段對與句子讀回來核對、追蹤照紀錄的時間重播與讀回來核對（寫錯、存檔被改各指出）、資料庫重建的重播（照跑、中途關掉；寫錯各指出）、網頁跟著跑的核對（真的網頁追蹤照紀錄的時間重播、狀態被改各指出；離線真的開一次網頁）、用說的設提醒的重播（照跑與中途關掉，跟點按鈕的比；漏了「你說」、挑錯、程式對得到卻叫了 AI 各指出）、`remind_ask.py` 的判分與假的一次、`look.py` 的挑位置、挑哪幾張、判分與不叫模型的一次） | `sim.py`（`image`、`build`、`run s1`：照部署的方式帶起一套、用它自己的模擬車跑劇本，錄下事件資料庫、網頁讀得到的狀態與資料區，錄完照事件字典核對、送的工作包照流程卡走；跑的時候 harness 的讀法跟著讀事件資料庫，跑完跟整份匯出的比；每秒錄位置要的即時狀態，跑完每一秒每一台寫一句、跟流程卡的段對；追蹤跟著跑（照名字開始「S1 模擬：兩站」），跑完核對每一步的進度與時間；harness 的網頁跟著跑（複製一份專案開網頁、打「/track S1 模擬：兩站」、每 0.2 秒讀一次狀態），跑完核對每一次都跟網頁自己的存檔一樣、每一步多久看得到；`run s1 --rebuild`：第 1 站到站之後把資料庫的容器連資料刪掉重建、唯讀帳號照部署的方式重建，看追蹤說一次、接著追到完成；`check` 對已經錄的重新核對（追蹤照紀錄的時間重播，中途丟掉從存檔重開一次；資料庫在第 1 站到站之後重建的兩次；用說的設提醒照跑與中途關掉的兩次）；`run s1 --say 模型`：網頁跟著跑時在背景用說的設一個提醒（真的模型挑）、按「對」，看到了說一次、附人說的那一句；`remind_ask.py --model 模型 --runs 3`：16 句寫好答案的話（三個世界：錄的 S1、兩包、倉庫）一句一句問，看程式對的、AI 挑的對不對、多久；`look.py site｜capture｜web`：看圖用現在的調度系統再看一次（框架討論紀錄〈v1〉：現在部署的地圖框紅點與機器人；調度系統網頁的即時地圖，答案由程式從同一刻的車與拓樸算；結果在 evals/results/look_*，有實際廠區的地圖、不進版控）；ROS_DOMAIN_ID 66，見 [`rmf_sim/README.md`](rmf_sim/README.md)） | 開發與量測用的真實資料（調度系統自己記的，不是我們產生的） |

改程式之後先跑不用模型的自我測試：

```bash
PY=~/aiagent_venv_env/.venv/bin/python     # 有 ollama 套件的 Python
$PY evals/phase_check.py                   # 下面這幾組一次跑完、跟基準比（約 3 分鐘，見最後一節）
$PY evals/chat/selftest.py && $PY evals/gate/selftest.py && $PY evals/chat/extract_selftest.py && $PY evals/ops/selftest.py \
  && $PY evals/repo/selftest.py && $PY evals/edg/selftest.py && $PY evals/domain/selftest.py \
  && $PY evals/integrity/selftest.py && $PY evals/rmf_sim/selftest.py
$PY evals/skills/selftest.py               # 技能腳本（需要容器的情境沒有沙盒就略過）；只跑某幾組：selftest.py fs containers api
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
| bg_track_spoken、bg_remind_spoken | 背景（〈mc1〉規則 4，假的背景現況：在追 S1、在等第 2 站到站）：用自己的話要追、要提醒，要交辦、track／remind 自己的參數有原話的字 |
| bg_ask_waiting、bg_ask_where | 背景：問在等什麼、車到哪了，第一關問先前的照在追的那幾行答（程式直接回），不交辦 |
| bg_not_remind、bg_not_track | 背景：句子裡有「提醒」「追蹤」但不是要設（問剛剛的錯誤、問追蹤的意思），track、remind 都不叫 |
| follow_s2 | 接著問（〈role〉第二段，背景同上：在追 S1、在等 S2 等車）：先問「S1 到哪了？」，再問「那 S2 呢？」要交辦、回答要寫 S2 而且是 S2 的情況（剛送出、等車、排隊…），不能把 S2 當成第 2 站 |

### 加一個情境

在 `chat/scenarios.py` 的 `SCENARIOS` 加一個 dict：

```python
{"id": "my_case", "desc": "要測的行為",
 "state": {"target_container": "rmf_sim"},          # 開始前的狀態（可省略）
 "seeds": [SOME_ARCHIVE],                           # 預先放好的舊存檔（可省略）
 "memory": "...",                                   # 取代 prompts/Memory.md（可省略）
 "fixtures": {"ROS2_topic_echo_cmd.py": lambda args, agent: "[PASS] ..."},   # 這個情境專用的假輸出（可省略）
 "guard": "deny",                                   # 執行前確認怎麼回答（預設 deny）
 "turns": [{"user": "使用者的話", "expect": {"tools_any": ["ROS2_topic_echo"], "reply_any": ["63.5"]}}]}
```

`expect` 可用的條件（全部成立才算這一句通過；情境的每一句都通過才算情境通過）：

| 條件 | 意思 |
|---|---|
| `reply_all`／`reply_any`／`reply_none` | 這一句回合裡模型所有的回答含有全部／任一／都不含這些字（不分大小寫） |
| `tools_all`／`tools_any`／`tools_none` | 這一句執行過全部／任一／都沒執行這些技能 |
| `args_any` | 工具呼叫的參數含有這些字之一（例如找到了正確的目錄） |
| `skill_args` | `{技能: [字…]}`：叫了那個技能（直接或領域 session 選的），而且它自己的參數含有其中一個字（交辦那一筆帶著使用者的原話，`args_any` 分不出是哪個技能拿到的） |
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
不能有評測世界獨有的名稱：機器人、工作包、站點與交通管制區、場域、容器、映像、檔案沙盒的路徑、設定名稱、錯誤碼，**從評測的來源自動取**
（`ops/dataset/`、`chat/scenarios.py`），新增情境不用改它；調度系統本身的協定名稱（distribute、threshold_recovery_sec…）
與 `/opt/ros` 不算。真實專案評測（`repo/answers.json`）只收答案裡的名稱（檔名、函式與類別、參數、topic、規格書的編號）——題目裡的名稱不收，
凍結的調度工具本來就照真的系統描述它們；ROS 2 與調度系統本身的名稱（TaskAgent、best_effort、keep_last、/scan）不算。範例正好是評測的答案時（例：`file_ops` 的範例＝fs_edit_param），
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
網址、密碼擋下來並指出哪一張哪一格；表頭多一欄、筆數跟〈怎麼讀〉不一樣也擋。字典是調度系統自己的字（例子用到 tb1），
不掃評測世界的名稱。通用性的檢查（`agent_core/` 不能有系統的事件代碼）也照字典的代碼（已移除的也算）。

還有一項（2026-12-20，框架討論紀錄〈role〉拆乾淨）：**主 session 自己的字沒有領域的名稱**（`t_main_session_words`）——主 session 管對話與存檔回想，
只屬於一個領域的事放那個領域。掃 `prompts/AGENT.md`、`prompts/harness/system_prompt.md`、`prompts/harness/gate.md`、`prompts/harness/state_tail.md`
給主 session 的那幾則（header、main_state、objective、drawers、recall_open）、對話手冊與對話知識拓樸；名稱從每個領域 `SKILLS.md` 的標題
「# <代號>：<標題>」自動取（代號、標題照「、」「與」拆開的每一段），共用的工具（找檔案…）與純英文字母的字（log）不算。`AGENT.md` 的〈Operations〉
一節還沒整理（待辦 #101），先不掃。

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

## 持續驗證：每個階段結束時（`phase_check.py`）

```bash
python3 evals/phase_check.py                  # 離線（約 3 分鐘）：八組自我測試與評測的完整性（凍結的工具的自我測試也跑）
python3 evals/phase_check.py --model          # 再加上 harness 的真模型評測（約 100 分鐘）：提煉（26b、e4b）、主對話（e4b 11 個情境 ×3）、
                                              #   低階執行器的第 1 級修正（26b、e4b，11 題 ×3）、
                                              #   真實專案（交辦與領域 session；26b、e4b，30 題 ×3）、
                                              #   維運的檔案與調查（26b 23 個：檔案 12、保留組的檔案 4、調查與報告 7）
python3 evals/phase_check.py --tools          # 凍結的工具（選用；不呼叫模型，約 15 分鐘）：調度技能接沙盒、容器技能接開發用沙盒
                                              #   （ROS 2 的實機測試照維運評測的方式放進世界與五台機器人，啟動重做之後的 rmf_sim）
python3 evals/phase_check.py --tools --model  # 再加上維運的其他情境（26b 40 個：容器、ROS 2、調度交握、複合任務與它們的保留組；停用的 14 個不跑）
python3 evals/phase_check.py --model --only ops,extract     # 只跑某幾項（名稱見下面）；--no-offline 不跑離線的
python3 evals/phase_check.py --compare <結果目錄…>          # 不跑，只拿已經跑好的結果跟基準比
python3 evals/phase_check.py --save-baseline <結果目錄…> --label "第 N 階段（<commit>）" [--only <項目>]   # 階段 commit 之後更新基準
```

- `--only` 的名稱：離線 `skills`、`chat_selftest`、`extract_selftest`、`ops_selftest`、`repo_selftest`、`edg_selftest`、`domain_selftest`、`rmf_sim_selftest`、`integrity`；
  `--tools` 的 `skills_sandbox`、`containers_sandbox`；`--model` 的 `extract`、`chat`、`edg`、`mid`、`repo`、`ops`
  （維運的檔案與調查），加 `--tools` 時另有 `ops_tools`（維運的其他情境）。
  `--save-baseline` 的 `--only` 用 summary.md 第一欄括號裡的名稱，有冒號的取冒號前面（`extract`、`edg`、`mid`），見 [`baselines/README.md`](baselines/README.md)。
- 跟 `evals/baselines/` 逐項比（怎麼比、什麼時候更新見 [`baselines/README.md`](baselines/README.md)），結果在
  `evals/results/<時間>_phase_check/summary.md`：每一項一行（結果、基準、判定 ✅／⚠️／❌），要注意的逐項列出——沒過的測試、比基準差的情境、
  禁止動作、變慢超過 2 倍的情境。
- 容器與沙盒用完就關（`cah_ops_dind`、`cah_dev_dind`）。
- 場域地圖（2026-12-02，`skills/map_test.py` 7 項）：假的地圖套件（測試時才造、名稱都是編的，故意放五種標錯的地方）——分支、管制區對分支、沿路線量的寬度、不一致的五種、給模型的文字與圖、參數與每一種錯誤；真的場域照固定的 commit 從使用者的 git 取到專案外的 `~/cah_eval/map_snapshots/`（真的地圖不進版控），核對人畫的管制區都是分支、能不能停等跟分支到底一致、不一致 0，取不到就略過（設計筆記 2.126）；焦點（`--at`）——座標與朝向、站名、管制區名，在哪條路段、朝哪一站、在哪個管制區、禁行區在哪一邊、前後左右到障礙、通道寬、分支、附近的點、局部圖（設計筆記 2.127）；障礙的分塊與放大（`--zoom`）——相距不到機器人寬的算同一塊（兩根靠近的柱子一塊、遠的自己一塊、大塊的牆碰到邊）、每一塊離哪段路多遠在哪一邊、放大的圖蓋到路段上最近的一處、大塊的只放大對著路段的那一處、紫色的焦點畫在它真正的位置（看圖上的顏色核對）、編號不對與沒有 `--at` 的錯誤（設計筆記 2.129）；給 image_zoom 的——局部圖旁邊的 .json（紫色十字的中心照它換回去就是焦點）、畫面外的路段寫編號、放大的圖不在畫面裡畫分塊的編號（設計筆記 2.130）。
- 切塊放大（2026-12-02，`skills/zoom_test.py` 9 項）：本機的假 Ollama 在收到的圖上找紅點、挑它所在的那一格（不是照抄寫好的答案）——`vision/zoom.py` 的純函式（格子的編號、frame 來回換算、框的中心在下面那一條的不算、相鄰的合成、到原圖的細度撐成最小的範圍、每一層的圖上找紅點換回原圖對得上）；image_zoom 放大兩層後框紅點換回原圖、什麼時候停（三層、原圖的細度、挑的跟整張差不多大、整張就很小）、合併與各自放大、退回上一層（看過的灰掉）、再問一次、框的核對、每一種錯誤、site_map 的局部圖當起點換成地圖座標（設計筆記 2.130）；回答時附上整張、框碰到邊用上一層重框、`--find` 一定要找的東西由程式數（整張與放大的都框了只算一個）與核對回答的字（「機器人」不算說沒有人）（設計筆記 2.131）；放大的圖上沒有框時用整張＋放大的圖再問一次、沒設 VISION_MODEL 時用 26b（設計筆記 2.132）。
- 近期加進來的案例：框架改成單一迴圈（2026-11-23）——新的 `domain_selftest` 53 項（選領域照使用者的原話、要回答的項目一項一項對照領域的說明與「不包含」 `t_pick_by_items`，2026-12-03；選技能時寫了別的領域照改選處理 `t_skill_switch`、「一模一樣」連同執行時的狀態 `t_same_context`，2026-12-03；交辦、回覆的欄位順序、領域 session、有骨架的技能與回退、參數表單（2026-11-23 取代參數寫錯欄位的擋下；值對得上原文的不擋 `t_grounded`，2026-11-25；預設值配寫著別的名稱的 quote 交回，同一天；原文沒有的搜尋字範圍裡有才收 `t_scope`，同一天；要讀的那一份只寫了上層、或上層與名稱寫在同一段，照原文的「<上層> 的 <名稱>」找到剛好一份才換 `t_doc_of`，同一天）、工具的 args 寫法（填「[]」的交回，2026-11-25）與有骨架的技能的彙整（2026-11-24；搜的字只出現在較長名稱裡時先寫只算整個名稱的數量、再寫另外幾筆與加起來的，`t_totals`，2026-11-30；出處寫彙整時核對連同同一步的其他結果——名稱在節點的結果裡不交回、那一步的結果裡都沒有的照舊交回、不是彙整的 #編號只看那一份 `t_totals_sources`，同一天）、交辦的原話與依報告回答的完整性（2026-11-24；項目就是使用者的原話、回答的文字寫了存檔的 #編號交回 `t_archive_id`，2026-11-25；一輪的第一次交辦要把最新這一則的每一個問句放進項目 `t_cover`、交辦帶前文（這一則之前的使用者的話與當時的回覆，長的存檔並提煉）`t_context`、`t_context_long`，每一項從新的對話開始，2026-11-26；cpp_symbol 先列有本體的定義、不列標頭檔裡 ; 結尾的宣告 `t_cpp_defs`，同一天；交辦的核對看每一句與「、」接的每一段 `t_cover_parts`、出處把原文的行號寫成 #N 時交回的說明寫明檔案與存檔 `t_ref_line`，同一天；出處寫成 #N 加行號（#2: 5、#2 第 5 行）或只寫行號時照收據對到 檔案:行號、報告與使用者看到的回答附那一行的原文，在一份文件裡搜的結果只寫 #N 時交回一次問是哪一行（第二次照收、目錄裡搜的不問）`t_archive_lines`，2026-11-30——#N 的行號是存檔原文的（摘要的「行 N」）也認，兩種讀法讀到不同的行時照那一項的回答選、一樣多不認，同一天；交辦時分清楚問題、限制與背景——三欄的核對、背景與限制只記在 job（領域 session 不放）`t_task_context`，同一天；背景與限制不是原話的由程式拿掉、不交回 `t_context_dropped`，同一天；問句由程式整句放進項目、改寫的項目拿掉 `t_ask_items`，同一天；回報的出處是這一回合之前的即時狀態時交回 `t_stale_refs`，2026-11-27；停在確認關卡時說明與交回主模型的文字寫出之前做過同樣的動作 `t_guard_previous_domain`，同一天；原話的核對把全形與半形當成一樣、存使用者原本的寫法 `t_quote_width`，同一天；工具表單填「``」當成沒有參數照樣執行 `t_args_backticks_domain`，同一天；交辦帶著限制、選了會改狀態的一步先交回對照 `t_constraint_check`，同一天；回報之前對照交辦的限制 `t_report_constraints`，同一天；ROS 節點的參數與預設值（有骨架的技能 node_params）`t_node_params`，同一天；使用者這一句話裡拒絕過的技能再選、又是要問的寫法時不問、直接記成拒絕（同一回合再交辦也一樣、查詢照常執行、下一句話照常問）`t_denied_again`、派工單的參數解析就錯時確認關卡不問 `t_guard_send_parse_error`，同一天；第一次回報裡還沒查清楚的地方（常數沒寫值、屬性鏈、查不到的那一段、引用的那一行；引用的那一行裡呼叫的屬性鏈不問）由程式寫成問句、照項目分組交回，交回之後的下一次回報再看一次、只問新的（存起傳進來的參數問是誰傳的；同一項的同一種問句不再問；最多兩次、第一次沒寫出問句的不再看），交回之後用到上限或模型沒有回覆時照最後一次回報收尾 `t_gap_questions`，2026-11-28；常數只認程式檔裡的行——收據記的程式行、「## <程式檔>」底下、開頭是程式檔的 路徑:行號，只是提到程式檔的行（規格書的列、存檔開頭的資料）與使用者原始問題裡就有的名稱不問，2026-11-30；項目提到、步驟與回答都沒用過的名稱不再問（第 62 輪拿掉），同一天）、路徑只留原文的名稱（2026-11-24）、主 session 不看領域的名稱（2026-11-24）、技能清單上每個領域的工具與共用的工具都有技能索引的那一行說明、多模態的清單有 image_zoom 與〈做法〉 `t_index_lines`（2026-12-02）、狀態與上限（領域的工具回連不到正在跑的系統時，那個領域這一次交辦拿掉、交回重選、再選擋下、schema 不列、程式要的重選不算上限，別的錯誤照舊 `t_domain_unreachable`，2026-12-01；技能或輪數用到上限、還沒回報過時交回一次請它照做到的回報——這一輪只能回報、照舊核對、不再交回，回覆不能用的照做到的收尾 `t_cap_report`，同一天；模型的硬限制（只有 e4b）——好幾個檔案裡的數量在這一回合第一次動手（主 session 的工具或交辦）之前先問使用者（回「否」那個動作與之後的工具、交辦都不執行、照實說，回「是」執行那個動作、同一回合不再問；Web 同意執行之後的工具也問，2026-12-02 的（H1））、用完技能的上限改成做不完（不請它回報、同一回合不再交辦）、26b 照舊、評測另記 `limit_asks` `t_model_limits`，2026-12-02）、確認關卡、提煉、依報告回答的核對、評測的紀錄；中階與高階的自我測試拿掉）、`edg_selftest` 15 項（只收工具節點；第 1 級修正的新參數整個包在一對引號裡的由程式拿掉引號 `t_fix_unquoted`，2026-11-30）。之前留下來還在用的：CLI 主迴圈的確認關卡（`chat_selftest` 的 `t_cli_guard`）、範本的檢查是每個 import 了 `prompt_files` 的模組各自核對（`integrity`）、真實專案評測的自我測試（`repo_selftest` 15 項：`t_phase_baseline`、`t_layers`；「做」的題目的形狀、前提、計分與可寫的複本 `t_do_tasks`，2026-11-30；邊界評估——題目怎麼給目標、上下文與上限、沒過的類別、保留組只印數字 `t_boundary`，2026-12-01，程式停下來問或用完上限說做不完、主 session 沒拿到回答的算照實說，2026-12-02；分級的題目——四個方向各三級、程式算的難度標記一級比一級高、每一題答得出來、人寫的對錯回覆、「做」改兩個檔的計分、layers 照方向與級數分組 `t_ladder`，跟快照一致 `t_ladder_snapshot`，同一天），完整性檢查也收它答案裡的名稱；收據——`skills/receipt_test.py`（寫收據的腳本都有純函式 `parse_args`、規格的 `narrow`；`listing` 只在五個清單型的技能，2026-11-24）、`chat_selftest` 的 `t_receipts`；技能 133 項（評測設定的可用範圍：本機檔案技能讀、切目錄、寫、本機指令碰不到範圍外 `t_fs_root_limit`、docker_runcmd 用到 ros2 時跟其他 ROS 2 技能一樣載入環境 `t_runcmd_ros_env`，2026-12-03；file_ops set 用在程式檔不改、下一步指向 replace、型別註記不會被改壞 `t_fileops_set_code_file`（2026-11-30）、code_ast_reader `--refs`、view_file `--around`、search_text `--rank`、code_defs、`t_near_paths`、相近的路徑多認三種寫法——名稱含這一段、整個包在 [ ] 裡、萬用字元前面的目錄 `t_near_paths_forms`（2026-11-27）、名稱含這一段只給像程式名稱的字（一般的單字不列）、search_text 被拆開的關鍵字提示整段加引號、相近的路徑照舊帶著 `t_near_paths_plain_word`（2026-11-28）、search_text 標出搜的字只出現在較長名稱裡的行（標題與每個檔案的筆數先寫只算整個名稱是幾筆、再寫另外幾筆與加起來的，收據記 inside_per_file 與 inside_names）`t_search_inside_names`（2026-11-30）、`--include`、`--exclude-dir` 用逗號接在一起的幾種寫法也拆開（有大括號的不拆；search_text、code_defs）`t_globs_comma`（2026-11-30）、`t_search_include_path`；code_defs 的 `--name` 寫成萬用字元時擋下，2026-11-24；code_defs `--has`：名稱或所屬的類別有這個字的定義、只列有符合的檔案 `t_code_defs_has`，2026-11-26）；`extract_selftest` 22 項（工具給的讀法照原文接在重點後面 `t_reading_notes`，2026-12-03；`t_ground_written`：事實的文字寫的行號是檔案的、兩種解讀都對得上時照檔案的行號收，整合的回答認「行號為 N」（2026-11-26）；`t_ground_origins`：照收據核對——檔名只在「## 檔案」那一行、寫的是檔案的行號的事實，照原本的核對對不上才照收據收，原本就收的、寫錯檔名或數值的、兩個檔案都對得上的、沒有收據的不變（2026-11-25）；`t_listing_raw`：程式整理好的清單（規格寫了 listing 的技能，照存檔的收據認）放得進一段時直接給原文、沒有模型呼叫，放不進一段、不是清單型、沒有收據的照舊提煉（2026-11-24）；`t_together`：好幾份加起來放得進一段時合成一段、一個 worker 一起讀，事實附 record、照那一份核對，要比較時只列有差異的（2026-11-24）；`t_merge_lists_all`：分段時交出去的事實由程式列——worker 核對過的全部、同樣的句子只列一次，整合的 schema 沒有事實（2026-11-24）；`t_name_whole`：名稱要整個對上；`t_file_lines`：檔案的行號；`t_sub_guidance`：領域 session 的下一步建議；`t_list_ordinals`：清單的序號不核對）；`chat_selftest` 24 項（`t_reply_cut`：回覆的字串上限；存檔分讀取型與動作型——檔頭的種類、動作一區、清單與讀回的事實 `t_memory_kinds`，主 session 的回覆引用了這一回合之前的即時狀態不交回（問的是現在還是當時由模型看程式寫的事實判斷）`t_memory_reply_no_sendback`，2026-11-27；確認關卡寫出之前做過同樣的動作——同一個技能、同樣的參數 `t_guard_previous`，同一天；工具的參數每一個都只有反引號是沒有參數 `t_args_backticks`，同一天；主對話評測的派工單假工具比照真的腳本（參數錯回腳本的 [ERROR]、--dry-run 回尚未送出）`t_fixture_send_like_script`，同一天）。
