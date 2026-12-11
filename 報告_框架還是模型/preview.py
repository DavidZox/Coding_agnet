"""把 pptx 畫成圖片、列出可能超出框的字（約略：自己畫方塊、字、表、長條圖，不是 PowerPoint 的畫法）。

    ~/report_venv/bin/python preview.py 框架還是模型.pptx <圖的資料夾>

這台沒有 PowerPoint、LibreOffice，用來檢查版面：字有沒有超出框、東西有沒有疊在一起或超出投影片。
中文字用 Noto Sans CJK TC 量寬度（跟微軟正黑體的中文字一樣寬，英數字略有差別，所以留一點餘裕）。
"""
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.dml import MSO_FILL
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn

PX = 120                                         # 每英吋幾個像素
FONTS = {False: "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", True: "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"}
TC = 3                                           # ttc 裡繁體中文的那一套
LINE = 1.25                                      # 行高＝字級 × 這個（PowerPoint 的單行間距約略）
TOKEN = re.compile(r"[A-Za-z0-9_.:/%+\-–→#@()（）]+|\s+|.", re.S)   # 英數字連在一起不拆，中文一個字一段
_cache = {}


def font(pt, bold):
    key = (max(6, round(pt * PX / 72)), bool(bold))
    if key not in _cache:
        _cache[key] = ImageFont.truetype(FONTS[key[1]], key[0], index=TC)
    return _cache[key]


def px(emu):
    return emu / 914400 * PX


def hexcolor(c, default="000000"):
    try:
        return "#" + str(c.rgb)
    except (AttributeError, TypeError):
        return "#" + default


def _runs(p, default_pt=18):
    out = []
    for r in p.runs:
        pt = r.font.size.pt if r.font.size else default_pt
        out.append((r.text, font(pt, r.font.bold), hexcolor(r.font.color), pt))
    return out


def layout(tf, width):
    """文字框 → [(對齊, 縮排, 有沒有項目符號, [(一行的片段 [(字, 字型, 顏色)], 行高)], 段後)]。"""
    paras, wide = [], []
    for p in tf.paragraphs:
        ppr = p._p.pPr
        bullet = ppr is not None and ppr.find(qn("a:buChar")) is not None
        indent = 0.22 * PX if bullet else 0
        runs = _runs(p)
        size = max([r[3] for r in runs] or [18])
        spacing = p.line_spacing if isinstance(p.line_spacing, float) else 1.0
        lh = size * PX / 72 * LINE * spacing
        lines, cur, cur_w = [], [], 0.0
        for s, fnt, color, _ in runs:
            for tok in TOKEN.findall(s):
                w = fnt.getlength(tok)
                if w > width - indent + 2 and not tok.isspace():
                    wide.append(tok)
                if cur and cur_w + w > width - indent and not tok.isspace():
                    lines.append(cur)
                    cur, cur_w = [], 0.0
                if not cur and tok.isspace():
                    continue
                cur.append((tok, fnt, color))
                cur_w += w
        lines.append(cur)
        after = p.space_after.pt * PX / 72 if p.space_after is not None else 0
        paras.append((p.alignment, indent, bullet, [(ln, lh) for ln in lines], after))
    return paras, wide


def text_height(paras):
    return sum(sum(lh for _, lh in lines) + after for _, _, _, lines, after in paras) - (paras[-1][4] if paras else 0)


def draw_text(d, tf, x, y, w, h, where, problems):
    ml, mr, mt, mb = (px(v) for v in (tf.margin_left, tf.margin_right, tf.margin_top, tf.margin_bottom))
    paras, wide = layout(tf, w - ml - mr)
    if wide:
        problems.append(f"{where}：有字比框還寬（{'、'.join(wide)[:40]}）")
    need = text_height(paras) + mt + mb
    if need > h + 3:
        first = "".join(r.text for p in tf.paragraphs for r in p.runs)[:24]
        problems.append(f"{where}：字放不下（要 {need / PX:.2f} 吋、框 {h / PX:.2f} 吋）「{first}…」")
    anchor = tf.vertical_anchor
    top = y + mt
    if anchor == MSO_ANCHOR.MIDDLE:
        top = y + (h - text_height(paras)) / 2
    elif anchor == MSO_ANCHOR.BOTTOM:
        top = y + h - mb - text_height(paras)
    cy = top
    for align, indent, bullet, lines, after in paras:
        for k, (ln, lh) in enumerate(lines):
            lw = sum(f.getlength(t) for t, f, _ in ln)
            left = x + ml + indent
            if align == PP_ALIGN.CENTER:
                left = x + ml + (w - ml - mr - lw) / 2
            elif align == PP_ALIGN.RIGHT:
                left = x + w - mr - lw
            if bullet and k == 0 and ln:
                d.text((x + ml, cy + (lh - ln[0][1].size * 1.2) / 2), "•", font=ln[0][1], fill=ln[0][2])
            cx = left
            for t, f, color in ln:
                d.text((cx, cy + (lh - f.size * 1.2) / 2), t, font=f, fill=color)
                cx += f.getlength(t)
            cy += lh
        cy += after


