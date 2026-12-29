"""人問一台車在哪、一個東西（例：工作包）走到哪、一個點（例：站）現在能不能用（docs/框架討論紀錄.md〈問現況〉：第三十九次定案；第四十一次定了一個技能，程式看名字決定——
使用者「能夠讓程式處理的，就讓程式去處理，系統裡面沒有的才會需要ai」）。全部是程式，不叫 AI：
- 人說的名字是即時狀態列的車（名字一樣，或大小寫不同、只有一台）→ 那一台的一句話（places.describe；還沒到要去的那一點的下面多一行還要多久：walker.arrival，系統的排程算的）；手上、保留給的那一包寫名字
  （名字照追蹤認的方法從事件讀：walker.candidates；讀不到照舊寫編號、附一句讀不到）。對象寫 ALL（全部）→ 即時狀態列的每一台各一句
  （places.describe 本來就一次算每一台；待辦 #110：問每一台時一台一台叫，步數就用完了）。
- 人說的是拓樸上的點（「15 號點」「15 號站」「15」，或點的名字）→ 先說能不能用，再說為什麼（places.spot；待辦 #138）：照系統自己的順序——有車停著（在充電、停著）、給了誰還沒到、都沒有就是空著；
  有人在排隊的一起說；不能用的下面多一行什麼時候空出來（系統沒有預計，要等誰用完）。系統沒有記給誰的點（路上的點）只說有沒有車停著。對象寫「全部的<一輪叫什麼>」（例：全部的站）→ 有事的每一個各一句，空著的列名字；只說了名字的一段（例：充電站）→ 名字裡有它的每一個各一句。
  以前靠讀清單：空著的站不在清單上被說成沒有、「可以用了嗎」要 AI 自己推（e4b 十次對六次）。
- 不是車、不是點 → 照追蹤對名字（walker.find：名字一樣的先、編號開頭、名字裡有；好幾個都對到時還沒結束的只有一個就是它）：對到一個，從它的第一筆
  讀到現在、照流程卡走一次（walker.Walker，跟網頁背景的追蹤同一份走法）→ 進度那一行（walker.line；還沒做完的接車在哪，下面附開始了沒（walker.started）、要去的那幾站、誰送的（walker.sender）、還要多久與這一步的字是什麼意思：walker.notes）與出事、完成、結束的
  通知（不接車在哪：做完的車可能已經去做別的；最近 BACKGROUND_NOTICES 則，跟背景現況一樣）；好幾個列出來給人挑；對不到照實說、列車與最近的。
- 對象寫「還沒做完的<對象>」（walker.RUNNING，例：還沒做完的工作包）→ 還沒結束的每一個各一行進度（人問「還有哪幾包沒做完」、沒說是哪一個；領域手冊用）。
- 開頭寫資料是幾點的（待辦 #85：網頁的資料是讀的時間減掉資料多舊，事件寫讀到的最後一筆的時間；網頁比事件晚 0.3～2 秒）；網頁的資料超過
  LIVE_STALE_SEC 秒沒有新的照實說（不一定是現在）。
- 網頁的拓樸、即時狀態讀不到 → [ERROR]；只有在走的那一頁讀不到 → 照樣答（位置只照即時狀態，跟網頁背景的追蹤一樣：livestate.Memory.update），
  開頭照實寫哪一頁、為什麼讀不到（第四十三次）。
不存檔、不連線：讀網頁（get：路由 → 回應本體，讀不到回 None 或丟例外）與事件資料庫（source：walker.Events 那幾種讀法，讀不到丟例外）由呼叫的人給
（技能 status_check、模擬的核對、評測的假世界）。系統的東西只在資料：讀法檔（places、events_db、track）、流程卡、地圖、字典；這裡沒有任何系統的名稱。"""
import re
from datetime import datetime

from agent_core.retrieval import flowcards, places, walker
from agent_core.common.config import BACKGROUND_NOTICES, LIVE_STALE_SEC, TRACK_CHOICES_MAX
from agent_core.retrieval.livestate import Memory

ROBOT, ROBOTS, POINT, POINTS, THING, THINGS, CHOICES = "robot", "robots", "point", "points", "thing", "things", "choices"   # 對到的是：一台車、每一台車、一個點、有事的每一個點、流程卡的一個對象、還沒做完的每一個、好幾個（給人挑）
ALL = "全部"                                             # 對象寫這個：每一台車
LINKED = {True: "連線：在線（系統收得到它的狀態）。", False: "連線：離線（系統收不到它的狀態，上面是最後收到的）。"}     # 問「在不在線」：不寫的話 AI 只看得到在哪，會自己猜
NEED = ("topology", "state")                             # 讀一次網頁一定要讀到的（讀法檔 places 的這兩節的 get）；在走的（moving）讀不到照樣答


