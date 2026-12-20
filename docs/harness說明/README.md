# harness 系統說明（簡報）

整個 harness 的系統性說明：從主對話一路到領域、技能、手冊、知識拓樸、存檔與回憶，每一塊做什麼、在哪個檔案、讀哪些資料、AI 在哪裡出手。
使用者 2026-12-18 要的：方向定了（專攻調度系統），**邊發展邊更新**。結果說明（某一步做了什麼、量到什麼）照舊放在 `docs/調度系統剪報/`；
這一份講系統本身。

- `harness系統說明.pptx`：簡報。
- 章節：第 0 章（一張圖看全部）、第 1 章（走一次「有人問」；現在還是第一關做好之前錄的那一次，見〈重產〉）、第 4 章（資料：程式以外的文件，
  第一份是對話手冊、第二份是對話知識拓樸；倒數第四張「文件照角色分兩套，中間用兩張清單接起來」是使用者 2026-12-19 定的〈role〉，實線＝現在就有、虛線＝要做，
  做了一步就把那幾格改成實線——第一步（主 session 的第一關）與第一段（問先前的）12-19 做好了；倒數第三張「第一關做好了：人的一句話怎麼走到領域 session」是使用者
  12-19 要的那一條：中間 ①～⑥ 是挑到「領域的事」的那一條、左邊是第一關的 AI 看的三樣、右邊是挑到別的四種與主 session 的上下文；倒數第二張「問先前的怎麼走」
  是第一段：一句「S1 到哪了？」走一次——目錄、載入的那幾行、按鈕與理由照現在的程式算（`deck_data.recall_walk`），AI 挑的與 ④ 回的是第一關的真模型量測裡 26b 這一句第一次真的回的（`--recall`）；接著一張「主 session 的 AI：同一個模型分三次叫」是使用者 12-19 第九次問的：第一關、照那幾行答、主對話各看到什麼、多長多快、結果都記進主 session 的對話）、第 8 章（看圖：保留的技能——一個例子四站、
  量到的數字、地圖、用現在的調度系統再看一次的結果〈v1〉（現在部署的地圖、網頁的即時地圖、一個例子，附實際的圖）、
  修了再量（收尾）、使用者規劃的用法、還沒解決的）已經有；第 2 章（背景等）、第 3 章（系統推來）、
  第 5 章（存檔與回憶：#編號、收據、工作的資料夾、壓縮與回顧）、第 6 章（守門）、第 7 章（怎麼長大）照同一個版面陸續補。
- 版面跟調度系統剪報一樣：顏色是誰做的（程式／AI／系統／人），一站一張（最上面一排是整條路、左邊三格：誰叫它／讀了哪些文件／交給下一站）；
  AI 的站右邊是 AI 收到的（每一則多少字、從哪裡來）、回覆格式、AI 回的，後面接全文（顏色是字的種類、[編號] 是來源）與「每一格程式拿去做什麼」
  ——做法照 git `c292e5e^:docs/流程剪報/`（根因分析的流程剪報，已經收起來）。

## 檔案

