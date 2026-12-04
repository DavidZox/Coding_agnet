"""事件觸發（框架討論紀錄第 2 節〈第 28 步：問題改成由調度系統的事件觸發（定案）〉）：照一張表（triggers.json）從「代碼 key=value」的事件流
找出要推給 agent 調查的事件，整理成推給它的內容。比對、計次、去重、帶上相關的前一個事件是通用的；哪些事件算觸發是調度系統專用的知識，寫在表裡。

輸入是 toolkit 錄的 rosout.log 的行（`[等級] [秒.奈秒] [logger]: 訊息`），只看 logger 是 `*.event` 的行。
"""
import json
import os
import re
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "triggers.json")
BEFORE_SEC, AFTER_SEC = 300, 30          # 推給 agent 的時間範圍：觸發前 5 分鐘到觸發後 30 秒（評測的資料也剪到觸發後 30 秒）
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
            related = {}
            w = rule.get("with")
            if w:
                prev = next((e for e in reversed(evs[:i]) if e[4] == w["code"] and e[5].get(w["match"]) == fields.get(w["match"])), None)
                related = {name: prev[5][f] for f, name in w["fields"].items() if prev and f in prev[5]}
            out.append({"time": t, "level": level, "logger": logger, "line": text, "code": code, "label": rule["label"],
                        "objects": {name: fields[f] for f, name in rule.get("objects", {}).items() if f in fields}, "related": related})
    return out


def prompt(trig, tz):
    """推給 agent 的內容：觸發的那一行（原文）、為什麼觸發、對象、要看的時間範圍；要回答原因（附出處）與處理建議。"""
    at = datetime.fromtimestamp(trig["time"], tz)
    objs = "、".join(f"{k} {v}" for k, v in {**trig["objects"], **trig["related"]}.items())
    start, end = (at - timedelta(seconds=BEFORE_SEC)).strftime("%H:%M:%S"), (at + timedelta(seconds=AFTER_SEC)).strftime("%H:%M:%S")
    return (f"【調度系統推來的事件】{at.strftime('%Y-%m-%d %H:%M:%S')} {trig['logger']}：{trig['line']}\n"
            f"（{trig['label']}；對象：{objs}）\n"
            f"請查這件事：1. 原因（附出處） 2. 處理建議。那段時間的紀錄在目前的資料夾，從 {start} 看到 {end}。")
