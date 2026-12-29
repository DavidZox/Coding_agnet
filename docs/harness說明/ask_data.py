"""第 1 章「走一次：有人問」的資料（不是專案的程式；deck_data.py --ask 叫它）：capture.py 錄的那一次 → 一站一站。
每一站：誰叫它（檔案:行號，ref 現找）、讀了哪些文件、做了什麼、交給下一站；AI 的站另外有 AI 收到的每一則（每一段是從哪裡來的：照現在的
prompts/ 與 skills_system/ 一行一行對，對不到的是程式填的）、回覆格式、AI 回的、每一格程式拿去做什麼。
"""
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
MARK = re.compile(r"^<!-- @([\w.-]+) -->[ \t\r]*$", re.M)        # 同 agent_core/common/prompt_files.py
PH = re.compile(r"\{([\w\u4e00-\u9fff]+)\}")                       # 程式填的 {名稱}
TAIL = "\n\n[harness state]\n"                                       # 接在最後一則後面的目前狀態（prompts/harness/state_tail.md）
CATN = {"tpl": "提示檔的字（prompts/：人寫的規則與標題）", "doc": "文件的內容（技能說明、領域清單）",
        "prog": "程式填的、程式組的（名稱、數字、清單、格式）", "user": "人說的話", "ai": "AI 之前寫的（上一站或上一輪）",
        "data": "技能讀到的系統資料（#編號的原文）"}


def read(rel):
    with open(os.path.join(P, rel), encoding="utf-8") as f:
        return f.read()


def jl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


