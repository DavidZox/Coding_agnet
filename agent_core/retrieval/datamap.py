"""資料地圖（框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 1 步）：系統有哪些東西、記在哪、欄位的意思、跟誰有關——一個領域一份 OKF 文件
（skills_system/<領域>/<MAP_NAME>，開頭是 OKF 的 frontmatter），一種東西一節（`## 名稱`），每一節幾行「- 標籤：內容」（LABELS）；
讀法是知識文件通用的那一份（knowledge.py），這裡只寫地圖自己的標籤與核對。
系統專用的知識只寫在地圖；這裡是通用的骨架：讀地圖（寫錯的地方指出哪一節）。程式用到的：追蹤與流程卡照「關係」把紀錄串到對象
（flowcards.py）；人問一個對象出了什麼事時照「影響」列那一筆之前改了什麼（changes）。「種類」「同一次」（事件的哪幾個欄位是同一次處理的編號；
自我測試照調度系統的事件字典核對）、「依據」與給人看的 `# ` 那幾節是說明，程式不用（2026-12-18 找原因的列猜測收起來，doc/收起來的部分.md）。
什麼情況是什麼原因寫在手冊（playbook.py），不在這裡。
變更與設定（框架討論紀錄第 4 節〈補知識拓樸：變更與設定〉）：資料可以是指定的那幾行——指定代碼的事件（「事件 代碼、代碼」，例如改設定、重新啟動的
紀錄），或 log 裡含某些字的行（「log 裡含「字」、「字」的那幾行」：事件紀錄裡原文含這些字的）；「影響」寫這一節管哪幾種事件的行為——
問的那一筆是那幾種事件時，程式一開始就列那一節那一筆之前的紀錄（changes，放進已知；框架討論紀錄第 4 節〈f4 量完之後〉；讀法是技能 event_log 的 reader.select）。
"""
import re

from . import eventdb
from ..common import knowledge
from ..common.config import EVENT_READ_ROWS, MAP_NAME

LABELS = ("是什麼", "查法", "資料", "欄位", "種類", "關係", "影響", "同一次", "依據")
NEEDED = ("是什麼", "查法", "資料")
EVENTS = "事件"
_CODE = re.compile(r"[A-Z][A-Z0-9_]+$")                         # 一個事件代碼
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
    _, found = knowledge.sections(text, LABELS)                # 開頭、一件一節、標籤寫錯的指出哪一節：通用的讀法
    nodes = [{"name": s["name"], "lines": s["lines"]} for s in found]
    problems = [f"{path}〈{s['name']}〉：{b}" for s in found for b in s["bad"]]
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


def _picked(node, reader, ev):
    """這一節的紀錄、問的那一筆之前（含）：指定代碼的事件，或原文含某些字的行——每一種代碼、每一段字各讀最後 EVENT_READ_ROWS 筆（常記的那幾種
    不會把少記的擠掉），合起來照時間（eventdb.ordered）、不重複。"""
    src, got = node["source"] or {}, {}
    for code in src.get("codes") or []:
        got.update((r["id"], r) for r in reader.select(codes=[code], upto=ev, last=EVENT_READ_ROWS))
    for word in src.get("words") or []:
        got.update((r["id"], r) for r in reader.select(word=word, upto=ev, last=EVENT_READ_ROWS))
    return eventdb.ordered(got.values())


def load(base):
    """每個領域的地圖（skills_system/<領域>/<MAP_NAME>）→ ([(是哪一份, 節)], [寫錯的地方（附是哪一份）])。"""
    maps, problems = [], []
    for fn, text in knowledge.files(base, MAP_NAME):
        nodes, bad = parse(text, fn)
        maps.append((fn, nodes))
        problems += bad
    return maps, problems


# ---------------------------------------------------------------- 這一筆之前改了什麼（框架討論紀錄第 4 節〈f4 量完之後〉，2026-12-15 定案）
def _items(fields):
    """一則事件的 changes 列了好幾個「參數:值」（整頁存檔）→ [(參數, 值)]；只有一個或沒有是 None（照原文給）。"""
    parts = [p.partition(":") for p in str(fields.get("changes") or "").split(",") if ":" in p]
    return [(k, v) for k, _, v in parts] if len(parts) > 1 else None


def _record(rec, earlier, who):
    """那一節的一筆紀錄 → 已知的一行（eventdb.line）；整頁存檔的只列跟前一次存檔（同一種代碼）不一樣的參數（寫成「舊→新」），沒有前一次時列記這一筆的程式
    （who）的參數，後面寫出整頁幾個、列了幾個。"""
    text = eventdb.line(rec)
    items = _items(rec["fields"])
    if not items:
        return text
    prev = next((x for x in reversed(earlier) if x["code"] == rec["code"] and _items(x["fields"])), None)
    if prev:
        old = dict(_items(prev["fields"]))
        keep = [(k, f"{old[k]}→{v}" if k in old else v) for k, v in items if old.get(k) != v]     # 改之前→改之後
        note = f"整頁存檔 {len(items)} 個參數，跟前一次存檔（{eventdb.ref(prev)}）不一樣的 {len(keep)} 個"
    else:
        keep = [(k, v) for k, v in items if who and k.split(".")[0] == who]
        note = f"整頁存檔 {len(items)} 個參數，沒有前一次存檔可以比，列記這一筆的程式（{who or '看不出來'}）的 {len(keep)} 個"
    return re.sub(r"changes=\S+", lambda _: "changes=" + (",".join(f"{k}:{v}" for k, v in keep) or "（略）"), text, count=1) + f"（{note}）"


def changes(base, reader, ev, last, given=()):
    """這一筆之前改了什麼：問的那一筆（事件資料庫的一筆紀錄）是哪一種事件（代碼），地圖「影響」寫著它的節（管這種事件的變更與設定），那一筆之前每一節的
    最後 last 筆紀錄（_record：整頁存檔的只列改了的）→ 已知的行：第一行「【這一筆之前改了什麼】…」，接著每一節的行（編號 N　內容），最後一行寫那一筆之前
    沒有紀錄的節。given：已經在已知裡的出處（編號 N），不再列。沒有地圖、沒有節管它是空的。記這一筆的程式＝那一筆的 node 的第一段（例：registry.event → registry）。"""
    code = ev["code"]
    maps, _ = load(base)
    governing = [n for _, ns in maps for n in ns if code and code in n["affects"]]
    if not governing:
        return []
    who = str(ev.get("node") or "").split(".")[0] or None
    lines, empty = [], []
    for n in governing:
        mine = _picked(n, reader, ev)
        got = [_record(r, mine[:k], who) for k, r in enumerate(mine) if k >= len(mine) - last and eventdb.ref(r) not in set(given)]
        if got:
            lines += got
        elif not mine:
            empty.append(n["name"])
    if not lines and not empty:
        return []
    names = "〉〈".join(n["name"] for n in governing)
    return ([f"【這一筆之前改了什麼】{code} 照資料地圖的「影響」歸〈{names}〉管；程式查的這一筆之前這幾節的紀錄（每一節最後 {last} 筆）："]
            + lines + ([f"這一筆之前沒有紀錄：〈{'〉〈'.join(empty)}〉"] if empty else []))
