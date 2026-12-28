"""第 1 章「走一次：有人問」的投影片（build_deck.py 叫它，小工具用 build_deck.py 的）。版面照 git c292e5e^ 的流程剪報：最上面一排是整條路
（現在這一站亮起來）、左邊三格（誰叫它／讀了哪些文件／交給下一站）；程式的站右邊是做的步驟與原文，AI 的站右邊是 AI 收到的（每一則多少字、
從哪裡來）、回覆格式、AI 回的，後面接全文（顏色是字的種類、[編號] 是來源）與「每一格程式拿去做什麼」。"""
from pptx.util import Inches, Pt

M = A = T = None
CATC = {}
ROLEN = {"system": "system", "user": "user", "assistant": "assistant（AI 上一輪回的）"}
WHON = {"程式": "程式拿去用", "AI": "放進下一個 AI 的上下文", "人": "給人看", "—": "不用"}


def rolen(row):
    """那一則是誰的位置；assistant 那一則是程式寫好的（交辦單）照實寫。"""
    return "assistant（程式寫好的那一則）" if row.get("prog") else ROLEN[row["role"]]


def minimap(s, cur):
    sts = A["stations"]
    gap, x0, y = 0.04, 0.4, 0.14
    w = (M.W - 0.8 - gap * (len(sts) - 1)) / len(sts)
    for st in sts:
        x = x0 + (st["n"] - 1) * (w + gap)
        on = st["n"] == cur
        c = M.rect(s, x, y, w, 0.34, M.ACTC[st["actor"]], 0.0 if on else 0.82, radius=0.3)
        M.paras(M.frame(c, 0.01, M.MSO_ANCHOR.MIDDLE), [[(f"{st['n']} {st['short']}", {"size": 8, "bold": on,
                                                                                         "color": T.BACKGROUND_1 if on else M.ACTC[st["actor"]]})]],
                align=M.PP_ALIGN.CENTER)
        M.LINKS.append((c, ("ask", st["n"])))
    mod = next(st["mod"] for st in sts if st["n"] == cur)
    M.text(s, 0.4, 1.04, 11.0, 0.22, [[(f"走一次：問「{A['ask']}」（{A['model']}，{A['time']}，模擬的 S1 跑到一半）", {"size": 8.5, "color": T.TEXT_2}),
                                       ("　整條路", {"size": 8.5, "color": T.ACCENT_1, "link": ("ask", 0)}),
                                       ("　｜這一站在：", {"size": 8.5, "color": T.TEXT_2}), (mod, {"size": 8.5, "bold": True, "color": T.ACCENT_1, "link": "modules"})]],
           margin=0, check=False)


def box_height(rows, w, size):
    mu, _ = M.capacity(w, 10, size, 0.1, 1.05)
    n = sum(len(M.wrap("".join(t for t, _ in r), mu)) for r in rows)
    return n * size * 1.38 / 72 + 0.26


def left_column(s, st):
    """左邊三格：誰叫它、什麼時候（程式的檔案:行號）／讀了哪些文件（不是程式）／交給下一站；放不下時整欄一起縮小一點。"""
    x, w, y = 0.4, 4.2, 1.3
    reads = st["reads"] or [["（這一站不讀文件）", ""]]
    for k in (1.0, 0.92, 0.85, 0.78, 0.72):
        r1 = [[(st["when"], {"size": 10.5 * k})]] + [[(c[0], {"size": 8 * k, "color": T.ACCENT_1}), ("　" + c[1], {"size": 8.5 * k, "color": T.TEXT_2})]
                                                     for c in st["calls"]]
        r2 = [[(r[0], {"size": 8.5 * k, "bold": True, "color": T.ACCENT_3 if r[0].startswith("prompts") else T.ACCENT_4})]
              + ([("　" + r[1], {"size": 8.5 * k, "color": T.TEXT_2})] if r[1] else []) for r in reads]
        r3 = [[(st["out"], {"size": 10.5 * k})]] + [[("※ " + n, {"size": 8.5 * k, "color": T.ACCENT_6})] for n in st.get("notes") or []]
        h1, h2, h3 = box_height(r1, w, 10 * k) + 0.3, box_height(r2, w, 9 * k) + 0.3, box_height(r3, w, 10.5 * k) + 0.3
        if y + h1 + h2 + h3 + 0.16 <= 7.05:
            break
    M.text(s, x, y, w, 0.3, [[("誰叫它、什麼時候", {"size": 11, "bold": True, "color": M.ACTC[st["actor"]]})]], margin=0.02, check=False)
    M.text(s, x, y + 0.3, w, h1 - 0.3, r1, size=10 * k, fill=M.ACTC[st["actor"]], tint=0.9, after=2, name="誰叫它")
    y += h1 + 0.08
    M.text(s, x, y, w, 0.3, [[("讀了哪些文件（不是程式；綠＝prompts/，紫＝技能書）", {"size": 11, "bold": True, "color": T.ACCENT_4})]], margin=0.02, check=False)
    M.text(s, x, y + 0.3, w, h2 - 0.3, r2, size=9 * k, fill=T.ACCENT_4, tint=0.92, after=2, name="讀了哪些文件")
    y += h2 + 0.08
    h3 = min(h3, 7.05 - y)
    M.text(s, x, y, w, 0.3, [[("交給下一站", {"size": 11, "bold": True, "color": T.TEXT_1})]], margin=0.02, check=False)
    M.text(s, x, y + 0.3, w, h3 - 0.3, r3, size=10 * k, fill=T.ACCENT_5, tint=0.85, after=2, name="交給下一站")


