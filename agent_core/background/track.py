"""追蹤放進網頁（規劃書 14.6 第 2 段；框架討論紀錄第 5 節〈st4w〉）：伺服器在背景每 TRACK_TICK_SEC 秒讀一次（agent_core/background/tracking.py 的 Board），
跟對話分開——不用對話的那一把鎖，AI 在回答的時候進度照樣更新、通知照樣出現；進度與通知不寫進 AI 的對話紀錄（每一輪接在最後的背景現況才有）。
開始與用說的設提醒是兩個技能（〈mc1〉：領域資料夾裡的技能檔 skills_system/<領域>/track.md、remind.md，規格寫了 background＝在網頁的背景跑）：對話框的
「/track …」「/remind …」（agent_core/execution/direct.py；你打的那一句與結果寫進對話紀錄）與領域 session 選了它們（交辦）都交給這裡登記的那一段
（register：run_track、run_remind），回給 AI／人看的字與網頁要畫的事件；主對話每一輪接在最後的背景現況也從這裡讀（status_lines）。
按鈕：點對到的那幾個的一個（start）、停止（stop）、點一個還沒到的時機（remind）、取消在等的（unremind）；網頁每 1 秒讀的狀態（state）。
這些按鈕全部是程式，不叫 AI，也不寫進 AI 的對話紀錄。
用說的設提醒（〈st4r2〉；框架討論紀錄第一百次起一個入口、兩個引擎）：remind 的參數（原話）→ Service.ask——候選從兩邊一起列：追蹤的時機與定期檢查可以盯的條件
（checks.Checks.asks：哪一個、數字程式取）；程式先對（tracking.narrow），剩一個就是它；剩好幾個或一個都不剩才叫 AI 從程式列的挑（agent_core/background/hear.py，
用網頁選的模型）；給人看一次，人按了（remind 帶著那一筆的編號）才等或才加進定期檢查（跟用點的新增同一支 Checks.add），原話照抄、到了附上。每一句存一筆
（logs/remind_jobs/<編號>/：選了什麼、為什麼）。
哪個系統、照哪一張卡追只在資料：每個領域的資料夾裡的讀法檔（*.service.json）有 track 一節的那幾份，一份一組（walker.setup）。
定期檢查（agent_core/background/checks.py；框架討論紀錄第八十九次）：讀法檔有 checks 一節的，一份一個（checks_from），同一圈裡排在追蹤之後。
開關在這裡（check_auto：網頁左側「背景」的「定期檢查」）；網頁讀的是 check_state，「現在看」是 check_now（按鈕與「/check now」），你加的新增、改、移除、開關是 check_change。
推來的事件（監看、交給 AI 寫）2026-12-27 收起來（使用者第九十八次：停止發展；doc/收起來的部分.md 第 4 節）。"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.request
from datetime import datetime

from agent_core.background import checks, hear, tracking
from agent_core.retrieval import flowcards, lookup, roster, walker
from agent_core.common.config import (BACKGROUND_NOTICES, CHECK_AUTO, CHECK_DIRNAME, REMIND_JOBS_DIRNAME, TRACK_CHOICES_MAX, TRACK_SHOW_DONE_SEC,
                                      TRACK_TICK_SEC)
from agent_core.common.settings import logs_path
from agent_core.records.jobstore import JobStore
from skills_system.scripts import _api_common as api_common

ASK_ID = re.compile(r"\d{8}_\d{6}(_\d+)?")          # 用說的設提醒那一筆的編號（網頁按的時候帶回來；別的字不收）
CHECK_ID = "check:"                                   # 用說的設、挑到定期檢查的條件：卡片按鈕的 id 是 check:<領域>，key 是那一筆裡第幾個候選
TRACK_KEYS = ("n", "group", "id", "name", "key", "text", "words", "ts", "waiting")                     # 每一句存的那一筆：追蹤的時機存這幾欄
CHECK_KEYS = ("n", "engine", "domain", "id", "key", "thing", "which", "name", "text", "words", "spec", "need")   # 定期檢查的條件存這幾欄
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
    """一組追蹤（一份讀法檔）：board、要說「往前幾小時」的範圍（events_db 的 window_h，小時）、對象叫什麼（流程卡的「對象」）。"""

    def __init__(self, board, hours, thing):
        self.board, self.hours, self.thing = board, hours, thing
        self.resumed = False


class Service:
    """網頁的追蹤：groups 一份讀法檔一組（測試換成假的）；lock 管背景的 tick、開始、停止與讀狀態（不是對話的鎖）；problem 是上一次讀不到的原因，
    broken 是讀法檔寫錯的地方（一直留著）；jobs 是用說的設提醒每一句存一筆的資料夾（〈st4r2〉；原話照那一筆取）；asking 是在等人回「對嗎？」的那一張
    （最新的一張、挑到了、還沒到、還沒按；第一關把打字回的對／不對接到這裡，〈role〉）；shown 是給人看了、要人按、還沒按也還沒說過的那一張（unpressed）。
    checks 是定期檢查（checks_from；一個領域一個），check_auto 是它的開關（出廠是 config 的 CHECK_AUTO）。"""

    def __init__(self, groups, jobs, every=TRACK_TICK_SEC, broken="", checks=(), check_auto=CHECK_AUTO):
        self.groups, self.every, self.lock, self.problem, self.broken = groups, every, threading.Lock(), "", broken
        self.done, self.thread, self.jobs, self.asking, self.shown = threading.Event(), None, JobStore(jobs), None, None
        self.checks, self.check_auto = list(checks), bool(check_auto)
        for c in self.checks:
            c.on = lambda: self.check_auto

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
        {none: 說法} / {problem: 原因}。好幾組都對到時合在一起列。對不到、又有還沒做完的（Board.running）：none 之外多列 choices（還沒做完的，給人點；
        說的是「還沒做完的<對象>」本身的不列——就是在問它們）。以前對不到只回 none：系統自己開的（沒有人送、沒有名字的）對不到名字時，人不知道該追哪一個（待辦 #232）。"""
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
            say = "、".join(missing(target, g.thing, g.hours) for g in self.groups)
            left = [c for g in self.groups if target != walker.RUNNING + g.thing for c in self._guard(g.board.running, g) or []]
            return {"none": say or "沒有設定要追什麼（讀法檔沒有 track 一節）" + (f"：{self.broken}" if self.broken else ""),
                    **({"choices": [{"key": c["key"], "text": walker.choice(c)} for c in left[:TRACK_CHOICES_MAX]],
                        "more": max(0, len(left) - TRACK_CHOICES_MAX)} if left else {})}

    def stop(self, tid):
        with self.lock:
            return any(g.board.stop(tid) for g in self.groups)

    def remind(self, tid, key, ask=""):
        """點了一個時機（〈st4r〉）→ 那一組的 Board.remind：{wait}（開始等）、{said, ts}（已經到了）、{problem}。ask 是用說的設時那一筆的編號
        （〈st4r2〉）：原話照那一筆存的（不收網頁送來的字），人按了什麼記進那一筆。"""
        job = self.jobs.load(ask) if ASK_ID.fullmatch(ask or "") else None
        if tid.startswith(CHECK_ID):
            return self._add(tid, key, ask, job)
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

    def _add(self, tid, key, ask, job):
        """按了條件的那一個（框架討論紀錄第一百次）：照那一筆存的候選（不收網頁送來的字）交給那個領域的 Checks.add——跟用點的新增同一支、同一份 added.json，
        多存人說的那一句（said）→ {added: 名字, say: 程式寫的那一句} 或 {problem}；人按了什麼記進那一筆。"""
        o = next((x for x in (job or {}).get("options") or [] if x.get("engine") == "check" and x.get("id") == tid and str(x.get("n")) == key and x.get("spec")), None)
        c = next((c for c in self.checks if CHECK_ID + c.domain == tid), None)
        if o is None or c is None:
            return {"problem": "找不到這一項：要從用說的那一張卡片上按"}
        with self.lock:
            got = c.add(dict(o["spec"], said=job["said"]))
            if self.asking and self.asking["ask"] == ask:
                self.asking = None
            if self.shown and self.shown["ask"] == ask:
                self.shown = None
        answer = {"added": got["spec"]["name"], "say": got["say"]} if got["ok"] else {"problem": got["error"]}
        job["pressed"].append({"at": time.time(), "id": tid, "key": key, "answer": answer})
        self.jobs.save(job)
        return answer

    def occasions(self):
        """用說的設提醒時可以挑的（〈st4r2〉）：每一組的 Board.asks 合在一起（多帶 group：第幾組）。"""
        with self.lock:
            return [dict(o, group=k) for k, g in enumerate(self.groups) for o in g.board.asks()]

    def ask(self, said, heard, note):
        """remind 的參數（人的原話，〈st4r2〉；框架討論紀錄第一百次起一個入口、兩個引擎）→ 給人看的那一張。候選從兩邊一起列：追蹤的時機（在追的每一包，occasions）與
        定期檢查可以盯的條件（每一個領域的 Checks.asks：只列句子說到的那幾種東西（待辦 #195），哪一個、數字由程式從句子取）。說的是整個走完（tracking.whole，例：「整包做完叫我」）：照實說本來就會通知，不設（card 的 whole）。
        其他的程式先對（tracking.narrow：只認按鈕上的字），剩一個、句子裡讀到的數字也都用上了（_unused）就是它；其他的才叫 heard(said, [每一個候選那一行], [句子裡的數字這些候選都沒用上的]（_unused；
        hear.pick 照實附在清單後面）) → hear.pick 的結果（連不到、回的不能用是 error，當成沒有），叫之前 note(字) 在右欄寫一行；兩邊都沒有可以列的（沒有在追的、句子也沒說到東西）不叫 AI，程式直接說盯不了（接上了定期檢查才有這種，第一百零一次）。
        句子裡像名字的字在追的、名單上都對不到（_lost）：不挑、不叫 AI，照實說名單上沒有、現在有哪些；名單讀不到的說讀不到、原因（card 的 lost；以前對不到就當成沒說是哪一個——
        「amr_07 電量低於 30」名單上沒有 amr_07 就變成全部的車、「WP_0815 第一站做完」說成在追的另一包，第一百零一次）。挑到的時機已經到了：直接說到了幾點（Board.remind，不用按）。挑到的條件：先核對一次（Checks.add 的 dry：程式寫的那一句；
        已經有一樣的照實說）；沒說哪一個的（全部），名單上的每一個另外列成按鈕；要數字的那一種句子裡沒有數字：照實問（need），沒有「對」。
        → {ask: 這一筆的編號, said, by: 程式／AI, found: 程式對到的字, pick: {id, key, text（條件的多帶 say：程式寫的那一句）}（挑到的）, reason（AI 的）, already: 幾點到（挑到的已經到了）,
           need: 還少一個數字（挑到的條件）, none: 沒對到的說法, lost: 對不到的名字, menu: [可以盯的，一種一行]（接上了定期檢查、沒對到時；這一句的條件都沒列也附）,
           others: [{id, key, text}]（挑到時機的：其他還沒到、還沒在等的時機；挑到條件的：沒說哪一個的是名單上的每一個，說了的是其他對到的條件；沒挑到的：兩邊都列；
           最多 TRACK_CHOICES_MAX 個）, more, hint: 通用的說法（叫了 AI、有在追的、挑的不是條件、沒有列可以盯的（menu 的第一行就是它）才附：程式自己對不出來，教人下次用按鈕上的字）}。
        每一句存一筆（jobs/<編號>/job.json：原話、列的候選、程式對到的字、剩下哪幾個、挑的是第幾個、AI 挑的與為什麼、給人看的、人按了什麼、提示與流程卡的版本；
        calls.jsonl：叫 AI 的那一次；規劃書第 0 節第 7 條）。"""
        options = [dict(o, engine="track") for o in self.occasions()]
        conds, bad, lists = [], [], {}
        with self.lock:
            for c in self.checks:
                got, problems, members = c.asks(said, tracking.narrow(said, options)[0])
                conds += got
                bad += problems
                for thing, m in members.items():
                    lists.setdefault(thing, []).extend(m)
        if not options and not self.checks:                          # 沒有在追的、也沒接上定期檢查：沒有可以設的
            return {"said": said, "none": "沒有可以設提醒的時機：提醒掛在在追的那一包上（先「/track <名字>」），時機照流程卡的「提醒」那一行"}
        times = options
        options = times + conds
        many = len({o["id"] for o in times}) > 1
        for n, o in enumerate(options, 1):
            o.update(n=n, label=(f"「{o['name']}」" if many and o["engine"] == "track" else "") + o["text"])
            if o["engine"] == "check":
                o.update(id=CHECK_ID + o["domain"], key=str(n))
        lost = self._lost(said, times, lists)
        if lost:                                                    # 說了名字、哪裡都對不到：照實說，不換成全部或別的那一包
            card = {"said": said, "by": "程式", "found": [], "none": self._lost_text(lost, times, lists, bad), "lost": lost, "others": [], "more": 0}
            return self._keep(card, options, [], [], None)
        ends = next(((k, w) for k, g in enumerate(self.groups) if any(o["group"] == k for o in times)
                     for w in [tracking.whole(said, g.board.flow, options)] if w), None)
        if ends:                                                    # 說的是整個走完：本來就會說，不設、不叫 AI
            names = list(dict.fromkeys(o["name"] for o in times if o["group"] == ends[0]))
            card = {"said": said, "by": "程式", "found": [ends[1]], "none": tracking.always(self.groups[ends[0]].board.flow, names), "whole": True, "others": [], "more": 0}
            return self._keep(card, options, [ends[1]], [], None)
        found, left = tracking.narrow(said, options)
        pool, got, chosen = left or options, None, left[0] if len(left) == 1 and not self._unused(said, found, left) else None
        if chosen is None and pool:                                  # 兩邊都沒有可以列的：不叫 AI（下面照實說盯不了）
            what = "時機" if not conds else "條件" if not times else "時機與條件"
            note(f"⏰ 程式對不出是哪一個（對到的字：{'、'.join(found) or '沒有'}），請 AI 從 {len(pool)} 個{what}裡挑一個…")
            got = heard(said, [_line(o) for o in pool], self._unused(said, found, pool))
            chosen = None if got["pick"] is None else pool[got["pick"]]
        card = {"said": said, "by": "程式" if got is None else "AI", "found": found}
        if got:
            card["reason"] = got["reason"]
        rest_times = [o for o in times if not o["ts"] and not o["waiting"] and o is not chosen]
        rest_conds = [o for o in left if o["engine"] == "check" and o["spec"] and o is not chosen]      # 條件只列對到字的（全部列會是一長串不相關的）
        if chosen is None:
            failed = bool(got and got["error"])
            if not self.checks:
                card["none"] = "卡上可以提醒的時機裡沒有對到你說的" + ("（AI 連不到或回的不能用）" if failed else "")
            else:                                                   # AI 連不到不是盯不了：照樣列按鈕與可以盯的，讓人點
                card["none"] = "程式對不出是哪一個（AI 連不到或回的不能用）" if failed else "現在盯不了你說的這個：可以提醒的時機、可以盯的條件裡都沒有對到"
            rest = rest_times + rest_conds
        elif chosen["engine"] == "track":
            card["pick"] = {"id": chosen["id"], "key": chosen["key"], "text": chosen["label"]}
            if chosen["ts"]:
                with self.lock:
                    answer = next((g.board.remind(chosen["id"], chosen["key"], said) for g in self.groups
                                   if any(t.id == chosen["id"] for t in g.board.trackers)), {})
                card["already"] = _hms(answer.get("ts") or chosen["ts"])
            rest = rest_times
        else:
            c = next(c for c in self.checks if c.domain == chosen["domain"])
            with self.lock:
                dry = c.add(chosen["spec"], dry=True) if chosen["spec"] else None
                each = c.each(chosen) if dry and dry["ok"] and not chosen["which"] else []
            if dry is None:
                card["need"] = f"要盯的是「{chosen['text']}」：還少一個數字（{chosen['need']}），再說一次、帶數字（程式不替你填）"
                rest = []
            elif not dry["ok"]:
                card["none"] = dry["error"]
                rest = []
            else:
                card["pick"] = {"id": chosen["id"], "key": chosen["key"], "text": chosen["label"], "say": dry["say"]}
                for n, o in enumerate(each, len(options) + 1):               # 沒說哪一個：名單上的每一個也存進這一筆（按了照編號找）
                    o.update(n=n, id=CHECK_ID + o["domain"], key=str(n), label=o["text"])
                options += each
                rest = each or rest_conds
        if self.checks and chosen is None:                           # 都沒對到：照實說現在盯不了，列可以盯的（這一句的條件都沒列也附）
            card["menu"] = self._menu(bool(times))
        card.update(others=[{"id": o["id"], "key": o["key"], "text": o["label"]} for o in rest[:TRACK_CHOICES_MAX]],
                    more=max(0, len(rest) - TRACK_CHOICES_MAX))
        hint = "；".join(dict.fromkeys(tracking.hint(g.board.flow) for k, g in enumerate(self.groups) if any(o["group"] == k for o in times)))
        if got is not None and hint and "menu" not in card and (chosen is None or chosen["engine"] == "track"):   # 挑到條件的不教時機的字；列了可以盯的，第一行就是它
            card["hint"] = hint
        return self._keep(card, options, found, left, got, chosen)

    @staticmethod
    def _unused(said, found, opts):
        """句子裡讀到的數字（roster.numbers；對到的字裡的不算）opts 每一個都沒用上的值（待辦 #197）：條件用了哪一個記在候選的 uses（低於多少、幾分鐘填的那一個），時機一個都不用。
        程式對到剩一個、還有沒用上的，不替人挑（「amr_07 的 <欄位> 超過 90」只剩「amr_07 的 <欄位> 變了」：90 沒用到，不當成同一件）；交給 AI 時照實附上（hear.pick 的 unused）——
        以前只交清單，兩個模型都把「超過 90」挑成「變了」（第一百零四次）。"""
        return [v for v, _, _ in roster.numbers(said, drop=roster.said(said, found).values()) if all(o.get("uses") != v for o in opts)]

    @staticmethod
    def _lost(said, times, lists):
        """句子裡像名字的字（lookup.names：英文加數字，跟第一關認名字同一條）在追的時機（包的名字、編號、按鈕上的字）與定期檢查的名單（每一種東西的編號、名字）都對不到的
        ——對得到跟定期檢查、追蹤對名字同一條（roster.said：整個名字，或名字的開頭一段——只說「S2」對得到「S2 模擬：三站」；只說了前面幾個字的編號不算：o-1 不是 o-12；待辦 #197）。"""
        known = [w for o in times for w in (o["name"], o["id"], *o["words"])] + [w for m in lists.values() for key, _, words in m for w in (key, *words)]
        hit = ["".join(p.split()).casefold() for p in roster.said(said, known).values()]
        return [w for w in lookup.names(said) if not any(w.casefold() in p for p in hit)]

    def _lost_text(self, lost, times, lists, bad):
        """對不到的名字給人看的那一句：名單讀不到的照實說讀不到、原因（不知道是不是說錯）；讀得到的說名單上沒有、現在有哪些。"""
        words = "、".join(f"「{w}」" for w in lost)
        if bad:
            return f"讀不到名單，對不出{words}是哪一個（{'；'.join(bad)}）"
        tracked = "、".join(dict.fromkeys(f"「{o['name']}」" for o in times))
        have = ([f"在追的：{tracked}"] if times else []) + [f"{thing}：{roster.shown([who for _, who, _ in m])}" for thing, m in lists.items()]
        return f"名單上沒有{words}（現在有——{'；'.join(have)}）：照名單上的名字再說一次" + ("" if self.checks else "；還沒追的要先追蹤（/track <名字>）")

    def _menu(self, tracked):
        """盯不了的時候列可以盯的（一種一行）：追蹤的時機照卡（沒有在追的寫要先追蹤）、定期檢查每一種東西看得到的（Checks.menu）。"""
        out = [f"在追的工作：{tracking.hint(g.board.flow)}" + ("" if tracked else "（要先追蹤那一包：/track <名字>）") for g in self.groups]
        with self.lock:
            out += [f"定期檢查——{line}" for c in self.checks for line in c.menu()]
        return out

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
        if card.get("pick", {}).get("id", "").startswith(CHECK_ID):
            return "定期檢查還沒加：要你在輸入框上面按「對」才會開始" + ("（不是這個就點別的）。" if card.get("others") else "。")
        if card.get("pick"):
            return "提醒還沒開始等：要你在輸入框上面按「對」才會開始" + ("（不是這個時機就點別的）。" if card.get("others") else "。")
        if any(o["id"].startswith(CHECK_ID) for o in card.get("others") or []):
            return "還沒開始：要你在輸入框上面點一個才會開始。"
        return "提醒還沒開始等：要你在輸入框上面點一個時機才會開始。"

    def answer_ask(self, ask, yes):
        """人打字回了那一張「對嗎？」（第一關，〈role〉）：yes 是 True＝跟按「對」一樣（remind）；False（手冊的「不對」）＝不設那個時機、那一筆記下來，
        其他還沒到的時機照舊給人點；None（對不對站判成不對、說了別的，框架討論紀錄第一百一十一次）＝整張取消、別的時機也不列，那一筆記「取消」。
        → {text: 給人看的, events: [網頁要畫的：track 的 answered（關掉或換掉那一張）]}。"""
        with self.lock:
            card = self.asking if self.asking and self.asking["ask"] == ask else None
            if card:
                self.asking = self.shown = None
        if card is None:
            return {"text": "那一張「對嗎？」已經回過了。", "events": []}
        if yes:
            got = self.remind(card["pick"]["id"], card["pick"]["key"], ask)
            text = got.get("problem") or (f"⏰ 好，{card['pick']['text']} 時提醒你。" if "wait" in got
                                          else f"⏰ 好，加了定期檢查「{got['added']}」：{got['say']}。" if "added" in got
                                          else f"⏰ {card['pick']['text']} 已經到了（{_hms(got['ts'])}）。" if got.get("ts") else "⏰ 好。")
            return {"text": text, "events": [{"channel": "track", "answered": {"ask": ask, "yes": True, "text": text}}]}
        job = self.jobs.load(ask)
        if job:
            job["pressed"].append({"at": time.time(), "answer": "取消" if yes is None else "不對"})
            self.jobs.save(job)
        if yes is None:                                             # 整張收掉：沒有別的時機可以點（網頁 answerAsk 照 others 是空的關掉）
            text = ("⏰ 剛剛那一項定期檢查沒有加" if card["pick"]["id"].startswith(CHECK_ID) else "⏰ 剛剛的提醒沒有設") + "（那一張收起來了）；要的話再說一次。"
            return {"text": text, "events": [{"channel": "track", "answered": {"ask": ask, "yes": False, "text": text, "others": [], "more": 0}}]}
        text = ("⏰ 好，不加這一項。" if card["pick"]["id"].startswith(CHECK_ID) else "⏰ 好，不設這個時機。") \
            + ("要的話點下面別的。" if card.get("others") and card["pick"]["id"].startswith(CHECK_ID) else "要的話點下面別的時機。" if card.get("others") else "")
        return {"text": text, "events": [{"channel": "track", "answered": {"ask": ask, "yes": False, "text": text,
                                                                           "others": card.get("others") or [], "more": card.get("more", 0)}}]}

    def _keep(self, card, options, found, left, got, chosen=None):
        """存一筆（〈st4r2〉；規劃書第 0 節第 7 條）：固定的欄位（chosen：程式或 AI 最後挑的是第幾個，還少數字的、已經有的也記）。挑到了、還沒到的那一張是在等人回「對嗎？」的（asking）。"""
        jid = self.jobs.new_id()
        card["ask"] = jid
        with self.lock:
            self.asking = card if card.get("pick") and not card.get("already") else None
            self.shown = card if self.asking or (not card.get("pick") and card.get("others")) else None
        if got:
            self.jobs.append(jid, "calls.jsonl", {"role": "hear", "model": got["model"], "system": got["system"], "user": got["user"],
                                                  "response": got["raw"], "error": got["error"], "ms": got["ms"]})
        self.jobs.save({"id": jid, "at": time.time(), "said": card["said"],
                        "options": [{k: o.get(k) for k in (CHECK_KEYS if o.get("engine") == "check" else TRACK_KEYS)} for o in options],
                        "found": found, "left": [o["n"] for o in left], "chosen": chosen["n"] if chosen else None,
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
    """給 AI 看的一個候選（〈st4r2〉）：時機寫「名字」那個時機（已經到了、在等了照寫）——名字一定寫（人說的是不是這一包要對得到）；
    定期檢查的條件寫「條件：」開頭（框架討論紀錄第一百次，提示照這個分兩種）。"""
    if o.get("engine") == "check":
        return f"條件：{o['text']}"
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
    for path in api_common.service_files(base).values():
        parts, bad = walker.setup(base, path)
        problems += [f"{os.path.basename(path)}：{b}" for b in bad]
        if parts:
            board = tracking.make(parts, root, walker.Source(parts["db"]), web_get(parts["url"]))
            got.append(Group(board, parts["db"]["window"].total_seconds() / 3600, parts["flow"]["object"]))
    return got, problems


def checks_from(base, root):
    """技能書底下每一份有 checks 一節的讀法檔 → [checks.Checks]（存在 root/<領域>/；網址照讀法檔的 url，env 有設用 env；記了某一種事件那一種讀事件照同一份的 events_db、
    說到什麼照資料地圖〈事件〉的關係——walker.setup，讀法檔沒有 track 一節或事件資料庫的沒有這一種）、[寫錯的地方]。"""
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
        parts, _ = walker.setup(base, path)            # 寫錯的由追蹤那一邊（groups_from）說
        events = {"source": walker.Source(parts["db"]), "links": flowcards.related(parts["flow"], parts["maps"])[0], "words": parts["events"]} if parts else None
        c = checks.Checks(svc, url, os.path.join(root, os.path.basename(os.path.dirname(path))), events=events)
        problems += [f"{os.path.basename(path)}：{b}" for b in c.problems]
        got.append(c)
    return got, problems


_service = {}                   # it：網頁伺服器的那一份（service）；agent：登記的那一個（register）


def service():
    """網頁伺服器的那一份（第一次用時照 agent 的技能書與 logs/tracking 建；定期檢查存在 logs/checks）。"""
    if "it" not in _service:
        agent = _service["agent"]
        groups, problems = groups_from(agent.base_path, logs_path(agent.script_dir, "tracking"))
        found, more = checks_from(agent.base_path, logs_path(agent.script_dir, CHECK_DIRNAME))
        _service["it"] = Service(groups, logs_path(agent.script_dir, REMIND_JOBS_DIRNAME), broken="；".join(problems + more), checks=found)
    return _service["it"]


def _heard(said, lines, unused):
    """叫 AI 從程式列的時機挑一個（agent_core/background/hear.py；〈st4r2〉）：用 agent 現在的模型（網頁選的那一個）；unused 是句子裡的數字清單上都沒用上的（Service._unused）。"""
    agent = _service["agent"]
    return hear.pick(lambda **kw: agent._timed_chat("hear", **kw), agent.model, said, lines, unused)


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


def missing(target, thing, hours):
    """對不到的那一句（Service.start 的 none；評測的假 track 照這一支，evals/chat/scenarios.py）：說的是「還沒做完的<對象>」本身的是現在沒有。"""
    return f"現在沒有{target}" if target == walker.RUNNING + thing else f"往前 {hours:g} 小時的紀錄裡，沒有名字或編號對得到「{target}」的{thing}"


def told(target, got):
    """Service.start 的回應 → 給 AI／人看的字（第一行 [PASS]／[ERROR]；評測的假 track 照這一支）：開始了、已經在追的、對到好幾個（網頁列成按鈕，點了才開始）
    都是 [PASS]；讀不到、對不到是 [ERROR] 附下一步——對不到又有還沒做完的（none 與 choices 都有），照實說對不到，再寫還沒做完的列成了按鈕（不替人挑）。"""
    listed = got.get("choices") or []
    rows = "\n".join(f"- {c['text']}" for c in listed) + (f"\n（還有 {got['more']} 個沒列）" if got.get("more") else "")
    if "started" in got:
        return f"[PASS] 開始追「{got['name']}」：網頁上那一則進度一直更新；做完、結束、出事會另外通知。"
    if "already" in got:
        return f"[PASS] 已經在追「{got['name']}」了，做完、結束、出事會另外通知。"
    if "problem" in got:
        return f"[ERROR] {got['problem']}。下一步：把這個原因告訴使用者（背景讀不到系統的紀錄，等一下再試）。"
    if "none" in got:
        left = (f"還沒做完的有 {len(listed) + (got.get('more') or 0)} 個，列成按鈕給使用者點一個（點了才開始追；不知道是不是其中一個就問使用者，不要替使用者挑）：\n{rows}\n"
                if listed else "")
        return f"[ERROR] {got['none']}。{left}下一步：照使用者說的名字或編號的開頭再試一次；不知道是哪一個就問使用者。"
    return f"[PASS] 「{target}」對到 {len(listed) + (got.get('more') or 0)} 個，列成按鈕給使用者點一個（點了才開始追）：\n{rows}"


def run_track(raw):
    """技能 track（skills_system/<領域>/track.md）：參數是名字或編號的開頭（引號去掉）→ (給 AI／人看的字：told, 網頁的事件)。"""
    target = (raw or "").strip().strip(walker.QUOTES)
    if not target:
        return "[ERROR] 沒有寫要追哪一個：參數寫名字或編號的開頭。", []
    got = service().start(target)
    return told(target, got), [{"channel": "track", **got}]


def run_remind(raw, svc=None, heard=None):
    """技能 remind（skills_system/<領域>/remind.md）：參數是人的原話（照抄）→ (給 AI／人看的字, 網頁的事件：給人看的那一張，Service.ask)。
    svc、heard：照哪一份背景、怎麼叫 AI 挑（沒給是網頁伺服器的那一份與 _heard；評測的假 remind 給它自己建的，evals/chat/scenarios.py——字照這一支）。
    叫 AI 挑之前寫在右欄的那一行也是事件（progress）。有挑到的（時機或條件）、還少一個數字的、沒對到但列了按鈕的都是 [PASS]（等不等、加不加由人按）；說的是整個走完的
    照實說本來就會通知；沒有可以設的是 [ERROR]（都沒對到的附上可以盯的）。"""
    said = (raw or "").strip()
    whole = QUOTED.fullmatch(said)
    said = next(x for x in whole.groups() if x is not None).strip() if whole else said
    if not said:
        return "[ERROR] 沒有寫什麼時候提醒：參數寫使用者的原話。", []
    events = []
    card = (svc or service()).ask(said, heard or _heard, lambda text: events.append({"channel": "progress", "text": text}))
    events.append({"channel": "track", "ask": card})
    pick = card.get("pick")
    if pick and pick["id"].startswith(CHECK_ID):
        return (f"[PASS] 問使用者：「我會在 {pick['text']} 時提醒你。對嗎？」——使用者在輸入框上面按了「對」才加進定期檢查"
                f"（{card['by']}挑的；程式寫的：{pick['say']}；不是這個就點下面列的別的）。", events)
    if pick and card.get("already"):
        return f"[PASS] 「{pick['text']}」已經到了（{card['already']}），不用等。", events
    if pick:
        return (f"[PASS] 問使用者：「我會在 {pick['text']} 時提醒你。對嗎？」——使用者在輸入框上面按了「對」才開始等"
                f"（{card['by']}挑的；不是這個時機就點下面列的別的）。", events)
    if card.get("need"):
        return f"[PASS] {card['need']}。", events
    if card.get("whole"):
        return f"[PASS] {card['none']}。", events
    menu = "".join(f"\n- {x}" for x in card.get("menu") or [])
    if card.get("others"):
        rows = "\n".join(f"- {o['text']}" for o in card["others"])
        if menu:
            return f"[PASS] {card['none']}；列了按鈕給使用者點一個（點了才開始）：\n{rows}\n可以盯的：{menu}", events
        return f"[PASS] {card['none']}；列了還沒到的時機給使用者點一個（點了才開始等）：\n{rows}", events
    if menu:
        return f"[ERROR] {card['none']}。下一步：照實告訴使用者現在盯不了，可以盯的是：{menu}", events
    return f"[ERROR] {card['none']}。下一步：照實告訴使用者。", events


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
