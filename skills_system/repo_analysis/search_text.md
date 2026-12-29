---
type: Skill
title: 檔案內容搜尋
description: 在檔案「內部文字」裡搜一段文字（a|b 同義詞、不分大小寫），命中依檔案分組、每個檔案幾筆與總數由腳本算好
version: 3.0.0
dependencies: ["grep"]
answers: ["位置", "內容", "數量"]
topology: {"depends_on": [], "sub_skills": ["search_text"]}
parameters: [{"name": "keyword", "type": "text", "required": true, "desc": "要搜的那段文字（不分大小寫；好幾種說法用 | 隔開）：原文或前面結果裡的字", "ask": "要搜哪一段文字？"}, {"name": "path", "type": "path", "default": ".", "desc": "範圍：目錄或一個檔案", "fetch": {"tool": "find_file", "args": ["{value}", "."]}}, {"name": "files", "type": "glob", "desc": "只搜哪些檔案：檔案名稱的寫法（例如 *.py、*.yaml）"}, {"name": "exclude", "type": "names", "desc": "範圍裡不要的子目錄名稱（原文寫「不含 a、b」這種）"}, {"name": "all_dirs", "type": "option", "options": ["連預設略過的目錄也搜"], "desc": "原文或前面的結果說到要搜 build、install、log 這些預設略過的目錄時才填"}]
receipt: {"counts": ["hits", "files"], "items": ["path", "line", "words?"], "fields": ["per_file", "inside_per_file", "inside_names", "pattern", "paths", "options", "excluded_dirs", "skipped", "timed_out"]}
listing: true
narrow: {"paths": {"rule": "inside", "arg": "路徑"}, "include": {"rule": "added", "arg": "--include"}}
review: {"source": "本機的檔案（grep）", "kind": "通用"}
---

# 什麼時候用
要找「哪些檔案、哪幾行含某段文字」：log 的錯誤碼、程式裡的參數名稱、設定檔的鍵。命中依檔案分組，每個檔案幾筆與總數由腳本算好。
只要數量用 count_in_scope，要每一行的前後兩行用 find_lines；找檔名用 find_file，看整個檔案用 view_file。

# 骨架
```json
{"nodes": [
  {"id": "hits", "tool": "search_text",
   "args": ["{keyword}", "{path}", {"if": "files", "args": ["--include", "{files}"]}, {"if": "exclude", "args": ["--exclude-dir", "{exclude}"]},
            {"if": "all_dirs", "args": ["--all-dirs"]}],
   "expect": ["pass", "empty"], "report": "提到這段文字的行", "why": "列出範圍裡提到這段文字的每一行（依檔案分組，筆數由腳本算）"}
]}
```

# 回退
```json
[]
```

# 策略與 SOP
1. 好幾種說法一起搜用 `|` 隔開（error|fail）；不分大小寫。
2. 預設略過 build、install、log、.git、node_modules、__pycache__、venv、.venv 目錄（名稱剛好是這些的）；原文說要搜這些才填 all_dirs。二進位檔不搜。
3. 總共最多列 200 筆；每個檔案最多列「總數 ÷ 有命中的檔案數」筆、至少 20 筆，沒列出來的照樣算進數量——要看全部的行，先縮小範圍（path、files）再搜。
4. 逾時 30 秒：範圍太大時縮小（path 換成裡面的目錄、files 加檔名的寫法）。

# 用途
找「哪些檔案、哪幾行含某段文字」（log 的錯誤碼、程式裡的參數名稱）。找檔名用 find_file，看整個檔案用 view_file。
預設略過 build、install、log、.git、node_modules、__pycache__、venv、.venv 目錄（名稱剛好是這些的目錄，例如 colcon 產生的 log／；`logs/` 這種名稱不同的照搜，指定的路徑本身在這些目錄裡也照搜），二進位檔不搜。Log 檔（.log）、設定檔都是文字，直接搜。

# 語法
`EXECUTE: scripts/grep_cmd.py "<關鍵字>" [路徑…] [選項]`
* 關鍵字：不分大小寫，同義詞用 `|`（`error|fail`），可用正規表示式（不合法時自動照字面搜）。以 `-` 開頭的寫 `-e "--timeout"`。
* 路徑：檔案或目錄，可多個，預設 `.`，可用 `~`，不能是 `/`。
* 選項只有：`-w` 整個字、`-F` 照字面、`--case` 分大小寫、`-l` 只列檔名與筆數、`-C N` 前後 N 行（上限 5）、`--include "*.py"`（可重複；含 `/` 時比對整個路徑，同 find_file）、
  `--exclude-dir 名稱`、`--all-dirs` 連預設略過的目錄也搜、`--rank` 好幾個字（`a|b|c`）時先列同一行含最多個不同的字的行。
* 總共最多列 200 筆（-C 時 50）；每個檔案最多列「總數 ÷ 有命中的檔案數」筆、至少 20 筆（-C 時 10）——只有一個檔案命中或只搜一個檔案時就是總數；單行超過 300 字截斷；逾時 30 秒。

# 範例
`EXECUTE: scripts/grep_cmd.py "Traceback" logs`　`EXECUTE: scripts/grep_cmd.py "use_sim_time" ~/ws/src --include "*.yaml"`
`EXECUTE: scripts/grep_cmd.py "error|fail" logs/camera.log -C 2`

# 回傳
`[PASS] 搜尋「…」：共 N 筆命中，分布在 M 個檔案（…）[；只列前 K 筆]`，每個檔案一節 `## 路徑（N 筆）`、每行 `  行號→內容`
（-C 時命中行標 `>`），列不下的在 `## 其他命中的檔案`。最後一行寫略過了什麼（沒有權限的路徑、預設略過的目錄）與怎麼縮小。
找不到：`[PASS] 找不到符合「…」的內容（0 筆）`。逾時但有結果：`[PASS] … 逾時沒有搜完：目前找到 N 筆…不是全部`。

# 異常
* `[ERROR] 找不到路徑`：照相近的路徑修正。`不搜 /`：指定具體的目錄。
* `缺少要搜的關鍵字`／`只給了路徑`：寫成 `"<關鍵字>" <路徑>`。`不支援的選項`、`… 後面需要值`：只用上面的選項。
* `逾時…還沒有找到任何一筆`：縮小路徑、加 `--include`。`執行失敗（grep exit code 2）`、`沒辦法執行 grep`：照訊息修正，不行就告訴使用者。
