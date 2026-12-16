"""流程剪報說明的簡報（python-pptx）：讀 deck_data.py 寫的 JSON，排成「一件事一站一站走」的投影片——每一條路先一張整條路怎麼串起來；
每一站的第一張是「從哪裡來、接到哪裡」（三欄），接著同一個版面：誰叫它、讀了哪些文件、AI 收到的（照順序、每一塊多少字）、回覆格式、
AI 回的、程式做了什麼；AI 的站再加「每一格看哪一段」（主要看的一段 → 程式管到哪 → 接到哪裡）與「AI 回的每一格」；再來是那一站 AI 收到的
全文（顏色標種類、編號標來源）。另外一章「每一格看哪一段」（實例、四種管法、所有的格子）、所有可能的路、短例子（一件一張）。提到的站都可以點。
不是專案的程式。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/流程剪報/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 流程剪報說明.pptx（附錄的拓樸圖用同一個資料夾的 知識拓樸.png）。
"""
import collections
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
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "流程剪報說明.pptx")
TOPO = os.path.join(HERE, "知識拓樸.png")
D = json.load(open(sys.argv[1], encoding="utf-8"))
WALKS = {w["key"]: w for w in D["walks"]}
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
LINKS, TARGET = [], {}   # 可以點的（字或框，跳到哪一張的 key）；key → 投影片（最後一起接上：後面的投影片還沒產生時也能先登記）
WALK_KEY = {"路線一": "C1", "路線二": "D2", "入口 A": "A"}
REF_RX = re.compile(r"(路線一|路線二|入口 A ?)?第 ([0-9]+)((?:[～、][0-9]+)*) 站")   # 「第 5、6、9 站」接到第一個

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
            if opt.get("link"):
                r.font.underline = True
                LINKS.append((r, opt["link"]))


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


def arrow(s, x1, y1, x2, y2, color=T.TEXT_2, width=1.5, head=True):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.theme_color = color
    c.line.width = Pt(width)
    if head:
        ln = c.line._get_or_add_ln()
        etree.SubElement(ln, qn("a:tailEnd")).set("type", "triangle")
    return c


def chip(s, x, y, w, h, label, color, size=12, tint=0.8):
    c = rect(s, x, y, w, h, color, tint, radius=0.5)
    paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(label, {"size": size, "bold": True, "color": color})]], align=PP_ALIGN.CENTER)
    return c


def link_shape(shape, key):
    """點這個框跳到 key 那一張（最後 resolve_links 才接上）。"""
    LINKS.append((shape, key))
    return shape


def linked(text, wk, opt):
    """字裡提到的站（「第 N 站」、「路線二第 N 站」…）變成可以點的：跳到那一站的第一張。wk：沒寫路線時是哪一條（None＝不接）。"""
    runs, pos = [], 0
    for m in REF_RX.finditer(text):
        w = WALK_KEY[m.group(1).strip()] if m.group(1) else wk
        if w is None or not any(st["n"] == int(m.group(2)) for st in WALKS[w]["stations"]):
            continue
        if m.start() > pos:
            runs.append((text[pos:m.start()], opt))
        runs.append((m.group(0), dict(opt, color=T.ACCENT_1, link=("conn", w, int(m.group(2))))))
        pos = m.end()
    if pos < len(text):
        runs.append((text[pos:], opt))
    return runs or [(text, opt)]


def resolve_links():
    """登記過的每一個連結接到那一張：框用 click_action，字用 hlinkClick（跳到投影片）。"""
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


def table(s, x, y, w, rows, colw, size=11, h_row=0.34, head=True, fills=None, wk=None):
    """wk：表裡提到的站要不要可以點（沒寫路線的「第 N 站」算哪一條；None＝只接寫了路線的）。"""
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
            opt = {"size": size, "bold": head and i == 0, "color": T.BACKGROUND_1 if head and i == 0 else T.TEXT_1}
            paras(tf, [[(str(val), opt)] if head and i == 0 else linked(str(val), wk, opt)], size)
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


def content(title, actor=None, size=26, gray=False, talk=None):
    """talk：AI 的站是新開一次還是一段對話（右上角的標籤一起寫）。"""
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
        chip(s, W - 2.35, 0.68, 1.95, 0.44, ACTN[actor] + (f"・{TALKN[talk]}" if talk else ""), ACTC[actor], 11 if talk else 13)
    number(s)
    track(s)
    return s


# ---------------------------------------------------------------- 新開一次、一段對話
TALKN = {"新開一次": "新開一次", "一段對話": "一段對話", "新開（每段一次）": "每段新開一次"}
TALK_SAY = {"新開一次": "新開一次：只送這一次的 system＋一則 user，看不到別站的對話", "新開（每段一次）": "每一段各新開一次，段跟段彼此看不到"}


def conv_name(c):
    """deck_data 的 conv（「C1 交辦」）→ 寫在圖上的名稱。"""
    name = c.split(" ", 1)[1]
    return {"交辦": "交辦的領域 session", "查證": "查證的領域 session"}.get(name, name)


def conv_frames(sts):
    """連著、同一段對話（conv 一樣）的站 → [[第一站, 最後一站, conv]]。"""
    out = []
    for st in sts:
        c = st.get("conv")
        if c and out and out[-1][2] == c and out[-1][1] == st["n"] - 1:
            out[-1][1] = st["n"]
        elif c:
            out.append([st["n"], st["n"], c])
    return out


def conv_label(sts, a, b, c):
    """一個框上寫的字：同一段分在不連著的幾站（主 session）時寫是哪幾站；一站裡有好幾輪的寫幾輪。"""
    ns = [st["n"] for st in sts if st.get("conv") == c]
    lab = f"同一段對話：{conv_name(c)}"
    if len(ns) > b - a + 1:
        return lab + f"（第 {'、'.join(map(str, ns))} 站）"
    turns = next((len(st["ai"].get("turns") or []) for st in sts if st["n"] == a and st.get("ai")), 0)
    return lab + (f"（{turns} 輪都在這一站）" if a == b and turns > 1 else "，每一輪整段再送、後面看得到前面的" if b > a else "")


def talk_line(st):
    """中間那一格寫的：這一站是新開一次、一段對話，還是程式在一段對話裡做的（沒有是 None）。"""
    t, c = st.get("talk"), st.get("conv")
    if t in TALK_SAY:
        return TALK_SAY[t]
    if t:
        return f"一段對話（{conv_name(c)}）：前面的每一則整段再送"
    return f"在「{conv_name(c)}」裡：程式做的，結果送回同一段" if c else None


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
        link_shape(c, ("conn", walk["key"], st["n"]))           # 點一站：跳到那一站的第一張（從哪裡來、接到哪裡）
    text(s, 0.4, 0.47, 8.0, 0.22, [[(f"{walk['title']}（{walk['case']}）", {"size": 8.5, "color": T.TEXT_2}),
                                    ("　整條路怎麼串起來", {"size": 8.5, "color": T.ACCENT_1, "link": ("lineage", walk["key"])})]], margin=0, check=False)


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


def left_column(s, st, wk):
    """左邊三格：誰叫它、讀了哪些文件、交給下一站（提到的站可以點）；三格放不下時整欄的字一起縮小一點。"""
    x, w, y = 0.4, 4.2, 1.3
    reads = st["reads"] or [["（這一站不讀文件）", ""]]
    for k in (1.0, 0.92, 0.85, 0.78):
        r1 = [[(st["when"], {"size": 10.5 * k})]] + [[(c[0], {"size": 8 * k, "color": T.ACCENT_1}), ("　" + c[1], {"size": 8.5 * k, "color": T.TEXT_2})]
                                                     for c in st["calls"]]
        r2 = [[(r[0], {"size": 8.5 * k, "bold": True, "color": T.ACCENT_3 if r[0].startswith("prompts") else T.ACCENT_4})]
              + ([("　" + r[1], {"size": 8.5 * k, "color": T.TEXT_2})] if r[1] else []) for r in reads]
        r3 = [linked(st["out"], wk, {"size": 10.5 * k})] + [linked("※ " + n, wk, {"size": 8.5 * k, "color": T.TEXT_2}) for n in st.get("notes") or []]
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
    mu, ml = capacity(w, fh, 8, 0.08, 1.2)
    shown = code_lines(ai["format"], int(mu * 0.88))      # 英數在轉檔的字型比較寬：折行估得早一點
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
    text(s, x, y, w, 0.28, [[(title, {"size": 10, "bold": True})] + linked("　" + src, None, {"size": 7.5, "color": T.TEXT_2})], margin=0.02, check=False)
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


# ---------------------------------------------------------------- AI 回的每一格（每一個 AI 的站後面一張）
WHOC = {"程式": T.ACCENT_1, "AI": T.ACCENT_2, "人": T.ACCENT_6, "—": T.ACCENT_5}
WHON = {"程式": "程式拿去用", "AI": "放進下一個 AI 的上下文", "人": "放進給人看的回覆", "—": "不用"}


def cell_lines(cell, w, size, wf=0.86):
    """一格（好幾段，每一段 [(字, 樣式)]）折行之後幾行。wf：寬度估得多保守（越小越保守）。"""
    n = 0
    for p in cell:
        runs = [(p, {})] if isinstance(p, str) else p
        sz = max([o.get("size", size) for _, o in runs] or [size])
        n += len(wrap("".join(t for t, _ in runs), int((w - 0.1) * 144 / sz * wf)))
    return n


SNUG = {"lh": 1.55, "pad": 0.07, "wf": 0.8}    # 新加的表：行高照轉檔的 Noto 估（比 JhengHei 高；PowerPoint 裡會鬆一點），寬度估得保守一點


def row_heights(body, colw, size, lh=1.25, pad=0.1, wf=0.86):
    """rich_table 的每一列（不含標題列）估的高度。"""
    return [max(cell_lines(c, w, size, wf) for c, w in zip(r, colw)) * size * lh / 72 + pad for r in body]


def rich_table(s, x, y, rows, colw, size=9, fills=None, lh=1.25, pad=0.1, wf=0.86):
    """每一格是好幾段（字串或 [(字, 樣式)]）；列高照折行估（第一列是標題）→ 表的高度。"""
    hs = [0.3] + row_heights(rows[1:], colw, size, lh, pad, wf)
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
            if i == 0:
                paras(tf, [[(cell_paras[0], {"size": size, "bold": True, "color": T.BACKGROUND_1})]], size)
                cell.fill.solid()
                cell.fill.fore_color.theme_color = T.TEXT_1
                continue
            paras(tf, cell_paras, size, spacing=1.0)
            cell.fill.solid()
            f = (fills or {}).get((i, j))
            cell.fill.fore_color.theme_color = f[0] if f else (T.BACKGROUND_1 if i % 2 else T.BACKGROUND_2)
            if f:
                cell.fill.fore_color.brightness = f[1]
    return sum(hs)


def keys_pages(walk, st, rows, head, title, src=None, ms=None):
    """一張（放不下就分幾張）：格子｜格式規定｜這一次寫的｜程式拿它做什麼｜接到哪裡（底色＝接到誰）。"""
    colw = [1.75, 2.2, 2.55, 3.6, 2.4]

    def layout_at(size, cut):
        """這個字級、這一次寫的留幾個字 → (每一列, 分頁)。"""
        body = [[[[(r["path"], {"bold": True})]], [r["rule"]], [[(trunc(r["value"], cut), {"color": T.ACCENT_2})]],
                 [r["prog"]] + ([[(r["code"], {"size": 7, "color": T.TEXT_2})]] if r["code"] else []),
                 [linked(r["to"], walk["key"], {"bold": r["who"] != "—"})]] for r in rows]
        heights = [max(cell_lines(c, w, size) for c, w in zip(r, colw)) * size * 1.25 / 72 + 0.1 for r in body]
        pages, cur, used, room = [], [], 0.0, 7.0 - 1.85 - 0.3 - 0.12
        for r, h in zip(body, heights):
            if cur and used + h > room:
                pages.append(cur)
                cur, used = [], 0.0
            cur.append(r)
            used += h
        return pages + [cur]
    size, pages = 8.5, layout_at(8.5, 80)
    if len(pages) > 1:              # 放不下一張：字小一點、長的值少留一點，排得進一張就用它
        smaller = layout_at(7.5, 48)
        size, pages = (7.5, smaller) if len(smaller) < len(pages) else (size, pages)
    k0 = 0
    for k, part in enumerate(pages, 1):
        s = content(f"第 {st['n']} 站　{title}" + (f"（{k}/{len(pages)}）" if len(pages) > 1 else ""), "AI", size=22, talk=st.get("talk"))
        minimap(s, walk, st["n"])
        text(s, 0.4, 1.2, 12.5, 0.55, [[(head, {"size": 11})]], margin=0.03, name="這一站的說明")
        fills = {(i, 4): (WHOC[rows[k0 + i - 1]["who"]], 0.78 if rows[k0 + i - 1]["who"] != "—" else 0.9) for i in range(1, len(part) + 1)}
        rich_table(s, 0.4, 1.85, [[["格子"], ["格式規定（format）"], ["這一次寫的"], ["程式拿它做什麼"], ["接到哪裡"]]] + part, colw, size, fills)
        k0 += len(part)
        legend = [("接到哪裡的底色：", {"size": 8.5, "color": T.TEXT_2})]
        for who in ("程式", "AI", "人", "—"):
            legend += [("■ ", {"size": 9, "color": WHOC[who]}), (WHON[who] + "　", {"size": 8.5, "color": T.TEXT_2})]
        if src:
            legend += [("｜格式：" + src + (f"；這一次 {ms / 1000:.1f} 秒" if ms else ""), {"size": 8, "color": T.TEXT_2})]
        text(s, 0.4, 7.02, 12.5, 0.3, [legend], margin=0, check=False)


# ---------------------------------------------------------------- 每一格看哪一段（每一個 AI 的站一張，放在「AI 回的每一格」前面）
LEVC = {"挑": T.ACCENT_3, "對": T.ACCENT_1, "信": T.ACCENT_6, "不用": T.ACCENT_5}
LEVN = {"挑": "只能從列好的選", "對": "程式核對或照著查", "信": "程式管不到", "不用": "程式不拿"}
CHAP = {"〈每一格看哪一段〉": ("gtrace",)}
CHAP_RX = re.compile("(" + "|".join(map(re.escape, CHAP)) + ")")


def refs_linked(text, wk, opt):
    """同 linked（提到的站可以點）；提到的章（〈每一格看哪一段〉）也可以點。"""
    out = []
    for part in CHAP_RX.split(text):
        if part in CHAP:
            out.append((part, dict(opt, color=T.ACCENT_1, link=CHAP[part])))
        elif part:
            out += linked(part, wk, opt)
    return out or [(text, opt)]


def sec_name(sec):
    """一段的名稱：標題（【已知】、## 領域…）；沒有標題的（你問的原話）用來源標籤的前半。"""
    return sec["head"] or sec["labels"][0]["l"].split("（")[0]


