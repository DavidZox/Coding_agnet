"""推來的事件監看（框架討論紀錄第八十三～八十八次；推來的事件的第 3 段）：系統記了 WARN、ERROR，程式照推來的事件表（Excel，人改）判算不算推來，
把說到同一台車、同一個工作包或同一個站的合成一件，網頁一件一則（開關開著才在對話裡出）。全部是程式，不叫 AI（第 4 段才叫）。

- 讀：照編號往後讀（跟追蹤同一個讀法：walker.Source 的 after＝eventdb.catch_up，不漏、不重複）；第一次從現在最後一號開始（之前的不算）；讀到哪存在
  state.json，重新開接著讀。讀到的那一號不在了或換了（資料庫重建或還原過，框架討論紀錄第 5 節〈st4d〉）說一次，從新的資料庫往前看的範圍的第一筆接著讀，
  時間不比讀過的那一筆新的不算（還原回來的舊紀錄不再推一次）。
- 對：pushtable.match（寫錯的列不算）；啟用「是」的會開一件，「否」只附上（同一件事時）或只算次數。每一列今天推來幾次、最後一次（照代碼與條件記，
  Excel 插了列也不會跑掉；本機的日期換了歸零）。
- 走過的紀錄：流程卡寫到的那幾種（flowcards.say_of：步驟、結束、暫停、一輪的結束；不管等級）照讀到的順序記在記憶裡（最多 TRAIL_MAX 筆，不存檔：重新開從新讀到的記起）；
  交給 AI 時照它找這一件說到的車手上的那一包、附上那幾包走過的紀錄（pushed_ai.snapshot；框架討論紀錄第九十七次）。
- 東西：照資料地圖〈事件〉的關係（flowcards.related）連到哪一節的值都算；流程卡「重複」那一節的值（例：工作項）換成它的「對象」（例：工作包）——
  同一筆同時帶著兩個時學起來（學到時已經開著的件也補上）；逗號分開的清單拆開。名字照流程卡的「名字」（送出那一筆）。
- 合成一件（每一次併進去都記為什麼）：① 壓住：開著的一件裡有一筆的「壓住」寫到這一筆（Excel 那一欄，寫法同手冊的適用）；② 同一個東西：
  最後一筆在 merge 秒內，或那個東西是這一件裡還沒結束的對象，或在定期檢查的清單上出現過（這一件結束之前都算；車斷線很久、中間沒有別的紀錄時，
  回來那一筆才不會另開一件，待辦 #188）（同時對到兩件以上，後開的併進先開的）；③ 這一筆沒有東西：同一個部分（字典的 part）、
  merge 秒內；④ 同時同一種：wait 秒內開的、開的那一筆是表上同一列；⑤ 都沒有：「是」開新的一件，「否」先放著，之後 merge 秒內開的一件有同一個東西就拉進去。
- 結束：一件裡的對象都結束了（流程卡的最後一步與「結束」那幾種）、之後 merge 秒沒有新的 → 結束；quiet 秒沒有新的 → 收起來（還沒結束的照實寫）。
  定期檢查的清單（checks.Checks.listed，例：調度系統的「要人處理」）上出現過它說到的東西、後來讀到都不在了（車恢復、處置完了）→ 跟對象都結束一樣，
  之後 merge 秒沒有新的才結束（讓跟著記的那幾筆先合進來：調度系統在車回來 10 秒後才記「回來、當成做完」；中間又列上去就不算不在；待辦 #185）；
  清單上從來沒有它的東西的照上面。
- 通知：程式看到第一筆之後等 wait 秒出第一則，之後內容變了、離上一則至少 update 秒才更新（Alertmanager 的 group_wait、group_interval；參考資料 R167）；
  網頁對話照通知的那一版畫（told），頁面看現在的。開關（on）關著不出——照樣讀、照樣合；打開時不補發，只說一次關著的時候來了幾件。
- 排優先：有 ERROR 的、系統層（開的那一筆沒有東西）、有「要人處理」的列、開得早的；對話裡開著的照排優先最多 chat 件（後來的 ERROR 擠掉排在最後的；
  同一級的照開的先後，不會跳來跳去），其他算在 more。
- 交給 AI 寫（第 4 段之 ④a，框架討論紀錄第九十四次；agent_core/background/pushed_ai.py）：一則通知出去時卡片上有還沒問過的題目 → 排一次（jobs，track.Service
  拿去背景另一條線做）：只排新出現的題目（同一題不排第二次）；開著的照排優先前 ai 件問 AI，其他只查（AI 還沒看；按「請 AI 看這一件」want_ai 才問，
  沒過核對、叫不到模型的也是按了才再問）。
  做好的記在那一件的 ai（每一題的狀態、每一次查的與 AI 寫的），卡片本身（render）不變、通知不等它。
- 存：root/state.json（讀到哪、今天的次數、學到的、開著的與今天結束的每一件；變了才寫），結束、收起來、併進別的的一件另外寫進 root/<日期>.jsonl
  （每一筆、為什麼合在一起）。
秒數與上限在 config.py（PUSHED_*，網頁「系統參數」），開關是 AGENT_PUSHED_AUTO（網頁左側「背景」）。"""
import hashlib
import json
from collections import deque
import os
import re
import time
from datetime import datetime

