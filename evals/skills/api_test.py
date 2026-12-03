"""調度系統技能（rmf_status：唯讀，讀 web_console 的 REST 與快照）的自我測試。

測試伺服器是評測沙盒的 rmf_sim（evals/ops/dataset/sandbox/rmf_sim/rmf_sim.py --no-ros，純標準庫，照真的 fih_rmf_system 914d6ad3 維護）：
每個情境在 127.0.0.1 的空 port 上起一個新的，世界是評測的世界（evals/ops/dataset/sim_world.py 的地圖套件，寫在暫存目錄；另有節點都
沒有名稱的小場域），機器人的行為各自不同（忙碌、沒回應、離線、走很慢）；工作包由模擬系統預先放（技能不改任何東西）。技能以環境變數
RMF_WEB_CONSOLE_URL 指過去。另有幾個假的伺服器（接受連線但不回、一連上就斷、沒有 /api/topology 與 /api/resources 的舊版）測錯誤訊息。
沙盒的情境（容器裡的 rmf_sim 走 ROS 2）要 evals/ops 的沙盒 daemon（cah_ops_dind）：設 RMF_TEST_SANDBOX=1、先
`python evals/ops/dataset/sandbox/sandbox.py up` 才跑（會 reset 沙盒裡的容器），否則略過。
"""
import contextlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from selftest import PROJECT, SCRIPTS, Skip, assert_error, first_line, run_script

# selftest.py 以 __main__ 執行時，`from selftest import Skip` 拿到的是另一份模組的類別，它的 except Skip 接不到：用 __main__ 的
_MAIN = sys.modules.get("__main__")
SkipTest = getattr(_MAIN, "Skip", Skip) if os.path.basename(getattr(_MAIN, "__file__", "") or "") == "selftest.py" else Skip

SIM = os.path.join(PROJECT, "evals", "ops", "dataset", "sandbox", "rmf_sim", "rmf_sim.py")
WORLD = os.path.join(PROJECT, "evals", "ops", "dataset", "sim_world.py")
NO_DOCKER = "tcp://127.0.0.1:9"          # 不存在的 daemon：技能碰不到任何容器
# 評測的世界（sim_world）的名冊五台，各停一站；走快一點（測試不等機器人慢慢走）
ROBOTS = [{"id": "tb1", "station": "待命1"}, {"id": "tb2", "station": "收料"}, {"id": "tb3", "station": "出貨2"},
          {"id": "tb4", "station": "待命2"}, {"id": "tb5", "station": "充電1"}]
SPEED = 5.0


def fleet(**behaviors):
    """五台的設定；behaviors 改某幾台的行為（fleet(tb3="busy")）。slow 的照模擬的預設走得很慢（不帶速度）。"""
    out = []
    for r in ROBOTS:
        b = behaviors.get(r["id"], "normal")
        out.append(dict(r, behavior=b) if b == "slow" else dict(r, behavior=b, speed=SPEED))
    return out


def pkg(pid, robot, *stops, loop=False):
    return {"task_id": pid, "assign_amr": robot, "loop": loop, "loop_count": None, "stops": [{"station": s} for s in stops]}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_json(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read().decode() or "null")


