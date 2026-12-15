"""流程剪報說明的簡報（python-pptx）：讀 deck_data.py 寫的 JSON（從實際的紀錄剪的原文），一站一站排成投影片。不是專案的程式。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/流程剪報/build_deck.py <deck_data.py 寫的 JSON>
寫到同一個資料夾的 流程剪報說明.pptx（拓樸圖用同一個資料夾的 知識拓樸.png）。
"""
import copy
import json
import os
import re
import sys
import uuid
import zipfile

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR as T
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "流程剪報說明.pptx")
TOPO = os.path.join(HERE, "知識拓樸.png")
D = json.load(open(sys.argv[1], encoding="utf-8"))
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
ROLE = {"程式": T.ACCENT_1, "AI": T.ACCENT_2, "核對": T.ACCENT_3, "手冊": T.ACCENT_4, "地圖": T.ACCENT_4, "人": T.ACCENT_5}
W, H = 13.333, 7.5
WARN = []

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
L_TITLE, L_SECTION, L_CONTENT = prs.slide_layouts[0], prs.slide_layouts[2], prs.slide_layouts[5]


def place(ph, x, y, w, h):
    ph.left, ph.top, ph.width, ph.height = Inches(x), Inches(y), Inches(w), Inches(h)


# 版面（layout）：標題頁、分節頁、內容頁的標題位置固定
for lay, geo in ((L_TITLE, {0: (0.8, 2.0, 11.7, 1.4), 1: (0.8, 3.6, 11.7, 2.6)}), (L_SECTION, {0: (0.8, 2.7, 11.7, 1.2), 1: (0.8, 4.0, 11.7, 1.6)}),
                 (L_CONTENT, {0: (0.5, 0.3, 9.4, 0.85)})):
    for ph in lay.placeholders:
        if ph.placeholder_format.idx in geo:
            place(ph, *geo[ph.placeholder_format.idx])
for lay in (L_TITLE, L_SECTION):
    lay.background.fill.solid()
    lay.background.fill.fore_color.theme_color = T.TEXT_1


def units(ch):
    if ord(ch) > 0x2E7F:
        return 2.0
    if ch == " ":
        return 0.5
    if ch.isupper() or ch in "@#%&Mmw":
        return 1.3
    if ch.isdigit():
        return 1.1
    if ch in ".,:;'|!il[]()`":
        return 0.6
    return 1.05


SEP = " 、，,；;）)］]"
NO_START = "。，、：；）」』】〉》！？,.:;)]}\"'…"
WORD = re.compile(r"[A-Za-z0-9_.\-/:=@#%+`'\"]")


def wrap(text, max_units):
    """估寬度折行：先在「、」「，」空白之後斷；再不行就在英數名稱的前面斷（不把名稱切開）；行首不放收尾的標點（留在上一行行尾）。"""
    out, cur, cu = [], "", 0.0
    for ch in text:
        u = units(ch)
        if cu + u > max_units and cur and ch not in NO_START:
            cut = max(cur.rfind(c) for c in SEP)
            k = len(cur)
            while k > 0 and WORD.match(cur[k - 1]):
                k -= 1
            while 0 <= cut < len(cur) - 1 and cur[cut + 1] in NO_START:     # 收尾的標點跟著上一行
                cut += 1
            if cut >= len(cur) * 0.55:
                out.append(cur[:cut + 1])
                cur = cur[cut + 1:]
            elif WORD.match(ch) and k >= len(cur) * 0.3 and k < len(cur):
                out.append(cur[:k])
                cur = cur[k:]
            else:
                out.append(cur)
                cur = ""
            cu = sum(units(c) for c in cur)
        cur += ch
        cu += u
    out.append(cur)
    return out


def trunc(s, n):
    """截到 n 個字以內，盡量在「、」「；」「，」空白之後截（不切在名稱中間），後面加「…」。"""
    if len(s) <= n:
        return s
    cut = max(s.rfind(c, 0, n) for c in "、；，。 ")
    return (s[:cut + 1] if cut > n * 0.6 else s[:n]) + "…"


def span(rows):
    """[[行號, 那一行]] → 「第 a～b 行」（剪的那一段在原檔的範圍）。"""
    return f"第 {rows[0][0]}～{rows[-1][0]} 行"


def capacity(w, h, size, margin=0.1, spacing=1.3):
    """這個框在 size pt 時一行最多幾個單位（中文 2、英數 1）、最多幾行（偏保守）。"""
    return int((w - 2 * margin) * 144 / size * 0.93), int((h - 2 * margin) * 72 / (size * spacing))


def style(run, size=14, bold=False, color=T.TEXT_1, rgb=None):
    f = run.font
    f.size, f.bold = Pt(size), bold
    if rgb:
        f.color.rgb = RGBColor.from_string(rgb)
    else:
        f.color.theme_color = color


def frame(shape, margin=0.1, anchor=MSO_ANCHOR.TOP):
    tf = shape.text_frame
    tf.word_wrap, tf.auto_size, tf.vertical_anchor = True, MSO_AUTO_SIZE.NONE, anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    return tf


def paras(tf, items, size=14, color=T.TEXT_1, align=PP_ALIGN.LEFT, spacing=1.1, after=0):
    """items：每一段是字串，或 [(字, {size, bold, color}) …]；段落前面加 • 用 ("• ", …)。"""
    first = True
    for it in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment, p.line_spacing = align, spacing
        p.space_after = Pt(after)
        for text, opt in ([(it, {})] if isinstance(it, str) else it):
            r = p.add_run()
            r.text = text
            style(r, opt.get("size", size), opt.get("bold", False), opt.get("color", color), opt.get("rgb"))


def text(s, x, y, w, h, items, size=14, color=T.TEXT_1, fill=None, tint=0.85, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, margin=0.1,
         spacing=1.1, after=0, check=True):
    if fill is None:
        shape = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    else:
        shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        shape.adjustments[0] = 0.06
        shape.fill.solid()
        shape.fill.fore_color.theme_color = fill
        shape.fill.fore_color.brightness = tint
        shape.line.fill.background()
        shape.shadow.inherit = False
    tf = frame(shape, margin, anchor)
    paras(tf, items, size, color, align, spacing, after)
    if check:     # 估一下放不放得下
        mu, ml = capacity(w, h, size, margin, spacing * 1.2)
        need = sum(len(wrap("".join(t for t, _ in ([(i, {})] if isinstance(i, str) else i)), mu)) for i in items)
        if need > ml:
            WARN.append(f"〈{CUR['title']}〉的文字可能放不下：{need} 行 > {ml} 行（{str(items[0])[:30]}…）")
    return shape


