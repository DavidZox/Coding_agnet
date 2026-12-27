"""推來的一件交給 AI 寫（推來的事件的第 4 段之 ④a；框架討論紀錄第九十三、九十四次）：卡片上寫了幾題，AI 就答幾題。
什麼時候排、排哪幾件由監看判（agent_core/background/watch.py：一則通知出去時卡片上還沒問過的題目；開著的件照排優先前 PUSHED_AI_MAX 件問 AI，其他只查），
在背景另一條線做（agent_core/background/track.py，不擋監看）；這裡是一次（一件、這幾題）的事：
1. 程式先查（那一刻）：卡片那一刻的標題與每一行、每一筆的原文、這幾種事件的意思（字典）、這一件說到的東西現在的狀態（status_check；流程卡的「一輪」——站——
   與還沒對到對象的「重複」不另外查；說到的車手上的對象也查：監看記下的走過的紀錄裡最後一筆帶著那台車、也是某一個對象的，推來之前就結束的不算——站名與第幾站在那裡）、
   那幾個對象走過的紀錄（監看記下的、流程卡寫到的那幾種，推來那幾筆不重複，一個最多最後 PUSHED_TRAIL_LAST 筆，照時間、寫哪一步）、
   對得上手冊第一部分某一節的紀錄照那一節的對象查（handbook_check）；兩支各最多 PUSHED_LOOK_MAX 個，跟人打「/status_check」
   「/handbook_check」同一支、同一份輸出（寫給會叫工具的 AI 的「下一步：…」拿掉）。沒有 AI 時卡片上的「程式查的」就是這一份。
   車手上的對象與走過的紀錄是第九十七次加的（待辦 #190：答案要用到的紀錄一半沒附上）；每一種代碼都附意思也試過，26b 反而掉分（無關的意思把它帶偏），沒有留。
2. AI（這一次要問、叫得到模型時）：一次一個呼叫，題目照問號切成問句、編號；只填每一句的回答（incident_answer_schema：一句一格、照編號都要寫）。
   給模型的字在 prompts/harness/pushed.md（incident_system、incident_user、incident_again、incident_empty、incident_tokens）。
3. 程式核對：每一句都要有字；號碼、英數字的名字要在查到的或題目裡（verification 的 missing_tokens）。對不上附上哪幾個字交回一次，還不對就不用 AI 寫的、只出程式查的。
4. 存：logs/<PUSHED_AI_DIRNAME>/<編號>/（job.json：哪一件、哪幾題、程式查的、AI 的回答、核對、模型、提示的版本；calls.jsonl：每一次呼叫的 prompt 與原文）。
一題的狀態（監看記在那一件的 ai 裡，網頁照它畫）：WAIT 還沒問 AI、QUEUED 排著或在寫、DONE AI 寫好了（核對過）、FAILED AI 寫的沒過核對、NO_MODEL 叫不到模型。"""
import hashlib
import json
import re
import time
from datetime import datetime

from ..common import prompt_files
from ..common.config import NUM_CTX, PUSHED_LOOK_MAX, PUSHED_TRAIL_LAST
from ..common.protocol import program_message
from ..common.schemas import incident_answer_schema
from ..domain_session import playbook
from ..records.jobstore import JobStore
from ..verification.answers import with_clock
from ..verification.extract import missing_tokens
from . import asked

WAIT, QUEUED, DONE, FAILED, NO_MODEL = "wait", "queued", "done", "failed", "no_model"
STATUS, BOOK = "status_check", "handbook_check"      # 程式先查用的兩支技能（look 的第一個參數）
_QUESTION = re.compile(r"[^？?]+[？?]?")


def _p(key, /, **fields):
    return prompt_files.load("harness/pushed.md", key, **fields)


def _hms(t):
    return datetime.fromtimestamp(t).strftime("%H:%M:%S")


def version():
    """給模型的字的版本（這幾段範本的雜湊）：每一筆都記著，改了提示看得出來是哪一版寫的。"""
    text = "\n".join((_p("incident_system"), _p("incident_user"), _p("incident_again"), _p("incident_empty"), _p("incident_tokens")))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def questions(asks):
    """卡片上的題目 → [(第幾題（0 起）, 問句)]：一題照問號切成問句（「…？…？」是兩句；沒有問號的整題一句）。"""
    out = []
    for k, a in enumerate(asks):
        for m in _QUESTION.finditer(a):
            q = m.group().strip()
            if q.strip("？? "):
                out.append((k, q))
    return out


