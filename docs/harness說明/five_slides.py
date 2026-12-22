"""第 0 章最前面四張：通用的框架（不管從哪裡進來都走同樣五步）、最新架構（一句話從頭到尾，哪一步看哪一本手冊、誰寫的誰做的）、手冊與知識拓樸與
技能各管什麼放在哪裡、調度系統手冊第二部分要寫的 6 節
（使用者 2026-12-22 第四十八、四十九次：「目前是不是有一個通用的框架其實已經體現出來了」「有時候你說程式，有時候又說手冊…會有點混亂」「幫我加入簡報中」；
第五十二次：「這個手冊是哪個手冊啊」「目前的最新架構再麻煩幫我對應到簡報中」；框架討論紀錄〈領域手冊〉〈先查〉〈時效〉〈再確認〉）。
build_deck.py 叫它（借用那裡的小工具）；數字與檔名是 deck_data.five 照現在的文件算的，6 節是照框架討論紀錄那張表讀的。
紅虛線、紅字＝定了、還沒做的：時間感（要剛剛說過的還是現在的）、領域手冊的第二部分「人問的事」（做好了就改成實線、改說法）。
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
                sub="顏色＝那一格誰做的（藍＝程式、橘＝AI、紅＝人）；紫色的字＝文件寫的；紅字、紅虛線＝定了、還沒做的（下兩張說是哪一本手冊）")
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
        [("AI", "程式先查名字是什麼，AI 再從清單挑", f"各領域的名單、管的東西；對話手冊 {len(F['kinds'])} 種事", DOC),
         ("AI", "AI 自己從技能清單挑", f"還沒有手冊可以挑；之後：手冊第二部分的 {len(F['asks'])} 節", True),
         ("程式", "程式照事件代碼找到那一節", f"手冊每一節的「適用」（{len(F['books'])} 節），不用 AI", DOC)],
        [("程式", "名字哪裡都沒有、挑不出來，才問你", "之後多一題：要剛剛說過的，還是現在的", RED),
         ("程式", "對到好幾個，列出來給你選", "會改狀態的動作，先問過你", None),
         ("程式", "不用問", "事件自己寫了是哪台車、哪一站", None)],
        [("程式", "照挑的那一種做", "對話手冊：直接回、照先前的回、自己做、交辦、列按鈕", DOC),
         ("AI", "AI 自己看一段說明照做", "做不到的事直接說；之後：程式照手冊那一節做", True),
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

    # ---------------------------------------------------------------- 二、最新架構：一句話從頭到尾，哪一步看哪一本手冊、誰寫的誰做的
    s = content("最新架構：「S1 到哪了？」從頭到尾，哪一步看哪一本手冊", key="five_walk",
                sub="S1 是一個工作包；紫＝文件寫的（人改）、藍＝程式做的、橘＝AI 做的；紅虛線＝定了、還沒做的（③ 剛剛的還是現在的、⑤ 調度系統手冊的第二部分）")
    x0, cw, gap = 1.5, 1.57, 0.08
    at = [x0 + k * (cw + gap) for k in range(7)]
    for a, b, who, say in ((0, 3, "主 session", "看對話手冊"), (4, 5, "調度系統的領域 session", "看調度系統手冊"), (6, 6, "主 session", "")):
        c = rect(s, at[a], 1.42, at[b] + cw - at[a], 0.33, DOC, 0.85)
        paras(frame(c, 0.03, MSO_ANCHOR.MIDDLE), [[(who, {"size": 11, "bold": True}), ("　" + say if say else "", {"size": 11, "bold": True, "color": DOC})]], align=PP_ALIGN.CENTER)
    cols = [("① 先查名字", "路由"), ("② 挑是哪一種事", "路由"), ("③ 剛剛的？現在的？", "缺資訊就問人"), ("④ 交給領域", "交接"),
            ("⑤ 挑怎麼查", "路由"), ("⑥ 去查", "預設做法、知識拓樸"), ("⑦ 回答", "核對")]
    todo = {(0, 2), (1, 2), (2, 2), (0, 4)}
    rows3 = [("文件寫的", DOC, [
                 "每個領域的名單（車、站、最近的工作包）與管的東西（容器、文件…），寫在領域文件開頭", f"對話手冊：{len(F['kinds'])} 種事，「領域的事」每個領域一行",
                 "會不會過期，寫在領域的手冊；有哪四個選項，寫在對話手冊", "—",
                 f"現在：一段說明寫著「工作包走到哪 → status_check」\n之後：調度系統手冊第二部分的 {len(F['asks'])} 節",
                 "流程卡：工作包有哪幾步\n資料地圖：哪個欄位是工作包\n讀法檔：去哪裡讀", "給 AI 的字：照報告回答，每一項要有出處"]),
             ("程式做的", ACTC["程式"], [
                 "AI 看到之前先查：「S1 是工作包」寫在你的話後面，原話不改；又說到別的領域的東西（tb1 的容器），也寫是哪裡管的", "把手冊列成清單給 AI；照它挑的那一種做",
                 "先前的答案會過期、你又在問它，才多問一題", "寫交辦單：你的原話、要做什麼；查到的一起帶過去（名字是什麼、東西是哪裡管的）", "給它技能清單；參數不對就退回重填",
                 f"跑技能腳本：照流程卡從第一筆走到現在，寫成一句\n（{short['status']}）", "核對出處，對不上退回一次"]),
             ("AI 做的", ACTC["AI"], ["—", "挑「調度系統」，寫要做什麼", "從四個選項挑：之前說過的、現在的狀況、要做一件事、只是說話", "—", "選技能、填 S1", "—", "照那一句，把話說清楚"])]
    for k, (name, step) in enumerate(cols):
        c = rect(s, at[k], 1.83, cw, 0.55, T.TEXT_1, 0.0)
        paras(frame(c, 0.03, MSO_ANCHOR.MIDDLE), [[(name, {"size": 11.5, "bold": True, "color": T.BACKGROUND_1})],
                                                  [("五步：" + step if step not in ("交接", "核對") else step, {"size": 8, "color": T.BACKGROUND_2})]], align=PP_ALIGN.CENTER)
        if k:
            arrow(s, at[k] - gap, 2.1, at[k], 2.1)
    y = 2.46
    for r, ((name, color, row), h) in enumerate(zip(rows3, (1.42, 1.48, 0.78))):
        text(s, 0.35, y, 1.07, h, [[(name, {"size": 12, "bold": True, "color": color})]], fill=color, tint=0.8, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, margin=0.04, name=name[:4])
        for k, say in enumerate(row):
            missing = (r, k) in todo
            c = rect(s, at[k], y, cw, h, color, 0.9, line=RED if missing else None, dash=missing, lw=2.0)
            paras(frame(c, 0.07, MSO_ANCHOR.MIDDLE), [[(p, {"size": 9.5, "color": T.TEXT_2 if say == "—" else T.TEXT_1})] for p in say.split("\n")],
                  align=PP_ALIGN.CENTER if say == "—" else PP_ALIGN.LEFT, after=2)
        y += h + 0.08
    text(s, 0.35, 6.38, 12.62, 0.68, [
        [("系統推來的事件走另一條：", {"size": 10.5, "bold": True, "color": DOC}),
         (f"不經過主 session，程式照事件代碼找調度系統手冊的第一部分（排查手冊，{len(F['books'])} 節），照表一步一步查，AI 只寫建議（還沒接上網頁）。", {"size": 10.5})],
        [("要改做法：", {"size": 10.5, "bold": True, "color": DOC}), ("改紫色那一排的文件，不用改程式。", {"size": 10.5}),
         ("　要加新的能力：", {"size": 10.5, "bold": True, "color": ACTC["程式"]}), ("寫一個技能，再在手冊寫什麼時候用它。", {"size": 10.5}),
         ("　AI 說錯了：", {"size": 10.5, "bold": True, "color": ACTC["AI"]}), ("核對不到的那一件，寫進手冊。", {"size": 10.5})]],
         fill=T.TEXT_2, tint=0.9, margin=0.08, anchor=MSO_ANCHOR.MIDDLE, name="另一條與要改什麼")

    # ---------------------------------------------------------------- 三、各管什麼、放在哪裡
    s = content("手冊、知識拓樸、技能：各管什麼、放在哪裡", key="five_where", sub="一個領域一個資料夾、檔名固定：新的領域放一樣的檔名，程式就讀得到（2026-12-22 集中；以前調度系統的分在五個資料夾）")
    n = F["names"]
    rows = [["名稱", "管什麼", "誰讀"],
            [[("對話手冊", {"bold": True})], [("你說的話分成哪幾種、各怎麼做；", {}), ("要加一節：剛剛說過的還是現在的", {"color": RED})], "程式列成選項，AI 挑"],
            [[("對話知識拓樸", {"bold": True})], "這段對話有什麼：說過的、存過的、在追的、通知、等你回的", "要用到時，程式才載入給 AI"],
            [[("領域手冊", {"bold": True})], [(f"這個領域的事該怎麼做，一件事一節。第一部分：推來的事件（排查手冊，{len(F['books'])} 節）；", {}), (f"第二部分：人問的事（要寫的 {len(F['asks'])} 節，下一張）", {"color": RED})],
             "程式照著做"],
            [[("領域知識拓樸", {"bold": True})], f"系統裡有什麼、怎麼相連：資料地圖 {F['maps']} 節、流程卡 {F['flows']} 張、事件字典 {F['events']} 種", "幾乎都是程式讀，AI 只看到結果"],
            [[("讀法檔", {"bold": True})], "從哪裡讀：網址、資料庫、欄位叫什麼", "程式"],
            [[("技能書", {"bold": True})], f"一個工具怎麼用（{F['tools']} 份，各領域共用）", "AI 挑到了才看"],
            [[("技能腳本", {"bold": True})], f"工具本身，真的去查、去算（{F['scripts']} 支）", "程式執行"],
            [[("程式", {"bold": True, "color": ACTC["程式"]})], "讀手冊、照做、核對；不另外藏一套做法", "—"]]
    table(s, 0.35, 1.45, 7.35, rows, [1.35, 3.9, 2.1], size=10.5, h_row=0.46, fills={(k, 0): (DOC, 0.85) for k in range(1, 8)})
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
    for k, (name, say, key) in enumerate((("SKILLS.md", "管什麼、名單、有哪些技能", "domain"), (n["handbook"], "領域手冊", "handbook"), (n["map"], "知識拓樸：資料地圖", "map"),
                                          (n["flows"], "知識拓樸：流程卡", "flow"), ("dictionary.json", "知識拓樸：事件字典", "dictionary"), (n["service"], "讀法檔", "service"))):
        line(3.75 + k * 0.435, name, say, x=8.3, w=4.35, h=0.38, key=key)
    text(s, 8.05, 6.5, 4.85, 0.4, [[("點名字跳到那一份的說明（第 4 章）", {"size": 9, "color": T.TEXT_2})]], margin=0.02, check=False)
    text(s, 0.35, 6.2, 7.35, 0.75, [[("排查手冊就是調度系統手冊的第一部分。", {"size": 11.5, "bold": True, "color": DOC}),
                                    ("差別只在入口：推來的，程式照事件代碼找；人問的，AI 照說法挑。同一件事（例：離線）之後兩種入口走到同一節，不用寫兩次。", {"size": 10.5})]],
         fill=DOC, tint=0.9, margin=0.08, anchor=MSO_ANCHOR.MIDDLE, name="定位")

    # ---------------------------------------------------------------- 四、調度系統手冊第二部分要寫的 6 節（還沒寫；照框架討論紀錄那張表）
    s = content(f"下一步要寫的：調度系統手冊第二部分「人問的事」，{len(F['asks'])} 節", key="five_asks",
                sub="就是前面「五步」與「最新架構」裡紅虛線的那幾格；句子是先假設的，請現場的人劃掉不對的、加上少的（框架討論紀錄〈領域手冊〉）")
    colors = {"會變": ACTC["AI"], "要做的事": ACTC["程式"], "—": RED}
    says = {"會變": "會變：每次都查最新的", "要做的事": "要做的事：開始做", "—": "現在做不到：直接說"}
    rows = [["你問的事（一件一節）", "會不會過期", "系統照著做什麼", "人會怎麼說（先假設的；例子的名字是假的）"]]
    rows += [[[(a["title"], {"bold": True})], [(says[a["fresh"]], {"bold": True, "color": colors[a["fresh"]]})], a["does"], [("　／　".join(a["says"].split("；")), {})]] for a in F["asks"]]
    table(s, 0.35, 1.5, 12.62, rows, [3.0, 2.0, 3.55, 4.07], size=11.5, h_row=0.62,
          fills={(k + 1, 1): (colors[a["fresh"]], 0.88) for k, a in enumerate(F["asks"])})
    text(s, 0.35, 6.05, 12.62, 0.95, [
        [("手冊有的，程式照著做；", {"size": 11, "bold": True, "color": DOC}), ("手冊沒有的，才開放給 AI 自己從技能清單找。以後人又問了沒寫的事，就多寫一節——不用改程式。", {"size": 11})],
        [("現在做不到的事，寫在調度系統文件的最上面（做了）；", {"size": 11, "bold": True, "color": DOC}), ("哪天能派工了，就把那一行拿掉、把那一節改成怎麼做。", {"size": 11})],
        [("另外留了一份沒寫進手冊的說法，只在量的時候用：", {"size": 11, "bold": True}), ("手冊跟考題一樣的話，量到的是會不會背。", {"size": 11})]],
         fill=DOC, tint=0.92, margin=0.1, anchor=MSO_ANCHOR.MIDDLE, name="三句")
