"""規則地圖〈你問的那條路〉的投影片（build_deck.py 在白話版後面叫它，小工具用 build_deck.py 的）：使用者第一百零六次「基本上我覺得這塊跟關鍵字有關，
或是這些跟語意判斷有關的要寫清楚，不然很難掌握整個上下文的邏輯，因為這裡很多都是在進AI前就處理了，我需要知道清楚一點，請白話說明」。

分隔頁之後四張：一張圖（一句話走六站：哪裡是程式對字、哪裡是 AI、哪裡是程式核對；程式對到字之後做的三種事；分工）→ 規則照順序兩張
（AI 開口之前、AI 挑了之後：對到了做什麼、哪一種、字寫在哪的原文、程式在哪）→ 只對字會漏什麼（rules_data.py 照現在的程式現跑的例子）。
字、行號與例子的判斷都是 rules_data.py 現找的；背景那條路（追蹤、提醒、定期檢查）的規則地圖在〈定期檢查與追蹤〉那一份。
"""
import re

DO, NARROW, HINT, PICK, WRITE, CHECK, RUN = "直接做", "縮小、擋掉", "寫給 AI 看", "AI 判斷意思", "AI 寫成人話", "程式核對", "程式照做"


def at(R, *keys):
    """程式的位置，去掉開頭的 agent_core/（剩下的第一段就是九個模組的資料夾）；同一個檔案的行號寫在一起（gate.py:170、725）。"""
    by = {}
    for k in keys:
        path, line = R["where"][k].replace("agent_core/", "", 1).rsplit(":", 1)
        by.setdefault(path, []).append(line)
    return "；".join(f"{path}:{'、'.join(lines)}" for path, lines in by.items())


def short(name):
    """手冊一節的名稱只取第一段（「電量與充電：剩多少電…」→「電量與充電」）。"""
    return re.split("[：，]", name)[0]


def join(ws):
    return "、".join(ws)


def rule_table(M, s, R, y, rows, size=9):
    """規則照順序的表：[(規則, 哪一種, 字寫在哪, (程式位置的鍵…))]；哪一種的格子塗誰做的顏色。"""
    T, A = M.T, M.ACTC
    out, fills = [["", "規則：對到了做什麼", "哪一種", "字寫在哪（手冊的原文）", "程式在哪"]], {}
    for i, (rule, kind, words, keys) in enumerate(rows, 1):
        who = A["AI"] if kind.startswith("AI") else A["程式"]
        out.append([[(str(i), {"bold": True, "size": size})], [(rule, {"size": size})], [(kind, {"bold": True, "size": size, "color": who})],
                    [(words, {"size": size - 0.5})], [(at(R, *keys) if keys else "—", {"size": size - 1, "color": T.ACCENT_1})]])
        fills[(i, 2)] = (who, 0.85)
    tb = M.table(s, 0.3, y, 12.7, out, [0.3, 4.3, 1.0, 4.5, 2.6], size=size, h_row=0.3, fills=fills)
    tb.table.rows[0].height = M.Inches(0.3)
    return tb