def sec_runs(sec, legend, wk, size, what=False):
    """一段 → [(字, 樣式)]：名稱；這一站全文頁列出來的來源標 [n]（跟全文頁同一個編號、同一個顏色）；前面的站列過的，寫是哪一站（可以點）。"""
    runs = [(sec_name(sec), {"size": size, "bold": True})]
    elsewhere = []
    for lab in sec["labels"]:
        if lab["l"] in legend:
            n, c = legend[lab["l"]]
            runs.append((f"[{n}]", {"size": size - 0.5, "bold": True, "color": CATC[c]}))
        elif not lab["at"].startswith("這一站") and lab["at"] not in elsewhere:
            elsewhere.append(lab["at"])
    for at in elsewhere:
        runs += linked(f"（{at}列過）", wk, {"size": size - 1, "color": T.TEXT_2})
    if what and sec.get("what"):
        runs.append(("：" + sec["what"], {"size": size - 0.5, "color": T.TEXT_2}))
    return runs


def level_runs(size=8.5):
    """四種管法的顏色（表下面那一行）。"""
    out = [("程式管到哪：", {"size": size, "bold": True, "color": T.TEXT_2})]
    for lv, c in LEVC.items():
        out += [(lv, {"size": size, "bold": True, "color": c}), (f" {LEVN[lv]}　", {"size": size, "color": T.TEXT_2})]
    return out



def paged(heights, first, rest):
    """每一列的高度 → 分頁（每一頁是列的編號）；第一頁放得下 first 吋，之後每一頁 rest 吋。"""
    pages, cur, used, room = [], [], 0.0, first
    for i, h in enumerate(heights):
        if cur and used + h > room:
            pages.append(cur)
            cur, used, room = [], 0.0, rest
        cur.append(i)
        used += h
    return pages + [cur]


def focus_pages(walk, st):
    """AI 的站一張（放不下就分幾張）：上面是這一站主要看的一段與輔助；下面每一格：看哪一段 → 程式管到哪 → 接到哪裡。"""
    f, wk = st["focus"], walk["key"]
    _, legend = fulltext_items(st)
    colw = [1.7, 1.9, 1.45, 2.75, 2.95, 1.75]
    head = [["格子（這一次寫的）"], ["主要看的一段"], ["輔助"], ["說明裡那一句（提示檔:行）"], ["程式管到哪"], ["接到哪裡"]]
    gray = {"color": T.TEXT_2}

    def body_at(size, cut):
        out = []
        for r in f["rows"]:
            said = [p for sd in r["said"] for p in ([("「" + sd["text"] + "」", {})], [(sd["src"], {"size": size - 1.5, "color": T.TEXT_2})])]
            out.append([[[(r["path"], {"bold": True})]] + ([[(trunc(r["value"], cut), {"size": size - 0.5, "color": T.ACCENT_2})]] if r["value"] else []),
                        [sec_runs(m, legend, wk, size) for m in r["main"]] or [[("—", gray)]],
                        [sec_runs(a, legend, wk, size - 0.5) for a in r["aux"]] or [[("—", gray)]],
                        said or [[("—", gray)]],
                        [[(r["level"], {"bold": True, "color": LEVC[r["level"]]}), ("　" + r["how"], {})]]
                        + ([refs_linked("這一次：" + r["now"], wk, {"size": size - 0.5, "color": T.ACCENT_2})] if r["now"] else []),
                        [refs_linked(r["to"], wk, {"bold": r["level"] != "不用"})]])
        return out

    left = [[("這一站主要看的一段（要判斷的就在這裡）", {"size": 10.5, "bold": True, "color": T.ACCENT_2})]]
    for m in f["main"]:
        left.append(sec_runs(m, legend, wk, 10))
        if m.get("what"):
            left.append([("　" + m["what"], {"size": 8.5, "color": T.TEXT_2})])
    if f.get("note"):
        left.append([("※ " + f["note"], {"size": 8.5, "color": T.TEXT_2})])
    right = [[("輔助（幫忙看懂；不是判斷的根據）", {"size": 10.5, "bold": True, "color": T.TEXT_2})]]
    right += [sec_runs(a, legend, wk, 9, what=True) for a in f["aux"]] or [[("（沒有）", {"size": 9, "color": T.TEXT_2})]]
    bh = min(max(box_height(left, 6.3, 9.5), box_height(right, 5.95, 9)), 1.9)
    top = 1.2 + bh + 0.12
    for size, cut in ((8.5, 70), (8, 54), (7.5, 40)):
        body = body_at(size, cut)
        pages = paged(row_heights(body, colw, size, **SNUG), 6.95 - top - 0.3, 6.95 - 1.25 - 0.3)
        if len(pages) == 1:
            break
    for k, idx in enumerate(pages, 1):
        s = content(f"第 {st['n']} 站　{st['name']}：每一格看哪一段" + (f"（{k}/{len(pages)}）" if len(pages) > 1 else ""), "AI", size=20,
                    talk=st.get("talk"))
        minimap(s, walk, st["n"])
        y = 1.25
        if k == 1:
            TARGET[("focus", wk, st["n"])] = s
            text(s, 0.4, 1.2, 6.3, bh, left, size=9.5, fill=T.ACCENT_2, tint=0.9, after=2, spacing=1.0, name="主要看的一段")
            text(s, 6.85, 1.2, 6.05, bh, right, size=9, fill=T.ACCENT_5, tint=0.9, after=2, spacing=1.0, name="輔助")
            y = top
        fills = {(i, 4): (LEVC[f["rows"][j]["level"]], 0.9) for i, j in enumerate(idx, 1)}
        rich_table(s, 0.4, y, [head] + [body[j] for j in idx], colw, size, fills, **SNUG)
        text(s, 0.4, 7.02, 12.5, 0.3, [level_runs(8) + [("｜[n]＝全文頁的來源編號　", {"size": 8, "color": T.TEXT_2}),
                                                      ("四種管法、f9 落在哪一格 →", {"size": 8, "color": T.ACCENT_1, "link": ("levels",)})]],
             margin=0, check=False)


# ---------------------------------------------------------------- 每一站的第一張：從哪裡來、接到哪裡（三欄；框與底線的字可以點）
SRC_C = {"一樣": T.ACCENT_5, "同一站": T.ACCENT_2, "地圖": T.ACCENT_4, "紀錄": T.TEXT_2, "文件": T.ACCENT_4, "提示檔": T.ACCENT_3, "程式": T.ACCENT_1}
DST_C = {"人": T.ACCENT_6, "存檔": T.ACCENT_5, "不用": T.ACCENT_5}


def actor_of(wk, n):
    return next(x["actor"] for x in WALKS[wk]["stations"] if x["n"] == n)


def src_style(g, wk, n):
    """從哪裡來的一格 → (顏色, 點了跳到哪)。"""
    k = g["from"][0]
    if k in ("站", "一樣"):
        same = g["from"][1] == wk and g["from"][2] == n
        return ACTC[actor_of(g["from"][1], g["from"][2])], None if same else ("conn", g["from"][1], g["from"][2])
    return SRC_C[k], {"地圖": ("map3",), "文件": ("docs",), "提示檔": ("docs",)}.get(k)


def dst_style(g, wk, n):
    k = g["to"][0]
    if k in WALKS:
        same = k == wk and g["to"][1] == n
        return ACTC[actor_of(k, g["to"][1])], None if same else ("conn", k, g["to"][1])
    return DST_C[k], None


def cut_lines(text, w, size, max_lines):
    """折行之後超過 max_lines 行就截掉、補「…」（寬度估得保守一點：路徑、英文在 Noto 比較寬）。"""
    if max_lines <= 0:
        return "", 0
    mu = int((w - 0.2) * 144 / size * 0.8)
    lines = wrap(text, mu)
    if len(lines) <= max_lines:
        return text, len(lines)
    keep = "".join(lines[:max_lines])
    return keep[:-2] + "…", max_lines


FIT = ((8.5, 3, 3), (8.5, 3, 2), (8.5, 2, 1), (8, 2, 1), (8, 1, 1), (7.5, 1, 1), (7.5, 1, 0), (7, 1, 0))   # (字級, 站與地圖最多幾行, 其他最多幾行；0＝只留標題)


def flow_groups(groups, w, room=5.35):
    """每一格（head、body、main＝站或地圖）排得下的字級與行數：(size, [(head, body, 高度)])；先縮其他的、再縮站的。
    行高照 1.5 倍估（Noto 的中文行高比 JhengHei 高；PowerPoint 裡會留一點空）。"""
    for size, main_lines, other_lines in FIT:
        out = []
        for head, body, main in groups:
            hl = len(wrap(head + "　12,345 字", int((w - 0.2) * 144 / (size + 1) * 0.8)))
            b, bl = cut_lines(body, w, size, main_lines if main else other_lines) if body else ("", 0)
            out.append((head, b, (hl * (size + 1) + bl * size) * 1.5 / 72 + 0.14))
        if sum(h for *_, h in out) + 0.08 * (len(out) - 1) <= room:
            return size, out
    return size, out


def src_body(g):
    return "、".join(f"{a}（{b:,} 字）" if b else a for a, b in g["items"])


def dst_body(g):
    parts = []
    for path, value, desc in g["items"]:
        if path:
            parts.append(f"{path} {trunc(value, 16)}" + (f"→ {desc}" if desc else ""))
        elif desc:
            parts.append(desc)
    return "；".join(dict.fromkeys(parts))


def conn_slide(walk, st):
    wk, n = walk["key"], st["n"]
    s = content(f"第 {n} 站　{st['name']}：從哪裡來、接到哪裡", st["actor"], size=20, talk=st.get("talk"))
    TARGET[("conn", wk, n)] = s
    minimap(s, walk, n)
    top, room = 1.55, 5.35
    mid_x, mid_w = 5.2, 2.9
    lx, lw, rx, rw = 0.4, 4.4, 8.5, 4.43
    text(s, lx, 1.22, lw, 0.3, [[("從哪裡來（這一站收到的）", {"size": 11, "bold": True, "color": T.TEXT_2})]], margin=0.02, check=False)
    text(s, rx, 1.22, rw, 0.3, [[("接到哪裡（這一站交出去的）", {"size": 11, "bold": True, "color": T.TEXT_2})]], margin=0.02, check=False)
    # 中間：這一站
    if st.get("ai"):
        ai = st["ai"]
        tops = list(dict.fromkeys(r["path"].split(" ")[0].split("、")[0].split(".")[0] for r in st.get("keys") or []))
        body = [f"AI 收到 {ai['total']:,} 字（{len(ai['input'])} 則），{ai['ms'] / 1000:.1f} 秒", "照回覆格式寫這幾格：", ("、".join(tops), 8)]
    elif st.get("prog") and st["prog"]["steps"]:
        body = [trunc(x, 46) for x in st["prog"]["steps"][:2 if st.get("conv") else 3]]
    else:
        body = [trunc(st["when"], 80)]
    talk = talk_line(st)
    my, mh = 2.45, 2.75
    box = text(s, mid_x, my, mid_w, mh, [[(f"第 {n} 站", {"size": 11, "bold": True, "color": ACTC[st["actor"]]})],
                                         [(st["name"], {"size": 12.5, "bold": True})]]
               + ([[(talk, {"size": 8.5, "bold": True, "color": T.ACCENT_2})]] if talk else [])
               + [[(b, {"size": 9})] if isinstance(b, str) else [(b[0], {"size": b[1], "bold": True})] for b in body],
               fill=ACTC[st["actor"]], tint=0.8, after=3, anchor=MSO_ANCHOR.MIDDLE, name="這一站")
    link_shape(box, ("st", wk, n))
    text(s, mid_x, my + mh + 0.08, mid_w, 0.5, [[("看這一站的細節（AI 收到的全文、回的每一格）→", {"size": 9, "color": T.ACCENT_1, "link": ("st", wk, n)})]],
         align=PP_ALIGN.CENTER, margin=0.02, check=False)
    # 左右兩欄
    for side, groups, gx, gw in (("src", st["src"], lx, lw), ("dst", st["dst"], rx, rw)):
        if not groups:
            text(s, gx, top, gw, 0.6, [[("（沒有前一站：你在對話裡打的字）" if st["actor"] == "人" else "（沒有）", {"size": 10, "color": T.TEXT_2})]],
                 margin=0.05, check=False)
            continue
        heads = [(("← " if side == "src" else "→ ") + g["head"]) for g in groups]
        bodies = [src_body(g) if side == "src" else dst_body(g) for g in groups]
        mains = [(g["from"][0] in ("站", "地圖")) if side == "src" else (g["to"][0] in WALKS) for g in groups]
        size, laid = flow_groups(list(zip(heads, bodies, mains)), gw, room=room)
        y = top
        ends = []
        for g, (head, body, h) in zip(groups, laid):
            col, key = src_style(g, wk, n) if side == "src" else dst_style(g, wk, n)
            hopt = {"size": size + 1, "bold": True, "color": col}
            rows = [[(head, dict(hopt, link=key) if key else hopt)]
                    + ([(f"　{g['chars']:,} 字", {"size": size - 0.5, "color": T.TEXT_2})] if side == "src" and g.get("chars") else [])]
            if body:
                rows.append([(body, {"size": size})])
            b = text(s, gx, y, gw, h, rows, size=size, fill=col, tint=0.88, after=1, spacing=1.0, margin=0.06, check=False)
            if key:
                link_shape(b, key)
            ends.append((y + h / 2, col))
            y += h + 0.08
        if y - 0.08 > top + room + 0.05:
            WARN.append(f"〈{CUR['title']}〉{side} 放不下：{y - top:.2f} 吋")
        k = len(ends)
        for i, (yy, col) in enumerate(ends):
            ty = my + 0.25 + (mh - 0.5) * (i + 0.5) / k
            if side == "src":
                arrow(s, gx + gw, yy, mid_x, ty, col, 1.0)
            else:
                arrow(s, mid_x + mid_w, ty, gx, yy, col, 1.0)
    # 最下面：上一站、整條路、下一站
    sts = walk["stations"]
    prev = next((x for x in sts if x["n"] == n - 1), None)
    nxt = next((x for x in sts if x["n"] == n + 1), None)
    if prev:
        text(s, 0.4, 6.95, 4.4, 0.3, [[(f"← 上一站：第 {prev['n']} 站　{trunc(prev['name'], 16)}", {"size": 9, "color": T.ACCENT_1, "link": ("conn", wk, prev["n"])})]],
             margin=0, check=False)
    text(s, 5.2, 6.95, 2.9, 0.3, [[("整條路怎麼串起來", {"size": 9, "color": T.ACCENT_1, "link": ("lineage", wk)})]], align=PP_ALIGN.CENTER, margin=0, check=False)
    if nxt:
        text(s, 8.5, 6.95, 4.0, 0.3, [[(f"下一站：第 {nxt['n']} 站　{trunc(nxt['name'], 16)} →", {"size": 9, "color": T.ACCENT_1, "link": ("conn", wk, nxt["n"])})]],
             align=PP_ALIGN.RIGHT, margin=0, check=False)


