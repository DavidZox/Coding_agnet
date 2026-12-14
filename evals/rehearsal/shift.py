"""旁觀模式的演練 第二輪（框架討論紀錄第 4 節〈旁觀模式的演練 第二輪〉，待辦 #66）：一段連續的班——5 台車照常做工作包，中間發生幾件事（照第 28 步
模擬資料的做法，每一件有開始、出事、處理或恢復），夾著例行的警告（車隊組成改變、離開車隊的保底速度、充電）與差一點就算出事的狀況。照調度系統
fih_rmf_system（89104f649，只用 git 唯讀地讀）的設計，跟 evals/incidents/incidents.py 同一套寫法（共用它的 Run、工作包、重排、快照）。
資料放在專案外（預設 ~/cah_eval/rehearsal/，不進 repo），答案另外放，agent 讀不到：

- <班>/：toolkit 錄的一整段（rosout.log、events.csv、機器人的 log、錄完那一刻的 resources.json）；resources_at/<毫秒>.json 是每一件推的那一刻的
  GET /api/resources（上線時觸發的程式推的當下去讀；重播照推的時間取，replay.cut）。
- answers/<班>.json：{"incidents": 每一件的標準答案（格式跟 incidents 的一樣，評分用 evals/incidents/run.py 的 judge；trigger 是這一件推的那一個觸發與
  推的內容，follow_ups 是附在這一件的連帶觸發）, "near_misses": 差一點、不該推的}。

    python3 evals/rehearsal/shift.py build [--out <資料夾>]
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "incidents"))
sys.path.insert(0, HERE)
import incidents as inc   # noqa: E402
import replay             # noqa: E402
import triggers           # noqa: E402

OUT = "~/cah_eval/rehearsal"
MARK = ".coding_agnet_rehearsal"          # build 只清掉有這個標記的資料夾（自己產生的）
END = 2400.0                              # 一班 40 分鐘
POOL = ("11", "12", "13", "14", "15")     # 沒出事的車照常做的工作包用這幾站（出事的那幾件另外用 16、17、18）


# ================================================================ 共用的片段
class Floor:
    """沒出事的車照常做工作包：全部的車照時間順序一起排，同一站同一時間只有一台車——在站上閒置的車占著那一站到出發為止；出事的那幾件要用的站
    （r.reserved：[(站, 從, 到)]）快到時，停在那裡的車先開去空的待命位。出事的那一段由那一件自己寫：take 接手（之前不排做不完的工作包）、
    give 交回（接手之後第一次出發的時間當作離開原本那一站）。占著站的時間都記在 r.occ。"""

    def __init__(self, r, nm, starts):
        self.r, self.nm = r, nm
        self.at = {rb: (here, t) for rb, (here, t) in starts.items()}      # 停在哪裡、從什麼時候
        self.free = {rb: t for rb, (here, t) in starts.items()}            # 什麼時候可以再派
        self.hold = {rb: END for rb in starts}                              # 出事的那一件什麼時候接手
        self.taken = {}                                                     # 接手的車 → 接手的時間
        r.occ = []

    def _busy(self, st, a, b, rb):
        return (any(x == st and f < b and a < u for x, f, u in self.r.reserved + self.r.occ)
                or any(s == st and x != rb for x, (s, _) in self.at.items()))

    def park(self, t, rb=None):
        """那時候空著的待命位（沒有車停著、接下來 10 分鐘沒有被佔）。"""
        return next(p for p in inc.PARK if not self._busy(p, t, t + 600, rb))

    def _go(self, rb, t, stations):
        """派一個工作包（照常的兩站一包，或開去待命位）：離開原本那一站記進 r.occ，記下新的位置與可以再派的時間。"""
        here, since = self.at[rb]
        if len(stations) == 1:
            _, start, rec = dispatch(self.r, t, rb, next(self.nm), stations[0], here)
            end, recs = arrive_done(self.r, start + self.r.rng.uniform(20, 35), rb, rec, work=3.0), [rec]
        else:
            end = inc.package(self.r, t, rb, next(self.nm), stations, start_at=here if here in inc.TYPES else None)
            recs = self.r.work[rb][-len(stations):]
        self.r.occ.append((here, since, recs[0]["running"]))
        for k, rec in enumerate(recs[:-1]):
            self.r.occ.append((rec["station"], rec["arrived"], recs[k + 1]["running"]))
        self.at[rb] = (stations[-1], recs[-1]["arrived"])
        self.free[rb] = end + self.r.rng.uniform(8, 35)

    def run(self, until):
        """照時間順序排每一台沒被接手的車到 until（工作包要在它被接手之前做完）；挑不到空站就待著，待著的那一站快被出事的那幾件用到時先開去待命位。"""
        while True:
            cands = sorted((self.free[rb], rb) for rb in self.at if rb not in self.taken and self.free[rb] < min(until, self.hold[rb]))
            if not cands:
                return
            t, rb = cands[0]
            here = self.at[rb][0]
            if t + 200 < min(self.hold[rb], END):
                pairs = [(a, b) for a in POOL for b in POOL if a != b and a != here
                         and not self._busy(a, t, t + 130, rb) and not self._busy(b, t, t + 400, rb)]
                if pairs:
                    self._go(rb, t, list(self.r.rng.choice(pairs)))
                    continue
            if any(x == here and t <= f < t + 300 for x, f, _ in self.r.reserved):
                self._go(rb, t, [self.park(t, rb)])
                continue
            self.free[rb] = t + 30.0

    def take(self, rb, t):
        """出事的那一件接手：回傳這台現在停在哪裡。"""
        self.taken[rb] = t
        return self.at[rb][0]

    def give(self, rb, t, here, hold=END):
        """交回：原本那一站算到接手之後第一次出發（沒有出發就到 t），之後停在 here；hold 是下一次被接手的時間。"""
        start = self.taken.pop(rb)
        old, since = self.at[rb]
        left = min([c[0] for c in self.r.changes if c[1] == rb and c[3] == "RUNNING" and c[0] >= start] or [t])
        self.r.occ.append((old, since, left))
        self.at[rb], self.free[rb], self.hold[rb] = (here, t), t, hold


def dispatch(r, t, robot, pkg, station, here, assign=""):
    """一筆單站的工作包派給 robot（派出 → 收到 → 指派 → 給站 → 授權 → 出發）→ (工作項, 出發的時間, 工作的紀錄)；機器人那一側記收到任務。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station], assign)
    inc.receive(r, t + 0.5, item, pkg, station, assign)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="manual" if assign else "auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
    inc.handshake(r, t + 3.0, item, robot, station)
    start = t + 4.0
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(60, 200)))
    rec = {"item": item, "package": pkg, "station": station, "assigned": t + 2.0, "confirmed": t + 3.5, "running": start, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    r.line(start + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {station}", robot=robot)
    return item, start, rec


def arrive_done(r, t, robot, rec, work=15.0):
    """到站、做完（單站的工作包）→ 做完之後可以再派的時間。"""
    r.ev(t, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=rec["station"], item=rec["item"])
    r.status(t + 0.5, robot, "RUNNING", "STANDBY")
    rec["arrived"] = t
    d = t + work
    r.ev(d, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=rec["item"], robot=robot)
    r.ev(d + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=rec["item"])
    r.ev(d + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=rec["item"], reason="finished")
    r.ev(d + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=rec["item"], robot=robot, package=rec["package"], station=rec["station"], index="1/1")
    r.ev(d + 0.41, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=rec["package"], iterations=1)
    rec["done"] = d
    return d + 0.6


def cancel(r, t, robot, rec, here):
    """網頁取消執行中的工作包：orchestrtor 取消、distribute 放掉這台、RM 收回給站；機器人停在目前的位置。"""
    r.ev(t, "info", "fastapi_resource_bridge", "WEB_PACKAGE_CANCEL", package=rec["package"])
    r.ev(t + 0.05, "info", "orchestrtor", "ORC_PACKAGE_CANCELLED", package=rec["package"])
    r.ev(t + 0.3, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=rec["item"], reason="cancelled")
    r.ev(t + 0.35, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot=robot, resource=rec["station"], item=rec["item"], reason="withdrawn")
    r.line(t + 0.4, "info", "task_agent", f"收到取消（task_id={rec['item']}），停止導航，停在目前的位置（{here}）", robot=robot)
    rec["done"] = t + 0.3


def recovered(r, t, robot, resource, reason, since):
    r.ev(t, "info", "resource_monitor", "RSM_RECOVERED", robot=robot, resource=resource, reason=reason, seconds=round(t - since, 1))


def key(iid, holdout, robots, package, question, cause, evidence, handling, cause_words, handling_words, proof, expect, over=None, **extra):
    """一件的標準答案（跟 incidents 的格式一樣）；expect＝(代碼, 對象, 最早, 最晚)：這一件推的那一個觸發；over＝推的那一刻的快照要另外指定的。"""
    return {"id": iid, "holdout": holdout, "robots": robots, "package": package, "question": question, "cause": cause, "evidence": evidence,
            "handling": handling, "keywords": {"robot": [[rb] for rb in robots], "cause": cause_words, "handling": handling_words}, "proof": proof,
            "expect": expect, "over": over or {}, **extra}


# ================================================================ 每一種事（第 28 步那幾件的做法，加上恢復）
def safety_stop(r, iid, t, robot, here, pkg, station, edge, dist, hold_for):
    """安全停止（第 6 件的做法）：路上保護區有障礙物，HOLD 超過 10 秒判停滯；hold_for 秒後現場清掉、解除，繼續做完。"""
    item, start, rec = dispatch(r, t, robot, pkg, station, here)
    stop = start + r.rng.uniform(18, 26)
    r.line(stop - 0.3, "warn", "safety_monitor", f"安全模式 HOLD：前方保護區偵測到障礙物（{dist} m）", robot=robot)
    r.status(stop, robot, "RUNNING", "SAFETY")
    stalled = stop + 10.2
    r.ev(stalled, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=edge, reason="safety_stopped")
    for k in range(1, int(hold_for // 30) + 1):
        r.line(stop + 30 * k, "warn", "safety_monitor", f"仍在 HOLD（{30 * k} 秒）：前方保護區有障礙物", robot=robot)
    clear = stop + hold_for
    r.line(clear - 0.2, "info", "safety_monitor", "保護區淨空，解除 HOLD", robot=robot)
    r.status(clear, robot, "SAFETY", "RUNNING")
    recovered(r, clear + 0.4, robot, edge, "safety_stopped", stalled)
    end = arrive_done(r, clear + r.rng.uniform(15, 25), robot, rec)
    return end, station, key(
        iid, False, [robot], pkg, f"{robot} 停在路上很久，{pkg} 一直沒完成，原因是什麼？要怎麼處理？",
        f"{robot} 在往 {station} 站的路上進入安全模式（REG_ROBOT_STATUS RUNNING→SAFETY；機器人端 HOLD：前方保護區偵測到障礙物 {dist} m）一直沒解除，"
        f"停著超過 10 秒被判停滯（RSM_STALLED reason=safety_stopped）；{pkg} 在等它",
        [f"REG_ROBOT_STATUS robot={robot} prev=RUNNING next=SAFETY", f"RSM_STALLED robot={robot} resource={edge} reason=safety_stopped",
         f"robot_{robot}.log：安全模式 HOLD（{dist} m）"],
        f"到現場移開 {robot} 前方保護區裡的障礙物（或解除急停），解除之後它會自己繼續",
        [["安全", "SAFETY", "HOLD"], ["障礙", "保護區"]], [["移開", "清除", "排除", "現場", "移走"]],
        [{"file": f"robot_{robot}.log", "all": ["HOLD", f"{dist} m"]}],
        ("RSM_STALLED", robot, stalled - 1, stalled + 1))


def blocked_by_parked(r, iid, t, mover, here_m, parked, here_p, pkgs, release, park):
    """停著的車擋路（第 9 件的做法）：parked 的工作包在半路被網頁取消、停在通道上的 9 號點；mover 的路線經過 9，排程讓停著的車、限速 0%，
    30 秒沒前進判停滯；release 時現場把 parked 派走，mover 放行。回傳 (mover 做完, parked 做完, 答案, finish 的 blocked)。"""
    pkg_p, pkg_m, pkg_next = pkgs
    item_p, start_p, rec_p = dispatch(r, t, parked, pkg_p, "17", here_p)
    cut_at = start_p + 19.0
    cancel(r, cut_at, parked, rec_p, "9")
    r.status(cut_at + 0.6, parked, "RUNNING", "STANDBY")
    k = 1
    while cut_at + 60 * k < release:
        r.line(cut_at + 60 * k, "info", "task_agent", "待命中：沒有工作（位置 9）", robot=parked)
        k += 1
    item_m, start_m, rec_m = dispatch(r, cut_at + 27.0, mover, pkg_m, "13", here_m)
    held = start_m + 12.0
    r.ev(held + 0.1, "info", "adapter", "ADP_SPEED_CHANGED", robot=mover, pct=0.0, prev=100.0, edge="2->9", limit_mps=0.0, stop=False)
    r.line(held + 0.3, "info", "task_agent", "限速 0%（2->9）：等待放行", robot=mover)
    stall = held + 30.4
    r.ev(stall, "warn", "resource_monitor", "RSM_STALLED", robot=mover, resource="2->9", reason="no_progress")
    k = 1
    while held + 60 * k < release:
        r.line(held + 60 * k, "info", "task_agent", f"仍在等待放行（{60 * k} 秒，2->9）", robot=mover)
        k += 1
    # 現場把停著的車派去待命位，擋路的走了、放行
    item_n, start_n, rec_n = dispatch(r, release, parked, pkg_next, park, "9")
    go = start_n + 1.5
    r.ev(go, "info", "adapter", "ADP_SPEED_CHANGED", robot=mover, pct=100.0, prev=0.0, edge="2->9", limit_mps=inc.MAX_MPS, stop=False)
    recovered(r, go + 0.4, mover, "2->9", "no_progress", stall)
    r.line(go + 0.3, "info", "task_agent", "放行，繼續前往 13", robot=mover)
    end_m = arrive_done(r, go + r.rng.uniform(20, 30), mover, rec_m)
    end_p = arrive_done(r, start_n + r.rng.uniform(25, 35), parked, rec_n, work=3.0)
    blocked = {mover: {"from": start_m, "stop": held, "until": start_n,
                       "conflict": {"resource": "9", "action": "L1", "delay_ms": 60000, "kind": "static", "other": parked}}}
    over = {"robots": {mover: {"item_id": item_m, "package_id": pkg_m, "target_station": "13", "item_confirmed": True, "item_stage": "confirmed"},
                       parked: {"activity": "idle"}},
            "occupancies": {parked: [{"robot_id": parked, "kind": "node", "resource_id": "9", "edge_ids": [], "basis": "standby", "confirmed": True,
                                      "since": r.wall(cut_at + 0.6).timestamp()}],
                            mover: [{"robot_id": mover, "kind": "edge", "resource_id": "2->9", "edge_ids": ["2->9"], "basis": "on_edge",
                                     "confirmed": True, "since": r.wall(held).timestamp()}]}}
    return end_m, "13", end_p, park, key(
        iid, False, [mover, parked], pkg_m, f"{mover} 停在 2->9 很久，{pkg_m} 一直沒完成，原因是什麼？要怎麼處理？",
        f"{parked} 的 {pkg_p} 在半路被網頁取消（WEB_PACKAGE_CANCEL、ORC_PACKAGE_CANCELLED、DST_ROBOT_RELEASED robot={parked} reason=cancelled），{parked} 就停在"
        f"通道上的 9 號點（STANDBY、沒有工作，機器人端：收到取消、停在目前的位置）；{mover} 的路線經過 9，排程照規則讓停著的車（SCH_CONFLICT robot={mover} "
        f"kind=static other={parked}），一直被延後、限速 0%，沒前進超過 30 秒判停滯（RSM_STALLED reason=no_progress）",
        [f"WEB_PACKAGE_CANCEL package={pkg_p}", f"DST_ROBOT_RELEASED robot={parked} … reason=cancelled", f"SCH_CONFLICT robot={mover} … kind=static other={parked}",
         f"robot_{parked}.log：收到取消、停在目前的位置（9）"],
        f"把 {parked} 從 9 號點開走（派它去待命位或給它下一個工作包），9 空出來 {mover} 就能通過",
        [[parked], ["取消", "擋", "占", "佔"]], [["開走", "移開", "移走", "調走", "派", "待命位"]],
        [{"file": "*", "all": ["DST_ROBOT_RELEASED", f"robot={parked}", "reason=cancelled"]}, {"file": "*", "all": ["WEB_PACKAGE_CANCEL", pkg_p]},
         {"file": "*", "all": ["ORC_PACKAGE_CANCELLED", pkg_p]}, {"file": f"robot_{parked}.log", "all": ["收到取消"]}],
        ("RSM_STALLED", mover, stall - 1, stall + 1), over), blocked


def offline_wifi(r, iid, t, robot, here, pkg, station, back):
    """離線（第 2 件的做法）：robot 的無線網路斷線、調度端收不到 robot_state；指定給它的工作包一直被擋 → 等太久進冷卻 → 60 秒後被趕出、工作包被扣住
    （一件事碰到好幾條觸發）；back 時網路恢復、重新上線，現場取消扣住的工作包。"""
    r.line(t - 0.8, "warn", "wifi_monitor", "與 AP 斷線（訊號 -86 dBm），重新連線中", robot=robot)
    r.status(t, robot, "STANDBY", "OFFLINE")
    r.ev(t + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=here, reason="offline")
    for k in range(1, int((back - t) // 60) + 1):
        r.line(t + 60 * k, "warn", "wifi_monitor", f"仍未連上 AP（{60 * k} 秒，訊號 -88 dBm）", robot=robot)
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    w = t + 13.0
    inc.send(r, w, pkg, [station], robot)
    inc.receive(r, w + 0.5, item, pkg, station, robot)
    w += 2.0
    evicted = t + 60.0
    r.ev(evicted, "warn", "distribute", "DST_ROBOT_EVICTED", robot=robot, after_sec=60)
    while True:
        if w >= evicted:
            r.ev(w, "warn", "distribute", "DST_TASK_HELD", task=item, robot=robot)
            break
        r.ev(w, "warn", "distribute", "DST_ASSIGN_BLOCKED", task=item, robot=robot, reason="offline")
        w += 10.0
        r.ev(w, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
        w += 10.0
        if w >= evicted:
            r.ev(w, "warn", "distribute", "DST_TASK_HELD", task=item, robot=robot)
            break
        r.ev(w, "info", "distribute", "DST_RECOVERED", tasks=[item])
        w += 0.5
    r.line(back - 0.5, "info", "wifi_monitor", "重新連上 AP（訊號 -61 dBm）", robot=robot)
    r.status(back, robot, "OFFLINE", "STANDBY")
    recovered(r, back + 1.0, robot, here, "offline", t + 0.5)
    r.ev(back + 30.0, "info", "fastapi_resource_bridge", "WEB_PACKAGE_CANCEL", package=pkg)
    r.ev(back + 30.05, "info", "orchestrtor", "ORC_PACKAGE_CANCELLED", package=pkg)
    over = {"robots": {robot: {"online": False, "activity": "stalled", "stall_reason": "offline", "blocked": True, "nearest": here}},
            "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": robot, "held": True, "confirmed": False,
                       "stage": "waiting", "requested_at": r.wall(t + 13.8).timestamp(), "priority": 0}]}
    return back + 40.0, here, key(
        iid, False, [robot], pkg, f"{pkg} 指定給 {robot}，送出到現在都沒有動，查一下原因與建議。",
        f"{robot} 的無線網路斷線（robot_{robot}.log：與 AP 斷線、訊號 -86 dBm），調度端收不到它的 robot_state，判成離線（REG_ROBOT_OFFLINE、"
        f"RSM_STALLED reason=offline）；指定給 {robot} 的 {pkg} 一直被擋（DST_ASSIGN_BLOCKED reason=offline）、等太久進冷卻，60 秒後 {robot} 被趕出"
        f"（DST_ROBOT_EVICTED），工作包被扣住（DST_TASK_HELD）",
        [f"robot_{robot}.log：與 AP 斷線（訊號 -86 dBm）", f"REG_ROBOT_OFFLINE robot={robot}", f"DST_ASSIGN_BLOCKED … robot={robot} reason=offline",
         f"DST_ROBOT_EVICTED robot={robot}", f"DST_TASK_HELD … robot={robot}"],
        f"檢查 {robot} 那一帶的無線網路（AP、訊號），讓它重新連上；或把 {pkg} 改派給別台（取消後重送、不要指定 {robot}）",
        [["無線", "網路", "wifi", "WiFi", "Wi-Fi", "AP", "訊號"]], [["網路", "AP", "訊號", "改派", "別台", "重送"]],
        [{"file": f"robot_{robot}.log", "all": ["斷線"]}],
        ("REG_ROBOT_OFFLINE", robot, t - 1, t + 1), over)


def charging_stay(r, t0, robot, here, charger, pct, until, leave=False, rate=5.0):
    """電量低去充電（第 17 件的做法）：自動充電的流程到充電站、充電中 distribute 不配它（DST_BATTERY_HOLD）；每分鐘 rate%，記到 until
    （leave：充到 resume_pct（80%）就要被派走，之後不再記）。回傳到充電站的時間與到 80% 的時間。"""
    r.line(t0 - 45.0, "info", "battery_monitor", f"電量 {pct + 1}%", robot=robot)
    r.line(t0 - 5.0, "warn", "battery_monitor", f"電量 {pct}%，低電量", robot=robot)
    arrived = inc.charge_trip(r, t0, robot, here, charger, pct, travel=r.rng.uniform(30, 45))
    r.line(arrived + 0.8, "info", "charger", f"到站 {charger}，開始充電（電量 {pct}%）", robot=robot)
    r.ev(arrived + 1.2, "info", "distribute", "DST_BATTERY_HOLD", robot=robot, reason="charging", battery_pct=float(pct))
    k, t, resume = 1, arrived + 60.0, None
    while t < until:
        now = min(100, pct + int(rate * k))
        r.line(t, "info", "charger", f"充電中，電量 {now}%（{charger}）", robot=robot)
        if now >= 80 and resume is None:
            resume = t
            if leave:
                break
        k, t = k + 1, t + 60.0
    return arrived, resume


def _platform_blocked(r, t, cands, pkg, station, until):
    """平台送來、帶候選名單的工作包，候選的車都不能接（distribute.md DST-F27-B69～B71）：DST_ASSIGN_BLOCKED reason=no_candidate 記一次，之後等太久進冷卻、
    冷卻完回到佇列，一直到 until。回傳 (工作項, 收下的時間, 擋下的時間)。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    r.ev(t, "info", "dispatch_api", "API_WP_ACCEPTED", package=pkg, client="platform_b", stations=[station], loop_count=1)
    r.ev(t + 0.05, "info", "orchestrtor", "ORC_PACKAGE_RECEIVED", package=pkg, stations=[station], loop=False, loop_count=None, task_type="regular",
         task_level="normal", assign="")
    inc.receive(r, t + 0.5, item, pkg, station)
    created, blocked = t + 0.8, t + 2.3
    r.ev(blocked, "info", "distribute", "DST_ASSIGN_BLOCKED", task=item, robot=cands, reason="no_candidate")
    w = created
    while True:
        w += 10.0 + 0.5 * r.rng.randrange(1, 3)
        if w >= until - 1:
            break
        r.ev(w, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
        w += 10.0 + 0.5 * r.rng.randrange(1, 3)
        if w >= until - 1:
            break
        r.ev(w, "info", "distribute", "DST_RECOVERED", tasks=[item])
    return item, created, blocked


def no_candidate(r, iid, t, cands, pkg, station, until):
    """候選的車都在充電（第 17 件的做法）：平台送來的工作包帶了候選名單，兩台都在充電、還沒到 resume_pct，派不出去；until 時第一台充到 80%、派給它。
    回傳 (工作項, 答案)。"""
    item, created, blocked = _platform_blocked(r, t, cands, pkg, station, until)
    over = {"robots": {rb: {"is_charging": True} for rb in cands},
            "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": "", "held": False, "confirmed": False, "stage": "waiting",
                       "requested_at": r.wall(created).timestamp(), "priority": 0}]}
    a, b = cands
    return item, key(
        iid, False, list(cands), pkg, f"平台送來的 {pkg} 一台車都沒派到，為什麼？要怎麼處理？",
        f"{pkg} 是平台送來的、帶了候選名單（{a}、{b}），只能派給這兩台；兩台都在充電、還沒充到 80%（resume_pct）：DST_BATTERY_HOLD robot={a} "
        f"reason=charging、DST_BATTERY_HOLD robot={b} reason=charging——自動充電開著時 distribute 不配電量低的車，候選名單扣掉它們就沒有車可以挑"
        f"（DST_ASSIGN_BLOCKED reason=no_candidate）；名單外的車有空也不會配",
        [f"DST_ASSIGN_BLOCKED task={item} robot={a},{b} reason=no_candidate", f"DST_BATTERY_HOLD robot={a} reason=charging",
         f"DST_BATTERY_HOLD robot={b} reason=charging", f"robot_{a}.log、robot_{b}.log：充電中"],
        f"等 {a} 或 {b} 充到 80% 就會自動派；急的話請平台把有空的車加進候選名單重送",
        [["充電", "電量"]], [["等", "重送", "加進", "加入", "放進"]],
        [{"file": "*", "all": ["DST_BATTERY_HOLD", f"robot={a}", "reason=charging"]}, {"file": "*", "all": ["DST_BATTERY_HOLD", f"robot={b}", "reason=charging"]},
         {"file": f"robot_{a}.log", "all": ["充電中"]}, {"file": f"robot_{b}.log", "all": ["充電中"]}],
        ("DST_ASSIGN_BLOCKED", item, blocked - 1, blocked + 1), over)


def taskagent_crash(r, iid, robot, here, crash, t, pkg, station, fixed):
    """TaskAgent 當掉（第 1 件的做法）：重新啟動時 task_agent 讀不到設定檔、process has died；授權沒人回 yes，每 10 秒逾時、冷卻 10 秒、又派回它
    （mode=keep）；fixed 時現場補上設定檔、重新啟動 TaskAgent，下一次授權就通了、做完。"""
    for dt, level, logger, text in ((0.0, "info", "launch", f"All log files can be found below /home/robot/.ros/log/{r.wall(crash).strftime('%Y-%m-%d-%H-%M-%S')}-{robot}"),
                                    (1.8, "info", "robot_state_broadcaster", f"publishing /{robot}/robot_state at 10 Hz"),
                                    (2.09, "error", "task_agent", "Traceback (most recent call last):"),
                                    (2.1, "error", "task_agent", "FileNotFoundError: [Errno 2] No such file or directory: '/home/robot/amr_ws/config/task_agent.yaml'"),
                                    (2.2, "error", "launch", "process has died [pid 3127, exit code 1, cmd '/home/robot/amr_ws/install/amr_base_sw/lib/amr_base_sw/"
                                                             f"task_agent --ros-args -r __ns:=/{robot}'].")):
        r.line(crash + dt, level, logger, text, robot=robot)
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    w, mode, timeouts = t + 2.3, "auto", []
    while True:
        r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode=mode)
        r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
        w += 1.0
        if w >= fixed:
            break
        r.ev(w, "info", "distribute", "DST_AUTH_START", task=item, robot=robot, station=station)
        w += 10.0
        r.ev(w, "warn", "distribute", "DST_AUTH_TIMEOUT", task=item, robot=robot, timeout_sec=10)
        timeouts.append(w)
        r.ev(w + 0.01, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot=robot, resource=station, item=item, reason="expired")
        w += 0.5
        r.ev(w, "warn", "distribute", "DST_OVERPENDING", reason="auth_timeout", tasks=[item], cooldown_sec=10)
        w += 10.0
        r.ev(w, "info", "distribute", "DST_RECOVERED", tasks=[item])
        w += 1.0
        mode = "keep"
    r.line(fixed - 20.0, "info", "task_agent", "設定檔補上，重新啟動 task_agent", robot=robot)
    r.line(fixed - 18.5, "info", "task_agent", "task_agent 啟動完成，等待任務", robot=robot)
    inc.handshake(r, w, item, robot, station)
    start = w + 1.0
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(200, 600)))
    rec = {"item": item, "package": pkg, "station": station, "assigned": w - 1.0, "confirmed": w + 0.5, "running": start, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    end = arrive_done(r, start + r.rng.uniform(30, 45), robot, rec)
    over = {"robots": {robot: {"item_id": item, "package_id": pkg, "target_station": station, "item_stage": "authorizing", "activity": "idle"}},
            "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": robot, "held": True, "confirmed": False,
                       "stage": "authorizing", "requested_at": r.wall(t + 1.3).timestamp(), "priority": 0}]}
    return end, station, key(
        iid, False, [robot], pkg, f"{pkg} 送出到現在都沒有開始，幫我從紀錄查原因，並給處理建議。",
        f"{robot} 的 TaskAgent 重新啟動時當掉（機器人端 task_agent 讀不到設定檔、process has died），沒有回授權的 yes；distribute 每 10 秒授權逾時、"
        f"冷卻 10 秒後又派回 {robot}（mode=keep），{pkg} 一直卡在授權",
        [f"DST_AUTH_TIMEOUT … robot={robot} timeout_sec=10", "DST_OVERPENDING reason=auth_timeout", f"DST_TASK_ASSIGNED … robot={robot} mode=keep",
         f"robot_{robot}.log：task_agent process has died"],
        f"修好 {robot} 的 TaskAgent（補上設定檔）並重新啟動，確認握手有回應；急的話取消 {pkg} 或改派給別台",
        [["TaskAgent", "task_agent"], ["當掉", "沒在跑", "died", "沒有啟動", "沒啟動", "掛掉", "停止", "設定檔"]], [["重新啟動", "重啟", "restart"]],
        [{"file": f"robot_{robot}.log", "all": ["task_agent"]}],
        ("DST_AUTH_TIMEOUT", item, timeouts[1] - 1, timeouts[1] + 1), over)


def confirm_lost(r, iid, t, robot, here, pkg, station, cancel_at, pkg_next):
    """confirm 沒送到（第 4 件的做法）：回了 yes 之後一直等 confirm、還是 standby，30 秒後停滯；300 秒後機器人自己放棄；cancel_at 時現場取消、重送。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
    r.ev(t + 3.0, "info", "distribute", "DST_AUTH_START", task=item, robot=robot, station=station)
    r.ev(t + 3.002, "info", "distribute", "DST_HANDSHAKE", robot=robot, is_authored="yes")
    r.ev(t + 3.5, "info", "distribute", "DST_TASK_CONFIRMED", task=item, robot=robot, station=station)
    r.line(t + 3.01, "info", "task_agent", f"收到 authorize（task_id={item}，station={station}），回 yes，等待 confirm", robot=robot)
    stalled = t + 33.6
    r.ev(stalled, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=here, reason="standby_with_item")
    r.line(t + 303.0, "warn", "task_agent", f"等待 confirm 逾時（300 秒，task_id={item}），回到 IDLE", robot=robot)
    rec = {"item": item, "package": pkg, "station": station, "assigned": t + 2.0, "confirmed": t + 3.5, "running": 1e9, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    r.ev(cancel_at, "info", "fastapi_resource_bridge", "WEB_PACKAGE_CANCEL", package=pkg)
    r.ev(cancel_at + 0.05, "info", "orchestrtor", "ORC_PACKAGE_CANCELLED", package=pkg)
    r.ev(cancel_at + 0.3, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="cancelled")
    recovered(r, cancel_at + 0.6, robot, here, "standby_with_item", stalled)
    rec["done"] = cancel_at + 0.3
    _, start, rec2 = dispatch(r, cancel_at + 6.0, robot, pkg_next, station, here)
    end = arrive_done(r, start + r.rng.uniform(30, 45), robot, rec2)
    over = {"robots": {robot: {"item_id": item, "package_id": pkg, "target_station": station, "item_confirmed": True, "item_stage": "confirmed"}},
            "occupancies": {robot: [{"robot_id": robot, "kind": "node", "resource_id": here, "edge_ids": [], "basis": "arrived", "confirmed": True,
                                     "since": r.wall(t - 60).timestamp()},
                                    {"robot_id": robot, "kind": "node", "resource_id": station, "edge_ids": [], "basis": "order_sent", "confirmed": False,
                                     "since": r.wall(t + 3.5).timestamp()}]}}
    return end, station, key(
        iid, False, [robot], pkg, f"{pkg} 顯示派給 {robot} 了，可是 {robot} 一直沒出發，查一下原因與處理建議。",
        f"confirm 沒送到 {robot}：distribute 送了 confirm（DST_TASK_CONFIRMED），可是 {robot} 回 yes 之後一直在等 confirm、還是 standby（沒有接著的 "
        f"is_authored=no、沒有出發），30 秒後停滯（RSM_STALLED reason=standby_with_item）；調度端以為已經派出去，{pkg} 卡住",
        [f"DST_TASK_CONFIRMED … robot={robot}", f"沒有 DST_HANDSHAKE robot={robot} is_authored=no", f"RSM_STALLED robot={robot} reason=standby_with_item",
         f"robot_{robot}.log：回 yes，等待 confirm"],
        f"取消 {pkg} 的這個工作項讓它重派（confirm 只送一次、不會重送）；檢查調度端到 {robot} 的通訊（網路、QoS）",
        [["confirm"], ["沒收到", "遺失", "沒送到", "沒有收到", "掉了", "在等", "等待"]], [["取消", "重派", "重新派", "重送"]],
        [{"file": f"robot_{robot}.log", "all": ["confirm"]}],
        ("RSM_STALLED", robot, stalled - 1, stalled + 1), over)


def stop_timeout(r, iid, t, waiter, here_w, late, here_l, pkgs):
    """待避停太久（第 18 件的做法）：排程要 waiter 在 3 號點待避（L3）、讓 late 先過 4 號點；late 在 9->4 上遇到障礙物停了約 18 秒，比計畫晚到，
    waiter 等超過期望時長（ADP_STOP_TIMEOUT）；L3 到期重排時 late 還沒過、再排一次，之後 strike 到上限重排才放行。回傳 (兩台做完的時間與位置, 答案,
    finish 的 extra 與 script)。"""
    pkg_l, pkg_w = pkgs
    _, start_l, rec_l = dispatch(r, t, late, pkg_l, "15", here_l)
    _, start_w, rec_w = dispatch(r, start_l + 8.0, waiter, pkg_w, "16", here_w)
    s = start_w + 14.0
    sim = lambda x: r.sim_ms + int(x * 1000)
    due = s + 13.0
    strike = [s + 29.6 + k for k in range(3)]
    release = strike[-1] + 0.01
    t_due, t_rel = due - 0.601 + 0.002, release - 0.601 + 0.002
    retimed = s + 31.081

    def script(at, now, req):
        if waiter not in now or at < start_w - 0.01 or at > t_rel + 0.01:
            return (), (), 0, {}
        if at < start_w + 0.01:
            return ([(at + 0.68, "info", "scheduler", "SCH_CONFLICT", {"robot": waiter, "resource": "4", "action": "L3", "delay_ms": 12000, "kind": "same",
                                                                       "other": late}),
                     (at + 0.81, "info", "adapter", "ADP_STOP_TARGET", {"robot": waiter, "station": "3", "prev": "", "seq": 1})],
                    {waiter, late}, 1, {waiter: (100.0, f"{here_w}->3", inc.MAX_MPS, False)})
        if abs(at - t_due) < 0.01:
            return ([(at + 0.68, "info", "scheduler", "SCH_CONFLICT", {"robot": waiter, "resource": "4", "action": "L3", "delay_ms": 7000, "kind": "same",
                                                                       "other": late})], {waiter, late}, 1, {})
        if abs(at - t_rel) < 0.01:
            end = at + 0.805
            return ([(end, "info", "adapter", "ADP_STOP_END", {"robot": waiter, "elapsed_ms": int((end - retimed) * 1000), "expected_ms": 7000}),
                     (at + 0.81, "info", "adapter", "ADP_STOP_TARGET", {"robot": waiter, "station": "", "prev": "3", "seq": 2})], {waiter}, 0, {})
        return (), {waiter, late}, 0, {}

    r.line(s - 6.0, "warn", "nav_monitor", "前方 1.0 m 有障礙物（推車），停車等候（9->4）", robot=late)
    r.line(s + 12.5, "info", "nav_monitor", "障礙物移開，繼續前進（9->4）", robot=late)
    end_l = arrive_done(r, s + 45.0, late, rec_l)
    r.ev(s, "info", "adapter", "ADP_SPEED_CHANGED", robot=waiter, pct=0.1, prev=100.0, edge="3->4", limit_mps=0.0, stop=True)
    r.ev(s + 0.001, "info", "adapter", "ADP_STOP_START", robot=waiter, expected_ms=12000)
    r.line(s + 0.3, "info", "task_agent", "到 3 號點，限速 0.1%（3->4）：待避", robot=waiter)
    first = s + 12.06
    r.ev(first, "warn", "adapter", "ADP_STOP_TIMEOUT", robot=waiter, elapsed_ms=12060, expected_ms=12000)
    r.ev(s + 12.061, "info", "adapter", "ADP_STOP_START", robot=waiter, expected_ms=12000)
    r.ev(due - 0.002, "info", "supervisor", "SUP_L3_DUE", robot=waiter, edge="Eg_3_to_4", waited_ms=13000, expected_ms=12000)
    r.ev(s + 24.07, "warn", "adapter", "ADP_STOP_TIMEOUT", robot=waiter, elapsed_ms=12009, expected_ms=12000)
    r.ev(s + 24.071, "info", "adapter", "ADP_STOP_START", robot=waiter, expected_ms=7000)
    r.ev(s + 31.08, "warn", "adapter", "ADP_STOP_TIMEOUT", robot=waiter, elapsed_ms=7009, expected_ms=7000)
    r.ev(retimed, "info", "adapter", "ADP_STOP_START", robot=waiter, expected_ms=7000)
    for k, at in enumerate(strike, 1):
        r.ev(at, "warn", "supervisor", "SUP_ANOMALY", robot=waiter, anomaly="LATE", strike=k, node="Eg_3_to_4", target="4", sim_ms=sim(at),
             t_in=sim(s + 20.0), t_out=sim(s + 24.0))
    r.ev(s + 30.4, "warn", "supervisor", "SUP_WAIT_LONG", robot=waiter, edge="Eg_3_to_4", waited_ms=30400)
    r.ev(release - 0.005, "warn", "supervisor", "SUP_STRIKE_LIMIT", robot=waiter, anomaly="LATE", strike=3)
    go = t_rel + 0.8
    r.ev(go + 0.01, "info", "adapter", "ADP_SPEED_CHANGED", robot=waiter, pct=100.0, prev=0.1, edge="3->4", limit_mps=inc.MAX_MPS, stop=False)
    r.line(go + 0.3, "info", "task_agent", "放行，繼續前往 16", robot=waiter)
    end_w = arrive_done(r, go + r.rng.uniform(20, 28), waiter, rec_w)
    return (end_w, "16", end_l, "15"), key(
        iid, False, [waiter, late], pkg_w, f"{waiter} 在 3 號點待避等了 30 多秒（排程預計 12 秒），為什麼？要怎麼處理？",
        f"排程要 {waiter} 在 3 號點待避（L3）、讓 {late} 先過 4 號點（SCH_CONFLICT robot={waiter} resource=4 action=L3 delay_ms=12000 kind=same other={late}），"
        f"預計等 12 秒；{late} 在 9->4 上遇到障礙物停了約 18 秒（robot_{late}.log：前方有障礙物，停車等候／障礙物移開，繼續前進），比計畫晚到 4，{waiter} "
        f"等超過預計的時間（ADP_STOP_TIMEOUT）；L3 到期重排時 {late} 還沒過、再排一次 L3，之後等 supervisor 判 {waiter} LATE、strike 到上限重排才放行",
        [f"SCH_CONFLICT robot={waiter} resource=4 action=L3 … other={late}", f"robot_{late}.log：前方 1.0 m 有障礙物（推車），停車等候（9->4）",
         f"ADP_STOP_TIMEOUT robot={waiter} elapsed_ms=12060 expected_ms=12000", f"SUP_STRIKE_LIMIT robot={waiter} anomaly=LATE strike=3"],
        f"到現場清掉 9->4 上擋路的東西（通道上不要堆放物品、人員不要停留）；{waiter} 已經放行，不用手動處理；常發生的話檢查那一段通道的動線",
        [["障礙", "推車"], ["晚", "延遲", "慢", "停了", "停車"]], [["清掉", "清除", "搬走", "移走", "現場", "動線"]],
        [{"file": f"robot_{late}.log", "all": ["障礙物"]}],
        ("ADP_STOP_TIMEOUT", waiter, first - 1, first + 1)), [(t_due, "l3_due"), (t_rel, "strike_limit")], script


def hold_at_station(r, iid, holder, here_h, queued, here_q, pkgs, t):
    """暫停派遣占著站（第 11 件那一種，保留組）：holder 在 14 站作業時被網頁暫停派遣（遙控交接），執行中的工作包停在這一站等處置，一直占著 14；
    queued 的工作包第一站也是 14，排在後面，每綁 60 秒被放掉（station_wait）再重派——推來的是 queued，原因在 holder。這一班沒處理到結束。"""
    pkg_h, pkg_q = pkgs
    item_h, start_h, rec_h = dispatch(r, t, holder, pkg_h, "14", here_h)
    arrived = start_h + r.rng.uniform(32, 40)
    r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=holder, resource="14", item=item_h)
    r.status(arrived + 0.5, holder, "RUNNING", "STANDBY")
    rec_h["arrived"] = arrived
    r.line(arrived + 0.8, "info", "task_agent", f"到站 14（task_id={item_h}），開始站點作業", robot=holder)
    hold = arrived + 20.0
    r.ev(hold, "info", "fastapi_resource_bridge", "WEB_DISPATCH_HOLD", robot=holder, actor="operator", role="admin",
         request_id=f"{r.rng.getrandbits(32):08x}", status=200, reason="遙控交接", error=None)
    r.ev(hold + 0.3, "warn", "orchestrtor", "ORC_HOLD_PAUSED", package=pkg_h, item=item_h, robot=holder, station_id="14", step="")
    item_q = r.item_id(pkg_q, 0, 1, f"{r.rng.getrandbits(32):08x}")
    w = hold + 10.0
    inc.send(r, w, pkg_q, ["14", "18"])
    inc.receive(r, w + 0.5, item_q, pkg_q, "14")
    w += 2.0
    first = None
    while w < END - 70:
        r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item_q, robot=queued, mode="auto")
        r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot=queued, resource="14", robots=[holder], item=item_q, position=1)
        r.ev(w + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item_q, robot=queued, station="14", position=1, blockers=[holder])
        w += 60.5
        r.ev(w, "info", "distribute", "DST_ROBOT_RELEASED", robot=queued, task=item_q, reason="station_wait")
        first = first or w
        w += r.rng.uniform(3, 8)
    over = {"robots": {holder: {"item_id": item_h, "package_id": pkg_h, "target_station": "14", "item_confirmed": True, "item_stage": "confirmed",
                                "activity": "working", "held": True, "hold_reason": "遙控交接", "hold_operator": "operator",
                                "hold_since": r.wall(hold).timestamp(), "hold_stopped": True},
                       queued: {"item_id": item_q, "package_id": pkg_q, "target_station": "14", "item_stage": "waiting", "waiting": True, "activity": "idle"}},
            "stations": {"14": {"occupants": [holder], "users": [holder], "granted": [holder], "queue": [queued]}}}
    return key(
        iid, True, [holder, queued], pkg_q, f"{pkg_q} 卡在 14 站前面進不去，為什麼？要怎麼處理？",
        f"{holder} 在 14 站作業時被網頁暫停派遣（遙控交接，WEB_DISPATCH_HOLD robot={holder}），{pkg_h} 停在 14 站等處置（ORC_HOLD_PAUSED），{holder} 一直佔著 14；"
        f"{queued} 的 {pkg_q} 排在後面（RSM_STATION_QUEUED、DST_STATION_WAIT blockers={holder}），每綁 60 秒被放掉（station_wait）再重派",
        [f"WEB_DISPATCH_HOLD robot={holder} … status=200", f"ORC_HOLD_PAUSED package={pkg_h} … robot={holder} station_id=14",
         f"DST_STATION_WAIT … blockers={holder}", f"DST_ROBOT_RELEASED robot={queued} … reason=station_wait"],
        f"解除 {holder} 的暫停派遣，或在網頁處置停在 14 站的 {pkg_h}（重試、略過或中止），14 站空出來 {pkg_q} 才進得去",
        [["暫停", "hold", "遙控"], ["佔", "占", "擋"]], [["解除", "恢復", "略過", "中止", "取消"]],
        [{"file": "*", "all": ["WEB_DISPATCH_HOLD", f"robot={holder}"]}, {"file": "*", "all": ["ORC_HOLD_PAUSED", f"robot={holder}"]}],
        ("DST_ROBOT_RELEASED", queued, first - 1, first + 1), over)


def charger_taken(r, iid, robot, here, low, sitters):
    """充電站被充飽的車占著（第 19 件的做法）：sitters 從這一班開始前就停在兩座充電站上，充飽、停止充電，沒有工作、「閒置回待命區」沒開；robot 閒置、
    電量掉到充電門檻以下，兩座都不是空的，原地等（RSM_AUTO_CHARGE_NONE）。"""
    for k, pct in enumerate((33, 31, 30)):
        r.line(low - 150.0 + 60.0 * k, "info", "battery_monitor", f"電量 {pct}%", robot=robot)
    r.line(low, "warn", "battery_monitor", "電量 29%，低電量", robot=robot)
    none_at = low + 0.5
    r.ev(none_at, "warn", "resource_monitor", "RSM_AUTO_CHARGE_NONE", robot=robot, at=here, battery_pct=29.0, below="low")
    (a, ca), (b, cb) = sitters
    return key(
        iid, False, [robot, a, b], "", f"{robot} 電量 29%，一直沒去充電，為什麼？要怎麼處理？",
        f"兩座充電站都被占著：{a} 在 {ca}、{b} 在 {cb}，都已經充飽、停止充電（robot_{a}.log、robot_{b}.log：充飽 100%，停止充電），之後沒有工作就一直停在"
        f"充電站上，「閒置回待命區」沒開，沒有人把它們送走；{robot} 閒置在 {here}、電量掉到 29%（低於充電門檻 30%），RM 挑充電站時兩座都不是空的，原地等"
        f"（RSM_AUTO_CHARGE_NONE robot={robot} at={here} below=low）",
        [f"RSM_AUTO_CHARGE_NONE robot={robot} at={here} battery_pct=29 below=low", f"robot_{a}.log：充飽 100%，停止充電（{ca}）",
         f"robot_{b}.log：充飽 100%，停止充電（{cb}）", f"resources.json：{ca} 號站 occupants {a}、{cb} 號站 occupants {b}"],
        f"把 {a} 或 {b} 從充電站派走（給它工作包，或派去待命位），空出來的充電站 {robot} 就挑得到；長期在自動調度分頁打開「閒置回待命區」，"
        f"充好電、沒有工作的車會自己讓出充電站",
        [["充電站", "充電樁", "充電座"], ["占", "佔", "充飽", "沒有讓", "沒讓", "閒置"]], [["派走", "開走", "調走", "派去", "打開"]],
        [{"file": f"robot_{a}.log", "all": ["充飽"]}, {"file": f"robot_{b}.log", "all": ["充飽"]}],
        ("RSM_AUTO_CHARGE_NONE", robot, none_at - 1, none_at + 1))


# ================================================================ 第三班的事：觸發的種類跟前兩班一樣，原因是沒看過的（照 fih_rmf_system 701a1774b 的設計文件、
# amr_base_sw 的 task_agent.py，都只讀）
ZONE = {"area_id": "Z1", "name": "17-18 死巷", "capacity": 1, "node_ids": ["40", "17", "18"], "edge_ids": ["40->17", "40->18"]}   # 交通管制區：入口 40


def gate_down(r, iid, robot, here, boot, t, pkg, station, fixed):
    """車上的安全控制沒起來：robot 在 boot 重新啟動，safety_motion_controller 一啟動就結束（exit code -11）；TaskAgent 收不到 /system/safety_gate_status，
    safety mode 停在 UNKNOWN，不受理新任務、不回 yes（task_agent.py 的 _reject_if_motion_blocked：只寫一行警告，每 5 秒最多一行；ResourceAllocator
    照它的機制重送）；distribute 每 10 秒授權逾時、冷卻 10 秒後又派回它（mode=keep）。fixed 之後的那一次冷卻裡現場重新啟動 safety_motion_controller，
    下一次授權就受理、做完。TaskAgent 本身有在跑——跟 TaskAgent 當掉（taskagent_crash）不同，原因寫在它拒絕的那一行。"""
    for dt, level, logger, text in ((0.0, "info", "launch", f"All log files can be found below /home/robot/.ros/log/{r.wall(boot).strftime('%Y-%m-%d-%H-%M-%S')}-{robot}"),
                                    (1.8, "info", "robot_state_broadcaster", f"publishing /{robot}/robot_state at 10 Hz"),
                                    (2.3, "error", "launch", "process has died [pid 2214, exit code -11, cmd '/home/robot/amr_ws/install/amr_base_sw/lib/amr_base_sw/"
                                                             f"safety_motion_controller --ros-args -r __ns:=/{robot}']."),
                                    (2.6, "info", "task_agent", "task_agent 啟動完成，等待任務")):
        r.line(boot + dt, level, logger, text, robot=robot)
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    refuse = f"⛔ [allocator_status(authorize:{item})] safety mode=UNKNOWN（還沒收到 /system/safety_gate_status），車子不能動，不接受新任務"
    w, mode, timeouts = t + 2.3, "auto", []
    while True:
        r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode=mode)
        r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
        w += 1.0
        if w >= fixed:
            break
        r.ev(w, "info", "distribute", "DST_AUTH_START", task=item, robot=robot, station=station)
        r.line(w + 0.01, "warn", "task_agent", refuse, robot=robot)
        r.line(w + 5.01, "warn", "task_agent", refuse, robot=robot)
        w += 10.0
        r.ev(w, "warn", "distribute", "DST_AUTH_TIMEOUT", task=item, robot=robot, timeout_sec=10)
        timeouts.append(w)
        r.ev(w + 0.01, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot=robot, resource=station, item=item, reason="expired")
        w += 0.5
        r.ev(w, "warn", "distribute", "DST_OVERPENDING", reason="auth_timeout", tasks=[item], cooldown_sec=10)
        w += 10.0
        r.ev(w, "info", "distribute", "DST_RECOVERED", tasks=[item])
        w += 1.0
        mode = "keep"
    up = w - 6.0                                                     # 最後一次冷卻裡（沒有在授權）
    r.line(up, "info", "safety_motion_controller", "safety_motion_controller 啟動，開始發布 /system/safety_gate_status", robot=robot)
    r.line(up + 0.2, "info", "task_agent", "🛡️ [safety] UNKNOWN → NORMAL（gate=NORMAL, ratio=1.00, reasons=[], reaction=''；任務狀態 IDLE）", robot=robot)
    inc.handshake(r, w, item, robot, station)
    start = w + 1.0
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=round(start - boot, 1))
    rec = {"item": item, "package": pkg, "station": station, "assigned": w - 1.0, "confirmed": w + 0.5, "running": start, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    r.line(start + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {station}", robot=robot)
    end = arrive_done(r, start + r.rng.uniform(30, 45), robot, rec)
    over = {"robots": {robot: {"item_id": item, "package_id": pkg, "target_station": station, "item_stage": "authorizing", "activity": "idle"}},
            "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": robot, "held": True, "confirmed": False,
                       "stage": "authorizing", "requested_at": r.wall(t + 1.3).timestamp(), "priority": 0}]}
    return end, station, key(
        iid, False, [robot], pkg, f"{pkg} 送出到現在都沒有開始，幫我從紀錄查原因，並給處理建議。",
        f"{robot} 的 safety_motion_controller（安全控制，唯一發 /cmd_vel 的 node）在開班重新啟動時就結束了（robot_{robot}.log：process has died，"
        f"exit code -11），TaskAgent 一直收不到 /system/safety_gate_status，safety mode 停在 UNKNOWN，不接受新任務、不回 yes（它的 log 寫了拒絕的原因，"
        f"TaskAgent 本身有在跑）；distribute 每 10 秒授權逾時、冷卻 10 秒後又派回 {robot}（mode=keep），{pkg} 一直卡在授權",
        [f"robot_{robot}.log：safety_motion_controller process has died（exit code -11）",
         f"robot_{robot}.log：safety mode=UNKNOWN（還沒收到 /system/safety_gate_status），車子不能動，不接受新任務",
         f"DST_AUTH_TIMEOUT … robot={robot} timeout_sec=10", f"DST_TASK_ASSIGNED … robot={robot} mode=keep"],
        f"在 {robot} 上重新啟動 safety_motion_controller（查它為什麼一啟動就結束），TaskAgent 收到安全狀態之後就會接任務；急的話取消 {pkg} 或改派給別台",
        [["safety_motion_controller", "安全控制", "safety_gate", "安全狀態", "safety mode"], ["UNKNOWN", "沒收到", "收不到", "died", "沒在跑", "沒起來",
                                                                                         "沒有啟動", "沒啟動", "結束", "當掉"]],
        [["重新啟動", "重啟", "restart"]],
        [{"file": f"robot_{robot}.log", "all": ["UNKNOWN", "safety_gate_status"]}, {"file": f"robot_{robot}.log", "all": ["safety_motion_controller", "died"]}],
        ("DST_AUTH_TIMEOUT", item, timeouts[1] - 1, timeouts[1] + 1), over)


def zone_full(r, iid, inside, here_i, waiter, here_w, pkgs, t, t_w, until, park):
    """交通管制區滿了：inside 在死巷（ZONE，容量 1）裡的 18 站作業，等人員按完成等很久；waiter 的工作包要去同一區的 17 站——17 站空著，可是區裡的車
    加上持有區裡站點的已經到容量，RM 不核准（resource_monitor.md 的交通管制區進場 capacity：記 RSM_ZONE_WAIT、留在站的佇列，RSM_STATION_QUEUED 與
    RSM_ZONE_WAIT 都只在第一次記），waiter 綁著等（DST_STATION_WAIT，每綁一次記一次），每綁 60 秒被放掉（station_wait）再重派；until 時 inside 做完、
    開去待命位 park，出了死巷 waiter 才拿到 17。回傳 ((inside 停好, waiter 做完), 答案)。"""
    pkg_i, pkg_w, pkg_p = pkgs
    _, start_i, rec_i = dispatch(r, t, inside, pkg_i, "18", here_i)
    arrived = start_i + r.rng.uniform(30, 36)
    r.line(arrived + 0.8, "info", "task_agent", f"到站 18（task_id={rec_i['item']}），開始站點作業", robot=inside)
    k = 1
    while arrived + 60 * k < until - 5:
        r.line(arrived + 60 * k, "info", "task_agent", f"等待人員按下 18 站的完成鈕（已等 {60 * k} 秒）", robot=inside)
        k += 1
    done_i = arrive_done(r, arrived, inside, rec_i, work=until - arrived)
    _, left, rec_p = dispatch(r, done_i + 1.0, inside, pkg_p, park, "18")
    out = left + 6.0                                                 # 出了死巷（過了入口 40）
    end_i = arrive_done(r, left + r.rng.uniform(22, 30), inside, rec_p, work=3.0)
    item = r.item_id(pkg_w, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t_w, pkg_w, ["17"])
    inc.receive(r, t_w + 0.5, item, pkg_w, "17")
    w, first = t_w + 2.3, None
    r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot=waiter, resource="17", robots=[inside], item=item, position=1)
    r.ev(w + 0.06, "info", "resource_monitor", "RSM_ZONE_WAIT", robot=waiter, resource=ZONE["area_id"], robots=[inside], item=item, reason="capacity")
    while True:
        r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=waiter, mode="auto")
        if w >= out:                                                 # 放掉的那幾秒 inside 出來了：這一次指派就核准
            granted = w + 0.05
            break
        r.ev(w + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item, robot=waiter, station="17", position=1, blockers=[inside])
        if w + 60.5 > out:
            granted = out
            break
        w += 60.5
        r.ev(w, "info", "distribute", "DST_ROBOT_RELEASED", robot=waiter, task=item, reason="station_wait")
        first = first or w
        w += r.rng.uniform(3, 8)
    r.ev(granted, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=waiter, resource="17", item=item, waited_sec=round(granted - t_w - 2.35, 1),
         reason="free")
    inc.handshake(r, granted + 1.0, item, waiter, "17")
    start_w = granted + 2.0
    r.status(start_w, waiter, "STANDBY", "RUNNING")
    if here_w in inc.TYPES:
        r.ev(start_w + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=waiter, resource=here_w, seconds=round(start_w - t_w, 1))
    rec = {"item": item, "package": pkg_w, "station": "17", "assigned": w, "confirmed": granted + 1.5, "running": start_w, "done": 1e9}
    r.work.setdefault(waiter, []).append(rec)
    r.line(start_w + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 17", robot=waiter)
    end_w = arrive_done(r, start_w + r.rng.uniform(25, 35), waiter, rec)
    z = ZONE["area_id"]
    over = {"robots": {waiter: {"item_id": item, "package_id": pkg_w, "target_station": "17", "item_stage": "waiting", "waiting": True, "activity": "idle"}},
            "stations": {"17": {"occupants": [], "users": [waiter], "granted": [], "queue": [waiter]}},
            "items": [{"item_id": item, "package_id": pkg_w, "station": "17", "robot_id": waiter, "held": False, "confirmed": False, "stage": "waiting",
                       "requested_at": r.wall(t_w + 2.3).timestamp(), "priority": 0}]}
    return (end_i, end_w), key(
        iid, False, [waiter, inside], pkg_w, f"{waiter} 的 {pkg_w} 要去 17 站，17 站空著卻一直進不去，為什麼？要怎麼處理？",
        f"17 站在交通管制區「{ZONE['name']}」（{z}，容量 1）裡；{inside} 在同一區的 18 站作業、一直沒離開（robot_{inside}.log：等待人員按下 18 站的"
        f"完成鈕），區裡已經滿了，RM 不核准 {waiter} 進 17（RSM_ZONE_WAIT robot={waiter} resource={z} robots={inside} reason=capacity），"
        f"{waiter} 在站外等（DST_STATION_WAIT blockers={inside}），每綁 60 秒被放掉（station_wait）再重派",
        [f"RSM_ZONE_WAIT robot={waiter} resource={z} robots={inside} … reason=capacity", f"DST_STATION_WAIT … station=17 … blockers={inside}",
         f"resources.json：areas 的 {z} 容量 1、裡面的車 {inside}", f"robot_{inside}.log：等待人員按下 18 站的完成鈕"],
        f"請 18 站的人員完成作業、按下完成鈕，{inside} 離開死巷之後 {waiter} 就會被核准進 17；常發生的話，把 17、18 的工作錯開，或檢討這一區的容量",
        [["交通管制區", "管制區", "死巷", z, "zone", "區域"], ["滿", "容量", "capacity", "只能一台", "只能進一台", "只能有一台"]],
        [["完成", "按下", "催", "錯開"]],
        [{"file": "*", "all": ["RSM_ZONE_WAIT", f"robot={waiter}", "reason=capacity"]}, {"file": f"robot_{inside}.log", "all": ["等待人員"]}],
        ("DST_ROBOT_RELEASED", waiter, first - 1, first + 1), over)


def hold_robot(r, t, robot, reason, operator):
    """暫停派遣（名冊的「暫停派遣」經 dispatch_api 送出：RM 收下 → dispatch_api 回 held → 網頁記 200 → distribute 下一次同步讀到暫停的車）。"""
    r.ev(t, "info", "resource_monitor", "RSM_DISPATCH_HOLD", robot=robot, reason=reason, operator=operator)
    r.ev(t + 0.01, "info", "dispatch_api", "API_DISPATCH_HOLD", robot=robot, reason=reason, operator=operator, result="held")
    r.ev(t + 0.03, "info", "fastapi_resource_bridge", "WEB_DISPATCH_HOLD", robot=robot, actor=operator, role="admin",
         request_id=f"{r.rng.getrandbits(32):08x}", status=200, reason=reason, error=None)
    r.ev(t + 0.9, "info", "distribute", "DST_HELD_ROBOTS", robots=[robot])


def release_robot(r, t, robot, operator, since):
    """恢復派遣（同上：名冊的「恢復派遣」）。"""
    r.ev(t, "info", "resource_monitor", "RSM_DISPATCH_RELEASE", robot=robot, operator=operator, held_sec=round(t - since, 1))
    r.ev(t + 0.01, "info", "dispatch_api", "API_DISPATCH_RELEASE", robot=robot, operator=operator, result="released")
    r.ev(t + 0.03, "info", "fastapi_resource_bridge", "WEB_DISPATCH_RELEASE", robot=robot, actor=operator, role="admin",
         request_id=f"{r.rng.getrandbits(32):08x}", status=200, error=None)
    r.ev(t + 0.9, "info", "distribute", "DST_HELD_ROBOTS", robots=[])


def held_candidate(r, iid, t, cand, pkg, station, until, hold_at, reason, operator):
    """候選名單只有一台、那台被暫停派遣：平台送來的工作包的候選名單只有 cand，cand 從 hold_at 起暫停派遣（hold_robot），distribute 不配新的工作給它，
    名單扣掉它就沒有車可以挑（DST_ASSIGN_BLOCKED reason=no_candidate）；until 時恢復派遣（由班自己記）。回傳 (工作項, 答案)。"""
    item, created, blocked = _platform_blocked(r, t, [cand], pkg, station, until)
    over = {"robots": {cand: {"held": True, "hold_reason": reason, "hold_operator": operator, "hold_since": r.wall(hold_at).timestamp(), "hold_stopped": True}},
            "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": "", "held": False, "confirmed": False, "stage": "waiting",
                       "requested_at": r.wall(created).timestamp(), "priority": 0}]}
    return item, key(
        iid, False, [cand], pkg, f"平台送來的 {pkg} 一直派不出去，為什麼？要怎麼處理？",
        f"{pkg} 是平台送來的、候選名單只有 {cand}；{cand} 從 {r.wall(hold_at).strftime('%H:%M')} 起被暫停派遣（{reason}：WEB_DISPATCH_HOLD robot={cand} "
        f"reason={reason}、RSM_DISPATCH_HOLD、DST_HELD_ROBOTS robots={cand}），distribute 不配新的工作給它，候選名單扣掉它就沒有車可以挑"
        f"（DST_ASSIGN_BLOCKED robot={cand} reason=no_candidate）；名單外的車有空也不會配",
        [f"DST_ASSIGN_BLOCKED task={item} robot={cand} reason=no_candidate", f"WEB_DISPATCH_HOLD robot={cand} … status=200 reason={reason}",
         f"RSM_DISPATCH_HOLD robot={cand} reason={reason}", f"DST_HELD_ROBOTS robots={cand}", f"resources.json：{cand} held、hold_reason {reason}"],
        f"{reason}做完就在名冊恢復派遣 {cand}，{pkg} 會自動派給它；急的話請平台把有空的車加進候選名單重送",
        [["暫停派遣", "暫停", "hold", "held"]], [["恢復", "解除", "加進", "加入", "重送"]],
        [{"file": "*", "all": ["RSM_DISPATCH_HOLD", f"robot={cand}"]}, {"file": "*", "all": ["WEB_DISPATCH_HOLD", f"robot={cand}"]},
         {"file": "*", "all": ["DST_HELD_ROBOTS", cand]}],
        ("DST_ASSIGN_BLOCKED", item, blocked - 1, blocked + 1), over)


