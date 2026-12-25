"""評測用：在記憶體裡做一個小的 xlsx（不用另外裝寫 Excel 的套件），給讀 Excel 的程式（agent_core/common/xlsx.py：字典的產生程式、推來的事件表）測試用。
共用字串寫成分兩段的格式化字、再加一段注音（讀的時候注音不算），其他的字寫成行內字串；跳過的格（None）不寫、數字寫成數值；欄數不限（AA、AB…）。"""
import io
import zipfile

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _col(c):
    """第幾欄（從 0 起算）→ 「A」「Z」「AA」。"""
    name, c = "", c + 1
    while c:
        c, rest = divmod(c - 1, 26)
        name = chr(65 + rest) + name
    return name


def make(sheets, shared=()):
    """{表名: [[格]]} → 檔案物件（BytesIO，從頭讀起）；shared 裡的字寫成共用字串。"""
    shared, buf = list(shared), io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>' + "".join(
            f'<sheet name="{_esc(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                             for i in range(1, len(sheets) + 1)) + "</Relationships>")
        for i, rows in enumerate(sheets.values(), 1):
            xml = []
            for r, cells in enumerate(rows, 1):
                cs = []
                for c, v in enumerate(cells):
                    ref = f"{_col(c)}{r}"
                    if isinstance(v, (int, float)):
                        cs.append(f'<c r="{ref}"><v>{v}</v></c>')
                    elif v in shared:
                        cs.append(f'<c r="{ref}" t="s"><v>{shared.index(v)}</v></c>')
                    elif v is not None:
                        cs.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{_esc(v)}</t></is></c>')
                xml.append(f'<row r="{r}">{"".join(cs)}</row>')
            z.writestr(f"xl/worksheets/sheet{i}.xml", f'<worksheet xmlns="{MAIN}"><sheetData>{"".join(xml)}</sheetData></worksheet>')
        if shared:
            z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}">' + "".join(
                f'<si><r><t>{_esc(s[:1])}</t></r><r><t xml:space="preserve">{_esc(s[1:])}</t></r><rPh sb="0" eb="1"><t>ㄔ</t></rPh></si>'
                for s in shared) + "</sst>")
    buf.seek(0)
    return buf
