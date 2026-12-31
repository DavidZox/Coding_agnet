"""追蹤（背景監看；規劃書第 14 節；框架討論紀錄第 5 節〈st4t〉）：照流程卡等一個東西（例：一個工作包）一步一步走——對話裡一則進度一直更新，
完成、結束、出事另外說一則。全部是程式，不叫 AI。
對到是哪一個、照卡怎麼走、進度怎麼寫在 walker.py（檢索）；這裡是一直讀、存檔、到了說、設提醒。

- 一組追蹤（Board）：tick 一次讀一次新的紀錄給每一個；有在追的時候才讀即時狀態、更新狀態記憶（livestate.Memory），沒有在追就不讀、清掉
  （使用者 2026-12-18：「追蹤時就好，有需要在記感覺比較合理」）。存檔在 root/<編號>/：track.json（追的是哪一個、從第幾號、讀到第幾號與那一筆的時間、
  別人的重複的值、最新的那一則、送過的通知、設的提醒）、rows.jsonl（留下的紀錄）、progress.jsonl（每一則進度）、notices.jsonl（每一則通知）；
  重新開的時候（resume）照存檔接著讀、不回資料庫重讀，送過的不再送。
- 資料庫重建或還原過（框架討論紀錄第 5 節〈st4d〉）：每次讀之前看讀到的那一筆還是不是原來那一筆（編號一樣、時間一樣）；不是了（那一號不在了、
  換成別的）說一次、從新的資料庫往前看的範圍的第一筆接著讀，留下的紀錄照舊（進度不倒退；同一筆再讀到不再留）。重新開之前重建過的一樣。
- 提醒（框架討論紀錄第 5 節〈st4r〉第一段）：掛在一個在追的上面，時機是卡的「提醒」那幾步（重複的步驟每一輪一個，共幾輪照計畫）；
  還沒到的列給人點（options），點了（remind）跟進度同一次讀、同一次照卡走，那一步第一次出現說一次，點的時候已經到了直接說到了幾點；
  這一個結束了還沒到的說一次「沒等到」、寫停在哪；人取消（unremind）、停止追蹤的不說。
- 用說的設提醒（〈st4r2〉第二段）：技能 remind 的參數（人的原話；「/remind …」或領域 session 交給它的）；在追的每一個卡上的時機連同按鈕上的字（Board.asks）給程式先對
  （narrow：只認按鈕上的字）；剩一個就是它，剩好幾個或一個都不剩才叫 AI 從程式列的挑（agent_core/background/track.py、agent_core/background/hear.py）；人按了才等（remind 的 said
  是那一句原話，到了附在提醒後面）。對不到時給人的說法照卡寫、不寫哪一站（hint）。
"""
import json
import os
import re
import time
from datetime import datetime

from agent_core.retrieval import flowcards, roster
from agent_core.retrieval.livestate import Memory
from agent_core.retrieval.walker import (BAD, OK, RUNNING, TRACKING, Walker, _clock, _ident, _joined, _label, _round_title, _stopped, _tail,
                                         _view, codes, find, line, notes)

REMIND, MISSED = "提醒", "沒等到"              # 提醒的通知：那一步到了（或點的時候已經到了）、這一個結束了還沒到
STOPPED = "stopped"                            # 存檔的 status：人停掉的（在追的是 walker.TRACKING）
WAIT, SAID, LOST, CANCELLED, DROPPED = "waiting", "said", "missed", "cancelled", "dropped"   # 一個提醒：在等、說了、沒等到、人取消、停止追蹤收掉


