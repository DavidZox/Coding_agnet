"""定期檢查與追蹤的白話簡報（python-pptx；不是專案的程式）：讀 deck_data.py 寫的 JSON，排成一份獨立的簡報（使用者 2026-12-27 第九十九次：
「目前你分析的部分也請用簡報說明清除，比照之前的做法」）——推來的事件為什麼收、留下的兩支（定期檢查、追蹤）哪裡不一樣、業界怎麼做、
用說的設（一個入口、兩個引擎；第一百次做好）做了什麼、真的走一次；第一百零一次補的（只列說到的東西、名字對不到照實說、手冊加了條件）量到多少；第一百零五次的規則在哪裡（一句話經過的五站、依序過的規則、每次讀的規則與最近四輪改在哪）；第一百零六次 #205 做好：一句話怎麼變成要盯的那一個（程式先對字、對不到才交給 AI 判斷意思，兩句真的走一次）與量到多少。版面、顏色跟 harness 系統說明一樣（顏色是誰做的；小工具照抄
docs/harness說明/build_deck.py，改一邊記得看另一邊）；圖用投影片的方塊與線畫（在 PowerPoint 裡改得動）。程式在哪一行、重播說的每一則、
追蹤的時間都照 JSON（deck_data.py 照現在的程式與錄好的資料算的），這裡只排版、寫白話。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/定期檢查與追蹤/build_deck.py <deck_data.py 寫的 JSON> [寫到哪裡（試排用；沒給寫到同一個資料夾的 定期檢查與追蹤.pptx）]
網頁_追蹤.png 是 deck_data.py 從 page_live 那一次複製來的。
"""
import io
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
NAME = "定期檢查與追蹤"
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, NAME + ".pptx")
D = json.load(open(sys.argv[1], encoding="utf-8"))
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
PRO, AI, SAVE, DOC, SYS, MAN = T.ACCENT_1, T.ACCENT_2, T.ACCENT_3, T.ACCENT_4, T.ACCENT_5, T.ACCENT_6     # 程式、AI、存檔、人改的文件、調度系統、人
W, H = 13.333, 7.5
SHOT = (1500, 950)                     # page_live.py 拍的大小（切的位置照這個大小量）
NOTE_TINTS = ((0xe9, 0xf0, 0xfe), (0xe7, 0xf5, 0xee))   # 網頁對話裡提醒（藍）、做完（綠）那兩則的底色：第 6 張切的那一塊要整個框住
NUM = "①②③④⑤⑥⑦⑧⑨"
WARN = []

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
L_TITLE, L_SECTION, L_CONTENT = prs.slide_layouts[0], prs.slide_layouts[2], prs.slide_layouts[5]


def place(ph, x, y, w, h):
    ph.left, ph.top, ph.width, ph.height = Inches(x), Inches(y), Inches(w), Inches(h)


for lay, geo in ((L_TITLE, {0: (0.8, 1.5, 11.7, 1.4), 1: (0.8, 3.0, 11.7, 3.9)}), (L_SECTION, {0: (0.8, 2.5, 11.7, 1.2), 1: (0.8, 3.8, 11.7, 2.4)}),
                 (L_CONTENT, {0: (0.4, 0.4, 10.6, 0.7)})):
    for ph in lay.placeholders:
        if ph.placeholder_format.idx in geo:
            place(ph, *geo[ph.placeholder_format.idx])
for lay in (L_TITLE, L_SECTION):
    lay.background.fill.solid()
    lay.background.fill.fore_color.theme_color = T.TEXT_1


# ---------------------------------------------------------------- 字的寬度、折行（照 harness 說明）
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


# ---------------------------------------------------------------- 形狀與字（照 harness 說明）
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


def rect(s, x, y, w, h, fill=None, tint=0.85, line=None, radius=0.06, shape=MSO_SHAPE.ROUNDED_RECTANGLE, lw=0.75, dash=False):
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
         margin=0.1, spacing=1.05, after=0, check=True, name="", dash=False, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    if fill is None and line is None:
        sh = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    else:
        sh = rect(s, x, y, w, h, fill, tint, line, dash=dash, shape=shape)
    tf = frame(sh, margin, anchor)
    paras(tf, items, size, color, align, spacing, after)
    if check:
        mu, ml = capacity(w, h, size, margin, spacing * 1.2)
        need = sum(len(wrap("".join(t for t, _ in ([(i, {})] if isinstance(i, str) else i)), mu)) for i in items)
        if need > ml:
            WARN.append(f"〈{CUR['title']}〉{name or '文字'}可能放不下：{need} 行 > {ml} 行（{str(items[0])[:40]}…）")
    return sh


def arrow(s, x1, y1, x2, y2, color=T.TEXT_2, width=1.5, dash=False):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.theme_color = color
    c.line.width = Pt(width)
    if dash:
        c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd")).set("type", "triangle")
    return c


def seg(s, x1, y1, x2, y2, color=T.TEXT_2, width=1.5, dash=False):
    """沒有箭頭的線（折線的前幾段）。"""
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.theme_color = color
    c.line.width = Pt(width)
    if dash:
        c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    return c


def chip(s, x, y, w, h, label, color, size=12, tint=0.8):
    c = rect(s, x, y, w, h, color, tint, radius=0.5)
    paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(label, {"size": size, "bold": True, "color": color})]], align=PP_ALIGN.CENTER)
    return c


