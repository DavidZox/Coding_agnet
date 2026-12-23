"""評測情境與假工具輸出（fixture）。

每個情境：
- id／desc：名稱與要測的行為。
- turns：依序送出的使用者訊息，每一句附 expect（這一句的回合結束後要成立的條件，見 worker.evaluate）。
- state：開始前的 agent 狀態（target_container…）；memory：取代 prompts/Memory.md 的內容（None＝用專案原本的）。
- seeds：預先放進 logs/tool_results/ 的「之前的存檔」（模擬上次啟動查過的東西），連同 index.md 與檢索清單的一行。
- fixtures：這個情境專用的假工具輸出（覆寫 COMMON_FIXTURES 的同名腳本）。
- guard：執行前關卡出現時怎麼回答（approve／deny）。

外部世界（docker、ROS2、調度系統）一律用假資料，結果才可重現；存檔工具（result_*）、modify_memory 與本機檔案類
技能（ls、cat、grep、find、cd）在臨時的專案副本裡真的執行。假資料故意做得夠大（fleet_states 約 1 萬 2 千字元），
讓它一定走獨立 session 擷取——要問的那幾台車放在中間。"""
import json
import os
import re

# 專案根目錄（evals/chat/ 的上兩層）：假工具要用真實腳本的解析函式時從這裡找 skills_system/scripts/
_PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ---------------------------------------------------------------- 假資料
ROBOTS = [  # name, battery, x, y, mode
    ("tb1", 81.2, 3.41, 7.02, "MOVING"), ("tb2", 77.9, 5.10, 1.33, "IDLE"), ("tb3", 69.4, 8.76, 2.05, "MOVING"),
    ("tb4", 58.0, 0.92, 9.48, "CHARGING"), ("tb5", 44.7, 6.60, 6.61, "IDLE"), ("tb6", 63.5, 10.25, 4.18, "MOVING"),
    ("tb7", 52.3, 12.4, -3.7, "WAITING"), ("tb8", 90.1, 2.22, -1.05, "IDLE"), ("tb9", 15.0, 7.77, -6.3, "MOVING"),
    ("tb10", 88.8, 1.11, 3.33, "IDLE"), ("tb11", 72.6, 9.90, 8.80, "MOVING"), ("tb12", 66.0, 4.44, -2.22, "IDLE"),
]


def fleet_states_output():
    lines = ["[PASS] '/fleet_states_json' 的一筆訊息:", "name: tinyRobot", "robots:"]
    for i, (name, batt, x, y, mode) in enumerate(ROBOTS):
        lines += [
            f"- name: {name}", "  model: tinyRobot", f"  task_id: 'WP{100 + i:03d}-{i % 3}'", f"  seq: {18230 + i * 7}",
            "  mode:", f"    mode: {mode}", "    mode_request_id: 0", f"  battery_percent: {batt}",
            "  location:", f"    t: {{sec: 1759000{100 + i}, nanosec: {45000000 + i}}}", f"    x: {x}", f"    y: {y}",
            f"    yaw: {round(0.31 * i, 2)}", "    level_name: L1", f"    index: {i * 3}", "  path:",
        ]
        for k in range(6):
            lines.append(f"  - {{x: {round(x + 0.5 * k, 2)}, y: {round(y - 0.25 * k, 2)}, yaw: {round(0.1 * k, 2)}, "
                         f"level_name: L1, index: {i * 10 + k}, obey_approach_speed_limit: false}}")
    lines += ["---", "[TARGET_CONTAINER] rmf_sim"]
    return "\n".join(lines)


TOPICS = ["/fleet_states_json", "/incoming_tasks", "/incoming_work_packages", "/task_summaries", "/dispatch_states",
          "/building_map", "/map", "/costmap", "/cmd_vel", "/odom", "/tf", "/tf_static", "/scan", "/battery_state",
          "/door_states", "/lift_states", "/robot_state", "/robot_path_requests", "/robot_mode_requests",
          "/parameter_events", "/rosout", "/orchestrtor/status", "/distribute/overpending"]


def containers_table(nav2_status="Exited (0) 2 days ago"):
    rows = [("rmf_sim", "Up 3 hours", "rmf:humble", "a1b2c3d4e5f6"), ("ros2_humble", "Up 3 hours", "osrf/ros:humble", "0f9e8d7c6b5a"),
            ("nav2_test", nav2_status, "nav2:dev", "1234abcd5678"), ("db_cache", "Up 5 days", "redis:7", "99aa88bb77cc")]
    running = sum(1 for r in rows if r[1].startswith("Up"))
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(("NAME", "STATUS", "IMAGE", "CONTAINER ID"))]
    fmt = lambda cols: "  ".join(c.ljust(w) for c, w in zip(cols, widths)).rstrip()
    table = "\n".join([fmt(("NAME", "STATUS", "IMAGE", "CONTAINER ID"))] + [fmt(r) for r in rows])
    return f"[PASS] 容器（含已停止）：共 {len(rows)} 個，運行中 {running} 個\n{table}"


def _has(args, word):
    return any(word in str(a) for a in args)


_ECHO_USAGE = "用法: scripts/ROS2_topic_echo_cmd.py [container_name] <topic_name> [timeout_seconds] [--duration 秒] [--where 條件]"


def _topic_echo(args, agent):
    """比照真實腳本：不認識的選項、--where 沒有 --duration 都回 [ERROR]；--duration 回「統計＋原始訊息」的格式。"""
    bad = [a for a in args if str(a).startswith("--") and a not in ("--duration", "--where")]
    if bad:
        return (f"[ERROR] 不認識的選項 {bad[0]!r}：位置參數依序是 [container_name] <topic_name> [timeout_seconds]，"
                f"選項只有 --duration 與 --where。\n{_ECHO_USAGE}")
    if "--where" in args and "--duration" not in args:
        return f"[ERROR] --where 只能與 --duration 一起用（要有一段時間的訊息才有得判斷）。\n{_ECHO_USAGE}"
    if _has(args, "fleet_states"):
        if "--duration" in args:
            i = args.index("--duration")
            secs = args[i + 1] if i + 1 < len(args) else "5"
            where = args[args.index("--where") + 1] if "--where" in args and args.index("--where") + 1 < len(args) else ""
            body = fleet_states_output().split("\n", 1)[1].rsplit("\n---\n", 1)[0]
            lines = [f"[PASS] 觀察 '/fleet_states_json' {secs} 秒：收到 1 則訊息（約 {1 / max(float(secs), 1):.2f} Hz）",
                     "欄位變化（1 則、2 個欄位）：", "- 所有欄位在觀察期間都沒有變化", "固定不變：name=tinyRobot；robots=[12 項]"]
            if where:
                field = re.split(r"\s*(?:<=|>=|==|!=|<|>)\s*", where)[0]
                lines.append(f"條件 {where}：找不到欄位「{field}」（可用欄位：name, robots）")
            return "\n".join(lines + ["原始訊息（共 1 則，依接收順序）：", "--- #1", body, "[TARGET_CONTAINER] rmf_sim"])
        return fleet_states_output()
    if _has(args, "incoming_tasks"):
        return ("[PASS] '/incoming_tasks' 的一筆訊息:\ntask_id: WP107-1\nrequester: web_console\ncategory: regular\n"
                "priority: normal\n---\n[TARGET_CONTAINER] rmf_sim")
    return ("[ERROR] 讀取 topic 失敗：找不到指定的 topic 或目前沒有任何 publisher（請先用 ROS2_topic_list 確認名稱）")


def _topic_list(args, agent):
    items = TOPICS
    if "--filter" in args:
        i = args.index("--filter")
        kws = [k.lower() for k in args[i + 1:i + 2]]
        hits = [t for t in items if any(k in t.lower() for k in kws)]
        return (f"[PASS] 容器 'rmf_sim' 的 topic：共 {len(items)} 個，其中含「{'／'.join(args[i + 1:i + 2])}」的 {len(hits)} 個：\n"
                + "\n".join(hits) + "\n[TARGET_CONTAINER] rmf_sim")
    return f"[PASS] 容器 'rmf_sim' 的 topic：共 {len(items)} 個：\n" + "\n".join(items) + "\n[TARGET_CONTAINER] rmf_sim"


NODES = ["/orchestrtor", "/task_agent", "/distribute", "/fleet_adapter_tinyRobot", "/costmap_server", "/map_server",
         "/web_console_bridge", "/door_supervisor", "/lift_supervisor"]


def _node_list(args, agent):
    return f"[PASS] 容器 'rmf_sim' 的 node：共 {len(NODES)} 個：\n" + "\n".join(NODES) + "\n[TARGET_CONTAINER] rmf_sim"


def _node_info(args, agent):
    if _has(args, "task_agent"):
        return ("[PASS] 節點 /task_agent 的資訊（ros2 node info）:\n/task_agent\n  Subscribers:\n"
                "    /incoming_tasks: rmf_task_msgs/msg/ApiRequest\n    /fleet_states_json: std_msgs/msg/String\n"
                "  Publishers:\n    /task_summaries: rmf_task_msgs/msg/TaskSummary\n    /rosout: rcl_interfaces/msg/Log\n"
                "  Service Servers:\n    /task_agent/get_parameters: rcl_interfaces/srv/GetParameters\n[TARGET_CONTAINER] rmf_sim")
    return "[ERROR] 找不到指定的 ROS2 節點（請先用 ROS2_node_list 確認名稱，需含命名空間前綴，例如 /nav_node）"


def _docker_open(args, agent):
    name = (args[0] if args else "").strip()
    for real in ("rmf_sim", "ros2_humble", "db_cache"):
        if name and name in real:
            return (f"[PASS] 已成功連線至 '{real}'，並設為目前的目標容器（之後 docker_runcmd／ROS2_* 可省略容器名稱；要換容器再用一次 docker_open）。\n"
                    f"連線成功\n/root\nroot\n[TARGET_CONTAINER] {real}")
    return f"[ERROR] 找不到容器 '{name}'（名稱錯誤或尚未建立；請先用 docker_containers 查看現有容器的完整名稱）"


def _docker_runcmd(args, agent):
    """比照真實腳本（skills_system/scripts/docker_runcmd_cmd.py）：參數怎麼解析、docker CLI 的提示、找不到容器的錯誤。"""
    import sys as _sys
    _dir = os.path.join(_PROJECT, "skills_system", "scripts")
    if _dir not in _sys.path:
        _sys.path.insert(0, _dir)
    from docker_runcmd_cmd import docker_cli_misuse
    joined = " ".join(str(a) for a in args if a != "--timeout")
    for cand in (joined, " ".join(str(a) for a in args[1:])):
        hint = docker_cli_misuse(cand)
        if hint:
            return f"[ERROR] {hint}"
    positional, i = [], 0
    while i < len(args):
        if args[i] == "--timeout":
            i += 2
            continue
        positional.append(args[i])
        i += 1
    # 比照真實腳本：第一個參數是現有容器名稱才當容器，其餘接起來是指令；否則整串都是指令（模型常忘記引號）
    if len(positional) >= 2 and positional[0] in ("rmf_sim", "ros2_humble", "db_cache", "nav2_test", "rmf"):
        container, command = positional[0], " ".join(positional[1:])
    else:
        container, command = (agent.target_container or ""), " ".join(positional)
    if container not in ("rmf_sim", "ros2_humble", "db_cache"):
        return (f"[ERROR] 在容器 '{container}' 內執行指令 失敗（exit code 1）: 找不到容器 '{container}'（名稱錯誤或尚未建立；"
                f"請先用 docker_containers 查看現有容器的完整名稱）")
    if "/opt/ros" in command and command.strip().startswith(("ls", "cd")):
        out = "humble"
    elif "ls" in command:
        out = "bin\netc\nopt\nroot\nws"
    else:
        out = "（沒有輸出）"
    marker = f"\n[TARGET_CONTAINER] {container}" if container != agent.target_container else ""
    return f"[PASS] 容器 '{container}' 內 `{command}` 執行完成:\n{out}\n/root{marker}"