| 檔案 | 做什麼 |
|---|---|
| `capture.py` | 第 1 章的紀錄：起模擬的調度系統跑 S1，車接下工作包時照網頁同一條路問一句，另外把每一次送給模型的全文與回的原文記下來（`logs/model_calls.jsonl`）；寫到 `evals/results/<時間>_harness_<模型>/`（不進版控） |
| `deck_data.py` | 照現在的程式與文件算出簡報要的 檔案:行號、數字與原文，寫成一個 JSON；要引用的那一行在程式裡找不到就停（簡報不會寫到不存在的程式）；順便畫知識拓樸的圖 |
| `framework.py` | 第 0 章「程式框架與所有文件」的資料（`deck_data.py` 叫它）：程式分 12 組、文件分 21 類，誰叫誰、誰讀哪一份、誰寫哪個存檔、人看的文件寫哪一塊；每一條都在程式裡找得到那一行才算（找不到就停），給 AI 的字誰讀照程式裡的檔名找；新的程式檔或文件沒分到組也停 |
| `ask_data.py` | 第 1 章的資料（`deck_data.py --ask` 叫它）：capture.py 錄的那一次 → 十二站；AI 收到的每一段照現在的 `prompts/` 與 `skills_system/` 一行一行對出來源，對不到的算程式填的 |
| `build_deck.py` | 簡報（python-pptx）：封面、怎麼看、第 0 章（含「程式框架與所有文件」那一張圖：直接用投影片的方塊與線畫，可以在 PowerPoint 裡改；後面三張表是每一條的出處）、第 4 章（最後一張〈role〉的圖也是投影片的方塊與線）；小工具（字寬、折行、框、表、連結、分節、主題色）照抄 `docs/調度系統剪報/build_deck.py`，改一邊記得看另一邊 |
| `ask_slides.py` | 第 1 章的投影片（`build_deck.py` 叫它） |
| `vision_data.py` | 第 8 章的資料（`deck_data.py` 叫它）：例子、數字與限制照 `docs/視覺模態說明.md` 的原文與表（欄位或句子變了就停），圖用它附的；程式的位置與給 AI 的字照現在的 `vision/zoom.py`、`prompts/vision/zoom.md` 找；「最新的格式」讀模擬錄的那一次的網頁 API 與地圖套件（`site_map` 在暫存的資料夾讀一次，只取數字）；〈v1〉的結果照那份文件 5.1 的表、規則、看起來與例子，圖用 5.1 寫的結果目錄（`evals/results/look_*`）裡存的：A 在模型重框時看的局部圖上畫它的框，B 只裁地圖那一塊、圈出車，加車頭的近照，模型第一眼看的整頁把頁首寫地圖檔名的那一格塗灰（實際的地圖與網頁截圖使用者 2026-12-19 同意放；檔名不放）；這些圖寫在 JSON 旁邊的 `<JSON 檔名>_v1/`；修了再量照那份文件 5.2 最後「修四個之後量的」的表與表後面的幾條（表要五欄） |
| `vision_slides.py` | 第 8 章的投影片（`build_deck.py` 叫它） |
| `知識拓樸.puml`、`知識拓樸.png` | 資料地圖的每一節與「關係」（`deck_data.py` 照地圖重畫） |

## 重產

```bash
cd ~/Coding_agnet
# 1. 第 1 章的紀錄（要 docker 與 Ollama；同一時間不要跑別的用 Ollama 的評測、別的模擬）：約 2 分鐘
~/aiagent_venv_env/.venv/bin/python -B docs/harness說明/capture.py --model gemma4:26b
# 2. 簡報的資料（引用的程式行現找；圖用本機的 PlantUML）
~/aiagent_venv_env/.venv/bin/python -B docs/harness說明/deck_data.py <scratchpad>/deck.json --ask evals/results/<時間>_harness_gemma4-26b \
    --perf evals/results/<時間>_<tag> --recall evals/results/gate_<時間>
# 3. 簡報
~/tools/pptx_venv/bin/python docs/harness說明/build_deck.py <scratchpad>/deck.json
```

- 程式改了行號：只要重跑 2、3（紀錄不用重錄）。
- 第 4 章「主 session 的 AI：同一個模型分三次叫」的長度與時間用 `--perf` 給的那一次主對話評測（每一次叫模型的 perf：第一關 `gate`、照那幾行答 `gate_answer`、主對話 `main`，各取中位數）；沒給就只寫什麼時候、看到什麼、回什麼（照現在的程式），不寫數字。結果目錄不進版控，換機器要一起搬。
- 第 4 章「問先前的怎麼走」AI 挑的與 ④ 回的用 `--recall` 給的那一次第一關的真模型量測（`evals/gate/run.py`）：26b「S1 到哪了？」第一次照先前的答到了的那一次；那一次載入的那幾行跟現在的程式算的不一樣（背景那幾行或拓樸改了）就停下來，要重量。沒給就用格式的例子。
- 第 4 章與第 8 章「最新的格式」用模擬錄的那一次：`--run <那一次>`；沒給就用 `--ask` 那一次錄的，再沒有就用最新的一次。
- 改了看圖的程式、量了新的數字：先改 `docs/視覺模態說明.md`（數字、圖），再重跑 2、3。
- 第 8 章〈v1〉的圖要 `docs/視覺模態說明.md` 5.1 寫的那三個結果目錄（`evals/results/look_*`，不進版控，換機器要一起搬），不在就停；
  重量了（`evals/rmf_sim/look.py`）先改 5.1 的數字與目錄名，再重跑 2、3。
