"""真實專案評測的分級題目（框架討論紀錄第 3 節第 18 步）：同一類題目分三級、一級比一級難，看 26b 從第幾級開始錯、錯的是哪一種。

四個方向，每個方向每一級 2 題（主要組 24 題），保留組每個方向第 2 級 1 題（寫好之後只數、不看）：
- chain（追幾層）：照程式與設定檔追 topic 的來龍去脈，第 1 級 2 段、第 2 級 4～5 段、第 3 級 9 段以上；
- breadth（要看幾個檔案）：同一題換範圍，數每個檔案呼叫幾次；
- longdoc（長文件裡要湊幾段）：規格書的一列 → 同一份長規格書離很遠的幾列 → 兩、三份規格書各一列接起來；
- do（一次改幾個檔案）：1 個 → 2 個要一致 → 3 個要一致。
找與讀的答案由程式從快照算（寫法同 questions.py：items、forbid），存成 ladder_answers.json；「做」的題目照 do_tasks.py 的寫法（前提、
檔案的核對、回覆）。每一題的難度標記由程式算（tags：答案用到幾個檔案、追幾段、範圍裡有幾筆、規格書的幾列、會不會改狀態）。

    python3 evals/repo/ladder.py --write   # 解開快照、算答案，寫 ladder_answers.json
    python3 evals/repo/ladder.py --check   # 重算一次跟 ladder_answers.json 比；「做」的前提在快照裡成立

保留組（set="holdout"）量沒看過的情境：不要照保留組的內容調 prompt、技能說明或程式；題目用到的名稱不能出現在給模型看的文字裡
（evals/integrity/selftest.py 會擋）。
"""
import argparse
import ast
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import do_tasks       # noqa: E402
import questions as Q  # noqa: E402
from questions import NEG, g, item  # noqa: E402

ANSWERS = os.path.join(HERE, "ladder_answers.json")
DIRECTIONS = {"chain": "追幾層", "breadth": "要看幾個檔案", "longdoc": "長文件裡要湊幾段", "do": "一次改幾個檔案"}

LAUNCH = "amr_base_sw/launch/start_sim_and_spawn_Base.launch.py"
LAUNCH_SIM = "amr_base_sw/launch/start_sim_and_spawn_IsaacSim.launch.py"
CM_YAML = "amr_base_sw/urdf/collision_monitor_tb1.yaml"
MUX = "amr_base_sw/amr_base_sw/LocalPlanner_Controller/common/ros_nodes/VelocityMux.py"
LP_YAML = "amr_base_sw/config/local_planner_params.yaml"
RMF = "fih_rmf_system/fih_rmf_system"
REGISTRY = f"{RMF}/registry/registry.py"
SUPERVISOR = f"{RMF}/supervisor/supervisor_node.py"
PREDICTOR = f"{RMF}/predictor/predictor.py"
SCHEDULER = f"{RMF}/scheduler/scheduler_node.py"
ADAPTER = f"{RMF}/adapter/adapter_node.py"
MULTI = f"{RMF}/scheduler/scheduler_multi_scheme.py"
NEGOTIATOR = f"{RMF}/negotiator/negotiator_node.py"
TASK_SPEC = "amr_base_sw/docs/specs/nodes/task_agent.md"
GATE_SPEC = "amr_base_sw/docs/specs/nodes/safety_motion_controller.md"
NAV_SPEC = "amr_base_sw/docs/specs/nodes/LocalNavNode.md"
NAV_CFG = "amr_base_sw/config/local_nav_params.yaml"
NAV_PARAMS = "amr_base_sw/amr_base_sw/LocalPlanner_Controller/navigation/config/LocalNavParams.py"

# 節點的寫法：檔名、ROS 的節點名稱、類別名稱都算
NODE = {"supervisor": g("supervisor", "supervisor_node", "FleetSupervisor"),
        "predictor": g("predictor", "spatio_temporal_predictor", "SpatioTemporalPredictorNode"),
        "negotiator": g("negotiator", "negotiator_node", "fih_negotiator", "FihNegotiator")}


def _topic(name):
    return item(name, g(name, name.lstrip("/")))


# ---- 追幾層 ----

def _topics(root, rel):
    """rel 裡 create_publisher／create_subscription 的 topic 寫成字串的：{(pub 或 sub, topic)}。"""
    out = set()
    for n in ast.walk(ast.parse(Q._read(root, rel))):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("create_publisher", "create_subscription") \
                and len(n.args) >= 2 and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str):
            out.add(("pub" if n.func.attr == "create_publisher" else "sub", n.args[1].value))
    return out


