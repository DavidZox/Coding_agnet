"""追蹤放進網頁（規劃書 14.6 第 2 段；框架討論紀錄第 5 節〈st4w〉）：伺服器在背景每 TRACK_TICK_SEC 秒讀一次（agent_core/background/tracking.py 的 Board），
跟對話分開——不用對話的那一把鎖，AI 在回答的時候進度照樣更新、通知照樣出現；進度與通知不寫進 AI 的對話紀錄（每一輪接在最後的背景現況才有）。
開始與用說的設提醒是兩個技能（〈mc1〉：skills_system/tools/track.md、remind.md，規格寫了 background＝在網頁的背景跑）：對話框的
「/track …」「/remind …」（agent_core/execution/direct.py；你打的那一句與結果寫進對話紀錄）與領域 session 選了它們（交辦）都交給這裡登記的那一段
（register：run_track、run_remind），回給 AI／人看的字與網頁要畫的事件；主對話每一輪接在最後的背景現況也從這裡讀（status_lines）。
按鈕：點對到的那幾個的一個（start）、停止（stop）、點一個還沒到的時機（remind）、取消在等的（unremind）；網頁每 1 秒讀的狀態（state）。
這些按鈕全部是程式，不叫 AI，也不寫進 AI 的對話紀錄。
用說的設提醒（〈st4r2〉）：remind 的參數（原話）→ Service.ask——程式先對（tracking.narrow），剩一個就是它；剩好幾個或一個都不剩才叫 AI
從程式列的挑（agent_core/background/hear.py，用網頁選的模型）；給人看一次，人按了（remind 帶著那一筆的編號）才等，原話照抄、到了附上。每一句存一筆
（logs/remind_jobs/<編號>/：選了什麼、為什麼）。
哪個系統、照哪一張卡追只在資料：每個領域的資料夾裡的讀法檔（*.service.json）有 track 一節的那幾份，一份一組（walker.setup）。
推來的事件監看（agent_core/background/watch.py；框架討論紀錄第八十八次）：同一個領域的資料夾有推來的事件表（PUSHED.xlsx）的，那一組多一個 watch，
在同一圈裡接著追蹤跑（自己一條連線、一直讀；讀不到記在它自己的 problem）。自動推播的開關在這裡（auto：網頁左側「背景」，改了馬上生效）；
網頁每幾秒讀的監看狀態是 pushed_state。
定期檢查（agent_core/background/checks.py；框架討論紀錄第八十九次）：讀法檔有 checks 一節的，一份一個（checks_from），同一圈裡排在追蹤之後、推來的事件之前
（同一個領域的監看拿它的清單判車恢復了沒，待辦 #185；它寫東西用監看的名字；監看的一件說到新的東西時叫它的 wake，你加的勾了「系統推來時」的馬上看一次）。
開關在這裡（check_auto：網頁左側「背景」的「定期檢查」）；網頁讀的是 check_state，「現在看」是 check_now（按鈕與「/check now」），你加的新增、改、移除、開關是 check_change。
推來的一件交給 AI 寫（agent_core/background/pushed_ai.py；第 4 段之 ④a）：監看每一圈排出來的那幾次（Watch.jobs）放進這裡的另一條線（不在鎖裡做：程式先查要讀資料庫與網頁、
叫模型要幾十秒，不擋監看與網頁），做好了在鎖裡記回那一件（Watch.ai_done）。程式先查跟人打「/status_check」「/handbook_check」同一支（_looker）；
問 AI 用網頁選的模型（agent.model），先問叫不叫得到（stopping.model_down），叫不到只出程式查的。「請 AI 看這一件」是 want_ai（按鈕：action 的 ai）。"""
import hashlib
import json
import os
import queue
import re
import threading
import time
import urllib.request
from datetime import datetime

import ollama

