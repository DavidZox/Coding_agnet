# 流程剪報

- `流程剪報說明.pptx`：問題或推來的事件，一站一站實際長什麼樣子——手冊、地圖、AI 每一步看到的與回的、程式撈的與核對的，都是從實際的紀錄剪的原文，附行號。
- `知識拓樸.puml`、`知識拓樸.png`：資料地圖的每一節與連線（程式讀地圖畫的）。
- `topology.py`、`deck_data.py`、`build_deck.py`：重產用的腳本。不是專案的程式，評測不會複製它們。

## 怎麼重產

在專案的根目錄：

```bash
# 1. 拓樸圖（地圖改了才要）：寫 知識拓樸.puml，再用本機的 PlantUML 產生 知識拓樸.png
~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/topology.py
# 2. 從紀錄剪原文，寫成一個 JSON（放哪裡都可以）
~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/deck_data.py /tmp/deck_data.json
# 3. 排成簡報：寫到 docs/流程剪報/流程剪報說明.pptx
~/tools/pptx_venv/bin/python docs/流程剪報/build_deck.py /tmp/deck_data.json
```

- 換別次的紀錄：改 `deck_data.py` 上面的 `RB`、`RB1`、`RB26`、`RA`，跟那一件的判定 `D2_VERDICT`。
- 行號照標題與函式名稱找：手冊、地圖、程式改了，剪的還是同一段，行號跟著變。投影片的文字與版面寫在 `build_deck.py`。
- 要先有這些：
  - `evals/results/` 裡那幾次的紀錄（不進版控）；
  - `~/cah_eval/rehearsal/shift_e`（E5 那一站用修正後的程式重算）；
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
- 紀錄裡的表情符號（🔌、❌）轉出來是方框，PowerPoint 裡正常。