class Tracker(Walker):
    """一個追蹤：照卡走（walker.Walker）再加上設的提醒（〈st4r〉）。reminders：設的提醒 {key: {key, text, set（點的時間）, status,
    ts（那一步幾點到）, said（用說的設時那一句原話，〈st4r2〉）}}。"""

    def __init__(self, tid, flow, maps, key, first, events=None, sent=(), sig="", reminders=()):
        super().__init__(tid, flow, maps, key, first, events, sent, sig)
        self.reminders = {r["key"]: dict(r) for r in reminders}

    def _reminded(self, w, now, memory):
        """在等的提醒（〈st4r〉）：那一步第一次出現了說一次（REMIND）；這一個結束了還沒到說一次（MISSED，寫停在哪）→ ([到了的], [沒等到的])。
        說的時候字照現在知道的重寫（第 k 輪是照時機的順序對的：開始了的寫實際的那一站，計畫的順序跟實際不一樣時照實際）。"""
        said, lost = [], []
        for key, r in self.reminders.items():
            if r["status"] != WAIT:
                continue
            k, step = _occasion_key(key)
            ts = _reached(w, k, step)
            if ts is None and not w["ended"]:
                continue
            r.update(text=_occasion(self.flow, w, k, step, memory), status=LOST if ts is None else SAID, ts=ts)
            if ts is None:
                lost.append(_missed_notice(self.flow, w, r, now, memory))
            else:
                said.append(_remind_notice(self.flow, w, r, now, memory))
        return said, lost

    def remind(self, key, now, memory=None, said=""):
        """人點了一個時機（options 的 key；said：用說的設時那一整句原話，到了附在提醒後面，〈st4r2〉）→ ({wait: 字}（開始等）/
        {said: 字, ts}（已經到了：直接說到了幾點，說過的不再說）/ {problem: 原因}, [要說的通知])；已經在等的不再加（又說了一次就換成新的原話）。"""
        w = self.walked
        if self.status != TRACKING or w is None:
            return {"problem": "沒有在追這一個"}, []
        found = {f"{k}:{s}": (k, s) for k, s in _occasions(self.flow, w)}
        if key not in found:
            return {"problem": f"「{key}」不是這一個可以設提醒的時機"}, []
        k, step = found[key]
        r = self.reminders.get(key)
        if r and r["status"] in (WAIT, SAID):
            if said and r["status"] == WAIT:
                r["said"] = said
            return ({"wait": r["text"]} if r["status"] == WAIT else {"said": r["text"], "ts": r["ts"]}), []
        self.reminders.pop(key, None)                  # 取消了又設的排到最後（列的、同一次讀到的照設的順序）
        r = self.reminders[key] = {"key": key, "text": _occasion(self.flow, w, k, step, memory), "set": now, "status": WAIT, "ts": None, "said": said}
        ts = _reached(w, k, step)
        if ts is None:
            return {"wait": r["text"]}, []
        r.update(status=SAID, ts=ts)
        notices = [n for n in [_remind_notice(self.flow, w, r, now, memory, early=True)] if n["id"] not in self.sent]
        self.sent.update(n["id"] for n in notices)
        return {"said": r["text"], "ts": ts}, notices


def _occasions(flow, w):
    """可以設提醒的時機（〈st4r〉）→ [(k, 步驟)]：卡的「提醒」那幾步；不重複的步驟 k 是 0，重複的步驟每一輪一個——共幾輪照計畫（還沒讀到計畫
    只算已經開始的那幾輪）；照會發生的順序（重複的那一段之前的、一輪一輪、之後的）。"""
    steps, remind = flow["steps"], flow["remind"]
    lo = next((k for k, st in enumerate(steps) if st["repeat"]), len(steps))
    reps = [st["say"] for st in steps if st["repeat"] and st["say"] in remind]
    rounds = max(len(w["plan"] or []), len(w["rounds"])) if reps else 0
    return ([(0, st["say"]) for st in steps[:lo] if st["say"] in remind] + [(k, s) for k in range(1, rounds + 1) for s in reps]
            + [(0, st["say"]) for st in steps[lo:] if not st["repeat"] and st["say"] in remind])


def _occasion_key(key):
    k, _, step = key.partition(":")
    return int(k), step


def _reached(w, k, step):
    """那個時機第一次到的時間（紀錄的 ts；還沒到是 None）。"""
    times = w["steps"].get(step) if k == 0 else (w["rounds"][k - 1]["steps"].get(step) if k <= len(w["rounds"]) else None)
    return times[0] if times else None


def _occasion(flow, w, k, step, memory):
    """一個時機給人看的字：「第 2 站 15 號點「名字」到站」（開始了的那幾輪照實際的那一站，還沒開始的照計畫）；不重複的步驟就是步驟。"""
    return _joined(_round_title(flow, k, _label(flow, w, k), memory), step) if k else step


def _words(flow, w, k, step, memory):
    """一個時機在按鈕上的字（〈st4r2〉程式先對用）：那一個的名字、步驟；重複的步驟再加「第 k 站」與那一站的點（「15 號點」與「」裡的名字；
    拓樸上沒有是值本身，只有數字的不算——太容易撞到別的數字）。"""
    out = [w["name"], step]
    if k:
        label = _label(flow, w, k)
        point = memory.point(label) if memory and label else None
        out.append(f"第 {k} {flow['round'] or '輪'}")
        out += [x.strip() for x in re.split("[「」]", point or str(label or "")) if x.strip() and not x.strip().isdigit()]
    return out


