"""流程剪報的資料：一件事從推來（或你問）走到回覆，每一站誰叫它、讀了哪些文件、AI 收到的全文與回的、程式拿回來做了什麼，
寫成 build_deck.py 讀的 JSON。不是專案的程式。

AI 收到的全文照 prompts/ 的範本拆開：範本的字、程式填的值各一段，填的值再標從哪裡來（推來的、手冊、地圖、程式查的、AI 前一站寫的…）。
拆不回原文（範本改了、紀錄是別的版本的程式）就停下來，寫明是哪一則、從哪裡開始對不上。前面一站已經完整列過、一字不差的一大段，
後面只寫「跟第幾站一字不差」（程式比對過才省略）。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/deck_data.py <輸出的 JSON>
用哪幾次的紀錄寫在下面的 RC、RD、RA（evals/results/ 不進版控，要還在這台機器上；RA 是 capture.py 重跑、記下每一次送出全文的那一次）。
程式與文件的行號照函式名稱、標題找，檔案改了也找得到同一段。
"""
import collections
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, P)
from agent_core import playbook, schemas  # noqa: E402
from agent_core import prompt_files as pf  # noqa: E402
from agent_core.config import BOOK_MATCH, GUESSES_MAX, NUM_CTX, TOOL_RESULT_FRAME  # noqa: E402

RES = os.path.join(P, "evals", "results")
RC = os.path.join(RES, "20261215_112600_rehearsal_gemma4-31b_guess_f3_1")   # 路線一：C1（手冊查到原因 → 核對手冊 → 查證）
RD = os.path.join(RES, "20261215_115223_rehearsal_gemma4-31b_guess_f3_2")   # 路線二：D2（手冊沒對上 → 列猜測 → 查證 → 往下一層）
RA = os.path.join(RES, "20261215_133641_flow_gemma4-26b")                    # 入口 A：doc_sched_iter（capture.py 重跑）
RJ = os.path.join(RES, "20261215_book76_rerender_jia")   # 路線一第 11 站：同一件用現在的程式（#76 甲之後）重組的回覆（重放那一次的紀錄，不叫模型）
DOMAINS = ["repo_analysis", "robotics_infra", "rmf_dispatch", "data_analysis", "multimodal"]   # 那時候領域 session 能選的（system 的〈領域〉）

# ---------------------------------------------------------------- 讀紀錄與專案的檔案


def rel(path):
    return os.path.relpath(path, P)


def read(path):
    with open(path if os.path.isabs(path) else os.path.join(P, path), encoding="utf-8") as f:
        return f.read()


def jl(path):
    return [json.loads(x) for x in read(path).splitlines() if x.strip()]


def at(path, needle, after=None):
    """專案檔案裡（after 那一行之後）第一個含 needle 的行號。"""
    lines = read(path).split("\n")
    k0 = next(k for k, ln in enumerate(lines) if after in ln) if after else 0
    for k in range(k0, len(lines)):
        if needle in lines[k]:
            return k + 1
    raise SystemExit(f"找不到：{path} 的「{needle}」")


def ref(path, needle, after=None):
    return f"{path}:{at(path, needle, after)}"


def block(path, first, last=None):
    """專案的檔案裡從開頭是 first 的那一行，到開頭是 last 的那一行（含）；沒給 last 到下一個 ## 標題之前 → [[行號, 那一行]]。"""
    lines = read(path).split("\n")
    a = next(k for k, ln in enumerate(lines) if ln.startswith(first))
    b = next(k for k in range(a + 1, len(lines)) if lines[k].startswith(last or "## ")) + (1 if last else 0)
    while not lines[b - 1].strip():
        b -= 1
    return [[k + 1, lines[k]] for k in range(a, b)]


def run_of(run_dir, case):
    return next(r for r in jl(os.path.join(run_dir, "runs.jsonl")) if case in r["id"])


def jobs(log, kind):
    """logs/<情境>/<kind>_jobs/ 每一份 → [(資料夾, job.json, calls.jsonl 的每一行)]，照時間排。"""
    out = []
    for d in sorted(glob.glob(os.path.join(log, f"{kind}_jobs", "*"))):
        calls = os.path.join(d, "calls.jsonl")
        out.append((d, json.loads(read(os.path.join(d, "job.json"))), jl(calls) if os.path.exists(calls) else []))
    return out


def pretty(raw):
    """AI 回的 JSON：一個欄位一行（清單裡的每一筆各一行）。"""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return raw
    if not isinstance(data, dict):
        return raw
    out = ["{"]
    keys = list(data)
    for i, k in enumerate(keys):
        v, end = data[k], "," if i < len(keys) - 1 else ""
        if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            out.append(f'  "{k}": [')
            out += [f"    {json.dumps(x, ensure_ascii=False)}" + ("," if j < len(v) - 1 else "") for j, x in enumerate(v)]
            out.append("  ]" + end)
        else:
            out.append(f'  "{k}": {json.dumps(v, ensure_ascii=False)}{end}')
    return "\n".join(out + ["}"])


# ---------------------------------------------------------------- 一段一段：字、種類、來源
# 種類（c）：tpl 提示檔的字；doc 文件的內容（手冊、地圖、技能說明、事件目錄、長期記憶）；data 系統的紀錄；prog 程式寫的；ai AI 寫的；user 你說的
# 來源（l）：這一段從哪裡來；k：上下文矩陣的那一列


def seg(t, c, l, k=None):
    return {"t": t, "c": c, "l": l, "k": k or {"tpl": "提示檔的字（規則、標題）", "ai": "AI 前面寫的"}.get(c, "程式寫的")}


def merge(segs):
    out = []
    for s in segs:
        if not s["t"]:
            continue
        if out and (out[-1]["c"], out[-1]["l"], out[-1]["k"]) == (s["c"], s["l"], s["k"]) and "ref" not in s and "ref" not in out[-1]:
            out[-1] = dict(out[-1], t=out[-1]["t"] + s["t"])
        else:
            out.append(dict(s))
    return out


def lines_of(text):
    """照行切、保留換行（最後一行沒有換行就沒有）。"""
    return re.findall(r"[^\n]*\n|[^\n]+$", text)


class T:
    """prompts/<rel> 的一則範本；fields：每一個 {名稱} 是什麼（V、T、S 或字串）。"""
    def __init__(self, rel_, key, **fields):
        self.rel, self.key, self.fields = rel_, key, fields


class V:
    """程式填的值：label 從哪裡來、c 種類、k 矩陣的列；split(值) → 再切成好幾段；expect：一定要是這個值（核對拆得對不對）。"""
    def __init__(self, label, c="prog", k=None, split=None, expect=None):
        self.label, self.c, self.k, self.split, self.expect = label, c, k, split, expect


class S:
    """好幾段接起來：字串是程式自己接的字（例如兩段之間的空行、項目的編號）。"""
    def __init__(self, *parts):
        self.parts = parts


def template(rel_, key):
    text = pf.sections(pf._read(rel_) or "").get(key)
    if text is None:
        raise SystemExit(f"找不到範本：prompts/{rel_}〈{key}〉")
    return text


def _flat(spec, out):
    if isinstance(spec, str):
        if spec:
            out.append(("lit", spec, "程式接的字（pushed.py、domain_session.py）", "prog"))
    elif isinstance(spec, V):
        out.append(("val", spec))
    elif isinstance(spec, S):
        for p in spec.parts:
            _flat(p, out)
    else:
        text, src, pos = template(spec.rel, spec.key), f"prompts/{spec.rel}〈{spec.key}〉", 0
        if spec.fields:
            names = sorted(spec.fields, key=len, reverse=True)
            for m in re.finditer(r"\{(" + "|".join(map(re.escape, names)) + r")\}", text):
                if m.start() > pos:
                    out.append(("lit", text[pos:m.start()], src, "tpl"))
                _flat(spec.fields[m.group(1)], out)
                pos = m.end()
        if pos < len(text):
            out.append(("lit", text[pos:], src, "tpl"))


def cut(spec, text, where):
    """照規格把原文拆成一段一段；拆不回原文就停下來（寫明從哪一段開始對不上）。"""
    parts = []
    _flat(spec, parts)
    rx = [re.escape(p[1]) if p[0] == "lit" else f"(?P<g{i}>{re.escape(p[1].expect)})" if p[1].expect is not None else f"(?P<g{i}>.*?)"
          for i, p in enumerate(parts)]
    m = re.fullmatch("".join(rx), text, re.S)
    if m is None:
        k = 0
        while k < len(rx) and re.match("".join(rx[:k + 1]), text, re.S):
            k += 1
        bad = parts[k] if k < len(parts) else None
        raise SystemExit(f"拆不回原文：{where}——從第 {k} 段開始對不上：{(bad[1][:80] if bad and bad[0] == 'lit' else bad[1].label) if bad else '（結尾）'!r}")
    out = []
    for i, p in enumerate(parts):
        if p[0] == "lit":
            out.append(seg(p[1], p[3], p[2]))
            continue
        v, val = p[1], m.group(f"g{i}")
        if v.expect is not None and val != v.expect:
            raise SystemExit(f"拆得不對：{where} 的「{v.label}」不是預期的值：{val[:80]!r}")
        if val:
            out += v.split(val) if v.split else [seg(val, v.c, v.label, v.k)]
    return merge(out)


# 沒有精確規格的一則：一行一行找 prompts/ 裡寫法一樣的範本行（字多的先比），對上的字標成範本，其他是程式填的值
_TPL_LINES = []


def _tpl_lines():
    if _TPL_LINES:
        return _TPL_LINES
    root = os.path.join(P, "prompts")
    for path in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
        name = os.path.relpath(path, root)
        if name == "README.md":
            continue
        text = read(path)
        secs = pf.sections(text) or {"": text}
        for key, body in secs.items():
            for ln in body.split("\n"):
                lit = re.sub(r"\{\w+\}", "", ln)
                if len(re.findall(r"\w", lit)) < 3:
                    continue
                pieces = re.split(r"(\{\w+\})", ln)
                rx = "".join("(.*?)" if re.fullmatch(r"\{\w+\}", x) else re.escape(x) for x in pieces)
                _TPL_LINES.append((len(lit), re.compile(rx + r"\Z", re.S), pieces, f"prompts/{name}" + (f"〈{key}〉" if key else "")))
    _TPL_LINES.sort(key=lambda x: -x[0])
    return _TPL_LINES


def line_cut(text, c, label, k=None):
    out = []
    for ln in lines_of(text):
        body, nl = (ln[:-1], "\n") if ln.endswith("\n") else (ln, "")
        hit = next(((m, pieces, src) for _, rx, pieces, src in _tpl_lines() if body.strip() and (m := rx.match(body))), None)
        if hit is None:
            out.append(seg(ln, c, label, k))
            continue
        m, pieces, src = hit
        g = 0
        for x in pieces:
            if re.fullmatch(r"\{\w+\}", x):
                g += 1
                out.append(seg(m.group(g), c, label, k))
            else:
                out.append(seg(x, "tpl", src))
        out.append(seg(nl, "tpl", src))
    return merge(out)


# ---------------------------------------------------------------- 每一種值的再切法（來源寫在 label）
L_EVENT = "推來的那一行（triggers.push）"
L_ASK = "要查的那一句（觸發表那一條規則的 ask，填上對象）"
L_PUSHKNOWN = "推來的已知（triggers.known：觸發的那一則與同一個對象的事件，附 檔名:行號）"
L_BOOK = "手冊照〈查法表〉查到的（playbook.run_book；「①…：」是手冊寫的、後面的行是紀錄的原文）"
L_CHECK = "程式照猜測先查的（playbook.check）"
L_STOPLINES = "往下一層選的那一站，程式先查到的行（datamap.stops）"
L_FACTS = "附上的（triggers.push 寫的標題）"
L_EVENTS = "事件的意思（evals/incidents/events.json：摘自調度系統的事件目錄）"
L_OTHERS = "對象的其他紀錄（triggers.context：資料夾裡寫到對象、不在已知裡的行）"
L_CAUSE = "手冊寫的原因（對上那一節的說明＋這一次對上的「做」：playbook.run；排法是 pushed.py 的）"
L_ADVICE = "手冊建議的做法（對上那一節〈建議表〉的「做」，對象填好：playbook.run）"
L_MAP = "資料地圖（datamap.render：skills_system/maps/rmf_dispatch.md 的字＋程式填的這一次的值）"
L_STOPS = "下一站（datamap.stops：照地圖的關係從引用的行列出來、每一站程式先查到的行）"
L_MEM = "長期記憶（prompts/Memory.md 的每一條）"
L_DOMAINS = "領域清單（每個領域 skills_system/<領域>/SKILLS.md 的標題與說明）"
L_TAIL = "目前狀態（每次送出時接在最後一則後面：prompts.build_state_tail）"
L_RESULT = "執行結果（程式組的：步驟、技能跑出來的原文、照收據算的彙整）"
L_LIMIT = "程式填的上限（config.DOMAIN_RESELECT_MAX、DOMAIN_STEPS_MAX）"


