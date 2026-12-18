"""資料地圖（框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 1 步）：系統有哪些東西、記在哪、欄位的意思、跟誰有關——一個系統一份 OKF 文件
（skills_system/<MAPS_DIRNAME>/<系統>.md，開頭是 OKF 的 frontmatter），一種東西一節（`## 名稱`），每一節幾行「- 標籤：內容」（LABELS）。
系統專用的知識只寫在地圖；這裡是通用的骨架：讀地圖（寫錯的地方指出哪一節）。程式用到的：追蹤與流程卡照「關係」把紀錄串到對象
（flowcards.py）；系統推來的事件照「影響」列推來之前改了什麼（changes）。「種類」「同一次」（事件的哪幾個欄位是同一次處理的編號；
自我測試照調度系統的事件字典核對）、「依據」與給人看的 `# ` 那幾節是說明，程式不用（2026-12-18 找原因的列猜測收起來，doc/收起來的部分.md）。
什麼情況是什麼原因寫在手冊（playbook.py），不在這裡。
變更與設定（框架討論紀錄第 4 節〈補知識拓樸：變更與設定〉）：資料可以是指定的那幾行——指定代碼的事件（「事件 代碼、代碼」，例如改設定、重新啟動的
紀錄），或 log 裡含某些字的行（「log 裡含「字」、「字」的那幾行」，只記在車自己的 log 的變更）；「影響」寫這一節管哪幾種事件的行為——
推來的是那幾種事件時，程式一開始就列那一節推來之前的紀錄與設定頁現在的值（changes，放進已知；框架討論紀錄第 4 節〈f4 量完之後〉）。
"""
import json
import os
import re

from . import playbook
from .config import MAPS_DIRNAME, RESOURCES_SNAPSHOT

LABELS = ("是什麼", "查法", "資料", "欄位", "種類", "關係", "影響", "同一次", "依據")
NEEDED = ("是什麼", "查法", "資料")
EVENTS = "事件"
_CODE = re.compile(r"[A-Z][A-Z0-9_]+$")                         # 一個事件代碼（playbook.event_of 認的那種）
_LOG = re.compile(r"\{([^{}]+)\} 的 log$")
_WORDS = re.compile(r"log 裡含((?:「[^」]+」、?)+)的那幾行$")
_WORD = re.compile(r"「([^」]+)」")
_LIST = re.compile(r"[A-Za-z_]\w*$")
_RELATION = re.compile(r"(.+?) → (\S+)$")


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
    """查法寫著設定頁（/api/<名稱>）、紀錄資料夾裡有 <名稱>.json（推來那一刻的；上線時改讀系統的 API）→ 已知的行：
    有 sections 的（系統參數頁）列推來那種事件的程式（who）的參數；有 switches 的（自動調度分頁）列開著的開關與數字。資源快照（RESOURCES_SNAPSHOT）不是設定頁，不列。"""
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
