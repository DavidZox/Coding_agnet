"""排查手冊——領域手冊的「推來的事件」那一部分（框架討論紀錄第 2 節〈第 28 步：排查手冊的初稿（定案）〉、〈領域手冊〉）：人問一個對象出了什麼事時照手冊查
（agent_core/background/asked.py、技能 handbook_check；系統推來的事件原本也照它查，2026-12-27 收起來，標題沿用）。內容只在手冊——一個領域一份、人看得懂的 .md（skills_system/<領域>/<HANDBOOK_NAME>），一類事件一節，每一節一張查法表、一張建議表，
寫法寫在手冊的開頭。這裡是通用的骨架：讀手冊、找到跟推來的事件對得上的那一節、照查法表一列一列在資料夾的 log 裡挑行（key=value 的事件照代碼與
欄位、對象自己的 log 照檔名）、記下每一步查到的行或「查過、沒有」、照建議表挑出對得上的做法。哪一類事件該查哪裡（系統專用的知識）只寫在手冊裡。
查到的行照「檔名:行號　時間 [等級] logger：訊息」寫，由 agent_core/background/asked.py 加進已知；建議表有條件的那幾列對上了
＝手冊查到原因（settled）：原因由程式照手冊說，AI 只寫處理建議；沒對上就照實說系統的紀錄只到這裡、交給值班的人（系統沒記的原因不補）。
建議表也可以寫四欄（查到｜種類｜建議｜怎麼做；框架討論紀錄第 4 節〈建議帶著 AI 去查與做（草案）〉）：種類是「做」（處理的做法）、「查（固定）」（下一步查哪裡，
怎麼做跟查法表的「查哪裡」同一種寫法，程式直接查）或「查（開放）」（方向寫好、怎麼查交給 AI：範圍、查到、最多幾步、技能）；舊的兩欄都讀成「做」。
照手冊查完另外回有編號的選項（options：S1、S2…）；給人看的建議與 settled 只看「做」。
"""
import json
import os
import re
from datetime import datetime

from . import handbook
from ..common import knowledge
from ..common.config import HANDBOOK_NAME

LOOK_HEAD = "【固定查法】"          # look 查到的第一行的標題：程式全部先查的「查（固定）」
_LINE = re.compile(r"\[([^\]]*)\] \[(\d+(?:\.\d+)?)\] \[([^\]]*)\]:(?: (.*))?")      # toolkit 錄的 log 一行
_EVENT = re.compile(r"([A-Z][A-Z0-9_]+)((?: \w+=(?:\"(?:[^\"\\]|\\.)*\"|\S*))*)\s*$")
_FIELD = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S*)')
_SLOT = re.compile(r"\{([^{}]+)\}")
_EVENTS_CELL = re.compile(r"事件 ([A-Z0-9_、]+)$")
_LAST = re.compile(r"最後 (\d+) (筆|行)$")
_LOG_CELL = re.compile(r"\{([^{}]+)\} 的 log$")
_COND_VALUE = re.compile(r"(\S+?)\.(\w+)=(.+)$")
_COND_STATE = re.compile(r"(\S+) (查到|沒有)$")
STEP_HEAD = ["#", "查什麼", "查哪裡", "只在這時候查", "記下"]
ADVICE_HEAD = ["查到", "建議的做法"]                  # 舊的兩欄：都是「做」
OPTION_HEAD = ["查到", "種類", "建議", "怎麼做"]
KINDS = ("做", "查（固定）", "查（開放）")
_STEPS_MAX = re.compile(r"最多 (\d+) 步$")
DO_PARTS = ("動手前", "步驟", "做完核對", "復原")


def _fields(rest):
    return {k: (json.loads(v) if v.startswith('"') else v) for k, v in _FIELD.findall(rest)}


