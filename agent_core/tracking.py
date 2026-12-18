"""追蹤（規劃書第 14 節；框架討論紀錄第 5 節〈st4t〉）：照流程卡等一個東西（例：一個工作包）一步一步走——對話裡一則進度一直更新，
完成、結束、出事另外說一則。全部是程式，不叫 AI。

- 開始：「/track …」「追蹤 …」後面那一段（asked）照往前看的範圍裡的紀錄對（find）：名字一樣的先，沒有就編號開頭一樣的（至少 TRACK_ID_MIN 個字），
  再沒有就名字裡有這一段的；好幾個都對到時，還沒結束的只有一個就是它。對不到回空的（交回一般的對話）。
- 一個追蹤（Tracker）：從那個東西的第一筆往後讀，只留帶著對象或重複那兩節的值的紀錄；有新的就用 flowcards.walk 再走一次、寫那一則進度
  （規劃書 14.2 的寫法；到過的步驟或位置那一段變了才寫一則新的）；完成、結束、出事各說一次。
- 一組追蹤（Board）：tick 一次讀一次新的紀錄給每一個；有在追的時候才讀即時狀態、更新狀態記憶（livestate.Memory），沒有在追就不讀、清掉
  （使用者 2026-12-18：「追蹤時就好，有需要在記感覺比較合理」）。存檔在 root/<編號>/：track.json（追的是哪一個、從第幾號、讀到第幾號、
  最新的那一則、送過的通知）、progress.jsonl（每一則進度）、notices.jsonl（每一則通知）；重新開的時候（resume）從存檔接著讀，送過的不再送。
系統的東西只在資料：讀哪裡（讀法檔）、流程卡（步驟、名字、計畫、一輪）、地圖（欄位連到哪一節）、字典（那一種事件是什麼意思）。
"""
import json
import os
import re
import time
from datetime import datetime

from agent_core import datamap, eventdb, flowcards, places
from agent_core.config import TRACK_ID_MIN
from agent_core.livestate import Memory

ASK = ("/track", "追蹤")                      # 開始追的說法（程式認的）；後面那一段是名字或編號
QUOTES = "「」『』\"'“”‘’ 　"
DONE, ENDED, TROUBLE = "完成", "結束", "出事"   # 通知的三種
TRACKING, STOPPED = "tracking", "stopped"     # 存檔的 status：在追、人停掉的（另外兩種是 done、ended：Tracker.look）
OK, BAD, WARN = "✓", "✗", "⚠"
NEXT = "下一步"                                # 走完一輪、下一筆還沒到：再一輪還是最後一步，紀錄來了才知道（不猜）


def asked(text):
    """「/track …」「追蹤 …」→ 後面那一段（去掉引號與空白）；不是這樣開頭的（「/tracking」也不是）、後面沒有東西的回 None。"""
    text = (text or "").strip()
    for word in ASK:
        rest = text[len(word):] if text.startswith(word) else None
        if rest is None or (word.isascii() and rest[:1] and rest[:1] not in QUOTES + "\t"):
            continue
        return rest.strip(QUOTES) or None
    return None


def _sec(ts):
    return datetime.fromisoformat(ts).timestamp()


def _clock(ts):
    """紀錄的時間（ISO 8601）→ 這台機器的時區的「時:分:秒」。"""
    return datetime.fromisoformat(ts).astimezone().strftime("%H:%M:%S")


