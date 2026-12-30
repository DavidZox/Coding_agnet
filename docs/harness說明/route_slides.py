"""第 1 章開頭六張「四份文件怎麼匯集成 AI 看的卷宗」與三張「領域 session 怎麼挑技能」（ask_slides.build 在「整條路」後面叫它；小工具用 build_deck.py 的，
資料是 route_data.py 算的；後面三張要 deck_data.py 有給 --talk）。使用者 2026-12-24 又要的：「流程圖中，領域 session 我沒看到，會讓我不知道他怎麼選擇技能的」。
使用者 2026-12-24 要的：從原始問題一直到 AI 回答出來，對話手冊、對話知識拓樸、領域手冊、領域知識拓樸分清楚，各自最後哪一段放進 AI 的卷宗（上下文）。
四份文件各一個樣子：主 session 紫、領域青綠；手冊實線、底色深，知識拓樸虛線、底色淺（每一塊都寫名字，不只靠顏色）。其他照整份簡報的顏色（誰做的）。
兩張「路」的版面：一站一欄（六欄），上面一排是那一站讀的文件與系統，中間一排是一站一站，下面一排是組好的卷宗——往下的箭頭是放進卷宗，往上的（橘色）是卷宗送給 AI。
"""
import re

from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

M = R = T = None
DOC = {"對話手冊": ("6A1B9A", "E1BEE7", False), "對話知識拓樸": ("6A1B9A", "F6EEF9", True),
       "領域手冊": ("00695C", "B2DFDB", False), "領域知識拓樸": ("00695C", "E6F4F2", True)}
SRCN = {"提示檔": "提示檔", "技能說明": "技能說明", "領域清單": "領域清單", "人": "人說的", "名單": "檢索查到的", "程式查的": "程式查的",
        "交辦單": "交辦單", "系統": "調度系統", "紀錄": "主 session 的紀錄", "讀法檔": "讀法檔", "AI": "AI", "程式": "程式", **{k: k for k in DOC}}
CIRC = "①②③④⑤⑥"
X0, CW, GAP = 0.4, 1.98, 0.13               # 一站一欄：六欄
TOP, MID, BOT, BH = 1.45, 3.25, 4.6, 2.47   # 上面一排（文件）、中間一排（一站一站，高 1.1）、下面一排（卷宗）的上緣；下面一排的高
INNER = BOT + 0.78                          # 卷宗框裡、灰色那一條下面


def cx(j):
    return X0 + j * (CW + GAP)


def room(w, size, margin=0.06, lines=1):
    """寬 w 吋、size 點的字一行放得下幾個單位（build_deck.units：中文字 2、英數約 1）。"""
    return M.capacity(w, 1, size, margin)[0] * lines


def fit(text, units):
    """照字寬截到 units 個單位，截掉的寫「…」（一格只放得下一行的原文）。"""
    if sum(M.units(ch) for ch in text) <= units:
        return text
    out, used = "", 2.0
    for ch in text:
        used += M.units(ch)
        if used > units:
            break
        out += ch
    return out + "…"


def where(ref):
    """agent_core/main_session/gate.py:170 → main_session/gate.py:170（看得出是哪一個模組）。"""
    return "/".join(ref.split("/")[-2:])


def chars(n):
    return f"{n:,} 字"


def style_of(src):
    """來源 → {fill, tint, line, dash, ink}：四份文件用自己的顏色（RGB），其他用整份簡報的（誰做的）。"""
    if src in DOC:
        ink, fill, dash = DOC[src]
        return {"fill": fill, "tint": None, "line": ink, "dash": dash, "ink": ink}
    if src == "讀法檔":
        return {"fill": "FFFFFF", "tint": None, "line": DOC["領域知識拓樸"][0], "dash": True, "ink": DOC["領域知識拓樸"][0]}
    theme = {"提示檔": T.TEXT_2, "技能說明": T.TEXT_2, "領域清單": T.TEXT_2, "人": T.ACCENT_6, "名單": T.ACCENT_1, "程式查的": T.ACCENT_1,
             "交辦單": T.ACCENT_1, "系統": T.ACCENT_5, "紀錄": T.ACCENT_3, "AI": T.ACCENT_2, "程式": T.ACCENT_1}[src]
    return {"fill": theme, "tint": 0.88, "line": None, "dash": False, "ink": theme}


def paint(fmt, c, tint=None):
    if isinstance(c, str):
        fmt.rgb = RGBColor.from_string(c)
    else:
        fmt.theme_color = c
        if tint is not None:
            fmt.brightness = tint