from . import pushed_ai
from ..domain_session import playbook
from ..retrieval import flowcards, pushtable
from ..common.config import PUSHED_AI_MAX, PUSHED_CHAT_MAX, PUSHED_MERGE_SEC, PUSHED_NAME, PUSHED_QUIET_SEC, PUSHED_UPDATE_SEC, PUSHED_WAIT_SEC

OPEN, ENDED, CLOSED, MERGED = "open", "ended", "closed", "merged"     # 一件：開著、結束（對象都結束了）、收起來（太久沒有新的）、併進別的一件
LEARN_MAX = 5000            # 學起來的（工作項是哪一包、名字、結束了的對象）最多留幾個：舊的先丟
LINES_MAX = 20              # 要說一次的（開關打開、資料庫重建）留最近幾行
TRAIL_MAX = 500             # 走過的紀錄（流程卡寫到的那幾種）在記憶裡最多留幾筆：舊的先丟
NO_RECORD = "紀錄沒寫"       # 白話、問題裡的 {欄位} 那一筆沒有
_CJK_GAP = re.compile(r"(?<=[」\u3400-\u9fff]) (?=[「\u3400-\u9fff])")   # 填好的字裡兩邊都是中文（含「」）的空格：Excel 寫「{欄位} 晚了」，值是「名字」時不留空


def _t(ts):
    return datetime.fromisoformat(ts).timestamp()


def _hms(t):
    return datetime.fromtimestamp(t).strftime("%H:%M:%S")


def _day(t):
    return datetime.fromtimestamp(t).strftime("%Y%m%d")


def _cap(d):
    while len(d) > LEARN_MAX:
        d.pop(next(iter(d)))


def key(row):
    """表上的一列 → 記次數、比「同一種」用的鍵（代碼與條件；Excel 插了列、換了順序也一樣）。"""
    return f"{row['code']} {row['cond']}".strip()


def _words(*parts):
    """幾段字接成一句：中間空一格，「」旁邊不空（工作包「名字」完成）。"""
    out = ""
    for p in (str(x) for x in parts if x):
        out += p if not out or out.endswith("」") or p.startswith("「") else " " + p
    return out


