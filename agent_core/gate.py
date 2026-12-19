"""第一關（框架討論紀錄第 5 節〈role〉，2026-12-19 使用者定的；第一步只做主 session，不跟後面串；第一段：「問先前的」照使用者的流程——
挑 → 按需載入對話知識拓樸 → 補（答案在哪一行）→ 按鈕附理由）：人說的每一句，程式先做它確定的（「/」開頭與按鈕在網頁、CLI 前面已經接走；
在等「對嗎？」時回的對／不對在這裡），剩下的叫 AI 從一張短清單挑一種，程式照那一種的做法接著做。
- 對話手冊（skills_system/<CONVERSATION_NAME>，知識文件通用的讀法 knowledge.py）與對話知識拓樸（convmap.py）：寫錯的指出哪一節（parse、load）。
  第一關的做法只有 ACTIONS 那幾種，「交辦」「列按鈕」各一節；程式與非預期的那幾節（名稱程式認得：FIXED）一定要有；「照地圖回」的那一種寫「要看」
  （拓樸的哪幾節，程式核對連得到）。
- 清單（options）：手冊第一關的每一種一行（名稱：是什麼（例：…））；做法是「交辦」的那一種換成每個領域一行（領域開頭的那一句，DOMAIN.md 列的順序）。
- 挑（ask）：只看原話、目錄（拓樸每一節的名稱、是什麼、現在有幾行；不給內容）、清單；回 JSON（schemas.gate_schema：一句為什麼、清單的編號一個或兩個）。
  對不到（不是 JSON、叫不到、編號不在清單上）再問一次，還是不行當「不清楚」。
- 決定（decide）：挑一個照那一種做；挑了「問先前的」先照先前的答，挑的另一個是答不到時的下一步；挑兩個、做法一樣照那個做法（例如兩個都是領域：
  領域 session 自己會選），做法不一樣只把那兩種列成按鈕（好幾個都像）；挑「不清楚」把其他的列成按鈕。
- 照先前的答（recall、settle）：程式照「要看」載入拓樸的那幾節（一行一個編號；一行都沒有不叫 AI），叫一次短的 AI 回哪幾行寫著答案與答案
  （schemas.recall_schema），程式核對出處（有答案一定要有行）——答到了程式直接回（不叫主模型）；指著存過的結果、答案在那一筆裡面的交給主模型
  打開（不能交辦）；沒寫到的照挑的另一個做，沒有另一個列按鈕問人交給哪裡查。答到了而挑的另一個是領域，下面多一個「去<領域>查最新的」。
- 做法：直接回（主模型這一輪不能用技能：schema 只有 null）、照地圖回（上一條）、自己做（主模型用主 session 的技能）、交辦（程式照原話組交辦單——
  要做什麼＝原話（附圖時接著附圖的分析）、每一句一項；ask_ai 先回這一則，不叫模型）、列按鈕（這一句先不進對話，人按了 gate_choose 再照那一種做）。
  每個按鈕附理由（那一種是什麼、那個領域開頭那一句）；按鈕上面問的那一句照這一句的情況（ASKS），網頁與 CLI 共用。
- 每一句存一筆（logs/<GATE_JOBS_DIRNAME>/<編號>/job.json：原話、目錄、清單、AI 挑的與為什麼、載入的每一行、照先前的答（哪幾行、答案）、程式決定的、
  人按了什麼、手冊、拓樸與提示的版本、模型；calls.jsonl 是叫 AI 的每一次；規劃書第 0 節第 7 條「程式記決定的理由」）。
給模型的字在 prompts/harness/gate.md。
"""
import hashlib
import json
import os
import re
import time

from . import composite, convmap, knowledge, prompt_files
from .config import (BACKGROUND_NOTICE_HEADS, CONVERSATION_MAP_NAME, CONVERSATION_NAME, DOMAIN_ITEMS_MAX, GATE_DIALOG_LINES, GATE_JOBS_DIRNAME,
                     GATE_JOBS_KEEP, GATE_LINE_CHARS, GATE_RECENT_RESULTS, NUM_CTX)