def fill_of(shape_fill):
    try:
        return hexcolor(shape_fill.fore_color) if shape_fill.type == MSO_FILL.SOLID else None
    except (AttributeError, TypeError, ValueError):
        return None


def draw_chart(d, chart, x, y, w, h):
    plot = chart.plots[0]
    cats = list(plot.categories)
    vals = list(plot.series[0].values)
    top = chart.value_axis.maximum_scale or max(vals) or 1
    base = y + h - 0.45 * PX
    area_h = base - y - 0.5 * PX
    slot = w / max(1, len(cats))
    for i, (c, v) in enumerate(zip(cats, vals)):
        color = fill_of(plot.series[0].points[i].format.fill) or "#999999"
        bw = slot * 0.6
        bx = x + i * slot + (slot - bw) / 2
        bh = area_h * (v or 0) / top
        d.rectangle([bx, base - bh, bx + bw, base], fill=color)
        f = font(16, True)
        d.text((bx + bw / 2 - f.getlength(f"{v:g}/15") / 2, base - bh - 30), f"{v:g}/15", font=f, fill="#0b0b0b")
        f2 = font(13, False)
        d.text((x + i * slot + slot / 2 - f2.getlength(str(c)) / 2, base + 8), str(c), font=f2, fill="#52514e")
    d.line([x, base, x + w, base], fill="#c3c2b7", width=2)


def draw_table(d, shape, x, y, where, problems):
    tbl = shape.table
    cy = y
    for i, row in enumerate(tbl.rows):
        rh = px(row.height)
        cx = x
        for j, col in enumerate(tbl.columns):
            cw = px(col.width)
            cell = tbl.cell(i, j)
            d.rectangle([cx, cy, cx + cw, cy + rh], fill=fill_of(cell.fill) or "#ffffff", outline="#e1e0d9")
            draw_text(d, cell.text_frame, cx, cy, cw, rh, f"{where} 表格 ({i},{j})", problems)
            cx += cw
        cy += rh


def render(prs, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    sw, sh = px(prs.slide_width), px(prs.slide_height)
    problems = []
    for n, slide in enumerate(prs.slides, 1):
        bg = "#ffffff"
        bg_el = slide._element.cSld.bg
        if bg_el is not None:
            bg = fill_of(slide.background.fill) or bg
        img = Image.new("RGB", (round(sw), round(sh)), bg)
        d = ImageDraw.Draw(img)
        for shape in slide.shapes:
            where = f"第 {n} 頁「{shape.name}」"
            if shape.shape_type == MSO_SHAPE_TYPE.LINE or shape.__class__.__name__ == "Connector":
                x1, y1, x2, y2 = px(shape.begin_x), px(shape.begin_y), px(shape.end_x), px(shape.end_y)
                d.line([x1, y1, x2, y2], fill="#898781", width=3)
                d.polygon([(x2, y2), (x2 - 8, y2 - 14), (x2 + 8, y2 - 14)] if y2 > y1 else [(x2, y2), (x2 - 14, y2 - 8), (x2 - 14, y2 + 8)],
                          fill="#898781")
                continue
            x, y, w, h = px(shape.left), px(shape.top), px(shape.width), px(shape.height)
            if x < -1 or y < -1 or x + w > sw + 1 or y + h > sh + 1:
                problems.append(f"{where}：超出投影片")
            if shape.has_chart:
                draw_chart(d, shape.chart, x, y, w, h)
                continue
            if shape.has_table:
                draw_table(d, shape, x, y, where, problems)
                continue
            if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
                color = fill_of(shape.fill)
                line = None
                try:
                    line = hexcolor(shape.line.color) if shape.line.fill.type == MSO_FILL.SOLID else None
                except (AttributeError, TypeError, ValueError):
                    pass
                kind = shape.auto_shape_type
                if kind == MSO_SHAPE.OVAL:
                    d.ellipse([x, y, x + w, y + h], fill=color, outline=line)
                elif kind == MSO_SHAPE.ROUNDED_RECTANGLE:
                    d.rounded_rectangle([x, y, x + w, y + h], radius=min(w, h) * 0.06 * 2, fill=color, outline=line, width=2 if line else 0)
                else:
                    d.rectangle([x, y, x + w, y + h], fill=color, outline=line)
            if shape.has_text_frame and shape.text_frame.text.strip():
                draw_text(d, shape.text_frame, x, y, w, h, where, problems)
        path = os.path.join(out_dir, f"slide-{n:02d}.png")
        img.save(path)
        print(path)
    return problems


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    problems = render(Presentation(sys.argv[1]), sys.argv[2])
    print("\n".join(problems) if problems else "沒有看到超出框的字或超出投影片的東西")


if __name__ == "__main__":
    main()
