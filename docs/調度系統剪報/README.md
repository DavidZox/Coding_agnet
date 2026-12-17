# 調度系統剪報

- `調度系統剪報說明.pptx`：調度系統的資訊統整（規劃書第 1 階段）一站一站走，跟根因分析的 [流程剪報](../流程剪報/README.md) 同一個版面：
  最上面一排是整條路（這一站亮起來，點一站跳過去），左邊三格是誰叫它（程式的檔案:行號）、讀了哪些文件（不是程式）、交給下一站，
  右邊是這一站讀到與做出來的原文。例子是 12.7 模擬調度系統錄的一次 S1（一個兩站的工作包，一台模擬車）：
  1. 送出工作包（S1 由劇本代替在網頁按的人）；
  2. 系統記下每一件事（事件資料庫：一張表、一個時鐘、一直往上加的編號；這一包走過九步的那幾筆）；
  3. 照編號往後讀（`agent_core/eventdb.py`；像收信：每秒拿一次、一次最多 5 筆、拿滿了接著拿、記下拿到第幾號）；
  4. 每一筆查事件字典（代碼的意思，從調度系統的參考表產生）；
  5. 照流程卡〈工作包〉走這一包（九步就是九種事件代碼；`agent_core/flowcards.py`）；
  6. 每一秒寫車在哪（導航拓樸＋資源監控 → 一句話；`agent_core/places.py`）：一句話怎麼來、四個時間點、整趟每一秒、兩站之間的那 2 秒。
  後面是怎麼量的（規則與三次的數字）、還沒做的與 AI 在哪裡出手、附錄（引用的程式與文件）。
- `deck_data.py`、`build_deck.py`：重產用的腳本。不是專案的程式，評測不會複製它們。
- 2026-12-17 使用者定的：調度系統的部分每一步都比照流程剪報做簡報；之後每一步（追蹤、提醒…）做完，照同一個版面加站、換紀錄重產。

## 怎麼重產

在專案的根目錄：

```bash
# 1. 錄一次 S1（要換成現在的程式時才跑；要 docker，約 2 分鐘）：見 evals/rmf_sim/README.md
~/aiagent_venv_env/.venv/bin/python -B evals/rmf_sim/sim.py run s1
# 2. 把 deck_data.py 上面的 RUN（一站一站走的那一次）、RUNS（量的那三次）換成錄好的資料夾名稱，再拆成一個 JSON（放哪裡都可以）
~/aiagent_venv_env/.venv/bin/python -B docs/調度系統剪報/deck_data.py /tmp/dispatch_deck.json
# 3. 排成簡報：寫到 docs/調度系統剪報/調度系統剪報說明.pptx
~/tools/pptx_venv/bin/python docs/調度系統剪報/build_deck.py /tmp/dispatch_deck.json
```

- 紀錄在 `~/cah_eval/rmf_sim/runs/<時間>/`（不進版控）：`meta.json`、`events.jsonl`、`api/before/topology.json`、`api/live.jsonl`。
- `deck_data.py` 用現在的程式重算一次——事件字典的核對（`sim.against_dictionary`）、照流程卡走（`sim.against_flow`）、每一秒的位置
  （`sim.against_places`）——跟那一次錄的 `meta.json` 對不上就停下來：程式改了做法，先 `sim.py check <那一次>` 或換新的紀錄。
  流程卡每一步對到的那一筆事件照代碼與時間找，要剛好一筆；四個時間點（出發前、往第一站的路上、兩站之間、做完）照同樣的切段與不判的時間挑，
  每一句拆成「從哪裡來」的幾段，接不回原句就停。跟著讀的數字取自那一次的紀錄（要連資料庫，重產時不重跑）。
- 程式與文件的行號照函式名稱、標題找：程式改了，重產就跟著變；改了名字找不到就停。投影片的文字與版面寫在 `build_deck.py`。
- 要先有 `~/tools/pptx_venv`（python-pptx 1.0.2）：`python3 -m venv ~/tools/pptx_venv && ~/tools/pptx_venv/bin/pip install python-pptx==1.0.2`。

## 看版面

跟流程剪報一樣：這台沒有 LibreOffice，用容器轉成 PDF 再一張一張看（做法與映像見 [流程剪報的 README](../流程剪報/README.md)〈看版面〉；
這裡的檔名換成 `調度系統剪報說明.pptx`、資料夾換成 `docs/調度系統剪報`）。轉出來的 PDF 看完就刪，映像用完也刪。
`build_deck.py` 印的 `WARN ... 可能放不下` 是偏保守的估計，要以轉出來的為準。
