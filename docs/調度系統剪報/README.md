# 調度系統剪報

- `調度系統剪報說明.pptx`：調度系統的資訊統整（規劃書第 1 階段）一站一站走，跟根因分析的流程剪報同一個版面（流程剪報 2026-12-18 整理 repo 時收起來，見 `doc/收起來的部分.md`）：
  最上面一排是整條路（這一站亮起來，點一站跳過去），左邊三格是誰叫它（程式的檔案:行號）、讀了哪些文件（不是程式）、交給下一站，
  右邊是這一站讀到與做出來的原文。例子是 12.7 模擬調度系統錄的一次 S1（一個兩站的工作包，一台模擬車；追蹤、提醒與網頁跟著跑的那一次）：
  1. 送出工作包（S1 由劇本代替在網頁按的人）；
  2. 系統記下每一件事（事件資料庫：一張表、一個時鐘、一直往上加的編號；這一包走過九步的那幾筆）；
  3. 照編號往後讀（`agent_core/eventdb.py`；像收信：每秒拿一次、一次最多 5 筆、拿滿了接著拿、記下拿到第幾號）；
  4. 每一筆查事件字典（代碼的意思，從調度系統的參考表產生）；
  5. 照流程卡〈工作包〉走這一包（九步就是九種事件代碼；`agent_core/flowcards.py`）；
  6. 每一秒寫車在哪（導航拓樸＋資源監控 → 一句話；`agent_core/places.py`）：一句話怎麼來、四個時間點、整趟每一秒、兩站之間的那 2 秒；
  7. 追的時候每秒記住每一台（狀態記憶，`agent_core/livestate.py`）：只在有追的時候讀，資料是幾點的也記著；
  8. 照流程卡追這一包（`agent_core/tracking.py`）：怎麼開始、一行進度怎麼來、整趟的幾則原文與做完的通知、每一步多快寫上、
     網頁上長這樣（`web_app/track.py`；照那一次的紀錄重播進真的網頁拍的兩張：往第 2 站的路上、走完，附網頁量的三次）；
  9. 人點的時機到了另外說（提醒，`agent_core/tracking.py` 的 `options`、`Tracker.remind`、`_reminded`）：時機怎麼列（流程卡的「提醒」一行 × 這一包的每一站）、
     到了說一次（那一次四個時機的原文與差幾秒）、等不到也說一次（紀錄改成第 1 站到站之後取消的那一次重播）、網頁上長這樣（照紀錄重播進真的網頁拍的三張：
     按「⏰ 提醒我」列出的那一排、點了在等、到了另外一則）；接著「用說的設」三張（提醒第二段〈st4r2〉算穩之後，2026-12-18 使用者「1.依你建議處理」）：
     打一句「/remind 第二站車一到就跟我說」→ 程式先對、對不出來才叫 AI 從程式列的挑 → 「對嗎？」按鈕 → 到了附原話（實際跑三次 `SAY_RUNS`，照第一次重播進真的網頁拍的三張）；
     AI 收到什麼、回什麼（system 與 user 的全文、格式只允許的那幾個編號）；怎麼量的（16 句 × 三個模型各 3 次，`ASK_EVALS`，答案跑之前寫）。
  提醒那幾張後面一張「第 8 站：資料庫重建了也接著追」（待辦 #83〈st4d〉算穩之後，2026-12-18 使用者「4.可以」）：例子是模擬上實際重建的那一次（18:41，`REBUILD_RUN`）——
  從刪掉起每一刻（重新連上、唯讀帳號建好、追蹤說的每一則）、讀不到的那幾秒網頁上「車在哪」照樣更新、多快，與錄過的每一次改號重播。
  整條路是兩條：第 1～5 站是事件這條路（跟著這一包走到第幾步），第 6、7 站是網頁這條路（問的當下讀網頁、幾毫秒寫好一句，不用等事件走完；追的時候每秒記住）；
  第 8 站追蹤把兩條路接起來（2026-12-18 追蹤第一段做好之後加第 7、8 站；第二段（網頁）算穩之後第 8 站加網頁那一張、例子換成 08:44 那一次）；
  第 9 站提醒掛在追蹤上（2026-12-18 提醒第一段算穩之後加，例子換成 16:10 那一次：有點提醒的那一次）；
  量的時候第 5 站切的段當答案（2026-12-18 使用者看了「96 秒」以為要等那麼久，改成這樣畫）。
  後面是怎麼量的（位置、追蹤、提醒各一張：規則與三次的數字；提醒另外寫錄過的每一次重播）、多快（讀網頁、寫一句、網頁的資料多舊、車變了到句子對上）、還沒做的與 AI 在哪裡出手、附錄（引用的程式與文件）。
- `deck_data.py`、`web_shot.py`、`build_deck.py`：重產用的腳本。不是專案的程式，評測不會複製它們。
- 2026-12-17 使用者定的：調度系統的部分每一步都比照流程剪報的版面做簡報；之後每一步（追蹤、提醒…）做完，照同一個版面加站、換紀錄重產。

## 怎麼重產

在專案的根目錄：