def code(s, x, y, w, h, lines, nums=None, size=10, src=None, trim=False):
    """原文框：lines 一行一個字串；nums 是每一行的行號（灰色），折行的接續行不寫行號。放不下：trim 時截掉、寫「…（略）」，不然記警告。"""
    if src:
        text(s, x, y - 0.36, w, 0.34, [[("剪自 ", {"size": 11, "bold": True, "color": T.TEXT_2}), (src, {"size": 11, "color": T.TEXT_2})]], margin=0, check=False)
    width = max((len(str(n)) for n in nums if n != ""), default=0) if nums else 0
    pre = width * 1.15 + 2 if nums else 0
    mu, ml = capacity(w, h, size, 0.12)
    rows = []
    for k, ln in enumerate(lines):
        segs = wrap(ln.replace("\t", "  "), max(mu - pre, 20))
        for j, seg in enumerate(segs):
            num = str(nums[k]) if nums and j == 0 and nums[k] != "" else ""
            pair = (("" if j == 0 else "00", "") if not nums else ("0" * (width - len(num)), num + "｜") if num else ("0" * width + "｜", ""))
            rows.append((pair, seg))
    if len(rows) > ml:
        if trim:
            rows = rows[:ml - 1] + [(("0" * width + "｜", "") if nums else ("", ""), "…（略）")]
        else:
            WARN.append(f"〈{CUR['title']}〉的原文框放不下：{len(rows)} 行 > {ml} 行（{src}）")
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    box.adjustments[0] = 0.03
    box.fill.solid()
    box.fill.fore_color.theme_color = T.BACKGROUND_2
    box.line.color.theme_color = T.ACCENT_5
    box.line.width = Pt(0.75)
    box.shadow.inherit = False
    tf = frame(box, 0.12)
    items = [[(hide, {"size": size, "color": T.BACKGROUND_2}), (num, {"size": size, "color": T.ACCENT_5}), (seg or " ", {"size": size})]
             for (hide, num), seg in rows]
    paras(tf, items, size, spacing=1.0)
    return len(rows)


def chips(s, roles):
    x = W - 0.5 - 1.0 * len(roles) - 0.1 * (len(roles) - 1)
    for r in roles:
        c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(0.5), Inches(1.0), Inches(0.42))
        c.adjustments[0] = 0.5
        c.fill.solid()
        c.fill.fore_color.theme_color = ROLE[r]
        c.fill.fore_color.brightness = 0.8
        c.line.fill.background()
        c.shadow.inherit = False
        tf = frame(c, 0.02, MSO_ANCHOR.MIDDLE)
        paras(tf, [[(r, {"size": 14, "bold": True, "color": ROLE[r]})]], align=PP_ALIGN.CENTER)
        x += 1.1


SECTIONS = []
CUR = {"title": ""}


def section_mark(name):
    SECTIONS.append([name, []])


def track(slide):
    SECTIONS[-1][1].append(slide.slide_id)


def number(s):
    n = len(prs.slides._sldIdLst)
    text(s, W - 1.2, H - 0.42, 0.8, 0.3, [[(str(n), {"size": 10, "color": T.TEXT_2})]], align=PP_ALIGN.RIGHT, margin=0, check=False)


def content(title, roles=()):
    s = prs.slides.add_slide(L_CONTENT)
    CUR["title"] = title
    s.shapes.title.text = title
    for p in s.shapes.title.text_frame.paragraphs:
        p.alignment = PP_ALIGN.LEFT
        for r in p.runs:
            style(r, 30, True, T.TEXT_1)
    s.shapes.title.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    chips(s, roles)
    number(s)
    track(s)
    return s


def divider(title, sub):
    s = prs.slides.add_slide(L_SECTION)
    CUR["title"] = title
    s.shapes.title.text = title
    for r in s.shapes.title.text_frame.paragraphs[0].runs:
        style(r, 40, True, T.BACKGROUND_1)
    body = s.placeholders[1]
    body.text = sub
    for p in body.text_frame.paragraphs:
        for r in p.runs:
            style(r, 18, False, T.BACKGROUND_2)
    track(s)
    return s


def box(s, x, y, w, h, label, role, size=14, sub=None):
    items = [[(label, {"size": size, "bold": True, "color": T.TEXT_1})]] + [[(x, {"size": 12, "color": T.TEXT_2})] for x in (sub or "").split("\n") if x]
    return text(s, x, y, w, h, items, fill=ROLE[role], tint=0.8, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, margin=0.05, check=False)


def arrow(s, x1, y1, x2, y2, color=T.TEXT_2):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.theme_color = color
    c.line.width = Pt(1.5)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    return c


def table(s, x, y, w, rows, colw, size=12, head=True, h_row=0.4):
    shape = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(h_row * len(rows)))
    tb = shape.table
    for k, cw in enumerate(colw):
        tb.columns[k].width = Inches(cw)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tb.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            tf = cell.text_frame
            tf.word_wrap = True
            paras(tf, [[(str(val), {"size": size, "bold": head and i == 0, "color": T.BACKGROUND_1 if head and i == 0 else T.TEXT_1})]], size)
            cell.fill.solid()
            if head and i == 0:
                cell.fill.fore_color.theme_color = T.TEXT_1
            else:
                cell.fill.fore_color.theme_color = T.BACKGROUND_1 if i % 2 else T.BACKGROUND_2
    return shape


def note(s, x, y, w, h, items, head="看這裡", role="核對", size=14):
    return text(s, x, y, w, h, [[(head, {"size": size, "bold": True, "color": ROLE[role]})]] + [[("• ", {"size": size}), (i, {"size": size})] for i in items],
                fill=ROLE[role], tint=0.88, size=size, after=4)


def lines_of(t):
    return t.split("\n")


def compact(raw):
    """AI 回的 JSON：一個欄位一行；清單裡的每一項各一行（不是 JSON 的照原樣）。"""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return raw
    if not isinstance(data, dict):
        return raw
    out = ["{"]
    keys = list(data)
    for i, k in enumerate(keys):
        v, end = data[k], "," if i < len(keys) - 1 else ""
        if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            out.append(f'  "{k}": [')
            out += [f"    {json.dumps(x, ensure_ascii=False)}" + ("," if j < len(v) - 1 else "") for j, x in enumerate(v)]
            out.append("  ]" + end)
        else:
            out.append(f'  "{k}": {json.dumps(v, ensure_ascii=False)}{end}')
    return "\n".join(out + ["}"])


