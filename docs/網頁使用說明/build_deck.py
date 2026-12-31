"""網頁使用說明的簡報（python-pptx；不是專案的程式）：給第一次用這個網頁的人——怎麼問、按鈕是什麼、旁邊那些數字與頁面在說什麼。
使用者 2026-12-29（框架討論紀錄第一百一十五次）：「網頁的使用說明請幫我獨立用另一份簡報做說明」。

用法（裝了 python-pptx 的 Python；做法見同一個資料夾的 README.md）：
    ~/tools/pptx_venv/bin/python docs/網頁使用說明/build_deck.py
寫到同一個資料夾的 網頁使用說明.pptx。圖是同一個資料夾的 網頁_*.png（1500×950）：page_live.py 拍的挑幾張改名放進來、capture.py 拍三張；
圖上的紅色號碼照 PIN 的位置畫（單位是圖的像素），換了圖要重對一次位置。版面、顏色、小工具照抄 docs/harness說明/build_deck.py（改一邊記得看另一邊）。
上下文的兩條線（%）照 agent_core/common/config.py 的出廠值算，找不到那幾行就停。
"""
import os
import re
import sys
import tempfile
import uuid
import zipfile

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.enum.dml import MSO_THEME_COLOR as T
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "網頁使用說明.pptx")
FONT = "Microsoft JhengHei"
THEME = {"dk1": "1F2A44", "lt1": "FFFFFF", "dk2": "4A5568", "lt2": "F2F4F7", "accent1": "2F6DB5", "accent2": "C9701E",
         "accent3": "2E8B57", "accent4": "7A4E9C", "accent5": "8A94A6", "accent6": "C0392B", "hlink": "2F6DB5", "folHlink": "7A4E9C"}
W, H = 13.333, 7.5
SHOT = (1500, 950)
WARN = []
RED, PRO, AI, SYS, OK = T.ACCENT_6, T.ACCENT_1, T.ACCENT_2, T.ACCENT_5, T.ACCENT_3
NUM = "①②③④⑤⑥⑦⑧⑨"


def config_value(name):
    """config.py 的出廠值（_env("…", 值) 那一行）；找不到就停。"""
    src = open(os.path.join(ROOT, "agent_core", "common", "config.py"), encoding="utf-8").read()
    m = re.search(rf"^{name} = _env\(\"\w+\", ([\d.]+)\)", src, re.M)
    if not m:
        sys.exit(f"config.py 找不到 {name} 的出廠值")
    return float(m.group(1))


NUM_CTX, SOFT, HARD = int(config_value("NUM_CTX")), config_value("SOFT_RATIO"), config_value("HARD_RATIO")

# 圖上的紅色號碼：(號碼, x, y)，單位是圖的像素（1500×950）；說明照號碼寫在每一張的 notes
PIN = {
    "網頁_全貌.png": [(1, 180, 204), (2, 650, 101), (3, 1200, 101), (4, 672, 886), (5, 560, 795), (6, 1010, 29)],
    "網頁_中止.png": [(1, 874, 853), (2, 470, 748)],
    "網頁_盯著.png": [(1, 430, 184), (2, 560, 355), (3, 440, 389), (4, 170, 381)],
    "網頁_通知.png": [(1, 240, 632), (2, 240, 732), (3, 150, 373)],
    "網頁_記住_卡片.png": [(1, 480, 874), (2, 450, 660), (3, 415, 764)],
    "網頁_記住的事.png": [(1, 560, 262), (2, 1380, 254)],
    "網頁_定期檢查.png": [(1, 181, 340), (2, 560, 248), (3, 1425, 300), (4, 1340, 99)],
    "網頁_原始文本.png": [(1, 360, 192), (2, 1120, 207)],
    "網頁_模型.png": [(1, 760, 190), (2, 380, 467), (3, 1350, 99)],
    "網頁_系統參數.png": [(1, 1360, 213), (2, 400, 308), (3, 340, 520), (4, 1345, 99)],
    "網頁_這台主機.png": [(1, 1360, 213), (2, 890, 278), (3, 880, 458)],
    "網頁_沒有模型.png": [(1, 600, 240)],
    "網頁_斜線選單.png": [(2, 800, 440)],
    "網頁_先問你.png": [(1, 840, 325), (2, 775, 780)],
}
# 切一塊放大：名字 → (圖, (左, 上, 右, 下), [(號碼, x, y)]) ；x、y 是切下來那一塊裡的像素（可以是負的：畫在那一塊外面）
STRIP = (250, 814, 870, 852)        # 狀態列那一條；平常與收起來切同一塊，放大的比例才一樣
CROP = {
    "問一句": ("網頁_全貌.png", (237, 128, 893, 806), [(1, 83, 160), (2, 320, 215), (3, 128, 262), (4, 153, 342), (5, 143, 486), (6, 133, 542)]),
    "平常": ("網頁_全貌.png", STRIP, [(1, 18, -13), (2, 100, -13), (3, 131, 51), (4, 425, -13)]),
    "細項": ("網頁_狀態列_細項.png", (250, 680, 880, 852), [(5, 600, 26)]),
    "收起來": ("網頁_狀態列_收起來.png", STRIP, [(1, 18, -13)]),
    "執行過程": ("網頁_全貌.png", (910, 128, 1480, 900), [(1, 420, 12), (2, 330, 148), (3, 300, 510), (4, 300, 652)]),
}

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
L_TITLE, L_SECTION, L_CONTENT = prs.slide_layouts[0], prs.slide_layouts[2], prs.slide_layouts[5]