def _plain(text):
    return re.sub(r"\s+", "", text or "")


def narrow(text, options):
    """程式先對（〈st4r2〉）：只認按鈕上的字（options 的 words）——句子裡說到了哪幾個（roster.said：整個字，或名字的開頭一段；空白不算、第二站對得到「第 2 站」；
    待辦 #197），說到的每一段都對得上的時機才留下（同一段對到好幾個字的，例：「夜班」對到兩包的名字，哪一個都算）
    → (對到的字, 留下的)；一個字都沒對到時留下的是空的（交給 AI 從全部挑）。"""
    hits, pieces = roster.said(text, [wd for o in options for wd in o["words"]]), {}
    for wd, piece in hits.items():
        pieces.setdefault(piece, set()).add(wd)
    return list(hits), [o for o in options if hits and all(ws & set(o["words"]) for ws in pieces.values())]


def whole(text, flow, options):
    """人說的是整個走完（卡的「整個的說法」，例：整包、全部；可以跟步驟同名——「做完叫我」沒說哪一站，說的是整包），沒有說到第幾輪、哪一點 → 說到的那個字；不是的是空的。
    走完、結束本來就會說一次（always），不用設、也不拿某一輪的步驟湊（待辦 #134；步驟叫「做完」之後，「整包做完叫我」每一輪的「做完」都對得上）。options 是 Board.asks 的每一個時機。"""
    flat, steps = _plain(text), {st["say"] for st in flow["steps"]}
    said = next((w for w in flow["whole"] if _plain(w) in flat), "")
    spots = [wd for o in options for wd in o["words"] if wd not in steps and wd != o["name"]]
    if roster.said(text, spots) or (flow["round"] and re.search(rf"第[0-9]+個?{re.escape(flow['round'])}", roster.ordinals(flat))):
        return ""
    return said


def always(flow, names):
    """不用設提醒就會說的（照卡寫）：「名字」走到最後一步、出事、結束的那幾種時本來就會通知。"""
    return (f"在追的{'、'.join(f'「{n}」' for n in names)}" + "、".join([flow["steps"][-1]["say"], "出事"] + list(dict.fromkeys(flow["ends"].values())))
            + "時本來就會通知，不用另外設提醒")


def hint(flow):
    """用說的設提醒叫了 AI 的時候（程式自己對不出來）給人的說法（〈st4r2〉使用者定的：通用的、不寫哪一站）：照卡的「提醒」那幾步與「一輪」寫。"""
    word = flow["round"] or "輪"
    reps = [st["say"] for st in flow["steps"] if st["repeat"] and st["say"] in flow["remind"]]
    once = [x for x in flow["remind"] if x not in reps]
    can = "、".join(([f"每一{word}的" + "".join(f"「{x}」" for x in reps)] if reps else []) + [f"「{x}」" for x in once])
    return f"卡上可以提醒的是{can}；要別的時機可以再說一次，例：「/remind {f'第幾{word}{reps[0]}' if reps else once[0]}」"


def options(flow, w, memory=None, skip=()):
    """還沒到的時機（網頁的按鈕；〈st4r〉）→ [{key: 「k:步驟」, text}]：字是程式寫的；skip 是已經在等的（不再列）。"""
    return [{"key": f"{k}:{s}", "text": _occasion(flow, w, k, s, memory)} for k, s in _occasions(flow, w)
            if _reached(w, k, s) is None and f"{k}:{s}" not in skip]


def _yours(r):
    """用說的設的（〈st4r2〉）：通知最後附上那一句原話。"""
    return f"｜你說：「{r['said']}」" if r.get("said") else ""


def _remind_notice(flow, w, r, now, memory, early=False):
    """提醒到了：「名字」那個時機 ✓ 幾點到｜車在哪（｜你說的那一句）；點的時候已經到了的多寫一句。"""
    return {"at": now, "id": f"{REMIND} {r['key']}", "kind": REMIND, "ts": r["ts"], "key": r["key"],
            "text": f"「{w['name']}」{r['text']} {OK} {_clock(r['ts'])}" + ("（點的時候已經到了）" if early else "") + _tail(flow, w, memory, now)
                    + _yours(r)}


