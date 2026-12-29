"""白話版：給第一次看的人，八張看懂整個系統（使用者 2026-12-25 第八十一次：「這次又改了蠻多的，請幫我重新對齊目前的框架，把相關簡報再重新梳理一次，
要盡量白話的讓讀者看懂，網頁使用跟其他說明簡報都是」）。build_deck.py 在封面與「怎麼看」之後叫它（借用那裡的小工具）。

一張一件事：它是什麼、九個模組、一句話怎麼走（有 --talk 的紀錄時後面接五張「一句話走到 AI」：AI 每一次收到的原文，chain_slides.py）、網頁怎麼用（一張全貌；每一個按鈕在另一份簡報〈網頁使用說明〉）、
邊界（四道圍欄；業界對照在最後一段）、人改的文件、怎麼知道沒改壞、做到哪與接下來。
數字照 deck_data.py 算的（D["five"]、D["frame"]、D["ask"]）；網頁那一張用〈網頁使用說明〉的全貌圖（docs/網頁使用說明/網頁_全貌.png，evals/rmf_sim/page_live.py 拍的；
那邊換了圖，這裡照 PIN 畫的標號要對一次位置）。原本第 0 章的「網頁」「做到哪、接下來」併進這一章（key 沿用 web、five_next）。
"""
import os

from PIL import Image

SHOT = (1500, 950)          # page_live.py 拍的大小；不一樣就停（標號的位置是照這個大小量的）
FULL = os.path.join("..", "網頁使用說明", "網頁_全貌.png")   # 〈網頁使用說明〉的全貌圖（同一張，不另外存一份）
PIN = {                     # 圖上的標號：(號碼, x, y)，單位是圖的像素（跟〈網頁使用說明〉那一張的位置一樣）
    FULL: [(1, 180, 204), (2, 650, 101), (3, 1200, 101), (4, 672, 886), (5, 560, 795), (6, 1010, 29)],
}
NUM = "①②③④⑤⑥⑦⑧⑨"
COUNT = {8: "八", 13: "十三"}   # 這一章幾張（分隔頁、章節名、封面寫的）


def count(D):
    """這一章幾張：八張（這裡的六張＋build_deck.py 的 MOVE 搬進來的〈系統框架〉〈五步〉；第一百一十七次網頁五張縮成一張），有 --talk 的紀錄時多五張「一句話走到 AI」。"""
    return COUNT[8 + (5 if D.get("chain") else 0)]