# ---------------------------------------------------------------- 每一行是從哪裡來的
class Sources:
    """prompts/ 每一則（<!-- @名稱 --> 分開；{名稱} 是程式填的）與 skills_system/ 的文件 → 一行一行對；對不到的再找文件裡的一段，最後才算程式的。"""

    def __init__(self, known):
        self.exact, self.rx, self.docs, self.chunks = {}, [], [], []
        self.prefer = None              # 這一次呼叫自己的提示檔（ai_view 照第一則設）：同一行在好幾份提示檔裡時先挑它
        for path in sorted(glob.glob(os.path.join(P, "prompts", "**", "*.md"), recursive=True)):
            rel = os.path.relpath(path, P)
            if rel.endswith("README.md"):
                continue
            text = read(rel)
            marks = list(MARK.finditer(text))
            entries = [(m.group(1), text[m.end():marks[k + 1].start() if k + 1 < len(marks) else len(text)]) for k, m in enumerate(marks)] \
                if marks else [(None, text)]
            cat = "tpl"
            for key, body in entries:
                label = rel + (f"〈{key}〉" if key else "")
                self.chunks += [(label, cat, x) for k, x in enumerate(PH.split(body)) if k % 2 == 0 and x.strip()]
                for line in body.split("\n"):
                    line = line.rstrip()
                    if not line.strip():
                        continue
                    if PH.search(line):
                        lit = PH.sub("", line)
                        if len(lit.strip()) >= 2:          # 4 個字以下的只認這一次呼叫自己的提示檔（line）
                            parts = PH.split(line)          # 字、名稱、字、名稱…
                            pat = "".join(re.escape(x) if k % 2 == 0 else "(.*?)" for k, x in enumerate(parts))
                            self.rx.append((re.compile(pat + r"\s*$"), label, cat, len(lit)))
                        continue
                    self.exact.setdefault(line, []).append((label, cat))
        for path in sorted(glob.glob(os.path.join(P, "skills_system", "**", "*.md"), recursive=True)):
            rel = os.path.relpath(path, P)
            text = read(rel)
            self.docs.append((rel, text))
            for line in text.split("\n"):
                if line.strip():
                    self.exact.setdefault(line.rstrip(), []).append((rel, "doc"))
        self.corpus = "\x00".join(t for _, t in self.docs)
        self.tcorpus = "\x00".join(t for _, _, t in self.chunks)
        self.whole = {}                 # 第一個字 → 兩個 {名稱} 之間完整的一段（4 個字以上，長的先試）
        for w in sorted({c[2].strip("\n") for c in self.chunks if len(c[2].strip()) >= 4 and "\n" not in c[2].strip("\n")}, key=len, reverse=True):
            self.whole.setdefault(w[0], []).append(w)
        self.known = sorted(known, key=lambda k: -len(k[0]))          # [(字, 種類, 來源)]：人說的、AI 寫的、系統資料

    @staticmethod
    def _longest(s, i, corpus, least):
        """s[i:] 開頭最長的、在 corpus 裡的一段（至少 least 個字）→ 那一段；沒有回空字串。"""
        lo, hi = least, len(s) - i
        if hi < lo or s[i:i + lo] not in corpus:
            return ""
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if s[i:i + mid] in corpus:
                lo = mid
            else:
                hi = mid - 1
        return s[i:i + lo]

    def spans(self, s):
        """一段字 → [(字, 種類, 來源)]：先標人說的、AI 寫的、系統資料，其他的找提示檔與文件的一段，再沒有就是程式的。"""
        marks = [None] * len(s)
        for t, c, label in self.known:
            if len(t) < 2:
                continue
            start = 0
            while True:
                k = s.find(t, start)
                if k < 0:
                    break
                if all(m is None for m in marks[k:k + len(t)]):
                    marks[k:k + len(t)] = [(c, label)] * len(t)
                start = k + len(t)
        out, i = [], 0
        while i < len(s):
            if marks[i] is not None:
                j = i
                while j < len(s) and marks[j] == marks[i]:
                    j += 1
                out.append((s[i:j], *marks[i]))
                i = j
                continue
            j = i
            while j < len(s) and marks[j] is None:
                j += 1
            gap, g = s[i:j], 0
            while g < len(gap):         # 提示檔的一段（程式把幾則拼在同一行）：20 個字以上，或剛好是兩個 {名稱} 之間完整的一段；文件的一段 20 個字以上（短的常是巧合）
                piece = self._longest(gap, g, self.tcorpus, 20) or next((w for w in self.whole.get(gap[g], ()) if gap.startswith(w, g)), "")
                if piece:
                    label, cat, _ = next(c for c in self.chunks if piece in c[2])
                    out.append((piece, cat, label))
                    g += len(piece)
                    continue
                piece = self._longest(gap, g, self.corpus, 20)
                if piece:
                    out.append((piece, "doc", next(rel for rel, t in self.docs if piece in t)))
                    g += len(piece)
                    continue
                out.append((gap[g], "prog", "程式"))
                g += 1
            i = j
        return out

    def _rank(self, label, prev):
        """同一行在好幾份裡時：先挑上一行那一份，再挑這一次呼叫自己的提示檔（例「人說的話：{said}」句型站與聽懂人話都有；以前挑排在前面的那一份）。"""
        return label == prev, label.split("〈")[0] == self.prefer

    def line(self, line, prev):
        """一行 → [(字, 種類, 來源)]。prev：上一行的來源（同一行在好幾份裡時照上一行的那一份）。"""
        hit = self.exact.get(line.rstrip())
        if hit:
            label, cat = max(hit, key=lambda h: self._rank(h[0], prev))
            return [(line, cat, label)]
        best = None
        for rx, label, cat, n in self.rx:
            m = rx.match(line) if n >= 4 or label.split("〈")[0] == self.prefer else None
            if m and (best is None or n > best[3] or (n == best[3] and self._rank(label, prev) > self._rank(best[1], prev))):
                best = (m, label, cat, n)
        if best:
            m, label, cat, _ = best
            out, last = [], 0
            for g in range(1, (m.lastindex or 0) + 1):
                a, b = m.span(g)
                if a > last:
                    out.append((line[last:a], cat, label))
                out += self.spans(line[a:b])
                last = b
            if last < len(line):
                out.append((line[last:], cat, label))
            return out
        return self.spans(line)

    def segs(self, text, whole=None):
        """一則訊息 → 照來源分好的段 [{t, c, l}]（相同來源接在一起；空行跟著上一段）。whole＝(種類, 來源)：整則同一個來源（AI 回的）。"""
        if whole:
            return [{"t": text, "c": whole[0], "l": whole[1]}]
        out, prev = [], None
        for k, line in enumerate(text.split("\n")):
            pieces = self.line(line, prev) if line.strip() else [(line, None, None)]
            if k < len(text.split("\n")) - 1:
                pieces = pieces[:-1] + [(pieces[-1][0] + "\n", pieces[-1][1], pieces[-1][2])] if pieces else [("\n", None, None)]
            for t, c, label in pieces:
                if c is None and out:
                    out[-1]["t"] += t
                    continue
                if c is None:
                    c, label = "prog", "程式"
                if out and out[-1]["c"] == c and out[-1]["l"] == label:
                    out[-1]["t"] += t
                else:
                    out.append({"t": t, "c": c, "l": label})
                prev = label
        return merge_small(out)