def event_of(text):
    """一行事件的訊息（「代碼 key=value…」，前面可以有時間與 logger，例如推來的那一行；toolkit 錄的原文「[等級] [秒] [logger]: 訊息」也可以，
    例如工具讀到、回答引用的行）→ (代碼, {欄位: 值})；不是事件回 (None, {})。只有訊息、整行就是事件的照整行認（欄位的值裡可能有全形冒號，
    例：error=寫不進：OperationalError），不是的才去掉第一個全形冒號之前的時間與 logger。"""
    raw = _LINE.fullmatch(text.strip())
    body = (raw.group(4) or "") if raw else text.strip() if _EVENT.match(text.strip()) else text.split("：", 1)[-1].strip()
    m = _EVENT.match(body)
    return (m.group(1), _fields(m.group(2))) if m else (None, {})


# ---------------------------------------------------------------- 讀手冊
def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _cond(text, where):
    """「①.kind=static、same」「② 查到」「② 沒有」（好幾個用「，」隔開）→ {"①.kind": [值], "②": "found"}；寫錯丟 ValueError。"""
    out = {}
    for part in [p.strip() for p in text.split("，") if p.strip()]:
        m, s = _COND_VALUE.match(part), _COND_STATE.match(part)
        if m:
            out[f"{m.group(1)}.{m.group(2)}"] = m.group(3).split("、")
        elif s:
            out[s.group(1)] = "found" if s.group(2) == "查到" else "none"
        else:
            raise ValueError(f"{where}：條件「{part}」看不懂（寫 ①.欄位=值、值，或 ① 查到、① 沒有）")
    return out


def _source(text, where):
    """查哪裡 → {"code": [代碼], "where": {欄位: 值}, "last": N} 或 {"log": "{對象}", "last": N}；寫錯丟 ValueError。"""
    parts = [p.strip() for p in text.split("，")]
    last = _LAST.match(parts[-1]) if len(parts) > 1 else None
    head = parts[0]
    if last and _EVENTS_CELL.match(head) and last.group(2) == "筆":
        where_ = {}
        for p in parts[1:-1]:
            if "=" not in p:
                raise ValueError(f"{where}：「{p}」不是 欄位=值")
            k, v = p.split("=", 1)
            where_[k.strip()] = v.strip()
        return {"code": _EVENTS_CELL.match(head).group(1).split("、"), "where": where_, "last": int(last.group(1))}
    if last and _LOG_CELL.match(head) and len(parts) == 2 and last.group(2) == "行":
        return {"log": "{" + _LOG_CELL.match(head).group(1) + "}", "last": int(last.group(1))}
    raise ValueError(f"{where}：查哪裡「{text}」看不懂（寫 事件 代碼、代碼，欄位=值，最後 N 筆；或 {{對象}} 的 log，最後 N 行）")


def _labeled(text, labels, where):
    """「標籤：內容；標籤：內容」→ {標籤: 內容}；標籤不在 labels 裡丟 ValueError。"""
    out = {}
    for part in [p.strip() for p in text.split("；") if p.strip()]:
        label, sep, body = part.partition("：")
        if not sep or label.strip() not in labels or not body.strip():
            raise ValueError(f"{where}：「{part}」看不懂（寫 {'、'.join(f'{x}：…' for x in labels)}，用「；」隔開）")
        out[label.strip()] = body.strip()
    return out


def _open(text, where):
    """查（開放）的怎麼做：「範圍：…；查到：代碼、欄位=值、字；最多 N 步；技能：名稱、名稱」→ {scope, found, max, skills}；寫錯丟 ValueError。"""
    parts = [p.strip() for p in text.split("；") if p.strip()]
    steps = [p for p in parts if _STEPS_MAX.match(p)]
    rest = _labeled("；".join(p for p in parts if not _STEPS_MAX.match(p)), ("範圍", "查到", "技能"), where)
    if len(steps) != 1 or set(rest) != {"範圍", "查到", "技能"}:
        raise ValueError(f"{where}：查（開放）要寫 範圍：…；查到：…；最多 N 步；技能：…")
    return {"scope": rest["範圍"], "found": [x.strip() for x in rest["查到"].split("、") if x.strip()],
            "max": int(_STEPS_MAX.match(steps[0]).group(1)), "skills": [x.strip() for x in rest["技能"].split("、") if x.strip()]}


