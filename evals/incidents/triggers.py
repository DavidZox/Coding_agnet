"""事件觸發（框架討論紀錄第 2 節〈第 28 步：問題改成由調度系統的事件觸發（定案）〉）：照一張表（triggers.json）從「代碼 key=value」的事件流
找出要推給 agent 調查的事件，整理成推給它的內容。比對、計次、去重、帶上相關的前一個事件是通用的；哪些事件算觸發是調度系統專用的知識，寫在表裡。

輸入是 toolkit 錄的 rosout.log 的行（`[等級] [秒.奈秒] [logger]: 訊息`），只看 logger 是 `*.event` 的行。推的那一邊先分好已知與要查的（框架討論
紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：已知是系統自己的事件——觸發的那一則、同一個對象在表裡算問題的其他事件、規則帶上的
相關事件（known），照原文附檔名與行號；要查的是表裡那一句「為什麼」（ask）；其他附上的是事件的意思（events.json，摘自系統自己的事件目錄）、為什麼
推來與對象、資料的時間範圍、對象的其他紀錄（context 找到、不在已知裡的行）。harness 拿到之後直接交辦（agent_core/pushed.py）。
"""
import json
import os
import re
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "triggers.json")
EVENTS = os.path.join(HERE, "events.json")
AFTER_SEC = 30                           # 評測的資料剪到觸發後 30 秒（系統推來的當下還沒有之後的紀錄）
CONTEXT_LINES, PER_FILE = 40, 8          # 對象的紀錄最多幾行；每一份檔案至少留幾行（離觸發最近的）
# 連續的紀錄（框架討論紀錄第 4 節〈旁觀模式的演練 第二輪〉）：同一條規則、同一個對象那一種事件停了這麼久沒再出現，下一次出現重新計次（會再觸發）；
# 同一個對象（機器人、工作項、工作包）這麼久之內的觸發算同一件事（group）
REARM_SEC, MERGE_SEC = 600, 600
MERGE_FIELDS = ("robot", "robots", "task", "package")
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


def _matches(rule, code, fields):
    return code == rule["code"] and all(fields.get(f) == v for f, v in (rule.get("where") or {}).items())


def find(lines, table=None):
    """照表找出觸發（時間順序）：同一條規則、同一個對象（key 的欄位）出現到 times 次時觸發一次，之後不再觸發——那一種事件停了 REARM_SEC 以上
    沒再出現時，下一次出現重新計次；with 帶上同一個對象之前最近的另一個事件的幾個欄位（with 記下怎麼認那一則，已知要帶上它）；ask 是規則那一句
    「為什麼」填上觸發那一行的值。"""
    table = table if table is not None else rules()
    evs = events(lines)
    counts, fired, seen, out = {}, set(), {}, []
    for i, (t, level, logger, text, code, fields) in enumerate(evs):
        for k, rule in enumerate(table):
            if not _matches(rule, code, fields):
                continue
            key = (k,) + tuple(fields.get(f, "") for f in rule.get("key", []))
            if t - seen.get(key, t) >= REARM_SEC:
                counts.pop(key, None)
                fired.discard(key)
            seen[key] = t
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
                        "ask": rule["ask"].format_map(raw),
                        "objects": {name: fields[f] for f, name in rule.get("objects", {}).items() if f in fields}, "related": related,
                        "with": {"code": w["code"], "match": w["match"], "value": fields.get(w["match"])} if w else None,
                        "follow": follow})
    return out


def group(found, window=MERGE_SEC):
    """觸發 → 一件一件的事（一件事只推一次）：同一個對象（觸發那一行 MERGE_FIELDS 的值）在 window 秒之內的觸發算同一件——第一個是推的那一個
    （head），後面的附在那一件（follow_ups：給值班的人看，不再查）；離那一件最後一個觸發超過 window 的算新的一件。沒有對象的（例：地圖讀不到）各自一件。"""
    out = []
    for trig in found:
        fields = _parse(trig["line"])[1]
        objs = {v for f in MERGE_FIELDS for v in str(fields.get(f, "")).split(",") if v}
        hit = next((g for g in reversed(out) if objs & g["objects"] and trig["time"] - g["last"] <= window), None)
        if hit:
            hit["follow_ups"].append(trig)
            hit["objects"] |= objs
            hit["last"] = trig["time"]
        else:
            out.append({"head": trig, "follow_ups": [], "objects": objs, "last": trig["time"]})
    return [{"head": g["head"], "follow_ups": g["follow_ups"]} for g in out]


def _value_rx(v):
    return re.compile(rf"(?<![\w.:/-]){re.escape(v)}(?![\w.:/-])")


def _listed(msg, vals):
    """事件那一行裡，對象只出現在名單裡（欄位的值是好幾個、用逗號接的）→ 那一行的代碼；不是回 None（對象是整個值、寫在欄位以外的都不是）。"""
    code, _, rest = msg.partition(" ")
    if not any(v in x.split(",") for _, x in _FIELD.findall(rest) if "," in x for v in vals):
        return None
    left = _FIELD.sub(lambda m: "" if "," in m.group(2) else m.group(0), rest)
    return None if any(_value_rx(v).search(left) for v in vals) else code


