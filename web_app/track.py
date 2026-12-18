"""追蹤放進網頁（規劃書 14.6 第 2 段；框架討論紀錄第 5 節〈st4w〉）：伺服器在背景每 TRACK_TICK_SEC 秒讀一次（agent_core/tracking.py 的 Board），
跟對話分開——不用對話的那一把鎖，AI 在回答的時候進度照樣更新、通知照樣出現；追蹤的字（開始、進度、通知）不進 AI 的對話紀錄。
開始：「/track …」「追蹤 …」（command）或點對到的那幾個的按鈕（start）；停止（stop）；提醒（〈st4r〉）：點一個還沒到的時機（remind）、
取消在等的（unremind）；網頁每 1 秒讀的狀態（state）。這些全部是程式，不叫 AI；提醒的字也不進 AI 的對話紀錄。
用說的設提醒（〈st4r2〉）：「提醒 …」「/remind …」（command → ask）——程式先對（tracking.narrow），剩一個就是它；剩好幾個或一個都不剩才叫 AI
從程式列的挑（agent_core/hear.py，用網頁選的模型）；給人看一次，人按了（remind 帶著那一筆的編號）才等，原話照抄、到了附上。每一句存一筆
（logs/remind_jobs/<編號>/：選了什麼、為什麼）。
哪個系統、照哪一張卡追只在資料：技能書底下讀法檔（services/*.json）有 track 一節的那幾份，一份一組（tracking.setup）。"""
import glob
import hashlib
import json
import os
import re
import threading
import time
import urllib.request
from datetime import datetime

from agent_core import eventdb, hear, tracking
from agent_core.config import REMIND_JOBS_DIRNAME, TRACK_CHOICES_MAX, TRACK_SHOW_DONE_SEC, TRACK_TICK_SEC
from agent_core.jobstore import JobStore

ASK_ID = re.compile(r"\d{8}_\d{6}(_\d+)?")          # 用說的設提醒那一筆的編號（網頁按的時候帶回來；別的字不收）


class Source(tracking.Events):
    """讀事件資料庫：要用的時候才連；讀不到就斷開（那一次照實說），下一次重連。沒有在追的時候斷開（不留著連線）。"""

    def __init__(self, cfg):
        super().__init__(None, cfg)

    def _use(self, read, *args):
        if self.conn is None:
            self.conn = eventdb.connect(self.cfg)
        try:
            return read(self.conn, self.cfg, *args)
        except Exception:
            self.close()
            raise

    def first(self, pairs):
        return self._use(eventdb.first, pairs)

    def after(self, last):
        return self._use(eventdb.catch_up, last)

    def recent(self, wanted):
        return self._use(eventdb.recent, wanted)

    def upto(self, ident):
        return self._use(eventdb.upto, ident)

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:    # noqa: BLE001  已經斷了
                pass
            self.conn = None


def web_get(url):
    """系統網頁的一個路由 → 回應本體（讀不到、不是 200、不是 JSON 是 None）；最多等 TRACK_TICK_SEC 秒。"""
    def get(path):
        try:
            with urllib.request.urlopen(url.rstrip("/") + path, timeout=TRACK_TICK_SEC) as r:
                return json.loads(r.read().decode("utf-8")) if r.status == 200 else None
        except (OSError, ValueError):
            return None
    return get


class Group:
    """一組追蹤（一份讀法檔）：board、要說「往前幾小時」的範圍（events_db 的 window_h，小時）、對象叫什麼（流程卡的「對象」）。"""

    def __init__(self, board, hours, thing):
        self.board, self.hours, self.thing = board, hours, thing
        self.resumed = False