def shape(s, x, y, w, h, st, radius=0.05, lw=1.0):
    r = s.shapes.add_shape(M.MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    r.adjustments[0] = radius
    if st.get("fill") is None:
        r.fill.background()
    else:
        r.fill.solid()
        paint(r.fill.fore_color, st["fill"], st.get("tint"))
    if st.get("line") is None:
        r.line.fill.background()
    else:
        paint(r.line.color, st["line"])
        r.line.width = Pt(lw)
        if st.get("dash"):
            r.line.dash_style = M.MSO_LINE_DASH_STYLE.DASH
    r.shadow.inherit = False
    return r


def plain(it):
    return it if isinstance(it, str) else "".join(t for t, _ in it)


def put(r, items, size=9, margin=0.06, center=False):
    tf = M.frame(r, margin, M.MSO_ANCHOR.MIDDLE if center else M.MSO_ANCHOR.TOP)
    for k, it in enumerate(items):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        p.alignment, p.line_spacing = M.PP_ALIGN.CENTER if center else M.PP_ALIGN.LEFT, 1.0
        for t, opt in ([(it, {})] if isinstance(it, str) else it):
            run = p.add_run()
            run.text = t
            f = run.font
            f.size, f.bold = Pt(opt.get("size", size)), opt.get("bold", False)
            paint(f.color, opt.get("color", T.TEXT_1))
            if opt.get("link"):
                f.underline = True
                M.LINKS.append((run, opt["link"]))


def check(name, items, w, h, size, margin):
    """放不下記進 WARN（同 build_deck.text 的算法）。"""
    mu, ml = M.capacity(w, h, size, margin, 1.2)
    need = sum(len(M.wrap(plain(i), mu)) for i in items)
    if need > ml:
        M.WARN.append(f"〈{M.CUR['title']}〉{name}可能放不下：{need} 行 > {ml} 行")


def box(s, x, y, w, h, items, st, size=9, name="", margin=0.06, link=None, lw=1.0, center=False):
    """一格：樣子照 st（style_of 或 {fill, tint, line, dash}），字照 items。"""
    r = shape(s, x, y, w, h, st, lw=lw)
    put(r, items, size, margin, center)
    check(name or plain(items[0])[:16], items, w, h, size, margin)
    if link:
        M.LINKS.append((r, link))
    return r


def note(s, x, y, w, h, items, size=9):
    """沒有框的字。"""
    t = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    put(t, items, size, 0.02)
    check(plain(items[0])[:16], items, w, h, size, 0.02)
    return t


def tag(s, x, y, w, src):
    st = style_of(src)
    return box(s, x, y, w, 0.24, [[(SRCN[src], {"size": 7.5, "bold": True, "color": st["ink"]})]], {**st, "tint": 0.72 if st["tint"] else None},
               size=7.5, margin=0.01, center=True, name="標籤")


def doc_box(s, x, y, w, h, src, title, lines, size=7.5, link=None):
    st = style_of(src)
    return box(s, x, y, w, h, [[(title, {"size": size + 0.5, "bold": True, "color": st["ink"]})]] + [[(ln, {"size": size})] for ln in lines], st,
               size=size, name=title, link=link)


def block(s, x, y, w, h, b, extra=(), size=7.5, link=None, with_note=True):
    """卷宗裡的一塊：左上是來源的標籤；名稱與字數（寬的放標籤右邊，窄的放下面）；再來是說明（灰）與原文（照錄的那一次）。
    矮的（h < 0.6）只放標籤、名稱與字數、一行原文。"""
    st = style_of(b["src"])
    r = shape(s, x, y, w, h, {**st, "tint": 0.94 if st["tint"] else None})
    if link:
        M.LINKS.append((r, link))
    small = h < 0.6 and w < 3
    tw = 0.8 if small else min(1.05, w - 0.1)
    tag(s, x + 0.05, y + 0.05, tw, b["src"])
    head = [(b["label"], {"size": size + 0.5, "bold": True, "color": st["ink"]}), (f"　{chars(b['n'])}", {"size": size, "color": T.TEXT_2})]
    body = [[(ln, {"size": size})] for ln in extra]
    if small and body:
        count = f"　{chars(b['n'])}"
        body[-1] = [(fit(extra[-1], room(w - 0.1, size, 0.02) - sum(M.units(ch) for ch in count) - 1), {"size": size}),
                    (count, {"size": size - 0.5, "color": T.TEXT_2})]
    if h < 0.6 or w >= 3:
        side = fit(b["label"] if small else plain(head), room(w - tw - 0.13, size + 0.5, 0.02))
        note(s, x + tw + 0.08, y + 0.03, w - tw - 0.13, 0.26, [[(side, {"size": size + 0.5, "bold": True, "color": st["ink"]})]], size + 0.5)
    else:
        body.insert(0, head)
    if with_note and b.get("note") and h >= 0.6:
        body.insert(0 if w >= 3 else 1, [(b["note"], {"size": size - 0.5, "color": T.TEXT_2})])
    if body:
        note(s, x + 0.05, y + 0.29, w - 0.1, h - 0.31, body, size)
    return r


def height(b, extra, w, size=7.5, with_note=True):
    """一塊要多高才放得下（block 的版面：標籤那一排 0.29 吋，下面一行 size×1.2 點）。"""
    lines = len(extra)
    if with_note and b.get("note"):
        lines += len(M.wrap(b["note"], room(w - 0.1, size, 0.02)))
    if w < 3:
        lines += len(M.wrap(b["label"] + f"　{chars(b['n'])}", room(w - 0.1, size + 0.5, 0.02)))
    return 0.37 + lines * size * 1.2 / 72


def ask_at(key):
    """「二、走一次：有人問」那一站的連結：照站的名字找（第一百一十次多了句型站，站號全部往後挪；寫死的號碼會跳錯站）。"""
    return ("ask", next(st["n"] for st in M.D["ask"]["stations"] if st["key"] == key))


def station(s, st, total):
    c = M.ACTC[st["actor"]]
    x = cx(st["n"] - 1)
    box(s, x, MID, CW, 1.1, [[(f"{CIRC[st['n'] - 1]} {st['name']}", {"size": 10, "bold": True, "color": c})],
                             [(fit(st["value"], room(CW, 8.5, lines=4) - 6), {"size": 8.5})]], {"fill": c, "tint": 0.85}, size=8.5,
        name=f"第 {st['n']} 站", link=("ask", st["link"]))
    if st["n"] < total:
        M.arrow(s, x + CW, MID + 0.55, cx(st["n"]), MID + 0.55, width=1.25)


def down(s, j, y0=MID + 1.1, y1=BOT):
    M.arrow(s, cx(j) + CW / 2, y0, cx(j) + CW / 2, y1, width=1.25)


def up(s, j):
    """卷宗送給 AI：從下面那一排往上指到那一站（橘色、粗）。"""
    M.arrow(s, cx(j) + CW / 2, BOT, cx(j) + CW / 2, MID + 1.1, color=T.ACCENT_2, width=2.5)


def dossier(s, j0, j1, title, sub, fixed, link):
    """下面那一排的卷宗框（第 j0～j1 欄）：標題、灰色那一條（每一次都一樣的）。"""
    x0, x1 = cx(j0), cx(j1) + CW
    fr = shape(s, x0, BOT, x1 - x0, BH, {"line": T.TEXT_2}, radius=0.03, lw=1.25)
    M.LINKS.append((fr, link))
    note(s, x0 + 0.06, BOT + 0.03, x1 - x0 - 0.12, 0.27, [[(title, {"size": 10, "bold": True}), (f"　{sub}", {"size": 8, "color": T.TEXT_2})]], 10)
    items = [[("每一次都一樣的：", {"size": 8, "bold": True})] + [(f"{b['label'].split('：')[0]} {chars(b['n'])}（{SRCN[b['src']]}）　", {"size": 8})
                                                              for b in fixed]]
    box(s, x0 + 0.06, BOT + 0.33, x1 - x0 - 0.12, 0.39, items, {"fill": T.TEXT_2, "tint": 0.9}, size=8, margin=0.04, name="每一次都一樣的")


def ai_note(s, j, head, say, rule, y=INNER, h=BH - 0.84):
    box(s, cx(j) + 0.04, y, CW - 0.08, h, [[(head, {"size": 9, "bold": True, "color": T.ACCENT_2})], [(say, {"size": 8})],
                                           [(rule, {"size": 7.5, "color": T.TEXT_2})]], style_of("AI"), size=8, name=head)


def page(title, key, sub):
    s = M.content(title, size=20, key=("route", key), sub=sub)
    for what, t, w, size, margin in (("標題", title, 10.6, 20, 0.1), ("副標", sub, 12.5, 10.5, 0.02)):
        if len(M.wrap(t, room(w, size, margin))) > 1:
            M.WARN.append(f"〈{title}〉{what}可能超過一行")
    return s


# ---------------------------------------------------------------- 1. 四份文件
def cell(d, w):
    """四份文件的一格：名字與檔案、有幾節、寫什麼、原文（行號照現在的檔案）、程式誰讀、AI 看到的。"""
    ink = DOC[d["name"]][0]
    items = [[(d["name"], {"size": 12.5, "bold": True, "color": ink}), (f"　{d['path']}", {"size": 8, "color": T.TEXT_2})],
             [(d["count"], {"size": 8, "color": T.TEXT_2})],
             [("寫什麼：", {"size": 9, "bold": True}), (d["what"], {"size": 9})]]
    first = True
    for sn in (x for x in (d["snip"], d.get("snip2")) if x):
        fname, head = sn["path"].split("/")[-1], sn["lines"][0][1].lstrip("# ")
        for n, line in sn["lines"][1:]:
            lead, at = "原文　" if first else "　　　", f"{fname}〈{head}〉第 {n} 行："
            left = room(w, 8) - sum(M.units(ch) for ch in lead + at) - 3
            items.append([(lead, {"size": 8, "bold": True}), (at, {"size": 8, "color": T.TEXT_2}), (fit(line, left), {"size": 8, "color": ink})])
            first = False
    for k, (r, say) in enumerate(d["reads"]):
        items.append([("程式誰讀：" if k == 0 else "　　　　　", {"size": 8.5, "bold": True}), (f"{where(r)}　", {"size": 8, "color": T.ACCENT_1}), (say, {"size": 8})])
    items.append([("AI 看到的：", {"size": 9, "bold": True, "color": T.ACCENT_2}), (d["ai"], {"size": 9})])
    return items


def four():
    s = page("四份文件：手冊寫「怎麼做」，知識拓樸寫「有什麼、什麼意思」", 1,
             "主 session 一套、每個領域一套，寫法一樣；主 session 紫、領域青綠；手冊實線、知識拓樸虛線。都是人寫的資料：換一套系統，換的是這些")
    docs = {d["name"]: d for d in R["docs"]}
    xl, w, gx = 1.45, 5.69, 0.1
    for k, t in enumerate(("手冊：該怎麼做——一件事一節；AI 挑一節，程式照那一節的做法做", "知識拓樸：有什麼、在哪、什麼意思——大多是程式在讀")):
        note(s, xl + k * (w + gx), 1.4, w, 0.32, [[(t, {"size": 11, "bold": True})]], 11)
    for row, (layer, say, names) in enumerate((("主 session", "管對話與存檔回想", ("對話手冊", "對話知識拓樸")),
                                               ("領域 session", "每個領域一套（例：調度系統）", ("領域手冊", "領域知識拓樸")))):
        y = 1.75 + row * 2.2
        note(s, X0, y, 1.0, 2.1, [[(layer, {"size": 10.5, "bold": True, "color": DOC[names[0]][0]})], [(say, {"size": 8.5, "color": T.TEXT_2})]], 10.5)
        for k, name in enumerate(names):
            box(s, xl + k * (w + gx), y, w, 2.1, cell(docs[name], w), style_of(name), size=8, name=name)      # 大多是 8 點的字
    links = {x["name"]: x for x in R["links"]}
    nm, svc = links["名單那一行"], links["讀法檔"]
    rows = [("領域清單", "領域清單", links["領域清單"]["path"], [links["領域清單"]["say"]]),
            ("讀法檔", "名單那一行", f"{nm['path']} 第 {nm['snip']['lines'][0][0]} 行", [nm["snip"]["lines"][0][1], nm["say"]]),
            ("讀法檔", "讀法檔", svc["path"], [svc["say"] + "：" + "；".join(f"{a} ← {b}" for a, b in svc["routes"])])]
    note(s, X0, 6.1, 12.53, 0.27, [[("把兩邊接起來的三樣（也是人寫的）：", {"size": 10, "bold": True}),
                                    ("主 session 照領域清單知道有哪些領域；人說的名字，程式照名單那一行找到讀法檔，再照讀法檔去系統讀", {"size": 9, "color": T.TEXT_2})]], 10)
    lw = (12.53 - 0.2) / 3
    for k, (src, name, path, lines) in enumerate(rows):
        doc_box(s, X0 + k * (lw + 0.1), 6.4, lw, 0.7, src, f"{name}　{path}", lines)


# ---------------------------------------------------------------- 2. 主 session 的路
def main_flow():
    A = R["main"]
    s = page("主 session：一句話怎麼變成 AI 挑的時候看的卷宗", 2,
             f"例子「{R['ask']}」（{R['model']}）。上面：那一站讀的文件與系統；中間：一站一站（顏色是誰做的，點一格跳到那一站）；下面：組好的卷宗")
    w3 = (CW * 2 + GAP - 0.2) / 3
    chain = (("讀法檔", "名單那一行", "領域的 SKILLS.md：名字去哪裡查"), ("讀法檔", "讀法檔", "rmf.service.json：網址、路由、名字在哪一欄"),
             ("系統", "調度系統", "資源監控的快照、導航地圖、事件資料庫"))
    for k, (src, title, say) in enumerate(chain):
        x = X0 + k * (w3 + 0.1)
        doc_box(s, x, TOP, w3, 0.72, src, title, [say])
        if k:
            M.arrow(s, x - 0.1, TOP + 0.36, x, TOP + 0.36, width=1.0)
    doc_box(s, X0, TOP + 0.82, CW * 2 + GAP, 0.7, "領域知識拓樸", "領域知識拓樸（資料地圖、流程卡、字典）",
            ["程式照它認出名字是車、站還是工作包：彼此的關係、名字在哪一欄、工作包的每一步"], size=8)
    doc_box(s, cx(2), TOP, CW, 0.72, "對話知識拓樸", "對話知識拓樸", ["先前的東西有哪幾種、從哪裡讀"])
    doc_box(s, cx(2), TOP + 0.82, CW, 0.7, "紀錄", "主 session 的紀錄", ["這段對話、在追的、通知、存過的結果"])
    doc_box(s, cx(3), TOP, CW, 0.72, "對話手冊", "對話手冊", ["一句話分哪幾種、每一種怎麼做"])
    doc_box(s, cx(3), TOP + 0.82, CW, 0.7, "領域清單", "領域清單", ["每個領域 SKILLS.md 開頭那一句"])
    box(s, cx(4), TOP, CW * 2 + GAP, 1.52,
        [[("卷宗＝這一次送給 AI 的全部（上下文）", {"size": 10, "bold": True})],
         [("system prompt（角色與規則、交辦一節、技能索引、怎麼挑、清單）＋這段對話＋人這一句＋系統查到的＋目前狀態。", {"size": 8.5})],
         [("四份文件裡，直接進來的只有對話手冊（清單）與對話知識拓樸（目錄）；領域那兩份由程式讀，查到的才進來（「檢索查到的」那一塊）。",
           {"size": 8.5})],
         [("查名字之前，句型站另外叫一次 AI（不帶對話、不看這四份文件）判在問還是要它做事；程式照它決定清單哪一行不收、手冊的字算不算。",
           {"size": 8.5, "link": ask_at("mood")})]], {"fill": T.TEXT_2, "tint": 0.92}, size=8.5, name="卷宗是什麼")
    for j in (1, 2, 3):
        down(s, j, TOP + 1.52, MID)
    for st in A["stations"]:
        station(s, st, len(A["stations"]))
    blocks = [b for m in A["dossier"] for b in m["blocks"]]
    fixed = [b for b in blocks if b["src"] in ("提示檔", "技能說明", "領域清單")]
    dossier(s, 0, 4, f"卷宗：AI 第一次回覆收到的全部（{len(A['dossier'])} 則、共 {chars(A['total'])}）",
            "灰色那一條每一句都一樣；下面四塊是上面那幾站放進來的（點框看全文）", fixed, ("route", 3))
    by = {b["src"]: b for b in blocks if b["src"] in ("人", "名單", "對話知識拓樸", "對話手冊")}
    w = CW - 0.08
    recall = [ln for ln in (M.D.get("recall") or {}).get("index") or [] if "：沒有" not in ln]
    cols = [(by["人"], [A["stations"][0]["value"]]), (by["名單"], A["look"]),
            (by["對話知識拓樸"], A["index"] + ([f"（背景在追 S1 時是「{ln.split('——')[0].split('. ', 1)[-1]}」）" for ln in recall[:2]])),
            (by["對話手冊"], [fit(o, room(w - 0.1, 7.5)) for o in A["options"][:6]] + ([f"…共 {len(A['options'])} 行"] if len(A["options"]) > 6 else []))]
    for j, (b, extra) in enumerate(cols):
        block(s, cx(j) + 0.04, INNER, w, BH - 0.84, b, extra, link=("route", 3), with_note=False)
        down(s, j)
    ai_note(s, 4, "⑤ 送給 AI 的就是這一整份", "AI 只回 reason（一句）與 pick（清單的編號）；挑到領域的事再寫 goal",
            "程式核對：pick 要是清單上的（一個或兩個）；goal 裡的名字要是人說過的，沒過就照原話寫交辦單")
    up(s, 4)
    task = A["task"]
    box(s, cx(5), BOT, CW, BH, [[("⑥ 交辦單（程式寫的，不叫 AI）", {"size": 9, "bold": True, "color": T.ACCENT_1})],
                                [("goal：", {"size": 8, "bold": True}), (task["goal"], {"size": 8})],
                                [("項目：", {"size": 8, "bold": True}), ("、".join(f"{k}. {x}" for k, x in enumerate(task["items"], 1)), {"size": 8})],
                                [("查到的名字：", {"size": 8, "bold": True}), ("；".join(A["look"]), {"size": 8})],
                                [("→ 交給領域 session（後面第 2 張）", {"size": 8, "color": T.ACCENT_1, "link": ("route", 4)})]],
        style_of("交辦單"), size=8, name="交辦單", link=ask_at("task"))
    down(s, 5)


# ---------------------------------------------------------------- 3. 主 session 的卷宗（全文切成塊）
def excerpt(b, units):
    """一塊原文挑幾行給人看（每一行照寬度截）：規則的標題併成一行、清單一行一個。"""
    lines, src = b["lines"], b["src"]
    if src in ("提示檔", "技能說明") and sum(ln.startswith("#") for ln in lines) > 2:
        return [fit("標題：" + "、".join(ln.lstrip("# ") for ln in lines if ln.startswith("#")), units)]
    if src == "提示檔" and b["label"].startswith("怎麼挑"):
        return [fit(ln, units) for ln in lines if ln.startswith("- ")]
    if src == "領域清單":
        return [fit(ln, units) for ln in lines if ln.startswith("- ")][:3]
    if src == "對話手冊":
        return [fit(ln, units) for ln in lines if ln[:1].isdigit()]
    return [fit(ln, units) for ln in lines][:4]


def main_dossier():
    A = R["main"]
    s = page("主 session 的卷宗：這一次真的送出去的", 3,
             "三則照順序（system＝規則與清單、user＝人說的、system＝系統查到的與目前狀態）；每一塊標明從哪裡來、多少字（點一塊跳到「二、走一次：有人問」那一站的全文）")
    cols = [(X0, 6.15), (6.68, 2.15), (8.96, 3.97)]
    for k, m in enumerate(A["dossier"]):
        x, w = cols[k]
        note(s, x, 1.4, w, 0.3, [[(f"第 {m['i']} 則　{m['role']}（{chars(m['n'])}）", {"size": 10.5, "bold": True})]], 10.5)
        y = 1.72
        for b in m["blocks"]:
            extra = excerpt(b, room(w - 0.1, 7.5) - 2)
            h = height(b, extra, w)
            block(s, x, y, w, h, b, extra, link=ask_at("gate"))
            y += h + 0.06
    y = 2.75
    note(s, 6.68, y, 2.15, 0.28, [[("從哪裡來", {"size": 10, "bold": True})]], 10)
    for k, src in enumerate(("提示檔", "技能說明", "領域清單", "人", "名單", "對話手冊", "對話知識拓樸")):
        tag(s, 6.68, y + 0.34 + k * 0.31, 1.2, src)
    note(s, 6.68, y + 2.55, 2.15, 1.65, [[("四份文件裡，這一次直接進卷宗的是對話手冊（清單）與對話知識拓樸（目錄）；領域那兩份是程式在讀，"
                                           "查到的才進來（「檢索查到的」那一塊）", {"size": 8, "color": T.TEXT_2})]], 8)
    recall = (M.D.get("recall") or {}).get("index") or []
    if recall:
        ink = DOC["對話知識拓樸"][0]
        box(s, 8.96, 5.05, 3.97, 1.95, [[("問過幾句、背景在追 S1 時，目錄長這樣（「二、走一次：問先前的」）", {"size": 8.5, "bold": True, "color": ink})]]
            + [[(fit(ln, room(3.97, 7.5) - 2), {"size": 7.5})] for ln in recall], style_of("對話知識拓樸"), size=7.5, name="目錄的例子",
            link="recall")


# ---------------------------------------------------------------- 4. 領域 session 的路
def domain_flow():
    A = R["domain"]
    s = page("領域 session：交辦單怎麼變成答案", 4,
             "接著主 session 的交辦單。上面：那一站讀的文件與系統；中間：一站一站（點一格跳到那一站）；下面：AI 兩次各收到的卷宗")
    book = next(d for d in R["docs"] if d["name"] == "領域手冊")
    doc_box(s, cx(0), TOP, CW, 0.72, "交辦單", "主 session 的交辦單", ["goal＋原話一句一項（程式寫的）"])
    doc_box(s, cx(0), TOP + 0.82, CW, 0.7, "名單", "跟著帶過來的名字", ["系統查過的：不用再找一次"])
    doc_box(s, cx(1), TOP, CW, 1.52, "領域手冊", "領域手冊・第二部分",
            [book["count"].split("、")[-1], "一節一行：名稱、對象、查得到、例", "程式只列跟查到的名字有關的節"])
    w2 = (CW * 2 + GAP - 0.1) / 2
    quad = (("領域手冊", "那一節的做法", book["snip"]["lines"][-1][1].split("：", 1)[-1]), ("讀法檔", "讀法檔", "事件資料庫、資源監控的快照、導航地圖"),
            ("領域知識拓樸", "領域知識拓樸", "流程卡〈工作包〉：每一步、送的人、字的意思；字典"), ("系統", "調度系統", "事件、快照、地圖、排程（現在的）"))
    for k, (src, title, say) in enumerate(quad):
        doc_box(s, cx(3) + (k % 2) * (w2 + 0.1), TOP + (k // 2) * 0.82, w2, 0.72 if k < 2 else 0.7, src, title, [say])
    if R.get("skills"):
        spec, script = R["skills"]["book"]["spec"]
        doc_box(s, cx(2), TOP, CW, 1.52, "技能說明", f"做法裡的技能（{spec_kind(spec)}＋腳本）",
                [f"{R['skills']['book']['step']['skill']}：{spec_kind(spec)} {short(spec)} 寫怎麼用、參數；腳本 {short(script)} 去讀",
                 "手冊沒有這一件事：AI 改看技能清單自己挑（後面「怎麼挑技能」三張）"], link=("route", 7))
    box(s, cx(5), TOP, CW, 1.52, [[("核對（程式）", {"size": 8.5, "bold": True, "color": T.ACCENT_1})],
                                  [("AI 寫的號碼、名字、時間都要在 #1 裡；沒過就再寫一次", {"size": 8})]], style_of("程式"), size=8, name="核對")
    for j in (0, 1, 3, 5):
        down(s, j, TOP + 1.52, MID)
    for st in A["stations"]:
        station(s, st, len(A["stations"]))
    pick, say = A["dossiers"]
    w, line = CW - 0.08, room(CW - 0.18, 7.5) - 2
    dossier(s, 0, 2, f"卷宗 1：挑一節（{len(pick)} 則、共 {chars(A['totals'][0])}）", "點框看全文", [pick[0]["blocks"][0]], ("route", 5))
    small = [b for b in pick[1]["blocks"] if b["src"] in ("交辦單", "人", "名單")]
    hs = (BH - 0.84 - 0.06 * (len(small) - 1)) / len(small)
    for k, b in enumerate(small):
        block(s, cx(0) + 0.04, INNER + k * (hs + 0.06), w, hs, b, [fit(b["lines"][-1], line)], link=ask_at("pick"))
    menu = next(b for b in pick[1]["blocks"] if b["src"] == "領域手冊")
    block(s, cx(1) + 0.04, INNER, w, BH - 0.84, menu, [fit(x, line) for x in A["menu"]], link=ask_at("pick"), with_note=False)
    down(s, 0)
    down(s, 1)
    ai_note(s, 2, "③ 送給 AI 的就是這一整份", "AI 只回 thought（一句）與 picks（目錄的第幾行）；這一輪只挑、不回答",
            "程式核對：問的東西要是那一節的對象；挑「手冊沒有」就改看技能清單自己挑" + ("（後面三張）" if R.get("skills") else ""))
    up(s, 2)
    dossier(s, 3, 4, f"卷宗 2：寫一兩句（{len(say)} 則、共 {chars(A['totals'][1])}）", "點框看全文", [say[0]["blocks"][0]], ("route", 5))
    r1 = next(b for b in say[1]["blocks"] if b["src"] == "程式查的")
    block(s, cx(3) + 0.04, INNER, w, BH - 0.84, r1, [fit(x, line) for x in r1["lines"][1:2] + r1["lines"][3:]], link=ask_at("say"), with_note=False)
    down(s, 3)
    human = next(b for b in say[1]["blocks"] if b["src"] == "人")
    block(s, cx(4) + 0.04, INNER, w, 0.5, human, [fit(human["lines"][-1], line)], link=ask_at("say"))
    ai_note(s, 4, "⑤ 送給 AI 的就是這一整份", "AI 用一兩句白話回答；號碼、站名、步驟照 #1 寫", "AI 沒看到手冊的做法，也沒看到流程卡：看到的是程式照它們寫好的 #1",
            y=INNER + 0.56, h=BH - 1.4)
    up(s, 4)
    box(s, cx(5), BOT, CW, BH, [[("人看到的", {"size": 9.5, "bold": True, "color": T.ACCENT_6})], [(A["say"], {"size": 8.5})],
                                [("下面附系統查到的原文；有「不是問這個」與 👍／👎", {"size": 8, "color": T.TEXT_2})]],
        style_of("人"), size=8.5, name="人看到的", link=ask_at("show"))
    down(s, 5)


# ---------------------------------------------------------------- 5. 領域 session 的兩份卷宗
def domain_dossier():
    A = R["domain"]
    s = page("領域 session 的兩份卷宗：這一次真的送出去的", 5,
             "左邊是挑一節、右邊是寫一兩句；右邊 #1 的每一行標明照什麼寫的——領域知識拓樸就是從這裡變成 AI 看得到的字")
    pick, say = A["dossiers"]
    xl, w = X0, 6.1
    note(s, xl, 1.4, w, 0.3, [[(f"卷宗 1：挑一節（{len(pick)} 則、共 {chars(A['totals'][0])}）", {"size": 10.5, "bold": True})]], 10.5)
    y, units = 1.72, room(w - 0.1, 7.5) - 2
    for b in [b for m in pick for b in m["blocks"]]:
        extra = [fit(ln, units) for ln in (b["lines"][1:] if b["src"] != "提示檔" else b["lines"])]
        h = height(b, extra, w)
        block(s, xl, y, w, h, b, extra, link=ask_at("pick"))
        y += h + 0.06
    xr = 6.83
    note(s, xr, 1.4, w, 0.3, [[(f"卷宗 2：寫一兩句（{len(say)} 則、共 {chars(A['totals'][1])}）", {"size": 10.5, "bold": True})]], 10.5)
    blocks = [b for m in say for b in m["blocks"]]
    rules = blocks[0]
    extra = [fit(ln, units) for ln in rules["lines"]]
    h = height(rules, extra, w)
    block(s, xr, 1.72, w, h, rules, extra, link=ask_at("say"))
    r1 = next(b for b in blocks if b["src"] == "程式查的")
    rows = A["r1"]
    y0 = 1.72 + h + 0.06
    fh = 0.62 + sum(0.13 * (2 + bool(r["raw"]) + (k == 0)) + 0.05 for k, r in enumerate(rows))
    fr = shape(s, xr, y0, w, fh, {**style_of("程式查的"), "tint": 0.95})
    M.LINKS.append((fr, ask_at("say")))
    tag(s, xr + 0.05, y0 + 0.05, 1.05, "程式查的")
    note(s, xr + 1.13, y0 + 0.03, w - 1.18, 0.26, [[(r1["label"], {"size": 8, "bold": True, "color": T.ACCENT_1}),
                                                   (f"　{chars(r1['n'])}　每一行照什麼寫的", {"size": 7.5, "color": T.TEXT_2})]], 8)
    note(s, xr + 0.08, y0 + 0.31, w - 0.16, 0.28, [[(fit("　".join(r1["lines"][1:3]), room(w - 0.16, 7.5) - 2), {"size": 7.5, "color": T.TEXT_2})]], 7.5)
    yy, inner = y0 + 0.6, room(w - 1.25, 7.5) - 2
    for k, row in enumerate(rows):
        tag(s, xr + 0.08, yy + 0.02, 1.05, row["src"])
        st = style_of(row["src"])
        got = row["line"].split("走過的：") if k == 0 and "走過的：" in row["line"] else [row["line"]]
        items = [[(fit(("走過的：" if n else "") + part, inner), {"size": 7.5})] for n, part in enumerate(got)]
        items.append([(fit("← " + row["from"], inner), {"size": 7, "color": st["ink"]})])
        if row["raw"]:
            items.append([(fit(f"FLOWS.md 第 {row['raw'][0]} 行：{row['raw'][1]}", inner), {"size": 7, "color": DOC["領域知識拓樸"][0]})])
        rh = 0.13 * len(items) + 0.05
        note(s, xr + 1.17, yy, w - 1.25, rh, items, 7.5)
        yy += rh
    human = next(b for b in blocks if b["src"] == "人")
    block(s, xr, y0 + fh + 0.06, w, 0.5, human, [fit(human["lines"][-1], units)], link=ask_at("say"))
    bottom = y0 + fh + 0.62
    if bottom < 6.75:
        note(s, xr, bottom, w, 7.05 - bottom, [[("AI 這一次沒看到手冊的做法、流程卡、字典：看到的是程式照它們寫好的 #1。"
                                                 "「誰送的」「字的意思」這幾行就是領域知識拓樸變成的字。", {"size": 8, "color": T.TEXT_2})]], 8)


# ---------------------------------------------------------------- 7～9. 領域 session 怎麼挑技能
def short(path):
    """skills_system/tools/x.md → tools/x.md（規格書、腳本都在 skills_system 底下）。"""
    return path.split("skills_system/", 1)[-1]


def flow_row(s, x0, y, w, h, gap, cells):
    """一排方塊、中間有箭頭：cells 是 [(items, 樣子, 名稱)]。回每一格的 x。"""
    xs = []
    for k, (items, st, name) in enumerate(cells):
        x = x0 + k * (w + gap)
        box(s, x, y, w, h, items, st, size=8, name=name)
        if k:
            M.arrow(s, x - gap, y + h / 2, x, y + h / 2, width=1.25)
        xs.append(x)
    return xs


def form_short(b, units):
    """技能檔的參數表單很長（從清單挑的每一種附一行說明）：投影片上規則留第一行，參數收成一串「名字（種類）」——全文在存檔的 job.json。"""
    lines = b["lines"]
    if not b["label"].startswith("參數"):
        return [fit(lines[0], units * 2 - 2)] + ([fit(f"（規則共 {len(lines)} 行：quote、value 怎麼寫，沒提到的寫空的）", units)] if len(lines) > 1 else [])
    params, opts, owner = [], {}, None
    for ln in lines:
        top = re.match(r"^- ([A-Za-z0-9_]+)（([^，）：]+)", ln)
        if top:
            owner = top.group(1)
            params.append((owner, top.group(2)))
        elif owner and re.match(r"^- [A-Za-z0-9_]+：", ln):
            opts[owner] = opts.get(owner, 0) + 1

    def say(name, kind):
        short = "從清單挑" if kind.startswith("從") else "自己寫" if kind.startswith("你自己寫") else kind
        return f"{name}（{short}" + (f" {opts[name]} 種，每種附一行說明" if name in opts else "") + "）"
    return [fit(f"參數 {len(params)} 個：" + "、".join(say(n, k) for n, k in params), units * 3 - 4)]


def spec_kind(spec):
    """技能的規格在 tools/ 的叫規格書，在領域資料夾的是技能檔（標準框架換過的）。"""
    return "規格書" if spec.startswith("skills_system/tools/") else "技能檔"


def head(t, who, size=9):
    return [(t, {"size": size, "bold": True, "color": style_of(who)["ink"]})]


def small(t, size=7.5, color=None):
    return [(t, {"size": size, "color": color or T.TEXT_2})]


def skills_how():
    K = R["skills"]
    B = K["book"]
    s = page("領域 session 怎麼挑技能：手冊寫了照做，手冊沒有才讓 AI 挑", 7,
             f"上面：手冊有這一件事（「{B['ask']}」）；下面：手冊沒有（「{K['ask']}」，真的網頁那一次）；中間：程式什麼時候換到下面那一條")
    xl, wl, x0 = X0, 1.6, 2.1
    span = X0 + 12.53 - x0
    # 上面：手冊有這一件事
    ya, ha = 1.5, 1.22
    box(s, xl, ya, wl, ha, [head("手冊有這一件事", "領域手冊", 10.5), [(f"例：{B['ask']}", {"size": 9})], small("capture.py 錄的那一次")], style_of("領域手冊"),
        size=9, name="手冊有", link=("route", 4))
    w5 = (span - 4 * 0.22) / 5
    spec, script = B["spec"]
    r1 = next(b for b in R["domain"]["dossiers"][1][1]["blocks"] if b["src"] == "程式查的")["lines"]
    todo_n, todo = B["todo"]
    flow_row(s, x0, ya, w5, ha, 0.22, [
        ([head("① AI 挑手冊的一節", "AI"), [(f"〈{B['part']}〉", {"size": 8})], small("看的是手冊的目錄（前面兩張）")], style_of("AI"), "A1"),
        ([head("② 那一節的做法（人寫的）", "領域手冊"), [(todo.split("：", 1)[-1], {"size": 8.5, "bold": True})], small(f"HANDBOOK.md 第 {todo_n} 行")],
         style_of("領域手冊"), "A2"),
        ([head("③ 程式填名字、跑技能", "程式"), [(f"{B['step']['skill']} {B['step']['args']}", {"size": 8.5, "bold": True})],
          small(f"{spec_kind(spec)} {short(spec)}"), small(f"腳本 {short(script)}")], style_of("程式"), "A3"),
        ([head("④ 結果存成 #1", "程式查的"), [(fit(next((ln for ln in r1 if ln.startswith("[")), r1[-1]), room(w5, 7.5) - 2), {"size": 7.5, "bold": True})],
          [(fit(r1[r1.index(next((ln for ln in r1 if ln.startswith("[")), r1[-1])) + 1] if len(r1) > 3 else "", room(w5, 7.5, lines=3) - 4), {"size": 7.5})]],
         style_of("程式查的"), "A4"),
        ([head("⑤ AI 寫一兩句", "AI"), [(fit(R["domain"]["say"], room(w5, 8, lines=4) - 4), {"size": 8})]], style_of("AI"), "A5")])
    note(s, x0, ya + ha + 0.05, span, 0.27, [[("AI 沒有挑技能：", {"size": 9, "bold": True}), ("用哪一個技能、參數怎麼填，是那一節的做法寫的（人寫的），程式填名字照做。", {"size": 9}),
                                            (f"　這一次 1 個技能、領域 session 叫 AI 2 次（{sum(B['ai_ms']) / 1000:.1f} 秒），整句 {B['seconds']} 秒", {"size": 8.5, "color": T.TEXT_2})]], 9)
    # 中間：什麼時候換
    yb = 3.12
    rf = K["refs"]
    box(s, X0, yb, 12.53, 0.8, [[("程式判：遇到這四種，換走下面那一條", {"size": 10, "bold": True, "color": T.ACCENT_1}),
                                 (f"　{where(rf['book'])}（_book）", {"size": 8, "color": T.TEXT_2})],
                                [("① AI 挑「手冊沒有」（或那一節的做法寫「自己查」）　② 做法要做的超過 10 步　③ 有一步要人確認（會改東西）　④ 照做了、有一步沒拿到", {"size": 9})],
                                [("整個系統連不到不換，直接照實說。這一次是 ①：", {"size": 8, "color": T.TEXT_2}), (K["none"], {"size": 8})]],
        style_of("程式"), size=9, name="換的條件")
    M.arrow(s, X0 + wl / 2, ya + ha, X0 + wl / 2, yb, width=1.25)
    # 下面：手冊沒有
    yc, hc = 4.12, 1.42
    M.arrow(s, X0 + wl / 2, yb + 0.8, X0 + wl / 2, yc, width=1.25)
    box(s, xl, yc, wl, hc, [head("手冊沒有", "AI", 10.5), [(f"例：{K['ask']}", {"size": 9})], small("真的網頁那一次")],
        {"fill": T.TEXT_2, "tint": 0.9}, size=9, name="手冊沒有", link=("route", 9))
    w6 = (span - 5 * 0.2) / 6
    first, ans = K["steps"][0], K["answers"][0]
    script1 = next(t["script"] for t in K["tools"] if t["name"] == first["skill"])
    bad = K["problems"]
    one = K["fill"]["one_line"]                      # 還沒換成技能檔的：AI 照〈語法〉寫一行；技能檔：表單每一格先抄原文、再寫值
    xs = flow_row(s, x0, yc, w6, hc, 0.2, [
        ([head("① AI 挑領域", "AI"), [("、".join(K["chose"]["domains"]), {"size": 8.5, "bold": True})], small("第一輪一定是這個：照交辦單與每個領域的說明")],
         style_of("AI"), "B1"),
        ([head("② 程式給技能清單，AI 只寫名稱", "AI"), [(f"挑了 {K['pick']['skill']}", {"size": 8.5, "bold": True})],
          small("清單＝" + "、".join(b["label"].split("：")[0] for b in K["listed"]["blocks"][1:]) + "（下一張）")], style_of("AI"), "B2"),
        ([head("③ 程式給參數表單，AI " + ("填一行" if one else "每格抄原文、寫值"), "AI"),
          [(fit(K["fill"]["args"] or "（空的）", room(w6, 8.5, lines=2) - 4), {"size": 8.5, "bold": True})],
          small("表單＝那個技能規格書的〈語法〉" if one else "表單＝技能檔的參數表")], style_of("AI"), "B3"),
        ([head("④ 程式核對、跑腳本", "程式"), [(f"{short(script1) + ' ' + first['args'] if one else first['ran']} → #{first['rid']}（{first['status']}）", {"size": 8})],
          small("參數不合寫法：交回重填，不算一步" if one else "抄的對不上、不在清單上：交回重填，不算一步")], style_of("程式"), "B4"),
        ([head("⑤ AI 回報", "AI"), [(fit(ans["text"], room(w6, 8, lines=4) - 4), {"size": 8})], small("每一項照結果寫、寫出處")], style_of("AI"), "B5"),
        ([head("⑥ 程式核對", "程式"), [(bad[0]["why"] if bad else "都過了", {"size": 8})], small("交回主 session，照回報回給人（再叫 AI 一次）")],
         style_of("程式"), "B6")])
    yl = yc + hc + 0.22
    c2, c4 = xs[1] + w6 / 2, xs[3] + w6 / 2
    M.route(s, [(c4, yc + hc), (c4, yl), (c2, yl), (c2, yc + hc)], T.ACCENT_2, width=1.75)
    note(s, xs[1], yl + 0.04, xs[4] + w6 - xs[1], 0.26, [[(f"↑ 看了結果再挑下一個：一次一個技能，最多 10 個（這一次用了 {len(K['steps'])} 個）", {"size": 8.5, "bold": True,
                                                                                                                   "color": T.ACCENT_2})]], 8.5)
    # 最下面：這一次與對照
    yd = 6.3
    box(s, X0, yd, 6.2, 0.75, [[("這一次：", {"size": 9.5, "bold": True}),
                                (f"{len(K['steps'])} 個技能" + ("（用到上限，照做到的回報）" if "上限" in K["limit"] else "")
                                 + f"、領域 session 叫 AI {K['calls']} 次、{K['seconds']} 秒；整句 {K['total_ms'] / 1000:.1f} 秒", {"size": 9})],
                               small("AI 看的技能清單：下一張；一步一步：後面第 2 張", 8)], {"fill": T.ACCENT_2, "tint": 0.92}, size=9, name="這一次", link=("route", 9))
    box(s, X0 + 6.33, yd, 6.2, 0.75, [[("手冊有這一件事時：", {"size": 9.5, "bold": True}), (f"1 個技能、領域 session 叫 AI 2 次，整句 {B['seconds']} 秒", {"size": 9})],
                                      small("常問的寫進手冊（做法寫好用哪個技能），AI 就不用一步一步試", 8)], {"fill": DOC["領域手冊"][1]}, size=9, name="對照")


def skills_list():
    K = R["skills"]
    one = K["fill"]["one_line"]
    s = page("技能清單：手冊沒有時，AI 挑技能看的卷宗", 8,
             "左邊：選了領域之後程式交給 AI 的技能清單（真的網頁那一次的全文切成塊、標明從哪裡來）；右邊：AI 寫名稱 → 參數表單 → AI "
             + ("填一行" if one else "每格抄原文、寫值") + " → 程式跑腳本")
    xl, wl = X0, 7.3
    units = room(wl - 0.1, 7.5) - 2
    note(s, xl, 1.4, wl, 0.3, [[(f"技能清單（{chars(K['dossier']['list'])}；選了領域之後的那一則）", {"size": 10.5, "bold": True})]], 10.5)
    y = 1.72
    for b in K["listed"]["blocks"]:
        lines = b["lines"]
        if b["label"] == "做法":
            heads = [ln for ln in lines if ln.startswith("- **")]
            subs = [ln[2:].split("：")[0].split("（")[0] for ln in lines if ln.startswith("- ") and not ln.startswith("- **")]
            extra = [fit(ln, units) for ln in heads] + ([fit(f"常見情況 {len(subs)} 種：" + "；".join(subs), units)] if subs else [])
        elif b["label"].startswith(("一步就做完的技能", "有骨架的技能")):
            names = [m.group(1) for ln in lines if (m := re.match(r"^- ([A-Za-z0-9_]+)：", ln))]
            at = next(k for k, ln in enumerate(lines) if ln.startswith("- "))
            extra = [fit(lines[0], units), fit(lines[at], units)] + ([fit(f"其他 {len(names) - 1} 個同樣：" + "、".join(names[1:]), units)] if len(names) > 1 else [])
        elif b["label"].startswith("工具"):
            names = [re.match(r"^- \[([A-Za-z0-9_]+)\]", ln).group(1) for ln in lines if re.match(r"^- \[", ln)]
            notes = [ln.split("**")[1] for ln in lines if ln.startswith("> **")]
            first = next(k for k, ln in enumerate(lines) if ln.startswith("- ["))
            extra = [fit(lines[first], units), fit(lines[first + 1], units), fit(f"其他 {len(names) - 1} 個同樣兩行：" + "、".join(names[1:]), units)]
            if notes:
                extra.append(fit("另外兩段說明跟著工具走（技能索引那一節的）：" + "、".join(notes), units))
        elif b["label"] == "共用的工具":
            names = [re.match(r"^- \[([A-Za-z0-9_]+)\]", ln).group(1) for ln in lines if re.match(r"^- \[", ln)]
            extra = [fit(f"{len(names)} 個：" + "、".join(names), units)]
        else:
            extra = [fit(ln, units) for ln in lines]
        h = height(b, extra, wl)
        block(s, xl, y, wl, h, b, extra, link=("route", 7))
        y += h + 0.06
    tools = [t for t in K["tools"] if not t["shared"]]
    none = [t["name"] for t in tools if not t["script"]]
    odd = [f"{t['name']}→{t['script'].rsplit('/', 1)[-1]}" for t in K["tools"] if t["script"] and not t["script"].endswith(f"/{t['name']}_cmd.py")]
    own = any(not t["spec"].startswith("skills_system/tools/") for t in tools)       # 這個領域的技能是技能檔（標準框架換過的）
    box(s, xl, y + 0.04, wl, 7.05 - y - 0.04,
        [[("每一個技能＝" + ("技能檔" if own else "規格書") + "＋腳本", {"size": 9.5, "bold": True}), ("　都在 skills_system 底下", {"size": 8, "color": T.TEXT_2})],
         [("技能檔 <領域>/<技能>.md：", {"size": 8, "bold": True}), ("一句說明（清單那一行）、參數表（表單從這裡來）、什麼時候用、骨架與回退、〈語法〉", {"size": 8})] if own else
         [("規格書 tools/<技能>.md：", {"size": 8, "bold": True}), ("什麼時候用、〈語法〉（清單上的「args 的寫法」與參數表單從這裡來；一行說明在技能索引）", {"size": 8})],
         [("腳本 scripts/<技能>_cmd.py：", {"size": 8, "bold": True}),
          ("〈語法〉的 EXECUTE 寫哪一支，程式就跑哪一支" + (f"（名字不一樣的：{'、'.join(odd)}）" if odd else ""), {"size": 8})],
         [("沒有腳本的：", {"size": 8, "bold": True}), (f"{'、'.join(none)}——在網頁的背景跑（追、提醒）" if none else "—", {"size": 8})]],
        {"fill": T.TEXT_2, "tint": 0.9}, size=8, name="規格書與腳本")
    # 右邊：AI 怎麼用這張清單
    xr, wr = 7.95, 4.98
    d = K["dossier"]
    note(s, xr, 1.4, wr, 0.3, [[("挑第 1 個技能：叫 AI 兩次", {"size": 10.5, "bold": True})]], 10.5)
    box(s, xr, 1.72, wr, 0.62, [[("AI 這一次收到的（卷宗）", {"size": 8.5, "bold": True})],
                                [(f"規則 {chars(d['system'])}（提示檔）＋交辦單 {chars(d['task'])}＋上一輪自己選的領域 {chars(d['chose'])}＋技能清單 {chars(d['list'])}", {"size": 8})]],
        {"fill": T.TEXT_2, "tint": 0.9}, size=8, name="卷宗")
    tu = room(wr - 0.1, 7.5, lines=2) - 4
    box(s, xr, 2.42, wr, 0.82, [head("AI 回：只寫名稱", "AI"), [("skill：", {"size": 8.5}), (K["pick"]["skill"], {"size": 8.5, "bold": True})],
                                [(fit("thought：" + K["pick"]["thought"], tu), {"size": 7.5})]], style_of("AI"), size=8, name="回名稱")
    M.arrow(s, xr + wr / 2, 2.34, xr + wr / 2, 2.42, width=1.0)
    y = 3.32
    note(s, xr, y, wr, 0.24, [[(f"參數表單（{chars(sum(b['n'] for b in K['form']['blocks']))}；程式照 AI 寫的名稱給）", {"size": 9, "bold": True})]], 9)
    y += 0.26
    fu = room(wr - 0.1, 7.5) - 2
    for b in K["form"]["blocks"]:
        extra = [fit(ln, fu * 2 - 2) for ln in b["lines"]] if one else form_short(b, fu)
        h = height(b, extra, wr) + 0.12
        block(s, xr, y, wr, h, b, extra, link=("route", 7))
        y += h + 0.05
    box(s, xr, y + 0.03, wr, 0.82, [head("AI 回：一行參數" if one else "AI 回：每格抄原文、寫值", "AI"),
                                    [("args：" if one else "params：", {"size": 8.5}), (fit(K["fill"]["args"] or "（空的）", tu), {"size": 8.5, "bold": True})],
                                    [(fit("thought：" + K["fill"]["thought"], tu), {"size": 7.5})]], style_of("AI"), size=8, name="回參數")
    y += 0.93
    first = K["steps"][0]
    script1 = next(t["script"] for t in K["tools"] if t["name"] == first["skill"])
    rf = K["refs"]
    check = "核對 args 的寫法：不合就交回重填一次（不算一步）" if one else "核對每一格：抄的要在原文裡、從清單挑的要在清單上；不合就交回重填一次（不算一步）"
    run = f"跑 {short(script1)} {first['args']}" if one else f"照技能檔的骨架跑 {first['ran']}"
    keys = (("list", "技能清單"), ("form", "表單"), ("args", "核對"), ("tool", "跑")) if one else (("list", "技能清單"), ("form", "表單"), ("contract", "核對"), ("composite", "跑"))
    box(s, xr, y, wr, 7.05 - y, [head("程式", "程式"), [(check, {"size": 8})],
                                 [(f"{run} → 存成 #{first['rid']}；下一輪的卷宗多一則【第 1 步的結果】，AI 再挑下一個或回報", {"size": 8})],
                                 small(f"{where(rf['list']).split(':')[0]} 第 " + "、".join(f"{rf[k].rsplit(':', 1)[1]} 行{say}" for k, say in keys), 7)],
        style_of("程式"), size=8, name="程式跑")


def skills_walk():
    K = R["skills"]
    steps = K["steps"]
    s = page(f"真的網頁那一次：AI 挑了 {len(steps)} 個技能" + ("，一個一個挑" if len(steps) > 1 else "，一步就查到"), 9,
             f"「{K['ask']}」（{K['model']}）：每一步 AI 先寫技能的名稱、再填參數，程式跑腳本、把結果交回去，AI 看了結果再挑下一個或回報")
    colw = [0.38, 0.55, 1.45, 1.75, 4.4, 4.0]
    ru, tu = room(colw[4] - 0.12, 7.5) * 2 - 4, room(colw[5] - 0.12, 7.5) * 2 - 4
    rows = [["步", "第幾秒", "AI 挑的技能", "AI 填的參數", "程式跑腳本的結果（第一行）", "AI 為什麼這樣挑（它寫的 thought）"]]
    for st in steps:
        tag_, rest = (st["head"].split("]", 1)[0] + "]", st["head"].split("]", 1)[1]) if st["head"].startswith("[") else ("", st["head"])
        rows.append([str(st["n"]), str(st["at"]), [(st["skill"], {"bold": True})], st["args"] or "（空的）",
                     [(tag_, {"bold": True, "color": T.ACCENT_2 if "ERROR" in tag_ else T.ACCENT_1}), (fit(rest, ru - len(tag_)), {})], fit(st["thought"], tu)])
    M.table(s, X0, 1.45, 12.53, rows, colw, size=7.5, h_row=0.355)
    ty = 1.45 + 0.355 * len(rows) + 0.06
    k = K["kinds"]
    errs = sum(1 for st in steps if st["status"] == "ERROR")
    tail = ([("找容器、載入 workspace 每一次都一樣：放進腳本（技能自己做）或寫成手冊的一節，AI 就不用一步一步試（跟拆技能一起討論：待辦 #161）", {"size": 9})]
            if {"找容器", "載入 workspace"} & set(k) else [("調度系統只拿得到自己的工具（只開調度系統時別的領域的工具遮掉）：讀調度系統算好的，一步就有答案", {"size": 9})])
    note(s, X0, ty, 12.53, 0.44, [[(f"{len(steps)} 個技能裡：" + "、".join(f"{n}（{c}）" for n, c in k.items()) + f"；拿到錯誤 {errs} 次", {"size": 9, "bold": True})],
                                  tail], 9)
    yb, hb = ty + 0.5, 7.05 - ty - 0.5
    ans = K["answers"][0]
    box(s, X0, yb, 4.1, hb, [head("⑤ AI 回報", "AI"), small(f"{K['limit']}：程式叫它這一輪只回報" if K["limit"] else "查到了：AI 自己寫回報（沒有到步數的上限）"), [(ans["text"], {"size": 8})],
                             [(f"出處：{'、'.join(ans['refs'])}", {"size": 7.5})]], style_of("AI"), size=8, name="回報")
    bad = K["problems"]
    rid = {st["n"]: st["rid"] for st in steps}
    rows2 = [head("⑥ 程式核對（出處裡要有）", "程式")]
    for p in bad:
        rows2.append([(p["why"], {"size": 8, "bold": True})])
        if p["found"]:
            rows2.append([(f"其實在第 {'、'.join(map(str, p['found']))} 步的結果（#{'、#'.join(str(rid[n]) for n in p['found'])}）：寫錯的是出處", {"size": 8})])
        rows2.append(small("下面那一項沒有留這個名字（照核對過的寫）" if not p["kept"] else "下面那一項也留著（核對沒有擋）"))
    if not bad:
        rows2.append([("都過了", {"size": 8})])
    box(s, X0 + 4.2, yb, 4.0, hb, rows2, style_of("程式"), size=8, name="核對")
    box(s, X0 + 8.3, yb, 4.23, hb, [head(f"人看到的（整句 {K['total_ms'] / 1000:.1f} 秒）", "人"), [(K["reply"], {"size": 8})]] +
        [[(fit(ln, room(4.13, 7.5) * 2 - 4), {"size": 7.5, "color": T.TEXT_2})] for ln in K["items"]], style_of("人"), size=8, name="人看到的")


# ---------------------------------------------------------------- 6. 總表
def matrix():
    s = page("總表：每一次叫 AI，四份文件各放了什麼進卷宗", 6,
             f"例子「{R['ask']}」" + (f"（最後一列是「{R['skills']['ask']}」）" if R.get("skills") else "")
             + "；「不直接給」＝程式照那一份查、照那一份寫字，AI 看到的是寫好的結果")
    names = ("對話手冊", "對話知識拓樸", "領域手冊", "領域知識拓樸")
    w0, gx = 2.25, 0.06
    w = (12.53 - w0 - gx * 4) / 4
    box(s, X0, 1.45, w0, 0.5, [[("叫 AI 的那一次", {"size": 10, "bold": True, "color": T.ACCENT_2})]], style_of("AI"), size=10, center=True, name="表頭")
    for k, name in enumerate(names):
        box(s, X0 + w0 + gx + k * (w + gx), 1.45, w, 0.5, [[(name, {"size": 11, "bold": True, "color": DOC[name][0]})]], style_of(name), size=11,
            center=True, name=name)
    links = [ask_at("gate"), "recall" if M.D.get("recall") else ask_at("gate"), ask_at("pick"), ask_at("say")] + [("route", 7)] * (len(R["matrix"]) - 4)
    pitch = min(1.08, (6.33 - 2.01) / len(R["matrix"]))
    for r, (title, cells) in enumerate(R["matrix"]):
        y = 2.01 + r * pitch
        box(s, X0, y, w0, pitch - 0.06, [[(title, {"size": 10.5, "bold": True})]], style_of("AI"), size=10.5, name=title, link=links[r])
        for k, text in enumerate(cells):
            ink, _, dash = DOC[names[k]]
            box(s, X0 + w0 + gx + k * (w + gx), y, w, pitch - 0.06, [[(text, {"size": 10, "color": T.TEXT_2 if text.startswith("—") else T.TEXT_1})]],
                {"fill": "FFFFFF", "line": ink, "dash": dash}, size=10, name=f"{title}／{names[k]}", lw=1.0)
    notes = [("手冊", "AI 看清單或目錄、挑一個；挑到的那一節的做法由程式照著做（AI 不看做法）。"
                      + ("手冊沒有時，才給 AI 技能清單自己挑（前面「怎麼挑技能」三張）。" if R.get("skills") else "")),
             ("知識拓樸", "大多是程式在讀：查名字、走流程、寫字的意思，AI 看到的是寫好的結果；只有對話知識拓樸的目錄直接放進卷宗。"
                       "給 AI 自己翻領域知識拓樸（五步第 4 步「需要時才讀知識拓樸」的開放那一半）還沒做。")]
    for k, (head, say) in enumerate(notes):
        box(s, X0 + k * 6.3, 6.4, 6.2 if k == 0 else 6.23, 0.66, [[(head + "：", {"size": 9.5, "bold": True}), (say, {"size": 9})]],
            {"fill": T.ACCENT_4, "tint": 0.92}, size=9, name=head)


def build(mod, data):
    global M, R, T
    M, R, T = mod, data, mod.T
    four()
    main_flow()
    main_dossier()
    domain_flow()
    domain_dossier()
    if R.get("skills"):
        skills_how()
        skills_list()
        skills_walk()
    matrix()