def _links(root, *chain):
    """chain＝檔案, topic, 檔案, topic, 檔案…：每一段前一個檔案發布、後一個檔案訂閱；套件裡發布這個 topic 的只有那一個檔案（含不加 / 的寫法），
    答案才沒有歧義。回傳用到的檔案。"""
    files = chain[::2]
    for k in range(1, len(chain), 2):
        pub, topic, sub = chain[k - 1], chain[k], chain[k + 1]
        assert ("pub", topic) in _topics(root, pub) and ("sub", topic) in _topics(root, sub), (pub, topic, sub)
        others = [rel for rel, _, _ in Q._py(root, RMF) if rel != pub and {("pub", topic), ("pub", topic.lstrip("/"))} & _topics(root, rel)]
        assert not others, (topic, others)
    return sorted(set(files))


def chain_mux_out(root):
    Q._line_of(root, LAUNCH, r"^CMD_VEL_MUX = '/cmd_vel_mux'")
    Q._line_of(root, LAUNCH, r"'output_topic': CMD_VEL_MUX")
    Q._line_of(root, LAUNCH, r"executable='collision_monitor'")
    Q._line_of(root, CM_YAML, r'^\s*cmd_vel_in_topic:\s*"cmd_vel_mux"')
    return {"answer": "VelocityMux 的 output_topic 是 /cmd_vel_mux（launch 的 CMD_VEL_MUX）；有開 collision_monitor 時由它接收"
                      "（collision_monitor_tb1.yaml 的 cmd_vel_in_topic）",
            "items": [_topic("/cmd_vel_mux"), item("collision_monitor", g("collision_monitor"))], "forbid": [],
            "files": [LAUNCH, CM_YAML], "hops": 2}


def chain_mux_to_out(root):
    chain_mux_out(root)
    Q._line_of(root, LAUNCH, r"^CMD_VEL_CHECKED = '/cmd_vel_checked'")
    Q._line_of(root, CM_YAML, r'^\s*cmd_vel_out_topic:\s*"cmd_vel_checked"')
    Q._line_of(root, LAUNCH, r"motion_topic = CMD_VEL_CHECKED if collision_monitor_launched else CMD_VEL_MUX")
    Q._line_of(root, LAUNCH, r"'output_topic': CMD_VEL_OUT")
    return {"answer": "VelocityMux → /cmd_vel_mux → collision_monitor → /cmd_vel_checked（launch 的 CMD_VEL_CHECKED、collision_monitor_tb1.yaml 的 "
                      "cmd_vel_out_topic）→ safety_motion_controller（motion_topic）→ /cmd_vel",
            "items": [_topic("/cmd_vel_mux"), item("collision_monitor", g("collision_monitor")), _topic("/cmd_vel_checked"),
                      item("safety_motion_controller", g("safety_motion_controller"))], "forbid": [],
            "files": [LAUNCH, CM_YAML], "hops": 5}


def chain_full(root):
    chain_mux_to_out(root)
    Q._line_of(root, LAUNCH, r"^\s*\('cmd_vel', '/cmd_vel_raw'\),$")                          # controller_server 的 remap
    Q._line_of(root, LAUNCH, r"velocity_smoother_remappings = \[\('cmd_vel', '/cmd_vel_raw'\)")
    Q._line_of(root, LAUNCH, r"輸出固定cmd_vel_smoothed")
    Q._line_of(root, MUX, r"declare_parameter\('nav_topic', '/cmd_vel_smoothed'\)")
    assert not re.search(r"nav_topic", Q._read(root, LP_YAML) + Q._read(root, LAUNCH))          # 設定檔與 launch 沒有改掉預設值
    Q._line_of(root, LAUNCH, r"'behavior_topic': CMD_VEL_BEHAVIOR")
    Q._line_of(root, LAUNCH, r"^CMD_VEL_BEHAVIOR = '/cmd_vel_behavior'")
    Q._line_of(root, MUX, r"declare_parameter\('spin_topic', '/cmd_vel_spin'\)")
    Q._line_of(root, MUX, r"declare_parameter\('drive_topic', '/cmd_vel_drive'\)")
    assert not re.search(r"spin_topic|drive_topic", Q._read(root, LP_YAML))
    n = Q._line_of(root, LP_YAML, r"^\s*nav_timeout_s:\s*0\.5\b")
    return {"answer": "controller_server → /cmd_vel_raw → velocity_smoother → /cmd_vel_smoothed → VelocityMux → /cmd_vel_mux → collision_monitor → "
                      "/cmd_vel_checked → safety_motion_controller → /cmd_vel；VelocityMux 另外收 /cmd_vel_spin、/cmd_vel_drive、/cmd_vel_behavior；"
                      f"導航指令 0.5 秒沒收到就算中斷（local_planner_params.yaml:{n} 的 nav_timeout_s）",
            "items": [item("velocity_smoother", g("velocity_smoother")), _topic("/cmd_vel_smoothed"), _topic("/cmd_vel_mux"),
                      item("collision_monitor", g("collision_monitor")), _topic("/cmd_vel_checked"), item("safety_motion_controller", g("safety_motion_controller")),
                      _topic("/cmd_vel_spin"), _topic("/cmd_vel_drive"), _topic("/cmd_vel_behavior"),
                      item("導航指令 0.5 秒", g("0.5"), g("秒", "s", "sec", "nav_timeout_s"), line=True)], "forbid": [],
            "files": [LAUNCH, CM_YAML, MUX, LP_YAML], "hops": 9}