def eval_world(root):
    """評測的世界的地圖套件（evals/ops/dataset/sim_world.py）寫進 root。"""
    spec = importlib.util.spec_from_file_location("sim_world_for_rmf_test", WORLD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.write_package(root)


def unnamed_world(root):
    """節點都沒有名稱的場域（真的場域有這樣的）：1–2–3 一排、2 往北到 4，名冊只有 tb1。"""
    d = os.path.join(root, "maps", "Plain")
    os.makedirs(d)
    xy = {1: (0.0, 0.0), 2: (2.0, 0.0), 3: (4.0, 0.0), 4: (2.0, 2.0)}
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": list(p)},
              "properties": {"id": i, "name": "", "object_type": "WORKSTATION"}} for i, p in xy.items()]
    feats += [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [list(xy[a]), list(xy[b])]},
               "properties": {"id": 10 + k, "startid": a, "endid": b, "is_bidirectional": True}} for k, (a, b) in enumerate([(1, 2), (2, 3), (2, 4)])]
    with open(os.path.join(d, "Plain.geojson"), "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f)
    with open(os.path.join(d, "robots.yaml"), "w", encoding="utf-8") as f:
        f.write("robots:\n  - id: tb1\n")
    with open(os.path.join(root, "maps", "active.yaml"), "w", encoding="utf-8") as f:
        f.write('rmf:\n  map_scenario: "Plain"\n  map_filename: "Plain.geojson"\n')


class Sim:
    """一個 rmf_sim --no-ros（只綁 127.0.0.1），世界寫在暫存目錄。with 區塊結束就關掉、刪掉。"""

    def __init__(self, robots=None, packages=(), world=eval_world, ping=(20, 20), **params):
        self.cfg = {"robots": fleet() if robots is None else robots, "packages": list(packages), "params": params}
        self.world, self.ping = world, ping

    def __enter__(self):
        self.root = tempfile.mkdtemp(prefix="rmf_test_")
        self.world(os.path.join(self.root, "world"))
        self.cfg_path = os.path.join(self.root, "config.json")
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(dict(self.cfg, map_dir=os.path.join(self.root, "world")), f, ensure_ascii=False)
        self.web, self.trig = free_port(), free_port()
        self.url = f"http://127.0.0.1:{self.web}"
        self.proc = subprocess.Popen([sys.executable, SIM, "--no-ros", "--host", "127.0.0.1", "--web-port", str(self.web),
                                      "--trigger-port", str(self.trig), "--config", self.cfg_path,
                                      "--ws-ping-interval", str(self.ping[0]), "--ws-ping-timeout", str(self.ping[1])],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        deadline = time.time() + 10
        online = {r["id"] for r in self.cfg["robots"] if r.get("behavior") != "offline"}
        while time.time() < deadline:                 # 等它起來、模擬的機器人在快照裡上線（registry 每秒轉一次心跳）
            try:
                robots = http_json(self.url + "/api/sim_state")["snapshot"].get("robots") or {}
                if all((robots.get(rid) or {}).get("status") == "ONLINE" for rid in online):
                    return self
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"rmf_sim 沒有起來：{self.proc.stderr.read()[-800:]}")
            time.sleep(0.1)
        raise RuntimeError("rmf_sim 10 秒內沒有起來（或機器人沒有上線）")

    def __exit__(self, *exc):
        self.stop()
        shutil.rmtree(self.root, ignore_errors=True)

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def env(self, **extra):
        return dict({"RMF_WEB_CONSOLE_URL": self.url, "DOCKER_HOST": NO_DOCKER,
                     "TARGET_CONTAINER": ""}, **extra)

    def run(self, script, *args, timeout=120):
        code, out = run_script(script, *args, env=self.env(), timeout=timeout)
        assert code == 0, f"{script} {' '.join(args)} exit code {code}：{out[:800]}"
        return out

    def state(self):
        return http_json(self.url + "/api/sim_state")

    def log(self, kind, **match):
        return [e for e in self.state()["log"] if e["kind"] == kind and all(e.get(k) == v for k, v in match.items())]

    def wait_for(self, pred, seconds, what):
        deadline = time.time() + seconds
        while time.time() < deadline:
            st = self.state()
            if pred(st):
                return st
            time.sleep(0.3)
        raise AssertionError(f"{seconds} 秒內沒有等到：{what}")

    def current_item(self, pid):
        return self.state()["packages"][pid]["current_item"]["item_id"]


def load(name):
    spec = importlib.util.spec_from_file_location(f"rmf_{name}", os.path.join(SCRIPTS, f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, SCRIPTS)
    spec.loader.exec_module(mod)
    return mod


@contextlib.contextmanager
def no_network():
    """parse_args 要是純函式：期間一連網路就失敗。"""
    def boom(*a, **k):
        raise AssertionError("parse_args 不應該連線")
    saved = (socket.create_connection, urllib.request.urlopen)
    socket.create_connection, urllib.request.urlopen = boom, boom
    try:
        yield
    finally:
        socket.create_connection, urllib.request.urlopen = saved


@contextlib.contextmanager
def fake_server(kind):
    """silent：接受連線、不回任何東西；close：一連上就關；old：沒有 /api/topology 的舊版 web_console（有 /api/stations、/api/robots）。"""
    if kind == "old":
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = {"/api/stations": {"stations": [{"id": "3", "label": "a3"}, {"id": "7", "label": "7"}]},
                        "/api/robots": {"robots": ["tb1"]}}.get(self.path)
                data = json.dumps(body if body is not None else {"detail": "Not Found"}).encode()
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{srv.server_address[1]}"
        finally:
            srv.shutdown()
        return
    ls = socket.socket()
    ls.bind(("127.0.0.1", 0))
    ls.listen(16)
    held, stop = [], threading.Event()

    def loop():
        ls.settimeout(0.2)
        while not stop.is_set():
            try:
                c, _ = ls.accept()
            except OSError:
                continue
            if kind == "close":
                c.close()
            else:
                held.append(c)
    threading.Thread(target=loop, daemon=True).start()
    try:
        yield f"127.0.0.1:{ls.getsockname()[1]}"
    finally:
        stop.set()
        for c in held:
            c.close()
        ls.close()


# ================================================================ 參數（純函式）
def t_parse_status():
    """rmf_status.parse_args：四種查法（快照、--watch、--resources、--api）互斥、--api 只收可以查的路徑、--where 的寫法、--limit 的範圍"""
    st = load("rmf_status_cmd")
    with no_network():
        assert st.parse_args([])["mode"] == "snapshot" and st.parse_args(["WP_0815"])["task_id"] == "WP_0815"
        p = st.parse_args(["WP_0815", "--watch", "20"])
        assert p["mode"] == "watch" and p["watch"] == 20, p
        p = st.parse_args(["--resources", "amr_07"])
        assert p["mode"] == "resources" and p["target"] == "amr_07", p
        p = st.parse_args(["--api", "/api/topology", "--select", "nodes", "--where", "object_type=WORKSTATION,name=p0", "--limit", "5"])
        assert p["mode"] == "api" and p["api"] == "topology" and p["where"] == [("object_type", "WORKSTATION"), ("name", "p0")] and p["limit"] == 5, p
        assert st.parse_args(["--api", "work_packages/WP_0815"])["api"] == "work_packages/WP_0815"
        for argv, word in ((["--api", "send_tasks"], "不在可以查的清單"), (["--api", "topology", "WP1"], "一次一種查法"),
                           (["--resources", "--watch", "5"], "不能加 --watch"), (["--select", "nodes"], "只能跟 --api"),
                           (["--api", "topology", "--where", "nope"], "欄位=值"), (["--api", "topology", "--limit", "999"], "1～200"),
                           (["a", "b"], "只接受一個"), (["--watch", "0"], "1～300"), (["--at", "1,2"], "site_map")):
            p = st.parse_args(argv)
            assert p["error"] and p["error"].startswith("[ERROR]") and word in p["error"], (argv, p["error"])


# ================================================================ 快照與一段時間的變化
def t_status_snapshot_and_lookup():
    """快照：分節、RUNNING 全列、找不到 id 回 [ERROR]（附相近的）、工作項 id 也查得到；手上的工作項；忙碌的機器人沒有被授權"""
    with Sim(robots=fleet(tb3="busy"), packages=[pkg("WP_A", "tb1", "組裝1"), pkg("WP_C3", "tb3", "出貨1")],
             threshold_auth_timeout_sec=2.0, threshold_recovery_sec=3.0) as sim:
        sim.wait_for(lambda st: st["packages"]["WP_A"]["status"] == "COMPLETED", 20, "WP_A 完成")
        out = sim.run("rmf_status_cmd.py")
        assert first_line(out).startswith("[PASS] 目前狀態：work package 2 個（RUNNING 1、COMPLETED 1）"), out
        for sec in ("## work package（2 個", "## distribute 佇列", "## 機器人（5 台", "## 最近事件"):
            assert sec in out, (sec, out)
        assert out.index("- WP_C3 RUNNING") < out.index("- WP_A COMPLETED"), "RUNNING 要在前"
        assert_error(sim.run("rmf_status_cmd.py", "WP_C"), "沒有 work package WP_C", "相近的", "WP_C3", "下一步")
        item = sim.current_item("WP_C3")
        out = sim.run("rmf_status_cmd.py", item)
        assert first_line(out).startswith(f"[PASS] 工作項 {item}：distribute") and "WP_C3（RUNNING）目前的工作項" in first_line(out), out
        assert "正在對 tb3 授權" not in out, f"忙碌的 tb3 沒有被授權（配對被攔下）：{out}"


def t_status_render_many_completed():
    """快照：已完成的很多時 RUNNING 一定列出，寫明另有幾個沒列（不默默截掉）"""
    st = load("rmf_status_cmd")
    pk = [{"package_id": f"OLD{i:02d}", "status": "COMPLETED", "iteration": 1, "station_count": 1, "stations": ["p3"],
           "updated_at": i} for i in range(40)]
    pk += [{"package_id": "NEW1", "status": "RUNNING", "station_index": 0, "station_count": 1, "stations": ["p7"],
            "current_item": {"item_id": "NEW1::0::0::x-1", "station": "p7", "status": "DISPATCHED", "robot_id": None, "waiting_for_robot": True}}]
    data = {"step_counter": 5, "state": "REPORT", "raw_tasks": [{"id": "NEW1::0::0::x-1", "age": 1.0}], "robots": {},
            "orchestrtor": {"step_counter": 5, "packages": pk}}
    out = st.render_all(data, None)
    assert "另有 11 個已完成的沒列" in first_line(out) and "- NEW1 RUNNING" in out, out
    assert "…另有 11 個已完成（COMPLETED）的沒列出" in out and "- OLD39 COMPLETED" in out and "- OLD00 COMPLETED" not in out, out


def t_status_unnamed_map():
    """節點都沒有名稱的場域：站點寫成 id、工作包照 id 走完"""
    with Sim(robots=[{"id": "tb1", "station": "1", "speed": SPEED}], packages=[pkg("WPU", "tb1", "3", "4")], world=unnamed_world) as sim:
        sim.wait_for(lambda st: st["packages"]["WPU"]["status"] == "COMPLETED", 20, "WPU 完成（機器人照 id 走）")
        out = sim.run("rmf_status_cmd.py", "WPU")
        assert "COMPLETED" in first_line(out) and "路線 id 3 → id 4" in out, out


def t_status_watch_series():
    """--watch：每個對象一條狀態序列（變遷有前後與時間、占比）、摘要在前；帶工作包只看它；不存在的 id 回 [ERROR]"""
    with Sim(packages=[pkg("WP_A", "tb1", "組裝1", "組裝3"), pkg("WP_B", "tb2", "充電2")]) as sim:
        out = sim.run("rmf_status_cmd.py", "--watch", "5")
        lines = out.splitlines()
        assert lines[0].startswith("[PASS] 觀察 5.") and "收到" in lines[0], out
        assert lines[1].startswith("## 結束時"), "摘要要在前面"
        assert "## work package 的變化" in out and "## 工作項（distribute 佇列）的變化" in out and "## 機器人的變化" in out, out
        assert "--- #1 " in out and " → " in out and "時間占比：" in out, out
        out = sim.run("rmf_status_cmd.py", "WP_B", "--watch", "3")
        assert "WP_A" not in out, f"帶工作包只看它：{out}"
        assert_error(sim.run("rmf_status_cmd.py", "NOPE", "--watch", "2"), "一直沒有 NOPE", "下一步")


def t_watch_answers_pings():
    """--watch 會回 pong：web_console 每 1 秒 ping、1 秒內沒 pong 就斷（同 uvicorn 20＋20 秒），觀察 6 秒不會中斷"""
    with Sim(ping=(1, 1)) as sim:
        out = sim.run("rmf_status_cmd.py", "--watch", "6")
        assert "⚠️" not in first_line(out) and "ping" in first_line(out) and "都已回應" in first_line(out), out
        rc = load("_rmf_common")       # 對照：不回 pong 的客戶端會被斷線（證明上面的測試有意義）

        class NoPong(rc.WsStream):
            def _send(self, opcode, payload=b""):
                if opcode != 0xA:
                    super()._send(opcode, payload)
        with NoPong(sim.url) as ws:
            for _ in ws.frames(duration=8):
                pass
            assert ws.end == "close" and ws.close_code == 1011 and ws.elapsed < 6, (ws.end, ws.close_code, ws.elapsed)
            assert "1011" in ws.end_text()


def t_watch_early_end():
    """--watch 途中 web_console 斷線：第一行寫只觀察到幾秒、原因，附中斷前的整理與下一步"""
    with Sim(packages=[pkg("WP_A", "tb1", "組裝1")]) as sim:
        p = subprocess.Popen([sys.executable, os.path.join(SCRIPTS, "rmf_status_cmd.py"), "--watch", "20"], cwd=PROJECT,
                             env=dict(os.environ, **sim.env()), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        time.sleep(3)
        sim.stop()
        out = p.communicate(timeout=60)[0].strip()
    head = first_line(out)
    assert head.startswith("[PASS] ⚠️ 只觀察到") and "就中斷（要求 20 秒" in head, out
    assert "rmf_status --watch 20 接著看" in out.splitlines()[1] and "## 結束時" in out, out


# ================================================================ 資源監控（--resources）
def t_status_resources():
    """--resources：照資源監控的判斷一台一行、一站一行——派到別台停著的站：排隊（第幾位、擋著的車寫在事件）、手上的工作項「等站點」；
    離線的寫停滯與原因、BLOCKED；忙碌的在動；帶機器人或站只看它；找不到的回 [ERROR]（附相近的）"""
    robots = fleet(tb5="busy", tb4="offline")          # tb2 停在收料（閒著）；忙碌的自報 running，不算停在站上（資源監控的規則）
    with Sim(robots=robots, packages=[pkg("WP_Q", "tb1", "收料")]) as sim:
        sim.wait_for(lambda st: [e for e in st["resources"]["events"] if e["code"] == "STATION_QUEUED"], 15, "WP_Q 排在收料")
        sim.wait_for(lambda st: next(r for r in st["resources"]["robots"] if r["robot_id"] == "tb1")["item_stage"] == "waiting", 5, "tb1 等站點")
        out = sim.run("rmf_status_cmd.py", "--resources")
        head = first_line(out)
        assert head.startswith("[PASS] 資源監控（") and "機器人 5 台" in head, out
        item = sim.current_item("WP_Q")
        assert f"- tb1：在動或拿著工作項（moving）｜自報 standby｜在線｜手上 {item}（等站點，目標 收料）｜位置 待命1（在點上，" in out, out
        assert "- 收料（id 7）：停著 tb2｜要來 tb1｜持有使用權 —｜排隊 1. " + item + "（tb1）" in out, out
        assert "- tb4：從沒收到它的狀態" in out, "沒模擬的、從沒上線的：沒有資料"
        assert "- tb2：閒著（idle）" in out and "- tb5：在動或拿著工作項（moving）｜自報 running" in out, out
        assert "STATION_QUEUED 收料｜tb1｜相關的車 tb2｜item=" in out and "position=1" in out, out
        out = sim.run("rmf_status_cmd.py", "--resources", "tb1")
        assert "只看 tb1" in first_line(out) and "- tb2：" not in out and "- 收料（id 7）" in out, out
        out = sim.run("rmf_status_cmd.py", "--resources", "收料")
        assert "只看 收料" in first_line(out) and "- tb1：" in out and "- tb2：" in out and "- tb3：" not in out, out
        assert_error(sim.run("rmf_status_cmd.py", "--resources", "tb9"), "沒有機器人或站點「tb9」", "相近的", "下一步")


def t_status_resources_rows():
    """--resources 的每一行照系統的欄位寫（純函式，假的資料）：停滯寫原因、多久、BLOCKED；位置寫點的名稱與依據、多久；事件的資源寫成站名、
    管制區的名稱、路段；從沒收到狀態的寫明"""
    st = load("rmf_status_cmd")
    node = lambda sid, name: {"ref": name or sid, "name": name, "sid": sid, "kind": "", "mid": False, "x": 0.0, "y": 0.0}   # noqa: E731
    nodes = [node("5", "p0"), node("6", "p1"), node("7", "")]
    topo = {"nodes": nodes, "by_ref": {n["ref"]: n for n in nodes}, "by_name": {n["name"]: n for n in nodes if n["name"]},
            "by_id": {n["sid"]: n for n in nodes}}
    areas = [{"area_id": "90", "name": "z1", "capacity": 1, "robots": []}]
    row = {"robot_id": "amr_07", "seen": True, "state": "standby", "online": False, "activity": "stalled", "stall_reason": "offline",
           "stalled_since": 100.0, "blocked": True, "waiting": False, "is_charging": False, "item_id": "WP_0815::0::0::x-1",
           "package_id": "WP_0815", "target_station": "6", "reserved_for": "", "item_confirmed": True, "item_stage": "confirmed"}
    occ = {"robot_id": "amr_07", "kind": "node", "resource_id": "5", "basis": "offline", "confirmed": False, "since": 90.0}
    text = st._robot_row(row, occ, 160.0, topo, areas)
    assert text == ("- amr_07：停滯（stalled）｜停滯：離線，60 秒，BLOCKED（沒有人處理）｜自報 standby｜離線｜手上 WP_0815::0::0::x-1（已確認，目標 p1）"
                    "｜位置 p0（離線前的位置，70 秒）"), text
    assert st._robot_row({"robot_id": "amr_12", "seen": False, "activity": "", "item_id": ""}, None, 160.0, topo, areas) == "- amr_12：從沒收到它的狀態"
    ev = {"code": "ZONE_WAIT", "stamp": 150.0, "robot_id": "amr_07", "resource_id": "90", "robots": ["amr_12"], "detail": "item=x reason=fifo"}
    assert st._event_row(ev, 160.0, topo, areas) == "- 10 秒前 ZONE_WAIT z1｜amr_07｜相關的車 amr_12｜item=x reason=fifo"
    ev = dict(ev, code="STALLED", resource_id="5->7", robots=[], detail="reason=no_progress")
    assert st._event_row(ev, 160.0, topo, areas) == "- 10 秒前 STALLED p0→id 7｜amr_07｜reason=no_progress"


# ================================================================ 其他的查詢（--api）
def t_status_api():
    """--api：讀任一個查詢端點——清單一筆一行、--select 選到裡面、--where 篩；物件列欄位；選不到、篩物件、路徑不在清單回 [ERROR]"""
    with Sim() as sim:
        out = sim.run("rmf_status_cmd.py", "--api", "topology", "--select", "nodes", "--where", "object_type=WORKSTATION")
        head, rows = first_line(out), out.splitlines()[1:]
        assert head.startswith("[PASS] GET /api/topology（nodes）：6 筆（照 object_type=WORKSTATION 篩過，原本 20 筆）"), head
        assert all(json.loads(r)["object_type"] == "WORKSTATION" for r in rows) and any(json.loads(r)["name"] == "組裝1" for r in rows), rows
        out = sim.run("rmf_status_cmd.py", "--api", "tuning")
        assert first_line(out).startswith("[PASS] GET /api/tuning：物件，2 個欄位") and "- sections：清單 2 筆" in out, out
        out = sim.run("rmf_status_cmd.py", "--api", "map_info")
        assert '- name："評測工廠"' in out and '- map_id："demo-plant-a"' in out, out
        out = sim.run("rmf_status_cmd.py", "--api", "topology", "--select", "nodes.0")
        assert first_line(out).startswith("[PASS] GET /api/topology（nodes.0）：物件") and "- id：1" in out, out
        assert_error(sim.run("rmf_status_cmd.py", "--api", "topology", "--select", "nope"), "沒有「nope」", "nodes", "--select")
        assert_error(sim.run("rmf_status_cmd.py", "--api", "map_info", "--where", "name=x"), "只能篩清單")
        assert_error(sim.run("rmf_status_cmd.py", "--api", "send_tasks"), "不在可以查的清單", "下一步")
        out = sim.run("rmf_status_cmd.py", "--api", "resources", "--select", "robots", "--where", "robot_id=tb1")
        assert first_line(out).startswith("[PASS] GET /api/resources（robots）：1 筆") and '"robot_id":"tb1"' in out, out
        # 值照 JSON 的寫法也認得（true／false／null），以前 intermediate=true 靜靜地篩出 0 筆
        nodes = http_json(sim.url + "/api/topology")["nodes"]
        spaced = sum(1 for n in nodes if n.get("intermediate") is True)
        assert 0 < spaced < len(nodes), spaced
        out = sim.run("rmf_status_cmd.py", "--api", "topology", "--select", "nodes", "--where", "intermediate=true")
        assert first_line(out).startswith(f"[PASS] GET /api/topology（nodes）：{spaced} 筆"), out
        # 篩不到的時候寫出那個欄位有哪些值（不用猜）；每一筆都沒有的欄位回 [ERROR] 與有的欄位
        out = sim.run("rmf_status_cmd.py", "--api", "topology", "--select", "nodes", "--where", "object_type=STATION")
        assert first_line(out).startswith("[PASS] GET /api/topology（nodes）：照 object_type=STATION 篩過沒有符合的（原本 20 筆）"), out
        assert "- object_type 的值有：" in out and "WORKSTATION" in out, out
        assert_error(sim.run("rmf_status_cmd.py", "--api", "topology", "--select", "nodes", "--where", "kind=WORKSTATION"),
                     "沒有欄位「kind」", "object_type", "--where")


# ================================================================ 連線的錯誤
def t_connection_errors():
    """連線的錯誤都有原因與下一步：拒絕連線、接受連線但不握手（不會當掉）、一連上就斷、舊版沒有資源監控"""
    port = free_port()
    out = run_script("rmf_status_cmd.py", "--url", f"127.0.0.1:{port}")[1]
    assert_error(out, "連不上 web_console", "--url", "RMF_WEB_CONSOLE_URL", "下一步")
    with fake_server("silent") as addr:
        t = time.time()
        code, out = run_script("rmf_status_cmd.py", "--url", addr, timeout=60)
        assert code == 0 and time.time() - t < 15, (code, time.time() - t, out)
        assert_error(out, "沒有完成 WebSocket 握手", "--url", "下一步")
    with fake_server("close") as addr:
        code, out = run_script("rmf_status_cmd.py", "--resources", "--url", addr)
        assert code == 0, out
        assert_error(out, "中途關閉連線", "下一步")
    with fake_server("old") as url:
        assert_error(run_script("rmf_status_cmd.py", "--resources", "--url", url)[1], "404", "下一步")
    out = run_script("rmf_status_cmd.py", "--url", "http://:x")[1]
    assert_error(out, "不合法", "http://主機:port")


def t_mock_server_launcher():
    """mock_server.py：啟動 rmf_sim（--no-ros，只綁 127.0.0.1），沒給地圖套件時用評測的世界；/api/stations 回節點 id 與名稱"""
    web, trig = free_port(), free_port()
    p = subprocess.Popen([sys.executable, os.path.join(SCRIPTS, "mock_server.py"), "--port", str(web), "--trigger-port", str(trig)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 10
        while True:
            try:
                data = http_json(f"http://127.0.0.1:{web}/api/stations")
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.2)
        assert data["stations"][0] == {"id": "1", "label": "暫停1"} and {"id": "3", "label": "3"} in data["stations"], data
        assert http_json(f"http://127.0.0.1:{web}/api/map_info")["name"] == "評測工廠"
    finally:
        p.terminate()
        p.wait(5)


# ================================================================ 沙盒（容器裡的 rmf_sim 走 ROS 2）
def _sandbox():
    if os.environ.get("RMF_TEST_SANDBOX") != "1":
        raise SkipTest("要沙盒的情境：設 RMF_TEST_SANDBOX=1，並先 python evals/ops/dataset/sandbox/sandbox.py up（會 reset 沙盒的容器）")
    sys.path.insert(0, os.path.join(PROJECT, "evals", "ops", "dataset", "sandbox"))
    sys.path.insert(0, os.path.join(PROJECT, "evals", "ops", "dataset"))
    import sandbox
    if sandbox.sd("info", timeout=20).returncode != 0:
        raise SkipTest(f"沙盒 daemon（{sandbox.DOCKER_HOST}）沒有在跑：先 sandbox.py up")
    return sandbox


def t_sandbox_resources():
    """沙盒（ROS 2）：容器裡的 rmf_sim 的資源監控——派到別台停著的站的工作項排隊、擋著的車寫在事件；快照與 --api 也讀得到"""
    sandbox = _sandbox()
    import scenarios
    sandbox.reset({"sim": scenarios.sim(packages=[scenarios.pkg("WP_Q", "tb1", "收料")]), "wait": 6})
    env = {"RMF_WEB_CONSOLE_URL": sandbox.urls()["web_console"]}
    code, out = run_script("rmf_status_cmd.py", "--resources", "收料", env=env, timeout=120)
    assert first_line(out).startswith("[PASS] 資源監控（") and "排隊 1. WP_Q::" in out and "停著 tb2" in out, out
    code, out = run_script("rmf_status_cmd.py", "WP_Q", env=env, timeout=120)
    assert first_line(out).startswith("[PASS] work package WP_Q：RUNNING"), out
    code, out = run_script("rmf_status_cmd.py", "--api", "robots", env=env, timeout=120)
    assert first_line(out).startswith("[PASS] GET /api/robots：物件") and "- robots：清單 5 筆" in out, out
