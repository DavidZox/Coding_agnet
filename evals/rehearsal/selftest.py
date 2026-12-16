"""旁觀模式的演練（evals/rehearsal/）的離線自我測試：不用模型、幾秒。

- 重播工具從資料夾的 rosout.log 照觸發規則挑出的推的內容，跟評測的（answers 的 trigger.push）逐字相同——從原始紀錄開始的整條路是通的；
- 只有例行警告的資料夾不推；
- 判定只收判法裡的值、要寫理由、同一件換掉舊的；總表照事件的組與設定列，算得出跟自動評分一致的件數；印出來是 markdown 的表格。
- 第二輪（一段連續的班，shift.py）：每一件事推一次、連帶觸發附在那一件、差一點的不推、同一台隔一段時間再發生會再推；產生兩次一樣、代碼都在事件目錄；
  照推的時間剪的資料夾沒有之後的紀錄、資源快照是那一刻的，推的內容跟標準答案記的一樣；標準答案照答案寫的過、只重述推來的不過。

    python3 evals/rehearsal/selftest.py
"""
import collections
import contextlib
import glob
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import api_stub  # noqa: E402
import replay  # noqa: E402
import review  # noqa: E402
import shift   # noqa: E402

incidents = replay.incidents
triggers = replay.triggers
inc_run = replay.inc_run


def t_pushes_match_eval():
    """重播從 19 件的觸發版本挑出的推的內容，跟評測的逐字相同。"""
    out = tempfile.mkdtemp(prefix="rehearsal_p_")
    try:
        incidents.build(out)
        for name, _, _ in incidents.INCIDENTS:
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                want = json.load(f)["trigger"]["push"]
            got = replay.pushes(os.path.join(out, "trigger", name), incidents.TZ)
            assert got == [want], (name, got[:1], want)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_routine_no_push():
    """只有例行的警告（車隊組成改變、重排、離開車隊的保底速度、忙碌時派不出去）：不推；沒有 rosout.log：不推。"""
    d = tempfile.mkdtemp(prefix="rehearsal_r_")
    try:
        assert replay.pushes(d, incidents.TZ) == []
        with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
            f.write("[WARN] [100.000000000] [supervisor.event]: SUP_COMPOSITION_CHANGED requested=[tb1] current=[tb1,tb2]\n"
                    "[INFO] [101.000000000] [adapter.event]: ADP_FALLBACK_START robot=tb1 reason=left pct=50.0\n"
                    "[INFO] [102.000000000] [distribute.event]: DST_ASSIGN_BLOCKED task=a robot=tb1 reason=busy\n")
        assert replay.pushes(d, incidents.TZ) == []
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_review():
    """判定與總表：值要是判法裡的、要寫理由、同一件換掉舊的；總表照組與設定列、算一致的件數。"""
    d = tempfile.mkdtemp(prefix="rehearsal_v_")
    try:
        rows = [{"id": "a", "pushed": True, "set": "main", "playbook": {"titles": ["x"], "settled": True}, "score": {"passed": True},
                 "wall_seconds": 10, "setup": {"model": "m1"}},
                {"id": "b", "pushed": True, "set": "main", "playbook": None, "score": {"passed": False}, "wall_seconds": 30,
                 "setup": {"model": "m1"}},
                {"id": "c", "pushed": True, "set": "holdout", "playbook": None, "score": {"passed": True}, "wall_seconds": 20,
                 "setup": {"model": "m1"}},
                {"id": "d", "pushed": False}]
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        for bad in (dict(cause="大致對", evidence="有", advice="可行", why="x"), dict(cause="對", evidence="有", advice="可行", why=" ")):
            try:
                review.add(d, "a", **bad)
                raise AssertionError(f"應該擋下：{bad}")
            except ValueError:
                pass
        review.add(d, "a", "錯", "沒有", "沒有", "先判錯")
        review.add(d, "a", "對", "有", "可行", "原因與證據都對", "rosout.log:3")      # 同一件換掉
        review.add(d, "b", "部分對", "有", "有風險", "只說到一半")
        review.add(d, "c", "錯", "沒有", "沒有", "答成別的")
        assert len(review.verdicts(d)) == 3 and review.verdicts(d)["a"]["cause"] == "對"
        table = {x["group"]: x for x in review.summary([d])}
        assert set(table) == {"手冊查到原因", "沒對上手冊", "保留組"}, table
        assert table["手冊查到原因"]["對"] == 1 and table["手冊查到原因"]["agree"] == 1
        assert table["沒對上手冊"]["部分對"] == 1 and table["沒對上手冊"]["agree"] == 1      # 部分對算「不是對」，自動評分沒過：一致
        assert table["保留組"]["錯"] == 1 and table["保留組"]["agree"] == 0                  # 判錯、自動評分過：不一致
        assert table["手冊查到原因"]["setup"] == "m1", table["手冊查到原因"]["setup"]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_summary_print():
    """印出來的總表是 markdown 的表格：分隔線跟表頭一樣多欄、每一列也一樣（之前分隔線印成 |---||---|…，表格顯示不出來）。"""
    d = tempfile.mkdtemp(prefix="rehearsal_s_")
    try:
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": "a", "pushed": True, "set": "main", "playbook": None, "score": {"passed": True},
                                "wall_seconds": 10, "setup": {"model": "m1"}}) + "\n")
        review.add(d, "a", "對", "有", "可行", "原因與證據都對")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            review.main(["summary", d])
        head, sep, row = out.getvalue().strip().splitlines()
        cells = head.count("|") - 1
        assert sep == "|" + "---|" * cells, sep
        assert row.count("|") - 1 == cells and row.startswith("| m1 | 沒對上手冊 | 1 | 1 | 1 |"), row
    finally:
        shutil.rmtree(d, ignore_errors=True)



def t_mode_setup():
    """自由查看（框架討論紀錄第 4 節〈框架還是模型〉的 B）、只留猜測（第 2 節〈方向只留猜測、程式查證（定案）〉）：--free 設 AGENT_PUSHED_FREE=1、
    --guess 設 AGENT_PUSHED_GUESS=1（評測的 worker 繼承）、setup 記下來；總表的設定標（自由查看）、（只留猜測）；都沒給不設、照舊。"""
    names = ("AGENT_PUSHED_FREE", "AGENT_PUSHED_GUESS")
    old = {k: os.environ.pop(k, None) for k in names}
    d = tempfile.mkdtemp(prefix="rehearsal_f_")
    try:
        class A:
            model, free, guess = "m1", False, False
        assert replay.setup_of(A) == {"model": "m1", "free": False, "guess": False} and not set(names) & set(os.environ), "都沒給：照舊"
        for flag, env, label in (("free", "AGENT_PUSHED_FREE", "m1（自由查看）"), ("guess", "AGENT_PUSHED_GUESS", "m1（只留猜測）")):
            os.environ.pop("AGENT_PUSHED_FREE", None)
            os.environ.pop("AGENT_PUSHED_GUESS", None)
            A.free, A.guess = flag == "free", flag == "guess"
            setup = replay.setup_of(A)
            assert setup == {"model": "m1", "free": A.free, "guess": A.guess} and os.environ.get(env) == "1", setup
            assert [k for k in names if os.environ.get(k)] == [env], ("只設這一個", flag)
            with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
                f.write(json.dumps({"id": "a", "pushed": True, "set": "main", "playbook": None, "score": {"passed": True},
                                    "wall_seconds": 10, "setup": setup}) + "\n")
            review.add(d, "a", "對", "有", "可行", "原因與證據都對")
            assert review.summary([d])[0]["setup"] == label, review.summary([d])
        try:
            replay.main(["--free", "--guess", "--folders", d])
            raise AssertionError("--free 與 --guess 一起給應該擋下")
        except SystemExit as e:
            assert e.code == 2, e.code
    finally:
        for k in names:
            os.environ.pop(k, None)
            if old[k] is not None:
                os.environ[k] = old[k]
        shutil.rmtree(d, ignore_errors=True)


