"""流程剪報說明的簡報（python-pptx）：讀 deck_data.py 寫的 JSON，排成「一件事一站一站走」的投影片——每一站同一個版面：誰叫它、
讀了哪些文件、AI 收到的（照順序、每一塊多少字）、回覆格式、AI 回的、程式做了什麼；接著是那一站 AI 收到的全文（顏色標種類、編號標來源）。
不是專案的程式。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/流程剪報/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 流程剪報說明.pptx（附錄的拓樸圖用同一個資料夾的 知識拓樸.png）。
"""
import json
import os
import re
import sys
import uuid
import zipfile

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.dml import MSO_THEME_COLOR as T
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "流程剪報說明.pptx")
TOPO = os.path.join(HERE, "知識拓樸.png")
D = json.load(open(sys.argv[1], encoding="utf-8"))
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
# 字的種類（全文頁的顏色）與站的角色
CATC = {"tpl": T.ACCENT_3, "doc": T.ACCENT_4, "data": T.TEXT_1, "prog": T.ACCENT_1, "ai": T.ACCENT_2, "user": T.ACCENT_6}
CATN = {"tpl": "提示檔的字（prompts/，人寫的規則與標題）", "doc": "文件的內容（手冊、地圖、技能說明、事件目錄、長期記憶）",
        "data": "系統的紀錄（推來的、查到的行、技能跑出來的原文）", "prog": "程式寫的（標題、編號、算的值、核對的說明）",
        "ai": "AI 寫的（前一站或前一輪 AI 回的）", "user": "你說的話"}
ACTC = {"程式": T.ACCENT_1, "AI": T.ACCENT_2, "系統": T.ACCENT_5, "人": T.ACCENT_6}
ACTN = {"程式": "程式", "AI": "AI", "系統": "系統（調度系統）", "人": "你"}
ROLEN = {"system": "system（這一步的規則）", "user": "user", "assistant": "assistant（AI 回過的）"}
W, H = 13.333, 7.5
WARN = []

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


# ---------------------------------------------------------------- 字的寬度、折行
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
    """這個框在 size pt 時一行最多幾個單位（中文 2、英數 1）、最多幾行（偏保守）。"""
    return int((w - 2 * margin) * 144 / size * 0.92), int((h - 2 * margin) * 72 / (size * spacing))


def trunc(s, n):
    return s if len(s) <= n else s[:n] + "…"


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
    """items：每一段是字串，或 [(字, {size, bold, color, italic}) …]。"""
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


def rect(s, x, y, w, h, fill=None, tint=0.85, line=None, radius=0.06, shape=MSO_SHAPE.ROUNDED_RECTANGLE, dash=False, lw=0.75):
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
        if dash:
            r.line.dash_style = MSO_LINE_DASH_STYLE.DASH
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


def arrow(s, x1, y1, x2, y2, color=T.TEXT_2, width=1.5):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.theme_color = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    etree.SubElement(ln, qn("a:tailEnd")).set("type", "triangle")
    return c


def chip(s, x, y, w, h, label, color, size=12, tint=0.8):
    c = rect(s, x, y, w, h, color, tint, radius=0.5)
    paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(label, {"size": size, "bold": True, "color": color})]], align=PP_ALIGN.CENTER)
    return c


def table(s, x, y, w, rows, colw, size=11, h_row=0.34, head=True, fills=None):
    shape = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(h_row * len(rows)))
    tb = shape.table
    for k, cw in enumerate(colw):
        tb.columns[k].width = Inches(cw)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tb.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            tf = cell.text_frame
            tf.word_wrap = True
            paras(tf, [[(str(val), {"size": size, "bold": head and i == 0, "color": T.BACKGROUND_1 if head and i == 0 else T.TEXT_1})]], size)
            cell.fill.solid()
            if head and i == 0:
                cell.fill.fore_color.theme_color = T.TEXT_1
            elif fills and fills.get((i, j)) is not None:
                cell.fill.fore_color.theme_color = fills[(i, j)][0]
                cell.fill.fore_color.brightness = fills[(i, j)][1]
            else:
                cell.fill.fore_color.theme_color = T.BACKGROUND_1 if i % 2 else T.BACKGROUND_2
    return shape


# ---------------------------------------------------------------- 投影片與分節
SECTIONS = []
CUR = {"title": ""}


def section_mark(name):
    SECTIONS.append([name, []])


def track(slide):
    SECTIONS[-1][1].append(slide.slide_id)


def number(s):
    n = len(prs.slides._sldIdLst)
    text(s, W - 1.0, H - 0.36, 0.7, 0.28, [[(str(n), {"size": 9, "color": T.TEXT_2})]], align=PP_ALIGN.RIGHT, margin=0, check=False)


def content(title, actor=None, size=26, gray=False):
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
        chip(s, W - 2.35, 0.68, 1.95, 0.44, ACTN[actor], ACTC[actor], 13)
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