from .jobstore import JobStore
from .orchestrator import ask_sentences
from .schemas import gate_schema, recall_schema

TYPE = "Conversation"
LABELS = ("關", "是什麼", "例", "做法", "要看", "什麼時候", "對", "不對")
PROGRAM, FIRST, ODD = "程式", "第一關", "非預期"
DIRECT, MAP, OWN, TASK, BUTTONS = "直接回", "照地圖回", "自己做", "交辦", "列按鈕"
ACTIONS = (DIRECT, MAP, OWN, TASK, BUTTONS)
CONFIRM, UNMATCHED, SEVERAL, OTHER = "回「對嗎？」", "對不到", "好幾個都像", "在等「對嗎？」時說了別的"
FIXED = {CONFIRM: PROGRAM, UNMATCHED: ODD, SEVERAL: ODD, OTHER: ODD}     # 程式認得的節：名稱 → 關
FOUND, OPEN, MISSING = "照先前的答", "打開存過的結果", "先前的沒有寫到"   # 照先前的答之後程式怎麼判（settle）
ASKS = {None: "看不出要做什麼，點一個：", SEVERAL: "這兩種都像，點一個：", UNMATCHED: "AI 沒有挑出是哪一種，點一個：",
        MISSING: "先前的紀錄裡沒有寫到，要交給哪裡查？點一個：", FOUND: "上面是照先前的紀錄回答的；要現在的，點：",
        OPEN: "上面是照先前存的結果回答的；要現在的，點："}         # 按鈕上面問的那一句（給人看的；網頁與 CLI 共用）
_TRIM = re.compile(r"[\s。．.！!～~，,、]+$")


def _g(key, /, **fields):
    return prompt_files.load("harness/gate.md", key, **fields)


def _words(text):
    return [w.strip() for w in (text or "").split("、") if w.strip()]


def _clip(text):
    text = " ".join((text or "").split())
    return text if len(text) <= GATE_LINE_CHARS else text[:GATE_LINE_CHARS - 1] + "…"


# ---------------------------------------------------------------- 對話手冊
def parse(text, path=CONVERSATION_NAME):
    """手冊的原文 → (手冊, [寫錯的地方：附檔名與哪一節])。手冊：{version, description, kinds: [第一關的每一種 {name, what, examples, action, look}]
    （照原文的順序；look：要看的拓樸的節）, yes: [算「對」的字], no: [算「不對」的字]}。要看的節連不連得到由 load 對拓樸核對。"""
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
            if action == MAP and not lines.get("要看"):
                problems.append(f"{where}：做法是「{MAP}」的要寫 要看（對話知識拓樸的哪幾節，用「、」隔開）")
            if action and action not in ACTIONS:
                problems.append(f"{where}：做法「{action}」看不懂（第一關的做法寫 {'、'.join(ACTIONS)} 其中一個）")
            elif action:
                book["kinds"].append({"name": s["name"], "what": lines.get("是什麼", ""), "examples": lines.get("例", ""), "action": action,
                                      "look": _words(lines.get("要看"))})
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
    """skills_system/<CONVERSATION_NAME> 與對話知識拓樸（convmap.load）→ (手冊（book["map"] 是拓樸）, [寫錯的地方])；手冊「要看」的每一節都要在拓樸裡；
    讀不到也是寫錯（第一關不能用）。"""
    try:
        with open(os.path.join(base, CONVERSATION_NAME), encoding="utf-8") as f:
            book, problems = parse(f.read())
    except OSError as e:
        return None, [f"{CONVERSATION_NAME}：讀不到（{type(e).__name__}）"]
    cmap, more = convmap.load(base)
    problems += more
    have = {s["name"] for s in (cmap or {}).get("sections", [])}
    for k in book["kinds"]:
        lost = [n for n in k["look"] if n not in have]
        if lost:
            problems.append(f"{CONVERSATION_NAME}〈{k['name']}〉：要看的〈{'〉〈'.join(lost)}〉不是對話知識拓樸（{CONVERSATION_MAP_NAME}）的節")
    book["map"] = cmap
    return book, problems


