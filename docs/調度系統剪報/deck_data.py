"""調度系統剪報的資料（不是專案的程式）：照 12.7 模擬錄的一次 S1（RUN），用現在的程式重算每一站——事件字典核對、流程卡走這一包、
每一秒的位置——跟那一次錄下來的 meta.json 對，對不上就停下來（程式改了做法，要換成新的紀錄再重產）。跟著讀的數字取自那一次的紀錄
（要連資料庫，重產時不重跑）。多快（讀網頁、寫一句、網頁的資料多舊、車變了到句子對上）從三次錄下來的離線算，寫一句的時間是跑這支的電腦算的；資源監控多久重算、網頁多久重讀從那一次建置用的調度系統程式讀（只用 git 讀）。程式與文件的行號照函式名稱、標題找：程式改了，重產就跟著變。寫成一個 JSON，給同一個資料夾的
build_deck.py 排成簡報。

用法（在專案的根目錄）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/調度系統剪報/deck_data.py <輸出的 JSON>
"""
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "evals" / "rmf_sim"))
import sim                                    # noqa: E402  12.7 的劇本與量法（常數、核對都用它的，不另寫一份）
from agent_core import places                 # noqa: E402

RUN = "20261217_233406"                       # 一站一站走的那一次（S1）；程式改了做法之後換成新的紀錄
RUNS = ("20261217_233020", "20261217_233213", "20261217_233406")   # 位置第一段正式量的三次（框架討論紀錄第 5 節〈st3p〉）


def fail(text):
    print(f"[停下來] {text}")
    sys.exit(1)


def ref(path, name):
    """程式裡 def／class name 那一行 → 「檔案:行號」；找不到就停（程式改了名字，簡報要跟著改）。"""
    for no, line in enumerate((PROJECT / path).read_text(encoding="utf-8").splitlines(), 1):
        if re.match(rf"\s*(def|class) {re.escape(name)}\b", line):
            return f"{path}:{no}"
    fail(f"{path} 找不到 {name}")


def where(path, pattern):
    """文件裡第一個符合 pattern 的行 → 「檔案:行號」。"""
    for no, line in enumerate((PROJECT / path).read_text(encoding="utf-8").splitlines(), 1):
        if re.search(pattern, line):
            return f"{path}:{no}"
    fail(f"{path} 找不到「{pattern}」")


def same(a, b):
    return json.dumps(a, ensure_ascii=False, sort_keys=True) == json.dumps(b, ensure_ascii=False, sort_keys=True)


def clock(ts):
    """ISO 時間或 epoch 秒 → 「23:24:59.82」（台北時間，跟紀錄一樣）。"""
    t = datetime.fromtimestamp(ts).astimezone() if isinstance(ts, (int, float)) else datetime.fromisoformat(ts)
    return t.strftime("%H:%M:%S.") + f"{t.microsecond // 10000:02d}"


def load_run(run):
    d = sim.ROOT / "runs" / run
    if not (d / "meta.json").exists():
        fail(f"沒有這一次的紀錄：{d}（換 RUN、RUNS）")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    return d, meta, rows


# ---------------------------------------------------------------- 程式重算、跟錄下來的對
run_dir, meta, rows = load_run(RUN)
cfg, words_all = sim.place_cfg(), json.loads(sim.DICTIONARY.read_text(encoding="utf-8"))
words, events_dict = words_all["topology"], words_all["events"]
checked = sim.against_dictionary(rows, events_dict)
if not same(checked, meta["dictionary"]) or checked["unknown"] or checked["retired"] or checked["fields"]:
    fail(f"事件字典的核對跟錄下來的不一樣，或有對不上的：{checked}")
walked = sim.against_flow(rows, meta)
if not same(walked, meta["flow"]) or walked["problems"]:
    fail("照流程卡走的結果跟錄下來的不一樣（流程卡或 flowcards.py 改了：換新的紀錄）")
placed = sim.against_places(run_dir, meta, cfg)
mine = {k: meta["places"][k] for k in ("snapshots", "judged", "skipped", "unseen", "segments", "problems")}
if not same(placed, mine) or placed["problems"]:
    fail("位置重算跟錄下來的不一樣（places.py 或量法改了：先 sim.py check 這一次，或換新的紀錄）")