def appendix(title, body, start=1, size=10, src=None, skip=None):
    """很長的原文分頁放：每一頁照估的行數切，行號照原文（start 起算）。skip：不放的行號範圍 [(a, b, 說明)]。"""
    ls = lines_of(body)
    items = []
    k = 0
    while k < len(ls):
        n = start + k
        hit = next((sk for sk in (skip or []) if sk[0] <= n <= sk[1]), None)
        if hit:
            items.append((None, f"…（第 {hit[0]}～{hit[1]} 行：{hit[2]}）"))
            k += hit[1] - hit[0] + 1
            continue
        items.append((n, ls[k]))
        k += 1
    mu, ml = capacity(12.33, 5.3, size, 0.12)
    need = [len(wrap(ln, max(mu - 8, 20))) for _, ln in items]
    total = sum(need)
    def split(per):
        pages, cur, used = [], [], 0
        for (n, ln), k in zip(items, need):
            if used + k > per and cur:
                pages.append(cur)
                cur, used = [], 0
            cur.append((n, ln))
            used += k
        return pages + [cur]

    fewest = len(split(ml))
    per = -(-total // fewest)
    while len(split(per)) > fewest:          # 頁數不變的前提下，每一頁平均
        per += 1
    pages = split(per)
    for i, pg in enumerate(pages, 1):
        s = content(f"{title}（{i}/{len(pages)}）")
        a, b = next((n for n, _ in pg if n), "-"), next((n for n, _ in reversed(pg) if n), "-")
        code(s, 0.5, 1.6, 12.33, 5.3, [ln for _, ln in pg], [n if n else "" for n, _ in pg], size, src=f"{src}（第 {a}～{b} 行）" if src else None)
    return len(pages)


# =========================== 投影片 ===========================
section_mark("封面與導讀")
s = prs.slides.add_slide(L_TITLE)
CUR["title"] = "封面"
s.shapes.title.text = "流程剪報說明"
s.shapes.title.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
for r in s.shapes.title.text_frame.paragraphs[0].runs:
    style(r, 44, True, T.BACKGROUND_1)
sub = s.placeholders[1]
sub.text = ""
paras(sub.text_frame, [[("問題或推來的事件，一站一站實際長什麼樣子", {"size": 24, "bold": True, "color": T.BACKGROUND_1})],
                       [(f"{D['made']}｜程式 {D['head']}、資料地圖 {D['map_version']}（手冊查到原因時的核對 #76 還沒放進來）",
                         {"size": 16, "color": T.BACKGROUND_2})],
                       [("原文取自實際的紀錄：演練 f2 的 D2（gemma4:31b 第 3 次）、真實專案評測 doc_sched_iter（gemma4:26b）", {"size": 16, "color": T.BACKGROUND_2})]],
      align=PP_ALIGN.LEFT, after=6)
track(s)

s = content("怎麼看這份簡報")
text(s, 0.5, 1.45, 5.9, 0.45, [[("右上角的標籤：這一站是誰做的", {"size": 18, "bold": True})]], check=False)
y = 2.05
for r, meaning in (("程式", "照寫好的規則做事：撈紀錄、核對、組回覆、存檔"), ("AI", "本機的模型：只在要判斷的地方出手"),
                   ("核對", "程式檢查 AI 寫的東西（出處、事實）"), ("手冊", "排查手冊（人寫的，一類事件一節）"),
                   ("地圖", "資料地圖＝知識拓樸（人寫的，一種東西一節）"), ("人", "使用者或值班的人")):
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(y), Inches(1.0), Inches(0.42))
    c.adjustments[0] = 0.5
    c.fill.solid()
    c.fill.fore_color.theme_color = ROLE[r]
    c.fill.fore_color.brightness = 0.8
    c.line.fill.background()
    c.shadow.inherit = False
    paras(frame(c, 0.02, MSO_ANCHOR.MIDDLE), [[(r, {"size": 14, "bold": True, "color": ROLE[r]})]], align=PP_ALIGN.CENTER)
    text(s, 1.65, y - 0.02, 4.8, 0.5, [meaning], size=14, check=False)
    y += 0.62
text(s, 6.9, 1.45, 5.9, 0.45, [[("原文框怎麼讀", {"size": 18, "bold": True})]], check=False)
code(s, 6.9, 2.45, 5.9, 1.3, ["SCH_TRAFFIC_HOLD robots=tb2,tb3 …", "（灰色的 589｜是原文的行號）"], [589, ""], 12,
     src="cut/shift_d/02/rosout.log（第 589 行）")
note(s, 6.9, 4.05, 5.9, 2.9, ["「剪自」後面是原文的檔案與行號；「rosout.log:589」＝ rosout.log 的第 589 行",
                              "原文太長的放在最後的附錄，一行一行照原文、附行號",
                              "「看這裡」是註解，不是原文"], head="讀法", role="程式")

s = content("兩件實際的例子")
text(s, 0.5, 1.45, 6.0, 0.5, [[("入口 A：你在對話裡問（doc_sched_iter）", {"size": 18, "bold": True, "color": ROLE["AI"]})]], check=False)
text(s, 0.5, 2.0, 6.0, 2.4, ["問：「照 fih_rmf_system 的 scheduler 規格書：scheduler.max_delay_threshold_iter 實際上是什麼的上限？預設多少？引用規格書的編號。」",
                             f"真實專案評測，gemma4:26b；{D['qa_seconds']} 秒、{D['qa_calls']} 次模型呼叫",
                             "問的剛好是 D2 那一個參數"], size=14, after=8)
text(s, 6.9, 1.45, 6.0, 0.5, [[("入口 B：系統推來事件（D2）", {"size": 18, "bold": True, "color": ROLE["程式"]})]], check=False)
text(s, 6.9, 2.0, 5.9, 2.4, ["推來：09:11:40 排程發出停車告警，把 tb2、tb3 停住",
                             "答案：09:06 有人在系統參數頁把「每次排程最多處理幾個衝突」從 2000 改成 6",
                             "演練 f2，gemma4:31b 第 3 次：一路查到這個原因"], size=14, after=8)
note(s, 0.5, 4.6, 12.33, 2.3, [f"入口 A 的紀錄：{D['paths']['RA']}",
                               f"入口 B 的紀錄：{D['paths']['RB']}",
                               "那一次的地圖是 0.4.0；0.4.1 只改了「自動調度的設定」一句，D2 用到的節一樣"], head="紀錄在哪", role="人", size=14)

