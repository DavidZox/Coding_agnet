"""人問一個對象出了什麼事（docs/框架討論紀錄.md〈問轉推〉，2026-12-21 定案）：把對象的事件紀錄轉成跟推來的事件一樣的格式，照推來那一套
（agent_core/background/pushed.py）程式的那一半查——排查手冊（playbook.run）、推來之前改了什麼（datamap.changes）、手冊寫的「查（固定）」程式全部先查
（playbook.look：有新的附上，沒有寫查過、沒有）、原因照手冊寫（playbook.cause_rows）。推來那一套的兩個 AI（選查的 _pick、問處理建議的領域 session）
不叫：結果是技能的輸出，交回問的那一個領域 session，處理建議由它照輸出寫。
1. 讀：對象在往前看的範圍裡、手冊管的事件與結束的紀錄（欄位的值等於對象；欄位是手冊查法寫成 {欄位} 的那幾個）。讀法是 reader
   （about、before、values、window_h；正式的讀服務的事件資料庫，Events；測試用假的）。
2. 找：手冊管的事件（對得上某一節的適用、那一節的對象欄位等於對象）最新的那一筆；每一次多久結束（那一節的「- 結束：」，沒寫的不算）。
3. 轉：那一筆之前手冊會查的、資料地圖管它的那幾節要的紀錄，照時間、照 toolkit 的寫法寫成一份 log 放進存檔的資料夾；那一筆＝推來的那一行。
4. 查：照推來那一套的程式的那一半（上面）；這一筆之後對象的紀錄另外列（推來的那一刻之後的，推來那一套沒有）。
5. 存：logs/<ASKED_JOBS_DIRNAME>/<編號>/（job.json：問了誰、選了哪一筆與為什麼、轉好的推來的那一行、對到哪幾筆；logs/：轉好的紀錄），
   只留最近 ASKED_JOBS_KEEP 個。
哪一類事件、查哪裡、哪個欄位是對象只在手冊與資料地圖（系統的部分）；這裡是通用的骨架。
"""
import os
import re
from datetime import datetime

from ..retrieval import datamap, eventdb
from ..domain_session import playbook
from ..common.config import ASKED_AFTER_ROWS, ASKED_JOBS_KEEP, ASKED_ROWS_MAX, ASKED_SHOW, CHANGES_LINES
from ..records.jobstore import JobStore

_PLAIN = re.compile(r"\{([A-Za-z_]\w*)\}")      # 查法裡的 {欄位}：推來的那一筆的欄位（{①.x} 是前面的步驟記下的，不算）
WHY = "對象在往前看的範圍裡、手冊管的事件最新的那一筆"
LOOK_HEAD = "【固定查法】"                      # 程式全部先查的「查（固定）」（推來的事件是 AI 選的，寫【選的查】）
EVENTS_LOG = "events.log"                       # 轉好的紀錄（照時間一份）


class Events:
    """讀服務的事件資料庫（eventdb）給 run：對象的紀錄（about）、那一筆之前某幾種代碼與含某些字的紀錄（before）、欄位出現過的值（values）。"""

    def __init__(self, conn, cfg):
        self.conn, self.cfg = conn, cfg
        self.window_h = cfg["window"].total_seconds() / 3600

    def about(self, pairs, codes=None, after=None, most=ASKED_ROWS_MAX):
        return eventdb.about(self.conn, self.cfg, pairs, codes, after, most)

    def before(self, codes, ident, words=()):
        return eventdb.before(self.conn, self.cfg, codes, ident, words=words)

    def values(self, fields):
        return eventdb.values(self.conn, self.cfg, fields)


def subjects(book):
    """一節的對象欄位：查法與「查（固定）」寫成 {欄位} 的那幾個（例：robot={robot}、{robot} 的 log）。"""
    out = []
    for src in book["steps"] + [o["source"] for o in book["advice"] if "source" in o]:
        for text in [src["log"]] if "log" in src else src.get("where", {}).values():
            out += _PLAIN.findall(text)
    return list(dict.fromkeys(out))


def _mine(book, row, who):
    return any(str(row["fields"].get(f, "")) == who for f in subjects(book))


def _ended(book, row, who):
    return _mine(book, row, who) and any(e["code"] == row["code"] and all(playbook._hit(str(row["fields"].get(k, "")), v) for k, v in e["where"].items())
                                         for e in book["ends"])


def _t(row):
    return datetime.fromisoformat(row["ts"]).timestamp()


def _clock(row, date=False):
    """紀錄的時間 → 本機的時間（跟 playbook.line_text 同一個時區）；date：帶日期與時區。"""
    local = datetime.fromtimestamp(_t(row)).astimezone()
    return f"{local:%Y-%m-%d %H:%M:%S} {local.isoformat()[-6:]}" if date else f"{local:%H:%M:%S}"


def _took(sec):
    sec = int(round(sec))
    return f"{sec // 60} 分 {sec % 60} 秒" if sec >= 60 else f"{sec} 秒"