def merge_small(segs):
    """程式的一兩個標點夾在同一個來源中間：併回那個來源（不然一行切成好幾段，圖例都是雜訊）；數字、字母（編號）照舊算程式的。"""
    out = []
    for k, sg in enumerate(segs):
        if sg["c"] == "prog" and len(sg["t"].strip()) <= 2 and not any(ch.isalnum() for ch in sg["t"]) and out and k + 1 < len(segs) \
                and segs[k + 1]["l"] == out[-1]["l"]:
            out[-1]["t"] += sg["t"]
            continue
        if out and out[-1]["l"] == sg["l"] and out[-1]["c"] == sg["c"]:
            out[-1]["t"] += sg["t"]
        else:
            out.append(dict(sg))
    return out


# ---------------------------------------------------------------- 回覆格式（format）→ 人看得懂的幾行
def rule_of(s):
    t = s.get("type")
    if "enum" in s:
        return "只能是 " + "、".join(map(str, s["enum"]))
    if t == "string":
        return "字" + (f"（最多 {s['maxLength']} 字）" if "maxLength" in s else "")
    if t == "integer":
        return "整數"
    if t == "null":
        return "null（不做事）"
    if t == "array":
        n = (f"{s['minItems']}～{s['maxItems']} 筆" if "minItems" in s else f"最多 {s['maxItems']} 筆") if "maxItems" in s else ""
        it = s.get("items") or {}
        each = ("每筆" + rule_of(it)) if it.get("type") != "object" else "每筆 {" + "、".join(it.get("properties", {})) + "}"
        return "清單" + ("，" + n if n else "") + "，" + each
    if t == "object":
        return "{" + "、".join(s.get("properties", {})) + "}"
    return "—"


def schema_rows(s, path=""):
    """format → [(格子, 規定)]：物件攤開、清單裡的物件攤開、幾選一的每一種攤開。"""
    rows = []
    if "anyOf" in s:
        rows.append((path, "其中一種：" + "｜".join(rule_of(a) for a in s["anyOf"])))
        for a in s["anyOf"]:
            if a.get("type") == "object":
                rows += schema_rows(a, path)
        return rows
    if s.get("type") == "object":
        for k, v in s.get("properties", {}).items():
            rows += schema_rows(v, f"{path}.{k}" if path else k)
        return rows
    rows.append((path, rule_of(s)))
    it = s.get("items") or {}
    if s.get("type") == "array" and it.get("type") == "object":
        for k, v in it.get("properties", {}).items():
            rows += schema_rows(v, f"{path}[].{k}")
    return rows


def value_at(obj, path):
    """「action.task.items[].quote」→ 值（清單攤平）；沒有回 None。"""
    vals = [obj]
    for part in path.split("."):
        many = part.endswith("[]")
        key = part[:-2] if many else part
        nxt = []
        for v in vals:
            if not isinstance(v, dict) or key not in v:
                continue
            got = v[key]
            if many:
                nxt += list(got or [])
            else:
                nxt.append("null（不做事）" if got is None else got)
        vals = nxt
    if not vals:
        return None
    return vals if "[]" in path else vals[0]


def shown(v):
    if v is None:
        return "（沒有這一格）"
    if isinstance(v, str):
        return v if v else "（空的）"
    if isinstance(v, list) and all(isinstance(x, (str, int)) for x in v):
        return "、".join(map(str, v)) if v else "[]（空的）"
    return json.dumps(v, ensure_ascii=False)


# ---------------------------------------------------------------- 收集
ORDER = ["ask", "mood", "look", "gate", "task", "pick", "run", "say", "show"]       # 照領域手冊做的那一條（agent_core/domain_session._book）；
#   第一百一十次：句型站（mood）一站，先查（look）從第 1 站分出來——句型站在查名字之前（gate.start_turn），查名字時用到它判的