# ---------------------------------------------------------------- 流程卡的每一步 ↔ 那一筆事件
flow, _ = sim.card()
codes = {st["say"]: st["codes"] for st in flow["steps"]}
by_key = {}
for r in rows:
    by_key.setdefault((r["code"], r["ts"]), []).append(r)


def hit(step, ts, round_no):
    found = [r for c in codes[step] for r in by_key.get((c, ts), [])]
    if len(found) != 1:
        fail(f"「{step}」{ts} 找到 {len(found)} 筆事件（要剛好一筆）")
    r = found[0]
    return {"step": step, "round": round_no, "code": r["code"], "id": r["id"], "ts": clock(r["ts"]), "node": r["node"], "level": r["level"],
            "fields": {k: v for k, v in (r.get("fields") or {}).items() if k in ("package", "task", "item", "item_id", "robot", "station", "stage")}}


step_rows = []
for st in flow["steps"]:
    if not st["repeat"]:
        for ts in walked["steps"].get(st["say"], []):
            step_rows.append(hit(st["say"], ts, None))
for n, rd in enumerate(walked["rounds"], 1):
    for st in flow["steps"]:
        for ts in rd["steps"].get(st["say"], []) if st["repeat"] else []:
            step_rows.append(hit(st["say"], ts, n))
step_rows.sort(key=lambda x: x["id"])
order = [st["say"] for st in flow["steps"]]