def _hms(sec):
    return datetime.fromtimestamp(sec).strftime("%H:%M:%S")


def _stamp(ts):
    """紀錄的時間（ISO 8601）→ 這台機器的時區的「時:分:秒」。"""
    return datetime.fromisoformat(ts).astimezone().strftime("%H:%M:%S")


def _why(e):
    return f"{type(e).__name__}: {' '.join(str(e).split())[:300]}".rstrip(": ")


def _fail(text, error="args"):
    """[ERROR]；error 是 status_check 收據的種類：args（沒寫要查哪一個、對不到）、env（網頁、事件資料庫讀不到）。"""
    return {"kind": None, "error": error, "text": f"[ERROR] {text}"}


def _db_fail(lead, e):
    return _fail(f"{lead}，讀不到：{_why(e)}。下一步：把這個原因照實告訴使用者（事件資料庫沒開、連線設定或帳號不對）。", "env")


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
    word = parts["places"]["say"]["package"]
    facts = [live.robots[r] for r in rids]
    keys = [[k for k in ((f["work"] or {}).get("package"), (f["work"] or {}).get("reserved")) if k] for f in facts]
    names, note = _names(parts, source, [k for mine in keys for k in mine])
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
    said = walker.arrival(live, rid, (fact["work"] or {}).get("target"), now)
    left = [f"{walker.LEFT}：{said or walker.NO_ETA}。"] if said or fact["where"]["kind"] == "on_edge" else []       # 要去哪裡、還沒到的才寫
    left += [LINKED[not fact["offline"]]] if fact["where"]["kind"] != "unseen" else []          # 從來沒收到的，那一句自己寫了
    return {"kind": ROBOT, "key": rid, "say": say, "data_at": live.at,
            "text": "\n".join([f"[PASS] {rid} 現在在哪（{when}）", say] + left + ([note] if note else []))}


def _robots_answer(parts, live, source, when):
    """對象寫 ALL：即時狀態列的每一台各一句（沒有車照實寫）。"""
    rids = list(live.robots)
    say, note = _sentences(parts, live, rids, source)
    return {"kind": ROBOTS, "robots": dict(zip(rids, say)), "data_at": live.at,
            "text": "\n".join([f"[PASS] 即時狀態裡的 {len(rids)} 台車現在在哪（{when}）"] + [f"- {x}" for x in say] + ([note] if note else []))}


def _gap(text):
    """接在中文字後面：英文數字開頭的前面空一格。"""
    return (" " if text[:1].isascii() else "") + text


def _point(live, target, loose=False):
    """人說的是拓樸上的哪一點：編號（「15」「15 號點」「15 號站」，後面接著名字也算）或名字（字和字之間有空白、大小寫都不管；一樣的只有一個才算）；loose：話裡有哪一點的名字
    也算（「<站名> 那邊」；一樣只有一個）。不是的是 None。"""
    flat = "".join(target.split()).casefold()
    known = {pid: "".join(name.split()).casefold() for pid, name in places.points(live.cfg, live.topo).items()}
    said = re.split("號[點站]?", flat, maxsplit=1)[0]
    same = [pid for pid in known if pid.casefold() == said] or [pid for pid, name in known.items() if name and (name == flat or loose and len(name) > 1 and name in flat)]
    return same[0] if len(same) == 1 else None


def _names(parts, source, keys):
    """這幾包叫什麼名字 → ({編號: 名字}, 讀不到時附的那一句)；沒有要查的不讀事件。"""
    word, flow = parts["places"]["say"]["package"], parts["flow"]
    if not any(keys):
        return {}, ""
    try:
        return {c["key"]: c["name"] for c in walker.candidates(flow, parts["maps"], source.recent(walker.codes(flow)))}, ""
    except Exception as e:          # noqa: BLE001  照樣寫，名字照實說讀不到
        return {}, f"（{word}的名字讀不到：事件資料庫讀不到，{_why(e)}；上面寫的是編號）"


