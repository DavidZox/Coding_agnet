"""視覺模態簡報（docs/視覺模態簡報.pptx）的「業界對照：看圖與聽」那一張：照 refs.py 的 COMPARE「vision」做、放在〈接下來〉前面。
那份簡報沒有產生的程式（手做的），這裡只管這一張：再跑一次是換掉舊的那一張（找名字是 peer_vision_table 的表），其他張不動。
表的樣子照簡報附錄那一張（表頭深底白字、細灰線）；左邊我們、中間業界怎麼做（下面一行是出處，名字點了連到網址）、右邊一樣嗎。
用法：~/tools/pptx_venv/bin/python docs/參考資料/vision_slide.py（要 python-pptx）；改了 refs.py 的「vision」就重跑，再打開看一次版面。"""
import copy
import math
import os
import runpy

from lxml import etree
from pptx import Presentation
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.join(HERE, "..", "視覺模態簡報.pptx")
TABLE = "peer_vision_table"
COLW = [3.3, 6.2, 2.63]      # 我們｜業界怎麼做｜一樣嗎（吋；加起來是內容的寬 12.13）
LEFT, TOP = 0.6, 1.5
SIZES = (11, 10.5, 10)       # 表的字：放得下就用大的；出處那一行小 2 級
FOOT_Y = 6.55                # 下面那一行說明的位置（吋）；表要在它上面結束
LINE = "D5DCE3"
TITLE = "看圖跟業界不一樣，聽一樣先轉文字"
FOOT = "每一份說了什麼、我們哪裡用到、要注意的：docs/參考資料/README.md；照授權可以轉載的論文原文在 docs/參考資料/原文/。"
NOTES = ("這一張把視覺的做法跟業界比。看圖跟業界不一樣：業界多半用會指座標的模型（Molmo 2、PaliGemma 2、Moondream）或專門的偵測模型"
         "（YOLO、RF-DETR、NVIDIA 給倉庫與機器人相機的模型）；我們只用本機 Ollama 跑得動的通用 Gemma 4，程式切格子、放大、把框換回原圖。"
         "Gemma 4 自己也能回框，我們多的是切格子放大，小字與編號比看整張準。圖補白成正方形是我們量出來定的，文件沒寫。"
         "之後要數人、看車號，可能要專門的偵測模型，用之前先看授權（YOLO11 是 AGPL）。"
         "聽跟業界一樣先轉成文字；Gemma 3n 起能直接聽，但要用 Hugging Face 那一類跑法，Ollama 還不行。"
         "出處的名字點了連到網址；完整的清單與每一份的摘要在 docs/參考資料/README.md（摘要照查的那天讀到的寫，細節以原文為準）。")


def units(text):
    """一行要佔幾個中文字寬（照轉出來的量：英數與空白約 0.62 個，中英文交界多 0.25 個）。"""
    wide = [ord(ch) >= 0x2E80 for ch in text]
    return sum(1 if w else 0.62 for w in wide) + 0.25 * sum(a != b for a, b in zip(wide, wide[1:]))


def lines(text, width, size):
    per = (width * 72 - 14.4) / size * 0.93   # 儲存格左右各留 0.1 吋；照詞換行會空一點
    return max(1, math.ceil(units(text) / per))


def row_height(texts, size):
    """一列的高（吋）：每一格 [(字, 字級), …] 疊起來的行數取最高的那一格。"""
    return max(sum(lines(t, COLW[k], z) * z for t, z in cell) for k, cell in enumerate(texts)) * 1.3 / 72 + 0.16


