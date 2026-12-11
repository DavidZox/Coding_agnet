# 報告_框架還是模型

旁觀模式「卡住的是框架，還是模型？」的測試報告（2026-12-11）。之後要改內容或加新的測試結果時，照下面做，不用重寫。

| 檔案 | 是什麼 |
|---|---|
| `報告.md` | 文字版的報告：背景、外面的觀察（業界、學界）、做法、結果、分析、限制、下一步、資料來源 |
| `框架還是模型.pptx` | 簡報（11 頁，每頁有講者備註）；`make_deck.py` 產生，不要手改（改了下次產生會蓋掉） |
| `data.json` | 簡報用的數字：每一組（模型＋做法）已知／未知說對幾次、每一件的 ○△×、時間、自動評分一致幾件；`collect.py` 產生 |
| `collect.py` | 從評測結果（`evals/results/` 底下各輪的 `runs.jsonl`、`review.jsonl`）算出 `data.json` |
| `make_deck.py` | 產生簡報：文字都在最上面的 `CONTENT`，數字讀 `data.json` |
| `preview.py` | 把簡報畫成圖片、列出可能超出框的字（約略的畫法，不是 PowerPoint 的） |

## 環境

這台沒有 PowerPoint、LibreOffice、Node.js，簡報用 python-pptx 產生，裝在專用的環境（不動 harness 的 `~/aiagent_venv_env`）：

```bash
python3 -m venv ~/report_venv && ~/report_venv/bin/pip install python-pptx==1.0.2 defusedxml
```

## 重做

```bash
cd ~/Coding_agnet/報告_框架還是模型
~/report_venv/bin/python collect.py                     # 結果目錄還在時才需要；不在了就用現有的 data.json
~/report_venv/bin/python make_deck.py                   # 寫出 框架還是模型.pptx
~/report_venv/bin/python preview.py 框架還是模型.pptx /tmp/預覽   # 看圖；最後一行是檢查的結果
```

## 常見的修改

- **改字**：只改 `make_deck.py` 的 `CONTENT`（每一頁一段：標題、內容、講者備註）。數字寫成 `{base_open}` 這種的會自動帶入。
- **加一組（模型或做法）**：`collect.py` 的 `SETS` 加一行（代號、標籤、模型、結果目錄的樣式、做法），結果要先用 `evals/rehearsal/review.py add`
  判完；`make_deck.py` 用代號挑要畫的（`COMPARE`＝換模型的比較那兩頁、`CONTENT["variants"]["rows"]`、`CONTENT["small"]["rows"]`），
  新的模型在 `GPU`、`ACTIVE`、`SHORT` 補上。31b 完整評測那一句改 `FULL_EVAL`、`FULL_EVAL_SHORT`。
- **加一頁**：照 `slide_*` 的寫法加一個函式、放進 `SLIDES`；位置用同一套（標題 `TITLE_Y`、內容從 `BODY_Y` 開始、邊界 `M`）。
- 改完一定跑 `preview.py`：最後一行要是「沒有看到超出框的字或超出投影片的東西」，再看一次圖。

## 注意

- 字型用微軟正黑體（Windows 的 Office 都有）；`preview.py` 用 Noto Sans CJK TC 代替量寬度，中文字寬一樣、英數字略有差別，所以框都留了一點空。
- 預覽圖裡標點偶爾在行首，是預覽沒做中文斷行規則；PowerPoint 會自己處理。
- `evals/results/` 不進版控，結果目錄刪掉之後 `data.json` 就是唯一留下的數字。
