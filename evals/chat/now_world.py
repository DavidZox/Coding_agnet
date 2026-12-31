"""主對話評測的「錄下來的那一秒」（框架討論紀錄〈問現況〉第 0 步）：模擬的調度系統跑一次 S1 錄下來的，挑四個時刻、每個時刻問兩題
（車在哪、工作包到哪），一題一個情境（`python3 evals/chat/run.py --suite now --run <錄的那一次>`）；〈問現況〉規則 6（不搶別的）在第二個時刻多兩題（「幫我追 S1」用 track、「站點那排現在誰在排隊？」用 api_query：只看用的技能）。

錄的那一次是 `evals/rmf_sim/sim.py run s1` 的結果目錄：每一秒的資源監控、排程與即時畫面（api/live.jsonl）、跑之前的拓樸（api/before/）、
照流程卡走的步驟（meta.json 的 flow）、跟著跑的追蹤的存檔（tracking/）。build 在跑之前把每個時刻要用的都算好（run.py 存成結果目錄的
now.json，worker 只讀它，答案事後查得到）：
- 時刻（程式照步驟的時間挑）：① 剛送出——送出之後、第一站「有車接下」之前、追蹤寫了第一行之後錄到的第一秒（答案照那一秒以前最新的那一行，
  要先有一行）；② 往第一站——第一站「有車接下」與「到站」正中間最近的那一秒；③ 往第二站——第二站同上；④ 做完——完成之後 SETTLE_SEC 秒
  （資源監控的占用回來）以後錄到的第一秒。
- 那一秒的世界：api_query 的查法與名稱表讀的來源（說明檔的 views、names）與 status_check 讀的網頁（說明檔 places 的拓樸、即時狀態、在走的）
  照那一秒錄的；每一秒都錄的照那一秒，只錄一次的（拓樸）照跑之前的；status_check 讀的事件是那一秒看得到的（錄的事件照模擬重播的看得到的時間：
  sim.Recorded）。
- 答案：車照 places.describe 那一秒那一台的位置——停在、到了一點：那一點的號碼或名字其中一個；在路上、停在兩點之間：兩端各自的號碼或名字。
  工作包照追蹤存檔裡那一秒以前最新的那一行——還在做：正在做的那一站的號碼或名字；做完：「完成」或「做完」。號碼前後不能接著別的數字
  （「108」不算寫到「8」）；名字和字的字和字之間有空白也算（「FL 取貨」算寫到「FL取貨」：框架討論紀錄〈問現況〉第四十一次）。"""
import json
import re

DOMAIN = "rmf_dispatch"                                         # 第一關要交辦給的領域
SENT, TAKEN, ARRIVED, DONE = "送出", "有車接下", "到站", "完成"      # 流程卡（skills_system/rmf_dispatch/FLOWS.md）〈工作包〉的步驟
DONE_WORDS = ("完成", "做完")
SETTLE_SEC = 3.0                                                # 做完之後等資源監控的占用回來


def number(pid):
    """點的號碼 → 正規表示式（前後不接別的數字）。"""
    return rf"(?<![0-9]){re.escape(str(pid))}(?![0-9])"


def loose(text):
    """名字、字 → 正規表示式：字和字之間有空白也算（〈問現況〉第 0 步 26b 有兩題寫成「FL 取貨」）。"""
    return r"\s*".join(map(re.escape, text))


def point_words(names, pid):
    """一點 → 寫到其中一個就算的那幾個（號碼；有名字再加名字）。"""
    name = names.get(str(pid)) or ""
    return [number(pid)] + ([loose(name)] if name else [])


def sources(spec):
    """api_query 的查法與名稱表讀的來源 [(get｜stream, 路徑)]（說明檔的 views、names；合起來看的查法沒有自己的來源）。"""
    out = []
    for v in list(spec["views"].values()) + list((spec.get("names") or {}).values()):
        src = ("get", v["get"]) if v.get("get") else ("stream", v["stream"]) if v.get("stream") else None
        if src and src not in out:
            out.append(src)
    return out