def big(M, R):
    """一張圖：一句話走六站；程式對到字之後做的三種事；分工。"""
    T, A, PP = M.T, M.ACTC, M.PP_ALIGN
    PRO, AI = A["程式"], A["AI"]
    s = M.content("一句話怎麼走：程式先對字，AI 判斷意思，程式再核對", key="rules_map",
                  sub="例：問「S1 到哪了？」，平常的一句叫 AI 三次；藍＝程式、橘＝AI。程式對的字都寫在手冊（人改），手冊的字原封不動出現在這一句裡才算，程式不猜意思")
    st = [("① 網頁", "程式", ["「/」開頭：照指令叫技能，不叫 AI", "在等「對嗎？」：整句剛好是手冊寫的對、不對 → 程式照做", "其他的往下走"], None),
          ("② AI 之前：先查", "程式", ["名字（S1）→ 名單上是什麼", "說到記住的字 → 多列〈記住一件事〉", "說到手冊某一節的認得的字，又說到那一節的東西 → 寫「是〈…〉的說法」",
                                  "要它做事的字、不是問句 → 只能交給那個領域", "說到名字又在問 → 不准直接回", "只留有關的領域", "叫不到 AI → 列「/」按鈕，到這裡為止",
                                  "查到的寫進「系統先查的」，接在原句後面（原句不改）"], None),
          ("③ AI 第 1 次：這一句是哪一種", "AI", ["從程式留下的清單挑：一般對話、問先前的、交給調度系統…"],
           ["不在清單上 → 再問一次", "說記下了卻沒挑記住 → 真的記", "要它做事卻挑別的 → 改交辦", "交辦單的名字對不上 → 照原話"]),
          ("④ AI 第 2 次：手冊的哪一節", "AI", [("程式先", "只列管這種東西的節（S1 是工作包），旁邊寫名字是什麼"), "AI 先寫問的是哪一個東西，再挑一節"],
           ["問的東西要是手冊管的", "請它做的那幾節，話裡要有它的認得的字", "不收 → 當成手冊沒有，照技能清單自己查"]),
          ("⑤ 照做法跑技能", "程式", ["名字由程式填進格子：status_check rmf S1", "AI 不選技能、不填參數", "前一步沒做成，後面的不做"], None),
          ("⑥ AI 第 3 次：用一兩句回答", "AI", ["看著查到的結果，用一兩句回答"],
           ["號碼、名字、時間要在查到的結果裡；只寫名字不算", "沒過交回一次；還不過 → 只給人看「系統查到的」原文", "照手冊答的，程式直接給人"])]
    ws, gap, x, y, h, h1 = [1.55, 2.6, 2.0, 2.1, 1.6, 1.88], 0.2, 0.3, 1.45, 3.2, 1.42
    for k, (title, who, lines, checks) in enumerate(st):
        w, c = ws[k], A[who]
        body = [[(title, {"size": 11, "bold": True, "color": c})]]
        for ln in lines:
            body.append([("・", {"size": 9.5}), (ln[0], {"size": 9.5, "bold": True, "color": PRO}), (ln[1], {"size": 9.5})] if isinstance(ln, tuple)
                        else [("・" + ln, {"size": 9.5})])
        M.text(s, x, y, w, h1 if checks else h, body, size=9.5, fill=c, tint=0.86, after=2, margin=0.07, name=title)
        if checks:
            M.text(s, x, y + h1 + 0.1, w, h - h1 - 0.1, [[("程式核對", {"size": 10, "bold": True, "color": PRO})]] + [[("・" + t, {"size": 9.5})] for t in checks],
                   size=9.5, fill=PRO, tint=0.86, after=2, margin=0.07, name=title + "的核對")
        if k:
            M.arrow(s, x - gap + 0.02, y + 0.5, x - 0.02, y + 0.5)
        x += w + gap
    M.text(s, 0.3, 4.74, 12.7, 0.3, [[("程式對到字之後，做的是這三種事——字對錯了，AI 改不改得回來不一樣", {"size": 11.5, "bold": True})]], margin=0.02, check=False)
    three = [("直接做（不問 AI）", "「/」指令；回「對嗎？」的對、不對。", [("字不在手冊上就不做，當成新的一句往下走。", {"size": 9.5, "color": T.TEXT_2})]),
             ("縮小 AI 能挑的、擋掉不該做的", "要它做事 → 只能交辦；說到名字又在問 → 不准直接回；只留有關的領域與手冊的節；請它做的要有認得的字。",
              [("字對錯了，AI 改不回來（", {"size": 9.5, "bold": True, "color": T.ACCENT_6}), ("只對字會漏什麼", {"size": 9.5, "bold": True, "color": T.ACCENT_1, "link": "rules_miss"}),
               ("那一張的例子大多是這種）。", {"size": 9.5, "bold": True, "color": T.ACCENT_6})]),
             ("寫在旁邊給 AI 參考", "名字是什麼；「X」是〈Y〉的說法；多列〈記住一件事〉。", [("字對錯了，AI 照意思還能不理。", {"size": 9.5, "color": T.TEXT_2})])]
    for (head, say, risk), (bx, bw) in zip(three, ((0.3, 3.9), (4.35, 4.45), (8.95, 4.08))):
        M.text(s, bx, 5.05, bw, 1.08, [[(head, {"size": 11, "bold": True, "color": PRO})], [(say, {"size": 9.5})], risk],
               size=9.5, fill=PRO, tint=0.93, after=2, margin=0.08, name=head)
    M.text(s, 0.3, 6.25, 12.7, 0.62, [[("分工：", {"size": 10, "bold": True}),
                                     ("程式對字＝手冊的字原封不動出現在這一句裡才算，字寫在手冊、人改；", {"size": 10, "bold": True, "color": PRO}),
                                     ("AI 判斷意思＝說法不同也行，但只能從程式列的清單挑，挑了程式再核對。", {"size": 10, "bold": True, "color": AI}),
                                     ("手冊每一行是不同的一件事、不是同義詞表；說法寫不完，所以不一個一個補（找意思相近的說法在待辦 #128）。", {"size": 10})]],
           size=10, fill=T.TEXT_2, tint=0.92, margin=0.08, name="分工")
    run = [("細節：", {"size": 10, "color": T.TEXT_2})]
    for k, (say, key) in enumerate((("AI 開口之前的規則", "rules_before"), ("AI 挑了之後的規則", "rules_after"), ("只對字會漏什麼", "rules_miss"))):
        run += ([("、", {"size": 10, "color": T.TEXT_2})] if k else []) + [(say, {"size": 10, "color": T.ACCENT_1, "link": key})]
    M.text(s, 5.2, 7.0, 7.05, 0.3, [run], align=PP.RIGHT, margin=0, check=False)