def _option(r, where):
    """建議表的一列（四欄）→ {when, kind, say, 怎麼做照種類讀好的}；寫錯丟 ValueError。"""
    when, kind, say, how = r
    if kind not in KINDS:
        raise ValueError(f"{where}：種類「{kind}」看不懂（寫 {'、'.join(KINDS)}）")
    opt = {"when": None if when == "其他" else _cond(when, where), "kind": kind, "say": say}
    if kind == "查（固定）":
        opt["source"] = _source(how, where)
    elif kind == "查（開放）":
        opt["open"] = _open(how, where)
    else:
        opt["do"] = _labeled(how, DO_PARTS, where) if how else {}
    return opt


def _applies(text, where, label="適用"):
    out = []
    for part in [p.strip() for p in text.split("；") if p.strip()]:
        code, *pairs = part.split()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]+", code) or any("=" not in p for p in pairs):
            raise ValueError(f"{where}：{label}「{part}」看不懂（寫 代碼 欄位=值）")
        out.append({"code": code, "where": dict(p.split("=", 1) for p in pairs)})
    return out


def parse(text, path=""):
    """一份手冊 → ([一節一個 {"title", "applies", "explain", "ends", "steps", "advice", "path"}], [寫錯的地方])。explain：「- 說明：」那一行；
    ends：「- 結束：」那一行（選填，寫法同適用：這一類事件結束時記的代碼與欄位；人問的時候程式照它算每一次多久結束，agent_core/background/asked.py）。
    同一本手冊的「人問的事」那幾節（handbook.py）跳過。"""
    books, problems = [], []
    for block in re.split(r"(?m)^## ", text)[1:]:
        lines = re.split(r"(?m)^# ", block)[0].split("\n")          # `# ` 開頭的是給人看的（寫法）：一節到那裡為止
        title = lines[0].strip()
        if any(ln.startswith(handbook.MARK) for ln in lines):
            continue
        try:
            book = {"title": title, "path": path, "applies": [], "explain": "", "ends": [], "steps": [], "advice": []}
            tables, cur = [], []
            for ln in lines[1:]:
                if ln.startswith("- 適用："):
                    book["applies"] = _applies(ln[len("- 適用："):], f"〈{title}〉")
                if ln.startswith("- 結束："):
                    book["ends"] = _applies(ln[len("- 結束："):], f"〈{title}〉", "結束")
                if ln.startswith("- 說明："):
                    book["explain"] = ln[len("- 說明："):].strip()
                if ln.startswith("|"):
                    cur.append(_cells(ln))
                elif cur:
                    tables.append(cur)
                    cur = []
            if cur:
                tables.append(cur)
            for table in tables:
                head, rows = table[0], [r for r in table[1:] if not all(set(c) <= set("-: ") for c in r)]
                if head == STEP_HEAD:
                    for r in rows:
                        where = f"〈{title}〉查法第 {r[0]} 列"
                        if len(r) != len(STEP_HEAD) or not r[0]:
                            raise ValueError(f"{where}：要有 {len(STEP_HEAD)} 欄")
                        book["steps"].append({"id": r[0], "say": r[1], **_source(r[2], where), "if": _cond(r[3], where),
                                              "take": [t.strip() for t in r[4].split("、") if t.strip()]})
                elif head == ADVICE_HEAD:
                    for r in rows:
                        where = f"〈{title}〉建議「{r[0]}」"
                        if len(r) != len(ADVICE_HEAD):
                            raise ValueError(f"{where}：要有 2 欄")
                        book["advice"].append({"when": None if r[0] == "其他" else _cond(r[0], where), "kind": "做", "say": r[1], "do": {}})
                elif head == OPTION_HEAD:
                    for r in rows:
                        where = f"〈{title}〉建議「{r[0]}」"
                        if len(r) != len(OPTION_HEAD):
                            raise ValueError(f"{where}：要有 {len(OPTION_HEAD)} 欄")
                        book["advice"].append(_option(r, where))
                else:
                    raise ValueError(f"〈{title}〉有一張表的欄位不是查法（{'｜'.join(STEP_HEAD)}）也不是建議（{'｜'.join(ADVICE_HEAD)}，"
                                     f"或 {'｜'.join(OPTION_HEAD)}）")
            if not book["applies"] or not book["steps"] or not book["advice"]:
                raise ValueError(f"〈{title}〉要有「- 適用：」、查法表與建議表")
            books.append(book)
        except ValueError as e:
            problems.append(str(e))
    return books, problems