def place(ph, x, y, w, h):
    ph.left, ph.top, ph.width, ph.height = Inches(x), Inches(y), Inches(w), Inches(h)


for lay, geo in ((L_TITLE, {0: (0.8, 1.6, 11.7, 1.4), 1: (0.8, 3.1, 11.7, 3.8)}), (L_SECTION, {0: (0.8, 2.5, 11.7, 1.2), 1: (0.8, 3.8, 11.7, 2.4)}),
                 (L_CONTENT, {0: (0.4, 0.4, 12.5, 0.7)})):
    for ph in lay.placeholders:
        if ph.placeholder_format.idx in geo:
            place(ph, *geo[ph.placeholder_format.idx])
for lay in (L_TITLE, L_SECTION):
    lay.background.fill.solid()
    lay.background.fill.fore_color.theme_color = T.TEXT_1


# ---------------------------------------------------------------- 字的寬度、折行（照 harness 系統說明）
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


# ---------------------------------------------------------------- 形狀與字（照 harness 系統說明）
def style(run, size=14, bold=False, color=T.TEXT_1):
    f = run.font
    f.size, f.bold = Pt(size), bold
    f.color.theme_color = color


def frame(shape, margin=0.1, anchor=MSO_ANCHOR.TOP):
    tf = shape.text_frame
    tf.word_wrap, tf.auto_size, tf.vertical_anchor = True, MSO_AUTO_SIZE.NONE, anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    return tf


def paras(tf, items, size=14, color=T.TEXT_1, align=PP_ALIGN.LEFT, spacing=1.05, after=0):
    """items：每一段是字串，或 [(字, {size, bold, color}) …]。"""
    first = True
    for it in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment, p.line_spacing = align, spacing
        p.space_after = Pt(after)
        for t, opt in ([(it, {})] if isinstance(it, str) else it):
            r = p.add_run()
            r.text = t
            style(r, opt.get("size", size), opt.get("bold", False), opt.get("color", color))


def rect(s, x, y, w, h, fill=None, tint=0.85, line=None, radius=0.06, lw=0.75):
    r = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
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
    shape = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)) if fill is None and line is None else \
        rect(s, x, y, w, h, fill, tint, line)
    tf = frame(shape, margin, anchor)
    paras(tf, items, size, color, align, spacing, after)
    if check:
        mu, ml = capacity(w, h, size, margin, spacing * 1.2)
        need = sum(len(wrap("".join(t for t, _ in ([(i, {})] if isinstance(i, str) else i)), mu)) for i in items)
        if need > ml:
            WARN.append(f"〈{CUR['title']}〉{name or '文字'}可能放不下：{need} 行 > {ml} 行（{str(items[0])[:40]}…）")
    return shape


