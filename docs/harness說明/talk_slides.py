"""第 1 章最後「問車在哪、工作包走到哪」、第 2 章「設提醒走一次」、第 5 章「一句話一份」的投影片（build_deck.py 叫它，小工具用 build_deck.py 的）：
字與時間都是 talk_data.py 從真的那一次算的。"""


def cut(text, n):
    return text if len(text) <= n else text[:n] + "…"


def foot(M, s, y, refs, lead=""):
    """最下面一行：程式在哪（檔案:行號　做什麼）。"""
    T, runs = M.T, [(lead, {"size": 8.5, "bold": True})] if lead else []
    for r, say in refs:
        runs += [(r, {"size": 8, "color": T.ACCENT_1}), ("　" + say + "　", {"size": 8, "color": T.TEXT_2})]
    M.text(s, 0.4, y, 12.5, 0.42, [runs], margin=0.02, check=False)


def status(M, D):
    T, A = M.T, M.ACTC
    s = M.content("問車在哪、工作包走到哪：一個技能，程式看名字決定", "程式", key="status",
                  sub=f"技能 status_check；例子是真的那一次（{D['run']}，模擬的 S1）程式寫的原文；名字由程式照手冊填，AI 用一兩句說出來，下面附這一段")
    M.text(s, 0.4, 1.45, 3.9, 0.3, [[("程式怎麼認名字（由上往下，對到就停）", {"size": 10.5, "bold": True, "color": A["程式"]})]], margin=0.02, check=False)
    flow = [("寫「全部」", "即時狀態裡的每一台各一句"), ("是車的名字", "那一台的一句：停在哪一點、在哪兩點之間、哪一區、手上的工作包與要去的點"),
            ("是站的號碼或名字", "有沒有車停著、留給誰、誰在排隊、能不能用"), ("對得到一個工作包", "從它的第一筆讀到現在、照流程卡走一次（跟背景的追蹤同一份程式）；不用先追蹤"),
            ("好幾個都對到", "列出來，請你說是哪一個，不替你挑"), ("都對不到", "照實說，列現在有哪些")]
    y = 1.8
    for k, (name, say) in enumerate(flow):
        M.box(s, 0.4, y, 3.9, 0.62, name, say, "程式", size=10)
        if k:
            M.arrow(s, 2.35, y - 0.1, 2.35, y)
        y += 0.72
    rows = [["你問", "程式怎麼認", "程式寫的（原文）"]]
    for e in D["status"]["examples"]:
        rows.append([[(e["ask"], {"bold": True, "size": 9.5})], [(e["how"], {"size": 8.5})], [(cut("\n".join(e["text"].split("\n")[:3]), 150), {"size": 8.8})]])
    M.table(s, 4.55, 1.45, 8.4, rows, [1.5, 1.75, 5.15], size=9, h_row=0.3)
    M.text(s, 0.4, 6.22, 12.5, 0.4, [[("開頭一定寫資料是幾點的：", {"size": 9.5, "bold": True, "color": A["存檔"]}),
                                     ("超過 5 秒沒有新的、哪一頁讀不到，都照實寫，不拿舊的當現在。以前 AI 自己查機器人清單，車在走的時候那一欄沒有位置，答不出在哪。", {"size": 9.5})]],
           size=9.5, fill=A["存檔"], tint=0.9, margin=0.06, name="幾點的")
    foot(M, s, 6.7, D["status"]["refs"])


