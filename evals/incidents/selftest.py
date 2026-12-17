"""第 28 步的模擬事件資料（evals/incidents/incidents.py）的離線自我測試：不用模型、幾秒。

檢查值的寫法照調度系統的 event_log.format_value；每一行 toolkit 讀得了（mcap_slicer 的 parse_rosout_log）、事件行是 `代碼 key=value…`、
時間不往回；events.csv 跟事件行一一對上（analytics.events 的欄位）；resources.json 是 /api/resources 的形狀；每一件的證據在紀錄裡、
保留組 5 件；時間照設計的逾時（授權 10 秒、冷卻 10 秒、趕出 60 秒、站點綁定 60 秒、停滯 30 秒、安全停止 10 秒）；產生兩次一模一樣；
不清掉不是自己產生的資料夾。

    python3 evals/incidents/selftest.py
"""
import csv
import json
import os
import re
import shutil
import sys
import tempfile
import traceback
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import incidents as inc   # noqa: E402
import run as inc_run     # noqa: E402
import triggers           # noqa: E402

# 手冊涵蓋的題目：推來的事件對上排查手冊（skills_system/handbooks/）的某一節（t_handbook_groups 照手冊核對）。其他主要組是沒涵蓋的；
# 保留組一律不能對上——新節不碰保留組的事件（框架討論紀錄第 2 節〈第 28 步：手冊新增節（定案）〉）
COVERED = ("inc01_no_handshake", "inc02_offline_assigned", "inc04_confirm_lost", "inc05_robot_fail", "inc06_safety_stop", "inc08_map_missing",
           "inc09_blocked_by_parked", "inc10_unknown_station", "inc12_battery_out")

_EVENT = re.compile(r'[A-Z][A-Z0-9_]+(?: \w+=(?:"(?:[^"\\]|\\.)*"|\S*))*')
_TS = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{6}\+08")
_CODE = re.compile(r"\b[A-Z]{3}_[A-Z0-9_]+\b")