class Watch:
    """一個領域的推來的事件監看。folder：領域的資料夾（推來的事件表在這裡，每一圈看檔案改了沒、改了重新讀）；root：存檔的資料夾；
    source：讀事件（walker.Source 或重播用的：latest()、upto(編號)、after(編號) → (紀錄, 最後一號)）；parts：walker.setup 的結果（flow、maps、events）；
    on()：開關開著嗎（第一圈才開始問：網頁的背景建好之後由 track.Service 接上它的開關）；clock：時鐘（重播時換掉）；nums：秒數與上限（merge、wait、update、
    quiet、chat；測試換掉）。problem：上一次讀不到的原因（Service 寫）。listed()：定期檢查的清單上現在說到的東西 {(節, 值): 那一項的名字} 與最後一次讀到的時間
    （checks.Checks.listed；同一個領域有定期檢查時由 track.Service 接上，待辦 #185）。wake(東西)：一件開了或多了東西時，定期檢查你加的、勾了「系統推來時」的那幾項
    馬上看一次，回寫進這一件的字（checks.Checks.wake；同樣由 track.Service 接上；③b 後半）。jobs：要交給 AI 寫（或只查）的那幾次（pushed_ai；track.Service 每一圈拿走，
    做好了叫 ai_done）。"""

    def __init__(self, folder, root, source, parts, on=lambda: False, clock=time.time, nums=None, listed=lambda: ({}, 0), wake=lambda things: []):
        self.folder, self.root, self.source, self.on, self.clock, self.listed, self.wake = folder, root, source, on, clock, listed, wake
        self.name = os.path.basename(folder.rstrip("/"))
        self.flow, self.events = parts["flow"], parts["events"]
        self.links = flowcards.related(self.flow, parts["maps"])[0]
        self.nums = {"merge": PUSHED_MERGE_SEC, "wait": PUSHED_WAIT_SEC, "update": PUSHED_UPDATE_SEC, "quiet": PUSHED_QUIET_SEC,
                     "chat": PUSHED_CHAT_MAX, "ai": PUSHED_AI_MAX, **(nums or {})}
        last_step = self.flow["steps"][-1]
        self.ends = {**{c: last_step["say"] for c in last_step["codes"]}, **self.flow["ends"]}     # 對象結束的代碼 → 說法
        self.table, self.mtime, self.problem, self.loose, self.saved, self.was_on, self.jobs = None, None, "", [], None, None, []
        self.trail = deque(maxlen=TRAIL_MAX)            # 走過的紀錄：{id, t, code, say（卡寫的說法）, fields, values（照地圖連到的 {節: [值]}）}
        loaded = self._load()
        self.resumed = loaded is not None
        self.state = loaded or {"last": None, "last_ts": None, "off_since": None, "day": _day(self.clock()), "counts": {},
                                "items": {}, "names": {}, "ended": {}, "incidents": [], "lines": [], "seq": 0}
        for inc in self.state["incidents"]:             # 重新開：上一次排著、還沒做好的沒有了，那幾題當成還沒問（按「請 AI 看這一件」再問）
            asks = (inc.get("ai") or {}).get("asks", {})
            asks.update({a: pushed_ai.WAIT for a, s in asks.items() if s == pushed_ai.QUEUED})

    # ---- 一圈 ----
    def tick(self):
        """讀一次：新的紀錄一筆一筆對、合；之後看結束、收起來、該不該通知；存檔。讀不到（資料庫斷了）照樣看結束與通知，存完再往外拋。"""
        now = self.clock()
        self._reload()
        self._switch(now)
        failed = None
        try:
            rows = self._read()
        except Exception as e:     # noqa: BLE001  讀不到：結束與通知照樣看，存完再拋
            rows, failed = [], e
        for r in rows:
            self._row(r)
        self._settle(now)
        self._notify(now)
        self._new_day(now)
        self._save()
        if failed is not None:
            raise failed

    def _reload(self):
        path = os.path.join(self.folder, PUSHED_NAME)
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            self.table, self.mtime = None, None
            return
        if mtime != self.mtime:
            table = pushtable.load(self.folder)
            if table is not None and table["rows"]:
                self.table = table
            self.mtime = mtime

    def _read(self):
        st, since = self.state, None
        if st["last"] is None:                      # 第一次：從現在最後一號開始，之前的不算
            st["last"] = self.source.latest()
            return []
        if st["last_ts"]:
            got = self.source.upto(st["last"])
            if got is not None and (got["id"] != st["last"] or _t(got["ts"]) != _t(st["last_ts"])):
                self._line(f"⚠ 事件資料庫重建或還原過（讀到的第 {st['last']} 號已經不是原來那一筆）：從新的資料庫往前看的範圍接著讀，"
                           f"時間不比 {_hms(_t(st['last_ts']))} 新的不再算")
                since, st["last"] = _t(st["last_ts"]), 0
        rows, last = self.source.after(st["last"])
        if rows:
            st["last"], st["last_ts"] = last, rows[-1]["ts"]
        return [r for r in rows if _t(r["ts"]) > since] if since is not None else rows

    # ---- 一筆 ----
    def _values(self, r):
        """一筆紀錄 → {節: [值]}（照地圖的關係；名字那一格不算；逗號分開的拆開）。"""
        label, fields, out = self.flow["label"], r.get("fields") or {}, {}
        for f, node in self.links(r["code"]):
            if label and r["code"] == label[0] and f == label[1]:
                continue
            for v in str(fields.get(f) or "").split(","):
                v = v.strip()
                if v and v != "-":
                    out.setdefault(node, [])
                    if v not in out[node]:
                        out[node].append(v)
        return out

    def _learn(self, r, values):
        """學起來：工作項是哪一包（學到時開著的件補上那一包）、工作包的名字、結束了的工作包（開著的件記下怎麼結束）。"""
        st, obj, rep, label = self.state, self.flow["object"], self.flow["repeat"], self.flow["label"]
        if values.get(obj) and values.get(rep):
            for item in values[rep]:
                st["items"][item] = values[obj][0]
                for inc in self._open():
                    if [rep, item] in inc["things"]:
                        self._add_thing(inc, [obj, values[obj][0]])
            _cap(st["items"])
        if label and r["code"] == label[0] and (r.get("fields") or {}).get(label[1]) and values.get(obj):
            st["names"][values[obj][0]] = str(r["fields"][label[1]])
            _cap(st["names"])
        say = self.ends.get(r["code"])
        if say:
            for k in values.get(obj, []):
                end = {"code": r["code"], "say": say, "t": _t(r["ts"])}
                st["ended"][k] = end
                _cap(st["ended"])
                for inc in self._open():
                    if k in inc["objects"] and inc["objects"][k] is None:
                        inc["objects"][k] = end
                        inc["quiet"] = max(inc["quiet"], end["t"])

    def _things(self, values):
        """東西：[[節, 值]]；「重複」那一節的值換成學到的「對象」。"""
        obj, rep, out = self.flow["object"], self.flow["repeat"], []
        for node, vs in values.items():
            for v in vs:
                th = [obj, self.state["items"][v]] if node == rep and v in self.state["items"] else [node, v]
                if th not in out:
                    out.append(th)
        return out

    def _row(self, r):
        values = self._values(r)
        self._learn(r, values)
        say = flowcards.say_of(self.flow, r["code"], r.get("fields") or {})
        if say is not None:
            self.trail.append({"id": r["id"], "t": _t(r["ts"]), "code": r["code"], "say": say, "fields": r.get("fields") or {}, "values": values})
        if str(r.get("level", "")).upper() not in pushtable.LEVELS:
            return
        hit = pushtable.match(self.table, r["code"], r.get("fields") or {})
        if hit is None:
            return
        c = self.state["counts"].setdefault(key(hit), [0, None])
        c[0], c[1] = c[0] + 1, r["ts"]
        row = {"id": r["id"], "ts": r["ts"], "t": _t(r["ts"]), "code": r["code"], "level": str(r["level"]).upper(), "key": key(hit), "on": hit["on"],
               "fields": r.get("fields") or {}, "things": self._things(values), "part": (self.events.get(r["code"]) or {}).get("part", ""),
               "plain": hit.get("plain") or r["code"], "ask": hit["ask"] if hit["on"] else "", "need": bool(hit.get("need")), "press": hit.get("press") or []}
        inc, why = self._find(row)
        if inc is not None:
            self._join(inc, row, why)
        elif row["on"]:
            self._start(row)
        else:
            self.loose = [x for x in self.loose if row["t"] - x["t"] <= self.nums["merge"]] + [row]

    def _open(self):
        return [i for i in self.state["incidents"] if i["status"] == OPEN]

    def _find(self, row):
        """照順序（壓住、同一個東西、沒有東西的同一部分、同時同一種）找要併進去的那一件 → (那一件, 為什麼)；都沒有 → (None, None)。"""
        merge, opens = self.nums["merge"], self._open()
        for inc in opens:                                                       # ① 壓住
            for s in inc["rows"]:
                if any(p["code"] == row["code"] and all(playbook._hit(str(row["fields"].get(k, "")), v) for k, v in p["where"].items())
                       for p in s["press"]):
                    return inc, f"被 {s['code']}（{_hms(s['t'])}）壓住"
        hits = []
        for inc in opens:                                                       # ② 同一個東西
            shared = [th for th in row["things"] if th in inc["things"]]
            near = row["t"] - inc["last"] <= merge
            waiting = [th for th in shared if th[0] == self.flow["object"] and inc["objects"].get(th[1], False) is None]
            mark = inc.get("listed") or {}
            listed = [th for th in shared if th in mark.get("things", [])]     # 清單上出現過的：這一件結束之前都當成還沒結束（#188）
            if shared and (near or waiting or listed):
                hits.append((inc, shared, "" if near or waiting else f"（在「{mark['label']}」的清單上出現過）"))
        if hits:
            target, shared, why = hits[0]
            for other, more, _ in hits[1:]:
                self._absorb(target, other, f"{row['code']}（{_hms(row['t'])}）同時說到 {self._say_things(shared)} 與 {self._say_things(more)}")
            return target, f"同一個{self._say_things(shared)}{why}"
        if not row["things"]:                                                   # ③ 沒有東西：同一個部分、差不多同時
            for inc in opens:
                near = [s for s in inc["rows"] if s["part"] == row["part"] and abs(row["t"] - s["t"]) <= merge]
                if row["part"] and near:
                    return inc, f"同一部分（{row['part']}）、{max(0.0, row['t'] - near[-1]['t']):.0f} 秒內"
            return None, None
        for inc in opens:                                                       # ④ 同時同一種
            first = inc["rows"][0]
            if first["key"] == row["key"] and first["things"] and 0 <= row["t"] - first["t"] <= self.nums["wait"]:
                return inc, f"同時同一種（{row['code']}，{row['t'] - first['t']:.0f} 秒內）"
        return None, None

    def _say_things(self, things):
        return "、".join(_words(node, self.name_of(node, v)) for node, v in things)

    def name_of(self, node, value):
        """工作包照名字（沒學到寫編號的前 8 個字）；工作項的編號也只寫前 8 個字；其他照原樣（定期檢查寫東西也用它，track.Service 接上）。"""
        if node == self.flow["object"]:
            name = self.state["names"].get(value)
            return f"「{name}」" if name else value[:8]
        return value[:8] if node == self.flow["repeat"] else value

    def _start(self, row):
        st, now = self.state, self.clock()
        st["seq"] += 1
        inc = {"id": f"{datetime.fromtimestamp(row['t']):%Y%m%d_%H%M%S}_{st['seq']}", "status": OPEN, "seen": now, "first": row["t"], "last": row["t"],
               "quiet": row["t"], "rows": [], "things": [], "objects": {}, "system": not row["things"], "shown": bool(self.on()),
               "version": 0, "told": None, "told_at": None, "sig": None, "in_chat": False, "end": None, "into": None, "woke": [], "looked": []}
        st["incidents"].append(inc)
        self._join(inc, row, "開的那一筆")

    def _add_thing(self, inc, th):
        if th not in inc["things"]:
            inc["things"].append(th)
            if th[0] == self.flow["object"] and th[1] not in inc["objects"]:
                inc["objects"][th[1]] = self.state["ended"].get(th[1])

    def _join(self, inc, row, why):
        inc["rows"].append(dict(row, why=why))
        inc["rows"].sort(key=lambda s: (s["t"], s["id"]))
        inc["last"], inc["quiet"] = max(inc["last"], row["t"]), max(inc["quiet"], row["t"])
        for th in row["things"]:
            self._add_thing(inc, th)
        fresh = [th for th in inc["things"] if th not in inc.setdefault("woke", [])]
        if fresh:                                       # 這一件說到新的東西：定期檢查勾了「系統推來時」的馬上看一次，寫進這一件（不另外說）
            inc["woke"] += fresh
            inc.setdefault("looked", []).extend(self.wake(fresh))
        pull = [x for x in self.loose if any(th in inc["things"] for th in x["things"]) and abs(row["t"] - x["t"]) <= self.nums["merge"]]
        self.loose = [x for x in self.loose if x not in pull]
        for x in pull:                                  # ⑤ 前面放著的「否」：同一個東西、merge 秒內的拉進來
            self._join(inc, x, f"{abs(row['t'] - x['t']):.0f} 秒內同一個{self._say_things([th for th in x['things'] if th in inc['things']])}（表上是否，附上）")

    def _absorb(self, target, other, why):
        """同一筆同時說到兩件：後開的併進先開的（那一件記 into）；那一件看過的（定期檢查）與 AI 問過、寫過的帶過來，不再看、不再問一次。"""
        target["woke"] = target.get("woke", []) + [th for th in other.get("woke", []) if th not in target.get("woke", [])]
        target["looked"] = target.get("looked", []) + other.get("looked", [])
        if other.get("ai"):
            mine = target.setdefault("ai", {"asks": {}, "batches": []})
            mine["asks"] = {**other["ai"]["asks"], **mine["asks"]}
            mine["batches"] = sorted(mine["batches"] + other["ai"]["batches"], key=lambda b: b["t"])
        for s in other["rows"]:
            self._join(target, s, s["why"] if s["why"] != "開的那一筆" else why)
        for k, v in other["objects"].items():
            if v is not None:
                target["objects"][k] = v
        target["seen"], target["shown"] = min(target["seen"], other["seen"]), target["shown"] or other["shown"]
        other["status"], other["into"] = MERGED, target["id"]
        self._archive(other)

    # ---- 結束、通知 ----
    def _settle(self, now):
        obj = self.flow["object"]
        listed, read = self.listed()
        for inc in self._open():
            objs, mark = inc["objects"], inc.get("listed")
            on_list = [th for th in inc["things"] if tuple(th) in listed]
            if on_list:                                     # 說到的東西在定期檢查的清單上：記下是哪幾個、那一次讀的時間
                inc["listed"] = mark = {"at": read, "things": on_list, "label": listed[tuple(on_list[0])], "gone": None}
            elif mark and mark["gone"] is None and read > mark["at"]:
                mark["gone"] = read                         # 讀到都不在了（車恢復、處置完了）
            if mark and mark["gone"] is not None and now - max(mark["gone"], inc["quiet"]) >= self.nums["merge"]:
                inc["status"] = ENDED                       # 跟對象都結束一樣再等 merge 秒：跟著記的那幾筆先合進來（#185）
                inc["end"] = "；".join([_words(self._say_things(mark['things']), f"不在「{mark['label']}」的清單上了（{_hms(mark['gone'])}）")] + (
                    [_words(obj, self.name_of(obj, k), f"{e['say']}（{e['code']}，{_hms(e['t'])}）") for k, e in objs.items()] if objs and all(objs.values()) else []))
            elif objs and all(objs.values()) and now - inc["quiet"] >= self.nums["merge"]:
                inc["status"] = ENDED
                inc["end"] = "；".join(_words(obj, self.name_of(obj, k), f"{e['say']}（{e['code']}，{_hms(e['t'])}）") for k, e in objs.items())
            elif now - inc["last"] >= self.nums["quiet"]:
                inc["status"] = CLOSED
                left = [k for k, e in objs.items() if e is None]
                inc["end"] = f"{self.nums['quiet'] / 60:g} 分鐘沒有新的紀錄" + (
                    "；" + _words(obj, "、".join(self.name_of(obj, k) for k in left), "還沒有記到結束") if left else "")
            if inc["status"] != OPEN:
                self._archive(inc)

    def _notify(self, now):
        """開著開關、開的時候開關開著的那幾件：第一則等 wait 秒，之後變了、離上一則至少 update 秒才換；對話裡開著的最多 chat 件（照排優先）。
        出了一則的那幾件，卡片上有新出現的題目就排一次（_ai_queue）：開著的照排優先前 ai 件問 AI，其他只查。"""
        on, fresh = bool(self.on()), []
        for inc in self.state["incidents"]:
            if inc["status"] == MERGED or not (on and inc["shown"]):
                continue
            view = self.render(inc)
            sig = hashlib.sha1(json.dumps(view, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]
            first = inc["version"] == 0 and now - inc["seen"] >= self.nums["wait"]
            again = inc["version"] > 0 and sig != inc["sig"] and now - inc["told_at"] >= self.nums["update"]
            if first or again:
                inc["version"], inc["sig"], inc["told"], inc["told_at"] = inc["version"] + 1, sig, view, now
                fresh.append(inc)
        told = sorted((i for i in self.state["incidents"] if i["status"] == OPEN and i["version"]), key=self.rank)
        for n, inc in enumerate(told):                  # 對話裡：開著的照排優先前 chat 件（後來的 ERROR 擠掉排在最後的那一件）；結束的留著最後的樣子
            inc["in_chat"] = n < self.nums["chat"]
        top = {i["id"] for i in told[:self.nums["ai"]]}
        for inc in fresh:
            self._ai_queue(inc, inc["told"]["asks"], inc["id"] in top, now)

    def _ai_queue(self, inc, asks, want, now, again=False):
        """卡片上的題目排一次交給 pushed_ai（jobs）→ 排了幾題。通知出去時只排卡片上新出現的題目（同一題不排第二次）：want＝問 AI，不然只查（那幾題標還沒問 AI）；
        again＝按了「請 AI 看這一件」：還沒有 AI 回答、也沒排著的每一題（還沒問、沒過核對、叫不到模型的）都問。程式查的在背景做，這裡只取那一刻的樣子（pushed_ai.snapshot）。"""
        ai = inc.setdefault("ai", {"asks": {}, "batches": []})
        todo = [a for a in asks if ai["asks"].get(a) not in (pushed_ai.QUEUED, pushed_ai.DONE)] if again else [a for a in asks if a not in ai["asks"]]
        if todo:
            ai["asks"].update({a: pushed_ai.QUEUED if want else pushed_ai.WAIT for a in todo})
            self.jobs.append({"incident": inc["id"], "asks": todo, "ai": want, "snap": pushed_ai.snapshot(self, inc, now)})
        return len(todo)

    def want_ai(self, inc_id):
        """按了「請 AI 看這一件」：卡片上還沒有 AI 回答、也沒排著的每一題排一次問 AI（沒過核對、叫不到模型的也再問）→ 排了幾題；沒有這一件是 None。"""
        inc = next((i for i in self.state["incidents"] if i["id"] == inc_id and i["status"] != MERGED), None)
        return None if inc is None else self._ai_queue(inc, self.render(inc)["asks"], True, self.clock(), again=True)

    def ai_done(self, inc_id, batch):
        """背景做好了一次（pushed_ai.run 的結果）：記進那一件（每一題的狀態、這一次查的與 AI 寫的）；那一件已經不在了（換了一天）不記。"""
        inc = next((i for i in self.state["incidents"] if i["id"] == inc_id), None)
        if inc is not None:
            ai = inc.setdefault("ai", {"asks": {}, "batches": []})
            ai["asks"].update(batch["state"])
            ai["batches"].append(batch)

    def rank(self, inc):
        """排優先（小的先）：有 ERROR、系統層、要人處理、開得早。"""
        return (not any(s["level"] == "ERROR" for s in inc["rows"]), not inc["system"], not any(s["need"] for s in inc["rows"]), inc["first"])

    def _switch(self, now):
        on, st = bool(self.on()), self.state
        if self.was_on is None:                         # 第一圈：接著存檔的看上一次停下來時開著嗎（關著停的、這一次開著開始，照「打開了」說）
            self.was_on = st["off_since"] is None if self.resumed else on
            if not self.was_on and st["off_since"] is None:
                st["off_since"] = now
        if on == self.was_on:
            return
        if on:
            since = st["off_since"] or now
            got = [i for i in st["incidents"] if i["seen"] >= since and i["status"] != MERGED]
            still = sum(1 for i in got if i["status"] == OPEN)
            self._line(f"自動推播打開了：關著的時候（{_hms(since)}～{_hms(now)}）" + (
                f"來了 {len(got)} 件（{still} 件還開著），不補發，看「推來的事件」那一頁" if got else "沒有推來的"))
            st["off_since"] = None
        else:
            st["off_since"] = now
        self.was_on = on

    def _line(self, text):
        st = self.state
        st["seq"] += 1
        st["lines"] = (st["lines"] + [{"id": st["seq"], "at": self.clock(), "text": text}])[-LINES_MAX:]

    def _new_day(self, now):
        st = self.state
        if _day(now) != st["day"]:
            st["day"], st["counts"] = _day(now), {}
            st["incidents"] = [i for i in st["incidents"] if i["status"] == OPEN]

    # ---- 給人看的 ----
    def _fill(self, text, rows):
        """白話、問題裡的 {欄位} → 這幾筆的值（好幾個用「、」接；對象換成名字，「重複」那一節的值寫成「哪一個對象的重複」，例：「名字」的工作項）；
        都沒有寫 NO_RECORD。"""
        obj, rep = self.flow["object"], self.flow["repeat"]

        def one(m):
            field, got = m.group(1), []
            for s in rows:
                node = next((n for f, n in self.links(s["code"]) if f == field), None)
                for v in str(s["fields"].get(field) or "").split(","):
                    v = v.strip()
                    if not v or v == "-":
                        continue
                    if node == rep and v in self.state["items"]:
                        v = _words(self.name_of(obj, self.state["items"][v]), f"的{rep}")
                    elif node in (obj, rep):
                        v = self.name_of(node, v)
                    if v not in got:
                        got.append(v)
            return "、".join(got) or NO_RECORD
        return _CJK_GAP.sub("", pushtable.SLOT.sub(one, text))

    def render(self, inc):
        """一件 → 網頁要畫的：{id, status, title（同時好幾個寫「同時 N 個：」）, together, lines（照時間；表上同一列的併成一行，同樣的寫 ×N）,
        asks（要回答的，去掉重複）, looked（定期檢查系統推來時看的；沒有就不寫，沒用到的那一件跟以前一樣）, end, into, count, level, system, need, first, last, things, why（每一筆為什麼合進來）, rows}。
        只用這一件的資料（跟現在幾點無關），內容變了才算變了。"""
        groups = {}
        for s in inc["rows"]:
            groups.setdefault((s["key"], s["on"]), []).append(s)
        lines = []
        for (_, on), rows in groups.items():
            texts = {self._fill(s["plain"], [s]) for s in rows}
            when = _hms(rows[0]["t"]) + (f"～{_hms(rows[-1]['t'])}" if rows[-1]["t"] - rows[0]["t"] >= 1 else "")
            lines.append((rows[0]["t"], f"{when} {self._fill(rows[0]['plain'], rows)}" + (f" ×{len(rows)}" if len(rows) > 1 and len(texts) == 1 else "")
                          + ("（表上是否，附上）" if not on else "")))
        for k, e in inc["objects"].items():
            if e is not None:
                lines.append((e["t"], _words(_hms(e["t"]), self.flow["object"], self.name_of(self.flow["object"], k), f"{e['say']}（{e['code']}）")))
        lines.sort(key=lambda x: x[0])
        asks = []
        for (_, on), rows in groups.items():
            a = self._fill(rows[0]["ask"], rows) if on else ""
            if a and a not in asks:
                asks.append(a)
        first = inc["rows"][0]
        same = groups[(first["key"], first["on"])]
        node = first["things"][0][0] if first["things"] else None
        together = len({th[1] for s in same for th in s["things"] if th[0] == node}) if node else 1
        title = self._fill(first["plain"], same if together > 1 else [first])
        return {"id": inc["id"], "status": inc["status"], "title": (f"同時 {together} 個：" if together > 1 else "") + title, "together": together,
                "lines": [x[1] for x in lines], "asks": asks, **({"looked": inc["looked"]} if inc.get("looked") else {}), "end": inc["end"], "into": inc["into"], "count": len(inc["rows"]),
                "level": "ERROR" if any(s["level"] == "ERROR" for s in inc["rows"]) else "WARN", "system": inc["system"],
                "need": any(s["need"] for s in inc["rows"]), "first": _hms(inc["first"]), "last": _hms(inc["last"]),
                "things": [_words(n, self.name_of(n, v)) for n, v in inc["things"]],
                "why": [f"{_hms(s['t'])} {s['code']}：{s['why']}" for s in inc["rows"]], "rows": [s["id"] for s in inc["rows"]]}

    def view(self):
        """網頁要的：{domain, on, problem, incidents（開著的與今天結束的，照排優先；每一件：render 的結果加 chat（在對話裡）、told（對話裡畫的那一版）、version、
        ai（交給 AI 寫的：pushed_ai.view；還沒排過是 None））,
        merged（對話裡畫過、後來併進別的那幾件：{id, into}）, more（開著、通知過、還沒進對話的件數）, lines（要說一次的：開關打開、資料庫重建）,
        counts（代碼與條件 → [今天幾次, 最後一次]）, today（今天開了幾件）, open（開著幾件）}。"""
        st = self.state
        incs = [i for i in st["incidents"] if i["status"] != MERGED]
        order = sorted(incs, key=lambda i: (i["status"] != OPEN, self.rank(i)))
        return {"domain": self.name, "on": bool(self.on()), "problem": self.problem,
                "incidents": [self._entry(i) for i in order],
                "merged": [{"id": i["id"], "into": i["into"]} for i in st["incidents"] if i["status"] == MERGED and i["version"]],
                "more": sum(1 for i in incs if i["status"] == OPEN and i["version"] and not i["in_chat"]),
                "lines": st["lines"], "counts": st["counts"], "today": len(incs), "open": sum(1 for i in incs if i["status"] == OPEN)}

    def _entry(self, inc):
        view = self.render(inc)
        return dict(view, chat=inc["in_chat"], told=inc["told"], version=inc["version"], ai=pushed_ai.view(inc.get("ai"), view["asks"]))

    # ---- 存檔 ----
    def _load(self):
        try:
            with open(os.path.join(self.root, "state.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _save(self):
        text = json.dumps(self.state, ensure_ascii=False)
        if text == self.saved:
            return
        os.makedirs(self.root, exist_ok=True)
        path = os.path.join(self.root, "state.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)
        self.saved = text

    def _archive(self, inc):
        os.makedirs(self.root, exist_ok=True)
        with open(os.path.join(self.root, _day(inc["first"]) + ".jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(inc, view=self.render(inc)), ensure_ascii=False) + "\n")