def episodes(books, rows, who):
    """對象的紀錄（舊→新）→ 每一次手冊管的事件 [{"row", "book", "end": 結束的那一筆或 None, "next": 同一節下一次的那一筆或 None}]（舊→新）。
    結束：那一節的「- 結束：」對得上、對象一樣、在同一節下一次之前的第一筆；那一節沒寫結束的 end 一律是 None。"""
    hits = [(k, r, b) for k, r in enumerate(rows) for b in books if playbook.matches(b, r["code"], r["fields"]) and _mine(b, r, who)]
    out = []
    for n, (k, r, b) in enumerate(hits):
        nxt = next(((j, x) for j, x, y in hits[n + 1:] if y is b), None)
        later = rows[k + 1:nxt[0] if nxt else len(rows)]
        out.append({"row": r, "book": b, "end": next((x for x in later if _ended(b, x, who)), None), "next": nxt and nxt[1]})
    return out


def _span(ep):
    """一次事件多久結束（給人看的一句）。"""
    if not ep["book"]["ends"]:
        return "手冊這一節沒寫結束的紀錄（不算多久）"
    if ep["end"]:
        return f"{_took(_t(ep['end']) - _t(ep['row']))}後結束（{ep['end']['code']}，{_clock(ep['end'])}）"
    return f"下一次（{_clock(ep['next'])}）之前沒有記到結束" if ep["next"] else "到讀的這一刻還沒有記到結束"


def _one(text):
    return " ".join(str(text or "").splitlines())