def code_lines(lines, mu):
    out = []
    for ln in lines:
        out += M.wrap(ln, mu) if ln else [""]
    return out


def anatomy_rows(ai):
    """AI 收到的：照送出的順序一則一列；新的那幾則列每一個來源多少字（小的併成「其他」）。"""
    rows = [[(f"AI 收到的（照送出的順序，一共 {ai['total']:,} 字）", {"size": 10.5, "bold": True, "color": T.ACCENT_2})]]
    for r in ai["input"]:
        role = rolen(r)
        if "ref" in r:
            rows.append([(f"第 {r['i']} 則 {role}　{r['n']:,} 字　", {"size": 9, "bold": True, "color": T.ACCENT_5}),
                         (f"跟{r['ref']}一字不差", {"size": 8.5, "color": T.ACCENT_5})])
            continue
        rows.append([(f"第 {r['i']} 則 {role}　{r['n']:,} 字", {"size": 9, "bold": True})])
        big = [(lab, c, n) for lab, (c, n) in r["keys"].items() if n >= 40 or len(r["keys"]) <= 3][:8]      # 很短的一則（句型站的 user）每一個來源都列
        rest = sum(n for lab, (c, n) in r["keys"].items()) - sum(n for _, _, n in big)
        for lab, c, n in big:
            rows.append([("　■ ", {"size": 8.5, "color": CATC[c]}), (f"{lab}　{n:,}", {"size": 8})])
        if rest > 0:
            rows.append([("　■ ", {"size": 8.5, "color": T.ACCENT_5}), (f"其他（標點、短的名稱…）　{rest:,}", {"size": 8, "color": T.TEXT_2})])
    t = ai.get("tail")
    if t:
        rows.append([(f"接在最後：目前狀態　{t['n']:,} 字", {"size": 9, "bold": True, "color": T.ACCENT_1}),
                     ((f"　跟{t['ref']}一樣" if "ref" in t else "　不存進對話，每次送出時才接"), {"size": 8, "color": T.TEXT_2})])
    return rows