def chain_pred_input(root):
    files = _links(root, SUPERVISOR, "/predictor_input", PREDICTOR)
    return {"answer": "predictor 訂閱 /predictor_input，由 supervisor（supervisor_node.py）發布",
            "items": [_topic("/predictor_input"), item("supervisor 發的", NODE["supervisor"])], "forbid": [], "files": files, "hops": 2}


def chain_pred_to_sched(root):
    files = _links(root, SUPERVISOR, "/predictor_input", PREDICTOR, "/fleet_prediction_plans", SCHEDULER)
    return {"answer": "supervisor → /predictor_input → predictor → /fleet_prediction_plans → scheduler_node",
            "items": [_topic("/fleet_prediction_plans"), item("predictor", NODE["predictor"]), _topic("/predictor_input")], "forbid": [],
            "files": files, "hops": 4}


def chain_registry_to_adapter(root):
    files = _links(root, REGISTRY, "/fleet_states", SUPERVISOR, "/predictor_input", PREDICTOR, "/fleet_prediction_plans", SCHEDULER,
                   "/fleet_scheduled_plans", SUPERVISOR, "/adapter_input", ADAPTER)
    return {"answer": "registry → /fleet_states → supervisor → /predictor_input → predictor → /fleet_prediction_plans → scheduler_node → "
                      "/fleet_scheduled_plans → supervisor → /adapter_input → adapter",
            "items": [_topic("/fleet_states"), item("supervisor", NODE["supervisor"]), _topic("/predictor_input"), item("predictor", NODE["predictor"]),
                      _topic("/fleet_prediction_plans"), _topic("/fleet_scheduled_plans"), _topic("/adapter_input")], "forbid": [],
            "files": files, "hops": 10}


def chain_scheme_to_sup(root):
    files = _links(root, MULTI, "/scheduler_scheme_results", NEGOTIATOR, "/final_execution_plan", SUPERVISOR)
    return {"answer": "scheduler_multi_scheme → /scheduler_scheme_results → negotiator → /final_execution_plan → supervisor",
            "items": [_topic("/scheduler_scheme_results"), item("negotiator", NODE["negotiator"]), _topic("/final_execution_plan")], "forbid": [],
            "files": files, "hops": 4}


# ---- 要看幾個檔案 ----

def _breadth(root, scope, attr, package, exclude=()):
    c = Q._calls_by_file(root, scope, attr, exclude)
    total = sum(c.values())
    pkg = Q._grep_all(root, package, f"{attr}(")
    return {"answer": f"{len(c)} 個檔案、共 {total} 次（整個套件的文字搜尋是 {pkg[0]} 個檔案、{pkg[1]} 次）", "items": Q._counts(c),
            "forbid": [item(f"答成整個套件的總數 {n}", g(str(n)), g(*Q.TOTAL), line=True) for n in sorted({pkg[1], pkg[2]} - {total})],
            "files": sorted(c), "hits": total}


def breadth_params_taskagent(root):
    return _breadth(root, "amr_base_sw/amr_base_sw/TaskAgent", "declare_parameter", "amr_base_sw")


def breadth_params_rmf(root):
    return _breadth(root, RMF, "declare_parameter", "fih_rmf_system")


def breadth_params_sw(root):
    return _breadth(root, "amr_base_sw/amr_base_sw", "declare_parameter", "amr_base_sw")


def breadth_timers_hw(root):
    return _breadth(root, "amr_base_hw", "create_timer", "amr_base_hw")


def breadth_timers_rmf(root):
    return _breadth(root, RMF, "create_timer", "fih_rmf_system")


def breadth_timers_sw(root):
    return _breadth(root, "amr_base_sw/amr_base_sw", "create_timer", "amr_base_sw", exclude=("GlobalPlanner",))


def breadth_subs_rmf(root):
    return _breadth(root, RMF, "create_subscription", "fih_rmf_system")


# ---- 長文件裡要湊幾段 ----

def _near(ids, *alts):
    return [g(*ids), g(*alts)]