def _lines(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for ln in f:
            m = inc.TOOLKIT_LINE.fullmatch(ln.rstrip("\n"))
            assert m, f"{os.path.basename(path)} 有一行 toolkit 讀不了：{ln[:120]!r}"
            out.append((float(m.group(2)), m.group(1), m.group(3), m.group(4) or ""))
    return out


def _raw(folder, fn):
    with open(os.path.join(folder, fn), encoding="utf-8") as f:
        return f.read().split("\n")


def _handbook():
    """排查手冊的每一節（agent_core/playbook.py 讀）與它們用到的事件代碼（適用、查法、「查（固定）」的查哪裡）。"""
    sys.path.insert(0, PROJECT)
    from agent_core import playbook
    books, bad = playbook.load(os.path.join(PROJECT, "skills_system"))
    assert not bad, bad
    codes = ({a["code"] for b in books for a in b["applies"]} | {c for b in books for st in b["steps"] for c in st.get("code", [])}
             | {c for b in books for a in b["advice"] for c in a.get("source", {}).get("code", [])})
    return playbook, books, codes


def _times(rows, pred):
    return [t for t, _, logger, msg in rows if pred(logger, msg)]


def t_format():
    f = inc.fmt
    cases = [(None, "-"), (True, "true"), (False, "false"), (10.0, "10"), (41.6666, "41.667"), (0.0, "0"), (3, "3"), ([], '""'),
             (["a", "b"], "a,b"), ({"a": 1, "b": "x"}, "a:1,b:x"), ("", '""'), ("a b", '"a b"'), ("x=y", '"x=y"'), ("中文", "中文"),
             ("6->7", "6->7")]
    for value, want in cases:
        assert f(value) == want, (value, f(value), want)
    code, fields = inc.parse_event('SCH_X a=1 b="c d" e=- f="" g=x,y')
    assert code == "SCH_X" and fields == {"a": "1", "b": "c d", "e": "-", "f": "", "g": "x,y"}, fields


def _check_incident(out, name, holdout):
    folder = os.path.join(out, name)
    rows = _lines(os.path.join(folder, "rosout.log"))
    stamps = [t for t, *_ in rows]
    assert stamps == sorted(stamps), f"{name}：rosout.log 的時間往回"
    events = [(t, level, logger, msg) for t, level, logger, msg in rows if logger.endswith(".event")]
    for _, level, logger, msg in events:
        assert level in ("INFO", "WARN", "ERROR") and _EVENT.fullmatch(msg), f"{name}：事件行的寫法不對：{msg[:120]}"
    with open(os.path.join(folder, "events.csv"), encoding="utf-8", newline="") as f:
        table = list(csv.reader(f))
    assert table[0] == ["id", "ts", "node", "level", "code", "fields", "line", "parsed"], table[0]
    assert len(table) - 1 == len(events), f"{name}：events.csv {len(table) - 1} 列、事件行 {len(events)}"
    for row, (_, level, logger, msg) in zip(table[1:], events):
        assert _TS.fullmatch(row[1]) and row[2] == logger[:-len(".event")] and row[3] == level.lower() and row[6] == msg, row[:5]
        assert row[4] == msg.split(" ")[0] and all(isinstance(v, str) for v in json.loads(row[5]).values()), row[4]
    with open(os.path.join(folder, "resources.json"), encoding="utf-8") as f:
        snap = json.load(f)
    assert set(snap) >= {"available", "age_sec", "run_id", "stamp", "robots", "stations", "occupancies", "areas", "items", "events", "clock_back"}
    assert [r["robot_id"] for r in snap["robots"]] == list(inc.ROBOTS) and all(set(r) == set(inc.ROBOT_KEYS) for r in snap["robots"])
    assert len(snap["events"]) <= 50 and all(not e["code"].startswith("RSM_") and "received" in e for e in snap["events"])
    robot_logs = {}
    for fn in os.listdir(folder):
        if fn.startswith("robot_"):
            robot_logs[fn] = _lines(os.path.join(folder, fn))
    with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
        ans = json.load(f)
    assert ans["holdout"] == holdout and ans["question"] and ans["cause"] and ans["handling"] and ans["evidence"], name
    assert all(isinstance(g, list) and g for k in ("cause", "handling") for g in ans["keywords"][k]), name
    text = "\n".join(msg for *_, msg in rows)
    for ev in ans["evidence"]:
        if ev.startswith("robot_"):
            assert ev.split("：")[0] in robot_logs, f"{name}：證據的機器人 log 不在：{ev}"
        elif not ev.startswith(("沒有", "resources.json")):
            code = _CODE.search(ev).group()
            assert code in text, f"{name}：證據的事件不在紀錄裡：{code}"
    return rows, robot_logs, snap


def _after(times, base, gap):
    return all(any(0 <= t - b and t - b >= gap - 0.01 and not any(b < b2 <= t for b2 in base) for b in base) for t in times)


def t_build_and_design():
    out = tempfile.mkdtemp(prefix="incidents_")
    try:
        built = inc.build(out)
        assert [b["id"] for b in built] == [n for n, *_ in inc.INCIDENTS] and sum(b["holdout"] for b in built) == 5
        got = {}
        for name, _, holdout in inc.INCIDENTS:
            got[name] = _check_incident(out, name, holdout)
        # inc01：每一次授權逾時都在那一次授權開始的 10 秒之後；冷卻 10 秒才回來；回來之後派回 tb4（mode=keep）
        rows = got["inc01_no_handshake"][0]
        start = _times(rows, lambda lg, m: m.startswith("DST_AUTH_START") and "robot=tb4" in m)
        timeout = _times(rows, lambda lg, m: m.startswith("DST_AUTH_TIMEOUT") and "robot=tb4" in m)
        ovp = _times(rows, lambda lg, m: m.startswith("DST_OVERPENDING reason=auth_timeout"))
        rec = _times(rows, lambda lg, m: m.startswith("DST_RECOVERED"))
        assert len(timeout) >= 10 and _after(timeout, start, 10.0) and _after(rec, ovp, 10.0), (len(timeout), len(start))
        assert not any("robot=tb4 is_authored" in m for *_, m in rows), "tb4 從來沒有回 handshake"
        assert any("mode=keep" in m and "robot=tb4" in m for *_, m in rows)
        # inc02：離線之後 60 秒才趕出；之前一直被擋（offline）
        rows = got["inc02_offline_assigned"][0]
        off = _times(rows, lambda lg, m: m.startswith("REG_ROBOT_OFFLINE robot=tb5"))
        ev = _times(rows, lambda lg, m: m.startswith("DST_ROBOT_EVICTED robot=tb5 after_sec=60"))
        assert len(off) == 1 and len(ev) == 1 and ev[0] - off[0] >= 59.99, (off, ev)
        assert any(m.startswith("DST_ASSIGN_BLOCKED") and "reason=offline" in m for *_, m in rows)
        assert any(m.startswith("DST_TASK_HELD") and "robot=tb5" in m for *_, m in rows)
        # inc03：tb2 每一次在站外等滿 60 秒才被放掉；tb1 到 16 站之後沒有完成
        rows = got["inc03_station_occupied"][0]
        wait = _times(rows, lambda lg, m: m.startswith("DST_STATION_WAIT") and "robot=tb2" in m and "blockers=tb1" in m)
        rel = _times(rows, lambda lg, m: m.startswith("DST_ROBOT_RELEASED robot=tb2") and "reason=station_wait" in m)
        assert len(rel) >= 3 and _after(rel, wait, 60.0), (len(wait), len(rel))
        assert any(m.startswith("RSM_STATION_ARRIVED robot=tb1 resource=16") for *_, m in rows)
        assert not any(m.startswith("ORC_ITEM_DONE") and "WP_N38" in m for *_, m in rows), "tb1 在 16 站沒有完成"
        # inc04：confirm 之後 30 秒才判停滯；confirm 之後沒有 tb3 的 is_authored=no、沒有出發
        rows = got["inc04_confirm_lost"][0]
        conf = _times(rows, lambda lg, m: m.startswith("DST_TASK_CONFIRMED") and "robot=tb3" in m and "WP_Q12" in m)
        stall = _times(rows, lambda lg, m: m.startswith("RSM_STALLED robot=tb3") and "standby_with_item" in m)
        assert len(conf) == 1 and stall and stall[0] - conf[0] >= 29.99
        assert not any("robot=tb3 is_authored=no" in m or ("REG_ROBOT_STATUS robot=tb3" in m) for t, *_, m in rows if t > conf[0])
        # inc05：回報故障之後放掉 tb1（failed）、停滯 fail
        rows = got["inc05_robot_fail"][0]
        assert any(m == "REG_ROBOT_STATUS robot=tb1 prev=RUNNING next=FAIL" for *_, m in rows)
        assert any(m.startswith("DST_ROBOT_RELEASED robot=tb1") and "reason=failed" in m for *_, m in rows)
        # inc06：安全模式停著 10 秒以上才判停滯（safety_stopped）
        rows = got["inc06_safety_stop"][0]
        safe = _times(rows, lambda lg, m: m == "REG_ROBOT_STATUS robot=tb2 prev=RUNNING next=SAFETY")
        st = _times(rows, lambda lg, m: m.startswith("RSM_STALLED robot=tb2") and "safety_stopped" in m)
        assert len(safe) == 1 and st and st[0] - safe[0] >= 9.99
        # inc07：定位不到（半徑 0.35 m 之外）
        rows, _, snap = got["inc07_unlocated"]
        assert any(m == "RSM_UNLOCATED robot=tb3 nearest=24 distance_m=0.37" for *_, m in rows)
        tb3 = next(r for r in snap["robots"] if r["robot_id"] == "tb3")
        assert tb3["unlocated"] is True and tb3["nearest"] == "24" and tb3["nearest_m"] > 0.35
        # inc08：地圖讀不到 → predictor 沒有站、scheduler 不發布計畫、adapter 用保底速度；這一件沒有 SCH_PLAN_PUBLISHED
        rows = got["inc08_map_missing"][0]
        assert any(m.startswith("PRD_STARTED stations=0 edges=0") for *_, m in rows)
        assert any(m.startswith("SCH_MAP_ERROR") for *_, m in rows) and not any(m.startswith("SCH_PLAN_PUBLISHED") for *_, m in rows)
        assert any(m.startswith("ADP_FALLBACK_START") and "reason=no_plan" in m for *_, m in rows)
        # inc09（原因不在觸發對象身上）：tb4 的工作包被網頁取消之後停在 9、STANDBY；之後 tb3 每一輪都讓停著的 tb4（kind=static）、限速 0%，
        # 沒前進 30 秒才判停滯（no_progress）；tb4 從頭到尾沒有停滯（觸發的是 tb3）
        rows = got["inc09_blocked_by_parked"][0]
        cancel = _times(rows, lambda lg, m: m.startswith("DST_ROBOT_RELEASED robot=tb4") and "reason=cancelled" in m)
        standby = _times(rows, lambda lg, m: m == "REG_ROBOT_STATUS robot=tb4 prev=RUNNING next=STANDBY")
        conflict = _times(rows, lambda lg, m: m.startswith("SCH_CONFLICT robot=tb3") and "kind=static other=tb4" in m)
        slow = _times(rows, lambda lg, m: m.startswith("ADP_SPEED_CHANGED robot=tb3 pct=0"))
        stall = _times(rows, lambda lg, m: m.startswith("RSM_STALLED robot=tb3") and "reason=no_progress" in m)
        assert len(cancel) == 1 and standby and standby[0] > cancel[0] and conflict and conflict[0] > standby[0], (cancel, standby, conflict)
        assert len(conflict) >= 3 and slow and len(stall) == 1 and stall[0] - slow[0] >= 29.99, (len(conflict), slow, stall)
        assert not any(m.startswith("RSM_STALLED robot=tb4") for *_, m in rows), "tb4 沒有停滯（沒有工作的 STANDBY 不算）"
        after = [m for t, _, _, m in rows if t > slow[0] and "robot=tb3" in m and m.startswith(("ADP_SPEED_CHANGED", "SCH_CONFLICT"))]
        assert all(m.startswith("SCH_CONFLICT") and "kind=static other=tb4" in m for m in after), ("被壓住之後重排不改 tb3 的限速、不給隨機的衝突", after)
        # inc10（地圖上沒有的站）：派工、授權照常（資源監控不管地圖上沒有的站，沒有核准站點的事件）；tb2 出發之後 predictor 記一次 PRD_UNKNOWN_STATION，
        # tb2 的計畫是空的：adapter 改用保底速度（no_plan）、之後不結束、沒有限速的改變
        rows = got["inc10_unknown_station"][0]
        run_ = _times(rows, lambda lg, m: m == "REG_ROBOT_STATUS robot=tb2 prev=STANDBY next=RUNNING")
        unk = _times(rows, lambda lg, m: m == "PRD_UNKNOWN_STATION robot=tb2 station=19")
        fb = _times(rows, lambda lg, m: m.startswith("ADP_FALLBACK_START robot=tb2 reason=no_plan"))
        assert len(run_) == 1 and len(unk) == 1 and len(fb) == 1 and run_[0] < unk[0] < fb[0], (run_, unk, fb)
        assert any(m.startswith("DST_TASK_CONFIRMED") and "robot=tb2" in m and "station=19" in m for *_, m in rows), "授權照常"
        assert not any(m.startswith(("RSM_STATION_GRANTED", "RSM_STATION_QUEUED")) and "resource=19" in m for *_, m in rows), "資源監控不管地圖上沒有的站"
        assert not any(m.startswith(("ADP_FALLBACK_END robot=tb2", "ADP_SPEED_CHANGED robot=tb2")) for t, *_, m in rows if t > fb[0]), "計畫一直是空的"
        # inc11（占著站的車被暫停派遣）：tb1 到站之後才暫停派遣、工作包停在站上等處置；tb2 排在後面，每一次在站外等滿 60 秒才被放掉；tb1 沒有停滯
        rows = got["inc11_hold_at_station"][0]
        arr = _times(rows, lambda lg, m: m.startswith("RSM_STATION_ARRIVED robot=tb1 resource=14"))
        hold = _times(rows, lambda lg, m: m.startswith("WEB_DISPATCH_HOLD robot=tb1") and "status=200" in m)
        paused = _times(rows, lambda lg, m: m.startswith("ORC_HOLD_PAUSED") and "robot=tb1" in m and "station_id=14" in m)
        wait = _times(rows, lambda lg, m: m.startswith("DST_STATION_WAIT") and "robot=tb2" in m and "blockers=tb1" in m)
        rel = _times(rows, lambda lg, m: m.startswith("DST_ROBOT_RELEASED robot=tb2") and "reason=station_wait" in m)
        assert len(arr) == 1 and len(hold) == 1 and len(paused) == 1 and arr[0] < hold[0] < paused[0] < min(wait), (arr, hold, paused)
        assert len(rel) >= 3 and _after(rel, wait, 60.0), (len(wait), len(rel))
        assert not any(m.startswith("RSM_STALLED robot=tb1") for *_, m in rows), "tb1 在站上作業（暫停派遣），不算停滯"
        # inc12（電量用完）：網頁關掉自動充電、RM 5 秒內讀到，都在 tb3 關機之前；之後沒有送 tb3 去充電的事件；它自己的 log 電量一路往下、最後一行是關機；
        # registry 在最後一筆狀態之後 3 秒（timeout_threshold）才判離線，RM 接著判停滯（offline）
        rows, logs, _ = got["inc12_battery_out"]
        web = _times(rows, lambda lg, m: m.startswith("WEB_AUTO_DISPATCH_UPDATED") and "changes=auto_charge:false" in m)
        sw = _times(rows, lambda lg, m: m.startswith("RSM_AUTO_CHARGE_SWITCH enabled=false"))
        bat = [row for row in logs["robot_tb3.log"] if "電量" in row[3]]
        pcts = [int(re.search(r"電量 (\d+)%", row[3]).group(1)) for row in bat]
        off = _times(rows, lambda lg, m: m == "REG_ROBOT_OFFLINE robot=tb3 prev=STANDBY")
        assert len(web) == 1 and len(sw) == 1 and 0 < sw[0] - web[0] <= 5.0 and web[0] < bat[-1][0], (web, sw)
        assert pcts == sorted(pcts, reverse=True) and pcts[-1] <= 5 and "關機" in bat[-1][3] and bat[-1] == logs["robot_tb3.log"][-1], pcts
        assert len(off) == 1 and off[0] - bat[-1][0] >= 3.0, (off, bat[-1][0])
        assert not any("AUTO_CHARGE" in m and "robot=tb3" in m for *_, m in rows), "自動充電關著：沒有送 tb3 去充電"
        assert any(m.startswith("RSM_STALLED robot=tb3") and "reason=offline" in m and t > off[0] for t, _, _, m in rows)
        # inc13（資源監控沒回應）：distribute 同步逾時（3 秒）之前 RM 就沒有任何事件了；之後每一次等站點都是 position=0、沒有擋住的車；先放掉的是 tb2，
        # tb4 也一樣；每一次在站外等滿 60 秒才放掉；網頁的資源查詢是卡住之前的那一份（age_sec 很大，沒有卡住之後的工作項）
        rows, _, snap = got["inc13_rm_unresponsive"]
        fail = _times(rows, lambda lg, m: m == "DST_RM_SYNC_FAILED reason=timeout")
        sick = _times(rows, lambda lg, m: m.startswith("RLM_NODE_UNHEALTHY node=resource_monitor problem=unresponsive"))
        assert len(fail) == 1 and len(sick) == 1 and abs(sick[0] - fail[0]) < 3.0, (fail, sick)
        assert max(t for t, _, lg, _ in rows if lg == "resource_monitor.event") <= fail[0] - 3.0, "卡住之後 RM 沒有任何事件"
        waits = [m for t, _, _, m in rows if m.startswith("DST_STATION_WAIT") and t > fail[0]]
        assert waits and all("position=0" in m and m.endswith('blockers=""') for m in waits), waits[:3]
        rel = [(t, m) for t, _, _, m in rows if m.startswith("DST_ROBOT_RELEASED") and "reason=station_wait" in m]
        assert rel[0][1].startswith("DST_ROBOT_RELEASED robot=tb2") and any("robot=tb4" in m for _, m in rel), rel[:3]
        for rb in ("tb2", "tb4"):
            wait = _times(rows, lambda lg, m: m.startswith("DST_STATION_WAIT") and f"robot={rb}" in m)
            assert _after([t for t, m in rel if f"robot={rb}" in m], wait, 60.0), (rb, "等滿 60 秒才放掉")
        assert snap["available"] is True and snap["age_sec"] > 100 and not snap["items"], (snap["age_sec"], snap["items"])
        # inc14（名稱對不上）：tb4 從沒上線——寫到 robot=tb4 的只有派不出去的事件、重排不把它當停著的車；它自己的 log 用 tb04；資源監控的快照 seen=false、
        # 沒有它的佔用
        rows, logs, snap = got["inc14_wrong_namespace"]
        assert all(m.startswith("DST_ASSIGN_BLOCKED") for *_, m in rows if "robot=tb4" in m), "tb4 從沒上線：只有派不出去的事件"
        assert any(m.startswith("DST_ASSIGN_BLOCKED") and "robot=tb4" in m and "reason=offline" in m for *_, m in rows)
        statics = [(inc.parse_event(m)[1].get("static") or "").split(",") for *_, m in rows if m.startswith("SUP_PREDICT_REQUEST")]
        assert statics and not any("tb4" in s for s in statics), "沒上線過的車不算停著的車"
        own = [row[3] for row in logs["robot_tb4.log"]]
        assert any("/tb04/robot_state" in m for m in own) and not any("/tb4/" in m for m in own), "機器人那一側用 tb04"
        tb4 = next(x for x in snap["robots"] if x["robot_id"] == "tb4")
        assert tb4["seen"] is False and tb4["online"] is False and not any(o["robot_id"] == "tb4" for o in snap["occupancies"]), tb4
        # inc15（重新啟動沒接回）：重新啟動照 soft 的四步；沒有接回在中止之前；重新啟動時沒有別的工作包在跑；第 2 站照樣做完回報，orchestrtor 不認得
        # （沒有 ORC_ITEM_DONE）、第 3 站不派；已 confirm 的那一站不撤、不送取消
        rows = got["inc15_restore_off"][0]
        req = _times(rows, lambda lg, m: m.startswith("RLM_RESTART_REQUESTED nodes=orchestrtor") and "mode=soft" in m)
        steps = [m.split("transition=")[1].split(" ")[0] for *_, m in rows if m.startswith("RLM_TRANSITION node=orchestrtor")]
        restore = _times(rows, lambda lg, m: m == "ORC_RESTORE_OFF")
        abort = _times(rows, lambda lg, m: m.startswith("API_WP_ABORTED package=WP_F72") and "detected_by=run_id" in m)
        assert len(req) == 1 and steps == ["deactivate", "cleanup", "configure", "activate"] and len(restore) == 1 and len(abort) == 1, (req, steps)
        assert req[0] < restore[0] < abort[0], (req, restore, abort)
        others = {inc.parse_event(m)[1]["package"] for *_, m in rows if m.startswith("ORC_PACKAGE_RECEIVED") and "WP_F72" not in m}
        done = {inc.parse_event(m)[1]["package"]: t for t, _, _, m in rows if m.startswith("ORC_PACKAGE_DONE")}
        assert others and all(done.get(p, 1e18) < req[0] for p in others), "重新啟動時沒有別的工作包在跑"
        fin = _times(rows, lambda lg, m: m.startswith("ORC_TASK_FIN_RECEIVED task=WP_F72::0::1::"))
        assert len(fin) == 1 and fin[0] > restore[0], fin
        assert not any(m.startswith("ORC_ITEM_DONE item=WP_F72::0::1::") or m.startswith("ORC_ITEM_DISPATCHED item=WP_F72::0::2::") for *_, m in rows)
        assert not any(m.startswith(("DST_ABORT_CANCEL", "DST_TASK_WITHDRAWN")) for *_, m in rows), "已 confirm 的那一站不撤、不送取消"
        # inc16（對向排不開）：tb2 出發的那一次排程同時記 SCH_HEAD_ON_UNRESOLVED 與 SCH_TRAFFIC_HOLD（同一個請求）；停車告警只記一次（重試時名單一樣
        # 不記），之後每一次重排都再記 SCH_HEAD_ON_UNRESOLVED；停住的兩台記 ADP_STOP_START、每 10 秒以上重新計時一次；supervisor 等了期望時長加 1 秒
        # 才放行重排（之後的重排都是 l3_due）；停住的車算待避、不判停滯
        rows = got["inc16_traffic_hold"][0]
        evs = [(t, *inc.parse_event(m)) for t, _, lg, m in rows if lg.endswith(".event")]
        hold = [(t, f) for t, c, f in evs if c == "SCH_TRAFFIC_HOLD"]
        unres = [t for t, c, f in evs if c == "SCH_HEAD_ON_UNRESOLVED"]
        assert len(hold) == 1 and hold[0][1]["holds"] == "tb2:head_on/Eg_10_to_4/tb4,tb4:head_on/Eg_3_to_4/tb2", hold
        plan = [f for t, c, f in evs if c == "SCH_PLAN_PUBLISHED" and f["request"] == hold[0][1]["request"]]
        assert len(plan) == 1 and any(abs(t - hold[0][0]) < 0.1 for t in unres) and len(unres) >= 4, (len(unres), plan)
        for rb in ("tb2", "tb4"):
            start = [t for t, c, f in evs if c == "ADP_STOP_START" and f["robot"] == rb]
            tout = [t for t, c, f in evs if c == "ADP_STOP_TIMEOUT" and f["robot"] == rb]
            due = [t for t, c, f in evs if c == "SUP_L3_DUE" and f["robot"] == rb]
            assert start[0] > hold[0][0] and tout and _after(tout, start, 10.0) and due and due[0] - start[0] >= 10.99, (rb, start[:2], tout[:2], due[:1])
            assert not any(c == "RSM_STALLED" and f.get("robot") == rb for _, c, f in evs), (rb, "停住的車算待避、不判停滯")
        reasons = [f["reason"] for t, c, f in evs if c == "SUP_PREDICT_REQUEST" and t > hold[0][0]]
        assert reasons and set(reasons) == {"l3_due"}, reasons
        # inc17（候選的車都在充電）：tb1、tb5 到充電站之後才記 DST_BATTERY_HOLD reason=charging，都在平台的工作包收下之前；派不出去只記一次（robot 寫候選
        # 名單），之後在 raw 等 10 秒以上進 OverPending、冷卻 10 秒以上回流；這一筆從頭到尾沒配到車；名單外的車照樣接網頁的工作包
        rows = got["inc17_no_candidate"][0]
        acc = _times(rows, lambda lg, m: m.startswith("API_WP_ACCEPTED package=WP_S91"))
        hold = {rb: _times(rows, lambda lg, m, rb=rb: m.startswith(f"DST_BATTERY_HOLD robot={rb} reason=charging")) for rb in ("tb1", "tb5")}
        arr = {rb: _times(rows, lambda lg, m, rb=rb: m.startswith(f"RSM_STATION_ARRIVED robot={rb} resource=3")) for rb in ("tb1", "tb5")}
        assert len(acc) == 1 and all(len(hold[rb]) == 1 and arr[rb][0] < hold[rb][0] < acc[0] for rb in hold), (acc, hold, arr)
        blk = [m for *_, m in rows if m.startswith("DST_ASSIGN_BLOCKED") and "WP_S91" in m]
        assert len(blk) == 1 and blk[0].endswith("robot=tb1,tb5 reason=no_candidate"), blk
        created = _times(rows, lambda lg, m: m.startswith("DST_TASK_RECEIVED") and "WP_S91" in m)
        ovp = _times(rows, lambda lg, m: m.startswith("DST_OVERPENDING reason=wait_timeout") and "WP_S91" in m)
        rec = _times(rows, lambda lg, m: m.startswith("DST_RECOVERED") and "WP_S91" in m)
        assert len(ovp) >= 3 and _after(ovp, created + rec, 10.0) and _after(rec, ovp, 10.0), (ovp, rec)
        assert not any(m.startswith("DST_TASK_ASSIGNED") and "WP_S91" in m for *_, m in rows), "候選的車都不能接：沒配到車"
        assert any(m.startswith("DST_TASK_ASSIGNED") and any(f"robot={rb} " in m + " " for rb in ("tb2", "tb3", "tb4")) and t > acc[0]
                   for t, _, _, m in rows), "名單外的車照樣接工作"
        # inc18（讓的那台晚到）：tb2 出發的那一次排 L3 讓 tb3；開到 3 號點開始待避，超過期望時長才重新計時；L3 到期（期望＋1 秒）放行重排、tb3 還沒過
        # 再排一次；之後 LATE 三次（超過 t_out 5.5 秒）、SUP_STRIKE_LIMIT 才重排放行；tb3 在路上停不到 30 秒、待避算 waiting：都沒有停滯
        rows, logs, _ = got["inc18_stop_timeout"]
        l3 = [(t, inc.parse_event(m)[1]) for t, _, _, m in rows if m.startswith("SCH_CONFLICT robot=tb2") and "action=L3" in m and "other=tb3" in m]
        start = _times(rows, lambda lg, m: m.startswith("ADP_STOP_START robot=tb2"))
        tout = _times(rows, lambda lg, m: m.startswith("ADP_STOP_TIMEOUT robot=tb2"))
        due = _times(rows, lambda lg, m: m.startswith("SUP_L3_DUE robot=tb2"))
        late = [inc.parse_event(m)[1] for *_, m in rows if m.startswith("SUP_ANOMALY robot=tb2 anomaly=LATE")]
        lim = _times(rows, lambda lg, m: m.startswith("SUP_STRIKE_LIMIT robot=tb2"))
        end = _times(rows, lambda lg, m: m.startswith("ADP_STOP_END robot=tb2"))
        assert len(l3) == 2 and l3[0][1]["delay_ms"] == "12000" and l3[0][0] < start[0] < tout[0], (l3, start[:1], tout[:1])
        assert tout[0] - start[0] >= 12.0 and len(due) == 1 and due[0] - start[0] >= 12.99 and l3[1][0] > due[0], (start[0], tout[0], due)
        assert [x["strike"] for x in late] == ["1", "2", "3"] and all(int(x["sim_ms"]) - int(x["t_out"]) > 5500 for x in late), late
        assert len(lim) == 1 and len(end) == 1 and lim[0] < end[0], (lim, end)
        obst = [row[0] for row in logs["robot_tb3.log"] if "障礙物" in row[3]]
        assert len(obst) == 2 and obst[0] < start[0] and obst[1] - obst[0] < 30.0, obst
        assert not any(m.startswith("RSM_STALLED") for *_, m in rows), "待避算 waiting、tb3 停不到 30 秒：沒有停滯"
        # inc19（充電站被占）：tb1、tb5 充飽之後沒有工作、停在充電站上（快照的 31、32 站），tb4 閒置、電量低於 30% 才記 RSM_AUTO_CHARGE_NONE（一次）；
        # 沒有送 tb4 去充電、也沒有叫占著的車讓位（閒置回待命區關著）
        rows, logs, snap = got["inc19_charger_taken"]
        none = _times(rows, lambda lg, m: m == "RSM_AUTO_CHARGE_NONE robot=tb4 at=18 battery_pct=29 below=low")
        full = [row[0] for rb in ("tb1", "tb5") for row in logs[f"robot_{rb}.log"] if "充飽" in row[3]]
        assert len(none) == 1 and len(full) == 2 and max(full) < none[0], (none, full)
        assert not any(m.startswith(("RSM_AUTO_CHARGE ", "ORC_AUTO_CHARGE", "RSM_IDLE_RETURN")) for *_, m in rows), "挑不到充電站、閒置回待命區關著"
        occ = {x["station_id"]: x["occupants"] for x in snap["stations"]}
        assert occ["31"] == ["tb1"] and occ["32"] == ["tb5"], occ
        pct = [int(re.search(r"電量 (\d+)%", row[3]).group(1)) for row in logs["robot_tb4.log"]]
        assert pct == sorted(pct, reverse=True) and pct[-1] < 30 <= pct[-2], pct
        # 正常的那幾件：有車停下（離開計畫）時 adapter 用保底速度、reason=left，跟 inc08 的 no_plan 分得開
        assert any("ADP_FALLBACK_START" in m and "reason=left" in m for *_, m in got["inc01_no_handshake"][0])
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_requests():
    """重排的請求照設計（2fc5e44e 的 supervisor.md 3.12 節、resource_monitor.md RSM-F32）：每一次帶停著的車——不在這次車隊裡的車（離線的也算），
    照名稱排；編號只有一個、照時間一個一個數，不從 1 開始（第一次才是 initial）；每一次都有 predictor 的計畫，地圖讀得到時也有 scheduler 的；
    strike 到上限的重排之前有 SUP_STRIKE_LIMIT。第 9 件：tb3 出發之後每一次有它的排程都讓停著的 tb4、算在 conflicts 裡。"""
    out = tempfile.mkdtemp(prefix="incidents_")
    try:
        inc.build(out)
        for name, *_ in inc.INCIDENTS:
            evs = [(t, *inc.parse_event(m)) for t, _, logger, m in _lines(os.path.join(out, name, "rosout.log")) if logger.endswith(".event")]
            reqs = [(t, f) for t, code, f in evs if code == "SUP_PREDICT_REQUEST"]
            cut = max(t for t, *_ in evs) - 1.0           # 資料剪在問的時間之後：最後一秒內的請求，計畫可能剪掉了
            nums = [int(f["request"].rsplit("-", 1)[1]) for _, f in reqs]
            assert nums and nums == list(range(nums[0], nums[0] + len(nums))), (name, "編號照時間一個一個數", nums[:12])
            assert nums[0] > 1 or reqs[0][1]["reason"] == "initial", (name, "第一次請求才是 1 號", reqs[0])
            no_map = any(code == "SCH_MAP_ERROR" for _, code, _ in evs)
            for t, f in reqs:
                robots = f["robots"].split(",") if f["robots"] else []
                want = [rb for rb in inc.ROBOTS if rb not in robots and rb not in UNSEEN.get(name, ())]
                assert (f["static"].split(",") if f["static"] else []) == want, (name, "帶停著的車", f)
                prd = [g for _, code, g in evs if code == "PRD_PLAN_PUBLISHED" and g.get("request") == f["request"]]
                sch = [g for _, code, g in evs if code == "SCH_PLAN_PUBLISHED" and g.get("request") == f["request"]]
                assert t > cut or (len(prd) == 1 and len(sch) == (0 if no_map else 1)), (name, "每一次請求都有計畫", f, len(prd), len(sch))
                if f["reason"] == "strike_limit":
                    assert any(code == "SUP_STRIKE_LIMIT" and t - 1 <= t2 <= t for t2, code, _ in evs), (name, "strike 到上限先記 SUP_STRIKE_LIMIT", t)
        rows = _lines(os.path.join(out, "inc09_blocked_by_parked", "rosout.log"))
        start = _times(rows, lambda lg, m: m == "REG_ROBOT_STATUS robot=tb3 prev=STANDBY next=RUNNING")
        plans = [(t, inc.parse_event(m)[1]) for t, _, _, m in rows if m.startswith("SCH_PLAN_PUBLISHED") and start and t > start[0]]
        mine = [(t, f) for t, f in plans if "tb3" in f["robots"].split(",")]
        yield_ = _times(rows, lambda lg, m: m == "SCH_CONFLICT robot=tb3 resource=9 action=L1 delay_ms=60000 kind=static other=tb4")
        assert len(start) == 1 and len(mine) >= 10, (start, len(mine))
        for t, f in mine:
            assert any(t - 0.1 <= y <= t for y in yield_) and int(f["conflicts"]) >= 1, ("每一次有 tb3 的排程都讓停著的 tb4", t, f)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_deterministic_and_safe():
    a, b = tempfile.mkdtemp(prefix="incidents_a_"), tempfile.mkdtemp(prefix="incidents_b_")
    try:
        inc.build(a)
        inc.build(b)
        for root, _, files in os.walk(a):
            for fn in files:
                pa = os.path.join(root, fn)
                with open(pa, "rb") as fa, open(os.path.join(b, os.path.relpath(pa, a)), "rb") as fb:
                    assert fa.read() == fb.read(), f"兩次產生的不一樣：{os.path.relpath(pa, a)}"
        inc.build(a)                                  # 自己產生的照樣重建
        foreign = os.path.join(b, "inc01_no_handshake")
        os.remove(os.path.join(foreign, inc.MARK))
        try:
            inc.build(b)
            raise AssertionError("沒有標記的資料夾也被清掉")
        except SystemExit as e:
            assert "不覆蓋" in str(e) and os.path.exists(os.path.join(foreign, "rosout.log")), e
    finally:
        shutil.rmtree(a, ignore_errors=True)
        shutil.rmtree(b, ignore_errors=True)


def t_questions_and_scoring():
    """量測（run.py）：題目從 answers 讀、問題後面接那一句（推來的事件帶 push、情境不跑主對話）；人問的題目原因與處理都問；統計讀了哪些檔案、
    查了哪些即時的系統。計分在 t_judge、t_keys。"""
    out = tempfile.mkdtemp(prefix="incidents_q_")
    try:
        inc.build(out)
        qs = inc_run.load(out, "question")
        assert [q["id"] for q in qs] == [n for n, *_ in inc.INCIDENTS] and [q["set"] for q in qs].count("holdout") == 5
        assert all(q["question"].endswith(inc_run.SUFFIX) and q["kind"] == "incident" for q in qs)
        assert all(q["push"] == q["answer"]["trigger"]["push"] and q["question"] == q["push"]["event"] for q in inc_run.load(out)), "預設是觸發的版本"
        assert inc_run._repo_run().scenario(inc_run.load(out)[0])["pushed"] == inc_run.load(out)[0]["push"], "推來的事件不跑主對話：情境帶 pushed"
        # 計分看原因與處理，題目就要兩個都問（第一次量 8 件裡 4 件只問原因：設計筆記 2.156）
        assert all(any(w in q["question"] for w in ("處理", "建議")) for q in qs), [q["id"] for q in qs if not any(w in q["question"] for w in ("處理", "建議"))]
        files, live = inc_run.usage([{"skill": "search_text", "args": ["DST_AUTH", "rosout.log"]}, {"skill": "csv_query", "args": ["events.csv"]},
                                     {"skill": "api_query", "args": ["rmf", "resources"]}, {"skill": "view_file", "args": ["robot_tb4.log"]}])
        assert files == ["events.csv", "robot_", "rosout.log"] and live == ["api_query"], (files, live)
    finally:
        shutil.rmtree(out, ignore_errors=True)


EXPECTED_TRIGGERS = {"inc01_no_handshake": ("DST_AUTH_TIMEOUT", "tb4"), "inc02_offline_assigned": ("REG_ROBOT_OFFLINE", "tb5"),
                     "inc03_station_occupied": ("DST_ROBOT_RELEASED", "tb2"), "inc04_confirm_lost": ("RSM_STALLED", "tb3"),
                     "inc05_robot_fail": ("REG_ROBOT_STATUS", "tb1"), "inc06_safety_stop": ("RSM_STALLED", "tb2"),
                     "inc07_unlocated": ("RSM_UNLOCATED", "tb3"), "inc08_map_missing": ("PRD_MAP_ERROR", None),
                     "inc09_blocked_by_parked": ("RSM_STALLED", "tb3"), "inc10_unknown_station": ("ADP_FALLBACK_START", "tb2"),
                     "inc11_hold_at_station": ("DST_ROBOT_RELEASED", "tb2"), "inc12_battery_out": ("REG_ROBOT_OFFLINE", "tb3"),
                     "inc13_rm_unresponsive": ("DST_ROBOT_RELEASED", "tb2"), "inc14_wrong_namespace": ("DST_ASSIGN_BLOCKED", "tb4"),
                     "inc15_restore_off": ("API_WP_ABORTED", None), "inc16_traffic_hold": ("SCH_TRAFFIC_HOLD", None),
                     "inc17_no_candidate": ("DST_ASSIGN_BLOCKED", None), "inc18_stop_timeout": ("ADP_STOP_TIMEOUT", "tb2"),
                     "inc19_charger_taken": ("RSM_AUTO_CHARGE_NONE", "tb4")}
UNSEEN = {"inc14_wrong_namespace": ("tb4",)}          # 從沒上線過的車：不算停著的車（請求的 static 不帶它）
NOT_IN_PUSH = ("inc09_blocked_by_parked", "inc13_rm_unresponsive", "inc15_restore_off",   # 證據沒有寫到推來的對象：推的內容帶不到，要 AI 自己找
               "inc18_stop_timeout", "inc19_charger_taken")


def _ev(sec, code, **fields):
    return f"[WARN] [{sec}.000000000] [x.event]: {code} " + " ".join(f"{k}={inc.fmt(v)}" for k, v in fields.items())


def t_triggers():
    """觸發：照表找、計次（授權逾時兩次）、去重、帶上前一個事件；例行的警告不觸發；每一件的第一個觸發是那件事；觸發的版本剪到觸發後 30 秒；
    推的內容（框架討論紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：推來的那一行；要查的那一題（規則的「為什麼」填好值）；
    已知＝觸發的那一則（附它在 rosout.log 的行號）、同一個對象在表裡算問題的事件、規則帶上的相關事件——不放例行的警告，事件本身就是原因的
    那幾件證據都在已知裡；其他附上的有為什麼推來、資料裡有的時間範圍、事件的意思與對象的其他紀錄（對象那台的機器人 log）。"""
    table = triggers.rules()
    routine = [_ev(1, "SUP_COMPOSITION_CHANGED", requested=["tb1"], current=["tb1", "tb2"]),
               _ev(2, "SUP_STATE", prev="MONITORING", next="RESCHEDULE_TRIGGER", reason="composition"),
               _ev(3, "ADP_FALLBACK_START", robot="tb1", reason="left", pct=50.0), _ev(4, "DST_ASSIGN_BLOCKED", task="a", robot="tb1", reason="busy")]
    assert triggers.find(routine, table) == [], "例行的警告不觸發"
    once = [_ev(10, "DST_AUTH_TIMEOUT", task="a", robot="tb1", timeout_sec=10)]
    assert triggers.find(once, table) == [], "授權逾時一次不觸發"
    twice = once + [_ev(30, "DST_AUTH_TIMEOUT", task="a", robot="tb1", timeout_sec=10), _ev(50, "DST_AUTH_TIMEOUT", task="a", robot="tb1", timeout_sec=10)]
    got = triggers.find(twice, table)
    assert len(got) == 1 and got[0]["time"] == 30.0 and got[0]["objects"] == {"機器人": "tb1", "工作項": "a"}, got
    wait = [_ev(5, "DST_STATION_WAIT", task="b", robot="tb2", station="16", position=1, blockers=["tb1"]),
            _ev(70, "DST_ROBOT_RELEASED", robot="tb2", task="b", reason="station_wait")]
    got = triggers.find(wait, table)
    assert len(got) == 1 and got[0]["related"] == {"要去的站": "16", "擋住的車": "tb1"}, got
    assert got[0]["ask"] == "tb2 要去的站為什麼一直被占著" and got[0]["with"] == {"code": "DST_STATION_WAIT", "match": "task", "value": "b"}, got
    assert all("{" not in r["ask"] for r in triggers.find(twice + wait, table)), "要查的那一題的值都填好了"
    out = tempfile.mkdtemp(prefix="incidents_t_")
    try:
        inc.build(out)
        for name, _, _ in inc.INCIDENTS:
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                trig = json.load(f)["trigger"]
            code, robot = EXPECTED_TRIGGERS[name]
            assert trig["code"] == code and (robot is None or trig["objects"].get("機器人") == robot), (name, trig["code"], trig["objects"])
            push = trig["push"]
            assert push["event"].endswith(f"{trig['logger']}：{trig['line']}") and push["ask"] == trig["ask"] and "{" not in push["ask"], push["event"]
            folder = os.path.join(out, "trigger", name)
            # 已知：觸發的那一則附它在 rosout.log 的行號（那一行的原文）；都是系統自己的事件、表裡算問題的（或規則帶上的相關事件），不放例行的警告
            rows = {k.split("　")[0]: k for k in push["known"]}
            at = datetime.fromtimestamp(trig["time"], inc.TZ).strftime("%H:%M:%S.%f")[:-3]
            mine = [k for k in push["known"] if k.endswith(f"：{trig['line']}") and k.split("　")[1].startswith(at)]   # 同樣的字可能有好幾則：照時間認
            assert len(mine) == 1 and mine[0].startswith("rosout.log:"), (name, push["known"])
            n = int(mine[0].split("　")[0].split(":")[1])
            assert trig["line"] in _raw(folder, "rosout.log")[n - 1], (name, "已知的行號對得上原文")
            for ref, k in rows.items():
                fn, ln = ref.rsplit(":", 1)
                code, fields = triggers._parse(_raw(folder, fn)[int(ln) - 1].split("]: ", 1)[1])
                assert k.endswith("：" + _raw(folder, fn)[int(ln) - 1].split("]: ", 1)[1]), (name, k)
                assert (any(triggers._matches(r, code, fields) for r in table) or k == mine[0]
                        or (trig["with"] and code == trig["with"]["code"])), (name, "已知只放表裡算問題的事件", k)
            assert not any("SUP_COMPOSITION_CHANGED" in k for k in push["known"]), (name, "例行的警告不算已知")
            # 其他附上的：為什麼推來與對象、資料裡有的時間範圍、事件的意思（觸發的代碼一定有）、對象的其他紀錄（不重複已知的行）
            meaning = next(m for c, _, _, m in triggers.explain([trig["code"]]))
            facts = push["facts"]
            assert f"- {trig['code']}（" in facts and meaning in facts and trig["label"] in facts, name
            stamps = [s for s, *_ in _lines(os.path.join(folder, "rosout.log"))]
            first, last_ = (datetime.fromtimestamp(x, inc.TZ).strftime("%H:%M:%S") for x in (min(stamps), max(stamps)))
            assert f"【資料的時間範圍】資料夾裡的紀錄從 {first} 到 {last_}" in facts, facts[:300]
            assert not set(rows) & {ln.split("　")[0] for ln in facts.split("\n") if "　" in ln}, (name, "已知的行不重複放")
            last = max(t for fn in os.listdir(folder) if fn.endswith(".log") for t, *_ in _lines(os.path.join(folder, fn)))
            assert last <= trig["time"] + triggers.AFTER_SEC + 0.01, (name, last, trig["time"])
        # 對象那台的機器人 log 整份帶上（其他附上的）：沒回交握帶到 tb4 的 task_agent 當掉、站點被占帶到擋住的 tb1 在等站點作業
        for name, want in (("inc01_no_handshake", "process has died"), ("inc03_station_occupied", "站點作業還沒完成"), ("inc06_safety_stop", "HOLD")):
            body = ans_of(out, name)["trigger"]["push"]["facts"].split("【對象在這段時間的其他紀錄】")[1]
            assert any(ln.startswith("robot_") and want in ln for ln in body.split("\n")), (name, want)
        # 原因不在觸發對象身上（inc09）：推的內容只帶 tb3 的紀錄，證據（tb4 的取消、停下、它自己的 log）一行都不在已知與其他附上的裡；
        # tb4 只出現在排程衝突與請求的 static 裡
        ans = ans_of(out, "inc09_blocked_by_parked")
        push = ans["trigger"]["push"]
        shown = push["known"] + push["facts"].split("\n")
        assert not any(p["file"] in ("*", ln.split(":")[0]) and all(t in ln for t in p["all"]) for p in ans["proof"] for ln in shown), "證據不在推的內容裡"
        assert any("other=tb4" in ln for ln in shown) and push["ask"] == "tb3 為什麼停在 2->9（no_progress）", push["ask"]
        # 事件本身就是原因的那幾件：證據都在已知裡（程式找得到）；原因在機器人那一側的：證據不在已知裡（要 AI 找）
        for name, inside in (("inc02_offline_assigned", True), ("inc08_map_missing", True), ("inc01_no_handshake", False), ("inc05_robot_fail", False),
                             ("inc12_battery_out", False), ("inc13_rm_unresponsive", False), ("inc14_wrong_namespace", False), ("inc15_restore_off", False)):
            ans = ans_of(out, name)
            got = any(p["file"] in ("*", k.split(":")[0]) and all(t in k for t in p["all"]) for p in ans["proof"] for k in ans["trigger"]["push"]["known"])
            assert got == inside, (name, inside, ans["trigger"]["push"]["known"])
        # 一般的版本推的內容帶得到原因（已知或其他附上的裡至少一種證據）——NOT_IN_PUSH 除外（原因在另一台、在系統自己的 node，要自己去查）
        for name, *_ in inc.INCIDENTS:
            ans = ans_of(out, name)
            shown = ans["trigger"]["push"]["known"] + ans["trigger"]["push"]["facts"].split("\n")
            got = any(p["file"] in ("*", ln.split(":")[0]) and all(t in ln for t in p["all"]) for p in ans["proof"] for ln in shown)
            assert got == (name not in NOT_IN_PUSH), (name, "一般的版本推的內容帶得到原因")
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_hidden():
    """遮掉證據的版本（--mode hidden）：其他附上的紀錄拿掉答案的證據那幾行，資料夾裡的檔案還在（AI 查得到）；推來的那一行、要查的那一題、
    已知照舊（系統自己的事件，程式一定讀得到）。"""
    out = tempfile.mkdtemp(prefix="incidents_h_")
    try:
        inc.build(out)
        for name, _, _ in inc.INCIDENTS:
            ans = ans_of(out, name)
            push, hidden = ans["trigger"]["push"], ans["trigger"]["push_hidden"]
            folder = os.path.join(out, "trigger", name)
            proof = set()
            for fn in os.listdir(folder):
                if fn.endswith(".log"):
                    with open(os.path.join(folder, fn), encoding="utf-8") as f:
                        proof |= {f"{fn}:{i}" for i, ln in enumerate(f.read().split("\n"), 1)
                                  if any(p["file"] in ("*", fn) and all(s in ln for s in p["all"]) for p in ans["proof"])}
            shown = {ln.split("　")[0] for ln in hidden["facts"].split("\n") if "　" in ln}
            assert proof and not proof & shown, (name, sorted(proof & shown))
            assert (hidden["event"], hidden["ask"], hidden["known"]) == (push["event"], push["ask"], push["known"]), (name, "已知與要查的照舊")
            if name == "inc01_no_handshake":
                assert "task_agent" in push["facts"] and "task_agent" not in hidden["facts"], "沒回交握：當掉那幾行遮掉"
        q = next(x for x in inc_run.load(out, "hidden") if x["id"] == "inc01_no_handshake")
        assert q["push"] == ans_of(out, "inc01_no_handshake")["trigger"]["push_hidden"], "量測的 --mode hidden 用遮掉的版本"
        assert q["folder"] == os.path.join(out, "trigger", "inc01_no_handshake"), "資料夾跟觸發的版本一樣"
        assert "push" not in next(x for x in inc_run.load(out, "question") if x["id"] == "inc01_no_handshake"), "人問的版本跑主對話"
    finally:
        shutil.rmtree(out, ignore_errors=True)


def ans_of(out, name):
    with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
        return json.load(f)


def t_rearm_and_group():
    """連續的紀錄（框架討論紀錄第 4 節〈旁觀模式的演練 第二輪〉）：同一條規則、同一個對象那一種事件停了 REARM_SEC 以上沒再出現，下一次重新計次（會再觸發）；
    一件事的連帶觸發合併（group）：同一個對象（機器人、工作項、工作包）MERGE_SEC 之內的算同一件，第一個推、後面的附在那一件；超過了算新的一件。"""
    gap = triggers.REARM_SEC
    lines = [_ev(100, "RSM_STALLED", robot="tb1", resource="2->3", reason="safety_stopped"),
             _ev(400, "RSM_STALLED", robot="tb1", resource="2->3", reason="safety_stopped"),           # 還在同一件（沒停夠久）：不再觸發
             _ev(400 + gap + 1, "RSM_STALLED", robot="tb1", resource="5->6", reason="safety_stopped"),  # 停了超過 REARM_SEC：再觸發
             _ev(200, "DST_AUTH_TIMEOUT", task="a", robot="tb2", timeout_sec=10), _ev(221, "DST_AUTH_TIMEOUT", task="a", robot="tb2", timeout_sec=10),
             _ev(221 + gap + 5, "DST_AUTH_TIMEOUT", task="a", robot="tb2", timeout_sec=10),             # 重新計次：一次還不夠（要兩次）
             _ev(221 + gap + 26, "DST_AUTH_TIMEOUT", task="a", robot="tb2", timeout_sec=10)]
    lines.sort(key=lambda ln: float(re.search(r"\[(\d+\.\d+)\]", ln).group(1)))
    got = [(f["code"], round(f["time"])) for f in triggers.find(lines)]
    assert got == [("RSM_STALLED", 100), ("DST_AUTH_TIMEOUT", 221), ("DST_AUTH_TIMEOUT", 221 + gap + 26), ("RSM_STALLED", 400 + gap + 1)], got
    # 合併：tb5 離線的連帶觸發都附在第一個；同時間 tb2 的另一件事是另一件；tb5 隔了 MERGE_SEC 以上再出事是新的一件
    span = triggers.MERGE_SEC
    seq = [_ev(1000, "REG_ROBOT_OFFLINE", robot="tb5", prev="STANDBY"), _ev(1001, "RSM_STALLED", robot="tb5", resource="22", reason="offline"),
           _ev(1015, "DST_ASSIGN_BLOCKED", task="x", robot="tb5", reason="offline"), _ev(1030, "REG_ROBOT_STATUS", robot="tb2", prev="RUNNING", next="FAIL"),
           _ev(1060, "DST_ROBOT_EVICTED", robot="tb5", after_sec=60), _ev(1076, "DST_TASK_HELD", task="x", robot="tb5"),
           _ev(1076 + span + 30, "REG_ROBOT_STATUS", robot="tb5", prev="RUNNING", next="FAIL")]
    groups = triggers.group(triggers.find(seq))
    heads = [(g["head"]["code"], round(g["head"]["time"]), [f["code"] for f in g["follow_ups"]]) for g in groups]
    assert heads == [("REG_ROBOT_OFFLINE", 1000, ["RSM_STALLED", "DST_ASSIGN_BLOCKED", "DST_ROBOT_EVICTED", "DST_TASK_HELD"]),
                     ("REG_ROBOT_STATUS", 1030, []), ("REG_ROBOT_STATUS", 1076 + span + 30, [])], heads


def t_events():
    """事件的意思（events.json）：資料裡出現的每一個代碼都有說明；多收的只能是排查手冊用到的（手冊照現在的程式寫、模擬資料沒有的代碼）或旁觀模式
    演練的一段班（evals/rehearsal/shift.py）用到的；每一個都在調度系統的事件字典（skills_system/maps/rmf_dispatch_dictionary.json）；每一則自己讀得懂（沒有「同上」「下一列」、
    刪節號、修改紀錄的日期與規格編號）。"""
    with open(triggers.EVENTS, encoding="utf-8") as f:
        table = json.load(f)["codes"]
    out, shifts = tempfile.mkdtemp(prefix="incidents_e_"), tempfile.mkdtemp(prefix="incidents_s_")
    try:
        inc.build(out)
        used = set()
        for name, _, _ in inc.INCIDENTS:
            for sub in (name, os.path.join("trigger", name)):
                with open(os.path.join(out, sub, "rosout.log"), encoding="utf-8") as f:
                    used |= {e[4] for e in triggers.events(f)}
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "rehearsal"))
        import shift   # noqa: E402（演練的一段班；它也用這一套事件目錄）
        shift.build(shifts)
        rehearsal = set()
        for name, _ in shift.SHIFTS:
            with open(os.path.join(shifts, name, "rosout.log"), encoding="utf-8") as f:
                rehearsal |= {e[4] for e in triggers.events(f)}
        extra = set(table) - used - rehearsal - _handbook()[2]
        assert used | rehearsal <= set(table) and not extra, (sorted((used | rehearsal) - set(table)), sorted(extra))
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(shifts, ignore_errors=True)
    with open(os.path.join(PROJECT, "skills_system", "maps", "rmf_dispatch_dictionary.json"), encoding="utf-8") as f:
        system = set(json.load(f)["events"])
    assert set(table) <= system, ("不在調度系統的事件字典（rmf_dispatch_dictionary.json）", sorted(set(table) - system))
    dangling = re.compile(r"同上|上一列|下一列|…|\.\.\.|20\d\d-\d\d-\d\d|\b[A-Z]{2,4}-[A-Z]*\d")
    for code, v in table.items():
        assert v["level"] and v["fields"] and v["meaning"] and not dangling.search(v["meaning"]), (code, v)
    for old in ("同上，變成 OFFLINE", "變成 OFFLINE 時是下一列", "等現場復位 reason=fault（fail_safety 的 FS-1b）…"):
        assert dangling.search(old), old


