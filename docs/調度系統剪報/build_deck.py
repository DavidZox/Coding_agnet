"""調度系統剪報的簡報（python-pptx；不是專案的程式）：讀 deck_data.py 寫的 JSON，排成「一個工作包一站一站走」的投影片
（九站：送出 → 記事件 → 照編號讀 → 查字典 → 照流程卡走；寫位置 → 狀態記憶；追蹤；提醒）：最上面一排是整條路（這一站亮起來，可以點），左邊三格是誰叫它（程式的檔案:行號）、
讀了哪些文件（不是程式）、交給下一站，右邊是這一站讀到與做出來的原文（取自模擬調度系統錄的那一次 S1）。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/調度系統剪報/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 調度系統剪報說明.pptx。
"""
import json
import os
import re
import sys
import uuid
import zipfile

from lxml import etree
from pptx import Presentation
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.dml import MSO_THEME_COLOR as T
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "調度系統剪報說明.pptx")
D = json.load(open(sys.argv[1], encoding="utf-8"))
CARD_N = "零一二三四五六七八九十"[len(D["card"])] if len(D["card"]) <= 10 else f"{len(D['card'])} "   # 流程卡〈工作包〉幾步
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
ACTC = {"程式": T.ACCENT_1, "AI": T.ACCENT_2, "系統": T.ACCENT_5, "人": T.ACCENT_6}
ACTN = {"程式": "程式", "AI": "AI", "系統": "系統（調度系統）", "人": "人（S1 由劇本代替）"}
W, H = 13.333, 7.5
WARN, LINKS, TARGET, CALLS = [], [], {}, {}   # CALLS：每一站左邊引用的程式（附錄照它列）
C, P, R, DOC, TK, RM = D["case"], D["places"], D["refs"], D["docs"], D["tracking"], D["remind"]
PKG = C["package"]
PK = PKG[:8] + "…"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
L_TITLE, L_SECTION, L_CONTENT = prs.slide_layouts[0], prs.slide_layouts[2], prs.slide_layouts[5]


def place(ph, x, y, w, h):
    ph.left, ph.top, ph.width, ph.height = Inches(x), Inches(y), Inches(w), Inches(h)


for lay, geo in ((L_TITLE, {0: (0.8, 1.6, 11.7, 1.4), 1: (0.8, 3.1, 11.7, 3.8)}), (L_SECTION, {0: (0.8, 2.5, 11.7, 1.2), 1: (0.8, 3.8, 11.7, 2.4)}),
                 (L_CONTENT, {0: (0.4, 0.55, 10.6, 0.7)})):
    for ph in lay.placeholders:
        if ph.placeholder_format.idx in geo:
            place(ph, *geo[ph.placeholder_format.idx])
for lay in (L_TITLE, L_SECTION):
    lay.background.fill.solid()
    lay.background.fill.fore_color.theme_color = T.TEXT_1


# ---------------------------------------------------------------- 字的寬度、折行（估算放不放得下）
def units(ch):
    if ord(ch) > 0x2E7F:
        return 2.0
    if ch == " ":
        return 0.55
    if ch.isupper() or ch in "@#%&Mmw":
        return 1.3
    if ch.isdigit():
        return 1.1
    if ch in ".,:;'|!il[]()`":
        return 0.6
    return 1.05


NO_START = "。，、：；）」』】〉》！？,.:;)]}\"'…"


def wrap(text, max_units):
    out, cur, cu = [], "", 0.0
    for ch in text:
        u = units(ch)
        if cu + u > max_units and cur and ch not in NO_START:
            out.append(cur)
            cur, cu = "", 0.0
        cur += ch
        cu += u
    out.append(cur)
    return out


def capacity(w, h, size, margin=0.1, spacing=1.25):
    return int((w - 2 * margin) * 144 / size * 0.92), int((h - 2 * margin) * 72 / (size * spacing))


# ---------------------------------------------------------------- 形狀與字
def style(run, size=14, bold=False, color=T.TEXT_1, italic=False):
    f = run.font
    f.size, f.bold, f.italic = Pt(size), bold, italic
    f.color.theme_color = color


def frame(shape, margin=0.1, anchor=MSO_ANCHOR.TOP):
    tf = shape.text_frame
    tf.word_wrap, tf.auto_size, tf.vertical_anchor = True, MSO_AUTO_SIZE.NONE, anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    return tf


def paras(tf, items, size=14, color=T.TEXT_1, align=PP_ALIGN.LEFT, spacing=1.05, after=0):
    """items：每一段是字串，或 [(字, {size, bold, color, italic, link}) …]。"""
    first = True
    for it in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment, p.line_spacing = align, spacing
        p.space_after = Pt(after)
        for t, opt in ([(it, {})] if isinstance(it, str) else it):
            r = p.add_run()
            r.text = t
            style(r, opt.get("size", size), opt.get("bold", False), opt.get("color", color), opt.get("italic", False))
            if opt.get("link"):
                r.font.underline = True
                LINKS.append((r, opt["link"]))


def rect(s, x, y, w, h, fill=None, tint=0.85, line=None, radius=0.06, shape=MSO_SHAPE.ROUNDED_RECTANGLE, lw=0.75):
    r = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        r.adjustments[0] = radius
    if fill is None:
        r.fill.background()
    else:
        r.fill.solid()
        r.fill.fore_color.theme_color = fill
        r.fill.fore_color.brightness = tint
    if line is None:
        r.line.fill.background()
    else:
        r.line.color.theme_color = line
        r.line.width = Pt(lw)
    r.shadow.inherit = False
    return r


def text(s, x, y, w, h, items, size=12, color=T.TEXT_1, fill=None, tint=0.88, line=None, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         margin=0.1, spacing=1.05, after=0, check=True, name=""):
    shape = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)) if fill is None and line is None else rect(s, x, y, w, h, fill, tint, line)
    tf = frame(shape, margin, anchor)
    paras(tf, items, size, color, align, spacing, after)
    if check:
        mu, ml = capacity(w, h, size, margin, spacing * 1.2)
        need = sum(len(wrap("".join(t for t, _ in ([(i, {})] if isinstance(i, str) else i)), mu)) for i in items)
        if need > ml:
            WARN.append(f"〈{CUR['title']}〉{name or '文字'}可能放不下：{need} 行 > {ml} 行（{str(items[0])[:40]}…）")
    return shape


def arrow(s, x1, y1, x2, y2, color=T.TEXT_2, width=1.5, dash=False):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.theme_color = color
    c.line.width = Pt(width)
    if dash:
        c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd")).set("type", "triangle")
    return c


def chip(s, x, y, w, h, label, color, size=12, tint=0.8):
    c = rect(s, x, y, w, h, color, tint, radius=0.5)
    paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(label, {"size": size, "bold": True, "color": color})]], align=PP_ALIGN.CENTER)
    return c


def table(s, x, y, w, rows, colw, size=11, h_row=0.34, fills=None, bold_col=None, head_h=None):
    """head_h：表頭那一列的高度（沒寫跟其他列一樣）。"""
    shape = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(h_row * len(rows)))
    tb = shape.table
    if head_h:
        tb.rows[0].height = Inches(head_h)
    for k, cw in enumerate(colw):
        tb.columns[k].width = Inches(cw)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tb.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            tf = cell.text_frame
            tf.word_wrap = True
            head = i == 0
            items = val if isinstance(val, list) else [(str(val), {})]
            paras(tf, [[(t, {"size": o.get("size", size), "bold": head or o.get("bold", False) or j == bold_col,
                              "color": T.BACKGROUND_1 if head else o.get("color", T.TEXT_1)}) for t, o in items]], size)
            cell.fill.solid()
            if head:
                cell.fill.fore_color.theme_color = T.TEXT_1
            elif fills and fills.get((i, j)) is not None:
                cell.fill.fore_color.theme_color = fills[(i, j)][0]
                cell.fill.fore_color.brightness = fills[(i, j)][1]
            else:
                cell.fill.fore_color.theme_color = T.BACKGROUND_1 if i % 2 else T.BACKGROUND_2
    return shape


def resolve_links():
    for obj, key in LINKS:
        sl = TARGET.get(key)
        if sl is None:
            WARN.append(f"連結找不到：{key}")
            continue
        if hasattr(obj, "click_action"):
            obj.click_action.target_slide = sl
            continue
        hl = obj._r.get_or_add_rPr().get_or_add_hlinkClick()
        hl.rId = obj.part.relate_to(sl.part, RT.SLIDE)
        hl.action = "ppaction://hlinksldjump"


# ---------------------------------------------------------------- 投影片與分節
SECTIONS, CUR = [], {"title": ""}


def section_mark(name):
    SECTIONS.append([name, []])


def track(slide):
    SECTIONS[-1][1].append(slide.slide_id)


def number(s):
    n = len(prs.slides._sldIdLst)
    text(s, W - 1.0, H - 0.36, 0.7, 0.28, [[(str(n), {"size": 9, "color": T.TEXT_2})]], align=PP_ALIGN.RIGHT, margin=0, check=False)


def content(title, actor=None, size=24, gray=False):
    s = prs.slides.add_slide(L_CONTENT)
    if gray:
        s.background.fill.solid()
        s.background.fill.fore_color.theme_color = T.BACKGROUND_2
    CUR["title"] = title
    s.shapes.title.text = title
    for p in s.shapes.title.text_frame.paragraphs:
        p.alignment = PP_ALIGN.LEFT
        for r in p.runs:
            style(r, size, True, T.TEXT_1)
    s.shapes.title.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    if actor:
        chip(s, W - 2.55, 0.68, 2.15, 0.44, ACTN[actor], ACTC[actor], 11)
    number(s)
    track(s)
    return s


def divider(title, sub):
    s = prs.slides.add_slide(L_SECTION)
    CUR["title"] = title
    s.shapes.title.text = title
    for r in s.shapes.title.text_frame.paragraphs[0].runs:
        style(r, 38, True, T.BACKGROUND_1)
    body = s.placeholders[1]
    body.text = ""
    paras(body.text_frame, [[(x, {"size": 17, "color": T.BACKGROUND_2})] for x in sub], after=6)
    track(s)
    return s


# ---------------------------------------------------------------- 整條路：九站
STATIONS = [
    {"n": 1, "short": "送出", "name": "送出工作包", "actor": "人"},
    {"n": 2, "short": "記事件", "name": "系統記下每一件事", "actor": "系統"},
    {"n": 3, "short": "照編號讀", "name": "照編號往後讀", "actor": "程式"},
    {"n": 4, "short": "查字典", "name": "每一筆查事件字典", "actor": "程式"},
    {"n": 5, "short": "照流程卡走", "name": "照流程卡走這一包", "actor": "程式"},
    {"n": 6, "short": "寫位置", "name": "每一秒寫車在哪", "actor": "程式"},
    {"n": 7, "short": "狀態記憶", "name": "追的時候每秒記住每一台", "actor": "程式"},
    {"n": 8, "short": "追蹤", "name": "照流程卡追這一包", "actor": "程式"},
    {"n": 9, "short": "提醒", "name": "人點的時機到了另外說", "actor": "程式"},
]


def minimap(s, cur):
    gap, x0, y = 0.05, 0.4, 0.14
    w = (W - 0.8 - gap * (len(STATIONS) - 1)) / len(STATIONS)
    for st in STATIONS:
        x = x0 + (st["n"] - 1) * (w + gap)
        on = st["n"] == cur
        c = rect(s, x, y, w, 0.34, ACTC[st["actor"]], 0.0 if on else 0.82, radius=0.3)
        paras(frame(c, 0.01, MSO_ANCHOR.MIDDLE), [[(f"{st['n']} {st['short']}", {"size": 9.5, "bold": on,
                                                                                  "color": T.BACKGROUND_1 if on else ACTC[st["actor"]]})]],
              align=PP_ALIGN.CENTER)
        LINKS.append((c, ("st", st["n"])))
    text(s, 0.4, 0.47, 9.0, 0.22, [[(f"例子：模擬調度系統錄的一次（{D['run']}）：一個兩站的工作包，{C['robot']} 從 {C['start']} 號點出發，去 {'、'.join(C['stops'])} 號點",
                                     {"size": 8.5, "color": T.TEXT_2}),
                                    ("　整條路", {"size": 8.5, "color": T.ACCENT_1, "link": ("overview",)})]], margin=0, check=False)


def box_height(rows, w, size):
    mu, _ = capacity(w, 10, size, 0.1, 1.05)
    n = sum(len(wrap("".join(t for t, _ in r), mu)) for r in rows)
    return n * size * 1.38 / 72 + 0.26


