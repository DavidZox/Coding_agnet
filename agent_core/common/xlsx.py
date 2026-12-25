"""讀 Excel（.xlsx）：只用標準函式庫（zipfile＋ElementTree）——harness 的環境沒有讀 Excel 的套件，也不為了它多裝一個。
人改的內容裡有 Excel 的：推來的事件表（skills_system/<領域>/PUSHED.xlsx，agent_core/retrieval/pushtable.py）；從調度系統的參考表產生字典
（docs/調度系統文件/make_dictionary.py）也用這一支。只讀每一格存的字（數字照存的寫法，有公式的讀存下來的結果），不讀格式、顏色與資料驗證。"""
import re
import xml.etree.ElementTree as ET
import zipfile


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _text(node):
    """行內字串（<is>）或共用字串（<si>）的字：整段 <t>，或格式化的字分好幾段 <r><t>（注音 <rPh> 不算）。"""
    out = []
    for child in node:
        name = _local(child.tag)
        if name == "t":
            out.append(child.text or "")
        elif name == "r":
            out += [t.text or "" for t in child if _local(t.tag) == "t"]
    return "".join(out)


def _column(ref):
    """「AB12」→ 27（從 0 起算）。"""
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def read(src):
    """xlsx（路徑或檔案物件）→ {表名: [[每一格的字]]}：列與欄照表上的位置，空的列是 []、中間空的格是 ""。
    不是 xlsx、壞了、少了該有的那幾份 → ValueError（說是哪一種）。"""
    try:
        with zipfile.ZipFile(src) as z:
            shared = []
            if "xl/sharedStrings.xml" in z.namelist():
                shared = [_text(si) for si in ET.fromstring(z.read("xl/sharedStrings.xml")) if _local(si.tag) == "si"]
            rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
            book = {}
            for sheet in ET.fromstring(z.read("xl/workbook.xml")).iter():
                if _local(sheet.tag) != "sheet":
                    continue
                target = rels[next(v for k, v in sheet.attrib.items() if _local(k) == "id")]
                rows = []
                for row in ET.fromstring(z.read(target.lstrip("/") if target.startswith("/") else "xl/" + target)).iter():
                    if _local(row.tag) != "row":
                        continue
                    r = int(row.get("r", len(rows) + 1)) - 1
                    rows += [[] for _ in range(r + 1 - len(rows))]
                    cells = rows[r]
                    for c in row:
                        if _local(c.tag) != "c":
                            continue
                        col = _column(c.get("r")) if c.get("r") else len(cells)
                        cells += [""] * (col + 1 - len(cells))
                        if c.get("t") == "inlineStr":
                            cells[col] = "".join(_text(x) for x in c if _local(x.tag) == "is")
                        else:
                            v = next((x.text or "" for x in c if _local(x.tag) == "v"), "")
                            cells[col] = shared[int(v)] if c.get("t") == "s" and v else v
                book[sheet.get("name")] = rows
    except (zipfile.BadZipFile, KeyError, StopIteration, ET.ParseError, IndexError, ValueError) as e:
        raise ValueError(f"不是讀得了的 xlsx（{type(e).__name__}）") from e
    return book