def collect(d, ref):
    ask = json.load(open(os.path.join(d, "ask.json"), encoding="utf-8"))
    out_ = json.load(open(os.path.join(d, "out.json"), encoding="utf-8"))
    logs = os.path.join(d, "logs")
    calls = jl(os.path.join(logs, "model_calls.jsonl"))

    def only(kind):
        found = sorted(glob.glob(os.path.join(logs, kind, "*", "job.json")))
        assert len(found) == 1, f"這一次要剛好一筆 {kind}：{found}"
        return json.load(open(found[0], encoding="utf-8")), os.path.dirname(found[0])
    (job, _), (gate, _) = only("domain_jobs"), only("gate_jobs")
    results = {}
    for path in sorted(glob.glob(os.path.join(logs, "tool_results", "*_*_*.md"))):
        m = re.match(r"\d+_\d+_(\d+)_", os.path.basename(path))
        if m:
            results[int(m.group(1))] = path
    turn, book = out_["turns"][0], job.get("book") or {}
    resp = [json.loads(c["response"]) for c in calls]
    kinds = ["mood" if "kind" in r else "first" if "reason" in r else "pick" if "picks" in r else "say" if "answers" in r else "?" for r in resp]
    assert kinds == ["mood", "first", "pick", "say"] and len(book.get("parts") or []) == 1 and not book["none"] and [x["skill"] for x in job["steps"]] == ["status_check"], \
        f"這一次不是「句型站判一種 → 主 session 挑一種 → 領域 session 挑手冊的一節 → 程式照做 → 寫一兩句」這四次：{kinds}、{[x['skill'] for x in job['steps']]}——ask_data.py 的站要跟著改，或再錄一次"
    mc = gate.get("mood_call") or {}
    assert mc.get("mood") and not mc.get("error"), f"這一次句型站沒有判出來：{mc}——例子要判出來的那一次，再錄一次"
    part, step = book["parts"][0], job["steps"][0]
    N = {k: n for n, k in enumerate(ORDER, 1)}                 # 站 → 第幾站

    def at(k):
        return f"第 {N[k]} 站"

    def body_of(path):
        t = open(path, encoding="utf-8").read()
        return t.split("\n---\n", 1)[1] if t.startswith("---\n") else t
    r1 = body_of(results[1]).strip()
    goal, items, kind = gate["goal"]["used"], job["items"], next(o for o in gate["options"] if o["id"] == gate["ai"]["pick"][0])
    known = [(ask["ask"], "user", f"人說的話（{at('ask')}）")] + [(q, "user", f"人說的話（{at('ask')}）") for q in items]
    known += [(goal, "ai", f"主 session 寫的 goal（{at('gate')}）"), (part["text"], "ai", f"領域 session 寫的那一兩句（{at('say')}）")]
    known += [(ln, "data", "#1 的原文：status_check 讀調度系統、程式寫的") for ln in r1.split("\n") if len(ln) > 8]
    src = Sources(known)

    # ---- AI 收到的：每一則、接在最後的目前狀態
    ai_station = dict(enumerate([N[k] for k in ("mood", "gate", "pick", "say")]))

    def ai_view(k):
        c, msgs, tail = calls[k], [], None
        src.prefer = None
        for i, m in enumerate(c["messages"], 1):
            text = m["content"]
            body, t = (text.split(TAIL, 1)[0], "[harness state]\n" + text.split(TAIL, 1)[1]) if TAIL in text else (text, None)
            row = {"i": i, "role": m["role"], "n": len(body), "segs": src.segs(body)}
            src.prefer = src.prefer or next((sg["l"].split("〈")[0] for sg in row["segs"] if sg["c"] == "tpl"), None)
            row["keys"] = sizes(row["segs"])
            msgs.append(row)
            if t is not None:
                tail = {"n": len(t), "segs": src.segs(t)}
        return {"input": msgs, "tail": tail, "total": sum(len(m["content"]) for m in c["messages"]),
                "format": [f"{p}　{r}" for p, r in schema_rows(c["format"])], "rules": dict(schema_rows(c["format"])),
                "resp": json.dumps(resp[k], ensure_ascii=False, indent=1), "ms": c["ms"], "parsed": resp[k]}

    views = {k: ai_view(k) for k in range(len(calls))}

    def key_rows(k, rows):
        """[(格子, 程式拿它做什麼, (檔案, 找的字), 接到哪裡, 誰)] → 每一列加上格式規定與這一次寫的。"""
        v = views[k]
        out = []
        for path, prog, code, to, who in rows:
            assert path in v["rules"], f"第 {ai_station[k]} 站的格式沒有「{path}」這一格：{list(v['rules'])}"
            out.append({"path": path, "rule": v["rules"][path], "value": shown(value_at(v["parsed"], path)), "prog": prog,
                        "code": ref(*code) if code else "", "to": to, "who": who})
        return out

    st = []

    def station(key, short, name, actor, mod, when, calls_, reads, out, **kw):
        """mod：這一站在哪一個模組（第 0 章〈系統框架〉；兩個的寫「A＋B」，前面那一個是主要的）。"""
        assert N[key] == len(st) + 1, f"站的順序跟 ORDER 不一樣：{key}"
        st.append(dict(n=N[key], key=key, short=short, name=name, actor=actor, mod=mod, when=when, calls=[(ref(f, s), say) for f, s, say in calls_],
                       reads=reads, out=out, **kw))

    look = [ln for ln in (gate.get("look") or "").split("\n") if ln.strip()]           # 〈先查〉：系統寫在那一句後面的那一則（第一行是說明，後面一個名字一行）
    found = "；".join(ln.lstrip("- ") for ln in look[1:])
    station("ask", "人問", "人在對話框問一句", "人", "介面", f"人在網頁的對話框打「{ask['ask']}」送出",
            [("web_app/server.py", "/api/send", "網頁收到一句"), ("web_app/flows.py", "def gate_turn", "先過第一關，再跑一回合"),
             ("agent_core/main_session/gate.py", "def start_turn", "一句進來：在等「對嗎？」時打的對或不對，程式照做（不是手冊的字，對不對站另外問 AI）"),
             ("evals/ops/worker.py", "raw = agent.ask_ai()", "這次錄的時候由評測的 worker 代替網頁送出（同一組函式）")],
            [("skills_system/conversation/HANDBOOK.md", "〈回「對嗎？」〉：在等「對嗎？」時，哪幾句算對、算不對（這一次沒有在等）")],
            f"不是「/」開頭、不是按鈕、沒有在等「對嗎？」→ 程式不接走，先判句型（{at('mood')}）",
            prog={"steps": [f"問的時候（{ask_time(ask)}）模擬的 S1 剛送出、tb1 接下了第 1 站",
                            "網頁一次處理一句（一把鎖）；追蹤、提醒在背景另外每秒讀，不受影響",
                            "程式先接它確定的：「/」指令、按鈕、在等「對嗎？」時打的對或不對。這一句都不是"],
                  "boxes": [{"title": "人打的字（原話一字不改）", "src": "out.json 的 turns[0].user", "lines": [ask["ask"]]}]})
    station("mood", "判句型", "句型站：在問、要它做事，還是不要", "AI", "主 session",
            "程式沒有接走：先另外叫一次 AI（不帶對話，只有現在幾點與這一句），從五種挑一種",
            [("agent_core/main_session/gate.py", "def _gate_mood", "叫句型站，判的記進這一句的紀錄"), ("agent_core/main_session/mood.py", "def judge", "送出去：規則＋現在幾點與那一句"),
             ("agent_core/common/schemas.py", "def kind_schema", "回覆格式：reason 先寫，kind 只能是五種之一（跟對不對站共用）")],
            [("prompts/harness/mood.md", "〈system〉五種各是什麼、怎麼分；〈user〉現在幾點與人說的話")],
            f"判成「{mc['mood']}」（{mc['group']}）→ {at('look')}",
            ai=views[0], keys=key_rows(0, [
                ("reason", "為什麼這樣判：只存進這一句的紀錄（第一關的 job.json 的 mood_call），程式不拿來用、網頁不顯示", ("agent_core/main_session/gate.py", "def _gate_mood"),
                 "只存紀錄", "—"),
                ("kind", "程式照它決定：在問、不要 → 手冊要它做事的那幾節的字不算；在問又說到名字 → 不准直接回；判不出來 → 不照句型擋",
                 ("agent_core/main_session/gate.py", 'job["doing"] = job["mood"] not in mood.NOT_DOING'), f"{at('look')}、{at('gate')}", "程式")]))
    sp, barred = gate.get("spoken") or {}, gate.get("barred") or {}
    words = "、".join(dict.fromkeys(f"「{w}」是〈{a}〉" for got in sp.values() for w, a in got))
    station("look", "先查", "程式先查這一句裡的名字", "程式", "檢索", "判好句型：AI 看到這一句之前，程式先查裡面的名字",
            [("agent_core/retrieval/lookup.py", "def _gate_look", "先查：句子裡的名字在各領域的名單上是什麼"), ("agent_core/retrieval/roster.py", "def match", "名字對名單"),
             ("agent_core/domain_session/handbook.py", "def spoken", "說到手冊認得的字：要它做事的那幾節，判成在問、不要時不算"),
             ("agent_core/main_session/gate.py", "def _gate_barred", "這一句不給挑的做法：下一站的格式不收")],
            [("skills_system/<領域>/SKILLS.md", "開頭的「名單：」：去哪裡查名字"), ("skills_system/rmf_dispatch/HANDBOOK.md", "第二部分每一節認得的字")],
            f"查到的接在人說的那一句後面（系統的位置）→ 主 session（{at('gate')}）",
            prog={"steps": [f"程式先查句子裡的名字：{found}（花 {(gate.get('roster') or {}).get('ms', 0)} 毫秒；只說是什麼，不說它現在怎樣——那是答案，要去查）",
                            f"說到手冊認得的字：{words}" if words else "沒有說到手冊認得的字（要它做事的那幾節的字，判成在問、不要時本來就不算）",
                            ("不給挑：" + "；".join(f"{k}（{v}）" for k, v in barred.items()) + f"——{at('gate')}的格式不收") if barred else "沒有不給挑的做法"],
                  "boxes": [{"title": "系統接在後面的那一則", "src": f"logs/gate_jobs/{gate['id']}/job.json 的 look", "lines": look}]})
    station("gate", "挑一種", "主 session：第一次回覆，先挑這句是哪一種", "AI", "主 session", "查好了：主 session 在同一段對話裡的第一次回覆，從對話手冊的清單挑一種",
            [("agent_core/main_session/gate.py", "def start_turn", "一句進來"), ("agent_core/main_session/gate.py", "def _gate_first", "第一次回覆（同一段對話，不另外叫看不到對話的 AI）"),
             ("agent_core/main_session/gate.py", "def handbook_block", "清單：對話手冊的每一種一行＋每個領域一行"), ("agent_core/main_session/gate.py", "def drawer_index", "目錄：先前的東西現在有幾行"),
             ("agent_core/common/schemas.py", "def first_schema", "回覆格式：reason、pick 排最前面")],
            [("skills_system/conversation/HANDBOOK.md", "對話手冊：分哪幾種"), ("skills_system/conversation/MAP.md", "對話知識拓樸：先前的東西的目錄"),
             ("skills_system/<領域>/SKILLS.md", "開頭那一句＝清單上的那一行"), ("prompts/harness/gate.md", "怎麼挑"), ("prompts/AGENT.md", "角色與規則"),
             ("prompts/harness/system_prompt.md", "各節的標題與規則"), ("prompts/harness/state_tail.md", "目前狀態")],
            f"挑了第 {kind['id']} 行「{kind['label']}」＋goal「{goal}」→ {at('task')}",
            ai=views[1], keys=key_rows(1, [
                ("reason", "為什麼挑這一種：存進這一句的紀錄，網頁右側顯示", ("agent_core/main_session/gate.py", "def _gate_save"), "人（右側）", "人"),
                ("pick", "要是清單上的編號（不是就在同一段對話裡再問一次）；程式照它做，不照 reply 說的", ("agent_core/main_session/gate.py", "def decide"), at("task"), "程式"),
                ("thought", "挑到領域時不用：這一則由程式重寫", None, "—", "—"), ("reply", "挑到領域時不用（挑到一般對話時，這就是回覆）", None, "—", "—"),
                ("action", "這一次是交給領域，只寫 goal；其他欄位程式寫", ("agent_core/common/schemas.py", "def first_schema"), at("task"), "程式"),
                ("action.task.goal", "核對名字：人說的沒掉、沒有編出來的 ✓ 才用；沒過就照原話", ("agent_core/main_session/gate.py", "def checked_goal"), at("task"), "程式")]))
    station("task", "交給領域", "程式照挑的做：把這一句交給調度系統的領域 session", "程式", "主 session", "挑的是「領域的事」：交辦單由程式照欄位寫，不叫 AI",
            [("agent_core/main_session/gate.py", "def task_of", "照欄位寫：goal＋每一句原話一項"), ("agent_core/main_session/conversation.py", "if self._program_reply:", "這一則程式寫好了：不叫模型"),
             ("agent_core/main_session/orchestrator.py", "def run_task", "交辦"), ("agent_core/domain_session/domain_session.py", "def _book(", "這個領域有手冊：先照手冊做")],
            [("skills_system/rmf_dispatch/HANDBOOK.md", "有沒有第二部分〈人問的事〉")], f"原話＋先查到的「{found}」一起帶過去 → {at('pick')}",
            prog={"steps": ["AI 寫的「要做什麼」核對過：人說的 S1 沒掉、沒有多出人沒說過的名字 ✓",
                            f"「要回答的」由程式照人的話切：「{'」「'.join(items)}」——一句一項，不靠 AI 分，不會漏",
                            f"開一個領域 session（工作的資料夾 logs/domain_jobs/{job['id']}/），原話、項目、剛剛查到的名字一起交過去，它不用再找一次",
                            "調度系統有手冊〈人問的事〉→ 先照手冊做；沒有手冊的領域才從技能清單自己選"],
                  "boxes": [{"title": "交辦收下的（job.json）", "src": f"logs/domain_jobs/{job['id']}/job.json",
                             "lines": [f"goal：{job['goal']}"] + [f"items[{k}]：{x}" for k, x in enumerate(items, 1)]}]})
    menu = [ln for ln in calls[2]["messages"][1]["content"].split("【手冊】", 1)[1].split("\n") if ln.strip()]
    station("pick", "挑一節", "領域 session：從手冊的目錄挑一節", "AI", "領域 session", "領域有手冊：程式把跟這一句有關的幾節列成目錄，AI 只挑是哪一件事，這一次不回答",
            [("agent_core/domain_session/domain_session.py", "def _book_pick", "挑"), ("agent_core/domain_session/handbook.py", "def menu", "目錄：只列跟查到的名字有關的節"),
             ("agent_core/common/schemas.py", "def handbook_pick_schema", "回覆格式：matter 只能是目錄的編號"), ("agent_core/domain_session/handbook.py", "def accept", "核對：問的東西要是那一節管的")],
            [("skills_system/rmf_dispatch/HANDBOOK.md", "第二部分：每一節的名稱、對象、查得到、人會怎麼說"), ("prompts/domain/handbook.md", "〈pick_system〉〈pick〉：怎麼挑")],
            f"挑了〈{part['ask']}〉→ {at('run')}",
            ai=views[2], keys=key_rows(2, [
                ("thought", "為什麼這樣挑：存進這一次的紀錄、右側看得到", ("agent_core/domain_session/domain_session.py", "def _book_pick"), "人（右側）", "人"),
                ("picks[].item", "第幾項；每一項都要挑到，漏了就再問一次", ("agent_core/domain_session/domain_session.py", "def _book_pick"), at("run"), "程式"),
                ("picks[].what", "他問的是哪一個東西：程式核對這一節管不管得到它", ("agent_core/domain_session/handbook.py", "def fits"), at("run"), "程式"),
                ("picks[].matter", "目錄的編號；挑「手冊沒有」就改讓它從技能清單自己查", ("agent_core/domain_session/handbook.py", "def plan"), at("run"), "程式")]))
    station("run", "照做", "程式照那一節寫的做：填名字、執行、存成 #1", "程式", "技能＋檢索", "挑好了：手冊那一節的〈做法〉程式照著做，不叫 AI 選技能、填參數",
            [("agent_core/domain_session/handbook.py", "def plan", "〈做法〉的格子填上這一句的名字"), ("agent_core/execution/guard.py", "def guard_check", "會改狀態的先問人（這一節沒有）"),
             ("skills_system/scripts/status_check_cmd.py", "def execute", "技能的腳本"), ("agent_core/retrieval/status.py", "def ask", "看名字決定：車、工作包、站"),
             ("agent_core/retrieval/walker.py", "class Walker", "照流程卡從第一筆走到現在"), ("agent_core/records/archive.py", "def _archive_tool_result", "結果全文存成 #編號")],
            [("skills_system/rmf_dispatch/HANDBOOK.md", f"〈{part['ask'].split('、')[0]}〉的做法"), ("skills_system/rmf_dispatch/rmf.service.json", "去哪裡讀：網頁、事件資料庫"),
             ("skills_system/rmf_dispatch/FLOWS.md", "工作包有哪幾步、每個字的意思"), ("skills_system/rmf_dispatch/dictionary.json", "事件代碼與點的說法")],
            f"#1 的結果 → {at('say')}",
            prog={"steps": [f"手冊寫「做法：status_check rmf {{工作包}}」，格子填上查到的名字 → {step['skill']} {step['args']}",
                            "只讀，不用問人；讀事件資料庫（這一包的每一筆）與網頁（位置、排程）",
                            "照流程卡走到現在：做完幾站、在等哪一步、等多久、車在哪；人常問的（開始了沒、要去哪幾站、還要多久、誰送的）一件一行",
                            f"第一行寫資料是幾點的；全文存成 #1"],
                  "boxes": [{"title": "#1 的全文（存檔）", "src": "logs/tool_results/" + os.path.basename(results[1]), "lines": open(results[1], encoding="utf-8").read().strip().split("\n")}]})
    station("say", "寫一兩句", "領域 session：照結果用一兩句回答", "AI", "領域 session＋核對", "查好了：AI 只做一件事，把結果說清楚",
            [("agent_core/domain_session/domain_session.py", "def _book_answer", "答"), ("agent_core/common/schemas.py", "def handbook_answer_schema", "回覆格式：一份結果一筆"),
             ("agent_core/verification/report_checks.py", "def _problems", "核對：號碼、名字、時間要在結果裡")],
            [("prompts/domain/handbook.md", "〈answer_system〉〈answer〉：怎麼答")], f"「{part['text']}」→ {at('show')}",
            ai=views[3], keys=key_rows(3, [
                ("answers[].part", "第幾份結果（問了兩件事就有兩份）", ("agent_core/domain_session/domain_session.py", "def _book_answer"), at("show"), "程式"),
                ("answers[].text", "核對：號碼、名字、時間都要在 #1 裡 ✓；沒過交回重寫一次，還是沒過就只給人看原文", ("agent_core/verification/report_checks.py", "def _problems"), at("show"), "程式")]))
    final, place = out_["replies"][-1], progress_at(ask)
    station("show", "給人看", "程式核對、附上原文、直接回給人、記一份", "程式", "核對＋介面", "寫好了：不再經過主 session 重講一次（重講會掉字），程式排好直接回",
            [("agent_core/domain_session/domain_session.py", "def _book_shown", "下面附系統查到的原文"), ("agent_core/main_session/gate.py", "def book_button", "「不是問這個」的按鈕"),
             ("web_app/server.py", "agent.case_end()", "這一句串成一份、放 👍／👎（四、細節：存檔）")],
            [], "人看到的回答（右邊）；下面有「不是問這個」與 👍／👎",
            notes=[f"對照：同一刻（問完 {place['after']:.2f} 秒）背景的追蹤自己寫的是「{place['tail']}」——兩邊用同一份位置的程式，說的是同一件事"],
            prog={"steps": ["AI 寫的號碼、名字、時間在 #1 裡都有 ✓",
                            "第一段是 AI 寫的那一兩句，下面「> 」開頭的是系統查到的原文：人看得到答案是照什麼說的",
                            "按「不是問這個」：帶著剛剛查到的，改讓 AI 從技能清單自己找",
                            "這一句的每一筆過程（第一關、手冊哪一節、用了哪個技能、最後這一則）串成一行存起來"],
                  "boxes": [{"title": "人看到的回答", "src": "out.json 的 replies（網頁上同一段字）", "lines": final.split("\n")}]})
    assert [x["n"] for x in st] == list(range(1, len(ORDER) + 1))
    perf = out_.get("perf") or []
    return {"ask": ask["ask"], "model": ask["model"], "dir": os.path.relpath(d, P), "run": os.path.basename(ask.get("run") or ""),
            "seconds": turn["seconds"], "calls": len(calls), "ai_ms": [c["ms"] for c in calls], "menu": len(menu),
            "load_ms": perf[0]["load_ms"] if perf else 0, "time": ask_time(ask), "stations": st, "cats": CATN, "final": final, "place": place, "say": part["text"],
            "found": found, "kind": kind["label"], "part": part["ask"], "step": {"skill": step["skill"], "args": step["args"]},
            "mood": mc["mood"], "mood_ms": mc["ms"]}


def sizes(segs):
    """一則裡每一個來源多少字（照第一次出現的順序）。"""
    out = {}
    for sg in segs:
        out.setdefault(sg["l"], [sg["c"], 0])
        out[sg["l"]][1] += len(sg["t"])
    return out


def ask_time(ask):
    import time
    return time.strftime("%H:%M:%S", time.localtime(ask["asked"]))


def progress_at(ask):
    """問的那一刻追蹤的進度那一行（｜後面是狀態記憶寫的車在哪）：問完之後的第一則。"""
    rows = []
    for f in glob.glob(os.path.join(ask["run"], "tracking", "*", "progress.jsonl")):
        rows += jl(f)
    after = sorted((p for p in rows if p["at"] >= ask["asked"] and "｜" in p["line"]), key=lambda p: p["at"])
    assert after, "那一次的 S1 沒有問完之後的進度（｜車在哪）"
    p = after[0]
    return {"after": p["at"] - ask["asked"], "line": p["line"], "tail": p["line"].split("｜", 1)[1]}