def left_column(s, st, calls, reads, out, notes=()):
    """左邊三格：誰叫它、什麼時候（程式的檔案:行號）／讀了哪些文件（不是程式）／交給下一站。"""
    x, w, y = 0.4, 4.2, 1.3
    reads = reads or [("（這一站不讀文件）", "")]
    for k in (1.0, 0.92, 0.85, 0.78):
        r1 = [[(st["when"], {"size": 10.5 * k})]] + [[(c[0], {"size": 8 * k, "color": T.ACCENT_1}), ("　" + c[1], {"size": 8.5 * k, "color": T.TEXT_2})]
                                                     for c in calls]
        r2 = [[(r[0], {"size": 8.5 * k, "bold": True, "color": T.ACCENT_4})] + ([("　" + r[1], {"size": 8.5 * k, "color": T.TEXT_2})] if r[1] else [])
              for r in reads]
        r3 = [[(out, {"size": 10.5 * k})]] + [[("※ " + n, {"size": 8.5 * k, "color": T.TEXT_2})] for n in notes]
        h1, h2, h3 = box_height(r1, w, 10 * k) + 0.3, box_height(r2, w, 9 * k) + 0.3, box_height(r3, w, 10.5 * k) + 0.3
        if y + h1 + h2 + h3 + 0.16 <= 7.05:
            break
    text(s, x, y, w, 0.3, [[("誰叫它、什麼時候", {"size": 11, "bold": True, "color": ACTC[st["actor"]]})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, h1 - 0.3, r1, size=10 * k, fill=ACTC[st["actor"]], tint=0.9, after=2, name="誰叫它")
    y += h1 + 0.08
    text(s, x, y, w, 0.3, [[("讀了哪些文件（不是程式）", {"size": 11, "bold": True, "color": T.ACCENT_4})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, h2 - 0.3, r2, size=9 * k, fill=T.ACCENT_4, tint=0.92, after=2, name="讀了哪些文件")
    y += h2 + 0.08
    h3 = min(h3, 7.05 - y)
    text(s, x, y, w, 0.3, [[("交給下一站", {"size": 11, "bold": True, "color": T.TEXT_1})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, h3 - 0.3, r3, size=10 * k, fill=T.ACCENT_5, tint=0.85, after=2, name="交給下一站")


def station(n, when, calls, reads, out, notes=(), suffix="", actor=None):
    """actor：這一張的主角跟整站不一樣時（例：提醒的用說的設叫了 AI）。"""
    st = dict(STATIONS[n - 1], when=when, **({"actor": actor} if actor else {}))
    for ref_, say_ in calls:
        CALLS.setdefault(ref_, say_)
    s = content(f"第 {n} 站　{st['name']}{suffix}", st["actor"])
    if not suffix:
        TARGET[("st", n)] = s
    minimap(s, n)
    left_column(s, st, calls, reads, out, notes)
    return s


def steps_box(s, y, items, h, size=10.5, title="這一站做的"):
    text(s, 4.85, y, 8.1, 0.3, [[(title, {"size": 11, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
    text(s, 4.85, y + 0.3, 8.1, h, [[(f"{k}. ", {"size": size, "bold": True, "color": T.ACCENT_1}), (t, {"size": size})] for k, t in enumerate(items, 1)],
         size=size, fill=T.ACCENT_1, tint=0.93, after=3, name=title)


def fit(shots, most, room):
    """幾張截圖上下排、同一個比例放進 room 吋高：最寬的那一張放幾吋寬（最多 most）。"""
    wide = max(x["size"][0] for x in shots)
    return min(most, room * wide / sum(x["size"][1] for x in shots))


def soon(sec):
    return "不到 0.1 秒就" if sec < 0.1 else f"{sec:g} 秒"


def short(v, n=40):
    v = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return v if len(v) <= n else v[:n] + "…"


def idv(v):
    """工作包是 UUID、工作項是「工作包::…::…-n」：表裡只寫前 8 碼、工作項寫最後一段（完整的在紀錄裡）。"""
    v = str(v)
    if "::" in v:
        return "…" + v.rsplit("::", 1)[1]
    return v[:8] + "…" if re.fullmatch(r"[0-9a-f-]{36}", v) else v


def key_fields(f):
    """一筆事件表上要列的欄位：有工作項的列工作項（工作包在它裡面），沒有的列工作包；加上車、站。"""
    keep = [k for k in ("item", "task") if k in f][:1] or [k for k in ("package",) if k in f]
    return "、".join(f"{k}={idv(f[k])}" for k in keep + [k for k in ("robot", "station") if k in f])


ROW_BY = {}
for r in D["rows"]:
    ROW_BY.setdefault((r["step"], r["round"]), []).append(r)


def row_of(step, rnd):
    return (ROW_BY.get((step, rnd)) or [None])[0]


# =========================== 投影片 ===========================
section_mark("封面與怎麼看")
s = prs.slides.add_slide(L_TITLE)
CUR["title"] = "封面"
s.shapes.title.text = "調度系統剪報：一個工作包怎麼變成人看得懂的幾件事"
s.shapes.title.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
for r in s.shapes.title.text_frame.paragraphs[0].runs:
    style(r, 34, True, T.BACKGROUND_1)
sub = s.placeholders[1]
sub.text = ""
paras(sub.text_frame, [[("一站一站走：誰叫它（程式的檔案:行號）、讀了哪些文件、讀到的原文、做出來的、交給下一站", {"size": 16, "bold": True, "color": T.BACKGROUND_1})],
                       [(f"{D['made']}｜程式 {D['head']}｜例子：模擬調度系統錄的一次（{D['run']}）", {"size": 13, "color": T.BACKGROUND_2})],
                       [(f"一個兩站的工作包（{PK}）交給 {C['robot']}：系統記了 {C['events']} 筆事件；程式一邊照事件跟著這一包走（讀、查字典、照流程卡走），一邊照網頁寫車在哪；"
                         "追蹤把兩邊接起來：網頁上一則一直更新的進度，做完說一次；人點一個時機（提醒），到了另外說一次", {"size": 12, "color": T.BACKGROUND_2})],
                       [("數字與原文全部取自那一次的紀錄；deck_data.py 用現在的程式重算一次，跟錄下來的對不上就不會產生這份簡報",
                         {"size": 11, "color": T.BACKGROUND_2})]], align=PP_ALIGN.LEFT, after=6)
track(s)

# 先講白話（使用者 2026-12-25 第八十一次「要盡量白話的讓讀者看懂…其他說明簡報都是」）：第一次看，看這一張與「整條路」就好
s = content("先講白話：背景怎麼替你盯著一個工作包")
TLAG = (min(x["lag"] for x in TK["steps"]), max(x["lag"] for x in TK["steps"]))   # 事件到網頁寫上幾秒（整條路也用）
steps0 = [("人", "① 有人送出工作包", f"例：一個兩站的工作包（{'、'.join(C['stops'])} 號點）交給 {C['robot']}"),
          ("系統", "② 調度系統記下每一件事", f"這一次記了 {C['events']} 筆事件，一筆一個編號"),
          ("程式", "③ 程式照流程卡跟著走", "每秒讀一次：走到第幾步、車在哪；不叫 AI"),
          ("程式", "④ 網頁上說給你聽", "一則進度一直更新；到了你點的那一站、做完、出事，另外說一聲")]
for k, (who, head, say) in enumerate(steps0):
    x = 0.4 + k * 3.2
    c = rect(s, x, 1.55, 2.95, 0.62, ACTC[who], 0.0, radius=0.2)
    paras(frame(c, 0.05, MSO_ANCHOR.MIDDLE), [[(head, {"size": 13.5, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)
    text(s, x, 2.27, 2.95, 1.35, [[(say, {"size": 12.5})]], fill=ACTC[who], tint=0.9, margin=0.14, anchor=MSO_ANCHOR.MIDDLE, name=head)
    if k:
        arrow(s, x - 0.25, 1.86, x, 1.86)
for k, (head, say, color) in enumerate((
        ("全部是程式", "盯著、到站、做完都是程式照流程卡判的；AI 只在你用自己的話設提醒、程式對不出是哪一個時，從程式列的時機挑一個，你按「對」才等。", T.ACCENT_1),
        ("只讀", "只讀調度系統的事件與網頁的資料，一個檔都不改；調度系統在這台用它自己的模擬車跑。", T.ACCENT_6),
        ("多快", f"從事件發生到網頁寫上 {TLAG[0]:.1f}～{TLAG[1]:.1f} 秒：調度系統每秒寫一次、程式每秒讀一次。", T.ACCENT_3))):
    text(s, 0.4 + k * 4.2, 3.9, 4.0, 1.75, [[(head, {"size": 14, "bold": True, "color": color})], [(say, {"size": 12})]],
         fill=color, tint=0.9, margin=0.14, after=4, name=head)
text(s, 0.4, 5.9, 12.55, 0.9, [[("後面怎麼走：", {"size": 12.5, "bold": True}),
                               ("下一張「整條路」把這四步拆成九站；再後面一站一站走，每一站寫誰叫它、讀了哪些文件、讀到什麼原文。人問問題怎麼走，看系統說明簡報的〈白話版〉。", {"size": 12.5})]],
     fill=T.ACCENT_5, tint=0.92, margin=0.14, anchor=MSO_ANCHOR.MIDDLE, check=False)

s = content("怎麼看這份簡報")
text(s, 0.4, 1.3, 6.2, 0.4, [[("每一站同一個版面", {"size": 15, "bold": True})]], check=False)
y = 1.8
for a, b in (("最上面一排", "整條路的九站，現在這一站亮起來；顏色是誰做的；點一站跳過去"),
             ("左邊三格", "誰叫它、什麼時候（程式的檔案:行號）／讀了哪些文件（不是程式）／交給下一站"),
             ("右邊", "這一站做的步驟、讀到的與做出來的原文（那一次的紀錄）"),
             ("整條路", "下一張：兩條路、九站各做了什麼、交給誰；追蹤（第 7、8 站）把兩條路接起來，提醒（第 9 站）掛在追蹤上"),
             ("最後", "怎麼量的（位置、追蹤、提醒）、多快、還沒做的、附錄（引用的程式、怎麼重產）")):
    text(s, 0.4, y, 1.9, 0.55, [[(a, {"size": 11, "bold": True})]], fill=T.ACCENT_5, tint=0.8, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 2.4, y, 4.3, 0.55, [b], size=10.5, anchor=MSO_ANCHOR.MIDDLE, check=False)
    y += 0.62
text(s, 0.4, y + 0.05, 6.3, 0.5, [[("可以點：", {"size": 10, "bold": True, "color": T.ACCENT_1}),
                                   ("最上面一排的每一站、藍色字——跳到那一頁（放映時點；編輯畫面 Ctrl＋點）", {"size": 10})]], margin=0.02, check=False)
text(s, 7.0, 1.3, 6.0, 0.4, [[("誰做的（站的顏色）", {"size": 15, "bold": True})]], check=False)
y = 1.8
for a, b in (("系統", "調度系統自己：派車、記事件、資源監控。我們一個檔都不改，只讀"),
             ("程式", "harness 照寫好的規則做事：讀、查字典、照卡走、寫句子、追蹤、核對"),
             ("人", "在網頁送工作包的人（S1 由劇本代替）"),
             ("AI", "只在第 9 站出場：人用自己的話說要等什麼，程式對不出來才請它挑。人問問題怎麼走，看系統說明簡報")):
    chip(s, 7.0, y, 2.2, 0.4, ACTN[a], ACTC[a], 10.5)
    text(s, 9.3, y - 0.04, 3.7, 0.6, [b], size=10.5, check=False)
    y += 0.68
text(s, 7.0, y + 0.1, 6.0, 1.2, [[("讀了哪些文件", {"size": 11, "bold": True, "color": T.ACCENT_4}),
                                 ("：程式之外的資料——讀法檔（欄位叫什麼）、流程卡（每一步等哪一種事件）、事件字典（代碼的意思，從調度系統的參考表產生）、"
                                  "資料地圖（每一種資料是什麼、怎麼連）。換一套系統，換的是這些文件，程式不用改。", {"size": 10.5})]],
     fill=T.ACCENT_4, tint=0.92, name="文件")

# ---------------------------------------------------------------- 整條路
section_mark("整條路")
s = content("整條路：兩條路、九站，追蹤把兩條路接起來，提醒掛在追蹤上")
TARGET[("overview",)] = s
rd, SP = D["read"], D["speed"]
LAG = (min(v[0] for v in SP["lag_s"].values()), max(v[1] for v in SP["lag_s"].values()))
RLAG = (min(o["lag"] for o in RM["occasions"]), max(o["lag"] for o in RM["occasions"]))
outs = [
    (f"網頁「直接送」一個兩站的工作包：{'、'.join(C['stops'])} 號點，給 {C['robot']}", "工作包"),
    (f"全部程式的事件寫進同一張表：這一次 {C['events']} 筆，一筆一個編號", "事件（有編號）"),
    (f"每秒讀一次、一次最多 {rd['size']} 筆、讀滿了接著讀：讀到 {rd['rows']} 筆，跟整份匯出的一樣", "依序的事件"),
    (f"每一筆的代碼查字典：{D['dictionary']['check']['checked']} 筆都查得到、都使用中、欄位都對", "每一筆的意思"),
    (f"照〈工作包〉一步一步走：走到「{D['walk_at']}」、{len(D['rounds'])} 站，每一步幾點到", "到哪一步、幾點"),
    (f"問的當下讀網頁（資源監控、排程）寫一句：讀一次約 {SP['read_ms'][0]:.0f} 毫秒，寫一句不到 0.1 毫秒", "看得懂的一句話"),
    (f"有在追的時候每秒讀一次網頁、記住每一台現在在哪：這一趟讀了 {TK['live']['reads']} 次；沒有在追就不讀", "每一台現在在哪"),
    (f"打「/track <名字>」就開始（用說的交給 AI）；每秒照卡走一次，一行進度改寫 {TK['live']['progress']} 次（每一步最慢 {TLAG[1]:.1f} 秒寫上），做完說一次",
     "一行進度、完成的通知"),
    (f"人點一個時機，程式等：跟進度同一次讀，到了另外說一次；這一次點了 {len(RM['occasions'])} 個都說了，最慢 {RLAG[1]:.1f} 秒",
     "人要的那一刻"),
]
w, gap, ya, yb, th = 1.55, 0.1, 1.72, 3.86, 1.05            # th：每一站下面那一格字的高度
ch = 0.47 + th + 0.34                                       # 一站整個的高度（名字、那一格、交出去）
xs = [0.4 + k * (w + gap) for k in range(5)]
x8, w8, x9, w9 = 8.9, 1.9, 11.12, 1.81
pos = {1: (xs[0], ya, w), 2: (xs[1], ya, w), 3: (xs[2], ya, w), 4: (xs[3], ya, w), 5: (xs[4], ya, w),
       6: (xs[4], yb, w), 7: (x8, yb, w8), 8: (x8, ya, w8), 9: (x9, ya, w9)}
text(s, xs[0], 1.3, xs[4] + w - xs[0], 0.36, [[("事件這條路（資料庫）：跟著這一包走到第幾步、幾點", {"size": 11, "bold": True, "color": T.ACCENT_1})]],
     fill=T.ACCENT_1, tint=0.9, anchor=MSO_ANCHOR.MIDDLE, check=False)
text(s, x8, 1.3, w8, 0.36, [[("追蹤：兩條路接起來", {"size": 10.5, "bold": True, "color": T.ACCENT_3})]],
     fill=T.ACCENT_3, tint=0.88, anchor=MSO_ANCHOR.MIDDLE, check=False)
text(s, x9, 1.3, w9, 0.36, [[("提醒：掛在追蹤上", {"size": 10.5, "bold": True, "color": T.ACCENT_3})]],
     fill=T.ACCENT_3, tint=0.88, anchor=MSO_ANCHOR.MIDDLE, check=False)
text(s, xs[0], yb, xs[3] + w - xs[0], ch,
     [[("網頁這條路（資源監控）：車現在在哪", {"size": 11, "bold": True, "color": T.ACCENT_4})],
      [("第 6 站：問的當下讀網頁、幾毫秒寫好一句，不用等事件走完。", {"size": 10})],
      [("第 7 站：有在追的時候每秒讀一次、記住每一台（狀態記憶）；追蹤每一則進度、提醒的「｜」後面那一段就是它。沒有在追就不讀。", {"size": 10})],
      [("虛線：量位置的時候，第 5 站照流程卡切的段當答案，對第 6 站每一秒的句子。", {"size": 9.5, "color": T.TEXT_2})]],
     fill=T.ACCENT_4, tint=0.92, after=4, name="網頁這條路")
for st, (o, give) in zip(STATIONS, outs):
    x, y, ww = pos[st["n"]]
    c = rect(s, x, y, ww, 0.42, ACTC[st["actor"]], 0.0, radius=0.25)
    paras(frame(c, 0.04, MSO_ANCHOR.MIDDLE), [[(f"{st['n']} {st['short']}", {"size": 12, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)
    LINKS.append((c, ("st", st["n"])))
    text(s, x, y + 0.47, ww, th, [o], size=9, fill=ACTC[st["actor"]], tint=0.92, name=f"第 {st['n']} 站")
    text(s, x, y + 0.49 + th, ww, 0.3, [[("交出去：", {"size": 8.5, "color": T.TEXT_2}), (give, {"size": 9, "bold": True})]], margin=0.04, check=False)
chip(s, x9, yb, w9, 0.42, "人：點一個時機", ACTC["人"], 11)
text(s, x9, yb + 0.47, w9, th, ["追蹤的那一則按「提醒我」，點程式列的一顆（流程卡寫的幾步 × 這一包的每一站）"], size=9,
     fill=ACTC["人"], tint=0.92, name="人點時機")
for k in range(4):
    arrow(s, xs[k] + w + 0.01, ya + 0.21, xs[k + 1] - 0.01, ya + 0.21)
arrow(s, xs[4] + w + 0.02, ya + 0.21, x8 - 0.02, ya + 0.21)                  # 5 → 8
arrow(s, x8 + w8 + 0.02, ya + 0.21, x9 - 0.02, ya + 0.21)                    # 8 → 9
arrow(s, xs[4] + w + 0.02, yb + 0.21, x8 - 0.02, yb + 0.21)                  # 6 → 7
arrow(s, x8 + w8 / 2, yb - 0.02, x8 + w8 / 2, ya + ch + 0.02)                # 7 → 8（往上）
arrow(s, x9 + w9 / 2, yb - 0.02, x9 + w9 / 2, ya + ch + 0.02)                # 人 → 9（往上）
arrow(s, xs[4] + w / 2, ya + ch + 0.02, xs[4] + w / 2, yb - 0.02, dash=True)  # 5 ⇢ 6：量位置時的答案
text(s, 0.4, yb + ch + 0.1, 12.55, H - 0.45 - (yb + ch + 0.1),
     [[("追蹤（第 7、8 站）：", {"size": 10, "bold": True}),
       (f"打「/track <名字或編號>」，程式對到剛好一包就開始（用自己的話說的，AI 挑手冊的〈一直看著〉、程式照做）；每秒照流程卡再走一次，變了就改寫那一行，做完、結束、出事各說一次。"
        f"從事件到那一行寫上 {TLAG[0]:.1f}～{TLAG[1]:.1f} 秒（系統每秒寫一次資料庫、程式每秒讀一次）。", {"size": 9})],
      [("提醒（第 9 站）：", {"size": 10, "bold": True}),
       ("人點的那一步第一次出現就另外說一次；這一包先結束了，還在等的說一次「沒等到」、寫停在哪。兩站都全部是程式、不用 AI。", {"size": 9})],
      [("AI 什麼時候出場：", {"size": 10, "bold": True}),
       ("人用自己的話說要等什麼時，程式先對、對不出來才請 AI 從程式列的時機挑一個，人按「對」才等（第 9 站）；用自己的話說要追哪一包、要等什麼，"
        "AI 挑手冊的那一節、程式照做（系統說明簡報第 2 章）。打「/track」「/remind」的程式直接叫、不叫 AI。", {"size": 9})],
      [("這份簡報怎麼來的：", {"size": 10, "bold": True}),
       (f"這台用調度系統自己的模擬車跑（不改調度系統），劇本 S1 送一包，錄下全部事件、每一秒的即時狀態、追蹤與提醒寫的每一則（{D['run_dir']}）。",
        {"size": 9})]],
     fill=T.ACCENT_5, tint=0.9, after=2, name="說明")

# ---------------------------------------------------------------- 第 1 站
section_mark("一站一站走")
s = station(1, "劇本 S1 扮演在網頁按的人（sim.py run s1）",
            [(R["sim.s1"], "s1：名冊帶入、等車回報、送工作包、等它結束、改一個參數")],
            [("（劇本照這一套自己讀站與車：部署腳本的地圖、robots.yaml、/api/stations）", "")],
            f"調度系統收下工作包 {PK}，開始一站一站派（之後的每一件事都記成事件：第 2 站）",
            [f"站與車不寫死：兩站先挑工作站，出發點先挑停車位（{C['start']} 號點）"])
rows = [["時間", "劇本做了什麼", "結果"]]
for x in C["steps"]:
    extra = "、".join(f"{k}={short(v, 22)}" for k, v in x.items() if k not in ("at", "what"))
    rows.append([x["at"], x["what"], extra])
text(s, 4.85, 1.3, 8.1, 0.3, [[("這一次劇本做的（meta.json 的 steps）", {"size": 11, "bold": True, "color": T.ACCENT_6})]], margin=0.02, check=False)
table(s, 4.85, 1.65, 8.1, rows, [1.75, 2.75, 3.6], size=9, h_row=0.42)
text(s, 4.85, 4.45, 8.1, 2.4,
     [[("送的是平台格式（schema 2.0）的工作包：", {"size": 10.5, "bold": True}),
       (f"兩站 {' → '.join(C['stops'])}、指定給 {C['robot']}，跟網頁「直接送」走同一條路。", {"size": 10.5})],
      [("真的系統裡：", {"size": 10.5, "bold": True}), ("這一步是人在網頁按、或上游的平台送來；harness 不送、不改調度系統，只讀它記下的。", {"size": 10.5})],
      [("最後改一個參數：", {"size": 10.5, "bold": True}), ("讓紀錄裡也有「誰改了什麼」（資料區的 overrides.yaml），之後「出事之前改了什麼」用得到。", {"size": 10.5})]],
     fill=T.ACCENT_6, tint=0.93, after=5, name="說明")

# ---------------------------------------------------------------- 第 2 站
s = station(2, "調度系統的每一個程式做事時記一筆；event_recorder 收齊了寫進資料庫",
            [("（調度系統自己的程式，我們不改）", "fih_rmf_system 的 event_recorder → analytics.events")],
            [],
            f"一張表、一個時鐘、一直往上加的編號：這一次 {C['events']} 筆（這一包的第一筆是第 {D['read']['history']['first']} 筆）",
            ["S1 錄的時候另外用唯讀帳號整份匯出（events.jsonl），拿來跟第 3 站讀到的比"])
text(s, 4.85, 1.3, 8.1, 0.3, [[(f"這一包走過的每一步的那幾筆（照流程卡挑的；全部 {C['events']} 筆裡的 {len(D['rows'])} 筆）", {"size": 11, "bold": True, "color": T.ACCENT_5})]],
     margin=0.02, check=False)
rows = [["編號", "時間", "哪個程式", "代碼", "欄位（節錄）"]]
for r in D["rows"]:
    rows.append([str(r["id"]), r["ts"][:11], r["node"], r["code"], key_fields(r["fields"])])
table(s, 4.85, 1.65, 8.1, rows, [0.55, 1.05, 1.6, 2.15, 2.75], size=7.5, h_row=0.29)
text(s, 4.85, 6.35, 8.1, 0.62, [[("欄位：", {"size": 8.5, "bold": True}),
                               (f"工作包 {PKG}；工作項是「工作包::…::…-第幾項」，表裡只寫最後一段。", {"size": 8.5})]], margin=0.04, name="欄位")

# ---------------------------------------------------------------- 第 3 站
s = station(3, "S1 跑的時候另開一條跟著讀（第 8 站追蹤也是這樣讀）",
            [(R["sim.Follow"], "Follow：每秒讀一次、記下讀到第幾號"), (R["eventdb.catch_up"], "catch_up：讀滿了接著讀，讀到不滿才停"),
             (R["eventdb.after"], "after：某個編號之後的最多幾筆"), (R["sim.against_read"], "against_read：跟整份匯出的比")],
            [(DOC["events_db"], "讀法檔的 events_db：view、七個欄位叫什麼、往前看幾小時")],
            f"依序的事件（{rd['rows']} 筆）交給第 4、5 站；記下的編號是下一次從哪裡接著讀",
            ["唯讀帳號：寫入、讀內部的表都被擋（" + "、".join(k for k, v in rd["blocked"].items() if v) + "）"])
steps_box(s, 1.3, [f"記下現在最後一筆的編號（第 {rd['start']} 號），之後只讀比它大的",
                   f"每秒讀一次，一次最多 {rd['size']} 筆；讀滿了表示可能還有，馬上接著讀，讀到不滿才停",
                   "照編號排、不照時間：時間可能有兩筆一樣、或補寫的比較舊；編號一定往上加、不重複",
                   "斷線了就從記下的編號重連接著讀：不漏、不重複"], 1.6)
rows = [["", "這一次（S1）"], ["讀了幾次", f"{rd['polls']} 次（每秒一次）"], ["讀到幾筆", f"{rd['rows']} 筆（送之前的最後一筆之後全部）"],
        ["一秒最多", f"{rd['most']} 筆（一次最多 {rd['size']} 筆，{rd['paged']} 次讀滿接著讀）"], ["斷線重連", f"{rd['restarts']} 次（故意在第 50 筆斷）"],
        ["跟整份匯出的比", "一模一樣（同一段、同樣的內容與順序）"],
        ["從這一包的第一筆讀", f"第 {rd['history']['first']} 筆起 {rd['history']['rows']} 筆，照流程卡走的一樣"]]
table(s, 4.85, 3.4, 5.0, rows, [1.6, 3.4], size=9, h_row=0.38)
text(s, 10.0, 3.4, 2.95, 2.66,
     [[("像收信：", {"size": 10.5, "bold": True}),
       (f"每秒去信箱拿一次，一次最多拿 {rd['size']} 封；拿滿 {rd['size']} 封表示裡面可能還有，就再拿，拿到不滿為止。"
        "記下拿到第幾號，下次從那裡接著拿。", {"size": 10})],
      [("為什麼故意設 5：", {"size": 10.5, "bold": True}),
       (f"原本寫 20，S1 最忙的一秒也才 {rd['most']} 筆，幾乎沒讀滿過，「讀滿接著讀」量不到；改成 5 才量得到。", {"size": 10})]],
     fill=T.ACCENT_3, tint=0.9, after=4, name="像收信")

# ---------------------------------------------------------------- 第 4 站
s = station(4, "每一筆讀進來的事件（S1 錄完時核對全部）",
            [(R["sim.against_dictionary"], "against_dictionary：代碼在不在、使用中、欄位是不是那一種的"),
             (R["make_dictionary.build"], "make_dictionary.py：從參考表產生字典（換版時重跑）")],
            [(DOC["dict_events"], "事件字典的 events：代碼 → 哪一部分、意思、欄位"),
             ("docs/調度系統文件/（本機）", "調度系統的參考表 system_reference.xlsx（不進 git）")],
            "每一筆事件的意思（第 5 站照代碼走，第 6 站的句子用字典的說法）",
            [f"字典：事件 {D['dictionary']['counts']['events']} 種（使用中 {D['dictionary']['counts']['events_in_use']}）、錯誤代碼 {D['dictionary']['counts']['errors']}、"
             f"系統參數 {D['dictionary']['counts']['params']}、拓樸欄位 {D['dictionary']['topology_fields']}"])
chk = D["dictionary"]["check"]
text(s, 4.85, 1.3, 8.1, 0.3, [[(f"這一包走過的步驟用到的代碼，字典怎麼說（全部 {chk['checked']} 筆：字典沒有的 {len(chk['unknown'])}、已移除的 {len(chk['retired'])}、"
                                f"多出來的欄位 {len(chk['fields'])}）", {"size": 11, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
rows = [["代碼", "哪一部分", "意思（字典）", "欄位"]]
for code, e in D["dictionary"]["codes"].items():
    rows.append([code, e["part"].split("（")[0], short(e["meaning"], 58), "、".join(e["fields"][:5]) + ("…" if len(e["fields"]) > 5 else "")])
table(s, 4.85, 1.65, 8.1, rows, [2.0, 1.25, 3.55, 1.3], size=7.5, h_row=0.5)

# ---------------------------------------------------------------- 第 5 站
s = station(5, "讀進來的事件（S1 錄完時、check 時）",
            [(R["sim.against_flow"], "against_flow：照卡走劇本送的那一包，對劇本"), (R["flowcards.walk"], "walk：一步一步走、一站一輪"),
             (R["flowcards.load"], "load：讀流程卡、寫錯的指出")],
            [(DOC["card"], f"流程卡〈工作包〉：{CARD_N}步，每一步等哪一種事件"), ("skills_system/rmf_dispatch/MAP.md", "資料地圖〈事件〉：哪個欄位連到工作包、工作項")],
            f"走到哪一步、每一步幾點到（第 8 站追蹤每秒照它再走一次；等太久提醒還沒做）；這一包走到「{D['walk_at']}」",
            ["沒有出事：等級是 WARN、ERROR 又串得上這一包的紀錄，一筆都沒有"])
text(s, 4.85, 1.3, 8.1, 0.3, [[(f"卡上{CARD_N}步，每一步等一種（或幾種之一）事件代碼：中文是給人看的名字，對資料庫用的是代碼與欄位的值", {"size": 11, "bold": True, "color": T.ACCENT_1})]],
     margin=0.02, check=False)
rows = [["步驟", "等哪一筆（代碼）"] + [f"第 {r['n']} 站（{r['station']} 號點）" for r in D["rounds"]]]
fills = {}
for i, st in enumerate(D["card"], 1):
    cells = []
    for rnd in ([r["n"] for r in D["rounds"]] if st["repeat"] else [None]):
        hit = row_of(st["say"], rnd)
        cells.append(f"#{hit['id']}　{hit['ts'][:11]}" if hit else "—")
    if not st["repeat"]:
        cells = cells + [""] * (len(D["rounds"]) - 1)
    rows.append([st["say"] + ("　↻" if st["repeat"] else ""), "、".join(st["codes"])] + cells)
    if st["repeat"]:
        fills[(i, 0)] = (T.ACCENT_1, 0.85)
table(s, 4.85, 1.65, 8.1, rows, [1.25, 2.55, 2.15, 2.15], size=8.5, h_row=0.3, fills=fills)
text(s, 4.85, 5.38, 8.1, 1.57,
     [[(f"第一步「{D['card'][0]['say']}」：", {"size": 10, "bold": True}),
       ("調度系統自己開的工作包（去充電、回待命區、回最近的點、失效去檢查點）才有，開了同一刻就交給派工，名字照卡上寫的叫法（例：「tb1 去充電」）；S1 是人送的，從「送出」開始。", {"size": 9.5})],
      [("怎麼知道是這一包的：", {"size": 10, "bold": True}),
       ("不是看中文名字，是看紀錄的欄位——收下、完成帶著 package；交給派工同時帶著 package 與工作項，程式記下這個工作項，之後配到車、授權、車接下、到站、"
        "做完照工作項認（資料地圖〈事件〉寫的關係）。", {"size": 9.5})],
      [("↻ 的六步一站一輪：", {"size": 10, "bold": True}), ("這一包兩站，所以走兩輪；到過的步驟又出現會退回、記一次（這一次沒有）。", {"size": 9.5})],
      [("算走完：", {"size": 10, "bold": True}), ("走到最後一步「完成」、每一步都有時間、沒有退回、沒有 WARN／ERROR。", {"size": 9.5})]],
     fill=T.ACCENT_1, tint=0.93, after=4, name="說明")

# ---------------------------------------------------------------- 第 6 站：一句話怎麼來（兩站之間那一秒）
EX = {e["tag"]: e for e in P["examples"]}
e = EX["between"]
s = station(6, "真的系統裡：問「tb1 在哪」的當下讀網頁、幾毫秒寫好一句（追蹤時第 7 站每秒讀、記住）；量的時候：S1 跑的時候每秒錄一次，跑完每一秒都寫一句",
            [(R["sim.Watch"], "Watch：每秒錄 /api/resources、/api/schedule"), (R["places.describe"], "describe：每一台寫事實與一句話"),
             (R["places._where"], "_where：在哪個點或哪段路"), (R["places._zones"], "_zones：在哪一區、區裡幾台"),
             (R["places._near"], "_near：附近的禁行區（3 公尺內）"), (R["places._work"], "_work：手上的工作、保留給哪一包"),
             (R["geometry.to_ring"], "to_ring：點離多邊形多遠（地圖技能共用）")],
            [(DOC["places"], "讀法檔的 places：欄位叫什麼、要說哪些屬性"), (DOC["dict_topology"], "字典的 topology：拓樸欄位與值的說法（從系統的欄位表產生）"),
             (DOC["map_site"], "資料地圖〈調度端的地圖〉〈站〉〈交通管制區〉〈占用〉")],
            "每一台一句話與結構化的事實（第 7 站追蹤時每秒用它記住每一台；之後 AI 回答「tb1 在哪」也用它）",
            ["名字與數字全部來自那一刻的拓樸與資源監控，不會編；評測從句子讀回來核對"], suffix="：一句話怎麼來")
TARGET[("st", 6)] = s
text(s, 4.85, 1.3, 8.1, 0.3, [[(f"{e['at']}　{e['title']}", {"size": 11, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
text(s, 4.85, 1.62, 8.1, 0.82, [[("寫出來的一句：", {"size": 9.5, "bold": True}), (e["text"], {"size": 9})]], fill=T.ACCENT_1, tint=0.9, name="一句")
rr = e["robot_row"]
occ = e["occupancy"][0] if e["occupancy"] else {}
left = [[("資源監控（/api/resources）", {"size": 9.5, "bold": True, "color": T.ACCENT_5})],
        [(f"{rr['robot_id']}：package_id「{rr['package_id']}」、target_station「{rr['target_station']}」、reserved_for {short(rr['reserved_for'], 12)}", {"size": 8.5})],
        [(f"占用：{occ.get('kind', '')} {occ.get('resource_id', '')}（confirmed {occ.get('confirmed')}）" if occ else "占用：沒有", {"size": 8.5})]]
left += [[(f"區域 {a['area_id']}「{a['name']}」：capacity {a['capacity']}、裡面 {a['robots']}", {"size": 8.5})] for a in e["areas"]]
pt = e["point"]
right = [[("導航拓樸（/api/topology）＋字典", {"size": 9.5, "bold": True, "color": T.ACCENT_4})],
         [(f"{pt['id']} 號點「{pt['name']}」（座標 {pt['x']:g}, {pt['y']:g}）", {"size": 8.5})]]
right += [[(f"{k}={short(v, 18)} → {lab}" + (f"：{said}" if said else ""), {"size": 8.5})] for k, v, lab, said in pt["fields"]]
for z in e["zones"]:
    right.append([(f"{z['id']} 號區「{z['name']}」：" + "、".join(f"{k}={short(v, 10)}→{said or lab}" for k, v, lab, said in z["fields"]), {"size": 8.5})])
text(s, 4.85, 2.5, 3.95, 1.98, left, size=8.5, fill=T.ACCENT_5, tint=0.9, after=2, name="資源監控")
text(s, 9.0, 2.5, 3.95, 1.98, right, size=8.5, fill=T.ACCENT_4, tint=0.92, after=2, name="拓樸")
arrow(s, 6.8, 4.5, 6.8, 4.68)
arrow(s, 10.95, 4.5, 10.95, 4.68)
rows = [["句子的一段", "從哪裡來"]] + [[p["text"], p["from"]] for p in e["parts"]]
table(s, 4.85, 4.72, 8.1, rows, [4.0, 4.1], size=8, h_row=0.42, head_h=0.3)

# ---------------------------------------------------------------- 第 6 站：四個時間點
s = station(6, "同上（每一秒都寫；這裡挑四個時間點）", [(R["places.describe"], "describe")], [(DOC["places"], "讀法檔的 places")],
            "同上", suffix="：四個時間點")
rows = [["時間", "那時候", "程式寫的一句（原文）"]]
for k in ("start", "way", "between", "end"):
    x = EX[k]
    rows.append([x["at"][:11], x["title"], x["text"]])
table(s, 4.85, 1.3, 8.1, rows, [1.05, 1.75, 5.3], size=8, h_row=0.82, head_h=0.3)
text(s, 4.85, 5.0, 8.1, 0.9, [[("同一份讀法與字典：", {"size": 9.5, "bold": True}),
                                 ("點說哪些屬性（" + "、".join(P["say_point"]) + "）、區域說哪些（" + "、".join(P["say_zone"]) + "）、禁行區幾公尺內才說（"
                                  + "、".join(f"{k} {v} 公尺" for k, v in P["near_m"].items()) + "）都寫在讀法檔；換一套系統換讀法檔與字典。", {"size": 9})]],
     fill=T.ACCENT_4, tint=0.92, name="讀法")

# ---------------------------------------------------------------- 第 6 站：整趟每一秒
s = station(6, "同上：跑完照流程卡走出來的時間切段，每一秒的句子跟段對（量法，不是產品的一部分）",
            [(R["sim.place_plan"], "place_plan：照流程卡切段"), (R["sim.against_places"], "against_places：每一秒對"),
             (R["sim.read_back"], "read_back：從句子讀回來核對")],
            [(DOC["rules_st3p"], "量的規則（跑之前寫）")],
            f"這一趟 {P['snapshots']} 秒，每一秒都寫一句拿去對：對了 {P['judged']} 句，都對得上", suffix="：整趟每一秒")
segname = {"at": "停在", "way": "在路上，要去"}
rows = [["段", "流程卡怎麼切", "對了幾句", "那一段的第一句（原文）"]]
cuts = ["出發到第 1 站「車接下」", "第 1 站車接下 → 到站", "第 1 站到站 → 第 2 站車接下", "第 2 站車接下 → 到站", "第 2 站到站 → 錄完"]
for k, sg in enumerate(P["segments"]):
    kind, node = sg["expect"].split()
    rows.append([f"{segname[kind]} {node}", cuts[k] if k < len(cuts) else "", str(sg["judged"]), short(sg["example"].split("：", 1)[1], 95)])
table(s, 4.85, 1.3, 8.1, rows, [1.3, 1.9, 0.75, 4.15], size=7.5, h_row=0.72)
text(s, 4.85, 5.75, 8.1, 1.15,
     [[("不對的：", {"size": 9.5, "bold": True}),
       (f"切換的前 {P['skip'][0]:g} 秒到後 {P['skip'][1]:g} 秒（{P['skipped']} 句）——車的狀態變了，網頁要 {LAG[0]:.1f}～{LAG[1]:.1f} 秒才看得到（三次量的，見「多快」）；"
        f"車開始回報之前（{P['unseen']} 句）系統也不知道車在哪。", {"size": 9})],
      [("工作也對：", {"size": 9.5, "bold": True}),
       ("第一輪配到車之前、完成之後要說手上沒有工作；中間每一秒都要說到這一包（手上有、或兩站之間保留給它）。", {"size": 9})]],
     fill=T.ACCENT_3, tint=0.9, after=3, name="不判")

# ---------------------------------------------------------------- 第 6 站：兩站之間的那 2 秒（量的時候抓到的）
s = station(6, "量完三次、一句一句看的時候", [(R["places._work"], "_work：手上沒有、保留給某一包時照實說")],
            [(DOC["places"], "讀法檔 places.state.reserved＝reserved_for（系統沒有這一欄可以不寫）")],
            "以後兩站之間的句子說「保留給工作包 X，還沒有要去的點」", suffix="：兩站之間的那 2 秒")
b = EX["between"]
story = [("問了什麼", f"「{C['robot']} 在哪、在做什麼？」——第一站做完、第二站還沒派的那 2 秒左右。"),
         ("程式看到什麼", f"資源監控那一台：package_id 是空的、target_station 是空的，但 reserved_for 寫著這一包（{PK}）。"),
         ("原本怎麼判", "只看 package_id：空的就寫「手上沒有工作」。原本的規則在站上那一段只對位置、沒對工作，所以三次都過、沒擋到。"),
         ("哪裡錯", "工作包還沒做完，車是保留給它的——調度系統自己的設計文件寫著「兩站之間，車保留給這個工作包」（integration_handover/r9_proposal.md 第 100 行）。"
                   "人看到「手上沒有工作」會以為車空了，可以派別的。"),
         ("以後程式會", f"讀 reserved_for，寫「保留給工作包 {PK}，還沒有要去的點」；規則也加嚴：第一輪配到車到完成之間的每一秒，句子都要說到這一包。改完重新量三次。")]
y = 1.3
for a, t in story:
    text(s, 4.85, y, 1.6, 0.84, [[(a, {"size": 10.5, "bold": True})]], fill=T.ACCENT_6 if a == "哪裡錯" else T.ACCENT_1, tint=0.85,
         anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 6.55, y, 6.4, 0.84, [t], size=9.5, anchor=MSO_ANCHOR.MIDDLE, name=a)
    y += 0.9
text(s, 4.85, y + 0.05, 8.1, 0.95, [[("現在寫的：", {"size": 9.5, "bold": True}), (b["text"], {"size": 9})]], fill=T.ACCENT_3, tint=0.9, name="現在")

# ---------------------------------------------------------------- 第 7 站：狀態記憶
s = station(7, "有在追蹤的時候每秒一次（追蹤那一組每秒 tick 時先讀）；第一個追蹤開始時先讀一次拓樸，最後一個追完就清掉",
            [(R["tracking._live"], "_live：有在追才讀拓樸、資源監控、排程"), (R["livestate.Memory"], "Memory：拓樸＋每一台最新的事實"),
             (R["livestate.update"], "update：寫事實、記資料是幾點的"), (R["livestate.say"], "say：某一台的位置那一段，太舊照實說"),
             (R["places.describe"], "describe：跟第 6 站同一個")],
            [(DOC["places"], "讀法檔的 places（state 的 age＝網頁給的資料多舊）"), (DOC["dict_topology"], "字典的 topology：點與區域的說法")],
            "每一台現在在哪（簡短的位置）與資料是幾點的 → 第 8 站每一則進度「｜」後面那一段",
            [f"只在有追的時候讀：這一趟讀網頁 {TK['live']['reads']} 次，第一次在開始追之後 {TK['first_read']:.3f} 秒、最後一次在走完之前 {TK['last_read']:.3f} 秒"])
steps_box(s, 1.3, ["第一個追蹤開始時讀一次導航拓樸：點、路段、區域的名字與屬性",
                   "之後每秒讀一次資源監控與排程（跟第 6 站同一份讀法），每一台寫事實與簡短的位置；只留最新的，不存每一秒",
                   f"資料是幾點的＝讀到的時間減掉網頁給的 age_sec；超過 {TK['stale']:g} 秒沒有新的、讀不到、沒有這一台，照實說，不拿舊的當現在",
                   "最後一個追蹤走完就不讀、清掉"], 1.75)
rows = [["那時候", "寫那一則的時間", "資料是幾點的", "多舊", "記住的（進度「｜」後面）"]]
for m in TK["memory"]:
    rows.append([m["title"], m["at"][:11], m["data_at"][:11], f"{m['old']:.1f} 秒", m["place"]])
table(s, 4.85, 3.48, 8.1, rows, [1.5, 1.1, 1.05, 0.6, 3.85], size=8.5, h_row=0.4, head_h=0.3)
text(s, 4.85, 5.62, 8.1, 1.35,
     [[("為什麼只在追的時候：", {"size": 10, "bold": True}),
       ("使用者定的（「追蹤時就好，有需要在記感覺比較合理」）。沒有在追的時候問「tb1 在哪」照第 6 站，問的當下讀（約 3 毫秒）。", {"size": 9.5})],
      [("跟第 6 站的差別：", {"size": 10, "bold": True}),
       ("同一份讀法、同一個 describe；第 6 站是問一次寫一次，這一站是追的時候每秒記住最新的，追蹤每一則進度直接拿。", {"size": 9.5})]],
     fill=T.ACCENT_3, tint=0.9, after=4, name="為什麼")


# ---------------------------------------------------------------- 第 8 站：怎麼開始、一行怎麼來
def line_parts(line):
    """一則進度 → [(那一段, 從哪裡來)]：照 walker.line 的寫法拆（先說現在、再寫走過的；拆不開就整行一列）。"""
    lab, plan, word = TK["label"], TK["plan"], TK["round_word"]
    m = re.match(r"(「[^」]*」)(（\d+ [^）]*）)?：(.*?)(（[^（）]*）)(｜.*?)?。走過的：(.*?) → (第 1 \S+ .*?✓ 花了 [^→]+?) → (第 2 \S+：.*)$", line)
    if not m:
        WARN.append(f"一行進度拆不開：{line[:40]}")
        return [(line, "整行")]
    return [(m.group(1), f"名字：{lab[0]}（送出那一筆）的 {lab[1]}（卡的「名字」）"),
            (m.group(2) or "", f"共幾{word}：{plan[0]}（收下那一筆）的 {plan[1]}（卡的「計畫」）；做完幾{word}：走完一輪的數目"),
            (m.group(3), f"先說現在：正在走的那一{word}（點的名字照拓樸），下一步還沒發生，寫成一句「還沒…」"),
            (m.group(4), "從上一步到現在幾秒"),
            (m.group(5) or "", "這一輪的車現在在哪：第 7 站的狀態記憶"),
            (m.group(6), "走過的：不重複的步驟，看到那一步等的紀錄就打 ✓"),
            (m.group(7), f"做完的一{word}收成一格：從交給派工到做完花了多久"),
            (m.group(8), f"這一{word}走到哪：↻ 的六步，看到了打 ✓")]


ex = TK["lines"][4]
s = station(8, "打「/track <名字或編號前幾碼>」（S1 由劇本在送出後照名字開始「S1 模擬：兩站」）；開始之後每秒一次",
            [(R["sim.Track"], "Track：送出後照名字開始、每秒 tick"), (R["direct.parse_direct"], "parse_direct：「/track」後面那一段"),
             (R["track.run_track"], "run_track：技能 track（在網頁的背景跑）"),
             (R["walker.find"], "find：照往前看的範圍裡的紀錄對名字或編號"), (R["eventdb.recent"], "recent：那幾種代碼往前看的範圍裡全部（分批讀）"),
             (R["tracking.start"], "start：剛好一包才開始，從它的第一筆讀"), (R["eventdb.first"], "first：帶著這一包的第一筆"),
             (R["walker.line"], "line：一行進度的寫法")],
            [(DOC["card"], f"流程卡〈工作包〉：{CARD_N}步，每一步等哪一種事件"),
             (DOC["card_labels"], "卡的一輪、名字、計畫"), (DOC["events_db"], "讀法檔的 events_db：往前看幾小時")],
            "一行一直更新的進度（下一張：整趟的幾則原文與做完的通知）",
            [f"對名字時看 {TK['window_h']} 小時內每一包開頭與結束的紀錄（{len(TK['codes'])} 種代碼：送出、調度系統自己開、收下、完成、取消…；分批讀）；編號開頭至少 {TK['id_min']} 個字"],
            suffix="：怎麼開始、一行怎麼來")
TARGET[("st", 8)] = s
steps_box(s, 1.3, [f"「/track {TK['saved']['name']}」：後面那一段是名字或編號的開頭（引號去掉）；用自己的話說的，AI 挑手冊的〈一直看著〉、程式照做",
                   f"照 {TK['window_h']} 小時內的紀錄對：名字一樣的先，再來編號開頭，再來名字裡有這一段的；剛好一包就開始；好幾包列這幾包，對不到照實說（[ERROR] 附下一步）、列還沒做完的，都在網頁上列成按鈕讓人點",
                   f"從這一包的第一筆（第 {TK['saved']['first']} 筆）往後讀，只留帶著這一包或它的工作項的紀錄；這一次送出後 {TK['live']['sent_to_start']:.2f} 秒就開始了",
                   "之後每秒：讀新的紀錄 → 照流程卡再走一次 → 到過的步驟或車的位置變了，就改寫那一行"], 1.6, size=10)
text(s, 4.85, 3.3, 8.1, 0.3, [[(f"{ex['at'][:8]} 那一則（{ex['title']}）拆開看", {"size": 11, "bold": True, "color": T.ACCENT_1})]],
     margin=0.02, check=False)
rows = [["那一段（原文）", "從哪裡來"]] + [[a, b] for a, b in line_parts(ex["line"])]
table(s, 4.85, 3.62, 8.1, rows, [3.7, 4.4], size=8, h_row=0.38, head_h=0.28)

# ---------------------------------------------------------------- 第 8 站：整趟的幾則原文
s = station(8, "同上：開始之後每秒一次，每一則都存在 progress.jsonl、做完的通知存在 notices.jsonl",
            [(R["tracking.tick"], "tick：每秒讀新的、每一個追蹤看一次"), (R["walker.feed"], "feed：只留這一包的紀錄"),
             (R["walker.look"], "look：照卡再走一次，變了才寫一則"), (R["flowcards.walk"], "walk：跟第 5 站同一個"),
             (R["walker._notices"], "_notices：完成、結束、出事各說一次")],
            [(DOC["card"], "流程卡〈工作包〉")],
            f"人看到的：一行一直更新的進度（這一趟改寫 {TK['live']['progress']} 次）與做完的一則通知；存檔在那一次的 tracking/<編號>/",
            ["重新開（harness 重新啟動）從存檔接著讀，送過的通知不再送"], suffix="：整趟的幾則原文")
rows = [["時間", "那時候", "那一則（原文）"]]
for x in TK["lines"]:
    rows.append([x["at"][:8], x["title"], x["line"]])
table(s, 4.85, 1.3, 8.1, rows, [0.75, 1.65, 5.7], size=7.5, h_row=0.6, head_h=0.28)
n_ = TK["notice"]
text(s, 4.85, 5.3, 8.1, 0.72, [[("做完的通知（只說一次）：", {"size": 9.5, "bold": True}), (f"{n_['at'][:8]}　{n_['text']}", {"size": 9})]],
     fill=T.ACCENT_3, tint=0.88, name="通知")
text(s, 4.85, 6.1, 8.1, 0.87, [[("怎麼讀這一行：", {"size": 9.5, "bold": True}),
                                ("✓ 是看到了那一步等的紀錄；「還沒…（已等幾秒）」是下一步、還沒發生，秒數是從上一步到現在；一站做完寫「花了幾秒」；"
                                 "「｜」後面是那一輪的車現在在哪（第 7 站）。", {"size": 9})]], fill=T.ACCENT_1, tint=0.93, name="怎麼讀")

# ---------------------------------------------------------------- 第 8 站：每一步多快寫上
s = station(8, "量的時候：實際跑時每一則都記下寫的時間，跟整份紀錄照卡走的比（量法，不是產品的一部分）",
            [(R["sim.against_tracking"], "against_tracking：每一步第一次出現在進度裡"), (R["sim.track_back"], "track_back：每一則讀回來核對"),
             (R["sim.replay"], "replay：照紀錄的時間重播、半路丟掉從存檔重新開"), (R["tracking.resume"], "resume：從存檔接著追")],
            [(DOC["rules_st4t"], "量的規則（跑之前寫）")],
            f"每一步從事件到那一行寫上 {TLAG[0]:.2f}～{TLAG[1]:.2f} 秒；做完的通知在完成那一筆之後 {TK['notice']['lag']:.2f} 秒",
            [f"重播：照紀錄的時間每秒餵一次，進度 {TK['replay']['progress']} 則；{TK['restart']['cut'][:8]} 丟掉、從存檔重新開，"
             + ("通知與最後一則跟沒停過的一樣" if TK["restart"]["same"] else "跟沒停過的不一樣")], suffix="：每一步多快寫上")
rows = [["步驟", "第幾站", "事件的時間", "進度第一次有它", "差幾秒"]]
for x in TK["steps"]:
    rows.append([x["step"], f"第 {x['round']} 站" if x["round"] else "", x["event"], x["shown"], f"{x['lag']:.2f}"])
table(s, 4.85, 1.3, 5.25, rows, [1.1, 0.8, 1.2, 1.4, 0.75], size=8, h_row=0.29, head_h=0.28)
text(s, 10.25, 1.3, 2.7, 4.62,
     [[("為什麼差 0.4～2 秒：", {"size": 10, "bold": True})],
      [("調度系統的 event_recorder 每秒把收到的紀錄寫進資料庫一次，程式每秒讀一次；兩個加起來最慢約 2 秒。", {"size": 9})],
      [("程式自己照卡走、寫那一行只要幾毫秒。", {"size": 9})],
      [("規則（跑之前寫）：", {"size": 10, "bold": True})],
      [("每一步最慢 3 秒；做完的通知也是。三次都達到（下一張）。", {"size": 9})],
      [("跟網頁比：", {"size": 10, "bold": True})],
      [("網頁的各分頁每 0.5～2 秒更新一次（字典的路由說明）；追蹤的這一行跟人看網頁看到的差不多新。", {"size": 9})]],
     fill=T.ACCENT_3, tint=0.9, after=4, name="為什麼")

# ---------------------------------------------------------------- 第 8 站：網頁上長這樣
WB = D["web"]
s = station(8, f"網頁伺服器在背景每 {WB['tick_s']:g} 秒一次；網頁每 {WB['page_poll_s']:g} 秒讀一次狀態；對話框打「/track <名字>」開始（程式直接叫、不叫 AI）",
            [(R["flows.direct_turn"], "direct_turn：對話框的「/<技能名>」程式直接叫"), (R["track.Service"], "Service：自己一把鎖，背景每秒 tick"),
             (R["track.state"], "state：網頁每秒讀的那一份"), (R["tracking.view"], "view：在追的那一則照現在的時間重寫「已等幾秒」"),
             (R["index.pollTracking"], "pollTracking：網頁每 1 秒讀一次"), (R["index.renderTracking"], "renderTracking：一個追蹤一則、同一則更新；通知只出一次"),
             (R["sim.Page"], "Page：量的時候開一份網頁跟著跑"), (R["sim.against_web"], "against_web：每一次讀到的跟存檔比")],
            [(DOC["track"], "讀法檔的 track 一節：照哪一張卡、哪一份字典"), (DOC["rules_st4w"], "第二段的規則（跑之前寫）")],
            "人在網頁上看到的：對話裡一則一直更新的進度、做完另外一則通知；追蹤的字不進 AI 的對話紀錄（AI 在回答時照樣更新）",
            [f"對到好幾包時，輸入框上面一排按鈕（最多 {WB['choices_max']} 顆）讓人點；按「停止追蹤」之後不再讀、不再寫"], suffix="：網頁上長這樣")
y, iw = 1.3, fit(WB["shots"], 6.0, 7.05 - 1.3 - 2 * 0.44 - (0.28 + 0.26 * len(WB["runs"])))
for k, sh in enumerate(WB["shots"]):
    note = "（跟第 8 站第一張拆開看的那一則同一刻，一字不差）" if k == 0 and WB["same_as_example"] else ""
    text(s, 4.85, y, 8.1, 0.3, [[(f"{sh['at'][:8]}　{sh['title']}", {"size": 10.5, "bold": True, "color": T.ACCENT_1}), (note, {"size": 9, "color": T.TEXT_2})]],
         margin=0.02, check=False)
    ih = iw * sh["size"][1] / sh["size"][0]
    pic = s.shapes.add_picture(sh["file"], Inches(4.85), Inches(y + 0.32), width=Inches(iw), height=Inches(ih))
    pic.name = f"網頁截圖 {k + 1}"
    pic._element.nvPicPr.cNvPr.set("descr", f"harness 網頁的對話那一欄，{sh['at'][:8]}：" + "／".join(x.replace(chr(10), " ") for x in sh["page"]))
    pic.line.color.theme_color = T.ACCENT_5
    pic.line.width = Pt(0.75)
    y += 0.32 + ih + 0.12
text(s, 4.85 + iw + 0.15, 1.62, 8.1 - iw - 0.15, y - 1.74,
     [[("怎麼拍的：", {"size": 9.5, "bold": True}),
       ("照那一次的紀錄重播進真的網頁（伺服器、網頁都是 harness 的），停在這兩刻，用無頭的 Chrome 拍；不是畫的。", {"size": 8.5})],
      [("一則一直更新：", {"size": 9.5, "bold": True}),
       (f"網頁每 {WB['page_poll_s']:g} 秒讀一次，伺服器照現在的時間算「已等幾秒」。", {"size": 8.5})],
      [("走完：", {"size": 9.5, "bold": True}),
       ("那一則變成虛線框、停止的按鈕收起來；「完成」另外一則，只出現一次（重新整理網頁也一樣）。", {"size": 8.5})],
      [("「提醒我」：", {"size": 9.5, "bold": True}), ("第 9 站（提醒）。", {"size": 8.5})]],
     fill=T.ACCENT_3, tint=0.9, after=4, name="怎麼拍的")
rows = [["量的那一次（網頁跟著跑）", f"讀了幾次（每 {WB['poll_s']:g} 秒）", "每一步網頁上看到", "伺服器存檔最慢", "完成的通知", "讀一次最慢"]]
for r in WB["runs"]:
    rows.append([r["run"], f"{r['polls']} 次，都跟存檔一樣", f"{r['best']:.2f}～{r['worst']:.2f} 秒", f"{r['saved']:.2f} 秒", f"晚 {r['done_lag']:.2f} 秒",
                 f"{r['slowest'] * 1000:.0f} 毫秒"])
table(s, 4.85, y, 8.1, rows, [1.75, 1.65, 1.45, 1.15, 1.05, 1.05], size=8, h_row=0.26, head_h=0.28)

# ---------------------------------------------------------------- 第 9 站：時機怎麼列、點了等
OCC = RM["occasions"]
NAME = {o["key"]: o["text"] for o in OCC}
s = station(9, "追蹤中的那一則按「提醒我」、點一個時機（S1 由劇本代替人：追蹤那一條一列出來就全部點；網頁跟著跑時點「第 2 站到站」）",
            [(R["index.showRemindOptions"], "showRemindOptions：輸入框上面一排時機的按鈕"), (R["index.setRemind"], "setRemind：點了送 /api/tracking/remind"),
             (R["track.action"], "action：remind、unremind 兩個按鈕"), (R["track.remind"], "Service.remind：交給在追這一包的那一組"),
             (R["tracking.options"], "options：還沒到、還沒在等的時機與按鈕的字"), (R["tracking._occasions"], "_occasions：卡的「提醒」那幾步 × 這一包的每一站"),
             (R["tracking.Tracker.remind"], "Tracker.remind：點了就等；已經到了直接說"), (R["tracking.Board.remind"], "Board.remind：設的寫進那一包的存檔")],
            [(DOC["card_remind"], f"流程卡〈工作包〉的「提醒：{'、'.join(RM['steps'])}」"), (DOC["card_labels"], "卡的一輪（站）、計畫（收下那一筆的站）"),
             (DOC["rules_st4r"], "提醒的草案與規則（跑之前寫）")],
            "在等的提醒（存在那一包的 track.json 的 reminders；伺服器重新啟動接著等）→ 每秒照卡走完之後看（下一張）",
            [f"按鈕最多 {RM['choices_max']} 顆，多的寫還有幾個；卡上沒寫「提醒」的流程不顯示「提醒我」"], suffix="：時機怎麼列、點了等")
TARGET[("st", 9)] = s
steps_box(s, 1.3, [f"流程卡寫哪幾步可以提醒：「提醒：{'、'.join(RM['steps'])}」——是資料，之後要加步驟改卡就好，程式不用改",
                   f"乘上這一包的每一站：共幾站照計畫（收下那一筆），站的名字照拓樸 → 這一包 {len(OCC)} 個時機；完成、結束、出事追蹤本來就會說，不另外列",
                   "只列還沒到、還沒在等的，網頁上是一排按鈕，字是程式寫的；點了就等，進度下面多一行「等：…」與「不用了」",
                   "點的時候那一步已經過了（按鈕是一秒前列的）：直接說幾點到了，不等"], 1.75, size=10)
rows = [["時機（編號）", "按鈕上的字", "點的時候", "那一步的事件", "說的時間", "差幾秒"]]
for o in OCC:
    rows.append([o["key"], o["text"], f"開始追後 {o['set']:.2f} 秒", o["event"][:11], o["said"][:11], f"{o['lag']:.2f}"])
table(s, 4.85, 3.5, 8.1, rows, [0.95, 2.75, 1.25, 1.15, 1.15, 0.85], size=8.5, h_row=0.34, head_h=0.3)
text(s, 4.85, 5.4, 8.1, 1.55,
     [[("這一次：", {"size": 10, "bold": True}),
       (f"開始追就把列出來的 {len(OCC)} 個時機都點上；{len(OCC)} 個都等到了，各說一次（下一張）。", {"size": 9.5})],
      [("編號「第幾輪:步驟」：", {"size": 10, "bold": True}), ("「2:到站」是第 2 站的到站；不重複的步驟寫 0（S1 的卡只寫了一站一輪的兩步）。", {"size": 9.5})],
      [("差幾秒：", {"size": 10, "bold": True}),
       (f"從那一步的事件到說，跟追蹤的進度同一次讀：{RLAG[0]:.2f}～{RLAG[1]:.2f} 秒（系統每秒寫一次資料庫、程式每秒讀一次）。", {"size": 9.5})]],
     fill=T.ACCENT_3, tint=0.9, after=3, name="這一次")

# ---------------------------------------------------------------- 第 9 站：到了說一次
s = station(9, "開始之後每秒一次：追蹤讀了新的紀錄、照卡走完之後，看在等的提醒",
            [(R["walker.look"], "look：照卡走完之後看提醒；同一次讀的通知照順序"),
             (R["tracking._reminded"], "_reminded：第一次出現說一次；結束了還沒到說「沒等到」"),
             (R["tracking._remind_notice"], "_remind_notice：「名字」時機 ✓ 幾點到｜車在哪"),
             (R["tracking._missed_notice"], "_missed_notice：沒等到：結束的說法、幾點、停在哪"),
             (R["tracking.Board.unremind"], "Board.unremind：按「不用了」的不說"), (R["tracking.Board.stop"], "Board.stop：停止追蹤，在等的一起收掉、不說")],
            [(DOC["card"], "流程卡〈工作包〉：每一步等哪一種事件、結束的幾種怎麼說")],
            "對話裡另外一則「提醒」（或「沒等到」），只說一次；存在那一次的 notices.jsonl，重新開不再說",
            ["同一次讀的通知照這個順序：出事、到了的提醒、完成或結束、沒等到"], suffix="：到了說一次")
rows = [["說的時間", "那一則（原文）", "差幾秒"]]
for n in RM["notices"]:
    rows.append([n["at"][:8], [(n["kind"] + "　", {"bold": True}), (n["text"], {})], f"{n['lag']:.2f}"])
table(s, 4.85, 1.3, 8.1, rows, [0.8, 6.55, 0.75], size=8, h_row=0.5, head_h=0.28)
at_occ = next(o for o in OCC if o["key"] == RM["web"]["key"])
tail_live, tail_replay = at_occ["notice"].partition("｜")[2], at_occ["replay"].partition("｜")[2]
note = [[("「｜」後面：", {"size": 10, "bold": True}), ("說的那一刻的狀態記憶（第 7 站），跟追蹤的進度同一個。", {"size": 9.5})]]
if "路上" in tail_live:
    note.append([(f"「{at_occ['text']}」寫「在路上」：", {"size": 10, "bold": True}),
                 (f"事件已經記了到站，調度系統自己的網頁還沒更新（網頁比事件晚，多快那一張）；這一次說得快（{at_occ['lag']:.2f} 秒）。"
                  f"照紀錄重播時說的那一秒，錄到的網頁已經更新，寫的是「{tail_replay}」。待辦 #85：做位置的下一段時一起想（位置比那一步舊的時候怎麼寫）。",
                  {"size": 9.5})])
note.append([("只說一次：", {"size": 10, "bold": True}),
             ("說過的照通知的編號（「提醒 2:到站」）記在存檔；中途重新開、重新整理網頁、伺服器重新啟動都不再說。", {"size": 9.5})])
text(s, 4.85, 4.45, 8.1, 2.5, note, fill=T.ACCENT_3, tint=0.9, after=4, name="怎麼讀")

# ---------------------------------------------------------------- 第 9 站：等不到也說一次（改成取消的那一次）
CN = RM["cancel"]
WHAT = {"提醒": "過了才點的：點的那一刻直接說", "結束": "追蹤本來就說的（取消）", "沒等到": "還在等的：沒等到，寫停在哪"}
STATUS = {"said": "說了", "missed": "沒等到", "cancelled": "取消了（不說）", "dropped": "收掉了（不說）", "waiting": "還在等"}
s = station(9, "量的時候：錄下來的紀錄改成第 1 站到站之後被取消，照紀錄的時間重播（量法，不是產品的一部分；改的是紀錄，不動調度系統）",
            [(R["sim.cancelled"], "cancelled：紀錄切掉、補一筆取消"), (R["sim.replay"], "replay：照紀錄的時間重播，列出來的時機都點"),
             (R["sim.click_new"], "click_new：新列出來的時機都點"), (R["sim.against_cancel"], "against_cancel：該說的各說一次、不該說的不說"),
             (R["sim.against_reminders"], "against_reminders：每一則讀回來跟紀錄、拓樸對")],
            [(DOC["rules_st4r"], "規則 3、4（跑之前寫）")],
            "還在等的各說一次「沒等到」、寫停在哪；按「不用了」的不說；過了才點的直接說幾點到",
            [f"錄過的 {RM['replayed']['runs']} 次都這樣重播一次，都對（怎麼量的（提醒）那一張）"], suffix="：等不到也說一次")
steps_box(s, 1.3, [f"開始追就把列出來的 {len(OCC)} 個時機都點上",
                   "、".join(f"「{NAME[k]}」" for k in CN["drop"]) + " 點了馬上按「不用了」",
                   f"「{NAME[CN['late']]}」等它過了再點一次（點的時候已經到了）",
                   f"紀錄在第 1 站到站與做完的正中間（{CN['cut'][:8]}）切掉，{CN['after']:g} 秒後補一筆取消"], 1.45, size=10)
rows = [["說的時間", "那一則（原文）", "是什麼"]]
for n in CN["notices"]:
    rows.append([n["at"][:8], n["text"], WHAT.get(n["kind"], n["kind"])])
table(s, 4.85, 3.2, 8.1, rows, [0.8, 5.6, 1.7], size=8, h_row=0.55, head_h=0.28)
text(s, 4.85, 5.85, 8.1, 1.1,
     [[("最後每一個：", {"size": 10, "bold": True}),
       ("；".join(f"「{NAME[k]}」{STATUS.get(v, v)}" for k, v in CN["reminders"].items()), {"size": 9.5})],
      [("沒等到的寫停在哪：", {"size": 10, "bold": True}), ("取消之前最後到的那一步（第 1 站的到站）；正常走完還沒到的寫「這一步沒有出現」。", {"size": 9.5})]],
     fill=T.ACCENT_6, tint=0.92, after=3, name="最後")

# ---------------------------------------------------------------- 第 9 站：網頁上長這樣
WR = RM["web"]
s = station(9, f"網頁每 {WB['page_poll_s']:g} 秒讀一次狀態（提醒跟追蹤同一份）；點了送 POST /api/tracking/remind",
            [(R["index.renderReminders"], "renderReminders：進度下面在等、說了、沒等到的那幾行"),
             (R["index.showRemindOptions"], "showRemindOptions：一排時機的按鈕（伺服器列的）"),
             (R["index.renderTracking"], "renderTracking：提醒、沒等到各另外一則，只出一次"), (R["track.state"], "state：每一包多 reminders、options"),
             (R["sim.Page"], "Page：量的時候開一份網頁跟著跑，點「第 2 站到站」")],
            [(DOC["rules_st4r"], "規則 2、3、5、7（跑之前寫）")],
            "人在網頁上看到的：「提醒我」→ 一排時機 → 「等：…」那一行 → 到了另外一則「提醒」、那一行打勾",
            ["重新整理網頁、伺服器重新啟動都不重複（照通知的編號只顯示一次）"], suffix="：網頁上長這樣")
y, wide = 1.3, fit(WR["shots"], 6.3, 7.05 - 1.3 - 3 * 0.44)
for k, sh in enumerate(WR["shots"]):
    iw = wide * sh["size"][0] / max(x["size"][0] for x in WR["shots"])      # 三張同一個比例（字一樣大）
    text(s, 4.85, y, 8.1, 0.3, [[(f"{sh['at'][:8]}　{sh['title']}", {"size": 10.5, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
    ih = iw * sh["size"][1] / sh["size"][0]
    pic = s.shapes.add_picture(sh["file"], Inches(4.85), Inches(y + 0.32), width=Inches(iw), height=Inches(ih))
    pic.name = f"提醒的網頁截圖 {k + 1}"
    pic._element.nvPicPr.cNvPr.set("descr", f"harness 網頁，{sh['at'][:8]}：" + "／".join(x.replace(chr(10), " ") for x in sh["page"]))
    pic.line.color.theme_color = T.ACCENT_5
    pic.line.width = Pt(0.75)
    if k == 1:
        y_note = y + 0.32
    y += 0.32 + ih + 0.12
text(s, 4.85 + wide + 0.15, y_note, 8.1 - wide - 0.15, y - y_note - 0.12,
     [[("怎麼拍的：", {"size": 9.5, "bold": True}),
       (f"跟第 8 站一樣照紀錄重播進真的網頁，在 {WR['clicked'][:8]} 前後按「提醒我」、點「{WR['text']}」，用無頭的 Chrome 拍；不是畫的。", {"size": 8.5})],
      [("到了：", {"size": 9.5, "bold": True}), ("另外一則只出現一次；進度下面那一行變成打勾與幾點到。", {"size": 8.5})],
      [("實際跑：", {"size": 9.5, "bold": True}), (f"網頁跟著跑點的同一個，從事件到網頁讀到 {WR['lag']:.2f} 秒（怎麼量的（提醒））。", {"size": 8.5})]],
     fill=T.ACCENT_3, tint=0.9, after=4, name="怎麼拍的")

# ---------------------------------------------------------------- 第 9 站：用說的設（〈st4r2〉；再量的第一次照紀錄重播進真的網頁，AI 那一步用那一次存的回答）
SY = D["say"]
SH = SY["shots"]
s = station(9, f"追蹤中在對話框打「/remind <一句話>」（用自己的話說的，AI 挑手冊的〈到了叫我〉、程式照做；量的時候網頁跟著跑時打「/remind {SY['said']}」，sim.py run s1 --say）",
            [(R["track.run_remind"], "run_remind：技能 remind，「/remind」後面那一句照原話"),
             (R["tracking.Board.asks"], "Board.asks：在追的每一包卡上的時機，每一個帶按鈕上的字"),
             (R["tracking.narrow"], "narrow：程式先對（只認按鈕上的字）"),
             (R["track.ask"], "Service.ask：剩一個程式挑；剩好幾個或一個都沒對到才叫 AI（下一張）"),
             (R["tracking.hint"], "hint：叫了 AI 的附一行照卡的通用說法"),
             (R["index.showAsk"], "showAsk：「對嗎？」那一則與一排按鈕"),
             (R["track._keep"], "_keep：每一句存一筆（列的、對到的字、AI 的理由、按了什麼、版本）")],
            [(DOC["card_remind"], f"流程卡的「提醒：{'、'.join(RM['steps'])}」（能挑的只有卡上的）"), (DOC["hear_md"], "給 AI 的字（下一張）"),
             (DOC["rules_st4r2"], "用說的設的規則（跑之前寫）")],
            "人按「對」→ 跟點按鈕同一條路（Service.remind，帶這一筆的編號）；到了另外一則，最後附「｜你說：「那一句」」",
            ["說得清楚的（例「/remind FL取貨 到站」）程式自己對到一個，不叫 AI、直接問「對嗎？」"], suffix="：用說的設", actor="AI")
steps_box(s, 1.3, ["程式先對：那一句裡有沒有按鈕上的字（包的名字、第幾站、幾號點、站名、卡上的步驟）；剩一個就是它，不叫 AI",
                   f"這一次「{SY['said']}」" + (f"對到「{'、'.join(SY['runs'][0]['found'])}」、還剩 {len(SY['lines'])} 個" if SY["runs"][0]["found"] else "一個字都沒對到")
                   + f" → 叫 AI 從程式列的 {len(SY['lines'])} 個時機挑一個或說「沒有」（只能回列的編號；實際跑三次都挑「{SY['runs'][0]['pick']}」）",
                   "對話裡一則「我會在…時提醒你。對嗎？」，輸入框上面［對］與其他還沒到的；挑錯了直接點對的",
                   "按了才等；到了另外一則，最後附人說的那一句（原話照抄，不經過 AI）"], 1.25, size=9.5)
y = 1.3 + 0.3 + 1.25 + 0.1
text(s, 4.85, y, 8.1, 0.28, [[(f"{SH['at'][:8]}　打了之後（照 {SY['runs'][0]['run']} 那一次重播進真的網頁；AI 那一步用那一次存的回答，不是畫的）",
                               {"size": 9.5, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
y += 0.3
AR = SH["arrived"]
iw = fit([{"size": x} for x in (*SH["sizes"], AR["size"])], 5.55, 7.02 - y - 0.48)      # 三張同一個比例
ih = iw * SH["sizes"][0][1] / SH["sizes"][0][0]
pic = s.shapes.add_picture(SH["card"], Inches(4.85), Inches(y), width=Inches(iw), height=Inches(ih))
pic.name = "用說的設：對話裡那兩則"
pic._element.nvPicPr.cNvPr.set("descr", "harness 網頁：" + "／".join(x.replace(chr(10), " ") for x in SH["page"]))
rows = [["實際跑（26b）", "打了到「對嗎？」", "到了到網頁"]] + [[r["run"][9:11] + ":" + r["run"][11:13], f"{r['ask_ms'] / 1000:.2f} 秒", f"{r['lag']:.2f} 秒"]
                                                             for r in SY["runs"]]
table(s, 10.55, y, 2.4, rows, [0.72, 0.9, 0.78], size=7.5, h_row=0.32, head_h=0.36)
y += ih + 0.08
bw = iw * SH["sizes"][1][0] / max(SH["sizes"][0][0], AR["size"][0])
bh = bw * SH["sizes"][1][1] / SH["sizes"][1][0]
pic = s.shapes.add_picture(SH["bar"], Inches(4.85), Inches(y), width=Inches(bw), height=Inches(bh))
pic.name = "用說的設：輸入框上面那一排"
pic._element.nvPicPr.cNvPr.set("descr", SH["head"] + "／".join(SY["runs"][0]["buttons"]))
y += bh + 0.1
text(s, 4.85, y, 8.1, 0.28, [[(f"{AR['at'][:8]}　按了對、車到第 2 站：另外一則，最後附人說的那一句", {"size": 9.5, "bold": True, "color": T.ACCENT_1})]],
     margin=0.02, check=False)
y += 0.3
ah = min(7.02 - y, iw * AR["size"][1] / AR["size"][0])
pic = s.shapes.add_picture(AR["file"], Inches(4.85), Inches(y), width=Inches(ah * AR["size"][0] / AR["size"][1]), height=Inches(ah))
pic.name = "用說的設：到了那一則"
pic._element.nvPicPr.cNvPr.set("descr", "harness 網頁：" + AR["page"][-1].replace(chr(10), " "))
for sh_ in list(s.shapes)[-4:]:
    if sh_.shape_type == 13:
        sh_.line.color.theme_color = T.ACCENT_5
        sh_.line.width = Pt(0.75)

# ---------------------------------------------------------------- 第 9 站：用說的設——AI 收到什麼、回什麼
props = SY["schema"]["properties"]
s = station(9, "程式對不出是哪一個時（剩好幾個或一個字都沒對到）才叫；用網頁選的模型（量的時候 26b）",
            [(R["hear.pick"], "hear.pick：組兩則、叫模型、只收列的編號或「沒有」"),
             (R["schemas.hear_schema"], "hear_schema：回覆格式（只有 reason、pick 兩格）"),
             (R["track._line"], "_line：給 AI 看的一行（一定寫那一包的名字）")],
            [(DOC["hear_md"], "prompts/harness/hear.md 的〈system〉〈user〉兩則（{名稱} 是程式填的）")],
            "pick 的編號 → 程式拿那一行的時機（字是程式寫的）放進「對嗎？」；reason 照寫在「（AI：…）」給人看；挑不出來（不是 JSON、連不到）當成沒有，照樣列按鈕",
            [f"AI 只看到這兩則（{len(SY['system']) + len(SY['user'])} 個字）：看不到資料庫、對話紀錄、別的提醒", f"給 AI 的字的版本 {SY['version']}（每一筆都記著）"],
            suffix="：AI 收到什麼、回什麼", actor="AI")
text(s, 4.85, 1.3, 8.1, 0.3, [[("AI 收到的（兩則）", {"size": 11, "bold": True, "color": T.ACCENT_2})]], margin=0.02, check=False)
body = [[("〈system〉prompts/harness/hear.md 照原文", {"size": 8.5, "bold": True, "color": T.ACCENT_4})]]
body += [[(x, {"size": 8.5})] for x in SY["system"].split("\n") if x.strip()]
body += [[("〈user〉範本的字是黑的；藍的是程式填的，紅的是人說的", {"size": 8.5, "bold": True, "color": T.ACCENT_4})]]
for x in SY["user"].split("\n"):
    if not x.strip():
        continue
    if x.startswith("人說的話："):
        body.append([("人說的話：", {"size": 8.5}), (x[len("人說的話："):], {"size": 8.5, "bold": True, "color": T.ACCENT_6})])
    elif re.match(r"\d+\. ", x):
        body.append([(x, {"size": 8.5, "color": T.ACCENT_1, "bold": x.startswith(f"{SY['picked']}. ")})])
    else:
        body.append([(x, {"size": 8.5})])
text(s, 4.85, 1.6, 8.1, 3.15, body, size=8.5, fill=T.ACCENT_2, tint=0.93, after=1, spacing=1.0, name="AI 收到的")
text(s, 4.85, 4.85, 3.95, 0.3, [[("回覆格式（只能照這兩格回）", {"size": 11, "bold": True, "color": T.ACCENT_2})]], margin=0.02, check=False)
rows = [["格", "只能填", "程式拿去做什麼"],
        ["reason", "一句話", "照寫在「（AI：…）」給人看"],
        ["pick", "、".join(props["pick"]["enum"]), "編號 → 那一行的時機；「沒有」→ 照實說、列按鈕"]]
table(s, 4.85, 5.15, 3.95, rows, [0.65, 1.2, 2.1], size=8, h_row=0.42, head_h=0.3)
text(s, 9.0, 4.85, 3.95, 0.3, [[("AI 回的（錄的那一次）", {"size": 11, "bold": True, "color": T.ACCENT_2})]], margin=0.02, check=False)
text(s, 9.0, 5.15, 3.95, 1.85,
     [[("pick：", {"size": 9, "bold": True}), (f"{SY['picked']}（{SY['lines'][SY['picked'] - 1]}）", {"size": 9, "color": T.ACCENT_1})],
      [("reason：", {"size": 9, "bold": True}), (SY["runs"][0]["reason"], {"size": 9})],
      [(f"{SY['runs'][0]['run']}，叫到回來 {SY['runs'][0]['ask_ms']} 毫秒（26b）；另外兩次挑的一樣。", {"size": 8, "color": T.TEXT_2})]],
     fill=T.ACCENT_2, tint=0.9, after=3, name="AI 回的")


# ---------------------------------------------------------------- 第 8 站的例外：資料庫重建了也接著追（〈st4d〉，正式跑的那一次）
RB = D["rebuild"]
s = station(8, f"每秒讀之前：先問讀到的那一號還是不是原來那一筆（量的時候：第 1 站到站之後把資料庫的容器連資料刪掉重建，{RB['run']}）",
            [(R["tracking.Board._moved"], "_moved：讀到的那一號還在不在、時間一不一樣"),
             (R["eventdb.upto"], "upto：編號不大於那一號的最後一筆（照編號往回找一筆）"),
             (R["walker.Walker.reset"], "reset：說一次，之後從新的資料庫照新的編號讀"),
             (R["walker._ident"], "_ident：同一筆再讀到不再留（時間、哪個程式、原文都一樣）"),
             (R["tracking.tick"], "tick：讀不到事件資料庫時，車的位置與進度照樣寫"),
             (R["tracking.resume"], "resume：重新開照存檔接著追，不回資料庫重讀"),
             (R["sim.rebuild_db"], "rebuild_db：量的時候刪掉、重建資料庫的容器（量法，不是產品）")],
            [(DOC["rules_st4d"], "規則 1～5（跑之前寫）")],
            "對話裡另外一則「⚠ 資料庫重建」，只說一次；之後照新的編號追到完成；存檔多記這一包自己的紀錄（rows.jsonl），重新開不回資料庫重讀",
            ["唯讀帳號要照部署的方式重建；在那之前網頁上方照實說「讀不到事件資料庫」"], suffix="：資料庫重建了也接著追")
rows = [["從刪掉起", f"發生什麼（{RB['run']} 那一次；追蹤說的照原文）"]]
timeline = ([(0.0, [(f"把資料庫的容器連資料刪掉（{RB['removed'][:8]}；舊的資料庫寫到第 {RB['before']} 號、追蹤讀到第 {RB['read']} 號）", {})]),
             (RB["ready"], [("調度系統自己重新連上、建好資料表；暫存在記憶體的照原本的時間、新的編號寫進去", {})]),
             (RB["reader"], [("唯讀帳號照部署的方式建好（在這之前 harness 讀不到）", {})])]
            + [(n["s"], [(n["kind"] + "　", {"bold": True}), (n["text"], {})]) for n in RB["notices"]])
for sec, cell in sorted(timeline, key=lambda x: x[0]):
    rows.append([f"{sec:g} 秒", cell])
table(s, 4.85, 1.3, 8.1, rows, [0.85, 7.25], size=8, h_row=0.4, head_h=0.28)
y = 1.3 + 0.28 + 0.4 * (len(rows) - 1) + 0.15
seq = " → ".join(f"{x['s']:g} 秒「{x['tail']}」" for x in RB["outage"])
text(s, 4.85, y, 8.1, 7.05 - y,
     [[(f"讀不到的那 {RB['blind_s'][1] - RB['blind_s'][0]:.1f} 秒：", {"size": 10, "bold": True}),
       (f"網頁上方寫「讀不到事件資料庫」，進度那一則的「車在哪」照樣更新：{seq}。", {"size": 9})],
      [("多快：", {"size": 10, "bold": True}),
       (f"唯讀帳號建好之後，追蹤 {soon(RB['reset_lag'])}、網頁 {soon(RB['web_reset_lag'])}說「資料庫重建」；之後每一步最慢 {RB['worst']}、{RB['web_worst']} 秒，追到完成。"
        f"網頁讀了 {RB['polls']} 次，每一次都跟存檔一樣；讀不到 {RB['blind']} 次，都在重建的時候。", {"size": 9})],
      [("錄過的每一次：", {"size": 10, "bold": True}),
       (f"{RB['replayed']['runs']} 次的紀錄改成從 1 重新編號再重播，都說一次（{RB['replayed']['lag'][0]}～{RB['replayed']['lag'][1]} 秒）；"
        f"重建的時候沒在跑、之後才重新開的 {RB['replayed']['restart'][0]}～{RB['replayed']['restart'][1]} 秒；其他的通知跟沒改號的一樣。", {"size": 9})]],
     fill=T.ACCENT_3, tint=0.9, after=4, name="讀不到的那幾秒")

# ---------------------------------------------------------------- 怎麼量
section_mark("怎麼量、還沒做的")
s = content("怎麼量的（位置）：規則跑之前寫，三次都要達到")
rules = [("1 跟系統自己記的對得上", "每一秒的句子跟照流程卡切的段對：停在出發點、往這一站的路上、停在這一站；工作：配到車之前與完成之後沒有，中間要說到這一包"),
         ("2 不編", "句子裡的點、路段、區域、禁行區都在那一份拓樸，名字一樣；評測從句子讀回來核對"),
         ("3 每一台都有", "資源監控列的每一台、每一秒都有一句（還沒回報過的照實說）"),
         ("4 字從字典來", "資源類型、工位功能、進入的順序、區域種類是字典的說法"),
         ("5 通用", "假的第二個系統（倉庫：欄位名都不一樣）照它的讀法寫出一樣格式的句子；agent_core 沒有調度系統的名稱"),
         ("6 離線測試", "改之前、改之後完整的離線測試全過"),
         ("7 三次", "S1 跑三次都達到才算穩，再請你決定")]
y = 1.3
for a, t in rules:
    text(s, 0.4, y, 2.6, 0.5, [[(a, {"size": 10, "bold": True})]], fill=T.ACCENT_3, tint=0.85, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 3.1, y, 4.2, 0.5, [t], size=8.5, anchor=MSO_ANCHOR.MIDDLE, name=a)
    y += 0.56
rows = [["那一次", "事件", "流程卡", "跟著讀", "每秒一句：錄／對了／切換前後／回報前", "對不上"]]
for r in D["runs"]:
    rows.append([r["run"], str(r["events"]), r["flow_at"], f"{r['read_rows']} 筆", f"{r['watched']}／{r['judged']}／{r['skipped']}／{r['unseen']}", str(r["problems"])])
table(s, 7.5, 1.3, 5.45, rows, [1.45, 0.55, 0.65, 0.75, 1.5, 0.55], size=8, h_row=0.45)
seg_rows = [["每一段對了幾句"] + [r["run"][-6:] for r in D["runs"]]]
for k, sg in enumerate(D["runs"][0]["segments"]):
    kind, node = sg[0].split()
    seg_rows.append([f"停在 {node} 號點" if kind == "at" else f"往 {node} 號點的路上"] + [str(r["segments"][k][1]) for r in D["runs"]])
table(s, 7.5, 3.3, 5.45, seg_rows, [2.0, 1.15, 1.15, 1.15], size=8.5, h_row=0.33)
text(s, 0.4, 5.62, 12.55, 1.35,
     [[("同一次同時量四件事：", {"size": 10.5, "bold": True}),
       (f"位置（這一張）、追蹤與網頁上看到的、提醒（後面兩張）。用的是現在這一版調度系統（{C['src']}）。", {"size": 9.5})],
      [("量的時候抓到、已經改好的：", {"size": 10.5, "bold": True}),
       ("① 開跑最前面兩秒系統也還不知道車在哪，從第一次收到這台車的回報起才判；從沒回報過的車照實說「還沒收過它的回報」。"
        "② 兩站之間的那 2 秒原本寫「手上沒有工作」，改成照系統的欄位說保留給這一包（第 6 站最後一張）。", {"size": 9.5})]],
     fill=T.ACCENT_5, tint=0.9, after=3, name="改過")

# ---------------------------------------------------------------- 怎麼量的（追蹤）
RR, RP = RM["runs"], RM["replayed"]
s = content(f"怎麼量的（追蹤）：規則跑之前寫，重播 {RP['runs']} 次、實際跑三次")
rules = [("1 每一步對（重播）", "錄過的每一次照紀錄的時間重播：照卡走的跟整份紀錄一樣；到過的步驟只多不少，每一步都出現、時間一樣"),
         ("2 準即時（實際跑）", "每一步從事件到那一行寫上最慢 3 秒；做完的通知也是"),
         ("3 只說一次", "做完只說一次、之後沒有新的進度；半路丟掉、從存檔重新開，通知與最後一則跟沒停過的一樣"),
         ("4 不編", "名字、站數、每一站、步驟名、秒數、車的位置，每一則讀回來跟紀錄、拓樸、資源監控對"),
         ("5 通用", "假的倉庫系統（訂單：收單 → 揀貨 → 裝箱 → 出貨）用同一份程式；agent_core 沒有調度系統的名稱"),
         ("6 不用 AI", "重播、實際跑、自我測試都在模型連不到的情況下跑"),
         ("7 只在追的時候讀網頁", "第一次讀在開始追之後、最後一次在走完之前"),
         ("8 離線測試", "改之前、改之後完整的離線測試全過")]
y = 1.3
for a, t in rules:
    text(s, 0.4, y, 2.3, 0.6, [[(a, {"size": 10, "bold": True})]], fill=T.ACCENT_3, tint=0.85, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 2.8, y, 4.5, 0.6, [t], size=9.5, anchor=MSO_ANCHOR.MIDDLE, name=a)
    y += 0.68
rows = [["實際跑的那一次", "進度", "每一步（秒）", "做完的通知", "送出到開始", "讀網頁", "重播／重新開"]]
for r in D["track_runs"]:
    rows.append([r["run"], f"{r['progress']} 則", f"{r['best']:.2f}～{r['worst']:.2f}", f"晚 {r['done_lag']:.2f} 秒", f"{r['start']:.2f} 秒", f"{r['reads']} 次",
                 f"{r['replay']} 則／{'一樣' if r['restart_same'] else '不一樣'}"])
table(s, 7.5, 1.3, 5.45, rows, [1.35, 0.55, 0.85, 0.75, 0.7, 0.6, 0.65], size=8, h_row=0.5)
rp_ = [r["replay"] for r in D["track_runs"]]
text(s, 7.5, 3.6, 5.45, 2.3,
     [[("怎麼讀這張表：", {"size": 10.5, "bold": True})],
      [("每一步（秒）：", {"size": 9.5, "bold": True}), ("從系統記下那一步，到那一行進度寫上它，最快到最慢。", {"size": 9.5})],
      [("重播：", {"size": 9.5, "bold": True}),
       (f"同一份紀錄照原本的時間再餵一次，進度 {'～'.join(dict.fromkeys(str(x) for x in (min(rp_), max(rp_))))} 則，每一則都對；半路丟掉、從存檔接著追，說的也一樣。", {"size": 9.5})],
      [("人在網頁上看到的（同一次）：", {"size": 9.5, "bold": True}), ("第 8 站〈網頁上長這樣〉那一張的表。", {"size": 9.5})]],
     fill=T.ACCENT_5, tint=0.9, after=4, name="重播")

# ---------------------------------------------------------------- 怎麼量的（提醒）
s = content(f"怎麼量的（提醒）：規則跑之前寫，重播 {RP['runs']} 次、實際跑三次")
rules = [("1 每一個都等得到（重播）", "錄過的每一次照紀錄的時間重播，開始追就把列出來的都點上：每一個說一次，跟進度第一次有那一步同一次讀"),
         ("2 準即時（實際跑）", "網頁跟著跑時點「第 2 站到站」：從事件到網頁讀的狀態裡出現最慢 3 秒"),
         ("3 只說一次", "中途重新開、重新整理網頁、伺服器重新啟動都不重複；取消的、停止追蹤的不說"),
         ("4 等不到照實說", "紀錄改成第 1 站到站之後取消：還在等的各說一次「沒等到」、寫停在哪；過了才點的直接說"),
         ("5 選項是程式列的", "按鈕的字跟程式列的一樣、只列還沒到的；卡上沒寫「提醒」的不列"),
         ("6 通用、不用 AI", "假的倉庫訂單照自己的卡（「提醒：揀貨、裝箱」）設、等、說；全部在模型連不到時跑"),
         ("7 網頁本身", "無頭的 Chrome 按「提醒我」→ 點一個 → 到了另外一則；按「不用了」的不說"),
         ("8 離線測試", "改之前、改之後完整的離線測試全過；新的測試在原本的程式上都失敗")]
y = 1.3
for a, t in rules:
    text(s, 0.4, y, 2.3, 0.46, [[(a, {"size": 9.5, "bold": True})]], fill=T.ACCENT_3, tint=0.85, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 2.8, y, 4.5, 0.46, [t], size=8.5, anchor=MSO_ANCHOR.MIDDLE, name=a)
    y += 0.51


def counted(statuses):
    got = {}
    for v in statuses.values():
        got[STATUS.get(v, v)] = got.get(STATUS.get(v, v), 0) + 1
    return "、".join(f"{k} {n}" for k, n in got.items())


rows = [["實際跑的那一次", "網頁點的「第 2 站到站」", "追蹤那一條", "重播（秒）", "重新開", "改成取消"]]
for r in RR:
    rows.append([r["run"], f"{r['web_lag']:.2f} 秒", f"{r['said']}／{r['set']} 說了，{r['live'][0]:.2f}～{r['live'][1]:.2f} 秒",
                 f"{r['replay'][0]:.2f}～{r['replay'][1]:.2f}", "一樣" if r["restart_same"] else "不一樣", counted(r["cancel"])])
table(s, 7.5, 1.3, 5.45, rows, [1.2, 0.8, 1.15, 0.65, 0.5, 1.15], size=8, h_row=0.5)
bad = [f"{x[9:11]}:{x[11:13]}" for x in RP["live_bad"]]
text(s, 7.5, 3.65, 5.45, 1.65,
     [[(f"錄過的 {RP['runs']} 次重播：", {"size": 9.5, "bold": True}),
       (f"{RP['first'][4:6]}-{RP['first'][6:8]} {RP['first'][9:11]}:{RP['first'][11:13]} 起有追蹤的每一次，含上面三次。{RP['said']}／{RP['set']} 個都說一次，"
        f"從事件到說 {RP['lag'][0]:.2f}～{RP['lag'][1]:.2f} 秒；中途重新開說的一樣；改成取消的那一次 {RP['runs']} 次都對。", {"size": 9})],
      [("看到的：", {"size": 9.5, "bold": True}),
       (f"{'、'.join(bad)} 那 {len(bad)} 次實際跑那一段照舊報當時量的程式的錯（追蹤第一輪，本來就不算）；提醒的部分都對。" if bad else "都對。", {"size": 9})]],
     fill=T.ACCENT_5, tint=0.9, after=3, name="重播")
on_way = [r for r in RR if "路上" in r["tail"]["track"]]
text(s, 0.4, 5.5, 12.55, 1.47,
     [[(f"到站的提醒，實際跑三次有 {len(on_way)} 次寫「在路上」：", {"size": 10.5, "bold": True})],
      [(f"「｜」後面那一段照調度系統自己的網頁寫（狀態記憶），網頁比事件晚（多快那一張：網頁的資料讀到時已經過了中位 {SP['age_s'][0]:g} 秒、最多 {SP['age_s'][1]:g} 秒）。"
        f"例：「{RR[0]['web']} ✓…｜{RR[0]['tail']['track']}」；追蹤、網頁兩條一樣。追蹤的進度本來就這樣寫，提醒是人特別要的那一刻，比較顯眼。", {"size": 9.5})],
      [("待辦 #85：", {"size": 10, "bold": True}), ("做位置的下一段時一起想（位置比那一步舊的時候怎麼寫）；追蹤的通知一起改。", {"size": 9.5})]],
     fill=T.ACCENT_6, tint=0.92, after=3, name="在路上")

s = content(f"怎麼量的（用說的設）：{SY['sentences']} 句、{len(SY['evals'])} 個模型各 {SY['evals'][0]['times']} 次，答案跑之前寫")
rules = [("AI 挑得對", f"{SY['sentences']} 句 {len(SY['kinds'])} 類（{'、'.join(SY['kinds'])}），答案跑之前寫在 remind_ask.json；主力 26b 每一句每一次都要對"),
         ("夠快", "程式對到的 1 秒內；叫 AI 的 26b 最慢 10 秒（e4b 照實記）"),
         ("附原話、只說一次", "錄過的每一次重播改成用說的設：每一個都說一次、附原話；重新開不重複"),
         ("準即時", "模擬實際跑三次（26b）打一句要叫 AI 的、按對：從事件到網頁最慢 3 秒"),
         ("其他（離線量）", "對得到的不叫 AI；按了才等；每一句存一筆；假的倉庫訂單一樣用")]
y = 1.3
for a, t in rules:
    text(s, 0.4, y, 2.0, 0.56, [[(a, {"size": 9.5, "bold": True})]], fill=T.ACCENT_3, tint=0.85, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 2.5, y, 4.4, 0.56, [t], size=8.5, anchor=MSO_ANCHOR.MIDDLE, name=a)
    y += 0.62
rows = [["類"] + [e["model"] for e in SY["evals"]]]
for kind in SY["kinds"]:
    rows.append([kind] + [f"{e['kinds'][kind][0]}／{e['kinds'][kind][1]}" for e in SY["evals"]])
rows.append([[("全部", {"bold": True})]] + [[(f"{e['ok']}／{e['n']}", {"bold": True})] for e in SY["evals"]])
rows.append(["叫 AI 的（中位／最慢）"] + [f"{e['ai_ms'][0]:.0f}／{e['ai_ms'][1]} 毫秒" for e in SY["evals"]])
rows.append(["程式對到的（最慢）"] + [f"{e['prog_ms']} 毫秒" for e in SY["evals"]])
table(s, 7.1, 1.3, 5.85, rows, [2.25] + [3.6 / len(SY["evals"])] * len(SY["evals"]), size=8.5, h_row=0.33, head_h=0.3)
miss = [f"{e['model']}：#{w['n']}「{w['said']}」{w['times']} 次都{w['why'].split('，', 1)[1]}（{w['why'].split('，', 1)[0]}）"
        for e in SY["evals"] for w in e["wrong"]]
yb = 1.3 + 0.3 + 0.33 * (len(rows) - 1) + 0.15
text(s, 7.1, yb, 5.85, 7.0 - yb,
     [[("挑錯的（照實記；不照結果改句子、答案或提示）：", {"size": 9.5, "bold": True})]] + ([[("・" + m, {"size": 8.5})] for m in miss] or [[("沒有。", {"size": 8.5})]])
     + [[("算穩：", {"size": 9.5, "bold": True}), ("主力 26b 每一句都對；e4b 照實記，以 26b 為主、它為輔。" if SY["evals"][0]["ok"] == SY["evals"][0]["n"] else "主力 26b 還有沒對的，上面照實列。", {"size": 8.5})]],
     fill=T.ACCENT_5, tint=0.9, after=3, name="挑錯的")
text(s, 0.4, 4.55, 6.5, 2.45,
     [[("怎麼量的：", {"size": 9.5, "bold": True}),
       ("evals/rmf_sim/remind_ask.py 走網頁同一條路（Service.ask），不經過主對話；三個世界：錄過的 S1（只追這一包）、同一份紀錄再做一包（兩包同時在追）——這兩個接上定期檢查，條件跟時機一起列（跟網頁一樣）、"
        "假的倉庫訂單（自己的卡，沒有條件）。每一句先看程式對不對得到，對不到才叫 AI；評只看挑的對不對。", {"size": 8.5})],
      [("「是不是剛好」拿掉了：", {"size": 9.5, "bold": True}),
       ("第一次量 AI 還要判「是不是剛好那一刻」，模型判不準（「把貨放好」算不算「做完」有兩種讀法）；使用者定了拿掉——人看得到挑的是哪一個，"
        "反正要按「對」。現在叫了 AI 的都附一行照卡的通用說法。", {"size": 8.5})],
      [("看紀錄：", {"size": 9.5, "bold": True}),
       ("每一次的結果在 evals/results/remind_ask_<時間>_<模型>/（report.md、runs.jsonl、每一句存的那一筆）；不進版控。", {"size": 8.5})]],
     fill=T.ACCENT_1, tint=0.94, after=3, name="怎麼量")

# ---------------------------------------------------------------- 多快
s = content("多快：問的當下幾毫秒就有句子，比實際晚的是系統自己")
text(s, 0.4, 1.3, 12.55, 0.75,
     [[(f"{P['snapshots']} 秒是什麼：", {"size": 11, "bold": True}),
       (f"S1 這一趟工作本身從送出到做完的長度。量的時候在這一趟裡每一秒寫一句拿去對（對了 {P['judged']} 句），不是寫一句要 {P['snapshots']} 秒。",
        {"size": 11})]], fill=T.ACCENT_6, tint=0.88, anchor=MSO_ANCHOR.MIDDLE, name="一趟多久")
lag = SP["lag_s"]
rows = [["哪一段", f"多久（三次，{SP['points']} 個時間點）", "誰的"],
        ["程式讀網頁一次（資源監控＋排程兩個網址）", f"中位 {SP['read_ms'][0]:.1f} 毫秒，最慢 {SP['read_ms'][1]:.1f} 毫秒", "程式"],
        ["程式寫句子（每一台一起寫）", f"中位 {SP['say_ms'][0]:.3f} 毫秒，最慢 {SP['say_ms'][1]:.3f} 毫秒（這台電腦重算）", "程式"],
        ["網頁那份資料讀到時已經過了多久（網頁自己給的 age_sec）", f"中位 {SP['age_s'][0]:g} 秒，最多 {SP['age_s'][1]:g} 秒",
         f"系統：資源監控每 {SP['rm_tick_s']:g} 秒重算、有變就發、至少每秒一次"],
        ["車的狀態變了到句子對上：車接下（開始往這一站走）", f"{lag['車接下'][0]:.1f}～{lag['車接下'][1]:.1f} 秒（{lag['車接下'][2]} 次）",
         "系統＋每秒才拍一次（最多多算 1 秒）"],
        ["車的狀態變了到句子對上：到站", f"{lag['到站'][0]:.1f}～{lag['到站'][1]:.1f} 秒（{lag['到站'][2]} 次）", "同上"]]
table(s, 0.4, 2.25, 12.55, rows, [4.9, 3.6, 4.05], size=9.5, h_row=0.5, head_h=0.35)
text(s, 0.4, 5.45, 12.55, 1.55,
     [[("所以：", {"size": 11, "bold": True}),
       (f"程式自己只多幾毫秒；比實際晚的 {LAG[0]:.1f}～{LAG[1]:.1f} 秒是調度系統自己的，人看網頁也一樣（網頁每 {SP['web_poll_s']:g} 秒重讀一次）。", {"size": 10.5})],
      [("經過 AI 的時候：", {"size": 11, "bold": True}),
       ("慢的是 AI（本機的模型要想好幾秒）。追蹤用狀態記憶（第 7 站）：有在追的時候每秒讀一次、記住每一台，進度直接拿；資料是幾點的也記著，太舊照實說。", {"size": 10.5})],
      [("怎麼算的：", {"size": 10, "bold": True}),
       ("每秒錄的 api/live.jsonl：相鄰兩次開始的時間差減 1 秒＝讀網頁花的；寫一句是 deck_data.py 照錄下來的每一秒重算（20 次取中位）；"
        "對上照量法同一種寫法；資源監控多久重算、網頁多久重讀照那一次建置的調度系統程式。", {"size": 9.5})]],
     fill=T.ACCENT_5, tint=0.9, after=4, name="所以")

# 新版調度系統給得出什麼（規劃書第 15 節，使用者 2026-12-25 第八十一次定的六層）：一層一列，每一層一個例子、現在做到哪
s = content("新版調度系統給得出什麼：六層，先做「讀」")
rows = [["層", "讀得到的（例）", "人會怎麼問", "現在"],
        [[("A 車", {"bold": True})], "在哪、在不在線、在做什麼；新版多了電量、充電中、速度", "「tb1 電量剩多少？」", "在哪、在做什麼、電量：手冊各有一節（電量是 #168 加的）"],
        [[("B 工作", {"bold": True})], "工作包走到哪、每一站、誰在做、誰送的、幾點做完", "「S1 到哪了？」", "走到哪、盯著、到站叫我：手冊有（調度系統自己開的去充電、回待命區也照卡走，12-31）；要改的回做不到"],
        [[("C 站與交通管制", {"bold": True})], "站能不能用、誰占、誰要來、排隊、管制區裡有誰", "「15 號點可以用了嗎？」", "站能不能用：手冊有一節"],
        [[("D 交通排程", {"bold": True})], "預計幾點到每一點、限速、誰讓誰", "「tb1 幾點到 15 號點？」", "幾點到：程式算；限速、誰讓誰還沒讀"],
        [[("E 系統與設定", {"bold": True})], "這次啟動的紀錄、自動調度的開關、系統參數、地圖版本", "「自動充電有開嗎？」", "健康檢查讀得到（讀法檔的查法 health，12-31）；自動調度的開關、系統參數還沒讀"],
        [[("F 要人處理的事", {"bold": True})], "停住、離線、故障、暫停派遣…每件的等級、從什麼時候、可以怎麼處理", "「現在有什麼要我處理的？」", "背景的定期檢查讀它：有新的、解除的說一則（第八十九次）；人問的手冊還沒有一節"]]
table(s, 0.4, 1.35, 12.55, rows, [2.0, 4.45, 2.75, 3.35], size=11.5, h_row=0.62, fills={(k, 0): (T.ACCENT_4, 0.9) for k in range(1, 7)})
text(s, 0.4, 5.95, 12.55, 0.85, [[("每一層的做法都一樣：", {"size": 12, "bold": True, "color": T.ACCENT_4}),
                                 ("一種問題＝一份讀法（從哪裡讀、欄位的意思）＋一節手冊（人會怎麼說、怎麼查）；程式不分是哪一種。", {"size": 12})],
                                [("調度系統沒有的", {"size": 12, "bold": True, "color": T.ACCENT_6}),
                                 ("（例：機器人回的交握只在 ROS 2）照實說「調度系統沒有提供」，不去別的地方翻。", {"size": 12})]],
     fill=T.ACCENT_4, tint=0.93, margin=0.14, after=3, anchor=MSO_ANCHOR.MIDDLE, check=False)

s = content("做到哪、接下來（順序是使用者 12-25、12-29 定的）")
items = [("已經做好的", "人問的事寫成手冊 8 節（車在哪、工作包走到哪、站能不能用、電量、到了叫我…），出事時怎麼查也 8 節；用自己的話說就好；背景盯著、到站叫你。", T.ACCENT_3),
         ("標準框架（12-29 起）", "技能、手冊、讀法照同一個格式（使用者 12-29 定的）：調度系統的 5 支換成技能檔；出事時怎麼查的每一步照「讀事件紀錄」從事件資料庫讀（12-30）；放上 AI 的清單試過，AI 幾乎不挑，拿掉了。", T.ACCENT_2),
         ("1 推來的事件（收起來）", "做到 AI 答卡片上的題目（④a），12-27 使用者決定停止：調度系統的網頁已經看得到；程式在 git 5a259be，能拿回來用的零件列在 doc/收起來的部分.md 第 4 節。", T.ACCENT_5),
         ("2 定期檢查（心跳）", "每 5 秒看「要人處理的事」（F 層），有新的、解除的才說（程式，有開關）；某個東西的現況、太久沒動、記了某一種事件，用點的加、用說的設（跟設提醒同一個入口，12-27）✓ → 之後接上操作。", T.ACCENT_6),
         ("3 讀更多", "照六層一層一層加、只讀：健康檢查（E 層）讀得到了；調度系統自己開的工作包照卡走（B 層，12-31）；接著把執行過程的畫面改清楚、第一關分清領域，標準框架做完再 C 管制區 → B 的其餘 → E → D。", T.ACCENT_6),
         ("其他記著的", "名字不在名單上由程式問是哪一個（#143）；兩台車搶同一個管制區，誰在等誰（#85）。", T.ACCENT_5)]
y = 1.3
for a, t_, color in items:
    text(s, 0.4, y, 2.4, 0.72, [[(a, {"size": 11, "bold": True, "color": color})]], fill=color, tint=0.85, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 2.9, y, 4.75, 0.72, [t_], size=10.5, anchor=MSO_ANCHOR.MIDDLE, name=a)
    y += 0.8
text(s, 7.8, 1.3, 5.15, 0.35, [[("AI 只在這幾種地方出手（規劃書第 0 節）", {"size": 12, "bold": True, "color": T.ACCENT_2})]], check=False)
ai = ["聽懂人說的：「tb1 在哪」「這包到哪了」「FR取貨 現在有車嗎」", "好幾台車、好幾件事同時發生：合成一件事說出來（誰在等誰）",
      "手冊沒寫的狀況：照文件找可能的原因，交給人看", "把程式列好的事實說成人好讀的話（不改事實）", "人要設定的背景提醒：聽懂了轉成程式等的那一步"]
text(s, 7.8, 1.7, 5.15, 2.2, [[(f"{k}. ", {"size": 10, "bold": True, "color": T.ACCENT_2}), (t, {"size": 10})] for k, t in enumerate(ai, 1)],
     fill=T.ACCENT_2, tint=0.92, after=5, name="AI")
text(s, 7.8, 4.05, 5.15, 0.9, [[("其他的（讀、查字典、照卡走、寫位置、追蹤、核對）都是程式：", {"size": 10, "bold": True}),
                               ("程式能確定的程式說，結果一致、查得到出處。", {"size": 10})]], fill=T.ACCENT_1, tint=0.92, name="程式")

# ---------------------------------------------------------------- 附錄
section_mark("附錄")
divider("附錄", ["這份簡報引用的程式與文件、怎麼重產"])
refs = sorted(CALLS, key=lambda v: (v.split(":")[0], int(v.split(":")[1]) if v.split(":")[-1].isdigit() else 0))
body = [[v, CALLS[v]] for v in refs if ":" in v and v.split(":")[-1].isdigit()]
PER = 17                                                           # 一張兩欄、一欄最多幾列
npages = -(-len(body) // (2 * PER))
size_ = -(-len(body) // npages)                                    # 每一張平均分
pages = [body[k:k + size_] for k in range(0, len(body), size_)]
for no, page in enumerate(pages, 1):
    s = content("這份簡報引用的程式" + (f"（{no}/{len(pages)}）" if len(pages) > 1 else ""))
    head, half = [["檔案:行號", "做什麼"]], -(-len(page) // 2)
    table(s, 0.4, 1.25, 6.15, head + page[:half], [2.75, 3.4], size=8, h_row=0.3)
    if page[half:]:
        table(s, 6.8, 1.25, 6.15, head + page[half:], [2.75, 3.4], size=8, h_row=0.3)
s = content("引用的文件、怎麼重產這份簡報")
DOC_NAMES = {"events_db": "讀法檔：讀事件資料庫", "places": "讀法檔：位置", "card": "流程卡〈工作包〉", "dict_events": "事件字典：事件",
             "dict_topology": "事件字典：拓樸欄位", "map_station": "資料地圖〈站〉", "map_zone": "資料地圖〈交通管制區〉", "map_occupancy": "資料地圖〈占用〉",
             "map_site": "資料地圖〈調度端的地圖〉", "rules_st3p": "位置第一段的規則與結果", "plan13": "規劃書第 13 節（位置）",
             "card_labels": "流程卡的一輪、名字、計畫", "rules_st4t": "追蹤第一段的規則", "results_st4t": "追蹤第一段的結果", "plan14": "規劃書第 14 節（追蹤）",
             "track": "讀法檔：追蹤（track 一節）", "rules_st4w": "追蹤第二段（網頁）的規則", "results_st4w": "追蹤第二段（網頁）的結果",
             "card_remind": "流程卡〈工作包〉的「提醒」一行", "rules_st4r": "提醒的草案與規則", "results_st4r": "提醒第一段的結果",
             "todo85": "待辦 #85：「車在哪」比那一步舊", "hear_md": "用說的設提醒：給 AI 的字", "rules_st4r2": "用說的設提醒：草案與規則",
             "remind_ask_json": "用說的設提醒：量的句子與答案", "rules_st4d": "資料庫重建也接著追：草案與規則"}
rows = [["文件:行號", "是什麼"]] + [[v, DOC_NAMES.get(k, k)] for k, v in D["docs"].items()]
table(s, 0.4, 1.25, 7.0, rows, [4.4, 2.6], size=7, h_row=0.2)
text(s, 7.6, 1.25, 5.35, 5.6,
     [[("docs/調度系統剪報/README.md 有完整的步驟。簡單說：", {"size": 11})],
      [("1. 用模擬調度系統錄（evals/rmf_sim/sim.py run s1）：三次一般的（RUNS，最後一次是 RUN）、三次用說的設（--say，SAY_RUNS）、一次資料庫重建（--rebuild，REBUILD_RUN），把 deck_data.py 上面的名字換掉", {"size": 10})],
      [("2. deck_data.py：用現在的程式重算（字典、流程卡、位置、追蹤與提醒的重播、改成取消的那一次、網頁的核對），跟那一次錄的對不上就停下來；網頁的截圖（追蹤兩張、提醒三張）由 web_shot.py 照紀錄重播進真的網頁拍（要有 Chrome）", {"size": 10})],
      [("3. build_deck.py：排成這份簡報", {"size": 10})],
      [("程式的做法或調度系統的版本改了，就重錄再重產；加一站照同一個版面加。", {"size": 10})]], after=8, name="重產")

resolve_links()
prs.save(OUT)


def patch(path):
    zin = zipfile.ZipFile(path)
    items = {n: zin.read(n) for n in zin.namelist()}
    zin.close()
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for name in [n for n in items if re.match(r"ppt/theme/theme\d+\.xml$", n)]:
        root = etree.fromstring(items[name])
        cs = root.find(f".//{a}clrScheme")
        cs.set("name", "調度系統剪報")
        for key, val in THEME.items():
            el = cs.find(f"{a}{key}")
            for ch in list(el):
                el.remove(ch)
            etree.SubElement(el, f"{a}srgbClr").set("val", val)
        fs = root.find(f".//{a}fontScheme")
        fs.set("name", "調度系統剪報")
        for kind in ("majorFont", "minorFont"):
            f = fs.find(f"{a}{kind}")
            f.find(f"{a}latin").set("typeface", FONT)
            f.find(f"{a}ea").set("typeface", FONT)
        items[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    p = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    root = etree.fromstring(items["ppt/presentation.xml"])
    ext_lst = root.find(f"{p}extLst")
    if ext_lst is None:
        ext_lst = etree.SubElement(root, f"{p}extLst")
    p14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
    ext = etree.SubElement(ext_lst, f"{p}ext")
    ext.set("uri", "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}")
    lst = etree.SubElement(ext, f"{{{p14}}}sectionLst", nsmap={"p14": p14})
    for name, ids in SECTIONS:
        sec_el = etree.SubElement(lst, f"{{{p14}}}section")
        sec_el.set("name", name)
        sec_el.set("id", "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "調度系統剪報/" + name)).upper() + "}")
        ids_el = etree.SubElement(sec_el, f"{{{p14}}}sldIdLst")
        for sid in ids:
            etree.SubElement(ids_el, f"{{{p14}}}sldId").set("id", str(sid))
    items["ppt/presentation.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in items.items():
            z.writestr(n, b)
    os.replace(tmp, path)


patch(OUT)
print(OUT, len(prs.slides._sldIdLst), "張")
for w_ in WARN:
    print("WARN", w_)
