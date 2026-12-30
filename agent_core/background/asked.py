"""人問一個對象出了什麼事（docs/框架討論紀錄.md〈問轉推〉，2026-12-21 定案；第一百二十四次之十三起直接照事件資料庫的紀錄查，不再轉成一份 log）：照排查手冊
查最新的那一筆——排查手冊（playbook.run）、這一筆之前改了什麼（datamap.changes）、手冊寫的「查（固定）」程式全部先查（playbook.look：有新的附上，
沒有寫查過、沒有）、原因照手冊寫（playbook.cause_rows）。每一步讀紀錄都用技能 event_log 的讀法 reader（select、values、window_h；正式的是
skills_system/scripts/event_log_cmd.py 的 Reader，測試用假的）。不叫 AI（推來的事件那一套的兩個 AI 2026-12-27 收起來，git 5a259be 的
agent_core/background/pushed.py）：結果是技能的輸出，交回問的那一個領域 session，處理建議由它照輸出寫。
1. 讀：對象在往前看的範圍裡、手冊管的事件與結束的紀錄（欄位的值是對象；欄位是手冊查法寫成 {欄位} 的那幾個）。
2. 找：手冊管的事件（對得上某一節的適用、那一節的對象欄位等於對象）最新的那一筆；每一次多久結束（那一節的「- 結束：」，沒寫的不算）。
3. 查：那一筆照手冊與資料地圖查（上面）；手冊要看對象自己的 log 的那幾步，系統的事件紀錄裡沒有，照實寫請值班的人看；這一筆之後對象的紀錄另外列。
4. 存：logs/<ASKED_JOBS_DIRNAME>/<編號>/job.json（問了誰、選了哪一筆與為什麼、對到哪幾筆），只留最近 ASKED_JOBS_KEEP 個。
哪一類事件、查哪裡、哪個欄位是對象只在手冊與資料地圖（系統的部分）；這裡是通用的骨架。
"""
import os
import re
from datetime import datetime

from ..retrieval import datamap, eventdb
from ..domain_session import playbook
from ..common.config import ASKED_AFTER_ROWS, ASKED_JOBS_KEEP, ASKED_ROWS_MAX, ASKED_SHOW, CHANGES_LINES
from ..records.jobstore import JobStore

_PLAIN = re.compile(r"\{([A-Za-z_]\w*)\}")      # 查法裡的 {欄位}：問的那一筆的欄位（{①.x} 是前面的步驟記下的，不算）
WHY = "對象在往前看的範圍裡、手冊管的事件最新的那一筆"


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
    """紀錄的時間 → 本機的時間（跟 eventdb.line 同一個時區）；date：帶日期與時區。"""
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
    """人問 who 出了什麼事 → {"ok", "text"＝技能的輸出, "job"＝存檔的編號（沒有照手冊查、沒有存的是 None）}。base：技能書（手冊、資料地圖）；
    reader：技能 event_log 的讀法；root：存檔的資料夾（logs/<ASKED_JOBS_DIRNAME>）。讀不到的例外（連線、查詢）照原樣丟出去，由呼叫的人寫 [ERROR]。"""
    books, _ = playbook.load(base)
    fields = list(dict.fromkeys(f for b in books for f in subjects(b)))
    hours = f"往前 {reader.window_h:g} 小時"
    codes = sorted({a["code"] for b in books for a in b["applies"] + b["ends"]})
    mine = reader.select(codes=codes, who=who, fields=fields, last=ASKED_ROWS_MAX) if fields else []
    eps = episodes(books, mine, who)
    if not eps:
        recent = reader.select(who=who, fields=fields, last=ASKED_SHOW) if fields else []
        if not recent:
            return {"ok": False, "job": None, "text": _missing(who, fields, reader, hours)}
        return {"ok": True, "job": None, "text": "\n".join(
            [f"[PASS] {who}：{hours}沒有排查手冊管的事件（手冊沒有可以照著查的）；下面是它最後 {len(recent)} 筆紀錄。"
             f"下一步：要看現在的狀態用 api_query；手冊沒寫的原因不要自己補。", f"## {who} 最後的紀錄（{len(recent)} 筆，舊→新）"]
            + [f"- {_clock(r, True)} {r['node']}：{_one(r['line'])}" for r in recent])}
    last = eps[-1]
    ev = last["row"]
    found = playbook.run(ev, reader, base)          # 同一筆對得上好幾節：每一節都查
    known = [eventdb.line(ev)] + (found["lines"] if found else [])
    known += datamap.changes(base, reader, ev, CHANGES_LINES, given={k.split("　")[0] for k in known})
    looks, have = [], {k.split("　")[0] for k in known if "　" in k}
    for o in [o for o in (found or {}).get("options", []) if o["kind"] == "查（固定）"]:
        g = playbook.look(o, reader, ev, skip=have)
        looks += g["lines"]
        have |= {x.split("　")[0] for x in g["lines"][1:]}
    after = eventdb.ordered(reader.select(who=who, fields=fields, after=ev["id"], last=ASKED_AFTER_ROWS))
    counts = {}
    for e in eps:
        counts[e["book"]["title"]] = counts.get(e["book"]["title"], 0) + 1
    titles = (found or {}).get("titles") or [last["book"]["title"]]
    settled = bool(found and found["settled"])
    shown = eps[-ASKED_SHOW:]
    store = JobStore(root)
    jid = store.new_id()
    text = [f"[PASS] {who}：{hours}排查手冊管的事件 {len(eps)} 筆（" + "、".join(f"〈{t}〉{n} 筆" for t, n in counts.items())
            + f"）；照手冊查最新的那一筆（{_clock(ev, True)}，〈{'〉〈'.join(titles)}〉）——" + ("手冊查到原因" if settled else "手冊沒有查到原因"),
            f"## 對到的事件（{len(eps)} 筆，舊→新" + (f"，列最後 {len(shown)} 筆" if len(shown) < len(eps) else "") + "）"]
    text += [f"- {_clock(e['row'], True)}〈{e['book']['title']}〉{_one(e['row']['line'])}——{_span(e)}" for e in shown]
    text += [f"## 已知（照排查手冊整理：這一筆、手冊查到的、這一筆之前改了什麼；{len(known)} 行）"] + [f"- {k}" for k in known]
    if looks:
        text += ["## 手冊的固定查法（程式全部先查：有新的附上，沒有寫查過、沒有）"] + looks
    text += [f"## 這一筆之後 {who} 的紀錄（{len(after)} 筆，最多 {ASKED_AFTER_ROWS} 筆）"] + [f"- {_clock(r)} {r['node']}：{_one(r['line'])}" for r in after]
    text += ["## 原因（程式照手冊寫的，回答照原文引用）"] + playbook.cause_rows(found)
    text += [f"（讀法：時間是本機的時間（{_clock(ev, True)[-6:]}）；資料是事件資料庫{hours}的紀錄，「編號 N」是那一筆在事件資料庫的編號（要看它前後的紀錄用 event_log 讀），"
             f"時間後面是記的程式；手冊要看對象自己的 log 的那幾步，系統的事件紀錄裡沒有，照實寫請值班的人看；處理的做法照【原因】那一段的原文，沒寫的原因不要自己補）",
             f"存檔：{os.path.join(root, jid)}"]
    store.save({"id": jid, "kind": "asked", "who": who, "event": {"id": ev["id"], "ts": ev["ts"], "line": ev["line"]}, "why": WHY,
                "covered": [e["row"]["id"] for e in eps], "titles": titles, "settled": settled, "after": len(after)})
    store.prune(ASKED_JOBS_KEEP)
    return {"ok": True, "job": jid, "text": "\n".join(text)}