def before(M, R):
    """規則照順序（一）：AI 開口之前。"""
    s = M.content("AI 開口之前：程式對的字（照順序）", "程式", key="rules_before",
                  sub="一句話進來、AI 還沒看到之前程式做的事；「字寫在哪」是手冊的原文（人改，程式照讀、不另外抄），「程式在哪」的第一段是九個模組的資料夾")
    asks, ends = R["asks"], "、".join(R["ends"])
    ex = next(a for a in asks if a["name"] == R["probes"]["car"]["sections"][0])
    reqs = [a for a in asks if a["request"]]
    rows = [("「/」開頭的一句：照指令直接叫技能，不叫 AI", DO, "網頁的指令清單（打「/」就列出來）", ("slash", "direct")),
            ("在等「對嗎？」時，整句剛好是對或不對的字（句尾的標點不管；「對，就這樣」不算）→ 程式照做，不叫 AI、不進對話",
             DO, f"對話手冊〈回「對嗎？」〉（第 {R['yes_line']} 行）\n對：{join(R['yes'])}\n不對：{join(R['no'])}", ("yes_no",)),
            ("名字：有英文字母、又有數字或底線的詞（S1、amr_07），或名單上一字不差的名字 → 查名單上是什麼",
             HINT, "不是手冊：名單從調度系統讀（車、站、最近的工作包）；中文的叫法（一號車）不算", ("names", "match")),
            ("說到記住的字（要拿掉的字，要真的記過東西才算）→ 清單多列〈記住一件事〉",
             HINT, f"對話手冊〈記住一件事〉（第 {R['keep_line']} 行）\n認得的字：{join(R['keep'])}\n拿掉：{join(R['drop'])}", ("lists",)),
            ("說到手冊某一節的認得的字，又說到那一節管的東西（名字是那一種，或說了對象的字）→ 寫「『X』是〈Y〉的說法」",
             HINT, f"調度系統手冊第二部分（第 {asks[0]['line']} 行起）：{len(asks)} 節裡 {sum(1 for a in asks if a['words'])} 節寫了認得的字\n"
                   f"例〈{short(ex['name'])}〉：{join(ex['words'])}；對象：{join(ex['of'])}", ("spoken",)),
            ("要它做事的那幾節的字，說在不是問句的那一小句 → 只能交給那個領域（不給直接回、問先前的、不清楚）",
             NARROW, f"同一份手冊要它做事的 {len(reqs)} 節：〈{'〉〈'.join(short(a['name']) for a in reqs)}〉\n問句＝那一小句結尾是「{ends}」或問號", ("told", "asked", "barred")),
            ("說到名字又在問 → 不准直接回（沒查過的事不直接回答）",
             NARROW, f"在問＝有「{join(R['what'])}」，或一小句結尾是「{ends}」或問號（寫在程式裡）", ("asking", "barred")),
            ("名字對到名單、或說到手冊的字時：只留有關的領域（名單有這個名字、說到它手冊的字或它管的東西）；都沒對到就全部給",
             NARROW, f"各領域 SKILLS.md「管的東西：」那一行（調度系統：{join(R['things'])}）", ("near", "things")),
            ("叫不到 AI：照同一套字列手冊的做法，一句「/」一顆按鈕", DO, "調度系統手冊（同上：認得的字、對象、做法）", ("nomodel",)),
            ("查到的一件一行寫進「系統先查的」，接在原句後面（原句不改）", HINT, "—", ("look",))]
    rule_table(M, s, R, 1.45, rows)
    M.text(s, 0.3, 6.8, 11.9, 0.34, [[("手冊寫錯了，程式載入時就指出是哪一節：", {"size": 9.5, "bold": True}),
                                      ("對話手冊有錯，這一句先直接回答（不交辦、不用技能）；調度系統手冊有錯，照沒有手冊的方式做——不會照寫錯的字做。", {"size": 9.5})]],
           margin=0.02, check=False)


