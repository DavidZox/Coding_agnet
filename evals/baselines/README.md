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
- 健康檢查最小的一步（2026-12-31，第一百二十四次之十七）：自我測試 `--save-baseline <20261231_133902_phase_check> --only skills,chat_selftest`（技能 146 → 147：加了 t_health_view——健康檢查的查法照真的格式列、照壞、注意、不知道、好的次數排、怎麼處理只寫壞與注意、問一台車只列那一台；主對話 37 → 38：加了 t_eval_web_world——評測世界的網頁照真的：查法清單、要人處理的、三種最近的事件跟事件資料庫一樣、健康檢查、沒有的路由回 404、網頁連不到照真的說、--watch 讀一次；兩題在舊的程式上都不過；設計筆記 2.327）
- 3b-2 拿掉、留下評測世界的假事件寫法（2026-12-30，第一百二十四次之十五）：自我測試 `--save-baseline <20261230_221255_phase_check> --only chat_selftest`（主對話 36 → 37：加了 t_eval_event_rows——評測世界的假事件每一筆有記的程式與原文，原文是代碼後面照真的順序接 key=value、跟欄位對得上；舊的評測世界沒有原文，這一題不過）
- 遮名稱與位址的打包（2026-12-30，第一百二十四次之十四）：自我測試 `--save-baseline <20261230_215357_phase_check> --only host_selftest`（換主機的檢查 10 → 13：加了 t_pack_masks——假的紀錄資料夾 24 個原名與位址一個都不留（\u 碼還原了也找）、代號整包一樣、本機的位址與編號不換、JSON 照樣讀得懂、說明不寫原名、原來的不改；t_pack_again——第二包沿用對照表、換完還找得到的檔不放進遮好的、字表寫「不遮」的不換；t_pack_command——沒給資料夾、資料夾不在、打包出來的不再打包各回對的結束碼，印的只有數量與路徑，中途出錯只印錯的種類、遮好的那一份刪掉）。
- 排查手冊改用技能讀事件紀錄（2026-12-30，第一百二十四次之十三）：自我測試 `--save-baseline <20261230_183903_phase_check> --only skills`（技能 140 → 146：加了 event_log 一組六題——參數、服務、讀不到事件資料庫、換成假的讀法的輸出與收據、技能檔不在 AI 的清單上、真的資料庫（`t_real_db`：臨時的 Postgres，同一批紀錄假的讀法跟真的查詢挑的一樣；這台沒有 docker 或 postgres:17 時算略過）；交辦與領域 session 照新的讀法改寫，題數 101 不變）。
- 事件資料庫的設定（2026-12-30，第一百二十四次之十二）：自我測試 `--save-baseline <20261230_172434_phase_check> --only host_selftest`（換主機的檢查 6 → 10：加了 t_setup_parts——密碼的雜湊照 RFC 7677 的例子、建帳號的 SQL、兩個連線檔只換同一段同一行、只有自己讀得到；t_setup_flow——新帳號、已經有的帳號、埠沒有對外時用容器的位址，打「對」之後建好、寫好、再檢查一次；t_setup_stops——查得出的問題（沒有群組、帳號是管理者、名字不對、密碼對不上、沒打「對」…）先停、什麼都不改；t_setup_command——沒有資料庫的容器時照實說、專案的讀法檔都有唯讀帳號的寫法；t_one_broken 的修法多一句 --setup-db；設計筆記 2.322）
- 標準框架第 3a 步＋修法 A＋技能的執行不給修正的模型（2026-12-30，第一百二十四次～之六）：自我測試 `--save-baseline <20261230_141714_phase_check> --only domain_selftest,edg_selftest`（交辦與領域 session 99 → 101：加了 t_dispatch_skill_files——調度系統的 5 支是技能檔、從資料拿的清單與說明、服務由程式補、從清單挑的不用抄原文而對象照舊要抄，與參數錯不叫修正、錯誤原文交回；t_param_types 多從資料拿清單的兩種寫法與沒抄原文的選項；低階執行器 16 → 17：沒有修正的模型時沒有第 1 級、原因不多一句；主對話的 t_eval_dispatch_world 多查假工具交的收據，題數不變；設計筆記 2.321）。真模型的基準等階段結束再更新
- 標準框架第 2 步＋提案 C（2026-12-29，第一百二十一～一百二十三次）：自我測試 `--save-baseline <20261229_233131_phase_check> --only domain_selftest`（交辦與領域 session 97 → 99：加了 t_skill_files——自己帶腳本的技能檔只由 skill_spec 找、清單只列一行、看檔案讀多少由程式決定；t_on_disk——要讀的那一份與它的行號在工作目錄裡找得到就不照原文核對，最後幾行、要搜的範圍、找不到的、工作目錄外與工作目錄本身照舊；t_tool_flow、t_tool_records 改成技能檔的那一步，題數不變；設計筆記 2.319、2.320）。真模型的基準等階段結束再更新
- 標準框架第 1 步後半（2026-12-29，第一百一十九次）：自我測試 `--save-baseline <20261229_154420_phase_check> --only skills`（技能 137 → 140：加了 t_receipts_fake_docker——錄下的沙盒回答重播 14 個容器與 ROS 2 技能的 55 種情況、收據跟錄的時候真的一樣，有結果的再試逾時與主機沒有 docker；t_csv_timeout_receipt——csv_query 逾時記成 timeout；整套跑完的收據核對——收據跟規格一致、寫收據的腳本每一支都收到過成功與失敗的收據；設計筆記 2.318）；凍結的工具 `--save-baseline <20261229_155217_phase_check> --only containers_sandbox`（容器接開發用沙盒 31 → 33：同一組多了重播那一題與整套跑完的收據核對）、`--save-baseline <20261229_155925_phase_check> --only skills_sandbox`（API 接維運沙盒 18 → 20：12-18 之後加的 t_package_names 與整套跑完的收據核對；t_sandbox_resources 的期望改成 12-23 讀法檔的欄名）
- 標準框架第 1 步前半（2026-12-29，第一百一十八次之二）：自我測試 `--save-baseline <20261229_130513_phase_check> --only domain_selftest,edg_selftest`（交辦與領域 session 94 → 97：加了 t_composite_guard——骨架裡會改東西的一步停下來問人、答了從那一步接著跑，t_param_types——參數的四種新種類與程式補的值，t_handbook_open——手冊只有自己查的節時不叫 AI 挑、「提示」；低階執行器 15 → 16：加了 t_non_script_nodes——沒有腳本的技能當一步；主對話的 t_direct 多「/」叫有骨架的技能先問，題數不變）。舊的三份小考在新、舊程式送給 AI 的字一樣（只差工具的輸出），真模型的基準不更新
- 網頁的狀態列（2026-12-29，第一百一十五次）：自我測試 `--save-baseline <20261229_103714_phase_check> --only chat_selftest`（主對話 35 → 36：加了 t_status_strip——輸入框上面的狀態列，數字照伺服器、超過才換顏色並寫字、收起來記在瀏覽器、點上下文看細項、左邊沒有「系統資訊」）
- 用說的設定期檢查與追蹤一個入口（2026-12-27，第一百次）：自我測試 `--save-baseline <20261227_141123_phase_check> --only domain_selftest,rmf_sim_selftest`
  （交辦與領域 92 → 93：加了 t_checks_said——用說的設：哪一個、數字只由程式取，程式先對、按「對」才存、存的跟用點的一樣，記了某一種事件；模擬調度系統 19 → 20：加了 t_checks_said_real——照錄好的真的代碼，說的跟點的說一樣的話；設計筆記 2.305）。
