"""走到哪（檢索；從 tracking.py 拆出來的：框架討論紀錄〈系統框架〉）：照流程卡把一個東西（例：一個工作包）留下的紀錄走一次，
寫成一則進度與完成、結束、出事的通知。全部是程式，不叫 AI。技能 status_check（status.py）、第一關的名單（roster.py）讀一次就丟；
背景監看的追蹤（tracking.py）一直讀、有變才說。

- 開始：技能 track 的參數（名字或編號的開頭；「/track …」或領域 session 交給它的，agent_core/background/track.py 的 run_track）照往前看的範圍裡的紀錄對（find）：名字一樣的先，沒有就編號開頭一樣的（至少 TRACK_ID_MIN 個字），
  再沒有就名字裡有這一段的；好幾個都對到時，還沒結束的只有一個就是它。對不到回空的（照實說）。
- 照卡走一個（Walker）：從那個東西的第一筆往後讀，只留帶著對象或重複那兩節的值的紀錄；有新的就用 flowcards.walk 再走一次、寫那一則進度
  （規劃書 14.2 的寫法；到過的步驟或位置那一段變了才寫一則新的）；完成、結束、出事各說一次。
- 進度的字（框架討論紀錄〈再確認〉第五十七次）：只用卡上的說法；下面附還要多久（left：系統的排程算的）與現在這一步的意思（meaning）。網頁、主對話的背景現況、技能 status_check 都用同一份（notes）。
- 照卡暫停著（flowcards 的 paused；待辦 #189）：進度寫「暫停（卡寫的說法；幾點起，已等多久）」、不寫還沒到哪一步；開始了沒寫現在沒有車在做、暫停之前是哪一台（不寫「開始了，做的車是」）；
  還要多久寫等人處置之前不會往下走、系統沒有預計；字的意思附「暫停」（卡的「暫停的意思」）。
系統的東西只在資料：讀哪裡（讀法檔）、流程卡（步驟與每一步的意思、名字、計畫、一輪與它的意思、提醒）、地圖（欄位連到哪一節）、字典（那一種事件是什麼意思）。
"""
import json
import os
from datetime import datetime

from agent_core.retrieval import datamap, eventdb, flowcards, places
from agent_core.common.config import TRACK_ID_MIN

QUOTES = "「」『』\"'“”‘’ 　"
RUNNING = "還沒做完的"                              # 名字寫「還沒做完的<卡的對象>」（例：還沒做完的工作包）：還沒結束的每一個（find；領域手冊「沒說是哪一個」用）
DONE, ENDED, TROUBLE = "完成", "結束", "出事"   # 通知的三種
RESET = "資料庫重建"                           # 事件資料庫重建或還原過（〈st4d〉）：一個追蹤說一次
TRACKING = "tracking"                          # 存檔的 status：在追的（另外兩種是 done、ended：Walker.look；人停掉的是 tracking.STOPPED）
OK, BAD, WARN = "✓", "✗", "⚠"
NEXT = "在等下一步的紀錄"                      # 走完一輪、下一筆還沒到：再一輪還是最後一步，紀錄來了才知道（不猜）
LEFT = "還要多久"                              # 問「還要多久」AI 會拿「已等 6 秒」來答：寫成資料的一格，放在進度下面（框架討論紀錄〈再確認〉）
NO_ETA = "系統沒有預計（排程只算在路上的車幾點到站）"
LATE_SEC = 10                                  # 排的時間過了這麼久還沒到才說慢了（錄過的 52 次：跟真的到站差 +0.9～-4.3 秒）
NOT_YET = "還沒"                               # 還沒到的那一步寫成一句否定的話：「還沒配到車（已等 6 秒）」（以前寫「配到車…」「正在等：配到車」，AI 都讀成過已經配到了；待辦 #122）
PAST = "。走過的："                            # 還沒做完的：先說現在，走過的接在後面
SENT = "誰送的、幾點送的："                      # 誰送的那一行的開頭（sender）：打包紀錄時照它找送的人的帳號（agent_core/records/pack.py）
NO_SENDER = "紀錄裡沒有寫是誰"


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