# ---------------------------------------------------------------- 每一條路上面那一排（這一站亮起來）
def minimap(s, walk, cur):
    sts = walk["stations"]
    gap, x0, y = 0.05, 0.4, 0.14
    w = (W - 0.8 - gap * (len(sts) - 1)) / len(sts)
    for st in sts:
        x = x0 + (st["n"] - 1) * (w + gap)
        on = st["n"] == cur
        c = rect(s, x, y, w, 0.34, ACTC[st["actor"]], 0.0 if on else 0.82, radius=0.3)
        paras(frame(c, 0.01, MSO_ANCHOR.MIDDLE), [[(f"{st['n']} {st['short']}", {"size": 8.5 if len(st["short"]) < 6 else 7.5, "bold": on,
                                                                                    "color": T.BACKGROUND_1 if on else ACTC[st["actor"]]})]],
              align=PP_ALIGN.CENTER)
    text(s, 0.4, 0.47, 8.0, 0.22, [[(f"{walk['title']}（{walk['case']}）", {"size": 8.5, "color": T.TEXT_2})]], margin=0, check=False)


# ---------------------------------------------------------------- 全文：一段一段排成彩色的行，再分頁
BODY = 9
HDR = {"size": 8.5, "bold": True, "color": T.ACCENT_5}
GRAYI = {"size": 8.5, "italic": True, "color": T.ACCENT_5}
_STYLES = {}


def body_style(c, label=None):
    return _STYLES.setdefault(("body", c, label), {"size": BODY, "color": CATC[c], "label": label})


def marker_style(n, c):
    return _STYLES.setdefault(("marker", n, c), {"size": 7, "bold": True, "color": CATC[c], "marker": n})


def layout(items, max_units):
    """items：[(字, 樣式)]（字裡的 \\n 是換行）→ 折好的每一行 [(字, 樣式)]；同一個樣式接在一起。"""
    out, width = [[]], 0.0
    for t, st in items:
        scale = st["size"] / BODY
        for ch in t:
            if ch == "\n":
                out.append([])
                width = 0.0
                continue
            u = units(ch) * scale
            if width + u > max_units and out[-1] and ch not in NO_START:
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


def seg_items(segs, legend, cap=None, where=""):
    """一則訊息的每一段 → [(字, 樣式)]：每個來源在這一則第一次出現的地方加一個小編號（legend：來源 → 編號；之後靠顏色）；
    省略的那一塊寫一行「跟第幾站一字不差」。cap：最多列幾行（太長的對話裡的執行結果），後面寫一行略了幾行、全文在哪。"""
    items, last, lines, marked = [], None, 0, set()
    for k, sg in enumerate(segs):
        if cap is not None and lines >= cap:
            rest = sum(x["t"].count("\n") for x in segs[k:]) + 1
            items.append((f"\n…（後面約 {rest} 行略；全文在 {where}）\n", GRAYI))
            return items
        key = sg["l"]
        if "ref" in sg:
            if items and not items[-1][0].endswith("\n"):
                items.append(("\n", GRAYI))
            items.append((f"〔{sg['l']}：跟{sg['ref']}一字不差，{sg['lines']} 行、{sg['n']:,} 字，略〕" + ("\n" if sg["nl"] else ""), GRAYI))
            last = None
            continue
        if key != last and key not in marked:
            if key not in legend:
                legend[key] = (len(legend) + 1, sg["c"])
            items.append((f"[{legend[key][0]}]", marker_style(legend[key][0], legend[key][1])))
            marked.add(key)
        last = key
        t = sg["t"]
        if cap is not None:
            lines += t.count("\n")
        items.append((t, body_style(sg["c"], key)))
    if items and not items[-1][0].endswith("\n"):
        items.append(("\n", body_style("tpl")))
    return items


def fulltext_items(st):
    """這一站 AI 收到的全文（新的那幾則、接在最後的目前狀態）與 AI 回的 → ([(字, 樣式)], legend)；沒有新的就是 (None, …)。"""
    ai, legend, items, new = st["ai"], {}, [], False
    where = st.get("saved") or "那一段的 job.json"
    briefs = [r for r in ai["input"] if r.get("brief")]
    for r in ai["input"]:
        role = ROLEN[r["role"]]
        if r.get("brief"):
            if r is briefs[0]:
                items.append((f"━━ 第 {briefs[0]['i']}～{briefs[-1]['i']} 則（{sum(x['n'] for x in briefs):,} 字）：中間 {len(ai['turns']) - 1} 輪，"
                               f"一輪一列見前一張表；全文在 {where}/job.json 的 messages\n", GRAYI))
            continue
        if "ref" in r:
            items.append((f"━━ 第 {r['i']} 則　{role}　{r['n']:,} 字　" + (f"跟{r['ref']}那一則一字不差，略" if r.get("same") else f"{r['ref']}列過，略") + "\n",
                          GRAYI))
            continue
        new = True
        items.append((f"━━ 第 {r['i']} 則　{role}　{r['n']:,} 字\n", HDR))
        cap = ai.get("cap") if r["role"] == "user" else None
        items += seg_items(r["segs"], legend, cap, f"{where} 的 messages 第 {r['i'] - 1} 則")
    tail = ai.get("tail")
    if tail:
        if "ref" in tail:
            items.append((f"━━ 接在最後一則後面：目前狀態　{tail['n']:,} 字　跟{tail['ref']}一字不差，略\n", GRAYI))
        else:
            new = True
            items.append((f"━━ 接在最後一則後面：目前狀態　{tail['n']:,} 字（不存進對話，每次送出時才接）\n", HDR))
            items += seg_items(tail["segs"], legend)
    if not new:
        return None, legend
    items.append((f"━━ AI 回的（{ai['ms'] / 1000:.1f} 秒）\n", HDR))
    items.append((ai["resp"] + "\n", body_style("ai")))
    return items, legend


LINE_PT = 10.6       # 全文頁一行的高度（固定點數：不管字型的行高，一頁排幾行就是幾行）