s = content("整條路一張圖")
text(s, 0.5, 1.35, 12.3, 0.4, [[("入口 A：你在對話裡問", {"size": 16, "bold": True})]], check=False)
xs = [0.5 + i * 1.8 for i in range(7)]
for i, (lab, role, sub) in enumerate((("A1 你問", "人", ""), ("A2 工作單", "AI", "程式核對原話"), ("A3 選領域", "AI", ""), ("A4 選技能", "AI", ""),
                                      ("A5 填表單", "AI", "程式執行、存檔"), ("A6 回報", "AI", "程式核對、退回"), ("A7 回答你", "AI", "程式排好、附原文"))):
    box(s, xs[i], 1.85, 1.55, 0.95, lab, role, 14, sub or None)
    if i:
        arrow(s, xs[i - 1] + 1.55, 2.32, xs[i], 2.32)
text(s, 0.5, 3.1, 12.3, 0.4, [[("入口 B：系統推來事件", {"size": 16, "bold": True})]], check=False)
xb = [0.5 + i * 1.38 for i in range(9)]
for i, (lab, role) in enumerate((("1 推來", "程式"), ("2 翻手冊", "手冊"), ("3 準備地圖", "地圖"), ("4 列猜測", "AI"), ("5 查證", "AI"),
                                 ("6 成立？", "核對"), ("7 往下一層", "AI"), ("8 組回覆", "程式"), ("9 判分", "人"))):
    box(s, xb[i], 3.6, 1.2, 0.95, lab, role, 14)
    if i:
        arrow(s, xb[i - 1] + 1.2, 4.07, xb[i], 4.07)
note(s, 0.5, 4.9, 6.0, 2.0, ["第 2 站手冊的條件對上 → 程式照手冊寫原因、AI 只寫建議 → 直接到第 8 站",
                             "第 6 站 3 個猜測都不成立 → 請值班的人確認 → 第 8 站"], head="兩條捷徑", role="程式")
note(s, 6.8, 4.9, 6.0, 2.0, ["入口 A 目前沒有用到手冊與地圖",
                             "入口 B 第 3～7 站：只留猜測的開關打開時才走"], head="注意", role="人")

section_mark("四個角色")
divider("1　四個角色", "程式、AI、排查手冊、資料地圖（知識拓樸）——各附一段原文")
s = content("四個角色")
for (x, y, r, head, body) in ((0.5, 1.45, "程式", "程式", "照寫好的規則做事：撈紀錄、核對、組回覆、存檔。它不猜原因。"),
                              (6.9, 1.45, "AI", "AI（gemma4 26b、31b）", "只在要判斷的地方出手：猜原因、選下一步、讀紀錄寫回答。每叫一次就開一個新的對話，只給這一步要的東西。"),
                              (0.5, 4.25, "手冊", "排查手冊", "人寫的，一類事件一節：「適用」管哪種事件、「查法表」查哪幾行、「建議表」查到什麼怎麼辦。"),
                              (6.9, 4.25, "地圖", "資料地圖（知識拓樸）", "人寫的，一種東西一節：有哪些東西、記在哪、欄位的意思、誰跟誰有關、什麼管什麼。不寫原因。")):
    text(s, x, y, 5.95, 2.55, [[(head, {"size": 20, "bold": True, "color": ROLE[r]})], body], fill=ROLE[r], tint=0.88, size=16, after=8)

s = content("程式：主要的檔案與行號", ("程式",))
CL = D["code_lines"]
table(s, 0.5, 1.45, 12.33, [["檔案:行號", "做什麼", "在哪一站"],
                            [f"evals/incidents/triggers.py:{CL['triggers.push']}", "推的那一邊（演練用；上線時是調度系統）：挑出要推的事件、整理推的內容（push）", "B1"],
                            [f"agent_core/pushed.py:{CL['pushed.investigate']}", "推來的事件整條路：翻手冊、列猜測、查證、往下一層、組回覆（investigate）", "B2～B8"],
                            [f"agent_core/playbook.py:{CL['playbook.run']}、{CL['playbook.check']}", "讀手冊、照手冊的查法撈紀錄（run）；程式先查猜測寫的那一種（check）", "B2、B5"],
                            [f"agent_core/datamap.py:{CL['datamap.render']}、{CL['datamap.stops']}", "讀地圖、填上這一次的資料（render）；列往下一層的下一站（stops）", "B3、B7"],
                            ["agent_core/domain_session.py", "接手查的 AI（領域 session）：選領域、選技能、填表單、回報", "A3～A6、B5、B7"],
                            [f"agent_core/answers.py:{CL['answers.answer_problems']}", "核對回報：引用的那一行在不在、寫的事在不在那一行（answer_problems）", "A6、B6"],
                            [f"prompts/harness/pushed.md:{CL['guess_system']}、{CL['deeper_system']}", "給 AI 的字（列猜測 guess_system、往下一層 deeper_system…），程式只填值", "B4、B7"]],
      [3.4, 7.3, 1.63], size=13, h_row=0.62)

s = content("AI：一次呼叫長什麼樣子", ("AI",))
text(s, 0.5, 1.4, 12.3, 0.8, ["每叫一次就開一個新的對話：一段 system（這一步的規則）＋一段 user（這一步的資料）→ AI 回一段 JSON，欄位由程式規定。例：D2 往下一層那一次"],
     size=14, check=False)
n = code(s, 0.5, 2.7, 7.4, 4.25, lines_of(D["dp_system"]), size=10, src="plan_jobs/…_070311/calls.jsonl 的 system（規則）")
code(s, 8.2, 2.7, 4.63, 2.35, lines_of(D["dp_response"]), size=10, src=f"同一次 AI 回的（{D['dp_ms'] / 1000:.1f} 秒）")
note(s, 8.2, 5.35, 4.63, 1.6, ["user（資料）在第 7 站那一頁", "格式不對程式不收；AI 看不到別的步驟"], role="AI")

