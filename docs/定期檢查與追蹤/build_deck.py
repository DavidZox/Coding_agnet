"""定期檢查與追蹤的白話簡報（python-pptx；不是專案的程式）：讀 deck_data.py 寫的 JSON，排成一份獨立的簡報（使用者 2026-12-27 第九十九次：
「目前你分析的部分也請用簡報說明清除，比照之前的做法」）——推來的事件為什麼收、留下的兩支（定期檢查、追蹤）哪裡不一樣、業界怎麼做、
用說的設（一個入口、兩個引擎；第一百次做好）做了什麼、真的走一次、量到多少、沒過的那一句。版面、顏色跟 harness 系統說明一樣（顏色是誰做的；小工具照抄
docs/harness說明/build_deck.py，改一邊記得看另一邊）；圖用投影片的方塊與線畫（在 PowerPoint 裡改得動）。程式在哪一行、重播說的每一則、
追蹤的時間都照 JSON（deck_data.py 照現在的程式與錄好的資料算的），這裡只排版、寫白話。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/定期檢查與追蹤/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 定期檢查與追蹤.pptx；網頁_追蹤.png 是 deck_data.py 從 page_live 那一次複製來的。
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
OUT = os.path.join(HERE, NAME + ".pptx")
D = json.load(open(sys.argv[1], encoding="utf-8"))
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
PRO, AI, SAVE, DOC, SYS, MAN = T.ACCENT_1, T.ACCENT_2, T.ACCENT_3, T.ACCENT_4, T.ACCENT_5, T.ACCENT_6     # 程式、AI、存檔、人改的文件、調度系統、人
W, H = 13.333, 7.5
SHOT = (1500, 950)                     # page_live.py 拍的大小（切的位置照這個大小量）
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


def pin(s, x, y, no, size=0.3):
    c = rect(s, x - size / 2, y - size / 2, size, size, MAN, 0.0, radius=0.5)
    paras(frame(c, 0, MSO_ANCHOR.MIDDLE), [[(str(no), {"size": 11, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)


def crop(name, box_px):
    """網頁的圖切一塊（像素）→ 記憶體裡的 PNG；圖的大小不是 SHOT 就停（標號的位置是照那個大小量的）。"""
    im = Image.open(os.path.join(HERE, name))
    assert im.size == SHOT, f"{name} 是 {im.size}，標號的位置是照 {SHOT} 量的：換了圖要重對位置"
    buf = io.BytesIO()
    im.crop(box_px).save(buf, format="PNG")
    buf.seek(0)
    return buf


# ---------------------------------------------------------------- 資料
M, CK, TK, G, NUMS = D["menu"], D["checks"], D["tracking"], D["gone"], D["nums"]
BUILT = M["built"][0]
THINGS = {t["thing"]: t for t in M["things"]}
AI_PUSHED = "28、30、31"      # 推來的一件交給 AI：26b 三次各答到幾點（60 點；設計筆記 2.303，量的結果在 ~/cah_eval/archive/rmf_sim_incident_ai/）
REMIND = {"26b": "63／63", "e4b": "63／63"}   # 用說的設提醒（只有時機，21 句 × 3）：AI 從程式列的時機挑（設計筆記 2.234；第一百次重跑，2.305）
SEVEN = "7／7"                                 # 錄好的七段（含 10 台車的風暴）用說的設的跟用點的設的說一樣的話（incidents.py checks；設計筆記 2.305）
NEW10 = {"26b": "206／210", "e4b": "190／210"}  # watch_ask 的 21 句換 10 種沒用過的無關的字（暫存區，同一支程式；設計筆記 2.305）
ONLY_SAID = {"26b": ("268", "273／273"), "e4b": ("247", "261／273")}   # 暫存區試的「句子沒說到的東西，它的條件不列」：AI 挑對幾次（改之前 → 改之後；待辦 #195）
WA, SW = D["watch"], D["said"]
W26, W4 = WA["26b"], WA["e4b"]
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
paras(body.text_frame, [[("背景替你盯著的兩支：推來的事件為什麼收、兩支哪裡不一樣、業界怎麼做、用說的設（做好了）與量到多少", {"size": 19, "color": T.BACKGROUND_2})],
                        [(f"2026-12-27（第一百次）；程式在哪一行、重播與追蹤的時間照 {D['made']} 的程式與錄好的模擬算", {"size": 13, "color": T.BACKGROUND_2})],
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
box(s, 8.9, 1.55, 4.05, 3.45, "這一次做好：用說的設", [
    "一句話設好：「tb1 電量低於 30 叫我」「tb1 一出錯誤就叫我」「S1 到第 2 站叫我」",
    "名字、數字由程式取；對不出來 AI 才從程式列的挑；你按「對」才生效",
    f"21 句 × 3 次：26b {W26['ok']}／{W26['total']}、e4b {W4['ok']}／{W4['total']}——該挑的都對，錯的都在「盯不了」的句子",
    "之後：條件到了 → 你按同意 → 程式去按調度系統的按鈕"], PRO, size=12.5, tint=0.88)
text(s, 0.4, 5.3, 12.55, 1.3, [
    [("三支都是「人先說好要什麼，程式照著盯」", {"size": 14, "bold": True})],
    [("時機、條件到了沒由程式判；AI 只在「聽懂人說的那一句、對到程式列的選項」那一步出手，挑錯了也要你按「對」才生效。", {"size": 13})]],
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
s.shapes.add_picture(crop("網頁_追蹤.png", (250, 615, 872, 815)), Inches(6.85), Inches(1.55), Inches(6.1))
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
        (REMIND["26b"], "AI 從程式列的挑（我們量的）", f"用說的設提醒：AI 從程式列的時機挑一個——26b {REMIND['26b']}、e4b {REMIND['e4b']}；時機與條件一起：26b {W26['ok']}／{W26['total']}（設計筆記 2.305）", PRO),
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
section_mark("這一次做的（第一百次）")
s = content("一個入口、兩個引擎（第一百次做好）", sub="你第九十九次「可以合成一個，使用上可以更方便」；照五步走：路由 → 缺資訊就問人 → 照預設做法 → 需要時才讀知識拓樸 → 都沒有時")
box(s, 0.4, 1.6, 2.0, 1.3, "你說一句", ["「tb1 電量低於 30 叫我」（/remind 或直接說）"], MAN, size=10, tint=0.88)
box(s, 2.75, 1.6, 2.6, 1.3, "程式先對字", ["名字（名單）、數字、欄位與事件的字（讀法檔）；時機與條件一起列"], PRO, size=10, tint=0.88)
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
box(s, 0.4, 3.35, 4.3, 1.15, "都沒對到（都沒有時）", ["照實說「現在盯不了你說的這個」，列出可以盯的；不硬湊"], MAN, size=10, tint=0.93)
box(s, 10.4, 3.35, 2.55, 1.15, "存起來", ["跟用點的新增同一支、同一份檔，多存你說的那一句"], SAVE, size=10, tint=0.88)
arrow(s, 11.67, 2.9, 11.67, 3.35, color=SAVE)
box(s, 3.2, 4.95, 4.6, 1.55, "引擎一：追蹤的提醒", ["流程卡的時機：到第幾站、做完；那件工作結束就結束"], PRO, size=10.5, tint=0.85)
box(s, 8.2, 4.95, 4.75, 1.55, "引擎二：定期檢查", ["某一欄變了、低於多少、太久沒動、記了某一種事件（這次加的：錯誤、警告）；到你拿掉為止"], PRO, size=10.5, tint=0.85)
seg(s, 11.67, 4.5, 11.67, 4.75, color=PRO)
seg(s, 5.5, 4.75, 11.67, 4.75, color=PRO)
arrow(s, 5.5, 4.75, 5.5, 4.95, color=PRO)
arrow(s, 10.57, 4.75, 10.57, 4.95, color=PRO)
note(s, 0.4, 5.0, 2.7, 1.5, "「哪一個」「多少」只由程式從句子取：沒說名字＝全部（卡片另外把名單上的每一個列成按鈕）；沒說數字照實問，不替你填", size=10, color=T.TEXT_1)
code(s, [("ask", "入口"), ("c_asks", "條件的候選"), ("numbers", "數字"), ("narrow", "對字"), ("pick", "AI 挑"), ("c_add", "存起來")])

# ---------------------------------------------------------------- 12. 四句話真的走一次
C4 = W26["cards"]
s = content("四句話真的走一次（26b）", sub=f"量的時候存的卡片（{W26['dir'][10:25]} 第 1 次的原句）：錄好的車斷線那一段重播到那一包剛開始追；卡片上的字都是程式寫的")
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

# ---------------------------------------------------------------- 13. 量到多少
s = content("量到多少（量法在做之前寫好，量之前沒改）", sub="21 句、六種，每一句 3 次、每次換無關的字（原句、前面加「麻煩」、後面加「，謝謝」）；句子與答案寫在框架討論紀錄第一百次")
rows = [["", "26b", "e4b"]] + [[kind, f"{a}／{b}", f"{W4['kinds'][kind][0]}／{W4['kinds'][kind][1]}"] for kind, (a, b) in W26["kinds"].items()]
rows.append(["合計", f"{W26['ok']}／{W26['total']}", f"{W4['ok']}／{W4['total']}"])
table(s, 0.4, 1.55, 5.3, rows, [2.5, 1.4, 1.4], size=10.5, h_row=0.42)
for k, (no, rule, got, ok) in enumerate([
        ("1", "句子與答案跑之前寫好", "21 句、六種，寫在框架討論紀錄", True),
        ("2", "26b 每句 3 次換字；e4b 記下來", f"26b {W26['ok']}／{W26['total']}、e4b {W4['ok']}／{W4['total']}", True),
        ("3", "按「對」之前不生效；存的跟用點的一樣", f"變動 {W26['changed']} 筆；自我測試核對存的那一份", True),
        ("4", "錄好的七段：用說的跟用點的說一樣的話", f"{SEVEN} 一樣", True),
        ("5", "沒有模型時列按鈕", "程式對得到的照樣對，其他列按鈕或可以盯的", True),
        ("6", "新的測試在舊的程式上不過；page_live", "舊的程式上不過；page_live 走完沒有錯", True),
        ("7", "過的標準：26b 每句 3／3、盯不了的都照實說", f"有一句 2／3（下一張）；程式對得到的叫 AI {W26['program_ai']} 次", False)]):
    y = 1.55 + k * 0.62
    chip(s, 5.95, y + 0.04, 0.45, 0.45, no, PRO if ok else MAN, 11)
    text(s, 6.5, y, 6.45, 0.58, [[(("✓ " if ok else "✗ ") + rule, {"size": 10.5, "bold": True, "color": T.TEXT_1 if ok else MAN})], [(got, {"size": 9.5})]], margin=0.03, name=f"量法 {no}")
text(s, 0.4, 6.0, 12.55, 0.8, [[(f"舊的用說的設提醒（只有時機，21 句 × 3）：26b {REMIND['26b']}、e4b {REMIND['e4b']}，沒有變差。換 10 種沒用過的無關的字再問一遍（暫存區、同一支程式）：26b {NEW10['26b']}、e4b {NEW10['e4b']}——錯的也都在「盯不了」那一類。", {"size": 10.5})]],
     fill=SAVE, tint=0.92, name="其他")

# ---------------------------------------------------------------- 14. 沒過的那一句
BAD = W26["wrong"][0]
got_ = re.search(r"挑了「(.+)」", BAD["wrong"]).group(1)
s = content("沒過的那一句：發生了什麼", sub=f"26b 第 {BAD['run']} 次 #{BAD['n']}；按「對」之前不會加，卡片照寫要盯的條件——錯了你也看得到、擋得住")
for k, (head, say, color) in enumerate([
        ("① 發生了什麼", f"「{BAD['said']}」該說盯不了，AI 挑了「{got_}」", MAN),
        ("② 系統看到什麼", "句子裡沒有名字、沒有車／工作包／站、沒有欄位或事件的字——一個按鈕上的字都沒有", SYS),
        ("③ 程式怎麼判", f"一個字都沒對到 → {BAD['lines']} 行（{BAD['lines'] - BAD['conds']} 個時機、{BAD['conds']} 個「全部的…」條件）全部交給 AI 挑", PRO),
        ("④ 哪裡錯", f"AI 把「有人走進」想成「站上停的車變了」：「{BAD['reason'][:58]}…」", AI)]):
    x = 0.4 + k * 3.17
    box(s, x, 1.55, 2.95, 2.45, head, [say], color, size=10.5, tint=0.88)
    if k:
        arrow(s, x - 0.22, 2.75, x, 2.75)
box(s, 0.4, 4.3, 6.15, 2.45, "換字再問（暫存區，同一支程式、同一個判法）", [
    f"換 10 種沒用過的無關的字：26b {NEW10['26b']}——#19 7／10、#20「倉庫的門打開」9／10，其他 19 句 10／10",
    f"e4b {NEW10['e4b']}：#18「60 度」被程式當成沒有單位的 60，候選裡就有「電量低於 60」（待辦 #197）；#21 挑「全部的車的現況」",
    "不是隨機的一次：錯法都一樣——句子沒說到的東西，AI 還是挑了一個「最接近的」"], SAVE, size=10.5, tint=0.9)
box(s, 6.8, 4.3, 6.15, 2.45, "試過的改法（暫存區，沒進程式；等你定，待辦 #195）", [
    "句子沒說到的東西，它的條件不列（說到＝名字、車／工作包／站、那種東西按鈕上的字有一個在句子裡）",
    f"AI 挑對：26b {ONLY_SAID['26b'][0]} → {ONLY_SAID['26b'][1]}、e4b {ONLY_SAID['e4b'][0]} → {ONLY_SAID['e4b'][1]}（13 種無關的字）",
    "就是〈先查再挑〉的「只給跟這一句有關的」；東西的字與按鈕的字都在讀法檔，換一個領域不用改程式"], PRO, size=10.5, tint=0.9, line=PRO, dash=True)
code(s, [("ask", "交給 AI 之前"), ("c_asks", "條件的候選"), ("narrow", "對字"), ("pick", "AI 挑")])

# ---------------------------------------------------------------- 15. 之後接上操作
section_mark("接下來")
s = content("之後接上操作：條件到了 → 你同意 → 程式去按", sub="你第九十九次「這些設計都是我之後打算讓他操作的前置條件滿足的觸發」；這一次只做到「條件到了說一則」，動作那一段等規劃書第 8 節（第 5 階段）")
for k, (head, say, color) in enumerate([("觸發", "追蹤的時機、定期檢查的條件（這一次做的）", PRO), ("條件（可以沒有）", "例：只在白班、只在那台車沒充電時", PRO),
                                        ("準備好動作", "程式寫好要按什麼：哪一台、哪個按鈕、參數", PRO), ("你按同意", "確認關卡：寫做什麼、對誰、怎麼還原", MAN),
                                        ("程式去按", "只用調度系統自己的 API（網頁按鈕呼叫的那幾支）", PRO)]):
    x = 0.4 + k * 2.53
    box(s, x, 1.65, 2.3, 1.55, head, [say], color, size=10, tint=0.88 if color == PRO else 0.9)
    if k:
        arrow(s, x - 0.23, 2.42, x, 2.42)
for k, (head, say) in enumerate([("現在", "條件到了只說一則，人自己去按"), ("下一步", "條件到了程式準備好動作，每一次都問你"), ("量過信得過的", "那幾種才不用每次問（你另外定）")]):
    x = 0.4 + k * 4.2
    box(s, x, 3.55, 3.95, 1.1, head, [say], MAN if k else PRO, size=10.5, tint=0.92)
    if k:
        arrow(s, x - 0.25, 4.1, x, 4.1)
text(s, 0.4, 4.95, 12.55, 1.85, [[("業界也是這樣", {"size": 11.5, "bold": True})],
                                 [("Home Assistant（R187）：自動化＝觸發 →（可以沒有的）條件 → 動作", {"size": 10.5})],
                                 [("New Relic（R188）：要人核准時流程停下來等，沒人按走逾時的那一條——我們也要想好沒人按怎麼辦", {"size": 10.5})],
                                 [("Elastic（R189）：新的流程先每一步都問人，信得過了才全自動", {"size": 10.5})],
                                 [("OTTO（R190）：AMR 現場本來就是訊號、排程到了就派工；我們的觸發來源是定期檢查與追蹤", {"size": 10.5})]],
     fill=SYS, tint=0.9, after=2, name="業界")
code(s, [("guard", "確認關卡"), ("c_look", "條件"), ("board_tick", "時機")])

# ---------------------------------------------------------------- 16. 等你決定
section_mark("等你決定")
s = content("等你決定")
for k, (head, say) in enumerate([
        ("1. 這一次可不可以 commit", "用說的設定期檢查與追蹤一個入口、記了某一種事件、四處「推來」的字、文件與這一份簡報；離線測試全過、page_live 沒有錯、錨點守住的沒掉（e4b 少的三題是以前就沒過、隨機、本來就不穩）；量完又改兩處小的（卡片的提示、那一頁的頁首），主 session 認領域用的那一行多加的字改回（e4b 變差）；量法第 7 條一句沒過（第 14 張）"),
        ("2. 盯不了的句子要不要改成「只列句子說到的東西的條件」", f"暫存區試過 AI 挑對 26b {ONLY_SAID['26b'][1]}、e4b {ONLY_SAID['e4b'][1]}（第 14 張；待辦 #195）；要的話照量法改、同一套句子重量"),
        ("3. 手冊〈到了某一站、某一步叫我〉要不要加上條件的說法與錨點", "在對話裡直接說（不加 /remind）要先過手冊。暫存區試了 4 句各 1 次：26b 3 句走到設提醒（「S2 停在同一步超過 10 分鐘」只開始追蹤），e4b 只對 1 句（「tb1 電量低於 30 叫我」回答現在剩多少）；兩個模型都說「已經設定好了」，其實要按「對」（待辦 #196）")]):
    box(s, 0.4, 1.55 + k * 1.75, 12.55, 1.5, head, [say], MAN, size=12, tint=0.92)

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
