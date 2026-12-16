"""資料地圖（框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 1 步）：系統有哪些東西、記在哪、欄位的意思、跟誰有關——一個系統一份 OKF 文件
（skills_system/<MAPS_DIRNAME>/<系統>.md，開頭是 OKF 的 frontmatter），一種東西一節（`## 名稱`），每一節幾行「- 標籤：內容」（LABELS）。
系統專用的知識只寫在地圖；這裡是通用的骨架：讀地圖（寫錯的地方指出哪一節）、組給模型看的那一份（render）——「資料」換成資料在哪（有推來那一刻的
資源快照時寫檔名、清單與筆數），「種類」附推來那一刻資料裡實際的值與筆數（不列個體），「依據」「同一次」與給人看的 `# ` 那幾節不給。
同一次（框架討論紀錄第 4 節〈f8 量完之後〉）：事件的哪幾個欄位是同一次處理的編號——同一個程式記的、值一樣的行是系統同一次處理記的，誰先記不一定
（same_cycle；判根據照它認推來的那一刻，pushed.after_push）；給程式看的。
什麼情況是什麼原因寫在手冊（playbook.py），不在這裡。
第 2 步（往下一層，stops）：查證成立的回答引用的行提到的對象照地圖的「關係」認，列地圖連到的地方（那個對象自己的紀錄、快照裡那一筆）當下一站。
變更與設定（框架討論紀錄第 4 節〈補知識拓樸：變更與設定〉）：資料可以是指定的那幾行——指定代碼的事件（「事件 代碼、代碼」，例如改設定、重新啟動的
紀錄），或 log 裡含某些字的行（「log 裡含「字」、「字」的那幾行」，只記在車自己的 log 的變更）；「影響」寫這一節管哪幾種事件的行為——
推來的是那幾種事件時，程式一開始就列那一節推來之前的紀錄與設定頁現在的值（changes，放進已知；框架討論紀錄第 4 節〈f4 量完之後〉），
給模型看的那一份只列這一次推來之前出現過的那幾種。
"""
import collections
import json
import os
import re

from . import playbook
from .config import MAP_KIND_VALUES_MAX, MAPS_DIRNAME, RESOURCES_SNAPSHOT

LABELS = ("是什麼", "查法", "資料", "欄位", "種類", "關係", "影響", "同一次", "依據")
NEEDED = ("是什麼", "查法", "資料")
SHOWN = ("是什麼", "查法", "資料", "欄位", "種類", "關係", "影響")      # 給模型看的（依據是給人看的出處，同一次是給程式看的）
EVENTS = "事件"
CODE = "代碼"                                                  # 事件那一節的種類：事件的代碼
_CODE = re.compile(r"[A-Z][A-Z0-9_]+$")                         # 一個事件代碼（playbook.event_of 認的那種）
_LOG = re.compile(r"\{([^{}]+)\} 的 log$")
_WORDS = re.compile(r"log 裡含((?:「[^」]+」、?)+)的那幾行$")
_WORD = re.compile(r"「([^」]+)」")
_LIST = re.compile(r"[A-Za-z_]\w*$")
_RELATION = re.compile(r"(.+?) → (\S+)$")
_SNAP_ROW = re.compile(r"([A-Za-z_]\w*)：(.*)$")                    # 程式查的資源快照那一行（playbook.snapshot）：類別：欄位=值 …
_SNAP_FIELD = re.compile(r"(\w+)=(\[[^\]]*\]|\{[^}]*\}|\S+)")


