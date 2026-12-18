"""追蹤放進網頁（規劃書 14.6 第 2 段；框架討論紀錄第 5 節〈st4w〉）：伺服器在背景每 TRACK_TICK_SEC 秒讀一次（agent_core/tracking.py 的 Board），
跟對話分開——不用對話的那一把鎖，AI 在回答的時候進度照樣更新、通知照樣出現；追蹤的字（開始、進度、通知）不進 AI 的對話紀錄。
開始：「/track …」「追蹤 …」（command）或點對到的那幾個的按鈕（start）；停止（stop）；提醒（〈st4r〉）：點一個還沒到的時機（remind）、
取消在等的（unremind）；網頁每 1 秒讀的狀態（state）。全部是程式，不叫 AI；提醒的字也不進 AI 的對話紀錄。
哪個系統、照哪一張卡追只在資料：技能書底下讀法檔（services/*.json）有 track 一節的那幾份，一份一組（tracking.setup）。"""
import glob
import json
import os
import threading
import time
import urllib.request

from agent_core import eventdb, tracking
from agent_core.config import TRACK_CHOICES_MAX, TRACK_SHOW_DONE_SEC, TRACK_TICK_SEC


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
    broken 是讀法檔寫錯的地方（一直留著）。"""

    def __init__(self, groups, every=TRACK_TICK_SEC, broken=""):
        self.groups, self.every, self.lock, self.problem, self.broken = groups, every, threading.Lock(), "", broken
        self.done, self.thread = threading.Event(), None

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

    def remind(self, tid, key):
        """點了一個時機（〈st4r〉）→ 那一組的 Board.remind：{wait}（開始等）、{said, ts}（已經到了）、{problem}。"""
        with self.lock:
            got = [g.board.remind(tid, key) for g in self.groups if any(t.id == tid for t in g.board.trackers)]
            return got[0] if got else {"problem": "沒有在追這一個"}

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
        _service["it"] = Service(groups, broken="；".join(problems))
    return _service["it"]


def command(message, stream):
    """對話框的「/track …」「追蹤 …」→ 處理了回 True（使用者那一句與結果寫在對話裡，不進 AI 的對話紀錄）；不是這兩種說法回 False；
    「追蹤 …」對不到也回 False（右欄寫一行，這一句交回一般的對話：「追蹤是什麼意思」這種問題 AI 照舊回答）。"""
    target = tracking.asked(message)
    if target is None:
        return False
    got = service().start(target)
    if ("none" in got or "problem" in got) and not message.startswith("/"):
        stream.append({"channel": "system", "text": f"📍 追蹤：{got.get('none') or got.get('problem')}；這一句交給 AI。"})
        return False
    stream.append({"channel": "chat", "role": "user", "text": message, "tokens": 0})
    stream.append({"channel": "track", **got})
    return True


def action(what, body):
    """網頁的按鈕：start（按鈕帶的編號）、stop（追蹤的編號）、remind 與 unremind（追蹤的編號 id、時機 key）。"""
    if what == "start":
        return service().start(str(body.get("key") or ""))
    if what == "stop":
        return {"ok": service().stop(str(body.get("id") or ""))}
    if what == "remind":
        return service().remind(str(body.get("id") or ""), str(body.get("key") or ""))
    if what == "unremind":
        return {"ok": service().unremind(str(body.get("id") or ""), str(body.get("key") or ""))}
    raise ValueError(f"沒有 {what} 這個動作")
