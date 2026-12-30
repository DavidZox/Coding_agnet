"""第 0 章最前面四張：通用的框架（不管從哪裡進來都走同樣五步）、最新架構（一句話從頭到尾，哪一步看哪一本手冊、誰寫的誰做的）、手冊與知識拓樸與
技能各管什麼放在哪裡、調度系統手冊第二部分「人問的事」有哪幾節；接著錨點一張（每一節有哪些題目守著、量到幾題）、請它記住一張（網頁、可以調的參數、做到哪與接下來 2026-12-25 併進白話版：plain_slides.py）
（使用者 2026-12-22 第四十八、四十九次：「目前是不是有一個通用的框架其實已經體現出來了」「有時候你說程式，有時候又說手冊…會有點混亂」「幫我加入簡報中」；
第五十二次：「這個手冊是哪個手冊啊」「目前的最新架構再麻煩幫我對應到簡報中」；框架討論紀錄〈領域手冊〉〈先查〉〈時效〉〈再確認〉）。
build_deck.py 叫它（借用那裡的小工具）；數字與檔名是 deck_data.five 照現在的文件算的，手冊的每一節是照現在的 HANDBOOK.md 讀的。
紅虛線、紅字＝定了、還沒做的：「為什麼」接到排查手冊、名字不在名單上由程式問是哪一個（做好了就改成實線、改說法）。
系統推來的事件那一欄 2026-12-27 跟著推來的事件收起來（doc/收起來的部分.md 第 4 節；三欄的版本在 git 5a259be）。
"""


