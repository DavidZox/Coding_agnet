# 流程剪報

- `流程剪報說明.pptx`：一件事怎麼從推來（或你問）走到回覆，一站一站：誰叫它（程式的檔案:行號）、讀了哪些文件（不是程式）、
  AI 收到的全文（顏色標種類、編號標來源）、回覆格式、AI 回的、程式拿回來做什麼。三條路：路線一（手冊查到原因，演練的 C1）、
  路線二（手冊沒查到原因，D2）、入口 A（你在對話裡問，真實專案評測的 doc_sched_iter）。原文都取自實際的紀錄。
  每一個 AI 的站後面一張「AI 回的每一格」：格式規定（照 schema 產生）、這一次寫的（照紀錄）、程式拿去做什麼（附程式的行號）、接到哪一站的哪一段；
  回覆格式裡有、卻沒有說明的格，deck_data.py 會停下來。
  **整份串起來**：每一條路先一張「整條路怎麼串起來」（哪一站寫的哪幾格交給後面哪幾站；推來的內容、手冊、資料地圖送到哪幾站；同一段對話框起來），
  每一站的第一張是「從哪裡來、接到哪裡」（三欄：左邊這一站收到的每一樣從哪一站來、多少字，右邊交出去的每一格接到哪一站）。最上面那一排、
  藍色底線的字、三欄裡的每一格都可以點，跳到那一站（放映時點；編輯畫面 Ctrl＋點）。從哪裡來照全文每一段的出處標籤算（`deck_data.FROM_LABEL`；
  認不出就停下來），接到哪裡照每一格的「接到哪裡」與程式的站「交給下一站」寫的「第 N 站」，兩邊互相補齊（`deck_data.connect`）。
  總覽之後是資料地圖（知識拓樸）一章，照路線二的順序走：推來那一刻系統給了哪兩樣
  （事件、快照）、地圖怎麼寫、拓樸圖、地圖檔＋那一刻的快照怎麼變成給 AI 看的那一份（三欄；只放筆數與種類的值，deck_data.py 核對跟快照一致）、
  地圖進到上下文的兩條路（render、stops）、AI 看了地圖寫猜測、往下一層時程式才照「關係」一筆一筆連、照「影響」找到原因。
- `知識拓樸.puml`、`知識拓樸.png`：資料地圖的每一節與連線（程式讀地圖畫的；簡報的附錄用）。
- `capture.py`、`rerender.py`、`deck_data.py`、`build_deck.py`、`topology.py`：重產用的腳本。不是專案的程式，評測不會複製它們。

## 怎麼重產

在專案的根目錄：

```bash
# 1. 入口 A 的紀錄（要換成現在的程式時才跑；要 Ollama）：照真實專案評測重跑一題，另外記下每一次送給 AI 的全文
~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/capture.py --model gemma4:26b --only doc_sched_iter
# 1b. 路線一第 11 站「現在的程式組的回覆」（回覆的組法改了才要；不叫模型）：用現在的程式重放 f3 的紀錄、只重組回覆
~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/rerender.py evals/results/20261215_book76_rerender_jia
# 2. 拓樸圖（地圖改了才要）：寫 知識拓樸.puml，再用本機的 PlantUML 產生 知識拓樸.png
~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/topology.py
# 3. 從紀錄拆出每一站，寫成一個 JSON（放哪裡都可以）
~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/deck_data.py /tmp/deck_data.json
# 4. 排成簡報：寫到 docs/流程剪報/流程剪報說明.pptx
~/tools/pptx_venv/bin/python docs/流程剪報/build_deck.py /tmp/deck_data.json
```

- **現在的簡報是 f3 的紀錄（2026-12-15 推來之前改了什麼之前的程式）**：程式改過之後 `deck_data.py` 重算手冊會停在「手冊重算的跟那一次不一樣」（推來那一刻修正了），往下一層也不再列管這種事件的節——下一批量完換新的紀錄、改 `PROMPTS_AT`，再重產。
- 用哪幾次的紀錄：`deck_data.py` 上面的 `RC`（路線一）、`RD`（路線二）、`RA`（入口 A，capture.py 寫的那一個資料夾）、`RJ`（rerender.py 寫的那一個資料夾）。
  `PROMPTS_AT` 是那幾次的紀錄用哪一版的 `prompts/` 送出去的（commit；拆全文照那一版的範本，從 git 讀）：提示檔之後改了也拆得回，換紀錄時一起改。
- rerender.py 重放那一次的紀錄：乾淨的那幾次回紀錄裡 AI 回的原文（送出去的 system、user 要跟紀錄一字不差），交辦照順序用那一次的 job；給模型看的字改過就不能用（會停下來說哪裡不一樣）。
- AI 收到的全文怎麼拆：照 `prompts/` 的範本比對——範本的字一段、程式填的值一段，值再標從哪裡來（推來的、手冊、地圖、程式查的、
  AI 前一站寫的…）；沒有精確寫法的幾則（執行結果、交回的說明、主 session 的 system）一行一行找寫法一樣的範本行。
  拆好的段接起來一定要等於原文，拆不回就停下來、寫明是哪一則從哪裡開始對不上（紀錄跟 `PROMPTS_AT` 不是同一版的提示時會這樣：改 `PROMPTS_AT`，或換新的紀錄）。
- 前面一站已經完整列過、一字不差的一大段，後面只寫「跟第幾站一字不差」（程式比對過才省略）。
- 程式與文件的行號照函式名稱、標題找：程式改了，重產就跟著變。投影片的文字與版面寫在 `build_deck.py`，每一站的說明寫在 `deck_data.py`。
- 要先有這些：
  - `evals/results/` 裡那幾次的紀錄（不進版控）；
  - `~/tools/plantuml/`（拓樸圖）；
  - `~/tools/pptx_venv`（python-pptx 1.0.2）。不見了就重建：
    `python3 -m venv ~/tools/pptx_venv && ~/tools/pptx_venv/bin/pip install python-pptx==1.0.2`。

## 看版面

這台沒有 LibreOffice，用容器轉成 PDF，再一張一張看（字有沒有超出框、有沒有疊在一起）：

```bash
docker build -t lo-render - <<'EOF'
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libreoffice-impress fonts-noto-cjk fontconfig \
    && rm -rf /var/lib/apt/lists/*
EOF
docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -v "$PWD/docs/流程剪報":/work lo-render \
    soffice --headless --convert-to pdf --outdir /work /work/流程剪報說明.pptx
```

- 轉出來的 PDF 看完就刪，映像用完也刪（`docker image rm lo-render`，約 900 MB）。
- 簡報的字型是 Microsoft JhengHei；容器裡換成 Noto Sans CJK TC，寬度差一點。
- 紀錄裡的表情符號（🔌、⛔）轉出來是方框，PowerPoint 裡正常。