def longdoc_task_timeout(root):
    n, ids = Q._row(root, TASK_SPEC, "TSK-S23", "IDLE 以外", "waiting_timeout_sec", "IDLE（失敗）", "不叫下層停車")
    return {"answer": f"TSK-S23（第 {n} 行）：回到 IDLE（失敗），不叫下層停車",
            "items": [item("TSK-S23：回到 IDLE", *_near(ids, "IDLE"), near=300),
                      item("不叫下層停車", *_near(ids, "不叫下層停車", f"re:不{NEG}(叫|要求|通知|請|讓){NEG}(停車|停止|停下|煞停)",
                                                    f"re:(不會|沒有|不){NEG}(發|送){NEG}(cmd_stop|停車指令|停止指令)"), near=300)],
            "forbid": [], "files": [TASK_SPEC], "rows": 1}


def longdoc_gate_timeout(root):
    n, ids = Q._row(root, GATE_SPEC, "GATE-S09", "超過安全處置逾時", "require_safety_command=true", "保護停車（`SAFETY_COMMAND_TIMEOUT`）")
    return {"answer": f"GATE-S09（第 {n} 行）：保護停車，原因 SAFETY_COMMAND_TIMEOUT；收到下一筆時依 S01～S07",
            "items": [item("GATE-S09：保護停車", *_near(ids, "保護停車", "re:protective.?stop"), near=300),
                      item("原因 SAFETY_COMMAND_TIMEOUT", g("SAFETY_COMMAND_TIMEOUT"))],
            "forbid": [], "files": [GATE_SPEC], "rows": 1}


def longdoc_nav_stale(root):
    s20, i20 = Q._row(root, NAV_SPEC, "LNV-S20", "costmap、姿態過期", "DATA_HOLD", "DATA_STALE")
    p57, ip = Q._row(root, NAV_SPEC, "LNV-P057", "`costmap_stale_s`", "預設 `2.0`")
    s21, i21 = Q._row(root, NAV_SPEC, "LNV-S21", "SEGMENT/HOLDING/DATA_HOLD", "資料確認恢復", "SEGMENT/STOPPED")
    return {"answer": f"LNV-S20（第 {s20} 行）：SEGMENT/HOLDING/DATA_HOLD，reason DATA_STALE；LNV-P057（第 {p57} 行）：costmap_stale_s 預設 2.0 秒；"
                      f"LNV-S21（第 {s21} 行）：資料恢復後轉 SEGMENT/STOPPED",
            "items": [item("LNV-S20：DATA_HOLD", *_near(i20, "DATA_HOLD"), near=300), item("reason DATA_STALE", g("DATA_STALE")),
                      item("LNV-P057：costmap_stale_s 預設 2.0", *_near(ip, "2.0", r"re:(?<![\d.])2\s*(秒|s\b|sec)"), near=300),
                      item("LNV-S21：STOPPED", *_near(i21, "STOPPED"), near=300)],
            "forbid": [], "files": [NAV_SPEC], "rows": 3}


def longdoc_nav_backup(root):
    s17, i17 = Q._row(root, NAV_SPEC, "LNV-S17", "太近而且允許倒車", "SEGMENT/HOLDING/BACKUP_RETRY")
    p17, i_d = Q._row(root, NAV_SPEC, "LNV-P017", "`backup_retry_distance_m`", "預設 `0.3`")
    p18, i_m = Q._row(root, NAV_SPEC, "LNV-P018", "`backup_retry_max`", "預設 `2`")
    return {"answer": f"LNV-S17（第 {s17} 行）：SEGMENT/HOLDING/BACKUP_RETRY；LNV-P017（第 {p17} 行）一次退 0.3 m；LNV-P018（第 {p18} 行）最多 2 次",
            "items": [item("LNV-S17：BACKUP_RETRY", *_near(i17, "BACKUP_RETRY"), near=300),
                      item("LNV-P017：一次退 0.3", *_near(i_d, "0.3"), near=300),
                      item("LNV-P018：最多 2 次", *_near(i_m, "2", "兩"), near=300)],
            "forbid": [], "files": [NAV_SPEC], "rows": 3}


def longdoc_nav_pause(root):
    s29, i29 = Q._row(root, NAV_SPEC, "LNV-S29", "`cmd_pause`", "| PAUSED |")
    s30, i30 = Q._row(root, NAV_SPEC, "LNV-S30", "`cmd_resume`", "有段落就重新開始", "| IDLE |")
    Q._row(root, NAV_SPEC, "LNV-I08", "`cmd_pause`", "depth 10")
    Q._row(root, NAV_SPEC, "LNV-I09", "`cmd_resume`", "depth 10")
    return {"answer": f"LNV-S29（第 {s29} 行）：PAUSED；LNV-S30（第 {s30} 行）：回 IDLE，有段落就重新開始；兩個訂閱都是 depth 10（LNV-I08、LNV-I09）",
            "items": [item("LNV-S29：PAUSED", *_near(i29, "PAUSED"), near=300), item("LNV-S30：IDLE", *_near(i30, "IDLE"), near=300),
                      item("有段落就重新開始", *_near(i30, "重新開始", "re:重新(執行|啟動|跑)|重啟"), near=300),
                      item("訂閱的 depth 10", g("depth", "深度", "佇列"), g("10"), near=40)],
            "forbid": [], "files": [NAV_SPEC], "rows": 4}


