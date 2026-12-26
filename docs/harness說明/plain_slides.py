"""白話版：給第一次看的人，十三張看懂整個系統（使用者 2026-12-25 第八十一次：「這次又改了蠻多的，請幫我重新對齊目前的框架，把相關簡報再重新梳理一次，
要盡量白話的讓讀者看懂，網頁使用跟其他說明簡報都是」）。build_deck.py 在封面與「怎麼看」之後叫它（借用那裡的小工具）。

一張一件事：它是什麼、九個模組、一句話怎麼走（有 --talk 的紀錄時後面接五張「一句話走到 AI」：AI 每一次收到的原文，chain_slides.py）、網頁怎麼用（六張）、
邊界（四道圍欄，後面接一張業界對照）、人改的文件、怎麼知道沒改壞、做到哪與接下來。
數字照 deck_data.py 算的（D["five"]、D["frame"]、D["ask"]）；網頁的圖：前三張是 evals/rmf_sim/page_live.py 拍的，背景那三張是 web_back.py 拿錄好的一段重播拍的
（網頁改了重拍、換圖，圖上的標號照 PIN 的位置畫：換了圖要對一次位置）。原本第 0 章的「網頁」「可以調的」「做到哪、接下來」三張併進這一章（key 沿用 web、web_params、five_next）。
"""
import os

from PIL import Image

SHOT = (1500, 950)          # page_live.py 拍的大小；不一樣就停（標號的位置是照這個大小量的）
PIN = {                     # 圖上的標號：(號碼, x, y)，單位是圖的像素
    "網頁_對話.png": [(1, 330, 343), (2, 230, 450), (3, 230, 535), (4, 230, 764), (5, 1210, 101), (6, 196, 123)],
    "網頁_提醒.png": [(1, 110, 405), (2, 228, 766), (3, 228, 412), (4, 228, 676)],
    "網頁_系統參數.png": [(1, 726, 383), (2, 1329, 438), (3, 330, 526), (4, 196, 511)],
    "網頁_背景通知.png": [(1, 230, 198), (2, 230, 290), (3, 830, 384), (4, 230, 453), (5, 400, 500), (6, 230, 593), (7, 200, 250)],
    "網頁_推來的事件.png": [(1, 1345, 99), (2, 965, 318), (3, 880, 377), (4, 1010, 567), (5, 244, 591), (6, 1125, 636), (7, 1466, 690)],
    "網頁_定期檢查.png": [(1, 505, 231), (2, 545, 318), (3, 760, 440), (4, 1424, 275), (5, 196, 395), (6, 1335, 99)],
}
NUM = "①②③④⑤⑥⑦⑧⑨"
COUNT = {13: "十三", 18: "十八"}   # 這一章幾張（分隔頁、章節名、封面寫的）