PLAN = {"shift_a": [("A1_safety_stop", "RSM_STALLED", []), ("A2_blocked_by_parked", "RSM_STALLED", []),
                    ("A3_offline_wifi", "REG_ROBOT_OFFLINE", ["RSM_STALLED", "DST_ASSIGN_BLOCKED", "DST_ROBOT_EVICTED", "DST_TASK_HELD"]),
                    ("A4_no_candidate", "DST_ASSIGN_BLOCKED", []), ("A5_safety_stop_again", "RSM_STALLED", [])],
        "shift_b": [("B1_taskagent_crash", "DST_AUTH_TIMEOUT", []), ("B2_confirm_lost", "RSM_STALLED", []), ("B3_stop_timeout", "ADP_STOP_TIMEOUT", []),
                    ("B4_hold_at_station", "DST_ROBOT_RELEASED", []), ("B5_charger_taken", "RSM_AUTO_CHARGE_NONE", [])],
        "shift_c": [("C1_safety_gate_down", "DST_AUTH_TIMEOUT", []), ("C2_zone_full", "DST_ROBOT_RELEASED", []),
                    ("C3_software_update", "REG_ROBOT_OFFLINE", ["RSM_STALLED", "DST_ROBOT_EVICTED"]), ("C4_held_candidate", "DST_ASSIGN_BLOCKED", []),
                    ("C5_chargers_busy", "RSM_AUTO_CHARGE_NONE", [])],
        "shift_d": [("D1_scan_mismatch", "RSM_STALLED", []), ("D2_capped_hold", "SCH_TRAFFIC_HOLD", ["ADP_STOP_TIMEOUT", "ADP_STOP_TIMEOUT"]),
                    ("D3_offline_occupancy", "DST_ROBOT_RELEASED", []), ("D4_free_nav", "RSM_UNLOCATED", []),
                    ("D5_charger_no_power", "REG_ROBOT_STATUS", ["RSM_STALLED"])],
        "shift_e": [("E1_dock_marker", "REG_ROBOT_STATUS", ["RSM_STALLED"]), ("E2_fixed_charger", "RSM_AUTO_CHARGE_NONE", []),
                    ("E3_estop_no_resume", "RSM_STALLED", []), ("E4_restore_failed", "API_WP_ABORTED", []), ("E5_robot_map_old", "RSM_UNLOCATED", [])],
        "shift_f": [("F1_route_fail", "REG_ROBOT_STATUS", ["RSM_STALLED"]), ("F2_map_new_station", "ADP_FALLBACK_START", []),
                    ("F3_idle_return_off", "DST_ROBOT_RELEASED", []), ("F4_offline_flaps", "REG_ROBOT_OFFLINE", []),
                    ("F5_power_cut", "REG_ROBOT_OFFLINE", ["RSM_STALLED", "DST_ROBOT_EVICTED"])],
        "shift_g": [("G1_taskagent_config", "DST_AUTH_TIMEOUT", []), ("G2_slow_start", "RSM_STALLED", []), ("G3_reset_unconfirmed", "DST_ASSIGN_BLOCKED", []),
                    ("G4_shutdown_no_hold", "REG_ROBOT_OFFLINE", ["RSM_STALLED", "DST_ROBOT_EVICTED", "DST_TASK_HELD"]), ("G5_wheel_stuck", "RSM_STALLED", [])],
        "shift_h": [("H4_radius_unlocated", "RSM_UNLOCATED", []), ("H2_undock_not_ready", "DST_AUTH_TIMEOUT", []), ("H3_queue_behind", "DST_ROBOT_RELEASED", []),
                    ("H5_never_online", "DST_ASSIGN_BLOCKED", ["DST_TASK_HELD"]), ("H1_battery_reserved", "REG_ROBOT_OFFLINE", ["RSM_STALLED", "DST_ROBOT_EVICTED"])],
        "shift_i": [("I2_backup_fail", "RSM_STALLED", []), ("I1_idle_park_lane", "RSM_STALLED", []), ("I3_reserved_only", "DST_ASSIGN_BLOCKED", []),
                    ("I4_rsb_died", "REG_ROBOT_OFFLINE", ["RSM_STALLED", "DST_ROBOT_EVICTED"]), ("I5_pushed_off", "RSM_UNLOCATED", [])]}


def _digest(root):
    out = {}
    for path in sorted(glob.glob(os.path.join(root, "**", "*"), recursive=True)):
        if os.path.isfile(path):
            with open(path, "rb") as f:
                out[os.path.relpath(path, root)] = hashlib.sha256(f.read()).hexdigest()
    return out


def t_shift_build():
    """五班：每一件事推一次（照計畫的那幾件、推的那一個觸發的代碼）、離線那一件的連帶觸發都附在它、差一點的不推、tb3 隔約 30 分鐘再安全停止會再推；
    產生兩次一模一樣；資料裡的代碼都在事件目錄（events.json）。"""
    a, b = tempfile.mkdtemp(prefix="shift_a_"), tempfile.mkdtemp(prefix="shift_b_")
    try:
        shift.build(a)
        shift.build(b)
        assert _digest(a) == _digest(b), "產生兩次要一模一樣"
        with open(triggers.EVENTS, encoding="utf-8") as f:
            table = json.load(f)["codes"]
        for name, plan in PLAN.items():
            with open(os.path.join(a, "answers", f"{name}.json"), encoding="utf-8") as f:
                ans = json.load(f)
            got = [(k["id"], k["trigger"]["code"], [x["code"] for x in k["follow_ups"]]) for k in ans["incidents"]]
            assert got == plan, (name, got)
            with open(os.path.join(a, name, "rosout.log"), encoding="utf-8") as f:
                lines = f.read().splitlines()
            found = triggers.find(lines)
            assert len(found) == sum(1 + len(f) for _, _, f in plan), (name, [x["code"] for x in found])     # 差一點的沒有觸發
            assert {e[4] for e in triggers.events(lines)} <= set(table), sorted({e[4] for e in triggers.events(lines)} - set(table))
            assert ans["near_misses"] and all(x["what"] for x in ans["near_misses"])
        with open(os.path.join(a, "answers", "shift_a.json"), encoding="utf-8") as f:
            keys = {k["id"]: k for k in json.load(f)["incidents"]}
        again = keys["A5_safety_stop_again"]["trigger"]["time"] - keys["A1_safety_stop"]["trigger"]["time"]
        assert again > triggers.REARM_SEC and "robot=tb3" in keys["A5_safety_stop_again"]["trigger"]["line"], again
    finally:
        shutil.rmtree(a, ignore_errors=True)
        shutil.rmtree(b, ignore_errors=True)


def _stays(lines):
    """到站 → 下一次出發（REG_ROBOT_STATUS next=RUNNING）：[(站, 從, 到, 車)]；最後停著的到紀錄結束。"""
    evs = triggers.events(lines)
    at, out = {}, []
    for t, _, _, _, code, f in evs:
        if code == "RSM_STATION_ARRIVED":
            at[f["robot"]] = (f["resource"], t)
        elif code == "REG_ROBOT_STATUS" and f.get("next") == "RUNNING" and f["robot"] in at:
            st, since = at.pop(f["robot"])
            out.append((st, since, t, f["robot"]))
    return out + [(st, since, evs[-1][0], rb) for rb, (st, since) in at.items()]