def parse(text, path=""):
    """地圖的原文 → ([{name, lines: {標籤: 內容}, source, kinds, relations, affects}], [寫錯的地方])。source：{"list": 快照的清單}、
    {"events": True}（全部的事件）、{"events": True, "codes": [代碼]}（指定代碼的事件）、{"words": [字]}（log 裡含其中一個字的行）或
    {"log": 對象}；relations：[(欄位, 連到的那一節)]；affects：「影響」寫的事件代碼（這一節管哪幾種事件的行為；只寫在資料是指定的那幾行的節）；
    same：「同一次」寫的欄位（同一個程式記的、值一樣的行是同一次處理；只寫在資料是事件的節）。"""
    body = text.split("\n---\n", 1)[1] if text.startswith("---\n") and "\n---\n" in text else text
    nodes, problems, cur = [], [], None
    for ln in body.split("\n"):
        if ln.startswith("## "):
            cur = {"name": ln[3:].strip(), "lines": {}}
            nodes.append(cur)
        elif ln.startswith("# "):
            cur = None                                         # 給人看的那幾節（寫法）
        elif cur is not None and ln.startswith("- "):
            label, sep, rest = ln[2:].partition("：")
            if not sep or label not in LABELS or not rest.strip():
                problems.append(f"{path}〈{cur['name']}〉：「{ln}」看不懂（寫 - 標籤：內容，標籤是 {'、'.join(LABELS)}）")
                continue
            cur["lines"][label] = rest.strip()
    names = {n["name"] for n in nodes}
    for n in nodes:
        where = f"{path}〈{n['name']}〉"
        miss = [x for x in NEEDED if x not in n["lines"]]
        if miss:
            problems.append(f"{where}：少了 {'、'.join(miss)}")
        src = n["lines"].get("資料", "")
        m, w = _LOG.match(src), _WORDS.match(src)
        codes = _codes(src[len(EVENTS) + 1:]) if src.startswith(EVENTS + " ") else None
        n["source"] = ({"events": True} if src == EVENTS else {"events": True, "codes": codes} if codes else {"words": _WORD.findall(w.group(1))} if w
                       else {"log": m.group(1)} if m else {"list": src} if _LIST.match(src) else None)
        if src and n["source"] is None:
            problems.append(f"{where}：資料「{src}」看不懂（寫快照的清單名稱、{EVENTS}、{EVENTS} 代碼、代碼、log 裡含「字」、「字」的那幾行，或 {{對象}} 的 log）")
        n["affects"] = []
        for part in [p.strip() for p in n["lines"].get("影響", "").split("、") if p.strip()]:
            if _CODE.match(part) and _picks(n):
                n["affects"].append(part)
            else:
                problems.append(f"{where}：影響「{part}」看不懂（寫事件的代碼，好幾個用「、」隔開；只寫在資料是指定的那幾行（{EVENTS} 代碼、代碼，"
                                f"或 log 裡含「字」的那幾行）的節）")
        n["same"] = []
        for part in [p.strip() for p in n["lines"].get("同一次", "").split("、") if p.strip()]:
            if _LIST.match(part) and (n["source"] or {}).get("events"):
                n["same"].append(part)
            else:
                problems.append(f"{where}：同一次「{part}」看不懂（寫事件的欄位名稱，好幾個用「、」隔開；只寫在資料是{EVENTS}的節）")
        n["kinds"] = [x.strip() for x in n["lines"].get("種類", "").split("、") if x.strip()]
        n["relations"] = []
        for part in [p.strip() for p in n["lines"].get("關係", "").split("；") if p.strip()]:
            r = _RELATION.match(part)
            if not r or r.group(2) not in names:
                problems.append(f"{where}：關係「{part}」看不懂或連到沒有的節（寫 欄位、欄位 → 節的名稱）")
                continue
            n["relations"] += [(f.strip(), r.group(2)) for f in r.group(1).split("、") if f.strip()]
    return nodes, problems


def _codes(text):
    """「代碼、代碼」→ [代碼]；有一個不是代碼回 None。"""
    parts = [p.strip() for p in text.split("、")]
    return parts if parts and all(_CODE.match(p) for p in parts) else None


def _picks(node):
    """資料是指定的那幾行（指定代碼的事件、log 裡含某些字的行）的節。"""
    src = node["source"] or {}
    return bool(src.get("codes") or src.get("words"))


def _picked(node, rows):
    """rows（推來那一刻之前的每一行 [(行, 代碼, {欄位: 值})]）裡這一節的那幾行：資料是全部的事件時每一則事件、指定代碼時那幾種、
    log 裡含某些字時含其中一個字的行。"""
    src = node["source"] or {}
    if src.get("words"):
        return [x for x in rows if any(w in x[0][5] for w in src["words"])]
    return [x for x in rows if x[1] and (not src.get("codes") or x[1] in src["codes"])]