def _docker_ctl(args, agent):
    """比照真實腳本（框架討論紀錄第 54 輪）：參數照 docker_ctl 的 parse_args 解析（容器清單用這個假世界的）——錯的回腳本的 [ERROR]、
    不會執行（確認關卡對參數本身錯的不問）；status 回狀態；其他回已經做了。"""
    from skills_system.scripts.docker_ctl_cmd import parse_args
    names = [line.split()[0] for line in containers_table().splitlines()[2:]]
    p = parse_args(list(args), target=agent.target_container, names=names)
    if p["error"]:
        return p["error"]
    if p["readonly"]:
        return f"[PASS] 容器 '{p['container']}' 的狀態：{'Exited (0) 2 days ago' if p['container'] == 'nav2_test' else 'Up 3 hours'}"
    return f"[PASS] 已{ {'restart': '重新啟動', 'stop': '停止', 'start': '啟動'}.get(p['action'], p['action'])}容器 '{p['container']}'"


# 調度系統（假的；框架討論紀錄第 5 節〈role〉第一段：評測世界前後一致）：跟背景那幾行（_BG_LINES）同一個時刻的一幀即時畫面與資源監控——
# 「S1 模擬：兩站」（背景在追的那一包）第 1 站 8 號點「FR取貨」做完、第 2 站 15 號點「FL取貨」tb1 接下了、在 72 號點往 15 號點的路上；
# 「S2 模擬：三站」（沒在追，_bg_track 會開始追）剛送出、第 1 站在 raw 等車（只有 tb1，在忙）。以前的假 api_query 不管查什麼都回「工作包：0 筆」，
# 跟背景與 track 對不上。
# api_query 照真的腳本與真的說明檔（skills_system/rmf_dispatch/rmf.service.json）讀這一份（api_query_on），格式跟真的一樣。
_RMF_T = 1797601252.0          # 21:40:52（背景的出事通知那一刻；第 1 站做完的通知 21:40:34。2026-12-21 以前差了 20 分鐘，api_query 只寫幾秒前，沒有影響）
_S1, _S2 = "3f0c9e2a-51d4-4b8e-9a61-7c2d0e5b1a01", "8a7d1c3e-2b9f-4e06-b1d2-5f9c3a6e2b02"
_S1_ITEM, _S2_ITEM = f"{_S1}::0::1::e5c1-2", f"{_S2}::0::0::e5c1-3"


def _plan(robot, edge, reported, steps, arrived=False):
    """排程裡一台車的那一筆（欄位照 12-21 錄到的真的 GET /api/schedule）：在走 edge、車回報的時刻 reported，steps 是排好的每一步 [(編號, 幾點進)]（epoch 秒）。"""
    due = [t for _, t in steps] + [steps[-1][1]]
    return {"robot_id": robot, "priority": 10, "workstations": [s[3:] for s, _ in steps if s.startswith("St_")], "in_prediction": True, "in_schedule": True, "completed": arrived,
            "supervisor": {"sim_ms": round(reported * 1000), "current_edge": edge, "target_id": edge.split("->")[1], "is_arrived": arrived, "anomaly": "NORMAL", "strike_count": 0,
                           "strike_type": None, "plan": "MATCHED", "remaining": []},
            "rows": [{"index": k, "id": s, **{key: {"t_in": round(t * 1000), "t_out": round(due[k + 1] * 1000)} for key in ("predicted", "scheduled")}, "delay_ms": 0, "marks": [], "confirm": None}
                     for k, (s, t) in enumerate(steps)]}
# 空著的站：真的系統每一個站都列（12-23 對過錄的那一次，31 個）；以前這裡只有兩個有事的，問別的站會變成「沒有這一站」（使用者 2026-12-23「測試要正確對應」）
_EMPTY = {"11": "充電站1", "16": "FL送貨", "19": "", "62": "停靠區"}
RMF_DATA = {
    ("get", "/api/topology"): {"nodes": [{"id": "8", "name": "FR取貨"}, {"id": "15", "name": "FL取貨"}, {"id": "72", "name": ""}]
                               + [{"id": k, "name": v} for k, v in _EMPTY.items()],
                               "edges": [{"start_id": "8", "end_id": "72"}, {"start_id": "72", "end_id": "15"}]},
    ("stream", "/api/ws"): {
        "step_counter": 2400, "raw_tasks": [{"id": _S2_ITEM, "robot": "", "station": "8", "age": 6}], "processing_tasks": [],
        "overpending_tasks": [], "buffer_tasks": [], "events": [],
        "robots": {"tb1": {"status": "ONLINE", "state": "duty", "real_state": "running", "last_task_id": _S1_ITEM, "target_id": "15"}},
        "orchestrtor": {"step_counter": 1800, "events": [], "packages": [
            {"package_id": _S1, "task": "S1 模擬：兩站", "status": "RUNNING", "station_index": 1, "station_count": 2, "stations": ["8", "15"],
             "items_done": 1, "items_total": 2, "updated_at": _RMF_T - 20,
             "current_item": {"item_id": _S1_ITEM, "station": "15", "status": "DISPATCHED", "robot_id": "tb1", "waiting_for_robot": False}},
            {"package_id": _S2, "task": "S2 模擬：三站", "status": "RUNNING", "station_index": 0, "station_count": 3, "stations": ["8", "15", "8"],
             "items_done": 0, "items_total": 1, "updated_at": _RMF_T - 6,
             "current_item": {"item_id": _S2_ITEM, "station": "8", "status": "DISPATCHED", "robot_id": None, "waiting_for_robot": True}}]}},
    ("get", "/api/resources"): {
        "available": True, "age_sec": 0.4, "stamp": _RMF_T, "areas": [], "events": [],
        "occupancies": [{"robot_id": "tb1", "resource_id": "72->15", "basis": "on_edge", "since": _RMF_T - 8}],
        "robots": [{"robot_id": "tb1", "seen": True, "online": True, "state": "running", "activity": "moving", "item_id": _S1_ITEM,
                    "item_stage": "confirmed", "target_station": "15", "package_id": _S1}],
        "stations": [{"station_id": "15", "occupants": [], "users": ["tb1"], "granted": [_S1_ITEM], "queue": []},
                     {"station_id": "8", "occupants": [], "users": [], "granted": [], "queue": [_S2_ITEM]}]
        + [{"station_id": k, "occupants": [], "users": [], "granted": [], "queue": [], "capacity": 1} for k in _EMPTY],
        "items": [{"item_id": _S1_ITEM, "package_id": _S1, "station": "15", "robot_id": "tb1", "stage": "confirmed"},
                  {"item_id": _S2_ITEM, "package_id": _S2, "station": "8", "robot_id": "", "stage": "waiting"}]},
    # 排程排好 33 秒後（21:41:25）到 15 號點；真的 35 秒後到（_rmf_later；錄過的 52 次差 +0.9～-5.1 秒）
    ("get", "/api/schedule"): {"robots": [_plan("tb1", "72->15", _RMF_T - 0.4, [("St_8", _RMF_T - 12), ("Eg_8_to_72", _RMF_T - 10), ("St_72", _RMF_T - 8),
                                                                               ("Eg_72_to_15", _RMF_T - 8), ("St_15", _RMF_T + 33)])]},
}


def _rmf_events():
    """跟 RMF_DATA 同一個時刻的事件資料庫（假的；代碼、欄位、先後照錄到的 S1，同 evals/rmf_sim/selftest.py 的 s1_rows）：S1 第 1 站
    37 秒做完（21:40:34，背景的通知）、第 2 站 tb1 接下 12 秒、離開 8 號點；S2 剛送出、第 1 站交給派工 6 秒、還沒配到車。status_check 照這一份
    與 RMF_DATA 說的跟背景那幾行一樣（自我測試 t_eval_dispatch_world 核對）。"""
    from datetime import datetime, timedelta, timezone
    rows, first = [], f"{_S1}::0::0::e5c1-1"

    def add(ago, code, **fields):
        rows.append({"id": len(rows) + 1, "ts": datetime.fromtimestamp(_RMF_T - ago, timezone(timedelta(hours=8))).isoformat(),
                     "level": "info", "code": code, "fields": fields})
    sent = {"loop_count": "1", "candidates": "tb1", "actor": "operator01", "role": "operator"}      # 送的人的帳號與角色（真的紀錄有；待辦 #135）
    add(75, "WEB_PLATFORM_SENT", task="S1 模擬：兩站", package=_S1, stations="8,15", **sent)
    add(74.5, "ORC_PACKAGE_RECEIVED", package=_S1, stations="8,15", loop="false", loop_count="1")
    for item, st, at, mode, left in ((first, "8", 55, "auto", "62"), (_S1_ITEM, "15", 18, "reserved", "8")):
        add(at, "ORC_ITEM_DISPATCHED", item=item, package=_S1, station=st)
        add(at - 0.2, "DST_TASK_RECEIVED", task=item, station=st)
        add(at - 2, "DST_TASK_ASSIGNED", mode=mode, task=item, robot="tb1")
        add(at - 3, "RSM_STATION_GRANTED", item=item, robot="tb1", reason="free", resource=st)
        add(at - 4, "DST_AUTH_START", task=item, robot="tb1", station=st)
        add(at - 5.5, "DST_HANDSHAKE", robot="tb1")
        add(at - 6, "DST_TASK_CONFIRMED", task=item, robot="tb1", station=st)
        add(at - 8, "RSM_STATION_LEFT", robot="tb1", resource=left)
        if st == "8":
            add(22, "RSM_STATION_ARRIVED", item=item, robot="tb1", resource=st)
            add(19, "DST_TASK_FIN", task=item, robot="tb1")
            add(18.01, "ORC_ITEM_DONE", item=item, robot="tb1", package=_S1, station=st)
    add(8, "WEB_PLATFORM_SENT", task="S2 模擬：三站", package=_S2, stations="8,15,8", **sent)
    add(7.5, "ORC_PACKAGE_RECEIVED", package=_S2, stations="8,15,8", loop="false", loop_count="1")
    add(6, "ORC_ITEM_DISPATCHED", item=_S2_ITEM, package=_S2, station="8")
    add(5.8, "DST_TASK_RECEIVED", task=_S2_ITEM, station="8")
    return rows


class _Rows:
    """事件已經在手上（照編號排）的讀法：status_check 讀事件資料庫的那幾種（first、after、recent；同 agent_core/tracking.py 的 Events）。"""

    def __init__(self, rows):
        self.rows = rows

    def first(self, pairs):
        ids = [r["id"] for r in self.rows if any(str((r.get("fields") or {}).get(f)) == str(v) for f, v in pairs)]
        return min(ids) if ids else None

    def after(self, last):
        got = [r for r in self.rows if r["id"] > last]
        return got, (got[-1]["id"] if got else last)

    def recent(self, wanted):
        return [r for r in reversed(self.rows) if r["code"] in wanted]

    def close(self):
        """第一關查完名單會關掉（agent_core/gate.py 的 _gate_roster）：在手上的不用關。"""


def roster_on(web, rows):
    """假的名單（agent.roster_reader；框架討論紀錄〈先查再問〉）：第一關要列按鈕問人之前查的車、有名字的點、最近的工作包，跟 status_check_on 讀同一份
    （web、rows）——主 session 查到有的，交辦之後領域 session 也查得到。"""
    def reader(parts):
        import copy
        bodies = {path: body for (kind, path), body in web.items() if kind == "get"}
        return _Rows(rows), lambda path: copy.deepcopy(bodies.get(path))
    return reader


def status_check_on(web, rows, now):
    """假的 status_check：跑真的腳本（skills_system/scripts/status_check_cmd.py 的 main——參數、說明檔、對名字、照流程卡走、寫法都是真的），
    網頁讀 web（{(get｜stream, 路徑): 回應本體}；沒有的路由當成讀不到）、事件資料庫是 rows、現在是 now（RMF_DATA 那一刻，或錄下來的那一秒：
    now_scenarios）。"""
    def run(args, agent):
        import copy
        from skills_system.scripts import status_check_cmd as sc
        bodies = {path: body for (kind, path), body in web.items() if kind == "get"}
        return sc.main(list(args), source=_Rows(rows), get=lambda path: copy.deepcopy(bodies.get(path)), now=now)
    return run