def ai_middle_right(s, st):
    ai = st["ai"]
    x, w = 4.8, 3.95
    rows = anatomy_rows(ai)
    h = min(box_height(rows, w, 9) - 0.05, 3.6)
    M.text(s, x, 1.3, w, h, rows, size=9, fill=T.ACCENT_2, tint=0.93, after=1, spacing=1.0, name="AI 收到的")
    y = 1.3 + h + 0.1
    fh = 7.05 - y - 0.3
    mu, ml = M.capacity(w, fh, 8, 0.08, 1.2)
    shown = code_lines(ai["format"], int(mu * 0.88))
    if len(shown) > ml:
        shown = shown[:ml - 1] + ["…（每一格見後面「每一格」那一張）"]
    M.text(s, x, y, w, 0.3, [[("回覆格式（format：AI 只能照這個寫）", {"size": 10.5, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
    M.text(s, x, y + 0.3, w, fh, [[(ln, {"size": 8})] for ln in shown], size=8, fill=T.ACCENT_1, tint=0.92, spacing=1.0, check=False)
    x, w = 8.9, 4.05
    mu, ml = M.capacity(w, 5.45, 8.5, 0.08, 1.12)
    shown = code_lines(ai["resp"].split("\n"), int(mu * 0.92))
    if len(shown) > ml:
        shown = shown[:ml - 1] + ["…（全文在後面的全文頁）"]
    M.text(s, x, 1.3, w, 0.3, [[(f"AI 回的（{ai['ms'] / 1000:.1f} 秒）", {"size": 10.5, "bold": True, "color": T.ACCENT_2})]], margin=0.02, check=False)
    M.text(s, x, 1.6, w, 5.45, [[(ln, {"size": 8.5})] for ln in shown], size=8.5, fill=T.ACCENT_2, tint=0.9, spacing=1.0, check=False)


def prog_right(s, st):
    pg = st["prog"]
    x, w, y = 4.8, 8.15, 1.3
    rows = [[(f"{k}. ", {"size": 10, "bold": True, "color": M.ACTC[st["actor"]]}), (t, {"size": 10})] for k, t in enumerate(pg["steps"], 1)]
    h = min(box_height(rows, w, 10) + 0.3, 3.0)
    M.text(s, x, y, w, 0.3, [[("這一站做的", {"size": 11, "bold": True, "color": M.ACTC[st["actor"]]})]], margin=0.02, check=False)
    M.text(s, x, y + 0.3, w, h - 0.3, rows, size=10, fill=M.ACTC[st["actor"]], tint=0.92, after=2, name="這一站做的")
    y += h + 0.1
    for b in pg["boxes"]:
        size = 8.5
        mu, ml = M.capacity(w, 7.05 - y - 0.28, size, 0.08, 1.12)
        lines = code_lines(b["lines"], int(mu * 0.9))
        if len(lines) > ml:
            lines = lines[:ml - 1] + ["…（略）"]
        M.text(s, x, y, w, 0.28, [[(b["title"], {"size": 10, "bold": True}), ("　" + b["src"], {"size": 7.5, "color": T.TEXT_2})]], margin=0.02, check=False)
        bh = min(7.05 - y - 0.28, len(lines) * size * 1.25 / 72 + 0.3)        # 框照內容的高度（放不下的已經截掉）
        M.text(s, x, y + 0.28, w, bh, [[(ln or " ", {"size": size})] for ln in lines], size=size, fill=T.BACKGROUND_2, tint=0.0,
               line=T.ACCENT_5, spacing=1.0, check=False)
        y += 0.28 + bh + 0.12
        if y > 6.4:     # 下面放不下另一個原文框了
            break
    return y            # 用到哪裡（最後一站：〈這一次〉接在下面，lessons）


# ---------------------------------------------------------------- 全文頁：照來源上色，[編號] 是來源
BODY, LINE_PT = 8.5, 10.2
_STY = {}


def sty(kind, c, label=None):
    if kind == "marker":
        return _STY.setdefault(("m", c, label), {"size": 6.5, "bold": True, "color": CATC[c]})
    return _STY.setdefault((kind, c, label), {"size": BODY, "color": CATC[c] if c in CATC else c, "label": label,
                                              "italic": kind == "gray", "bold": kind == "head"})


def layout(items, max_units):
    out, width = [[]], 0.0
    for t, st in items:
        scale = st["size"] / BODY
        for ch in t:
            if ch == "\n":
                out.append([])
                width = 0.0
                continue
            u = M.units(ch) * scale
            if width + u > max_units and out[-1] and ch not in M.NO_START:
                out.append([])
                width = 0.0
            if out[-1] and out[-1][-1][1] is st:
                out[-1][-1] = (out[-1][-1][0] + ch, st)
            else:
                out[-1].append((ch, st))
            width += u
    if not out[-1]:
        out.pop()
    return out


def fulltext_items(st):
    ai, legend, items, new = st["ai"], {}, [], False
    head, gray = sty("head", T.ACCENT_5), sty("gray", T.ACCENT_5)

    def segs_items(segs):
        marked = set()
        for sg in segs:
            if sg["l"] not in legend:
                legend[sg["l"]] = (len(legend) + 1, sg["c"])
            if sg["l"] not in marked:
                items.append((f"[{legend[sg['l']][0]}]", sty("marker", sg["c"], sg["l"])))
                marked.add(sg["l"])
            items.append((sg["t"], sty("body", sg["c"], sg["l"])))
        if items and not items[-1][0].endswith("\n"):
            items.append(("\n", gray))
    for r in ai["input"]:
        role = rolen(r)
        if "ref" in r:
            items.append((f"━━ 第 {r['i']} 則　{role}　{r['n']:,} 字　跟{r['ref']}一字不差，略\n", gray))
            continue
        new = True
        items.append((f"━━ 第 {r['i']} 則　{role}　{r['n']:,} 字\n", head))
        segs_items(r["segs"])
    t = ai.get("tail")
    if t:
        if "ref" in t:
            items.append((f"━━ 接在最後一則後面：目前狀態　{t['n']:,} 字　跟{t['ref']}一字不差，略\n", gray))
        else:
            new = True
            items.append((f"━━ 接在最後一則後面：目前狀態　{t['n']:,} 字（不存進對話，每次送出時才接）\n", head))
            segs_items(t["segs"])
    return (items if new else None), legend


def fulltext_pages(st):
    items, legend = fulltext_items(st)
    if items is None:
        return
    tw, th = 9.35, 6.2
    mu, ml = int((tw - 0.16) * 144 / BODY * 0.9), int((th - 0.16) * 72 / LINE_PT)
    lines = layout(items, mu)
    pages = [lines[i:i + ml] for i in range(0, len(lines), ml)]
    for k, page in enumerate(pages, 1):
        s = M.content(f"第 {st['n']} 站　{st['name']}：AI 收到的全文（{k}/{len(pages)}）", size=18)
        minimap(s, st["n"])
        box = s.shapes.add_textbox(Inches(0.35), Inches(1.2), Inches(tw), Inches(th))
        tf = M.frame(box, 0.08)
        used = []
        for j, ln in enumerate(page):
            p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            p.line_spacing, p.space_after = Pt(LINE_PT), Pt(0)
            for t, sy in (ln or [(" ", sty("body", "prog"))]):
                r = p.add_run()
                r.text = t
                M.style(r, sy["size"], sy.get("bold", False), sy["color"], sy.get("italic", False))
                if sy.get("label") and sy["label"] in legend and sy["label"] not in used:
                    used.append(sy["label"])
        rows = [[("顏色＝字的種類", {"size": 9.5, "bold": True})]]
        rows += [[("■ ", {"size": 9, "color": CATC[c]}), (n, {"size": 7.5})] for c, n in A["cats"].items()]
        rows += [[(" ", {"size": 4})], [("[編號]＝這一段從哪裡來（這一頁有的）", {"size": 9.5, "bold": True})]]
        for lab in sorted(used, key=lambda x: legend[x][0]):
            n, c = legend[lab]
            rows.append([(f"[{n}] ", {"size": 8, "bold": True, "color": CATC[c]}), (lab, {"size": 7.5})])
        M.text(s, 9.85, 1.2, 3.15, 6.2, rows, size=8, fill=T.BACKGROUND_1, tint=0.0, line=T.ACCENT_5, margin=0.08, spacing=1.0, after=1.5,
               check=False)


# ---------------------------------------------------------------- 每一格：格式規定｜這一次寫的｜程式拿它做什麼｜接到哪裡
def cell_lines(cell, w, size, wf=0.86):
    n = 0
    for p in cell:
        runs = [(p, {})] if isinstance(p, str) else p
        sz = max([o.get("size", size) for _, o in runs] or [size])
        n += len(M.wrap("".join(t for t, _ in runs), int((w - 0.1) * 144 / sz * wf)))
    return n


def rich_table(s, x, y, rows, colw, size=9, fills=None):
    hs = [0.3] + [max(cell_lines(c, w, size) for c, w in zip(r, colw)) * size * 1.3 / 72 + 0.1 for r in rows[1:]]
    shape = s.shapes.add_table(len(rows), len(colw), Inches(x), Inches(y), Inches(sum(colw)), Inches(sum(hs)))
    tb = shape.table
    for k, cw in enumerate(colw):
        tb.columns[k].width = Inches(cw)
    for i, h in enumerate(hs):
        tb.rows[i].height = Inches(h)
    for i, row in enumerate(rows):
        for j, cell_paras in enumerate(row):
            cell = tb.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.05)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            tf = cell.text_frame
            tf.word_wrap = True
            cell.fill.solid()
            if i == 0:
                M.paras(tf, [[(cell_paras[0], {"size": size, "bold": True, "color": T.BACKGROUND_1})]], size)
                cell.fill.fore_color.theme_color = T.TEXT_1
                continue
            M.paras(tf, cell_paras, size, spacing=1.0)
            f = (fills or {}).get((i, j))
            cell.fill.fore_color.theme_color = f[0] if f else (T.BACKGROUND_1 if i % 2 else T.BACKGROUND_2)
            if f:
                cell.fill.fore_color.brightness = f[1]
    return sum(hs)


def trunc(v, n):
    return v if len(v) <= n else v[:n] + "…"


def keys_slide(st):
    whoc = {"程式": T.ACCENT_1, "AI": T.ACCENT_2, "人": T.ACCENT_6, "—": T.ACCENT_5}
    colw = [1.95, 2.2, 2.6, 3.45, 2.3]
    for size, cut in ((8.5, 90), (7.5, 50)):
        body = [[[[(r["path"], {"bold": True})]], [r["rule"]], [[(trunc(r["value"], cut), {"color": T.ACCENT_2})]],
                 [r["prog"]] + ([[(r["code"], {"size": size - 1.5, "color": T.ACCENT_1})]] if r["code"] else []),
                 [[(r["to"], {"bold": r["who"] != "—"})]]] for r in st["keys"]]
        total = sum(max(cell_lines(c, w, size) for c, w in zip(r, colw)) * size * 1.3 / 72 + 0.1 for r in body)
        if total <= 7.0 - 1.85 - 0.35:
            break
    head = f"第 {st['n']} 站　{st['name']}：AI 回的每一格，程式拿去做什麼"
    tsize = next((z for z in (20, 18, 17, 16) if len(M.wrap(head, M.capacity(10.3, 1, z)[0])) == 1), 15)     # 一行放不下就縮小（兩行會壓到上面那一排站）
    s = M.content(head, "AI", size=tsize)
    minimap(s, st["n"])
    M.text(s, 0.4, 1.2, 12.5, 0.55, [[("格式只給這幾格；AI 寫了什麼、程式怎麼用、交到哪裡。AI 回的整則也留在對話裡，下一輪它看得到自己寫過的。", {"size": 10.5})]],
           margin=0.03, check=False)
    fills = {(i, 4): (whoc[r["who"]], 0.78 if r["who"] != "—" else 0.9) for i, r in enumerate(st["keys"], 1)}
    rich_table(s, 0.4, 1.8, [[["格子"], ["格式規定（format）"], ["這一次寫的"], ["程式拿它做什麼（程式的位置）"], ["接到哪裡"]]] + body, colw, size, fills)
    legend = [("接到哪裡的底色：", {"size": 8.5, "color": T.TEXT_2})]
    for who in ("程式", "AI", "人", "—"):
        legend += [("■ ", {"size": 9, "color": whoc[who]}), (WHON[who] + "　", {"size": 8.5, "color": T.TEXT_2})]
    M.text(s, 0.4, 7.05, 12.5, 0.3, [legend], margin=0, check=False)


# ---------------------------------------------------------------- 整條路、最後一張
def num(key):
    return next((st["n"] for st in A["stations"] if st["key"] == key), None)


def walk_rows():
    """每一站：五步的哪一步、文件寫的、程式做的、AI 做的（第一百零九次：第四段「最新架構：「S1 到哪了？」從頭到尾，哪一步看哪一本手冊」併進這一張；
    ③「剛剛的？現在的？」這一次沒有走到，寫在主 session 挑一種那一站）。數字照 deck_data.five。第一百一十次：多了句型站（mood），先查（look）從人問分出來。"""
    F = M.D["five"]
    status = F["refs"]["status"].replace("agent_core/", "")
    return {
        "ask": ("", "", "先接它確定的：「/」指令、按鈕、在等「對嗎？」時打的對或不對", ""),
        "mood": ("路由", "給 AI 的字：五種（在問、現在就做、之後叫我、不要、告訴）各是什麼", "判不出來就當成沒判，不照句型擋", f"判成「{A['mood']}」"),
        "look": ("路由", "每個領域的名單（車、站、最近的工作包）與管的東西（容器、文件…），寫在領域文件開頭",
                 "AI 看到之前先查：「S1 是工作包」寫在你的話後面，原話不改；判成在問又說到名字 → 不准直接回", ""),
        "gate": ("路由", f"對話手冊：{len(F['kinds'])} 種事，「領域的事」每個領域一行",
                 "把手冊列成清單給 AI；已經知道不是的做法、跟這一句無關的領域，都不給它挑；照它挑的做", "挑「調度系統」，寫要做什麼"),
        "task": ("交接", "", "寫交辦單：你的原話、要做什麼；查到的名字一起帶過去", ""),
        "pick": ("路由", f"調度系統手冊第二部分「人問的事」：{len(F['asks'])} 節，每一節寫查得到什麼、人會怎麼說",
                 "只列跟 S1（工作包）有關的那幾節；問的東西不歸那一節管就再問一次", "挑〈工作包走到哪〉"),
        "run": ("預設做法、知識拓樸", "那一節的做法：status_check rmf {工作包}；流程卡：有哪幾步、每個字的意思",
                f"填上 S1、執行：照流程卡從第一筆走到現在，人常問的一件一行（{status}）", ""),
        "say": ("核對", "給 AI 的字：第一句直接回答他問的，號碼、名字照結果寫", "", "寫一兩句"),
        "show": ("核對", "", "核對號碼、名字、時間都在結果裡；下面附原文，直接回給你", ""),
    }


def overview():
    sts = A["stations"]
    rows = walk_rows()
    s = M.content(f"整條路：{len(sts)} 站、叫 AI {A['calls']} 次，{A['seconds']:.1f} 秒回答", key=("ask", 0),
                  sub=f"一格一站（顏色是誰做的；點一格跳過去）。AI 每一次：" + "、".join(f"{ms / 1000:.1f}" for ms in A["ai_ms"])
                      + " 秒；其他是程式（讀檔、核對、讀調度系統、存檔）")
    first, gx, h, gy = len(sts) // 2, 0.15, 2.2, 0.42                    # 第一排幾格（9 站：4＋5——字最多的「挑一種」在第一排，格子寬一點）
    DOC = M.ACTC["資料"]
    for k, st in enumerate(sts):
        row = int(k >= first)
        per, col = (first, k) if not row else (len(sts) - first, k - first)
        w = (12.5 - gx * (per - 1)) / per
        x, y = 0.4 + (per - 1 - col if row else col) * (w + gx), 1.5 + row * (h + gy)      # 第二排從右往左走，接成一條路
        c = M.rect(s, x, y, w, h, M.ACTC[st["actor"]], 0.85)
        step, doc, prog, ai = rows.get(st["key"], ("", "", "", ""))
        for k_ in (1.0, 0.94, 0.88, 0.82, 0.76):                       # 字多的那一格縮小一點（第一百一十次 9 站：「挑一種」那一格原本的字級放不下）
            body = [[(f"{st['n']}　{st['name']}", {"size": 10.5 * k_, "bold": True, "color": M.ACTC[st["actor"]]})],
                    [(f"模組：{st['mod']}", {"size": 8 * k_, "color": T.TEXT_2}),
                     (("　｜" + ("五步：" + step if step not in ("交接", "核對") else step)) if step else "", {"size": 8 * k_, "color": T.TEXT_2})],
                    [(trunc(st["out"], 62), {"size": 9 * k_})]]
            for lab, say, color in (("文件寫的：", doc, DOC), ("程式做的：", prog, M.ACTC["程式"]), ("AI 做的：", ai, M.ACTC["AI"])):
                if say:
                    body.append([(lab, {"size": 8 * k_, "bold": True, "color": color}), (say, {"size": 8 * k_})])
            if st["key"] == "gate":
                body.append([("③ 剛剛的？現在的？（缺資訊就問人）：", {"size": 8 * k_, "bold": True, "color": T.TEXT_2}),
                             ("剛查過同一個東西、你又問它，才多問這一次；問現在的就重新查。兩個選項：在問剛剛那次、接著問現在的（寫在給 AI 的字），AI 兩個選一個", {"size": 8 * k_})])
            if M.filled(body, w) <= h - 0.12:
                break
        M.paras(M.frame(c, 0.06), body, after=2)
        M.LINKS.append((c, ("ask", st["n"])))
        if k == len(sts) - 1:
            break
        if col == per - 1 and not row:
            M.arrow(s, x + w / 2, y + h, x + w / 2, y + h + gy)
        elif row == 0:
            M.arrow(s, x + w, y + h / 2, x + w + gx, y + h / 2)
        else:
            M.arrow(s, x, y + h / 2, x - gx, y + h / 2)
    chips = (("人", "人"), ("程式", "程式"), ("AI", "AI"))
    for k, (a, b) in enumerate(chips):
        M.chip(s, 0.4, 6.36 + k * 0.33, 1.2, 0.28, M.ACTN[a], M.ACTC[a], 9)
    F = M.D["five"]
    M.text(s, 1.75, 6.3, 11.2, 1.05, [
        [(f"AI 出手 {A['calls']} 次：判句型（在問、要它做事、不要…）、挑是哪一種事、挑手冊的哪一節、把結果說清楚；每一次回的都由下一站的程式核對過才往下走。", {"size": 9, "color": T.TEXT_2}),
         ("格子裡：紫＝文件寫的（人改）、藍＝程式做的、橘＝AI 做的", {"size": 9, "color": T.TEXT_2})],
        [(f"手冊的第一部分（排查手冊，{len(F['books'])} 節）：", {"size": 9, "bold": True, "color": DOC}),
         ("現在只有技能 handbook_check 照它查（對話框打「/handbook_check」；不在調度系統的技能清單上）。系統推來的事件原本也走它，2026-12-27 收起來。", {"size": 9})],
        [("要改做法：", {"size": 9, "bold": True, "color": DOC}), ("改紫色那一排的文件，不用改程式。", {"size": 9}),
         ("　要加新的能力：", {"size": 9, "bold": True, "color": M.ACTC["程式"]}), ("寫一個技能，再在手冊寫什麼時候用它。", {"size": 9}),
         ("　AI 說錯了：", {"size": 9, "bold": True, "color": M.ACTC["AI"]}), ("核對不到的那一件，寫進手冊。", {"size": 9})]],
           margin=0.02, after=2, check=False)


def lessons(s=None, y0=None):
    """這一次：AI 判斷了什麼、程式確定了什麼、跟以前比。第一百零九次（使用者「蠻多重複的內容…」）：原本自己一張，上面兩塊跟〈整條路〉
    每一格的「AI 做的」「程式做的」講同一件事（重述）；最後一站是程式的站、下面放得下時，只把「跟以前比」接在那一張下面（字不改、小一點），
    放不下才照舊自己一張（兩塊都在）。"""
    ai = [("mood", "這一句是在問、要它做事、還是不要（五種挑一種，不帶對話）"), ("gate", "這一句是哪一種事、要做什麼怎麼寫"),
          ("pick", f"手冊的哪一節（目錄 {A['menu']} 行挑一行）"), ("say", "用一兩句話說清楚")]
    prog = [("look", "S1 是什麼：到系統的名單上查，不靠 AI 猜"), ("task", "名字沒掉、沒編；人說的每一句一項"), ("run", "照那一節的做法填名字、執行、照流程卡走到現在、存成 #1"),
            ("show", "號碼、名字、時間都要在 #1 裡；附上原文；記一份")]
    heads = {"AI": f"AI 判斷的（{A['calls']} 次，每一次格式都限定了能寫什麼）", "程式": "程式確定的（AI 回的每一樣都核對過才往下）"}
    seen = [("叫 AI 6 次 → 3 次，一句 7.6 秒 → 2.2 秒：", "以前 AI 還要自己選領域、選技能、填參數，最後主 session 再重講一次；這幾件手冊寫好、程式照做就好"
             f"（後來多了句型站：這一次 {A['calls']} 次、{A['seconds']:.1f} 秒）。"),
            ("答得比較準：", "同樣 38 種問法各 3 次，26b 104 → 113、e4b 93 → 113（滿分 114）。小的模型進步最多：它最容易錯在自己選工具、自己填參數。"),
            ("手冊沒有的才走長的那條：", "AI 從技能清單自己選、自己填、看結果再決定下一步，最後附出處回報。慢、也比較容易錯，所以常問的都寫進手冊。")]

    def items(rows, who, size):
        return [[(f"第 {num(k)} 站　", {"size": size, "bold": True, "color": M.ACTC[who], "link": ("ask", num(k))}), (say, {"size": size})] for k, say in rows if num(k)]

    def seen_rows(size, head):
        return [[("跟以前比（同一種問題）", {"size": head, "bold": True, "color": T.ACCENT_3})]] + [[(a, {"size": size, "bold": True}), (b, {"size": size})] for a, b in seen]

    if s is not None:
        x, w, size = 4.8, 8.15, 8.5
        rs = seen_rows(size, 9.5)
        h = box_height(rs, w, size)
        if y0 + h <= 7.05:
            M.text(s, x, y0, w, h, rs, size=size, fill=T.ACCENT_3, tint=0.9, after=2, name="看到的")
            return
    s = M.content("這一次：AI 判斷了什麼、程式確定了什麼")
    for x, rows, who in ((0.4, ai, "AI"), (6.75, prog, "程式")):
        M.text(s, x, 1.4, 6.15, 0.35, [[(heads[who], {"size": 13, "bold": True, "color": M.ACTC[who]})]], margin=0.02, check=False)
        M.text(s, x, 1.8, 6.15, 2.95, items(rows, who, 12), fill=M.ACTC[who], tint=0.9, after=5, name=heads[who])
    M.text(s, 0.4, 4.95, 12.5, 2.05, seen_rows(11.5, 13), fill=T.ACCENT_3, tint=0.9, after=4, name="看到的")


def build(mod, data):
    global M, A, T
    M, A, T = mod, data, mod.T
    CATC.update({"tpl": T.ACCENT_3, "doc": T.ACCENT_4, "data": T.TEXT_1, "prog": T.ACCENT_1, "ai": T.ACCENT_2, "user": T.ACCENT_6})
    M.section_mark("二、走一次：有人問")
    # 第一百零九次：「背景等」「問先前的」兩段各只有一張，那兩頁分隔頁拿掉，字一字不改搬到這一頁（build_deck.py 照同樣的條件產生那兩張）
    parts = [("有人問", True), ("背景等", bool(M.D.get("talk"))), ("問先前的", bool(M.D.get("recall")))]
    extra = (["【背景等】設提醒：用平常的話說一句，程式在背景等，到了說一聲；追蹤的每一步（進度怎麼寫、多久讀一次、資料庫重建）先看 docs/調度系統剪報/"]
             if M.D.get("talk") else []) + \
            (["【問先前的】問「剛剛那個怎樣？」：看目錄 → 載入那幾節 → 照那幾行答 → 程式核對；"
              "主 session 的 AI：同一段對話裡多問一兩次（問先前的、交回重挑、按了領域寫要做什麼）：在四、細節〈AI 在哪裡出手（一）〉"] if M.D.get("recall") else [])
    M.divider("二、走一次：" + "、".join(n for n, ok in parts if ok), [f"【有人問】例子：問「{A['ask']}」（{A['model']}；模擬的調度系統正在跑一個兩站的工作包）",
                                       f"{len(A['stations'])} 站：AI 判句型 → 程式查名字 → 主 session 挑一種 → 領域 session 挑一節 → 程式照做 → AI 寫一兩句 → 程式核對回給人",
                                       "先看六張：對話手冊、對話知識拓樸、領域手冊、領域知識拓樸怎麼匯集成 AI 看的卷宗（主 session 一次、領域 session 兩次）"
                                       + ("；再三張：手冊沒有時，領域 session 怎麼照技能清單自己挑技能" if (M.D.get("route") or {}).get("skills") else ""),
                                       "每一站：誰叫它、讀了哪些文件、AI 收到的全文、每一格程式拿去做什麼"] + extra, key="ch1", size=14 if extra else 17)
    overview()
    if M.D.get("route"):
        import route_slides   # 四份文件怎麼匯集成卷宗那六張（同一個資料夾；資料是 route_data.py 算的）
        route_slides.build(M, M.D["route"])
    last = ()
    for st in A["stations"]:
        s = M.content(f"第 {st['n']} 站　{st['name']}", st["actor"], size=22, key=("ask", st["n"]))
        minimap(s, st["n"])
        left_column(s, st)
        if st.get("ai"):
            ai_middle_right(s, st)
            fulltext_pages(st)
            keys_slide(st)
            last = ()
        else:
            last = (s, prog_right(s, st))      # 最後一站是程式的站：〈這一次〉接在它下面（放得下的話）
    lessons(*last)