def after(M, R):
    """規則照順序（二）：AI 挑了之後。"""
    of = join(dict.fromkeys(w for a in R["asks"] for w in a["of"]))
    rows = [("AI 第 1 次：這一句是哪一種（只從上一張留下的那幾行挑；人說的那一句在最前面，後面接「系統先查的」）",
             PICK, f"對話手冊第一關的每一種：{join(R['kinds'])}（「領域的事」一個領域一行）", ("first",)),
            ("挑的要在清單上、跟它寫的要做的事對得上；不然附原因再問一次（再問改填名稱）", CHECK, "—", ("check_pick",)),
            ("說「記下了」卻沒挑記住 → 真的記；要它做事卻挑了記住或自己做 → 改交給那個領域；不准直接回卻自己回 → 不算",
             CHECK, f"對話手冊〈記住一件事〉說做了：{join(R['done'])}", ("claims", "asked", "unlooked")),
            ("交給領域：交辦單上要做什麼是 AI 寫的，名字要是人說過、查得到的，不然照人說的原話", CHECK, "—", ("goal",)),
            ("領域：只列管這種東西的節（S1 是工作包，只列對象有工作包的），旁邊寫名字是什麼、「X」是〈Y〉的說法",
             NARROW, f"調度系統手冊每一節的「對象」（{of}）", ("menu",)),
            ("AI 第 2 次：每一項是手冊的哪一節，先寫問的是哪一個東西", PICK, "每一節的名稱、查得到、人會怎麼說", ("book_pick",)),
            ("程式對過：問的東西要是手冊管的；請它做的那幾節，話裡要有它的認得的字；說到別的領域的東西不算 → 不收的當成手冊沒有，照技能清單自己查",
             CHECK, "同上（每一節的認得的字、對象）", ("accept",)),
            ("照做法跑技能：名字由程式填進格子，AI 不選技能、不填參數；前一步沒做成，後面的不做", RUN, "每一節的「做法」「沒說是哪一個」", ("plan",)),
            ("AI 第 3 次：看著查到的結果，用一兩句回答", WRITE, "—", ("book_answer",)),
            ("號碼、名字、時間要在查到的結果裡，只寫名字不算；沒過交回一次，還不過只給人看「系統查到的」原文", CHECK, "—", ("problems", "only_name")),
            ("照手冊答的：程式直接給人（主 session 不再重講），下面一顆「不是問這個」，按了照技能清單重找", RUN, "—", ("book_done", "book_button")),
            ("主 session 的 AI 自己寫回覆時（一般對話、照技能清單查回來的報告）：沒做卻說做了、列了編號的每一項沒答 → 交回", CHECK, "—", ("reply_check",))]
    ai = "、".join(str(i) for i, r in enumerate(rows, 1) if r[1] in (PICK, WRITE))
    s = M.content("AI 挑了之後：程式核對、照做（照順序）", key="rules_after",
                  sub=f"AI 每一次挑或寫完，程式都先核對才往下；橘＝AI、藍＝程式。照手冊答的一句話共叫 AI 三次（第 {ai} 條）")
    rule_table(M, s, R, 1.45, rows)