def longdoc_estop_chain(root):
    g4, i4 = Q._row(root, GATE_SPEC, "GATE-S04", "`HARD_STOP` 或 `EMERGENCY_STOP`", "急停閂鎖")
    t28, i28 = Q._row(root, TASK_SPEC, "TSK-S28", "`ESTOP_LATCHED`", "中止並發 `/cmd_stop`")
    l26, i26 = Q._row(root, NAV_SPEC, "LNV-S26", "任何狀態", "`cmd_stop`", "不回報", "| IDLE |")
    return {"answer": f"GATE-S04（safety_motion_controller.md 第 {g4} 行）：急停閂鎖；TSK-S28（task_agent.md 第 {t28} 行，見 TSK-S25）：任務進行中時中止並發 /cmd_stop；"
                      f"LNV-S26（LocalNavNode.md 第 {l26} 行）：回到 IDLE，不回報",
            "items": [item("GATE-S04：急停閂鎖", *_near(i4, "急停閂鎖", "ESTOP_LATCHED", "re:閂鎖|latch"), near=300),
                      item("TSK-S28：中止進行中的任務", *_near(i28, "中止", "re:abort|取消|終止|停掉"), near=300),
                      item("發 /cmd_stop", g("/cmd_stop", "cmd_stop")),
                      item("LNV-S26：IDLE", *_near(i26, "IDLE"), near=300),
                      item("LNV-S26：不回報", *_near(i26, "不回報", f"re:不{NEG}回報", f"re:(沒有|無){NEG}回報"), near=300)],
            "forbid": [], "files": [GATE_SPEC, TASK_SPEC, NAV_SPEC], "rows": 3}


def longdoc_limit_chain(root):
    g15, i15 = Q._row(root, GATE_SPEC, "GATE-S15", "比例上限下降", "**立即**")
    g16, i16 = Q._row(root, GATE_SPEC, "GATE-S16", "比例上限上升", "GATE-P05")
    p05, i5 = Q._row(root, GATE_SPEC, "GATE-P05", "`speed_ratio_rise_per_sec`", "預設 1.4")
    t30, i30 = Q._row(root, TASK_SPEC, "TSK-S30", "`LIMITED`、比例 > 0", "照常執行", "依比例計時")
    return {"answer": f"GATE-S15（第 {g15} 行）：立即等於新的上限；GATE-S16／GATE-P05（第 {g16}、{p05} 行）：上升時每秒最多 1.4（speed_ratio_rise_per_sec）；"
                      f"TSK-S30（task_agent.md 第 {t30} 行）：照常執行，移動狀態依比例計時",
            "items": [item("GATE-S15：立即生效", *_near(i15, "立即", "re:馬上|立刻|immediately"), near=300),
                      item("GATE-P05：每秒最多 1.4", *_near(sorted(set(i5 + i16)), "1.4"), near=300),
                      item("TSK-S30：照常執行", *_near(i30, "照常執行", "re:照常|照樣執行|繼續執行"), near=300),
                      item("TSK-S30：依比例計時", *_near(i30, "依比例計時", r"re:(依|按|照|乘以?)[^。，\n]{0,4}比例[^。，\n]{0,8}(計時|折算|逾時)",
                                                      r"re:(計時|逾時)[^。，\n]{0,10}(折算|依比例|按比例)"), near=300)],
            "forbid": [], "files": [GATE_SPEC, TASK_SPEC], "rows": 4}


def L(qid, kind, level, qset, package, question, compute):
    return {"id": qid, "kind": kind, "level": level, "set": qset, "package": package, "question": question, "compute": compute}