class Walker:
    """照卡走一個（流程卡的對象的一個值 key）：rows 是留下的紀錄（帶著對象、或帶著重複的值又不是別的對象的；seen 是它們的認法，saved 是存檔寫了幾筆），
    last 是讀到第幾號、last_ts 是那一筆的時間（〈st4d〉：下一次讀之前看它還是不是原來那一筆）；look 照卡再走一次，回這一次的進度與新的通知。
    status：tracking、done（走到最後一步）、ended（結束的那幾種）。技能 status_check 讀一次就丟；一直追、加上提醒的是背景監看的 tracking.Tracker。"""

    def __init__(self, tid, flow, maps, key, first, events=None, sent=(), sig=""):
        self.id, self.flow, self.maps, self.key, self.first, self.events = tid, flow, maps, key, first, events or {}
        self.values = flowcards.related(flow, maps)[1]
        self.rows, self.last, self.last_ts, self.foreign, self.seen, self.saved = [], first - 1, None, set(), set(), 0
        self.sent, self.sig, self.status, self.walked, self.line, self.started = set(sent), sig, TRACKING, None, "", None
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
        """設的提醒到了沒 → ([到了的], [沒等到的])：只照卡走的沒有提醒（有提醒的是 tracking.Tracker）。"""
        return [], []


def _view(flow, w):
    """走出來的結果裡進度用到的（內容變了才寫新的一則；量的時候照它找每一步第一次出現）：名字、計畫、不重複的步驟 {步驟: [幾點到]}、
    每一輪 {key, label（一輪叫的那個值）, at, again, steps, ended（照卡結束的那一輪才有：卡寫的說法）}、結束的代碼。"""
    return {"name": w["name"], "plan": w["plan"], "steps": w["steps"], "ended": (w["ended"] or {}).get("code"),
            "rounds": [{"key": r["key"], "label": r["values"].get(flow["round"]) if flow["round"] else None, "at": r["at"],
                        "again": r["again"], "steps": r["steps"], **({"ended": r["ended"]["say"]} if r.get("ended") else {})} for r in w["rounds"]],
            **({"paused": w["paused"]["code"]} if w.get("paused") else {})}      # 暫停、接著走都寫一則新的進度；沒有暫停的跟以前一樣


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


def _label(flow, w, k):
    """第 k 輪叫的那個值：開始了的照實際的那一站，還沒開始的照計畫（卡沒寫「一輪」是 None）。"""
    if not flow["round"]:
        return None
    return w["rounds"][k - 1]["values"].get(flow["round"]) if k <= len(w["rounds"]) else w["plan"][k - 1]


def _joined(title, rest):
    """「第 2 站 15 號點「名字」」接後面那一段：名字後面不空格，點沒有名字的空一格；沒有 title 就是後面那一段。"""
    return title + ("" if not title or title.endswith(("」", "）")) else " ") + rest


def _tail(flow, w, memory, now):
    """通知最後的位置那一段：「｜車在哪」（沒有就空的）。"""
    where = _place(flow, w, memory, now)
    return f"｜{'；'.join(where.values())}" if where else ""


def _round_span(r):
    """一輪花了多久：這一輪最早的一步到現在這一步。"""
    return _sec(r["since"]) - min(_sec(t) for ts in r["steps"].values() for t in ts)


def _since(w):
    """在等的從幾點算：現在這一步到的時間；最後一輪照卡結束（例：略過）的從結束的那一筆算。"""
    last = w["rounds"][-1] if w["rounds"] else None
    return last["ended"]["ts"] if last and last.get("ended") else w["since"]


def _waiting(flow, w):
    """等的那一步：這一輪還沒走完是這一輪的下一步；還沒有一輪時是卡上的下一步；走完或照卡結束（例：略過）一輪之後寫 NEXT（再一輪還是最後一步，紀錄來了才知道）。"""
    say = [st["say"] for st in flow["steps"]]
    reps = [st["say"] for st in flow["steps"] if st["repeat"]]
    if w["rounds"]:
        last = w["rounds"][-1]
        return NEXT if last["at"] == reps[-1] or last.get("ended") else reps[reps.index(last["at"]) + 1]
    if w["at"] is None:
        return say[0]
    k = say.index(w["at"]) + 1
    return say[k] if k < len(say) else ""


