"""第 0 章最前面四張：通用的框架（不管從哪裡進來都走同樣五步）、最新架構（一句話從頭到尾，哪一步看哪一本手冊、誰寫的誰做的）、手冊與知識拓樸與
技能各管什麼放在哪裡、調度系統手冊第二部分「人問的事」有哪幾節；接著錨點一張（每一節有哪些題目守著、量到幾題）、網頁與可以調的參數兩張、請它記住一張、做到哪與接下來一張
（使用者 2026-12-22 第四十八、四十九次：「目前是不是有一個通用的框架其實已經體現出來了」「有時候你說程式，有時候又說手冊…會有點混亂」「幫我加入簡報中」；
第五十二次：「這個手冊是哪個手冊啊」「目前的最新架構再麻煩幫我對應到簡報中」；框架討論紀錄〈領域手冊〉〈先查〉〈時效〉〈再確認〉）。
build_deck.py 叫它（借用那裡的小工具）；數字與檔名是 deck_data.five 照現在的文件算的，手冊的每一節是照現在的 HANDBOOK.md 讀的。
紅虛線、紅字＝定了、還沒做的：推來的事件接上網頁、「為什麼」接到排查手冊、名字不在名單上由程式問是哪一個（做好了就改成實線、改說法）。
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
                sub="顏色＝那一格誰做的（藍＝程式、橘＝AI、紅＝人）；紫色的字＝文件寫的；紅字、紅虛線＝定了、還沒做的")
    X, LW, GAP, Y0, RH = (2.05, 5.75, 9.45), 3.55, 0.09, 2.18, 0.88
    heads = (("你問的，在主 session", f"第一關（{short['main']}）", "人", "conv"), ("你問的，進到領域（例：調度系統）", f"主 session 的交辦單 → 領域 session（{short['domain']}）", "人", "domain"),
             ("系統推來的事件", f"不經過主 session（{short['pushed']}）；還沒接上網頁", "系統", "handbook"))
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
         ("AI", "AI 從手冊的目錄挑一節", f"第二部分「人問的事」{len(F['asks'])} 節；只列跟查到的名字有關的", DOC),
         ("程式", "程式照事件代碼找到那一節", f"手冊第一部分每一節的「適用」（{len(F['books'])} 節），不用 AI", DOC)],
        [("程式", "名字哪裡都沒有、挑不出來，才問你", "剛查過又問：是問剛剛那次，還是接著問現在的", None),
         ("程式", "對到好幾個，列出來給你選", "還沒做：說的名字不在名單上，由程式問是哪一個", RED),
         ("程式", "不用問", "事件自己寫了是哪台車、哪一站", None)],
        [("程式", "照挑的那一種做", "對話手冊：直接回、照先前的回、自己做、交辦、列按鈕、記住", DOC),
         ("程式", "程式照那一節做，AI 說一兩句", "下面附系統查到的原文；做不到的直接說", DOC),
         ("程式", "照查法表一步一步查", "排查手冊：查什麼、查哪裡、什麼時候才查", DOC)],
        [("程式", "挑了「問先前的」，才載入那幾節", f"對話知識拓樸：{len(F['drawers'])} 節", DOC),
         ("程式", "技能自己去讀，算好一句才給 AI", f"流程卡、資料地圖（{F['maps']} 節）、事件字典（{F['events']} 種）", DOC),
         ("程式", "查「推來之前改了什麼」", "資料地圖的「影響」", DOC)],
        [("人", "列按鈕，由你挑", "每一顆附理由", None),
         ("AI", f"AI 照技能清單自己找，最多 {F['steps']} 步", "手冊沒有的、照手冊沒拿到的才走到這裡；「為什麼」現在也走這裡", RED),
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
    text(s, 0.35, 7.03, 12.6, 0.28, [[("手冊寫「該怎麼做」（人改）；程式讀它、照做、核對；AI 只在要挑、要說的時候出手。換一個領域，換的是手冊與資料，程式一樣。", {"size": 10.5, "bold": True})]],
         margin=0.02, check=False)

    # ---------------------------------------------------------------- 二、最新架構：一句話從頭到尾，哪一步看哪一本手冊、誰寫的誰做的
    s = content("最新架構：「S1 到哪了？」從頭到尾，哪一步看哪一本手冊", key="five_walk",
                sub="S1 是一個工作包；紫＝文件寫的（人改）、藍＝程式做的、橘＝AI 做的。AI 出手三次：② ⑤ ⑦（第 1 章把這一句一站一站走一遍）")
    x0, cw, gap = 1.5, 1.57, 0.08
    at = [x0 + k * (cw + gap) for k in range(7)]
    for a, b, who, say in ((0, 3, "主 session", "看對話手冊"), (4, 6, "調度系統的領域 session", "看調度系統手冊")):
        c = rect(s, at[a], 1.42, at[b] + cw - at[a], 0.33, DOC, 0.85)
        paras(frame(c, 0.03, MSO_ANCHOR.MIDDLE), [[(who, {"size": 11, "bold": True}), ("　" + say if say else "", {"size": 11, "bold": True, "color": DOC})]], align=PP_ALIGN.CENTER)
    cols = [("① 先查名字", "路由"), ("② 挑是哪一種事", "路由"), ("③ 剛剛的？現在的？", "缺資訊就問人"), ("④ 交給領域", "交接"),
            ("⑤ 挑手冊哪一節", "路由"), ("⑥ 照那一節做", "預設做法、知識拓樸"), ("⑦ 回答", "核對")]
    todo = set()
    rows3 = [("文件寫的", DOC, [
                 "每個領域的名單（車、站、最近的工作包）與管的東西（容器、文件…），寫在領域文件開頭", f"對話手冊：{len(F['kinds'])} 種事，「領域的事」每個領域一行",
                 "兩個選項：在問剛剛那次、接著問現在的（寫在給 AI 的字）", "—",
                 f"調度系統手冊第二部分「人問的事」：{len(F['asks'])} 節，每一節寫查得到什麼、人會怎麼說",
                 "那一節的做法：status_check rmf {工作包}\n流程卡：有哪幾步、每個字的意思", "給 AI 的字：第一句直接回答他問的，號碼、名字照結果寫"]),
             ("程式做的", ACTC["程式"], [
                 "AI 看到之前先查：「S1 是工作包」寫在你的話後面，原話不改；又說到別的領域的東西（tb1 的容器），也寫是哪裡管的", "把手冊列成清單給 AI；已經知道不是的做法、跟這一句無關的領域，都不給它挑；照它挑的做",
                 "剛查過同一個東西、你又問它，才多問這一次；問現在的就重新查", "寫交辦單：你的原話、要做什麼；查到的名字一起帶過去",
                 "只列跟 S1（工作包）有關的那幾節；問的東西不歸那一節管就再問一次",
                 f"填上 S1、執行：照流程卡從第一筆走到現在，人常問的一件一行\n（{short['status']}）", "核對號碼、名字、時間都在結果裡；下面附原文，直接回給你"]),
             ("AI 做的", ACTC["AI"], ["—", "挑「調度系統」，寫要做什麼", "兩個選一個", "—", "挑〈工作包走到哪〉", "—", "寫一兩句"])]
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
            [[("對話手冊", {"bold": True})], "你說的話分成哪幾種、各怎麼做", "程式列成選項，AI 挑"],
            [[("對話知識拓樸", {"bold": True})], "這段對話有什麼：說過的、存過的、在追的、通知、等你回的、請它記住的", "要用到時，程式才載入給 AI"],
            [[("領域手冊", {"bold": True})], [(f"這個領域的事該怎麼做，一件事一節。第一部分：推來的事件（排查手冊，{len(F['books'])} 節）；", {}), (f"第二部分：人問的事（{len(F['asks'])} 節，下一張）", {})],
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
    line(1.9, "conversation/HANDBOOK.md", "對話手冊（主 session）", key="conv")
    line(2.35, "conversation/MAP.md", "對話知識拓樸（主 session）", key="convmap")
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

    # ---------------------------------------------------------------- 四、調度系統手冊第二部分：人問的事
    s = content(f"調度系統手冊第二部分「人問的事」：{len(F['asks'])} 節", key="five_asks",
                sub="照現在的手冊讀的：以後人又問了沒寫的事，就多寫一節，不用改程式（例子的名字是假的）")
    rows = [["一件事一節", "人會怎麼說", "查得到什麼", "程式照著做什麼"]]
    for a in F["asks"]:
        does = [("還沒有固定的做法：AI 自己找（下一步：接排查手冊）", {"color": RED, "bold": True})] if a["open"] else [(a["does"], {"bold": not a["cannot"]})]
        rows.append([[(a["title"], {"bold": True}), (f"\n對象：{a['of']}", {"size": 9, "color": T.TEXT_2})], "　／　".join(a["says"]), a["got"] or ("—" if a["cannot"] else "做好了直接說做了什麼"), does])
    table(s, 0.35, 1.42, 12.62, rows, [3.0, 3.5, 3.45, 2.67], size=10, h_row=0.5, fills={(k, 0): (DOC, 0.88) for k in range(1, len(rows))})
    text(s, 0.35, 6.32, 12.62, 0.72, [
        [("量到的：", {"size": 11, "bold": True, "color": DOC}), ("每一節都有固定的題目守著，下一張。", {"size": 11})],
        [("手冊不寫「回答要說到什麼」：", {"size": 11, "bold": True, "color": DOC}), ("寫了，小的模型會照著抄，不答人問的那一件；改成人常問的由技能一件一行寫好。", {"size": 11})]],
         fill=DOC, tint=0.92, margin=0.1, anchor=MSO_ANCHOR.MIDDLE, name="量到的")

    # ---------------------------------------------------------------- 五、錨點
    A = F["anchors"]
    s = content(f"錨點：手冊的每一節，都有固定的題目守著（{A['total']} 題）", key="anchors",
                sub="改了手冊或程式就重跑：守住的掉了一題，就是改壞了。題目放在 evals/anchors/，一題一列；加題目不用改程式")
    rows = [["手冊的節", *A["kinds"], *(m.split(":")[-1] for m in A["models"])]]
    for r in A["rows"]:
        rows.append([[(r["title"][-1], {"bold": True})], *(str(n or "—") for n in r["kinds"]), *(f"{a}／{b}" for a, b in r["scores"])])
    rows.append([[("合計", {"bold": True})], *(str(sum(r["kinds"][k] for r in A["rows"])) for k in range(len(A["kinds"]))), *([(f"{a}／{b}", {"bold": True})] for a, b in A["scores"])])
    more = len(A["models"])
    table(s, 0.35, 1.45, 8.3, rows, [8.3 - 4 * 0.98 - more * 0.95] + [0.98] * 4 + [0.95] * more, size=10, h_row=0.44, fills={(k, 0): (DOC, 0.88) for k in range(1, len(rows))})
    if A["models"]:
        text(s, 0.35, 6.02, 8.3, 1.0, [
            [("怎麼讀：", {"size": 11, "bold": True, "color": DOC}), (f"右邊是答對幾次（每題問 {A['runs']} 次）。兩個模型每一次都對的有 {A['solid']} 題；一句 "
                                                                + "、".join(f"{m.split(':')[-1]} {x:.1f} 秒" for m, x in zip(A["models"], A["secs"])) + "（中位數）。", {"size": 11})],
            [("在練的：", {"size": 11, "bold": True, "color": RED}), (f"還沒穩的 {A['practice']} 題照樣列著，連三次都對才改成守住。", {"size": 11})]],
             fill=DOC, tint=0.92, margin=0.1, anchor=MSO_ANCHOR.MIDDLE, name="量到的")
    text(s, 8.85, 1.45, 4.12, 2.3, [[("每一節四種題目（例：站能不能用）", {"size": 12, "bold": True, "color": DOC})]]
         + [[(f"{x['kind']}：", {"size": 10.5, "bold": True}), (x["said"], {"size": 10.5})] for x in A["sample"]]
         + [[("「不該照這一節」＝話很像、其實在問別的。", {"size": 10, "color": T.TEXT_2})]], fill=DOC, tint=0.92, margin=0.12, after=4, name="四種題目")
    text(s, 8.85, 3.9, 4.12, 3.12, [
        [("第一次跑就抓到的", {"size": 12, "bold": True, "color": ACTC["程式"]})],
        [("調度系統的網頁沒開：", {"size": 10.5, "bold": True}), ("AI 到處翻了 8～40 秒，還拿別的資料來答。現在直接說連不到，2 秒。", {"size": 10.5})],
        [("地圖上沒有的 99 號點：", {"size": 10.5, "bold": True}), ("說成「系統只有兩個站」。現在直接說沒有這個點。", {"size": 10.5})],
        [("「把 S9 取消」：", {"size": 10.5, "bold": True}), ("被當成要記住的事。程式已經知道不是的，不給 AI 挑。", {"size": 10.5})],
        [("測試自己的錯：", {"size": 10.5, "bold": True}), ("假的工具說的話跟真的不一樣，也一起改。", {"size": 10.5})]],
         fill=ACTC["程式"], tint=0.92, margin=0.12, after=5, name="抓到的")

    # ---------------------------------------------------------------- 六、網頁
    picture, HERE = B["picture"], B["HERE"]
    s = content("網頁：左邊是對話，右邊是系統查了什麼", key="web",
                sub="外觀跟調度系統的網頁一樣；這一張是接上模擬的調度系統、用 26b 真的問出來的（2026-12-24）")
    picture(s, B["os"].path.join(HERE, "網頁_對話.png"), 0.35, 1.45, 8.75, 5.5)
    text(s, 9.3, 1.45, 3.7, 5.5, [
        [("左側選單", {"size": 12, "bold": True, "color": ACTC["程式"]})], [("對話、記住的事、原始文本（手冊、知識拓樸的原文，只能看）、模型、系統參數五頁；在追的工作包走到哪；「自動接續」的開關。上面那一排寫現在開了哪些領域。", {"size": 10.5})],
        [("對話", {"size": 12, "bold": True, "color": ACTC["人"]})],
        [("回答下面的灰底是系統查到的原文；「不是問這個」改讓 AI 自己找；👍／👎 記下來，之後拿來改手冊。追蹤那一則每秒更新，到了、做完另外說。", {"size": 10.5})],
        [("執行過程", {"size": 12, "bold": True, "color": ACTC["程式"]})], [("查了什麼、AI 收到什麼、它為什麼這樣挑；「打開全文」看整份。", {"size": 10.5})],
        [("隨時可以停", {"size": 12, "bold": True, "color": ACTC["人"]})], [("處理中「送出」變成「中止」，再按一次就停，接著問照常。", {"size": 10.5})]],
         fill=T.TEXT_2, tint=0.93, margin=0.12, after=4, name="網頁說明")
    s = content("可以調的：模型一頁、系統參數一頁", key="web_params", sub="照調度系統的「系統參數」：出廠預設寫在程式裡，改過的只存一個檔；換版本、換主機都帶得走")
    picture(s, B["os"].path.join(HERE, "網頁_系統參數.png"), 0.35, 1.45, 8.75, 5.5)
    text(s, 9.3, 1.45, 3.7, 5.5, [
        [("啟用的領域", {"size": 12, "bold": True, "color": ACTC["人"]})],
        [("一個領域一顆按鈕，出廠只開調度系統（寫在 DOMAIN.md）；存了馬上生效。問到關著的，程式直接回「沒有啟用」，不查、也不叫 AI。", {"size": 10.5})],
        [("模型", {"size": 12, "bold": True, "color": ACTC["AI"]})], [("對話用的換了馬上生效；查資料、整理、看圖可以各用各的。", {"size": 10.5})],
        [("連線", {"size": 12, "bold": True, "color": DOC})], [("調度系統的網頁、事件資料庫、地圖、Ollama 在哪裡。換主機改這裡；位址照每個領域的讀法檔列，新的領域會自己出現。帳號密碼不放這裡。最上面的「檢查」一次列出每一樣好了沒、沒好怎麼修。", {"size": 10.5})],
        [("其他", {"size": 12, "bold": True, "color": ACTC["程式"]})], [("多長就整理對話、先查名字等多久、AI 自己查最多幾次、追蹤多久看一次、紀錄留多久。每一個都有範圍與一句說明。", {"size": 10.5})],
        [("改了之後", {"size": 12, "bold": True, "color": ACTC["人"]})], [("存起來，按「重新啟動」生效（約 1 秒；啟用的領域不用）；標「已改」的按一下填回預設。", {"size": 10.5})]],
         fill=T.TEXT_2, tint=0.93, margin=0.12, after=4, name="參數說明")

    # ---------------------------------------------------------------- 七、請它記住
    s = content("請它記住：AI 只聽出「這是要記的」，存的是你的原話", key="remember", sub="只存在這台（logs/memory.json），不進 git、不跟著程式走；要不要拿掉由你決定")
    rows = (("人", "① 你說", "「幫我記住：S1 是急件」"),
            ("AI", "② 聽出是要記的", "從對話手冊挑〈記住一件事〉。話裡沒有「記、忘、以後…」這些字，這一種連列都不列；它說「我記下了」卻挑了別的，程式照樣記"),
            ("程式", "③ 照原話存", "一字不改，連同說到的是哪一個（S1）。回你「記住了」，下面一顆「不用記了」"),
            ("程式", "④ 之後拿出來", "說到 S1，答案下面多一行「你請我記住的：…」。沒說到東西的（「以後都先講結論」），每次回答前先給 AI 看"))
    for k, (who, head, say) in enumerate(rows):
        y = 1.45 + k * 0.92
        c = rect(s, 0.35, y, 6.0, 0.82, ACTC[who], 0.86)
        paras(frame(c, 0.1, MSO_ANCHOR.MIDDLE), [[(head + "　", {"size": 12, "bold": True, "color": ACTC[who]}), (say, {"size": 10.5})]])
        if k:
            arrow(s, 3.35, y - 0.1, 3.35, y)
    picture(s, B["os"].path.join(HERE, "網頁_記住的事.png"), 6.55, 1.45, 6.42, 3.58)
    table(s, 0.35, 5.25, 12.62, [["記憶分三層", "誰寫的", "放在哪裡", "多久"],
                                 [[("經過：每一句問答、查到什麼", {"bold": True})], "程式", "這台的 logs/", "問答一直留著；查到的結果留最近 200 筆"],
                                 [[("你請它記的", {"bold": True})], "你的原話", "這台的 logs/memory.json", "只有你能拿掉"],
                                 [[("長期的知識", {"bold": True})], "人看過才收（強模型可以先整理）", "手冊、知識拓樸（跟程式一起走）", "一直在，每一節有錨點守著"]],
          [3.0, 3.1, 3.1, 3.42], size=10.5, h_row=0.42, fills={(k, 0): (DOC, 0.9) for k in range(1, 4)})

    # ---------------------------------------------------------------- 八、做到哪、接下來
    s = content("做到哪、接下來", key="five_next", sub="照五步排；使用者 2026-12-24：先著重調度系統一個領域，現有的問題先處理妥當，再推新的")
    ok, half = ("做好、量過", {"bold": True, "color": T.ACCENT_3}), ("還缺一塊", {"bold": True, "color": RED})
    rows = [["五步", "現在", "還缺什麼"],
            ["1 路由", [ok, ("　先查名字、挑一種、挑手冊的一節", {})], "—"],
            ["2 缺資訊就問人", [half, ("　看不出是哪一種、對到好幾個，會列出來給你選", {})], "說的名字不在名單上：由程式問是哪一個"],
            ["3 照預設做法", [half, (f"　人問的事 {len(F['asks'])} 節、推來的事件 {len(F['books'])} 節都寫好了", {})], "「為什麼卡住」接到排查手冊；推來的事件接上網頁"],
            ["4 需要時才讀知識拓樸", [ok, ("　流程卡、資料地圖、事件字典，都是程式在讀", {})], "—"],
            ["5 都沒有時", [ok, ("　AI 照技能清單自己找；比較慢、比較容易錯", {})], "常問的陸續寫進手冊，走到這裡的就越來越少"]]
    table(s, 0.35, 1.42, 12.62, rows, [2.6, 5.4, 4.62], size=11.5, h_row=0.46, fills={(k, 0): (DOC, 0.9) for k in range(1, 6)})
    text(s, 0.35, 4.72, 6.2, 2.3, [
        [("接下來（照順序）", {"size": 13, "bold": True, "color": ACTC["程式"]})],
        [("1. 準備：檔案放哪、換主機一個指令檢查、原始文本的分頁、網頁按鈕決定開哪些領域（離線做好，真模型等 commit 後量）", {"size": 11})],
        [("2. 系統狀態：資料庫讀不到改讀網頁的清單；到站提醒對上了再說車在哪", {"size": 11})],
        [("3. 推來的事件整條打通：照排查手冊查、網頁通知；一步等太久，主動提醒", {"size": 11})],
        [("4. 人問的先只收固定的問法；別的領域一個一個加，測的時候只開那一個", {"size": 11})],
        [("5. 之後：換說法、名字說錯、跨領域的需求", {"size": 11})]],
         fill=ACTC["程式"], tint=0.9, margin=0.12, after=4, name="接下來")
    text(s, 6.75, 4.72, 6.22, 2.3, [
        [("等你定的（草案）", {"size": 13, "bold": True, "color": RED})],
        [("「剛剛的結論記下來」：指出是對話的哪幾行，把那幾行的原文存起來", {"size": 11.5})], [("昨天談過的：之前的對話也有清單，問得到", {"size": 11.5})],
        [("（框架討論紀錄〈記憶〉；待辦 #150）", {"size": 10, "color": T.TEXT_2})]],
         fill=RED, tint=0.92, margin=0.12, after=4, name="等你定的")
