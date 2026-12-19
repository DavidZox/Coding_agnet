"""第一關（框架討論紀錄第 5 節〈role〉，2026-12-19 使用者定的；第一步只做主 session，不跟後面串）：人說的每一句，程式先做它確定的
（「/」開頭與按鈕在網頁、CLI 前面已經接走；在等「對嗎？」時回的對／不對在這裡），剩下的叫 AI 從一張短清單挑一種，程式照那一種的做法接著做。
- 對話手冊（skills_system/<CONVERSATION_NAME>，知識文件通用的讀法 knowledge.py）：寫錯的指出哪一節（parse）。第一關的做法只有 ACTIONS 那幾種，
  「交辦」「列按鈕」各一節；程式與非預期的那幾節（名稱程式認得：FIXED）一定要有。
- 清單（options）：手冊第一關的每一種一行（名稱：是什麼（例：…））；做法是「交辦」的那一種換成每個領域一行（領域開頭的那一句，DOMAIN.md 列的順序）。
- 挑（ask）：回 JSON（schemas.gate_schema：一句為什麼、清單的編號一個或兩個）。對不到（不是 JSON、叫不到、編號不在清單上）再問一次，還是不行當「不清楚」。
- 決定（decide）：挑一個照那一種做；挑兩個、做法一樣照那個做法（例如兩個都是領域：領域 session 自己會選），做法不一樣只把那兩種列成按鈕（好幾個都像）；
  挑「不清楚」把其他的列成按鈕。
- 做法：直接回（主模型這一輪不能用技能：schema 只有 null）、照地圖回（動態區多一句「照這幾行回答」）、自己做（主模型用主 session 的技能）、
  交辦（程式照原話組交辦單——要做什麼＝原話（附圖時接著附圖的分析）、每一句一項；ask_ai 先回這一則，不叫模型）、列按鈕（這一句先不進對話，
  人按了 gate_choose 再照那一種做）。
- 每一句存一筆（logs/<GATE_JOBS_DIRNAME>/<編號>/job.json：原話、對話的地圖、清單、AI 挑的與為什麼、程式決定的、人按了什麼、手冊與提示的版本、模型；
  calls.jsonl 是叫 AI 的每一次；規劃書第 0 節第 7 條「程式記決定的理由」）。
給模型的字在 prompts/harness/gate.md。
"""
import hashlib
import json
import os
import re
import time

from . import composite, knowledge, prompt_files
from .config import (CONVERSATION_NAME, DOMAIN_ITEMS_MAX, GATE_JOBS_DIRNAME, GATE_JOBS_KEEP, GATE_RECENT_RESULTS, NUM_CTX)
from .jobstore import JobStore
from .orchestrator import ask_sentences
from .schemas import gate_schema

TYPE = "Conversation"
LABELS = ("關", "是什麼", "例", "做法", "什麼時候", "對", "不對")
PROGRAM, FIRST, ODD = "程式", "第一關", "非預期"
DIRECT, MAP, OWN, TASK, BUTTONS = "直接回", "照地圖回", "自己做", "交辦", "列按鈕"
ACTIONS = (DIRECT, MAP, OWN, TASK, BUTTONS)
CONFIRM, UNMATCHED, SEVERAL, OTHER = "回「對嗎？」", "對不到", "好幾個都像", "在等「對嗎？」時說了別的"
FIXED = {CONFIRM: PROGRAM, UNMATCHED: ODD, SEVERAL: ODD, OTHER: ODD}     # 程式認得的節：名稱 → 關
_TRIM = re.compile(r"[\s。．.！!～~，,、]+$")


def _g(key, /, **fields):
    return prompt_files.load("harness/gate.md", key, **fields)


def _words(text):
    return [w.strip() for w in (text or "").split("、") if w.strip()]