class Service:
    """網頁的追蹤：groups 一份讀法檔一組（測試換成假的）；lock 管背景的 tick、開始、停止與讀狀態（不是對話的鎖）；problem 是上一次讀不到的原因，
    broken 是讀法檔寫錯的地方（一直留著）；jobs 是用說的設提醒每一句存一筆的資料夾（〈st4r2〉；原話照那一筆取）。"""

    def __init__(self, groups, jobs, every=TRACK_TICK_SEC, broken=""):
        self.groups, self.every, self.lock, self.problem, self.broken = groups, every, threading.Lock(), "", broken
        self.done, self.thread, self.jobs = threading.Event(), None, JobStore(jobs)

    def begin(self):
        """背景開始：先從存檔接著追（伺服器重新啟動），之後每 every 秒讀一次；讀不到下一次再試。"""
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def end(self):
        self.done.set()
        if self.thread is not None:
            self.thread.join(timeout=10)

    def _run(self):
        while True:
            t0 = time.monotonic()
            self.tick()
            if self.done.wait(max(0.0, self.every - (time.monotonic() - t0))):
                return

    def tick(self):
        with self.lock:
            for g in self.groups:
                self._guard(lambda: self._tick(g), g)

    def _tick(self, g):
        if not g.resumed:
            g.board.resume()
            g.resumed = True
        g.board.tick()
        if not g.board.trackers and hasattr(g.board.source, "close"):
            g.board.source.close()

    def _guard(self, work, g):
        """讀不到（事件資料庫斷了…）：記下原因、斷開，下一次再試；讀到了清掉原因。"""
        try:
            got = work()
            self.problem = ""
            return got
        except Exception as e:     # noqa: BLE001  照實說，背景不停
            self.problem = f"讀不到事件資料庫：{type(e).__name__}: {e}".strip()
            if hasattr(g.board.source, "close"):
                g.board.source.close()
            return None

    def start(self, target):
        """說的那一段（名字、編號開頭）或按鈕帶的編號 → {started, name} / {already, name} / {choices: [{key, text}], more} /
        {none: 說法} / {problem: 原因}。好幾組都對到時合在一起列。"""
        with self.lock:
            choices, problem = [], ""
            for g in self.groups:
                got = self._guard(lambda: g.board.start(target), g)
                if got is None and self.problem:
                    problem = self.problem
                if got and ("started" in got or "already" in got):
                    tid = got.get("started") or got.get("already")
                    name = next(((t.walked or {}).get("name") or t.key for t in g.board.trackers + g.board.finished if t.id == tid), tid)
                    return {("started" if "started" in got else "already"): tid, "name": name}
                choices += (got or {}).get("choices") or []
            if choices:
                return {"choices": [{"key": c["key"], "text": tracking.choice(c)} for c in choices[:TRACK_CHOICES_MAX]],
                        "more": max(0, len(choices) - TRACK_CHOICES_MAX)}
            if problem:
                return {"problem": problem}
            say = "、".join(f"往前 {g.hours:g} 小時的紀錄裡，沒有名字或編號對得到「{target}」的{g.thing}" for g in self.groups)
            return {"none": say or "沒有設定要追什麼（讀法檔沒有 track 一節）" + (f"：{self.broken}" if self.broken else "")}

    def stop(self, tid):
        with self.lock:
            return any(g.board.stop(tid) for g in self.groups)

    def remind(self, tid, key, ask=""):
        """點了一個時機（〈st4r〉）→ 那一組的 Board.remind：{wait}（開始等）、{said, ts}（已經到了）、{problem}。ask 是用說的設時那一筆的編號
        （〈st4r2〉）：原話照那一筆存的（不收網頁送來的字），人按了什麼記進那一筆。"""
        job = self.jobs.load(ask) if ASK_ID.fullmatch(ask or "") else None
        with self.lock:
            got = [g.board.remind(tid, key, (job or {}).get("said") or "") for g in self.groups if any(t.id == tid for t in g.board.trackers)]
            answer = got[0] if got else {"problem": "沒有在追這一個"}
        if job:
            job["pressed"].append({"at": time.time(), "id": tid, "key": key, "answer": answer})
            self.jobs.save(job)
        return answer

    def occasions(self):
        """用說的設提醒時可以挑的（〈st4r2〉）：每一組的 Board.asks 合在一起（多帶 group：第幾組）。"""
        with self.lock:
            return [dict(o, group=k) for k, g in enumerate(self.groups) for o in g.board.asks()]

    def ask(self, said, heard, note):
        """「提醒 …」後面那一句（〈st4r2〉）→ 給人看的那一張。程式先對（tracking.narrow：只認按鈕上的字），剩一個就是它；剩好幾個或一個都不剩
        才叫 heard(said, [每一個時機那一行]) → hear.pick 的結果（連不到、回的不能用是 error，當成沒有），叫之前 note(字) 在右欄寫一行。
        挑到的已經到了：直接說到了幾點（Board.remind，不用按）。
        → {ask: 這一筆的編號, said, by: 程式／AI, found: 程式對到的字, pick: {id, key, text}（挑到的）, exact, reason（AI 的）, already: 幾點到（挑到的已經到了）,
           none: 沒對到的說法, others: [{id, key, text}]（其他還沒到、還沒在等的，最多 TRACK_CHOICES_MAX 個）, more, hint: 通用的說法（沒對到、不是剛好）}。
        每一句存一筆（jobs/<編號>/job.json：原話、列的時機、程式對到的字、剩下哪幾個、AI 挑的與為什麼、給人看的、人按了什麼、提示與流程卡的版本；
        calls.jsonl：叫 AI 的那一次；規劃書第 0 節第 7 條）。"""
        options = self.occasions()
        if not options:
            return {"said": said, "none": "沒有可以設提醒的時機：提醒掛在在追的那一包上（先「追蹤 <名字>」），時機照流程卡的「提醒」那一行"}
        many = len({o["id"] for o in options}) > 1
        for n, o in enumerate(options, 1):
            o.update(n=n, label=(f"「{o['name']}」" if many else "") + o["text"])
        found, left = tracking.narrow(said, options)
        pool, got, chosen = left or options, None, left[0] if len(left) == 1 else None
        if chosen is None:
            note(f"⏰ 程式對不出是哪一個（對到的字：{'、'.join(found) or '沒有'}），請 AI 從 {len(pool)} 個時機裡挑一個…")
            got = heard(said, [_line(o) for o in pool])
            chosen = None if got["pick"] is None else pool[got["pick"]]
        card = {"said": said, "by": "程式" if got is None else "AI", "found": found}
        if got:
            card["reason"] = got["reason"]
        if chosen is None:
            card["none"] = "卡上可以提醒的時機裡沒有對到你說的" + ("（AI 連不到或回的不能用）" if got["error"] else "")
        else:
            card["pick"] = {"id": chosen["id"], "key": chosen["key"], "text": chosen["label"]}
            card["exact"] = got["exact"] if got else True
            if chosen["ts"]:
                with self.lock:
                    answer = next((g.board.remind(chosen["id"], chosen["key"], said) for g in self.groups
                                   if any(t.id == chosen["id"] for t in g.board.trackers)), {})
                card["already"] = _hms(answer.get("ts") or chosen["ts"])
        rest = [o for o in options if not o["ts"] and not o["waiting"] and o is not chosen]
        card.update(others=[{"id": o["id"], "key": o["key"], "text": o["label"]} for o in rest[:TRACK_CHOICES_MAX]],
                    more=max(0, len(rest) - TRACK_CHOICES_MAX))
        if chosen is None or not card["exact"]:
            card["hint"] = "；".join(dict.fromkeys(tracking.hint(g.board.flow) for k, g in enumerate(self.groups)
                                                  if any(o["group"] == k for o in options)))
        return self._keep(card, options, found, left, got)

    def _keep(self, card, options, found, left, got):
        """存一筆（〈st4r2〉；規劃書第 0 節第 7 條）：固定的欄位。"""
        jid = self.jobs.new_id()
        card["ask"] = jid
        if got:
            self.jobs.append(jid, "calls.jsonl", {"role": "hear", "model": got["model"], "system": got["system"], "user": got["user"],
                                                  "response": got["raw"], "error": got["error"], "ms": got["ms"]})
        self.jobs.save({"id": jid, "at": time.time(), "said": card["said"],
                        "options": [{k: o[k] for k in ("n", "group", "id", "name", "key", "text", "words", "ts", "waiting")} for o in options],
                        "found": found, "left": [o["n"] for o in left],
                        "hear": {k: got[k] for k in ("model", "pick", "none", "exact", "reason", "ms", "error")} if got else None,
                        "card": {k: v for k, v in card.items() if k != "ask"}, "pressed": [],
                        "versions": {"prompt": hear.version(), "cards": [_version(g.board.flow) for g in self.groups]}})
        return card

    def unremind(self, tid, key):
        with self.lock:
            return any(g.board.unremind(tid, key) for g in self.groups)

    def state(self):
        """網頁每 1 秒讀的：{trackings: [Board.view 的每一個（多帶 group：第幾組；options 最多 TRACK_CHOICES_MAX 個，more 是還有幾個）], problem, every}。"""
        with self.lock:
            out = [dict(v, group=k, options=None if v["options"] is None else v["options"][:TRACK_CHOICES_MAX],
                        more=max(0, len(v["options"] or []) - TRACK_CHOICES_MAX))
                   for k, g in enumerate(self.groups) for v in g.board.view(TRACK_SHOW_DONE_SEC)]
            return {"trackings": out, "problem": "；".join(x for x in (self.problem, self.broken) if x), "every": self.every}