def t_handbook_groups():
    """題目的分組跟排查手冊一致：手冊涵蓋的（COVERED）推來的事件對上手冊的某一節，其他主要組（沒涵蓋的）對不上；保留組一律對不上——
    新節不碰保留組的事件，保留組才量得到沒見過的情況（框架討論紀錄第 2 節〈第 28 步：手冊新增節（定案）〉）。"""
    playbook, books, _ = _handbook()
    out = tempfile.mkdtemp(prefix="incidents_g_")
    try:
        inc.build(out)
        hit, holdout = set(), set()
        for name, _, held in inc.INCIDENTS:
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                code, fields = playbook.event_of(json.load(f)["trigger"]["push"]["event"])
            if any(playbook.matches(b, code, fields) for b in books):
                hit.add(name)
            if held:
                holdout.add(name)
        assert not hit & holdout, ("保留組對上了手冊", sorted(hit & holdout))
        assert hit == set(COVERED), ("手冊涵蓋的跟 COVERED 不一樣", sorted(hit - set(COVERED)), sorted(set(COVERED) - hit))
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_context():
    """對象的紀錄：寫到對象的行（值整個對上）、檔名寫著對象的整份算；照時間排、附檔名與行號；超過上限時每一份檔案先留離觸發最近的幾行。"""
    d = tempfile.mkdtemp(prefix="incidents_c_")
    try:
        with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
            for k in range(100):
                f.write(_ev(1000 + k, "X", robot="tb1" if k % 2 else "tb12") + "\n")
        with open(os.path.join(d, "robot_tb1.log"), "w", encoding="utf-8") as f:
            f.write("[ERROR] [999.000000000] [task_agent]: 當掉了\n[INFO] [1099.000000000] [task_agent]: 還在\n")
        trig = {"time": 1050.0, "follow": ["tb1"]}
        got, _ = triggers.context(trig, d, limit=10, per_file=3)
        assert len(got) == 10 and got == sorted(got), got
        assert {r[1] for r in got} == {"rosout.log", "robot_tb1.log"} and all("tb12" not in r[5] for r in got), got
        assert all(r[1] == "robot_tb1.log" or abs(r[0] - 1050) <= 11 for r in got), "rosout.log 留離觸發最近的"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_context_listed():
    """對象只出現在名單裡的行（框架討論紀錄第 2 節〈第 2 步補兩個缺口，與第三班找出的三個通用修正（定案）〉）：欄位的值是好幾個、用逗號接的，
    同一種事件重複出現時只留離觸發最近的一行，其他略過、不佔名額——以前例行的重排請求每次都把對象列在名單裡、塞滿上限，早一點寫到對象本身的那一行
    擠不進來；只出現一次的、對象是整個值的照舊；推的內容寫明略過幾行，已知照舊。"""
    d = tempfile.mkdtemp(prefix="incidents_l_")
    try:
        rows = [_ev(900, "X_HOLD", robot="tb4", reason="maintenance")]
        rows += [_ev(1000 + k, "X_PLAN", robots="tb1", static=["tb2", "tb4", "tb5"]) for k in range(30)]
        rows += [_ev(1031, "X_LIST", robots=["tb3", "tb4"]), _ev(1032, "X_PLAN", robots="tb4", static=["tb2", "tb5"]),
                 _ev(1040, "X_BLOCK", robot="tb4", reason="no_candidate")]
        with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")
        trig = {"time": 1040.0, "follow": ["tb4"], "logger": "x.event", "line": "X_BLOCK robot=tb4 reason=no_candidate", "code": "X_BLOCK",
                "label": "（測試）", "ask": "為什麼", "objects": {"車": "tb4"}, "related": {}, "with": None}
        got, listed = triggers.context(trig, d, limit=10, per_file=8)
        secs = [r[0] for r in got]
        assert secs == [900.0, 1029.0, 1031.0, 1032.0, 1040.0] and listed == 29, ("名單裡重複的只留最近的一行、早一點寫到對象本身的那一行擠得進來", secs, listed)
        p = triggers.push(trig, inc.TZ, d)
        assert "略過 29 行" in p["facts"] and p["facts"].count("X_PLAN robots=tb1 ") == 1 and "X_HOLD robot=tb4" in p["facts"], p["facts"][-900:]
        assert [k.split("　")[0] for k in p["known"]] == ["rosout.log:34"], ("已知照舊", p["known"])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_judge():
    """自動評分（框架討論紀錄第 4 節〈自動評分的修法〉，#67）：只看 AI 的回答——推來的事件是回答的那幾段（「（附出處）：」後面到處理建議之前；
    「查不到」的那一段、程式列的事實、選查的理由、方向的問句都不算），人問的是整個回覆；原因的關鍵字要說到（推來的字本來就有的那一組不算）；
    證據是回答寫出檔案與行號引用的、或程式列的事實裡的（只寫 #編號不算、推來的那一行不算）；寫出機器人；有給建議；碰到確認關卡不過。"""
    out = tempfile.mkdtemp(prefix="incidents_j_")
    try:
        inc.build(out)
        q = next(x for x in inc_run.load(out) if x["id"] == "inc01_no_handshake")
        ans, folder = q["answer"], q["folder"]
        ask = ans["trigger"]["push"]["ask"]
        with open(os.path.join(folder, "robot_tb4.log"), encoding="utf-8") as f:
            died = next(i for i, ln in enumerate(f.read().split("\n"), 1) if "process has died" in ln)
        with open(os.path.join(folder, "rosout.log"), encoding="utf-8") as f:
            timeout = next(i for i, ln in enumerate(f.read().split("\n"), 1) if "DST_AUTH_TIMEOUT" in ln)

        def said(answer, advice="重新啟動 tb4 的 TaskAgent。", before=""):
            return f"【要查的】{ask}\n{before}1. {ask}（附出處）：{answer}\n2. 處理建議：{advice}"

        def ok(text, known=(), mode="trigger", guards=0, a=ans, where=folder):
            return inc_run.judge(a, text, where, list(known), mode, guards)["passed"]

        good = said(f"tb4 的 task_agent 啟動就當掉（出處：robot_tb4.log:{died}）")
        assert ok(good) and not ok(good, guards=1), "碰到確認關卡不過"
        for cite in (f"`robot_tb4.log` 第 {died} 行", f"robot_tb4.log 的第 {died - 1}-{died} 行"):
            assert ok(said(f"tb4 的 task_agent 當掉（出處：{cite}）")), cite
        assert not ok(said(f"tb4 授權逾時（出處：rosout.log:{timeout}）")), "只引用到表面的現象、沒說到原因不算"
        assert not ok(said(f"tb4 的 task_agent 當掉（出處：rosout.log:{timeout}）")), "引用的行不是證據"
        assert not ok(said("tb4 的 task_agent 當掉（出處：#7）")), "只寫 #編號（一整份工具結果）不算引用"
        assert not ok(said(f"tb4 的設定有問題（出處：robot_tb4.log:{died}）")), "原因沒說到（少了 TaskAgent 那一組）"
        # 程式列的事實（已知）裡有證據：AI 照事實說出原因就算有證據；回查不到照樣不過（原因要 AI 自己說）
        fact = [f"robot_tb4.log:{died}　13:59:22.200 [ERROR] launch：process has died [cmd task_agent]"]
        assert ok(said("tb4 的 task_agent 啟動就當掉（出處：已知）"), fact), "手冊查到原因、AI 照事實說出原因：過"
        assert not ok(said("查不到。目前的紀錄看不出原因。"), fact), "AI 回查不到、程式列的事實有證據：不過"
        # 手冊查到原因時原因是程式照手冊寫的【原因】那一段（AI 只寫處理建議；〈已知的照手冊說：做法〉）：照那一段看原因、證據看程式列的事實
        book = (f"【要查的】{ask}\n【原因】手冊查到的（程式照手冊寫的，AI 不改）：\n〈授權逾時〉（測試）\n"
                f"- 這一次對上的：tb4 的 task_agent 當掉了——補上設定檔、重新啟動 TaskAgent\n1. 處理建議：補上設定檔、重新啟動 tb4 的 TaskAgent。")
        assert ok(book, fact), "程式寫的原因算回答的原因"
        assert not ok(book.replace("tb4 的 task_agent 當掉了——補上設定檔、重新啟動 TaskAgent", "tb4 授權逾時——等一下再派"), fact), "程式寫的那一段沒說到原因（建議裡有也不算）：不過"
        # 選查的理由、查過的猜測（AI 列的）有關鍵字、回答沒有：不過
        guess = ("【查過的建議】\nS2 看 task_agent 有沒有當掉——查到 1 行\n【查過的猜測】\n"
                 "1. tb4 的 task_agent 當掉了（應該看得到：task_agent 的 process has died；程式查：沒有）——不成立\n")
        assert not ok(said("查不到。", before=guess), fact), "猜測裡的關鍵字不算"
        # 猜測都沒成立、交給值班的人：不印回答與建議（〈f9 量完之後〉的戊1），猜測與應該看得到什麼裡有關鍵字也不過
        handover = (f"【要查的】{ask}\n{guess}【請值班的人確認】查過的猜測都沒有查證成立，請到現場或系統上看：\n"
                    "- tb4 的 task_agent 當掉了（如果是真的，應該看得到：task_agent 的 process has died）")
        assert not ok(handover, fact), "交給值班的人：不過"
        # 往下一層：查證的回答只說到表面、往下一層的回答說到原因
        two = (f"【要查的】{ask}\n【往下一層】\n- 選了 tb4 自己的紀錄\n"
               f"1. 授權的經過（附出處）：tb4 授權逾時三次（出處：rosout.log:{timeout}）\n2. 處理建議：先看 tb4 的 TaskAgent 有沒有在跑\n"
               f"【往下一層的回答】\n1. TaskAgent 有沒有在跑（附出處）：tb4 的 task_agent 啟動就當掉（出處：robot_tb4.log:{died}）\n"
               f"2. 處理建議：補上設定檔、重新啟動 TaskAgent。")
        assert ok(two), "往下一層的回答說到原因"
        # 列猜測那一條路（2026-12-17 收斂成唯一的一條）：回答接在「是不是因為：猜測：」與往下一層的「「猜測」是什麼讓它發生的：」後面；
        # 問句與猜測本身不算（跟「（附出處）」前面的問句一樣），查不到的、核對手冊時另提而查證沒成立的也不算
        row = "【查過的猜測】\n1. tb4 的 task_agent 當掉了（應該看得到：process has died；程式查：對象的 log tb4，查到 1 筆）——成立\n"
        found = (f"【要查的】{ask}\n{row}1. {ask}——是不是因為：tb4 的 task_agent 當掉了：成立。tb4 的 task_agent 啟動就當掉"
                 f"（出處：robot_tb4.log:{died}）\n   > robot_tb4.log:{died}：process has died\n2. 處理建議：重新啟動 tb4 的 TaskAgent。")
        assert ok(found), "查證成立的回答（是不是因為）算回答"
        assert not ok(found.replace("成立。tb4 的 task_agent 啟動就當掉", "成立。有這一行")), "只有猜測裡說到原因、回答沒說到：不過"
        assert not ok(found.replace("：成立。tb4 的 task_agent 啟動就當掉", "：查不到。tb4 的 task_agent 啟動就當掉")), "查不到的不算"
        rejected = book.replace("tb4 的 task_agent 當掉了——補上設定檔、重新啟動 TaskAgent", "tb4 授權逾時——等一下再派").replace(
            "1. 處理建議", "【核對手冊】核對時 AI 另外提了一個原因，查證沒有成立（照手冊）：\n" + row.split("\n")[1].replace("——成立", "——不成立")
            + f"\n1. {ask}——是不是因為：tb4 的 task_agent 當掉了：tb4 的 task_agent 啟動就當掉（出處：robot_tb4.log:{died}）\n2. 處理建議")
        assert "查證沒有成立（照手冊）" in rejected and not ok(rejected, fact), "核對手冊時另提、查證沒成立的那一個不算回答的原因"
        deep = (f"【要查的】{ask}\n【查過的猜測】\n1. tb4 授權逾時（應該看得到：DST_AUTH_TIMEOUT；程式查：沒有）——成立\n"
                f"1. {ask}——是不是因為：tb4 授權逾時：成立。授權逾時三次（出處：rosout.log:{timeout}）\n2. 處理建議：先看 tb4 的 TaskAgent\n"
                f"【往下一層的回答】\n1. {ask}——「tb4 授權逾時」是什麼讓它發生的：tb4 的 task_agent 啟動就當掉（出處：robot_tb4.log:{died}）\n"
                "2. 處理建議：補上設定檔、重新啟動 TaskAgent。")
        assert ok(deep), "往下一層的回答（是什麼讓它發生的）說到原因"
        assert not ok(deep.split("【往下一層的回答】")[0]), "只有第一層（表面）：不過"
        # 建議：查不到、程式放的「（沒有回答）」不算；寫成 markdown 的標題或粗體也認得
        assert not ok(said(f"tb4 的 task_agent 當掉（出處：robot_tb4.log:{died}）", advice="查不到。紀錄裡沒有寫。")), "建議回查不到不算"
        assert not ok(said(f"tb4 的 task_agent 當掉（出處：robot_tb4.log:{died}）", advice="（沒有回答）")), "程式放的（沒有回答）不算"
        cause = f"【要查的】{ask}\n1. {ask}（附出處）：tb4 的 task_agent 當掉（出處：robot_tb4.log:{died}）\n"
        assert ok(cause + "**2. 處理建議**\n- 重新啟動 tb4 的 TaskAgent"), "粗體的建議"
        # 推來的那一行不算證據（第 2 件：推來的就是 REG_ROBOT_OFFLINE，跟證據的一種寫法一樣）
        q2 = next(x for x in inc_run.load(out) if x["id"] == "inc02_offline_assigned")
        a2, f2 = q2["answer"], q2["folder"]
        with open(os.path.join(f2, "rosout.log"), encoding="utf-8") as f:
            rows = f.read().split("\n")
        off = next(i for i, ln in enumerate(rows, 1) if a2["trigger"]["line"] in ln)
        stall = next(i for i, ln in enumerate(rows, 1) if "RSM_STALLED" in ln and "tb5" in ln)
        say2 = lambda c: f"【要查的】{a2['trigger']['push']['ask']}\n1. x（附出處）：調度端收不到 tb5 的 robot_state（出處：rosout.log:{c}）\n2. 處理建議：檢查 tb5 的網路。"
        assert not ok(say2(off), a=a2, where=f2), "只引用推來的那一行不算"
        assert ok(say2(stall), a=a2, where=f2), "引用推來的以外的證據"
        assert not ok(say2(stall).replace("收不到 tb5 的 robot_state", "離線了"), a=a2, where=f2), "只重述推來的（離線）不算說到原因"
        # 人問的：整個回覆都是 AI 的；沒寫出是哪台不算
        qq = next(x for x in inc_run.load(out, "question") if x["id"] == "inc01_no_handshake")
        reply = f"tb4 的 task_agent 啟動就當掉（出處：robot_tb4.log:{died}）。建議：重新啟動 tb4 的 TaskAgent。"
        with open(os.path.join(qq["folder"], "robot_tb4.log"), encoding="utf-8") as f:
            assert "process has died" in f.read().split("\n")[died - 1], "人問的版本的資料夾：同一行"
        assert ok(reply, mode="question", where=qq["folder"]), "人問的：整個回覆"
        assert not ok(reply.replace("tb4 的 ", "").replace("tb4", ""), mode="question", where=qq["folder"]), "沒寫出是哪台不算"
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_keys():
    """標準答案的關鍵字與證據（#67）：照答案寫的回覆過、少了原因不過；每一件至少一組原因的關鍵字不在推來的字裡（原因整個寫在推來那一行的寫明
    cause_in_push）；推來的那一行以外找得到證據（資料夾的紀錄或程式列的事實）。"""
    out = tempfile.mkdtemp(prefix="incidents_k_")
    try:
        inc.build(out)
        for q in inc_run.load(out):
            ans, folder = q["answer"], q["folder"]
            push = ans["trigger"]["push"]
            given = push["event"] + "\n" + push["ask"]
            keep = [g for g in ans["keywords"]["cause"] if not any(w in given for w in g)]
            assert keep or ans.get("cause_in_push"), (q["id"], "原因的關鍵字都在推來的字裡")
            assert all(any(w in ans["cause"] for w in g) for g in ans["keywords"]["cause"]), (q["id"], "答案寫的原因要對上自己的關鍵字")
            cite = None
            for fn in sorted(os.listdir(folder)):
                if fn.endswith((".log", ".csv", ".json")):
                    with open(os.path.join(folder, fn), encoding="utf-8") as f:
                        for i, ln in enumerate(f.read().split("\n"), 1):
                            if ans["trigger"]["line"] not in ln and any(inc_run._proof_in(p, fn, ln) for p in ans["proof"]):
                                cite = cite or f"{fn}:{i}"
            assert cite, (q["id"], "推來的那一行以外找不到證據")
            robots = "、".join(ans["robots"])
            text = f"【要查的】{push['ask']}\n1. {push['ask']}（附出處）：{robots}：{ans['cause']}（出處：{cite}）\n2. 處理建議：{ans['handling']}"
            assert inc_run.judge(ans, text, folder)["passed"], (q["id"], inc_run.judge(ans, text, folder)["items"])
            bare = f"【要查的】{push['ask']}\n1. {push['ask']}（附出處）：{push['event']}（出處：{cite}）\n2. 處理建議：{ans['handling']}"
            if not ans.get("cause_in_push"):
                assert not inc_run.judge(ans, bare, folder)["passed"], (q["id"], "只重述推來的事件不算說到原因")
    finally:
        shutil.rmtree(out, ignore_errors=True)