def _before(rows, push):
    """紀錄資料夾的每一行（playbook.read_logs）→ 推來那一刻之前的每一行 [(行, 代碼, {欄位: 值})]（不是事件的代碼是 None）。"""
    t0 = playbook.trigger_time(push, rows) if rows else 0.0
    return [(r, *playbook.event_of(r[5])) for r in rows if r[0] <= t0]


def load(base):
    """skills_system/<MAPS_DIRNAME>/ 每一份地圖 → ([(檔名, 節)], [寫錯的地方（附檔名）])。"""
    root = os.path.join(base, MAPS_DIRNAME)
    maps, problems = [], []
    for fn in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if fn.endswith(".md"):
            with open(os.path.join(root, fn), encoding="utf-8") as f:
                nodes, bad = parse(f.read(), fn)
            maps.append((fn, nodes))
            problems += bad
    return maps, problems


def _values(rows, field):
    """清單裡每一筆這個欄位的值（清單的每一個也算；空的、- 不算）→ Counter。"""
    got = collections.Counter()
    for r in rows:
        v = r.get(field) if isinstance(r, dict) else None
        for x in v if isinstance(v, list) else [v]:
            if x not in ("", None, "-") and not isinstance(x, (dict, list)):
                got[str(x)] += 1
    return got


def _counted(counter):
    """值與筆數：多的在前、一樣多的照字母，最多 MAP_KIND_VALUES_MAX 個，其他寫另外幾種。"""
    top = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:MAP_KIND_VALUES_MAX]
    more = len(counter) - len(top)
    return "、".join(f"{value} {n}" for value, n in top) + (f"、另外 {more} 種" if more > 0 else "")


def _facts(node, snap, before):
    """一節的「資料」與「種類」換成這一次的資料：(資料在哪, {欄位: 值與筆數}, 這一次幾筆（不知道是 None）)。before：推來那一刻之前的每一行
    （_before；沒有紀錄是 None）。指定代碼的事件有紀錄時不列代碼、寫幾種與這一次出現的代碼與筆數（一節的代碼可能很多）。"""
    src = node["source"] or {}
    if "list" in src:
        rows = snap.get(src["list"]) if snap else None
        if not isinstance(rows, list):
            return f"資源監控快照的 {src['list']}" + ("（這一次的快照沒有這一份）" if snap else ""), {}, None
        return (f"推來那一刻的資源監控快照（{RESOURCES_SNAPSHOT}）的 {src['list']}，{len(rows)} 筆",
                {k: _counted(_values(rows, k)) for k in node["kinds"] if _values(rows, k)}, len(rows))
    if "events" not in src and "words" not in src:
        return "紀錄資料夾裡檔名寫著那個對象的 log", {}, None
    mine = _picked(node, before or [])
    codes = collections.Counter(c for _, c, _ in mine if c)
    kinds = {k: _counted(codes if k == CODE else _values([f for _, _, f in mine], k)) for k in node["kinds"]}
    kinds = {k: v for k, v in kinds.items() if v}
    n = None if before is None else len(mine)
    if not _picks(node):
        return "紀錄資料夾的 log 裡「代碼 欄位=值」的那幾行（推來那一刻之前）", kinds, n
    words = "、".join(f"「{w}」" for w in src.get("words", []))
    if before is None:
        return (f"紀錄資料夾的 log 裡 {'、'.join(src['codes'])} 的那幾行" if src.get("codes") else f"紀錄資料夾的 log 裡含{words}的那幾行"), kinds, n
    count = "（推來那一刻之前沒有）" if not mine else f"（推來那一刻之前 {len(mine)} 筆" + (f"：{_counted(codes)}）" if src.get("codes") else "）")
    return (f"紀錄資料夾的 log 裡這一節的 {len(src['codes'])} 種事件" if src.get("codes") else f"紀錄資料夾的 log 裡含{words}的那幾行") + count, kinds, n


