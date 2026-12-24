# repo_analysis：找檔案、讀文件與 log、分析程式

在工作目錄底下的檔案裡找答案：程式碼、文件、設定檔（yaml、xml、launch）與文字的 log 檔（.log、.txt 這種一行一則的紀錄）。找檔案、數數量、列出提到一段文字的行、讀文件、看程式的定義與呼叫；只讀檔案，不改任何東西。
管的東西：工作目錄裡的檔案、程式、文件、設定檔、參數、文字的 log 檔
名單：[工作目錄底下的檔案與資料夾](../tools/find_file.md)
不包含：正在跑的系統（容器、ROS 2 的 topic 與 node、調度系統、機器人現在的狀態）——那些要問系統本身，不是讀檔案。

## 複合技能
- [py_usage](py_usage.md) — 程式裡的一個名稱（函式、方法、類別、變數）定義在哪、哪裡呼叫或用到（在 .py 檔裡照語法找：每一處的檔案、行號與所在的函式，各檔案用了幾次、總共幾次）
- [count_in_scope](count_in_scope.md) — 數範圍裡（目錄、檔案名稱的寫法、不含的子目錄）一段文字出現在幾行（各檔案幾筆、總共幾筆），或名稱符合的檔案有幾個
- [find_lines](find_lines.md) — 在範圍裡（目錄或檔案、檔案名稱的寫法、不含的子目錄）的文字檔（log、設定檔、文件、程式碼）找一段文字，列出提到它的每一行與前後兩行（檔案、行號與內容由程式從檔案取），也算好每個檔案幾筆：答得了在哪幾行、那幾行寫了什麼（log 的時間與訊息、設定的值）
- [doc_lookup](doc_lookup.md) — 照指定的一份文件（規格書、手冊、說明）回答它寫了什麼：先找到那份文件，在裡面搜問題提到的名稱（附檔案、行號）
- [cpp_symbol](cpp_symbol.md) — C++ 程式（.h、.hpp、.cpp、.cc）裡的類別、函式、成員或設定：搜問題提到的名稱與前後幾行（附檔案、行號）；範圍裡沒有就看整個工作目錄的 C++ 檔
- [config_trace](config_trace.md) — 一個參數、topic、節點或 launch 檔在 launch、設定檔（yaml、xml）與程式（.py、C++）裡出現在哪：誰設定、值多少、remap 成什麼、誰發布與訂閱、程式哪裡讀（附檔案、行號）；用一次查一站
- [node_params](node_params.md) — ROS 節點（C++ 或 Python）在程式裡宣告了哪些參數、各自的預設值：在節點所在的套件或目錄的原始碼裡，列出宣告參數的每一行（預設值寫在那一行；附檔案、行號）

## 工具
- [search_text](../tools/search_text.md)
- [find_file](../tools/find_file.md)
- [list_dir](../tools/list_dir.md)
- [view_file](../tools/view_file.md)
- [code_ast_reader](../tools/code_ast_reader.md)
- [code_defs](../tools/code_defs.md)
- [result_list](../tools/result_list.md)
- [result_grep](../tools/result_grep.md)
- [result_view](../tools/result_view.md)
