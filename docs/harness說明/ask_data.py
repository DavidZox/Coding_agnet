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
                nxt.append(got)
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
def collect(d, ref):
    ask = json.load(open(os.path.join(d, "ask.json"), encoding="utf-8"))
    out_ = json.load(open(os.path.join(d, "out.json"), encoding="utf-8"))
    logs = os.path.join(d, "logs")
    calls = jl(os.path.join(logs, "model_calls.jsonl"))
    jobs = sorted(glob.glob(os.path.join(logs, "domain_jobs", "*", "job.json")))
    assert len(jobs) == 1, f"這一次要剛好一個領域 session：{jobs}"
    job = json.load(open(jobs[0], encoding="utf-8"))
    jdir = os.path.dirname(jobs[0])
    results = {}
    for path in sorted(glob.glob(os.path.join(logs, "tool_results", "*_*_*.md"))):
        m = re.match(r"\d+_\d+_(\d+)_", os.path.basename(path))
        if m:
            results[int(m.group(1))] = path
    turn = out_["turns"][0]
    main0, main1 = [json.loads(c["response"]) for c in (calls[0], calls[5])]
    dom = [json.loads(c["response"]) for c in calls[1:5]]
    assert [c.get("format", {}).get("properties", {}).get("state") is not None for c in calls] == [False, True, True, False, True, False], \
        "這一次的 AI 呼叫不是「主對話、領域 session ×4（選領域、選技能、填表單、回報）、主對話」：ask_data.py 的站要跟著改"

    def body_of(path):
        t = open(path, encoding="utf-8").read()
        return t.split("\n---\n", 1)[1] if t.startswith("---\n") else t
    r1 = body_of(results[1])
    known = [(ask["ask"], "user", "人說的話（第 1 站）")]
    known += [(q, "user", "人說的話（第 1 站）") for q in job["items"]]
    known += [(main0["action"]["task"]["goal"], "ai", "主對話 AI 寫的 goal（第 2 站）")]
    known += [(a["text"], "ai", "領域 session 回報的 text（第 9 站）") for a in dom[3]["answers"]]
    known += [(dom[3]["reply"], "ai", "領域 session 回報的 reply（第 9 站）")]
    known += [(ln, "data", "#1 的原文：api_query 讀調度系統的結果") for ln in r1.strip().split("\n") if len(ln) > 8]
    src = Sources(known)

    # ---- AI 收到的：每一則（跟之前的站一樣的寫「跟第幾站」）、接在最後的目前狀態
    seen_body, seen_tail = {}, {}
    ai_station = {0: 2, 1: 4, 2: 6, 3: 7, 4: 9, 5: 11}
    said = {c["response"]: ai_station[k] for k, c in enumerate(calls)}       # AI 回的原文 → 第幾站（之後的呼叫裡它是 assistant 那一則）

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
                whole = ("ai", f"AI 回的（第 {said.get(text, '?')} 站）") if m["role"] == "assistant" else None
                row["segs"] = src.segs(body, whole)
                row["keys"] = sizes(row["segs"])
            msgs.append(row)
            if t is not None:
                tail = {"n": len(t)}
                if t in seen_tail:
                    tail["ref"] = seen_tail[t]
                else:
                    seen_tail[t] = f"第 {n} 站"
                    tail["segs"] = src.segs(t)
        resp = json.loads(c["response"])
        return {"input": msgs, "tail": tail, "total": sum(len(m["content"]) for m in c["messages"]),
                "format": [f"{p}　{r}" for p, r in schema_rows(c["format"])], "rules": dict(schema_rows(c["format"])),
                "resp": json.dumps(resp, ensure_ascii=False, indent=1), "ms": c["ms"], "parsed": resp}

    views = {k: ai_view(k) for k in range(6)}

    def key_rows(k, rows):
        """[(格子, 程式拿它做什麼, (檔案, 找的字), 接到哪裡, 誰)] → 每一列加上格式規定與這一次寫的。"""
        v = views[k]
        out = []
        for path, prog, code, to, who in rows:
            out.append({"path": path, "rule": v["rules"].get(path, "—"), "value": shown(value_at(v["parsed"], path)), "prog": prog,
                        "code": ref(*code) if code else "", "to": to, "who": who})
        return out

    added = job.get("added") or []
    r_head = r1.strip().split("\n")[0]
    st = []

    def station(n, short, name, actor, when, calls_, reads, out, **kw):
        st.append(dict(n=n, short=short, name=name, actor=actor, when=when, calls=[(ref(f, s), say) for f, s, say in calls_],
                       reads=reads, out=out, **kw))

    station(1, "人問", "人在對話框問一句", "人", f"人在網頁的對話框打「{ask['ask']}」送出",
            [("web_app/server.py", "/api/send", "網頁收到一句"), ("web_app/flows.py", "def run_turn", "一回合：叫 AI → 執行 → 再叫 AI，到不用再做事為止"),
             ("evals/ops/worker.py", "raw = agent.ask_ai()", "這次錄的時候由評測的 worker 代替網頁送出（同一組函式）")],
            [], "人說的話原封不動放進主對話的紀錄：之後核對「原話」都照它",
            prog={"steps": [f"問的時候（{ask_time(ask)}）tb1 剛接下第 1 站「FR取貨」的工作（模擬的 S1，資源監控：工作項已確認）",
                            "網頁一次處理一句（一把鎖）；追蹤、提醒在背景另外每秒讀，不受影響",
                            "人說的話放進主對話的紀錄（role＝user），接著叫主對話的 AI（第 2 站）"],
                  "boxes": [{"title": "人打的字", "src": "out.json 的 turns[0].user", "lines": [ask["ask"]]}]})
    station(2, "主對話", "主對話：聽懂、交辦", "AI", "人說了一句：程式組好 system prompt，叫主模型一次",
            [("agent_core/conversation.py", "def ask_ai", "叫主模型"), ("agent_core/prompt.py", "def get_system_prompt", "組 system prompt（照順序一塊一塊）"),
             ("agent_core/conversation.py", "def _with_state_tail", "最後一則後面接目前狀態（不存進對話）"),
             ("agent_core/schemas.py", "def agent_reply_schema", "回覆格式：有領域時 action 多一種「交辦」")],
            [("prompts/AGENT.md", "角色與規則"), ("prompts/harness/system_prompt.md", "各節的標題與規則"), ("prompts/Memory.md", "長期記憶"),
             ("skills_system/DOMAIN.md", "「交辦」一節列的領域"), ("skills_system/SKILLS.md", "能直接用的技能"), ("prompts/harness/state_tail.md", "目前狀態")],
            f"交辦：goal「{main0['action']['task']['goal']}」＋items「{'」「'.join(x['quote'] for x in main0['action']['task']['items'])}」→ 第 3 站；"
            f"reply「{main0['reply']}」先給人看",
            ai=views[0], keys=key_rows(0, [
                ("thought", "存進主對話的紀錄；網頁右欄的「💭」顯示", ("web_app/flows.py", "def _emit_reply_meta"), "人（右欄）", "人"),
                ("reply", "有動作時先顯示在對話框（「正在為您查詢…」）", ("web_app/flows.py", "\"text\": parsed[\"reply\"] or"), "人", "人"),
                ("action", "null＝直接回答；{command, args}＝用技能；{task}＝交辦（這一次）", ("agent_core/dispatch.py", "if action.get(\"task\"):"), "第 3 站", "程式"),
                ("action.command", "這一次沒有（用技能時：技能名稱給規格、腳本路徑才執行）", None, "—", "—"),
                ("action.args", "這一次沒有", None, "—", "—"),
                ("action.task.goal", "不能是空的；照寫的交給領域 session 當【子目標】", ("agent_core/orchestrator.py", "def _check_task"), "第 4 站：【子目標】", "AI"),
                ("action.task.background[].quote", "要是人的原話（一字不差，程式核對）；只給領域 session 理解", ("agent_core/orchestrator.py", "def _in_words"), "—（這次沒有）", "—"),
                ("action.task.constraints[].quote", "要是人的原話；回報前程式交回對照一次", ("agent_core/domain_session.py", "report_constraints_asked"), "—（這次沒有）", "—"),
                ("action.task.items[].quote", f"要是人的原話（程式核對 ✓）；人這一則的問句沒放進來的，程式整句補上（這次補了「{'」「'.join(added)}」）",
                 ("agent_core/orchestrator.py", "def _ask_items"), "第 4 站：【要回答的項目】", "程式")]))
    station(3, "收交辦", "收下交辦：核對原話、補上漏掉的問句", "程式", "主對話的 action 是 {task}：程式先核對，再開一個領域 session",
            [("agent_core/dispatch.py", "return self.run_task(action)", "action 是交辦就走這裡"), ("agent_core/orchestrator.py", "def run_task", "交辦"),
             ("agent_core/orchestrator.py", "def _in_words", "每一段原話要在人說過的話裡"), ("agent_core/orchestrator.py", "def _ask_items", "問句一定要回答：漏掉的整句補進項目"),
             ("agent_core/orchestrator.py", "def _check_task", "其他核對（子目標、項目數、跟這一回合交辦過的不一樣）")],
            [], f"子目標＋要回答的 {len(job['items'])} 項（都是人的原話）→ 第 4 站",
            prog={"steps": [f"AI 寫的 items 只有「{main0['action']['task']['items'][0]['quote']}」：程式核對它在人說的話裡，一字不差 ✓",
                            f"程式把人這一則切成問句：{'、'.join('「' + q + '」' for q in job['items'])}；"
                            f"「{'」「'.join(added)}」沒有在任何一項裡 → 整句補進項目（問句一定要回答，程式判斷得了，不用 AI 分）",
                            f"子目標不是空的、{len(job['items'])} 項（上限 6）、這一回合沒交辦過一樣的 → 過",
                            f"開一個領域 session（工作的資料夾 logs/domain_jobs/{job['id']}/），把子目標、{len(job['items'])} 項、人原本的整句交過去"],
                  "boxes": [{"title": "交辦收下的（job.json）", "src": f"logs/domain_jobs/{job['id']}/job.json",
                             "lines": [f"goal：{job['goal']}"] + [f"items[{k}]：{x}" for k, x in enumerate(job["items"], 1)]
                             + [f"added（程式補的）：{'、'.join(added) or '—'}", f"dropped（不是原話、拿掉的）：{'、'.join(job.get('dropped') or []) or '—'}"]}]})
    station(4, "選領域", "領域 session：選領域", "AI", "交辦收下了：領域 session 的第一輪（第一輪一定是選領域）",
            [("agent_core/domain_session.py", "def start", "開始"), ("agent_core/domain_session.py", "def _first", "第一則：子目標、項目、原始問題"),
             ("agent_core/domain_session.py", "def _system", "system prompt：session.md＋領域清單＋長期記憶"),
             ("agent_core/schemas.py", "def domain_session_schema", "回覆格式：state 三選一、domains 只能從清單選")],
            [("prompts/domain/session.md", "領域 session 的規則、每一則的標題"), ("skills_system/DOMAIN.md", "〈領域〉：每個領域管什麼、不包含什麼"),
             ("prompts/Memory.md", "長期記憶"), ("prompts/harness/state_tail.md", "目前狀態")],
            f"state＝domains，domains＝{'、'.join(dom[0]['domains'])} → 第 5 站",
            ai=views[1], keys=key_rows(1, [
                ("thought", "記在這一次的選擇（job.json 的 picks）與進度「🧭 選領域：…」", ("agent_core/domain_session.py", "def _domains"), "人（畫面的進度）", "人"),
                ("state", "程式照它分三條路：選領域／用一個技能／回報（第一輪一定要選領域）", ("agent_core/domain_session.py", "def _loop"), "第 5 站", "程式"),
                ("domains", "格式只給清單上的 4 個；程式再核對、記下（重選有上限）", ("agent_core/domain_session.py", "def _domains"), "第 5 站：照它組技能清單", "程式"),
                ("skill", "這一輪用不到（寫空的）", None, "—", "—"), ("answers", "這一輪用不到", None, "—", "—"),
                ("reply", "這一輪用不到（回報時才當總結）；整則留在領域 session 的對話裡", None, "—", "—")]))
    station(5, "技能清單", "給技能清單", "程式", "選的領域核對過：程式照那個領域的文件組技能清單，接在對話後面",
            [("agent_core/domain_session.py", "def _domains", "核對選的領域在清單裡、沒超過重選上限"),
             ("agent_core/domain_session.py", "def _skills_text", "照領域的 SKILLS.md 與技能規格組清單")],
            [("skills_system/rmf_dispatch/SKILLS.md", "調度系統領域的〈做法〉、查法、讀法"), ("skills_system/tools/<技能>.md", "每個技能一行說明＋args 的寫法"),
             ("prompts/domain/session.md", "清單的標題與說明")],
            "【技能清單】接在對話後面 → 第 6 站",
            prog={"steps": [f"{'、'.join(dom[0]['domains'])} 在清單裡 ✓ → 記下這一次的選擇（job.json 的 picks）",
                            f"組【技能清單】：領域的〈做法〉（照 SKILLS.md）＋每個技能一行說明與 args 的寫法（{views[2]['input'][3]['n']:,} 字）",
                            "接在領域 session 的對話後面；下一輪 AI 從裡面選一個技能（只寫名稱）"],
                  "boxes": [{"title": "【技能清單】的開頭（全文在第 6 站的全文頁）", "src": f"logs/domain_jobs/{job['id']}/job.json 的 messages",
                             "lines": calls[2]["messages"][3]["content"].split("\n")[:12] + ["…"]}]})
    station(6, "選技能", "領域 session：選一個技能", "AI", "技能清單給了：這一輪選一個技能（只寫名稱）",
            [("agent_core/domain_session.py", "def _loop", "每一輪：照 state 走"), ("agent_core/domain_session.py", "def _skill", "選的技能要在清單裡，給參數表單")],
            [("skills_system/rmf_dispatch/SKILLS.md", "〈做法〉：「機器人停在哪一站、要去哪一站、在做什麼：api_query rmf robots」"),
             ("skills_system/tools/api_query.md", "api_query 的一行說明")],
            f"skill＝{dom[1]['skill']} → 程式給它的參數表單（第 7 站）",
            ai=views[2], keys=key_rows(2, [
                ("thought", "跟 reply 一起記進這一步（job.json 的 steps）；進度「🧭 選技能：…」；結果太長要提煉時，提煉照它知道這一步要找什麼",
                 ("agent_core/domain_session.py", "def _form("), "人（畫面的進度）", "人"),
                ("state", "程式照它走「用一個技能」", ("agent_core/domain_session.py", "def _loop"), "第 7 站", "程式"),
                ("domains", "跟現在的一樣：不換（寫了別的領域時程式照改選的規則換）", ("agent_core/domain_session.py", "def _skill"), "—", "程式"),
                ("skill", "要在技能清單裡（程式核對 ✓）→ 給它的參數表單", ("agent_core/domain_session.py", "def _skill"), "第 7 站：【參數表單】", "程式"),
                ("answers", "這一輪用不到", None, "—", "—"),
                ("reply", "記進這一步；提煉時一起看", ("agent_core/domain_session.py", "pending = {\"skill\": name"), "第 8 站", "程式")]))
    station(7, "填參數", "領域 session：填參數表單", "AI", "選了技能：程式給那個技能的參數表單，這一輪只填它",
            [("agent_core/domain_session.py", "def _form_text", "表單：照技能規格的 args 寫法"), ("agent_core/schemas.py", "def domain_form_schema", "回覆格式：只有 thought 與 args")],
            [("skills_system/tools/api_query.md", "args 的寫法"), ("prompts/domain/session.md", "〈form_tool〉表單的說明")],
            f"args＝{dom[2]['args']} → 第 8 站",
            ai=views[3], keys=key_rows(3, [
                ("thought", "不用（存在 calls.jsonl 與對話裡）", None, "—", "—"),
                ("args", "拿掉照抄的工具名稱 → 照 api_query 的寫法核對（寫錯交回重填一次）→ 跟之前一樣的不執行 → 確認關卡 → 執行",
                 ("agent_core/domain_session.py", "def _form_turn"), "第 8 站：執行", "程式")]))
    station(8, "執行", "執行技能、存成 #1", "程式", "表單填好了：程式核對、過確認關卡、執行，結果存檔再接進對話",
            [("agent_core/domain_session.py", "def _form_turn", "核對寫法、跟之前一樣的不執行、確認關卡"), ("agent_core/guard.py", "def guard_check", "會改狀態的先問人"),
             ("agent_core/dispatch.py", "def run_tool", "執行腳本"), ("skills_system/scripts/api_query_cmd.py", "skills_system/services/<服務>.json", "照讀法檔讀調度系統的網頁 API"),
             ("agent_core/archive.py", "def _archive_tool_result", "結果全文存成 #編號"), ("agent_core/domain_session.py", "def _record", "結果接進領域 session 的對話")],
            [("skills_system/services/rmf.json", "網址、robots 查法的欄位與說法（自報、在線、手上、目標…）")],
            "#1 的結果（全文）接在對話後面 → 第 9 站",
            prog={"steps": [f"args「{dom[2]['args']}」照 api_query 的寫法 ✓；這個領域 session 沒做過一樣的 ✓",
                            "確認關卡：api_query 只讀，不用問人（會改狀態的技能在這裡停下來問）",
                            f"執行 api_query_cmd.py {dom[2]['args']}：照讀法檔讀調度系統的資源監控，只留 tb1，寫成人看得懂的一行（{r_head.split('；')[-1]}）",
                            f"全文存成 #1（{os.path.basename(results[1])}）；api_query 不寫收據（收據是讀檔案的技能才有）",
                            f"結果不長（{len(r1.strip())} 字），不用提煉：整份接進對話，前面加「存檔 #1：回報時 refs 可以寫 #1」"],
                  "boxes": [{"title": "#1 的全文（存檔）", "src": "logs/tool_results/" + os.path.basename(results[1]),
                             "lines": open(results[1], encoding="utf-8").read().strip().split("\n")}]})
    station(9, "回報", "領域 session：回報", "AI", "#1 接進對話：這一輪看了結果決定再查或回報",
            [("agent_core/domain_session.py", "def _ask", "叫模型：最後一則接目前狀態、每一次記 calls.jsonl"), ("agent_core/domain_session.py", "def _loop", "照 state 走")],
            [], "answers：兩項都 answered、出處 #1 → 第 10 站",
            ai=views[4], keys=key_rows(4, [
                ("thought", "不用（存在 calls.jsonl 與對話裡）", None, "—", "—"),
                ("state", "程式照它走「回報」：核對、收尾", ("agent_core/domain_session.py", "def _report_state"), "第 10 站", "程式"),
                ("domains", "回報時用不到", None, "—", "—"), ("skill", "回報時用不到", None, "—", "—"),
                ("answers[].item", "格式只給 1～項目數；程式照編號對到項目", ("agent_core/domain_session.py", "def answer_lines"), "第 10 站", "程式"),
                ("answers[].status", "answered 要有出處；not_found 要寫原因", ("agent_core/answers.py", "def answer_problems"), "第 10 站", "程式"),
                ("answers[].text", "寫進報告的「每一項的回答」；照原文寫的編號、事件代碼要在引用的那幾行（程式核對）",
                 ("agent_core/domain_session.py", "def _report"), "第 11 站：主對話看到報告", "AI"),
                ("answers[].refs", "要是這個 session 的存檔（#1 ✓）；寫 檔案:行號 時程式讀那一行附在回答下面", ("agent_core/domain_session.py", "def _problems"),
                 "第 10 站", "程式"),
                ("reply", "報告的「總結」", ("agent_core/domain_session.py", "def _report"), "第 11 站", "AI")]))
    station(10, "核對報告", "核對回報、寫報告、存成 #2", "程式", "領域 session 回報了：程式核對，過了寫報告交回主對話",
            [("agent_core/domain_session.py", "def _report_state", "回報的核對"), ("agent_core/gaps.py", "def questions", "還沒查清楚的寫成問句交回"),
             ("agent_core/answers.py", "def answer_problems", "出處、照原文寫的事實"), ("agent_core/domain_session.py", "def _report", "寫報告"),
             ("agent_core/orchestrator.py", "def _task_finish", "報告存成 #編號，交回主對話")],
            [("prompts/harness/domain.md", "交回主對話時報告前後的說明")], "#2（報告）＋「這一回合要回答的項目」→ 第 11 站",
            prog={"steps": [f"還沒查清楚的地方（常數沒寫值、自己寫了查不到…）：{job['gap_checks'][0]} 處 → 不交回",
                            "交辦沒帶限制 → 不用對照",
                            f"出處 #1 是這個 session 的存檔 ✓；回答裡的事實在 #1 裡 ✓ → 沒有要修的（job.json 的 problems 是空的）",
                            f"寫 report.md：問題、子目標、每一項的回答附出處、做了哪些步驟；交辦的結果存成 #2",
                            "交回主對話：#2 的報告＋「這一回合要回答的項目」與怎麼回答（prompts/harness/domain.md）"],
                  "boxes": [{"title": "report.md（交回主對話的報告）", "src": f"logs/domain_jobs/{job['id']}/report.md",
                             "lines": open(os.path.join(jdir, "report.md"), encoding="utf-8").read().strip().split("\n")}]})
    station(11, "依報告答", "主對話：依報告回答", "AI", "交辦的結果回來了：再叫主模型一次（這一回合有報告，格式多 answers）",
            [("agent_core/conversation.py", "def ask_ai", "叫主模型"), ("agent_core/schemas.py", "def agent_reply_schema", "有報告時多 answers：item 只能 1～項目數")],
            [("prompts/harness/domain.md", "報告前後的說明、要回答的項目")], "answers 兩項＋reply 一句 → 第 12 站",
            ai=views[5], keys=key_rows(5, [
                ("thought", "存進主對話的紀錄；網頁右欄的「💭」", ("web_app/flows.py", "def _emit_reply_meta"), "人（右欄）", "人"),
                ("reply", "人看到的回答的第一行；裡面不能自己寫 #編號（程式核對）", ("agent_core/orchestrator.py", "def domain_render"), "人", "人"),
                ("answers[].item", "程式照編號排", ("agent_core/orchestrator.py", "def domain_render"), "第 12 站", "程式"),
                ("answers[].status", "answered／not_found（查不到寫原因）", ("agent_core/orchestrator.py", "def _answer_problems"), "第 12 站", "程式"),
                ("answers[].text", "照項目排給人看；報告寫的編號與數字要照寫（程式核對 ✓）", ("agent_core/orchestrator.py", "def _answer_problems"), "人", "人"),
                ("answers[].refs", "程式寫成「（出處：#1）」；寫 檔案:行號 時附那一行的原文", ("agent_core/orchestrator.py", "def domain_render"), "人", "人"),
                ("action", "null：這一回合不再做事 → 程式核對 answers 再顯示", ("web_app/flows.py", "answering = not parsed[\"action\"]"), "第 12 站", "程式")]))
    final = out_["replies"][-1]
    place = progress_at(ask)
    station(12, "給人看", "核對回答、照項目排給人看", "程式", "主對話回答了（沒有動作）：程式核對 answers，過了照項目排好顯示",
            [("agent_core/turn_guard.py", "def reply_check", "回答的核對（沒做卻說做了、answers）"),
             ("agent_core/orchestrator.py", "def domain_reply_check", "answers 沒過的只把那幾項交回修一次"),
             ("agent_core/orchestrator.py", "def domain_render", "照項目排好、附出處"), ("web_app/flows.py", "agent.domain_render(parsed)", "網頁顯示")],
            [], "人看到的回答（右邊）",
            notes=[f"「在哪」這一次沒有答出位置：#1 的機器人清單裡沒有「位置」那一欄；同一刻（問完 {place['after']:.2f} 秒）追蹤的進度那一行寫的是"
                   f"「{place['tail']}」——那是狀態記憶（第 4 章）。對話問「在哪」接上狀態記憶是位置的第三段，還沒做"],
            prog={"steps": ["每一項的出處 #1 在這一回合的存檔裡 ✓；報告寫的工作包編號，回答裡也有 ✓ → 不用交回",
                            "照項目排：reply 一句 → 1. 項目：回答（出處：#1）→ 2. 項目：回答（出處：#1）",
                            "出處是 檔案:行號 時，程式自己打開那一行附在回答下面（這一次是 #1，不附）"],
                  "boxes": [{"title": "人看到的回答", "src": "out.json 的 replies（網頁上同一段字）", "lines": final.split("\n")}]})
    perf = out_.get("perf") or []
    return {"ask": ask["ask"], "model": ask["model"], "dir": os.path.relpath(d, P), "run": os.path.basename(ask.get("run") or ""),
            "seconds": turn["seconds"], "calls": len(calls), "ai_ms": [c["ms"] for c in calls],
            "load_ms": perf[0]["load_ms"] if perf else 0, "time": ask_time(ask), "stations": st, "cats": CATN, "final": final, "place": place}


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
