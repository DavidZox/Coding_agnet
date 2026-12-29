---
type: Skill
title: 程式列舉
description: 一次列出範圍裡每份檔案的行數，與程式檔的類別、函式定義（Python 用 AST、C/C++ 照定義的寫法）；各檔案幾個、總共幾個由腳本算好
version: 2.0.0
answers: ["數量", "位置"]
topology: {"depends_on": [], "sub_skills": ["code_defs"]}
parameters: [{"name": "path", "type": "path", "default": ".", "desc": "範圍：目錄或一個檔案", "fetch": {"tool": "find_file", "args": ["{value}", "."]}}, {"name": "files", "type": "glob", "desc": "只算哪些檔案：檔案名稱的寫法（例如 *.py、test_*.py）"}, {"name": "exclude", "type": "names", "desc": "範圍裡不要的子目錄名稱（原文寫「不含 a、b」這種）"}, {"name": "match", "type": "text", "desc": "只列名稱符合這個寫法的定義（正規表示式、分大小寫）：原文說到名稱的開頭、結尾或一部分時才填"}, {"name": "has", "type": "text", "desc": "只列名稱或所屬的類別有這個字的定義（照字面、不分大小寫；寫類別的名稱就列出它的成員）"}, {"name": "kind", "type": "option", "options": ["class", "def"], "desc": "只列類別寫 class、只列函式與方法寫 def：原文只問其中一種時才填"}, {"name": "per_file", "type": "option", "options": ["每份檔案一行"], "desc": "只要每份檔案的行數與定義的數量、不列定義時才填"}, {"name": "sort", "type": "option", "options": ["照行數排"], "desc": "照行數由多到少排：原文問最長、最大的檔案時才填"}]
receipt: {"counts": ["files", "lines", "classes", "functions"], "items": ["path", "line", "end", "kind", "name", "qualname", "decorator?"], "fields": ["per_file", "paths", "include", "exclude_dirs", "name", "kind", "timed_out", "has?"]}
listing: true
narrow: {"paths": {"rule": "inside", "arg": "路徑"}, "include": {"rule": "added", "arg": "--include"}}
review: {"source": "程式檔（Python 的語法樹、C/C++ 定義的寫法）", "kind": "專用", "why": "每個檔案有哪些定義、各幾個、總共幾個要程式照語法數"}
---

# 什麼時候用
要「全部」的時候用：範圍裡有幾份檔案、各幾行、最長的是哪幾份；有哪些類別、函式或方法（名稱符合某種寫法的）、各幾個、總共幾個；某個類別有哪些成員、定義在哪個檔案的第幾行（has）。數量都由腳本算好。

# 骨架
```json
{"nodes": [
  {"id": "defs", "tool": "code_defs",
   "args": ["{path}", {"if": "files", "args": ["--include", "{files}"]}, {"if": "exclude", "args": ["--exclude-dir", "{exclude}"]},
            {"if": "match", "args": ["--name", "{match}"]}, {"if": "has", "args": ["--has", "{has}"]}, {"if": "kind", "args": ["--kind", "{kind}"]},
            {"if": "per_file", "args": ["--files"]}, {"if": "sort", "args": ["--sort", "lines"]}],
   "expect": ["pass", "empty"], "report": "每份檔案的行數與定義", "why": "列出範圍裡每份檔案的行數與程式的定義（數量由腳本算）"}
]}
```

# 回退
```json
[]
```

# 策略與 SOP
1. 範圍用 path；只算某種檔名用 files；不要的子目錄用 exclude（預設已略過 build、install、log、.git、node_modules、__pycache__、venv、.venv）。
2. match 是名稱的正規表示式、分大小寫（`^` 開頭、`$` 結尾）；has 照字面、不分大小寫，寫類別的名稱就列出它的成員。
3. 只要每份檔案的行數與定義的數量用 per_file；要找最長的檔案加 sort。
4. 最多列 300 份檔案、600 個定義（數量照樣全部算）；最多看 5000 份檔案；逾時 30 秒。