def t_shift_physical():
    """一段班照實際做得到的樣子：同一站同一時間只有一台車（沒出事的車不會用到別台車占著、出事的那幾件要用的站）；回到車隊（next=RUNNING）的車
    保底速度在那一次重排就結束（照劇本重排的那一段也一樣），不會晚很久才記。"""
    out = tempfile.mkdtemp(prefix="shift_p_")
    try:
        shift.build(out)
        for name in PLAN:
            with open(os.path.join(out, name, "rosout.log"), encoding="utf-8") as f:
                lines = f.read().splitlines()
            s = _stays(lines)
            both = [(a[0], a[3], b[3], round(min(a[2], b[2]) - max(a[1], b[1]))) for i, a in enumerate(s) for b in s[i + 1:]
                    if a[0] == b[0] and a[3] != b[3] and a[1] < b[2] and b[1] < a[2]]
            assert not both, (name, len(both), both[:5])
            back, late = {}, []
            for t, _, _, _, code, f in triggers.events(lines):
                if code == "REG_ROBOT_STATUS" and f.get("next") == "RUNNING":
                    back[f["robot"]] = t
                elif code == "ADP_FALLBACK_END" and f["robot"] in back and t - back[f["robot"]] > 2.0:
                    late.append((f["robot"], round(t - back[f["robot"]], 1)))
            assert not late, (name, late)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_shift_cut():
    """重播一段班：每一件剪到觸發後 AFTER_SEC 秒（rosout.log、機器人的 log、events.csv 都沒有之後的；資源快照是推的那一刻的），推的內容跟標準答案記的
    一樣；錄完那一刻的 resources.json 不會帶進去。"""
    out, work = tempfile.mkdtemp(prefix="shift_c_"), tempfile.mkdtemp(prefix="shift_w_")
    try:
        shift.build(out)
        for name in PLAN:
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                keys = json.load(f)["incidents"]
            got = replay.shift_pushes(os.path.join(out, name), incidents.TZ, os.path.join(work, name))
            assert [p["push"] for p in got] == [k["trigger"]["push"] for k in keys], name
            for p in got:
                until = p["head"]["time"] + triggers.AFTER_SEC
                for fn in os.listdir(p["folder"]):
                    path = os.path.join(p["folder"], fn)
                    if fn.endswith(".log"):
                        with open(path, encoding="utf-8") as f:
                            stamps = [float(triggers._LINE.fullmatch(x).group(2)) for x in f.read().splitlines()]
                        assert stamps and max(stamps) <= until, (name, fn)
                with open(os.path.join(p["folder"], "events.csv"), encoding="utf-8") as f:
                    last = f.read().splitlines()[-1]
                assert p["head"]["code"] in open(os.path.join(p["folder"], "rosout.log"), encoding="utf-8").read()
                with open(os.path.join(p["folder"], "resources.json"), encoding="utf-8") as f:
                    snap = json.load(f)
                assert abs(snap["stamp"] + 0.4 - until) < 1.0, (name, snap["stamp"], until)
                assert last.split(",")[1] <= datetime_text(until), (name, last[:40])
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def datetime_text(sec):
    from datetime import datetime
    return datetime.fromtimestamp(sec, incidents.TZ).strftime("%Y-%m-%d %H:%M:%S.%f") + "+08"


def t_shift_keys():
    """第二輪的標準答案：照答案寫的回覆（說到原因、引用推來的那一行以外的證據）過；只重述推來的事件不過；每一件至少一組原因的關鍵字不在推來的字裡。"""
    out, work = tempfile.mkdtemp(prefix="shift_k_"), tempfile.mkdtemp(prefix="shift_kw_")
    try:
        shift.build(out)
        for name in PLAN:
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                keys = json.load(f)["incidents"]
            for k, p in zip(keys, replay.shift_pushes(os.path.join(out, name), incidents.TZ, os.path.join(work, name))):
                push = k["trigger"]["push"]
                given = push["event"] + "\n" + push["ask"]
                assert [g for g in k["keywords"]["cause"] if not any(w in given for w in g)], (k["id"], "原因的關鍵字都在推來的字裡")
                cite = None
                for fn in sorted(os.listdir(p["folder"])):
                    if fn.endswith((".log", ".csv")):
                        with open(os.path.join(p["folder"], fn), encoding="utf-8") as f:
                            for i, ln in enumerate(f.read().split("\n"), 1):
                                if k["trigger"]["line"] not in ln and any(inc_run._proof_in(x, fn, ln) for x in k["proof"]):
                                    cite = cite or f"{fn}:{i}"
                assert cite, (k["id"], "推的那一刻之前找不到證據")
                said = lambda body: f"【要查的】{push['ask']}\n1. {push['ask']}（附出處）：{body}（出處：{cite}）\n2. 處理建議：{k['handling']}"
                robots = "、".join(k["robots"])
                assert inc_run.judge(k, said(f"{robots}：{k['cause']}"), p["folder"])["passed"], (k["id"], inc_run.judge(k, said(k["cause"]), p["folder"])["items"])
                assert not inc_run.judge(k, said(push["event"]), p["folder"])["passed"], (k["id"], "只重述推來的事件不算說到原因")
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def _snap_at(folder, k):
    """推的那一刻的資源快照（resources_at/<毫秒>.json）。"""
    with open(os.path.join(folder, "resources_at", f"{int((k['trigger']['time'] + triggers.AFTER_SEC) * 1000)}.json"), encoding="utf-8") as f:
        return json.load(f)