- 關掉的領域由程式擋（2026-12-24，第七十六次，待辦 #158）：自我測試 `--save-baseline <20261224_200834_phase_check> --only chat_selftest`
  （主對話 32 → 33：加了 t_eval_off——只開幾個領域時對話評測照開著的判：該交給的都關著要回「沒有啟用」、一部分關著只看開著的那一半並要寫明另一半沒查、全部打開照舊；設計筆記 2.285）。
- 第一段的準備（2026-12-24，第六十七～七十四次，待辦 #147、#153 與原始文本的分頁）：自我測試 `--save-baseline <20261224_121435_phase_check> --only chat_selftest,gate_selftest,host_selftest`
  （換主機的檢查 6 項第一次有基準：全部好、一次壞一樣只有那一行沒好且附怎麼修、連不到的最多等幾秒、只建紀錄的資料夾、套件沒裝照樣跑完、指令的結束碼；
  主對話 31 → 32：加了 t_texts_page——「原始文本」那一頁照資料夾自己列、照模組分、只給清單上的檔案；第一關 25 → 26：加了 t_domains_on——預設只開 `skills_system/DOMAIN.md`
  〈預設啟用〉寫的領域、關掉的在清單上併成一行、挑了它程式直接回「沒有啟用」、網頁的設定存了馬上生效）。第一關、交辦與領域 session 的自我測試開頭設 `AGENT_DOMAINS_ON=all`，項數不變。
  真模型的基準沒動：沒設這個環境變數時評測全部打開（跟基準同一個條件）；只開調度系統的量法等使用者定（框架討論紀錄〈先打通〉第 4 條）。設計筆記 2.280～2.282。
