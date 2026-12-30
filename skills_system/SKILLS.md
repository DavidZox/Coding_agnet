# Agent Skills Index

> 輕量索引：`action.command` 填技能名稱取得該技能的規格文件（這一輪不執行），下一輪改填規格文件標明的腳本路徑（如 `scripts/cd_cmd.py`）、參數放 `args` 才會真正執行；文件裡 `EXECUTE: 路徑 參數` 的範例即 command 與 args。

> **共同回傳慣例**：成功以 `[PASS]` 開頭；失敗（含逾時）以 `[ERROR]` 開頭並附原因與下一步。各技能有自己的逾時上限（見規格），系統另有 600 秒總逾時。收到 `[ERROR]` 照訊息的下一步做（修正參數、先用它說的技能查、或問使用者），不要原樣重試。長的輸出分成 `## 章節`；提煉結果與 result_* 引用的行號都是存檔原文的行號（`result_view <編號> --from <行號>`）。

## 系統內建
- [list_dir](tools/list_dir.md) — 查看本機某一層目錄（不含子目錄）：目錄與檔案分開列，標頭算好數量與最新修改；`--filter 關鍵字` 計數、`--newest N` 找最新修改的
- [search_text](repo_analysis/search_text.md) — 在檔案「內部文字」裡搜關鍵字（`a|b` 同義詞、不分大小寫），依檔案分組並算好命中筆數；Log 檔、設定檔都能搜；預設略過 colcon 的 build／install／log 目錄與 .git（指定的路徑本身在裡面就照搜）
- [find_file](tools/find_file.md) — 依「名稱關鍵字」遞迴找檔案與目錄（`"*.launch.py"` 萬用字元、含 / 比對路徑），依目錄分組並算好數量；只看一層或找最新的用 list_dir --newest
- [code_ast_reader](repo_analysis/code_ast_reader.md) — 先看一個 Python 檔的結構（類別、函式完整簽名、docstring、每個 def 的行號範圍），再用 view_file --from 只讀需要的那段
- [code_defs](repo_analysis/code_defs.md) — 一次列出範圍裡每份檔案的行數，與程式檔的類別、函式定義（Python 用 AST、C/C++ 照定義的寫法）；各檔案幾個、總共幾個算好
- [change_dir](tools/change_dir.md) — 切換本機的工作目錄（之後的本機技能與相對路徑都以這裡為準；host_runcmd 指令裡的 cd 不會保留）
- [view_file](repo_analysis/view_file.md) — 看本機文字檔（每行附行號；--from／--lines 看一段、--tail 看最後幾行、--around 看某一行前後）；技能規格文件由 EXECUTE 自動載入，不用這個
- [host_runcmd](tools/host_runcmd.md) — 其他技能做不到的本機 shell 指令（不能互動、不保留背景程序；唯讀的直接執行，其他的會先請使用者確認）
- [csv_query](tools/csv_query.md) — 查 CSV／TSV 表格：欄位、篩選、整體或每一組的最大／最小／平均／筆數、排序（數字由腳本算好，可排成 Markdown 表格）；資料表的問題用這個，不要自己寫 python
- [file_ops](tools/file_ops.md) — 改本機的文件：建目錄、複製、移動／改名、寫入或附加文字檔、取代檔案裡的一段文字；改 YAML 設定檔的一個值用 set（`--after "name: amr_07"` 只改那一台的那一行）；會先請使用者確認；不提供刪除

## 容器化環境
> **目標容器**：容器技能的 `<container_name>` 可省略＝Current Agent State 的 CURRENT_TARGET_CONTAINER（`docker_open` 選定／切換；成功操作過的容器會自動成為目標）。已有目標時直接用，不要再問使用者要看哪個容器。
- [docker_containers](tools/docker_containers.md) — 列出所有容器（名稱、狀態、映像檔；執行中的排前面，停著的也列），可用名稱的關鍵字過濾；要進入容器前先用這個確認完整名稱
- [docker_images](tools/docker_images.md) — 列出本機所有映像檔（名稱、tag、大小），建立容器前先用這個確認映像檔存在
- [docker_est](tools/docker_est.md) — 用映像檔（可帶 tag）建立並啟動容器，可指定名稱（--name）、指令（--cmd）、--network、-e；會先請使用者確認
- [docker_open](tools/docker_open.md) — 進入指定名稱的 container 並設為目標容器（之後容器技能可省略名稱；要換容器再用一次）
- [docker_runcmd](tools/docker_runcmd.md) — 在容器裡執行一行 shell 指令（目錄會保留；不會自己結束的要包 timeout）；不是唯讀的會先確認
- [docker_ctl](tools/docker_ctl.md) — 容器本身的狀態、log（含 stderr；--since 接著看；行數多時整理成唯一訊號）、環境變數與設定，以及啟動／停止／重新啟動容器（會先請使用者確認）
- [ROS2_workspace_env](tools/ROS2_workspace_env.md) — 找出（--discover）或確認容器內的 ROS 2 Workspace 並記錄（ROS2_* 技能都會載入它）；可在載入後執行一行指令