# ---------------------------------------------------------------- 每一條路一張：整條路怎麼串起來
def key_name(path, desc):
    """一個去處寫在線上的名稱：AI 寫的格子（answers 第 1 項的 text → answers）；程式交出的取說明的前幾個字。"""
    if path:
        return path.split(" ")[0].split("、")[0]
    m = re.search(r"AI 寫的 ([A-Za-z_.]+)", desc)
    return m.group(1).split(".")[0] if m else trunc(desc, 8)


def lineage_slide(walk):
    wk, sts = walk["key"], walk["stations"]
    s = content(f"{walk['title']}：整條路怎麼串起來")
    TARGET[("lineage", wk)] = s
    n_all, gap = len(sts), 0.24
    bw = (12.5 - gap * (n_all - 1)) / n_all
    yN, hN = 3.35, 0.9
    cx = {st["n"]: 0.4 + (st["n"] - 1) * (bw + gap) + bw / 2 for st in sts}
    # 同一段對話（conv 一樣、連著的站）：框起來，框下寫是哪一段；不連著的同一段（主 session）各框一個、寫是哪幾站
    merged = conv_frames(sts)
    for a, b, c in merged:
        x1, x2 = cx[a] - bw / 2 - 0.08, cx[b] + bw / 2 + 0.08
        rect(s, x1, yN - 0.1, x2 - x1, hN + 0.42, T.ACCENT_2, 0.9, radius=0.08)
        lw_ = max(x2 - x1, 2.9)
        text(s, (x1 + x2) / 2 - lw_ / 2, yN + hN + 0.06, lw_, 0.24, [[(conv_label(sts, a, b, c), {"size": 7.5, "color": T.ACCENT_2})]],
             align=PP_ALIGN.CENTER, margin=0, check=False)
    for st in sts:
        c = rect(s, cx[st["n"]] - bw / 2, yN, bw, hN, ACTC[st["actor"]], 0.72, radius=0.15)
        alone = st.get("talk") in TALK_SAY       # 新開一次的 AI 站：框裡多寫一行
        paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(str(st["n"]), {"size": 9, "bold": True, "color": ACTC[st["actor"]]})],
                                                  [(st["short"], {"size": 9 if len(st["short"]) < 6 else 8, "bold": True})]]
              + ([[(TALKN[st["talk"]], {"size": 7, "color": T.TEXT_1})]] if alone else []),
              align=PP_ALIGN.CENTER, spacing=0.95)
        link_shape(c, ("conn", wk, st["n"]))
        if st["n"] > 1:
            arrow(s, cx[st["n"] - 1] + bw / 2, yN + hN / 2, cx[st["n"]] - bw / 2, yN + hN / 2, T.ACCENT_5, 1.25)
    # 上面：跳過中間、交給後面（或前面）的站；同一站交出去的畫成一條，到每一個去處往下
    shared = {sts[0]["n"]} | {st["n"] for st in sts if st["name"].startswith(("翻手冊", "推來之前改了什麼"))}
    fans = []
    for st in sts:
        if st["n"] in shared:
            continue
        outs = {}
        for g in st["dst"]:
            t = g["to"]
            if t[0] != wk or len(t) < 3 or t[2] != t[1] or t[1] in (st["n"], st["n"] + 1):
                continue
            outs[t[1]] = list(dict.fromkeys(key_name(p, d) for p, _, d in g["items"]))
        if outs:
            fans.append((st, outs))
    levels = []
    drops = collections.Counter()
    labels = []      # (層, 起點 x, 字, 顏色)：畫完線再放，同一層的字不疊到下一個
    for st, outs in sorted(fans, key=lambda f: max(abs(t - f[0]["n"]) for t in f[1])):
        lo, hi = min([st["n"], *outs]), max([st["n"], *outs])
        lv = next((i for i, used in enumerate(levels) if all(not (lo < b and a < hi) for a, b in used)), len(levels))
        if lv == len(levels):
            levels.append([])
        levels[lv].append((lo, hi))
        y = yN - 0.32 - lv * 0.36
        col = ACTC[st["actor"]]
        x0 = cx[st["n"]] + 0.12
        xs = {t: cx[t] - 0.3 + 0.15 * drops[t] for t in outs}
        for t in outs:
            drops[t] += 1
        arrow(s, x0, yN, x0, y, col, 1.25, head=False)
        arrow(s, min([x0, *xs.values()]), y, max([x0, *xs.values()]), y, col, 1.25, head=False)
        for t, x in xs.items():
            arrow(s, x, y, x, yN - (0.1 if any(a <= t <= b for a, b, _ in merged) else 0), col, 1.25)
        keys = list(dict.fromkeys(k for ks in outs.values() for k in ks))
        labels.append((lv, min([x0, *xs.values()]) + 0.02, y, keys, f" → 第 {'、'.join(str(t) for t in sorted(outs))} 站", f"第 {st['n']} 站的 ", col))
    for lv, x, y, keys, tail, head, col in labels:
        right = min([x2 for lv2, x2, *_ in labels if lv2 == lv and x2 > x] + [12.9]) - 0.08
        k = len(keys)
        while True:
            lab = head + "、".join(keys[:k]) + ("…" if k < len(keys) else "") + tail
            if k <= 1 or sum(units(c) for c in lab) * 7.5 / 144 / 0.92 <= right - x:
                break
            k -= 1
        text(s, x, y - 0.24, right - x, 0.22, [[(lab, {"size": 7.5, "color": col, "bold": True})]], margin=0, check=False)
    # 下面：推來的內容、手冊、資料地圖送到哪幾站
    buses = []
    for src_n in sorted(shared):
        users = sorted({x["n"] for x in sts for g in x["src"] if g["from"][0] == "站" and g["from"][1:] == [wk, src_n] and x["n"] != src_n})
        if users:
            name = next(x for x in sts if x["n"] == src_n)
            buses.append((cx[src_n], users, ACTC[name["actor"]], f"第 {src_n} 站{name['short']}的內容 → 第 {'、'.join(map(str, users))} 站", ("conn", wk, src_n)))
    users = sorted({x["n"] for x in sts for g in x["src"] if g["from"][0] == "地圖"})
    if users:
        buses.append((None, users, T.ACCENT_4, f"資料地圖（程式照地圖檔＋那一刻的快照畫給 AI 看的）→ 第 {'、'.join(map(str, users))} 站", ("map3",)))
    yb = yN + hN + 0.6
    for k, (x_src, users, col, lab, key) in enumerate(buses):
        y = yb + k * 0.42
        x_first = x_src if x_src is not None else 0.4
        if x_src is not None:
            arrow(s, x_src, yN + hN, x_src, y, col, 1.25, head=False)
        arrow(s, x_first, y, cx[max(users)] + 0.06 + 0.1 * k, y, col, 1.25, head=False)
        for u in users:
            ux = cx[u] + 0.06 + 0.1 * k
            arrow(s, ux, y, ux, yN + hN + (0.32 if any(a <= u <= b for a, b, _ in merged) else 0), col, 1.25)
        text(s, x_first + 0.05, y + 0.02, 8.0, 0.22, [[(lab, {"size": 7.5, "bold": True, "color": col, "link": key})]], margin=0, check=False)
    text(s, 0.4, 6.75, 12.5, 0.55,
         [[("上面的線：", {"size": 9, "bold": True}), ("一站寫的哪幾格跳過中間、交給後面哪幾站（下一站的箭頭不另外畫）。", {"size": 9}),
           ("下面的線：", {"size": 9, "bold": True}), ("推來的內容、手冊、推來之前改了什麼、資料地圖這些共用的，送到哪幾站。", {"size": 9}),
           ("橘色的框：", {"size": 9, "bold": True}), ("同一段對話（每一輪整段再送）；框裡寫「新開一次」的 AI 站只送那一次的 system＋一則 user。", {"size": 9}),
           ("點一站：", {"size": 9, "bold": True}), ("跳到那一站的「從哪裡來、接到哪裡」。", {"size": 9})]], margin=0, check=False)


def station_slide(walk, st):
    s = content(f"第 {st['n']} 站　{st['name']}", st["actor"], talk=st.get("talk"))
    TARGET[("st", walk["key"], st["n"])] = s
    minimap(s, walk, st["n"])
    left_column(s, st, walk["key"])
    if st.get("ai"):
        ai_middle_right(s, st)
        if st.get("focus"):
            focus_pages(walk, st)
        if st.get("keys"):
            keys_pages(walk, st, st["keys"], st["keys_head"], "AI 回的每一格：程式拿去做什麼", st["ai"]["format_src"])
        if st.get("keys_more"):
            km = st["keys_more"]
            keys_pages(walk, st, km["rows"], "整合的 AI 收到每一段的 summary 與程式列好的事實，只寫回答與沒看到的地方；它回的每一格都放進領域 session 收到的執行結果。",
                       f"AI 回的每一格：{km['title']}", km["src"], km["ms"])
        if st["ai"].get("turns"):
            turns_slide(walk, st)
        fulltext_pages(walk, st)
    else:
        prog_right(walk, s, st)


# =========================== 投影片 ===========================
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
for a, b in (("每一條路", "先一張「整條路怎麼串起來」：哪一站交給哪幾站、同一段對話框在一起、共用的送到哪幾站"),
             ("每一站的第一張", "從哪裡來、接到哪裡：左邊收到的每一樣從哪一站來，右邊交出去的每一格接到哪一站"),
             ("最上面一排", "這一條路的每一站，現在這一站亮起來；顏色是誰做的"),
             ("左邊三格", "誰叫它、什麼時候（程式的檔案:行號）／讀了哪些文件（不是程式）／交給下一站"),
             ("右邊（AI 的站）", "AI 收到的每一則與字數、回覆格式（AI 只能照它寫）、AI 回的"),
             ("右邊（程式的站）", "這一站做的步驟、讀到與做出來的原文"),
             ("每一格看哪一段", "AI 的站後面一張：主要看的一段、輔助、說明裡那一句、程式管到哪（挑、對、信、不用）、接到哪裡"),
             ("AI 回的每一格", "再一張：這一次寫的每一格、程式拿去做什麼、接到哪一站的哪一段"),
             ("後面的灰底頁", "那一站 AI 收到的全文；前面站已經列過的只寫「跟第幾站一字不差」")):
    text(s, 0.4, y, 1.9, 0.5, [[(a, {"size": 11, "bold": True})]], fill=T.ACCENT_5, tint=0.8, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 2.4, y, 4.3, 0.5, [b], size=10, anchor=MSO_ANCHOR.MIDDLE, check=False)
    y += 0.555
text(s, 0.4, y + 0.02, 6.3, 0.45, [[("可以點：", {"size": 10, "bold": True, "color": T.ACCENT_1}),
                                   ("最上面一排的每一站、藍色字、方框——跳到那一頁（放映時點；編輯畫面 Ctrl＋點）；下一張是章節", {"size": 9.5})]],
     margin=0.02, check=False)
text(s, 7.0, 1.3, 6.0, 0.4, [[("誰做的（站的顏色）", {"size": 16, "bold": True})]], check=False)
y = 1.8
for a, b in (("系統", "推來事件；演練時由程式代替調度系統"), ("程式", "照寫好的規則做事：查紀錄、核對、組訊息、執行、組回覆"),
             ("AI", "本機的模型：只在要判斷的地方出手；每一次只看得到送給它的字"), ("人", "你：在 Web 或 CLI 問")):
    chip(s, 7.0, y, 1.9, 0.4, ACTN[a], ACTC[a], 11)
    text(s, 9.0, y - 0.04, 4.0, 0.5, [b], size=10.5, check=False)
    y += 0.5
text(s, 7.0, y, 6.0, 0.55, [[("AI 的站右上角另外寫：", {"size": 9.5, "bold": True, "color": T.ACCENT_2}),
                            ("新開一次（只送那一次的 system＋一則 user）或一段對話（前面的每一則整段再送）", {"size": 9.5})]],
     margin=0.02, name="新開一次或一段對話")
text(s, 7.0, 4.35, 6.0, 0.4, [[("全文頁的字：顏色＝種類，[數字]＝來源", {"size": 16, "bold": True})]], check=False)
y = 4.8
for c, n in CATN.items():
    text(s, 7.0, y, 6.0, 0.36, [[("■ ", {"size": 12, "color": CATC[c]}), (n, {"size": 10.5})]], margin=0.02, check=False)
    y += 0.37

s = content("這份簡報的章節（點一章跳過去）")
chapters = [("整條路", "三條路一覽、在哪裡分岔、所有可能的路、一次叫 AI 送什麼、回覆格式、文件", ("ch", "整條路")),
            ("每一格看哪一段", "AI 的每一站：看哪一段 → 程式管到哪（挑對信不用）→ 接到哪裡；實例、f9、所有的格子", ("focus_ch",)),
            ("資料地圖（知識拓樸）", "推來那一刻系統給的兩樣、地圖寫什麼、程式照地圖做的三件事", ("map_ch",))]
chapters += [(w["title"], f"{trunc(w['case'], 40)}——逐站看全文、每一格", ("walk", w["key"])) for w in D["walks"]]
chapters += [("短例子", f"{len(D['examples'])} 件真的跑過的事，一件一張：每一步誰判的、看哪一段、寫了什麼、接著怎麼走", ("examples",)),
             ("跟業界比", "把一件事拆成很多小判斷：業界也這樣做嗎、要注意什麼、怎麼一關一關量", ("industry",)),
             ("附錄", "這份簡報引用的程式、怎麼重產", ("appendix",))]
y = 1.3
for name, what, key in chapters:
    b = text(s, 0.4, y, 3.4, 0.46, [[(name, {"size": 12, "bold": True, "color": T.ACCENT_1})]], fill=T.ACCENT_1, tint=0.88, anchor=MSO_ANCHOR.MIDDLE,
             check=False)
    link_shape(b, key)
    text(s, 3.95, y, 8.95, 0.46, [[(what, {"size": 10.5})]], anchor=MSO_ANCHOR.MIDDLE, name="章節")
    y += 0.56

