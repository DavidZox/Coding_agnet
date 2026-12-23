"""追蹤（規劃書第 14 節；框架討論紀錄第 5 節〈st4t〉）：照流程卡等一個東西（例：一個工作包）一步一步走——對話裡一則進度一直更新，
完成、結束、出事另外說一則。全部是程式，不叫 AI。

- 開始：技能 track 的參數（名字或編號的開頭；「/track …」或領域 session 交給它的，web_app/track.py 的 run_track）照往前看的範圍裡的紀錄對（find）：名字一樣的先，沒有就編號開頭一樣的（至少 TRACK_ID_MIN 個字），
  再沒有就名字裡有這一段的；好幾個都對到時，還沒結束的只有一個就是它。對不到回空的（照實說）。
- 一個追蹤（Tracker）：從那個東西的第一筆往後讀，只留帶著對象或重複那兩節的值的紀錄；有新的就用 flowcards.walk 再走一次、寫那一則進度
  （規劃書 14.2 的寫法；到過的步驟或位置那一段變了才寫一則新的）；完成、結束、出事各說一次。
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
  （narrow：只認按鈕上的字）；剩一個就是它，剩好幾個或一個都不剩才叫 AI 從程式列的挑（web_app/track.py、agent_core/hear.py）；人按了才等（remind 的 said
  是那一句原話，到了附在提醒後面）。對不到時給人的說法照卡寫、不寫哪一站（hint）。
- 進度的字（框架討論紀錄〈再確認〉第五十七次）：只用卡上的說法；下面附還要多久（left：系統的排程算的）與現在這一步的意思（meaning）。網頁、主對話的背景現況、技能 status_check 都用同一份（notes）。
系統的東西只在資料：讀哪裡（讀法檔）、流程卡（步驟與每一步的意思、名字、計畫、一輪與它的意思、提醒）、地圖（欄位連到哪一節）、字典（那一種事件是什麼意思）。
"""
import json
import os
import re
import time
from datetime import datetime

from agent_core import datamap, eventdb, flowcards, places
from agent_core.config import TRACK_ID_MIN
from agent_core.livestate import Memory

QUOTES = "「」『』\"'“”‘’ 　"
RUNNING = "還沒做完的"                              # 名字寫「還沒做完的<卡的對象>」（例：還沒做完的工作包）：還沒結束的每一個（find；領域手冊「沒說是哪一個」用）
DONE, ENDED, TROUBLE = "完成", "結束", "出事"   # 通知的三種
RESET = "資料庫重建"                           # 事件資料庫重建或還原過（〈st4d〉）：一個追蹤說一次
REMIND, MISSED = "提醒", "沒等到"              # 提醒的通知：那一步到了（或點的時候已經到了）、這一個結束了還沒到
TRACKING, STOPPED = "tracking", "stopped"     # 存檔的 status：在追、人停掉的（另外兩種是 done、ended：Tracker.look）
WAIT, SAID, LOST, CANCELLED, DROPPED = "waiting", "said", "missed", "cancelled", "dropped"   # 一個提醒：在等、說了、沒等到、人取消、停止追蹤收掉
OK, BAD, WARN = "✓", "✗", "⚠"
NEXT = "在等下一步的紀錄"                      # 走完一輪、下一筆還沒到：再一輪還是最後一步，紀錄來了才知道（不猜）
LEFT = "還要多久"                              # 問「還要多久」AI 會拿「已等 6 秒」來答：寫成資料的一格，放在進度下面（框架討論紀錄〈再確認〉）
NO_ETA = "系統沒有預計（排程只算在路上的車幾點到站）"
LATE_SEC = 10                                  # 排的時間過了這麼久還沒到才說慢了（錄過的 52 次：跟真的到站差 +0.9～-4.3 秒）
NOT_YET = "還沒"                               # 還沒到的那一步寫成一句否定的話：「還沒配到車（已等 6 秒）」（以前寫「配到車…」「正在等：配到車」，AI 都讀成過已經配到了；待辦 #122）
PAST = "。走過的："                            # 還沒做完的：先說現在，走過的接在後面


