"""調度系統剪報的資料（不是專案的程式）：照模擬調度系統錄的一次 S1（RUN），用現在的程式重算每一站——事件字典核對、流程卡走這一包、
每一秒的位置、追蹤與提醒（實際跑的照現在的量法再核對、用現在的程式再重播一次）、網頁跟著跑的——跟那一次錄下來的 meta.json 對，
對不上就停下來（程式改了做法，換成新的紀錄再重產）。
網頁的截圖：同一個資料夾的 web_shot.py 在一份複製的專案裡照紀錄的時間重播進真的網頁、用無頭的 Chrome 拍（要有 Chrome），寫在輸出的 JSON 旁邊：
追蹤的兩張 <名字>_web/、提醒的三張 <名字>_remind/、用說的設的三張 <名字>_say/（照 SAY_RUNS 的第一次重播，AI 那一步換成那一次存的回答，程式列的時機跟錄的對不上就停）。
量的三次（RUNS）：每一次都同時量位置、追蹤、網頁與提醒，數字取自各自的 meta.json。用說的設實際跑的三次（SAY_RUNS，sim.py run s1 --say）、資料庫重建的那一次
（REBUILD_RUN，--rebuild）也是。「錄過的每一次」只算跟 RUN 同一版調度系統的。句子的真模型評測（ASK_EVALS，evals/rmf_sim/remind_ask.py 寫在 evals/results/ 的，不進版控）
照 runs.jsonl 數，句子要跟現在的 remind_ask.json 一樣。跟著讀的數字取自那一次的紀錄（要連資料庫，重產時不重跑）。
多快（讀網頁、寫一句、網頁的資料多舊、車變了到句子對上）從三次錄下來的離線算，寫一句的時間是跑這支的電腦算的；資源監控多久重算、網頁多久重讀從那一次建置用的
調度系統程式讀（只用 git 讀）。程式與文件的行號照函式名稱、標題找：程式改了，重產就跟著變。寫成一個 JSON，給同一個資料夾的 build_deck.py 排成簡報。

用法（在專案的根目錄）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/調度系統剪報/deck_data.py <輸出的 JSON>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "evals" / "rmf_sim"))
import sim                                    # noqa: E402  12.7 的劇本與量法（常數、核對都用它的，不另寫一份）
from agent_core.background import hear  # noqa: E402
from agent_core.retrieval import places  # noqa: E402
from agent_core.common import schemas  # noqa: E402
from agent_core.common.config import LIVE_STALE_SEC, TRACK_CHOICES_MAX, TRACK_ID_MIN, TRACK_TICK_SEC   # noqa: E402

RUN = "20261230_223158"                       # 一站一站走的那一次（S1，追蹤、提醒與網頁跟著跑）；程式改了做法之後換成新的紀錄
RUNS = ("20261230_222812", "20261230_223006", RUN)     # 量的三次：每一次都同時有位置、追蹤、網頁與提醒
REBUILD_RUN = "20261230_223933"              # 資料庫重建的那一次（sim.py run s1 --rebuild）
SAY_RUNS = ("20261230_223351", "20261230_223544", "20261230_223739")       # 用說的設實際跑的三次（sim.py run s1 --say gemma4:26b）；第一次拍網頁
ASK_EVALS = ("remind_ask_20261230_3bwrap_gemma4_26b", "remind_ask_20261230_3bwrap_gemma4_e4b")   # 句子的真模型評測（evals/rmf_sim/remind_ask.py，每個模型 3 次）


def fail(text):
    print(f"[停下來] {text}")
    sys.exit(1)


def ref(path, name):
    """程式裡 def／class name 那一行 → 「檔案:行號」；找不到就停（程式改了名字，簡報要跟著改）。"""
    for no, line in enumerate((PROJECT / path).read_text(encoding="utf-8").splitlines(), 1):
        if re.match(rf"\s*(def|class) {re.escape(name)}\b", line):
            return f"{path}:{no}"
    fail(f"{path} 找不到 {name}")


def ref_in(path, cls, name):
    """class cls 裡的 def name（同名的方法有好幾個時用）→ 「檔案:行號」；找不到就停。"""
    lines = (PROJECT / path).read_text(encoding="utf-8").splitlines()
    start = next((k for k, line in enumerate(lines) if re.match(rf"class {re.escape(cls)}\b", line)), None)
    for no, line in enumerate(lines[start + 1:] if start is not None else [], start + 2 if start is not None else 0):
        if re.match(r"class ", line):
            break
        if re.match(rf"\s+def {re.escape(name)}\b", line):
            return f"{path}:{no}"
    fail(f"{path} 的 {cls} 找不到 {name}")


def jsonl(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()] if Path(path).exists() else []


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
mine = {k: meta["places"].get(k) for k in placed}
if not same(placed, mine) or placed["problems"]:
    fail("位置重算跟錄下來的不一樣（places.py 或量法改了：先 sim.py check 這一次，或換新的紀錄）")

# ---------------------------------------------------------------- 追蹤：實際跑的照現在的量法再核對一次、用現在的程式重播一次，跟錄下來的對
tr = meta.get("tracking") or {}
if not tr.get("live") or tr.get("problems"):
    fail("這一次沒有追蹤跟著跑的紀錄，或有對不上的（換成追蹤跟著跑的那一次）")
TRACK_KEYS = ("progress", "notices", "lags", "last", "problems")
REMIND_KEYS = TRACK_KEYS + ("reminders", "remind_lags")      # 這一次有提醒：設了哪些、各說了沒、多快也要一樣
CANCEL_KEYS = ("notices", "late", "reminders", "problems")
live_run = {k: tr["live"].get(k) for k in ("started", "finished", "reads", "read_first", "read_last")}
if not tr["live"].get("reminded") or not same({k: v for k, v in sim.against_tracking(run_dir, run_dir / "tracking", meta, live_run, True).items()
                                               if k in REMIND_KEYS}, {k: tr["live"][k] for k in REMIND_KEYS}):
    fail("實際跑的追蹤與提醒照現在的量法核對，跟錄下來的不一樣，或這一次沒有點提醒（先 sim.py check 這一次，或換成有提醒的那一次）")
with tempfile.TemporaryDirectory() as tmp:
    again = sim.replay(run_dir, meta, Path(tmp) / "replay")
    if not same({k: v for k, v in sim.against_tracking(run_dir, Path(tmp) / "replay", meta, again, False).items() if k in REMIND_KEYS},
                {k: tr["replay"][k] for k in REMIND_KEYS}):
        fail("用現在的程式重播追蹤與提醒，跟錄下來的不一樣（tracking.py、livestate.py 或流程卡改了：換新的紀錄）")
    replay_said = {n["key"]: n for d_ in (Path(tmp) / "replay").iterdir() for n in jsonl(d_ / "notices.jsonl") if n["kind"] == sim.tracking.REMIND}
    cut = sim.cancel_cut(meta)
    gone = sim.against_cancel(run_dir, Path(tmp) / "cancel", meta, sim.replay(run_dir, meta, Path(tmp) / "cancel", cancel=cut), cut)
    if gone["problems"] or not same({k: gone[k] for k in CANCEL_KEYS}, {k: tr["cancel"][k] for k in CANCEL_KEYS}):
        fail("用現在的程式重播改成取消的那一次，跟錄下來的不一樣（先 sim.py check 這一次）")
    cancel_notes = [n for d_ in (Path(tmp) / "cancel").iterdir() for n in jsonl(d_ / "notices.jsonl")]
tfolder = run_dir / "tracking" / tr["live"]["folder"]
progress = jsonl(tfolder / "progress.jsonl")
notices = jsonl(tfolder / "notices.jsonl")
tsaved = json.loads((tfolder / "track.json").read_text(encoding="utf-8"))
done_notice = next(n for n in notices if n["kind"] == "完成")
occ, first_seen, prev = sim.occurrences(meta["flow"]), {}, set()
for p_ in progress:
    now_ = sim.occurrences(p_["view"])
    for o in now_ - prev:
        first_seen.setdefault(o, p_["at"])
    prev = now_
round_no = {r["key"]: n for n, r in enumerate(meta["flow"]["rounds"], 1)}
track_steps = sorted(({"step": st_, "round": round_no.get(k_), "event": clock(t_.timestamp()), "shown": clock(first_seen[(k_, st_, t_)]),
                       "lag": round(first_seen[(k_, st_, t_)] - t_.timestamp(), 2), "t": t_.timestamp(), "seen": first_seen[(k_, st_, t_)]}
                      for k_, st_, t_ in occ),
                     key=lambda x: x["t"])
if len(track_steps) != len(occ):
    fail("追蹤的進度裡少了照卡走出來的步驟")


def shown_at(step, rnd):
    return next(x["seen"] for x in track_steps if x["step"] == step and x["round"] == rnd)


def last_before(at):
    return max((p_ for p_ in progress if p_["at"] < at), key=lambda p_: p_["at"])


picks = [("開始追的第一則（還沒配到車，位置那一段不寫）", progress[0]),
         ("配到車之後：位置那一段照狀態記憶", next(p_ for p_ in progress if p_["place"])),
         ("往第 1 站的路上（到站之前的最後一則）", last_before(shown_at("到站", 1))),
         ("第 1 站做完、第 2 站交給派工", next(p_ for p_ in progress if p_["at"] >= shown_at("做完", 1))),
         ("往第 2 站的路上（到站之前的最後一則）", last_before(shown_at("到站", 2))),
         ("最後一則（完成）", progress[-1])]
memory_picks = [("出發前（剛配到車）", picks[1][1]), ("往第 1 站的路上", picks[2][1]), ("第 1 站做完", picks[3][1]), ("做完", progress[-1])]
track_runs = []
for r in RUNS:
    rd_, m_, _ = load_run(r)
    t_ = m_.get("tracking") or {}
    lv = t_.get("live") or {}
    if t_.get("problems") or not lv:
        fail(f"量的那一次 {r} 沒有追蹤的紀錄或有對不上的：換 RUNS")
    ns = [json.loads(x) for x in (rd_ / "tracking" / lv["folder"] / "notices.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    done = next(n for n in ns if n["kind"] == "完成")
    track_runs.append({"run": r, "events": m_.get("events"), "progress": lv["progress"], "worst": max(v[1] for v in lv["lags"].values()),
                       "best": min(v[0] for v in lv["lags"].values()), "done_lag": round(done["at"] - datetime.fromisoformat(done["ts"]).timestamp(), 2),
                       "start": lv["sent_to_start"], "reads": lv["reads"], "read_lag": [lv["read_lag"]["median"], lv["read_lag"]["max"]],
                       "first_read": round(lv["read_first"] - lv["started"], 3), "last_read": round(lv["finished"] - lv["read_last"], 3),
                       "replay": t_["replay"]["progress"], "restart_same": t_["restart"]["notices"] == t_["replay"]["notices"]
                       and t_["restart"]["last"] == t_["replay"]["last"], "notice": done["text"]})

# ---------------------------------------------------------------- 網頁：實際跑的照現在的量法再核對；照紀錄的時間重播進真的網頁、拍兩張
tw = meta.get("tracking_web") or {}
if not tw.get("polls") or tw.get("problems") or tw.get("error"):
    fail("這一次沒有網頁跟著跑的紀錄，或有對不上的（換成網頁跟著跑的那一次）")
if not same(sim.against_web(run_dir, meta, {"started": tw.get("started"), "finished": tw.get("finished"), "slowest": tw.get("slowest_poll"),
                                            "error": tw.get("error"), "answer": tw.get("answer"), "reminded": tw.get("reminded")}), tw):
    fail("網頁跟著跑的照現在的量法核對，跟錄下來的不一樣（先 sim.py check 這一次）")
web_picks = [("往第 2 站的路上：同一則每秒更新", picks[4][1]["at"]), ("走完：那一則收起來，完成另外一則", tw["finished"] + 2)]
web_done = [n["text"] for d_ in (run_dir / "tracking_web" / "files").iterdir() for n in jsonl(d_ / "notices.jsonl") if n["kind"] == "完成"]
if len(web_done) != 1 or web_done[0] not in tw["notices"]:
    fail(f"網頁跟著跑的存檔裡完成的通知要剛好一則：{web_done}")


def web_shot(folder, moments, remind=None, run=None, say=False):
    """在一份複製的專案裡跑 web_shot.py（網頁伺服器的存檔寫在複製的那一份，不動專案的 logs/）→ shots.json 的內容。
    run：照哪一次的紀錄（沒給是 RUN）；say：用說的設（那一次要是 run s1 --say 錄的）。"""
    copy = Path(tempfile.mkdtemp(prefix="deck_web_"))
    try:
        for name in sim.WEB_COPY:
            (shutil.copytree if (PROJECT / name).is_dir() else shutil.copy2)(PROJECT / name, copy / name)
        got = subprocess.run([sys.executable, "-B", str(HERE / "web_shot.py"), str(sim.ROOT / "runs" / run if run else run_dir), str(folder)]
                             + (["--remind", remind] if remind else []) + (["--say"] if say else [])
                             + [repr(t) for t in moments], cwd=copy, env={**os.environ, "OLLAMA_HOST": "127.0.0.1:9"},
                             capture_output=True, text=True, timeout=300)
    finally:
        shutil.rmtree(copy, ignore_errors=True)
    if got.returncode != 0:
        fail(f"網頁的截圖沒拍成：{(got.stdout + got.stderr)[-800:]}")
    return json.loads((folder / "shots.json").read_text(encoding="utf-8"))


shot_dir = Path(sys.argv[1]).resolve().with_name(Path(sys.argv[1]).stem + "_web")
shots = web_shot(shot_dir, [t for _, t in web_picks])
if not (len(shots) == 2 and shots[0]["page"][-1].startswith("追蹤中\n") and len(shots[0]["lines"]) == 1
        and shots[0]["page"][-1].split("\n")[1] == shots[0]["lines"][0]
        and shots[1]["page"][-2:] == [f"追蹤：走完了\n{tw['last']}", f"完成\n{web_done[0]}"]):
    fail(f"網頁上拍到的不是要的那幾則：{[x['page'] for x in shots]}")
web_runs = []
for r in RUNS:
    _, m_, _ = load_run(r)
    w_ = m_.get("tracking_web") or {}
    if not w_.get("polls") or w_.get("problems") or w_.get("error"):
        fail(f"量的那一次 {r} 沒有網頁的紀錄或有對不上的：換 RUNS")
    web_runs.append({"run": r, "polls": w_["polls"], "best": min(v[0] for v in w_["lags"].values()), "worst": max(v[1] for v in w_["lags"].values()),
                     "saved": max(v[1] for v in w_["saved_lags"].values()), "done_lag": w_["done_lag"], "slowest": w_["slowest_poll"]})
page_poll = re.search(r"^const TRACK_POLL_MS = (\d+);", (PROJECT / "web_app/static/index.html").read_text(encoding="utf-8"), re.M)
if not page_poll:
    fail("web_app/static/index.html 找不到 TRACK_POLL_MS（網頁多久讀一次）")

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

# ---------------------------------------------------------------- 提醒：實際跑的每一個、網頁照紀錄重播點一個拍三張、改成取消的那一次、量的三次、錄過的每一次
rsaved = tsaved.get("reminders") or []
rsaid = {n["key"]: n for n in notices if n["kind"] == sim.tracking.REMIND}
if {r["key"] for r in rsaved} != sim.occasion_keys(meta) or any(r["status"] != "said" or r["key"] not in rsaid for r in rsaved):
    fail("實際跑的那一次，列出來的時機要都點了、都說了（換成追蹤跟著跑、有點提醒的那一次）")
if sim.REMIND_AT not in replay_said:
    fail(f"重播沒有說 {sim.REMIND_AT} 的提醒")
remind_picks = [("點了：進度下面多一行「等：…」，旁邊「不用了」", picks[2][1]["at"]),
                ("到了：另外一則「提醒」，等的那一行打勾", replay_said[sim.REMIND_AT]["at"] + 0.5)]
remind_dir = Path(sys.argv[1]).resolve().with_name(Path(sys.argv[1]).stem + "_remind")
rshots = web_shot(remind_dir, [t for _, t in remind_picks], sim.REMIND_AT)
bar = rshots[0] if rshots and rshots[0].get("kind") == "bar" else {}
at_text = next((o["text"] for o in bar.get("options") or [] if o["key"] == sim.REMIND_AT), None)
said_text = replay_said[sim.REMIND_AT]["text"]
if not (len(rshots) == 3 and bar.get("buttons") == [o["text"] for o in bar["options"]] and {o["key"] for o in bar["options"]} == sim.occasion_keys(meta)
        and any(x.startswith(f"等：{at_text}") for x in rshots[1]["rem"])
        and f"提醒\n{said_text}" in rshots[2]["page"] and any(x.startswith(f"{at_text} ✓ ") for x in rshots[2]["rem"])):
    fail(f"網頁上拍到的提醒不是要的那幾則：{[{k: x.get(k) for k in ('buttons', 'rem', 'page')} for x in rshots]}")
remind_runs = []
for r in RUNS:
    _, m_, _ = load_run(r)
    t_, w_ = m_.get("tracking") or {}, m_.get("tracking_web") or {}
    lv = t_.get("live") or {}
    if t_.get("problems") or w_.get("problems") or not lv.get("remind_lags") or w_.get("remind_lag") is None:
        fail(f"量的那一次 {r} 沒有提醒的紀錄或有對不上的：換 RUNS")
    rd_ = sim.ROOT / "runs" / r
    tails = {name: [n["text"].partition("｜")[2] for d_ in folders for n in jsonl(d_ / "notices.jsonl") if n.get("key") == sim.REMIND_AT
                    and n["kind"] == sim.tracking.REMIND]
             for name, folders in (("track", [rd_ / "tracking" / lv.get("folder", "")]), ("web", list((rd_ / "tracking_web" / "files").iterdir())))}
    if any(len(v) != 1 for v in tails.values()):
        fail(f"提醒量的那一次 {r}：{sim.REMIND_AT} 的提醒要追蹤、網頁各說一次：{tails}")
    remind_runs.append({"run": r, "web": (w_.get("reminded") or {}).get("answer", {}).get("wait"), "web_lag": w_["remind_lag"], "polls": w_["polls"],
                        "tail": {k: v[0] for k, v in tails.items()},
                        "set": len(lv["reminders"]), "said": sum(v == "said" for v in lv["reminders"].values()),
                        "live": [min(lv["remind_lags"].values()), max(lv["remind_lags"].values())],
                        "replay": [min(t_["replay"]["remind_lags"].values()), max(t_["replay"]["remind_lags"].values())],
                        "restart_same": t_["restart"]["notices"] == t_["replay"]["notices"], "cancel": t_["cancel"]["reminders"]})
def recorded():
    """跟 RUN 同一版調度系統錄過的每一次：(資料夾, meta.json 的 tracking)。更早的紀錄用的是舊的步驟名字，不算。"""
    for d in sorted(p for p in (sim.ROOT / "runs").iterdir() if (p / "meta.json").exists()):
        m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        if m.get("src") == meta["src"]:
            yield d, m.get("tracking") or {}


replayed = []
for d_, t_ in recorded():
    rp = t_.get("replay") or {}
    if "reminders" not in rp:
        continue
    rs, cn = t_.get("restart") or {}, t_.get("cancel") or {}
    replayed.append({"run": d_.name, "set": len(rp["reminders"]), "said": sum(v == "said" for v in rp["reminders"].values()),
                     "lags": list(rp["remind_lags"].values()), "same": not rp["problems"] and not rs.get("problems") and rs.get("notices") == rp["notices"],
                     "cancel": bool(cn) and not cn.get("problems"), "live_bad": [p for p in t_.get("problems") or [] if not p.startswith(("重播", "中途", "取消"))]})
if not replayed or not all(x["same"] and x["cancel"] and x["said"] == x["set"] for x in replayed):
    fail(f"錄過的有提醒重播沒都對：{[x['run'] for x in replayed if not (x['same'] and x['cancel'] and x['said'] == x['set'])]}")
remind = {
    "steps": list(flow["remind"]), "keys_order": [r["key"] for r in rsaved], "choices_max": TRACK_CHOICES_MAX,
    "occasions": [{"key": r["key"], "text": r["text"], "set": round(r["set"] - tr["live"]["started"], 2), "event": clock(sim.epoch(r["ts"])),
                   "said": clock(rsaid[r["key"]]["at"]), "lag": round(rsaid[r["key"]]["at"] - sim.epoch(r["ts"]), 2), "notice": rsaid[r["key"]]["text"],
                   "replay": replay_said[r["key"]]["text"] if r["key"] in replay_said else ""} for r in rsaved],
    "notices": [{"kind": n["kind"], "key": n.get("key"), "at": clock(n["at"]), "text": n["text"],
                 "lag": round(n["at"] - sim.epoch(n["ts"]), 2)} for n in notices],
    "cancel": {"cut": clock(cut), "after": sim.CANCEL_AFTER, "drop": list(sim.CANCEL_DROP), "late": sim.CANCEL_LATE,
               "late_at": clock(tr["cancel"]["late"]["at"]), "late_answer": tr["cancel"]["late"]["answer"], "reminders": tr["cancel"]["reminders"],
               "notices": [{"kind": n["kind"], "key": n.get("key"), "at": clock(n["at"]), "text": n["text"]} for n in cancel_notes]},
    "web": {"key": sim.REMIND_AT, "text": at_text, "lag": tw["remind_lag"], "clicked": clock(tw["reminded"]["at"]),
            "shots": [{"title": "按「提醒我」：輸入框上面列出還沒到的時機（程式列的）", "at": clock(bar["at"]), "file": bar["file"], "size": bar["size"],
                       "page": bar["buttons"]}]
            + [{"title": t, "at": clock(x["at"]), "file": x["file"], "size": x["size"], "page": x["page"]} for (t, _), x in zip(remind_picks, rshots[1:])],
            "said": said_text},
    "runs": remind_runs,
    "replayed": {"runs": len(replayed), "first": replayed[0]["run"], "last": replayed[-1]["run"], "set": sum(x["set"] for x in replayed),
                 "said": sum(x["said"] for x in replayed), "lag": [min(v for x in replayed for v in x["lags"]), max(v for x in replayed for v in x["lags"])],
                 "live_bad": [x["run"] for x in replayed if x["live_bad"]]},
}

# ---------------------------------------------------------------- 用說的設：再量的三次、網頁照第一次重播拍（AI 那一步用錄的回答）、16 句的真模型評測
say_runs = []
for r in SAY_RUNS:
    _, m_, _ = load_run(r)
    w_ = m_.get("tracking_web") or {}
    rec = w_.get("reminded") or {}
    card_ = rec.get("card") or {}
    if (w_.get("problems") or (m_.get("tracking") or {}).get("problems") or rec.get("said") != sim.REMIND_SAY or card_.get("by") != "AI"
            or (card_.get("pick") or {}).get("key") != sim.REMIND_AT or (rec.get("answer") or {}).get("wait") != card_["pick"]["text"]):
        fail(f"用說的設量的那一次 {r}：要是 run s1 --say、AI 挑到 {sim.REMIND_AT}、按了對、沒有對不上的")
    say_runs.append({"run": r, "ask_ms": rec["ask_ms"], "lag": w_["remind_lag"], "reason": card_["reason"], "pick": card_["pick"]["text"],
                     "buttons": ["對"] + [o["text"] for o in card_["others"]], "hint": card_.get("hint", ""), "found": card_.get("found") or []})
say_dir = Path(sys.argv[1]).resolve().with_name(Path(sys.argv[1]).stem + "_say")
sshots = web_shot(say_dir, [], run=SAY_RUNS[0], say=True)
say_first = say_runs[0]
said_line = f"｜你說：「{sim.REMIND_SAY}」"
if not (len(sshots) == 2 and sshots[0]["kind"] == "say" and sshots[0]["page"][0] == f"你\n/remind {sim.REMIND_SAY}"
        and sshots[0]["page"][1].startswith(f"提醒\n我會在 {say_first['pick']} 時提醒你。對嗎？\n（AI：{say_first['reason']}）")
        and sshots[0]["buttons"] == say_first["buttons"]
        and sshots[1]["page"][-1].startswith("提醒\n") and sshots[1]["page"][-1].endswith(said_line)):
    fail(f"網頁上拍到的用說的設不是要的那幾則：{[x.get('page') for x in sshots]}")
# 程式先對（tracking.narrow）：對到的字縮小過，給 AI 的只剩有那個字的時機；每一行都是卡上的時機、挑的那一個剛好一行
timings_ = [say_first["pick"]] + say_first["buttons"][1:]
if (sum(x.endswith(say_first["pick"]) for x in sshots[0]["lines"]) != 1 or not all(any(x.endswith(t) for t in timings_) for x in sshots[0]["lines"])
        or (say_first["found"] and not all(any(f in x for f in say_first["found"]) for x in sshots[0]["lines"]))):
    fail(f"給 AI 的那幾行要是卡上的時機、有程式對到的字 {say_first['found']}、挑的那一個剛好一行：{sshots[0]['lines']}")
ids_ = [str(n) for n in range(1, len(sshots[0]["lines"]) + 1)]
say_pick = next(k for k, x in enumerate(sshots[0]["lines"]) if x.endswith(say_first["pick"])) + 1
ask_cases = json.loads((PROJECT / "evals/rmf_sim/remind_ask.json").read_text(encoding="utf-8"))["sentences"]
ask_evals = []
for name in ASK_EVALS:
    head_ = (PROJECT / "evals/results" / name / "report.md").read_text(encoding="utf-8").splitlines()[0]
    model_ = re.match(r"# 用說的設提醒：(\S+)（(\d+) 次）", head_)
    got_ = jsonl(PROJECT / "evals/results" / name / "runs.jsonl")
    if not model_ or not got_ or {(r["n"], r["said"]) for r in got_} != {(k, c["said"]) for k, c in enumerate(ask_cases, 1)}:
        fail(f"用說的設的評測 {name}：沒有結果，或句子跟現在的 evals/rmf_sim/remind_ask.json 不一樣（換 ASK_EVALS：照現在的句子重量）")
    ai_ = sorted(r["ms"] for r in got_ if r["by"] == "AI")
    kinds_ = {}
    for r in got_:
        kinds_.setdefault(r["kind"], [0, 0])
        kinds_[r["kind"]][0] += not r["wrong"]
        kinds_[r["kind"]][1] += 1
    wrong_ = {}
    for r in got_:
        if r["wrong"]:
            wrong_.setdefault((r["n"], r["said"], r["wrong"]), []).append(r["run"])
    ask_evals.append({"model": model_.group(1), "times": int(model_.group(2)), "ok": sum(not r["wrong"] for r in got_), "n": len(got_),
                      "kinds": kinds_, "ai_ms": [mid(ai_), ai_[-1]], "prog_ms": max(r["ms"] for r in got_ if r["by"] == "程式"),
                      "by_prog": len({r["n"] for r in got_ if r["by"] == "程式"}),
                      "wrong": [{"n": n, "said": t, "why": w, "times": len(v)} for (n, t, w), v in sorted(wrong_.items())],
                      "run": name})
say = {
    "said": sim.REMIND_SAY, "key": sim.REMIND_AT, "runs": say_runs,
    "lines": sshots[0]["lines"], "picked": say_pick,
    "system": hear._p("system"), "user": hear._p("user", said=sim.REMIND_SAY, options="\n".join(f"{n}. {x}" for n, x in enumerate(sshots[0]["lines"], 1))),
    "schema": schemas.hear_schema(ids_, hear.NONE), "version": hear.version(),
    "shots": {"card": sshots[0]["files"][0], "bar": sshots[0]["files"][1], "sizes": sshots[0]["sizes"], "page": sshots[0]["page"], "head": sshots[0]["head"],
              "at": clock(sshots[0]["at"]), "arrived": {"file": sshots[1]["file"], "size": sshots[1]["size"], "at": clock(sshots[1]["at"]), "page": sshots[1]["page"]}},
    "evals": ask_evals, "sentences": len(ask_cases), "kinds": list(dict.fromkeys(c["kind"] for c in ask_cases)),
}

# ---------------------------------------------------------------- 資料庫重建：正式跑的那一次（刪掉、接上、說一次、追到完成；讀不到的那幾秒網頁上那一則）、錄過的每一次的重建重播
brun, bmeta, _ = load_run(REBUILD_RUN)
rb, btr, bweb = bmeta.get("rebuilt") or {}, bmeta.get("tracking") or {}, bmeta.get("tracking_web") or {}
blv = btr.get("live") or {}
if not rb or btr.get("problems") or bweb.get("problems") or blv.get("reset_lag") is None or bweb.get("reset_lag") is None:
    fail(f"重建的那一次 {REBUILD_RUN} 沒有重建的紀錄或有對不上的：換 REBUILD_RUN（sim.py run s1 --rebuild）")
bnotes = jsonl(brun / "tracking" / blv["folder"] / "notices.jsonl")
bresets = [n for n in bnotes if n["kind"] == sim.walker.RESET]
wresets = [n for d_ in (brun / "tracking_web" / "files").iterdir() for n in jsonl(d_ / "notices.jsonl") if n["kind"] == sim.walker.RESET]
if len(bresets) != 1 or len(wresets) != 1 or bresets[0]["text"] != wresets[0]["text"]:
    fail(f"重建的那一次「{sim.walker.RESET}」要追蹤、網頁各說一次、字一樣：{[n['text'] for n in bresets]}、{[n['text'] for n in wresets]}")
blind = bweb.get("blind") or [rb["at"], rb["at"], 0]
seen_tail, outage_lines = None, []
for st in jsonl(brun / "tracking_web" / "states.jsonl"):
    if not blind[0] <= st["at"] <= blind[1] or not st.get("trackings"):
        continue
    tail = st["trackings"][0]["line"].partition("｜")[2].partition("。走過的：")[0]
    if tail != seen_tail:
        outage_lines.append({"s": round(st["at"] - rb["at"], 1), "tail": tail})
        seen_tail = tail
replayed_rebuild = []                              # 同一版錄過的每一次：把紀錄改成從 1 重新編號的重播
for d_, t_ in recorded():
    a_, b_ = t_.get("rebuild") or {}, t_.get("rebuild_restart") or {}
    if "reset_lag" in a_ and "reset_lag" in b_:
        replayed_rebuild.append({"run": d_.name, "lag": a_["reset_lag"], "restart": b_["reset_lag"], "ok": not a_["problems"] and not b_["problems"]})
if not replayed_rebuild or not all(x["ok"] for x in replayed_rebuild):
    fail(f"錄過的重建重播沒都對：{[x['run'] for x in replayed_rebuild if not x['ok']]}（先 sim.py check）")
rebuild = {
    "run": REBUILD_RUN, "removed": clock(rb["at"]), "ready": round(rb["ready"] - rb["at"], 1), "reader": round(rb["reader"] - rb["at"], 1),
    "before": max(r["id"] for r in jsonl(brun / "events_before.jsonl")), "after": rb["after"], "merged": rb["merged"], "read": bresets[0]["id"].split()[1],
    "reset": bresets[0]["text"], "reset_lag": blv["reset_lag"], "web_reset_lag": bweb["reset_lag"],
    "misses": len(blv.get("missed") or []), "blind": blind[2], "blind_s": [round(blind[0] - rb["at"], 1), round(blind[1] - rb["at"], 1)],
    "polls": bweb["polls"], "worst": max(v[1] for v in blv["lags"].values()), "web_worst": max(v[1] for v in bweb["lags"].values()),
    "notices": [{"kind": n["kind"], "at": clock(n["at"]), "s": round(n["at"] - rb["at"], 1), "text": n["text"]} for n in bnotes],
    "outage": outage_lines,
    "replayed": {"runs": len(replayed_rebuild), "lag": [min(x["lag"] for x in replayed_rebuild), max(x["lag"] for x in replayed_rebuild)],
                 "restart": [min(x["restart"] for x in replayed_rebuild), max(x["restart"] for x in replayed_rebuild)]},
}

# ---------------------------------------------------------------- 程式與文件的行號
R = {
    "sim.s1": ref("evals/rmf_sim/sim.py", "s1"), "sim.Follow": ref("evals/rmf_sim/sim.py", "Follow"),
    "sim.against_read": ref("evals/rmf_sim/sim.py", "against_read"), "sim.blocked": ref("evals/rmf_sim/sim.py", "blocked"),
    "sim.against_dictionary": ref("evals/rmf_sim/sim.py", "against_dictionary"), "sim.against_flow": ref("evals/rmf_sim/sim.py", "against_flow"),
    "sim.Watch": ref("evals/rmf_sim/sim.py", "Watch"), "sim.place_plan": ref("evals/rmf_sim/sim.py", "place_plan"),
    "sim.against_places": ref("evals/rmf_sim/sim.py", "against_places"), "sim.read_back": ref("evals/rmf_sim/sim.py", "read_back"),
    "eventdb.load": ref("agent_core/retrieval/eventdb.py", "load"), "eventdb.after": ref("agent_core/retrieval/eventdb.py", "after"),
    "eventdb.catch_up": ref("agent_core/retrieval/eventdb.py", "catch_up"), "eventdb.first": ref("agent_core/retrieval/eventdb.py", "first"),
    "eventdb.ordered": ref("agent_core/retrieval/eventdb.py", "ordered"),
    "flowcards.load": ref("agent_core/retrieval/flowcards.py", "load"), "flowcards.walk": ref("agent_core/retrieval/flowcards.py", "walk"),
    "places.load": ref("agent_core/retrieval/places.py", "load"), "places.describe": ref("agent_core/retrieval/places.py", "describe"),
    "places._where": ref("agent_core/retrieval/places.py", "_where"), "places._zones": ref("agent_core/retrieval/places.py", "_zones"),
    "places._near": ref("agent_core/retrieval/places.py", "_near"), "places._work": ref("agent_core/retrieval/places.py", "_work"),
    "geometry.to_ring": ref("agent_core/retrieval/geometry.py", "to_ring"),
    "sim.Track": ref("evals/rmf_sim/sim.py", "Track"), "sim.begin": ref("evals/rmf_sim/sim.py", "begin"),
    "sim.replay": ref("evals/rmf_sim/sim.py", "replay"), "sim.against_tracking": ref("evals/rmf_sim/sim.py", "against_tracking"),
    "sim.track_back": ref("evals/rmf_sim/sim.py", "track_back"), "sim.track_report": ref("evals/rmf_sim/sim.py", "track_report"),
    "direct.parse_direct": ref("agent_core/execution/direct.py", "parse_direct"), "track.run_track": ref("agent_core/background/track.py", "run_track"), "walker.find": ref("agent_core/retrieval/walker.py", "find"),
    "walker.candidates": ref("agent_core/retrieval/walker.py", "candidates"), "tracking.Tracker": ref("agent_core/background/tracking.py", "Tracker"),
    "walker.feed": ref("agent_core/retrieval/walker.py", "feed"), "walker.look": ref("agent_core/retrieval/walker.py", "look"),
    "walker.line": ref("agent_core/retrieval/walker.py", "line"), "walker._notices": ref("agent_core/retrieval/walker.py", "_notices"),
    "tracking.Board": ref("agent_core/background/tracking.py", "Board"), "tracking.start": ref("agent_core/background/tracking.py", "start"),
    "tracking.tick": ref("agent_core/background/tracking.py", "tick"), "tracking.resume": ref("agent_core/background/tracking.py", "resume"),
    "tracking._live": ref("agent_core/background/tracking.py", "_live"),
    "livestate.Memory": ref("agent_core/retrieval/livestate.py", "Memory"), "livestate.update": ref("agent_core/retrieval/livestate.py", "update"),
    "livestate.say": ref("agent_core/retrieval/livestate.py", "say"),
    "eventdb.recent": ref("agent_core/retrieval/eventdb.py", "recent"), "flowcards.related": ref("agent_core/retrieval/flowcards.py", "related"),
    "flowcards.fields_to": ref("agent_core/retrieval/flowcards.py", "fields_to"), "places.namer": ref("agent_core/retrieval/places.py", "namer"),
    "flows.direct_turn": ref("web_app/flows.py", "direct_turn"), "track.Service": ref("agent_core/background/track.py", "Service"),
    "track.state": ref("agent_core/background/track.py", "state"), "tracking.view": ref("agent_core/background/tracking.py", "view"),
    "index.pollTracking": where("web_app/static/index.html", r"^async function pollTracking\("),
    "index.renderTracking": where("web_app/static/index.html", r"^function renderTracking\("),
    "sim.Page": ref("evals/rmf_sim/sim.py", "Page"), "sim.against_web": ref("evals/rmf_sim/sim.py", "against_web"),
    "make_dictionary.build": ref("docs/調度系統文件/make_dictionary.py", "build"),
    "make_dictionary.topology": ref("docs/調度系統文件/make_dictionary.py", "topology"),
    "tracking._occasions": ref("agent_core/background/tracking.py", "_occasions"), "tracking.options": ref("agent_core/background/tracking.py", "options"),
    "tracking.Tracker.remind": ref_in("agent_core/background/tracking.py", "Tracker", "remind"),
    "tracking._reminded": ref_in("agent_core/background/tracking.py", "Tracker", "_reminded"),
    "tracking._remind_notice": ref("agent_core/background/tracking.py", "_remind_notice"), "tracking._missed_notice": ref("agent_core/background/tracking.py", "_missed_notice"),
    "tracking.Board.remind": ref_in("agent_core/background/tracking.py", "Board", "remind"),
    "tracking.Board.unremind": ref_in("agent_core/background/tracking.py", "Board", "unremind"),
    "tracking.Board.stop": ref_in("agent_core/background/tracking.py", "Board", "stop"),
    "track.remind": ref_in("agent_core/background/track.py", "Service", "remind"), "track.action": ref("agent_core/background/track.py", "action"),
    "index.renderReminders": where("web_app/static/index.html", r"^function renderReminders\("),
    "index.showRemindOptions": where("web_app/static/index.html", r"^function showRemindOptions\("),
    "index.setRemind": where("web_app/static/index.html", r"^async function setRemind\("),
    "sim.click_new": ref("evals/rmf_sim/sim.py", "click_new"), "sim.cancelled": ref("evals/rmf_sim/sim.py", "cancelled"),
    "sim.against_reminders": ref("evals/rmf_sim/sim.py", "against_reminders"), "sim.against_cancel": ref("evals/rmf_sim/sim.py", "against_cancel"),
    "tracking.Board._moved": ref_in("agent_core/background/tracking.py", "Board", "_moved"), "walker.Walker.reset": ref_in("agent_core/retrieval/walker.py", "Walker", "reset"),
    "eventdb.upto": ref("agent_core/retrieval/eventdb.py", "upto"), "walker._ident": ref("agent_core/retrieval/walker.py", "_ident"),
    "sim.rebuild_db": ref("evals/rmf_sim/sim.py", "rebuild_db"), "sim.against_rebuild": ref("evals/rmf_sim/sim.py", "against_rebuild"),
    "track.run_remind": ref("agent_core/background/track.py", "run_remind"), "track.ask": ref_in("agent_core/background/track.py", "Service", "ask"),
    "track._line": ref("agent_core/background/track.py", "_line"), "track._keep": ref_in("agent_core/background/track.py", "Service", "_keep"),
    "tracking.narrow": ref("agent_core/background/tracking.py", "narrow"), "tracking.hint": ref("agent_core/background/tracking.py", "hint"),
    "tracking.Board.asks": ref_in("agent_core/background/tracking.py", "Board", "asks"), "hear.pick": ref("agent_core/background/hear.py", "pick"),
    "schemas.hear_schema": ref("agent_core/common/schemas.py", "hear_schema"),
    "index.showAsk": where("web_app/static/index.html", r"^function showAsk\("),
    "sim.say_new": ref("evals/rmf_sim/sim.py", "say_new"), "remind_ask.main": ref("evals/rmf_sim/remind_ask.py", "main"),
}
DOCS = {
    "events_db": where("skills_system/rmf_dispatch/rmf.service.json", r'"events_db"'),
    "places": where("skills_system/rmf_dispatch/rmf.service.json", r'"places"'),
    "card": where("skills_system/rmf_dispatch/FLOWS.md", r"^## 工作包"),
    "dict_events": where("skills_system/rmf_dispatch/dictionary.json", r'"events"'),
    "dict_topology": where("skills_system/rmf_dispatch/dictionary.json", r'"topology": \{'),
    "map_station": where("skills_system/rmf_dispatch/MAP.md", r"^## 站"),
    "map_zone": where("skills_system/rmf_dispatch/MAP.md", r"^## 交通管制區"),
    "map_occupancy": where("skills_system/rmf_dispatch/MAP.md", r"^## 占用"),
    "map_site": where("skills_system/rmf_dispatch/MAP.md", r"^## 調度端的地圖"),
    "rules_st3p": where("docs/框架討論紀錄.md", r"^### 2026-12-17 資訊統整第 1 階段第 3 步的「位置」第一段"),
    "plan13": where("docs/調度系統資訊統整規劃書.md", r"^## 13\. "),
    "card_labels": where("skills_system/rmf_dispatch/FLOWS.md", r"^- 一輪："),
    "rules_st4t": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步的追蹤第一段（st4t）：開跑前的規則"),
    "results_st4t": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步的追蹤第一段（st4t）：量完的結果"),
    "plan14": where("docs/調度系統資訊統整規劃書.md", r"^## 14\. "),
    "track": where("skills_system/rmf_dispatch/rmf.service.json", r'"track"'),
    "rules_st4w": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步的追蹤第二段（st4w）：定了"),
    "results_st4w": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步的追蹤第二段（st4w）：量完的結果"),
    "card_remind": where("skills_system/rmf_dispatch/FLOWS.md", r"^- 提醒："),
    "rules_st4r": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步的提醒（st4r）：草案與規則"),
    "results_st4r": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步的提醒第一段（st4r）：量完的結果"),
    "todo85": where("doc/待辦清單.md", r"^\| 85 \|"),
    "hear_md": where("prompts/harness/hear.md", r"^<!-- @system -->"),
    "rules_st4r2": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步的提醒第二段（st4r2）"),
    "remind_ask_json": where("evals/rmf_sim/remind_ask.json", r'"sentences"'),
    "rules_st4d": where("docs/框架討論紀錄.md", r"^### 2026-12-18 資訊統整第 1 階段第 4 步：事件資料庫重建過時照實說"),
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
    "tracking": {"live": {k: tr["live"][k] for k in ("progress", "reads", "sent_to_start", "read_lag", "lags", "last", "notices")},
                 "first_read": round(tr["live"]["read_first"] - tr["live"]["started"], 3), "last_read": round(tr["live"]["finished"] - tr["live"]["read_last"], 3),
                 "started": clock(tr["live"]["started"]), "finished": clock(tr["live"]["finished"]),
                 "replay": {k: tr["replay"][k] for k in ("progress", "reads", "last", "notices")},
                 "restart": {"cut": clock(tr["restart"]["cut"]), "progress": tr["restart"]["progress"], "same": tr["restart"]["notices"] == tr["replay"]["notices"]
                             and tr["restart"]["last"] == tr["replay"]["last"]},
                 "steps": [{k: v for k, v in x.items() if k not in ("t", "seen")} for x in track_steps],
                 "lines": [{"title": t, "at": clock(p_["at"]), "line": p_["line"]} for t, p_ in picks],
                 "memory": [{"title": t, "at": clock(p_["at"]), "data_at": clock(p_["data_at"]), "old": round(p_["at"] - p_["data_at"], 2),
                             "place": "；".join(p_["place"].values())} for t, p_ in memory_picks],
                 "notice": done_notice | {"at": clock(done_notice["at"]), "lag": round(done_notice["at"] - datetime.fromisoformat(done_notice["ts"]).timestamp(), 2)},
                 "saved": {k: tsaved[k] for k in ("id", "key", "name", "first", "last", "status")},
                 "id_min": TRACK_ID_MIN, "stale": LIVE_STALE_SEC,
                 "window_h": json.loads((PROJECT / "skills_system/rmf_dispatch/rmf.service.json").read_text(encoding="utf-8"))["events_db"]["window_h"],
                 "codes": sim.walker.codes(flow), "label": next([c, f] for c, f, _ in flow["label"] if f), "called": [[c, n] for c, _, n in flow["label"] if n], "plan": list(flow["plan"] or []),
                 "round_word": flow["round"]},
    "track_runs": track_runs,
    "web": {"shots": [{"title": t, "at": clock(x["at"]), "file": x["file"], "page": x["page"], "size": x["size"]} for (t, _), x in zip(web_picks, shots)],
            "runs": web_runs, "polls": tw["polls"], "poll_s": sim.TRACK_POLL, "page_poll_s": int(page_poll.group(1)) / 1000,
            "tick_s": TRACK_TICK_SEC, "choices_max": TRACK_CHOICES_MAX, "answer": tw["answer"],
            "same_as_example": shots[0]["lines"][0] == picks[4][1]["line"]},     # 第 1 張跟第 8 站拆開看的那一則（同一刻）一字不差
    "remind": remind,
    "say": say,
    "rebuild": rebuild,
}
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"[PASS] {sys.argv[1]}：{RUN}，事件 {meta['events']} 筆、流程卡 {len(step_rows)} 步、位置對了 {placed['judged']} 句、四個時間點、"
      f"追蹤進度 {tr['live']['progress']} 則（重播一樣）；網頁 {tw['polls']} 次都跟存檔一樣、截圖 {len(shots)} 張（{shot_dir}）；"
      f"提醒 {len(rsaved)} 個都說了（重播、改成取消的一樣），網頁的提醒截圖 {len(rshots)} 張（{remind_dir}），錄過的 {len(replayed)} 次重播都對；"
      f"用說的設 {len(say_runs)} 次都挑到 {sim.REMIND_AT}、網頁截圖 {len(sshots[0]['files']) + 1} 張（{say_dir}）、評測 "
      f"{'、'.join(f"{x['model']} {x['ok']}/{x['n']}" for x in ask_evals)}；"
      f"資料庫重建（{REBUILD_RUN}）說一次 {rebuild['reset_lag']}／{rebuild['web_reset_lag']} 秒，錄過的 {len(replayed_rebuild)} 次重建重播都對；"
      f"讀網頁 {speed['read_ms'][0]:.1f} 毫秒、寫一句 {speed['say_ms'][0]:.3f} 毫秒、車變了到句子對上 "
      f"{min(v[0] for v in speed['lag_s'].values()):.1f}～{max(v[1] for v in speed['lag_s'].values()):.1f} 秒")