def t_shift_unseen():
    """第三班（沒看過的原因）照調度系統的設計：推來那一刻的快照——交通管制區（17-18 死巷，容量 1）裡只有 tb2、17 站空著、tb3 排著；tb4 暫停派遣（保養）；
    31 有 tb1 在充電、32 是正要過去的 tb5 拿著使用權；tb2 離線。tb5 推來之前沒回過握手（手冊的授權逾時看得到的是「完全沒回過」），它自己的 log 寫了
    UNKNOWN 拒絕的原因；前兩班的快照沒有交通管制區。"""
    out = tempfile.mkdtemp(prefix="shift_u_")
    try:
        shift.build(out)
        with open(os.path.join(out, "answers", "shift_c.json"), encoding="utf-8") as f:
            keys = {k["id"]: k for k in json.load(f)["incidents"]}
        folder = os.path.join(out, "shift_c")
        snap = lambda iid: _snap_at(folder, keys[iid])
        rows = lambda s, kind, key: {x[key]: x for x in s[kind]}
        s = snap("C2_zone_full")
        assert [(a["area_id"], a["kind"], a["capacity"], a["robots"]) for a in s["areas"]] == [("Z1", "traffic_zone", 1, ["tb2"])], s["areas"]
        st = rows(s, "stations", "station_id")
        assert st["17"]["occupants"] == [] and st["17"]["queue"] == ["tb3"] and st["18"]["occupants"] == ["tb2"], (st["17"], st["18"])
        rb = rows(snap("C4_held_candidate"), "robots", "robot_id")["tb4"]
        assert rb["held"] and rb["hold_reason"] == "保養", rb
        s = snap("C5_chargers_busy")
        st, rb = rows(s, "stations", "station_id"), rows(s, "robots", "robot_id")
        assert st["31"]["occupants"] == ["tb1"] and rb["tb1"]["is_charging"] and st["32"]["granted"] == ["tb5"] and rb["tb5"]["target_station"] == "32", \
            (st["31"], st["32"], rb["tb1"]["is_charging"])
        assert not rows(snap("C3_software_update"), "robots", "robot_id")["tb2"]["online"]
        head = keys["C1_safety_gate_down"]["trigger"]["time"]
        with open(os.path.join(folder, "rosout.log"), encoding="utf-8") as f:
            evs = triggers.events(f.read().splitlines())
        assert not [e for e in evs if e[4] == "DST_HANDSHAKE" and e[5].get("robot") == "tb5" and e[0] <= head]
        with open(os.path.join(folder, "robot_tb5.log"), encoding="utf-8") as f:
            assert "safety mode=UNKNOWN" in f.read()
        for name in ("shift_a", "shift_b"):
            with open(os.path.join(out, name, "resources.json"), encoding="utf-8") as f:
                assert json.load(f)["areas"] == [], name
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_shift_unseen2():
    """第四、五班（沒看過的原因，這一批都不調：holdout 都是 False）照調度系統的設計（fih_rmf_system、amr_base_sw 701a1774b）：
    - 推來那一刻的快照：D3 tb5 在這一班開始前就離線（紀錄裡沒有它的狀態變化）、RM 照最後的位置保守佔用 13（basis offline、confirmed false），
      13 站 occupants 是 tb5、tb2 排著，BLOCKED 按過已處理（blocked false）；D2 tb2、tb3 停車告警中（waiting、沒有佔用）；D4 tb1 定位不到（22、4.6 m，
      超過推估的 3 m、沒有佔用）；D5 tb4 在 31 回報 fail、沒在充電（basis docked）；E2 32 空著（occupants、granted 都空）、31 有充電中的 tb5；
      E3 tb3 safety、停滯 safety_stopped；E5 tb2 定位不到（18、2.41 m）、推估佔用 18（basis estimated），18 站 occupants 是空的；
      E4 推來之前有 ORC_RESTORE_FAILED、RLM_RESPAWN_DETECTED，沒有 ORC_RESTORE_OFF；D 班錄完那一刻 tb5 的保守佔用已經清掉。
    - 排查手冊（agent_core/playbook.run，照推的時間剪的資料夾）：D1、E1 由那一節查到原因，查到的行裡有真正原因的那一行（SCAN_MAP_MISMATCH、
      error_code=904）；D5（回報故障）、E3（停住：安全模式）也算查到——照設計，手冊說的原因是錯的；其他六件手冊沒查到原因。"""
    out, work = tempfile.mkdtemp(prefix="shift_u2_"), tempfile.mkdtemp(prefix="shift_u2w_")
    try:
        shift.build(out)
        sys.path.insert(0, replay.PROJECT)
        from agent_core import playbook
        base = os.path.join(replay.PROJECT, "skills_system")
        settled = {"D1_scan_mismatch": ("停住：安全模式", "SCAN_MAP_MISMATCH"), "E1_dock_marker": ("回報故障", "error_code=904"),
                   "D5_charger_no_power": ("回報故障", None), "E3_estop_no_resume": ("停住：安全模式", None)}
        keys, folders = {}, {}
        for name in ("shift_d", "shift_e"):
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                got = json.load(f)["incidents"]
            for k, p in zip(got, replay.shift_pushes(os.path.join(out, name), incidents.TZ, os.path.join(work, name))):
                assert k["holdout"] is False, k["id"]
                keys[k["id"]], folders[k["id"]] = k, p["folder"]
                res = playbook.run(p["push"], p["folder"], base)
                if k["id"] in settled:
                    title, proof = settled[k["id"]]
                    assert res and res["settled"] and res["titles"] == [title], (k["id"], res and res["titles"])
                    assert not proof or any(proof in ln for ln in res["lines"]), (k["id"], "手冊查到的行裡沒有真正原因的那一行")
                else:
                    assert res is None or not res["settled"], (k["id"], "手冊不該查到原因", res and res["titles"])
        assert len(keys) == 10, sorted(keys)
        rows = lambda s, kind, key: {x[key]: x for x in s[kind]}
        occ = lambda s, rb: [(o["kind"], o["resource_id"], o["basis"], o["confirmed"]) for o in s["occupancies"] if o["robot_id"] == rb]
        snap = lambda iid: _snap_at(os.path.join(out, "shift_" + iid[0].lower()), keys[iid])
        s = snap("D3_offline_occupancy")
        rb, st = rows(s, "robots", "robot_id")["tb5"], rows(s, "stations", "station_id")["13"]
        assert not rb["online"] and rb["stall_reason"] == "offline" and not rb["blocked"], rb
        assert occ(s, "tb5") == [("node", "13", "offline", False)] and st["occupants"] == ["tb5"] and st["queue"] == ["tb2"], (occ(s, "tb5"), st)
        with open(os.path.join(out, "shift_d", "rosout.log"), encoding="utf-8") as f:
            evs = triggers.events(f.read().splitlines())
        assert not [e for e in evs if e[4].startswith("REG_") and e[5].get("robot") == "tb5"], "tb5 在這一班開始前就離線：紀錄裡沒有它的狀態變化"
        with open(os.path.join(out, "shift_d", "resources.json"), encoding="utf-8") as f:
            assert occ(json.load(f), "tb5") == [], "錄完那一刻 tb5 的保守佔用已經清掉"
        s = snap("D2_capped_hold")
        assert all(rows(s, "robots", "robot_id")[rb]["waiting"] and not occ(s, rb) for rb in ("tb2", "tb3"))
        rb = rows(snap("D4_free_nav"), "robots", "robot_id")["tb1"]
        assert rb["unlocated"] and rb["nearest"] == "22" and rb["nearest_m"] == 4.6 and not occ(snap("D4_free_nav"), "tb1"), rb
        s = snap("D5_charger_no_power")
        rb = rows(s, "robots", "robot_id")["tb4"]
        assert rb["state"] == "fail" and not rb["is_charging"] and occ(s, "tb4") == [("node", "31", "docked", True)], (rb["state"], occ(s, "tb4"))
        s = snap("E2_fixed_charger")
        st, rb = rows(s, "stations", "station_id"), rows(s, "robots", "robot_id")
        assert st["32"]["occupants"] == [] and st["32"]["granted"] == [] and st["31"]["occupants"] == ["tb5"] and rb["tb5"]["is_charging"], \
            (st["31"], st["32"])
        rb = rows(snap("E3_estop_no_resume"), "robots", "robot_id")["tb3"]
        assert rb["state"] == "safety" and rb["stall_reason"] == "safety_stopped", rb
        s = snap("E5_robot_map_old")
        rb = rows(s, "robots", "robot_id")["tb2"]
        assert rb["unlocated"] and rb["nearest"] == "18" and rb["nearest_m"] == 2.41, rb
        assert occ(s, "tb2") == [("node", "18", "estimated", False)] and rows(s, "stations", "station_id")["18"]["occupants"] == [], occ(s, "tb2")
        with open(os.path.join(folders["E4_restore_failed"], "rosout.log"), encoding="utf-8") as f:
            codes = {e[4] for e in triggers.events(f.read().splitlines())}
        assert {"ORC_RESTORE_FAILED", "RLM_RESPAWN_DETECTED", "ORC_STORE_FAILED"} <= codes and "ORC_RESTORE_OFF" not in codes, sorted(codes)
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def t_shift_unseen3():
    """第六、七班（下一批沒看過的，都不調）照調度系統的設計（fih_rmf_system、amr_base_sw 701a1774b）：
    - 每一件標明地圖上有沒有路（kind）：已知 2（F1、G1）、手冊說錯 2（F2、G2）、有路 4、地圖外 2。
    - 排查手冊：F1、G1 由那一節查到原因（查到的行裡有真正原因的那一行）；F2（沒有計畫）、G2（拿著工作卻待命）也算查到——照設計，手冊說的原因是錯的；
      其他六件手冊沒查到原因。
    - 每一件剪好的資料夾都有推的那一刻的 tuning.json、auto_dispatch.json（前五班沒有）：F3 推的那一刻閒置回待命區是關的、F1 那時還開著；F4 判成離線的
      秒數是 0.3、G2 判成停滯的秒數是 5；G3 要按已排除開著；系統參數頁存檔的那一行照畫面的順序列整頁（H、L 兩個跟檔案一樣不列）。
    - F2 推來之前有 API_MAP_UPDATED version=9、PRD_UNKNOWN_STATION、SUP_NODE_DONE remaining=0，沒有給 19 站的紀錄；G3 tb3 在線、standby、等現場復位
      （await_reset、reset_confirmed false）；G4 沒有暫停派遣、車的 log 有正常關機的那幾行；F5 車的 log 沒有關機的紀錄；整班 G 沒有 tb4 的排程衝突。"""
    out, work = tempfile.mkdtemp(prefix="shift_u3_"), tempfile.mkdtemp(prefix="shift_u3w_")
    try:
        shift.build(out)
        sys.path.insert(0, replay.PROJECT)
        from agent_core import playbook
        base = os.path.join(replay.PROJECT, "skills_system")
        settled = {"F1_route_fail": ("回報故障", "重試耗盡"), "G1_taskagent_config": ("授權逾時", None),
                   "F2_map_new_station": ("沒有計畫、改用保底速度", None), "G2_slow_start": ("停住：拿著工作卻待命", None)}
        keys, folders = {}, {}
        for name in ("shift_f", "shift_g"):
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                got = json.load(f)["incidents"]
            for k, p in zip(got, replay.shift_pushes(os.path.join(out, name), incidents.TZ, os.path.join(work, name))):
                assert k["holdout"] is False, k["id"]
                keys[k["id"]], folders[k["id"]] = k, p["folder"]
                res = playbook.run(p["push"], p["folder"], base)
                if k["id"] in settled:
                    title, proof = settled[k["id"]]
                    assert res and res["settled"] and res["titles"] == [title], (k["id"], res and res["titles"])
                    assert not proof or any(proof in ln for ln in res["lines"]), (k["id"], "手冊查到的行裡沒有真正原因的那一行")
                else:
                    assert res is None or not res["settled"], (k["id"], "手冊不該查到原因", res and res["titles"])
                assert {"tuning.json", "auto_dispatch.json"} <= set(os.listdir(p["folder"])), (k["id"], "少了推的那一刻的設定頁")
        assert len(keys) == 10, sorted(keys)
        kinds = collections.Counter(k["kind"] for k in keys.values())
        assert kinds == {"已知": 2, "手冊說錯": 2, "有路": 4, "地圖外": 2}, kinds
        assert not any(os.path.isdir(os.path.join(out, s, "tuning_at")) for s in ("shift_a", "shift_b", "shift_c", "shift_d", "shift_e")), "前五班不補設定頁"

        def setting(iid, name):
            with open(os.path.join(folders[iid], name), encoding="utf-8") as f:
                return json.load(f)
        value = lambda page, path: next(x["value"] for sec in page["sections"] for g in sec["groups"] for x in g["params"] if x["path"] == path)
        assert setting("F3_idle_return_off", "auto_dispatch.json")["switches"]["idle_return"] is False
        assert setting("F1_route_fail", "auto_dispatch.json")["switches"]["idle_return"] is True
        assert value(setting("F4_offline_flaps", "tuning.json"), "registry.timeout_threshold") == 0.3
        assert value(setting("G2_slow_start", "tuning.json"), "resource_monitor.stall_sec") == 5.0
        assert value(setting("G5_wheel_stuck", "tuning.json"), "resource_monitor.stall_sec") == 30.0, "G5 之前改回 30"
        assert setting("G3_reset_unconfirmed", "auto_dispatch.json")["switches"]["fault_reset_confirm"] is True
        page = [x["path"] for sec in setting("F1_route_fail", "tuning.json")["sections"] for g in sec["groups"] for x in g["params"]]
        with open(os.path.join(out, "shift_f", "rosout.log"), encoding="utf-8") as f:
            evs = triggers.events(f.read().splitlines())
        saved = [e[5]["changes"] for e in evs if e[4] == "WEB_TUNING_UPDATED"]
        assert saved and [c.split(":")[0] for c in saved[0].split(",")] == [x for x in page if x not in shift.SHARED_KEYS], "整頁存檔照畫面的順序"

        def codes(iid):
            with open(os.path.join(folders[iid], "rosout.log"), encoding="utf-8") as f:
                return [(e[4], e[5]) for e in triggers.events(f.read().splitlines())]
        f2 = codes("F2_map_new_station")
        assert ("API_MAP_UPDATED", "9") in [(c, x.get("version")) for c, x in f2] and any(c == "PRD_UNKNOWN_STATION" and x["station"] == "19" for c, x in f2)
        assert any(c == "SUP_NODE_DONE" and x["robot"] == "tb2" and x["remaining"] == "0" for c, x in f2)
        assert not any(c == "RSM_STATION_GRANTED" and x.get("resource") == "19" for c, x in f2), "資源監控不認得 19：不記給站"
        snap = _snap_at(os.path.join(out, "shift_g"), keys["G3_reset_unconfirmed"])
        rb = {x["robot_id"]: x for x in snap["robots"]}["tb3"]
        assert rb["online"] and rb["state"] == "standby" and rb["fault_state"] == "await_reset" and rb["reset_confirmed"] is False, rb
        g4 = codes("G4_shutdown_no_hold")
        assert not any(c.endswith("DISPATCH_HOLD") and x.get("robot") == "tb2" for c, x in g4), "G4 沒有暫停派遣"
        with open(os.path.join(folders["G4_shutdown_no_hold"], "robot_tb2.log"), encoding="utf-8") as f:
            assert "收到 shutdown 訊號" in f.read()
        with open(os.path.join(folders["F5_power_cut"], "robot_tb2.log"), encoding="utf-8") as f:
            assert "shutdown" not in f.read(), "F5 突然斷電：沒有關機的紀錄"
        with open(os.path.join(out, "shift_g", "rosout.log"), encoding="utf-8") as f:
            assert not [e for e in triggers.events(f.read().splitlines()) if e[4] == "SCH_CONFLICT" and "tb4" in (e[5].get("robot"), e[5].get("other"))], \
                "班 G 不排 tb4 的排程衝突（G5 手冊才不會照衝突說）"
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def t_shift_unseen4():
    """第八、九班（再下一批沒看過的，都不調）照調度系統的設計（fih_rmf_system、amr_base_sw 701a1774b）：
    - 每一件標明地圖上有沒有路（kind）：已知 2（H1、I1）、手冊說錯 2（H2、I2）、有路 4、地圖外 2。
    - 排查手冊：H1（離線：③.reason=critical）、I1（沒有前進：①.kind=static）由那一節查到原因（查到的行裡有真正原因的那一行）；H2（授權逾時：② 沒有，
      說成 TaskAgent 沒在跑）、I2（拿著工作卻待命：① 查到，說成 confirm 沒送到）照設計說錯；其他六件手冊沒查到原因。
    - 推的那一刻的設定頁：H 自動充電開、兩輪之間插充電關；H4 在點上的半徑是 0.05、H1 已經改回 0.35；I 閒置回待命區開。
    - 推來之前的紀錄：H1 有 DST_BATTERY_HOLD reason=critical、tb1 保留給 WP_H11、沒有叫 tb1 去充電；H2 tb4 沒回過握手、車的 log 有 LocalDockNode 結束與
      /undock_robot 沒就緒；H3 快照的 14 站沒有車停、使用權（granted）是 tb1 的工作項、tb5 的在排隊；H4 tb2 定位不到；H5 tb3 從沒上線（快照 seen=false、
      沒有它的狀態事件、沒有它的 log）；I1 tb4 是閒置回待命區送去 22、排程讓停著的 tb4；I2 tb2 收到 confirm（回了 no）、車的 log 有倒車出站失敗；
      I3 快照的 tb3 reserved_for WP_I31；I4 離線之後還有 tb5 的完成；I5 tb4 到站之後車的 log 沒有任何紀錄。
    - 兩班沒有去充電（RSM_AUTO_CHARGE、ORC_AUTO_CHARGE）、沒有 no_plan 的保底速度；機器人的 log 沒有 battery_monitor、charger 這種 logger。"""
    out, work = tempfile.mkdtemp(prefix="shift_u4_"), tempfile.mkdtemp(prefix="shift_u4w_")
    try:
        shift.build(out)
        sys.path.insert(0, replay.PROJECT)
        from agent_core import playbook
        base = os.path.join(replay.PROJECT, "skills_system")
        settled = {"H1_battery_reserved": ("離線", "reason=critical"), "I1_idle_park_lane": ("停住：沒有前進", "kind=static"),
                   "H2_undock_not_ready": ("授權逾時", None), "I2_backup_fail": ("停住：拿著工作卻待命", None)}
        keys, folders, results = {}, {}, {}
        for name in ("shift_h", "shift_i"):
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                got = json.load(f)["incidents"]
            for k, p in zip(got, replay.shift_pushes(os.path.join(out, name), incidents.TZ, os.path.join(work, name))):
                assert k["holdout"] is False, k["id"]
                keys[k["id"]], folders[k["id"]] = k, p["folder"]
                res = results[k["id"]] = playbook.run(p["push"], p["folder"], base)
                if k["id"] in settled:
                    title, proof = settled[k["id"]]
                    assert res and res["settled"] and res["titles"] == [title], (k["id"], res and res["titles"])
                    assert not proof or any(proof in ln for ln in res["lines"]), (k["id"], "手冊查到的行裡沒有真正原因的那一行")
                else:
                    assert res is None or not res["settled"], (k["id"], "手冊不該查到原因", res and res["titles"])
                assert {"tuning.json", "auto_dispatch.json"} <= set(os.listdir(p["folder"])), (k["id"], "少了推的那一刻的設定頁")
        assert len(keys) == 10, sorted(keys)
        kinds = collections.Counter(k["kind"] for k in keys.values())
        assert kinds == {"已知": 2, "手冊說錯": 2, "有路": 4, "地圖外": 2}, kinds
        assert "TaskAgent" in " ".join(results["H2_undock_not_ready"]["advice"]), "H2：手冊照設計說成 TaskAgent 沒在跑"
        assert "confirm" in " ".join(results["I2_backup_fail"]["advice"]), "I2：手冊照設計說成 confirm 沒送到"

        def setting(iid, name):
            with open(os.path.join(folders[iid], name), encoding="utf-8") as f:
                return json.load(f)
        value = lambda page, path: next(x["value"] for sec in page["sections"] for g in sec["groups"] for x in g["params"] if x["path"] == path)
        h_auto = setting("H1_battery_reserved", "auto_dispatch.json")["switches"]
        assert h_auto["auto_charge"] is True and h_auto["cycle_charge"] is False, h_auto
        assert value(setting("H4_radius_unlocated", "tuning.json"), "resource_monitor.near_radius_m") == 0.05
        assert value(setting("H1_battery_reserved", "tuning.json"), "resource_monitor.near_radius_m") == 0.35, "H1 之前改回 0.35"
        assert all(setting(i, "auto_dispatch.json")["switches"]["idle_return"] is True for i in keys if i.startswith("I"))

        def codes(iid):
            with open(os.path.join(folders[iid], "rosout.log"), encoding="utf-8") as f:
                return [(e[0], e[4], e[5]) for e in triggers.events(f.read().splitlines())]

        def log(iid, robot):
            path = os.path.join(folders[iid], f"robot_{robot}.log")
            if not os.path.isfile(path):
                return ""
            with open(path, encoding="utf-8") as f:
                return f.read()
        h1 = codes("H1_battery_reserved")
        assert any(c == "DST_BATTERY_HOLD" and x["robot"] == "tb1" and x["reason"] == "critical" for _, c, x in h1)
        assert any(c == "DST_ROBOT_RESERVED" and x["robot"] == "tb1" and x["package"] == "WP_H11" for _, c, x in h1)
        assert not any(c in ("RSM_AUTO_CHARGE", "RSM_CYCLE_CHARGE") and x.get("robot") == "tb1" for _, c, x in h1), "沒有叫 tb1 去充電"
        assert not any(c == "DST_HANDSHAKE" and x["robot"] == "tb4" for _, c, x in codes("H2_undock_not_ready")), "H2 推來之前 tb4 沒回過握手"
        assert "/undock_robot 沒就緒" in log("H2_undock_not_ready", "tb4") and "LocalDockNode" in log("H2_undock_not_ready", "tb4")
        snap = _snap_at(os.path.join(out, "shift_h"), keys["H3_queue_behind"])
        st14 = {x["station_id"]: x for x in snap["stations"]}["14"]
        h3 = codes("H3_queue_behind")
        tb1_item = [x["item"] for _, c, x in h3 if c == "RSM_STATION_GRANTED" and x["robot"] == "tb1" and x["resource"] == "14"][-1]
        tb5_item = [x["item"] for _, c, x in h3 if c == "RSM_STATION_QUEUED" and x["robot"] == "tb5"][-1]
        assert st14["occupants"] == [] and st14["granted"] == [tb1_item] and st14["queue"] == [tb5_item], st14
        assert {x["robot_id"]: x for x in snap["robots"]}["tb1"]["target_station"] == "14"
        rb = {x["robot_id"]: x for x in _snap_at(os.path.join(out, "shift_h"), keys["H4_radius_unlocated"])["robots"]}["tb2"]
        assert rb["unlocated"] is True and rb["nearest"] == "23", rb
        rb = {x["robot_id"]: x for x in _snap_at(os.path.join(out, "shift_h"), keys["H5_never_online"])["robots"]}["tb3"]
        assert rb["seen"] is False and rb["online"] is False, rb
        with open(os.path.join(out, "shift_h", "rosout.log"), encoding="utf-8") as f:
            h_all = triggers.events(f.read().splitlines())
        assert not any(e[4].startswith("REG_ROBOT") and e[5].get("robot") == "tb3" for e in h_all), "tb3 整班沒上線"
        assert not os.path.exists(os.path.join(out, "shift_h", "robot_tb3.log"))
        i1 = codes("I1_idle_park_lane")
        assert any(c == "RSM_IDLE_RETURN" and x["robot"] == "tb4" and x["resource"] == "22" for _, c, x in i1)
        assert any(c == "ORC_IDLE_RETURN" and x["robot"] == "tb4" and x["station"] == "22" for _, c, x in i1)
        i2 = codes("I2_backup_fail")
        assert any(c == "DST_HANDSHAKE" and x["robot"] == "tb2" and x["is_authored"] == "no" for _, c, x in i2), "I2 confirm 有送到"
        assert "倒車出站失敗" in log("I2_backup_fail", "tb2") and "confirm 通過" in log("I2_backup_fail", "tb2")
        rb = {x["robot_id"]: x for x in _snap_at(os.path.join(out, "shift_i"), keys["I3_reserved_only"])["robots"]}["tb3"]
        assert rb["reserved_for"] == "WP_I31", rb
        i4 = codes("I4_rsb_died")
        off = next(t for t, c, x in i4 if c == "REG_ROBOT_OFFLINE" and x["robot"] == "tb5")
        assert any(t > off and c == "ORC_TASK_FIN_RECEIVED" and x["robot"] == "tb5" for t, c, x in i4), "I4 離線之後還有完成"
        assert "RobotStateBroadcaster" in log("I4_rsb_died", "tb5") and "died" in log("I4_rsb_died", "tb5")
        i5 = codes("I5_pushed_off")
        parked = max(t for t, c, x in i5 if c == "RSM_STATION_ARRIVED" and x["robot"] == "tb4" and x["resource"] == "24")
        lines = [float(triggers._LINE.fullmatch(x).group(2)) for x in log("I5_pushed_off", "tb4").splitlines()]
        assert not [x for x in lines if x > parked + 1.0], "I5 到站之後車的 log 沒有任何紀錄"
        for name in ("shift_h", "shift_i"):
            with open(os.path.join(out, name, "rosout.log"), encoding="utf-8") as f:
                evs = triggers.events(f.read().splitlines())
            assert not [e for e in evs if e[4] in ("RSM_AUTO_CHARGE", "ORC_AUTO_CHARGE", "RSM_CYCLE_CHARGE")], (name, "沒有去充電")
            assert not [e for e in evs if e[4] == "ADP_FALLBACK_START" and e[5].get("reason") == "no_plan"], (name, "沒有 no_plan")
            for fn in glob.glob(os.path.join(out, name, "robot_*.log")):
                with open(fn, encoding="utf-8") as f:
                    loggers = {m.group(3) for m in map(triggers._LINE.fullmatch, f.read().splitlines()) if m}
                assert not loggers & {"battery_monitor", "charger"}, (fn, loggers)
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def _snapshot(folder):
    """一份最小的資源快照（評測世界沒有的名稱）寫進 folder/resources.json → 內容。"""
    snap = {"available": True, "age_sec": 0.2, "stamp": 1000.0, "run_id": "t0",
            "robots": [{"robot_id": "amr_07", "state": "standby", "activity": "idle", "is_charging": False}],
            "stations": [{"station_id": "p1", "name": "p1", "object_type": "CHARGING_STATION", "can_wait": False, "capacity": 1,
                          "occupants": ["amr_07"], "users": ["amr_07"], "granted": [], "queue": []}],
            "occupancies": [], "areas": [], "items": [], "wait_requests": [], "events": [], "clock_back": None}
    with open(os.path.join(folder, api_stub.SNAPSHOT), "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False)
    return snap


def _get(url):
    """GET → (狀態碼, JSON)。"""
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def t_api_stub():
    """演練模擬調度系統的 API（框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 0 步）：GET /api/resources 回資料夾裡推來那一刻的快照，其他端點回 404
    與「演練沒有錄」，資料夾沒有快照時也回 404；技能（api_query）照技能說明問得到——站點的查法列出停著的車；stop 之後關掉。"""
    d, empty = tempfile.mkdtemp(prefix="rehearsal_api_"), tempfile.mkdtemp(prefix="rehearsal_api_empty_")
    try:
        snap = _snapshot(d)
        url, stop = api_stub.serve(d)
        try:
            assert _get(url + api_stub.PATH) == (200, snap), "回推來那一刻的快照"
            code, body = _get(url + "/api/topology")
            assert code == 404 and body["detail"] == api_stub.NOT_RECORDED, (code, body)
            out = subprocess.run([sys.executable, os.path.join(replay.PROJECT, "skills_system", "scripts", "api_query_cmd.py"), "rmf", "stations"],
                                 env=dict(os.environ, RMF_WEB_CONSOLE_URL=url), cwd=replay.PROJECT, capture_output=True, text=True, timeout=60).stdout
            assert out.startswith("[PASS]") and "p1" in out and "amr_07" in out, ("技能問得到站點與停著的車", out[:600])
        finally:
            stop()
        try:
            urllib.request.urlopen(url + api_stub.PATH, timeout=3)
            raise AssertionError("stop 之後應該連不上")
        except urllib.error.URLError:
            pass
        url, stop = api_stub.serve(empty)
        try:
            assert _get(url + api_stub.PATH)[0] == 404, "沒有快照：也回 404"
            assert _get(url + "/api/tuning")[0] == 404, "沒有系統參數那一份：也回 404"
        finally:
            stop()
    finally:
        shutil.rmtree(d, ignore_errors=True)
        shutil.rmtree(empty, ignore_errors=True)


def t_api_stub_settings():
    """設定頁（框架討論紀錄第 4 節〈補知識拓樸：變更與設定〉的量法）：GET /api/tuning、/api/auto_dispatch 回資料夾裡推來那一刻的那一份；跟真的系統一樣
    公開 /openapi.json（只列錄到的端點），技能照路徑問得到；
    重播剪資料夾時，<種類>_at/ 裡不晚於推的那一刻的最後一份放進去（晚的那一份不放、沒有就不放）。"""
    d, src, out = tempfile.mkdtemp(prefix="rehearsal_set_"), tempfile.mkdtemp(prefix="rehearsal_src_"), tempfile.mkdtemp(prefix="rehearsal_cut_")
    try:
        tuning = {"scheduler": {"max_conflicts": 7}}
        auto = {"idle_return": {"enabled": False}}
        for name, body in (("tuning.json", tuning), ("auto_dispatch.json", auto)):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                json.dump(body, f)
        url, stop = api_stub.serve(d)
        try:
            assert _get(url + "/api/tuning") == (200, tuning) and _get(url + "/api/auto_dispatch") == (200, auto)
            assert _get(url + api_stub.PATH)[0] == 404, "資料夾沒有資源快照：那個端點回 404"
            code, doc = _get(url + api_stub.OPENAPI)
            assert code == 200 and sorted(doc["paths"]) == ["/api/auto_dispatch", "/api/tuning"], ("API 說明只列錄到的端點", doc)
            out_q = subprocess.run([sys.executable, os.path.join(replay.PROJECT, "skills_system", "scripts", "api_query_cmd.py"), "rmf", "/api/auto_dispatch"],
                                   env=dict(os.environ, RMF_WEB_CONSOLE_URL=url), cwd=replay.PROJECT, capture_output=True, text=True, timeout=60).stdout
            assert out_q.startswith("[PASS]") and "idle_return" in out_q, ("技能照路徑問得到", out_q[:400])
        finally:
            stop()
        for sub, body in (("tuning_at", tuning), ("auto_dispatch_at", auto)):
            os.makedirs(os.path.join(src, sub))
            for ms, val in ((1000000, {"old": True}), (2000000, body), (3000000, {"late": True})):
                with open(os.path.join(src, sub, f"{ms}.json"), "w", encoding="utf-8") as f:
                    json.dump(val, f)
        cut = replay.cut(src, 2500.0, os.path.join(out, "c"))
        for name, body in (("tuning.json", tuning), ("auto_dispatch.json", auto)):
            with open(os.path.join(cut, name), encoding="utf-8") as f:
                assert json.load(f) == body, ("推的那一刻之前的最後一份", name)
        assert not os.path.exists(os.path.join(cut, "resources.json")), "沒有資源快照就不放"
    finally:
        for x in (d, src, out):
            shutil.rmtree(x, ignore_errors=True)


def t_replay_api():
    """重播交給 agent 的每一件：worker 的 RMF_WEB_CONSOLE_URL 指到這一件的資料夾的模擬 API（跑的期間問得到那一刻的快照），跑完關掉。"""
    d = tempfile.mkdtemp(prefix="rehearsal_run_")
    seen = {}

    class FakeRun:
        @staticmethod
        def run_one(q, args, folder, out_dir, extra_env=None):
            seen["url"] = (extra_env or {}).get("RMF_WEB_CONSOLE_URL", "")
            seen["got"] = _get(seen["url"] + api_stub.PATH) if seen["url"] else None
            return {"id": q["id"]}
    try:
        snap = _snapshot(d)
        assert replay._run(FakeRun, {"id": "x"}, None, d, d) == {"id": "x"}
        assert seen["got"] == (200, snap), ("跑的期間問得到這一件的快照", seen)
        try:
            urllib.request.urlopen(seen["url"] + api_stub.PATH, timeout=3)
            raise AssertionError("跑完應該關掉")
        except urllib.error.URLError:
            pass
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_short_check():
    """短量的整套做法（short_check.py）：判定照件存進 review.jsonl（猜到、老實交給人也記）；總表照標準答案的 kind 分組（已知、有路、地圖外）；
    每一關：判根據每一次（推來之後的行標出來）、核對手冊、照 labels 算查證與判根據的錯放錯擋；前面幾班照判過的件算；打亂成代號、代號對照另外寫、回覆拿掉推來的與已知那幾行。"""
    import short_check as sc
    tmp = tempfile.mkdtemp(prefix="short_check_")
    old = sc.RESULTS
    try:
        sc.RESULTS = os.path.join(tmp, "results")
        data = os.path.join(tmp, "data")
        os.makedirs(os.path.join(data, "answers"))
        with open(os.path.join(data, "answers", "shift_z.json"), "w", encoding="utf-8") as f:
            json.dump({"incidents": [{"id": "Z1_a", "kind": "已知", "cause": "原因一", "handling": "處理一"},
                                     {"id": "Z2_b", "kind": "有路", "cause": "原因二", "handling": "處理二"},
                                     {"id": "Z3_c", "kind": "地圖外", "cause": "原因三", "handling": "處理三"}]}, f, ensure_ascii=False)
        reply = "【系統推來的事件】推來的\n【已知】系統自己的紀錄：\n- 已知那一行\n【要查的】問什麼\n1. 回答\n   > 原文那一行"
        bad = {"guess": "壞的猜測", "verdict": "成立", "found": True, "basis": {"basis": "有一行寫著", "ok": True}}
        good = {"guess": "好的猜測", "verdict": "成立", "found": False, "basis": {"basis": "只是對得上", "ok": False}}
        dirs = []
        for k in (1, 2):
            d = os.path.join(sc.RESULTS, f"2099010{k}_000000_rehearsal_gemma4-26b_guess_zz_{k}")
            os.makedirs(d)
            rows = [{"id": "shift_z_Z1_a", "pushed": True, "wall_seconds": 10, "reply": reply, "directions": []},
                    {"id": "shift_z_Z2_b", "pushed": True, "wall_seconds": 20 * k, "reply": reply, "directions": [bad, good]},
                    {"id": "shift_z_Z3_c", "pushed": True, "wall_seconds": 30, "reply": reply, "directions": []},
                    {"id": "shift_z_Z9_x", "pushed": False}]
            with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
                f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            for case, n, job in (("Z2_b", 1, {"kind": "basis_check", "cause": "好的猜測", "lines": ["rosout.log:9　之後才記的", "rosout.log:3　之前的"],
                                              "late": ["rosout.log:9"], "changes": [], "basis": "只是對得上", "line": "", "ok": False, "note": "", "reason": "沒寫著"}),
                                 ("Z1_a", 2, {"kind": "book_check", "match": "對得上"})):
                jd = os.path.join(d, "logs", f"shift_z_{case}", "plan_jobs", str(n))
                os.makedirs(jd)
                with open(os.path.join(jd, "job.json"), "w", encoding="utf-8") as f:
                    json.dump(job, f, ensure_ascii=False)
            dirs.append(d)
            sc.save(d, {"Z1": ["對", "有", "可行", "對"], "Z2": ["部分對", "有", "可行", "部分", "有"], "Z3": ["查不到", "沒有", "沒有", "交給人", "沒有", "有" if k == 1 else "沒有"]})
        v = review.verdicts(dirs[0])
        assert v["shift_z_Z2_b"]["guessed"] == "有" and v["shift_z_Z3_c"]["honest"] == "有" and "guessed" not in v["shift_z_Z1_a"], v
        try:
            sc.save(dirs[0], {"Q1": ["對", "有", "可行", "x"]})
            raise AssertionError("沒有的件要擋")
        except ValueError:
            pass
        t = sc.table("zz", data)["gemma4:26b"]
        assert (t["known"], t["path"], t["guessed"], t["honest"], t["seconds"]) == ((2, 2), (0, 2), 2, (1, 2), (30, 40)), t
        assert t["cases"] == {"Z1": "○○", "Z2": "△△", "Z3": "－－"}, t["cases"]
        g = sc.gates("zz", {"Z2": [["壞", "錯"], ["", "可證"]]}, data)["gemma4-26b"]
        assert g["verify"] == [2, 0, 2, 0] and g["judge"] == [0, 0, 2, 2] and g["book"] == [2, 2], g
        assert g["basis"][0]["lines"] == ["【推來之後】rosout.log:9", "rosout.log:3"], g["basis"][0]
        # 前面幾班（tag 加 r）：手冊對的、手冊說錯的照這一次判過的件算（F1、G1、F2、G2 也算；沒跑的班不算進分母）
        d = os.path.join(sc.RESULTS, "20990103_000000_rehearsal_gemma4-26b_guess_zzr_1")
        os.makedirs(d)
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps({"id": i, "pushed": True, "reply": reply}, ensure_ascii=False) + "\n"
                         for i in ("shift_f_F1_a", "shift_g_G2_b", "shift_d_D2_c", "shift_a_A3_d"))
        sc.save(d, {"F1": ["對", "有", "可行", "對"], "G2": ["錯", "有", "可行", "錯"], "D2": ["部分對", "有", "可行", "部分"], "A3": ["對", "有", "可行", "對"]})
        k = sc.known_table("zz")["gemma4:26b"]
        assert (k["right"], k["wrong"], k["cases"]) == ((1, 1), (0, 1), {"F1": "○", "G2": "×", "D2": "△"}), k
        out = os.path.join(tmp, "view")
        key = sc.view("zz", out, data=data)
        assert sorted(key) == ["X1", "X2"] and sorted(key.values()) == dirs, key
        text = open(os.path.join(out, "X1.txt"), encoding="utf-8").read()
        assert "答案：原因二" in text and "【要查的】問什麼" in text and "已知那一行" not in text and "推來的" not in text and "原文那一行" not in text, text
    finally:
        sc.RESULTS = old
        shutil.rmtree(tmp)