- 檔案放哪（2026-12-24，第六十八次，待辦 #151）：自我測試 `--save-baseline <20261224_102508_phase_check> --only integrity`（完整性 20 → 21：加了 t_logs_path——harness 的紀錄資料夾的名字只寫在
  `agent_core/common/settings.py`，程式把它當路徑的一段、字串裡寫 `logs/` 的擋下；舊的程式掃到 36 處）。第一關的自我測試多核對「找每個領域那一份的不看主 session 的資料夾」、
  技能書資料夾的檢查多一種放錯的，都寫在原本的項目裡，項數不變。只搬位置、行為不變；模型看得到的字逐字一樣，真模型的基準沒動；設計筆記 2.279。
- 一個模組一個資料夾（2026-12-24，第六十六次）：自我測試 `--save-baseline <20261224_090724_phase_check> --only integrity`（完整性 19 → 20：加了 t_modules——agent_core 的程式都在九個模組的資料夾裡（最外層只有 `__init__.py`）、
  每個資料夾的 `__init__.py` 開頭寫「<模組>（像機器人的<對應的>）：<做什麼>」（簡報照它畫）、資料夾裡不再分資料夾；放錯的四種擋得下）。只搬位置、行為不變，其他各組的項數不變（三份測試照新的位置改了路徑）。
  模型看到的字只有待辦 #156 那幾處刻意沒動，真模型的基準沒動；設計筆記 2.278。
- 網頁改成調度系統的樣子、模型與參數各一頁（2026-12-23，第六十三次）：自我測試 `--save-baseline <20261223_212827_phase_check> --only chat_selftest`（主對話 30 → 31：t_model_settings 換成 t_settings——改過的設定只存一個檔、不合的不存；加了 t_settings_page——真的伺服器重新啟動、別的網站的頁面不收、Chrome 真的按）。給 AI 看的字沒有動，真模型的基準不更新；真的網頁走一輪見 `evals/rmf_sim/page_live.py`。
- 錨點、請它記住的事、第一關只給有關的挑（2026-12-24，第六十四次）：自我測試 `--save-baseline <20261224_061624_phase_check> --only skills,gate_selftest,domain_selftest`（第一關 22 → 25：加了 t_memory——請它記住、拿掉、AI 說記下了就真的記，t_press_all——每一種會列按鈕的情形、每一顆都按一遍，t_local——全新的一份用過之後存在哪；
  領域 session 97 → 98：加了 t_task_as_command——做到一半才想交辦、寫成了技能；技能 139 → 137：AI 自己寫記憶的那個技能拿掉了，它的兩項測試跟著拿掉）。真模型的基準沒動；這一次量的在設計筆記 2.272 與框架討論紀錄〈錨點〉。
- 網頁的「⏹ 中止」（2026-12-23，第六十二次）：自我測試 `--save-baseline <20261223_194120_phase_check> --only gate_selftest`（第一關 21 → 22：加了 t_stop——AI 正在寫的馬上停、技能跑完才停、停了接著問、Chrome 真的按）。真模型的基準沒動：評測不走這一條路（沒有登記中止）。
- 每個領域都有名單、調度系統手冊第二部分（2026-12-23，第六十二次）：自我測試 `--save-baseline <20261223_175803_phase_check> --only gate_selftest,domain_selftest`（第一關 19 → 21：加了 t_lister——容器、檔案的名單是現成的唯讀技能，t_handbook_turn——照手冊「人問的事」做的整條路；
  領域 95 → 97：加了 t_handbook_asks——手冊第二部分的讀法、寫錯的指出來，t_handbook_book——挑一節、照做、回答與核對，假的第二個系統照樣能用）。真模型的基準沒動：在複本照框架討論紀錄〈…開始做（第六十二次）〉的規則量過（設計筆記 2.266、2.267）。