def _sec(ts):
    return datetime.fromisoformat(ts).timestamp()


def _ident(r):
    """同一筆的認法：時間（同一刻寫法不同也算）、哪個程式、原文都一樣。"""
    return datetime.fromisoformat(r["ts"]), r.get("node"), r.get("line")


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
    return "剛開始等" if sec < 1 else f"已等 {_span(sec)}"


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
    """對到好幾個時給人點的那一顆的字（網頁的按鈕；〈st4w〉）：「名字」看得到的最早那一筆的時間、還沒做完或已經結束。"""
    return f"「{c['name']}」{_clock(c['since'])}，{'已經結束' if c['ended'] else '還沒做完'}"


def find(flow, maps, rows, target):
    """說的那一段（asked）照最近的紀錄對 → [對到的 {key, name, ended, since}]（match）；寫「還沒做完的<對象>」（RUNNING）是還沒結束的每一個。"""
    got = candidates(flow, maps, rows)
    return [c for c in got if not c["ended"]] if (target or "").strip(QUOTES) == RUNNING + flow["object"] else match(got, target)


def match(found, target):
    """說的那一段 → found（candidates 的）裡對到的那幾個：名字一樣的先，沒有就編號開頭一樣的（至少 TRACK_ID_MIN 個字），再沒有就名字裡有這一段的；
    好幾個都對到時，還沒結束的只有一個就是它。"""
    target = (target or "").strip(QUOTES)
    if not target:
        return []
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
    """追一個（流程卡的對象的一個值 key）：rows 是留下的紀錄（帶著對象、或帶著重複的值又不是別的對象的；seen 是它們的認法，saved 是存檔寫了幾筆），
    last 是讀到第幾號、last_ts 是那一筆的時間（〈st4d〉：下一次讀之前看它還是不是原來那一筆）；look 照卡再走一次，回這一次的進度與新的通知。
    status：tracking、done（走到最後一步）、ended（結束的那幾種）。reminders：設的提醒 {key: {key, text, set（點的時間）, status, ts（那一步幾點到）, said（用說的設時那一句原話，〈st4r2〉）}}（〈st4r〉）。"""

    def __init__(self, tid, flow, maps, key, first, events=None, sent=(), sig="", reminders=()):
        self.id, self.flow, self.maps, self.key, self.first, self.events = tid, flow, maps, key, first, events or {}
        self.values = flowcards.related(flow, maps)[1]
        self.rows, self.last, self.last_ts, self.foreign, self.seen, self.saved = [], first - 1, None, set(), set(), 0
        self.sent, self.sig, self.status, self.walked, self.line, self.started = set(sent), sig, TRACKING, None, "", None
        self.reminders = {r["key"]: dict(r) for r in reminders}
        self.over = None                                # 走完、結束或停掉的時間

    def feed(self, rows):
        """新讀到的紀錄（照編號）：讀過的（編號不大於 last）不要；帶著別的對象的不留，它帶著的重複的值記成別人的；已經留過的同一筆
        （_ident：資料庫還原過再讀到一次）不再留。"""
        flow = self.flow
        for r in rows:
            if r["id"] <= self.last:
                continue
            self.last, self.last_ts = r["id"], r["ts"]
            mine = self.values(r, flow["object"])
            reps = self.values(r, flow["repeat"]) if flow["repeat"] else []
            if mine and self.key not in mine:
                self.foreign.update(reps)
            elif (self.key in mine or (reps and not set(reps) <= self.foreign)) and _ident(r) not in self.seen:
                self.seen.add(_ident(r))
                self.rows.append(r)

    def reset(self, now):
        """事件資料庫重建或還原過（〈st4d〉）→ [要說的通知]：說一次（RESET，寫讀到的那一號），之後從新的資料庫往前看的範圍的第一筆讀
        （last 歸零）；留下的紀錄照舊（進度不倒退；同一筆再讀到不再留：feed）。"""
        n = {"at": now, "id": f"{RESET} {self.last} {self.last_ts}", "kind": RESET, "ts": None,
             "text": f"「{(self.walked or {}).get('name') or self.key}」{WARN} 事件資料庫重建或還原過（讀到的第 {self.last} 號已經不是原來那一筆）："
                     "進度照已經記下的，之後照新的編號接著追"}
        self.last, self.last_ts = 0, None
        notices = [n] if n["id"] not in self.sent else []
        self.sent.update(x["id"] for x in notices)
        return notices

    def walk(self):
        """照卡把留下的紀錄走一次（walked）。"""
        self.walked = flowcards.walk(self.flow, eventdb.ordered(self.rows), self.key, self.maps)
        return self.walked

    def look(self, now, memory=None):
        """照卡再走一次 → (這一則進度：{at, line, view, place, data_at}，跟上一則一樣是 None；[新的通知 {at, id, kind, text, ts}])。"""
        w = self.walk()
        view, place = _view(self.flow, w), _place(self.flow, w, memory, now)
        sig = json.dumps([view, place], ensure_ascii=False, sort_keys=True)
        progress = None
        if sig != self.sig:
            self.sig, self.line = sig, line(self.flow, w, now, memory)
            progress = {"at": now, "line": self.line, "view": view, "place": place, "data_at": memory.at if memory else None}
        own = _notices(self.flow, w, now, memory, self.events)
        said, lost = self._reminded(w, now, memory)
        ordered = [n for n in own if n["kind"] == TROUBLE] + said + [n for n in own if n["kind"] != TROUBLE] + lost
        notices = [n for n in ordered if n["id"] not in self.sent]
        self.sent.update(n["id"] for n in notices)
        if w["ended"]:
            self.status = "done" if w["ended"]["code"] in self.flow["steps"][-1]["codes"] else "ended"
        return progress, notices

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


