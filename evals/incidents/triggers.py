"""事件觸發（框架討論紀錄第 2 節〈第 28 步：問題改成由調度系統的事件觸發（定案）〉）：照一張表（triggers.json）從「代碼 key=value」的事件流
找出要推給 agent 調查的事件，整理成推給它的內容。比對、計次、去重、帶上相關的前一個事件是通用的；哪些事件算觸發是調度系統專用的知識，寫在表裡。

輸入是 toolkit 錄的 rosout.log 的行（`[等級] [秒.奈秒] [logger]: 訊息`），只看 logger 是 `*.event` 的行。推的內容除了觸發的那一行，程式另外帶上
兩樣事實（框架討論紀錄第 2 節〈第 28 步：推的內容由程式帶上系統的背景（定案）〉）：事件的意思（events.json，摘自系統自己的事件目錄）與對象在這段
時間的紀錄（context：資料夾裡每一份 log 寫到對象的行，照時間排、附檔名與行號）。事實放在要求後面、harness 認的標記（agent_core.config 的
PUSHED_FACTS_MARK）之後：不算進交辦的「每一段都要放進一欄」（〈第 28 步：第六次量之後（定案）〉）。
"""
import json
import os
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from agent_core.config import PUSHED_FACTS_MARK   # noqa: E402  （harness 認的標記：之後是附上的事實，不是要求）
TABLE = os.path.join(HERE, "triggers.json")
EVENTS = os.path.join(HERE, "events.json")
AFTER_SEC = 30                           # 評測的資料剪到觸發後 30 秒（系統推來的當下還沒有之後的紀錄）
CONTEXT_LINES, PER_FILE = 40, 8          # 對象的紀錄最多幾行；每一份檔案至少留幾行（離觸發最近的）
_LINE = re.compile(r"\[([^\]]*)\] \[(\d+(?:\.\d+)?)\] \[([^\]]*)\]:(?: (.*))?")
_FIELD = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S*)')


def rules(path=TABLE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["rules"]


def _parse(text):
    code, _, rest = text.partition(" ")
    return code, {k: (json.loads(v) if v.startswith('"') else v) for k, v in _FIELD.findall(rest)}


def events(lines):
    """rosout.log 的行 → [(秒, 等級, logger, 原文, 代碼, 欄位)]，只有 *.event 的行。"""
    out = []
    for ln in lines:
        m = _LINE.fullmatch(ln.rstrip("\n"))
        if m and m.group(3).endswith(".event") and m.group(4):
            out.append((float(m.group(2)), m.group(1), m.group(3), m.group(4), *_parse(m.group(4))))
    return out


def find(lines, table=None):
    """照表找出觸發（時間順序）：同一條規則、同一個對象（key 的欄位）出現到 times 次時觸發一次，之後不再觸發；with 帶上同一個對象之前最近的
    另一個事件的幾個欄位。"""
    table = table if table is not None else rules()
    evs = events(lines)
    counts, fired, out = {}, set(), []
    for i, (t, level, logger, text, code, fields) in enumerate(evs):
        for k, rule in enumerate(table):
            if code != rule["code"] or any(fields.get(f) != v for f, v in (rule.get("where") or {}).items()):
                continue
            key = (k,) + tuple(fields.get(f, "") for f in rule.get("key", []))
            counts[key] = counts.get(key, 0) + 1
            if key in fired or counts[key] < rule.get("times", 1):
                continue
            fired.add(key)
            related, raw = {}, dict(fields)
            w = rule.get("with")
            if w:
                prev = next((e for e in reversed(evs[:i]) if e[4] == w["code"] and e[5].get(w["match"]) == fields.get(w["match"])), None)
                related = {name: prev[5][f] for f, name in w["fields"].items() if prev and f in prev[5]}
                raw.update({f: prev[5][f] for f in w["fields"] if prev and f in prev[5]})
            follow = sorted({v for f in rule.get("follow", []) for v in str(raw.get(f, "")).split(",") if v})
            out.append({"time": t, "level": level, "logger": logger, "line": text, "code": code, "label": rule["label"],
                        "objects": {name: fields[f] for f, name in rule.get("objects", {}).items() if f in fields}, "related": related,
                        "follow": follow})
    return out


def _value_rx(v):
    return re.compile(rf"(?<![\w.:/-]){re.escape(v)}(?![\w.:/-])")


def context(trig, folder, limit=CONTEXT_LINES, per_file=PER_FILE, drop=None):
    """對象在這段時間的紀錄：資料夾裡每一份 .log 寫到對象（觸發的 follow 值）的行；檔名寫著對象的（例如那台機器人自己的 log）整份算。照時間排，
    超過 limit 行時每一份檔案先留離觸發最近的 per_file 行、再照遠近補滿。drop(檔名, 那一行) 是 True 的不放（評測遮掉證據的版本用）。
    回傳 [(秒, 檔名, 行號, 等級, logger, 訊息)]。"""
    pats = [_value_rx(v) for v in trig["follow"]]
    rows = []
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".log"):
            continue
        own = any(re.search(rf"(?<![A-Za-z0-9]){re.escape(v)}(?![A-Za-z0-9])", fn[:-4]) for v in trig["follow"])
        with open(os.path.join(folder, fn), encoding="utf-8", errors="replace") as f:
            for i, ln in enumerate(f.read().split("\n"), 1):
                m = _LINE.fullmatch(ln)
                if m and (own or any(p.search(m.group(4) or "") for p in pats)) and not (drop and drop(fn, ln)):
                    rows.append((float(m.group(2)), fn, i, m.group(1), m.group(3), m.group(4) or ""))
    near = sorted(rows, key=lambda r: abs(r[0] - trig["time"]))
    keep = set()
    for fn in {r[1] for r in rows}:
        keep.update([r for r in near if r[1] == fn][:per_file])
    for r in near:
        if len(keep) >= limit:
            break
        keep.add(r)
    return sorted(keep)