- 改了 `prompts/`、技能說明、主對話或領域 session 的流程：重錄（1），AI 收到的全文、每一格才是現在的樣子。
  `ask_data.py` 核對這一次是「主對話 → 領域 session 選領域、選技能、填參數、回報 → 主對話」六次呼叫，不是就停：流程變了，十二站要跟著改。
  **第一關（2026-12-19）之後還沒重錄**：照 12-20 的第三版（主 session 是第一層），重錄的那一次會是「主 session 的第一次回覆（挑一種、寫 goal）→ 程式照 goal 寫交辦單
  （不叫模型）→ 領域 session … → 主對話」，`ask_data.py` 會停；要先把第一次回覆加成一站、拿掉「主對話寫交辦單」那一站（`doc/待辦清單.md` #97）。
- **第三版（12-20）之後第 4 章第一關那三張還是第二版**（「第一關做好了」「問先前的怎麼走」「同一個模型分三次叫」：第一關與照那幾行答是另外叫的短呼叫）：
  `deck_data.py` 的 `ai_calls`、`recall_walk`、`main_calls` 指著已經拿掉的 `gate.ask`、`gate.recall`、`gate_schema`，`gate.settle` 也多了人說的話，
  產生到那裡會停。第三版量完（`evals/gate/run.py`、主對話評測）再照量的那一次一起改成「同一段對話裡多問一兩次」，跟 #97 一起做。
- `build_deck.py` 印的 `WARN ... 可能放不下` 是偏保守的估計，要以轉出來的為準。

## 邊發展邊更新

- 加了一塊（新的背景程式、新的 AI 出手的地方）：`deck_data.py` 的 `parts()`、`ai_calls()` 各加一列。
- 加了一份資料（新的讀法檔、手冊、卡）：`deck_data.py` 的 `data_items()` 加一項。
- 加了程式檔或文件：`framework.py` 會停在沒分到組的那幾個——放進 `CODE`（程式）、`RUNTIME`（程式讀的）或 `HUMAN`（人看的）的一組；
  新的一組另外要在 `build_deck.py` 的 `POS`（程式那一層的第幾格）或 `H_ORDER`（人看的那一排）給位置。程式改了誰叫誰、讀哪裡：
  改 `framework.py` 的 `FLOWS`、`READS`、`WRITES`（那一行的字）；給 AI 的字誰讀不用改，照檔名自己找。
- 補一章：照第 1 章（一個真的例子、一站一張）做；那一章的資料寫在 `<章>_data.py`、投影片寫在 `<章>_slides.py`，封面的章節表把它改成有。

## 看版面

這台沒有 LibreOffice，用容器轉成 PDF 再看（做法同 `docs/調度系統剪報/README.md`〈看版面〉）：

```bash
docker build -t lo-render - <<'EOF'
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libreoffice-impress fonts-noto-cjk fontconfig \
    && rm -rf /var/lib/apt/lists/*
EOF
docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -v "$PWD/docs/harness說明":/work lo-render \
    soffice --headless --convert-to pdf --outdir /work /work/harness系統說明.pptx
```

- 轉出來的 PDF 看完就刪，映像用完也刪（`docker image rm lo-render`）。字型在容器裡換成 Noto Sans CJK TC，寬度差一點。
