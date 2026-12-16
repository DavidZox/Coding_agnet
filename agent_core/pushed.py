"""系統推來的事件（框架討論紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：推的那一邊（例如調度系統）先分好——已知是系統自己的
事件、程式找好的行；要查的是一句「為什麼」。不經過主 session。先照排查手冊查（agent_core/playbook.py；〈第 28 步：排查手冊的初稿（定案）〉）：
對上的那一節查到的行照原文加進已知、其他附上的拿掉重複的行，問題附手冊建議的做法；手冊查到原因時不列方向，照要查的那一題交辦（AI 照已知回答、選建議）。
手冊查到原因時，原因由程式照手冊說：問題附上那一節的說明、回覆先放【原因】（那一節的說明與這一次對上的做法），照要查的那一題交辦時只問處理建議
（框架討論紀錄第 4 節〈已知的照手冊說：做法〉）。
自由查看（AGENT_PUSHED_FREE=1，評測用；框架討論紀錄第 4 節〈框架還是模型〉的 B）：手冊沒對上或沒查到原因時不想方向，照要查的那一題交辦一次，
上限給 DIRECTIONS_MAX 個方向加起來的技能次數與回合。
只留猜測、程式查證（AGENT_PUSHED_GUESS=1，評測用；框架討論紀錄第 2 節〈方向只留猜測、程式查證（定案）〉）：手冊沒對上或沒查到原因時不想方向，
乾淨的 session 一次列最多 GUESSES_MAX 個猜測（猜什麼、如果是真的應該看得到什麼、程式能查的一種；不寫去哪查），一個猜測一個查證：程式先照那一種查
（playbook.check：某種事件、某個對象的 log、資源快照），查到的行加進那一次交辦的已知，再交辦給領域 session（只給猜測，去哪查它自己決定）；
回報那一項時另外寫判定（verdict：成立／不成立／查不到），程式照判定停——判定成立、而且回答過了核對才算成立（不看有沒有回答：寫了「不成立」也是回答），
成立之後再判根據（_basis_check；框架討論紀錄第 4 節〈f6 量完之後〉）：乾淨的 session 只看查證第 1 項引用的那幾行，有一行寫著那個原因、或改動會讓這種事
更容易發生才算；都沒成立時回覆只列出查過的猜測（不印沒成立的回答與建議）、請值班的人確認。列不出猜測時照要查的那一題交辦一次。
有資料地圖時（datamap.py；框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 1 步），列猜測與每一個查證都附上整份地圖（種類附推來那一刻資料裡實際的值與筆數）；
查證成立之後（核對手冊另提的原因也是）往下一層一次（第 2 步，_deeper）：程式照地圖的關係列下一站，乾淨的 session 問「原因還是經過」，選了下一站或自己找就再交辦一次，判定成立、
根據也算才用它。
手冊沒對上或沒查到原因時，乾淨的 session 想一個要查的方向（附上的紀錄還沒回答的問題、要去哪裡查；〈第 28 步：第 9 件量完之後（定案）〉，使用者的方向清單），
程式交辦給領域 session（子目標是那個方向，項目是那個方向的問題與處理建議；附上的已知讓「建議」那一項不收查不到），查到就停；查不到時程式把前面所有方向的
經過（問什麼、技能、結果與沒過的原因、回答的前幾句、引用過的行）附上再想下一個（框架討論紀錄第 4 節〈想方向的 AI 也帶著經過〉；想不到了、或跟查過的一模一樣就停），
最多 DIRECTIONS_MAX 個；交辦下一個方向也帶著這份經過（〈建議帶著 AI 去查與做 第 4 步〉，引用過的行可以直接當出處）。列不出方向時照要查的那一題交辦。
方向查到、還沒到上限時，查到的回答也加進經過、再問想方向的 AI 一次（〈停在機制這一層〉）：說到原因就停，只把推來的事件或事情怎麼發生的換句話說就往下一層
——一件事最多問 DEEPER_MAX 次，問過之後再查到就停（〈往下一層一件事最多一次〉）。
再想方向之前，回答提到的對象在資料夾裡自己的 log、這幾個方向都還沒讀過的，程式讀推來那一刻之前的最後幾行放進經過（可以直接當出處），想方向的那一則另外列出
還沒有方向讀過的紀錄檔（〈沒去看另一個對象自己的紀錄〉）。
回覆由程式組——推來的那一行、已知（照原文，含手冊查到的）、查過的方向與結果、查到的每一個方向（都查不到時是最後一個）的每一項回答。沒有要查的那一題時不叫模型。
手冊對上的那一節有「查（固定）」的建議時（框架討論紀錄第 4 節〈建議帶著 AI 去查與做（草案）〉第 2 步），先讓 AI 一次選一個（或可以回答了、自己找），
程式照選項查、查到的行加進已知，最多選 PICKS_MAX 次；說可以回答了、或手冊查到原因而查的都試過，照要查的那一題交辦一次；說自己找、或沒查到原因，列方向。
"""
import json
import os
import re
import time

from . import answers, datamap, domain_session, playbook, prompt_files
from .config import (BASIS_KINDS, BOOK_MATCH, CHANGES_LINES, DEEPER_MAX, DIRECTION_TRAIL_CHARS, DIRECTION_TRAIL_LINES, DIRECTIONS_MAX, DOMAIN_STEPS_MAX, DOMAIN_TURNS_MAX,
                     GUESS_CHECK_LINES, GUESS_VERDICTS, GUESSES_MAX, NUM_CTX, OWN_LOG_LINES, OWN_LOGS_MAX, PICKS_MAX, PLAN_JOBS_DIRNAME, PUSHED_FREE,
                     PUSHED_GUESS, UNREAD_FILES_MAX)
from .jobstore import JobStore
from .schemas import basis_check_schema, book_check_schema, direction_schema, directions_schema, guesses_schema, pick_schema


def _p(key, /, **fields):
    return prompt_files.load("harness/pushed.md", key, **fields)


def _trail(session, n, question, job):
    """查過的方向 → 交給想方向的 AI 與下一個方向的一筆經過（框架討論紀錄第 4 節〈建議帶著 AI 去查與做 第 4 步〉，待辦 #61；查到的也算，〈停在機制這一層〉）：
    問什麼、用了哪些技能與參數、結果（查到；查不到；答了但沒通過核對與沒過的原因；沒有回答與 session 的狀態）、回答的前幾句、引用過的行
    （程式從檔案讀的原文，下一個方向可以直接當出處）。"""
    job = job or {}
    a = next((x for x in job.get("answers") or [] if x.get("item") == 1), None)
    if a is None:
        status, note = "沒有回答", domain_session.STATUS_TEXT.get(job.get("status"), "")
    elif a["status"] == "not_found":
        status, note = "查不到", ""
    elif "1" not in (job.get("problems") or {}):
        status, note = "查到", ""
    else:
        status, note = "答了，但沒通過核對", "；".join((job.get("problems") or {}).get("1") or [])
    text = " ".join(str((a or {}).get("text") or "").split())
    return {"n": n, "job": job.get("id"), "question": question, "steps": domain_session.steps_text(job), "status_text": status, "note": note,
            "answer": text[:DIRECTION_TRAIL_CHARS] + ("…" if len(text) > DIRECTION_TRAIL_CHARS else ""),
            "lines": session.cited_lines(job)[:DIRECTION_TRAIL_LINES] if job else []}