from agent_core.background import checks, hear, pushed_ai, tracking, watch
from agent_core.retrieval import walker
from agent_core.common import stopping
from agent_core.common.config import (BACKGROUND_NOTICES, CHECK_AUTO, CHECK_DIRNAME, PUSHED_AI_DIRNAME, PUSHED_AUTO, PUSHED_DIRNAME, PUSHED_NAME,
                                      REMIND_JOBS_DIRNAME, TRACK_CHOICES_MAX, TRACK_SHOW_DONE_SEC, TRACK_TICK_SEC)
from agent_core.common.settings import logs_path
from agent_core.records.jobstore import JobStore
from skills_system.scripts import _api_common as api_common

ASK_ID = re.compile(r"\d{8}_\d{6}(_\d+)?")          # 用說的設提醒那一筆的編號（網頁按的時候帶回來；別的字不收）
# 整句外面包著一對引號（AI 照下指令的習慣寫的，remind "…"）：拿掉再用——到了那一則會附上原話；裡面的引號、沒包住整句的不動
QUOTED = re.compile(r'"([^"]*)"|\'([^\']*)\'|“([^“”]*)”|「([^「」]*)」')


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
    """一組追蹤（一份讀法檔）：board、要說「往前幾小時」的範圍（events_db 的 window_h，小時）、對象叫什麼（流程卡的「對象」）、
    推來的事件監看（watch.Watch；那個領域沒有推來的事件表是 None）、讀法檔的服務名稱（推來的一件程式先查時給技能的第一個參數）。"""

    def __init__(self, board, hours, thing, watcher=None, service=""):
        self.board, self.hours, self.thing, self.watch, self.service = board, hours, thing, watcher, service
        self.resumed = False