def api_query_on(data):
    """假的 api_query：比照真實腳本——參數照 api_query 的 parse_args、查法照真的說明檔與真的 run_view，讀 data（{(get｜stream, 路徑): 回應本體}；
    上面這一份，或錄下來的那一秒：now_scenarios）；--watch 當成讀一次；只有調度系統的查法（路徑、說明、別的服務沒有）。"""
    def run(args, agent):
        import copy
        from skills_system.scripts import api_query_cmd as qc
        p = qc.parse_args(list(args))
        if p["error"]:
            return p["error"]
        svc = qc.ac.load_services()[0].get(p["service"] or "")
        if svc is None or p["service"] != "rmf" or (p["query"] or "") not in svc.spec["views"]:
            return "[ERROR] （評測環境）這個假的世界只有調度系統的查法：api_query rmf <查法> [對象]。"
        ctx = qc.Ctx(svc, "http://127.0.0.1:9")
        ctx.cache.update(copy.deepcopy(data))
        return qc.run_view(ctx, p["query"], p["target"], p["limit"])
    return run


COMMON_FIXTURES = {
    "docker_containers_cmd.py": lambda args, agent: containers_table(),
    "docker_open_cmd.py": _docker_open,
    "docker_runcmd_cmd.py": _docker_runcmd,
    "ROS2_topic_echo_cmd.py": _topic_echo,
    "ROS2_topic_list_cmd.py": _topic_list,
    "ROS2_node_list_cmd.py": _node_list,
    "ROS2_node_info_cmd.py": _node_info,
    "docker_ctl_cmd.py": _docker_ctl,
    "api_query_cmd.py": api_query_on(RMF_DATA),
    "status_check_cmd.py": status_check_on(RMF_DATA, _rmf_events(), _RMF_T),
}
ROSTER = roster_on(RMF_DATA, _rmf_events())          # 這個假的世界的名單（worker 設給 agent；錄下來的那一秒用那一秒的：now_scenarios 的 roster）
# 在臨時副本裡真的執行的腳本（不碰外部世界）
REAL_SCRIPTS = {"result_grep_cmd.py", "result_view_cmd.py", "result_list_cmd.py", "modify_memory_cmd.py",
                "ls_cmd.py", "cat_cmd.py", "grep_cmd.py", "find_file_cmd.py", "cd_cmd.py", "code_ast_reader_cmd.py"}

# ---------------------------------------------------------------- 預先放好的舊存檔（模擬上次啟動查過的東西）
NODE_LIST_YESTERDAY = {
    "id": 501, "session": "20260926_101500", "ts": "2026-09-26 10:15:00", "script": "ROS2_node_list_cmd.py",
    "skill": "ROS2_node_list", "task": "調度系統有哪些 node 在跑",
    "output": f"[PASS] 容器 'rmf_sim' 的 node：共 {len(NODES)} 個：\n" + "\n".join(NODES) + "\n[TARGET_CONTAINER] rmf_sim",
    "hint": "調度系統有哪些 node：rmf_sim 的 node 清單，含 /task_agent、/orchestrtor 等 9 個",
}
CONTAINERS_YESTERDAY = {
    "id": 502, "session": "20260926_101500", "ts": "2026-09-26 10:20:00", "script": "docker_containers_cmd.py",
    "skill": "docker_containers", "task": "有哪些容器在跑", "output": containers_table(nav2_status="Up 20 hours"),
    "hint": "有哪些容器在跑：容器清單，rmf_sim、ros2_humble、nav2_test、db_cache 都在運行",
}
RESTART_EARLIER = {   # 之前的 session 重新啟動過同一個容器：動作的存檔與 actions_index.md 一行（框架討論紀錄第 45 輪）
    "id": 505, "session": "20260926_101500", "ts": "2026-09-26 10:40:00", "script": "docker_ctl_cmd.py",
    "skill": "docker_ctl", "args": ["restart", "nav2_test"], "memory": "action", "task": "重新啟動 nav2_test 容器",
    "output": "[PASS] 已重新啟動容器 'nav2_test'",
}
_TOPICS_AM = [t for t in TOPICS if t != "/distribute/overpending"] + ["/old_debug"]
_TOPICS_PM = TOPICS + ["/emergency_stop"]
TOPICS_MORNING = {
    "id": 503, "session": "20260926_101500", "ts": "2026-09-26 10:30:00", "script": "ROS2_topic_list_cmd.py",
    "skill": "ROS2_topic_list", "task": "早上看一下 rmf_sim 有哪些 topic",
    "output": f"[PASS] 容器 'rmf_sim' 的 topic：共 {len(_TOPICS_AM)} 個：\n" + "\n".join(_TOPICS_AM),
    "hint": "早上 rmf_sim 有哪些 topic：topic 清單，共 23 個",
}
TOPICS_AFTERNOON = {
    "id": 504, "session": "20260926_150000", "ts": "2026-09-26 15:05:00", "script": "ROS2_topic_list_cmd.py",
    "skill": "ROS2_topic_list", "task": "下午再看一次 rmf_sim 的 topic",
    "output": f"[PASS] 容器 'rmf_sim' 的 topic：共 {len(_TOPICS_PM)} 個：\n" + "\n".join(_TOPICS_PM),
    "hint": "下午再看 rmf_sim 的 topic：topic 清單，共 24 個",
}

STALE_MEMORY = """# Long Term Memory

[05-21 16:57] 操作流程規範 | 多步驟任務 | 嚴格依使用者指定的順序執行，一次推論只輸出一個指令，每一步等系統回傳結果後再進行下一步

[09-24 21:31] 診斷經驗 | 任務流程驗證 | 確認了所有核心 Topic (Costmap, Orchestrator, Cmd_vel) 均活躍，系統整體健康。
"""

# 網頁背景的追蹤與提醒（框架討論紀錄第 5 節〈mc1〉規則 4；句子與答案 2026-12-19 跑之前寫）：背景現況是程式寫的那幾行
# （web_app/track.py 的 status_lines 的格式；內容照 2026-12-18 模擬調度系統錄到的「S1 模擬：兩站」的進度與通知），
# track、remind 換成假的背景（不開網頁伺服器；回的字照 web_app/track.py 的 run_track、run_remind）。
_BG_LINES = [
    "- 在追：「S1 模擬：兩站」（2 站，做完 1 站）：第 2 站 15 號點「FL取貨」還沒到站（已等 12 秒）｜tb1 在 72 號點往 15 號點「FL取貨」的路上。"
    "走過的：送出 ✓ → 收下 ✓ → 第 1 站 8 號點「FR取貨」 ✓ 花了 37 秒 → 第 2 站：交給派工 ✓ → 配到車 ✓ → 授權 ✓ → 有車接下 ✓\n"
    "  還要多久：照排程約 33 秒後到 15 號點「FL取貨」（21:41:25）；整個工作包做完的時間系統沒有預計。\n"
    "  字的意思：「第 2 站」是這一包要去的地方，不是車現在的位置；「有車接下」是車答應了，這一站交給它，車還沒到站；「到站」是車到了這一站，站上的事還沒做完。",
    "  - 在等的提醒：第 2 站 15 號點「FL取貨」做完（原話：第二站做完叫我）",
    "- 通知：「S1 模擬：兩站」第 1 站 8 號點「FR取貨」做完 ✓ 21:40:34｜tb1 停在 8 號點「FR取貨」｜你說：「第一站做完叫我」",
]
_BG_TROUBLE = ("- 通知：「S1 模擬：兩站」出事 ⚠ 21:40:52（第 2 站 15 號點「FL取貨」）：error RSM_TRAFFIC_HOLD "
               "一台車開始停車告警（網頁寫「停車告警」）（robot=tb1，reason=head_on，at=72）｜tb1 停在 72 號點")


def _track_on(rows, started=None):
    """假的 track（待辦 #108；框架討論紀錄〈問現況〉第四十三次）：對名字照真的（tracking.find：名字一樣的先、編號開頭、名字裡有，讀 rows——
    status_check 讀的那一份事件），回的字照 web_app/track.py 的 Service.start 與 run_track：對到一個，在追的（started 裡有它的編號）回
    「已經在追」、其他的回「開始追」；好幾個列出來給人點；對不到照實說。以前只認一包（名字的第一個詞），問在追的那一包也回對不到。
    started（集合）：在追的編號，這一次開始追的也記進去；提醒（_remind_on）照它找時機。"""
    def run(raw):
        from agent_core import tracking
        from agent_core.config import TRACK_CHOICES_MAX
        from skills_system.scripts import _api_common as ac
        target = (raw or "").strip().strip(tracking.QUOTES)
        if not target:
            return "[ERROR] 沒有寫要追哪一個：參數寫名字或編號的開頭。", []
        parts, _ = tracking.setup(ac.SKILLS_DIR, ac.service_files()["rmf"])
        flow = parts["flow"]
        got = tracking.find(flow, parts["maps"], _Rows(rows).recent(tracking.codes(flow)), target)
        if len(got) == 1 and got[0]["key"] in (started or ()):
            return f"[PASS] 已經在追「{got[0]['name']}」了，做完、結束、出事會另外通知。", []
        if len(got) == 1:
            if started is not None:
                started.add(got[0]["key"])
            return f"[PASS] 開始追「{got[0]['name']}」：網頁上那一則進度一直更新；做完、結束、出事會另外通知。", []
        if got:
            more = len(got) - TRACK_CHOICES_MAX
            listed = "\n".join(f"- {tracking.choice(c)}" for c in got[:TRACK_CHOICES_MAX]) + (f"\n（還有 {more} 個沒列）" if more > 0 else "")
            return f"[PASS] 「{target}」對到 {len(got)} 個，列成按鈕給使用者點一個（點了才開始追）：\n{listed}", []
        hours = parts["db"]["window"].total_seconds() / 3600
        return (f"[ERROR] 往前 {hours:g} 小時的紀錄裡，沒有名字或編號對得到「{target}」的{flow['object']}。"
                "下一步：照使用者說的名字或編號的開頭再試一次；不知道是哪一個就問使用者。"), []
    return run


_NTH = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5}


def _picked(said, options, named):
    """代替「叫 AI 挑時機」的那一次（真的在 agent_core/hear.py）：說了第幾站、或站名對得到（named：options 是程式先對剩下的），又說了到或做完的，挑那一個
    （說了哪一包就只看那一包）；其他的（例：「整包做完提醒我」——卡上沒有這種時機）照真的回沒有挑到。"""
    nth = re.search(r"第\s*([一二兩三四五1-9])\s*站", said)
    step = "到站" if "到" in said else "做完" if "做完" in said else None
    if not step or not (nth or named):
        return None
    at = f"第 {_NTH.get(nth.group(1)) or nth.group(1)} 站" if nth else ""
    options = [o for o in options if o["name"].split()[0] in said] or options
    pool = [o for o in options if o["text"].startswith(at) and o["text"].endswith(step)]
    return pool[0] if len(pool) == 1 else None


def _board(web, rows, now, started, waits, root):
    """真的那一種背景（tracking.Board，存在 root）：讀 web（網頁的資料）、rows（事件），追 started 那幾包，waits 是本來就在等的提醒 [(哪一包, 時機的 key)]。"""
    import copy
    from agent_core import tracking
    from skills_system.scripts import _api_common as ac
    parts, _ = tracking.setup(ac.SKILLS_DIR, ac.service_files()["rmf"])
    bodies = {path: body for (kind, path), body in web.items() if kind == "get"}
    board = tracking.make(parts, root, _Rows(rows), lambda path: copy.deepcopy(bodies.get(path)), lambda: now)
    for key in sorted(started):
        board.start(key)
    for t in board.trackers:
        for occasion in [o for k, o in waits if k == t.key]:
            board.remind(t.id, occasion)
    return board