def explain(codes, path=EVENTS):
    """事件的意思（events.json，摘自系統自己的事件目錄）：[(代碼, 等級, 欄位, 什麼時候寫)]，沒收的代碼略過。"""
    with open(path, encoding="utf-8") as f:
        table = json.load(f)["codes"]
    return [(c, table[c]["level"], table[c]["fields"], table[c]["meaning"]) for c in codes if c in table]


def _locate(trig, folder):
    """觸發的那一行在資料夾裡的位置（rosout.log:行號）；找不到回空字串。推的內容寫明，harness 才分得出「另一份紀錄」（框架討論紀錄第 2 節
    〈第 28 步：先查再回答量完之後（定案）〉）。"""
    with open(os.path.join(folder, "rosout.log"), encoding="utf-8") as f:
        for i, ln in enumerate(f.read().split("\n"), 1):
            m = _LINE.fullmatch(ln)
            if m and abs(float(m.group(2)) - trig["time"]) < 1e-6 and (m.group(4) or "") == trig["line"]:
                return f"rosout.log:{i}"
    return ""


def _span(folder, tz):
    """資料夾裡紀錄的時間範圍（rosout.log 的第一行與最後一行）。"""
    with open(os.path.join(folder, "rosout.log"), encoding="utf-8") as f:
        stamps = [float(m.group(2)) for m in map(_LINE.fullmatch, f.read().split("\n")) if m]
    return [datetime.fromtimestamp(s, tz).strftime("%H:%M:%S") for s in (stamps[0], stamps[-1])]


def prompt(trig, tz, folder, drop=None):
    """推給 agent 的內容：要求在前——觸發的那一行（原文，附它在哪裡：rosout.log:行號）、要回答原因（附出處）與處理建議、資料的時間範圍；PUSHED_FACTS_MARK 之後是
    程式附上的事實——為什麼推來與對象、事件的意思、對象在這段時間的紀錄（harness 不把它當成要求，整則照樣交給領域 session）。drop 照 context。"""
    at = datetime.fromtimestamp(trig["time"], tz)
    objs = "、".join(f"{k} {v}" for k, v in {**trig["objects"], **trig["related"]}.items())
    lines = context(trig, folder, drop=drop)
    codes = [trig["code"]] + sorted({_parse(r[5])[0] for r in lines if r[4].endswith(".event")} - {trig["code"]})
    start, end = _span(folder, tz)
    return "\n".join(
        [f"【調度系統推來的事件】{at.strftime('%Y-%m-%d %H:%M:%S')} {trig['logger']}：{trig['line']}"
         + (f"（{loc}）" if (loc := _locate(trig, folder)) else ""),
         f"請查這件事：1. 原因（附出處） 2. 處理建議。資料夾裡的紀錄從 {start} 到 {end}。",
         "", f"{PUSHED_FACTS_MARK}（程式整理的，可以直接引用）", f"【為什麼推來】{trig['label']}；對象：{objs}",
         "【事件的意思】（摘自調度系統的事件目錄）"]
        + [f"- {c}（{lv}；欄位 {fl}）：{mn}" for c, lv, fl, mn in explain(codes)]
        + ["", f"【對象在這段時間的紀錄】（程式從資料夾裡每一份紀錄找出寫到對象的行，照時間排；共 {len(lines)} 行）"]
        + [f"{fn}:{i}　{datetime.fromtimestamp(s, tz).strftime('%H:%M:%S.%f')[:-3]} [{lv}] {lg}：{msg}" for s, fn, i, lv, lg, msg in lines])
