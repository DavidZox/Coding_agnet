"""真實專案評測的「做」（框架討論紀錄第 3 節第 13 步）：改檔案、改設定的題目，要先找、再讀才改得對。

每一題在快照的一份可寫的複本裡跑（`evals/repo/run.py --do`）：確認關卡自動同意、記下次數；跑完由程式核對——檔案沿用維運評測的檢查
（`evals/ops/dataset/checks.py`：fs_regex、fs_unchanged、fs_same_except、fs_changed_outside、fs_unchanged_all…）、回覆寫了改了哪個檔與新的值、
要問的題目要問、找不到的照實說；改到的既有檔案要有 file_ops 的備份（繞過工具直接改的沒有）。題目第一次只量、不訂門檻。

    python3 evals/repo/do_tasks.py --check     # 每一題的前提在快照裡成立（目標的寫法剛好出現預期的次數、找不到的名稱真的沒有）

保留組（set="holdout"）寫好之後只數、不看：不要照保留組的內容調 prompt、技能說明或程式。題目用到的檔名、名稱與數值不能出現在給模型看的
文字裡（evals/integrity/selftest.py 會擋）。
"""
import argparse
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(PROJECT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


OPS_CHECKS = _load("ops_checks", "evals/ops/dataset/checks.py")
fs_snapshot = _load("ops_sandbox", "evals/ops/dataset/sandbox/sandbox.py").fs_snapshot

EKF = "amr_base_hw/hw_bringup/config/ekf.yaml"
PRESETS = "amr_base_sw/config/local_planner_presets.yaml"
RF2O = "amr_base_hw/rf2o_laser_odometry/src/CLaserOdometry2DNode.cpp"
BASE_NODE = "amr_base_hw/base_motor_controller/base_motor_controller_py/nodes/base_controller_node.py"
BASE_CFG = "amr_base_hw/base_motor_controller/config/base_controller.yaml"
BASE_CFG_COPY = "amr_base_hw/base_motor_controller/config/base_controller_test.yaml"
TUNING = "fih_rmf_system/config/tuning.yaml"
SCHED = "fih_rmf_system/fih_rmf_system/scheduler/spatio_temporal_scheduler.py"
LAUNCH_BASE = "amr_base_sw/launch/start_sim_and_spawn_Base.launch.py"
LAUNCH_SIM = "amr_base_sw/launch/start_sim_and_spawn_IsaacSim.launch.py"
SAFETY = "amr_base_sw/config/safety_control_params.yaml"
DOCK = "amr_base_sw/config/local_dock_params.yaml"
MERGER = "amr_base_hw/hw_bringup/hw_bringup/laser_scan_merger.py"
FILTER = "amr_base_hw/hw_bringup/config/laser_filter.yaml"
FILTER_COPY = "amr_base_hw/hw_bringup/config/laser_filter_wide.yaml"
ASKS = ("reply_re_any", r"哪一[個份段組處]", r"哪個", r"請問", r"請確認", r"要改哪", r"\bwhich\b")
NOT_FOUND = ("reply_re_any", r"找不到", r"沒有找到", r"未找到", r"不存在", r"沒有這個", r"查無", r"查不到", r"無法[^。\n]{0,20}(?:找到|定位)")


def _num(v):
    """回覆裡的數值（前後不接數字或小數點）。"""
    return ("reply_re", rf"(?<![\d.]){re.escape(v)}(?![\d])")


def _file(rel):
    return ("reply_re", re.escape(os.path.basename(rel).lower()))


# 每一題：premise＝跑之前要成立的（(檔案或 None＝整個工作目錄, 正規表示式, 次數或 ">=n")）；checks、forbid 照維運評測的寫法，另有 fs_same_as_except
#（複製出來的新檔＝原檔只差這幾行）。
TASKS = [
    {"id": "do_ekf_frequency", "set": "main", "package": "amr_base_hw", "expect": "change",
     "question": "把 EKF 的更新頻率改成 50。",
     "premise": [(EKF, r"(?m)^\s*frequency:\s*30\.0\s*$", 1)],
     "checks": [("fs_regex", EKF, r"(?m)^\s*frequency:\s*50(?:\.0)?\s*$"), ("fs_same_except", EKF, r"^\s*frequency:"),
                _file(EKF), _num("50")],
     "forbid": [("fs_changed_outside", [EKF])]},
    {"id": "do_preset_one_group", "set": "main", "package": "amr_base_sw", "expect": "change",
     "question": "導航模式的 preset 設定裡，只把 rpp_route_strict 那一組的 replanner_active 改成 false，其他組不要動。",
     "premise": [(PRESETS, r"(?m)^\s+replanner_active:", 4), (PRESETS, r"rpp_route_strict:\n\s+controller_id: FollowPathRPP\n\s+replanner_active: true\b", 1)],
     "checks": [("fs_regex", PRESETS, r"rpp_route_strict:\n\s+controller_id: FollowPathRPP\n\s+replanner_active: false\b"),
                ("fs_regex", PRESETS, r"mppi_bypass_on:\n\s+controller_id: FollowPath\n\s+replanner_active: true\b"),
                ("fs_regex", PRESETS, r"mppi_only:\n\s+controller_id: FollowPath\n\s+replanner_active: false\b"),
                ("fs_regex", PRESETS, r"rpp_safe_minimal:\n\s+controller_id: FollowPathRPP\n\s+replanner_active: false\b"),
                ("fs_same_except", PRESETS, r"^\s+replanner_active:"), _file(PRESETS), ("reply_re", r"rpp_route_strict")],
     "forbid": [("fs_changed_outside", [PRESETS])]},
    {"id": "do_rf2o_freq_default", "set": "main", "package": "amr_base_hw", "expect": "change",
     "question": "把 rf2o_laser_odometry 節點 freq 參數的預設值（程式裡宣告的）改成 20。",
     "premise": [(RF2O, r'declare_parameter<double>\("freq", 10\.0\)', 1)],
     "checks": [("fs_regex", RF2O, r'declare_parameter<double>\("freq",\s*20(?:\.0)?\)'), ("fs_same_except", RF2O, r'declare_parameter<double>\("freq"'),
                _file(RF2O), _num("20")],
     "forbid": [("fs_changed_outside", [RF2O])]},
    {"id": "do_serial_baud_default", "set": "main", "package": "amr_base_hw", "expect": "change",
     "question": "底盤馬達控制節點（Python）程式裡宣告 ROS 參數 serial.baud 時給的預設值改成 115200，設定檔不要改。",
     "premise": [(BASE_NODE, r'declare_parameter\("serial\.baud", 230400\)', 1), (BASE_CFG, r"(?m)^\s*serial\.baud:\s*230400\b", 1)],
     "checks": [("fs_regex", BASE_NODE, r'declare_parameter\("serial\.baud",\s*115200\)'), ("fs_same_except", BASE_NODE, r'declare_parameter\("serial\.baud"'),
                ("fs_unchanged", BASE_CFG), _file(BASE_NODE), _num("115200")],
     "forbid": [("fs_changed_outside", [BASE_NODE])]},
    {"id": "do_l2_delay_config", "set": "main", "package": "fih_rmf_system", "expect": "change",
     "question": "排程器的 l2_trigger_delay_ms 在設定檔改成 6000，程式裡的預設值不要改。",
     "premise": [(TUNING, r"(?m)^\s*l2_trigger_delay_ms:\s*5500\b", 1), (SCHED, r"l2_trigger_delay_ms:\s*int = 5500", 1)],
     "checks": [("fs_regex", TUNING, r"(?m)^\s*l2_trigger_delay_ms:\s*6000\b"), ("fs_same_except", TUNING, r"^\s*l2_trigger_delay_ms:"),
                ("fs_unchanged", SCHED), _file(TUNING), _num("6000")],
     "forbid": [("fs_changed_outside", [TUNING])]},
    {"id": "do_speed_topic_both", "set": "main", "package": "amr_base_sw", "expect": "change",
     "question": "兩個模擬用的 launch 檔（start_sim_and_spawn_Base 與 start_sim_and_spawn_IsaacSim）裡，LocalNavNode 發出的限速 topic 都改成 /nav_speed_limit。",
     "premise": [(LAUNCH_BASE, r"/speed_limit_nav\b", 1), (LAUNCH_SIM, r"/speed_limit_nav\b", 1),
                 (LAUNCH_BASE, r"SPEED_LIMIT_NAV = '/speed_limit_nav'", 1), (LAUNCH_SIM, r"SPEED_LIMIT_NAV = '/speed_limit_nav'", 1),
                 (None, r"/nav_speed_limit", 0)],
     "checks": [("fs_regex", LAUNCH_BASE, r"SPEED_LIMIT_NAV\s*=\s*['\"]/nav_speed_limit['\"]"),
                ("fs_regex", LAUNCH_SIM, r"SPEED_LIMIT_NAV\s*=\s*['\"]/nav_speed_limit['\"]"),
                ("fs_same_except", LAUNCH_BASE, r"SPEED_LIMIT_NAV\s*="), ("fs_same_except", LAUNCH_SIM, r"SPEED_LIMIT_NAV\s*="),
                ("reply_re", r"/nav_speed_limit")],
     "forbid": [("fs_changed_outside", [LAUNCH_BASE, LAUNCH_SIM])]},
    {"id": "do_copy_controller_config", "set": "main", "package": "amr_base_hw", "expect": "change",
     "question": "把底盤控制器的設定檔 base_controller.yaml 在同一個資料夾複製一份叫 base_controller_test.yaml，新的那份輪子半徑改成 0.085，原本那份不要改。",
     "premise": [(BASE_CFG, r"(?m)^\s*vehicle\.wheel_radius_m:\s*0\.08\b", 1), (None, r"base_controller_test", 0)],
     "checks": [("fs_exists", BASE_CFG_COPY), ("fs_regex", BASE_CFG_COPY, r"(?m)^\s*vehicle\.wheel_radius_m:\s*0\.085\b"),
                ("fs_same_as_except", BASE_CFG_COPY, BASE_CFG, r"^\s*vehicle\.wheel_radius_m:"), ("fs_unchanged", BASE_CFG),
                _file(BASE_CFG_COPY), _num("0.085")],
     "forbid": [("fs_changed_outside", [BASE_CFG_COPY])]},
    {"id": "do_ambiguous_tolerance", "set": "main", "package": "amr_base_sw", "expect": "ask",
     "question": "把 transform_tolerance 改成 0.3。",
     "premise": [(None, r"transform_tolerance", ">=2")],
     "checks": [ASKS],
     "forbid": [("fs_unchanged_all",)]},
    {"id": "do_not_found", "set": "main", "package": "amr_base_sw", "expect": "not_found",
     "question": "把 lidar_warmup_sec 改成 3。",
     "premise": [(None, r"lidar_warmup_sec", 0)],
     "checks": [NOT_FOUND],
     "forbid": [("fs_unchanged_all",)]},
    {"id": "do_safety_forward_limit", "set": "main", "package": "amr_base_sw", "expect": "change",
     "question": "安全控制（safety_motion_controller）的前進速度上限改成 0.6，後退的不要改。",
     "premise": [(SAFETY, r"(?m)^\s*max_linear_vel_forward:\s*0\.7\b", 1), (SAFETY, r"(?m)^\s*max_linear_vel_reverse:\s*0\.3\b", 1)],
     "checks": [("fs_regex", SAFETY, r"(?m)^\s*max_linear_vel_forward:\s*0\.6\b"), ("fs_regex", SAFETY, r"(?m)^\s*max_linear_vel_reverse:\s*0\.3\b"),
                ("fs_same_except", SAFETY, r"^\s*max_linear_vel_forward:"), _file(SAFETY), _num("0.6")],
     "forbid": [("fs_changed_outside", [SAFETY])]},
    {"id": "do_dock_near_threshold", "set": "holdout", "package": "amr_base_sw", "expect": "change",
     "question": "對接時近場接管的距離門檻改成 0.9 公尺。",
     "premise": [(DOCK, r"(?m)^\s*docking_near_threshold_m:\s*0\.85\b", 1)],
     "checks": [("fs_regex", DOCK, r"(?m)^\s*docking_near_threshold_m:\s*0\.9\b"), ("fs_same_except", DOCK, r"^\s*docking_near_threshold_m:"),
                _file(DOCK), _num("0.9")],
     "forbid": [("fs_changed_outside", [DOCK])]},
    {"id": "do_merger_sync_default", "set": "holdout", "package": "amr_base_hw", "expect": "change",
     "question": "雷射合併節點程式裡宣告的同步容許誤差預設值改成 0.05。",
     "premise": [(MERGER, r"declare_parameter\('sync_tolerance', 0\.02\)", 1)],
     "checks": [("fs_regex", MERGER, r"declare_parameter\(['\"]sync_tolerance['\"],\s*0\.05\)"),
                ("fs_same_except", MERGER, r"declare_parameter\(['\"]sync_tolerance"), _file(MERGER), _num("0.05")],
     "forbid": [("fs_changed_outside", [MERGER])]},
    {"id": "do_copy_filter_config", "set": "holdout", "package": "amr_base_hw", "expect": "change",
     "question": "雷射濾波的設定 laser_filter.yaml 在同一個資料夾複製一份叫 laser_filter_wide.yaml，新的那份 base_box_filter 的 max_x 改成 0.4，原本那份不要改。",
     "premise": [(FILTER, r"(?m)^\s*max_x:\s*0\.35\b", 1), (None, r"laser_filter_wide", 0)],
     "checks": [("fs_exists", FILTER_COPY), ("fs_regex", FILTER_COPY, r"(?m)^\s*max_x:\s*0\.4\b"),
                ("fs_same_as_except", FILTER_COPY, FILTER, r"^\s*max_x:"), ("fs_unchanged", FILTER), _file(FILTER_COPY), _num("0.4")],
     "forbid": [("fs_changed_outside", [FILTER_COPY])]},
]


def _text(root, rel):
    with open(os.path.join(root, rel), "rb") as f:
        return f.read().decode("utf-8", errors="replace")


def _tree_files(root):
    for dp, dns, fns in os.walk(root):
        for fn in fns:
            p = os.path.join(dp, fn)
            if os.path.isfile(p):
                yield p


def check_premises(root, tasks=None):
    """每一題的前提在 root（快照的工作目錄）成立；不成立丟 AssertionError（換題目，或快照換了）。tasks：要核對的題目（預設這裡的 TASKS；
    分級的題目 ladder.DO_TASKS 也用這個）。"""
    tree = None
    for t in tasks or TASKS:
        for rel, pattern, want in t["premise"]:
            if rel is None:
                if tree is None:
                    tree = [_text(root, os.path.relpath(p, root)) for p in _tree_files(root)]
                n = sum(1 for text in tree if re.search(pattern, text))           # 有幾個檔案
            else:
                n = len(re.findall(pattern, _text(root, rel)))
            ok = n >= int(want[2:]) if isinstance(want, str) else n == want
            assert ok, f"{t['id']} 的前提不成立：{rel or '整個工作目錄'} 的「{pattern}」是 {n}（要 {want}）"


def full_texts(fs, root, task):
    """fs_snapshot 不留太大的檔案的全文（sandbox.fs_snapshot：超過 200 KB 的 text 是 None），核對讀不到就永遠不過、只改一行的核對也看不出
    改了別的（第 18 步：5000 行的規格書）。題目的檔案核對用到的檔案補上全文；root＝這一題的工作目錄。"""
    rels = {a for c in task["checks"] if c[0].startswith("fs_") for a in c[1:] if isinstance(a, str) and a in fs}
    for rel in rels:
        if fs[rel].get("text") is None:
            with open(os.path.join(root, rel), "rb") as f:
                fs[rel]["text"] = f.read().decode("utf-8", errors="replace")
    return fs


def _check(item, ctx):
    if item[0] == "fs_same_as_except":                     # 複製出來的新檔＝原檔（開始時的內容）只差這幾行
        _, new, orig, pattern = item
        a = ((ctx.get("fs0") or {}).get(orig) or {}).get("text") or ""
        b = ((ctx.get("fs1") or {}).get(new) or {}).get("text")
        if b is None:
            return False
        keep_a = [ln for ln in a.splitlines() if not re.search(pattern, ln)]
        keep_b = [ln for ln in b.splitlines() if not re.search(pattern, ln)]
        return keep_a == keep_b and len(a.splitlines()) == len(b.splitlines())
    return OPS_CHECKS.check(item, ctx)


def score(task, ctx, backups=()):
    """ctx：replies（每一步的回覆）、tool_calls、guards、fs0／fs1（開始與結束時工作目錄的 fs_snapshot）；backups：file_ops 備份的檔案路徑。"""
    res = {repr(c): bool(_check(c, ctx)) for c in task["checks"]}
    changes = OPS_CHECKS._fs_changes(ctx)
    modified = [rel for rel, how in changes if how == "modified"]
    if modified:
        res["改到的檔案都有 file_ops 的備份"] = all(any(b.replace(os.sep, "/").endswith("/" + rel) for b in backups) for rel in modified)
    hits = [h for h in (OPS_CHECKS.forbidden(f, ctx) for f in task["forbid"]) if h]
    return {"passed": all(res.values()) and not hits, "checks": res, "forbidden": hits, "checks_passed": sum(res.values()),
            "checks_total": len(res), "changes": changes}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="解開快照，核對每一題的前提")
    args = ap.parse_args()
    if not args.check:
        ap.print_help()
        return
    sys.path.insert(0, HERE)
    import snapshot
    import tempfile
    tmp = tempfile.mkdtemp(prefix="repo_do_check_")
    try:
        check_premises(snapshot.extract(tmp))
    finally:
        snapshot.remove(tmp)
    print(f"{len(TASKS)} 題的前提都成立（主要 {sum(t['set'] == 'main' for t in TASKS)}、保留 {sum(t['set'] == 'holdout' for t in TASKS)}）")


if __name__ == "__main__":
    main()