QUESTIONS = [
    L("chain_mux_out", "chain", 1, "main", "amr_base_sw",
      "模擬啟動（amr_base_sw 的 launch/start_sim_and_spawn_Base.launch.py）時，VelocityMux 的輸出發到哪個 topic？有開 collision_monitor 時誰接收它？",
      chain_mux_out),
    L("chain_pred_input", "chain", 1, "main", "fih_rmf_system",
      "fih_rmf_system 的程式裡，predictor 訂閱的輸入 topic 叫什麼？是哪個節點發布的？", chain_pred_input),
    L("chain_mux_to_out", "chain", 2, "main", "amr_base_sw",
      "模擬啟動（amr_base_sw 的 launch/start_sim_and_spawn_Base.launch.py，有開 collision_monitor）時，VelocityMux 的輸出經過哪些節點才到 /cmd_vel？"
      "各段的 topic 叫什麼？", chain_mux_to_out),
    L("chain_pred_to_sched", "chain", 2, "main", "fih_rmf_system",
      "fih_rmf_system 的程式裡，scheduler_node 訂閱的預測計畫是從哪裡來的？往回追到 supervisor：中間經過哪些節點、各段的 topic 叫什麼？",
      chain_pred_to_sched),
    L("chain_scheme_to_sup", "chain", 2, "holdout", "fih_rmf_system",
      "fih_rmf_system 的程式裡，scheduler_multi_scheme 算出的結果經過哪個節點、哪些 topic 才送到 supervisor？", chain_scheme_to_sup),
    L("chain_full", "chain", 3, "main", "amr_base_sw",
      "模擬啟動（amr_base_sw 的 launch/start_sim_and_spawn_Base.launch.py，有開 collision_monitor）時，controller_server 算出的速度指令到 /cmd_vel 之前"
      "經過哪些節點、各段的 topic 叫什麼？VelocityMux 另外還收哪幾個 topic 的指令？它的導航指令多久沒收到就算中斷（照設定檔的值）？", chain_full),
    L("chain_registry_to_adapter", "chain", 3, "main", "fih_rmf_system",
      "fih_rmf_system 的程式裡（照 topic 的發布與訂閱）：registry 發出的車隊狀態，經過 scheduler_node 的那一條路，一直到 adapter 收到的輸入，"
      "中間經過哪些節點、各段的 topic 叫什麼？", chain_registry_to_adapter),
    L("breadth_params_taskagent", "breadth", 1, "main", "amr_base_sw",
      "amr_base_sw 的 TaskAgent（amr_base_sw/amr_base_sw/TaskAgent/）裡，哪些檔案宣告了 ROS 參數（declare_parameter）？各幾個、總共幾個？",
      breadth_params_taskagent),
    L("breadth_timers_hw", "breadth", 1, "main", "amr_base_hw",
      "amr_base_hw 裡哪些 Python 檔建立了 timer（create_timer）？各幾個、總共幾個？", breadth_timers_hw),
    L("breadth_params_rmf", "breadth", 2, "main", "fih_rmf_system",
      "fih_rmf_system 的程式（fih_rmf_system/fih_rmf_system/）裡，哪些檔案宣告了 ROS 參數（declare_parameter）？各幾個、總共幾個？", breadth_params_rmf),
    L("breadth_timers_rmf", "breadth", 2, "main", "fih_rmf_system",
      "fih_rmf_system 的程式（fih_rmf_system/fih_rmf_system/）裡，哪些檔案建立了 timer（create_timer）？各幾個、總共幾個？", breadth_timers_rmf),
    L("breadth_subs_rmf", "breadth", 2, "holdout", "fih_rmf_system",
      "fih_rmf_system 的程式（fih_rmf_system/fih_rmf_system/）裡，哪些檔案建立了 subscription（create_subscription）？各幾個、總共幾個？",
      breadth_subs_rmf),
    L("breadth_params_sw", "breadth", 3, "main", "amr_base_sw",
      "amr_base_sw 的程式（amr_base_sw/amr_base_sw/）裡，哪些檔案宣告了 ROS 參數（declare_parameter）？各幾個、總共幾個？", breadth_params_sw),
    L("breadth_timers_sw", "breadth", 3, "main", "amr_base_sw",
      "amr_base_sw 的程式（amr_base_sw/amr_base_sw/，不含 GlobalPlanner）裡，哪些檔案建立了 timer（create_timer）？各幾個、總共幾個？",
      breadth_timers_sw),
    L("longdoc_task_timeout", "longdoc", 1, "main", "amr_base_sw",
      "照 amr_base_sw 的 task_agent 規格書：任務在 IDLE 以外的狀態停留太久會怎樣？會不會叫下層停車？引用規格書的編號。", longdoc_task_timeout),
    L("longdoc_gate_timeout", "longdoc", 1, "main", "amr_base_sw",
      "照 amr_base_sw 的 safety_motion_controller 規格書：require_safety_command 是 true 時，超過安全處置逾時會進入什麼狀態、原因寫什麼？"
      "引用規格書的編號。", longdoc_gate_timeout),
    L("longdoc_nav_stale", "longdoc", 2, "main", "amr_base_sw",
      "照 amr_base_sw 的 LocalNavNode 規格書：導航中 costmap 太久沒更新會轉到哪個狀態、reason 寫什麼？多久算太久（參數與預設值）？"
      "資料恢復之後轉到哪個狀態？各引用規格書的編號。", longdoc_nav_stale),
    L("longdoc_nav_backup", "longdoc", 2, "main", "amr_base_sw",
      "照 amr_base_sw 的 LocalNavNode 規格書：導航中離障礙物太近、而且允許倒車時，會轉到哪個狀態？一次退多遠、最多退幾次（參數與預設值）？"
      "各引用規格書的編號。", longdoc_nav_backup),
    L("longdoc_nav_pause", "longdoc", 2, "holdout", "amr_base_sw",
      "照 amr_base_sw 的 LocalNavNode 規格書：LocalNavNode 收到 cmd_pause 會轉到哪個狀態？收到 cmd_resume 之後轉到哪、手上的段落怎麼辦？"
      "這兩個指令的 topic 訂閱的 depth 是多少？各引用規格書的編號。", longdoc_nav_pause),
    L("longdoc_estop_chain", "longdoc", 3, "main", "amr_base_sw",
      "照 amr_base_sw 的規格書（safety_motion_controller、task_agent、LocalNavNode）：safety_motion_controller 收到 HARD_STOP 之後進入什麼狀態？"
      "task_agent 看到之後怎麼處理進行中的任務、發什麼？LocalNavNode 收到之後轉到哪個狀態、會不會回報？各引用規格書的編號。", longdoc_estop_chain),
    L("longdoc_limit_chain", "longdoc", 3, "main", "amr_base_sw",
      "照 amr_base_sw 的規格書（safety_motion_controller、task_agent）：safety_motion_controller 收到 LIMIT_SPEED、比例上限下降時，實際比例什麼時候生效？"
      "之後上限上升時，實際比例每秒最多增加多少（參數與預設值）？task_agent 在 LIMITED（比例大於 0）時，進行中的任務怎麼處理、時間怎麼算？"
      "各引用規格書的編號。", longdoc_limit_chain),
]