s = content("排查手冊：〈回報故障〉（上半：適用與查法）", ("手冊",))
hb = D["handbook"]
half = next(i for i in range(len(hb)) if hb[i][1].startswith("|") and (i + 1 == len(hb) or not hb[i + 1][1].startswith("|"))) + 1   # 查法表之後
ask = [k for k, ln in hb[:half] if ln.startswith("|")]
say_at = next(k for k, ln in hb if ln.startswith("- 說明："))
code(s, 0.5, 1.75, 8.3, 4.2, [ln for _, ln in hb[:half]], [k for k, _ in hb[:half]], 10, src=f"skills_system/handbooks/rmf_dispatch.md（{span(hb[:half])}）")
note(s, 9.1, 1.75, 3.73, 5.2, [f"第 {next(k for k, ln in hb if ln.startswith('- 適用：'))} 行「適用」：推來的是 REG_ROBOT_STATUS next=FAIL 或 RSM_STALLED reason=fail，就用這一節",
                               f"第 {say_at} 行「說明」：手冊查到原因時，程式照這一句寫【原因】",
                               f"第 {ask[0]}～{ask[-1]} 行「查法表」：①②③ 是程式要撈的行，{{robot}} 換成推來的那一台"], role="手冊")
s = content("排查手冊：〈回報故障〉（下半：建議表）", ("手冊",))
code(s, 0.5, 1.75, 12.33, 2.9, [ln for _, ln in hb[half:]], [k for k, _ in hb[half:]], 10, src=f"skills_system/handbooks/rmf_dispatch.md（{span(hb[half:])}）")
note(s, 0.5, 4.95, 12.33, 2.0, [f"「查到」對上、種類是「做」的那一列 ＝ 手冊查到原因：程式照第 {say_at} 行的說明寫【原因】，AI 只寫怎麼處理",
                                "種類是「查（固定）」的列 ＝ AI 可以選的「可以再查的地方」（第 2 站的側欄）"], role="手冊")

s = content("資料地圖（知識拓樸）：17 節怎麼連", ("地圖",))
s.shapes.add_picture(TOPO, Inches(0.9), Inches(1.4), Inches(11.53), Inches(5.83))
text(s, 7.4, 5.6, 5.4, 1.2, ["實線＝關係（欄位指到哪一節）；虛線＝影響（這一節管哪幾種事件）。圖裡的字小，細節看下兩頁的表"], size=14, check=False)
things = [n for n in D["nodes"] if not n["affects"]]
s = content("知識拓樸：原本的 8 節與「關係」", ("地圖",))
table(s, 0.5, 1.45, 12.33, [["節", "資料記在哪", "關係（欄位 → 連到哪一節）"]] +
      [[n["name"], n["kind"], "；".join(f"{f} → {tgt}" for tgt, f in n["relations"]) or ("（車那一節的每一台都有自己的 log）" if n["name"] == "車自己的紀錄" else "—")]
       for n in things], [1.9, 3.9, 6.53], size=13, h_row=0.6)
changes = [n for n in D["nodes"] if n["affects"]]
s = content("知識拓樸：變更與設定 9 節與「影響」", ("地圖",))
table(s, 0.5, 1.45, 12.33, [["節", "資料記在哪", "影響（管幾種事件，例）"]] +
      [[n["name"], n["kind"], f"{n['affects']} 種（例：{n['example']}）"] for n in changes], [2.6, 4.2, 5.53], size=13, h_row=0.52)

s = content("資料地圖：一節長什麼樣子", ("地圖",))
me = D["map_event"]
code(s, 0.5, 1.75, 12.33, 2.15, [trunc(l, 150) for _, l in me], [k for k, _ in me], 10, src=f"skills_system/maps/rmf_dispatch.md（{span(me)}）")
mp = D["map_param"]
n_aff = next(n["affects"] for n in D["nodes"] if n["name"] == "系統參數")
code(s, 0.5, 4.45, 12.33, 2.5, [trunc(l, 150) + (f"（共 {n_aff} 種）" if l.startswith("- 影響") and len(l) > 150 else "") for _, l in mp], [k for k, _ in mp], 10,
     src=f"skills_system/maps/rmf_dispatch.md（{span(mp)}）")

s = content("資料地圖的標籤", ("地圖",))
table(s, 0.5, 1.45, 12.33, [["標籤", "意思", "AI 看得到嗎"],
                            ["是什麼", "一兩句說明", "看得到"], ["查法", "用哪個技能、問系統哪裡", "看得到"],
                            ["資料", "資料記在哪：快照的哪一份清單、哪幾種事件、車的 log 裡含哪些字", "程式換成「資料在哪、這一次幾筆」再給"],
                            ["欄位", "欄位的意思", "看得到（這一次一筆都沒有時不給）"],
                            ["種類", "哪個欄位要數有幾種值", "程式附上這一次實際的值與筆數"],
                            ["關係", "欄位指到哪一節（第 87 行：事件的 robot → 車）", "看得到；往下一層照它列站"],
                            ["影響", "這一節管哪幾種事件（第 106 行：系統參數管 45 種）", "程式只留推來的那幾種；往下一層照它列站"],
                            ["依據", "從調度系統的哪份文件整理的", "看不到（給人看的）"]], [1.4, 6.0, 4.93], size=13, h_row=0.55)

section_mark("入口 A")
divider("2　入口 A：你在對話裡問問題", "例子：真實專案評測 doc_sched_iter（問的剛好是 D2 那一個參數）\n這條路目前沒有用到手冊和地圖")
qm = [compact(m) for m in D["qa_msgs"]]
s = content("A1～A2　你問的、AI 寫的工作單", ("人", "AI", "核對"))
code(s, 0.5, 1.75, 5.6, 1.6, [D["qa_question"]], size=12, src="evals/repo/questions.py（第 553 行）：你問的原話")
code(s, 6.4, 1.75, 6.43, 3.9, lines_of(json.dumps(D["qa_tool"], ensure_ascii=False, indent=1)), size=10, src="runs.jsonl 的 tool_calls[0]：工作單與核對的結果")
note(s, 0.5, 3.65, 5.6, 3.3, ["跟你對話的 AI 判斷要查，交出工作單：子目標（goal）、要回答的項目（items）",
                              "程式核對：每一項都要是你的原話；不是的拿掉（dropped），漏了的問句補上（added）——這一題都沒有"], role="核對")