# ---------------------------------------------------------------- 對話手冊
def parse(text, path=CONVERSATION_NAME):
    """手冊的原文 → (手冊, [寫錯的地方：附檔名與哪一節])。手冊：{version, description, kinds: [第一關的每一種 {name, what, examples, action}]（照原文的順序）,
    yes: [算「對」的字], no: [算「不對」的字]}。"""
    meta, found = knowledge.sections(text, LABELS)
    problems = [f"{path}〈{s['name']}〉：{b}" for s in found for b in s["bad"]]
    if meta.get("type") != TYPE:
        problems.append(f"{path}：開頭的 type 要是 {TYPE}")
    problems += [f"{path}：開頭少了 {k}" for k in ("description", "version") if not meta.get(k)]
    book = {"version": meta.get("version", ""), "description": meta.get("description", ""), "kinds": [], "yes": [], "no": []}
    names = [s["name"] for s in found]
    problems += [f"{path}：〈{n}〉寫了兩節" for n in sorted({n for n in names if names.count(n) > 1})]
    for s in found:
        where, lines = f"{path}〈{s['name']}〉", s["lines"]
        stage, action = lines.get("關"), lines.get("做法")
        if stage not in (PROGRAM, FIRST, ODD):
            problems.append(f"{where}：關要寫 {PROGRAM}、{FIRST} 或 {ODD}")
            continue
        if not action:
            problems.append(f"{where}：少了 做法")
        if stage == FIRST:
            if s["name"] in FIXED:
                problems.append(f"{where}：這個名稱是程式認得的那幾節，關要寫 {FIXED[s['name']]}")
            if not lines.get("是什麼"):
                problems.append(f"{where}：少了 是什麼")
            if action and action not in ACTIONS:
                problems.append(f"{where}：做法「{action}」看不懂（第一關的做法寫 {'、'.join(ACTIONS)} 其中一個）")
            elif action:
                book["kinds"].append({"name": s["name"], "what": lines.get("是什麼", ""), "examples": lines.get("例", ""), "action": action})
            continue
        if FIXED.get(s["name"]) != stage:
            problems.append(f"{where}：{stage}的節只有程式認得的那幾個（{'、'.join(n for n, st in FIXED.items() if st == stage)}）")
            continue
        if not lines.get("什麼時候"):
            problems.append(f"{where}：少了 什麼時候")
        if s["name"] == CONFIRM:
            book["yes"], book["no"] = _words(lines.get("對")), _words(lines.get("不對"))
            if not book["yes"] or not book["no"]:
                problems.append(f"{where}：對、不對都要寫（哪幾個字，用「、」隔開）")
            elif set(book["yes"]) & set(book["no"]):
                problems.append(f"{where}：「{'、'.join(sorted(set(book['yes']) & set(book['no'])))}」寫在對也寫在不對")
    problems += [f"{path}：少了〈{n}〉（{st}，程式認得的節）" for n, st in FIXED.items() if n not in names]
    for act in (TASK, BUTTONS):
        got = [k["name"] for k in book["kinds"] if k["action"] == act]
        if len(got) != 1:
            problems.append(f"{path}：第一關做法是「{act}」的要剛好一節（現在 {len(got)} 節{'：' + '、'.join(got) if got else ''}）")
    return book, problems


def load(base):
    """skills_system/<CONVERSATION_NAME> → (手冊, [寫錯的地方])；讀不到也是寫錯（第一關不能用）。"""
    path = os.path.join(base, CONVERSATION_NAME)
    try:
        with open(path, encoding="utf-8") as f:
            return parse(f.read())
    except OSError as e:
        return None, [f"{CONVERSATION_NAME}：讀不到（{type(e).__name__}）"]


def yes_no(book, said):
    """在等「對嗎？」時人打的整句（去掉空白與句尾的標點）是手冊寫的對或不對 → True／False；都不是 None。"""
    word = _TRIM.sub("", (said or "").strip())
    return True if word in book["yes"] else False if word in book["no"] else None