def _span(sec):
    """秒數 →「36 秒」「1 分 27 秒」「2 小時 5 分」（四捨五入到秒：0.5 進位）。"""
    s = int(max(sec, 0) + 0.5)
    if s < 60:
        return f"{s} 秒"
    if s < 3600:
        return f"{s // 60} 分" + (f" {s % 60} 秒" if s % 60 else "")
    return f"{s // 3600} 小時" + (f" {s % 3600 // 60} 分" if s % 3600 // 60 else "")


def _waited(sec):
    return "等了不到 1 秒" if sec < 1 else f"等了 {_span(sec)}"


def codes(flow):
    """對名字時要看的代碼：名字那一種、不重複的步驟（開始與最後一步）、結束的那幾種。"""
    got = {c for st in flow["steps"] if not st["repeat"] for c in st["codes"]} | set(flow["ends"])
    return sorted(got | ({flow["label"][0]} if flow["label"] else set()))


def candidates(flow, maps, rows):
    """往前看的範圍裡的紀錄（codes 那幾種，新的在前）→ [{key, name, ended, since}]：對象的值、名字（卡的「名字」那一欄，沒有是值本身）、
    結束了沒（走到最後一步或結束的那幾種）、看得到的最早那一筆的時間；照紀錄的順序（新的在前）。"""
    _, values = flowcards.related(flow, maps)
    last = set(flow["steps"][-1]["codes"]) | set(flow["ends"])
    out = {}
    for r in rows:
        fields = r.get("fields") or {}
        for key in values(r, flow["object"]):
            c = out.setdefault(key, {"key": key, "name": key, "ended": False})
            c["since"] = r.get("ts")
            if flow["label"] and r.get("code") == flow["label"][0] and fields.get(flow["label"][1]):
                c["name"] = str(fields[flow["label"][1]])
            c["ended"] = c["ended"] or r.get("code") in last
    return list(out.values())


def choice(c):
    """對到好幾個時給人點的那一顆的字（網頁的按鈕；〈st4w〉）：「名字」看得到的最早那一筆的時間、還在走或已經結束。"""
    return f"「{c['name']}」{_clock(c['since'])}，{'已經結束' if c['ended'] else '還在走'}"


def find(flow, maps, rows, target):
    """說的那一段（asked）照最近的紀錄對 → [對到的 {key, name, ended, ts}]：名字一樣的先，沒有就編號開頭一樣的（至少 TRACK_ID_MIN 個字），
    再沒有就名字裡有這一段的；好幾個都對到時，還沒結束的只有一個就是它。"""
    target = (target or "").strip(QUOTES)
    if not target:
        return []
    found = candidates(flow, maps, rows)
    got = ([c for c in found if c["name"] == target]
           or [c for c in found if len(target) >= TRACK_ID_MIN and c["key"].startswith(target)]
           or [c for c in found if target in c["name"]])
    live = [c for c in got if not c["ended"]]
    return live if len(got) > 1 and len(live) == 1 else got


def _explain(events, code):
    """字典裡那一種事件的說明的第一句（沒有是空的）。"""
    meaning = str(((events or {}).get(code) or {}).get("meaning") or "")
    return meaning.split("。", 1)[0] + "。" if "。" in meaning else meaning


def _fields(fields, skip):
    """紀錄的欄位 →「k=v，k=v」：值是對象或一輪的編號的不寫（很長、進度已經寫了是哪一個）。"""
    return "，".join(f"{k}={v}" for k, v in (fields or {}).items() if str(v) not in skip and v not in (None, ""))


class Tracker:
    """追一個（流程卡的對象的一個值 key）：rows 是留下的紀錄（帶著對象、或帶著重複的值又不是別的對象的），last 是讀到第幾號；
    look 照卡再走一次，回這一次的進度與新的通知。status：tracking、done（走到最後一步）、ended（結束的那幾種）。"""

    def __init__(self, tid, flow, maps, key, first, events=None, sent=(), sig=""):
        self.id, self.flow, self.maps, self.key, self.first, self.events = tid, flow, maps, key, first, events or {}
        self.values = flowcards.related(flow, maps)[1]
        self.rows, self.last, self.foreign = [], first - 1, set()
        self.sent, self.sig, self.status, self.walked, self.line, self.started = set(sent), sig, TRACKING, None, "", None
        self.over = None                                # 走完、結束或停掉的時間

    def feed(self, rows):
        """新讀到的紀錄（照編號）：讀過的（編號不大於 last）不要；帶著別的對象的不留，它帶著的重複的值記成別人的。"""
        flow = self.flow
        for r in rows:
            if r["id"] <= self.last:
                continue
            self.last = r["id"]
            mine = self.values(r, flow["object"])
            reps = self.values(r, flow["repeat"]) if flow["repeat"] else []
            if self.key in mine:
                self.rows.append(r)
            elif mine:
                self.foreign.update(reps)
            elif reps and not set(reps) <= self.foreign:
                self.rows.append(r)

    def look(self, now, memory=None):
        """照卡再走一次 → (這一則進度：{at, line, view, place, data_at}，跟上一則一樣是 None；[新的通知 {at, id, kind, text, ts}])。"""
        w = self.walked = flowcards.walk(self.flow, eventdb.ordered(self.rows), self.key, self.maps)
        view, place = _view(self.flow, w), _place(self.flow, w, memory, now)
        sig = json.dumps([view, place], ensure_ascii=False, sort_keys=True)
        progress = None
        if sig != self.sig:
            self.sig, self.line = sig, line(self.flow, w, now, memory)
            progress = {"at": now, "line": self.line, "view": view, "place": place, "data_at": memory.at if memory else None}
        notices = [n for n in _notices(self.flow, w, now, memory, self.events) if n["id"] not in self.sent]
        self.sent.update(n["id"] for n in notices)
        if w["ended"]:
            self.status = "done" if w["ended"]["code"] in self.flow["steps"][-1]["codes"] else "ended"
        return progress, notices


def _view(flow, w):
    """走出來的結果裡進度用到的（內容變了才寫新的一則；量的時候照它找每一步第一次出現）：名字、計畫、不重複的步驟 {步驟: [幾點到]}、
    每一輪 {key, label（一輪叫的那個值）, at, again, steps}、結束的代碼。"""
    return {"name": w["name"], "plan": w["plan"], "steps": w["steps"], "ended": (w["ended"] or {}).get("code"),
            "rounds": [{"key": r["key"], "label": r["values"].get(flow["round"]) if flow["round"] else None, "at": r["at"],
                        "again": r["again"], "steps": r["steps"]} for r in w["rounds"]]}


def _robots(flow, w, memory):
    """這一輪連到的值裡，是即時狀態列的車的（這一輪還沒有就往前一輪找）。"""
    if memory is None:
        return []
    for r in reversed(w["rounds"]):
        got = [v for node, v in r["values"].items() if node != flow["round"] and memory.knows(v)]
        if got:
            return got
    return []


def _place(flow, w, memory, now):
    """位置那一段：{車: 狀態記憶說的}。"""
    return {robot: memory.say(robot, now) for robot in _robots(flow, w, memory)}


def _round_name(flow, k, r, memory):
    """「第 k 站 8 號點「名字」」：一輪叫的那個值是拓樸上的點就寫點的名字。"""
    label = r["values"].get(flow["round"]) if flow["round"] else None
    point = memory.point(label) if memory and label else None
    return f"第 {k} {flow['round'] or '輪'}" + (f" {point or label}" if label else "")


def _round_span(r):
    """一輪花了多久：這一輪最早的一步到現在這一步。"""
    return _sec(r["since"]) - min(_sec(t) for ts in r["steps"].values() for t in ts)


def _waiting(flow, w):
    """等的那一步：這一輪還沒走完是這一輪的下一步；還沒有一輪時是卡上的下一步；走完一輪之後寫 NEXT（再一輪還是最後一步，紀錄來了才知道）。"""
    say = [st["say"] for st in flow["steps"]]
    reps = [st["say"] for st in flow["steps"] if st["repeat"]]
    if w["rounds"]:
        last = w["rounds"][-1]["at"]
        return NEXT if last == reps[-1] else reps[reps.index(last) + 1]
    if w["at"] is None:
        return say[0]
    k = say.index(w["at"]) + 1
    return say[k] if k < len(say) else ""


def line(flow, w, now, memory=None):
    """那一則進度（規劃書 14.2）：「名字」（共幾輪）：做完的步驟 ✓ → 走完的一輪收成一格（花了多久）→ 正在走的那一輪每一步 →
    等的那一步…（等了幾秒）｜車在哪。結束的那幾種寫 ✗。"""
    say = [st["say"] for st in flow["steps"]]
    reps = [st["say"] for st in flow["steps"] if st["repeat"]]
    lo = next((k for k, st in enumerate(flow["steps"]) if st["repeat"]), len(say))
    parts = [f"{s} {OK}" for s in say[:lo] if s in w["steps"]]
    for k, r in enumerate(w["rounds"], 1):
        name = _round_name(flow, k, r, memory)
        if r["at"] == reps[-1]:
            parts.append(f"{name} {OK} {_span(_round_span(r))}")
        else:
            again = f"（退回 {r['again']} 次）" if r["again"] else ""
            parts.append(f"{name}{again}：" + " → ".join(f"{s} {OK}" for s in reps[:reps.index(r["at"]) + 1] if s in r["steps"]))
    parts += [f"{s} {OK}" for s in say[lo + len(reps):] if s in w["steps"]]
    ended = w["ended"]
    if ended and ended["code"] in flow["ends"]:
        parts.append(f"{ended['say']} {BAD}")
    elif not ended:
        waited = _waited(now - _sec(w["since"])) if w["since"] else "還沒有紀錄"
        parts.append(f"{_waiting(flow, w)}…（{waited}）")
    head = f"「{w['name']}」" + (f"（{len(w['plan'])} {flow['round'] or '輪'}）" if w["plan"] else "") + "："
    where = _place(flow, w, memory, now)
    return head + " → ".join(parts) + (f"｜{'；'.join(where.values())}" if where else "")


def _stopped(flow, w, memory):
    """結束時停在哪：「第 k 站 …的「到站」」（在一輪裡）或「「收下」」（不重複的步驟）。"""
    if w["at"] is None:
        return "還沒有走到任何一步"
    if w["rounds"] and w["at"] in [st["say"] for st in flow["steps"] if st["repeat"]]:
        return f"{_round_name(flow, len(w['rounds']), w['rounds'][-1], memory)}的「{w['at']}」"
    return f"「{w['at']}」"


def _notices(flow, w, now, memory, events):
    """完成、結束、出事 → [{at, id, kind, text, ts}]：id 一樣的只說一次（完成、結束各一次；出事一筆紀錄一次）。"""
    rounds = {r["key"]: (k, r) for k, r in enumerate(w["rounds"], 1)}
    skip = {w["key"], *rounds}
    where = _place(flow, w, memory, now)
    tail = f"｜{'；'.join(where.values())}" if where else ""
    word = flow["round"] or "輪"
    out = []
    for t in w["trouble"]:
        k, r = rounds.get(t["round"], (None, None))
        at = f"（{_round_name(flow, k, r, memory)}）" if r else ""
        detail = _fields(t["fields"], skip)
        out.append({"at": now, "id": f"{TROUBLE} {t['ts']} {t['code']}", "kind": TROUBLE, "ts": t["ts"],
                    "text": f"「{w['name']}」{TROUBLE} {WARN} {_clock(t['ts'])}{at}：{t['level']} {t['code']} {_explain(events, t['code'])}"
                            + (f"（{detail}）" if detail else "") + tail})
    ended = w["ended"]
    if not ended:
        return out
    times = [(s, x) for s, ts in w["steps"].items() for x in ts] + [(s, x) for r in w["rounds"] for s, ts in r["steps"].items() for x in ts]
    first = min(times, key=lambda st: _sec(st[1])) if times else (ended["say"], ended["ts"])
    took = f"，{first[0]}後 {_span(_sec(ended['ts']) - _sec(first[1]))}"
    if ended["code"] in flow["steps"][-1]["codes"]:
        each = "、".join(f"第 {k} {word} {_span(_round_span(r))}" for k, r in enumerate(w["rounds"], 1))
        out.append({"at": now, "id": DONE, "kind": DONE, "ts": ended["ts"],
                    "text": f"「{w['name']}」{ended['say']} {OK} {_clock(ended['ts'])}{took}" + (f"（{each}）" if each else "") + tail})
    else:
        detail = _fields(ended.get("fields"), skip)
        out.append({"at": now, "id": ENDED, "kind": ENDED, "ts": ended["ts"],
                    "text": f"「{w['name']}」{ended['say']} {BAD} {_clock(ended['ts'])}{took}，停在{_stopped(flow, w, memory)}：{_explain(events, ended['code'])}"
                            + (f"（{detail}）" if detail else "") + tail})
    return out


class Events:
    """讀事件資料庫（eventdb）給 Board：開始追時找第一筆（first）、之後往後讀（after）、對名字時看往前看的範圍裡那幾種代碼的全部（recent）。"""

    def __init__(self, conn, cfg):
        self.conn, self.cfg = conn, cfg

    def first(self, pairs):
        return eventdb.first(self.conn, self.cfg, pairs)

    def after(self, last):
        return eventdb.catch_up(self.conn, self.cfg, last)

    def recent(self, wanted):
        return eventdb.recent(self.conn, self.cfg, wanted)


def setup(base, path):
    """讀法檔（services/<服務>.json）的 track 一節 → ({flow, maps, places, db, words, events, url, title}, [寫錯的地方])；沒有這一節是 (None, [])。
    track：flow（流程卡的節名）、dictionary（字典，技能書底下的相對路徑：topology 是位置的說法、events 是每一種事件的說明）；
    讀事件照同一份的 events_db、車在哪照 places、網頁的位址照 url（env 有設用 env）。"""
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    track = spec.get("track")
    if track is None:
        return None, []
    db, bad = eventdb.load(path)
    cfg, more = places.load(path)
    problems = bad + more + ([] if db else ["沒有 events_db"]) + ([] if cfg else ["沒有 places"])
    flow = next((fl for fl in flowcards.load(base)[0] if fl["name"] == track.get("flow")), None)
    if flow is None:
        problems.append(f"流程卡沒有〈{track.get('flow')}〉這一節")
    try:
        with open(os.path.join(base, str(track.get("dictionary"))), encoding="utf-8") as f:
            words = json.load(f)
    except (OSError, ValueError) as e:
        words = {}
        problems.append(f"讀不到字典 {track.get('dictionary')}：{type(e).__name__}")
    url = spec.get("url") or {}
    if problems:
        return None, problems
    return {"flow": flow, "maps": datamap.load(base)[0], "places": cfg, "db": db, "words": words.get("topology") or {},
            "events": words.get("events") or {}, "url": os.environ.get(url.get("env") or "") or url.get("default"),
            "title": spec.get("title") or os.path.basename(path)}, []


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

    def resume(self):
        """從存檔接著追（harness 重新開）：root 底下還在追的（track.json 的 status 是 tracking、同一張卡）每一個從第一筆往後重讀，
        送過的通知不再送 → [編號]。"""
        got = []
        for tid in sorted(os.listdir(self.root)) if os.path.isdir(self.root) else []:
            try:
                with open(os.path.join(self.root, tid, "track.json"), encoding="utf-8") as f:
                    saved = json.load(f)
            except (OSError, ValueError):
                continue
            if saved.get("status") != TRACKING or saved.get("flow") != self.flow["name"] or any(t.id == tid for t in self.trackers):
                continue
            t = Tracker(tid, self.flow, self.maps, saved["key"], saved["first"], self.events, saved.get("sent") or [], saved.get("sig") or "")
            t.line, t.started = saved.get("line") or "", saved.get("started")
            t.feed(self.source.after(saved["first"] - 1)[0])
            self.trackers.append(t)
            got.append(tid)
        return got

    def tick(self):
        """讀一次：新的紀錄給每一個追蹤、有在追的時候讀即時狀態，寫進度與通知；走完的拿掉，沒有在追的就清掉狀態記憶。"""
        if not self.trackers:
            self.memory = None
            return
        rows = self.source.after(min(t.last for t in self.trackers))[0]
        self._live()
        now = self.clock()
        for t in list(self.trackers):
            t.feed(rows)
            self._look(t, now)
        if not self.trackers:
            self.memory = None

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
        """人停掉一個（網頁的「停止追蹤」）：之後不再讀、不再寫，存檔的 status 是 stopped（重新開也不接）→ 有這一個在追是 True。"""
        t = next((t for t in self.trackers if t.id == tid), None)
        if t is None:
            return False
        t.status = STOPPED
        self._save(t, self.clock())
        if not self.trackers:
            self.memory = None
        return True

    def view(self, keep):
        """給網頁看的（〈st4w〉）：在追的與 keep 秒內走完、停掉的 → [{id, key, name, status, started, at, line, view, notices}]。在追的那一則用現在的
        時間（at）再寫一次（「等了幾秒」照現在算；存檔照舊是步驟或位置變了才寫一則），走完的是最後那一則；通知照存檔（網頁照 id 只顯示一次）。
        超過 keep 秒的從 finished 拿掉。"""
        now = self.clock()
        self.finished = [t for t in self.finished if now - t.over <= keep]
        out = []
        for t in self.trackers + self.finished:
            live = t.status == TRACKING and t.walked is not None
            out.append({"id": t.id, "key": t.key, "name": (t.walked or {}).get("name") or t.key, "status": t.status, "started": t.started, "at": now,
                        "line": line(self.flow, t.walked, now, self.memory) if live else t.line,
                        "view": _view(self.flow, t.walked) if t.walked else None,
                        "notices": _read(os.path.join(self.root, t.id, "notices.jsonl"))})
        return out

    def _look(self, t, now):
        progress, notices = t.look(now, self.memory)
        folder = os.path.join(self.root, t.id)
        os.makedirs(folder, exist_ok=True)
        if progress:
            _append(os.path.join(folder, "progress.jsonl"), progress)
        for n in notices:
            _append(os.path.join(folder, "notices.jsonl"), n)
        self._save(t, now)

    def _save(self, t, now):
        """寫 track.json；走完、結束、停掉的從在追的拿掉（留在 finished，紀錄丟掉：一包追完就丟）。"""
        _write(os.path.join(self.root, t.id, "track.json"),
               {"id": t.id, "flow": self.flow["name"], "key": t.key, "name": (t.walked or {}).get("name") or t.key, "first": t.first,
                "last": t.last, "status": t.status, "started": t.started, "at": now, "line": t.line,
                "sent": sorted(t.sent), "sig": t.sig})
        if t.status != TRACKING:
            t.over, t.rows = now, []
            self.trackers.remove(t)
            self.finished.append(t)