def miss(M, R):
    """只對字會漏什麼：rules_data.py 照現在的程式現跑的例子。"""
    T, A = M.T, M.ACTC
    PRO, AI, P = A["程式"], A["AI"], R["probes"]
    s = M.content("只對字會漏什麼：程式現在真的這樣判", key="rules_miss",
                  sub="每一句都照現在的程式實際判一次（不叫模型；產生簡報時現跑，程式改了、判的不一樣就不產生）；「接著會怎樣」是照程式讀的，整句真的走一次還沒測")
    word, sec = P["cancel_not"]["got"][0][0], short(P["cancel_not"]["sections"][0])
    car, ends = short(P["car"]["sections"][0]), "、".join(R["ends"])
    data = [("字對到了，意思不是", T.ACCENT_6, T.ACCENT_6),
            (f"「{P['cancel_not']['said']}」", f"「{word}」是〈{sec}〉的字，這一小句又不是問句 → 當成要它做事",
             f"只能交給調度系統，旁邊寫「『{word}』是〈{sec}〉的說法」；照手冊多半回「現在做不到」——人說的是不要取消（否定的字程式不看：待辦 #208）", NARROW),
            (f"「{P['cancel_whether']['said']}」", f"「是否」不算問句 → 一樣當成要它{word}",
             f"同上；人其實在問取消了沒（「{P['cancel_ask']['said']}」程式就算問句，不當成要它做事）", NARROW),
            (f"「{P['keep_next']['said']}」", f"「{P['keep_next']['got'][0]}」是〈記住一件事〉的認得的字", "清單多列〈記住一件事〉；AI 照意思不會挑它，沒事", HINT),
            ("意思一樣，字卻對不到", T.ACCENT_5, T.TEXT_1),
            (f"「{P['yes_ah']['said']}」「{P['yes_ok']['said']}」", "不是〈回「對嗎？」〉寫的對、不對 → 不算回答", "當成新的一句交給 AI；等著的按鈕還在，按「對」才做", DO),
            (f"「{P['whether']['said']}」", f"不算在問：沒有「哪、幾、什麼…」，結尾也不是「{ends}」或問號",
             "「說到名字又在問 → 不准直接回」擋不到：AI 挑一般對話就會沒查就回（要看 AI 怎麼挑）", NARROW),
            (f"「{P['cn_name']['said']}」", "找不到名字：中文的叫法不算（除非名單上一字不差）",
             "不查名單，「系統先查的」沒有這台車；交到調度系統也只能照「沒說是哪一個」查全部的車", HINT),
            (f"「{P['robot']['said']}」", f"「電量」對到了，可是沒說「車」（對象的字）→ 不寫是〈{car}〉",
             f"AI 只能自己從清單判；說「{P['car']['said']}」程式就會寫", HINT)]
    rows, fills, groups = [["說法", "程式現在怎麼判", "接著會怎樣（照程式讀，還沒真的走過）", "屬於哪一種"]], {}, []
    for row in data:
        i = len(rows)
        if len(row) == 3:
            rows.append([[(row[0], {"bold": True, "size": 10.5, "color": row[2]})], "", "", ""])
            groups.append(i)
            fills.update({(i, j): (row[1], 0.85) for j in range(4)})
            continue
        said, judged, then, kind = row
        rows.append([[(said, {"bold": True, "size": 10})], [(judged, {"size": 9.5})], [(then, {"size": 9.5})], [(kind, {"bold": True, "size": 9.5, "color": PRO})]])
        fills[(i, 3)] = (PRO, 0.85)
    tb = M.table(s, 0.3, 1.45, 12.7, rows, [2.45, 3.6, 5.05, 1.6], size=9.5, h_row=0.3, fills=fills)
    tb.table.rows[0].height = M.Inches(0.3)
    for i in groups:
        tb.table.cell(i, 0).merge(tb.table.cell(i, 3))
    M.text(s, 0.3, 5.55, 6.25, 1.1, [[("為什麼不一個一個補字", {"size": 11, "bold": True, "color": PRO})],
                                     [("補了「是否」「OK」，還會有下一種說法。手冊每一行寫清楚是哪一件事，換句話說的交給 AI 判斷。真的要改的是通用的一條："
                                       "否定的字（待辦 #208）、意思相近的說法（待辦 #128，像 RAG）。這一輪只寫清楚、不改。", {"size": 9.5})]],
           size=9.5, fill=PRO, tint=0.93, after=2, margin=0.08, name="為什麼不補字")
    M.text(s, 6.75, 5.55, 6.25, 1.1, [[("AI 自己寫、程式沒核對數字的地方", {"size": 11, "bold": True, "color": AI})],
                                      [("第一關挑「一般對話」時 AI 直接回：沒查、也不核對數字——所以說到名字又在問時，程式不准它直接回（上面「是否」那一句就是擋不到的例子）。"
                                        "照手冊答的一兩句核對號碼與名字；問先前的要寫照哪幾行、名字要在那幾行裡。", {"size": 9.5})]],
           size=9.5, fill=AI, tint=0.93, after=2, margin=0.08, name="沒核對的地方")