# ---------------------------------------------------------------- 位置：挑四個時間點（出發前、往第一站的路上、兩站之間、做完）
topo = json.loads((run_dir / "api" / "before" / "topology.json").read_text(encoding="utf-8"))["body"]
live = [json.loads(x) for x in (run_dir / "api" / "live.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
segs, moves, works = sim.place_plan(meta)
ix = sim.place_index(topo, cfg)
s, robot, package = cfg["state"], meta["robot"], meta["package"]
kinds = {str(z["id"]): z for z in topo["zones"]}
points = {str(p["id"]): p for p in topo["nodes"]}


def labeled(geometry, obj, keys):
    """拓樸物件的欄位 → [(欄位, 值, 字典的中文名稱, 字典的值的說法)]（只列句子要說的）。"""
    out = []
    for f in obj.get("fields") or []:
        if f["key"] in keys:
            w = words.get(f"{geometry}:{f['key']}") or {}
            said = (w.get("values") or {}).get(str(f["value"])) if not isinstance(f["value"], list) else None
            out.append([f["key"], f["value"], w.get("label", ""), said or ""])
    return out


def example(tag, title, line):
    st, mv = line["resources"]["body"], line["schedule"]["body"]
    facts, said = places.describe(cfg, words, topo, st, mv)
    if said:
        fail(f"{title}：places 說有對不上的 {said}")
    f = next(x for x in facts if x["robot"] == robot)
    me = next(r for r in st[s["robots"]] if r[s["robot"]] == robot)
    occ = [o for o in st[s["occupancies"]] if o[s["occupant"]] == robot]
    areas = [a for a in st[s["areas"]] if robot in (a.get(s["inside"]) or [])]
    sup = next((r.get("supervisor") for r in mv.get("robots") or [] if r.get("robot_id") == robot), None)
    at = f["where"].get("at")
    parts = [{"text": f["text"].split("：", 1)[1].split("；")[0], "from": "位置：資源監控的占用（或排程在走的路段）＋拓樸那一點的名字與欄位（值的說法照字典）"}]
    parts += [{"text": z["text"], "from": f"區域：資源監控說它在 {z['id']} 號區裡＋拓樸那一區的欄位（字典）＋資源監控那一區現在有誰"} for z in f["zones"]]
    parts += [{"text": z["text"], "from": f"附近：拓樸那一點的座標到 {z['id']} 號禁行區的框的距離（geometry.to_ring；讀法檔 3 公尺內才說）"} for z in f["near"]]
    work = f["text"].rstrip("。").split("；")[-1]
    parts.append({"text": work, "from": "工作：資源監控的 package_id、target_station、reserved_for＋拓樸那一點的名字"})
    joined = "；".join(p["text"] for p in parts)
    if f"{robot}：{joined}。" != f["text"]:
        fail(f"{title}：拆開的句子接不回原句")
    return {"tag": tag, "title": title, "at": clock(line["at"]), "epoch": line["at"], "text": f["text"], "parts": parts,
            "robot_row": {k: me.get(k) for k in ("robot_id", "seen", "online", "state", "activity", "package_id", "target_station",
                                                  "reserved_for", "item_stage", "unlocated", "nearest")},
            "occupancy": occ, "areas": [{k: a.get(k) for k in ("area_id", "kind", "name", "capacity", "robots")} for a in areas],
            "supervisor": {k: sup.get(k) for k in ("current_edge", "target_id", "is_arrived")} if sup else None,
            "point": {"id": at, "name": points[at]["name"], "x": points[at]["x"], "y": points[at]["y"],
                      "fields": labeled("Point", points[at], cfg["say"]["point"])} if at in points else None,
            "zones": [{"id": z["id"], "name": kinds[z["id"]]["name"], "fields": labeled("Polygon", kinds[z["id"]], cfg["say"]["zone"])}
                      for z in f["zones"]],
            "facts": {k: f[k] for k in ("where", "work")}}


def seen_line(line):
    return any(r.get(s["robot"]) == robot and r.get(s["seen"]) is not False
               for r in (line["resources"].get("body") or {}).get(s["robots"]) or [])


picked = {}
for line in live:
    if line["resources"].get("status") != 200 or not seen_line(line) or sim.near(line["at"], moves + works):
        continue
    me = next(r for r in line["resources"]["body"][s["robots"]] if r[s["robot"]] == robot)
    seg = next(k for k in segs if k[0] <= line["at"] < k[1])[2]
    if "start" not in picked and line["at"] < works[0]:
        picked["start"] = example("start", "出發前：停在出發點，手上沒有工作", line)
    elif "way" not in picked and seg == ("way", str(meta["stops"][0])) and me.get(s["package"]):
        picked["way"] = example("way", f"往第一站的路上：要去 {meta['stops'][0]} 號點", line)
    elif "between" not in picked and not me.get(s["package"]) and me.get(s["reserved"]) == package and works[0] < line["at"] < works[1]:
        picked["between"] = example("between", "兩站之間：這一站做完、下一站還沒派", line)
    elif "end" not in picked and line["at"] > works[1]:
        picked["end"] = example("end", "做完：停在最後一站，手上沒有工作", line)
if len(picked) != 4:
    fail(f"四個時間點只挑到 {sorted(picked)}")

# ---------------------------------------------------------------- 量的三次
runs = []
for r in RUNS:
    _, m, _ = load_run(r)
    p, rd = m.get("places") or {}, m.get("read") or {}
    runs.append({"run": r, "repo_head": m.get("repo_head"), "events": m.get("events"), "flow_at": (m.get("flow") or {}).get("at"),
                 "read_rows": rd.get("rows"), "polls": rd.get("polls"), "most": rd.get("most"), "paged": rd.get("paged"),
                 "watched": p.get("watched"), "judged": p.get("judged"), "skipped": p.get("skipped"), "unseen": p.get("unseen"),
                 "segments": [[x["expect"], x["judged"]] for x in p.get("segments") or []], "problems": len(p.get("problems") or []),
                 "error": m.get("error") or ""})
    if p.get("problems") or (m.get("flow") or {}).get("problems") or rd.get("problems"):
        fail(f"量的那一次 {r} 有對不上的：換 RUNS")


# ---------------------------------------------------------------- 多快（三次錄下來的離線算）
def timing(run):
    """一次的每秒紀錄 → (讀網頁一次的秒數, 網頁的資料讀到時過了幾秒, 寫一句的秒數, {車接下｜到站: [事件到句子第一次對上的秒數]})。
    每秒讀一次：相鄰兩次開始的時間差減 1 秒＝讀兩個網址花的。對上照量法（sim.against_places）同一種寫法。"""
    d, m, _ = load_run(run)
    lines = [json.loads(x) for x in (d / "api" / "live.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    tp = json.loads((d / "api" / "before" / "topology.json").read_text(encoding="utf-8"))["body"]
    reads = [b["at"] - a["at"] - 1.0 for a, b in zip(lines, lines[1:])]
    ages = [x["resources"]["body"]["age_sec"] for x in lines if (x["resources"].get("body") or {}).get("available")]
    says, said = [], []
    for x in lines:
        if x["resources"].get("status") != 200:
            continue
        spent = []
        for _ in range(20):
            t0 = time.perf_counter()
            facts, _ = places.describe(cfg, words, tp, x["resources"]["body"], x["schedule"]["body"])
            spent.append(time.perf_counter() - t0)
        says.append(sorted(spent)[len(spent) // 2])
        said.append((x["at"], next((f["text"] for f in facts if f["robot"] == m["robot"]), "")))
    cut_segs, cuts, _ = sim.place_plan(m)
    owned = f"手上有{cfg['say']['package']} {m['package']}"
    lags = {"車接下": [], "到站": []}
    for k, cut in enumerate(cuts):                      # 每一輪兩個切換：車接下（往這一站的路上）、到站（停在這一站）
        kind, node = next(sg for sg in cut_segs if sg[0] <= cut < sg[1])[2]
        for at, text in said:
            ok = (re.match(rf"{re.escape(m['robot'])}：(停在|到了) {re.escape(node)} 號點", text) if kind == "at"
                  else sim.WAY_RE.match(text.split("：", 1)[-1]) and f"{owned}，要去 {node} 號點" in text)
            if at >= cut - 3 and ok:
                lags["到站" if k % 2 else "車接下"].append(at - cut)
                break
    return reads, ages, says, lags


def mid(xs):
    return sorted(xs)[len(xs) // 2]


def system_value(path, pattern):
    """那一次建置用的調度系統程式（meta 的 src，只用 git 讀）裡的一個數字。"""
    found = re.search(pattern, sim.git("show", f"{meta['src']}:{sim.SRC}/fih_rmf_system/fih_rmf_system/{path}"), re.M)
    if not found:
        fail(f"調度系統 {meta['src']} 的 {path} 找不到「{pattern}」")
    return float(found.group(1))


reads, ages, says, lags = [], [], [], {"車接下": [], "到站": []}
for r in RUNS:
    a, b, c, d_ = timing(r)
    reads, ages, says = reads + a, ages + b, says + c
    for k in lags:
        lags[k] += d_[k]
if not reads or not says or not all(lags.values()):
    fail("多快算不出來（每秒的紀錄或切換對不上）")
speed = {"points": len(says), "read_ms": [mid(reads) * 1000, max(reads) * 1000], "say_ms": [mid(says) * 1000, max(says) * 1000],
         "age_s": [mid(ages), max(ages)], "lag_s": {k: [min(v), max(v), len(v)] for k, v in lags.items()},
         "rm_tick_s": system_value("resource_monitor/resource_monitor_node.py", r"^TICK_PERIOD_SEC = ([\d.]+)"),
         "web_poll_s": system_value("web_console/console.html", r"setInterval\(refreshResources, (\d+)\)") / 1000}

# ---------------------------------------------------------------- 程式與文件的行號
R = {
    "sim.s1": ref("evals/rmf_sim/sim.py", "s1"), "sim.Follow": ref("evals/rmf_sim/sim.py", "Follow"),
    "sim.against_read": ref("evals/rmf_sim/sim.py", "against_read"), "sim.blocked": ref("evals/rmf_sim/sim.py", "blocked"),
    "sim.against_dictionary": ref("evals/rmf_sim/sim.py", "against_dictionary"), "sim.against_flow": ref("evals/rmf_sim/sim.py", "against_flow"),
    "sim.Watch": ref("evals/rmf_sim/sim.py", "Watch"), "sim.place_plan": ref("evals/rmf_sim/sim.py", "place_plan"),
    "sim.against_places": ref("evals/rmf_sim/sim.py", "against_places"), "sim.read_back": ref("evals/rmf_sim/sim.py", "read_back"),
    "eventdb.load": ref("agent_core/eventdb.py", "load"), "eventdb.after": ref("agent_core/eventdb.py", "after"),
    "eventdb.catch_up": ref("agent_core/eventdb.py", "catch_up"), "eventdb.first": ref("agent_core/eventdb.py", "first"),
    "eventdb.ordered": ref("agent_core/eventdb.py", "ordered"),
    "flowcards.load": ref("agent_core/flowcards.py", "load"), "flowcards.walk": ref("agent_core/flowcards.py", "walk"),
    "places.load": ref("agent_core/places.py", "load"), "places.describe": ref("agent_core/places.py", "describe"),
    "places._where": ref("agent_core/places.py", "_where"), "places._zones": ref("agent_core/places.py", "_zones"),
    "places._near": ref("agent_core/places.py", "_near"), "places._work": ref("agent_core/places.py", "_work"),
    "geometry.to_ring": ref("agent_core/geometry.py", "to_ring"),
    "make_dictionary.build": ref("docs/調度系統文件/make_dictionary.py", "build"),
    "make_dictionary.topology": ref("docs/調度系統文件/make_dictionary.py", "topology"),
}
DOCS = {
    "events_db": where("skills_system/services/rmf.json", r'"events_db"'),
    "places": where("skills_system/services/rmf.json", r'"places"'),
    "card": where("skills_system/flows/rmf_dispatch.md", r"^## 工作包"),
    "dict_events": where("skills_system/maps/rmf_dispatch_dictionary.json", r'"events"'),
    "dict_topology": where("skills_system/maps/rmf_dispatch_dictionary.json", r'"topology": \{'),
    "map_station": where("skills_system/maps/rmf_dispatch.md", r"^## 站"),
    "map_zone": where("skills_system/maps/rmf_dispatch.md", r"^## 交通管制區"),
    "map_occupancy": where("skills_system/maps/rmf_dispatch.md", r"^## 占用"),
    "map_site": where("skills_system/maps/rmf_dispatch.md", r"^## 調度端的地圖"),
    "rules_st3p": where("docs/框架討論紀錄.md", r"^### 2026-12-17 資訊統整第 1 階段第 3 步的「位置」第一段"),
    "plan13": where("docs/調度系統資訊統整規劃書.md", r"^## 13\. "),
}
head = subprocess.run(["git", "-C", str(PROJECT), "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True).stdout.strip()
dirty = subprocess.run(["git", "-C", str(PROJECT), "status", "--porcelain", "--", "agent_core", "evals/rmf_sim", "skills_system"],
                       capture_output=True, text=True).stdout.strip()
src = words_all["source"]
out = {
    "made": datetime.now().strftime("%Y-%m-%d %H:%M"), "head": head + ("＋還沒 commit 的修改" if dirty else ""),
    "run": RUN, "run_dir": f"~/cah_eval/rmf_sim/runs/{RUN}",
    "case": {"package": package, "robot": robot, "start": str(meta["start"]), "stops": [str(x) for x in meta["stops"]],
             "steps": [{**x, "at": datetime.fromisoformat(x["at"]).strftime("%H:%M:%S")} for x in meta["steps"]], "events": meta["events"], "first_event_id": meta.get("first_event_id"),
             "src": meta["src"], "map": meta.get("map")},
    "card": [{"say": st["say"], "codes": st["codes"], "repeat": bool(st["repeat"])} for st in flow["steps"]],
    "order": order, "rows": step_rows,
    "rounds": [{"n": n, "station": rd["values"].get("站"), "robot": rd["values"].get("車"), "at": rd["at"]} for n, rd in enumerate(walked["rounds"], 1)],
    "walk_at": walked["at"], "walk_trouble": walked["trouble"],
    "dictionary": {"counts": src["counts"], "topology_fields": src["topology"]["fields"], "check": checked,
                   "codes": {c: {k: events_dict[c][k] for k in ("part", "meaning", "fields", "level")} for c in dict.fromkeys(r["code"] for r in step_rows)}},
    "read": meta["read"],
    "places": {"snapshots": placed["snapshots"], "judged": placed["judged"], "skipped": placed["skipped"], "unseen": placed["unseen"],
               "watched": meta["places"].get("watched"), "segments": placed["segments"], "skip": list(sim.PLACE_SKIP),
               "examples": [picked[k] for k in ("start", "way", "between", "end")], "near_m": cfg["say"]["near"],
               "say_point": cfg["say"]["point"], "say_zone": cfg["say"]["zone"]},
    "runs": runs, "speed": speed, "refs": R, "docs": DOCS,
}
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"[PASS] {sys.argv[1]}：{RUN}，事件 {meta['events']} 筆、流程卡 {len(step_rows)} 步、位置對了 {placed['judged']} 句、四個時間點；"
      f"讀網頁 {speed['read_ms'][0]:.1f} 毫秒、寫一句 {speed['say_ms'][0]:.3f} 毫秒、車變了到句子對上 "
      f"{min(v[0] for v in speed['lag_s'].values()):.1f}～{max(v[1] for v in speed['lag_s'].values()):.1f} 秒")