def yes_no(book, said):
    """在等「對嗎？」時人打的整句（去掉空白與句尾的標點）是手冊寫的對或不對 → True／False；都不是 None。"""
    word = _TRIM.sub("", (said or "").strip())
    return True if word in book["yes"] else False if word in book["no"] else None


def options(book, domains):
    """第一關的清單：[{id（"1" 起）, kind（手冊的那一種）, action, domain（領域的那幾行才有）, label（按鈕上的字）, text（給 AI 看的那一行）,
    title（短的名字：那一種的名稱、領域的說法）, why（按鈕的理由：那一種是什麼、那個領域開頭那一句）, look（要看的拓樸的節）}]。
    domains：[(名稱, 說法, 開頭那一句)]。"""
    out = []
    for k in book["kinds"]:
        if k["action"] == TASK:
            out += [{"kind": k["name"], "action": TASK, "domain": name, "label": f"{k['name']}：{label}", "text": f"{k['name']}：{label}——{intro}",
                     "title": label, "why": intro, "look": k["look"]} for name, label, intro in domains]
        else:
            out.append({"kind": k["name"], "action": k["action"], "domain": None, "label": k["name"],
                        "text": f"{k['name']}：{k['what']}" + (f"（例：{k['examples']}）" if k["examples"] else ""),
                        "title": k["name"], "why": k["what"], "look": k["look"]})
    for n, o in enumerate(out, 1):
        o["id"] = str(n)
    return out


def version(book):
    """這一句照哪一版判的：手冊與拓樸開頭的 version＋給模型的字（prompts/harness/gate.md 整份）的雜湊。"""
    prompt = hashlib.sha1(prompt_files.load("harness/gate.md").encode("utf-8")).hexdigest()[:12]
    return {"handbook": (book or {}).get("version", ""), "map": ((book or {}).get("map") or {}).get("version", ""), "prompt": prompt}


def index_lines(cmap, current):
    """第一關看的目錄：拓樸每一節一行（名稱、是什麼、現在有幾行），不給內容；先前的東西一行都沒有時只寫一句（index_none）——
    五節都寫「沒有」又各帶說明，AI 會照著說明硬湊成問先前的（設計筆記 2.240；有東西時只列有的那幾節，量到會把別的句子帶偏，所以只在全空時）。"""
    rows = convmap.index(cmap, current)
    if not any(n for _, _, n in rows):
        return [_g("index_none")]
    return [_g("index_line", name=name, what=what, n=n) if n else _g("index_empty", name=name, what=what) for name, what, n in rows]