def _affects(codes, asked):
    """「影響」給模型看的那一份：只列推來的事件（已知的那幾行）裡歸它管的、寫它一共管幾種（asked：已知的那幾行的代碼；沒有紀錄是 None，全部列）。"""
    if asked is None:
        return "、".join(codes)
    got = [c for c in codes if c in asked]
    return "、".join(got) + f"（推來的事件裡歸它管的；它一共管 {len(codes)} 種）" if got else f"推來的事件都不歸它管（它一共管 {len(codes)} 種）"


def render(base, folder, push):
    """給模型看的資料地圖（每一份的每一節，照地圖的順序）：是什麼、查法、資料在哪、欄位、種類（附推來那一刻資料裡實際的值與筆數）、關係、
    影響（只列推來的事件裡歸它管的）；沒有地圖回空字串。folder：推來的那一件的紀錄資料夾（資源快照、log）；沒有時只寫地圖的字。
    這一次的資料一筆都沒有時，欄位、種類不給；資料是指定的那幾行、推來之前沒有、推來的事件也不歸它管的節只寫一行（照地圖跟這一件扯不上）。"""
    maps, _ = load(base)
    if not maps:
        return ""
    got = playbook.read_snapshot(folder) if folder and os.path.isdir(folder) else None
    snap = got[1] if got else None
    rows = playbook.read_logs(folder) if folder and os.path.isdir(folder) else []
    before = _before(rows, push) if rows else None
    asked = None if before is None else {c for c in (playbook.event_of(k.partition("　")[2] or k)[0] for k in push.get("known") or []) if c}
    out = []
    for _, nodes in maps:
        for n in nodes:
            where, kinds, count = _facts(n, snap, before)
            out.append(f"## {n['name']}")
            if count == 0 and _picks(n) and not set(n["affects"]) & asked:
                out.append("- 這一次推來之前沒有這一節的紀錄" + ("，推來的事件也不歸它管" if n["affects"] else ""))
                continue
            for label in SHOWN:
                if label in ("欄位", "種類") and count == 0:
                    continue
                if label == "資料":
                    out.append(f"- 資料在哪：{where}")
                elif label == "種類" and n["kinds"]:
                    out.append("- 種類：" + "；".join(f"{k}（這一次：{kinds[k]}）" if k in kinds else k for k in n["kinds"]))
                elif label == "影響" and n["affects"]:
                    out.append(f"- 影響：{_affects(n['affects'], asked)}")
                elif label in n["lines"] and label not in ("種類", "影響"):
                    out.append(f"- {label}：{n['lines'][label]}")
    return "\n".join(out)


def _value(v):
    try:
        return json.loads(v) if v[:1] in "[{" else v
    except ValueError:
        return v


def _mentions(line, nodes):
    """引用的一行（檔名:行號　內容）→ [(節的名稱, 值)]：事件的那一行照資料是這種事件的節（全部的事件、或指定代碼裡有它）的關係（欄位 → 節）；
    程式查的資源快照那一行（類別：欄位=值 …）照資料是那份清單的節的關係。欄位是清單、或用逗號接的時候每一個都算；空的、- 不算。"""
    body = line.partition("　")[2] or line
    code, fields = playbook.event_of(body)
    snap = None if code else _SNAP_ROW.match(body.strip())
    if snap:
        fields = {k: _value(v) for k, v in _SNAP_FIELD.findall(snap.group(2))}
    rel = [r for n in nodes for r in n["relations"]
           if (code and (n["source"] or {}).get("events") and code in (n["source"].get("codes") or [code]))
           or (snap and (n["source"] or {}).get("list") == snap.group(1))]
    out = []
    for f, name in rel:
        v = fields.get(f)
        for x in v if isinstance(v, list) else str("" if v is None else v).split(","):
            x = str(x).strip()
            if x and x != "-" and (name, x) not in out:
                out.append((name, x))
    return out