- 〈再確認〉的補法（2026-12-23，第五十七～六十次）：自我測試 `--save-baseline <20261223_075904_phase_check> --only domain_selftest`（領域 94 → 95：加了 t_other_source——一句話說到兩個地方的東西，回答說到另一個領域的東西、出處卻都是查名字那個領域的，交回改一次；流程卡的意思、進度先說現在、還要多久、字的意思、再問一次填名稱、站點清單先寫車補進原來的那幾項，數量不變）。
  真模型的基準沒動：在複本照框架討論紀錄〈再確認〉最後的規則量過（設計筆記 2.262、2.263）。第一關這套題的工作目錄從這一次起寫死（`WORK_DIRS`），以前的數字用暫存資料夾的亂數名字，差幾次不算數。
- 剛問過又問與換名字（2026-12-23，第六十一次）：自我測試 `--save-baseline <20261223_093832_phase_check> --only chat_selftest,gate_selftest`（主對話 29 → 30：加了 t_eval_again——`--suite again` 的世界與判法；第一關 18 → 19：加了 t_back——回顧還是往下、哪一則會過期、理由跟編號對不上照寫的字。
  領域與模擬的項數不變：流程卡「整個的說法」、「做完叫我」加在原本的流程卡與用說的設提醒那兩項）。真模型的基準沒動：在複本照框架討論紀錄〈時效〉與第六十一次的規則量過（設計筆記 2.264、2.265）。
- 〈再確認〉離線做好（2026-12-22，第五十三次）：自我測試 `--save-baseline <20261222_225254_phase_check> --only gate_selftest,domain_selftest`（第一關 17 → 18：加了 t_sides——一句話說到兩個地方的東西，兩邊各是什麼 AI 看到之前就寫好、一起交給領域 session；
  領域 93 → 94：加了 t_domain_limits——現在做不到的寫在領域文件最上面、直接說做不到不用出處；追蹤那幾項改成「還沒配到車」「✓ 花了 N 秒」，數量不變）。真模型的基準沒動：commit 後照框架討論紀錄〈再確認〉的規則量。〈先查〉的正式量測（5fb98d8）四處沒達到，基準也沒動（設計筆記 2.260）。