def page_text(s, x, y, w, h, lines):
    """折好的行（[(字, 樣式)]）寫進一個框，每一行固定高度 → 這一頁用到的編號。"""
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = frame(box, 0.08)
    used = []
    for j, ln in enumerate(lines):
        p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
        p.line_spacing, p.space_after = Pt(LINE_PT), Pt(0)
        for t, sty in (ln or [(" ", body_style("data"))]):
            r = p.add_run()
            r.text = t
            style(r, sty["size"], sty.get("bold", False), sty["color"], sty.get("italic", False))
            if sty.get("label") and sty["label"] not in used:
                used.append(sty["label"])
    return used


def page_lines(w, h, size=BODY):
    """這個框（字 size pt）一行幾個單位、放幾行（行高固定 LINE_PT；寬度留一點餘裕）。"""
    return int((w - 0.16) * 144 / size * 0.9), int((h - 0.16) * 72 / (LINE_PT * size / BODY))


def fulltext_pages(walk, st):
    items, legend = fulltext_items(st)
    if items is None:
        return
    tw, th = 9.35, 6.2
    mu, ml = page_lines(tw, th)
    lines = layout(items, mu)
    pages = [lines[i:i + ml] for i in range(0, len(lines), ml)]
    for k, page in enumerate(pages, 1):
        s = content(f"第 {st['n']} 站　{st['name']}：AI 收到的全文（{k}/{len(pages)}）", size=18, gray=True)
        minimap(s, walk, st["n"])
        used = page_text(s, 0.35, 1.2, tw, th, page)
        rows = [[("顏色＝字的種類", {"size": 9.5, "bold": True})]]
        rows += [[("■ ", {"size": 9, "color": CATC[c]}), (n, {"size": 7.5, "color": T.TEXT_1})] for c, n in CATN.items()]
        rows += [[(" ", {"size": 4})], [("[編號]＝這一段從哪裡來（這一頁有的）", {"size": 9.5, "bold": True})]]
        for lab in sorted(used, key=lambda x: legend[x][0]):
            n, c = legend[lab]
            rows.append([(f"[{n}] ", {"size": 8, "bold": True, "color": CATC[c]}), (lab, {"size": 7.5, "color": T.TEXT_1})])
        text(s, 9.85, 1.2, 3.15, 6.2, rows, size=8, fill=T.BACKGROUND_1, tint=0.0, line=T.ACCENT_5, margin=0.08, spacing=1.0, after=1.5,
             name="全文頁的來源")


# ---------------------------------------------------------------- 一站的版面
def doc_tag(path):
    for pre, tag in (("prompts/Memory.md", "長期記憶"), ("prompts/", "提示檔"), ("skills_system/handbooks", "手冊"), ("skills_system/maps", "地圖"),
                     ("skills_system/tools", "工具說明"), ("skills_system/SKILLS.md", "技能索引"), ("skills_system/", "技能說明"),
                     ("evals/incidents/triggers.json", "觸發表"), ("evals/incidents/events.json", "事件目錄"), ("evals/results", "紀錄")):
        if path.startswith(pre):
            return tag
    return "文件"


def box_height(rows, w, size):
    mu, _ = capacity(w, 10, size, 0.1, 1.05)
    n = sum(len(wrap("".join(t for t, _ in r), mu)) for r in rows)
    return n * size * 1.38 / 72 + 0.26