# 用途
要「全部」的時候用：範圍裡有幾份檔案、各幾行、最長的是哪幾份；有哪些類別、哪些函式或方法（名稱符合某種寫法的）、各幾個、總共幾個；
某個類別有哪些成員、定義（有本體的那一行）在哪個檔案的第幾行（`--has`）。
一次列完、數量由腳本算，不用一份一份看。找某個名稱在哪裡被用到用 py_usage（Python）或 search_text；看某一段程式用 view_file。
Python 照語法分（含巢狀與 `_` 開頭的；方法寫成 `類別.方法`）；C/C++ 照定義的寫法找有本體的類別與函式（`類別::方法`），只有宣告（`;` 結尾）的不列。

# 語法
`EXECUTE: scripts/code_defs_cmd.py [路徑…] [--include "<檔名寫法>"] [--exclude-dir <名稱>] [--name "<名稱的寫法>"] [--has "<名稱>"] [--kind class|def] [--files] [--sort lines]`
* 路徑：目錄或檔案，可多個，預設 `.`，可用 `~`，不能是 `/`。預設略過 build、install、log、.git、node_modules、__pycache__、venv、.venv。
* `--include "*.md"`：只算這種檔名（可重複；含 `/` 時比對整個路徑，同 find_file）。`--exclude-dir 名稱`：多略過一個目錄（可重複）。
* `--name "^test"`：只列名稱符合的定義（正規表示式、分大小寫：`^` 開頭、`$` 結尾）。`--kind class` 只列類別、`--kind def` 只列函式與方法。
* `--has "<名稱>"`：只列名稱或所屬的類別（`類別::方法`、`類別.方法` 的最後兩段；命名空間不算）有這個字的定義（照字面、不分大小寫；`a|b` 是任一個），
  只列有符合的檔案。寫類別的名稱就列出它的成員：標頭檔裡的類別與寫在類別裡的、.cpp 裡寫成 `類別::方法` 的定義。
* `--files`：每份檔案一行（行數與定義的數量），不列定義。`--sort lines`：照行數由多到少排。
* 最多列 300 份檔案、600 個定義（數量照樣全部算）；最多看 5000 份檔案；逾時 30 秒。

# 範例
`EXECUTE: scripts/code_defs_cmd.py docs --include "*.md" --files --sort lines`　`EXECUTE: scripts/code_defs_cmd.py cam_driver --kind class`
`EXECUTE: scripts/code_defs_cmd.py cam_driver/tests --include "test_*.py" --name "^test" --kind def`
`EXECUTE: scripts/code_defs_cmd.py cam_driver --include "*.h" --include "*.cpp" --has "FrameGrabber"`

# 回傳
`[PASS] 範圍 <路徑>：N 份檔案、共 L 行；定義：類別 C、函式／方法 F[（篩選）]`，每份檔案一節 `## 路徑（L 行；類別 c、函式 f）`、
每個定義一行（縮排）`  - class 名稱（行 a-b）`／`  - def 類別.方法（行 a-b）`（行號從 def／class 那一行算，有裝飾器的另外寫
「裝飾器在行 N」；--files 時每份檔案一行 `- 路徑：L 行；…`）。列不下、沒有算的（二進位檔、語法錯誤只算行數的）、--has 時沒有符合的定義的檔案
（幾份）寫在最後一行。
沒有符合的檔案：`[PASS] 範圍 … 裡沒有符合的檔案（0 份）`。

# 異常
* `[ERROR] 找不到路徑`：照「相近的路徑」修正。`不列 /`：指定具體的目錄。
* `不支援的選項`、`… 後面需要值`、`--kind 要是 class 或 def`、`--name 的寫法不是合法的正規表示式`、`--has 後面要寫名稱`：照語法改。
* `--name 是正規表示式，…是萬用字元的寫法`：照 [ERROR] 給的正規表示式改（`<字>*` 寫成 `^<字>`）。
* `[ERROR] 列舉逾時…還沒有看完任何一份檔案`：縮小範圍、加 `--include`。