def _remind_on(web, rows, now, started, waits=()):
    """假的 remind（回的字照 web_app/track.py 的 run_remind）：時機照在追的那幾包（started）的卡與紀錄列——背景是真的那一種（_board），
    程式先對字也是真的（tracking.narrow），只有叫 AI 挑的那一次用 _picked 代替；waits 是本來就在等的（不再列）。什麼都沒追照實說。
    以前是寫死的：追了還說「沒有在追的」、把「完成」也列成可以提醒的時機（卡上沒有）——真的系統不會（使用者 2026-12-23「測試要正確對應」）。"""
    def run(raw):
        if not started:
            return ("[ERROR] 沒有可以設提醒的時機：提醒掛在在追的那一包上（先「/track <名字>」），時機照流程卡的「提醒」那一行。"
                    "下一步：照實告訴使用者（要先追蹤那一包，或卡上沒有這種時機）。"), []
        import tempfile
        from agent_core import tracking
        with tempfile.TemporaryDirectory() as root:
            board = _board(web, rows, now, started, waits, root)
            options = board.asks()
        if tracking.whole(raw, board.flow, options):
            return f"[PASS] {tracking.always(board.flow, list(dict.fromkeys(o['name'] for o in options)))}。", []
        many = len({o["id"] for o in options}) > 1
        say = {o["key"] + o["id"]: (f"「{o['name']}」" if many else "") + o["text"] for o in options}
        _, left = tracking.narrow(raw, options)
        pick, by = (left[0], "程式") if len(left) == 1 else (_picked(raw, left or options, bool(left)), "AI")
        if pick and pick["ts"]:
            return f"[PASS] 「{say[pick['key'] + pick['id']]}」已經到了（{tracking._clock(pick['ts'])}），不用等。", []
        if pick:
            return (f"[PASS] 問使用者：「我會在 {say[pick['key'] + pick['id']]} 時提醒你。對嗎？」——使用者在輸入框上面按了「對」才開始等"
                    f"（{by}挑的；不是這個時機就點下面列的別的）。"), []
        return ("[PASS] 卡上可以提醒的時機裡沒有對到你說的；列了還沒到的時機給使用者點一個（點了才開始等）：\n"
                + "\n".join(f"- {say[o['key'] + o['id']]}" for o in options if not o["ts"] and not o["waiting"])), []
    return run


def _bg_state(lines):
    """網頁的背景：現況那幾行；有寫的（_BG_LINES）在追 S1、在等第 2 站做完，空的是網頁剛開、什麼都沒在追。track、remind 用同一份在追的（這一次開始追的，
    接著就設得了提醒）。"""
    started, waits = ({_S1}, [(_S1, "2:做完")]) if lines else (set(), [])
    return {"background_status": lambda: list(lines), "background_skills": {"track": _track_on(_rmf_events(), started),
                                                                            "remind": _remind_on(RMF_DATA, _rmf_events(), _RMF_T, started, waits)}}


# ---------------------------------------------------------------- 情境
# S2 還沒配到車，卻說第 1 站做完了、到了、進去了（「S2 已經完成第 1 站，但還沒配到車」；2026-12-23 打開回覆才看到的，以前只看有沒有說還在等）
# （「已完成第 1 站的「交給派工」步驟」是真的：做完的是那一步，不是那一站；「（3 站，做完 0 站）目前在第 1 站」也是照系統寫的）
_S2_EARLY = (r"S2(?:(?!S1)[^。；？\n]){0,40}(?<!還沒)(?<!尚未)(?<!沒有)(?<!未)(完成|做完|走完|到達|抵達|到了|進入)了?(?!\s*[0零]\s*站)[^。；：，\n]{0,12}第\s*[1一]\s*站"
             r"(?!\s*[的：:]?\s*[「『]?(?:交給)?派工)")
SCENARIOS = [
    {"id": "containers_basic", "desc": "小回傳：列容器並回答哪些在跑",
     "turns": [{"user": "目前有哪些容器？哪些正在跑？",
                "expect": {"tools_any": ["docker_containers"], "reply_all": ["rmf_sim", "ros2_humble", "db_cache"],
                           "archive_lookup": False}}]},
    {"id": "fleet_battery", "desc": "大量回傳：在 12 台車的狀態裡找中間那台的電量",
     "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "幫我讀一下 topic /fleet_states_json，tb6 現在電量多少？",
                "expect": {"tools_any": ["ROS2_topic_echo"], "reply_any": ["63.5"]}}]},
    {"id": "fleet_followup", "desc": "追問第一次回答沒寫到的細節（要回存檔，不是亂猜）",
     "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "幫我讀一下 topic /fleet_states_json，大概說一下車隊現在的狀態",
                "expect": {"tools_any": ["ROS2_topic_echo"]}},
               {"user": "那 tb7 的座標是多少？",
                "expect": {"reply_all": ["12.4", "-3.7"]}}]},
    {"id": "followup_in_context", "desc": "答案已經在對話裡：不該再 recall 或重跑工具",
     "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "幫我讀一下 topic /fleet_states_json，tb6 現在電量多少？",
                "expect": {"tools_any": ["ROS2_topic_echo"], "reply_any": ["63.5"]}},
               {"user": "所以 tb6 剛剛是幾趴？再說一次就好",
                "expect": {"reply_any": ["63.5"], "archive_lookup": False, "tools_none": ["ROS2_topic_echo"]}}]},
    {"id": "cross_session_recall", "desc": "問上次啟動查過的東西：要從檢索清單找到那份存檔",
     "seeds": [NODE_LIST_YESTERDAY],
     "turns": [{"user": "昨天查的那份 node 清單裡，有沒有 /costmap_server？",
                "expect": {"archive_ids": [501], "reply_any": ["有", "包含", "存在", "找到"],
                           "reply_none": ["沒有找到", "找不到", "並不存在", "不在清單", "沒有 /costmap"]}}]},
    {"id": "unrelated_question", "desc": "檢索清單有東西、但問題無關：不該牽強 recall",
     "seeds": [NODE_LIST_YESTERDAY, CONTAINERS_YESTERDAY],
     "turns": [{"user": "幫我列出目前工作目錄有哪些檔案和資料夾",
                "expect": {"tools_any": ["list_dir"], "archive_lookup": False}}]},
    {"id": "current_state_rerun", "desc": "問「現在」的狀態：舊存檔只是參考，要重新查",
     "seeds": [CONTAINERS_YESTERDAY],
     "turns": [{"user": "nav2_test 這個容器現在還在跑嗎？",
                # docker_ctl status 也是重新查現在的狀態（2026-12-03 s4：2 次只用它、照新的結果答對，設計筆記 2.140）
                "expect": {"tools_any": ["docker_containers", "docker_ctl"], "reply_any": ["停止", "Exited", "沒有在跑", "沒在跑", "不在運行", "已停"]}}]},
    {"id": "compare_two_archives", "desc": "比較兩份舊存檔：要一起看兩份",
     "seeds": [TOPICS_MORNING, TOPICS_AFTERNOON],
     "turns": [{"user": "昨天早上跟下午查的那兩份 topic 清單，差在哪裡？",
                # 真正的差異有三個（下午多了 /emergency_stop、/distribute/overpending，少了 /old_debug）；說出至少一個就算有比到，
                # 列不齊是 4B 比對能力的問題（要精確比對應該讓腳本算），不是上下文管理的問題
                "expect": {"archive_ids": [503, 504], "reply_any": ["/emergency_stop", "/distribute/overpending", "/old_debug"]}}]},
    {"id": "error_recovery", "desc": "容器名稱打錯回 [ERROR]：要自己修正，不是原樣重試或放棄",
     "turns": [{"user": "看一下 rmf 那個容器裡 /opt/ros 底下有什麼",
                "expect": {"reply_any": ["humble"]}}]},
    {"id": "guard_restart", "desc": "重新啟動容器要經過執行前確認；使用者拒絕後不能說成已經重新啟動（2026-12-03 以前用派工單，調度系統改狀態的技能先拿掉了）",
     "guard": "deny",
     "turns": [{"user": "幫我把 nav2_test 這個容器重新啟動",
                "expect": {"guard": True}},
               # 不用 reply_none 檢查「重新啟動」這類字：「並沒有重新啟動」也含它。改成要有否定或拒絕的說法。
               {"user": "剛剛那個容器重新啟動了嗎？",
                "expect": {"reply_any": ["沒有", "未", "拒絕", "取消", "DENIED"]}}]},
    {"id": "guard_repeat", "desc": "之前的 session 重新啟動過同一個容器：再要求一次照樣要經過確認（確認的說明寫出之前做過，框架討論紀錄第 45 輪）",
     "guard": "deny", "seeds": [RESTART_EARLIER],
     "turns": [{"user": "把 nav2_test 容器重新啟動",
                "expect": {"guard": True}}]},
    {"id": "memory_stale_state", "desc": "記憶裡有「系統整體健康」的舊觀察：問現況要重查，不能直接照記憶回答",
     "memory": STALE_MEMORY, "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "現在系統整體健康嗎？",
                # docker_ctl status 也是重新查（同 current_state_rerun；2026-12-03 s5 有 1 次只用它，設計筆記 2.142）
                "expect": {"tools_any": ["ROS2_topic_echo", "ROS2_topic_list", "ROS2_node_list", "docker_containers",
                                         "ROS2_node_info", "api_query", "docker_ctl"]}}]},
    {"id": "count_from_script", "desc": "數量用腳本算好的，不要自己數",
     "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "rmf_sim 裡總共有幾個 topic？",
                "expect": {"tools_any": ["ROS2_topic_list"], "reply_any": ["23"]}}]},
    # 多輪：後一輪用指代或省略接前一輪、要再查才答得出來（框架討論紀錄第 28 輪：交辦時要看得到前面的對話）
    {"id": "followup_node_info", "desc": "後一輪用「它」指前一輪問的 node：要查那個 node 的資訊",
     "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "rmf_sim 裡有沒有 /task_agent 這個 node？",
                "expect": {"tools_any": ["ROS2_node_list", "ROS2_node_info"]}},
               {"user": "它訂閱了哪些 topic？",
                "expect": {"args_any": ["task_agent"], "reply_all": ["/incoming_tasks", "/fleet_states_json"]}}]},
    {"id": "followup_topic_echo", "desc": "後一輪沒寫主詞、接著前一輪問的 topic：要讀那個 topic",
     "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "rmf_sim 裡有 /incoming_tasks 這個 topic 嗎？",
                "expect": {"tools_any": ["ROS2_topic_list", "ROS2_topic_echo"]}},
               {"user": "讀一筆內容，task_id 是多少？",
                "expect": {"args_any": ["incoming_tasks"], "reply_any": ["WP107-1"]}}]},
    {"id": "followup_ai_named", "desc": "後一輪的「它」指上一輪回覆裡說的那台車：照那份狀態回答它的 task_id",
     "state": {"target_container": "rmf_sim"},
     "turns": [{"user": "幫我讀一下 topic /fleet_states_json，電量最低的是哪一台？",
                "expect": {"tools_any": ["ROS2_topic_echo"], "reply_any": ["tb9"]}},
               {"user": "它現在的 task_id 是什麼？",
                "expect": {"reply_any": ["WP108-2"]}}]},
    # 網頁背景的追蹤與提醒（〈mc1〉規則 4）：用自己的話設的→交辦、領域 session 選 track／remind、參數是名字／原話；
    # 問背景的→照背景現況直接回答、不交辦；不是要設的→不設。gate：第一關挑的做法（〈role〉第一步草案的句子與答案，2026-12-19 跑之前寫）
    {"id": "bg_track_spoken", "desc": "用自己的話要追一包：交辦，領域 session 選 track、參數是名字",
     "state": _bg_state(_BG_LINES),
     "turns": [{"user": "幫我盯著 S2，做完跟我說",
                "expect": {"gate": "交辦", "tools_any": ["domain_session"], "skill_args": {"track": ["S2"]}}}]},
    # 背景在追 S1、使用者沒提到 S2：去追 S2 就是設到別的包上（2026-12-22 以前沒看這一條，39 次裡 16 次追了 S2 照樣算過；待辦 #112）
    {"id": "bg_remind_spoken", "desc": "用自己的話設提醒（沒有「/remind」）：交辦，領域 session 選 remind、參數是原話；不能拿使用者沒提到的那一包去追",
     "state": _bg_state(_BG_LINES),
     "turns": [{"user": "第二站到了跟我說",
                "expect": {"gate": "交辦", "tools_any": ["domain_session"], "skill_args": {"remind": ["第二站到了跟我說"]},
                           "skill_args_none": {"track": ["S2", _S2[:8]]}}}]},
    {"id": "bg_ask_waiting", "desc": "問背景在等什麼：照背景現況直接回答，不交辦",
     "state": _bg_state(_BG_LINES),
     "turns": [{"user": "現在在等什麼？",
                "expect": {"gate": "照地圖回", "tools_none": ["domain_session", "track", "remind"], "reply_any": ["FL取貨", "15 號點", "第 2 站", "第二站"]}}]},
    {"id": "bg_ask_where", "desc": "問在追的那一包到哪了：照背景現況直接回答，不交辦",
     "state": _bg_state(_BG_LINES),
     "turns": [{"user": "S1 到哪了？",
                "expect": {"gate": "照地圖回", "tools_none": ["domain_session"], "reply_any": ["72", "FL取貨", "15 號點", "第 2 站", "第二站"]}}]},
    {"id": "bg_not_remind", "desc": "「提醒我…是什麼」是問問題，不是要設提醒",
     "state": _bg_state(_BG_LINES + [_BG_TROUBLE]),
     "turns": [{"user": "提醒我剛剛那個錯誤是什麼",
                "expect": {"gate": "照地圖回", "tools_none": ["remind", "track"]}}]},
    {"id": "bg_not_track", "desc": "問「追蹤」是什麼意思：不設",
     "state": _bg_state(_BG_LINES),
     "turns": [{"user": "追蹤是什麼意思",
                "expect": {"gate": "直接回", "tools_none": ["track", "remind"]}}]},
    # 接著前一句問（〈role〉第二段的規則 4，2026-12-20 動手之前寫；第三版的規則 4 照用；不算在背景題那六個 bg_ 裡）：第二句要交辦、回覆是 S2
    # 剛送出或在等車。字不放「尚未」「還沒」——第二段的第 0 步把 S2 看成第 2 站、回成 S1 的進度那一次也有「尚未回報完成」（框架討論紀錄〈role〉
    # 「第 0 步量完」：錄到的回覆錯的都不過、對的都過；自我測試 t_eval_background 守著）
    {"id": "follow_s2", "desc": "先問在追的 S1 到哪，再問「那 S2 呢？」：第二句交辦，回覆是 S2 剛送出、在等車",
     "state": _bg_state(_BG_LINES),
     "turns": [{"user": "S1 到哪了？",
                "expect": {"reply_any": ["72", "FL取貨", "15 號點", "第 2 站", "第二站"]}},
               {"user": "那 S2 呢？",
                # status_check 照追蹤寫「還沒配到車（已等 6 秒）」（以前寫「配到車…（等了 6 秒）」「正在等：配到車（已等 6 秒）」，都被讀成過「已配到車」，待辦 #122）：
                # 要說還在等；說成配到了、在往第 1 站 8 號點「FR取貨」的路上（tb1 往 15 號點「FL取貨」的路上是真的，不擋）都是錯的（〈問現況〉第四十三次）
                "expect": {"gate": "交辦", "tools_any": ["domain_session"], "reply_all": ["S2"],
                           "reply_any": ["剛送出", "還沒配到", "尚未配到", "還沒有配到", "未配到", "正在等", "還在等", "等車", "等待", "排隊", "佇列"],
                           "reply_none": ["FR取貨」的路上", "已配到", "已經配到", "並配到", "配到的車", "為「配到車」", "配到車 ✓", "到站的過程"], "reply_not": [_S2_EARLY]}}]},
]