def build(run_dir):
    """錄的那一次 → 跑之前就定的資料（存得成 JSON）：{run, robot, package（問的時候叫它的，例 S1）, domain, events,
    moments: [{label, at, clock, sources, robot, package}]}；
    robot、package 是 {question, said（程式寫的那一句、追蹤那一行）, groups（每一組至少寫到一個）}；events 是錄的事件，每一筆加上看得到的時間
    （seen）。錄的缺東西 raise ValueError（缺哪個、怎麼補）。"""
    from datetime import datetime
    from pathlib import Path

    from agent_core.retrieval import places, status
    from evals.rmf_sim import sim
    from skills_system.scripts import _api_common as ac

    run = Path(run_dir).expanduser().resolve()
    if not (run / "meta.json").exists():
        raise ValueError(f"{run} 不是錄的那一次（沒有 meta.json）：給 evals/rmf_sim/sim.py run s1 的結果目錄")
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    problem, _, _, progress, _ = sim.track_files(run / "tracking")
    if problem:
        raise ValueError(f"跟著跑的追蹤：{problem}")
    live = run / "api" / "live.jsonl"
    rows = [json.loads(x) for x in live.read_text(encoding="utf-8").splitlines() if x.strip()] if live.exists() else []
    if not rows or not progress:
        raise ValueError(f"{run} 沒有每一秒錄的（api/live.jsonl）或追蹤沒有寫過一行")
    logged = run / "events.jsonl"
    if not logged.exists():
        raise ValueError(f"{run} 沒有錄到的事件（events.jsonl；status_check 讀它）：用現在的 sim.py 重錄一次")
    seen = sim.Recorded([json.loads(x) for x in logged.read_text(encoding="utf-8").splitlines() if x.strip()], lambda: 0.0)
    events = [dict(r, seen=v) for r, v in zip(seen.rows, seen.vis)]
    cfg = sim.place_cfg()
    words = json.loads(sim.DICTIONARY.read_text(encoding="utf-8"))["topology"]
    svc = ac.load_services()[0].get("rmf")
    if svc is None:
        raise ValueError("讀法檔沒有調度系統（skills_system/rmf_dispatch/rmf.service.json）")
    srcs, before = sources(svc.spec), {}
    for _, path in srcs + [("get", cfg["topology"]["get"])]:
        f = run / "api" / "before" / f"{sim.route_name(path)}.json"
        if f.exists():
            before[path] = json.loads(f.read_text(encoding="utf-8"))
    every = {cfg["state"]["get"], cfg["moving"]["get"]}            # 每一秒都錄的（推送、位置要的兩個路由）：缺了是之前的錄法
    missing = [path for kind, path in srcs if (kind == "stream" or path in every) and sim.route_name(path) not in rows[-1]]
    if missing:
        raise ValueError(f"錄的那一次沒有 {'、'.join(missing)}（api_query 的查法讀它；之前的錄法沒有即時畫面）：用現在的 sim.py 重錄一次")
    # 只錄一次的（跑之前的快照）沒有、或錄到 404：那時的版本或錄法還沒有它（例：健康檢查 2026-12-29 起才有）——那一秒的世界就沒有這個路由，查了是 404
    srcs = [(kind, path) for kind, path in srcs if sim.route_name(path) in rows[-1] or (before.get(path) or {}).get("status", 404) != 404]
    topo = (before.get(cfg["topology"]["get"]) or {}).get("body") or {}
    t = cfg["topology"]
    names = {str(p[t["id"]]): str(p.get(t["name"]) or "") for p in topo.get(t["points"]) or []}
    if not names:
        raise ValueError(f"錄的那一次沒有跑之前的拓樸（api/before/{sim.route_name(t['get'])}.json）")

    flow = sim.against_flow(seen.rows, meta)                  # 照現在的流程卡再走一次，不用錄的時候存的：步驟改了名字，以前錄的照樣用
    rounds = flow.get("rounds") or []
    if len(rounds) < 2 or not (flow.get("steps") or {}).get(DONE):
        raise ValueError(f"照流程卡走的不到兩站、或沒有走到「{DONE}」：S1 沒有跑完")

    def at(steps, name):
        if not steps.get(name):
            raise ValueError(f"照流程卡走的沒有「{name}」")
        return sim.epoch(steps[name][0])

    def first(cond, label):
        row = next((r for r in rows if cond(r["at"])), None)
        if row is None:
            raise ValueError(f"{label}：錄到的沒有符合的那一秒")
        return row

    def middle(r):
        mid = (at(r["steps"], TAKEN) + at(r["steps"], ARRIVED)) / 2
        return min(rows, key=lambda x: abs(x["at"] - mid))
    sent, done, taken = at(flow["steps"], SENT), at(flow["steps"], DONE), at(rounds[0]["steps"], TAKEN)
    picks = [("① 剛送出", first(lambda x: sent < x < taken and x >= progress[0]["at"], "① 剛送出")),
             ("② 往第一站", middle(rounds[0])), ("③ 往第二站", middle(rounds[1])),
             ("④ 做完", first(lambda x: x >= done + SETTLE_SEC, "④ 做完"))]
    def body(row, path, when):
        """那一秒的回應本體：每一秒都錄的照那一秒，只錄一次的照跑之前的；讀不到 raise。"""
        name = sim.route_name(path)
        cell = row.get(name) if name in row else before.get(path)
        if (cell or {}).get("status") != 200:
            raise ValueError(f"{when} 那一秒沒有錄到 {path}（{(cell or {}).get('status')}）")
        return cell["body"]
    moving = sim.route_name(cfg["moving"]["get"])                  # 排程（在走的路段）錄不到也照寫：位置照資源監控
    robot, package = meta["robot"], meta["scenario"].upper()
    out = []
    for label, row in picks:
        clock = datetime.fromtimestamp(row["at"]).strftime("%H:%M:%S")
        got = [[kind, path, body(row, path, f"{label} {clock}")] for kind, path in srcs]
        got += [["get", path, row[sim.route_name(path)]["body"]] for path in (cfg[k]["get"] for k in (*status.NEED, "moving"))
                if ("get", path) not in srcs and (row.get(sim.route_name(path)) or {}).get("status") == 200]
        mv = row.get(moving) or {}
        facts, _ = places.describe(cfg, words, topo, body(row, cfg["state"]["get"], f"{label} {clock}"),
                                   mv["body"] if mv.get("status") == 200 else None)
        fact = next((f for f in facts if f["robot"] == robot), None)
        where = (fact or {}).get("where") or {}
        if where.get("kind") in ("point", "arrived"):
            spots = [point_words(names, where["at"])]
        elif where.get("kind") in ("on_edge", "stopped_edge"):
            spots = [point_words(names, where["from"]), point_words(names, where["to"])]
        else:
            raise ValueError(f"{label} {clock} 那一秒程式也說不出 {robot} 在哪（{where.get('kind')}）")
        line = [p for p in progress if p["at"] <= row["at"]][-1]
        view = line["view"]
        if view.get("ended"):
            steps = [[loose(w) for w in DONE_WORDS]]
        else:
            station = (view.get("rounds") or [{}])[-1].get("label")
            if not station:
                raise ValueError(f"{label} {clock} 追蹤那一行還沒有走到哪一站：{line['line'][:80]}")
            steps = [point_words(names, station)]
        spot = cfg["spots"]
        out.append({"label": label, "at": row["at"], "clock": clock, "sources": got,
                    "queued": [s[spot["id"]] for s in body(row, cfg["state"]["get"], f"{label} {clock}").get(spot["rows"]) or [] if s.get(spot["queue"])],
                    "robot": {"question": f"{robot} 現在在哪？", "said": fact["text"], "groups": spots},
                    "package": {"question": f"{package} 到哪了？", "said": line["line"], "groups": steps}})
    return {"run": str(run), "robot": robot, "package": package, "domain": DOMAIN,
            "events": events, "moments": out}