def picture(s, path, x, y, w, h):
    """圖放進 (x, y, w, h) 裡、不變形、置中 → 實際的 (左, 上, 每個像素幾英吋)。"""
    pw, ph = Image.open(path).size
    k = min(w / pw, h / ph)
    ox, oy = x + (w - pw * k) / 2, y + (h - ph * k) / 2
    s.shapes.add_picture(path, Inches(ox), Inches(oy), Inches(pw * k), Inches(ph * k))
    return ox, oy, k


def pins(s, ox, oy, k, marks):
    """紅底白字的號碼（marks：[(號碼, x, y)]，圖的像素）。"""
    for no, px, py in marks:
        c = rect(s, ox + px * k - 0.16, oy + py * k - 0.16, 0.32, 0.32, RED, 0.0, radius=0.5)
        paras(frame(c, 0, MSO_ANCHOR.MIDDLE), [[(str(no), {"size": 12, "bold": True, "color": T.BACKGROUND_1})]], align=PP_ALIGN.CENTER)


def shot(s, name, x=0.35, y=1.45, w=8.45, h=5.6):
    """網頁的圖（1500×950）放進 (x, y, w, h)，照 PIN 畫號碼。"""
    path = os.path.join(HERE, name)
    size = Image.open(path).size
    assert size == SHOT, f"{name} 是 {size}，號碼的位置是照 {SHOT} 量的：換了圖要重對 PIN"
    pins(s, *picture(s, path, x, y, w, h), PIN[name])


def crop(s, key, x, y, w, h, caption=""):
    """切一塊放大（CROP[key]）：切下來的存在暫存資料夾，畫號碼；caption 寫在那一塊的右上方。"""
    name, box, marks = CROP[key]
    path = os.path.join(HERE, name)
    assert Image.open(path).size == SHOT, f"{name}：切的位置是照 {SHOT} 量的"
    part = os.path.join(TMP, key + ".png")
    Image.open(path).crop(box).save(part)
    ox, oy, k = picture(s, part, x, y, w, h)
    rect(s, ox, oy, (box[2] - box[0]) * k, (box[3] - box[1]) * k, line=T.TEXT_2, radius=0.02)
    pins(s, ox, oy, k, marks)
    if caption:
        text(s, ox + (box[2] - box[0]) * k - 3.0, oy - 0.3, 3.0, 0.26, [[(caption, {"size": 10, "bold": True, "color": T.TEXT_2})]],
             align=PP_ALIGN.RIGHT, margin=0, check=False)


def notes(s, items, x=8.95, y=1.45, w=4.05, h=5.6, size=11):
    """圖右邊的說明：[(號碼或 None, 粗體, 說明)]。"""
    rows = []
    for no, head, say in items:
        lead = [(NUM[no - 1] + " ", {"size": size + 1, "bold": True, "color": RED})] if no else []
        rows.append(lead + [(head, {"size": size, "bold": True}), ("　" + say if say else "", {"size": size - 0.5})])
    text(s, x, y, w, h, rows, size=size, fill=T.TEXT_2, tint=0.93, margin=0.12, after=5, name="說明")


def button(s, x, y, w, label, kind="secondary"):
    """畫一個網頁上的按鈕（在 PowerPoint 裡改得動）：primary 實心藍、secondary 外框、danger 紅框。"""
    fill, tint, line, color = {"primary": (PRO, 0.0, None, T.BACKGROUND_1), "secondary": (T.BACKGROUND_1, 0.0, T.TEXT_2, T.TEXT_1),
                               "danger": (T.BACKGROUND_1, 0.0, RED, RED)}[kind]
    b = rect(s, x, y, w, 0.34, fill, tint, line, radius=0.15)
    paras(frame(b, 0.02, MSO_ANCHOR.MIDDLE), [[(label, {"size": 10.5, "bold": True, "color": color})]], align=PP_ALIGN.CENTER)


# ---------------------------------------------------------------- 投影片與分節
SECTIONS, CUR = [], {"title": ""}


def section(name):
    SECTIONS.append([name, []])


