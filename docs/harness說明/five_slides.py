"""第 0 章最前面三張：通用的框架（不管從哪裡進來都走同樣五步）、手冊與知識拓樸與技能各管什麼放在哪裡、「S1 到哪了？」走一次分清楚誰寫的誰做的
（使用者 2026-12-22 第四十八、四十九次：「目前是不是有一個通用的框架其實已經體現出來了」「有時候你說程式，有時候又說手冊…會有點混亂」「幫我加入簡報中」；
框架討論紀錄〈領域手冊〉）。build_deck.py 叫它（借用那裡的小工具）；數字與檔名是 deck_data.five 照現在的文件算的。
紅虛線＝還沒有：領域手冊的第二部分「人問的事」（寫好之後把那三格改成實線、改說法）。
"""


def slides(B, F):
    """B：build_deck.py 的名稱空間；F：D["five"]。"""
    T, ACTC, MSO_ANCHOR, PP_ALIGN = B["T"], B["ACTC"], B["MSO_ANCHOR"], B["PP_ALIGN"]
    content, rect, text, arrow, chip, paras, frame, table, LINKS = (B[k] for k in ("content", "rect", "text", "arrow", "chip", "paras", "frame", "table", "LINKS"))
    DOC, RED = ACTC["資料"], T.ACCENT_6
    page = {d["key"]: ("data", k) for k, d in enumerate(B["D"]["data"])}
    short = {k: v.replace("agent_core/", "") for k, v in F["refs"].items()}

    # ---------------------------------------------------------------- 一、同樣五步
    s = content("通用的框架：不管從哪裡進來，都走同樣五步", key="five",
                sub="顏色＝那一格誰做的（藍＝程式、橘＝AI、紅＝人）；紫色的字＝文件寫的；紅虛線＝還沒有手冊，下一步要補的（領域手冊的第二部分：人問的事）")
    X, LW, GAP, Y0, RH = (2.05, 5.75, 9.45), 3.55, 0.09, 2.18, 0.88
    heads = (("你問的，在主 session", f"第一關（{short['main']}）", "人", "conv"), ("你問的，進到領域（例：調度系統）", f"主 session 的交辦單 → 領域 session（{short['domain']}）", "人", "domain"),
             ("系統推來的事件", f"不經過主 session（{short['pushed']}）", "系統", "handbook"))
    for x, (name, where, who, key) in zip(X, heads):
        c = rect(s, x, 1.46, LW, 0.58, ACTC[who], 0.75)
        paras(frame(c, 0.04, MSO_ANCHOR.MIDDLE), [[(name, {"size": 12, "bold": True, "color": T.TEXT_1 if who == "系統" else ACTC[who]})],
                                                  [(where, {"size": 8, "color": T.TEXT_2})]], align=PP_ALIGN.CENTER)
        LINKS.append((c, page[key]))
    arrow(s, X[0] + LW, 1.75, X[1], 1.75)
    steps = [("1", "路由", "挑是哪一件事"), ("2", "缺資訊", "少了才問人"), ("3", "預設做法", "照手冊寫的做"), ("4", "知識拓樸", "要用到才載入"), ("5", "都沒有時", "手冊沒有這件事")]
    # 每一格：(誰做, 說法, 小字, 紅＝還沒有手冊（True）、紫＝那句是文件寫的（DOC）、灰＝說明（None）)
    cells = [
        [("AI", "AI 從清單挑一項", f"對話手冊：{len(F['kinds'])} 種，「領域的事」每個領域一行", DOC),
         ("AI", "AI 自己從技能清單挑", "還沒有手冊可以挑", True),
         ("程式", "程式照事件代碼找到那一節", f"手冊每一節的「適用」（{len(F['books'])} 節），不用 AI", DOC)],
        [("程式", "先查系統有沒有這個名字，沒有才問你", "各領域的名單：車、站、最近的工作包", DOC),
         ("程式", "對到好幾個，列出來給你選", "會改狀態的動作，先問過你", None),
         ("程式", "不用問", "事件自己寫了是哪台車、哪一站", None)],
        [("程式", "照挑的那一種做", "對話手冊：直接回、照先前的回、自己做、交辦、列按鈕", DOC),
         ("AI", "AI 自己看一段說明照做", "〈做法〉是寫給 AI 看的字，程式沒辦法照做或核對", True),
         ("程式", "照查法表一步一步查", "排查手冊：查什麼、查哪裡、什麼時候才查", DOC)],
        [("程式", "挑了「問先前的」，才載入那幾節", f"對話知識拓樸：{len(F['drawers'])} 節", DOC),
         ("程式", "技能自己去讀，算好一句才給 AI", f"流程卡、資料地圖（{F['maps']} 節）、事件字典（{F['events']} 種）", DOC),
         ("程式", "查「推來之前改了什麼」", "資料地圖的「影響」", DOC)],
        [("人", "列按鈕，由你挑", "每一顆附理由", None),
         ("AI", f"從頭到尾都是開放：最多 {F['steps']} 步", "之後：手冊沒有的，才開放", True),
         ("程式", "照實說紀錄只到這裡", "交給值班的人，不猜", None)],
    ]
    for k, ((no, name, say), row) in enumerate(zip(steps, cells)):
        y = Y0 + k * (RH + GAP)
        c = rect(s, 0.35, y, 1.55, RH, T.TEXT_1, 0.0)
        paras(frame(c, 0.05, MSO_ANCHOR.MIDDLE), [[(f"{no}　{name}", {"size": 13, "bold": True, "color": T.BACKGROUND_1})], [(say, {"size": 9, "color": T.BACKGROUND_2})]], align=PP_ALIGN.CENTER)
        for x, (who, what, note, missing) in zip(X, row):
            c = rect(s, x, y, LW, RH, ACTC[who], 0.85, line=RED if missing is True else None, dash=missing is True, lw=2.0)
            paras(frame(c, 0.08, MSO_ANCHOR.MIDDLE), [[(what, {"size": 11.5, "bold": True, "color": ACTC[who]})],
                                                      [(note, {"size": 9, "color": RED if missing is True else missing or T.TEXT_2})]])
    text(s, 0.35, 7.03, 12.6, 0.28, [[("手冊寫「該怎麼做」（人改）；程式讀它、照做、核對；AI 只在要挑、要說的時候出手。中間那一欄補上手冊，三欄就一樣了。", {"size": 10.5, "bold": True})]],
         margin=0.02, check=False)

    # ---------------------------------------------------------------- 二、各管什麼、放在哪裡
    s = content("手冊、知識拓樸、技能：各管什麼、放在哪裡", key="five_where", sub="一個領域一個資料夾、檔名固定：新的領域放一樣的檔名，程式就讀得到（2026-12-22 集中；以前調度系統的分在五個資料夾）")
    n = F["names"]
    rows = [["名稱", "管什麼", "誰讀"],
            [[("對話手冊", {"bold": True})], "你說的話分成哪幾種、各怎麼做", "程式列成選項，AI 挑"],
            [[("對話知識拓樸", {"bold": True})], "這段對話有什麼：說過的、存過的、在追的、通知、等你回的", "要用到時，程式才載入給 AI"],
            [[("領域手冊", {"bold": True})], f"這個領域的事該怎麼做，一件事一節。第一部分：推來的事件（排查手冊，{len(F['books'])} 節）；第二部分：人問的事（還沒寫）", "程式照著做"],
            [[("領域知識拓樸", {"bold": True})], f"系統裡有什麼、怎麼相連：資料地圖 {F['maps']} 節、流程卡 {F['flows']} 張、事件字典 {F['events']} 種", "幾乎都是程式讀，AI 只看到結果"],
            [[("讀法檔", {"bold": True})], "從哪裡讀：網址、資料庫、欄位叫什麼", "程式"],
            [[("技能書", {"bold": True})], f"一個工具怎麼用（{F['tools']} 份，各領域共用）", "AI 挑到了才看"],
            [[("技能腳本", {"bold": True})], f"工具本身，真的去查、去算（{F['scripts']} 支）", "程式執行"],
            [[("程式", {"bold": True, "color": ACTC["程式"]})], "讀手冊、照做、核對；不另外藏一套做法", "—"]]
    table(s, 0.35, 1.5, 7.35, rows, [1.35, 3.9, 2.1], size=10.5, h_row=0.5, fills={(k, 0): (DOC, 0.85) for k in range(1, 8)})
    rect(s, 7.95, 1.5, 5.05, 5.45, DOC, 0.94)
    text(s, 8.05, 1.53, 4.8, 0.3, [[("skills_system/", {"size": 12, "bold": True, "color": DOC})]], margin=0.02, check=False)

    def line(y, name, say, x=8.15, w=4.65, h=0.4, tint=0.0, color=T.BACKGROUND_1, key=None):
        c = rect(s, x, y, w, h, color, tint)
        paras(frame(c, 0.06, MSO_ANCHOR.MIDDLE), [[(name, {"size": 10.5, "bold": True, "color": DOC}), ("　" + say, {"size": 9.5})]])
        if key:
            LINKS.append((c, page[key]))
    line(1.9, "conversation.md", "對話手冊（主 session）", key="conv")
    line(2.35, "conversation_map.md", "對話知識拓樸（主 session）", key="convmap")
    line(2.8, "tools/、scripts/", "技能書、技能腳本（各領域共用）")
    rect(s, 8.15, 3.35, 4.65, 3.05, DOC, 0.8)
    text(s, 8.25, 3.38, 4.45, 0.3, [[("rmf_dispatch/", {"size": 12, "bold": True, "color": DOC}), (f"　調度系統（現在 {F['domains']} 個領域，一個領域一個資料夾）", {"size": 9.5})]], margin=0.02, check=False)
    for k, (name, say, key) in enumerate((("SKILLS.md", "這個領域是什麼、有哪些技能", "domain"), (n["handbook"], "領域手冊", "handbook"), (n["map"], "知識拓樸：資料地圖", "map"),
                                          (n["flows"], "知識拓樸：流程卡", "flow"), ("dictionary.json", "知識拓樸：事件字典", "dictionary"), (n["service"], "讀法檔", "service"))):
        line(3.75 + k * 0.435, name, say, x=8.3, w=4.35, h=0.38, key=key)
    text(s, 8.05, 6.5, 4.85, 0.4, [[("點名字跳到那一份的說明（第 4 章）", {"size": 9, "color": T.TEXT_2})]], margin=0.02, check=False)
    text(s, 0.35, 6.2, 7.35, 0.75, [[("排查手冊就是調度系統手冊的第一部分。", {"size": 11.5, "bold": True, "color": DOC}),
                                    ("差別只在入口：推來的，程式照事件代碼找；人問的，AI 照說法挑。同一件事（例：離線）之後兩種入口走到同一節，不用寫兩次。", {"size": 10.5})]],
         fill=DOC, tint=0.9, margin=0.08, anchor=MSO_ANCHOR.MIDDLE, name="定位")

    # ---------------------------------------------------------------- 三、走一次：誰寫的、誰做的
    s = content("「S1 到哪了？」走一次：哪一句是手冊寫的、哪一步是程式做的", key="five_walk", sub="S1 是一個工作包；紫＝文件寫的（人改）、藍＝程式做的、橘＝AI 做的；③ 紅虛線那一格，之後改成照領域手冊")
    cols = ["① 挑是哪一種事", "② 交給調度系統", "③ 選怎麼查", "④ 去查", "⑤ 回答"]
    rows3 = [("文件寫的", DOC, [
                 (f"對話手冊：{len(F['kinds'])} 種事，「領域的事」每個領域一行", False), ("—", False),
                 ("現在：一段說明寫著「工作包走到哪 → status_check」；之後：調度系統手冊的一節", True),
                 ("流程卡：一個工作包有哪幾步\n資料地圖：哪個欄位是工作包\n讀法檔：去哪裡讀", False), ("給 AI 的字：照報告回答，每一項要有出處", False)]),
             ("程式做的", ACTC["程式"], [
                 ("把手冊列成清單；AI 挑不準時，先查系統有沒有 S1", False), ("寫交辦單：你的原話一項、名字核對過", False), ("給它技能清單；參數不對就退回重填", False),
                 (f"跑技能腳本：照流程卡從第一筆走到現在，寫成一句\n（{short['status']}）", False), ("核對出處，對不上退回一次", False)]),
             ("AI 做的", ACTC["AI"], [("挑「調度系統」，寫要做什麼", False), ("—", False), ("選技能、填 S1", False), ("—", False), ("照那一句，把話說清楚", False)])]
    x0, cw, gap = 1.75, 2.17, 0.1
    for k, name in enumerate(cols):
        x = x0 + k * (cw + gap)
        c = rect(s, x, 1.5, cw, 0.5, T.TEXT_1, 0.0)
        paras(frame(c, 0.04, MSO_ANCHOR.MIDDLE), [[(name, {"size": 12, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)
        if k:
            arrow(s, x - gap, 1.75, x, 1.75)
    y = 2.1
    for (name, color, row), h in zip(rows3, (1.6, 1.35, 0.95)):
        text(s, 0.35, y, 1.3, h, [[(name, {"size": 12, "bold": True, "color": color})]], fill=color, tint=0.8, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, name=name[:4])
        for k, (say, missing) in enumerate(row):
            x = x0 + k * (cw + gap)
            c = rect(s, x, y, cw, h, color, 0.9, line=RED if missing else None, dash=missing, lw=2.0)
            paras(frame(c, 0.08, MSO_ANCHOR.MIDDLE), [[(p, {"size": 10.5, "color": T.TEXT_2 if say == "—" else T.TEXT_1})] for p in say.split("\n")],
                  align=PP_ALIGN.CENTER if say == "—" else PP_ALIGN.LEFT, after=2)
        y += h + 0.1
    text(s, 0.35, 6.3, 12.6, 0.7, [[("要改做法：", {"size": 11, "bold": True, "color": DOC}), ("改紫色那一排的文件，不用改程式。", {"size": 11}),
                                    ("　要加新的能力：", {"size": 11, "bold": True, "color": ACTC["程式"]}), ("寫一個技能（腳本＋技能書），再在手冊寫什麼時候用它。", {"size": 11}),
                                    ("　AI 說錯了：", {"size": 11, "bold": True, "color": ACTC["AI"]}), ("程式核對得到的退回一次；核對不到的，把那件事寫進手冊。", {"size": 11})]],
         fill=T.TEXT_2, tint=0.9, margin=0.1, anchor=MSO_ANCHOR.MIDDLE, name="要改什麼")