def line(flow, w, now, memory=None):
    """那一則進度（規劃書 14.2）。還沒做完的先說現在：「名字」（共幾輪，做完幾輪）：正在走的那一輪還沒<下一步>（已等幾秒）｜車在哪。走過的：每一步 ✓、走完的一輪收成
    一格（花了多久）、照卡結束的一輪寫卡的說法（「第 1 站 8：略過」，不算做完）、這一輪走過的每一步。走完、結束的照順序寫到最後一步（結束的那幾種寫 ✗）。
    先說現在：以前整行照順序寫，「第 1 站 …：交給派工 ✓ → 還沒配到車」AI 會接成第 1 站做完了、到了（待辦 #122；五種寫法的比較在框架討論紀錄〈再確認〉）。"""
    say = [st["say"] for st in flow["steps"]]
    reps = [st["say"] for st in flow["steps"] if st["repeat"]]
    lo = next((k for k, st in enumerate(flow["steps"]) if st["repeat"]), len(say))
    word, ended = flow["round"] or "輪", w["ended"]
    parts, done, going = [f"{s} {OK}" for s in say[:lo] if s in w["steps"]], 0, ""
    for k, r in enumerate(w["rounds"], 1):
        name = _round_name(flow, k, r, memory)
        if r.get("ended"):
            parts.append(f"{name}：{r['ended']['say']}")
        elif r["at"] == reps[-1]:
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
    pause = w.get("paused")
    if pause:                                           # 照卡暫停著：不寫還沒到哪一步（不會往下走），寫卡的說法與從幾點起
        head = _joined(going, f"{flowcards.PAUSE}（{pause['say']}；{_clock(pause['ts'])} 起，{_waited(now - _sec(pause['ts']))}）")
    else:
        step = _waiting(flow, w)
        head = _joined(going, step if step == NEXT else NOT_YET + step) + "（" + (_waited(now - _sec(_since(w))) if w["since"] else "還沒有紀錄") + "）"
    return (f"「{w['name']}」" + (f"（{plan} {word}，做完 {done} {word}）" if plan else "") + "：" + head + at
            + (f"{PAST}{' → '.join(parts)}" if parts else ""))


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
    if w.get("paused"):
        return f"{LEFT}：{flowcards.PAUSE}著，等人處置之前不會往下走，系統沒有預計什麼時候接著走。"
    k = len(w["rounds"])
    point = _label(flow, w, k) if k and flow["round"] and not w["rounds"][-1].get("ended") else None      # 略過的那一站不算要去的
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
    wait = _waiting(flow, w)
    none = f"還沒有車在做（{wait if wait == NEXT else NOT_YET + wait}" + (f"，{_waited(now - _sec(_since(w)))}" if w["since"] else "") + "）。"
    pause = w.get("paused")
    if pause:                                           # 暫停著：沒有車在做（以前照最後一輪寫「做的車是 …」，人與 AI 都以為還有車在做；待辦 #189）
        cars = _cars(flow, w["rounds"][-1:], memory) if any(begun) else ""
        return (f"開始了沒：{'開始了' if any(begun) else '還沒開始'}，現在{flowcards.PAUSE}（{pause['say']}；{_clock(pause['ts'])} 起），沒有車在做"
                + (f"；{flowcards.PAUSE}之前做的車是{' ' if cars[0].isascii() else ''}{cars}" if cars else "") + "。")
    if not any(begun):
        return f"開始了沒：還沒開始，{none}"
    last = w["rounds"][-1]
    if last["at"] == reps[-1] or last.get("ended"):      # 走完（或照卡結束）一輪、下一筆還沒到：還有沒有下一輪不猜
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
    stops = "".join(f"，{_joined(_round_name(flow, k, r, memory), r['ended']['say'])}" for k, r in enumerate(w["rounds"], 1) if r.get("ended"))
    return f"做完了沒：{said}（{_clock(end['ts'])}）{stops}{_did(flow, w['rounds'], memory)}。"


