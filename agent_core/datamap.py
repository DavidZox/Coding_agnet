"""資料地圖（框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 1 步）：系統有哪些東西、記在哪、欄位的意思、跟誰有關——一個系統一份 OKF 文件
（skills_system/<MAPS_DIRNAME>/<系統>.md，開頭是 OKF 的 frontmatter），一種東西一節（`## 名稱`），每一節幾行「- 標籤：內容」（LABELS）。
系統專用的知識只寫在地圖；這裡是通用的骨架：讀地圖（寫錯的地方指出哪一節）、組給模型看的那一份（render）——「資料」換成資料在哪（有推來那一刻的
資源快照時寫檔名、清單與筆數），「種類」附推來那一刻資料裡實際的值與筆數（不列個體），「依據」與給人看的 `# ` 那幾節不給。
什麼情況是什麼原因寫在手冊（playbook.py），不在這裡。
第 2 步（往下一層，stops）：查證成立的回答引用的行提到的對象照地圖的「關係」認，列地圖連到的地方（那個對象自己的紀錄、快照裡那一筆）當下一站。
"""
import collections
import json
import os
import re

from . import playbook
from .config import MAP_KIND_VALUES_MAX, MAPS_DIRNAME, RESOURCES_SNAPSHOT

LABELS = ("是什麼", "查法", "資料", "欄位", "種類", "關係", "依據")
NEEDED = ("是什麼", "查法", "資料")
SHOWN = ("是什麼", "查法", "資料", "欄位", "種類", "關係")      # 給模型看的（依據是給人看的出處）
EVENTS = "事件"
CODE = "代碼"                                                  # 事件那一節的種類：事件的代碼
_LOG = re.compile(r"\{([^{}]+)\} 的 log$")
_LIST = re.compile(r"[A-Za-z_]\w*$")
_RELATION = re.compile(r"(.+?) → (\S+)$")
_SNAP_ROW = re.compile(r"([A-Za-z_]\w*)：(.*)$")                    # 程式查的資源快照那一行（playbook.snapshot）：類別：欄位=值 …
_SNAP_FIELD = re.compile(r"(\w+)=(\[[^\]]*\]|\{[^}]*\}|\S+)")


def parse(text, path=""):
    """地圖的原文 → ([{name, lines: {標籤: 內容}, source, kinds, relations}], [寫錯的地方])。source：{"list": 快照的清單}、{"events": True}
    或 {"log": 對象}；relations：[(欄位, 連到的那一節)]。"""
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
        m = _LOG.match(src)
        n["source"] = {"events": True} if src == EVENTS else {"log": m.group(1)} if m else {"list": src} if _LIST.match(src) else None
        if src and n["source"] is None:
            problems.append(f"{where}：資料「{src}」看不懂（寫快照的清單名稱、{EVENTS}，或 {{對象}} 的 log）")
        n["kinds"] = [x.strip() for x in n["lines"].get("種類", "").split("、") if x.strip()]
        n["relations"] = []
        for part in [p.strip() for p in n["lines"].get("關係", "").split("；") if p.strip()]:
            r = _RELATION.match(part)
            if not r or r.group(2) not in names:
                problems.append(f"{where}：關係「{part}」看不懂或連到沒有的節（寫 欄位、欄位 → 節的名稱）")
                continue
            n["relations"] += [(f.strip(), r.group(2)) for f in r.group(1).split("、") if f.strip()]
    return nodes, problems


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
    """清單裡每一筆這個欄位的值（清單的每一個也算；空的不算）→ Counter。"""
    got = collections.Counter()
    for r in rows:
        v = r.get(field) if isinstance(r, dict) else None
        for x in v if isinstance(v, list) else [v]:
            if x not in ("", None) and not isinstance(x, (dict, list)):
                got[str(x)] += 1
    return got


def _counted(counter):
    """值與筆數：多的在前、一樣多的照字母，最多 MAP_KIND_VALUES_MAX 個，其他寫另外幾種。"""
    top = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:MAP_KIND_VALUES_MAX]
    more = len(counter) - len(top)
    return "、".join(f"{value} {n}" for value, n in top) + (f"、另外 {more} 種" if more > 0 else "")