def _write(rows, folder):
    """紀錄 → 照時間寫成一份 toolkit 寫法的 log（EVENTS_LOG；[等級] [秒] [記的程式]: 原文，換行換成空格）→ {編號: playbook.read_logs 讀回來的那一行}。
    一份、照時間：跟推來的事件的資料夾一樣，系統的事件照時間在同一份 log 裡——手冊的「最後 N 筆」照檔案裡的順序挑，分成一個程式一份時會變成照檔名。"""
    os.makedirs(folder, exist_ok=True)
    lines, where = [], {}
    for r in eventdb.ordered(rows):
        node = re.sub(r"[^A-Za-z0-9_.-]", "_", r["node"] or "unknown")
        level, msg = str(r["level"] or "info").upper(), _one(r["line"])
        lines.append(f"[{level}] [{_t(r):.6f}] [{node}]: {msg}")
        where[r["id"]] = (_t(r), EVENTS_LOG, len(lines), level, node, msg)
    with open(os.path.join(folder, EVENTS_LOG), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return where


def _needs(books, base, code):
    """照手冊查這幾節、資料地圖管這種事件的節要的紀錄 → (代碼, 字)：查法與「查（固定）」寫的代碼，地圖「影響」寫著它的節的資料（代碼或 log 裡的字）。"""
    codes = [c for b in books for st in b["steps"] for c in st.get("code", [])]
    codes += [c for b in books for o in b["advice"] if "source" in o for c in o["source"].get("code", [])]
    words = []
    for _, nodes in datamap.load(base)[0]:
        for n in nodes:
            if code in n["affects"]:
                codes += (n["source"] or {}).get("codes") or []
                words += (n["source"] or {}).get("words") or []
    return sorted(set(codes)), sorted(set(words))


def _missing(who, fields, reader, hours):
    """對象在往前看的範圍裡一筆都沒有 → [ERROR] 與每個對象欄位出現過的值（每個最多 ASKED_SHOW 個）。"""
    if not fields:
        return f"[ERROR] 排查手冊沒有寫對象的欄位（查法裡的 {{欄位}}），對不到「{who}」。下一步：用 api_query 查這個服務。"
    text = [f"[ERROR] {hours}的紀錄裡，欄位 {'、'.join(fields)} 都沒有「{who}」這個值。下一步：照下面列的換一個再查"
            f"（使用者說的名字對不上時問使用者是哪一個），或先用 api_query 看系統現在有哪些。"]
    for f in fields:
        seen = reader.values([f])
        text += [f"## {f} 出現過的值（{len(seen)} 個" + (f"，列前 {ASKED_SHOW} 個" if len(seen) > ASKED_SHOW else "") + "）"]
        text += [f"- {v}" for v in seen[:ASKED_SHOW]]
    return "\n".join(text)


def run(base, who, reader, root):
    """人問 who 出了什麼事 → {"ok", "text"＝技能的輸出, "job"＝存檔的編號（沒有轉、沒有存的是 None）}。base：技能書（手冊、資料地圖）；
    root：存檔的資料夾（logs/<ASKED_JOBS_DIRNAME>）。讀不到的例外（連線、查詢）照原樣丟出去，由呼叫的人寫 [ERROR]。"""
    books, _ = playbook.load(base)
    fields = list(dict.fromkeys(f for b in books for f in subjects(b)))
    pairs = [(f, who) for f in fields]
    hours = f"往前 {reader.window_h:g} 小時"
    codes = sorted({a["code"] for b in books for a in b["applies"] + b["ends"]})
    mine = eventdb.ordered(reader.about(pairs, codes=codes)) if pairs else []
    eps = episodes(books, mine, who)
    if not eps:
        recent = eventdb.ordered(reader.about(pairs, most=ASKED_SHOW)) if pairs else []
        if not recent:
            return {"ok": False, "job": None, "text": _missing(who, fields, reader, hours)}
        return {"ok": True, "job": None, "text": "\n".join(
            [f"[PASS] {who}：{hours}沒有排查手冊管的事件（手冊沒有可以照著查的）；下面是它最後 {len(recent)} 筆紀錄。"
             f"下一步：要看現在的狀態用 api_query；手冊沒寫的原因不要自己補。", f"## {who} 最後的紀錄（{len(recent)} 筆，舊→新）"]
            + [f"- {_clock(r, True)} {r['node']}：{_one(r['line'])}" for r in recent])}
    last = eps[-1]
    ev = last["row"]
    hit = [b for b in books if playbook.matches(b, ev["code"], ev["fields"])]     # 同一筆對得上好幾節：每一節要的都讀
    need, words = _needs(hit, base, ev["code"])
    rows = {r["id"]: r for r in reader.before(need, ev["id"], words=words)}
    rows[ev["id"]] = ev
    store = JobStore(root)
    jid = store.new_id()
    folder = store.path(jid, "logs")
    where = _write(list(rows.values()), folder)
    push = {"event": f"{_clock(ev)} {where[ev['id']][4]}：{where[ev['id']][5]}", "ask": "", "known": [playbook.line_text(where[ev["id"]])],
            "facts": ""}       # 跟推來的事件同一種格式：推來的那一行、已知的第一行是它在轉好的 log 裡的那一行
    found = playbook.run(push, folder, base)
    push = dict(push, known=push["known"] + (found["lines"] if found else []))
    push = dict(push, known=push["known"] + datamap.changes(base, folder, push, CHANGES_LINES))
    looks, have = [], {k.split("　")[0] for k in push["known"] if "　" in k}
    for o in [o for o in (found or {}).get("options", []) if o["kind"] == "查（固定）"]:
        g = playbook.look(o, push, folder, skip=have, head=LOOK_HEAD)
        looks += g["lines"]
        have |= {x.split("　")[0] for x in g["lines"][1:]}
    after = eventdb.ordered(reader.about(pairs, after=ev["id"], most=ASKED_AFTER_ROWS))
    counts = {}
    for e in eps:
        counts[e["book"]["title"]] = counts.get(e["book"]["title"], 0) + 1
    titles = (found or {}).get("titles") or [last["book"]["title"]]
    settled = bool(found and found["settled"])
    shown = eps[-ASKED_SHOW:]
    text = [f"[PASS] {who}：{hours}排查手冊管的事件 {len(eps)} 筆（" + "、".join(f"〈{t}〉{n} 筆" for t, n in counts.items())
            + f"）；照手冊查最新的那一筆（{_clock(ev, True)}，〈{'〉〈'.join(titles)}〉）——" + ("手冊查到原因" if settled else "手冊沒有查到原因"),
            f"## 對到的事件（{len(eps)} 筆，舊→新" + (f"，列最後 {len(shown)} 筆" if len(shown) < len(eps) else "") + "）"]
    text += [f"- {_clock(e['row'], True)}〈{e['book']['title']}〉{_one(e['row']['line'])}——{_span(e)}" for e in shown]
    text += [f"## 已知（照推來那一套整理：這一筆、手冊查到的、這一筆之前改了什麼；{len(push['known'])} 行）"] + [f"- {k}" for k in push["known"]]
    if looks:
        text += ["## 手冊的固定查法（程式全部先查：有新的附上，沒有寫查過、沒有）"] + looks
    text += [f"## 這一筆之後 {who} 的紀錄（{len(after)} 筆，最多 {ASKED_AFTER_ROWS} 筆）"] + [f"- {_clock(r)} {r['node']}：{_one(r['line'])}" for r in after]
    text += ["## 原因（程式照手冊寫的，回答照原文引用）"] + playbook.cause_rows(found)
    text += [f"（讀法：時間是本機的時間（{_clock(ev, True)[-6:]}）；資料是事件資料庫{hours}的紀錄，照時間轉成一份（{EVENTS_LOG}:行號 是那一份的第幾行，"
             f"時間後面是記的程式）；手冊查「對象自己的 log」的那幾步，資料庫裡沒有它自己的 log，寫查過、沒有；處理的做法照【原因】那一段的原文，沒寫的原因不要自己補）",
             f"存檔：{os.path.join(root, jid)}"]
    store.save({"id": jid, "kind": "asked", "who": who, "event": {"id": ev["id"], "ts": ev["ts"], "line": ev["line"]}, "why": WHY,
                "push": {"event": push["event"], "known": push["known"][:1]}, "covered": [e["row"]["id"] for e in eps], "titles": titles,
                "settled": settled, "rows": len(rows), "after": len(after)})
    store.prune(ASKED_JOBS_KEEP)
    return {"ok": True, "job": jid, "text": "\n".join(text)}