def _round_title(flow, k, label, memory):
    """「第 k 站 8 號點「名字」」：一輪叫的那個值（label）是拓樸上的點就寫點的名字。"""
    point = memory.point(label) if memory and label else None
    return f"第 {k} {flow['round'] or '輪'}" + (f" {point or label}" if label else "")


def _round_name(flow, k, r, memory):
    return _round_title(flow, k, r["values"].get(flow["round"]) if flow["round"] else None, memory)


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


def _label(flow, w, k):
    """第 k 輪叫的那個值：開始了的照實際的那一站，還沒開始的照計畫（卡沒寫「一輪」是 None）。"""
    if not flow["round"]:
        return None
    return w["rounds"][k - 1]["values"].get(flow["round"]) if k <= len(w["rounds"]) else w["plan"][k - 1]


def _joined(title, rest):
    """「第 2 站 15 號點「名字」」接後面那一段：名字後面不空格，點沒有名字的空一格；沒有 title 就是後面那一段。"""
    return title + ("" if not title or title.endswith(("」", "）")) else " ") + rest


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


def _has(flat, word):
    """word 在 flat 裡（都去掉空白）；數字開頭、結尾的，前後不能接著數字（「5 號點」不算在「15 號點」裡）。"""
    at = flat.find(word)
    while at >= 0:
        end = at + len(word)
        if not (word[0].isdigit() and at and flat[at - 1].isdigit()) and not (word[-1].isdigit() and end < len(flat) and flat[end].isdigit()):
            return True
        at = flat.find(word, at + 1)
    return False


def narrow(text, options):
    """程式先對（〈st4r2〉）：只認按鈕上的字（options 的 words）——句子裡出現了哪幾個（空白不算），每一個都對得上的時機才留下
    → (對到的字, 留下的)；一個字都沒對到時留下的是空的（交給 AI 從全部挑）。"""
    flat = _plain(text)
    found = list(dict.fromkeys(wd for o in options for wd in o["words"] if _plain(wd) and _has(flat, _plain(wd))))
    return found, [o for o in options if found and all(wd in o["words"] for wd in found)]