def left_column(s, st):
    """左邊三格：誰叫它、讀了哪些文件、交給下一站。"""
    x, w, y = 0.4, 4.2, 1.3
    rows = [[(st["when"], {"size": 10.5})]] + [[(c[0], {"size": 8, "color": T.ACCENT_1}), ("　" + c[1], {"size": 8.5, "color": T.TEXT_2})]
                                               for c in st["calls"]]
    h1 = box_height(rows, w, 10) + 0.3
    text(s, x, y, w, 0.3, [[("誰叫它、什麼時候", {"size": 11, "bold": True, "color": ACTC[st["actor"]]})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, h1 - 0.3, rows, size=10, fill=ACTC[st["actor"]], tint=0.9, after=2, name="誰叫它")
    y += h1 + 0.08
    reads = st["reads"] or [["（這一站不讀文件）", ""]]
    rows = [[(r[0], {"size": 8.5, "bold": True, "color": T.ACCENT_3 if r[0].startswith("prompts") else T.ACCENT_4})]
            + ([("　" + r[1], {"size": 8.5, "color": T.TEXT_2})] if r[1] else []) for r in reads]
    h2 = box_height(rows, w, 9) + 0.3
    text(s, x, y, w, 0.3, [[("讀了哪些文件（不是程式）", {"size": 11, "bold": True, "color": T.ACCENT_4})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, h2 - 0.3, rows, size=9, fill=T.ACCENT_4, tint=0.92, after=2, name="讀了哪些文件")
    y += h2 + 0.08
    rows = [[(st["out"], {"size": 10.5})]] + [[("※ " + n, {"size": 8.5, "color": T.TEXT_2})] for n in st.get("notes") or []]
    h3 = min(box_height(rows, w, 10.5) + 0.3, 7.05 - y)
    text(s, x, y, w, 0.3, [[("交給下一站", {"size": 11, "bold": True, "color": T.TEXT_1})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, h3 - 0.3, rows, size=10, fill=T.ACCENT_5, tint=0.85, after=2, name="交給下一站")
    if st.get("saved"):
        text(s, x, 7.12, 8.6, 0.24, [[("存在：" + st["saved"], {"size": 7.5, "color": T.TEXT_2})]], margin=0, check=False)


def anatomy_rows(ai):
    """AI 收到的：照送出的順序一則一列（新的那幾則再分每一塊的字數）；則數多時，第一則 user 之後的全部併成一列。"""
    rows = [[(f"AI 收到的（照送出的順序，一共 {ai['total']:,} 字）", {"size": 10.5, "bold": True, "color": T.ACCENT_2})]]
    many = len(ai["input"]) > 6
    pending = []

    def flush():
        if pending:
            a, b = pending[0]["i"], pending[-1]["i"]
            what = "中間每一輪（一輪一列見後面的表）" if any(r.get("brief") for r in pending) else "前面列過"
            rows.append([((f"第 {a} 則" if a == b else f"第 {a}～{b} 則") + f"　{what}（{sum(r['n'] for r in pending):,} 字）",
                          {"size": 8.5, "color": T.ACCENT_5})])
            pending.clear()
    first_user = next((r["i"] for r in ai["input"] if r["role"] == "user"), 0)
    for r in ai["input"]:
        if many and (r.get("brief") or "ref" in r or r["i"] > first_user + 1):
            if "segs" in r and r["i"] > first_user and not r.get("brief"):
                flush()
                rows.append([(f"第 {r['i']} 則 {r['role']}　{r['n']:,} 字（全文在後面）", {"size": 9, "bold": True, "color": T.TEXT_1})])
                continue
            pending.append(r)
            continue
        if "ref" in r:
            rows.append([(f"第 {r['i']} 則 {r['role']}　{r['n']:,} 字　", {"size": 9, "bold": True, "color": T.ACCENT_5}),
                         (("跟" + r["ref"] + "一樣" if r.get("same") else r["ref"] + "列過"), {"size": 8.5, "color": T.ACCENT_5})])
            continue
        flush()
        rows.append([(f"第 {r['i']} 則 {r['role']}　{r['n']:,} 字", {"size": 9, "bold": True, "color": T.TEXT_1})])
        cats = {}
        for sg in r["segs"]:
            cats.setdefault(sg["k"], {}).setdefault(sg["c"], 0)
            cats[sg["k"]][sg["c"]] += sg.get("n") or len(sg["t"])
        for k, n in r["keys"].items():
            c = max(cats.get(k, {"prog": 1}).items(), key=lambda kv: kv[1])[0]
            rows.append([("　■ ", {"size": 8.5, "color": CATC[c]}), (f"{k}　{n:,}", {"size": 8.5})])
    flush()
    if ai.get("tail"):
        t = ai["tail"]
        rows.append([(f"接在最後：目前狀態　{t['n']:,} 字" + ("（" + t["ref"] + "列過）" if "ref" in t else ""), {"size": 9, "bold": True, "color": T.ACCENT_1})])
    if ai.get("note"):
        rows.append([("※ " + ai["note"], {"size": 8, "color": T.TEXT_2})])
    return rows


def code_lines(lines, mu):
    out = []
    for ln in lines:
        out += wrap(ln, mu)
    return out


def ai_middle_right(s, st):
    """中間：AI 收到的＋回覆格式；右邊整欄：AI 回的。"""
    ai = st["ai"]
    x, w = 4.8, 3.95
    rows = anatomy_rows(ai)
    h = min(box_height(rows, w, 9) - 0.05, 3.9)
    text(s, x, 1.3, w, h, rows, size=9, fill=T.ACCENT_2, tint=0.93, after=1, spacing=1.0, name="AI 收到的")
    y = 1.3 + h + 0.1
    fh = 7.05 - y - 0.3 - 0.22
    mu, ml = capacity(w, fh, 8, 0.08, 1.12)
    shown = code_lines(ai["format"], mu)
    if len(shown) > ml:
        shown = shown[:ml - 1] + ["…（略）"]
    text(s, x, y, w, 0.3, [[("回覆格式（format：AI 只能照這個寫）", {"size": 10.5, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, fh, [[(ln, {"size": 8})] for ln in shown], size=8, fill=T.ACCENT_1, tint=0.92, spacing=1.0, check=False)
    text(s, x, y + 0.3 + fh + 0.01, w, 0.22, [[("程式產生：" + ai["format_src"], {"size": 7.5, "color": T.TEXT_2})]], margin=0.02, check=False)
    x, w = 8.9, 4.05
    mu, ml = capacity(w, 5.45, 8.5, 0.08, 1.12)
    shown = code_lines(ai["resp"].split("\n"), mu)
    if len(shown) > ml:
        shown = shown[:ml - 1] + ["…（全文在後面的全文頁）"]
    text(s, x, 1.3, w, 0.3, [[(f"AI 回的（{ai['ms'] / 1000:.1f} 秒）", {"size": 10.5, "bold": True, "color": T.ACCENT_2})]], margin=0.02, check=False)
    text(s, x, 1.6, w, 5.45, [[(ln, {"size": 8.5, "color": T.TEXT_1})] for ln in shown], size=8.5, fill=T.ACCENT_2, tint=0.9, spacing=1.0, check=False)


def box_rows(b, w, size):
    """一個原文框的內容折好的每一行（[(字, 樣式)]）：有 segs 的照種類上色，有行號的前面加灰色行號。"""
    mu = int((w - 0.16) * 144 / size * 0.9)
    if b.get("segs"):
        items = [(sg["t"], _STYLES.setdefault(("box", sg["c"], size), {"size": size, "color": CATC[sg["c"]]})) for sg in b["segs"]]
        return layout(items, mu * size / BODY)
    nums, gray = b.get("nums"), _STYLES.setdefault(("num", size), {"size": size, "color": T.ACCENT_5})
    plain = _STYLES.setdefault(("plain", size), {"size": size, "color": T.TEXT_1})
    rows = []
    for k, ln in enumerate(b["lines"]):
        pre = f"{nums[k]}｜" if nums else ""
        for j, part in enumerate(wrap(ln, mu - len(pre) * 1.15)):
            rows.append([(pre if j == 0 else "　" * len(pre), gray), (part or " ", plain)] if pre else [(part or " ", plain)])
    return rows


def box_page(s, x, y, w, h, b, rows, size, k=1, n=1):
    title = b["title"] + (f"（{k}/{n}）" if n > 1 else "")
    room = (w - 0.1) * 144 / 7.5 * 0.9 - sum(units(c) for c in title) * 10 / 7.5    # 標題後面還放得下幾個單位（出處用 7.5 pt）
    src = b["src"]
    while src and sum(units(c) for c in src) + 2 > room:      # 放不下：從前面截掉，留下最後的檔名
        src = src[1:]
    src = src if src == b["src"] else "…" + src
    text(s, x, y, w, 0.28, [[(title, {"size": 10, "bold": True}), ("　" + src, {"size": 7.5, "color": T.TEXT_2})]], margin=0.02, check=False)
    rect(s, x, y + 0.3, w, h - 0.3, T.BACKGROUND_1, 0.0, T.ACCENT_5)
    box = s.shapes.add_textbox(Inches(x), Inches(y + 0.3), Inches(w), Inches(h - 0.3))
    tf = frame(box, 0.08)
    for j, ln in enumerate(rows):
        p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
        p.line_spacing, p.space_after = Pt(size * 1.18), Pt(0)
        for t, sty in (ln or [(" ", {"size": size, "color": T.TEXT_1})]):
            r = p.add_run()
            r.text = t
            style(r, size, False, sty["color"])


def box_capacity(h, size):
    return int((h - 0.3 - 0.16) * 72 / (size * 1.18))


def prog_right(walk, s, st):
    """程式的站：右邊上面是這一站做的；原文框放得下就放在下面，放不下就移到下一張整頁（分頁）。"""
    pg = st["prog"]
    x, w, y = 4.8, 8.15, 1.3
    if pg["steps"]:
        rows = [[(t, {"size": 10})] for t in pg["steps"]]
        h = min(box_height(rows, w, 10) + 0.3, 2.9)
        text(s, x, y, w, 0.3, [[("這一站做的", {"size": 11, "bold": True, "color": ACTC[st["actor"]]})]], margin=0.02, check=False)
        text(s, x, y + 0.3, w, h - 0.3, rows, size=10, fill=ACTC[st["actor"]], tint=0.92, after=2, name="這一站做的")
        y += h + 0.1
    boxes = pg["boxes"]
    if not boxes:
        return
    size = 8.5
    bw = w if len(boxes) == 1 else (w - 0.15) / 2
    fits = all(len(box_rows(b, bw, size)) <= box_capacity(7.05 - y, size) for b in boxes)
    if fits:
        for k, b in enumerate(boxes):
            box_page(s, x + k * (bw + 0.15), y, bw, 7.05 - y, b, box_rows(b, bw, size), size)
        return
    text(s, x, y, w, 0.5, [[("原文（" + "、".join(b["title"] for b in boxes) + "）放不下，在下一張整頁列出 →", {"size": 10, "color": T.TEXT_2})]],
         margin=0.02, check=False)
    size = 8
    bw = 12.5 if len(boxes) == 1 else (12.5 - 0.15) / 2
    all_rows = [box_rows(b, bw, size) for b in boxes]
    cap = box_capacity(6.0, size)
    pages = max((len(r) + cap - 1) // cap for r in all_rows)
    for k in range(pages):
        t = content(f"第 {st['n']} 站　{st['name']}：原文" + (f"（{k + 1}/{pages}）" if pages > 1 else ""), size=18, gray=True)
        minimap(t, walk, st["n"])
        longest = max(len(r[k * cap:(k + 1) * cap]) for r in all_rows)
        bh = min(6.05, longest * size * 1.18 / 72 + 0.3 + 0.3)      # 框的高度照這一頁最長的那一份
        for j, (b, rows) in enumerate(zip(boxes, all_rows)):
            part = rows[k * cap:(k + 1) * cap]
            if part:
                box_page(t, 0.4 + j * (bw + 0.15), 1.15, bw, bh, b, part, size, k + 1, (len(rows) + cap - 1) // cap)


def turns_slide(walk, st):
    t = st["ai"]["turns"]
    s = content(f"第 {st['n']} 站　{st['name']}：一輪一輪（叫 AI {len(t)} 次）", size=20)
    minimap(s, walk, st["n"])
    rows = [["輪", "AI 寫的（state 與選的、填的、回報的）", "程式接著給它的（同一段對話的下一則）"]] + [[a, b, c] for a, b, c in t]
    table(s, 0.4, 1.2, 12.5, rows, [0.6, 7.4, 4.5], size=9, h_row=0.4)


def station_slide(walk, st):
    s = content(f"第 {st['n']} 站　{st['name']}", st["actor"])
    minimap(s, walk, st["n"])
    left_column(s, st)
    if st.get("ai"):
        ai_middle_right(s, st)
        if st["ai"].get("turns"):
            turns_slide(walk, st)
        fulltext_pages(walk, st)
    else:
        prog_right(walk, s, st)


# =========================== 投影片 ===========================
WALKS = {w["key"]: w for w in D["walks"]}
section_mark("封面與怎麼看")
s = prs.slides.add_slide(L_TITLE)
CUR["title"] = "封面"
s.shapes.title.text = "流程剪報：一件事怎麼走、AI 每一步看到什麼"
s.shapes.title.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
for r in s.shapes.title.text_frame.paragraphs[0].runs:
    style(r, 36, True, T.BACKGROUND_1)
sub = s.placeholders[1]
sub.text = ""
paras(sub.text_frame, [[("每一站：誰叫它、讀了哪些文件、AI 收到的全文（顏色標種類、編號標來源）、回覆格式、AI 回的、程式拿回來做什麼",
                         {"size": 16, "bold": True, "color": T.BACKGROUND_1})],
                       [(f"{D['made']}｜程式 {D['head']}、資料地圖 {D['map_version']}", {"size": 13, "color": T.BACKGROUND_2})]]
      + [[(f"{w['title']}——{w['case']}：{w['sub']}", {"size": 12, "color": T.BACKGROUND_2})] for w in D["walks"]]
      + [[("原文全部取自實際的紀錄（路徑在每一站的左下角）；拆段由程式照 prompts/ 的範本比對，拆不回原文就不會產生這份簡報", {"size": 11, "color": T.BACKGROUND_2})]],
      align=PP_ALIGN.LEFT, after=6)
track(s)

s = content("怎麼看這份簡報")
text(s, 0.4, 1.3, 6.2, 0.4, [[("每一站同一個版面", {"size": 16, "bold": True})]], check=False)
y = 1.8
for a, b in (("最上面一排", "這一條路的每一站，現在這一站亮起來；顏色是誰做的"),
             ("左邊三格", "誰叫它、什麼時候（程式的檔案:行號）／讀了哪些文件（不是程式）／交給下一站"),
             ("右邊（AI 的站）", "AI 收到的每一則與字數、回覆格式（AI 只能照它寫）、AI 回的"),
             ("右邊（程式的站）", "這一站做的步驟、讀到與做出來的原文"),
             ("後面的灰底頁", "那一站 AI 收到的全文；前面站已經列過的只寫「跟第幾站一字不差」")):
    text(s, 0.4, y, 1.9, 0.62, [[(a, {"size": 11.5, "bold": True})]], fill=T.ACCENT_5, tint=0.8, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 2.4, y, 4.3, 0.62, [b], size=10.5, anchor=MSO_ANCHOR.MIDDLE, check=False)
    y += 0.72
text(s, 7.0, 1.3, 6.0, 0.4, [[("誰做的（站的顏色）", {"size": 16, "bold": True})]], check=False)
y = 1.8
for a, b in (("系統", "推來事件；演練時由程式代替調度系統"), ("程式", "照寫好的規則做事：查紀錄、核對、組訊息、執行、組回覆"),
             ("AI", "本機的模型：只在要判斷的地方出手；每一次只看得到送給它的字"), ("人", "你：在 Web 或 CLI 問")):
    chip(s, 7.0, y, 1.9, 0.4, ACTN[a], ACTC[a], 11)
    text(s, 9.0, y - 0.04, 4.0, 0.5, [b], size=10.5, check=False)
    y += 0.55
text(s, 7.0, 4.1, 6.0, 0.4, [[("全文頁的字：顏色＝種類，[數字]＝來源", {"size": 16, "bold": True})]], check=False)
y = 4.55
for c, n in CATN.items():
    text(s, 7.0, y, 6.0, 0.36, [[("■ ", {"size": 12, "color": CATC[c]}), (n, {"size": 10.5})]], margin=0.02, check=False)
    y += 0.4

section_mark("整條路")
s = content("三條路：每一站是誰做的、讀了什麼")
y = 1.3
for w in D["walks"]:
    sts = w["stations"]
    text(s, 0.4, y, 12.5, 0.3, [[(w["title"], {"size": 12, "bold": True}), (f"（{w['case']}）", {"size": 10, "color": T.TEXT_2})]], margin=0, check=False)
    gap = 0.06
    bw = (W - 0.8 - gap * (len(sts) - 1)) / len(sts)
    for st in sts:
        x = 0.4 + (st["n"] - 1) * (bw + gap)
        c = rect(s, x, y + 0.35, bw, 0.8, ACTC[st["actor"]], 0.75, radius=0.15)
        paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(str(st["n"]), {"size": 9, "bold": True, "color": ACTC[st["actor"]]})],
                                                  [(st["short"], {"size": 10 if len(st["short"]) < 6 else 9, "bold": True, "color": T.TEXT_1})]],
              align=PP_ALIGN.CENTER, spacing=0.95)
        if st["n"] > 1:
            arrow(s, x - gap - 0.005, y + 0.75, x + 0.005, y + 0.75, T.ACCENT_5, 1)
        tags = list(dict.fromkeys(doc_tag(r[0]) for r in st["reads"]))
        if tags:
            text(s, x, y + 1.18, bw, 0.5, [[("、".join(tags), {"size": 7.5, "color": T.ACCENT_4})]], align=PP_ALIGN.CENTER, margin=0, check=False)
    y += 1.9
text(s, 0.4, 7.05, 12.5, 0.3, [[("框的顏色：藍＝程式、橘＝AI、灰＝系統、紅＝你。框下的紫字：那一站讀的文件。路線一、二在第 2 站之後分開（下一張）。",
                                {"size": 9, "color": T.TEXT_2})]], margin=0, check=False)

s = content("在哪裡分岔、看什麼決定")
rows = [["在哪裡", "看什麼（程式判斷）", "怎麼走"],
        ["翻完手冊（第 2 站）", "推來那一行的代碼對上一節的「適用」，而且〈建議表〉有一列「做」的條件對上了", "對上：手冊查到原因 → 路線一；沒有：路線二"],
        ["手冊有「查（固定）」的建議", "程式先試查，有新的行才給 AI 選", "AI 選了就由程式查、加進已知；都沒有新的行就不叫 AI"],
        ["核對手冊（路線一第 3 站）", "AI 寫「對得上」或「對不上」；對不上要寫它認為的原因", "對得上：照手冊，交辦一次只問處理建議；對不上：當成猜測 1 去查證"],
        ["查證一個猜測（領域 session）", "AI 寫判定（成立／不成立／查不到），而且回答過了程式的核對", "成立：停；不成立：下一個猜測；都不成立：請值班的人確認"],
        ["查證成立之後", "有地圖、不是核對手冊的那一個、這一件還沒問過", "問一次「原因還是經過」（往下一層，路線二第 7～9 站）"],
        ["領域 session 每一輪", "AI 寫的 state：domains／skill／report；程式核對它選的、填的、回報的", "照 state 走；核對沒過就交回同一段對話、請它改"],
        ["技能跑出來的原文太長", "超過門檻", "切段交給提煉的 AI 整理重點，領域 session 收到的是整理過的（路線二第 6 站）"],
        ["主 session 寫的 action", "null、用技能、或「交辦」；交辦的每一項要是你的原話", "交辦：開領域 session；做完把報告接回主 session（入口 A）"]]
table(s, 0.4, 1.3, 12.5, rows, [2.6, 5.3, 4.6], size=10, h_row=0.6)

s = content("一次叫 AI：送出去的是什麼")
text(s, 0.4, 1.3, 6.2, 0.4, [[("每一次都是程式叫 ollama.chat，送四樣東西", {"size": 14, "bold": True})]], check=False)
rows = [[("model", {"size": 11, "bold": True}), ("　gemma4:26b 或 31b（本機）", {"size": 10.5})],
        [("messages", {"size": 11, "bold": True}), ("　一串訊息：第一則 system（這一步的規則），後面 user／assistant 輪流；AI 看到的就只有這一串字", {"size": 10.5})],
        [("format", {"size": 11, "bold": True}),
         ("　回覆格式（JSON schema）：每一個欄位、能寫的值、最多幾個字。Ollama 只讓模型照它寫，所以回的一定是這個樣子的 JSON", {"size": 10.5})],
        [("options", {"size": 11, "bold": True}), (f"　temperature 0.2、num_ctx {D['num_ctx']}（一次最多看幾個 token）、think 關", {"size": 10.5})]]
text(s, 0.4, 1.8, 6.2, 3.0, rows, size=10.5, fill=T.ACCENT_2, tint=0.9, after=6)
text(s, 0.4, 4.95, 6.2, 1.9, [[("AI 看不到的", {"size": 12, "bold": True})],
                              [("程式怎麼判斷、存了什麼、別的 session 的對話——主 session 看不到領域 session 裡面一輪一輪的對話，只看到最後的報告；"
                                "核對手冊、列猜測的 AI 也看不到領域 session 查了什麼。", {"size": 10.5})]],
     fill=T.ACCENT_5, tint=0.85, after=4)
text(s, 6.9, 1.3, 6.0, 0.4, [[("兩種叫法", {"size": 14, "bold": True})]], check=False)
text(s, 6.9, 1.8, 6.0, 2.3, [[("乾淨的一次", {"size": 12, "bold": True, "color": T.ACCENT_2})],
                             [("只有 system＋一則 user，問完就丟，跟前面的對話無關：核對手冊、列猜測、往下一層選站、提煉的每一段。", {"size": 10.5})],
                             [("存在 logs/plan_jobs、extract_jobs 的 calls.jsonl（system、user、回的原文）", {"size": 9, "color": T.TEXT_2})]],
     fill=T.ACCENT_2, tint=0.92, after=4)
text(s, 6.9, 4.25, 6.0, 2.6, [[("一段對話（session）", {"size": 12, "bold": True, "color": T.ACCENT_2})],
                              [("領域 session、主 session：每一輪把整段對話（system＋到目前的每一則）再送一次，越來越長；"
                                "最後一則後面另外接「目前狀態」（不存進對話）。", {"size": 10.5})],
                              [(f"程式：{D['code']['fit']}（領域 session）、{D['code']['main_chat']}（主 session）", {"size": 9, "color": T.TEXT_2})],
                              [("存在 logs/domain_jobs 的 job.json（整段對話）與 calls.jsonl（每一次送出的最後一則與回的）", {"size": 9, "color": T.TEXT_2})]],
     fill=T.ACCENT_2, tint=0.92, after=4)

s = content("文件（不是程式）：誰、在哪一站讀")
rows = [["文件", "寫的是什麼", "在哪一站被讀"]] + [[d[0], d[1], d[2]] for d in D["docs"]]
table(s, 0.4, 1.25, 12.5, rows, [4.3, 4.4, 3.8], size=9, h_row=0.36)

# ---------------------------------------------------------------- 三條路
for key, label in (("C1", "路線一"), ("D2", "路線二"), ("A", "入口 A")):
    w = WALKS[key]
    section_mark(w["title"])
    divider(w["title"], [w["case"], w["sub"], "紀錄：" + w["run"]])
    s = content(f"{w['title']}：每一站一覽")
    minimap(s, w, 0)
    rows = [["站", "誰", "做什麼", "誰叫它（程式）", "讀的文件", "交給下一站"]]
    for st in w["stations"]:
        rows.append([st["n"], ACTN[st["actor"]], st["name"], st["calls"][0][0] if st["calls"] else "—",
                     "、".join(dict.fromkeys(doc_tag(r[0]) for r in st["reads"])) or "—", trunc(st["out"], 46)])
    table(s, 0.4, 1.2, 12.5, rows, [0.45, 0.95, 2.6, 3.0, 1.6, 3.9], size=8.5, h_row=0.42)
    cols = [m for m in D["matrix"] if m[0].startswith(label)]
    keys = list(dict.fromkeys(k for m in cols for k in m[2]))
    s = content(f"{w['title']}：每一次叫 AI 送出去的（字數）")
    rows = [["送出去的"] + [f"{m[0].replace(label, '').strip()}\n{m[1]}" for m in cols]]
    fills = {}
    for i, k in enumerate(keys, 1):
        row = [k]
        for j, m in enumerate(cols, 1):
            n = m[2].get(k, 0)
            row.append(f"{n:,}" if n else "")
            if n:
                fills[(i, j)] = (T.ACCENT_2, max(0.3, 0.9 - min(n, 6000) / 6000 * 0.6))
        rows.append(row)
    rows.append(["一共"] + [f"{sum(m[2].values()):,}" for m in cols])
    cw = (12.5 - 2.6) / len(cols)
    table(s, 0.4, 1.25, 12.5, rows, [2.6] + [cw] * len(cols), size=8.5 if len(cols) < 7 else 8, h_row=0.3, fills=fills)
    text(s, 0.4, 7.0, 12.5, 0.3, [[("一欄是一次叫 AI；格子越深字越多。領域 session、主 session 是同一段對話一輪一輪疊上去，所以越後面越長。", {"size": 9, "color": T.TEXT_2})]],
         margin=0, check=False)
    for st in w["stations"]:
        station_slide(w, st)

# ---------------------------------------------------------------- 附錄
section_mark("附錄")
divider("附錄", ["這份簡報引用的程式、資料地圖的 17 節、怎麼重產"])
refs = {}
for w in D["walks"]:
    for st in w["stations"]:
        for c in st["calls"]:
            refs.setdefault(c[0], c[1])
items = sorted(refs.items(), key=lambda kv: (kv[0].split(":")[0], int(kv[0].split(":")[1])))
per = 20
chunks = [items[i:i + per] for i in range(0, len(items), per)]
for k, part in enumerate(chunks, 1):
    s = content(f"這份簡報引用的程式（{k}/{len(chunks)}）")
    table(s, 0.4, 1.25, 12.5, [["檔案:行號", "做什麼"]] + [[a, b] for a, b in part], [4.2, 8.3], size=9, h_row=0.28)
if os.path.exists(TOPO):
    s = content("資料地圖的 17 節怎麼連（知識拓樸）")
    iw, ih = Image.open(TOPO).size
    bh = 5.9
    bw = min(12.5, bh * iw / ih)
    s.shapes.add_picture(TOPO, Inches((W - bw) / 2), Inches(1.25), Inches(bw), Inches(bw * ih / iw))
s = content("怎麼重產這份簡報")
text(s, 0.4, 1.3, 12.5, 5.6, [[("docs/流程剪報/README.md 寫了完整的步驟。簡單說：", {"size": 12})],
                              [("1. capture.py：入口 A 用現在的程式重跑一題，記下每一次送給 AI 的全文（評測平常只記 token 數）", {"size": 11})],
                              [("2. deck_data.py：從紀錄拆出每一站（照 prompts/ 的範本比對；拆不回原文就停下來）", {"size": 11})],
                              [("3. build_deck.py：排成這份簡報", {"size": 11})],
                              [("換別次的紀錄：改 deck_data.py 上面的 RC、RD、RA。", {"size": 11})]], after=8)

prs.save(OUT)


def patch(path):
    zin = zipfile.ZipFile(path)
    items = {n: zin.read(n) for n in zin.namelist()}
    zin.close()
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for name in [n for n in items if re.match(r"ppt/theme/theme\d+\.xml$", n)]:
        root = etree.fromstring(items[name])
        cs = root.find(f".//{a}clrScheme")
        cs.set("name", "流程剪報")
        for key, val in THEME.items():
            el = cs.find(f"{a}{key}")
            for ch in list(el):
                el.remove(ch)
            etree.SubElement(el, f"{a}srgbClr").set("val", val)
        fs = root.find(f".//{a}fontScheme")
        fs.set("name", "流程剪報")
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
        sec_el.set("id", "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "流程剪報/" + name)).upper() + "}")   # 照名稱固定：重產內容沒變，檔案就一樣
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
for w in WARN:
    print("WARN", w)