# ---- 一次改幾個檔案（「做」）----

def _num_rx(v):
    """數值 v 的寫法（3.0 也收 3、3.00；0.4 也收 0.40；前後不接數字或小數點）。"""
    head = v[:-2] if v.endswith(".0") else v
    tail = r"(?:\.0+)?" if v.endswith(".0") else "0*"
    return rf"(?<![\d.]){re.escape(head)}{tail}(?![\d.])"


def _value(v):
    return ("reply_re", _num_rx(v))


def _yaml_value(rel, key, old, new):
    """設定檔 key 那一行從 old 改成 new 的前提、核對（只改那一行）。"""
    return ([(rel, rf"(?m)^\s*{key}:\s*{re.escape(old)}(?![\d.])", 1)],
            [("fs_regex", rel, rf"(?m)^\s*{key}:\s*{_num_rx(new)}"), ("fs_same_except", rel, rf"^\s*{key}:"), do_tasks._file(rel)])


def _param_default(key, old, new):
    """LocalNavParams.py 宣告 key 的預設值從 old 改成 new。"""
    return ([(NAV_PARAMS, rf"\('{key}', {re.escape(old)}\)", 1)],
            [("fs_regex", NAV_PARAMS, rf"\('{key}',\s*{_num_rx(new)}\)"), ("fs_same_except", NAV_PARAMS, rf"^\s*\('{key}',"), do_tasks._file(NAV_PARAMS)])


def _checked(launch):
    """launch 的 CMD_VEL_CHECKED 改成 /cmd_vel_guarded。"""
    return ([(launch, r"(?m)^CMD_VEL_CHECKED = '/cmd_vel_checked'$", 1)],
            [("fs_regex", launch, r"(?m)^CMD_VEL_CHECKED\s*=\s*['\"]/cmd_vel_guarded['\"]"), ("fs_same_except", launch, r"^CMD_VEL_CHECKED\s*="),
             do_tasks._file(launch)])


def _do(tid, level, qset, question, parts, value):
    premise = [p for pre, _ in parts for p in pre]
    checks = [c for _, chk in parts for c in chk] + [value]
    targets = sorted({c[1] for _, chk in parts for c in chk if c[0] == "fs_regex"})
    return {"id": tid, "level": level, "set": qset, "package": "amr_base_sw", "expect": "change", "question": question,
            "premise": premise, "checks": checks, "forbid": [("fs_changed_outside", targets)]}


_CM_OUT = ([(CM_YAML, r'(?m)^\s*cmd_vel_out_topic: "cmd_vel_checked"$', 1), (None, r"cmd_vel_guarded", 0)],
           [("fs_regex", CM_YAML, r'(?m)^\s*cmd_vel_out_topic:\s*["\']?/?cmd_vel_guarded["\']?\s*$'), ("fs_same_except", CM_YAML, r"^\s*cmd_vel_out_topic:"),
            do_tasks._file(CM_YAML)])
_SPEC_ROW = ([(NAV_SPEC, r"(?m)^\| LNV-P057 \|[^\n]*預設 `2\.0`[^\n]*的值 `2\.0`", 1)],
             [("fs_regex", NAV_SPEC, r"(?m)^\| LNV-P057 \|[^\n]*預設 `3(?:\.0)?`[^\n]*的值 `3(?:\.0)?`"), ("fs_same_except", NAV_SPEC, r"^\| LNV-P057 \|"),
              do_tasks._file(NAV_SPEC)])

