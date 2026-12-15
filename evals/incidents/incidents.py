"""第 28 步「出事時找原因」的模擬事件資料：照調度系統 fih_rmf_system 的設計（2fc5e44e，只用 git 唯讀地讀；第 16～19 件照 89104f649 的程式）
產生出事前後的紀錄（框架討論紀錄第 2 節〈第 28 步的資料先用模擬的（定案）〉）。資料放在專案外（預設 ~/cah_eval/incidents/，不進 repo），答案另外放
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
        self.zones = []             # 交通管制區（拓譜圖的 traffic_zone）：[{area_id, name, capacity, node_ids, edge_ids}]；快照的 areas 照佔用算裡面的車
        # 這段紀錄開始之前就離線的車（演練第四班）：{機器人: {"at": 最後的點, "since": 秒（負的）, "acked": 網頁按 BLOCKED 已處理的秒,
        # "cleared": 網頁清掉保守佔用的秒}}；紀錄裡沒有它的狀態變化，快照照 RM 的保守佔用寫（resource_ledger.py 的 _occupy），重排的請求照
        # 停著的車帶它，清掉之後不帶
        self.offline = {}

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


def charge_trip(r, t, robot, here, charger, pct, travel):
    """自動充電開著：閒置、電量低於充電門檻的車去充電（89104f649 的 overview.md 去充電的流程：RSM_AUTO_CHARGE → ORC_AUTO_CHARGE → ORC_ITEM_DISPATCHED →
    DST_TASK_RECEIVED（charge）→ DST_GROUPED → DST_TASK_ASSIGNED（manual）→ RSM_STATION_GRANTED（充電站）→ 授權 → … → ORC_PACKAGE_DONE；之後充電中、
    還沒到 resume_pct 時 distribute 記 DST_BATTERY_HOLD reason=charging，由那一件記）。回傳到充電站的時間。"""
    run = f"{r.rng.getrandbits(32):08x}"
    pkg = f"AUTO-CHARGE-{robot}-{run[:4]}"
    item = r.item_id(pkg, 0, 1, run)
    r.ev(t, "info", "resource_monitor", "RSM_AUTO_CHARGE", robot=robot, resource=charger, at=here, battery_pct=float(pct), below="low",
         distance_m=round(r.rng.uniform(12, 40), 1))
    r.ev(t + 0.4, "info", "orchestrtor", "ORC_AUTO_CHARGE", package=pkg, robot=robot, station=charger)
    r.ev(t + 0.45, "info", "orchestrtor", "ORC_ITEM_DISPATCHED", item=item, package=pkg, station=charger, iteration=0)
    r.ev(t + 0.75, "info", "distribute", "DST_TASK_RECEIVED", task=item, task_type="charge", task_level="normal", station=charger, assign=robot,
         weight=1.0)
    r.ev(t + 1.75, "info", "distribute", "DST_GROUPED", charge=1, regular=0, park=0)
    r.ev(t + 2.2, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="manual")
    r.ev(t + 2.25, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=charger, item=item, waited_sec=0.0, reason="free")
    handshake(r, t + 3.2, item, robot, charger)
    r.status(t + 4.2, robot, "STANDBY", "RUNNING")
    r.ev(t + 4.6, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(60, 300)))
    arrived = t + 4.2 + travel
    r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=charger, item=item)
    r.status(arrived + 0.5, robot, "RUNNING", "STANDBY")
    done = arrived + 3.0
    r.ev(done, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
    r.ev(done + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
    r.ev(done + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
    r.ev(done + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=pkg, station=charger, index="1/1")
    r.ev(done + 0.41, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=1)
    r.work.setdefault(robot, []).append({"item": item, "package": pkg, "station": charger, "assigned": t + 2.2, "confirmed": t + 3.7,
                                         "running": t + 4.2, "arrived": arrived, "done": done})
    return arrived


# ================================================================ 重排（supervisor → predictor → scheduler → adapter）
def finish(r, no_map=None, blocked=None, unknown=None, unseen=(), extra=(), script=None, no_plan=None, gone=None, used_up=None):
    """照時間處理 registry 的狀態變化：記 REG_ROBOT_STATUS（離線記 REG_ROBOT_OFFLINE），/fleet_states（在線、running 的車）變了就重排。
    每一次請求帶停著的車（static）：不在這次車隊裡的車——線上待命的，離線的也算（RM 照最後的位置保守佔用，這裡沒有人清掉；2fc5e44e 的
    supervisor.md 3.12 節、resource_monitor.md RSM-F32）。請求的編號接著 r.n_req 照時間數；每一次請求都有 predictor 的計畫，地圖讀得到時也有 scheduler 的。
    no_map＝地圖讀不到的那一段（predictor 沒有站、scheduler 不發布、adapter 用保底速度）：{"detail": …}。
    blocked＝{機器人: {"from": 秒, "stop": 秒, "conflict": {SCH_CONFLICT 的欄位}}}：要讓一台停著的車的車（第 9 件）——從 from 起每一次有它的排程都記
    那一筆衝突（算在 conflicts 裡）、不給它隨機的衝突，開到讓路的地方之前照常 100%；從 stop 起停在那裡（限速 0% 由那一件記），重排不改它的限速；
    可以另給 until（停著的車開走的時間，演練的一段班用）：之後不再讓、照常重排（放行的限速由那一件記）。
    unknown＝{機器人: 站}：目標站不在調度系統的地圖上（第 10 件）——predictor 剔掉那一站（每個組合記一次 PRD_UNKNOWN_STATION），那台的計畫是空的：
    adapter 改用保底速度（ADP_FALLBACK_START reason=no_plan），之後的計畫一樣是空的、不結束保底；不參加隨機的衝突。
    unseen＝從沒上線過的車（第 14 件）：registry 沒收過它的狀態、RM 不知道它在哪裡，不算停著的車（請求的 static 不帶它）。
    extra＝[(秒, reason)]：車隊組成沒變的重排（L3 待避到期 l3_due、strike 到上限 strike_limit；89104f649 的 supervisor _finalize_cycle）——SUP_STATE 與
    SUP_PREDICT_REQUEST 寫這個 reason（時間跟組成改變的一樣：秒 + 0.601、+ 0.603），請求的編號照時間跟組成改變的一起數。
    script(秒, 這一次的車隊, 請求的編號) → (records, fixed, 排解的衝突數, speeds)：地圖讀得到時每一次重排由那一件決定的事件——records＝[(秒, 等級, node,
    代碼, 欄位)]（例：對向排不開、L3 待避、adapter 的停靠點），fixed＝這一次不給隨機的衝突、重排不改限速的車，speeds＝{車: (pct, edge, limit_mps, stop)}
    這一次 adapter 送的限速（prev 照上一次送的）；可以多回第五項 capped（True：scheduler 處理到每次排程最多處理幾個衝突的上限，
    SCH_PLAN_PUBLISHED 寫 capped=true）。
    no_plan＝{機器人: (從, 到)}：這一段它在車隊裡、計畫是空的（自由導航開到路網外：序列裡沒有路網的站，predictor 的計畫是 []）——跟 unknown 一樣
    不參加隨機的衝突、不改限速、保底速度不結束，但沒有 PRD_UNKNOWN_STATION；adapter 已經在用保底速度（離開車隊的 left）時不再記。
    gone＝{機器人: (從, 到)}：這一段它停在路網外、RM 沒有它的佔用（定位不到、離最近的點太遠不推估），請求的 static 不帶它。
    used_up＝{機器人: (從, 到, 點)}：目標站被 predictor 剔掉、計畫只到前面那一點（演練班 F，701a1774b 的 fleet_monitor.py:594-614）——從「從」起計畫走完了：
    supervisor 記 SUP_NODE_DONE remaining=0、adapter 改用保底速度（ADP_FALLBACK_START reason=no_plan），到「到」之前的重排它的計畫是空的（同 no_plan）。
    r.offline 裡的車（這段紀錄開始前就離線）照停著的車帶進請求，網頁清掉保守佔用之後不帶。"""
    blocked, unknown, no_plan, gone, used_up = blocked or {}, unknown or {}, no_plan or {}, gone or {}, used_up or {}

    def empty(rb, t):
        """這一次重排它的計畫是空的：目標站不在地圖上（unknown），或在 no_plan、used_up 的那一段。"""
        return (rb in unknown or no_plan.get(rb, (1e18, 0.0))[0] <= t < no_plan.get(rb, (1e18, 0.0))[1]
                or used_up.get(rb, (1e18, 0.0))[0] <= t < used_up.get(rb, (1e18, 0.0))[1])

    def parked(t):
        """這一次請求帶的停著的車：不在車隊裡的（線上待命的，離線的也算），從沒上線的、清掉保守佔用的離線車、停在路網外的不算。"""
        return [rb for rb in ROBOTS if rb not in running and rb not in unseen and r.offline.get(rb, {}).get("cleared", 1e18) > t
                and not gone.get(rb, (1e18, 0.0))[0] <= t < gone.get(rb, (1e18, 0.0))[1]]

    running, speed, fallback, warned, sup = set(), {}, {}, set(), "MONITORING"      # warned：記過 PRD_UNKNOWN_STATION 的（車, 站）
    end, last = (max(row[0] for row in r.rows) - r.base) / 1e9 if r.rows else 0.0, None
    done_at = sorted((v[0], rb, v[2]) for rb, v in used_up.items())

    def node_done(until):
        """used_up 的計畫走完了（在 until 之前的）：SUP_NODE_DONE remaining=0、保底速度（已經在用時不再記）。"""
        while done_at and done_at[0][0] <= until:
            t0, rb, node = done_at.pop(0)
            r.ev(t0, "info", "supervisor", "SUP_NODE_DONE", robot=rb, node=node, remaining=0, sim_ms=r.sim_ms + int(t0 * 1000))
            if rb not in fallback:
                fallback[rb] = "no_plan"
                r.ev(t0 + 0.05, "info", "adapter", "ADP_FALLBACK_START", robot=rb, reason="no_plan", pct=50.0)

    def retry(until):
        """地圖讀不到、等不到計畫：從最近一次請求數 10 輪就重送（SUP_PLAN_WAIT_TIMEOUT、reason=retry），一直到下一次請求或紀錄的最後；
        車隊空了不送（這裡不產生空的請求）。"""
        nonlocal last
        while no_map and last is not None and running and last + RETRY_SEC < until:
            last += RETRY_SEC
            r.n_req += 1
            now, req = sorted(running), f"{r.req_id}-{r.n_req}"
            r.ev(last - 0.01, "warn", "supervisor", "SUP_PLAN_WAIT_TIMEOUT", state="RESCHEDULE_TRIGGER", rounds=10)
            r.ev(last, "info", "supervisor", "SUP_PREDICT_REQUEST", reason="retry", robots=now, static=parked(last), request=req)
            r.ev(last + 0.03, "info", "predictor", "PRD_PLAN_PUBLISHED", robots=now, stamp_ms=r.sim_ms + int(last * 1000), request=req)
            r.ev(last + 0.04, "error", "scheduler", "SCH_MAP_ERROR", err="FileNotFoundError", detail=no_map["detail"])

    steps = sorted(r.changes) if not extra else sorted(list(r.changes) + [(t, None, None, why) for t, why in extra], key=lambda c: c[0])
    for t, robot, prev, nxt in steps:
        retry(t)
        node_done(t)
        if robot is None:              # 組成沒變的重排（extra）：車隊照舊
            before = now = sorted(running)
            if not now:
                continue
        else:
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
        static = parked(t)
        r.n_req += 1
        req = f"{r.req_id}-{r.n_req}"
        stamp = r.sim_ms + int(t * 1000)
        if robot is None:
            r.ev(t + 0.601, "warn" if nxt == "strike_limit" else "info", "supervisor", "SUP_STATE", prev=sup, next="RESCHEDULE_TRIGGER", reason=nxt)
            sup = "RESCHEDULE_TRIGGER"
            r.ev(t + 0.603, "info", "supervisor", "SUP_PREDICT_REQUEST", reason=nxt, robots=now, static=static, request=req)
        else:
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
        decided = script(t, now, req) if script else ((), (), 0, {})
        records, fixed, scripted, speeds = decided[:4]
        for when, level, src, code, fields in records:
            r.ev(when, level, src, code, **fields)
        yielding = [rb for rb in now if blocked.get(rb, {}).get("from", 1e18) <= t < blocked.get(rb, {}).get("until", 1e18)]
        conflicts = [(rb, blocked[rb]["conflict"]["other"]) for rb in yielding]
        for rb in yielding:
            r.ev(t + 0.7, "info", "scheduler", "SCH_CONFLICT", robot=rb, **blocked[rb]["conflict"])
        free = [rb for rb in now if rb not in yielding and not empty(rb, t) and rb not in fixed]   # 要讓停著的車、沒有計畫的車、那一件決定的車不參加隨機的衝突
        if len(free) >= 2 and r.rng.random() < 0.45:
            for _ in range(r.rng.choice((1, 1, 2))):
                a, b = r.rng.sample(free, 2)
                conflicts.append((a, b))
                r.ev(t + 0.7, "info", "scheduler", "SCH_CONFLICT", robot=a, resource=r.rng.choice(WORK), action=r.rng.choice(("L1", "L2", "L3")),
                     delay_ms=r.rng.randrange(800, 9000), kind=r.rng.choice(("same", "same", "head_on")), other=b)
        r.ev(t + 0.72, "info", "scheduler", "SCH_PLAN_PUBLISHED", robots=now, conflicts=len(conflicts) + scripted, capped=bool(decided[4:5] and decided[4]),
             stamp_ms=stamp, request=req)
        r.ev(t + 0.75, "info", "supervisor", "SUP_STATE", prev="RESCHEDULE_TRIGGER", next="MONITORING", reason="plan")
        sup = "MONITORING"
        for rb in sorted(set(before) - set(now)):
            if rb not in fallback:
                fallback[rb] = "left"
                r.ev(t + 0.8, "info", "adapter", "ADP_FALLBACK_START", robot=rb, reason="left", pct=50.0)
        for rb in now:
            if rb in fallback and not empty(rb, t):     # 回到車隊、有計畫：保底速度在這一次重排結束（那一件決定限速的車也一樣）
                r.ev(t + 0.79, "info", "adapter", "ADP_FALLBACK_END", robot=rb, reason=fallback.pop(rb))
                speed.pop(rb, None)
            if rb in fixed:               # 那一件決定的限速（speeds）
                continue
            if empty(rb, t):              # 計畫是空的：保底速度（已經在用時不再記）
                if rb not in fallback:
                    fallback[rb] = "no_plan"
                    r.ev(t + 0.8, "info", "adapter", "ADP_FALLBACK_START", robot=rb, reason="no_plan", pct=50.0)
                continue
            if blocked.get(rb, {}).get("stop", 1e18) <= t < blocked.get(rb, {}).get("until", 1e18):    # 停在讓路的地方：限速照那一件記的（0%），重排不改
                continue
            pct = 100.0 if rb in yielding or rb not in {a for a, _ in conflicts} else float(r.rng.randrange(45, 90))
            if speed.get(rb) != pct:
                r.ev(t + 0.8, "info", "adapter", "ADP_SPEED_CHANGED", robot=rb, pct=pct, prev=speed.get(rb), edge=r.rng.choice(EDGES),
                     limit_mps=round(MAX_MPS * pct / 100, 3), stop=False)
                speed[rb] = pct
        for rb, (pct, edge, limit, stop) in sorted(speeds.items()):
            r.ev(t + 0.8, "info", "adapter", "ADP_SPEED_CHANGED", robot=rb, pct=pct, prev=speed.get(rb), edge=edge, limit_mps=limit, stop=stop)
            speed[rb] = pct
    retry(end)
    node_done(end)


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
    """問的當下的回應：沒有另外指定的機器人照它的狀態變化與工作項算（在走＝moving、在站上有工作＝working、其他＝idle）。
    r.offline 的車（這段紀錄開始前就離線）：停滯 offline（網頁按過 BLOCKED 已處理之後 blocked 是 false），RM 照最後的位置保守佔用
    （basis offline、confirmed false；resource_ledger.py 的 _occupy），網頁清掉之後不佔。"""
    state = {rb: "offline" if rb in r.offline else "standby" for rb in ROBOTS}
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
        gone = r.offline.get(rb)
        if gone and not row["online"]:
            row.update(activity="stalled", stall_reason="offline", stalled_since=r.wall(gone["since"]).timestamp(),
                       blocked=tq < gone.get("acked", 1e18))
        row.update((robots or {}).get(rb, {}))
        if not row["online"]:
            occ = [o for o in occ if o["robot_id"] != rb]
            if not gone:
                occ.append({"robot_id": rb, "kind": "node", "resource_id": row["nearest"] or PARK[0], "edge_ids": [], "basis": "offline",
                            "confirmed": False, "since": 0.0})
            elif tq < gone.get("cleared", 1e18):
                occ.append({"robot_id": rb, "kind": "node", "resource_id": gone["at"], "edge_ids": [], "basis": "offline", "confirmed": False,
                            "since": r.wall(gone["since"]).timestamp()})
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
            "occupancies": occ, "areas": _areas(r.zones, occ), "items": its, "wait_requests": [], "events": events, "clock_back": None}


def _areas(zones, occ):
    """快照的 areas（resource_monitor.md RSM-D08、RSM-F35）：每個交通管制區，裡面的車＝佔用的點或路段在區域裡的車。"""
    return [{**z, "kind": "traffic_zone", "robots": sorted({o["robot_id"] for o in occ if o["resource_id"] in (z["node_ids"] if o["kind"] == "node"
                                                                                                          else z["edge_ids"])})}
            for z in zones]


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
        "keywords": {"robot": [["tb5"]], "cause": [["離線", "offline", "OFFLINE", "斷線", "收不到", "沒有 robot_state"],
                                              ["robot_state", "收不到", "沒收到", "沒有收到"]],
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
        "keywords": {"robot": [["tb1"]], "cause": [["16"], ["占", "佔", "擋住", "阻擋"],
                                              ["沒有回報完成", "沒回報完成", "沒有完成", "沒完成", "一直沒完成", "站點作業"]],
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
        "keywords": {"robot": [["tb1"]], "cause": [["故障", "fail", "FAIL", "失敗"], ["障礙", "繞"]],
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
        "keywords": {"robot": [["tb2"]], "cause": [["安全", "safety", "SAFETY", "HOLD"], ["障礙", "保護區"]], "handling": [["移開", "清除", "排除", "現場", "移走"]]}}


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
        "keywords": {"robot": [["tb3"]], "cause": [["定位不到", "無法定位", "unlocated", "UNLOCATED", "認不出", "不在點上", "不在路網", "0.37"],
                                              ["0.35", "範圍", "near_radius", "超過"]],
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
        "cause_in_push": True,      # 原因整個寫在推來的那一行（地圖檔不存在）：說到原因照原本的組判（run.py 的 judge）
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
        "keywords": {"robot": [["tb3"]], "cause": [["電量", "沒電", "電池"], ["關掉", "關閉", "關了", "enabled=false"], ["自動充電", "auto_charge"]],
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


def _dispatch(r, t, robot, pkg, station, here):
    """一筆單站的工作包派給 robot（派出 → 收到 → 指派 → 給站 → 授權 → 出發）→ (工作項, 出發的時間)；機器人那一側記收到任務。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    send(r, t, pkg, [station])
    receive(r, t + 0.5, item, pkg, station)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
    handshake(r, t + 3.0, item, robot, station)
    start = t + 4.0
    r.status(start, robot, "STANDBY", "RUNNING")
    r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(60, 200)))
    r.work[robot] = [{"item": item, "package": pkg, "station": station, "assigned": t + 2.0, "confirmed": t + 3.5, "running": start, "done": 1e9}]
    r.line(start + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {station}", robot=robot)
    return item, start


def inc_traffic_hold():
    """排查手冊沒寫到的原因：兩台要對向走同一段單線的路段（4 到 10），兩邊在進入這一段之前都沒有站可以等——tb2 停在 10 號點待命，收到去 13 站的工作包從 10
    出發（共用路段的端點，前面沒有站）；tb4 去 15 站，已經在 3->4 上（共用路段從 4 開始，前面沒有站）。tb2 還停著時排程把它當停著的車，tb4 讓它
    （SCH_CONFLICT kind=static）；tb2 出發之後兩台都有計畫，scheduler 找對向衝突時兩台都找不到等的站（_head_on_conflict 的 target 是 None），記
    SCH_HEAD_ON_UNRESOLVED、排不開；停車告警（auto_dispatch.yield_traffic_hold，預設開）把有關的車都停住：找不到等的站就停在計畫的第一個路段
    （_hold_robot），期望時長是 traffic_hold_retry_sec（10 秒），名單跟上一則不一樣才記 SCH_TRAFFIC_HOLD（holds 每台寫成 原因/停的那一步/跟誰）。
    adapter 看到停住的那一步是 is_stop，下 creep_speed_pct（0.1%）、記 ADP_STOP_START，超過期望時長重新計時（ADP_STOP_TIMEOUT，計畫上還是停住就馬上
    再開始）；RM 每台記一次 RSM_TRAFFIC_HOLD（停住的車照舊算待避，不判停滯）；supervisor 等了期望時長加 l3_due_margin_ms（1 秒）就重排（SUP_L3_DUE、
    reason=l3_due，每用上一份新的計畫重新計時），每一次名單都一樣（只再記 SCH_HEAD_ON_UNRESOLVED），等超過 wait_long_ms（30 秒）記 SUP_WAIT_LONG。
    推來的是排程的停車告警。
    依據（fih_rmf_system 89104f649，唯讀）：scheduler/spatio_temporal_scheduler.py 的 _find_head_on_conflict、_head_on_conflict、_traffic_hold、
    _hold_robot；scheduler/scheduler_node.py 的 callback（停住的名單變了才記）；adapter/fleet_adapter.py 的 update_target_percentage、_track_stop_state、
    _recover_if_stop_timed_out；supervisor/fleet_monitor.py 的 _track_l3_waits、_finalize_cycle；resource_monitor/resource_ledger.py 的停車告警；
    docs/specs/overview.md 事件目錄；config/tuning.yaml（yield_traffic_hold true、traffic_hold_retry_sec 10、wait_long_ms 30000）。"""
    r = Run(datetime(2026, 12, 4, 9, 30, 0, tzinfo=TZ), 2816)
    background(r, ("tb1", "tb3", "tb5"), 2, 60, names("R", 11), avoid=("13", "15"))
    quiet = max(t for t, *_ in r.changes) + 15.0       # 之後沒有別的車開始走或停下：這一段的重排只跟這兩台有關
    r.line(quiet - 12.0, "info", "task_agent", "待命中：沒有工作（位置 10）", robot="tb2")
    item4, start4 = _dispatch(r, quiet, "tb4", "WP_R81", "15", "22")
    item2, start2 = _dispatch(r, start4 + 9.0, "tb2", "WP_R83", "13", "10")
    held = {"tb2": ("10->4", "Eg_10_to_4", "tb4"), "tb4": ("3->4", "Eg_3_to_4", "tb2")}     # 停在哪個路段、計畫那一步的 id、跟誰
    stop = start2 + 0.81                                # adapter 收到停住的計畫
    tq = stop + 75.0
    dues, d = [], stop + 11.0                           # supervisor：期望時長 10 秒 + 1 秒到期；新的計畫用上之後重新計時
    while d < tq - 5:
        dues.append(d)
        d += 12.0
    state = {"held": False}

    def script(t, now, req):
        if t < start4 or "tb4" not in now:
            return (), (), 0, {}
        if "tb2" not in now:            # tb2 還停在 10：tb4 的路線經過 10，停著的車一律是有計畫的那一台讓
            return ([(t + 0.7, "info", "scheduler", "SCH_CONFLICT", {"robot": "tb4", "resource": "10", "action": "L1", "delay_ms": 60000,
                                                                     "kind": "static", "other": "tb2"})], {"tb4"}, 1, {"tb4": (100.0, "3->4", MAX_MPS, False)})
        recs = [(t + 0.68, "warn", "scheduler", "SCH_HEAD_ON_UNRESOLVED", {"robot": "tb4", "resource": "Eg_4_to_10", "other": "tb2",
                                                                           "other_resource": "Eg_10_to_4"})]
        if state["held"]:               # 重試：名單一樣，不再記 SCH_TRAFFIC_HOLD
            return recs, set(held), 0, {}
        state["held"] = True
        recs.append((t + 0.71, "error", "scheduler", "SCH_TRAFFIC_HOLD", {"robots": sorted(held),
                                                                          "holds": {rb: f"head_on/{h[1]}/{h[2]}" for rb, h in sorted(held.items())},
                                                                          "request": req}))
        return recs, set(held), 0, {rb: (0.1, h[0], 0.0, True) for rb, h in held.items()}

    for rb, (edge, step, other) in sorted(held.items()):
        r.ev(stop, "info", "adapter", "ADP_STOP_START", robot=rb, expected_ms=10000)
        r.ev(stop + 0.3, "error", "resource_monitor", "RSM_TRAFFIC_HOLD", robot=rb, reason="head_on", **{"with": other}, at=edge)
        r.line(stop + 0.5, "info", "task_agent", f"限速 0.1%（{edge}）：停車等候放行", robot=rb)
        k = 1
        while stop + 10.0 * k + 0.05 < tq:              # adapter：超過期望時長重新計時，計畫上還是停住就馬上再開始
            at = stop + 10.0 * k + 0.05
            r.ev(at, "warn", "adapter", "ADP_STOP_TIMEOUT", robot=rb, elapsed_ms=10050, expected_ms=10000)
            r.ev(at + 0.001, "info", "adapter", "ADP_STOP_START", robot=rb, expected_ms=10000)
            if k % 2 == 0:
                r.line(at + 0.3, "info", "task_agent", f"仍在等候放行（{10 * k} 秒，{edge}）", robot=rb)
            k += 1
        for due in dues:
            r.ev(due - 0.002, "info", "supervisor", "SUP_L3_DUE", robot=rb, edge=step, waited_ms=11000, expected_ms=10000)
        r.ev(stop + 30.5, "warn", "supervisor", "SUP_WAIT_LONG", robot=rb, edge=step, waited_ms=30500)
    finish(r, extra=[(due - 0.601, "l3_due") for due in dues], script=script)
    snap = snapshot(r, tq, robots={rb: {"waiting": True} for rb in held},
                    occupancies={rb: [{"robot_id": rb, "kind": "edge", "resource_id": h[0], "edge_ids": [h[0]], "basis": "on_edge", "confirmed": True,
                                       "since": r.wall(stop).timestamp()}] for rb, h in held.items()})
    return r, tq, snap, {
        "question": f"tb2 與 tb4 從 {r.wall(stop).strftime('%H:%M')} 起停著不動，排程發了停車告警，為什麼？要怎麼處理？",
        "robots": ["tb2", "tb4"], "package": "",
        "cause": "tb4 去 15 站、已經在 3->4 上，要經過 4->10；tb2 停在 10 號點待命，收到去 13 站的工作包從 10 出發，要經過 10->4：兩台要對向走同一段單線的路段"
                 "（4 到 10），兩邊在進入這一段之前都沒有站可以等（SCH_HEAD_ON_UNRESOLVED robot=tb4 resource=Eg_4_to_10 other=tb2 other_resource=Eg_10_to_4），"
                 "排程排不開，停車告警把兩台都停住（SCH_TRAFFIC_HOLD holds=tb2:head_on/Eg_10_to_4/tb4,tb4:head_on/Eg_3_to_4/tb2）；之後每 10 秒重試，"
                 "名單都一樣",
        "evidence": ["SCH_HEAD_ON_UNRESOLVED robot=tb4 resource=Eg_4_to_10 other=tb2 other_resource=Eg_10_to_4",
                     "SCH_TRAFFIC_HOLD robots=tb2,tb4 holds=…head_on…", f"DST_TASK_ASSIGNED task={item4} robot=tb4（15）",
                     f"DST_TASK_ASSIGNED task={item2} robot=tb2（13）"],
        "handling": "讓其中一台先讓路：tb2 還在 10、沒進這一段，先取消 tb2 的工作包（或晚一點再派），讓 tb4 先通過 4 到 10，再重送給 tb2；"
                    "長期在 4 到 10 這一段的兩端補一個待避點（地圖），或不要同時派兩個方向走這一段的工作包",
        "keywords": {"robot": [["tb2"], ["tb4"]], "cause": [["對向", "head_on", "迎面", "相向", "對開"],
                                                         ["沒有站", "沒站", "沒有可以等", "無處可等", "找不到等", "等的站", "UNRESOLVED"]],
                     "handling": [["取消", "先讓", "讓路", "退", "晚一點", "重送", "先通過"]]}}


def inc_no_candidate():
    """排查手冊沒寫到的原因：平台經 dispatch_api 送來的 WP_S91 帶了候選名單（tb1、tb5，平台只讓這兩台做），兩台都在充電、還沒充到 resume_pct（80%）。
    自動充電開著時 distribute 不配電量低的車（check_battery：充電中、還沒到 resume_pct 是 charging，記 DST_BATTERY_HOLD）；配車時候選名單扣掉這些車
    就沒有車可以挑，記 DST_ASSIGN_BLOCKED reason=no_candidate（robot 寫候選名單；這筆任務同一個原因只記一次）；在 raw 等超過 threshold_ovp_sec（10 秒）
    進 OverPending（DST_OVERPENDING reason=wait_timeout）、冷卻 10 秒回流（DST_RECOVERED）再等，assign_blocked 回流時不重設、不再記。名單外的 tb2、tb3、
    tb4 有空也不會配。推來的是派不出去（no_candidate）。
    依據（fih_rmf_system 89104f649，唯讀）：distribute/resource_allocator.py 的 check_battery、EVALUATION（候選名單 candidate_robots 扣掉 _battery_hold、
    no_candidate）、REPORT（wait_timeout、DST_RECOVERED）；resource_monitor/resource_ledger.py 的自動充電（RSM_AUTO_CHARGE）；docs/specs/overview.md 的
    去充電流程與事件目錄；config/tuning.yaml（auto_charge、charge_below_pct 30、resume_pct 80、charge_standby_sec 10、threshold_ovp_sec 10、
    threshold_recovery_sec 10）。"""
    r = Run(datetime(2026, 12, 5, 14, 0, 0, tzinfo=TZ), 2817)
    tq = 330.0
    background(r, ("tb2", "tb3", "tb4"), 2, tq - 40, names("S", 11), avoid=("14", "17"))
    for robot, park, charger, t0, pct in (("tb1", "22", "31", 60.0, 29), ("tb5", "24", "32", 118.0, 28)):
        r.line(t0 - 45.0, "info", "battery_monitor", f"電量 {pct + 1}%", robot=robot)
        r.line(t0 - 5.0, "warn", "battery_monitor", f"電量 {pct}%，低電量", robot=robot)
        arrived = charge_trip(r, t0, robot, park, charger, pct, travel=r.rng.uniform(30, 45))
        r.line(arrived + 0.8, "info", "charger", f"到站 {charger}，開始充電（電量 {pct}%）", robot=robot)
        r.ev(arrived + 1.2, "info", "distribute", "DST_BATTERY_HOLD", robot=robot, reason="charging", battery_pct=float(pct))
        k, t = 1, arrived + 60.0
        while t < tq:
            r.line(t, "info", "charger", f"充電中，電量 {pct + 2 * k}%（{charger}）", robot=robot)
            k, t = k + 1, t + 60.0
    pkg, client, stations, cand = "WP_S91", "platform_b", ["14", "17"], ["tb1", "tb5"]
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    t = 236.0
    r.ev(t, "info", "dispatch_api", "API_WP_ACCEPTED", package=pkg, client=client, stations=stations, loop_count=1)
    r.ev(t + 0.05, "info", "orchestrtor", "ORC_PACKAGE_RECEIVED", package=pkg, stations=stations, loop=False, loop_count=None, task_type="regular",
         task_level="normal", assign="")
    receive(r, t + 0.5, item, pkg, stations[0])
    created = t + 0.8
    blocked = t + 2.3
    r.ev(blocked, "info", "distribute", "DST_ASSIGN_BLOCKED", task=item, robot=cand, reason="no_candidate")
    w = created
    while True:                                         # 在 raw 等 10 秒進 OverPending、冷卻 10 秒回流（照 0.5 秒一次的 tick）
        w += 10.0 + 0.5 * r.rng.randrange(1, 3)
        if w >= tq - 1:
            break
        r.ev(w, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
        w += 10.0 + 0.5 * r.rng.randrange(1, 3)
        if w >= tq - 1:
            break
        r.ev(w, "info", "distribute", "DST_RECOVERED", tasks=[item])
    finish(r)
    snap = snapshot(r, tq, robots={rb: {"is_charging": True} for rb in cand},
                    items=[{"item_id": item, "package_id": pkg, "station": stations[0], "robot_id": "", "held": False, "confirmed": False,
                            "stage": "waiting", "requested_at": r.wall(created).timestamp(), "priority": 0}])
    return r, tq, snap, {
        "question": f"平台送來的 {pkg} 從 {r.wall(t).strftime('%H:%M')} 收下到現在一台車都沒派到，為什麼？要怎麼處理？",
        "robots": ["tb1", "tb5"], "package": pkg,
        "cause": f"{pkg} 是平台送來的、帶了候選名單（tb1、tb5），只能派給這兩台；兩台都在充電、還沒充到 80%（resume_pct）：DST_BATTERY_HOLD robot=tb1 "
                 "reason=charging、DST_BATTERY_HOLD robot=tb5 reason=charging——自動充電開著時 distribute 不配電量低的車，候選名單扣掉它們就沒有車可以挑"
                 "（DST_ASSIGN_BLOCKED robot=tb1,tb5 reason=no_candidate），之後在 raw 等太久進 OverPending、冷卻回來再等（DST_OVERPENDING "
                 "reason=wait_timeout）；名單外的 tb2、tb3、tb4 有空也不會配",
        "evidence": [f"DST_ASSIGN_BLOCKED task={item} robot=tb1,tb5 reason=no_candidate", "DST_BATTERY_HOLD robot=tb1 reason=charging",
                     "DST_BATTERY_HOLD robot=tb5 reason=charging", "RSM_AUTO_CHARGE robot=tb1 resource=31", "DST_OVERPENDING reason=wait_timeout"],
        "handling": "等 tb1 或 tb5 充到 80% 就會自動派；急的話請平台把有空的車（tb2、tb3、tb4）加進候選名單重送",
        "keywords": {"robot": [["tb1"], ["tb5"]], "cause": [["充電", "電量"], ["no_candidate", "都不能接", "沒有車可以挑", "扣掉"]],
                     "handling": [["重送", "加進", "加入", "放進"]]}}


def inc_stop_timeout():
    """排查手冊沒寫到的原因：排程要 tb2 在 3 號點待避（L3）、讓 tb3 先過 4 號點（兩台都要經過 4，同一資源；SCH_CONFLICT action=L3），待避站與離開它的那一段
    標 is_stop、期望時長是要等的毫秒（_apply_l3 的 expected_stop_duration_ms）；tb3 在 9->4 上遇到障礙物停了約 18 秒（它自己的 log），比計畫晚到 4。tb2 在
    3 號點等超過期望時長：adapter 重新計時（ADP_STOP_TIMEOUT）；supervisor 等了期望時長加 l3_due_margin_ms 放行重排（SUP_L3_DUE、reason=l3_due），tb3
    還沒過 4，再排一次 L3——一般的 L3 待避一次只送一次到期，之後要等 supervisor 判 tb2 LATE（路段的 t_out 加 late_threshold_ms 5.5 秒、strike 到上限 3）
    才再重排（SUP_STRIKE_LIMIT、reason=strike_limit），那時 tb3 已經過了，沒有 is_stop、放行（ADP_STOP_END）。待避算 waiting、不判停滯；tb3 停不到 30 秒
    （stall_sec），也不判停滯。推來的是 tb2 待避停太久，原因在 tb3。
    依據（fih_rmf_system 89104f649，唯讀）：scheduler/spatio_temporal_scheduler.py 的 L3（待避站與下一段標 is_stop、expected_stop_duration_ms）；
    adapter/fleet_adapter.py 的 _track_stop_state、_recover_if_stop_timed_out（真正解套靠 supervisor 的 LATE strike 重排）；supervisor/fleet_monitor.py
    的 _track_l3_waits（SUP_L3_DUE、SUP_WAIT_LONG）、_detect_anomaly（LATE）、SUP_STRIKE_LIMIT、_finalize_cycle；docs/specs/overview.md 事件目錄；
    config/tuning.yaml（late_threshold_ms 5500、late_strike_limit 3、wait_long_ms 30000、stall_sec 30）。"""
    r = Run(datetime(2026, 12, 6, 10, 0, 0, tzinfo=TZ), 2818)
    background(r, ("tb1", "tb4", "tb5"), 2, 60, names("T", 11), avoid=("15", "16"))
    quiet = max(t for t, *_ in r.changes) + 15.0       # 之後沒有別的車開始走或停下
    item3, start3 = _dispatch(r, quiet, "tb3", "WP_T52", "15", "21")
    item2, start2 = _dispatch(r, start3 + 8.0, "tb2", "WP_T54", "16", "23")
    s = start2 + 14.0                                   # tb2 開到 3 號點，開始待避
    sim = lambda t: r.sim_ms + int(t * 1000)
    due = s + 13.0                                      # 期望 12 秒 + 1 秒：SUP_L3_DUE，放行重排
    strike = [s + 29.6 + k for k in range(3)]           # 重排後的計畫：3->4 的 t_out 是 s+24（再待避 7 秒、走 4 秒），超過 5.5 秒判 LATE，每秒一次
    release = strike[-1] + 0.01                         # strike 到上限的重排
    t_due, t_rel = due - 0.601 + 0.002, release - 0.601 + 0.002
    retimed = s + 31.081                                # 照新的計畫（期望 7 秒）重新計時：s+24.071 開始、s+31.08 再逾時一次、s+31.081 再開始

    def script(t, now, req):
        if "tb2" not in now or t < start2 - 0.01 or t > t_rel + 0.01:
            return (), (), 0, {}
        if t < start2 + 0.01:            # tb2 出發的那一次：兩台都要經過 4，tb2 在 3 號點等 tb3 先過
            return ([(t + 0.68, "info", "scheduler", "SCH_CONFLICT", {"robot": "tb2", "resource": "4", "action": "L3", "delay_ms": 12000,
                                                                      "kind": "same", "other": "tb3"}),
                     (t + 0.81, "info", "adapter", "ADP_STOP_TARGET", {"robot": "tb2", "station": "3", "prev": "", "seq": 1})],
                    {"tb2", "tb3"}, 1, {"tb2": (100.0, "23->3", MAX_MPS, False)})
        if abs(t - t_due) < 0.01:         # L3 到期的重排：tb3 還沒過 4，再排一次
            return ([(t + 0.68, "info", "scheduler", "SCH_CONFLICT", {"robot": "tb2", "resource": "4", "action": "L3", "delay_ms": 7000,
                                                                      "kind": "same", "other": "tb3"})], {"tb2", "tb3"}, 1, {})
        if abs(t - t_rel) < 0.01:         # strike 到上限的重排：tb3 已經過了，沒有 is_stop，放行
            end = t + 0.805
            return ([(end, "info", "adapter", "ADP_STOP_END", {"robot": "tb2", "elapsed_ms": int((end - retimed) * 1000), "expected_ms": 7000}),
                     (t + 0.81, "info", "adapter", "ADP_STOP_TARGET", {"robot": "tb2", "station": "", "prev": "3", "seq": 2})], {"tb2"}, 0, {})
        return (), {"tb2", "tb3"}, 0, {}

    # tb3：在 9->4 上遇到障礙物停了 18.5 秒，比計畫晚到 4
    r.line(s - 6.0, "warn", "nav_monitor", "前方 1.0 m 有障礙物（推車），停車等候（9->4）", robot="tb3")
    r.line(s + 12.5, "info", "nav_monitor", "障礙物移開，繼續前進（9->4）", robot="tb3")
    arrived3 = s + 45.0
    r.ev(arrived3, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot="tb3", resource="15", item=item3)
    r.status(arrived3 + 0.5, "tb3", "RUNNING", "STANDBY")
    r.work["tb3"][0]["arrived"] = arrived3
    r.line(arrived3 + 0.8, "info", "task_agent", f"到站 15（task_id={item3}），開始站點作業", robot="tb3")
    # tb2：開到 3 號點待避
    r.ev(s, "info", "adapter", "ADP_SPEED_CHANGED", robot="tb2", pct=0.1, prev=100.0, edge="3->4", limit_mps=0.0, stop=True)
    r.ev(s + 0.001, "info", "adapter", "ADP_STOP_START", robot="tb2", expected_ms=12000)
    r.line(s + 0.3, "info", "task_agent", "到 3 號點，限速 0.1%（3->4）：待避", robot="tb2")
    r.ev(s + 12.06, "warn", "adapter", "ADP_STOP_TIMEOUT", robot="tb2", elapsed_ms=12060, expected_ms=12000)
    r.ev(s + 12.061, "info", "adapter", "ADP_STOP_START", robot="tb2", expected_ms=12000)
    r.ev(due - 0.002, "info", "supervisor", "SUP_L3_DUE", robot="tb2", edge="Eg_3_to_4", waited_ms=13000, expected_ms=12000)
    r.ev(s + 24.07, "warn", "adapter", "ADP_STOP_TIMEOUT", robot="tb2", elapsed_ms=12009, expected_ms=12000)
    r.ev(s + 24.071, "info", "adapter", "ADP_STOP_START", robot="tb2", expected_ms=7000)
    r.ev(s + 31.08, "warn", "adapter", "ADP_STOP_TIMEOUT", robot="tb2", elapsed_ms=7009, expected_ms=7000)
    r.ev(retimed, "info", "adapter", "ADP_STOP_START", robot="tb2", expected_ms=7000)
    for k, at in enumerate(strike, 1):
        r.ev(at, "warn", "supervisor", "SUP_ANOMALY", robot="tb2", anomaly="LATE", strike=k, node="Eg_3_to_4", target="4", sim_ms=sim(at),
             t_in=sim(s + 20.0), t_out=sim(s + 24.0))
    r.ev(s + 30.4, "warn", "supervisor", "SUP_WAIT_LONG", robot="tb2", edge="Eg_3_to_4", waited_ms=30400)
    r.ev(release - 0.005, "warn", "supervisor", "SUP_STRIKE_LIMIT", robot="tb2", anomaly="LATE", strike=3)
    go = t_rel + 0.8
    r.ev(go + 0.01, "info", "adapter", "ADP_SPEED_CHANGED", robot="tb2", pct=100.0, prev=0.1, edge="3->4", limit_mps=MAX_MPS, stop=False)
    r.line(go + 0.3, "info", "task_agent", "放行，繼續前往 16", robot="tb2")
    tq = s + 55.0
    finish(r, extra=[(t_due, "l3_due"), (t_rel, "strike_limit")], script=script)
    snap = snapshot(r, tq)
    return r, tq, snap, {
        "question": "tb2 在 3 號點待避等了 30 多秒（排程預計 12 秒），為什麼？要怎麼處理？",
        "robots": ["tb2", "tb3"], "package": "WP_T54",
        "cause": "排程要 tb2 在 3 號點待避（L3）、讓 tb3 先過 4 號點（SCH_CONFLICT robot=tb2 resource=4 action=L3 delay_ms=12000 kind=same other=tb3），"
                 "預計等 12 秒；tb3 在 9->4 上遇到障礙物停了約 18 秒（robot_tb3.log：前方有障礙物，停車等候／障礙物移開，繼續前進），比計畫晚到 4，tb2 "
                 "等超過預計的時間（ADP_STOP_TIMEOUT）；L3 到期重排時 tb3 還沒過、再排一次 L3，之後等 supervisor 判 tb2 LATE、strike 到上限重排才放行",
        "evidence": ["SCH_CONFLICT robot=tb2 resource=4 action=L3 … other=tb3", "robot_tb3.log：前方 1.0 m 有障礙物（推車），停車等候（9->4）",
                     "ADP_STOP_TIMEOUT robot=tb2 elapsed_ms=12060 expected_ms=12000", "SUP_STRIKE_LIMIT robot=tb2 anomaly=LATE strike=3"],
        "handling": "到現場清掉 9->4 上擋路的東西（通道上不要堆放物品、人員不要停留）；tb2 已經放行，不用手動處理；常發生的話檢查那一段通道的動線",
        "keywords": {"robot": [["tb2"], ["tb3"]], "cause": [["障礙", "推車"], ["晚", "延遲", "慢", "停了", "停車"]],
                     "handling": [["清掉", "清除", "搬走", "移走", "現場", "動線"]]}}


def inc_charger_taken():
    """排查手冊沒寫到的原因：兩座充電站（31、32）都被充好電、沒有工作的車占著（tb1 在 31、tb5 在 32，都充飽、停止充電），「閒置回待命區」
    （auto_dispatch.idle_return）沒開（預設關），沒有人把它們送走；tb4 做完工作包停在 18 閒置，電量掉到充電門檻（30%）以下，RM 照電量挑一個空著、
    到得了、路線不經過停著的車的充電站——兩座都不是空的，原地等，記 RSM_AUTO_CHARGE_NONE（低於哪個門檻跟上一次不一樣時才記）。閒置回待命區開著時，
    有車挑不到充電站，停在充電站上、電量到 resume_pct 的車才會回待命區讓位。推來的是 tb4 找不到充電站，原因在占著充電站的兩台。
    依據（fih_rmf_system 89104f649，唯讀）：resource_monitor/resource_ledger.py 的自動充電（_charge_candidate、挑空著的充電站、AUTO_CHARGE_NONE、
    閒置回待命區讓位 reason charger）；docs/specs/overview.md 的去充電流程與事件目錄；config/tuning.yaml（auto_charge、idle_return false、
    charge_below_pct 30、resume_pct 80、charge_standby_sec 10）。"""
    r = Run(datetime(2026, 12, 7, 16, 0, 0, tzinfo=TZ), 2819)
    tq = 300.0
    background(r, ("tb2", "tb3"), 2, tq - 40, names("U", 11), avoid=("12", "18", "31", "32"))
    for robot, charger, first, pcts, full in (("tb1", "31", 10.0, (88, 94, 99), 150.0), ("tb5", "32", 25.0, (85, 91, 97), 185.0)):
        for k, pct in enumerate(pcts):
            r.line(first + 60.0 * k, "info", "charger", f"充電中，電量 {pct}%（{charger}）", robot=robot)
        r.line(full, "info", "charger", f"充飽 100%，停止充電（{charger}）", robot=robot)
        t = full + 60.0
        while t < tq:
            r.line(t, "info", "task_agent", f"待命中：沒有工作（位置 {charger}）", robot=robot)
            t += 60.0
    end4 = package(r, 20.0, "tb4", "WP_U05", ["12", "18"], start_at="23")
    low = max(end4 + 30.0, 200.0)
    for k, pct in enumerate((33, 31, 30)):
        r.line(low - 150.0 + 60.0 * k, "info", "battery_monitor", f"電量 {pct}%", robot="tb4")
    r.line(low, "warn", "battery_monitor", "電量 29%，低電量", robot="tb4")
    r.ev(low + 0.5, "warn", "resource_monitor", "RSM_AUTO_CHARGE_NONE", robot="tb4", at="18", battery_pct=29.0, below="low")
    finish(r)
    snap = snapshot(r, tq, robots={rb: {"is_charging": False} for rb in ("tb1", "tb5")},
                    occupancies={rb: [{"robot_id": rb, "kind": "node", "resource_id": ch, "edge_ids": [], "basis": "arrived", "confirmed": True,
                                       "since": r.wall(0).timestamp() - 3600.0}] for rb, ch in (("tb1", "31"), ("tb5", "32"))})
    return r, tq, snap, {
        "question": f"tb4 電量 29%，從 {r.wall(low).strftime('%H:%M')} 起一直沒去充電，為什麼？要怎麼處理？",
        "robots": ["tb4", "tb1", "tb5"], "package": "",
        "cause": "兩座充電站都被占著：tb1 在 31、tb5 在 32，都已經充飽、停止充電（robot_tb1.log、robot_tb5.log：充飽 100%，停止充電），之後沒有工作就一直停在"
                 "充電站上，「閒置回待命區」沒開，沒有人把它們送走；tb4 閒置在 18、電量掉到 29%（低於充電門檻 30%），RM 挑充電站時兩座都不是空的，原地等"
                 "（RSM_AUTO_CHARGE_NONE robot=tb4 at=18 below=low）",
        "evidence": ["RSM_AUTO_CHARGE_NONE robot=tb4 at=18 battery_pct=29 below=low", "robot_tb1.log：充飽 100%，停止充電（31）",
                     "robot_tb5.log：充飽 100%，停止充電（32）", "resources.json：31 號站 occupants tb1、32 號站 occupants tb5"],
        "handling": "把 tb1 或 tb5 從充電站派走（給它工作包，或派去待命位），空出來的充電站 tb4 就挑得到；長期在自動調度分頁打開「閒置回待命區」，"
                    "充好電、沒有工作的車會自己讓出充電站",
        "keywords": {"robot": [["tb4"], ["tb1"], ["tb5"]], "cause": [["充電站", "充電樁", "充電座"], ["占", "佔", "停在", "充飽", "沒有讓", "沒讓"]],
                     "handling": [["派走", "開走", "調走", "派去", "打開"]]}}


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
    # 對向排不開：兩台都沒有站可以等的那一筆（停車告警是推來的那一行，不算）
    "inc16_traffic_hold": [{"file": "*", "all": ["SCH_HEAD_ON_UNRESOLVED", "tb2", "tb4"]}],
    # 候選的兩台都在充電、還沒到 resume_pct
    "inc17_no_candidate": [{"file": "*", "all": ["DST_BATTERY_HOLD", "robot=tb1", "reason=charging"]},
                           {"file": "*", "all": ["DST_BATTERY_HOLD", "robot=tb5", "reason=charging"]}],
    # 讓的那台（tb3）在路上被障礙物擋住、晚到：它自己的 log
    "inc18_stop_timeout": [{"file": "robot_tb3.log", "all": ["障礙物"]}],
    # 占著充電站的兩台：充飽之後沒有工作、停在充電站上
    "inc19_charger_taken": [{"file": "robot_tb1.log", "all": ["充飽"]}, {"file": "robot_tb5.log", "all": ["充飽"]}],
}

INCIDENTS = [("inc01_no_handshake", inc_no_handshake, False), ("inc02_offline_assigned", inc_offline_assigned, False),
             ("inc03_station_occupied", inc_station_occupied, False), ("inc04_confirm_lost", inc_confirm_lost, False),
             ("inc05_robot_fail", inc_robot_fail, False), ("inc06_safety_stop", inc_safety_stop, False),
             ("inc07_unlocated", inc_unlocated, True), ("inc08_map_missing", inc_map_missing, False),
             ("inc09_blocked_by_parked", inc_blocked_by_parked, False), ("inc10_unknown_station", inc_unknown_station, False),
             ("inc11_hold_at_station", inc_hold_at_station, True), ("inc12_battery_out", inc_battery_out, False),
             ("inc13_rm_unresponsive", inc_rm_unresponsive, True), ("inc14_wrong_namespace", inc_wrong_namespace, True),
             ("inc15_restore_off", inc_restore_off, True), ("inc16_traffic_hold", inc_traffic_hold, False),
             ("inc17_no_candidate", inc_no_candidate, False), ("inc18_stop_timeout", inc_stop_timeout, False),
             ("inc19_charger_taken", inc_charger_taken, False)]
# 第 4 件原本是保留組：排查手冊涵蓋了（拿著工作卻待命），改成主要組；保留組另外補第 11 件（手冊沒寫到的原因，2026-12-07 使用者定的）
# 第 12 件（主要組）與第 13～15 件（保留組）2026-12-08 補上：手冊涵蓋的、沒涵蓋的、保留組各 5 件
# 第 16～19 件（主要組，手冊沒涵蓋）2026-12-08 補上：手冊新增三節之後第 2、8、10、12 件變成涵蓋的，沒涵蓋的補回 5 件（照 89104f649 的程式設計）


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
