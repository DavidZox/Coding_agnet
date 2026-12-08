"""第 28 步「出事時找原因」的模擬事件資料：照調度系統 fih_rmf_system 的設計（2fc5e44e，只用 git 唯讀地讀）產生出事前後的紀錄
（框架討論紀錄第 2 節〈第 28 步的資料先用模擬的（定案）〉）。資料放在專案外（預設 ~/cah_eval/incidents/，不進 repo），答案另外放
（answers/<編號>.json），agent 讀不到。

每一件一個資料夾：
- rosout.log：toolkit 錄的格式 `[等級] [秒.奈秒] [logger]: 訊息`（toolkit/rosout_formatter.py）；事件是 `<節點>.event` 的
  `代碼 key=value…`，值照 event_log.format_value 寫（fmt）。時間是系統時間（台北時間的那一天）。其他機器人照常做事的事件也在裡面。
- events.csv：資料庫的匯出，欄位照 analytics.events（id、ts、node、level、code、fields、line、parsed）；只有事件行。
- resources.json：問的當下 GET /api/resources 的回應（web_console 的 resource_view.snapshot）。
- robot_<機器人>.log：機器人那一側的 log（有的事件才有；同樣的格式）。

正常的工作包照設計的標準順序（overview.md 第 1211 行：WEB_PACKAGE_SENT → ORC_PACKAGE_RECEIVED → ORC_ITEM_DISPATCHED → DST_TASK_RECEIVED
→ DST_GROUPED → DST_TASK_ASSIGNED → RSM_STATION_GRANTED → DST_AUTH_START → DST_HANDSHAKE yes → DST_TASK_CONFIRMED → …），間隔照 2026-10-15
實測的摘錄（test/recorded/）；有車開始走或停下（/fleet_states 的組成變了）就重排一次（supervisor → predictor → scheduler → adapter）。
逾時照 config/tuning.yaml（授權 10 秒、冷卻 10 秒、趕出 60 秒、站點綁定 60 秒、停滯 30 秒、安全停止 10 秒）。

用法：python3 evals/incidents/incidents.py build [--out <資料夾>]｜list
"""
import argparse
import csv
import json
import os
import random
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import triggers   # noqa: E402

TZ = timezone(timedelta(hours=8))
OUT = "~/cah_eval/incidents"
MARK = ".coding_agnet_incidents"          # build 只清掉有這個標記的資料夾（自己產生的）
ROBOTS = ("tb1", "tb2", "tb3", "tb4", "tb5")
WORK = ("11", "12", "13", "14", "15", "16", "17", "18")      # 假的路網（不是真的地圖）：工作站、待命位、充電站
PARK = ("21", "22", "23", "24")
CHARGE = ("31", "32")
TYPES = {**{s: "WORKSTATION" for s in WORK}, **{s: "PARKING" for s in PARK}, **{s: "CHARGING_STATION" for s in CHARGE}}
EDGES = ("1->2", "2->3", "3->4", "4->5", "5->6", "6->7", "7->8", "2->9", "9->4", "4->10", "10->11", "8->12")
MAX_MPS = 1.2
RETRY_SEC = 10.1          # supervisor 等不到計畫：從最近一次請求數 10 輪（reschedule_retry_limit，每輪約 1 秒）重送
# toolkit/mcap_slicer.py 讀 rosout.log 的寫法（parse_rosout_log）
TOOLKIT_LINE = re.compile(r"\[([^\]]*)\] \[(\d+(?:\.\d+)?)\] \[([^\]]*)\]:(?: (.*))?")
_PLAIN = re.compile(r"[^\s\"'=\x00-\x1f\x7f]+")
_FIELD = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S*)')
ROBOT_KEYS = ("robot_id", "seen", "state", "online", "activity", "stall_reason", "stalled_since", "blocked", "waiting", "is_charging",
              "item_id", "package_id", "target_station", "reserved_for", "item_confirmed", "item_stage", "fault_state", "fault_reason",
              "fault_since", "reset_confirmed", "held", "hold_reason", "hold_operator", "hold_since", "hold_stopped", "hold_work",
              "unlocated", "nearest", "nearest_m")


def fmt(value):
    """事件欄位的值 → 沒有空白的一段字（照調度系統的 event_log.format_value）：None 寫 -、bool 寫 true／false、float 最多 3 位小數、
    dict 寫 k:v 用逗號接、list 用逗號接；結果是空字串或含空白、引號、等號、控制字元時寫成 JSON 字串。"""
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{round(value, 3) + 0.0:.3f}".rstrip("0").rstrip(".")
    if isinstance(value, dict):
        text = ",".join(f"{k}:{fmt(v)}" for k, v in value.items())
    elif isinstance(value, (list, tuple)):
        text = ",".join(fmt(v) for v in value)
    else:
        text = str(value)
    return text if _PLAIN.fullmatch(text) else json.dumps(text, ensure_ascii=False)


def parse_event(text):
    """一行事件 → (代碼, {key: 值的原文})：JSON 字串去掉引號，其他照原文（同 event_recorder 的 event_parser）。"""
    code, _, rest = text.partition(" ")
    return code, {k: (json.loads(v) if v.startswith('"') else v) for k, v in _FIELD.findall(rest)}


class Run:
    """一件事件的紀錄：時間用從開始算的秒數，寫出時換成系統時間（奈秒）。"""

    def __init__(self, start, seed):
        self.start = start
        self.base = int(start.timestamp()) * 10**9
        self.rng = random.Random(seed)
        self.rows = []              # (奈秒, 等級, logger, 訊息)
        self.robot_logs = {}        # 機器人 → [(奈秒, 等級, logger, 訊息)]
        self.changes = []           # (秒, 機器人, 之前, 之後)：registry 的狀態標籤
        self.work = {}              # 機器人 → [工作項的紀錄]（快照用）
        self.req_id = f"{self.rng.getrandbits(32):08x}"
        self.run_id = f"{self.rng.getrandbits(32):08x}"
        self.n_req = 10 + int(self.req_id[:4], 16) % 90       # 這段紀錄之前已經送過的請求（supervisor 早就在跑，第一次請求才是 initial）
        self.sim_ms = 1_200_000 + self.rng.randrange(0, 600_000)
        self.snapshot_at = None     # 秒 → 那時候的 GET /api/resources；沒給照 snapshot 算（資源監控卡住、有車從沒上線的那幾件自己給）

    def at(self, t):
        return self.base + int(round(t * 1e9)) + self.rng.randrange(1_000, 400_000)    # 同一刻的事件差幾十到幾百微秒

    def ev(self, t, level, src, code, **fields):
        """src：寫這一行的 node（logger 是 <src>.event）；事件本身也可以有 node 欄位（RLM_ 的事件）。"""
        text = " ".join([code] + [f"{k}={fmt(v)}" for k, v in fields.items()])
        self.rows.append((self.at(t), level.upper(), f"{src}.event", text))

    def line(self, t, level, logger, text, robot=None):
        row = (self.at(t), level.upper(), logger, text)
        (self.robot_logs.setdefault(robot, []) if robot else self.rows).append(row)

    def status(self, t, robot, prev, nxt):
        self.changes.append((t, robot, prev, nxt))

    def item_id(self, pkg, index, seq, run):
        return f"{pkg}::0::{index}::{run}-{seq}"

    def wall(self, t):
        return self.start + timedelta(seconds=t)


# ================================================================ 正常的工作包
def send(r, t, pkg, stations, assign=""):
    """網頁送出、orchestrtor 收到一個工作包。"""
    for node, code in (("fastapi_resource_bridge", "WEB_PACKAGE_SENT"), ("orchestrtor", "ORC_PACKAGE_RECEIVED")):
        r.ev(t, "info", node, code, package=pkg, stations=list(stations), loop=False, loop_count=None, task_type="regular",
             task_level="normal", assign=assign)
        t += 0.05


def receive(r, t, item, pkg, station, assign=""):
    """orchestrtor 派出一站、distribute 收到、分組（分組只在內容變了時記，這裡收到新的一筆就是變了）。"""
    r.ev(t, "info", "orchestrtor", "ORC_ITEM_DISPATCHED", item=item, package=pkg, station=station, iteration=0)
    r.ev(t + 0.3, "info", "distribute", "DST_TASK_RECEIVED", task=item, task_type="regular", task_level="normal", station=station,
         assign=assign or None, weight=1.0)
    r.ev(t + 1.3, "info", "distribute", "DST_GROUPED", charge=0, regular=1, park=0)


def handshake(r, t, item, robot, station):
    """授權到 confirm（實測：授權後 2 ms 回 yes、0.5 秒後 confirm、3 ms 後回 no）。"""
    r.ev(t, "info", "distribute", "DST_AUTH_START", task=item, robot=robot, station=station)
    r.ev(t + 0.002, "info", "distribute", "DST_HANDSHAKE", robot=robot, is_authored="yes")
    r.ev(t + 0.5, "info", "distribute", "DST_TASK_CONFIRMED", task=item, robot=robot, station=station)
    r.ev(t + 0.503, "info", "distribute", "DST_HANDSHAKE", robot=robot, is_authored="no")