def _owner(w, rec):
    """一筆走過的紀錄是哪一個對象的：帶著對象的值，或帶著學過是哪一個對象的「重複」的值；都沒有是 None。"""
    got = rec["values"].get(w.flow["object"]) or [w.state["items"][v] for v in rec["values"].get(w.flow["repeat"], []) if v in w.state["items"]]
    return got[0] if got else None


def _held(w, inc):
    """這一件說到的東西（對象、重複、一輪以外的，例：車）手上的對象：走過的紀錄裡最後一筆帶著它、也是某一個對象的那一筆；這一件本來就說到的、
    這一件開始之前就結束的不算 → [對象的值]。"""
    flow, out = w.flow, []
    mine = [v for node, v in inc["things"] if node == flow["object"]]
    for node, v in inc["things"]:
        if node in (flow["object"], flow["repeat"], flow["round"]):
            continue
        k = next((o for o in (_owner(w, rec) for rec in reversed(w.trail) if v in rec["values"].get(node, [])) if o), None)
        end = w.state["ended"].get(k) if k else None
        if k and k not in mine + out and not (end and end["t"] < inc["first"]):
            out.append(k)
    return out


def snapshot(w, inc, now):
    """這一件那一刻的樣子（在監看的鎖裡取，之後背景照它查、照它問）：卡片的標題與每一行、每一筆的原文、字的意思、要查狀態的東西（[節, 值, 名字]；
    說到的車手上的對象接在後面）、那幾個對象走過的紀錄（[名字, [{t, code, say, fields}]]；對象與它的重複的編號不寫）、對象與流程卡的名字、
    領域的資料夾（手冊在它上一層的技能書）。"""
    view = w.render(inc)
    obj, skip = w.flow["object"], (w.flow["round"], w.flow["repeat"])
    things = [[node, v] for node, v in inc["things"] if node not in skip] + [[obj, k] for k in _held(w, inc)]
    label = lambda node, v: f"{node} {w.name_of(node, v)}".replace(" 「", "「")     # noqa: E731
    ids, trail = {s["id"] for s in inc["rows"]}, []
    for k in [v for node, v in things if node == obj]:
        drop = {k} | {i for i, o in w.state["items"].items() if o == k}
        recs = [{"t": rec["t"], "code": rec["code"], "say": rec["say"], "fields": {f: x for f, x in rec["fields"].items() if str(x) not in drop}}
                for rec in w.trail if rec["id"] not in ids and _owner(w, rec) == k]
        if recs:
            trail.append([label(obj, k), recs[-PUSHED_TRAIL_LAST:]])
    return {"incident": inc["id"], "domain": w.name, "folder": w.folder, "at": now, "title": view["title"], "lines": view["lines"],
            "rows": [{"t": s["t"], "code": s["code"], "level": s["level"], "fields": s["fields"]} for s in inc["rows"]],
            "meanings": {c: (w.events.get(c) or {}).get("meaning", "") for c in dict.fromkeys(s["code"] for s in inc["rows"])},
            "things": [[node, v, label(node, v)] for node, v in things], "trail": trail, "object": obj, "flow": w.flow["name"]}


def _clean(text):
    """技能的輸出 → 給這裡看的：每一行寫給會叫工具的 AI 的「下一步：…」拿掉（這裡的 AI 不叫工具，人看了也用不到）。"""
    return "\n".join(line.split("下一步：", 1)[0].rstrip() for line in str(text or "").strip().splitlines())


def _subjects(snap, base):
    """對得上手冊第一部分某一節的紀錄 → 那一節的對象的值（例：那一筆的車），照出現的順序、不重複。"""
    books, out = playbook.load(base)[0], []
    for r in snap["rows"]:
        for b in books:
            if playbook.matches(b, r["code"], r["fields"]):
                for f in asked.subjects(b):
                    v = str(r["fields"].get(f) or "").strip()
                    if v and v not in out:
                        out.append(v)
    return out


