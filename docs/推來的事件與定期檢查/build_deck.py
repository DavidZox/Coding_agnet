"""推來的事件與定期檢查的白話簡報（python-pptx；不是專案的程式）：讀 deck_data.py 寫的 JSON，排成一份獨立的簡報（使用者 2026-12-26 第九十次：
「推來事件跟定期檢查相關的程式設計，也請獨立幫我寫簡報白話說明一下，因為他不是harness的一部分，但是我還是要清楚，流程圖跟架構圖都需要」）。
版面、顏色跟 harness 系統說明一樣（docs/harness說明/build_deck.py：顏色是誰做的；小工具照抄那一份，改一邊記得看另一邊）；架構圖與流程圖用投影片的方塊與線畫
（在 PowerPoint 裡改得動）。走一次的每一站、時間、表上第幾列、程式在哪一行都照 JSON（deck_data.py 照現在的程式重播算的），這裡只排版、寫白話。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/推來的事件與定期檢查/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 推來的事件與定期檢查.pptx。網頁的兩張圖（網頁_第一則.png、網頁_結束.png）是 docs/harness說明/web_back.py 拿同一段重播拍的；
〈定期檢查你加的〉與〈兩支怎麼接起來（二）〉的三張（網頁_新增一項.png、網頁_你加的.png、網頁_推來時看一次.png）是同一個資料夾的 web_add.py 拍的。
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
NAME = "推來的事件與定期檢查"
OUT = os.path.join(HERE, NAME + ".pptx")
D = json.load(open(sys.argv[1], encoding="utf-8"))
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
PRO, AI, SAVE, DOC, SYS, MAN = T.ACCENT_1, T.ACCENT_2, T.ACCENT_3, T.ACCENT_4, T.ACCENT_5, T.ACCENT_6     # 程式、AI、存檔、人改的文件、調度系統、人
W, H = 13.333, 7.5
SHOT = (1500, 950)                     # web_back.py 拍的大小（標號照這個大小量）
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
    """「檔案:行號」寫短一點：背景監看那三支與網頁的檔案只寫檔名（資料夾寫在架構圖那一張）。"""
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
C, N, TB = D["case"], D["nums"], D["table"]
EV = C["events"]
ROWS = {r["n"]: r for r in TB["used"]}
FLOW = D["flow"]
CHK = D["checks"][0]
VIEW = next(v for v in D["views"] if v["name"] == CHK["view"])
NOTICES = [e for e in EV if e["kind"] == "notice"]
CHECKS = [e for e in EV if e["kind"] == "check"]
JOINS = [e for e in EV if e["kind"] == "row"]
FIRST = JOINS[0]
OPENED = next(e for e in EV if e["kind"] == "status" and e["status"] == "open")
ENDED = next(e for e in EV if e["kind"] == "status" and e["status"] != "open")
NAMED = next(e for e in EV if e["kind"] == "name")
DONE = next(e for e in EV if e["kind"] == "ended")
GONE = next(e for e in EV if e["kind"] == "mark" and e["gone"])
OTHERS = C["others"]
PART = next((o["part"].split("（")[0] for o in OTHERS if o["part"]), "")   # 沒有東西的那幾筆，字典寫的部分（第 ③ 條的例子）
POLL = max(D["poll"].values())            # 網頁多久來讀一次（秒；index.html 的兩個常數）
LINK = dict(D["links"])                    # 資料地圖：欄位 → 東西
PRESS = TB["press"][0] if TB["press"] else None
SAME = next((t for m in D["measure"] for t in m["titles"] if t.startswith("同時")), None)    # 「同時同一種」量到的例子
assert len(NOTICES) >= 3 and len(CHECKS) == 2 and len(JOINS) >= 4, "這一段跟簡報排的不一樣（走一次是照車斷線排的）：先看 deck_data.py 的 case"
BOT = FIRST["things"][0].split(" ", 1)[1]           # 這一段斷線的那一台車（開那一件的第一筆說到的）
LISTED = re.search(r"（列了 ([^）]+)）", CHECKS[1]["text"]).group(1)      # 清單上列了多久（定期檢查寫的那一則）
NEW_N = int(re.search(r"多了 (\d+) 件", CHECKS[0]["text"]).group(1))         # 定期檢查那兩則寫的件數
GONE_N = int(re.search(r"解除 (\d+) 件", CHECKS[1]["text"]).group(1))


def secs(a, b):
    """兩個「時:分:秒」差幾秒。"""
    ta, tb = ([int(x) for x in t.split(":")] for t in (a, b))
    return (tb[0] - ta[0]) * 3600 + (tb[1] - ta[1]) * 60 + (tb[2] - ta[2])


def yes(n):
    return "是" if ROWS[n]["on"] else "否"


def joined(code_):
    return next(e for e in JOINS if e["code"] == code_)


def notice_after(t):
    return next(e for e in NOTICES if secs(t, e["t"]) >= 0)


def plus(t, n):
    """「時:分:秒」加 n 秒。"""
    h, m, s_ = (int(x) for x in t.split(":"))
    v = h * 3600 + m * 60 + s_ + int(n)
    return f"{v // 3600:02d}:{v // 60 % 60:02d}:{v % 60:02d}"


def dur(sec):
    """秒數寫成句子裡的「1 分鐘」「5 秒」。"""
    return f"{sec / 60:g} 分鐘" if sec >= 60 and sec % 60 == 0 else f"{sec:g} 秒"


def every_text(sec):
    """網頁「多久看一次」按鈕上的字（跟 index.html 的 EVERY_TEXT 一樣）。"""
    return f"{sec / 60:g} 分" if sec >= 60 and sec % 60 == 0 else f"{sec:g} 秒"


def changed(a, b):
    """太久沒動兩次看到的各欄 → 「欄 舊 → 新」（沒有的寫「沒有」；欄名括號裡的說明拿掉）。"""
    return "、".join(f"{k.split('（')[0]} {a.get(k, '沒有')} → {b.get(k, '沒有')}" for k in dict.fromkeys([*a, *b]) if a.get(k) != b.get(k))


# =========================== 投影片 ===========================
section_mark("封面與怎麼看")
s = prs.slides.add_slide(L_TITLE)
CUR["title"] = "封面"
s.shapes.title.text = "推來的事件與定期檢查：白話說明"
s.shapes.title.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
for r in s.shapes.title.text_frame.paragraphs[0].runs:
    style(r, 36, True, T.BACKGROUND_1)
sub = s.placeholders[1]
sub.text = ""
paras(sub.text_frame, [[("背景自己看、自己說的兩支程式：調度系統記下的事，同一件的好幾筆合成一件、說一次；每隔幾秒看調度系統自己的「要人處理」清單，有新的、解除的才說；也可以自己用點的加幾項（某個東西的現況、太久沒動）",
                         {"size": 16, "bold": True, "color": T.BACKGROUND_1})],
                       [("看、合、比、寫全部是程式；推來的一件，卡片上的題目程式先查好再交給 AI 答（④a）。不是 harness（你問、AI 回答）的那一條路，是同一個網頁伺服器裡的「背景監看」那一塊", {"size": 13, "color": T.BACKGROUND_2})],
                       [(f"{D['made']}｜程式 {D['head']}｜例子：模擬的調度系統錄的一段「{C['title']}」（{C['name']}）", {"size": 13, "color": T.BACKGROUND_2})],
                       [("檔案:行號、數字、每一站的時間都由 deck_data.py 照現在的程式重播算的；程式改了重產一次就跟著改", {"size": 11, "color": T.BACKGROUND_2})]],
      align=PP_ALIGN.LEFT, after=6)
track(s)

s = content("怎麼看這份簡報", sub="先看大圖（它是什麼、架構），再跟著一個真的例子一站一站走，最後才是規則的流程圖與細節")
text(s, 0.4, 1.5, 6.2, 0.4, [[("五段", {"size": 15, "bold": True})]], check=False)
PARTS = [("一", "它是什麼", "一張圖看完（每一條路，AI 接在哪）、網頁上每一個字的意思與來源、在整個系統的哪裡、架構圖兩張、每一秒做什麼"),
         ("二", "走一次：車斷線", f"「{C['title']}」：每一站調度系統寫了什麼、程式怎麼判、網頁上看到什麼"),
         ("三", "規則：流程圖", "一筆紀錄進來之後怎麼合、什麼時候說與結束、定期檢查怎麼比（內建的、你加的）、兩支怎麼接起來（清單判恢復、推來時看一次）"),
         ("四", "人改的、開關、存檔", "哪些是人改的文件（換系統只改這些）、兩個開關與可以調的數字、重新啟動接著做"),
         ("五", "怎麼量、接下來", "七段錄好的照現在的程式重播核對；推來的一件交給 AI 寫（④a）：走一次、量到的；還沒做的與限制")]
for k, (no, head, say) in enumerate(PARTS):
    y = 2.0 + k * 0.92
    chip(s, 0.4, y, 0.62, 0.62, no, PRO, 16, 0.75)
    text(s, 1.15, y - 0.04, 5.6, 0.8, [[(head, {"size": 13.5, "bold": True})], [(say, {"size": 10.5, "color": T.TEXT_2})]], margin=0.02, name=head)
text(s, 7.1, 1.5, 5.8, 0.4, [[("顏色＝誰做的", {"size": 15, "bold": True})]], check=False)
for k, (label, color, say) in enumerate((("調度系統", SYS, "派車、記事件、算「要人處理」；這兩支只讀它"), ("程式", PRO, "這兩支：讀、對、合、比、寫，全部是程式"),
                                        ("人改的文件", DOC, "Excel、讀法檔、資料地圖、流程卡：判斷用的資料"), ("存檔", SAVE, "讀到哪、開著的件、清單上一次是什麼"),
                                        ("人", MAN, "網頁上看到的；開關由人開"), ("AI", AI, "推來的一件：卡片上的題目交給 AI 答（④a）；定期檢查還沒有"))):
    y = 2.0 + k * 0.62
    chip(s, 7.1, y, 1.55, 0.46, label, color, 11)
    note(s, 8.8, y + 0.07, 4.1, 0.4, say, size=10.5, color=T.TEXT_1)
text(s, 7.1, 5.85, 5.8, 1.0, [[("幾個字：", {"size": 10.5, "bold": True}), ("「一件」＝程式把同一件事的好幾筆合起來的單位；「一則」＝對話裡的一個通知；"
                                                                    "「是／否」＝推來的事件表「啟用」那一欄；「清單」＝調度系統自己算好的「要人處理」", {"size": 10.5})]],
     fill=T.TEXT_2, tint=0.93, margin=0.1, name="幾個字")

# ---------------------------------------------------------------- 一、它是什麼
section_mark("一、它是什麼")
divider("一、它是什麼", ["兩支背景程式，各做一件事；在網頁伺服器裡跟對話分開跑", "一張圖看完 → 網頁上每一個字 → 在整個系統的哪裡 → 裡面有哪幾塊 → 每一秒做什麼"])

# 一張圖看完（使用者第九十三次：「圖的說明都有點分散，可以幫我用一張簡報白話說明一下，目前系統發的資訊到網頁上這個鏈路，因為目前這條鏈路有很多分支，
# 因為我很難知道資訊在中間做了什麼處理，網頁上我看到的又是什麼？也好讓我知道後續AI是怎麼使用這些資訊」）：一列一條路，由左到右是調度系統有的 → 程式做的 → 網頁上看到的 → 之後 AI 接在哪
s = content("一張圖看完：調度系統的資訊走哪幾條路到網頁，AI 接在哪",
            sub="每一列由左到右讀：調度系統有的 → 程式做的（藍，不叫 AI）→ 網頁上看到的 → AI 接在哪（紅虛線＝還沒做）；看、比、寫全是程式，推來的題目交給 AI 答（④a）")
OX = {"lab": (0.3, 0.9), "src": (1.28, 1.72), "pro": (3.12, 5.86), "web": (9.12, 2.0), "ai": (11.25, 1.78)}      # 每一欄的 (x, 寬)
for key, label, color in (("src", "調度系統有的", SYS), ("pro", "程式做的（不叫 AI）", PRO), ("web", "網頁上看到的", MAN), ("ai", "AI 接在哪", AI)):
    chip(s, OX[key][0], 1.42, OX[key][1], 0.3, label, color, 10.5)
GRAY = {"size": 8.5, "color": T.TEXT_2}                  # 灰字：沒有往下走的那幾種（不推、只附上）


def lane(y, h, label, src, steps, web, ai, lab_color=PRO):
    """一列：左邊的名字、調度系統有的、程式做的幾步 [(標題, [說明], 顏色)]、網頁上看到的、之後 AI (標題, [說明], 還沒做嗎)。回傳每一步的 (x, 寬)。"""
    note(s, OX["lab"][0], y + h / 2 - 0.3, OX["lab"][1], 0.6, label, size=11, color=lab_color, bold=True)
    box(s, OX["src"][0], y, OX["src"][1], h, src[0], src[1], SYS, size=8.5, tint=0.86, name="來源：" + src[0])
    gap = 0.2
    bw = (OX["pro"][1] - gap * (len(steps) - 1)) / len(steps)
    xs = []
    for k, (head, body, color) in enumerate(steps):
        x = OX["pro"][0] + k * (bw + gap)
        box(s, x, y, bw, h, head, body, color, size=8.5, tint=0.9, name="一步：" + head)
        xs.append((x, bw))
    mid = y + h / 2
    ends = [(OX["src"][0] + OX["src"][1], OX["pro"][0])] + [(x + w, x2) for (x, w), (x2, _) in zip(xs, xs[1:])] + [(xs[-1][0] + xs[-1][1], OX["web"][0])]
    for a, b in ends:
        arrow(s, a, mid, b, mid)
    box(s, OX["web"][0], y, OX["web"][1], h, web[0], web[1], MAN, size=8.5, tint=0.9, name="網頁：" + web[0])
    head, body, todo = ai
    box(s, OX["ai"][0], y, OX["ai"][1], h, head, body, AI, size=8.5, tint=0.92, line=MAN if todo else None, dash=todo, name="AI：" + head)
    return xs


Y1, H1, GAP1 = 1.8, 1.3, 0.38
p1 = lane(Y1, H1, "推來的\n事件", ("事件資料庫", ["調度系統每發生一件事記一筆：時間、代碼、等級（INFO、WARN、ERROR）、哪台車、哪個工作包"]),
          [(f"每 {N['tick']:g} 秒讀新的", ["照編號往後拿，不漏、不重複", [("INFO：不推，只記工作包叫什麼、做完了沒", GRAY)]], PRO),
           ("對 Excel", ["「是」：開一件或併進去", [("「否」：只附在開著的那一件；表上沒有的：不推", GRAY)], [("Excel 是人改的", {"size": 8.5, "color": DOC})]], PRO),
           ("合成一件、判結束", ["同一台車、工作包、站的併成一件（壓住的也併）", f"恢復、做完再等 {N['merge']} 秒結束"], PRO),
           ("寫卡片", [f"等 {N['wait']} 秒寫第一則；變了才更新（最快 {N['update']} 秒）；結束了說一聲"], PRO)],
          ("對話＋「推來的事件」頁", [f"對話：一件一張卡片，原地更新（左側開關開著；最多 {N['chat']} 則）", "那一頁：Excel 那張表、今天的每一件（關著也看得到）", "左側：今天幾件・開著幾件"]),
          ("④a AI 答卡片上的題目", [f"程式先查好事實，AI 答每一題、程式核對，接在那一題下面（按了才問；可設前幾件自動，出廠 {N['ai']}）", [("⑤ 知識拓樸：還沒做", GRAY)]], False))
Y2, H2 = Y1 + H1 + GAP1, 1.25
p2 = lane(Y2, H2, "定期\n檢查", ("清單與現況", [f"內建：「{CHK['label']}」清單（調度系統自己算的）", "你加的：車、工作包、站的現況（看哪幾欄寫在讀法檔）"]),
          [("讀", [f"內建：每 {CHK['every']} 秒讀清單", "你加的：照你點的秒數讀那一個"], PRO),
           ("跟上一次比", ["清單：多了＝新的、少了＝解除（只是告知的不算）", f"你加的：變了、低於多少、{D['add_kinds']['still']}"], PRO),
           ("寫一則", ["幾點、多了幾件、解除幾件；你加的寫那一個現在怎樣"], PRO)],
          ("對話＋「定期檢查」頁", ["對話：一則（左側開關開著才說）", "那一頁：每一項一張卡片；你加的可以開關、改、移除", "左側：幾項・清單上幾件"]),
          ("④b 用說的加一項", ["AI 把你的話對到「新增一項」的按鈕，表單填好給你按", "「自己寫一句」：程式先查，AI 寫一兩句（最短 10 分鐘一次）"], True))
# 兩支怎麼接起來（第 22、23 張）：上面「合成一件」與下面「跟上一次比」重疊的那一段畫兩條虛線
lo, hi = max(p1[2][0], p2[1][0]), min(p1[2][0] + p1[2][1], p2[1][0] + p2[1][1])
xb, xa = lo + 0.2, hi - 0.18
arrow(s, xb, Y1 + H1, xb, Y2, color=PRO, dash=True)
arrow(s, xa, Y2, xa, Y1 + H1, color=PRO, dash=True)
note(s, OX["pro"][0], Y1 + H1 + 0.09, xb - 0.08 - OX["pro"][0], 0.22, "ⓑ 說到新的東西 → 你加的勾了「系統推來時」的看一次", size=8, color=PRO, align=PP_ALIGN.RIGHT)
note(s, xa + 0.08, Y1 + H1 + 0.09, OX["pro"][0] + OX["pro"][1] - xa - 0.08, 0.22, "ⓐ 清單上不在了 → 判「恢復了」", size=8, color=PRO)
Y3, H3 = Y2 + H2 + 0.14, 0.92
lane(Y3, H3, "追蹤\n到了叫我", ("事件資料庫＋現況", ["有在追的時候才讀"]),
     [("你說要追", ["「/track S1」或用說的「幫我盯著 S1」"], PRO),
      (f"每 {N['tick']:g} 秒讀、照流程卡走", ["走到哪一步、到了哪一站、做完、出事"], PRO),
      ("寫進度、說到了", ["進度那一則一直更新；到了、做完、出事另外一則"], PRO)],
     ("對話＋左側「追蹤中」", ["對話：進度那一則＋通知", "左側：在追的每一包走到哪"]),
     ("已經有：用說的設提醒", ["程式對不出是哪一站時，才叫 AI 從程式列的挑，你按了才算"], False))
Y4, H4 = Y3 + H3 + 0.14, 0.92
lane(Y4, H4, "對照\n你問的", ("三種都讀", ["用技能讀：status_check 與 api_query"]),
     [("程式先查名字", ["名單上 S1 是工作包、tb1 是車"], PRO),
      ("AI 挑手冊的一節", ["程式照那一節查；手冊沒有的才讓 AI 自己選技能"], AI),
      ("AI 一兩句、程式核對", ["名字、數字要在查到的裡面"], AI)],
     ("對話", ["回答，下面附系統查到的原文", "沒有模型：上面一條紅的，照手冊列「/」按鈕（A①）"]),
     ("問「為什麼」", ["之後程式先照排查手冊查（跟推來的一件同一套，#148）"], True), lab_color=T.TEXT_2)
code(s, [("tick", "每秒一圈"), ("w_read", "推來的事件"), ("c_tick", "定期檢查"), ("wire", "兩支接起來")])
att = next((e for e in JOINS if e["t"] == FIRST["t"] and not e["on"]), None)       # 開那一件的同一秒附上的「否」（下一張的例子）


def by_source(filled, template):
    """Excel 的白話（{欄位} 換成值）→ [(字, 顏色)]：照寫的字是 Excel 的（人改），{欄位} 換進去的是調度系統記的值；對不上整句算 Excel。"""
    parts = [x for x in re.split(r"(\{[^}]+\})", template) if x]
    m = re.fullmatch("".join("(.+?)" if x.startswith("{") else re.escape(x) for x in parts), filled)
    if not m:
        return [(filled, DOC)]
    vals = iter(m.groups())
    return [(next(vals), T.TEXT_1) if x.startswith("{") else (x, DOC) for x in parts]


def runs(pairs, size=10, bold=False):
    return [(t, {"size": size, "color": c, "bold": bold}) for t, c in pairs]


FINAL = NOTICES[-1]
STATUS = {"open": "開著", "ended": "結束了", "closed": "收起來了"}                  # 跟 index.html 的 PUSHED_STATUS 一樣
s = content("網頁上的字：每一個字是什麼意思、從哪裡來",
            sub=f"車斷線那一段結束時（{FINAL['t']}）對話裡那一張卡片與定期檢查的一則，照現在的程式重播寫出來的字；字的顏色＝從哪裡來")
text(s, 0.55, 1.42, 12.4, 0.32, [[("■ 黑字＝調度系統記的", {"size": 10.5, "bold": True, "color": T.TEXT_1}),
                                  ("　　■ 紫字＝人改的文件寫的（Excel、流程卡、讀法檔）", {"size": 10.5, "bold": True, "color": DOC}),
                                  ("　　■ 藍字＝程式算的、程式加的", {"size": 10.5, "bold": True, "color": PRO})]], margin=0.02, check=False)
head_ = [("推來的事件 ", PRO), (FIRST["t"], T.TEXT_1),
         (f" 起（{STATUS.get(FINAL['status'], FINAL['status'])}；合成 {FINAL['count']} 筆：{'、'.join(FINAL['things'])}）　程式整理的", PRO)]
lines_ = []
for e in JOINS:
    one = [(e["t"] + " ", T.TEXT_1)] + by_source(e["plain"], ROWS[e["n"]]["plain"]) + ([("（表上是否，附上）", PRO)] if not e["on"] else [])
    lines_.append(one)
lines_.append([(DONE["t"] + " ", T.TEXT_1), (DONE["thing"], T.TEXT_1), (DONE["say"], DOC), (f"（{DONE['code']}）", T.TEXT_1)])
assert ["".join(t for t, _ in x) for x in lines_] == FINAL["lines"], "卡片的行跟重播的不一樣：看 by_source 與 index.html 的寫法"
asks_ = [("要確認的（Excel 寫的）：", PRO)]
for k, a in enumerate(FINAL["asks"]):
    tpl = next((r["ask"] for r in ROWS.values() if re.fullmatch(re.sub(r"\\\{[^}]+\\\}", "(.+?)", re.escape(r["ask"])), a)), a)
    asks_ += ([("　", PRO)] if k else []) + by_source(a, tpl)
GROUPS = [(1, [runs(head_, 9.5, True)], 9.5), (2, [runs(by_source(FINAL["title"], ROWS[FIRST["n"]]["plain"]), 12, True)], 12),
          (3, [runs(x) for x in lines_[:-1]], 10), (4, [runs(lines_[-1])], 10), (5, [runs(asks_)], 10), (6, [runs([("結束：" + FINAL["end"], PRO)])], 10)]
c1_ = CHECKS[0]["text"].split("\n")
segs = c1_[2][2:].split("｜")
chk_line = [("- " + segs[0], T.TEXT_1)]
for sg in segs[1:]:
    lab, _, val = sg.partition(" ")
    ago = re.search(r"\d+ ?(秒|分|小時).*前$", val)
    chk_line += [("｜", T.TEXT_1), (lab + " ", DOC)] + ([(val[:ago.start()], T.TEXT_1), (val[ago.start():], PRO)] if ago else [(val, T.TEXT_1)])
CHECK_G = [runs([("「" + CHK["label"] + "」", DOC), (c1_[0][len(CHK["label"]) + 2:], PRO)]), runs([(c1_[1], PRO)]), runs(chk_line)]
y = 1.95
rect(s, 0.55, y - 0.08, 7.95, 0.1, T.TEXT_2, 0.95)
tops = []
for no, items, size in GROUPS:
    mu = int((7.5 - 0.04) * 144 / size * 0.92)
    h = sum(len(wrap("".join(t for t, _ in p), mu)) for p in items) * size * 1.32 / 72 + 0.06
    tops.append((no, y, h, items, size))
    y += h + 0.05
card_h = y - 1.87
rect(s, 0.55, 1.87, 7.95, card_h, AI, 0.9)                     # 網頁上推來的那一件是橘色的框
for no, yy, h, items, size in tops:
    text(s, 0.8, yy, 7.5, h, items, size=size, margin=0.02, name=f"卡片 {no}")
    pin(s, 0.55, yy + 0.13, no, 0.26)
y_c = 1.87 + card_h + 0.15
rect(s, 0.55, y_c, 7.95, 0.98, T.TEXT_2, 0.93)
text(s, 0.8, y_c + 0.06, 7.5, 0.88, CHECK_G, size=10, margin=0.02, name="定期檢查一則")
pin(s, 0.55, y_c + 0.2, 7, 0.26)
st_ = next((t for t in (att or {}).get("things", []) if t.startswith(LINK.get("resource", "站") + " ")), None)   # 停滯那一筆記的點
NOTES_B = [(1, "一件的總覽", "幾點開始、開著還是結束了、合了幾筆、說到哪些東西（程式照資料地圖從每一筆的欄位找"
                            + (f"；{st_}＝{att['code']} 記的、車那時佔著的點）" if st_ else "）")),
           (2, "標題", "開這一件的那一筆，照 Excel 的「白話」寫；{robot} 這種空格換成那一筆記的值"),
           (3, "一筆一行", "調度系統記的時間＋Excel 的白話；Excel 寫「否」的標「附上」（只附在這一件，不自己開一件）"),
           (4, "工作包做完了", f"INFO 不推，但程式照流程卡學到最後一步「{FLOW['done']['say']}」；這一行不算在「合成幾筆」裡"),
           (5, "要確認的", "Excel「預設問題」那一欄，一種事件一題；自動推播開著時交給 AI 答（程式先查），回答接在每一題下面（這張圖是接 AI 之前拍的）"),
           (6, "結束", "為什麼結束：程式判，三種先到的算（工作包都結束、清單上的都不在了，再等 1 分鐘；或太久沒有新的）"),
           (7, "定期檢查的一則", f"調度系統「{CHK['label']}」清單多了一件：每一欄是清單上的值、欄名照讀法檔；「多了」「解除」「多久前」是程式比的、算的")]
yn = 1.9
for no, head, say in NOTES_B:
    pin(s, 8.85, yn + 0.13, no, 0.26)
    text(s, 9.05, yn, 3.95, 0.68, [[(head + "：", {"size": 10, "bold": True}), (say, {"size": 9.5})]], size=9.5, margin=0.02, name=f"說明 {no}")
    yn += 0.71
code(s, [("h_card", "卡片怎麼組字"), ("w_render", "一件寫成什麼"), ("c_line", "一則怎麼寫")])

s = content("架構圖（一）：在整個系統的哪裡", sub="九個模組裡的「背景監看」（agent_core/background/）：跟你問的那一條路並排，共用網頁與人改的文件，不經過 AI")
text(s, 0.4, 1.5, 12.5, 0.35, [[("你問的（harness）：一句話走過這幾塊", {"size": 12, "bold": True, "color": T.TEXT_2})]], margin=0.02, check=False)
lane = [("介面", "網頁對話框", MAN), ("檢索", "先查名字", PRO), ("主 session", "AI 懂你問什麼", AI), ("領域 session", "照手冊選技能", PRO),
        ("技能", "查調度系統", PRO), ("核對", "AI 說、程式對", AI)]
for k, (head, say, color) in enumerate(lane):
    x = 0.4 + k * 2.1
    box(s, x, 1.9, 1.85, 0.95, head, [say], color, size=10, tint=0.88, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    if k:
        arrow(s, x - 0.25, 2.37, x, 2.37)
text(s, 0.4, 3.15, 12.5, 0.35, [[("背景（這兩支）：沒有人問，程式自己看", {"size": 12, "bold": True, "color": PRO})]], margin=0.02, check=False)
box(s, 0.4, 3.55, 2.4, 1.2, "調度系統", ["事件資料庫", "「要人處理」清單"], SYS, size=10, tint=0.75)
box(s, 3.4, 3.55, 5.2, 1.2, "背景監看（程式）", ["每秒一圈：追蹤你設的提醒 → 定期檢查 → 推來的事件", "讀不到下一秒再試，背景不停；要 AI 答的排進另一條線，不擋這一圈"], PRO, size=10.5)
box(s, 9.2, 3.55, 3.75, 1.2, "網頁（同一個）", ["對話裡的卡片與一則、兩頁、左側開關", "跟 AI 的回答排在同一個對話裡"], MAN, size=10.5)
arrow(s, 2.8, 4.15, 3.4, 4.15)
arrow(s, 8.6, 4.15, 9.2, 4.15)
box(s, 0.4, 5.1, 6.1, 1.25, "共用：人改的文件", ["讀法檔（怎麼讀調度系統）、資料地圖（欄位算哪一種東西）、流程卡（工作包叫什麼、什麼時候結束）、事件字典",
                                               "推來的事件表（Excel）只有背景用"], DOC, size=10.5)
box(s, 6.85, 5.1, 6.1, 1.25, "AI（④a 接上了）", ["推來的一件：卡片上的題目程式先查好、AI 一次答、程式核對，接在那一題下面",
                                                  "定期檢查用說的加一項、「自己寫一句」還沒做（④b）"], AI, size=10.5, tint=0.92)
arrow(s, 6.0, 4.75, 6.0, 5.1, color=DOC, dash=True)
code(s, [("build", "背景在哪裡建（網頁伺服器第一次用時）"), ("tick", "每秒一圈")])

s = content("架構圖（二）：背景監看裡面有哪幾塊", sub="四支程式在 agent_core/background/；判斷用的資料在 skills_system/rmf_dispatch/（人改）；存檔在 logs/；網頁在 web_app/")
for k, (head, say) in enumerate(((f"推來的事件表（{os.path.basename(TB['file'])}）", "哪幾種算、白話、要確認的、壓住"),
                                 ("讀法檔（rmf.service.json）", "checks：內建看哪一個清單；check_add：新增一項能選的"), ("資料地圖（MAP.md）", f"robot 算{LINK['robot']}、station 算{LINK['station']}…"),
                                 ("流程卡（FLOWS.md）", "工作包叫什麼、什麼時候結束"), ("事件字典（dictionary.json）", "每一種事件的意思、哪一部分"))):
    box(s, 0.4 + k * 2.53, 1.5, 2.38, 0.95, head, [say], DOC, size=9.5, tint=0.88)
box(s, 0.4, 2.95, 2.3, 2.55, "調度系統", [], SYS, tint=0.75)
box(s, 0.55, 3.45, 2.0, 0.85, "事件資料庫", ["照編號往後讀、每秒"], SYS, size=9.5, tint=0.55)
box(s, 0.55, 4.45, 2.0, 0.85, f"「{CHK['label']}」", [f"{VIEW['get']}、每 {CHK['every']} 秒"], SYS, size=9.5, tint=0.55)
rect(s, 3.1, 2.95, 6.1, 2.55, PRO, 0.93, line=PRO)
note(s, 3.2, 3.0, 5.9, 0.3, "背景監看（agent_core/background/）", size=11.5, color=PRO, bold=True)
box(s, 3.3, 3.4, 1.75, 1.9, "track.py", ["每秒一圈（Service）", "照順序叫右邊兩支", "開關在這裡"], PRO, size=9.5, tint=0.8)
box(s, 5.45, 3.4, 3.55, 0.85, "checks.py　定期檢查", ["內建的與你加的：讀、比、寫一則"], PRO, size=9.5, tint=0.8)
box(s, 5.45, 4.45, 3.55, 0.85, "watch.py　推來的事件", ["對表、合成一件、看結束、通知"], PRO, size=9.5, tint=0.8)
arrow(s, 5.05, 3.82, 5.45, 3.82, color=PRO)
arrow(s, 5.05, 4.87, 5.45, 4.87, color=PRO)
arrow(s, 7.2, 4.25, 7.2, 4.45, color=PRO)
note(s, 7.3, 4.2, 1.7, 0.25, "清單上的東西", size=8.5, color=PRO)
arrow(s, 6.0, 4.45, 6.0, 4.25, color=PRO)                     # 推來的一件多了東西：叫你加的看一次
note(s, 6.1, 4.2, 1.15, 0.25, "推來時看一次", size=8.5, color=PRO)
arrow(s, 2.55, 4.87, 3.3, 4.87, color=SYS)
arrow(s, 2.55, 3.87, 3.3, 3.87, color=SYS)
for k in range(5):                                  # 人改的五份：一條線接起來，程式讀（網頁「推來的事件」那一頁也讀 Excel：寫錯的列）
    seg(s, 1.59 + k * 2.53, 2.45, 1.59 + k * 2.53, 2.68, color=DOC, dash=True)
seg(s, 1.59, 2.68, 1.59 + 4 * 2.53, 2.68, color=DOC, dash=True)
arrow(s, 6.15, 2.68, 6.15, 2.95, color=DOC, dash=True)
arrow(s, 11.2, 2.68, 11.2, 2.95, color=DOC, dash=True)
note(s, 6.25, 2.68, 2.8, 0.26, "程式照這幾份判（人改）", size=8.5, color=DOC)
note(s, 11.3, 2.68, 1.6, 0.26, "那一頁讀 Excel", size=8.5, color=DOC)
box(s, 9.6, 2.95, 3.35, 2.55, "網頁（web_app/）", [f"對話裡的卡片、一則（index.html 每 {POLL:g} 秒讀）", "「推來的事件」「定期檢查」兩頁", "/check、/check add（commands.py）",
                                                "左側兩個開關（存在 logs/settings.json）"], MAN, size=9.5)
arrow(s, 9.2, 4.2, 9.6, 4.2)
box(s, 3.1, 5.8, 6.1, 1.05, "存檔（logs/）", ["pushed/<領域>/state.json：讀到哪、開著與今天的每一件；結束的另寫 <日期>.jsonl", "checks/<領域>/：state.json 每一項上一次看到的、對話裡的那幾則；added.json 你加的"],
    SAVE, size=9.5)
arrow(s, 6.15, 5.5, 6.15, 5.8, color=SAVE)
box(s, 9.6, 5.8, 3.35, 1.05, "可以調的數字（config.py）", [f"合在一起 {N['merge']} 秒、等 {N['wait']} 秒、更新隔 {N['update']} 秒、收起來 {N['quiet']} 秒、對話最多 {N['chat']} 件"],
    T.TEXT_2, size=9.5, tint=0.9)
box(s, 0.4, 5.8, 2.3, 1.05, "pushed_ai.py（④a）", ["先查、叫 AI 一次、核對；track.py 另一條線叫它"], AI, size=9.5, tint=0.92)
code(s, [("tick", "每秒一圈"), ("wire", "推來的事件接上清單、推來時看一次"), ("s_pushed", "網頁讀推來的事件"), ("s_checks", "網頁讀定期檢查")])

s = content("每一秒做什麼：一圈的順序", sub=f"網頁伺服器開著就在背景每 {N['tick']:g} 秒跑一圈；三件事照順序做完、存檔，網頁另外每 2 秒來讀一次")
steps = [("每 1 秒", "背景的一圈開始", T.TEXT_2), ("① 追蹤", "你設的提醒（到了、做完）", PRO), (f"② 定期檢查", f"到時間的那幾項讀一次（內建「{CHK['label']}」每 {CHK['every']} 秒；你加的照各自的秒數）", PRO),
         ("③ 推來的事件", "讀新的紀錄 → 一筆一筆對表、合 → 看結束 → 該不該說", PRO), ("存檔", "變了才寫（logs/）", SAVE)]
for k, (head, say, color) in enumerate(steps):
    x = 0.4 + k * 2.55
    box(s, x, 1.7, 2.2, 1.45, head, [say], color, size=10.5, tint=0.85 if color != T.TEXT_2 else 0.9)
    if k:
        arrow(s, x - 0.35, 2.42, x, 2.42)
note(s, 0.4, 3.22, 12.5, 0.3, "存好之後，下一秒再一圈（上一圈花了多久就少等多久）", size=9.5)
box(s, 0.4, 3.6, 5.4, 1.3, f"網頁每 {POLL:g} 秒來讀（不進對話的鎖）", ["推來的事件的狀態（/api/pushed/state）→ 卡片、左邊的件數", "定期檢查的狀態（/api/checks/state）→ 一則、那一頁"], MAN, size=10.5)
box(s, 6.2, 3.6, 6.75, 1.3, "為什麼定期檢查排在推來的事件前面", ["推來的事件要用剛讀到的清單判「車恢復了沒」；同一圈先讀清單，再看結束，才不會慢一圈"], PRO, size=10.5, tint=0.9)
for k, (head, say, color) in enumerate((("讀不到怎麼辦", "資料庫斷了、清單讀不到：記下原因（那一頁看得到）、下一秒再試；不把「讀不到」當成「都解除了」。", MAN),
                                        ("跟 AI 分開", "背景有自己的鎖：AI 在回答你的時候，這一圈照樣跑，通知照樣出。", SAVE),
                                        ("開關關著", "照樣讀、照樣合、照樣比，只是不在對話裡說；打開時不補發，說一次「關著的時候來了幾件」。", T.TEXT_2))):
    box(s, 0.4 + k * 4.2, 5.2, 4.0, 1.55, head, [say], color, size=10.5, tint=0.9)
code(s, [("tick", "一圈"), ("tick_checks", "② 定期檢查"), ("tick_watch", "③ 推來的事件"), ("cfg_tick", "每幾秒")])

# ---------------------------------------------------------------- 二、走一次
section_mark("二、走一次：車斷線")
divider("二、走一次：車斷線", [f"「{C['title']}」", "模擬的調度系統錄的一段，照現在的程式重播（兩個開關都開著）：每一站調度系統寫了什麼、程式怎麼判、網頁上看到什麼"])

s = content("這一段發生了什麼：四條線放在一起看", sub=f"上面是調度系統寫的；下面三條是程式做的、人看到的。時間照重播（一筆紀錄寫進資料庫之後約 {C['seen_sec']:g} 秒程式讀得到）")
t0 = NAMED["t"][:5] + ":00"                          # 從第一筆那一分鐘的 0 秒起
span = secs(t0, ENDED["t"]) + 15
X0, X1 = 2.4, 12.85


def tx(t):
    return X0 + (X1 - X0) * secs(t0, t) / span


lanes = [("調度系統寫的", SYS, 1.5, 1.28), ("定期檢查", PRO, 2.9, 0.82), ("推來的事件", PRO, 3.84, 1.25), ("網頁的對話", MAN, 5.21, 1.2)]
for name, color, y, h in lanes:
    rect(s, 0.4, y, 12.55, h, color, 0.93)
    note(s, 0.5, y + 0.05, 1.8, 0.4, name, size=11, color=color, bold=True)
for m in range(0, span + 1, 30):
    x = X0 + (X1 - X0) * m / span
    sec = int(t0[:2]) * 3600 + int(t0[3:5]) * 60 + m
    note(s, x - 0.35, 6.48, 0.7, 0.22, f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}", size=8, align=PP_ALIGN.CENTER)


def mark(t, y, label, color, row=0):
    x, w = tx(t), 0.62 + 0.12 * len(label)          # 標籤的寬度跟著字數
    rect(s, x - 0.04, y, 0.08, 0.08, color, 0.0, radius=0.5)
    text(s, min(x - 0.06, 12.92 - w), y + 0.1 + row * 0.4, w, 0.42, [[(t[3:] + " ", {"size": 8, "bold": True, "color": color}), (label, {"size": 8})]],
         margin=0.02, check=False, spacing=0.95)


sys_marks = [(NAMED["t"], "送出工作包"), (FIRST["t"], f"{BOT} 斷線（{sum(1 for e in JOINS if e['t'] == FIRST['t']) + sum(1 for o in OTHERS if o['t'] == FIRST['t'])} 筆 WARN）")]
sys_marks += [(e["t"], {"DST_ROBOT_EVICTED": "除名", "ORC_RECONNECT_ASSUMED_DONE": "回來、當成做完"}.get(e["code"], e["code"])) for e in JOINS[2:]]
sys_marks += [(DONE["t"], "工作包完成")]
for k, (t, label) in enumerate(sys_marks):
    mark(t, 1.86, label, SYS, row=k % 2)
for k, e in enumerate(CHECKS):
    mark(e["t"], 3.25, f"多了 {BOT}" if e["new"] else f"解除 {BOT}", PRO, row=0)
inc_marks = [(OPENED["t"], "開一件")] + [(e["read"], "併進去") for e in JOINS[2:]] + [(GONE["t"], "記下清單上不在了"), (ENDED["t"], "結束")]
for k, (t, label) in enumerate(sorted(inc_marks)):
    mark(t, 4.2, label, PRO, row=k % 2)
for k, e in enumerate(NOTICES):
    mark(e["t"], 5.57, f"第 {e['version']} 版" + ("：結束了" if e["status"] != "open" else ""), MAN, row=k % 2)
code(s, [("w_row", "一筆一筆對、合"), ("c_look", "定期檢查比"), ("w_notify", "什麼時候說")])


def station_head(s, y, no, t):
    pin(s, 0.62, y + 0.25, no, 0.4)
    note(s, 0.35, y + 0.5, 0.95, 0.3, t, size=10.5, color=MAN, bold=True, align=PP_ALIGN.CENTER)


def heads(s):
    for x, w, label, color in ((1.35, 3.4, "發生了什麼（調度系統寫的）", SYS), (4.9, 4.45, "程式怎麼判（讀了哪一份）", PRO), (9.5, 3.45, "寫了什麼", MAN)):
        note(s, x, 1.45, w, 0.3, label, size=10.5, color=color, bold=True)


def station(s, y, h, no, t, what, how, out, size=10):
    station_head(s, y, no, t)
    text(s, 1.35, y, 3.4, h, what, size=size, fill=SYS, tint=0.86, margin=0.1, after=2, name=f"站{no}發生")
    text(s, 4.9, y, 4.45, h, how, size=size, fill=PRO, tint=0.9, margin=0.1, after=2, name=f"站{no}判")
    text(s, 9.5, y, 3.45, h, out, size=size, fill=MAN, tint=0.92, margin=0.1, after=2, name=f"站{no}寫")


def r(t, **o):
    return (t, o)


rep = ROWS[FIRST["n"]]
stall = joined("RSM_STALLED") if any(e["code"] == "RSM_STALLED" for e in JOINS) else JOINS[1]
s = content(f"走一次（一）：送出工作包、{BOT} 斷線 → 開一件", sub="INFO 不算推來，但程式會學起來；WARN 照推來的事件表判：「是」開一件，「否」只附上")
heads(s)
station(s, 1.8, 2.05, 1, NAMED["t"],
        [[r(f"{NAMED['code']}（{NAMED['level']}）", bold=True)], [r(f"網頁送出工作包，{NAMED['field']}＝「{NAMED['name']}」（{len(C['stops'])} 站：{'、'.join(C['stops'])}）")]],
        [[r("等級是 INFO：不算推來。", bold=True)], [r(f"可是流程卡寫了：工作包的名字在「送出」那一筆的 {FLOW['label'][1]} 欄——學起來。")],
         [r("之後說到這一包都寫名字，不寫一長串編號。", color=T.TEXT_2)]],
        [[r("記在存檔裡：", bold=True)], [r(f"這一包叫「{NAMED['name']}」")]])
other_now = [o for o in OTHERS if o["t"] == FIRST["t"]]
station(s, 4.05, 2.8, 2, FIRST["t"],
        [[r("同一秒四筆 WARN：", bold=True)], [r(f"{FIRST['code']}：{FIRST['plain']}")], [r(f"{stall['code']}：{stall['plain']}")],
         [r("、".join(o["code"] for o in other_now) + "：交通層重新排程", color=T.TEXT_2)]],
        [[r(f"{FIRST['code']}：表上第 {FIRST['n']} 列「{yes(FIRST['n'])}」→ 沒有開著的件 → ⑤ 開新的一件", bold=True)],
         [r(f"{stall['code']}（{ROWS[stall['n']]['cond']}）：第 {stall['n']} 列「{yes(stall['n'])}」→ ② 說到同一台車 {BOT} → 附上")],
         [r("、".join(f"第 {o['n']} 列" for o in other_now) + "「否」、說不到哪台車或哪個站 → 只算次數，不進這一件")],
         [r(f"說到的東西照資料地圖找：robot 算{LINK['robot']}、resource 算{LINK['resource']}（{FIRST['read']} 讀到）", color=T.TEXT_2)]],
        [[r(f"{OPENED['t']} 開著的一件：", bold=True)], [r(f"{'、'.join(stall['things'])}，合成 2 筆")], [r(f"還不說：等 {N['wait']} 秒，同時來的先合好", color=T.TEXT_2)]])
code(s, [("w_name", "學名字"), ("w_level", "INFO 不推"), ("w_match", "對表"), ("r2", "② 同一個東西"), ("r5_start", "⑤ 開新的一件")])

c1, c2 = CHECKS
s = content(f"走一次（二）：清單也列上 {BOT} → 等 {N['wait']} 秒，出第一則", sub=f"定期檢查每 {CHK['every']} 秒讀一次調度系統的「{CHK['label']}」；推來的事件記下「這一件說到的車在清單上」")
heads(s)
station(s, 1.8, 2.35, 3, c1["t"],
        [[r(f"「{CHK['label']}」清單（{VIEW['get']}）多了一件", bold=True)], [r(f"調度系統自己算的：{BOT} 離線、等人處理")]],
        [[r(f"每 {CHK['every']} 秒讀一次、照每一件的 key 跟上一次比：多了 1 件 → 寫一則（程式寫的，不叫 AI）", bold=True)],
         [r(f"這一件說到車 {BOT}（讀法檔 checks 一節的 objects：{'、'.join(f'{k}＝{v}' for k, v in CHK['objects'].items())}）→ 推來的事件那一件記下：車 {BOT} 在清單上")]],
        [[r("對話裡一則：", bold=True)]] + [[r(x)] for x in c1["text"].split("\n")], size=9.5)
v1 = NOTICES[0]
station(s, 4.35, 2.5, 4, v1["t"],
        [[r("（這一秒沒有新的紀錄）", color=T.TEXT_2)]],
        [[r(f"看到第一筆是 {OPENED['t']}，等滿 {N['wait']} 秒 → 說第一則", bold=True)],
         [r("為什麼要等：斷線時同一秒常常好幾筆一起來，先合好再說，不要一筆一則")],
         [r("卡片照表上寫的：白話（發生了什麼）、要確認的（預設問題）", color=T.TEXT_2)]],
        [[r(f"對話裡出卡片（第 {v1['version']} 版）：", bold=True)], [r(f"標題：{v1['title']}")]] + [[r(x)] for x in v1["lines"]]
        + [[r(f"要確認的：{v1['asks'][0]}", color=T.TEXT_2)]], size=9.5)
code(s, [("c_compare", "跟上一次比"), ("c_line", "寫一則"), ("w_mark", "記下在清單上"), ("n_first", "第一則等幾秒")])

ev, back = joined("DST_ROBOT_EVICTED"), joined("ORC_RECONNECT_ASSUMED_DONE")
v2, v3 = notice_after(ev["read"]), notice_after(back["read"])
s = content("走一次（三）：除名、清單解除、回來 → 都併進同一件", sub=f"說到同一台車的都併進來；清單上的 {BOT} 不見了先記下來，還不結束")
heads(s)
prev = JOINS[1]["t"]
station(s, 1.8, 1.6, 5, ev["t"],
        [[r(f"{ev['code']}（WARN）", bold=True)], [r(ev["plain"])]],
        [[r(f"表上第 {ev['n']} 列「{yes(ev['n'])}」→ ② 同一台車 {BOT}，上一筆 {secs(prev, ev['t'])} 秒前（{N['merge']} 秒內）→ 併進去", bold=True)],
         [r(f"內容變了、離上一則超過 {N['update']} 秒 → 更新", color=T.TEXT_2)]],
        [[r(f"{v2['t']} 卡片更新（第 {v2['version']} 版）多一行：", bold=True)]] + [[r(x)] for x in v2["added"]], size=9.5)
station(s, 3.5, 1.6, 6, c2["t"],
        [[r(f"「{CHK['label']}」清單上的 {BOT} 不見了", bold=True)], [r(f"{BOT} 回來了（調度系統不再列它）")]],
        [[r(f"定期檢查：少了 {GONE_N} 件 → 寫一則「解除」", bold=True)],
         [r(f"推來的事件：記下「清單上都不在了（{GONE['gone']}）」——還不結束，再等 {N['merge']} 秒，讓跟著記的先合進來")]],
        [[r("對話裡一則：", bold=True)]] + [[r(x)] for x in c2["text"].split("\n")[1:]], size=9.5)
station(s, 5.2, 1.65, 7, back["t"],
        [[r(f"{back['code']}（WARN）", bold=True)], [r(back["plain"])]],
        [[r(f"第 {back['n']} 列「{yes(back['n'])}」→ ② 同一台車 {BOT} → 併進去，多了{'、'.join(x for x in back['things'] if x not in v2['things'])}", bold=True)],
         [r(f"這一次上一筆只隔 {secs(ev['t'], back['t'])} 秒；就算超過 {N['merge']} 秒，{BOT} 在清單上出現過，這一件結束之前都算同一件（#188）", color=T.TEXT_2)]],
        [[r(f"{v3['t']} 更新（第 {v3['version']} 版）多一行：", bold=True)]] + [[r(x)] for x in v3["added"]], size=9.5)
code(s, [("r2", "② 同一個東西"), ("r188", "清單上出現過（#188）"), ("w_gone", "記下都不在了"), ("n_again", "什麼時候更新")])

v4, v5 = notice_after(DONE["t"]), NOTICES[-1]
s = content(f"走一次（四）：工作包完成 → 再等 {N['merge']} 秒，說「結束了」", sub="結束要等兩件事：說到的東西都好了（工作包完成、清單上不在了），之後 60 秒沒有新的")
heads(s)
station(s, 1.8, 1.85, 8, DONE["t"],
        [[r(f"{DONE['code']}（INFO）", bold=True)], [r(f"{DONE['thing']}{DONE['say']}")]],
        [[r(f"流程卡：工作包的最後一步「{FLOW['done']['say']}」（{'、'.join(FLOW['done']['codes'])}）→ 學起來：這一件裡的工作包結束了", bold=True)],
         [r("INFO 不開新的一件，但會改這一件的內容", color=T.TEXT_2)]],
        [[r(f"{v4['t']} 更新（第 {v4['version']} 版）多一行：", bold=True)]] + [[r(x)] for x in v4["added"]], size=9.5)
station(s, 3.8, 2.2, 9, ENDED["t"],
        [[r("（沒有新的紀錄）", color=T.TEXT_2)]],
        [[r(f"清單上都不在了（{GONE['gone']}）、工作包也完成了（{DONE['t']}），之後 {N['merge']} 秒沒有新的 → 結束", bold=True)],
         [r("結束的那一則寫為什麼結束；整件（每一筆、為什麼合在一起）寫進當天的紀錄", color=T.TEXT_2)]],
        [[r(f"最後一則（第 {v5['version']} 版）：", bold=True)], [r(f"結束：{v5['end']}")], [r("存檔：logs/pushed/<領域>/<日期>.jsonl", color=T.TEXT_2)]], size=9.5)
late = [o for o in OTHERS if o["t"] != FIRST["t"]]
text(s, 1.35, 6.1, 11.6, 0.82, [[("沒進這一件的：", {"size": 10, "bold": True}),
                                 ("、".join(dict.fromkeys(o["t"] for o in late)) + " 各有 " + "、".join(f"{c}（第 {n} 列「否」）" for c, n in dict.fromkeys((o["code"], o["n"]) for o in late))
                                  + "——說不到哪台車或哪個站：只算次數（那一頁看得到今天幾次）", {"size": 10})]],
     fill=T.TEXT_2, tint=0.93, margin=0.1, name="沒進這一件的")
code(s, [("w_ended", "學到結束"), ("end_listed", f"清單上不在了＋{N['merge']} 秒"), ("end_objects", f"對象都結束＋{N['merge']} 秒"), ("w_archive", "寫進當天的紀錄")])

s = content("網頁上看到的：同一張卡片從第一則更新到結束", sub="docs/harness說明/web_back.py 拿同一段重播進真的網頁拍的（左：第一則出來之後；右：結束之後）。三頁怎麼看：harness 系統說明〈網頁怎麼用（四）～（六）〉")
CROP = (236, 128, 893, 720)
for k, (name, label, pins) in enumerate((("網頁_第一則.png", f"{v1['t']} 之後：第一則", [(1, 247, 186), (2, 247, 286), (3, 247, 345), (4, 247, 382)]),
                                         ("網頁_結束.png", f"{v5['t']} 之後：結束了", [(1, 247, 286), (2, 247, 437), (3, 247, 510), (4, 247, 641)]))):
    x, y, w = 0.4 + k * 6.35, 1.75, 4.75
    h = w * (CROP[3] - CROP[1]) / (CROP[2] - CROP[0])
    note(s, x, 1.42, w, 0.3, label, size=11, color=MAN, bold=True)
    s.shapes.add_picture(crop(name, CROP), Inches(x), Inches(y), Inches(w), Inches(h))
    rect(s, x, y, w, h, line=T.TEXT_2, lw=0.5)
    k_ = w / (CROP[2] - CROP[0])
    for no, px, py in pins:
        pin(s, x + (px - CROP[0]) * k_, y + (py - CROP[1]) * k_, no, 0.28)
NOTE_L = [(1, f"定期檢查：清單多了 {NEW_N} 件（{c1['t']}）"), (2, "卡片的第一行：開著、合成幾筆、說到哪些東西"), (3, "每一筆一行（表上「否」的標「附上」）"),
          (4, "要確認的：Excel 寫的問題（自動推播開著時交給 AI 答，接在每一題下面）")]
NOTE_R = [(1, f"同一張卡片原地更新，到第 {v5['version']} 版寫「結束了」"), (2, f"工作包{FLOW['done']['say']}（流程卡的最後一步）"), (3, "結束：為什麼結束"),
          (4, f"清單解除那一則（{c2['t']}）：卡片 {v1['t']} 就出來了，之後原地更新，所以在它上面")]
for k, notes_ in enumerate((NOTE_L, NOTE_R)):
    x = 5.2 if k == 0 else 11.55
    text(s, x, 1.75, 1.4 if k else 1.45, 4.3, [[(NUM[no - 1] + " ", {"size": 10, "bold": True, "color": MAN}), (say, {"size": 9.5})] for no, say in notes_],
         margin=0.04, after=6, name="標號說明")
code(s, [("h_card", "卡片怎麼畫"), ("h_checks", "一則怎麼畫"), ("n_chat", "對話裡最多幾件")])

# ---------------------------------------------------------------- 三、規則
section_mark("三、規則：流程圖")
divider("三、規則：流程圖", ["一筆紀錄進來之後 → 什麼時候說、什麼時候結束 → 定期檢查怎麼比、你加的兩種 → 兩支怎麼接起來（清單判恢復、推來時馬上看一次）",
                           "每一個菱形是程式判的一個問題；旁邊灰字是車斷線那一段走到這裡的例子"])

s = content("推來的事件（一）：一筆紀錄進來之後", sub="左邊三關決定算不算；算的照右邊五條由上往下找要併進哪一件，找到就停（每一次併進去都記為什麼）")
box(s, 0.4, 1.55, 3.3, 0.7, "新的一筆紀錄", ["照編號往後讀（每秒），不漏、不重複"], T.TEXT_2, size=9.5, tint=0.9)
diamond(s, 0.4, 2.5, 3.3, 0.95, "等級是 WARN 或 ERROR？")
diamond(s, 0.4, 3.75, 3.3, 0.95, "推來的事件表上有這一種？")
box(s, 0.4, 5.0, 3.3, 1.2, "找它說到的東西", [f"資料地圖：robot 算{LINK['robot']}、station 算{LINK['station']}、package 算{LINK['package']}；{FLOW['repeat']}換成它是哪一包（學過的）"],
    PRO, size=9.5)
for y1, y2 in ((2.25, 2.5), (3.45, 3.75), (4.7, 5.0)):
    arrow(s, 2.05, y1, 2.05, y2)
note(s, 2.1, 3.45, 0.5, 0.25, "是", size=9, color=PRO, bold=True)
note(s, 2.1, 4.7, 0.5, 0.25, "有", size=9, color=PRO, bold=True)
box(s, 4.05, 2.55, 3.05, 0.9, "不是：不推，只學起來", [f"工作包叫什麼、工作項是哪一包、結束了沒（例：{NAMED['t']} 送出、{DONE['t']} 完成）"], T.TEXT_2, size=9, tint=0.9)
box(s, 4.05, 3.8, 3.05, 0.9, "沒有：不算", [f"那一頁列在「還沒選的」（{TB['unselected']} 種）；要算就在 Excel 加一列"], T.TEXT_2, size=9, tint=0.9)
arrow(s, 3.7, 2.97, 4.05, 2.97)
arrow(s, 3.7, 4.22, 4.05, 4.22)
seg(s, 3.7, 5.6, 7.27, 5.6)                         # 找到東西之後 → 右邊的五條（繞過中間兩格）
seg(s, 7.27, 5.6, 7.27, 2.03)
arrow(s, 7.27, 2.03, 7.45, 2.03)
RULES = [("① 被壓住？", "開著的一件裡有一筆，Excel 的「壓住」寫到這一種",
          f"例：第 {PRESS['n']} 列 {PRESS['code']} 開著時，{PRESS['press'][0]} 等 {len(PRESS['press'])} 種都壓進那一件" if PRESS else "（表上還沒有寫壓住的列）"),
         ("② 同一個東西？", f"說到同一台車、同一個工作包或同一個站，而且：最後一筆在 {N['merge']} 秒內，或那個工作包還沒結束，或在清單上出現過",
          f"例：{stall['t']} 第 {stall['n']} 列（否）同一台車 {BOT} → 附上"),
         ("③ 沒有東西：同一部分？", f"字典裡寫的同一部分、{N['merge']} 秒內",
          f"例：一件裡有「{PART}」的一筆，又來一筆同一部分、說不到東西的 → 附進去" if PART else "例：同一部分、說不到東西的一筆 → 附進去"),
         ("④ 同時同一種？", f"{N['wait']} 秒內開的一件、開的那一筆是表上同一列", f"例（量到的）：「{SAME[:34]}{'…' if len(SAME) > 34 else ''}」" if SAME else "（錄好的幾段還沒有）"),
         ("⑤ 都不是", "表上「是」→ 開新的一件；「否」→ 先放著，之後 60 秒內開的一件說到同一個東西就拉進去", f"例：{FIRST['t']} 第 {FIRST['n']} 列（是）→ 開一件")]
for k, (head, say, eg) in enumerate(RULES):
    y = 1.55 + k * 1.07
    text(s, 7.45, y, 5.5, 0.97, [[(head, {"size": 11, "bold": True, "color": PRO}), ("　" + say, {"size": 9.5})], [(eg, {"size": 9, "color": T.TEXT_2})]],
         fill=PRO, tint=0.9 if k < 4 else 0.82, margin=0.08, after=2, name=head)
    if k < 4:
        arrow(s, 10.2, y + 0.97, 10.2, y + 1.07)
code(s, [("w_level", "WARN、ERROR"), ("w_match", "對表"), ("w_things", "找東西"), ("w_find", "①～④"), ("r5_loose", "⑤ 否先放著")])

s = content("推來的事件（二）：什麼時候說、什麼時候結束", sub=f"說：第一筆之後等 {N['wait']} 秒，之後內容變了、離上一則至少 {N['update']} 秒才更新（跟業界的告警分組一樣：先等一下、再限制多久更新一次）")
X0, X1 = 1.1, 12.6
span2 = secs(OPENED["t"], ENDED["t"])


def tx2(t):
    return X0 + (X1 - X0) * secs(OPENED["t"], t) / span2


rect(s, X0, 2.25, X1 - X0, 0.12, PRO, 0.6)
note(s, 0.4, 2.12, 0.7, 0.4, "一件", size=10, color=PRO, bold=True)
for e in NOTICES:
    x = tx2(e["t"])
    pin(s, x, 2.31, e["version"], 0.34)
    note(s, x - 0.6, 1.62, 1.2, 0.3, e["t"], size=9, align=PP_ALIGN.CENTER, color=MAN, bold=True)
for e in JOINS:
    x = tx2(e["read"]) if secs(OPENED["t"], e["read"]) >= 0 else tx2(OPENED["t"])
    rect(s, x - 0.05, 2.62, 0.1, 0.1, SYS, 0.0, radius=0.5)
note(s, X0, 2.78, 11.5, 0.3, f"灰點：併進來的那幾筆（{len(JOINS)} 筆）；紅圈：對話裡的第幾版（{len(NOTICES)} 版）——第 1 版等了 {secs(OPENED['t'], NOTICES[0]['t'])} 秒；之後每一版都是內容變了才換",
     size=9.5)
END_RULES = [("對象都結束了", f"這一件說到的工作包都到了流程卡的最後一步或「結束」那幾種（{'、'.join(FLOW['ends'].values())}），之後 {N['merge']} 秒沒有新的", "結束", PRO),
             (f"清單上的都不在了", f"說到的東西在「{CHK['label']}」清單上出現過、後來都不在了（車恢復、處置完了），之後 {N['merge']} 秒沒有新的（#185）", "結束", PRO),
             ("太久沒有新的", f"{N['quiet']} 秒（{N['quiet'] // 60} 分鐘）沒有新的紀錄；還沒結束的工作包照實寫「還沒有記到結束」", "收起來", T.TEXT_2)]
text(s, 0.4, 3.25, 12.5, 0.35, [[("什麼時候結束（三選一，先到的算）", {"size": 12.5, "bold": True})]], margin=0.02, check=False)
for k, (head, say, out, color) in enumerate(END_RULES):
    x = 0.4 + k * 4.2
    box(s, x, 3.65, 4.0, 1.55, head, [say], color, size=10, tint=0.9)
    chip(s, x + 1.2, 5.3, 1.6, 0.42, out, color, 11)
text(s, 0.4, 5.95, 12.55, 0.85, [[("車斷線那一段：", {"size": 10.5, "bold": True}), (f"清單上 {GONE['gone']} 就不在了，工作包 {DONE['t']} 完成；兩件都好了之後等 {N['merge']} 秒，{ENDED['t']} 結束。", {"size": 10.5})],
                                 [("對話裡最多 ", {"size": 10}), (f"{N['chat']} 件", {"size": 10, "bold": True}),
                                  ("開著的（排優先：有 ERROR 的、系統層的、Excel 寫了會進「要人處理」清單的、開得早的）；其他的寫「還有幾件」，到「推來的事件」那一頁看。", {"size": 10})]],
     fill=T.TEXT_2, tint=0.94, margin=0.1, name="例與上限")
code(s, [("n_first", "第一則"), ("n_again", "更新"), ("end_objects", "對象都結束"), ("end_listed", "清單上不在了"), ("end_quiet", "收起來"), ("w_rank", "排優先")])

s = content("定期檢查：每一項怎麼看、怎麼比", sub=f"一項＝看什麼（讀法檔的一個查法）＋多久一次＋什麼時候說；現在內建一項「{CHK['label']}」（讀法檔的 checks 一節，人改）；你加的走同一圈（下兩張）")
row1 = [("box", "每一秒（同一圈）", "背景的一圈叫到定期檢查", T.TEXT_2), ("dia", f"到時間了？", f"每 {CHK['every']} 秒", PRO),
        ("box", "讀清單", f"{VIEW['get']}（跟問的時候查的同一套讀法）", PRO), ("dia", "讀得到？", "", PRO), ("box", "拿掉不算的", f"{'、'.join(CHK['skip'])}（只是告知的，例：移位避讓中）", PRO)]
row2 = [("box", "對話裡說一則", "開關開著；關著只在那一頁", MAN), ("dia", "開關開著？", "", PRO), ("box", "寫一則（程式寫的）", "幾點、多了幾件、解除幾件，每一件一行", PRO),
        ("dia", "有變化？", "", PRO), ("box", "跟上一次比", "照每一件的 key：多了＝新的、少了＝解除", PRO)]
exits1 = {1: "還沒：下一秒再看", 3: "讀不到：記原因（那一頁看得到），不當成「都解除了」"}
exits2 = {1: "關著：只在那一頁，打開時說一次關著時幾件", 3: "沒有：記「沒有變」"}
bw, gap = 2.05, 0.56
for row, y, exits, rtl in ((row1, 1.65, exits1, False), (row2, 4.25, exits2, True)):
    for k, (kind, head, say, color) in enumerate(row):
        x = 0.4 + k * (bw + gap)
        if kind == "dia":
            diamond(s, x, y, bw, 1.05, head + (f"\n{say}" if say else ""), color, size=10)
        else:
            box(s, x, y, bw, 1.05, head, [say], color, size=9, tint=0.85 if color != T.TEXT_2 else 0.9)
        if rtl and k < len(row) - 1:                    # 第二排由右往左走
            arrow(s, x + bw + gap, y + 0.52, x + bw, y + 0.52)
        elif not rtl and k:
            arrow(s, x - gap, y + 0.52, x, y + 0.52)
        if k in exits:
            box(s, x, y + 1.2, bw, 0.8, "", [exits[k]], T.TEXT_2, size=9, tint=0.92)
            arrow(s, x + bw / 2, y + 1.05, x + bw / 2, y + 1.2, dash=True)
arrow(s, 0.4 + 4 * (bw + gap) + bw / 2, 1.65 + 1.05, 0.4 + 4 * (bw + gap) + bw / 2, 4.25)
note(s, 0.4 + 4 * (bw + gap) + bw / 2 + 0.08, 2.95, 1.0, 1.2, "第一次讀只記下來；之後每一次往下比", size=9, color=PRO)
text(s, 0.4, 6.32, 12.55, 0.62, [[("清單上說到的車、工作包 → 給推來的事件（判那一件說到的東西恢復了沒）。", {"size": 10, "bold": True, "color": PRO}),
                                  (f"車斷線那一段：{c1['t']} 多了 {BOT}（第一次讀是 {C['start']}，之前就在清單上的不算新的），{c2['t']} 解除（列了 {LISTED}）", {"size": 10})]],
     fill=PRO, tint=0.93, margin=0.08, name="給推來的事件")
code(s, [("c_due", "到時間了"), ("c_rows", "讀清單"), ("c_skip", "不算的"), ("c_first", "第一次只記"), ("c_compare", "比"), ("c_line", "寫一則"), ("c_listed", "給推來的事件")])

# 你加的（③b 後半，使用者第九十二次「1.能先依你建議」）：用點的加一項、兩種怎麼判；推來時看一次在「兩支怎麼接起來（二）」
MD = D["mine"]
ADD = {k["thing"]: k for k in D["check_add"]}
KINDS = D["add_kinds"]
IT_NOW = next(x for x in MD["items"] if x["kind"] == "now")
IT_STILL = next(x for x in MD["items"] if x["kind"] == "still")
CAR, PKG = ADD[IT_NOW["thing"]], ADD[IT_STILL["thing"]]
LOOKED, HELD, STEPS = MD["looked"], MD["held"], MD["still"]
SAID = MD["lines"][0] if MD["lines"] else {}
S_SAID = next((x for x in STEPS if x.get("said")), None)
S_GONE = next((x for x in STEPS if x.get("gone")), None)
assert (len(MD["lines"]) == 1 and SAID["check"] == IT_STILL["name"] and len(LOOKED) == 2 and IT_NOW["below"] is not None and S_SAID and S_GONE
        and len(STEPS) >= 4 and STEPS[1]["since"] == S_SAID["since"] and any(h["direct"] for h in HELD) and any(not h["direct"] and h["via"] for h in HELD)), \
    "你加的那兩項跟簡報排的不一樣（照「電量低於多少」與「工作包太久沒動、清單上先不說」排的）：先看 deck_data.py 的 mine"
SHOT_T = plus(SAID["t"], 5)                 # web_add.py 拍卡片與對話的時間點：太久沒動說了那一則之後 5 秒（README 寫的指令）

s = content("定期檢查你加的（一）：用點的加一項，按鈕從哪裡來",
            sub=f"「定期檢查」那一頁按「＋ 新增一項」（對話框打 /check add 也是同一組）。不叫 AI：按鈕都是程式從系統現在的名單與讀法檔列的；"
                f"車斷線那一段一開始（{MD['added']}）真的點了兩項")
text(s, 0.4, 1.42, 12.5, 0.3, [[("■ 黑字＝系統現在的名單（程式讀的）", {"size": 10.5, "bold": True, "color": T.TEXT_1}),
                                ("　　■ 紫字＝讀法檔的 check_add 一節（人改）", {"size": 10.5, "bold": True, "color": DOC}),
                                ("　　■ 藍字＝程式（核對、取名字、config.py 的數字）", {"size": 10.5, "bold": True, "color": PRO})]], margin=0.02, check=False)
CROP_A, CARD_A = (226, 200, 1480, 650), (226, 418, 1482, 580)   # 新增一項的表單；存好之後電量那一張卡片（照 1500×950 量的）
xa, ya, wa = 0.4, 1.85, 7.75
ka = wa / (CROP_A[2] - CROP_A[0])
ha = (CROP_A[3] - CROP_A[1]) * ka
s.shapes.add_picture(crop("網頁_新增一項.png", CROP_A), Inches(xa), Inches(ya), Inches(wa), Inches(ha))
rect(s, xa, ya, wa, ha, line=T.TEXT_2, lw=0.5)
for no, py in ((1, 290), (2, 330), (3, 369), (4, 408), (5, 486), (6, 522), (7, 561)):
    pin(s, xa + (236 - CROP_A[0]) * ka, ya + (py - CROP_A[1]) * ka, no, 0.24)
yc = ya + ha + 0.34
note(s, xa, yc - 0.3, wa, 0.28, f"存起來之後：一項一張卡片（{SHOT_T} 的「定期檢查」那一頁，兩項裡的第一項）", size=10, color=MAN, bold=True)
kc = wa / (CARD_A[2] - CARD_A[0])
hc = (CARD_A[3] - CARD_A[1]) * kc
s.shapes.add_picture(crop("網頁_你加的.png", CARD_A), Inches(xa), Inches(yc), Inches(wa), Inches(hc))
rect(s, xa, yc, wa, hc, line=T.TEXT_2, lw=0.5)
pin(s, xa + (236 - CARD_A[0]) * kc, yc + (450 - CARD_A[1]) * kc, 8, 0.24)
text(s, xa, yc + hc + 0.08, wa, 0.85,
     [[("存在 ", {"size": 9.5}), (f"logs/checks/<領域>/{N['added_name']}", {"size": 9.5, "color": SAVE}),
       ("（一項一筆：看什麼、哪一個、門檻、幾秒、推來時看不看、開關）；對話框打 /check 也列出來；沒有模型也能用。", {"size": 9.5})],
      [(f"第二項「{IT_STILL['name']}」：點「{KINDS['still']}」，東西自動換成{IT_STILL['thing']}；多久算太久、多久看一次用自訂"
        f"（{dur(IT_STILL['minutes'] * 60)}、每 {dur(IT_STILL['every'])}：錄的一段只有幾分鐘）", {"size": 9.5, "color": T.TEXT_2})]],
     size=9.5, margin=0.02, name="存在哪")
NOTES_A = [(1, "看什麼", [(f"「{KINDS['now']}」「{KINDS['still']}」是程式會的兩種", PRO), ("；「自己寫一句」要 AI 看，之後才做（按不下去）", T.TEXT_2)]),
           (2, "哪一種東西", [("、".join(ADD) + "＝讀法檔 check_add 一節寫的，換一個系統改這一節；", DOC),
                           (f"{KINDS['still']}只能選寫了「沒動看哪幾欄」的（現在只有{'、'.join(k['thing'] for k in D['check_add'] if k['still'])}）", PRO)]),
           (3, "哪一個", [(f"「全部的{CAR['thing']}」或 ", PRO), ("、".join(IT_NOW["roster"]), T.TEXT_1),
                       (f"＝系統現在的名單（程式照讀法檔的「{CAR['view_label']}」查法讀的）", PRO)]),
           (4, "看哪一樣、什麼時候說", [("「現況」＝那個查法的狀態欄位；", PRO), ("、".join(CAR["fields"]) + "＝check_add 寫的欄位，寫了能比的（" + "、".join(CAR["below"])
                                                                         + "）才有「低於」", DOC), ("；不選低於就是變了才說", PRO)]),
           (5, "多久看一次", [("、".join(every_text(x) for x in N["add_every"]) + f"或自訂，最少 {N['add_min']} 秒（config.py 的出廠值）", PRO)]),
           (6, "系統推來時", [(f"預設勾著：{IT_NOW['which']} 有事件推來時馬上看一次，結果寫在推來的那一件上、不另外說（〈兩支怎麼接起來（二）〉）", PRO)]),
           (7, "程式寫的", [("每點一下伺服器核對一次、寫成這一句；名字也由程式取，門檻寫在名字裡，同名的不收；按「存起來」才存", PRO)]),
           (8, "卡片", [("「你加的」、開關（關著不看）、現在看、改（從第一次看重來，開關照舊）、移除；「最後一次」＝上一次看到的，「現在」＝那時的值", PRO)])]
yn = 1.85
for no, head, parts_ in NOTES_A:
    pin(s, 8.52, yn + 0.12, no, 0.24)
    text(s, 8.72, yn, 4.25, 0.6, [[(head + "：", {"size": 9.5, "bold": True})] + [(t, {"size": 9.5, "color": c}) for t, c in parts_]],
         size=9.5, margin=0.02, name=f"說明 {no}")
    yn += 0.625
code(s, [("c_options", "列按鈕"), ("c_add", "核對、存"), ("c_words", "取名字與那一句"), ("h_form", "表單"), ("s_change", "網頁的入口"), ("cmd_add", "/check add")])

s = content("定期檢查你加的（二）：兩種怎麼判，車斷線那一段的兩項",
            sub="兩種都是程式讀、程式比，不叫 AI；跟內建的同一圈、各自到時間了才看。灰字與下面的時間軸是一開始加的兩項照現在的程式重播走的")
looks = [x for x in MD["now"] if x["check"] == IT_NOW["name"] and secs(x["t"], ENDED["t"]) >= 0]
vals = sorted({x["last"] for x in looks})
woke_now = next((x["t"] for x in LOOKED if IT_NOW["name"] in x["text"]), "")
box(s, 0.4, 1.5, 6.15, 1.9, f"{KINDS['now']}：照「什麼時候說」",
    ["低於多少：變成低於說一次、回到不低於再說一次；新加的一項第一次看就已經低於也說（寫「第一次看就是」）",
     "變了才說：第一次看只記下來；之後那一樣變了、多了、名單上沒有了才說",
     [(f"這一段：「{IT_NOW['name']}」每 {dur(IT_NOW['every'])}看一次，到 {ENDED['t']} 看了 {len(looks)} 次"
       + (f"都是「{vals[0]}」" if len(vals) == 1 else "：" + "、".join(vals)) + (f"（{woke_now} 那一次是推來時看的）" if woke_now else "") + " → 沒有說過",
       {"size": 9.5, "color": T.TEXT_2})]], PRO, size=10, tint=0.9, name="現況怎麼判")
box(s, 6.8, 1.5, 6.15, 1.9, f"{KINDS['still']}：還沒做完的{PKG['thing']}",
    [f"還沒做完＝{'、'.join(PKG['open'])}；看這幾欄都沒變：{'、'.join(PKG['still'])}（都是讀法檔寫的）",
     "從第一次看到這樣起算，換一步（任一欄變了）重算；超過幾分鐘說一次，同一步只說一次；做完的不再看",
     f"「{CHK['label']}」的清單上有它、或有它相關的東西（讀法檔寫的：{'、'.join(PKG['with'].values())}）→ 系統自己判了，先不說"],
    PRO, size=10, tint=0.9, name="太久沒動怎麼判")
first_, step_ = STEPS[0], STEPS[1]
after_ = [x for x in STEPS[STEPS.index(S_SAID) + 1:] if not x.get("gone")]
assert after_, "說了那一則之後沒有再換一步：先看 deck_data.py 的 mine"
direct = [h for h in HELD if h["direct"]]
via = [h for h in HELD if not h["direct"] and h["via"]]
via_name = PKG["with"].get(via[0]["via"][0], via[0]["via"][0])
t_s, t_e = plus(first_["t"], -4), plus(S_GONE["t"], 4)
XA, XB, Y_AX = 0.9, 12.9, 4.3


def tx4(t):
    return XA + (XB - XA) * secs(t_s, t) / secs(t_s, t_e)


note(s, 0.4, 3.52, 12.5, 0.3, f"時間軸：「{IT_STILL['name']}」每 {dur(IT_STILL['every'])}看一次 {first_['who']}（紅色號碼對到下面的說明）", size=10.5, color=PRO, bold=True)
rect(s, XA, Y_AX - 0.03, XB - XA, 0.06, PRO, 0.6)
in_row = first_["who"] in c1["text"]                      # 清單上那一列一開始也寫了這個工作包
rect(s, tx4(c1["t"]), Y_AX - 0.42, tx4(ev["t"]) - tx4(c1["t"]), 0.24, MAN, 0.55)
note(s, tx4(c1["t"]) + 0.05, Y_AX - 0.43, tx4(ev["t"]) - tx4(c1["t"]) - 0.05, 0.26, f"「{CHK['label']}」清單上那一列：{BOT}" + ("＋這個工作包" if in_row else ""),
     size=8.5, color=T.TEXT_1)
rect(s, tx4(ev["t"]), Y_AX - 0.42, tx4(c2["t"]) - tx4(ev["t"]), 0.24, MAN, 0.75)
note(s, tx4(c2["t"]) + 0.05, Y_AX - 0.43, 4.8, 0.26, f"← 除名（{ev['t']}）之後那一列只寫 {BOT}；{c2['t']} 解除", size=8.5, color=T.TEXT_1)
seg(s, tx4(step_["since"]), Y_AX + 0.22, tx4(plus(step_["since"], IT_STILL["minutes"] * 60)), Y_AX + 0.22, color=T.TEXT_2, width=1)
note(s, tx4(step_["since"]) + 0.1, Y_AX + 0.22, 3.0, 0.24, f"{step_['since']} 起 {dur(IT_STILL['minutes'] * 60)}", size=8.5)
MARKS = [(1, first_["t"]), (2, step_["t"]), (3, c1["t"]), (4, direct[0]["t"]), (5, via[0]["t"]), (6, S_SAID["t"]), (7, after_[0]["t"]), (8, S_GONE["t"])]
for no, t in MARKS:
    pin(s, tx4(t), Y_AX, no, 0.24)
EVENTS_B = [(1, first_["t"], f"第一次看：{first_['who']}還沒做完，從這時起算"),
            (2, step_["t"], f"{changed(first_['parts'], step_['parts'])}：換一步，重算（{step_['since']} 起）"),
            (3, c1["t"], f"{BOT} 上了「{CHK['label']}」清單" + ("（那一列也寫了這個工作包）" if in_row else "")),
            (4, direct[0]["t"], f"滿 {dur(IT_STILL['minutes'] * 60)}：清單上有它 → 先不說（系統自己判了）"),
            (5, "、".join(h["t"] for h in via), f"除名之後那一列只寫 {BOT}：照「{via_name}」認得是同一件 → 先不說（讀法檔沒寫這個關係的話，{via[0]['t']} 就會多說一則）"),
            (6, S_SAID["t"], f"{c2['t']} 清單解除；下一次看：沒變超過 {dur(IT_STILL['minutes'] * 60)}、清單上沒有它也沒有 {BOT} → 說一則「{S_SAID['since']} 起沒變」"),
            (7, "、".join(x["t"] for x in after_), "；".join(changed(a["parts"], b["parts"]) for a, b in zip([S_SAID] + after_, after_)) + "：每次換一步都重算（同一步才只說一次）"),
            (8, S_GONE["t"], "做完了（不在還沒做完的裡）→ 不再看")]
for k, (no, t, say) in enumerate(EVENTS_B):
    x, y = (0.4 if k < 4 else 6.8), 4.78 + (k % 4) * 0.53
    pin(s, x + 0.12, y + 0.13, no, 0.24)
    text(s, x + 0.3, y, 5.85, 0.52, [[(t + "　", {"size": 9.5, "bold": True}), (say, {"size": 9.5})]], size=9.5, margin=0.02, name=f"時間軸 {no}")
code(s, [("c_mine", "看一次、比"), ("c_since", "從幾點起算"), ("c_with", "清單上有它或相關的東西"), ("c_kinds", "讀 check_add 一節")])

s = content("兩支怎麼接起來（一）：清單幫推來的事件判「恢復了沒」", sub="推來的事件只看事件紀錄，不知道車回來了沒；調度系統自己的清單知道——同一圈先讀清單，推來的事件拿來用兩次")
Y_C, Y_P = 2.0, 3.9
X0, X1 = 1.9, 12.7
t_a, t_b = OPENED["t"], ENDED["t"]
sp = secs(t_a, t_b) + 10


def tx3(t):
    return X0 + (X1 - X0) * max(0, secs(t_a, t)) / sp


for y, label, color in ((Y_C, "定期檢查\n（清單）", PRO), (Y_P, "推來的事件\n（一件）", PRO)):
    note(s, 0.4, y - 0.05, 1.4, 0.6, label, size=11, color=color, bold=True)
    rect(s, X0, y + 0.18, X1 - X0, 0.06, color, 0.6)
rect(s, tx3(c1["t"]), Y_C + 0.08, tx3(c2["t"]) - tx3(c1["t"]), 0.26, MAN, 0.55)
note(s, tx3(c1["t"]) + 0.3, Y_C + 0.4, 4.0, 0.3, f"{BOT} 在清單上：{c1['t']}～{c2['t']}", size=9.5, color=MAN, bold=True)
for t, label in ((OPENED["t"], "開一件"), (ev["read"], "除名 併進"), (back["read"], "回來 併進"), (DONE["t"], "工作包完成"), (ENDED["t"], "結束")):
    x = tx3(t)
    rect(s, x - 0.06, Y_P + 0.15, 0.12, 0.12, PRO, 0.0, radius=0.5)
    note(s, x - 0.55, Y_P + 0.35, 1.1, 0.45, f"{t}\n{label}", size=8.5, align=PP_ALIGN.CENTER)
arrow(s, tx3(c1["t"]) + 0.12, Y_C + 0.34, tx3(c1["t"]) + 0.12, Y_P + 0.12, color=MAN)   # 開一件那一圈就記下在清單上
arrow(s, tx3(c2["t"]), Y_C + 0.34, tx3(c2["t"]), Y_P + 0.12, color=MAN)
box(s, 0.4, 5.05, 6.15, 1.75, "用法一：在清單上出現過的，這一件結束之前都算同一件（#188）",
    [f"車斷線很久、中間沒有別的紀錄時（超過 {N['merge']} 秒），回來那一筆照樣併進同一件，不另開一件。",
     f"這一段：回來那一筆離上一筆 {secs(ev['t'], back['t'])} 秒，本來就在 {N['merge']} 秒內；斷得更久時才靠這一條。"], PRO, size=10, tint=0.9)
box(s, 6.8, 5.05, 6.15, 1.75, f"用法二：清單上的都不在了 → 再等 {N['merge']} 秒結束（#185）",
    [f"只看事件紀錄的話，要等工作包完成（或 {N['quiet'] // 60} 分鐘沒有新的）才結束；有清單就知道車恢復了。",
     f"等 {N['merge']} 秒是讓跟著記的先合進來：車回來之後，調度系統等它停滿「停多久才判斷」的秒數才記「回來、當成做完」"
     + (f"（這一段 {C['back_on']} 回來、{back['t']} 才記）。" if C.get("back_on") else "。")], PRO, size=10, tint=0.9)
code(s, [("wire", "接起來"), ("c_listed", "清單上的東西"), ("w_mark", "記下在清單上"), ("w_gone", "都不在了"), ("r188", "#188")])

s = content("兩支怎麼接起來（二）：推來時，你加的馬上看一次",
            sub="推來的一件說到新的東西（車、工作包、站）時，勾了「系統推來時」的你加的那幾項不等到時間、馬上看一次；看到的寫一行在那一件上，對話裡不另外說一則")
CROP_C = (236, 128, 893, 790)
xc, yc, wc = 0.4, 1.78, 4.6
kc = wc / (CROP_C[2] - CROP_C[0])
hc = (CROP_C[3] - CROP_C[1]) * kc
note(s, xc, 1.45, 6.0, 0.3, f"{SHOT_T} 的對話（web_add.py 拿同一段重播進真的網頁拍的）", size=10.5, color=MAN, bold=True)
s.shapes.add_picture(crop("網頁_推來時看一次.png", CROP_C), Inches(xc), Inches(yc), Inches(wc), Inches(hc))
rect(s, xc, yc, wc, hc, line=T.TEXT_2, lw=0.5)
for no, py in ((1, 286), (2, 400), (3, 687)):
    pin(s, xc + (247 - CROP_C[0]) * kc, yc + (py - CROP_C[1]) * kc, no, 0.26)
WAKE = [("一件多了東西", PRO, "開的那一筆、併進來的每一筆說到這一件還沒看過的車、工作包、站"),
        ("叫定期檢查", PRO, "開著、勾了「系統推來時」、看的是那一種東西（選了特定一個的要是它）的你加的，馬上看一次"),
        ("寫一行在那一件", PRO, "「定期檢查「名字」幾點 看了：…」；卡片與「推來的事件」那一頁各一行，對話裡不另外說"),
        ("照樣記下來", SAVE, "看到的值、太久沒動的起算點都記；同一件同一個東西只看一次")]
for k, (head, color, say) in enumerate(WAKE):
    x = 5.65 + k * 1.86
    box(s, x, 1.5, 1.66, 1.6, head, [say], color, size=9, tint=0.9, name="推來時：" + head)
    if k:
        arrow(s, x - 0.2, 2.3, x, 2.3)
bring = next(e for e in JOINS if e["read"] == LOOKED[1]["t"])
before = list(dict.fromkeys(th for e in JOINS if secs(e["read"], bring["read"]) > 0 for th in e["things"]))   # 那一筆之前這一件說到的
skip_ = [th for th in bring["things"] if th not in before and not th.startswith(IT_STILL["thing"])]
box(s, 5.65, 3.3, 7.3, 2.15, "這一段：看了兩次",
    [[(f"② {LOOKED[0]['t']}　", {"size": 9.5, "bold": True}),
      (f"這一件開了、說到{CAR['thing']} {BOT} →「{IT_NOW['name']}」看一次：{LOOKED[0]['text'].split('看了：', 1)[1]}", {"size": 9.5})],
     [(f"{LOOKED[1]['t']}　", {"size": 9.5, "bold": True}),
      (f"「{bring['plain']}」那一筆說到{IT_STILL['thing']} →「{IT_STILL['name']}」看一次：{LOOKED[1]['text'].split('看了：', 1)[1]}", {"size": 9.5})],
     [((f"同一筆也說到 {'、'.join(skip_)}，沒有看{skip_[0].split(' ')[0]}的你加的，就不看；" if skip_ else "")
       + f"③ 是另外到時間看的那一次（{SAID['t']}，對話裡說一則）", {"size": 9.5, "color": T.TEXT_2})]],
    MAN, size=9.5, tint=0.93, name="這一段看了兩次")
box(s, 5.65, 5.6, 7.3, 1.2, "限制（記在設計筆記 2.299）",
    ["推來時看的那一次照樣記下來：剛好在那一次變成低於、變了、超過幾分鐘的，寫在那一件上，對話裡不會再說一則",
     f"只看那一件說到的東西：開的時候只說到{'、'.join(before)}，{IT_STILL['thing']}要等 {bring['t']} 那一筆說到它才看"],
    T.TEXT_2, size=9.5, tint=0.92, name="推來時看的限制")
text(s, 0.4, yc + hc + 0.05, wc, 0.3, [[(NUM[0] + " 推來的那一件　" + NUM[1] + " 看了的那一行　" + NUM[2] + " 到時間看、說的一則", {"size": 9, "color": T.TEXT_2})]],
     margin=0.02, check=False)
code(s, [("w_wake", "多了東西就叫"), ("c_wake", "看一次、寫一行"), ("c_mine", "照樣記（quiet）"), ("t_change", "網頁新增、開關、移除")])

# ---------------------------------------------------------------- 四、人改的、開關、存檔
section_mark("四、人改的、開關、存檔")
divider("四、人改的、開關、存檔", ["換一個系統只改人改的文件、不改程式；兩個開關由人開；重新啟動接著做"])

s = content("哪些是人改的、哪些是程式做的", sub="分清楚：人改的是「判斷用的資料」（換一個系統就不一樣）；程式只有通用的規則（每個系統都一樣、算得出對錯）")
rows = [["人改的文件", "寫什麼", "程式拿它做什麼"],
        [f"推來的事件表（Excel，{os.path.basename(TB['file'])}）", f"每一種 WARN、ERROR 一列：啟用（是／否）、白話、預設問題、壓住、要人處理（現在 {TB['rows']} 列：是 {TB['yes']}、否 {TB['no']}）",
         "對表判算不算、卡片上的字、要確認的那幾題；寫錯的列標出來不拿來用"],
        ["讀法檔的 checks 一節（rmf.service.json）", f"每一項看哪一個清單、幾秒一次、哪些不算、一筆說到哪些東西（現在「{CHK['label']}」：每 {CHK['every']} 秒）",
         "讀、比、寫一則；清單上的東西給推來的事件"],
        ["讀法檔的 check_add 一節（同一份）", f"「新增一項」能選的：每一種東西（現在{'、'.join(k['thing'] for k in D['check_add'])}）看哪一個查法、哪幾欄、哪幾欄能比低於、"
         "太久沒動看哪幾欄、什麼算還沒做完、相關的東西", "列按鈕、核對、取名字；照這些欄位讀、比"],
        ["資料地圖（MAP.md〈事件〉）", "事件的哪一欄算哪一種東西（robot 算車、station 算站…）", "找一筆說到的東西，判是不是同一件"],
        ["流程卡（FLOWS.md）", f"工作包的名字從哪一筆來、最後一步與結束的幾種", "學名字、判工作包結束了沒"],
        ["事件字典（dictionary.json）", "每一種事件的意思、是哪一部分", "說不到東西的照「同一部分」合；Excel 寫錯時對它"]]
table(s, 0.4, 1.55, 12.55, rows, [3.1, 5.2, 4.25], size=10, h_row=0.55, fills={(i, 0): (DOC, 0.85) for i in range(1, len(rows))})
box(s, 0.4, 5.55, 6.15, 1.25, "程式（每個系統都一樣）", ["讀、對、合成一件的五條、結束的三條、什麼時候說、存檔與重新啟動；秒數在 config.py"], PRO, size=10.5, tint=0.9)
box(s, 6.8, 5.55, 6.15, 1.25, "要多推一種事件？", ["在 Excel 加一列（啟用寫「是」）；網頁「推來的事件」那一頁按「重新讀取」就看得到寫錯的地方，不用改程式"], DOC, size=10.5, tint=0.9)
code(s, [("t_load", "讀 Excel、檢查每一列"), ("t_match", "對表"), ("c_items", "讀 checks 一節"), ("c_kinds", "讀 check_add 一節")])

s = content("兩個開關與可以調的數字", sub="開關在網頁左側「背景」，改了馬上生效、存起來；數字在「系統參數」那一頁（重新啟動之後才用新的值），出廠值在 config.py")
rows = [["開關", "出廠", "開著", "關著"],
        ["自動推播（推來的事件）", "開" if N["pushed_auto"] else "關", "對話裡一件一張卡片、變了更新", "照樣讀、照樣合，只在「推來的事件」那一頁；打開時不補發，說一次關著的時候來了幾件"],
        ["定期檢查", "開" if N["check_auto"] else "關", "清單變了在對話裡說一則；你加的每一項另有開關（卡片上，關著不看）", "照樣讀、照樣比，只在「定期檢查」那一頁；打開時不補發，說一次關著的時候新的幾件、解除幾件"]]
table(s, 0.4, 1.55, 12.55, rows, [2.6, 0.9, 3.6, 5.45], size=10.5, h_row=0.6)
rows = [["數字", "現在", "做什麼"],
        ["合在一起的時間", f"{N['merge']} 秒", "同一個東西的下一筆在這段時間內就併進同一件；結束前也等這麼久"],
        ["第一則等多久", f"{N['wait']} 秒", "同時來的先合好再說"],
        ["更新至少隔多久", f"{N['update']} 秒", "內容變了也不會一直跳"],
        ["收起來", f"{N['quiet']} 秒", "這麼久沒有新的紀錄就收起來"],
        ["對話裡最多幾件", f"{N['chat']} 件", "其他的到那一頁看"],
        ["定期檢查多久一次", f"{CHK['every']} 秒", "寫在讀法檔（人改），不在 config.py"],
        ["新增一項的選項", f"{every_text(N['add_every'][0])}～{every_text(N['add_every'][-1])}",
         f"多久看一次：{'、'.join(every_text(x) for x in N['add_every'])}或自訂（最少 {N['add_min']} 秒）；太久沒動：{'、'.join(f'{x} 分' for x in N['add_still'])}或自訂"]]
table(s, 0.4, 3.6, 12.55, rows, [2.6, 1.3, 8.65], size=10.5, h_row=0.39)
code(s, [("cfg_pushed", "出廠值"), ("p_switch", "左側開關存起來"), ("cfg_add", "新增一項的選項")])

s = content("存檔與重新啟動：接著做，不漏、不重複", sub="兩支都把現在的樣子存在 logs/ 底下；網頁伺服器重新開，從存檔接著讀、接著比")
box(s, 0.4, 1.55, 6.15, 2.6, "推來的事件：logs/pushed/<領域>/", ["state.json：讀到第幾號、今天每一種的次數、學到的名字與結束了的工作包、開著與今天結束的每一件（變了才寫）",
                                                         "<日期>.jsonl：結束、收起來、併進別的的一件，一件一行（每一筆、為什麼合在一起）",
                                                         "換了一天：次數歸零、只留開著的件"], SAVE, size=10.5, tint=0.9)
box(s, 6.8, 1.55, 6.15, 2.6, "定期檢查：logs/checks/<領域>/", ["state.json：每一項上一次看到的（內建的：清單與每一件第一次看到的時間；你加的：每一個的值、太久沒動從幾點起算、說了沒）、最後一次的結果、"
                                                       f"對話裡的那幾則（最多 {N['lines_max']} 則）、開關關著的那一段",
                                                       f"{N['added_name']}：你加的每一項（網頁的「新增一項」、卡片上的開關、改、移除寫的）"], SAVE, size=10.5, tint=0.9)
for k, (head, say) in enumerate((("重新開：推來的事件", "從存的那一號接著讀：中間的一筆不漏、讀過的不重複；開著的件接著合、接著等結束。"),
                                 ("重新開：定期檢查", f"跟存的上一份清單比：已經在清單上的不再當成新的說；你加的照 {N['added_name']} 接著看、照上一次看到的接著比（說過的不再說）。"),
                                 ("資料庫重建或還原過", "讀到的那一號已經不是原來那一筆：說一次，從新的資料庫接著讀；時間不比讀過的新的不再算（還原回來的舊紀錄不再推一次）。"))):
    box(s, 0.4 + k * 4.2, 4.45, 4.0, 1.75, head, [say], PRO, size=10.5, tint=0.9)
code(s, [("w_read", "從存的那一號接著讀"), ("w_save", "推來的事件存檔"), ("c_save", "定期檢查存檔")])

# ---------------------------------------------------------------- 五、怎麼量、接下來
section_mark("五、怎麼量、接下來")
divider("五、怎麼量、接下來", ["七段錄好的照現在的程式重播核對", "推來的一件交給 AI 寫（④a）：走一次、量到的", "還沒做的（④b、⑤）與限制"])

s = content("怎麼知道沒改壞：七段錄好的，照現在的程式重播核對", sub="模擬的調度系統跑劇本、錄下事件與每秒的清單（evals/rmf_sim/incidents.py run）；改了程式就重播（watch、checks），不用 docker、不叫 AI")
rows = [["錄好的一段", "合成幾件", "推來的事件", "定期檢查"]]
for m in D["measure"]:
    wk = "對" if not m["watch"] else "對不上：" + "；".join(m["watch"])[:60]
    ck = "（沒錄清單）" if m["checks"] is None else ("對" if not m["checks"] else "對不上：" + "；".join(m["checks"])[:60])
    if m["observed"]:
        ck += f"（觀察 {len(m['observed'])} 筆：列不到一個週期）"
    rows.append([m["title"][:44] + ("…" if len(m["title"]) > 44 else ""), str(m["incidents"]), wk, ck])
table(s, 0.4, 1.55, 12.55, rows, [6.6, 1.2, 1.9, 2.85], size=10, h_row=0.46)
y = 1.55 + 0.46 * len(rows) + 0.25
box(s, 0.4, y, 6.15, 6.85 - y, "推來的事件核對什麼", ["表上的每一筆只在一件裡出現一次、「是」的都在某一件裡", f"第一則在看到第一筆之後 {N['wait']}～{N['wait'] + 1} 秒、兩則至少隔 {N['update']} 秒、結束的那一則有出"],
    PRO, size=10, tint=0.9)
box(s, 6.8, y, 6.15, 6.85 - y, "定期檢查核對什麼", ["清單上出現、解除的每一件都說到、不重複、只是告知的不說", "全程關著、中途打開、中途重新開都對；也跟自我測試一起在 phase_check 跑"],
    PRO, size=10, tint=0.9)

# 推來的一件交給 AI 寫（④a；使用者第九十四次「我以為我們寫多少問題，AI要負責幫我們每題都要回答」）：評測錄的那一次走一站一站（deck_data.py 的 walk_ai）
AI_ = D["ai"]
O_ = AI_["one"]
QS = [x.split(". ", 1)[1] for x in next(c for n, _, c in O_["parts"] if n == "要答的").splitlines()[1:] if ". " in x]
SRC = {"要答的": ("Excel 的題目（程式照問號切）", "rule"), "推來的這一件": ("網頁卡片那一刻", "fact"), "每一筆的原文": ("事件資料庫", "fact"),
       "這幾種事件的意思": ("事件字典（人改）", "rule"), "現在的狀態": ("status_check（跟「/」同一支）", "fact"), "照手冊查": ("handbook_check（手冊，人改）", "rule")}
s = content("走一次：推來的一件交給 AI（④a）",
            sub=f"車斷線那一件 {O_['call']}：卡片上還沒問過的題目排一次——程式先查、AI 一次答、程式核對，接在那一題下面；AI 在背景另一條線做，卡片照樣先出")
box(s, 0.4, 1.5, 3.9, 2.75, "① 什麼時候叫（程式）", [f"{O_['call']} 這一件的第一則通知出去（{O_['first']} 開的）", f"卡片上的題目 {len(O_['asks'])} 題，照問號切成 {len(QS)} 句："]
    + [f"{k}. {q}" for k, q in enumerate(QS, 1)] + [f"量的時候設前 {AI_['overlay']['ai_max']} 件自動問（出廠 {N['ai']}：寫「AI 還沒看」，按「請 AI 看這一件」才問）",
                                                   "之後的通知只問新出現的題目，同一題不問第二次"], PRO, size=9.5, tint=0.9, name="交給 AI：什麼時候叫")
looks = [("現在的狀態：status_check " if x["kind"] == "status_check" else "照手冊查：handbook_check ") + x["who"] for x in O_["looked"]]
box(s, 0.4, 4.4, 3.9, 2.45, "② 程式先查（跟你打「/」同一支）", looks + ["卡片、每一筆的原文、字典的意思直接附上", f"一件最多查 {N['look']} 個；技能輸出的「下一步」拿掉", "每一段寫幾點查的"],
    PRO, size=9.5, tint=0.9, name="交給 AI：程式先查")
rows_ = [["AI 收到的（照來源分）", "從哪裡來", "字數"], ["規則（system）", "prompts/harness/pushed.md（人改）", str(len(O_["system"]))]]
size_ = {"rule": len(O_["system"]), "fact": 0}
for name_, n_, _ in O_["parts"]:
    if name_ in SRC:
        rows_.append([name_, SRC[name_][0], str(n_)])
        size_[SRC[name_][1]] += n_
table(s, 4.5, 1.5, 4.4, rows_, [1.5, 2.3, 0.6], size=9, h_row=0.4)
y_ = 1.5 + 0.4 * len(rows_) + 0.1
note(s, 4.5, y_, 4.4, 0.75, f"共 {sum(size_.values())} 字：規則、題目、字典與手冊 {size_['rule']} 字；發生的事（卡片、原文、現在的狀態）{size_['fact']} 字", size=9.5, color=T.TEXT_1)
note(s, 4.5, y_ + 0.8, 4.4, 1.0, "規則（system）寫：每一題都要答、一句一格；只用下面的事實，沒有的寫「系統沒有記」；已經發生的照紀錄說、寫幾點，還沒發生的照規則說、寫明是規則", size=9)
for k_, (x1, x2) in enumerate(((4.3, 4.5), (8.9, 9.1))):
    arrow(s, x1, 2.6, x2, 2.6)
box(s, 9.1, 1.5, 3.85, 3.0, f"④ AI 回的（{O_['model']}，中位數 {O_['ms'] / 1000:.1f} 秒）", ['格式：answers 一句一格（"1"、"2"…），每一格都要填'] + [f"{k}：{v}" for k, v in O_["reply"].items()],
    AI, size=9.5, tint=0.9, name="交給 AI：AI 回的")
box(s, 9.1, 4.65, 3.85, 2.2, "⑤ 程式核對 → 網頁", ["號碼、車與工作包的名字都在事實或題目裡 → 接在那一題下面（幾點、哪個模型、核對過）",
                                               "不對：交回一次（系統的角色，寫哪幾個字對不上）；還不對、叫不到模型：只出程式查的", "每一次存 logs/pushed_ai_jobs/<編號>/"],
    PRO, size=9.5, tint=0.9, name="交給 AI：核對")
code(s, [("ai_top", "前幾件才自動問"), ("ai_queue", "只排新的"), ("ai_gather", "先查"), ("ai_write", "叫一次、交回"), ("ai_check", "核對"), ("h_ai", "網頁")])

R26, RE4, LY, OV, MW = AI_["runs"]["26b"], AI_["runs"]["e4b"], AI_["layers"], AI_["overlay"], AI_["miss_where"]
s = content("④a 量到的：每一題都答了，答案表那一條沒過",
            sub=f"錄好的七段重播：{LY['jobs']} 次通知、{R26[0]['asks']} 題；答案表在動程式之前寫（該答到的 {LY['of']} 點程式判；不能說的程式判加盲判）；"
                f"26b、e4b 各 {len(R26)} 次（三次之間會差幾點）")
rows_ = [["誰答的", "每一題都答", "答案表的點", "不能說的（程式判）", "盲判錯", "AI 多久（中位數／最慢）"],
         ["沒有 AI：卡片上有的", "—", f"{LY['card']}／{LY['of']}", "—", "—", "—"], ["沒有 AI：程式查的裡有的", "—", f"{LY['facts']}／{LY['of']}", "—", "—", "—"]]
for model_, runs_ in (("26b", R26), ("e4b", RE4)):
    for k_, r_ in enumerate(runs_, 1):
        ms_ = r_["ms"]
        rows_.append([f"{model_} 第 {k_} 次", f"{r_['answered']}／{r_['asks']}", f"{r_['must']}／{r_['of']}", f"{r_['never_ok']}／{r_['never']} 沒說",
                      f"{r_['blind_bad']}／{r_['blind']}", f"{ms_[len(ms_) // 2] / 1000:.1f}／{ms_[-1] / 1000:.1f} 秒"])
table(s, 0.4, 1.5, 7.9, rows_, [1.95, 1.0, 1.05, 1.4, 0.85, 1.65], size=9.5, h_row=0.36)
y_ = 1.5 + 0.36 * len(rows_) + 0.08
note(s, 0.4, y_, 7.9, 0.55, "盲判錯的（26b 每一次同樣那幾筆）：" + "；".join(x.split("（")[0] for x in AI_["blind_bad"]), size=9, color=T.TEXT_1)
b1, b2 = (OV["button"] or [None, 0, 0])[1:]
box(s, 0.4, y_ + 0.6, 7.9, 6.85 - y_ - 0.6, "其他幾條都過", [f"一次通知叫一次（{R26[0]['calls']} 次／{R26[0]['jobs']} 次通知；程式核對第一次就過）、同一題沒問第二次",
                                                       "卡片與通知跟不接 AI 的一字不差；叫不到模型：每一張只出程式查的、沒有錯誤",
                                                       f"七段疊成同時開著 {OV['most_open']} 件、設前 {OV['ai_max']} 件自動：只問了那 {OV['ai_max']} 件（叫 {OV['calls']} 次），其他 {OV['facts_only']} 件只出程式查的；按鈕排了 {b1} 題、再按 {b2} 題"],
    PRO, size=9.5, tint=0.9)
box(s, 8.5, 1.5, 4.45, 1.2, f"沒答到的在哪（26b 第 1 次，{sum(MW.values())} 點）", [f"卡片上就寫著 {MW.get('card', 0)} 點、程式查的裡面有 {MW.get('facts', 0)} 點、事實裡沒有 {MW.get('none', 0)} 點"],
    MAN, size=9.5, tint=0.93)
c1, c2, c0 = AI_["cases"]["rule"], AI_["cases"]["fixed"], AI_["before_189"]
box(s, 8.5, 2.85, 4.45, 1.9, "① AI 拿規則代替查到的", [f"{c1['call']} 問：{c1['q']}", f"程式查的：{c1['fact']}", f"AI：{c1['said']}"], AI, size=9.5, tint=0.92)
box(s, 8.5, 4.9, 4.45, 1.95, f"② #189 修了：{c2['call']} 問「{c2['q']}」", [f"以前程式查的：{c0['fact']}　AI：{c0['said']}",
                                                       f"現在程式查的：{c2['fact']}", f"AI：{c2['said']}"], MAN, size=9.5, tint=0.93)

CP = AI_["compare"]
s = content("④a 第九十五次：#189 留下，事實重排（A）拿掉",
            sub=f"同一套答案表（程式判的 {CP['of']} 點）、同樣的七段；每一格是一次答到幾點。三次之間本來就會差 4～5 點（送進去一字不差的那一件也會掉），所以看整列，不看單一次")
rows_ = [["給 AI 的事實", "26b 每一次", "e4b 每一次"]] + [[name, "、".join(map(str, a)), "、".join(map(str, b))] for name, a, b in CP["rows"]]
table(s, 0.4, 1.5, 7.3, rows_, [3.1, 2.1, 2.1], size=10, h_row=0.42)
y_ = 1.5 + 0.42 * len(rows_) + 0.15
box(s, 0.4, y_, 7.3, 6.85 - y_, "照三道關的第 ③ 道：拿掉之後量得出變差嗎？", [
    "#189：拿掉，做太久那一件 AI 又答「是 tb1 在做」→ 留（程式查的進度人看也對了）",
    "A：重排、每一段標「發生的事／規則」、同一節手冊只附一次——兩個模型都沒有變好、e4b 明顯變差 → 兩件都拿掉，程式回到上一輪的排法",
    "只收一次（排法照舊）另外量也沒有變好：排法不是這一條的解法",
    "換大一點的模型（gemma4:31b）也量了：跟 26b 差不多（下一張）；接下來的兩條路也在下一張"], MAN, size=10, tint=0.93)
sa, wa = CP["with_a"], CP["without_a"]
(s1_, n1_), (s2_, n2_) = CP["storm"]
box(s, 7.9, 1.5, 5.05, 2.45, f"A 讓這一句變差：{wa['call']} 問「{wa['q']}」", [f"沒有 A（26b）：{wa['said']}", f"有 A（26b）：{sa['said']}",
                                                                     "段落標了「規則」，「接下來怎樣」的題目更常照手冊的規則答（OverPending 那一句），沒說派工已經把那一站放掉"],
    AI, size=9.5, tint=0.92)
box(s, 7.9, 4.1, 5.05, 2.75, "A 也有變好的，可是少於變差的", [f"風暴四台各在哪一點（26b）：只有 #189 跑六次、四台共 {n1_} 點答到 {s1_} 點；有 A 跑三次、共 {n2_} 點答到 {s2_} 點（現在的狀態排到前面）",
                                                 "可是車斷線、授權重送、失效那幾件掉得更多（「進逾時冷卻」「那一站放掉了」都沒說）",
                                                 "做太久那一件沒有手冊那一段、送進去的字一字不差，三次之間也有一點從 2 次掉到 0 次：差幾點不算數"],
    PRO, size=9.5, tint=0.93)

s = content("還沒做的：定期檢查接 AI（④b）、知識拓樸（⑤）；④a 接下來",
            sub="④b、⑤ 是做之前寫好的規劃（方向你在第八十四、八十五、八十八次同意過；紅虛線＝還沒做），做的時候先寫量法、細節再跟你確認")
box(s, 0.4, 1.55, 6.15, 2.6, "④b 定期檢查：AI 只在兩個地方", [
    "用說的加一項：「每 10 分鐘幫我看 tb1 電量，低於 30 跟我說」→ 把話對到「新增一項」那一組按鈕（用點的已經做好），表單填好給你按；對不出才讓 AI 從程式列的選項挑",
    "「自己寫一句」那一種：每次看的時候程式照那一句先查，AI 看查到的寫一兩句或「沒事」；最短 10 分鐘一次、查到的跟上次一樣就不叫、沒有模型時暫停"],
    AI, size=10.5, tint=0.93, line=MAN, dash=True, name="定期檢查接 AI")
box(s, 6.8, 1.55, 6.15, 2.6, "⑤ 知識拓樸的檢索（待辦 #176）", [
    "AI 回答之前，程式從這一件說到的東西與事件出發，拉知識拓樸相連的一層放在問題旁邊（一件一行、標出處）",
    "先量不加的最好到哪裡，再加上去比（你第八十二次說的）；量法跟 ④a 同一套：每一題都答、只用查到的、答案表的點、要人做的跟手冊一樣、多快、叫了幾次 AI"],
    PRO, size=10.5, tint=0.93, line=MAN, dash=True, name="知識拓樸")
box(s, 0.4, 4.35, 12.55, 2.45, "④a 接下來（第九十五次：#189 修了、A 量過拿掉；答案表那一條還沒過，下一步等你定）", [
    "#190：60 點裡有 3 點程式根本沒查（K 開著「等它回來再看」、被拿掉時手上那一站的名字、能接的車）→ 程式先多查三樣，AI 再好也要先有這幾個事實",
    "B：每一題由程式挑跟它有關的事實放在那一題下面（〈先查再挑〉的「只給跟這一句有關的」），不再整份給它自己找",
    f"C 量過了（對照）：換 gemma4:31b 三次 {'、'.join(map(str, AI_['compare']['c31']))} 點，跟 26b 差不多，一次要 {AI_['compare']['c31_s']} 秒（26b {AI_['compare']['c26_s']} 秒）——不是模型不夠大，是事實怎麼給、少查的那幾點",
    "都不改提示的句子，改程式給的事實；量過之前出廠照樣不自動問（系統參數「最多自動問 AI 幾件」出廠 0，按「請 AI 看這一件」才問）"], MAN, size=10.5, tint=0.93, name="④a 接下來")

s = content("還沒做的與限制", sub="照「推來的事件」五段走：① 事件表 ✓ → ② 錄事件 ✓ → ③a 合成一件 ✓ → ③b 定期檢查 ✓ → ④a AI 答卡片上的題目 ✓（答案表那一條沒過）→ ④b 定期檢查用說的 → ⑤ 知識拓樸")
box(s, 0.4, 1.55, 6.15, 2.2, "③b 後半做完了：你加的", [f"程式會的兩種：{KINDS['now']}（變了才說、低於多少才說）、{KINDS['still']}（還沒做完的工作包）；程式看、程式比，不叫 AI",
                                                  "那一頁「＋ 新增一項」用點的加（按鈕從名單與讀法檔列的），/check add 同一組；卡片上開關、改、移除",
                                                  "勾了「系統推來時」的，推來的一件說到它就馬上看一次，寫在那一件上"], PRO, size=10.5, tint=0.9)
box(s, 6.8, 1.55, 6.15, 2.2, "之後（④a 的答案表、④b、⑤）", ["④a：#189 修了；事實重排（A）量過沒有幫忙、拿掉；接下來 #190 或 B（等你定）；量過之前出廠不自動問",
                                                         "④b：用說的加一項、「自己寫一句」", "⑤ 知識拓樸的檢索：AI 回答前，程式從這一件說到的東西出發，拉相連的一層放在旁邊"],
    AI, size=10.5, tint=0.92, line=AI, dash=True)
LIMITS = [("#186", f"系統層的一件（例：MQTT 斷線）沒有「恢復」可以結束：表上沒有地方寫恢復的代碼，壓住會一直壓到 {N['quiet'] // 60} 分鐘收起來"),
          ("#187", "「否」的筆附進一件時也會更新那一則、把收起來往後延（待辦記的：七段疊在一起量時，「tb1 跟計畫不符」那一件附了 37 筆交通層的紀錄、更新 12 次）"),
          ("列不到一個週期的", f"清單上出現不到 {CHK['every']} 秒就解除的，定期檢查看不到（七段裡量到 {sum(len(m['observed']) for m in D['measure'])} 筆，記成觀察）；推來的事件照樣有"),
          ("#190", "AI 答推來的一件：答案表 60 點裡 3 點程式沒有查（K 開著等它回來再看、被拿掉時手上那一站的名字、能接的車），AI 再好也答不到"),
          ("卡片的行數", "「合成 N 筆」只算推來的那幾筆；工作包完成那一行是學到的結束，不算在 N 裡（之後跟 ④ 一起看要不要標出來）"),
          ("你加的", "推來時看的那一次只寫在那一件、對話裡不再說；太久沒動從第一次看到起算（不是真的停下來那一刻）；車沒有太久沒動（調度系統自己判停滯）")]
text(s, 0.4, 3.95, 12.55, 0.35, [[("限制（記在待辦與設計筆記）", {"size": 12.5, "bold": True})]], margin=0.02, check=False)
for k, (head, say) in enumerate(LIMITS):
    y = 4.3 + k * 0.44
    chip(s, 0.4, y, 1.9, 0.4, head, MAN, 10)
    note(s, 2.45, y + 0.04, 10.5, 0.5, say, size=10, color=T.TEXT_1)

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