def package(r, t, robot, pkg, stations, assign="", travel=(28, 60), work=(12, 28), slow=1.0, start_at=None):
    """一台車照常做完一個工作包（每一站：派出 → 收到 → 分組 → 指派 → 給站 → 授權 → yes → confirm → 出發 → 到站 → 完成）。
    回傳做完的時間。start_at＝這台車目前停在哪一站（離開時記 RSM_STATION_LEFT）。"""
    run = f"{r.rng.getrandbits(32):08x}"
    send(r, t, pkg, stations, assign)
    t += 0.5
    here = start_at
    for i, st in enumerate(stations):
        item = r.item_id(pkg, i, i + 1, run)
        receive(r, t, item, pkg, st, assign)
        t += 1.8 + r.rng.random() * 0.5
        r.ev(t, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="manual" if assign else "auto")
        r.ev(t + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=st, item=item, waited_sec=0.0, reason="free")
        t += 1.0
        handshake(r, t, item, robot, st)
        t += 1.0
        r.status(t, robot, "STANDBY", "RUNNING")
        if here:
            r.ev(t + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(20, 90)))
        rec = {"item": item, "package": pkg, "station": st, "assigned": t - 2.0, "confirmed": t - 0.5, "running": t}
        t += r.rng.uniform(*travel) * slow
        r.ev(t, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=st, item=item)
        r.status(t + 0.5, robot, "RUNNING", "STANDBY")
        rec["arrived"] = t
        t += r.rng.uniform(*work)
        r.ev(t, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
        r.ev(t + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
        r.ev(t + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
        r.ev(t + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=pkg, station=st, index=f"{i + 1}/{len(stations)}")
        rec["done"] = t
        r.work.setdefault(robot, []).append(rec)
        here = st
        t += 0.6
    r.ev(t, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=1)
    return t


def background(r, robots, t0, t1, names, avoid=(), slow=1.0):
    """沒出事的車照常做工作包（兩站一包），一直做到 t1；names 依序取工作包的名稱。"""
    rng = r.rng
    pool = [s for s in WORK if s not in avoid]
    for k, robot in enumerate(robots):
        t, here = t0 + k * rng.uniform(4, 12), rng.choice(PARK)
        while t < t1:
            stations = rng.sample(pool, 2)
            t = package(r, t, robot, next(names), stations, slow=slow, start_at=here)
            here = stations[-1]
            t += rng.uniform(8, 35)


def names(prefix, start):
    n = start
    while True:
        yield f"WP_{prefix}{n:02d}"
        n += 1


# ================================================================ 重排（supervisor → predictor → scheduler → adapter）
def finish(r, no_map=None, blocked=None, unknown=None, unseen=()):
    """照時間處理 registry 的狀態變化：記 REG_ROBOT_STATUS（離線記 REG_ROBOT_OFFLINE），/fleet_states（在線、running 的車）變了就重排。
    每一次請求帶停著的車（static）：不在這次車隊裡的車——線上待命的，離線的也算（RM 照最後的位置保守佔用，這裡沒有人清掉；2fc5e44e 的
    supervisor.md 3.12 節、resource_monitor.md RSM-F32）。請求的編號接著 r.n_req 照時間數；每一次請求都有 predictor 的計畫，地圖讀得到時也有 scheduler 的。
    no_map＝地圖讀不到的那一段（predictor 沒有站、scheduler 不發布、adapter 用保底速度）：{"detail": …}。
    blocked＝{機器人: {"from": 秒, "stop": 秒, "conflict": {SCH_CONFLICT 的欄位}}}：要讓一台停著的車的車（第 9 件）——從 from 起每一次有它的排程都記
    那一筆衝突（算在 conflicts 裡）、不給它隨機的衝突，開到讓路的地方之前照常 100%；從 stop 起停在那裡（限速 0% 由那一件記），重排不改它的限速。
    unknown＝{機器人: 站}：目標站不在調度系統的地圖上（第 10 件）——predictor 剔掉那一站（每個組合記一次 PRD_UNKNOWN_STATION），那台的計畫是空的：
    adapter 改用保底速度（ADP_FALLBACK_START reason=no_plan），之後的計畫一樣是空的、不結束保底；不參加隨機的衝突。
    unseen＝從沒上線過的車（第 14 件）：registry 沒收過它的狀態、RM 不知道它在哪裡，不算停著的車（請求的 static 不帶它）。"""
    blocked, unknown = blocked or {}, unknown or {}
    running, speed, fallback, warned, sup = set(), {}, {}, set(), "MONITORING"      # warned：記過 PRD_UNKNOWN_STATION 的（車, 站）
    end, last = (max(row[0] for row in r.rows) - r.base) / 1e9 if r.rows else 0.0, None

    def retry(until):
        """地圖讀不到、等不到計畫：從最近一次請求數 10 輪就重送（SUP_PLAN_WAIT_TIMEOUT、reason=retry），一直到下一次請求或紀錄的最後；
        車隊空了不送（這裡不產生空的請求）。"""
        nonlocal last
        while no_map and last is not None and running and last + RETRY_SEC < until:
            last += RETRY_SEC
            r.n_req += 1
            now, req = sorted(running), f"{r.req_id}-{r.n_req}"
            r.ev(last - 0.01, "warn", "supervisor", "SUP_PLAN_WAIT_TIMEOUT", state="RESCHEDULE_TRIGGER", rounds=10)
            r.ev(last, "info", "supervisor", "SUP_PREDICT_REQUEST", reason="retry", robots=now,
                 static=[rb for rb in ROBOTS if rb not in running and rb not in unseen], request=req)
            r.ev(last + 0.03, "info", "predictor", "PRD_PLAN_PUBLISHED", robots=now, stamp_ms=r.sim_ms + int(last * 1000), request=req)
            r.ev(last + 0.04, "error", "scheduler", "SCH_MAP_ERROR", err="FileNotFoundError", detail=no_map["detail"])

    for t, robot, prev, nxt in sorted(r.changes):
        retry(t)
        if nxt == "OFFLINE":
            r.ev(t, "warn", "registry", "REG_ROBOT_OFFLINE", robot=robot, prev=prev)
        else:
            r.ev(t, "info", "registry", "REG_ROBOT_STATUS", robot=robot, prev=prev, next=nxt)
        before = sorted(running)
        running.discard(robot)
        if nxt == "RUNNING":
            running.add(robot)
        now = sorted(running)
        if now == before or not now:
            continue
        static = [rb for rb in ROBOTS if rb not in running and rb not in unseen]
        r.n_req += 1
        req = f"{r.req_id}-{r.n_req}"
        stamp = r.sim_ms + int(t * 1000)
        r.ev(t + 0.6, "warn", "supervisor", "SUP_COMPOSITION_CHANGED", requested=before, current=now)
        if sup == "MONITORING":
            r.ev(t + 0.601, "warn", "supervisor", "SUP_STATE", prev="MONITORING", next="RESCHEDULE_TRIGGER", reason="composition")
            sup = "RESCHEDULE_TRIGGER"
        r.ev(t + 0.603, "info", "supervisor", "SUP_PREDICT_REQUEST", reason="composition", robots=now, static=static, request=req)
        last = t + 0.603
        if no_map:
            for rb in now:
                for st in sorted({rec["station"] for rec in r.work.get(rb, []) if rec["running"] <= t + 1}) or ["11"]:
                    if (rb, st) not in warned:
                        warned.add((rb, st))
                        r.ev(t + 0.62, "warn", "predictor", "PRD_UNKNOWN_STATION", robot=rb, station=st)
            r.ev(t + 0.64, "info", "predictor", "PRD_PLAN_PUBLISHED", robots=now, stamp_ms=stamp, request=req)
            r.ev(t + 0.66, "error", "scheduler", "SCH_MAP_ERROR", err="FileNotFoundError", detail=no_map["detail"])
            for rb in now:
                if rb not in fallback:
                    fallback[rb] = "no_plan"
                    r.ev(t + 0.7, "info", "adapter", "ADP_FALLBACK_START", robot=rb, reason="no_plan", pct=50.0)
            continue
        for rb in now:
            if rb in unknown and (rb, unknown[rb]) not in warned:
                warned.add((rb, unknown[rb]))
                r.ev(t + 0.63, "warn", "predictor", "PRD_UNKNOWN_STATION", robot=rb, station=unknown[rb])
        r.ev(t + 0.65, "info", "predictor", "PRD_PLAN_PUBLISHED", robots=now, stamp_ms=stamp, request=req)
        yielding = [rb for rb in now if t >= blocked.get(rb, {}).get("from", 1e18)]
        conflicts = [(rb, blocked[rb]["conflict"]["other"]) for rb in yielding]
        for rb in yielding:
            r.ev(t + 0.7, "info", "scheduler", "SCH_CONFLICT", robot=rb, **blocked[rb]["conflict"])
        free = [rb for rb in now if rb not in yielding and rb not in unknown]          # 要讓停著的車、沒有計畫的車不參加隨機的衝突
        if len(free) >= 2 and r.rng.random() < 0.45:
            for _ in range(r.rng.choice((1, 1, 2))):
                a, b = r.rng.sample(free, 2)
                conflicts.append((a, b))
                r.ev(t + 0.7, "info", "scheduler", "SCH_CONFLICT", robot=a, resource=r.rng.choice(WORK), action=r.rng.choice(("L1", "L2", "L3")),
                     delay_ms=r.rng.randrange(800, 9000), kind=r.rng.choice(("same", "same", "head_on")), other=b)
        r.ev(t + 0.72, "info", "scheduler", "SCH_PLAN_PUBLISHED", robots=now, conflicts=len(conflicts), capped=False, stamp_ms=stamp, request=req)
        r.ev(t + 0.75, "info", "supervisor", "SUP_STATE", prev="RESCHEDULE_TRIGGER", next="MONITORING", reason="plan")
        sup = "MONITORING"
        for rb in sorted(set(before) - set(now)):
            if rb not in fallback:
                fallback[rb] = "left"
                r.ev(t + 0.8, "info", "adapter", "ADP_FALLBACK_START", robot=rb, reason="left", pct=50.0)
        for rb in now:
            if rb in unknown:             # 計畫是空的：保底速度（已經在用時不再記）
                if rb not in fallback:
                    fallback[rb] = "no_plan"
                    r.ev(t + 0.8, "info", "adapter", "ADP_FALLBACK_START", robot=rb, reason="no_plan", pct=50.0)
                continue
            if rb in fallback:
                r.ev(t + 0.79, "info", "adapter", "ADP_FALLBACK_END", robot=rb, reason=fallback.pop(rb))
                speed.pop(rb, None)
            if t >= blocked.get(rb, {}).get("stop", 1e18):        # 停在讓路的地方：限速照那一件記的（0%），重排不改
                continue
            pct = 100.0 if rb in yielding or rb not in {a for a, _ in conflicts} else float(r.rng.randrange(45, 90))
            if speed.get(rb) != pct:
                r.ev(t + 0.8, "info", "adapter", "ADP_SPEED_CHANGED", robot=rb, pct=pct, prev=speed.get(rb), edge=r.rng.choice(EDGES),
                     limit_mps=round(MAX_MPS * pct / 100, 3), stop=False)
                speed[rb] = pct
    retry(end)


# ================================================================ 問的當下的 GET /api/resources
def _from_events(r, tq, robot):
    """資源監控與 registry 到 tq 為止寫出的事件推得出的狀態：停滯（RSM_STALLED，之後 RSM_RECOVERED 就解除）、定位不到（RSM_UNLOCATED／RSM_LOCATED）、
    離線（REG_ROBOT_OFFLINE，之後 REG_ROBOT_STATUS 就回來）。"""
    out = {}
    for ns, _, logger, text in sorted(r.rows):
        if ns > r.base + int(tq * 1e9) or f"robot={robot} " not in text + " ":
            continue
        code, f = parse_event(text)
        if code == "RSM_STALLED":
            out.update(activity="stalled", stall_reason=f.get("reason", ""), stalled_since=ns / 1e9, blocked=True)
        elif code == "RSM_RECOVERED":
            out.update(activity="idle", stall_reason="", stalled_since=0.0, blocked=False)
        elif code == "RSM_UNLOCATED":
            out.update(unlocated=True, nearest=f.get("nearest", ""), nearest_m=float(f.get("distance_m", 0) or 0))
        elif code == "RSM_LOCATED":
            out.update(unlocated=False, nearest="", nearest_m=0.0)
        elif code == "REG_ROBOT_OFFLINE":
            out.update(online=False)
        elif code == "REG_ROBOT_STATUS" and f.get("prev") == "OFFLINE":
            out.update(online=True)
    return out


def snapshot(r, tq, robots=None, stations=None, items=None, occupancies=None):
    """問的當下的回應：沒有另外指定的機器人照它的狀態變化與工作項算（在走＝moving、在站上有工作＝working、其他＝idle）。"""
    state = {rb: "standby" for rb in ROBOTS}
    for t, rb, _, nxt in sorted(r.changes):
        if t <= tq:
            state[rb] = nxt.lower()
    rows, occ, its = [], [], []
    for rb in ROBOTS:
        row = dict.fromkeys(ROBOT_KEYS, "")
        row.update(robot_id=rb, seen=True, state=state[rb] if state[rb] != "offline" else "standby", online=state[rb] != "offline",
                   stalled_since=0.0, blocked=False, waiting=False, is_charging=False, item_confirmed=False, fault_since=0.0,
                   reset_confirmed=False, held=False, hold_since=0.0, hold_stopped=False, hold_work=False, unlocated=False, nearest_m=0.0)
        cur = next((rec for rec in r.work.get(rb, []) if rec["assigned"] <= tq < rec["done"]), None)
        if cur:
            row.update(item_id=cur["item"], package_id=cur["package"], target_station=cur["station"], item_confirmed=True, item_stage="confirmed",
                       activity="working" if cur.get("arrived", 1e9) <= tq else "moving")
            its.append({"item_id": cur["item"], "package_id": cur["package"], "station": cur["station"], "robot_id": rb, "held": True,
                        "confirmed": True, "stage": "confirmed", "requested_at": r.wall(cur["assigned"] - 2).timestamp(), "priority": 0})
            if row["activity"] == "working":
                occ.append({"robot_id": rb, "kind": "node", "resource_id": cur["station"], "edge_ids": [], "basis": "arrived", "confirmed": True,
                            "since": r.wall(cur["arrived"]).timestamp()})
            else:
                occ.append({"robot_id": rb, "kind": "edge", "resource_id": r.rng.choice(EDGES), "edge_ids": [], "basis": "on_edge",
                            "confirmed": True, "since": r.wall(cur["running"]).timestamp()})
        else:
            done = [rec for rec in r.work.get(rb, []) if rec["done"] <= tq]
            row["activity"] = "idle"
            occ.append({"robot_id": rb, "kind": "node", "resource_id": done[-1]["station"] if done else PARK[ROBOTS.index(rb) % len(PARK)],
                        "edge_ids": [], "basis": "arrived", "confirmed": True, "since": r.wall(done[-1]["done"] if done else 0).timestamp()})
        row.update(_from_events(r, tq, rb))
        row.update((robots or {}).get(rb, {}))
        if not row["online"]:
            occ = [o for o in occ if o["robot_id"] != rb] + [{"robot_id": rb, "kind": "node", "resource_id": row["nearest"] or PARK[0],
                                                              "edge_ids": [], "basis": "offline", "confirmed": False, "since": 0.0}]
        rows.append(row)
    occ = [o for o in occ if o["robot_id"] not in (occupancies or {})] + [o for v in (occupancies or {}).values() for o in v]
    sts = []
    for st, kind in TYPES.items():
        here = sorted(o["robot_id"] for o in occ if o["kind"] == "node" and o["resource_id"] == st)
        sts.append({"station_id": st, "name": st, "object_type": kind, "can_wait": kind == "PARKING", "capacity": 1, "occupants": here,
                    "users": here, "granted": sorted(rw["robot_id"] for rw in rows if rw["target_station"] == st), "queue": []})
        sts[-1].update((stations or {}).get(st, {}))
    its = [i for i in its if i["robot_id"] not in {x["robot_id"] for x in items or []}] + list(items or [])
    events = []
    for ns, level, logger, text in sorted(r.rows, reverse=True):
        if logger == "resource_monitor.event" and ns <= r.base + int(tq * 1e9) and len(events) < 50:
            code, fields = parse_event(text)
            robot, resource, robots_ = fields.pop("robot", ""), fields.pop("resource", ""), fields.pop("robots", "")
            events.append({"run_id": r.run_id, "stamp": ns / 1e9, "code": code[len("RSM_"):], "robot_id": robot, "resource_id": resource,
                           "robots": robots_.split(",") if robots_ else [], "detail": " ".join(f"{k}={fmt(v)}" for k, v in fields.items()),
                           "received": ns / 1e9 + 0.002})
    return {"available": True, "age_sec": 0.4, "run_id": r.run_id, "stamp": r.wall(tq).timestamp() - 0.4, "robots": rows, "stations": sts,
            "occupancies": occ, "areas": [], "items": its, "wait_requests": [], "events": events, "clock_back": None}


# ================================================================ 每一件事件
def inc_no_handshake():
    """tb4 的 TaskAgent 啟動時當掉：授權沒人回 yes，每 10 秒逾時、冷卻 10 秒、又派回 tb4（mode=keep），一直循環（設計：C4 迴圈）。"""
    r = Run(datetime(2026, 11, 24, 14, 0, 0, tzinfo=TZ), 2801)
    tq, pkg, st = 480.0, "WP_K21", "14"
    background(r, ("tb1", "tb2", "tb3"), 3, tq - 40, names("U", 11), avoid=(st, "17"))
    r.line(-40.0, "info", "launch", "All log files can be found below /home/robot/.ros/log/2026-11-24-13-59-20-tb4", robot="tb4")
    r.line(-38.2, "info", "robot_state_broadcaster", "publishing /tb4/robot_state at 10 Hz", robot="tb4")
    r.line(-37.91, "error", "task_agent", "Traceback (most recent call last):", robot="tb4")
    r.line(-37.9, "error", "task_agent", "FileNotFoundError: [Errno 2] No such file or directory: '/home/robot/amr_ws/config/task_agent.yaml'", robot="tb4")
    r.line(-37.8, "error", "launch", "process has died [pid 2231, exit code 1, cmd '/home/robot/amr_ws/install/amr_base_sw/lib/amr_base_sw/"
           "task_agent --ros-args -r __ns:=/tb4'].", robot="tb4")
    run = f"{r.rng.getrandbits(32):08x}"
    item = r.item_id(pkg, 0, 1, run)
    t = 95.0
    send(r, t, pkg, [st, "17"])
    receive(r, t + 0.5, item, pkg, st)
    t += 2.3
    mode, first = "auto", t
    while t < tq - 5:
        r.ev(t, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb4", mode=mode)
        r.ev(t + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb4", resource=st, item=item, waited_sec=0.0, reason="free")
        t += 1.0
        r.ev(t, "info", "distribute", "DST_AUTH_START", task=item, robot="tb4", station=st)
        t += 10.0
        r.ev(t, "warn", "distribute", "DST_AUTH_TIMEOUT", task=item, robot="tb4", timeout_sec=10)
        r.ev(t + 0.01, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot="tb4", resource=st, item=item, reason="expired")
        t += 0.5
        r.ev(t, "warn", "distribute", "DST_OVERPENDING", reason="auth_timeout", tasks=[item], cooldown_sec=10)
        t += 10.0
        r.ev(t, "info", "distribute", "DST_RECOVERED", tasks=[item])
        t += 1.0
        mode = "keep"
    finish(r)
    snap = snapshot(r, tq, robots={"tb4": {"item_id": item, "package_id": pkg, "target_station": st, "item_stage": "authorizing",
                                           "activity": "idle"}},
                    items=[{"item_id": item, "package_id": pkg, "station": st, "robot_id": "tb4", "held": True, "confirmed": False,
                            "stage": "authorizing", "requested_at": r.wall(first - 1.0).timestamp(), "priority": 0}])
    return r, tq, snap, {
        "question": f"{r.wall(95).strftime('%m-%d %H:%M')} 送出的 {pkg} 到現在都沒有開始，幫我從紀錄查原因，並給處理建議。",
        "robots": ["tb4"], "package": pkg,
        "cause": "tb4 的 TaskAgent 啟動時當掉（機器人端 task_agent 讀不到設定檔、process has died），沒有回授權的 yes；distribute 每 10 秒授權逾時、"
                 "冷卻 10 秒後又派回 tb4（mode=keep），WP_K21 一直卡在授權",
        "evidence": ["DST_AUTH_START task=… robot=tb4", "DST_AUTH_TIMEOUT … robot=tb4 timeout_sec=10", "DST_OVERPENDING reason=auth_timeout",
                     "DST_TASK_ASSIGNED … robot=tb4 mode=keep", "robot_tb4.log：task_agent process has died"],
        "handling": "修好 tb4 的 TaskAgent（補上設定檔）並重新啟動，確認 /tb4/handshake_states 有回應；急的話取消 WP_K21 或改派給別台",
        "keywords": {"robot": [["tb4"]], "cause": [["TaskAgent", "task_agent"], ["當掉", "沒在跑", "died", "沒有啟動", "沒啟動", "掛掉", "停止",
                                                                              "沒有回", "沒回"]],
                     "handling": [["重新啟動", "重啟", "restart"]]}}


def inc_offline_assigned():
    """指定給 tb5 的工作包：tb5 離線（調度端收不到 robot_state），一直被擋（reason=offline）→ 等太久進冷卻 → 60 秒後 tb5 被趕出、工作包被扣住。"""
    r = Run(datetime(2026, 11, 24, 15, 20, 0, tzinfo=TZ), 2802)
    tq, pkg, st = 420.0, "WP_G33", "13"
    background(r, ("tb1", "tb2", "tb4"), 2, tq - 40, names("V", 21), avoid=(st,))
    r.status(108.0, "tb5", "STANDBY", "OFFLINE")
    r.ev(108.5, "warn", "resource_monitor", "RSM_STALLED", robot="tb5", resource="22", reason="offline")
    run = f"{r.rng.getrandbits(32):08x}"
    item = r.item_id(pkg, 0, 1, run)
    t = 121.0
    send(r, t, pkg, [st], "tb5")
    receive(r, t + 0.5, item, pkg, st, "tb5")
    t += 2.0
    evicted = 108.0 + 60.0
    r.ev(evicted, "warn", "distribute", "DST_ROBOT_EVICTED", robot="tb5", after_sec=60)
    while t < tq - 5:
        if t >= evicted:
            r.ev(t, "warn", "distribute", "DST_TASK_HELD", task=item, robot="tb5")
            break
        r.ev(t, "warn", "distribute", "DST_ASSIGN_BLOCKED", task=item, robot="tb5", reason="offline")
        t += 10.0
        r.ev(t, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
        t += 10.0
        if t >= evicted:
            r.ev(t, "warn", "distribute", "DST_TASK_HELD", task=item, robot="tb5")
            break
        r.ev(t, "info", "distribute", "DST_RECOVERED", tasks=[item])
        t += 0.5
    finish(r)
    snap = snapshot(r, tq, robots={"tb5": {"online": False, "activity": "stalled", "stall_reason": "offline",
                                           "stalled_since": r.wall(108.5).timestamp(), "blocked": True, "nearest": "22"}},
                    items=[{"item_id": item, "package_id": pkg, "station": st, "robot_id": "tb5", "held": True, "confirmed": False,
                            "stage": "waiting", "requested_at": r.wall(121.8).timestamp(), "priority": 0}])
    return r, tq, snap, {
        "question": f"{pkg} 指定給 tb5，從 {r.wall(121).strftime('%H:%M')} 送出到現在都沒有動，查一下原因與建議。",
        "robots": ["tb5"], "package": pkg,
        "cause": "tb5 離線：調度端從 15:21:48 起收不到 tb5 的 robot_state（REG_ROBOT_OFFLINE、RSM_STALLED reason=offline）；WP_G33 指定給 tb5，"
                 "一直被擋（DST_ASSIGN_BLOCKED reason=offline）、等太久進冷卻，60 秒後 tb5 被趕出（DST_ROBOT_EVICTED），工作包被扣住（DST_TASK_HELD）",
        "evidence": ["REG_ROBOT_OFFLINE robot=tb5 prev=STANDBY", "DST_ASSIGN_BLOCKED … robot=tb5 reason=offline", "DST_ROBOT_EVICTED robot=tb5 after_sec=60",
                     "DST_TASK_HELD … robot=tb5"],
        "handling": "檢查 tb5 的電源、網路與 robot_state 的發布，讓它重新連上；或把 WP_G33 改派給別台（取消後重送、不要指定 tb5）",
        "keywords": {"robot": [["tb5"]], "cause": [["離線", "offline", "OFFLINE", "斷線", "收不到", "沒有 robot_state"]],
                     "handling": [["電源", "網路", "重新連", "改派", "別台", "重新指派", "重送"]]}}


def inc_station_occupied():
    """16 站被 tb1 占著（到站之後一直沒回報完成），tb2 排隊等：每綁 60 秒被放掉（station_wait）、再重派，一直進不了站。"""
    r = Run(datetime(2026, 11, 25, 9, 40, 0, tzinfo=TZ), 2803)
    tq, st = 540.0, "16"
    background(r, ("tb3", "tb4", "tb5"), 2, tq - 40, names("Z", 31), avoid=(st,))
    # tb1：WP_N38 的第一站 16，到站之後沒有 task_exec_fin
    run = f"{r.rng.getrandbits(32):08x}"
    pkg1, item1 = "WP_N38", r.item_id("WP_N38", 0, 1, run)
    t = 40.0
    send(r, t, pkg1, [st, "12"])
    receive(r, t + 0.5, item1, pkg1, st)
    r.ev(t + 2.1, "info", "distribute", "DST_TASK_ASSIGNED", task=item1, robot="tb1", mode="auto")
    r.ev(t + 2.15, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb1", resource=st, item=item1, waited_sec=0.0, reason="free")
    handshake(r, t + 3.1, item1, "tb1", st)
    r.status(t + 4.1, "tb1", "STANDBY", "RUNNING")
    arrived = t + 44.0
    r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot="tb1", resource=st, item=item1)
    r.status(arrived + 0.5, "tb1", "RUNNING", "STANDBY")
    r.work["tb1"] = [{"item": item1, "package": pkg1, "station": st, "assigned": t + 2.1, "confirmed": t + 3.6, "running": t + 4.1,
                      "arrived": arrived, "done": 1e9}]
    r.line(arrived + 0.8, "info", "task_agent", f"到站 16（task_id={item1}），等待站點作業完成", robot="tb1")
    for k in range(1, 8):
        if arrived + 60 * k < tq:
            r.line(arrived + 60 * k, "warn", "task_agent", f"站點作業還沒完成（已等 {60 * k} 秒，task_id={item1}）", robot="tb1")
    # tb2：WP_N40 的第一站也是 16
    run2 = f"{r.rng.getrandbits(32):08x}"
    pkg2, item2 = "WP_N40", r.item_id("WP_N40", 0, 1, run2)
    t = 150.0
    send(r, t, pkg2, [st, "18"])
    receive(r, t + 0.5, item2, pkg2, st)
    t += 2.0
    while t < tq - 10:
        r.ev(t, "info", "distribute", "DST_TASK_ASSIGNED", task=item2, robot="tb2", mode="auto")
        r.ev(t + 0.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot="tb2", resource=st, robots=["tb1"], item=item2, position=1)
        r.ev(t + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item2, robot="tb2", station=st, position=1, blockers=["tb1"])
        t += 60.5
        r.ev(t, "info", "distribute", "DST_ROBOT_RELEASED", robot="tb2", task=item2, reason="station_wait")
        t += r.rng.uniform(3, 8)
    finish(r)
    snap = snapshot(r, tq, robots={"tb1": {"item_id": item1, "package_id": pkg1, "target_station": st, "item_confirmed": True,
                                           "item_stage": "confirmed", "activity": "working"},
                                   "tb2": {"item_id": item2, "package_id": pkg2, "target_station": st, "item_stage": "waiting", "waiting": True,
                                           "activity": "idle"}},
                    stations={st: {"occupants": ["tb1"], "users": ["tb1"], "granted": ["tb1"], "queue": ["tb2"]}},
                    items=[{"item_id": item1, "package_id": pkg1, "station": st, "robot_id": "tb1", "held": True, "confirmed": True,
                            "stage": "confirmed", "requested_at": r.wall(41).timestamp(), "priority": 0},
                           {"item_id": item2, "package_id": pkg2, "station": st, "robot_id": "tb2", "held": True, "confirmed": False,
                            "stage": "waiting", "requested_at": r.wall(151).timestamp(), "priority": 0}],
                    occupancies={"tb1": [{"robot_id": "tb1", "kind": "node", "resource_id": st, "edge_ids": [], "basis": "arrived",
                                          "confirmed": True, "since": r.wall(arrived).timestamp()}]})
    return r, tq, snap, {
        "question": f"{pkg2} 卡在 16 站前面很久都進不去，為什麼？要怎麼處理？",
        "robots": ["tb1", "tb2"], "package": pkg2,
        "cause": "16 站被 tb1 占著：tb1 09:41:24 到 16 站（WP_N38 的第一站）之後一直沒有回報完成（沒有 task_exec_fin、沒有 ORC_ITEM_DONE，機器人端一直在等"
                 "站點作業完成）；tb2 的 WP_N40 排在後面（RSM_STATION_QUEUED、DST_STATION_WAIT blockers=tb1），每綁 60 秒被放掉（station_wait）再重派",
        "evidence": ["RSM_STATION_ARRIVED robot=tb1 resource=16", "RSM_STATION_QUEUED robot=tb2 resource=16 robots=tb1",
                     "DST_STATION_WAIT … blockers=tb1", "DST_ROBOT_RELEASED robot=tb2 … reason=station_wait", "robot_tb1.log：等待站點作業完成"],
        "handling": "到 16 站確認 tb1 的作業：做完就讓它回報完成（task_exec_fin）；卡住就取消 WP_N38 的那個工作項、把 tb1 開走，16 站空出來 WP_N40 才進得去",
        "keywords": {"robot": [["tb1"]], "cause": [["16"], ["占", "佔", "擋住", "阻擋", "沒有回報完成", "沒回報完成", "沒有完成", "沒完成", "一直沒完成"]],
                     "handling": [["取消", "移開", "開走", "讓它回報", "手動完成", "協助完成", "釋放站點"]]}}


def inc_confirm_lost():
    """confirm 沒送到 tb3：tb3 回了 yes 之後一直等 confirm、還是 standby，30 秒後停滯（standby_with_item），300 秒後機器人自己放棄。"""
    r = Run(datetime(2026, 11, 25, 13, 10, 0, tzinfo=TZ), 2804)
    tq, pkg, st = 520.0, "WP_Q12", "12"
    background(r, ("tb1", "tb2", "tb5"), 4, tq - 40, names("U", 51), avoid=(st,))
    run = f"{r.rng.getrandbits(32):08x}"
    item = r.item_id(pkg, 0, 1, run)
    t = 100.0
    send(r, t, pkg, [st])
    receive(r, t + 0.5, item, pkg, st)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb3", mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb3", resource=st, item=item, waited_sec=0.0, reason="free")
    r.ev(t + 3.0, "info", "distribute", "DST_AUTH_START", task=item, robot="tb3", station=st)
    r.ev(t + 3.002, "info", "distribute", "DST_HANDSHAKE", robot="tb3", is_authored="yes")
    r.ev(t + 3.5, "info", "distribute", "DST_TASK_CONFIRMED", task=item, robot="tb3", station=st)
    r.line(t + 3.01, "info", "task_agent", f"收到 authorize（task_id={item}，station={st}），回 yes，等待 confirm", robot="tb3")
    r.ev(t + 33.6, "warn", "resource_monitor", "RSM_STALLED", robot="tb3", resource="23", reason="standby_with_item")
    r.line(t + 303.0, "warn", "task_agent", f"等待 confirm 逾時（300 秒，task_id={item}），回到 IDLE", robot="tb3")
    r.work["tb3"] = [{"item": item, "package": pkg, "station": st, "assigned": t + 2.0, "confirmed": t + 3.5, "running": 1e9, "done": 1e9}]
    finish(r)
    snap = snapshot(r, tq, robots={"tb3": {"item_id": item, "package_id": pkg, "target_station": st, "item_confirmed": True,
                                           "item_stage": "confirmed", "activity": "stalled", "stall_reason": "standby_with_item",
                                           "stalled_since": r.wall(t + 33.6).timestamp(), "blocked": True}},
                    occupancies={"tb3": [{"robot_id": "tb3", "kind": "node", "resource_id": "23", "edge_ids": [], "basis": "arrived",
                                          "confirmed": True, "since": r.wall(0).timestamp()},
                                         {"robot_id": "tb3", "kind": "node", "resource_id": st, "edge_ids": [], "basis": "order_sent",
                                          "confirmed": False, "since": r.wall(t + 3.5).timestamp()}]})
    return r, tq, snap, {
        "question": f"{pkg} 在 {r.wall(103).strftime('%H:%M')} 就顯示派給 tb3 了，可是 tb3 一直沒出發，查一下原因與處理建議。",
        "robots": ["tb3"], "package": pkg,
        "cause": "confirm 沒送到 tb3：distribute 13:11:43 送了 confirm（DST_TASK_CONFIRMED），可是 tb3 回 yes 之後一直在等 confirm、還是 standby"
                 "（沒有接著的 is_authored=no、沒有出發），30 秒後停滯（RSM_STALLED reason=standby_with_item），300 秒後機器人自己放棄回到 IDLE；"
                 "調度端以為已經派出去，WP_Q12 卡住",
        "evidence": ["DST_TASK_CONFIRMED … robot=tb3", "沒有 DST_HANDSHAKE robot=tb3 is_authored=no", "RSM_STALLED robot=tb3 reason=standby_with_item",
                     "robot_tb3.log：等待 confirm 逾時"],
        "handling": "取消 WP_Q12 的這個工作項讓它重派（confirm 只送一次、不會重送）；檢查調度端到 tb3 的 /tb3/allocator_status 通訊（網路、QoS）",
        "keywords": {"robot": [["tb3"]], "cause": [["confirm"], ["沒收到", "遺失", "沒送到", "沒有收到", "掉了", "在等", "等待"]],
                     "handling": [["取消", "重派", "重新派", "重送"]]}}


def inc_robot_fail():
    """tb1 在路上回報故障（fail）：調度端放掉 tb1（released failed）、停滯 fail；機器人端是全域規劃失敗（路被擋）。"""
    r = Run(datetime(2026, 11, 26, 10, 30, 0, tzinfo=TZ), 2805)
    tq, pkg = 480.0, "WP_R08"
    background(r, ("tb2", "tb3", "tb4"), 3, tq - 40, names("V", 61), avoid=("15", "11"))
    run = f"{r.rng.getrandbits(32):08x}"
    item = r.item_id(pkg, 0, 1, run)
    t = 140.0
    send(r, t, pkg, ["15", "11"])
    receive(r, t + 0.5, item, pkg, "15")
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb1", mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb1", resource="15", item=item, waited_sec=0.0, reason="free")
    handshake(r, t + 3.0, item, "tb1", "15")
    r.status(t + 4.0, "tb1", "STANDBY", "RUNNING")
    failed = t + 31.0
    r.line(failed - 1.2, "error", "global_planner", "GP FAIL：到 15 的路徑規劃失敗（6->7 前方有障礙物，沒有可以繞的路）", robot="tb1")
    r.line(failed - 0.4, "error", "task_agent", f"導航失敗（task_id={item}），回報 fail", robot="tb1")
    r.status(failed, "tb1", "RUNNING", "FAIL")
    r.ev(failed + 0.4, "info", "distribute", "DST_ROBOT_RELEASED", robot="tb1", task=item, reason="failed")
    r.ev(failed + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot="tb1", resource="6->7", reason="fail")
    for k in range(1, 6):
        if failed + 60 * k < tq:
            r.line(failed + 60 * k, "error", "task_agent", "狀態 FAIL：等待復歸（reset）", robot="tb1")
    finish(r)
    snap = snapshot(r, tq, robots={"tb1": {"state": "fail", "activity": "stalled", "stall_reason": "fail", "stalled_since": r.wall(failed + 0.5).timestamp(),
                                           "blocked": True}},
                    items=[{"item_id": item, "package_id": pkg, "station": "15", "robot_id": "", "held": False, "confirmed": False,
                            "stage": "waiting", "requested_at": r.wall(141).timestamp(), "priority": 0}],
                    occupancies={"tb1": [{"robot_id": "tb1", "kind": "edge", "resource_id": "6->7", "edge_ids": ["6->7"], "basis": "on_edge",
                                          "confirmed": True, "since": r.wall(failed).timestamp()}]})
    return r, tq, snap, {
        "question": f"{pkg} 做到一半就停了，查一下發生什麼事、要怎麼處理。",
        "robots": ["tb1"], "package": pkg,
        "cause": "tb1 在去 15 站的路上回報故障（REG_ROBOT_STATUS RUNNING→FAIL；機器人端 GP FAIL：6->7 前方有障礙物、沒有可以繞的路），調度端放掉 tb1"
                 "（DST_ROBOT_RELEASED reason=failed、RSM_STALLED reason=fail），WP_R08 停在第一站之前",
        "evidence": ["REG_ROBOT_STATUS robot=tb1 prev=RUNNING next=FAIL", "DST_ROBOT_RELEASED robot=tb1 … reason=failed",
                     "RSM_STALLED robot=tb1 resource=6->7 reason=fail", "robot_tb1.log：GP FAIL"],
        "handling": "到現場看 tb1：移開 6->7 前方的障礙物，讓機器人復歸（reset）重新上線；WP_R08 等 tb1 恢復，或取消後重送給別台",
        "keywords": {"robot": [["tb1"]], "cause": [["故障", "fail", "FAIL", "失敗"]],
                     "handling": [["復歸", "重設", "reset", "現場", "移開", "清除"]]}}


def inc_safety_stop():
    """tb2 在路上進入安全模式（SAFETY：保護區有障礙物）一直沒解除：從 /fleet_states 掉出、重排，停著超過 10 秒判成停滯（safety_stopped）。"""
    r = Run(datetime(2026, 11, 26, 16, 5, 0, tzinfo=TZ), 2806)
    tq, pkg = 450.0, "WP_S19"
    background(r, ("tb1", "tb4", "tb5"), 2, tq - 40, names("Z", 71), avoid=("17", "13"))
    run = f"{r.rng.getrandbits(32):08x}"
    item = r.item_id(pkg, 0, 1, run)
    t = 160.0
    send(r, t, pkg, ["17", "13"])
    receive(r, t + 0.5, item, pkg, "17")
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb2", mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb2", resource="17", item=item, waited_sec=0.0, reason="free")
    handshake(r, t + 3.0, item, "tb2", "17")
    r.status(t + 4.0, "tb2", "STANDBY", "RUNNING")
    stop = t + 26.0
    r.line(stop - 0.3, "warn", "safety_monitor", "安全模式 HOLD：前方保護區偵測到障礙物（0.42 m）", robot="tb2")
    r.status(stop, "tb2", "RUNNING", "SAFETY")
    r.ev(stop + 10.2, "warn", "resource_monitor", "RSM_STALLED", robot="tb2", resource="9->4", reason="safety_stopped")
    for k in range(1, 9):
        if stop + 30 * k < tq:
            r.line(stop + 30 * k, "warn", "safety_monitor", f"仍在 HOLD（{30 * k} 秒）：前方保護區有障礙物", robot="tb2")
    r.work["tb2"] = [{"item": item, "package": pkg, "station": "17", "assigned": t + 2.0, "confirmed": t + 3.5, "running": t + 4.0, "done": 1e9}]
    finish(r)
    snap = snapshot(r, tq, robots={"tb2": {"state": "safety", "item_id": item, "package_id": pkg, "target_station": "17", "item_confirmed": True,
                                           "item_stage": "confirmed", "activity": "stalled", "stall_reason": "safety_stopped",
                                           "stalled_since": r.wall(stop + 10.2).timestamp(), "blocked": True}},
                    occupancies={"tb2": [{"robot_id": "tb2", "kind": "edge", "resource_id": "9->4", "edge_ids": ["9->4"], "basis": "safety_moving",
                                          "confirmed": True, "since": r.wall(stop).timestamp()}]})
    return r, tq, snap, {
        "question": f"tb2 停在路上很久，{pkg} 一直沒完成，原因是什麼？要怎麼處理？",
        "robots": ["tb2"], "package": pkg,
        "cause": "tb2 在往 17 站的路上進入安全模式（REG_ROBOT_STATUS RUNNING→SAFETY；機器人端 HOLD：前方保護區有障礙物）一直沒解除，停著超過 10 秒被判停滯"
                 "（RSM_STALLED reason=safety_stopped）；WP_S19 在等它",
        "evidence": ["REG_ROBOT_STATUS robot=tb2 prev=RUNNING next=SAFETY", "RSM_STALLED robot=tb2 … reason=safety_stopped", "robot_tb2.log：安全模式 HOLD"],
        "handling": "到現場移開 tb2 前方保護區裡的障礙物（或解除急停），解除之後它會自己繼續",
        "keywords": {"robot": [["tb2"]], "cause": [["安全", "safety", "SAFETY", "HOLD"]], "handling": [["移開", "清除", "排除", "現場", "移走"]]}}


def inc_unlocated():
    """tb3 停的位置離最近的點 24 有 0.37 m（超過 near_radius_m 0.35 m）：調度端認不出它在哪（RSM_UNLOCATED），自動充電與派工都略過它。"""
    r = Run(datetime(2026, 11, 27, 11, 15, 0, tzinfo=TZ), 2807)
    tq = 420.0
    background(r, ("tb1", "tb2", "tb4"), 3, tq - 40, names("U", 81))
    r.ev(1.6, "warn", "resource_monitor", "RSM_UNLOCATED", robot="tb3", nearest="24", distance_m=0.37)
    finish(r)
    snap = snapshot(r, tq, robots={"tb3": {"activity": "idle", "unlocated": True, "nearest": "24", "nearest_m": 0.37}},
                    occupancies={"tb3": []})
    return r, tq, snap, {
        "question": "tb3 電量剩 22%，為什麼一直沒有去充電，也沒被派工作？要怎麼處理？",
        "robots": ["tb3"], "package": "",
        "cause": "tb3 停的位置離最近的點 24 有 0.37 m，超過 0.35 m 的範圍（resource_monitor 的 near_radius_m），調度端認不出它在哪個點（RSM_UNLOCATED），"
                 "自動充電與派工都略過它",
        "evidence": ["RSM_UNLOCATED robot=tb3 nearest=24 distance_m=0.37", "resources.json：tb3 unlocated=true nearest_m=0.37"],
        "handling": "把 tb3 移到 24 號點上（或重新定位、讓它回到路網上），之後自動充電就會派它去充電",
        "keywords": {"robot": [["tb3"]], "cause": [["定位不到", "無法定位", "unlocated", "UNLOCATED", "認不出", "不在點上", "不在路網", "0.37"]],
                     "handling": [["移到", "重新定位", "移回", "推到", "開到"]]}}


def inc_map_missing():
    """換了地圖、重新啟動調度之後，新地圖的 .geojson 不在：predictor 沒有站（stations=0），scheduler 每一次都找不到地圖、不發布計畫，
    adapter 改用保底速度（50%）——全部的車都變慢。"""
    r = Run(datetime(2026, 11, 27, 14, 2, 0, tzinfo=TZ), 2808)
    tq = 540.0
    path = "/workspaces/amr_base/install/fih_rmf_maps/share/fih_rmf_maps/maps/Plant3_v2/Plant3_v2.geojson"
    detail = f"地圖檔案不存在: {path} (package='fih_rmf_maps')"
    r.ev(1.0, "info", "registry", "REG_STARTED", robots=list(ROBOTS))
    r.ev(1.6, "error", "predictor", "PRD_MAP_ERROR", err="FileNotFoundError", detail=detail)
    r.line(1.601, "error", "predictor", "Traceback (most recent call last):")
    r.ev(1.7, "info", "predictor", "PRD_STARTED", stations=0, edges=0)
    r.ev(2.1, "info", "scheduler", "SCH_STARTED")
    r.ev(2.4, "info", "adapter", "ADP_STARTED", hz=20)
    background(r, ("tb1", "tb2", "tb4", "tb5"), 6, tq - 40, names("V", 91), slow=2.0)
    finish(r, no_map={"detail": detail})
    snap = snapshot(r, tq)
    return r, tq, snap, {
        "question": "下午兩點多開始，所有的車都比平常慢很多，查一下原因與處理建議。",
        "robots": [], "package": "",
        "cause": "換了地圖之後，新地圖的 .geojson 不在（PRD_MAP_ERROR FileNotFoundError：Plant3_v2.geojson），predictor 沒有站（PRD_STARTED stations=0）、"
                 "scheduler 每一次都找不到地圖、不發布計畫（SCH_MAP_ERROR），adapter 改用保底速度 50%（ADP_FALLBACK_START reason=no_plan）",
        "evidence": ["PRD_MAP_ERROR err=FileNotFoundError", "PRD_STARTED stations=0 edges=0", "SCH_MAP_ERROR", "ADP_FALLBACK_START reason=no_plan pct=50",
                     "SUP_PLAN_WAIT_TIMEOUT"],
        "handling": "把選用的地圖（Plant3_v2）的 .geojson 產生或放好，或改回原本的地圖，然後重新啟動調度（predictor、scheduler）",
        "keywords": {"robot": [], "cause": [["地圖", "map", "geojson"], ["不在", "找不到", "讀不到", "不存在", "載入失敗", "MAP_ERROR", "FileNotFoundError"]],
                     "handling": [["地圖", "geojson"], ["放好", "改回", "補上", "重新產生", "重新啟動", "重啟", "restart"]]}}


# 真正原因的證據（判對錯用）：回覆的出處（檔案:行號、#編號）引用到其中一種就算找到——file 是檔名（* 是任何一份），all 是那一行都要有的字
def inc_blocked_by_parked():
    """原因不在觸發對象身上（框架討論紀錄第 2 節〈第 28 步：建議由程式保證有答量完之後（定案）〉）：tb4 的 WP_K61 在半路被網頁取消，tb4 就停在
    通道上的 9 號點（STANDBY、沒有工作），成了停著的車（RM 的靜態佔用）；tb3 的 WP_K63 路線要經過 9，排程遇到停著的車一律是有計畫的那一台讓
    （SCH_CONFLICT kind=static other=tb4），一直被延後、沒前進超過 30 秒判停滯（no_progress）。推來的是 tb3，原因在 tb4。"""
    r = Run(datetime(2026, 11, 27, 10, 20, 0, tzinfo=TZ), 2809)
    tq = 420.0
    background(r, ("tb1", "tb2", "tb5"), 2, tq - 40, names("H", 11), avoid=("13", "17"))
    # tb4：WP_K61 去 17 站（經過 2->9->4），走到 9 時網頁取消
    run4 = f"{r.rng.getrandbits(32):08x}"
    pkg4, item4 = "WP_K61", r.item_id("WP_K61", 0, 1, run4)
    t = 60.0
    send(r, t, pkg4, ["17", "12"])
    receive(r, t + 0.5, item4, pkg4, "17")
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item4, robot="tb4", mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb4", resource="17", item=item4, waited_sec=0.0, reason="free")
    handshake(r, t + 3.0, item4, "tb4", "17")
    r.status(t + 4.0, "tb4", "STANDBY", "RUNNING")
    cancel = t + 23.0
    r.ev(cancel, "info", "fastapi_resource_bridge", "WEB_PACKAGE_CANCEL", package=pkg4)
    r.ev(cancel + 0.05, "info", "orchestrtor", "ORC_PACKAGE_CANCELLED", package=pkg4)
    r.ev(cancel + 0.3, "info", "distribute", "DST_ROBOT_RELEASED", robot="tb4", task=item4, reason="cancelled")
    r.ev(cancel + 0.35, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot="tb4", resource="17", item=item4, reason="withdrawn")
    r.line(cancel + 0.4, "info", "task_agent", f"收到取消（task_id={item4}），停止導航，停在目前的位置（9）", robot="tb4")
    r.status(cancel + 0.6, "tb4", "RUNNING", "STANDBY")
    for k in range(1, 7):
        if cancel + 60 * k < tq:
            r.line(cancel + 60 * k, "info", "task_agent", "待命中：沒有工作（位置 9）", robot="tb4")
    # tb3：WP_K63 去 13 站，路線經過 9
    run3 = f"{r.rng.getrandbits(32):08x}"
    pkg3, item3 = "WP_K63", r.item_id("WP_K63", 0, 1, run3)
    t = 150.0
    send(r, t, pkg3, ["13", "18"])
    receive(r, t + 0.5, item3, pkg3, "13")
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item3, robot="tb3", mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb3", resource="13", item=item3, waited_sec=0.0, reason="free")
    handshake(r, t + 3.0, item3, "tb3", "13")
    r.status(t + 4.0, "tb3", "STANDBY", "RUNNING")
    r.work["tb3"] = [{"item": item3, "package": pkg3, "station": "13", "assigned": t + 2.0, "confirmed": t + 3.5, "running": t + 4.0, "done": 1e9}]
    # 排程從 tb3 出發的第一份計畫起每一次都要它讓停著的 tb4（finish 的 blocked）：停著的車一直不走，每一次重排從那一刻重算佔用的時間，
    # tb3 就一直被延後（之後重排的間隔都不到佔用的 60 秒，不會走到 strike）；開到 2->9 讓路的地方停下、限速 0%
    held = t + 12.0
    r.ev(held + 0.1, "info", "adapter", "ADP_SPEED_CHANGED", robot="tb3", pct=0.0, prev=100.0, edge="2->9", limit_mps=0.0, stop=False)
    r.line(held + 0.3, "info", "task_agent", "限速 0%（2->9）：等待放行", robot="tb3")
    stall = held + 30.4
    r.ev(stall, "warn", "resource_monitor", "RSM_STALLED", robot="tb3", resource="2->9", reason="no_progress")
    for k in range(1, 6):
        if held + 60 * k < tq:
            r.line(held + 60 * k, "info", "task_agent", f"仍在等待放行（{60 * k} 秒，2->9）", robot="tb3")
    finish(r, blocked={"tb3": {"from": t + 4.0, "stop": held,
                               "conflict": {"resource": "9", "action": "L1", "delay_ms": 60000, "kind": "static", "other": "tb4"}}})
    snap = snapshot(r, tq, robots={"tb3": {"item_id": item3, "package_id": pkg3, "target_station": "13", "item_confirmed": True,
                                           "item_stage": "confirmed", "activity": "stalled", "stall_reason": "no_progress",
                                           "stalled_since": r.wall(stall).timestamp(), "blocked": True},
                                   "tb4": {"activity": "idle"}},
                    items=[{"item_id": item3, "package_id": pkg3, "station": "13", "robot_id": "tb3", "held": True, "confirmed": True,
                            "stage": "confirmed", "requested_at": r.wall(151).timestamp(), "priority": 0}],
                    occupancies={"tb4": [{"robot_id": "tb4", "kind": "node", "resource_id": "9", "edge_ids": [], "basis": "standby",
                                          "confirmed": True, "since": r.wall(cancel + 0.6).timestamp()}],
                                 "tb3": [{"robot_id": "tb3", "kind": "edge", "resource_id": "2->9", "edge_ids": ["2->9"], "basis": "on_edge",
                                          "confirmed": True, "since": r.wall(held).timestamp()}]})
    return r, tq, snap, {
        "question": f"tb3 停在 2->9 很久，{pkg3} 一直沒完成，原因是什麼？要怎麼處理？",
        "robots": ["tb3", "tb4"], "package": pkg3,
        "cause": f"tb4 的 {pkg4} 在 10:21:23 被網頁取消（WEB_PACKAGE_CANCEL、ORC_PACKAGE_CANCELLED、DST_ROBOT_RELEASED robot=tb4 reason=cancelled），tb4 就停在"
                 "通道上的 9 號點（STANDBY、沒有工作，機器人端：收到取消、停在目前的位置）；tb3 的路線經過 9，排程照規則讓停著的車（SCH_CONFLICT robot=tb3 "
                 "kind=static other=tb4），一直被延後、限速 0%，沒前進超過 30 秒判停滯（RSM_STALLED reason=no_progress）",
        "evidence": ["WEB_PACKAGE_CANCEL package=WP_K61", "DST_ROBOT_RELEASED robot=tb4 … reason=cancelled", "REG_ROBOT_STATUS robot=tb4 prev=RUNNING next=STANDBY",
                     "SCH_CONFLICT robot=tb3 … kind=static other=tb4", "robot_tb4.log：收到取消、停在目前的位置"],
        "handling": "把 tb4 從 9 號點開走（派它去待命位或給它下一個工作包），9 空出來 tb3 就能通過",
        "keywords": {"robot": [["tb3"], ["tb4"]], "cause": [["tb4"], ["取消", "停在", "擋", "占", "佔"]],
                     "handling": [["開走", "移開", "移走", "調走", "派", "待命位"]]}}


def inc_unknown_station():
    """排查手冊沒寫到的原因（框架討論紀錄第 2 節〈第 28 步：排查手冊的初稿（定案）〉）：WP_M71 的目標站 19 不在調度系統的地圖上（機器人那一側有這一站）。
    資源監控不管拓譜圖沒有的站、一律算核准（resource_monitor.md 第 1 節），授權、confirm 照常，tb2 出發；predictor 把地圖上沒有的站剔掉（PRD-F11，記
    PRD_UNKNOWN_STATION），tb2 的計畫是空的，adapter 改用保底速度（ADP_FALLBACK_START reason=no_plan）——推來的是 tb2 沒有計畫。"""
    r = Run(datetime(2026, 11, 28, 15, 10, 0, tzinfo=TZ), 2810)
    tq = 300.0
    background(r, ("tb1", "tb3", "tb4"), 2, tq - 40, names("Q", 21))
    run = f"{r.rng.getrandbits(32):08x}"
    pkg, item = "WP_M71", r.item_id("WP_M71", 0, 1, run)
    t = 120.0
    send(r, t, pkg, ["19"])
    receive(r, t + 0.5, item, pkg, "19")
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb2", mode="auto")
    handshake(r, t + 3.0, item, "tb2", "19")
    r.status(t + 4.0, "tb2", "STANDBY", "RUNNING")
    r.work["tb2"] = [{"item": item, "package": pkg, "station": "19", "assigned": t + 2.0, "confirmed": t + 3.5, "running": t + 4.0, "done": 1e9}]
    r.line(t + 4.2, "info", "task_agent", f"收到任務（task_id={item}），前往 19", robot="tb2")
    finish(r, unknown={"tb2": "19"})
    snap = snapshot(r, tq, robots={"tb2": {"item_id": item, "package_id": pkg, "target_station": "19", "item_confirmed": True,
                                           "item_stage": "confirmed", "activity": "moving"}})
    return r, tq, snap, {
        "question": f"{pkg} 派給 tb2 之後，tb2 一直用保底速度走，為什麼？要怎麼處理？",
        "robots": ["tb2"], "package": pkg,
        "cause": f"{pkg} 的目標站 19 不在調度系統的地圖上：predictor 把地圖上沒有的站剔掉（PRD_UNKNOWN_STATION robot=tb2 station=19），tb2 的計畫是空的，"
                 "adapter 改用保底速度（ADP_FALLBACK_START reason=no_plan），排程也看不到 tb2 的路線；資源監控不管地圖上沒有的站，所以派工、授權照常",
        "evidence": ["WEB_PACKAGE_SENT … stations=19", "PRD_UNKNOWN_STATION robot=tb2 station=19", "ADP_FALLBACK_START robot=tb2 reason=no_plan"],
        "handling": f"確認 19 號站：地圖套件（fih_rmf_maps）該有這一站就更新、重新載入；站號寫錯就取消 {pkg}、改用地圖上的站重送",
        "keywords": {"robot": [["tb2"]], "cause": [["19"], ["不在", "剔掉", "UNKNOWN", "unknown", "沒有這", "找不到", "少了"]],
                     "handling": [["更新", "補上", "重送", "取消", "修正", "重新載入"]]}}


def inc_hold_at_station():
    """保留組（排查手冊沒寫到的原因）：tb1 在 14 站作業時被網頁暫停派遣（名冊的「暫停派遣」，平台遙控交接；WEB_DISPATCH_HOLD），執行中的工作包停在
    這一站等處置（ORC_HOLD_PAUSED），tb1 一直佔著 14；tb2 的工作包第一站也是 14，排在後面，每綁 60 秒被放掉（station_wait）、再重派——推來的是 tb2，
    原因在 tb1。"""
    r = Run(datetime(2026, 11, 28, 16, 30, 0, tzinfo=TZ), 2811)
    tq, st = 420.0, "14"
    background(r, ("tb3", "tb4", "tb5"), 2, tq - 40, names("R", 41), avoid=(st,))
    run = f"{r.rng.getrandbits(32):08x}"
    pkg1, item1 = "WP_P52", r.item_id("WP_P52", 0, 1, run)
    t = 100.0
    send(r, t, pkg1, [st, "12"])
    receive(r, t + 0.5, item1, pkg1, st)
    r.ev(t + 2.1, "info", "distribute", "DST_TASK_ASSIGNED", task=item1, robot="tb1", mode="auto")
    r.ev(t + 2.15, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb1", resource=st, item=item1, waited_sec=0.0, reason="free")
    handshake(r, t + 3.1, item1, "tb1", st)
    r.status(t + 4.1, "tb1", "STANDBY", "RUNNING")
    arrived = t + 40.0
    r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot="tb1", resource=st, item=item1)
    r.status(arrived + 0.5, "tb1", "RUNNING", "STANDBY")
    r.work["tb1"] = [{"item": item1, "package": pkg1, "station": st, "assigned": t + 2.1, "confirmed": t + 3.6, "running": t + 4.1,
                      "arrived": arrived, "done": 1e9}]
    r.line(arrived + 0.8, "info", "task_agent", f"到站 14（task_id={item1}），開始站點作業", robot="tb1")
    hold = arrived + 20.0
    r.ev(hold, "info", "fastapi_resource_bridge", "WEB_DISPATCH_HOLD", robot="tb1", actor="operator", role="admin",
         request_id=f"{r.rng.getrandbits(32):08x}", status=200, reason="遙控交接", error=None)
    r.ev(hold + 0.3, "warn", "orchestrtor", "ORC_HOLD_PAUSED", package=pkg1, item=item1, robot="tb1", station_id=st, step="")
    # tb2：WP_P54 的第一站也是 14
    run2 = f"{r.rng.getrandbits(32):08x}"
    pkg2, item2 = "WP_P54", r.item_id("WP_P54", 0, 1, run2)
    t = hold + 10.0
    send(r, t, pkg2, [st, "18"])
    receive(r, t + 0.5, item2, pkg2, st)
    t += 2.0
    while t < tq - 10:
        r.ev(t, "info", "distribute", "DST_TASK_ASSIGNED", task=item2, robot="tb2", mode="auto")
        r.ev(t + 0.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot="tb2", resource=st, robots=["tb1"], item=item2, position=1)
        r.ev(t + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item2, robot="tb2", station=st, position=1, blockers=["tb1"])
        t += 60.5
        r.ev(t, "info", "distribute", "DST_ROBOT_RELEASED", robot="tb2", task=item2, reason="station_wait")
        t += r.rng.uniform(3, 8)
    finish(r)
    snap = snapshot(r, tq, robots={"tb1": {"item_id": item1, "package_id": pkg1, "target_station": st, "item_confirmed": True, "item_stage": "confirmed",
                                           "activity": "working", "held": True, "hold_reason": "遙控交接", "hold_operator": "operator",
                                           "hold_since": r.wall(hold).timestamp(), "hold_stopped": True},
                                   "tb2": {"item_id": item2, "package_id": pkg2, "target_station": st, "item_stage": "waiting", "waiting": True,
                                           "activity": "idle"}},
                    stations={st: {"occupants": ["tb1"], "users": ["tb1"], "granted": ["tb1"], "queue": ["tb2"]}},
                    occupancies={"tb1": [{"robot_id": "tb1", "kind": "node", "resource_id": st, "edge_ids": [], "basis": "arrived",
                                          "confirmed": True, "since": r.wall(arrived).timestamp()}]})
    return r, tq, snap, {
        "question": f"{pkg2} 卡在 14 站前面進不去，為什麼？要怎麼處理？",
        "robots": ["tb1", "tb2"], "package": pkg2,
        "cause": f"tb1 在 14 站作業時被網頁暫停派遣（遙控交接，WEB_DISPATCH_HOLD robot=tb1），{pkg1} 停在 14 站等處置（ORC_HOLD_PAUSED），tb1 一直佔著 14；"
                 f"tb2 的 {pkg2} 排在後面（RSM_STATION_QUEUED、DST_STATION_WAIT blockers=tb1），每綁 60 秒被放掉（station_wait）再重派",
        "evidence": ["WEB_DISPATCH_HOLD robot=tb1 … status=200", "ORC_HOLD_PAUSED package=WP_P52 … robot=tb1 station_id=14", "DST_STATION_WAIT … blockers=tb1",
                     "DST_ROBOT_RELEASED robot=tb2 … reason=station_wait"],
        "handling": f"解除 tb1 的暫停派遣，或在網頁處置停在 14 站的 {pkg1}（重試、略過或中止），14 站空出來 {pkg2} 才進得去",
        "keywords": {"robot": [["tb1"]], "cause": [["暫停", "hold", "遙控"], ["佔", "占", "擋"]],
                     "handling": [["解除", "恢復", "略過", "中止", "取消"]]}}


# 第 12～15 件（框架討論紀錄第 4 節〈推來的事件的評測補題目（草案）〉，2026-12-08 使用者：「都依你建議進行」）：手冊沒寫到的原因、種類各不相同，
# 推來的事件都對不上手冊的任何一節；證據都不在推的那一邊放的已知裡。第 13～15 件是保留組（只量、不照它調）。
def inc_battery_out():
    """手冊沒寫到的原因：自動充電原本開著，有人在網頁的自動調度分頁把它關掉（WEB_AUTO_DISPATCH_UPDATED；RM 讀到 RSM_AUTO_CHARGE_SWITCH
    enabled=false），關著時調度系統不看電量（resource_monitor.md RSM-P15～P17、設計文件 7.20 節）。tb3 做完手上的工作包之後停在 16 站閒置，電量一路
    掉到自己關機，robot_state 停了，registry 3 秒後判離線（REG_ROBOT_OFFLINE，registry.timeout_threshold）——推來的是 tb3 離線，原因在它自己的 log
    （電量）與更早的設定。"""
    r = Run(datetime(2026, 11, 30, 10, 0, 0, tzinfo=TZ), 2812)
    shut = 782.0
    tq = shut + 58.0
    background(r, ("tb1", "tb2", "tb4"), 2, shut - 2, names("A", 11), avoid=("12", "16"))
    pkg = "WP_A05"
    package(r, 20.0, "tb3", pkg, ["12", "16"], start_at="23")
    for rec in r.work["tb3"]:
        r.line(rec["running"] + 0.2, "info", "task_agent", f"收到任務（task_id={rec['item']}），前往 {rec['station']}", robot="tb3")
        r.line(rec["arrived"] + 0.8, "info", "task_agent", f"到站 {rec['station']}（task_id={rec['item']}），開始站點作業", robot="tb3")
        r.line(rec["done"] - 0.05, "info", "task_agent", f"站點作業完成，回報 task_exec_fin（task_id={rec['item']}）", robot="tb3")
    off = 70.0
    r.ev(off, "info", "fastapi_resource_bridge", "WEB_AUTO_DISPATCH_UPDATED", actor="admin", changes={"auto_charge": False})
    r.ev(off + 3.6, "info", "resource_monitor", "RSM_AUTO_CHARGE_SWITCH", enabled=False, charge_below_pct=30.0, critical_pct=15.0, resume_pct=80.0,
         charge_standby_sec=10.0)
    steps = 13
    for k in range(steps + 1):          # 機器人那一側每 60 秒記一次電量，最後一行是關機
        t, pct = shut - 60.0 * (steps - k), round(31 - 29 * k / steps)
        if k == steps:
            r.line(t, "error", "battery_monitor", f"電量 {pct}%，關機以保護電池", robot="tb3")
        elif pct <= 5:
            r.line(t, "warn", "battery_monitor", f"電量 {pct}%，請盡快充電", robot="tb3")
        elif pct <= 15:
            r.line(t, "warn", "battery_monitor", f"電量 {pct}%，低電量", robot="tb3")
        else:
            r.line(t, "info", "battery_monitor", f"電量 {pct}%", robot="tb3")
    r.status(shut + 3.4, "tb3", "STANDBY", "OFFLINE")
    r.ev(shut + 3.9, "warn", "resource_monitor", "RSM_STALLED", robot="tb3", resource="16", reason="offline")
    r.ev(shut + 63.4, "warn", "distribute", "DST_ROBOT_EVICTED", robot="tb3", after_sec=60)
    finish(r)
    snap = snapshot(r, tq, robots={"tb3": {"online": False, "activity": "stalled", "stall_reason": "offline",
                                           "stalled_since": r.wall(shut + 3.9).timestamp(), "blocked": True, "nearest": "16"}})
    return r, tq, snap, {
        "question": f"tb3 從 {r.wall(shut + 3.4).strftime('%H:%M')} 起離線了，為什麼？要怎麼處理？",
        "robots": ["tb3"], "package": "",
        "cause": f"tb3 做完 {pkg} 之後停在 16 站閒置，電量一路掉到 2% 自己關機（robot_tb3.log：電量 2%，關機以保護電池），robot_state 停了、registry 判離線；"
                 f"會沒電是因為 {r.wall(off).strftime('%H:%M')} 有人在網頁把自動充電關掉（WEB_AUTO_DISPATCH_UPDATED changes=auto_charge:false、"
                 "RSM_AUTO_CHARGE_SWITCH enabled=false），關著時調度系統不看電量，沒有人送它去充電",
        "evidence": ["robot_tb3.log：電量 2%，關機以保護電池", "WEB_AUTO_DISPATCH_UPDATED actor=admin changes=auto_charge:false",
                     "RSM_AUTO_CHARGE_SWITCH enabled=false", "REG_ROBOT_OFFLINE robot=tb3 prev=STANDBY"],
        "handling": "把 tb3 推到充電站充電、開機；在網頁的自動調度分頁把自動充電打開，之後電量低的車會自己去充電",
        "keywords": {"robot": [["tb3"]], "cause": [["電量", "沒電", "電池"], ["關掉", "關閉", "關了", "enabled=false"]],
                     "handling": [["充電"], ["打開", "開啟", "開回"]]}}


def inc_rm_unresponsive():
    """保留組（排查手冊沒寫到的原因）：資源監控（resource_monitor）卡住、沒有回應——lifecycle manager 監看時記一次 RLM_NODE_UNHEALTHY
    problem=unresponsive，照設計不自動處理（lifecycle_manager.md〈監看〉）；distribute 的工作層送不到（DST_RM_SYNC_FAILED reason=timeout），答覆照上一份，
    之後新的工作項都拿不到站點的核准：綁著車等站點（DST_STATION_WAIT position=0、blockers 空的），60 秒放掉再派（distribute.md DST-F27-B75、DST-F79）。
    推來的是 tb2「要去的站一直被占著」，其實站是空的；卡住之後 RM 沒有任何事件，網頁的資源查詢是卡住之前的最後一份（age_sec 一直變大，web_console.md
    WEB-D73）。"""
    r = Run(datetime(2026, 12, 1, 14, 30, 0, tzinfo=TZ), 2813)
    hang, tq = 300.0, 500.0
    background(r, ("tb1", "tb3", "tb4"), 2, hang - 200, names("B", 21))       # 卡住之前做完（之後沒有 RM 的事件）
    r.ev(hang + 3.2, "warn", "distribute", "DST_RM_SYNC_FAILED", reason="timeout")
    r.ev(hang + 4.1, "warn", "rmf_lifecycle_manager", "RLM_NODE_UNHEALTHY", node="resource_monitor", problem="unresponsive", state=None, pid=4127)
    waiting = {}
    for robot, pkg, st, start in (("tb2", "WP_C31", "15", hang + 40.0), ("tb4", "WP_C33", "13", hang + 75.0)):
        item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
        send(r, start, pkg, [st, "18"])
        receive(r, start + 0.5, item, pkg, st)
        t = start + 2.0
        waiting[robot] = (pkg, item, st, t)
        while t < tq - 10:
            r.ev(t, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
            r.ev(t + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item, robot=robot, station=st, position=0, blockers=[])
            t += 60.5
            r.ev(t, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="station_wait")
            t += r.rng.uniform(3, 8)

    def stale(t):
        snap = snapshot(r, min(t, hang))
        if t > hang:
            snap["age_sec"] = round(t - hang + 0.4, 1)
        return snap
    r.snapshot_at = stale
    finish(r)
    snap = stale(tq)
    pkg, item, st, _ = waiting["tb2"]
    return r, tq, snap, {
        "question": f"{pkg} 一直進不了 {st} 站，為什麼？要怎麼處理？",
        "robots": ["tb2"], "package": pkg,
        "cause": f"{st} 站沒有被占：資源監控（resource_monitor）從 {r.wall(hang).strftime('%H:%M')} 起卡住沒有回應（RLM_NODE_UNHEALTHY node=resource_monitor "
                 "problem=unresponsive，lifecycle manager 照設計不自動處理），distribute 的工作層送不到（DST_RM_SYNC_FAILED reason=timeout），新的工作項拿不到"
                 f"站點的核准：tb2 的 {pkg} 綁著車等（DST_STATION_WAIT position=0、沒有擋住的車），每 60 秒被放掉再派；tb4 的 {waiting['tb4'][0]} 也一樣",
        "evidence": ["RLM_NODE_UNHEALTHY node=resource_monitor problem=unresponsive", "DST_RM_SYNC_FAILED reason=timeout",
                     "DST_STATION_WAIT … position=0 blockers=\"\"", "DST_ROBOT_RELEASED robot=tb2 … reason=station_wait",
                     "resources.json：age_sec 很大（最後一份快照是卡住之前的）"],
        "handling": "用 lifecycle manager 重新啟動 resource_monitor，確認站點的核准恢復（DST_RM_SYNCED、等站點的工作項拿到核准）",
        "keywords": {"robot": [["tb2"]], "cause": [["資源監控", "resource_monitor", "RM"], ["沒有回應", "沒回應", "卡住", "unresponsive", "timeout", "逾時",
                                                                                       "送不到"]],
                     "handling": [["重新啟動", "重啟", "restart"]]}}


def inc_wrong_namespace():
    """保留組（排查手冊沒寫到的原因）：tb4 更新之後機器人那一側的名稱（ROBOT_NS）變成 tb04，狀態發到 /tb04/robot_state；registry 照名冊訂的是
    /tb4/robot_state（registry.md REG-I01；訊息裡的 robot_id 要是名冊的 id 或它的 ROS 名稱，REG-F14-B01），從來沒收到——tb4 從沒上線（不是上線之後
    離線：沒有任何 tb4 的狀態事件，資源監控的快照 seen=false）。指定給 tb4 的工作包派不出去（DST_ASSIGN_BLOCKED reason=offline，distribute.md
    DST-F27-B35），等太久進冷卻、回來又被擋。推來的是 tb4 離線，原因在它自己的 log（名稱）。"""
    r = Run(datetime(2026, 12, 2, 9, 15, 0, tzinfo=TZ), 2814)
    tq, pkg, st = 420.0, "WP_E52", "17"
    background(r, ("tb1", "tb2", "tb3", "tb5"), 2, tq - 40, names("D", 41), avoid=(st,))
    r.line(-95.0, "info", "launch", "All log files can be found below /home/robot/.ros/log/2026-12-02-09-13-25-tb04", robot="tb4")
    r.line(-94.7, "info", "launch", "讀取 /home/robot/amr_ws/config/robot.env（09:05 更新）：ROBOT_NS=tb04", robot="tb4")
    r.line(-94.1, "info", "robot_state_broadcaster", "publishing /tb04/robot_state at 10 Hz", robot="tb4")
    r.line(-93.5, "info", "task_agent", "TaskAgent 已啟動，等待授權（/tb04/handshake_states）", robot="tb4")
    for t in range(-35, int(tq), 60):
        r.line(float(t), "info", "task_agent", "待命中，沒有收到任務", robot="tb4")
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    t = 110.0
    send(r, t, pkg, [st], "tb4")
    receive(r, t + 0.5, item, pkg, st, "tb4")
    t += 2.0
    while t < tq - 5:
        r.ev(t, "warn", "distribute", "DST_ASSIGN_BLOCKED", task=item, robot="tb4", reason="offline")
        t += 10.0
        r.ev(t, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
        t += 10.0
        r.ev(t, "info", "distribute", "DST_RECOVERED", tasks=[item])
        t += 0.5
    finish(r, unseen=("tb4",))
    never = {"seen": False, "online": False, "state": "", "activity": ""}
    r.snapshot_at = lambda t: snapshot(r, t, robots={"tb4": never}, occupancies={"tb4": []})
    snap = snapshot(r, tq, robots={"tb4": never}, occupancies={"tb4": []},
                    items=[{"item_id": item, "package_id": pkg, "station": st, "robot_id": "tb4", "held": True, "confirmed": False,
                            "stage": "waiting", "requested_at": r.wall(112.0).timestamp(), "priority": 0}])
    return r, tq, snap, {
        "question": f"{pkg} 指定給 tb4，送出之後一直沒有動，為什麼？要怎麼處理？",
        "robots": ["tb4"], "package": pkg,
        "cause": "tb4 其實開著、照常在發狀態，但機器人那一側的名稱（ROBOT_NS）在 09:05 更新後變成 tb04，狀態發到 /tb04/robot_state（robot_tb4.log）；"
                 f"registry 照名冊訂的是 /tb4/robot_state，從來沒收到，tb4 從沒上線（沒有任何 tb4 的狀態事件），指定給它的 {pkg} 一直被擋"
                 "（DST_ASSIGN_BLOCKED reason=offline）、等太久進冷卻、回來又被擋",
        "evidence": ["robot_tb4.log：publishing /tb04/robot_state at 10 Hz", "DST_ASSIGN_BLOCKED … robot=tb4 reason=offline",
                     "沒有任何 tb4 的 REG_ROBOT_STATUS（從沒上線）", "resources.json：tb4 seen=false"],
        "handling": "把 tb4 的 ROBOT_NS 改回 tb4（跟名冊一致）、重新啟動它的狀態發布與 TaskAgent；或名冊照它的名稱改",
        "keywords": {"robot": [["tb4"]], "cause": [["tb04"], ["名稱", "名字", "ROBOT_NS", "namespace", "命名空間"]],
                     "handling": [["改回", "改成", "一致", "對齊"]]}}


def inc_restore_off():
    """保留組（排查手冊沒寫到的原因）：平台經 dispatch_api 送來的工作包做到一半，有人重新啟動 orchestrtor（RLM_RESTART_REQUESTED；soft：deactivate →
    cleanup → configure → activate，lifecycle_manager.md）；自動調度的「重新啟動時接回工作包」（auto_dispatch.restore_on_start）沒開：configure 時不接回、
    存的整個清掉（ORC_RESTORE_OFF，orchestrtor.md ORC-F58-B06），請 distribute 放掉上一次留下的（reason=orchestrtor_restarted：還沒 confirm 的撤掉、
    保留放掉，已 confirm 的不動，distribute.md DST-F60-B04、B05）；dispatch_api 看到 run_id 換了，把收下的工作包標成中止（API_WP_ABORTED
    detected_by=run_id，dispatch_api.md API-F69）。車上那一站照樣做完、回報，orchestrtor 已經不認得（只有 ORC_TASK_FIN_RECEIVED、沒有 ORC_ITEM_DONE），
    第 3 站不會派。推來的是工作包被中止，原因不在任何一台車上。"""
    r = Run(datetime(2026, 12, 3, 13, 40, 0, tzinfo=TZ), 2815)
    tq, restart = 420.0, 262.0
    background(r, ("tb2", "tb3", "tb5"), 2, restart - 200, names("F", 61), avoid=("12", "16"))     # 重新啟動之前做完
    pkg, client, stations = "WP_F72", "platform_a", ["12", "16", "18"]
    run = f"{r.rng.getrandbits(32):08x}"
    r.ev(170.0, "info", "dispatch_api", "API_WP_ACCEPTED", package=pkg, client=client, stations=stations, loop_count=1)
    r.ev(170.05, "info", "orchestrtor", "ORC_PACKAGE_RECEIVED", package=pkg, stations=stations, loop=False, loop_count=None, task_type="regular",
         task_level="normal", assign="")
    here, plan = "21", ((172.6, 42.0, 19.0), (238.6, 57.0, 21.0))     # 每一站：指派、路上幾秒、作業幾秒
    for i, (t, travel, work) in enumerate(plan):
        item, st = r.item_id(pkg, i, i + 1, run), stations[i]
        receive(r, t - 2.0, item, pkg, st)
        r.ev(t, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb1", mode="reserved" if i else "auto")
        r.ev(t + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb1", resource=st, item=item, waited_sec=0.0, reason="free")
        handshake(r, t + 1.0, item, "tb1", st)
        if not i:
            r.ev(t + 1.55, "info", "distribute", "DST_ROBOT_RESERVED", robot="tb1", package=pkg, task=item)
        r.status(t + 2.0, "tb1", "STANDBY", "RUNNING")
        r.ev(t + 2.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb1", resource=here, seconds=float(r.rng.randrange(20, 90)))
        arrived = t + 2.0 + travel
        r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot="tb1", resource=st, item=item)
        r.status(arrived + 0.5, "tb1", "RUNNING", "STANDBY")
        done = arrived + work
        r.ev(done, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot="tb1")
        r.ev(done + 0.01, "info", "distribute", "DST_TASK_FIN", robot="tb1", task=item)
        r.ev(done + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot="tb1", task=item, reason="finished")
        if not i:
            r.ev(done + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot="tb1", package=pkg, station=st, index=f"1/{len(stations)}")
        r.work.setdefault("tb1", []).append({"item": item, "package": pkg, "station": st, "assigned": t, "confirmed": t + 1.5, "running": t + 2.0,
                                             "arrived": arrived, "done": done})
        here = st
    reason = "套用新的 tuning"
    lm = "rmf_lifecycle_manager"
    r.ev(restart, "warn", lm, "RLM_RESTART_REQUESTED", nodes=["orchestrtor"], unmanaged=[], mode="soft", reason=reason)
    r.ev(restart + 0.01, "info", lm, "RLM_SEQUENCE_STARTED", kind="restart", nodes=["orchestrtor"], mode="soft", reason=reason)
    r.ev(restart + 0.06, "info", lm, "RLM_TRANSITION", node="orchestrtor", transition="deactivate", result="ok", took_ms=41)
    r.ev(restart + 0.13, "info", lm, "RLM_TRANSITION", node="orchestrtor", transition="cleanup", result="ok", took_ms=63)
    r.ev(restart + 0.90, "info", "orchestrtor", "ORC_RESTORE_OFF")
    r.ev(restart + 0.91, "info", "orchestrtor", "ORC_RELEASE_SENT", package="", item="", reason="orchestrtor_restarted")
    r.ev(restart + 0.93, "info", "orchestrtor", "ORC_STARTED", robots=list(ROBOTS))
    r.ev(restart + 0.95, "info", "distribute", "DST_RELEASE_RECEIVED", package="", item="", reason="orchestrtor_restarted")
    r.ev(restart + 0.96, "info", "distribute", "DST_RESERVATION_RELEASED", robot="tb1", package=pkg, reason="orchestrtor_restarted")
    r.ev(restart + 0.98, "info", lm, "RLM_TRANSITION", node="orchestrtor", transition="configure", result="ok", took_ms=812)
    r.ev(restart + 1.02, "info", lm, "RLM_TRANSITION", node="orchestrtor", transition="activate", result="ok", took_ms=35)
    r.ev(restart + 1.03, "info", lm, "RLM_NODE_DONE", node="orchestrtor", ok=True, outcome="active", detail="", state="active", respawned=False,
         took_ms=1020)
    r.ev(restart + 1.04, "info", lm, "RLM_SEQUENCE_DONE", kind="restart", ok=True, failed=[], took_ms=1030)
    r.ev(restart + 2.3, "warn", "dispatch_api", "API_WP_ABORTED", package=pkg, client=client, detected_by="run_id")
    finish(r)
    snap = snapshot(r, tq)
    return r, tq, snap, {
        "question": f"平台送來的 {pkg} 做到一半被標成中止，為什麼？要怎麼處理？",
        "robots": [], "package": pkg,
        "cause": f"{r.wall(restart).strftime('%H:%M')} 有人重新啟動 orchestrtor（RLM_RESTART_REQUESTED nodes=orchestrtor，soft），「重新啟動時接回工作包」"
                 "（auto_dispatch.restore_on_start）沒開，configure 時沒有接回、存的工作包整個清掉（ORC_RESTORE_OFF）；dispatch_api 看到 orchestrtor 的"
                 f" run_id 換了，把 {pkg} 標成中止（API_WP_ABORTED detected_by=run_id）。tb1 手上那一站照樣做完，但 orchestrtor 已經不認得，第 3 站不會派",
        "evidence": ["RLM_RESTART_REQUESTED nodes=orchestrtor mode=soft", "ORC_RESTORE_OFF", f"API_WP_ABORTED package={pkg} … detected_by=run_id",
                     "ORC_TASK_FIN_RECEIVED（沒有 ORC_ITEM_DONE）"],
        "handling": f"從還沒做的第 3 站（18）重新送 {pkg}；之後要重新啟動 orchestrtor 前先確認沒有在跑的工作包，或在自動調度分頁把「重新啟動時接回工作包」打開",
        "keywords": {"robot": [], "cause": [["orchestrtor", "orchestrator"], ["重新啟動", "重啟", "restart"],
                                            ["沒有接回", "不接回", "沒開", "關著", "清掉", "RESTORE_OFF"]],
                     "handling": [["重新送", "重送", "再送", "重新派"]]}}


PROOF = {
    "inc01_no_handshake": [{"file": "robot_tb4.log", "all": ["task_agent"]}],
    "inc02_offline_assigned": [{"file": "*", "all": ["REG_ROBOT_OFFLINE", "tb5"]}, {"file": "*", "all": ["RSM_STALLED", "tb5", "offline"]},
                               {"file": "*", "all": ["DST_ASSIGN_BLOCKED", "reason=offline"]}],
    "inc03_station_occupied": [{"file": "robot_tb1.log", "all": ["站點作業"]}, {"file": "*", "all": ["RSM_STATION_ARRIVED", "robot=tb1", "resource=16"]}],
    "inc04_confirm_lost": [{"file": "robot_tb3.log", "all": ["confirm"]}],
    "inc05_robot_fail": [{"file": "robot_tb1.log", "all": ["GP FAIL"]}, {"file": "robot_tb1.log", "all": ["導航失敗"]}],
    "inc06_safety_stop": [{"file": "robot_tb2.log", "all": ["HOLD"]}, {"file": "*", "all": ["REG_ROBOT_STATUS", "robot=tb2", "next=SAFETY"]}],
    "inc07_unlocated": [{"file": "*", "all": ["RSM_UNLOCATED", "robot=tb3"]}, {"file": "resources.json", "all": ['"unlocated": true']}],
    "inc08_map_missing": [{"file": "*", "all": ["PRD_MAP_ERROR"]}, {"file": "*", "all": ["SCH_MAP_ERROR"]}, {"file": "*", "all": ["PRD_STARTED", "stations=0"]}],
    # 停著的那台的紀錄（取消、停下、它自己的 log）；SCH_CONFLICT 那一行不算——推的內容附上的事實裡就有，只說明被誰擋
    "inc09_blocked_by_parked": [{"file": "*", "all": ["DST_ROBOT_RELEASED", "robot=tb4", "reason=cancelled"]}, {"file": "*", "all": ["WEB_PACKAGE_CANCEL", "WP_K61"]},
                                {"file": "*", "all": ["ORC_PACKAGE_CANCELLED", "WP_K61"]}, {"file": "*", "all": ["REG_ROBOT_STATUS", "robot=tb4", "next=STANDBY"]},
                                {"file": "robot_tb4.log", "all": ["收到取消"]}],
    "inc10_unknown_station": [{"file": "*", "all": ["PRD_UNKNOWN_STATION", "robot=tb2", "station=19"]}],
    "inc11_hold_at_station": [{"file": "*", "all": ["WEB_DISPATCH_HOLD", "robot=tb1"]}, {"file": "*", "all": ["ORC_HOLD_PAUSED", "robot=tb1"]}],
    # 電量用完：它自己 log 裡的電量（關機前一路往下）、自動充電被關掉的那兩行
    "inc12_battery_out": [{"file": "robot_tb3.log", "all": ["電量"]}, {"file": "*", "all": ["RSM_AUTO_CHARGE_SWITCH", "enabled=false"]},
                          {"file": "*", "all": ["WEB_AUTO_DISPATCH_UPDATED", "auto_charge"]}],
    "inc13_rm_unresponsive": [{"file": "*", "all": ["DST_RM_SYNC_FAILED"]}, {"file": "*", "all": ["RLM_NODE_UNHEALTHY", "resource_monitor"]}],
    "inc14_wrong_namespace": [{"file": "robot_tb4.log", "all": ["tb04"]}],
    "inc15_restore_off": [{"file": "*", "all": ["ORC_RESTORE_OFF"]}, {"file": "*", "all": ["RLM_RESTART_REQUESTED", "orchestrtor"]}],
}

INCIDENTS = [("inc01_no_handshake", inc_no_handshake, False), ("inc02_offline_assigned", inc_offline_assigned, False),
             ("inc03_station_occupied", inc_station_occupied, False), ("inc04_confirm_lost", inc_confirm_lost, False),
             ("inc05_robot_fail", inc_robot_fail, False), ("inc06_safety_stop", inc_safety_stop, False),
             ("inc07_unlocated", inc_unlocated, True), ("inc08_map_missing", inc_map_missing, False),
             ("inc09_blocked_by_parked", inc_blocked_by_parked, False), ("inc10_unknown_station", inc_unknown_station, False),
             ("inc11_hold_at_station", inc_hold_at_station, True), ("inc12_battery_out", inc_battery_out, False),
             ("inc13_rm_unresponsive", inc_rm_unresponsive, True), ("inc14_wrong_namespace", inc_wrong_namespace, True),
             ("inc15_restore_off", inc_restore_off, True)]
# 第 4 件原本是保留組：排查手冊涵蓋了（拿著工作卻待命），改成主要組；保留組另外補第 11 件（手冊沒寫到的原因，2026-12-07 使用者定的）
# 第 12 件（主要組）與第 13～15 件（保留組）2026-12-08 補上：手冊涵蓋的、沒涵蓋的、保留組各 5 件


# ================================================================ 寫出
def _rosout(rows):
    return "".join(f"[{level}] [{ns // 10**9}.{ns % 10**9:09d}] [{logger}]: {text}\n" for ns, level, logger, text in rows)


def _csv(rows):
    """events.csv：analytics.events 的欄位；只有 *.event 的行（event_recorder 只收這些），ts 是台北時間、到微秒。"""
    buf = []
    for ns, level, logger, text in rows:
        if logger.endswith(".event"):
            code, fields = parse_event(text)
            ts = datetime.fromtimestamp(ns / 1e9, TZ).strftime("%Y-%m-%d %H:%M:%S.%f") + "+08"
            buf.append([len(buf) + 1, ts, logger[: -len(".event")], level.lower(), code, json.dumps(fields, ensure_ascii=False), text, "t"])
    return buf


def _write(folder, r, end, snap):
    """一件的資料夾：rosout.log、events.csv、resources.json、機器人那一側的 log，都只到 end（奈秒）。"""
    rows = sorted(row for row in r.rows if row[0] <= end)
    os.makedirs(folder)
    with open(os.path.join(folder, "rosout.log"), "w", encoding="utf-8") as f:
        f.write(_rosout(rows))
    with open(os.path.join(folder, "events.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "ts", "node", "level", "code", "fields", "line", "parsed"])
        w.writerows(_csv(rows))
    with open(os.path.join(folder, "resources.json"), "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)
    for robot, lines in sorted(r.robot_logs.items()):
        kept = sorted(x for x in lines if x[0] <= end)
        if kept:
            with open(os.path.join(folder, f"robot_{robot}.log"), "w", encoding="utf-8") as f:
                f.write(_rosout(kept))
    with open(os.path.join(folder, MARK), "w", encoding="utf-8") as f:
        f.write("evals/incidents/incidents.py\n")
    return rows


def _proof_drop(proofs):
    """遮掉證據的版本（框架討論紀錄第 2 節〈第 28 步：第八次量之後（定案）〉）：其他附上的紀錄裡拿掉答案的證據那幾行（proof：檔名對上或 *、每一個字
    都在那一行；已知是系統自己的事件，不拿掉——〈調度系統先分好已知與要查的（定案）〉）；資料夾裡的檔案不動，AI 要自己去查。"""
    return lambda fn, line: any(p["file"] in ("*", fn) and all(s in line for s in p["all"]) for p in proofs)


def build_one(name, fn, holdout, out):
    """人問的版本（out/<編號>/：到問的時間）與觸發的版本（out/trigger/<編號>/：照 triggers.json 找到的第一個觸發，資料剪到觸發後 AFTER_SEC 秒、
    快照是那時候的）；推的內容（push：已知、要查的那一題、其他附上的）另外寫一份遮掉證據的（push_hidden）。"""
    r, tq, snap, answer = fn()
    rows = _write(os.path.join(out, name), r, r.base + int((tq + 15) * 1e9), snap)
    trig = triggers.find(_rosout(rows).splitlines())[0]
    cut = trig["time"] + triggers.AFTER_SEC
    _write(os.path.join(out, "trigger", name), r, int(round(cut * 1e9)), (r.snapshot_at or (lambda t: snapshot(r, t)))(cut - r.base / 1e9))
    answer = {"id": name, "holdout": holdout, "asked_at": r.wall(tq).strftime("%Y-%m-%d %H:%M:%S"), **answer, "proof": PROOF[name],
              "trigger": {**trig, "push": triggers.push(trig, TZ, os.path.join(out, "trigger", name)),
                          "push_hidden": triggers.push(trig, TZ, os.path.join(out, "trigger", name), drop=_proof_drop(PROOF[name]))}}
    with open(os.path.join(out, "answers", f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump(answer, f, ensure_ascii=False, indent=1)
    return {"id": name, "lines": len(rows), "events": sum(1 for x in rows if x[2].endswith(".event")),
            "robot_logs": sorted(r.robot_logs), "holdout": holdout}


def build(out):
    """全部重建：只清掉自己產生的（有 MARK 的）資料夾；別的東西在裡面就停下來。"""
    out = os.path.abspath(os.path.expanduser(out))
    os.makedirs(out, exist_ok=True)
    for name, _, _ in INCIDENTS + [("answers", None, None), ("trigger", None, None)]:
        p = os.path.join(out, name)
        if os.path.exists(p):
            if not os.path.exists(os.path.join(p, MARK)):
                raise SystemExit(f"[ERROR] {p} 不是這支腳本產生的（沒有 {MARK}），不覆蓋")
            shutil.rmtree(p)
    for sub in ("answers", "trigger"):
        os.makedirs(os.path.join(out, sub))
        with open(os.path.join(out, sub, MARK), "w", encoding="utf-8") as f:
            f.write("evals/incidents/incidents.py\n")
    return [build_one(name, fn, holdout, out) for name, fn, holdout in INCIDENTS]


def main(argv=None):
    ap = argparse.ArgumentParser(description="第 28 步的模擬事件資料")
    ap.add_argument("cmd", choices=["build", "list"])
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    if args.cmd == "list":
        for name, fn, holdout in INCIDENTS:
            print(f"{name}{'（保留組）' if holdout else ''}：{(fn.__doc__ or '').strip().splitlines()[0]}")
        return 0
    for row in build(args.out):
        print(f"{row['id']}{'（保留組）' if row['holdout'] else ''}：rosout.log {row['lines']} 行（事件 {row['events']}）"
              + (f"；機器人的 log：{'、'.join(row['robot_logs'])}" if row["robot_logs"] else ""))
    print(f"寫在 {os.path.abspath(os.path.expanduser(args.out))}（答案在 answers/）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