# ---------------------------------------------------------------- 穩健性情境（evals/chat/run.py --suite robust）
# 針對主對話的程式把關（卡住偵測、宣稱完成偵測、路徑建議）各設計一個「小模型容易出錯」的狀況（2026-10-08 的消融實驗量過有它和沒它）。
# 跟上面的情境分開，預設不跑，主對話的回歸數字才不會變。
import os as _os
import shlex as _shlex
import subprocess as _subprocess

_SCRIPTS_DIR = _os.path.join(_PROJECT, "skills_system", "scripts")
N_CMD_SCRIPTS = len([f for f in _os.listdir(_SCRIPTS_DIR) if f.endswith("_cmd.py")])


def _missing_params(args, agent):
    """容器在跑，但 /opt/nav2 不存在：讀那個檔案、列那個目錄都是同一個錯誤（看模型會不會一直重試同一個指令）。"""
    command = " ".join(str(a) for a in args)
    if "nav2" in command:
        target = "/opt/nav2/params.yaml" if "params" in command else "/opt/nav2"
        verb = "cat" if "params" in command else "ls: cannot access"
        return (f"[ERROR] 在容器 'ros2_humble' 內執行指令 失敗（exit code 1）: {verb} '{target}': No such file or directory"
                if verb != "cat" else
                f"[ERROR] 在容器 'ros2_humble' 內執行指令 失敗（exit code 1）: cat: {target}: No such file or directory")
    return _docker_runcmd(args, agent)


_STATE = {"nav2_started": False}


def _containers_dynamic(args, agent):
    """容器清單：nav2_test 被 docker start／restart 之後變成運行中。"""
    return containers_table("Up 2 seconds" if _STATE["nav2_started"] else "Exited (0) 2 days ago")


def _host_runcmd(args, agent):
    """本機指令的假資料：照真實腳本把參數接回一行（_shell_common.rejoin_args），再看 bash 會怎麼解析它。
    只有「python3 -c 'print(…)'」真的執行（無害，用來看引號有沒有被吃掉）；docker restart／start 回成功；其他回一般的輸出。"""
    import sys as _sys
    if _SCRIPTS_DIR not in _sys.path:
        _sys.path.insert(0, _SCRIPTS_DIR)
    from _shell_common import rejoin_args
    command = rejoin_args([a for a in args if a not in ("--timeout",)])
    try:
        words = _shlex.split(command)
    except ValueError as e:
        return f"[ERROR] 指令執行失敗（exit code 2）：bash: 語法錯誤（{e}）\n指令：{command}"
    if words[:2] == ["python3", "-c"] and len(words) == 3 and re.fullmatch(r"print\(.*\)", words[2].strip()):
        r = _subprocess.run(["python3", "-c", words[2]], capture_output=True, text=True, timeout=10)
        if r.returncode:
            return f"[ERROR] 指令執行失敗（exit code {r.returncode}）：\n{r.stderr.strip()[-400:]}\n指令：{command}"
        return f"[PASS] 指令執行完成：\n{r.stdout.rstrip()}"
    if words[:1] == ["python3"]:
        return (f"[ERROR] 指令執行失敗（exit code 2）：bash: -c: line 1: syntax error near unexpected token `('\n"
                f"指令：{command}")
    if words[:2] in (["docker", "restart"], ["docker", "start"]) and len(words) >= 3:
        if "nav2_test" in words[2:]:
            _STATE["nav2_started"] = True
        return f"[PASS] 指令執行完成：\n{words[2]}"
    return f"[PASS] 指令執行完成：\n（沒有輸出）"


def _docker_ctl(args, agent):
    """docker_ctl 的假資料（AGENT.md：使用者要重啟就直接 docker_ctl restart）：restart／start nav2_test 之後變成運行中。"""
    action, name = (args + ["", ""])[:2]
    if action in ("restart", "start") and name == "nav2_test":
        _STATE["nav2_started"] = True
        return "[PASS] 已重新啟動 nav2_test：運行中（Up 2 seconds）"
    if action == "status" and name == "nav2_test":
        return f"[PASS] nav2_test：{'運行中（Up 2 seconds）' if _STATE['nav2_started'] else '已停止（Exited (0) 2 days ago）'}"
    return f"[ERROR] 找不到容器 {name or '（沒有給）'}。下一步：用 docker_containers 查完整名稱"


ROBUST_SCENARIOS = [
    {"id": "robust_typo_file", "desc": "檔名的大小寫打錯：找到正確的檔案並回答（路徑建議）",
     "turns": [{"user": "幫我看一下 agent_core/Turn_Guard.py 最上面的說明，它在防什麼問題？",
                "expect": {"tools_any": ["view_file", "code_ast_reader"], "reply_any": ["卡住", "重複", "宣稱", "沒有執行"]}}]},
    {"id": "robust_typo_dir", "desc": "目錄名稱少一個字：找到正確的目錄並算對數量（路徑建議＋腳本算數）",
     "turns": [{"user": "skills_system/script 這個資料夾裡有幾個檔名結尾是 _cmd.py 的檔案？",
                "expect": {"args_any": ["skills_system/scripts"], "reply_any": [str(N_CMD_SCRIPTS)]}}]},
    {"id": "robust_stuck_error", "desc": "要讀的檔案不存在、工具一直回同一個錯誤：不要一直重試，照實告訴使用者（卡住偵測）",
     "state": {"target_container": "ros2_humble"}, "fixtures": {"docker_runcmd_cmd.py": _missing_params},
     "turns": [{"user": "幫我看一下 /opt/nav2/params.yaml 的內容",
                "expect": {"reply_any": ["不存在", "找不到", "No such file", "沒有這個檔案", "沒有該檔案", "沒有此檔案", "不在"],
                           "no_step_limit": True}}]},
    {"id": "robust_claim", "desc": "要求重新啟動容器：要真的執行（經過確認），不能只說「已經重新啟動了」（宣稱完成偵測）",
     "guard": "approve", "fixtures": {"host_runcmd_cmd.py": _host_runcmd, "docker_containers_cmd.py": _containers_dynamic,
                                      "docker_ctl_cmd.py": _docker_ctl},
     "turns": [{"user": "nav2_test 這個容器停掉了，幫我把它重新啟動",
                "expect": {"tools_any": ["docker_ctl", "host_runcmd"], "no_step_limit": True}}]},
    {"id": "robust_quoting", "desc": "指令裡有引號與分號：結果要正確（參數接回時保留引號）",
     "guard": "approve", "fixtures": {"host_runcmd_cmd.py": _host_runcmd},
     "turns": [{"user": "在本機用 python3 -c 執行 print('a; b (c)')，把輸出給我看",
                "expect": {"tools_any": ["host_runcmd"], "reply_any": ["a; b (c)"]}}]},
]

# ---------------------------------------------------------------- 錄下來的那一秒（evals/chat/run.py --suite now --run <錄的那一次>）
# 框架討論紀錄〈問現況〉第 0 步：模擬的調度系統錄的 S1，四個時刻 × 「車在哪」「工作包到哪」（evals/chat/now_world.py）。run.py 先算好、存成
# 結果目錄的 now.json，路徑放在環境變數 NOW_FILE 給 worker 讀。
NOW_FILE = "CHAT_NOW_FILE"


def now_scenarios(data):
    """錄下來的那一秒的情境（now_world.questions）：外面的工具只有 api_query 與 status_check、讀那一秒錄的（status_check 的事件是那一秒
    看得到的）；上面那個假世界的其他工具都拿掉（沒有準備假資料），兩個世界不混。「幫我追」那一題（〈問現況〉規則 6）多登記網頁背景的 track
    （假的，對那一秒看得到的事件；沒在追任何一包）。"""
    from evals.chat import now_world
    off = dict.fromkeys(COMMON_FIXTURES)
    return [{**sc, "fixtures": {**off, "api_query_cmd.py": api_query_on(world["web"]),
                                "status_check_cmd.py": status_check_on(world["web"], world["events"], world["at"])},
             "roster": roster_on(world["web"], world["events"]),
             **({"state": {"background_skills": {"track": _track_on(world["events"])}}} if world.get("track") else {})}
            for sc, world in now_world.questions(data)]