def _ask_json(chat, model, system, user, schema, check, again, tries=2):
    """叫 AI 一次回 JSON（format＝schema；check(物件) → 用得到的或丟 ValueError；不能用再問一次，最多 tries 次）
    → (用得到的或 None, 最後的錯, 每一次 {system, user, raw, error, ms}, 全部花多久)。"""
    messages, calls, t_all = [{"role": "system", "content": system}, {"role": "user", "content": user}], [], time.time()
    err, got = None, None
    for _ in range(tries):
        t0, raw, err = time.time(), "", None
        try:
            res = chat(model=model, messages=messages, format=schema, options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            got = check(json.loads(raw))
        except Exception as e:   # noqa: BLE001  對不到：再問一次（手冊〈對不到〉）
            err = f"{type(e).__name__}: {e}"
        calls.append({"system": system, "user": messages[-1]["content"], "raw": raw, "error": err, "ms": round((time.time() - t0) * 1000)})
        if got:
            break
        messages = messages + [{"role": "assistant", "content": raw or "（沒有回）"}, {"role": "user", "content": again(err)}]
    return got, err, calls, round((time.time() - t_all) * 1000)


def ask(chat, model, said, index, opts, tries=2):
    """叫 AI 從清單挑（對不到再問一次，最多 tries 次）→ {pick: [清單的編號]（挑不出來是 []）, reason, error, ms, calls: [每一次 {system, user, raw, error, ms}]}。
    chat(**kwargs) → 模型的回應（照 ollama.chat 的參數）。index：目錄的每一行。"""
    ids = [o["id"] for o in opts]

    def check(obj):
        picks = obj.get("pick") if isinstance(obj, dict) else None
        picks = list(dict.fromkeys(str(p) for p in picks)) if isinstance(picks, list) else []
        if not picks or len(picks) > 2 or any(p not in ids for p in picks):
            raise ValueError("pick 要是清單上的編號，一個或兩個")
        return {"pick": picks, "reason": " ".join(str(obj.get("reason") or "").split())}
    user = _g("user", said=said, index="\n".join(index), options="\n".join(f"{o['id']}. {o['text']}" for o in opts))
    got, err, calls, ms = _ask_json(chat, model, _g("system"), user, gate_schema(ids), check, lambda why: _g("again", why=why), tries)
    return {**(got or {"pick": [], "reason": ""}), "error": None if got else err, "ms": ms, "calls": calls}


def decide(opts, got):
    """AI 挑的 → 程式的決定 {action, case（非預期是哪一種，沒有是 None）, picked: [清單的那幾行], buttons: [清單的那幾行], then（挑了「問先前的」時
    挑的另一個：答不到的下一步，沒有是 None）}。"""
    by_id = {o["id"]: o for o in opts}
    picked = [by_id[p] for p in got["pick"] if p in by_id]
    rest = [o for o in opts if o["action"] != BUTTONS]
    if not picked:                                                  # 對不到兩次：當成「不清楚」
        return {"action": BUTTONS, "case": UNMATCHED, "picked": [], "buttons": rest, "then": None}
    recall = next((o for o in picked if o["action"] == MAP), None)
    if recall:                                                      # 問先前的：先照先前的答，挑的另一個是答不到時的下一步
        then = next((o for o in picked if o is not recall), None)
        return {"action": MAP, "case": None, "picked": [recall] + ([then] if then else []), "buttons": [], "then": then}
    if len({o["action"] for o in picked}) > 1:                      # 好幾個都像：做法不一樣，只列那兩種
        return {"action": BUTTONS, "case": SEVERAL, "picked": picked, "buttons": [o for o in picked if o["action"] != BUTTONS] or rest, "then": None}
    if picked[0]["action"] == BUTTONS:                              # 不清楚：其他的都列
        return {"action": BUTTONS, "case": None, "picked": picked, "buttons": rest, "then": None}
    return {"action": picked[0]["action"], "case": None, "picked": picked, "buttons": [], "then": None}


def recall(chat, model, said, loaded, tries=2):
    """照先前的答（第一段的「補」：答案在哪一行）：叫一次短的 AI，只看原話與載入的那幾行（loaded：convmap.numbered）→ {lines: [編號], answer, reason,
    error, ms, calls}。程式核對：編號都是載入的；有答案一定要有行（沒有出處的答案不收）；不能用再問一次，還是不行當成沒寫到（lines、answer 都空）。"""
    have = {x["n"] for x in loaded}

    def check(obj):
        if not isinstance(obj, dict) or not isinstance(obj.get("lines"), list):
            raise ValueError("要回 reason、lines、answer")
        lines = list(dict.fromkeys(obj["lines"]))
        if any(not isinstance(n, int) or isinstance(n, bool) or n not in have for n in lines):
            raise ValueError(f"lines 裡有不是載入的那幾行的編號（{lines}）")
        answer = " ".join(str(obj.get("answer") or "").split())
        if answer and not lines:
            raise ValueError("answer 有寫，lines 卻是空的：要填答案照的那幾行")
        return {"lines": lines, "answer": answer, "reason": " ".join(str(obj.get("reason") or "").split())}
    blocks, last = [], None
    for x in loaded:
        if x["section"] != last:
            blocks.append(_g("answer_section", name=x["section"], what=x["what"]))
            last = x["section"]
        blocks.append(_g("answer_line", n=x["n"], text=x["text"]))
    user = _g("answer_user", said=said, lines="\n".join(blocks))
    got, err, calls, ms = _ask_json(chat, model, _g("answer_system"), user, recall_schema(len(loaded)), check,
                                    lambda why: _g("answer_again", why=why), tries)
    return {**(got or {"lines": [], "answer": "", "reason": ""}), "error": None if got else err, "ms": ms, "calls": calls}


def settle(decision, got, loaded, opts):
    """照先前的答之後程式的決定（got：recall 回的；一行都沒載入時 got 是 None）：
    - 指著存過的結果（OPEN）：照的行裡有存過的結果（帶 #編號的那幾行）就一律交給主模型打開那幾筆再回答（照地圖回、open 是那幾筆的 #編號）——
      那一行只是存檔時寫的一句，內容在那一筆裡面，AI 照那一句寫的答案不收（設計筆記 2.240）；挑的另一個是領域時 buttons 是「去<領域>查最新的」（附理由）。
    - 答到了（FOUND）：照的都是別的節的行、有答案：照地圖回、answer 是要回的那一句、cited 是照的那幾行；按鈕同上。
    - 沒寫到（MISSING）：挑的另一個能做就照它做；沒有就列按鈕（主 session 自己做、每個領域），附理由。"""
    by_n = {x["n"]: x for x in loaded}
    cited = [by_n[n] for n in (got or {}).get("lines", []) if n in by_n]
    then = decision.get("then")
    follow = [dict(then, label=f"去{then['title']}查最新的",
                   why="上面照的是先前的紀錄（" + "、".join(dict.fromkeys(c["section"] for c in cited)) + f"）；這個交給{then['title']}查現在的："
                   + then["why"])] if then and then["action"] == TASK and cited else []
    keep = {"picked": decision["picked"], "then": then, "cited": [c["n"] for c in cited]}
    rids = list(dict.fromkeys(c["rid"] for c in cited if c.get("rid")))
    if rids:
        return {**keep, "action": MAP, "case": OPEN, "open": rids, "buttons": follow}
    if got and got["answer"] and cited:
        return {**keep, "action": MAP, "case": FOUND, "answer": got["answer"], "buttons": follow}
    if then and then["action"] != BUTTONS:
        return {**keep, "action": then["action"], "case": MISSING, "picked": [then], "buttons": []}
    return {**keep, "action": BUTTONS, "case": MISSING, "buttons": [o for o in opts if o["action"] in (OWN, TASK)]}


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


def background_parts(lines):
    """背景的那幾行（web_app/track.py 的 status_lines）→ (在追的, 通知)，每一行 {text}：「- 」開頭的一行是一件，底下縮排的（在等的提醒）
    跟著那一件、前面標 └；開頭是 BACKGROUND_NOTICE_HEADS 的那幾件算通知。"""
    track, notes, cur = [], [], None
    for ln in lines:
        if ln.startswith("- "):
            cur = notes if ln[2:].split("：", 1)[0] in BACKGROUND_NOTICE_HEADS else track
            cur.append({"text": ln[2:]})
        elif cur is not None and ln.strip().startswith("- "):
            cur.append({"text": "└ " + ln.strip()[2:]})
    return track, notes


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
        """主模型的動態區接的背景現況（prompt._background_block）：在等人回的「對嗎？」＋背景的每一行（在追的、在等的提醒、最近的通知；網頁才有）。"""
        confirm = self.pending_confirm() if self.pending_confirm else None
        fn = getattr(self, "background_status", None)
        return ([_g("state_confirm", text=confirm["text"])] if confirm else []) + (list(fn()) if fn else [])

    def map_sources(self):
        """對話知識拓樸的每一個來源現在的每一行（convmap.SOURCES）→ {來源: [{text, rid（存過的結果才有）}]}。"""
        dialog = []
        for m in self.messages:
            if m["role"] == "user":
                said = self._user_text_of(m)
                if said:
                    dialog.append(_clip(f"人：{said}"))
            elif m["role"] == "assistant":
                try:
                    reply = json.loads(m["content"]).get("reply") or ""
                except (ValueError, TypeError, AttributeError):
                    reply = ""
                if reply.strip():
                    dialog.append(_clip(f"AI：{reply}"))
        rows = self._tool_use_index_rows(kind="tool", limit=GATE_RECENT_RESULTS)
        confirm = self.pending_confirm() if self.pending_confirm else None
        fn = getattr(self, "background_status", None)
        track, notes = background_parts(list(fn()) if fn else [])
        return {"這段對話": [{"text": t} for t in dialog[-GATE_DIALOG_LINES:]],
                "檢索清單": [{"text": _clip(_g("state_result", rid=rid, ts=ts, hint=hint)), "rid": rid} for rid, ts, hint in rows],
                "背景的追蹤": track, "背景的通知": notes,
                "在等的對嗎": [{"text": confirm["text"]}] if confirm else []}

    def start_turn(self, said, content=None):
        """一回合開始：記下這一句（set_current_task）→ 第一關 → 照做法：
        - 在等「對嗎？」時回的對／不對（手冊〈回「對嗎？」〉）：程式照做、不叫 AI、不進對話；
        - 挑了「問先前的」：程式載入「要看」的那幾節、照先前的答（recall、settle），再照結果做；
        - 列按鈕：這一句先不進對話，等人按（gate_choose）；
        - 其他：這一句（content：附圖的分析接在後面的那一則；沒有就是 said）進對話，設好這一回合的做法（交辦由程式組好那一則、照先前的答到了由程式
          寫好那一則，ask_ai 先回它）。
        對話手冊或拓樸有問題時照「直接回」做，問題放進通知（寫明哪一節）。
        → 決定 {job, action（程式／ACTIONS）, case, kind, domain, reason, buttons: [{id, text, reason}], ask（按鈕上面問的那一句）, text（程式做的給人看的字）,
        events（網頁要畫的）}。"""
        book, problems = load(self.base_path)
        current = self.map_sources()
        job = {"said": said, "at": time.time(), "model": self.model, "versions": version(book), "pressed": []}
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
        index = index_lines(book["map"], current)
        opts = options(book, self.gate_domains())
        chat = lambda **kw: self._timed_chat("gate", **kw)      # noqa: E731
        got = ask(chat, self.model, said, index, opts)
        job.update(index=index, options=[{k: o[k] for k in ("id", "kind", "action", "domain", "label", "text")} for o in opts],
                   ai={k: got[k] for k in ("pick", "reason", "error", "ms")}, calls=[{"role": "gate", **c} for c in got["calls"]])
        decision = decide(opts, got)
        if decision["action"] == MAP:                                   # 問先前的：照「要看」載入、照先前的答
            loaded = convmap.numbered(book["map"], current, decision["picked"][0]["look"])
            answer = recall(lambda **kw: self._timed_chat("gate_answer", **kw), self.model, said, loaded) if loaded else None
            job.update(loaded=loaded, answer={k: answer[k] for k in ("lines", "answer", "reason", "error", "ms")} if answer else None)
            job["calls"] += [{"role": "answer", **c} for c in (answer or {}).get("calls", [])]
            decision = settle(decision, answer, loaded, opts)
        if confirm and decision["case"] is None:
            decision["case"] = OTHER
        decision["reason"] = got["reason"]
        return self._gate_apply(job, decision, content)

    def gate_choose(self, jid, option_id):
        """人按了第一關列的按鈕（不清楚、好幾個都像、先前的沒寫到、答案下面的「去<領域>查最新的」）：照那一種做，跟 AI 挑的一樣接著走
        （start_turn 的「其他」）。按的不是等著的那一題回 None。"""
        pend = self._gate_pending
        if not pend or pend["job"] != jid:
            return None
        opt = next((o for o in pend["buttons"] if o["id"] == str(option_id)), None)
        if opt is None:
            return None
        self._gate_pending = None
        if pend.get("after"):                   # 答案下面的按鈕：上一回合已經答完了，按了是新的一回合（計數、交過的領域歸零）
            self.begin_turn()
            self._gate_open = self._program_reply = None
        store = self.gate_store()
        job = store.load(jid) or {"id": jid}
        job.setdefault("pressed", []).append({"at": time.time(), "id": opt["id"], "text": opt["label"]})
        decision = {"action": opt["action"], "case": "按鈕", "picked": [opt], "buttons": [], "reason": ""}
        if opt["action"] == MAP:                                        # 按了「問先前的」：照先前的答，跟 AI 挑的一樣
            book, _ = load(self.base_path)
            loaded = convmap.numbered(book["map"], self.map_sources(), opt["look"])
            answer = recall(lambda **kw: self._timed_chat("gate_answer", **kw), self.model, job.get("said", ""), loaded) if loaded else None
            job["pressed"][-1].update(loaded=loaded, answer={k: answer[k] for k in ("lines", "answer", "reason", "error", "ms")} if answer else None)
            for call in (answer or {}).get("calls", []):
                store.append(jid, "calls.jsonl", {"model": self.model, "role": "answer", **call})
            decision = {**settle({**decision, "then": None}, answer, loaded, options(book, self.gate_domains())), "reason": ""}
        store.save(job)
        return self._gate_apply(job, decision, pend["content"], save=False)

    def _gate_apply(self, job, decision, content, problems=None, save=True):
        """照決定設好這一回合：列按鈕的等人按；其他的這一句進對話、設做法（_gate_mode）——交辦組好程式的那一則、照先前的答到了寫好那一則
        （_program_reply）、答案要打開存過的結果記下 #編號（_gate_open）；答案下面的按鈕（去<領域>查最新的）也等人按。"""
        picked = decision.get("picked") or []
        first = picked[0] if picked else {}
        buttons = decision.get("buttons") or []
        out = {"action": decision["action"], "case": decision.get("case"), "kind": first.get("kind"), "label": first.get("label"), "domain": first.get("domain"),
               "reason": decision.get("reason", ""), "buttons": [{"id": o["id"], "text": o["label"], "reason": o.get("why", "")} for o in buttons],
               "ask": ASKS.get(decision.get("case"), ASKS[None]) if buttons else ""}
        for k in ("cited", "answer", "open"):
            if decision.get(k):
                out[k] = decision[k]
        if problems:
            out["problems"] = problems
        if save:
            out = self._gate_save(job, out)
        else:
            out["job"] = job["id"]
        if buttons:                             # 列按鈕的、答案下面的（after：答完了才按）都等人按
            self._gate_pending = {"job": out["job"], "buttons": buttons, "content": content or job["said"], "after": decision["action"] != BUTTONS}
        if decision["action"] == BUTTONS:
            return out
        self._gate_mode = decision["action"]
        self._gate_open = None
        with self.messages_lock:
            self.messages.append({"role": "user", "content": content or job["said"]})
        if decision["action"] == TASK:
            said = job["said"]
            attached = content[len(said):] if content and content != said and content.startswith(said) else ""     # 附圖的分析（web_app/flows.py）
            self._program_reply = json.dumps({"thought": _g("program_task", kind=first.get("label", "")), "reply": _g("program_task_reply"),
                                              "action": {"task": task_of(said, attached)}}, ensure_ascii=False)
        elif decision.get("case") == FOUND:
            self._program_reply = json.dumps({"thought": _g("program_answer", lines="、".join(map(str, decision["cited"]))),
                                              "reply": decision["answer"], "action": None}, ensure_ascii=False)
        elif decision.get("case") == OPEN:
            self._gate_open = decision["open"]
        return out

    def _gate_save(self, job, out):
        """存一筆（新的一句）→ out 多帶 job（這一筆的編號）。"""
        store = self.gate_store()
        jid = store.new_id()
        store.prune(GATE_JOBS_KEEP)
        for call in job.pop("calls", []):
            store.append(jid, "calls.jsonl", {"model": job["model"], **call})
        store.save({**job, "id": jid, "decision": {k: v for k, v in out.items() if k != "events"}})
        return {**out, "job": jid}