s = content("A3　接手的 AI 第一眼看到的、第一個決定", ("AI",))
code(s, 0.5, 1.75, 7.0, 5.2, lines_of(qm[0]), size=10, src="domain_jobs/…/job.json 的 messages[0]（程式給的第一則）")
code(s, 7.8, 1.75, 5.03, 3.6, lines_of(qm[1]), size=10, src="messages[1]（AI 回的：選領域）")
note(s, 7.8, 5.6, 5.03, 1.35, ["state 寫 domains：先選領域；它選 repo_analysis"], role="AI")
s = content("A4　程式給技能清單，AI 選一個", ("程式", "AI"))
code(s, 0.5, 1.75, 7.0, 5.2, lines_of(qm[2]), size=10, src="messages[2]（技能清單，前段；全文在附錄）", trim=True)
code(s, 7.8, 1.75, 5.03, 4.0, lines_of(qm[3]), size=10, src="messages[3]（AI 回的：選 doc_lookup）")
s = content("A5　參數表單：程式給、AI 填", ("程式", "AI"))
code(s, 0.5, 1.75, 6.3, 5.2, lines_of(qm[4]), size=10, src="messages[4]（程式給的參數表單）")
code(s, 7.1, 1.75, 5.73, 4.2, lines_of(qm[5]), size=10, src="messages[5]（AI 填的表單）")
note(s, 7.1, 6.1, 5.73, 0.85, ["quote 要一字不改抄原文；程式核對"], role="核對", size=14)
s = content("A5　程式執行、把結果給它", ("程式",))
code(s, 0.5, 1.75, 8.0, 5.2, lines_of(qm[6]), size=10, src="messages[6]（程式執行完給它的結果）")
note(s, 8.8, 1.75, 4.03, 5.2, ["「系統只留原文裡的名稱」「系統補的參數」是程式做的",
                               "AI 寫的「scheduler 規格書」被程式換成實際的那一份：scheduler.md",
                               "結果存成 #2，回報時可以寫 #2"], role="程式")
s = content("A6　回報", ("AI",))
code(s, 0.5, 1.75, 12.33, 5.2, lines_of(qm[7]), size=10, src="messages[7]（AI 的第一次回報）")
s = content("A6　程式核對，退回不清楚的地方", ("核對",))
code(s, 0.5, 1.75, 12.33, 2.6, lines_of(qm[8]), size=10, src="messages[8]（程式寫的核對結果，退回）")
note(s, 0.5, 4.65, 12.33, 2.3, ["這是程式的核對，不是你新的問題：第 1 項的出處只寫了整份 #2，程式問「是 #2 裡的哪一行」",
                                "只改列出的那幾項，其他照原樣回報"], role="核對")
s = content("A6　改過的回報", ("AI", "核對"))
code(s, 0.5, 1.75, 8.3, 5.2, lines_of(qm[9]), size=10, src="messages[9]（AI 改過的回報）")
note(s, 9.1, 1.75, 3.73, 5.2, ["第一次的出處只寫「#2」（整份搜尋結果）",
                               "程式寫成問題「是 #2 裡的哪一行？」退回；AI 改成「#2: 59」",
                               "程式再把 #2 的第 59 行換成 scheduler.md:59，附上那一行的原文"], role="核對")
s = content("A7　回答你", ("AI", "程式"))
code(s, 0.5, 1.75, 12.33, 3.9, lines_of(D["qa_reply"]), size=10, src="runs.jsonl 的 reply（你看到的回答）")
note(s, 0.5, 5.95, 12.33, 1.0, ["「>」開頭的那幾行是程式加的：出處那一行的原文"], role="程式")

section_mark("入口 B")
divider("3　入口 B：系統推來事件（用 D2 走一遍）", "演練 f2 的 D2，gemma4:31b 第 3 次：從「排程把車停住」一路查到「有人把上限改成 6」")
push = D["push"]
s = content("第 1 站　推來事件", ("程式",))
code(s, 0.5, 1.75, 12.33, 2.6, ["推來的那一行（event）：", push["event"], "", "要查的一題（ask）：", push["ask"], "", "已知（known，系統自己的紀錄）："] + push["known"],
     size=10, src="runs.jsonl 裡 D2 的 push")
heads = [ln for ln in lines_of(push["facts"]) if ln.startswith("【")]
code(s, 0.5, 4.95, 7.4, 2.0, heads, size=10, src="附上的紀錄（facts）的四段標題（全文在附錄）")
note(s, 8.2, 4.95, 4.63, 2.0, ["已知是程式找的、照原文放，AI 改不掉", "這一刻 AI 還沒出場"], role="程式")
s = content("第 2 站　翻手冊：D2 沒對上", ("程式", "手冊"))
ha = D["handbook_apply"]
code(s, 0.5, 1.75, 8.3, 5.2, [l for _, l in ha], [k for k, _ in ha], 10, src="skills_system/handbooks/rmf_dispatch.md 每一節的「適用」")
note(s, 9.1, 1.75, 3.73, 5.2, ["程式拿推來的事件代碼對每一節的「適用」",
                               "D2 推來的是 SCH_TRAFFIC_HOLD，沒有一節寫它",
                               f"紀錄裡 playbook 是 {json.dumps(D['d2_playbook'])}：直接往下走"], role="手冊")
s = content("第 2 站側欄：手冊查到原因（D5）", ("手冊", "程式"))
code(s, 0.5, 1.75, 8.6, 5.2, lines_of(D["d5_reply"]), size=10, src="runs.jsonl 裡 D5 的 reply（截到 AI 的建議）", trim=True)
note(s, 9.4, 1.75, 3.43, 5.2, ["對上〈回報故障〉，程式撈 ①②③",
                               "建議表「① 查到｜做」對上：手冊查到原因，程式照說明寫【原因】",
                               "這一件手冊說錯：車沒壞，是 31 號樁沒供電——#76 要改的"], role="手冊")
s = content("第 2 站側欄：可以再查的地方（E1）", ("AI", "程式"))
code(s, 0.5, 1.75, 8.3, 5.2, lines_of(D["e1_user"]), size=10, src="E1（26b 第 1 次）給 AI 的那一則", trim=True)
code(s, 9.1, 1.75, 3.73, 3.4, lines_of(D["e1_response"]), size=10, src="AI 回的")
note(s, 9.1, 5.4, 3.73, 1.55, ["選 S2：程式照建議表查，8 行加進已知"], role="程式")

s = content("第 3 站　準備地圖：原本 vs 給 AI 看的", ("程式", "地圖"))
code(s, 0.5, 1.75, 6.0, 3.4, [trunc(l, 95) for _, l in mp], [k for k, _ in mp], 10, src=f"地圖原本：rmf_dispatch.md（{span(mp)}）")
code(s, 6.83, 1.75, 6.0, 3.4, lines_of(D["rendered_param"]), size=10, src="給 AI 看的：列猜測那一則裡的「系統參數」")
table(s, 0.5, 5.4, 12.33, [["標籤", "程式做了什麼"],
                           ["資料", "去推來的資料夾數：這一節的 4 種事件，推來之前一共 1 筆（WEB_TUNING_UPDATED 1）"],
                           ["影響", "拿已知那幾行的代碼去對 45 種，只留對上的 SCH_TRAFFIC_HOLD"]], [1.6, 10.73], size=13, h_row=0.5)