def _facts(node, snap, events):
    """一節的「資料」與「種類」換成這一次的資料：(資料在哪, {欄位: 值與筆數})。"""
    src = node["source"] or {}
    if "list" in src:
        rows = snap.get(src["list"]) if snap else None
        if not isinstance(rows, list):
            return f"資源監控快照的 {src['list']}" + ("（這一次的快照沒有這一份）" if snap else ""), {}
        return (f"推來那一刻的資源監控快照（{RESOURCES_SNAPSHOT}）的 {src['list']}，{len(rows)} 筆",
                {k: _counted(_values(rows, k)) for k in node["kinds"] if _values(rows, k)})
    if "events" in src:
        return ("紀錄資料夾的 log 裡「代碼 欄位=值」的那幾行（推來那一刻之前）",
                {CODE: _counted(events)} if CODE in node["kinds"] and events else {})
    return "紀錄資料夾裡檔名寫著那個對象的 log", {}


def render(base, folder, push):
    """給模型看的資料地圖（每一份的每一節，照地圖的順序）：是什麼、查法、資料在哪、欄位、種類（附推來那一刻資料裡實際的值與筆數）、關係；
    沒有地圖回空字串。folder：推來的那一件的紀錄資料夾（資源快照、log）；沒有時只寫地圖的字。"""
    maps, _ = load(base)
    if not maps:
        return ""
    got = playbook.read_snapshot(folder) if folder and os.path.isdir(folder) else None
    snap = got[1] if got else None
    rows = playbook.read_logs(folder) if folder and os.path.isdir(folder) else []
    t0 = playbook.trigger_time(push, rows) if rows else 0.0
    events = collections.Counter(code for r in rows if r[0] <= t0 for code in [playbook.event_of(r[5])[0]] if code)
    out = []
    for _, nodes in maps:
        for n in nodes:
            where, kinds = _facts(n, snap, events)
            out.append(f"## {n['name']}")
            for label in SHOWN:
                if label == "資料":
                    out.append(f"- 資料在哪：{where}")
                elif label == "種類" and n["kinds"]:
                    out.append("- 種類：" + "；".join(f"{k}（這一次：{kinds[k]}）" if k in kinds else k for k in n["kinds"]))
                elif label in n["lines"] and label != "種類":
                    out.append(f"- {label}：{n['lines'][label]}")
    return "\n".join(out)


def _value(v):
    try:
        return json.loads(v) if v[:1] in "[{" else v
    except ValueError:
        return v


def _mentions(line, nodes):
    """引用的一行（檔名:行號　內容）→ [(節的名稱, 值)]：事件的那一行照資料是「事件」的節的關係（欄位 → 節）；程式查的資源快照那一行（類別：欄位=值 …）
    照資料是那份清單的節的關係。欄位是清單、或用逗號接的時候每一個都算；空的、- 不算。"""
    body = line.partition("　")[2] or line
    code, fields = playbook.event_of(body)
    snap = None if code else _SNAP_ROW.match(body.strip())
    if snap:
        fields = {k: _value(v) for k, v in _SNAP_FIELD.findall(snap.group(2))}
    rel = [r for n in nodes for r in n["relations"]
           if (code and (n["source"] or {}).get("events")) or (snap and (n["source"] or {}).get("list") == snap.group(1))]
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
    （最多 last 筆）。只列查得到新行的（skip：已知、附上的、引用過的 檔名:行號），最多 limit 個 →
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
        if name in logs:
            for fn, rows in playbook.own_logs(folder, value, push, set(), last, 1):
                new = [r for r in rows if r.split("　")[0] not in skip]
                if new:
                    found.append((f"{value} 自己的紀錄（{fn}，推來那一刻之前的最後 {len(rows)} 行）", new))
        if name in lists:
            got = playbook.snapshot(folder, [value], None) or {"lines": []}         # 全部對上的項目，再挑那一份清單的
            new = [r for r in got["lines"] if r.partition("　")[2].startswith(lists[name] + "：") and r.split("　")[0] not in skip][:last]
            if new:
                found.append((f"{value} 在推來那一刻的資源監控快照的 {lists[name]}（{name}）", new))
    return [{"id": f"N{k}", "say": say, "lines": [f"【往下一層】{say}："] + new, "found": len(new)} for k, (say, new) in enumerate(found[:limit], 1)]