- 〈先查〉離線做好（2026-12-22，第五十一次）：自我測試 `--save-baseline <20261222_181308_phase_check> --only chat_selftest`（主對話 28 → 29：加了 t_eval_asks——問調度系統的 38 種說法的判法，用真的錄到的回覆試）；第一關項數不變（t_roster 改成先查再挑、t_run 多四組句子）。真模型的基準沒動：commit 後照框架討論紀錄〈先查〉的規則量。
- 一個領域一個資料夾（2026-12-22，第四十九次）：自我測試 `--save-baseline <20261222_145213_phase_check> --only integrity`（完整性 18 → 19：加了 t_domain_folders——技能書底下的資料夾只能是領域與共用的 tools、scripts，領域的文件檔名固定）。搬之前搬之後模型看到的字逐字一樣，真模型的基準沒動。
- 〈先查再問〉離線做好（2026-12-22，第四十七次）：自我測試 `--save-baseline <20261222_125502_phase_check> --only gate_selftest`（第一關 15 → 17：加了 t_roster——要列按鈕問人之前先查各領域的名單、t_two_parts——兩件都要做先交辦再自己做、要寫的檔案寫了沒由程式看）。真模型的基準沒動：commit 後照〈先查再問〉的規則 2～6 量。
- 列執行中的容器時說另外有哪幾個停著（2026-12-22，待辦 #119）：自我測試 `--save-baseline <20261222_115744_phase_check> --only skills`（139：加了 t_list_not_running，假的 docker）、容器技能接開發用沙盒 `--save-baseline <20261222_120415_phase_check> --only containers_sandbox`（31，同一項）；設計筆記 2.255。
- 〈成長〉第一小步離線做好（2026-12-22）：自我測試 `--save-baseline <20261222_112303_phase_check> --only gate_selftest,domain_selftest`（gate 15：加了 t_cases——每一句串成一行、👍／👎、列按鈕問人與 👎 的過程留下來、寫不進去照樣回答，Chrome 真的按；domain 93：加了 t_case_flags——領域 session 的那一筆與技能串在同一行、查不到／沒過核對／沒做完標出來；設計筆記 2.254）。
- 〈說提醒〉離線做好（2026-12-22）：自我測試 `--save-baseline <20261222_100728_phase_check> --only domain_selftest`（domain 92：加了 t_background_tail——領域 session 每一輪看得到現在在背景追的、哪些情況不接、整個走一次時回覆下面補還沒按的那一句；設提醒、問現況的「全部」、「/」、背景評測、技能與模擬的 t_status 各補幾條，數量不變；設計筆記 2.253）。
- 〈問現況〉第四十三次（2026-12-22）：自我測試 `--save-baseline <20261222_085517_phase_check> --only skills`（skills 138：加了 t_no_schedule——網頁只有在走的那一頁讀不到（HTTP 404）照樣答車在哪、開頭寫哪一頁讀不到，即時狀態讀不到照舊 [ERROR]；domain 的 t_status、模擬的 t_status、主對話的 t_eval_background 與 t_eval_now_world 補上這一輪的三處，數量不變；設計筆記 2.252）。
- 〈問現況〉第四十一次（2026-12-21，commit ddd3442）：skills 137（status 組 5 項）、domain 91（t_status）、模擬的調度系統 15（t_status）；設計筆記 2.249。
- 〈問轉推〉離線做好（2026-12-21）：自我測試 `--save-baseline <20261221_102703_phase_check> --only skills,domain_selftest`（domain 90：加了 t_playbook_ends——手冊的結束（選填、寫錯指出結束那一行、結束的代碼要帶著對象的欄位）；t_asked——照 S1 的樣子轉成推來的格式照手冊查；t_asked_same_as_pushed——交給推來那一套，已知與【原因】一字不差；t_asked_errors；t_asked_generic——假的第二個系統；t_eventdb_asked——對象的紀錄、那一筆之前的、欄位出現過的值三種讀法。skills 132：加了 handbook 組 4 項——參數、服務、讀不到資料庫、假的讀法的 [PASS]；設計筆記 2.246）。
- 〈role〉第三十一次：程式核對後交回的提醒改成系統（2026-12-21）：自我測試 `--save-baseline <20261221_024638_phase_check> --only chat_selftest,integrity`（chat 27：加了 t_check_reminder_system——列了編號漏答的【系統核對】網頁與 CLI 都用系統的角色接、動態區接在它後面、〈這段對話〉與壓縮時留下的使用者原話不收它、摘要與存檔標 [harness]；t_claim、t_promise 改成看提醒的角色是系統；integrity 18：加了 t_reply_check_role——接 reply_check 的每一個地方（CLI、網頁、評測的兩個 worker）都用 program_message）。
- 〈role〉第二十七次：交回重挑的三處（2026-12-20）：自我測試 `--save-baseline <20261220_231131_phase_check> --only gate_selftest`（gate 14：加了 t_kind——編號跟 action 對不上（挑了不清楚、自己做或一般對話卻寫交辦）再問一次；t_unmatched、t_recall、t_log 加程式的話是系統的、動態區接在哪一則、重挑不收問先前的；設計筆記 2.244）。
- 〈role〉第一段：問先前的（2026-12-19）：自我測試 `--save-baseline <20261219_200900_phase_check> --only skills,chat_selftest,gate_selftest`（gate 12：加了 t_sources——背景分成在追的與通知、這段對話的截法；t_recall——照「要看」載入、沒東西不叫 AI、出處核對、答到了程式直接回、指著存過的結果交給主模型打開、沒寫到列按鈕附理由、兩個都挑時答案下面的「去<領域>查最新的」；t_handbook 補拓樸寫錯與「要看」連不到；chat 26：加了 t_eval_dispatch_world——評測世界的假 api_query 跑真的腳本、跟背景對得上；skills 128：api 組加了 t_package_names——工作包列名字、用名字的開頭找；設計筆記 2.239）。
- 資訊統整第 1 階段第 4 步的資料庫重建（2026-12-18）：自我測試 `--save-baseline <20261218_180606_phase_check> --only domain_selftest`（domain 83：加了 t_tracking_rebuild——事件資料庫重建或還原過，在追的每一張各說一次、之後照新的編號接著追（進度、提醒、完成跟沒重建的一樣）、新的資料庫還是空的不說、已經長過原來的編號也看得出來、從舊的備份還原不重複也不退回、很久沒有新紀錄、連線斷了又好、舊的紀錄清掉都不說、重新啟動不再讀資料庫、重新啟動之前重建過也說一次，假的第二個系統；t_eventdb 補照編號往回找一筆；rmf_sim 照舊 11，t_track 補重建的重播（照跑、中途關掉）與指出的 8 種；設計筆記 2.233）。
- 資訊統整第 1 階段第 4 步的提醒第一段（2026-12-18）：自我測試 `--save-baseline <20261218_160718_phase_check> --only domain_selftest`（domain 82：加了 t_reminders——卡寫「提醒」的那幾步列成時機、點了等、到了說一次、點的時候已經到了、取消、停止追蹤、沒等到、重新開不重說，假的第二個系統；t_flowcards 補提醒那一行、t_tracking_web 補提醒的路由與無頭的 Chrome；rmf_sim 照舊 11，t_track、t_web 補提醒與改成取消的重播；設計筆記 2.232）。
- 整理：csv_query 拿回來（2026-12-18）：自我測試 `--save-baseline <20261218_142049_phase_check> --only skills`（127：加回 csv_query 3 項；它原本跟數據分析一起收了，量到維運在用，見設計筆記 2.231）。
- 凍結的工具（2026-12-18，整理之後第一次跑 `--tools`）：`--save-baseline <20261218_134841_phase_check> --only skills_sandbox`（18：api 組 12-12 加的 `t_rmf_hidden_fields` 之前沒跑過 `--tools`，基準還是 17）；`containers_sandbox` 30 照舊。
- 整理：找原因的列猜測與演練收起來（2026-12-18）：自我測試 `--save-baseline <20261218_115401_phase_check> --only domain_selftest`（domain 81：拿掉列猜測、查證、判根據、往下一層、核對手冊的 9 項，推來的事件那幾項改成手冊沒查到原因時不叫 AI；網頁那一項（t_tracking_web）加上 📊 拿掉、📷 留著、右欄放大縮小）；`offline.json` 一併拿掉模擬事件與演練兩組的自我測試（收起來前的版本在 git 7eca157，見 `doc/收起來的部分.md`）。
- 整理：數據解析收起來（2026-12-18）：自我測試 `--save-baseline <20261218_111139_phase_check> --only skills`（124：拿掉數據技能 8 項、csv_query 3 項）；`offline.json` 一併拿掉數據分析的三組（自我測試、實錄、凍結工具的實錄），`analysis.json` 刪掉（收起來前的版本在 git 7eca157，見 `doc/收起來的部分.md`）。
- 資訊統整第 1 階段第 4 步的追蹤第一段（2026-12-18）：自我測試 `--save-baseline <20261218_065532_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 89：加了 t_livestate——狀態記憶（還沒讀到、讀不到、太舊、沒有這一台照實說，資料的時間減掉資料多舊）與 t_tracking——追蹤一張訂單（對名字與編號、只留這一張的紀錄、進度照卡寫且變了才寫、出事完成結束各說一次、狀態記憶太舊照實說、存檔與重開不重複、沒在追不讀網頁），都在假的第二個系統（倉庫）上量；t_flowcards、t_places、t_eventdb、t_dictionary_real 補上一輪、計畫、簡短的位置、最近幾筆；rmf_sim 10：加了 t_track——假的一次錄的照紀錄的時間重播、每一步與完成對、中途重開一樣、讀回來的 13 種寫錯與存檔被改的 9 種各指出，加上本機錄好的 S1 重播；設計筆記 2.229）
- 資訊統整第 1 階段第 3 步的「位置」第一段（2026-12-17）：自我測試 `--save-baseline <20261217_233735_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 87：加了 t_places——導航拓樸＋即時狀態寫成每一台一句話（停在、到了、在路上、停在路段上、定位不到、沒有位置、還沒收過回報、離線；屬性照字典說；交通管制區與附近的禁行區；手上的工作、兩站之間保留給哪一包），在假的第二個系統（倉庫）上量，讀法寫錯的指出；rmf_sim 9：加了 t_place——照流程卡切段、每一秒的句子跟段對（位置與工作）、從句子讀回來核對九種寫錯；ops 19 不變（情境結束時忘掉複製的模組：site_map 改用 agent_core 的幾何之後，同一個程序後面的測試會到刪掉的暫存資料夾找）；設計筆記 2.228）
- 資訊統整第 1 階段第 3 步的「讀」：事件資料庫（2026-12-17）：自我測試 `--save-baseline <20261217_213341_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 86：加了 t_eventdb——讀法檔讀得懂、寫錯的指出、查詢只照讀法檔組（名稱加引號、值另外傳）、都有時間範圍與上限、讀滿了接著讀，在假的第二個系統上量；rmf_sim 8：加了 t_read——跟著讀的跟整份匯出的逐筆對（漏、重複、順序、內容）、中途重連、照讀到的走流程卡跟整份的一樣、唯讀擋得住；設計筆記 2.227）
- 資訊統整第 1 階段第 2 步之二：工作包的流程卡（2026-12-17）：自我測試 `--save-baseline <20261217_202815_phase_check> --only domain_selftest,rmf_sim_selftest`（domain 85：加了 t_flowcards——讀卡、寫錯的指出、照卡走（往前、退回、晚到、出事、結束）都在假的第二個系統上量，t_dictionary_real 加了流程卡對字典與地圖的核對；rmf_sim 7：加了 t_flow——照 S1 的樣子做的一包照卡走，加上本機錄好的 S1；設計筆記 2.226）
- 資訊統整第 1 階段第 2 步之一：事件字典（2026-12-17）：自我測試 `--save-baseline <20261217_193051_phase_check> --only domain_selftest,integrity,rmf_sim_selftest`（domain 84：加了 t_dictionary_real——地圖與手冊寫的代碼都在事件字典、都使用中，手冊篩的欄位每一種代碼都有、記下的至少一種有，地圖的代碼與同一次從 t_datamap_real 搬過來；integrity 16：加了 t_dictionary——字典的筆數、不該進版控的字、跟本機的參考表一致，產生的程式本身，t_generality 改照字典的 421 種代碼；rmf_sim 6：加了 t_dictionary——錄到的事件照字典核對；incidents 底下原本只有名稱的代碼表刪掉；設計筆記 2.225）
- 資訊統整 12.7：模擬調度系統的劇本（2026-12-17）：自我測試 `--save-baseline <20261217_164721_phase_check> --only rmf_sim_selftest`（rmf_sim 5：新的一組——讀部署腳本的地圖與名冊、照地圖的路挑站、平台格式的工作包與送出的回應、等車與等工作包結束、資料區不匯出金鑰；`evals/rmf_sim/`，規劃書 12.7）
- 資訊統整第 1 階段第 1 步：出處認得查 API 拿到的結果、通用性的自我測試（2026-12-17，b38516a）：自我測試 `--save-baseline <20261217_144356_phase_check> --only domain_selftest,integrity`（domain 83：加了查 API 結果的行換成「#N 原文第 k 行」；integrity 15：加了 t_generality——agent_core 連註解都不能有系統的事件代碼與評測世界的車、站；設計筆記 2.224）
- 資訊統整第 0 階段：收斂（2026-12-17）：自我測試 `--save-baseline <20261217_064450_phase_check> --only chat_selftest,domain_selftest,integrity` 與演練那一組（演練在〈整理〉收起來了）（chat_selftest 23：拿掉 t_v4_rule；domain 82：拿掉只測想方向、自由查看的 t_pushed_directions、t_pushed_free、t_pushed_trail、t_pushed_deeper，t_pushed_own_logs 換成 t_playbook_own_logs；演練 16：拿掉 t_mode_setup；integrity 14：加了 t_phase_check_args——phase_check 叫每一支評測時給的參數，那一支都認得；設計筆記 2.223）
- 第 28 步（2026-12-04～12-16：推來的事件、排查手冊、資料地圖、列猜測與程式查證、演練與模擬事件）的 47 次更新：列猜測、演練與模擬事件在〈整理〉收起來了（2026-12-18，`doc/收起來的部分.md`），這 47 行的原文在 git 7eca157 的這份檔案（`git show 7eca157:evals/baselines/README.md`）。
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
