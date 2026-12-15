"""流程剪報的資料：一件事從推來（或你問）走到回覆，每一站誰叫它、讀了哪些文件、AI 收到的全文與回的、程式拿回來做了什麼，
寫成 build_deck.py 讀的 JSON。不是專案的程式。

AI 收到的全文照 prompts/ 的範本拆開：範本的字、程式填的值各一段，填的值再標從哪裡來（推來的、手冊、地圖、程式查的、AI 前一站寫的…）。
拆不回原文（範本改了、紀錄是別的版本的程式）就停下來，寫明是哪一則、從哪裡開始對不上。前面一站已經完整列過、一字不差的一大段，
後面只寫「跟第幾站一字不差」（程式比對過才省略）。每一站另外算「從哪裡來、接到哪裡」（src、dst：簡報把整份串起來用；connect）。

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
from agent_core import datamap, playbook, schemas  # noqa: E402
from agent_core import prompt_files as pf  # noqa: E402
from agent_core.config import BOOK_MATCH, GUESSES_MAX, NUM_CTX, TOOL_RESULT_FRAME  # noqa: E402

RES = os.path.join(P, "evals", "results")
RC = os.path.join(RES, "20261215_112600_rehearsal_gemma4-31b_guess_f3_1")   # 路線一：C1（手冊查到原因 → 核對手冊 → 查證）
RD = os.path.join(RES, "20261215_115223_rehearsal_gemma4-31b_guess_f3_2")   # 路線二：D2（手冊沒對上 → 列猜測 → 查證 → 往下一層）
RA = os.path.join(RES, "20261215_133641_flow_gemma4-26b")                    # 入口 A：doc_sched_iter（capture.py 重跑）
RJ = os.path.join(RES, "20261215_book76_rerender_jia")   # 路線一第 11 站：同一件用現在的程式（#76 甲之後）重組的回覆（重放那一次的紀錄，不叫模型）
PROMPTS_AT = "15a348a"   # 上面那幾次的紀錄是這一版的 prompts/ 送出去的：拆全文照這一版的範本（git 裡讀；換紀錄時一起改）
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


def prompt_src(name):
    """PROMPTS_AT 那一版的 prompts/<name>（紀錄是那一版送出去的，拆全文要用同一版的範本）。"""
    got = subprocess.run(["git", "-C", P, "show", f"{PROMPTS_AT}:prompts/{name}"], capture_output=True, encoding="utf-8")
    if got.returncode:
        raise SystemExit(f"讀不到 {PROMPTS_AT} 那一版的 prompts/{name}：{got.stderr.strip()}")
    return got.stdout


def template(rel_, key):
    text = pf.sections(prompt_src(rel_)).get(key)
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
    names = subprocess.run(["git", "-C", P, "ls-tree", "-r", "--name-only", PROMPTS_AT, "--", "prompts/"],
                           capture_output=True, encoding="utf-8", check=True).stdout.split()
    for name in sorted(os.path.relpath(x, "prompts") for x in names if x.endswith(".md")):
        if name == "README.md":
            continue
        text = prompt_src(name)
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
L_CHECK = "程式照 AI 寫的 check、target 先查的（playbook.check）"
L_STOPLINES = "往下一層 AI 寫的 pick 選的那一站，程式先查到的行（datamap.stops）"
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
    return T(DS, "skills", names=V("AI 上一輪寫的 domains", "ai"),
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
    return T(DS, "form_composite", skill=V("AI 上一輪寫的 skill", "ai"),
             params=V("參數（skills_system/<領域>/<技能>.md 的 parameters，一個一行）", "doc", "技能清單與參數",
                      split=lambda v: line_cut(v, "doc", "參數（skills_system/<領域>/<技能>.md 的 parameters）", "技能清單與參數")))


def tool_result_spec(action_c, content_label, content_c, content_k):
    return S("[tool result]\n", TOOL_RESULT_FRAME,
             T("harness/tool_results.md", "frame", what=T("harness/tool_results.md", "frame_action", label=V("上一輪的動作（AI 寫的 skill，或交辦）", action_c))), "\n",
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


# ---------------------------------------------------------------- AI 回的每一格：格式規定（照 schema）、這一次寫的（照紀錄）、程式拿去做什麼、接到哪裡
def _rule(s):
    """一格的格式規定（一句；照 schema 寫，不是手寫的）。"""
    if "anyOf" in s:
        return "，或 ".join(dict.fromkeys(_rule(x) for x in s["anyOf"]))
    t = s.get("type")
    if t == "string" and s.get("enum"):
        e = s["enum"]
        return "只能寫" + "、".join(f"「{x}」" for x in e) if len(e) <= 4 else f"只能寫這 {len(e)} 個之一：" + "、".join(e[:2]) + "…"
    if t == "string":
        if s.get("maxLength") == 0:
            return "空的"
        lim = ([f"至少 {s['minLength']} 字"] if s.get("minLength") else []) + ([f"最多 {s['maxLength']} 字"] if s.get("maxLength") else [])
        return "文字" + (f"（{'、'.join(lim)}）" if lim else "（不限長度）")
    if t == "integer":
        return "數字" + (f"，只能是 {'、'.join(map(str, s['enum']))}" if s.get("enum") else "")
    if t == "boolean":
        return "只能寫 true、false"
    if t == "null":
        return "null"
    if t == "array":
        lim = ([f"至少 {s['minItems']} 筆"] if s.get("minItems") else []) + ([f"最多 {s['maxItems']} 筆"] if s.get("maxItems") else [])
        it = s.get("items", {})
        each = ("，每一筆" + _rule(it)) if it.get("enum") else ""
        return "清單" + (f"（{'、'.join(lim)}）" if lim else "") + each
    if t == "object":
        return "一個物件：" + "、".join(s.get("properties", {}))
    return json.dumps(s, ensure_ascii=False)[:60]


def _prop(s, name):
    """schema 的一格（anyOf 的每一種都有這一格時合起來）。"""
    if "anyOf" in s:
        got = [_prop(b, name) for b in s["anyOf"] if name in b.get("properties", {}) or "anyOf" in b]
        got = [g for g in got if g]
        uniq = list({json.dumps(g, sort_keys=True): g for g in got}.values())
        return uniq[0] if len(uniq) == 1 else {"anyOf": uniq} if uniq else None
    return s.get("properties", {}).get(name)


_PART = re.compile(r"(\w+)(?:\[(\d+|\*|item=\d+)\])?$")
MISSING = object()       # 回覆裡沒有這一格（跟寫了 null 分開）


def walk(schema, data, path):
    """path（例：match、guesses[1].target、answers[item=1].verdict、action.task.items[*].quote）→ (schema 的那一格, 值)。
    [1]＝第 1 筆、[*]＝每一筆（值是清單）、[item=1]＝item 是 1 的那一筆（anyOf 時用 item 能寫 1 的那一種）。"""
    s, v, many = schema, data, False
    for part in path.split("."):
        m = _PART.match(part)
        if not m:
            raise SystemExit(f"看不懂的格：{path}")
        name, sel = m.groups()
        s = _prop(s, name)
        if s is None:
            raise SystemExit(f"回覆格式裡沒有這一格：{path}")
        v = [x.get(name) if isinstance(x, dict) else None for x in v] if many else (v.get(name, MISSING) if isinstance(v, dict) else MISSING)
        if sel:
            s = s["items"]
            if sel == "*":
                many = True
            elif sel.startswith("item="):
                k = int(sel[5:])
                v = next((x for x in (v if isinstance(v, list) else []) if isinstance(x, dict) and x.get("item") == k), MISSING)
                if "anyOf" in s:
                    s = next(b for b in s["anyOf"] if k in b["properties"]["item"].get("enum", []))
            else:
                k = int(sel) - 1
                v = v[k] if isinstance(v, list) and len(v) > k else MISSING
    return s, v


def shown(v):
    """這一次寫的（給人看的寫法）。"""
    if v is MISSING:
        return "（沒寫）"
    if v is None:
        return "null"
    if isinstance(v, str):
        return f"「{v}」" if v else "（空的）"
    if isinstance(v, list) and not v:
        return "[]（空的）"
    if isinstance(v, list) and all(isinstance(x, dict) for x in v):
        return f"{len(v)} 筆（每一筆見下面幾列，或全文頁）"
    return json.dumps(v, ensure_ascii=False)


def _segs(path):
    return [_PART.match(x).groups() for x in path.split(".")]


def _sel(sel):
    return {"*": " 每一筆"}.get(sel) or (f" 第 {sel[5:]} 項" if sel.startswith("item=") else f" 第 {sel} 筆")


def human(path):
    """格的寫法給人看：answers[item=1].verdict → answers 第 1 項的 verdict、action.task.items[*].quote → action.task.items 每一筆的 quote。"""
    out, prev = "", False
    for i, (name, sel) in enumerate(_segs(path)):
        out += ("的 " if prev else ".") if i else ""
        out += name + (_sel(sel) if sel else "")
        prev = bool(sel)
    return out


def human_many(paths):
    """好幾格一列：最後一格以外都一樣 → 「前面的 a、b」；只差在第幾筆／項 → 「guesses 第 2、3 筆的 guess」；→ (寫法, 每一格的短名)。"""
    segs = [_segs(p) for p in paths]
    if len(paths) == 1:
        return human(paths[0]), [None]
    if all(len(x) == 1 for x in segs):
        return "、".join(paths), list(paths)
    if all(x[:-1] == segs[0][:-1] for x in segs):
        head = human(".".join(n + (f"[{s}]" if s else "") for n, s in segs[0][:-1]))
        lasts = [x[-1][0] for x in segs]
        return (head + ("的 " if segs[0][-2][1] else ".") + "、".join(lasts)) if len(segs[0]) > 1 else "、".join(lasts), lasts
    diff = [i for i in range(len(segs[0])) if len({x[i] for x in segs}) > 1] if len({len(x) for x in segs}) == 1 else []
    if len(diff) == 1 and len({x[diff[0]][0] for x in segs}) == 1:
        i = diff[0]
        nums = [x[i][1] for x in segs]
        kind = "項" if nums[0].startswith("item=") else "筆"
        nums = [n[5:] if n.startswith("item=") else n for n in nums]
        text = human(paths[0]).replace(_sel(segs[0][i][1]), f" 第 {'、'.join(nums)} {kind}", 1)
        return text, [f"第 {n} {kind}" for n in nums]
    return "、".join(human(p) for p in paths), [human(p) for p in paths]


def keys_of(schema, resp, rows):
    """一站的每一格：rows＝[(格, 程式拿它做什麼, 接到哪裡, 接到誰, 程式的檔案:行號)]；格可以是 a|b（同一列，規定與值各列）。
    格式規定與這一次寫的都照 schema 與紀錄取，回覆格式裡沒有的格就停下來（寫錯格的名稱、程式改了）。"""
    data = json.loads(resp)
    out = []
    for path, prog, to, who, code in rows:
        paths = path.split("|")
        got = [walk(schema, data, p) for p in paths]
        name, short = human_many(paths)
        rules = [_rule(s) for s, _ in got]
        rule = ("—" if prog.startswith("這一輪不看") else
                rules[0] if len(set(rules)) == 1 else "；".join(f"{k}：{r}" for k, r in zip(short, rules)))
        value = shown(got[0][1]) if len(paths) == 1 else "；".join(f"{k}＝{shown(v)}" for k, (_, v) in zip(short, got))
        out.append({"path": name, "rule": rule, "value": value, "prog": prog, "to": to, "who": who, "code": code or ""})
    keys = set(json.loads(resp)) if isinstance(data, dict) else set()
    top = {p.split(".")[0].split("[")[0] for path, *_ in rows for p in path.split("|")}
    if keys - top:
        raise SystemExit(f"AI 回的這幾格沒有說明：{sorted(keys - top)}")
    return out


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
    "\n\n", T(PU, "guess", n=V("第幾個猜測", expect="1"), guess=V("第 3 站 AI 寫的 guess（它認為的原因）", "ai", expect=guess1["guess"]),
              expect=V("第 3 站 AI 寫的 expect（如果是真的應該看得到什麼）", "ai", expect=guess1["expect"])),
    "\n\n", T(PU, "guess_map", map=V("地圖", split=atlas_split, expect=atlas_c1))])
goal_c1 = T(PU, "guess_goal", guess=V("第 3 站 AI 寫的 guess（它認為的原因）", "ai"))
items_c1 = S("1. ", T(PU, "item_guess", ask=V(L_ASK, "data", "推來的事件與要查的"), guess=V("第 3 站 AI 寫的 guess（它認為的原因）", "ai")), "\n2. ",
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
NOT_READ_ALL = "這一輪不看（state 是 {state}，程式只讀那一格；寫空的也一樣）"


def dkeys(state, nxt, convo, report=(), reply=None):
    """領域 session 一輪的每一格（照 schema 的順序）：state＝這一輪寫的那一種；nxt＝程式接著做的那一站；convo＝同一段對話後面的幾站
    （整則回覆留在對話裡，AI 會再看到；「—」＝沒有下一輪）；report：state 是 report 時 answers 的幾列（每一站接到的地方不一樣，由那一站寫）；
    reply：state 是 report 時 reply 那一列的 (程式拿它做什麼, 接到哪裡, 接到誰)。"""
    step = ref("agent_core/domain_session.py", 'content, cut = self._shown(job, o["result_id"], {"thought": parsed["thought"]')
    more = "；這一步的結果太長要提煉時，也放進提煉 AI 的【這一步的目的】" if state == "skill" else ""
    later = "AI" if convo != "—" else "—"
    rows = [("thought", ("程式不看；整則回覆留在這一段對話裡" if later == "AI" else "程式不看（這是這一段對話的最後一輪）") + more,
             convo + ("；提煉（路線二第 6 站）" if more else ""), later, step if more else ""),
            ("state", "照它走：domains → 核對選的領域、接上技能清單；skill → 核對技能、接上參數表單；report → 核對回報", nxt, "程式",
             ref("agent_core/domain_session.py", 'state = parsed["state"]'))]
    if state == "domains":
        rows.append(("domains", "要在清單裡 → 讀這些領域的技能說明（skills_system/<領域>/ 的技能、工具）組成【技能清單】接在對話後面",
                     f"{nxt}：AI 收到的【技能清單】", "AI", ref("agent_core/domain_session.py", "def _domains(")))
    if state == "skill":
        rows.append(("skill", "要在前一輪給的技能清單裡 → 讀這個技能的參數（skills_system/<領域>/<技能>.md 的 parameters）組成【參數表單】；"
                              "下一輪的回覆格式換成這張表單", f"{nxt}：AI 收到的【參數表單】與回覆格式", "AI", ref("agent_core/domain_session.py", "def _skill(")))
    rest = [k for k in ("domains", "skill", "answers") if k != {"domains": "domains", "skill": "skill", "report": "answers"}[state]]
    rows.append(("|".join(rest), NOT_READ_ALL.format(state=state), "—", "—", ""))
    rows += list(report) if state == "report" else []
    rows.append(("reply",) + tuple(reply or ("一句總結：存進領域 session 的報告（「總結」那一行）；推來的事件的回覆不用它", "—", "—"))
                + (ref("agent_core/domain_session.py", 'lines.append(f"- 總結：{reply}")'),) if state == "report"
                else ("reply", "一句「這一步在做什麼」：跟 thought 一樣留在對話裡" + more, convo + ("；提煉" if more else ""), "AI", ""))
    return rows


def form_keys(convo, rows):
    """填表單那一輪的每一格：thought＋每個參數（rows）。"""
    return [("thought", "程式不看；整則留在對話裡（提煉用的是前一輪選技能時寫的 thought）", convo, "AI",
             ref("agent_core/domain_session.py", '"thought": parsed["thought"], "reply": parsed["reply"]}'))] + list(rows)


def answer_rows(n, verdict_prog, verdict_to, text_to, refs_to, second_to, judge=True, items=2):
    """回報那一輪 answers 的幾列：第 1 項（要查的；judge＝要寫判定）與第 2 項（處理建議，一定要答）。"""
    rows = [(f"answers[item=1].item|answers[item=1].status", "對到要回答的第 1 項；answered 要有出處、not_found 要寫原因", f"第 {n} 站：程式核對", "程式",
             ref("agent_core/answers.py", "def answer_problems("))]
    if judge:
        rows.append(("answers[item=1].verdict", verdict_prog, verdict_to, "程式", ref("agent_core/pushed.py", "found = answered and verdict == GUESS_VERDICTS[0]")))
    rows += [("answers[item=1].text", "核對：寫的事件代碼、「欄位=值」要在 refs 指到的行裡", text_to, "人", ref("agent_core/domain_session.py", "def answer_lines(")),
             ("answers[item=1].refs", "核對：要是讀過的結果（#編號）或交辦時給的行（檔名:行號）→ 回覆附那一行的原文", refs_to, "人", "")]
    if items > 1:
        rows.append(("answers[item=2].status|answers[item=2].text", "處理建議：一定要答（附上的已知就是根據；Ollama 只讓它寫 answered、至少 8 字），一樣核對",
                     second_to, "人", ref("agent_core/schemas.py", "def _answer(")))
    return rows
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
        ai=v, saved=rel(bc_dir) + "（job.json、calls.jsonl）",
        keys_head="AI 只能回這 5 格。match 決定走哪條路；guess、expect 的原文放進下一個 AI 的工作單；target＋check 是請程式先去查的（AI 自己不能查）。",
        keys=keys_of(schemas.book_check_schema(BOOK_MATCH, playbook.CHECKS, playbook.NO_CHECK), bc["response"], [
            ("match", "寫「對不上」又寫了 guess → 把 guess 當成猜測 1 去查證；寫「對得上」（或對不上卻沒寫原因、叫 AI 失敗）→ 不查證，照手冊交辦一次、只問處理建議",
             "第 4 站：程式決定走哪條路", "程式", ref("agent_core/pushed.py", 'g = g if data.get("match") == BOOK_MATCH[1]')),
            ("guess", "當成猜測 1（原文照抄，程式不改）",
             "第 5 站工作單：子目標「查證這個猜測：…」、要回答的第 1 項、「猜測 1：…」；第 11 站回覆的【核對手冊】", "AI",
             ref("agent_core/pushed.py", 'items = [_p("item_guess"')),
            ("expect", "原文照抄", "第 5 站工作單：「如果是真的，應該看得到：…」", "AI", ref("agent_core/pushed.py", '_p("guess", n=n, guess=g["guess"]')),
            ("target", "交給程式去查的字", "第 4 站：程式照 check 的種類找這幾個字", "程式", ref("agent_core/pushed.py", "looked = playbook.check(")),
            ("check", "選程式用哪一種查法——事件：紀錄裡推來之前這個代碼的最後幾筆；對象的 log：那個對象自己的 log 的最後幾行；"
                      "資源：推來那一刻的資源快照裡含這幾個字的項目；無：不查。這一次：快照裡沒有這幾個字 →「查過、沒有」",
             f"第 4 站 → 第 5 站工作單已知的最後一行：{looked_c1[0]}", "程式", ref("agent_core/playbook.py", "def check("))]))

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
        ai=v, saved=rel(dom_dir) + "（job.json：整段對話；calls.jsonl：每一次送出的最後一則與回的）",
        keys_head="領域 session 每一輪都回同一種格式（6 格）。程式先看 state，只讀那一種要的格（這一輪是 domains），其他格寫空的、程式不看。",
        keys=keys_of(d_schema, calls_d[0]["response"], dkeys("domains", "第 6 站", "第 6～9 站")))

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
        out="選了 find_lines → 程式核對：技能在清單裡 → 第 7 站", ai=v,
        keys_head="同一種格式；這一輪 state 是 skill，程式只讀 skill 這一格（技能的名稱），參數下一輪才填。",
        keys=keys_of(d_schema, calls_d[1]["response"], dkeys("skill", "第 7 站", "第 7～9 站")))

here = "路線一第 7 站"
v = ai_view(here, d_conv, 6, tail_of(calls_d[2], dm[4]["content"]), calls_d[2]["response"],
            schemas.domain_form_schema(find_params), calls_d[2]["ms"], calls_d[2]["model"], ref("agent_core/schemas.py", "def domain_form_schema("))
matrix_add(here, "參數表單", d_conv, 6, tail_of(calls_d[2], dm[4]["content"]))
station(C1_STATIONS, n=7, name="參數表單", actor="AI", short="填表單",
        when="選的技能在清單裡 → 程式接上那個技能的參數表單；這一輪只能填表單（回覆格式只有 thought 與每個參數的 quote、value）。",
        calls=[[ref("agent_core/domain_session.py", "def _skill("), "_skill：核對選的技能、接上表單"],
               [ref("agent_core/domain_session.py", "def _form_turn("), "_form_turn：叫 AI 填、核對每個參數"]],
        reads=[["skills_system/repo_analysis/find_lines.md", "parameters（keyword、files、path、exclude）"]],
        out="keyword＝safety_gate_status、files＝robot_tb5.log；程式核對：quote 抄得到原文、value 照參數的種類寫 → 過了 → 第 8 站", ai=v,
        keys_head="選了技能之後，這一輪的格式只剩表單：每個參數一格，先抄原文（quote）再寫值（value）。程式核對過才照技能的骨架執行，AI 碰不到指令。",
        keys=keys_of(schemas.domain_form_schema(find_params), calls_d[2]["response"], form_keys("第 8～9 站（同一段對話）", [
            ("params.keyword.quote|params.keyword.value", "核對：quote 要一字不差在這段對話給過 AI 的字裡（不能自己編），value 要對得上 quote → 當成要搜的字",
             "第 8 站：search_text 搜這個字", "程式", ref("agent_core/domain_session.py", "def _contract(")),
            ("params.files.quote|params.files.value", "同上 → 只搜檔名符合的檔", "第 8 站：--include 這個檔名", "程式", ""),
            ("params.path.value|params.exclude.value", "空的＝沒提到 → 用技能的預設值（整個工作目錄、不排除）", "第 8 站", "程式", "")])))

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
        out="回報兩項：第 1 項判定「成立」＋出處；第 2 項處理建議 → 第 10 站", ai=v,
        keys_head="這一輪 state 是 report：程式讀 answers（要回答的每一項一筆）。判定與出處由程式核對（第 10 站），過了才放進回覆（第 11 站）。",
        keys=keys_of(d_schema, calls_d[3]["response"], dkeys("report", "第 10 站", "—", answer_rows(
            10, "判定成立、而且這一項過了核對 → 查證成立；不成立、查不到 → 照手冊交辦一次、只問處理建議（【核對手冊】寫查證沒有成立）",
            "第 10 站 → 查證成立 → 第 11 站回覆【核對手冊】", "第 11 站回覆：第 1 項的回答", "第 11 站回覆：第 1 項的出處與原文",
            "第 11 站回覆：第 2 項（處理建議）"))))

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
    "\n\n", T(PU, "guess", n=V("第幾個猜測", expect="1"), guess=V("第 3 站 AI 寫的 guesses 第 1 筆的 guess", "ai", expect=g1["guess"]),
              expect=V("第 3 站 AI 寫的 guesses 第 1 筆的 expect", "ai", expect=g1["expect"])),
    "\n\n", T(PU, "guess_map", map=V("地圖", split=atlas_split, expect=atlas_d2))])
v_conv.add("user", vm[0]["content"], cut(first_spec(T(PU, "guess_goal", guess=V("第 3 站 AI 寫的 guesses 第 1 筆的 guess", "ai")),
                                                    S("1. ", T(PU, "item_guess", ask=V(L_ASK, "data", "推來的事件與要查的"), guess=V("第 3 站 AI 寫的 guesses 第 1 筆的 guess", "ai")),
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
                                      guess=V("第 3 站 AI 寫的 guesses 第 1 筆的 guess（查證成立的猜測）", "ai", expect=g1["guess"]),
                                      answer=V("第 5 站 AI 寫的 answers 第 1 項的 text（查證的回答）", "ai"),
                                      cited=V("第 5 站 AI 寫的 answers 第 1 項的 refs 指到的行（程式從出處讀的原文）", "data", "推來的已知"),
                                      stops=V("下一站", split=stops_split)), dc["user"], "D2 往下一層的 user"))

ddm = dd_job["messages"]
dd_conv = Conv("D2 往下一層：再交辦")
dd_conv.add("system", dd_job["system"], cut(domain_system_spec(), dd_job["system"], "D2 再交辦的 system"))
stop1 = next(s for s in dp_job["stops"] if s["id"] == dp_job["pick"])
stop_block = ddm[0]["content"].split("\n【往下一層】", 1)[1].split("\n\n", 1)[0]
known_dd = "\n".join(d2["push"]["known"]) + "\n【往下一層】" + stop_block
q_dd = question_spec(d2, known_dd, d2["push"]["facts"], tail=[
    "\n\n", T(PU, "deeper", guess=V("第 3 站 AI 寫的 guesses 第 1 筆的 guess（查證成立的猜測）", "ai"), answer=V("第 5 站 AI 寫的 answers 第 1 項的 text（查證的回答）", "ai"),
              where=T(PU, "deeper_stop", say=V("第 8 站 AI 寫的 pick 選的那一站（datamap.stops 的說法）", "prog", "往下一層的下一站"))),
    "\n\n", T(PU, "guess_map", map=V("地圖", split=atlas_split, expect=atlas_d2))])
dd_conv.add("user", ddm[0]["content"], cut(first_spec(T(PU, "deeper_goal", guess=V("第 3 站 AI 寫的 guesses 第 1 筆的 guess（查證成立的猜測）", "ai")),
                                                     S("1. ", T(PU, "item_deeper", ask=V(L_ASK, "data", "推來的事件與要查的"),
                                                                guess=V("第 3 站 AI 寫的 guesses 第 1 筆的 guess（查證成立的猜測）", "ai")), "\n2. ", T(PU, "item_advice")), q_dd),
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
        out="3 個猜測（猜什麼、應該看得到什麼、要程式先查的字與種類）→ 一個一個查證，第 4 站", ai=v, saved=rel(g_dir),
        keys_head="只有一格 guesses：最多 3 個猜測，每一個 4 格。程式照順序一個一個查證；target 寫的字常常是從資料地圖抄的（這一次是〈事件〉那一節列的代碼）。",
        keys=keys_of(schemas.guesses_schema(GUESSES_MAX, playbook.CHECKS, playbook.NO_CHECK), gc["response"], [
            ("guesses", "照順序一個一個查證，有一個查證成立就停", "第 4、5 站：從第 1 筆開始", "程式", ref("agent_core/pushed.py", "for n, g in enumerate(guesses, 1):")),
            ("guesses[1].guess", "猜測 1（原文照抄）", "第 5 站工作單：子目標、要回答的第 1 項、「猜測 1：…」；第 8、9 站：往下一層問的就是這一句", "AI",
             ref("agent_core/pushed.py", 'items = [_p("item_guess"')),
            ("guesses[1].expect", "原文照抄；猜測都沒查證成立時，也寫進回覆給值班的人", "第 5 站工作單：「如果是真的，應該看得到：…」；回覆【請值班的人確認】", "AI",
             ref("agent_core/pushed.py", "【請值班的人確認】")),
            ("guesses[1].target|guesses[1].check", f"程式照 check 的種類查 target：事件 → 紀錄資料夾裡推來之前這個代碼的最後幾筆（這一次查到 {len(looked_d2.splitlines()) - 1} 筆）",
             "第 4 站 → 第 5 站工作單已知的【程式查證】", "程式", ref("agent_core/playbook.py", "def check(")),
            ("guesses[2].guess|guesses[3].guess", "猜測 1 查證成立就停 → 這一次沒用到（不成立才照順序查下一個）", "—", "—", "")]))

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
        out="第 1 項判定「成立」、過了核對 → 查證成立 → 往下一層（第 7 站；執行結果太長時先提煉，見第 6 站）", ai=v, saved=rel(v_dir),
        keys_head="右邊是最後一輪（state 是 report）的每一格；前面幾輪（選領域、選技能、填表單）的格子跟路線一第 5～7 站一樣。"
                  "這裡的 refs 很要緊：程式從它指到的行照地圖找往下一層的下一站。",
        keys=keys_of(d_schema, vcalls[-1]["response"], dkeys("report", "第 7 站", "—", answer_rows(
            7, "判定成立、而且這一項過了核對 → 查證成立、不再查下一個猜測；不成立、查不到 → 查證下一個猜測；都沒成立 → 回覆【請值班的人確認】",
            "查證成立 → 第 7 站往下一層；回覆【查過的猜測】寫判定", "第 8 站 AI 收到的「查證的回答」；第 10 站回覆",
            "第 7 站：程式讀 refs 指到的行，照地圖找下一站（datamap.stops）；第 8 站「引用的行」；第 10 站回覆", "第 10 站回覆：處理建議"))),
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
        keys_head="每一段的 AI 只摘事實、附行號；事實由程式核對、程式列。整合的 AI 只寫回答與沒看到的地方（下一張）。兩種都是乾淨的一次。",
        keys=keys_of(schemas.EXTRACT_WORKER_SCHEMA, w0["response"], [
            ("relevant", "這一段有沒有跟要查的有關；寫 false 又沒有事實 → 整合時這一段只寫一句「沒有相關的」", "同一站：整合", "程式",
             ref("agent_core/extract.py", '"relevant": bool(data.get("relevant"))')),
            ("facts", "每一條核對：數字與名稱要在 lines 寫的那幾行（含上下層）裡，對不上的拿掉；留下的由程式列進結果，行號換成 檔名:行號",
             "第 5 站：領域 session 收到的執行結果「相關事實」", "AI", ref("agent_core/extract.py", "facts, dropped = self._ground_all(")),
            ("errors", "同 facts（錯誤訊息）", "第 5 站：執行結果「錯誤／異常」", "AI", ""),
            ("summary", "一句話：給整合的 AI 看（每一段一句）", "同一站：整合", "AI", ref("agent_core/extract.py", '_x("merge_chunk_summary"'))]),
        keys_more={"title": "整合（同一站最後一次叫 AI）", "src": ref("agent_core/schemas.py", "TOOL_SUMMARY_MERGE_SCHEMA ="), "ms": syn["ms"],
                   "rows": keys_of(schemas.TOOL_SUMMARY_MERGE_SCHEMA, syn["response"], [
                       ("answer", "核對：回答的字要在原文裡（找不到的字標出來）", "第 5 站：執行結果「回答：…」", "AI", ref("agent_core/extract.py", "def _check(")),
                       ("not_covered", "原文沒有、或沒讀到的部分", "第 5 站：執行結果「未涵蓋：…」", "AI", ref("agent_core/tool_summary.py", 'lines.append(f"未涵蓋：')),
                       ("suggested_questions", "最多 3 個", "第 5 站：執行結果「使用者接下來可能還想知道」", "AI", ""),
                       ("related_records", "只留檢索清單裡真的有的編號", "第 5 站：執行結果（這一次是空的）", "AI", ""),
                       ("index_hint", "一句話：這一份存檔是什麼 → 記進工具使用的檢索清單（之後找這一份用）", "檢索清單（tools_use_index.md）", "—", ref("agent_core/tool_summary.py", "self._append_tool_use_index(result_id"))])},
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
        out=f"選了 {dp_job['pick']} → 那一站的行加進已知、再交辦一次（第 9 站）", ai=v, saved=rel(dp_dir),
        keys_head="pick 能寫的值是程式這一次列的下一站編號（N1…）加上 answer、own——下一站是程式照地圖算的，AI 只選。",
        keys=keys_of(schemas.pick_schema([s["id"] for s in dp_job["stops"]]), dc["response"], [
            ("pick", "下一站的編號 → 那一站程式先查到的行加進已知，再交辦一次問「是什麼讓它發生的」；answer → 這就是原因，不再交辦；own → 不給下一站、交辦時請它自己找",
             "第 9 站工作單：已知多了【往下一層】那幾行、問題多一段「往下一層」", "AI", ref("agent_core/pushed.py", 'stop = next((s for s in stops if s["id"] == pick), None)')),
            ("reason", "寫進回覆【往下一層】那一行的括號裡", "第 10 站回覆【往下一層】", "人", ref("agent_core/pushed.py", 'why = f"（{reason or'))]))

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
        keys_head=f"最後一輪（state 是 report）的每一格；前面 {len(ddc) - 1} 輪的格子跟路線一第 5～7 站一樣（一輪一列見後面的表）。",
        keys=keys_of(d_schema, ddc[-1]["response"], dkeys("report", "第 10 站", "—", answer_rows(
            10, "判定成立、而且這一項過了核對 → 回覆多放往下一層的回答；不成立、查不到 → 回覆只用第 5 站查證成立的回答",
            "第 10 站回覆【往下一層的回答】", "第 10 站回覆【往下一層的回答】第 1 項",
            "第 10 站回覆：第 1 項的出處與原文", "第 10 站回覆【往下一層的回答】第 2 項（處理建議）"))),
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
agent_md = prompt_src("AGENT.md").strip()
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
a_conv.add("user", am[0]["content"], cut(first_spec(V("第 2 站 AI 寫的 action.task.goal（子目標）", "ai", expect=task["goal"]),
                                                    V("第 2 站 AI 寫的 action.task.items 的 quote（你的原話，程式核對過；一項一行）", split=numbered("第 2 站 AI 寫的 action.task.items 的 quote（你的原話，程式核對過）", "user", "你說的話")),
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
        out="action＝交辦：goal（子目標）、items（你的原話三段）→ 第 3 站", ai=v,
        keys_head="主 session 每一次都回 thought、reply、action 三格。action 是三種其中一種；這一次是 task（交辦），程式核對過才開領域 session。",
        keys=keys_of(mc[0]["format"], mc[0]["response"], [
            ("thought", "程式不看；整則留在主 session 的對話裡", "第 11 站：主 session 下一次整段再送", "AI", ""),
            ("reply", "每一輪都先給你看（Web 的對話框、CLI 印出來）", "你", "人", ref("web_app/flows.py", '"text": parsed["reply"] or')),
            ("action", "照它做：null → 這一輪結束；command＋args → 執行一個技能；task → 交辦給領域 session", "第 3 站", "程式",
             ref("agent_core/orchestrator.py", "def run_task(")),
            ("action.task.goal", "子目標：不能空的；放進領域 session 的工作單，結果太長要提煉時也是提煉的錨點", "第 4 站工作單「子目標」", "AI",
             ref("agent_core/domain_session.py", "def _anchor(")),
            ("action.task.background|action.task.constraints", "核對是你的原話（不是的拿掉）→ 交給領域 session（這一次是空的）", "第 4 站", "AI", ""),
            ("action.task.items[*].quote", "核對：每一句一字不差在你說過的話裡（不是的拿掉）→ 每一句就是要回答的一項", "第 3 站核對 → 第 4 站工作單「要回答的項目」"
             "→ 第 11 站照項目回答", "程式", ref("agent_core/orchestrator.py", 'kept = {"items": [], "background": [], "constraints": []}'))]))

here = "入口 A 第 3 站"
station(A_STATIONS, n=3, name="程式核對交辦", actor="程式", short="核對交辦",
        when="AI 的 action 是「交辦」→ 程式先核對，再開領域 session。",
        calls=[[ref("agent_core/orchestrator.py", "def run_task("), "run_task"], [ref("agent_core/orchestrator.py", "def _check_task("), "_check_task：每一項的 quote 要一字不差在你說過的話裡"]],
        reads=[["prompts/harness/domain.md", "沒過時交回的說明（err_*）"]],
        out="三項都是你的原話 → 開領域 session（第 4 站）",
        prog={"steps": ["items 的每一句一字不改地在你說過的話裡（不是 AI 改寫的）→ 這三句就是要回答的項目", "background、constraints 也一樣核對（這一次是空的）",
                        "沒過：交回主 session、說明哪一句不是原話（這一次過了）"],
              "boxes": [code_box("交辦（AI 寫的）", "第 2 站的 action.task", [f"goal：{task['goal']}"] + [f"items[{k}]：{x['quote']}" for k, x in enumerate(task["items"])])]})

A_CHECK = ref("agent_core/answers.py", "def answer_problems(")
A_KEYS = {
    4: ("同路線一第 5 站：這一輪 state 是 domains，程式只讀 domains。", dkeys("domains", "第 5 站", "第 5～10 站")),
    5: ("同路線一第 6 站：這一輪 state 是 skill，程式只讀 skill（domains 這一次也寫了，程式不看）。", dkeys("skill", "第 6 站", "第 6～10 站")),
    6: ("表單：doc_lookup 有兩個參數。doc 的 value 寫了原文沒有的檔名 → 程式不執行，交回只重填 doc。", form_keys("第 7～10 站（同一段對話）", [
        ("params.doc.quote|params.doc.value", "核對：value 的每一段要是 quote 抄的原文裡的名稱（不能自己補檔名）→ 這一次寫了原文沒有的"
                                               "「scheduler_specification.md」→ 沒過：不執行", "第 7 站：程式交回的說明，這一輪只重填 doc", "AI",
         ref("agent_core/domain_session.py", "def _contract(")),
        ("params.words.quote|params.words.value", "過了 → 要在那一份文件裡搜的名稱（重填時不用再寫）", "第 8 站：在文件裡搜這個名稱", "程式", "")])),
    7: ("交回重填：表單只剩沒過的 doc 一格。", form_keys("第 8～10 站（同一段對話）", [
        ("params.doc.quote|params.doc.value", "核對：value 就是原文「<上層> 的 <名稱>」→ 程式在工作目錄找到剛好一份（fih_rmf_system/docs/specs/nodes/scheduler.md）"
                                               "→ 過了", "第 8 站：doc_lookup 讀這一份、搜 words", "程式", ref("agent_core/domain_session.py", "def _doc_of("))])),
    9: ("回報三項（你問的三句）。第 1 項的出處只寫了整份 #2 → 程式交回，問是哪一行。", dkeys("report", "第 10 站", "第 10 站（交回之後同一段對話再送）", reply=(
        "一句總結：留在對話裡；報告用的是最後一次回報的那一句", "第 10 站（同一段對話）", "AI"), report=[
        ("answers[item=1].item|answers[item=1].status", "對到你問的第 1 句；三項都要有一筆", "第 10 站：程式核對", "程式", A_CHECK),
        ("answers[item=1].text", "核對：數字與名稱要在出處那幾段裡", "第 10 站：程式核對（交回之後，報告用改過的那一次）", "程式", ""),
        ("answers[item=1].refs", "只寫了整份 #2（在一份文件裡搜的結果）、沒有寫到行 → 交回：問是 #2 的哪一行（你看到的回答會附那一行的原文）",
         "第 10 站：程式交回的說明（session.md〈gap_line〉）", "AI", ref("agent_core/domain_session.py", "def _whole_doc_refs(")),
        ("answers[item=2].text|answers[item=3].text", "一樣核對；這一次只問了第 1 項", "第 10 站：照原樣再寫一次", "AI", "")])),
    10: ("改過的回報：第 1 項的出處寫到行（#2:59）→ 過了 → 報告交回主 session。", dkeys("report", "第 11 站", "—", reply=(
        "一句總結：寫進報告的「總結」那一行", "第 11 站：主 session 收到的報告", "AI"), report=[
        ("answers[item=1].item|answers[item=1].status|answers[item=1].text", "同上一輪", "第 11 站報告：第 1 項", "AI", A_CHECK),
        ("answers[item=1].refs", "寫到行了 → 程式照收據把 #2:59 對到 scheduler.md:59 → 過了", "第 11 站報告：第 1 項的出處（附那一行的原文）", "AI",
         ref("agent_core/answers.py", "def expand_refs(")),
        ("answers[item=2].text|answers[item=3].text", "照原樣（只改被問的那一項）", "第 11 站報告：第 2、3 項", "AI", "")])),
}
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
            out=out, ai=v, saved=rel(a_dir) if n == 4 else None, keys_head=A_KEYS[n][0], keys=keys_of(schema, call["response"], A_KEYS[n][1]))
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
        out="answers：一項一筆、附出處 → 第 12 站", ai=v,
        keys_head="有交辦的報告時，主 session 的格式多一格 answers（你問的每一句一筆）。你看到的回覆是程式照 answers 排的，不是 AI 直接寫的一大段。",
        keys=keys_of(mc[7]["format"], mc[7]["response"], [
            ("thought", "程式不看", "—", "—", ""),
            ("reply", "放在你看到的回覆的最前面", "第 12 站", "人", ref("agent_core/orchestrator.py", 'out = [parsed["reply"]] if parsed.get("reply") else []')),
            ("answers[item=1].item|answers[item=1].status", "對到你問的第 1 句；三項都要有一筆", "第 12 站：程式核對", "程式", ref("agent_core/orchestrator.py", "def domain_reply_check(")),
            ("answers[item=1].text", "核對：數字與名稱要在出處那幾段裡；報告裡這一項寫的編號與數字，回答裡也要有", "第 12 站：你看到的第 1 項", "人",
             ref("agent_core/orchestrator.py", "def domain_render(")),
            ("answers[item=1].refs", "核對：出處要在報告裡 → 程式附那一行的原文", "第 12 站：第 1 項的出處與原文", "人", ""),
            ("answers[item=2].text|answers[item=3].text", "一樣核對", "第 12 站：第 2、3 項", "人", ""),
            ("action", "null：這一輪不再做事", "—", "—", "")]))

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

# ================================================================ 每一站：從哪裡來、接到哪裡（簡報用它把整份串起來）
# 接到哪裡：AI 的站照「AI 回的每一格」寫的去處（keys 的 to），程式的站照「交給下一站」（out）；從哪裡來：AI 的站照全文每一段的出處標籤，
# 程式的站照前面誰交給它。兩邊互相補齊（A 交給 B，B 的「從哪裡來」就有 A）。標籤認不出從哪裡來就停下來（FROM_LABEL 補一條）。
WALK_KEY = {"路線一": "C1", "路線二": "D2", "入口 A": "A"}
WALK_NAME = {v: k for k, v in WALK_KEY.items()}
REF_RX = re.compile(r"(路線一|路線二|入口 A ?)?第 ([0-9]+)(?:([～、])([0-9]+))? 站")
FROM_LABEL = [   # 全文裡一段的標籤（開頭）→ 從哪裡來：照站名找的那一站，或一種；「第 N 站 AI 寫的…」照數字
    (("推來的那一行", "要查的那一句", "推來的已知", "附上的", "事件的意思", "對象的其他紀錄"), "推來"),
    (("你問的原話",), "你問"),
    (("手冊照〈查法表〉", "手冊寫的原因", "手冊建議的做法"), "翻手冊"),
    (("程式照 AI 寫的 check",), "先查"),
    (("下一站（datamap.stops",), "程式列下一站"),
    (("往下一層 AI 寫的 pick",), "AI 選"),
    (("執行結果",), "執行"),
    (("那一段原文", "程式交回", "交辦的報告"), "上一站"),
    (("AI 上一輪寫的", "上一輪的動作", "AI 回的（"), "上一輪"),
    (("資料地圖",), "地圖"),
    (("領域清單", "技能索引", "有骨架的技能", "工具（", "參數（", "長期記憶", "領域的名稱"), "文件"),
    (("程式填的", "程式接的字", "第幾個猜測"), "程式"),
]
DOC_TAGS = (("prompts/Memory.md", "長期記憶"), ("長期記憶", "長期記憶"), ("skills_system/handbooks", "手冊"), ("skills_system/maps", "地圖檔"),
            ("skills_system/tools", "工具說明"), ("工具（", "工具說明"), ("skills_system/SKILLS.md", "技能索引"), ("技能索引", "技能索引"),
            ("領域清單", "領域清單"), ("領域的名稱", "領域清單"), ("skills_system/", "技能說明"), ("有骨架的技能", "技能說明"), ("參數（", "技能說明"),
            ("evals/incidents/triggers.json", "觸發表"), ("evals/incidents/events.json", "事件目錄"))
KIND_HEAD = {"地圖": "資料地圖（程式照地圖檔＋那一刻的快照畫的）", "文件": "文件",
             "紀錄": "這一件的紀錄資料夾（log、那一刻的快照）", "提示檔": "提示檔（prompts/：人寫的規則與標題）",
             "程式": "程式自己填的（上限、編號、接的字、目前狀態）", "同一站": "這一段對話前面幾輪（同一站）"}
KIND_ORDER = ["站", "一樣", "同一站", "地圖", "紀錄", "文件", "提示檔", "程式"]


def first_ref(text, walk_key):
    """字裡第一個提到的站 → (路線, 第幾站, 到第幾站, match)；「第 4、5 站」到第幾站寫成 -5（兩站，不是一段）；沒有 → None。"""
    m = REF_RX.search(text)
    if not m:
        return None
    a = int(m.group(2))
    b = a if not m.group(3) else int(m.group(4)) if m.group(3) == "～" else -int(m.group(4))
    return (WALK_KEY[m.group(1).strip()] if m.group(1) else walk_key), a, b, m


def st_name(walk_key, n):
    return next(s["name"] for w in WALKS if w["key"] == walk_key for s in w["stations"] if s["n"] == n)


def by_name(wk, test, before=None):
    """這一條路名稱合 test 的站；before：第幾站之前最近的那一個。"""
    sts = [s["n"] for w in WALKS if w["key"] == wk for s in w["stations"] if test(s["name"]) and (before is None or s["n"] < before)]
    return (sts[-1] if before else sts[0]) if sts else None


def to_key(frag, wk, st, last):
    """「接到哪裡」的一段 → (去處, 說明)：去處是 (路線, 站, 到第幾站)、「人」或「不用」。"""
    got = first_ref(frag, wk)
    if got:
        w, a, b, m = got
        desc = (frag[:m.start()] + frag[m.end():]).replace("（）", "").strip(" ：:→")
        return ([(w, a, a), (w, -b, -b)] if b < 0 else [(w, a, b)]), desc
    if frag in ("—", ""):
        return "不用", ""
    if frag == "你" or frag.startswith(("回覆給值班的人", "你看到的回覆")):
        return "人", "" if frag == "你" else frag
    if frag.startswith("同一站"):
        return (wk, st["n"], st["n"]), frag[3:].strip(" ：:")
    if "回覆" in frag:
        return (wk, last, last), frag
    if frag.startswith("提煉"):            # 「提煉」＝提煉的那一站（路線二第 6 站，前一格寫過）
        got = [(w["key"], s["n"]) for w in WALKS for s in w["stations"] if "提煉" in s["name"]]
        if len(got) == 1:
            return (got[0][0], got[0][1], got[0][1]), frag
    if re.search(r"[\w-]+\.(md|json|jsonl)", frag):
        return "存檔", frag
    raise SystemExit(f"{WALK_NAME[wk]}第 {st['n']} 站：「{frag}」看不出接到哪一站（keys 的 to 或 out 要寫「第 N 站」）")


def dst_of(w, st):
    groups = {}
    rows = (st.get("keys") or []) + ((st.get("keys_more") or {}).get("rows") or [])
    last = w["stations"][-1]["n"]
    for r in rows or [{"path": "", "value": "", "to": st["out"]}]:
        for frag in [f.strip() for f in (r["to"].split("；") if rows else [r["to"]]) if f.strip()]:
            keys, desc = to_key(frag, w["key"], st, last)
            for key in (keys if isinstance(keys, list) else [keys]):
                groups.setdefault(key, []).append([r["path"], r["value"], desc])
    return groups


def origin(w, st, label, dsts):
    """全文一段的標籤 → 從哪裡來（("站", 路線, 第幾站) 或 (種類,)）。"""
    m = re.match(r"第 (\d+) 站", label)
    if m:
        return ("站", w["key"], int(m.group(1)))
    kind = next((k for heads, k in FROM_LABEL if label.startswith(heads)), None)
    if kind is None:
        raise SystemExit(f"{WALK_NAME[w['key']]}第 {st['n']} 站：不知道「{label}」從哪裡來（deck_data.py 的 FROM_LABEL 補一條）")
    wk, n = w["key"], st["n"]
    tests = {"推來": lambda s: s == "推來", "你問": lambda s: s == "你問", "翻手冊": lambda s: s.startswith("翻手冊"),
             "先查": lambda s: "先查" in s, "程式列下一站": lambda s: "程式列下一站" in s, "AI 選": lambda s: "AI 選" in s}
    if kind in tests:
        got = by_name(wk, tests[kind])
    elif kind == "執行":          # 前面最近的「執行」；沒有（整段領域 session 是一站）→ 照「接到哪裡」說執行結果交給這一站的
        got = by_name(wk, lambda s: s == "執行", before=n) or next(
            (s for s, gs in dsts[wk].items() for k, items in gs.items() if k != "人" and k != "不用" and k[1] == n and s != n
             and any("執行結果" in it[2] for it in items)), None)
    elif kind == "上一站":
        got = n - 1
    elif kind == "上一輪":        # 同一段對話：最後一次「整段再送」的那一站；這一站自己就是整段對話的 → 同一站
        mine = [first_ref(x["ref"], wk) for x in st["ai"]["input"] if "ref" in x]
        mine = [r[1] for r in mine if r[0] == wk]
        return ("站", wk, mine[-1]) if mine else ("同一站",)
    else:
        return (kind,)
    if got is None:
        raise SystemExit(f"{WALK_NAME[wk]}第 {n} 站：「{label}」要從「{kind}」那一站來，這一條路沒有")
    return ("站", wk, got)


def short_label(label):
    """標籤去掉括號裡的出處；「第 N 站 AI 寫的…」去掉站號（框的標題已經寫了）。"""
    return re.sub(r"^第 \d+ 站 ", "", re.sub(r"（[^（）]*）$", "", label)) if label.startswith("第 ") else label.split("（")[0]


def connect():
    dsts = {w["key"]: {st["n"]: dst_of(w, st) for st in w["stations"]} for w in WALKS}
    srcs = {}
    for w in WALKS:
        for st in w["stations"]:
            groups = collections.OrderedDict()

            def add(key, label, n):
                groups.setdefault(key, collections.OrderedDict())
                groups[key][label] = groups[key].get(label, 0) + n
            if st.get("ai"):
                for x in st["ai"]["input"]:
                    if "ref" in x:
                        rw, a, _, _ = first_ref(x["ref"], w["key"])
                        if rw == w["key"]:
                            add(("站", rw, a), "那一站送出的幾則（同一段對話，整段再送）", x["n"])
                        else:            # 別條路列過、一字不差的（同一份 system、技能清單…）：合成一格
                            add(("一樣", rw), f"第 {a} 站的 {x['role']}", x["n"])
                        continue
                    if "segs" not in x:      # 一段對話中間的每一輪（一輪一列的表）：這一站自己的
                        add(("同一站",), "中間每一輪（AI 回的與程式接著給的）", x["n"])
                        continue
                    for sg in x["segs"]:
                        key = ("提示檔",) if sg["c"] == "tpl" else origin(w, st, sg["l"], dsts)
                        add(key, sg["l"], sg.get("n") or len(sg["t"]))
                if st["ai"].get("tail"):
                    add(("程式",), "目前狀態（每次送出時接在最後）", st["ai"]["tail"]["n"])
            else:
                for r in st["reads"]:
                    for path in r[0].split("、"):
                        add(("紀錄",) if path.startswith("evals/results") else ("提示檔",) if path.startswith("prompts/") else ("文件",), path, 0)
            srcs[(w["key"], st["n"])] = groups
    # 互相補齊：A 交給 B（剛好第 B 站），B 的從哪裡來要有 A；B 從 A 來，A 的接到哪裡要有 B
    for w in WALKS:
        for n, gs in dsts[w["key"]].items():
            for key, items in gs.items():
                if isinstance(key, tuple) and key[0] == w["key"] and key[1] == key[2] and key[1] != n:
                    got = srcs[(w["key"], key[1])]
                    if ("站", w["key"], n) not in got:
                        got[("站", w["key"], n)] = collections.OrderedDict(
                            (f"{p}「{trunc_(v, 24)}」" if p else (d or "交給下一站的"), 0) for p, v, d in items)
    for (wk, n), gs in srcs.items():
        for key, labels in gs.items():
            if key[0] == "站" and key[2] != n:
                got = dsts[wk][key[2]]
                if not any(isinstance(k, tuple) and k[0] == wk and k[1] <= n <= k[2] for k in got):
                    got[(wk, n, n)] = [["", "", "、".join(short_label(x) for x in labels)]]
    for w in WALKS:
        for st in w["stations"]:
            gs = srcs[(w["key"], st["n"])]
            out = []
            for key in sorted(gs, key=lambda k: (KIND_ORDER.index(k[0]), k[1:] if k[0] in ("站", "一樣") else ())):
                if key[0] == "站":
                    head = f"第 {key[2]} 站　{st_name(key[1], key[2])}" if key[2] != st["n"] else KIND_HEAD["同一站"]
                elif key[0] == "一樣":
                    nums = list(dict.fromkeys(int(re.match(r"第 (\d+) 站", x).group(1)) for x in gs[key]))
                    head = f"跟{WALK_NAME[key[1]]}第 {'、'.join(map(str, nums))} 站一字不差的幾則（同一份 system、清單）"
                    out.append({"from": ["一樣", key[1], nums[0]], "head": head, "items": [[k, v] for k, v in gs[key].items()],
                                "chars": sum(gs[key].values())})
                    continue
                elif key[0] == "文件":
                    head = "文件（" + "、".join(dict.fromkeys(next((t for pre, t in DOC_TAGS if x.startswith(pre)), "文件") for x in gs[key])) + "）"
                else:
                    head = KIND_HEAD[key[0]]
                out.append({"from": list(key), "head": head, "items": [[short_label(k) if key[0] != "提示檔" else k, v] for k, v in gs[key].items()],
                            "chars": sum(gs[key].values())})
            st["src"] = out
            dd = []
            for key, items in dsts[w["key"]][st["n"]].items():
                if key == "人":
                    head = "你" if w["key"] == "A" else "值班的人"
                elif key == "存檔":
                    head = "存檔（之後查得到）"
                elif key == "不用":
                    head = "不用（程式不拿；整則留在對話裡）"
                elif key == (w["key"], st["n"], st["n"]):
                    head = "同一站的下一步"
                else:
                    pre = "" if key[0] == w["key"] else WALK_NAME[key[0]]
                    head = (f"{pre}第 {key[1]}～{key[2]} 站" if key[2] != key[1] else f"{pre}第 {key[1]} 站　{st_name(key[0], key[1])}")
                dd.append({"to": list(key) if isinstance(key, tuple) else [key], "head": head, "items": items})
            st["dst"] = sorted(dd, key=lambda g: (g["to"][0] in ("人", "存檔", "不用"), g["to"][0] == "不用", g["to"][0] != w["key"],
                                                  g["to"][1:] if len(g["to"]) > 1 else []))


def trunc_(s, n):
    return s if len(s) <= n else s[:n] + "…"


connect()
map_text = read("skills_system/maps/rmf_dispatch.md")

# ================================================================ 資料地圖（知識拓樸）一章：地圖檔、程式怎麼讀、在哪幾站進到 AI 的上下文
MAP_FILE = "skills_system/maps/rmf_dispatch.md"
map_nodes = [n for _, ns in datamap.load(os.path.join(P, "skills_system"))[0] for n in ns]
change_at = map_text.index("\n# 變更與設定")


def map_where(n):
    src = n["source"] or {}
    return ("推來那一刻的資源快照（" + src["list"] + "）" if "list" in src else "紀錄裡的每一種事件" if src.get("events") and not src.get("codes")
            else f"紀錄裡指定的 {len(src['codes'])} 種事件" if src.get("codes") else "車的 log 裡含某些字的行" if src.get("words")
            else "每台車自己的 log" if src.get("log") else "（看不懂）")


def map_section(name, text):
    """給 AI 看的那一份（datamap.render 的輸出）裡的一節。"""
    part = ("\n" + text).split(f"\n## {name}\n", 1)[1]
    return [f"## {name}"] + part.split("\n## ", 1)[0].rstrip("\n").split("\n")


snap = playbook.read_snapshot(FOLDER_D2)[1]
item_tb2 = next(x for x in snap["items"] if x["robot_id"] == "tb2")
robot_tb2 = next(x for x in snap["robots"] if x["robot_id"] == "tb2")
station_15 = next(x for x in snap["stations"] if x["station_id"] == item_tb2["station"])
assert os.path.exists(os.path.join(FOLDER_D2, "robot_tb2.log"))
cited_d2 = dc["user"].split("引用的行：\n", 1)[1].split("\n\n", 1)[0].split("\n")
mentions_d2 = datamap._mentions(cited_d2[0], map_nodes)
ev_node = next(n for n in map_nodes if n["name"] == "事件")
ev_line = next(x for x in map_section("事件", atlas_d2) if x.startswith("- 種類："))
assert all(g["target"] in ev_line for g in g_job["guesses"][:2] if g["check"] == "事件"), "列猜測的 target 不在地圖〈事件〉列的代碼裡"
governing = [(name, map_section(name, atlas_d2)) for name, v in mentions_d2 if not v]
stop_lines = dc["user"].split("【下一站】", 1)[1].split("\n", 1)[1].split("\n")
MAPCH = {
    "file": MAP_FILE, "version": re.search(r"^version:\s*(\S+)", map_text, re.M).group(1), "chars": len(map_text),
    "groups": [[g, [[n["name"], map_where(n), "、".join(f"{f} → {t}" for f, t in n["relations"]), len(n["affects"])]
                    for n in map_nodes if (map_text.index(f"\n## {n['name']}\n") > change_at) == (g != "東西")]]
               for g in ("東西", "變更與設定")],
    "labels": [["是什麼", "一兩句", "照原文", "—"],
               ["查法", "問系統的哪一種查詢（api_query …）", "照原文", "—"],
               ["資料", "程式查的地方：快照的哪一份清單、事件、指定代碼的事件、log 裡含某些字的行、{車} 的 log", "換成「資料在哪」：這一次的檔名、筆數",
                "render 數這一次有幾筆；stops 照它找下一站的資料"],
               ["欄位", "要解釋的欄位與意思", "照原文（這一次沒有資料時不給）", "—"],
               ["種類", "哪幾個欄位是「種類」", "後面附上這一次資料裡實際的值與筆數", "render 從這一次的資料算"],
               ["關係", "欄位 → 另一節：這個欄位的值，是另一節的哪一個", "照原文", "stops：回答引用的行裡這個欄位的值 → 那一節的對象 → 下一站"],
               ["影響", "這一節管哪幾種事件的行為", "只列推來的事件裡歸它管的（寫它一共管幾種）", "stops：引用的行是這幾種事件 → 這一節推來之前的紀錄列成下一站"],
               ["依據", "設計文件的出處", "不給（給人看的）", "—"]],
    "raw_item": [x[1] for x in block(MAP_FILE, "## 工作項")], "ai_item": map_section("工作項", atlas_d2),
    "raw_param": [x[1] for x in block(MAP_FILE, "## 系統參數")], "ai_param": map_section("系統參數", atlas_d2),
    "items": [{k: x[k] for k in ("item_id", "station", "robot_id", "stage")} for x in snap["items"]],
    "push_line": d2["push"]["event"],
    "demo": {"item": {k: item_tb2[k] for k in ("item_id", "station", "robot_id", "stage", "held")},
             "robot": {k: robot_tb2[k] for k in ("robot_id", "state", "activity", "waiting", "item_id", "target_station")},
             "station": {k: station_15[k] for k in ("station_id", "object_type", "occupants", "granted", "queue")},
             "own_log": "robot_tb2.log", "snapshot": rel(os.path.join(FOLDER_D2, "resources.json"))},
    "events_kinds": ev_line, "guesses": [[g["guess"], g["target"], g["check"]] for g in g_job["guesses"]],
    "looked": ("【程式查證】" + looked_d2).split("\n"),
    "cited": cited_d2, "mentions": mentions_d2, "event_relations": ["、".join(f"{f} → {t}" for f, t in ev_node["relations"])],
    "cited_fields": sorted(playbook.event_of(cited_d2[0].partition("　")[2])[1]),
    "governing": governing, "stops": stop_lines, "pick": dp_job["pick"], "reason": dp_job["reason"],
    "found": next(a for a in dd_job["answers"] if a["item"] == 1)["text"],
    "where": [["路線一第 3 站 核對手冊", "—", "不給地圖", 0],
              ["路線一第 5～9 站 查證（領域 session）", "datamap.render", "工作單最後的【資料地圖】（之後每一輪整段再送）", len(atlas_c1)],
              ["路線二第 3 站 列猜測", "datamap.render", "user 最後的【資料地圖】", len(atlas_d2)],
              ["路線二第 5 站 查證（領域 session）", "datamap.render", "工作單最後的【資料地圖】", len(atlas_d2)],
              ["路線二第 7～8 站 往下一層", "datamap.stops", "第 8 站的【下一站】（程式照關係、影響算好的，每一站附先查到的行）", len("\n".join(stop_lines))],
              ["路線二第 9 站 再交辦（領域 session）", "datamap.render", "工作單最後的【資料地圖】", len(atlas_d2)],
              ["入口 A（你問）", "—", "不用地圖（這一題不經過推來的事件那一條路）", 0]],
    "code": {"render": ref("agent_core/datamap.py", "def render("), "stops": ref("agent_core/datamap.py", "def stops("),
             "mentions": ref("agent_core/datamap.py", "def _mentions("), "parse": ref("agent_core/datamap.py", "def parse("),
             "call_render": ref("agent_core/pushed.py", "atlas = datamap.render("), "call_stops": ref("agent_core/pushed.py", "stops = datamap.stops(")},
}
assert len(map_nodes) == sum(len(g[1]) for g in MAPCH["groups"])
n_items = len(MAPCH["items"])
assert f"items，{n_items} 筆" in "\n".join(MAPCH["ai_item"]), "畫給 AI 看的〈工作項〉筆數跟快照的 items 對不上"
stages = collections.Counter(x["stage"] for x in MAPCH["items"])
assert all(f"{v} {n}" in "\n".join(MAPCH["ai_item"]) for v, n in stages.items()), "畫給 AI 看的 stage 的值跟快照對不上"
data = {
    "made": datetime.date.today().isoformat(),
    "head": subprocess.run(["git", "-C", P, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
            + ("＋還沒 commit 的修改" if subprocess.run(["git", "-C", P, "status", "--porcelain", "--", "agent_core", "prompts", "skills_system"],
                                                   capture_output=True, text=True, check=True).stdout.strip() else ""),
    "map_version": re.search(r"^version:\s*(\S+)", map_text, re.M).group(1),
    "num_ctx": NUM_CTX,
    "walks": WALKS, "docs": DOCS, "matrix": MATRIX, "map": MAPCH,
    "code": {"chat": ref("agent_core/perf.py", "res = ollama.chat("), "main_chat": ref("agent_core/conversation.py", "response = ollama.chat("),
             "investigate": ref("agent_core/pushed.py", "def investigate("), "settled": ref("agent_core/pushed.py", "answer_now = "),
             "guess_flag": ref("agent_core/config.py", "PUSHED_GUESS ="), "fit": ref("agent_core/domain_session.py", "def _fit(")},
}
json.dump(data, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(sys.argv[1], len(json.dumps(data, ensure_ascii=False)), "字；", sum(len(w["stations"]) for w in WALKS), "站；叫 AI", len(MATRIX), "次（矩陣）")