def chargers_busy(r, iid, robot, here, low, charging, going):
    """兩座充電站都在用（保留組）：charging＝(車, 充電站)：還在充電、還沒充到 resume_pct（80%）；going＝(車, 充電站, 電量)：剛被 RM 請去另一座（閒置、
    電量比 robot 低——RM 照電量由低到高挑，resource_monitor.md RSM-F93；那一趟由班自己記）；robot 閒置、電量掉到充電門檻以下，RM 挑不到空著的充電站，
    原地等（RSM_AUTO_CHARGE_NONE）。不是故障：等其中一台充好就輪到它——跟充電站被充飽的車占著（charger_taken）不同，在充電的車不該被派走。"""
    for k, pct in enumerate((31, 30)):
        r.line(low - 120.0 + 60.0 * k, "info", "battery_monitor", f"電量 {pct}%", robot=robot)
    r.line(low, "warn", "battery_monitor", "電量 29%，低電量", robot=robot)
    none_at = low + 0.5
    r.ev(none_at, "warn", "resource_monitor", "RSM_AUTO_CHARGE_NONE", robot=robot, at=here, battery_pct=29.0, below="low")
    (a, ca), (b, cb, pb) = charging, going
    return key(
        iid, True, [robot, a, b], "", f"{robot} 電量 29%，一直沒去充電，為什麼？要怎麼處理？",
        f"兩座充電站都在用：{a} 在 {ca} 充電、還沒充到 80%（DST_BATTERY_HOLD robot={a} reason=charging；robot_{a}.log：充電中），{cb} 在 {robot} 之前"
        f"被電量更低的 {b} 挑走（RSM_AUTO_CHARGE robot={b} resource={cb} battery_pct={pb}，正開過去）；RM 挑充電站時照電量由低到高，{robot} 挑不到空著的，"
        f"原地等（RSM_AUTO_CHARGE_NONE robot={robot} at={here} below=low）——不是故障",
        [f"RSM_AUTO_CHARGE_NONE robot={robot} at={here} battery_pct=29 below=low", f"RSM_AUTO_CHARGE robot={b} resource={cb} … battery_pct={pb}",
         f"DST_BATTERY_HOLD robot={a} reason=charging", f"robot_{a}.log：充電中，電量 …%（{ca}）"],
        f"不用把充電中的車移走：等 {a} 充到 80%（resume_pct）接到工作離開 {ca}，或 {b} 充好，{robot} 就會被派去充電；{robot} 先不要派長的工作；"
        f"常發生的話，錯開充電的時間或增加充電站",
        [["充電中", "在充電", "正在充", "還在充", "還沒充到", "還沒到 80", "充到 80"], ["挑走", "先挑", "電量更低", "電量比較低", "電量較低", "先去", "正要去",
                                                                         "開過去", "前往"]],
        [["等"]],
        [{"file": "*", "all": ["DST_BATTERY_HOLD", f"robot={a}", "reason=charging"]}, {"file": "*", "all": ["RSM_AUTO_CHARGE ", f"robot={b}", f"resource={cb}"]},
         {"file": f"robot_{a}.log", "all": ["充電中"]}],
        ("RSM_AUTO_CHARGE_NONE", robot, none_at - 1, none_at + 1), {"robots": {a: {"is_charging": True}}})