def _cars(flow, rounds, memory):
    """這幾輪的紀錄連到的值裡，即時狀態認得的車（「、」接起來；沒有是空的）。"""
    return "、".join(dict.fromkeys(v for r in rounds for node, v in r["values"].items() if node != flow["round"] and memory.knows(v)))


def _did(flow, rounds, memory):
    """「，做的車是 <車>」：_cars 有的才寫；沒有是空的。"""
    cars = _cars(flow, rounds, memory)
    return f"，做的車是{' ' if cars[0].isascii() else ''}{cars}" if cars else ""


def sender(flow, w):
    """誰送的（卡的「送的人」；技能 status_check 的一行）：紀錄裡沒有寫照實說；卡沒寫這一行的是空的。沒有這一行時 AI 會去翻程式碼找，拿事件的代碼當答案（待辦 #135）。"""
    if not flow["sender"] or not w["sent"]:
        return "誰送的：紀錄裡沒有寫。" if flow["sender"] else ""
    return f"{SENT}{w['sender'] or NO_SENDER}，{_clock(w['sent'])}。"


def notes(flow, w, now, memory=None):
    """進度下面給人與給 AI 的那幾行：還要多久（left）、現在這一步的字是什麼意思（meaning）；走完、結束的是 []。網頁、主對話的背景現況、技能 status_check 都用這一份。"""
    return [x for x in (left(flow, w, now, memory), meaning(flow, w)) if x]


def meaning(flow, *walks):
    """進度下面那一行：現在這一步用的字是什麼意思（words_now；好幾個的合成一行，一樣的字只寫一次）；走完、結束的是空的。
    使用者 2026-12-23：進度裡的字要對應知識拓樸裡解釋過的字，不然人看了也會誤會（框架討論紀錄〈再確認〉第五十七次）。"""
    words = {k: v for w in walks for k, v in words_now(flow, w).items()}
    return "字的意思：" + "；".join(f"「{word}」是{what}" for word, what in words.items()) + "。" if words else ""


def words_now(flow, w):
    """現在這一步用的字 → {字: 意思}，照卡寫（flowcards 的 round_meaning、步驟的 meaning）：正在走的「第 k 輪」、最後走過的那一步、在等的那一步；暫停著的不寫在等的那一步、加「暫停」（卡的「暫停的意思」）。"""
    if w["ended"]:
        return {}
    said = {st["say"]: st["meaning"] for st in flow["steps"]}
    now = w["rounds"][-1] if w["rounds"] else None
    pause = w.get("paused")
    wait = _waiting(flow, w)
    words = {f"第 {len(w['rounds'])} {flow['round']}": flow["round_meaning"]} if now and flow["round"] and wait != NEXT else {}
    past = (None if now.get("ended") else now["at"]) if now else w["at"]      # 照卡結束的那一輪（例：略過）進度不寫它走過的步驟
    words.update({s: said[s] for s in (past, None if pause else wait) if s in said})      # 暫停著：進度不寫在等哪一步，不解釋它
    if pause:
        words[flowcards.PAUSE] = flow["pause_meaning"]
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
        each = "、".join(f"第 {k} {word} {r['ended']['say'] if r.get('ended') else _span(_round_span(r))}" for k, r in enumerate(w["rounds"], 1))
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
    """讀事件資料庫：要用的時候才連；讀不到就斷開（那一次照實說），下一次重連。網頁背景的追蹤（agent_core/background/track.py）沒有在追的時候斷開
    （不留著連線）；定期檢查「記了某一種事件」那一種接著讀（agent_core/background/checks.py：latest、upto、after）；技能 status_check 與第一關的名單（roster.py）
    用完就關（close）。limits：連線與查詢最多等多久（eventdb.connect）。"""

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

    def latest(self):
        return self._use(eventdb.latest)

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