def table(s, x, y, w, rows, colw, size=11, h_row=0.34, fills=None):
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
            head = i == 0
            items = val if isinstance(val, list) else [(str(val), {})]
            paras(tf, [[(t, {"size": o.get("size", size), "bold": head or o.get("bold", False),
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


# ---------------------------------------------------------------- 這一份的小工具
SECTIONS, CUR = [], {"title": ""}


def section_mark(name):
    SECTIONS.append([name, []])


def track(slide):
    SECTIONS[-1][1].append(slide.slide_id)


def content(title, sub=""):
    s = prs.slides.add_slide(L_CONTENT)
    CUR["title"] = title
    s.shapes.title.text = title
    for p in s.shapes.title.text_frame.paragraphs:
        p.alignment = PP_ALIGN.LEFT
        for r in p.runs:
            style(r, 24, True, T.TEXT_1)
    s.shapes.title.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    if sub:
        text(s, 0.4, 1.08, 12.5, 0.3, [[(sub, {"size": 10.5, "color": T.TEXT_2})]], margin=0.02, check=False)
    n = len(prs.slides._sldIdLst)
    text(s, W - 1.0, H - 0.36, 0.7, 0.28, [[(str(n), {"size": 9, "color": T.TEXT_2})]], align=PP_ALIGN.RIGHT, margin=0, check=False)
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


WH = D["where"]


def ref(key):
    """「檔案:行號」寫短一點：只寫檔名（資料夾寫在架構圖那一張）。"""
    path, line = WH[key].rsplit(":", 1)
    return f"{os.path.basename(path)}:{line}"


def code(s, items, y=6.98):
    """下面一行：程式在哪（[(鍵, 做什麼)]）。"""
    run = [("程式在哪：", {"size": 9, "bold": True, "color": T.TEXT_2})]
    for k, (key, say) in enumerate(items):
        run += ([("　", {"size": 9})] if k else []) + [(ref(key), {"size": 9, "color": PRO}), (" " + say, {"size": 9, "color": T.TEXT_2})]
    text(s, 0.4, y, 11.9, 0.3, [run], margin=0, check=False)


def box(s, x, y, w, h, head, body, color, size=11, tint=0.88, name="", line=None, dash=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    """一個方塊：上面一行粗體（顏色＝誰做的），下面幾行說明（字串或 run 的清單）。"""
    items = ([[(head, {"size": size + 1, "bold": True, "color": color})]] if head else []) + [
        b if isinstance(b, list) else [(b, {"size": size})] for b in body]
    return text(s, x, y, w, h, items, size=size, fill=color, tint=tint, margin=0.1, after=2, name=name or head, line=line, dash=dash,
                align=align, anchor=anchor)


def diamond(s, x, y, w, h, label, color=PRO, size=10.5):
    d = rect(s, x, y, w, h, color, 0.8, shape=MSO_SHAPE.DIAMOND)
    paras(frame(d, 0.02, MSO_ANCHOR.MIDDLE), [[(label, {"size": size, "bold": True, "color": T.TEXT_1})]], align=PP_ALIGN.CENTER)
    return d


def note(s, x, y, w, h, say, size=9.5, color=T.TEXT_2, align=PP_ALIGN.LEFT, bold=False):
    return text(s, x, y, w, h, [[(say, {"size": size, "color": color, "bold": bold})]], margin=0.02, align=align, check=False)


def widths(cols, room, least, h, size):
    """一排方塊的寬：每一欄是 [標題, 每一點…]，照估的行數分（跟 text 的 WARN 同一種估法）——要幾行÷放得下幾行，每一欄盡量一樣滿，最窄 least，剩的平分。
    第一百一十一次以前照字數分：點多又短的欄分得太寬，字多的那幾欄放不下。"""
    def full(col, w):
        mu, ml = capacity(w, h, size, 0.1, 1.05 * 1.2)
        return sum(len(wrap(x, mu)) for x in col) / ml
    steps = [least + 0.05 * i for i in range(int((room - least) / 0.05) + 1)]
    def need(f):
        return [next((w for w in steps if full(col, w) <= f), room) for col in cols]
    lo, hi = 0.0, 4.0
    for _ in range(25):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if sum(need(mid)) > room else (lo, mid)
    ws = need(hi)
    return [w + (room - sum(ws)) / len(ws) for w in ws]


def pin(s, x, y, no, size=0.3):
    c = rect(s, x - size / 2, y - size / 2, size, size, MAN, 0.0, radius=0.5)
    paras(frame(c, 0, MSO_ANCHOR.MIDDLE), [[(str(no), {"size": 11 if len(str(no)) < 2 else 8, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)  # 「2b」兩個字小一點才在圓裡


def crop(name, box_px, whole=()):
    """網頁的圖切一塊（像素）→ 記憶體裡的 PNG；圖的大小不是 SHOT 就停（標號的位置是照那個大小量的）。
    whole：要整個切進來的框的底色——中間那一直排每一種都要看得到、上下兩邊都不是它，不然就是網頁的版面變了（框被切一半），停。"""
    im = Image.open(os.path.join(HERE, name))
    assert im.size == SHOT, f"{name} 是 {im.size}，標號的位置是照 {SHOT} 量的：換了圖要重對位置"
    part = im.crop(box_px)
    rgb = part.convert("RGB")
    column = [rgb.getpixel((rgb.width // 2, y)) for y in range(rgb.height)]
    for tint in whole:
        assert tint in column and tint not in (column[0], column[-1]), f"{name} 切的 {box_px} 沒有整個框住底色 {tint} 的那一則：網頁的版面變了，重量切的位置"
    buf = io.BytesIO()
    part.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ---------------------------------------------------------------- 資料
M, CK, TK, G, NUMS = D["menu"], D["checks"], D["tracking"], D["gone"], D["nums"]
BUILT = M["built"][0]
THINGS = {t["thing"]: t for t in M["things"]}
AI_PUSHED = "28、30、31"      # 推來的一件交給 AI：26b 三次各答到幾點（60 點；設計筆記 2.303，量的結果在 ~/cah_eval/archive/rmf_sim_incident_ai/）
SEVEN = "7／7"                                 # 錄好的七段（含 10 台車的風暴）用說的設的跟用點的設的說一樣的話（incidents.py checks；設計筆記 2.305）
NEW10 = {"26b": "206／210", "e4b": "190／210"}  # 第一百次：watch_ask 的 21 句換 10 種沒用過的無關的字（暫存區，同一支程式；設計筆記 2.305）——第一百零一次寫進 watch_ask（--more）
ONLY_SAID = {"26b": ("268", "273／273"), "e4b": ("247", "261／273")}   # 第一百次暫存區先試的「句子沒說到的東西，它的條件不列」：AI 挑對幾次（改之前 → 改之後；待辦 #195）
WA, SW, MO, RM, LO = D["watch"], D["said"], D["more"], D["remind"], D["lost"]
W26, W4 = WA["26b"], WA["e4b"]
WB26, WB4 = D["watch_before"]["26b"], D["watch_before"]["e4b"]      # 第一百次（#195 之前：條件全部列出來）
WA26, WA4 = D["watch_101"]["26b"], D["watch_101"]["e4b"]          # 第一百零一次最後量的（#195 之後；r101b）
W104_26, W104_4 = D["watch_104"]["26b"], D["watch_104"]["e4b"]    # 第一百零四次補了 #28 之後量的（#197 那兩張；最新的是第一百零六次的 38 句）
WHY = {18: "「60 度」：溫度不能比大小", 28: "「超過 90」：還沒有「高於多少」", 37: "「離線超過 5 分鐘」該說盯不了，第 34 張", 38: "「爆胎」該說盯不了，第 34 張"}   # 知道原因的那幾句（沒寫的看第 14 張）
R104 = D["r104"]                               # 第一百零四次的錨點與背景的 6 個情境（deck_data.round104；背景修 #28 之後這幾句送出去的字不變，沒重跑）
SAME_TEXT = {"RMF-Q7-06", "RMF-Q0-06"}         # 錨點守住的掉了、假模型在新舊程式各跑一次送出去的字一字不差的題（設計筆記 2.289：不是改壞的；都是事先寫好的例外；比對在框架討論紀錄第一百零四次）
REMIND_NOTE = "第一次 e4b #9 錯一次（送出去的字跟上一輪一字不差，不算改壞）；修 #28 前後送出去的字一樣"   # 比對在框架討論紀錄第一百零四次
NO_MODEL = ("33／87", "42／87", 3, 0)          # 叫不到模型時（watch_ask --no-model，各 3 次，暫存區）：#197 之前的程式 → 之後對的；程式對得到卻叫 AI 的次數（修 #28 之後再 1 次：14／29、0 次）


def frac(r):
    return f"{r['ok']}／{r['total']}"


def misses(*ws):
    """幾個模型沒過的是哪幾句（合起來）：#幾（原因）；都對寫「都對」。"""
    bad = sorted({x["n"] for w in ws for x in w["wrong"]})
    return "都對" if not bad else "沒過的只在 " + "、".join(f"#{n}（{WHY.get(n, '見第 14 張')}）" for n in bad)
assert len(CK["lines"]) >= 2, "重播說的太少（走一次是照車斷線排的）"
NEW, GONE_, STILL = CK["lines"][0], CK["lines"][1], next((x for x in CK["lines"] if x["check"] != BUILT["name"]), None)
PKG = next(iter(CK["names"].get("工作包", {}).values()), "")


# ---------------------------------------------------------------- 1. 封面
section_mark("開頭")
s = prs.slides.add_slide(L_TITLE)
CUR["title"] = "封面"
s.shapes.title.text = "定期檢查與追蹤"
for r in s.shapes.title.text_frame.paragraphs[0].runs:
    style(r, 40, True, T.BACKGROUND_1)
body = s.placeholders[1]
body.text = ""
paras(body.text_frame, [[("背景替你盯著的兩支：推來的事件為什麼收、兩支哪裡不一樣、業界怎麼做、用說的設；這一次：#205「某一欄變成某個值才說」做好——程式先對字，對不到才交給 AI 判斷意思", {"size": 19, "color": T.BACKGROUND_2})],
                        [(f"2026-12-28（第一百零六次）；程式在哪一行、重播、卡片與追蹤的時間照 {D['made']} 的程式與錄好的模擬算", {"size": 13, "color": T.BACKGROUND_2})],
                        [("顏色＝誰做的：藍＝程式、橘＝AI、紫＝人改的文件、灰＝調度系統、紅＝人、綠＝存檔", {"size": 13, "color": T.BACKGROUND_2})]], after=10)
track(s)

# ---------------------------------------------------------------- 2. 先看結論
s = content("先看結論", sub="你第九十九次：「能夠主動依我們預期提醒才是他人真正得效益…這些設計都是我之後打算讓他操作的前置條件滿足的觸發」")
box(s, 0.4, 1.55, 4.05, 3.45, "收起來：推來的事件", [
    "調度系統記了 WARN、ERROR，程式合成一件、對話裡說一則，再讓 AI 答卡片上的題目",
    "調度系統的網頁本來就看得到「要人處理的」與每一筆事件——等於把看得到的再合成一份",
    "AI 答題量了四輪，每次 60 點只答到約一半（給它的資訊不夠）",
    f"程式與文件留在 git {D['archive']}，可以拿回來用的零件列好了"], SYS, size=12.5, tint=0.82)
box(s, 4.65, 1.55, 4.05, 3.45, "留下：替你盯著的兩支（都是程式）", [
    "追蹤：跟著一件工作照流程卡走——你點的那一步到了叫你、做完與出事主動說",
    "定期檢查：盯一個條件——「要人處理的」多了、少了，或你加的（電量低於多少、太久沒動、記了錯誤或警告）成立與解除時說",
    "網頁上沒有「人自己定條件、到了通知人」；這兩支補的就是這個"], PRO, size=12.5, tint=0.88)
box(s, 8.9, 1.55, 4.05, 3.45, "用說的設（第一百次做好、這一次補強）", [
    "一句話設好：「tb1 電量低於 30 叫我」「tb1 一出錯誤就叫我」「S1 到第 2 站叫我」",
    "名字（只說開頭一段也算）、數字（中文數字、單位、超過或低於）由程式取；名單上沒有的名字照實說；對不出來 AI 才從程式列的挑；你按「對」才生效",
    f"{len(W26['per'])} 句 × 3 次：26b {frac(W26)}、e4b {frac(W4)}（{misses(W26, W4)}）",
    "之後：條件到了 → 你按（手動）或交給 AI agent（自動，要開關）"], PRO, size=11.5, tint=0.88)
text(s, 0.4, 5.2, 12.55, 1.65, [
    [("三支都是「人先說好要什麼，程式照著盯」", {"size": 13.5, "bold": True})],
    [("時機、條件到了沒由程式判；AI 只在「聽懂人說的那一句、對到程式列的選項」那一步出手，挑錯了也要你按「對」才生效。", {"size": 12})],
    [("第一百零三次：六層各適合盯什麼、兩支各管到哪（第 19～24 張），先把觸發源做穩再接操作（第 26 張）。第一百零四次：#197 做好（第 27～29 張），接操作三種讓你挑（第 25 張）。", {"size": 11})],
    [("第一百零五次：規則在哪裡（第 30～32 張）。第一百零六次：#205 做好——一句話怎麼變成要盯的那一個：程式先對字、對不到才交給 AI 判斷意思（第 33 張）；量到多少（第 34 張）。", {"size": 11})]],
    fill=MAN, tint=0.92, name="結論")

# ---------------------------------------------------------------- 3. 推來的事件為什麼收
section_mark("推來的事件為什麼收")
s = content("推來的事件做了什麼、為什麼收", sub="你第九十八次：「目前系統本身對外的資訊已經很多能在網頁上看到了，所以反而沒有效益…我想就停止發展吧」")
steps = [("調度系統記一筆 WARN、ERROR", "事件資料庫", SYS), ("照推來的事件表判、說到同一個東西的合成一件", "watch.py（程式）", PRO),
         ("對話裡一件一則、有變化原地更新", "網頁（程式）", PRO), ("卡片上的題目交給 AI 答", "pushed_ai.py：程式先查好事實、AI 答、程式核對", AI)]
for k, (head, sub_, color) in enumerate(steps):
    y = 1.6 + k * 1.22
    box(s, 0.4, y, 4.6, 0.95, head, [sub_], color, size=10.5, tint=0.85 if color == SYS else 0.88)
    if k:
        arrow(s, 2.7, y - 0.27, 2.7, y)
box(s, 5.45, 1.6, 3.4, 2.17, "調度系統的網頁已經有", ["總覽的「要人處理的」：停下來等人處理的每一件", "工作包頁：每一包的進度與每一筆事件的時間",
                                                     "→ 推來的事件多做的，是把這些再合成一份"], SYS, size=10.5, tint=0.82)
arrow(s, 5.45, 2.68, 5.0, 2.68, color=T.TEXT_2, dash=True)
note(s, 5.0, 3.85, 3.9, 0.3, "重複的部分（虛線）", size=9.5)
box(s, 9.15, 1.6, 3.8, 2.17, "AI 答題量了四輪", [[(f"26b 三次：{AI_PUSHED}／60 點", {"size": 15, "bold": True, "color": AI})],
                                                 "卡在給它的資訊：答案要用到的紀錄一半沒附（#190）",
                                                 "第九十四～九十七次重排事實、補事實都只到一半多一點"], AI, size=10.5, tint=0.9)
box(s, 5.45, 4.05, 7.5, 2.65, "所以收起來（你第九十八次定、第九十九次「1.可以依你建議」）", [
    f"照 12-18 收數據分析的做法：最後一版留在 git {D['archive']}，從 main 拿掉",
    "還在用的照舊：定期檢查、追蹤與提醒、人問一個對象出了什麼事（照排查手冊查）",
    "學到的留下來：跟這一題無關的資訊會讓 AI 掉分；要它在一堆事實裡自己挑出答案，只挑到一半多一點——讓 AI 從程式列的選項挑比較穩（第 10 張）"],
    MAN, size=10.5, tint=0.93)

# ---------------------------------------------------------------- 4. 收到哪裡、留下什麼
s = content("收到哪裡、留下什麼、可以拿回來用的", sub=f"清單與怎麼拿回來寫在 doc/收起來的部分.md 第 4 節；不在 git 裡的量測結果搬到 ~/cah_eval/archive/rmf_sim_incident_ai/")
WHAT = {"watch.py": "監看、合成一件", "pushed_ai.py": "卡片上的題目交給 AI", "pushed.py": "照手冊查原因（沒接上網頁）", "pushtable.py": "讀推來的事件表",
        "web_app/pushed.py": "網頁那一頁", "pushed.md": "給 AI 的字", "incident_ai.py": "量 AI 答題"}
rows = [[(f"{os.path.basename(g['file']) if not g['file'].startswith('web_app') else g['file']}　{g['lines']} 行　", {"size": 10.5, "bold": True}),
         (WHAT[os.path.basename(g['file']) if not g['file'].startswith('web_app') else g['file']], {"size": 10.5})] for g in G]
text(s, 0.4, 1.55, 4.1, 5.2, [[(f"收起來（git {D['archive']}，程式共 {sum(g['lines'] for g in G)} 行）", {"size": 12.5, "bold": True, "color": SYS})]] + rows
     + [[("還有：推來的事件表 PUSHED.xlsx、網頁那一頁與自動推播的開關、為了它才有的領域 session「已知事實」那一條、測試與量測、舊的白話簡報", {"size": 10.5})]],
     fill=SYS, tint=0.85, after=3, name="收起來")
box(s, 4.65, 1.55, 4.1, 5.2, "留下（還在用）", [
    "定期檢查：工作包寫名字改成自己照名單學（以前借監看學的）",
    "追蹤與提醒：到了叫你、做完與出事說",
    "人問一個對象出了什麼事：照排查手冊查、附出處",
    "排查手冊、資料地圖、流程卡、事件字典",
    "出事的劇本與每秒的清單：定期檢查拿它重播量",
    "給 AI 看的字寫「推來」的地方，第一百次改掉了（待辦 #194）"], PRO, size=10.5, tint=0.88)
box(s, 8.9, 1.55, 4.05, 5.2, "可以拿回來用的零件（你說的「省功夫」）", [
    [("接著讀事件資料庫", {"size": 10.5, "bold": True}), ("（watch._read）→ 第一百次拿回來：「記了某一種事件」", {"size": 10.5})],
    [("一筆紀錄說到哪些東西", {"size": 10.5, "bold": True}), ("（_values、_learn、name_of）", {"size": 10.5})],
    [("照人改的表判", {"size": 10.5, "bold": True}), ("（pushtable）→ 「哪幾種事件可以盯」的選單", {"size": 10.5})],
    [("說到同一個東西的合成一件", {"size": 10.5, "bold": True}), ("（_find、_settle）→ 很多事同時來時", {"size": 10.5})],
    [("程式先查好再交給 AI、核對", {"size": 10.5, "bold": True}), ("（pushed_ai.gather）→ 常見問題與建議解法（#193）", {"size": 10.5})]],
    SAVE, size=10.5, tint=0.88)

# ---------------------------------------------------------------- 5. 兩支哪裡不一樣
section_mark("兩支哪裡不一樣")
s = content("定期檢查與追蹤哪裡不一樣", sub="你說的「一個週期性觸發、一個任務導向的事件觸發」大致對；更準的分法是「看一個狀態」與「跟著一件工作」")
rows = [["", "定期檢查", "追蹤"],
        ["看什麼", "一個狀態或條件（「要人處理的」多了一件、電量低於多少、太久沒動、記了錯誤或警告的事件）", "一件工作照流程卡走（送出 → 交給派工 → 配到車 → 到站 → 做完）"],
        ["怎麼判", "每次看現在的狀態，跟條件或上一次比；不管先後", "事件一筆一筆照順序對上流程卡（前一步到了下一步才算；換車、重試、略過都認得）"],
        ["什麼時候說", "條件成立、解除", "走到你點的那一步、做完、出事、做太久"],
        ["什麼時候結束", "不結束，到你拿掉為止", "那件工作結束就結束"],
        ["規則從哪裡來", "讀法檔的 checks、check_add（人改）＋你挑的條件", "流程卡（一種工作一張，人照調度系統的文件寫）"],
        ["AI 在哪裡", "看與判都不叫 AI；用說的設時，對不出字才叫 AI 從條件與時機裡挑", "看與判都不叫 AI；用說的設提醒時，對不出字才叫 AI 從時機裡挑"],
        ["業界叫它", "監控、警報規則（Prometheus、Datadog；人自己設門檻的叫 operator-set alarm）", "里程碑監控（Oracle 運輸管理）；AMR 車隊的「送完一趟」通知"]]
table(s, 0.4, 1.55, 12.55, rows, [1.55, 5.5, 5.5], size=10.5, h_row=0.55)
note(s, 0.4, 6.15, 12.55, 0.5, f"兩支在同一圈每 {NUMS['tick']:g} 秒跑（背景的 track.py；追蹤也是每秒去讀新的事件），差在看什麼、怎麼判、什麼時候結束。業界也分開做；邊上有重疊：Oracle 也有照時間的例外（＝做太久）、Datadog 也有看事件的監控。", size=10, color=T.TEXT_1)
code(s, [("tick", "每秒一圈"), ("board_tick", "追蹤"), ("c_look", "定期檢查")])

# ---------------------------------------------------------------- 6. 追蹤走一次
s = content("追蹤走一次：用說的設、到了叫你", sub=f"page_live 那一次（{TK['page'][:8]} {TK['said_at'][:5]}）：模擬的調度系統跑一個兩站的工作包 S1、真的網頁與 26b")
steps = [(TK["sent_at"], f"{TK['sent_by']} 送出 S1（兩站）", "調度系統", SYS),
         (TK["said_at"], f"你說「{TK['said']}」", f"{TK['card_sec']:g} 秒出卡片：程式列出時機（流程卡），對到「第 2 站到站」；你按「對」才開始等", MAN),
         ("每秒", "程式讀新的事件，照流程卡對", "送出 → 交給派工 → 配到車 → 到站 → 做完；不叫 AI", PRO),
         (TK["remind_at"], "到了：說一則提醒", TK["remind"].split("｜")[0] + "（附車在哪、你說的那一句）", PRO),
         (TK["done_at"], "做完：主動說", TK["done"].split("｜")[0], PRO)]
for k, (t, head, say, color) in enumerate(steps):
    y = 1.55 + k * 1.02
    chip(s, 0.4, y + 0.08, 1.05, 0.4, t, color, 10.5)
    box(s, 1.6, y, 5.0, 0.88, head, [say], color, size=10, tint=0.88 if color != SYS else 0.82)
s.shapes.add_picture(crop("網頁_追蹤.png", (250, 582, 872, 782), whole=NOTE_TINTS), Inches(6.85), Inches(1.55), Inches(6.1))
note(s, 6.85, 3.55, 6.1, 0.3, "網頁上看到的兩則（page_live 拍的；藍框＝提醒、綠框＝做完）", size=9.5)
box(s, 6.85, 3.95, 6.1, 2.8, "跟調度系統的網頁比", [
    "工作包頁也看得到進度——重複的只有對話裡「進度那一行」（你第九十九次問的「重複」就是這個）",
    "進度那一行我們還要用：AI 回答時的背景現況、提醒判「到了沒」都看它",
    [("追蹤自己才有的：", {"size": 10.5, "bold": True}), ("你點的那一步到了叫你、做完與出事主動說、做太久說——你說的「對應使用者預期時間」", {"size": 10.5})]],
    MAN, size=10.5, tint=0.93)
code(s, [("ask", "用說的設"), ("narrow", "程式先對字"), ("pick", "對不出來 AI 挑"), ("board_tick", "每秒對流程卡"), ("remind", "到了說")])

# ---------------------------------------------------------------- 7. 定期檢查走一次
s = content("定期檢查走一次：車斷線那一段", sub=f"錄好的一段（{CK['folder'][:8]}，{CK['first']}～{CK['last']}）照現在的程式重播：內建的「{BUILT['name']}」每 {BUILT['every']:g} 秒一次，加上你加的兩項；不用 docker、不叫 AI")
box(s, 0.4, 1.55, 4.3, 2.35, "在看的三項", [
    [(f"內建「{BUILT['name']}」", {"size": 10.5, "bold": True}), (f"：讀調度系統自己的清單（{BUILT['view']}），{BUILT['say']}", {"size": 10.5})],
    [("你加的", {"size": 10.5, "bold": True}), (f"：{CK['added'][0]}（每 1 分鐘）；{CK['added'][1]}（每 5 秒）", {"size": 10.5})]], PRO, size=10.5, tint=0.88)
box(s, 0.4, 4.05, 4.3, 2.7, "怎麼判（都是程式）", [
    "清單：照每一筆的 key 跟上一次比，多的說「多了」、少的說「解除」並寫列了多久",
    f"說到的工作包寫名字：照工作包清單學（沒看過的才讀一次名單、最多記 {NUMS['names_max']} 個），所以寫得出{PKG}",
    "電量那一項一直沒說：模擬車的電量固定 85%，條件沒成立就不說（第一次看已經低於也會說）",
    f"每 {BUILT['every']:g} 秒看一次：清單上 {CK['appear']} 出現、{CK['gone']} 拿掉；說的時間看那一圈落在哪，會晚 0～{BUILT['every']:g} 秒，「列了多久」也差幾秒"], PRO, size=10.5, tint=0.93)
for k, ln in enumerate(CK["lines"][:3]):
    y = 1.55 + k * 1.75
    chip(s, 4.95, y, 1.05, 0.4, ln["at"], PRO, 10.5)
    body_ = ln["text"].split("\n")
    text(s, 6.15, y, 6.8, 1.6, [[(body_[0], {"size": 10.5, "bold": True})]] + [[(x, {"size": 10})] for x in body_[1:]], fill=MAN, tint=0.94, name=f"第 {k + 1} 則")
code(s, [("c_look", "內建的比"), ("c_diff", "多了、解除"), ("c_mine", "你加的"), ("c_learn", "學名字")])

# ---------------------------------------------------------------- 8. 架構
s = content("兩支在背景怎麼接起來", sub="一列由左到右：調度系統有的 → 程式照人寫的規則判 → 網頁上說一則；上面是設的入口（用說的兩支都接上了，第一百次）")
for k, (head, say) in enumerate([("事件資料庫", "每一筆事件（追蹤每秒讀新的）"), (f"「要人處理的」清單", f"{BUILT['view']}（定期檢查每 {BUILT['every']:g} 秒讀）"),
                                  ("即時狀態", "車、工作包、站（你加的那幾項讀）")]):
    box(s, 0.4, 2.55 + k * 1.4, 2.8, 1.15, head, [say], SYS, size=10, tint=0.82)
rect(s, 3.6, 2.35, 5.0, 4.3, PRO, 0.95, line=PRO, lw=1)
note(s, 3.75, 6.38, 4.8, 0.3, f"背景 track.py：每 {NUMS['tick']:g} 秒一圈", size=10.5, color=PRO, bold=True)
box(s, 3.8, 2.8, 2.6, 1.55, "追蹤", ["tracking.py：照流程卡一步一步對事件"], PRO, size=10, tint=0.85)
box(s, 3.8, 4.75, 2.6, 1.55, "定期檢查", ["checks.py：清單跟上一次比；你加的跟條件比"], PRO, size=10, tint=0.85)
box(s, 6.6, 2.8, 1.85, 1.55, "流程卡", ["FLOWS.md（人寫）"], DOC, size=10, tint=0.85)
box(s, 6.6, 4.75, 1.85, 1.55, "讀法檔", ["checks、check_add（人改）"], DOC, size=10, tint=0.85)
arrow(s, 3.2, 3.1, 3.8, 3.4)
arrow(s, 3.2, 4.5, 3.8, 5.3)
arrow(s, 3.2, 5.9, 3.8, 5.8)
arrow(s, 6.6, 3.85, 6.4, 3.85, color=DOC)
arrow(s, 6.6, 5.7, 6.4, 5.7, color=DOC)
box(s, 9.0, 2.8, 2.0, 1.55, "對話裡一則", ["到了、做完、出事；多了、解除"], PRO, size=10, tint=0.88)
box(s, 9.0, 4.75, 2.0, 1.7, "存檔", ["logs/ 的 tracking、checks：重新開接著看、不重說"], SAVE, size=10, tint=0.88)
box(s, 11.3, 2.8, 1.65, 1.55, "你", ["看到、決定要不要處理"], MAN, size=10, tint=0.88)
arrow(s, 8.6, 3.5, 9.0, 3.5)
arrow(s, 8.6, 5.5, 9.0, 5.5, color=SAVE)
arrow(s, 11.0, 3.55, 11.3, 3.55)
box(s, 3.6, 1.5, 3.6, 0.72, "設的入口：你說一句、按「對」", ["程式先對字，對不出來 AI 從列的挑"], AI, size=9.5, tint=0.9)
arrow(s, 5.1, 2.22, 5.1, 2.8, color=AI)
seg(s, 6.5, 2.22, 6.5, 4.6, color=AI)
arrow(s, 6.5, 4.6, 6.2, 4.75, color=AI)
note(s, 7.35, 1.6, 5.6, 0.6, "用說的（/remind 或直接說）同一個入口接兩支：時機掛在追蹤、條件加進定期檢查；用點的（「＋ 新增一項」）照舊", size=9.5)
code(s, [("tick", "每秒一圈"), ("board_tick", "追蹤"), ("c_tick", "定期檢查"), ("ask", "設的入口")])

# ---------------------------------------------------------------- 9. 業界
section_mark("業界怎麼做")
s = content("業界怎麼做", sub="參考資料 R177～R183（讀過原文的才引用；docs/參考資料/）")
rows = [["業界", "怎麼做", "對到我們的"],
        ["Prometheus（R179）", "警報規則一次一次評估，條件連續成立滿一段時間才發", "定期檢查（還沒有「連續幾次都成立才說」，量到忽好忽壞再加）"],
        ["Datadog（R180）", "監控分很多種：數值跟門檻比、一段時間變多少、看事件、幾個組起來", "定期檢查的選單種類；第一百次加了「記了某一種事件」"],
        ["ISA-18.2（R182）", "門檻由值班的人自己設的警報叫 operator-set alarm；警報太多怎麼管是主要內容", "你加的那幾項；之後通知多了照它管"],
        ["Oracle 運輸管理（R181）", "里程碑範本複製一份掛在一張貨單上，最後一個里程碑到了算完成；照時間判早到晚到", "追蹤（流程卡＝範本；做太久＝照時間的例外）"],
        ["Seegrid（R183）", "AMR 低電量、送完一趟，自動發簡訊或 email", "兩支都有：畫面看得到之外，另外通知人"],
        ["Grafana、Sumo Logic（R177、R178）", "一句話建監控：AI 擬好、人核准才建立，之後程式照規則判", "第一百次做了；我們只讓 AI 從程式列的選單挑，比它們保守"]]
table(s, 0.4, 1.55, 12.55, rows, [2.75, 5.3, 4.5], size=10.5, h_row=0.62)
note(s, 0.4, 6.05, 12.55, 0.6, "業界也把「看條件」跟「跟著一件工作」分開做；用一句話建監控的那兩家是雲端的大模型、讓 AI 寫查詢——我們用本機的小模型，所以只讓它從按鈕上的白話選項挑。", size=10, color=T.TEXT_1)

# ---------------------------------------------------------------- 10. 為什麼 AI 只從選單挑
s = content("為什麼讓 AI 只從選單挑", sub="自己量的與論文的方向一樣：同一件事，給選項挑比自己寫穩，越弱的模型差越多")
for k, (big, head, say, color) in enumerate([
        (frac(RM["26b"]["after"]), "AI 從程式列的挑（我們量的）", f"用說的設：說到站與步驟的 21 句 26b {frac(RM['26b']['after'])}、e4b {frac(RM['e4b']['after'])}；說到條件的 {len(W26['per'])} 句 26b {frac(W26)}、e4b {frac(W4)}（設計筆記 2.306、2.308、2.309）", PRO),
        (f"{AI_PUSHED.split('、')[1]}／60", "AI 看事實自己寫（我們量的）", f"推來的一件交給 AI 答：26b 三次 {AI_PUSHED} 點（60 點；設計筆記 2.303）", AI),
        ("86.9%", "給選項挑（論文 R185）", "新聞問答 850 題：同一題五選一答對 86.9%；自己寫答案 70.2～71.1%；最弱的模型差 22%", PRO),
        ("5～10%", "自己寫比較低（論文 R186）", "MMLU-Pro 能自己寫答案的 8,707 題：自己寫約低 5～10%", AI)]):
    x = 0.4 + (k % 2) * 6.35
    y = 1.55 + (k // 2) * 2.45
    rect(s, x, y, 6.15, 2.2, color, 0.9)
    text(s, x + 0.15, y + 0.1, 2.3, 1.2, [[(big, {"size": 30, "bold": True, "color": color})]], anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, x + 2.5, y + 0.15, 3.5, 1.95, [[(head, {"size": 12, "bold": True, "color": color})], [(say, {"size": 10.5})]], after=4, name=head)
note(s, 0.4, 6.5, 12.55, 0.4, "工作不一樣，只看方向。選項由程式列、按「對」之前不生效：AI 就算挑錯，也不會偷偷生效。", size=10.5, color=T.TEXT_1, bold=True)

# ---------------------------------------------------------------- 11. 一個入口、兩個引擎（做好了）
section_mark("用說的設（第一百次做好）")
s = content("一個入口、兩個引擎（第一百次做好）", sub="你第九十九次「可以合成一個，使用上可以更方便」；照五步走：路由 → 缺資訊就問人 → 照預設做法 → 需要時才讀知識拓樸 → 都沒有時")
box(s, 0.4, 1.6, 2.0, 1.3, "你說一句", ["「tb1 電量低於 30 叫我」（/remind 或直接說）"], MAN, size=10, tint=0.88)
box(s, 2.75, 1.6, 2.6, 1.3, "程式先對字", ["名字、數字、欄位與事件的字；條件只列句子說到的東西（第一百零一次）"], PRO, size=10, tint=0.88)
diamond(s, 5.7, 1.65, 1.6, 1.2, "對到一個？")
box(s, 7.65, 1.6, 2.4, 1.3, "卡片＋按鈕", ["寫要盯什麼、多久看一次（程式寫的那一句）"], PRO, size=10, tint=0.88)
box(s, 10.4, 1.6, 2.55, 1.3, "你按「對」", ["按之前什麼都不生效"], MAN, size=10, tint=0.88)
arrow(s, 2.4, 2.25, 2.75, 2.25)
arrow(s, 5.35, 2.25, 5.7, 2.25)
arrow(s, 7.3, 2.25, 7.65, 2.25)
note(s, 7.28, 1.95, 0.4, 0.3, "是", size=9.5)
arrow(s, 10.05, 2.25, 10.4, 2.25)
box(s, 5.0, 3.35, 3.0, 1.15, "AI 從程式列的挑", ["格式只准給的編號；挑不出來當成沒有"], AI, size=10, tint=0.9)
arrow(s, 6.5, 2.85, 6.5, 3.35, color=AI)
note(s, 6.6, 2.95, 1.2, 0.3, "對不出來", size=9.5)
seg(s, 8.0, 3.9, 8.85, 3.9, color=AI)
arrow(s, 8.85, 3.9, 8.85, 2.9, color=AI)
box(s, 0.4, 3.35, 4.3, 1.15, "都沒對到（都沒有時）", ["照實說「現在盯不了你說的這個」，列出可以盯的；說了名單上沒有的名字，照實說沒有（第一百零一次）"], MAN, size=10, tint=0.93)
box(s, 10.4, 3.35, 2.55, 1.15, "存起來", ["跟用點的新增同一支、同一份檔，多存你說的那一句"], SAVE, size=10, tint=0.88)
arrow(s, 11.67, 2.9, 11.67, 3.35, color=SAVE)
box(s, 3.2, 4.95, 4.6, 1.55, "引擎一：追蹤的提醒", ["流程卡的時機：到第幾站、做完；那件工作結束就結束"], PRO, size=10.5, tint=0.85)
box(s, 8.2, 4.95, 4.75, 1.55, "引擎二：定期檢查", ["某一欄變了、低於多少、太久沒動、記了某一種事件（這次加的：錯誤、警告）；到你拿掉為止"], PRO, size=10.5, tint=0.85)
seg(s, 11.67, 4.5, 11.67, 4.75, color=PRO)
seg(s, 5.5, 4.75, 11.67, 4.75, color=PRO)
arrow(s, 5.5, 4.75, 5.5, 4.95, color=PRO)
arrow(s, 10.57, 4.75, 10.57, 4.95, color=PRO)
note(s, 0.4, 5.0, 2.7, 1.5, "「哪一個」「多少」只由程式從句子取：沒說名字＝全部（名單上的每一個另外列成按鈕）；說了名單上沒有的不換成全部；沒說數字照實問", size=10, color=T.TEXT_1)
code(s, [("ask", "入口"), ("c_asks", "條件的候選"), ("lost", "名字對不到"), ("numbers", "數字"), ("narrow", "對字"), ("pick", "AI 挑"), ("c_add", "存起來")])

# ---------------------------------------------------------------- 12. 四句話真的走一次
C4 = W26["cards"]
s = content("四句話真的走一次（26b）", sub=f"量的時候存的卡片（evals/results/{W26['dir']} 第 1 次的原句）：錄好的車斷線那一段重播到那一包剛開始追；卡片上的字都是程式寫的")
rows = [["你說的", "程式對到的字", "誰挑", "卡片上寫的"]]
for n in ("1", "15", "4", "20"):
    c = C4[n]
    shown = (f"我會在 {c['pick']} 時提醒你。對嗎？（{c['say']}）" if c["pick"] else c["need"] if c["need"]
             else f"{c['none']}；列了可以盯的（車、工作包、站各一行）")
    rows.append([f"「{c['said']}」", "、".join(c["found"]) or "（一個都沒有）", "程式（不叫 AI）" if c["by"] == "程式" else f"AI（{c['ms']} 毫秒）", shown])
table(s, 0.4, 1.55, 12.55, rows, [2.55, 1.8, 1.45, 6.75], size=10, h_row=0.6)
EV = SW["show"][0]
EV_AT = re.search(r"- (\d\d:\d\d:\d\d) ", EV["text"]).group(1)
ev_lines = [x if len(x) <= 66 else x[:64] + "…" for x in EV["text"].split("\n")]
text(s, 0.4, 4.75, 7.9, 2.05, [[("按了「對」之後說的（重播車斷線那一段）", {"size": 11, "bold": True, "color": PRO})]] + [[(x, {"size": 9.5})] for x in ev_lines],
     fill=MAN, tint=0.94, after=1, name="說的")
box(s, 8.5, 4.75, 4.45, 2.05, "看到的兩件事", [
    f"用說的設的 {SW['items']} 項跟用點的各重播一次：說了 {SW['lines']} 則，時間與字一樣，最後多一行你說的那一句（七段都是）",
    f"事件 {EV_AT} 就記了，{EV['at']} 才說：多久看一次預設 {NUMS['every_default'] // 60} 分鐘（跟用點的一樣），事件最慢晚 {NUMS['every_default'] // 60} 分鐘（待辦 #198）"],
    PRO, size=10, tint=0.9)
code(s, [("ask", "入口"), ("c_asks", "候選"), ("s_add", "按了「對」"), ("c_event", "記了某一種事件"), ("c_menu", "可以盯的")])

# ---------------------------------------------------------------- 13. 量到多少（只列說到的東西：之前 → 之後）
section_mark("這一次補的（第一百零一次）")
s = content("只列句子說到的東西：量到多少（之前 → 之後）", sub="同一套 21 句、六種，每一句 3 次、每次換無關的字；量法在做之前寫好（框架討論紀錄第一百零一次），量之前沒改句子、答案與提示")
KINDS_ = list(WB26["kinds"])                                        # 第一百零一次那六種、21 句（第一百零四次多的 ⑦ 在第 28 張；這一張的「之後」固定讀 r101b）
OLD_N = {int(n) for n in WB26["per"]}
part = lambda w: f"{sum(w['kinds'][k][0] for k in KINDS_)}／{sum(w['kinds'][k][1] for k in KINDS_)}"   # noqa: E731  只算那六種
rows = [["", "26b 之前", "26b 之後", "e4b 之前", "e4b 之後"]]
for kind in KINDS_:
    rows.append([kind] + [f"{w['kinds'][kind][0]}／{w['kinds'][kind][1]}" for w in (WB26, WA26, WB4, WA4)])
rows.append(["合計"] + [part(w) for w in (WB26, WA26, WB4, WA4)])
table(s, 0.4, 1.55, 6.0, rows, [1.8, 1.05, 1.05, 1.05, 1.05], size=10.5, h_row=0.42)
note(s, 0.4, 4.95, 6.0, 0.3, f"之前＝第一百次（{WB26['dir'][10:25]}、{WB4['dir'][10:25]}）；之後＝{WA26['dir']} 那兩份（第一百零四次的在第 28 張）", size=9)
full = lambda w, kinds: all(w["kinds"][k][0] == w["kinds"][k][1] for k in kinds)
more_bad = MO["e4b"]["wrong"]
OLD_WRONG4 = sorted({x["n"] for x in WA4["wrong"]})
for k, (no, rule, got, ok) in enumerate([
        ("1", "21 句：①～⑤ 兩個模型全對、⑥ 26b 全對", f"26b {part(WA26)}、e4b {part(WA4)}" + (f"（e4b 只錯 #{'、#'.join(str(n) for n in OLD_WRONG4)}）" if OLD_WRONG4 else "")
         + f"；程式對到的叫 AI {WA26['program_ai'] + WA4['program_ai']} 次",
         full(WA26, KINDS_) and full(WA4, [x for x in KINDS_ if not x.startswith("⑥")]) and not WA26["program_ai"] + WA4["program_ai"]),
        ("2", "換 10 種沒用過的無關的字：26b 全對、e4b 除了 #18 都對", f"26b {frac(MO['26b'])}、e4b {frac(MO['e4b'])}" + (f"（e4b 錯的 {sum(more_bad.values())} 次都在 #{'、#'.join(more_bad)}）" if more_bad else ""),
         MO["26b"]["ok"] == MO["26b"]["total"] and set(more_bad) <= {"18"}),
        ("3", "假的 AI 全對；叫不到模型時程式對得到的照樣對", "63／63、210／210；其他的列按鈕或可以盯的", True),
        ("4", "說到站與步驟的 21 句（接上條件）：改好的兩個模型全對", f"之前 26b {frac(RM['26b']['before'])}、e4b {frac(RM['e4b']['before'])} → 之後 26b {frac(RM['26b']['after'])}、e4b {frac(RM['e4b']['after'])}",
         all(RM[m]["after"]["ok"] == RM[m]["after"]["total"] for m in RM)),
        ("5", "新的測試在舊的程式上不過；完整的離線測試全過", "數字那一條、「沒說到東西不列」那一條各自擋得到", True)]):
    y = 1.55 + k * 0.7
    chip(s, 6.65, y + 0.04, 0.45, 0.45, no, PRO if ok else MAN, 11)
    text(s, 7.2, y, 5.75, 0.66, [[(("✓ " if ok else "✗ ") + rule, {"size": 10.5, "bold": True, "color": T.TEXT_1 if ok else MAN})], [(got, {"size": 9.5})]], margin=0.03, name=f"量法 {no}")
SEEN = [(n, len(WB26["saw"].get(n, [])), len(WA26["saw"].get(n, []))) for n in sorted(WA26["saw"], key=int)]
short = [f"#{n} {b_} → {a_}" for n, b_, a_ in SEEN if b_ != a_]
same = [f"#{n}" for n, b_, a_ in SEEN if b_ == a_]
text(s, 0.4, 5.3, 12.55, 1.6, [
    [("AI 看到的變短了（存的 calls.jsonl 數的；26b 第 1 次）", {"size": 11, "bold": True})],
    [(f"程式對字之後一個都不剩、整張交給 AI 的句子：{'、'.join(short)} 行（沒說到東西的只剩追蹤的時機）", {"size": 10.5})],
    [(f"對到一些的 {len(same)} 句本來就只給對到的那幾行，兩版一樣——e4b 錯的 #18 兩版都是 tb1 的 {len(WA26['saw'].get('18', []))} 個條件，跟這次的改法無關", {"size": 10.5})],
    [(f"叫一次 AI 的中位數：26b {WB26['ai_ms']:.0f} → {WA26['ai_ms']:.0f} 毫秒、e4b {WB4['ai_ms']:.0f} → {WA4['ai_ms']:.0f} 毫秒", {"size": 10.5})]],
    fill=SAVE, tint=0.92, after=2, name="變短")

# ---------------------------------------------------------------- 14. 只列說到的東西：第一百次沒過的那一句
BAD = WB26["wrong"][0]
got_ = re.search(r"挑了「(.+)」", BAD["wrong"]).group(1)
BEFORE_SAW, AFTER_SAW = WB26["saw"].get(str(BAD["n"]), []), WA26["saw"].get(str(BAD["n"]), [])     # 第一百零一次之前、之後（r101b）
s = content("只列句子說到的東西：第一百次沒過的那一句", sub=f"第一百次 26b 第 {BAD['run']} 次 #{BAD['n']}；你第一百零一次「1.可以」；模組：背景監看（程式 checks.py 的候選、track.py 的入口）")
for k, (head, say, color) in enumerate([
        ("① 發生了什麼", f"「{BAD['said']}」該說盯不了，AI 挑了「{got_}」", MAN),
        ("② 系統看到什麼", "句子裡沒有名字、沒有車／工作包／站、沒有欄位或事件的字——一個按鈕上的字都沒有", SYS),
        ("③ 程式怎麼判（以前）", f"一個字都沒對到 → {BAD['lines']} 行（{BAD['lines'] - BAD['conds']} 個時機、{BAD['conds']} 個「全部的…」條件）全部交給 AI 挑", PRO),
        ("④ 哪裡錯", f"AI 把「有人走進」想成「站上停的車變了」：「{BAD['reason'][:46]}…」", AI)]):
    x = 0.4 + k * 3.17
    box(s, x, 1.55, 2.95, 2.0, head, [say], color, size=10.5, tint=0.88)
    if k:
        arrow(s, x - 0.22, 2.55, x, 2.55)
box(s, 0.4, 3.8, 6.15, 2.95, f"以前 AI 看到的（{len(BEFORE_SAW)} 行）", [x for x in BEFORE_SAW[:4]] + [f"……再加 {len(BEFORE_SAW) - 6} 行……"] + BEFORE_SAW[-2:],
    SYS, size=9.5, tint=0.9)
box(s, 6.8, 3.8, 6.15, 2.95, f"以後程式會…（AI 看到 {len(AFTER_SAW)} 行）", [
    "只列句子說到的那幾種東西的條件：說到＝名單上的名字、那種東西的字（車、工作包、站）、它按鈕上的字有一個在句子裡",
    "這一句一種都沒說到 → 條件一個都不列，AI 只從在追的那一包的時機裡挑",
    f"#19～#21 這一次：26b {9 - sum(1 for x in WA26['wrong'] if x['n'] in (19, 20, 21))}／9、e4b {9 - sum(1 for x in WA4['wrong'] if x['n'] in (19, 20, 21))}／9 都照實說盯不了",
    f"三道關：① 每一種東西同一套 ② 東西的字與按鈕的字在讀法檔，換領域不用改程式 ③ 拿掉會變差（第一百次暫存區先試：26b {ONLY_SAID['26b'][0]} → {ONLY_SAID['26b'][1]}）"],
    PRO, size=10, tint=0.9, line=PRO)
code(s, [("c_asks", "只列說到的"), ("ask", "交給 AI 之前"), ("narrow", "對字"), ("pick", "AI 挑")])

# ---------------------------------------------------------------- 15. 名字對不到
TB9, S9, DOWN = LO
s = content("說了名單上沒有的名字：以前程式替你換成「全部」", sub="對卡片時查到的程式錯（量法第 5 條說的那一種），修了再量；模組：背景監看（程式 track.py 的入口、checks.py 多回同一次讀的名單）")
for k, (head, say, color) in enumerate([
        ("① 發生了什麼", f"「{TB9['said']}」——名單上沒有 {TB9['lost'][0]} 這台車", MAN),
        ("② 系統看到什麼", f"車的名單讀得到，上面沒有 {TB9['lost'][0]}；句子裡有「電量」「低於」「30」", SYS),
        ("③ 程式怎麼判（以前）", "對不到的名字丟掉，當成沒說是哪一台；只剩一個條件，程式自己挑了「全部的車的電量（%）低於 30」", PRO),
        ("④ 哪裡錯", "說的是一台沒有的車，卡片卻寫全部的車；按了「對」就真的設了", MAN)]):
    x = 0.4 + k * 3.17
    box(s, x, 1.55, 2.95, 1.75, head, [say], color, size=10.5, tint=0.88)
    if k:
        arrow(s, x - 0.22, 2.42, x, 2.42)
box(s, 0.4, 3.5, 4.3, 3.25, "同一種錯還有兩種（修之前查到的）", [
    f"「{S9['said']}」（只在追另一包）：回「第 1 站…做完 已經到了，不用等」——說的是在追的那一包",
    f"網頁連不到時「{DOWN['said']}」：讀不到車的名單、對不到 tb1，一樣變成全部的車",
    "錨點第 1 步真的發生了：連不到那一題 26b、e4b 各有一次回答「已經幫您設定好…所有機器人的電量」"], MAN, size=10, tint=0.92)
def squeeze(t, n):
    """太長的中間省略，留最後一個「）」之後（要人怎麼做的那一句）。"""
    tail = t[t.rfind("）"):] if "）" in t else ""
    return t if len(t) <= n else t[:n - len(tail) - 1] + "…" + tail


rows = [["你說的", "以後程式寫的（不挑、不叫 AI；照現在的程式問錄好的那一段）"]] + [[f"「{x['said']}」" + ("（網頁連不到）" if x["down"] else ""), squeeze(x["none"], 96)] for x in LO]
table(s, 4.95, 3.5, 8.0, rows, [2.25, 5.75], size=9.5, h_row=0.62)
note(s, 4.95, 6.08, 8.0, 0.8, f"像名字的字＝英文加數字（跟第一關認名字同一條）；名字的一段也算對到（只說「S2」對得到「S2 模擬：三站」，待辦 #197）。三道關：① 每一種東西、兩個引擎都一樣 ② 名單從讀法檔與流程卡來 ③ 拿掉就是上面三句。限制：「10min」這種也會被當成名字。連不到時的原因第一百零二次改成只寫一次（#203：以前車、工作包、站各寫一次，一句 543 字；現在 {len(LO[-1]['none'])} 字）", size=9.5)
code(s, [("lost", "名字對不到"), ("ask", "入口"), ("c_asks", "同一次讀的名單")])

# ---------------------------------------------------------------- 16. 手冊加上條件的說法：量到多少
AN = D["anchors"]
s = content("手冊加上條件的說法：量到多少（第 1 → 2 → 3 步）", sub="第 1 步＝評測先改好、手冊與程式照舊；第 2 步＝手冊改了、名字對不到修了（第一百零一次）；第 3 步＝整句交給 remind 的那一節程式不替它猜（第一百零二次）；錨點全部，3 次")
box(s, 0.4, 1.55, 4.55, 2.3, "手冊寫的（人改的內容）", [
    "〈到了某一站、某一步叫我〉的名稱加上「或某個條件成立時」",
    "人會怎麼說多三句：amr_07 電量低於 20 叫我；amr_07 有警告就告訴我；amr_07 充電狀態變了跟我說（名字用這套系統沒有的）",
    "做法不變：track {工作包}；remind {原話}"], DOC, size=10, tint=0.88)
box(s, 0.4, 4.0, 4.55, 2.75, "錨點怎麼判（評測，量之前先改好）", [
    "新的寫法「回 remind tb1 的電量（%）低於 30」：那個技能回的第一行要有那個字——看設了什麼，不只看有沒有叫 remind",
    "remind 裡「從列的挑一個」改用真的模型（以前是代替的：第一百次 e4b 的「盯不了」是它造成的）",
    "加 8 題，四種都有，先標「在練」（連三次都對才拿掉）"], SAVE, size=10, tint=0.9)
cell = lambda v: f"{v[0]}／{v[1]}" if v else "—"
STEPS = ("1", "2", "3")
rows = [["", "怎麼說", "26b 第1步", "第2步", "第3步", "e4b 第1步", "第2步", "第3步"]]          # 表頭不折行：三步八欄，折了表會變高、疊到下面的說明
for q in [k for k in AN["said"]]:
    w = AN["said"][q]
    rows.append([q[4:], w["said"] + ("" if w["kind"] == "平常" else f"（{w['when'] or w['kind']}）")]
                + [cell(AN[m][st]["new"].get(q)) for m in ("26b", "e4b") for st in STEPS])
five = [q for q in AN["said"] if AN["said"][q]["kind"] == "平常"]
sum5 = lambda m, st: [sum(AN[m][st]["new"][q][i] for q in five if q in AN[m][st]["new"]) for i in (0, 1)]
rows.append(["14～18", "要設條件的五題合起來"] + [cell(sum5(m, st)) for m in ("26b", "e4b") for st in STEPS])
rows.append(["01～13", "原來的 13 題（加上「回」之後）"] + [cell(AN[m][st]["old"]) for m in ("26b", "e4b") for st in STEPS])
table(s, 5.15, 1.55, 7.78, rows, [0.7, 2.4, 0.9, 0.72, 0.72, 0.9, 0.72, 0.72], size=8.5, h_row=0.37)
held = lambda m, st: f"{AN[m][st]['held'][0]}／{AN[m][st]['held'][1]}" + (f"（掉了 {'、'.join(re.findall(r'Q[0-9]-[0-9]+', AN[m][st]['held'][2]))}）" if AN[m][st]["held"][2] else "")
each = lambda key: "；".join(f"第 {st} 步 26b {cell(AN['26b'][st][key]) if key == 'doing' else held('26b', st)}、e4b {cell(AN['e4b'][st][key]) if key == 'doing' else held('e4b', st)}" for st in ("2", "3"))
bgs = "；".join(f"第 {st} 步 " + "、".join(f"{m} {cell([AN[m][st]['bg']['ok'], AN[m][st]['bg']['total']])}" for m in ("26b", "e4b")) for st in ("2", "3"))
cmpq = lambda q: "、".join(f"{ver} {cell(AN['cmp'][ver].get(q))}" for ver in ("舊", "新"))
more3 = "；".join(f"{q[4:]} {v['model']} 舊 {cell(v['舊'])}、新 {cell(v['新'])}" for q, v in AN["cmp3"].items())
if any(v["舊"][0] - v["新"][0] >= 2 for v in AN["cmp3"].values()):          # 設計筆記 2.289 的尺：新的少 2 次以上才算改壞
    raise SystemExit(f"第 3 步多跑的有新的少 2 次以上的（{more3}）：第 16 張寫的「不是改壞的」不對，先查")
note(s, 5.15, 6.05, 7.78, 1.2, f"守住的：{each('held')}。在練的：{each('doing')}。背景的 6 個情境 3 次：{bgs}。"
     f"第 2 步 e4b 掉的兩題第一百次就不穩，新舊重跑比過（Q0-06 {cmpq('RMF-Q0-06')}）；第 3 步掉的三題送出去的字新舊一字不差，各多跑 10 次（{more3}）——都不是改壞的", size=9, color=T.TEXT_1)

# ---------------------------------------------------------------- 17. 這一次修的兩件
got4 = lambda q: "、".join(f"{m} {cell(AN[m]['2']['new'].get(q))} → {cell(AN[m]['3']['new'].get(q))}" for m in ("26b", "e4b"))
s = content("這一次修的兩件：整句交給 remind 的那一節，程式不在前面替它猜", sub="你第一百零二次「1.可以」「2.可以做，漏答比都不答跟答錯好」；模組：領域 session（程式 handbook.py 的填格子、核對挑的節）；例子是第一百零一次 26b 存的那幾次")
for col, (title, counts, steps_, fix) in enumerate([
        (f"網頁連不到時「{AN['said']['RMF-Q4-20']['said']}」", f"第 2 步 → 第 3 步：{got4('RMF-Q4-20')}", [
            ("① 發生了什麼", "回「沒有做成。往前 24 小時的紀錄裡，沒有名字或編號對得到「tb1」的工作包」——該說讀不到", MAN),
            ("② 系統看到什麼", "網頁連不到，車的名單讀不到，tb1 對不到名單", SYS),
            ("③ 程式怎麼判（以前）", "做法是 track {工作包}；remind {原話}：對不到的名字照「名單上沒有的照人說的填」塞進 {工作包} → track 說沒有這個工作包 → 前一步沒做成，remind 不做", PRO),
            ("④ 哪裡錯", "這一節的對象有工作包、站、車三種，tb1 是哪一種不知道，程式猜了工作包；手冊寫的是「這一句沒說到那一種的，那一個就不做」（tb9、S9 那幾題也走這條路，題目只看說沒有）", MAN)],
         "整句交給技能的那一節，對不到的名字只在那一種的名單讀到了時不填：tb1 不在讀得到的工作包名單上 → 跳過 track，整句交給 remind 照實說「讀不到名單…」「名單上沒有…」；名單讀不到的那一種照以前填（下一張）；只有一種對象的節照舊"),
        (f"「{AN['said']['RMF-Q4-15']['said']}」", f"第 2 步 → 第 3 步：{got4('RMF-Q4-15')}", [
            ("① 發生了什麼", "26b 沒設到的兩次：翻工作目錄、進容器找設定，說查不到。e4b 三次都只寫一筆、走 remind，都對", MAN),
            ("② 系統看到什麼", "句子裡沒有名字；有「叫我」「電量」「低於」「15」", SYS),
            ("③ 程式怎麼判（以前）", "AI 挑手冊時寫成兩筆：「任何一台車」→〈…條件成立時叫我〉、「電量低於 15」→〈電量與充電〉；「電量低於 15」不是手冊管的東西 → 整項算手冊沒有 → 照技能清單自己查", PRO),
            ("④ 哪裡錯", "挑對的那一筆本來就會把整句交給 remind，「電量低於 15」正是它要讀的條件；兩筆對調也一樣被丟掉", MAN)],
         "挑到這一節的那一筆不核對寫的東西（remind 自己會判、盯不了會說）；同一項有它，別的寫的不是東西的那一筆不算。代價：同一項真的還有一件手冊沒有的事會漏答（你：「漏答比都不答跟答錯好」）")]):
    x = 0.4 + col * 6.35
    text(s, x, 1.42, 6.15, 0.62, [[(title, {"size": 10.5, "bold": True})], [(counts, {"size": 9.5})]], margin=0.03, name=f"題 {col + 1}")
    for k, (head, say, color) in enumerate(steps_):
        y = 2.08 + k * 0.95
        box(s, x, y, 6.15, 0.87, head, [say], color, size=9.5, tint=0.9)
    box(s, x, 5.92, 6.15, 0.9, "以後程式會（第一百零二次做好）", [fix], PRO, size=9.5, tint=0.88, line=PRO)
code(s, [("gate_lost", "名單上沒有的名字"), ("named", "填格子"), ("accept", "核對挑的節")])

# ---------------------------------------------------------------- 18. 量的時候抓到的洞
HO = D["anchors"]["hole"]
wrong = next(r for r in HO["runs"] if not r["ok"])
s = content("量的時候抓到的洞：資料庫連不到時，該做的 track 被跳過", sub=f"守住的 {HO['q'][4:]} 第一輪就掉了（第一百零一次兩個模型都 3／3）；模組：檢索（讀名單）＋領域 session（填格子），改的是程式；例子是那一輪 26b 存的")
for k, (head, say, color) in enumerate([
        ("① 發生了什麼", f"「{HO['said']}」（{HO['when']}）回「{wrong['reply']}」——該說讀不到", MAN),
        ("② 系統看到什麼", "領域 session 對名字的名單：工作包從事件資料庫來，讀不到 → S1 算對不到；remind 自己的名單從網頁來，讀得到 → S1 對得到", SYS),
        ("③ 程式怎麼判（第一輪）", "照上一張的改法，對不到的名字不填 → track 不做 → remind 拿到整句：S1 沒在追，「到第二站」只有在追的那一包才有 → 盯不了", PRO),
        ("④ 哪裡錯", "把兩種「對不到」當成一種（右邊的表）；第一百零一次 track S1 照實說「讀不到事件資料庫」，那才是答案", MAN)]):
    box(s, 0.4, 1.5 + k * 1.08, 6.15, 1.0, head, [say], color, size=9.5, tint=0.9)
q3 = lambda q: "、".join(f"{m} {cell(AN[m]['3']['new'].get(q))}" for m in ("26b", "e4b"))
fixed = "、".join(f"{m} {cell(AN[m]['3']['hole'])}" for m in ("26b", "e4b"))
first = cell([sum(r["ok"] for r in HO["runs"]), len(HO["runs"])])
rows = [["", "名單讀到了、上面沒有", "名單讀不到"],
        ["例子", "tb9（車的名單讀到了）；網頁連不到時的 tb1（工作包的名單讀到了、上面沒有 tb1）", "資料庫連不到時的 S1（工作包的名單讀不到）"],
        ["意思", "沒有就是答案：不是那一種", "不知道有沒有"],
        ["程式現在", "不填，track 不做，整句交給 remind 照實說「名單上沒有」「讀不到名單」", "照以前填，讓 track 自己去試、照實說讀不到"],
        ["量到（3 次）", f"Q4-19 {q3('RMF-Q4-19')}；Q4-20 {q3('RMF-Q4-20')}", f"Q4-12 第一輪 26b {first} → 改好 {fixed}"]]
table(s, 6.75, 1.5, 6.2, rows, [1.0, 2.6, 2.6], size=9.5, h_row=0.84)
box(s, 0.4, 5.92, 12.55, 0.9, "以後程式會（第一百零二次之二做好）", [
    "讀名單時記下讀到了哪幾種（網頁讀到 → 車、點；事件資料庫讀到 → 工作），分清楚「沒有這個」和「看不到有沒有」：看不到的那一種，讓要用它的那一步自己去試、照實說"], PRO, size=10, tint=0.88, line=PRO)
code(s, [("read", "記下讀到了哪幾種"), ("named", "填格子")])

# ---------------------------------------------------------------- 19～23. 六層各適合盯什麼（第一百零三次）
LY, WD = D["layers"], D["words"]
FLOW_, THINGS_ = LY["flow"], LY["things"]
PAGE = {}                                   # 寫在別張的「第幾張」最後核對（張數變了就停）


def md(x):
    """規劃書的字照原文：拿掉 markdown 的粗體與反引號。"""
    return re.sub(r"\*\*|`", "", x)


def page(key):
    PAGE[key] = len(prs.slides._sldIdLst)


section_mark("六層各適合盯什麼")
s = content("讀更多換個角度：同樣六層，改看「背景替你盯什麼」", sub="你這一次：「每一層適合看哪些部分…把功能對應上定期檢查跟追蹤…讓我後續發展讓AI agent可以當作觸發源，進行調度系統的操作，但是先以這方向發展穩定」")
page("big")
box(s, 0.4, 1.55, 6.05, 1.7, "規劃書第 15 節〈讀更多〉（第八十次）", [
    "照調度系統的六層列「人會問什麼、從哪裡讀」——是給人問的，不是給推來的事件",
    "推來的事件、內建的定期檢查只共用最後一層 F 的「要人處理的」"], DOC, size=11.5, tint=0.9)
arrow(s, 6.5, 2.4, 6.85, 2.4)
box(s, 6.9, 1.55, 6.05, 1.7, "規劃書第 16 節（第一百零三次寫，第一百零四次你同意）", [
    "同樣六層，每一層寫四件事：適合盯什麼 → 定期檢查、追蹤現在各管到哪 → 還不行的 → 之後可以接的操作（網頁上的按鈕）",
    f"順序的第 1 步 #197 做好了（第 {PAGE.get('w197', 27)}～{PAGE.get('w197', 27) + 2} 張）"], DOC, size=11.5, tint=0.9)
box(s, 0.4, 3.6, 3.0, 2.95, "調度系統的六層", [r[0] for r in LY["rows"]], SYS, size=11, tint=0.82)
for y in (4.28, 5.88):
    arrow(s, 3.45, y, 3.75, y)
    arrow(s, 6.85, y, 7.15, y)
box(s, 3.8, 3.6, 3.0, 1.36, "定期檢查（程式）", ["看一個狀態或條件：成立、解除才說；到你拿掉為止"], PRO, size=10.5)
box(s, 3.8, 5.19, 3.0, 1.36, "追蹤（程式）", ["跟著一件工作照流程卡走：你點的時機到了說；做完、出事、暫停、結束也說"], PRO, size=10.5)
box(s, 7.2, 3.6, 2.6, 2.95, "說一則＝觸發", ["現在做到這裡", "時機、條件到了沒由程式判，不叫 AI"], PRO, size=10.5)
arrow(s, 9.85, 5.08, 10.15, 5.08, dash=True)
box(s, 10.2, 3.6, 2.75, 2.95, "之後：接操作（兩路）", ["你按：程式準備好按鈕，你在網頁按（手動）", "交給 AI agent：照觸發那一刻的上下文調參數或門檻（自動，要開關）", "等觸發源穩了才做"],
    MAN, size=10.5, tint=0.93, dash=True)
note(s, 0.4, 6.62, 12.55, 0.3, "觸發由程式判（穩、查得到為什麼）；觸發之後可以交給 AI agent 照那一刻的上下文調參數或門檻——你第一百零四次說的自動那一路，要開關（第 25 張、待辦 #206）。", size=10, color=T.TEXT_1)
code(s, [("c_look", "定期檢查"), ("board_tick", "追蹤"), ("guard", "確認關卡")])


def layer_table(title, rows):
    s = content(title, sub="規劃書 16.3 照原文；第一欄的小字是調度系統裡是誰（第 15 節）；「S1」這種是調度系統「要人處理的」的編號（第 24 張）")
    head = [md(h) for h in LY["head"]]
    body = [[[(md(r[0]), {"bold": True, "size": 11})]] + [md(c) for c in r[1:]] for r in rows]
    tb = table(s, 0.4, 1.5, 12.55, [head] + body, [1.75, 2.0, 2.45, 1.85, 2.2, 2.3], size=10.5, h_row=0.42).table
    for i, r in enumerate(rows, 1):                                         # 第一欄底下另起一段小字：調度系統裡是誰
        style(tb.cell(i, 0).text_frame.add_paragraph().add_run(), 8.5, False, T.TEXT_2)
        tb.cell(i, 0).text_frame.paragraphs[-1].runs[0].text = LY["who"][r[0]]
    return s


s = layer_table("六層各適合盯什麼（1／2）：車、工作、站與交通管制", LY["rows"][:3])
page("table1")
note(s, 0.4, 6.55, 12.55, 0.35, "B 層是追蹤的主場；A、B 兩層的「要人處理的」由內建那一項每 5 秒看。", size=10, color=T.TEXT_1)
code(s, [("c_look", "內建那一項"), ("c_mine", "你加的"), ("board_tick", "追蹤")])
s = layer_table("六層各適合盯什麼（2／2）：排程、設定、要人處理的事", LY["rows"][3:])
note(s, 0.4, 6.55, 12.55, 0.35, "F 層最直接接到操作：每一件都帶著調度系統自己算的按鈕（第 24 張）；D 層要先讀排程（待辦 #42），E 層現在沒有盯。", size=10, color=T.TEXT_1)
code(s, [("c_look", "內建那一項"), ("c_event", "記了某一種事件")])

# ---------------------------------------------------------------- 22. 定期檢查提供什麼
s = content("定期檢查提供什麼：看一個狀態或條件", sub="讀法檔的 checks（內建那一項）與 check_add（你加的可以挑的）照原文列；人改讀法檔就多一種、少一種，程式不用改")
page("checks")
box(s, 0.4, 1.5, 4.25, 2.95, f"內建：「{BUILT['name']}」", [
    f"讀調度系統自己算好的清單（{BUILT['view']}），每 {BUILT['every']:g} 秒一次",
    f"{LY['situations']} 種狀況：車停滯、離線、失效、暫停派遣、工作包等處置、冷卻、做太久…",
    BUILT["say"],
    "每一件都帶著「網頁上可以按的」（第 24 張）"], PRO, size=10.5)
rows = [["你加的東西", "現況或某一欄變了", "低於多少", "太久沒動", "記了某一種事件"]]
for t in THINGS_:
    rows.append([t["thing"], "現況、" + "、".join(t["fields"]), "、".join(t["below"]) or "—", "可以（幾分鐘）" if t["still"] else "—", "、".join(t["events"]) or "—"])
table(s, 4.9, 1.5, 8.05, rows, [1.15, 2.6, 1.3, 1.35, 1.65], size=10.5, h_row=0.5)
note(s, 4.9, 3.62, 8.05, 0.8, "車沒有「太久沒動」：車停著不動，調度系統自己會判停滯、列在「要人處理的」（讀法檔 check_add 的說明）。「現況」是那一種東西的狀態欄位一起看，有一欄變了就算。", size=9.5)
for k, (head, say) in enumerate([
        ("怎麼設", ["用點的：那一頁「＋ 新增一項」、/check add", "用說的：一句話（/remind 或請 AI 幫你盯），程式列選項、對不出字才叫 AI 挑，你按「對」才存"]),
        ("什麼時候說", ["條件成立、解除才說；第一次看就已經成立也說", "讀不到（網頁連不到、清單還算不出來）照實說讀不到"]),
        ("什麼時候結束", ["不會自己結束，到你拿掉為止", f"每一項多久看一次照你設的（沒設是 {NUMS['every_default']:g} 秒）"])]):
    box(s, 0.4 + k * 4.2, 4.75, 3.95, 1.6, head, say, PRO, size=10.5, tint=0.93)
code(s, [("c_look", "內建的比"), ("c_mine", "你加的"), ("c_event", "事件"), ("c_asks", "用說的設")])

# ---------------------------------------------------------------- 23. 追蹤提供什麼
s = content("追蹤提供什麼：跟著一件工作走完", sub="照流程卡〈工作包〉（FLOWS.md，人照調度系統的文件寫）：事件一筆一筆對上步驟，前一步到了下一步才算；換車、重試、略過都認得")
page("tracking")
steps = FLOW_["steps"]
first = next(i for i, st in enumerate(steps) if st["repeat"])
last = max(i for i, st in enumerate(steps) if st["repeat"])
gap = 0.195
wid = (12.55 - (len(steps) - 1) * gap) / len(steps)                # 卡上幾步就分幾格（十步：一格約 1.08 英吋）
for i, st in enumerate(steps):
    x = 0.4 + i * (wid + gap)
    chip(s, x, 2.0, wid, 0.48, st["say"], PRO, 11)
    say = re.sub(r"（[^）]*）", "", st["meaning"]) if len(st["meaning"]) > 40 else st["meaning"]   # 太長的拿掉括號裡的例子（全文在流程卡）
    note(s, x, 2.55, wid, 1.0, say, size=8)
    if i:
        arrow(s, x - gap + 0.02, 2.24, x - 0.02, 2.24)
x1, x2 = 0.4 + first * (wid + gap), 0.4 + last * (wid + gap) + wid
seg(s, x1, 1.78, x2, 1.78, color=PRO)
seg(s, x1, 1.78, x1, 1.92, color=PRO)
seg(s, x2, 1.78, x2, 1.92, color=PRO)
note(s, x1, 1.48, x2 - x1, 0.28, f"每一{FLOW_['round']}重複（一{FLOW_['round']}一個工作項）", size=9.5, color=PRO, align=PP_ALIGN.CENTER, bold=True)
for k, (head, say, color) in enumerate([
        ("你點的時機（提醒）", [f"每一{FLOW_['round']}的" + "、".join(FLOW_["remind"]), "用點的或用說的設（「S1 到第 2 站叫我」）", "到了說一則：附車在哪、你說的那一句"], PRO),
        ("不用設也會說", [f"{steps[-1]['say']}、出事（串得上這一包的錯誤、警告）", "暫停：" + "、".join(FLOW_["pauses"]), "結束：" + "、".join(FLOW_["ends"])], PRO),
        (f"一{FLOW_['round']}的結束", ["、".join(FLOW_["round_ends"]) + "也算這一站結束", "同一站換車、重試、重送：算同一站重來"], PRO),
        ("什麼時候結束", ["那件工作結束，追蹤就結束", "資料庫重建、harness 重開都接著追"], PRO)]):
    box(s, 0.4 + k * 3.15, 3.75, 2.95, 2.95, head, say, color, size=10.5, tint=0.93)
code(s, [("board_tick", "每秒對流程卡"), ("remind", "到了說"), ("narrow", "用說的設：程式先對字"), ("ask", "用說的設")])

# ---------------------------------------------------------------- 24. 接操作的橋
section_mark("接下來")
s = content("之後接上操作的橋：「要人處理的」每一種，網頁上可以按什麼",
            sub=f"規劃書 16.4 照原文；調度系統自己算的（interruptions.py：{LY['situations']} 種狀況、{LY['actions']} 個按鈕，只用 git 讀；誰能按、在哪裡按由網頁決定）")
page("bridge")
table(s, 0.4, 1.5, 8.65, [[md(h) for h in LY["acts_head"]]] + [[md(c) for c in r] for r in LY["acts"]], [2.35, 0.85, 5.45], size=10, h_row=0.37)
box(s, 9.3, 1.5, 3.65, 2.55, "為什麼從這裡接", [
    f"定期檢查內建那一項本來就每 {BUILT['every']:g} 秒讀這張清單：觸發已經有了",
    "每一件帶的按鈕是調度系統自己算的：程式照它準備動作，不自己想要按什麼",
    "換一個系統，就讀那個系統的"], PRO, size=10.5)
box(s, 9.3, 4.25, 3.65, 2.45, "要注意", [
    "沒有按鈕的（定位不到、地圖不同、停車告警）要人到現場，或調度系統自己處理",
    "admin 才能按的（名冊、開關、參數）留給人",
    "現在調度系統只讀、不寫：要接之前你先定"], MAN, size=10.5, tint=0.93)
code(s, [("c_look", "內建那一項讀這張清單"), ("guard", "確認關卡")])

# ---------------------------------------------------------------- 25. 之後接上操作：三種讓你挑
s = content("之後接上操作：觸發之後怎麼處理，三種讓你挑", sub="你第一百零四次：「AI agent借助當時觸發當下的上下文，對調度系統的參數或是門檻，實際的介入…甚至有一個選項可以是交給AI agent…我講的是自動的，需要開關」")
page("ops")
box(s, 0.4, 1.6, 2.55, 3.05, "觸發（程式判）", ["定期檢查的條件到了", "追蹤的時機到了", "到了沒由程式判、不叫 AI（這一次做的就是讓它更準）"], PRO, size=10.5, tint=0.88)
for k, (head, say, color, dash) in enumerate([
        ("① 只說一則（現在）", "對話裡說一則：哪一個、幾點、你說的那一句；人自己去按", PRO, False),
        ("② 你按（手動，網頁上給你操作）", "程式準備好動作（哪一台、哪個按鈕，照調度系統自己算的，第 24 張）→ 你在網頁按同意 → 程式呼叫調度系統自己的 API（網頁按鈕呼叫的那幾支）", MAN, True),
        ("③ 交給 AI agent（自動，要開關；待辦 #206）", "AI 照觸發那一刻的上下文（那一則、相關的現況與紀錄、手冊）調調度系統的參數或門檻；只在允許的範圍、每一次記下做了什麼與為什麼、能還原；開關關著就退回 ②", MAN, True)]):
    y = 1.6 + k * 1.05
    arrow(s, 3.0, y + 0.45, 3.3, y + 0.45)
    box(s, 3.35, y, 9.6, 0.95, head, [say], color, size=10, tint=0.88 if color == PRO else 0.92, dash=dash)
note(s, 0.4, 4.78, 12.55, 0.3, "順序：觸發源穩了先做 ②，② 穩了再做 ③；調度系統現在只讀、不寫，②、③ 都要你先定（規劃書 16.5 第 5 步、第 8 節）。每一個觸發可以各挑一種。", size=10, color=T.TEXT_1)
text(s, 0.4, 5.15, 12.55, 1.7, [[("業界也是這樣", {"size": 11.5, "bold": True})],
                                [("Home Assistant（R187）：自動化＝觸發 →（可以沒有的）條件 → 動作", {"size": 10.5})],
                                [("New Relic（R188）：要人核准時流程停下來等，沒人按走逾時的那一條——② 也要想好沒人按怎麼辦", {"size": 10.5})],
                                [("Elastic（R189）：新的流程先每一步都問人，信得過了才全自動——③ 就是信得過之後的那一段", {"size": 10.5})],
                                [("OTTO（R190）：AMR 現場本來就是訊號、排程到了就派工；我們的觸發來源是定期檢查與追蹤", {"size": 10.5})]],
     fill=SYS, tint=0.9, after=2, name="業界")
code(s, [("guard", "確認關卡"), ("c_look", "條件"), ("board_tick", "時機")])

# ---------------------------------------------------------------- 26. 順序：先把觸發源做穩
s = content("先把觸發源做穩，再接操作（順序）", sub="規劃書 16.5 照原文；你這一次「先以這方向發展穩定」：一步穩了才做下一步，每一步規則先寫、用調度系統自己的模擬車量")
page("order")
gap, x = 0.225, 0.4
for k, ((no, head, subs), wid) in enumerate(zip(LY["order"], widths([[h] + b for _, h, b in LY["order"]], 12.55 - gap * (len(LY["order"]) - 1), 1.4, 4.8, 8.5))):
    pin(s, x + 0.2, 1.72, no)                   # 編號照規劃書寫的（2b 是第一百零七次加的那一條）；第一百一十一次多了 2b 一欄：字 10 → 8.5、照估的行數分寬、最窄 2.0 → 1.4 才放得下
    box(s, x, 1.95, wid, 4.8, head, subs, MAN if k == len(LY["order"]) - 1 else PRO, size=8.5, tint=0.93, dash=k == len(LY["order"]) - 1)
    if k:
        arrow(s, x - gap + 0.03, 4.3, x - 0.03, 4.3)
    x += wid + gap
code(s, [("c_asks", "#197 改的地方"), ("c_look", "定期檢查")])

# ---------------------------------------------------------------- 27. #197 做好了（改了之後程式怎麼判）
s = content("#197 做好了：人說的，程式先對到選項（改了之後程式怎麼判）", sub="照改了之後的程式在 watch_ask 那個世界問（錄好的車斷線那一段重播），不叫 AI；草案照第一百零三次做，做的時候多了第四條")
page("w197")
rows = [["哪一種", "你說的", "應該是", "程式怎麼判", "列的候選裡"]]
fills = {}
for i, w in enumerate(WD, 1):
    inside = (f"對的：{'有' if w['has_good'] else '沒有'}" if w["want"] != "盯不了" else f"錯的「{w['bad']}」：{'有' if w['has_bad'] else '沒有'}")
    bad_now = (w["want"] != "盯不了" and not w["has_good"]) or w["has_bad"] or w["now"].startswith("程式說") or (w["want_by"] == "程式" and w["by"] != "程式") \
        or (w["want"] == "盯不了" and w["now"].startswith("程式自己挑了"))
    rows.append([w["kind"], w["said"], w["want"] + ("（程式挑）" if w["want_by"] else ""), w["now"], inside])
    if bad_now:
        fills[(i, 3)] = fills[(i, 4)] = (MAN, 0.8)
table(s, 0.4, 1.45, 12.55, rows, [1.45, 3.75, 2.55, 3.15, 1.65], size=9.5, h_row=0.36, fills=fills)
for k, (head, say) in enumerate([
        ("名字的開頭一段", "到空白、符號或中英文交界（至少兩個字、不只數字）也算說了那個名字；對到兩個以上都列、程式不猜；定期檢查、追蹤、對不到名字的檢查用同一條"),
        ("中文數字", "只在「第」後面、單位前面、比大小的字旁邊換成阿拉伯數字；只拿來對字，原話不改；「十分」「三分之一」不算分鐘"),
        ("單位與方向", "比大小要說到那一欄（名字，或讀法檔寫的單位：電量的 %）；「超過」不給「低於」；min、h、s 認得，「10min」不是名字"),
        ("數字要用上（做的時候多的）", "程式自己挑之前，句子裡的數字都要用上；交給 AI 時，沒用上的照實附在清單後面（「人說的數字 90，上面列的每一行都沒有用到」）")]):
    box(s, 0.4 + k * 3.15, 5.2, 2.98, 1.38, head, [say], PRO, size=9.5, tint=0.93)
note(s, 0.4, 6.64, 12.55, 0.3, "紅底＝還不對（該程式挑的交給了 AI、對的不在候選裡、錯的在候選裡、盯不了的程式自己挑了）；交給 AI 的那幾句，真的模型挑得怎樣在下一張。", size=9.5, color=T.TEXT_1)
code(s, [("said", "名字怎麼算說到"), ("numbers", "句子裡的數字"), ("fill", "填哪一個數字"), ("unused", "數字要用上"), ("lost", "對不到的名字")], y=7.0)

# ---------------------------------------------------------------- 28. #197 真的模型量到多少
s = content("#197 真的模型量到多少（兩個模型各 3 次，每次換無關的字）",
            sub="量法在做之前寫好（框架討論紀錄第一百零三次）；量的時候抓到一個洞（#28，下一張），補了之後再量一次——這一張是補了之後的")
page("w197r")
NEW_N = [n for n in sorted(map(int, W104_26["per"])) if n not in OLD_N]
F26, F4 = D["watch_first104"]["26b"], D["watch_first104"]["e4b"]


def who(n):
    """那一句誰挑的：程式自己挑（每一次都是）或交給 AI；兩個模型不一樣就都寫。"""
    return "／".join(dict.fromkeys("程式" if w["per"][str(n)][2] == w["per"][str(n)][1] else "AI" for w in (W104_26, W104_4)))


def passed(w, n):
    ok, tot, _ = w["per"][str(n)]
    return ok == tot if W104_26["lines"][str(n)]["by"] else ok * 3 >= tot * 2      # 程式挑的要全對；交給 AI 的每個模型至少 2／3


rows, fills = [["#", "你說的", "應該是", "誰挑", "26b", "e4b"]], {}
for i, n in enumerate(NEW_N, 1):
    ln = W104_26["lines"][str(n)]
    rows.append([str(n), ln["said"], re.sub(r"（[^（）]*）$", "", ln["want"]), who(n)] + ["{}／{}".format(*w["per"][str(n)][:2]) for w in (W104_26, W104_4)])
    fills.update({(i, j): (MAN, 0.8) for j, w in ((4, W104_26), (5, W104_4)) if not passed(w, n)})
table(s, 0.4, 1.45, 7.6, rows, [0.4, 2.95, 2.6, 0.55, 0.55, 0.55], size=9.5, h_row=0.4, fills=fills)
note(s, 0.4, 6.3, 7.6, 0.55, "誰挑：程式＝程式自己挑（不叫 AI）；AI＝交給 AI 從程式列的幾行裡挑。紅底＝沒達到（程式挑的要 3／3，交給 AI 的每個模型至少 2／3）。"
     "「應該是」最後括號裡那一欄包含什麼沒列。", size=9.5, color=T.TEXT_1)
NEW_OK = all(passed(w, n) for n in NEW_N for w in (W104_26, W104_4))
BG_NOW, BG_PREV = ({m: frac(src[m]) for m in R104} for src in ({m: R104[m]["bg"] for m in R104}, {m: D["anchors"][m]["3"]["bg"] for m in R104}))
DROP = {m: re.findall(r"RMF-Q\d+-\d+", R104[m]["anchors"]["held"][2]) for m in R104}      # 守住的掉了哪幾題
ANCH_OK = all(q in SAME_TEXT for qs in DROP.values() for q in qs)


def held_text(m):
    """錨點那一格：守住的（掉了哪幾題、幾次；原句拿掉）、在練的。"""
    h, d_ = R104[m]["anchors"]["held"], R104[m]["anchors"]["doing"]
    return f"{m} 守住的 {h[0]}／{h[1]}" + (f"（掉了 {re.sub(r'「[^」]*」', ' ', h[2])}）" if h[2] else "") + f"、在練的 {d_[0]}／{d_[1]}"


RULES = [
        ("1", f"新的 {len(NEW_N)} 句：程式挑的 3／3、AI 挑的至少 2／3", "表上紅底的沒達到" if not NEW_OK else "兩個模型都達到", NEW_OK),
        ("2", "舊的 21 句不能變差", f"26b {part(W104_26)}、e4b {part(W104_4)}（上一輪 r101b：26b {part(WA26)}、e4b {part(WA4)}" + (f"，e4b 錯的 #{'、#'.join(str(n) for n in OLD_WRONG4)} 這一次對了" if OLD_WRONG4 and not W104_4["wrong"] else "") + "）",
         all(sum(w["kinds"][k][0] for k in KINDS_) >= sum(a["kinds"][k][0] for k in KINDS_) for w, a in ((W104_26, WA26), (W104_4, WA4)))),
        ("3", "remind_ask 舊的不能變差", f"26b {frac(D['remind_104']['26b'])}、e4b {frac(D['remind_104']['e4b'])}；{REMIND_NOTE}", all(r["ok"] == r["total"] for r in D["remind_104"].values())),
        ("4", "背景的 6 個情境", "、".join(f"{m} {BG_NOW[m]}" for m in R104) + ("（跟上一輪一樣）" if BG_NOW == BG_PREV else "（上一輪 " + "、".join(f"{m} {BG_PREV[m]}" for m in R104) + "）"),
         all(R104[m]["bg"]["ok"] >= D["anchors"][m]["3"]["bg"]["ok"] for m in R104)),
        ("5", "錨點：守住的一題都不能掉", "；".join(held_text(m) for m in R104) + ("；掉的新舊程式送出去的字一字不差（事先寫好的例外）" if ANCH_OK and any(DROP.values()) else ""), ANCH_OK),
        ("6", "叫不到模型時程式對到的照樣對", f"對的 {NO_MODEL[0]} → {NO_MODEL[1]}；程式對得到卻叫 AI {NO_MODEL[2]} → {NO_MODEL[3]} 次", NO_MODEL[3] == 0)]
for k, (no, rule, got, ok) in enumerate(RULES):
    y = 1.45 + k * 0.9
    chip(s, 8.25, y + 0.04, 0.42, 0.42, no, PRO if ok else MAN, 11)
    text(s, 8.75, y, 4.2, 0.86, [[(("✓ " if ok else "✗ ") + rule, {"size": 10, "bold": True, "color": T.TEXT_1 if ok else MAN})], [(got, {"size": 9.5})]], margin=0.03, name=f"量法 {no}")
code(s, [("fill", "填哪一個數字"), ("unused", "數字要用上")], y=7.0)

# ---------------------------------------------------------------- 29. 量的時候抓到的洞（#28）
H_OLD, H_NEW = F26["lines"]["28"], W104_26["lines"]["28"]
SEEN28, SENT = F26["saw"]["28"], D["sent104"]
assert SEEN28 == W104_26["saw"]["28"], "#28 兩次 AI 看到的清單不一樣了：改這一張"
s = content(f"量的時候抓到的洞：「{H_NEW['said']}」",
            sub="第一次真的模型量，兩個模型都 0／3：程式知道的事實沒有交給 AI。補法是同一條「數字要用上」，沒有替這一句或電量另外寫規則")
page("w197hole")
BAD28 = next(w["bad"] for w in WD if w["said"] == H_NEW["said"])
for row, (label, top, told_, got, ok) in enumerate([
        ("第一次：程式知道句子裡的數字沒有一行用到，卻只交了清單", 1.45, [H_OLD["told"] or "只有上面那一份清單"],
         [f"✗ 挑了「{SEEN28[0]}」：電量一變就叫你", f"26b {F26['per']['28'][0]}／3、e4b {F4['per']['28'][0]}／3", f"理由：「{H_OLD['reason']}」"], False),
        ("補了之後：交給 AI 時，沒用上的數字照實附上（只說事實，不替 AI 判）", 3.6, ["上面那一份清單，後面多一行程式附上的：", f"「{H_NEW['told']}」"],
         ["✓ 沒有一行對 → 程式照實說盯不了、列可以盯的", f"26b {W104_26['per']['28'][0]}／3、e4b {W104_4['per']['28'][0]}／3", f"理由：「{H_NEW['reason']}」"], True)]):
    note(s, 0.4, top, 12.55, 0.3, label, size=11, color=T.TEXT_1 if ok else MAN, bold=True)
    x = 0.4
    for k, (head, body, color, wid) in enumerate([
            ("你說", [f"「{H_NEW['said']}」"], MAN, 2.1),
            ("程式列的清單", [f"{j}. {t}" for j, t in enumerate(SEEN28, 1)] + [f"方向相反的「{BAD28}」先拿掉了，剩這一行；句子裡的數字沒有一行用到 → 程式不自己挑"], PRO, 3.1),
            ("交給 AI 的", told_, PRO, 3.2),
            ("AI 挑的", got, AI, 3.55)]):
        box(s, x, top + 0.35, wid, 1.7, head, body, color, size=10, tint=0.93 if ok or k < 3 else 0.88)
        if k:
            arrow(s, x - 0.2 + 0.03, top + 1.2, x - 0.03, top + 1.2)
        x += wid + 0.2
text(s, 0.4, 5.8, 12.55, 1.1, [
    [("以後程式會：句子裡讀到的數字都要用上——一條規則、兩個地方用", {"size": 11.5, "bold": True})],
    [("程式自己挑之前先對：有沒用上的就不自己挑（第一次是假的模型逐句跑時抓到的：只剩一行，程式就自己挑了）；交給 AI 時，沒用上的照實附在清單後面。", {"size": 10})],
    [(f"只有真的有沒用上的數字才附：兩次都交給 AI 的 {SENT['26b']['both']} 句裡，送出去的字不一樣的只有 " + "、".join(f"#{n}" for n in SENT["26b"]["differ"])
      + f"（差的就是附上的那一行，system {'一字不差' if SENT['26b']['system_same'] else '也不一樣'}），其他 {SENT['26b']['same']} 句一字不改（e4b 一樣：{SENT['e4b']['same']}／{SENT['e4b']['both']}）。", {"size": 10})]],
    fill=SAVE, tint=0.92, after=2, name="以後")
code(s, [("unused", "數字要用上"), ("pick", "交給 AI 時附上"), ("fill", "候選記下用了哪一個數字")], y=7.0)

# ---------------------------------------------------------------- 30～32. 規則在哪裡（第一百零五次）
section_mark("規則在哪裡")
s = content("規則在哪裡（1／3）：不是都在檢索——一句話經過的五站",
            sub="你這一次：「目前都是改檢索部分的程式去解決這些問題的嗎？…我想清楚知道有哪些，在哪裡做的」——規則照它在做什麼，放在不同的模組；顏色是誰做的")
page("rules")


def who_says(tag, say):
    """一行：誰做的（程式／AI／你，照顏色）＋做什麼。"""
    return [(tag + "：", {"size": 10, "bold": True, "color": {"程式": PRO, "AI": AI, "你": MAN}[tag]}), (say, {"size": 10})]


STOPS = [("① 主 session：第一關", [who_says("程式", "先查句子裡的名字在名單上是什麼（tb1 是車）"), who_says("AI", "從領域的清單挑交給誰")]),
         ("② 領域 session：手冊", [who_says("AI", "挑手冊的一節〈條件成立時叫我〉"), who_says("程式", "那一節拿整句話：不在前面替它猜，整句交給 remind")]),
         ("③ 背景監看：列、篩、挑", [who_says("程式", "兩邊一起列 → 只列說到的 → 名字、數字對到選項 → 剩一個、數字都用上就自己挑"), who_says("AI", "程式對不出來，才從清單挑一個")]),
         ("④ 你：按「對」", [who_says("你", "按了才開始盯"), who_says("程式", "沒按就在回覆後面補一句（AI 常說已經設好）")]),
         ("⑤ 背景監看：每次讀、到了說", [who_says("程式", "定期檢查跟上一次比，成立、解除才說；追蹤照流程卡走，到了說")])]
gap, wid = 0.2, (12.55 - 0.2 * 4) / 5
for k, (head, body) in enumerate(STOPS):
    x = 0.4 + k * (wid + gap)
    box(s, x, 1.5, wid, 2.05, head, body, MAN if k == 3 else PRO, size=10, tint=0.93)
    if k:
        arrow(s, x - gap + 0.03, 2.5, x - 0.03, 2.5)
    if k in (0, 2, 4):                                          # 檢索的讀法這三站用
        arrow(s, x + wid / 2, 3.98, x + wid / 2, 3.58, color=PRO, dash=True)
box(s, 0.4, 4.0, 12.55, 0.98, "檢索（像機器人的感知）：每一站都要用的讀法，放一份——① 第一關認名字、③ 用說的設、⑤ 追蹤用同一份，不各寫各的（第一百零四次搬到這裡）", [
    [("人怎麼說話：", {"size": 10, "bold": True}), ("名字的開頭一段、中文數字、單位與超過／低於、「10min」是多久不是名字", {"size": 10}),
     ("　　系統現在有什麼：", {"size": 10, "bold": True}), ("名單（車、點、工作）、流程卡怎麼走", {"size": 10})]], PRO, size=10, tint=0.82)
box(s, 0.4, 5.15, 4.8, 1.73, "內容（人改；換一個系統就換）", [
    "讀法檔：有哪幾欄、單位（%）、代碼的意思、可以盯的",
    "流程卡：追蹤的步驟、可以提醒的時機",
    "手冊：哪一節、那一節拿整句話",
    "給 AI 的字：prompts/harness/hear.md"], DOC, size=10, tint=0.88)
text(s, 5.4, 5.15, 7.55, 1.73, [
    [("所以：不是都改檢索", {"size": 12, "bold": True})],
    [("檢索放「人怎麼說話、系統現在有什麼」這種每一站都要用的；「這一句要盯的是哪一個」放背景監看；「照手冊哪一節」放領域 session；每個系統不一樣的放內容。", {"size": 10.5})],
    [("AI 只在 ①②③ 出手，每一次都是從程式列的清單挑；挑錯了也要你按「對」才算。依序過的規則在下一張，每次讀的規則、最近四輪改在哪在第 32 張。", {"size": 10.5})]],
    fill=MAN, tint=0.92, after=2, name="所以")
code(s, [("gate_look", "先查名字"), ("said", "名字怎麼算說到"), ("numbers", "數字怎麼讀"), ("ask", "用說的設"), ("c_look", "每次讀")], y=7.0)

s = content("規則在哪裡（2／3）：用說的設一個提醒，程式依序過的規則",
            sub="照程式真的走的順序；全部是程式、不叫 AI，只有第 11 條在程式對不出來時交給 AI；藍底＝放在檢索的（大家共用的讀法），其他照它在做什麼放")
page("rules_list")
RULES_SET = [
    ("AI 看到這一句之前，程式先查名字在名單上是什麼", "「tb1」是車，AI 不用猜", "檢索", ("gate_look",), "12-22 先查再挑"),
    ("那一節拿整句話：程式不替它猜；名單上沒有的名字不硬填", "「電量低於 15」被判手冊沒有；amr_07 填成工作包", "領域 session", ("accept", "named"), "#201、#202"),
    ("追蹤的時機（在追的每一包）和定期檢查的條件一起列", "說一句就能設，不用先分是哪一種", "背景監看", ("ask",), "#194"),
    ("句子說到的那幾種東西，才列它的條件", "說 tb1 只列車的，不列工作包、站", "背景監看", ("c_asks",), "#195"),
    ("名字：整個或開頭一段（至少兩個字、不只數字）；對到兩個都列", "「評測」對到「評測 offline：兩站」", "檢索", ("said",), "#197"),
    ("數字：中文數字只在三種地方換（第、單位前、比大小旁）；單位；超過或低於", "「低於三十」是 30；「10min」是多久", "檢索", ("numbers", "quantity"), "#197"),
    ("低於多少：要說到那一欄（名字或單位）、單位要對、方向相反的不拿", "「0.5 公尺」不配電量；「超過 90」不給「低於」", "背景監看", ("fill",), "#197"),
    ("說了名單上沒有的名字：照實說名單上沒有，不換成全部", "「amr_07 電量低於 30」不變成全部的車", "背景監看", ("lost",), "#196"),
    ("說的是整包走完：本來就會說，不另外設", "「整包做完叫我」不拿某一站的「做完」湊", "背景監看", ("whole",), "#134"),
    ("只認按鈕上的字（時機、條件的名字與欄位、變成的值）；說到的每一段都要對得上", "「第二站做完」只剩第 2 站的「做完」；「tb1 離線」只剩它", "背景監看", ("narrow",), "12-18、#205"),
    ("剩一個、數字都用上 → 程式挑；不然 AI 從清單挑，附上沒用上的數字", "「超過 90」不再被挑成「電量變了」", "背景監看", ("unused", "pick"), "#197、#28"),
    ("缺數字照實問；沒說哪一個，名單上每一個列成按鈕；盯不了，列可以盯的", "「tb1 電量太低」→ 問低於多少", "背景監看", ("c_each", "menu_"), "#194"),
    ("給你看一次，按「對」才開始盯；沒按，程式在回覆後面補一句", "AI 常說「已經設好」", "背景監看", ("unpressed",), "#111")]


def refs(keys):
    """幾個程式位置寫短一點：同一支檔案的行號接在一起（handbook.py:170、208）。"""
    out = {}
    for k in keys:
        name, line = ref(k).rsplit(":", 1)
        out.setdefault(name, []).append(line)
    return "、".join(f"{name}:{'、'.join(lines)}" for name, lines in out.items())


rows, fills = [["#", "規則（白話）", "擋掉的例子", "在哪裡（模組・程式在哪）", "哪一次"]], {}
for i, (rule, eg, mod, keys, when) in enumerate(RULES_SET, 1):
    rows.append([str(i), rule, eg, f"{mod}・{refs(keys)}", when])
    if mod == "檢索":
        fills.update({(i, j): (PRO, 0.8) for j in range(5)})
table(s, 0.4, 1.45, 12.55, rows, [0.3, 4.75, 3.45, 2.85, 1.2], size=9, h_row=0.36, fills=fills)
n_look = sum(m == "檢索" for _, _, m, _, _ in RULES_SET)
note(s, 0.4, 6.66, 12.55, 0.26, f"{len(RULES_SET)} 條裡放在檢索的 {n_look} 條（每一站都要用的讀法）；給 AI 的字在 prompts/harness/hear.md，給它看的清單每一行都是程式寫的。", size=9.5, color=T.TEXT_1)
code(s, [("ask", "用說的設從這裡開始"), ("c_asks", "定期檢查列候選"), ("narrow", "追蹤對字")], y=7.0)

s = content("規則在哪裡（3／3）：設好之後每次讀的規則；最近四輪改在哪",
            sub="左邊：設好之後的每一次讀都是程式，不叫 AI；右邊：照 git 算每一輪改的程式與內容落在哪個模組（評測與文件不算）")
page("rules_read")
READ_SET = [("定期檢查", "跟上一次比：多了＝新的一件、少了＝解除；第一次只記下來", "c_look"),
            ("定期檢查", "讀不到不當成「都解除了」；開關關著照讀不說，打開時說一次關著的時候有幾件", "c_tick"),
            ("定期檢查", "低於多少、變成某個值：成立、不成立了才說；第一次看就成立也說（同一段）", "hold"),
            ("定期檢查", "太久沒動：同一步只說一次；「要人處理的」清單上已經有它的不另外說", "c_mine"),
            ("定期檢查", "記了某一種事件：從現在最後一號開始讀；資料庫換了說一次", "c_event"),
            ("定期檢查", "看什麼、多久一次、哪一種等級不說：寫在讀法檔的 checks 一節（內容）", "items_from"),
            ("追蹤", "照流程卡一步一步走（檢索的走法，跟問「走到哪」同一份）", "walker"),
            ("追蹤", "資料庫重建或還原過：說一次、接著讀，進度不倒退", "moved"),
            ("追蹤", "提醒的那一步第一次出現說一次；結束了還沒到說「沒等到」、停在哪", "reminded"),
            ("追蹤", "走完、出事、結束本來就會說，不用設", "always")]
table(s, 0.4, 1.45, 7.45, [["哪一支", "每次讀的規則", "程式在哪"]] + [[a, b, ref(k)] for a, b, k in READ_SET], [0.95, 5.05, 1.45], size=9.5, h_row=0.42)
RD = D["rounds"]
MODS = ["背景監看", "檢索", "領域 session", "內容（人改）"]
rows = [["這一輪", "背景監看", "檢索", "領域 session", "內容", "其他"]]
for r in RD:
    rest = "、".join(f"{k} {v}" for k, v in r["parts"].items() if k not in MODS)
    rows.append([[(r["label"], {"bold": True}), ("\n" + r["what"], {"size": 8})]] + [str(r["parts"].get(m, "")) or "—" for m in MODS] + [rest or "—"])
table(s, 8.05, 1.45, 4.9, rows, [1.6, 0.7, 0.55, 0.7, 0.55, 0.8], size=9, h_row=0.62)
hits = {m: sum(1 for r in RD if r["parts"].get(m)) for m in MODS}
box(s, 8.05, 4.75, 4.9, 1.95, "讀這張表", [
    f"背景監看 {len(RD)} 輪都有改，改最多；檢索 {hits['檢索']} 輪有改——第一百零四次把四個地方都要用的讀法搬過去（之前各寫各的）。",
    f"領域 session {hits['領域 session']} 輪（整句交給 remind 的那一節不猜）；內容 {hits['內容（人改）']} 輪都有改（讀法檔、手冊、技能說明、給 AI 的字）。",
    "改了幾行只是大小；同一件事要改哪一層，照「它在做什麼」決定。"], MAN, size=9.5, tint=0.92)
code(s, [("c_look", "內建那一項怎麼比"), ("c_mine", "你加的"), ("c_event", "事件"), ("moved", "資料庫換了"), ("reminded", "提醒")], y=7.0)

# ---------------------------------------------------------------- 33. 程式對字、AI 判斷意思（#205 做好，第一百零六次）
TW = D["two"]
A_, B_ = TW["sentences"]
assert A_["by"] == "程式" and len(A_["left"]) == 1 and B_["by"] == "AI" and not B_["left"], "兩句走的路跟這一張寫的不一樣了：改這一張"
TRY = {m: TW["ai"][m]["tries"] for m in ("26b", "e4b")}
OLD_LINES = {"tb1": 5, "全部": 9}     # 改之前的程式（6e26c3b）同一種句子 AI 看到幾行：只說了 tb1、沒說哪一台（兩版逐句比對送給 AI 的字；框架討論紀錄第一百零六次）
R6 = D["r106"]


def split(lines):
    """程式列的每一行 → (在追的工作的時機幾個, 條件幾個)。"""
    conds = sum(x.startswith("條件：") for x in lines)
    return len(lines) - conds, conds


def tot(m, which, part="long"):
    """2.289 新舊各 6 次：那個模型、舊的或新的程式，幾句合起來對幾次。"""
    got = R6["cmp"][m][part][which]
    return f"{sum(v[0] for v in got.values())}／{sum(v[1] for v in got.values())}"


s = content("程式先對字，對不到才交給 AI 判斷意思",
            sub=f"一句話怎麼變成要盯的那一個（#205 做好之後兩句真的走一次）；AI 挑的照 evals/results/{TW['ai']['26b']['folder']} 與 e4b 那一份")
page("two")
box(s, 0.4, 1.45, 4.3, 1.22, "讀法檔（人寫的；換一個系統就換）", [
    [("這次只多一行 becomes", {"size": 9.5, "bold": True}), (f"（{ref('becomes_line')}，check_add 的車）：在線、在做什麼、暫停派遣中、失效判斷可以選「變成」", {"size": 9.5})],
    f"值照那幾欄本來寫的代碼（{ref('online_codes')}：在線 true＝在線、false＝離線）；暫停派遣中是是非題"], DOC, size=9.5, tint=0.88)
arrow(s, 4.73, 2.06, 4.92, 2.06)
box(s, 4.95, 1.45, 3.9, 1.22, "程式把每一個值寫成一行候選", [
    "「tb1 的在線變成「離線」」「tb1 的在做什麼變成「停滯」」「全部的車變成「暫停派遣中」」……",
    "按鈕上的字＝欄位的名字＋值的說法（在線、離線；暫停派遣中）",
    [("AI 看不到讀法檔，只看得到這些行", {"size": 9.5, "bold": True})]], PRO, size=9.5, tint=0.9)
arrow(s, 8.88, 2.06, 9.07, 2.06)
box(s, 9.1, 1.45, 3.85, 1.22, "同一份清單用兩次", [
    [("① 程式先對字：", {"size": 9.5, "bold": True, "color": PRO}), ("你說的話裡有沒有按鈕上的字——在 AI 之前，不叫 AI", {"size": 9.5})],
    [("② 對不出來才給 AI 看：", {"size": 9.5, "bold": True, "color": AI}), ("判斷意思，只能挑其中一行或說「沒有」", {"size": 9.5})]], MAN, size=9.5, tint=0.93)
LANE_W = [2.15, 3.05, 3.3, 3.45]


def lane(y, label, color, cells):
    """一句話走的一排：上面一行說是哪一種，下面四格（你說 → 列 → 對字 → 誰挑），格子的顏色＝誰做的。"""
    note(s, 0.4, y, 12.55, 0.28, label, size=10.5, color=color, bold=True)
    x = 0.4
    for k, (head, body, c) in enumerate(cells):
        box(s, x, y + 0.3, LANE_W[k], 1.32, head, body, c, size=9.5, tint=0.88 if c == AI else 0.92)
        if k:
            arrow(s, x - 0.2 + 0.03, y + 0.96, x - 0.03, y + 0.96)
        x += LANE_W[k] + 0.2


ta, ca = split(A_["lines"])
tb, cb = split(B_["lines"])
lane(2.8, "說到按鈕上的字：程式自己挑，AI 沒出場", PRO, [
    ("你說", [f"「{A_['said']}」"], MAN),
    ("① 程式列候選", [f"名字先查：tb1 是車。在追的工作 {ta} 個時機＋tb1 的 {ca} 個條件，共 {len(A_['lines'])} 行"], PRO),
    ("② 程式對字", [f"對到「{'」「'.join(A_['found'])}」→ 只剩 1 行：{A_['left'][0].removeprefix('條件：')}", "句子裡沒有沒用上的數字"], PRO),
    ("③ 程式自己挑", [f"卡片：「{A_['pick']}」", f"{A_['say']}；你按「對」才開始盯"], PRO)])
lane(4.52, "說法不一樣：程式對不到，交給 AI 判斷意思", AI, [
    ("你說", [f"「{B_['said']}」"], MAN),
    ("① 程式列候選", [f"沒說哪一台：在追的工作 {tb} 個時機＋全部的車 {cb} 個條件，共 {len(B_['lines'])} 行"], PRO),
    ("② 程式對字", ["按鈕上寫「暫停派遣中」，你說的是「被暫停派遣」——不是同一串字，一行都沒剩（程式不猜意思）", f"→ {len(B_['lines'])} 行全部交給 AI"], PRO),
    ("③ AI 判斷意思", [f"挑了「{TRY['26b'][0]['pick']}」", f"理由：「{TRY['26b'][0]['reason']}」",
                     "、".join(f"{m} {sum(x['ok'] for x in TRY[m])}／{len(TRY[m])}" for m in TRY) + "；你按「對」才開始盯"], AI)])
text(s, 0.4, 6.22, 12.55, 0.7, [
    [("要知道的取捨：", {"size": 10, "bold": True}),
     (f"為了讓下面那種說法 AI 看得懂，說到車就把「變成」的每一個值都列——只說了 tb1 時 AI 看到的從 {OLD_LINES['tb1']} 行變 {len(W26['saw']['6'])} 行、沒說哪一台從 {OLD_LINES['全部']} 行變 {len(B_['lines'])} 行。", {"size": 10})],
    [("量了：", {"size": 10, "bold": True}),
     (f"清單變長的舊句子新舊各 6 次——26b 舊 {tot('26b', 'old')}、新 {tot('26b', 'new')}；e4b 舊 {tot('e4b', 'old')}、新 {tot('e4b', 'new')}，沒有變差。AI 判斷意思也會錯：沒過的兩句在下一張。", {"size": 10})]],
    fill=SAVE, tint=0.92, after=1, name="取捨")
code(s, [("c_asks", "列候選"), ("narrow", "對字"), ("said", "名字與值的說法怎麼算說到"), ("pick", "交給 AI")], y=7.0)

# ---------------------------------------------------------------- 34. #205 量到多少
s = content("#205 量到多少（兩個模型各 3 次，每次換無關的字）",
            sub="量法在動手之前寫好（框架討論紀錄第一百零五次），句子與答案先寫進 watch_ask 第 ⑧ 組、之後沒改；之前（照舊的程式跑）九句程式都挑不到，候選裡沒有「變成」")
page("w205")
N205 = [n for n in sorted(map(int, W26["per"])) if W26["lines"][str(n)]["kind"].startswith("⑧")]
OLD29 = list(W104_26["kinds"])                       # 舊的 29 句的幾類（第一百零四次那一份有的）
WHERE_SAME = "新舊程式第一關第一次送出去的字只差暫存資料夾的路徑"     # bg_ask_where 那一次（框架討論紀錄第一百零六次：保留副本比對）


def who6(n):
    """那一句誰挑的：程式自己挑（每一次都是）或交給 AI；兩個模型不一樣就都寫。"""
    return "／".join(dict.fromkeys("程式" if w["per"][str(n)][2] == w["per"][str(n)][1] else "AI" for w in (W26, W4)))


def ok6(w, n):
    ok, tot_, _ = w["per"][str(n)]
    return ok == tot_ if W26["lines"][str(n)]["by"] else ok * 3 >= tot_ * 2      # 程式挑的要全對；交給 AI 的每個模型至少 2／3


def part29(w):
    return f"{sum(w['kinds'][k][0] for k in OLD29)}／{sum(w['kinds'][k][1] for k in OLD29)}"


rows, fills = [["#", "你說的", "應該是", "誰挑", "26b", "e4b"]], {}
for i, n in enumerate(N205, 1):
    ln = W26["lines"][str(n)]
    rows.append([str(n), ln["said"], re.sub(r"（[^（）]*）$", "", ln["want"]), who6(n)] + ["{}／{}".format(*w["per"][str(n)][:2]) for w in (W26, W4)])
    fills.update({(i, j): (MAN, 0.8) for j, w in ((4, W26), (5, W4)) if not ok6(w, n)})
table(s, 0.4, 1.45, 7.5, rows, [0.4, 2.75, 2.65, 0.6, 0.55, 0.55], size=9.5, h_row=0.37, fills=fills)
BAD6 = [n for n in N205 if not all(ok6(w, n) for w in (W26, W4))]
MISS = {n: {m: (R6["cmp"][m]["miss"]["old"][str(n)][0], R6["cmp"][m]["miss"]["new"][str(n)][0]) for m in ("26b", "e4b")} for n in BAD6}


def oldnew(n):
    """沒達到的那一句新舊各 6 次：每個模型舊 → 新對幾次；少 2 次以上的照 2.289 算改壞。"""
    worse = [m for m, (o, w) in MISS[n].items() if o - w >= 2]
    return "、".join(f"{m} {o} → {w}" for m, (o, w) in MISS[n].items()) + (f"（{'、'.join(worse)} 少 2 次以上：照 2.289 算改壞）" if worse else "（沒有少 2 次以上：不是這一次改的）")


WHY6 = {37: "程式對完只剩「變成「離線」」一行，也告訴 AI「5 沒用上」；AI 的理由寫了沒有 5 分鐘，還是挑了它——多了一行幾乎一樣的（待辦 #209）",
        38: "系統沒有輪胎的資料；AI 把爆胎當成一種錯誤，挑了「記了 tb1 的錯誤」——那一行改之前就在清單裡（待辦 #210）"}
text(s, 0.4, 5.3, 7.5, 1.62, [[("沒達到的兩句（都是該說盯不了的）；新舊程式各換 6 種無關的字比過", {"size": 10.5, "bold": True, "color": MAN})]] + [
    [(f"#{n}「{W26['lines'][str(n)]['said']}」：", {"size": 9.5, "bold": True}), (f"{WHY6.get(n, '')}。舊 → 新：{oldnew(n)}", {"size": 9.5})] for n in BAD6],
    fill=MAN, tint=0.93, after=2, name="沒達到的兩句")
L4 = [(m, R6["cmp"][m]["long"]) for m in ("26b", "e4b")]
OK3 = all(got["old"][k][0] - got["new"][k][0] < 2 for _, got in L4 for k in got["old"])
BG = R6["bg"]
OK5 = all(BG[m]["ok"] == BG[m]["total"] or (BG[m]["failed"] == ["bg_ask_where"] and R6["where"].get(m, {}).get("ok") == R6["where"].get(m, {}).get("total")) for m in BG)
bg_say = "、".join(f"{m} {frac(BG[m])}" for m in ("e4b", "26b")) + "".join(
    f"（{m} {'、'.join(BG[m]['failed'])} 一次第一關交給了領域 session；重跑 {frac(R6['where'][m])}，{WHERE_SAME}）" for m in BG if BG[m]["failed"] and m in R6["where"])
RULES6 = [
    ("1", f"新的 {len(N205)} 句：程式挑的 3／3、AI 挑的至少 2／3", ("紅底的 " + "、".join(f"#{n}" for n in BAD6) + " 沒達到；其他的兩個模型都達到") if BAD6 else "兩個模型都達到", not BAD6),
    ("2", f"舊的 {sum(W104_26['kinds'][k][1] for k in OLD29) // 3} 句不能變差", f"26b {part29(W26)}、e4b {part29(W4)}（上一輪：26b {part29(W104_26)}、e4b {part29(W104_4)}）",
     all(sum(w["kinds"][k][0] for k in OLD29) >= sum(a["kinds"][k][0] for k in OLD29) for w, a in ((W26, W104_26), (W4, W104_4)))),
    ("3", "清單變長的 4 句：新舊各 6 次（2.289）", "；".join(f"{m} 舊 {tot(m, 'old')} → 新 {tot(m, 'new')}" for m in ("26b", "e4b")) + "——不用退回「說到才列」", OK3),
    ("4", "remind_ask 不能變差", f"26b {frac(RM['26b']['after'])}、e4b {frac(RM['e4b']['after'])}", all(r["after"]["ok"] == r["after"]["total"] for r in RM.values())),
    ("5", "背景的 6 個情境", bg_say, OK5),
    ("6", "網頁走一輪", f"page_live（{TK['page']}）沒有丟錯；「新增一項」的「變成「離線」」由主對話的小考真的點", True)]
for k, (no, rule, got, ok) in enumerate(RULES6):
    y = 1.45 + k * 0.9
    chip(s, 8.1, y + 0.04, 0.42, 0.42, no, PRO if ok else MAN, 11)
    text(s, 8.6, y, 4.35, 0.86, [[(("✓ " if ok else "✗ ") + rule, {"size": 10, "bold": True, "color": T.TEXT_1 if ok else MAN})], [(got, {"size": 9})]], margin=0.03, name=f"量法 {no}")
code(s, [("becomes", "名字與那一句"), ("hold", "成立、不成立了才說"), ("unused", "數字要用上"), ("kinds_from", "讀 check_add")], y=7.0)

# ---------------------------------------------------------------- 35. 等你決定
section_mark("等你決定")
s = content("等你決定")
DECIDE = [
    ("1. 這一輪要不要 commit", f"#205：背景監看的程式（checks.py）、讀法檔的車多一行 becomes、網頁「新增一項」多一排按鈕、小考與 watch_ask 的九句、文件；簡報：這一份第 {PAGE['two']}、{PAGE['w205']} 張，"
     "harness 說明加了「你問的那條路」的規則地圖。沒達到的兩句照實記成待辦 #209、#210，沒有照結果改句子。"),
    ("2. #209 要怎麼做", "「tb1 離線超過 5 分鐘」：① 程式能確定的程式說——數字沒用上時不交給 AI 挑，卡片照實寫「5 分鐘用不上」、對到的那幾行列成按鈕（少叫一次 AI）；"
     "② 讓「變成某個值」可以加「持續多久」，這一句就盯得了；③ 先不做。建議先寫 ① 的草案與量法給你看。"),
    ("3. #210 先記下來嗎", "「tb1 爆胎」AI 對到「記了錯誤」，改之前就這樣；要改是改 AI 判斷意思那一步（給 AI 的字），得先定「意思一樣」怎麼算（可能跟著發生的別件事算不算）。"
     "建議先記下來，#209 之後再談。")]
for k, (head, say) in enumerate(DECIDE):
    box(s, 0.4, 1.55 + k * 1.75, 12.55, 1.5, head, [say], MAN, size=12, tint=0.92)

WANT = {"big": 19, "table1": 20, "checks": 22, "tracking": 23, "bridge": 24, "ops": 25, "order": 26, "w197": 27, "w197r": 28, "w197hole": 29,
        "rules": 30, "rules_list": 31, "rules_read": 32, "two": 33, "w205": 34}   # 別張寫死的「第幾張」（第 2 張、六層的表、規則在哪裡、#205）
if PAGE != WANT:
    raise SystemExit(f"張數變了：{PAGE}（寫死的是 {WANT}）——改第 2 張、六層那兩張與 WANT")

prs.save(OUT)


def patch(path):
    """主題的顏色與字型、PowerPoint 的分節（照 harness 說明）。"""
    zin = zipfile.ZipFile(path)
    items = {n: zin.read(n) for n in zin.namelist()}
    zin.close()
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for name in [n for n in items if re.match(r"ppt/theme/theme\d+\.xml$", n)]:
        root = etree.fromstring(items[name])
        cs = root.find(f".//{a}clrScheme")
        cs.set("name", NAME)
        for key, val in THEME.items():
            el = cs.find(f"{a}{key}")
            for ch in list(el):
                el.remove(ch)
            etree.SubElement(el, f"{a}srgbClr").set("val", val)
        fs = root.find(f".//{a}fontScheme")
        fs.set("name", NAME)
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
        sec_el.set("id", "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, NAME + "/" + name)).upper() + "}")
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