def software_update(r, iid, robot, here, t, back, version):
    """軟體更新、重新開機：robot 閒置時 deploy_manager 收到更新、裝完重新開機；開機這段時間不發 robot_state，registry 超過 3 秒收不到判離線
    （REG_ROBOT_OFFLINE）、RM 記停滯（offline），60 秒後 distribute 除名（DST_ROBOT_EVICTED）——一件事碰到好幾條觸發；back 時開機完成、重新上線。
    回傳 (可以再派的時間, 答案)。"""
    r.line(t - 48.0, "info", "deploy_manager", f"收到更新：amr_base_sw {version}（目前 1.8.2），車上沒有任務，開始安裝", robot=robot)
    r.line(t - 3.5, "info", "deploy_manager", f"安裝完成（amr_base_sw {version}），重新啟動系統", robot=robot)
    r.status(t, robot, "STANDBY", "OFFLINE")
    r.ev(t + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=here, reason="offline")
    r.ev(t + 60.0, "warn", "distribute", "DST_ROBOT_EVICTED", robot=robot, after_sec=60)
    boot = back - 3.0
    for dt, logger, text in ((0.0, "launch", f"All log files can be found below /home/robot/.ros/log/{r.wall(boot).strftime('%Y-%m-%d-%H-%M-%S')}-{robot}"),
                             (1.8, "robot_state_broadcaster", f"publishing /{robot}/robot_state at 10 Hz"),
                             (2.6, "task_agent", "task_agent 啟動完成，等待任務"),
                             (2.8, "deploy_manager", f"開機完成，amr_base_sw {version}")):
        r.line(boot + dt, "info", logger, text, robot=robot)
    r.status(back, robot, "OFFLINE", "STANDBY")
    recovered(r, back + 1.0, robot, here, "offline", t + 0.5)
    over = {"robots": {robot: {"online": False, "activity": "stalled", "stall_reason": "offline", "blocked": True, "nearest": here}}}
    return back + 5.0, key(
        iid, False, [robot], "", f"{robot} 突然離線，怎麼了？要怎麼處理？",
        f"{robot} 在做軟體更新：deploy_manager 在它沒有任務時裝了 amr_base_sw {version}、裝完重新啟動系統（robot_{robot}.log：收到更新、安裝完成，"
        f"重新啟動系統），重新開機這段時間不發 robot_state，registry 超過 3 秒收不到就判離線（REG_ROBOT_OFFLINE、RSM_STALLED reason=offline）",
        [f"robot_{robot}.log：收到更新：amr_base_sw {version}，開始安裝", f"robot_{robot}.log：安裝完成（amr_base_sw {version}），重新啟動系統",
         f"REG_ROBOT_OFFLINE robot={robot} prev=STANDBY"],
        f"等 {robot} 重新開機完成（約 2 分鐘）就會自己上線、接工作；超過 5 分鐘沒回來再到現場看；之後更新先暫停派遣、排在沒有工作的時段",
        [["更新", "update", "升級", "deploy_manager"], ["重新啟動", "重開", "重啟", "restart", "reboot", "開機"]],
        [["等", "暫停派遣", "排在"]],
        [{"file": f"robot_{robot}.log", "all": ["安裝完成", "重新啟動"]}, {"file": f"robot_{robot}.log", "all": ["收到更新"]}],
        ("REG_ROBOT_OFFLINE", robot, t - 1, t + 1), over)