def options(book, domains):
    """第一關的清單：[{id（"1" 起）, kind（手冊的那一種）, action, domain（領域的那幾行才有）, label（按鈕上的字）, text（給 AI 看的那一行）}]。
    domains：[(名稱, 說法, 開頭那一句)]。"""
    out = []
    for k in book["kinds"]:
        if k["action"] == TASK:
            out += [{"kind": k["name"], "action": TASK, "domain": name, "label": f"{k['name']}：{label}", "text": f"{k['name']}：{label}——{intro}"}
                    for name, label, intro in domains]
        else:
            out.append({"kind": k["name"], "action": k["action"], "domain": None, "label": k["name"],
                        "text": f"{k['name']}：{k['what']}" + (f"（例：{k['examples']}）" if k["examples"] else "")})
    for n, o in enumerate(out, 1):
        o["id"] = str(n)
    return out


def version(book):
    """這一句照哪一版判的：手冊開頭的 version＋給模型的字（prompts/harness/gate.md 整份）的雜湊。"""
    prompt = hashlib.sha1(prompt_files.load("harness/gate.md").encode("utf-8")).hexdigest()[:12]
    return {"handbook": (book or {}).get("version", ""), "prompt": prompt}


def ask(chat, model, said, state, opts, tries=2):
    """叫 AI 從清單挑（對不到再問一次，最多 tries 次）→ {pick: [清單的編號]（挑不出來是 []）, reason, error, ms, calls: [每一次 {system, user, raw, error, ms}]}。
    chat(**kwargs) → 模型的回應（照 ollama.chat 的參數）。"""
    system = _g("system")
    user = _g("user", said=said, state="\n".join(state) or _g("state_none"), options="\n".join(f"{o['id']}. {o['text']}" for o in opts))
    ids = [o["id"] for o in opts]
    messages, calls, t_all = [{"role": "system", "content": system}, {"role": "user", "content": user}], [], time.time()
    err, got = None, None
    for _ in range(tries):
        t0, raw, err = time.time(), "", None
        try:
            res = chat(model=model, messages=messages, format=gate_schema(ids), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            obj = json.loads(raw)
            picks = obj.get("pick") if isinstance(obj, dict) else None
            picks = list(dict.fromkeys(str(p) for p in picks)) if isinstance(picks, list) else []
            if not picks or len(picks) > 2 or any(p not in ids for p in picks):
                raise ValueError("pick 要是清單上的編號，一個或兩個")
            got = {"pick": picks, "reason": " ".join(str(obj.get("reason") or "").split())}
        except Exception as e:   # noqa: BLE001  對不到：再問一次（手冊〈對不到〉）
            err = f"{type(e).__name__}: {e}"
        calls.append({"system": system, "user": messages[-1]["content"], "raw": raw, "error": err, "ms": round((time.time() - t0) * 1000)})
        if got:
            break
        messages = messages + [{"role": "assistant", "content": raw or "（沒有回）"}, {"role": "user", "content": _g("again", why=err)}]
    out = got or {"pick": [], "reason": ""}
    return {**out, "error": None if got else err, "ms": round((time.time() - t_all) * 1000), "calls": calls}


def decide(opts, got):
    """AI 挑的 → 程式的決定 {action, case（非預期是哪一種，沒有是 None）, picked: [清單的那幾行], buttons: [清單的那幾行]}。"""
    by_id = {o["id"]: o for o in opts}
    picked = [by_id[p] for p in got["pick"] if p in by_id]
    rest = [o for o in opts if o["action"] != BUTTONS]
    if not picked:                                                  # 對不到兩次：當成「不清楚」
        return {"action": BUTTONS, "case": UNMATCHED, "picked": [], "buttons": rest}
    if len({o["action"] for o in picked}) > 1:                      # 好幾個都像：做法不一樣，只列那兩種
        return {"action": BUTTONS, "case": SEVERAL, "picked": picked, "buttons": [o for o in picked if o["action"] != BUTTONS] or rest}
    if picked[0]["action"] == BUTTONS:                              # 不清楚：其他的都列
        return {"action": BUTTONS, "case": None, "picked": picked, "buttons": rest}
    return {"action": picked[0]["action"], "case": None, "picked": picked, "buttons": []}


def task_of(said, attached=""):
    """交辦單由程式從原話組（第一步；主模型不寫）：要做什麼＝原話，每一句一項（ask_sentences；超過 DOMAIN_ITEMS_MAX 句整則一項），背景與限制不另外分
    （領域 session 照原始問題理解；交辦的核對只收原話，程式寫的現況放進去也會被拿掉）。原話先照交辦的核對同一種方式正規化空白，核對（_in_words、
    _uncovered）一定對得到。attached：網頁附圖時接在原話後面的那一段（系統的影像分析）——接在要做什麼的後面，領域 session 才看得到圖上寫什麼
    （跟主 session 收到的那一則一樣；項目照舊只有原話）。"""
    text = composite._norm(said or "")
    parts = [s for _, _, s, _ in ask_sentences(text)]
    items = parts if 0 < len(parts) <= DOMAIN_ITEMS_MAX else [text]
    goal = text + (f"\n\n{attached.strip()}" if (attached or "").strip() else "")
    return {"goal": goal, "background": [], "constraints": [], "items": [{"quote": x} for x in items]}


class GateMixin:
    """主 session 一回合的開始：start_turn（網頁、CLI、評測的迴圈都叫它）與人按了第一關的按鈕（gate_choose）。網頁登記 pending_confirm／answer_confirm
    （在等的「對嗎？」），CLI 沒有。"""

    pending_confirm = None      # () → {ask: 那一張的編號, text: 問的那一句} 或 None（網頁登記：web_app/track.py）
    answer_confirm = None       # (ask, 對不對) → {text: 給人看的, events: [網頁要畫的]}

    def gate_store(self):
        return JobStore(os.path.join(self.script_dir, "logs", GATE_JOBS_DIRNAME))

    def gate_domains(self):
        """第一關列的領域：[(名稱, 給人看的說法, 開頭那一句)]（DOMAIN.md 的順序；規格有問題的領域不列，跟交辦一樣）。"""
        return [(name, composite.domain_label(d), (d["intro"].split("\n") or [""])[0].strip()) for name, d in self.domain_registry()["domains"].items()]

    def waiting_lines(self):
        """對話的地圖的現況（給第一關，也接在主模型的動態區）：在等人回的「對嗎？」＋背景的每一行（在追的、在等的提醒、最近的通知；網頁才有）。"""
        confirm = self.pending_confirm() if self.pending_confirm else None
        fn = getattr(self, "background_status", None)
        return ([_g("state_confirm", text=confirm["text"])] if confirm else []) + (list(fn()) if fn else [])

    def map_lines(self):
        """第一關看的對話的地圖：waiting_lines＋最近 GATE_RECENT_RESULTS 個存過的結果（#編號、時間、存檔時寫的一句）。"""
        rows = self._tool_use_index_rows(kind="tool", limit=GATE_RECENT_RESULTS)
        return self.waiting_lines() + [_g("state_result", rid=rid, ts=ts, hint=hint) for rid, ts, hint in rows]

    def start_turn(self, said, content=None):
        """一回合開始：記下這一句（set_current_task）→ 第一關 → 照做法：
        - 在等「對嗎？」時回的對／不對（手冊〈回「對嗎？」〉）：程式照做、不叫 AI、不進對話；
        - 列按鈕：這一句先不進對話，等人按（gate_choose）；
        - 其他：這一句（content：附圖的分析接在後面的那一則；沒有就是 said）進對話，設好這一回合的做法（交辦由程式組好那一則，ask_ai 先回它）。
        對話手冊有問題時照「直接回」做，問題放進通知（寫明哪一節）。
        → 決定 {job, action（程式／ACTIONS）, case, kind, domain, reason, buttons: [{id, text}], text（程式做的給人看的字）, events（網頁要畫的）}。"""
        book, problems = load(self.base_path)
        state = self.map_lines()
        job = {"said": said, "at": time.time(), "state": state, "model": self.model, "versions": version(book), "pressed": []}
        confirm = self.pending_confirm() if self.pending_confirm else None
        if confirm and not problems:
            yes = yes_no(book, said)
            if yes is not None:                                         # 回「對嗎？」：程式照做，不是新的一句（不記成任務、不進對話）
                out = self.answer_confirm(confirm["ask"], yes)
                job.update(confirm=confirm, answer="對" if yes else "不對")
                return self._gate_save(job, {"action": PROGRAM, "case": CONFIRM, "text": out["text"], "events": out.get("events") or []})
            job["confirm"] = confirm                                     # 在等「對嗎？」時說了別的：照第一關處理，按鈕留著
        self.set_current_task(said)
        self._gate_pending = None
        if problems:
            with self._compress_state_lock:
                self._notices.append("⚠️ 對話手冊有問題，這一句先直接回答（不交辦、不用技能）：" + "；".join(problems[:5]))
            return self._gate_apply(job, {"action": DIRECT, "case": "手冊有問題", "picked": [], "buttons": []}, content, problems=problems)
        opts = options(book, self.gate_domains())
        got = ask(lambda **kw: self._timed_chat("gate", **kw), self.model, said, state, opts)
        job.update(options=[{k: o[k] for k in ("id", "kind", "action", "domain", "label", "text")} for o in opts],
                   ai={k: got[k] for k in ("pick", "reason", "error", "ms")}, calls=got["calls"])
        decision = decide(opts, got)
        if confirm and decision["case"] is None:
            decision["case"] = OTHER
        decision["reason"] = got["reason"]
        return self._gate_apply(job, decision, content)

    def gate_choose(self, jid, option_id):
        """人按了第一關列的按鈕（不清楚、好幾個都像）：照那一種做，跟 AI 挑的一樣接著走（start_turn 的「其他」）。按的不是等著的那一題回 None。"""
        pend = self._gate_pending
        if not pend or pend["job"] != jid:
            return None
        opt = next((o for o in pend["buttons"] if o["id"] == str(option_id)), None)
        if opt is None:
            return None
        self._gate_pending = None
        store = self.gate_store()
        job = store.load(jid) or {"id": jid}
        job.setdefault("pressed", []).append({"at": time.time(), "id": opt["id"], "text": opt["label"]})
        store.save(job)
        decision = {"action": opt["action"], "case": "按鈕", "picked": [opt], "buttons": [], "reason": ""}
        return self._gate_apply(job, decision, pend["content"], save=False)

    def _gate_apply(self, job, decision, content, problems=None, save=True):
        """照決定設好這一回合：列按鈕的等人按；其他的這一句進對話、設做法（_gate_mode），交辦組好程式的那一則（_program_reply）。"""
        picked = decision.get("picked") or []
        first = picked[0] if picked else {}
        out = {"action": decision["action"], "case": decision.get("case"), "kind": first.get("kind"), "label": first.get("label"), "domain": first.get("domain"),
               "reason": decision.get("reason", ""), "buttons": [{"id": o["id"], "text": o["label"]} for o in decision.get("buttons") or []]}
        if problems:
            out["problems"] = problems
        if save:
            out = self._gate_save(job, out)
        else:
            out["job"] = job["id"]
        if decision["action"] == BUTTONS:
            self._gate_pending = {"job": out["job"], "buttons": decision["buttons"], "content": content or job["said"]}
            return out
        self._gate_mode = decision["action"]
        with self.messages_lock:
            self.messages.append({"role": "user", "content": content or job["said"]})
        if decision["action"] == TASK:
            said = job["said"]
            attached = content[len(said):] if content and content != said and content.startswith(said) else ""     # 附圖的分析（web_app/flows.py）
            self._program_reply = json.dumps({"thought": _g("program_task", kind=first.get("label", "")), "reply": _g("program_task_reply"),
                                              "action": {"task": task_of(said, attached)}}, ensure_ascii=False)
        return out

    def _gate_save(self, job, out):
        """存一筆（新的一句）→ out 多帶 job（這一筆的編號）。"""
        store = self.gate_store()
        jid = store.new_id()
        store.prune(GATE_JOBS_KEEP)
        for call in job.pop("calls", []):
            store.append(jid, "calls.jsonl", {"role": "gate", "model": job["model"], **call})
        store.save({**job, "id": jid, "decision": {k: v for k, v in out.items() if k != "events"}})
        return {**out, "job": jid}