s = content("第 3 站　跟這一件扯不上的節只寫一行", ("程式", "地圖"))
code(s, 0.5, 1.75, 7.6, 3.45, [trunc(l, 120) for _, l in D["map_roster"]], [k for k, _ in D["map_roster"]], 10, src=f"地圖原本：「名冊」（{span(D['map_roster'])}）")
code(s, 8.4, 1.75, 4.43, 3.45, lines_of(D["rendered_roster"]), size=10, src="給 AI 看的")
note(s, 0.5, 5.45, 12.33, 1.5, ["像大樓的樓層指南：出事時在每一間旁邊註記「出事之前有沒有動靜」，無關的折成一行",
                                "整份地圖約 8,000 字，D2 折完約 4,300 字；全文在附錄（列猜測那一則的後段）"], role="地圖")

gu = lines_of(D["g_user"])
sec = [(k + 1, ln) for k, ln in enumerate(gu) if ln.startswith("【") or ln.startswith("## ")]
s = content("第 4 站　列猜測：AI 收到什麼", ("AI",))
code(s, 0.5, 1.75, 6.0, 5.2, lines_of(D["g_system"]), size=10, src="system（規則）")
code(s, 6.8, 1.75, 6.03, 5.2, [trunc(ln, 38) for _, ln in sec], [k for k, _ in sec], 10, src=f"user 的每一段標題（共 {len(gu)} 行；全文在附錄）")
s = content("第 4 站　AI 回的 3 個猜測", ("AI",))
code(s, 0.5, 1.75, 8.3, 5.2, lines_of(compact(D["g_response"])), size=10, src="列猜測那一次 AI 回的")
note(s, 9.1, 1.75, 3.73, 5.2, ["每個猜測四欄：guess 猜什麼、expect 應該看得到什麼、target 與 check 請程式先查什麼",
                               "第 3 個猜「系統參數的上限設得太低」、請程式查 WEB_TUNING_UPDATED——地圖給的線索",
                               "照順序查證，第 1 個先成立就停；第 3 個沒輪到"], role="AI")

s = content("第 5 站　程式先撈（猜測 1）", ("程式",))
code(s, 0.5, 1.75, 12.33, 4.0, lines_of(D["v_check"]), size=10, src="verify job 的 messages[0] 裡【程式查證】那一段（前段；全文在附錄 B）", trim=True)
note(s, 0.5, 6.0, 12.33, 0.95, ["照 check=事件、target=SCH_PLAN_PUBLISHED 撈推來之前的紀錄（最多 15 筆），加進這一次查證的已知"], role="程式")
vm = {k: compact(v) for k, v in D["v_msgs"].items()}
s = content("第 5 站　交給 AI 查證：一來一回", ("AI", "程式"))
table(s, 0.5, 1.45, 12.33, [["第幾則", "誰", "內容"],
                            ["[0]", "程式", "子目標、要回答的項目、已知、程式撈的、附上的紀錄、這一次的猜測、地圖（全文在附錄）"],
                            ["[1]", "AI", "選領域：repo_analysis"], ["[2]", "程式", "技能清單"],
                            ["[3]", "AI", "選技能：find_lines"], ["[4]", "程式", "參數表單"],
                            ["[5]", "AI", "填表單：keyword=SCH_PLAN_PUBLISHED、files=rosout.log"],
                            ["[6]", "程式", "執行結果：彙整（#2）＋搜尋結果（#1）＋太長時的摘要（每條附行號）"],
                            ["[7]", "AI", "回報：第 1 項判定「成立」、出處 #1、rosout.log:590、rosout.log:589"]], [1.2, 1.2, 9.93], size=13, h_row=0.55)
s = content("第 5 站　程式給它的執行結果", ("程式",))
code(s, 0.5, 1.75, 12.33, 5.2, lines_of(vm["6"]), size=10, src="verify job 的 messages[6]", trim=True)
s = content("第 5 站　AI 的回報", ("AI",))
code(s, 0.5, 1.75, 12.33, 5.2, lines_of(vm["7"]), size=10, src="verify job 的 messages[7]（第 1 項多一欄 verdict＝判定；refs＝出處：#1 是存檔的搜尋結果、rosout.log:590 是第 590 行）")

s = content("第 6 站　算不算查證成立", ("核對",))
code(s, 0.5, 1.75, 7.6, 3.35, lines_of(json.dumps({"answers[0]": D["v_answer0"], "problems": D["v_problems"]}, ensure_ascii=False, indent=1)),
     size=10, src="verify job 的 answers 第 1 項與 problems")
code(s, 0.5, 5.75, 12.33, 1.2, [D["line589"], D["line590"]], [589, 590], 10, src="cut/shift_d/02/rosout.log（出處指的那兩行）")
note(s, 8.4, 1.75, 4.43, 3.35, ["兩件事都要有：AI 判定「成立」，而且 problems 是空的（過了核對）",
                               "第 590 行真的寫著 conflicts=6 capped=true",
                               "成立就停；但這只說明怎麼發生的"], role="核對")

s = content("第 7 站　程式怎麼列下一站", ("程式", "地圖"))
box(s, 0.5, 1.6, 3.6, 1.1, "引用的兩行", "核對", 16, "rosout.log:590、589")
arrow(s, 4.1, 2.15, 4.9, 2.15)
box(s, 4.9, 1.6, 3.6, 1.1, "代碼", "程式", 16, "SCH_PLAN_PUBLISHED\nSCH_TRAFFIC_HOLD")
arrow(s, 8.5, 2.15, 9.3, 2.15)
box(s, 9.3, 1.6, 3.53, 1.1, "地圖：系統參數", "地圖", 16, "「影響」寫著這兩種")
code(s, 0.5, 3.35, 7.6, 1.9, lines_of(json.dumps(D["dp_stops"], ensure_ascii=False, indent=1)), size=10, src="deeper job 的 stops")
note(s, 8.4, 3.35, 4.43, 3.6, ["N1 ＝「系統參數」推來之前的最後 1 筆",
                               "車的站沒列：這兩行只有 robots=tb2,tb3（好幾台），地圖「事件」的關係只寫 robot、other"], role="地圖")
