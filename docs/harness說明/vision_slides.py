"""第 8 章「看圖」的投影片（build_deck.py 叫它，小工具用 build_deck.py 的；資料是 vision_data.py 寫的）。
版面照第 1 章：例子一站一張——最上面一排是整條路（這一站亮起來）、左邊三格（誰叫它／給 AI 的字／交給下一站）、中間是那一站的圖、
右邊是程式做的、AI 回的與文件的原文；後面是量到的數字、地圖、用現在的調度系統再看一次（〈v1〉量完：地圖、網頁、一個例子）、修了再量（收尾）、之後的用法、還沒解決的。"""
import re

M = V = T = None
WHO = "程式＋AI"


def box_height(rows, w, size):
    mu, _ = M.capacity(w, 10, size, 0.1, 1.05)
    n = sum(len(M.wrap("".join(t for t, _ in r), mu)) for r in rows)
    return n * size * 1.38 / 72 + 0.26


def minimap(s, cur):
    sts = V["stations"]
    gap, x0, y = 0.04, 0.4, 0.14
    w = (M.W - 0.8 - gap * (len(sts) - 1)) / len(sts)
    for st in sts:
        x = x0 + (st["n"] - 1) * (w + gap)
        on = st["n"] == cur
        c = M.rect(s, x, y, w, 0.34, M.ACTC[WHO], 0.0 if on else 0.82, radius=0.3)
        M.paras(M.frame(c, 0.01, M.MSO_ANCHOR.MIDDLE), [[(f"{st['n']} {st['short']}", {"size": 9, "bold": on,
                                                                                         "color": T.BACKGROUND_1 if on else M.ACTC[WHO]})]],
                align=M.PP_ALIGN.CENTER)
        M.LINKS.append((c, ("vision", st["n"])))
    a = V["ask"]
    M.text(s, 0.4, 1.04, 12.5, 0.22, [[(f"第 8 章的例子：問「{a['question']}」（{a['size']} 的照片，26b；{V['doc']} 第 1 節）",
                                        {"size": 8.5, "color": T.TEXT_2})]], margin=0, check=False)


def left_column(s, st):
    """左邊三格：誰叫它（程式的檔案:行號）／給 AI 的字（prompts/ 的哪一段）／交給下一站。"""
    x, w, y = 0.4, 4.2, 1.35
    r1 = [[(c[0], {"size": 8, "color": T.ACCENT_1}), ("　" + c[1], {"size": 9, "color": T.TEXT_2})] for c in st["calls"]]
    r2 = [row for pair in ([[(p[0], {"size": 8, "bold": True, "color": T.ACCENT_3})], [(p[1], {"size": 9})]] for p in st["prompts"]) for row in pair]
    r3 = [[(st["out"], {"size": 10})]]
    for title, rows, color, tint, size in (("誰叫它（程式的位置）", r1, M.ACTC["程式"], 0.9, 9), ("給 AI 的字（prompts/，改字不用改程式）", r2, T.ACCENT_3, 0.92, 9),
                                           ("交給下一站", r3, T.ACCENT_5, 0.85, 10)):
        h = box_height(rows, w, size) + 0.05
        M.text(s, x, y, w, 0.3, [[(title, {"size": 11, "bold": True, "color": color})]], margin=0.02, check=False)
        M.text(s, x, y + 0.3, w, h, rows, size=size, fill=color, tint=tint, after=2, name=title)
        y += h + 0.42


def station(st):
    s = M.content(f"第 {st['n']} 站　{st['short']}", WHO, size=22, key=("vision", st["n"]))
    minimap(s, st["n"])
    left_column(s, st)
    img = st["img"]
    M.picture(s, img["path"], 4.75, 1.35, 5.3, 5.7)
    x, w = 10.2, 2.75
    rows = [("程式做的", st["program"], M.ACTC["程式"], 0.9), ("AI 回的", st["ai"], M.ACTC["AI"], 0.88)]
    y = 1.35
    for title, say, color, tint in rows:
        body = [[(say, {"size": 10})]]
        h = box_height(body, w, 10) + 0.05
        M.text(s, x, y, w, 0.3, [[(title, {"size": 11, "bold": True, "color": color})]], margin=0.02, check=False)
        M.text(s, x, y + 0.3, w, h, body, size=10, fill=color, tint=tint, name=title)
        y += h + 0.42
    doc = [[(st["doc"], {"size": 8.5, "color": T.TEXT_2})]]
    M.text(s, x, y, w, 0.28, [[("文件的原文", {"size": 9.5, "bold": True, "color": T.ACCENT_4})]], margin=0.02, check=False)
    M.text(s, x, y + 0.28, w, max(0.5, 7.05 - y - 0.28), doc, size=8.5, fill=T.ACCENT_4, tint=0.94, name="文件的原文")


