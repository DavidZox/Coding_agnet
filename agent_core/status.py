"""人問一台車在哪、一個東西（例：工作包）走到哪（docs/框架討論紀錄.md〈問現況〉：第三十九次定案；第四十一次定了一個技能，程式看名字決定——
使用者「能夠讓程式處理的，就讓程式去處理，系統裡面沒有的才會需要ai」）。全部是程式，不叫 AI：
- 人說的名字是即時狀態列的車（名字一樣，或大小寫不同、只有一台）→ 那一台的一句話（places.describe；還沒到要去的那一點的下面多一行還要多久：tracking.arrival，系統的排程算的）；手上、保留給的那一包寫名字
  （名字照追蹤認的方法從事件讀：tracking.candidates；讀不到照舊寫編號、附一句讀不到）。對象寫 ALL（全部）→ 即時狀態列的每一台各一句
  （places.describe 本來就一次算每一台；待辦 #110：問每一台時一台一台叫，步數就用完了）。
- 不是車 → 照追蹤對名字（tracking.find：名字一樣的先、編號開頭、名字裡有；好幾個都對到時還沒結束的只有一個就是它）：對到一個，從它的第一筆
  讀到現在、照流程卡走一次（tracking.Tracker，跟網頁背景的追蹤同一份）→ 進度那一行（tracking.line；還在走的接車在哪，下面附還要多久與這一步的字是什麼意思：tracking.notes）與出事、完成、結束的
  通知（不接車在哪：做完的車可能已經去做別的；最近 BACKGROUND_NOTICES 則，跟背景現況一樣）；好幾個列出來給人挑；對不到照實說、列車與最近的。
- 開頭寫資料是幾點的（待辦 #85：網頁的資料是讀的時間減掉資料多舊，事件寫讀到的最後一筆的時間；網頁比事件晚 0.3～2 秒）；網頁的資料超過
  LIVE_STALE_SEC 秒沒有新的照實說（不一定是現在）。
- 網頁的拓樸、即時狀態讀不到 → [ERROR]；只有在走的那一頁讀不到 → 照樣答（位置只照即時狀態，跟網頁背景的追蹤一樣：livestate.Memory.update），
  開頭照實寫哪一頁、為什麼讀不到（第四十三次）。
不存檔、不連線：讀網頁（get：路由 → 回應本體，讀不到回 None 或丟例外）與事件資料庫（source：tracking.Events 那幾種讀法，讀不到丟例外）由呼叫的人給
（技能 status_check、模擬的核對、評測的假世界）。系統的東西只在資料：讀法檔（places、events_db、track）、流程卡、地圖、字典；這裡沒有任何系統的名稱。"""
from datetime import datetime

from agent_core import flowcards, tracking
from agent_core.config import BACKGROUND_NOTICES, LIVE_STALE_SEC, TRACK_CHOICES_MAX
from agent_core.livestate import Memory

ROBOT, ROBOTS, THING, CHOICES = "robot", "robots", "thing", "choices"   # 對到的是：一台車、每一台車、流程卡的一個對象、好幾個（給人挑）
ALL = "全部"                                             # 對象寫這個：每一台車
NEED = ("topology", "state")                             # 讀一次網頁一定要讀到的（讀法檔 places 的這兩節的 get）；在走的（moving）讀不到照樣答


def _hms(sec):
    return datetime.fromtimestamp(sec).strftime("%H:%M:%S")


def _stamp(ts):
    """紀錄的時間（ISO 8601）→ 這台機器的時區的「時:分:秒」。"""
    return datetime.fromisoformat(ts).astimezone().strftime("%H:%M:%S")


def _why(e):
    return f"{type(e).__name__}: {' '.join(str(e).split())[:300]}".rstrip(": ")


def _fail(text):
    return {"kind": None, "text": f"[ERROR] {text}"}


def _db_fail(lead, e):
    return _fail(f"{lead}，讀不到：{_why(e)}。下一步：把這個原因照實告訴使用者（事件資料庫沒開、連線設定或帳號不對）。")


def page(get, path):
    """讀網頁的一頁 → (回應本體, "")；讀不到、不是 JSON 物件 → (None, 「路由：原因」)。"""
    try:
        body = get(path)
    except Exception as e:          # noqa: BLE001  讀不到：照原因說
        return None, f"{path}：{_why(e)}"
    if not isinstance(body, dict):
        return None, f"{path}：{'讀不到' if body is None else '回應不是 JSON 物件'}"
    return body, ""


