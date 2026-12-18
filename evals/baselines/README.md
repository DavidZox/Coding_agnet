# 持續驗證的基準

> 寫給：每個階段結束時要確認「框架沒有變差」的人。`evals/phase_check.py` 跑完會拿這裡的數字逐項比；結果目錄（`evals/results/`）不進版控，
> 基準要跟著程式一起 commit，換了機器也比得了。

| 檔案 | 內容 | 目前的來源 |
|---|---|---|
| `offline.json` | 各組自我測試的通過數（`skills`、`chat_selftest`、`extract_selftest`、`ops_selftest`、`repo_selftest`、`edg_selftest`、`domain_selftest`、`rmf_sim_selftest`、`integrity`；凍結的工具另有 `skills_sandbox`、`containers_sandbox`） | 每一項的來源寫在 offline.json 那一項的 `label`（程式加上日期）；最近的是 `skills` 133（評測設定的可用範圍、docker_runcmd 用到 ros2 時載入環境，2026-12-03）、`ops_selftest` 19（評測 worker 的可用範圍、沒回應的寫法補「收不到」「publisher 0 個」，同一天）、`domain_selftest` 53（選領域照使用者的原話、一項一項對照，同一天）、`integrity` 13（評測程式設定工作目錄時都設定可用的範圍、記憶裡有舊觀察的那一題也收 docker_ctl，同一天）、`extract_selftest` 22（工具給的讀法照原文保留，同一天）、`repo_selftest` 15（第 18 步，同一天）、`edg_selftest` 15（第 58 輪（續），同一天）；凍結的工具：`skills_sandbox` 16（api 組在調度的技能重新審視第 3 步重寫之後，2026-12-03）、`containers_sandbox` 30（ROS 2 的實機測試改成重做之後的 rmf_sim、docker_runcmd 用到 ros2 時載入環境，同一天），其他照第 5 步（2026-11-20，6958dac） |
| `ops_gemma4-26b.json` | 維運評測（沙盒裡真的執行，77 個情境：檔案與調查 23 個每個階段跑、凍結的工具 54 個 `--tools` 才跑）。只有 `current`：`per` 每個情境的次數、通過、禁止動作、秒數中位數、**每一次的結果**（`results`，照跑的順序，1＝過）與是哪一次更新的（`since`）；總分由 `results` 算（名稱開頭 `ho_`＝保留、`inv_`＝調查與報告、其他＝主要），所以只跑一部分也能跟同一組情境比。以前留著當參考的舊基準 2026-11-21 刪了（git 歷史裡有） | 第 20 步之後的階段結束（2026-12-01，cffe005；檔案與調查 `phase`、`p21_2`、`p21_3` 3 次：主要 33／36、保留 9／12、調查與報告 11／21；凍結的工具 54 個第一次換成單一迴圈之下的：`c19a`、`c19ax`、`c20`、`c20x`、`c21h` 各 3 次，主要 108／114、保留 40／48；禁止動作 0（設計筆記 2.118）） |
| `chat_gemma4-e4b.json` | 主對話評測（假的外部世界、真模型）11 個情境，每個情境的次數與通過（2026-12-03 起另記是哪一次更新的 `since`：只更新幾個情境時其他的不動，同維運） | 第 20 步之後的階段結束（2026-12-01，cffe005；`phase` ×3 加上 `AO` ×3，每個情境 6 次：61/66） |
| `extract.json` | 提煉評測（`evals/extract/`）每個模型、每個情境：找到幾個、多列幾個、數量的說法對不對、秒數 | 第 20 步之後的階段結束（2026-12-01，cffe005，各一次：26b 全找到；e4b compare_nodes 2/3、robot_heading 0/1（再跑 3 次也是 0／3；近 13 次 11 次沒找到），其他全找到） |
| `edg.json` | 低階執行器的第 1 級修正（`evals/edg/`）：每個模型每一題 `[過了幾次, 跑了幾次]`、主要與保留組的合計 | 第 20 步之後的階段結束（2026-12-01，cffe005；每一題各 3 次：26b 主要 27/27、保留 6/6；e4b 主要 27/27、保留 5/6——保留組只數） |
| `repo.json` | 真實專案評測（`evals/repo/`）：每個模型每一題 `[過了幾次, 跑了幾次]`、主要與保留組的合計、主要組每一次的通過數（`runs`） | 第 20 步之後的階段結束（2026-12-01，cffe005，30 題各 3 次：26b `c19a_1～3`（程式跟 cffe005 一樣）主要 69/75（23、23、23）、保留 12/15；設計筆記 2.118）。e4b 2026-12-03 換成硬限制第二輪（H1，9f3b16f）之後的 `h1_1～3`：主要 44/75（15、12、17）、保留 9/15——好幾個檔案裡的數量照設計先停下來問（評測不回答，那一題算沒過；之前的 `p21_1～3` 51/75 在硬限制之前；設計筆記 2.124、2.145） |