s = content("第 7 站　給 AI 的那一則與它的選擇", ("AI",))
code(s, 0.5, 1.75, 8.6, 5.2, lines_of(D["dp_user"]), size=10, src="deeper 的 user（整則）", trim=True)
code(s, 9.4, 1.75, 3.43, 3.6, lines_of(D["dp_response"]), size=10, src=f"AI 回的（{D['dp_ms'] / 1000:.1f} 秒）")
note(s, 9.4, 5.6, 3.43, 1.35, ["選 N1：到上限只是經過"], role="AI")
s = content("第 7 站　再查一次：查到原因", ("AI", "核對"))
table(s, 0.5, 1.45, 6.0, [["步", "技能", "參數"]] + [[str(r[0]), r[1], r[2]] for r in D["dd_steps"]], [0.6, 1.4, 4.0], size=12, h_row=0.5)
code(s, 6.8, 1.75, 6.03, 3.3, lines_of(compact(json.dumps(D["dd_answers"][0], ensure_ascii=False))), size=10, src="deep job 的 answers 第 1 項")
code(s, 0.5, 5.75, 12.33, 1.2, [D["line382"]], [382], 10, src="cut/shift_d/02/rosout.log（出處指的那一行）")
note(s, 0.5, 4.1, 6.0, 0.95, [f"中間 {D['dd_blocked']} 次參數沒過核對、重填；problems：{json.dumps(D['dd_problems'])}"], role="核對", size=14)

s = content("第 8 站　組回覆、存檔", ("程式",))
code(s, 0.5, 1.75, 8.6, 5.2, lines_of(D["d2_reply"]), size=10, src="runs.jsonl 裡 D2 的 reply（前段；全文在附錄）", trim=True)
note(s, 9.4, 1.75, 3.43, 5.2, ["整份由程式組：推來的那一行、已知、要查的、查過的猜測、往下一層、回答（附出處原文）",
                               "建議只給人看，AI 不自己動手",
                               f"這一件存了 {len(D['saved'])} 個檔案"], role="程式")
s = content("第 9 站　判分（只有演練才有）", ("人",))
code(s, 0.5, 1.75, 7.6, 3.2, lines_of(json.dumps(D["verdict"], ensure_ascii=False, indent=1)), size=10, src="判定檔裡 D2（31b 第 3 次）那一筆")
table(s, 8.4, 1.75, 4.43, [["欄", "意思"], ["原因", "對／部分對／錯／查不到"], ["證據", "引用到答案的證據行"], ["建議", "照做會不會好"],
                           ["理由", "判的人寫的說明"], ["猜到", "對的原因有沒有出現在查證成立的回答或交給人的猜測裡"]], [1.0, 3.43], size=12, h_row=0.55)

section_mark("補充")
divider("4　補充", "核對過與沒過的例子、地圖用在哪兩個地方、接下來要做的")
s = content("通過核對：過的與沒過的", ("核對",))
code(s, 0.5, 1.75, 6.0, 3.6, lines_of(json.dumps({"refs": D["dd_answers"][0]["refs"], "problems": D["dd_problems"]}, ensure_ascii=False, indent=1)),
     size=10, src="過的：D2（31b 第 3 次）往下一層")
code(s, 6.83, 1.75, 6.0, 3.6, lines_of(json.dumps({"refs": D["fail_answer0"]["refs"], "problems": D["fail_problems"]}, ensure_ascii=False, indent=1)),
     size=10, src="沒過的：D2（31b 第 1 次）往下一層")
note(s, 0.5, 5.65, 12.33, 1.3, ["程式打開引用的那一行，確認寫的數字與名稱在那一行裡；第 1 次的回答說對了原因，可是多寫了引用段落裡沒有的 St_10，整段被擋下"], role="核對")
s = content("地圖用在哪兩個地方；E5 修正前後", ("地圖", "程式"))
text(s, 0.5, 1.4, 12.3, 0.9, ["① 第 3～5 站：填上這一次的資料，附在列猜測與查證的提示裡　② 第 7 站：沿著「影響」與「關係」列下一站"], size=14, check=False)
code(s, 0.5, 2.75, 6.0, 4.2, lines_of(D["e5_before"]), size=10, src="修正前（f2）：E5 的 N1，只剩別台車", trim=True)
code(s, 6.83, 2.75, 6.0, 4.2, lines_of(D["e5_after"]), size=10, src="修正後（c91d288）：多了 tb2 那一行", trim=True)
s = content("還沒定的、接著要做的", ("人",))
code(s, 0.5, 1.75, 12.33, 1.45, [l for _, l in D["config"]], [k for k, _ in D["config"]], 10, src=f"agent_core/config.py（{span(D['config'])}）")
note(s, 0.5, 3.5, 12.33, 3.45, ["第 3～7 站是 AGENT_PUSHED_GUESS=1 這個開關（演練打開）；預設還是舊做法，達到收斂條件再決定",
                                "入口 A 還沒接上手冊與地圖",
                                "手冊說錯原因（#76）：已寫好程式、還沒量——手冊查到原因時先問「這幾行跟手冊的說法對得上嗎」，對不上的去查證，成立才換"],
     head="接下來", role="人")

section_mark("附錄")
divider("附錄：很長的原文全文", "每一行照原文、附行號")
appendix("附錄 A　列猜測那一則", D["g_user"], src="D2 列猜測那一次的 user（plan_jobs/…_070210/calls.jsonl）")
appendix("附錄 B　查證那一則（開頭）", D["v_m0"], src="D2 查證猜測 1 的第一則（verify job 的 messages[0]）",
         skip=[(33, 91, "為什麼推來、時間範圍、事件的意思、對象的其他紀錄：跟附錄 A 一樣"),
               (100, len(lines_of(D["v_m0"])), "資料地圖：跟附錄 A 一樣")])
appendix("附錄 C　入口 A 的技能清單", D["qa_msgs"][2], src="doc_sched_iter 的 messages[2]")
appendix("附錄 D　D2 的回覆全文", D["d2_reply"], src="runs.jsonl 裡 D2 的 reply")
appendix("附錄 E　D2 附上的紀錄", push["facts"], src="runs.jsonl 裡 D2 的 push.facts")

# ---------- 存檔、主題（顏色與字型）、分節 ----------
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
print(OUT, len(prs.slides._sldIdLst), "slides")
for w in WARN:
    print("WARN", w)