def overview():
    s = M.content("看圖：三個保留的技能，AI 只看、其他都是程式",
                  sub="保留（凍結）的工具：照現在的樣子能用、壞了才修。從主對話交辦、或人自己打「/image_zoom …」都叫得到（〈mc1〉）")
    rows = [["技能", "做什麼", "誰判斷", "程式"]]
    fills = {}
    for sk in V["skills"]:
        fills[(len(rows), 2)] = (M.ACTC[sk["who"]], 0.8)
        rows.append([[(sk["name"], {"bold": True})], sk["say"], [(sk["who"], {"bold": True, "color": M.ACTC[sk["who"]]})],
                     [(f"{r}　{say}\n" if k < len(sk["refs"]) - 1 else f"{r}　{say}", {"size": 8, "color": T.ACCENT_1}) for k, (r, say) in enumerate(sk["refs"])]])
    M.table(s, 0.4, 1.5, 7.7, rows, [1.35, 2.85, 0.9, 2.6], size=10, h_row=0.95, fills=fills)
    M.text(s, 0.4, 5.55, 7.7, 1.45, [[("分工：", {"size": 11, "bold": True}),
                                      ("AI 只做三件事——挑格子、回答、框東西。切、放大、合併相鄰的格子、換算座標、核對、什麼時候停，都是程式做的，每次都一樣；"
                                       "每一張圖與每一次呼叫都存在 logs/image_zoom_jobs/<編號>/，事後看得到它挑了什麼、為什麼。", {"size": 11})]],
           fill=T.ACCENT_1, tint=0.93, name="分工")
    M.text(s, 8.4, 1.5, 4.55, 0.3, [[("怎麼叫到它", {"size": 12, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
    body = [row for (r, say) in V["how"] for row in ([[(r, {"size": 8, "color": T.ACCENT_1})], [(say, {"size": 10.5})]])]
    M.text(s, 8.4, 1.82, 4.55, 2.9, body, size=10.5, fill=T.ACCENT_1, tint=0.92, after=3, name="怎麼叫到它")
    M.text(s, 8.4, 4.9, 4.55, 2.1, [[("模型：", {"size": 11, "bold": True}),
                                     ("切塊放大用 26b（沒設 VISION_MODEL 時）；e4b 的準度只有 26b 的三到五成，只有 e4b 的設備（8GB）改用看整張。", {"size": 10.5})],
                                    [("相機：", {"size": 11, "bold": True}), ("機器人的相機還沒接；量測用網路上的工廠、倉庫照片（8 張，出處與授權在文件第 9 節）。", {"size": 10.5})]],
           fill=T.ACCENT_5, tint=0.88, after=4, name="模型與相機")


def measured():
    n, a = V["numbers"], V["numbers"]["agent"]
    s = M.content("量到的：真實照片 8 張，小字與編號放大明顯比整張準", "AI",
                  sub=f"26b；每張問三題（現況、細節 15 項、框出東西 16 個），答案開跑前寫死在量測的程式裡；4 輪的範圍（{V['doc']} 4.3、4.4）")
    rows = [[c for c in n["real"][0]]] + n["real"][1:]
    rows[0][0] = "（每一輪）"
    M.table(s, 0.4, 1.5, 6.6, rows, [3.2, 1.6, 1.8], size=10.5, h_row=0.44)
    y = 1.5
    for big, say in ((f"{n['real'][1][1]} → {n['real'][1][2]}", "細節全對（15 項）：整張看 → 切塊放大"),
                     (f"{a['zoom']}／{a['zoom']}", f"整個 agent：細節題每一次都自己選了切塊放大；現況題 {a['find']}／{a['find']} 加了 --find 人,車輛"),
                     (f"{a['avg']} 秒", f"整個 agent 一題平均（最長 {a['max']} 秒）：主對話 → 交辦 → 領域 session 選技能 → 回答")):
        M.text(s, 7.3, y, 2.75, 1.0, [[(big, {"size": 22, "bold": True, "color": M.ACTC["AI"]})]], margin=0.02, anchor=M.MSO_ANCHOR.MIDDLE, check=False)
        M.text(s, 10.1, y, 2.85, 1.0, [[(say, {"size": 10.5})]], anchor=M.MSO_ANCHOR.MIDDLE, name=say[:8])
        y += 1.1
    items = [[(h + "：", {"size": 10.5, "bold": True}), (say, {"size": 10})] for h, say in n["seen"]]
    M.text(s, 0.4, 4.75, 12.55, min(2.3, box_height(items, 12.55, 10.5) + 0.12), items, size=10, fill=T.ACCENT_2, tint=0.93, after=3, name="看起來")


def drawn():
    n = V["numbers"]
    s = M.content("有標準答案的量測：程式知道答案的圖與地圖；26b 與 e4b", "AI",
                  sub=f"框中的次數／誤差的中位數（26b，4 輪；畫的圖是框的中心在形狀的外框裡，地圖是 10 cm 內）；{V['doc']} 5、6")
    rows = [list(n["drawn"][0])] + n["drawn"][1:]
    M.table(s, 0.4, 1.5, 6.9, rows, [3.0, 1.75, 2.15], size=10, h_row=0.5)
    rows = [["", *n["models"][0][1:]]] + n["models"][1:]
    M.table(s, 7.55, 1.5, 5.4, rows, [2.45, 1.5, 1.45], size=9.5, h_row=0.36)    # 8 列，有兩格會折兩、三行：下面的卡片從 5.0 開始
    M.text(s, 0.4, 5.0, 6.9, 2.05, [[("看得出來的：", {"size": 11, "bold": True}),
                                      ("要讀名稱才分得出來的、站的紅點，放大之後準很多（地圖的紅點 14 → 6 cm）；本來就看得見的中等大小的東西（地圖上的機器人），"
                                       "模型放大得不夠多，準度跟整張差不多；長相獨一無二、要在很多小東西裡找的，第一層常挑錯格。", {"size": 10.5})]],
           fill=T.ACCENT_2, tint=0.93, name="看得出來的")
    M.text(s, 7.55, 5.0, 5.4, 2.05, [[("26b 與 e4b：", {"size": 11, "bold": True}), (n["conclusion"], {"size": 10.5})],
                                      [("所以切塊放大用 26b；e4b 適合的是快、簡單的事（設計筆記：e4b 用在 8GB 的設備、看簡單的題）。", {"size": 10})]],
           fill=T.ACCENT_5, tint=0.88, after=4, name="26b 與 e4b")


def maps():
    n, f = V["numbers"], V["figs"]
    s = M.content("地圖：幾何交給程式，AI 框看得到的東西", "程式",
                  sub="site_map 把佔據地圖（雷射掃的格子）與拓樸（路網）疊在一起，程式算單看一種算不出來的事；圖是自我測試的假地圖（名稱都是編的），量測用實際廠區的地圖、只寫數字")
    M.picture(s, f["overlay"]["path"], 0.4, 1.45, 3.4, 5.6)
    M.picture(s, f["local"]["path"], 3.95, 1.45, 5.2, 5.6)
    items = [[(h + "：", {"size": 11, "bold": True, "color": M.ACTC["程式" if k == 0 else "AI"]}), (say, {"size": 10})] for k, (h, say) in enumerate(n["split"])]
    M.text(s, 9.35, 1.45, 3.6, 0.3, [[("分工（在實際廠區的地圖上量過）", {"size": 11.5, "bold": True})]], margin=0.02, check=False)
    M.text(s, 9.35, 1.78, 3.6, 5.25, items, size=10, fill=T.ACCENT_1, tint=0.93, after=6, name="分工")


def stack(s, x, y, w, boxes, bottom=7.05, gap=0.1):
    """幾格由上往下排，每一格的高度照字數算（box_height）；排到 bottom 以下就記一筆 WARN。boxes＝[(items, size, fill, tint, name)]。"""
    for items, size, fill, tint, name in boxes:
        h = box_height(items, w, size)
        M.text(s, x, y, w, h, items, size=size, fill=fill, tint=tint, after=3, name=name)
        y += h + gap
    if y - gap > bottom:
        M.WARN.append(f"〈{M.CUR['title']}〉右邊那一欄排到 {y - gap:.2f} 吋（最多 {bottom}）")


def v1_map():
    v, sm = V["v1"], V["latest"]["site_map"]
    ex = v["site"]
    s = M.content("現在部署的地圖：挑格子都對，框往上偏（〈v1〉A）", "AI",
                  sub=f"用現在的調度系統再看一次（你 12-19 定的：以現在的調度系統的實際情況量）；題目、判法同之前，8 個位置由程式挑；26b，4 輪；做法與規則跑之前寫（框架討論紀錄〈v1〉）；{V['doc']} 5.1")
    M.picture(s, ex["png"], 0.4, 1.45, 4.5, 5.6)
    rows = [list(r) for r in v["site_table"]]
    rows[0][1] = "之前的地圖"
    M.table(s, 5.15, 1.5, 7.8, rows, [3.6, 2.1, 2.1], size=10.5, h_row=0.4)
    stack(s, 5.15, 3.62, 7.8, [
        ([[("規則（跑之前寫）：", {"size": 10.5, "bold": True}), (v["rules"][0], {"size": 10.5})]], 10.5, M.ACTC["人"], 0.9, "規則"),
        ([[(h + "：", {"size": 10.5, "bold": True, "color": M.ACTC["AI"]}), (say, {"size": 10})] for h, say in v["seen_site"]], 10, M.ACTC["AI"], 0.93, "看起來"),
        ([[(f"左邊是那一題（{ex['focus']}的機器人，溫度 0 那一輪）模型重框時看的局部圖：紫色方框是機器人真正的位置，橘色是模型的框——"
            f"左右差 {ex['dx']} cm、上下差 {ex['dy']} cm。site_map 照舊讀得了現在的地圖套件（站 {sm['stations']}、路口 {sm['junctions']}、"
            f"交通管制區 {sm['zones']}）。", {"size": 9, "color": T.TEXT_2})]], 9, None, 0, "左邊的圖")])


def v1_web():
    v, api = V["v1"], V["latest"]["api"]
    w = v["web"]
    s = M.content("網頁的即時地圖：整頁讀不出車在哪一站、哪一區（〈v1〉B）", "AI",
                  sub=f"用現在的調度系統再看一次：模擬的 S1 跑的時候拍調度系統自己的「即時地圖」（1920×1080），程式挑 6 張、17 題；答案由程式從同一刻的車與網頁 API 的拓樸"
                      f"（點 {api['nodes']}、路段 {api['edges']}）算；{V['doc']} 5.1")
    M.picture(s, w["png"]["page"], 0.4, 1.45, 6.3, 3.6)
    M.text(s, 0.4, 5.05, 6.3, 0.3, [[(f"第 {w['k']} 張（只裁地圖那一塊；紅圈是 tb1）", {"size": 9, "color": T.TEXT_2})]], margin=0.02, check=False)
    for k, (want, say) in enumerate((("上", "車頭朝上：箭頭被車名 tb1 蓋住（左邊的「←」是路段的方向）"), ("右", "車頭朝右：看得到箭頭"))):
        x = 0.4 + k * 3.2
        M.picture(s, w["png"][want], x, 5.38, 3.1, 1.1)
        M.text(s, x, 6.5, 3.1, 0.55, [[(f"第 {w['heads'][want]} 張　{say}", {"size": 8.5, "color": T.TEXT_2})]], margin=0.02, name=f"朝{want}")
    M.table(s, 6.95, 1.5, 6.0, v["web_table"], [2.0, 2.0, 2.0], size=9.5, h_row=0.36)
    seen = []
    for h, say in v["seen_web"]:
        if "例：" in say:     # 為什麼、例子在下一張：這裡只留第一句
            say = say.split("。")[0] + "。（為什麼、一個例子：下一張）"
        seen.append([(h + "：", {"size": 10, "bold": True, "color": M.ACTC["AI"]}), (say, {"size": 9.5})])
    stack(s, 6.95, 3.42, 6.0, [
        ([[("規則（跑之前寫）：", {"size": 10, "bold": True}), (v["rules"][1], {"size": 10})]], 10, M.ACTC["人"], 0.9, "規則"),
        (seen, 9.5, M.ACTC["AI"], 0.93, "看起來"),
        ([[("所以：", {"size": 10, "bold": True}), (v["end"], {"size": 9.5})]], 9.5, T.ACCENT_5, 0.88, "所以")])


def v1_example():
    w = V["v1"]["web"]
    say = next(x for h, x in V["v1"]["seen_web"] if "例：" in x)
    why, ex = say.split("例：", 1)
    note = re.search(r"模型回「[^」]+」（([^）]+)）", ex)
    seen = next((x + "。" for x in ex.split("。") if x.startswith("縮小的整頁上")), "")
    s = M.content("例子：問「tb1 在哪一站旁邊？」，挑格子回了空的清單", WHO,
                  sub=f"第 {w['k']} 張、溫度 0、切塊放大（{V['doc']} 5.1 的例子）；答案（程式算的）：{w['key']}")
    M.picture(s, w["png"]["view"], 0.4, 1.45, 6.6, 4.7)
    M.text(s, 0.4, 6.2, 6.6, 0.85, [[("模型第一眼看到的（黃色的格線與編號是可以挑的格子；頁首寫地圖名稱的那一格塗掉了，灰色）。" + seen,
                                      {"size": 9, "color": T.TEXT_2})]], margin=0.02, name="左邊的圖")
    steps = [("程式", "拍的那一張整頁縮小、切 3×3，問：「" + w["question"].split("？")[0] + "？」先挑要放大哪幾格"),
             ("AI", "挑格子：" + w["pick"]["raw"]),
             ("程式", "清單是空的 → 當成「沒有挑」，用這一張（縮小的整頁）回答"),
             ("AI", "回答：「" + w["answer"] + "」"),
             ("程式", f"判分：{w['verdict']}（答案是「{w['key']}」" + (f"；{note.group(1)}" if note else "") + "）")]
    stack(s, 7.2, 1.5, 5.75, [([[(f"{k}. {who}：", {"size": 10.5, "bold": True, "color": M.ACTC[who]}), (line, {"size": 10})]], 10.5, M.ACTC[who], 0.92,
                                f"第{k}步") for k, (who, line) in enumerate(steps, 1)]
          + [([[("為什麼：", {"size": 10.5, "bold": True}), (why.strip(), {"size": 9.5})]], 9.5, T.ACCENT_5, 0.88, "為什麼")], gap=0.08)


FIXED_TITLE = "修了再量（收尾）：框準了，剩的是模型找不到時不說「不在這裡」"


def fixes():
    f = V["fixed"]
    s = M.content(FIXED_TITLE, "AI", sub=f"你 12-19 定的：修四個、照同樣的規則再量一次，量完不論結果都收尾；26b，4 輪；規則跑之前寫（框架討論紀錄〈v1〉）；{V['doc']} 5.2")
    rows = [list(r) for r in f["table"]]
    fills = {(i, 4): ((T.ACCENT_6, 0.8) if "沒達到" in r[4] else (T.ACCENT_3, 0.8) if "達到" in r[4] else None) for i, r in enumerate(rows) if i}
    M.table(s, 0.4, 1.5, 8.2, rows, [2.75, 1.3, 1.3, 1.3, 1.55], size=8.5, h_row=0.3, fills=fills)
    look = {"修好的": (T.ACCENT_3, 0.9), "還沒過的": (T.ACCENT_6, 0.93)}
    stack(s, 8.8, 1.5, 4.15, [([[(h + "：", {"size": 10, "bold": True}), (say, {"size": 9.5})]], 9.5, *look.get(h, (T.ACCENT_5, 0.88)), h)
                              for h, say in f["points"]])


def future():
    s = M.content("之後的用法：你規劃的三種", sub="都照同一條原則：程式能確定的程式說（座標、距離、對到哪一站），AI 只看程式看不到的（有沒有、是什麼）；每一筆附時間與出處")
    cols = [
        ("廠區設備的畫面 → 知識拓樸的動態資訊", "「廠區設備獲得的畫面我可以即時使用他推論後，再把更實際的資訊加入知識拓樸變成動態的資訊」",
         "例：15 號點「FL取貨」前面被棧板擋住——程式每幾秒截一張、切塊放大；AI 只回答程式問的固定問題（有沒有東西擋住路、框出來）；"
         "程式把框換成地圖的公尺、對到拓樸的點與路段，寫成一筆有時間的事實（「15 號點前 0.8 m 有東西｜攝影機 3｜10:21:05｜#編號」），舊了標舊；"
         "追蹤、提醒、回答都照著用。",
         "已經有：切塊放大與框換成公尺（局部圖）、點到線段（geometry.py）、狀態記憶記「幾點的資料」"),
        ("調度系統的即時地圖、頁面 → AI 看得到", "「調度系統的即時地圖或是頁面未來他也能看到」",
         "例：人問「網頁上停著不動的那台是哪一台、在哪」——程式先讀網頁 API（車在哪、哪一站有車：程式能讀的程式說），"
         "把那一刻的地圖頁截下來附在回答（人看到的那一張）；AI 只看 API 沒有的（畫面上標的警示、人圈的地方）。",
         "已經有：無頭的 Chrome 拍網頁（剪報的截圖）、位置的一句話（places.py）"),
        ("拓樸圖＋底圖結合後的畫面解析", "「甚至有機會輔助拓樸圖跟底圖結合後的畫面解析」",
         "例：底圖或拓樸改版——程式先比對（哪裡多了障礙、路段穿過障礙、通道變窄），圈出那幾塊；AI 看圈出的那一塊說像什麼"
         "（貨架、牆、雜物），人確認；之後對照攝影機的實景。",
         "已經有：site_map 疊兩種地圖、算通道寬與不一致、障礙分塊 B1…、局部圖交給切塊放大"),
    ]
    x = 0.4
    for title, said, ex, have in cols:
        M.text(s, x, 1.5, 4.05, 0.62, [[(title, {"size": 12, "bold": True, "color": T.ACCENT_1})]], anchor=M.MSO_ANCHOR.MIDDLE, margin=0.04, check=False)
        M.text(s, x, 2.15, 4.05, 1.0, [[(said, {"size": 10, "italic": True, "color": M.ACTC["人"]})]], fill=M.ACTC["人"], tint=0.92, name=title[:6] + "說")
        M.text(s, x, 3.25, 4.05, 2.55, [[(ex, {"size": 10})]], fill=M.ACTC[WHO], tint=0.93, name=title[:6] + "例")
        M.text(s, x, 5.9, 4.05, 1.15, [[(have, {"size": 9.5, "color": T.TEXT_2})]], fill=T.ACCENT_3, tint=0.9, name=title[:6] + "有")
        x += 4.25


def limits():
    n = V["numbers"]
    s = M.content("還沒解決的（照實寫）", sub=f"{V['doc']} 第 7 節的原文（照片的編號換成那張的畫面）；重要的編號要多看一次或請人確認")
    half = -(-len(n["limits"]) // 2)
    cards = []
    for k, part in enumerate((n["limits"][:half], n["limits"][half:])):
        cards.append([row for j, (h, say) in enumerate(part) for row in (
            [(f"{half * k + j + 1}. ", {"size": 11.5, "bold": True, "color": T.ACCENT_6}), (h, {"size": 11.5, "bold": True})],
            [(say, {"size": 9.5, "color": T.TEXT_2})])])
    h = min(4.4, max(box_height(c, 6.15, 10.5) for c in cards) + 0.3)
    for k, items in enumerate(cards):
        M.text(s, 0.4 + k * 6.35, 1.5, 6.15, h, items, size=10, fill=T.ACCENT_6, tint=0.93, after=4, name=f"限制{k}")
    M.text(s, 0.4, 1.5 + h + 0.3, 12.5, 0.75, [[("下一步（還沒排）：", {"size": 11, "bold": True}),
                                               ("看圖這一段收尾了（修了什麼、量到的在「修了再量」那一張；還沒過的是上面的 8、9）；"
                                                "車在哪一站由程式讀網頁 API（#94）；相機接上後用實拍的畫面再量；之後的三種用法（#91）等你排。", {"size": 11})]],
           fill=T.ACCENT_5, tint=0.88, name="下一步")


def build(mod, data):
    global M, V, T
    M, V, T = mod, data, mod.T
    M.section_mark("第 8 章　看圖")
    M.divider("第 8 章　看圖（保留的技能）", ["一個例子走一遍：照片裡堆高機的車號（四站）", "量到的數字：真實照片、畫的圖與地圖、26b 與 e4b",
                                       "地圖：幾何交給程式，AI 框看得到的東西", "用現在的調度系統再看一次、修了再量（收尾）、之後的用法、還沒解決的"], key="ch8")
    overview()
    for st in V["stations"]:
        station(st)
    measured()
    drawn()
    maps()
    v1_map()
    v1_web()
    v1_example()
    fixes()
    future()
    limits()