def context(trig, folder, limit=CONTEXT_LINES, per_file=PER_FILE, drop=None):
    """對象在這段時間的紀錄：資料夾裡每一份 .log 寫到對象（觸發的 follow 值）的行；檔名寫著對象的（例如那台機器人自己的 log）整份算。
    對象只出現在名單裡（_listed）、同一種事件重複出現的只留離觸發最近的一行，其他略過、不佔名額（例行的事件每次都把對象列在名單裡，會把早一點
    寫到對象本身的行擠掉；框架討論紀錄第 2 節〈第 2 步補兩個缺口，與第三班找出的三個通用修正（定案）〉）。照時間排，超過 limit 行時每一份檔案
    先留離觸發最近的 per_file 行、再照遠近補滿。drop(檔名, 那一行) 是 True 的不放（評測遮掉證據的版本用）。
    回傳 ([(秒, 檔名, 行號, 等級, logger, 訊息)], 略過幾行)。"""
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
    near, listed = [], set()
    for r in sorted(rows, key=lambda r: abs(r[0] - trig["time"])):
        code = _listed(r[5], trig["follow"]) if r[4].endswith(".event") else None
        if code in listed:
            continue
        listed |= {code} - {None}
        near.append(r)
    keep = set()
    for fn in {r[1] for r in near}:
        keep.update([r for r in near if r[1] == fn][:per_file])
    for r in near:
        if len(keep) >= limit:
            break
        keep.add(r)
    return sorted(keep), len(rows) - len(near)


def explain(codes, path=EVENTS):
    """事件的意思（events.json，摘自系統自己的事件目錄）：[(代碼, 等級, 欄位, 什麼時候寫)]，沒收的代碼略過。"""
    with open(path, encoding="utf-8") as f:
        table = json.load(f)["codes"]
    return [(c, table[c]["level"], table[c]["fields"], table[c]["meaning"]) for c in codes if c in table]


def _span(folder, tz):
    """資料夾裡紀錄的時間範圍（rosout.log 的第一行與最後一行）。"""
    with open(os.path.join(folder, "rosout.log"), encoding="utf-8") as f:
        stamps = [float(m.group(2)) for m in map(_LINE.fullmatch, f.read().split("\n")) if m]
    return [datetime.fromtimestamp(s, tz).strftime("%H:%M:%S") for s in (stamps[0], stamps[-1])]


def known(trig, rows, table=None):
    """已知（context 的行裡挑）：觸發的那一則、同一個對象在表裡算問題的其他事件（代碼與 where 對得上；例行的警告表裡本來就不算）、規則帶上的
    相關事件（with）——都是系統自己的事件（*.event），程式找得到、確定是事實。"""
    table = table if table is not None else rules()
    w, out = trig.get("with"), []
    for r in rows:
        if not r[4].endswith(".event"):
            continue
        code, fields = _parse(r[5])
        if ((abs(r[0] - trig["time"]) < 1e-6 and r[5] == trig["line"]) or any(_matches(rule, code, fields) for rule in table)
                or (w and code == w["code"] and fields.get(w["match"]) == w["value"])):
            out.append(r)
    return out


def push(trig, tz, folder, drop=None):
    """推給 agent 的內容：{"event": 推來的那一行, "ask": 要查的那一題, "known": [已知的每一行], "facts": 其他附上的（文字）}。已知照原文、附檔名:行號；
    drop 只拿掉其他附上的紀錄（評測遮掉證據的版本；已知是系統自己的事件，程式一定讀得到）。"""
    at = datetime.fromtimestamp(trig["time"], tz)
    line = lambda r: f"{r[1]}:{r[2]}　{datetime.fromtimestamp(r[0], tz).strftime('%H:%M:%S.%f')[:-3]} [{r[3]}] {r[4]}：{r[5]}"
    have = known(trig, context(trig, folder)[0])
    near, listed = context(trig, folder, drop=drop)
    others = [r for r in near if r not in have]
    objs = "、".join(f"{k} {v}" for k, v in {**trig["objects"], **trig["related"]}.items())
    codes = [trig["code"]] + sorted({_parse(r[5])[0] for r in have + others if r[4].endswith(".event")} - {trig["code"]})
    start, end = _span(folder, tz)
    facts = "\n".join(
        [f"【為什麼推來】{trig['label']}；對象：{objs}", f"【資料的時間範圍】資料夾裡的紀錄從 {start} 到 {end}", "【事件的意思】（摘自調度系統的事件目錄）"]
        + [f"- {c}（{lv}；欄位 {fl}）：{mn}" for c, lv, fl, mn in explain(codes)]
        + ["", f"【對象在這段時間的其他紀錄】（程式從資料夾裡每一份紀錄找出寫到對象、不在已知裡的行，照時間排；共 {len(others)} 行"
               + (f"；對象只出現在名單裡、同一種事件重複出現的只留離推來最近的一行，略過 {listed} 行" if listed else "") + "）"]
        + [line(r) for r in others])
    return {"event": f"{at.strftime('%Y-%m-%d %H:%M:%S')} {trig['logger']}：{trig['line']}", "ask": trig["ask"],
            "known": [line(r) for r in have], "facts": facts}