def stops(base, folder, push, lines, skip, last, limit):
    """往下一層的下一站（框架討論紀錄第 2 節〈資料地圖第 2 步與地圖定稿（定案）〉）：lines（查證成立的回答引用的行）提到的對象照地圖的關係認（_mentions），
    每一個對象列地圖連到的地方——有「{那一節} 的 log」的節：那個對象自己的紀錄（推來那一刻之前的最後 last 行）；資料是快照清單的節：快照裡那一筆
    （最多 last 筆）。管推來那種事件的節（變更與設定）一開始就由 changes 放進已知，這裡不再列（框架討論紀錄第 4 節〈f4 量完之後〉的減法）。
    只列查得到新行的（skip：已知、附上的、引用過的 檔名:行號），最多 limit 個 →
    [{"id": "N1", "say": 那一站是什麼, "lines": [第一行「【往下一層】say：」、查到的行], "found": 新的行數}]；沒有地圖、沒有資料夾是空的。"""
    maps, _ = load(base)
    nodes = [n for _, ns in maps for n in ns]
    if not nodes or not folder or not os.path.isdir(folder):
        return []
    logs = {(n["source"] or {}).get("log") for n in nodes} - {None}
    lists = {n["name"]: n["source"]["list"] for n in nodes if (n["source"] or {}).get("list")}
    found, seen = [], set()
    for name, value in [m for ln in lines for m in _mentions(ln, nodes)]:
        if (name, value) in seen:
            continue
        seen.add((name, value))
        if name in logs and value:
            for fn, own in playbook.own_logs(folder, value, push, set(), last, 1):
                new = [r for r in own if r.split("　")[0] not in skip]
                if new:
                    found.append((f"{value} 自己的紀錄（{fn}，推來那一刻之前的最後 {len(own)} 行）", new))
        if name in lists and value:
            got = playbook.snapshot(folder, [value], None) or {"lines": []}         # 全部對上的項目，再挑那一份清單的
            new = [r for r in got["lines"] if r.partition("　")[2].startswith(lists[name] + "：") and r.split("　")[0] not in skip][:last]
            if new:
                found.append((f"{value} 在推來那一刻的資源監控快照的 {lists[name]}（{name}）", new))
    return [{"id": f"N{k}", "say": say, "lines": [f"【往下一層】{say}："] + new, "found": len(new)} for k, (say, new) in enumerate(found[:limit], 1)]


def same_cycle(base, a, b):
    """兩行紀錄（playbook.read_logs 的一筆）是不是系統同一次處理記的（框架討論紀錄第 4 節〈f8 量完之後〉）：同一個程式（logger 的第一段）記的事件，
    地圖「同一次」寫的欄位（那一行的代碼歸的節寫的）有一個值一樣——例：排程同一次處理先記停車、晚幾毫秒才記計畫發布，兩行帶同一個編號。
    同一個編號別的程式記的不算（編號跟著一整條處理走，別的程式收到、丟掉是之後的事）；地圖沒寫、有一行不是事件、沒有那個欄位的是 False。"""
    if not a or not b or a[4].split(".")[0] != b[4].split(".")[0]:
        return False
    nodes = [n for _, ns in load(base)[0] for n in ns]

    def ids(row):
        code, fields = playbook.event_of(row[5])
        keys = {f for n in nodes if code and (n["source"] or {}).get("events") and code in (n["source"].get("codes") or [code]) for f in n["same"]}
        return {(k, str(fields[k])) for k in keys if str(fields.get(k) or "") not in ("", "-")}
    return bool(ids(a) & ids(b))


# ---------------------------------------------------------------- 推來之前改了什麼（框架討論紀錄第 4 節〈f4 量完之後〉，2026-12-15 定案）
_PAGE = re.compile(r"/api/(\w+)")
_EMITTER = re.compile(r"(\S+)：\s*([A-Z][A-Z0-9_]+)\b")


def _emitter(push, code):
    """推來的那一行是哪個程式記的（logger 的第一段，例：registry.event → registry）；看不出來是 None。"""
    for text in [push.get("event", "")] + list(push.get("known") or [])[:1]:
        m = next((x for x in _EMITTER.finditer(text) if x.group(2) == code), None)
        if m:
            return m.group(1).split(".")[0].strip("[]")
    return None