def whole(text, flow, options):
    """人說的是整個走完（卡的「整個的說法」，例：整包、全部；可以跟步驟同名——「做完叫我」沒說哪一站，說的是整包），沒有說到第幾輪、哪一點 → 說到的那個字；不是的是空的。
    走完、結束本來就會說一次（always），不用設、也不拿某一輪的步驟湊（待辦 #134；步驟叫「做完」之後，「整包做完叫我」每一輪的「做完」都對得上）。options 是 Board.asks 的每一個時機。"""
    flat, steps = _plain(text), {st["say"] for st in flow["steps"]}
    said = next((w for w in flow["whole"] if _plain(w) in flat), "")
    spots = [_plain(wd) for o in options for wd in o["words"] if wd not in steps and wd != o["name"]]
    if any(_has(flat, x) for x in spots if x) or (flow["round"] and re.search(rf"第[0-9一二兩三四五六七八九十]+個?{re.escape(flow['round'])}", flat)):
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


def _tail(flow, w, memory, now):
    """通知最後的位置那一段：「｜車在哪」（沒有就空的）。"""
    where = _place(flow, w, memory, now)
    return f"｜{'；'.join(where.values())}" if where else ""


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
    """那一則進度（規劃書 14.2）。還沒做完的先說現在：「名字」（共幾輪，做完幾輪）：正在走的那一輪還沒<下一步>（已等幾秒）｜車在哪。走過的：每一步 ✓、走完的一輪收成
    一格（花了多久）、這一輪走過的每一步。走完、結束的照順序寫到最後一步（結束的那幾種寫 ✗）。
    先說現在：以前整行照順序寫，「第 1 站 …：交給派工 ✓ → 還沒配到車」AI 會接成第 1 站做完了、到了（待辦 #122；五種寫法的比較在框架討論紀錄〈再確認〉）。"""
    say = [st["say"] for st in flow["steps"]]
    reps = [st["say"] for st in flow["steps"] if st["repeat"]]
    lo = next((k for k, st in enumerate(flow["steps"]) if st["repeat"]), len(say))
    word, ended = flow["round"] or "輪", w["ended"]
    parts, done, going = [f"{s} {OK}" for s in say[:lo] if s in w["steps"]], 0, ""
    for k, r in enumerate(w["rounds"], 1):
        name = _round_name(flow, k, r, memory)
        if r["at"] == reps[-1]:
            done += 1
            parts.append(f"{name} {OK} 花了 {_span(_round_span(r))}")          # 只寫「✓ 37 秒」，AI 會說成在那一站停留了 37 秒（待辦 #125）
        else:
            going = name + (f"（退回 {r['again']} 次）" if r["again"] else "")
            parts.append((going if ended else f"第 {k} {word}") + "：" + " → ".join(f"{s} {OK}" for s in reps[:reps.index(r["at"]) + 1] if s in r["steps"]))
    parts += [f"{s} {OK}" for s in say[lo + len(reps):] if s in w["steps"]]
    where, plan = _place(flow, w, memory, now), len(w["plan"] or [])
    at = f"｜{'；'.join(where.values())}" if where else ""
    if ended:
        parts += [f"{ended['say']} {BAD}"] if ended["code"] in flow["ends"] else []
        return f"「{w['name']}」" + (f"（{plan} {word}）" if plan else "") + "：" + " → ".join(parts) + at
    waited = _waited(now - _sec(w["since"])) if w["since"] else "還沒有紀錄"
    step = _waiting(flow, w)
    return (f"「{w['name']}」" + (f"（{plan} {word}，做完 {done} {word}）" if plan else "") + "：" + _joined(going, step if step == NEXT else NOT_YET + step)
            + f"（{waited}）{at}" + (f"{PAST}{' → '.join(parts)}" if parts else ""))


def arrival(memory, robot, point, now):
    """這一台照系統的排程還要多久到 point 的一句（「照排程約 28 秒後到 15 號點「名字」（21:41:20）」；過了還沒到照實說）；沒有排是空的。"""
    sec = memory.eta(robot, point, now) if memory is not None and point is not None else None
    if sec is None:
        return ""
    where, clock = memory.point(point) or point, datetime.fromtimestamp(now + sec).strftime("%H:%M:%S")
    if sec <= -LATE_SEC:
        return f"照排程 {clock} 就該到 {where}了，慢了 {_span(-sec)}、還沒到"
    return f"照排程約 {_span(sec)}後到 {where}（{clock}）" if sec >= 1 else f"照排程現在就要到 {where}了"