def _missed_notice(flow, w, r, now, memory):
    """這一個結束了、提醒的那一步還沒到：「名字」那個時機沒等到：結束的說法 幾點，停在哪（走完了寫這一步沒有出現）。"""
    ended = w["ended"]
    done = ended["code"] in flow["steps"][-1]["codes"]
    return {"at": now, "id": f"{MISSED} {r['key']}", "kind": MISSED, "ts": ended["ts"], "key": r["key"],
            "text": f"「{w['name']}」{r['text']}沒等到：{ended['say']} {OK if done else BAD} {_clock(ended['ts'])}，"
                    + ("這一步沒有出現" if done else f"停在{_stopped(flow, w, memory)}") + _tail(flow, w, memory, now) + _yours(r)}


def make(parts, root, source, get, clock=time.time):
    """setup 的結果 → 一組追蹤（Board）：source 讀事件、get 讀網頁（測試與重播換成假的）。"""
    return Board(root, parts["flow"], parts["maps"], source, get, parts["places"], parts["words"], parts["events"], clock)


def _tid(now, key):
    return datetime.fromtimestamp(now).strftime("%Y%m%d_%H%M%S") + "_" + re.sub(r"[^A-Za-z0-9_-]", "_", key)[:12]


def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _read(path):
    """一行一則的存檔 → [每一則]（還沒有這個檔是空的）。"""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def _append(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


class Board:
    """一組追蹤（同一張卡）：source 讀事件（Events 或重播用的）；get(路由) → 網頁的回應本體（讀不到 None）；cfg、words、events 是讀法檔的 places、
    字典的 topology 與 events；clock 是時鐘（重播時換掉）。trackers 是在追的，finished 是走完的；reads、read_first、read_last 是讀了幾次網頁。"""

    def __init__(self, root, flow, maps, source, get, cfg, words, events, clock=time.time):
        self.root, self.flow, self.maps, self.source, self._get, self.clock = root, flow, maps, source, get, clock
        self.cfg, self.words, self.events = cfg, words, events
        self.trackers, self.finished, self.memory = [], [], None
        self.reads, self.read_first, self.read_last = 0, None, None

    def get(self, path):
        t = self.clock()
        self.reads, self.read_first, self.read_last = self.reads + 1, self.read_first or t, t
        return self._get(path)

    def start(self, target):
        """說的那一段（asked）→ 開始追：{"started": 編號}、{"already": 編號}（已經在追）或 {"choices": [對到的]}（好幾個，讓人選）；
        對不到回 None（交回一般的對話）。"""
        got = find(self.flow, self.maps, self.source.recent(codes(self.flow)), target)
        if len(got) != 1:
            return {"choices": got} if got else None
        key = got[0]["key"]
        same = next((t for t in self.trackers if t.key == key), None)
        if same:
            return {"already": same.id}
        first = self.source.first([(f, key) for f in flowcards.fields_to(self.maps, self.flow["object"])])
        if first is None:
            return None
        t = Tracker(_tid(self.clock(), key), self.flow, self.maps, key, first, self.events)
        t.started = self.clock()
        t.feed(self.source.after(first - 1)[0])
        self.trackers.append(t)
        self._live()
        self._look(t, self.clock())
        return {"started": t.id}

    def running(self):
        """還沒做完的每一個（walker.find 的 RUNNING：往前看的範圍裡還沒結束的）→ [{key, name, ended, since}]；不開始追。說的名字對不到時列給人點（track.Service.start）。"""
        return find(self.flow, self.maps, self.source.recent(codes(self.flow)), RUNNING + self.flow["object"])

    def resume(self):
        """從存檔接著追（harness 重新開）：root 底下還在追的（track.json 的 status 是 tracking、同一張卡）每一個照存檔接著讀——留下的紀錄
        （rows.jsonl）、讀到第幾號與那一筆的時間、別人的重複的值，不回資料庫重讀（〈st4d〉）；送過的通知不再送 → [編號]。
        重新開之前資料庫重建過的，下一次讀之前看得出來（tick）。"""
        got = []
        for tid in sorted(os.listdir(self.root)) if os.path.isdir(self.root) else []:
            try:
                with open(os.path.join(self.root, tid, "track.json"), encoding="utf-8") as f:
                    saved = json.load(f)
            except (OSError, ValueError):
                continue
            if saved.get("status") != TRACKING or saved.get("flow") != self.flow["name"] or any(t.id == tid for t in self.trackers):
                continue
            t = Tracker(tid, self.flow, self.maps, saved["key"], saved["first"], self.events, saved.get("sent") or [], saved.get("sig") or "",
                        saved.get("reminders") or [])
            t.line, t.started = saved.get("line") or "", saved.get("started")
            t.last, t.last_ts, t.foreign = saved["last"], saved.get("last_ts"), set(saved.get("foreign") or [])
            t.rows = _read(os.path.join(self.root, tid, "rows.jsonl"))
            t.seen, t.saved = {_ident(r) for r in t.rows}, len(t.rows)
            t.walk()
            self.trackers.append(t)
            got.append(tid)
        return got

    def tick(self):
        """讀一次：先看每一個讀到的那一筆還是不是原來那一筆（_moved），新的紀錄給每一個追蹤、有在追的時候讀即時狀態，寫進度與通知；
        走完的拿掉，沒有在追的就清掉狀態記憶。事件資料庫讀不到（重建中、斷線）時，即時狀態是另一個來源：照樣讀、進度照樣寫（只是沒有新的紀錄），
        讀不到的原因寫完之後照樣往外拋（網頁照實說）——不然車的位置會因為讀不到事件資料庫變成「幾秒沒有新的資料」。"""
        if not self.trackers:
            self.memory = None
            return
        rows, failed = [], None
        try:
            for t in self.trackers:
                self._moved(t)
            rows = self.source.after(min(t.last for t in self.trackers))[0]
        except Exception as e:     # noqa: BLE001  讀不到：位置與進度照樣寫，原因寫完再拋
            failed = e
        self._live()
        now = self.clock()
        for t in list(self.trackers):
            t.feed(rows)
            self._look(t, now)
        if not self.trackers:
            self.memory = None
        if failed is not None:
            raise failed

    def _moved(self, t):
        """t 讀到的那一筆（編號 last、時間 last_ts）在資料庫裡還是原來那一筆嗎（〈st4d〉）：編號不大於它的最後一筆不是它（那一號不在了、
        換成別的：重建或還原過）→ 說一次（Tracker.reset），之後從新的資料庫往前看的範圍的第一筆讀。一筆都沒有（新的資料庫還沒有紀錄、
        那一號之前的都清掉了）看不出來，下一次再看。"""
        if t.last_ts is None:
            return
        got = self.source.upto(t.last)
        if got is None or (got["id"] == t.last and datetime.fromisoformat(got["ts"]) == datetime.fromisoformat(t.last_ts)):
            return
        for n in t.reset(self.clock()):
            _append(os.path.join(self.root, t.id, "notices.jsonl"), n)

    def _live(self):
        """有在追的時候讀即時狀態：第一次先讀拓樸（讀不到下次再試），之後讀即時狀態與在走的。"""
        if self.memory is None:
            topo = self.get(self.cfg["topology"]["get"])
            if not isinstance(topo, dict):
                return
            self.memory = Memory(self.cfg, self.words, topo)
        state = self.get(self.cfg["state"]["get"])
        moving = self.get(self.cfg["moving"]["get"])
        self.memory.update(self.clock(), state, moving)

    def stop(self, tid):
        """人停掉一個（網頁的「停止追蹤」）：之後不再讀、不再寫，存檔的 status 是 stopped（重新開也不接）；在等的提醒一起收掉、不說
        → 有這一個在追是 True。"""
        t = next((t for t in self.trackers if t.id == tid), None)
        if t is None:
            return False
        t.status = STOPPED
        for r in t.reminders.values():
            r["status"] = DROPPED if r["status"] == WAIT else r["status"]
        self._save(t, self.clock())
        if not self.trackers:
            self.memory = None
        return True

    def remind(self, tid, key, said=""):
        """人點了一個時機（網頁的按鈕；〈st4r〉；said 是用說的設時那一句原話，〈st4r2〉）→ Tracker.remind 的結果（點的時候已經到了的那一則
        寫進存檔）；不是在追的回 problem。"""
        t = next((t for t in self.trackers if t.id == tid), None)
        if t is None:
            return {"problem": "沒有在追這一個"}
        now = self.clock()
        got, notices = t.remind(key, now, self.memory, said)
        for n in notices:
            _append(os.path.join(self.root, t.id, "notices.jsonl"), n)
        self._save(t, now)
        return got

    def asks(self):
        """用說的設提醒（〈st4r2〉）時可以挑的：在追的每一個卡上的提醒時機 → [{id, name, key, text, words（按鈕上的字）, ts（到了的時間，
        還沒到是 None）, waiting（在等了）}]，照在追的順序、每一個照會發生的順序；到了的也列（挑到了直接說幾點到）。"""
        out = []
        for t in self.trackers:
            w = t.walked
            if t.status != TRACKING or w is None or not self.flow["remind"]:
                continue
            for k, step in _occasions(self.flow, w):
                r = t.reminders.get(f"{k}:{step}")
                out.append({"id": t.id, "name": w["name"], "key": f"{k}:{step}", "text": _occasion(self.flow, w, k, step, self.memory),
                            "words": _words(self.flow, w, k, step, self.memory), "ts": _reached(w, k, step),
                            "waiting": bool(r and r["status"] == WAIT)})
        return out

    def unremind(self, tid, key):
        """人按了在等的那一個的 ✖ → 有這一個在等是 True（之後不說）。"""
        t = next((t for t in self.trackers if t.id == tid), None)
        r = t.reminders.get(key) if t else None
        if r is None or r["status"] != WAIT:
            return False
        r["status"] = CANCELLED
        self._save(t, self.clock())
        return True

    def view(self, keep):
        """給網頁看的（〈st4w〉）：在追的與 keep 秒內走完、停掉的 → [{id, key, name, status, started, at, line, notes（進度下面那幾行：還要多久、字的意思）, view, notices,
        reminders, options}]。
        在追的那一則用現在的時間（at）再寫一次（「已等幾秒」照現在算；存檔照舊是步驟或位置變了才寫一則），走完的是最後那一則；通知照存檔（網頁照 id
        只顯示一次）。reminders 是設的提醒（取消的、收掉的不列）；options 是還沒到、還沒設的時機（〈st4r〉；卡上沒寫「提醒」、不是在追的是 None）。
        超過 keep 秒的從 finished 拿掉。"""
        now = self.clock()
        self.finished = [t for t in self.finished if now - t.over <= keep]
        out = []
        for t in self.trackers + self.finished:
            live = t.status == TRACKING and t.walked is not None
            waiting = {k for k, r in t.reminders.items() if r["status"] == WAIT}
            out.append({"id": t.id, "key": t.key, "name": (t.walked or {}).get("name") or t.key, "status": t.status, "started": t.started, "at": now,
                        "line": line(self.flow, t.walked, now, self.memory) if live else t.line,
                        "notes": notes(self.flow, t.walked, now, self.memory) if live else [],
                        "view": _view(self.flow, t.walked) if t.walked else None,
                        "notices": _read(os.path.join(self.root, t.id, "notices.jsonl")),
                        "reminders": [r for r in t.reminders.values() if r["status"] not in (CANCELLED, DROPPED)],
                        "options": options(self.flow, t.walked, self.memory, waiting) if live and self.flow["remind"] else None})
        return out

    def _look(self, t, now):
        progress, notices = t.look(now, self.memory)
        folder = os.path.join(self.root, t.id)
        os.makedirs(folder, exist_ok=True)
        for r in t.rows[t.saved:]:
            _append(os.path.join(folder, "rows.jsonl"), r)
        t.saved = len(t.rows)
        if progress:
            _append(os.path.join(folder, "progress.jsonl"), progress)
        for n in notices:
            _append(os.path.join(folder, "notices.jsonl"), n)
        self._save(t, now)

    def _save(self, t, now):
        """寫 track.json；走完、結束、停掉的從在追的拿掉（留在 finished，紀錄丟掉：一包追完就丟）。"""
        _write(os.path.join(self.root, t.id, "track.json"),
               {"id": t.id, "flow": self.flow["name"], "key": t.key, "name": (t.walked or {}).get("name") or t.key, "first": t.first,
                "last": t.last, "last_ts": t.last_ts, "foreign": sorted(t.foreign), "status": t.status, "started": t.started, "at": now, "line": t.line,
                "sent": sorted(t.sent), "sig": t.sig, "reminders": list(t.reminders.values())})
        if t.status != TRACKING:
            t.over, t.rows = now, []
            self.trackers.remove(t)
            self.finished.append(t)
