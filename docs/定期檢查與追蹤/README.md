# 定期檢查與追蹤（簡報）

背景替人盯著的兩支程式的白話說明，與下一步的計畫：推來的事件為什麼收起來（2026-12-27，第九十八、九十九次）、留下的定期檢查（`agent_core/background/checks.py`：盯一個條件，成立與解除時說）
與追蹤（`agent_core/background/tracking.py`：跟著一件工作照流程卡走，到了叫你）哪裡不一樣、各走一次真的例子、業界怎麼做、為什麼讓 AI 只從程式列的選單挑、
「用說的設」（一個入口、兩個引擎；第一百次做好）怎麼走、量到多少、沒過的那一句、之後怎麼接上操作。使用者 2026-12-27 第九十九次要的：「目前你分析的部分也請用簡報說明清除，比照之前的做法」。

網頁上怎麼操作（定期檢查那一頁、開關、追蹤中）在 harness 系統說明的白話版（`docs/harness說明/`）；收起來的推來的事件與它的舊簡報在 git 5a259be（`doc/收起來的部分.md` 第 4 節）。

- 五段：先看結論 → 推來的事件為什麼收、收到哪裡與可以拿回來用的零件 → 兩支哪裡不一樣（對照表、追蹤走一次、定期檢查走一次、怎麼接起來）
  → 業界怎麼做、為什麼 AI 只從選單挑 → 用說的設（一個入口兩個引擎、四句話真的走一次、量到多少、沒過的那一句）→ 接下來（之後接上操作）與等你決定。
- 版面、顏色跟 harness 系統說明一樣（顏色是誰做的）；圖都用投影片的方塊與線畫，在 PowerPoint 裡改得動。每一頁最下面「程式在哪」是檔名:行號。

## 檔案

| 檔案 | 做什麼 |
|---|---|
| `定期檢查與追蹤.pptx` | 簡報（16 張） |
| `deck_data.py` | 照現在的程式、內容與錄好的資料算出簡報要的事實，寫成一個 JSON：程式在哪（要指的那一行照字找行號，找不到就停）、讀法檔的 checks 與 check_add 兩節（內建的幾項、可以盯的選單）、`config.py` 的數字；定期檢查走一次＝車斷線那一段照 `incidents.replay_checks` 重播（加上兩項你加的，不用 docker、不叫 AI）；追蹤走一次＝`evals/rmf_sim/page_live.py` 最新一次的 `report.md`；用說的設＝`evals/rmf_sim/watch_ask.py` 每個模型最新一次的結果（`evals/results/watch_ask_*_<模型>`：每一種句子幾次對、AI 看到幾行、沒過的那一次）、四句話走一次（`CARDS`：watch_ask.json 的第幾句）、錄好的七段用說的跟用點的比（`incidents.said_vs_clicked`；重播時說的那兩句是 `SAID_SHOW`）；收起來的那幾支在 git 5a259be 各幾行 |
| `build_deck.py` | 投影片（python-pptx）：只排版、寫白話，事實都照 JSON；小工具照抄 `docs/harness說明/build_deck.py`，改一邊記得看另一邊；字可能放不下時印 `WARN`。JSON 裡沒有的幾個數字寫在程式的開頭（舊的用說的設提醒 remind_ask、七段比的結果、換 10 種字再問、暫存區試的「只列句子說到的東西的條件」；設計筆記 2.305），重量了要改 |
| `網頁_追蹤.png` | 第 6 張的截圖（1500×950）：`deck_data.py` 從那一次 page_live 複製的 `14_通知_完成.png`，`build_deck.py` 切提醒與做完那兩則（切的位置照 1500×950 量的，圖的大小不一樣就停） |

## 什麼時候重產、怎麼重產

改了 `agent_core/background/`（行號、規則）、讀法檔的 checks 與 check_add 兩節或 `config.py` 那幾個數字，重產一次；改了網頁，跑過 `page_live.py` 之後也重產（截圖跟著換）：

```
~/aiagent_venv_env/.venv/bin/python -B docs/定期檢查與追蹤/deck_data.py <JSON> [錄好的一段的資料夾] [page_live 的那一次的資料夾]
~/tools/pptx_venv/bin/python docs/定期檢查與追蹤/build_deck.py <JSON>
```

- JSON 放 session 的暫存區，不進版控。不給資料夾時用車斷線（`offline`）最新錄的一段（`evals/rmf_sim/incidents.py run offline` 錄的，要有每秒的清單）與最新一次有「通知：提醒」的 page_live。
- 產生後轉成 PDF 打開看一次中文與版面（LibreOffice；做法同 `docs/harness說明/README.md`〈看版面〉），有 `WARN` 的那一頁特別看；PDF 與映像看完就刪。
- 第 11～14 張是第一百次做好、量完的（做了什麼、量到多少、沒過的那一句）；待辦 #195、#196 定了、改了再量，第 13、14、16 張跟著改。