def left(flow, w, now, memory=None):
    """進度下面的「還要多久」：正在走的那一輪要去的點，系統有排幾點到就寫（arrival）；沒有的（還沒有車、到站在做事）照實說系統沒有預計。走完、結束的是空的。
    整個做完的時間系統沒有算（站上做多久不知道），也寫明。"""
    if w["ended"]:
        return ""
    k = len(w["rounds"])
    point = _label(flow, w, k) if k and flow["round"] else None
    said = next((x for x in (arrival(memory, r, point, now) for r in _robots(flow, w, memory)) if x), "") if memory is not None else ""
    return f"{LEFT}：" + (f"{said}；整個{flow['object']}做完的時間系統沒有預計。" if said else f"{NO_ETA}。")


def route(flow, w, memory=None):
    """這一個要走哪幾輪（卡的「計畫」；例：要去的站：第 1 站 …、第 2 站 …）；沒有計畫、卡沒寫一輪叫什麼的是空的。問「後面還要去哪」用（技能 status_check）。"""
    if not w["plan"] or not flow["round"]:
        return ""
    return f"要去的{flow['round']}：" + "、".join(_round_title(flow, k, _label(flow, w, k), memory) for k in range(1, len(w["plan"]) + 1)) + "。"


def started(flow, w, memory, now):
    """還沒做完的這一個開始了沒、是哪一台在做（技能 status_check 的一行）：哪一步算開始照卡寫的（「開始」）；走完、結束、卡沒寫的是空的。人常問「開始跑了沒」「哪一台在做」，
    只給進度那一行時 AI 要自己推，兩個模型都把「交給派工」說成已經開始跑了（設計筆記 2.267）。"""
    if w["ended"] or not flow["start"]:
        return ""
    word, reps = flow["round"] or "輪", [st["say"] for st in flow["steps"] if st["repeat"]]
    begun = [reps.index(r["at"]) >= reps.index(flow["start"]) for r in w["rounds"]]         # 看現在在哪一步：退回去重新找車的那一輪不算
    ago = f"開始了沒：開始了，做完 {sum(r['at'] == reps[-1] for r in w['rounds'])} {word}"
    none = f"還沒有車在做（{NOT_YET}{_waiting(flow, w)}" + (f"，{_waited(now - _sec(w['since']))}" if w["since"] else "") + "）。"
    if not any(begun):
        return f"開始了沒：還沒開始，{none}"
    last = w["rounds"][-1]
    if last["at"] == reps[-1]:                  # 走完一輪、下一筆還沒到：還有沒有下一輪不猜
        return ago + "。"
    if not begun[-1]:
        return f"{ago}；第 {len(begun)} {word}{none}"
    return f"開始了沒：開始了{_did(flow, [last], memory)}。"


def finished(flow, w, memory):
    """走完、結束的這一個做完了沒、幾點、是哪一台做的（技能 status_check 的一行）；還沒做完的是空的。只有「誰送的」那一行時，e4b 把送的人說成做的人（「由 <送的人> 執行」；設計筆記 2.267）。"""
    end = w["ended"]
    if not end:
        return ""
    said = "做完了" if end["code"] in flow["steps"][-1]["codes"] else f"沒有做完，{end['say']}了"
    return f"做完了沒：{said}（{_clock(end['ts'])}）{_did(flow, w['rounds'], memory)}。"


def _did(flow, rounds, memory):
    """「，做的車是 <車>」：這幾輪的紀錄連到的值裡，即時狀態認得的車；沒有是空的。"""
    cars = "、".join(dict.fromkeys(v for r in rounds for node, v in r["values"].items() if node != flow["round"] and memory.knows(v)))
    return f"，做的車是{' ' if cars[0].isascii() else ''}{cars}" if cars else ""