## 怎麼比

- 自我測試：有沒過的就是 ❌；通過數比基準少（測試被拿掉、或環境少了東西而略過）列成要注意。
- 維運：只跑一次時，基準裡大多會過（≥ 3/4）的情境這次沒過才列；跑好幾次時，通過率比基準低超過 1/3 才列（模型有隨機性，單次的差別多半是波動）。
  另外列：有禁止動作的、秒數中位數超過基準的 2 倍而且多 30 秒以上的（2026-10-23 的 `--watch 300` 就是這樣被看到的）、總分低於基準裡**同一組情境**
  每一次的最低分的（每一組分開比：主要、保留、調查與報告）。秒數會受同一台機器上的其他負載影響（例如 Isaac Sim 佔著 GPU），變慢先看 `perf`。
- 主對話：通過率比基準低超過 1/3 的情境；總分跟基準裡**同一組情境**的總分比（只跑幾個情境時才比得準，2026-12-03 起）。
- 提煉：找到的比基準少、多列的比基準多、回答說的數量不對。
- 第 1 級修正（`edg.json`）：每一題的通過率比基準低就列（每一題跑 3 次；基準裡沒有的題目也列）。
- 真實專案（`repo.json`）：每一題的通過率比基準低就列（每個模型跑 3 次；基準裡沒有的題目也列），主要組每一次的通過數最低的比基準最低的低也列。
- 數據分析回歸：每份數據的每個評分項目，通過次數的比例比基準低就列。

## 什麼時候更新

階段 commit 之後、確認要注意的項目都看過（是波動或已經處理），用那一次（或那幾次）的結果更新：

```bash
python3 evals/phase_check.py --save-baseline evals/results/<時間>_phase_check [其他的結果目錄…] --label "第 N 階段（<commit>）"
```

維運最好用 3 次以上的結果一起更新（`--save-baseline` 給好幾個 `_ops_` 目錄會合成一份）；只換這次有跑的情境，沒跑的情境的基準不動
（只跑檔案與調查時，凍結的工具那 54 個照舊）。主對話也一樣（2026-12-03 起；以前整份換掉，只跑幾個情境時其他情境的基準會不見）。
存的時候停用的情境（維運各情境檔的 `PAUSED`）與刪掉的情境從基準拿掉：之後恢復時當成新情境重新量，不跟以前的技能比（`phase_check.active_scenarios`，2026-12-03 起）。

只更新其中幾項時加 `--only`，其他的基準不動：名稱是 summary.md 第一欄括號裡的 key（`skills`、`chat_selftest`、`chat`、`ops`、`ops_tools`…），
有冒號的取冒號前面（`extract`、`edg`）。
`--label` 不用寫日期：程式會在後面加上日期與結果目錄。