def load(base):
    """每個領域的手冊（skills_system/<領域>/<HANDBOOK_NAME>）的每一節 → ([節], [寫錯的地方（附是哪一份）])。"""
    books, problems = [], []
    for fn, text in knowledge.files(base, HANDBOOK_NAME):
        got, bad = parse(text, fn)
        books += got
        problems += [f"{fn}：{p}" for p in bad]
    return books, problems


# ---------------------------------------------------------------- 照手冊查
def _hit(value, want):
    if isinstance(want, list):
        return any(_hit(value, w) for w in want)
    return value == want or (isinstance(value, str) and want in value.split(","))


def matches(book, code, fields):
    return any(a["code"] == code and all(_hit(fields.get(k, ""), v) for k, v in a["where"].items()) for a in book["applies"])


def _fill(text, values):
    """{名稱} 換成值；有一個值不在 → None。"""
    if any(s not in values for s in _SLOT.findall(text)):
        return None
    return _SLOT.sub(lambda m: str(values[m.group(1)]), text)


def _fill_source(src, values):
    """查哪裡的 {名稱} 換成值 → 新的 {code, where, last} 或 {log, last}；有一個值不在 → None。"""
    out = {k: v for k, v in src.items() if k in ("code", "last")}
    if "log" in src:
        who = _fill(src["log"], values)
        if who is None:
            return None
        out["log"] = who
    else:
        where = {f: _fill(v, values) for f, v in src["where"].items()}
        if any(v is None for v in where.values()):
            return None
        out["where"] = where
    return out


def _select(src, rows, t0):
    """一個查哪裡（值都填好了）→ 推來的那一刻之前（含）對得上的最後 N 筆／行：[(那一行, 代碼, 欄位)]（對象自己的 log 沒有代碼與欄位）。"""
    if "log" in src:
        who = src["log"].strip("{}")
        return [(r, None, {}) for r in rows if _own(r[1], who) and r[0] <= t0][-src["last"]:]
    hits = []
    for r in rows:
        if r[0] <= t0:
            code, fs = event_of(r[5])
            if code in src["code"] and all(_hit(fs.get(f, ""), v) for f, v in src["where"].items()):
                hits.append((r, code, fs))
    return hits[-src["last"]:]


def _filled(opt, values):
    """一個建議照記下的值填好 → 選項（{kind, say, 照種類的 source／open／do}）；有一個值不在 → None（那一列不給）。"""
    say = _fill(opt["say"], values)
    if say is None:
        return None
    out = {"kind": opt["kind"], "say": say}
    if "source" in opt:
        src = _fill_source(opt["source"], values)
        if src is None:
            return None
        out["source"] = src
    elif "open" in opt:
        scope, found = _fill(opt["open"]["scope"], values), [_fill(x, values) for x in opt["open"]["found"]]
        if scope is None or None in found:
            return None
        out["open"] = dict(opt["open"], scope=scope, found=found)
    else:
        do = {k: _fill(v, values) for k, v in opt["do"].items()}
        if None in do.values():
            return None
        out["do"] = do
    return out