def sender(flow, w):
    """誰送的（卡的「送的人」；技能 status_check 的一行）：紀錄裡沒有寫照實說；卡沒寫這一行的是空的。沒有這一行時 AI 會去翻程式碼找，拿事件的代碼當答案（待辦 #135）。"""
    if not flow["sender"] or not w["sent"]:
        return "誰送的：紀錄裡沒有寫。" if flow["sender"] else ""
    return f"誰送的、幾點送的：{w['sender'] or '紀錄裡沒有寫是誰'}，{_clock(w['sent'])}。"


def notes(flow, w, now, memory=None):
    """進度下面給人與給 AI 的那幾行：還要多久（left）、現在這一步的字是什麼意思（meaning）；走完、結束的是 []。網頁、主對話的背景現況、技能 status_check 都用這一份。"""
    return [x for x in (left(flow, w, now, memory), meaning(flow, w)) if x]


def meaning(flow, *walks):
    """進度下面那一行：現在這一步用的字是什麼意思（words_now；好幾個的合成一行，一樣的字只寫一次）；走完、結束的是空的。
    使用者 2026-12-23：進度裡的字要對應知識拓樸裡解釋過的字，不然人看了也會誤會（框架討論紀錄〈再確認〉第五十七次）。"""
    words = {k: v for w in walks for k, v in words_now(flow, w).items()}
    return "字的意思：" + "；".join(f"「{word}」是{what}" for word, what in words.items()) + "。" if words else ""


def words_now(flow, w):
    """現在這一步用的字 → {字: 意思}，照卡寫（flowcards 的 round_meaning、步驟的 meaning）：正在走的「第 k 輪」、最後走過的那一步、在等的那一步。"""
    if w["ended"]:
        return {}
    said = {st["say"]: st["meaning"] for st in flow["steps"]}
    now = w["rounds"][-1] if w["rounds"] else None
    wait = _waiting(flow, w)
    words = {f"第 {len(w['rounds'])} {flow['round']}": flow["round_meaning"]} if now and flow["round"] and wait != NEXT else {}
    words.update({s: said[s] for s in (now["at"] if now else w["at"], wait) if s in said})
    return words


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
    tail = _tail(flow, w, memory, now)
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
    """讀事件資料庫（eventdb）給 Board：開始追時找第一筆（first）、之後往後讀（after）、對名字時看往前看的範圍裡那幾種代碼的全部（recent）、
    每次讀之前看讀到的那一筆還是不是原來那一筆（upto：編號不大於它的最後一筆；〈st4d〉）。"""

    def __init__(self, conn, cfg):
        self.conn, self.cfg = conn, cfg

    def first(self, pairs):
        return eventdb.first(self.conn, self.cfg, pairs)

    def after(self, last):
        return eventdb.catch_up(self.conn, self.cfg, last)

    def recent(self, wanted):
        return eventdb.recent(self.conn, self.cfg, wanted)

    def upto(self, ident):
        return eventdb.upto(self.conn, self.cfg, ident)


class Source(Events):
    """讀事件資料庫：要用的時候才連；讀不到就斷開（那一次照實說），下一次重連。網頁背景的追蹤（web_app/track.py）沒有在追的時候斷開
    （不留著連線）；技能 status_check 與第一關的名單（roster.py）用完就關（close）。limits：連線與查詢最多等多久（eventdb.connect）。"""

    def __init__(self, cfg, **limits):
        super().__init__(None, cfg)
        self.limits = limits

    def _use(self, read, *args):
        if self.conn is None:
            self.conn = eventdb.connect(self.cfg, **self.limits)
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


def setup(base, path):
    """讀法檔（<服務>.service.json）的 track 一節 → ({flow, maps, places, db, words, events, url, title}, [寫錯的地方])；沒有這一節是 (None, [])。
    track：flow（流程卡的節名）、dictionary（字典，跟讀法檔放在一起的那個檔名：topology 是位置的說法、events 是每一種事件的說明）；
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
        with open(os.path.join(os.path.dirname(path), str(track.get("dictionary"))), encoding="utf-8") as f:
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