# ---- 草案（第一百零七次，還沒定）：數字是草案前的小實驗量的（~/cah_eval/s107_mood/results/summary.json；句子與答案跑之前寫好、不改程式） ----
J1 = [("全部的句子判對的比例", "三種 94%、四種 87%", "97%", "96%", "96%", "97%"),
      ("「不要…」判成要做（會做出相反的事）", "5 句錯 2", "0／15 次", "0／15", "1／15", "0／15"),
      ("「是否、能否、有無…」判成在問", "17 句對 8", "50／51 次", "51／51", "49／51", "48／51"),
      ("是不是在問：抓得到", "93%", "100%", "100%", "100%", "100%"),
      ("是不是叫它不要做：抓得到", "0／5（不看）", "18／18", "18／18", "14／15", "15／15"),
      ("　判成不要的裡面，真的是叫它不要做", "—", "69%", "61%", "64%", "61%"),
      ("一句多花", "0", "0.16 秒", "0.18 秒", "0.15 秒", "0.18 秒")]


def draft_mood(M, R):
    """草案一：句型先由 AI 判（使用者第一百零七次第 3 點），取代程式對字判「在問」「要它做事」；量到的是草案前的小實驗。"""
    T, A = M.T, M.ACTC
    PRO, AI = A["程式"], A["AI"]
    s = M.content("草案（還沒定）：句型先由 AI 判，取代程式對字", key="rules_draft_mood",
                  sub="使用者第一百零七次：「採用這個句型是肯定句 否定句 疑問句 開始給ai做選項選擇…從這一步就可以知道後續是要執行操作，還是疑問查詢，還是傾向避免的口吻」；"
                      "下面的數字是動手之前的小實驗（235 句 × 3 次，程式沒改）")
    what, ends = "、".join(R["what"]), "、".join(R["ends"])
    M.text(s, 0.3, 1.45, 4.1, 2.45, [[("現在：程式對字判", {"size": 11.5, "bold": True, "color": PRO})],
                                     [(f"・在問＝說到「{what}」，或結尾是「{ends}」、問號", {"size": 9.5})],
                                     [("・要它做事＝說了手冊認得的字，而且說在不是問句的那一小句", {"size": 9.5})],
                                     [("・否定的字不看（待辦 #208）", {"size": 9.5})],
                                     [("漏掉的例子：「不要取消 S1」當成要取消；「S1 是否已經取消」不算在問（上一張）。每多一種說法就要再補字", {"size": 9.5, "color": T.ACCENT_6})]],
           size=9.5, fill=PRO, tint=0.9, after=3, margin=0.08, name="現在對字判")
    M.arrow(s, 4.45, 2.6, 4.75, 2.6)
    M.text(s, 4.8, 1.45, 8.2, 2.45, [[("草案：程式先查名字之後，AI 先挑句型（只挑一個，不回答），程式照句型往下做", {"size": 11.5, "bold": True, "color": AI})],
                                     [("・疑問句", {"size": 10, "bold": True, "color": AI}), ("：想知道答案 → 去查；說到名字就不准直接回（取代上面的「在問」那幾個字）", {"size": 9.5})],
                                     [("・肯定句", {"size": 10, "bold": True, "color": AI}), ("：要它做一件事，或說一件事 → 說了手冊認得的字才交給那一節（手冊的字照舊是內容、人寫）", {"size": 9.5})],
                                     [("・否定句", {"size": 10, "bold": True, "color": AI}), ("：叫系統不要做（不要、別、不用）→ 不做；先前設的提醒列成按鈕問要不要拿掉", {"size": 9.5})],
                                     [("另一種：把肯定句拆成「要做」「告訴」（四種），程式分得出只是在說；放在哪：另外叫一次 AI（約 0.2 秒），或併進 AI 第 1 次（不多叫，程式只能事後核對）", {"size": 9.5, "color": T.TEXT_2})]],
           size=9.5, fill=AI, tint=0.9, after=3, margin=0.08, name="草案句型")
    rows = [["量到的（同一批句子）", "現在的程式", "三種：e4b", "三種：26b", "四種：e4b", "四種：26b"]] + [[r[0]] + list(r[1:]) for r in J1]
    fills = {(0, j): (AI if j > 1 else PRO, 0.8) for j in range(1, 6)}
    M.table(s, 0.3, 4.05, 12.7, rows, [4.2, 1.9, 1.65, 1.65, 1.65, 1.65], size=9.5, h_row=0.3, fills=fills)
    M.text(s, 0.3, 6.5, 12.7, 0.45, [[("兩個模型一樣的弱點：", {"size": 9.5, "bold": True, "color": T.ACCENT_6}),
                                     ("「把 S2 取消」「叫 tb1 先停下來」判成不要——試驗用的說明把「停掉、取消先前設的」也算不要；方向是安全的（不做、人再說一次）。"
                                      "草案把否定句定成「叫系統不要做」，取消、停下來這種要它去做的動作算肯定句；改了說明要用新的句子另外量。", {"size": 9.5})]],
           size=9.5, fill=T.ACCENT_6, tint=0.93, margin=0.06, name="一樣的弱點")


