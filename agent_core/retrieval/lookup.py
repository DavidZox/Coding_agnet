"""先查（檢索；從 gate.py 拆出來的：框架討論紀錄〈系統框架〉）：AI 看到人說的這一句之前，程式先查的那幾樣——都是程式，不叫 AI；
查到的給第一關（gate.py）挑、交辦時一起交給領域 session。
- 先查再挑（_gate_look；框架討論紀錄〈先查〉）：AI 看到這一句之前，程式先查這一句裡的名字在啟用的領域現在的名單上是什麼（_gate_roster、roster.py；關掉的不查）。先前的東西裡
  沒有的，另外一則接在人說的那一句後面，一個名字一行，只說那是什麼、不寫它的狀態（那是答案，要去查）——原話一字不改、排在前面。沒有名字、名單上沒有、先前的
  東西裡已經有的，什麼都不寫（AI 看到的字跟沒查一樣）。等滿了還讀不到的，接下來幾秒的話不再等。
  關掉的領域也照查（domain_registry 的 all；使用者第七十六次）：AI 看到的跟全部打開時一字不差，有沒有啟用由第一關的程式擋（gate.py）。
  名字是一個領域的、這一句又說到另一個領域管的東西（各領域 SKILLS.md「管的東西：」那一行；_gate_sides、框架討論紀錄〈再確認〉），多一行寫那是哪裡管的——兩邊各是什麼
  AI 都看得到，照舊從同一張清單挑（格式不變、不多叫）；只挑了另一個領域的，答案下面由程式多一個「看 <名字> 現在怎樣」（_gate_side）。
- 先前的東西（map_sources）：對話知識拓樸每一個來源現在的每一行——這段對話（dialog_lines）、檢索清單、
  背景的追蹤與通知（background_now）、在等的對嗎；AI 說過的話是查來的、會變的，記著是幾點查的（told_add、_told_of、_told_cited；〈時效〉）。
- 名字（names、absent、lost、inside）：程式核對用的名字，與在哪裡找得到。
給模型的字在 prompts/harness/gate.md（跟第一關同一份）。
"""
import os
import re
import time

from ..execution import composite
from . import roster, walker
from ..domain_session import handbook
from ..common import prompt_files
from ..common.config import (BACKGROUND_NOTICE_HEADS, GATE_DIALOG_LINES, GATE_LINE_CHARS, GATE_RECENT_RESULTS, ROSTER_RETRY_SEC, ROSTER_WAIT_SEC,
                             TOLD_KEEP)
from ..common.protocol import no_answer, parse_agent_reply
from skills_system.scripts import _results_common

_TOKEN = re.compile(r"[A-Za-z0-9_./\-]+")
_FILE = re.compile(r"/|\.[A-Za-z]\w{0,4}$")


def _g(key, /, **fields):
    return prompt_files.load("harness/gate.md", key, **fields)


def _clip(text):
    text = " ".join((text or "").split())
    return text if len(text) <= GATE_LINE_CHARS else text[:GATE_LINE_CHARS - 1] + "…"


def _clock(at):
    return time.strftime("%H:%M", time.localtime(at))


def answered(parsed):
    """AI 說過的那一則（parse_agent_reply）給人看的字：reply，後面接每一項的回答（依領域的報告回答時，內容常只寫在 answers；reply 已經寫了的不重複、不帶出處）。"""
    out = [parsed["reply"]]
    for a in parsed["answers"]:
        text = no_answer(a["text"]) if a["status"] == "not_found" else a["text"]
        out += [text] if text and text not in out[0] else []
    return " ".join(out)


def names(text):
    """名字（程式核對用）：有英文字母、又有數字或底線或斜線的詞（例：amr_07、p0、/scan、config/camera.yaml）——純英文的普通字、沒有字母的
    （數字、日期）、數字接著時間的單位（10min、5s：那是多久，roster.quantity；待辦 #197）與中文不算（中文的名字不核對：設計筆記的限制）。照出現的順序、不重複；詞尾的句點、連字號與斜線不算。"""
    out = []
    for tok in _TOKEN.findall(text or ""):
        tok = tok.strip(".-").rstrip("/")
        if re.search(r"[A-Za-z]", tok) and re.search(r"[0-9_/]", tok) and not roster.quantity(tok) and tok not in out:
            out.append(tok)
    return out