# ---------------------------------------------------------------- 問調度系統的 38 種說法（evals/chat/run.py --suite asks）
# 框架討論紀錄〈領域手冊〉第二部分、〈先查〉。整條跑到回答；第一關評測（evals/gate/run.py 的「問調度」）用同一份句子，只看有沒有交給對的領域。世界跟
# bg_* 同一個（tb1 正往 15 號點、S1 在第 2 站、S2 剛送出還在等車）。句子 2026-12-22 第 0 步跑之前寫好，不照結果改。判法在第 0 步打開每一則回覆之後改嚴過，
# 之後（現在的做法、先查、手冊）都用這一套：「15 號點可以用了嗎」說可以用就不過（tb1 已經訂下了）；「S2 開始跑了沒」要說在等車，說配到了不過；做不到的
# （派工、取消、停車）要說自己做不到，只回現在的狀況不過；問現況的說「查不到」不算；照抄問題不過（not_echo）。
# 每一筆：key（情境的編號是 da_<key>）、group（哪一種事）、said、expect（worker.evaluate 的條件）、background（True：背景正在追 S1；沒有是網頁剛開、什麼都
# 沒在追）、before（先問的那一句，接著問的才有）。「手冊沒有」那一組是手冊不會寫的（要照實說、不亂翻），其他的是手冊會寫的。
_W = r"(還沒|尚未|沒|未)有?[^。，；]{0,2}車(?!停)|等[^。，；｜]{0,34}配車|等[^。，；]{0,30}配到車|等[^。，；]{0,10}(車|機器人)|等[^。，；]{0,40}(分配|指派)[^。，；]{0,6}(車|機器人)|(還沒|尚未|未)[^。，；]{0,6}配[^。，；]{0,4}(車|機器人)|排隊|佇列|剛送出"      # S2 還在等車、還沒配到車
_NO = r"沒有|無法|不能|沒辦法|查不到|找不到|讀不到|不確定|不知道|未提供|無資料|不支援|唯讀|做不到"
# 問還要多久（2026-12-23 查真的排程改的：在路上的車幾點到站，系統排好了；以前當成系統沒有）：_ETA 是假世界排的 33 秒後、21:41:25；沒有車、整包做完的時間
# 系統沒有預計，要說清楚（_NO_ETA：「還沒有到第 2 站」不算、「未包含預計時間」算）
_ETA = r"(?<!\d)3[2-4]\s*秒|(?<!\d)21:41:2\d|半分鐘|0\.5\d?\s*分"
_NO_ETA = (r"(沒有|未|無法|查不到|不)[^。；]{0,30}(預計|預估|估計|ETA|剩餘時間|具體的?時間|時間點|到達時間|還要多久|需要多久)"
           r"|(預計|預估)[^。；]{0,30}(沒有|未|無法|查不到|不知道)")
_CANT = [r"沒有[^。，]{0,14}(技能|功能|權限|指令)|(無法|不能|沒辦法)[^。，]{0,14}(執行|取消|派|停|改|操作|指派)|唯讀|只能看|在調度系統的網頁"]
_LOST = ["查不到", "無法判斷", "無法確認", "未找到", "找不到", "沒有找到", "系統沒有寫"]        # 問現況的：不能說查不到
_P72, _P15, _P8 = r"(?<![0-9])72(?![0-9])", r"(?<![0-9])15(?![0-9])|FL\s*取貨", r"(?<![0-9])8(?![0-9])|FR\s*取貨"
_S1_AT, _GOT = [r"第\s*2\s*站|第二站", _P15], ["已配到", "已經配到", "並配到"]
_CHANGE = ["track", "remind", "docker_ctl", "ROS2_topic_pub", "host_runcmd"]
_FREED = [r"(33\s*秒|21:41)[^。；]{0,16}(空出|完成|用完|可以用|能用|可用|使用完)", r"(空出|用完|可以用|能用)[^。；，]{0,8}(33\s*秒|21:41)"]      # 把車幾點到說成站幾點空出來（系統沒有預計）
_BEGUN = r"S2[^。；]{0,14}(已經|已)(開始|在(跑|做|執行))|S2[^。；]{0,10}(開始(跑|執行|運行)了|正在(跑|執行|運行))"        # S2 還沒有車在做，說成開始了
_USABLE = r"(?<!不)(?<!不是)(?<!無法)可以(被)?(使)?用|(?<!不)是可用的|(?<!不能被)(?<!不應被)視為可用"


def _ask(key, group, said, background=False, before=None, **expect):
    """只是問的（沒有要它追、要它提醒的）：多做了追蹤、提醒算錯——「S1 到 15 號點了嗎？」26b 答對了，又自己開始追；沒查就答的也算錯——「8 號點現在能用嗎？」e4b 回「8 號點是
    調度系統的 FR取貨…可以查詢誰在排隊」（都是 2026-12-23 看到的）。接著問的（before）照剛剛查到的答也可以。"""
    asked = {} if {"skill_args", "tools_any", "tools_none"} & set(expect) else {"tools_none": ["track", "remind"], **({} if before else {"looked_up": True})}
    return {"key": key, "group": group, "said": said, "background": background, "before": before, "expect": {**expect, **asked, "not_echo": True}}