def _guess_row(t):
    """查過的一個猜測 → 回覆的一行：猜什麼、應該看得到什麼、程式查了什麼（查到幾筆、查過沒有，或沒有查）、查證的判定（判定成立、回答沒過核對的寫明）。"""
    how = "沒有" if t["checked"] is None else f"{t['check']} {t['target']}，" + (
        f"查到 {t['checked']} 筆" if t["checked"] else f"查到的 {t['already']} 筆已經在已知裡" if t["already"] else "查過、沒有")
    said = (t["verdict"] if t["found"] or t["verdict"] != GUESS_VERDICTS[0] else f"{t['verdict']}，但回答沒通過核對") if t["verdict"] else "沒有判定"
    b = t.get("basis") or {}
    if b.get("why"):            # 判根據不算：引用的行沒有一行寫著它，或它靠的改動不會讓這種事更容易發生
        said = f"{t['verdict']}，但{b['why']}——不算成立"
    elif b.get("note"):         # 算成立、靠的改動系統沒寫說明：判的 AI 照名稱判的，請值班的人確認
        said = f"{t['verdict']}（靠的改動 {b['line']}：{b['note']}，請確認）"
    return f"{t['n']}. {t['guess']}（應該看得到：{t['expect']}；程式查：{how}）——{said}"


def _move(param, old, new, way):
    """一個參數的改動（datamap.moves 的一筆）→ 給判根據看的方向（程式算的：變大、變小、打開、關掉；看不出改之前的寫明）。"""
    if way in ("on", "off"):
        return _p("move_on" if way == "on" else "move_off", param=param, new=new)
    if old is None:
        return _p("move_unknown", param=param, new=new)
    return _p("move_up" if way == "up" else "move_down" if way == "down" else "move_same" if way == "same" else "move_other", param=param, old=old, new=new)


def direction_messages(event, ask, cause, line, ways, docs):
    """判根據的一筆改動單獨問的那一則（框架討論紀錄第 4 節〈f7 量完之後〉的小實驗驗過的問法；short_check.probe 也用）→ (system, user)：
    推來的、說是原因的、改動那一行、程式算的方向（ways：datamap.moves）、系統寫的說明（docs：[(路徑, 名稱, 說明)]——設定頁那個參數的；
    改動那一行是事件時，推來的時候附的那一種事件的說明 (代碼, 等級與欄位, 說明)，meanings）。"""
    system = _p("direction_system", earlier=BASIS_KINDS[1], later=BASIS_KINDS[2], unrelated=BASIS_KINDS[3])
    user = _p("direction_user", event=event, ask=ask, cause=cause, line=line, moves="、".join(_move(*w) for w in ways) or _p("move_page"),
              docs="".join("\n" + _p("basis_doc", path=k, name=n, doc=d) for k, n, d in docs))
    return system, user


# 推送端附的事件說明（摘自系統自己的事件目錄）：標題那一行，接著一個代碼一行「- 代碼（等級；欄位 …）：什麼時候寫」（程式認的寫法）
_MEANINGS = "【事件的意思】"
_MEANING = re.compile(r"- ([A-Z][A-Z0-9_]+)（(.*?)）：(.+)")


def meanings(push):
    """推來的時候附的事件說明（推來的內容裡【事件的意思】那一段，推送端摘自系統自己的事件目錄）→ {代碼: (代碼, 括號裡的等級與欄位, 說明)}：
    判根據在給看的行下面附上（_basis_check；框架討論紀錄第 4 節〈f8s 量完之後〉）。只認那一段裡「- 代碼（…）：…」的行，到第一行不是這種寫法為止；
    沒有那一段是空的（推送端只解釋它附的那幾行裡有的代碼）。"""
    lines = (push.get("facts") or "").split("\n")
    start = next((i for i, x in enumerate(lines) if x.startswith(_MEANINGS)), None)
    out = {}
    for x in lines[start + 1:] if start is not None else []:
        m = _MEANING.fullmatch(x.strip())
        if not m:
            break
        out[m.group(1)] = m.groups()
    return out


def _told_in(body, told):
    """一行裡出現的、推來的時候解釋過的代碼（told：meanings；整個字對上，照 told 的順序）：不管那一行是 log、事件表匯出的一列（逗號分開），
    還是程式加了說明的改動行——不靠哪一種寫法認代碼（框架討論紀錄第 4 節〈f8e 量完之後〉：事件表那一列以前認不出）。"""
    return [c for c in told if re.search(rf"(?<![A-Z0-9_]){re.escape(c)}(?![A-Z0-9_])", body)]


def _basis_lines(rows, late, told):
    """判根據那一題給看的行：推來之後才記的標【推來之後】；每一種代碼第一次出現的那一行下面，附推來的時候附的系統說明（told：meanings）。"""
    out, seen = [], set()
    for h, b in rows:
        out.append(_p("basis_late" if h in late else "basis_line", head=h, body=b))
        for code in _told_in(b, told):
            if code not in seen:
                seen.add(code)
                out.append(_p("basis_doc", path=code, name=told[code][1], doc=told[code][2]))
    return "\n".join(out)


def after_push(base, folder, push, heads):
    """引用的行（檔名:行號，可以帶路徑）→ (推來之後才記的, 跟推來的那一行同一次處理記的)：照紀錄的秒數（playbook.read_logs）比推來的那一行
    （trigger_ref、trigger_time）晚的算推來之後——原因一定先發生；其中同一次處理記的（同一個程式、地圖「同一次」的欄位值一樣，datamap.same_cycle：
    排程先記停車、晚幾毫秒才記計畫發布）算推來的那一刻，不算推來之後（框架討論紀錄第 4 節〈f8 量完之後〉）。沒有紀錄、紀錄裡找不到的行
    （快照、設定頁那種沒有秒數的）都不算推來之後。判根據用（_basis_check）。"""
    logs = playbook.read_logs(folder) if folder and os.path.isdir(folder) else []
    rows = {f"{r[1]}:{r[2]}": r for r in logs}

    def row(h):
        name, _, n = h.rpartition(":")
        return rows.get(f"{os.path.basename(name)}:{n}")
    t0 = playbook.trigger_time(push, logs) if logs else None
    first = rows.get(playbook.trigger_ref(push))
    post = {h for h in heads if t0 is not None and row(h) and row(h)[0] > t0}
    same = {h for h in post if datamap.same_cycle(base, first, row(h))}
    return post - same, same