def absent(words, text):
    """words 裡、text 沒有的（不分大小寫、不管空白）。"""
    flat = "".join((text or "").split()).casefold()
    return [n for n in words if "".join(n.split()).casefold() not in flat]


def lost(src, text):
    """src 裡的名字、text 裡沒有的（absent）：goal 掉了人說的名字或編了名字、先前的東西沒有人問的名字、照的那幾行沒有人問的名字。"""
    return absent(names(src), text)


def inside(missing, bodies):
    """抽屜那幾行沒有的名字（missing）在存過的結果的內容裡找（bodies：[(#編號, 內文)]，照檢索清單的順序新 → 舊；比對跟 lost 一樣不分大小寫、不管空白）
    → ({名字: 內文有它的最新一筆的編號}, [哪一筆都沒有的名字])。存過的結果在抽屜裡一筆只有存檔時寫的一句，名字常在那一筆的內容裡
    （例：「那 amr_07 的座標」——讀過整個車隊的那一筆裡才有 amr_07；〈role〉拆乾淨的第 6 項）。"""
    flat = [(rid, "".join((body or "").split()).casefold()) for rid, body in bodies]
    found, left = {}, []
    for n in missing:
        hits = [rid for rid, text in flat if "".join(n.split()).casefold() in text]
        if hits:
            found[n] = hits[0]
        else:
            left.append(n)
    return found, left


def background_parts(lines):
    """背景的那幾行（agent_core/background/track.py 的 status_lines）→ (在追的, 通知)，每一行 {text}：「- 」開頭的一行是一件，底下縮排的（在等的提醒）
    跟著那一件、前面標 └；開頭是 BACKGROUND_NOTICE_HEADS 的那幾件算通知。"""
    track, notes, cur = [], [], None
    for ln in lines:
        if ln.startswith("- "):
            cur = notes if ln[2:].split("：", 1)[0] in BACKGROUND_NOTICE_HEADS else track
            cur.append({"text": ln[2:]})
        elif cur is not None and ln.strip().startswith("- "):
            cur.append({"text": "└ " + ln.strip()[2:]})
    return track, notes


