#!/usr/bin/env python3
"""調度系統的事件字典：從參考表（同一個資料夾的 system_reference.xlsx）與拓譜欄位表（fields.json）產生 skills_system/maps/rmf_dispatch_dictionary.json。

參考表是調度系統（fih_rmf_system）docs/manual 照自己的資料檔產生的，公司內部的文件、只留在本機；字典是程式與 AI 要用的那一部分，進版控：
- 收：事件（代碼 → 哪一個部分、等級、說明、什麼時候記、欄位、使用中）、工作包狀態、錯誤代碼、HTTP 路由、系統參數，
  與〈怎麼讀〉裡讀這幾張用的說明（NOTES）。
- 不收：webhook、MQTT、ROS 2、部署設定、憑證那幾張，與「給維護的人」那一欄（規格編號、程式的位置）。
- 擋：收的每一格先查，有 IP（127.0.0.1 以外）、網址（主機不是 <主機> 這種代稱、127.0.0.1、localhost）、email、密碼與 token 的值，
  就不產生，印出在哪一張哪一格、是哪一種（不印那個值）。表頭多了沒列的欄也不產生（要不要收由人決定）。
- 筆數照〈怎麼讀〉的「數量」核對。
- 拓譜欄位（topology）：導航拓樸（拓譜圖的點、路段、區域）每一個欄位的中文名稱、型別、值的說法、指到哪一種物件、什麼物件才有、說明，
  從調度系統的拓譜欄位表（fih_rmf_system 的 docs/design/resource_monitor/BadeMap1020/rm_requirements/fields.json，資源監控器需求的設計文件）收；
  鍵是「幾何:欄位」（例：Point:station_role）。不收狀態、誰在用、出處、預設值這幾項（給維護的人）。一樣過擋的那一關。
- 欄位：參考表欄位那一格大多只寫名稱，有的夾了說明（例：「task、robot、mode；改派另有 prev」）；fields 收那一格裡每一個小寫英文開頭的名稱
  （寧可多收：夾在說明裡的值也收），那一格不只是名稱時原文另存 fields_note。

調度系統換版時：換上新的參考表（同一個檔名），在專案根目錄跑 python3 docs/調度系統文件/make_dictionary.py。不要手改字典：
evals/integrity/selftest.py 的 t_dictionary 在本機有參考表時照它重新產生、比對。只用標準函式庫。
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
SOURCE = os.path.join(HERE, "system_reference.xlsx")
TOPOLOGY = os.path.join(HERE, "fields.json")
TARGET = os.path.join(PROJECT, "skills_system", "maps", "rmf_dispatch_dictionary.json")

# 收的表：(表名, 字典的鍵, 當鍵的那一欄（None：每一列照順序放進清單）, ((欄名的開頭, 字典裡的名稱), …), 下一段表的第一格)
TABLES = (
    ("事件", "events", "代碼", (("哪一個部分", "part"), ("等級", "level"), ("說明", "meaning"), ("什麼時候記", "when"),
                               ("欄位", "fields"), ("狀態", "in_use")), None),
    ("工作包狀態", "package_states", "狀態", (("網頁上的字", "label"), ("意思", "meaning"), ("哪些事件", "set_by"), ("取消", "cancel"),
                                         ("處置", "action"), ("已經結束", "ended"), ("之後可以怎麼做", "next")), "操作"),
    ("錯誤代碼", "errors", "代碼", (("HTTP 狀態", "http"), ("意思", "meaning"), ("呼叫的一方該怎麼做", "caller"),
                                 ("哪些路由會回", "routes")), None),
    ("HTTP 路由", "routes", None, (("服務", "service"), ("方法", "method"), ("路徑", "path"), ("用途", "use"), ("誰能用", "who"),
                                  ("request", "request"), ("response", "response"), ("錯誤", "errors")), None),
    ("系統參數", "params", "參數", (("在網頁哪裡改", "where"), ("卡片", "card"), ("中文名稱", "name"), ("預設值", "default"),
                                 ("單位", "unit"), ("說明", "meaning")), None),
)
DROP = "給維護的人"            # 這幾個字開頭的欄（規格編號、程式的位置）給調度系統的維護者，不收
GUIDE = "怎麼讀"
NOTES = ("事件存在哪裡", "事件的等級", "事件的欄位", "HTTP 路由的服務", "HTTP 錯誤的格式")
# 〈怎麼讀〉「數量」那一格的寫法 → 字典裡的筆數
COUNTS = (("events", r"事件 (\d+) 種"), ("events_in_use", r"使用中 (\d+) 種"), ("routes", r"HTTP 路由 (\d+) 個"),
          ("errors", r"錯誤代碼 (\d+) 種"), ("package_states", r"工作包狀態 (\d+) 種"), ("params", r"系統參數 (\d+) 個"))
RETIRED = "已移除"
LOCAL = ("127.0.0.1", "localhost")

_NAME = re.compile(r"(?<![A-Za-z0-9_.])[a-z][a-z0-9_]*(?![A-Za-z0-9_])")
_IP = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])")
_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://([^/\s?#）)」，,；;'\"]*)")
_EMAIL = re.compile(r"[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_SECRET = re.compile(r"(?i)[a-z_]*(?:password|passwd|secret|token|api_?key)[a-z_]*[\"']?\s*[=:：]\s*[\"']?([A-Za-z0-9_\-+/=.~]{6,})")
_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\beyJ[A-Za-z0-9_-]{10,}")


# ---------------------------------------------------------------- 讀 xlsx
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


def cell_name(row, col):
    """(第幾列, 第幾欄)（都從 0 起算）→ 「AB12」。"""
    name, col = "", col + 1
    while col:
        col, rest = divmod(col - 1, 26)
        name = chr(65 + rest) + name
    return f"{name}{row + 1}"


def read_xlsx(src):
    """xlsx（路徑或檔案物件）→ {表名: [[每一格的字]]}：列與欄照表上的位置，空的列是 []、中間空的格是 ""。"""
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
    return book


# ---------------------------------------------------------------- 一格的字
def fields_of(text):
    """參考表欄位那一格 → (名稱的清單, 那一格不只是名稱時的原文，否則 None)；「—」是沒有欄位。"""
    text = text.strip()
    if text in ("", "—"):
        return [], None
    names = list(dict.fromkeys(_NAME.findall(text)))
    return names, (None if text == "、".join(names) else text)


def sensitive(text):
    """一格的字 → [(哪一種, 那一段)]：IP、網址、email、密碼或 token 的值、金鑰（127.0.0.1、localhost 與 <主機> 這種代稱不算）。"""
    hits = [("IP", m.group(0)) for m in _IP.finditer(text) if m.group(0) not in LOCAL]
    hits += [("網址", m.group(0)) for m in _URL.finditer(text)
             if not (m.group(1).startswith("<") or m.group(1).split(":")[0] in LOCAL)]
    hits += [("email", m.group(0)) for m in _EMAIL.finditer(text)]
    hits += [("密碼或 token 的值", m.group(0)) for m in _SECRET.finditer(text)
             if re.search(r"\d", m.group(1)) or len(m.group(1)) >= 12]
    hits += [("金鑰", m.group(0)) for m in _KEY.finditer(text)]
    return hits


# 拓譜欄位表收的：(那一項, 字典裡的名稱)；values 另外照「值 → 說法」收
TOPOLOGY_ITEMS = (("label", "label"), ("type", "type"), ("ref", "ref"), ("when", "when"), ("help", "meaning"))


def topology(src=TOPOLOGY):
    """拓譜欄位表 → ({「幾何:欄位」: {label, type, values, ref, when, meaning}}, [問題])。"""
    problems, out = [], {}
    try:
        with open(src, encoding="utf-8") as f:
            table = json.load(f)
    except (OSError, ValueError) as e:
        return {}, [f"拓譜欄位表讀不到：{e}"]
    for n, field in enumerate(table.get("fields") or []):
        key, geometry = field.get("key"), field.get("geometry") or []
        if not key or not geometry:
            problems.append(f"拓譜欄位表第 {n + 1} 個欄位沒有 key 或 geometry")
            continue
        row = {name: field[item] for item, name in TOPOLOGY_ITEMS if field.get(item) not in (None, "", [], {})}
        if field.get("values"):
            row["values"] = {str(v["value"]): v["label"] for v in field["values"]}
        problems += [f"拓譜欄位表 {key}：有{kind}" for text in _strings_of(row) for kind, _ in sensitive(text)]
        for g in geometry:
            name = f"{g}:{key}"
            if name in out:
                problems.append(f"拓譜欄位表 {name} 重複")
            out[name] = row
    if not out:
        problems.append("拓譜欄位表沒有欄位（fields）")
    return out, problems


def _strings_of(value):
    """一筆裡所有的字（擋的那一關要每一段都看）。"""
    if isinstance(value, dict):
        return [t for k, v in value.items() for t in [str(k), *_strings_of(v)]]
    if isinstance(value, list):
        return [t for v in value for t in _strings_of(v)]
    return [str(value)]


# ---------------------------------------------------------------- 產生
def _table(book, sheet, keycol, cols, until, problems):
    """一張表 → [({字典裡的名稱: 那一格的字}, {字典裡的名稱: 格的位置})]；表頭對不上記進 problems、回 []。"""
    rows = book.get(sheet) or []
    if not rows:
        problems.append(f"參考表沒有〈{sheet}〉")
        return []
    head, index = rows[0], {}
    for prefix, name in (((keycol, "key"),) if keycol else ()) + cols:
        hit = [i for i, h in enumerate(head) if h.startswith(prefix)]
        if len(hit) != 1:
            problems.append(f"〈{sheet}〉的表頭沒有、或有好幾欄是「{prefix}」開頭的")
            return []
        index[name] = hit[0]
    extra = [h for i, h in enumerate(head) if h and i not in index.values() and not h.startswith(DROP)]
    if extra:
        problems.append(f"〈{sheet}〉多了「{'」「'.join(extra)}」這幾欄：要不要收，改 make_dictionary.py 的 TABLES")
        return []
    first = index.get("key", 0)
    out = []
    for r, cells in enumerate(rows[1:], 1):
        cells = cells + [""] * (len(head) - len(cells))
        if not cells[first].strip() or cells[first].strip() == until:
            break
        out.append(({name: cells[i].strip() for name, i in index.items()}, {name: cell_name(r, i) for name, i in index.items()}))
    return out


def build(src=SOURCE, topo=TOPOLOGY):
    """參考表與拓譜欄位表 → (字典, [問題])；有問題（擋下的格、表頭或筆數對不上）時字典是 None。"""
    book, problems, found = read_xlsx(src), [], {}
    topo_fields, topo_problems = topology(topo)
    problems += topo_problems
    for sheet, key, keycol, cols, until in TABLES:
        table = {} if keycol else []
        for row, at in _table(book, sheet, keycol, cols, until, problems):
            problems += [f"〈{sheet}〉{at[name]}：有{kind}" for name, value in row.items() for kind, _ in sensitive(value)]
            if not keycol:                                   # HTTP 路由：同一個路徑可以有兩個服務，照（服務、方法、路徑）認
                if any((x["service"], x["method"], x["path"]) == (row["service"], row["method"], row["path"]) for x in table):
                    problems.append(f"〈{sheet}〉{at['path']}：{row['service']} {row['method']} {row['path']} 重複")
                table.append(row)
                continue
            name = row.pop("key")
            if name in table:
                problems.append(f"〈{sheet}〉{at['key']}：{name} 重複")
            if key == "events":
                fields, note = fields_of(row["fields"])
                if row["in_use"] != "使用中" and not row["in_use"].startswith(RETIRED):
                    problems.append(f"〈{sheet}〉{at['in_use']}：狀態「{row['in_use']}」不認得（認得 使用中、{RETIRED}…）")
                row.update(fields=fields, in_use=row["in_use"] == "使用中", **({"fields_note": note} if note else {}))
            elif key == "package_states":
                if row["ended"] not in ("是", "否"):
                    problems.append(f"〈{sheet}〉{at['ended']}：已經結束要寫是或否")
                row["ended"] = row["ended"] == "是"
            table[name] = row
        found[key] = table
    guide = {cells[0].strip(): cells[1].strip() for cells in book.get(GUIDE, [])[1:] if len(cells) >= 2}
    problems += [f"〈{GUIDE}〉{cell_name(r, 1)}：有{kind}" for r, cells in enumerate(book.get(GUIDE, [])) if len(cells) >= 2
                 and cells[0].strip() in NOTES for kind, _ in sensitive(cells[1])]
    problems += [f"〈{GUIDE}〉沒有「{n}」那一列" for n in NOTES + ("數量",) if n not in guide]
    events, states, errors, routes, params = (found[k] for k in ("events", "package_states", "errors", "routes", "params"))

    counts = {"events": len(events), "events_in_use": sum(e["in_use"] for e in events.values()), "routes": len(routes),
              "errors": len(errors), "package_states": len(states), "params": len(params)}
    for key, pattern in COUNTS:
        m = re.search(pattern, guide.get("數量", ""))
        if not m:
            problems.append(f"〈{GUIDE}〉的數量看不懂（找不到「{pattern}」）")
        elif int(m.group(1)) != counts[key]:
            problems.append(f"〈{GUIDE}〉寫 {key} 有 {m.group(1)} 筆，表裡收到 {counts[key]} 筆")
    if problems:
        return None, problems
    return {
        "_說明": ("調度系統（fih_rmf_system）的事件字典：每一種事件（events：哪一個部分、等級、說明、什麼時候記、欄位、使用中）、"
                  "工作包狀態（package_states）、錯誤代碼（errors）、HTTP 路由（routes）、系統參數（params），與參考表〈怎麼讀〉裡讀這幾張用的說明（notes）。"
                  "由 docs/調度系統文件/make_dictionary.py 從調度系統的參考表產生，不要手改：調度系統換版時換上新的參考表、重新產生。"
                  "fields 是參考表欄位那一格裡每一個小寫英文開頭的名稱（寧可多收：夾在說明裡的值也收），那一格不只是名稱時原文在 fields_note。"
                  "topology 是導航拓樸（拓譜圖的點 Point、路段 LineString、區域 Polygon）每一個欄位：中文名稱、型別、值的說法、指到哪一種物件（ref）、"
                  "什麼物件才有（when）、說明，鍵是「幾何:欄位」，從調度系統的拓譜欄位表產生。"),
        "source": {"file": os.path.relpath(SOURCE, PROJECT), "counts": counts,
                   "topology": {"file": os.path.relpath(topo, PROJECT), "fields": len(topo_fields)}},
        "notes": {n: guide[n] for n in NOTES},
        "events": events, "package_states": states, "errors": errors, "routes": routes, "params": params, "topology": topo_fields,
    }, []


def dump(d):
    """字典 → JSON 的字：每一筆一行（git 的差異看得出哪一筆改了），順序照參考表。"""
    out = []
    for k, v in d.items():
        head = json.dumps(k, ensure_ascii=False) + ": "
        if isinstance(v, dict) and v:
            body = ",\n".join(f"  {json.dumps(sk, ensure_ascii=False)}: {json.dumps(sv, ensure_ascii=False)}" for sk, sv in v.items())
            out.append(f" {head}{{\n{body}\n }}")
        elif isinstance(v, list) and v:
            body = ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in v)
            out.append(f" {head}[\n{body}\n ]")
        else:
            out.append(f" {head}{json.dumps(v, ensure_ascii=False)}")
    return "{\n" + ",\n".join(out) + "\n}\n"


def main():
    for path, what in ((SOURCE, "參考表"), (TOPOLOGY, "拓譜欄位表")):
        if not os.path.isfile(path):
            sys.exit(f"找不到{what} {path}（調度系統的原始文件只留在本機，見同一個資料夾的 README.md）")
    d, problems = build(SOURCE, TOPOLOGY)
    if problems:
        sys.exit("不產生字典：\n" + "\n".join(f"  {p}" for p in problems))
    with open(TARGET, "w", encoding="utf-8") as f:
        f.write(dump(d))
    c = d["source"]["counts"]
    print(f"寫好 {os.path.relpath(TARGET, PROJECT)}：事件 {c['events']} 種（使用中 {c['events_in_use']} 種）、HTTP 路由 {c['routes']} 個、"
          f"錯誤代碼 {c['errors']} 種、工作包狀態 {c['package_states']} 種、系統參數 {c['params']} 個、"
          f"拓譜欄位 {d['source']['topology']['fields']} 個")


if __name__ == "__main__":
    main()