def style_cell(cell, head):
    """儲存格的線與底照附錄那一張：四邊細灰線；表頭深底（tx2）。"""
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in list(tc_pr):
        tc_pr.remove(child)
    tc_pr.set("marL", "91440")
    tc_pr.set("marR", "91440")
    tc_pr.set("marT", "45720")
    tc_pr.set("marB", "45720")
    tc_pr.set("anchor", "ctr" if head else "t")
    for side in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        ln = etree.SubElement(tc_pr, qn(side), w="9525")
        fill = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val=LINE)
    if head:
        fill = etree.SubElement(tc_pr, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:schemeClr"), val="tx2")


def put(tf, paras):
    """paras：[[(字, {"size", "bold", "color", "link"}), …], …]，一項一段（size 一定要給；tf：儲存格或文字框的 text_frame）。"""
    for k, runs in enumerate(paras):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        for text, o in runs:
            r = p.add_run()
            r.text = text
            r.font.size = Pt(o["size"])
            r.font.bold = o.get("bold", False)
            r.font.color.theme_color = o.get("color", MSO_THEME_COLOR.TEXT_1)
            if o.get("link"):
                r.hyperlink.address = o["link"]


def drop_old(prs):
    """再跑一次：拿掉上一次做的那一張。"""
    ids = prs.slides._sldIdLst
    for el, s in zip(list(ids), list(prs.slides)):
        if any(sh.name == TABLE for sh in s.shapes):
            prs.part.drop_rel(el.get(qn("r:id")))
            ids.remove(el)
    # 剩下的照順序重新編檔名（slide1.xml…）：新的一張用「張數＋1」當檔名，不重編會跟後面那一張撞名（附錄被蓋掉）
    prs.part.rename_slide_parts([el.get(qn("r:id")) for el in ids])


def main():
    data = runpy.run_path(os.path.join(HERE, "refs.py"))
    c = next(c for c in data["COMPARE"] if c["key"] == "vision")
    refs = {r["id"]: r for r in data["REFS"]}
    prs = Presentation(DECK)
    drop_old(prs)
    layout = next(lay for lay in prs.slide_layouts if lay.name == "CONTENT")
    closing = next(k for k, s in enumerate(prs.slides) if s.slide_layout.name == "CLOSING")
    number = next(sh for sh in prs.slides[closing - 1].shapes if sh.name.startswith("Slide Number"))
    s = prs.slides.add_slide(layout)
    s.placeholders[100].text_frame.text = "業界對照"
    s.placeholders[101].text_frame.text = TITLE

    for size in SIZES:                      # 放得下（表在說明那一行上面結束）就用這個字級
        heights = [0.36] + [row_height([[(row["ours"], size)],
                                        [(row["peer"], size), ("出處：" + "、".join(refs[x]["short"] for x in row["refs"]), size - 2)],
                                        [(row["same"], size)]], size) for row in c["rows"]]
        if TOP + sum(heights) <= FOOT_Y - 0.1:
            break
    else:
        raise SystemExit(f"[ERROR] 表太長（{SIZES[-1]} 級字估到 {TOP + sum(heights):.2f} 吋），下面的說明放不下：縮短 refs.py「vision」的字或改 COLW")
    body = []
    for row in c["rows"]:
        src = [("出處：", {"size": size - 2, "color": MSO_THEME_COLOR.ACCENT_5})]
        for k, x in enumerate(row["refs"]):
            src += [("、" if k else "", {"size": size - 2, "color": MSO_THEME_COLOR.ACCENT_5}),
                    (refs[x]["short"], {"size": size - 2, "color": MSO_THEME_COLOR.ACCENT_1, "link": refs[x]["url"]})]
        body.append([[[(row["ours"], {"size": size})]], [[(row["peer"], {"size": size})], src], [[(row["same"], {"size": size})]]])
    frame = s.shapes.add_table(len(body) + 1, 3, Inches(LEFT), Inches(TOP), Inches(sum(COLW)), Inches(sum(heights)))
    frame.name = TABLE
    tbl = frame.table
    tbl_pr = tbl._tbl.tblPr
    for name in list(tbl_pr.attrib):
        del tbl_pr.attrib[name]
    for child in list(tbl_pr):
        tbl_pr.remove(child)
    for k, w in enumerate(COLW):
        tbl.columns[k].width = Inches(w)
    for i, h in enumerate(heights):
        tbl.rows[i].height = Inches(h)
    head = [[[(t, {"bold": True, "size": size, "color": MSO_THEME_COLOR.BACKGROUND_1})]] for t in ("我們", "業界怎麼做（下面是出處，點了連到網址）", "一樣嗎")]
    for i, cells in enumerate([head] + body):
        for k, paras in enumerate(cells):
            style_cell(tbl.cell(i, k), i == 0)
            put(tbl.cell(i, k).text_frame, paras)

    box = s.shapes.add_textbox(Inches(LEFT), Inches(FOOT_Y), Inches(sum(COLW)), Inches(0.4))
    box.name = "peer_vision_note"
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    put(tf, [[(FOOT, {"size": 11, "color": MSO_THEME_COLOR.ACCENT_5})]])

    num = copy.deepcopy(number._element)
    num.find(".//" + qn("p:cNvPr")).set("id", str(max(int(e.get("id")) for e in s.shapes._spTree.iter(qn("p:cNvPr"))) + 1))
    s.shapes._spTree.append(num)
    s.notes_slide.notes_text_frame.text = NOTES

    ids = prs.slides._sldIdLst
    el = ids[-1]
    ids.remove(el)
    ids.insert(closing, el)
    for k, sl in enumerate(prs.slides, 1):             # 投影片編號是欄位，打開時會重算；存的字也照新的順序寫
        for t in sl.shapes._spTree.iter(qn("a:fld")):
            if t.get("type") == "slidenum":
                t.find(qn("a:t")).text = str(k)
    prs.save(DECK)
    print(f"[PASS] 第 {closing + 1} 張「業界對照：{c['title']}」：{len(body)} 列、{size} 級字，表估到 {TOP + sum(heights):.2f} 吋；簡報一共 {len(prs.slides)} 張")


if __name__ == "__main__":
    main()