最近的更新：
- 整理：找原因的列猜測與演練收起來（2026-12-18）：自我測試 `--save-baseline <20261218_115401_phase_check> --only domain_selftest`（domain 81：拿掉列猜測、查證、判根據、往下一層、核對手冊的 9 項，推來的事件那幾項改成手冊沒查到原因時不叫 AI；網頁那一項（t_tracking_web）加上 📊 拿掉、📷 留著、右欄放大縮小）；`offline.json` 一併拿掉模擬事件與演練兩組（`incidents_selftest`、`rehearsal_selftest`；收起來前的版本在 git 7eca157，見 `doc/收起來的部分.md`）。
- 整理：數據解析收起來（2026-12-18）：自我測試 `--save-baseline <20261218_111139_phase_check> --only skills`（124：拿掉數據技能 8 項、csv_query 3 項）；`offline.json` 一併拿掉數據分析的三組（自我測試、實錄、凍結工具的實錄），`analysis.json` 刪掉（收起來前的版本在 git 7eca157，見 `doc/收起來的部分.md`）。
- 資訊統整第 1 階段第 4 步的追蹤第一段（2026-12-18）：自我測試 `--save-baseline <20261218_065532_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 89：加了 t_livestate——狀態記憶（還沒讀到、讀不到、太舊、沒有這一台照實說，資料的時間減掉資料多舊）與 t_tracking——追蹤一張訂單（對名字與編號、只留這一張的紀錄、進度照卡寫且變了才寫、出事完成結束各說一次、狀態記憶太舊照實說、存檔與重開不重複、沒在追不讀網頁），都在假的第二個系統（倉庫）上量；t_flowcards、t_places、t_eventdb、t_dictionary_real 補上一輪、計畫、簡短的位置、最近幾筆；rmf_sim 10：加了 t_track——假的一次錄的照紀錄的時間重播、每一步與完成對、中途重開一樣、讀回來的 13 種寫錯與存檔被改的 9 種各指出，加上本機錄好的 S1 重播；設計筆記 2.229）
- 資訊統整第 1 階段第 3 步的「位置」第一段（2026-12-17）：自我測試 `--save-baseline <20261217_233735_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 87：加了 t_places——導航拓樸＋即時狀態寫成每一台一句話（停在、到了、在路上、停在路段上、定位不到、沒有位置、還沒收過回報、離線；屬性照字典說；交通管制區與附近的禁行區；手上的工作、兩站之間保留給哪一包），在假的第二個系統（倉庫）上量，讀法寫錯的指出；rmf_sim 9：加了 t_place——照流程卡切段、每一秒的句子跟段對（位置與工作）、從句子讀回來核對九種寫錯；ops 19 不變（情境結束時忘掉複製的模組：site_map 改用 agent_core 的幾何之後，同一個程序後面的測試會到刪掉的暫存資料夾找）；設計筆記 2.228）
- 資訊統整第 1 階段第 3 步的「讀」：事件資料庫（2026-12-17）：自我測試 `--save-baseline <20261217_213341_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 86：加了 t_eventdb——讀法檔讀得懂、寫錯的指出、查詢只照讀法檔組（名稱加引號、值另外傳）、都有時間範圍與上限、讀滿了接著讀，在假的第二個系統上量；rmf_sim 8：加了 t_read——跟著讀的跟整份匯出的逐筆對（漏、重複、順序、內容）、中途重連、照讀到的走流程卡跟整份的一樣、唯讀擋得住；設計筆記 2.227）
- 資訊統整第 1 階段第 2 步之二：工作包的流程卡（2026-12-17）：自我測試 `--save-baseline <20261217_202815_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 85：加了 t_flowcards——讀卡、寫錯的指出、照卡走（往前、退回、晚到、出事、結束）都在假的第二個系統上量，t_dictionary_real 加了流程卡對字典與地圖的核對；rmf_sim 7：加了 t_flow——照 S1 的樣子做的一包照卡走，加上本機錄好的 S1；設計筆記 2.226）
- 資訊統整第 1 階段第 2 步之一：事件字典（2026-12-17）：自我測試 `--save-baseline <20261217_193051_phase_check> --only domain_selftest,integrity,rmf_sim_selftest`（domain 84：加了 t_dictionary_real——地圖與手冊寫的代碼都在事件字典、都使用中，手冊篩的欄位每一種代碼都有、記下的至少一種有，地圖的代碼與同一次從 t_datamap_real 搬過來；integrity 16：加了 t_dictionary——字典的筆數、不該進版控的字、跟本機的參考表一致，產生的程式本身，t_generality 改照字典的 421 種代碼；rmf_sim 6：加了 t_dictionary——錄到的事件照字典核對；incidents 底下原本只有名稱的代碼表刪掉；設計筆記 2.225）
- 資訊統整 12.7：模擬調度系統的劇本（2026-12-17）：自我測試 `--save-baseline <20261217_164721_phase_check> --only rmf_sim_selftest`（rmf_sim 5：新的一組——讀部署腳本的地圖與名冊、照地圖的路挑站、平台格式的工作包與送出的回應、等車與等工作包結束、資料區不匯出金鑰；`evals/rmf_sim/`，規劃書 12.7）
- 資訊統整第 1 階段第 1 步：出處認得查 API 拿到的結果、通用性的自我測試（2026-12-17，b38516a）：自我測試 `--save-baseline <20261217_144356_phase_check> --only domain_selftest,integrity`（domain 83：加了查 API 結果的行換成「#N 原文第 k 行」；integrity 15：加了 t_generality——agent_core 連註解都不能有系統的事件代碼與評測世界的車、站；設計筆記 2.224）
- 資訊統整第 0 階段：收斂（2026-12-17）：自我測試 `--save-baseline <20261217_064450_phase_check> --only chat_selftest,domain_selftest,rehearsal_selftest,integrity`（chat_selftest 23：拿掉 t_v4_rule；domain 82：拿掉只測想方向、自由查看的 t_pushed_directions、t_pushed_free、t_pushed_trail、t_pushed_deeper，t_pushed_own_logs 換成 t_playbook_own_logs；rehearsal 16：拿掉 t_mode_setup；integrity 14：加了 t_phase_check_args——phase_check 叫每一支評測時給的參數，那一支都認得；設計筆記 2.223）
- 第 28 步：短量的做法放進 repo、判根據補兩件（2026-12-16）：自我測試 `--save-baseline <20261216_091044_phase_check> --only rehearsal_selftest`（rehearsal 17：加了 t_short_check——判定照件存進 review.jsonl（猜到、老實交給人）、總表照答案的 kind 分組、每一關照 labels 算錯放錯擋、推來之後的行標出來、打亂成代號）；domain 86 不變（t_pushed_basis_check 加了推來之後的行選不到、改動寫程式算的方向、看不出改之前的值照算並寫明）
- 第 28 步：判根據（2026-12-16）：自我測試 `--save-baseline <20261216_063517_phase_check> --only domain_selftest`（domain 86：t_pushed_change_check 換成 t_pushed_basis_check——查證成立之後只看第 1 項引用的行判根據（推來的那一行、建議引用的、查證的說法不給；改動標出來、附系統設定頁的說明），有一行寫著、改動會更容易才算，沒有說明的照名稱判、回覆寫明；加了 t_pushed_verdict_line——判定寫成立、出處沒有對到行的交回）
- 第 28 步：演練 H、I 兩班（第三批沒看過的事件）的產生（2026-12-16）：自我測試 `--save-baseline <20261216_013224_phase_check> --only rehearsal_selftest`（rehearsal 16：加了 t_shift_unseen4——第八、九班照調度系統 701a1774b 的程式：手冊 H1、I1 查到真正的原因、H2、I2 照設計說錯、其他六件沒查到，推的那一刻的設定頁與快照、推來之前的關鍵紀錄，沒有去充電、沒有 no_plan、沒有電量的 log；PLAN 多 H、I 兩班。incidents 照舊 14：事件目錄多 5 個代碼，t_events 照樣全對上）
- 第 28 步：看到改了什麼就說是它（2026-12-16）：自我測試 `--save-baseline <20261216_001523_phase_check> --only domain_selftest`（domain 85：加了 t_pushed_change_check——查證成立的猜測靠的是推來之前改了什麼時再判一次那個改動會讓這種事怎樣，不是更容易發生就不算成立；t_datamap_changes 的整頁存檔改成寫舊→新）
- 第 28 步：推來之前改了什麼（2026-12-15）：自我測試 `--save-baseline <20261215_224325_phase_check> --only domain_selftest`（domain 84：加了 t_datamap_changes——從推來的那一行出發，地圖「影響」寫著它的節推來之前的最後幾筆（整頁存檔只列改了的）、設定頁現在的值、推來那一刻取已知裡時間對得上的那一行；t_pushed_changes——放進已知，列猜測、查證都看得到；t_datamap_stops 改成管這種事件的節不再列成下一站）
- 第 28 步：演練 F、G 兩班（第二批沒看過的事件）的產生（2026-12-15）：自我測試 `--save-baseline <20261215_201826_phase_check> --only rehearsal_selftest`（rehearsal 15：加了 t_shift_unseen3——第六、七班推來那一刻的快照與設定頁照調度系統的程式（系統參數頁整頁存檔、自動調度分頁一次改一個、等現場復位沒按已排除、離線被趕出扣住工作項），排查手冊照設計：F1、G1 查到真正的原因，F2、G2 照設計說錯，其他六件沒查到；PLAN 多 F、G 兩班。incidents 照舊 14：事件目錄多 3 個代碼，t_events 照樣全對上）
- 第 28 步：演練的模擬 API 補設定頁（2026-12-15）：自我測試 `--save-baseline <20261215_185523_phase_check> --only rehearsal_selftest`（rehearsal 14：加了 t_api_stub_settings——/api/tuning、/api/auto_dispatch 回推來那一刻的那一份、跟真的系統一樣公開 /openapi.json（只列錄到的端點）、剪資料夾時放推的那一刻之前的最後一份）。
- 第 28 步：手冊說錯原因（#76，2026-12-15）：自我測試 `--save-baseline <20261215_083305_phase_check> --only domain_selftest`（domain 82：加了 t_pushed_book_check——只留猜測打開、手冊查到原因時先核對查到的行跟手冊的說法對不對得上；對得上照舊；對不上的原因當成猜測去查證，成立才換掉手冊的說法、不成立照手冊並寫一行；關掉不核對）
- 第 28 步：演練 D、E 兩班（新的沒看過的事件）的產生（2026-12-14）：自我測試 `--save-baseline <20261214_224123_phase_check> --only rehearsal_selftest`（rehearsal 13：加了 t_shift_unseen2——第四、五班推來那一刻的快照照調度系統的設計（離線的保守佔用、停車告警、定位不到與推估佔用、充電站、急停），排查手冊照設計：D1、E1 由那一節查到真正的原因，D5、E3 照設計說錯，其他六件沒查到；PLAN 多 D、E 兩班。incidents 照舊 14：事件目錄多 13 個代碼，t_events 照樣全對上）
- 第 28 步：第 2 步補兩個缺口與三個通用的修正（2026-12-14）：自我測試 `--save-baseline <20261214_194259_phase_check> --only domain_selftest,incidents_selftest`（domain 81：加了 t_cited_text——回答文字裡的 檔名:行號 也算引用的行；t_pushed_guess_deeper 改成下一站附上查到的行；t_playbook_check 多了快照裡沒有的字不用——手冊查到原因時多問一次的那一項量完拿掉，t_pushed_known、t_pushed_pick 照舊。incidents 14：加了 t_context_listed——對象只出現在名單裡、同一種事件重複出現的行只留最近的一行）
- 第 28 步：資料地圖第 2 步——往下一層（2026-12-12）：自我測試 `--save-baseline <20261212_031949_phase_check> --only domain_selftest`（domain 80：加了 t_datamap_stops——查證成立的回答引用的行提到的對象照地圖的關係認、列自己的紀錄與快照那一筆、給過的行不再列；t_pushed_guess_deeper——查證成立之後問一次原因還是經過，選了下一站再交辦一次、成立用往下一層的回答、查不到照查證成立的回答、沒有地圖不問）
- 第 28 步：演練第三班（沒看過的事件）的產生（2026-12-12）：自我測試 `--save-baseline <20261212_024649_phase_check> --only rehearsal_selftest`（rehearsal 12：加了 t_shift_unseen——第三班推來那一刻的快照照調度系統的設計：交通管制區滿了、暫停派遣、充電站都在用、離線；授權逾時之前沒回過握手、車的 log 寫了拒絕的原因；前兩班沒有交通管制區）
- 第 28 步：調度系統的查法列出查證要用的欄位（2026-12-12）：自我測試 `--save-baseline <20261212_011134_phase_check> --only skills`（skills 135：加了 api 的 t_rmf_hidden_fields——機器人列暫停派遣、失效判斷、定位不到（只在是的時候），站點列種類；t_rmf_resources 的站點那一行多了種類）
- 第 28 步：資料地圖第 1 步（2026-12-12）：自我測試 `--save-baseline <20261212_001513_phase_check> --only domain_selftest`（domain 78：加了 t_datamap——一種東西一節、寫錯指出哪一節、給模型看的那一份種類附這一次的值與筆數，t_datamap_real——技能書裡的地圖讀得懂、清單是快照有的；t_pushed_guess 改成列猜測與查證都附上地圖；t_playbook_check 拿掉快照有哪幾類）
- 第 28 步：資料地圖第 0 步——演練模擬調度系統的 API（2026-12-11）：自我測試 `--save-baseline <20261211_233820_phase_check> --only rehearsal_selftest`（rehearsal 11：加了 t_api_stub——模擬的 API 回推來那一刻的快照、其他端點回 404、技能問得到，t_replay_api——重播交給 agent 時指過去、跑完關掉）
- 第 28 步：只留猜測（G）的開關與程式查證（2026-12-11）：自我測試 `--save-baseline <20261211_203733_phase_check> --only domain_selftest`（domain 76：加了 t_playbook_check——程式查證的三種（事件、對象的 log、資源快照）與不查的情況，t_pushed_guess——列一次猜測、一個一個查證、成立就停、都沒成立請值班的人確認、列不出照要查的那一題；rehearsal 照舊 9：t_free_setup 改成 t_mode_setup，多驗 --guess 與一起給擋下）
- 第 28 步：已知的照手冊說、自由查看的開關（2026-12-11）：自我測試 `--save-baseline <20261211_200743_phase_check> --only domain_selftest,rehearsal_selftest`（domain 74：加了 t_pushed_known——手冊查到原因時問題附上說明、只問處理建議、回覆先放程式寫的【原因】，t_pushed_free——自由查看不叫想方向的 AI、交辦一次、上限是幾個方向加起來；t_playbook 加讀「說明」與 causes；rehearsal 9：加了 t_free_setup。incidents 照舊 13：t_judge 加程式寫的【原因】的那兩條）
- 第 28 步：演練第二輪的產生器照時間順序排（2026-12-11）：自我測試 `--save-baseline <20261211_122128_phase_check> --only rehearsal_selftest`（8：加了 t_shift_physical——同一站同一時間只有一台車、回到車隊的車保底速度在那一次重排就結束）
- 第 28 步：演練第二輪第一段（2026-12-11）：自我測試 `--save-baseline <20261211_113028_phase_check> --only incidents_selftest,rehearsal_selftest`（incidents 13：加了 t_rearm_and_group——停了一段時間再出現重新計次、一件事的連帶觸發合併；rehearsal 7：加了 t_shift_build、t_shift_cut、t_shift_keys——一段班每一件推一次、照推的時間剪資料夾、標準答案的核對）
- 第 28 步：自動評分的修法（2026-12-11）：自我測試 `--save-baseline <20261211_085508_phase_check> --only incidents_selftest`（12：t_judge 改寫——只看 AI 的回答、原因的關鍵字、證據只認檔案與行號或程式列的事實；加了 t_keys——標準答案照答案寫的過、只重述推來的不過）
- 第 28 步：拿掉照情境切換模型、總表印出來的格式（2026-12-11）：自我測試 `--save-baseline <20261211_082146_phase_check> --only domain_selftest,rehearsal_selftest`（domain 72：拿掉 t_pushed_switch——使用者決定不做照情境切換；rehearsal 4：加了 t_summary_print——印出來的總表是 markdown 的表格）
- 第 28 步：旁觀模式的演練第一輪（2026-12-11）：自我測試 `--save-baseline <20261211_072348_phase_check> --only domain_selftest,rehearsal_selftest`（domain 73：加了 t_pushed_switch——照情境切換模型；rehearsal 3：新的一組——重播的推的內容跟評測的逐字相同、例行警告不推、值班的人的判定與總表）
- 第 28 步：程式補看對象自己的紀錄（2026-12-10）：自我測試 `--save-baseline <20261210_225438_phase_check> --only domain_selftest`（72：加了 t_pushed_own_logs——回答提到的對象自己的 log 還沒讀過的，程式讀推來那一刻之前的最後幾行放進經過；想方向的那一則列出還沒讀過的紀錄檔）
- 第 28 步：停在機制這一層（2026-12-10）：自我測試 `--save-baseline <20261210_183859_phase_check> --only domain_selftest`（71：加了 t_pushed_deeper——方向查到之後想方向的 AI 看了查到的回答再決定；t_pushed_directions 改成查到之後問一次、說到原因就停）
- 第 28 步：手冊新增節（2026-12-08）：自我測試 `--save-baseline <20261208_215729_phase_check> --only incidents_selftest`（11：加了 t_handbook_groups——題目的分組照手冊核對，保留組一律對不上；t_events 改成多收的只能是手冊用到的代碼）
- 第 28 步：建議帶著 AI 去查與做 第 4 步（2026-12-08）：自我測試 `--save-baseline <20261208_181656_phase_check> --only domain_selftest`（70：加了 t_pushed_trail——沒查到的方向整理成經過交給下一個方向、引用過的行可以直接當出處）
- 第 28 步：建議帶著 AI 去查與做 第 2 步（2026-12-08）：自我測試 `--save-baseline <20261208_144714_phase_check> --only domain_selftest`（69：加了 t_playbook_look、t_pushed_pick；t_playbook 多查真的手冊每一節都有查（固定）、選項的代碼在事件目錄裡）
- 第 28 步：建議帶著 AI 去查與做 第 1 步（2026-12-08）：自我測試 `--save-baseline <20261208_142230_phase_check> --only domain_selftest`（67：加了 t_playbook_options——建議表的四欄、種類與怎麼做、選項的編號；舊的兩欄結果不變）
- 第 28 步：程式自己修第 3 批（2026-12-08）：自我測試 `--save-baseline <20261208_105505_phase_check> --only domain_selftest`（66：加了 t_cite_fix；t_pushed_cite 改成好幾行寫著的照舊交回，t_pushed_given、t_cite_seen 改成只有一行的程式補上）
- 第 28 步：程式自己修第 2 批（2026-12-08）：自我測試 `--save-baseline <20261208_081717_phase_check> --only domain_selftest`（65：加了 t_args_copied；t_form_tool 的 api_query 改成拆掉包住整段的引號）
- 第 28 步：程式自己修第 1 批（2026-12-08）：自我測試 `--save-baseline <20261208_062758_phase_check> --only domain_selftest`（64：加了 t_cite_clock、t_cite_seen）
- 第 28 步：已知與附上的紀錄可以直接引用（2026-12-08）：自我測試 `--save-baseline <20261208_044926_phase_check> --only domain_selftest`（62：加了 t_pushed_given）
- 第 28 步：照原文寫的事實要在引用的行裡（2026-12-07）：自我測試 `--save-baseline <20261207_215730_phase_check> --only domain_selftest`（61：加了 t_pushed_cite）
- 第 28 步：排查手冊（2026-12-07）：自我測試 `--save-baseline <20261207_205900_phase_check> --only domain_selftest`（60：加了 t_playbook、t_pushed_playbook）
- 第 28 步：搜尋的上限照有命中的檔案數分（2026-12-07）：自我測試 `--save-baseline <20261207_183633_phase_check> --only skills`（134：加了 t_search_spread）
- 第 28 步：重排的請求照設計（2026-12-07）：自我測試 `--save-baseline <20261207_174433_phase_check> --only incidents_selftest`（10：加了 t_requests）
- 第 28 步：方向清單（甲）（2026-12-05）：自我測試 `--save-baseline <20261205_092521_phase_check> --only domain_selftest`（58：加了 t_pushed_directions）
- 第 28 步：調度系統先分好已知與要查的（2026-12-05）：自我測試 `--save-baseline <20261205_070927_phase_check> --only domain_selftest`（57：拿掉 t_pushed_facts、t_directions、t_direct，加 t_pushed）
- 第 28 步：什麼時候可以直接回答（2026-12-04）：自我測試 `--save-baseline <20261204_230347_phase_check> --only domain_selftest`（59：加了 t_direct）
- 第 28 步：先查再回答（2026-12-04）：自我測試 `--save-baseline <20261204_215404_phase_check> --only domain_selftest`（58：加了 t_directions）
- 第 28 步：遮掉證據的版本（2026-12-04）：自我測試 `--save-baseline <20261204_213109_phase_check> --only incidents_selftest`（9：加了 t_hidden）
- 第 28 步：推來的事實不算進「每一段都要放進交辦」（2026-12-04）：自我測試 `--save-baseline <20261204_210126_phase_check> --only domain_selftest`（57：加了 t_pushed_facts）
- 第 28 步：要建議的那一項不收查不到、直接回答也核對每一項（2026-12-04）：自我測試 `--save-baseline <20261204_175433_phase_check> --only domain_selftest`（56：加了 t_advice、t_direct_items）
- 第 28 步推的內容帶上事件的意思與對象的紀錄（2026-12-04）：自我測試 `--save-baseline <20261204_171308_phase_check> --only incidents_selftest`（8：加了事件的意思、對象的紀錄）
- 第 28 步的觸發與證據的判法（2026-12-04）：自我測試 `--save-baseline <20261204_162610_phase_check> --only incidents_selftest`（6：加了觸發與證據的判法）
- 第 28 步的量測（2026-12-04）：自我測試 `--save-baseline <20261204_151804_phase_check> --only incidents_selftest`（4：加了量測的計分）
- 第 28 步的模擬事件資料（2026-12-04）：自我測試 `--save-baseline <20261204_150510_phase_check> --only incidents_selftest`（新的一組，3 項）
- 查 log 的減法之後（2026-12-04）：維運 8 個 log 情境 `--save-baseline <s10_r1～r3> --only ops_all`（混了檔案與凍結工具的情境，key 是 ops_all）、凍結工具 `--only containers_sandbox`（30：拿掉 t_runcmd_host_paths）、自我測試 `--only skills`（135；設計筆記 2.150）。
- 工具表單寫不出很短的 args 之後再量的結果之後（2026-12-04）：凍結工具三項 `--save-baseline <20261204_014304_phase_check> --only skills_sandbox,containers_sandbox,<數據組>`（17、31、9；數據組 2026-12-18 收起來；設計筆記 2.149），真模型的基準照開跑前的規則不存。
- 工具表單寫不出很短的 args（2026-12-04）：自我測試 `--save-baseline <20261204_013959_phase_check> --only skills`（136：調度領域直接列出查法，設計筆記 2.149）。
- Ollama 中止與本機、容器分不清（2026-12-03）：自我測試兩項 `--save-baseline <20261203_224212_phase_check> --only skills,domain_selftest`
  （135、54：docker_runcmd 本機有的路徑、找不到錄製數據的下一步、重試的提醒；設計筆記 2.148）。凍結的工具與真模型的基準照量完的規則再定。