section_mark("整條路")
s = content("三條路：每一站是誰做的、讀了什麼")
TARGET[("ch", "整條路")] = s
y = 1.22
for w in D["walks"]:
    sts = w["stations"]
    text(s, 0.4, y, 12.5, 0.3, [[(w["title"], {"size": 12, "bold": True}), (f"（{w['case']}）", {"size": 10, "color": T.TEXT_2}),
                                 ("　整條路怎麼串起來 →", {"size": 10, "color": T.ACCENT_1, "link": ("lineage", w["key"])})]], margin=0, check=False)
    gap = 0.06
    bw = (W - 0.8 - gap * (len(sts) - 1)) / len(sts)
    xs = {st["n"]: 0.4 + (st["n"] - 1) * (bw + gap) for st in sts}
    by = y + 0.6
    # 同一段對話：淡橘底框在一起、上面寫是哪一段；新開一次的 AI 站：上面寫「新開一次」
    for a, b, c in conv_frames(sts):
        x1, x2 = xs[a] - 0.03, xs[b] + bw + 0.03
        rect(s, x1, by - 0.06, x2 - x1, 0.87, T.ACCENT_2, 0.86, radius=0.12)
        ns = [st["n"] for st in sts if st.get("conv") == c]
        lab = (f"一段對話：{conv_name(c)}（第 {'、'.join(map(str, ns))} 站）" if len(ns) > b - a + 1
               else f"一段對話（{c.split(' ', 1)[1]}）" if a == b else f"一段對話：{conv_name(c)}")
        lw_ = max(x2 - x1, 2.9 if len(ns) > b - a + 1 else 1.2)
        text(s, (x1 + x2) / 2 - lw_ / 2, y + 0.34, lw_, 0.2, [[(lab, {"size": 7.5, "bold": True, "color": T.ACCENT_2})]],
             align=PP_ALIGN.CENTER, margin=0, check=False)
    for st in sts:
        x = xs[st["n"]]
        if st.get("talk") in TALK_SAY:
            text(s, x - 0.2, y + 0.34, bw + 0.4, 0.2, [[(TALKN[st["talk"]], {"size": 7.5, "bold": True, "color": T.ACCENT_2})]],
                 align=PP_ALIGN.CENTER, margin=0, check=False)
        c = rect(s, x, by, bw, 0.75, ACTC[st["actor"]], 0.75, radius=0.15)
        paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(str(st["n"]), {"size": 9, "bold": True, "color": ACTC[st["actor"]]})],
                                                  [(st["short"], {"size": 10 if len(st["short"]) < 6 else 9, "bold": True, "color": T.TEXT_1})]],
              align=PP_ALIGN.CENTER, spacing=0.95)
        link_shape(c, ("conn", w["key"], st["n"]))
        if st["n"] > 1:
            arrow(s, x - gap - 0.005, by + 0.375, x + 0.005, by + 0.375, T.ACCENT_5, 1)
        tags = list(dict.fromkeys(doc_tag(r[0]) for r in st["reads"]))
        if tags:
            text(s, x, by + 0.84, bw, 0.45, [[("、".join(tags), {"size": 7.5, "color": T.ACCENT_4})]], align=PP_ALIGN.CENTER, margin=0, check=False)
    y += 1.8
text(s, 0.4, 6.75, 12.5, 0.55,
     [[("框：藍＝程式、橘＝AI、灰＝系統、紅＝你；淡橘底連在一起的＝同一段對話（前面整段再送）；上面寫「新開一次」的 AI 站只送那一次的 system＋一則 user。"
        "紫字：那一站讀的文件。點一站跳到那一站。路線一、二前三站一樣，第 2 站翻完手冊決定走哪一條（下一張）。", {"size": 9, "color": T.TEXT_2})]],
     margin=0, name="三條路的說明")

s = content("在哪裡分岔、看什麼決定")
rows = [["在哪裡", "看什麼（程式判斷）", "怎麼走"],
        ["翻完手冊（第 2 站）", "推來那一行的代碼對上一節的「適用」，而且〈建議表〉有一列「做」的條件對上了", "對上：手冊查到原因 → 路線一；沒有：路線二"],
        ["推來之前改了什麼（第 3 站）", "推來那一行的代碼歸地圖哪幾節的「影響」管；那幾節推來那一刻之前有沒有紀錄",
         "不分岔：兩條路都做，查到的行加進已知，後面每一站都看得到"],
        ["手冊有「查（固定）」的建議（路線一第 4 站選建議）", "程式先試查每一項，有新的行才給 AI 選；都沒有新的行就不叫 AI",
         "AI 選一項：程式查、加進已知、再給它選；寫 answer＝照手冊回答、own＝不照手冊、自己查"],
        ["核對手冊（路線一第 5 站）", "AI 寫「對得上」或「對不上」；對不上要寫它認為的原因", "對得上：照手冊，交辦一次只問處理建議；對不上：當成猜測 1 去查證"],
        ["查證一個猜測（路線二第 6 站，領域 session）", "AI 寫判定（成立／不成立／查不到），而且回答過了程式的核對",
         "成立：判根據；不成立：下一個猜測；都不成立：請值班的人確認"],
        ["判根據（路線二第 8 站）", "只給查證第 1 項引用的行、不給查證的說法：有沒有一行寫著這個原因（引用到改動的，另外問改了會不會比較早或比較常）",
         "算：停在這個猜測；不算：下一個猜測"],
        ["查證成立之後（路線二第 9～10 站）", "有地圖（核對手冊另提的原因也是）；一件事只往下一次",
         "程式照地圖列下一站；AI 選一站、「這就是原因」或自己找；選了站就再查證一次"],
        ["領域 session 每一輪", "AI 寫的 state：domains／skill／report；程式核對它選的、填的、回報的", "照 state 走；核對沒過就交回同一段對話、請它改"],
        ["技能跑出來的原文太長", f"超過門檻（{D['tool_threshold']} token）",
         "切段交給提煉的 AI 整理重點（路線二第 7 站）；整理的不比原文短就給原文（路線一第 9 站）"],
        ["主 session 寫的 action", "null、用技能、或「交辦」；交辦的每一項要是你的原話", "交辦：開領域 session；做完把報告接回主 session（入口 A）"]]
table(s, 0.4, 1.25, 12.5, rows, [2.9, 5.0, 4.6], size=9.5, h_row=0.5, wk=None)
text(s, 0.4, 7.0, 12.5, 0.3, [[("每一個分岔怎麼走、各有一個真的例子 →〈所有可能的路〉", {"size": 9.5, "color": T.ACCENT_1, "link": ("routes",)})]], margin=0, check=False)

# 所有可能的路：推來一件事的每一個分岔（pushed.investigate；例子可以點）
WALK_NAME = {"C1": "路線一", "D2": "路線二", "A": "入口 A"}


def ex_runs(v, size):
    """例子那一格：ex:ex1 → 例子 1（跳到那一張）；walk:C1 → 路線一；walk:C1:4 → 路線一第 4 站；括號的是沒有例子的原因。"""
    link = {"size": size, "color": T.ACCENT_1}
    if v.startswith("ex:"):
        return [(f"例子 {v[5:]}", dict(link, link=("ex", v[3:])))]
    if v.startswith("walk:"):
        p = v.split(":")
        if len(p) == 2:
            return [(WALK_NAME[p[1]], dict(link, link=("walk", p[1])))]
        return [(f"{WALK_NAME[p[1]]} 第 {p[2]} 站".replace("路線一 ", "路線一").replace("路線二 ", "路線二"), dict(link, link=("conn", p[1], int(p[2]))))]
    return [(v, {"size": size - 0.5, "color": T.TEXT_2})]


def lv_runs(v, size, opt=None):
    """字裡的（挑）（對）（信）用那一種管法的顏色。"""
    out = []
    for part in re.split(r"(（(?:挑|對|信)）)", v):
        m = re.fullmatch(r"（(挑|對|信)）", part)
        if m:
            out.append((part, {"size": size, "bold": True, "color": LEVC[m.group(1)]}))
        elif part:
            out.append((part, dict(opt or {}, size=size)))
    return out


colw = [3.0, 5.15, 2.6, 1.75]
head = [["什麼時候"], ["怎麼走"], ["誰決定的（管法）"], ["例子（可以點）"]]
top = 1.62
ROUTE_FIT = dict(SNUG, lh=1.45, pad=0.06)          # 這張大多是一行的列
for size in (9.5, 9, 8.5, 8):
    body = [[[[(a, {"bold": True})]], [b], [lv_runs(c, size)], [ex_runs(d, size)]] for a, b, c, d in D["routes"]]
    pages = paged(row_heights(body, colw, size, **ROUTE_FIT), 6.95 - top - 0.3, 6.95 - 1.25 - 0.3)
    if len(pages) == 1:
        break
for k, idx in enumerate(pages, 1):
    s = content("所有可能的路：推來一件事的每一個分岔" + (f"（{k}/{len(pages)}）" if len(pages) > 1 else ""))
    y = 1.25
    if k == 1:
        TARGET[("routes",)] = s
        text(s, 0.4, 1.2, 12.5, 0.36,
             [[("照 " + D["code"]["investigate"] + " 寫的；預設＝只留猜測關著（現在的設定）、只留猜測＝打開（f9 演練用）。括號是管法：", {"size": 9})]
              + lv_runs("（挑）只能選、（對）程式核對、（信）程式管不到", 9)], size=9, margin=0.02, name="所有可能的路的說明")
        y = top
    rich_table(s, 0.4, y, [head] + [body[j] for j in idx], colw, size, **ROUTE_FIT)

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
                                "選建議、核對手冊、列猜測的 AI 看不到領域 session 查了什麼；判根據只拿到引用的行，看不到查證的說法。", {"size": 10.5})]],
     fill=T.ACCENT_5, tint=0.85, after=4, name="AI 看不到的")
text(s, 6.9, 1.3, 6.0, 0.4, [[("兩種叫法（每一個 AI 的站右上角寫它是哪一種）", {"size": 14, "bold": True})]], check=False)
text(s, 6.9, 1.8, 6.0, 2.3, [[("新開一次（乾淨的 session）", {"size": 12, "bold": True, "color": T.ACCENT_2})],
                             [("只有 system＋一則 user，問完就丟，跟前面的對話無關：選建議、核對手冊、列猜測、判根據、往下一層選站；"
                               "提煉是每一段各新開一次。要給它看的（已知、引用的行、地圖）由程式寫進那一則 user。", {"size": 10.5})],
                             [("存在 logs/plan_jobs、extract_jobs 的 calls.jsonl（system、user、回的原文）", {"size": 9, "color": T.TEXT_2})]],
     fill=T.ACCENT_2, tint=0.92, after=4, name="新開一次")
text(s, 6.9, 4.25, 6.0, 2.6, [[("一段對話（session）", {"size": 12, "bold": True, "color": T.ACCENT_2})],
                              [("領域 session、主 session：每一輪把整段對話（system＋到目前的每一則）再送一次，越來越長；"
                                "最後一則後面另外接「目前狀態」（不存進對話）。交辦或查證一次就開一段新的領域 session；整條路的圖上，同一段的站框在一起。", {"size": 10.5})],
                              [(f"程式：{D['code']['fit']}（領域 session）、{D['code']['main_chat']}（主 session）", {"size": 9, "color": T.TEXT_2})],
                              [("存在 logs/domain_jobs 的 job.json（整段對話）與 calls.jsonl（每一次送出的最後一則與回的）", {"size": 9, "color": T.TEXT_2})]],
     fill=T.ACCENT_2, tint=0.92, after=4, name="一段對話")

s = content("AI 回的格式：每一格都有去處")
ex = next(st for st in WALKS["C1"]["stations"] if st["short"] == "核對手冊")
text(s, 0.4, 1.2, 5.3, 0.35, [linked(f"例：路線一第 {ex['n']} 站（核對手冊）AI 回的 JSON", None, {"size": 12, "bold": True})], margin=0.02, check=False)
jx, jy, jw = 0.4, 1.6, 5.3
rect(s, jx, jy, jw, 0.45 + 0.5 * len(ex["keys"]), T.ACCENT_2, 0.92)
text(s, jx + 0.1, jy + 0.05, 1.0, 0.3, [[("{", {"size": 12, "bold": True})]], margin=0, check=False)
ys = {}
for k, r in enumerate(ex["keys"]):
    y = jy + 0.32 + 0.5 * k
    ys[r["path"]] = y + 0.2
    text(s, jx + 0.25, y, jw - 0.35, 0.42, [[(f'"{r["path"]}": ', {"size": 10.5, "bold": True, "color": WHOC[r["who"]]}),
                                             (trunc(r["value"], 22), {"size": 9.5})]], margin=0.02, anchor=MSO_ANCHOR.MIDDLE, check=False)
dests = [("程式", "程式拿去用：決定走哪條路、去查什麼、怎麼執行",
          "例：match＝對不上 → 去查證；target＋check → 程式查紀錄；pick → 程式查那一項、加進已知；state＝skill → 接上參數表單"),
         ("AI", "原文放進下一個 AI 的上下文",
          "例：guess → 工作單的「猜測 1」；domains → 【技能清單】；skill → 【參數表單】"),
         ("人", "放進給人看的回覆（程式核對過、程式排）",
          "例：answers → 回覆的每一項，附出處那一行的原文；reason → 回覆【查過的建議】、【往下一層】的括號裡"),
         ("—", "程式不用",
          "例：thought——但整則回覆留在同一段對話裡，下一輪 AI 會再看到")]
bx, bw, by = 6.7, 6.2, 1.25
box_y = {}
for who, head, eg in dests:
    text(s, bx, by, bw, 1.15, [[(head, {"size": 12, "bold": True, "color": WHOC[who]})], [(eg, {"size": 10})]], fill=WHOC[who], tint=0.88, after=3,
         name="去處")
    box_y[who] = by + 0.57
    by += 1.27
for r in ex["keys"]:
    arrow(s, jx + jw, ys[r["path"]], bx, box_y[r["who"]], WHOC[r["who"]], 1.25)
fy = jy + 0.45 + 0.5 * len(ex["keys"]) + 0.3          # JSON 下面：格式從哪裡來（窄一點，不擋到往右的箭頭）
text(s, 0.4, fy, 5.2, min(7.05 - fy, 2.55),
     [[("格式從哪裡來：", {"size": 10.5, "bold": True})],
      [("程式叫 AI 時把回覆格式（JSON schema）一起送，Ollama 只讓模型寫出符合的 JSON。「只能寫…」的那幾個字是程式認的字（程式的常數：config.BOOK_MATCH、"
        "playbook.CHECKS…），提示檔也用同一組字跟 AI 說明每一個是什麼意思。", {"size": 10})],
      [("每一個 AI 的站後面多一張「AI 回的每一格」：這一次寫了什麼、程式拿去做什麼、接到哪一站的哪一段。", {"size": 10})],
      [("全文頁的標籤也寫了格子的名稱，例：路線二第 6 站的全文頁裡「第 4 站 AI 寫的 guesses 第 1 筆的 guess」。", {"size": 10})]],
     fill=T.ACCENT_5, tint=0.88, after=4, name="格式從哪裡來")