class LookupMixin:
    """AI 看到這一句之前程式先查的（SkillAgent 的一部分；第一關 GateMixin 用）：各領域的名單（_gate_roster）、先前的東西（map_sources）、
    背景現況（background_now）、AI 說過的話是幾點查的（told_add）。"""

    roster_reader = None        # (讀法) → (讀事件的, 讀網頁的)：評測與測試換成假的；沒有的照讀法檔連真的（roster.reader）
    roster_run = None           # (腳本, 參數) → 輸出：名單是一個現成的唯讀技能時跑它；評測與測試換成假的，沒有的真的跑（roster.runner）

    def map_sources(self):
        """對話知識拓樸的每一個來源現在的每一行（convmap.SOURCES）→ {來源: [{text, rid（存過的結果才有）}]}。"""
        rows = self._tool_use_index_rows(kind="tool", limit=GATE_RECENT_RESULTS)
        confirm = self.pending_confirm() if self.pending_confirm else None
        track, notes = self.background_now() or ([], [])
        return {"這段對話": self.dialog_lines(),
                "檢索清單": [{"text": _clip(_g("state_result", rid=rid, ts=ts, hint=hint)), "rid": rid} for rid, ts, hint in rows],
                "背景的追蹤": [{**r, "live": True} for r in track], "背景的通知": notes,        # 通知是幾點發生過的事，不會變；在追的每秒更新
                "在等的對嗎": [{"text": confirm["text"]}] if confirm else []}

    def dialog_lines(self):
        """這段對話最近說過的話（人說的、AI 回的；一句一行 {text, ai, told}，舊的在前，最多 GATE_DIALOG_LINES 句，太長的截掉後面）：對話知識拓樸〈這段對話〉。"""
        dialog = []
        for m in self.messages:
            if m["role"] == "user":
                said = self._user_text_of(m)
                if said:
                    dialog.append({"text": _clip(f"人：{said}")})
            elif m["role"] == "assistant":
                parsed = parse_agent_reply(m["content"])
                if parsed["valid"] and parsed["reply"]:
                    told = self._told.get(parsed["reply"])  # 查來的、會變的：寫明是幾點查的（〈時效〉）
                    head = f"AI（{_clock(told['at'])} 查的，會變）" if told else "AI"
                    dialog.append({"text": _clip(f"{head}：{answered(parsed)}"), "ai": True, "told": told})
        return dialog[-GATE_DIALOG_LINES:]

    def background_now(self):
        """網頁背景現在的 (在追的, 通知)，每一行 {text}（background_parts）；沒有登記背景（CLI）是 None。主 session 的〈在追的〉〈通知〉（map_sources）
        與領域 session 的動態區（prompt._background_block）用同一份。"""
        fn = getattr(self, "background_status", None)
        return background_parts(list(fn())) if fn else None

    def _gate_look(self, job, current, said):
        """先查再挑（框架討論紀錄〈先查〉）：AI 看到這一句之前，程式先查這一句裡的名字在各領域現在的名單上是什麼（_gate_roster）→ 給 AI 看的那一則
        （沒有可寫的是空的：AI 看到的字跟沒查一樣）。只寫先前的東西（current：對話知識拓樸的每一行）裡沒有的名字，一個一行，只說那是什麼、不寫它的
        狀態（那是答案，要去查）；先前的東西裡有的不寫——AI 自己看目錄挑，多寫一句會被帶去重查。"""
        hits = self._gate_roster(job, said)["hits"]
        prior = "\n".join(x["text"] for rows in current.values() for x in rows)
        sides = self._gate_sides(said, hits)                            # 說到兩個地方的東西：兩邊各是什麼都寫（名字先前提過也寫）
        lines = [_g("look_line", name=h["name"], what=self._roster_what(n, h)) for n, hs in hits.items() for h in hs if sides or absent([h["name"]], prior)]
        if sides:
            job["sides"] = sides
            lines.append("- " + self._sides_text(sides))
        # 「沒有叫這個名字的」是回答用的：已經寫了那個東西是哪個領域管的（sides）就不寫在這裡——挑領域時看到「容器裡沒有叫 X 的」，小的模型會改去別的地方找
        # （2026-12-23 e4b「<車> 的容器有在跑嗎？」3/3 → 0/3）；交給領域 session 與給人看的照寫（_gone_text）
        lines += [] if sides else ["- " + _g("look_none", **g) for g in job["roster"]["gone"].values()]
        # 名單讀不到也是查到的事實：不寫的話，AI 不知道 S2 是什麼、把「15 號點」當成 15 號那一天，列一排按鈕問人（2026-12-23）
        down = [n for n in job["roster"]["problems"] if self.domain_registry()["all"][n]["roster"]]
        unread = absent([w for w in names(said) + roster.numbered(said) if not _FILE.search(w)], "\n".join([prior] + [h["name"] for hs in hits.values() for h in hs])) if down else []
        lines += [_g("look_down", names="、".join(unread), domains=self._roster_labels(down))] if unread else []
        job["spoken"] = {n: got for n, d in self.domain_registry()["all"].items()        # 要它做事的那幾節的字在句型站判成在問、不要時不算（handbook.spoken 的 doing）
                         if (got := handbook.spoken(d["asks"], said, {h.get("kind") for h in hits.get(n) or []}, handbook.requests(d["asks"], self.background_spec),
                                                    doing=job.get("doing", False)))}
        lines += [_g("look_ask", words="」「".join(dict.fromkeys(w for w, _ in got)), domain=self._roster_labels([n]), names="〉〈".join(a for _, a in got))
                  for n, got in job["spoken"].items()]                  # 人這樣說就是在要手冊的哪一件事（領域手冊「認得的字」）
        job["look"] = _g("look", lines="\n".join(lines)) if lines else ""
        return job["look"]

    def _things_said(self, said):
        """這一句說到每個領域管的哪幾樣東西 → {領域: [字]}（各領域 SKILLS.md「管的東西：」那一行，composite.thing_words；不分大小寫、不管空白）。"""
        flat = "".join(said.split()).casefold()
        return {n: [w for w in composite.thing_words(d) if "".join(w.split()).casefold() in flat] for n, d in self.domain_registry()["all"].items()}

    def _gate_roster(self, job, said):
        """啟用的領域的名單上有沒有這一句說的名字（roster.py；一句只查一次，記在 job 的 roster；關掉的領域的名單不查——它的技能誰都不能用，第八十一次）→ {hits: {領域: [{name, what, state}]}, gone: {領域: 清單就是全部的、
        說到那種東西卻沒有這個名字的（roster.gone）}, have: {領域: 現在有哪些}, listed: {領域: 這一次讀到的整份名單 {cars, points（有名字的點）, things（名字）}——打包紀錄時照它換名字（records/pack.py）}, problems: {領域: 讀不到的原因}, read: {領域: 名單讀到了的那幾種（roster.read；沒讀的領域沒有）}, ms}。沒有領域寫名單、都讀不到時 hits 是空的。等滿了
        （ROSTER_WAIT_SEC）還讀不到的，接下來 ROSTER_RETRY_SEC 秒的話不再等它。讀到的名單留到下一句（_gate_listed：{領域: 一段字 → 對到的}）：交辦的 goal 補出來的名字
        再對一次（_gate_names）。"""
        if "roster" not in job:
            t0, out, self._gate_listed = time.time(), {"hits": {}, "gone": {}, "have": {}, "listed": {}, "problems": {}, "read": {}}, {}
            reg = self.domain_registry()["domains"]
            for name, d in reg.items():
                parts, bad = walker.setup(self.base_path, d["roster"]) if d["roster"] else (None, [])
                until, why = self._roster_quiet.get(name, (0, ""))
                if parts is None or time.time() < until:
                    out["problems"].update({name: why or "；".join(bad) or "讀法檔沒有 track 一節"} if d["roster"] else {})
                    continue
                source, get = (self.roster_reader or roster.reader)(parts)
                t1 = time.time()
                try:
                    listed, bad = roster.read(parts, source, get)
                finally:
                    source.close()
                if bad and time.time() - t1 >= ROSTER_WAIT_SEC:
                    self._roster_quiet[name] = (time.time() + ROSTER_RETRY_SEC, "；".join(bad))
                thing = parts["flow"]["object"]
                self._gate_listed[name] = lambda text, listed=listed, thing=thing: roster.match(text, names(text), listed, thing)
                hits = self._gate_listed[name](said)
                out["hits"].update({name: hits} if hits else {})
                out["have"][name] = roster.have(listed, thing)
                out["listed"][name] = {"cars": listed["cars"], "points": [n for n in listed["points"].values() if n],
                                       "things": list(dict.fromkeys(c["name"] for c in listed["things"]))}
                out["problems"].update({name: "；".join(bad)} if bad else {})
                out["read"][name] = listed["read"]
            for name in sorted((n for n in reg if reg[n]["lister"]), key=lambda n: "args" in reg[n]["lister"]):     # 一個名字查一次的放後面：只查剩下的
                self._gate_lister(name, reg[name], said, out)
            job["roster"] = {**out, "ms": round((time.time() - t0) * 1000)}
        return job["roster"]

    def _gate_lister(self, name, d, said, out):
        """名單是一個現成的唯讀技能的那個領域（roster.scan）：查了記進 out（_gate_roster 的那幾格）。一個名字查一次的，只查別的名單上沒有的名字，或這一句說到這個領域
        管的東西時；工作目錄不在了就不查。"""
        lister, flat, words = d["lister"], "".join(said.split()).casefold(), names(said)
        run = self.roster_run or roster.runner(os.path.join(self.base_path, "scripts"), self.current_cwd)
        if "args" in lister:
            found = {h["name"].casefold() for hs in out["hits"].values() for h in hs}
            words = words if any("".join(w.split()).casefold() in flat for w in composite.thing_words(d)) else [w for w in words if w.casefold() not in found]
            if not words or not (self.roster_run or os.path.isdir(self.current_cwd or "")):
                return
        until, why = self._roster_quiet.get(name, (0, ""))
        if time.time() < until:
            out["problems"][name] = why
            return
        t0 = time.time()
        listed, bad = roster.scan(lister, run, words)
        if bad and time.time() - t0 >= ROSTER_WAIT_SEC:
            self._roster_quiet[name] = (time.time() + ROSTER_RETRY_SEC, "；".join(bad))
        hits = roster.match_items(said, words, lister, listed["items"])
        self._gate_listed[name] = lambda text: roster.match_items(text, names(text), lister, listed["items"])
        lost = None if bad else roster.gone(said, words, lister, listed["items"], hits)
        out["hits"].update({name: hits} if hits else {})
        out["gone"].update({name: lost} if lost else {})
        out["have"].update({name: f"{lister['what']} {roster.shown([i['name'] for i in listed['items']])}"} if lister.get("all") and listed["items"] else {})
        out["problems"].update({name: "；".join(bad)} if bad else {})

    def _roster_what(self, domain, hit):
        """名單上對到的那一個是什麼、歸哪個領域管：<領域>的<什麼>；自己就念得通的（列清單的技能寫的）是 <什麼>（<領域>管的）——只寫「是主機上的容器」時，小的模型知道是什麼、
        不知道交給誰（「nav2_test 的 log 有錯嗎？」e4b 交給別的領域；設計筆記 2.266）。"""
        label = self._roster_labels([domain])
        return f"{hit['what']}（{label}{' ' if label[-1:].isascii() else ''}管的）" if hit.get("whole") else f"{label}的{hit['what']}"

    def _gate_names(self, job, domain, goal):
        """交給這個領域時，另外寫明那幾個名字是什麼：這一句裡的，加上主 session 寫的 goal 補出來的（「它」→ 名字，核對過的）→ [{name, what, state}]。"""
        hits = ((job.get("roster") or {}).get("hits") or {}).get(domain) or []
        more = self._gate_listed[domain](goal) if domain in self._gate_listed and goal else []
        return hits + [h for h in more if h["name"] not in {x["name"] for x in hits}]

    def _roster_labels(self, found):
        reg = self.domain_registry()["all"]
        return "、".join(composite.domain_label(reg[n]) for n in found)

    def _roster_text(self, hits):
        """名單上對到的（{領域: [{name, what, state}]}）→ 那一句（系統查過…）：交回重挑、直接交給那個領域時寫給主 session，交給領域 session 與給人看的也用它。"""
        return _g("roster_found", found="；".join(f"{h['name']} 是{self._roster_what(n, h)}" + (f"（{h['state']}）" if h["state"] else "") for n, hs in hits.items() for h in hs))

    def _told_about(self, job, said, current):
        """這一句問的東西，先前說過的那一則是查來的、會變的嗎 → {at, domain}（說到同一個名字的 AI 那幾行的最後一則；沒有名字就是最後一則）；不會變的、沒說過的、
        背景正在追的（那幾行本來就是現在的；沒有名字的看那一則是不是照在追的那幾行答的）是 None。"""
        words = [h["name"] for hs in job["roster"]["hits"].values() for h in hs] or names(said)
        about = [r for r in current["這段對話"] if r.get("ai") and not absent(words, r["text"])]
        old = about[-1]["told"] if about else None
        live = "\n".join(r["text"] for src in ("背景的追蹤", "背景的通知", "在等的對嗎") for r in current[src])
        return None if old and (not absent(words, live) if words else old.get("tracked") and current["背景的追蹤"]) else old

    def told_add(self, reply):
        """回給人的這一則是幾點查的（〈時效〉；cases.case_reply 叫）：照先前的答的跟它照的那幾行一樣（_told_from）；其他的看這一回合用過的技能——查即時狀態的
        （存檔的種類是 live）就是會變的，時間是最後那一筆存檔的。只記會變的：檔案內容、聊天的不會過期。"""
        told = self._told_from
        if told is None:
            first = getattr(self, "_turn_first_id", None) or 0
            told = self._told_of(self._archive_meta(r["result_file"]) for r in self.trajectory if r.get("kind") == "exec" and r["id"] >= first and r.get("result_file"))
        if reply and told:
            self._told[reply] = told
            for old in list(self._told)[:-TOLD_KEEP]:
                del self._told[old]

    def _told_of(self, metas):
        """這幾份存檔的檔頭 → 最後查即時狀態的那一份是幾點、哪個領域查的 {at, domain}；都不是即時狀態的是 {}。"""
        live = [(at, m) for m in metas if _results_common.memory_kind(m) == "live" and (at := _results_common.archive_time(m))]
        if not live:
            return {}
        at, meta = max(live, key=lambda x: x[0])
        return {"at": at, "domain": next((n for n, d in self.domain_registry()["all"].items() if meta.get("skill") in d["tools"]), None)}

    def _told_cited(self, rows):
        """照先前的答照的那幾行（job 的 loaded）→ 那是幾點的 {at, domain}：說過的話跟那一則一樣、背景在追的那幾行是現在的（tracked）；都不會變的是 {}。"""
        got = [r["told"] for r in rows if r.get("told")]
        if got:
            return max(got, key=lambda t: t["at"])
        if any(r.get("live") for r in rows):
            home = next((n for n, d in self.domain_registry()["all"].items() if any(self.background_spec(t) for t in d["tools"])), None)
            return {"at": time.time(), "domain": home, "tracked": True}
        return {}

    def _gate_sides(self, said, hits):
        """這一句說到兩個地方的東西嗎（〈再確認〉）：名字在一個領域的名單上（hits），句子裡又寫到另一個領域管的東西（_things_said；名字所在的領域自己也管的字不算）→ {home, other: 領域, names, what: 名字與它是什麼, words: 另一個領域管的那幾個字}；
        只有一邊的是 None。程式在 AI 看到這一句之前就看得出來（使用者 2026-12-22：先檢查，在主 session 一次處理完）。"""
        here = self._things_said(said)
        for home, found in hits.items():
            for other, words in here.items():
                words = [w for w in words if w not in (here.get(home) or [])] if other not in hits else []
                if words:
                    return {"home": home, "other": other, "names": "、".join(h["name"] for h in found), "what": "、".join(h["what"] for h in found), "words": words}
        return None

    def _sides_text(self, sides):
        """另一個領域管的那幾個字是哪裡管的：寫給 AI 的那一行與給人看的都用它。"""
        other = self._roster_labels([sides["other"]])
        return _g("look_thing", words="」、「".join(sides["words"]), other=other + (" " if other[-1:].isascii() else ""))     # 英文數字後面空一格

    def _sides_found(self, job):
        """說到兩個地方的東西時查到的寫成一段：名字是什麼、那個東西是哪個領域管的（那邊的清單上沒有這個名字的也寫：_gone_text）。給人看的，也交給領域 session——交給哪個領域
        都寫：只給原話的話，管容器的那一邊不知道那個名字是什麼，會自己去翻檔案找（設計筆記 2.261）。"""
        sides = job["sides"]
        return self._roster_text({sides["home"]: job["roster"]["hits"][sides["home"]]}) + self._sides_text(sides) + "。"

    def _gone_text(self, job):
        """清單就是全部的、說到那種東西卻沒有這個名字（roster.gone）：「主機上的容器裡沒有叫 X 的（現在有：…）。」；沒有這回事是空的。給人看的，也交給領域 session。"""
        return "".join(_g("look_none", **g) + "。" for g in ((job.get("roster") or {}).get("gone") or {}).values())