def slides(B, F):
    """B：build_deck.py 的名稱空間；F：D["five"]。"""
    T, ACTC, MSO_ANCHOR, PP_ALIGN = B["T"], B["ACTC"], B["MSO_ANCHOR"], B["PP_ALIGN"]
    content, rect, text, arrow, chip, paras, frame, table, LINKS = (B[k] for k in ("content", "rect", "text", "arrow", "chip", "paras", "frame", "table", "LINKS"))
    DOC, RED = ACTC["資料"], T.ACCENT_6
    page = {d["key"]: ("data", k) for k, d in enumerate(B["D"]["data"])}
    short = {k: v.replace("agent_core/", "") for k, v in F["refs"].items()}

    # ---------------------------------------------------------------- 一、同樣五步
    # 第一百零九次：第一段「一句話怎麼走：都是同樣五步」併進來（那一張的白話、例子與最後一句放在右邊一欄與最下面），build_deck.py 的 MOVE 把這一張搬到第一段
    A = B["D"].get("ask")
    q, part = (A["ask"], A["part"]) if A else ("S1 到哪了？", "工作包走到哪")
    s = content("一句話怎麼走：不管從哪裡進來，都走同樣五步", key="five",
                sub="通用的框架：你問的每一句都走這五步（之後再接別的入口也一樣）。藍＝程式、橘＝AI、紅＝人；紫色的字＝文件寫的；紅字、紅虛線＝定了、還沒做的")
    X, LW, GAP, Y0, RH = (1.98, 5.42), 3.3, 0.06, 2.18, 0.82
    X3, W3 = 8.86, 4.09
    heads = (("你問的，在主 session", f"第一關（{short['main']}）", "人", "conv"), ("你問的，進到領域（例：調度系統）", f"主 session 的交辦單 → 領域 session（{short['domain']}）", "人", "domain"))
    for x, (name, where, who, key) in zip(X, heads):
        c = rect(s, x, 1.46, LW, 0.58, ACTC[who], 0.75)
        paras(frame(c, 0.04, MSO_ANCHOR.MIDDLE), [[(name, {"size": 12, "bold": True, "color": T.TEXT_1 if who == "系統" else ACTC[who]})],
                                                  [(where, {"size": 8, "color": T.TEXT_2})]], align=PP_ALIGN.CENTER)
        LINKS.append((c, page[key]))
    arrow(s, X[0] + LW, 1.75, X[1], 1.75)
    c = rect(s, X3, 1.46, W3, 0.58, ACTC["人"], 0.9)
    paras(frame(c, 0.04, MSO_ANCHOR.MIDDLE), [[("白話＋例", {"size": 12, "bold": True, "color": ACTC["人"]})],
                                              [(f"例：「{q}」（「二、走一次」錄的那一句）", {"size": 8, "color": T.TEXT_2})]], align=PP_ALIGN.CENTER)
    plain = [("分到哪一件事", "程式先查你說到的名字；AI 從清單挑「是哪一種事、交給哪個領域」", f"「S1」是工作包 → 調度系統的事 → 手冊〈{part}〉"),
             ("缺了才問人", "看不出是哪一個、對到好幾個，才列按鈕問你", "不缺，不用問"),
             ("照手冊做", "手冊寫好「這種事怎麼查」，程式照著查；AI 不用挑工具", f"程式照〈{part}〉查 S1"),
             ("要用到才查知識", "工作有哪幾步、每個字的意思（流程卡、事件字典），由程式讀", "流程卡：工作包有哪幾步，走到哪一步"),
             ("手冊沒有才讓 AI 找", "照技能清單一步一步找；比較慢、比較容易錯", "這一句不用")]
    steps = [("1", "路由", "挑是哪一件事"), ("2", "缺資訊", "少了才問人"), ("3", "預設做法", "照手冊寫的做"), ("4", "知識拓樸", "要用到才載入"), ("5", "都沒有時", "手冊沒有這件事")]
    # 每一格：(誰做, 說法, 小字, 紅＝還沒有手冊（True）、紫＝那句是文件寫的（DOC）、灰＝說明（None）)
    cells = [
        [("AI", "程式先查名字是什麼，AI 再從清單挑", f"各領域的名單、管的東西；對話手冊 {len(F['kinds'])} 種事", DOC),
         ("AI", "AI 從手冊的目錄挑一節", f"第二部分「人問的事」{len(F['asks'])} 節；只列跟查到的名字有關的", DOC)],
        [("程式", "名字哪裡都沒有、挑不出來，才問你", "剛查過又問：是問剛剛那次，還是接著問現在的", None),
         ("程式", "對到好幾個，列出來給你選", "還沒做：說的名字不在名單上，由程式問是哪一個", RED)],
        [("程式", "照挑的那一種做", "對話手冊：直接回、照先前的回、自己做、交辦、列按鈕", DOC),
         ("程式", "程式照那一節做，AI 說一兩句", "下面附系統查到的原文；做不到的直接說", DOC)],
        [("程式", "挑了「問先前的」，才載入那幾節", f"對話知識拓樸：{len(F['drawers'])} 節", DOC),
         ("程式", "技能自己去讀，算好一句才給 AI", f"流程卡、資料地圖（{F['maps']} 節）、事件字典（{F['events']} 種）", DOC)],
        [("人", "列按鈕，由你挑", "每一顆附理由", None),
         ("AI", f"AI 照技能清單自己找，最多 {F['steps']} 步", "手冊沒有的、照手冊沒拿到的才走到這裡；「為什麼」現在也走這裡", RED)],
    ]
    for k, ((no, name, say), row) in enumerate(zip(steps, cells)):
        y = Y0 + k * (RH + GAP)
        c = rect(s, 0.35, y, 1.55, RH, T.TEXT_1, 0.0)
        paras(frame(c, 0.05, MSO_ANCHOR.MIDDLE), [[(f"{no}　{name}", {"size": 13, "bold": True, "color": T.BACKGROUND_1})], [(say, {"size": 9, "color": T.BACKGROUND_2})]], align=PP_ALIGN.CENTER)
        for x, (who, what, note, missing) in zip(X, row):
            c = rect(s, x, y, LW, RH, ACTC[who], 0.85, line=RED if missing is True else None, dash=missing is True, lw=2.0)
            paras(frame(c, 0.07, MSO_ANCHOR.MIDDLE), [[(what, {"size": 11, "bold": True, "color": ACTC[who]})],
                                                      [(note, {"size": 8.5, "color": RED if missing is True else missing or T.TEXT_2})]])
        head, say, eg = plain[k]
        text(s, X3, y, W3, RH, [[(head + "：", {"size": 9, "bold": True}), (say, {"size": 8.5})], [("例：", {"size": 8.5, "bold": True, "color": ACTC["人"]}), (eg, {"size": 8.5})]],
             fill=ACTC["人"], tint=0.93, margin=0.07, anchor=MSO_ANCHOR.MIDDLE, after=1, name="白話＋例")
    done = f"（這一次 {A['seconds']:.1f} 秒、叫 AI {A['calls']} 次）" if A else ""
    text(s, 0.35, 6.6, 12.6, 0.7, [[("最後：", {"size": 10.5, "bold": True}), ("AI 照查到的寫一兩句 → 程式核對號碼與名字都在查到的結果裡 → 回給你，下面附原文", {"size": 10.5}),
                                    (done, {"size": 9.5, "color": T.TEXT_2})],
                                   [("手冊寫「該怎麼做」（人改）；程式讀它、照做、核對；AI 只在要挑、要說的時候出手。換一個領域，換的是手冊與資料，程式一樣。", {"size": 10.5, "bold": True}),
                                    ("（系統推來的那一欄 2026-12-27 收起來）", {"size": 9, "color": T.TEXT_2})]],
         fill=T.TEXT_2, tint=0.94, margin=0.08, after=2, anchor=MSO_ANCHOR.MIDDLE, check=False)

    # ---------------------------------------------------------------- 二、最新架構（「S1 到哪了？」從頭到尾，哪一步看哪一本手冊）：第一百零九次併進第二段的「整條路」
    #                                                                   （ask_slides.walk_rows：每一站的五步、文件寫的、程式做的、AI 做的；最下面兩句也搬過去）
    # ---------------------------------------------------------------- 三、各管什麼、放在哪裡
    s = content("手冊、知識拓樸、技能：各管什麼、放在哪裡", key="five_where", sub="一個領域一個資料夾、檔名固定：新的領域放一樣的檔名，程式就讀得到（2026-12-22 集中；以前調度系統的分在五個資料夾）")
    n = F["names"]
    def peer(say):          # 業界叫什麼（第一百二十二次，使用者問業界是不是同時都有；對照與出處在〈業界對照：手冊、知識拓樸、技能檔〉）
        return [(say, {"size": 9, "color": T.ACCENT_1})]
    rows = [["名稱", "管什麼", "誰讀", "業界叫什麼"],
            [[("對話手冊", {"bold": True})], "你說的話分成哪幾種、各怎麼做", "程式列成選項，AI 挑", peer("對話流程、系統主題")],
            [[("對話知識拓樸", {"bold": True})], "這段對話有什麼：說過的、存過的、在追的、通知、等你回的", "要用到時，程式才載入給 AI", peer("對話狀態、記憶")],
            [[("領域手冊", {"bold": True})], [(f"這個領域的事該怎麼做，一件事一節。第一部分：排查手冊（{len(F['books'])} 節）；", {}), (f"第二部分：人問的事（{len(F['asks'])} 節，下一張）", {})],
             "程式照著做", peer("runbook、playbook、SOP")],
            [[("領域知識拓樸", {"bold": True})], f"系統裡有什麼、怎麼相連：資料地圖 {F['maps']} 節、流程卡 {F['flows']} 張、事件字典 {F['events']} 種", "幾乎都是程式讀，AI 只看到結果",
             peer("拓樸、知識圖、語意層")],
            [[("讀法檔", {"bold": True})], "從哪裡讀：網址、資料庫、欄位叫什麼", "程式", peer("連接器、資料來源")],
            [[("技能書", {"bold": True})], f"一個工具怎麼用（{F['tools']} 份，各領域共用）", "AI 挑到了才看", peer("skill（SKILL.md）、工具定義")],
            [[("技能腳本", {"bold": True})], f"工具本身，真的去查、去算（{F['scripts']} 支）", "程式執行", peer("工具、腳本")],
            [[("程式", {"bold": True, "color": ACTC["程式"]})], "讀手冊、照做、核對；不另外藏一套做法", "—", peer("harness、護欄")]]
    table(s, 0.35, 1.45, 7.35, rows, [1.25, 3.0, 1.6, 1.5], size=10, h_row=0.42, fills={(k, 0): (DOC, 0.85) for k in range(1, 8)})
    text(s, 0.35, 5.8, 7.35, 0.25, [[("業界叫什麼、三樣是不是同時都有：", {"size": 9, "color": T.TEXT_2}),
                                      ("〈業界對照：手冊、知識拓樸、技能檔〉", {"size": 9, "color": T.ACCENT_1, "link": ("peer", "framework_layout")})]], margin=0.02, check=False)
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
    text(s, 8.05, 6.5, 4.85, 0.4, [[("點名字跳到那一份的說明（四、細節：資料文件）", {"size": 9, "color": T.TEXT_2})]], margin=0.02, check=False)
    text(s, 0.35, 6.2, 7.35, 0.75, [[("排查手冊就是調度系統手冊的第一部分。", {"size": 11.5, "bold": True, "color": DOC}),
                                    ("人問「某台車出了什麼事」時，技能 handbook_check 照它一步一步查（「/」叫）；系統推來的事件原本也照它查，2026-12-27 收起來。", {"size": 10.5})]],
         fill=DOC, tint=0.9, margin=0.08, anchor=MSO_ANCHOR.MIDDLE, name="定位")

    # ---------------------------------------------------------------- 三之二、標準框架（第一百一十七次定的；格子照現在的檔案算：deck_data.standard，統一的每一步重產就跟著變）
    S = B["D"].get("std")
    if S:
        s = content("標準框架：每個資料夾一樣的格子，每一支技能一樣的格式", key="five_std",
                    sub="使用者 2026-12-29 定的（「每一個技能，每一個腳本都要統一」）：照六步改，每一步量過才做下一步；左邊的格子照現在的檔案算，改一步重產一次")

        def cell(done, say):
            return [(("✓ " if done else "") + say, {"bold": not done, "color": T.TEXT_1 if done else RED})]

        def head(name, say):
            return [(name, {"bold": True}), ("\n" + say, {"size": 8.5, "color": T.TEXT_2})]
        rows = [["格子"] + [r["label"] for r in S],
                [head("技能清單", "只當目錄")] + [cell(r["listed"] and not r["practice"], ("有" if not r["practice"] else "〈做法〉要搬走") if r["listed"] else "新寫") for r in S],
                [head("手冊", "照情況的做法")] + [cell(r["handbook"], "有" if r["handbook"] else "先寫通用的") for r in S],
                [head("知識拓樸", "事實與名詞")] + [cell(r["map"], "有" if r["map"] else "先寫通用的") for r in S],
                [head("技能", "有骨架、參數表的／全部")] + [cell(r["skeleton"] == r["total"], f"{r['skeleton']}／{r['total']}") for r in S]]
        table(s, 0.35, 1.45, 7.75, rows, [1.55] + [6.2 / len(S)] * len(S), size=10, h_row=0.6, fills={(k, 0): (DOC, 0.85) for k in range(1, len(rows))})
        text(s, 0.35, 4.75, 7.75, 1.35, [
            [("每一支技能一樣的格式：", {"size": 11, "bold": True, "color": DOC}),
             ("開頭（名字、一句說明＝技能清單那一行、參數表）→ 什麼時候用 → 骨架（只有一步也寫一步）→ 不行時換什麼 → 做法的道理", {"size": 10.5})],
            [("參數表：", {"size": 11, "bold": True, "color": DOC}),
             ("每個參數寫種類、要不要、沒給時怎麼辦（例：目標容器由程式補）、用之前先查什麼（#214）；「從清單挑」就是選項路由", {"size": 10.5})],
            [("每一支腳本：", {"size": 11, "bold": True, "color": DOC}), ("跑之前先檢查參數、跑完留一份給程式看的結果紀錄（收據）", {"size": 10.5})]],
             fill=DOC, tint=0.92, margin=0.1, after=3, anchor=MSO_ANCHOR.MIDDLE, name="格式")
        rows = [["格子", "誰讀", "什麼時候載入", "誰觸發"],
                [[("領域的清單", {"bold": True})], "程式組成主 session 的清單", "每一句", "程式"],
                [[("技能清單", {"bold": True})], "程式組成領域 session 的清單", "選了那個資料夾", "程式"],
                [[("手冊", {"bold": True})], "程式照做；AI 只挑哪一節", "挑了那個資料夾", "程式"],
                [[("知識拓樸", {"bold": True})], "程式查、附上字的意思", "用到才讀", "程式"],
                [[("技能", {"bold": True})], "AI 挑、填參數表；程式照骨架跑", "清單一行，挑了才給參數表", "AI；人用「/」"],
                [[("腳本", {"bold": True})], "程式", "骨架跑到那一步", "程式"],
                [[("測試題", {"bold": True})], "程式", "評測", "人"]]
        table(s, 8.3, 1.45, 4.68, rows, [0.95, 1.6, 1.33, 0.8], size=9, h_row=0.5, fills={(k, 0): (DOC, 0.85) for k in range(1, len(rows))})
        text(s, 8.3, 5.55, 4.68, 0.55, [[("除了發生過的事（程式存），每一格都是人改；給 AI 的字放 prompts/。", {"size": 9.5, "color": T.TEXT_2})]],
             margin=0.04, anchor=MSO_ANCHOR.MIDDLE, check=False)
        text(s, 0.35, 6.25, 12.63, 0.75, [[("六步：", {"size": 11, "bold": True, "color": RED}),
                                          ("0 文件 ✓ → 1 程式先學會（AI 看到的字不變）✓ → 2 找檔案、讀程式（要讀的檔案與行號由程式到磁碟上查）✓ → 3 調度系統（3a 換成技能檔 ✓、"
                                           "3b 排查手冊改用技能 ✓）✓ → 4 容器與 ROS 2、音檔與影像檔 → 5 主 session（挑技能 → 填參數表 → 程式跑）→ 6 收尾：舊的那條路刪掉、架構圖照新的格子重畫",
                                           {"size": 10.5})]],
             fill=RED, tint=0.95, line=RED, dash=True, margin=0.1, anchor=MSO_ANCHOR.MIDDLE, name="六步")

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
                sub="改了手冊或程式就重跑：26b 守住的掉了一題，就是改壞了（e4b 照跑、只記錄）。題目放在 evals/anchors/，一題一列；加題目不用改程式")
    rows = [["手冊的節", *A["kinds"], *(m.split(":")[-1] for m in A["models"])]]
    for r in A["rows"]:
        rows.append([[(r["title"][-1], {"bold": True})], *(str(n or "—") for n in r["kinds"]), *(f"{a}／{b}" for a, b in r["scores"])])
    rows.append([[("合計", {"bold": True})], *(str(sum(r["kinds"][k] for r in A["rows"])) for k in range(len(A["kinds"]))), *([(f"{a}／{b}", {"bold": True})] for a, b in A["scores"])])
    more = len(A["models"])
    table(s, 0.35, 1.45, 8.3, rows, [8.3 - 4 * 0.85 - more * 0.95] + [0.85] * 4 + [0.95] * more, size=10, h_row=min(0.44, 4.4 / len(rows)),
          fills={(k, 0): (DOC, 0.88) for k in range(1, len(rows))})      # 節多了列就矮一點，表不壓到下面的「怎麼讀」
    if A["models"]:
        text(s, 0.35, 6.12, 8.3, 0.9, [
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
        [("「把 S9 取消」：", {"size": 10.5, "bold": True}), ("被當成要記住的事。後來記住改成按鈕，清單上沒有這一種了。", {"size": 10.5})],
        [("測試自己的錯：", {"size": 10.5, "bold": True}), ("假的工具說的話跟真的不一樣，也一起改。", {"size": 10.5})]],
         fill=ACTC["程式"], tint=0.92, margin=0.12, after=5, name="抓到的")

    # ---------------------------------------------------------------- 網頁、可以調的、做到哪與接下來：在白話版（plain_slides.py）
    picture, HERE = B["picture"], B["HERE"]
    # ---------------------------------------------------------------- 七、請它記住
    s = content("請它記住：按「記住」，AI 寫一句，你按「存」才存", key="remember",
                sub="第一百一十四次改成按鈕（使用者：「先做成一個介面上的按鈕，讓我主動觸發他記憶」），整理的是另外叫的一次、看整段對話（「他應該是一個獨立session在做的事情」）；在對話裡說「記住」不會存。只存在這台（logs/memory.json），不進 git；要不要拿掉由你決定")
    rows = (("人", "① 寫一段、按「記住」", "輸入框寫「S1 是急件」，按旁邊的「記住」（命令列打「/記住 …」）"),
            ("AI", "② 寫一句要記的事", "另外叫一次 AI 看這段對話從頭到尾（原始紀錄，連 AI 的回答），只寫兩樣：要記的事（一句）、指的是哪幾句（編號）；說沒有指著對話的，照你寫的原話存"),
            ("程式", "③ 補齊、核對，做成一張卡", "照編號抄原文；名單查說到的東西（S1）；名字對不上、叫不到 AI → 改存你寫的原話，卡片寫為什麼；以前存的說到同一個東西的列出來、不先勾"),
            ("人", "④ 看過卡片，按「存」", "按了才存（勾了的舊的標「被取代」）；存了沒寫在卡片上，對話不多一則。按「取消」就不存"),
            ("程式", "⑤ 之後拿出來", "說到 S1，答案下面多一行「你請我記住的：…」。沒說到東西的（「以後都先講結論」），每次回答前先給 AI 看"))
    for k, (who, head, say) in enumerate(rows):
        y = 1.45 + k * 0.76
        c = rect(s, 0.35, y, 6.0, 0.7, ACTC[who], 0.86)
        paras(frame(c, 0.08, MSO_ANCHOR.MIDDLE), [[(head + "　", {"size": 11.5, "bold": True, "color": ACTC[who]}), (say, {"size": 10})]])
        if k:
            arrow(s, 3.35, y - 0.06, 3.35, y)
    picture(s, B["os"].path.join(HERE, "網頁_記住的事.png"), 6.55, 1.45, 6.42, 3.58)
    table(s, 0.35, 5.25, 12.62, [["記憶分三層", "誰寫的", "放在哪裡", "多久"],
                                 [[("經過：每一句問答、查到什麼", {"bold": True})], "程式", "這台的 logs/（原始紀錄一段對話一份）", "原始紀錄只加不改、一直留著；查到的結果留最近 200 筆"],
                                 [[("你請它記的", {"bold": True})], "AI 寫一句、你按「存」（原話一起存）", "這台的 logs/memory.json", "只有你能拿掉"],
                                 [[("長期的知識", {"bold": True})], "人看過才收（強模型可以先整理）", "手冊、知識拓樸（跟程式一起走）", "一直在，每一節有錨點守著"]],
          [3.0, 3.1, 3.1, 3.42], size=10.5, h_row=0.42, fills={(k, 0): (DOC, 0.9) for k in range(1, 4)})
