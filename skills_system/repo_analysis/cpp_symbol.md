---
type: Skill
title: C++ 程式裡的名稱與設定
description: C++ 程式（.h、.hpp、.cpp、.cc）裡的類別、函式、成員或設定：先列有本體的定義（名稱或所屬的類別有問題提到的名稱的類別、函式、成員函式，附檔案與第幾行到第幾行；標頭檔裡 ; 結尾的宣告不算），再搜問題提到的名稱與前後 2 行（同一行含最多個名稱的先列，附檔案、行號）；範圍裡沒有就看整個工作目錄的 C++ 檔
version: 1.1.0
answers: ["位置", "內容"]
topology: {"depends_on": [], "sub_skills": ["code_defs", "search_text", "view_file"]}
parameters: [{"name": "names", "type": "words", "required": true, "desc": "問題裡的 C++ 名稱：類別、函式、成員、型別、命名空間、節點或設定的名稱（照原文寫，好幾個用「、」分開）", "ask": "要查哪個類別、函式或設定的名稱？"}, {"name": "path", "type": "path", "default": ".", "desc": "範圍：套件或目錄", "fetch": {"tool": "find_file", "args": ["{value}", "."]}}, {"name": "exclude", "type": "names", "desc": "範圍裡不要的子目錄名稱（原文寫「不含 a、b」這種）"}]
review: {"source": "工作目錄的檔案（照骨架組合現有的技能）", "kind": "通用"}
---

# 什麼時候用
問題問 C++ 程式（寫明 C++、標頭檔、.cpp、.h，或問 C++ 套件裡的類別、成員函式、設定）：某個類別或函式宣告、定義在哪個檔案的第幾行，
哪個成員函式做某件事，某個設定或參數的預設值是多少、在哪裡設定。
「定義在哪」「哪個成員函式做某件事」看〈有本體的定義〉那一份（那一行就是定義；標頭檔裡 ; 結尾的是宣告）；宣告、用到的地方與設定的值看搜尋的那一份。
要的是程式裡寫了什麼；Python 程式裡的名稱用 py_usage，照文件回答用 doc_lookup。

# 骨架
```json
{"nodes": [
  {"id": "defs", "tool": "code_defs", "args": ["{path}", "--include", "*.h", "--include", "*.hpp", "--include", "*.cpp", "--include", "*.cc", "--has", "{names}", {"if": "exclude", "args": ["--exclude-dir", "{exclude}"]}], "expect": ["pass", "empty"], "report": "有本體的定義", "why": "名稱或所屬的類別有問題提到的名稱、有本體的類別與函式（附第幾行到第幾行；; 結尾的宣告不列）"},
  {"id": "hits", "tool": "search_text", "args": ["{names}", "{path}", "--rank", "-C", "2", "--include", "*.h", "--include", "*.hpp", "--include", "*.cpp", "--include", "*.cc", {"if": "exclude", "args": ["--exclude-dir", "{exclude}"]}], "expect": ["pass", "empty"], "why": "提到這些名稱的行：標頭檔的宣告、用到的地方與設定（同一行含最多個名稱的先列，附前後 2 行）"}
]}
```

# 回退
```json
[{"id": "outside_scope", "when": {"node": "hits", "status": "empty"},
  "change": {"add": [{"id": "wider", "tool": "search_text",
                      "args": ["{names}", ".", "-l", "--include", "*.h", "--include", "*.hpp", "--include", "*.cpp", "--include", "*.cc"],
                      "expect": ["pass", "empty"], "report": "範圍外提到這些名稱的 C++ 檔", "why": "範圍裡沒有：看整個工作目錄有沒有"}]},
  "say": "範圍裡的 C++ 檔沒有這些名稱：在整個工作目錄找一次；回答寫明範圍裡沒有，範圍外有的話在哪些檔案"}]
```

# 策略與 SOP
1. 宣告在標頭檔（.h、.hpp），定義（實作）在 .cpp：問「定義在哪」要的是有函式本體的那一行，照〈有本體的定義〉那一份（檔案與第幾行到第幾行），
   不是標頭檔裡 ; 結尾的宣告。
2. 設定的預設值照程式裡寫的值（宣告參數、建構子、設定的結構）回答，附檔案與行號。
3. 只用原文：搜到的行看不出來就看那一行前後（view_file），或照結果裡的成員函式、型別再用一次，不要用名稱猜。