s = content("回覆格式：在哪幾站、哪一格決定下一步")
TARGET[("formats",)] = s
rows = [["回覆格式（agent_core/schemas.py）", "在哪幾站", "格子", "程式最看重的那一格"],
        ["pick_schema（選一個）", "路線一第 4 站（選建議）；路線二第 10 站（往下一層）", "pick、reason", "pick 只能寫程式列的編號，或 answer、own"],
        ["book_check_schema（核對手冊）", "路線一第 5 站", "match、guess、expect、target、check", "match 決定查不查證；target＋check 由程式去查"],
        ["guesses_schema（列猜測）", "路線二第 4 站", "guesses：每一筆 guess、expect、target、check", "一筆一個猜測，程式照順序查證"],
        ["basis_check_schema（判根據）", "路線二第 8 站", "line、reason、basis", "basis：有一行寫著才算；line 只能選推來之前的引用行"],
        ["direction_schema（判根據：一筆改動）", "這兩件沒走到（引用的行裡沒有改動）", "reason、answer", "answer：改了之後比較早或比較常才算"],
        ["domain_session_schema（領域 session 每一輪）", "路線一第 6、7、10 站；路線二第 6 站；入口 A 第 4、5、9、10 站",
         "thought、state、domains、skill、answers、reply", "state：domains／skill／report，程式只讀那一種要的格"],
        ["domain_form_schema（參數表單）", "技能：入口 A 第 6、7 站；工具：路線一第 8 站", "技能：thought、params（每個參數 quote、value）；工具：thought、args",
         "params、args：核對過才執行"],
        ["EXTRACT_WORKER_SCHEMA（提煉每一段）", "路線二第 7 站", "relevant、facts、errors、summary", "facts：程式核對、程式列"],
        ["TOOL_SUMMARY_MERGE_SCHEMA（提煉的整合）", "路線二第 7 站", "answer、not_covered、suggested_questions、related_records、index_hint",
         "answer：核對回答的字在原文裡"],
        ["agent_reply_schema（主 session）", "入口 A 第 2、11 站", "thought、reply、action（有交辦的報告時多 answers）", "action：交辦；answers：照項目排給你"]]
table(s, 0.4, 1.25, 12.5, rows, [3.5, 3.3, 3.2, 2.5], size=9, h_row=0.5, wk=None)
text(s, 0.4, 6.85, 12.5, 0.4, [[("每一個 AI 的站後面那一張「AI 回的每一格」，照這一次寫的值逐格說明；格式規定是程式從 schema 產生的，不是手寫的。"
                                 "另外 directions_schema（想方向）只在只留猜測關掉時用，這份簡報沒有。",
                                 {"size": 9.5, "color": T.TEXT_2}),
                                ("　每一站只問一件事、只能照格式選——業界怎麼看這種做法 →〈跟業界比〉", {"size": 9.5, "color": T.ACCENT_1, "link": ("industry",)})]],
     margin=0, check=False)

s = content("文件（不是程式）：誰、在哪一站讀")
TARGET[("docs",)] = s
rows = [["文件", "寫的是什麼", "在哪一站被讀"]] + [[d[0], d[1], d[2]] for d in D["docs"]]
table(s, 0.4, 1.25, 12.5, rows, [4.3, 4.4, 3.8], size=9, h_row=0.36)

# ---------------------------------------------------------------- 每一格看哪一段（一章：實例、四種管法、所有的格子）
section_mark("每一格看哪一段")
TARGET[("focus_ch",)] = divider("每一格看哪一段", [
    "AI 收到的上下文很長，可是每一站要判斷的都有一段主要看的；其他的是輔助（幫忙看懂，不是判斷的根據）",
    "每一格：看哪一段 → 程式管到哪（挑、對、信、不用）→ 接到哪裡",
    "每一個 AI 的站多一張這種表（在「AI 回的每一格」前面）；這一章先看一個實例、四種管法，再看所有的格子"])


def short_log(ln):
    """紀錄的一行去掉時間與等級：「rosout.log:583　SCH_CONFLICT robot=tb2 …」。"""
    m = re.match(r"^(\S+:\d+)　\S+ \[\w+\] [\w.]+：(.*)$", ln)
    return f"{m.group(1)}　{m.group(2)}" if m else trunc(ln, 120)


g = D["guess_trace"]
s = content("實例：列猜測的 3 個猜測，各從哪一段來")
TARGET[("gtrace",)] = s
text(s, 0.4, 1.2, 12.5, 0.62,
     [linked(f"{g['here']}（列猜測）主要看【已知】與【對象在這段時間的其他紀錄】（附上的），寫 3 個猜測，程式照順序一個一個查證。", None, {"size": 11}),
      [("說明裡那一句：", {"size": 10, "bold": True}), (f"「{g['said']['text']}」", {"size": 10, "bold": True, "color": T.ACCENT_6}),
       ("　" + g["said"]["src"], {"size": 8, "color": T.TEXT_2})]], margin=0.02, check=False)
y = 1.9
for x, w_, h_ in ((0.4, 6.0, "從哪一段來（AI 收到的原文）"), (6.75, 3.3, "AI 寫的猜測（guess、target）"), (10.25, 2.65, "怎麼來的")):
    text(s, x, y, w_, 0.28, [[(h_, {"size": 10, "bold": True, "color": T.TEXT_2})]], margin=0.02, check=False)
y += 0.3
for r in g["rows"]:
    real = r["where"] == "已知"
    col = T.ACCENT_3 if real else T.ACCENT_6
    src = []
    for head_, ls in r["from"]:
        src.append([(head_, {"size": 8.5, "bold": True})])
        src += [[(short_log(ln), {"size": 7.5})] for ln in ls[:3]]
        if len(ls) > 3:
            src.append([(f"…（一共 {len(ls)} 行，後面 {len(ls) - 3} 行略）", {"size": 7.5, "color": T.TEXT_2})])
    mid = [[(f"猜測 {r['n']}", {"size": 10, "bold": True, "color": T.ACCENT_2})], [(r["guess"], {"size": 9})],
           [("target：" + r["target"], {"size": 8, "color": T.TEXT_2})]]
    rgt = [[("已知裡的改動：真的要查的" if real else "把附上的換句話說", {"size": 10, "bold": True, "color": col})], [(r["read"], {"size": 9})]]
    hh = max(box_height(src, 6.0, 7.8), box_height(mid, 3.3, 9), box_height(rgt, 2.65, 9))
    text(s, 0.4, y, 6.0, hh, src, size=7.5, fill=T.BACKGROUND_1, tint=0.0, line=col, after=1, spacing=1.0, name="猜測的出處")
    text(s, 6.75, y, 3.3, hh, mid, size=9, fill=T.ACCENT_2, tint=0.9, after=2, spacing=1.0, name="猜測")
    text(s, 10.25, y, 2.65, hh, rgt, size=9, fill=col, tint=0.9, after=2, spacing=1.0, name="怎麼來的")
    arrow(s, 6.4, y + hh / 2, 6.75, y + hh / 2, col, 1.75)
    y += hh + 0.1
text(s, 0.4, y + 0.02, 12.5, 6.98 - y - 0.02,
     [[("結果：", {"size": 9.5, "bold": True}), (g["result"], {"size": 9.5})],
      [("這一格程式管到哪：", {"size": 9.5, "bold": True}),
       ("guess 是「信」：寫成什麼，程式都照著查（target、check 才是「對」）。說明裡那一句管不住它——3 個裡 2 個是把附上的換句話說。", {"size": 9.5})]],
     size=9.5, fill=T.ACCENT_5, tint=0.88, after=3, spacing=1.0, name="結果")

s = content("程式管到哪：挑、對、信、不用")
TARGET[("levels",)] = s
rows = [[["管法"], ["是什麼"], ["程式管得到的"], ["哪幾格（例）"]]] + [[[[(a, {"bold": True, "color": LEVC[a]})]], [b], [c], [d]] for a, b, c, d in D["levels"]]
h = rich_table(s, 0.4, 1.25, rows, [1.0, 4.3, 4.3, 2.9], 9.5, {(i, 0): (LEVC[r[0]], 0.85) for i, r in enumerate(D["levels"], 1)}, **SNUG)
F9 = D["f9"]
by = collections.Counter()
for r in F9["rows"]:
    by[r[0]] += int(r[3])
y = 1.25 + h + 0.22
text(s, 0.4, y, 12.5, 0.32, [[("f9（H、I 兩組沒看過的事，每個模型 18 件）沒說對的，落在哪一格", {"size": 12, "bold": True}),
                             ("　" + F9["miss"] + "（" + F9["src"] + "）", {"size": 8.5, "color": T.TEXT_2})]], margin=0.02, check=False)
y += 0.36
rows = [[["管法"], ["格子"], ["沒說對的是哪一種"], ["次數"]]] + [[[[(a, {"bold": True, "color": LEVC[a]})]], [b], [c], [[(d, {"bold": True})]]] for a, b, c, d in F9["rows"]]
h = rich_table(s, 0.4, y, rows, [1.0, 2.6, 7.9, 1.0], 9, {(i, 0): (LEVC[r[0]], 0.85) for i, r in enumerate(F9["rows"], 1)}, **SNUG)
y += h + 0.12
text(s, 0.4, y, 12.5, 6.98 - y,
     [[("說錯的（不是沒說對）：", {"size": 9.5, "bold": True})] + [x for a, b, c in F9["wrong"] for x in ((a, {"size": 9.5, "bold": True, "color": LEVC[a]}), (f" {b}：{c}　", {"size": 9.5}))],
      [(F9["misplaced"], {"size": 9.5})],
      [("看得出來：", {"size": 10, "bold": True}),
       (f"沒說對的 {sum(by.values())} 次，{by['信']} 次在「信」的格子（程式管不到，只靠說明裡那一句），{by['對']} 次在「對」的格子（程式擋下或核對）。", {"size": 10})]],
     fill=T.ACCENT_5, tint=0.88, after=3, spacing=1.0, name="f9 落在哪一格")


def at_runs(at, size):
    """「在哪幾站」的一筆 → 跳到那一站的「每一格看哪一段」；ex:ex2 → 例子 2。"""
    link = {"size": size, "color": T.ACCENT_1}
    if at.startswith("ex:"):
        return [(f"例子 {at[5:]}", dict(link, link=("ex", at[3:])))]
    m = REF_RX.fullmatch(at)
    return [(at, dict(link, link=("focus", WALK_KEY[m.group(1).strip()], int(m.group(2)))))]


FS = D["focus_sum"]
colw = [1.45, 1.75, 0.55, 1.95, 3.9, 1.65, 1.25]
head = [["哪一種站"], ["格子"], ["管法"], ["主要看的一段"], ["程式怎麼管"], ["接到哪裡"], ["在哪幾站"]]
top = 1.85
for size in (8.5, 8):
    body = [[[[(r["kind"], {"bold": True})]], [[(r["field"], {"bold": True})]], [[(r["level"], {"bold": True, "color": LEVC[r["level"]]})]],
             ["、".join(r["main"]) or "—"], [r["how"]], [r["gist"]], [at_runs(a, size) for a in r["at"]]] for r in FS]
    pages = paged(row_heights(body, colw, size, **SNUG), 6.95 - top - 0.3, 6.95 - 1.25 - 0.3)
    if len(pages) <= 4:
        break
for k, idx in enumerate(pages, 1):
    s = content(f"所有的格子：看哪一段 → 程式管到哪 → 接到哪裡（{k}/{len(pages)}）", size=22)
    y = 1.25
    if k == 1:
        TARGET[("fsum",)] = s
        text(s, 0.4, 1.2, 12.5, 0.6, [[("每一種 AI 的站一組；同一種站在不同的路上、格子一樣的併成一列（例：領域 session 的回報在 4 站）。不列程式不拿的格（thought…）。", {"size": 9.5}),
                                     ("「在哪幾站」可以點：跳到那一站的「每一格看哪一段」；例子跳到那一個短例子。", {"size": 9.5})]], margin=0.02, name="總表的說明")
        y = top
    rows, prev = [head], None
    for i, j in enumerate(idx):
        r = list(body[j])
        if FS[j]["kind"] == prev and i:
            r[0] = [""]                 # 同一種站：只在第一列（或換頁後的第一列）寫
        prev = FS[j]["kind"]
        TARGET.setdefault(("fsum", FS[j]["kind"]), s)
        rows.append(r)
    rich_table(s, 0.4, y, rows, colw, size, {(i, 2): (LEVC[FS[j]["level"]], 0.88) for i, j in enumerate(idx, 1)}, **SNUG)
    text(s, 0.4, 7.02, 12.5, 0.3, [level_runs(8)], margin=0, check=False)

# ---------------------------------------------------------------- 資料地圖（知識拓樸）一章
M = D["map"]
N_SEC = sum(len(rows) for _, rows in M["groups"])
section_mark("資料地圖（知識拓樸）")
TARGET[("map_ch",)] = divider("資料地圖（知識拓樸）", ["推來那一刻系統給了哪兩樣（事件、快照）；一份人寫的地圖：系統有哪些東西、記在哪、欄位的意思、跟誰有關、改了會影響哪幾種事件",
                           "程式照地圖做三件事：推來之前改了什麼（照「影響」）、畫給 AI 看的那一份（地圖檔＋那一刻的快照）、往下一層（照「關係」與「影響」）",
                           f"{M['file']}（{M['version']}，{M['chars']:,} 字）"])


def doc_box(s, x, y, w, h, title, src, lines, color_of=None, size=8.5):
    """一份原文（地圖檔或程式畫的那一份）：color_of(行) → 那一行的顏色（沒給是文件的紫色）。"""
    b = {"title": title, "src": src, "lines": lines}
    mu = int((w - 0.16) * 144 / size * 0.9)
    rows = []
    for ln in lines:
        c = color_of(ln) if color_of else T.ACCENT_4
        for part in wrap(ln, mu):
            rows.append([(part or " ", {"size": size, "color": c})])
    box_page(s, x, y, w, h, b, rows, size)
    if len(rows) > box_capacity(h, size):
        WARN.append(f"〈{CUR['title']}〉{title} 放不下：{len(rows)} 行 > {box_capacity(h, size)} 行")


def flow_box(s, x, y, w, h, who, head, body, size=9.5):
    """圖裡的一格：who 決定顏色（程式、AI、人、—、文件、資料）。"""
    col = {"文件": T.ACCENT_4, "資料": T.TEXT_2}.get(who) or WHOC[who]
    items = [[(head, {"size": size + 1, "bold": True, "color": col})]] + [linked(b, None, {"size": size}) for b in body]
    return text(s, x, y, w, h, items, size=size, fill=col, tint=0.88 if who != "資料" else 0.93, after=2, name=head)


# 0. 推來那一刻，系統給了哪兩樣
s = content("推來那一刻，系統給了哪兩樣：事件與快照")
text(s, 0.4, 0.2, 12.5, 0.28, [linked("對應：路線一第 1 站、路線二第 1 站（推來）——點了跳到那一站", None, {"size": 9, "color": T.TEXT_2})], margin=0, check=False)
flow_box(s, 0.4, 1.25, 6.1, 2.25, "程式", "① 推來的事件（調度系統記的紀錄）", [
    "調度系統的每個程式把發生的事記成一行事件（rosout.log 裡 <程式>.event 的那幾行，例：" + M["push_line"].split("：", 1)[-1][:60] + "…）",
    "推的那一邊照觸發表挑出要推的那一行，整理好推給 agent：推來的那一行、要查的一句、已知（照原文、附 檔名:行號）、附上的其他紀錄",
    "演練：沒有真的系統，由程式（evals/incidents/triggers.py）照時間讀錄好的 rosout.log 代替"], size=9)