def slides(B, D):
    """B：build_deck.py 的名稱空間；D：deck_data.py 寫的 JSON。"""
    T, ACTC, MSO_ANCHOR, PP_ALIGN = B["T"], B["ACTC"], B["MSO_ANCHOR"], B["PP_ALIGN"]
    content, divider, section_mark, rect, text, arrow, chip, paras, frame, picture = (
        B[k] for k in ("content", "divider", "section_mark", "rect", "text", "arrow", "chip", "paras", "frame", "picture"))
    HERE, peer = B["HERE"], B["peer_slides"]
    F, A, ask = D["five"], D["five"]["anchors"], D.get("ask")
    mods = {m["dir"]: m for m in D["frame"]["modules"]}
    DOC, RED, PRO, AI, MAN, SYS, OK = ACTC["資料"], T.ACCENT_6, ACTC["程式"], ACTC["AI"], ACTC["人"], ACTC["系統"], T.ACCENT_3

    def more(s, items):
        """右下角的「細節」：[(說法, 跳到哪一張的 key)]。"""
        run = [("細節：", {"size": 10, "color": T.TEXT_2})]
        for k, (say, key) in enumerate(items):
            run += ([("、", {"size": 10, "color": T.TEXT_2})] if k else []) + [(say, {"size": 10, "color": T.ACCENT_1, "link": key})]
        text(s, 5.2, 7.0, 7.05, 0.3, [run], align=PP_ALIGN.RIGHT, margin=0, check=False)

    def shot(s, name, x, y, w, h):
        """網頁的圖放進 (x, y, w, h)，照 PIN 畫上紅底白字的標號。"""
        path = os.path.join(HERE, name)
        size = Image.open(path).size
        assert size == SHOT, f"{name} 是 {size}，標號的位置是照 {SHOT} 量的：換了圖要重對 PIN"
        picture(s, path, x, y, w, h)
        k = min(w / SHOT[0], h / SHOT[1])
        ox, oy = x + (w - SHOT[0] * k) / 2, y + (h - SHOT[1] * k) / 2
        for no, px, py in PIN[name]:
            c = rect(s, ox + px * k - 0.16, oy + py * k - 0.16, 0.32, 0.32, RED, 0.0, radius=0.5)
            paras(frame(c, 0, MSO_ANCHOR.MIDDLE), [[(str(no), {"size": 12, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)

    def notes(s, x, y, w, h, items, size=11):
        """圖右邊的說明：[(號碼或 None, 粗體, 說明)]。"""
        rows = []
        for no, head, say in items:
            lead = [(NUM[no - 1] + " ", {"size": size + 1, "bold": True, "color": RED})] if no else []
            rows.append(lead + [(head, {"size": size, "bold": True}), ("　" + say if say else "", {"size": size - 0.5})])
        text(s, x, y, w, h, rows, size=size, fill=T.TEXT_2, tint=0.93, margin=0.12, after=5, name="說明")

    # ---------------------------------------------------------------- 分隔
    chain = D.get("chain")
    n = count(D)
    section_mark(f"一、全貌　{n}張看懂")
    divider(f"一、全貌：{n}張看懂整個系統", ["第一次看，只看這一段就好；接著是走一次例子、程式對字與 AI 判意思、每一塊的細節（每一張右下角的「細節」點了跳過去）",
                                     "它是什麼 → 九個模組 → 一句話怎麼走" + ("（再五張：AI 每一次收到的原文）" if chain else "")
                                     + " → 網頁怎麼用 → 邊界（四道圍欄）→ 人改的文件 → 怎麼量 → 接下來"], key="plain")

    # ---------------------------------------------------------------- 1. 它是什麼
    s = content("它是什麼：調度系統的 AI 值班助理", key="plain_what",
                sub="你問的、請它盯著的，都由它先查、照手冊做，再用一兩句話說給你聽；顏色＝誰做的（紅＝人、藍＝程式、橘＝AI、灰＝調度系統）")
    text(s, 0.4, 1.65, 2.5, 1.15, [[("你", {"size": 16, "bold": True, "color": MAN})], [("在網頁問一句、按按鈕", {"size": 11})]],
         fill=MAN, tint=0.85, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 4.05, 1.5, 5.0, 2.85, [[("AI 值班助理（這一套）", {"size": 16, "bold": True, "color": PRO})],
                                   [("① 先查：", {"size": 12, "bold": True, "color": PRO}), ("你說到的是什麼、它現在怎樣（程式查）", {"size": 12})],
                                   [("② 照手冊做：", {"size": 12, "bold": True, "color": DOC}), ("手冊寫好做法，程式照著查", {"size": 12})],
                                   [("③ 說一兩句：", {"size": 12, "bold": True, "color": AI}), ("AI 照查到的回答，程式再核對一次", {"size": 12})],
                                   [("手冊沒有的，才讓 AI 自己找", {"size": 10.5, "color": T.TEXT_2})]],
         fill=PRO, tint=0.9, margin=0.15, after=6, anchor=MSO_ANCHOR.MIDDLE, name="助理")
    text(s, 10.2, 1.65, 2.75, 1.15, [[("調度系統", {"size": 16, "bold": True, "color": T.TEXT_1})], [("派車、記事件、看資源", {"size": 11})]],
         fill=SYS, tint=0.75, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 10.2, 3.05, 2.75, 1.15, [[("系統記的事", {"size": 14, "bold": True, "color": T.TEXT_1})], [("車到站、工作做完、要人處理", {"size": 11})]],
         fill=SYS, tint=0.85, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, check=False)
    arrow(s, 2.9, 2.0, 4.05, 2.0)
    arrow(s, 4.05, 2.55, 2.9, 2.55)
    text(s, 2.9, 1.66, 1.15, 0.3, [[("問", {"size": 10, "color": T.TEXT_2})]], align=PP_ALIGN.CENTER, margin=0, check=False)
    text(s, 2.9, 2.6, 1.15, 0.3, [[("一兩句回答", {"size": 10, "color": T.TEXT_2})]], align=PP_ALIGN.CENTER, margin=0, check=False)
    arrow(s, 9.05, 2.2, 10.2, 2.2)
    text(s, 9.05, 1.86, 1.15, 0.3, [[("只讀", {"size": 10, "bold": True, "color": RED})]], align=PP_ALIGN.CENTER, margin=0, check=False)
    arrow(s, 10.2, 3.62, 9.05, 3.62)
    text(s, 9.05, 3.66, 1.15, 0.3, [[("背景盯著", {"size": 10, "color": T.TEXT_2})]], align=PP_ALIGN.CENTER, margin=0, check=False)
    arrow(s, 4.05, 3.62, 2.9, 3.62, dash=True)
    text(s, 0.4, 3.3, 2.5, 0.65, [[("到了、做完：網頁說一聲", {"size": 11, "bold": True, "color": MAN})]], fill=MAN, tint=0.92,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, check=False)
    for k, (head, say, color) in enumerate((("只看、不改", "要改調度系統的（派工、取消、改派），它直接說做不到，請你到調度系統的網頁操作。", RED),
                                            ("答案有出處", "回答下面附系統查到的原文；號碼、名字、時間由程式對過。", PRO),
                                            ("資料不出這台", "用這台主機上的模型（Google 的 Gemma 4，開源）；紀錄只存在這台。", OK))):
        text(s, 0.4 + k * 4.2, 4.6, 4.0, 1.4, [[(head, {"size": 14, "bold": True, "color": color})], [(say, {"size": 11.5})]],
             fill=color, tint=0.9, margin=0.14, after=4, name=head)
    if ask:
        said = " ".join(ask["say"].split())
        text(s, 0.4, 6.2, 12.55, 0.62, [[("例：", {"size": 11.5, "bold": True, "color": MAN}), (f"你問「{ask['ask']}」→ {ask['seconds']:.1f} 秒後回：", {"size": 11.5}),
                                        (said if len(said) <= 72 else said[:72] + "…", {"size": 11.5, "color": AI})]],
             fill=T.TEXT_2, tint=0.94, margin=0.12, anchor=MSO_ANCHOR.MIDDLE, check=False)
    more(s, [("二、走一次：有人問（這一句一站一站走）", "ch1")] if ask else [("四、細節：框架", "ch0")])

    # ---------------------------------------------------------------- 2. 九個模組：第一百零九次併進第四段那張完整的（frame_slides.py 的「系統框架」），
    #                                                                   build_deck.py 的 MOVE 把它搬到這裡；這一張的兩句話那一張的圖例與〈出了問題〉那一張都有
    # ---------------------------------------------------------------- 3. 一句話怎麼走：五步：第一百零九次併進第四段那張「通用的框架」（five_slides.py；白話、例子、最後一句放在那一張的右邊與最下面），
    #                                                                   build_deck.py 的 MOVE 把它搬到這裡
    if chain:
        import chain_slides   # noqa: E402  一句話走到 AI 那五張（同一個資料夾）
        chain_slides.slides(B, chain, more)

    # ---------------------------------------------------------------- 4. 網頁：一張全貌（第一百一十七次：原本五張縮成這一張，使用者「可以」；
    #                                                                   每一個按鈕、每一頁怎麼用在另一份簡報〈網頁使用說明〉，那五張的說明都併進去了）
    s = content("網頁怎麼用：一張全貌，細節看〈網頁使用說明〉", key="web",
                sub="外觀跟調度系統的網頁一樣；這張是接上模擬的調度系統、用 26b 真的問出來的（紅色號碼對照右邊）")
    shot(s, FULL, 0.35, 1.45, 8.45, 5.35)
    notes(s, 9.0, 1.45, 3.98, 5.35, [
        (1, "左邊選單", "對話、記住的事、原始文本；背景（定期檢查、追蹤中）；設定（模型、系統參數、自動接續）"),
        (2, "對話", "你問的、AI 回的；答案下面附系統查到的原文"),
        (3, "執行過程", "系統查了什麼、AI 收到什麼、它為什麼這樣做"),
        (4, "輸入框", "附圖、記住、送出（處理中變「中止」）"),
        (5, "狀態列", "上下文用了幾 %、工作目錄、容器、ROS 2 工作區"),
        (6, "上面一排", "接續的方式、啟用的領域、對話用的模型、深色、連線"),
        (None, "它只看、不改：", "要改調度系統的（派工、取消、改派），它說做不到，請你到調度系統的網頁操作。"),
        (None, "每一個按鈕、每一頁：", "看另一份簡報〈網頁使用說明〉（docs/網頁使用說明/，19 張）：問一句、中止、狀態列、盯著、通知、定期檢查、記住、"
                                "執行過程、原始文本、模型、系統參數、這台主機、沒有模型時、會改東西的先問你。")])
    more(s, ([("二、走一次：有人問", "ch1")] if ask else [("四、細節：框架", "ch0")])
         + ([("背景等", "remind")] if D.get("talk") else []) + [("請它記住", "remember"), ("背景監看在哪個資料夾", "modules_table")])

    # ---------------------------------------------------------------- 10. 邊界：四道圍欄
    s = content("邊界：四道圍欄，業界也是這樣做", key="plain_guard",
                sub="一句話從左到右經過四道：① ② 在 AI 開始做之前，③ 在要動手的時候，④ 在回答送出之前；擋下來的都由程式擋，不靠 AI 自己守規矩")
    gates = [("① 開關", "只開調度系統；關掉的領域與工具，程式不讓用",
              "「列出目前工作目錄下的檔案」→ 程式回「沒有啟用」（找檔案是主 session 自己做的，出廠關著）", "工具給越少越好（OWASP「權限過大」）"),
             ("② 第一關", "AI 先從清單挑「哪一種話、交給哪個領域」；程式限制它能挑的",
              "「S1 到哪了？」→ 調度系統的事；說到手冊寫的字（叫我、跟我說…），程式先把選項縮到那個領域", "進來的話的圍欄、話題圍欄（OpenAI、NVIDIA）"),
             ("③ 會改東西的先停", "調度系統現在只讀；別的會改東西的動作，要你按「對」才做",
              "「把 S1 取消」→ 直接說做不到，請你到調度系統的網頁操作", "會改東西的要人核准（OpenAI、OWASP）"),
             ("④ 核對", "回答裡的號碼、名字、時間，要在查到的資料裡；對不上的退回去改",
              "AI 寫「tb1 在往 137 號點的路上」→ 程式對過，137 在查到的結果裡 ✓", "回答的圍欄（OpenAI）")]
    gw, gg = 2.95, 0.27
    for k, (head, say, eg, peer_name) in enumerate(gates):
        x = 0.37 + k * (gw + gg)
        c = rect(s, x, 1.55, gw, 0.62, RED, 0.0)
        paras(frame(c, 0.06, MSO_ANCHOR.MIDDLE), [[(head, {"size": 15, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)
        text(s, x, 2.25, gw, 2.75, [[(say, {"size": 12.5, "bold": True})], [("例：", {"size": 11.5, "bold": True, "color": MAN}), (eg, {"size": 11.5})],
                                    [("業界叫：", {"size": 11.5, "bold": True, "color": T.ACCENT_1}), (peer_name, {"size": 11.5, "color": T.ACCENT_1})]],
             fill=RED, tint=0.93, margin=0.12, after=8, name=head)
        if k:
            arrow(s, x - gg, 1.86, x, 1.86)
    text(s, 0.37, 5.2, 7.4, 1.65, [[("量到的：", {"size": 12, "bold": True, "color": PRO}),
                                    ("問「現在每台車的電量剩多少？」，修之前 3 次裡有 2 次 AI 挑了「找檔案」（關著）→ 開關擋下來、回「沒有啟用」。圍欄有用，錯在分派。", {"size": 12})],
                                   [("修好了：", {"size": 12, "bold": True, "color": DOC}),
                                    ("手冊加一節〈電量與充電〉、寫上認得的字（#168），沒有加新的機制；網頁走 3 次，3 次都直接答電量。", {"size": 12})]],
         fill=PRO, tint=0.92, margin=0.14, after=6, anchor=MSO_ANCHOR.MIDDLE, name="量到的")
    text(s, 7.97, 5.2, 5.0, 1.65, [[("之後的做法", {"size": 13, "bold": True, "color": RED})],
                                   [("方向跟業界一樣，不再加新的邊界機制；只在量到錯的時候才動，先補手冊的字。", {"size": 12})]],
         fill=RED, tint=0.92, margin=0.14, after=6, anchor=MSO_ANCHOR.MIDDLE, name="之後")
    more(s, [("業界對照（在最後一段）", ("peer", "guardrails"))])
    peer.slide("guardrails")

    # ---------------------------------------------------------------- 11. 人改的文件
    s = content("人改的是文件；程式每個系統都一樣", key="plain_docs",
                sub="換一個系統、加一種問法，改的是左邊的文件；右邊的程式只有通用的零件（讀、串、照做、核對、存檔、等）")
    text(s, 0.37, 1.5, 6.2, 2.75, [[("文件（人寫、人改；換一個系統就換這些）", {"size": 14, "bold": True, "color": DOC})],
                                   [("對話手冊：", {"size": 12, "bold": True}), (f"一句話分成 {len(F['kinds'])} 種（一般對話、問先前的、交給領域…）", {"size": 12})],
                                   [("調度系統的手冊：", {"size": 12, "bold": True}), (f"人問的事 {len(F['asks'])} 節、出了狀況怎麼查 {len(F['books'])} 節；每一節寫人會怎麼說、怎麼查", {"size": 12})],
                                   [("知識拓樸：", {"size": 12, "bold": True}), (f"資料地圖 {F['maps']} 節、流程卡 {F['flows']} 張、事件字典 {F['events']} 種（每個字的意思）", {"size": 12})],
                                   [("技能說明與讀法檔：", {"size": 12, "bold": True}), (f"{F['tools']} 個技能怎麼用；每個欄位從調度系統的哪裡讀", {"size": 12})]],
         fill=DOC, tint=0.9, margin=0.14, after=6, anchor=MSO_ANCHOR.MIDDLE, name="文件")
    text(s, 6.77, 1.5, 6.2, 2.75, [[("程式（每個系統都一樣、算得出對錯）", {"size": 14, "bold": True, "color": PRO})],
                                   [("一句話進來：", {"size": 12, "bold": True}), ("先查名字與狀態 → 列清單給 AI 挑 → 照手冊做 → 核對 → 存檔", {"size": 12})],
                                   [("背景：", {"size": 12, "bold": True}), ("照流程卡一步一步看，到了說一聲", {"size": 12})],
                                   [("AI 只做兩件事：", {"size": 12, "bold": True, "color": AI}), ("聽懂人說什麼、把結果說成人話；手冊沒有的才讓它自己找", {"size": 12})]],
         fill=PRO, tint=0.9, margin=0.14, after=6, anchor=MSO_ANCHOR.MIDDLE, name="程式")
    text(s, 0.37, 4.35, 12.6, 0.45, [[("例：", {"size": 12, "bold": True, "color": MAN}),
                                      ("要讓它會答「電量剩多少」＝手冊加一節（人會怎麼說、認得的字、怎麼查）＋固定的題目加 3～5 題；程式不用改。", {"size": 12})]],
         fill=T.TEXT_2, tint=0.94, margin=0.1, anchor=MSO_ANCHOR.MIDDLE, check=False)
    # 第一百零九次：第四段「換一套系統，換的是這些文件：假的第二個系統走同一套程式」併進來（原本這裡只有一句「怎麼知道程式真的通用」）
    text(s, 0.37, 4.9, 6.2, 2.05, [[("怎麼知道程式真的是通用的", {"size": 11.5, "bold": True, "color": PRO})],
                                   [("測試裡有一個假的第二個系統（倉庫的訂單：架位、揀貨、裝箱），它有自己的資料地圖、流程卡、字典、讀法，"
                                     "用同一套程式追蹤、設提醒、用說的設——程式沒有為它多寫一行。", {"size": 9.5})],
                                   [("完整性檢查擋住 agent_core 裡出現調度系統的事件代碼與車、站的名字（連註解都不行）；評測世界的名字也不能出現在給模型的字裡。", {"size": 9.5})],
                                   [("所以調度系統改了、或要接另一套系統：改或加「四、細節：資料文件」這些文件；程式只有讀、串、照卡走、等、核對這些通用的零件。", {"size": 9.5})]],
         fill=PRO, tint=0.94, margin=0.1, after=4, name="通用")
    text(s, 6.77, 4.9, 6.2, 2.05, [[("領域這一層也一樣（使用者 2026-12-18 定的方向）", {"size": 11.5, "bold": True, "color": DOC})],
                                   [("加一個領域＝在 DOMAIN.md 加一行、寫它的 SKILLS.md（管什麼、不包含什麼、怎麼做）與技能的規格。主對話的「交辦」一節、"
                                     "領域 session 的技能清單都由程式照這些組。", {"size": 9})],
                                   [("「/技能名 參數」（〈mc1〉，2026-12-18 定的）：程式照技能的規格讀參數、經過確認關卡直接執行，不叫 AI；保留的技能、有骨架的技能也一樣。"
                                     "追蹤、提醒是調度系統領域的技能（規格在 tools/，在網頁的背景跑）：加一種背景回報＝寫規格、列進領域的 SKILLS.md，「/」的清單、"
                                     "領域 session 的清單都照這份資料。", {"size": 9})]],
         fill=DOC, tint=0.94, margin=0.1, after=4, name="領域")
    more(s, [("各管什麼、放在哪裡", "five_where"), ("四、細節：資料文件（每一份文件）", "ch4")])

    # ---------------------------------------------------------------- 12. 怎麼量
    s = content("怎麼知道沒改壞：固定的題目，改完就重跑", key="plain_eval",
                sub="規則先寫好才跑；26b 守住的題目掉了一題，就是改壞了，先查清楚再往下；e4b 照跑、只記錄（看 8 GB 的設備能開哪些功能；使用者 2026-12-29）")
    score = "；".join(f"{m.split(':')[-1]} 答對 {a}／{b}" for m, (a, b) in zip(A["models"], A["held_scores"])) if A["models"] else "還沒量"
    cards = [("固定的題目（錨點）", f"手冊的每一節都有題目守著：{A['total']} 題，每題問 {A['runs'] or 3} 次。",
              f"這一版算過不過的 {A['held']} 題（扣掉還在練的、問別的領域的）：{score}"),
             ("第一關", "每一種話、每一個領域都有句子，每句問 3 次，看它分得對不對。", "只開調度系統；問調度系統的句子才算過不過"),
             ("網頁走一輪", "真的網頁、真的模型、模擬的調度系統，從開頭問到通知，每一步拍一張，人一張一張看。", "網頁自己丟的錯也收下來"),
             ("對話三次", "模擬的調度系統跑一個工作包，網頁上接著問、設提醒，從頭到尾跑 3 次。", "答案要對得上調度系統的資料")]
    for k, (head, say, got) in enumerate(cards):
        x, y = 0.37 + (k % 2) * 6.4, 1.55 + (k // 2) * 2.0
        text(s, x, y, 6.2, 1.85, [[(head, {"size": 14, "bold": True, "color": OK})], [(say, {"size": 12})], [(got, {"size": 11, "color": T.TEXT_2})]],
             fill=OK, tint=0.9, margin=0.14, after=5, name=head)
    text(s, 0.37, 5.7, 12.6, 1.15, [[("模型每次答的會有一點不一樣：", {"size": 12, "bold": True}),
                                     ("同一句原封不動重跑幾乎一樣，所以少了幾次，先比對送出去的字；一樣的話換幾個無關的字多跑幾次，量真正的比例。", {"size": 12})],
                                    [("考的只有調度系統的事；", {"size": 11.5, "bold": True, "color": RED}), ("同時問好幾個領域的、別的領域的，先只觀察、不修（使用者 2026-12-24）。", {"size": 11.5})]],
         fill=T.TEXT_2, tint=0.94, margin=0.12, after=4, anchor=MSO_ANCHOR.MIDDLE, check=False)
    more(s, [("錨點那一張", "anchors")])

    # ---------------------------------------------------------------- 13. 做到哪、接下來
    s = content("做到哪、接下來", key="five_next",
                sub="使用者 2026-12-25 定的：邊界這塊收斂到標準就停，往功能做（同一天收斂到了）；12-27 推播收起來，留下定期檢查與追蹤，用說的設合成一個入口")
    asks = "".join(f"〈{a['title']}〉" for a in F["asks"][:2]) + ("…" if len(F["asks"]) > 2 else "")
    cols = [("做好了（先做「讀」）", OK, False, [
                ("人問的：", f"{len(F['asks'])} 種（{asks}）"),
                ("背景：", "盯著工作、到了叫你、做完說一聲；定期看「要人處理」的清單與你加的幾項（用點的、用說的都能加；有開關）"),
                ("網頁：", "對話、定期檢查、在追的工作、記住的事、原始文本、設定頁、領域開關"),
                ("邊界：", "四道圍欄（開關、第一關、會改東西的先停、核對）")]),
            ("邊界收斂好了（12-25）", AI, False, [
                ("「把 S1 取消」：", "在追 S1 時也直接說做不到（#167）"),
                ("「S2 好了跟我說」：", "e4b 不再挑到關著的「自己做」（#167）"),
                ("「電量剩多少」：", "手冊加一節，直接答（#168）"),
                ("評測的假調度系統：", "也對上新版，讀得到電量（#169）"),
                ("記下來、先不做：", "客氣的請求說成問句（#175）、每一節標「問的／要它做事的」（#174）、評測送工作包的新路（#177）")]),
            ("接下來：功能", RED, False, [
                ("1 推播：", "12-27 收起來（調度系統的網頁已經看得到）；程式在 git，可以拿回來用的零件列好了"),
                ("2 定期檢查：", "「要人處理」、某個東西的現況、太久沒動、記了某一種事件；用點的加、用說的設（跟設提醒同一個入口）✓ → 接上操作（先只讀）"),
                ("3 讀更多：", "照調度系統的六層：車、工作、站與交通、交通排程、系統與設定、要人處理的事"),
                ("沒有模型也能用：", "「/」直接叫技能；定期檢查（連新增一項）、追蹤的按鈕不用模型；沒模型時上面一條紅的、照手冊列按鈕 ✓"),
                ("操作：", "先只讀；要改的一律先問人")])]
    for k, (head, color, todo, rows) in enumerate(cols):
        x = 0.37 + k * 4.25
        text(s, x, 1.42, 4.05, 4.3, [[(head, {"size": 16, "bold": True, "color": color})]]
             + [[(a, {"size": 13, "bold": True}), (b, {"size": 13})] for a, b in rows],
             fill=color, tint=0.92, line=color if todo else None, dash=todo, margin=0.16, after=10, name=head)
        if k:
            arrow(s, x - 0.2, 3.57, x, 3.57)
    text(s, 0.37, 5.8, 12.6, 0.45, [[("接下來（第一百一十七次定的）：", {"size": 12, "bold": True, "color": RED}),
                                     ("標準框架", {"size": 12, "color": T.ACCENT_1, "link": "five_std"}), ("——每支技能都有骨架與參數表，分六步改；參數表的「從清單挑」就是", {"size": 12}),
                                     ("選項路由", {"size": 12, "color": T.ACCENT_1, "link": "rules_routes"}), ("；做完才做調度系統的功能", {"size": 12})]],
         fill=RED, tint=0.96, line=RED, dash=True, margin=0.12, anchor=MSO_ANCHOR.MIDDLE, name="接下來")
    text(s, 0.37, 6.33, 12.6, 0.72, [[("收斂到了（2026-12-25）：", {"size": 13, "bold": True, "color": RED}),
                                     ("#167、#168 與量到的三個地方修完，調度系統的四項量測（第一關、固定的題目、對話三次、網頁走一輪）照事先寫的規則全過（程式 89a72c8）；只觀察的那幾項用的假調度系統也對上新版（#169）。邊界的工作停下，開始做功能。", {"size": 13})]],
         fill=RED, tint=0.94, margin=0.12, anchor=MSO_ANCHOR.MIDDLE, name="收斂")