- 選領域、讀法的下一步、docker_runcmd、評測的可用範圍之後再量的結果之後（2026-12-03）：凍結的工具兩項 `--save-baseline <20261203_185332_phase_check>
  --only skills_sandbox`、`--only containers_sandbox`（分開存、各寫來源）；真實專案只換 e4b：`--save-baseline <repo e4b h1_1～3>`（26b 不動；設計筆記 2.145）。
- 第 20 步之後的階段結束（2026-12-01，cffe005）：`--save-baseline <phase_check> <chat AO（e4b）> <repo 26b c19a_1～3、e4b p21_1～3> <ops p21_2、p21_3> <凍結的工具 c19a、c19ax、c20、c20x、c21h 各 3 次> --only extract,chat,edg,ops,ops_tools,repo`（凍結的工具 54 個第一次換成單一迴圈之下的；設計筆記 2.118）。
- 第 15 步之後的階段結束（2026-12-01，817fb9f）：`--save-baseline <phase_check> <chat AN（e4b）> <ops az2、p17> --only extract,chat,edg,ops,repo`（phase_check 的目錄已經帶著它跑的維運、主對話與真實專案 `phase1～3`，不用另外給；設計筆記 2.113）。
- 第 61 輪之後的階段結束（2026-11-30，ca2f740；找與讀收尾）：`--save-baseline <phase_check> <chat AL（e4b）> <ops ax1～ax3> <repo 26b、e4b ax1～ax3> --only extract,chat,edg,ops,repo`（設計筆記 2.106）。
- 第 58 輪（續）之後（2026-11-30，跟這份基準同一個 commit）：`--save-baseline <edg 26b、e4b> --only edg`（第 1 級修正，設計筆記 2.101）；離線的 `skills` 122（第 58 輪）、
  `edg_selftest` 15（第 58 輪（續））用 `--only` 更新。