def number(s):
    n = len(prs.slides._sldIdLst)
    text(s, W - 1.0, H - 0.36, 0.7, 0.28, [[(str(n), {"size": 9, "color": T.TEXT_2})]], align=PP_ALIGN.RIGHT, margin=0, check=False)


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
    number(s)
    SECTIONS[-1][1].append(s.slide_id)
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
    SECTIONS[-1][1].append(s.slide_id)
    return s


def patch(path):
    """主題的顏色與字型、PowerPoint 的分節（照 harness 系統說明）。"""
    zin = zipfile.ZipFile(path)
    items = {n: zin.read(n) for n in zin.namelist()}
    zin.close()
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for name in [n for n in items if re.match(r"ppt/theme/theme\d+\.xml$", n)]:
        root = etree.fromstring(items[name])
        cs = root.find(f".//{a}clrScheme")
        cs.set("name", "網頁使用說明")
        for key, val in THEME.items():
            el = cs.find(f"{a}{key}")
            for ch in list(el):
                el.remove(ch)
            etree.SubElement(el, f"{a}srgbClr").set("val", val)
        fs = root.find(f".//{a}fontScheme")
        fs.set("name", "網頁使用說明")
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
        sec_el.set("id", "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "網頁使用說明/" + name)).upper() + "}")
        ids_el = etree.SubElement(sec_el, f"{{{p14}}}sldIdLst")
        for sid in ids:
            etree.SubElement(ids_el, f"{{{p14}}}sldId").set("id", str(sid))
    items["ppt/presentation.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in items.items():
            z.writestr(n, b)
    os.replace(tmp, path)


TMP = tempfile.mkdtemp(prefix="webdoc_deck_")


# ================================================================ 封面
section("封面")
s = prs.slides.add_slide(L_TITLE)
CUR["title"] = "封面"
s.shapes.title.text = "網頁使用說明"
for r in s.shapes.title.text_frame.paragraphs[0].runs:
    style(r, 40, True, T.BACKGROUND_1)
body = s.placeholders[1]
body.text = ""
paras(body.text_frame, [[("調度系統 AI Agent 的網頁：怎麼問、按鈕是什麼、旁邊那些數字與頁面在說什麼", {"size": 18, "color": T.BACKGROUND_2})],
                        [("寫給第一次用的人。圖是接上模擬的調度系統、用 gemma4:26b 真的問出來的（2026-12-29）；紅色號碼對照每一張的說明", {"size": 13, "color": T.BACKGROUND_2})]],
      after=8)
SECTIONS[-1][1].append(s.slide_id)

# ================================================================ 開始
section("開始")
s = content("畫面全貌：左邊選頁、中間對話、右邊看它做了什麼", "一張看懂；後面每一張講其中一塊")
shot(s, "網頁_全貌.png")
notes(s, [(1, "左邊選單", "對話、記住的事、原始文本；背景（定期檢查、追蹤中）；設定（模型、系統參數、自動接續）"),
          (2, "對話", "你問的、AI 回的；答案下面附系統查到的原文"),
          (3, "執行過程", "系統查了什麼、AI 收到什麼、它為什麼這樣做"),
          (4, "輸入框", "附圖、記住、送出（處理中變「中止」）"),
          (5, "狀態列", "上下文用了幾 %、工作目錄、容器、ROS 2 工作區"),
          (6, "上面一排", "接續的方式（自動接續／每一步先問我）、啟用的領域、對話用的模型、深色、連線；點領域到系統參數、點模型到模型那一頁"),
          (None, "它只看、不改：", "要改調度系統的（派工、取消、改派），它會說做不到，請你到調度系統的網頁操作。")])

# ================================================================ 對話
section("對話")
s = content("問一句：答案下面附系統查到的原文", "AI 開口之前，程式先把名字、狀態查好；AI 只把查到的說成人話")
crop(s, "問一句", 0.35, 1.45, 6.2, 5.6)
notes(s, [(1, "你問的", "打字，Enter 送出；Shift+Enter 換行；注音選字時按 Enter 不會送出"),
          (2, "灰色的「查：…」", "要先去查的那一步（交給哪個領域、查什麼），細節在右邊的執行過程"),
          (3, "AI 的回答", "一兩句話"),
          (4, "系統查到的", "程式查的原文與幾點查的；AI 寫錯了，看這裡就知道"),
          (5, "讚／倒讚", "記在這一句，AI 看不到；倒讚可以寫一句哪裡不對，之後拿來改手冊"),
          (6, "照手冊答的", "寫照哪一節手冊做；不是你要的按「不是問這個」，它照技能清單重新找（剛剛查到的一起帶過去）")],
      x=6.75, w=6.25)

s = content("問到一半不要了：按「中止」", "送出之後，「送出」那個按鈕變成「中止」")
shot(s, "網頁_中止.png")
notes(s, [(1, "中止", "處理中這一顆變「中止」：按了，AI 正在寫的馬上停；技能正在跑的那一個跑完才停（不會做到一半）"),
          (2, "停好了", "系統寫一句做到哪裡（這張：還沒有做任何事）；在等你決定的也一起取消"),
          (None, "接著問：", "停好了按鈕變回「送出」（圖上就是停好之後），可以直接問下一句。")])

s = content("狀態列：上下文用了多少、在哪個目錄、對哪個容器", "2026-12-29 新的：以前收在左下角的「系統資訊」，現在在輸入框上面一直看得到；數字都是程式算的，不叫 AI")
crop(s, "平常", 0.35, 1.5, 8.45, 1.2, "平常")
crop(s, "細項", 0.35, 2.95, 8.45, 2.3, "點一下上下文：細項")
crop(s, "收起來", 0.35, 5.5, 8.45, 1.2, "收起來")
notes(s, [(1, "收起來／打開", "收起來只剩上下文一格；下次打開網頁照上次"),
          (2, "上下文", f"這段對話占模型一次讀得下的（{NUM_CTX:,} tokens）幾 %；前面有「約」是估的，下一次叫模型之後就準了"),
          (3, "兩條線", f"{SOFT:.0%}：回答完把舊的對話整理成摘要（原文存檔，問得回來）；{HARD:.0%}：叫 AI 之前一定先整理。"
                       "超過第一條變橘色、寫「回答完會整理」，超過第二條變紅色、寫「下一句先整理」，正在整理寫「整理中」"),
          (4, "工作目錄、容器、ROS 2", "工作目錄太長只留最後兩層，滑鼠移上去看全文；容器是 AI 操作過的那一個（目標容器），要換直接跟 AI 說；ROS 2 是記下來的工作區"),
          (5, "點上下文：細項", "兩條線各多少、整理用的模型、開起來到現在你打的／AI 寫的／查到的各多少、最近一次整理")], size=10.5)

# ================================================================ 背景
section("背景：不用問也會說")
s = content("請它盯著：到了叫你", "說一句「幫我盯著 S1，第二站到了跟我說」；程式照調度系統的流程卡跟著走，不用一直問")
shot(s, "網頁_盯著.png")
notes(s, [(1, "進度", "每秒更新：走到哪一步、還要多久、字的意思（「第 1 站」是要去的地方，不是車現在的位置）"),
          (2, "要等的時機", "AI 從程式列的時機挑一個問你「對嗎？」，按「對」才開始等（圖上已經按了）；「不用了」取消這一個"),
          (3, "按鈕", "「提醒我」再加一個時機、「停止追蹤」不追了"),
          (4, "左邊「追蹤中」", "在追的工作一項一行：幾站、做完幾站"),
          (None, "等的時候不叫 AI：", "開始等之後，程式照流程卡一步一步看，到了才說。"),
          (None, "說的對不到時：", "照實說，再把還沒做完的工作包列成按鈕（調度系統自己開的，例如「tb1 去充電」，也在裡面），點一個才開始追；都不是就按「都不是」。")])

s = content("到了、做完：網頁說一聲", "背景的通知一則一則放進對話，附你當時的原話；是程式寫的，不叫 AI")
shot(s, "網頁_通知.png")
notes(s, [(1, "到站", "你等的那一站到了；後面附你當時的原話"),
          (2, "做完", "整件工作做完：花了多久、每一站各多久、車停在哪"),
          (3, "左邊「追蹤中」", "做完的那一項跟著收掉"),
          (None, "沒等到：", "工作結束了、你等的那一步還沒到，也說一次「沒等到」，寫停在哪；你自己取消、停止追蹤的不說。"),
          (None, "定期檢查：", "另外一支，看調度系統自己的「要人處理的」，有新的、解除的才說（後面〈定期檢查〉）。")])

s = content("定期檢查：調度系統要人處理的，有新的才說", "左邊「定期檢查」的開關打開才在對話裡說（出廠關）；關著照樣看，這一頁看得到")
shot(s, "網頁_定期檢查.png")
notes(s, [(1, "開關", "打開時不補發之前的，只說一次關著的時候有幾件"),
          (2, "看什麼", "調度系統自己算好的「要人處理的」（它的網頁總覽也照這個列）、多久看一次、最後一次；只是告知的（例：移位避讓中）不說"),
          (3, "現在看", "不等下一次，馬上看一次（對話框打 /check now <名字> 也一樣）"),
          (4, "新增一項", "用點的加：某個東西的現況（例：某台車電量低於 30）、太久沒動（例：工作包停在同一步超過 10 分鐘）、記了某一種事件（例：某台車有警告）；按鈕照系統現在的名單與讀法檔列，不叫 AI；加好的一項一張卡片，可以關、改、移除"),
          (None, "對話裡怎麼說：", "多了一件寫「多了」（哪一種狀況、等級、車、工作包）；不在清單上了寫「解除」，附上列了多久。每 5 秒看一次，說的時間可能晚幾秒"),
          (None, "最近的變化：", "有變化時列在卡片下面，新的在上面；開關關著時的也記"),
          (None, "內建的寫在哪：", "讀法檔的 checks 一節（人改，「原始文本」看得到），不在這一頁改"),
          (None, "用說的也能加：", "在對話裡說「某台車電量低於 90 叫我」，程式列出對到的那一項，你按「對」才加；/check add 也是同一組按鈕")], size=10)

# ================================================================ 記住
section("記住")
s = content("請它記住：寫好一段話按「記住」，你按「存」才存", "對話裡說「記住…」不會記；一定要按輸入框旁邊的「記住」")
shot(s, "網頁_記住_卡片.png")
notes(s, [(1, "寫好再按", "輸入框寫要記的事（例：S1 是急件），按「記住」"),
          (2, "卡片", "另外叫一次 AI 看這段對話從頭到尾，整理成一句；沒指著對話就照你寫的存；也寫怎麼來的、說到哪些東西"),
          (3, "存／取消", "按「存」才存；跟以前存的有關的會列出來，勾了才取代"),
          (None, "之後：", "問到同一件事（例：S1），答案下面附「你請我記住的」。")])

s = content("「記住的事」那一頁：存了什麼、拿掉", "左邊選單的「記住的事」")
shot(s, "網頁_記住的事.png")
notes(s, [(1, "一件一張", "要記的事、什麼時候存的、說到哪些東西"),
          (2, "拿掉", "不要了就按「拿掉」"),
          (None, "被取代的：", "標出來，之後不附在答案下面、不給 AI 看。")])

# ================================================================ 看它做了什麼
section("看它做了什麼")
s = content("執行過程（右邊）：系統查了什麼、AI 收到什麼", "答案不對的時候先看這裡：是查錯了，還是說錯了")
crop(s, "執行過程", 0.35, 1.45, 6.2, 5.6)
notes(s, [(1, "進度", "程式寫的：交給哪個領域、用了哪個技能、第幾步；找檔案、讀程式的技能會多幾行「照骨架一步一步跑」與每一步在做什麼（括號裡是用的工具）——那是技能照說明書一步一步跑的紀錄"),
          (2, "查到的 #編號", "技能跑完的結果；「打開全文 #編號」看整份"),
          (3, "AI 收到的", "給 AI 的是全部，還是整理過的（約多少 tokens）"),
          (4, "AI 的想法、系統", "AI 為什麼這樣做；系統是程式說的話"),
          (None, "放大：", "右上角的「放大」把右邊放寬，看原文比較清楚。")], x=6.75, w=6.25)

s = content("原始文本：AI 與程式讀的每一份文件", "手冊、知識拓樸、技能清單與說明、給 AI 的字，照模組分；想知道它為什麼這樣答，看這裡寫了什麼")
shot(s, "網頁_原始文本.png")
notes(s, [(1, "清單", "照模組分：主 session（對話手冊、對話知識拓樸、領域的清單、技能清單）、每個領域（調度系統：流程卡、手冊、知識拓樸、技能清單、字典、讀法檔；找檔案的：技能清單與每一支的說明）、給 AI 的字"),
          (2, "全文", "點一份看全文、最後改的時間"),
          (None, "只能看：", "要改用 VS Code 打開那個檔案；改了手冊，下一句就照新的。")])

# ================================================================ 設定
section("設定")
s = content("模型：AI 用哪個模型、一次讀多少", "左邊選單的「模型」；列的是這台的 Ollama 有的模型")
shot(s, "網頁_模型.png")
notes(s, [(1, "用哪個模型", "對話用的（上面一排那一顆也看得到）、查資料、判句型、整理、看圖各用哪個；對話用的與「先想再答」換了馬上生效，其他的重新啟動才用新的"),
          (2, "一次讀多少", "這段對話最多放多少 tokens；狀態列的 % 就是照這個算"),
          (3, "儲存變更", "改了按這裡才存"),
          (None, "每一項：", "點「說明」看它做什麼。")])

s = content("系統參數：開哪些領域、各種開關", "左邊選單的「系統參數」；改過的才存，可以一鍵恢復預設")
shot(s, "網頁_系統參數.png")
notes(s, [(1, "這台主機", "換一台電腦先按「檢查」（下一張）"),
          (2, "啟用的領域", "按鈕決定開哪些（「主 session 自己做」＝找檔案、看資料夾、跑這台的指令）；預設只開調度系統；存了馬上生效；問到關著的，程式直接回「沒有啟用」，不查、也不叫 AI"),
          (3, "連線", "調度系統的網頁、地圖的資料夾、事件資料庫、Ollama 在哪；帳號密碼不放這裡"),
          (4, "儲存變更", "只存你改過的；有些要重新啟動才生效：存了之後上面會說，按「重新啟動」"),
          (None, "改過的：", "標「已改」，按一下填回出廠值。左邊的開關：自動接續（查到的結果自動接著用；關著每一步先問你）、定期檢查。")])

s = content("這台主機：換一台電腦先按「檢查」", "系統參數最上面；跟命令列的 web_console.py --check 是同一份")
shot(s, "網頁_這台主機.png")
notes(s, [(1, "檢查", "每一樣好了沒：Python、套件、模型、調度系統的網頁、地圖、事件資料庫、docker、紀錄的資料夾"),
          (2, "總結", "幾項、幾項好了、幾點查的；前面是一條橫線的是選用的（用到那一樣才要）"),
          (3, "沒好的", "寫現在是什麼、怎麼修（這張：語音轉文字的套件沒裝，選用的）")])

# ================================================================ 特別的情況
section("特別的情況")
s = content("沒有模型時：網頁照樣能用", "叫不到 AI（模型沒開、連不到）時，上面一條紅的；模型回來了自己收起來")
shot(s, "網頁_沒有模型.png", 0.35, 1.45, 6.2, 3.95)
shot(s, "網頁_斜線選單.png", 6.75, 1.45, 6.2, 3.95)
text(s, 0.35, 5.55, 12.6, 1.5,
     [[("① 紅條", {"size": 11, "bold": True}), ("　寫連不到哪裡（網頁每 5 秒問一次）。", {"size": 11})],
      [("② 打「/」", {"size": 11, "bold": True}), ("　列出指令與可以直接叫的技能（例：/track <工作包的名字>），程式直接做、不經過 AI。", {"size": 11})],
      [("按鈕、回「對嗎？」照常；", {"size": 11, "bold": True}), ("打一般的一句話，程式照樣先查名字，照手冊列出能用的「/」指令當按鈕。", {"size": 11})]],
     size=11, fill=T.TEXT_2, tint=0.93, margin=0.12, after=4, name="說明")

s = content("會改東西的先問你：「同意執行」才做", "預設只開調度系統（只看不改），不會出現；開了別的領域（檔案、容器）才會看到")
shot(s, "網頁_先問你.png")
notes(s, [(1, "紅色那一則", "要做什麼、改哪裡（這張是自己打「/」叫寫檔案的技能，一樣先問）"),
          (2, "同意執行／拒絕", "按「同意執行」才做；「拒絕」不做"),
          (None, "調度系統：", "要改調度系統的（派工、取消、改派），它直接說做不到，請你到調度系統的網頁操作。")])

s = content("其他會出現的按鈕：程式列好選項，你點一個", "AI 不自己猜：程式能列出來的選項都做成按鈕，點了跟自己打那一句一樣")
rows = [("對到好幾個工作包", [("S1 …", "secondary"), ("S2 …", "secondary"), ("都不是", "secondary")], "點一個開始追"),
        ("提醒的時機", [("對", "primary"), ("不用了", "secondary")], "程式照流程卡列的，按「對」才開始等"),
        ("AI 要先跟你確認（橘色）", [("是", "secondary"), ("否", "secondary"), ("取消這個問題", "secondary")], "也可以直接在輸入框打是或否"),
        ("自動接續關著時", [("給 AI 用", "primary"), ("不要用", "secondary"), ("停在這裡", "danger")], "查到一筆結果，先問你要不要給 AI 用"),
        ("附圖", [("框選畫面", "secondary"), ("選擇檔案", "secondary")], "送出時一起看圖")]
for k, (head, btns, say) in enumerate(rows):
    y = 1.6 + k * 0.98
    rect(s, 0.4, y, 12.5, 0.74, T.TEXT_2, 0.95)
    text(s, 0.55, y, 3.2, 0.74, [[(head, {"size": 12, "bold": True})]], margin=0.02, anchor=MSO_ANCHOR.MIDDLE, check=False)
    bx = 3.9
    for label, kind in btns:
        bw = 0.3 + 0.085 * sum(units(c) for c in label)        # 10.5 號字：中文一個字約 0.15 英吋
        button(s, bx, y + 0.2, bw, label, kind)
        bx += bw + 0.15
    assert bx < 8.5, f"〈{head}〉的按鈕太寬，會壓到右邊的說明"
    text(s, 8.6, y, 4.2, 0.74, [[(say, {"size": 11, "color": T.TEXT_2})]], margin=0.02, anchor=MSO_ANCHOR.MIDDLE, name="說明")

# ================================================================ 小抄
section("小抄")
s = content("小抄：想做什麼 → 怎麼做", "")
cheat = [("問現在的狀況", "直接打字問（例：每台車在哪？S1 到哪了？）"),
         ("盯著一件工作", "「幫我盯著 S1，到了跟我說」→ 按「對」"),
         ("記一件事", "輸入框寫好 → 按「記住」→ 看卡片 → 按「存」"),
         ("答非所問", "按「不是問這個」，或按倒讚、寫一句哪裡不對"),
         ("看它看了什麼", "右邊執行過程、「打開全文」、左邊「原始文本」"),
         ("對話快滿了沒", "輸入框上面的上下文 %（過了線它自己整理）"),
         ("沒有模型", "打「/」用指令；按鈕照常"),
         ("換模型、開關領域", "左邊「模型」「系統參數」"),
         ("要改調度系統", "到調度系統自己的網頁操作（這裡只看不改）")]
for k, (want, how) in enumerate(cheat):
    y = 1.35 + k * 0.62
    text(s, 0.6, y, 3.4, 0.52, [[(want, {"size": 14, "bold": True, "color": PRO})]], fill=PRO, tint=0.88, anchor=MSO_ANCHOR.MIDDLE, check=False)
    text(s, 4.2, y, 8.5, 0.52, [[(how, {"size": 14})]], anchor=MSO_ANCHOR.MIDDLE, name="怎麼做")

prs.save(OUT)
patch(OUT)
for f in os.listdir(TMP):
    os.remove(os.path.join(TMP, f))
os.rmdir(TMP)
print(OUT, len(prs.slides._sldIdLst), "張")
for w_ in WARN:
    print("WARN", w_)
