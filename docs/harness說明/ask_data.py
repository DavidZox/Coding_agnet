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
MARK = re.compile(r"^<!-- @([\w.-]+) -->[ \t\r]*$", re.M)        # 同 agent_core/prompt_files.py
PH = re.compile(r"\{([\w\u4e00-\u9fff]+)\}")                       # 程式填的 {名稱}
TAIL = "\n\n[harness state]\n"                                       # 接在最後一則後面的目前狀態（prompts/harness/state_tail.md）
CATN = {"tpl": "提示檔的字（prompts/：人寫的規則與標題）", "doc": "文件的內容（技能說明、領域清單、長期記憶）",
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
        for path in sorted(glob.glob(os.path.join(P, "prompts", "**", "*.md"), recursive=True)):
            rel = os.path.relpath(path, P)
            if rel.endswith("README.md"):
                continue
            text = read(rel)
            marks = list(MARK.finditer(text))
            entries = [(m.group(1), text[m.end():marks[k + 1].start() if k + 1 < len(marks) else len(text)]) for k, m in enumerate(marks)] \
                if marks else [(None, text)]
            cat = "doc" if rel == "prompts/Memory.md" else "tpl"
            for key, body in entries:
                label = rel + (f"〈{key}〉" if key else "")
                self.chunks += [(label, cat, x) for k, x in enumerate(PH.split(body)) if k % 2 == 0 and x.strip()]
                for line in body.split("\n"):
                    line = line.rstrip()
                    if not line.strip():
                        continue
                    if PH.search(line):
                        lit = PH.sub("", line)
                        if len(lit.strip()) >= 4:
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

    def line(self, line, prev):
        """一行 → [(字, 種類, 來源)]。prev：上一行的來源（同一行在好幾份裡時照上一行的那一份）。"""
        hit = self.exact.get(line.rstrip())
        if hit:
            label, cat = next((h for h in hit if h[0] == prev), hit[0])
            return [(line, cat, label)]
        best = None
        for rx, label, cat, n in self.rx:
            m = rx.match(line)
            if m and (best is None or n > best[3] or (n == best[3] and label == prev)):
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
STATES = ([None, "domains", "skill", None, "report", None], [None, "domains", "skill", None, "report", "report", None])   # 認得的兩種：一次回報就過、交回補一次


def collect(d, ref):
    ask = json.load(open(os.path.join(d, "ask.json"), encoding="utf-8"))
    out_ = json.load(open(os.path.join(d, "out.json"), encoding="utf-8"))
    logs = os.path.join(d, "logs")
    calls = jl(os.path.join(logs, "model_calls.jsonl"))

    def only(kind):
        found = sorted(glob.glob(os.path.join(logs, kind, "*", "job.json")))
        assert len(found) == 1, f"這一次要剛好一筆 {kind}：{found}"
        return json.load(open(found[0], encoding="utf-8")), os.path.dirname(found[0])
    (job, jdir), (gate, _) = only("domain_jobs"), only("gate_jobs")
    results = {}
    for path in sorted(glob.glob(os.path.join(logs, "tool_results", "*_*_*.md"))):
        m = re.match(r"\d+_\d+_(\d+)_", os.path.basename(path))
        if m:
            results[int(m.group(1))] = path
    turn = out_["turns"][0]
    resp = [json.loads(c["response"]) for c in calls]
    states = [r.get("state") for r in resp]
    assert states in STATES and resp[0].get("pick") and gate["decision"]["action"] == "交辦" and [x["skill"] for x in job["steps"]] == ["status_check"], \
        f"這一次的 AI 呼叫不是「主 session 的第一次回覆挑領域、領域 session（選領域、選 status_check、填表單、回報（可以交回補一次））、主 session 依報告回答」：" \
        f"{states}、{[x['skill'] for x in job['steps']]}——ask_data.py 的站要跟著改，或再錄一次"
    first, last, dom = resp[0], resp[-1], resp[1:-1]
    again = len(dom) == 5                                      # 回報少了、程式交回補了一次
    order = ["ask", "gate", "task", "domains", "skills", "skill", "form", "run", "report"] + (["back", "again"] if again else []) + ["check", "answer", "show"]
    N = {k: n for n, k in enumerate(order, 1)}                 # 站 → 第幾站

    def at(k):
        return f"第 {N[k]} 站"

    def body_of(path):
        t = open(path, encoding="utf-8").read()
        return t.split("\n---\n", 1)[1] if t.startswith("---\n") else t
    r1 = body_of(results[1]).strip()
    goal, items, pick = gate["goal"]["used"], job["items"], next(o for o in gate["options"] if o["id"] == gate["ai"]["pick"][0])
    known = [(ask["ask"], "user", f"人說的話（{at('ask')}）")] + [(q, "user", f"人說的話（{at('ask')}）") for q in items]
    known += [(goal, "ai", f"主 session 寫的 goal（{at('gate')}）")]
    for k, r in (("report", dom[3]),) + ((("again", dom[4]),) if again else ()):
        known += [(a["text"], "ai", f"領域 session 回報的 text（{at(k)}）") for a in r["answers"]] + [(r["reply"], "ai", f"領域 session 回報的 reply（{at(k)}）")]
    known += [(ln, "data", "#1 的原文：status_check 讀調度系統、程式寫的一句") for ln in r1.split("\n") if len(ln) > 8]
    src = Sources(known)

    # ---- AI 收到的：每一則（跟之前的站一樣的寫「跟第幾站」）、接在最後的目前狀態
    seen_body, seen_tail = {}, {}
    ai_station = dict(enumerate([N[k] for k in ["gate", "domains", "skill", "form", "report"] + (["again"] if again else []) + ["answer"]]))

    def same(a, b):
        try:
            return json.loads(a) == json.loads(b)
        except ValueError:
            return a == b

    def wrote(text):
        """對話裡 assistant 那一則是誰寫的：AI 回的（第幾站；存進對話的是整理過的 JSON，照內容比），或程式寫好的那一則（交辦單）。"""
        n = next((ai_station[k] for k, c in enumerate(calls) if same(c["response"], text)), None)
        return ("ai", f"AI 回的（第 {n} 站）") if n else ("prog", f"程式寫好的那一則：交辦單（{at('task')}）")

    def ai_view(k):
        c = calls[k]
        n = ai_station[k]
        msgs, tail = [], None
        for i, m in enumerate(c["messages"], 1):
            text = m["content"]
            body, t = (text.split(TAIL, 1)[0], "[harness state]\n" + text.split(TAIL, 1)[1]) if TAIL in text else (text, None)
            row = {"i": i, "role": m["role"], "n": len(body)}
            if body in seen_body:
                row["ref"] = seen_body[body]
            else:
                seen_body[body] = f"第 {n} 站的第 {i} 則"
                row["segs"] = src.segs(body, wrote(text) if m["role"] == "assistant" else None)
                row["keys"] = sizes(row["segs"])
                if m["role"] == "assistant" and row["segs"][0]["c"] == "prog":
                    row["prog"] = True
            msgs.append(row)
            if t is not None:
                tail = {"n": len(t)}
                if t in seen_tail:
                    tail["ref"] = seen_tail[t]
                else:
                    seen_tail[t] = f"第 {n} 站"
                    tail["segs"] = src.segs(t)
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

    r_head, r_say = (r1.split("\n") + [""])[:2]
    st = []

    def station(key, short, name, actor, when, calls_, reads, out, **kw):
        assert N[key] == len(st) + 1, f"站的順序跟 order 不一樣：{key}"
        st.append(dict(n=N[key], key=key, short=short, name=name, actor=actor, when=when, calls=[(ref(f, s), say) for f, s, say in calls_],
                       reads=reads, out=out, **kw))

    listed = "」「".join(items)
    look = [ln for ln in (gate.get("look") or "").split("\n") if ln.strip()]           # 〈先查〉：系統寫在那一句後面的那一則（第一行是說明，後面一個名字一行）
    found = "；".join(ln.lstrip("- ") for ln in look[1:])
    station("ask", "人問、先查", "人在對話框問一句，程式先查裡面的名字", "人", f"人在網頁的對話框打「{ask['ask']}」送出",
            [("web_app/server.py", "/api/send", "網頁收到一句"), ("web_app/flows.py", "def gate_turn", "先過第一關，再跑一回合"),
             ("agent_core/gate.py", "def _gate_look", "先查：句子裡的名字在各領域的名單上是什麼"), ("agent_core/roster.py", "def match", "名字對名單"),
             ("evals/ops/worker.py", "raw = agent.ask_ai()", "這次錄的時候由評測的 worker 代替網頁送出（同一組函式）")],
            [("skills_system/<領域>/SKILLS.md", "開頭的「名單：」：去哪裡查名字")],
            "不是「/」開頭、不是按鈕、沒有在等「對嗎？」→ 程式不接走，查完名字交給主 session（下一站）",
            prog={"steps": [f"問的時候（{ask_time(ask)}）tb1 剛接下第 1 站「FR取貨」的工作（模擬的 S1，資源監控：工作項已確認）",
                            "網頁一次處理一句（一把鎖）；追蹤、提醒在背景另外每秒讀，不受影響",
                            "程式先接它確定的：「/」指令、按鈕、在等「對嗎？」時打的對或不對。這一句都不是"]
                           + ([f"程式先查句子裡的名字：{found}（花 {(gate.get('roster') or {}).get('ms', 0)} 毫秒；只說是什麼，不說它現在怎樣——那是答案，要去查）"] if look else []),
                  "boxes": [{"title": "人打的字（原話一字不改）", "src": "out.json 的 turns[0].user", "lines": [ask["ask"]]}]
                           + ([{"title": "系統接在後面的那一則", "src": f"logs/gate_jobs/{gate['id']}/job.json 的 look", "lines": look}] if look else [])})
    station("gate", "先挑一種", "主 session：第一次回覆，先挑這句是哪一種", "AI", "程式沒有先接走：主 session 在同一段對話裡的第一次回覆，先從對話手冊的清單挑一種",
            [("agent_core/gate.py", "def start_turn", "一句進來"), ("agent_core/gate.py", "def _gate_first", "第一次回覆（同一段對話，不另外叫看不到對話的 AI）"),
             ("agent_core/gate.py", "def handbook_block", "清單：對話手冊的每一種一行＋每個領域一行"), ("agent_core/gate.py", "def drawer_index", "目錄：先前的東西現在有幾行"),
             ("agent_core/schemas.py", "def first_schema", "回覆格式：reason、pick 排最前面")],
            [("skills_system/conversation.md", "對話手冊：分哪幾種"), ("skills_system/conversation_map.md", "對話知識拓樸：先前的東西的目錄"),
             ("skills_system/<領域>/SKILLS.md", "開頭那一句＝清單上的那一行"), ("prompts/harness/gate.md", "怎麼挑"), ("prompts/AGENT.md", "角色與規則"),
             ("prompts/harness/system_prompt.md", "各節的標題與規則"), ("prompts/harness/state_tail.md", "目前狀態")],
            f"挑了第 {pick['id']} 行「{pick['label']}」＋goal「{goal}」→ {at('task')}",
            ai=views[0], keys=key_rows(0, [
                ("reason", "為什麼挑這一種：存進這一句的紀錄，網頁右欄顯示", ("agent_core/gate.py", "def _gate_save"), "人（右欄）", "人"),
                ("pick", "要是清單上的編號（不是就在同一段對話裡再問一次）；程式照它做，不照 reply 說的", ("agent_core/gate.py", "def decide"), at("task"), "程式"),
                ("thought", "挑到交辦時不用：這一則由程式重寫", None, "—", "—"), ("reply", "挑到交辦時不用（挑到一般對話時，這就是回覆）", None, "—", "—"),
                ("action", "這一次是交辦，只寫 goal；其他欄位程式寫", ("agent_core/schemas.py", "def first_schema"), at("task"), "程式"),
                ("action.task.goal", "核對名字：人說的沒掉、沒有編出來的 ✓ 才用；沒過就照原話", ("agent_core/gate.py", "def checked_goal"), f"{at('domains')}：【子目標】", "AI")]))
    station("task", "寫交辦單", "程式照挑的做：寫交辦單、開領域 session", "程式", "挑的是「領域的事」：交辦單由程式照欄位寫，不叫 AI",
            [("agent_core/gate.py", "def task_of", "照欄位寫：goal＋每一句原話一項"), ("agent_core/conversation.py", "if self._program_reply:", "這一則程式寫好了：不叫模型"),
             ("agent_core/orchestrator.py", "def run_task", "交辦"), ("agent_core/orchestrator.py", "def _check_task", "再核對一次：原話、項目數、沒交辦過一樣的")],
            [], f"子目標＋要回答的 {len(items)} 項（都是人的原話）→ {at('domains')}",
            prog={"steps": [f"goal 裡有人說的「tb1」✓、沒有人沒說過的名字 ✓ → 用它當「要做什麼」",
                            f"「要回答的」由程式照人的話切：「{listed}」——一句一項，不靠 AI 分，不會漏",
                            f"照交辦的規則再核對：是人的原話、{len(items)} 項（上限 6）、這一回合沒交辦過一樣的 ✓",
                            f"開一個領域 session（工作的資料夾 logs/domain_jobs/{job['id']}/），把子目標、{len(items)} 項、人原本的整句交過去"],
                  "boxes": [{"title": "交辦收下的（job.json）", "src": f"logs/domain_jobs/{job['id']}/job.json",
                             "lines": [f"goal：{job['goal']}"] + [f"items[{k}]：{x}" for k, x in enumerate(items, 1)]}]})
    station("domains", "選領域", "領域 session：選領域", "AI", "交辦收下了：領域 session 的第一輪（第一輪一定是選領域）",
            [("agent_core/domain_session.py", "def start", "開始"), ("agent_core/domain_session.py", "def _first", "第一則：子目標、項目、原始問題"),
             ("agent_core/domain_session.py", "def _system", "system prompt：session.md＋領域清單＋長期記憶"),
             ("agent_core/schemas.py", "def domain_session_schema", "回覆格式：state 三選一、domains 只能從清單選")],
            [("prompts/domain/session.md", "領域 session 的規則、每一則的標題"), ("skills_system/DOMAIN.md", "〈領域〉：每個領域管什麼、不包含什麼"),
             ("prompts/Memory.md", "長期記憶"), ("prompts/harness/state_tail.md", "自己的動態區：容器、ROS 2")],
            f"state＝domains，domains＝{'、'.join(dom[0]['domains'])} → {at('skills')}",
            ai=views[1], keys=key_rows(1, [
                ("thought", "記在這一次的選擇（job.json 的 picks）與進度「🧭 選領域：…」", ("agent_core/domain_session.py", "def _domains"), "人（畫面的進度）", "人"),
                ("state", "程式照它分三條路：選領域／用一個技能／回報（第一輪一定要選領域）", ("agent_core/domain_session.py", "def _loop"), at("skills"), "程式"),
                ("domains", "格式只給清單上的 4 個；程式再核對、記下（重選有上限）", ("agent_core/domain_session.py", "def _domains"), f"{at('skills')}：照它組技能清單", "程式"),
                ("skill", "這一輪用不到（寫空的）", None, "—", "—"), ("answers", "這一輪用不到", None, "—", "—"),
                ("reply", "這一輪用不到（回報時才當總結）；整則留在領域 session 的對話裡", None, "—", "—")]))
    station("skills", "技能清單", "給技能清單", "程式", "選的領域核對過：程式照那個領域的文件組技能清單，接在對話後面",
            [("agent_core/domain_session.py", "def _domains", "核對選的領域在清單裡、沒超過重選上限"),
             ("agent_core/domain_session.py", "def _skills_text", "照領域的 SKILLS.md 與技能規格組清單"), ("agent_core/prompt.py", "def _background_block", "這個領域有背景的技能：多接一段現在在背景追的")],
            [("skills_system/rmf_dispatch/SKILLS.md", "調度系統領域的〈做法〉、查法、讀法"), ("skills_system/tools/<技能>.md", "每個技能一行說明＋args 的寫法"),
             ("prompts/domain/session.md", "清單的標題與說明")],
            f"【技能清單】接在對話後面 → {at('skill')}",
            prog={"steps": [f"{'、'.join(dom[0]['domains'])} 在清單裡 ✓ → 記下這一次的選擇（job.json 的 picks）",
                            f"組【技能清單】：領域的〈做法〉（照 SKILLS.md）＋每個技能一行說明與 args 的寫法（{views[2]['input'][3]['n']:,} 字）",
                            "接在領域 session 的對話後面；下一輪 AI 從裡面選一個技能（只寫名稱）"],
                  "boxes": [{"title": f"【技能清單】的開頭（全文在{at('skill')}的全文頁）", "src": f"logs/domain_jobs/{job['id']}/job.json 的 messages",
                             "lines": calls[2]["messages"][3]["content"].split("\n")[:12] + ["…"]}]})
    station("skill", "選技能", "領域 session：選一個技能", "AI", "技能清單給了：這一輪選一個技能（只寫名稱）",
            [("agent_core/domain_session.py", "def _loop", "每一輪：照 state 走"), ("agent_core/domain_session.py", "def _skill", "選的技能要在清單裡，給參數表單")],
            [("skills_system/rmf_dispatch/SKILLS.md", "〈做法〉：「機器人現在在哪、要去哪一站：status_check rmf <機器人>」"),
             ("skills_system/tools/status_check.md", "status_check 的一行說明")],
            f"skill＝{dom[1]['skill']} → 程式給它的參數表單（{at('form')}）",
            ai=views[2], keys=key_rows(2, [
                ("thought", "跟 reply 一起記進這一步（job.json 的 steps）；進度「🧭 選技能：…」；結果太長要提煉時，提煉照它知道這一步要找什麼",
                 ("agent_core/domain_session.py", "def _form("), "人（畫面的進度）", "人"),
                ("state", "程式照它走「用一個技能」", ("agent_core/domain_session.py", "def _loop"), at("form"), "程式"),
                ("domains", "跟現在的一樣：不換（寫了別的領域時程式照改選的規則換）", ("agent_core/domain_session.py", "def _skill"), "—", "程式"),
                ("skill", "要在技能清單裡（程式核對 ✓）→ 給它的參數表單", ("agent_core/domain_session.py", "def _skill"), f"{at('form')}：【參數表單】", "程式"),
                ("answers", "這一輪用不到", None, "—", "—"),
                ("reply", "記進這一步；提煉時一起看", ("agent_core/domain_session.py", "pending = {\"skill\": name"), at("run"), "程式")]))
    station("form", "填參數", "領域 session：填參數表單", "AI", "選了技能：程式給那個技能的參數表單，這一輪只填它",
            [("agent_core/domain_session.py", "def _form_text", "表單：照技能規格的 args 寫法"), ("agent_core/schemas.py", "def domain_form_schema", "回覆格式：只有 thought 與 args")],
            [("skills_system/tools/status_check.md", "args 的寫法：<服務> <對象>"), ("prompts/domain/session.md", "〈form_tool〉表單的說明")],
            f"args＝{dom[2]['args']}（服務、人說的名字）→ {at('run')}",
            ai=views[3], keys=key_rows(3, [
                ("thought", "不用（存在 calls.jsonl 與對話裡）", None, "—", "—"),
                ("args", "拿掉照抄的工具名稱 → 照 status_check 的寫法核對（寫錯交回重填一次）→ 跟之前一樣的不執行 → 確認關卡 → 執行",
                 ("agent_core/domain_session.py", "def _form_turn"), f"{at('run')}：執行", "程式")]))
    station("run", "執行", "執行技能：程式看名字、寫成一句、存成 #1", "程式", "表單填好了：程式核對、過確認關卡、執行，結果存檔再接進對話",
            [("agent_core/guard.py", "def guard_check", "會改狀態的先問人"), ("skills_system/scripts/status_check_cmd.py", "def main", "技能的腳本"),
             ("agent_core/status.py", "def ask", "看名字決定：車、每一台、工作包"), ("agent_core/places.py", "def describe", "位置 → 一句話"),
             ("agent_core/archive.py", "def _archive_tool_result", "結果全文存成 #編號"), ("agent_core/domain_session.py", "def _record", "結果接進領域 session 的對話")],
            [("skills_system/rmf_dispatch/rmf.service.json", "網頁的位址、車與點的欄位、事件資料庫的讀法"), ("skills_system/rmf_dispatch/dictionary.json", "點與區域的說法"),
             ("skills_system/rmf_dispatch/FLOWS.md", "工作包的名字在哪一筆")],
            f"#1 的結果（全文）接在對話後面 → {at('report')}",
            prog={"steps": [f"args「{dom[2]['args']}」照 status_check 的寫法 ✓；這個領域 session 沒做過一樣的 ✓；只讀，不用問人",
                            "程式看名字：即時狀態裡有「tb1」這台車 → 問的是車（不是車才去對工作包；寫「全部」是每一台）",
                            "讀一次網頁（拓樸、資源監控、排程）→ 在哪兩點之間、在哪一區、手上的工作包（名字照事件資料庫寫）與要去的點，寫成一句",
                            f"開頭寫資料是幾點的（{(re.search(r'[0-9]{2}:[0-9]{2}:[0-9]{2}', r_head) or [''])[0]}）；全文存成 #1，前面加「存檔 #1：回報時 refs 可以寫 #1」接進對話"],
                  "boxes": [{"title": "#1 的全文（存檔）", "src": "logs/tool_results/" + os.path.basename(results[1]),
                             "lines": open(results[1], encoding="utf-8").read().strip().split("\n")}]})
    report_keys = [
        ("thought", "不用（存在 calls.jsonl 與對話裡）", None, "—", "—"),
        ("state", "程式照它走「回報」：核對、收尾", ("agent_core/domain_session.py", "def _report_state"), at("back" if again else "check"), "程式"),
        ("domains", "回報時用不到", None, "—", "—"), ("skill", "回報時用不到", None, "—", "—"),
        ("answers[].item", "格式只給 1～項目數；程式照編號對到項目，少一項就交回", ("agent_core/answers.py", "def answer_problems"), at("back" if again else "check"), "程式"),
        ("answers[].status", "answered 要有出處；not_found 要寫原因", ("agent_core/answers.py", "def answer_problems"), at("back" if again else "check"), "程式"),
        ("answers[].text", "寫進報告的「每一項的回答」；照原文寫的編號要在引用的那幾行（程式核對）", ("agent_core/domain_session.py", "def _report"), f"{at('answer')}：主 session 看到報告", "AI"),
        ("answers[].refs", "要是這個 session 的存檔（#1 ✓）", ("agent_core/domain_session.py", "def _problems"), at("back" if again else "check"), "程式"),
        ("reply", "報告的「總結」", ("agent_core/domain_session.py", "def _report"), at("answer"), "AI")]
    got = [a["item"] for a in dom[3]["answers"]]
    station("report", "回報", "領域 session：回報", "AI", "#1 接進對話：這一輪看了結果決定再查或回報",
            [("agent_core/domain_session.py", "def _ask", "叫模型：最後一則接目前狀態、每一次記 calls.jsonl"), ("agent_core/domain_session.py", "def _loop", "照 state 走")],
            [], (f"answers 只有第 {'、'.join(map(str, got))} 項，少了一項 → {at('back')}" if again else f"answers：{len(got)} 項都答了、出處 #1 → {at('check')}"),
            ai=views[4], keys=key_rows(4, report_keys))
    if again:
        note = calls[5]["messages"][-1]["content"].split(TAIL, 1)[0]
        late = "".join(a["text"] for a in dom[4]["answers"] if a["item"] not in got)       # 第一次漏的那幾項，補上時寫的
        knew = any(w in dom[3]["thought"] for w in re.findall(r"「([^」]+)」", late))          # 第一次的 thought 裡其實寫到了
        station("back", "少一項", "核對回報：少一項，交回補", "程式", "領域 session 回報了：程式先照項目一項一項對",
                [("agent_core/domain_session.py", "def _report_state", "回報的核對"), ("agent_core/answers.py", "def answer_problems", "每一項都要有、出處、照原文寫的事實")],
                [("prompts/domain/session.md", "〈answers_fix〉交回的說明")], f"寫明少了哪一項，交回一次 → {at('again')}",
                prog={"steps": [f"要回答的有 {len(items)} 項，AI 只回了第 {'、'.join(map(str, got))} 項",
                                ("它在 thought 裡其實寫到了另一項，answers 卻漏了。" if knew else "") + "少了幾項由程式數，不靠 AI 自己記得",
                                "交回一次：寫明是哪一項、為什麼；要再查也可以，這一次答案就在 #1 裡"],
                      "boxes": [{"title": "交回去的那一則", "src": f"logs/domain_jobs/{job['id']}/job.json 的 messages", "lines": note.strip().split("\n")}]})
        station("again", "補回報", "領域 session：補上再回報", "AI", "程式交回：照說明補上少的那一項",
                [("agent_core/domain_session.py", "def _ask", "叫模型（同一段對話，看得到交回的那一則）")], [],
                f"answers：{len(dom[4]['answers'])} 項都答了、出處 #1 → {at('check')}", ai=views[5],
                keys=key_rows(5, [(p, t, c, to.replace(at("back"), at("check")), w) for p, t, c, to, w in report_keys]))
    station("check", "核對報告", "核對回報、寫報告、存成 #2", "程式", "每一項都有了：程式核對出處與寫的字，過了寫報告交回主 session",
            [("agent_core/domain_session.py", "def _report_state", "回報的核對"), ("agent_core/gaps.py", "def questions", "還沒查清楚的寫成問句交回"),
             ("agent_core/answers.py", "def answer_problems", "出處、照原文寫的事實"), ("agent_core/domain_session.py", "def _report", "寫報告"),
             ("agent_core/orchestrator.py", "def _task_finish", "報告存成 #編號，交回主 session")],
            [("prompts/harness/domain.md", "交回主 session 時報告前後的說明")], f"#2（報告）＋「這一回合要回答的項目」→ {at('answer')}",
            prog={"steps": [f"{len(items)} 項都有 ✓；出處 #1 是這個 session 的存檔 ✓；回答裡的站號、名字在 #1 裡 ✓",
                            f"還沒查清楚的地方（常數沒寫值、自己寫了查不到…）：{job['gap_checks'][0]} 處 → 不用再交回",
                            "寫 report.md：問題、子目標、每一項的回答附出處、做了哪些步驟；交辦的結果存成 #2",
                            "交回主 session：#2 的報告＋「這一回合要回答的項目」與怎麼回答（prompts/harness/domain.md）"],
                  "boxes": [{"title": "report.md（交回主 session 的報告）", "src": f"logs/domain_jobs/{job['id']}/report.md",
                             "lines": open(os.path.join(jdir, "report.md"), encoding="utf-8").read().strip().split("\n")}]})
    k = len(calls) - 1
    station("answer", "依報告答", "主 session：依報告回答", "AI", "交辦的結果回來了：同一個主 session 再回一次（這一回合有報告，格式多 answers）",
            [("agent_core/conversation.py", "def ask_ai", "叫主模型"), ("agent_core/schemas.py", "def agent_reply_schema", "有報告時多 answers：item 只能 1～項目數")],
            [("prompts/harness/domain.md", "報告前後的說明、要回答的項目")], f"answers {len(last['answers'])} 項＋reply 一句 → {at('show')}",
            ai=views[k], keys=key_rows(k, [
                ("thought", "存進主 session 的紀錄；網頁右欄的「💭」", ("web_app/flows.py", "def _emit_reply_meta"), "人（右欄）", "人"),
                ("reply", "人看到的回答的第一行；裡面不能自己寫 #編號（程式核對）", ("agent_core/orchestrator.py", "def domain_render"), "人", "人"),
                ("answers[].item", "程式照編號排", ("agent_core/orchestrator.py", "def domain_render"), at("show"), "程式"),
                ("answers[].status", "answered／not_found（查不到寫原因）", ("agent_core/orchestrator.py", "def _answer_problems"), at("show"), "程式"),
                ("answers[].text", "照項目排給人看；報告寫的編號與數字要照寫（程式核對 ✓）", ("agent_core/orchestrator.py", "def _answer_problems"), "人", "人"),
                ("answers[].refs", "程式寫成「（出處：#1）」；寫 檔案:行號 時附那一行的原文", ("agent_core/orchestrator.py", "def domain_render"), "人", "人"),
                ("action", "null：這一回合不再做事 → 程式核對 answers 再顯示", ("web_app/flows.py", "answering = not parsed[\"action\"]"), at("show"), "程式")]))
    final = out_["replies"][-1]
    place = progress_at(ask)
    station("show", "給人看", "核對回答、照項目排給人看、記一份", "程式", "主 session 回答了（沒有動作）：程式核對 answers，過了照項目排好顯示",
            [("agent_core/orchestrator.py", "def domain_reply_check", "answers 沒過的只把那幾項交回修一次"),
             ("agent_core/orchestrator.py", "def domain_render", "照項目排好、附出處"), ("web_app/flows.py", "agent.domain_render(parsed)", "網頁顯示"),
             ("web_app/server.py", "agent.case_end()", "這一句串成一份、放 👍／👎（第 5 章）")],
            [], "人看到的回答（右邊）；網頁在下面放 👍／👎",
            notes=[f"對照：同一刻（問完 {place['after']:.2f} 秒）背景的追蹤自己寫的是「{place['tail']}」——兩邊用同一份位置的程式（places.describe），說的是同一件事"],
            prog={"steps": ["每一項的出處 #1 在這一回合的存檔裡 ✓；報告寫的編號與名字，回答裡也有 ✓ → 不用交回",
                            "照項目排：reply 一句 → 1. 項目：回答（出處：#1）→ 2. 項目：回答（出處：#1）",
                            "這一句的每一筆過程（第一關、領域 session、用了哪個技能、最後這一則）串成一行存起來"],
                  "boxes": [{"title": "人看到的回答", "src": "out.json 的 replies（網頁上同一段字）", "lines": final.split("\n")}]})
    assert [x["n"] for x in st] == list(range(1, len(order) + 1))
    perf = out_.get("perf") or []
    return {"ask": ask["ask"], "model": ask["model"], "dir": os.path.relpath(d, P), "run": os.path.basename(ask.get("run") or ""),
            "seconds": turn["seconds"], "calls": len(calls), "ai_ms": [c["ms"] for c in calls], "again": again, "missed": [items[i - 1] for i in range(1, len(items) + 1) if i not in got],
            "load_ms": perf[0]["load_ms"] if perf else 0, "time": ask_time(ask), "stations": st, "cats": CATN, "final": final, "place": place, "say": r_say}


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