def remind(M, D):
    T, A = M.T, M.ACTC
    s = M.content(f"設提醒走一次：說「{D['said']}」", key="remind",
                  sub=f"真的那一次（{D['run']}，{D['model']}，網頁）：從說到回覆 {D['sec']} 秒（第一次含模型載入），到站後 {D['lag']} 秒通知；藍＝程式、橘＝AI、紅＝人")
    n1, h, gx = (len(D["steps"]) + 1) // 2, 2.0, 0.15                    # 第一排幾格（第一百一十次多了句型站：11 步 → 6＋5）
    ends = {}
    for k, st in enumerate(D["steps"]):
        row = int(k >= n1)
        per, col = (n1, k) if not row else (len(D["steps"]) - n1, k - n1)
        w = (12.5 - gx * (per - 1)) / per
        x, y = 0.4 + col * (w + gx), 1.5 + row * (h + 0.3)
        c = A[st["who"]]
        for z in (1.0, 0.92, 0.85, 0.78):                                  # 格子窄、字多的縮小一點
            body = [[(f"{k + 1}　{st['name']}", {"size": 12 * z, "bold": True, "color": c}), (f"　{st['at']}" if st["at"] else "", {"size": 9 * z, "color": T.TEXT_2})]]
            body += [[(cut(x_, 76), {"size": 9.5 * z})] for x_ in st["say"]] + [[("　".join(st["refs"]), {"size": 7.5 * z, "color": T.ACCENT_1})]] * bool(st["refs"])
            if M.filled(body, w, 0.07) <= h - 0.14:
                break
        M.text(s, x, y, w, h, body, size=9.5 * z, fill=c, tint=0.87, after=2, margin=0.07, name=st["name"])
        if col:
            M.arrow(s, x - gx, y + h / 2, x, y + h / 2)
        if (row, col) in ((0, per - 1), (1, 0)):
            ends[row] = x + w / 2                                           # 第一排最後一格、第二排第一格的中間：接起來
    M.route(s, [(ends[0], 1.5 + h), (ends[0], 1.5 + h + 0.15), (ends[1], 1.5 + h + 0.15), (ends[1], 1.5 + h + 0.3)], T.TEXT_2, width=1.5)
    why = [("為什麼照手冊做", "這件事要兩步：先追、再設提醒。以前讓 AI 自己選技能、填參數，39 次裡 16 次追到人沒提過的那一包；現在手冊把兩步寫好，名字由程式填。", "程式"),
           ("為什麼要按「對」、為什麼不讓 AI 重講", "時機（或定期檢查的條件）是 AI 挑的，可能不是你的意思；沒按之前什麼都沒設。以前 AI 重講時常說「已經設好了」，所以改成用技能自己的話直接回。", "人"),
           ("量到的", "背景在追一包時的 7 種說法各 3 次：26b 20／21、e4b 19／21。e4b 有時把「第二站到了跟我說」當成在問現況。", "AI")]
    for k, (head, say, who) in enumerate(why):
        M.text(s, 0.4 + k * 4.22, 5.95, 4.06, 1.12, [[(head, {"size": 10.5, "bold": True, "color": A[who]})], [(say, {"size": 9.5})]],
               size=9.5, fill=A[who], tint=0.93, margin=0.07, name=head)


def case(M, D):
    T, A, C = M.T, M.ACTC, D["case"]
    s = M.content("一句話一份：從你說的到最後的回覆，串成同一筆", "程式", key="case",
                  sub=f"例：「二、走一次：背景等」那一句（{D['run']}）；{C['path']} 的一行，只加不改；全部是程式記的，不叫 AI，AI 看到的字一個都不變")
    rows = [["哪一格", "這一次寫的", "之後拿來做什麼"]]
    for name, got, use in C["fields"]:
        rows.append([[(name, {"bold": True, "size": 10.5, "color": A["存檔"]})], [(cut(got, 80), {"size": 10})], [(use, {"size": 10})]])
    tb = M.table(s, 0.4, 1.5, 8.1, rows, [2.1, 3.2, 2.8], size=10.5, h_row=0.54)
    tb.table.rows[0].height = M.Inches(0.34)
    boxes = [("有問題的，整包另外留一份", ["列按鈕問了人、有查不到的、有沒過核對的、沒做完的、人按了 👎 的：每一筆過程與工具結果的全文複製到 logs/cases/<編號>/。",
                                      "平常的過程只留最近幾百筆，舊的會刪；留在這裡的不刪。"], "存檔", 1.75),
             ("👍／👎：只有人知道的事", ["AI 最後那一則下面兩顆；👎 可以寫一句哪裡不對，不寫也行，按了可以改。記在同一個編號下，AI 看不到。"], "人", 1.2),
             ("之後怎麼用（還沒做）", ["有標對錯的滿 30 筆，或同一種問題出現兩次以上：強模型整理成幾條通則 → 評測考過 → 人看過 → 才進手冊。",
                                "真實場域的紀錄先不給外面的模型看（使用者 2026-12-22）。"], "AI", 1.75)]
    y = 1.5
    for head, says, who, h in boxes:
        M.text(s, 8.75, y, 4.2, h, [[(head, {"size": 12, "bold": True, "color": A[who]})]] + [[(x, {"size": 10.5})] for x in says],
               size=10.5, fill=A[who], tint=0.9, after=3, margin=0.08, name=head)
        y += h + 0.12
    foot(M, s, 6.6, C["refs"])