flow_box(s, 6.8, 1.25, 6.1, 2.25, "程式", "② 那一刻的快照（調度系統的資源監控）", [
    "資源監控一直在算每台車在做什麼、停在哪、手上的工作，每一站被誰占、誰在排隊；網頁服務用 GET /api/resources 給出去",
    "它沒有歷史：問的時候給的就是當下那一份。推的那一邊在推的當下（觸發之後 30 秒）問一次，拿到的就是「推來那一刻」",
    "演練：產生資料的程式（shift.py）算出每一件推的那一刻的快照、一件存一份；重播那一件時，模擬的 API 回這一份"], size=9)
text(s, 0.4, 3.6, 12.5, 0.3, [[("兩樣各在哪裡用到", {"size": 12, "bold": True})]], margin=0.02, check=False)
rows = [["用到的地方", "用事件（紀錄的行）", "用快照（那一刻的狀態）"],
        ["翻手冊（路線一、二第 2 站）", "照查法表挑推來之前的行", "—"],
        ["推來之前改了什麼（路線一、二第 3 站）", "管推來這種事件的節（變更與設定）：推來之前的最後幾筆", "—（設定頁的值見最下面）"],
        ["畫給 AI 看的地圖（列猜測、工作單）", "事件那幾節：推來之前有幾筆、哪幾種代碼", "清單那幾節：有幾筆、種類各幾筆（後面兩張）"],
        ["程式先查 AI 寫的猜測", "check＝事件、對象的 log", "check＝資源"],
        ["往下一層（程式列下一站）", "管這種事件的節：那一節推來之前的行；對象自己的 log", "對象在快照裡的那一筆"],
        ["AI 自己查（領域 session）", "讀 log 的技能（find_lines…）", "api_query rmf resources／robots／stations"]]
table(s, 0.4, 3.95, 12.5, rows, [3.6, 4.6, 4.3], size=9.5, h_row=0.4)
text(s, 0.4, 6.95, 12.5, 0.35, [[("同一個網頁服務另外有系統參數（/api/tuning）、自動調度（/api/auto_dispatch）兩頁，一樣是「問的時候給當下」："
                                 "推來之前改了什麼會附上推來那一刻的設定頁（演練從 F、G 開始有）。",
                                 {"size": 9, "color": T.TEXT_2})]], margin=0, check=False)

# 1. 地圖是什麼
s = content("資料地圖是什麼：一種東西一節")
y = 1.25
for g, rows in M["groups"]:
    text(s, 0.4, y, 5.3, 0.3, [[(f"{g}（{len(rows)} 節）", {"size": 12, "bold": True}),
                               ("　推來那一刻的狀態與紀錄" if g == "東西" else "　推來之前改了什麼", {"size": 9.5, "color": T.TEXT_2})]], margin=0.02, check=False)
    y += 0.32
    for name, where, rel_, aff in rows:
        tail = (f"關係：{rel_}" if rel_ else "") + (f"影響：管 {aff} 種事件" if aff else "")
        room = (5.3 - 0.1) * 144 / 8 * 0.86 - sum(units(c) for c in name) * 9 / 8 - sum(units(c) for c in "　" + where + "　")
        while tail and sum(units(c) for c in tail) > room:
            tail = tail[:-2] + "…" if not tail.endswith("…") else tail[:-2] + "…"
        text(s, 0.4, y, 5.3, 0.27, [[(name, {"size": 9, "bold": True, "color": T.ACCENT_4}), (f"　{where}", {"size": 8, "color": T.TEXT_2})]
                                    + ([("　" + tail, {"size": 8, "color": T.ACCENT_1})] if tail else [])], margin=0.02, check=False)
        y += 0.275
    y += 0.08
rows = [["標籤", "地圖檔寫什麼", "給 AI 看的時候", "程式自己拿它做什麼"]] + M["labels"]
table(s, 5.9, 1.25, 7.0, rows, [0.75, 2.2, 2.0, 2.05], size=8.5, h_row=0.5)
text(s, 5.9, 6.25, 7.0, 0.95, [[("地圖不寫兩件事：什麼情況是什麼原因（那是手冊的事），與個體（哪幾台車、哪幾站——程式從這一次的資料列）。"
                                 "所以一節只有幾行，「關係」也只寫一行：欄位 → 另一節。", {"size": 9.5})]], fill=T.ACCENT_4, tint=0.9, name="地圖不寫")

# 2. 拓樸圖（原本在附錄）
if os.path.exists(TOPO):
    s = content(f"{N_SEC} 節連起來：知識拓樸")
    iw, ih = Image.open(TOPO).size
    bh = 5.5
    bw = min(12.5, bh * iw / ih)
    s.shapes.add_picture(TOPO, Inches((W - bw) / 2), Inches(1.2), Inches(bw), Inches(bw * ih / iw))
    text(s, 0.4, 6.8, 12.5, 0.45, [[("實線＝關係（欄位 → 哪一節）、虛線＝影響（這一節管哪幾種事件）。圖是程式讀地圖畫的（docs/流程剪報/topology.py）。"
                                     "東西是推來那一刻的狀態與紀錄；變更與設定是推來之前改了什麼，推來的車與站身上看不到，只能照「影響」連過去——程式在第 3 站就照它拉。",
                                     {"size": 9, "color": T.TEXT_2})]],
         margin=0, check=False)

# 3. 畫給 AI 看的那一份怎麼來的：地圖檔＋快照（三欄）
s = content("給 AI 看的那一份怎麼來的：地圖檔＋快照")
TARGET[("map3",)] = s
text(s, 0.4, 0.2, 12.5, 0.28, [linked("用在：路線二第 4 站（列猜測）、路線二第 6 站（查證的工作單）——點了跳到那一站", None,
                                      {"size": 9, "color": T.TEXT_2})], margin=0, check=False)
cols = ((0.4, 3.8), (4.7, 3.6), (8.8, 3.8))
y0, bh, sz = 1.25, 3.05, 8.5


def line_y(lines, idx, w):
    """doc_box 裡第 idx 行（折行之後的第一列）的中間高度。"""
    mu = int((w - 0.16) * 144 / sz * 0.9)
    k = sum(len(wrap(ln, mu)) for ln in lines[:idx])
    return y0 + 0.3 + 0.08 + (k + 0.5) * sz * 1.18 / 72


raw, ai = M["raw_item"], M["ai_item"]
snap_lines = []
for x in M["items"]:
    snap_lines += [f"item_id＝{x['item_id']}", f"station＝{x['station']}", f"robot_id＝{x['robot_id']}", f"stage＝{x['stage']}", ""]
snap_lines = snap_lines[:-1]
doc_box(s, *cols[0][:1], y0, cols[0][1], bh, "① 地圖檔（人寫的）", M["file"], raw,
        lambda ln: T.ACCENT_5 if ln.startswith("- 依據") else T.ACCENT_1 if ln.startswith(("- 資料：", "- 種類：")) else T.ACCENT_4)
doc_box(s, cols[1][0], y0, cols[1][1], bh, f"② 那一刻的快照：items（{len(M['items'])} 筆）", M["demo"]["snapshot"], snap_lines,
        lambda ln: T.ACCENT_1 if ln.startswith("stage＝") else T.TEXT_1)
doc_box(s, cols[2][0], y0, cols[2][1], bh, "③ 給 AI 看的（程式畫的）", "datamap.render 的輸出（路線二第 4 站 user 的【資料地圖】）", ai,
        lambda ln: T.ACCENT_1 if ln.startswith(("- 資料在哪：", "- 種類：")) else T.ACCENT_4)
r_data, r_kind = next(i for i, ln in enumerate(raw) if ln.startswith("- 資料：")), next(i for i, ln in enumerate(raw) if ln.startswith("- 種類："))
a_data, a_kind = next(i for i, ln in enumerate(ai) if ln.startswith("- 資料在哪：")), next(i for i, ln in enumerate(ai) if ln.startswith("- 種類："))
mid = y0 + 0.3 + (bh - 0.3) / 2
for ri, ai_i in ((r_data, a_data), (r_kind, a_kind)):
    arrow(s, cols[0][0] + cols[0][1], line_y(raw, ri, cols[0][1]), cols[1][0], mid, T.ACCENT_1, 1.5)
    arrow(s, cols[1][0] + cols[1][1], mid, cols[2][0], line_y(ai, ai_i, cols[2][1]), T.ACCENT_1, 1.5)
n_items = len(M["items"])
kinds = "、".join(f"{v} {c}" for v, c in sorted(__import__("collections").Counter(x["stage"] for x in M["items"]).items()))
rows = [["③ 這一行", "從哪裡來"],
        ["是什麼、查法、欄位、關係", "照抄 ①（人寫的）"],
        [f"資料在哪：…快照（resources.json）的 items，{n_items} 筆", f"① 只寫「資料：items」→ 程式打開 ② 那一刻的快照，找到 items 這一份清單，數到 {n_items} 筆"],
        [f"種類：stage（這一次：{kinds}）", f"① 寫「種類：stage」→ 程式把 ② 那 {n_items} 筆的 stage 數一數"],
        ["（依據）", "不給（那是給人看的出處）"]]
table(s, 0.4, 4.5, 12.5, rows, [4.6, 7.9], size=9.5, h_row=0.4)
text(s, 0.4, 6.5, 12.5, 0.8, [[("③ 只放「有幾筆、種類各幾筆」，不放 ② 那幾筆本身（③ 裡沒有 tb2、沒有 15）。", {"size": 10, "bold": True}),
                               (f"{N_SEC} 節都這樣畫，接起來就是放進列猜測、工作單的【資料地圖】。一筆一筆連（tb2 是哪一台、在哪一站）是往下一層那一步才做的（後面）。",
                                {"size": 10})]], fill=T.ACCENT_1, tint=0.92, name="只放筆數")

# 4. 架構圖：程式照地圖做的三件事，各放進 AI 的哪裡
s = content("地圖怎麼進到 AI 的上下文：三條路")
w_ch, w_map = (next(w for w in M["where"] if w[1] == f"datamap.{f}") for f in ("changes", "render"))
flow_box(s, 0.4, 1.25, 2.05, 2.1, "文件", "地圖檔（人寫的）", [M["file"], f"{N_SEC} 節：是什麼、查法、資料、欄位、種類、關係、影響"], size=8.5)
flow_box(s, 0.4, 3.6, 2.05, 2.1, "資料", "這一件的資料", ["推來的那一行", "紀錄資料夾的 log（推來之前）", "推來那一刻的資源快照"], size=8.5)
bus = 2.65            # 兩樣都送進三條路：接到一條直線，再分到三個程式
arrow(s, 2.45, 2.3, bus, 2.3, T.ACCENT_4, 1.5, head=False)
arrow(s, 2.45, 4.65, bus, 4.65, T.TEXT_2, 1.5, head=False)
arrow(s, bus, 1.95, bus, 4.95, T.ACCENT_5, 1.5, head=False)
lanes = [("① datamap.changes（推來之前改了什麼）", ["從推來那一行的代碼，找「影響」寫著它的節，列那幾節推來之前的最後幾筆", M["code"]["changes"]],
          "已知的【推來之前改了什麼】", [f"{w_ch[3]:,} 字；路線一、二第 3 站", "之後每一站的已知都有（判根據只看引用的行）"],
          "列猜測時可以列成一個猜測；查證可以直接引用（實例一：D2 的猜測 3、查證的第 2 項）"),
         ("② datamap.render（畫給 AI 看的那一份）", ["一節一節畫：資料換成這一次在哪、幾筆；種類附這一次的值；影響只列歸它管的", M["code"]["render"]],
          "【資料地圖】", [f"{w_map[3]:,} 字；路線二第 4 站列猜測的 user、第 6 站查證的工作單"],
          "AI 寫 target、check → 程式先查（實例二）；選技能、填參數時看資料在哪、欄位的意思"),
         ("③ datamap.stops（往下一層的下一站）", ["從查證成立的回答引用的行出發：提到的對象（關係）、管這種事件的節（影響）", M["code"]["stops"]],
          "【下一站】", ["路線二第 10 站往下一層的 user", "這一次沒有（管它的節第 3 站已經拉進已知）"],
          "AI 寫 pick：選一站 → 那一站的行加進已知、再查證一次；answer＝這就是原因")]
for k, (ph, pb, ah, ab, use) in enumerate(lanes):
    y = 1.25 + k * 1.5
    flow_box(s, 2.85, y, 3.55, 1.4, "程式", ph, pb, size=8.5)
    flow_box(s, 6.7, y, 3.0, 1.4, "AI", ah, ab, size=8.5)
    flow_box(s, 10.0, y, 2.95, 1.4, "AI", "AI 拿它做什麼", [use], size=8.5)
    arrow(s, bus, y + 0.7, 2.85, y + 0.7, T.ACCENT_5, 1.5)
    arrow(s, 6.4, y + 0.7, 6.7, y + 0.7, T.ACCENT_1, 1.5)
    arrow(s, 9.7, y + 0.7, 10.0, y + 0.7, T.ACCENT_2, 1.5)
flow_box(s, 2.85, 5.95, 3.55, 1.0, "AI", "路線二第 6 站 AI 寫的 answers 的 refs", ["查證成立的回答引用的行，③ 從這幾行出發"], size=8.5)
arrow(s, 4.6, 5.95, 4.6, 5.65, T.ACCENT_2, 1.5)
text(s, 6.7, 5.95, 6.25, 1.25,
     [[("沒有地圖的地方：", {"size": 9.5, "bold": True}),
       ("判根據（只給引用的行）、主 session、入口 A；路線一只用到第 3 站的 ①（核對手冊對不上、要查證時才畫 ②）。", {"size": 9.5})],
      [("手冊與地圖分工：", {"size": 9.5, "bold": True}),
       ("手冊寫「什麼情況是什麼原因」（程式照它查、照它說原因）；地圖寫「有哪些資料、在哪、怎麼連」（程式照它拉、畫給 AI 看、往下一層）。", {"size": 9.5})]],
     fill=T.ACCENT_5, tint=0.88, after=3, name="沒有地圖的地方")

# 5. 實例一：推來之前改了什麼（照「影響」，程式自己拉）
s = content("實例一：照「影響」先拉推來之前改了什麼（路線二第 3 站）", size=22)
text(s, 0.4, 0.2, 12.5, 0.28, [linked("對應：路線二第 3 站（推來之前改了什麼）→ 第 4 站（列猜測）→ 第 6 站（查證）→ 第 10 站（往下一層）", "D2",
                                      {"size": 9, "color": T.TEXT_2})], margin=0, check=False)
