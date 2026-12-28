"""白話版「一句話走到 AI」那五張（plain_slides.py 在「一句話怎麼走：五步」後面叫它；資料是 chain_data.py 收的，deck_data.py 有 --talk 才有）。
使用者 2026-12-25 第八十二次之二：「能把兩個session目前從使用者問題到給AI的上下文中，這中間的鏈路白話的對照實際文本內容跟我說一遍嗎」「你上面這個說明加入說明簡報中」。

一張一件事：整條路（兩個 session、叫 AI 三次；紅色號碼是 12-25 修的三個地方）→ 第 1 站收到的四樣 → 第 2、3 站收到的 → 另一條路（問先前的）
→ 手冊與知識拓樸在兩邊各做什麼（加上程式先查的順序）。原文都是錄的那一次真的送出去的字：太長的剪短、加「…」，工作包的長編號只留前 8 碼；每一段標明從哪裡來。
"""
import json
import re

UUID = re.compile(r"([0-9a-f]{8})-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(::[^｜\s]*)?")
FIX = "①②③"


def slides(B, C, more):
    """B：build_deck.py 的名稱空間；C：deck_data.py 寫的 JSON 裡的 chain；more：plain_slides.py 的「細節」（右下角）。"""
    T, ACTC, MSO_ANCHOR, PP_ALIGN = B["T"], B["ACTC"], B["MSO_ANCHOR"], B["PP_ALIGN"]
    content, rect, text, arrow, paras, frame, table, units, MSO_CONNECTOR, Inches, Pt = (
        B[k] for k in ("content", "rect", "text", "arrow", "paras", "frame", "table", "units", "MSO_CONNECTOR", "Inches", "Pt"))
    DOC, RED, PRO, AI, MAN, GRAY = ACTC["資料"], T.ACCENT_6, ACTC["程式"], ACTC["AI"], ACTC["人"], T.TEXT_2
    f, d, r, site = C["first"], C["domain"], C["recall"], C["sites"]
    pk = d["pick"]
    picked = f["picked"][0].split("：", 1)[-1]
    matter = d["menu"][int(pk["matter"]) - 1]
    obj = re.search(r"對象：([^；）]+)", matter).group(1)
    tracked = next(x for x in f["index"] if x.startswith(r["pick"][0] + ".")).split(". ", 1)[1].split("：", 1)[0]
    rows_at = "、".join(str(n) for n in r["lines"])
    page = {x["key"]: ("data", k) for k, x in enumerate(B["D"]["data"])}       # 第 4 章每一份文件那一張

    def cut(s, n):
        """剪到 n 個字寬（中文一個字算 2），太長的加「…」。"""
        out, u = "", 0.0
        for ch in s:
            u += units(ch)
            if u > n:
                return out + "…"
            out += ch
        return out

    def said(x):
        """AI 回的那一句加引號；本身有「」的用『』。"""
        return f"『{x}』" if "「" in x else f"「{x}」"

    def short(s):
        """工作包的長編號只留前 8 碼。"""
        return UUID.sub(lambda m: m.group(1) + "…", s)

    def pin(s, x, y, k):
        """紅底白字的號碼（12-25 修的第 k+1 個地方），圓心在 (x, y)。"""
        c = rect(s, x - 0.15, y - 0.15, 0.3, 0.3, RED, 0.0, radius=0.5)
        paras(frame(c, 0, MSO_ANCHOR.MIDDLE), [[(str(k + 1), {"size": 11, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)

    def path(s, pts, color, width=1.5):
        """折線：前面幾段是線，最後一段有箭頭（build_deck.py 的 route 在白話版之後才定義）。"""
        for (x1, y1), (x2, y2) in zip(pts[:-2], pts[1:-1]):
            c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
            c.line.color.theme_color = color
            c.line.width = Pt(width)
        arrow(s, *pts[-2], *pts[-1], color, width)

    def tag(name, color, size=9):
        return (f"〔{name}〕", {"size": size, "bold": True, "color": color})

    def box(s, x, y, w, h, head, lines, color, size=10, dash=False):
        """一站：粗體的標題＋幾行（字串，或 [(字, 樣式)]）。"""
        items = [[(head, {"size": size + 1.5, "bold": True, "color": color})]] + [ln if isinstance(ln, list) else [(ln, {"size": size})] for ln in lines]
        text(s, x, y, w, h, items, size=size, fill=color, tint=0.88, line=color if dash else None, dash=dash, margin=0.1, after=3,
             anchor=MSO_ANCHOR.MIDDLE, name=head)

    def raw(s, x, y, w, h, rows, size=9, name="原文"):
        """原文：淺灰底，一段一行，前面標從哪裡來。"""
        text(s, x, y, w, h, rows, size=size, fill=GRAY, tint=0.94, margin=0.1, after=2, name=name)

    def fixed(s, x, y, w, h, items, size=10):
        """12-25 修的：[(第幾個, 粗體, 說明)]。"""
        text(s, x, y, w, h, [[("12-25 修的", {"size": size + 1.5, "bold": True, "color": RED})]]
             + [[(FIX[k] + " ", {"size": size + 1, "bold": True, "color": RED}), (head, {"size": size, "bold": True}), ("：" + say, {"size": size})]
                for k, head, say in items], size=size, fill=RED, tint=0.93, margin=0.1, after=3, anchor=MSO_ANCHOR.MIDDLE, name="12-25 修的")

    # ---------------------------------------------------------------- 1. 整條路
    s = content("一句話走到 AI：兩個 session、叫 AI 三次", key="plain_chain",
                sub=f"例：網頁上問「{f['said']}」（接模擬的調度系統、26b 真的問的那一次）；紫＝人改的文件、藍＝程式、橘＝AI；紅色號碼＝12-25 修的三個地方（下面）")
    Y1, Y2, BH = 1.6, 3.85, 1.5
    for y, head, say in ((Y1, "主 session", "跟你對話、記得說過的"), (Y2, "領域 session", "只管調度系統")):
        c = rect(s, 0.37, y, 0.95, BH, T.TEXT_1, 0.0)
        paras(frame(c, 0.04, MSO_ANCHOR.MIDDLE), [[(head, {"size": 12, "bold": True, "color": T.BACKGROUND_1})], [(say, {"size": 9, "color": T.BACKGROUND_2})]],
              align=PP_ALIGN.CENTER, after=4)
    box(s, 1.45, Y1, 1.35, BH, "你", [f"「{f['said']}」"], MAN)
    box(s, 3.05, Y1, 2.75, BH, "程式先查（AI 還沒看到）", ["名字：系統現在的名單上有沒有、是什麼", "手冊的字：說到哪一節認得的字", "目錄：先前的東西有哪幾種（不放內容）"], PRO)
    box(s, 6.05, Y1, 2.15, BH, "第 1 站　AI", ["挑是哪一種（一般對話、問先前的、調度系統…）", f"回：{f['pick'][0]}＝{picked}"], AI)
    box(s, 8.45, Y1, 2.0, BH, "程式照挑的走", ["挑了領域 → 交出去", "挑了問先前的 → 載入那幾行"], PRO)
    box(s, 10.7, Y1, 2.27, BH, "另一條路：問先前的", ["AI 只照載入的那幾行答 → 程式核對 → 回給你（第 4 張）"], AI, dash=True)
    for x1, x2 in ((2.8, 3.05), (5.8, 6.05), (8.2, 8.45)):
        arrow(s, x1, Y1 + BH / 2, x2, Y1 + BH / 2)
    arrow(s, 10.45, Y1 + BH / 2, 10.7, Y1 + BH / 2, dash=True)
    path(s, [(9.45, Y1 + BH), (9.45, 3.5), (2.75, 3.5), (2.75, Y2)], GRAY)
    text(s, 3.0, 3.18, 6.3, 0.3, [[("交給調度系統（程式查到的名字一起交）", {"size": 9.5, "color": GRAY})]], margin=0, check=False)
    box(s, 1.45, Y2, 2.6, BH, "第 2 站　AI", ["挑手冊的哪一節（目錄：調度系統手冊，車在哪…電量）", f"回：第 {pk['matter']} 節，問的是「{pk['what']}」"], AI)
    box(s, 4.3, Y2, 3.15, BH, "程式照那一節查", ["先核對：問的是手冊管的東西（車、工作包、站）", f"照手冊寫的做法查：{d['skill']}",
                                             [("用知識拓樸", {"size": 10, "bold": True, "color": DOC}), ("把系統的字翻成白話", {"size": 10})]], PRO)
    box(s, 7.7, Y2, 2.6, BH, "第 3 站　AI", ["看結果說一兩句：", said(d["reply"])], AI)
    box(s, 10.55, Y2, 2.42, BH, "程式核對 → 回給你", ["號碼、名字要在查到的結果裡", "回答下面附查到的原文"], PRO)
    for x1, x2 in ((4.05, 4.3), (7.45, 7.7), (10.3, 10.55)):
        arrow(s, x1, Y2 + BH / 2, x2, Y2 + BH / 2)
    for k, x, y in ((0, 5.8, Y1), (0, 1.45, Y2), (1, 8.45, Y1), (2, 4.3, Y2)):
        pin(s, x, y, k)
    loc = {k: site[k].replace("agent_core/", "") for k in ("mood", "several", "only")}
    fixes = (("在問、叫它不要的，不當成要它做事（句型站）", "「S1 取消了嗎？」「不要取消 S1」都不寫「『取消』是〈要改調度系統的〉的說法」；「把 S1 取消」判成現在就做，照寫", "mood"),
             ("AI 多挑的「一般對話」不算", "程式已經查到問的是手冊裡的事，就照那個領域做，不列兩個按鈕", "several"),
             ("是哪一個，由程式填（#172）", "請它做事的那幾節，AI 那一格寫錯、這句又只說到一個（S1），程式填 S1", "only"))
    rows = []
    for k, (head, say, key) in enumerate(fixes):                       # 一個修法兩行：名稱與程式的位置、怎麼修
        rows += [[(FIX[k] + " ", {"size": 11.5, "bold": True, "color": RED}), (head, {"size": 10.5, "bold": True}),
                  ("　程式：" + loc[key], {"size": 8.5, "color": T.ACCENT_1})], [("　　" + say, {"size": 9.5})]]
    text(s, 0.37, 5.55, 8.4, 1.35, rows, size=9.5, fill=RED, tint=0.93, margin=0.08, after=1, anchor=MSO_ANCHOR.MIDDLE, name="修的")
    text(s, 8.95, 5.55, 4.02, 1.35, [[("一句話記", {"size": 12, "bold": True, "color": DOC})],
                                     [("手冊", {"size": 11.5, "bold": True, "color": DOC}), ("回答「這是哪一件事、要怎麼查」；", {"size": 11.5})],
                                     [("知識拓樸", {"size": 11.5, "bold": True, "color": DOC}), ("回答「這些字、這些東西是什麼意思」。", {"size": 11.5})]],
         size=11.5, fill=DOC, tint=0.9, margin=0.12, after=3, anchor=MSO_ANCHOR.MIDDLE, name="一句話記")
    more(s, [("第一關（第三版）", "chain"), ("問先前的怎麼走", "recall"), ("哪一步看哪一本手冊", "five_walk")])

    # ---------------------------------------------------------------- 2. 第 1 站收到的四樣
    s = content("第 1 站：主 session 的 AI 收到的四樣（原文）", key="plain_chain1",
                sub="這一句第一次叫 AI 真的送出去的字（太長的剪短）；左邊＝這一段從哪裡來。到這裡 AI 只看到清單和目錄，還沒有任何內容")
    LX, LW, TX, TW = 0.37, 1.5, 1.97, 6.95

    def src(y, h, rows):
        text(s, LX, y, LW, h, rows, size=9, fill=GRAY, tint=0.9, margin=0.07, after=2, anchor=MSO_ANCHOR.MIDDLE, check=False)

    def name(x, color):
        return [(x, {"size": 10, "bold": True, "color": color})]

    def small(x):
        return [(x, {"size": 8.5, "color": T.TEXT_1})]

    blocks = [(1.5, 2.0, f"1　系統提示（{f['system_chars']:,} 字）：大部分是角色和規矩，最後一段是清單", f["options"],
               [name("對話手冊", DOC), small("清單的 1、2、3、8"), name("各領域的第一句", DOC), small("清單的 4～7（人寫的）")]),
              (3.6, 0.42, f"2　前面的對話：{f['history']} 則（人說的、AI 回的）", [], [name("這段對話", GRAY)]),
              (4.12, 0.42, f"3　你這一句（一字不改）：{f['said']}", [], [name("人說的", MAN)]),
              (4.64, 2.26, "4　程式加的一則（角色是系統）", f["look"] + ["## 先前的東西（目錄：問的是其中一種，就填它前面的編號，系統才載入內容）"] + f["index"],
               [name("程式查的", PRO), small("名字、手冊的字"), name("對話知識拓樸", DOC), small("2a～2e 的名稱和意思（幾行是程式數的）")])]
    for y, h, head, lines, tags in blocks:
        src(y, h, tags)
        raw(s, TX, y, TW, h, [[(head, {"size": 10, "bold": True})]] + [[(cut(x, 94), {"size": 9})] for x in lines], name=head[:6])
    pin(s, TX + TW - 0.2, 4.64 + 0.55, 0)
    box(s, 9.12, 1.5, 3.85, 1.75, f"AI 回的（{f['ms'] / 1000:.1f} 秒）", [f"pick：[\"{f['pick'][0]}\"]＝{f['picked'][0]}", "要交辦的事：" + cut(f["goal"], 64)], AI)
    arrow(s, 11.05, 3.25, 11.05, 3.5)
    box(s, 9.12, 3.5, 3.85, 1.15, "程式接著（不叫 AI）", [f"{f['pick'][0]} 是調度系統 → 交給調度系統的領域 session，程式查到的名字一起交"], PRO)
    pin(s, 9.12, 3.5, 1)
    fixed(s, 9.12, 4.85, 3.85, 2.05, [(0, "「手冊有這一件事」那一行", "問句裡「取消、盯著」這種要它做事的字不寫（「S1 取消了嗎？」）"),
                                      (1, "AI 多挑了「一般對話」", "程式已經查到是手冊的事，照調度系統做，不列兩個按鈕")])
    more(s, [("二、走一次：有人問（同一套，問「S1 到哪了？」）", "ch1")])

    # ---------------------------------------------------------------- 3. 第 2、3 站收到的
    s = content("第 2、3 站：領域 session 的 AI 收到什麼（原文）", key="plain_chain2",
                sub="同一句交給調度系統：先挑手冊的哪一節 → 程式照著查 → 再看結果說一兩句；〔　〕＝這一段從哪裡來（太長的剪短）")
    for x, head in ((0.37, f"第 2 站　挑手冊的哪一節（{d['pick_ms'] / 1000:.1f} 秒）"), (6.77, f"第 3 站　看結果說一兩句（{d['answer_ms'] / 1000:.1f} 秒）")):
        c = rect(s, x, 1.45, 6.2, 0.4, AI, 0.0)
        paras(frame(c, 0.06, MSO_ANCHOR.MIDDLE), [[(head, {"size": 12.5, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)
    raw(s, 0.37, 1.95, 6.2, 1.0, [[tag("固定的提示", DOC), ("系統提示", {"size": 9, "bold": True})]] + [[(x, {"size": 9})] for x in C["pick_says"]], name="第 2 站的提示")
    menu = [[(cut(x, 86), {"size": 9, "bold": x == matter, "color": AI if x == matter else T.TEXT_1})] for x in d["menu"][:-1]]
    raw(s, 0.37, 3.05, 6.2, 2.38, [[tag("人說的", MAN), (cut("【要回答的項目】" + d["items"][0], 76), {"size": 9})],
                                   [tag("程式查的", PRO), (cut("【系統查過的名字】" + d["names"][0].lstrip("- "), 74), {"size": 9})],
                                   [tag("調度系統手冊", DOC), ("【手冊】", {"size": 9, "bold": True})]] + menu
        + [[tag("程式加的", PRO), (d["menu"][-1], {"size": 9})]], name="第 2 站的這一則")
    raw(s, 0.37, 5.5, 6.2, 0.5, [[tag("AI 回的", AI), (json.dumps(pk, ensure_ascii=False), {"size": 9}),
                                  (f"　→ 第 {pk['matter']} 節，問的是「{pk['what']}」", {"size": 9.5, "bold": True})]], name="第 2 站 AI 回的")
    every = "（沒說是哪一台，查全部）" if d["skill"].split()[-1] == "robots" else ""
    text(s, 0.37, 6.07, 6.2, 0.83, [[("程式接著：", {"size": 9.5, "bold": True, "color": PRO}),
                                     (f"核對「{pk['what']}」是{obj}（第 {pk['matter']} 節的對象）✓ → 照第 {pk['matter']} 節的做法查：{d['skill']}{every}", {"size": 9.5})],
                                    [(FIX[2] + " ", {"size": 10, "bold": True, "color": RED}),
                                     ("請它做事的那幾節，AI 那一格寫錯、這句又只說到一個時，程式直接填（12-25 修的）", {"size": 9.5})]],
         size=9.5, fill=PRO, tint=0.9, margin=0.1, after=2, anchor=MSO_ANCHOR.MIDDLE, name="第 2 站程式接著")
    raw(s, 6.77, 1.95, 6.2, 1.0, [[tag("固定的提示", DOC), ("系統提示", {"size": 9, "bold": True})]] + [[(x, {"size": 9})] for x in C["answer_says"]], name="第 3 站的提示")
    raw(s, 6.77, 3.05, 6.2, 2.3, [[tag("程式照手冊查的", PRO), ("【系統照手冊查的】" + d["skill"], {"size": 9})]]
        + [[(cut(short(x), 170), {"size": 9})] for x in d["result"]]
        + [[tag("知識拓樸寫的", DOC), (cut(d["read"], 150), {"size": 9})],
           [tag("人說的", MAN), ("【使用者問的】" + d["asked"], {"size": 9})]], name="第 3 站的這一則")
    text(s, 6.77, 5.42, 6.2, 0.6, [[("「在動或拿著工作項（moving）」「電量（%）」", {"size": 9.5, "bold": True, "color": DOC}),
                                   ("：程式照調度系統的知識拓樸（讀法檔）把系統的字翻成白話", {"size": 9.5})]],
         size=9.5, fill=DOC, tint=0.9, margin=0.1, anchor=MSO_ANCHOR.MIDDLE, name="翻字")
    text(s, 6.77, 6.09, 6.2, 0.81, [[tag("AI 回的", AI, 9.5), (said(d["reply"]), {"size": 10.5, "bold": True})],
                                    [("程式接著：", {"size": 9.5, "bold": True, "color": PRO}), ("核對回答裡的號碼、名字都在查到的結果裡 ✓ → 回給你，下面附查到的原文", {"size": 9.5})]],
         size=9.5, fill=PRO, tint=0.9, margin=0.1, after=2, anchor=MSO_ANCHOR.MIDDLE, name="第 3 站程式接著")
    pin(s, 0.37, 6.07, 2)
    more(s, [("哪一步看哪一本手冊", "five_walk")])

    # ---------------------------------------------------------------- 4. 另一條路：問先前的
    s = content("另一條路：問先前的，主 session 自己答", key="plain_chain3",
                sub=f"例：同一次網頁問「{C['where']}」，背景正在追 S1：第 1 站 AI 挑了「{tracked}」，程式這時候才把內容載進來；AI 只能照那幾行答，不交給領域")
    heads = "".join(x.split("〉", 1)[0] + "〉" for x in r["heads"])
    flow = [(0.37, 2.95, "第 1 站　AI", ["收到的四樣跟電量那一句一樣（第 2 張）", f"回：{r['pick'][0]}＝{tracked}（{r['ms'][0] / 1000:.1f} 秒）"], AI),
            (3.52, 3.0, "程式載入", [f"照對話手冊〈問先前的〉寫的，載入{heads}的內容"], PRO),
            (6.72, 3.0, "AI 照那幾行答", [f"回：{r['written']}，第 {rows_at} 行＋答案（{r['ms'][1] / 1000:.1f} 秒）"], AI),
            (9.92, 3.05, "程式核對 → 回給你", [f"第 {rows_at} 行真的有寫 ✓"], PRO)]
    for k, (x, w, head, lines, color) in enumerate(flow):
        box(s, x, 1.5, w, 1.25, head, lines, color)
        if k:
            arrow(s, x - 0.2, 2.12, x, 2.12)
    raw(s, 0.37, 2.95, 12.6, 1.6, [[(f"程式載入的〈{tracked}〉（原文；AI 只能照這幾行答）", {"size": 11, "bold": True})],
                                   [tag("背景程式寫的", PRO, 10), (r["track"][0], {"size": 10})],
                                   [tag("程式算的", PRO, 10), (r["track"][1].strip(), {"size": 10})],
                                   [tag("調度系統的知識拓樸（流程卡）", DOC, 10), (r["track"][2].strip(), {"size": 10})]], size=10, name="載入的")
    text(s, 0.37, 4.7, 12.6, 0.62, [[tag("AI 回的", AI, 10.5), (said(r["answer"]), {"size": 11, "bold": True})]],
         size=11, fill=AI, tint=0.9, margin=0.12, anchor=MSO_ANCHOR.MIDDLE, name="AI 回的")
    text(s, 0.37, 5.47, 12.6, 1.2, [[("為什麼主 session 自己答得出來：", {"size": 11.5, "bold": True}),
                                      ("背景一直在更新在追的那一行，問在追的工作，照那一行答就是最新的。", {"size": 11.5})],
                                     [("「字的意思」那一行：", {"size": 11.5, "bold": True, "color": DOC}),
                                      ("是調度系統的知識拓樸寫的；程式把用到的字的意思附在資料旁邊，AI 才不會把「第 1 站」說成車現在的位置。", {"size": 11.5})]],
         size=11.5, fill=GRAY, tint=0.94, margin=0.12, after=6, anchor=MSO_ANCHOR.MIDDLE, name="為什麼")
    more(s, [("問先前的怎麼走", "recall"), ("對話知識拓樸", page["convmap"])])

    # ---------------------------------------------------------------- 5. 手冊與知識拓樸，兩邊各做什麼
    s = content("手冊和知識拓樸：兩個 session 各做什麼", key="plain_chain4",
                sub="兩份都是人改的文件，程式照著用；AI 每一次只看到它那一步需要的一小段")
    rows = [["", "主 session（跟你對話）", "領域 session（調度系統）"],
            [[("手冊（人改）", {"color": DOC})], "對話手冊：一句話可能是哪幾種（一般對話、問先前的、交給哪個領域、不清楚）→ 第 1 站的清單；挑了「問先前的」要載入哪幾種，也寫在這裡",
             "調度系統手冊：人會問的事一件一節（車在哪…電量）→ 第 2 站的目錄；每一節也寫了怎麼查，程式照著查"],
            [[("知識拓樸（人改）", {"color": DOC})], "對話知識拓樸：先前的東西有哪幾種、各是什麼意思 → 2a～2e 的目錄",
             "調度系統的知識拓樸（讀法檔、流程卡、事件字典）：系統裡的字和狀態是什麼意思 → 程式拿它把結果翻成白話，附上「讀法」「字的意思」"],
            [[("程式做的", {"color": PRO})], "先查名字和手冊的字，寫在你那句話旁邊；照 AI 挑的交出去，或載入先前的內容；核對答案", "照挑的那一節去查、翻字、核對答案"],
            [[("AI 做的", {"color": AI})], "挑一種；挑了問先前的，再照載入的那幾行答", "挑一節；看結果用一兩句回答"]]
    table(s, 0.37, 1.5, 12.6, rows, [1.7, 5.45, 5.45], size=10.5, h_row=0.52, bold_col=0,
          fills={(1, 0): (DOC, 0.85), (2, 0): (DOC, 0.85), (3, 0): (PRO, 0.85), (4, 0): (AI, 0.85)})
    text(s, 0.37, 4.38, 12.6, 1.6, [[("AI 看到你那一句之前，程式先查（有順序）", {"size": 12, "bold": True, "color": PRO})],
                                    [("1 名字：", {"size": 10.5, "bold": True}), ("你說到的名字，系統現在的名單上有沒有、是什麼（沒有、讀不到也照實寫）", {"size": 10.5})],
                                    [("2 手冊的字：", {"size": 10.5, "bold": True}), ("說到某個領域手冊認得的字，而且說到那一節管的東西（車、工作包、站）才算", {"size": 10.5})],
                                    [("3 目錄：", {"size": 10.5, "bold": True}), ("每一句都附上先前的東西有哪幾種、各幾行（不放內容）", {"size": 10.5})],
                                    [("先名字、後手冊：", {"size": 10.5, "bold": True}),
                                     ("先確定說的東西存不存在、是什麼，再判斷要的是哪一件事。調度系統的知識拓樸這時候不查，查到結果才由程式拿來翻成白話（AI 自己去讀知識拓樸的，還沒做）。",
                                      {"size": 10.5})]],
         size=10.5, fill=PRO, tint=0.92, margin=0.12, after=3, anchor=MSO_ANCHOR.MIDDLE, name="先查的順序")
    text(s, 0.37, 6.1, 12.6, 0.8, [[("一句話記：", {"size": 14, "bold": True, "color": DOC}), ("手冊回答「這是哪一件事、要怎麼查」；知識拓樸回答「這些字、這些東西是什麼意思」。", {"size": 14})]],
         size=14, fill=DOC, tint=0.9, margin=0.12, anchor=MSO_ANCHOR.MIDDLE, name="一句話記")
    more(s, [("各管什麼、放在哪裡", "five_where"), ("文件照角色分兩套", "role")])
