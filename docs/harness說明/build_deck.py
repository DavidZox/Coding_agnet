"""harness 系統說明的簡報（python-pptx；不是專案的程式）：讀 deck_data.py 寫的 JSON，排成一章一章的投影片。
版面跟調度系統剪報一樣（docs/調度系統剪報/build_deck.py：顏色是誰做的、左邊三格、右邊原文；小工具照抄那一份，改一邊記得看另一邊）。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/harness說明/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 harness系統說明.pptx。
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
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "harness系統說明.pptx")
D = json.load(open(sys.argv[1], encoding="utf-8"))
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
ACTC = {"程式": T.ACCENT_1, "AI": T.ACCENT_2, "系統": T.ACCENT_5, "人": T.ACCENT_6, "程式＋AI": T.ACCENT_2, "資料": T.ACCENT_4, "存檔": T.ACCENT_3}
ACTN = {"程式": "程式", "AI": "AI", "系統": "系統（調度系統）", "人": "人", "程式＋AI": "程式＋AI"}
W, H = 13.333, 7.5
WARN, LINKS, TARGET = [], [], {}

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
L_TITLE, L_SECTION, L_CONTENT = prs.slide_layouts[0], prs.slide_layouts[2], prs.slide_layouts[5]


def place(ph, x, y, w, h):
    ph.left, ph.top, ph.width, ph.height = Inches(x), Inches(y), Inches(w), Inches(h)


for lay, geo in ((L_TITLE, {0: (0.8, 1.6, 11.7, 1.4), 1: (0.8, 3.1, 11.7, 3.8)}), (L_SECTION, {0: (0.8, 2.5, 11.7, 1.2), 1: (0.8, 3.8, 11.7, 2.4)}),
                 (L_CONTENT, {0: (0.4, 0.4, 10.6, 0.7)})):
    for ph in lay.placeholders:
        if ph.placeholder_format.idx in geo:
            place(ph, *geo[ph.placeholder_format.idx])
for lay in (L_TITLE, L_SECTION):
    lay.background.fill.solid()
    lay.background.fill.fore_color.theme_color = T.TEXT_1


# ---------------------------------------------------------------- 字的寬度、折行（照調度系統剪報）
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


def filled(body, w, margin=0.06, after=2):
    """一格字估的高度（英吋）：[[(字, {size…})…]…] 每一段照它自己的字級換行；中文一行約字級的 1.45 倍高（照轉出來的圖量的）。
    放不下時縮小字級用（ask_slides 的整條路、talk_slides 的設提醒走一次）。"""
    total = 0.0
    for para in body:
        size = max(o["size"] for _, o in para)
        total += max(1, len(wrap("".join(t for t, _ in para), capacity(w, 1, size, margin)[0]))) * size * 1.45 / 72 + after / 72
    return total


# ---------------------------------------------------------------- 形狀與字（照調度系統剪報）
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
            if opt.get("url"):          # 網址（參考資料）；跳到別張投影片的是 link
                r.hyperlink.address = opt["url"]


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
         margin=0.1, spacing=1.05, after=0, check=True, name="", dash=False):
    shape = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)) if fill is None and line is None else \
        rect(s, x, y, w, h, fill, tint, line, dash=dash)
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


def table(s, x, y, w, rows, colw, size=11, h_row=0.34, fills=None, bold_col=None):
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


def picture(s, path, x, y, w, h):
    """圖放進 (x, y, w, h) 裡、不變形、置中。"""
    pw, ph = Image.open(path).size
    k = min(w / pw, h / ph)
    s.shapes.add_picture(path, Inches(x + (w - pw * k) / 2), Inches(y + (h - ph * k) / 2), Inches(pw * k), Inches(ph * k))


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


def content(title, actor=None, size=24, key=None, sub=""):
    s = prs.slides.add_slide(L_CONTENT)
    CUR["title"] = title
    s.shapes.title.text = title
    for p in s.shapes.title.text_frame.paragraphs:
        p.alignment = PP_ALIGN.LEFT
        for r in p.runs:
            style(r, size, True, T.TEXT_1)
    s.shapes.title.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    if actor:
        chip(s, W - 2.55, 0.52, 2.15, 0.44, ACTN.get(actor, actor), ACTC[actor], 11)
    if sub:
        text(s, 0.4, 1.08, 12.5, 0.3, [[(sub, {"size": 10.5, "color": T.TEXT_2})]], margin=0.02, check=False)
    if key:
        TARGET[key] = s
    number(s)
    track(s)
    return s


def divider(title, sub, key=None, size=17):
    s = prs.slides.add_slide(L_SECTION)
    CUR["title"] = title
    s.shapes.title.text = title
    for r in s.shapes.title.text_frame.paragraphs[0].runs:
        style(r, 38, True, T.BACKGROUND_1)
    body = s.placeholders[1]
    body.text = ""
    paras(body.text_frame, [[(x, {"size": size, "color": T.BACKGROUND_2})] for x in sub], after=6)
    if key:
        TARGET[key] = s
    track(s)
    return s


def refs_items(refs, size=9):
    """[(檔案:行號, 做什麼)] → 一行一個（藍字是程式的位置）。"""
    return [[(r, {"size": size, "color": T.ACCENT_1}), ("　" + say, {"size": size, "color": T.TEXT_2})] for r, say in refs]


def snippet(s, x, y, w, h, snip, size=8.5, title=None):
    """原文：上面一行寫哪一份、第幾行起，下面照原文（行號在前）。"""
    head = snip["path"] + (f"（第 {snip['start']} 行起）" if snip.get("start") else "")
    text(s, x, y, w, 0.28, [[(title or head, {"size": 9.5, "bold": True, "color": T.ACCENT_4})]], margin=0.02, check=False)
    body = []
    for k, line in enumerate(snip["lines"]):
        for part in line.split("\n"):
            no = f"{snip['start'] + k:>3}│" if snip.get("start") and part == line.split("\n")[0] else "    "
            body.append([(no, {"size": size - 1, "color": T.TEXT_2}), (part if len(part) <= 400 else part[:400] + "…", {"size": size})])
    text(s, x, y + 0.28, w, h - 0.28, body, size=size, fill=T.ACCENT_4, tint=0.94, spacing=1.0, name="原文")


import plain_slides  # noqa: E402  白話版（同一個資料夾；借用這裡的小工具）：章名與封面寫它的張數
CHAPTERS = [   # 第一百零八次使用者「蠻多架構圖的，請幫我重新整個系統性的調整一下敘述的流程」：五段——全貌 → 走一次 → 對字與判意思 → 細節 → 業界對照與參考資料
    ("plain", "一、全貌", f"{plain_slides.count(D)}張看懂", "第一次看只看這一段：它是什麼、九個模組、一句話怎麼走"
     + ("（再五張：AI 每一次收到的原文）" if D.get("chain") else "") + "、網頁怎麼用、邊界、人改的文件、怎麼量、接下來", True),
    ("ch1", "二、走一次", "有人問", "一句「S1 到哪了？」從對話框到回答：每一站收到什麼、做了什麼（含 AI 收到的全文）", bool(D.get("ask"))),
    ("ch2", "二、走一次", "背景等", "說「第二站到了跟我說」：設提醒走一次", bool(D.get("talk"))),
    ("recall_div", "二、走一次", "問先前的", "看目錄 → 載入那幾節 → 照那幾行答 → 程式核對（主 session 同一段對話裡多問一兩次：四、細節〈AI 在哪裡出手（一）〉）", bool(D.get("recall"))),
    ("rules", "三、對字與判意思", "你問的那條路", "哪裡是程式對字、哪裡是 AI 判意思、哪裡是程式核對；句型站、ISO 24617-2、比較與數字的草案、接下來：選項路由、再往後：檢索也用選項", bool(D.get("rules"))),
    ("ch0", "四、細節", "框架與所有文件", "九個模組的程式與內容、出了問題怎麼找、一句話一份（👍／👎）與請它記住、程式框架與所有文件的連結圖、AI 在哪裡出手、五條原則", True),
    ("ch4", "四、細節", "資料文件", "手冊、知識拓樸、流程卡、事件字典、讀法檔、技能說明；兩套文件與第一關", True),
    ("ch8", "四、細節", "看圖", "保留的技能：切塊放大、量到的數字、地圖", bool(D.get("vision"))),
    ("refs", "五、業界對照", "與參考資料", "前面講到業界或論文也有在做的地方，對照集中在這裡；參考資料的清單", True),
]

# =========================== 投影片 ===========================
section_mark("封面與怎麼看")
s = prs.slides.add_slide(L_TITLE)
CUR["title"] = "封面"
s.shapes.title.text = "AI agent harness 系統說明"
s.shapes.title.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
for r in s.shapes.title.text_frame.paragraphs[0].runs:
    style(r, 36, True, T.BACKGROUND_1)
sub = s.placeholders[1]
sub.text = ""
done = "、".join(f"{c[1]}" for c in CHAPTERS if c[4])
paras(sub.text_frame, [[(f"調度系統的 AI 值班助理：你問的、請它盯著的，先查、照手冊做，再用一兩句話說清楚。第一次看，只看「一、全貌」那一段（{plain_slides.count(D)}張）",
                         {"size": 16, "bold": True, "color": T.BACKGROUND_1})],
                       [("接著走一次例子、看哪裡是程式對字哪裡是 AI 判意思，最後是每一塊的細節與業界對照", {"size": 13, "color": T.BACKGROUND_2})],
                       [(f"{D['made']}｜程式 {D['head']}｜這一版有：{done}；其他章照同一個版面陸續補（邊發展邊更新）", {"size": 13, "color": T.BACKGROUND_2})],
                       [("檔案:行號、數字與原文都由 deck_data.py 照現在的程式與紀錄現找；程式改了重產一次就跟著改，找不到要引用的那一行就不產生",
                         {"size": 11, "color": T.BACKGROUND_2})]], align=PP_ALIGN.LEFT, after=6)
track(s)

s = content("怎麼看這份簡報")
text(s, 0.4, 1.3, 6.3, 0.4, [[("五段：全貌 → 走一次 → 對字與判意思 → 細節 → 業界對照", {"size": 15, "bold": True})]], check=False)
y, step = 1.75, min(0.53, 5.4 / len(CHAPTERS))       # 章多了排密一點（到 7.15 為止）
for key, no, name, say, ok in CHAPTERS:
    c = chip(s, 0.4, y, 1.55, min(0.5, step - 0.04), no, T.ACCENT_1 if ok else T.ACCENT_5, 10, 0.75 if ok else 0.85)
    if ok:
        LINKS.append((c, key))
    text(s, 2.05, y - 0.03, 4.85, step, [[(name, {"size": 11.5, "bold": True, "color": T.TEXT_1 if ok else T.TEXT_2})],
                                      [(say, {"size": 9 if step >= 0.53 else 8.5, "color": T.TEXT_2})]], margin=0.02, check=False)
    y += step
text(s, 7.0, 1.3, 6.0, 0.4, [[("顏色＝誰做的", {"size": 15, "bold": True})]], check=False)
y = 1.8
for a, b in (("程式", "harness 照寫好的規則做事：讀、串、核對、存檔、等"),
             ("AI", "只在程式確定不了的地方出手；能回什麼由程式給的格式限定，回來的由程式核對"),
             ("系統", "調度系統自己：派車、記事件、資源監控。我們只讀、一個檔都不改"),
             ("人", "在網頁問、按按鈕、按「對」的人")):
    chip(s, 7.0, y, 2.2, 0.42, ACTN[a], ACTC[a], 10.5)
    text(s, 9.3, y - 0.04, 3.7, 0.62, [b], size=10, check=False)
    y += 0.68
text(s, 7.0, y + 0.1, 6.0, 0.95, [[("紫色", {"size": 10.5, "bold": True, "color": T.ACCENT_4}),
                                  ("＝資料（不是程式）：手冊、知識拓樸、流程卡、事件字典、讀法檔、技能說明。換一套系統，換的是這些。", {"size": 10.5})],
                                 [("綠色", {"size": 10.5, "bold": True, "color": T.ACCENT_3}), ("＝存檔：每一步做了什麼都留下來，之後查得到、讀得回來。", {"size": 10.5})]],
     fill=T.ACCENT_4, tint=0.93, check=False)
text(s, 7.0, y + 1.15, 6.0, 0.5, [[("可以點：", {"size": 10, "bold": True, "color": T.ACCENT_1}),
                                  ("章節的按鈕、藍色字（放映時點；編輯畫面 Ctrl＋點）", {"size": 10})]], margin=0.02, check=False)
text(s, 7.0, y + 1.6, 6.0, 0.75, [[("業界對照：", {"size": 10, "bold": True, "color": T.ACCENT_1}),
                                  ("講到業界或論文也有在做的地方，對照都集中在最後一段（左邊我們、中間業界或論文、右邊一樣嗎）："
                                   "先一覽、再一張一張、最後參考資料（", {"size": 10}), ("點這裡", {"size": 10, "color": T.ACCENT_1, "link": "peer_all"}),
                                  ("；資料夾 docs/參考資料/）", {"size": 10})]], margin=0.02, check=False)

# ---------------------------------------------------------------- 白話版（plain_slides.py）
import peer_slides  # noqa: E402  業界對照（docs/參考資料/refs.py）：各段講到時先記下來（slide），最後一段〈五、業界對照與參考資料〉一起產生
peer_slides.load(sys.modules[__name__])
plain_slides.slides(globals(), D)
if D.get("rules"):
    import rules_slides  # noqa: E402  規則地圖：你問的那條路（同一個資料夾；借用這裡的小工具）
    rules_slides.build(sys.modules[__name__], D)
    peer_slides.slide("option_routing")         # 選項路由（第一百零九次）：業界怎麼說，放在五、業界對照
    peer_slides.slide("entity_options")         # 檢索也用選項（第一百零九次，實體連結）：業界怎麼說

# ---------------------------------------------------------------- 第 0 章
section_mark("四、細節：框架與所有文件")
divider("四、細節：框架與所有文件", ["系統框架：每一個模組的程式與內容在哪；出了問題照順序一層一層看；一個模組一個資料夾（九個模組那張圖與五步在「一、全貌」）",
                                "有哪些部分、各做什麼、在哪個模組；一句話一份：之後整理經驗、改手冊從這裡讀（#編號、收據、工作的資料夾、壓縮與回顧之後補）；請它記住",
                                "程式框架與所有文件：誰叫誰、誰讀哪一份、誰寫哪裡", "AI 在哪裡出手、程式怎麼收；為什麼這樣分"], key="ch0")

import frame_slides  # noqa: E402  系統框架那四張（同一個資料夾；借用這裡的小工具）
import five_slides  # noqa: E402  通用的五步、最新架構那四張（同一個資料夾；借用這裡的小工具）
frame_slides.slides(globals(), D["frame"], D.get("ask"))
peer_slides.slide("framework")
five_slides.slides(globals(), D["five"])
peer_slides.slide("framework_layout")   # 手冊、知識拓樸、技能檔，業界同時都有嗎（第一百二十二次，使用者問的）
peer_slides.slide("read_size")          # 讀多少：程式定、太長就提煉、要細節回存檔看（第一百二十二次之二，使用者問的；第一百二十三次放進來）
peer_slides.slide("grow")
peer_slides.slide("memory")
peer_slides.slide("lookup")

PART = {p["name"]: p for p in D["parts"]}


def box(s, x, y, w, h, name, say, who, dash=False, size=10.5):
    c = rect(s, x, y, w, h, ACTC[who], 0.82, line=ACTC[who] if dash else None, dash=dash, lw=1.25)
    paras(frame(c, 0.05, MSO_ANCHOR.MIDDLE), [[(name, {"size": size, "bold": True, "color": ACTC[who]})], [(say, {"size": 8, "color": T.TEXT_1})]],
          align=PP_ALIGN.CENTER)
    return c


BACK = [p["name"] for p in D["parts"] if p["lane"] == "背景"]
PAGES = (("每一塊做什麼、在哪裡（一）：網頁、主 session、交辦", ["網頁", "第一關", "主對話（主 session）", "交辦", "領域 session"]),
         ("每一塊做什麼、在哪裡（二）：技能、核對、存檔", ["技能", "問車在哪、工作走到哪", "提煉", "回報與核對", "存檔與回憶", "一句話一份"]),
         ("每一塊做什麼、在哪裡（三）：背景", BACK))
if sorted(n for _, ns in PAGES for n in ns) != sorted(PART):
    sys.exit("[ERROR] deck_data.py 的 parts() 變了：build_deck.py 的 PAGES 要給每一塊一頁")
for n_, (title, names) in enumerate(PAGES):
    s = content(title, key=f"parts{n_}", sub="誰判斷：程式／AI；模組照程式的位置（四、細節：框架〈系統框架〉）；程式的位置是現在的檔案:行號（重產時現找）")
    rows = [["部分", "模組", "做什麼", "誰判斷", "程式在哪", "讀的資料"]]
    fills = {}
    for p in [PART[n] for n in names]:
        fills[(len(rows), 3)] = (ACTC[p["who"]], 0.8)
        fills[(len(rows), 1)] = (T.ACCENT_1, 0.9)
        rows.append([[(p["name"], {"bold": True})], [("、".join(p["mods"]), {"size": 8.5, "bold": True, "color": T.ACCENT_1})], p["what"],
                     [(p["who"], {"bold": True, "color": ACTC[p["who"]]})],
                     [(f"{r.replace('agent_core/', '', 1)}　{say}" + ("\n" if k < len(p["refs"]) - 1 else ""), {"size": 8, "color": T.ACCENT_1}) for k, (r, say) in enumerate(p["refs"])],
                     [("\n".join(p["data"]) or "—", {"size": 8, "color": T.ACCENT_4})]])
    tb = table(s, 0.4, 1.45, 12.5, rows, [1.45, 1.05, 3.6, 0.85, 3.6, 1.95], size=9.5, h_row=min(0.62, 5.55 / len(rows)), fills=fills)
    tb.table.rows[0].height = Inches(0.32)
    if names == BACK:
        text(s, 0.4, 6.3, 12.5, 0.8, [[("背景跟前景分開：", {"size": 10, "bold": True}),
                                      ("追蹤、提醒、定期檢查都在網頁伺服器的背景每秒讀（自己一把鎖，不是對話那一把），AI 在回答時照樣更新；通知另外一則，"
                                       "不進 AI 的對話紀錄——主 session 只看目錄（在追的、通知各幾行），問先前的才載入那幾行。"
                                       "定期檢查每 5 秒看調度系統的「要人處理的」，有新的、解除的才說，你加的（用點的或用說的）照條件說；有開關（出廠關，關著照樣看）。"
                                       "系統推來的事件 2026-12-27 收起來（為什麼、留下什麼：另一份〈定期檢查與追蹤〉）。", {"size": 10})]],
             fill=T.ACCENT_1, tint=0.93, check=False)

# ---------------------------------------------------------------- 第 0 章：程式框架與所有文件（framework.py 算的圖與表）
F = D["framework"]
GN = {g["key"]: g["name"] for g in F["code"] + F["runtime"] + F["human"]}
GN.update({"系統": "調度系統", "程式框架": "程式框架（每一組）", "給 AI 的字": "給 AI 的字（prompts/）", "系統的知識": "系統的知識（skills_system/）"})


def brk(text):
    """「、」後面加一個看不到的斷點（LibreOffice 不會在英文字之間的「、」換行，整串當成一個字硬切）。"""
    return text.replace("、", "、\u200b")


def lines_of(refs):
    """[(檔案, 行號)] → 「檔案:行、行」（同一個檔案的併在一起）。"""
    by = {}
    for f, n in refs:
        by.setdefault(f, []).append(str(n))
    return "\n".join(f"{f}:{'、'.join(ns)}" for f, ns in by.items())


# 一張圖：上＝人看的文件、中＝程式框架（一組一格；左邊是調度系統）、下＝程式讀的文件與存檔。位置照組的 key 排（新的組沒有位置就停）；
# 線照 framework.py 算的：黑＝誰叫誰（每一條都畫，畫不出來就停）、紫／綠＝這一層讀／寫那一包（每一份誰讀寫在框裡）、灰虛線＝寫哪一塊。
POS = {"interface": (0, 0), "main": (1, 0), "domain": (2, 0), "skill": (3, 0), "common": (5, 0),
       "retrieval": (0, 1), "background": (1, 1), "check": (2, 1), "records": (3, 1), "vision": (4, 1), "evals": (5, 1)}
H_ORDER = ["h_source", "h_now", "h_entry", "h_plan", "h_why", "h_todo", "h_decks"]
PKGS = [("系統的知識", "skills_system/；換一套系統，換的是這些", T.ACCENT_4, 0.88, 2.9, 2),
        ("技能說明", "skills_system/", T.ACCENT_4, 0.94, 2.55, 2), ("給 AI 的字", "prompts/；改字不用改程式", T.ACCENT_2, 0.9, 4.1, 3)]
if set(POS) != {g["key"] for g in F["code"]} or set(H_ORDER) != {g["key"] for g in F["human"]}:
    sys.exit("[ERROR] framework.py 的組變了：build_deck.py 的 POS（程式）或 H_ORDER（人看的文件）要給新的組位置")
Y1, H1, Y2, H2, Y3, DH = 1.42, 0.9, 2.55, 2.36, 5.15, 0.8
CX0, BW, BH, GX, YA, YB = 1.72, 1.56, 0.7, 1.93, 2.87, 3.95
SYS_L, SYS_R, STRIP, LOW = 0.55, 1.5, 2.72, 4.78


def gx(c):
    return CX0 + c * GX


def gy(r):
    return (YA, YB)[r]


def seg(s, x1, y1, x2, y2, color, dash=False, width=1.25):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.theme_color = color
    c.line.width = Pt(width)
    if dash:
        c.line.dash_style = MSO_LINE_DASH_STYLE.DASH


def route(s, pts, color, dash=False, width=1.25):
    """折線：最後一段有箭頭。"""
    for (x1, y1), (x2, y2) in zip(pts[:-2], pts[1:-1]):
        seg(s, x1, y1, x2, y2, color, dash, width)
    arrow(s, *pts[-2], *pts[-1], color, width, dash)


def label(s, x, y, w, say, align=PP_ALIGN.LEFT, color=T.TEXT_2):
    text(s, x, y, w, 0.17, [[(say, {"size": 7, "color": color})]], margin=0, align=align, check=False)


def spot(files):
    """一包文件放在哪：一份寫檔名；短的寫檔名；同名的寫「*/名字」；其他寫資料夾與份數（最上層的寫檔名，不寫一個「/」）。"""
    fs = [f.split("/", 1)[1] if f.startswith(("prompts/", "skills_system/")) else f for f in files]
    names = "、".join(fs)
    if len(fs) == 1 or len(names) <= 22:
        return names
    base = {os.path.basename(f) for f in fs}
    if len(base) == 1:
        return f"*/{base.pop()}：{len(fs)} 份"
    return "、".join(dict.fromkeys(os.path.dirname(f) + "/" if "/" in f else f for f in fs)) + f"：{len(fs)} 份"


def flow(s, a, b, say):
    """黑線的畫法：旁邊的直接連；左上到調度系統走最上面那一條；第一排到第二排更遠的走最下面那一條。"""
    if b == "系統":
        c, r = POS[a]
        if c == 0:
            route(s, [(gx(0), gy(r) + BH / 2), (SYS_R, gy(r) + BH / 2)], T.TEXT_1)
            return
        if r == 0:
            x = gx(c) + BW / 2
            route(s, [(x, YA), (x, STRIP), (SYS_R, STRIP)], T.TEXT_1)
            label(s, x - 2.6, STRIP - 0.17, 2.5, say, PP_ALIGN.RIGHT)
            return
    elif b in POS:
        (c1, r1), (c2, r2) = POS[a], POS[b]
        if r1 == r2 and abs(c1 - c2) == 1:
            x1, x2 = (gx(c1) + BW, gx(c2)) if c2 > c1 else (gx(c1), gx(c2) + BW)
            route(s, [(x1, gy(r1) + BH / 2), (x2, gy(r1) + BH / 2)], T.TEXT_1)
            return
        if c1 == c2 and abs(r1 - r2) == 1:
            x = gx(c1) + BW / 2
            y1, y2 = (gy(r1) + BH, gy(r2)) if r2 > r1 else (gy(r1), gy(r2) + BH)
            route(s, [(x, y1), (x, y2)], T.TEXT_1)
            label(s, x - 1.56, (YA + BH + YB) / 2 - 0.09, 1.5, say, PP_ALIGN.RIGHT)
            return
        if abs(c1 - c2) == 1 and abs(r1 - r2) == 1:
            k1, k2 = (0.8, 0.2) if c2 > c1 else (0.2, 0.8)
            y1, y2 = (gy(r1) + BH, gy(r2)) if r2 > r1 else (gy(r1), gy(r2) + BH)
            p1, p2 = (gx(c1) + k1 * BW, y1), (gx(c2) + k2 * BW, y2)
            route(s, [p1, p2], T.TEXT_1)
            mx = (p1[0] + p2[0]) / 2
            if (c2 > c1) == (r2 > r1):
                label(s, mx + 0.12, (YA + BH + YB) / 2 - 0.15, 1.6, say)
            else:
                label(s, mx - 1.75, (YA + BH + YB) / 2 - 0.02, 1.6, say, PP_ALIGN.RIGHT)
            return
        if r1 == r2 == 0 and c2 > c1 + 1:          # 第一排隔了幾格：從框的上面繞（在往調度系統那一條的下面），字寫在起點的左邊
            x1, x2, y = gx(c1) + 0.72 * BW, gx(c2) + 0.28 * BW, YA - 0.075
            route(s, [(x1, YA), (x1, y), (x2, y), (x2, YA)], T.TEXT_1)
            label(s, gx(c1), YA - 0.16, x1 - gx(c1) - 0.06, say, PP_ALIGN.RIGHT)
            return
        if r1 == 0 and r2 == 1 and c2 > c1 + 1:
            gap = gx(c1) + BW + (GX - BW) / 2
            tx = gx(c2) + BW / 2
            route(s, [(gx(c1) + BW, YA + BH - 0.12), (gap, YA + BH - 0.12), (gap, LOW), (tx, LOW), (tx, YB + BH)], T.TEXT_1)
            label(s, gap + 0.1, LOW + 0.01, 2.0, say)
            return
    sys.exit(f"[ERROR] 黑線 {a} → {b} 在圖上沒有畫法：POS 換位置，或在 build_deck.py 的 flow() 加一種")


s = content("程式框架與所有文件：一張圖", key="frame",
            sub="黑線＝誰叫誰；紫＝程式讀這一包（每一份誰讀寫在框裡）；綠＝寫存檔；灰虛線＝這一份寫那一塊。線都在程式裡找得到那一行（後面三張表）")
# 上：人看的文件
rect(s, 0.3, Y1, W - 0.6, H1, T.TEXT_2, 0.92)
text(s, 0.38, Y1 + 0.02, 6, 0.2, [[("人看的文件（開發用；程式不讀）", {"size": 8.5, "bold": True, "color": T.TEXT_2})]], margin=0, check=False)
HX = {k: 0.4 + n * 1.82 for n, k in enumerate(H_ORDER)}
for g in F["human"]:
    text(s, HX[g["key"]], Y1 + 0.22, 1.62, H1 - 0.28, [[(g["name"], {"size": 8.5, "bold": True})], [(g["what"], {"size": 7, "color": T.TEXT_2})]],
         size=7, fill=T.BACKGROUND_1, tint=0, margin=0.05, name=g["name"])
skipped = []
for e in F["explains"]:
    x = HX[e["from"]] + 0.81
    if e["to"] == "程式框架":
        route(s, [(x, Y1 + H1 - 0.06), (x, Y2)], T.TEXT_2, dash=True)
    elif e["to"] in HX and abs(H_ORDER.index(e["to"]) - H_ORDER.index(e["from"])) == 1:
        x1, x2 = (HX[e["from"]] + 1.62, HX[e["to"]]) if HX[e["to"]] > HX[e["from"]] else (HX[e["from"]], HX[e["to"]] + 1.62)
        route(s, [(x1, Y1 + 0.22 + (H1 - 0.28) / 2), (x2, Y1 + 0.22 + (H1 - 0.28) / 2)], T.TEXT_2, dash=True)
    elif e["to"] == "系統的知識" and H_ORDER.index(e["from"]) == 0:
        route(s, [(0.45, Y1 + H1 - 0.06), (0.45, Y3)], T.TEXT_2, dash=True)
    else:
        skipped.append(e)
# 中：程式框架與左邊的調度系統
rect(s, 1.62, Y2, W - 0.3 - 1.62, H2, T.ACCENT_1, 0.95)
text(s, 7.6, Y2 + 0.02, W - 0.3 - 7.7, 0.2, [[("程式框架：九個模組＋看圖、評測（藍＝程式、橘＝AI、淺橘＝程式為主）",
                                               {"size": 8, "bold": True, "color": T.ACCENT_1})]], margin=0, align=PP_ALIGN.RIGHT, check=False)
box(s, SYS_L, Y2, SYS_R - SYS_L, H2, "調度系統", "網頁 API、事件資料庫\n\n只讀，一個檔都不改", "系統", size=9.5)
for g in F["code"]:
    c, r = POS[g["key"]]
    n = len([f for f in g["files"] if f.endswith(".py") and not f.endswith("__init__.py")])
    box(s, gx(c), gy(r), BW, BH, g["name"], f"{g['say']}\n{n} 支程式", g["who"], dash=not g["wired"], size=9)
for f in F["flows"]:
    flow(s, f["a"], f["b"], f["say"])
# 下：程式讀的三包與存檔
readers = {}
for r in F["reads"]:
    readers.setdefault(r["to"], [])
    short = next(g["short"] for g in F["code"] if g["key"] == r["from"])
    if short not in readers[r["to"]]:
        readers[r["to"]].append(short)
x = 0.3
for pkg, sub_, color, tint, w, cols in PKGS:
    rect(s, x, Y3, w, 7.1 - Y3, color, tint)
    text(s, x + 0.08, Y3 + 0.02, w - 0.1, 0.2, [[(pkg, {"size": 8.5, "bold": True, "color": color}), (f"（{sub_}）", {"size": 7, "color": T.TEXT_2})]],
         margin=0, check=False)
    groups = [g for g in F["runtime"] if g["pkg"] == pkg]
    bw = (w - 0.1 * (cols + 1)) / cols
    for k, g in enumerate(groups):
        bx, by = x + 0.1 + (k % cols) * (bw + 0.1), Y3 + 0.25 + (k // cols) * (DH + 0.06)
        text(s, bx, by, bw, DH, [[(g["name"], {"size": 8, "bold": True, "color": color})], [(brk(spot(g["files"])), {"size": 6.5, "color": T.TEXT_2})],
                                 [("← " + "、".join(readers[g["key"]]), {"size": 7, "color": T.ACCENT_1})]],
             size=7, fill=T.BACKGROUND_1, tint=0, margin=0.04, name=g["name"])
    route(s, [(x + w / 2, Y2 + H2), (x + w / 2, Y3)], T.ACCENT_4 if color == T.ACCENT_4 else T.ACCENT_2, width=1.75)
    label(s, x + w / 2 + 0.06, Y2 + H2 + 0.05, 2.5, "每一個 AI 的地方讀自己的字" if pkg == "給 AI 的字" else "讀", color=color)
    x += w + 0.12
w = W - 0.3 - x
rect(s, x, Y3, w, 7.1 - Y3, T.ACCENT_3, 0.88)
text(s, x + 0.08, Y3 + 0.02, w - 0.1, 0.2, [[("存檔", {"size": 8.5, "bold": True, "color": T.ACCENT_3}), ("（logs/；每一步都留下來）", {"size": 7, "color": T.TEXT_2})]],
     margin=0, check=False)
logs_ = [(wr["what"], " ← " + next(g["short"] for g in F["code"] if g["key"] == wr["from"])) for wr in F["writes"]]
lw_, lh_ = w - 0.2, 7.1 - Y3 - 0.28
for lsz in (6.5, 6, 5.5):                     # 存檔的種類變多、放不下就小半號（跟 text() 的檢查同一個算法；5.5 還放不下照樣印 WARN）
    mu_, ml_ = capacity(lw_, lh_, lsz, 0.04, 0.95 * 1.2)
    if sum(len(wrap(a + b, mu_)) for a, b in logs_) <= ml_:
        break
text(s, x + 0.1, Y3 + 0.23, lw_, lh_, [[(a, {"size": lsz}), (b, {"size": lsz, "color": T.ACCENT_1})] for a, b in logs_],
     size=lsz, fill=T.BACKGROUND_1, tint=0, margin=0.04, spacing=0.95, name="存檔")
route(s, [(x + w / 2, Y2 + H2), (x + w / 2, Y3)], T.ACCENT_3, width=1.75)
label(s, x + w / 2 + 0.06, Y2 + H2 + 0.05, 1.5, "寫", color=T.ACCENT_3)
if skipped:
    WARN.append("〈程式框架與所有文件〉沒畫的灰虛線（表上有）：" + "、".join(f"{e['from']}→{e['to']}" for e in skipped))

# 第一百零九次：「檔案」那一欄拿掉，併進〈每一個模組：程式在哪、內容在哪〉（同一份；frame_slides.py），這一張只留叫誰、寫哪裡
s = content("程式框架：每一個模組叫誰（黑線）、寫哪裡（綠線）",
            sub="叫誰、寫哪裡後面是那一行（檔案:行號）；每一個模組有哪些檔案在〈每一個模組：程式在哪、內容在哪〉；「設定與共用」大家都用、「評測與守門」測全部，不畫線")
rows = [["模組", "誰判斷", "叫誰（黑線）", "寫的存檔（綠線）"]]
fills = {}
for g in F["code"]:
    fills[(len(rows), 1)] = (ACTC[g["who"]], 0.8)
    calls = [f for f in F["flows"] if f["a"] == g["key"]]
    writes = [w for w in F["writes"] if w["from"] == g["key"]]
    call_runs, write_runs = [], []
    for k, f in enumerate(calls):
        call_runs += [(f"{GN[f['b']]}：{f['say']}　", {"size": 7.5}), (f["ref"].replace("agent_core/", "", 1) + ("\n" if k < len(calls) - 1 else ""), {"size": 7, "color": T.ACCENT_1})]
    for k, w in enumerate(writes):
        write_runs += [(w["what"].split("：")[0] + "　", {"size": 7.5}),
                       (f"{w['by'].replace('agent_core/', '', 1)}:{w['line']}" + ("\n" if k < len(writes) - 1 else ""), {"size": 7, "color": T.ACCENT_1})]
    rows.append([[(g["name"], {"bold": True, "size": 8.5})], [(g["who"], {"bold": True, "color": ACTC[g["who"]], "size": 8})],
                 call_runs or [("—", {"size": 7.5})], write_runs or [("—", {"size": 7.5})]])
table(s, 0.4, 1.42, 12.5, rows, [1.7, 0.9, 6.0, 3.9], size=8, h_row=0.28, fills=fills)

prompt_rows = {}
for r in F["reads"]:
    if r["doc"].startswith("prompts/"):
        prompt_rows.setdefault(r["doc"], []).append((r["by"], r["line"]))
s = content(f"給 AI 的字：{len(prompt_rows)} 份，每一份誰讀（改了影響哪裡）", "AI",
            sub="照程式裡寫的檔名找出來的（prompt_files 讀）；改字不用改程式，改了跑對應的真模型評測（CLAUDE.md〈每一次修改的測試〉第 3 條）")
docs_ = sorted(prompt_rows)
half = (len(docs_) + 1) // 2
for col, chunk in enumerate((docs_[:half], docs_[half:])):
    rows = [["文件（prompts/）", "讀它的程式（檔案:行號）", "哪一組"]]
    for doc in chunk:
        refs = prompt_rows[doc]
        groups = "、".join(dict.fromkeys(next(g["name"] for g in F["code"] if f in g["files"]) for f, _ in refs))
        rows.append([[(doc[len("prompts/"):], {"bold": True, "size": 8, "color": T.ACCENT_2})], [(lines_of(refs), {"size": 7, "color": T.ACCENT_1})],
                     [(groups, {"size": 7.5})]])
    table(s, 0.4 + col * 6.3, 1.45, 6.15, rows, [1.75, 2.75, 1.65], size=8, h_row=0.34)     # 第一百一十一次 27 份：一欄 14 列，最矮的列 0.4 → 0.34 才放得下

rows = [["文件（skills_system/）", "哪一類", "讀它的程式（檔案:行號）", "讀來做什麼", "哪一組"]]
fills = {}
for r in [r for r in F["reads"] if not r["doc"].startswith("prompts/")]:
    pkg = next(g["pkg"] for g in F["runtime"] if g["key"] == r["to"])
    fills[(len(rows), 1)] = (ACTC["資料"], 0.85 if pkg == "系統的知識" else 0.92)
    rows.append([[(r["doc"][len("skills_system/"):], {"bold": True, "size": 8.5, "color": T.ACCENT_4})], [(f"{pkg}：{GN[r['to']]}", {"size": 7.5})],
                 [(f"{r['by']}:{r['line']}", {"size": 7.5, "color": T.ACCENT_1})], [(r["what"], {"size": 8})],
                 [(GN[next(g["key"] for g in F["code"] if r["by"] in g["files"])], {"size": 7.5})]])
s = content("技能說明與系統的知識：每一份誰讀", sub="紫色深的是系統的知識（換一套系統換的是這些，四、細節：資料文件），淺的是技能說明；改了這一份，影響右邊那個地方")
table(s, 0.4, 1.45, 12.5, rows, [2.5, 2.8, 3.2, 2.6, 1.4], size=8, h_row=0.33, fills=fills)

rows = [["哪一類", "檔案", "寫什麼", "什麼時候改", "寫哪一塊（那一份裡的一行）"]]
for g in F["human"]:
    ex = [e for e in F["explains"] if e["from"] == g["key"]]
    runs = []
    for k, e in enumerate(ex):
        runs += [(f"{GN[e['to']]}　", {"size": 7.5}), (e["ref"] + ("\n" if k < len(ex) - 1 else ""), {"size": 7, "color": T.ACCENT_1})]
    rows.append([[(g["name"], {"bold": True, "size": 9})], [(brk(g["text"]), {"size": 7.5})], [(g["what"], {"size": 8})], [(g["when"], {"size": 8})],
                 runs or [("—", {"size": 7.5})]])
s = content("人看的文件：每一類寫什麼、什麼時候改", "人",
            sub="開發用的文件（程式不讀）；文件寫的函式、常數、檔案在程式裡找不到時，完整性檢查會擋（evals/integrity/selftest.py）")
table(s, 0.4, 1.45, 12.5, rows, [1.6, 3.6, 3.0, 1.8, 2.5], size=8, h_row=0.62)

# AI 在哪裡出手：第一百零九次照 session 分兩張（原本照「平常的一句話／手冊沒有的、太長的」分；第二段的「主 session 的 AI：同一段對話裡多問一兩次」
# 前兩列跟這裡一字不差，併進（一）：每一次的標題、實測的字數與秒數、叫模型的那一行、下面四段說明都搬過來）；第一百零八次的句型站多一列。
MAIN = ("對不對站", "句型站", "第一關", "照先前的答", "主對話")
KIND = {"對不對站": "agree", "句型站": "mood", "第一關": "first", "照先前的答": "answer", "主對話": "main"}
MC = D.get("main_calls") or {"calls": [], "dir": "", "model": ""}
mcall = {c["kind"]: c for c in MC["calls"]}
measured = bool(MC.get("dir"))
calls = [c for c in D["ai_calls"] if c["where"] in MAIN]
assert [c["where"] for c in calls] == list(MAIN), [c["where"] for c in calls]
s = content("AI 在哪裡出手（一）：主 session", "AI", key="ai_main")
text(s, 0.4, 1.06, 12.5, 0.5, [[("主 session 的 AI：同一段對話裡多問一兩次。", {"size": 10.5, "bold": True}),
                                ("12-20 第三版：第一關就是主 session 這一句的第一次回覆，照那幾行答也在同一段對話裡，每次只多給那一步要看的"
                                 + (f"；時間與字數：{MC['dir']}（{MC['model'].split(':')[-1]}，中位數；③ 不在第一關評測裡）" if measured else ""), {"size": 10, "color": T.TEXT_2})]],
     margin=0.02, check=False)
rows = [["哪裡", "什麼時候叫", "給它看什麼", "它只能回什麼", "程式怎麼收"]]
for c in calls:
    m = mcall.get(KIND[c["where"]])
    cell = [(m["title"], {"size": 8, "bold": True, "color": ACTC["AI"]})] if m else [(c["where"], {"bold": True})]   # 第一百一十一次：標題本來就帶名字，併成一行（多對不對站一列才放得下）
    cell.append(("\n" + "\n".join(r.replace("agent_core/", "") for r in c["refs"]), {"size": 7, "color": T.ACCENT_1}))   # 省掉開頭的 agent_core/，表格才放得下
    if m and measured:
        if m["ms"]:
            cell.append((f"\n送出 {m['chars']:,} 字 · {m['ms'] / 1000:.2f} 秒（{m['n']} 次）", {"size": 8.5, "bold": True, "color": ACTC["AI"]}))
        else:
            note_ = {"mood": "\n（量的那一次還沒有句型站）", "agree": "\n（量的那一次還沒有對不對站）"}.get(m["kind"])     # ③ 不在第一關評測裡：寫在上面那一行（第一百一十一次，第一格少一行才放得下）
            cell += [(note_, {"size": 7.5, "color": T.TEXT_2})] if note_ else []
    if m:
        cell.append(("\n叫模型：" + m["site"].replace("agent_core/", ""), {"size": 7, "color": T.ACCENT_1}))
    rows.append([cell, c["when"], c["sees"], c["reply"], c["check"]])
table(s, 0.4, 1.6, 12.5, rows, [2.45, 1.85, 3.2, 1.5, 3.5], size=7, h_row=0.4)      # 第一百一十一次多對不對站一列：字小半號、欄寬重分、拿掉上面那一行流程（跟「什麼時候叫」重複）才放得下
first = mcall.get("first") or {}
cost = f"① 中位數 {first['ms'] / 1000:.1f} 秒；" if measured and first.get("ms") else ""
notes = [("三次都在主 session 的同一段對話裡", "人問的那句、① 的回覆、程式回的答案都記進對話紀錄，下一句看得到——本來就是同一個主 session（句型站不在這段對話裡：不帶對話另外判）", "存檔"),
         ("只有挑到領域的事", "程式照 ① 寫的 goal 寫交辦單 → 領域 session。領域 session 看交辦單、自己領域的技能清單、排查手冊、資料地圖與自己的動態區（容器、ROS 2），不看對話手冊與對話知識拓樸", "程式"),
         ("為什麼回到同一段對話", "第二版另外叫的第一關看不到對話：「那 S2 呢？」三個模型都挑錯（設計筆記 2.241）；你 12-20 更正：第一層就是主 session，另外叫會上下文斷裂", "AI"),
         ("代價", cost + "每一句多寫 reason、pick；問先前的多問一次 ②。拆乾淨之後 e4b 少挑錯（主對話基本題 19 → 28）；"
                   "角色拿掉領域的字，「那 S2 呢？」反而答不到：改由程式照領域清單把領域的名稱填進角色那一句（量了還不夠，再接每個領域管的東西；設計筆記 2.243）", "人")]
for k, (head, say, who) in enumerate(notes):
    text(s, 0.4 + k * 3.15, 6.16, 3.05, 0.96, [[(head, {"size": 9, "bold": True, "color": ACTC[who]})], [(say, {"size": 7.5})]],
         size=7.5, fill=ACTC[who], tint=0.9, after=1, margin=0.06, name=head)

calls = [c for c in D["ai_calls"] if c["where"] not in MAIN]
assert calls
s = content("AI 在哪裡出手（二）：主 session 以外", "AI", key="ai_other",
            sub="什麼時候叫由程式判；給它看的字都在 prompts/（改字不用改程式）；它只能照固定的格式回，回來再由程式核對")
rows = [["哪裡", "什麼時候叫", "給它看什麼", "它只能回什麼", "程式怎麼收"]]
for c in calls:
    rows.append([[(c["where"], {"bold": True}), ("\n" + "\n".join(c["refs"]), {"size": 7, "color": T.ACCENT_1})], c["when"], c["sees"], c["reply"], c["check"]])
table(s, 0.4, 1.45, 12.5, rows, [2.3, 2.1, 3.4, 2.1, 2.6], size=8, h_row=0.45)

s = content("為什麼這樣分：五條原則，每一條都有一個這裡的例子")
cards = [("程式能確定的，程式自己說", "AI 只在程式確定不了的地方出手；什麼時候叫 AI 由程式判。",
          "例：打「/remind 8 號點到站」，程式自己對到「第 1 站到站」，不叫 AI；「車一到第一站就叫我」程式對不出來，才請 AI 從列的時機與條件裡挑。"),
         ("事實與做完了沒，由程式判", "AI 寫的出處，程式照存檔核對；對不上交回修一次。",
          "例：追蹤的「完成」照事件資料庫的紀錄判，不聽 AI；回答裡的「第 186 行」程式自己打開檔案讀那一行附上。"),
         ("會改狀態的先問人", "確認關卡：會改東西的動作執行前先問；看不出來的當成會改。",
          "例：調度系統只讀；派工、取消請人在調度系統的網頁按。"),
         ("選了什麼、為什麼，都記下來", "會做選擇的程式在重要的時刻記固定的欄位（規劃書第 0 節第 7 條）。",
          "例：每一句用說的設（提醒、定期檢查）存一筆（列了哪些、程式對到的字、AI 的理由、最後挑的是哪一個、人按了什麼、提示的版本）；每一次「/」直接叫也存一筆（參數怎麼讀的、確認關卡怎麼判、花多久）。"),
         ("換一套系統，換資料不改程式", "系統的知識寫在資料（四、細節：資料文件）；程式只有通用的零件，測試守住。",
          "例：假的第二個系統（倉庫的訂單）用同一套程式，照它自己的卡追蹤、設提醒；agent_core 裡不能有調度系統的名稱。")]
for k, (head, say, ex) in enumerate(cards):
    x, y = 0.4 + (k % 3) * 4.2, 1.45 + (k // 3) * 2.85
    text(s, x, y, 4.0, 2.65, [[(head, {"size": 13, "bold": True, "color": T.ACCENT_1})], [(say, {"size": 10.5})], [(ex, {"size": 9.5, "color": T.TEXT_2})]],
         fill=T.ACCENT_1, tint=0.93, after=6, name=head)

for key in ("principles", "harness", "models"):
    peer_slides.slide(key)

# ---------------------------------------------------------------- 第 1 章（capture.py 錄的那一次；ask_slides.py）
if D.get("ask"):
    import ask_slides   # noqa: E402  同一個資料夾：第 1 章一站一站
    ask_slides.build(sys.modules[__name__], D["ask"])
    if D.get("talk"):
        import talk_slides   # noqa: E402  同一個資料夾：問車在哪、設提醒、一句話一份
        talk_slides.status(sys.modules[__name__], D["talk"])
    peer_slides.slide("walk")

# ---------------------------------------------------------------- 第 2 章（talk_data.py：真的網頁那一次）
if D.get("talk"):
    import talk_slides   # noqa: E402
    section_mark("二、走一次：背景等")       # 第一百零九次：這一段只有一張，分隔頁拿掉（那一頁的字一字不改搬到「二、走一次」的分隔頁，ask_slides.build）
    talk_slides.remind(sys.modules[__name__], D["talk"])

# ---------------------------------------------------------------- 第 4 章
section_mark("四、細節：資料文件")
divider("四、細節：資料文件（程式以外的文件）", ["系統的知識寫在這些文件裡，程式照它們做", "每一份：是什麼、誰讀它（程式:行號）、怎麼長、一段原文",
                                        "換一套系統，換的是這些；程式不用改", "接下來：文件照角色分兩套、兩張清單接起來（主 session 這邊做好了）"], key="ch4")
# 「資料總覽」（一份一列的表）：第一百零九次拿掉——每一列的是什麼、放在哪、誰讀它、怎麼長，後面每一份自己那一張都有；這一段的總覽改用「手冊、知識拓樸、技能：各管什麼、放在哪裡」
# （five_slides.py，build_deck.py 的 MOVE 把它搬到這一段開頭，名字照樣點得過去）

PEER_AFTER = {"conv": "first_gate", "domain": "lists", "map": "knowledge_map", "handbook": "runbook", "topology": "background"}
for k, it in enumerate(D["data"]):
    s = content(it["title"], key=("data", k), sub=it["path"])
    x, w, y = 0.4, 4.3, 1.45
    text(s, x, y, w, 1.35, [[("是什麼", {"size": 10.5, "bold": True, "color": T.ACCENT_4})], [(it["what"], {"size": 10})]],
         size=10, fill=T.ACCENT_4, tint=0.9, name="是什麼")
    y += 1.45
    text(s, x, y, w, 0.3, [[("誰讀它", {"size": 10.5, "bold": True, "color": T.ACCENT_1})]], margin=0.02, check=False)
    hh = max(0.2 + 0.3 * len(it["who"]), filled(refs_items(it["who"], 9), w, 0.1, 3) + 0.2)     # 出處長到換行，框跟著高
    text(s, x, y + 0.3, w, hh, refs_items(it["who"], 9), size=9, fill=T.ACCENT_1, tint=0.92, after=3, name="誰讀它")
    y += 0.3 + hh + 0.1
    text(s, x, y, w, 0.3, [[("怎麼長", {"size": 10.5, "bold": True, "color": T.ACCENT_3})]], margin=0.02, check=False)
    text(s, x, y + 0.3, w, 0.85, [[(it["grow"], {"size": 10})]], size=10, fill=T.ACCENT_3, tint=0.9, name="怎麼長")
    y += 1.25
    facts = [f for f in it["facts"] if f]
    if facts:
        text(s, x, y, w, 7.0 - y, [[("• " + f, {"size": 9.5})] for f in facts], size=9.5, fill=T.ACCENT_5, tint=0.88, after=2, name="數字")
    sx, sw, sy = 4.95, 8.0, 1.45
    room = 7.05 - sy
    weights = [max(3, sum(len(x.split("\n")) for x in sn["lines"])) for sn in it["snips"]]
    for sn, wt in zip(it["snips"], weights):
        hgt = room * wt / sum(weights)
        snippet(s, sx, sy, sw, hgt - 0.08, sn)
        sy += hgt
    if it["key"] == "map":
        tp = D["topology"]
        s = content(f"知識拓樸：資料地圖的 {tp['nodes']} 節與「關係」畫成一張圖", key="topology",
                    sub=f"資料地圖 {tp['version']}；實線＝關係（欄位指到哪一節；同兩節之間的幾個欄位併成一條），虛線＝改了會影響事件；"
                        "圖由 deck_data.py 照地圖重畫（本機的 PlantUML）")
        picture(s, tp["png"], 0.4, 1.45, 12.5, 5.65)
    if it["key"] in PEER_AFTER:
        peer_slides.slide(PEER_AFTER[it["key"]])

# 「換一套系統，換的是這些文件：假的第二個系統走同一套程式」：第一百零九次併進第一段「人改的是文件；程式每個系統都一樣」（plain_slides.py）

# 第 4 章最後：〈role〉（使用者 2026-12-19 定的）——文件照角色分兩套、中間兩張清單。主 session 這一邊 12-20 做好（主 session 管對話與存檔回想），
# 第二張清單（調度系統手冊〈人問的事〉）與「從它挑一節、程式照做」12-23 做好。
s = content("文件照角色分兩套、兩張清單接起來", key="role",
            sub="使用者 12-19 定的：懂的那一邊寫、要挑的那一邊讀；兩張清單都做好了（12-23）；①～⑤＝「第二站到了跟我說」走的順序")
for x, w, say, who in ((0.35, 3.85, "主 session（人 ↔ AI）：對話與存檔回想", "人"), (4.6, 4.1, "中間：兩張清單", "資料"),
                       (9.1, 3.85, "領域 session（AI ↔ 系統）：每個領域一套", "系統")):
    text(s, x, 1.45, w, 0.3, [[(say, {"size": 11, "bold": True, "color": ACTC[who]})]], margin=0.02, check=False)
chip(s, 0.35, 1.93, 1.05, 0.42, "人說一句", ACTC["人"], 10)
box(s, 1.6, 1.8, 2.6, 0.7, "① 程式先做確定的、先查名字", "「/」指令、按鈕、回「對嗎？」照做；\n其他的先查句子裡的名字是什麼", "程式", size=10)
arrow(s, 1.4, 2.14, 1.6, 2.14)
box(s, 0.35, 2.75, 1.7, 1.3, "對話手冊", "第一關五種：一般對話、問先前的、主 session 自己做、領域的事、不清楚；其他幾節說明程式怎麼判；不寫系統的名字", "資料", size=10)
box(s, 2.35, 2.75, 1.85, 1.3, "對話知識拓樸", "這段對話、存過的結果、在追的、通知、在等的「對嗎？」；主 session 只看目錄，挑了問先前的才載入", "資料", size=10)
arrow(s, 2.2, 2.5, 2.2, 4.3)
box(s, 0.35, 4.3, 3.85, 0.75, "② 主 session 的第一次回覆：挑一種", "看得到整段對話與查到的名字；程式核對挑的在清單上、照那一種做（問先前的：載入那幾節，照那幾行答或打開存過的結果）", "AI")
arrow(s, 1.2, 4.05, 1.2, 4.3)
arrow(s, 3.27, 4.05, 3.27, 4.3)
box(s, 0.35, 5.3, 3.85, 0.72, "挑到領域：程式照 goal 寫交辦單", "goal 是第一次回覆寫的，程式核對名字（沒過照原話）；交辦單的欄位由程式寫", "程式")
arrow(s, 2.27, 5.05, 2.27, 5.3)
box(s, 4.6, 1.8, 4.1, 1.05, "第一張：領域的清單",
    "DOMAIN.md 每個領域一行，那一行寫在領域自己的 SKILLS.md 開頭；第一關的清單裡，程式照它每個領域列一行", "資料")
arrow(s, 4.6, 2.6, 4.2, 3.0)
box(s, 4.6, 3.05, 4.1, 1.2, f"第二張：領域手冊的「人問的事」（{len(D['five']['asks'])} 節）",
    "一件一節：人會怎麼說、對象、查得到什麼、做法（用右邊的哪個技能）；程式只列跟這一句有關的幾節", "資料")
box(s, 4.6, 4.45, 1.95, 0.8, "③ 挑一節", "領域 session 的 AI 從目錄挑一件事", "AI")
box(s, 6.75, 4.45, 1.95, 0.8, "④ 程式照那一節做", "名字由程式填；\n要確認的用按鈕問", "程式")
arrow(s, 4.2, 5.62, 4.45, 5.62)
route(s, [(4.45, 5.62), (4.45, 4.85), (4.6, 4.85)], T.TEXT_2, width=1.5)
arrow(s, 5.57, 4.25, 5.57, 4.45)
arrow(s, 6.55, 4.85, 6.75, 4.85)
rect(s, 9.0, 1.74, 4.05, 2.86, line=ACTC["資料"], radius=0.03)   # 框住一整套：第二張連到的是這一套裡的某一節
for k, n in enumerate(("技能清單（SKILLS.md → tools/）", "資料地圖（知識拓樸，MAP.md）", "流程卡（FLOWS.md）", "領域手冊（HANDBOOK.md：排查、人問的事）",
                       "讀法檔、事件字典（*.service.json、dictionary.json）")):
    chip(s, 9.1, 1.8 + k * 0.5, 3.85, 0.42, n, ACTC["資料"], 9.5)
arrow(s, 9.1, 2.01, 8.7, 2.01)
arrow(s, 9.0, 3.65, 8.7, 3.65)
text(s, 9.1, 4.3, 3.85, 0.45, [[("每個領域自己一套（資料文件那一段前面幾張）；換一套系統，換的是這些", {"size": 8.5, "color": T.TEXT_2})]],
     margin=0.02, check=False)
box(s, 9.1, 5.3, 3.85, 0.72, "⑤ 一兩句回答，直接回給人", "程式核對號碼與名字、附上原文；手冊沒有的，AI 才從技能清單自己查", "AI")
route(s, [(8.7, 4.85), (8.9, 4.85), (8.9, 5.66), (9.1, 5.66)], T.TEXT_2, width=1.5)
text(s, 4.6, 5.55, 4.1, 0.25, [[("交辦單帶著原話與查到的名字", {"size": 8.5, "color": T.TEXT_2})]], margin=0, check=False)
text(s, 0.35, 6.12, 12.6, 0.28, [[("同一套寫法：所有給程式讀、也給 AI 看的文件", {"size": 10, "bold": True, "color": ACTC["資料"]})]],
     margin=0.02, check=False)
for k, say in enumerate(("開頭：type、title、description（一句話）、version", "內文：一件一節，「- 標籤：內容」由程式核對",
                         "連結：檔名＃節名，程式核對連得到", "清單：程式照開頭那一句產生", "讀法：一份通用的（資料地圖、流程卡、對話手冊都用）")):
    text(s, 0.35 + k * 2.54, 6.42, 2.44, 0.6, [[(say, {"size": 9})]], size=9, margin=0.06, fill=ACTC["資料"], tint=0.9, anchor=MSO_ANCHOR.MIDDLE, name=say[:6])

# 一句話從人到領域 session 走哪條路（使用者 12-19「人的問題 → 主 session 的上下文 → 對話手冊和對話知識拓樸 → 交辦單 → 領域 session
# → 先前的流程，我有排錯再調整，簡報畫出來」）：中間一條是交辦這一條，左邊是 ② 主 session 看的三樣，右邊是挑到別的四種與主 session 的上下文。
# 12-20 第三版照使用者排的順序：第一關就是主 session 的第一次回覆（看整段對話），不另外叫看不到對話的 AI
s = content("第一關：人的一句話怎麼走到領域 session", key="chain",
            sub="主 session 是第一層；問先前的在「二、走一次：問先前的」；中間①～⑥是挑到「領域的事」的那一條（例：「第二站到了跟我說」）；「二、走一次：有人問」是真的一次")
CX, CW = 4.35, 4.0
MID = CX + CW / 2
chip(s, CX, 1.5, CW, 0.4, "人說一句（例：第二站到了跟我說）", ACTC["人"], 10)
spine = [("① 程式先接、先查名字（不叫 AI）", "「/」、按鈕、回「對嗎？」照做；其他的先查句子裡的名字是什麼\n（各領域的名單），寫一行接在後面，只說是什麼、不說狀態", "程式", 0.72),
         ("② 主 session 的第一次回覆：從清單挑一行", "看左邊三樣（整段對話也在內）；回為什麼＋編號，交辦再寫 goal；\n程式核對編號在清單上（對不到再問一次）", "AI", 0.78),
         ("③ 程式照挑的那一行做", "挑到「領域的事」→ 交辦（往下；也挑了自己做的，⑥ 之前再做）；其他四種 → 右邊", "程式", 0.52),
         ("④ 交辦單：程式照 goal 寫", "要做什麼＝② 寫的（名字核對過）；要回答的＝每一句原話；名字是什麼另寫", "程式", 0.56),
         ("⑤ 領域 session：先照手冊", "AI 挑一節 → 程式照做 → AI 一兩句、程式核對；手冊沒有的\n才選技能、填參數、看結果再決定，最後附出處回報", "AI", 0.8),
         ("⑥ 直接回給人（自己查的，主 session 依報告回答）", "程式核對、照項目排好給人；\n要寫的檔案由主 session 寫、寫了沒由程式看", "AI", 0.72)]
y, ys = 1.9, []
for name, say, who, h in spine:
    arrow(s, MID, y, MID, y + 0.12)
    y += 0.12
    box(s, CX, y, CW, h, name, say, who)
    ys.append((y, h))
    y += h
# 左：② 主 session 看的三樣
text(s, 0.35, 1.5, 3.75, 0.3, [[("② 主 session 看的三樣（程式組好）", {"size": 10.5, "bold": True, "color": ACTC["AI"]})]], margin=0.02, check=False)
left = [("整段對話＋人說的話＋查到的名字", "「S2 是調度系統的工作包」：先前已經有的不寫", "人", 1.85, 0.5),
        ("目錄（動態區，程式寫）", "對話知識拓樸每一節一行：名稱、現在有幾行、是什麼；不給內容（挑了問先前的，程式才載入那幾節：下一張）", "程式", 2.42, 0.78),
        ("清單（system prompt）＝對話手冊＋領域的清單", "對話手冊第一關五種：一般對話、問先前的、主 session 自己做、領域的事、不清楚；「領域的事」程式換成每個領域一行（各領域 SKILLS.md 開頭那一句）",
         "資料", 3.27, 0.95)]
for name, say, who, ly, lh in left:
    box(s, 0.35, ly, 3.75, lh, name, say, who, size=10)
    seg(s, 4.1, ly + lh / 2, 4.22, ly + lh / 2, T.TEXT_2)
seg(s, 4.22, left[0][3] + left[0][4] / 2, 4.22, left[-1][3] + left[-1][4] / 2, T.TEXT_2)
arrow(s, 4.22, ys[1][0] + ys[1][1] / 2, CX, ys[1][0] + ys[1][1] / 2)
ty = ys[3][0]
text(s, 0.35, ty, 3.75, 0.95, [[("交辦單（這一句，程式組的）", {"size": 9.5, "bold": True, "color": ACTC["程式"]})],
                              [('{"goal": "<② 寫的：要做什麼>",', {"size": 9})], [(' "items": [{"quote": "第二站到了跟我說"}]}', {"size": 9})],
                              [("附了圖：看圖的結果接在 goal 後面", {"size": 8, "color": T.TEXT_2})]],
     fill=ACTC["程式"], tint=0.92, margin=0.06, check=False)
arrow(s, 4.1, ty + ys[3][1] / 2, CX, ty + ys[3][1] / 2)
text(s, 0.35, ty + 1.03, 3.75, 0.7, [[("領域 session 看：交辦單、原始的問題、前文、選的領域的技能清單、自己的動態區（容器、ROS 2；選了調度系統時多現在在背景追的）；"
                                             "查到的名字一起帶過去，不用再找一次", {"size": 8.5, "color": T.TEXT_2})]], margin=0.02, check=False)
# 右上：為什麼這樣排
text(s, 8.6, 1.5, 4.4, 1.6, [[("你排的順序：", {"size": 9.5, "bold": True}), ("人的問題 → 主 session 的上下文 → 對話手冊、對話知識拓樸 → 交辦單 → 領域 session", {"size": 9.5})],
                            [("先查：", {"size": 9.5, "bold": True, "color": ACTC["程式"]}), ("你說「資訊檢索應該要先處理」→ ① 先查名字，說到兩個地方的東西時兩邊各是什麼都寫", {"size": 9.5})],
                            [("時間感：", {"size": 9.5, "bold": True, "color": ACTC["人"]}), ("剛查過又問它，② 之後多問一次：在問剛剛那次，還是接著問現在的", {"size": 9.5})]],
     size=9.5, fill=ACTC["程式"], tint=0.93, after=4, margin=0.08, name="為什麼這樣排")
# 右：挑到別的四種
text(s, 8.6, 3.2, 4.4, 0.25, [[("③ 挑到別的四種", {"size": 10, "bold": True, "color": ACTC["程式"]})]], margin=0.02, check=False)
branch = [("直接回", "② 的回覆能用就是回覆（不再叫），不能用技能", "AI"), ("問先前的", "程式載入那幾節，照那幾行答或打開存過的結果（下一張）", "程式"),
          ("自己做", "主 session 的 AI 用自己的技能（讀檔、算表…）", "AI"), ("列按鈕", "名單上只有一個領域有這個名字就交給它；沒有才問人", "人")]
by = [3.48 + k * 0.5 for k in range(len(branch))]
for (name, say, who), yy in zip(branch, by):
    box(s, 8.6, yy, 2.15, 0.44, name, say, who, size=9.5)
    arrow(s, 8.47, yy + 0.22, 8.6, yy + 0.22)
seg(s, CX + CW, ys[2][0] + ys[2][1] / 2, 8.47, ys[2][0] + ys[2][1] / 2, T.TEXT_2)
seg(s, 8.47, by[0] + 0.22, 8.47, by[-1] + 0.22, T.TEXT_2)
box(s, 10.95, 3.48, 2.05, 1.44, "主 session 的上下文", "system prompt：AGENT.md、記憶、交辦一節、技能索引、檢索清單、對話手冊的清單\n＋對話紀錄\n＋動態區：工作目錄、目錄（容器、ROS 2 只給領域 session）", "AI", size=9.5)
for yy in by[:3]:
    arrow(s, 10.75, yy + 0.22, 10.95, yy + 0.22)
text(s, 8.6, 5.48, 2.3, 0.5, [[("直接回、自己做：② 的回覆能用就是回覆；問先前的答到了程式直接回", {"size": 8.5, "color": T.TEXT_2})]], margin=0.02, check=False)
route(s, [(11.97, 4.92), (11.97, ys[5][0] + ys[5][1] / 2), (CX + CW, ys[5][0] + ys[5][1] / 2)], T.TEXT_2)
text(s, 9.2, ys[5][0] + ys[5][1] / 2 - 0.25, 2.7, 0.22, [[("② 與 ⑥ 都是這一份", {"size": 8.5, "color": T.TEXT_2})]], margin=0, check=False)
text(s, 0.35, 6.72, 12.6, 0.3, [[("每一句都記一筆：", {"size": 9, "bold": True, "color": ACTC["存檔"]}),
                               ("logs/gate_jobs/<編號>/（原話、查到的名字、目錄、清單、第一次回覆（挑的與為什麼）、載入的每一行、名字在哪一筆的內容裡、照先前的答、程式決定的、人按了什麼、版本、花多久）", {"size": 9})]],
     margin=0.02, check=False)

peer_slides.slide("routing")

# 第一段（問先前的，使用者 12-19 第七次提、第八次定的流程：挑 → 按需載入 → 補齊 → 按鈕附理由；12-20 第三版起都在主 session 的同一段對話裡）：
# 一句「S1 到哪了？」走一次。目錄、載入的那幾行、按鈕與理由是 deck_data.recall_walk 照現在的程式算的；挑的與 ④ 回的是第一關的真模型量測裡
# 26b 這一句第一次真的回的（deck_data --recall；沒給是格式的例子）。
if D.get("recall"):        # 第一百零八次：從資料文件那一段搬出來，放在「二、走一次」（reorder 照新的順序排）；第一百零九次：只有這一張，分隔頁拿掉（字搬到「二、走一次」的分隔頁）
    section_mark("二、走一次：問先前的")
    RC = D["recall"]
    RR = RC.get("real")
    s = content("問先前的怎麼走：看目錄 → 載入那幾節 → 照那幾行答 → 程式核對", key="recall",
                sub=f"例：背景在追 S1 時問「{RC['said']}」；目錄、載入的那幾行、按鈕是現在的程式算的，"
                    + (f"挑的與 ④ 是 {RR['model'].split(':')[-1]} 在 {RR['dir']} 真的那一次" if RR else "④ 是格式的例子")
                    + f"（對話手冊 {RC['versions']['handbook']}、拓樸 {RC['versions']['map']}）")
    chip(s, 0.35, 1.5, 3.1, 0.4, f"人說一句：{RC['said']}", ACTC["人"], 10)
    cols = ((0.35, 3.1), (3.65, 3.45), (7.3, 2.75), (10.25, 2.75))
    heads = ("② 主 session 看的目錄（程式寫）", f"③ 程式照「要看」載入（{len(RC['loaded'])} 行）", "④ 同一段對話裡照那幾行答", "⑤ 程式照結果決定")
    whos = ("AI", "程式", "AI", "程式")
    for (x, w), say, who in zip(cols, heads, whos):
        text(s, x, 2.0, w, 0.3, [[(say, {"size": 10.5, "bold": True, "color": ACTC[who]})]], margin=0.02, check=False)
    # ② 目錄：每一節一行，現在有幾行；不給內容
    text(s, 0.35, 2.32, 3.1, 2.42, [[(ln, {"size": 8})] for ln in RC["index"]], size=8, fill=ACTC["程式"], tint=0.92, after=2, margin=0.06, name="目錄")
    box(s, 0.35, 4.82, 3.1, 0.78, f"第一次回覆挑：{RC['kind']}" + (f"（{RR['gate_ms']} 毫秒）" if RR else ""), "看整段對話與目錄（內容挑了才載入）；也挑了領域的，那一個是答不到時的下一步", "AI", size=10)
    text(s, 0.35, 5.68, 3.1, 0.77, [[("要看（對話手冊〈" + RC["kind"] + "〉）：", {"size": 8.5, "bold": True, "color": ACTC["資料"]}),
                                   ("、".join(RC["look"]), {"size": 8.5})]], fill=ACTC["資料"], tint=0.92, margin=0.06, name="要看")
    # ③ 載入的那幾行：一節一段、一行一個編號
    body, last = [], None
    for x in RC["loaded"]:
        if x["section"] != last:
            body.append([(f"〈{x['section']}〉", {"size": 8, "bold": True, "color": ACTC["資料"]})])
            last = x["section"]
        body.append([(f"{x['n']}. ", {"size": 8, "bold": True}), (x["text"], {"size": 7.5})])
    text(s, 3.65, 2.32, 3.45, 3.3, body, fill=ACTC["程式"], tint=0.92, after=2, margin=0.06, name="載入的")
    text(s, 3.65, 5.7, 3.45, 0.75, [[("只載入「要看」那幾節；一行都沒有、或人說的名字哪裡都沒有，交回重挑一次；名字在存過的結果的內容裡，直接打開那一筆（不問 ④）。"
                                      "這段對話最近 6 句、存過的結果最近 3 筆", {"size": 8.5, "color": T.TEXT_2})]], margin=0.02, check=False)
    # ④ AI 回的（真的那一次；沒給是格式的例子）＋程式核對
    ex = RC["example"]
    text(s, 7.3, 2.32, 2.75, 2.0, [[(f"這一次（{RR['model'].split(':')[-1]}，{RR['answer_ms']} 毫秒）" if RR else "例（格式）",
                                    {"size": 8.5, "bold": True, "color": ACTC["AI"]})],
                                  [(f'"reason": "{ex["reason"]}"', {"size": 8})], [(f'"lines": {ex["lines"]}', {"size": 8})],
                                  [(f'"answer": "{ex["answer"]}"', {"size": 8})]], fill=ACTC["AI"], tint=0.9, after=3, margin=0.06, name="④")
    box(s, 7.3, 4.45, 2.75, 1.1, "程式核對出處", "lines 都要是載入的編號；有答案一定要有行；人問的名字要在照的那幾行裡；不對再問一次，還是不行算沒寫到", "程式", size=10)
    # ⑤ 三種結果
    outs = (("答到了 → 程式直接回", "這一則不叫主 session 的 AI；也挑了領域的，答案下面多一個按鈕（附理由）", "程式", 2.32, 0.8),
            ("照的是存過的結果 → 主 session 打開", "那一行只是存檔時的一句：打開 #N（存檔回憶）照內容答；名字在內容裡也走這條", "AI", 3.97, 0.8),
            ("沒寫到 → 列按鈕問交給哪裡查", "主 session 自己做、每個領域；每個按鈕附理由", "人", 4.85, 0.7))
    for name, say, who, yy, hh in outs:
        box(s, 10.25, yy, 2.75, hh, name, say, who, size=9.5)
    fl = RC["follow"][0]
    chip(s, 10.35, 3.17, 2.55, 0.28, fl["text"], ACTC["人"], 8.5)
    # 理由＝程式寫的那一段＋領域清單上那一句（很長，網頁上整句都有）；這裡只留到那一句的第一個冒號
    head, sep, tail = fl["reason"].partition("查現在的：")
    why = head + sep + tail.split("：")[0] + "…" if sep else fl["reason"]
    text(s, 10.25, 3.46, 2.75, 0.47, [[("理由：", {"size": 7, "bold": True, "color": T.TEXT_2}), (why, {"size": 7, "color": T.TEXT_2})]],
         margin=0.02, check=False)
    text(s, 10.25, 5.6, 2.75, 0.85, [[("沒寫到時問的：", {"size": 8, "bold": True}), (RC["ask_missing"], {"size": 8})],
                                    [("　".join(b["text"] for b in RC["missing"]), {"size": 7.5, "color": T.TEXT_2})]],
         size=8, fill=ACTC["人"], tint=0.93, margin=0.05, name="沒寫到")
    for (x1, w1), (x2, _) in zip(cols[:-1], cols[1:]):
        arrow(s, x1 + w1 + 0.02, 3.4, x2 - 0.02, 3.4)
    text(s, 0.35, 6.55, 12.6, 0.48, [[("每一句都記一筆：", {"size": 9, "bold": True, "color": ACTC["存檔"]}),
                                     ("logs/gate_jobs/<編號>/（目錄、載入的每一行、名字在哪一筆的內容裡、④ 回的：為什麼、哪幾行、答案、花多久；程式怎麼判）　", {"size": 9})],
                                    refs_items(RC["refs"], 8)[0] + [("　" + "　".join(r + "　" + say for r, say in RC["refs"][1:]), {"size": 8, "color": T.ACCENT_1})]],
         margin=0.02, check=False)

# 「主 session 的 AI：同一段對話裡多問一兩次」（〈role〉第九次使用者問進手冊的 AI 是不是跟主 session 分開了；12-20 第三版：不分開）：
# 第一百零九次併進第四段〈AI 在哪裡出手（一）〉（前兩列跟那一張一字不差；① ② 的時間與送出的字照 --recall 那一次第一關評測，26b 的中位數）

# ---------------------------------------------------------------- 第 5 章（talk_data.py：真的網頁那一次留下的一份）
if D.get("talk"):     # 第一百零九次：「存檔與回憶」只有這一張，分隔頁與這一段拿掉：MOVE 把它搬到「四、細節：框架」〈每一塊做什麼、在哪裡（三）〉後面，分隔頁的字搬到那一段的分隔頁
    talk_slides.case(sys.modules[__name__], D["talk"])

# ---------------------------------------------------------------- 第 8 章（vision_data.py 的資料；vision_slides.py）
if D.get("vision"):
    import vision_slides   # noqa: E402  同一個資料夾：第 8 章看圖
    vision_slides.build(sys.modules[__name__], D["vision"])
    peer_slides.slide("vision")

peer_slides.refs_section()
ORDER = ("封面與怎麼看", "一、全貌", "二、走一次：有人問", "二、走一次：背景等", "二、走一次：問先前的", "三、", "四、細節：框架", "四、細節：資料", "四、細節：看圖", "五、")


def reorder(order):
    """照新的順序排（各段照原本的程式順序產生，最後排一次；第一百零八次）：order 是段名的開頭，每一個剛好對到一段（沒產生的段跳過）；頁碼照新的位置重寫。"""
    by = {name: ids for name, ids in SECTIONS}
    picked = []
    for head in order:
        hit = [n for n in by if n.startswith(head)]
        if len(hit) > 1:
            raise SystemExit(f"[ERROR] 段名「{head}」對到好幾段：{hit}")
        picked += [(hit[0], by[hit[0]])] if hit else []
    if {n for n, _ in picked} != set(by):
        raise SystemExit(f"[ERROR] 有段沒排到 ORDER：{sorted(set(by) - {n for n, _ in picked})}")
    lst = prs.slides._sldIdLst
    els = {int(el.get("id")): el for el in lst}
    for el in list(lst):
        lst.remove(el)
    for _, ids in picked:
        for sid in ids:
            lst.append(els[sid])
    SECTIONS[:] = [[n, ids] for n, ids in picked]
    for n, slide in enumerate(prs.slides, 1):          # 頁碼（number 寫的那一格）
        for sh in slide.shapes:
            if sh.has_text_frame and abs(sh.left - Inches(W - 1.0)) < 2000 and abs(sh.top - Inches(H - 0.36)) < 2000 and sh.text_frame.text.strip().isdigit():
                sh.text_frame.paragraphs[0].runs[0].text = str(n)


# 整合（第一百零九次，使用者「目前簡報中我覺得有蠻多重複的內容，幫我進行刪減跟整合 但是內容中有一些文本的細節不要有遺漏」）：同一件事只留一個地方。
# MOVE：把一張搬到另一張後面（可以跨段；搬完再照 ORDER 排段）；ALIAS：拿掉的那一張的連結改指到併進去的那一張。
HB = next((("data", k) for k, d in enumerate(D["data"]) if d["key"] == "handbook"), None)
MOVE = [("modules", "plain_what"), ("five", "modules"),
        ("five_where", "ch4"), ("five_std", "five_where"), ("five_asks", HB), ("anchors", "five_asks"), ("case", "parts2"), ("remember", "case")]
ALIAS = {"plain_modules": "modules", "plain_five": "five", "five_walk": ("ask", 0), "main_calls": "ai_main", "ch2": "remind", "recall_div": "recall", "ch5": "case"}


def move(key, after):
    sid, at = TARGET[key].slide_id, TARGET[after].slide_id
    for _, ids in SECTIONS:
        if sid in ids:
            ids.remove(sid)
    for _, ids in SECTIONS:
        if at in ids:
            ids.insert(ids.index(at) + 1, sid)
            return
    raise SystemExit(f"[ERROR] 搬不過去：{key} → {after}")


for key_, after_ in MOVE:
    if key_ in TARGET and after_ in TARGET:
        move(key_, after_)
for old_, new_ in ALIAS.items():
    if old_ not in TARGET and new_ in TARGET:
        TARGET[old_] = TARGET[new_]
reorder(ORDER)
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
        cs.set("name", "harness 系統說明")
        for key, val in THEME.items():
            el = cs.find(f"{a}{key}")
            for ch in list(el):
                el.remove(ch)
            etree.SubElement(el, f"{a}srgbClr").set("val", val)
        fs = root.find(f".//{a}fontScheme")
        fs.set("name", "harness 系統說明")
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
        sec_el.set("id", "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "harness系統說明/" + name)).upper() + "}")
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