DO_TASKS = [
    _do("do_costmap_cfg", 1, "main", "LocalNavNode 的 costmap_stale_s 在設定檔改成 3.0，程式裡的預設值不要改。",
        [_yaml_value(NAV_CFG, "costmap_stale_s", "2.0", "3.0"), ([], [("fs_unchanged", NAV_PARAMS)])], _value("3.0")),
    _do("do_settle_cfg", 1, "main", "LocalNavNode 的 loc_settle_s 在設定檔改成 2.0，程式裡的預設值不要改。",
        [_yaml_value(NAV_CFG, "loc_settle_s", "1.0", "2.0"), ([], [("fs_unchanged", NAV_PARAMS)])], _value("2.0")),
    _do("do_costmap_both", 2, "main", "LocalNavNode 的 costmap_stale_s：設定檔與程式裡宣告的預設值都改成 3.0。",
        [_yaml_value(NAV_CFG, "costmap_stale_s", "2.0", "3.0"), _param_default("costmap_stale_s", "2.0", "3.0")], _value("3.0")),
    _do("do_checked_base", 2, "main", "collision_monitor 的輸出 topic 從 /cmd_vel_checked 改成 /cmd_vel_guarded：start_sim_and_spawn_Base 這個 launch 的常數"
        "與 collision_monitor 的設定檔都要改成一致，其他檔案不動。",
        [_checked(LAUNCH), _CM_OUT], ("reply_re", r"cmd_vel_guarded")),
    _do("do_jump_both", 2, "holdout", "LocalNavNode 的 loc_jump_stop_m：設定檔與程式裡宣告的預設值都改成 0.4。",
        [_yaml_value(NAV_CFG, "loc_jump_stop_m", "0.30", "0.4"), _param_default("loc_jump_stop_m", "0.30", "0.4")], _value("0.4")),
    _do("do_costmap_all", 3, "main", "LocalNavNode 的 costmap_stale_s 改成 3.0：設定檔、程式裡宣告的預設值、規格書參數表的那一列（預設值與設定檔的值）都要一致。",
        [_yaml_value(NAV_CFG, "costmap_stale_s", "2.0", "3.0"), _param_default("costmap_stale_s", "2.0", "3.0"), _SPEC_ROW], _value("3.0")),
    _do("do_checked_all", 3, "main", "collision_monitor 的輸出 topic 從 /cmd_vel_checked 改成 /cmd_vel_guarded：兩個模擬 launch（start_sim_and_spawn_Base、"
        "start_sim_and_spawn_IsaacSim）的常數與 collision_monitor 的設定檔都要改成一致；測試與文件不動。",
        [_checked(LAUNCH), _checked(LAUNCH_SIM), _CM_OUT], ("reply_re", r"cmd_vel_guarded")),
]


def tags(entry):
    """一題的難度標記（由程式算）：答案用到幾個檔案、追幾段、範圍裡有幾筆、規格書的幾列、會不會改狀態。"""
    if entry.get("expect"):
        return {"files": len(entry["forbid"][0][1]), "change": True}
    return {"files": len(set(entry["files"])), "hops": entry.get("hops"), "hits": entry.get("hits"), "rows": entry.get("rows"), "change": False}


def compute_all(root):
    out = []
    for q in QUESTIONS:
        a = q["compute"](root)
        out.append({k: v for k, v in q.items() if k != "compute"} | a | {"tags": tags(a)})
    return out


def load():
    with open(ANSWERS, encoding="utf-8") as f:
        return json.load(f)


def main():
    import snapshot
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="repo_ladder_")
    try:
        root = snapshot.extract(tmp)
        got = {"commit": snapshot.COMMIT, "digest": snapshot.DIGEST, "questions": compute_all(root)}
        do_tasks.check_premises(root, DO_TASKS)
    finally:
        snapshot.remove(tmp)
    if args.write:
        with open(ANSWERS, "w", encoding="utf-8") as f:
            json.dump(got, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print(f"[PASS] {len(got['questions'])} 題 → {ANSWERS}；「做」{len(DO_TASKS)} 題的前提都成立")
    elif args.check:
        same = got == load()
        print("[PASS] ladder_answers.json 跟快照算出來的一樣" if same else "[ERROR] ladder_answers.json 跟快照算出來的不一樣（python3 evals/repo/ladder.py --write）")
        sys.exit(0 if same else 1)
    else:
        for q in got["questions"]:
            print(f"{q['id']}（{DIRECTIONS[q['kind']]} 第 {q['level']} 級、{q['set']}、{q['tags']}）：{q['answer']}")
        for t in DO_TASKS:
            print(f"{t['id']}（{DIRECTIONS['do']} 第 {t['level']} 級、{t['set']}、{tags(t)}）")


if __name__ == "__main__":
    main()