def _spot_say(parts, live, state, pid, names, now):
    """一個點的一句：能不能用在最前面，後面是為什麼（places.spot 的事實，照系統自己的順序）。"""
    word, fact, name = parts["places"]["say"]["package"], places.spot(parts["places"], state, pid), live.point(pid)

    def job(j):
        mine = f"{word}「{names[j['package']]}」" if names.get(j["package"], j["package"]) != j["package"] else f"{word} {j['package']}" if j["package"] else "一個工作"
        return f"{mine}（{'配到 ' + j['robot'] if j['robot'] else '還沒配到車'}）"
    here = "、".join(f"{r} 停在這裡{'充電' if r in fact['charging'] else ''}{'（離線）' if (live.robots.get(r) or {}).get('offline') else ''}" for r in fact["here"])
    if not fact["listed"]:
        return f"{name}：系統沒有在管誰可以用這一點（不是可以排隊的站）；現在{_gap(here)}。" if here else f"{name}：系統沒有在管誰可以用這一點（不是可以排隊的站）；現在沒有車停在這裡。"
    room = (fact["capacity"] or 1) - len(fact["here"]) - len(fact["held"])
    held = "、".join((h["robot"] + ("（還在路上）" if walker.arrival(live, h["robot"], pid, now) else "")) if h["robot"] else job(h) for h in fact["held"])
    why = ([here] if here else []) + ([f"已經留給{_gap(held)}"] if held else [])
    empty = [x for x, no in (("沒有車停著", not here), ("沒有留給哪一台", not held and not here), ("沒有人在排隊", not fact["queue"])) if no]
    line = f"有 {len(fact['queue'])} 個在排隊：{'、'.join(job(q) for q in fact['queue'])}" if fact["queue"] else ""
    lead = "現在不能用" if room <= 0 else f"還有 {room} 個位置" if why else "現在空著，可是有人先排了" if line else "現在空著，可以用"
    return f"{name}{lead}：" + "；".join(why + ([line] if line else []) + (["、".join(empty)] if empty else [])) + "。"


def _spot_free(fact):
    """不能用的那一點什麼時候空出來：系統沒有預計，照實說（要等誰用完）；能用的是空的。不寫車幾點到：小的模型會拿那個時間當成空出來的時間（設計筆記 2.267）。"""
    who = "、".join(fact["here"] + [h["robot"] or "排到的那一個" for h in fact["held"]])
    full = fact["listed"] and (fact["capacity"] or 1) <= len(fact["here"]) + len(fact["held"])
    return f"什麼時候空出來：系統沒有預計（要等{_gap(who)}{' ' if who[-1:].isascii() else ''}用完離開）。" if full else ""


def _point_answer(parts, live, state, pid, source, now, when):
    fact = places.spot(parts["places"], state, pid)
    names, note = _names(parts, source, [j["package"] for j in fact["held"] + fact["queue"]])
    say, free = _spot_say(parts, live, state, pid, names, now), _spot_free(fact)
    return {"kind": POINT, "key": pid, "say": say, "data_at": live.at, "text": "\n".join([f"[PASS] {live.point(pid)}現在怎樣（{when}）", say] + ([free] if free else []) + ([note] if note else []))}


def _points_answer(parts, live, state, source, now, when, like=""):
    """對象寫「全部的<一輪>」：有事的（停著車、給了誰、有人排隊）每一個各一句；空著的列名字（沒有名字的只說幾個）。like：只看名字裡有這幾個字的（例：充電站），每一個都各一句。"""
    cfg, word, called = parts["places"], parts["flow"]["round"], places.points(parts["places"], live.topo)
    pids = [pid for pid, name in called.items() if like in "".join(name.split())] if like else places.spots(cfg, state)
    facts = {pid: places.spot(cfg, state, pid) for pid in pids}
    busy = [pid for pid, f in facts.items() if like or f["here"] or f["held"] or f["queue"]]
    names, note = _names(parts, source, [j["package"] for pid in busy for j in facts[pid]["held"] + facts[pid]["queue"]])
    says = {pid: _spot_say(parts, live, state, pid, names, now) for pid in busy}
    free = [called.get(pid) for pid in facts if pid not in says]
    bare = sum(not x for x in free)
    rest = "、".join(x for x in free if x) + (f"{'；' if bare < len(free) else ''}沒有名字的點 {bare} 個" if bare else "")
    return {"kind": POINTS, "points": says, "data_at": live.at,
            "text": "\n".join([f"[PASS] 名字裡有「{like}」的 {len(facts)} 個{word}現在怎樣（{when}）" if like else f"[PASS] 全部的{word}現在怎樣（{when}）"] + [f"- {x}" for x in says.values()] + ([f"- 空著、可以用的：{rest}。"] if free else []) + ([note] if note else []))}


