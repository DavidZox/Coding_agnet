# 調度系統剪報

- `調度系統剪報說明.pptx`：一個工作包從送出到做完，背景的程式一站一站怎麼走。封面之後先一張白話（「背景怎麼替你盯著一個工作包」：四步、全部是程式、只讀、多快；使用者 2026-12-25 第八十一次「要盡量白話的讓讀者看懂」），第一次看看那一張與「整條路」就好；最後是新版調度系統給得出什麼（規劃書第 15 節的六層，每一層一個例子、現在做到哪）與做到哪、接下來（紅字＝提案）。最上面一排是整條路（這一站亮起來，點一站跳過去），左邊三格是誰叫它（程式的檔案:行號）、
  讀了哪些文件（不是程式）、交給下一站，右邊是這一站讀到與做出來的原文。例子是模擬調度系統錄的一次（劇本 S1：一個兩站的工作包、一台模擬車）：
  1. 送出工作包（劇本代替在網頁按的人）；
  2. 系統記下每一件事（事件資料庫：一張表、一個時鐘、一直往上加的編號）；
  3. 照編號往後讀（`agent_core/retrieval/eventdb.py`；像收信：每秒拿一次、一次最多 5 筆、拿滿了接著拿、記下拿到第幾號）；
  4. 每一筆查事件字典（代碼的意思，從調度系統的參考表產生）；
  5. 照流程卡〈工作包〉走這一包（卡上十步，每一步等一種或幾種之一的事件代碼；第一步「自己開」是調度系統自己開的工作包才有，S1 從送出開始；`agent_core/retrieval/flowcards.py`）；
  6. 每一秒寫車在哪（導航拓樸＋資源監控 → 一句話；`agent_core/retrieval/places.py`）；
  7. 追的時候每秒記住每一台（狀態記憶，`agent_core/retrieval/livestate.py`）：只在有追的時候讀；
  8. 照流程卡追這一包（`agent_core/background/tracking.py`、`agent_core/background/track.py`）：怎麼開始、一行進度怎麼來、整趟的幾則原文、每一步多快寫上、網頁上長這樣、資料庫重建了也接著追；
  9. 人點的時機到了另外說（提醒）：時機怎麼列、到了說一次、等不到也說一次、網頁上長這樣、用自己的話設（程式先對，對不出來才請 AI 從程式列的挑，人按「對」才等）。
  第 1～5 站是事件這條路，第 6、7 站是網頁這條路，追蹤把兩條接起來，提醒掛在追蹤上。後面是怎麼量的、多快、六層、做到哪與接下來、附錄（引用的程式與文件）。
- 人問問題（車在哪、工作包走到哪…）怎麼走，在系統說明簡報（`docs/harness說明/`），這裡只講背景的程式。
- `deck_data.py`、`web_shot.py`、`build_deck.py`：重產用的腳本。不是專案的程式，評測不會複製它們。

## 怎麼重產

在專案的根目錄（要 docker 與 Chrome；錄一次約 2 分鐘，見 `evals/rmf_sim/README.md`）：

```bash
PY="$HOME/aiagent_venv_env/.venv/bin/python -B"
# 1. 錄（程式的做法或調度系統的版本改了才要）：一般的三次、用說的設三次、資料庫重建一次；句子的評測每個模型 3 次
$PY evals/rmf_sim/sim.py run s1
$PY evals/rmf_sim/sim.py run s1 --say gemma4:26b
$PY evals/rmf_sim/sim.py run s1 --rebuild
$PY evals/rmf_sim/remind_ask.py --model gemma4:26b --runs 3
# 2. 把 deck_data.py 上面的 RUN、RUNS、SAY_RUNS、REBUILD_RUN、ASK_EVALS 換成錄好的名稱，再拆成一個 JSON（放哪裡都可以；截圖寫在它旁邊）
$PY docs/調度系統剪報/deck_data.py /tmp/dispatch_deck.json
# 3. 排成簡報：寫到 docs/調度系統剪報/調度系統剪報說明.pptx
~/tools/pptx_venv/bin/python docs/調度系統剪報/build_deck.py /tmp/dispatch_deck.json
```

- 紀錄在 `~/cah_eval/rmf_sim/runs/<時間>/`（不進版控）：`meta.json`、`events.jsonl`、`api/`（拓樸、每一秒的即時狀態）、`tracking/`（追蹤跟著跑寫的每一則）、
  `tracking_web/`（網頁跟著跑：每 0.2 秒讀到的狀態、網頁自己的存檔）。
- `deck_data.py` 用現在的程式把那一次重算一遍（事件字典、流程卡、每一秒的位置、追蹤與提醒的重播、改成取消的那一次、網頁的核對），跟錄下來的 `meta.json` 對，
  對不上就停下來：程式改了做法，先 `sim.py check <那一次>`；紀錄裡的步驟名字是舊的，就重錄。投影片上的句子拆成「從哪裡來」的幾段，接不回原句也會停。
- 「錄過的每一次重播」只算跟 `RUN` 同一版調度系統的。「多快」從 `RUNS` 三次錄下來的離線算；資源監控多久重算、網頁多久重讀從那一次建置用的調度系統程式讀（只用 git 讀）。
- 網頁的截圖：照 `sim.WEB_COPY` 複製一份專案到暫存的資料夾，在那裡開真的網頁伺服器、照紀錄的時間重播、用無頭的 Chrome（`evals/browser.py`）拍，拍到的字要跟伺服器給的一樣；
  不動專案的 `logs/`。用說的設那幾張，AI 那一步用那一次存的回答（原話與程式列的時機要跟錄的一樣，不一樣就停）。
- 程式與文件的行號照函式名稱、標題找：程式改了，重產就跟著變；改了名字找不到就停。投影片的文字與版面寫在 `build_deck.py`。
- 要先有 `~/tools/pptx_venv`（python-pptx 1.0.2）：`python3 -m venv ~/tools/pptx_venv && ~/tools/pptx_venv/bin/pip install python-pptx==1.0.2`。

## 看版面

這台沒有 LibreOffice，用容器轉成 PDF，再一張一張看（字有沒有超出框、有沒有疊在一起）：

```bash
docker build -t lo-render - <<'EOF'
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libreoffice-impress fonts-noto-cjk fontconfig \
    && rm -rf /var/lib/apt/lists/*
EOF
docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -v "$PWD/docs/調度系統剪報":/work lo-render \
    soffice --headless --convert-to pdf --outdir /work /work/調度系統剪報說明.pptx
```

- 轉出來的 PDF 看完就刪，映像用完也刪（`docker image rm lo-render`，約 900 MB）。
- 簡報的字型是 Microsoft JhengHei；容器裡換成 Noto Sans CJK TC，寬度差一點。紀錄裡的表情符號轉出來是方框，PowerPoint 裡正常。
- `build_deck.py` 印的 `WARN ... 可能放不下` 是偏保守的估計，要以轉出來的為準。