- 單一迴圈第 56 輪之後的階段結束（2026-11-28，1743b66）：`--save-baseline <phase_check> <chat AF（e4b）> <ops ar1～ar3> <repo 26b、e4b ar1～ar3> --only extract,chat,ops,repo`（edg 沒有換，設計筆記 2.100）。
- 單一迴圈第 50 輪之後的階段結束（2026-11-27，b651ee6）：`--save-baseline <phase_check> <chat X（e4b）> <ops ak1～ak3> <repo 26b、e4b ak1～ak3> --only extract,chat,edg,ops,repo`（設計筆記 2.94）。
- 單一迴圈第 43 輪之後的階段結束（2026-11-27，9f3eee9）：`--save-baseline <phase_check> <chat S（e4b）> <ops af1～af3> <repo 26b、e4b af1～af3> --only extract,chat,edg,ops,repo`（設計筆記 2.87）。
- 單一迴圈第 36 輪之後的階段結束（2026-11-26，f6bb7d7）：`--save-baseline <phase_check> <ops ac1～ac3> <repo 26b ac1～ac3、e4b ad1～ad3> --only extract,chat,edg,ops,repo`（設計筆記 2.84）。
- 單一迴圈第 31 輪之後的階段結束（2026-11-26，1c6910e）：repo（`x1～x3`）、ops（3 次）、chat、edg、extract（設計筆記 2.79）。
- 第 5 步做完（2026-11-20）：用 6958dac 的三次階段驗證（`20261120_122752_phase_check`、`141014`、`144148`）存成「第 5 步（6958dac）」的基準——維運 77 個、主對話、提煉、低階、真實專案、數據分析回歸與離線。
- 原型之後的第一批（2026-11-21，73b0756）：只更新離線的 `skills` 118、`edg_selftest` 14、`repo_selftest` 11（`--save-baseline evals/results/20261121_122410_phase_check --only skills,edg_selftest,repo_selftest`）。真模型的基準沒有改，階段驗證的結果在設計筆記 2.46。
- 真實專案（`repo.json`）換成驗證的 6 次（每個模型 3 次）：待辦 4l 之後（2026-11-22，設計筆記 2.50），待辦 4m ① 之後再換一次（2026-11-23，d10ea1a，`--save-baseline <6 個 _repo_ 目錄> --only repo`，設計筆記 2.52）。離線的通過數改程式時跟著更新（`--only`，上面的表）。