class Service:
    """網頁的追蹤：groups 一份讀法檔一組（測試換成假的）；lock 管背景的 tick、開始、停止與讀狀態（不是對話的鎖）；problem 是上一次讀不到的原因，
    broken 是讀法檔寫錯的地方（一直留著）；jobs 是用說的設提醒每一句存一筆的資料夾（〈st4r2〉；原話照那一筆取）；asking 是在等人回「對嗎？」的那一張
    （最新的一張、挑到了、還沒到、還沒按；第一關把打字回的對／不對接到這裡，〈role〉）；shown 是給人看了、要人按、還沒按也還沒說過的那一張（unpressed）。
    auto 是自動推播的開關（出廠是 config 的 PUSHED_AUTO；每一組的監看照它判出不出通知）。checks 是定期檢查（checks_from；一個領域一個），
    check_auto 是它的開關（出廠是 config 的 CHECK_AUTO）；同一個領域的監看接上它的清單（listed），它寫東西用監看的名字（name_of）。
    推來的一件交給 AI 寫（pushed_ai）：ai＝{chat（照 ollama.chat 的參數）, model()（現在用的模型）, down(模型)（叫不到的原因，叫得到是空的）}，None＝不問 AI
    （只出程式查的）；looks＝{領域: look(技能, 對象) → 技能的輸出}（程式先查；沒給的領域不查狀態與手冊）；ai_root：每一次存一筆的資料夾。
    排著的放在 ai_jobs，背景開著時另一條線（ai_thread）一次做一個；測試與評測用 ai_step 自己推。"""

    def __init__(self, groups, jobs, every=TRACK_TICK_SEC, broken="", auto=PUSHED_AUTO, checks=(), check_auto=CHECK_AUTO, ai=None, looks=None,
                 ai_root=None):
        self.groups, self.every, self.lock, self.problem, self.broken = groups, every, threading.Lock(), "", broken
        self.done, self.thread, self.jobs, self.asking, self.shown = threading.Event(), None, JobStore(jobs), None, None
        self.auto, self.checks, self.check_auto = bool(auto), list(checks), bool(check_auto)
        self.ai, self.looks, self.ai_root, self.ai_jobs, self.ai_thread = ai, dict(looks or {}), ai_root or os.path.join(os.path.dirname(jobs.rstrip('/')), PUSHED_AI_DIRNAME), queue.Queue(), None
        for w in self._watches():
            w.on = lambda: self.auto
        for c in self.checks:
            c.on = lambda: self.check_auto
            for w in self._watches():
                if w.name == c.domain:
                    w.listed, w.wake, c.name = c.listed, c.wake, w.name_of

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
            for c in self.checks:
                self._check(c)
            for w in self._watches():
                self._look(w)
                self._take(w)

    def _take(self, w):
        """監看排出來的那幾次放進另一條線（在鎖裡叫）；背景開著、那一條線還沒開就開。"""
        for job in w.jobs:
            self.ai_jobs.put((w, job))
        w.jobs.clear()
        if self.thread is not None and self.ai_thread is None and not self.ai_jobs.empty():
            self.ai_thread = threading.Thread(target=self._ai_run, daemon=True)
            self.ai_thread.start()

    def _ai_run(self):
        while not self.done.is_set():
            try:
                w, job = self.ai_jobs.get(timeout=1)
            except queue.Empty:
                continue
            self._ai_one(w, job)

    def ai_step(self):
        """排著的全部做完（測試、評測一圈一圈推；背景開著時是另一條線在做）。"""
        while True:
            try:
                w, job = self.ai_jobs.get_nowait()
            except queue.Empty:
                return
            self._ai_one(w, job)

    def _ai_one(self, w, job):
        """排著的一次（pushed_ai.run）：不在鎖裡做；問 AI 的先問叫不叫得到模型（叫不到只出程式查的、照實記）；做好了在鎖裡記回那一件。"""
        chat, model, down = None, "", ""
        if job["ai"] and self.ai is not None:
            chat, model = self.ai["chat"], self.ai["model"]() or ""
            down = self.ai["down"](model) if model else ""
        try:
            batch = pushed_ai.run(job["snap"], job["asks"], self.looks.get(w.name) or _no_look, os.path.dirname(w.folder.rstrip("/")), self.ai_root,
                                  chat=chat, model=model, down=down, clock=w.clock)
        except Exception as e:     # noqa: BLE001  程式出錯：那幾題當成還沒問，照實寫，背景不停
            batch = pushed_ai.broken(job["asks"], f"{type(e).__name__}: {e}", w.clock())
        with self.lock:
            w.ai_done(job["incident"], batch)

    def want_ai(self, inc_id):
        """「請 AI 看這一件」（推來的事件的卡片上的按鈕）→ {ok, queued（排了幾題）} 或 {ok: False, error}。"""
        with self.lock:
            for w in self._watches():
                n = w.want_ai(inc_id)
                if n is not None:
                    self._take(w)
                    return {"ok": True, "queued": n}
        return {"ok": False, "error": "沒有這一件（換了一天，或併進別的一件了）"}

    def _watches(self):
        return [g.watch for g in self.groups if getattr(g, "watch", None) is not None]

    @staticmethod
    def _look(w):
        """監看讀一次：讀不到（事件資料庫斷了…）記在那一個監看的 problem、斷開，下一圈再試；讀到了清掉。"""
        try:
            w.tick()
            w.problem = ""
        except Exception as e:     # noqa: BLE001  照實說，背景不停
            w.problem = f"讀不到事件資料庫：{type(e).__name__}: {e}".strip()
            if hasattr(w.source, "close"):
                w.source.close()

    @staticmethod
    def _check(c, force=""):
        """定期檢查讀一次（到時間的那幾項；force：這一項馬上讀）：讀不到的原因它自己記在每一項；程式出錯記在 problem，背景不停。"""
        try:
            c.tick(force)
            c.problem = ""
        except Exception as e:     # noqa: BLE001  照實說，背景不停
            c.problem = f"定期檢查出錯：{type(e).__name__}: {e}".strip()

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
                return {"choices": [{"key": c["key"], "text": walker.choice(c)} for c in choices[:TRACK_CHOICES_MAX]],
                        "more": max(0, len(choices) - TRACK_CHOICES_MAX)}
            if problem:
                return {"problem": problem}
            say = "、".join(f"現在沒有{target}" if target == walker.RUNNING + g.thing else
                           f"往前 {g.hours:g} 小時的紀錄裡，沒有名字或編號對得到「{target}」的{g.thing}" for g in self.groups)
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
            if job and self.asking and self.asking["ask"] == ask:
                self.asking = None                                  # 那一張回過了（按了對、或點了別的時機）
            if job and self.shown and self.shown["ask"] == ask:
                self.shown = None
        if job:
            job["pressed"].append({"at": time.time(), "id": tid, "key": key, "answer": answer})
            self.jobs.save(job)
        return answer

    def occasions(self):
        """用說的設提醒時可以挑的（〈st4r2〉）：每一組的 Board.asks 合在一起（多帶 group：第幾組）。"""
        with self.lock:
            return [dict(o, group=k) for k, g in enumerate(self.groups) for o in g.board.asks()]

    def ask(self, said, heard, note):
        """remind 的參數（人的原話，〈st4r2〉）→ 給人看的那一張。說的是整個走完（tracking.whole，例：「整包做完叫我」）：照實說本來就會通知，不設
        （card 的 whole）。其他的程式先對（tracking.narrow：只認按鈕上的字），剩一個就是它；剩好幾個或一個都不剩才叫 heard(said, [每一個時機那一行])
        → hear.pick 的結果（連不到、回的不能用是 error，當成沒有），叫之前 note(字) 在右欄寫一行。挑到的已經到了：直接說到了幾點（Board.remind，不用按）。
        → {ask: 這一筆的編號, said, by: 程式／AI, found: 程式對到的字, pick: {id, key, text}（挑到的）, reason（AI 的）, already: 幾點到（挑到的已經到了）,
           none: 沒對到的說法, others: [{id, key, text}]（其他還沒到、還沒在等的，最多 TRACK_CHOICES_MAX 個）, more,
           hint: 通用的說法（叫了 AI 的都附：程式自己對不出來，教人下次用按鈕上的字）}。
        每一句存一筆（jobs/<編號>/job.json：原話、列的時機、程式對到的字、剩下哪幾個、AI 挑的與為什麼、給人看的、人按了什麼、提示與流程卡的版本；
        calls.jsonl：叫 AI 的那一次；規劃書第 0 節第 7 條）。"""
        options = self.occasions()
        if not options:
            return {"said": said, "none": "沒有可以設提醒的時機：提醒掛在在追的那一包上（先「/track <名字>」），時機照流程卡的「提醒」那一行"}
        many = len({o["id"] for o in options}) > 1
        for n, o in enumerate(options, 1):
            o.update(n=n, label=(f"「{o['name']}」" if many else "") + o["text"])
        ends = next(((k, w) for k, g in enumerate(self.groups) for w in [tracking.whole(said, g.board.flow, options)] if w), None)
        if ends:                                                    # 說的是整個走完：本來就會說，不設、不叫 AI
            names = list(dict.fromkeys(o["name"] for o in options if o["group"] == ends[0]))
            card = {"said": said, "by": "程式", "found": [ends[1]], "none": tracking.always(self.groups[ends[0]].board.flow, names), "whole": True, "others": [], "more": 0}
            return self._keep(card, options, [ends[1]], [], None)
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
            if chosen["ts"]:
                with self.lock:
                    answer = next((g.board.remind(chosen["id"], chosen["key"], said) for g in self.groups
                                   if any(t.id == chosen["id"] for t in g.board.trackers)), {})
                card["already"] = _hms(answer.get("ts") or chosen["ts"])
        rest = [o for o in options if not o["ts"] and not o["waiting"] and o is not chosen]
        card.update(others=[{"id": o["id"], "key": o["key"], "text": o["label"]} for o in rest[:TRACK_CHOICES_MAX]],
                    more=max(0, len(rest) - TRACK_CHOICES_MAX))
        if got is not None:
            card["hint"] = "；".join(dict.fromkeys(tracking.hint(g.board.flow) for k, g in enumerate(self.groups)
                                                  if any(o["group"] == k for o in options)))
        return self._keep(card, options, found, left, got)

    def pending_ask(self):
        """在等人回的「對嗎？」→ {ask: 那一張的編號, text: 問的那一句（網頁上寫的一樣）}；沒有是 None。"""
        with self.lock:
            card = self.asking
        return {"ask": card["ask"], "text": f"我會在 {card['pick']['text']} 時提醒你。對嗎？"} if card else None

    def unpressed(self):
        """給人看的那一張（ask）還沒有人按 → 程式接在 AI 回覆後面的那一句（AI 常說成「已經設好」，其實按了才開始等；待辦 #111）；一張只說一次，
        按過了、挑到的已經到了、沒有要按的是空的。"""
        with self.lock:
            card, self.shown = self.shown, None
        if card is None:
            return ""
        if card.get("pick"):
            return "提醒還沒開始等：要你在輸入框上面按「對」才會開始" + ("（不是這個時機就點別的）。" if card.get("others") else "。")
        return "提醒還沒開始等：要你在輸入框上面點一個時機才會開始。"

    def answer_ask(self, ask, yes):
        """人打字回了那一張「對嗎？」（第一關認出整句是對或不對，〈role〉）：對＝跟按「對」一樣（remind）；不對＝不設、那一筆記下來，其他還沒到的時機照舊
        給人點。→ {text: 給人看的, events: [網頁要畫的：track 的 answered（關掉或換掉那一張）]}。"""
        with self.lock:
            card = self.asking if self.asking and self.asking["ask"] == ask else None
            if card:
                self.asking = self.shown = None
        if card is None:
            return {"text": "那一張「對嗎？」已經回過了。", "events": []}
        if yes:
            got = self.remind(card["pick"]["id"], card["pick"]["key"], ask)
            text = got.get("problem") or (f"⏰ 好，{card['pick']['text']} 時提醒你。" if "wait" in got
                                          else f"⏰ {card['pick']['text']} 已經到了（{_hms(got['ts'])}）。" if got.get("ts") else "⏰ 好。")
            return {"text": text, "events": [{"channel": "track", "answered": {"ask": ask, "yes": True, "text": text}}]}
        job = self.jobs.load(ask)
        if job:
            job["pressed"].append({"at": time.time(), "answer": "不對"})
            self.jobs.save(job)
        text = "⏰ 好，不設這個時機。" + ("要的話點下面別的時機。" if card.get("others") else "")
        return {"text": text, "events": [{"channel": "track", "answered": {"ask": ask, "yes": False, "text": text,
                                                                           "others": card.get("others") or [], "more": card.get("more", 0)}}]}

    def _keep(self, card, options, found, left, got):
        """存一筆（〈st4r2〉；規劃書第 0 節第 7 條）：固定的欄位。挑到了、還沒到的那一張是在等人回「對嗎？」的（asking）。"""
        jid = self.jobs.new_id()
        card["ask"] = jid
        with self.lock:
            self.asking = card if card.get("pick") and not card.get("already") else None
            self.shown = card if self.asking or (not card.get("pick") and card.get("others")) else None
        if got:
            self.jobs.append(jid, "calls.jsonl", {"role": "hear", "model": got["model"], "system": got["system"], "user": got["user"],
                                                  "response": got["raw"], "error": got["error"], "ms": got["ms"]})
        self.jobs.save({"id": jid, "at": time.time(), "said": card["said"],
                        "options": [{k: o[k] for k in ("n", "group", "id", "name", "key", "text", "words", "ts", "waiting")} for o in options],
                        "found": found, "left": [o["n"] for o in left],
                        "hear": {k: got[k] for k in ("model", "pick", "none", "reason", "ms", "error")} if got else None,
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

    def pushed_state(self):
        """網頁每幾秒讀的推來的事件：{auto（自動推播開著嗎）, watches: [每一個領域的 Watch.view]}。"""
        with self.lock:
            return {"auto": self.auto, "watches": [w.view() for w in self._watches()]}

    def check_state(self):
        """網頁每幾秒讀的定期檢查：{auto（開關開著嗎）, checks: [每一個領域的 Checks.view，多帶 problem（程式出錯）]}。"""
        with self.lock:
            return {"auto": self.check_auto, "checks": [dict(c.view(), problem=c.problem) for c in self.checks]}

    def check_now(self, name):
        """「現在看」（按鈕、「/check now <名字>」）：那一項馬上讀一次 → {ok, item（那一項的 view）} 或 {ok: False, error（有哪幾項）}。"""
        with self.lock:
            for c in self.checks:
                if any(it["name"] == name for it in c.items):
                    self._check(c, force=name)
                    return {"ok": not c.problem, "item": next(x for x in c.view()["items"] if x["name"] == name), "error": c.problem}
            names = [it["name"] for c in self.checks for it in c.items]
            return {"ok": False, "error": f"沒有「{name}」這一項" + (f"（有 {'、'.join(names)}）" if names else "（讀法檔沒有寫定期檢查）")}

    def check_change(self, what, body):
        """定期檢查你加的（③b 後半；網頁「新增一項」、卡片的改、移除、開關與 /check add 都是這裡；程式，不叫 AI）：what 是 options（按鈕）、add（新增或改，
        dry 只核對）、remove、switch；body 帶 domain（沒寫是第一個領域）與各自的參數 → 那一個領域的 Checks 回的結果；沒有定期檢查是 {ok: False, error}。"""
        with self.lock:
            c = next((c for c in self.checks if c.domain == body.get("domain") or not body.get("domain")), None)
            if c is None:
                return {"ok": False, "error": "沒有定期檢查（讀法檔沒有寫 checks 一節）"}
            if what == "options":
                return c.options(str(body.get("thing") or ""), str(body.get("kind") or "now"))
            if what == "add":
                return c.add(body.get("spec"), str(body.get("replace") or ""), bool(body.get("dry")))
            if what == "remove":
                return c.remove(str(body.get("name") or ""))
            if what == "switch":
                return c.switch(str(body.get("name") or ""), bool(body.get("on")))
            raise ValueError(f"沒有 {what} 這個動作")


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


def groups_from(base, root, pushed=None):
    """技能書底下每一份有 track 一節的讀法檔 → [Group]、[寫錯的地方]（讀事件照 events_db、讀網頁照 url）。pushed：推來的事件監看的存檔資料夾——
    給了的話，資料夾裡有推來的事件表的那幾組多一個監看（存在 pushed/<領域>/，自己一條連線）。"""
    got, problems = [], []
    for name, path in api_common.service_files(base).items():
        parts, bad = walker.setup(base, path)
        problems += [f"{os.path.basename(path)}：{b}" for b in bad]
        if parts:
            board = tracking.make(parts, root, walker.Source(parts["db"]), web_get(parts["url"]))
            folder = os.path.dirname(path)
            watcher = (watch.Watch(folder, os.path.join(pushed, os.path.basename(folder)), walker.Source(parts["db"]), parts)
                       if pushed and os.path.isfile(os.path.join(folder, PUSHED_NAME)) else None)
            got.append(Group(board, parts["db"]["window"].total_seconds() / 3600, parts["flow"]["object"], watcher, name))
    return got, problems


def _looker(name):
    """推來的一件程式先查（pushed_ai.gather）：跟人打「/status_check」「/handbook_check」同一支、同一份輸出（自己連資料庫、讀網頁，用完就關）。"""
    from skills_system.scripts import status_check_cmd      # noqa: PLC0415  它把 scripts/ 加進 sys.path，handbook_check_cmd 才 import 得到 _api_common
    from skills_system.scripts import handbook_check_cmd     # noqa: PLC0415

    def look(kind, who):
        return (status_check_cmd if kind == pushed_ai.STATUS else handbook_check_cmd).main([name, who])
    return look


def _no_look(kind, who):
    return f"[ERROR] 沒有接上 {kind}（這個領域沒有讀法檔的服務名稱），沒有查 {who}"


def checks_from(base, root):
    """技能書底下每一份有 checks 一節的讀法檔 → [checks.Checks]（存在 root/<領域>/；網址照讀法檔的 url，env 有設用 env）、[寫錯的地方]。"""
    services, _ = api_common.load_services(base)        # 讀法檔本身寫錯的由 api_query 與完整性檢查說
    got, problems = [], []
    for name, path in api_common.service_files(base).items():
        svc = services.get(name)
        if svc is None or not svc.spec.get("checks"):
            continue
        url, err = api_common.resolve_url(svc)
        if err:
            problems.append(f"{os.path.basename(path)}：{err}")
            continue
        c = checks.Checks(svc, url, os.path.join(root, os.path.basename(os.path.dirname(path))))
        problems += [f"{os.path.basename(path)}：{b}" for b in c.problems]
        got.append(c)
    return got, problems


_service = {}                   # it：網頁伺服器的那一份（service）；agent：登記的那一個（register）


def service():
    """網頁伺服器的那一份（第一次用時照 agent 的技能書與 logs/tracking 建；推來的事件監看存在 logs/pushed、定期檢查存在 logs/checks）。"""
    if "it" not in _service:
        agent = _service["agent"]
        groups, problems = groups_from(agent.base_path, logs_path(agent.script_dir, "tracking"), logs_path(agent.script_dir, PUSHED_DIRNAME))
        found, more = checks_from(agent.base_path, logs_path(agent.script_dir, CHECK_DIRNAME))
        _service["it"] = Service(groups, logs_path(agent.script_dir, REMIND_JOBS_DIRNAME), broken="；".join(problems + more), checks=found,
                                 ai={"chat": ollama.chat, "model": lambda: _service["agent"].model, "down": stopping.model_down},
                                 looks={g.watch.name: _looker(g.service) for g in groups if g.watch is not None},
                                 ai_root=logs_path(agent.script_dir, PUSHED_AI_DIRNAME))
    return _service["it"]


def _heard(said, lines):
    """叫 AI 從程式列的時機挑一個（agent_core/background/hear.py；〈st4r2〉）：用 agent 現在的模型（網頁選的那一個）。"""
    agent = _service["agent"]
    return hear.pick(lambda **kw: agent._timed_chat("hear", **kw), agent.model, said, lines)


def register(agent):
    """在網頁的背景跑的兩個技能（規格寫了 background）登記到 agent（direct.run_background 交給它們），主對話與領域 session 的背景現況、在等人回的
    「對嗎？」（第一關：打字回的對／不對由程式接，〈role〉）、設的提醒還沒有人按時補的那一句（unpressed；flows.run_turn）也從這裡讀。"""
    _service["agent"] = agent
    agent.background_skills.update(track=run_track, remind=run_remind)
    agent.background_status = status_lines
    agent.pending_confirm = pending_confirm
    agent.answer_confirm = answer_confirm
    agent.unpressed = unpressed


def pending_confirm():
    return service().pending_ask()


def answer_confirm(ask, yes):
    return service().answer_ask(ask, yes)


def unpressed():
    return service().unpressed()


def run_track(raw):
    """技能 track（skills_system/tools/track.md）：參數是名字或編號的開頭（引號去掉）→ (給 AI／人看的字：第一行 [PASS]／[ERROR], 網頁的事件)。
    開始了、已經在追的、對到好幾個（網頁列成按鈕，點了才開始）都是 [PASS]；對不到、讀不到是 [ERROR] 附下一步。"""
    target = (raw or "").strip().strip(walker.QUOTES)
    if not target:
        return "[ERROR] 沒有寫要追哪一個：參數寫名字或編號的開頭。", []
    got = service().start(target)
    events = [{"channel": "track", **got}]
    if "started" in got:
        return f"[PASS] 開始追「{got['name']}」：網頁上那一則進度一直更新；做完、結束、出事會另外通知。", events
    if "already" in got:
        return f"[PASS] 已經在追「{got['name']}」了，做完、結束、出事會另外通知。", events
    if "choices" in got:
        rows = "\n".join(f"- {c['text']}" for c in got["choices"]) + (f"\n（還有 {got['more']} 個沒列）" if got["more"] else "")
        return f"[PASS] 「{target}」對到 {len(got['choices']) + got['more']} 個，列成按鈕給使用者點一個（點了才開始追）：\n{rows}", events
    if "problem" in got:
        return f"[ERROR] {got['problem']}。下一步：把這個原因告訴使用者（背景讀不到系統的紀錄，等一下再試）。", events
    return f"[ERROR] {got['none']}。下一步：照使用者說的名字或編號的開頭再試一次；不知道是哪一個就問使用者。", events


def run_remind(raw):
    """技能 remind（skills_system/tools/remind.md）：參數是人的原話（照抄）→ (給 AI／人看的字, 網頁的事件：給人看的那一張，Service.ask)。
    叫 AI 挑之前寫在右欄的那一行也是事件（progress）。有挑到的、沒對到但列了還沒到的時機的都是 [PASS]（等不等由人按）；說的是整個走完的照實說本來就會通知；沒有可以設的時機是 [ERROR]。"""
    said = (raw or "").strip()
    whole = QUOTED.fullmatch(said)
    said = next(x for x in whole.groups() if x is not None).strip() if whole else said
    if not said:
        return "[ERROR] 沒有寫什麼時候提醒：參數寫使用者的原話。", []
    events = []
    card = service().ask(said, _heard, lambda text: events.append({"channel": "progress", "text": text}))
    events.append({"channel": "track", "ask": card})
    pick = card.get("pick")
    if pick and card.get("already"):
        return f"[PASS] 「{pick['text']}」已經到了（{card['already']}），不用等。", events
    if pick:
        return (f"[PASS] 問使用者：「我會在 {pick['text']} 時提醒你。對嗎？」——使用者在輸入框上面按了「對」才開始等"
                f"（{card['by']}挑的；不是這個時機就點下面列的別的）。", events)
    if card.get("whole"):
        return f"[PASS] {card['none']}。", events
    if card.get("others"):
        rows = "\n".join(f"- {o['text']}" for o in card["others"])
        return f"[PASS] {card['none']}；列了還沒到的時機給使用者點一個（點了才開始等）：\n{rows}", events
    return f"[ERROR] {card['none']}。下一步：照實告訴使用者（要先追蹤那一包，或卡上沒有這種時機）。", events


def status_lines():
    """主對話每一輪接在最後的背景現況（〈mc1〉做法 3；prompt.build_state_tail）：在追的、剛走完的每一包（進度那一行，下面還要多久與字的意思，程式寫的）、在等的提醒、
    最近 BACKGROUND_NOTICES 則通知（照說的時間）。沒有在追、沒有通知是 []。"""
    st = service().state()
    lines, notices = [], []
    for t in st["trackings"]:
        lines.append("\n  ".join([f"- {_STATUS.get(t['status'], t['status'])}：{t['line']}"] + (t.get("notes") or [])))    # 同一件，不多算一行
        lines += [f"  - 在等的提醒：{r['text']}" + (f"（原話：{r['said']}）" if r.get("said") else "") for r in t["reminders"] if r["status"] == tracking.WAIT]
        notices += t["notices"]
    notices.sort(key=lambda n: n.get("at") or 0)
    lines += [f"- 通知：{n['text']}" for n in notices[-BACKGROUND_NOTICES:]]
    if st["problem"]:
        lines.append(f"- 背景讀不到：{st['problem']}")
    return lines


_STATUS = {walker.TRACKING: "在追", "done": "走完了", "ended": "結束了", tracking.STOPPED: "停了"}


def action(what, body):
    """網頁的按鈕：start（按鈕帶的編號）、stop（追蹤的編號）、remind 與 unremind（追蹤的編號 id、時機 key；用說的設的再帶那一筆的編號 ask）、
    ai（推來的一件的編號 id：「請 AI 看這一件」）。"""
    if what == "start":
        return service().start(str(body.get("key") or ""))
    if what == "stop":
        return {"ok": service().stop(str(body.get("id") or ""))}
    if what == "remind":
        return service().remind(str(body.get("id") or ""), str(body.get("key") or ""), str(body.get("ask") or ""))
    if what == "unremind":
        return {"ok": service().unremind(str(body.get("id") or ""), str(body.get("key") or ""))}
    if what == "ai":
        return service().want_ai(str(body.get("id") or ""))
    raise ValueError(f"沒有 {what} 這個動作")
