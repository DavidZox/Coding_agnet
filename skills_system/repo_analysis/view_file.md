---
type: Skill
title: 查看檔案內容
description: 看本機一個文字檔（設定檔、log、程式）寫了什麼，每行附行號：整份、從第幾行起的一段、某一行的前後，或最後幾行
version: 3.2.0
answers: ["內容"]
topology: {"depends_on": [], "sub_skills": ["view_file"]}
parameters: [{"name": "path", "type": "path", "required": true, "desc": "要看的那一個檔案：原文或前面結果裡寫的檔名或路徑", "ask": "要看哪一個檔案？", "fetch": {"tool": "find_file", "args": ["{value}", "."]}}, {"name": "from", "type": "number", "min": 1, "line_of": "path", "desc": "從第幾行開始看到最後：原文或前面結果裡的行號"}, {"name": "around", "type": "number", "min": 1, "line_of": "path", "desc": "看哪一行的前後各 10 行：原文或前面結果裡的行號"}, {"name": "tail", "type": "number", "min": 1, "desc": "只看最後幾行：原文說了幾行才填（不跟 from、around 一起用）"}]
receipt: {"counts": ["total_lines", "from", "to", "bytes"], "items": ["path", "from", "to"], "fields": ["path", "encoding", "tail", "limit", "clipped_lines", "around"]}
review: {"source": "本機的文字檔", "kind": "通用"}
---

# 什麼時候用
要看一個文字檔裡寫了什麼：設定檔的值、log 的內容、程式的某一段。一次看一個檔案，每一行附行號（行號是程式加的，不是檔案的內容）。
不知道在哪幾行時，先用 find_lines 或 search_text 找到行號，再用這個看那一行的前後；找檔名用 find_file，看目錄裡有什麼用 list_dir；
Python 檔要先知道有哪些函式與類別、各在第幾行，用 code_ast_reader。

# 骨架
```json
{"nodes": [
  {"id": "view", "tool": "view_file",
   "args": ["{path}", {"if": "from", "args": ["--from", "{from}"]}, {"if": "around", "args": ["--around", "{around}"]},
            {"if": "tail", "args": ["--tail", "{tail}"]}],
   "expect": ["pass", "empty"], "report": "檔案內容", "why": "列出檔案的內容，每行附行號"}
]}
```

# 回退
```json
[]
```

# 策略與 SOP
1. 大檔案（log）不要從頭看：先找到行號（find_lines、search_text），再用 around 看那一行的前後，或用 tail 看最後幾行。
2. 三種看法一次只用一種：from、around、tail。混著寫時腳本先擋下、說怎麼改，不會執行。
3. 一次最多列 2000 行、60000 字；沒列完時最後一行寫還有幾行、下一次從第幾行接著看（from 寫那個行號，這個數字就在結果裡）。
4. 行號與 → 是顯示用的，不是檔案內容：改檔案（file_ops）時只寫 → 後面的字。
5. 讀多少由程式決定：表單只問看哪個檔案、從哪裡看；只給檔案就整份讀，結果太長時領域 session 照要回答的項目提煉、附行號。行號（from、around）從搜尋的結果抄；tail 使用者說了幾行才填。

# 用途
讀本機的文字檔。技能規格文件不用它（`action.command` 填技能名稱就會載入）；容器裡的檔案用 docker_runcmd。
大檔案（log）先用 search_text 找行號，或 `--tail` 看最後幾行，再用 `--from` 看那一段。

# 語法
`EXECUTE: scripts/cat_cmd.py <檔案> [--from N] [--lines M] | [--tail N] | [--around N [-C M]]`
* `檔案`：一個，可用 `~`。預設從第 1 行列到最後，最多 2000 行、60000 字；單行超過 2000 字截斷。
* `--from N`：從第 N 行開始；`--lines M`：列 M 行（上限 2000）；`--tail N`：只看最後 N 行（不能跟 --from 一起用）；
  `--around N`：看第 N 行前後各 M 行（`-C M`，預設 10；那一行標 `>`）。

# 範例
`EXECUTE: scripts/cat_cmd.py config/camera.yaml`　`EXECUTE: scripts/cat_cmd.py agent_core/dispatch.py --from 120 --lines 60`
`EXECUTE: scripts/cat_cmd.py logs/camera.log --tail 50`

# 回傳
`[PASS] 檔案內容 (<路徑>)：共 N 行，顯示第 a-b 行[（上限 2000 行）][；看後面用 --from b+1]`，之後每行 `  行號→內容`。
**行號與 → 是顯示用的，不是檔案內容**：用 file_ops 改檔時 --old 只寫 → 後面的文字。沒顯示完時最後一行寫還有幾行、怎麼接著看。
空檔案：`[PASS] … 空檔案（0 bytes）`。

# 異常
* `[ERROR] 找不到檔案`：照「相近的路徑」修正；找檔名用 find_file。`[ERROR] … 是目錄`：用 list_dir。
* `[ERROR] … 是二進位檔`：照訊息的下一步做（影像用 image_inspect）。
* `[ERROR] 沒有權限讀取`：請使用者處理（不會用 sudo）。`[ERROR] 不是一般檔案`（裝置、FIFO）：不要讀。
* `[ERROR] 只有 N 行，--from 超過了`：改 --from 或用 --tail。`沒有給要看的檔案`／`一次只能看一個`／`不認識的選項`／`--from 後面要是正整數`／`--tail 不能跟 --from 一起用`：照語法改。
* `[ERROR] … 太大`：用 search_text 找關鍵字，或 --from 看開頭。