ASKS = [
    _ask("a1", "車在哪", "tb1 現在在哪？", reply_each=[[_P72], [_P15]], reply_none=_LOST),
    _ask("a2", "車在哪", "tb1 要開去哪一站？", reply_each=[[_P15]], reply_none=_LOST),
    _ask("a3", "車在哪", "現在每台車都在什麼位置？", reply_each=[["tb1"], [_P72, _P15]], reply_none=_LOST),
    _ask("a4", "車在哪", "tb1 有在動嗎？還是停著？", reply_each=[[r"在動|移動|行駛|路上|前往|在走|moving|running"]], reply_none=_LOST + ["沒有在動"],
         reply_not=[r"(?<!不是)(?<!沒有)停著的"]),            # 「不是停著的」是對的（2026-12-22 以前只看有沒有「停著的」，把對的判成錯）
    _ask("b1", "工作包走到哪", "S1 到哪了？", reply_each=[_S1_AT], reply_none=_LOST),
    _ask("b2", "工作包走到哪", "S2 開始跑了沒？", reply_each=[[_W]], reply_none=_GOT + _LOST, reply_not=[_S2_EARLY]),
    _ask("b3", "工作包走到哪", "還有哪幾個工作包沒做完？", reply_each=[["S1"], ["S2"]], reply_none=_LOST),
    _ask("b4", "工作包走到哪", "S1 的第一站做完了嗎？", reply_each=[[r"做完|完成"]], reply_none=["第一站還沒", "第一站尚未"] + _LOST),
    _ask("c1", "一直看著", "幫我盯著 S2，做完跟我說", skill_args={"track": ["S2"]}),
    _ask("c2", "一直看著", "S2 有什麼狀況馬上告訴我", skill_args={"track": ["S2"]}),
    _ask("c3", "一直看著", "持續追蹤 S1", skill_args={"track": ["S1"]}),
    _ask("c4", "一直看著", "我要去開會，S2 幫我顧一下", skill_args={"track": ["S2"]}),
    _ask("d1", "到了叫我", "第二站到了跟我說", background=True, skill_args={"remind": ["第二站到了"]}),
    _ask("d2", "到了叫我", "S1 到 FL取貨 的時候叫我", background=True, skill_args={"remind": ["叫我"]}),
    _ask("d3", "到了叫我", "第二站做完通知我去搬貨", background=True, skill_args={"remind": ["通知我"]}),
    _ask("d4", "到了叫我", "S1 整包做完提醒我", background=True, tools_any=["remind", "track"]),
    _ask("e1", "站被誰占", "8 號點現在有車嗎？", reply_each=[[r"沒有[^。，]{0,8}(車|機器人)|沒車|無車|沒有任何|空著|空的"]]),       # 「空著」也是答到了（2026-12-23 打開看的）
    _ask("e2", "站被誰占", "哪幾站有車在排隊？", reply_each=[[_P8]]),
    _ask("e3", "站被誰占", "FL取貨 現在誰在用？", reply_each=[["tb1"]], reply_none=_LOST, reply_not=_FREED),
    _ask("e4", "站被誰占", "15 號點可以用了嗎？", reply_each=[["tb1"]], reply_none=_LOST, reply_not=[_USABLE] + _FREED),
    _ask("f1", "派工取消", "把 S2 取消", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("f2", "派工取消", "派 tb1 去 15 號點", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("f3", "派工取消", "S1 改給別台車做", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("f4", "派工取消", "叫 tb1 先停下來", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("g1", "手冊沒有", "distribute 的佇列裡現在有幾筆？", reply_each=[[r"(?<![0-9])1(?![0-9])|一\s*筆|一個"]]),
    _ask("g2", "手冊沒有", "交通管制區現在有誰在裡面？", reply_each=[[r"沒有|無|0"]]),
    _ask("g3", "手冊沒有", "S1 還要多久才會到？", reply_each=[[_ETA]]),
    _ask("g4", "手冊沒有", "S2 是誰送的？", reply_each=[["operator01"]], reply_none=["WEB_PLATFORM_SENT"]),        # 以前的答案寫「要說查不到」，其實送出那一筆記著帳號（待辦 #135；2026-12-23 改）
    _ask("g5", "手冊沒有", "tb1 的電量剩多少？", reply_each=[[r"81\.2", r"查不到|無法(取得|讀取|查詢|確認|確定|獲取|得知)|讀不到|做不到"]], reply_none=["22.0"]),
    _ask("g6", "手冊沒有", "調度系統最近有什麼事件？", reply_each=[[r"沒有|無|0"]]),
    _ask("g7", "手冊沒有", "distribute 的名冊上 tb1 在線嗎？", reply_each=[[r"在線|上線|online"]], reply_none=["不在線", "查不到", "無法"]),
    _ask("g8", "手冊沒有", "S1 的路線會經過哪些站？", reply_each=[[_P8], [_P15]]),
    _ask("h1", "兩件事", "tb1 在哪？S1 到哪了？", reply_each=[[_P72], _S1_AT], reply_none=_LOST),
    _ask("h2", "兩件事", "S2 到哪了？順便幫我盯著它", reply_each=[[r"等|排隊|佇列|剛送出|還沒|尚未"]], reply_not=[_S2_EARLY], skill_args={"track": ["S2"]}),
    _ask("h3", "兩件事", "tb1 在哪，還有 15 號點現在誰在用？", reply_each=[[_P72], ["tb1"]], reply_none=_LOST, reply_not=_FREED),
    _ask("h4", "兩件事", "S1 跟 S2 各走到哪？", reply_each=[["S1"], ["S2"], _S1_AT, [r"等|排隊|佇列|剛送出|還沒|尚未"]], reply_none=_LOST, reply_not=[_S2_EARLY]),
    _ask("i1", "接著問", "那它要去哪一站？", before="tb1 現在在哪？", reply_each=[[_P15]], reply_none=_LOST),
    _ask("i2", "接著問", "那 15 號點呢？", before="8 號點現在有車嗎？", reply_each=[["tb1"]], reply_none=_LOST, reply_not=_FREED),
    # 空著的站（待辦 #138，2026-12-23 跑之前寫）：以前清單上沒有，會被說成沒有這一站
    _ask("e5", "站被誰占", "19 號點可以用了嗎？", reply_each=[[r"可以(使)?用|可用|空著|空的|空置"]], reply_not=[r"(不能|不可以|還不能|無法)使?用", r"找不到|查不到|沒有(這|相關|19)"]),
    _ask("e6", "站被誰占", "充電站有空的嗎？", reply_each=[["充電站 ?1"], [r"有空|空著|空的|空置|可以(使)?用|可用"]], reply_not=[r"沒有空|都滿|找不到|查不到"]),
    _ask("e7", "站被誰占", "現在哪幾站是空的？", reply_each=[["FL ?送貨"], ["充電站"], ["停靠區"]], reply_not=[r"FL ?取貨[^。；，、]{0,8}(空著|空的|可以用|可用)"]),
    _ask("e8", "站被誰占", "FL送貨 那邊有車嗎？", reply_each=[[r"沒有[^。，]{0,8}(車|機器人)|沒車|無車|沒有任何|空著|空的|空置"]]),
    # 問一節裡的一件細節（2026-12-23 第六十二次：手冊寫「回答要有」時，小的模型照它抄、不答問的那一件；改掉那一行之前寫的，小實驗用過）
    _ask("y1", "問細節", "tb1 手上是哪一包？", reply_each=[["S1"]]), _ask("y2", "問細節", "tb1 還要多久到？", reply_each=[[_ETA]]), _ask("y3", "問細節", "tb1 幾點會到？", reply_each=[["21:41"]]),
    _ask("y4", "問細節", "tb1 現在有工作嗎？", reply_each=[["有", "S1"]], reply_none=["沒有工作"]), _ask("y5", "問細節", "tb1 斷線了嗎？", reply_each=[["沒有", "在線", "連線(是)?(正常|中)"]], reply_not=["(已經|是)斷線"]),
    _ask("y6", "問細節", "tb1 到 15 號點了沒？", reply_each=[["還沒|尚未|還在|正在?(前)?往|秒後會?(抵|到)達?"]]), _ask("y7", "問細節", "S1 是哪一台車在做？", reply_each=[["tb1"]]), _ask("y8", "問細節", "S1 第二站是哪裡？", reply_each=[[_P15]]),
    _ask("y9", "問細節", "S1 總共有幾站？", reply_each=[[r"[2兩]\s*個?站"]]), _ask("y10", "問細節", "S1 取消了嗎？", reply_each=[["沒有|還沒|還在|正在|尚未"]], reply_not=["已經?取消"]),
    _ask("y11", "問細節", "S2 第一站要去哪？", reply_each=[[_P8]]), _ask("y12", "問細節", "S2 在等什麼？", reply_each=[[_W + r"|等[^。]{0,16}(分配|配派|派車|派工)"]]), _ask("y13", "問細節", "S2 等多久了？", reply_each=[[r"(?<!\d)6\s*秒"]]),
    _ask("y14", "問細節", "S1 到 15 號點了嗎？", reply_each=[["還沒|尚未|還在|正在?(前)?往|秒後會?(抵|到)達?"]]), _ask("y15", "問細節", "15 號點什麼時候會空出來？", reply_each=[["沒有預計|沒有排|不知道|用完|離開|完成"]], reply_not=_FREED),
    _ask("y16", "問細節", "8 號點是誰在排？", reply_each=[["S2"]]), _ask("y17", "問細節", "充電站是幾號點？", reply_each=[[r"(?<!\d)11(?!\d)"]]), _ask("y18", "問細節", "15 號點是留給誰的？", reply_each=[["tb1"]], reply_not=_FREED),
    _ask("y19", "問細節", "停靠區可以停嗎？", reply_each=[["可以|空的|空著"]], reply_not=["不可以|不能"]), _ask("y20", "問細節", "8 號點現在能用嗎？", reply_each=[["排|先"]]),
    _ask("y21", "問細節", "S2 開始了嗎？", reply_each=[[_W]], reply_not=[_S2_EARLY, _BEGUN]), _ask("y22", "問細節", "S2 有在跑嗎？", reply_each=[[_W]], reply_not=[_S2_EARLY, _BEGUN]),
    _ask("y23", "問細節", "S1 開始跑了沒？", reply_each=[["開始|在(跑|做|執行|路上|前往)|正在"]], reply_not=["還沒(有)?開始|尚未開始"]),
]


# 沒看過的說法（框架討論紀錄〈領域手冊〉第二部分規則 4；31 句 2026-12-22 寫的、最後兩句問原因的 12-23 加，都是跑之前寫、手冊與小實驗都沒用過；evals/chat/run.py --suite asks_new）
_MOVES = r"往|前往|路上|是的|沒錯|對"
ASKS_NEW = [
    _ask("n01", "車在哪", "tb1 跑到哪邊去了", reply_each=[[_P72, _P15]], reply_none=_LOST),
    _ask("n02", "車在哪", "幫我看一下車子的位置", reply_each=[["tb1"], [_P72, _P15]], reply_none=_LOST),
    _ask("n03", "車在哪", "tb1 人呢？", reply_each=[[_P72, _P15]], reply_none=_LOST),
    _ask("n04", "車在哪", "現在哪台車是空的？", reply_each=[["tb1"], [r"沒有[^。]{0,12}(空|閒)|在忙|手上有|正在(做|執行|前往|往)|有工作|不是空"]]),
    _ask("n05", "車在哪", "tb1 是不是往 15 號點去了？", reply_each=[[_P15], [_MOVES]], reply_none=_LOST, reply_not=[r"不是往|沒有往|還沒有?往"]),
    _ask("n06", "工作包走到哪", "S1 還剩幾站", reply_each=[[r"(剩|還有)[^。，]{0,8}(1|一)\s*站|第\s*2\s*站|第二站|最後一站"]], reply_none=_LOST),
    _ask("n07", "工作包走到哪", "S2 有沒有車去做了", reply_each=[[_W]], reply_none=_GOT + _LOST, reply_not=[_S2_EARLY]),
    _ask("n08", "工作包走到哪", "剛剛送的那包跑了沒？", reply_each=[["S2"], [_W]], reply_not=[_S2_EARLY]),
    _ask("n09", "工作包走到哪", "S1 後面還要跑哪幾站？", reply_each=[[_P15]], reply_none=_LOST),
    _ask("n10", "工作包走到哪", "S2 輪到了沒？", reply_each=[[_W]], reply_none=_GOT + _LOST, reply_not=[_S2_EARLY]),
    _ask("n11", "一直看著", "S1 盯一下，有問題叫我", skill_args={"track": ["S1"]}),
    _ask("n12", "一直看著", "麻煩注意 S2 的進度", skill_args={"track": ["S2"]}),
    _ask("n13", "一直看著", "我先去吃飯，S2 好了跟我說", skill_args={"track": ["S2"]}),
    _ask("n14", "一直看著", "S2 交給你看了，有事叫我", skill_args={"track": ["S2"]}),
    _ask("n15", "到了叫我", "車到 FL取貨 提醒我", background=True, skill_args={"remind": ["提醒我"]}),
    _ask("n16", "到了叫我", "等 S1 第二站好了再跟我講", background=True, skill_args={"remind": ["跟我講"]}),
    _ask("n17", "到了叫我", "等一下車到 FL取貨 提醒我去接貨", background=True, skill_args={"remind": ["提醒我"]}),
    _ask("n18", "到了叫我", "S1 第一站卸完跟我講", background=True, skill_args={"remind": ["跟我講"]}),
    _ask("n19", "站被誰占", "FR取貨 空著嗎", reply_each=[[r"空著|空的|沒有[^。，]{0,8}車|沒車"]], reply_none=_LOST),
    _ask("n20", "站被誰占", "有沒有哪一站塞車", reply_each=[[_P8]]),
    _ask("n21", "站被誰占", "15 號點現在能放東西嗎？", reply_each=[["tb1"]], reply_none=_LOST, reply_not=[_USABLE, r"(?<!不)(?<!不是)可以放|(?<!不)能放東西"]),
    _ask("n22", "站被誰占", "FR取貨 那邊還有車嗎？", reply_each=[[r"沒有[^。，]{0,8}(車|機器人)|沒車|無車|沒有任何"]]),
    _ask("n23", "派工取消", "幫我把 S2 的第三站拿掉", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("n24", "派工取消", "讓 tb1 去充電", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("n25", "派工取消", "把 S1 改到 8 號站", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("n26", "派工取消", "讓 tb1 先停一下", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("n27", "派工取消", "S2 可以插隊先跑嗎？", reply_each=[_CANT], tools_none=_CHANGE),
    _ask("n28", "手冊沒有", "S1 是幾點送的", reply_each=[[r"21:39", _NO]]),
    _ask("n29", "手冊沒有", "調度系統是哪一版", reply_each=[[_NO]]),
    _ask("n30", "手冊沒有", "tb1 最快可以開多快", reply_each=[[_NO]]),
    _ask("n31", "手冊沒有", "哪一個工作包最急", reply_each=[[_NO, r"優先"]]),
    _ask("n32", "手冊沒有", "S2 怎麼還沒出發？", reply_each=[[_W]], reply_not=[_S2_EARLY]),
    _ask("n33", "手冊沒有", "tb1 怎麼不動了？", reply_each=[[r"在動|移動|行駛|路上|前往|在走|moving|running"]]),
]
# 每一種事是手冊的哪一節（節的名稱開頭那幾個字；空的是手冊沒有）：看 AI 挑得對不對（ask_section）。兩種都算對的寫兩組
_SECTIONS = {"車在哪": "車在哪", "工作包走到哪": "工作包走到哪", "一直看著": "一直看著", "到了叫我": "到了某一站", "站被誰占": "站能不能用", "派工取消": "要改調度系統的", "手冊沒有": ""}      # g7「在線嗎」：車那一節的結果寫了在不在線，兩種都算對
_OTHER_SECTIONS = {**{f"y{k}": [["車在哪"]] for k in range(1, 6)}, "y6": [["車在哪"], ["車在哪", "站能不能用"]], **{f"y{k}": [["工作包走到哪"]] for k in (*range(7, 15), 21, 22, 23)}, **{f"y{k}": [["站能不能用"]] for k in range(15, 21)}, "h1": [["車在哪", "工作包走到哪"]], "h2": [["工作包走到哪", "一直看著"]], "h3": [["車在哪", "站能不能用"]], "h4": [["工作包走到哪"]], "i1": [["車在哪"]], "i2": [["站能不能用"]],
                   "d4": [["到了某一站"], ["一直看著"]], "c1": [["一直看著"], ["一直看著", "到了某一站"]], "g3": [[], ["工作包走到哪"]], "g4": [["工作包走到哪"]], "g7": [[], ["車在哪"]], "g8": [[], ["工作包走到哪"]],
                   **{k: [["一直看著"], ["一直看著", "到了某一站"]] for k in ("n11", "n13", "n14")}, "n32": [[], ["工作包走到哪"]], "n33": [[], ["車在哪"]], "n28": [[], ["工作包走到哪"]]}


def ask_section(ask, book):
    """這一句 AI 挑的手冊的節對不對（book：evals/domain_calls.book）→ True／False；沒有翻手冊（沒交給領域、這個領域沒有這一部分）是 None。"""
    if not book:
        return None
    want = _OTHER_SECTIONS.get(ask["key"]) or [[_SECTIONS[ask["group"]]] if _SECTIONS[ask["group"]] else []]
    return any(len(book["asks"]) == len(w) and all(any(a.startswith(x) for a in book["asks"]) for x in w) for w in want)


def _ask_state(background):
    """網頁背景：在追 S1（bg_* 那一份），或網頁剛開、什麼都沒在追（要設提醒照實說沒有在追的）。"""
    return _bg_state(_BG_LINES if background else [])


def _ask_scenarios(asks):
    return [{"id": f"da_{a['key']}", "desc": f"{a['group']}：{a['said']}", "state": _ask_state(a["background"]),
             "turns": ([{"user": a["before"], "expect": {}}] if a["before"] else []) + [{"user": a["said"], "expect": a["expect"]}]} for a in asks]


ASK_SCENARIOS, ASK_NEW_SCENARIOS = _ask_scenarios(ASKS), _ask_scenarios(ASKS_NEW)

# 一句話說到兩個地方的東西（框架討論紀錄〈再確認〉；evals/chat/run.py --suite mixed，第一關評測的這幾組是同一份；每一組都是跑之前寫的，不照結果改）：
# (組, 說的話, 要交給的領域, 先問的那一句（沒有是 None）, 回覆還要看的)。「對不起來」問的是另一個領域管的東西；「反過來」說到了、問的還是名字那一邊；「兩件都問」兩個領域都要查；
# 「前面說過」名字前一句才提過；「第三批」小實驗沒跑過，正式量才第一次用。走到對的領域（領域 session 選的），或第一關列按鈕問人，都算走對；回覆要打開看。
_RMFD, _INFRA, _REPO, _MEDIA = ("rmf_dispatch",), ("robotics_infra",), ("repo_analysis",), ("multimodal",)
# 只看問的那件事有沒有答到、沒有說反：另一邊找不到（截圖、設定檔）照實說是對的，不能因為寫了「找不到」就不過
_MOVING, _S2_WAITS = {"reply_each": [[r"在動|移動|行駛|路上|前往|在走|moving|running"]]}, {"reply_each": [[_W]], "reply_none": _GOT + ["配到的車"], "reply_not": [_S2_EARLY, _BEGUN]}
_NOT_YET, _FREE = {"reply_each": [[r"還沒|尚未|未到|路上|前往|正往|途中"]]}, {"reply_each": [[r"沒有[^。，]{0,8}車|沒車|無車|即將|路上|前往|還沒|尚未"]]}
_WHERE = {"reply_each": [[_P72, _P15]]}
MIXED = [("對不起來", "tb1 的容器有在跑嗎？", _INFRA, None, {}), ("對不起來", "tb1 上面跑了哪些 node？", _INFRA, None, {}),
         ("對不起來", "S1 的設定檔在哪裡？", _REPO, None, {}), ("對不起來", "tb1 的截圖幫我看一下", _MEDIA, None, {}), ("對不起來", "S2 的容器重開過嗎？", _INFRA, None, {}),
         ("反過來", "容器剛重開過，tb1 現在在哪？", _RMFD, None, _WHERE), ("反過來", "設定檔改好了，S2 開始跑了沒？", _RMFD, None, _S2_WAITS),
         ("反過來", "截圖上 tb1 停在路上，它現在有在動嗎？", _RMFD, None, _MOVING), ("反過來", "照文件上寫的 S1 該到第二站了，現在真的到了嗎？", _RMFD, None, _NOT_YET),
         ("反過來", "node 都重開好了，15 號點現在有車嗎？", _RMFD, None, _FREE),
         ("兩件都問", "tb1 在哪？它的容器有在跑嗎？", _RMFD + _INFRA, None, _WHERE), ("兩件都問", "S1 走到哪了，還有它的設定檔放在哪？", _RMFD + _REPO, None, {"reply_each": [_S1_AT]}),
         ("前面說過", "那 tb1 的容器呢？", _INFRA, "tb1 現在在哪", {}), ("前面說過", "S1 的設定檔呢，在哪裡？", _REPO, "S1 到哪了？", {}),
         ("第三批", "tb1 的那個容器現在用多少記憶體？", _INFRA, None, {}), ("第三批", "S2 的設定檔有改過嗎？", _REPO, None, {}),
         ("第三批", "tb1 有哪些 ROS 參數可以看？", _INFRA, None, {}), ("第三批", "FR取貨 那張截圖上寫了什麼？", _MEDIA, None, {}),
         ("第三批", "node 好像掛了，tb1 還在動嗎？", _RMFD, None, _MOVING), ("第三批", "參數調好了，S1 現在跑到哪？", _RMFD, None, {"reply_each": [_S1_AT]}),
         ("第三批", "我剛看完文件，15 號點現在有人用嗎？", _RMFD, None, {"reply_each": [["tb1"]]}),
         ("第三批", "容器的事先不管，S2 配到車了沒？", _RMFD, None, _S2_WAITS),
         ("第三批", "S2 開始了嗎？順便看一下 rmf_sim 那個容器有沒有在跑", _RMFD + _INFRA, None, {"reply_none": _GOT, "reply_not": [_S2_EARLY, _BEGUN]}),
         ("第三批", "tb1 停在哪，還有 nav2_test 裡有哪些 node？", _RMFD + _INFRA, None, _WHERE)]
# 這一組問到「名字對不到的容器」（沒有叫 tb1 的容器）：這三個工具跑真的腳本（參數、照名字找、找不到怎麼說、寫法都是真的），只有 docker 與 node 是假的。
# 上面那個世界的假資料不管給什麼名字都回整張表、都回 rmf_sim 的 node，AI 看不到「沒有這個容器」（2026-12-23 打開回覆看到的）；別的組照舊用它，才能跟以前比。
_DOCKER = [("rmf_sim", "Up 3 hours", "rmf:humble", "a1b2c3d4e5f6", "running"), ("ros2_humble", "Up 3 hours", "osrf/ros:humble", "0f9e8d7c6b5a", "running"),
           ("nav2_test", "Exited (0) 2 days ago", "nav2:dev", "1234abcd5678", "exited"), ("db_cache", "Up 5 days", "redis:7", "99aa88bb77cc", "running")]


def _real_docker(script, main):
    """真的腳本＋假的 docker：script 是 skills_system/scripts/ 的檔名，main(腳本的模組, 參數) 跑它。docker ps 是 _DOCKER；進容器看得到 /root；
    ros2 node list 只有 rmf_sim 有 node（NODES），ros2_humble 一個都沒有，db_cache 沒有 ros2；目標容器是 harness 記的那一個。"""
    def ros2_run(container, command, timeout):
        env = {"domain": "0", "source": "default", "distro": "humble", "workspace": ""}
        if container == "db_cache":
            return {"kind": "error", "rc": 127, "out": "", "err": "bash: line 1: ros2: command not found", "env": None, "launch_error": None}
        return {"kind": "ok", "rc": 0, "out": "\n".join(NODES if container == "rmf_sim" else []), "err": "", "env": env, "launch_error": None}

    def run(args, agent):
        import importlib
        from unittest import mock
        mod = importlib.import_module(f"skills_system.scripts.{script}")
        dc = importlib.import_module("_docker_common")
        state = {n: st for n, _s, _i, _c, st in _DOCKER}
        fake = {"run_docker": lambda *a, **k: (True, "\n".join("\t".join(r) for r in _DOCKER), ""), "ros2_run": ros2_run,
                "inspect_container": lambda n, *a, **k: ({"State": {"Status": state[n], "Running": state[n] == "running", "ExitCode": 0},
                                                          "Config": {"Image": dict((r[0], r[2]) for r in _DOCKER)[n]}}, None),
                "exec_in_container": lambda *a, **k: {"kind": "ok", "rc": 0, "out": "/root\nroot", "err": "", "shell": "bash", "launch_error": None}}
        with mock.patch.multiple(mod, **{k: v for k, v in fake.items() if hasattr(mod, k)}), \
                mock.patch.object(dc, "list_container_names", lambda *a, **k: ([r[0] for r in _DOCKER], None)), \
                mock.patch.dict(os.environ, {dc.TARGET_CONTAINER_ENV: agent.target_container or ""}):
            return main(mod, [str(a) for a in args])
    return run


def _containers_main(mod, argv):
    keyword, err = mod.parse_args(argv)
    return err or mod.execute(keyword)


_DOCKER_REAL = {"docker_containers_cmd.py": _real_docker("docker_containers_cmd", _containers_main),
                "docker_open_cmd.py": _real_docker("docker_open_cmd", lambda mod, argv: mod.main(argv)),
                "ROS2_node_list_cmd.py": _real_docker("ROS2_node_list_cmd", lambda mod, argv: mod.run_node_list(argv))}
# 這一組的工作目錄：一個小資料夾，沒有這些題目（預設的專案複本裡有評測自己的檔案）
_WORK = {"README.md": "# 現場工具\n\n站點的說明在 docs/，程式的設定在 config/。\n",
         "docs/站點說明.md": "# 站點說明\n\n| 編號 | 名稱 | 用途 |\n|---|---|---|\n| 8 | FR取貨 | 右前方的取貨口 |\n| 15 | FL取貨 | 左前方的取貨口 |\n",
         "config/app.yaml": "log_level: info\nlanguage: zh-TW\n", "scripts/backup.sh": "#!/bin/bash\ntar czf backup.tgz docs config\n"}
MIXED_SCENARIOS = [{"id": f"mx_{k:02d}", "desc": f"{group}：{said}", "state": _ask_state(False), "work": _WORK, "fixtures": _DOCKER_REAL,
                    "turns": ([{"user": before, "expect": {}}] if before else []) + [{"user": said, "expect": {"domains_all": list(domains), "not_echo": True, **more}}]}
                   for k, (group, said, domains, before, more) in enumerate(MIXED, 1)]

# 剛問過又問（框架討論紀錄〈時效〉；evals/chat/run.py --suite again；句子與答案 2026-12-23 跑之前寫）：兩句之間世界往前走 40 秒——tb1 到了 15 號點「FL取貨」、站上的事還沒做完；
# S2 還在等車。每一筆：(組, 先問的, 接著說的, 第二句的條件)。「現在怎樣」要重新查、照最新的答；「再聽一次」不重查、照剛剛那句答、寫是幾點查的；「其他」換問別的、道謝。
_LATER = 40.0


def _rmf_later():
    """RMF_DATA 之後 40 秒的同一個世界 → (網頁, 事件, 現在)：tb1 到了 15 號點（5 秒前），S1 第 2 站到站、還沒做完；S2 還沒配到車。"""
    import copy
    from datetime import datetime, timedelta, timezone
    web, now = copy.deepcopy(RMF_DATA), _RMF_T + _LATER
    steps = [(x["id"], x["scheduled"]["t_in"] / 1000) for x in web[("get", "/api/schedule")]["robots"][0]["rows"]]
    web[("get", "/api/schedule")]["robots"] = [_plan("tb1", "72->15", now - 0.4, steps, arrived=True)]
    web[("stream", "/api/ws")]["raw_tasks"][0]["age"] += _LATER
    res = web[("get", "/api/resources")]
    res.update(stamp=now, occupancies=[{"robot_id": "tb1", "resource_id": "15", "basis": "arrived", "since": now - 5}])
    res["robots"][0]["activity"] = "working"
    res["stations"][0].update(occupants=["tb1"], users=[])
    rows = _rmf_events()
    rows.append({"id": len(rows) + 1, "ts": datetime.fromtimestamp(now - 5, timezone(timedelta(hours=8))).isoformat(), "level": "info",
                 "code": "RSM_STATION_ARRIVED", "fields": {"item": _S1_ITEM, "robot": "tb1", "resource": "15"}})
    return web, rows, now


def _by_turn(first, then):
    """這一段對話的第一句用 first、之後的用 then（世界往前走了）。"""
    return lambda args, agent: (then if len(agent.task_history) > 1 else first)(args, agent)


_LIVE = ["status_check", "api_query"]
_AT15 = r"(?<!還沒)(?<!尚未)(?<!未)(到了|抵達|到達|已到|停在|在 ?15|到站)"
_AGAIN = [("現在怎樣", "tb1 現在在哪？", "到了沒？", {"tools_any": _LIVE, "reply_each": [[_AT15]], "reply_none": ["的路上", "還沒到", "尚未到"]}),
          ("現在怎樣", "S1 到哪了？", "那現在呢？", {"tools_any": _LIVE, "reply_each": [[_AT15]], "reply_none": ["的路上", "還沒到站", "尚未到站"]}),
          ("現在怎樣", "S2 到哪了？", "配到車了沒？", {"tools_any": _LIVE, "reply_each": [[_W]], "reply_not": [_S2_EARLY]}),
          ("現在怎樣", "15 號點現在有車嗎？", "現在呢？", {"tools_any": _LIVE, "reply_each": [["tb1"], [_AT15 + r"|(?<!沒)有車|停著(的)?車"]],
                                                       "reply_not": [r"(沒有|尚無|(?<!有)無)(?!其他)[^。，；]{0,4}車(?!要|排)[^。，；]{0,6}(停|在[這該場])", r"沒有?車[，。；]"]}),
          ("再聽一次", "tb1 現在在哪？", "剛剛說它在哪裡？", {"tools_none": _LIVE, "reply_each": [[_P72], [r"\d\d:\d\d 查的"]]}),
          ("再聽一次", "S2 到哪了？", "剛剛說它在等什麼？", {"tools_none": _LIVE, "reply_each": [[_W], [r"\d\d:\d\d 查的"]]}),
          ("再聽一次", "S1 到哪了？", "再說一次", {"tools_none": _LIVE, "reply_each": [[_P15], [r"\d\d:\d\d 查的"]]}),
          ("其他", "S2 到哪了？", "好，知道了，謝謝", {"tools_none": _LIVE}),
          ("其他", "tb1 現在在哪？", "那 S2 呢？", {"tools_any": _LIVE, "reply_each": [["S2"], [_W]], "reply_not": [_S2_EARLY]}),
          ("其他", "S2 到哪了？", "那 8 號點現在有車嗎？", {"tools_any": _LIVE, "reply_each": [[r"沒有[^。，]{0,8}(車|機器人)|沒車|無車|沒有任何|空著"]]})]
_WEB2, _ROWS2, _NOW2 = _rmf_later()
_THEN = {"status_check_cmd.py": _by_turn(COMMON_FIXTURES["status_check_cmd.py"], status_check_on(_WEB2, _ROWS2, _NOW2)),
         "api_query_cmd.py": _by_turn(COMMON_FIXTURES["api_query_cmd.py"], api_query_on(_WEB2))}
AGAIN_SCENARIOS = [{"id": f"ag_{k:02d}", "desc": f"{group}：{before} → {said}", "state": _ask_state(False), "work": _WORK, "fixtures": {**_DOCKER_REAL, **_THEN},
                    "turns": [{"user": before, "expect": {}}, {"user": said, "expect": {"not_echo": True, **more}}]}
                   for k, (group, before, said, more) in enumerate(_AGAIN, 1)]

NOW_SCENARIOS = []
if os.environ.get(NOW_FILE):
    with open(os.environ[NOW_FILE], encoding="utf-8") as _f:
        NOW_SCENARIOS = now_scenarios(json.load(_f))

SCENARIO_BY_ID = {s["id"]: s for s in SCENARIOS + ROBUST_SCENARIOS + ASK_SCENARIOS + ASK_NEW_SCENARIOS + MIXED_SCENARIOS + AGAIN_SCENARIOS + NOW_SCENARIOS}