def _when(cond, values, state):
    for k, want in cond.items():
        if want in ("found", "none"):
            if state.get(k) != want:
                return False
        elif k not in values or not _hit(values[k], want):
            return False
    return True


def read_logs(folder):
    """資料夾裡每一份 .log 的每一行（toolkit 的寫法）→ [(秒, 檔名, 行號, 等級, logger, 訊息)]。"""
    rows = []
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".log"):
            continue
        with open(os.path.join(folder, fn), encoding="utf-8", errors="replace") as f:
            for i, ln in enumerate(f.read().split("\n"), 1):
                m = _LINE.fullmatch(ln)
                if m:
                    rows.append((float(m.group(2)), fn, i, m.group(1), m.group(3), m.group(4) or ""))
    return rows


def line_text(row):
    t, fn, i, level, logger, msg = row
    return f"{fn}:{i}　{datetime.fromtimestamp(t).strftime('%H:%M:%S.%f')[:-3]} [{level}] {logger}：{msg}"


def trigger_ref(push):
    """推來的那一行在已知裡是哪一行（檔名:行號）：訊息跟推來的那一行一樣、時間（時:分:秒）也一樣的那一行——已知照時間排，同一個對象更早的
    事件可能排在它前面（以前取第一行，B4、C2、D3、F3、F5 拿到的是更早的那一行）；時間對不上時取訊息一樣的第一行；已知裡沒有是空的。"""
    body = push.get("event", "").split("：", 1)[-1].strip()
    when = re.search(r"\d\d:\d\d:\d\d", push.get("event", ""))
    same = [k for k in push.get("known") or [] if k.split("：", 1)[-1].strip() == body]
    return next((k for k in same if when and k.split("　", 1)[-1].startswith(when.group(0))), same[0] if same else "").split("　")[0]


def trigger_time(push, rows):
    """推來的那一行在資料夾裡的時間：已知裡的那一行（trigger_ref）；已知裡沒有時用同一則訊息最後出現的那一行；都沒有用最後一行。"""
    body = push.get("event", "").split("：", 1)[-1].strip()
    ref = trigger_ref(push)
    for t, fn, i, *_ in rows:
        if f"{fn}:{i}" == ref:
            return t
    times = [r[0] for r in rows if r[5] == body]
    return times[-1] if times else max((r[0] for r in rows), default=0.0)


def _own(fn, value):
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(value)}(?![A-Za-z0-9])", fn[:-4]))


def run_book(book, fields, rows, t0):
    """照一節的查法查 → {"title", "explain", "lines", "advice", "settled", "steps": [{id, found}]}。"""
    values = dict(fields)
    state, lines, steps = {}, [f"【手冊：{book['title']}】程式照預設的查法查的："], []
    for st in book["steps"]:
        if st["if"] and not _when(st["if"], values, state):
            continue
        src = _fill_source(st, values)
        if src is None:
            continue
        hits = _select(src, rows, t0)
        if hits and "log" not in src:
            _, code, fs = hits[-1]
            for f in st["take"]:
                if f == "code" or f in fs:
                    values[f"{st['id']}.{f}"] = code if f == "code" else fs[f]
        picked = [h[0] for h in hits]
        state[st["id"]] = "found" if picked else "none"
        steps.append({"id": st["id"], "found": bool(picked)})
        lines.append(f"{st['id']} {_fill(st['say'], values) or st['say']}：" + ("" if picked else "查過、沒有"))
        lines += [line_text(r) for r in sorted(picked)]
    hit = [a for a in book["advice"] if a["when"] and _when(a["when"], values, state)]
    pick = hit or [a for a in book["advice"] if a["when"] is None]
    options = [o for o in (_filled(a, values) for a in pick) if o]
    advice = [o["say"] for o in options if o["kind"] == "做"]
    return {"title": book["title"], "explain": book.get("explain", ""), "lines": lines, "advice": advice,
            "settled": any(a["kind"] == "做" for a in hit), "steps": steps, "options": options}


