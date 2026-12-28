"""第 0 章最前面四張：系統框架——像機器人一樣分層，一層一個模組（一張圖、每一個模組的程式與內容在哪、出了問題照順序一層一層看、一個模組一個資料夾）
（使用者 2026-12-24：「像我做機器人就會有感知 全域規劃 區域規劃 區域控制這樣的框架，我覺的目前需要開始做這樣的定義了」「以後我們比較好討論，也能對上實作程式，
知道物理上應該要改哪個位置」；定案：九個模組、一個模組一個資料夾；框架討論紀錄〈系統框架〉）。
build_deck.py 叫它（借用那裡的小工具）；模組的名稱、像機器人的哪一塊、做什麼照 agent_core/<資料夾>/__init__.py 的那一句（deck_data.frame），
例子照第 1 章錄的那一次（deck_data --ask；沒給就不寫例子）。顏色：藍＝程式、紫＝內容（人改的）、橘＝AI 出手。
"""


import re


def slides(B, F, A):
    """B：build_deck.py 的名稱空間；F：D["frame"]；A：D["ask"]（第 1 章錄的那一次，可以沒有）。"""
    T, MSO_ANCHOR, PP_ALIGN = B["T"], B["MSO_ANCHOR"], B["PP_ALIGN"]
    content, rect, text, arrow, chip, table, LINKS = (B[k] for k in ("content", "rect", "text", "arrow", "chip", "table", "LINKS"))
    PROG, AI, DOC, SYS, MAN, GREY = T.ACCENT_1, T.ACCENT_2, T.ACCENT_4, T.ACCENT_5, T.ACCENT_6, T.TEXT_2
    MID = MSO_ANCHOR.MIDDLE
    M = {m["dir"]: m for m in F["modules"]}
    page = {d["key"]: ("data", k) for k, d in enumerate(B["D"]["data"])}

    def module(s, x, y, w, h, d, eg="", tw=None, ai="", size=10.5, stack=False):
        """一個模組：名字、像機器人的哪一塊、做什麼（照資料夾開頭那一句）、錄到的那一句在這裡變成什麼。"""
        m = M[d]
        rect(s, x, y, w, h, PROG, 0.86, PROG, lw=1.0, radius=0.03)
        tw = tw or w
        head = [(m["name"], {"size": 14, "bold": True, "color": PROG})]
        items = [head, [("＝" + m["robot"], {"size": 10, "color": GREY})]] if stack else [head + [("　＝" + m["robot"], {"size": 10, "color": GREY})]]
        items.append([(m["say"], {"size": size})])
        items.append([(f"agent_core/{d}/", {"size": 8.5, "color": GREY})])
        if eg:
            items.append([("例：" + eg, {"size": 9.5, "italic": True, "color": GREY})])
        text(s, x + 0.03, y + 0.02, tw - 0.06, h - 0.04, items, size=size, margin=0.07, after=1, name=m["name"])
        if ai:
            chip(s, x + tw - 0.84, y + h - 0.3, 0.76, 0.24, ai, AI, 9.5, 0.75)

    def doc(s, x, y, w, h, name, say, key=None):
        c = rect(s, x, y, w, h, DOC, 0.84, DOC, radius=0.05)
        text(s, x, y, w, h, [[(name, {"size": 11, "bold": True, "color": DOC})], [(say, {"size": 9})]], size=9, margin=0.06, name=name)
        if key in page:
            LINKS.append((c, page[key]))

    def bar(s, x, y, w, h, name, robot, say, fill=PROG, tint=0.86, col=None):
        rect(s, x, y, w, h, fill, tint, fill, lw=1.0, radius=0.08)
        text(s, x + 0.08, y, w - 0.16, h, [[(name, {"size": 13, "bold": True, "color": col or fill}), ("　＝" + robot + "　", {"size": 10, "color": GREY}),
                                            (say, {"size": 10.5})]], margin=0.04, anchor=MID, check=False)

    def tag(s, x, y, w, label, align=None):
        text(s, x, y, w, 0.24, [[(label, {"size": 9, "color": GREY})]], margin=0.01, check=False, **({"align": align} if align else {}))

    def cut(t, n):
        return t if len(t) <= n else t[:n - 1] + "…"

    # 錄到的那一句在每一層變成什麼（第 1 章同一次）；每一層叫了幾次 AI 照那一次的站算
    eg, calls = {}, {}
    if A:
        said = re.findall(r"\d+ ?秒", A["say"])[:1] + [q for q in re.findall(r"「([^」]+)」", A["say"]) if len(q) <= 6][:1]   # AI 寫的號碼與短的名字
        eg = {"retrieval": A["found"], "main_session": f"挑「{A['kind']}」", "domain_session": f"挑〈{A['part'].split('、')[0]}〉",
              "execution": f"{A['step']['skill']} {A['step']['args']}",
              "verification": ("".join(f"「{x}」" for x in said) or "答的號碼、名字") + "都在查到的結果裡"}
        for st in A["stations"]:
            if st["actor"] == "AI":
                calls[st["mod"].split("＋")[0]] = calls.get(st["mod"].split("＋")[0], 0) + 1
    ai_of = lambda d: f"AI {calls[M[d]['name']]} 次" if calls.get(M[d]["name"]) else ""

    # ---------------------------------------------------------------- 一、一張圖
    s = content("系統框架：像機器人一樣分層，一層一個模組", key="modules")
    legend = [("藍", {"bold": True, "color": PROG}), ("＝程式：換一個系統原則上不用改　", {}), ("紫", {"bold": True, "color": DOC}),
              ("＝內容：人改得動，換一個系統就換這些　", {}), ("橘", {"bold": True, "color": AI}), ("＝AI 出手", {})]
    if A:
        legend.append((f"　「例」＝「二、走一次」錄的那一句「{A['ask']}」，從問到答 {A['seconds']:.1f} 秒", {}))
    text(s, 0.4, 1.05, 12.5, 0.32, [legend], size=10.5, margin=0.02, check=False)
    X1, W1, XM, WM, XC, WC, XB, WB = 0.4, 2.8, 3.75, 4.9, 9.15, 1.65, 11.2, 1.73
    TOP, H1, GAP = 2.32, 0.98, 0.3
    ALL = 3 * H1 + 2 * GAP
    END = TOP + ALL
    bar(s, 0.4, 1.45, 12.53, 0.5, M["interface"]["name"], M["interface"]["robot"], "網頁、指令列：" + M["interface"]["say"])
    chip(s, 11.95, 1.53, 0.8, 0.34, "人", MAN, 13, 0.75)
    module(s, X1, TOP, W1, ALL, "retrieval", eg.get("retrieval", ""))
    doc(s, X1 + 0.1, END - 1.62, W1 - 0.2, 0.7, "讀法檔", "去哪裡讀、每個欄位怎麼看（像感測器的設定檔）", "service")
    doc(s, X1 + 0.1, END - 0.84, W1 - 0.2, 0.74, "知識拓樸", "有哪些東西、怎麼相連、一步一步怎麼走（像地圖）", "map")
    rows = [("main_session", "對話手冊", "人會說哪幾種話、每一種怎麼做", "conv"),
            ("domain_session", "領域手冊", "一件事一節：怎麼查、怎麼答（像行為樹檔）", "handbook"),
            ("execution", "技能說明", "每個技能怎麼用、要哪些參數", "domain")]
    ys = [TOP + k * (H1 + GAP) for k in range(3)]
    for y, (d, dn, ds, key) in zip(ys, rows):
        module(s, XM, y, WM, H1, d, eg.get(d, ""), tw=3.05, ai=ai_of(d), size=10)
        doc(s, XM + 3.08, y + 0.1, 1.72, H1 - 0.2, dn, ds, key)
    module(s, XC, TOP, WC, ALL, "verification", eg.get("verification", ""), stack=True, size=10)
    module(s, XB, TOP, WB, ALL, "background", stack=True)
    bar(s, 0.4, END + 0.32, 12.53, 0.42, "調度系統", "環境", "它的網頁與事件資料庫；我們只讀、不改", SYS, 0.75, T.TEXT_1)
    YB = END + 0.32 + 0.42 + 0.12
    bar(s, 0.4, YB, 6.2, 0.42, M["records"]["name"], M["records"]["robot"], M["records"]["say"])
    bar(s, 6.73, YB, 6.2, 0.42, M["common"]["name"], M["common"]["robot"], M["common"]["say"])
    mx = XM + 1.5
    arrow(s, mx, 1.95, mx, TOP)
    tag(s, mx + 0.08, 2.02, 1.2, "一句話")
    for y in (ys[0] + 0.5, ys[1] + 0.5):
        arrow(s, X1 + W1, y, XM, y)
        tag(s, X1 + W1 + 0.07, y - 0.24, 0.5, "事實")
    arrow(s, mx, ys[0] + H1, mx, ys[1])
    tag(s, mx + 0.08, ys[0] + H1 + 0.03, 3.0, "交辦：原話＋要回答什麼")
    arrow(s, mx, ys[1] + H1, mx, ys[2])
    tag(s, mx + 0.08, ys[1] + H1 + 0.03, 3.0, "用哪個技能、什麼參數")
    arrow(s, mx, END, mx, END + 0.32)
    tag(s, mx + 0.08, END + 0.04, 3.4, "決定要做什麼之後，去拿完整的結果")
    arrow(s, X1 + 1.4, END + 0.32, X1 + 1.4, END)
    tag(s, X1 + 1.48, END + 0.04, 1.8, "問之前，先認出是什麼")
    for y, lab in ((ys[1] + 0.5, "答案"), (ys[2] + 0.5, "原文")):
        arrow(s, XM + WM, y, XC, y)
        tag(s, XM + WM + 0.06, y - 0.24, 0.5, lab)
    arrow(s, XC + 0.82, TOP, XC + 0.82, 1.95)
    tag(s, XC + 0.9, 2.02, 0.7, "回答")
    arrow(s, XB + 0.86, END + 0.32, XB + 0.86, END)
    tag(s, XB + 0.94, END + 0.04, 0.8, "每秒讀")
    arrow(s, XB + 0.86, TOP, XB + 0.86, 1.95)
    tag(s, XB + 0.94, 2.02, 0.8, "主動說")

    # ---------------------------------------------------------------- 二、每一個模組的程式與內容在哪
    # 第一百零九次（使用者「蠻多重複的內容…」）：「管什麼」那一欄拿掉（第一張圖每一個模組的框一字不差）；〈程式框架：每一個模組叫誰、寫哪裡〉的「檔案」欄併進來
    # （那一欄跟這裡的程式是同一份；多的入口、腳本資料夾的支數、看圖與評測兩組的檔案搬到這裡），那一張只留叫誰、寫哪裡。
    s = content("每一個模組：程式在哪、內容在哪", key="modules_table",
                sub="程式在 agent_core/ 一個模組一個資料夾（網頁在 web_app/、技能的腳本在 skills_system/scripts/）；內容在 skills_system/ 與 prompts/。粗體＝出了問題先看的那一支。"
                    "每一個模組管什麼：一、全貌〈系統框架〉")
    G = {g["key"]: g for g in B["D"]["framework"]["code"]}     # 程式框架的組（framework.py 照檔案算的）
    AI_AT = {"main_session": "第一關挑一種", "domain_session": "挑一節、寫一兩句", "verification": "太長才摘", "background": "用說的設（提醒、定期檢查）", "records": "對話太長才摘要",
             "vision": "看圖（凍結）"}
    head = ["模組", "機器人裡的", "程式（改它怎麼做）", "內容（改知識、做法、說法）", "AI"]
    data, fills = [], {}

    def dot_list(where, names, bold=lambda x: False):
        return [("　" * bool(where[1]) + where[0], {"size": 8.5, "color": GREY})] + [(x + ("・" if n < len(names) - 1 else ""), {"bold": bold(x)}) for n, x in enumerate(names)]

    for k, m in enumerate(F["modules"], 1):
        first = m["first"].rsplit("/", 1)[-1][:-3]
        runs = dot_list((f"agent_core/{m['dir']}/：", False), m["code"], lambda f: f == first)
        for where, names in m["extra"]:
            runs += dot_list((where + "：", True), names, lambda x: where + x + ".py" == m["first"])
            if where == "skills_system/scripts/":
                runs.append((f"（資料夾裡共 {sum(1 for f in G['skill']['files'] if f.startswith(where) and not f.endswith('__init__.py'))} 支，含共用的小工具）",
                             {"size": 8.5, "color": GREY}))
        if m["dir"] == "interface":
            runs += dot_list(("入口：", True), [f[:-3] if f.endswith(".py") else f for f in G["interface"]["files"] if "/" not in f])
        docs = []
        for n, (path, label) in enumerate(m["content"]):
            docs += [(label, {}), (" " + (path.rsplit("/", 1)[-1] or path.split("/", 1)[-1]), {"size": 7.5, "color": GREY}), ("・" if n < len(m["content"]) - 1 else "", {})]
        data.append([m["name"], m["robot"], runs, docs or "—", AI_AT.get(m["dir"], "—")])
    for key in ("vision", "evals"):                              # 不是九個模組的兩組（程式框架那一張也列）
        head_, _, rest = G[key]["text"].partition("：")
        data.append([G[key]["name"], "—", dot_list((head_ + "：", False), rest.split("、")), "—", AI_AT.get(key, "—")])
    for k, row in enumerate(data, 1):
        fills[(k, 0)] = (PROG, 0.86)
        fills[(k, 2)] = (PROG, 0.94)
        fills[(k, 3)] = (DOC, 0.92)
        if row[4] != "—":
            fills[(k, 4)] = (AI, 0.8)
    tb = table(s, 0.4, 1.66, 12.5, [head] + data, [1.3, 0.9, 5.55, 3.55, 1.2], size=9, h_row=0.44, fills=fills, bold_col=0)    # 副標題兩行
    tb.table.rows[0].height = B["Inches"](0.32)

    # ---------------------------------------------------------------- 三、出了問題，照順序一層一層看
    s = content("出了問題，照順序一層一層看，就知道該改哪裡", key="modules_debug",
                sub="跟查機器人一樣：先看感知對不對，再看規劃，最後看控制。每一層收到什麼、給出什麼都存在 logs/ 底下（只在本機）。")
    L = F["logs"]
    steps = [("retrieval", "事實查對了嗎？", "gate_jobs 的 roster", L["roster"]), ("main_session", "交對地方了嗎？", "gate_jobs 的 decision", L["decision"]),
             ("domain_session", "挑對手冊那一節嗎？", "domain_jobs 的 book", L["book"]), ("execution", "真的查到了嗎？", "tool_results 的 #編號", L["archive"]),
             ("verification", "說的跟查到的一樣嗎？", "domain_jobs 的 problems", L["problems"])]
    w = 2.3
    for k, (d, q, where, ref) in enumerate(steps):
        x = 0.4 + k * (w + 0.25)
        text(s, x, 1.5, w, 1.1, [[(f"{k + 1} {M[d]['name']}", {"size": 13, "bold": True, "color": PROG})], [(q, {"size": 11})],
                                  [("看 " + where, {"size": 9, "color": GREY})], [(ref.replace("agent_core/", "", 1), {"size": 7.5, "color": T.ACCENT_1})]],
             size=11, fill=PROG, tint=0.86, line=PROG, margin=0.07, name=M[d]["name"])
        if k < 4:
            arrow(s, x + w, 2.05, x + w + 0.25, 2.05)
    text(s, 0.4, 2.72, 12.4, 0.32, [[("拿現在還不穩的 7 件事試一次（待辦 #154）：每一件都落在一個模組，要改內容還是程式也看得出來", {"size": 12, "bold": True})]],
         margin=0.02, check=False)
    head = ["真的發生過的", "哪一個模組", "改哪一邊", "怎麼改（還沒做）"]
    N = lambda *ds: " → ".join(M[d]["name"] for d in ds)
    data = [
        ["「S1 為什麼這麼久？」翻了 10 次還說查不到，45 秒", N("domain_session"), "內容＋程式", "手冊〈為什麼〉那一節接上排查手冊；每一步花多久先算好"],
        ["資料庫沒開時「S1 到哪了？」到處翻 10～34 秒", N("retrieval"), "程式", "資料庫讀不到，就用網頁的工作包清單認名字"],
        ["「FX取貨 現在有車嗎？」沒有這一站，它自己猜一站", N("retrieval", "main_session"), "程式", "對不到就列出最像的幾個，請人按"],
        ["查到「還沒開始」，e4b 說「已經開始了」", N("verification"), "程式", "「開始了沒」那一行跟回答對一次，相反就退回"],
        ["「S1 有改派給別台車嗎？」被當成要它改派", N("domain_session"), "還沒定", "分清楚是在問、還是要它做"],
        ["「哪一個工作包最急？」系統沒有這種資料，它湊一個理由", N("domain_session"), "內容", "手冊寫明系統沒有哪些資料，直接說沒有"],
        ["提醒說「到站了」，後面有時還寫「在路上」", N("background"), "程式", "等兩邊的資料對上，再寫車在哪"],
    ]
    fills = {}
    for i, r in enumerate(data, 1):
        fills[(i, 1)] = (PROG, 0.86)
        fills[(i, 2)] = (DOC, 0.86) if r[2] == "內容" else (PROG, 0.94) if r[2] == "程式" else (SYS, 0.8)
    table(s, 0.4, 3.1, 12.5, [head] + data, [4.9, 1.75, 1.2, 4.65], size=11.5, h_row=0.47, fills=fills)

    # ---------------------------------------------------------------- 四、一個模組一個資料夾（搬好了）
    E = F["edges"]
    s = content("一個模組一個資料夾，像 ROS 的 package", key="modules_dirs",
                sub="只搬位置、不改行為。看資料夾就知道是哪一層；新加的程式沒放進模組的資料夾，檢查就擋下來，圖才不會跟實際走散。")
    text(s, 0.4, 1.48, 6.0, 0.34, [[("現在的資料夾", {"size": 14, "bold": True})]], margin=0.02, check=False)
    tree = [(f"agent_core/{m['dir']}/", f"{m['name']}：{len(m['code'])} 支、{m['lines']} 行", PROG) for m in F["modules"]]
    tree += [("web_app/", "介面的網頁（伺服器、畫面）", PROG), ("skills_system/<領域>/", "內容：手冊、知識拓樸、讀法檔", DOC),
             ("skills_system/tools/、scripts/", "技能說明；技能的腳本", DOC), ("prompts/", "內容：給 AI 的字", DOC)]
    y = 1.9
    for path, say, col in tree:
        rect(s, 0.4, y, 2.75, 0.34, col, 0.88, None, radius=0.08)
        text(s, 0.43, y, 2.7, 0.34, [[(path, {"size": 10.5, "bold": True, "color": col})]], size=10.5, margin=0.05, anchor=MID, check=False)
        text(s, 3.2, y, 3.2, 0.34, [[(say, {"size": 10})]], size=10, margin=0.05, anchor=MID, check=False)
        y += 0.37
    text(s, 6.75, 1.48, 6.1, 0.34, [[("搬的時候做了什麼", {"size": 14, "bold": True})]], margin=0.02, check=False)
    B_ = lambda t: (t, {"bold": True})
    rows = [[B_("三支兼了別塊的事，拆開：")]]
    for sp in F["splits"]:
        rows.append([(f"{sp['from'].split('/')[-1]} → ", {}), B_(sp["to"].split("/", 1)[1]), (f"（{sp['lines']} 行）：{sp['what']}", {})])
    rows.append([("所以要改「先查」去 retrieval/lookup，要改「走到哪」去 retrieval/walker，不用再動 gate 與 tracking。", {"color": GREY})])
    text(s, 6.75, 1.9, 6.1, 2.0, rows, size=10.5, fill=PROG, tint=0.92, margin=0.08, after=3, name="拆開")
    text(s, 6.75, 4.0, 6.1, 0.82, [[B_("多一條檢查（完整性檢查）："), ("每一支程式都要在一個模組的資料夾、每個資料夾開頭寫它是哪一塊（像機器人的哪一塊）。", {})],
                                  [(F["check"], {"size": 8.5, "color": T.ACCENT_1})]], size=10.5, fill=PROG, tint=0.92, margin=0.08, after=2, name="檢查")
    others = len(E["up"]) - E["helpers"] - E["books"]
    text(s, 6.75, 4.92, 6.1, 2.05, [[B_("模組之間誰叫誰（照 import 現算）："), (f"{E['total']} 條，{E['down']} 條由上往下，跟圖一樣；逆著走的 {len(E['up'])} 條：", {})],
                                   [(f"・{E['helpers']} 條叫技能那邊讀存檔的小工具（_results_common 等；技能的腳本也用，另外跑）", {})],
                                   [(f"・{E['books']} 條讀手冊與技能清單（handbook、playbook、composite 裡的幾個函式）", {})],
                                   [(f"・{others} 條零星的", {})],
                                   [("要不要再搬，之後再定（只搬位置，不改行為）。", {"color": GREY})]],
         size=10.5, fill=T.TEXT_2, tint=0.93, margin=0.08, after=2, name="誰叫誰")