def _web(cfg, get):
    """讀一次網頁 → ({topology, state, moving}, 拓樸或即時狀態讀不到的原因, 在走的讀不到的原因)。拓樸、即時狀態讀不到 → (None, 原因, "")；
    在走的讀不到照樣回（moving 是 None）。"""
    got = {}
    for part in NEED:
        got[part], why = page(get, cfg[part]["get"])
        if why:
            return None, why, ""
    got["moving"], missing = page(get, cfg["moving"]["get"])
    return got, "", missing


def _robot(live, target):
    """人說的名字是即時狀態列的哪一台：名字一樣的；沒有就大小寫不同、只有一台的。"""
    if target in live.robots:
        return target
    same = [r for r in live.robots if r.casefold() == target.casefold()]
    return same[0] if len(same) == 1 else None


def _when(live, now, missing):
    """網頁的資料是幾點的；超過 LIVE_STALE_SEC 秒沒有新的照實說；在走的讀不到照實說（missing：「路由：原因」）。"""
    old = now - live.at
    return (f"網頁的資料是 {_hms(live.at)} 的" + (f"，已經 {int(old)} 秒沒有新的，不一定是現在" if old > LIVE_STALE_SEC else "")
            + (f"；在走的路段讀不到（{missing}），位置只照即時狀態" if missing else ""))


def _sentences(parts, live, rids, source):
    """這幾台各一句（places.describe），手上、保留給的那一包的「<word> <編號>」換成「<word>「名字」」（名字就是編號的不換；都沒有工作不讀事件）
    → ([一句], 名字讀不到時附的那一句)。"""
    word, flow = parts["places"]["say"]["package"], parts["flow"]
    facts = [live.robots[r] for r in rids]
    keys = [[k for k in ((f["work"] or {}).get("package"), (f["work"] or {}).get("reserved")) if k] for f in facts]
    names, note = {}, ""
    if any(keys):
        try:
            names = {c["key"]: c["name"] for c in tracking.candidates(flow, parts["maps"], source.recent(tracking.codes(flow)))}
        except Exception as e:      # noqa: BLE001  車照樣寫，名字照實說讀不到
            note = f"（{word}的名字讀不到：事件資料庫讀不到，{_why(e)}；上面寫的是編號）"
    out = []
    for fact, mine in zip(facts, keys):
        text = fact["text"]
        for key in mine:
            if names.get(key, key) != key:
                text = text.replace(f"{word} {key}", f"{word}「{names[key]}」")
        out.append(text)
    return out, note


def _robot_answer(parts, live, rid, source, now, when):
    (say,), note = _sentences(parts, live, [rid], source)
    fact = live.robots[rid]
    said = tracking.arrival(live, rid, (fact["work"] or {}).get("target"), now)
    left = [f"{tracking.LEFT}：{said or tracking.NO_ETA}。"] if said or fact["where"]["kind"] == "on_edge" else []       # 要去哪裡、還沒到的才寫
    return {"kind": ROBOT, "key": rid, "say": say, "data_at": live.at,
            "text": "\n".join([f"[PASS] {rid} 現在在哪（{when}）", say] + left + ([note] if note else []))}


def _robots_answer(parts, live, source, when):
    """對象寫 ALL：即時狀態列的每一台各一句（沒有車照實寫）。"""
    rids = list(live.robots)
    say, note = _sentences(parts, live, rids, source)
    return {"kind": ROBOTS, "robots": dict(zip(rids, say)), "data_at": live.at,
            "text": "\n".join([f"[PASS] 即時狀態裡的 {len(rids)} 台車現在在哪（{when}）"] + [f"- {x}" for x in say] + ([note] if note else []))}