def cause_rows(book):
    """照手冊查完（playbook.run 的結果；沒有對上手冊是 None）→ 【原因】那幾行：查到原因的照手冊寫（AI 不改）；沒查到的照實說系統的紀錄只到這裡、
    列手冊寫的做法、交給值班的人（系統沒記的原因不補）。人問的（agent_core/background/asked.py）用。"""
    causes, advice = (book or {}).get("causes") or [], (book or {}).get("advice") or []
    if causes:
        return ["【原因】手冊查到的（程式照手冊寫的，AI 不改）："] + [x for c in causes for x in
                                                  [f"〈{c['title']}〉{c['explain']}"] + [f"- 這一次對上的：{a}" for a in c["advice"]]]
    return (["【原因】排查手冊沒有查到這一次的原因；系統的紀錄只到上面這些（系統沒記的原因不補）"]
            + (["【手冊寫的做法】"] + [f"- {a}" for a in advice] if advice else []) + ["【請值班的人確認】請到現場或系統上看"])


def look(option, push, folder, skip=()):
    """照一個「查（固定）」的選項查（值已經填好；推來的那一刻之前的紀錄）→ {"lines": [第一行「【固定查法】編號 建議：」，接著查到的行（line_text）],
    "found": 新查到幾行}。skip：已經在已知裡的 檔名:行號，不重複放（第一行寫明有幾行已經在已知裡）；都沒有寫「查過、沒有」。
    人問的（asked.py）全部先查（推來的事件原本是 AI 選的、寫【選的查】，2026-12-27 收起來）。"""
    rows = read_logs(folder) if folder and os.path.isdir(folder) else []
    picked = sorted(h[0] for h in _select(option["source"], rows, trigger_time(push, rows)))
    new = [r for r in picked if f"{r[1]}:{r[2]}" not in set(skip)]
    note = (f"（另外 {len(picked) - len(new)} 行已經在已知裡）" if len(new) < len(picked) else "") if picked else "查過、沒有"
    return {"lines": [f"{LOOK_HEAD}{option['id']} {option['say']}：{note}"] + [line_text(r) for r in new], "found": len(new)}


def run(push, folder, base):
    """推來的事件對得上的每一節都查 → {"titles", "lines", "advice", "settled", "causes", "facts", "steps", "options"}；沒有對上的回 None。
    causes：查到原因的每一節 {"title", "explain"＝那一節的說明, "advice"＝對上的「做」（值已經填好）}——原因由程式照手冊說（pushed.py）。
    facts：其他附上的拿掉手冊已經列了的行（同一個 檔名:行號）；options：每一節的選項照順序編號（S1、S2…）。"""
    code, fields = event_of(push.get("event", ""))
    books, _ = load(base)
    hits = [b for b in books if code and matches(b, code, fields)]
    if not hits or not folder or not os.path.isdir(folder):
        return None
    rows = read_logs(folder)
    t0 = trigger_time(push, rows)
    done = [run_book(b, fields, rows, t0) for b in hits]
    lines = [ln for d in done for ln in d["lines"]]
    shown = {ln.split("　")[0] for ln in lines if "　" in ln}
    facts = "\n".join(ln for ln in push.get("facts", "").split("\n") if not ("　" in ln and ln.split("　")[0] in shown))
    options = [dict(o, id=f"S{k}") for k, o in enumerate((o for d in done for o in d["options"]), 1)]
    return {"titles": [d["title"] for d in done], "lines": lines, "advice": [a for d in done for a in d["advice"]],
            "settled": any(d["settled"] for d in done), "facts": facts, "steps": {d["title"]: d["steps"] for d in done}, "options": options,
            "causes": [{"title": d["title"], "explain": d["explain"], "advice": d["advice"]} for d in done if d["settled"]]}