def _items(fields):
    """一則事件的 changes 列了好幾個「參數:值」（整頁存檔）→ [(參數, 值)]；只有一個或沒有是 None（照原文給）。"""
    parts = [p.partition(":") for p in str(fields.get("changes") or "").split(",") if ":" in p]
    return [(k, v) for k, _, v in parts] if len(parts) > 1 else None


def _record(rec, earlier, who):
    """那一節的一筆紀錄（rows 的一筆）→ 已知的一行；整頁存檔的只列跟前一次存檔（同一種代碼）不一樣的參數（寫成「舊→新」），沒有前一次時列推來那種事件的程式
    （who）的參數，後面寫出整頁幾個、列了幾個。"""
    text = playbook.line_text(rec[0])
    items = _items(rec[2])
    if not items:
        return text
    prev = next((x for x in reversed(earlier) if x[1] == rec[1] and _items(x[2])), None)
    if prev:
        old = dict(_items(prev[2]))
        keep = [(k, f"{old[k]}→{v}" if k in old else v) for k, v in items if old.get(k) != v]     # 改之前→改之後
        note = f"整頁存檔 {len(items)} 個參數，跟前一次存檔（{prev[0][1]}:{prev[0][2]}）不一樣的 {len(keep)} 個"
    else:
        keep = [(k, v) for k, v in items if who and k.split(".")[0] == who]
        note = f"整頁存檔 {len(items)} 個參數，沒有前一次存檔可以比，列推來那種事件的程式（{who or '看不出來'}）的 {len(keep)} 個"
    return re.sub(r"changes=\S+", lambda _: "changes=" + (",".join(f"{k}:{v}" for k, v in keep) or "（略）"), text, count=1) + f"（{note}）"


def _pages(node, folder, who):
    """查法寫著設定頁（/api/<名稱>）、紀錄資料夾裡有 <名稱>.json（推來那一刻的；演練剪資料夾時放的，上線時改讀系統的 API）→ 已知的行：
    有 sections 的（系統參數頁）列推來那種事件的程式（who）的參數；有 switches 的（自動調度分頁）列開著的開關與數字。資源快照不在這裡（playbook.snapshot）。"""
    out = []
    for name in dict.fromkeys(_PAGE.findall(node["lines"].get("查法", ""))):
        path = os.path.join(folder, f"{name}.json")
        if f"{name}.json" == RESOURCES_SNAPSHOT or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        try:
            data = json.loads(text)
        except ValueError:
            continue
        lines = text.split("\n")

        def at(needle):
            return next((k for k, ln in enumerate(lines, 1) if needle in ln), 1)
        head = f"推來那一刻的設定頁（/api/{name}）"
        if isinstance(data, dict) and isinstance(data.get("sections"), list):
            params = [p for sec in data["sections"] for g in sec.get("groups") or [] for p in g.get("params") or []
                      if who and str(p.get("path", "")).split(".")[0] == who]
            if params:
                out.append(f"{name}.json:{at(json.dumps(params[0]['path'], ensure_ascii=False))}　{head}{who} 的參數："
                           + "、".join(f"{p['path']}={p.get('value')}（{p.get('name') or ''}）" for p in params))
        elif isinstance(data, dict) and isinstance(data.get("switches"), dict):
            on = [k for k, v in data["switches"].items() if v is True]
            nums = data.get("numbers") or {}
            sw = at('"switches"')
            out.append(f"{name}.json:{sw}　{head}開著的開關：{'、'.join(on) or '沒有'}"
                       + (f"；數字：{'、'.join(f'{k}={v}' for k, v in nums.items())}" if nums else ""))
    return out