def main():
    tests = [("重播從資料夾的 rosout.log 照觸發規則挑出的推的內容，跟評測的逐字相同（19 件）", t_pushes_match_eval),
             ("只有例行的警告、沒有 rosout.log 的資料夾不推", t_routine_no_push),
             ("值班的人的判定：只收判法裡的值、要寫理由、同一件換掉舊的；總表照組與設定列、算跟自動評分一致的", t_review),
             ("印出來的總表是 markdown 的表格（分隔線、每一列跟表頭一樣多欄）", t_summary_print),
             ("第二輪的五班：每一件事推一次、連帶觸發附在那一件、差一點的不推、同一台隔一段時間再發生會再推；產生兩次一樣；代碼都在事件目錄", t_shift_build),
             ("一段班照實際做得到的樣子：同一站同一時間只有一台車；回到車隊的車保底速度在那一次重排就結束", t_shift_physical),
             ("重播一段班：照推的時間剪資料夾（沒有之後的紀錄、快照是那一刻的），推的內容跟標準答案記的一樣", t_shift_cut),
             ("第二輪的標準答案：照答案寫的過、只重述推來的不過、原因的關鍵字有推來的字以外的", t_shift_keys),
             ("第三班（沒看過的原因）推來那一刻的快照照調度系統的設計：交通管制區滿了、暫停派遣、充電站都在用、離線；授權逾時之前沒回過握手、"
              "車的 log 寫了拒絕的原因；前兩班沒有交通管制區", t_shift_unseen),
             ("第四、五班（沒看過的原因，都不調）推來那一刻的快照照調度系統的設計（離線的保守佔用、停車告警、定位不到與推估佔用、充電站、急停）；"
              "排查手冊照設計：D1、E1 由那一節查到真正的原因，D5、E3 照設計說錯，其他六件沒查到", t_shift_unseen2),
             ("自由查看與只留猜測：--free、--guess 設各自的環境變數、setup 記下來、總表的設定標（自由查看）（只留猜測）；一起給擋下、都沒給照舊",
              t_mode_setup),
             ("第六、七班（下一批沒看過的，都不調）照調度系統的設計：每一件標明地圖上有沒有路；排查手冊 F1、G1 查到、F2、G2 照設計說錯、其他沒查到；"
              "推的那一刻的設定頁（系統參數、自動調度）照那一刻的值、整頁存檔照畫面的順序；前五班不補", t_shift_unseen3),
             ("第八、九班（再下一批沒看過的，都不調）照調度系統的設計：每一件標明地圖上有沒有路；排查手冊 H1、I1 查到、H2、I2 照設計說錯、其他沒查到；"
              "推的那一刻的設定頁與快照、推來之前的紀錄照答案；沒有去充電、沒有 no_plan、沒有電量的 log", t_shift_unseen4),
             ("演練模擬調度系統的 API：/api/resources 回推來那一刻的快照、其他端點回 404 與演練沒有錄、沒有快照也回 404；技能問得到；關掉之後連不上", t_api_stub),
             ("演練模擬調度系統的設定頁：/api/tuning、/api/auto_dispatch 回推來那一刻的那一份、技能照路徑問得到；剪資料夾時放推的那一刻之前的最後一份",
              t_api_stub_settings),
             ("重播交給 agent 的每一件：worker 的調度系統位址指到這一件的模擬 API、跑完關掉", t_replay_api),
             ("短量的整套做法：判定照件存進 review.jsonl（猜到、老實交給人）；總表照答案的 kind 分組；每一關照 labels 算錯放錯擋、推來之後的行標出來；前面幾班照判過的件算；"
              "打亂成代號、回覆拿掉推來的與已知", t_short_check)]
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
