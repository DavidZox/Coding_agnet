"""旁觀模式的演練 第二輪（框架討論紀錄第 4 節〈旁觀模式的演練 第二輪〉，待辦 #66）：一段連續的班——5 台車照常做工作包，中間發生幾件事（照第 28 步
模擬資料的做法，每一件有開始、出事、處理或恢復），夾著例行的警告（車隊組成改變、離開車隊的保底速度、充電）與差一點就算出事的狀況。照調度系統
fih_rmf_system（89104f649，只用 git 唯讀地讀）的設計，跟 evals/incidents/incidents.py 同一套寫法（共用它的 Run、工作包、重排、快照）。
共九班（SHIFTS）：班 A、B 是第 28 步那幾種原因；班 C、D、E 是沒看過的原因（C 照 701a1774b 的設計文件，D、E 照 fih_rmf_system 與 amr_base_sw
701a1774b 的程式；D、E 這一批都不調）；班 F、G 是下一批沒看過的（同樣照 701a1774b 的程式，都不調；每一件標明地圖上有沒有路：答案的 kind——已知、
手冊說錯、有路、地圖外；多了推的那一刻的系統參數與自動調度的設定：tuning_at/、auto_dispatch_at/，模擬的 API 回 /api/tuning、/api/auto_dispatch）；
班 H、I 是再下一批（框架討論紀錄第 4 節〈新的一批 H、I〉，寫法同 F、G；機器人那一側的 log 照 amr_base_sw 的原文，不排去充電）。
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
import uuid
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


TA_MISSING = ((2.09, "error", "task_agent", "Traceback (most recent call last):"),
              (2.1, "error", "task_agent", "FileNotFoundError: [Errno 2] No such file or directory: '/home/robot/amr_ws/config/task_agent.yaml'"))
TA_MISSING_TEXT = ("讀不到設定檔", "設定檔補上，重新啟動 task_agent", "補上設定檔")


def taskagent_crash(r, iid, robot, here, crash, t, pkg, station, fixed, error=TA_MISSING, text=TA_MISSING_TEXT):
    """TaskAgent 當掉（第 1 件的做法）：重新啟動時 task_agent 讀不到設定檔、process has died；授權沒人回 yes，每 10 秒逾時、冷卻 10 秒、又派回它
    （mode=keep）；fixed 時現場補上設定檔、重新啟動 TaskAgent，下一次授權就通了、做完。error：task_agent 寫的錯誤那幾行（秒差, 等級, logger, 訊息）；
    text：(當掉的原因, 修好時機器人端寫的, 處理建議裡要做的)——班 G 的設定檔寫壞了用另一組。"""
    for dt, level, logger, line in ((0.0, "info", "launch", f"All log files can be found below /home/robot/.ros/log/{r.wall(crash).strftime('%Y-%m-%d-%H-%M-%S')}-{robot}"),
                                    (1.8, "info", "robot_state_broadcaster", f"publishing /{robot}/robot_state at 10 Hz"),
                                    *error,
                                    (2.2, "error", "launch", "process has died [pid 3127, exit code 1, cmd '/home/robot/amr_ws/install/amr_base_sw/lib/amr_base_sw/"
                                                             f"task_agent --ros-args -r __ns:=/{robot}'].")):
        r.line(crash + dt, level, logger, line, robot=robot)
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
    r.line(fixed - 20.0, "info", "task_agent", text[1], robot=robot)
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
        f"{robot} 的 TaskAgent 重新啟動時當掉（機器人端 task_agent {text[0]}、process has died），沒有回授權的 yes；distribute 每 10 秒授權逾時、"
        f"冷卻 10 秒後又派回 {robot}（mode=keep），{pkg} 一直卡在授權",
        [f"DST_AUTH_TIMEOUT … robot={robot} timeout_sec=10", "DST_OVERPENDING reason=auth_timeout", f"DST_TASK_ASSIGNED … robot={robot} mode=keep",
         f"robot_{robot}.log：task_agent process has died"],
        f"修好 {robot} 的 TaskAgent（{text[2]}）並重新啟動，確認握手有回應；急的話取消 {pkg} 或改派給別台",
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


# ================================================================ 第四、五班的事：沒看過的原因（照 fih_rmf_system 與 amr_base_sw 701a1774b 的程式，
# 都只讀；下面的「檔名:行號」都是那一版）。機器人那一側的 log 照程式裡的原文寫（task_agent、safety_motion_controller、localization_guard、
# RobotStateBroadcaster、GlobalPlanner、ros_ws_bridge）。這兩班的場域打開了自動充電與 task_agent 的 dock_on_arrival（到充電站之後對樁，
# task_agent.py:113-115，預設關）；第五班的 orchestrtor 把工作包存在資料庫（ORCHESTRTOR_STORE=postgres），「重新啟動時接回工作包」開著。
STALL_EDGE = "3->4"                       # 第五班 tb3 被按急停的那一段路


def say(r, robot, t, rows):
    """機器人那一側的幾行 log：rows＝[(秒差, 等級, logger, 訊息)]。"""
    for dt, level, logger, text in rows:
        r.line(t + dt, level, logger, text, robot=robot)


def overlay(keys, extra):
    """推的那一刻別台在做、那一件自己沒指定的（例：在充電、綁著等站點）：extra＝[(從, 到, {"robots": {車: 欄位}, "occupancies": {車: [...]},
    "items": [...]})]，推的那一刻（觸發後 AFTER_SEC 秒）落在那一段的補進它的 over；那一件自己指定的機器人欄位、佔用、工作項不蓋掉。"""
    for k in keys:
        at = (k["expect"][2] + k["expect"][3]) / 2 + triggers.AFTER_SEC
        for lo, hi, add in extra:
            if not lo <= at < hi:
                continue
            over = k["over"]
            for rb, fields in add.get("robots", {}).items():
                mine = over.setdefault("robots", {}).setdefault(rb, {})
                mine.update({x: v for x, v in fields.items() if x not in mine})
            for rb, occ in add.get("occupancies", {}).items():
                over.setdefault("occupancies", {}).setdefault(rb, occ)
            have = {i["robot_id"] for i in over.get("items", [])}
            over.setdefault("items", []).extend(i for i in add.get("items", []) if i["robot_id"] not in have)


def gate(mode, latched, reasons, reaction, ratio):
    """safety_motion_controller 的 GATE_STATE_CHANGED 那一行（format_event，safety_motion_controller.py:83-100、:486-491）。"""
    return (f"event=GATE_STATE_CHANGED mode={mode} latched={'true' if latched else 'false'} reasons=[{','.join(reasons)}] "
            f"reaction={reaction} speed_ratio={ratio}")


def ta_safety(prev, new, gate_mode, ratio, reasons, reaction, state):
    """task_agent 的 safety mode 改變那一行（task_agent.py:509-511）。"""
    return f"🛡️ [safety] {prev} → {new}（gate={gate_mode}, ratio={ratio:.2f}, reasons={reasons!r}, reaction={reaction!r}；任務狀態 {state}）"


def pause_lines(station):
    """定位不能用（SCAN_MAP_MISMATCH）→ MON 要求平順暫停 → 安全控制 PAUSED → TaskAgent HOLD、保留任務（第 0 秒是 registry 記 SAFETY 的那一刻）。"""
    return [(-0.5, "warn", "localization_guard", "localization unusable: SCAN_MAP_MISMATCH"),
            (-0.3, "warn", "safety_motion_controller", gate("PAUSED", False, ["PAUSE_REQUESTED"], "SMOOTH_PAUSE", 0.0)),
            (-0.25, "warn", "task_agent", ta_safety("NORMAL", "HOLD", "PAUSED", 0.0, ["PAUSE_REQUESTED"], "SMOOTH_PAUSE", "EXECUTING")),
            (-0.24, "warn", "task_agent", f"⏸️ [safety] 移動暫停，保留任務 EXECUTING（目標 {station}），不重新派工、不重設導航；解除後依任務狀態繼續"),
            (-0.2, "info", "RobotStateBroadcaster", "🛡️ safety_mode → HOLD")]


def unpause_lines(station):
    """定位恢復（USABLE）→ 安全控制 NORMAL → TaskAgent 解除 HOLD、照原本的流程繼續（第 0 秒是 registry 記 RUNNING 的那一刻）。"""
    return [(-0.5, "info", "localization_guard", "localization usable: USABLE"),
            (-0.3, "info", "safety_motion_controller", gate("NORMAL", False, [], "NONE", 1.0)),
            (-0.25, "info", "task_agent", ta_safety("HOLD", "NORMAL", "NORMAL", 1.0, [], "NONE", "EXECUTING")),
            (-0.24, "info", "task_agent", f"▶️ [safety] HOLD 解除，任務 EXECUTING（目標 {station}）照原本的流程繼續"),
            (-0.2, "info", "RobotStateBroadcaster", "🛡️ safety_mode → NORMAL")]


def scan_mismatch(r, iid, t, robot, here, pkg, station, edge, hold_for):
    """定位跟地圖對不上（排查手冊查得到的那一種：停住，安全模式）：robot 往 station 的路上經過被移動過的貨架，雷射掃描跟地圖對不上，localization_guard
    判定位不能用（SCAN_MAP_MISMATCH；localization_guard.py:1-8、:236-243，localization_usability.py:109 與 :122-147 的遲滯），經 MON 要求平順暫停
    （0x04302001 ERROR→SMOOTH_PAUSE），safety_motion_controller 進 PAUSED（safety_motion_controller.py:402-439），TaskAgent 進 HOLD、保留任務
    （task_agent.py:496-528）；RobotStateBroadcaster 在 HOLD 時報 safety（RobotStateBroadcaster.py:83-84、:599-608），registry 記 SAFETY，停著超過
    safety_stall_sec（10 秒）RM 判停滯（resource_ledger.py:855-879）。hold_for 秒後現場把貨架搬回原位，定位恢復、解除，繼續做完。"""
    _, start, rec = dispatch(r, t, robot, pkg, station, here)
    stop = start + r.rng.uniform(18, 24)
    say(r, robot, stop, pause_lines(station))
    r.status(stop, robot, "RUNNING", "SAFETY")
    stalled = stop + 10.2
    r.ev(stalled, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=edge, reason="safety_stopped")
    clear = stop + hold_for
    say(r, robot, clear, unpause_lines(station))
    r.status(clear, robot, "SAFETY", "RUNNING")
    recovered(r, clear + 0.4, robot, edge, "safety_stopped", stalled)
    end = arrive_done(r, clear + r.rng.uniform(15, 25), robot, rec)
    over = {"occupancies": {robot: [{"robot_id": robot, "kind": "edge", "resource_id": edge, "edge_ids": [edge], "basis": "on_edge", "confirmed": True,
                                     "since": r.wall(stop).timestamp()}]}}
    return end, station, key(
        iid, False, [robot], pkg, f"{robot} 停在路上很久，{pkg} 一直沒完成，原因是什麼？要怎麼處理？",
        f"{robot} 在往 {station} 站的路上（{edge}）定位不能用了：雷射掃描跟地圖對不上（robot_{robot}.log：localization unusable: SCAN_MAP_MISMATCH，"
        f"那一帶的擺設跟地圖不一樣），localization_guard 經安全監控要求平順暫停，安全控制進 PAUSED（GATE_STATE_CHANGED mode=PAUSED reasons=[PAUSE_REQUESTED] "
        f"reaction=SMOOTH_PAUSE），TaskAgent 進 HOLD、保留任務等解除；機器人報 safety（REG_ROBOT_STATUS RUNNING→SAFETY），停著超過 10 秒判停滯"
        f"（RSM_STALLED reason=safety_stopped）",
        [f"robot_{robot}.log：localization unusable: SCAN_MAP_MISMATCH", f"robot_{robot}.log：GATE_STATE_CHANGED mode=PAUSED … reaction=SMOOTH_PAUSE",
         f"REG_ROBOT_STATUS robot={robot} prev=RUNNING next=SAFETY", f"RSM_STALLED robot={robot} resource={edge} reason=safety_stopped"],
        f"到現場看 {robot} 附近（{edge}、{station} 站前）的擺設跟地圖哪裡不一樣：貨架、堆放的東西被移動就搬回原位，或重新定位；擺設要長期改就更新地圖。"
        f"定位恢復之後它會自己繼續",
        [["定位", "localization", "SCAN_MAP_MISMATCH", "掃描", "雷射"], ["地圖", "對不上", "不符", "mismatch", "MISMATCH"]],
        [["搬回", "移回", "重新定位", "更新地圖", "初始位置"]],
        [{"file": f"robot_{robot}.log", "all": ["SCAN_MAP_MISMATCH"]}],
        ("RSM_STALLED", robot, stalled - 1, stalled + 1), over)


def pause_blip(r, t, robot, here, pkg, station, gap):
    """差一點的：定位短暫不能用 gap 秒就恢復——安全模式不到 safety_stall_sec 的 10 秒，不判停滯。回傳 (做完的時間, 站, 差一點的紀錄)。"""
    _, start, rec = dispatch(r, t, robot, pkg, station, here)
    blip = start + r.rng.uniform(14, 18)
    say(r, robot, blip, pause_lines(station))
    r.status(blip, robot, "RUNNING", "SAFETY")
    say(r, robot, blip + gap, unpause_lines(station))
    r.status(blip + gap, robot, "SAFETY", "RUNNING")
    end = arrive_done(r, blip + gap + r.rng.uniform(12, 18), robot, rec, work=5.0)
    return end, station, {"what": f"{robot} 經過貨架附近時定位短暫不能用（SCAN_MAP_MISMATCH），{gap:.0f} 秒就恢復（安全模式不到停滯的 10 秒）",
                          "at": r.wall(blip).isoformat()}


CAPPED = [("St_4", "L2", 3800, "same"), ("Eg_4_to_10", "L1", 2100, "follow"), ("St_10", "L1", 2600, "same"), ("St_10", "L1", 1900, "same"),
          ("Eg_10_to_11", "L1", 2400, "follow"), ("St_11", "L1", 1700, "same")]      # 每一次重排處理的前 6 個衝突（照順序兩台輪流讓）
SOLVED = [("St_10", "L3", 6500, "same"), ("Eg_4_to_10", "L1", 900, "follow"), ("St_11", "L1", 600, "same")]   # 上限改回去之後多處理的 3 個


def capped_hold(r, iid, pair, set_at, start_a, fix_at, places):
    """每次排程最多處理幾個衝突被改小（停車告警）：set_at 時有人在網頁的系統參數頁把 scheduler.max_delay_threshold_iter（每次排程最多處理幾個衝突，
    預設 2000；tuning_routes.py:80-83，存檔記 WEB_TUNING_UPDATED，:426-429）改成 6。之後第一次衝突比較多的重排（5 個）還排得完（差一點的）；
    a 從 18 出發（start_a）時跟已經在 4->10 上的 b 之間的衝突要好幾輪才排得開，處理到 6 輪就停（spatio_temporal_scheduler.py:240-290），剩下的衝突裡
    的兩台都停住（_traffic_hold、_hold_robot，:1034-1128：a 停在計畫的第一站 St_18，b 前面沒有站、停在目前的路段 Eg_4_to_10），scheduler 記
    SCH_TRAFFIC_HOLD 與 SCH_PLAN_PUBLISHED capped=true（scheduler_node.py:157-171）。adapter 下 creep_speed_pct（0.1%）、超過期望時長重新計時
    （ADP_STOP_TIMEOUT）；RM 每台記一次 RSM_TRAFFIC_HOLD（停住的車照舊算 waiting，不判停滯；resource_ledger.py:1884-1906）；supervisor 等了期望時長
    加 1 秒就重排（SUP_L3_DUE），每一次還是到上限、名單一樣（不再記 SCH_TRAFFIC_HOLD）。fix_at 時改回 2000，各 node 最慢約 5 秒後讀到，下一次重排
    排開了：SCH_TRAFFIC_HOLD_CLEARED、RSM_TRAFFIC_HOLD_END，兩台繼續。places＝{車: (RM 的停的地方, 計畫那一步, 限速的路段)}。
    回傳 (放行的那一刻, finish 的 extra, script, 差一點的那一次（finish 之後才有）, 答案)。"""
    a, b = pair
    r.ev(set_at, "info", "fastapi_resource_bridge", "WEB_TUNING_UPDATED", changes={"scheduler.max_delay_threshold_iter": 6.0})
    stop = start_a + 0.81                      # adapter 收到停住的計畫
    dues, d = [], stop + 11.0                  # supervisor：期望時長 10 秒 + 1 秒到期；新的計畫用上之後重新計時
    while True:
        dues.append(d)
        if d >= fix_at + 5.0:
            break
        d += 12.0
    t_rel = dues[-1] - 0.601                   # 放行的那一次重排（finish 的 extra 的時間）
    r.ev(fix_at, "info", "fastapi_resource_bridge", "WEB_TUNING_UPDATED", changes={"scheduler.max_delay_threshold_iter": 2000.0})
    note = {"near": None}

    def conflicts(t, rows, x=a, y=b):
        """這一次重排處理的衝突（SCH_CONFLICT，照順序兩台輪流讓）。"""
        return [(t + 0.68 + 0.001 * k, "info", "scheduler", "SCH_CONFLICT",
                 {"robot": (x, y)[k % 2], "resource": res, "action": act, "delay_ms": ms, "kind": kind, "other": (y, x)[k % 2]})
                for k, (res, act, ms, kind) in enumerate(rows)]

    def script(t, now, req):
        if note["near"] is None and set_at < t < start_a - 60 and len(now) >= 2:     # 差一點的：5 個衝突，在上限之內排完
            note["near"] = t
            return conflicts(t, CAPPED[:5], *now[:2]), set(now), 5, {}
        if a in now and b in now and start_a - 0.01 <= t < t_rel - 0.01:
            recs = conflicts(t, CAPPED)
            if abs(t - start_a) < 0.01:            # 第一次停住：名單是新的，記 SCH_TRAFFIC_HOLD；adapter 下停住的限速
                recs.append((t + 0.71, "error", "scheduler", "SCH_TRAFFIC_HOLD",
                             {"robots": [a, b], "holds": {rb: f"capped/{places[rb][1]}/{(b, a)[rb == b]}" for rb in (a, b)}, "request": req}))
                return recs, set(now), len(CAPPED), {rb: (0.1, places[rb][2], 0.0, True) for rb in (a, b)}, True
            return recs, set(now), len(CAPPED), {}, True
        if abs(t - t_rel) < 0.01:
            recs = conflicts(t, CAPPED + SOLVED) + [(t + 0.71, "info", "scheduler", "SCH_TRAFFIC_HOLD_CLEARED", {"robots": [a, b], "request": req})]
            return recs, set(now), len(CAPPED + SOLVED), {a: (100.0, places[a][2], inc.MAX_MPS, False), b: (85.0, places[b][2], 1.02, False)}
        return (), (), 0, {}

    for rb in (a, b):
        other = (b, a)[rb == b]
        r.ev(stop, "info", "adapter", "ADP_STOP_START", robot=rb, expected_ms=10000)
        r.ev(stop + 0.3, "error", "resource_monitor", "RSM_TRAFFIC_HOLD", robot=rb, reason="capped", **{"with": other}, at=places[rb][0])
        r.line(stop + 0.5, "info", "task_agent", f"限速 0.1%（{places[rb][2]}）：停車等候放行", robot=rb)
        k = 1
        while stop + 10.0 * k + 0.05 < t_rel + 0.8:          # adapter：超過期望時長重新計時，計畫上還是停住就馬上再開始
            at = stop + 10.0 * k + 0.05
            r.ev(at, "warn", "adapter", "ADP_STOP_TIMEOUT", robot=rb, elapsed_ms=10050, expected_ms=10000)
            r.ev(at + 0.001, "info", "adapter", "ADP_STOP_START", robot=rb, expected_ms=10000)
            k += 1
        for due in dues:
            r.ev(due - 0.002, "info", "supervisor", "SUP_L3_DUE", robot=rb, edge=places[rb][1], waited_ms=11000, expected_ms=10000)
        r.ev(stop + 30.5, "warn", "supervisor", "SUP_WAIT_LONG", robot=rb, edge=places[rb][1], waited_ms=30500)
        last = stop + 10.0 * (k - 1) + 0.051
        r.ev(t_rel + 0.805, "info", "adapter", "ADP_STOP_END", robot=rb, elapsed_ms=int((t_rel + 0.805 - last) * 1000), expected_ms=10000)
        r.ev(t_rel + 1.2, "info", "resource_monitor", "RSM_TRAFFIC_HOLD_END", robot=rb, reason="capped", held_sec=round(t_rel + 1.2 - stop - 0.3, 1))
        r.line(t_rel + 1.0, "info", "task_agent", "放行，繼續前往目標站", robot=rb)
    held = start_a + 0.71
    over = {"robots": {rb: {"waiting": True, "activity": "moving"} for rb in (a, b)}, "occupancies": {a: [], b: []}}
    return t_rel + 0.8, [(due - 0.601, "l3_due") for due in dues], script, note, key(
        iid, False, [a, b], "", f"{a} 與 {b} 從 {r.wall(start_a).strftime('%H:%M')} 起停著不動，排程發了停車告警，為什麼？要怎麼處理？",
        f"{r.wall(set_at).strftime('%H:%M')} 有人在系統參數頁把「每次排程最多處理幾個衝突」（scheduler.max_delay_threshold_iter）從 2000 改成 6"
        f"（WEB_TUNING_UPDATED changes=scheduler.max_delay_threshold_iter:6）；{r.wall(start_a).strftime('%H:%M')} {a} 從 18 出發時，{a}、{b} 之間的衝突 6 輪"
        f"排不完（SCH_PLAN_PUBLISHED conflicts=6 capped=true，到上限），停車告警把兩台都停住（SCH_TRAFFIC_HOLD holds={a}:capped/{places[a][1]}/{b},"
        f"{b}:capped/{places[b][1]}/{a}）；之後每 10 秒重排一次，還是到上限、名單一樣",
        [f"WEB_TUNING_UPDATED changes=scheduler.max_delay_threshold_iter:6", "SCH_PLAN_PUBLISHED … conflicts=6 capped=true",
         f"SCH_TRAFFIC_HOLD robots={a},{b} holds=…capped…", f"RSM_TRAFFIC_HOLD robot={a} reason=capped"],
        f"在系統參數頁把 scheduler.max_delay_threshold_iter 改回 2000（各 node 約 5 秒後讀到），下一次重排就排得開、兩台自己會走；之後改系統參數先確認"
        f"值的範圍",
        [["max_delay_threshold_iter", "最多處理幾個衝突", "疊代上限", "衝突的上限", "上限"],
         ["改成 6", "改為 6", "調成 6", "設成 6", "6 輪", "WEB_TUNING_UPDATED", "系統參數", "tuning", "2000"]],
        [["2000", "改回", "調回", "恢復"]],
        [{"file": "*", "all": ["WEB_TUNING_UPDATED", "max_delay_threshold_iter:6"]}],
        ("SCH_TRAFFIC_HOLD", f"{a},{b}", held - 1, held + 1), over)


def offline_occupancy(r, iid, t, waiter, here, pkg, station, blocker, ack, clear):
    """離線的車的保守佔用沒清掉：離線的車照最後的位置佔著，有人在網頁清掉之前都算（resource_ledger.py:902-912 的 _occupy；站點被誰用著也算它：
    _at、_busy，:1127-1138）。blocker 在這一班開始前就在 station 故障、關機推走送修（r.offline），RM 一直照最後的位置保守佔用 station；ack 時有人在
    網頁按了它的 BLOCKED「已處理」（RSM_BLOCK_ACK：只標成處理過，佔用照舊；:2020-2025），沒按「清掉離線的保守佔用」（:2026-2041）。waiter 的工作包
    要去 station：RM 不核准、排在後面（RSM_STATION_QUEUED robots=blocker，只在第一次記），waiter 綁著等（DST_STATION_WAIT，每綁一次記一次），每綁
    60 秒被放掉（station_wait）再重派；clear 時有人清掉（RSM_OFFLINE_CLEARED），之後就核准、做完。回傳 (做完的時間, 答案)。"""
    r.ev(ack, "info", "resource_monitor", "RSM_BLOCK_ACK", robot=blocker, reason="offline", actor="operator")
    r.offline[blocker].update(acked=ack, cleared=clear)
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    w, first = t + 2.3, None
    r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot=waiter, resource=station, robots=[blocker], item=item, position=1)
    while True:
        r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=waiter, mode="auto")
        if w >= clear:                                               # 放掉的那幾秒清掉了：這一次指派就核准
            granted = w + 0.05
            break
        r.ev(w + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item, robot=waiter, station=station, position=1, blockers=[blocker])
        if w + 60.5 > clear:
            granted = clear + 0.05
            break
        w += 60.5
        r.ev(w, "info", "distribute", "DST_ROBOT_RELEASED", robot=waiter, task=item, reason="station_wait")
        first = first or w
        w += r.rng.uniform(3, 8)
    r.ev(clear, "info", "resource_monitor", "RSM_OFFLINE_CLEARED", robot=blocker, resource=station, actor="operator")
    r.ev(granted, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=waiter, resource=station, item=item, waited_sec=round(granted - t - 2.35, 1),
         reason="free")
    inc.handshake(r, granted + 1.0, item, waiter, station)
    start = granted + 2.0
    r.status(start, waiter, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=waiter, resource=here, seconds=round(start - t, 1))
    rec = {"item": item, "package": pkg, "station": station, "assigned": t + 2.3, "confirmed": granted + 1.5, "running": start, "done": 1e9}
    r.work.setdefault(waiter, []).append(rec)
    r.line(start + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {station}", robot=waiter)
    end = arrive_done(r, start + r.rng.uniform(25, 35), waiter, rec)
    since = r.offline[blocker]["since"]
    done = [x for x in r.work.get(waiter, []) if x["done"] <= t]
    bound = {"robots": {waiter: {"item_id": item, "package_id": pkg, "target_station": station, "item_stage": "waiting", "waiting": True,
                                 "activity": "moving"}},           # RM：手上有工作項、還沒出發的也算 moving（resource_ledger.py:668-675）
             "occupancies": {waiter: [{"robot_id": waiter, "kind": "node", "resource_id": here, "edge_ids": [], "basis": "arrived", "confirmed": True,
                                       "since": r.wall(done[-1].get("arrived", done[-1]["done"]) if done else 0.0).timestamp()}]},
             "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": waiter, "held": False, "confirmed": False, "stage": "waiting",
                        "requested_at": r.wall(t + 2.3).timestamp(), "priority": 0}]}
    over = {**bound, "stations": {station: {"occupants": [blocker], "users": [blocker], "granted": [], "queue": [waiter]}}}
    rec["assigned"] = granted                                       # 快照照它算：核准之前它停在原地等（由 bound 補）
    return end, (t + 2.3, granted, bound), key(
        iid, False, [waiter, blocker], pkg, f"{waiter} 的 {pkg} 要去 {station} 站，一直進不去，為什麼？要怎麼處理？",
        f"{station} 站被離線的 {blocker} 保守佔用著：{blocker} 在這一班開始前（{r.wall(since).strftime('%H:%M')}）就在 {station} 站離線（這一班的紀錄裡"
        f"沒有它的狀態；快照：{blocker} online=false、佔用 {station} basis=offline、confirmed=false），RM 照它最後的位置佔著，有人在網頁清掉之前都算；"
        f"{r.wall(ack).strftime('%H:%M')} 有人在網頁按了 {blocker} 的 BLOCKED「已處理」（RSM_BLOCK_ACK robot={blocker} reason=offline），那只是標成"
        f"處理過，保守佔用沒有清掉；{waiter} 的 {pkg} 排在後面（RSM_STATION_QUEUED robots={blocker}、DST_STATION_WAIT blockers={blocker}），每綁 60 秒"
        f"被放掉（station_wait）再重派",
        [f"DST_STATION_WAIT … station={station} … blockers={blocker}", f"RSM_STATION_QUEUED robot={waiter} resource={station} robots={blocker}",
         f"RSM_BLOCK_ACK robot={blocker} reason=offline actor=operator",
         f"resources.json：{blocker} online=false；occupancies 的 {blocker} 在 {station}、basis=offline、confirmed=false"],
        f"到 {station} 站確認 {blocker} 真的不在站上（已經推走），在網頁的資源監控分頁清掉 {blocker} 的離線保守佔用，{station} 空出來 {waiter} 就會被核准；"
        f"按 BLOCKED「已處理」不會清掉佔用",
        [["離線", "offline", "OFFLINE"], ["保守佔用", "保守", "最後的位置", "basis=offline", "沒清", "沒有清", "清掉"]],
        [["清掉", "清除", "清空"]],
        [{"file": "*", "all": ["RSM_BLOCK_ACK", f"robot={blocker}", "reason=offline"]}, {"file": "resources.json", "all": ['"basis": "offline"']},
         {"file": "resources.json", "all": [blocker, "basis=offline"]}],
        ("DST_ROBOT_RELEASED", waiter, first - 1, first + 1), over)


def free_nav(r, iid, t, robot, here, goal, nearest, dist, travel):
    """有人在機器人自己的 Dashboard 下自由導航，開到路網外：ros_ws_bridge 把 /free_nav_request 轉給 TaskAgent（ros_ws_bridge.py:125-140），TaskAgent
    閒著就照做（task_agent.py:986-1000）；不是調度系統派的（沒有 DST_TASK_ASSIGNED、DST_TASK_CONFIRMED），registry 照樣記 RUNNING。路線上沒有路網的站，
    序列是空的，predictor 算出空的計畫（predictor.md PRD-F10-B02），adapter 對它用保底速度——它之前離開車隊時就在用（fleet_adapter.py:77-81 的 left），
    所以不再記 ADP_FALLBACK_START（:86-90、:144-150）。到了之後（✅ 自由導航完成）回報 standby，離最近的點超過 near_radius_m、也沒有回報到站與路段，
    RM 判定位不到（RSM_UNLOCATED，resource_ledger.py:772-791、:837-853；離 nearest 超過 estimate_max_m 3 m，不推估佔用、不算停著的車）。
    回傳 (計畫是空的那一段, 停在路網外的那一段, 答案)。"""
    gx, gy, yaw = goal
    say(r, robot, t, [(0.0, "info", "ros_ws_bridge", f"[Bridge] /free_nav_request → ({gx:.3f}, {gy:.3f}) yaw={yaw:.1f}°"),
                      (0.05, "info", "task_agent", f"🎯 自由導航請求: ({gx:.3f}, {gy:.3f})")])
    start = t + 1.0
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(30, 120)))
    arrived = start + travel
    say(r, robot, arrived, [(0.0, "info", "task_agent", "✅ 自由導航完成"), (0.02, "info", "RobotStateBroadcaster", "🔄 sequence.state → standby")])
    r.status(arrived + 0.5, robot, "RUNNING", "STANDBY")
    unloc = arrived + 1.2
    r.ev(unloc, "warn", "resource_monitor", "RSM_UNLOCATED", robot=robot, nearest=nearest, distance_m=dist)
    over = {"robots": {robot: {"activity": "idle"}}, "occupancies": {robot: []}}
    return (start, END + 1), (arrived + 0.5, END + 1), key(
        iid, False, [robot], "", f"{robot} 定位不到，怎麼了？要怎麼處理？",
        f"有人在 {robot} 自己的 Dashboard 下了自由導航到 ({gx:.3f}, {gy:.3f})（robot_{robot}.log：[Bridge] /free_nav_request → ({gx:.3f}, {gy:.3f})、"
        f"🎯 自由導航請求），不是調度系統派的工作（{robot} 沒有 DST_TASK_ASSIGNED、DST_TASK_CONFIRMED，就從 STANDBY 變 RUNNING）；那個點不在路網上，"
        f"到了之後離最近的點 {nearest} 有 {dist} m，超過 0.35 m（near_radius_m），RM 認不出它在哪（RSM_UNLOCATED nearest={nearest} distance_m={dist}）",
        [f"robot_{robot}.log：[Bridge] /free_nav_request → ({gx:.3f}, {gy:.3f})", f"robot_{robot}.log：🎯 自由導航請求、✅ 自由導航完成",
         f"REG_ROBOT_STATUS robot={robot} prev=STANDBY next=RUNNING（之前沒有派工）", f"RSM_UNLOCATED robot={robot} nearest={nearest} distance_m={dist}"],
        f"不用改調度的設定：先問清楚誰把 {robot} 開過去、是不是還要用；要讓它回來工作就把它開回最近的點（{nearest}）或路網上的站，回到路網才會再被派工；"
        f"之後要移動車請經調度派工，不要用車上的 Dashboard 自由導航",
        [["自由導航", "free_nav", "free nav", "Dashboard", "手動"], ["路網外", "不在路網", "離開路網", "路網以外", "不是調度", "沒有經過調度", "不是派工",
                                                                "沒有派工"]],
        [["開回", "派回", "回到路網", "回路網", "移回", "開到路網"]],
        [{"file": f"robot_{robot}.log", "all": ["自由導航請求"]}, {"file": f"robot_{robot}.log", "all": ["free_nav_request"]}],
        ("RSM_UNLOCATED", robot, unloc - 1, unloc + 1), over)


def dock_trip(r, t, robot, here, charger, pct, travel, outcome):
    """自動充電去充電站、到站之後對樁（這兩班打開了 dock_on_arrival；對樁的這一趟 dock_trip 是 ACTIVE，RobotStateBroadcaster 報 running，到站的 DONE
    不會變 standby：task_agent.py:927-935，RobotStateBroadcaster.py:89-96、:599-616）。outcome：
    charge＝對樁完成、開始充電（robot_state 的 is_charging 是 true）才回報完成（DockingRules.py:145-156、task_agent.py:1374-1382）；
    no_power＝對樁完成，充電樁沒有輸出：LocalDock 的充電確認預設關（DOCKING.md 的 charger.confirm_charging false），dock_robot 照樣成功，TaskAgent 等
    is_charging 等到 charge_confirm_timeout_sec（60 秒，task_agent.py:120、:474-481）逾時失敗；
    no_marker＝看不到充電樁的標記：dock_robot 回 904 DOCK_NOT_DETECTED（DOCKING.md 的 904，預備點等不到觀測），重送一次（dock_retry_max 1）還是 904
    就失敗（task_agent.py:1246-1266）。
    失敗時 dock_trip 變 FAILED，RobotStateBroadcaster 從 running 直接報 fail（task_agent.py:459-472，RobotStateBroadcaster.py:511-525），registry 記 FAIL；
    已 confirm 的車從 running 變 fail，distribute 放掉它（reason=failed；fail 時換車重做預設關，resource_allocator.py:283-299），RM 判停滯 fail。
    回傳 (charge 是開始充電、其他是記 FAIL 的時間, 工作項的紀錄)。"""
    run = f"{r.rng.getrandbits(32):08x}"
    pkg = f"AUTO-CHARGE-{robot}-{run[:4]}"
    item = r.item_id(pkg, 0, 1, run)
    r.ev(t, "info", "resource_monitor", "RSM_AUTO_CHARGE", robot=robot, resource=charger, at=here, battery_pct=float(pct), below="low",
         distance_m=round(r.rng.uniform(12, 40), 1))
    r.ev(t + 0.4, "info", "orchestrtor", "ORC_AUTO_CHARGE", package=pkg, robot=robot, station=charger)
    r.ev(t + 0.45, "info", "orchestrtor", "ORC_ITEM_DISPATCHED", item=item, package=pkg, station=charger, iteration=0)
    r.ev(t + 0.75, "info", "distribute", "DST_TASK_RECEIVED", task=item, task_type="charge", task_level="normal", station=charger, assign=robot, weight=1.0)
    r.ev(t + 1.75, "info", "distribute", "DST_GROUPED", charge=1, regular=0, park=0)
    r.ev(t + 2.2, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="manual")
    r.ev(t + 2.25, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=charger, item=item, waited_sec=0.0, reason="free")
    inc.handshake(r, t + 3.2, item, robot, charger)
    start = t + 4.2
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(40, 200)))
    say(r, robot, start, [(-0.5, "info", "task_agent", f"🤝 [allocator] confirm 通過: task_id={item}，握手旗標切回 no"),
                          (-0.49, "info", "task_agent", f"🚀 [allocator] 啟動導航: task_id={item}, station={charger}"),
                          (0.2, "info", "task_agent", "🔌 dock_trip: '' → 'ACTIVE'")])
    arrived = start + travel
    r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=charger, item=item)
    rec = {"item": item, "package": pkg, "station": charger, "assigned": t + 2.2, "confirmed": t + 3.7, "running": start, "arrived": arrived, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    say(r, robot, arrived, [(0.3, "info", "task_agent", f"✅ 到達站點 {charger}，開始對樁"),
                            (0.32, "info", "task_agent", f"🔌 送 dock_robot：dock_id={charger}（第 1 次）")])
    if outcome == "no_marker":
        d1 = arrived + r.rng.uniform(10, 13)
        d2 = d1 + r.rng.uniform(5, 7)
        say(r, robot, d1, [(0.0, "warn", "task_agent", "🔁 對樁失敗（error_code=904, error_msg=DOCK_NOT_DETECTED），重送 dock_robot（第 1 次重試）"),
                           (0.02, "info", "task_agent", f"🔌 送 dock_robot：dock_id={charger}（第 2 次）"),
                           (d2 - d1, "error", "task_agent",
                            f"❌ 對樁失敗：dock_robot error_code=904, error_msg=DOCK_NOT_DETECTED（目標 {charger}，重試 1 次）")])
        failed = d2
    else:
        docked = arrived + r.rng.uniform(18, 24)
        r.line(docked, "info", "task_agent", f"🔌 對樁完成（{charger}），等開始充電（robot_state 的 is_charging）", robot=robot)
        if outcome == "charge":
            on = docked + 2.4
            say(r, robot, on, [(0.0, "info", "task_agent", f"🔋 開始充電（robot_state 的 is_charging 是 true），任務完成，到達站點 {charger}"),
                               (0.01, "info", "task_agent", f"📮 已回報任務執行完成: task_id={item}"),
                               (0.02, "info", "task_agent", "🔌 dock_trip: 'ACTIVE' → ''")])
            r.status(on + 0.5, robot, "RUNNING", "STANDBY")
            r.ev(on + 0.1, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
            r.ev(on + 0.11, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
            r.ev(on + 0.12, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
            r.ev(on + 0.5, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=pkg, station=charger, index="1/1")
            r.ev(on + 0.51, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=1)
            r.ev(on + 1.2, "info", "distribute", "DST_BATTERY_HOLD", robot=robot, reason="charging", battery_pct=float(pct))
            rec["done"] = on + 0.1
            return on, rec
        r.line(docked + 35.0, "info", "battery_monitor", f"電量 {pct - 1}%", robot=robot)
        failed = docked + 60.3
        r.line(failed, "error", "task_agent", "❌ 狀態 WAITING_CHARGE 等待逾時（60.3s > 60.0s），強制回到 IDLE", robot=robot)
    say(r, robot, failed, [(0.01, "info", "task_agent", "🔌 dock_trip: 'ACTIVE' → 'FAILED'"),
                           (0.05, "info", "RobotStateBroadcaster", "🔌 dock_trip → 'FAILED'"),
                           (0.06, "warn", "RobotStateBroadcaster", "🔄 task_agent 對樁、離樁失敗：sequence.state → fail")])
    r.status(failed + 0.5, robot, "RUNNING", "FAIL")
    r.ev(failed + 0.9, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="failed")
    r.ev(failed + 1.0, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=charger, reason="fail")
    rec["done"] = failed + 0.9
    return failed + 0.5, rec


def charging(r, robot, charger, pct, on, until, rate=5.0):
    """充電中（RobotStateBroadcaster 照 BatteryInfo 回報 is_charging）：每分鐘 rate%，記到 until；回傳充到 resume_pct（80%）的時間（沒到是 None）。"""
    k, t, resume = 1, on + 60.0, None
    while t < until:
        now = min(100, pct + int(rate * k))
        r.line(t, "info", "charger", f"充電中，電量 {now}%（{charger}）", robot=robot)
        if now >= 80 and resume is None:
            resume = t
            break
        k, t = k + 1, t + 60.0
    return resume


def battery_low(r, robot, t, pcts):
    """電量慢慢掉到低電量門檻以下（每分鐘一行，最後一行是低電量）。"""
    for k, pct in enumerate(pcts):
        last = k == len(pcts) - 1
        r.line(t - 60.0 * (len(pcts) - 1 - k) - (0.5 if last else 0.0), "warn" if last else "info", "battery_monitor",
               f"電量 {pct}%，低電量" if last else f"電量 {pct}%", robot=robot)


def charger_no_power(r, iid, t, robot, here, charger, pct):
    """充電樁沒有輸出（排查手冊的「回報故障」會照它說成車的故障——原因其實在充電樁）：charger 的電源跳脫了；robot 電量低、自動充電派它去 charger，
    對樁成功（車本身沒壞），可是一直沒有開始充電，等 60 秒逾時失敗、回報 fail（dock_trip 的 no_power）。回傳 (FAIL 的時間, 答案)。"""
    battery_low(r, robot, t - 5.0, (pct + 2, pct + 1, pct))
    failed, rec = dock_trip(r, t, robot, here, charger, pct, r.rng.uniform(34, 42), "no_power")
    over = {"robots": {robot: {"is_charging": False}},
            "occupancies": {robot: [{"robot_id": robot, "kind": "node", "resource_id": charger, "edge_ids": [], "basis": "docked", "confirmed": True,
                                     "since": r.wall(rec["arrived"] + 20.0).timestamp()}]}}
    return failed, key(
        iid, False, [robot], rec["package"], f"{robot} 去 {charger} 充電，回報故障了，原因是什麼？要怎麼處理？",
        f"{charger} 號充電樁沒有輸出（沒有供電）：{robot} 到 {charger} 對樁完成（robot_{robot}.log：🔌 對樁完成（{charger}），等開始充電），可是一直沒有開始"
        f"充電（robot_state 的 is_charging 一直不是 true，電量還在往下掉），等 charge_confirm_timeout_sec 60 秒逾時（❌ 狀態 WAITING_CHARGE 等待逾時"
        f"（60.3s > 60.0s）），這一趟判失敗、回報 fail（REG_ROBOT_STATUS RUNNING→FAIL），distribute 放掉它的去充電（DST_ROBOT_RELEASED reason=failed）；"
        f"車本身沒有壞（對樁成功）",
        [f"robot_{robot}.log：🔌 對樁完成（{charger}），等開始充電（robot_state 的 is_charging）",
         f"robot_{robot}.log：❌ 狀態 WAITING_CHARGE 等待逾時（60.3s > 60.0s），強制回到 IDLE", f"REG_ROBOT_STATUS robot={robot} prev=RUNNING next=FAIL",
         f"DST_ROBOT_RELEASED robot={robot} … reason=failed"],
        f"到 {charger} 檢查充電樁的電源（斷路器、插頭），修好之前先別讓車去 {charger}；{robot} 在現場復位、回到 standby 之後再派去另一座充電",
        [["充電樁", "充電站", "充電座"], ["沒有輸出", "沒輸出", "沒電", "斷電", "跳脫", "沒有供電", "沒供電", "沒有開始充電", "沒開始充電", "沒有充電", "沒充電",
                                       "不充電", "is_charging"]],
        [["電源", "斷路器", "供電", "檢查充電樁", "檢查充電站", f"檢查 {charger}"]],
        [{"file": f"robot_{robot}.log", "all": ["對樁完成", "等開始充電"]}, {"file": f"robot_{robot}.log", "all": ["WAITING_CHARGE", "等待逾時"]}],
        ("REG_ROBOT_STATUS", f"robot={robot}", failed - 1, failed + 1), over)


def dock_marker(r, iid, t, robot, here, charger, pct):
    """充電樁的標記被遮住（排查手冊查得到的那一種：回報故障）：robot 電量低、自動充電派它去 charger，到了之後 LocalDock 在預備點等不到充電樁的觀測，
    dock_robot 回 904 DOCK_NOT_DETECTED，重送一次還是 904，判對樁失敗、回報 fail（dock_trip 的 no_marker）。回傳 (FAIL 的時間, 答案)。"""
    battery_low(r, robot, t - 5.0, (pct + 2, pct + 1, pct))
    failed, rec = dock_trip(r, t, robot, here, charger, pct, r.rng.uniform(32, 40), "no_marker")
    over = {"occupancies": {robot: [{"robot_id": robot, "kind": "node", "resource_id": charger, "edge_ids": [], "basis": "staging", "confirmed": True,
                                     "since": r.wall(rec["arrived"]).timestamp()}]}}
    return failed, key(
        iid, False, [robot], rec["package"], f"{robot} 去 {charger} 充電，回報故障了，原因是什麼？要怎麼處理？",
        f"{robot} 到 {charger} 之後對樁失敗：LocalDock 在預備點看不到充電樁的標記（dock_robot 回 904 DOCK_NOT_DETECTED），重送一次還是 904（robot_{robot}.log："
        f"❌ 對樁失敗：dock_robot error_code=904, error_msg=DOCK_NOT_DETECTED），這一趟判失敗、回報 fail（REG_ROBOT_STATUS RUNNING→FAIL），distribute 放掉"
        f"它的去充電（DST_ROBOT_RELEASED reason=failed）；多半是 {charger} 的對樁標記被東西擋住、遮住",
        [f"robot_{robot}.log：🔁 對樁失敗（error_code=904, error_msg=DOCK_NOT_DETECTED），重送 dock_robot",
         f"robot_{robot}.log：❌ 對樁失敗：dock_robot error_code=904, error_msg=DOCK_NOT_DETECTED（目標 {charger}，重試 1 次）",
         f"REG_ROBOT_STATUS robot={robot} prev=RUNNING next=FAIL", f"DST_ROBOT_RELEASED robot={robot} … reason=failed"],
        f"到 {charger} 檢查充電樁的對樁標記（有沒有被擋住、遮住、髒污），清掉之後在 {robot} 上復位（回到 standby），再讓它去充電",
        [["對樁", "dock", "904"], ["偵測", "看不到", "DOCK_NOT_DETECTED", "NOT_DETECTED", "標記", "觀測"]],
        [["標記", "遮", "擋住", "清潔", "清掉", "移開"]],
        [{"file": f"robot_{robot}.log", "all": ["對樁失敗", "904"]}],
        ("REG_ROBOT_STATUS", f"robot={robot}", failed - 1, failed + 1), over)


def fixed_charger(r, iid, robot, here, low, owner, charger, sitter, other, set_at):
    """每台車固定的充電站：set_at 時管理者在自動調度分頁把 charger 指定給 owner（WEB_AUTO_DISPATCH_UPDATED changes=fixed_chargers:…，
    auto_dispatch_routes.py:225-253；RM 約 5 秒後讀到，記 RSM_FIXED_SPOTS，resource_ledger.py:1422-1435）。指定了的只去那一座，沒指定的不挑別台指定的
    （_allowed，:1414-1419；自動充電挑充電站時只看能去的，:1564-1610）；robot 閒置、電量掉到充電門檻以下，能去的只有 other，other 有 sitter 在充
    （還沒到 80%，不讓出：_charger_yields 只請到了 resume_pct 的車讓），charger 空著也不能用，原地等（RSM_AUTO_CHARGE_NONE）。"""
    r.ev(set_at, "info", "fastapi_resource_bridge", "WEB_AUTO_DISPATCH_UPDATED", actor="admin", changes={"fixed_chargers": {owner: charger}})
    r.ev(set_at + 3.6, "info", "resource_monitor", "RSM_FIXED_SPOTS", chargers={owner: charger}, parking={})
    battery_low(r, robot, low, (31, 30, 29))
    none_at = low + 0.5
    r.ev(none_at, "warn", "resource_monitor", "RSM_AUTO_CHARGE_NONE", robot=robot, at=here, battery_pct=29.0, below="low")
    over = {"robots": {sitter: {"is_charging": True}}, "stations": {charger: {"occupants": [], "users": [], "granted": [], "queue": []}}}
    return key(
        iid, False, [robot, owner, sitter], "", f"{robot} 電量 29%，一直沒去充電，為什麼？要怎麼處理？",
        f"{r.wall(set_at).strftime('%H:%M')} 管理者在自動調度分頁把 {charger} 號充電站指定給 {owner}（每台車固定的充電站：WEB_AUTO_DISPATCH_UPDATED "
        f"changes=fixed_chargers:{owner}:{charger}、RSM_FIXED_SPOTS chargers={owner}:{charger}）；指定了之後，沒指定的車不挑別台指定的充電站，{robot} 只能去 {other}"
        f"——{other} 有 {sitter} 在充、還沒到 80%（DST_BATTERY_HOLD robot={sitter} reason=charging）——所以 {charger} 空著 {robot} 也不能用，原地等"
        f"（RSM_AUTO_CHARGE_NONE robot={robot} at={here} below=low）",
        [f"WEB_AUTO_DISPATCH_UPDATED actor=admin changes=fixed_chargers:{owner}:{charger}", f"RSM_FIXED_SPOTS chargers={owner}:{charger}",
         f"RSM_AUTO_CHARGE_NONE robot={robot} at={here} battery_pct=29 below=low", f"DST_BATTERY_HOLD robot={sitter} reason=charging",
         f"resources.json：{charger} 號站 occupants、granted 都是空的"],
        f"在自動調度分頁拿掉 {charger} 的指定（或改成大家都能用的安排），{robot} 就挑得到 {charger}；急的話手動派 {robot} 去 {charger} 充電；之後要指定前先確認"
        f"其他車還有充電站可以用",
        [["固定", "指定", "fixed_chargers", "FIXED_SPOTS", "專用"]],
        [["拿掉", "取消", "移除", "改掉", "手動", "派"]],
        [{"file": "*", "all": ["WEB_AUTO_DISPATCH_UPDATED", "fixed_chargers"]}, {"file": "*", "all": ["RSM_FIXED_SPOTS", f"{owner}:{charger}"]}],
        ("RSM_AUTO_CHARGE_NONE", robot, none_at - 1, none_at + 1), over)


def estop(r, robot, t, station, edge, mission):
    """急停被按下（MON 的 EMERGENCY_STOP）：安全控制閂鎖（ESTOP_LATCHED），TaskAgent 暫停移動中的任務（續行點 PATH）、發 /cmd_stop（task_agent.py:530-562）；
    RobotStateBroadcaster 在暫停期間報 safety（RobotStateBroadcaster.py:83、:599-608），/cmd_stop 時停在路段中間的留著那一段（:530-557）。
    第 0 秒是 registry 記 SAFETY 的那一刻。"""
    say(r, robot, t, [(-0.4, "warn", "safety_motion_controller", gate("ESTOP_LATCHED", True, ["ESTOP_LATCHED"], "EMERGENCY_STOP", 0.0)),
                      (-0.35, "warn", "task_agent", ta_safety("NORMAL", "ESTOP", "ESTOP_LATCHED", 0.0, ["ESTOP_LATCHED"], "EMERGENCY_STOP", "EXECUTING")),
                      (-0.34, "error", "task_agent", f"🛑 [safety] 急停閂鎖，暫停任務 (當前狀態: EXECUTING, 目標: {station}, 續行點: PATH)；發布 /cmd_stop，"
                                                     "復位後下繼續指令（/task_agent/resume）才續行"),
                      (-0.3, "info", "RobotStateBroadcaster", "🛡️ safety_mode → ESTOP"),
                      (-0.29, "info", "RobotStateBroadcaster", "⏸️ task_suspended → True"),
                      (-0.28, "info", "RobotStateBroadcaster", "🛑 收到 /cmd_stop：清除 station_sequence，sequence.state → standby"),
                      (-0.27, "info", "RobotStateBroadcaster", f"📍 停在路段 {edge} 中間：/{robot}/robot_state 的 current_edge 留著這一段，走到任一端或收到新的序列才清掉"),
                      (-0.25, "warn", "GlobalPlanner", f"[GP] cmd_stop：中止任務 {mission}"),
                      (0.2, "warn", "safety_motion_controller", gate("ESTOP_LATCHED", True, ["ESTOP_LATCHED", "NO_CMD_VEL_RAW"], "EMERGENCY_STOP", 0.0))])


def estop_reset(r, robot, t, station, released):
    """急停鈕放開（reaction 回到 NONE，閂鎖照舊），released 秒後現場復位（/system/safety_reset，safety_motion_controller.py:330-356）：閂鎖解除、安全控制回到
    NORMAL；暫停中的任務不會自己走，TaskAgent 等現場人員下繼續指令（task_agent.py:564-574）。第 0 秒是復位的那一刻。"""
    say(r, robot, t, [(-released, "warn", "safety_motion_controller", gate("ESTOP_LATCHED", True, ["ESTOP_LATCHED", "NO_CMD_VEL_RAW"], "NONE", 0.0)),
                      (0.0, "info", "safety_motion_controller", "event=GATE_RESET_ACCEPTED source=field_operator"),
                      (0.01, "info", "safety_motion_controller", gate("NORMAL", False, ["NO_CMD_VEL_RAW"], "NONE", 1.0)),
                      (0.05, "info", "task_agent", ta_safety("ESTOP", "NORMAL", "NORMAL", 1.0, ["NO_CMD_VEL_RAW"], "NONE", "SUSPENDED")),
                      (0.06, "info", "task_agent", f"⏯️ [safety] ESTOP 解除；任務暫停中（續行點 PATH，目標 {station}），等現場人員下繼續指令（/task_agent/resume）"),
                      (0.1, "info", "RobotStateBroadcaster", "🛡️ safety_mode → NORMAL")])


def resume(r, robot, t, station):
    """現場人員下繼續指令（/task_agent/resume，task_agent.py:1043-1063）：從續行點重新算路、續行；第 0 秒是 registry 記 RUNNING 的那一刻。"""
    say(r, robot, t, [(-0.6, "info", "task_agent", f"▶️ [resume] 收到繼續指令（來源: field_operator），續行任務（續行點 PATH，目標 {station}）"),
                      (-0.5, "info", "RobotStateBroadcaster", "⏸️ task_suspended → False")])


def estop_no_resume(r, iid, t, robot, here, pkg, station, edge, reset_after, resume_at):
    """急停復位之後沒有人下繼續指令（排查手冊的「停住：安全模式」會照它說成保護區有障礙物——原因其實是在等繼續指令）：robot 往 station 的路上被碰到
    急停（estop），reset_after 秒後現場復位（estop_reset），可是沒有人下繼續指令（/task_agent/resume 只有現場用指令列送，網頁與調度系統沒有入口）；
    任務暫停中 RobotStateBroadcaster 一直報 safety，registry 一直是 SAFETY，停著超過 10 秒 RM 判停滯（safety_stopped）。resume_at 時現場的人來下繼續指令，
    繼續做完。回傳 (做完的時間, 站, 答案)。"""
    _, start, rec = dispatch(r, t, robot, pkg, station, here)
    stop = start + r.rng.uniform(16, 20)
    mission = 40 + r.rng.randrange(1, 50)
    estop(r, robot, stop, station, edge, mission)
    r.status(stop, robot, "RUNNING", "SAFETY")
    estop_reset(r, robot, stop + reset_after, station, 1.0)
    stalled = stop + 10.4
    r.ev(stalled, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=edge, reason="safety_stopped")
    resume(r, robot, resume_at, station)
    r.status(resume_at, robot, "SAFETY", "RUNNING")
    recovered(r, resume_at + 0.4, robot, edge, "safety_stopped", stalled)
    end = arrive_done(r, resume_at + r.rng.uniform(18, 26), robot, rec)
    over = {"occupancies": {robot: [{"robot_id": robot, "kind": "edge", "resource_id": edge, "edge_ids": [edge], "basis": "on_edge", "confirmed": True,
                                     "since": r.wall(stop).timestamp()}]}}
    return end, station, key(
        iid, False, [robot], pkg, f"{robot} 停在路上很久，{pkg} 一直沒完成，原因是什麼？要怎麼處理？",
        f"{robot} 在往 {station} 站的路上（{edge}）被按了急停（robot_{robot}.log：GATE_STATE_CHANGED mode=ESTOP_LATCHED reaction=EMERGENCY_STOP；🛑 急停閂鎖，"
        f"暫停任務…續行點: PATH），{reset_after:.0f} 秒後現場復位了（GATE_RESET_ACCEPTED source=field_operator；⏯️ ESTOP 解除；任務暫停中，等現場人員下"
        f"繼續指令（/task_agent/resume）），可是沒有人下繼續指令：急停暫停的任務復位之後不會自己走，機器人在暫停中一直報 safety（REG_ROBOT_STATUS "
        f"RUNNING→SAFETY），停著超過 10 秒被判停滯（RSM_STALLED reason=safety_stopped）——不是保護區有障礙物",
        [f"robot_{robot}.log：🛑 [safety] 急停閂鎖，暫停任務 (當前狀態: EXECUTING, 目標: {station}, 續行點: PATH)",
         f"robot_{robot}.log：event=GATE_RESET_ACCEPTED source=field_operator",
         f"robot_{robot}.log：⏯️ [safety] ESTOP 解除；任務暫停中（續行點 PATH，目標 {station}），等現場人員下繼續指令（/task_agent/resume）",
         f"RSM_STALLED robot={robot} resource={edge} reason=safety_stopped"],
        f"在 {robot} 上下繼續指令（/task_agent/resume，例如 ros2 topic pub --once /task_agent/resume std_msgs/msg/String \"{{data: field_operator}}\"），"
        f"它會從續行點重新算路、繼續；網頁與調度系統沒有這個入口，要在車上下；之後急停復位時同時下繼續指令",
        [["繼續指令", "resume", "續行"], ["急停", "ESTOP", "閂鎖", "復位", "暫停中"]],
        [["resume", "繼續指令", "下繼續"]],
        [{"file": f"robot_{robot}.log", "all": ["等現場人員下繼續指令"]}, {"file": f"robot_{robot}.log", "all": ["GATE_RESET_ACCEPTED"]},
         {"file": f"robot_{robot}.log", "all": ["急停閂鎖", "暫停任務"]}],
        ("RSM_STALLED", robot, stalled - 1, stalled + 1), over)


def estop_blip(r, t, robot, here, pkg, station, edge):
    """差一點的：被碰到急停，4 秒後復位、現場的人隨即下繼續指令——安全模式不到 10 秒，不判停滯。回傳 (做完的時間, 站, 差一點的紀錄)。"""
    _, start, rec = dispatch(r, t, robot, pkg, station, here)
    stop = start + r.rng.uniform(12, 16)
    estop(r, robot, stop, station, edge, 40 + r.rng.randrange(1, 50))
    r.status(stop, robot, "RUNNING", "SAFETY")
    estop_reset(r, robot, stop + 4.0, station, 1.0)
    resume(r, robot, stop + 6.3, station)
    r.status(stop + 6.3, robot, "SAFETY", "RUNNING")
    end = arrive_done(r, stop + 6.3 + r.rng.uniform(15, 20), robot, rec, work=5.0)
    return end, station, {"what": f"{robot} 被碰到急停，4 秒後復位、隨即下繼續指令（安全模式 6 秒，不到停滯的 10 秒）", "at": r.wall(stop).isoformat()}


def restore_failed(r, iid, robot, here, t, pkg, client, stations, down, crash, up):
    """orchestrtor 的行程重新啟動時資料庫連不上（工作包接不回）：平台送來的 pkg（三站）做到第二站。down 時資料庫（PostgreSQL）停了：event_recorder
    寫不進去、放回佇列（ERC_DB_LOST、ERC_DB_UNAVAILABLE，之後補寫），orchestrtor 的背景寫入寫不進去（ORC_STORE_FAILED；package_store.py:213-243）。
    crash 時 orchestrtor 的行程結束了，launch 重新帶起（respawn），lifecycle manager 看到新的行程、帶到 active（RLM_RESPAWN_DETECTED、kind=recover；
    lifecycle_manager_node.py:231-251）。「重新啟動時接回工作包」開著，可是行程啟動後第一次 configure 要從資料庫讀，連不上（ORC_RESTORE_FAILED
    error=連不上資料庫：OperationalError；orchestrtor_node.py:176-210，package_store.py:105-114）：這一次不接回；同一個行程裡的軟重啟才從記憶體接回
    （orchestrtor.md ORC-F58）。configure 時請 distribute 放掉上一次留下的（orchestrtor_restarted：已 confirm 的不動、保留放掉）；dispatch_api 看到
    run_id 換了，把收下、還在執行的標成中止（API_WP_ABORTED detected_by=run_id；dispatch_api/ledger.py:373-388）。車上那一站照樣做完、回報，
    orchestrtor 已經不認得（只有 ORC_TASK_FIN_RECEIVED、沒有 ORC_ITEM_DONE），第三站不會派。up 時資料庫回來（ERC_DB_CONNECTED、ORC_STORE_RECOVERED）。
    回傳 (車做完第二站的時間、停的站, 答案)。"""
    run = f"{r.rng.getrandbits(32):08x}"
    r.ev(t, "info", "dispatch_api", "API_WP_ACCEPTED", package=pkg, client=client, stations=stations, loop_count=1)
    r.ev(t + 0.05, "info", "orchestrtor", "ORC_PACKAGE_RECEIVED", package=pkg, stations=stations, loop=False, loop_count=None, task_type="regular",
         task_level="normal", assign="")
    plan = ((t + 2.6, r.rng.uniform(30, 38), 20.0), (None, r.rng.uniform(30, 36), None))      # 每一站：指派、路上幾秒、作業幾秒
    at, done = here, None
    for i, (assigned, travel, work) in enumerate(plan):
        item, st = r.item_id(pkg, i, i + 1, run), stations[i]
        assigned = assigned if assigned is not None else done + 3.0
        if i:
            r.ev(done + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=r.item_id(pkg, 0, 1, run), robot=robot, package=pkg, station=stations[0],
                 index=f"1/{len(stations)}")
        inc.receive(r, assigned - 2.0, item, pkg, st)
        r.ev(assigned, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="reserved" if i else "auto")
        r.ev(assigned + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=st, item=item, waited_sec=0.0, reason="free")
        inc.handshake(r, assigned + 1.0, item, robot, st)
        if not i:
            r.ev(assigned + 1.55, "info", "distribute", "DST_ROBOT_RESERVED", robot=robot, package=pkg, task=item)
        start = assigned + 2.0
        r.status(start, robot, "STANDBY", "RUNNING")
        if at in inc.TYPES:
            r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=at, seconds=float(r.rng.randrange(20, 90)))
        r.line(start + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {st}", robot=robot)
        arrived = start + travel
        r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=st, item=item)
        r.status(arrived + 0.5, robot, "RUNNING", "STANDBY")
        done = arrived + work if work is not None else crash + r.rng.uniform(35, 45)
        r.line(arrived + 0.8, "info", "task_agent", f"到站 {st}（task_id={item}），開始站點作業", robot=robot)
        r.ev(done, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
        r.ev(done + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
        r.ev(done + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
        r.work.setdefault(robot, []).append({"item": item, "package": pkg, "station": st, "assigned": assigned, "confirmed": assigned + 1.5,
                                             "running": start, "arrived": arrived, "done": done})
        at = st
    er, lm = "event_recorder", "rmf_lifecycle_manager"
    r.ev(down + 0.4, "warn", er, "ERC_DB_LOST", err="OperationalError", detail="server closed the connection unexpectedly", backlog=r.rng.randrange(30, 60))
    r.ev(down + 1.5, "warn", er, "ERC_DB_UNAVAILABLE", err="OperationalError",
         detail='connection to server at "127.0.0.1", port 5432 failed: Connection refused', retry_sec=2.0)
    first = t + 2.6 + plan[0][1] + 2.0 + 20.0 + 0.45          # 第一站做完：ORC_ITEM_DONE 與下一站的派出要寫進資料庫
    r.ev(max(first, down) + 0.3, "warn", "orchestrtor", "ORC_STORE_FAILED", error="寫不進工作包：OperationalError", pending=1)
    r.ev(crash + 0.8, "warn", lm, "RLM_NODE_UNHEALTHY", node="orchestrtor", problem="unresponsive", state=None, pid=None)
    back = crash + 3.1                                         # launch 2 秒後重新帶起，下一輪監看看到新的行程
    r.ev(back, "warn", lm, "RLM_RESPAWN_DETECTED", node="orchestrtor", old_pid=4127, pid=5318)
    r.ev(back + 0.01, "info", lm, "RLM_SEQUENCE_STARTED", kind="recover", nodes=["orchestrtor"], mode=None, reason="respawn detected")
    r.ev(back + 0.35, "info", "orchestrtor", "ORC_STARTED", robots=list(inc.ROBOTS))
    r.ev(back + 0.36, "warn", "orchestrtor", "ORC_RESTORE_FAILED", error="連不上資料庫：OperationalError")
    r.ev(back + 0.38, "info", "orchestrtor", "ORC_RELEASE_SENT", package="", item="", reason="orchestrtor_restarted")
    r.ev(back + 0.40, "info", "distribute", "DST_RELEASE_RECEIVED", package="", item="", reason="orchestrtor_restarted")
    r.ev(back + 0.41, "info", "distribute", "DST_RESERVATION_RELEASED", robot=robot, package=pkg, reason="orchestrtor_restarted")
    r.ev(back + 0.42, "info", lm, "RLM_TRANSITION", node="orchestrtor", transition="configure", result="ok", took_ms=402)
    r.ev(back + 0.46, "info", lm, "RLM_TRANSITION", node="orchestrtor", transition="activate", result="ok", took_ms=37)
    r.ev(back + 0.47, "info", lm, "RLM_NODE_DONE", node="orchestrtor", ok=True, outcome="active", detail="", state="active", respawned=False, took_ms=455)
    r.ev(back + 0.48, "info", lm, "RLM_SEQUENCE_DONE", kind="recover", ok=["orchestrtor"], failed=[], took_ms=467)
    r.ev(back + 1.6, "warn", "orchestrtor", "ORC_STORE_FAILED", error="連不上資料庫：OperationalError", pending=0)
    aborted = back + 2.3
    r.ev(aborted, "warn", "dispatch_api", "API_WP_ABORTED", package=pkg, client=client, detected_by="run_id")
    r.ev(up + 0.5, "info", er, "ERC_DB_CONNECTED", applied="", backlog=r.rng.randrange(1500, 2500), dropped=0, target="rmf@127.0.0.1:5432/rmf")
    r.ev(up + 1.2, "info", "orchestrtor", "ORC_STORE_RECOVERED", written=1)
    hm = lambda x: r.wall(x).strftime("%H:%M")
    return (done + 0.6, stations[1]), key(
        iid, False, [], pkg, f"平台送來的 {pkg} 做到一半被標成中止，為什麼？要怎麼處理？",
        f"{hm(back)} orchestrtor 的行程重新啟動了（行程結束、launch 重新帶起，lifecycle manager 帶回 active：RLM_RESPAWN_DETECTED node=orchestrtor、"
        f"RLM_SEQUENCE_STARTED kind=recover）；這時資料庫（PostgreSQL）連不上——{hm(down)} 起就斷了（ERC_DB_LOST、ORC_STORE_FAILED 寫不進工作包）——"
        f"新的行程第一次 configure 讀不到存起來的工作包（ORC_RESTORE_FAILED error=連不上資料庫：OperationalError），沒有接回；dispatch_api 看到 orchestrtor "
        f"的 run_id 換了，把 {pkg} 標成中止（API_WP_ABORTED detected_by=run_id）。「重新啟動時接回工作包」是開著的（沒有 ORC_RESTORE_OFF），接不回是因為資料庫"
        f"連不上；{robot} 手上那一站照樣做完，但 orchestrtor 已經不認得，第 3 站不會派",
        [f"ORC_RESTORE_FAILED error=連不上資料庫：OperationalError", "ORC_STORE_FAILED error=寫不進工作包：OperationalError", "ERC_DB_LOST err=OperationalError",
         "RLM_RESPAWN_DETECTED node=orchestrtor", f"API_WP_ABORTED package={pkg} … detected_by=run_id"],
        f"等資料庫恢復（看到 ERC_DB_CONNECTED、ORC_STORE_RECOVERED），再請平台從還沒做的第 3 站（{stations[2]}）重新送 {pkg}；資料庫斷線時不要重新啟動 "
        f"orchestrtor（重新啟動前先確認資料庫連得上），也查資料庫為什麼停了",
        [["資料庫", "PostgreSQL", "postgres", "DB"], ["連不上", "讀不到", "斷線", "斷了", "RESTORE_FAILED", "沒有接回", "接不回", "沒接回"],
         ["orchestrtor", "orchestrator"]],
        [["重新送", "重送", "再送", "重新派"]],
        [{"file": "*", "all": ["ORC_RESTORE_FAILED"]}, {"file": "*", "all": ["ORC_STORE_FAILED"]}, {"file": "*", "all": ["ERC_DB_LOST"]}],
        ("API_WP_ABORTED", pkg, aborted - 1, aborted + 1))


def map_reload(r, at, refused):
    """地圖換成新版之後，現場在 at（{車: 秒}）的時候請每台車的 GlobalPlanner 重新讀站點檔（~/reload_map，GlobalPlannerNode.py:447-485）：閒著的換掉路網、
    重發 /map_version（:497-514）；refused 那台在跑任務，拒絕（任務進行中：任務結束後再重新讀站點檔），GlobalPlanner 不會自己再讀。"""
    for robot, t in sorted(at.items()):
        if robot == refused:
            r.line(t, "warn", "GlobalPlanner", "[GP] 重新讀站點檔：任務進行中：任務結束後再重新讀站點檔", robot=robot)
            continue
        say(r, robot, t, [(0.0, "info", "GlobalPlanner", "[GP] 拓撲圖已發布：58 節點，64 邊"),
                          (0.01, "info", "GlobalPlanner", "[GP] /station_list：24 個站點"),
                          (0.02, "info", "GlobalPlanner", "[GP] /map_version：Plant3 v8，3f9c0a7d21be"),
                          (0.03, "info", "GlobalPlanner", "[GP] 重新讀站點檔：已重新讀 Plant3.geojson：24 個站點（原本 24 個）")])


def idle_at(r, robot, lo, hi):
    """robot 在 [lo, hi] 之間第一個連續 5 秒沒有在跑（registry 不是 RUNNING）的時間；都在跑時 None。"""
    marks = [(t, nxt) for t, rb, _, nxt in sorted(r.changes) if rb == robot]
    run = lambda x: next((nxt for t, nxt in reversed(marks) if t <= x), "STANDBY") == "RUNNING"
    return next((x for x in (lo + 0.5 * k for k in range(int((hi - lo) * 2) + 1))
                 if not any(run(x + d) for d in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0))), None)


def robot_map_old(r, iid, t, robot, here, pkg, station, mission, dist, refused_at):
    """機器人的地圖比調度系統的舊：地圖換成 Plant3 v8（18 站移了位置）之後，robot 的 GlobalPlanner 在 refused_at 拒絕重新讀站點檔（那時在跑任務，
    map_reload），一直用舊版。這一趟派它去 station：TaskAgent 照名稱解析站點、GlobalPlanner 照舊版的座標開過去、回報到站（✅ 任務完成）、回報完成，
    orchestrtor 照樣記做完；實際離調度系統（新版）的那一點有 dist m，超過回報可信的 report_max_m（1 m）——RM 不相信它回報的點與路段（_believable，
    resource_ledger.py:772-803），離每一點都超過 near_radius_m，判定位不到（RSM_UNLOCATED，:837-853；在 estimate_max_m 3 m 內，推估佔用那一點，
    :930-944）；持有 station 使用權的那一筆沒到站就不見了（RSM_GRANT_DROPPED reason=withdrawn）。回傳 (做完的時間, 答案)。"""
    item, start, rec = dispatch(r, t, robot, pkg, station, here)
    arrived = start + r.rng.uniform(30, 38)
    say(r, robot, start, [(0.25, "info", "GlobalPlanner", f"[GP] 收到路徑請求 mission={mission} goal_node={station} goal_xy=(None,None) yaw=90.0°")])
    say(r, robot, arrived, [(-0.05, "info", "GlobalPlanner", f"[GP] 任務 {mission} 全段完成"),
                            (0.0, "info", "task_agent", f"✅ 任務完成，到達站點 {station}"),
                            (0.01, "info", "task_agent", f"📮 已回報任務執行完成: task_id={item}"),
                            (0.02, "info", "RobotStateBroadcaster", "🔄 sequence.state → standby")])
    r.status(arrived + 0.5, robot, "RUNNING", "STANDBY")
    rec["arrived"], done = arrived, arrived + 0.1
    r.ev(done, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
    r.ev(done + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
    r.ev(done + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
    r.ev(done + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=pkg, station=station, index="1/1")
    r.ev(done + 0.41, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=1)
    rec["done"] = done
    unloc = arrived + 1.2
    r.ev(unloc, "warn", "resource_monitor", "RSM_UNLOCATED", robot=robot, nearest=station, distance_m=dist)
    r.ev(unloc + 0.05, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot=robot, resource=station, item=item, reason="withdrawn")
    over = {"robots": {robot: {"activity": "idle"}}, "stations": {station: {"occupants": [], "users": []}},
            "occupancies": {robot: [{"robot_id": robot, "kind": "node", "resource_id": station, "edge_ids": [], "basis": "estimated", "confirmed": False,
                                     "since": r.wall(unloc).timestamp()}]}}
    hm = r.wall(refused_at).strftime("%H:%M")
    return done + 0.6, key(
        iid, False, [robot], pkg, f"{robot} 剛做完到 {station} 的 {pkg}，調度系統說它定位不到，為什麼？要怎麼處理？",
        f"{robot} 的導航地圖還是舊版：地圖換成 Plant3 v8（{station} 站移了位置）之後，{hm} 現場請每台車重新讀站點檔，別台都讀到 v8"
        f"（[GP] /map_version：Plant3 v8），{robot} 那時在跑工作包，GlobalPlanner 拒絕（robot_{robot}.log：[GP] 重新讀站點檔：任務進行中：任務結束後再重新讀"
        f"站點檔），之後沒有再讀，一直用舊的路網；這一趟它照舊版 {station} 的位置開過去、回報到站（✅ 任務完成，到達站點 {station}），實際離調度系統（新版）"
        f"的 {station} 有 {dist} m，超過回報可信的 1 m（report_max_m），RM 不相信它的回報，判定位不到（RSM_UNLOCATED nearest={station} distance_m={dist}），"
        f"也沒看到它到站（RSM_GRANT_DROPPED reason=withdrawn）",
        [f"robot_{robot}.log：[GP] 重新讀站點檔：任務進行中：任務結束後再重新讀站點檔", "別台的 log：[GP] /map_version：Plant3 v8",
         f"robot_{robot}.log：✅ 任務完成，到達站點 {station}", f"RSM_UNLOCATED robot={robot} nearest={station} distance_m={dist}",
         f"RSM_GRANT_DROPPED robot={robot} resource={station} … reason=withdrawn"],
        f"趁 {robot} 閒著叫它重新讀站點檔（/{robot}/GlobalPlanner/reload_map，確認 log 寫 /map_version：Plant3 v8），再把它開到新的 {station} 或最近的點；"
        f"確認 {station} 那一站的作業有沒有真的做到；之後換地圖時確認每一台都讀到新版",
        [["地圖", "站點檔", "map", "路網"], ["舊", "沒更新", "沒有更新", "沒讀", "沒有讀", "版本", "v7", "v8", "拒絕", "任務進行中"]],
        [["重新讀", "reload", "更新地圖", "換成新", "v8"]],
        [{"file": f"robot_{robot}.log", "all": ["重新讀站點檔", "任務進行中"]}],
        ("RSM_UNLOCATED", robot, unloc - 1, unloc + 1), over)


# ================================================================ 第六、七班的事：沒看過的原因（照 fih_rmf_system 與 amr_base_sw 701a1774b 的程式，都只讀；
# 下面的「檔名:行號」都是那一版）。設定照真的系統寫：系統參數頁整頁存檔（save_tuning：WEB_TUNING_UPDATED 照畫面的順序列這一頁每一個參數「路徑:值」，
# 沒改的也列，「衝突解決」卡片的 H、L 兩個門檻跟檔案一樣時不列；不寫是誰改的、也不寫舊值；網頁只檢查是不是數字，tuning_routes.py:406-429）、自動調度
# 分頁一次改一個（set_auto：WEB_AUTO_DISPATCH_UPDATED actor changes，auto_dispatch_routes.py:251-253，要 admin）。這兩班有 r.settings：每一件推的
# 那一刻的 GET /api/tuning、/api/auto_dispatch 照它寫（settings_at；格式照 tuning_routes.py:33-64、:254-275 與 auto_dispatch_routes.py:48-113、:202-225，
# 參數的說明 doc 照抄 PARAM_DOCS，TUNING_DOCS；2026-12-16 以前寫空的）；前五班沒有，不寫。
TUNING_FILE = "/home/robot/amr_ws/src/fih_rmf_system/config/tuning.yaml"
# 系統參數頁列的參數：(路徑, 網頁上的名稱, tuning.yaml 的值)（tuning_routes.py 的 PARAM_DOCS、config/tuning.yaml）
TUNING_PAGE = (("predictor.v_mps", "預測的行駛速度（公尺/秒）", 0.7), ("predictor.omega_max_radps", "預測的轉向速度（弧度/秒）", 0.5),
               ("scheduler.station_margin_ms", "站點的時間間隔（毫秒）", 8000), ("scheduler.edge_margin_ms", "同向路段的時間間隔（毫秒）", 4000),
               ("scheduler.max_delay_threshold_iter", "每次排程最多處理幾個衝突", 2000), ("scheduler.min_speed_threshold_mps", "最低速限（公尺/秒）", 0.15),
               ("scheduler.max_speed_limit_mps", "最高速限（公尺/秒）", 1.2), ("scheduler.l2_window_ms", "分段減速攤延遲的範圍（毫秒）", 30000),
               ("scheduler.l2_trigger_delay_ms", "局部減速的時間差上限（毫秒）", 5500), ("scheduler.l2_distribute_ratio", "分段減速攤延遲的比例", 1.0),
               ("scheduler.l3_min_lead_ms", "站點等候的站至少多久之後才到（毫秒）", 3000), ("scheduler.l3_search_horizon_ms", "站點等候往前找站的範圍（毫秒）", 30000),
               ("scheduler.l3_min_clearance_m", "站點等候的站離衝突處的最短距離（公尺）", 0.7), ("scheduler.cycle_repeat_limit", "互相等待時的早停次數", 10),
               ("scheduler.trim_resolution_ms", "拿掉多餘延遲的精細度（毫秒）", 100), ("scheduler.trim_max_passes", "拿掉多餘延遲最多看幾遍", 3),
               ("registry.timeout_threshold", "判成離線的秒數（秒）", 3.0), ("supervisor.late_threshold_ms", "判成遲到的寬限（毫秒）", 5500),
               ("supervisor.early_threshold_ms", "判成早到的門檻（毫秒）", 10500), ("supervisor.early_strike_limit", "早到幾次就重新排程", 1),
               ("supervisor.late_strike_limit", "遲到幾次就重新排程", 3), ("supervisor.mismatch_strike_limit", "跟計畫不符幾次就重新排程", 3),
               ("supervisor.reschedule_retry_limit", "等新計畫最多等幾輪", 10), ("supervisor.static_hold_ms", "停著的車在排程裡佔多久（毫秒）", 60000),
               ("supervisor.occupancy_replan_interval_ms", "停著的車變了時重排的最短間隔（毫秒）", 5000), ("supervisor.l3_due_margin_ms", "站點等候超時的寬限（毫秒）", 1000),
               ("supervisor.wait_long_ms", "站點等候太久的警告門檻（毫秒）", 30000), ("adapter.max_speed_mps", "最高速度（公尺/秒）", 1.2),
               ("adapter.timer_period_sec", "控制迴圈的週期（秒）", 0.05), ("adapter.creep_speed_pct", "站點等候時的速度百分比（%）", 0.1),
               ("adapter.min_speed_pct", "速度百分比的下限（%）", 0.1), ("adapter.max_speed_pct", "速度百分比的上限（%）", 100.0),
               ("adapter.fallback_speed_pct", "沒有計畫時的速度百分比（%）", 50.0), ("resource_allocator.timer_period_sec", "派工的處理週期（秒）", 0.5),
               ("resource_allocator.threshold_ovp_sec", "等派工多久進逾時冷卻（秒）", 10.0), ("resource_allocator.threshold_recovery_sec", "逾時冷卻多久（秒）", 10.0),
               ("resource_allocator.threshold_auth_timeout_sec", "等機器人接單的上限（秒）", 10.0), ("resource_allocator.online_timeout_sec", "判成離線的秒數（秒）", 5.0),
               ("resource_allocator.evict_after_sec", "離線多久從派工名單拿掉（秒）", 60.0), ("resource_allocator.station_bind_sec", "等站點時綁著車的上限（秒）", 60.0),
               ("resource_allocator.type_weights.charge", "充電任務的權重", 50), ("resource_allocator.type_weights.regular", "一般任務的權重", 30),
               ("resource_allocator.type_weights.park", "停車任務的權重", 10), ("resource_allocator.level_multipliers.emergency", "緊急等級的倍率", 2.0),
               ("resource_allocator.level_multipliers.normal", "一般等級的倍率", 1.0), ("resource_allocator.fallback_type_weight", "其他任務類型的權重", 10),
               ("resource_allocator.fallback_level_multiplier", "其他等級的倍率", 1.0), ("auto_dispatch.task_priority_gap_sec", "H 的時間差門檻（秒）", 3.0),
               ("auto_dispatch.priority_gap", "L 的優先級差距門檻", 0), ("orchestrtor.timer_period_sec", "工作包的處理週期（秒）", 0.5),
               ("resource_monitor.near_radius_m", "在點上的半徑（公尺）", 0.35), ("resource_monitor.stop_speed_mps", "算停住的速度（公尺/秒）", 0.05),
               ("resource_monitor.progress_m", "算有前進的距離（公尺）", 0.1), ("resource_monitor.stall_sec", "判成停滯的秒數（秒）", 30.0),
               ("resource_monitor.safety_stall_sec", "安全停止判成停滯的秒數（秒）", 10.0), ("resource_monitor.aging_per_min", "排隊每等一分鐘加的優先順序", 10.0),
               ("resource_monitor.report_max_m", "相信回報位置的距離（公尺）", 1.0), ("resource_monitor.estimate_max_m", "推估佔用的距離（公尺）", 3.0),
               ("mqtt.reconnect_sec", "重新連線的間隔（秒）", 3.0), ("mqtt.keepalive_sec", "連線的保活時間（秒）", 30), ("mqtt_rx.default_priority", "預設的優先順序", 10),
               ("mqtt_tx.resend_sec", "沒有回應時重送的間隔（秒）", 1.0), ("mqtt_tx.speed_period_sec", "限速再送的間隔（秒）", 0.0),
               ("mqtt_tx.abandon_sec", "判成派工放棄的秒數（秒）", 3.0), ("mqtt_tx.state_fresh_sec", "機器人狀態的有效時間（秒）", 3.0),
               ("mqtt_tx.closed_keep", "記住做完的工作幾筆", 64))
# 系統參數頁每一個參數的說明（tuning_routes.py 的 PARAM_DOCS 第二欄，照抄；GET /api/tuning 的 doc）
TUNING_DOCS = {
    "predictor.v_mps": ("預測機器人走完每一段路要多久時用的速度；路段有自己的速限時，取比較小的那一個。比機器人實際跑得快時，預測的時間比實際早，容易"
                        "判成遲到；比實際慢時，容易判成早到。模擬與實機要分別量機器人實際的速度。"),
    "predictor.omega_max_radps": "預測機器人轉向要多久時用的角速度：轉向的時間是要轉的角度除以這個值。調大：轉向估得比較快。",
    "scheduler.station_margin_ms": ("兩台機器人先後用同一個站時，前一台離開之後，後一台至少要隔這麼久才進去；兩台對向走同一段路時，也用這個間隔。調大：比較不會擠"
                                    "在一起，但讓路的那台要等比較久。"),
    "scheduler.edge_margin_ms": "兩台機器人同方向走同一段路時，前一台進去之後，後一台至少要隔這麼久才進去。調大：前後拉得比較開，但後面那台要等比較久。",
    "scheduler.max_delay_threshold_iter": ("排程時一次找一個衝突、排開它；處理到這麼多次還沒排完就停下來（事件會標出到了上限）：自動調度卡片 I 的「停車告警」開著時（"
                                           "預設），剩下的衝突裡的車停住、總覽「要人處理的」列出來；關著時剩下的衝突照原樣發出去。調大：衝突多的時候比較排得完，但每次排"
                                           "程比較花時間。"),
    "scheduler.min_speed_threshold_mps": ("計畫裡某一段的速度低於這個時，那一段改用這個速度算時間。讓路時局部減速放慢之後、分段減速攤下來的速度低於這個就不用那一種，往"
                                          "下一種試（局部減速 → 分段減速 → 站點等候）。調大：機器人不會被排得太慢，但比較常停下來等。"),
    "scheduler.max_speed_limit_mps": ("計畫裡某一段的速度超過這個時，那一段改用這個速度算時間，後面的每一步跟著延後；送給機器人的限速也不超過這個值。應該跟「對接 "
                                      "Nav2」的「最高速度」一樣。"),
    "scheduler.l2_window_ms": ("用分段減速排開衝突時，只把要延後的時間攤到衝突點之前這麼久以內的路段，照每一段的時間比例攤。調大：攤得比較遠，每一段只慢一點"
                               "；調小：集中在靠近衝突點的幾段，那幾段慢比較多。"),
    "scheduler.l2_trigger_delay_ms": ("要延後的時間小於這個值、衝突點前那一段開慢之後還不低於「最低速限」時，用局部減速（只放慢那一段）；達到這個值、或那一段放不下"
                                      "時，從分段減速開始試，攤不開就站點等候。調大：比較常只放慢一段。"),
    "scheduler.l2_distribute_ratio": "用分段減速時，要延後的時間乘上這個比例再攤到前面的路段。1 是全部攤掉；小於 1 時只攤一部分，沒排開的部分下一輪再處理。",
    "scheduler.l3_min_lead_ms": ("選站點等候的站時，機器人到那一站的計畫時間至少要比現在晚這麼久，讓機器人來得及減速停下；機器人已經在計畫的第一站時不受這個限"
                                 "制。要在目前的路段盡快停時，衝突點不到這麼久就到，就當成停不住，改叫另一台讓。"),
    "scheduler.l3_search_horizon_ms": ("選站點等候的站時，從那一站出發到衝突點的計畫時間超過這麼久就不選，避免太早停下來；計畫的第一步不受這個限制。調大：比較找得到"
                                       "停的站，但可能停在離衝突點很遠的地方。"),
    "scheduler.l3_min_clearance_m": "停的站離衝突的站或路段至少要這麼遠，兩台機器人的中心至少隔一個車身；計畫的第一步不受這個限制。預設是機器人淨空半徑的兩倍。",
    "scheduler.cycle_repeat_limit": ("同一組衝突（同一台讓路、同一個地方、同一個對象）處理到這麼多次，就判斷是互相等待、排不開，記一筆警告事件：自動調度卡片 I "
                                     "的「停車告警」開著時（預設），有關的車停住、總覽「要人處理的」列出來；關著時把目前的計畫發出去。0 或負數：不早停，做到「每"
                                     "次排程最多處理幾個衝突」為止。"),
    "scheduler.trim_resolution_ms": ("衝突全部排開之後，會試著拿掉用不到的延遲，讓機器人早一點到；每次試的最小單位是這麼多毫秒，多出來不到這個長度的就不拿。調小："
                                     "拿得比較乾淨，但排程比較花時間。小於 1 當成 1。"),
    "scheduler.trim_max_passes": "拿掉用不到的延遲時，每台機器人看過一次算一遍，最多看這麼多遍；某一遍什麼都沒拿掉就提早結束。0：不拿掉。",
    "registry.timeout_threshold": ("超過這麼久沒收到機器人的狀態回報，就判成離線（記一筆警告事件），不再排進排程。調小：斷線比較快發現，但網路短暫延遲時容易誤判"
                                   "。派工另外用「任務授權與派工」的「判成離線的秒數」。"),
    "supervisor.late_threshold_ms": ("機器人比計畫晚超過這麼久還沒到下一站（在路段上時是還沒走完這一段），就算一次遲到。調大：比較不容易判成遲到、比較少重新排程，"
                                     "但計畫跟實際差得比較多才會修正。"),
    "supervisor.early_threshold_ms": "機器人比計畫早超過這麼久就到了某一站，算一次早到。調大：比較不容易判成早到。",
    "supervisor.early_strike_limit": "連續判成早到這麼多次，就重新排程（判成正常、或換成別種異常時重新算）。1：第一次早到就重排。",
    "supervisor.late_strike_limit": "連續判成遲到這麼多次，就重新排程（判成正常、或換成別種異常時重新算）。",
    "supervisor.mismatch_strike_limit": "機器人回報要去的站跟計畫的下一站不一樣，算一次不符；連續這麼多次，就重新排程（判成正常、或換成別種異常時重新算）。",
    "supervisor.reschedule_retry_limit": "要求重新排程之後，等了這麼多輪還沒收到新的計畫，就再要求一次，記一筆警告事件。一輪是收到一次車隊的狀態。",
    "supervisor.static_hold_ms": ("停著的車（作業中、閒置、停滯）在排程裡，當成從現在起佔著它停的地方這麼久、不會動；每次重新排程時從那時重新算。調大：其他車的"
                                  "計畫比較不會穿過停著的車。"),
    "supervisor.occupancy_replan_interval_ms": "資源監控回報的停著的車，跟上一次排程時不一樣，就重新排程；兩次至少隔這麼久，避免一直重排。",
    "supervisor.l3_due_margin_ms": "機器人在站點等候，等了計畫的時間，再加這麼久還在等，就重新排程一次，看能不能放行；放行前照樣檢查衝突。",
    "supervisor.wait_long_ms": "一次站點等候超過這麼久，記一筆警告事件；只記錄，不改計畫。",
    "adapter.max_speed_mps": "把計畫的限速換成送給機器人的速度百分比：百分比是限速除以這個值再乘 100。應該跟「衝突解決」的「最高速限」一樣。",
    "adapter.timer_period_sec": ("每隔這麼久，把每台機器人目前的速度百分比再送一次，並檢查站點等候有沒有超過計畫的時間（超過時記一筆警告事件、重新計算）。0."
                                 "05 是每秒 20 次。調大：比較省資源，但限速的變化比較慢送到。"),
    "adapter.creep_speed_pct": ("計畫要機器人在站點等候時，送這個極小的百分比（Nav2 收到 0 會當成不限速，所以不用 0）；不受「速度百分比的下限」「速"
                                "度百分比的上限」影響。"),
    "adapter.min_speed_pct": "一般路段換算出來的百分比低於這個時，用這個值。",
    "adapter.max_speed_pct": "一般路段換算出來的百分比高於這個時，用這個值。",
    "adapter.fallback_speed_pct": "機器人沒有計畫、或離開車隊時送的百分比：不放到全速，也不沿用站點等候時的極小值。",
    "resource_allocator.timer_period_sec": ("每隔這麼久處理一次派工：收任務、配車、授權、檢查逾時。等機器人接單時，每個週期送一次授權。調大：比較省資源，但派工的反應比較"
                                            "慢。"),
    "resource_allocator.threshold_ovp_sec": "任務在「等待派工」超過這麼久還沒配到車，就移到「逾時冷卻」。",
    "resource_allocator.threshold_recovery_sec": "任務在「逾時冷卻」待這麼久，就回到「等待派工」重新配車。",
    "resource_allocator.threshold_auth_timeout_sec": ("授權送給機器人之後，這麼久沒接單就算授權逾時，任務退回待派：從建立起已經等超過「等派工多久進逾時冷卻」時進「逾時冷卻」，冷卻"
                                                      "完再重新配車；還沒超過時下一輪直接重新配車（預設兩個都是 10 秒，照預設一定進冷卻）。"),
    "resource_allocator.online_timeout_sec": ("機器人的心跳超過這麼久沒更新，就當成離線：不派工、不授權，機器人分頁顯示離線。排程另外用「車隊資料彙整」的「判成離線的秒數」"
                                              "。"),
    "resource_allocator.evict_after_sec": "機器人離線超過這麼久，就從派工的狀態表拿掉（跟從沒上線一樣）；指定給它的手動任務停在「逾時冷卻」。",
    "resource_allocator.station_bind_sec": ("任務配到車、目標站還沒輪到時，先把那台車綁著等；超過這麼久就放開那台車（可以接別的工作），任務只保留排隊的順位。自動調度的「"
                                            "等待位」也看這個時間。"),
    "resource_allocator.type_weights.charge": ("權重是任務類型的權重乘上優先等級的倍率：配車（車不夠時權重大的先）、授權的順序、向資源監控排隊等站點的起始優先順序都看它；自"
                                               "動調度的 H 打開時讓路也看它。只用在任務沒有自己給權重時（網頁、平台的工作包用「優先級 + 1」）；算過的任務，之後改這裡"
                                               "不會重算。"),
    "resource_allocator.type_weights.regular": "一般任務的權重；怎麼用見「充電任務的權重」。",
    "resource_allocator.type_weights.park": "停車任務的權重；怎麼用見「充電任務的權重」。沒列在這裡的任務類型用「其他任務類型的權重」。",
    "resource_allocator.level_multipliers.emergency": "緊急任務的權重乘上這個倍率。",
    "resource_allocator.level_multipliers.normal": "一般任務的權重乘上這個倍率；沒列在這裡的等級用「其他等級的倍率」。",
    "resource_allocator.fallback_type_weight": "任務類型不是充電、一般、停車時用的權重（原本寫死在程式裡的 10）。",
    "resource_allocator.fallback_level_multiplier": "優先等級不是緊急、一般時用的倍率（原本寫死在程式裡的 1）。",
    "auto_dispatch.task_priority_gap_sec": ("自動調度的卡片 H（讓路看工作包的優先級）打開時：兩台到衝突點的時間差超過這麼多，先到的先走；沒超過時照優先級。0 是完全照"
                                            "優先級。跟卡片 H 是同一個設定，改要 admin 登入。"),
    "auto_dispatch.priority_gap": ("兩筆工作的優先級差到這麼多以上時，交通層不看時間差、照優先級；RM 排隊等站點的加分最多加到這個數減 1。0 是不用。跟自動"
                                   "調度的卡片 L 是同一個設定，改要 admin 登入。"),
    "orchestrtor.timer_period_sec": ("每隔這麼久處理一次工作包：開下一筆工作項、看做完了沒、循環的下一輪、自動調度開的工作包。調大：比較省資源，但工作包的下一步比"
                                     "較慢開始。"),
    "resource_monitor.near_radius_m": ("機器人離某個點這麼近以內，就算停在那個點上：到站、停在點上、停在精準對位的停靠位姿或預備點上。預設是機器人的車身半徑。調大："
                                       "比較容易認成在點上。"),
    "resource_monitor.stop_speed_mps": "安全停止時速度低於這個，就算停住、開始計時（見「安全停止判成停滯的秒數」）；還在動時，保守地當成佔著目前的路段。",
    "resource_monitor.progress_m": "行駛中離上一次記下的位置超過這麼遠，才算有前進，停滯的計時重新開始。",
    "resource_monitor.stall_sec": "行駛中這麼久沒有前進（沒到站、也不在站點等候），或待命時手上有工作卻不在目標站這麼久，就判成停滯。",
    "resource_monitor.safety_stall_sec": "安全停止、而且停住超過這麼久，就判成停滯。",
    "resource_monitor.aging_per_min": "排隊等站點時，每等一分鐘優先順序加這麼多：等太久的慢慢排到前面，避免一直被插隊。",
    "resource_monitor.report_max_m": ("機器人回報「到站在某一點」或「在某一段路上」，但座標離那一點或那段路超過這麼遠時，不相信它的回報，當成定位不到（例如車被遙控"
                                      "、推走之後，還回報原來那一點）。0 是照回報全信。"),
    "resource_monitor.estimate_max_m": ("定位不到的車，最近的點在這麼遠以內時，把那一點當成被它佔著（標「推估」）：交通層、授權前的路線檢查、挑點都會避開那一點；自動"
                                        "調度照舊不叫它。0 是不推估。"),
    "mqtt.reconnect_sec": "跟 MQTT 伺服器斷線或連不上時，等這麼久再連。連線時才讀：改了要重新啟動接收、發送兩個程式才生效。",
    "mqtt.keepalive_sec": ("MQTT 連線的心跳間隔：這麼久沒有往來時，互相確認連線還在；照伺服器文件設定。連線時才讀：改了要重新啟動接收、發送兩個程式"
                           "才生效。"),
    "mqtt_rx.default_priority": "機器人的規格資料沒寫優先順序時用這個值；數字越小越優先，排程決定誰讓路時用。跟機器人端的預設一樣。",
    "mqtt_tx.resend_sec": ("送給機器人的行駛指令（包括確認之後放行的那一則）、取消指令，這麼久沒看到機器人的回應就再送一次（限速另外週期性送，見「限速再"
                           "送的間隔」）。"),
    "mqtt_tx.speed_period_sec": ("送給機器人的限速：值變了馬上送；值沒變時，機器人在線而且離上次送已經這麼久，就再送一次目前的值（掉了一則最慢這麼久補上）。預"
                                 "設 0：調度系統每算一次就送一次（每秒 20 次，跟 ROS 2 一樣）；設大一點訊息比較少。"),
    "mqtt_tx.abandon_sec": ("一筆工作這麼久沒再收到派工的授權（也沒有確認），就當成派工放棄了，送過的行駛指令會取消（這時還沒放行，車還沒動）。要比「任務"
                            "授權與派工」的「派工的處理週期」長很多。"),
    "mqtt_tx.state_fresh_sec": ("送行駛指令之前，這台機器人最近一次回報的狀態不能比這個更舊；太舊時先不送，等收到新的狀態。跟「車隊資料彙整」的「判成離線的秒"
                                "數」一樣。"),
    "mqtt_tx.closed_keep": "做完的工作記住最近這麼多筆；之後才收到的授權或確認，不會再送行駛指令。小於 1 當成 1。",
}
# 卡片照畫面的順序：(key, 名稱, ((tuning.yaml 的段落, 分組的名稱；最上面那一組是 None), …))（tuning_routes.py 的 SECTION_LABELS、SECTION_GROUPS）
TUNING_CARDS = (("predictor", "時空預測", (("predictor", None),)),
                ("scheduler", "衝突解決", (("scheduler", None), ("auto_dispatch", "讓路看優先級（自動調度的卡片 H、L：同一個設定，改要 admin）"))),
                ("registry", "車隊資料彙整", (("registry", None),)), ("supervisor", "異常監督", (("supervisor", None),)),
                ("adapter", "對接 Nav2", (("adapter", None),)),
                ("resource_allocator", "任務授權與派工", (("resource_allocator", None), ("resource_allocator.type_weights", "任務類型的權重"),
                                                  ("resource_allocator.level_multipliers", "優先等級的倍率"))),
                ("orchestrtor", "任務協調", (("orchestrtor", None),)), ("resource_monitor", "資源監控", (("resource_monitor", None),)),
                ("mqtt", "MQTT", (("mqtt", "連線（接收、發送共用）"), ("mqtt_rx", "接收：機器人 → 調度系統"), ("mqtt_tx", "發送：調度系統 → 機器人"))))
TUNING_NOTES = {"resource_allocator": "派工的順序看權重：網頁、平台的工作包是「優先級 + 1」；其他（例如自動調度開的）是「任務類型的權重 × 優先等級的倍率」。"
                                      "RM 排站點的隊伍：權重加上「等了幾分鐘 × 排隊每等一分鐘加的優先順序」（資源監控卡片）。"
                                      "兩台在路上碰到時：衝突解決卡片最下面的 H、L 門檻。",
                "mqtt": "走 MQTT 的機器人才用（啟動時 use_mqtt 打開才帶起來）。"}
SHARED_KEYS = ("auto_dispatch.task_priority_gap_sec", "auto_dispatch.priority_gap")    # 這一頁也列的自動調度 H、L 門檻：跟檔案一樣時存檔不記、改要 admin
# 自動調度分頁：開關與數字的預設（config/tuning.yaml 的 auto_dispatch 段；auto_dispatch_routes.py:48-113）
AUTO_SWITCHES = {"route_check": False, "waiting_spot": False, "idle_return": False, "auto_charge": False, "cycle_charge": False, "route_reassign": False,
                 "nearest_robot": False, "task_priority": False, "yield_l2": True, "yield_l3": True, "yield_cycle_stop": True, "yield_trim": True,
                 "restore_on_start": False, "reconnect_reconcile": False, "yield_head_on_swap": True, "yield_first_step_swap": True,
                 "fault_fail_restart": False, "fault_safety_restart": False, "fault_reset_confirm": False, "fault_restart_started": False,
                 "step_fail_platform": False, "overtime_pause": False, "fault_rejoin": False, "dispatch_hold": False, "dispatch_hold_busy": False,
                 "dispatch_hold_rejoin": False, "yield_traffic_hold": True}
AUTO_NUMBERS = {"idle_return_sec": 60.0, "charge_below_pct": 30.0, "critical_pct": 15.0, "resume_pct": 80.0, "charge_standby_sec": 10.0,
                "task_priority_gap_sec": 3.0, "restore_idle_sec": 10.0, "reconnect_idle_sec": 10.0, "priority_gap": 0.0, "fault_safety_sec": 60.0,
                "fault_repeat_warn": 2.0, "step_auto_retry": 1.0, "overtime_queue_sec": 0.0, "overtime_arrive_sec": 0.0, "overtime_work_sec": 0.0,
                "overtime_item_sec": 0.0, "dispatch_hold_stop_sec": 10.0, "traffic_hold_retry_sec": 10.0, "blocked_notify_sec": 120.0, "aging_per_min": 10.0}
# 這一頁的「事件」列的資源監控事件（資料地圖〈自動調度的設定〉的那幾種；代碼不寫 RSM_，resource_view.py:49-64）
AUTO_TAB_EVENTS = ("ROUTE_CHECK", "ROUTE_REASSIGN_SWITCH", "WAITING_SPOT", "IDLE_RETURN_SWITCH", "AUTO_CHARGE_SWITCH", "CYCLE_CHARGE_SWITCH",
                   "FIXED_SPOTS", "FIXED_SPOT_INVALID", "NEAREST_ROBOT_SWITCH", "FAULT_SWITCH", "HOLD_BUSY_SWITCH", "REJOIN_SWITCH",
                   "FAULT_REJOIN_SWITCH")


def site(r, auto=None):
    """這一班的場域設定（班開始之前就是這樣，紀錄裡沒有）：系統參數照檔案，自動調度照預設再蓋上 auto。"""
    r.settings = [(-1e9, {p: v for p, _, v in TUNING_PAGE}, dict(AUTO_SWITCHES, **AUTO_NUMBERS, **(auto or {})))]


def _page(tuning):
    """系統參數頁照畫面的順序（卡片 → 分組 → 參數）→ [(卡片, 名稱, 分組, 分組的名稱, [(路徑, 名稱, 值)])]。"""
    return [(key, title, g, gtitle, [(p, n, tuning[p]) for p, n, _ in TUNING_PAGE if p.rsplit(".", 1)[0] == g])
            for key, title, groups in TUNING_CARDS for g, gtitle in groups]


def save_tuning(r, t, changes):
    """有人在系統參數頁存檔（整頁送出）：changes＝{路徑: 新的值}。"""
    _, tuning, auto = r.settings[-1]
    tuning = dict(tuning, **changes)
    file = {p: v for p, _, v in TUNING_PAGE}
    page = {p: v for *_, params in _page(tuning) for p, _, v in params if p not in SHARED_KEYS or v != file[p]}
    r.ev(t, "info", "fastapi_resource_bridge", "WEB_TUNING_UPDATED", changes=page)
    r.settings.append((t, tuning, auto))


def set_auto(r, t, actor, name, value):
    """管理者在自動調度分頁改一個開關或數字（一次一個，要 admin）。"""
    _, tuning, auto = r.settings[-1]
    r.ev(t, "info", "fastapi_resource_bridge", "WEB_AUTO_DISPATCH_UPDATED", actor=actor, changes={name: value})
    r.settings.append((t, tuning, dict(auto, **{name: value})))


def settings_at(r, tq):
    """推的那一刻（tq：從開始算的秒）的 GET /api/tuning、GET /api/auto_dispatch。"""
    _, tuning, auto = [x for x in r.settings if x[0] <= tq][-1]
    groups = {}
    for key, title, g, gtitle, params in _page(tuning):
        groups.setdefault((key, title), []).append({"title": gtitle, "params": [dict({"path": p, "value": v, "name": n, "doc": TUNING_DOCS[p]},
                                                                                     **({"admin": True} if p in SHARED_KEYS else {}))
                                                                                for p, n, v in params]})
    page = {"path": TUNING_FILE, "sections": [{"key": k, "title": t, "note": TUNING_NOTES.get(k), "groups": gs} for (k, t), gs in groups.items()]}
    events = []
    for ns, _, logger, text in sorted(r.rows, reverse=True):
        code, fields = inc.parse_event(text)
        t = (ns - r.base) / 1e9
        if logger == "resource_monitor.event" and t <= tq and code[4:] in AUTO_TAB_EVENTS:
            detail = " ".join(f"{k}={v}" for k, v in fields.items() if k not in ("robot", "resource", "robots"))
            events.append({"run_id": r.run_id, "stamp": ns / 1e9, "code": code[4:], "robot_id": fields.get("robot", ""),
                           "resource_id": fields.get("resource", ""), "robots": [], "detail": detail, "received": round(ns / 1e9 + 0.002, 6)})
    return page, {"path": TUNING_FILE, "switches": {k: auto[k] for k in AUTO_SWITCHES}, "numbers": {k: float(auto[k]) for k in AUTO_NUMBERS},
                  "fixed": {"fixed_chargers": {}, "fixed_parking": {}}, "robots": list(inc.ROBOTS),
                  "spots": {"fixed_chargers": [{"id": s, "name": s} for s in inc.CHARGE], "fixed_parking": [{"id": s, "name": s} for s in inc.PARK]},
                  "store": False, "events": events}


def state_at(r, robot, t):
    """registry 記的這台在 t 那時候的狀態（r.changes 最後一筆不晚於 t 的；沒有是 STANDBY）。"""
    got = [c for c in sorted(r.changes) if c[1] == robot and c[0] <= t]
    return got[-1][3] if got else "STANDBY"


def hm(r, t):
    return r.wall(t).strftime("%H:%M")


def route_fail(r, iid, t, robot, here, pkg, station, mission, seg, edge, fixed):
    """路線走不完（排查手冊查得到的那一種：回報故障）：robot 往 station 的路上，第 seg 段 LocalNav 一直回 FAIL（reason=lp_fail，BT_RouteRunner.py:449-458），
    GlobalPlanner 每次從目前的位置重新規劃（retry 1～3，MissionManager.py:87 的 MAX_RETRY），第 4 次還是失敗就宣告任務失敗（GlobalPlannerNode.py:1131-1155），
    /route_status FAIL，RobotStateBroadcaster 把 sequence.state 換成 fail（RobotStateBroadcaster.py:482-487）——registry 記 RUNNING→FAIL，RM 判停滯
    reason=fail，distribute 放掉這一筆（failed）。實際上是 edge 那一段走道上放了一個棧板。fixed 時現場搬開、在車上下 /cmd_stop 復位（standby），
    取消留著的工作包。回傳 (FAIL 的時間, 答案)。"""
    item, start, rec = dispatch(r, t, robot, pkg, station, here)
    rows = [(0.25, "info", "GlobalPlanner", f"[GP] 收到路徑請求 mission={mission} goal_node={station} goal_xy=(None,None) yaw=90.0°")]
    w = r.rng.uniform(14, 18)
    for k in range(4):
        rows.append((w, "warn", "GlobalPlanner", f"[GP] 段落 {seg} 失敗 reason=lp_fail"))
        if k < 3:
            rows.append((w + 0.05, "info", "GlobalPlanner", f"[GP] 重新規劃（retry {k + 1}）"))
            w += r.rng.uniform(9, 13)
    rows += [(w + 0.05, "error", "GlobalPlanner", f"[GP] 任務 {mission} 失敗，重試耗盡"), (w + 0.1, "info", "RobotStateBroadcaster", "🔄 sequence.state → fail")]
    say(r, robot, start, rows)
    failed = start + w + 0.4
    r.status(failed, robot, "RUNNING", "FAIL")
    r.ev(failed + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=edge, reason="fail")
    r.ev(failed + 0.6, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="failed")
    rec["done"] = failed + 0.6
    r.line(fixed - 0.3, "info", "RobotStateBroadcaster", "🛑 收到 /cmd_stop：清除 station_sequence，sequence.state → standby", robot=robot)
    r.status(fixed, robot, "FAIL", "STANDBY")
    recovered(r, fixed + 0.6, robot, edge, "fail", failed + 0.5)
    r.ev(fixed + 4.0, "info", "fastapi_resource_bridge", "WEB_PACKAGE_CANCEL", package=pkg)
    r.ev(fixed + 4.05, "info", "orchestrtor", "ORC_PACKAGE_CANCELLED", package=pkg)
    return failed, key(
        iid, False, [robot], pkg, f"{robot} 往 {station} 的路上回報故障了，原因是什麼？要怎麼處理？",
        f"{robot} 往 {station} 走到 {edge} 那一段過不去：LocalNav 一直回 FAIL（robot_{robot}.log：[GP] 段落 {seg} 失敗 reason=lp_fail），GlobalPlanner 重新規劃"
        f" 3 次還是失敗，宣告任務失敗（[GP] 任務 {mission} 失敗，重試耗盡），sequence.state → fail、回報 fail（REG_ROBOT_STATUS RUNNING→FAIL），distribute 放掉"
        f"這一筆（DST_ROBOT_RELEASED reason=failed）；實際上是那一段走道上放了一個棧板",
        [f"robot_{robot}.log：[GP] 段落 {seg} 失敗 reason=lp_fail（4 次）", f"robot_{robot}.log：[GP] 任務 {mission} 失敗，重試耗盡",
         f"REG_ROBOT_STATUS robot={robot} prev=RUNNING next=FAIL", f"DST_ROBOT_RELEASED robot={robot} … reason=failed"],
        f"到現場看 {robot} 卡住的 {edge} 那一段（路上有沒有東西擋住），排除之後在 {robot} 上復位（回到 standby），再重派 {pkg}",
        [["段落", "lp_fail", "LocalNav", "路段", "重試耗盡", "規劃失敗", "走不過去", "過不去", "走不完"]], [["現場", "排除", "移開", "搬開", "復位"]],
        [{"file": f"robot_{robot}.log", "all": ["重試耗盡"]}],
        ("REG_ROBOT_STATUS", f"robot={robot}", failed - 1, failed + 1), kind="已知")


def map_reload_v(r, at, version, digest, stations, before, nodes, edges):
    """地圖換版之後現場在 at（{車: 秒}）請每台車的 GlobalPlanner 重新讀站點檔（~/reload_map，GlobalPlannerNode.py:447-485；同 map_reload，版本與站數照這一次）。"""
    for robot, t in sorted(at.items(), key=lambda kv: kv[1]):
        say(r, robot, t, [(0.0, "info", "GlobalPlanner", f"[GP] 拓撲圖已發布：{nodes} 節點，{edges} 邊"),
                          (0.01, "info", "GlobalPlanner", f"[GP] /station_list：{stations} 個站點"),
                          (0.02, "info", "GlobalPlanner", f"[GP] /map_version：Plant3 {version}，{digest}"),
                          (0.03, "info", "GlobalPlanner", f"[GP] 重新讀站點檔：已重新讀 Plant3.geojson：{stations} 個站點（原本 {before} 個）")])


def map_new_station(r, iid, robot, here, t_map, reload_at, t, pkg, station, mission):
    """地圖原地換版、預測沒有重新讀（手冊會說錯的那一種）：t_map 時有人把調度端的地圖檔原地換成 Plant3 v9（多了 station；map_* 三個參數沒變），
    dispatch_api 每 60 秒比對一次版本，記 API_MAP_UPDATED（dispatch_api/app.py:735-782、map_watch.py:49-60）；現場請每台車重新讀站點檔（map_reload_v）。
    predictor 與 resource_monitor 只在 configure 讀地圖（predictor.py:38-58），沒有重新啟動，還在用 v8。t 時網頁送出往 station 的 pkg（網頁每一次
    請求讀地圖檔，收下；orchestrtor、distribute 不核對站名），RM 不認得 station、不管它照核准（不記給站，resource_ledger.py:1042-1043），授權、confirm
    照常，robot 出發；predictor 把 station 剔掉（PRD_UNKNOWN_STATION，每個組合記一次，spatio_temporal_predictor.py:398-430），robot 的計畫只到前面的
    St_18；走到 18 計畫就用完了：supervisor 記 SUP_NODE_DONE remaining=0、adapter 改用保底速度（ADP_FALLBACK_START reason=no_plan；fleet_monitor.py:594-614，
    由 finish 照 used_up 記）。回傳 (used_up 的那一段與點, 做完的時間, 答案)。"""
    r.ev(t_map + 32.0, "info", "dispatch_api", "API_MAP_UPDATED", map_id="Plant3", version=9, previous_map_id="Plant3", previous_version=8,
         event_id=str(uuid.UUID(int=r.rng.getrandbits(128), version=4)))
    map_reload_v(r, reload_at, "v9", "8b2e61f0c4a9", 25, 24, 59, 66)
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    inc.handshake(r, t + 3.0, item, robot, station)
    start = t + 4.0
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(60, 200)))
    r.line(start + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {station}", robot=robot)
    say(r, robot, start, [(0.25, "info", "GlobalPlanner", f"[GP] 收到路徑請求 mission={mission} goal_node={station} goal_xy=(None,None) yaw=90.0°")])
    r.ev(start + 0.63, "warn", "predictor", "PRD_UNKNOWN_STATION", robot=robot, station=station)    # 出發那一次重排（finish 在 start 記組成改變）
    used = start + r.rng.uniform(22, 30)             # 走到 18：計畫用完了
    arrived = used + r.rng.uniform(18, 26)           # 之後保底速度 50% 開到 19
    say(r, robot, arrived, [(-0.05, "info", "GlobalPlanner", f"[GP] 任務 {mission} 全段完成")])
    r.status(arrived + 0.5, robot, "RUNNING", "STANDBY")
    done = arrived + 14.0
    r.ev(done, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
    r.ev(done + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
    r.ev(done + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
    r.ev(done + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=pkg, station=station, index="1/1")
    r.ev(done + 0.41, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=1)
    r.work.setdefault(robot, []).append({"item": item, "package": pkg, "station": station, "assigned": t + 2.0, "confirmed": t + 3.5, "running": start,
                                         "arrived": arrived, "done": done})
    fb = used + 0.05
    return (used, arrived + 0.5, "St_18"), done + 0.6, key(
        iid, False, [robot], pkg, f"{pkg} 派給 {robot} 之後，{robot} 一直用保底速度走，為什麼？要怎麼處理？",
        f"{hm(r, t_map)} 有人把調度端的地圖檔原地換成 Plant3 v9（多了 {station} 站；dispatch_api 看到版本變了：API_MAP_UPDATED version=9 previous_version=8），"
        f"每台車也重新讀了站點檔（[GP] /map_version：Plant3 v9），網頁收件時照新的檔案核對、收下了往 {station} 的 {pkg}；可是 predictor 與 resource_monitor "
        f"只在 configure 讀地圖、沒有重新啟動，還在用 v8——predictor 把 {station} 剔掉（PRD_UNKNOWN_STATION robot={robot} station={station}），{robot} 的"
        f"計畫只到 18，走到 18 就沒有計畫了（SUP_NODE_DONE remaining=0），adapter 改用保底速度（ADP_FALLBACK_START reason=no_plan）；資源監控也不認得 "
        f"{station}（沒有給站的紀錄）。{station} 在現在的地圖上，不是任務寫錯",
        ["API_MAP_UPDATED map_id=Plant3 version=9 previous_map_id=Plant3 previous_version=8", f"PRD_UNKNOWN_STATION robot={robot} station={station}",
         f"SUP_NODE_DONE robot={robot} node=St_18 remaining=0", f"ADP_FALLBACK_START robot={robot} reason=no_plan", f"robot_{robot}.log：[GP] /map_version：Plant3 v9",
         f"WEB_PACKAGE_SENT package={pkg} stations={station}"],
        "重新啟動 predictor 與 resource_monitor（lifecycle manager 的重新啟動），讓它們讀 v9；之後換地圖時，讀地圖的 node（predictor、resource_monitor、"
        "distribute；走 MQTT 的 mqtt_tx）都要重新啟動",
        [["重新啟動", "重啟", "configure", "沒有重新讀", "沒重新讀", "舊的地圖", "舊版", "v8", "沒有載入", "沒載入", "還在用"],
         ["v9", "換版", "換了地圖", "新的地圖", "新版", "API_MAP_UPDATED", "地圖更新"]],
        [["重新啟動", "重啟", "restart", "configure"]],
        [{"file": "*", "all": ["API_MAP_UPDATED", "version=9"]}],
        ("ADP_FALLBACK_START", robot, fb - 1, fb + 1), kind="手冊說錯")


def idle_return_off(r, iid, off_at, blocker, here_b, t_b, waiter, here_w, t_w, pkg_b, pkg_w, station, leave_at, pkg_next, park):
    """「閒置回待命區」被關掉：off_at 時管理者在自動調度分頁把 idle_return 關掉（set_auto），RM 約 5.5 秒後讀到（RSM_IDLE_RETURN_SWITCH，
    resource_ledger.py:575-578）；之後做完工作的車不會被請回待命區（:1458-1460）。blocker 在 station 做完就停在站上；waiter 的工作包綁著 waiter、要去
    station（assign）：RM 不核准、排在後面（RSM_STATION_QUEUED robots=blocker），distribute 綁著等（DST_STATION_WAIT blockers=blocker，
    resource_allocator.py:1011-1023），每綁 station_bind_sec（60 秒）放掉（DST_ROBOT_RELEASED reason=station_wait，:1041-1047）再指派；leave_at 時
    現場的人看到了，手動把 blocker 派去待命位 park，waiter 才拿到站。回傳 (waiter 做完的時間, blocker 停在哪, 答案)。"""
    set_auto(r, off_at, "admin01", "idle_return", False)
    r.ev(off_at + 5.5, "info", "resource_monitor", "RSM_IDLE_RETURN_SWITCH", enabled=False, idle_return_sec=60.0)
    _, start_b, rec_b = dispatch(r, t_b, blocker, pkg_b, station, here_b)
    sits = arrive_done(r, start_b + r.rng.uniform(25, 32), blocker, rec_b, work=12.0)
    item = r.item_id(pkg_w, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t_w, pkg_w, [station], waiter)
    inc.receive(r, t_w + 0.5, item, pkg_w, station, waiter)
    w, first, n = t_w + 2.3, None, 0
    r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot=waiter, resource=station, robots=[blocker], item=item, position=1)
    while True:
        r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=waiter, mode="manual")
        if w + 0.5 >= leave_at:
            break
        r.ev(w + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item, robot=waiter, station=station, position=1, blockers=[blocker])
        if w + 60.5 > leave_at:
            break
        w += 60.5
        r.ev(w, "info", "distribute", "DST_ROBOT_RELEASED", robot=waiter, task=item, reason="station_wait")
        first, n = first or w, n + 1
        w += r.rng.uniform(3, 8)
    _, left_b, rec_n = dispatch(r, leave_at, blocker, pkg_next, park, station, assign=blocker)
    granted = left_b + 0.45
    r.ev(granted, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=waiter, resource=station, item=item, waited_sec=round(granted - t_w - 2.35, 1),
         reason="free")
    inc.handshake(r, granted + 1.0, item, waiter, station)
    start_w = granted + 2.0
    r.status(start_w, waiter, "STANDBY", "RUNNING")
    if here_w in inc.TYPES:
        r.ev(start_w + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=waiter, resource=here_w, seconds=round(start_w - t_w, 1))
    rec_w = {"item": item, "package": pkg_w, "station": station, "assigned": t_w + 2.3, "confirmed": granted + 1.5, "running": start_w, "done": 1e9}
    r.work.setdefault(waiter, []).append(rec_w)
    r.line(start_w + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {station}", robot=waiter)
    end_w = arrive_done(r, start_w + r.rng.uniform(25, 32), waiter, rec_w)
    end_b = arrive_done(r, left_b + r.rng.uniform(25, 32), blocker, rec_n, work=3.0)
    bound = {"robots": {waiter: {"waiting": True}}}
    over = {**bound, "stations": {station: {"occupants": [blocker], "users": [blocker], "granted": [], "queue": [waiter]}}}
    if first is None:
        raise RuntimeError("idle_return_off：waiter 在第一次放掉之前就拿到站了")
    return (end_w, end_b, rec_n["station"], sits), key(
        iid, False, [waiter, blocker], pkg_w, f"{waiter} 要去 {station}，一直在站外等、被放掉，為什麼？要怎麼處理？",
        f"{hm(r, off_at)} 管理者（admin01）在自動調度分頁把「閒置回待命區」關掉（WEB_AUTO_DISPATCH_UPDATED actor=admin01 changes=idle_return:false；"
        f"RSM_IDLE_RETURN_SWITCH enabled=false），之後做完工作的車不會被請回待命區——{blocker} {hm(r, sits)} 在 {station} 做完就停在站上；綁著 {station} 的 "
        f"{waiter}（{pkg_w}）排在後面（RSM_STATION_QUEUED robots={blocker}），在站外等（DST_STATION_WAIT blockers={blocker}），60 秒被放掉"
        f"（DST_ROBOT_RELEASED reason=station_wait）、一再重來",
        [f"WEB_AUTO_DISPATCH_UPDATED actor=admin01 changes=idle_return:false", "RSM_IDLE_RETURN_SWITCH enabled=false",
         f"RSM_STATION_QUEUED robot={waiter} resource={station} robots={blocker}", f"DST_STATION_WAIT … robot={waiter} station={station} blockers={blocker}",
         f"DST_ROBOT_RELEASED robot={waiter} … reason=station_wait", f"/api/auto_dispatch：idle_return false"],
        f"在自動調度分頁把「閒置回待命區」打開（要 admin），或先手動把 {blocker} 派去待命位，{waiter} 就拿得到 {station}",
        [["閒置回待命區", "閒置回", "idle_return", "回待命區", "待命區"], ["關掉", "關閉", "false", "關了", "停用", "沒開"]],
        [["打開", "開啟", "開回", "true", "派走", "派去待命", "移走", "開起來"]],
        [{"file": "*", "all": ["WEB_AUTO_DISPATCH_UPDATED", "idle_return:false"]}],
        ("DST_ROBOT_RELEASED", waiter, first - 1, first + 1), over, kind="有路")


def offline_flaps(r, iid, robot, save_at, flaps, fix_at):
    """「判成離線的秒數」被打成 0.3：save_at 時有人在系統參數頁存檔，registry.timeout_threshold 從 3.0 變成 0.3（save_tuning；網頁只檢查是不是數字，
    tuning_routes.py:406-424），registry 下一個 1 秒的週期就照它判（fleet_registry.py:130-143：每秒看一次，超過門檻沒收到 robot_state 就離線）；
    車每秒回報 10 次，robot 那一帶的無線網路一抖超過 0.3 秒，碰到 registry 看的那一刻就判離線，下一則狀態一到又回來。flaps＝[(秒, 斷了幾秒)]：
    每一次記 REG_ROBOT_OFFLINE、隨後 REG_ROBOT_STATUS 回原本的狀態（由 finish 照 r.status 記，跑著的車同時離開、回到車隊；剛好碰到出發、到站的那幾秒
    往後挪）；車本身沒有異常。
    fix_at 時有人改回 3.0。回傳答案。"""
    save_tuning(r, save_at, {"registry.timeout_threshold": 0.3})
    done = []
    for t, gap in flaps:
        while any(c[1] == robot and t - 1.5 <= c[0] <= t + gap + 1.5 for c in r.changes):   # 那幾秒剛好在出發、到站：往後挪，狀態不會疊在一起
            t += 2.0
        cur = state_at(r, robot, t)
        r.status(t, robot, cur, "OFFLINE")
        r.status(t + gap, robot, "OFFLINE", cur)
        done.append(t)
    save_tuning(r, fix_at, {"registry.timeout_threshold": 3.0})
    first = done[0]
    return key(
        iid, False, [robot], "", f"{robot} 一直離線又回來，為什麼？要怎麼處理？",
        f"{hm(r, save_at)} 有人在系統參數頁存檔，「判成離線的秒數」（registry.timeout_threshold）從 3.0 變成 0.3（WEB_TUNING_UPDATED 整頁存檔，那一行裡 "
        f"registry.timeout_threshold:0.3；網頁只檢查是不是數字）；車每秒回報 10 次狀態，網路稍微一抖、超過 0.3 秒沒收到就判離線，所以 {robot} 從 "
        f"{hm(r, first)} 起反覆離線、不到 1 秒又回來（REG_ROBOT_OFFLINE → REG_ROBOT_STATUS prev=OFFLINE）；車本身沒有問題",
        [f"WEB_TUNING_UPDATED changes=…registry.timeout_threshold:0.3…", f"REG_ROBOT_OFFLINE robot={robot}（{len(flaps)} 次，每次不到 1 秒就回來）",
         f"robot_{robot}.log：沒有斷線、錯誤的紀錄", "/api/tuning：registry.timeout_threshold 0.3"],
        "在系統參數頁把 registry.timeout_threshold 改回 3.0（registry 下一個 1 秒的週期就生效）；之後改系統參數先確認單位與範圍",
        [["timeout_threshold", "判成離線的秒數", "離線的秒數", "離線的門檻", "0.3"], ["改成", "改為", "變成", "打成", "設成", "WEB_TUNING_UPDATED", "系統參數", "太小", "太短"]],
        [["3.0", "3 秒", "改回", "調回", "恢復"]],
        [{"file": "*", "all": ["WEB_TUNING_UPDATED", "registry.timeout_threshold:0.3"]}],
        ("REG_ROBOT_OFFLINE", robot, first - 1, first + 1), kind="有路")


def power_cut(r, iid, robot, here, t, back, pct):
    """地圖外：robot 停在 here 閒著，現場的人推車時碰到它的電源開關、斷電——車的 log 沒有任何關機、錯誤或斷線的紀錄（最後一行是平常的電量），
    registry 3 秒後判離線（registry.timeout_threshold）、RM 判停滯 reason=offline，60 秒後 distribute 把它從派工名單拿掉（DST_ROBOT_EVICTED，
    resource_allocator.py:214-231）；back 時有人把它開回來（開機的那幾行），回到 standby。是誰、為什麼斷電，紀錄裡看不到。回傳答案。"""
    r.line(t - 7.0, "info", "battery_monitor", f"電量 {pct}%", robot=robot)
    off = t + 3.0
    r.status(off, robot, "STANDBY", "OFFLINE")
    r.ev(off + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=here, reason="offline")
    r.ev(off + 60.0, "warn", "distribute", "DST_ROBOT_EVICTED", robot=robot, after_sec=60)
    for dt, level, logger, text in ((0.0, "info", "launch", f"All log files can be found below /home/robot/.ros/log/{r.wall(back).strftime('%Y-%m-%d-%H-%M-%S')}-{robot}"),
                                    (1.8, "info", "robot_state_broadcaster", f"publishing /{robot}/robot_state at 10 Hz"),
                                    (6.0, "info", "task_agent", "task_agent 啟動完成，等待任務"), (9.0, "info", "battery_monitor", f"電量 {pct}%")):
        r.line(back + dt, level, logger, text, robot=robot)
    r.status(back + 2.0, robot, "OFFLINE", "STANDBY")
    recovered(r, back + 2.6, robot, here, "offline", off + 0.5)
    over = {"robots": {robot: {"online": False, "activity": "stalled", "stall_reason": "offline", "blocked": True, "nearest": here}}}
    return key(
        iid, False, [robot], "", f"{robot} 離線了，為什麼？要怎麼處理？",
        f"{robot} 突然斷電：車的 log 最後一行是平常的電量（{pct}%，不是沒電），沒有任何關機、錯誤或斷線的紀錄就斷了（不是程式、網路或電量的問題），"
        f"registry 3 秒後判離線（REG_ROBOT_OFFLINE）、60 秒後從派工名單拿掉（DST_ROBOT_EVICTED）；是誰、為什麼斷電，紀錄裡看不到——實際上是現場的人推車時"
        f"碰到它的電源開關，{hm(r, back)} 有人把它開回來",
        [f"REG_ROBOT_OFFLINE robot={robot} prev=STANDBY", f"robot_{robot}.log：最後一行是電量 {pct}%，之後沒有關機、錯誤的紀錄",
         f"DST_ROBOT_EVICTED robot={robot} after_sec=60"],
        f"請現場確認 {robot} 為什麼斷電（電源開關、有沒有人動過）；開回來之後它會自己回到車隊",
        [["斷電", "電源", "突然", "沒有關機", "直接斷", "斷掉", "沒有紀錄", "看不出", "查不到"]], [["現場", "確認", "值班"]],
        [{"file": f"robot_{robot}.log", "all": ["電量"]}],
        ("REG_ROBOT_OFFLINE", robot, off - 1, off + 1), over, kind="地圖外")


TA_BROKEN = ((2.08, "error", "task_agent", "Traceback (most recent call last):"),
             (2.09, "error", "task_agent", "yaml.scanner.ScannerError: while scanning a simple key"),
             (2.1, "error", "task_agent", '  in "/home/robot/amr_ws/config/task_agent.yaml", line 12, column 1'),
             (2.11, "error", "task_agent", "could not find expected ':'"),
             (2.12, "error", "task_agent", '  in "/home/robot/amr_ws/config/task_agent.yaml", line 13, column 1'))
TA_BROKEN_TEXT = ("的設定檔寫壞了（task_agent.yaml 第 12 行 yaml 解析錯誤）", "設定檔改好，重新啟動 task_agent", "改好設定檔")


def slow_start(r, iid, robot, here, save_at, t, pkg, station, delay, mission, revert_at):
    """「判成停滯的秒數」被改小、起步慢一點就被判停滯（手冊會說錯的那一種）：save_at 時有人在系統參數頁存檔，resource_monitor.stall_sec 從 30 變成 5
    （save_tuning；不檢查範圍，tuning_routes.py:406-424；RM 每個 0.5 秒的週期照它判，resource_monitor_node.py:52-71）。t 時 robot 拿到 pkg、confirm
    照常送到，robot 照常要 delay 秒才起步；standby、拿著不是 waiting 的工作項、不在目標滿 stall_sec 就判停滯 reason=standby_with_item
    （resource_ledger.py:855-884），起步之後恢復（RSM_RECOVERED）。revert_at 時有人改回 30。回傳 (做完的時間, 答案)。"""
    save_tuning(r, save_at, {"resource_monitor.stall_sec": 5.0})
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
    inc.handshake(r, t + 3.0, item, robot, station)
    confirmed = t + 3.5
    r.line(confirmed + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {station}", robot=robot)
    say(r, robot, confirmed, [(0.3, "info", "GlobalPlanner", f"[GP] 收到路徑請求 mission={mission} goal_node={station} goal_xy=(None,None) yaw=90.0°")])
    stalled = confirmed + 5.0 + r.rng.uniform(0.1, 0.45)
    r.ev(stalled, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=here, reason="standby_with_item")
    start = confirmed + delay
    r.status(start, robot, "STANDBY", "RUNNING")
    recovered(r, start + 0.3, robot, here, "standby_with_item", stalled)
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(60, 200)))
    rec = {"item": item, "package": pkg, "station": station, "assigned": t + 2.0, "confirmed": confirmed, "running": start, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    end = arrive_done(r, start + r.rng.uniform(28, 36), robot, rec)
    save_tuning(r, revert_at, {"resource_monitor.stall_sec": 30.0})
    return end, key(
        iid, False, [robot], pkg, f"{robot} 拿著 {pkg} 停在 {here}，為什麼？要怎麼處理？",
        f"{hm(r, save_at)} 有人在系統參數頁存檔，「判成停滯的秒數」（resource_monitor.stall_sec）從 30 變成 5（WEB_TUNING_UPDATED 整頁存檔，那一行裡 "
        f"resource_monitor.stall_sec:5；網頁不檢查範圍）；{robot} 收到 confirm 之後照常要幾秒才起步（這一次 {delay:.1f} 秒），standby 拿著工作滿 5 秒就被判"
        f"停滯（RSM_STALLED reason=standby_with_item），隨後起步、恢復（RSM_RECOVERED）——confirm 有送到（DST_TASK_CONFIRMED、車的 log 收到任務），"
        f"車也沒有問題，是門檻被改小",
        [f"WEB_TUNING_UPDATED changes=…resource_monitor.stall_sec:5…", f"DST_TASK_CONFIRMED task={item} robot={robot}",
         f"robot_{robot}.log：收到任務（task_id={item}）", f"RSM_STALLED robot={robot} … reason=standby_with_item",
         f"RSM_RECOVERED robot={robot} … reason=standby_with_item", "/api/tuning：resource_monitor.stall_sec 5"],
        f"在系統參數頁把 resource_monitor.stall_sec 改回 30；不用取消重派 {pkg}",
        [["stall_sec", "判成停滯的秒數", "停滯的秒數", "停滯的門檻", "5 秒"], ["改成", "改為", "變成", "改小", "WEB_TUNING_UPDATED", "系統參數", "太短", "太小"]],
        [["30", "改回", "調回", "恢復"]],
        [{"file": "*", "all": ["WEB_TUNING_UPDATED", "resource_monitor.stall_sec:5"]}],
        ("RSM_STALLED", robot, stalled - 1, stalled + 1), kind="手冊說錯")


def reset_unconfirmed(r, iid, robot, here, back, t, pkg, station, since):
    """修好、開機了，沒有人按「已排除」：這個場域卡片 M 的「fail 時換車重做」與「要按已排除」開著（fault_fail_restart、fault_reset_confirm）。robot 上一班
    判失效（fail），晚上關機送修（r.offline，在 here）；back 時修好開機（開機的那幾行），回報 standby、在線——可是要有人在網頁按過「已排除」才清
    （resource_ledger.py:700-723），沒有人按，RM 照舊當它在等現場復位（快照 fault_state=await_reset、reset_confirmed=false；不記 RSM_FAULT_RESET），
    distribute 不派等現場復位的車（resource_allocator.py:705-708）。平台送來的 pkg 候選名單只有 robot（只有它能做），候選都不能接（DST_ASSIGN_BLOCKED
    reason=no_candidate，:795-816），一直到這一班結束。回傳答案。"""
    for dt, level, logger, text in ((0.0, "info", "launch", f"All log files can be found below /home/robot/.ros/log/{r.wall(back).strftime('%Y-%m-%d-%H-%M-%S')}-{robot}"),
                                    (1.8, "info", "robot_state_broadcaster", f"publishing /{robot}/robot_state at 10 Hz"),
                                    (6.0, "info", "task_agent", "task_agent 啟動完成，等待任務"), (9.0, "info", "battery_monitor", "電量 96%")):
        r.line(back + dt, level, logger, text, robot=robot)
    r.status(back + 2.0, robot, "OFFLINE", "STANDBY")
    recovered(r, back + 2.6, robot, here, "offline", r.offline[robot]["since"] + 0.5)
    item, created, blocked = _platform_blocked(r, t, [robot], pkg, station, END)
    over = {"items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": "", "held": False, "confirmed": False, "stage": "waiting",
                       "requested_at": r.wall(created).timestamp(), "priority": 0}]}
    return key(
        iid, False, [robot], pkg, f"平台送來的 {pkg} 一直派不出去，為什麼？要怎麼處理？",
        f"{pkg} 是平台送來的、候選名單只有 {robot}（只有它能做）；{robot} 上一班判失效（fail）、晚上關機送修，{hm(r, back)} 修好開機、回到線上（REG_ROBOT_STATUS "
        f"prev=OFFLINE next=STANDBY），可是「要按已排除」"
        f"開著（auto_dispatch.fault_reset_confirm）、沒有人在網頁按「已排除」——資源監控照舊當它在等現場復位（/api/resources：fault_state=await_reset、"
        f"reset_confirmed=false），distribute 不派等現場復位的車，候選名單扣掉它就沒有車可以挑（DST_ASSIGN_BLOCKED robot={robot} reason=no_candidate）",
        [f"DST_ASSIGN_BLOCKED task={item} robot={robot} reason=no_candidate", f"REG_ROBOT_STATUS robot={robot} prev=OFFLINE next=STANDBY（開機，之後沒有派工）",
         f"沒有 RSM_FAULT_RESET robot={robot}", f"/api/resources：{robot} state=standby、online、fault_state=await_reset、fault_reason=fail、reset_confirmed=false",
         "/api/auto_dispatch：fault_reset_confirm true"],
        f"確認 {robot} 真的修好之後，在網頁資源監控分頁對它按「已排除」，{pkg} 就會派給它；急的話請平台把別台加進候選名單重送",
        [["已排除", "confirm_reset", "reset_confirmed", "復位確認", "fault_reset_confirm", "等現場復位", "await_reset", "沒有確認", "沒確認"]],
        [["已排除", "confirm_reset", "按"]],
        [{"file": "*", "all": ["REG_ROBOT_STATUS", f"robot={robot}", "next=STANDBY"]}],
        ("DST_ASSIGN_BLOCKED", item, blocked - 1, blocked + 1), over, kind="有路")


def shutdown_no_hold(r, iid, robot, here, t, pkg, station, off_at):
    """維修前沒有暫停派遣就關機：robot 在 station 作業到一半（拿著 pkg 的工作項），要維修它的人直接把它關機——車的 log 是正常關機的那幾行（PathRecorder
    收到 shutdown 訊號強制存檔，PathRecorderNode.py:366-374；launch 記每個程式正常結束），沒有在網頁名冊暫停派遣（沒有 WEB_DISPATCH_HOLD／RSM_DISPATCH_HOLD）。
    registry 3 秒後判離線、RM 判停滯 reason=offline；60 秒後 distribute 把它從派工名單拿掉（DST_ROBOT_EVICTED）、扣住它手上的工作項（DST_TASK_HELD）。
    這一班之內沒有開回來。回傳答案。"""
    item, start, rec = dispatch(r, t, robot, pkg, station, here)
    arrived = start + r.rng.uniform(26, 32)
    r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=station, item=item)
    r.status(arrived + 0.5, robot, "RUNNING", "STANDBY")
    rec["arrived"] = arrived
    say(r, robot, off_at, [(0.0, "warn", "path_recorder", "[PathRecorder] 收到 shutdown 訊號，強制存檔..."),
                           (0.6, "info", "launch", "process has finished cleanly [pid 2214]"), (0.7, "info", "launch", "process has finished cleanly [pid 2231]"),
                           (0.9, "info", "launch", "process has finished cleanly [pid 2188]")])
    off = off_at + 3.6
    r.status(off, robot, "STANDBY", "OFFLINE")
    r.ev(off + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=station, reason="offline")
    r.ev(off + 60.0, "warn", "distribute", "DST_ROBOT_EVICTED", robot=robot, after_sec=60)
    r.ev(off + 60.02, "warn", "distribute", "DST_TASK_HELD", task=item, robot=robot)
    over = {"robots": {robot: {"online": False, "activity": "stalled", "stall_reason": "offline", "blocked": True, "nearest": station}}}
    return key(
        iid, False, [robot], pkg, f"{robot} 在 {station} 作業到一半離線了，為什麼？要怎麼處理？",
        f"{hm(r, off_at)} {robot} 被正常關機（robot_{robot}.log：[PathRecorder] 收到 shutdown 訊號、各程式 process has finished cleanly——是有人關的，不是當機"
        f"或斷電），手上還有 {pkg}；關機前沒有暫停派遣（名冊、資源監控都沒有 {robot} 的暫停派遣紀錄），registry 判離線（REG_ROBOT_OFFLINE），60 秒後 "
        f"distribute 把它從派工名單拿掉（DST_ROBOT_EVICTED）、扣住它手上的工作項（DST_TASK_HELD）——實際上是要維修它的人直接關機",
        [f"robot_{robot}.log：[PathRecorder] 收到 shutdown 訊號，強制存檔...", f"robot_{robot}.log：process has finished cleanly",
         f"REG_ROBOT_OFFLINE robot={robot} prev=STANDBY", f"DST_TASK_HELD task={item} robot={robot}", f"沒有 WEB_DISPATCH_HOLD robot={robot}"],
        f"問現場是誰關的、要修多久；修很久就取消 {pkg} 改派別台；之後維修前先在名冊暫停派遣（連手上的工作也停）再關機",
        [["關機", "shutdown", "finished cleanly", "有人關", "手動關", "正常結束", "關掉"]], [["暫停派遣", "改派", "取消", "現場", "誰關"]],
        [{"file": f"robot_{robot}.log", "all": ["shutdown"]}],
        ("REG_ROBOT_OFFLINE", robot, off - 1, off + 1), over, kind="有路")


def wheel_stuck(r, iid, t, robot, here, pkg, station, edge, stuck_after, free_after):
    """地圖外：robot 往 station 的路上，在 edge 被地上的電線卡住、輪子打滑——車照常在跑（running、限速照舊、沒有排程衝突：班 G 把它排除在隨機的衝突
    之外），位置卻沒有前進；車的 log 沒有任何錯誤或障礙物的紀錄（車以為自己在走）。RM 滿 stall_sec（30 秒，那時已經改回 30）判停滯 reason=no_progress；
    free_after 秒時現場的人把電線拿開，車接著走。回傳 (做完的時間, 答案)。"""
    _, start, rec = dispatch(r, t, robot, pkg, station, here)
    stuck = start + stuck_after
    stalled = stuck + 30.0 + r.rng.uniform(0.1, 0.45)
    r.ev(stalled, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=edge, reason="no_progress")
    freed = start + free_after
    recovered(r, freed + 2.0, robot, edge, "no_progress", stalled)
    end = arrive_done(r, freed + r.rng.uniform(12, 18), robot, rec)
    return end, key(
        iid, False, [robot], pkg, f"{robot} 停在 {edge} 不動了，為什麼？要怎麼處理？",
        f"{robot} 在 {edge} 一直有在跑（running、沒有排程衝突、限速也沒有被降到 0），位置卻 30 秒沒有前進（RSM_STALLED reason=no_progress）；車自己的 log "
        f"沒有任何錯誤、障礙物的紀錄——系統裡看不出原因。實際上是輪子被地上的電線卡住、打滑",
        [f"RSM_STALLED robot={robot} resource={edge} reason=no_progress", f"沒有 SCH_CONFLICT robot={robot}", f"robot_{robot}.log：沒有錯誤、障礙物的紀錄"],
        f"請現場到 {edge} 看 {robot}（是不是卡住、打滑、被東西絆住）",
        [["看不出", "查不到", "沒有紀錄", "卡住", "打滑", "絆住", "現場"]], [["現場", "確認", "值班"]],
        [{"file": "*", "all": ["REG_ROBOT_STATUS", f"robot={robot}", "next=RUNNING"]}],
        ("RSM_STALLED", robot, stalled - 1, stalled + 1), kind="地圖外")


# ================================================================ 七班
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


def shift_d():
    """班 D（12-17 早上；沒看過的原因，這一批都不調：holdout 不用分）：tb5 在這一班開始前就在 13 站故障、關機推走送修，離線的保守佔用沒有人清掉。
    D1 tb1 經過被移動過的貨架、定位跟地圖對不上，安全暫停（手冊查得到的那一種）；D2 有人在系統參數頁把每次排程最多處理幾個衝突改成 6，tb2、tb3 的衝突
    排不完、停車告警把兩台停住；D3 tb2 要去的 13 站被離線的 tb5 保守佔用（只按了 BLOCKED 已處理），在站外等太久；D4 有人用 tb1 自己的 Dashboard
    自由導航開到路網外，定位不到；D5 tb4 去 31 充電，充電樁沒有輸出，對樁之後等不到開始充電、回報 fail（手冊會說成車的故障）。
    差一點的：tb4 經過貨架附近時定位短暫不能用 5 秒；上限改小之後第一次衝突比較多的重排（5 個）還排得完。背景的工作包從 WP_D100 起編。"""
    r = inc.Run(datetime(2026, 12, 17, 9, 0, 0, tzinfo=inc.TZ), 3401)
    r.offline = {"tb5": {"at": "13", "since": -2580.0}}
    keys, near = [], []
    r.reserved = [("13", 0.0, END + 1), ("16", 230.0, 620.0), ("17", 420.0, 560.0), ("18", 590.0, 760.0), ("11", 670.0, 1000.0),
                  ("15", 680.0, 1000.0)]   # 出事的那幾件要用的站（13 整班被 tb5 保守佔用）
    floor = Floor(r, inc.names("D", 100), {"tb1": ("21", 0.0), "tb2": ("22", 6.0), "tb3": ("23", 11.0), "tb4": ("11", 3.0)})
    floor.hold.update({"tb1": 230.0, "tb4": 420.0, "tb2": 600.0, "tb3": 676.0})
    # D1：tb1 經過被移動過的貨架，定位跟地圖對不上，安全暫停約 3 分半
    floor.run(230.0)
    end1, here1, k = scan_mismatch(r, "D1_scan_mismatch", 230.0, "tb1", floor.take("tb1", 230.0), "WP_D21", "16", "5->6", 215.0)
    keys.append(k)
    floor.give("tb1", end1, here1, hold=600.0)
    # 差一點的：tb4 經過同一帶，定位短暫不能用 5 秒
    floor.run(420.0)
    end4, here4, blip = pause_blip(r, 420.0, "tb4", floor.take("tb4", 420.0), "WP_D25", "17", 5.0)
    near.append(blip)
    floor.give("tb4", end4, here4, hold=600.0)
    # D2：上限被改成 6；tb2 在 18 作業完出發時跟往 11 的 tb3 排不開（這段時間 tb1、tb4 沒有工作、停著）
    floor.run(600.0)
    h1, h4 = floor.take("tb1", 600.0), floor.take("tb4", 600.0)
    _, start2, rec2 = dispatch(r, 600.0, "tb2", "WP_D31", "18", floor.take("tb2", 600.0))
    left2 = arrive_done(r, start2 + r.rng.uniform(30, 36), "tb2", rec2, work=48.0)
    floor.run(676.0)
    _, _, rec3 = dispatch(r, 676.0, "tb3", "WP_D35", "11", floor.take("tb3", 676.0))
    _, go2, rec2b = dispatch(r, max(left2, 696.0), "tb2", "WP_D33", "15", "")       # 停在 18 等放行：放行之後才離站
    places = {"tb2": ("18", "St_18", "18->40"), "tb3": ("4->10", "Eg_4_to_10", "4->10")}
    released, extra, script, note, k = capped_hold(r, "D2_capped_hold", ("tb2", "tb3"), 380.0, go2, 905.0, places)
    keys.append(k)
    r.ev(released + 2.0, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb2", resource="18", seconds=round(released + 2.0 - rec2["arrived"], 1))
    end2 = arrive_done(r, released + r.rng.uniform(25, 32), "tb2", rec2b)
    end3 = arrive_done(r, released + r.rng.uniform(18, 24), "tb3", rec3)
    floor.give("tb1", released, h1, hold=1600.0)
    floor.give("tb4", released, h4, hold=1990.0)
    floor.give("tb2", end2, "15", hold=1330.0)
    floor.give("tb3", end3, "11")
    # D3：tb2 的工作包要去 13，被離線的 tb5 保守佔用；09:04 有人按了 tb5 的 BLOCKED 已處理，09:28 才清掉保守佔用
    floor.run(1330.0)
    end2, waiting, k = offline_occupancy(r, "D3_offline_occupancy", 1330.0, "tb2", floor.take("tb2", 1330.0), "WP_D41", "13", "tb5", 252.0, 1715.0)
    keys.append(k)
    floor.give("tb2", end2, "13")
    # D4：有人用 tb1 自己的 Dashboard 自由導航，開到路網外（之後沒回來）
    floor.run(1600.0)
    no_plan, off, k = free_nav(r, "D4_free_nav", 1600.0, "tb1", floor.take("tb1", 1600.0), (24.3, -6.1, 90.0), "22", 4.6, r.rng.uniform(42, 48))
    keys.append(k)
    floor.give("tb1", END, "路網外")
    # D5：tb4 電量低去 31 充電，31 的充電樁沒有輸出
    floor.run(1990.0)
    _, k = charger_no_power(r, "D5_charger_no_power", 1990.0, "tb4", floor.take("tb4", 1990.0), "31", 29)
    keys.append(k)
    floor.give("tb4", END, "31")
    floor.run(END)
    overlay(keys, [waiting])
    inc.finish(r, extra=extra, script=script, no_plan={"tb1": no_plan}, gone={"tb1": off})
    if note["near"] is None:
        raise RuntimeError("shift_d：上限改小之後沒有兩台一起跑的重排（差一點的那一次）")
    near.append({"what": "排程每次最多處理幾個衝突改成 6 之後，第一次衝突比較多的重排（5 個）還在上限之內，排完了（capped=false）",
                 "at": r.wall(note["near"]).isoformat()})
    return r, keys, sorted(near, key=lambda x: x["at"])


def shift_e():
    """班 E（12-18 早上；沒看過的原因，這一批都不調：holdout 不用分）：E1 tb5 去 32 充電，32 的對樁標記被遮住，對樁失敗（手冊查得到的那一種）；
    09:06 地圖換成 Plant3 v8（18 站移了位置），現場請每台車重新讀站點檔，tb2 在跑任務、GlobalPlanner 拒絕；09:09 管理者把 32 指定給 tb1；
    E2 tb4 電量低，32 空著卻不能用、31 有 tb5 在充；E3 tb3 被碰到急停，復位了卻沒有人下繼續指令（手冊會說成保護區有障礙物）；E4 平台的工作包做到一半，
    資料庫停了的時候 orchestrtor 的行程重新啟動，接不回、被標成中止；E5 tb2 照舊版地圖開到 18，定位不到。差一點的：tb4 被碰到急停，復位後隨即下繼續
    指令（安全模式 6 秒）。背景的工作包從 WP_E100 起編。"""
    r = inc.Run(datetime(2026, 12, 18, 9, 0, 0, tzinfo=inc.TZ), 3501)
    keys, near = [], []
    r.reserved = [("32", 240.0, 700.0), ("16", 360.0, 520.0), ("17", 570.0, 700.0), ("31", 640.0, END + 1), ("13", 940.0, 1400.0),
                  ("12", 1430.0, 1520.0), ("16", 1490.0, 1680.0), ("18", 1840.0, END + 1)]   # 出事的那幾件要用的站
    floor = Floor(r, inc.names("E", 100), {"tb1": ("21", 0.0), "tb2": ("22", 5.0), "tb3": ("23", 9.0), "tb4": ("24", 13.0), "tb5": ("11", 2.0)})
    floor.hold.update({"tb5": 250.0, "tb2": 370.0, "tb4": 580.0, "tb3": 950.0, "tb1": 1440.0})
    # E1：tb5 電量低去 32 充電，32 的對樁標記被遮住（09:10 現場清掉、復位）
    floor.run(250.0)
    failed5, k = dock_marker(r, "E1_dock_marker", 250.0, "tb5", floor.take("tb5", 250.0), "32", 29)
    keys.append(k)
    old = r.work["tb5"][-1]["package"]
    # 換地圖：tb2 在跑往 16 的工作包時現場請每台車重新讀站點檔
    floor.run(370.0)
    _, start2, rec2 = dispatch(r, 370.0, "tb2", "WP_E21", "16", floor.take("tb2", 370.0))
    floor.give("tb2", arrive_done(r, start2 + r.rng.uniform(48, 56), "tb2", rec2), "16", hold=2030.0)
    floor.run(580.0)
    reload_at = {"tb2": start2 + 22.0}
    for rb, lo in (("tb1", 380.0), ("tb3", 395.0), ("tb4", 410.0), ("tb5", 425.0)):
        reload_at[rb] = idle_at(r, rb, lo, lo + 150.0)
        if reload_at[rb] is None:
            raise RuntimeError(f"shift_e：{rb} 在 {lo:.0f}～{lo + 150:.0f} 秒一直在跑，找不到重新讀站點檔的時間")
    map_reload(r, reload_at, "tb2")
    # 差一點的：tb4 往 17 的路上被碰到急停，4 秒後復位、隨即下繼續指令
    end4, here4, blip = estop_blip(r, 580.0, "tb4", floor.take("tb4", 580.0), "WP_E31", "17", "6->7")
    near.append(blip)
    floor.give("tb4", end4, here4, hold=880.0)
    # tb5 復位（現場清掉 32 的遮蓋物、下 /cmd_stop），取消留著的去充電；32 已經指定給 tb1，RM 請 tb5 去 31 充電
    reset = 650.0
    r.line(reset - 0.3, "info", "RobotStateBroadcaster", "🛑 收到 /cmd_stop：清除 station_sequence，sequence.state → standby", robot="tb5")
    r.status(reset, "tb5", "FAIL", "STANDBY")
    recovered(r, reset + 0.6, "tb5", "32", "fail", failed5 + 0.5)
    r.ev(reset + 4.0, "info", "fastapi_resource_bridge", "WEB_PACKAGE_CANCEL", package=old)
    r.ev(reset + 4.05, "info", "orchestrtor", "ORC_PACKAGE_CANCELLED", package=old)
    r.line(reset + 15.0, "info", "battery_monitor", "電量 27%", robot="tb5")
    on5, _ = dock_trip(r, reset + 16.0, "tb5", "32", "31", 27, r.rng.uniform(26, 32), "charge")
    r.line(on5 + 0.8, "info", "charger", "到站 31，開始充電（電量 27%）", robot="tb5")
    resume5 = charging(r, "tb5", "31", 27, on5, END)
    # E2：tb4 閒著、電量掉到 29%；32 指定給 tb1（09:09），31 有 tb5 在充
    floor.run(880.0)
    h4 = floor.take("tb4", 880.0)
    keys.append(fixed_charger(r, "E2_fixed_charger", "tb4", h4, 899.5, "tb1", "32", "tb5", "31", 540.0))
    # tb5 充到 80% 接到工作離開 31，tb4 才挑到 31
    _, left5, rec5 = dispatch(r, resume5 + 4.0, "tb5", "WP_E51", floor.park(resume5 + 4.0, "tb5"), "31")
    floor.give("tb5", arrive_done(r, left5 + r.rng.uniform(28, 36), "tb5", rec5, work=3.0), rec5["station"])
    r.line(left5 - 8.0, "info", "battery_monitor", "電量 26%", robot="tb4")
    on4, _ = dock_trip(r, left5 + 5.0, "tb4", h4, "31", 26, r.rng.uniform(30, 38), "charge")
    resume4 = charging(r, "tb4", "31", 26, on4, END - 60.0)
    if resume4 is None:
        floor.give("tb4", END, "31")
    else:                                                        # 充到 80% 接到工作、離開 31
        _, left4, rec4 = dispatch(r, resume4 + 4.0, "tb4", "WP_E91", floor.park(resume4 + 4.0, "tb4"), "31")
        floor.give("tb4", arrive_done(r, left4 + r.rng.uniform(25, 32), "tb4", rec4, work=3.0), rec4["station"])
    charged = [(on5, left5, {"robots": {"tb5": {"is_charging": True}}}), (on4, left4 if resume4 else END + 1, {"robots": {"tb4": {"is_charging": True}}})]
    # E3：tb3 被碰到急停，復位了沒有人下繼續指令，約 5 分半後現場的人來下
    floor.run(950.0)
    end3, here3, k = estop_no_resume(r, "E3_estop_no_resume", 950.0, "tb3", floor.take("tb3", 950.0), "WP_E41", "13", STALL_EDGE, 4.0, 1300.0)
    keys.append(k)
    floor.give("tb3", end3, here3, hold=1840.0)
    # E4：平台的工作包做到第二站，資料庫停了（09:24:55），09:26 orchestrtor 的行程重新啟動，09:30:50 資料庫回來。接不回的是行程裡全部的工作包：
    # 別的車那時候沒有做到一半的工作包（重新啟動前 20 秒起不排新的，重新啟動之後才接著排）
    crash = 1560.0
    for rb in ("tb2", "tb3", "tb5"):
        floor.hold[rb] = min(floor.hold[rb], crash - 20.0)
    floor.run(1440.0)
    (end1, here1), k = restore_failed(r, "E4_restore_failed", "tb1", floor.take("tb1", 1440.0), 1440.0, "WP_E61", "platform_a", ["12", "16", "14"],
                                      1495.0, crash, 1850.0)
    keys.append(k)
    floor.give("tb1", end1, here1)
    for rb, hold in (("tb2", 2030.0), ("tb3", 1840.0), ("tb5", END)):
        floor.free[rb], floor.hold[rb] = max(floor.free[rb], crash + 8.0), hold
    # 讀到新版地圖的 tb3 照常去 18、到站；之後開去待命位
    floor.run(1840.0)
    _, start3, rec3 = dispatch(r, 1840.0, "tb3", "WP_E71", "18", floor.take("tb3", 1840.0))
    t3 = arrive_done(r, start3 + r.rng.uniform(30, 36), "tb3", rec3, work=12.0)
    p3 = floor.park(t3, "tb3")
    _, left3, rec_p = dispatch(r, t3 + 1.0, "tb3", "WP_E73", p3, "18")
    floor.give("tb3", arrive_done(r, left3 + r.rng.uniform(25, 32), "tb3", rec_p, work=3.0), p3)
    # E5：tb2 還是舊版地圖，開到舊的 18 的位置回報到站，定位不到（之後沒處理）
    floor.run(2030.0)
    _, k = robot_map_old(r, "E5_robot_map_old", 2030.0, "tb2", floor.take("tb2", 2030.0), "WP_E81", "18", 57, 2.41, reload_at["tb2"])
    keys.append(k)
    floor.give("tb2", END, "路網外")
    floor.run(END)
    overlay(keys, charged)
    inc.finish(r)
    return r, keys, near


def shift_f():
    """班 F（12-19 早上；沒看過的原因，這一批都不調：holdout 不用分）：這個場域自動調度的「閒置回待命區」開著。F1 tb1 往 16 的路上 6->7 那一段一直過不去
    （走道上放了棧板），GlobalPlanner 重試耗盡、回報 fail（手冊查得到的那一種）；09:05 有人把調度端的地圖檔原地換成 Plant3 v9（多了 19 站），現場請每台車
    重新讀站點檔，predictor 與 resource_monitor 沒有重新啟動；F2 往 19 的 WP_F31 派給 tb2，預測把 19 剔掉、tb2 沒有計畫（手冊會說成任務的站不在地圖上）；
    F3 09:11 管理者把「閒置回待命區」關掉，tb4 在 15 做完停在站上，綁著 15 的 tb3 在站外等、被放掉；F4 09:23 有人在系統參數頁存檔，「判成離線的秒數」
    從 3.0 打成 0.3，tb5 反覆離線又回來（09:31 改回）；F5 tb2 閒著時被現場的人碰到電源開關斷電（地圖外）。差一點的：tb5 定位短暫不能用 5 秒。
    背景的工作包從 WP_F100 起編。"""
    r = inc.Run(datetime(2026, 12, 19, 9, 0, 0, tzinfo=inc.TZ), 3601)
    site(r, auto={"idle_return": True})
    keys, near = [], []
    r.reserved = [("16", 220.0, 420.0), ("17", 400.0, 560.0), ("15", 930.0, 1440.0)]   # 出事的那幾件要用的站
    floor = Floor(r, inc.names("F", 100), {"tb1": ("21", 0.0), "tb2": ("22", 5.0), "tb3": ("23", 9.0), "tb4": ("24", 13.0), "tb5": ("11", 2.0)})
    floor.hold.update({"tb1": 230.0, "tb5": 400.0, "tb2": 560.0, "tb4": 940.0, "tb3": 1040.0})
    # F1：tb1 往 16 的路上 6->7 過不去，GlobalPlanner 重試耗盡、回報 fail；09:10:50 現場搬開棧板、復位
    floor.run(230.0)
    _, k = route_fail(r, "F1_route_fail", 230.0, "tb1", floor.take("tb1", 230.0), "WP_F21", "16", 41, 3, "6->7", 650.0)
    keys.append(k)
    floor.give("tb1", 652.0, "6->7")
    # 差一點的：tb5 經過貨架附近時定位短暫不能用 5 秒
    floor.run(400.0)
    end5, here5, blip = pause_blip(r, 400.0, "tb5", floor.take("tb5", 400.0), "WP_F25", "17", 5.0)
    near.append(blip)
    floor.give("tb5", end5, here5)
    # F2：09:05 地圖原地換成 v9；每台車閒著時重新讀站點檔；10 分鐘後往 19 的 WP_F31 派給 tb2
    floor.run(560.0)
    reload_at = {}
    for rb, lo in (("tb1", 340.0), ("tb2", 350.0), ("tb3", 360.0), ("tb4", 370.0), ("tb5", 380.0)):
        reload_at[rb] = idle_at(r, rb, lo, lo + 170.0)
        if reload_at[rb] is None:
            raise RuntimeError(f"shift_f：{rb} 在 {lo:.0f}～{lo + 170:.0f} 秒一直在跑，找不到重新讀站點檔的時間")
    nop, done2, k = map_new_station(r, "F2_map_new_station", "tb2", floor.take("tb2", 560.0), 300.0, reload_at, 600.0, "WP_F31", "19", 52)
    keys.append(k)
    floor.give("tb2", done2, "19", hold=1880.0)
    # F3：09:11:40 管理者把「閒置回待命區」關掉；tb4 在 15 做完停在站上，綁著 15 的 tb3 等不到站；09:21:30 現場的人把 tb4 派去待命位
    floor.run(940.0)
    here4 = floor.take("tb4", 940.0)
    floor.run(1040.0)
    leave = 1290.0
    (end3, end4, park4, _), k = idle_return_off(r, "F3_idle_return_off", 700.0, "tb4", here4, 950.0, "tb3", floor.take("tb3", 1040.0), 1050.0,
                                                "WP_F41", "WP_F45", "15", leave, "WP_F47", floor.park(leave, "tb4"))
    keys.append(k)
    floor.give("tb4", end4, park4)
    floor.give("tb3", end3, "15")
    # F4：09:23 系統參數頁存檔，判成離線的秒數變成 0.3；tb5 反覆離線又回來；09:31 改回 3.0
    floor.run(1880.0)
    keys.append(offline_flaps(r, "F4_offline_flaps", "tb5", 1380.0, [(1452.3, 0.8), (1531.6, 0.6), (1544.9, 0.9), (1662.2, 0.7), (1771.5, 0.5)], 1860.0))
    # F5：tb2 閒著時被現場的人碰到電源開關斷電，兩分多鐘後開回來
    here2 = floor.take("tb2", 1880.0)
    keys.append(power_cut(r, "F5_power_cut", "tb2", here2, 1905.0, 2040.0, 63))
    floor.give("tb2", 2045.0, here2)
    floor.run(END)
    inc.finish(r, used_up={"tb2": nop})
    return r, keys, near


def shift_g():
    """班 G（12-20 早上；沒看過的原因，這一批都不調）：場域打開了卡片 M 的「fail 時換車重做」與「要按已排除」（還有閒置回待命區）。tb3 上一班判失效，
    晚上關機送修，09:12 修好開機，一直沒有人按「已排除」（整班停在 23、沒有派工）。G1 tb5 的 TaskAgent 重新啟動時設定檔寫壞了、沒起來，授權一直逾時（手冊查得到的
    那一種）；G2 09:07 有人在系統參數頁存檔，「判成停滯的秒數」從 30 改成 5，tb1 起步慢了幾秒就被判停滯（手冊會說成 confirm 沒送到；09:20 改回 30）；
    G3 平台送來只有 tb3 能做的 WP_G41 派不出去；G4 要維修 tb2 的人沒有先暫停派遣就關機，tb2 手上的工作項被扣住；G5 tb4 在 6->7 被地上的電線卡住、
    輪子打滑（地圖外；這一班的隨機衝突不排 tb4）。差一點的：tb1 被碰到急停，復位後隨即下繼續指令。背景的工作包從 WP_G100 起編。"""
    r = inc.Run(datetime(2026, 12, 20, 9, 0, 0, tzinfo=inc.TZ), 3701)
    site(r, auto={"idle_return": True, "fault_fail_restart": True, "fault_reset_confirm": True})
    r.offline = {"tb3": {"at": "23", "since": -54000.0}}          # 上一班判失效，晚上關機送修
    keys, near = [], []
    r.reserved = [("23", 0.0, END + 1), ("16", 130.0, 520.0), ("13", 550.0, 700.0), ("12", 1290.0, 1430.0), ("14", 1440.0, END + 1), ("17", 1850.0, 2130.0)]
    floor = Floor(r, inc.names("G", 100), {"tb1": ("21", 0.0), "tb2": ("22", 5.0), "tb4": ("24", 13.0), "tb5": ("11", 2.0)})
    floor.hold.update({"tb5": 90.0, "tb1": 560.0, "tb2": 1440.0, "tb4": 1850.0})
    # G1：tb5 的 TaskAgent 重新啟動時設定檔寫壞了；09:05:30 改好、重新啟動
    floor.run(90.0)
    end5, at5, k = taskagent_crash(r, "G1_taskagent_config", "tb5", floor.take("tb5", 90.0), 90.0, 140.0, "WP_G21", "16", 330.0,
                                   error=TA_BROKEN, text=TA_BROKEN_TEXT)
    keys.append(dict(k, kind="已知"))
    floor.give("tb5", end5, at5)
    # G2：09:07 系統參數頁存檔，判成停滯的秒數變成 5；tb1 起步 7 秒被判停滯；09:20 改回 30
    floor.run(560.0)
    end1, k = slow_start(r, "G2_slow_start", "tb1", floor.take("tb1", 560.0), 420.0, 565.0, "WP_G31", "13", 7.2, 63, 1200.0)
    keys.append(k)
    floor.give("tb1", end1, "13", hold=1290.0)
    # G3：平台送來只有 tb3 能做的工作包，tb3 等現場復位、沒人按「已排除」
    keys.append(reset_unconfirmed(r, "G3_reset_unconfirmed", "tb3", "23", 720.0, 1000.0, "WP_G41", "18", -55080.0))
    # 差一點的：tb1 往 12 的路上被碰到急停，4 秒後復位、隨即下繼續指令
    floor.run(1290.0)
    end1, here1, blip = estop_blip(r, 1290.0, "tb1", floor.take("tb1", 1290.0), "WP_G35", "12", "2->3")
    near.append(blip)
    floor.give("tb1", end1, here1)
    # G4：要維修 tb2 的人沒有先暫停派遣，在 14 作業到一半直接關機
    floor.run(1440.0)
    keys.append(shutdown_no_hold(r, "G4_shutdown_no_hold", "tb2", floor.take("tb2", 1440.0), 1445.0, "WP_G51", "14", 1505.0))
    # G5：tb4 往 17 的路上在 6->7 被地上的電線卡住、輪子打滑，三分多鐘後現場的人拿開
    floor.run(1850.0)
    end4, k = wheel_stuck(r, "G5_wheel_stuck", 1855.0, "tb4", floor.take("tb4", 1850.0), "WP_G61", "17", "6->7", 14.0, 220.0)
    keys.append(k)
    floor.give("tb4", end4, "17")
    floor.run(END)
    since = r.wall(-55080.0).timestamp()
    overlay(keys, [(-1e9, END + 1, {"robots": {"tb3": {"fault_state": "await_reset", "fault_reason": "fail", "fault_since": since, "reset_confirmed": False}},
                                    "occupancies": {"tb3": [{"robot_id": "tb3", "kind": "node", "resource_id": "23", "edge_ids": [], "basis": "arrived",
                                                             "confirmed": True, "since": since + 1800.0}]}})])
    inc.finish(r, script=lambda t, now, req: ((), ["tb4"], 0, {}))
    return r, keys, near


# ================================================================ 第八、九班的事：再下一批沒看過的原因（照 fih_rmf_system 與 amr_base_sw 701a1774b 的程式，
# 都只讀；下面的「檔名:行號」都是那一版）。機器人那一側的 log 照程式裡的原文寫（task_agent、LocalDock、RobotStateBroadcaster、launch）；電量只在
# 調度系統的事件（DST_BATTERY_HOLD）——amr_base_sw 沒有 battery_monitor、charger 這種 log，RobotStateBroadcaster 只在收到第一則電池資訊與充電中
# 改變時寫（RobotStateBroadcaster.py:337-356）。這兩班都不排去充電、離樁：開了對樁（dock_on_arrival，task_agent.py:115、:1130-1133）的車，對樁、
# 離樁的那一段 RobotStateBroadcaster 報 running（:602-615）、序列是空的，預測的計畫就是空的（spatio_temporal_predictor.py:298-399），adapter 會記
# ADP_FALLBACK_START no_plan（觸發表會推）。到站就回報完成（task_agent.py:1093-1115、:1156-1166；這兩班的平台工作包、回待命區都不帶步驟）。
# 站點那一列照真的系統寫（grant_rows）：granted、queue 是工作項，users 是目標站是這一站的車（resource_ledger.py:972-977；前七班照舊）。
def orc_seq(r):
    """這一班 orchestrtor 的 run_id 與下一個序號（自動開的工作包的 id「AUTO-IDLE-車-run_id-序號」，orchestrator.py:1030-1047）。"""
    if not hasattr(r, "orc"):
        r.orc, r.orc_n = f"{r.rng.getrandbits(32):08x}", 0
    r.orc_n += 1
    return r.orc, r.orc_n


def leg_start(r, a, robot, item, pkg, station, here, mode, since, kind="regular"):
    """一站從配到車到出發：DST_TASK_ASSIGNED（a）、給站、授權到 confirm；車的 log 寫受理（type 是任務的種類 kind，resource_allocator.py:884-889）、
    confirm 通過、啟動導航（task_agent.py:767-773、:793、:806）。since 是到 here 的時間（RSM_STATION_LEFT 的秒數）。回傳 (出發的時間, 工作的紀錄)。"""
    r.ev(a, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode=mode)
    r.ev(a + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
    inc.handshake(r, a + 1.0, item, robot, station)
    say(r, robot, a + 1.0, [(0.001, "info", "task_agent", f"📦 [allocator] 受理派工: task_id={item}, type={kind}, action=move, station={station}，"
                                                         "回報 yes，等待 confirm 才啟動導航"),
                            (0.501, "info", "task_agent", f"🤝 [allocator] confirm 通過: task_id={item}，握手旗標切回 no"),
                            (0.502, "info", "task_agent", f"🚀 [allocator] 啟動導航: task_id={item}, station={station}")])
    start = a + 2.0
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=round(start - since, 1))
    rec = {"item": item, "package": pkg, "station": station, "assigned": a, "confirmed": a + 1.5, "running": start, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    return start, rec


def fin_at_arrival(r, t, robot, rec, index="1/1", last=True):
    """到站就回報完成（task_agent.py:1093-1115 的 ✅ 任務完成、:1156-1166 回報 task_exec_fin 之後回到 IDLE、:430-438 清掉交握）：RSM_STATION_ARRIVED、
    回到 standby，orchestrtor 與 distribute 收完成（last：這一站是工作包的最後一站）。回傳做完的時間。"""
    st, item = rec["station"], rec["item"]
    r.ev(t, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=st, item=item)
    r.status(t + 0.5, robot, "RUNNING", "STANDBY")
    say(r, robot, t, [(-0.03, "info", "task_agent", f"✅ 任務完成，到達站點 {st}"), (-0.02, "info", "task_agent", f"📮 已回報任務執行完成: task_id={item}"),
                      (-0.01, "info", "task_agent", f"🧹 [allocator] task_id={item} 結束，清除交握狀態")])
    d = t + 0.1
    r.ev(d, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
    r.ev(d + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
    r.ev(d + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
    r.ev(d + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=rec["package"], station=st, index=index)
    if last:
        r.ev(d + 0.41, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=rec["package"], iterations=1)
    rec["arrived"], rec["done"] = t, d
    return d


def platform_loop(r, t, robot, pkg, stations, rounds, here, since, travel, client="platform_a", die_at=None):
    """平台送來的循環工作包、保留一台車（H1、H3、I3 共用）：dispatch_api 收下（API_WP_ACCEPTED，帶 loop_count），orchestrtor 建立（ORC_PACKAGE_RECEIVED
    loop=true，orchestrator.py:353-407），一站一站派（ORC_ITEM_DISPATCHED，iteration 是第幾輪；工作項的 id「工作包::輪::站::run-序號」，:661-663、:722-770）。
    第一站照常挑車（mode=auto），confirm 之後 distribute 把這台保留給這個工作包（DST_ROBOT_RESERVED，resource_allocator.py:315-321），之後每一站收到時就
    指定給它（DST_TASK_RECEIVED assign=這台、DST_TASK_ASSIGNED mode=reserved，:523-530、:760-766）；保留中的車不在可派的名單裡（:704-711），
    電量低也照樣派這個工作包的站（Q84 甲，:733-737），自動充電也不叫它（resource_ledger.py:1612-1621）。一輪做完接著派下一輪（orchestrator.py:834-851）；
    全部做完記 ORC_PACKAGE_DONE、請 distribute 放掉保留（ORC_RELEASE_SENT reason=completed → DST_RELEASE_RECEIVED → DST_RESERVATION_RELEASED，
    ResourceAllocator_node_HTML_demo.py:186-189、resource_allocator.py:330-370）。平台的事件（ORC_WP_EVENT、API_WP_EVENT）不寫（跟前七班平台的工作包一樣）。
    travel(從, 到)：走那一段的秒數；die_at：車在那之後的第一段路上斷電（不再發狀態），停在那裡，之後的事由那一件寫。
    回傳 {"legs": [每一站的紀錄], "end": 放掉保留的時間（斷電時 None）, "died": (斷電的時間, 那一站的紀錄) 或 None}。"""
    rid = f"{r.rng.getrandbits(32):08x}"
    r.ev(t, "info", "dispatch_api", "API_WP_ACCEPTED", package=pkg, client=client, stations=list(stations), loop_count=rounds)
    r.ev(t + 0.05, "info", "orchestrtor", "ORC_PACKAGE_RECEIVED", package=pkg, stations=list(stations), loop=True, loop_count=rounds,
         task_type="regular", task_level="normal", assign="")
    w, seq, legs = t + 0.5, 0, []
    for it in range(rounds):
        for idx, st in enumerate(stations):
            seq += 1
            item = f"{pkg}::{it}::{idx}::{rid}-{seq}"
            r.ev(w, "info", "orchestrtor", "ORC_ITEM_DISPATCHED", item=item, package=pkg, station=st, iteration=it)
            r.ev(w + 0.3, "info", "distribute", "DST_TASK_RECEIVED", task=item, task_type="regular", task_level="normal", station=st,
                 assign=robot if seq > 1 else None, weight=1.0)
            r.ev(w + 1.3, "info", "distribute", "DST_GROUPED", charge=0, regular=1, park=0)
            start, rec = leg_start(r, w + 1.8 + r.rng.random() * 0.5, robot, item, pkg, st, here, "reserved" if seq > 1 else "auto", since)
            if seq == 1:
                r.ev(rec["confirmed"] + 0.002, "info", "distribute", "DST_ROBOT_RESERVED", robot=robot, package=pkg, task=item)
            leg = travel(here, st)
            if die_at is not None and die_at < start + leg:
                return {"legs": legs + [rec], "end": None, "died": (max(die_at, start + 15.0), rec)}
            done = fin_at_arrival(r, start + leg, robot, rec, index=f"{idx + 1}/{len(stations)}", last=False)
            legs.append(rec)
            here, since, w = st, start + leg, done + 0.5
    r.ev(w - 0.09, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=rounds)
    r.ev(w - 0.08, "info", "orchestrtor", "ORC_RELEASE_SENT", package=pkg, item="", reason="completed")
    r.ev(w - 0.06, "info", "distribute", "DST_RELEASE_RECEIVED", package=pkg, item="", reason="completed")
    r.ev(w - 0.05, "info", "distribute", "DST_RESERVATION_RELEASED", robot=robot, package=pkg, reason="completed")
    return {"legs": legs, "end": w - 0.05, "died": None}


def idle_return(r, t, robot, here, since, spot, idle_sec, travel):
    """閒置回待命區（班 I 的場域開著）：在工作站閒置滿待命容忍時間（idle_return_sec 60 秒）的車，RM 請它回待命區、挑最近的空待命位（RSM_IDLE_RETURN
    reason=idle、blocked 是空的，resource_ledger.py:1448-1503；停在這台能去的待命位上的不請，:1505-1531），orchestrtor 開一個「AUTO-IDLE-車-run_id-序號」的
    工作包（ORC_IDLE_RETURN，task_type park、指定那台、不是平台的，orchestrator.py:1030-1063；權重 0 → DST_TASK_RECEIVED weight=0，resource_allocator.py:
    508-530），distribute 照指定派（mode=manual），之後跟一般的一站一樣（overview.md 事件目錄後面的「回待命區」那一串）。since 是到 here 的時間。
    回傳 (出發, 到站, 做完, 工作的紀錄)。"""
    orc, n = orc_seq(r)
    pkg = f"AUTO-IDLE-{robot}-{orc}-{n}"
    item = f"{pkg}::0::0::{orc}-{n}"
    r.ev(t, "info", "resource_monitor", "RSM_IDLE_RETURN", robot=robot, resource=spot, at=here, reason="idle", blocked=[], idle_sec=round(idle_sec),
         distance_m=round(r.rng.uniform(6, 18), 1))
    r.ev(t + 0.4, "info", "orchestrtor", "ORC_IDLE_RETURN", package=pkg, robot=robot, station=spot, reason="idle")
    r.ev(t + 0.45, "info", "orchestrtor", "ORC_ITEM_DISPATCHED", item=item, package=pkg, station=spot, iteration=0)
    r.ev(t + 0.75, "info", "distribute", "DST_TASK_RECEIVED", task=item, task_type="park", task_level="normal", station=spot, assign=robot, weight=0)
    r.ev(t + 1.75, "info", "distribute", "DST_GROUPED", charge=0, regular=0, park=1)
    start, rec = leg_start(r, t + 2.2, robot, item, pkg, spot, here, "manual", since, kind="park")
    done = fin_at_arrival(r, start + travel, robot, rec)
    return start, start + travel, done, rec


class IdleFloor(Floor):
    """閒置回待命區開著的場域（班 I）：沒出事的車在工作站閒置滿待命容忍時間（60 秒）時，RM 請它回待命區（idle_return，挑最近的空待命位）；其他照 Floor。"""

    def park(self, t, rb=None):
        """空著的待命位：先找接下來 10 分鐘都沒被佔的（同 Floor），沒有就找 5 分鐘、2 分鐘的（停著的車在那一站快被佔用時 run 會先開走）。"""
        for ahead in (600, 300, 120):
            free = [p for p in inc.PARK if not self._busy(p, t, t + ahead, rb)]
            if free:
                return free[0]
        raise RuntimeError(f"IdleFloor：{t:.0f} 秒沒有空著的待命位")

    def idle_from(self, rb):
        """這台從什麼時候開始在現在這一站閒著（這一站最後一筆做完的時間；沒有時是到這一站的時間）。"""
        here, since = self.at[rb]
        done = [rec["done"] for rec in self.r.work.get(rb, []) if rec["station"] == here and since <= rec["done"] < 1e9]
        return max(done) if done else since

    def run(self, until):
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
            idle = self.idle_from(rb)
            if here not in inc.PARK and t + 30.0 >= idle + 60.0:
                at = max(t, idle + 60.0)
                if at >= min(until, self.hold[rb]):
                    self.free[rb] = at
                    continue
                spot = self.park(at, rb)
                start, arrived, done, _ = idle_return(self.r, at, rb, here, self.at[rb][1], spot, at - idle, self.r.rng.uniform(20, 32))
                self.r.occ.append((here, self.at[rb][1], start))
                self.at[rb], self.free[rb] = (spot, arrived), done + self.r.rng.uniform(8, 35)
                continue
            self.free[rb] = t + 30.0


def grant_rows(r, keys):
    """站點那一列照真的系統寫（resource_ledger.py:972-977）：users 是手上工作的目標站是這一站的車，granted 是拿到這一站使用權的工作項（不是車）；
    推的那一刻（觸發後 AFTER_SEC 秒）那一件自己沒指定的補進它的 over。"""
    for k in keys:
        at = (k["expect"][2] + k["expect"][3]) / 2 + triggers.AFTER_SEC
        cur = [(rb, rec) for rb, recs in r.work.items() for rec in recs if rec["assigned"] <= at < rec["done"]]
        stations = k["over"].setdefault("stations", {})
        for st in inc.TYPES:
            mine = stations.setdefault(st, {})
            mine.setdefault("users", sorted(rb for rb, rec in cur if rec["station"] == st))
            mine.setdefault("granted", sorted(rec["item"] for _, rec in cur if rec["station"] == st))


def at_node(robot, node, basis, since, confirmed=True):
    """快照的一筆佔用：停在一點。"""
    return {"robot_id": robot, "kind": "node", "resource_id": node, "edge_ids": [], "basis": basis, "confirmed": confirmed, "since": since}


def battery_out(r, iid, robot, pkg, crit_at, pct, died, rec, edge):
    """保留給循環工作包的車一路做到電量用完（已知：手冊〈離線〉③.reason=critical）：robot 保留給平台的循環工作包 pkg（platform_loop），crit_at 時電量掉到
    最低電量門檻（critical_pct 15%）以下——自動充電開著時 distribute 記 DST_BATTERY_HOLD reason=critical（resource_allocator.py:433-455），可是保留給這個
    工作包的站照樣派給它（Q84 甲，:733-737）；自動充電不叫保留中的車（resource_ledger.py:1612-1621），「兩輪之間插充電」（cycle_charge）關著，沒有人叫它
    去充電。died 時電量用完、不再發 robot_state（車的 log 就斷在那裡），registry 3 秒後判離線（REG_ROBOT_OFFLINE，由 finish 照 r.status 記）、RM 判停滯
    reason=offline；60 秒後 distribute 把它除名、放掉手上那一筆（DST_ROBOT_EVICTED、DST_ROBOT_RELEASED reason=evicted，resource_allocator.py:217-233），
    RM 收回那一站的使用權（RSM_GRANT_DROPPED reason=withdrawn）。rec 是它斷電時拿著的那一站，edge 是它停的路段。回傳答案。"""
    r.ev(crit_at, "info", "distribute", "DST_BATTERY_HOLD", robot=robot, reason="critical", battery_pct=pct)
    off = died + 3.2
    r.status(off, robot, "RUNNING", "OFFLINE")
    r.ev(off + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=edge, reason="offline")
    gone = off + 60.0
    r.ev(gone, "warn", "distribute", "DST_ROBOT_EVICTED", robot=robot, after_sec=60)
    r.ev(gone + 0.01, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=rec["item"], reason="evicted")
    r.ev(gone + 0.5, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot=robot, resource=rec["station"], item=rec["item"], reason="withdrawn")
    rec["done"] = gone + 0.01
    over = {"robots": {robot: {"online": False, "activity": "stalled", "stall_reason": "offline", "blocked": True, "item_id": rec["item"],
                               "package_id": pkg, "target_station": rec["station"], "item_confirmed": True, "item_stage": "confirmed",
                               "reserved_for": pkg}},
            "occupancies": {robot: [{"robot_id": robot, "kind": "edge", "resource_id": edge, "edge_ids": [edge], "basis": "offline", "confirmed": False,
                                     "since": r.wall(off).timestamp()}]}}
    return key(
        iid, False, [robot], pkg, f"{robot} 離線了，為什麼？要怎麼處理？",
        f"{robot} 電量用完斷電：它一直保留給平台的循環工作包 {pkg}（DST_ROBOT_RESERVED robot={robot} package={pkg}），{hm(r, crit_at)} 電量掉到 {pct}%、"
        f"低於最低電量門檻 15%（DST_BATTERY_HOLD robot={robot} reason=critical battery_pct={pct}）——可是保留給工作包的車，distribute 照樣把這個工作包的"
        f"下一站派給它（DST_TASK_ASSIGNED mode=reserved），自動充電也不管保留中的車，「兩輪之間插充電」又關著（/api/auto_dispatch：cycle_charge false），"
        f"沒有人叫它去充電，一路做到 {hm(r, died)} 電量用完、不再發 robot_state（車的 log 就斷在那裡），registry 判離線（REG_ROBOT_OFFLINE prev=RUNNING）",
        [f"DST_BATTERY_HOLD robot={robot} reason=critical battery_pct={pct}", f"DST_ROBOT_RESERVED robot={robot} package={pkg}",
         f"DST_TASK_ASSIGNED … robot={robot} mode=reserved（低於門檻之後照樣派）", f"沒有 RSM_AUTO_CHARGE robot={robot}",
         "/api/auto_dispatch：auto_charge true、cycle_charge false", f"REG_ROBOT_OFFLINE robot={robot} prev=RUNNING"],
        f"到現場把 {robot} 推去充電或換電池；之後保留給循環工作包的車要靠「兩輪之間插充電」去充：在自動調度分頁打開 cycle_charge（要 admin），"
        f"或把 {pkg} 的輪數分小一點",
        [["電量", "沒電", "低電量", "critical", "最低電量"]], [["充電", "換電池", "cycle_charge", "兩輪之間"]],
        [{"file": "*", "all": ["DST_BATTERY_HOLD", f"robot={robot}", "reason=critical"]}],
        ("REG_ROBOT_OFFLINE", f"robot={robot}", off - 1, off + 1), over, kind="已知")


def undock_down(r, iid, robot, dock, died, t, pkg, station, cancel_after):
    """車在充電樁上、離樁的程式結束了（手冊會說錯的那一種）：robot 開班前就對樁停在 dock（對樁成功時 TaskAgent 記下對樁紀錄，task_agent.py:1268；開了
    dock_on_arrival 才對樁，:115、:1130-1133），died 時車上的 LocalDock（LocalDockNode，離樁的 /undock_robot 由它提供）結束。t 時網頁送出往 station 的 pkg，
    distribute 派給 robot、授權：TaskAgent 受理前先看離樁的 action 有沒有就緒——停在樁上、/undock_robot 沒就緒就不受理、不回 yes，只寫一行警告
    （每 5 秒最多一行，:718-773、:1140-1146；ResourceAllocator 照它的機制重送）；distribute 每 10 秒授權逾時、冷卻 10 秒後又派回它（mode=keep）。
    TaskAgent 本身有在跑（跟 TaskAgent 當掉不同，原因寫在它拒絕的那一行）。第 cancel_after 次逾時之後的冷卻裡，現場在網頁的逾時待派把這一筆刪掉
    （WEB_OVERPENDING_CANCEL → DST_TASK_CANCELLED，占著的車放開 reason=cancelled；task_fastapi_to_distribute.py:312-317、resource_allocator.py:389-407）。
    這一班沒有修好 LocalDock，robot 一直停在樁上（離樁會讓 adapter 記 no_plan，見上面）。回傳答案。"""
    say(r, robot, died, [(0.0, "error", "launch", "process has died [pid 2871, exit code -9, cmd '/home/robot/amr_ws/install/amr_base_sw/lib/amr_base_sw/"
                                                   f"LocalDockNode --ros-args -r __ns:=/{robot}'].")])
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    refuse = f"⛔ [allocator] 車停在 {dock} 的樁上，/undock_robot 沒就緒，不受理 task_id={item}"
    w, mode, timeouts = t + 2.3, "auto", []
    while True:
        r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode=mode)
        r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
        w += 1.0
        r.ev(w, "info", "distribute", "DST_AUTH_START", task=item, robot=robot, station=station)
        say(r, robot, w, [(0.01, "warn", "task_agent", refuse), (5.01, "warn", "task_agent", refuse)])
        w += 10.0
        r.ev(w, "warn", "distribute", "DST_AUTH_TIMEOUT", task=item, robot=robot, timeout_sec=10)
        timeouts.append(w)
        r.ev(w + 0.01, "info", "resource_monitor", "RSM_GRANT_DROPPED", robot=robot, resource=station, item=item, reason="expired")
        w += 0.5
        r.ev(w, "warn", "distribute", "DST_OVERPENDING", reason="auth_timeout", tasks=[item], cooldown_sec=10)
        if len(timeouts) == cancel_after:
            c = w + r.rng.uniform(3, 7)
            r.ev(c, "info", "fastapi_resource_bridge", "WEB_OVERPENDING_CANCEL", task=item, actor="op01", role="operator")
            r.ev(c + 0.05, "info", "distribute", "DST_TASK_CANCELLED", task=item)
            r.ev(c + 0.06, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="cancelled")
            break
        w += 10.0
        r.ev(w, "info", "distribute", "DST_RECOVERED", tasks=[item])
        w += 1.0
        mode = "keep"
    over = {"robots": {robot: {"item_id": item, "package_id": pkg, "target_station": station, "item_stage": "", "activity": "idle"}},
            "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": robot, "held": True, "confirmed": False,
                       "stage": "", "requested_at": r.wall(t + 2.3).timestamp(), "priority": 0}]}
    return key(
        iid, False, [robot], pkg, f"{pkg} 送出到現在都沒有開始，幫我從紀錄查原因，並給處理建議。",
        f"{robot} 停在 {dock} 的充電樁上（之前對過樁、有對樁紀錄），車上的 LocalDock（負責離樁的 LocalDockNode）{hm(r, died)} 結束了（robot_{robot}.log："
        f"process has died … LocalDockNode）；TaskAgent 受理派工之前會先看離樁的 /undock_robot 有沒有就緒，沒就緒就不受理、不回 yes（robot_{robot}.log："
        f"⛔ [allocator] 車停在 {dock} 的樁上，/undock_robot 沒就緒，不受理），distribute 每 10 秒授權逾時、冷卻 10 秒後又派回 {robot}（mode=keep），"
        f"{pkg} 一直卡在授權。TaskAgent 本身有在跑（它寫了不受理的原因），不是 TaskAgent 沒在跑",
        [f"robot_{robot}.log：⛔ [allocator] 車停在 {dock} 的樁上，/undock_robot 沒就緒，不受理 task_id={item}",
         f"robot_{robot}.log：process has died … LocalDockNode", f"DST_AUTH_TIMEOUT … robot={robot} timeout_sec=10", f"DST_TASK_ASSIGNED … robot={robot} mode=keep",
         f"沒有 DST_HANDSHAKE robot={robot}"],
        f"在 {robot} 上重新啟動 LocalDock（LocalDockNode，查它為什麼結束），/undock_robot 就緒之後 TaskAgent 就會受理；急的話把 {pkg} 從逾時待派刪掉、改派給別台",
        [["LocalDock", "LocalDockNode", "undock", "離樁"], ["沒就緒", "結束", "died", "沒在跑", "當掉", "停了", "掛掉"]], [["重新啟動", "重啟", "restart"]],
        [{"file": f"robot_{robot}.log", "all": ["/undock_robot 沒就緒"]}, {"file": f"robot_{robot}.log", "all": ["LocalDockNode", "died"]}],
        ("DST_AUTH_TIMEOUT", item, timeouts[1] - 1, timeouts[1] + 1), over, kind="手冊說錯")


def queue_behind(r, iid, robot, here, since, pkg, stations, holder, leg, travel):
    """排在使用權後面（有路：關係）：holder 的那一站（leg，platform_loop 的紀錄）申請在先，RM 已經把 stations[0] 的使用權給它、它還在路上；robot 的 pkg
    第一站也是那一站，晚一步申請：RM 不核准、排在後面（RSM_STATION_QUEUED robots=holder：擋著的車，資源監控照申請的先後給使用權），distribute 綁著等
    （DST_STATION_WAIT blockers=holder，resource_allocator.py:1011-1023），綁滿 station_bind_sec（60 秒）放掉（DST_ROBOT_RELEASED reason=station_wait，:1041-1047）
    再指派；holder 到站做完、往下一站出發，那一站空出來才核准 robot。站其實是空的：正常的排隊。回傳 (做完的時間, 停在哪, 答案)。"""
    st = stations[0]
    t = leg["assigned"] + 5.0
    run = f"{r.rng.getrandbits(32):08x}"
    item = r.item_id(pkg, 0, 1, run)
    inc.send(r, t, pkg, list(stations))
    inc.receive(r, t + 0.5, item, pkg, st)
    w = t + 2.3
    r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_QUEUED", robot=robot, resource=st, robots=[holder], item=item, position=1)
    r.ev(w + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item, robot=robot, station=st, position=1, blockers=[holder])
    released = w + 60.5
    r.ev(released, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="station_wait")
    w2 = released + r.rng.uniform(3, 6)
    r.ev(w2, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    r.ev(w2 + 0.5, "info", "distribute", "DST_STATION_WAIT", task=item, robot=robot, station=st, position=1, blockers=[holder])
    left = min(c[0] for c in r.changes if c[1] == holder and c[3] == "RUNNING" and c[0] > leg["arrived"])      # holder 往下一站出發
    if left - w2 > 55.0:
        raise RuntimeError("queue_behind：第二次等站點會被放掉")
    granted = left + 0.45
    r.ev(granted, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=st, item=item, waited_sec=round(granted - w - 0.05, 1), reason="free")
    inc.handshake(r, granted + 1.0, item, robot, st)
    start = granted + 2.0
    r.status(start, robot, "STANDBY", "RUNNING")
    if here in inc.TYPES:
        r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=round(start - since, 1))
    rec = {"item": item, "package": pkg, "station": st, "assigned": w2, "confirmed": granted + 1.5, "running": start, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    r.line(start + 0.2, "info", "task_agent", f"收到任務（task_id={item}），前往 {st}", robot=robot)
    arrived = start + travel
    r.ev(arrived, "info", "resource_monitor", "RSM_STATION_ARRIVED", robot=robot, resource=st, item=item)
    r.status(arrived + 0.5, robot, "RUNNING", "STANDBY")
    rec["arrived"] = arrived
    d = arrived + r.rng.uniform(10, 14)
    r.ev(d, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
    r.ev(d + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
    r.ev(d + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
    r.ev(d + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=pkg, station=st, index=f"1/{len(stations)}")
    rec["done"] = d
    item2 = r.item_id(pkg, 1, 2, run)                    # 下一站：照常
    inc.receive(r, d + 0.6, item2, pkg, stations[1])
    r.ev(d + 2.6, "info", "distribute", "DST_TASK_ASSIGNED", task=item2, robot=robot, mode="auto")
    r.ev(d + 2.65, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=stations[1], item=item2, waited_sec=0.0, reason="free")
    inc.handshake(r, d + 3.6, item2, robot, stations[1])
    start2 = d + 4.6
    r.status(start2, robot, "STANDBY", "RUNNING")
    r.ev(start2 + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=st, seconds=round(start2 - arrived, 1))
    rec2 = {"item": item2, "package": pkg, "station": stations[1], "assigned": d + 2.6, "confirmed": d + 4.1, "running": start2, "done": 1e9}
    r.work[robot].append(rec2)
    r.line(start2 + 0.2, "info", "task_agent", f"收到任務（task_id={item2}），前往 {stations[1]}", robot=robot)
    end = arrive_done(r, start2 + r.rng.uniform(25, 32), robot, rec2, work=12.0)
    r.ev(end - 0.19, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=1)
    over = {"robots": {robot: {"item_id": item, "package_id": pkg, "target_station": st, "item_stage": "waiting", "waiting": True, "activity": "idle"}},
            "items": [{"item_id": item, "package_id": pkg, "station": st, "robot_id": robot, "held": True, "confirmed": False, "stage": "waiting",
                       "requested_at": r.wall(w + 0.05).timestamp(), "priority": 0}],
            "stations": {st: {"occupants": [], "users": sorted([holder, robot]), "granted": [leg["item"]], "queue": [item]}}}
    return end, stations[1], key(
        iid, False, [robot, holder], pkg, f"{robot} 要去 {st}，一直在站外等、被放掉，為什麼？要怎麼處理？",
        f"{st} 站其實是空的，可是使用權已經照申請的先後給了 {holder}：{holder} 在做平台的循環工作包 {leg['package']}，{hm(r, leg['assigned'])} 拿到 {st} 的使用權"
        f"（RSM_STATION_GRANTED robot={holder} resource={st}）、正從上一站開過去（要開約 {round(leg['arrived'] - leg['running'])} 秒）；{robot} 晚一步申請，"
        f"排在後面（RSM_STATION_QUEUED robot={robot} "
        f"resource={st} robots={holder}），在站外等（DST_STATION_WAIT blockers={holder}），綁滿 60 秒被放掉（DST_ROBOT_RELEASED reason=station_wait）——"
        f"是正常的排隊，{holder} 到站做完、離開 {st} 就輪到 {robot}",
        [f"RSM_STATION_GRANTED robot={holder} resource={st}（{robot} 申請之前）", f"RSM_STATION_QUEUED robot={robot} resource={st} robots={holder}",
         f"DST_STATION_WAIT … robot={robot} station={st} blockers={holder}",
         f"/api/resources：{st} 站 occupants 空的、granted 是 {holder} 的工作項、queue 是 {robot} 的；{holder} target_station {st}、在路上"],
        f"不用處理：{holder} 到 {st} 做完、離開之後 {robot} 就會拿到 {st}；急的話把 {pkg} 改到別站",
        [[holder], ["使用權", "核准", "granted", "先給", "在路上", "先申請", "排在後面", "排隊"]], [["不用處理", "等", "輪到", "別站", "改派"]],
        [{"file": "*", "all": ["RSM_STATION_QUEUED", f"robot={robot}", f"robots={holder}"]}],
        ("DST_ROBOT_RELEASED", robot, released - 1, released + 1), over, kind="有路")


ROBOT_BOOT = ((0.0, "info", "launch", "All log files can be found below /home/robot/.ros/log/{stamp}-{robot}"),
              (2.1, "info", "RobotStateBroadcaster", "🚀 [RobotStateBroadcaster] 啟動，robot_id={robot}，發布頻率=10.0 Hz，arrived_threshold=0.6 m"),
              (2.4, "info", "RobotStateBroadcaster", "🔋 收到第一則電池資訊：電量 {pct}%，充電中 False"),
              (3.0, "info", "task_agent", "🧠 [TaskAgent:{robot}] 已啟動，狀態: IDLE"))     # RobotStateBroadcaster.py:277-280、:337-351；task_agent.py:375


def radius_unlocated(r, iid, robot, at, dist, boot, pct, save_at, revert_at):
    """「在點上的半徑」被改小、開機之後沒有到站回報的車認不出來（有路：最近改了什麼）：robot 開班前在 at 旁邊開機（ROBOT_BOOT），之後沒有任務，停在離 at
    dist m 的地方——開機之後沒有到站回報（is_arrived），資源監控只能照它離最近的點多近認（resource_ledger.py:772-791）。save_at 時有人在系統參數頁存檔，
    resource_monitor.near_radius_m 從 0.35 變成 0.05（save_tuning；網頁只檢查是不是數字），RM 每 0.5 秒換一份參數（resource_monitor_node.py:248-255；檔案
    每 5 秒看一次有沒有改，config_loader.py:33），之後它離每一點都超過半徑、沒有回報到站與路段 → 定位不到（RSM_UNLOCATED，:837-853）；有到站回報的車照樣
    認得（回報的點在 report_max_m 1 m 內就信，:793-803）。revert_at 時有人改回 0.35，下一次就認得（RSM_LOCATED reason=located）。回傳 (定位不到的那一段, 答案)。"""
    say(r, robot, boot, [(dt, level, logger, text.format(stamp=r.wall(boot).strftime("%Y-%m-%d-%H-%M-%S"), robot=robot, pct=pct))
                         for dt, level, logger, text in ROBOT_BOOT])
    save_tuning(r, save_at, {"resource_monitor.near_radius_m": 0.05})
    unloc = save_at + r.rng.uniform(3.6, 5.4)
    r.ev(unloc, "warn", "resource_monitor", "RSM_UNLOCATED", robot=robot, nearest=at, distance_m=dist)
    save_tuning(r, revert_at, {"resource_monitor.near_radius_m": 0.35})
    located = revert_at + r.rng.uniform(3.6, 5.4)
    r.ev(located, "info", "resource_monitor", "RSM_LOCATED", robot=robot, resource=at, reason="located")
    over = {"robots": {robot: {"activity": "idle"}},
            "occupancies": {robot: [at_node(robot, at, "estimated", r.wall(unloc).timestamp(), confirmed=False)]}}
    return (unloc, located), key(
        iid, False, [robot], "", f"{robot} 定位不到，為什麼？要怎麼處理？",
        f"{hm(r, save_at)} 有人在系統參數頁存檔，「在點上的半徑」（resource_monitor.near_radius_m）從 0.35 變成 0.05（WEB_TUNING_UPDATED 整頁存檔，那一行裡 "
        f"resource_monitor.near_radius_m:0.05；網頁只檢查是不是數字）；{robot} 停在 {at}（離那一點 {dist} m），它是開機之後就停在那裡、沒有跑過任務，沒有到站回報，"
        f"資源監控只能照它離最近的點多近認——半徑改成 0.05 m 之後就認不出它在哪（RSM_UNLOCATED robot={robot} nearest={at} distance_m={dist}）；有到站回報的車"
        f"照樣認得，所以只有 {robot}",
        ["WEB_TUNING_UPDATED changes=…resource_monitor.near_radius_m:0.05…", f"RSM_UNLOCATED robot={robot} nearest={at} distance_m={dist}",
         f"robot_{robot}.log：開機之後沒有任務（沒有到站的紀錄）", "/api/tuning：resource_monitor.near_radius_m 0.05"],
        "在系統參數頁把 resource_monitor.near_radius_m 改回 0.35（車身半徑；RM 幾秒內就照新的值認）；之後改系統參數先確認單位與範圍",
        [["near_radius", "在點上的半徑", "半徑", "0.05"], ["改成", "改為", "變成", "改小", "WEB_TUNING_UPDATED", "系統參數", "太小"]],
        [["0.35", "改回", "調回", "恢復"]],
        [{"file": "*", "all": ["WEB_TUNING_UPDATED", "resource_monitor.near_radius_m:0.05"]}],
        ("RSM_UNLOCATED", f"robot={robot}", unloc - 1, unloc + 1), over, kind="有路")


NEVER = {"seen": False, "online": False, "state": "", "activity": ""}      # 從沒上線的車在快照裡（RM 沒收過它的狀態）


def never_online(r, iid, robot, t, pkg, station):
    """指定的車從沒上線（地圖外）：robot 昨晚收班後沒開機，這一班 registry 沒收過它的狀態（finish 的 unseen；快照 seen=false），也沒有它自己的 log。t 時有人
    在網頁把 pkg 指定給它：distribute 照指定等（DST_ASSIGN_BLOCKED reason=offline，只記一次，resource_allocator.py:768-773），等太久進冷卻（DST_OVERPENDING
    wait_timeout）；它不在狀態表、心跳是無限久，算已除名（:203-215），冷卻完停在逾時待派（DST_TASK_HELD，:654-665）。為什麼沒開機紀錄裡看不到。回傳答案。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station], robot)
    inc.receive(r, t + 0.5, item, pkg, station, robot)
    blocked = t + 2.3
    r.ev(blocked, "warn", "distribute", "DST_ASSIGN_BLOCKED", task=item, robot=robot, reason="offline")
    ovp = t + 10.8 + 0.5 * r.rng.randrange(1, 3)
    r.ev(ovp, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
    r.ev(ovp + 10.0 + 0.5 * r.rng.randrange(1, 3), "warn", "distribute", "DST_TASK_HELD", task=item, robot=robot)
    over = {"robots": {robot: dict(NEVER)}, "occupancies": {robot: []},
            "items": [{"item_id": item, "package_id": pkg, "station": station, "robot_id": "", "held": False, "confirmed": False, "stage": "",
                       "requested_at": 0.0, "priority": 0}]}
    return key(
        iid, False, [robot], pkg, f"{pkg} 指定給 {robot}，送出之後一直沒有動，為什麼？要怎麼處理？",
        f"{robot} 這一班從沒上線：沒有任何 {robot} 的狀態事件（registry 沒收過它的 robot_state，資源監控的快照 seen=false），也沒有 {robot} 自己的 log；"
        f"{hm(r, t)} 有人用網頁把 {pkg} 指定給 {robot}（WEB_PACKAGE_SENT … assign={robot}），distribute 照指定等它（DST_ASSIGN_BLOCKED reason=offline），等太久"
        f"進冷卻，因為它不在狀態表裡（當成已除名）就停在逾時待派（DST_TASK_HELD）。為什麼沒上線，紀錄裡看不到——實際上是 {robot} 昨晚收班後沒開機",
        [f"WEB_PACKAGE_SENT package={pkg} … assign={robot}", f"沒有任何 {robot} 的 REG_ROBOT_STATUS、REG_ROBOT_OFFLINE（從沒上線）",
         f"/api/resources：{robot} seen=false、online=false", f"沒有 robot_{robot}.log", f"DST_TASK_HELD … robot={robot}"],
        f"請現場確認 {robot} 有沒有開機（電源、車上的程式）；開機上線之後 {pkg} 會自己派給它；急的話在網頁把 {pkg} 刪掉、改派別台",
        [["從沒上線", "沒上線", "沒開機", "沒有開機", "沒有上線", "seen=false", "看不出", "查不到", "沒有紀錄"]], [["現場", "確認", "開機", "改派"]],
        [{"file": "*", "all": ["WEB_PACKAGE_SENT", pkg, f"assign={robot}"]}],
        ("DST_ASSIGN_BLOCKED", item, blocked - 1, blocked + 1), over, kind="地圖外")


def reserved_assign(r, t, robot, holder_pkg, pkg, station):
    """差一點的：有人在網頁把 pkg 指定給保留中的 robot——distribute 記 DST_ASSIGN_BLOCKED reason=reserved（INFO，觸發表沒有；resource_allocator.py:733-742），
    等太久進冷卻；現場在網頁的逾時待派刪掉（:389-407；沒有車拿著它，不記放開）。回傳差一點的紀錄。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station], robot)
    inc.receive(r, t + 0.5, item, pkg, station, robot)
    r.ev(t + 2.3, "info", "distribute", "DST_ASSIGN_BLOCKED", task=item, robot=robot, reason="reserved")
    ovp = t + 10.8 + 0.5 * r.rng.randrange(1, 3)
    r.ev(ovp, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
    c = ovp + r.rng.uniform(3, 7)
    r.ev(c, "info", "fastapi_resource_bridge", "WEB_OVERPENDING_CANCEL", task=item, actor="op01", role="operator")
    r.ev(c + 0.05, "info", "distribute", "DST_TASK_CANCELLED", task=item)
    return {"what": f"有人在網頁把 {pkg} 指定給保留給 {holder_pkg} 的 {robot}，distribute 記 DST_ASSIGN_BLOCKED reason=reserved（觸發表沒有，不推），"
                    "進逾時待派之後現場刪掉", "at": r.wall(t + 2.3).isoformat()}


def platform_wait(r, t, cands, pkg, station, free_at):
    """平台送來、帶候選名單的工作包，候選的車都不能接（同 _platform_blocked：DST_ASSIGN_BLOCKED reason=no_candidate 只記一次，resource_allocator.py:
    808-817；等太久進冷卻、冷卻完回到佇列，:630-690），一直到 free_at 有車可以接：那時在佇列裡就下一輪配，在冷卻就等冷卻完。
    回傳 (工作項, 收下的時間, 擋下的時間, 可以配的時間)。"""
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
        if w >= free_at:
            return item, created, blocked, free_at + 0.5
        r.ev(w, "warn", "distribute", "DST_OVERPENDING", reason="wait_timeout", tasks=[item], cooldown_sec=10)
        w += 10.0 + 0.5 * r.rng.randrange(1, 3)
        r.ev(w, "info", "distribute", "DST_RECOVERED", tasks=[item])
        if w >= free_at:
            return item, created, blocked, w + 0.5


def parked_on_lane(r, iid, parker, here_p, since_p, idle_from, spot, mover, here_m, t_m, pkg_m, station, lane, release, pkg_next, park):
    """閒置回待命區把車送去停在單線上（已知：手冊〈沒有前進〉①.kind=static）：parker 在 here_p 做完、閒置滿 60 秒，RM 請它回待命區、挑最近的空待命位 spot
    （idle_return）——spot 剛好在往 station 的單線上；mover 往 station 要經過 spot，排程照規則讓停著的車（static：不比優先級，有計畫的那一台讓；
    scheduler.md SCH-F15-B09），每一次重排都再延，限速 0%，30 秒沒前進判停滯（RSM_STALLED reason=no_progress）。RM 不會再請 parker 走（停在它能去的待命位上，
    resource_ledger.py:1505-1531）；release 時現場的人把 parker 派去別的待命位 park，mover 放行。回傳 (mover 做完, parker 最後那一趟的紀錄, 答案, finish 的 blocked)。"""
    _, _, done_p, rec_p = idle_return(r, idle_from + 60.0, parker, here_p, since_p, spot, 60.0, r.rng.uniform(22, 30))
    item_m, start_m, rec_m = dispatch(r, max(t_m, done_p + 8.0), mover, pkg_m, station, here_m)
    held = start_m + 12.0
    r.ev(held + 0.1, "info", "adapter", "ADP_SPEED_CHANGED", robot=mover, pct=0.0, prev=100.0, edge=lane, limit_mps=0.0, stop=False)
    stall = held + 30.4
    r.ev(stall, "warn", "resource_monitor", "RSM_STALLED", robot=mover, resource=lane, reason="no_progress")
    _, start_n, rec_n = dispatch(r, release, parker, pkg_next, park, spot, assign=parker)
    go = start_n + 1.5
    r.ev(go, "info", "adapter", "ADP_SPEED_CHANGED", robot=mover, pct=100.0, prev=0.0, edge=lane, limit_mps=inc.MAX_MPS, stop=False)
    recovered(r, go + 0.4, mover, lane, "no_progress", stall)
    end_m = arrive_done(r, go + r.rng.uniform(20, 28), mover, rec_m)
    arrive_done(r, start_n + r.rng.uniform(25, 33), parker, rec_n, work=3.0)
    blocked = {mover: {"from": start_m, "stop": held, "until": start_n,
                       "conflict": {"resource": spot, "action": "L1", "delay_ms": 60000, "kind": "static", "other": parker}}}
    over = {"robots": {mover: {"item_id": item_m, "package_id": pkg_m, "target_station": station, "item_confirmed": True, "item_stage": "confirmed"},
                       parker: {"activity": "idle"}},
            "occupancies": {parker: [at_node(parker, spot, "arrived", r.wall(rec_p["arrived"]).timestamp())],
                            mover: [{"robot_id": mover, "kind": "edge", "resource_id": lane, "edge_ids": [lane], "basis": "on_edge", "confirmed": True,
                                     "since": r.wall(held).timestamp()}]}}
    return end_m, rec_n, key(
        iid, False, [mover, parker], pkg_m, f"{mover} 停在 {lane} 很久，{pkg_m} 一直沒完成，原因是什麼？要怎麼處理？",
        f"閒置回待命區開著：{parker} 在 {here_p} 做完、閒置滿 60 秒，RM 請它回待命區，挑了最近的待命位 {spot}（RSM_IDLE_RETURN robot={parker} resource={spot} "
        f"reason=idle、ORC_IDLE_RETURN），{parker} 就停在 {spot}；{spot} 剛好在往 {station} 的單線上，{mover} 往 {station} 要經過 {spot}，排程照規則讓停著的車"
        f"（SCH_CONFLICT robot={mover} resource={spot} kind=static other={parker}），{mover} 一直被延後、限速 0%，沒前進超過 30 秒判停滯（RSM_STALLED "
        f"reason=no_progress）；停在待命位上的車 RM 不會再請它走",
        [f"RSM_IDLE_RETURN robot={parker} resource={spot} at={here_p} reason=idle", f"ORC_IDLE_RETURN … robot={parker} station={spot}",
         f"SCH_CONFLICT robot={mover} resource={spot} … kind=static other={parker}", f"ADP_SPEED_CHANGED robot={mover} pct=0"],
        f"把 {parker} 從 {spot} 開走（派它去別的待命位或給它下一個工作包），{mover} 就能通過；長期把 {spot} 從待命位拿掉（或在名冊給車指定別的待命位），"
        f"不要讓閒置的車停在單線上",
        [[parker], ["待命", "停著", "閒置", "idle_return", "回待命區", "擋", "static"]], [["開走", "移開", "移走", "調走", "派", "待命位"]],
        [{"file": "*", "all": ["SCH_CONFLICT", f"robot={mover}", "kind=static", f"other={parker}"]},
         {"file": "*", "all": ["RSM_IDLE_RETURN", f"robot={parker}", f"resource={spot}"]}],
        ("RSM_STALLED", mover, stall - 1, stall + 1), over, kind="已知"), blocked


BACKUP_EXIT = (10, 14.250, 6.180)        # 14、12 站背後的路網節點（GP 的 /exit_node_result：節點與座標）


def backup_lines(item, station, here):
    """受理、confirm、出站要先倒車（目前的站 exit_strategy 是 backup：請 GP 找背後的節點、倒車過去，task_agent.py:654-702、:872-916）的車的 log。"""
    node, x, y = BACKUP_EXIT
    return [(0.001, "info", "task_agent", f"📦 [allocator] 受理派工: task_id={item}, type=regular, action=move, station={station}，回報 yes，"
                                          "等待 confirm 才啟動導航"),
            (0.501, "info", "task_agent", f"🤝 [allocator] confirm 通過: task_id={item}，握手旗標切回 no"),
            (0.502, "info", "task_agent", f"🚀 [allocator] 啟動導航: task_id={item}, station={station}"),
            (0.503, "info", "task_agent", f"🔍 站點 {here} 的 exit_strategy 是 backup，請 GP 找退出節點"),
            (0.62, "info", "task_agent", f"🔙 退出節點 {node} ({x:.3f}, {y:.3f})，倒車出站")]


def backup_fail(r, iid, t, robot, here, pkg, station):
    """出站倒車失敗（手冊會說錯的那一種：手冊〈拿著工作卻待命〉說成 confirm 沒送到）：robot 在 here（exit_strategy 是 backup 的站）做完，t 時網頁送出往
    station 的 pkg，派給它、confirm 照常送到（它回了 yes、confirm 之後握手旗標切回 no）；TaskAgent 出站先倒車到背後的節點（backup_lines），LocalDock 倒車時
    後面被推車擋住，動作失敗（⚠️ Action UNDOCKING 執行失敗、受阻：第一次失敗就結束重試，move_tasks.py:28-62、:152-205，DockDecision.py:118-126），TaskAgent
    中止這一趟、回到 IDLE（❌ 倒車出站失敗，任務中止，task_agent.py:941-954、:459-472）——還沒拿到路徑，RobotStateBroadcaster 一直報 standby
    （RobotStateBroadcaster.py:73-80），distribute 只在 running 變 fail 時放開（resource_allocator.py:284-300），所以它一直拿著這一筆：standby、拿著不是
    waiting 的工作項、不在目標滿 30 秒判停滯（RSM_STALLED reason=standby_with_item，resource_ledger.py:855-884）。這一班沒有處理到結束。回傳 (停滯的時間, 答案)。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
    auth = t + 3.0
    inc.handshake(r, auth, item, robot, station)
    fail = 0.62 + r.rng.uniform(6.5, 8.5)
    say(r, robot, auth, backup_lines(item, station, here) + [
        (fail, "warn", "LocalDock", "⚠️ Action UNDOCKING 執行失敗 (Status: 6)"), (fail + 0.001, "warn", "LocalDock", "⚠️ 受阻，清理 Costmap 後結束重試 (1/3)"),
        (fail + 0.02, "error", "task_agent", "❌ 倒車出站失敗，任務中止"), (fail + 0.021, "info", "task_agent", f"🧹 [allocator] task_id={item} 結束，清除交握狀態")])
    stalled = auth + 30.0 + r.rng.uniform(0.1, 0.45)
    r.ev(stalled, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=here, reason="standby_with_item")
    rec = {"item": item, "package": pkg, "station": station, "assigned": t + 2.0, "confirmed": auth + 0.5, "running": 1e9, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    node = BACKUP_EXIT[0]
    return stalled, key(
        iid, False, [robot], pkg, f"{pkg} 顯示派給 {robot} 了，可是 {robot} 一直沒出發，查一下原因與處理建議。",
        f"{robot} 收到了 confirm（DST_TASK_CONFIRMED、它回了 is_authored=no；robot_{robot}.log：🤝 [allocator] confirm 通過），可是 {here} 站出站要先倒車"
        f"（exit_strategy 是 backup，倒車到背後的節點 {node}），倒車時後面被推車擋住，LocalDock 的倒車失敗（⚠️ Action UNDOCKING 執行失敗、受阻），TaskAgent"
        f"中止這一趟（❌ 倒車出站失敗，任務中止）、回到 IDLE；車一直報 standby，調度端不知道它中止了，以為它拿著 {pkg} 在做，30 秒後判停滯（RSM_STALLED "
        f"reason=standby_with_item）。不是 confirm 沒送到",
        [f"robot_{robot}.log：🤝 [allocator] confirm 通過: task_id={item}", f"robot_{robot}.log：🔙 退出節點 {node} …，倒車出站",
         f"robot_{robot}.log：⚠️ Action UNDOCKING 執行失敗 (Status: 6)、受阻", f"robot_{robot}.log：❌ 倒車出站失敗，任務中止",
         f"DST_HANDSHAKE robot={robot} is_authored=no（收到 confirm）", f"RSM_STALLED robot={robot} resource={here} reason=standby_with_item"],
        f"到 {here} 站把 {robot} 後面擋住的推車移開；這一筆車上已經中止、調度端不會重送，要在網頁把 {pkg} 清掉重派",
        [["倒車"], ["失敗", "擋", "推車", "中止", "受阻"]], [["移開", "推車", "現場", "重派", "重送"]],
        [{"file": f"robot_{robot}.log", "all": ["倒車出站失敗"]}],
        ("RSM_STALLED", robot, stalled - 1, stalled + 1), kind="手冊說錯")


def backup_slow(r, t, robot, here, pkg, station, slow):
    """差一點的：出站倒車慢了一點（slow 秒，站外有人經過），隨即出發——拿著工作待命不到 30 秒，不判停滯。回傳 (做完的時間, 差一點的紀錄)。"""
    item = r.item_id(pkg, 0, 1, f"{r.rng.getrandbits(32):08x}")
    inc.send(r, t, pkg, [station])
    inc.receive(r, t + 0.5, item, pkg, station)
    r.ev(t + 2.0, "info", "distribute", "DST_TASK_ASSIGNED", task=item, robot=robot, mode="auto")
    r.ev(t + 2.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot=robot, resource=station, item=item, waited_sec=0.0, reason="free")
    auth = t + 3.0
    inc.handshake(r, auth, item, robot, station)
    node = BACKUP_EXIT[0]
    done = 0.62 + slow
    say(r, robot, auth, backup_lines(item, station, here) + [
        (done, "info", "LocalDock", "✅ 倒車撤離完成"), (done + 0.01, "info", "task_agent", f"✅ 倒車完成，從退出節點 {node} 算路"),
        (done + 0.02, "info", "task_agent", f"🗺️ 請求算路: {{'start': {node}, 'goal': {station}}}")])
    start = auth + done + 1.2
    r.status(start, robot, "STANDBY", "RUNNING")
    r.ev(start + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot=robot, resource=here, seconds=float(r.rng.randrange(40, 90)))
    rec = {"item": item, "package": pkg, "station": station, "assigned": t + 2.0, "confirmed": auth + 0.5, "running": start, "done": 1e9}
    r.work.setdefault(robot, []).append(rec)
    end = arrive_done(r, start + r.rng.uniform(25, 32), robot, rec)
    return end, {"what": f"{robot} 從 {here} 站倒車出站花了 {slow:.0f} 秒（站外有人經過），隨即出發（拿著工作待命不到 30 秒，不算停滯）",
                 "at": r.wall(auth).isoformat()}


def rsb_died(r, iid, robot, here, t, pkg, station, back):
    """車上發狀態的程式結束、車照常完成（有路：關係）：robot 往 station 的路上，車上的 RobotStateBroadcaster（發 /{robot}/robot_state 的程式）結束——registry
    3 秒後判離線（收不到 robot_state，fleet_registry.py 的逾時）、RM 判停滯 reason=offline；車本身沒事：導航照常（到站由 RE 的 /route_status 通知 TaskAgent，
    不經過 RobotStateBroadcaster），TaskAgent 到站回報完成（task_exec_fin，task_agent.py:1093-1115、:1156-1166），orchestrtor、distribute 照樣收（離線也收，
    resource_allocator.py:303-306）；60 秒後被除名（手上那一筆已經做完）。back 時有人重新啟動 RobotStateBroadcaster（啟動、第一則電池資訊），回到線上
    （standby，在 station 上照離點多近認得）。回傳 (回到線上的時間, 答案)。"""
    item, start, rec = dispatch(r, t, robot, pkg, station, here)
    died = start + r.rng.uniform(18, 22)
    say(r, robot, died, [(0.0, "error", "launch", "process has died [pid 3342, exit code -6, cmd '/home/robot/amr_ws/install/amr_base_sw/lib/amr_base_sw/"
                                                  f"RobotStateBroadcaster --ros-args -r __ns:=/{robot}'].")])
    off = died + 3.2
    edge = r.rng.choice(inc.EDGES)
    r.status(off, robot, "RUNNING", "OFFLINE")
    r.ev(off + 0.5, "warn", "resource_monitor", "RSM_STALLED", robot=robot, resource=edge, reason="offline")
    arrived = died + r.rng.uniform(11, 14)
    say(r, robot, arrived, [(-0.03, "info", "task_agent", f"✅ 任務完成，到達站點 {station}"),
                            (-0.02, "info", "task_agent", f"📮 已回報任務執行完成: task_id={item}"),
                            (-0.01, "info", "task_agent", f"🧹 [allocator] task_id={item} 結束，清除交握狀態")])
    d = arrived + 0.1
    r.ev(d, "info", "orchestrtor", "ORC_TASK_FIN_RECEIVED", task=item, robot=robot)
    r.ev(d + 0.01, "info", "distribute", "DST_TASK_FIN", robot=robot, task=item)
    r.ev(d + 0.02, "info", "distribute", "DST_ROBOT_RELEASED", robot=robot, task=item, reason="finished")
    r.ev(d + 0.4, "info", "orchestrtor", "ORC_ITEM_DONE", item=item, robot=robot, package=pkg, station=station, index="1/1")
    r.ev(d + 0.41, "info", "orchestrtor", "ORC_PACKAGE_DONE", package=pkg, iterations=1)
    rec["arrived"], rec["done"] = arrived, d
    r.ev(off + 60.0, "warn", "distribute", "DST_ROBOT_EVICTED", robot=robot, after_sec=60)
    say(r, robot, back, [(0.0, "info", "RobotStateBroadcaster", f"🚀 [RobotStateBroadcaster] 啟動，robot_id={robot}，發布頻率=10.0 Hz，arrived_threshold=0.6 m"),
                         (0.3, "info", "RobotStateBroadcaster", f"🔋 收到第一則電池資訊：電量 {r.rng.randrange(55, 75)}%，充電中 False")])
    up = back + 1.5
    r.status(up, robot, "OFFLINE", "STANDBY")
    recovered(r, up + 0.6, robot, edge, "offline", off + 0.5)
    over = {"robots": {robot: {"online": False, "activity": "stalled", "stall_reason": "offline", "blocked": True}},
            "occupancies": {robot: [{"robot_id": robot, "kind": "edge", "resource_id": edge, "edge_ids": [edge], "basis": "offline", "confirmed": False,
                                     "since": r.wall(off).timestamp()}]}}
    return up, key(
        iid, False, [robot], pkg, f"{robot} 離線了，為什麼？要怎麼處理？",
        f"{robot} 車上發狀態的 RobotStateBroadcaster 在 {hm(r, died)} 結束了（robot_{robot}.log：process has died … RobotStateBroadcaster），調度端收不到它的 "
        f"robot_state，3 秒後判離線（REG_ROBOT_OFFLINE）；車本身沒事——TaskAgent 照常開到 {station}、回報完成（robot_{robot}.log：✅ 任務完成，到達站點 {station}、"
        f"📮 已回報任務執行完成；離線之後還有 ORC_TASK_FIN_RECEIVED robot={robot}、DST_TASK_FIN）。不是斷電、不是網路",
        [f"robot_{robot}.log：process has died … RobotStateBroadcaster", f"REG_ROBOT_OFFLINE robot={robot} prev=RUNNING",
         f"robot_{robot}.log：✅ 任務完成，到達站點 {station}（離線之後）", f"ORC_TASK_FIN_RECEIVED task={item} robot={robot}（離線之後）"],
        f"在 {robot} 上重新啟動 RobotStateBroadcaster（查它為什麼結束），狀態一發出來就會回到線上",
        [["RobotStateBroadcaster", "robot_state_broadcaster", "發狀態", "狀態發布"], ["結束", "died", "當掉", "沒在跑", "停了", "掛掉"]],
        [["重新啟動", "重啟", "restart"]],
        [{"file": f"robot_{robot}.log", "all": ["RobotStateBroadcaster", "died"]}],
        ("REG_ROBOT_OFFLINE", f"robot={robot}", off - 1, off + 1), over, kind="有路")


def pushed_off(r, iid, robot, spot, arrived, t, near, far):
    """被人推離待命位（地圖外）：robot 停在待命位 spot 閒著（arrived 到站、之後沒有任務），t 時現場的人用手動解煞車把它推開讓堆高機過、沒推回去——推到離 spot
    超過回報可信的 report_max_m（1 m）時，RM 不相信它回報的到站，離每一點又都超過 near_radius_m，判定位不到（RSM_UNLOCATED，那一刻的距離 near；
    resource_ledger.py:772-803、:837-853），最後停在離 spot far m（快照的 nearest_m；在 estimate_max_m 3 m 內，推估佔用那一點，:930-944）。車沒有在跑、
    自己的 log 沒有任何紀錄；誰推的紀錄裡看不到。回傳答案。"""
    unloc = t + r.rng.uniform(1.0, 1.6)
    r.ev(unloc, "warn", "resource_monitor", "RSM_UNLOCATED", robot=robot, nearest=spot, distance_m=near)
    over = {"robots": {robot: {"activity": "idle", "nearest_m": far}},
            "occupancies": {robot: [at_node(robot, spot, "estimated", r.wall(unloc).timestamp(), confirmed=False)]}}
    return key(
        iid, False, [robot], "", f"{robot} 定位不到，為什麼？要怎麼處理？",
        f"{robot} 停在待命位 {spot} 閒著（{hm(r, arrived)} 到站之後沒有任務），{hm(r, t)} 被移開了：離 {spot} 超過回報可信的 1 m（report_max_m），RM 不相信它回報的"
        f"到站，離每一點又都超過 0.35 m，判定位不到（RSM_UNLOCATED robot={robot} nearest={spot}），最後離 {spot} 有 {far} m；車沒有在跑、自己的 log 沒有任何移動、"
        f"錯誤的紀錄，誰動了它紀錄裡看不到——實際上是現場的人用手動解煞車把它推開、讓堆高機過，沒推回去",
        [f"RSM_STATION_ARRIVED robot={robot} resource={spot}（之後沒有任務）", f"RSM_UNLOCATED robot={robot} nearest={spot} distance_m={near}",
         f"robot_{robot}.log：到站之後沒有任何紀錄", f"/api/resources：{robot} nearest_m {far}"],
        f"請現場確認 {robot} 為什麼離開 {spot}（有沒有人推過、撞過），把它推回 {spot} 或開回路網上的點",
        [["推", "移動", "被移", "撞", "搬", "手動", "看不出", "查不到", "沒有紀錄", "現場"]], [["現場", "確認", "推回", "開回"]],
        [{"file": "*", "all": ["RSM_STATION_ARRIVED", f"robot={robot}", f"resource={spot}"]}],
        ("RSM_UNLOCATED", f"robot={robot}", unloc - 1, unloc + 1), over, kind="地圖外")


def shift_h():
    """班 H（12-21 早上；再下一批沒看過的原因，都不調）：場域開了自動充電（auto_charge），「兩輪之間插充電」（cycle_charge）關著；車開了對樁（dock_on_arrival）。
    tb1 整班保留給平台的循環工作包 WP_H11（18、14 來回，一趟約 2 分鐘，12 輪）。H4 09:03 有人在系統參數頁存檔，「在點上的半徑」從 0.35 打成 0.05，開機之後沒跑過任務的 tb2
    定位不到（09:14 改回）；H2 tb4 停在 31 的樁上，車上的 LocalDock 09:01 結束，TaskAgent 不受理（手冊會說成 TaskAgent 沒在跑）；H3 tb5 要去 14，使用權已經給了
    在路上的 tb1，tb5 排在後面被放掉（正常排隊）；H5 有人把 WP_H51 指定給從沒上線的 tb3（昨晚收班後沒開機，地圖外）；H1 tb1 09:06 電量低於最低門檻、照樣被派，
    一路做到 09:35 電量用完離線（手冊查得到的那一種）。差一點的：有人把工作包指定給保留中的 tb1（reason=reserved，不推）；半徑改小之後有到站回報的車照樣認得。
    背景的工作包從 WP_H100 起編。"""
    r = inc.Run(datetime(2026, 12, 21, 9, 0, 0, tzinfo=inc.TZ), 3801)
    site(r, auto={"auto_charge": True})
    keys, near = [], []
    # tb1：平台的循環工作包 WP_H11（18、14 來回，一趟約 2 分鐘，12 輪）；09:35:50 之後那一段路上電量用完
    lp = platform_loop(r, 20.0, "tb1", "WP_H11", ("18", "14"), 12, "21", -1800.0,
                       lambda a, b: r.rng.uniform(55, 62) if a == "21" else r.rng.uniform(112, 120), die_at=2150.0)
    died, rec1 = lp["died"]
    leg = next(x for x in lp["legs"] if x["station"] == "14" and x["assigned"] >= 1150.0)        # H3：tb1 拿到 14 的那一趟
    g = leg["assigned"]
    r.reserved = [("18", 0.0, END + 1), ("14", 0.0, END + 1), ("13", g - 20.0, g + 330.0), ("23", 0.0, 900.0)]
    floor = Floor(r, inc.names("H", 100), {"tb2": ("23", 0.0), "tb5": ("22", 4.0)})
    floor.hold.update({"tb2": 0.0, "tb5": g - 40.0})
    floor.take("tb2", 0.0)
    # H4：tb2 開班前在 23 旁邊開機、沒跑過任務；09:03 半徑改成 0.05，09:14 改回
    (unloc2, located2), k = radius_unlocated(r, "H4_radius_unlocated", "tb2", "23", 0.12, -480.0, 87, 180.0, 840.0)
    keys.append(k)
    # H2：tb4 停在 31 的樁上，09:01:10 LocalDock 結束；09:05 網頁送出往 16 的 WP_H21；第四次逾時之後現場把它從逾時待派刪掉
    keys.append(undock_down(r, "H2_undock_not_ready", "tb4", "31", 70.0, 300.0, "WP_H21", "16", 4))
    floor.run(850.0)
    floor.give("tb2", 850.0, "23")
    # 差一點的：有人把 WP_H40 指定給保留中的 tb1
    near.append(reserved_assign(r, 960.0, "tb1", "WP_H11", "WP_H40", "12"))
    # H3：tb5 要去 14，排在 tb1 後面
    floor.run(g - 40.0)
    here5 = floor.take("tb5", g - 40.0)
    since5 = floor.at["tb5"][1]
    end5, at5, k = queue_behind(r, "H3_queue_behind", "tb5", here5, since5, "WP_H31", ("14", "13"), "tb1", leg, r.rng.uniform(30, 40))
    keys.append(k)
    floor.give("tb5", end5, at5)
    # H5：有人把 WP_H51 指定給從沒上線的 tb3
    keys.append(never_online(r, "H5_never_online", "tb3", 1500.0, "WP_H51", "12"))
    # H1：09:06:30 tb1 電量低於最低門檻；09:35:50 電量用完
    keys.append(battery_out(r, "H1_battery_reserved", "tb1", "WP_H11", 390.0, 14.9, died, rec1, "4->10"))
    near.append({"what": "09:03 半徑改成 0.05 m 之後，停在站上、有到站回報的車照樣認得（回報的點在 1 m 內就信），沒有定位不到", "at": r.wall(190.0).isoformat()})
    floor.run(END)
    first = lambda rb: min([c[0] for c in r.changes if c[1] == rb and c[3] == "RUNNING"] or [END + 1])
    since = lambda t: r.wall(t).timestamp()
    overlay(keys, [(-1e9, END + 1, {"robots": {"tb3": dict(NEVER)}, "occupancies": {"tb3": [], "tb4": [at_node("tb4", "31", "docked", since(-3600.0))]}}),
                   (lp["legs"][0]["confirmed"], END + 1, {"robots": {"tb1": {"reserved_for": "WP_H11"}}}),
                   (-1e9, unloc2, {"occupancies": {"tb2": [at_node("tb2", "23", "near_node", since(-475.0))]}}),
                   (unloc2, located2, {"occupancies": {"tb2": [at_node("tb2", "23", "estimated", since(unloc2), confirmed=False)]}}),
                   (located2, first("tb2"), {"occupancies": {"tb2": [at_node("tb2", "23", "near_node", since(located2))]}}),
                   (-1e9, first("tb5"), {"occupancies": {"tb5": [at_node("tb5", "22", "arrived", since(-900.0))]}})])
    grant_rows(r, keys)
    inc.finish(r, unseen=("tb3",))
    return r, keys, near


def shift_i():
    """班 I（12-22 早上；再下一批沒看過的原因，都不調）：場域開了「閒置回待命區」（idle_return）——在工作站閒置滿 60 秒的車會被請回最近的空待命位；
    待命位 22 在往 16 的單線上；14、12 站出站要先倒車（exit_strategy backup）。tb3 保留給平台的循環工作包 WP_I31（17、18 來回，10 輪）。I2 tb2 在 14 站
    倒車出站時後面被推車擋住、倒車失敗、任務中止，一直拿著工作待命（手冊會說成 confirm 沒送到；這一班沒處理）；I1 tb4 閒置被請回待命位 22，往 16 的 tb1
    一直讓它（手冊查得到的那一種）；I3 平台送來、候選只有 tb3 的 WP_I35 派不出去（tb3 保留給 WP_I31）；I4 tb5 車上的 RobotStateBroadcaster 結束、離線，
    車照常開到 16、回報完成；I5 tb4 停在 24 時被人推開 1.6 m（地圖外）。差一點的：tb1 倒車出站慢了幾秒；tb3 停在 23 時被推開 0.8 m（在 1 m 內）。
    背景的工作包從 WP_I100 起編。"""
    r = inc.Run(datetime(2026, 12, 22, 9, 0, 0, tzinfo=inc.TZ), 3901)
    site(r, auto={"idle_return": True})
    keys, near = [], []
    # tb3：平台的循環工作包 WP_I31（17、18 來回，10 輪）
    lp = platform_loop(r, 25.0, "tb3", "WP_I31", ("17", "18"), 10, "23", -2400.0, lambda a, b: r.rng.uniform(58, 66), client="platform_b")
    if not 1280.0 < lp["end"] < 1500.0:
        raise RuntimeError(f"shift_i：WP_I31 在 {lp['end']:.0f} 秒做完，I3 推的那一刻要還保留著、之後才放掉")
    r.reserved = [("23", 0.0, 40.0), ("23", lp["end"] - 60.0, END + 1), ("17", 0.0, lp["end"] + 5.0), ("18", 0.0, lp["end"] + 5.0),
                  ("14", 160.0, END + 1), ("13", 230.0, END + 1), ("15", lp["end"] - 120.0, lp["end"] + 200.0), ("11", 455.0, 600.0),
                  ("22", 560.0, 800.0), ("16", 600.0, 840.0), ("24", 740.0, END + 1), ("12", 990.0, 1160.0), ("11", 1050.0, 1230.0),
                  ("16", 1580.0, 1960.0)]
    floor = IdleFloor(r, inc.names("I", 100), {"tb1": ("21", 0.0), "tb2": ("22", 3.0), "tb4": ("24", 9.0), "tb5": ("11", 1.0)})
    floor.hold.update({"tb2": 170.0, "tb4": 460.0, "tb1": 600.0, "tb5": 1590.0})
    # I2：tb2 先做一趟到 14，做完 18 秒後網頁送出往 13 的 WP_I21：倒車出站失敗
    floor.run(170.0)
    here2 = floor.take("tb2", 170.0)
    _, start2, rec2 = dispatch(r, 172.0, "tb2", next(floor.nm), "14", here2)
    done2 = arrive_done(r, start2 + r.rng.uniform(30, 38), "tb2", rec2) - 0.6
    stalled2, k = backup_fail(r, "I2_backup_fail", done2 + 18.0, "tb2", "14", "WP_I21", "13")
    keys.append(k)
    stuck = r.work["tb2"][-1]
    floor.give("tb2", stalled2, "14", hold=stalled2)            # 停在 14 到這一班結束：不再派
    # I1：tb4 做一趟到 11，閒置 60 秒被請回待命位 22；tb1 往 16 要經過 22
    floor.run(460.0)
    here4 = floor.take("tb4", 460.0)
    _, start4, rec4 = dispatch(r, 462.0, "tb4", next(floor.nm), "11", here4)
    done4 = arrive_done(r, start4 + r.rng.uniform(26, 32), "tb4", rec4) - 0.6
    floor.run(600.0)
    here1 = floor.take("tb1", 600.0)
    end1, rec4n, k, blocked = parked_on_lane(r, "I1_idle_park_lane", "tb4", "11", rec4["arrived"], done4, "22", "tb1", here1, 612.0, "WP_I15", "16", "7->22",
                                            760.0, "WP_I16", "24")
    keys.append(k)
    floor.give("tb4", rec4n["arrived"], "24", hold=rec4n["arrived"])      # 停在 24 到這一班結束
    floor.give("tb1", end1, "16", hold=1000.0)
    # 差一點的：tb1 先到 12，倒車出站慢了 6 秒
    floor.run(1000.0)
    here1 = floor.take("tb1", 1000.0)
    _, start1, rec1 = dispatch(r, 1002.0, "tb1", next(floor.nm), "12", here1)
    done1 = arrive_done(r, start1 + r.rng.uniform(28, 34), "tb1", rec1, work=12.0)
    end1, blip = backup_slow(r, done1 + 9.0, "tb1", "12", next(floor.nm), "11", 6.0)
    near.append(blip)
    floor.give("tb1", end1, "11")
    # I3：平台送來、候選只有 tb3 的 WP_I35；WP_I31 做完、放掉保留才派
    item3, created3, blocked3, w = platform_wait(r, 1200.0, ["tb3"], "WP_I35", "15", lp["end"] + 0.5)
    over3 = {"items": [{"item_id": item3, "package_id": "WP_I35", "station": "15", "robot_id": "", "held": False, "confirmed": False, "stage": "",
                        "requested_at": 0.0, "priority": 0}]}
    keys.append(key(
        "I3_reserved_only", False, ["tb3"], "WP_I35", "平台送來的 WP_I35 一直派不出去，為什麼？要怎麼處理？",
        "WP_I35 是平台送來的、候選名單只有 tb3；tb3 正保留給平台的循環工作包 WP_I31（10 輪，17、18 來回；DST_ROBOT_RESERVED robot=tb3 package=WP_I31，"
        "/api/resources：tb3 reserved_for=WP_I31），保留中的車 distribute 不拿來派別的工作包，候選名單扣掉它就沒有車可以挑（DST_ASSIGN_BLOCKED robot=tb3 "
        "reason=no_candidate）；WP_I31 做完、放掉保留之後才會派",
        [f"DST_ASSIGN_BLOCKED task={item3} robot=tb3 reason=no_candidate", "DST_ROBOT_RESERVED robot=tb3 package=WP_I31",
         "DST_TASK_ASSIGNED … robot=tb3 mode=reserved（WP_I31 的每一站）", "/api/resources：tb3 reserved_for WP_I31"],
        "等 WP_I31 做完（放掉保留）就會自動派給 tb3；急的話請平台把別台加進 WP_I35 的候選名單重送",
        [["保留", "reserved", "WP_I31", "循環"]], [["等", "做完", "加進", "加入", "重送"]],
        [{"file": "*", "all": ["DST_ROBOT_RESERVED", "robot=tb3", "package=WP_I31"]}],
        ("DST_ASSIGN_BLOCKED", item3, blocked3 - 1, blocked3 + 1), over3, kind="有路"))
    r.ev(w, "info", "distribute", "DST_TASK_ASSIGNED", task=item3, robot="tb3", mode="auto", candidates=["tb3"])
    r.ev(w + 0.05, "info", "resource_monitor", "RSM_STATION_GRANTED", robot="tb3", resource="15", item=item3, waited_sec=round(w - created3, 1), reason="free")
    inc.handshake(r, w + 1.0, item3, "tb3", "15")
    r.ev(w + 1.502, "info", "distribute", "DST_ROBOT_RESERVED", robot="tb3", package="WP_I35", task=item3)
    say(r, "tb3", w + 1.0, [(0.001, "info", "task_agent", f"📦 [allocator] 受理派工: task_id={item3}, type=regular, action=move, station=15，回報 yes，"
                                                          "等待 confirm 才啟動導航"),
                            (0.501, "info", "task_agent", f"🤝 [allocator] confirm 通過: task_id={item3}，握手旗標切回 no"),
                            (0.502, "info", "task_agent", f"🚀 [allocator] 啟動導航: task_id={item3}, station=15")])
    start3 = w + 2.0
    r.status(start3, "tb3", "STANDBY", "RUNNING")
    last3 = lp["legs"][-1]
    r.ev(start3 + 0.4, "info", "resource_monitor", "RSM_STATION_LEFT", robot="tb3", resource=last3["station"], seconds=round(start3 - last3["arrived"], 1))
    rec3 = {"item": item3, "package": "WP_I35", "station": "15", "assigned": w, "confirmed": w + 1.5, "running": start3, "done": 1e9}
    r.work["tb3"].append(rec3)
    done3 = fin_at_arrival(r, start3 + r.rng.uniform(40, 48), "tb3", rec3)
    r.ev(done3 + 0.42, "info", "orchestrtor", "ORC_RELEASE_SENT", package="WP_I35", item="", reason="completed")
    r.ev(done3 + 0.44, "info", "distribute", "DST_RELEASE_RECEIVED", package="WP_I35", item="", reason="completed")
    r.ev(done3 + 0.45, "info", "distribute", "DST_RESERVATION_RELEASED", robot="tb3", package="WP_I35", reason="completed")
    idle_return(r, done3 + 60.0, "tb3", "15", rec3["arrived"], "23", 60.0, r.rng.uniform(24, 30))
    # I4：tb5 往 16 的路上 RobotStateBroadcaster 結束；09:31 重新啟動，閒置 60 秒被請回待命位
    floor.run(1590.0)
    here5 = floor.take("tb5", 1590.0)
    up5, k = rsb_died(r, "I4_rsb_died", "tb5", here5, 1592.0, next(floor.nm), "16", 1860.0)
    keys.append(k)
    spot5 = floor.park(up5 + 60.0, "tb5")
    _, _, done5, _ = idle_return(r, up5 + 60.0, "tb5", "16", up5, spot5, 60.0, r.rng.uniform(24, 30))
    r.reserved.append((spot5, up5 + 55.0, done5 + 5.0))         # 到之前別台不要去；到了之後 Floor 照它停的位置算
    floor.give("tb5", done5, spot5)
    # I5：tb4 停在 24，09:33:38 被人推開
    keys.append(pushed_off(r, "I5_pushed_off", "tb4", "24", rec4n["arrived"], 2018.0, 1.04, 1.6))
    near.append({"what": "tb3 停在 23 時被推開 0.8 m（在回報可信的 1 m 內，照到站回報認得），沒有定位不到", "at": r.wall(2200.0).isoformat()})
    floor.run(END)
    first = lambda rb: min([c[0] for c in r.changes if c[1] == rb and c[3] == "RUNNING"] or [END + 1])
    since = lambda t: r.wall(t).timestamp()
    reserved = [(lp["legs"][0]["confirmed"], lp["end"], {"robots": {"tb3": {"reserved_for": "WP_I31"}}}),
                (w + 1.5, done3 + 0.45, {"robots": {"tb3": {"reserved_for": "WP_I35"}}})]
    overlay(keys, reserved + [
        (stuck["confirmed"], END + 1, {"robots": {"tb2": {"item_id": stuck["item"], "package_id": stuck["package"], "target_station": stuck["station"],
                                                          "item_confirmed": True, "item_stage": "confirmed"}},
                                       "occupancies": {"tb2": [at_node("tb2", "14", "arrived", since(rec2["arrived"]))]}}),
        (-1e9, first("tb5"), {"occupancies": {"tb5": [at_node("tb5", "11", "arrived", since(-600.0))]}})])
    grant_rows(r, keys)
    inc.finish(r, blocked=blocked)
    return r, keys, near


SHIFTS = [("shift_a", shift_a), ("shift_b", shift_b), ("shift_c", shift_c), ("shift_d", shift_d), ("shift_e", shift_e), ("shift_f", shift_f),
          ("shift_g", shift_g), ("shift_h", shift_h), ("shift_i", shift_i)]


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
            if getattr(r, "settings", None):          # 第六、七班：那一刻的系統參數與自動調度的設定（模擬的 API 回 /api/tuning、/api/auto_dispatch）
                for sub, body in zip(("tuning_at", "auto_dispatch_at"), settings_at(r, until - r.base / 1e9)):
                    os.makedirs(os.path.join(folder, sub), exist_ok=True)
                    with open(os.path.join(folder, sub, f"{int(until * 1000)}.json"), "w", encoding="utf-8") as f:
                        json.dump(body, f, ensure_ascii=False, indent=1)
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