J2 = [("填一張表（AI 自己填每一格）", "82", "58", "46", "144", "12", "30"),
      ("從全部的整行挑一行（49 行）", "113", "15", "58", "151", "9", "26"),
      ("只列說到的東西、名字寫進每一行（草案）", "149", "12", "25", "165", "6", "15")]


def draft_formula(M, R):
    """草案二：比較與數字寫成一個通式（使用者第一百零七次第 2 點）：AI 判意思（方向、否定、持續多久），程式核對；量到的是草案前的小實驗。"""
    T, A = M.T, M.ACTC
    PRO, AI = A["程式"], A["AI"]
    s = M.content("草案（還沒定）：比較與數字寫成一個通式——AI 判意思，程式核對", key="rules_draft_formula",
                  sub="使用者第一百零七次：「不管是超過、小於、低於、大於等等還有我沒說到的可能說法，以及這些有意義的數字…需要做通用性的程式設計」；"
                      "業界的觸發也是這幾格（Home Assistant 的 above、below、for；Prometheus 的 for：參考資料 R191、R192）")
    parts = [("哪一個", "程式查名單，寫進每一行", PRO), ("看哪一樣", "讀法檔的欄位（數字、值、是非）", PRO),
             ("比較", "低於、高於、等於／變成、不再是／變了：AI 挑", AI), ("值", "照人說的抄；程式核對是不是人說的", AI),
             ("持續多久", "照人說的抄；程式換成分鐘", AI)]
    x, w, gap = 0.3, 2.34, 0.25
    for k, (head, say, c) in enumerate(parts):
        M.text(s, x, 1.45, w, 0.85, [[(head, {"size": 12, "bold": True, "color": c})], [(say, {"size": 9.5})]], size=9.5, fill=c, tint=0.86, after=2, margin=0.07, name=head)
        if k < len(parts) - 1:
            M.text(s, x + w, 1.62, gap, 0.4, [[("＋", {"size": 14, "bold": True, "color": T.TEXT_2})]], align=M.PP_ALIGN.CENTER, margin=0, check=False)
        x += w + gap
    M.text(s, 0.3, 2.42, 12.7, 0.42, [[("例：「tb1 離線超過 5 分鐘就叫我」→ ", {"size": 10, "bold": True}), ("tb1｜在線｜變成｜離線｜5 分鐘", {"size": 10, "bold": True, "color": AI}),
                                     (" → 程式寫的卡片「tb1 的在線變成「離線」、持續 5 分鐘才叫你，對嗎？」（現在照實說盯不了：待辦 #209）", {"size": 10})]],
           size=10, fill=T.TEXT_2, tint=0.93, margin=0.06, name="通式的例子")
    M.text(s, 0.3, 2.95, 6.25, 1.55, [[("程式核對（一條規則一個地方，跟怎麼說無關）", {"size": 11, "bold": True, "color": PRO})],
                                      [("・抄的數字要在原句裡（或換成數字是原句的數字）；沒說就問，不替人補", {"size": 9.5})],
                                      [("・數字的那一欄，句子要說到它的名字或單位（溫度、速度不會變成電量）", {"size": 9.5})],
                                      [("・人說的數字都要用上；值要是那一欄列的；持續要換得成分鐘", {"size": 9.5})],
                                      [("・只列句子說到的東西（名單上的名字，或車、站、工作包這種字）", {"size": 9.5})]],
           size=9.5, fill=PRO, tint=0.9, after=2, margin=0.08, name="程式核對")
    M.text(s, 6.75, 2.95, 6.25, 1.55, [[("會拿掉的程式（減法）", {"size": 11, "bold": True, "color": PRO})],
                                       [("・比較的字 10 個（低於、少於、小於、不到、超過、高於、大於、多於、以下、以上）與「相反方向不填」", {"size": 9.5})],
                                       [("・「數字沒用上」另外交代 AI 的那一行（改成上面的核對）", {"size": 9.5})],
                                       [("・寫死的兩種條件（低於多少、變成某個值）→ 一個通式，多了高於、等於、不再是、持續多久", {"size": 9.5})]],
           size=9.5, fill=PRO, tint=0.9, after=2, margin=0.08, name="會拿掉的")
    rows = [["AI 怎麼參與（同一批 62 句 × 3 次＝186 次）", "e4b 對", "程式擋下", "錯、漏", "26b 對", "程式擋下", "錯、漏"]] + [list(r) for r in J2]
    fills = {(0, j): (AI, 0.8) for j in range(1, 7)}
    fills.update({(3, j): (AI, 0.88) for j in range(0, 7)})
    M.table(s, 0.3, 4.62, 12.7, rows, [4.6, 1.35, 1.35, 1.35, 1.35, 1.35, 1.35], size=9.5, h_row=0.3, fills=fills)
    M.text(s, 0.3, 5.92, 12.7, 0.98, [[("怎麼讀：", {"size": 9.5, "bold": True}),
                                     ("程式擋下＝核對沒過，改成問人或列按鈕，不會設錯（「tb1 電量太低就叫我」沒說數字，擋下就是對的）；錯＝程式沒擋到、卡片寫錯；漏＝AI 說盯不了，其實盯得了。", {"size": 9.5})],
                                    [("草案那一列拆開：", {"size": 9.5, "bold": True, "color": AI}),
                                     ("跟以前一樣的 36 句 26b 98／108、e4b 90／108（現在的做法在盯著問的 38 句：26b 110／114、e4b 109／114）；"
                                      "新的說法 20 句（高於、不低於、不在線、持續多久…）26b 53／60、e4b 55／60；其中「超過 90」「離線超過 5 分鐘」現在的做法只能說盯不了（第一百零六次量的），新寫的 18 句沒有用現在的做法跑過。", {"size": 9.5})],
                                    [("三種都還錯的：", {"size": 9.5, "bold": True, "color": T.ACCENT_6}),
                                     ("「爆胎」沒有一次說盯不了（待辦 #210）；句子沒說到任何東西時清單只剩在追的工作，26b 還是挑了一個（「倉庫的門打開」）。", {"size": 9.5})]],
           size=9.5, fill=T.TEXT_2, tint=0.93, after=2, margin=0.07, name="怎麼讀")


def build(M, D):
    """M：build_deck.py（小工具、M.content…）；D：deck_data.py 寫的 JSON（D["rules"] 是 rules_data.collect()）。"""
    R = D["rules"]
    M.section_mark("規則地圖　你問的那條路")
    M.divider("規則地圖：你問的那條路", ["一句話進來，AI 開口之前程式已經做了很多事：哪裡是程式對字、哪裡是 AI 判斷意思、哪裡是程式核對",
                                    "一張圖看全部 → 規則照順序兩張（字寫在哪的原文、程式在哪）→ 只對字會漏什麼（照現在的程式現跑）",
                                    "背景那條路（追蹤、提醒、定期檢查）的規則地圖在另一份簡報〈定期檢查與追蹤〉"], key="rules")
    big(M, R)
    before(M, R)
    after(M, R)
    miss(M, R)
    draft_mood(M, R)
    draft_formula(M, R)