code = M["push_code"]
head_, _, tail_ = M["push_line"].partition(code)
text(s, 0.4, 1.2, 12.5, 0.3, [[("① 推來的那一行（第 1 站）", {"size": 11, "bold": True, "color": T.TEXT_2})]], margin=0.02, check=False)
text(s, 0.4, 1.5, 12.5, 0.5, [[(head_, {"size": 8.5}), (code, {"size": 8.5, "bold": True, "color": T.ACCENT_1}), (tail_, {"size": 8.5})]],
     size=8.5, fill=T.TEXT_2, tint=0.93, anchor=MSO_ANCHOR.MIDDLE, name="推來的那一行")
gov = [g[0] for g in M["governing"]]
text(s, 0.4, 2.1, 5.0, 0.3, [[("② 程式照地圖認（datamap.changes）", {"size": 11, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
text(s, 0.4, 2.4, 5.0, 1.75,
     [[(f"代碼 {code}：", {"size": 9.5, "bold": True}), (f"哪幾節的「影響」有它？→〈{'〉〈'.join(gov)}〉", {"size": 9.5})],
      [("這幾節是「變更與設定」：", {"size": 9.5, "bold": True}), ("推來的車、站身上看不到改過什麼，只能照「影響」連過去——這一步程式自己走，不問 AI。", {"size": 9.5})],
      [("每一節：", {"size": 9.5, "bold": True}), ("列推來那一刻之前的最後幾筆紀錄；紀錄資料夾裡有那一刻的設定頁的，附現在的值。", {"size": 9.5})]],
     fill=T.ACCENT_1, tint=0.9, after=3, name="程式照地圖認")
gl = []
for name, sec in M["governing"]:
    gl += [x for x in sec if x.startswith(("## ", "- 資料：", "- 影響："))]
doc_box(s, 5.6, 2.1, 7.3, 2.05, "管它的節（地圖檔）", M["file"], gl,
        lambda ln: T.ACCENT_1 if ln.startswith(("- 資料", "- 影響")) else T.ACCENT_4, size=8)
text(s, 0.4, 4.3, 12.5, 0.3, [[("③ 查到的放進已知的【推來之前改了什麼】（第 4 站之後每一站的已知都有）", {"size": 11, "bold": True, "color": T.ACCENT_1})]],
     margin=0.02, check=False)
doc_box(s, 0.4, 4.6, 12.5, 1.0, "【推來之前改了什麼】", "路線二第 4 站 user 的已知", M["changes"],
        lambda ln: T.ACCENT_1 if ln.startswith(("【", "推來那一刻之前沒有")) else T.TEXT_1, size=8)
k3 = M["change_guess"]
uses = [("AI", f"第 4 站列猜測：列成猜測 {k3}", [M["guesses"][k3 - 1][0] + f"（target＝{M['guesses'][k3 - 1][1]}，排在第 {k3} 個）"]),
        ("AI", "第 6 站查證：第 2 項（處理建議）引用它", [M["change_answer"][0] + f"（refs：{'、'.join(M['change_answer'][1])}）"]),
        ("AI", f"第 10 站往下一層：pick＝{M['pick']}，reason：", [M["reason"]])]
for k, (who, h, b) in enumerate(uses):
    x = 0.4 + k * 4.225
    flow_box(s, x, 5.78, 4.05, 1.27, who, h, b, size=8)
    arrow(s, x + 2.0, 5.6, x + 2.0, 5.78, T.ACCENT_1, 1.5)
text(s, 0.4, 7.07, 12.5, 0.28, [[(f"猜測 {k3} 本身沒有查證：猜測 1（到疊代上限，機制）先成立、判根據也算就停（限制 98：26b 常停在機制這一層）。", {"size": 8.5, "color": T.TEXT_2})]],
     margin=0, check=False)

# 6. 實例二：列猜測
s = content("實例二：AI 看了地圖寫猜測（路線二第 4～6 站）")
text(s, 0.4, 0.2, 12.5, 0.28, [linked("對應：路線二第 4 站（列猜測）→ 第 5 站（程式先查）→ 第 6 站（查證）", "D2", {"size": 9, "color": T.TEXT_2})], margin=0, check=False)
kinds = M["events_kinds"]
targets = [g[1] for g in M["guesses"] if g[2] == "事件"]
runs = []
pos = 0
for m_ in sorted((kinds.index(t), t) for t in targets if t in kinds):
    runs += [(kinds[pos:m_[0]], {"size": 9}), (m_[1], {"size": 9, "bold": True, "color": T.ACCENT_2})]
    pos = m_[0] + len(m_[1])
runs.append((kinds[pos:], {"size": 9}))
text(s, 0.4, 1.25, 6.1, 0.3, [[("① AI 收到的【資料地圖】〈事件〉那一節（程式畫的）", {"size": 11, "bold": True, "color": T.ACCENT_4})]], margin=0.02, check=False)
text(s, 0.4, 1.55, 6.1, 1.5, [runs], size=9, fill=T.ACCENT_4, tint=0.9, name="事件的種類")
text(s, 6.8, 1.25, 6.1, 0.3, [[("② AI 寫的 guesses（第 4 站）", {"size": 11, "bold": True, "color": T.ACCENT_2})]], margin=0.02, check=False)
text(s, 6.8, 1.55, 6.1, 2.4, [[(f"{k}. ", {"size": 9, "bold": True}), (trunc(g[0], 70), {"size": 9}),
                               (f"\n   target＝{g[1] or '（空的）'}　check＝{g[2]}", {"size": 9, "bold": True, "color": T.ACCENT_2})]
                              for k, g in enumerate(M["guesses"], 1)], size=9, fill=T.ACCENT_2, tint=0.9, after=3, name="猜測")
arrow(s, 6.5, 2.2, 6.8, 2.2, T.ACCENT_2, 2)
text(s, 0.4, 3.3, 6.1, 0.3, [[("③ 程式照 check 查 target（第 5 站，playbook.check）", {"size": 11, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
text(s, 0.4, 3.6, 6.1, 0.95, [[("check＝事件 → 在紀錄資料夾找推來那一刻之前、這個代碼的最後幾筆；查到的行加進這一次交辦的已知（可以直接引用）。"
                                "猜測 1 查證成立、判根據也算就停，猜測 2、3 沒查。", {"size": 9.5})]], fill=T.ACCENT_1, tint=0.9, name="程式查")
arrow(s, 6.8, 3.2, 6.5, 3.8, T.ACCENT_1, 2)
text(s, 0.4, 4.75, 12.5, 0.3, [[("④ 第 6 站工作單已知的最後幾行（領域 session 收到的）", {"size": 11, "bold": True, "color": T.ACCENT_2})]], margin=0.02, check=False)
lk = M["looked"]
doc_box(s, 0.4, 5.05, 12.5, 1.7, "程式先查的", "第 6 站工作單（全文在路線二第 6 站的全文頁）", lk[:5] + ([f"…（一共 {len(lk) - 1} 行）"] if len(lk) > 5 else []),
        lambda ln: T.ACCENT_1 if ln.startswith("【") else T.TEXT_1, size=8)
arrow(s, 3.4, 4.55, 3.4, 4.75, T.ACCENT_1, 2)
text(s, 0.4, 6.85, 12.5, 0.4, [[("地圖沒有替 AI 決定猜什麼；它讓 AI 知道有哪些代碼可以查，target 就從這裡抄（猜測 3 的 target 是已知裡【推來之前改了什麼】那一行的代碼，實例一）。"
                                 "程式查不查得到，看 target 有沒有照紀錄的寫法（提示檔：不要翻譯、不要猜沒出現過的名稱）。", {"size": 9, "color": T.TEXT_2})]], margin=0, check=False)

# 7. 往下一層：程式才照「關係」一筆一筆連（例：robot_id → 車）
s = content("往下一層：程式才照「關係」一筆一筆連")
text(s, 0.4, 0.2, 12.5, 0.28, [linked("對應：路線二第 9 站（程式照地圖列下一站）、路線二第 10 站（AI 選一站）", None, {"size": 9, "color": T.TEXT_2})], margin=0, check=False)
dm_ = M["demo"]
flow_box(s, 0.4, 1.25, 3.6, 1.35, "文件", "地圖〈工作項〉那一節寫的", ["- 資料：items（資源快照的那一份清單）", "- 關係：robot_id → 車；station → 站"])
flow_box(s, 0.4, 2.95, 3.6, 1.9, "資料", "推來那一刻的快照：items 的一筆", [f"{k}＝{v}" for k, v in dm_["item"].items()], size=9)
text(s, 0.4, 4.9, 3.6, 0.3, [[(dm_["snapshot"], {"size": 7, "color": T.TEXT_2})]], margin=0, check=False)
arrow(s, 2.2, 2.6, 2.2, 2.95, T.ACCENT_4, 1.5)
flow_box(s, 5.0, 1.25, 4.0, 1.75, "資料", "〈車〉robots 裡 robot_id＝tb2 那一筆", [f"{k}＝{v}" for k, v in dm_["robot"].items()], size=9)
flow_box(s, 5.0, 3.45, 4.0, 1.6, "資料", f"〈站〉stations 裡 station_id＝{dm_['item']['station']} 那一筆", [f"{k}＝{v}" for k, v in dm_["station"].items()], size=9)
flow_box(s, 9.9, 1.25, 3.0, 1.2, "資料", "〈車自己的紀錄〉", [f"{dm_['own_log']}：tb2 自己寫的紀錄（資料：{{車}} 的 log）"], size=9)
arrow(s, 4.0, 3.6, 5.0, 2.1, T.ACCENT_1, 2)
text(s, 3.55, 2.85, 1.2, 0.3, [[("robot_id＝tb2", {"size": 8.5, "bold": True, "color": T.ACCENT_1})]], margin=0, check=False)
arrow(s, 4.0, 4.1, 5.0, 4.25, T.ACCENT_1, 2)
text(s, 4.05, 4.3, 1.1, 0.3, [[(f"station＝{dm_['item']['station']}", {"size": 8.5, "bold": True, "color": T.ACCENT_1})]], margin=0, check=False)
arrow(s, 9.0, 1.85, 9.9, 1.85, T.ACCENT_1, 2)
text(s, 9.0, 1.95, 0.95, 0.5, [[("{車} 的 log", {"size": 8, "bold": True, "color": T.ACCENT_1})]], margin=0, check=False)
text(s, 0.4, 5.3, 12.5, 1.85,
     [[("這一步才一筆一筆連：", {"size": 10.5, "bold": True}),
       ("往下一層時，程式從查證成立的回答引用的那一行出發，照「關係」連到別的節的那一筆，列成下一站；AI 自己用 api_query 查快照時也可以照著連。"
        "這裡用 D2 推來那一刻的快照舉例（D2 這一次往下一層沒有下一站：管它的節的改動，第 3 站已經拉進已知——實例一）。", {"size": 10.5})],
      [("「→」左邊是這一節資料裡的欄位，右邊是另一節的名稱：", {"size": 10.5, "bold": True}),
       ("這個欄位的值，就是那一節裡的哪一個（tb2 是一台車、15 是一個站）。程式照它從一筆資料連到別的節，再連到那台車自己的 log。", {"size": 10.5})],
      [("給 AI 看這一行是為了：", {"size": 10.5, "bold": True}),
       ("領域 session 自己決定下一步查哪裡的時候，知道從一筆資料可以接著去哪一節查（程式只在固定的幾個時候自己拉資料）。", {"size": 10.5})],
      [("〈事件〉那一節的關係：", {"size": 10.5, "bold": True}), (M["event_relations"][0] + "（事件那一行的欄位）", {"size": 10.5})]],
     fill=T.ACCENT_1, tint=0.92, after=4, name="關係的說明")

# ---------------------------------------------------------------- 三條路
for key, label in (("C1", "路線一"), ("D2", "路線二"), ("A", "入口 A")):
    w = WALKS[key]
    section_mark(w["title"])
    TARGET[("walk", key)] = divider(w["title"], [w["case"], w["sub"], "紀錄：" + w["run"]])
    s = content(f"{w['title']}：每一站一覽")
    minimap(s, w, 0)
    rows = [["站", "誰", "做什麼", "誰叫它（程式）", "讀的文件", "交給下一站"]]
    for st in w["stations"]:
        rows.append([st["n"], ACTN[st["actor"]] + (f"（{TALKN[st['talk']]}）" if st.get("talk") else ""), st["name"],
                     st["calls"][0][0] if st["calls"] else "—", "、".join(dict.fromkeys(doc_tag(r[0]) for r in st["reads"])) or "—", trunc(st["out"], 46)])
    table(s, 0.4, 1.2, 12.5, rows, [0.45, 1.3, 2.4, 2.95, 1.5, 3.9], size=8.5, h_row=0.42, wk=key)
    lineage_slide(w)
    cols = [m for m in D["matrix"] if m[0].startswith(label)]
    keys = list(dict.fromkeys(k for m in cols for k in m[2]))
    s = content(f"{w['title']}：每一次叫 AI 送出去的（字數）")
    minimap(s, w, 0)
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
        conn_slide(w, st)
        station_slide(w, st)

# ---------------------------------------------------------------- 短例子：每一條路走一次（真的跑過的事，一件一張）
EX = D["examples"]
section_mark("短例子")
TARGET[("examples",)] = divider("短例子：每一條路走一次", [
    f"{len(EX)} 件真的跑過的事（演練的紀錄），一件一張：經過的每一步、誰判的、看哪一段、寫了什麼、接著怎麼走",
    "前面三條路是逐站看 AI 收到的全文；這裡只看路怎麼分岔（每一個分岔見〈所有可能的路〉）",
    "每一步由 deck_data.py 照紀錄產生，並核對走的路跟標題寫的一樣"])
STEP_FOCUS = (("選建議", ("focus", "C1", 4)), ("核對手冊", ("focus", "C1", 5)), ("列猜測", ("focus", "D2", 4)), ("查證猜測", ("focus", "D2", 6)),
              ("判根據", ("focus", "D2", 8)), ("往下一層：", ("focus", "D2", 6)), ("往下一層", ("focus", "D2", 10)), ("交辦", ("focus", "C1", 6)),
              ("想方向", ("fsum", "想方向")), ("判改動方向", ("fsum", "判改動方向")))


def step_target(step):
    """短例子的一步 → 點了跳到哪（那一種站的「每一格看哪一段」）；程式的步驟沒有。"""
    return next((k for pre, k in STEP_FOCUS if step.startswith(pre)), None)


s = content("短例子一覽")
rows = [[["例子"], ["走的路"], ["要查的"], ["模型、設定"], ["叫 AI"], ["秒"]]]
for x in EX:
    rows.append([[[(f"例子 {x['key'][2:]}", {"bold": True, "color": T.ACCENT_1, "link": ("ex", x["key"])})]], [x["title"]], [x["ask"]],
                 [f"{x['model']}，{x['mode']}"], [str(x["calls"])], [f"{x['sec']:.0f}"]])
h = rich_table(s, 0.4, 1.25, rows, [0.95, 5.0, 2.9, 2.55, 0.55, 0.55], 9.5, **SNUG)
text(s, 0.4, 1.25 + h + 0.15, 12.5, 0.95,
     [[("紀錄：", {"size": 9, "bold": True, "color": T.TEXT_2}), ("、".join(dict.fromkeys(x["run"] for x in EX)), {"size": 8.5, "color": T.TEXT_2})],
      [("「叫 AI」是那一件全部叫模型的次數（含領域 session 裡的每一輪、提煉）；每一步的「看哪一段」「管法」跟〈所有的格子〉同一套。", {"size": 9, "color": T.TEXT_2})]],
     margin=0.02, name="短例子的紀錄")

for x in EX:
    s = content(f"例子 {x['key'][2:]}：{x['title']}", size=20 if len(x["title"]) <= 26 else 17)
    TARGET[("ex", x["key"])] = s
    text(s, 0.4, 1.12, 12.5, 0.56,
         [[("要查的：", {"size": 10.5, "bold": True}), (x["ask"], {"size": 10.5}), ("　推來的：", {"size": 10, "bold": True}),
           (trunc(x["event"], 84), {"size": 9, "color": T.TEXT_2})],
          [(f"{x['case']}｜{x['model']}，{x['mode']}｜{x['sec']:.0f} 秒、叫 AI {x['calls']} 次｜紀錄：{x['run']}", {"size": 8, "color": T.TEXT_2})]],
         margin=0.02, check=False)
    colw = [0.32, 0.55, 1.75, 2.5, 3.85, 0.55, 2.98]
    head = [["#"], ["誰"], ["這一步"], ["看哪一段"], ["寫了什麼"], ["管法"], ["接著"]]
    EX_FIT = dict(SNUG, lh=1.65, pad=0.08)       # 下面還有兩個框：列高估得寬一點，免得表蓋到框

    def ex_body(size):
        out = []
        for i, sp in enumerate(x["steps"], 1):
            tgt = step_target(sp["step"]) if sp["who"] == "AI" else None
            wrote = sp["wrote"] + (f"（領域 session，叫 AI {sp['calls']} 次）" if "calls" in sp else "")
            out.append([[str(i)], [[(sp["who"], {"bold": True, "color": ACTC[sp["who"]]})]],
                        [[(sp["step"], dict({"bold": True}, **({"color": T.ACCENT_1, "link": tgt} if tgt else {})))]],
                        [sp["look"] or "—"], [wrote],
                        [[(sp["level"], {"bold": True, "color": LEVC[sp["level"]]})]] if sp["level"] else [""],
                        [sp.get("next") or "—"]])
        return out
    for size in (9, 8.5, 8, 7.5):
        body = ex_body(size)
        th = 0.3 + sum(row_heights(body, colw, size, **EX_FIT))
        if 1.75 + th <= 5.25:
            break
    fills = {}
    for i, sp in enumerate(x["steps"], 1):
        fills[(i, 1)] = (ACTC[sp["who"]], 0.85)
        if sp["level"]:
            fills[(i, 5)] = (LEVC[sp["level"]], 0.88)
    h = rich_table(s, 0.4, 1.75, [head] + body, colw, size, fills, **EX_FIT)
    y = 1.75 + h + 0.18
    hb = 6.98 - y
    for ps in (9, 8.5, 8, 7.5):
        rows = [[("這一條路的重點", {"size": 10.5, "bold": True})], [(x["point"], {"size": ps})]]
        if box_height(rows, 4.6, ps) <= hb:
            break
    text(s, 0.4, y, 4.6, hb, rows, size=ps, fill=T.ACCENT_5, tint=0.88, after=2, spacing=1.0, name="重點")
    quotes = [ln for ln in x["reply"] if ln.lstrip().startswith(">")]
    lines = [ln for ln in x["reply"] if ln not in quotes]
    for rs, cut in ((8.5, 150), (8, 120), (7.5, 96), (7.5, 70), (7, 56)):
        rows = ([[("回覆裡的那一段（程式排的）", {"size": 10, "bold": True})]] + [[(trunc(ln, cut), {"size": rs})] for ln in lines]
                + ([[(f"（下面附的出處原文 {len(quotes)} 行略）", {"size": rs - 0.5, "color": T.TEXT_2})]] if quotes else []))
        if box_height(rows, 7.75, rs) <= hb:
            break
    text(s, 5.15, y, 7.75, hb, rows, size=rs, fill=T.BACKGROUND_2, tint=0.0, line=T.ACCENT_5, after=1, spacing=1.0, name="回覆")

# ---------------------------------------------------------------- 跟業界比（回頭看整份簡報：把一件事拆成很多小判斷）
section_mark("跟業界比")
TARGET[("industry",)] = divider("跟業界比", ["回頭看這三條路：AI 的每一站都只問一件事、只能照回覆格式選",
                                          "業界也這樣做嗎（尤其是小模型）、要注意什麼、下一步怎麼量"])

s = content("把一件事拆成很多小判斷：業界也這樣做，尤其是小模型")
text(s, 0.4, 1.25, 12.5, 0.75,
     [[("這份簡報裡 AI 的每一站都是這樣：程式只問它一件事，它只能照回覆格式從幾個選項裡選（見〈", {"size": 11}),
       ("回覆格式一覽", {"size": 11, "color": T.ACCENT_1, "link": ("formats",)}),
       ("〉）；判斷之後怎麼走、去查什麼，由程式接手。這是小模型最常見、也最被推薦的用法。", {"size": 11})]],
     fill=T.ACCENT_2, tint=0.9, anchor=MSO_ANCHOR.MIDDLE, name="開頭")
rows = [["業界的做法", "是什麼", "在這份簡報的哪幾站", "出處"],
        ["先分流、再交辦", "先判斷是哪一種事，再交給對應的固定流程；能用固定流程就用固定流程",
         "翻完手冊之後分成兩條路：查到原因走路線一，沒查到走路線二（路線一第 2 站、路線二第 2 站）", "Anthropic〈Building effective agents〉（2024）"],
        ["一個寫、另一個只檢查", "寫的 AI 跟檢查的 AI 分開，檢查的只回對或不對",
         "路線一第 5 站核對手冊；路線二第 8 站判根據（查證說成立之後）", "同上"],
        ["證據有沒有寫著", "只看引用的那幾行有沒有寫著這件事，不看推論",
         "判根據（路線二第 8 站）；程式核對出處與數字（路線一第 11 站）", "AWS、Microsoft 雲端 AI 服務的「回答有沒有被來源支持」檢查；MiniCheck（2024）：很小的模型專門做這一件，準確度接近 GPT-4"],
        ["小模型做窄的小任務、格式限死", "每一步範圍窄、只能從幾個選項選，比較省也比較穩",
         "每一站的回覆格式：Ollama 只讓模型照 schema 寫", "NVIDIA〈Small Language Models are the Future of Agentic AI〉（2025）"]]
table(s, 0.4, 2.15, 12.5, rows, [2.2, 3.2, 4.1, 3.0], size=9.5, h_row=0.78, wk=None)
text(s, 0.4, 6.25, 12.5, 0.75,
     [[("用大模型的系統（例如 Claude Code）反而少用：", {"size": 10.5, "bold": True}),
       ("大模型自己就能邊查邊判。小模型邊查邊判容易走偏，所以拆成小判斷、每一步由程式接手——這也是這套做法「事實由程式判斷、AI 只在要判斷的地方出手」的由來。",
        {"size": 10.5})]],
     fill=T.ACCENT_5, tint=0.88, anchor=MSO_ANCHOR.MIDDLE, name="大模型")

s = content("要注意的地方：一關一關疊起來，錯也會疊")
text(s, 0.4, 1.2, 5.6, 0.4, [[("推來一件事（只留猜測），最多經過這幾關", {"size": 13, "bold": True})]], check=False)
gates = [("選建議（手冊的「查（固定）」）", "路線一第 4 站"), ("核對手冊", "路線一第 5 站"), ("列猜測", "路線二第 4 站"),
         ("查證（領域 session，一輪一輪）", "路線二第 6 站"), ("判根據", "路線二第 8 站"),
         ("往下一層：原因還是經過", "路線二第 10 站"), ("往下一層：再查證", "這一次沒走到"), ("往下一層：判根據", "這一次沒走到")]
y = 1.7
for k, (name, where) in enumerate(gates, 1):
    new = where.startswith("這一次沒走到")
    text(s, 0.4, y, 0.42, 0.5, [[(str(k), {"size": 12, "bold": True, "color": T.ACCENT_2})]], fill=T.ACCENT_2, tint=0.8,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, margin=0.02, check=False)
    text(s, 0.9, y, 3.4, 0.5, [[(name, {"size": 10, "bold": True})]], fill=T.ACCENT_2, tint=0.92, anchor=MSO_ANCHOR.MIDDLE, margin=0.05, name="關")
    text(s, 4.35, y, 1.65, 0.5, [linked(where, None, {"size": 9.5, "color": T.ACCENT_5 if new else T.TEXT_2})], anchor=MSO_ANCHOR.MIDDLE, margin=0.02, check=False)
    if k < len(gates):
        arrow(s, 0.61, y + 0.5, 0.61, y + 0.6, T.ACCENT_5, 1)
    y += 0.6
text(s, 0.4, y + 0.02, 5.6, 0.45, [[("每一關裡面還可能叫 AI 好幾次（查證是一段對話：選領域、選技能、填表單、回報）。「這一次沒走到」：D2 往下一層選了「這就是原因」。",
                                     {"size": 9, "color": T.TEXT_2})]], margin=0, check=False)
text(s, 6.4, 1.2, 6.5, 1.45,
     [[("1. 錯也會疊", {"size": 12, "bold": True, "color": T.ACCENT_6})],
      [("假設每一關都有一成會判錯：一關 10%、三關約 27%、八關約 57% 至少錯一次。實際每一關準不準不一樣——所以要一關一關量。", {"size": 10.5})]],
     fill=T.ACCENT_6, tint=0.92, after=3, name="錯也會疊")
text(s, 6.4, 2.8, 6.5, 1.35,
     [[("2. 只量最後的結果", {"size": 12, "bold": True, "color": T.ACCENT_6})],
      [("我們的 f 幾都只看最後說對沒有，不知道是哪一關在掉分。業界會拿一批已知答案的例子，單獨量每一關判對幾成。", {"size": 10.5})]],
     fill=T.ACCENT_6, tint=0.92, after=3, name="只量最後")
text(s, 6.4, 4.3, 6.5, 1.35,
     [[("3. 判的那一方不能看到被判那一方的說法", {"size": 12, "bold": True, "color": T.ACCENT_6})],
      [("模型會傾向同意擺在眼前的理由。f6 的判改動就是這樣判反的（「雖然看似放寬，但查證明確指出……」）；判根據改成不給查證的說法。", {"size": 10.5})]],
     fill=T.ACCENT_6, tint=0.92, after=3, name="不能看到")
text(s, 6.4, 5.8, 6.5, 1.2,
     [[("4. 自己檢查自己，效果有限", {"size": 12, "bold": True, "color": T.ACCENT_6})],
      [("業界常用另一個比較強、或專門做這件事的模型來檢查；我們檢查和被檢查的都是同一個 26b 或 31b。", {"size": 10.5})]],
     fill=T.ACCENT_6, tint=0.92, after=3, name="自己檢查")

s = content("每一關分開量：f7 起每一次短量都算")
text(s, 0.4, 1.2, 12.5, 1.05,
     [[("怎麼量（不用多跑模型）：", {"size": 11, "bold": True}),
       ("每一關叫 AI 的紀錄本來就存著（logs/plan_jobs、logs/domain_jobs：判成什麼、看了哪幾行），每一件的正確答案也知道。"
        "Claude 把每一個猜測標成三種——可證（紀錄裡有寫著它的行）、不可證（可能是對的，可是紀錄沒有寫著它的行，例如斷電）、錯——再照下表算每一關判對幾成。", {"size": 10.5})]],
     fill=T.ACCENT_3, tint=0.9, anchor=MSO_ANCHOR.MIDDLE, name="怎麼量")
rows = [["關", "怎樣算對", "錯分兩種"],
        ["核對手冊（路線一第 5 站）", "手冊對的件說對得上、手冊說錯的件說對不上", "—"],
        ["列猜測（路線二第 4 站）", "列的猜測裡有可證的（地圖外的件沒有可證的猜測，另外數）", "—"],
        ["查證（路線二第 6 站）", "可證的判成立；不可證與錯的判不成立或查不到", "錯放：不該成立卻成立；錯擋：該成立卻沒成立"],
        ["判根據（路線二第 8 站）", "可證的算；不可證與錯的不算（照名稱判的另外數）", "錯放、錯擋"],
        ["往下一層（路線二第 10 站）", "已經是原因時選「這就是原因」；只是經過時選下一站或自己找；之後的查證與判根據照上面", "—"],
        ["選建議（路線一第 4 站）", "沒有標準答案：只數次數與選了什麼", "—"]]
table(s, 0.4, 2.4, 12.5, rows, [3.0, 6.0, 3.5], size=9.5, h_row=0.48, wk=None)
text(s, 0.4, 5.95, 12.5, 1.0,
     [[("量出來的、怎麼用：", {"size": 11, "bold": True}),
       ("f7 第一次照這張表算：判根據是唯一的過濾，26b 22 次只判對 7；補了兩件之後，f8 判根據的錯放兩個模型都是 0。之後每一次短量都照這張表算"
        "（evals/rehearsal/short_check.py 的 gates）。掉分最多的那一關先修；量出來沒有幫助的那一關拿掉（先減法，再考慮加）。", {"size": 10.5})]],
     fill=T.ACCENT_5, tint=0.88, anchor=MSO_ANCHOR.MIDDLE, name="量完")

# ---------------------------------------------------------------- 附錄
section_mark("附錄")
TARGET[("appendix",)] = divider("附錄", ["這份簡報引用的程式、怎麼重產"])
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
s = content("怎麼重產這份簡報")
text(s, 0.4, 1.3, 12.5, 5.6, [[("docs/流程剪報/README.md 寫了完整的步驟。簡單說：", {"size": 12})],
                              [("1. capture.py：入口 A 用現在的程式重跑一題，記下每一次送給 AI 的全文（評測平常只記 token 數）", {"size": 11})],
                              [("2. deck_data.py：從紀錄拆出每一站（照 prompts/ 的範本比對；拆不回原文就停下來）", {"size": 11})],
                              [("3. build_deck.py：排成這份簡報", {"size": 11})],
                              [("換別次的紀錄：改 deck_data.py 上面的 RC、RD、RA（三條路）與 RDEF、R31（短例子；也用 RC）。", {"size": 11})]], after=8)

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