```bash
# 1. 錄一次 S1（要換成現在的程式時才跑；要 docker，約 2 分鐘）：見 evals/rmf_sim/README.md
~/aiagent_venv_env/.venv/bin/python -B evals/rmf_sim/sim.py run s1
# 2. 把 deck_data.py 上面的 RUN（一站一站走的那一次，要有追蹤、提醒與網頁跟著跑）、RUNS（位置量的那三次）、TRACK_RUNS（追蹤量的那三次）、
#    WEB_RUNS（網頁量的那三次）、REMIND_RUNS（提醒量的那三次）、REBUILD_RUN（資料庫重建的那一次：sim.py run s1 --rebuild）、SAY_RUNS（用說的設實際跑的三次：sim.py run s1 --say）、
#    ASK_EVALS（evals/rmf_sim/remind_ask.py 三個模型的結果資料夾）換成錄好的資料夾名稱，再拆成一個 JSON（放哪裡都可以；網頁的截圖寫在它旁邊：
#    追蹤的兩張在 <名字>_web/、提醒的三張在 <名字>_remind/、用說的設的三張在 <名字>_say/，要有 Chrome）
~/aiagent_venv_env/.venv/bin/python -B docs/調度系統剪報/deck_data.py /tmp/dispatch_deck.json
# 3. 排成簡報：寫到 docs/調度系統剪報/調度系統剪報說明.pptx
~/tools/pptx_venv/bin/python docs/調度系統剪報/build_deck.py /tmp/dispatch_deck.json
```

- 紀錄在 `~/cah_eval/rmf_sim/runs/<時間>/`（不進版控）：`meta.json`、`events.jsonl`、`api/before/topology.json`、`api/live.jsonl`、`tracking/<編號>/`（追蹤跟著跑寫的每一則）、`tracking_web/`（網頁跟著跑：每 0.2 秒讀到的狀態、網頁自己的存檔）。
- `deck_data.py` 用現在的程式重算一次——事件字典的核對（`sim.against_dictionary`）、照流程卡走（`sim.against_flow`）、每一秒的位置
  （`sim.against_places`）、追蹤（實際跑寫的每一則照現在的量法再核對 `sim.against_tracking`，用現在的程式照紀錄的時間重播一次 `sim.replay`，寫在暫存的資料夾）、提醒（設了哪些、各說了沒、多快；紀錄改成取消的那一次也重播一次，
  `sim.against_cancel`）、網頁跟著跑的（照現在的量法再核對 `sim.against_web`）——跟那一次錄的 `meta.json` 對不上就停下來：程式改了做法，先 `sim.py check <那一次>` 或換新的紀錄。
  提醒量的三次與「錄過的每一次重播」取自各自的 `meta.json`（`sim.py check` 照現在的量法重算、寫回的）。
  流程卡每一步對到的那一筆事件照代碼與時間找，要剛好一筆；四個時間點（出發前、往第一站的路上、兩站之間、做完）照同樣的切段與不判的時間挑，
  每一句拆成「從哪裡來」的幾段，接不回原句就停。跟著讀的數字取自那一次的紀錄（要連資料庫，重產時不重跑）。
- 「多快」從 RUNS 三次錄下來的離線算：讀網頁＝每秒紀錄相鄰兩次開始的時間差減 1 秒；網頁的資料多舊＝網頁自己給的 `age_sec`；寫一句＝照每一秒的紀錄
  重算 `places.describe`（20 次取中位，跑這支的電腦）；車變了到句子對上＝每一個切換之後第一次對上新的一段（跟量法同一種寫法）。資源監控多久重算、
  網頁多久重讀從那一次建置用的調度系統程式讀（`sim.git`，只讀；找不到就停）。
- 網頁的截圖：`deck_data.py` 照 `sim.WEB_COPY` 複製一份專案到暫存的資料夾，在那裡跑 `web_shot.py`（追蹤、提醒各一次）——開真的網頁伺服器（`web_app`），追蹤換成照那一次的紀錄重播
  （錄下來的資料庫 `sim.Recorded`、那一秒錄的網頁、重播的時鐘，跟 `sim.replay` 一樣），在對話框打「/track <名字>」，停在第 8 站拆開看的那一刻與走完後 2 秒，
  用無頭的 Chrome（`evals/browser.py`）拍對話那一欄。網頁上的每一則要跟伺服器那時給的一樣、走完那張要有完成的通知，不一樣就停。
  提醒那一次加 `--remind 2:到站`（`sim.REMIND_AT`）：那個時機列出來時按「⏰ 提醒我」、拍輸入框上面那一排（按鈕的字要跟伺服器列的一樣）、點它，
  再拍在等的那一刻與到了之後（「⏰ 等」那一行、另外一則「⏰ 提醒」要跟重播說的一樣，不一樣就停）。
  用說的設那一次加 `--say`（`SAY_RUNS` 的第一次）：在那一次說的那一刻打「/remind <原話>」，AI 那一步換成照錄的那一次回（原話與程式列的時機要跟錄的一樣、挑的那一行要剛好一行，
  不一樣就停），拍「對嗎？」那一則與按鈕那一排、按「對」，再拍到了之後附「你說：…」的那一則。`ASK_EVALS` 的句子要跟現在的 `evals/rmf_sim/remind_ask.json` 一樣。網頁伺服器的存檔寫在複製的那一份，用完就刪，不動專案的 `logs/`。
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
- 簡報的字型是 Microsoft JhengHei；容器裡換成 Noto Sans CJK TC，寬度差一點。
- 紀錄裡的表情符號轉出來是方框，PowerPoint 裡正常。
- `build_deck.py` 印的 `WARN ... 可能放不下` 是偏保守的估計，要以轉出來的為準。