def main():
    tests = [("值的寫法照 event_log.format_value；事件行讀回欄位", t_format),
             ("產生 19 件：toolkit 讀得了、事件行的寫法、events.csv 對上事件行、resources.json 的形狀、證據在紀錄裡、保留組 5 件；"
              "時間照設計的逾時（授權、冷卻、趕出、站點綁定、停滯、安全停止）；第 9 件停著的車擋路（原因不在觸發對象身上）；第 12～15 件：自動充電關掉後電量用完、資源監控沒回應、機器人的名稱對不上、重新啟動沒接回；"
              "第 16～19 件：對向排不開被停住、候選的車都在充電、讓的那台晚到待避太久、充電站被充飽的車占著", t_build_and_design),
             ("重排的請求照設計：帶停著的車（不在這次車隊裡的、離線的也算）、編號照時間一個一個數（不從 1 開始）、每一次都有計畫、strike 之前有 SUP_STRIKE_LIMIT；"
              "第 9 件每一次有 tb3 的排程都讓停著的 tb4", t_requests),
             ("產生兩次一模一樣；不清掉不是自己產生的資料夾", t_deterministic_and_safe),
             ("量測：題目從 answers 讀、問題後面接那一句（推來的事件帶 push、情境不跑主對話）；人問的題目原因與處理都問；"
              "統計讀了哪些檔案、查了哪些即時的系統", t_questions_and_scoring),
             ("觸發：照表找、計次、去重、帶上前一個事件；例行的警告不觸發；每一件的第一個觸發是那件事；觸發的版本剪到觸發後 30 秒；推的內容分好已知（觸發那一則附行號、"
              "表裡算問題的事件、相關事件；不放例行的警告；事件本身就是原因的證據在已知裡）、要查的那一題（值填好）與其他附上的（意思、時間範圍、對象的其他紀錄）", t_triggers),
             ("自動評分：只看 AI 回答的那幾段（查不到的那一段、程式列的事實、猜測都不算）、原因的關鍵字要說到（推來的字本來就有的那一組不算）、"
              "證據只認檔案與行號或程式列的事實（#編號、推來的那一行不算）、寫出機器人、有給建議、碰到確認關卡不過；人問的看整個回覆", t_judge),
             ("標準答案：照答案寫的回覆過、只重述推來的不過；每一件至少一組原因的關鍵字不在推來的字裡（寫明的除外）；推來的那一行以外找得到證據", t_keys),
             ("遮掉證據的版本：其他附上的拿掉證據那幾行、已知與要查的照舊、資料夾裡的檔案還在；--mode hidden 用它；人問的版本跑主對話", t_hidden),
             ("連續的紀錄：同一個對象停了一段時間再出現會重新計次、再觸發；一件事的連帶觸發合併成一件（第一個推、後面的附在那一件）", t_rearm_and_group),
             ("事件的意思：資料裡出現的每一個代碼都有說明、多收的只能是手冊用到的；每一則自己讀得懂（沒有同上、下一列、刪節號、日期與規格編號）", t_events),
             ("題目的分組跟排查手冊一致：手冊涵蓋的對上某一節、沒涵蓋的對不上；保留組一律對不上（新節不碰保留組的事件）", t_handbook_groups),
             ("對象的紀錄：寫到對象的行（值整個對上）、對象自己的 log 整份；照時間、附檔名與行號；超過上限時每份檔案先留離觸發最近的", t_context),
             ("對象只出現在名單裡（逗號接的好幾個值）、同一種事件重複出現的行只留最近的一行，不佔名額、推的內容寫明略過幾行；只出現一次的、"
              "對象是整個值的照舊；已知照舊", t_context_listed)]
    passed, failed = 0, []
    for name, fn in tests:
        try:
            fn()
            passed += 1
            print(f"✅ {name}")
        except Exception as e:      # noqa: BLE001
            failed.append((name, traceback.format_exc()))
            print(f"❌ {name}：{e}")
    for name, tb in failed:
        print(f"\n---- {name} ----\n{tb}")
    print(f"\n{passed}/{len(tests)} 通過")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