def _line(o):
    """給 AI 看的一個時機（〈st4r2〉）：「名字」那個時機（已經到了、在等了照寫）——名字一定寫（人說的是不是這一包要對得到）。"""
    return (f"「{o['name']}」{o['text']}" + (f"（已經到了 {_hms(o['ts'])}）" if o["ts"] else "")
            + ("（已經在等了）" if o["waiting"] else ""))


def _hms(ts):
    """紀錄的時間（ISO 8601）→ 這台機器的時區的「時:分:秒」。"""
    return datetime.fromisoformat(ts).astimezone().strftime("%H:%M:%S")


def _version(flow):
    """流程卡的版本（照讀進來的內容算的雜湊）：每一筆記著當時照哪一版的卡列時機。"""
    return hashlib.sha1(json.dumps(flow, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]


def groups_from(base, root):
    """技能書底下每一份有 track 一節的讀法檔 → [Group]、[寫錯的地方]（讀事件照 events_db、讀網頁照 url）。"""
    got, problems = [], []
    for path in sorted(glob.glob(os.path.join(base, "services", "*.json"))):
        parts, bad = tracking.setup(base, path)
        problems += [f"{os.path.basename(path)}：{b}" for b in bad]
        if parts:
            board = tracking.make(parts, root, Source(parts["db"]), web_get(parts["url"]))
            got.append(Group(board, parts["db"]["window"].total_seconds() / 3600, parts["flow"]["object"]))
    return got, problems


_service = {}


def service():
    """網頁伺服器的那一份（第一次用時照 agent 的技能書與 logs/tracking 建）。"""
    if "it" not in _service:
        from .state import agent
        groups, problems = groups_from(agent.base_path, os.path.join(agent.script_dir, "logs", "tracking"))
        _service["it"] = Service(groups, os.path.join(agent.script_dir, "logs", REMIND_JOBS_DIRNAME), broken="；".join(problems))
    return _service["it"]


def _heard(said, lines):
    """叫 AI 從程式列的時機挑一個（agent_core/hear.py；〈st4r2〉）：用 agent 現在的模型（網頁選的那一個）。"""
    from .state import agent
    return hear.pick(lambda **kw: agent._timed_chat("hear", **kw), agent.model, said, lines)


def command(message, stream):
    """對話框的「/track …」「追蹤 …」、「/remind …」「提醒 …」→ 處理了回 True（使用者那一句與結果寫在對話裡，不進 AI 的對話紀錄）；
    不是這幾種說法回 False；「追蹤 …」對不到、沒有在追的時候說「提醒 …」也回 False（右欄寫一行，這一句交回一般的對話：「追蹤是什麼意思」
    這種問題 AI 照舊回答）。"""
    target = tracking.asked(message)
    if target is None:
        return _remind(message, stream)
    got = service().start(target)
    if ("none" in got or "problem" in got) and not message.startswith("/"):
        stream.append({"channel": "system", "text": f"📍 追蹤：{got.get('none') or got.get('problem')}；這一句交給 AI。"})
        return False
    stream.append({"channel": "chat", "role": "user", "text": message, "tokens": 0})
    stream.append({"channel": "track", **got})
    return True


def _remind(message, stream):
    """「/remind …」「提醒 …」（〈st4r2〉）：在追的有可以設提醒的時機才接（「/remind」都接、照實說）；給人看的那一張寫在對話裡。
    交給程式與 AI 的、到了附上的是「提醒」後面那一段（照抄，引號也留著）。"""
    said = tracking.asked(message, tracking.REMIND_ASK, verbatim=True)
    if said is None:
        return False
    if not service().occasions() and not message.startswith("/"):
        stream.append({"channel": "system", "text": "⏰ 提醒：現在沒有在追的（提醒掛在在追的那一包上）；這一句交給 AI。"})
        return False
    stream.append({"channel": "chat", "role": "user", "text": message, "tokens": 0})
    stream.append({"channel": "track", "ask": service().ask(said, _heard, lambda text: stream.append({"channel": "progress", "text": text}))})
    return True


def action(what, body):
    """網頁的按鈕：start（按鈕帶的編號）、stop（追蹤的編號）、remind 與 unremind（追蹤的編號 id、時機 key；用說的設的再帶那一筆的編號 ask）。"""
    if what == "start":
        return service().start(str(body.get("key") or ""))
    if what == "stop":
        return {"ok": service().stop(str(body.get("id") or ""))}
    if what == "remind":
        return service().remind(str(body.get("id") or ""), str(body.get("key") or ""), str(body.get("ask") or ""))
    if what == "unremind":
        return {"ok": service().unremind(str(body.get("id") or ""), str(body.get("key") or ""))}
    raise ValueError(f"沒有 {what} 這個動作")