def _follow(parts, live, key, source, now):
    """對象的一個值從它的第一筆讀到現在、照卡走一次 → (Tracker, [通知], 只有拓樸的 Memory：點叫什麼名字照寫，通知不接車在哪)；第一筆讀不到是 (None, [], …)。"""
    flow, maps, naming = parts["flow"], parts["maps"], Memory(parts["places"], parts["words"], live.topo)
    first = source.first([(f, key) for f in flowcards.fields_to(maps, flow["object"])])
    rows = source.after(first - 1)[0] if first is not None else []
    if not rows:
        return None, [], naming
    t = walker.Walker("", flow, maps, key, first, parts["events"])
    t.feed(rows)
    return t, t.look(now, naming)[1], naming


def _things_answer(parts, live, found, source, now, when):
    """對象寫「還沒做完的<對象>」：還沒結束的每一個各一行進度（跟問一個時同一行；最多 TRACK_CHOICES_MAX 個，新的在前），下面一行開始了沒；最後一行是這些字是什麼意思；一個都沒有寫 0 個。"""
    flow, thing = parts["flow"], parts["flow"]["object"]
    if not found:
        return {"kind": THINGS, "things": {}, "data_at": live.at, "text": f"[PASS] 還沒做完的{thing}有 0 個（{when}）。"}
    try:
        got = [x for x in (_follow(parts, live, c["key"], source, now)[0] for c in found[:TRACK_CHOICES_MAX]) if x]
    except Exception as e:          # noqa: BLE001  讀不到事件資料庫：照原因說
        return _db_fail(f"還沒做完的{thing}要讀事件資料庫", e)
    says = {t.key: walker.line(flow, t.walked, now, live) for t in got}
    begun = {t.key: walker.started(flow, t.walked, live, now) for t in got}
    more = [f"（還有 {len(found) - TRACK_CHOICES_MAX} 個沒列）"] if len(found) > TRACK_CHOICES_MAX else []
    what = walker.meaning(flow, *(t.walked for t in got))
    return {"kind": THINGS, "things": says, "data_at": live.at,
            "text": "\n".join([f"[PASS] 還沒做完的{thing}有 {len(found)} 個（{when}）"] + [f"- {x}" + (f"\n  {begun[k]}" if begun[k] else "") for k, x in says.items()] + more + ([what] if what else []))}


def _thing_answer(parts, live, found, source, now, when):
    flow, key = parts["flow"], found["key"]
    try:
        t, notices, naming = _follow(parts, live, key, source, now)
    except Exception as e:          # noqa: BLE001  讀不到事件資料庫：照原因說
        return _db_fail(f"「{found['name']}」的紀錄要讀事件資料庫", e)
    if t is None:
        return _fail(f"「{found['name']}」的第一筆讀不到（可能剛好超出往前看的範圍）。下一步：再查一次；還是一樣就照實告訴使用者。", "env")
    w, running = t.walked, t.status == walker.TRACKING
    line, under = walker.line(flow, w, now, live if running else naming), walker.notes(flow, w, now, live)
    shown = [n["text"] for n in notices][-BACKGROUND_NOTICES:]
    more = len(notices) - len(shown)
    state = "走到哪" if running else "已經走完" if t.status == "done" else "已經結束"
    head = f"[PASS] 「{w['name']}」{state}（事件讀到 {_stamp(t.last_ts)}" + (f"、{when}" if running else "") + "）"
    # 人常問的，一件一行直接說。順序：現在怎樣、還要多久放最前面，誰送的放後面（放在前面時，問「現在跑到哪」e4b 說成「由 <送的人> 負責」；設計筆記 2.267）
    left, what = (walker.left(flow, w, now, live), walker.meaning(flow, w))
    facts = ([left, walker.started(flow, w, live, now), walker.route(flow, w, live)] if running else [walker.finished(flow, w, live)]) + [walker.sender(flow, w), what]
    body = [line] + [x for x in facts if x] + [f"- 通知：{x}" for x in shown] + ([f"（之前還有 {more} 則通知沒列）"] if more else [])
    return {"kind": THING, "key": key, "name": w["name"], "status": t.status, "line": line, "notes": under, "notices": shown, "data_at": live.at,
            "events_at": t.last_ts, "text": "\n".join([head] + body)}