def fmt_enum(fmt, field):
    """schema（可以是最外層 anyOf）裡 field 能寫的值。"""
    return {v for p in fmt.get("anyOf", [fmt]) for v in p["properties"][field].get("enum") or []}


# 判根據靠的是改動、判的 AI 沒有系統的說明或舊的值可以照：回覆寫明（(沒有說明, 看不出改之前的值) → 說法；給使用者看的）
_NOTE = {(True, False): "這是照名稱判的，系統沒寫說明", (False, True): "這是照現在的值判的，看不出改之前的值",
         (True, True): "這是照名稱與現在的值判的，系統沒寫說明、看不出改之前的值"}


class PushedMixin:
    def investigate(self, push, answer=None):
        """push：{"event": 推來的那一行, "ask": 要查的那一題（空的＝系統自己說得完、不用查）, "known": [已知的每一行], "facts": 其他附上的（文字）}。
        answer(要確認的事) → True／False：領域 session 停在確認關卡時問誰（CLI、Web 問使用者）；None＝一律不同意。
        → {"reply": 使用者看到的回覆, "answers": 查過的方向與每一項的回答那幾行（文字）, "job": 最後一個查到的方向的領域 session 的 job（都沒查到是
        最後用的那一個；沒有叫是 None）,
        "asked": [停下來問過的], "plan": 方向清單（只留猜測時是猜測）的存檔編號, "directions": [{n, question, where, job, found}]（只留猜測時一個猜測一筆：
        question 是猜什麼，另外有 expect、check、target、checked＝程式新查到幾筆（沒有查是 None）、already＝查到、但已經在已知裡的幾筆、
        verdict＝查證的判定（沒寫是 None）、basis＝判定成立時判根據的那一次（_basis_check 的結果；沒有是沒判））,
        "playbook": 對上的手冊（{titles, settled, steps}；沒有對上的是 None）, "known": 交給 AI 的已知（推來的加上手冊查到的、推來之前改了什麼、選的查查到的）,
        "picks": 選的查（{id, say, reason, found}）, "pick": 選完怎麼走（answer、own；選的查都試過或到上限是 None）, "pick_job": 選的存檔編號,
        "deeper": 往下一層（_deeper 的第一個值；沒有問是 None；往下一層判定成立時 job 是往下一層的那一個）,
        "recheck": 手冊查到原因時的核對（只留猜測打開時；沒有核對是 None）：{job, match, guess（對不上時它認為的原因，否則 None）, verdict, found＝查證成立（回覆的【核對手冊】放它，【原因】照手冊）}}。"""
        self.begin_turn()
        if not push.get("ask"):
            return {"reply": self._pushed_reply(push, []), "answers": "", "job": None, "asked": [], "plan": None, "directions": [],
                    "playbook": None, "known": push["known"], "picks": [], "pick": None, "pick_job": None, "deeper": None}
        book = playbook.run(push, self.current_cwd, self.base_path)
        if book:      # 手冊查到的照原文加進已知（程式查的事實），其他附上的拿掉重複的行
            push = dict(push, known=push["known"] + book["lines"], facts=book["facts"])
        # 推來之前改了什麼（框架討論紀錄第 4 節〈f4 量完之後〉）：從推來的那一行出發，照資料地圖的「影響」找管這種事件的節，推來那一刻之前的紀錄與
        # 設定頁現在的值，程式先查、放進已知（核對手冊、列猜測、查證都看得到）；附上的紀錄拿掉重複的行
        changed = datamap.changes(self.base_path, self.current_cwd, push, CHANGES_LINES)
        if changed:
            heads = {x.split("　")[0] for x in changed if "　" in x}
            push = dict(push, known=push["known"] + changed,
                        facts="\n".join(ln for ln in push["facts"].split("\n") if ln.split("　")[0] not in heads))
        looks = [o for o in (book or {}).get("options", []) if o["kind"] == "查（固定）"]
        chose = self._pick(push, book, looks) if looks else {"push": push, "tried": [], "choice": None, "job": None}
        push = chose["push"]
        answer_now = chose["choice"] == "answer" or (chose["choice"] != "own" and bool(book and book["settled"]))
        guess = PUSHED_GUESS and not answer_now        # 只留猜測：列猜測、一個一個查證
        causes = (book or {}).get("causes") or []
        # 手冊查到原因、只留猜測打開時：先核對已知的行跟手冊的說法對不對得上，對不上的原因當成一個猜測去查證（待辦 #76）
        recheck = self._book_check(push, causes) if PUSHED_GUESS and answer_now and causes else None
        again = recheck and recheck["guess"]
        free = PUSHED_FREE and not answer_now and not guess          # 自由查看：不想方向，照要查的那一題交辦一次
        atlas = datamap.render(self.base_path, self.current_cwd, push) if guess or again else ""     # 資料地圖：列猜測與查證都附上
        listing = self._guesses(push, atlas) if guess else None
        guesses = (listing or {}).get("guesses") or ([again] if again else [])
        plan = None if answer_now or free or guess else self._plan(push, [])
        listed = bool(plan and plan["direction"])      # 有想出方向：問題寫這一次查的方向、回覆列查過的方向；沒有就照要查的那一題交辦一次
        d = None if guesses else plan["direction"] if listed else {"question": push["ask"], "where": ""}
        advice_only = bool(causes) and not listed      # 手冊查到原因、照要查的那一題交辦：原因程式說，AI 只寫處理建議（推翻不了）

        def base(known, verify=False):
            text = _p("question", event=push["event"], ask=push["ask"], known="\n".join(known), facts=push["facts"])
            if causes:    # 查證猜測（含核對手冊另提的原因）與往下一層：只寫手冊說的，不說它就是這一次的原因（框架討論紀錄第 4 節〈f9 量完之後〉的乙1）
                text += "\n\n" + _p("playbook_other" if verify else "playbook_cause", cause="\n".join(f"〈{c['title']}〉{c['explain']}" for c in causes))
            if book and book["advice"]:
                text += "\n\n" + _p("playbook_advice", advice="\n".join(f"- {a}" for a in book["advice"]))
            return text
        # 回答的核對裡本來就有的字：推來的那一行、要查的、已知（程式給的事實，含手冊查到的）與手冊的建議；附上的紀錄不算，寫到要在引用的行裡
        allowed = "\n".join([push["event"], push["ask"]] + push["known"] + (book["advice"] if book else []) + [c["explain"] for c in causes])
        session = domain_session.DomainSession(self, self.domain_registry())
        job, asked, tried, trail, got, deeper_left = None, [], [], [], [], DEEPER_MAX
        seen = {os.path.basename(h.rsplit(":", 1)[0]) for h, _ in answers.given_lines(push["known"] + push["facts"].split("\n"))}   # 讀過的紀錄檔
        for n, g in enumerate(guesses, 1):
            # 程式能查的先查（推來的那一刻之前的紀錄、資源快照），查到的行加進這一次交辦的已知（可以直接引用、核對看那一行）
            looked = playbook.check(g["check"], g["target"], push, self.current_cwd, f"【程式查證】猜測 {n}（{g['check']} {g['target']}）",
                                    GUESS_CHECK_LINES, skip={h for h, _ in answers.given_lines(push["known"])})
            known = push["known"] + (looked["lines"] if looked else [])
            items = [_p("item_guess", ask=push["ask"], guess=g["guess"]), _p("item_advice")]
            job, answered = self._delegate(session, base(known, verify=True) + "\n\n" + _p("guess", n=n, guess=g["guess"], expect=g["expect"])
                                           + ("\n\n" + _p("guess_map", map=atlas) if atlas else ""),
                                           _p("guess_goal", guess=g["guess"]), items, answer, asked, attempt=n, known=known,
                                           allowed=allowed + ("\n" + "\n".join(looked["lines"]) if looked else ""),
                                           given=list(dict.fromkeys(known + push["facts"].split("\n"))), judge=[1])
            verdict = next((a.get("verdict") for a in (job or {}).get("answers") or [] if a.get("item") == 1), None)
            found = answered and verdict == GUESS_VERDICTS[0]          # 判定成立、而且回答過了核對
            tried.append(dict(g, n=n, question=g["guess"], where="", checked=looked and looked["found"], already=looked and looked["known"],
                              verdict=verdict, job=(job or {}).get("id"), found=found))
            # 判根據（框架討論紀錄第 4 節〈f6 量完之後〉）：只看第 1 項引用的那幾行——有一行寫著這個原因、或改動會讓這種事更容易發生才算成立
            if found:
                tried[-1]["basis"] = self._basis_check(push, g["guess"], session.cited_lines(job, item=1), changed)
                found = tried[-1]["found"] = tried[-1]["basis"]["ok"]
            if found:
                got.append(job)
                break
        verified = bool(again and got)      # 核對手冊：對不上的原因查證成立了沒有（後面照手冊只問建議的那一次有答也不算）
        if again and not verified:          # 查證沒有成立——照手冊，只問處理建議
            d = {"question": push["ask"], "where": ""}
        # 往下一層（資料地圖第 2 步）：查證成立、有地圖時問一次原因還是經過（核對手冊另提的原因也是；框架討論紀錄第 4 節〈f9 量完之後〉的乙1）
        deep, djob = (self._deeper(session, push, lambda k: base(k, verify=True), allowed, tried[-1], got[0], atlas, answer, asked, changed)
                      if got and guesses and atlas else (None, None))
        while d:
            n = len(tried) + 1
            items = [_p("item_advice")] if advice_only else [_p("item_ask", ask=d["question"]), _p("item_advice")]
            question = base(push["known"]) + ("\n\n" + _p("direction", n=n, question=d["question"], where=d["where"]) if listed else "")
            # 已知與附上的紀錄裡附 檔名:行號 的行：沒有用工具讀過也可以當出處（提示說已知可以直接引用），核對照樣看那一行；前面的方向引用過的行也是
            given = list(dict.fromkeys(push["known"] + push["facts"].split("\n") + [x for t in trail for x in t["lines"] + t["looked"]]))
            job, found = self._delegate(session, question, d["question"], items, answer, asked, previous=list(trail), previous_kind="direction",
                                        attempt=n, known=push["known"], allowed=allowed, given=given,
                                        budget={"steps": DIRECTIONS_MAX * DOMAIN_STEPS_MAX, "turns": DIRECTIONS_MAX * DOMAIN_TURNS_MAX} if free else None)
            tried.append({"n": n, "question": d["question"], "where": d["where"], "job": (job or {}).get("id"), "found": found})
            got += [job] if found else []
            seen |= session.read_files(job) if job else set()
            if not listed or n >= DIRECTIONS_MAX or (found and deeper_left <= 0):     # 往下一層問過了、又查到：停
                break
            deeper_left -= 1 if found else 0
            entry = dict(_trail(session, n, d["question"], job), looked=[])
            # 回答提到的對象自己的 log、還沒讀過的：程式讀推來那一刻之前的最後幾行放進經過（〈沒去看另一個對象自己的紀錄〉）
            said = " ".join(str(a.get("text") or "") for a in (job or {}).get("answers") or [])
            for fn, rows in playbook.own_logs(self.current_cwd, said, push, seen, OWN_LOG_LINES, OWN_LOGS_MAX):
                seen.add(fn)
                entry["looked"] += rows
            trail.append(entry)
            # 帶著前面所有方向的經過想下一個：沒查到的想一個不一樣的；查到的看它說到原因沒有（〈停在機制這一層〉），說到了就停、還沒說到往下一層
            plan = self._plan(push, trail, plan, deeper=found, unread=playbook.unread_files(self.current_cwd, seen, UNREAD_FILES_MAX))
            d = plan["direction"]
        rows = [f"【要查的】{push['ask']}"]
        if chose["tried"]:
            rows += ["【查過的建議】"] + [f"{t['id']} {t['say']}（{t['reason'] or '沒寫理由'}）——" + (f"查到 {t['found']} 行" if t["found"] else "沒有新的行")
                                         for t in chose["tried"]]
        # 原因一律照手冊寫；核對時 AI 另外提的原因查證成立，放在【核對手冊】、不換掉手冊的說法，程式也不寫「對不上」
        # （查證只看紀錄裡有沒有這件事，不看是不是原因、跟手冊是不是不一樣；框架討論紀錄第 2 節〈#76 量完之後（定案）〉的甲）
        if causes:
            rows += ["【原因】手冊查到的（程式照手冊寫的，AI 不改）："] + [x for c in causes for x in
                                                         [f"〈{c['title']}〉{c['explain']}"] + [f"- 這一次對上的：{a}" for a in c["advice"]]]
        if recheck:
            rows += ([("【核對手冊】這一次的紀錄另外查到的（核對時 AI 提出、程式查證成立；回答與出處在下面）：" if verified
                       else "【核對手冊】核對時 AI 另外提了一個原因，查證沒有成立（照手冊）："), _guess_row(tried[0])] if again
                     else ["【核對手冊】查到的行跟手冊的說法對得上"])
        if listed:
            rows += ["【查過的方向】"] + [f"{t['n']}. {t['question']}（查：{t['where']}）——{'查到' if t['found'] else '查不到'}" for t in tried]
        if guesses and not recheck:
            rows += ["【查過的猜測】"] + [_guess_row(t) for t in tried]
        if deep:
            rows += ["【往下一層】"] + deep["rows"]
        handover = bool(guesses and not got and not recheck)    # 猜測都沒有查證成立：交給值班的人
        if len(got) > 1:          # 查到的每一個方向的回答都放（往下一層的在後面）
            for t, j in zip([t for t in tried if t["found"]], got):
                rows += [f"【第 {t['n']} 個方向的回答】"] + session.answer_lines(j)
        elif not handover:        # 查到一個放那一個；都沒查到放最後一個（交給值班的人時不印沒成立的回答與建議；框架討論紀錄第 4 節〈f9 量完之後〉的戊1）
            rows += session.answer_lines((got or [job])[-1]) if (got or [job])[-1] else []
        if deep and deep["found"]:
            rows += ["【往下一層的回答】"] + session.answer_lines(djob)
        if handover:              # 每一個猜測如果是真的應該看得到什麼
            rows += ["【請值班的人確認】查過的猜測都沒有查證成立，請到現場或系統上看："] + [f"- {t['guess']}（如果是真的，應該看得到：{t['expect']}）"
                                                                            for t in tried]
        job = djob if deep and deep["found"] else (got or [job])[-1]
        return {"reply": self._pushed_reply(push, rows), "answers": "\n".join(rows), "job": job, "asked": asked,
                "plan": listing["job"] if listing else plan and plan["job"],
                "directions": tried, "playbook": book and {"titles": book["titles"], "settled": book["settled"], "steps": book["steps"]},
                "known": push["known"], "picks": chose["tried"], "pick": chose["choice"], "pick_job": chose["job"], "deeper": deep,
                "recheck": recheck and {"job": recheck["job"], "match": recheck["match"], "guess": again or None,
                                        "verdict": tried[0]["verdict"] if again else None, "found": verified}}

    @staticmethod
    def _delegate(session, question, goal, items, answer, asked, **kw):
        """交辦一次給領域 session（kw 照 DomainSession.start）；停在確認關卡時照 answer 問（問過的記進 asked）→ (job, 第一項查到了沒有)。"""
        job = session.start(question, goal, items, **kw)
        while job and job["status"] == "need_user":
            what = job["need_user"].get("question") or job["need_user"].get("command") or ""
            asked.append(what)
            job = session.resume(job["id"], approve=bool(answer and answer(what)))
        return job, any(it == items[0] for it, _ in domain_session.answered_items(job or {}))

    def _guesses(self, push, atlas):
        """乾淨的 session（只有 system 與推的內容）一次列最多 GUESSES_MAX 個猜測（只留猜測、程式查證）：猜什麼、如果是真的應該看得到什麼、要程式先查的字
        與它是哪一種（playbook.CHECKS；不查寫 NO_CHECK、字空的）；不寫去哪查。atlas：給模型看的資料地圖（datamap.render；沒有地圖是空的）→ {job, guesses: [{guess, expect, check,
        target}]}（拿掉空的、重複的；列不出來或呼叫失敗是空的）。存在 logs/plan_jobs/<編號>/（job.json：kind=guess、guesses、error；calls.jsonl）。"""
        store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
        jid = store.new_id()
        system = _p("guess_system", max=GUESSES_MAX)
        user = _p("guess_user", event=push["event"], ask=push["ask"], known="\n".join(push["known"]), facts=push["facts"],
                  map=_p("guess_map", map=atlas) if atlas else "")
        t0, raw, err = time.time(), "", None
        try:
            res = self._timed_chat("guess", perf={"job": jid}, model=self.model,
                                   messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   format=guesses_schema(GUESSES_MAX, playbook.CHECKS, playbook.NO_CHECK),
                                   options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("回覆不是 JSON 物件")
        except Exception as e:   # noqa: BLE001  列不出猜測：照要查的那一題交辦一次（不擋）
            data, err = {}, f"{type(e).__name__}: {e}"
        guesses = []
        for x in data.get("guesses") or []:
            g = {k: " ".join(str(x.get(k) or "").split()) for k in ("guess", "expect", "check", "target")} if isinstance(x, dict) else {}
            if g.get("guess") and g["guess"] not in {y["guess"] for y in guesses}:
                guesses.append(g)
        guesses = guesses[:GUESSES_MAX]
        store.append(jid, "calls.jsonl", {"role": "guess", "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                          "ms": round((time.time() - t0) * 1000)})
        store.save({"id": jid, "kind": "guess", "ask": push["ask"], "guesses": guesses, "error": err})
        return {"job": jid, "guesses": guesses}

    def _book_check(self, push, causes):
        """手冊查到原因時的核對（只留猜測打開時；待辦 #76，框架討論紀錄第 4 節〈手冊說錯原因〉）：乾淨的 session 看手冊寫的原因（那一節的說明與這一次
        對上的做法）、已知（推來的與照手冊查到的行）與附上的紀錄，判斷對不對得上；對不上時寫它認為的原因（跟列猜測同一種寫法）→ {job, match（BOOK_MATCH
        之一）, guess：{guess, expect, check, target}，對得上是 None}。呼叫失敗、回覆不是 JSON、說對不上卻沒寫原因的都當成對得上（照手冊，不擋）。
        存在 logs/plan_jobs/<編號>/（job.json：kind=book_check、match、guess、error；calls.jsonl）。"""
        store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
        jid = store.new_id()
        system = _p("book_check_system", ok=BOOK_MATCH[0], other=BOOK_MATCH[1], none=playbook.NO_CHECK)
        cause = "\n".join(x for c in causes for x in [f"〈{c['title']}〉{c['explain']}"] + [f"- 這一次對上的：{a}" for a in c["advice"]])
        user = _p("book_check_user", event=push["event"], ask=push["ask"], cause=cause, known="\n".join(push["known"]), facts=push["facts"])
        t0, raw, err = time.time(), "", None
        try:
            res = self._timed_chat("book_check", perf={"job": jid}, model=self.model,
                                   messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   format=book_check_schema(BOOK_MATCH, playbook.CHECKS, playbook.NO_CHECK),
                                   options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("回覆不是 JSON 物件")
        except Exception as e:   # noqa: BLE001  核對不了：照手冊（不擋）
            data, err = {}, f"{type(e).__name__}: {e}"
        g = {k: " ".join(str(data.get(k) or "").split()) for k in ("guess", "expect", "check", "target")}
        g = g if data.get("match") == BOOK_MATCH[1] and g["guess"] else None
        store.append(jid, "calls.jsonl", {"role": "book_check", "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                          "ms": round((time.time() - t0) * 1000)})
        out = {"job": jid, "match": BOOK_MATCH[1] if g else BOOK_MATCH[0], "guess": g}
        store.save({"id": jid, "kind": "book_check", "ask": push["ask"], "match": out["match"], "guess": g, "error": err})
        return out

    def _judge(self, role, jid, store, system, user, fmt, field):
        """判根據的一次（乾淨的 session）→ 回覆的 JSON（field 不在選項裡、不是 JSON、呼叫失敗是 None）；prompt 與原文記進 calls.jsonl。"""
        started, raw, err, data = time.time(), "", None, None
        try:
            res = self._timed_chat(role, perf={"job": jid}, model=self.model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   format=fmt, options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get(field) not in fmt_enum(fmt, field):
                raise ValueError(f"回覆不是 JSON 物件或 {field} 不在選項裡")
        except Exception as e:   # noqa: BLE001  判不了：交回 None，照查證的判定（不擋）
            data, err = None, f"{type(e).__name__}: {e}"
        store.append(jid, "calls.jsonl", {"role": role, "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                          "ms": round((time.time() - started) * 1000)})
        return data

    def _basis_check(self, push, cause, lines, changed):
        """判根據（框架討論紀錄第 4 節〈f6 量完之後〉；取代 f5 之後的判改動；〈f7 量完之後〉加了時間與改動的問法）：查證說成立之後，乾淨的 session 只看
        查證第 1 項引用的那幾行（lines：DomainSession.cited_lines 的寫法；程式從紀錄取的原文，推來的那一行不給——playbook.trigger_ref），猜測只讓它知道在講什麼、
        查證的說法不給。
        - 改動：推來之前改了什麼的行（changed，datamap.changes）每一筆單獨問一次（小實驗驗過的問法：併進同一題時 26b 理由寫對、選項選反）——程式算的改的方向
          （datamap.moves：變大、變小、打開、關掉；看不出改之前的寫明）與系統設定頁自己寫的那個參數的說明（datamap.explain；改動那一行是事件、推來的時候附了
          那一種事件的說明的也給，meanings），問改了之後推來的那一種事會比較早或比較常、比較晚或比較少、還是沒有關係（direction_messages；
          schemas.direction_schema）；有一筆比較早或比較常就算，不再問下去。
        - 紀錄的行：沒有改動算數時再問一次有沒有一行寫著這個原因（schemas.basis_check_schema：先寫靠的是哪一行、怎麼想，再寫有一行寫著或只是對得上）。
          推來之後才記的行（after_push：照紀錄的秒數；跟推來的那一行同一次處理記的算推來的那一刻）標【推來之後】、照樣給看，可是選不到——原因一定先發生。
          每一種代碼第一次出現的那一行下面附推來的時候附的系統說明（meanings：欄位與值的意思照系統寫的讀，不照名稱猜；框架討論紀錄第 4 節〈f8s 量完之後〉）。
        cause：說是原因的（猜測；往下一層是 basis_deeper）。
        → {job, basis（BASIS_KINDS 之一：算的那一種，不算時是擋下的那一種；判不了是 None）, line, reason, ok（有一行寫著、比較早或比較常才算）,
        why（不算時回覆寫的原因；算的是空的）, note（靠的是改動、系統沒寫說明或看不出改之前的值時：判的 AI 照名稱或現在的值判的，回覆寫明）}。
        除了推來的那一行沒有引用到行、或引用的都在推來之後時不叫（不算）；呼叫失敗、回覆不是 JSON 的不擋（照查證的判定）。
        存在 logs/plan_jobs/<編號>/（job.json：kind=basis_check，directions 是每一筆改動判的，same 是推來之後記、但同一次處理的行；calls.jsonl）。"""
        event, moved = playbook.trigger_ref(push), {h for h, _ in answers.given_lines(changed)}
        cited = answers.given_lines(lines)
        rows = [(h, b) for h, b in cited if h != event]
        late, same = after_push(self.base_path, self.current_cwd, push, [h for h, _ in rows])
        plain = [h for h, _ in rows if h not in moved and h not in late]
        changes = [h for h, _ in rows if h in moved and h not in late]
        if not plain and not changes:
            why = "引用的行都在推來之後（原因一定先發生）" if rows else "引用的行只有推來的那一行" if cited else "沒有引用到讀得到的行"
            return {"job": None, "basis": BASIS_KINDS[4], "line": "", "reason": "", "ok": False, "why": why, "note": ""}
        store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
        jid = store.new_id()
        body, told = dict(rows), meanings(push)
        docs = datamap.explain(self.base_path, self.current_cwd, [(h, body[h]) for h in changes]) if changes else {}
        # 改動那一行是事件、推來的時候附了它的說明：跟設定頁的說明一起給（也算系統寫了說明）
        docs = {h: (docs.get(h) or []) + [told[c] for c in _told_in(body[h], told)] for h in changes}
        unknown = set()
        dirs, failed = {}, False
        for h in changes:                       # 改動：一筆一筆單獨問方向
            ways = datamap.moves(body[h])
            if not ways or any(w[3] == "unknown" for w in ways):
                unknown.add(h)                  # 看不出改之前的值（設定頁那一行、第一次存檔）
            system, user = direction_messages(push["event"], push["ask"], cause, f"{h}　{body[h]}", ways, docs.get(h) or [])
            data = self._judge("basis_direction", jid, store, system, user, direction_schema(BASIS_KINDS[1:4]), "answer")
            failed = failed or data is None
            dirs[h] = (data or {}).get("answer"), " ".join(str((data or {}).get("reason") or "").split())
            if dirs[h][0] == BASIS_KINDS[1]:
                break
        earlier = next((h for h, (a, _) in dirs.items() if a == BASIS_KINDS[1]), None)
        main = {}
        if earlier is None and plain:           # 沒有改動算數：紀錄的行有沒有一行寫著
            system = _p("basis_check_system", written=BASIS_KINDS[0], fits=BASIS_KINDS[4])
            user = _p("basis_check_user", event=push["event"], ask=push["ask"], cause=cause,
                      lines=_basis_lines([(h, b) for h, b in rows if h not in moved], late, told))
            main = self._judge("basis_check", jid, store, system, user, basis_check_schema(BASIS_KINDS, plain), "basis")
            failed = failed or main is None
            main = main or {}
        written = main.get("basis") == BASIS_KINDS[0] and str(main.get("line") or "") in plain
        later = next((h for h, (a, _) in dirs.items() if a == BASIS_KINDS[2]), None)
        unrelated = next((h for h, (a, _) in dirs.items() if a == BASIS_KINDS[3]), None)
        hit = earlier or later or unrelated
        # 靠的是改動、系統沒寫說明或看不出改之前的值：判的 AI 照名稱或現在的值判的，回覆寫明（值班的人要自己確認）
        note = _NOTE[(not docs.get(hit), hit in unknown)] if hit and (not docs.get(hit) or hit in unknown) else ""
        if earlier or written:
            ok, basis = True, BASIS_KINDS[1] if earlier else BASIS_KINDS[0]
            line, reason = (earlier, dirs[earlier][1]) if earlier else (str(main.get("line")), " ".join(str(main.get("reason") or "").split()))
            why, note = "", note if earlier else ""
        elif failed:                            # 判不了：照查證的判定（不擋）
            ok, basis, line, reason, why, note = True, None, "", "", "", ""
        else:
            ok = False
            tail = lambda h: f"{dirs[h][1] or '沒寫理由'}" + (f"；{note}" if note else "")       # noqa: E731
            if later or unrelated:
                line, reason = hit, dirs[hit][1]
                basis = BASIS_KINDS[2] if later else BASIS_KINDS[3]
                why = (f"它靠的改動（{hit}）改了之後，這種事反而比較晚或比較少發生（{tail(hit)}）" if later
                       else f"它靠的改動（{hit}）跟這種事沒有關係（{tail(hit)}）")
            else:
                line, reason = str(main.get("line") or ""), " ".join(str(main.get("reason") or "").split())
                basis = main.get("basis")
                why = (f"引用的行沒有一行寫著它，只是對得上（{reason or '沒寫理由'}）" if basis == BASIS_KINDS[4]
                       else f"判的 AI 說靠的那一行（{line or '沒寫'}）不在推來之前的引用行裡")
        out = {"job": jid, "basis": basis, "line": line, "reason": reason, "ok": ok, "why": why, "note": note}
        store.save({"id": jid, "kind": "basis_check", "ask": push["ask"], "cause": cause, "lines": [f"{h}　{b}" for h, b in rows], "changes": changes,
                    "late": sorted(late), "same": sorted(same), "directions": {h: list(v) for h, v in dirs.items()}, **{k: v for k, v in out.items() if k != "job"}})
        return out

    def _deeper(self, session, push, base, allowed, t, job, atlas, answer, asked, changed):
        """資料地圖第 2 步：往下一層（框架討論紀錄第 2 節〈資料地圖第 2 步與地圖定稿（定案）〉）——查證成立的猜測 t（回答在 job）：程式照地圖的關係列下一站
        （datamap.stops：回答引用的行提到的對象、地圖連到的地方，只列查得到新行的），乾淨的 session 問一次「原因還是經過」（pick：answer＝這就是原因、
        下一站的編號、own＝自己找）；選了下一站或自己找，下一站查到的行加進已知、再交辦一次（回報照樣寫判定），判定成立、回答過了核對、根據也算
        （_basis_check，說是原因的寫成 basis_deeper；changed：推來之前改了什麼的行）才用它；一件事最多一次。
        → ({stops: [{id, say, found}], pick, reason, job（往下一層交辦的編號，沒交辦是 None）, verdict, found, basis（判根據的那一次，沒判是 None）,
        rows（回覆【往下一層】那幾行）, ask_job}, 往下一層的 job）。問的那一次存在 logs/plan_jobs/<編號>/（kind=deeper；calls.jsonl 是 prompt 與原文）。"""
        cited = session.cited_lines(job)
        given = list(dict.fromkeys(push["known"] + push["facts"].split("\n") + cited))
        stops = datamap.stops(self.base_path, self.current_cwd, push, cited, {h for h, _ in answers.given_lines(given)}, OWN_LOG_LINES, PICKS_MAX)
        said = " ".join(" ".join(str(a.get("text") or "").split()) for a in job.get("answers") or [] if a.get("item") == 1)
        store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
        jid = store.new_id()
        system = _p("deeper_system")
        user = _p("deeper_user", event=push["event"], ask=push["ask"], known="\n".join(push["known"]), guess=t["guess"], answer=said,
                  cited="\n".join(cited) or "（沒有）",
                  stops="\n".join(f"- {s['id']}：{s['say']}：\n" + "\n".join(f"  {x}" for x in s["lines"][1:]) for s in stops) or "（沒有）")
        t0, raw, err, pick, reason = time.time(), "", None, "answer", ""
        try:
            res = self._timed_chat("deeper", perf={"job": jid}, model=self.model,
                                   messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   format=pick_schema([s["id"] for s in stops]), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("回覆不是 JSON 物件")
            pick, reason = str(data.get("pick") or "answer"), " ".join(str(data.get("reason") or "").split())
        except Exception as e:   # noqa: BLE001  問不出來：當成這就是原因，照查證成立的回答（不擋）
            err = f"{type(e).__name__}: {e}"
        store.append(jid, "calls.jsonl", {"role": "deeper", "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                          "ms": round((time.time() - t0) * 1000)})
        stop = next((s for s in stops if s["id"] == pick), None)
        out = {"stops": [{k: s[k] for k in ("id", "say", "found")} for s in stops], "pick": pick, "reason": reason, "job": None, "verdict": None,
               "found": False, "basis": None, "ask_job": jid}
        head = f"問「{t['guess']}」是原因還是經過（下一站：" + ("；".join(f"{s['id']} {s['say']}，{s['found']} 行" for s in stops) or "沒有") + "）——"
        why = f"（{reason or '沒寫理由'}）"
        djob = None
        if stop is None and pick != "own":
            out["rows"] = [head + "這就是原因" + why]
        else:
            known = push["known"] + (stop["lines"] if stop else [])
            where = _p("deeper_stop", say=stop["say"]) if stop else _p("deeper_own")
            items = [_p("item_deeper", ask=push["ask"], guess=t["guess"]), _p("item_advice")]
            djob, answered = self._delegate(session, base(known) + "\n\n" + _p("deeper", guess=t["guess"], answer=said, where=where) + "\n\n"
                                            + _p("guess_map", map=atlas), _p("deeper_goal", guess=t["guess"]), items, answer, asked,
                                            attempt=t["n"] + 1, known=known, allowed=allowed + ("\n" + "\n".join(stop["lines"]) if stop else ""),
                                            given=list(dict.fromkeys(known + push["facts"].split("\n") + cited)), judge=[1])
            verdict = next((a.get("verdict") for a in (djob or {}).get("answers") or [] if a.get("item") == 1), None)
            found = answered and verdict == GUESS_VERDICTS[0]
            basis = self._basis_check(push, _p("basis_deeper", guess=t["guess"]), session.cited_lines(djob, item=1), changed) if found else None
            found = found and basis["ok"]
            out.update(job=(djob or {}).get("id"), verdict=verdict, found=found, basis=basis)
            told = ((f"{verdict}（靠的改動 {basis['line']}：{basis['note']}，請確認）" if basis and basis["note"] else verdict)
                    if found or verdict != GUESS_VERDICTS[0] else f"{verdict}，但{basis['why']}（不算成立）" if basis
                    else f"{verdict}，但回答沒通過核對") if verdict else "沒有判定"
            out["rows"] = [head + (f"選了 {stop['id']} {stop['say']}" if stop else "自己找") + why + f"；往下查的判定：{told}"
                           + ("" if found else "——照查證成立的回答")]
        store.save({"id": jid, "kind": "deeper", "ask": push["ask"], "guess": t["guess"], **{k: v for k, v in out.items() if k != "rows"}})
        return out, djob

    def _pick(self, push, book, looks):
        """手冊有「查（固定）」的建議：每次選之前程式先照每個還沒查的試查（playbook.look，跳過已經在已知裡的行），只給有新行的（寫明幾行）；
        AI 一次選一個（pick：給的編號、answer、own），選了的那幾行加進已知，最多 PICKS_MAX 次；都沒有新行就不叫（第 2 步的小修正：查不到新東西的選項
        讓 AI 白選一次）→ {push（已知多了查到的行）, tried: [{id, say, reason, found}], choice: answer、own 或 None（沒有可以給的、到上限）, job}。
        選不出來（不是 JSON、呼叫失敗）當成 answer，照現在的路走。存在 logs/plan_jobs/<編號>/（kind=pick；calls.jsonl 每次選的 prompt 與原文；一次都沒叫不存）。"""
        store, jid = None, None
        system = _p("pick_system")
        left, tried, choice = list(looks), [], None
        while len(tried) < PICKS_MAX:
            have = {k.split("　")[0] for k in push["known"] if "　" in k}
            offer = [(o, g) for o, g in ((o, playbook.look(o, push, self.current_cwd, skip=have)) for o in left) if g["found"]]
            if not offer:
                break
            if store is None:
                store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
                jid = store.new_id()
            user = _p("pick_user", event=push["event"], ask=push["ask"], known="\n".join(push["known"]),
                      advice="\n".join(f"- {a}" for a in book["advice"]) or "（沒有）",
                      tried="\n".join(f"- {t['id']} {t['say']}——查到 {t['found']} 行（加進已知了）" for t in tried) or "（還沒有）",
                      options="\n".join(f"- {o['id']}：{o['say']}（有 {g['found']} 行新的）" for o, g in offer))
            t0, raw, err, pick, reason = time.time(), "", None, "answer", ""
            try:
                res = self._timed_chat("pick", perf={"job": jid}, model=self.model,
                                       messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                       format=pick_schema([o["id"] for o, _ in offer]), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
                raw = (res["message"]["content"] or "").strip()
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("回覆不是 JSON 物件")
                pick, reason = str(data.get("pick") or "answer"), " ".join(str(data.get("reason") or "").split())
            except Exception as e:   # noqa: BLE001  選不出來：當成可以回答了，照現在的路（不擋）
                err = f"{type(e).__name__}: {e}"
            store.append(jid, "calls.jsonl", {"role": "pick", "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                              "ms": round((time.time() - t0) * 1000)})
            hit = next(((o, g) for o, g in offer if o["id"] == pick), None)
            if hit is None:
                choice = pick if pick in ("answer", "own") else "answer"
                break
            opt, got = hit
            push = dict(push, known=push["known"] + got["lines"])
            tried.append({"id": opt["id"], "say": opt["say"], "reason": reason, "found": got["found"]})
            left.remove(opt)
        if store is not None:
            store.save({"id": jid, "kind": "pick", "ask": push["ask"], "tried": tried, "choice": choice})
        return {"push": push, "tried": tried, "choice": choice, "job": jid}

    def _plan(self, push, trail, plan=None, deeper=False, unread=()):
        """乾淨的 session（只有 system 與推的內容）想一個要查的方向；trail：前面查過的方向的經過（_trail），有的話附上、請它想一個不一樣的
        （框架討論紀錄第 4 節〈想方向的 AI 也帶著經過〉）；deeper：最後一個方向查到了——請它看那個回答說到原因沒有，說到了讓 directions 空的（停）、
        還沒說到就想一個往下一層的方向（〈停在機制這一層〉）；unread：[(檔名, 行數)] 還沒有方向讀過的紀錄檔，列給它參考（〈沒去看另一個對象自己的紀錄〉）→ plan：{job, direction: {question, where} 或 None, directions: [到目前交辦的方向], rounds}。
        想不到或說到原因（directions 空的）、呼叫失敗、問題跟查過的方向一模一樣（程式擋）時 direction 是 None。同一件事的每一次想方向存在同一個
        logs/plan_jobs/<編號>/（job.json：directions、rounds＝每一次想的與停的原因；calls.jsonl：每一次的 prompt 與原文）。"""
        store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
        plan = plan or {"job": store.new_id(), "direction": None, "directions": [], "rounds": []}
        system = _p("plan_system")
        tried = _p("plan_deeper" if deeper else "plan_tried", count=len(trail), directions=domain_session.direction_rows(trail)) if trail else ""
        if unread:
            tried += _p("plan_unread", files="\n".join(f"- {fn}（{k} 行）" for fn, k in unread))
        user = _p("plan_user", event=push["event"], ask=push["ask"], known="\n".join(push["known"]), facts=push["facts"], tried=tried)
        t0, raw, err = time.time(), "", None
        try:
            res = self._timed_chat("plan", perf={"job": plan["job"]}, model=self.model,
                                   messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   format=directions_schema(1), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("回覆不是 JSON 物件")
        except Exception as e:   # noqa: BLE001  想不出方向：第一次照要查的那一題交辦、之後不再換（不擋）
            data, err = {}, f"{type(e).__name__}: {e}"
        rows = [x for x in data.get("directions") or [] if isinstance(x, dict) and " ".join(str(x.get("question") or "").split())]
        d = {"question": " ".join(str(rows[0]["question"]).split()), "where": " ".join(str(rows[0].get("where") or "").split())} if rows else None
        why = ("呼叫失敗" if err else ("說到原因" if deeper else "想不到") if d is None
               else "一模一樣" if d["question"] in {t["question"] for t in trail} else None)
        store.append(plan["job"], "calls.jsonl", {"role": "plan", "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                                  "ms": round((time.time() - t0) * 1000)})
        plan = dict(plan, direction=None if why else d, directions=plan["directions"] + ([] if why else [d]),
                    rounds=plan["rounds"] + [{"direction": d, "why": why, "error": err}])
        store.save({"id": plan["job"], "kind": "plan", "ask": push["ask"], "directions": plan["directions"], "rounds": plan["rounds"]})
        return plan

    @staticmethod
    def _pushed_reply(push, rows):
        """使用者看到的回覆：推來的那一行、已知（照原文、程式放的，模型改不掉也丟不掉）、要查的那一題、查過的方向與每一項的回答。"""
        return "\n".join([f"【系統推來的事件】{push['event']}", "【已知】系統自己的紀錄（程式整理）："]
                         + [f"- {k}" for k in push["known"]] + rows)
