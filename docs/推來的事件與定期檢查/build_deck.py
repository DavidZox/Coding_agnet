"""推來的事件與定期檢查的白話簡報（python-pptx；不是專案的程式）：讀 deck_data.py 寫的 JSON，排成一份獨立的簡報（使用者 2026-12-26 第九十次：
「推來事件跟定期檢查相關的程式設計，也請獨立幫我寫簡報白話說明一下，因為他不是harness的一部分，但是我還是要清楚，流程圖跟架構圖都需要」）。
版面、顏色跟 harness 系統說明一樣（docs/harness說明/build_deck.py：顏色是誰做的；小工具照抄那一份，改一邊記得看另一邊）；架構圖與流程圖用投影片的方塊與線畫
（在 PowerPoint 裡改得動）。走一次的每一站、時間、表上第幾列、程式在哪一行都照 JSON（deck_data.py 照現在的程式重播算的），這裡只排版、寫白話。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/推來的事件與定期檢查/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 推來的事件與定期檢查.pptx。網頁的兩張圖（網頁_第一則.png、網頁_結束.png）是 docs/harness說明/web_back.py 拿同一段重播拍的。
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
paras(sub.text_frame, [[("背景自己看、自己說的兩支程式：調度系統記下的事，同一件的好幾筆合成一件、說一次；每隔幾秒看調度系統自己的「要人處理」清單，有新的、解除的才說",
                         {"size": 16, "bold": True, "color": T.BACKGROUND_1})],
                       [("全部是程式，不叫 AI；不是 harness（你問、AI 回答）的那一條路，是同一個網頁伺服器裡的「背景監看」那一塊", {"size": 13, "color": T.BACKGROUND_2})],
                       [(f"{D['made']}｜程式 {D['head']}｜例子：模擬的調度系統錄的一段「{C['title']}」（{C['name']}）", {"size": 13, "color": T.BACKGROUND_2})],
                       [("檔案:行號、數字、每一站的時間都由 deck_data.py 照現在的程式重播算的；程式改了重產一次就跟著改", {"size": 11, "color": T.BACKGROUND_2})]],
      align=PP_ALIGN.LEFT, after=6)
track(s)

s = content("怎麼看這份簡報", sub="先看大圖（它是什麼、架構），再跟著一個真的例子一站一站走，最後才是規則的流程圖與細節")
text(s, 0.4, 1.5, 6.2, 0.4, [[("五段", {"size": 15, "bold": True})]], check=False)
PARTS = [("一", "它是什麼", "兩支程式各做什麼、在整個系統的哪裡、裡面有哪幾塊（架構圖兩張）、每一秒做什麼"),
         ("二", "走一次：車斷線", f"「{C['title']}」：每一站調度系統寫了什麼、程式怎麼判、網頁上看到什麼"),
         ("三", "規則：流程圖", "一筆紀錄進來之後怎麼合、什麼時候說與結束、定期檢查怎麼比、兩支怎麼接起來"),
         ("四", "人改的、開關、存檔", "哪些是人改的文件（換系統只改這些）、兩個開關與可以調的數字、重新啟動接著做"),
         ("五", "怎麼量、接下來", "七段錄好的照現在的程式重播核對；還沒做的與限制")]
for k, (no, head, say) in enumerate(PARTS):
    y = 2.0 + k * 0.92
    chip(s, 0.4, y, 0.62, 0.62, no, PRO, 16, 0.75)
    text(s, 1.15, y - 0.04, 5.6, 0.8, [[(head, {"size": 13.5, "bold": True})], [(say, {"size": 10.5, "color": T.TEXT_2})]], margin=0.02, name=head)
text(s, 7.1, 1.5, 5.8, 0.4, [[("顏色＝誰做的", {"size": 15, "bold": True})]], check=False)
for k, (label, color, say) in enumerate((("調度系統", SYS, "派車、記事件、算「要人處理」；這兩支只讀它"), ("程式", PRO, "這兩支：讀、對、合、比、寫，全部是程式"),
                                        ("人改的文件", DOC, "Excel、讀法檔、資料地圖、流程卡：判斷用的資料"), ("存檔", SAVE, "讀到哪、開著的件、清單上一次是什麼"),
                                        ("人", MAN, "網頁上看到的；開關由人開"), ("AI", AI, "這兩支沒有；之後第 ④ 段一件交給 AI 寫一段"))):
    y = 2.0 + k * 0.62
    chip(s, 7.1, y, 1.55, 0.46, label, color, 11)
    note(s, 8.8, y + 0.07, 4.1, 0.4, say, size=10.5, color=T.TEXT_1)
text(s, 7.1, 5.85, 5.8, 1.0, [[("幾個字：", {"size": 10.5, "bold": True}), ("「一件」＝程式把同一件事的好幾筆合起來的單位；「一則」＝對話裡的一個通知；"
                                                                    "「是／否」＝推來的事件表「啟用」那一欄；「清單」＝調度系統自己算好的「要人處理」", {"size": 10.5})]],
     fill=T.TEXT_2, tint=0.93, margin=0.1, name="幾個字")

# ---------------------------------------------------------------- 一、它是什麼
section_mark("一、它是什麼")
divider("一、它是什麼", ["兩支背景程式，各做一件事；在網頁伺服器裡跟對話分開跑", "大圖 → 在整個系統的哪裡 → 裡面有哪幾塊 → 每一秒做什麼"])

s = content("兩支背景程式：一支把推來的事合成一件，一支定期看清單",
            sub="都在背景跑：不是你問了才答，是程式自己讀、自己判、在網頁上說；判斷用的資料是人改的文件，不叫 AI")
box(s, 0.4, 1.6, 2.7, 2.9, "調度系統", ["每一筆事件寫進事件資料庫（INFO、WARN、ERROR）", "自己算好「要人處理」清單（停下來等人的每一件）"], SYS, tint=0.75)
box(s, 3.75, 1.6, 5.2, 1.35, "推來的事件（watch.py）", [f"WARN、ERROR 照 Excel 判算不算；說到同一台車、同一個工作包、同一個站的合成一件：第一筆之後等 {N['wait']} 秒說一次，"
                                                    f"變了才更新，結束了說一聲"], PRO, tint=0.88)
box(s, 3.75, 3.15, 5.2, 1.35, f"定期檢查（checks.py）", [f"每 {CHK['every']} 秒讀一次「{CHK['label']}」清單，跟上一次比：多了的、解除的才說；"
                                                     "清單上說到的車也告訴推來的事件（判它恢復了沒）"], PRO, tint=0.88)
box(s, 9.6, 1.6, 3.35, 2.9, "網頁（人看）", ["對話裡：一件一張卡片、清單變了一則", "「推來的事件」「定期檢查」兩頁看細節", "左側兩個開關：要不要在對話裡說"], MAN, tint=0.88)
for y in (2.27, 3.82):
    arrow(s, 3.1, y, 3.75, y)
    arrow(s, 8.95, y, 9.6, y)
arrow(s, 6.35, 3.15, 6.35, 2.95, color=PRO)
note(s, 6.45, 2.94, 2.4, 0.25, "清單上的車（判恢復）", size=9, color=PRO)
for k, (head, say, color) in enumerate((("不叫 AI", "讀、對、合、比、寫全部是程式；AI 只在之後的第 ④ 段（一件寫一段）才加上去。", PRO),
                                        ("跟對話分開", "背景自己一條路：AI 在回答你的時候，進度與通知照樣更新；不寫進 AI 的對話紀錄。", SAVE),
                                        ("只讀", "不改調度系統：要處置（略過、重送、取消）請到調度系統的網頁按。", MAN))):
    box(s, 0.4 + k * 4.2, 4.8, 4.0, 1.15, head, [say], color, tint=0.9)
opened_n = OPENED["t"]
text(s, 0.4, 6.15, 12.55, 0.7, [[("例：", {"size": 11.5, "bold": True, "color": MAN}),
                                 (f"{FIRST['t']} {BOT} 斷線 → {opened_n} 開一件 → {NOTICES[0]['t']} 對話裡出一張卡片 → 除名、回來、做完都在同一張更新"
                                  f"（{len(NOTICES) - 1} 次）→ {ENDED['t']} 說「結束了」；清單那邊 {CHECKS[0]['t']} 說多了一件、{CHECKS[1]['t']} 說解除", {"size": 11.5})]],
     fill=T.TEXT_2, tint=0.94, margin=0.12, anchor=MSO_ANCHOR.MIDDLE, name="例")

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
box(s, 3.4, 3.55, 5.2, 1.2, "背景監看（程式）", ["每秒一圈：追蹤你設的提醒 → 定期檢查 → 推來的事件", "全部是程式；讀不到下一秒再試，背景不停"], PRO, size=10.5)
box(s, 9.2, 3.55, 3.75, 1.2, "網頁（同一個）", ["對話裡的卡片與一則、兩頁、左側開關", "跟 AI 的回答排在同一個對話裡"], MAN, size=10.5)
arrow(s, 2.8, 4.15, 3.4, 4.15)
arrow(s, 8.6, 4.15, 9.2, 4.15)
box(s, 0.4, 5.1, 6.1, 1.25, "共用：人改的文件", ["讀法檔（怎麼讀調度系統）、資料地圖（欄位算哪一種東西）、流程卡（工作包叫什麼、什麼時候結束）、事件字典",
                                               "推來的事件表（Excel）只有背景用"], DOC, size=10.5)
box(s, 6.85, 5.1, 6.1, 1.25, "之後才接上 AI（第 ④ 段，還沒做）", ["一件開了、程式整理好，交給 AI 照手冊寫一段（要確認的那幾題先查好）；",
                                                            "對不上程式會的那幾種的，交給 AI 定期看"], AI, size=10.5, tint=0.92, line=AI, dash=True)
arrow(s, 6.0, 4.75, 6.0, 5.1, color=DOC, dash=True)
code(s, [("build", "背景在哪裡建（網頁伺服器第一次用時）"), ("tick", "每秒一圈")])

s = content("架構圖（二）：背景監看裡面有哪幾塊", sub="三支程式在 agent_core/background/；判斷用的資料在 skills_system/rmf_dispatch/（人改）；存檔在 logs/；網頁在 web_app/")
for k, (head, say) in enumerate(((f"推來的事件表（{os.path.basename(TB['file'])}）", "哪幾種算、白話、要確認的、壓住"),
                                 ("讀法檔（rmf.service.json）", "checks 一節：看哪一個清單、幾秒一次"), ("資料地圖（MAP.md）", f"robot 算{LINK['robot']}、station 算{LINK['station']}…"),
                                 ("流程卡（FLOWS.md）", "工作包叫什麼、什麼時候結束"), ("事件字典（dictionary.json）", "每一種事件的意思、哪一部分"))):
    box(s, 0.4 + k * 2.53, 1.5, 2.38, 0.95, head, [say], DOC, size=9.5, tint=0.88)
box(s, 0.4, 2.95, 2.3, 2.55, "調度系統", [], SYS, tint=0.75)
box(s, 0.55, 3.45, 2.0, 0.85, "事件資料庫", ["照編號往後讀、每秒"], SYS, size=9.5, tint=0.55)
box(s, 0.55, 4.45, 2.0, 0.85, f"「{CHK['label']}」", [f"{VIEW['get']}、每 {CHK['every']} 秒"], SYS, size=9.5, tint=0.55)
rect(s, 3.1, 2.95, 6.1, 2.55, PRO, 0.93, line=PRO)
note(s, 3.2, 3.0, 5.9, 0.3, "背景監看（agent_core/background/）", size=11.5, color=PRO, bold=True)
box(s, 3.3, 3.4, 1.75, 1.9, "track.py", ["每秒一圈（Service）", "照順序叫右邊兩支", "開關在這裡"], PRO, size=9.5, tint=0.8)
box(s, 5.45, 3.4, 3.55, 0.85, "checks.py　定期檢查", ["讀、跟上一次比、寫一則"], PRO, size=9.5, tint=0.8)
box(s, 5.45, 4.45, 3.55, 0.85, "watch.py　推來的事件", ["對表、合成一件、看結束、通知"], PRO, size=9.5, tint=0.8)
arrow(s, 5.05, 3.82, 5.45, 3.82, color=PRO)
arrow(s, 5.05, 4.87, 5.45, 4.87, color=PRO)
arrow(s, 7.2, 4.25, 7.2, 4.45, color=PRO)
note(s, 7.3, 4.2, 1.7, 0.25, "清單上的東西", size=8.5, color=PRO)
arrow(s, 2.55, 4.87, 3.3, 4.87, color=SYS)
arrow(s, 2.55, 3.87, 3.3, 3.87, color=SYS)
for k in range(5):                                  # 人改的五份：一條線接起來，程式讀（網頁「推來的事件」那一頁也讀 Excel：寫錯的列）
    seg(s, 1.59 + k * 2.53, 2.45, 1.59 + k * 2.53, 2.68, color=DOC, dash=True)
seg(s, 1.59, 2.68, 1.59 + 4 * 2.53, 2.68, color=DOC, dash=True)
arrow(s, 6.15, 2.68, 6.15, 2.95, color=DOC, dash=True)
arrow(s, 11.2, 2.68, 11.2, 2.95, color=DOC, dash=True)
note(s, 6.25, 2.68, 2.8, 0.26, "程式照這幾份判（人改）", size=8.5, color=DOC)
note(s, 11.3, 2.68, 1.6, 0.26, "那一頁讀 Excel", size=8.5, color=DOC)
box(s, 9.6, 2.95, 3.35, 2.55, "網頁（web_app/）", [f"對話裡的卡片、一則（index.html 每 {POLL:g} 秒讀）", "「推來的事件」「定期檢查」兩頁", "/check 指令（commands.py）",
                                                "左側兩個開關（存在 logs/settings.json）"], MAN, size=9.5)
arrow(s, 9.2, 4.2, 9.6, 4.2)
box(s, 3.1, 5.8, 6.1, 1.05, "存檔（logs/）", ["pushed/<領域>/state.json：讀到哪、開著與今天的每一件；結束的另寫 <日期>.jsonl", "checks/<領域>/state.json：每一項上一次的清單、對話裡的那幾則"],
    SAVE, size=9.5)
arrow(s, 6.15, 5.5, 6.15, 5.8, color=SAVE)
box(s, 9.6, 5.8, 3.35, 1.05, "可以調的數字（config.py）", [f"合在一起 {N['merge']} 秒、等 {N['wait']} 秒、更新隔 {N['update']} 秒、收起來 {N['quiet']} 秒、對話最多 {N['chat']} 件"],
    T.TEXT_2, size=9.5, tint=0.9)
box(s, 0.4, 5.8, 2.3, 1.05, "AI（之後）", ["第 ④ 段才接上"], AI, size=9.5, tint=0.92, line=AI, dash=True)
code(s, [("tick", "每秒一圈"), ("wire", "推來的事件接上清單"), ("s_pushed", "網頁讀推來的事件"), ("s_checks", "網頁讀定期檢查")])

s = content("每一秒做什麼：一圈的順序", sub=f"網頁伺服器開著就在背景每 {N['tick']:g} 秒跑一圈；三件事照順序做完、存檔，網頁另外每 2 秒來讀一次")
steps = [("每 1 秒", "背景的一圈開始", T.TEXT_2), ("① 追蹤", "你設的提醒（到了、做完）", PRO), (f"② 定期檢查", f"到時間的那幾項讀一次（「{CHK['label']}」每 {CHK['every']} 秒）", PRO),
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
          (4, "要確認的：Excel 寫的問題（之後 AI 照這幾題查）")]
NOTE_R = [(1, f"同一張卡片原地更新，到第 {v5['version']} 版寫「結束了」"), (2, f"工作包{FLOW['done']['say']}（流程卡的最後一步）"), (3, "結束：為什麼結束"),
          (4, f"清單解除那一則（{c2['t']}）：卡片 {v1['t']} 就出來了，之後原地更新，所以在它上面")]
for k, notes_ in enumerate((NOTE_L, NOTE_R)):
    x = 5.2 if k == 0 else 11.55
    text(s, x, 1.75, 1.4 if k else 1.45, 4.3, [[(NUM[no - 1] + " ", {"size": 10, "bold": True, "color": MAN}), (say, {"size": 9.5})] for no, say in notes_],
         margin=0.04, after=6, name="標號說明")
code(s, [("h_card", "卡片怎麼畫"), ("h_checks", "一則怎麼畫"), ("n_chat", "對話裡最多幾件")])

# ---------------------------------------------------------------- 三、規則
section_mark("三、規則：流程圖")
divider("三、規則：流程圖", ["一筆紀錄進來之後 → 什麼時候說、什麼時候結束 → 定期檢查怎麼比 → 兩支怎麼接起來", "每一個菱形是程式判的一個問題；旁邊灰字是車斷線那一段走到這裡的例子"])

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

s = content("定期檢查：每一項怎麼看、怎麼比", sub=f"一項＝看什麼（讀法檔的一個查法）＋多久一次＋什麼時候說；現在內建一項「{CHK['label']}」（讀法檔的 checks 一節，人改）")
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

s = content("兩支怎麼接起來：清單幫推來的事件判「恢復了沒」", sub="推來的事件只看事件紀錄，不知道車回來了沒；調度系統自己的清單知道——同一圈先讀清單，推來的事件拿來用兩次")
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

# ---------------------------------------------------------------- 四、人改的、開關、存檔
section_mark("四、人改的、開關、存檔")
divider("四、人改的、開關、存檔", ["換一個系統只改人改的文件、不改程式；兩個開關由人開；重新啟動接著做"])

s = content("哪些是人改的、哪些是程式做的", sub="分清楚：人改的是「判斷用的資料」（換一個系統就不一樣）；程式只有通用的規則（每個系統都一樣、算得出對錯）")
rows = [["人改的文件", "寫什麼", "程式拿它做什麼"],
        [f"推來的事件表（Excel，{os.path.basename(TB['file'])}）", f"每一種 WARN、ERROR 一列：啟用（是／否）、白話、預設問題、壓住、要人處理（現在 {TB['rows']} 列：是 {TB['yes']}、否 {TB['no']}）",
         "對表判算不算、卡片上的字、要確認的那幾題；寫錯的列標出來不拿來用"],
        ["讀法檔的 checks 一節（rmf.service.json）", f"每一項看哪一個清單、幾秒一次、哪些不算、一筆說到哪些東西（現在「{CHK['label']}」：每 {CHK['every']} 秒）",
         "讀、比、寫一則；清單上的東西給推來的事件"],
        ["資料地圖（MAP.md〈事件〉）", "事件的哪一欄算哪一種東西（robot 算車、station 算站…）", "找一筆說到的東西，判是不是同一件"],
        ["流程卡（FLOWS.md）", f"工作包的名字從哪一筆來、最後一步與結束的幾種", "學名字、判工作包結束了沒"],
        ["事件字典（dictionary.json）", "每一種事件的意思、是哪一部分", "說不到東西的照「同一部分」合；Excel 寫錯時對它"]]
table(s, 0.4, 1.55, 12.55, rows, [3.1, 5.2, 4.25], size=10, h_row=0.62, fills={(i, 0): (DOC, 0.85) for i in range(1, len(rows))})
box(s, 0.4, 5.55, 6.15, 1.25, "程式（每個系統都一樣）", ["讀、對、合成一件的五條、結束的三條、什麼時候說、存檔與重新啟動；秒數在 config.py"], PRO, size=10.5, tint=0.9)
box(s, 6.8, 5.55, 6.15, 1.25, "要多推一種事件？", ["在 Excel 加一列（啟用寫「是」）；網頁「推來的事件」那一頁按「重新讀取」就看得到寫錯的地方，不用改程式"], DOC, size=10.5, tint=0.9)
code(s, [("t_load", "讀 Excel、檢查每一列"), ("t_match", "對表"), ("c_items", "讀 checks 一節")])

s = content("兩個開關與可以調的數字", sub="開關在網頁左側「背景」，改了馬上生效、存起來；數字在「系統參數」那一頁（重新啟動之後才用新的值），出廠值在 config.py")
rows = [["開關", "出廠", "開著", "關著"],
        ["自動推播（推來的事件）", "開" if N["pushed_auto"] else "關", "對話裡一件一張卡片、變了更新", "照樣讀、照樣合，只在「推來的事件」那一頁；打開時不補發，說一次關著的時候來了幾件"],
        ["定期檢查", "開" if N["check_auto"] else "關", "清單變了在對話裡說一則", "照樣讀、照樣比，只在「定期檢查」那一頁；打開時不補發，說一次關著的時候新的幾件、解除幾件"]]
table(s, 0.4, 1.55, 12.55, rows, [2.6, 0.9, 3.6, 5.45], size=10.5, h_row=0.6)
rows = [["數字", "現在", "做什麼"],
        ["合在一起的時間", f"{N['merge']} 秒", "同一個東西的下一筆在這段時間內就併進同一件；結束前也等這麼久"],
        ["第一則等多久", f"{N['wait']} 秒", "同時來的先合好再說"],
        ["更新至少隔多久", f"{N['update']} 秒", "內容變了也不會一直跳"],
        ["收起來", f"{N['quiet']} 秒", "這麼久沒有新的紀錄就收起來"],
        ["對話裡最多幾件", f"{N['chat']} 件", "其他的到那一頁看"],
        ["定期檢查多久一次", f"{CHK['every']} 秒", "寫在讀法檔（人改），不在 config.py"]]
table(s, 0.4, 3.6, 12.55, rows, [2.6, 1.3, 8.65], size=10.5, h_row=0.42)
code(s, [("cfg_pushed", "出廠值"), ("p_switch", "左側開關存起來")])

s = content("存檔與重新啟動：接著做，不漏、不重複", sub="兩支都把現在的樣子存在 logs/ 底下；網頁伺服器重新開，從存檔接著讀、接著比")
box(s, 0.4, 1.55, 6.15, 2.6, "推來的事件：logs/pushed/<領域>/", ["state.json：讀到第幾號、今天每一種的次數、學到的名字與結束了的工作包、開著與今天結束的每一件（變了才寫）",
                                                         "<日期>.jsonl：結束、收起來、併進別的的一件，一件一行（每一筆、為什麼合在一起）",
                                                         "換了一天：次數歸零、只留開著的件"], SAVE, size=10.5, tint=0.9)
box(s, 6.8, 1.55, 6.15, 2.6, "定期檢查：logs/checks/<領域>/", ["state.json：每一項上一次的清單（每一件第一次看到的時間）、最後一次的結果、對話裡的那幾則（最多 "
                                                       f"{N['lines_max']} 則）、開關關著的那一段"], SAVE, size=10.5, tint=0.9)
for k, (head, say) in enumerate((("重新開：推來的事件", "從存的那一號接著讀：中間的一筆不漏、讀過的不重複；開著的件接著合、接著等結束。"),
                                 ("重新開：定期檢查", "跟存的上一份清單比：已經在清單上的不再當成新的說。"),
                                 ("資料庫重建或還原過", "讀到的那一號已經不是原來那一筆：說一次，從新的資料庫接著讀；時間不比讀過的新的不再算（還原回來的舊紀錄不再推一次）。"))):
    box(s, 0.4 + k * 4.2, 4.45, 4.0, 1.75, head, [say], PRO, size=10.5, tint=0.9)
code(s, [("w_read", "從存的那一號接著讀"), ("w_save", "推來的事件存檔"), ("c_save", "定期檢查存檔")])

# ---------------------------------------------------------------- 五、怎麼量、接下來
section_mark("五、怎麼量、接下來")
divider("五、怎麼量、接下來", ["七段錄好的照現在的程式重播核對；還沒做的與限制"])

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

s = content("還沒做的與限制", sub="定期檢查與推來的事件照「推來的事件」五段走：① 事件表 ✓ → ② 錄事件 ✓ → ③a 合成一件 ✓ → ③b 定期檢查（前半 ✓）→ ④ AI 一件一段 → ⑤ 知識拓樸")
box(s, 0.4, 1.55, 6.15, 2.45, "接下來（③b 後半，介面示意等你看）", ["程式會的另外兩種：某個東西的現況（例：tb1 的電量低於 30 才說）、太久沒動（例：工作包停在同一步超過 10 分鐘）",
                                                         "那一頁用點的新增（按鈕都是程式從名單與讀法檔列的）；/check add 同一組按鈕",
                                                         "用說的（AI 從程式會的幾種挑；對不上的交給 AI 定期看）在 ④"], PRO, size=10.5, tint=0.9)
box(s, 6.8, 1.55, 6.15, 2.45, "之後（④、⑤）", ["④ 一件開了、程式整理好，交給 AI 照手冊寫一段（要確認的那幾題先查好）",
                                           "⑤ 知識拓樸：哪幾種事件常一起出現、誰引起誰，讓合成一件更準"], AI, size=10.5, tint=0.92, line=AI, dash=True)
LIMITS = [("#186", f"系統層的一件（例：MQTT 斷線）沒有「恢復」可以結束：表上沒有地方寫恢復的代碼，壓住會一直壓到 {N['quiet'] // 60} 分鐘收起來"),
          ("#187", "「否」的筆附進一件時也會更新那一則、把收起來往後延（待辦記的：七段疊在一起量時，「tb1 跟計畫不符」那一件附了 37 筆交通層的紀錄、更新 12 次）"),
          ("列不到一個週期的", f"清單上出現不到 {CHK['every']} 秒就解除的，定期檢查看不到（七段裡量到 {sum(len(m['observed']) for m in D['measure'])} 筆，記成觀察）；推來的事件照樣有"),
          ("卡片的行數", "「合成 N 筆」只算推來的那幾筆；工作包完成那一行是學到的結束，不算在 N 裡（之後跟 ④ 一起看要不要標出來）")]
text(s, 0.4, 4.25, 12.55, 0.35, [[("限制（記在待辦與設計筆記）", {"size": 12.5, "bold": True})]], margin=0.02, check=False)
for k, (head, say) in enumerate(LIMITS):
    y = 4.65 + k * 0.56
    chip(s, 0.4, y, 1.9, 0.44, head, MAN, 10)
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