def known_split(push_known):
    pk = set(push_known)

    def f(val):
        out, mode = [], "push"
        for ln in lines_of(val):
            s = ln.rstrip("\n")
            if s.startswith("【手冊："):
                mode = "book"
                out.append(seg(ln, "prog", L_BOOK, "手冊查到的行"))
            elif s.startswith("【程式查證】"):
                mode = "check"
                out.append(seg(ln, "prog", L_CHECK, "程式先查的行"))
            elif s.startswith("【往下一層】"):
                mode = "stop"
                out.append(seg(ln, "prog", L_STOPLINES, "往下一層查到的行"))
            elif mode == "push":
                if s not in pk:
                    raise SystemExit(f"已知裡有一行不是推來的：{s[:80]}")
                out.append(seg(ln, "data", L_PUSHKNOWN, "推來的已知"))
            elif mode == "book" and re.match(r"[①-⑳] ", s):
                m = re.match(r"(.*：)(.*)", ln, re.S)
                out += [seg(m.group(1), "doc", L_BOOK, "手冊查到的行"), seg(m.group(2), "prog", L_BOOK, "手冊查到的行")]
            else:
                lab, k = {"book": (L_BOOK, "手冊查到的行"), "check": (L_CHECK, "程式先查的行"), "stop": (L_STOPLINES, "往下一層查到的行")}[mode]
                out.append(seg(ln, "data", lab, k))
        return out
    return f


def facts_split(val):
    out, mode = [], ""
    for ln in lines_of(val):
        s = ln.rstrip("\n")
        if s.startswith("【"):
            mode = "events" if s.startswith("【事件的意思】") else "others" if s.startswith("【對象在這段時間的其他紀錄】") else ""
            out.append(seg(ln, "prog", L_FACTS, "附上的其他紀錄"))
        elif mode == "events" and s.startswith("- "):
            out.append(seg(ln, "doc", L_EVENTS, "附上的其他紀錄"))
        elif mode == "others" and s:
            out.append(seg(ln, "data", L_OTHERS, "附上的其他紀錄"))
        else:
            out.append(seg(ln, "prog", L_FACTS, "附上的其他紀錄"))
    return out


def cause_split(val):
    out = []
    for ln in lines_of(val):
        m = re.match(r"〈(.*?)〉(.*)", ln, re.S)
        if m:
            out += [seg("〈", "prog", L_CAUSE, "手冊寫的原因與建議"), seg(m.group(1), "doc", L_CAUSE, "手冊寫的原因與建議"),
                    seg("〉", "prog", L_CAUSE, "手冊寫的原因與建議"), seg(m.group(2), "doc", L_CAUSE, "手冊寫的原因與建議")]
        elif ln.startswith("- 這一次對上的："):
            out += [seg("- 這一次對上的：", "prog", L_CAUSE, "手冊寫的原因與建議"), seg(ln[len("- 這一次對上的："):], "doc", L_CAUSE, "手冊寫的原因與建議")]
        else:
            out.append(seg(ln, "doc", L_CAUSE, "手冊寫的原因與建議"))
    return out


def advice_split(val):
    out = []
    for ln in lines_of(val):
        out += [seg(ln[:2], "prog", L_ADVICE, "手冊寫的原因與建議"), seg(ln[2:], "doc", L_ADVICE, "手冊寫的原因與建議")] if ln.startswith("- ") \
            else [seg(ln, "doc", L_ADVICE, "手冊寫的原因與建議")]
    return out


def atlas_split(val):
    out = []
    for ln in lines_of(val):
        s = ln.rstrip("\n")
        if s.startswith(("- 這一次推來之前沒有", "- 資料在哪：", "- 影響：")):
            out.append(seg(ln, "prog", L_MAP, "資料地圖"))
        elif s.startswith("- 種類："):
            pos = 0
            for m in re.finditer(r"（這一次：[^）]*）", ln):
                out += [seg(ln[pos:m.start()], "doc", L_MAP, "資料地圖"), seg(m.group(0), "prog", L_MAP, "資料地圖")]
                pos = m.end()
            out.append(seg(ln[pos:], "doc", L_MAP, "資料地圖"))
        else:
            out.append(seg(ln, "doc", L_MAP, "資料地圖"))
    return out


def stops_split(val):
    return [seg(ln, "prog" if ln.startswith("- ") else "data", L_STOPS, "往下一層的下一站") for ln in lines_of(val)]


def memory_split(val):
    return [seg(ln, "doc", L_MEM, "領域清單與長期記憶") if ln.startswith("[") else seg(ln, "tpl", "prompts/harness/system_prompt.md〈memory_guide〉")
            for ln in lines_of(val)]


def domains_split(val):
    out = []
    for ln in lines_of(val):
        m = re.match(r"(- )(\w+)（(.*?)）：(.*)", ln, re.S)
        src = "prompts/domain/session.md〈domain_entry〉"
        out += [seg("- ", "tpl", src), seg(m.group(2), "doc", L_DOMAINS, "領域清單與長期記憶"), seg("（", "tpl", src),
                seg(m.group(3), "doc", L_DOMAINS, "領域清單與長期記憶"), seg("）：", "tpl", src), seg(m.group(4), "doc", L_DOMAINS, "領域清單與長期記憶")]
    return out


def numbered(label, c, k):
    """「1. …\n2. …」：編號是程式加的，每一項的字照 label。"""
    def f(val):
        out = []
        for ln in lines_of(val):
            m = re.match(r"(\d+\. )(.*)", ln, re.S)
            out += [seg(m.group(1), "prog", "程式接的字（項目的編號）"), seg(m.group(2), c, label, k)]
        return out
    return f


# ---------------------------------------------------------------- 每一種訊息的規格
PU = "harness/pushed.md"
DS = "domain/session.md"


def question_spec(r, known_text, facts, causes=None, advice=None, tail=None):
    """pushed.investigate 的 base(known)：〈question〉＋（手冊查到原因時）〈playbook_cause〉〈playbook_advice〉＋這一次加的 tail。"""
    parts = [T(PU, "question", event=V(L_EVENT, "data", "推來的事件與要查的", expect=r["push"]["event"]),
               ask=V(L_ASK, "data", "推來的事件與要查的", expect=r["push"]["ask"]),
               known=V("已知", split=known_split(r["push"]["known"]), expect=known_text), facts=V("附上的", split=facts_split, expect=facts))]
    if causes:
        parts += ["\n\n", T(PU, "playbook_cause", cause=V("原因", split=cause_split, expect=causes))]
    if advice:
        parts += ["\n\n", T(PU, "playbook_advice", advice=V("建議", split=advice_split, expect=advice))]
    return S(*(parts + list(tail or [])))


def first_spec(goal, items, question):
    return T(DS, "first", goal=goal, items=items, question=question, context=V("前文", expect=""), previous=V("前面的經過", expect=""))


def domain_system_spec():
    return T(DS, "system", domains=V("領域", split=domains_split), reselect=V(L_LIMIT, "prog", "程式寫的"), steps=V(L_LIMIT, "prog", "程式寫的"),
             memory=V("長期記憶", split=memory_split))


def skills_spec():
    return T(DS, "skills", names=V("AI 上一輪選的領域", "ai"),
             blocks=T(DS, "skills_domain", title=V(L_DOMAINS, "doc", "技能清單與參數"), name=V("領域的名稱", "doc", "技能清單與參數"),
                      practice=V("領域的〈做法〉", "doc", "技能清單與參數", expect=""),
                      composites=S(T(DS, "skills_composites", entries=V("有骨架的技能（skills_system/<領域>/<技能>.md 的說明、〈什麼時候用〉、parameters；"
                                                                          "一個一則 session.md〈composite_entry〉）", "doc", "技能清單與參數",
                                                                          split=lambda v: line_cut(v, "doc", "有骨架的技能（skills_system/<領域>/<技能>.md 的說明、"
                                                                                                         "〈什麼時候用〉、parameters）", "技能清單與參數"))),
                                   "\n"),
                      tools=T(DS, "skills_tools", entries=V("工具（技能索引的那一行＋skills_system/tools/<工具>.md〈語法〉）", "doc", "技能清單與參數",
                                                           split=lambda v: line_cut(v, "doc", "工具（技能索引的那一行＋skills_system/tools/<工具>.md〈語法〉）",
                                                                                    "技能清單與參數")))))


def form_spec():
    return T(DS, "form_composite", skill=V("AI 上一輪選的技能", "ai"),
             params=V("參數（skills_system/<領域>/<技能>.md 的 parameters，一個一行）", "doc", "技能清單與參數",
                      split=lambda v: line_cut(v, "doc", "參數（skills_system/<領域>/<技能>.md 的 parameters）", "技能清單與參數")))


def tool_result_spec(action_c, content_label, content_c, content_k):
    return S("[tool result]\n", TOOL_RESULT_FRAME,
             T("harness/tool_results.md", "frame", what=T("harness/tool_results.md", "frame_action", label=V("上一輪的動作", action_c))), "\n",
             V(content_label, content_c, content_k, split=lambda v: line_cut(v, content_c, content_label, content_k)), "\n", TOOL_RESULT_FRAME,
             T("harness/tool_results.md", "frame_tail"))


def tail_split(text):
    return line_cut(text, "prog", L_TAIL, "目前狀態")


def assistant(text):
    return [seg(text, "ai", "AI 回的（照回覆格式寫的 JSON）")]


# ---------------------------------------------------------------- 回覆格式（Ollama 的 format＝JSON schema）→ 給人看的幾行


def fmt_rows(s, name=None, ind=""):
    head = f"{ind}{name}：" if name else ind
    if "anyOf" in s:
        rows = [f"{head}下面其中一種"]
        for k, x in enumerate(s["anyOf"], 1):
            rows += fmt_rows(x, f"（{k}）", ind + "  ")
        return rows
    t = s.get("type")
    if t == "object":
        rows = [f"{head}一個物件，欄位：" if name else f"{ind}一個物件，欄位都要寫："]
        for k, v in s.get("properties", {}).items():
            rows += fmt_rows(v, k, ind + "  ")
        return rows
    if t == "array":
        lim = "、".join(x for x in ([f"至少 {s['minItems']} 筆"] if s.get("minItems") else []) + ([f"最多 {s['maxItems']} 筆"] if s.get("maxItems") else []))
        return [f"{head}清單（{lim}），每一筆：" if lim else f"{head}清單，每一筆："] + fmt_rows(s.get("items", {}), None, ind + "  ")
    if t == "string" and s.get("enum"):
        return [f"{head}只能寫 " + "、".join(f"「{x}」" for x in s["enum"])]
    if t == "string":
        lim = [f"至少 {s['minLength']} 字"] if s.get("minLength") else []
        lim += [f"最多 {s['maxLength']} 字"] if s.get("maxLength") else []
        return [f"{head}文字" + (f"（{'、'.join(lim)}）" if lim else "")]
    if t == "integer":
        return [f"{head}數字" + (f"，只能是 {'、'.join(map(str, s['enum']))}" if s.get("enum") else "")]
    if t == "null":
        return [f"{head}null（不做動作）"]
    return [f"{head}{json.dumps(s, ensure_ascii=False)[:80]}"]


# ---------------------------------------------------------------- 一段對話與每一站 AI 看到的
SHOWN = {}       # 一大段原文（hash）→ 第一次完整列出的那一站
SHOWN_MSG = {}   # 一整則（hash）→ 第一次完整列出的那一站