def gather(snap, look, base, now):
    """程式先查 → (事實的全文, [每一個查的 {kind, who, label}])。look(技能, 對象) → 那一支技能的輸出（track.Service 接上真的、評測與測試接假的）；
    base：技能書（手冊）；now：查的時間。"""
    at = _hms(now)
    out = [f"【推來的這一件】（網頁卡片 {_hms(snap['at'])} 的樣子）", snap["title"]] + [f"- {x}" for x in snap["lines"]]
    out += [f"【每一筆的原文】（{len(snap['rows'])} 筆；時間、代碼、等級、欄位）"]
    out += [f"- {_hms(r['t'])} {r['code']} {r['level']} " + " ".join(f"{k}={v}" for k, v in r["fields"].items()) for r in snap["rows"]]
    out += ["【這幾種事件的意思】（字典）"] + [f"- {c}：{m or '字典沒有寫'}" for c, m in snap["meanings"].items()]
    plan = [(STATUS, v, label) for _, v, label in snap["things"]][:PUSHED_LOOK_MAX]
    plan += [(BOOK, v, v) for v in _subjects(snap, base)][:PUSHED_LOOK_MAX]
    done = []
    for kind, who, label in plan:
        try:
            text = _clean(look(kind, who))
        except Exception as e:      # noqa: BLE001  一支出錯照實寫，其他照查
            text = f"[ERROR] {kind} 出錯：{type(e).__name__}: {' '.join(str(e).split())[:200]}"
        done.append({"kind": kind, "who": who, "label": label, "text": text})
    for kind, head in ((STATUS, "現在的狀態"), (BOOK, "照手冊查")):
        mine = [d for d in done if d["kind"] == kind]
        if mine:
            out += [f"【{head}】（{at} 查的；{kind}，跟打「/{kind}」同一支）"] + [f"◆ {d['label']}\n{d['text']}" for d in mine]
        if kind == STATUS and snap["trail"]:
            out += [f"【{snap['object']}走過的紀錄】（到 {_hms(snap['at'])} 為止；流程卡〈{snap['flow']}〉寫到的那幾種，推來的那幾筆不重複列；時間、代碼（哪一步）、欄位）"]
            out += [f"◆ {name}（{len(recs)} 筆）\n" + "\n".join(f"- {_hms(r['t'])} {r['code']}" + (f"（{r['say']}）" if r["say"] else "")
                                                                + "".join(f" {k}={v}" for k, v in r["fields"].items() if v not in (None, "", "-")) for r in recs)
                    for name, recs in snap["trail"]]
    return "\n".join(out), [{k: d[k] for k in ("kind", "who", "label")} for d in done]


def _check(obj, qs, facts, asked_text):
    """AI 回的 → 每一句的回答（照編號）；沒寫的、寫了查到的與題目裡都沒有的號碼與名字 → 丟 ValueError（說明是交回的那一段）。"""
    got = obj.get("answers") if isinstance(obj, dict) else None
    got = got if isinstance(got, dict) else {}
    texts = {n: " ".join(str(got.get(str(n)) or "").split()) for n in range(1, len(qs) + 1)}
    texts = {n: t for n, t in texts.items() if t}
    evidence, bad = with_clock(facts) + "\n" + asked_text, []
    for n in range(1, len(qs) + 1):
        if n not in texts:
            bad.append(_p("incident_empty", n=n))
            continue
        miss = missing_tokens(texts[n], evidence, facts, asked_text)
        if miss:
            bad.append(_p("incident_tokens", n=n, tokens="、".join(miss)))
    if bad:
        raise ValueError("\n".join(bad))
    return [texts[n] for n in range(1, len(qs) + 1)]