def ask(parts, target, source, get, now):
    """parts：walker.setup 的結果；target：人說的名字（引號、前後的空白去掉）或 ALL；source：讀事件；get(路由) → 網頁的回應本體；now：現在（epoch 秒）
    → {kind: ROBOT／ROBOTS／POINT／POINTS／THING／THINGS／CHOICES／None（[ERROR]）, text（第一行 [PASS]／[ERROR]）, …}：車、點多 key、say、data_at；每一台多 robots（{車: 那一句}）、
    有事的每一個點多 points（{點: 那一句}）、還沒做完的每一個多 things（{編號: 進度那一行}）、data_at；對象多 key、name、status、line、notes（進度下面那幾行）、notices、data_at、events_at；好幾個多 choices（[{key, name, ended, since}]）。"""
    target = (target or "").strip().strip(walker.QUOTES)
    flow, thing = parts["flow"], parts["flow"]["object"]
    if not target:
        return _fail(f"沒有寫要查哪一個：參數寫車的名字（每一台寫「{ALL}」）、點的編號或名字，或{thing}的名字、編號的開頭。")
    web, why, missing = _web(parts["places"], get)
    if web is None:
        return _fail(f"讀不到網頁 {parts['url']}：網頁沒開，或位址不對（{why}）。下一步：把這個原因照實告訴使用者。", "env")
    live = Memory(parts["places"], parts["words"], web["topology"])
    live.update(now, web["state"], web["moving"])
    when = _when(live, now, missing)
    if target == ALL:
        return _robots_answer(parts, live, source, when)
    if target == f"{ALL}的{flow['round']}" and places.spots(parts["places"], web["state"]):
        return _points_answer(parts, live, web["state"], source, now, when)
    rid = _robot(live, target)
    if rid:
        return _robot_answer(parts, live, rid, source, now, when)
    pid = _point(live, target)
    if pid:
        return _point_answer(parts, live, web["state"], pid, source, now, when)
    try:
        rows = source.recent(walker.codes(flow))
    except Exception as e:          # noqa: BLE001  讀不到事件資料庫：照原因說
        return _db_fail(f"「{target}」不是即時狀態裡的車；要對{thing}得讀事件資料庫", e)
    found = walker.find(flow, parts["maps"], rows, target)
    if target == walker.RUNNING + thing:
        return _things_answer(parts, live, found, source, now, when)
    if len(found) == 1:
        return _thing_answer(parts, live, found[0], source, now, when)
    if not found:
        pid, part = _point(live, target, loose=True), "".join(target.split())
        if pid:
            return _point_answer(parts, live, web["state"], pid, source, now, when)
        if len(part) > 1 and any(part in "".join(name.split()) for name in places.points(live.cfg, live.topo).values()):
            return _points_answer(parts, live, web["state"], source, now, when, like=part)
    if found:
        listed = "\n".join(f"- {walker.choice(c)}" for c in found[:TRACK_CHOICES_MAX])
        extra = f"\n（還有 {len(found) - TRACK_CHOICES_MAX} 個沒列）" if len(found) > TRACK_CHOICES_MAX else ""
        return {"kind": CHOICES, "choices": found,
                "text": f"[PASS] 「{target}」對到 {len(found)} 個{thing}，請使用者說是哪一個（再用那一個的名字查一次）：\n{listed}{extra}"}
    hours = parts["db"]["window"].total_seconds() / 3600
    robots, recent = list(live.robots), walker.candidates(flow, parts["maps"], rows)

    def few(items):
        return "、".join(items[:TRACK_CHOICES_MAX]) + (f"（還有 {len(items) - TRACK_CHOICES_MAX} 個沒列）" if len(items) > TRACK_CHOICES_MAX else "")
    return _fail(f"「{target}」對不到：即時狀態裡沒有這一台車，地圖上沒有這個編號或名字的點，往前 {hours:g} 小時的紀錄裡也沒有名字或編號對得到的{thing}。"
                 f"即時狀態裡的車：{few(robots) or '（沒有）'}；最近的{thing}（新的在前）：{few([walker.choice(c) for c in recent]) or '（沒有）'}。"
                 f"下一步：照上面的名字再查一次（要每一台車時對象寫「{ALL}」）；不知道是哪一個就問使用者。")