def count(D):
    """這一章幾張：十三張，有 --talk 的紀錄時多五張「一句話走到 AI」。"""
    return COUNT[13 + (5 if D.get("chain") else 0)]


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
    section_mark(f"白話版　{n}張看懂")
    divider(f"白話版：{n}張看懂整個系統", ["第一次看，只看這一章就好；後面幾章是細節（每一張右下角的「細節」點了跳過去）",
                                     "它是什麼 → 九個模組 → 一句話怎麼走" + ("（再五張：AI 每一次收到的原文）" if chain else "")
                                     + " → 網頁怎麼用 → 邊界（四道圍欄）→ 人改的文件 → 怎麼量 → 接下來"], key="plain")

    # ---------------------------------------------------------------- 1. 它是什麼
    s = content("它是什麼：調度系統的 AI 值班助理", key="plain_what",
                sub="你問的、調度系統推來的，都由它先查、照手冊做，再用一兩句話說給你聽；顏色＝誰做的（紅＝人、藍＝程式、橘＝AI、灰＝調度系統）")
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
    text(s, 10.2, 3.05, 2.75, 1.15, [[("推來的事", {"size": 14, "bold": True, "color": T.TEXT_1})], [("車到站、工作做完、出事", {"size": 11})]],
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
    more(s, [("第 1 章（這一句一站一站走）", "ch1")] if ask else [("第 0 章", "ch0")])

    # ---------------------------------------------------------------- 2. 九個模組
    s = content("像機器人一樣分九塊：一塊一個資料夾", key="plain_modules",
                sub="上面一排是一句話走的順序；下面三塊在旁邊幫忙。橘色的兩塊是 AI 出手的地方，其他都是程式")
    row1 = ["interface", "retrieval", "main_session", "domain_session", "execution", "verification"]
    bw, gap = 1.93, 0.2
    for k, d in enumerate(row1):
        m, x = mods[d], 0.37 + k * (bw + gap)
        color = AI if d in ("main_session", "domain_session") else PRO
        text(s, x, 1.55, bw, 2.45, [[(m["name"], {"size": 14, "bold": True, "color": color})], [(f"像機器人的{m['robot']}", {"size": 10.5, "color": T.TEXT_2})],
                                    [(m["say"], {"size": 10.5})]], fill=color, tint=0.88, margin=0.1, after=4, name=m["name"])
        if k:
            arrow(s, x - gap, 2.75, x, 2.75)
    for k, d in enumerate(("background", "records", "common")):
        m = mods[d]
        text(s, 0.37 + k * 4.25, 4.25, 4.05, 1.35, [[(m["name"], {"size": 14, "bold": True, "color": PRO}), (f"　像機器人的{m['robot']}", {"size": 10.5, "color": T.TEXT_2})],
                                                    [(m["say"], {"size": 10.5})]], fill=PRO, tint=0.92, margin=0.1, after=3, name=m["name"])
    text(s, 0.37, 5.95, 12.6, 0.85, [[("出了問題，照順序一層一層看存檔：", {"size": 12, "bold": True}), ("檢索 → 主 session → 領域 session → 技能 → 核對，就知道該改哪一個資料夾。", {"size": 12})],
                                     [("換一個系統：", {"size": 12, "bold": True, "color": DOC}), ("這九塊的程式不動，換的是它們讀的文件（後面〈人改的是文件〉那一張）。", {"size": 12})]],
         fill=T.TEXT_2, tint=0.94, margin=0.12, after=3, anchor=MSO_ANCHOR.MIDDLE, check=False)
    more(s, [("系統框架那四張", "modules")])

    # ---------------------------------------------------------------- 3. 一句話怎麼走：五步
    q = ask["ask"] if ask else "S1 到哪了？"
    part = ask["part"] if ask else "工作包走到哪"
    s = content(f"一句話怎麼走：都是同樣五步（例：「{q}」）", key="plain_five",
                sub="不管是你問的、還是調度系統推來的，都走這五步；紫＝手冊與知識拓樸寫的（人改）、藍＝程式做的、橘＝AI 做的")
    steps = [("1", "分到哪一件事", AI, "程式先查你說到的名字；AI 從清單挑「是哪一種事、交給哪個領域」",
              f"「S1」是工作包 → 調度系統的事 → 手冊〈{part}〉"),
             ("2", "缺了才問人", PRO, "看不出是哪一個、對到好幾個，才列按鈕問你", "不缺，不用問"),
             ("3", "照手冊做", DOC, "手冊寫好「這種事怎麼查」，程式照著查；AI 不用挑工具", f"程式照〈{part}〉查 S1"),
             ("4", "要用到才查知識", DOC, "工作有哪幾步、每個字的意思（流程卡、事件字典），由程式讀", "流程卡：工作包有哪幾步，走到哪一步"),
             ("5", "手冊沒有才讓 AI 找", AI, "照技能清單一步一步找；比較慢、比較容易錯", "這一句不用")]
    cw, cg = 2.38, 0.17
    for k, (no, name, color, say, eg) in enumerate(steps):
        x = 0.37 + k * (cw + cg)
        c = rect(s, x, 1.55, cw, 0.75, T.TEXT_1, 0.0)
        paras(frame(c, 0.06, MSO_ANCHOR.MIDDLE), [[(f"{no}　{name}", {"size": 13, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)
        text(s, x, 2.4, cw, 1.85, [[(say, {"size": 11.5})]], fill=color, tint=0.88, margin=0.12, anchor=MSO_ANCHOR.MIDDLE, name=name)
        text(s, x, 4.35, cw, 1.15, [[("例：", {"size": 10.5, "bold": True, "color": MAN}), (eg, {"size": 10.5})]], fill=MAN, tint=0.93, margin=0.1,
             anchor=MSO_ANCHOR.MIDDLE, name="例")
        if k:
            arrow(s, x - cg, 1.92, x, 1.92)
    done = f"{ask['seconds']:.1f} 秒、叫 AI {ask['calls']} 次" if ask else ""
    text(s, 0.37, 5.7, 12.6, 1.1, [[("最後：", {"size": 12.5, "bold": True}), ("AI 照查到的寫一兩句 → 程式核對號碼與名字都在查到的結果裡 → 回給你，下面附原文", {"size": 12.5}),
                                    (f"（這一次 {done}）" if done else "", {"size": 11, "color": T.TEXT_2})],
                                   [("手冊寫的跟程式做的分開：", {"size": 11.5, "bold": True, "color": DOC}),
                                    ("手冊（人改）寫「該怎麼做」；程式讀它、照做、核對；AI 只在要挑、要說的時候出手。", {"size": 11.5})]],
         fill=T.TEXT_2, tint=0.94, margin=0.12, after=4, anchor=MSO_ANCHOR.MIDDLE, check=False)
    more(s, ([("AI 每一次收到什麼（下一張）", "plain_chain")] if chain else []) + [("通用的五步", "five"), ("哪一步看哪一本手冊", "five_walk")])
    if chain:
        import chain_slides   # noqa: E402  一句話走到 AI 那五張（同一個資料夾）
        chain_slides.slides(B, chain, more)

    # ---------------------------------------------------------------- 4. 網頁（一）：問一句
    s = content("網頁怎麼用（一）：問一句，答案下面附原文", key="web",
                sub="外觀跟調度系統的網頁一樣；這一張是接上模擬的調度系統、用 26b 真的問出來的（紅色號碼對照右邊）")
    shot(s, "網頁_對話.png", 0.35, 1.45, 8.45, 5.35)
    notes(s, 9.0, 1.45, 3.98, 5.35, [
        (1, "你問的", "用平常的話問，例：現在每台車都在什麼位置？"),
        (2, "回答", "一兩句，先回你問的那件事"),
        (3, "系統查到的原文", "答案是照這些說的；號碼、名字程式對過"),
        (4, "「不是問這個」", "照手冊答的不對，按一下改讓 AI 自己找"),
        (5, "執行過程", "查了什麼、AI 收到什麼、為什麼這樣挑"),
        (6, "左邊選單", "對話、記住的事、原始文本（手冊的原文）；背景的兩項（推來的事件、定期檢查，看（四）～（六））；在追的工作；模型、系統參數"),
        (None, "隨時可以停：", "處理中「送出」會變成「中止」，按一下就停。"),
        (None, "沒有模型時：", "對話上面一條紅的；打一般的一句話，程式先查名字、照手冊列「/」指令當按鈕，點了跟自己打一樣（不叫 AI）。")])
    more(s, [("第 1 章（這一句一站一站走）", "ch1")] if ask else [("第 0 章", "ch0")])

    # ---------------------------------------------------------------- 5. 網頁（二）：盯著、到了叫你
    s = content("網頁怎麼用（二）：請它盯著，到了叫你", key="web_remind",
                sub="說「幫我盯著 S1，第二站到了跟我說」→ 程式列出要等的時機、你按「對」→ 到了，網頁說一聲（附你的原話）")
    shot(s, "網頁_提醒.png", 0.35, 1.45, 8.45, 5.35)
    notes(s, 9.0, 1.45, 3.98, 5.35, [
        (1, "追蹤中", "在追的工作走到第幾站，每秒更新"),
        (2, "提醒", "到了說一聲，附你當時說的話；等不到也會說"),
        (3, "要改調度系統的", "例：「把 S1 取消」→ 直接說做不到，請你到調度系統的網頁操作"),
        (4, "記住的事", "「幫我記住：S1 是急件」，之後說到 S1 就附上"),
        (None, "等的時候不叫 AI：", "程式照工作的流程一步一步看；只有用說的設提醒、程式對不出是哪一個時，才請 AI 從程式列的挑。")])
    more(s, ([("第 2 章（設提醒走一次）", "ch2")] if D.get("talk") else []) + [("請它記住", "remember")])

    # ---------------------------------------------------------------- 6. 網頁（三）：開關與設定
    s = content("網頁怎麼用（三）：開哪些領域、用哪個模型", key="web_params",
                sub="照調度系統的「系統參數」：出廠的值寫在程式裡，改過的只存一個檔（logs/settings.json），換版本、換主機都帶得走")
    shot(s, "網頁_系統參數.png", 0.35, 1.45, 8.45, 5.35)
    notes(s, 9.0, 1.45, 3.98, 5.35, [
        (1, "啟用的領域", "亮的才會用；出廠只開調度系統。按一下開或關，存了馬上生效"),
        (2, "主 session 自己做", "找檔案、看資料夾、跑這台的指令這些；出廠關著"),
        (3, "連線", "調度系統、事件資料庫、Ollama 在哪；帳號密碼不放這裡"),
        (4, "模型", "對話用哪一個模型，換了馬上生效"),
        (None, "問到關著的：", "程式直接回「沒有啟用」，不查、也不叫 AI。"),
        (None, "換主機：", "最上面「檢查」一次列出每一樣好了沒、沒好怎麼修。")])

    # ---------------------------------------------------------------- 7～9. 網頁（四）～（六）：背景看到的（web_back.py 重播一段錄好的拍的）
    s = content("網頁怎麼用（四）：背景看到的，對話裡一件一則", key="web_pushed",
                sub="調度系統記了要注意的事、或「要人處理」的清單變了，程式整理好放進對話，題目再交給 AI 答（④a）；這三張是接 AI 之前、拿模擬的錄的一段（tb1 離線約 70 秒）重播拍的")
    shot(s, "網頁_背景通知.png", 0.35, 1.45, 8.45, 5.35)
    notes(s, 9.0, 1.45, 3.98, 5.35, [
        (1, "定期檢查：多了", "調度系統的「要人處理」清單多了一件"),
        (2, "推來的一件：最上面一行", "幾點開始、開著（橘）還是結束了（灰）、合成幾筆、說到哪些東西；同一件之後原地更新，所以排在它出來的那時候"),
        (3, "一筆一行", "調度系統記的，換成白話；說到同一台車、同一站或同一個工作包的合成一件"),
        (4, "要確認的（Excel 寫的）", "這種事該去看什麼；寫在事件表上，人改"),
        (5, "看推來的事件", "跳到那一頁（下一張）"),
        (6, "定期檢查：解除", "那一件不在清單上了，附上列了多久"),
        (7, "左邊「背景」", "兩個開關：開著才在對話裡說；關著照樣看、照樣記，到那一頁看得到。下面一行是今天幾件、清單上現在幾件"),
        (None, "AI 的那一段：", "卡片上的每一題，程式先查好事實、交給 AI 答、核對過才接在那一題下面（④a）；這張是接 AI 之前拍的，現在的樣子看〈推來的事件與定期檢查〉第 30 張。")])
    more(s, [("背景監看在哪個資料夾", "modules_table")])

    s = content("網頁怎麼用（五）：「推來的事件」那一頁", key="web_pushed_page",
                sub="上面是合成的每一件（開關關著也在這裡），下面是決定哪些事件算「推來」的那張表（Excel，人改）；這張是同一件結束之後拍的")
    shot(s, "網頁_推來的事件.png", 0.35, 1.45, 8.45, 5.35)
    notes(s, 9.0, 1.45, 3.98, 5.35, [
        (1, "重新讀取", "用 Excel 改了表、存檔後按一下；藍色那行是讀的結果，寫錯的那一列標紅、不拿來用"),
        (2, "這張表", "檔名、幾點改的、幾列；下一行：今天幾件、開著幾件、自動推播開了沒"),
        (3, "一件一張", "跟對話裡的是同一件"),
        (4, "結束", "車不在「要人處理」的清單上了，或工作包做完了，再等 1 分鐘沒有新的才算；10 分鐘都沒有新的紀錄寫「收起來了」"),
        (5, "為什麼合在一起", "按開來看每一筆為什麼合進來"),
        (6, "找", "打字找；按「車」「工作包」「系統」只看那一類"),
        (7, "事件表", "一列一種事件：條件、白話、要問 AI 的那一題；粗體的欄程式會讀，其他給人看；「今天推來」＝今天對到幾次"),
        (None, "合成 4 筆，下面卻有 5 行：", "筆數只算推來的（WARN、ERROR）；「工作包完成」那一行是程式補的，讓你知道它結束了。")], size=10.5)

    s = content("網頁怎麼用（六）：「定期檢查」那一頁", key="web_checks",
                sub="每 5 秒看一次調度系統自己的「要人處理」清單，跟上一次比，有新的、解除的才說（程式做的，不叫 AI）")
    shot(s, "網頁_定期檢查.png", 0.35, 1.45, 8.45, 5.35)
    notes(s, 9.0, 1.45, 3.98, 5.35, [
        (1, "內建的這一項", "看什麼（調度系統自己算好的「要人處理的」，它的網頁總覽也照這個列）、多久一次、什麼時候說（只是告知的不說）"),
        (2, "最後一次", "幾點讀的、清單上幾件、跟上一次比有沒有變；下面是現在清單上的每一件"),
        (3, "最近的變化", "新的在上面；一件一行：哪一種狀況、等級、車、工作包；解除的附上列了多久；開關關著時的也記在這裡"),
        (4, "現在看", "不等下一次，馬上讀一次；在對話框打 /check 也可以"),
        (5, "左邊的開關", "開著才在對話裡說；下面一行是幾項、清單上現在幾件"),
        (6, "＋ 新增一項", "用點的加你自己的：某個東西的現況（例：tb1 的電量低於 30 才說）、太久沒動（例：工作包停在同一步超過 10 分鐘）；"
                       "按鈕從系統現在的名單與讀法檔列的，不叫 AI；對話框打 /check add 也是這一組；加好的一項一張卡片，可以關、改、移除"),
        (None, "內建的寫在哪：", "讀法檔的 checks 一節（人改，「原始文本」那一頁看得到），不在這一頁改。"),
        (None, "怎麼判的：", "另一份簡報〈推來的事件與定期檢查〉；用說的加、交給 AI 定期看的是之後的 ④b。")], size=10.5)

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
    more(s, [("業界對照（下一張）", ("peer", "guardrails"))])
    peer.slide("guardrails")

    # ---------------------------------------------------------------- 11. 人改的文件
    s = content("人改的是文件；程式每個系統都一樣", key="plain_docs",
                sub="換一個系統、加一種問法，改的是左邊的文件；右邊的程式只有通用的零件（讀、串、照做、核對、存檔、等）")
    text(s, 0.37, 1.55, 6.2, 3.85, [[("文件（人寫、人改；換一個系統就換這些）", {"size": 15, "bold": True, "color": DOC})],
                                    [("對話手冊：", {"size": 13, "bold": True}), (f"一句話分成 {len(F['kinds'])} 種（一般對話、問先前的、交給領域…）", {"size": 13})],
                                    [("調度系統的手冊：", {"size": 13, "bold": True}), (f"人問的事 {len(F['asks'])} 節、系統推來的事 {len(F['books'])} 節；每一節寫人會怎麼說、怎麼查", {"size": 13})],
                                    [("知識拓樸：", {"size": 13, "bold": True}), (f"資料地圖 {F['maps']} 節、流程卡 {F['flows']} 張、事件字典 {F['events']} 種（每個字的意思）", {"size": 13})],
                                    [("技能說明與讀法檔：", {"size": 13, "bold": True}), (f"{F['tools']} 個技能怎麼用；每個欄位從調度系統的哪裡讀", {"size": 13})]],
         fill=DOC, tint=0.9, margin=0.16, after=10, anchor=MSO_ANCHOR.MIDDLE, name="文件")
    text(s, 6.77, 1.55, 6.2, 3.85, [[("程式（每個系統都一樣、算得出對錯）", {"size": 15, "bold": True, "color": PRO})],
                                    [("一句話進來：", {"size": 13, "bold": True}), ("先查名字與狀態 → 列清單給 AI 挑 → 照手冊做 → 核對 → 存檔", {"size": 13})],
                                    [("背景：", {"size": 13, "bold": True}), ("照流程卡一步一步看，到了說一聲", {"size": 13})],
                                    [("AI 只做兩件事：", {"size": 13, "bold": True, "color": AI}), ("聽懂人說什麼、把結果說成人話；手冊沒有的才讓它自己找", {"size": 13})]],
         fill=PRO, tint=0.9, margin=0.16, after=10, anchor=MSO_ANCHOR.MIDDLE, name="程式")
    text(s, 0.37, 5.6, 12.6, 1.25, [[("例：", {"size": 13, "bold": True, "color": MAN}),
                                     ("要讓它會答「電量剩多少」＝手冊加一節（人會怎麼說、認得的字、怎麼查）＋固定的題目加 3～5 題；程式不用改。", {"size": 13})],
                                    [("怎麼知道程式真的通用：", {"size": 12.5, "bold": True, "color": DOC}),
                                     ("測試裡有一個假的第二個系統（倉庫的訂單），用同一套程式，程式沒有為它多寫一行。", {"size": 12.5})]],
         fill=T.TEXT_2, tint=0.94, margin=0.12, after=4, anchor=MSO_ANCHOR.MIDDLE, check=False)
    more(s, [("各管什麼、放在哪裡", "five_where"), ("第 4 章（每一份文件）", "ch4")])

    # ---------------------------------------------------------------- 12. 怎麼量
    s = content("怎麼知道沒改壞：固定的題目，改完就重跑", key="plain_eval",
                sub="規則先寫好才跑；守住的題目掉了一題，就是改壞了，先查清楚再往下")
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
                sub="使用者 2026-12-25 定的：邊界這塊收斂到標準就停，往功能做（同一天收斂到了）；順序是推播 → 心跳 → 讀更多")
    asks = "".join(f"〈{a['title']}〉" for a in F["asks"][:2]) + ("…" if len(F["asks"]) > 2 else "")
    cols = [("做好了（先做「讀」）", OK, False, [
                ("人問的：", f"{len(F['asks'])} 種（{asks}）"),
                ("背景：", "盯著工作、到了叫你、做完說一聲；推來的事件合成一件、定期看「要人處理」的清單（兩個都有開關）"),
                ("網頁：", "對話、推來的事件、定期檢查、記住的事、原始文本、設定頁、領域開關"),
                ("邊界：", "四道圍欄（開關、第一關、會改東西的先停、核對）")]),
            ("邊界收斂好了（12-25）", AI, False, [
                ("「把 S1 取消」：", "在追 S1 時也直接說做不到（#167）"),
                ("「S2 好了跟我說」：", "e4b 不再挑到關著的「自己做」（#167）"),
                ("「電量剩多少」：", "手冊加一節，直接答（#168）"),
                ("評測的假調度系統：", "也對上新版，讀得到電量（#169）"),
                ("記下來、先不做：", "客氣的請求說成問句（#175）、每一節標「問的／要它做事的」（#174）、評測送工作包的新路（#177）")]),
            ("接下來：功能（照這個順序）", RED, False, [
                ("1 推播：", "① 事件表 ✓ → ② 錄事件 ✓ → ③a 合成一件 ✓ → ③b 定期檢查 ✓ → ④a AI 答題目 ✓（答案表那條沒過）→ ⑤ 知識拓樸"),
                ("2 心跳＝定期檢查：", "「要人處理」、某個東西的現況、太久沒動、用點的加 ✓（③b）→ 用說的、交給 AI 定期看（④b）"),
                ("3 讀更多：", "照調度系統的六層：車、工作、站與交通、交通排程、系統與設定、要人處理的事"),
                ("沒有模型也能用：", "「/」直接叫技能；推來的事件、定期檢查（連新增一項）不用模型；沒模型時上面一條紅的、照手冊列按鈕 ✓"),
                ("操作：", "先只讀；要改的一律先問人")])]
    for k, (head, color, todo, rows) in enumerate(cols):
        x = 0.37 + k * 4.25
        text(s, x, 1.55, 4.05, 4.3, [[(head, {"size": 16, "bold": True, "color": color})]]
             + [[(a, {"size": 13, "bold": True}), (b, {"size": 13})] for a, b in rows],
             fill=color, tint=0.92, line=color if todo else None, dash=todo, margin=0.16, after=10, name=head)
        if k:
            arrow(s, x - 0.2, 3.7, x, 3.7)
    text(s, 0.37, 6.05, 12.6, 0.8, [[("收斂到了（2026-12-25）：", {"size": 13, "bold": True, "color": RED}),
                                     ("#167、#168 與量到的三個地方修完，調度系統的四項量測（第一關、固定的題目、對話三次、網頁走一輪）照事先寫的規則全過（程式 89a72c8）；只觀察的那幾項用的假調度系統也對上新版（#169）。邊界的工作停下，開始做功能。", {"size": 13})]],
         fill=RED, tint=0.94, margin=0.14, anchor=MSO_ANCHOR.MIDDLE, name="收斂")