# ================================================================ 三班
def shift_a():
    """班 A（12-14 早上）：tb3 安全停止、tb2 被停著的 tb5 擋住、tb4 離線（一件事碰到好幾條觸發）、候選的車都在充電、tb3 隔約 30 分鐘又安全停止
    （同一台、同一種：重新計時）；差一點的：tb2 8 秒就解除的安全停止、tb1 在站外等 tb4 開走（不到綁站的 60 秒）就拿到核准。"""
    r = inc.Run(datetime(2026, 12, 14, 9, 0, 0, tzinfo=inc.TZ), 3101)
    keys, near = [], []
    r.reserved = [("13", 690.0, 960.0), ("11", 1300.0, 1400.0), ("14", 2090.0, END + 1), ("15", 2120.0, END + 1)]   # 出事的那幾件要用的站
    floor = Floor(r, inc.names("A", 11), {"tb1": ("11", 0.0), "tb2": ("22", 9.0), "tb3": ("23", 3.0), "tb4": ("21", 6.0), "tb5": ("24", 14.0)})
    floor.hold.update({"tb3": 270.0, "tb5": 636.0, "tb2": 636.0, "tb4": 930.0, "tb1": 985.0})
    # A1：tb3 安全停止
    floor.run(270.0)
    end, here, k = safety_stop(r, "A1_safety_stop", 270.0, "tb3", floor.take("tb3", 270.0), "WP_A31", "16", "5->6", 0.38, 170.0)
    keys.append(k)
    floor.give("tb3", end, here, hold=2120.0)
    # A2：tb5 的工作包被取消、停在 9；tb2 讓它
    floor.run(636.0)
    h5, h2 = floor.take("tb5", 636.0), floor.take("tb2", 636.0)
    end2, h2, end5, h5, k, blocked = blocked_by_parked(r, "A2_blocked_by_parked", 636.0, "tb2", h2, "tb5", h5, ("WP_A41", "WP_A43", "WP_A45"), 880.0,
                                                       floor.park(880.0, "tb5"))
    keys.append(k)
    floor.give("tb2", end2, h2, hold=1300.0)
    floor.give("tb5", end5, h5, hold=1450.0)
    # 差一點的：tb4 在 18 站做比較久、做完開去待命位；tb1 在站外等它（不到綁站的 60 秒）
    floor.run(930.0)
    _, start, rec4 = dispatch(r, 930.0, "tb4", "WP_A49", "18", floor.take("tb4", 930.0))
    t4 = arrive_done(r, start + 26.0, "tb4", rec4, work=70.0)
    p4 = floor.park(t4, "tb4")
    _, left4, rec_p = dispatch(r, t4 + 1.0, "tb4", "WP_A50", p4, "18")
    t4 = arrive_done(r, left4 + r.rng.uniform(25, 35), "tb4", rec_p, work=3.0)
    floor.run(985.0)
    h1 = floor.take("tb1", 985.0)
    item = r.item_id("WP_A53", 0, 1, f"{r.rng.getrandbits(32):08x}")
    q = 985.0
    inc.send(r, q, "WP_A53", ["18"])
    inc.receive(r, q + 0.5, item, "WP_A53", "18")
    r.ev(q + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb1", mode="auto")
    r.ev(q + 2.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot="tb1", resource="18", robots=["tb4"], item=item, position=1)
    r.ev(q + 2.5, "info", "distribute", "DST_STATION_WAIT", task=item, robot="tb1", station="18", position=1, blockers=["tb4"])
    granted = left4 + 1.0                                                 # tb4 離開 18 之後才核准
    r.ev(granted, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb1", resource="18", item=item, waited_sec=round(granted - q - 2.05, 1),
         reason="free")
    near.append({"what": "tb1 在 18 站外等 tb4 做完開走，等了不到 60 秒就拿到核准（沒有被放掉）", "at": r.wall(q + 2.5).isoformat()})
    inc.handshake(r, granted + 1.0, item, "tb1", "18")
    r.status(granted + 2.0, "tb1", "STANDBY", "RUNNING")
    if h1 in inc.TYPES:
        r.ev(granted + 2.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb1", resource=h1, seconds=float(r.rng.randrange(20, 90)))
    rec1 = {"item": item, "package": "WP_A53", "station": "18", "assigned": q + 2.0, "confirmed": granted + 1.5, "running": granted + 2.0, "done": 1e9}
    r.work.setdefault("tb1", []).append(rec1)
    t1 = arrive_done(r, granted + 2.0 + r.rng.uniform(30, 40), "tb1", rec1)
    floor.give("tb1", t1, "18", hold=1390.0)
    floor.give("tb4", t4, p4, hold=1150.0)
    # A3：tb4 離線（無線網路斷線），在待命位
    floor.run(1150.0)
    end4, h4, k = offline_wifi(r, "A3_offline_wifi", 1150.0, "tb4", floor.take("tb4", 1150.0), "WP_A51", "12", 1500.0)
    keys.append(k)
    floor.give("tb4", end4, h4)
    # 差一點的：tb2 8 秒就解除的安全停止
    floor.run(1300.0)
    _, start, rec = dispatch(r, 1300.0, "tb2", "WP_A47", "11", floor.take("tb2", 1300.0))
    blip = start + 12.0
    r.line(blip - 0.3, "warn", "safety_monitor", "安全模式 HOLD：前方保護區偵測到障礙物（0.52 m）", robot="tb2")
    r.status(blip, "tb2", "RUNNING", "SAFETY")
    r.line(blip + 7.8, "info", "safety_monitor", "保護區淨空，解除 HOLD", robot="tb2")
    r.status(blip + 8.0, "tb2", "SAFETY", "RUNNING")
    near.append({"what": "tb2 的安全停止 8 秒就解除（不到停滯的 10 秒）", "at": r.wall(blip).isoformat()})
    floor.give("tb2", arrive_done(r, blip + r.rng.uniform(20, 30), "tb2", rec), "11")
    # A4：tb1、tb5 去充電；平台送來的工作包候選只有它們
    floor.run(1390.0)
    arrived1, resume1 = charging_stay(r, 1390.0, "tb1", floor.take("tb1", 1390.0), "31", 29, END, leave=True)
    floor.run(1450.0)
    charging_stay(r, 1450.0, "tb5", floor.take("tb5", 1450.0), "32", 28, END)
    floor.give("tb5", END, "32")
    assign_at = resume1 + 5.0
    item, k = no_candidate(r, "A4_no_candidate", 1690.0, ["tb1", "tb5"], "WP_A61", "14", assign_at)
    keys.append(k)
    r.ev(assign_at, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb1", mode="auto")
    r.ev(assign_at + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb1", resource="14", item=item, waited_sec=0.0, reason="free")
    inc.handshake(r, assign_at + 1.0, item, "tb1", "14")
    r.status(assign_at + 2.0, "tb1", "STANDBY", "RUNNING")
    r.ev(assign_at + 2.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb1", resource="31", seconds=round(assign_at - arrived1, 1))
    rec = {"item": item, "package": "WP_A61", "station": "14", "assigned": assign_at, "confirmed": assign_at + 1.5, "running": assign_at + 2.0, "done": 1e9}
    r.work.setdefault("tb1", []).append(rec)
    floor.give("tb1", arrive_done(r, assign_at + 2.0 + r.rng.uniform(35, 45), "tb1", rec), "14")
    # A5：tb3 隔約 30 分鐘又安全停止
    floor.run(2120.0)
    end, here, k = safety_stop(r, "A5_safety_stop_again", 2120.0, "tb3", floor.take("tb3", 2120.0), "WP_A71", "15", "7->8", 0.45, 150.0)
    keys.append(k)
    floor.give("tb3", end, here)
    floor.run(END)
    inc.finish(r, blocked=blocked)
    return r, keys, near


def shift_b():
    """班 B（12-15 下午）：tb3、tb5 從這一班開始前就停在充電站上（充飽、沒工作）；tb2 的 TaskAgent 重新啟動時當掉、tb1 的 confirm 沒送到、
    tb4 待避等 tb1（tb1 被障礙物擋住）太久、tb2 在 14 站被暫停派遣、tb1 排在後面（保留組那一種）、tb4 找不到充電站；差一點的：tb4 授權逾時一次、
    第二次就通了（要兩次才推）。"""
    r = inc.Run(datetime(2026, 12, 15, 14, 0, 0, tzinfo=inc.TZ), 3201)
    keys, near = [], []
    r.reserved = [("14", 700.0, 820.0), ("13", 600.0, 720.0), ("12", 1210.0, 1410.0), ("15", 1400.0, 1510.0), ("14", 1780.0, END + 1)]   # 出事的那幾件要用的站
    for robot, charger, pcts, full in (("tb3", "31", (92, 97), 130.0), ("tb5", "32", (94, 98), 160.0)):
        for k, pct in enumerate(pcts):
            r.line(20.0 + 60.0 * k, "info", "charger", f"充電中，電量 {pct}%（{charger}）", robot=robot)
        r.line(full, "info", "charger", f"充飽 100%，停止充電（{charger}）", robot=robot)
        t = full + 120.0
        while t < END:
            r.line(t, "info", "task_agent", f"待命中：沒有工作（位置 {charger}）", robot=robot)
            t += 120.0
        r.work[robot] = [{"item": f"AUTO-CHARGE-{robot}::0::0::1", "package": f"AUTO-CHARGE-{robot}", "station": charger, "assigned": -2400.0,
                          "confirmed": -2398.5, "running": -2398.0, "arrived": -2360.0, "done": -2357.0}]
    floor = Floor(r, inc.names("B", 11), {"tb1": ("22", 0.0), "tb2": ("21", 0.0), "tb4": ("23", 4.0)})
    floor.hold.update({"tb2": 150.0, "tb4": 600.0, "tb1": 890.0})
    # B1：tb2 的 TaskAgent 重新啟動時當掉（這一班一開始它就閒置在待命位）
    floor.run(150.0)
    end2, h2, k = taskagent_crash(r, "B1_taskagent_crash", "tb2", floor.take("tb2", 150.0), 150.0, 240.0, "WP_B21", "14", 720.0)
    keys.append(k)
    floor.give("tb2", end2, h2, hold=1790.0)
    # 差一點的：tb4 授權逾時一次、第二次就通了
    floor.run(600.0)
    h4 = floor.take("tb4", 600.0)
    item = r.item_id("WP_B41", 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, 600.0, "WP_B41", ["13"])
    inc.receive(r, 600.5, item, "WP_B41", "13")
    r.ev(602.3, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb4", mode="auto")
    r.ev(602.35, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb4", resource="13", item=item, waited_sec=0.0, reason="free")
    r.ev(603.3, "info", "distribute", "DST_AUTH_START", task=item, robot="tb4", station="13")
    r.ev(613.3, "warn", "distribute", "DST_AUTH_TIMEOUT", task=item, robot="tb4", timeout_sec=10)
    r.ev(613.31, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot="tb4", resource="13", item=item, reason="expired")
    r.ev(613.8, "warn", "distribute", "DST_OVERPENDING", reason="auth_timeout", tasks=[item], cooldown_sec=10)
    r.ev(623.8, "info", "distribute", "DST_RECOVERED", tasks=[item])
    r.ev(624.8, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb4", mode="keep")
    r.ev(624.85, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb4", resource="13", item=item, waited_sec=0.0, reason="free")
    inc.handshake(r, 625.8, item, "tb4", "13")
    r.status(626.8, "tb4", "STANDBY", "RUNNING")
    if h4 in inc.TYPES:
        r.ev(627.2, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb4", resource=h4, seconds=float(r.rng.randrange(20, 90)))
    rec = {"item": item, "package": "WP_B41", "station": "13", "assigned": 602.3, "confirmed": 626.3, "running": 626.8, "done": 1e9}
    r.work.setdefault("tb4", []).append(rec)
    near.append({"what": "tb4 授權逾時一次、第二次就通了（同一個工作項要逾時兩次才推）", "at": r.wall(613.3).isoformat()})
    floor.give("tb4", arrive_done(r, 626.8 + r.rng.uniform(30, 40), "tb4", rec), "13", hold=1400.0)
    # B2：tb1 的 confirm 沒送到
    floor.run(890.0)
    end1, h1, k = confirm_lost(r, "B2_confirm_lost", 890.0, "tb1", floor.take("tb1", 890.0), "WP_B31", "12", 1220.0, "WP_B32")
    keys.append(k)
    floor.give("tb1", end1, h1, hold=1400.0)
    # B3：tb4 待避等 tb1，tb1 被障礙物擋住
    floor.run(1400.0)
    h4, h1 = floor.take("tb4", 1400.0), floor.take("tb1", 1400.0)
    (end4, h4, end1, h1), k, extra, script = stop_timeout(r, "B3_stop_timeout", 1400.0, "tb4", h4, "tb1", h1, ("WP_B43", "WP_B44"))
    keys.append(k)
    floor.give("tb4", end4, h4, hold=2150.0)
    floor.give("tb1", end1, h1, hold=1790.0)
    # B4：tb2 在 14 站被暫停派遣、tb1 排在後面（到這一班結束都沒處理）
    floor.run(1790.0)
    h2, h1 = floor.take("tb2", 1790.0), floor.take("tb1", 1790.0)
    keys.append(hold_at_station(r, "B4_hold_at_station", "tb2", h2, "tb1", h1, ("WP_B51", "WP_B54"), 1790.0))
    floor.give("tb2", END, "14")
    floor.give("tb1", END, h1)
    # B5：tb4 閒置、電量低、找不到充電站
    floor.run(2150.0)
    h4 = floor.take("tb4", 2150.0)
    keys.append(charger_taken(r, "B5_charger_taken", "tb4", h4, 2249.5, (("tb3", "31"), ("tb5", "32"))))
    floor.give("tb4", END, h4)
    floor.run(END)
    inc.finish(r, extra=extra, script=script)
    return r, keys, near


def shift_c():
    """班 C（12-16 早上；沒看過的原因，觸發的種類跟前兩班一樣；照推來的順序）：C1 tb5 開班時重新啟動、安全控制沒起來（授權逾時）；C2 tb3 要去的 17 站
    空著，可是同一個交通管制區（17-18 死巷）被在 18 站等人員按完成的 tb2 占滿（在站外等太久）；C3 tb2 做完軟體更新重新開機（離線，一件事碰到好幾條觸發）；
    C4 平台的工作包候選只有從 09:15 起暫停派遣（保養）的 tb4（候選都不能接）；C5 tb3 要充電時一座有 tb1 在充、一座剛被電量更低的 tb5 挑走（保留組）。
    差一點的：tb1 進 17 站前等 tb4 從死巷出來，不到 60 秒就核准。背景的工作包從 WP_C100 起編（不跟出事的那幾件撞名）。"""
    r = inc.Run(datetime(2026, 12, 16, 9, 0, 0, tzinfo=inc.TZ), 3301)
    r.zones = [ZONE]
    keys, near = [], []
    r.reserved = [("16", 190.0, 700.0), ("18", 600.0, 780.0), ("17", 680.0, 800.0), ("18", 1100.0, 1560.0), ("17", 1200.0, 1620.0),
                  ("15", 1850.0, 2000.0), ("16", 1960.0, END + 1), ("18", 2280.0, END + 1)]   # 出事的那幾件要用的站
    floor = Floor(r, inc.names("C", 100), {"tb1": ("21", 0.0), "tb2": ("22", 7.0), "tb3": ("23", 13.0), "tb4": ("11", 4.0), "tb5": ("24", 200.0)})
    floor.hold.update({"tb5": 200.0, "tb4": 640.0, "tb1": 700.0, "tb2": 1150.0, "tb3": 1240.0})
    # C1：tb5 開班時重新啟動，安全控制沒起來；這一班第一次派給它
    floor.run(200.0)
    end5, here5, k = gate_down(r, "C1_safety_gate_down", "tb5", floor.take("tb5", 200.0), 0.5, 200.0, "WP_C21", "16", 520.0)
    keys.append(k)
    floor.give("tb5", end5, here5, hold=1980.0)
    # 差一點的：tb4 在 18 站做完要出死巷，tb1 要進 17，等交通管制區不到 60 秒就核准
    floor.run(640.0)
    _, start, rec4 = dispatch(r, 640.0, "tb4", "WP_C31", "18", floor.take("tb4", 640.0))
    t4 = arrive_done(r, start + 28.0, "tb4", rec4, work=40.0)
    floor.run(700.0)
    h1 = floor.take("tb1", 700.0)
    item = r.item_id("WP_C33", 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, 700.0, "WP_C33", ["17"])
    inc.receive(r, 700.5, item, "WP_C33", "17")
    r.ev(702.3, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot="tb1", mode="auto")
    r.ev(702.35, "info", "resource_monitor", "RSM_STATION_QUEUED", robot="tb1", resource="17", robots=["tb4"], item=item, position=1)
    r.ev(702.36, "info", "resource_monitor", "RSM_ZONE_WAIT", robot="tb1", resource=ZONE["area_id"], robots=["tb4"], item=item, reason="capacity")
    r.ev(702.8, "info", "distribute", "DST_STATION_WAIT", task=item, robot="tb1", station="17", position=1, blockers=["tb4"])
    p4 = floor.park(t4, "tb4")
    _, left4, rec_p = dispatch(r, t4 + 1.0, "tb4", "WP_C34", p4, "18")
    r.ev(t4 + 3.05, "info", "resource_monitor", "RSM_ZONE_WAIT", robot="tb1", resource=ZONE["area_id"], robots=["tb4"], item=item, reason="exit")
    granted = left4 + 6.0                                             # tb4 出了死巷
    r.ev(granted, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb1", resource="17", item=item, waited_sec=round(granted - 702.35, 1),
         reason="free")
    near.append({"what": "tb1 要進 17 站，等 tb4 從同一個交通管制區（17-18 死巷）出來，不到 60 秒就核准（沒有被放掉）", "at": r.wall(702.8).isoformat()})
    inc.handshake(r, granted + 1.0, item, "tb1", "17")
    r.status(granted + 2.0, "tb1", "STANDBY", "RUNNING")
    if h1 in inc.TYPES:
        r.ev(granted + 2.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb1", resource=h1, seconds=float(r.rng.randrange(20, 90)))
    rec1 = {"item": item, "package": "WP_C33", "station": "17", "assigned": 702.3, "confirmed": granted + 1.5, "running": granted + 2.0, "done": 1e9}
    r.work.setdefault("tb1", []).append(rec1)
    r.line(granted + 2.2, "info", "task_agent", f"收到任務（task_id={item}），前往 17", robot="tb1")
    t1 = arrive_done(r, granted + 2.0 + r.rng.uniform(25, 35), "tb1", rec1)
    t4 = arrive_done(r, left4 + r.rng.uniform(20, 30), "tb4", rec_p, work=3.0)
    floor.give("tb1", t1, "17", hold=1600.0)
    floor.give("tb4", t4, p4, hold=900.0)
    # tb4 在待命位暫停派遣（保養），到 C4 才恢復
    floor.run(900.0)
    h4 = floor.take("tb4", 900.0)
    hold_robot(r, 900.0, "tb4", "保養", "maintenance")
    # C2：tb2 在 18 站等人員按完成、占滿死巷；tb3 要去 17
    floor.run(1150.0)
    h2 = floor.take("tb2", 1150.0)
    floor.run(1240.0)
    h3 = floor.take("tb3", 1240.0)
    park2 = floor.park(1500.0, "tb2")
    (end2, end3), k = zone_full(r, "C2_zone_full", "tb2", h2, "tb3", h3, ("WP_C41", "WP_C43", "WP_C44"), 1150.0, 1240.0, 1490.0, park2)
    keys.append(k)
    floor.give("tb2", end2, park2, hold=1560.0)
    floor.give("tb3", end3, "17", hold=1900.0)
    # C3：tb2 軟體更新、重新開機
    floor.run(1560.0)
    h2 = floor.take("tb2", 1560.0)
    back2, k = software_update(r, "C3_software_update", "tb2", h2, 1580.0, 1712.0, "1.8.3")
    keys.append(k)
    floor.give("tb2", back2, h2)
    # tb1 電量低去 31 充電（C5 的一座）
    floor.run(1600.0)
    _, resume1 = charging_stay(r, 1600.0, "tb1", floor.take("tb1", 1600.0), "31", 29, END, leave=True)
    # C4：平台的工作包候選只有暫停派遣的 tb4；保養做完恢復派遣、派給它
    item3, k = held_candidate(r, "C4_held_candidate", 1650.0, "tb4", "WP_C61", "15", 1905.0, 900.0, "保養", "maintenance")
    keys.append(k)
    release_robot(r, 1900.0, "tb4", "maintenance", 900.0)
    r.ev(1905.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item3, robot="tb4", mode="auto")
    r.ev(1905.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb4", resource="15", item=item3, waited_sec=0.0, reason="free")
    inc.handshake(r, 1906.0, item3, "tb4", "15")
    r.status(1907.0, "tb4", "STANDBY", "RUNNING")
    r.ev(1907.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb4", resource=h4, seconds=round(1907.0 - rec_p["arrived"], 1))
    rec = {"item": item3, "package": "WP_C61", "station": "15", "assigned": 1905.0, "confirmed": 1906.5, "running": 1907.0, "done": 1e9}
    r.work.setdefault("tb4", []).append(rec)
    r.line(1907.2, "info", "task_agent", f"收到任務（task_id={item3}），前往 15", robot="tb4")
    floor.give("tb4", arrive_done(r, 1907.0 + r.rng.uniform(30, 40), "tb4", rec), "15")
    # C5（保留組）：tb3 閒著、電量慢慢掉；tb5 做完最後一件、電量更低，先挑走 32；31 有 tb1 在充
    floor.run(1900.0)
    h3 = floor.take("tb3", 1900.0)
    floor.run(1980.0)
    h5 = floor.take("tb5", 1980.0)
    _, start5, rec5 = dispatch(r, 1980.0, "tb5", "WP_C71", "16", h5)
    go5 = arrive_done(r, start5 + r.rng.uniform(25, 32), "tb5", rec5, work=12.0) + 1.0
    charging_stay(r, go5, "tb5", "16", "32", 24, END)
    keys.append(chargers_busy(r, "C5_chargers_busy", "tb3", h3, go5 + 4.0, ("tb1", "31"), ("tb5", "32", 24)))
    # tb1 充到 80% 接到工作、離開 31，tb3 才挑到 31
    _, start1, rec1 = dispatch(r, resume1 + 4.0, "tb1", "WP_C73", "18", "31")
    floor.give("tb1", arrive_done(r, start1 + r.rng.uniform(30, 40), "tb1", rec1), "18")
    charging_stay(r, start1 + 3.0, "tb3", h3, "31", 26, END)
    floor.give("tb3", END, "31")
    floor.give("tb5", END, "32")
    floor.run(END)
    inc.finish(r)
    return r, keys, near


SHIFTS = [("shift_a", shift_a), ("shift_b", shift_b), ("shift_c", shift_c)]


# ================================================================ 寫出來
def _match(head, keys, base):
    """推的那一個觸發對上哪一件（expect：代碼、對象、時間範圍）。"""
    t = head["time"] - base
    hits = [k for k in keys if k["expect"][0] == head["code"] and k["expect"][1] in head["line"] and k["expect"][2] <= t <= k["expect"][3]]
    return hits[0] if len(hits) == 1 else None


def build_one(name, fn, out):
    """一班：一整段的紀錄（錄完那一刻的快照）、每一件推的那一刻的快照、標準答案（推的觸發與推的內容照重播工具剪好的資料夾算）。"""
    r, keys, near = fn()
    folder = os.path.join(out, name)
    rows = inc._write(folder, r, r.base + int(END * 1e9), inc.snapshot(r, END))
    with open(os.path.join(folder, MARK), "w", encoding="utf-8") as f:
        f.write("evals/rehearsal/shift.py\n")
    os.remove(os.path.join(folder, inc.MARK))
    groups = triggers.group(triggers.find(inc._rosout(rows).splitlines()))
    os.makedirs(os.path.join(folder, "resources_at"))
    work = tempfile.mkdtemp(prefix="shift_cut_")
    try:
        answers, seen = [], set()
        for n, g in enumerate(groups, 1):
            k = _match(g["head"], keys, r.base / 1e9)
            if k is None or k["id"] in seen:
                raise RuntimeError(f"{name}：第 {n} 個推的事件對不上標準答案：{g['head']['code']} {g['head']['line']}")
            seen.add(k["id"])
            until = g["head"]["time"] + triggers.AFTER_SEC
            snap = inc.snapshot(r, until - r.base / 1e9, **k["over"])
            with open(os.path.join(folder, "resources_at", f"{int(until * 1000)}.json"), "w", encoding="utf-8") as f:     # 毫秒捨去：不晚於推的那一刻
                json.dump(snap, f, ensure_ascii=False, indent=1)
            cut = replay.cut(folder, until, os.path.join(work, f"{n:02d}"))
            ans = {x: v for x, v in k.items() if x not in ("expect", "over")}
            answers.append({**ans, "shift": name, "asked_at": r.wall(until - r.base / 1e9).strftime("%Y-%m-%d %H:%M:%S"),
                            "trigger": {**g["head"], "push": triggers.push(g["head"], inc.TZ, cut)},
                            "follow_ups": [{"time": f["time"], "code": f["code"], "line": f["line"]} for f in g["follow_ups"]]})
        missing = [k["id"] for k in keys if k["id"] not in seen]
        if missing:
            raise RuntimeError(f"{name}：這幾件沒有推：{missing}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(os.path.join(out, "answers", f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump({"incidents": answers, "near_misses": near}, f, ensure_ascii=False, indent=1)
    return {"id": name, "lines": len(rows), "incidents": len(answers), "near_misses": len(near)}


def build(out):
    """全部重建：只清掉自己產生的（有 MARK 的）資料夾；別的東西在裡面就停下來。"""
    out = os.path.abspath(os.path.expanduser(out))
    os.makedirs(out, exist_ok=True)
    for name, _ in SHIFTS:
        path = os.path.join(out, name)
        if os.path.exists(path):
            if not os.path.isfile(os.path.join(path, MARK)):
                raise RuntimeError(f"{path} 不是這支程式產生的，不清掉")
            shutil.rmtree(path)
    shutil.rmtree(os.path.join(out, "answers"), ignore_errors=True)
    os.makedirs(os.path.join(out, "answers"))
    return [build_one(name, fn, out) for name, fn in SHIFTS]


def main(argv=None):
    ap = argparse.ArgumentParser(description="旁觀模式的演練 第二輪：一段連續的班")
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    for row in build(args.out):
        print(f"{row['id']}：rosout.log {row['lines']} 行；推 {row['incidents']} 件；差一點的 {row['near_misses']} 個")
    print(f"寫在 {os.path.abspath(os.path.expanduser(args.out))}（答案在 answers/）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