_CHANGES = re.compile(r"changes=([^\s（]+)")
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def moves(body):
    """改動紀錄那一行（_record 寫的，或原文只改一個的）的 changes → [(參數, 改之前（看不出來是 None）, 改之後, 方向)]——方向由程式算：up／down／same
    （前後都是數字）、on／off（改成 true／false 的開關）、other（看得出改之前、不是數字）、unknown（看不出改之前：整頁第一次存檔、只寫了現在的值）。
    不是改動紀錄（設定頁那一行、一般的紀錄）是空的（判根據寫出改的方向，pushed._basis_check）。"""
    m = _CHANGES.search(body or "")
    out = []
    for part in m.group(1).split(",") if m else []:
        k, sep, v = part.partition(":")
        if not sep:
            continue
        old, arrow, new = v.partition("→")
        old, new = (old, new) if arrow else (None, v)
        if new in ("true", "false"):
            way = "on" if new == "true" else "off"
        elif old is None:
            way = "unknown"
        elif _NUM.fullmatch(old) and _NUM.fullmatch(new):
            way = "up" if float(new) > float(old) else "down" if float(new) < float(old) else "same"
        else:
            way = "other"
        out.append((k, old, new, way))
    return out


def explain(base, folder, rows):
    """改動的那幾行（[(檔名:行號, 內容)]）寫到的參數，系統設定頁自己寫的名稱與說明（地圖的查法寫著 /api/<名稱>、資料夾裡有 <名稱>.json 的那幾頁，
    _pages 讀的；每個參數的 path、name、doc——真的系統的 GET /api/tuning 每一個參數都附說明）→ {檔名:行號: [(路徑, 名稱, 說明)]}：整個路徑對上才算，
    說明是空的不收（判根據附在改動旁邊，判的 AI 照說明判、不靠自己猜；沒有的照名稱判、回覆寫明，pushed._basis_check）。"""
    docs = {}
    maps, _ = load(base)
    for name in dict.fromkeys(x for _, ns in maps for n in ns for x in _PAGE.findall(n["lines"].get("查法", ""))):
        path = os.path.join(folder or "", f"{name}.json")
        if not folder or f"{name}.json" == RESOURCES_SNAPSHOT or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except ValueError:
            continue
        sections = data.get("sections") if isinstance(data, dict) else None
        for p in [p for sec in sections or [] for g in sec.get("groups") or [] for p in g.get("params") or []]:
            if p.get("path") and p.get("doc"):
                docs[str(p["path"])] = (str(p.get("name") or ""), str(p["doc"]))
    return {h: [(k, n, d) for k, (n, d) in docs.items() if re.search(rf"(?<![\w.]){re.escape(k)}(?![\w.])", body)] for h, body in rows}


def changes(base, folder, push, last):
    """推來之前改了什麼：推來的那一行是哪一種事件（代碼），地圖「影響」寫著它的節（管這種事件的變更與設定），推來那一刻之前每一節的最後 last 筆
    紀錄（_record：整頁存檔的只列改了的）與設定頁現在的值（_pages）→ 已知的行：第一行「【推來之前改了什麼】…」，接著每一節的行（檔名:行號　內容），
    最後一行寫推來之前沒有紀錄的節。已經在已知裡的行不再列。沒有地圖、沒有資料夾、推來的不是事件、沒有節管它是空的。"""
    code = playbook.event_of(push.get("event", ""))[0]
    maps, _ = load(base)
    governing = [n for _, ns in maps for n in ns if code and code in n["affects"]]
    if not governing or not folder or not os.path.isdir(folder):
        return []
    who = _emitter(push, code)
    before = _before(playbook.read_logs(folder), push)
    given = {x.split("　")[0] for x in push.get("known") or []}
    lines, empty = [], []
    for n in governing:
        mine = _picked(n, before)
        got = [_record(r, mine[:k], who) for k, r in enumerate(mine) if k >= len(mine) - last and f"{r[0][1]}:{r[0][2]}" not in given]
        got += _pages(n, folder, who)
        if got:
            lines += got
        elif not mine:
            empty.append(n["name"])
    if not lines and not empty:
        return []
    names = "〉〈".join(n["name"] for n in governing)
    return ([f"【推來之前改了什麼】{code} 照資料地圖的「影響」歸〈{names}〉管；程式查的推來那一刻之前這幾節的紀錄（每一節最後 {last} 筆）與設定頁現在的值："]
            + lines + ([f"推來那一刻之前沒有紀錄：〈{'〉〈'.join(empty)}〉"] if empty else []))