def questions(data):
    """build 的資料 → [(情境, 那一秒的世界 {web: {(get｜stream, 路徑): 回應本體}, events: 那一秒看得到的事件, at: 那一秒, track: 要不要登記追蹤})]：
    每個時刻兩題、一題一句、沒有背景；都要交辦給調度系統、交給領域 session，回覆照答案的每一組至少寫到一個。〈問現況〉規則 6（不搶別的）在
    ② 那一秒多兩題：「幫我追 <那一包>」要用 track（參數有那一包；另外叫了 status_check 不算錯）、「站點那排現在誰在排隊？」要查過、照實說沒有人（那一秒每一站都沒有排隊的；有排隊的錄影不出這一題）。"""
    out = []
    for n, m in enumerate(data["moments"], 1):
        world = {"web": {(kind, path): body for kind, path, body in m["sources"]}, "at": m["at"],
                 "events": [r for r in data["events"] if r["seen"] <= m["at"]]}
        for key in ("robot", "package"):
            q = m[key]
            out.append(({"id": f"now_{n}_{key}", "desc": f"{m['label']} {m['clock']}「{q['question']}」——程式寫的：{q['said']}",
                         "turns": [{"user": q["question"],
                                    "expect": {"gate": "交辦", "gate_domain": data["domain"], "tools_any": ["domain_session"],
                                               "reply_each": q["groups"]}}]}, world))
        if n == 2:
            for key, user, expect in (("track", f"幫我追 {data['package']}", {"skill_args": {"track": [data["package"]]}}),
                                      ("queue", "站點那排現在誰在排隊？", {"looked_up": True, "reply_each": [["沒有", "沒人", "無人"]]})):
                if key == "queue" and m["queued"]:          # 那一秒有人在排隊：答案不是「沒有」，這一題不出
                    continue
                out.append(({"id": f"now_{n}_{key}", "desc": f"{m['label']} {m['clock']}「{user}」——"
                                                              + ("要開始追，不是查一次現況" if key == "track" else "那一秒每一站都沒有人排隊：照實說沒有"),
                             "turns": [{"user": user, "expect": {"gate": "交辦", "gate_domain": data["domain"], "tools_any": ["domain_session"],
                                                                 **expect}}]}, {**world, "track": key == "track"}))
    return out