def write(chat, model, asks, facts, at, log):
    """AI 一次答這幾題 → ([每一題 {ask, parts: [{q, text}]}] 或 None（兩次都沒過核對、叫的時候出錯）, 最後的問題, 是不是叫的時候出錯)。
    log(紀錄)：每一次呼叫記一筆。"""
    qs = questions(asks)
    listed = "\n".join(f"{n}. {q}" for n, (_, q) in enumerate(qs, 1))
    asked_text = "\n".join(asks)
    msgs = [{"role": "system", "content": _p("incident_system")}, {"role": "user", "content": _p("incident_user", questions=listed, at=at, facts=facts)}]
    err = ""
    for _ in range(2):
        t0, raw = time.time(), ""
        try:
            res = chat(model=model, messages=msgs, format=incident_answer_schema(len(qs)), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
        except Exception as e:      # noqa: BLE001  叫的時候出錯（斷線、模型載不起來）：不再叫，照實記
            err = f"叫模型出錯：{type(e).__name__}: {' '.join(str(e).split())[:200]}"
            log({"model": model, "messages": msgs, "response": "", "error": err, "ms": round((time.time() - t0) * 1000)})
            return None, err, True
        got = None
        try:
            raw = (res["message"]["content"] or "").strip()
            got = _check(json.loads(raw), qs, facts, asked_text)
            err = ""
        except ValueError as e:     # 不是 JSON（JSONDecodeError 也是 ValueError）、核對沒過：附上原因交回一次
            err = str(e) if not isinstance(e, json.JSONDecodeError) else f"回的不是 JSON：{e}"
        except (KeyError, TypeError) as e:
            err = f"回的格式不對：{type(e).__name__}: {e}"
        log({"model": model, "messages": msgs, "response": raw, "error": err or None, "ms": round((time.time() - t0) * 1000)})
        if got is not None:
            out = [{"ask": a, "parts": []} for a in asks]
            for (k, q), text in zip(qs, got):
                out[k]["parts"].append({"q": q, "text": text})
            return out, "", False
        msgs = msgs + [{"role": "assistant", "content": raw or "（沒有回）"}, program_message(_p("incident_again", problems=err))]
    return None, err, False


def run(snap, asks, look, base, root, chat=None, model="", down="", clock=time.time):
    """一次（一件、這幾題）→ 監看記的那一份 {at, t, asks, facts, looked, ai（這一次有沒有問 AI）, model, answers, state（每一題的狀態）, note, job}。
    chat 是 None＝這一次不問 AI（排在前幾件之外）；down 是叫不到模型的原因（呼叫的人先問過 stopping.model_down）：有寫就不問、照實記。root：存檔的資料夾。"""
    now = clock()
    facts, looked = gather(snap, look, base, now)
    store = JobStore(root)
    jid = store.new_id()
    answers, note, state, ai = None, "", {a: WAIT for a in asks}, bool(chat is not None and model and not down)
    if chat is not None and not ai:
        note, state = down or "沒有選模型", {a: NO_MODEL for a in asks}
    elif ai:
        answers, problem, called = write(chat, model, asks, facts, _hms(now), lambda rec: store.append(jid, "calls.jsonl", rec))
        if answers is not None:
            state = {a: DONE for a in asks}
        else:
            note = problem if called else f"AI 寫的沒有通過核對，只出程式查的：{problem}"
            state = {a: NO_MODEL if called else FAILED for a in asks}
    batch = {"at": _hms(now), "t": now, "asks": list(asks), "facts": facts, "looked": looked, "ai": bool(ai), "model": model if ai else "",
             "answers": answers or [], "state": state, "note": note, "job": jid}
    store.save({"id": jid, "kind": "pushed_ai", "incident": snap["incident"], "domain": snap["domain"], "card_at": snap["at"], "looked_at": now,
                "asks": list(asks), "questions": [q for _, q in questions(asks)], "title": snap["title"], "facts": facts, "looked": looked,
                "ai": bool(ai), "model": model, "down": down, "answers": answers, "state": state, "note": note, "versions": {"prompt": version()}})
    return batch


def broken(asks, error, now):
    """程式出錯（存不了檔…）的那一次 → 監看記的那一份：那幾題當成還沒問（按「請 AI 看這一件」再問），照實寫。"""
    return {"at": _hms(now), "t": now, "asks": list(asks), "facts": "", "looked": [], "ai": False, "model": "", "answers": [],
            "state": {a: WAIT for a in asks}, "note": f"程式出錯：{error}", "job": ""}


def view(ai, asks):
    """一件的 ai（監看記的）→ 網頁要畫的：{asks: [卡片上每一題 {ask, state, parts, at, model}], facts: [{at, text, ai, model, note}]（新的在前）,
    busy（有排著的）, can（有還沒有 AI 回答、也沒排著的：顯示「請 AI 看這一件」）}。還沒有任何一次是 None。"""
    if not ai:
        return None
    rows = []
    for a in asks:
        s = ai["asks"].get(a, "")
        b = next((x for x in reversed(ai["batches"]) if a in x["asks"] and x["answers"]), None)
        got = next((x["parts"] for x in (b or {}).get("answers", []) if x["ask"] == a), [])
        rows.append({"ask": a, "state": s, "parts": got, "at": b["at"] if b else "", "model": b["model"] if b else ""})
    facts = [{"at": b["at"], "text": b["facts"], "ai": b["ai"], "model": b["model"], "note": b["note"]} for b in reversed(ai["batches"])]
    return {"asks": rows, "facts": facts, "busy": any(r["state"] == QUEUED for r in rows),
            "can": any(r["state"] not in (QUEUED, DONE) for r in rows)}