## 多模態資訊
- [stt_engine](tools/stt_engine.md) — 把音檔轉成文字（--file，不需要有人在旁邊）；使用者要用說的時候也可以用麥克風錄音後辨識
- [image_inspect](tools/image_inspect.md) — 對指定路徑的影像檔（截圖、相機快照）依提示詞做視覺模型分析，回傳文字描述（整張縮小看：整體的描述、抄錄整段文字；小字、編號、遠處的東西用 image_zoom）
- [image_zoom](tools/image_zoom.md) — 看清楚影像檔的細節：小字、編號、標籤、遠處或很小的東西、東西在圖上的哪裡（程式切格子、一層一層放大，框換回原圖的位置；site_map 的局部圖換成地圖座標）；`--find 種類,種類` 另外框出每一個、由程式數（例如人、車輛）

## ROS2套件
> **ROS 2 Workspace 狀態**：`CURRENT_ROS2_WORKSPACE` 只適用於 `ROS2_WORKSPACE_CONTAINER` 所記錄的容器。ROS2_* 技能與用到 ros2 的 `docker_runcmd` 指令都會自動載入 /opt/ros、這個 Workspace 與執行中節點的 ROS_DOMAIN_ID（不用自己 source）。Workspace 路徑不知道時用 `ROS2_workspace_env --discover` 找，不要先問使用者。
- [ROS2_domain_id](tools/ROS2_domain_id.md) — 看 shell 與正在跑的節點各在哪個 ROS_DOMAIN_ID（topic／node 列表是空的時用）；set 寫進容器的 ~/.bashrc（會先請使用者確認）
- [ROS2_topic_list](tools/ROS2_topic_list.md) — 在容器內查詢 topic 列表（依命名空間分組、算好總數、寫明用的 domain）；`--filter 關鍵字` 只列符合的、`--types` 附型別
- [ROS2_topic_echo](tools/ROS2_topic_echo.md) — 問現在的值：讀指定 topic 的一筆訊息（直接讀，不用問要觀察多久）；問一段時間內的變化才加 `--duration`：發布方式與中斷、每個欄位的變化、`--where 欄位<值` 門檻判斷
- [ROS2_node_list](tools/ROS2_node_list.md) — 在容器內查詢 node 列表（依命名空間分組、算好總數、寫明用的 domain）；`--filter 關鍵字` 只列符合的並計數
- [ROS2_node_info](tools/ROS2_node_info.md) — 指定 node 名稱看它的訂閱、發布、服務、動作（各節算好數量；找不到時列出相近的 node）
- [ROS2_param](tools/ROS2_param.md) — 查 node 的參數（執行中的實際值，以這個為準、不是設定檔）；set 會先請使用者確認
- [ROS2_topic_pub](tools/ROS2_topic_pub.md) — 對 topic 發布訊息（預設一次；會先看訂閱者與 QoS；會先請使用者確認）

## 系統的 API（唯讀）
- [api_query](rmf_dispatch/api_query.md) — 讀登記過的服務（例如調度系統）已經算好的結果，不改任何東西：查法一筆一行（`api_query <服務> <查法> [對象]`；領域的〈做法〉列了查法，沒列的服務用 `api_query <服務>` 看有哪些查法與端點；帶 id 或名稱只看相關的，`--watch` 看一段時間的變化）；路徑（GET）可以選欄位、篩
- [status_check](rmf_dispatch/status_check.md) — 人問某一台車現在在哪、某個工作（例如工作包、訂單）走到哪、還要多久到時用：參數是服務與使用者說的名字（要每一台車時寫「全部」），是車還是工作由程式對；車寫停在哪一點、在哪兩點之間的路上、手上的工作，工作照流程卡寫走到哪一步、車在哪（開頭寫資料是幾點的）

## 調度系統
- [site_map](rmf_dispatch/site_map.md) — 場域地圖（讀地圖套件的檔案，不連調度系統）：路網的形狀（站、路口、分支、兩台並排不下的路段、交通管制區）與跟現在的標記不一致的地方；`--at` 只看一個位置的附近（在哪條路段、朝哪一站、離禁行區與障礙多遠，附近的障礙分成有編號的塊，`--zoom` 放大一塊）

## 背景追蹤與提醒（在網頁的背景跑，CLI 沒有）
- [track](rmf_dispatch/track.md) — 在背景追一個工作（例如工作包、訂單）走到哪：參數是使用者說的名字或編號的開頭；網頁上一則進度一直更新，做完、結束、出事另外通知（使用者說「盯著」「追蹤」「做完跟我說」時用）
- [remind](rmf_dispatch/remind.md) — 在追的工作到了某個時機（例如到站、做完一站）提醒使用者：參數是使用者的原話（一字不改）；程式先對卡上的時機，給使用者看一次、按「對」才開始等

## 工具結果存檔
- [result_recall](tools/result_recall.md) — 追問任何存檔的內容時用（檢索清單裡的舊紀錄、或剛剛的提煉沒寫到的細節）：帶編號＋使用者的話，系統讀完整原文依問題提煉（每條附原文的行號）
- [result_grep](tools/result_grep.md) — 使用者要找某個字串／名稱出現在存檔哪幾行時用（a|b 同義詞、前後幾行）；一般追問用 result_recall
- [result_view](tools/result_view.md) — 讀某個存檔的第 N 行起 M 行（行號＝提煉結果、result_grep 引用的行號），或 `--outline` 看原文有哪幾節
- [result_list](tools/result_list.md) — 檢索清單裡沒有相關的一筆、或要瀏覽更早／更多的存檔時，列出存檔索引（編號、腳本、任務、摘要回答）