def h(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def elide(segs, here):
    """一則新訊息的每一段：同一個來源連續的幾段合起來看，夠長、前面已經完整列過、一字不差的換成一行「跟第幾站一字不差」。"""
    out, run = [], []

    def flush():
        if not run:
            return
        text = "".join(s["t"] for s in run)
        lines = text.count("\n") + (0 if text.endswith("\n") else 1)
        big = len(text) >= 300 and lines >= 4 and run[0]["c"] != "tpl"
        if big and h(text) in SHOWN:
            out.append({"t": "", "c": run[0]["c"], "l": run[0]["l"], "k": run[0]["k"], "ref": SHOWN[h(text)], "n": len(text), "lines": lines,
                        "nl": text.endswith("\n")})
        else:
            if big:
                SHOWN[h(text)] = here
            out.extend(run)
        run.clear()
    for s in segs:
        if run and s["l"] != run[-1]["l"]:
            flush()
        run.append(s)
    flush()
    return out


def sums(segs):
    out = collections.OrderedDict()
    for s in segs:
        out[s["k"]] = out.get(s["k"], 0) + (s.get("n") or len(s["t"]))
    return out


class Conv:
    """一段對話（同一個 session）的每一則：原文與拆好的段；記住每一則第一次在哪一站列出全文。"""
    def __init__(self, name):
        self.name, self.msgs, self.where = name, [], {}

    def add(self, role, text, segs):
        if "".join(s["t"] for s in segs) != text:
            raise SystemExit(f"拆好的段接起來不是原文：{self.name} 第 {len(self.msgs) + 1} 則")
        self.msgs.append({"role": role, "text": text, "segs": segs})


def ai_view(here, conv, upto, tail, resp, schema, ms, model, schema_src, note="", cap=None, brief=False):
    """這一站 AI 收到的：前 upto 則（system 在第一則）＋接在最後一則後面的目前狀態（tail，沒有是 ""）；前面站列過的只寫一行。"""
    rows = []
    for i in range(upto):
        m = conv.msgs[i]
        row = {"role": m["role"], "n": len(m["text"]), "keys": sums(m["segs"]), "i": i + 1}
        if i in conv.where:
            row["ref"] = conv.where[i]
        elif h(m["text"]) in SHOWN_MSG:
            row["ref"], row["same"] = SHOWN_MSG[h(m["text"])], True
            conv.where[i] = here
        elif brief and i > 1:
            row["brief"] = True
            conv.where[i] = here
        else:
            SHOWN_MSG[h(m["text"])] = here
            conv.where[i] = here
            row["segs"] = elide(m["segs"], here)
        rows.append(row)
    view = {"input": rows, "resp": pretty(resp), "resp_raw": resp, "format": fmt_rows(schema), "format_src": schema_src, "ms": ms, "model": model,
            "note": note, "cap": cap}     # cap：執行結果每一則最多列幾行（太長的那一段對話）
    if tail:
        t = tail_split(tail)
        if "".join(s["t"] for s in t) != tail:
            raise SystemExit(f"目前狀態拆不回原文：{here}")
        view["tail"] = {"n": len(tail), "keys": sums(t)}
        if h(tail) in SHOWN_MSG:
            view["tail"]["ref"] = SHOWN_MSG[h(tail)]
        else:
            SHOWN_MSG[h(tail)] = here
            view["tail"]["segs"] = t
    view["total"] = sum(r["n"] for r in rows) + (len(tail) if tail else 0)
    if brief:
        view["turns"] = turns_of(conv, upto, resp)
    if upto < len(conv.msgs) and conv.msgs[upto]["role"] == "assistant":    # 這一次回的，下一站會在對話裡：記成這一站列過
        conv.where[upto] = here
        SHOWN_MSG.setdefault(h(conv.msgs[upto]["text"]), here)
    return view


def turns_of(conv, upto, resp):
    """一段對話一輪一列：AI 寫的（state 與選的、填的）→ 程式接著給的（哪一種、多少字）。"""
    def said(raw):
        try:
            d = json.loads(raw)
        except ValueError:
            return raw[:60]
        if "params" in d:
            return "填表單：" + "、".join(f"{k}＝{v.get('value')}" for k, v in d["params"].items() if isinstance(v, dict) and v.get("value"))
        st = d.get("state")
        if st == "domains":
            return "選領域：" + "、".join(d.get("domains") or [])
        if st == "skill":
            return "選技能：" + str(d.get("skill"))
        if st == "report":
            return "回報：" + "；".join(f"第 {a['item']} 項 {a.get('verdict') or a['status']}" for a in d.get("answers") or [])
        return str(st)

    def kind(text):
        return ("技能清單" if text.startswith("【技能清單】") else "參數表單" if text.startswith("【參數表單】") else
                "執行結果" if text.startswith("[tool result]") else "程式交回（核對沒過）")
    msgs = conv.msgs[:upto] + [{"role": "assistant", "text": resp}]
    rows, k = [], 0
    for i, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        k += 1
        nxt = msgs[i + 1] if i + 1 < len(msgs) else None
        rows.append([k, said(m["text"]), f"{kind(nxt['text'])}（{len(nxt['text']):,} 字）" if nxt else "（最後一輪）"])
    return rows


MATRIX = []      # 每一次叫 AI：[這一站, 簡稱, {矩陣的列: 字數}]


def matrix_add(here, short, conv, upto, tail):
    total = collections.OrderedDict()
    for m in conv.msgs[:upto]:
        for k, n in sums(m["segs"]).items():
            total[k] = total.get(k, 0) + n
    if tail:
        total["目前狀態"] = total.get("目前狀態", 0) + len(tail)
    MATRIX.append([here, short, total])


def code_box(title, src, rows, nums=None, segs=None):
    return {"title": title, "src": src, "lines": rows, "nums": nums, "segs": segs}


# ================================================================ 路線一：C1
c1 = run_of(RC, "_C1_")
LC = os.path.join(RC, "logs", c1["id"])
FOLDER_C1 = os.path.join(RC, "cut", "shift_c", "01")
(bc_dir, bc_job, bc_calls), = [x for x in jobs(LC, "plan") if x[1]["kind"] == "book_check"]
bc = bc_calls[0]
(dom_dir, dom_job, dom_calls), = jobs(LC, "domain")
book = playbook.run(c1["push"], FOLDER_C1, os.path.join(P, "skills_system"))
assert book and book["settled"] and book["lines"] == c1["known"][len(c1["push"]["known"]):], "手冊重算的跟那一次不一樣"
causes_text = "\n".join(x for c in book["causes"] for x in [f"〈{c['title']}〉{c['explain']}"] + [f"- 這一次對上的：{a}" for a in c["advice"]])
advice_text = "\n".join(f"- {a}" for a in book["advice"])
looks = [o for o in book["options"] if o["kind"] == "查（固定）"]
have = {k.split("　")[0] for k in c1["known"] if "　" in k}
tried = [(o, playbook.look(o, c1["push"], FOLDER_C1, skip=have)) for o in looks]
guess1 = bc_job["guess"]

# 第 3 站：核對手冊（乾淨的一次）
bc_conv = Conv("C1 核對手冊")
L_WORDS = "程式填的字（config.BOOK_MATCH、playbook.NO_CHECK：程式認的那幾個值）"
bc_conv.add("system", bc["system"], cut(T(PU, "book_check_system", ok=V(L_WORDS, expect=BOOK_MATCH[0]), other=V(L_WORDS, expect=BOOK_MATCH[1]),
                                          none=V(L_WORDS, expect=playbook.NO_CHECK)), bc["system"], "C1 核對手冊的 system"))
bc_conv.add("user", bc["user"], cut(T(PU, "book_check_user", event=V(L_EVENT, "data", "推來的事件與要查的", expect=c1["push"]["event"]),
                                      ask=V(L_ASK, "data", "推來的事件與要查的", expect=c1["push"]["ask"]),
                                      cause=V("原因", split=cause_split, expect=causes_text),
                                      known=V("已知", split=known_split(c1["push"]["known"]), expect="\n".join(c1["known"])),
                                      facts=V("附上的", split=facts_split, expect=book["facts"])), bc["user"], "C1 核對手冊的 user"))

# 第 5～9 站：領域 session（一段對話，一輪一輪疊上去）
dm = dom_job["messages"]
d_conv = Conv("C1 領域 session")
d_conv.add("system", dom_job["system"], cut(domain_system_spec(), dom_job["system"], "C1 領域 session 的 system"))
looked_c1 = [ln for ln in dm[0]["content"].split("\n") if ln.startswith("【程式查證】")]
known_c1 = "\n".join(c1["known"] + looked_c1)
atlas_c1 = dm[0]["content"].split("【資料地圖】", 1)[1].split("\n", 1)[1].rsplit("\n\n先選領域", 1)[0]
cause_q = "\n".join(f"〈{c['title']}〉{c['explain']}" for c in book["causes"])     # 交辦的問題只放說明（base()），核對手冊那一則多了對上的做法
q_c1 = question_spec(c1, known_c1, book["facts"], cause_q, advice_text, tail=[
    "\n\n", T(PU, "guess", n=V("第幾個猜測", expect="1"), guess=V("AI 核對手冊時寫的原因（第 3 站）", "ai", expect=guess1["guess"]),
              expect=V("AI 核對手冊時寫的「應該看得到什麼」（第 3 站）", "ai", expect=guess1["expect"])),
    "\n\n", T(PU, "guess_map", map=V("地圖", split=atlas_split, expect=atlas_c1))])
goal_c1 = T(PU, "guess_goal", guess=V("AI 核對手冊時寫的原因（第 3 站）", "ai"))
items_c1 = S("1. ", T(PU, "item_guess", ask=V(L_ASK, "data", "推來的事件與要查的"), guess=V("AI 核對手冊時寫的原因（第 3 站）", "ai")), "\n2. ",
             T(PU, "item_advice"))
d_conv.add("user", dm[0]["content"], cut(first_spec(goal_c1, items_c1, q_c1), dm[0]["content"], "C1 工作單（領域 session 第 1 則）"))
d_conv.add("assistant", dm[1]["content"], assistant(dm[1]["content"]))
d_conv.add("user", dm[2]["content"], cut(skills_spec(), dm[2]["content"], "C1 技能清單"))
d_conv.add("assistant", dm[3]["content"], assistant(dm[3]["content"]))
d_conv.add("user", dm[4]["content"], cut(form_spec(), dm[4]["content"], "C1 參數表單"))
d_conv.add("assistant", dm[5]["content"], assistant(dm[5]["content"]))
d_conv.add("user", dm[6]["content"], cut(tool_result_spec("ai", L_RESULT, "data", "執行結果"), dm[6]["content"], "C1 執行結果"))
d_conv.add("assistant", dm[7]["content"], assistant(dm[7]["content"]))


def tail_of(call, msg):
    assert call["user"].startswith(msg) and call["user"][len(msg):len(msg) + 2] == "\n\n", "送出的最後一則不是那一則＋目前狀態"
    return call["user"][len(msg):]


d_schema = schemas.domain_session_schema(DOMAINS, 2, must=[2], judge=[1])
d_schema_src = ref("agent_core/schemas.py", "def domain_session_schema(")
find_params = [p["name"] for p in json.loads(re.search(r"^parameters: (.*)$", read("skills_system/repo_analysis/find_lines.md"), re.M).group(1))]
steps_c1 = dom_job["steps"]
traj_c1 = jl(os.path.join(LC, "trajectory.jsonl"))
reply_c1 = c1["reply"]
jia_path = os.path.join(RJ, f"{os.path.basename(RC)}__{c1['id']}.json")
jia = json.loads(read(jia_path))
assert jia["old"] == reply_c1, "重組的那一份不是這一次的紀錄"
jia_c1 = jia["new"]
ans_c1 = dom_job["answers"]

C1_STATIONS = []


def station(lst, **kw):
    kw.setdefault("notes", [])
    lst.append(kw)
    return kw


here = "路線一第 1 站"
station(C1_STATIONS, n=1, name="推來", actor="系統", short="推來",
        when="調度系統的事件裡，同一個工作項授權逾時第二次——觸發表的一條規則對上了。演練時由程式照時間讀那一班的 rosout.log，代替調度系統推。",
        calls=[[ref("evals/rehearsal/replay.py", "def shift_pushes("), "shift_pushes：triggers.find 照觸發表找 → triggers.group 同一個對象 10 分鐘內算同一件"],
               [ref("evals/incidents/triggers.py", "def push("), "triggers.push：整理推來的內容（已知、附上的）"],
               [ref("evals/ops/worker.py", "agent.investigate("), "交給 agent：investigate(push)"]],
        reads=[["evals/incidents/triggers.json", "觸發表：DST_AUTH_TIMEOUT 這一條（label、ask、對象）"],
               ["evals/incidents/events.json", "事件目錄：每一種事件的意思（摘自調度系統）"],
               [rel(FOLDER_C1), "那一班的紀錄，剪到推來之後 30 秒（rosout.log、robot_tb5.log…）"]],
        out="推來的內容四樣：推來的那一行、要查的一句、已知（3 行）、附上的其他紀錄 → 第 2 站",
        prog={"steps": ["1. 每一行事件比對觸發表：DST_AUTH_TIMEOUT 同一個 task 第 2 次 → 觸發",
                        "2. 已知＝觸發的那一則＋同一個對象在表裡算問題的事件（照原文、附 檔名:行號）",
                        "3. 要查的＝那一條規則的 ask，填上對象：「{robot} 為什麼沒有回應授權」",
                        "4. 附上的＝為什麼推來、資料的時間範圍、事件的意思（查事件目錄）、對象的其他紀錄（資料夾裡寫到 tb5 或這個工作項、不在已知裡的行）"],
              "boxes": [code_box("觸發表的那一條", "evals/incidents/triggers.json",
                                 [json.dumps(next(x for x in json.loads(read("evals/incidents/triggers.json"))["rules"] if x["code"] == "DST_AUTH_TIMEOUT"),
                                             ensure_ascii=False)]),
                        code_box("推來的內容（push）", f"{rel(RC)}/runs.jsonl 的 push",
                                 [f"event：{c1['push']['event']}", f"ask：{c1['push']['ask']}", "known（3 行）："] + [f"  {x}" for x in c1["push"]["known"]]
                                 + [f"facts（{len(c1['push']['facts'].splitlines())} 行）："] + [f"  {x}" for x in c1["push"]["facts"].splitlines()[:6]]
                                 + ["  …（全文在第 3 站：AI 收到的「附上的其他紀錄」）"])]},
        notes=["真的系統裡，這一站是調度系統自己做的；現在用演練的程式代替（evals/incidents/）。"])

here = "路線一第 2 站"
hb = block("skills_system/handbooks/rmf_dispatch.md", "## 授權逾時")
station(C1_STATIONS, n=2, name="翻手冊", actor="程式", short="翻手冊",
        when="每一件推來的都先翻手冊（沒有例外）。",
        calls=[[ref("agent_core/pushed.py", "book = playbook.run("), "investigate：book = playbook.run(push, …)"],
               [ref("agent_core/playbook.py", "def run("), "run：推來那一行的代碼對上哪一節的「適用」"],
               [ref("agent_core/playbook.py", "def run_book("), "run_book：照〈查法表〉一列一列查、看〈建議表〉對上哪一列"],
               [ref("agent_core/pushed.py", "self._pick(push, book, looks)"), "_pick：〈建議表〉有「查（固定）」時先試查，有新的行才叫 AI 選"]],
        reads=[["skills_system/handbooks/rmf_dispatch.md", f"〈授權逾時〉這一節（第 {hb[0][0]}～{hb[-1][0]} 行）"]],
        out=f"已知多了 {len(book['lines'])} 行（【手冊：授權逾時】…）；手冊查到原因（說明＋這一次對上的「做」）→ 第 3 站",
        prog={"steps": ["1. 推來那一行的代碼 DST_AUTH_TIMEOUT 對上〈授權逾時〉的「適用」",
                        "2. 照〈查法表〉①～④ 查推來那一刻之前的紀錄，查到的行照原文加進已知（② 查過、沒有）",
                        "3. 〈建議表〉：「② 沒有」對上了「做」那一列 → 手冊查到原因（原因由程式照手冊說，不用 AI 想）",
                        "4. 兩列「查（固定）」程式先試查：" + "；".join(f"{o['say']}——新的行 {g['found']} 行" for o, g in tried)
                        + " → 都沒有新的行，這一次不叫 AI 選"],
              "boxes": [code_box("手冊〈授權逾時〉", f"skills_system/handbooks/rmf_dispatch.md（第 {hb[0][0]}～{hb[-1][0]} 行）",
                                 [x[1] for x in hb], [x[0] for x in hb]),
                        code_box("程式查到、加進已知的", "playbook.run_book 的輸出", book["lines"])]})

here = "路線一第 3 站"
v = ai_view(here, bc_conv, 2, "", bc["response"], schemas.book_check_schema(BOOK_MATCH, playbook.CHECKS, playbook.NO_CHECK), bc["ms"], bc["model"],
            ref("agent_core/schemas.py", "def book_check_schema("))
matrix_add(here, "核對手冊", bc_conv, 2, "")
station(C1_STATIONS, n=3, name="核對手冊", actor="AI", short="核對手冊",
        when="手冊查到原因，而且「只留猜測」打開（AGENT_PUSHED_GUESS=1；現在只在評測打開）。開一個乾淨的 session，只問這一件。",
        calls=[[ref("agent_core/pushed.py", "recheck = self._book_check("), "investigate：手冊查到原因 → _book_check"],
               [ref("agent_core/pushed.py", "def _book_check("), "_book_check：組 system 與 user、叫 AI 一次、讀回的 JSON"]],
        reads=[["prompts/harness/pushed.md", f"〈book_check_system〉（第 {at('prompts/harness/pushed.md', '<!-- @book_check_system -->')} 行）"
                                             f"〈book_check_user〉（第 {at('prompts/harness/pushed.md', '<!-- @book_check_user -->')} 行）"]],
        out="「對不上」＋它認為的原因 → 第 4 站當成猜測 1 去查證；「對得上」→ 照手冊，交辦一次只問處理建議",
        ai=v, saved=rel(bc_dir) + "（job.json、calls.jsonl）")

here = "路線一第 4 站"
map_file = block("skills_system/maps/rmf_dispatch.md", "## 車")
rendered_car = atlas_c1.split("## 站")[0].rstrip("\n").split("\n")
station(C1_STATIONS, n=4, name="接手：猜測 1、畫地圖、先查", actor="程式", short="畫地圖、先查",
        when="核對說「對不上」、也寫了它認為的原因 → 當成猜測 1，照查證的路走（查證成立也不換掉手冊的說法，回覆另外放在【核對手冊】）。",
        calls=[[ref("agent_core/pushed.py", "atlas = datamap.render("), "datamap.render：照地圖畫給 AI 看的那一份"],
               [ref("agent_core/pushed.py", "looked = playbook.check("), "playbook.check：猜測寫的那一種先查"],
               [ref("agent_core/pushed.py", "job, answered = self._delegate(session, base(known)"), "_delegate：組工作單、開領域 session"]],
        reads=[["skills_system/maps/rmf_dispatch.md", "資料地圖：17 節（是什麼、查法、資料在哪、欄位、種類、關係、影響）"],
               [rel(FOLDER_C1) + "/resources.json", "推來那一刻的資源快照（種類的值與筆數、資源的查證）"]],
        out="工作單：要查的問題（推來的＋已知＋手冊的原因與建議）＋這一次查證的猜測＋地圖；要回答兩項 → 第 5 站",
        prog={"steps": ["1. 照地圖的 17 節寫「系統有哪些東西、記在哪、欄位的意思、跟誰有關」；「種類」填上推來那一刻資料裡實際的值與筆數；"
                        "這一次沒有紀錄、推來的事件也不歸它管的節只寫一行",
                        f"2. 猜測寫的是「{guess1['check']} {guess1['target']}」→ 程式在資源快照裡找這幾個字：" + looked_c1[0].split("：", 1)[1],
                        "3. 要回答的兩項：「要查的——是不是因為：猜測」（要寫判定：成立、不成立、查不到）與「處理建議」（一定要答）"],
              "boxes": [code_box("地圖檔的一節（人寫的）", f"skills_system/maps/rmf_dispatch.md（第 {map_file[0][0]}～{map_file[-1][0]} 行）",
                                 [x[1] for x in map_file], [x[0] for x in map_file]),
                        code_box("給 AI 看的那一節（程式畫的）", "datamap.render 的輸出（第 5 站工作單裡的【資料地圖】）", rendered_car,
                                 segs=atlas_split("\n".join(rendered_car)))]})

here = "路線一第 5 站"
calls_d = dom_calls
v = ai_view(here, d_conv, 2, tail_of(calls_d[0], dm[0]["content"]), calls_d[0]["response"], d_schema, calls_d[0]["ms"], calls_d[0]["model"], d_schema_src)
matrix_add(here, "領域 session 第 1 輪", d_conv, 2, tail_of(calls_d[0], dm[0]["content"]))
station(C1_STATIONS, n=5, name="領域 session 第 1 輪：選領域", actor="AI", short="選領域",
        when="程式開一段新的對話（領域 session），第一則是工作單。之後每一輪送出的是整段對話（system＋到目前為止的每一則），最後一則後面接上目前狀態。",
        calls=[[ref("agent_core/domain_session.py", "def start("), "DomainSession.start：組 system 與第一則"],
               [ref("agent_core/domain_session.py", "def _fit("), "_fit：system＋存著的每一則，最後一則接上目前狀態"],
               [ref("agent_core/domain_session.py", "def _ask("), "_ask：叫 AI、記 calls.jsonl"]],
        reads=[["prompts/domain/session.md", "〈system〉〈domain_entry〉〈first〉"],
               ["prompts/harness/pushed.md", "〈question〉〈playbook_cause〉〈playbook_advice〉〈guess〉〈guess_map〉〈guess_goal〉〈item_guess〉〈item_advice〉"],
               ["skills_system/<領域>/SKILLS.md", "5 個領域的標題與說明"], ["prompts/Memory.md", "長期記憶（8 條）"],
               ["prompts/harness/state_tail.md", "目前狀態（工作目錄、容器、ROS 2 Workspace、數據）"]],
        out="選了 repo_analysis（讀工作目錄裡的檔案）→ 程式核對：領域在清單裡 → 第 6 站",
        ai=v, saved=rel(dom_dir) + "（job.json：整段對話；calls.jsonl：每一次送出的最後一則與回的）")

here = "路線一第 6 站"
v = ai_view(here, d_conv, 4, tail_of(calls_d[1], dm[2]["content"]), calls_d[1]["response"], d_schema, calls_d[1]["ms"], calls_d[1]["model"], d_schema_src)
matrix_add(here, "第 2 輪", d_conv, 4, tail_of(calls_d[1], dm[2]["content"]))
station(C1_STATIONS, n=6, name="第 2 輪：技能清單 → 選技能", actor="AI", short="選技能",
        when="選的領域核對過了 → 程式把那個領域的技能清單接在對話後面。",
        calls=[[ref("agent_core/domain_session.py", "def _domains("), "_domains：核對選的領域、接上技能清單"],
               [ref("agent_core/domain_session.py", "def _skills_text("), "_skills_text：照技能的說明組清單"]],
        reads=[["skills_system/repo_analysis/SKILLS.md", "領域的標題"],
               ["skills_system/repo_analysis/<技能>.md", "7 個有骨架的技能：說明、〈什麼時候用〉、parameters"],
               ["skills_system/tools/<工具>.md", "9 個工具：技能索引的那一行、〈語法〉的參數寫法"]],
        out="選了 find_lines → 程式核對：技能在清單裡 → 第 7 站", ai=v)

here = "路線一第 7 站"
v = ai_view(here, d_conv, 6, tail_of(calls_d[2], dm[4]["content"]), calls_d[2]["response"],
            schemas.domain_form_schema(find_params), calls_d[2]["ms"], calls_d[2]["model"], ref("agent_core/schemas.py", "def domain_form_schema("))
matrix_add(here, "參數表單", d_conv, 6, tail_of(calls_d[2], dm[4]["content"]))
station(C1_STATIONS, n=7, name="參數表單", actor="AI", short="填表單",
        when="選的技能在清單裡 → 程式接上那個技能的參數表單；這一輪只能填表單（回覆格式只有 thought 與每個參數的 quote、value）。",
        calls=[[ref("agent_core/domain_session.py", "def _skill("), "_skill：核對選的技能、接上表單"],
               [ref("agent_core/domain_session.py", "def _form_turn("), "_form_turn：叫 AI 填、核對每個參數"]],
        reads=[["skills_system/repo_analysis/find_lines.md", "parameters（keyword、files、path、exclude）"]],
        out="keyword＝safety_gate_status、files＝robot_tb5.log；程式核對：quote 抄得到原文、value 照參數的種類寫 → 過了 → 第 8 站", ai=v)

here = "路線一第 8 站"
comp = steps_c1[0]["composite"]
station(C1_STATIONS, n=8, name="執行", actor="程式", short="執行",
        when="表單核對過了 → 程式照技能的骨架執行（AI 不碰指令）。",
        calls=[[ref("agent_core/domain_session.py", "def _composite("), "_composite：有骨架的技能交給 composite"],
               [ref("agent_core/composite.py", "def run(self, domain"), "composite.Runner.run：照骨架一個節點一個節點跑（低階執行器 edg）"],
               [ref("agent_core/domain_session.py", "def _record("), "_record：結果包成一則 [tool result] 接在對話後面"]],
        reads=[["skills_system/repo_analysis/find_lines.md", "〈骨架〉：節點 hits＝search_text"], ["skills_system/tools/search_text.md", "search_text 的腳本與參數"]],
        out="執行結果（存檔 #1 原文、#2 照收據算的彙整）接在對話後面 → 第 9 站",
        prog={"steps": [f"1. 照 find_lines 的骨架：節點 hits ＝ search_text（{traj_c1[0]['command'].replace('EXECUTE: ', '')}）",
                        f"2. 腳本跑完：{traj_c1[0]['output_head'].splitlines()[0]}",
                        "3. 原文存成 #1；照收據（腳本回報的筆數）算的彙整存成 #2",
                        "4. 結果不長，原樣給 AI（太長才交給提煉的 AI 整理，見路線二第 6 站）"],
              "boxes": [code_box("執行的紀錄", rel(os.path.join(LC, "trajectory.jsonl")),
                                 [f"#{t['id']} {t['command']}  → {t['status']}" for t in traj_c1] + [""] + traj_c1[0]["output_head"].splitlines()[:6])]})

here = "路線一第 9 站"
v = ai_view(here, d_conv, 8, tail_of(calls_d[3], dm[6]["content"]), calls_d[3]["response"], d_schema, calls_d[3]["ms"], calls_d[3]["model"], d_schema_src)
matrix_add(here, "第 3 輪", d_conv, 8, tail_of(calls_d[3], dm[6]["content"]))
station(C1_STATIONS, n=9, name="第 3 輪：執行結果 → 回報", actor="AI", short="回報",
        when="執行結果接在對話後面，再叫 AI 一次：要再用技能、還是回報。",
        calls=[[ref("agent_core/domain_session.py", "def _loop("), "_loop：每一輪叫 AI、照 state 走"]],
        reads=[["prompts/harness/tool_results.md", "〈frame〉〈frame_action〉〈frame_tail〉：結果的外框"],
               ["prompts/domain/session.md", "〈step_head〉〈result_id〉〈composite_totals〉：結果的標頭"]],
        out="回報兩項：第 1 項判定「成立」＋出處；第 2 項處理建議 → 第 10 站", ai=v)

here = "路線一第 10 站"
station(C1_STATIONS, n=10, name="核對回報", actor="程式", short="核對回報",
        when="AI 寫了 state＝report → 程式核對每一項；沒過的交回對話、請它改（這一次全部過了）。",
        calls=[[ref("agent_core/domain_session.py", "def _report_state("), "_report_state：收到回報"],
               [ref("agent_core/domain_session.py", "def _problems("), "_problems：讀過的結果＋交辦時給的行"],
               [ref("agent_core/answers.py", "def answer_problems("), "answer_problems：一項一項核對"],
               [ref("agent_core/pushed.py", "found = answered and verdict == GUESS_VERDICTS[0]"), "查證成立＝判定成立、而且回答過了核對"]],
        reads=[["prompts/harness/domain.md、prompts/domain/session.md", "沒過時交回的說明（why_*、answers_fix）"]],
        out="第 1 項判定「成立」、兩項都過了核對 → 查證成立 → 第 11 站",
        prog={"steps": ["每一項都要有一筆；要查的那一項要寫判定（成立、不成立、查不到）",
                        "出處要在讀過的結果裡：#1 是這一次的執行結果；robot_tb5.log:3、5～10 在交辦時給的行（已知）裡",
                        "回答照原文寫的事件代碼與「欄位＝值」要在引用的那幾行裡",
                        "處理建議那一項不收「查不到」（附上了已知，就是根據）",
                        "→ 都過了；第 1 項判定「成立」→ 查證成立（判定成立、而且回答過了核對才算）"],
              "boxes": [code_box("AI 回報的兩項（核對的對象）", rel(dom_dir) + "/job.json 的 answers",
                                 [f"{a['item']}. [{a['status']}] {a.get('verdict') or ''} {a['text']}（出處：{'、'.join(a['refs'])}）" for a in ans_c1]
                                 + ["", "核對的結果（problems）：" + (json.dumps(dom_job["problems"], ensure_ascii=False) if dom_job["problems"] else "沒有沒過的")])]})

here = "路線一第 11 站"


def reply_segs(reply, answers_list, push_known):
    """回覆：程式排的（標題、已知、原因、核對）與 AI 寫的回答、出處的原文。"""
    said = [a["text"] for a in answers_list]
    out = []
    for ln in lines_of(reply):
        s = ln.rstrip("\n")
        hit = next((t for t in said if t and t in s), None)
        if hit:
            a, b = s.split(hit, 1)
            out += [seg(a, "prog", "程式排的（session.answer_lines）"), seg(hit, "ai", "領域 session 的回答（AI 寫的，核對過）"),
                    seg(b + ln[len(s):], "prog", "程式排的（session.answer_lines）")]
        elif re.match(r"- [\w./-]+:\d+　", s):
            out.append(seg(ln, "data", "已知（程式照原文放的，AI 改不掉）"))
        elif s.startswith("  > ") or s.startswith("   > "):
            out.append(seg(ln, "data", "出處那一行的原文（程式從檔案讀的）"))
        else:
            out.append(seg(ln, "prog", "程式排的（pushed.investigate 的 rows、_pushed_reply）"))
    return merge(out)


station(C1_STATIONS, n=11, name="組回覆", actor="程式", short="組回覆",
        when="查證成立 → 程式把整件事排成回覆（AI 不寫回覆的結構）。",
        calls=[[ref("agent_core/pushed.py", "rows = [f\"【要查的】"), "investigate：一列一列排"],
               [ref("agent_core/pushed.py", "def _pushed_reply("), "_pushed_reply：推來的那一行、已知放最前面"]],
        reads=[],
        out="回覆給值班的人（演練時另外由 Claude 盲判）",
        prog={"steps": ["1. 推來的那一行、已知：程式照原文放（AI 改不掉、也丟不掉）",
                        "2. 【原因】：照手冊寫（那一節的說明＋這一次對上的「做」）",
                        "3. 【核對手冊】：核對時 AI 提出、查證成立的那一句＋查證的經過（#76 甲；之前的程式會把【原因】換成這一句，還寫「手冊對不上」）",
                        "4. 領域 session 的每一項回答＋出處那一行的原文"],
              "boxes": [code_box("現在的程式組的回覆", f"{rel(RJ)}/（重放那一次的紀錄重組；AI 回的不變）", jia_c1.split("\n"),
                                 segs=reply_segs(jia_c1, ans_c1, c1["push"]["known"])),
                        code_box("那一次的回覆（當時的程式）", f"{rel(RC)}/runs.jsonl 的 reply", reply_c1.split("\n"),
                                 segs=reply_segs(reply_c1, ans_c1, c1["push"]["known"]))]},
        notes=["左邊是現在的程式：用那一次的紀錄重放（核對手冊送出去的字跟紀錄一字不差、交辦用那一次的 job），只重組回覆。"])

# ================================================================ 路線二：D2
d2 = run_of(RD, "_D2_")
LD = os.path.join(RD, "logs", d2["id"])
FOLDER_D2 = d2["folder"] if os.path.isdir(d2["folder"]) else os.path.join(RD, "cut", "shift_d", "02")
plans = jobs(LD, "plan")
(g_dir, g_job, g_calls), = [x for x in plans if x[1]["kind"] == "guess"]
(dp_dir, dp_job, dp_calls), = [x for x in plans if x[1]["kind"] == "deeper"]
(v_dir, v_job, v_calls), (dd_dir, dd_job, dd_calls) = jobs(LD, "domain")
assert v_job["goal"].startswith("查證這個猜測") and dd_job["goal"].startswith("往下一層")
ex = jobs(LD, "extract")
gc, dc = g_calls[0], dp_calls[0]
atlas_d2 = gc["user"].split("【資料地圖】", 1)[1].split("\n", 1)[1]
assert playbook.run(d2["push"], FOLDER_D2, os.path.join(P, "skills_system")) is None, "D2 應該沒有一節對上"

g_conv = Conv("D2 列猜測")
g_conv.add("system", gc["system"], cut(T(PU, "guess_system", max=V("程式填的上限（config.GUESSES_MAX）", expect=str(GUESSES_MAX))), gc["system"],
                                       "D2 列猜測的 system"))
g_conv.add("user", gc["user"], cut(T(PU, "guess_user", event=V(L_EVENT, "data", "推來的事件與要查的", expect=d2["push"]["event"]),
                                     ask=V(L_ASK, "data", "推來的事件與要查的", expect=d2["push"]["ask"]),
                                     known=V("已知", split=known_split(d2["push"]["known"]), expect="\n".join(d2["push"]["known"])),
                                     facts=V("附上的", split=facts_split, expect=d2["push"]["facts"]),
                                     map=T(PU, "guess_map", map=V("地圖", split=atlas_split, expect=atlas_d2))), gc["user"], "D2 列猜測的 user"))
g1 = g_job["guesses"][0]

vm = v_job["messages"]
v_conv = Conv("D2 查證")
v_conv.add("system", v_job["system"], cut(domain_system_spec(), v_job["system"], "D2 查證的 system"))
looked_d2 = vm[0]["content"].split("【程式查證】", 1)[1].split("\n\n", 1)[0]
known_d2 = "\n".join(d2["push"]["known"]) + "\n【程式查證】" + looked_d2
q_d2 = question_spec(d2, known_d2, d2["push"]["facts"], tail=[
    "\n\n", T(PU, "guess", n=V("第幾個猜測", expect="1"), guess=V("AI 列的猜測 1（第 3 站）", "ai", expect=g1["guess"]),
              expect=V("AI 寫的「應該看得到什麼」（第 3 站）", "ai", expect=g1["expect"])),
    "\n\n", T(PU, "guess_map", map=V("地圖", split=atlas_split, expect=atlas_d2))])
v_conv.add("user", vm[0]["content"], cut(first_spec(T(PU, "guess_goal", guess=V("AI 列的猜測 1（第 3 站）", "ai")),
                                                    S("1. ", T(PU, "item_guess", ask=V(L_ASK, "data", "推來的事件與要查的"), guess=V("AI 列的猜測 1（第 3 站）", "ai")),
                                                      "\n2. ", T(PU, "item_advice")), q_d2), vm[0]["content"], "D2 查證的工作單"))
for i in range(1, len(vm)):
    m = vm[i]
    if m["role"] == "assistant":
        v_conv.add("assistant", m["content"], assistant(m["content"]))
    elif m["content"].startswith("【技能清單】"):
        v_conv.add("user", m["content"], cut(skills_spec(), m["content"], "D2 查證的技能清單"))
    elif m["content"].startswith("【參數表單】"):
        v_conv.add("user", m["content"], cut(form_spec(), m["content"], "D2 查證的參數表單"))
    else:
        v_conv.add("user", m["content"], cut(tool_result_spec("ai", L_RESULT, "data", "執行結果"), m["content"], f"D2 查證的第 {i + 1} 則"))

dp_conv = Conv("D2 往下一層：選下一站")
dp_conv.add("system", dc["system"], cut(T(PU, "deeper_system"), dc["system"], "D2 往下一層的 system"))
v_ans1 = next(a for a in v_job["answers"] if a["item"] == 1)
dp_conv.add("user", dc["user"], cut(T(PU, "deeper_user", event=V(L_EVENT, "data", "推來的事件與要查的", expect=d2["push"]["event"]),
                                      ask=V(L_ASK, "data", "推來的事件與要查的", expect=d2["push"]["ask"]),
                                      known=V("已知", split=known_split(d2["push"]["known"]), expect="\n".join(d2["push"]["known"])),
                                      guess=V("查證成立的猜測（第 3 站 AI 列的）", "ai", expect=g1["guess"]),
                                      answer=V("查證的回答（第 5 站領域 session 寫的）", "ai"),
                                      cited=V("查證的回答引用的行（程式從出處讀的原文）", "data", "推來的已知"),
                                      stops=V("下一站", split=stops_split)), dc["user"], "D2 往下一層的 user"))

ddm = dd_job["messages"]
dd_conv = Conv("D2 往下一層：再交辦")
dd_conv.add("system", dd_job["system"], cut(domain_system_spec(), dd_job["system"], "D2 再交辦的 system"))
stop1 = next(s for s in dp_job["stops"] if s["id"] == dp_job["pick"])
stop_block = ddm[0]["content"].split("\n【往下一層】", 1)[1].split("\n\n", 1)[0]
known_dd = "\n".join(d2["push"]["known"]) + "\n【往下一層】" + stop_block
q_dd = question_spec(d2, known_dd, d2["push"]["facts"], tail=[
    "\n\n", T(PU, "deeper", guess=V("查證成立的猜測（第 3 站 AI 列的）", "ai"), answer=V("查證的回答（第 5 站領域 session 寫的）", "ai"),
              where=T(PU, "deeper_stop", say=V("選的那一站（datamap.stops 的說法）", "prog", "往下一層的下一站"))),
    "\n\n", T(PU, "guess_map", map=V("地圖", split=atlas_split, expect=atlas_d2))])
dd_conv.add("user", ddm[0]["content"], cut(first_spec(T(PU, "deeper_goal", guess=V("查證成立的猜測（第 3 站 AI 列的）", "ai")),
                                                     S("1. ", T(PU, "item_deeper", ask=V(L_ASK, "data", "推來的事件與要查的"),
                                                                guess=V("查證成立的猜測（第 3 站 AI 列的）", "ai")), "\n2. ", T(PU, "item_advice")), q_dd),
                                           ddm[0]["content"], "D2 再交辦的工作單"))
for i in range(1, len(ddm)):
    m = ddm[i]
    if m["role"] == "assistant":
        dd_conv.add("assistant", m["content"], assistant(m["content"]))
    elif m["content"].startswith("【技能清單】"):
        dd_conv.add("user", m["content"], cut(skills_spec(), m["content"], "D2 再交辦的技能清單"))
    elif m["content"].startswith("【參數表單】"):
        dd_conv.add("user", m["content"], cut(form_spec(), m["content"], f"D2 再交辦的第 {i + 1} 則"))
    elif m["content"].startswith("[tool result]"):
        dd_conv.add("user", m["content"], cut(tool_result_spec("ai", L_RESULT, "data", "執行結果"), m["content"], f"D2 再交辦的第 {i + 1} 則"))
    else:
        dd_conv.add("user", m["content"], line_cut(m["content"], "prog", "程式交回（核對沒過的說明）", "程式交回的說明"))

D2_STATIONS = []
here = "路線二第 1 站"
station(D2_STATIONS, n=1, name="推來", actor="系統", short="推來",
        when="排程發出停車告警（SCH_TRAFFIC_HOLD）——觸發表的另一條規則。推法跟路線一第 1 站一樣。",
        calls=[[ref("evals/incidents/triggers.py", "def push("), "triggers.push"]],
        reads=[["evals/incidents/triggers.json", "觸發表：SCH_TRAFFIC_HOLD 這一條"], ["evals/incidents/events.json", "事件目錄"],
               [rel(FOLDER_D2), "那一班的紀錄"]],
        out=f"推來的那一行、要查的「{d2['push']['ask']}」、已知 {len(d2['push']['known'])} 行、附上的其他紀錄 → 第 2 站",
        prog={"steps": [], "boxes": [code_box("觸發表的那一條", "evals/incidents/triggers.json",
                                              [json.dumps(next(x for x in json.loads(read("evals/incidents/triggers.json"))["rules"] if x["code"] == "SCH_TRAFFIC_HOLD"),
                                                          ensure_ascii=False)]),
                                     code_box("推來的內容（push）", f"{rel(RD)}/runs.jsonl 的 push",
                                              [f"event：{d2['push']['event']}", f"ask：{d2['push']['ask']}", f"known（{len(d2['push']['known'])} 行）："]
                                              + [f"  {x}" for x in d2["push"]["known"]] + [f"facts（{len(d2['push']['facts'].splitlines())} 行）：全文在第 3 站"])]})
here = "路線二第 2 站"
titles = [[k + 1, ln] for k, ln in enumerate(read("skills_system/handbooks/rmf_dispatch.md").split("\n")) if ln.startswith("## ") or ln.startswith("- 適用：")]
station(D2_STATIONS, n=2, name="翻手冊：沒有一節對上", actor="程式", short="翻手冊",
        when="一樣先翻手冊。",
        calls=[[ref("agent_core/playbook.py", "def run("), "run：SCH_TRAFFIC_HOLD 不在任何一節的「適用」→ 回 None"]],
        reads=[["skills_system/handbooks/rmf_dispatch.md", "每一節的「適用」"]],
        out="手冊沒有對上 → 不核對手冊，改由 AI 列猜測 → 第 3 站",
        prog={"steps": ["手冊 8 節的「適用」都沒有 SCH_TRAFFIC_HOLD → 沒有查法、沒有原因", "→ 只留猜測打開：先畫地圖、請 AI 列猜測（下一站）"],
              "boxes": [code_box("手冊每一節的「適用」", "skills_system/handbooks/rmf_dispatch.md", [x[1] for x in titles], [x[0] for x in titles])]})

here = "路線二第 3 站"
v = ai_view(here, g_conv, 2, "", gc["response"], schemas.guesses_schema(GUESSES_MAX, playbook.CHECKS, playbook.NO_CHECK), gc["ms"], gc["model"],
            ref("agent_core/schemas.py", "def guesses_schema("))
matrix_add(here, "列猜測", g_conv, 2, "")
station(D2_STATIONS, n=3, name="畫地圖、列猜測", actor="AI", short="列猜測",
        when="手冊沒對上（或對上了但沒查到原因），而且只留猜測打開 → 程式先畫地圖（同路線一第 4 站），再開一個乾淨的 session 請 AI 列最多 3 個猜測。",
        calls=[[ref("agent_core/pushed.py", "listing = self._guesses("), "investigate → _guesses"],
               [ref("agent_core/pushed.py", "def _guesses("), "_guesses：組 system 與 user、叫 AI 一次"]],
        reads=[["prompts/harness/pushed.md", "〈guess_system〉〈guess_user〉〈guess_map〉"], ["skills_system/maps/rmf_dispatch.md", "資料地圖（datamap.render）"]],
        out="3 個猜測（猜什麼、應該看得到什麼、要程式先查的字與種類）→ 一個一個查證，第 4 站", ai=v, saved=rel(g_dir))

here = "路線二第 4 站"
station(D2_STATIONS, n=4, name="程式先查猜測 1", actor="程式", short="先查",
        when="一個猜測一個查證，照順序；查證成立就停。",
        calls=[[ref("agent_core/pushed.py", "looked = playbook.check("), "playbook.check(猜測寫的種類, 字, …)"]],
        reads=[[rel(FOLDER_D2), "推來那一刻之前的紀錄"]],
        out="查到的行加進這一次交辦的已知（可以直接引用）→ 第 5 站",
        prog={"steps": [f"猜測 1 寫的是「{g1['check']} {g1['target']}」→ 程式找推來那一刻之前、這種事件的最後幾筆"],
              "boxes": [code_box("程式先查到的（加進已知）", "playbook.check 的輸出（第 5 站工作單裡的【程式查證】）", ("【程式查證】" + looked_d2).split("\n"))]})

here = "路線二第 5 站"
vcalls = v_calls
v = ai_view(here, v_conv, len(vm), tail_of(vcalls[-1], vm[-2]["content"]), vcalls[-1]["response"], d_schema, sum(c["ms"] for c in vcalls),
            vcalls[-1]["model"], d_schema_src,
            note=f"這一段對話一共叫了 AI {len(vcalls)} 次（選領域、選技能、填表單、回報），跟路線一第 5～9 站同一種；這裡一次列出整段，最後一次的回覆在右邊")
matrix_add(here, "查證（最後一輪）", v_conv, len(vm), tail_of(vcalls[-1], vm[-2]["content"]))
station(D2_STATIONS, n=5, name="查證猜測 1（領域 session）", actor="AI", short="查證",
        when="跟路線一第 5～10 站同一條路：工作單 → 選領域 → 選技能 → 填表單 → 執行 → 回報 → 核對。",
        calls=[[ref("agent_core/pushed.py", "job, answered = self._delegate(session, base(known)"), "_delegate → DomainSession.start"]],
        reads=[["prompts/domain/session.md、prompts/harness/pushed.md", "同路線一第 5～9 站"]],
        out="第 1 項判定「成立」、過了核對 → 查證成立 → 往下一層（第 6 站）", ai=v, saved=rel(v_dir),
        notes=["執行結果太長（grep 的原文 2 萬多字）時，程式先交給提煉的 AI 整理（第 6 站），這一則收到的是整理過的重點"])

here = "路線二第 6 站"
x_dir, x_job, x_calls = ex[0]
w0, syn = x_calls[0], x_calls[-1]
x_conv = Conv("D2 提煉：第 1 段")
x_conv.add("system", w0["system"], line_cut(w0["system"], "tpl", "prompts/extract/worker.md"))
x_conv.add("user", w0["user"], line_cut(w0["user"], "data", "那一段原文（技能跑出來的，程式切段、附行號）", "執行結果"))
s_conv = Conv("D2 提煉：整合")
s_conv.add("system", syn["system"], line_cut(syn["system"], "tpl", "prompts/extract/merger.md"))
s_conv.add("user", syn["user"], line_cut(syn["user"], "ai", "每一段提煉的 AI 回的重點（程式排好）", "AI 前面寫的"))
vx = ai_view(here, x_conv, 2, "", w0["response"], schemas.EXTRACT_WORKER_SCHEMA, w0["ms"], x_job["model"], ref("agent_core/schemas.py", "EXTRACT_WORKER_SCHEMA ="),
             note=f"原文 {x_job['sources'][0]['chars']} 字切成 {len(x_job['chunks'])} 段，一段叫一次提煉的 AI（這是第 1 段），再整合一次；"
                  "全文頁只列這一段的前 40 行", cap=40)
matrix_add(here, "提煉（第 1 段）", x_conv, 2, "")
station(D2_STATIONS, n=6, name="結果太長：提煉", actor="AI", short="提煉",
        when="技能的原文超過門檻 → 程式切段，每一段交給乾淨的 session，照這一件要查的整理重點（每一條附原文的行號）；再整合一次。",
        calls=[[ref("agent_core/turn.py", "def _content_for_context("), "_content_for_context：太長才提煉"],
               [ref("agent_core/extract.py", "def _worker("), "Extraction：切段、每段叫一次（_worker）、再整合"]],
        reads=[["prompts/extract/worker.md、prompts/extract/merger.md、prompts/extract/inputs.md", "提煉的規則與每一則的寫法"]],
        out="整理過的重點（附原文行號與存檔編號）放進執行結果 → 領域 session 照它回報", ai=vx, saved=rel(x_dir),
        notes=[f"這一件一共提煉了 {len(ex)} 次（{sum(len(x[2]) for x in ex)} 次叫 AI），都在 {rel(os.path.join(LD, 'extract_jobs'))}"])

here = "路線二第 7 站"
station(D2_STATIONS, n=7, name="往下一層：程式列下一站", actor="程式", short="列下一站",
        when="查證成立、有地圖、不是核對手冊的那一個 → 問一次「這是原因，還是只是經過」（一件事最多一次）。",
        calls=[[ref("agent_core/pushed.py", "deep, djob = (self._deeper("), "investigate → _deeper"],
               [ref("agent_core/datamap.py", "def stops("), "datamap.stops：從回答引用的行提到的對象，照地圖的關係列下一站"]],
        reads=[["skills_system/maps/rmf_dispatch.md", "每一節的「關係」「影響」（誰管哪些事件）"], [rel(FOLDER_D2), "每一站先查的行"]],
        out="下一站 N1：系統參數（推來那一刻之前的最後 1 筆紀錄）→ 第 8 站",
        prog={"steps": ["1. 回答引用的行：SCH_TRAFFIC_HOLD（rosout.log:589）", "2. 地圖：「系統參數」那一節的「影響」管這種事件 → 那一節的事件，推來之前的最後一筆",
                        "3. 只列查得到新行的站"],
              "boxes": [code_box("程式列的下一站（每一站下面是程式先查到的行）", rel(dp_dir) + "/calls.jsonl 的 user〈下一站〉",
                                 dc["user"].split("【下一站】", 1)[1].split("\n", 1)[1].split("\n"))]})

here = "路線二第 8 站"
v = ai_view(here, dp_conv, 2, "", dc["response"], schemas.pick_schema([s["id"] for s in dp_job["stops"]]), dc["ms"], dc["model"],
            ref("agent_core/schemas.py", "def pick_schema("))
matrix_add(here, "往下一層", dp_conv, 2, "")
station(D2_STATIONS, n=8, name="往下一層：AI 選", actor="AI", short="選下一站",
        when="乾淨的 session，只問一件：查證成立的那一句是原因、還是經過；是經過就選一個下一站（或自己找）。",
        calls=[[ref("agent_core/pushed.py", "def _deeper("), "_deeper：組 system 與 user、叫 AI 一次"]],
        reads=[["prompts/harness/pushed.md", "〈deeper_system〉〈deeper_user〉"]],
        out=f"選了 {dp_job['pick']} → 那一站的行加進已知、再交辦一次（第 9 站）", ai=v, saved=rel(dp_dir))

here = "路線二第 9 站"
ddc = dd_calls
v = ai_view(here, dd_conv, len(ddm), tail_of(ddc[-1], ddm[-2]["content"]), ddc[-1]["response"], d_schema, sum(c["ms"] for c in ddc),
            ddc[-1]["model"], d_schema_src,
            note=f"這一段對話叫了 AI {len(ddc)} 次、用了 {len(dd_job['steps'])} 個技能；全文頁只列工作單與最後的回報，中間每一輪見下一張表"
                 "（同一種對話路線一第 5～9 站一字一字列過）", brief=True)
matrix_add(here, "再交辦（最後一輪）", dd_conv, len(ddm), tail_of(ddc[-1], ddm[-2]["content"]))
station(D2_STATIONS, n=9, name="再交辦一次（領域 session）", actor="AI", short="再查",
        when="選了下一站 → 那一站的行加進已知、問「是什麼讓它發生的」，再交辦一次；判定成立、過了核對才用它。",
        calls=[[ref("agent_core/pushed.py", "djob, answered = self._delegate("), "_deeper → _delegate"]],
        reads=[["prompts/harness/pushed.md", "〈deeper〉〈deeper_stop〉〈deeper_goal〉〈item_deeper〉"]],
        out="判定「成立」、過了核對：09:06:20 有人把 scheduler.max_delay_threshold_iter 改成 6 → 第 10 站", ai=v, saved=rel(dd_dir),
        notes=["步驟：" + "；".join(f"{k}. {s['skill']}（{s.get('head') or s.get('status')}）" for k, s in enumerate(dd_job["steps"], 1))])

here = "路線二第 10 站"
station(D2_STATIONS, n=10, name="組回覆", actor="程式", short="組回覆",
        when="同路線一第 11 站；多了【查過的猜測】【往下一層】與往下一層的回答。",
        calls=[[ref("agent_core/pushed.py", "def _pushed_reply("), "_pushed_reply"]], reads=[],
        out="回覆給值班的人",
        prog={"steps": [], "boxes": [code_box("回覆（全文）", f"{rel(RD)}/runs.jsonl 的 reply", d2["reply"].split("\n"),
                                              segs=reply_segs(d2["reply"], v_job["answers"] + dd_job["answers"], d2["push"]["known"]))]})

# ================================================================ 入口 A：你在對話裡問
qa = jl(os.path.join(RA, "runs.jsonl"))[0]
LA = os.path.join(RA, "logs", qa["id"])
mc = jl(os.path.join(LA, "model_calls.jsonl"))
(a_dir, a_job, a_calls), = jobs(LA, "domain")
assert len(mc) == 8 and mc[0]["messages"][0]["role"] == "system"
main_sys = mc[0]["messages"][0]["content"]
agent_md = read("prompts/AGENT.md").strip()
assert main_sys.startswith(agent_md + "\n\n## Context Mode"), "主 session 的 system 開頭不是 AGENT.md"


def main_system_segs(text):
    """主 session 的 system（prompt.get_system_prompt）：AGENT.md 整份、上下文模式、長期記憶、摘要、交辦、技能索引，一塊一塊照來源標。"""
    out = [seg(agent_md, "tpl", "prompts/AGENT.md（整份）")]
    rest = text[len(agent_md):]
    marks = ["\n\n## Context Mode", "\n\n## Long Term Memory", "\n\n## Recent Compressed History Summary", "\n\n## Tasks", "\n\n## Available Skills"]
    pos = [rest.index(m) for m in marks] + [len(rest)]
    for k, m in enumerate(marks):
        part = rest[pos[k]:pos[k + 1]]
        c, lab, kk = {0: ("tpl", "prompts/context_modes/harness.md（上下文模式的規則）", None),
                      1: ("doc", L_MEM, "領域清單與長期記憶"),
                      2: ("tpl", "prompts/harness/system_prompt.md〈summary〉", None),
                      3: ("doc", "領域清單（每個領域 SKILLS.md 的標題與第一行說明：orchestrator.domain_block）", "領域清單與長期記憶"),
                      4: ("doc", "技能索引（skills_system/SKILLS.md，拿掉交給領域的工具：orchestrator.skills_index_text）", "技能清單與參數")}[k]
        out += line_cut(part, c, lab, kk)
    return merge(out)


q_text = qa["question"]
m_conv = Conv("入口 A 主 session")
m_conv.add("system", main_sys, main_system_segs(main_sys))
m_conv.add("user", q_text, [seg(q_text, "user", "你問的原話", "你說的話")])
tail0 = mc[0]["messages"][1]["content"][len(q_text):]
m_conv.add("assistant", mc[0]["response"], assistant(mc[0]["response"]))
report_msg = mc[7]["messages"][3]["content"]
tail7 = report_msg[report_msg.rindex("\n\n[harness state]"):]
report_body = report_msg[:len(report_msg) - len(tail7)]
m_conv.add("user", report_body, cut(tool_result_spec("prog", "交辦的報告（orchestrator 照領域 session 的回報與核對寫的）", "prog", "程式交回的說明"),
                                    report_body, "入口 A 交辦的報告"))
assert mc[7]["messages"][2]["content"] == mc[0]["response"].strip() or mc[7]["messages"][2]["content"] == mc[0]["response"]

a_conv = Conv("入口 A 領域 session")
am = a_job["messages"]
a_conv.add("system", a_job["system"], cut(domain_system_spec(), a_job["system"], "入口 A 領域 session 的 system"))
task = json.loads(mc[0]["response"])["action"]["task"]
a_conv.add("user", am[0]["content"], cut(first_spec(V("主 session 寫的子目標（交辦的 goal）", "ai", expect=task["goal"]),
                                                    V("你的原話（主 session 抄、程式核對過；一項一行）", split=numbered("你的原話（主 session 抄、程式核對過）", "user", "你說的話")),
                                                    V("你問的原話", "user", "你說的話", expect=q_text)), am[0]["content"], "入口 A 工作單"))
for i in range(1, len(am)):
    m = am[i]
    if m["role"] == "assistant":
        a_conv.add("assistant", m["content"], assistant(m["content"]))
    elif m["content"].startswith("【技能清單】"):
        a_conv.add("user", m["content"], cut(skills_spec(), m["content"], "入口 A 技能清單"))
    elif m["content"].startswith("【參數表單】"):
        a_conv.add("user", m["content"], cut(form_spec(), m["content"], "入口 A 參數表單"))
    elif m["content"].startswith("[tool result]"):
        a_conv.add("user", m["content"], cut(tool_result_spec("ai", L_RESULT, "data", "執行結果"), m["content"], "入口 A 執行結果"))
    else:
        a_conv.add("user", m["content"], line_cut(m["content"], "prog", "程式交回（核對沒過的說明）", "程式交回的說明"))
assert len(am) == 12


def a_tail(call):
    last = call["messages"][-1]["content"]
    return last[last.rindex("\n\n[harness state]"):]


A_STATIONS = []
here = "入口 A 第 1 站"
station(A_STATIONS, n=1, name="你問", actor="人", short="你問",
        when="你在 Web 或 CLI 打一句話。",
        calls=[[ref("agent_core/conversation.py", "def ask_ai("), "ask_ai：組這一次送出的對話（system＋每一則＋目前狀態）"]],
        reads=[], out="這一句進主 session 的對話 → 第 2 站",
        prog={"steps": [f"「{q_text}」", "（評測：evals/repo/ 的 doc_sched_iter；capture.py 用現在的程式重跑，記下每一次送給 AI 的全文）"], "boxes": []})

here = "入口 A 第 2 站"
v = ai_view(here, m_conv, 2, tail0, mc[0]["response"], mc[0]["format"], mc[0]["ms"], mc[0]["model"], ref("agent_core/schemas.py", "def agent_reply_schema("))
matrix_add(here, "主 session 第 1 次", m_conv, 2, tail0)
station(A_STATIONS, n=2, name="主 session：交辦", actor="AI", short="主 session",
        when="主 session 的 system（AGENT.md＋規則＋長期記憶＋交辦的說明＋技能索引）＋你的話＋目前狀態。",
        calls=[[ref("agent_core/prompt.py", "def get_system_prompt("), "get_system_prompt：一塊一塊組 system"],
               [ref("agent_core/conversation.py", "def _chat_once("), "_chat_once：叫 AI（format＝agent_reply_schema）"]],
        reads=[["prompts/AGENT.md", "主 session 的角色、規則、回覆格式"], ["prompts/context_modes/harness.md", "上下文模式"],
               ["prompts/Memory.md", "長期記憶"], ["prompts/harness/system_prompt.md", "〈tasks〉〈task_domain〉〈skills〉…"],
               ["skills_system/SKILLS.md", "技能索引（拿掉交給領域的）"], ["skills_system/<領域>/SKILLS.md", "領域清單"]],
        out="action＝交辦：goal（子目標）、items（你的原話三段）→ 第 3 站", ai=v)

here = "入口 A 第 3 站"
station(A_STATIONS, n=3, name="程式核對交辦", actor="程式", short="核對交辦",
        when="AI 的 action 是「交辦」→ 程式先核對，再開領域 session。",
        calls=[[ref("agent_core/orchestrator.py", "def run_task("), "run_task"], [ref("agent_core/orchestrator.py", "def _check_task("), "_check_task：每一項的 quote 要一字不差在你說過的話裡"]],
        reads=[["prompts/harness/domain.md", "沒過時交回的說明（err_*）"]],
        out="三項都是你的原話 → 開領域 session（第 4 站）",
        prog={"steps": ["items 的每一句一字不改地在你說過的話裡（不是 AI 改寫的）→ 這三句就是要回答的項目", "background、constraints 也一樣核對（這一次是空的）",
                        "沒過：交回主 session、說明哪一句不是原話（這一次過了）"],
              "boxes": [code_box("交辦（AI 寫的）", "第 2 站的 action.task", [f"goal：{task['goal']}"] + [f"items[{k}]：{x['quote']}" for k, x in enumerate(task["items"])])]})

a_specs = [(4, "領域 session 第 1 輪：選領域", "選領域", 1, 2, "選了 repo_analysis → 第 5 站"),
           (5, "第 2 輪：技能清單 → 選技能", "選技能", 2, 4, "選了 doc_lookup → 第 6 站"),
           (6, "參數表單", "填表單", 3, 6, "doc 填成「fih_rmf_system/scheduler_specification.md」→ 程式核對：原文沒有這個檔名 → 交回（第 7 站）"),
           (7, "表單沒過、交回 → 重填", "重填", 4, 8, "doc 改成原文「fih_rmf_system 的 scheduler 規格書」→ 程式照原文找到 scheduler.md → 執行（第 8 站）"),
           (9, "第 3 輪：執行結果 → 回報", "回報", 5, 10, "回報 3 項；第 1 項出處只寫了 #2 → 程式核對：要寫到行 → 交回（第 10 站）"),
           (10, "回報沒過、交回 → 改過的回報", "改回報", 6, 12, "第 1 項出處改成 #2:59 → 過了 → 報告交回主 session（第 11 站）")]
for n, name, short, ci, upto, out in a_specs:
    here = f"入口 A 第 {n} 站"
    call = mc[ci]
    schema = call["format"]
    assert upto == len(call["messages"]) and all(call["messages"][j]["content"] == a_conv.msgs[j]["text"] for j in range(upto - 1)) \
        and call["messages"][-1]["content"] == a_conv.msgs[upto - 1]["text"] + a_tail(call), f"入口 A 第 {ci} 次送出的不是那幾則"
    v = ai_view(here, a_conv, upto, a_tail(call), call["response"], schema, call["ms"], call["model"],
                ref("agent_core/schemas.py", "def domain_form_schema(") if "params" in json.dumps(schema) else d_schema_src)
    matrix_add(here, short, a_conv, upto, a_tail(call))
    station(A_STATIONS, n=n, name=name, actor="AI", short=short,
            when={4: "主 session 的交辦核對過 → 程式開領域 session，第一則是工作單（子目標、要回答的項目＝你的原話、你的原始問題）。",
                  5: "同路線一第 6 站。", 6: "同路線一第 7 站。",
                  7: "程式核對表單：doc 的 value 每一段都要是 quote 抄的原文裡的名稱（不能自己編檔名）→ 沒過：不執行，交回只重填 doc。",
                  9: "執行結果接在對話後面（同路線一第 9 站）。",
                  10: "程式核對回報：第 1 項的出處只寫了整份 #2 → 交回：要寫到 #2 的哪一行（使用者會看到那一行的原文）。"}[n],
            calls={4: [[ref("agent_core/orchestrator.py", "def run_task("), "run_task → DomainSession.start"]],
                   5: [[ref("agent_core/domain_session.py", "def _domains("), "_domains"]],
                   6: [[ref("agent_core/domain_session.py", "def _skill("), "_skill → _form"]],
                   7: [[ref("agent_core/domain_session.py", "def _form_turn("), "_form_turn：核對 → 交回（session.md〈reject_*〉）"],
                       [ref("agent_core/domain_session.py", "def _contract("), "_contract：quote 與 value 的合約"]],
                   9: [[ref("agent_core/domain_session.py", "def _loop("), "_loop"]],
                   10: [[ref("agent_core/domain_session.py", "def _report_state("), "_report_state → _problems → answers.answer_problems"]]}[n],
            reads={4: [["prompts/domain/session.md", "〈system〉〈first〉"], ["prompts/Memory.md、skills_system/<領域>/SKILLS.md", "長期記憶、領域清單"]],
                   5: [["skills_system/repo_analysis/<技能>.md、skills_system/tools/<工具>.md", "技能清單"]],
                   6: [["skills_system/repo_analysis/doc_lookup.md", "parameters（doc、words）"]],
                   7: [["prompts/domain/session.md", "〈reject_*〉：交回的說明"]],
                   9: [["prompts/harness/tool_results.md、prompts/domain/session.md", "結果的外框與標頭"]],
                   10: [["prompts/domain/session.md、prompts/harness/domain.md", "〈answers_fix〉〈why_*〉：交回的說明"]]}[n],
            out=out, ai=v, saved=rel(a_dir) if n == 4 else None)
    if n == 7:
        here = "入口 A 第 8 站"
        t_a = jl(os.path.join(LA, "trajectory.jsonl"))
        station(A_STATIONS, n=8, name="執行", actor="程式", short="執行",
                when="表單過了 → 程式照 doc_lookup 的骨架執行：先照原文找到那一份文件，再在裡面搜名稱。",
                calls=[[ref("agent_core/composite.py", "def run(self, domain"), "composite.Runner.run"]],
                reads=[["skills_system/repo_analysis/doc_lookup.md", "〈骨架〉"]],
                out="執行結果（#2）→ 第 9 站",
                prog={"steps": ["1. 「fih_rmf_system 的 scheduler 規格書」→ 程式照「<上層> 的 <名稱>」找到 fih_rmf_system/docs/specs/nodes/scheduler.md",
                                "2. 在裡面搜 scheduler.max_delay_threshold_iter → 1 筆（第 59 行）"],
                      "boxes": [code_box("執行的紀錄", rel(os.path.join(LA, "trajectory.jsonl")),
                                         [f"#{t['id']} {t['command']}  → {t['status']}" for t in t_a])]})

here = "入口 A 第 11 站"
v = ai_view(here, m_conv, 4, tail7, mc[7]["response"], mc[7]["format"], mc[7]["ms"], mc[7]["model"], ref("agent_core/schemas.py", "def agent_reply_schema("))
matrix_add(here, "主 session 第 2 次", m_conv, 4, tail7)
station(A_STATIONS, n=11, name="報告交回主 session → 回答", actor="AI", short="主 session 回答",
        when="領域 session 做完 → 程式把它的回報與每一步寫成一份報告，接在主 session 的對話後面（主 session 只看到報告，看不到領域 session 裡面的對話）。",
        calls=[[ref("agent_core/orchestrator.py", "def _task_finish("), "_task_finish：寫報告"],
               [ref("agent_core/conversation.py", "def _chat_once("), "_chat_once：format 多了 answers"]],
        reads=[["prompts/harness/domain.md", "〈report〉〈answer_hint〉：報告的外框與依報告回答的說明"]],
        out="answers：一項一筆、附出處 → 第 12 站", ai=v)

here = "入口 A 第 12 站"
station(A_STATIONS, n=12, name="核對回答、排好給你", actor="程式", short="回覆",
        when="主 session 寫了 answers → 程式核對（出處要在報告裡、數字與名稱照報告），照項目排好、附出處那一行的原文。",
        calls=[[ref("agent_core/orchestrator.py", "def domain_reply_check("), "domain_reply_check → _answer_problems"],
               [ref("agent_core/orchestrator.py", "def domain_render("), "domain_render：排好、附原文"]],
        reads=[["prompts/harness/domain.md", "沒過時交回的說明（answers_fix、why_*）"]],
        out="你看到的回覆",
        prog={"steps": [], "boxes": [code_box("回覆（全文）", f"{rel(RA)}/runs.jsonl 的 reply", qa["reply"].split("\n"))]})

# ================================================================ 文件（不是程式）在哪一站被讀
DOCS = [
    ["evals/incidents/triggers.json", "觸發表：哪些事件要推、要查的那一句", "路線一、二第 1 站（演練；真的系統是調度系統）"],
    ["evals/incidents/events.json", "事件目錄：每一種事件的意思（摘自調度系統）", "第 1 站 → 附上的「事件的意思」"],
    ["skills_system/handbooks/rmf_dispatch.md", "排查手冊：一類事件一節（適用、查法表、建議表）", "第 2 站 playbook.run"],
    ["skills_system/maps/rmf_dispatch.md", "資料地圖：一種東西一節（是什麼、查法、欄位、關係、影響）", "路線一第 4 站、路線二第 3 站 datamap.render；路線二第 7 站 datamap.stops"],
    ["prompts/harness/pushed.md", "推來的事件：每一次叫 AI 的字（核對手冊、列猜測、往下一層、工作單的問題與項目）", "路線一第 3、5 站；路線二第 3、5、8、9 站"],
    ["prompts/domain/session.md", "領域 session 看到的字：system、工作單、技能清單、表單、結果的標頭、交回的說明", "每一段領域 session 的每一輪"],
    ["prompts/harness/tool_results.md", "執行結果的外框", "每一則執行結果、交辦的報告"],
    ["prompts/harness/state_tail.md", "目前狀態（接在送出的最後一則後面）", "領域 session、主 session 的每一次"],
    ["prompts/Memory.md", "長期記憶", "領域 session 與主 session 的 system"],
    ["skills_system/<領域>/SKILLS.md", "領域的標題與說明（不包含什麼）", "領域 session 的 system、主 session 的〈交辦〉"],
    ["skills_system/repo_analysis/<技能>.md", "有骨架的技能：說明、什麼時候用、參數、骨架", "技能清單、參數表單、執行"],
    ["skills_system/tools/<工具>.md、skills_system/SKILLS.md", "工具的說明與參數寫法、技能索引", "技能清單、主 session 的 system"],
    ["prompts/AGENT.md、prompts/context_modes/harness.md、prompts/harness/system_prompt.md", "主 session 的角色、規則、回覆格式", "入口 A 第 2、11 站"],
    ["prompts/harness/domain.md", "交辦的報告、依報告回答的說明、交回的說明", "入口 A 第 3、11、12 站；回報的核對"],
    ["prompts/extract/worker.md、merger.md、inputs.md", "提煉：每一段怎麼整理、怎麼整合", "路線二第 6 站"],
]
for d in DOCS:
    for p in re.split(r"、", d[0]):
        p = p if "/" in p else os.path.join(os.path.dirname(d[0].split("、")[0]), p)
        if "<" not in p:
            assert os.path.exists(os.path.join(P, p)), p

WALKS = [
    {"key": "C1", "title": "路線一：手冊查到原因", "case": "C1：tb5 沒有回應授權",
     "sub": f"演練 f3、gemma4:31b 第 1 次：{c1['wall_seconds']} 秒、叫 AI {c1['model_calls']} 次（核對手冊 1、領域 session 4）",
     "run": rel(RC), "stations": C1_STATIONS},
    {"key": "D2", "title": "路線二：手冊沒查到原因", "case": "D2：排程把 tb2、tb3 停住",
     "sub": f"演練 f3、gemma4:31b 第 2 次：{d2['wall_seconds']} 秒、叫 AI {d2['model_calls']} 次（列猜測 1、領域 session {len(v_calls) + len(dd_calls)}、"
            f"往下一層 1、提煉 {sum(len(x[2]) for x in ex)}）",
     "run": rel(RD), "stations": D2_STATIONS},
    {"key": "A", "title": "入口 A：你在對話裡問", "case": "doc_sched_iter：scheduler.max_delay_threshold_iter 是什麼的上限",
     "sub": f"用現在的程式重跑（capture.py）、gemma4:26b：{qa['wall_seconds']} 秒、叫 AI {len(mc)} 次（主 session 2、領域 session {len(mc) - 2}）",
     "run": rel(RA), "stations": A_STATIONS},
]
map_text = read("skills_system/maps/rmf_dispatch.md")
data = {
    "made": datetime.date.today().isoformat(),
    "head": subprocess.run(["git", "-C", P, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
            + ("＋還沒 commit 的修改" if subprocess.run(["git", "-C", P, "status", "--porcelain", "--", "agent_core", "prompts", "skills_system"],
                                                   capture_output=True, text=True, check=True).stdout.strip() else ""),
    "map_version": re.search(r"^version:\s*(\S+)", map_text, re.M).group(1),
    "num_ctx": NUM_CTX,
    "walks": WALKS, "docs": DOCS, "matrix": MATRIX,
    "code": {"chat": ref("agent_core/perf.py", "res = ollama.chat("), "main_chat": ref("agent_core/conversation.py", "response = ollama.chat("),
             "investigate": ref("agent_core/pushed.py", "def investigate("), "settled": ref("agent_core/pushed.py", "answer_now = "),
             "guess_flag": ref("agent_core/config.py", "PUSHED_GUESS ="), "fit": ref("agent_core/domain_session.py", "def _fit(")},
}
json.dump(data, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(sys.argv[1], len(json.dumps(data, ensure_ascii=False)), "字；", sum(len(w["stations"]) for w in WALKS), "站；叫 AI", len(MATRIX), "次（矩陣）")