def _thing_answer(parts, live, found, source, now, when):
    flow, maps = parts["flow"], parts["maps"]
    key = found["key"]
    try:
        first = source.first([(f, key) for f in flowcards.fields_to(maps, flow["object"])])
        rows = source.after(first - 1)[0] if first is not None else []
    except Exception as e:          # noqa: BLE001  讀不到事件資料庫：照原因說
        return _db_fail(f"「{found['name']}」的紀錄要讀事件資料庫", e)
    if first is None or not rows:
        return _fail(f"「{found['name']}」的第一筆讀不到（可能剛好超出往前看的範圍）。下一步：再查一次；還是一樣就照實告訴使用者。")
    t = tracking.Tracker("", flow, maps, key, first, parts["events"])
    t.feed(rows)
    naming = Memory(parts["places"], parts["words"], live.topo)      # 只有拓樸：點叫什麼名字照寫，通知不接車在哪
    _, notices = t.look(now, naming)
    w, running = t.walked, t.status == tracking.TRACKING
    line, under = tracking.line(flow, w, now, live if running else naming), tracking.notes(flow, w, now, live)
    shown = [n["text"] for n in notices][-BACKGROUND_NOTICES:]
    more = len(notices) - len(shown)
    state = "走到哪" if running else "已經走完" if t.status == "done" else "已經結束"
    head = f"[PASS] 「{w['name']}」{state}（事件讀到 {_stamp(t.last_ts)}" + (f"、{when}" if running else "") + "）"
    body = [line] + under + [f"- 通知：{x}" for x in shown] + ([f"（之前還有 {more} 則通知沒列）"] if more else [])
    return {"kind": THING, "key": key, "name": w["name"], "status": t.status, "line": line, "notes": under, "notices": shown, "data_at": live.at,
            "events_at": t.last_ts, "text": "\n".join([head] + body)}


def ask(parts, target, source, get, now):
    """parts：tracking.setup 的結果；target：人說的名字（引號、前後的空白去掉）或 ALL；source：讀事件；get(路由) → 網頁的回應本體；now：現在（epoch 秒）
    → {kind: ROBOT／ROBOTS／THING／CHOICES／None（[ERROR]）, text（第一行 [PASS]／[ERROR]）, …}：車多 key、say、data_at；每一台多 robots（{車: 那一句}）、
    data_at；對象多 key、name、status、line、notes（進度下面那幾行）、notices、data_at、events_at；好幾個多 choices（[{key, name, ended, since}]）。"""
    target = (target or "").strip().strip(tracking.QUOTES)
    flow, thing = parts["flow"], parts["flow"]["object"]
    if not target:
        return _fail(f"沒有寫要查哪一個：參數寫車的名字（每一台寫「{ALL}」），或{thing}的名字、編號的開頭。")
    web, why, missing = _web(parts["places"], get)
    if web is None:
        return _fail(f"讀不到網頁 {parts['url']}（{why}）。下一步：把這個原因照實告訴使用者（網頁沒開、位址不對）。")
    live = Memory(parts["places"], parts["words"], web["topology"])
    live.update(now, web["state"], web["moving"])
    when = _when(live, now, missing)
    if target == ALL:
        return _robots_answer(parts, live, source, when)
    rid = _robot(live, target)
    if rid:
        return _robot_answer(parts, live, rid, source, now, when)
    try:
        rows = source.recent(tracking.codes(flow))
    except Exception as e:          # noqa: BLE001  讀不到事件資料庫：照原因說
        return _db_fail(f"「{target}」不是即時狀態裡的車；要對{thing}得讀事件資料庫", e)
    found = tracking.find(flow, parts["maps"], rows, target)
    if len(found) == 1:
        return _thing_answer(parts, live, found[0], source, now, when)
    if found:
        listed = "\n".join(f"- {tracking.choice(c)}" for c in found[:TRACK_CHOICES_MAX])
        extra = f"\n（還有 {len(found) - TRACK_CHOICES_MAX} 個沒列）" if len(found) > TRACK_CHOICES_MAX else ""
        return {"kind": CHOICES, "choices": found,
                "text": f"[PASS] 「{target}」對到 {len(found)} 個{thing}，請使用者說是哪一個（再用那一個的名字查一次）：\n{listed}{extra}"}
    hours = parts["db"]["window"].total_seconds() / 3600
    robots, recent = list(live.robots), tracking.candidates(flow, parts["maps"], rows)

    def few(items):
        return "、".join(items[:TRACK_CHOICES_MAX]) + (f"（還有 {len(items) - TRACK_CHOICES_MAX} 個沒列）" if len(items) > TRACK_CHOICES_MAX else "")
    return _fail(f"「{target}」對不到：即時狀態裡沒有這一台車，往前 {hours:g} 小時的紀錄裡也沒有名字或編號對得到的{thing}。"
                 f"即時狀態裡的車：{few(robots) or '（沒有）'}；最近的{thing}（新的在前）：{few([tracking.choice(c) for c in recent]) or '（沒有）'}。"
                 f"下一步：照上面的名字再查一次（要每一台車時對象寫「{ALL}」）；不知道是哪一個就問使用者。")
