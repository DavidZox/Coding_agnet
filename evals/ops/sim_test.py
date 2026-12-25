"""模擬的調度系統（evals/ops/dataset/sandbox/rmf_sim/rmf_sim.py）本身的離線測試：在主機上跑 --no-ros（訊息在程序裡繞一圈），
照真的 fih_rmf_system 核對（harness 讀得到的照新版 094b06383：資源監控每台那一列、定位不到與推估佔用、OverPending、/api/schedule、
網頁的 GET；其他照 914d6ad3，送工作包還是舊的 POST /api/send_tasks，待辦 #169 ⑤）——HTTP 的路徑、回應與驗證錯誤的形狀，/api/ws 一幀的欄位，交握（配對就占住、confirm 之後
機器人回 no、授權逾時先退回 raw 再進 OverPending、刪除、完成訊號只認配到的那台），名冊（序號形式的 id、topic 名稱換字元、
名冊裡沒模擬的顯示離線），RM 的等站點，機器人的各種行為，設定錯誤，沒有 PyYAML 時用的小 YAML 解析器。

世界 B 是評測用的世界（evals/ops/dataset/sim_world.py 寫的地圖套件）；世界 A 是這裡造的小場域（序號形式的 id、間格節點、
單行道、沒有底圖、map_info 沒有版本）。由 evals/ops/selftest.py 執行：t_* 各一個情境，docstring 第一行是名稱。"""
import base64
import importlib.util
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
DATASET = os.path.join(HERE, "dataset")
SIM_PATH = os.path.join(DATASET, "sandbox", "rmf_sim", "rmf_sim.py")
SCRIPTS = os.path.join(PROJECT, "skills_system", "scripts")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def world_b(root):
    """評測用的世界（sim_world）寫進 root，回傳 root。"""
    _load("sim_world_for_test", os.path.join(DATASET, "sim_world.py")).write_package(root)
    return root


# 世界 A：主線 1–2–3–4–5（3 是間格節點），2 往北到乙站1、1 往北到充電甲，5→7 是單行道（待命甲只進不出：從那裡出發沒有路，直線走）
A_NODES = {1: (0.0, 0.0, "", "INTERSECTION"), 2: (2.0, 0.0, "甲站1", "WORKSTATION"), 3: (4.0, 0.0, "", None),
           4: (6.0, 0.0, "甲站2", "WORKSTATION"), 5: (8.0, 0.0, "甲站3", "WORKSTATION"), 6: (2.0, 2.0, "乙站1", "WORKSTATION"),
           7: (8.0, 2.0, "待命甲", "PARKING"), 8: (0.0, 2.0, "充電甲", "CHARGING_STATION")}
A_LANES = [(1, 2, True), (2, 3, True), (3, 4, True), (4, 5, True), (2, 6, True), (1, 8, True), (5, 7, False)]
A_ROSTER = ["ab1", "cd-2", "ef.3", "gh4"]


def world_a(root):
    d = os.path.join(root, "maps", "SmallA")
    os.makedirs(d)
    feats = []
    for i, (x, y, name, kind) in A_NODES.items():
        props = {"id": i, "frame": "map", "name": name}
        if kind:
            props["object_type"] = kind
        if i == 3:
            props["segment_id"] = 900
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [x, y]}, "properties": props})
    for k, (a, b, both) in enumerate(A_LANES):
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [list(A_NODES[a][:2]), list(A_NODES[b][:2])]},
                      "properties": {"id": 100 + k, "startid": a, "endid": b, "is_bidirectional": both}})
    for zid, props, ring in ((200, {"type": "traffic_zone", "name": "甲排", "capacity": 2, "node_list": [2, 3, 4, 5], "entry_nodes": [1]},
                              [[1.5, -0.5], [8.5, -0.5], [8.5, 0.5], [1.5, 0.5], [1.5, -0.5]]),
                             (201, {"type": "keepout"}, [[3.0, 1.0], [5.0, 1.0], [5.0, 2.0], [3.0, 2.0], [3.0, 1.0]])):
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": dict(props, id=zid)})
    with open(os.path.join(d, "SmallA.geojson"), "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, ensure_ascii=False)
    with open(os.path.join(d, "map_info.yaml"), "w", encoding="utf-8") as f:
        f.write("maps:\n  SmallA.geojson:\n    map_id: small-a\n    name: 小場域   # 沒有 version\n")
    with open(os.path.join(d, "robots.yaml"), "w", encoding="utf-8") as f:
        f.write("# 名冊\nrobots:\n" + "".join(f"  - id: {r}\n" for r in A_ROSTER) + "  - id: 9bad\n  - id: ab1\n")
    with open(os.path.join(root, "maps", "active.yaml"), "w", encoding="utf-8") as f:
        f.write('site_name: "小場域"\nrmf:\n  map_scenario: "SmallA"\n  map_filename: "SmallA.geojson"\n')
    return root


# ================================================================ 起一個 rmf_sim --no-ros；HTTP 與最小的 WebSocket 客戶端
def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Sim:
    def __init__(self, world, cfg, extra=()):
        self.world, self.cfg, self.extra = world, cfg, list(extra)
        self.stderr = ""

    def __enter__(self):
        self.root = tempfile.mkdtemp(prefix="rmf_sim_test_")
        self.world(os.path.join(self.root, "world"))
        cfg_path = os.path.join(self.root, "config.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(dict(self.cfg, map_dir=os.path.join(self.root, "world")), f, ensure_ascii=False)
        self.web, self.trig = _free_port(), _free_port()
        self.proc = subprocess.Popen([sys.executable, "-B", SIM_PATH, "--no-ros", "--host", "127.0.0.1", "--web-port", str(self.web),
                                      "--trigger-port", str(self.trig), "--config", cfg_path, *self.extra],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        deadline = time.time() + 10
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError("rmf_sim 沒有起來：" + self.proc.stderr.read()[-1500:])
            try:
                if self.get("/api/robots")[0] == 200:
                    return self
            except OSError:
                pass
            time.sleep(0.1)
        raise RuntimeError("rmf_sim 10 秒內沒有回應")

    def __exit__(self, *exc):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.stderr = self.proc.stderr.read()
        shutil.rmtree(self.root, ignore_errors=True)

    def req(self, method, path, body=None, raw=None, port=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request(f"http://127.0.0.1:{port or self.web}{path}", data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, _parse(resp.read(), resp.headers), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, _parse(e.read(), e.headers), dict(e.headers)

    def get(self, path, port=None):
        return self.req("GET", path, port=port)

    def send(self, *packages):
        st, body, _ = self.req("POST", "/api/send_tasks", list(packages))
        assert st == 200, (st, body)
        return body

    def state(self):
        return self.get("/api/sim_state")[1]

    def log(self, kind, **match):
        return [e for e in self.state()["log"] if e["kind"] == kind and all(e.get(k) == v for k, v in match.items())]

    def package(self, pid):
        return self.state()["packages"].get(pid) or {}

    def frame(self):
        return self.ws_frames()[0]

    def ws_frames(self, n=1, pong=True, timeout=5):
        """連 /api/ws 收 n 幀（JSON）；伺服器關閉連線時記 ("close", code) 就結束。pong=False：收到 ping 不回。"""
        s = socket.create_connection(("127.0.0.1", self.web), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        s.sendall((f"GET /api/ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                   "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += s.recv(4096)
        head, buf = buf.split(b"\r\n\r\n", 1)
        assert b" 101 " in head.split(b"\r\n")[0], head
        out = []
        try:
            while len(out) < n:
                got = _ws_frame(buf)
                while got is None:
                    chunk = s.recv(65536)
                    if not chunk:
                        return out
                    buf += chunk
                    got = _ws_frame(buf)
                (op, payload), used = got
                buf = buf[used:]
                if op == 1:
                    out.append(json.loads(payload))
                elif op == 9 and pong:
                    mask = os.urandom(4)
                    s.sendall(bytes([0x8A, 0x80 | len(payload)]) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))
                elif op == 8:
                    out.append(("close", struct.unpack("!H", payload[:2])[0]))
                    return out
        finally:
            s.close()
        return out


def _parse(data, headers):
    return json.loads(data) if "json" in headers.get("Content-Type", "") else data


def _ws_frame(buf):
    if len(buf) < 2:
        return None
    op, n, off = buf[0] & 0x0F, buf[1] & 0x7F, 2
    if n == 126:
        if len(buf) < 4:
            return None
        n, off = struct.unpack("!H", buf[2:4])[0], 4
    elif n == 127:
        if len(buf) < 10:
            return None
        n, off = struct.unpack("!Q", buf[2:10])[0], 10
    if len(buf) < off + n:
        return None
    return (op, buf[off:off + n]), off + n


def wait(cond, seconds, what):
    deadline = time.time() + seconds
    while time.time() < deadline:
        got = cond()
        if got:
            return got
        time.sleep(0.2)
    raise AssertionError(f"{seconds} 秒內沒有等到：{what}")


def pkg(pid, robot, *stops):
    return {"task_id": pid, "assign_amr": robot, "stops": [{"station": s} for s in stops]}


# ================================================================ 不經 HTTP：假的時鐘直接驅動狀態機
class _Clock:
    def __init__(self):
        self.mod = _load("rmf_sim_under_test", SIM_PATH)
        self.t = 1_000_000.0
        self.mod.now = lambda: self.t

    def run(self, sim, seconds, step=0.05):
        end = self.t + seconds
        while self.t < end:
            self.t += step
            sim.tick()


def _handshakes(sim, rid):
    return [fields["is_authored"] for topic, fields in sim.inbox if topic == f"/{rid}/handshake_states"]


def t_sim_online_and_evict():
    """模擬：上線、離線（5 秒：留最後的狀態與延遲）、除名（60 秒：全部清空）；電量是 0～1、在充電站算充電；/fleet_states 只放 running 的"""
    c = _Clock()
    with tempfile.TemporaryDirectory(prefix="rmf_sim_unit_") as root:
        sim = c.mod.Sim({"map_dir": world_b(root), "robots": [{"id": "tb1", "station": "充電1", "battery": 80}, {"id": "tb2", "station": "待命1"}]})
        c.run(sim, 3)
        view = sim.dist.ui_view()["robots"]
        assert view["tb1"]["status"] == view["tb2"]["status"] == "ONLINE" and view["tb3"]["status"] == "OFFLINE", view
        rs = sim._robot_state(sim.robots["tb1"], c.t)
        assert 0.8 <= rs["current_state"]["battery_level"] < 0.81 and rs["current_state"]["is_charging"] is True, rs
        assert rs["robot_id"] == "tb1" and rs["sequence"]["state"] == "standby", rs
        assert sim.registry.fleet()["robots"] == [], "standby 的不在 /fleet_states"
        sim.robots["tb1"].behavior = "offline"
        c.run(sim, 7)
        v = sim.dist.ui_view()["robots"]["tb1"]
        assert v["status"] == "OFFLINE" and v["last_known_state"] == "standby" and v["delay"] >= 5 and v["x"] is None, v
        c.run(sim, 60)
        v = sim.dist.ui_view()["robots"]["tb1"]
        assert v["last_known_state"] is None and v["delay"] is None, v
        assert [e for e in sim.log if e["kind"] == "robot_evicted" and e["robot"] == "tb1"], "除名要記下來"


def t_sim_robot_handshake():
    """模擬：機器人的交握——受理回 yes、重送的 authorize 再回 yes、等 confirm 時不接別筆、對不上的 confirm 不理、confirm 之後回 no 並沿節點走、
    之後的 authorize 不理、做過的工作項不受理、30 秒等不到 confirm 就放棄並回 no"""
    c = _Clock()
    with tempfile.TemporaryDirectory(prefix="rmf_sim_unit_") as root:
        sim = c.mod.Sim({"map_dir": world_b(root), "robots": [{"id": "tb2", "station": "待命1"}, {"id": "tb3", "station": "收料"}],
                         "done_ids": {"tb2": ["OLD-1"]}})
        r2 = sim.robots["tb2"]
        sim._robot_command(r2, "authorize", "OLD-1", "收料")
        assert _handshakes(sim, "tb2") == [], "做過的工作項不受理"
        sim._robot_command(r2, "authorize", "T-1", "收料")
        sim._robot_command(r2, "authorize", "T-1", "收料")
        assert _handshakes(sim, "tb2") == ["yes", "yes"] and r2.state == "WAITING_CONFIRM", (_handshakes(sim, "tb2"), r2.state)
        sim._robot_command(r2, "authorize", "T-2", "收料")
        assert _handshakes(sim, "tb2") == ["yes", "yes"], "等 confirm 時不接別筆"
        sim._robot_command(r2, "confirm", "T-9", "")
        assert r2.state == "WAITING_CONFIRM", "對不上的 confirm 不理"
        sim._robot_command(r2, "confirm", "T-1", "")
        assert _handshakes(sim, "tb2")[-1] == "no" and r2.state == "MOVING", (_handshakes(sim, "tb2"), r2.state)
        assert all(k in sim.world.nodes for k in r2.route) and r2.edge == f"{r2.route[0]}->{r2.route[1]}", (r2.route, r2.edge)
        n = len(sim.inbox)
        sim._robot_command(r2, "authorize", "T-1", "收料")
        assert len(sim.inbox) == n, "confirm 之後的 authorize 不理"
        r3 = sim.robots["tb3"]
        sim._robot_command(r3, "authorize", "T-3", "出貨1")
        c.run(sim, 31)
        assert r3.state == "IDLE" and [e for e in sim.log if e["kind"] == "robot_confirm_timeout" and e["robot"] == "tb3"], r3.state
        assert [e for e in sim.log if e["kind"] == "handshake" and e["robot"] == "tb3" and e["value"] == "no"], "放棄時回 no"


def t_sim_config():
    """模擬：設定——hold_stations 寫站名或節點 id 都對到同一個站、沒給 robots 時名冊每一台都跑（停在站上，不在間格節點）、
    錯的設定一律說原因（不在名冊、不認得的參數、找不到的站、不認得的行為、hold_stations 不是清單、工作包不合格、不是地圖套件）"""
    c = _Clock()
    with tempfile.TemporaryDirectory(prefix="rmf_sim_unit_") as root:
        b = world_b(root)
        sim = c.mod.Sim({"map_dir": b, "robots": [{"id": "tb1"}], "params": {"hold_stations": ["14", "nowhere"]}})
        assert sim.station_held("出貨2") and sim.station_held("14") and not sim.station_held("出貨1") and sim.station_held("nowhere"), sim.held
        sim = c.mod.Sim({"map_dir": b})
        assert list(sim.robots) == ["tb1", "tb2", "tb3", "tb4", "tb5"], list(sim.robots)
        assert not any(sim.world.nodes[r.node]["intermediate"] for r in sim.robots.values())
        for bad, want in (({"robots": [{"id": "zz9"}]}, "不在名冊"), ({"params": {"authorize_timeout_sec": 5}}, "不認得"),
                          ({"robots": [{"id": "tb1", "station": "nowhere"}]}, "找不到"), ({"robots": [{"id": "tb1", "behavior": "lazy"}]}, "behavior"),
                          ({"params": {"hold_stations": "出貨2"}}, "清單"), ({"packages": [{"stops": []}]}, "不合格"),
                          ({"map_dir": os.path.join(root, "nope")}, "active.yaml")):
            try:
                c.mod.Sim(dict({"map_dir": b}, **bad))
            except ValueError as e:
                assert want in str(e), (bad, str(e))
            else:
                raise AssertionError(f"應該拒絕：{bad}")


def t_sim_mini_yaml():
    """模擬：沒有 PyYAML 時用的小 YAML 解析器跟 PyYAML 的結果一樣（地圖套件會用到的寫法：巢狀、清單、行內清單與物件、引號、註解、數字）"""
    m = _load("rmf_sim_yaml", SIM_PATH)
    cases = [("a: 1\nb: [1, 2.5, 'x', \"y\"]\nc:\n  - k: v\n    n: 2\n  - k: w\nd: ~\ne: yes\nf: 0x1F\ng: 1_000\nh: -1.5e+3\n",
              {"a": 1, "b": [1, 2.5, "x", "y"], "c": [{"k": "v", "n": 2}, {"k": "w"}], "d": None, "e": True, "f": 31, "g": 1000, "h": -1500.0}),
             ("robots:\n- id: x1\n- id: x-2   # comment\nother: {p: 1, q: [a, b]}\n",
              {"robots": [{"id": "x1"}, {"id": "x-2"}], "other": {"p": 1, "q": ["a", "b"]}}),
             ("maps:\n  A.geojson:\n    map_id: a-b\n    name: 測試 # 註解\n    version: 2\n",
              {"maps": {"A.geojson": {"map_id": "a-b", "name": "測試", "version": 2}}}),
             ("k: 'it''s'\nl: \"a: b\"\nm: http://x:8/y\nn:\n  -\n    - 1\n    - 2\n", {"k": "it's", "l": "a: b", "m": "http://x:8/y", "n": [[1, 2]]}),
             ("- 1\n- 2\n", [1, 2]), ("just a string\n", "just a string"), ("", None),
             ("origin: [0.0, -1, 2.5]\nnegate: 0\nmode: trinary\nx: .5\ny: 1.\nz: 012\nw: 08\n",
              {"origin": [0.0, -1, 2.5], "negate": 0, "mode": "trinary", "x": 0.5, "y": 1.0, "z": 10, "w": "08"})]
    for text, want in cases:
        got = m.mini_yaml(text)
        assert got == want and type(got) is type(want), (text, got)


def _rm_codes(sim, code, **match):
    return [e for e in sim.rm.events if e["code"] == code and all(e.get(k) == v for k, v in match.items())]


def t_sim_resources_stalls():
    """模擬：資源監控的停滯照 914d6ad3 的規則——還沒算過時 available false；離線馬上算停滯（保守佔用、confirmed false）；自報 running
    卻 30 秒走不到 0.1 m 是 no_progress；閒著拿著已 confirm 的工作項、不在目標站 30 秒是 standby_with_item，放開之後 RECOVERED"""
    c = _Clock()
    with tempfile.TemporaryDirectory(prefix="rmf_sim_unit_") as root:
        cfg = {"map_dir": world_b(root),
               "robots": [{"id": "tb1", "station": "待命1"}, {"id": "tb2", "station": "收料", "speed": 0.001},
                          {"id": "tb3", "station": "出貨2"}, {"id": "tb4", "station": "待命2"}, {"id": "tb5", "station": "暫停1"}],
               "packages": [{"task_id": "WP_Z", "assign_amr": "tb3", "stops": [{"station": "組裝1"}],
                             "_preset_items": {"robot": "tb3", "confirmed_by_distribute": True}},
                            {"task_id": "WP_N", "assign_amr": "tb2", "stops": [{"station": "組裝3"}]}]}
        sim = c.mod.Sim(cfg)
        view = sim.rm.view()
        assert view["available"] is False and "wait_requests" not in view and view["robots"] == [], view
        c.run(sim, 3)
        view = sim.rm.view()
        assert view["available"] is True and list(view)[:4] == ["available", "age_sec", "run_id", "stamp"] and len(view["run_id"]) == 8, view
        rows = {r["robot_id"]: r for r in view["robots"]}
        assert [r["robot_id"] for r in view["robots"]] == ["tb1", "tb2", "tb3", "tb4", "tb5"]
        assert rows["tb1"]["activity"] == "idle" and rows["tb1"]["seen"] and rows["tb1"]["state"] == "standby", rows["tb1"]
        assert rows["tb3"]["item_stage"] == "confirmed" and rows["tb3"]["target_station"] == "9" and rows["tb3"]["activity"] == "moving", rows["tb3"]
        occ = {o["robot_id"]: o for o in view["occupancies"]}
        assert occ["tb1"]["kind"] == "node" and occ["tb1"]["resource_id"] == "19" and occ["tb1"]["basis"] == "near_node", occ
        st = {x["station_id"]: x for x in view["stations"]}
        assert "2" not in st and st["19"]["occupants"] == ["tb1"] and st["9"]["users"] == ["tb3"], st["19"]
        sim.robots["tb4"].behavior = "offline"
        c.run(sim, 40)
        rows = {r["robot_id"]: r for r in sim.rm.view()["robots"]}
        assert rows["tb4"]["stall_reason"] == "offline" and rows["tb4"]["blocked"] and rows["tb4"]["activity"] == "stalled", rows["tb4"]
        occ = {o["robot_id"]: o for o in sim.rm.view()["occupancies"]}
        assert occ["tb4"]["basis"] == "offline" and occ["tb4"]["confirmed"] is False, occ["tb4"]
        assert rows["tb2"]["stall_reason"] == "no_progress" and rows["tb2"]["state"] == "running", rows["tb2"]
        assert rows["tb3"]["stall_reason"] == "standby_with_item" and rows["tb3"]["stalled_since"] > 0, rows["tb3"]
        assert _rm_codes(sim, "STALLED", robot_id="tb4") and _rm_codes(sim, "STALLED", robot_id="tb3")
        assert "reason=standby_with_item" in _rm_codes(sim, "STALLED", robot_id="tb3")[0]["detail"]
        item = sim.orch.packages["WP_Z"].items[0].item_id
        sim.dist.task_finished("tb3", item)
        c.run(sim, 1)
        rows = {r["robot_id"]: r for r in sim.rm.view()["robots"]}
        assert rows["tb3"]["stall_reason"] == "" and rows["tb3"]["item_id"] == "" and _rm_codes(sim, "RECOVERED", robot_id="tb3"), rows["tb3"]
        assert all(e["code"] for e in sim.rm.view()["events"]) and len(sim.rm.view()["events"]) <= 50


# 094b06383 的 /api/resources 每台那一列（resource_ledger._robot 的欄位，順序照 msg_codec.resource_states_to_dict）
ROW_KEYS = ["robot_id", "seen", "state", "online", "activity", "stall_reason", "stalled_since", "blocked", "waiting", "is_charging", "item_id",
            "package_id", "target_station", "reserved_for", "item_confirmed", "item_stage", "fault_state", "fault_reason", "fault_since",
            "reset_confirmed", "held", "hold_reason", "hold_operator", "hold_since", "hold_stopped", "hold_work", "unlocated", "nearest",
            "nearest_m", "item_sent_since", "unlocated_since", "traffic_hold", "traffic_hold_reason", "traffic_hold_with", "traffic_hold_since",
            "traffic_hold_at", "yielding", "yield_with", "yield_since", "yield_spot", "map_id", "map_version", "map_state", "can_cancel",
            "battery_pct", "v", "omega"]


def t_sim_resources_new_version():
    """模擬：資源監控照 094b06383——每台那一列的欄位與順序（沒收過狀態的也一樣）、電量是 battery_level 乘 100（沒回報 -1）、定位不到寫最近的
    點與距離並記 UNLOCATED、3 m 內多一筆推估的佔用（confirmed false，站點那一列不算它）、太遠不推估、回到點上記 LOCATED 清掉；快照多
    map_hold、distribute_run、clock_back；工作項的階段沒有 sent"""
    c = _Clock()
    with tempfile.TemporaryDirectory(prefix="rmf_sim_unit_") as root:
        cfg = {"map_dir": world_b(root),
               "robots": [{"id": "tb1", "station": "待命1", "battery": 64.0},                     # 停著不動：電量不會掉
                          {"id": "tb2", "station": "待命1", "battery": 57.0, "x": 24.5, "y": 5.5},     # 19 號點（待命1）往北 1 m
                          {"id": "tb3", "station": "待命1", "x": 24.5, "y": 0.5},                     # 往南 4 m：每一點都超過 3 m
                          {"id": "tb5", "station": "暫停1"}],                                          # tb4 不模擬：從沒收過狀態
               "packages": [{"task_id": "WP_S", "assign_amr": "tb5", "stops": [{"station": "收料"}]}]}
        sim = c.mod.Sim(cfg)
        assert sim.rm.view()["clock_back"] is None
        stages = set()
        for _ in range(60):
            c.run(sim, 0.5)
            stages |= {r["item_stage"] for r in sim.rm.view()["robots"]}
        assert stages <= {"", "waiting", "authorizing", "confirmed"} and "confirmed" in stages, stages
        view = sim.rm.view()
        assert list(view) == ["available", "age_sec", "run_id", "stamp", "robots", "stations", "occupancies", "areas", "items", "wait_requests",
                              "map_hold", "distribute_run", "events", "clock_back"], list(view)
        assert view["map_hold"] == "" and len(view["distribute_run"]) == 8 and view["clock_back"] is None, view["distribute_run"]
        assert all(list(r) == ROW_KEYS for r in view["robots"]), [list(r) for r in view["robots"] if list(r) != ROW_KEYS][:1]
        rows = {r["robot_id"]: r for r in view["robots"]}
        assert rows["tb1"]["battery_pct"] == 64.0 and rows["tb1"]["unlocated"] is False and rows["tb1"]["nearest"] == "", rows["tb1"]
        assert rows["tb4"]["seen"] is False and rows["tb4"]["battery_pct"] == -1.0, rows["tb4"]
        tb2 = rows["tb2"]
        assert tb2["battery_pct"] == round(57.0 / 100, 4) * 100 and tb2["state"] == "standby", tb2
        assert tb2["unlocated"] is True and tb2["nearest"] == "19" and tb2["nearest_m"] == 1.0 and tb2["unlocated_since"] > 0, tb2
        assert rows["tb3"]["unlocated"] is True and rows["tb3"]["nearest_m"] == 4.0, rows["tb3"]
        occ = {o["robot_id"]: o for o in view["occupancies"]}
        assert occ["tb2"] == {"robot_id": "tb2", "kind": "node", "resource_id": "19", "edge_ids": [], "basis": "estimated", "confirmed": False,
                              "since": occ["tb2"]["since"]}, occ["tb2"]
        assert "tb3" not in occ, "最近的點超過 3 m 不推估"
        st = {x["station_id"]: x for x in view["stations"]}
        assert "tb2" not in st["19"]["occupants"], st["19"]
        hit = _rm_codes(sim, "UNLOCATED", robot_id="tb2")
        assert hit and "nearest=19" in hit[0]["detail"] and "distance_m=1" in hit[0]["detail"], hit
        sim.robots["tb2"].y = 4.5
        c.run(sim, 1)
        view = sim.rm.view()
        tb2 = next(r for r in view["robots"] if r["robot_id"] == "tb2")
        assert tb2["unlocated"] is False and tb2["nearest"] == "" and tb2["unlocated_since"] == 0.0, tb2
        assert [o["basis"] for o in view["occupancies"] if o["robot_id"] == "tb2"] == ["near_node"], view["occupancies"]
        back = _rm_codes(sim, "LOCATED", robot_id="tb2")
        assert back and back[0]["resource_id"] == "19" and "reason=located" in back[0]["detail"], back


# ================================================================ 世界 B：端點、驗證、五台機器人的交握
B_ROBOTS = [{"id": "tb1", "station": "暫停1", "behavior": "normal", "speed": 6.0}, {"id": "tb2", "station": "待命1", "behavior": "busy"},
            {"id": "tb3", "station": "待命2", "behavior": "silent"}, {"id": "tb4", "station": "充電1", "behavior": "lost_fin", "speed": 6.0},
            {"id": "tb5", "station": "充電2", "behavior": "reject"}]
B_PARAMS = {"timer_period_sec": 0.25, "threshold_auth_timeout_sec": 3, "threshold_ovp_sec": 4, "threshold_recovery_sec": 3,
            "station_bind_sec": 3, "hold_stations": ["出貨2"]}


def t_sim_http_shapes():
    """模擬：web_console 的端點照真的——名冊的順序、站點不含間格節點、拓譜圖（節點、路段、區域、底圖、種類的欄位）、map_info、底圖、
    工作包的查詢、405／404／501、調參的讀與寫（不能改的 400、型別錯 422）、送工作包的 422（不是清單、缺欄位、型別、JSON 壞掉、沒有內容）、
    型別的轉換與回傳的 details、task_id 空的收下但 orchestrtor 不理、刪除"""
    with Sim(world_b, {"robots": B_ROBOTS[:1], "params": B_PARAMS}) as sim:
        assert sim.get("/api/robots")[1] == {"robots": ["tb1", "tb2", "tb3", "tb4", "tb5"]}
        stations = sim.get("/api/stations")[1]["stations"]
        assert "2" not in [s["id"] for s in stations] and {"id": "3", "label": "3"} in stations and {"id": "7", "label": "收料"} in stations, stations
        topo = sim.get("/api/topology")[1]
        assert set(topo) == {"nodes", "edges", "zones", "image", "types"}, list(topo)
        n2, n7 = (next(n for n in topo["nodes"] if n["id"] == i) for i in (2, 7))
        assert set(n2) == {"id", "name", "x", "y", "object_type", "intermediate", "staging", "dock", "fields"}, n2
        assert n2["intermediate"] is True and n2["fields"][0] == {"key": "id", "label": "編號", "value": 2}, n2
        assert isinstance(n7["staging"], list) and isinstance(n7["dock"], list), n7
        assert set(topo["edges"][0]) == {"id", "start_id", "end_id", "points", "intermediate", "fields"}, topo["edges"][0]
        assert len(topo["zones"]) == 3 and set(topo["zones"][0]) == {"id", "name", "type", "points", "fields"}, topo["zones"][:1]
        assert {z["type"] for z in topo["zones"]} == {"traffic_zone", "keepout"}
        assert set(topo["image"]) == {"resolution", "origin", "url"} and topo["image"]["url"].startswith("/api/map/image?v="), topo["image"]
        assert topo["types"][0] == ["WORKSTATION", "業務站點"] and len(topo["types"]) == 7, topo["types"]
        assert sim.get("/api/map_info")[1] == {"map_id": "demo-plant-a", "name": "評測工廠", "version": "3", "map_filename": "DemoPlant_A.geojson"}
        st, body, hdr = sim.get("/api/map/image")
        assert st == 200 and body[:4] == b"\x89PNG" and hdr.get("Cache-Control") == "no-cache", (st, hdr)
        assert sim.get("/api/work_packages/WP_X")[1] == {"work_package_id": "WP_X", "document": None, "events": []}
        sched = sim.get("/api/schedule")[1]                # 094b06383 的排程總覽：替身沒有交通層，四個來源都沒收到
        assert list(sched) == ["now", "supervisor_state", "sources", "same_batch", "base_ms", "decisions", "robots", "clock_now"], sched
        assert sched["robots"] == [] and [s["name"] for s in sched["sources"]] == ["prediction", "schedule", "monitor", "status"], sched
        assert all(s["stamp_ms"] is None and s["received_at"] is None for s in sched["sources"]), sched["sources"]
        assert sim.req("POST", "/api/work_packages", {"x": 1})[0] == 501
        st, body, hdr = sim.req("GET", "/api/send_tasks")
        assert st == 405 and body == {"detail": "Method Not Allowed"} and hdr.get("Allow") == "POST", (st, body, hdr)
        assert sim.req("PUT", "/api/robots")[0] == 405 and sim.get("/api/nope")[:2] == (404, {"detail": "Not Found"})
        body = sim.get("/api/tuning")[1]
        params = {p["path"]: p["value"] for s in body["sections"] for g in s["groups"] for p in g["params"]}
        assert params["resource_allocator.threshold_auth_timeout_sec"] == 3 and "orchestrtor.timer_period_sec" in params, params
        assert sim.req("PUT", "/api/tuning", {"values": {"resource_allocator.nope": 1}})[0] == 400
        st, body, _ = sim.req("PUT", "/api/tuning", {"values": {"resource_allocator.evict_after_sec": "x"}})
        assert st == 422 and body["detail"][0]["type"] == "float_type", body
        st, body, _ = sim.req("POST", "/api/send_tasks", {"task_id": "x"})
        assert st == 422 and body["detail"][0]["type"] == "list_type" and body["detail"][0]["loc"] == ["body"], body
        st, body, _ = sim.req("POST", "/api/send_tasks", [{"stops": []}, {"task_id": 5, "weight": "abc", "loop": "maybe", "stops": [{"station": 3}]}])
        types = [(d["type"], d["loc"]) for d in body["detail"]]
        for want in (("missing", ["body", 0, "task_id"]), ("string_type", ["body", 1, "task_id"]), ("int_parsing", ["body", 1, "weight"]),
                     ("bool_parsing", ["body", 1, "loop"]), ("string_type", ["body", 1, "stops", 0, "station"])):
            assert st == 422 and want in types, (want, types)
        assert sim.req("POST", "/api/send_tasks", raw=b"[{bad json")[1]["detail"][0]["type"] == "json_invalid"
        assert sim.req("POST", "/api/send_tasks", raw=b"")[1]["detail"][0]["loc"] == ["body"]
        body = sim.send({"task_id": "", "stops": [{"station": "收料"}], "extra": 1})
        assert body["count"] == 1 and json.loads(body["details"][0])["task_id"] == "", body
        wait(lambda: sim.log("package_ignored"), 5, "task_id 空的：orchestrtor 不理")
        body = sim.send({"task_id": "WP_D", "weight": "7", "loop": "yes", "loop_count": 2.0, "stops": [{"station": "待命2", "description": None}]})
        assert json.loads(body["details"][0]) == {"task_id": "WP_D", "task_type": "regular", "level": "normal", "weight": 7, "assign_amr": "tb1",
                                                  "loop": True, "loop_count": 2, "stops": [{"station": "待命2", "description": ""}]}, body
        sim.req("DELETE", "/api/work_packages/WP_D")
        wait(lambda: sim.log("package_cancelled", package_id="WP_D", source="web_console"), 5, "刪除 WP_D")
        sim.send(pkg("WP_D", "tb1", "收料"))
        wait(lambda: "WP_D#2" in sim.state()["packages"], 5, "刪除後同一個 id 可以再送")


def t_sim_five_robots():
    """模擬：五台各一種行為同時跑——正常的（配對就 duty、yes 之後 no、兩站兩次 confirm）、忙碌的（自報 running，distribute 不授權、
    等太久進 OverPending）、沒回應的（授權逾時、OverPending 裡還占著車、刪除後放開）、完成訊號遺失的（別台補發不算、補發後完成）、
    一律回 no 的（授權逾時）；沒占著任務的 yes 丟掉、RM 不核准的站先綁車再放開、重複的工作包不收、manual_trigger 的驗證、ws 一幀的欄位"""
    with Sim(world_b, {"robots": B_ROBOTS, "params": B_PARAMS}) as sim:
        f = sim.frame()
        assert list(f) == ["step_counter", "state", "events", "buffer_tasks", "raw_tasks", "overpending_tasks", "processing_tasks", "robots",
                           "params", "orchestrtor", "platform_events"], list(f)
        assert list(f["robots"]["tb1"]) == ["state", "real_state", "last_known_state", "last_task_id", "status", "delay", "x", "y", "theta",
                                            "current_edge", "target_id", "reserved_for"], f["robots"]["tb1"]
        wait(lambda: sim.frame()["robots"]["tb2"]["real_state"] == "running", 5, "忙碌的自報 running")
        sim.send(pkg("WP_A", "tb1", "收料", "組裝1"), pkg("WP_B", "tb2", "出貨1"), pkg("WP_C", "tb3", "出貨1"), pkg("WP_E", "tb5", "待命1"),
                 pkg("WP_L", "tb4", "組裝2"))
        seen, done = [], threading.Event()

        def watch():
            while not done.is_set():
                r = sim.frame()["robots"]["tb1"]
                seen.append((r["state"], r["last_task_id"], r["real_state"]))
                time.sleep(0.15)
        th = threading.Thread(target=watch)
        th.start()
        try:
            wait(lambda: sim.package("WP_A").get("status") == "COMPLETED", 40, "WP_A 完成")
        finally:
            done.set()
            th.join()
        items = [it["item_id"] for it in sim.package("WP_A")["items"]]
        assert any(s == "duty" and lt in items and rs == "standby" for s, lt, rs in seen), f"配對就 duty（還沒出發）：{seen[:20]}"
        assert len(sim.log("confirm", robot="tb1")) == 2 and len(sim.log("task_exec_fin", robot="tb1", result="done")) == 2
        assert [e["value"] for e in sim.log("handshake", robot="tb1", source="robot")][:2] == ["yes", "no"], sim.log("handshake", robot="tb1")
        r1 = wait(lambda: (lambda r: r if r["real_state"] == "standby" and r["target_id"] == "9" else None)(sim.frame()["robots"]["tb1"]), 5,
                  "快照裡 tb1 停在組裝1（registry 每秒轉一次機器人的狀態，位置會晚一點）")
        assert r1["state"] == "standby" and r1["last_task_id"] == "None", r1
        assert all(p.isdigit() for p in r1["current_edge"].split("->")), r1
        pa = next(p for p in sim.frame()["orchestrtor"]["packages"] if p["package_id"] == "WP_A")
        assert list(pa) == ["package_id", "status", "loop", "loop_count", "iteration", "station_index", "station_count", "stations",
                            "current_item", "items_done", "items_total", "updated_at", "platform", "task"], list(pa)
        assert list(pa["current_item"]) == ["item_id", "station", "status", "robot_id", "waiting_for_robot", "assign_amr"], pa["current_item"]
        # 忙碌的：不授權，等太久進 OverPending
        wait(lambda: sim.log("assign_blocked", robot="tb2", reason="busy"), 10, "tb2 忙碌中")
        wait(lambda: [e for e in sim.log("overpending", reason="wait_timeout") if any(t.startswith("WP_B::") for t in e["tasks"])], 15,
             "WP_B 等太久進 OverPending")
        ovb = wait(lambda: next((x for x in sim.frame()["overpending_tasks"] if x["id"].startswith("WP_B::")), None), 10,
                   "ws 那一幀帶著 WP_B 的 OverPending")
        assert list(ovb) == ["id", "wait", "reason", "robot", "held", "cooldown_sec"], ovb     # 094b06383 多後四個
        assert ovb["reason"] == "wait_timeout" and ovb["robot"] == "tb2" and ovb["held"] is False and ovb["cooldown_sec"] == 3.0, ovb
        assert not sim.log("allocator_status", robot="tb2"), "忙碌的不授權"
        # 沒回應的：授權逾時 → OverPending，車還占著；刪除後放開
        wait(lambda: sim.log("authorize_timeout", robot="tb3"), 15, "tb3 授權逾時")
        ov = wait(lambda: [t for t in sim.state()["distribute"]["overpending"] if t.startswith("WP_C::")], 15, "WP_C 進 OverPending")
        assert [e for e in sim.log("overpending", reason="auth_timeout") if ov[0] in e["tasks"]]
        ovc = wait(lambda: next((x for x in sim.frame()["overpending_tasks"] if x["id"] == ov[0]), None), 10, "ws 那一幀帶著 WP_C 的 OverPending")
        assert ovc["reason"] == "auth_timeout" and ovc["robot"] == "tb3", ovc
        r3 = sim.frame()["robots"]["tb3"]
        assert r3["state"] == "duty" and r3["last_task_id"] == ov[0], r3
        sim.req("DELETE", "/api/overpending_tasks/" + ov[0])
        wait(lambda: sim.log("overpending_cancelled", task_id=ov[0], source="web_console") and sim.log("robot_released", robot="tb3",
                                                                                                         reason="cancelled"), 5, "刪除、放開 tb3")
        st, body, _ = sim.req("DELETE", "/api/overpending_tasks/WP_NOPE")
        assert st == 200 and body == {"status": "success", "task_id": "WP_NOPE"}, body
        wait(lambda: sim.log("overpending_cancel_miss", task_id="WP_NOPE"), 5, "刪不到也記下來")
        # 完成訊號遺失：別台補發不算，配到的那台補發才完成
        wait(lambda: sim.log("fin_suppressed", robot="tb4"), 30, "tb4 到站、完成訊號遺失")
        it = sim.package("WP_L")["items"][-1]["item_id"]
        r4 = sim.frame()["robots"]["tb4"]
        assert r4["state"] == "duty" and r4["real_state"] == "standby", r4
        sim.req("POST", "/batch_task_exec_fin", [{"robot_name": "tb1", "task_id": it}], port=sim.trig)
        wait(lambda: sim.log("task_fin_ignored", robot="tb1", expected="tb4"), 5, "別台的完成訊號不算")
        st, body, _ = sim.req("POST", "/batch_task_exec_fin", [{"robot_name": "tb4", "task_id": it}], port=sim.trig)
        assert body["details"] == [{"topic": "/tb4/task_exec_fin", "payload": {"task_id": it}}], body
        wait(lambda: sim.package("WP_L")["status"] == "COMPLETED", 5, "補發後 WP_L 完成")
        assert sim.log("robot_released", robot="tb4", reason="finished")
        # 一律回 no：授權逾時
        wait(lambda: sim.log("handshake", robot="tb5", value="no", source="robot"), 10, "tb5 回 no")
        wait(lambda: sim.log("authorize_timeout", robot="tb5"), 15, "tb5 授權逾時")
        # 沒占著任務的 yes 丟掉
        sim.req("POST", "/batch_handshake", [{"robot_name": "tb1"}], port=sim.trig)
        wait(lambda: sim.log("handshake_ignored", robot="tb1"), 5, "閒著的 tb1 的 yes 丟掉")
        # RM 不核准的站：先綁車，station_bind_sec 後放開，任務留在 raw
        sim.send({"task_id": "WP_F", "assign_amr": "", "stops": [{"station": "出貨2"}]})
        wait(lambda: sim.log("station_wait"), 15, "等站點")
        fid = sim.package("WP_F")["items"][-1]["item_id"]
        wait(lambda: sim.log("robot_released", reason="station_wait", task_id=fid), 10, "綁太久放開車")
        assert any(t["id"] == fid for t in sim.frame()["raw_tasks"]), "放開之後在 raw_tasks"
        sim.send(pkg("WP_A", "tb1", "收料"))
        wait(lambda: sim.log("package_duplicate", package_id="WP_A"), 5, "重複的工作包不收")
        # manual_trigger 的驗證
        st, body, _ = sim.req("POST", "/batch_handshake", [{"is_authored": "yes"}], port=sim.trig)
        assert st == 422 and body["detail"][0]["loc"] == ["body", 0, "robot_name"], body
        st, body, _ = sim.req("POST", "/batch_handshake", [{"robot_name": ""}], port=sim.trig)
        assert st == 500 and body["detail"].startswith("手訊發送失敗: "), body
        assert sim.req("POST", "/batch_task_exec_fin", [{"robot_name": "tb1", "task_id": ""}], port=sim.trig)[0] == 200
        assert sim.req("DELETE", "/batch_handshake", port=sim.trig)[0] == 405 and sim.get("/handshake_panel", port=sim.trig)[0] == 200
        s = sim.state()
        assert s["packages"]["WP_A"]["stations"] == ["收料", "組裝1"] and s["packages"]["WP_A"]["assign_amr"] == "tb1", s["packages"]["WP_A"]
        body = sim.get("/api/received")[1]
        assert "WP_A" in [r["task_id"] for r in body["received"]], body
        assert sim.proc.poll() is None
    assert "Traceback" not in sim.stderr, sim.stderr[-2000:]


def t_sim_resources_http():
    """模擬：GET /api/resources 的形狀照真的（鍵的順序、每台每站的欄位、站只列不是間格節點的點、交通管制區）；目標站有車停著時工作項排隊
    （STATION_QUEUED 寫擋著的車、distribute 等站點），那台車離開之後核准（STATION_GRANTED）、到站（STATION_ARRIVED）；忙碌的自報 running、
    在動、沒有佔用；指令端點不模擬"""
    robots = [{"id": "tb1", "station": "暫停1", "speed": 6.0}, {"id": "tb2", "station": "待命1", "behavior": "busy"},
              {"id": "tb3", "station": "待命2", "behavior": "silent"}, {"id": "tb4", "station": "充電1", "behavior": "offline"},
              {"id": "tb5", "station": "組裝2", "speed": 6.0}]
    with Sim(world_b, {"robots": robots, "params": {"timer_period_sec": 0.25}}) as sim:
        view = wait(lambda: (lambda v: v if v["available"] else None)(sim.get("/api/resources")[1]), 5, "資源監控算過一次")
        assert list(view) == ["available", "age_sec", "run_id", "stamp", "robots", "stations", "occupancies", "areas", "items",
                              "wait_requests", "map_hold", "distribute_run", "events", "clock_back"], list(view)
        assert list(view["robots"][0]) == ROW_KEYS, view["robots"][0]
        assert list(view["stations"][0]) == ["station_id", "name", "object_type", "can_wait", "capacity", "occupants", "users", "granted",
                                             "queue"] and view["stations"][0]["station_id"] == "1", view["stations"][0]
        assert {a["name"] for a in view["areas"]} == {"組裝線", "充電區"} and view["areas"][0]["kind"] == "traffic_zone", view["areas"]
        rows = {r["robot_id"]: r for r in view["robots"]}
        assert rows["tb4"]["seen"] is False and rows["tb4"]["activity"] == "", rows["tb4"]
        wait(lambda: {r["robot_id"]: r for r in sim.get("/api/resources")[1]["robots"]}["tb2"]["state"] == "running", 5, "忙碌的自報 running")
        assert sim.req("POST", "/api/resources/command", {"action": "ack_blocked"})[0] == 501
        sim.send(pkg("WP_Q", "tb1", "組裝2"))
        queued = wait(lambda: [e for e in sim.get("/api/resources")[1]["events"] if e["code"] == "STATION_QUEUED"], 10, "排隊")
        assert queued[0]["resource_id"] == "10" and queued[0]["robots"] == ["tb5"] and "position=1" in queued[0]["detail"], queued
        st10 = wait(lambda: (lambda x: x if x["queue"] else None)(next(x for x in sim.get("/api/resources")[1]["stations"]
                                                                      if x["station_id"] == "10")), 5, "快照裡組裝2 有一筆在排隊")
        assert st10["occupants"] == ["tb5"] and st10["users"] == ["tb1"] and not st10["granted"], st10
        tb1 = next(r for r in sim.get("/api/resources")[1]["robots"] if r["robot_id"] == "tb1")
        assert tb1["item_stage"] == "waiting" and tb1["target_station"] == "10" and tb1["item_id"] == st10["queue"][0], tb1
        wait(lambda: sim.log("station_wait"), 10, "distribute 等站點")
        sim.send(pkg("WP_V", "tb5", "收料"))
        wait(lambda: [e for e in sim.get("/api/resources")[1]["events"] if e["code"] == "STATION_GRANTED" and e["robot_id"] == "tb1"], 20,
             "tb5 離開之後核准給 tb1")
        wait(lambda: sim.package("WP_Q").get("status") == "COMPLETED", 30, "WP_Q 完成")
        codes = [e["code"] for e in sim.get("/api/resources")[1]["events"]]
        assert "STATION_LEFT" in codes and "STATION_ARRIVED" in codes, codes
        rows = {r["robot_id"]: r for r in sim.get("/api/resources")[1]["robots"]}
        assert rows["tb2"]["activity"] == "moving" and rows["tb2"]["stall_reason"] == "", rows["tb2"]
        assert "tb2" not in {o["robot_id"] for o in sim.get("/api/resources")[1]["occupancies"]}, "running 沒停滯的不佔"
        assert sim.state()["resources"]["available"] is True
    assert "Traceback" not in sim.stderr, sim.stderr[-2000:]


# 094b06383 的 web_console 每一個 GET（web_console/*_routes.py 與 app.py 的裝飾器；/api 的 router 加 /api）
REAL_GETS = {"/", "/console_platform.js", "/api/auto_dispatch", "/api/dispatch/work_packages", "/api/map/image", "/api/topology", "/api/roster",
             "/api/platform_inbox", "/api/platform_settings", "/api/me", "/api/resources", "/api/schedule", "/api/stations", "/api/map_info",
             "/api/robots", "/api/work_packages/{package_id}", "/api/tuning", "/api/interruptions", "/api/quarantined_packages",
             "/api/quarantined_packages/{package_id}", "/api/robots/overview", "/api/robots/platform", "/api/startup",
             "/api/map_service/folders", "/api/map_service/folders/{folder}/robots", "/api/map_service/library",
             "/api/map_service/maps/{map_id}/diff", "/api/map_service/maps/{map_id}/versions", "/api/map_service/maps/{map_id}/versions/{version}",
             "/api/map_service/maps/{map_id}/versions/{version}/bundle", "/api/map_service/maps/{map_id}/versions/{version}/files/{role}",
             "/api/map_service/site", "/api/map_service/site/precheck"}


def t_sim_openapi():
    """模擬：/openapi.json（FastAPI 預設公開的 API 說明）照真的——列的 GET 都是 094b06383 也有的、模擬有做的 GET 都列了（評測自己用的
    /api/sim_state、/api/received 不列）、網頁與圖檔寫成非 JSON、寫的方法都真的接得到"""
    with Sim(world_b, {"robots": B_ROBOTS[:1], "params": B_PARAMS}) as sim:
        st, api, _ = sim.get("/openapi.json")
        assert st == 200 and api["openapi"].startswith("3.") and api["paths"], (st, api)
        gets = {p for p, ops in api["paths"].items() if "get" in ops}
        assert gets <= REAL_GETS, gets - REAL_GETS
        assert not {"/api/sim_state", "/api/received", "/openapi.json"} & set(api["paths"]), set(api["paths"])
        routes = _load("rmf_sim_openapi", SIM_PATH).WebConsole.ROUTES
        mine = {pat.pattern.replace("([^/]+)", "{x}") for pat, methods in routes if "GET" in methods}
        listed = {re.sub(r"\{[^}]+\}", "{x}", p) for p in gets}
        assert mine - {"/api/sim_state", "/api/received", "/openapi.json"} == listed, (mine, listed)
        content = {p: list(ops["get"]["responses"]["200"]["content"]) for p, ops in api["paths"].items() if "get" in ops}
        assert content["/"] == ["text/html"] and content["/api/map/image"] == ["image/png"] and content["/api/resources"] == ["application/json"], content
        for path, ops in api["paths"].items():
            for method in ops:
                code = sim.req(method.upper(), path.replace("{package_id}", "WP_X").replace("{task_id}", "x"), {} if method != "get" else None)[0]
                assert code not in (404, 405), (method, path, code)
    assert "Traceback" not in sim.stderr, sim.stderr[-2000:]


# ================================================================ 世界 A：序號形式的 id、離線、預先放的工作包、單行道、刪除延遲、ws 的 ping
A_CFG = {"robots": [{"id": "ab1", "station": "甲站1", "behavior": "lost_yes_once", "speed": 5}, {"id": "cd-2", "station": "1", "behavior": "offline"},
                    {"id": "ef.3", "station": "待命甲", "behavior": "lost_fin_once", "speed": 5}],
         "packages": [{"task_id": "WP_P1", "assign_amr": "ab1", "stops": [{"station": "乙站1"}, {"station": "甲站2"}],
                       "_preset_items": {"station_index": 1, "robot": "ef.3", "confirmed_by_distribute": True}},
                      {"task_id": "WP_P2", "assign_amr": "ab1", "stops": [{"station": "充電甲"}], "_preset_items": {"in_distribute": False}}],
         "params": {"timer_period_sec": 0.25, "threshold_auth_timeout_sec": 3, "threshold_ovp_sec": 30, "cancel_latency_sec": 2}}


def t_sim_small_world():
    """模擬：小場域——名冊（序號形式的 id；數字開頭、重複的不收）、沒有底圖、map_info 沒有版本、站點不含間格節點；從沒上線的與名冊裡沒模擬的
    顯示離線；預先放的工作包；topic 名稱換字元（ef.3 → ef_3）；第一次授權沒回應之後照常；第一次完成訊號遺失；沒有路時直線走；
    刪除晚到；指定給離線的機器人；ws 不回 pong 會被斷（1011）、有回就一直收"""
    with Sim(world_a, A_CFG, extra=["--ws-ping-interval", "1", "--ws-ping-timeout", "1"]) as sim:
        assert sim.get("/api/robots")[1] == {"robots": A_ROSTER}
        topo = sim.get("/api/topology")[1]
        assert topo["image"] is None and len(topo["zones"]) == 2, (topo["image"], topo["zones"])
        stations = [s["id"] for s in sim.get("/api/stations")[1]["stations"]]
        assert "3" not in stations and len(stations) == 7, stations
        assert sim.get("/api/map_info")[1] == {"map_id": "small-a", "name": "小場域", "version": "", "map_filename": "SmallA.geojson"}
        st, body, _ = sim.get("/api/map/image")
        assert st == 404 and body["detail"].startswith("找不到場景地圖影像"), (st, body)
        f = wait(lambda: (lambda x: x if x["robots"]["ef.3"]["status"] == "ONLINE" else None)(sim.frame()), 5, "ef.3 上線")
        assert f["robots"]["cd-2"] == {"state": "standby", "real_state": "OFFLINE", "last_known_state": None, "last_task_id": "None",
                                       "status": "OFFLINE", "delay": None, "x": None, "y": None, "theta": None, "current_edge": None,
                                       "target_id": None, "reserved_for": ""}, f["robots"]["cd-2"]
        assert f["robots"]["gh4"]["status"] == "OFFLINE", "名冊裡有、沒模擬的：離線"
        p1 = sim.package("WP_P1")
        assert p1["station_index"] == 1 and f["robots"]["ef.3"]["state"] == "duty" and f["robots"]["ef.3"]["last_task_id"] == p1["items"][0]["item_id"]
        assert sim.log("package_received", package_id="WP_P1", source="preset")
        assert not sim.log("task_received", task_id=sim.package("WP_P2")["items"][0]["item_id"]), "in_distribute false：沒送到 distribute"
        st, body, _ = sim.req("POST", "/batch_task_exec_fin", [{"robot_name": "ef.3", "task_id": p1["items"][0]["item_id"]}], port=sim.trig)
        assert body["details"][0]["topic"] == "/ef_3/task_exec_fin", body
        wait(lambda: sim.package("WP_P1")["status"] == "COMPLETED", 5, "補發後 WP_P1 完成")
        sim.send(pkg("WP_Y", "ab1", "乙站1"))
        wait(lambda: sim.package("WP_Y").get("status") == "COMPLETED", 30, "WP_Y 完成")
        assert sim.log("yes_suppressed", robot="ab1"), "第一次授權沒回應"
        sim.send(pkg("WP_O", "ef.3", "甲站3", "甲站2"))
        wait(lambda: sim.log("fin_suppressed", robot="ef.3"), 30, "ef.3 第一次完成訊號遺失")
        arrived = sim.log("robot_arrived", robot="ef.3")
        assert arrived and arrived[0]["node"] == "5", arrived
        sim.req("POST", "/batch_task_exec_fin", [{"robot_name": "ef.3", "task_id": sim.package("WP_O")["items"][0]["item_id"]}], port=sim.trig)
        wait(lambda: sim.package("WP_O").get("status") == "COMPLETED", 30, "WP_O 第二站照常完成")
        assert sim.log("handshake", robot="ef.3", source="robot"), "ef.3 的回覆在 /ef_3/handshake_states"
        sim.send(pkg("WP_LAT", "cd-2", "乙站1"))
        time.sleep(1.0)
        t0 = time.time()
        sim.req("DELETE", "/api/work_packages/WP_LAT")
        time.sleep(0.8)
        assert not sim.log("package_cancelled", package_id="WP_LAT"), "刪除晚 2 秒才生效"
        wait(lambda: sim.log("package_cancelled", package_id="WP_LAT"), 5, "刪除生效")
        assert time.time() - t0 >= 1.9
        assert sim.log("assign_blocked", robot="cd-2", reason="offline")
        frames = sim.ws_frames(n=10, pong=False, timeout=10)
        assert ("close", 1011) in frames, [x if isinstance(x, tuple) else "幀" for x in frames]
        frames = sim.ws_frames(n=8, timeout=10)
        assert len(frames) == 8 and all(isinstance(x, dict) for x in frames), [type(x).__name__ for x in frames]
        assert sim.proc.poll() is None
    assert "Traceback" not in sim.stderr, sim.stderr[-2000:]


# ================================================================ 一致性：site_map 與模擬系統讀同一份地圖套件、沒有舊的語意名稱
def t_sim_site_map_agrees():
    """模擬：site_map 讀同一份地圖套件（評測的世界），站（名稱與 id）與交通管制區（名稱與裡面的點）跟模擬系統的 /api/topology 一樣"""
    sys.path.insert(0, SCRIPTS)
    sm = _load("site_map_for_sim_test", os.path.join(SCRIPTS, "site_map_cmd.py"))
    with Sim(world_b, {"robots": [{"id": "tb1"}]}) as sim:
        topo = sim.get("/api/topology")[1]
        m = sm.load(os.path.join(sim.root, "world", "maps", "DemoPlant", "DemoPlant_A.geojson"))
        f = sm.facts(m)
    named = {n["name"]: n["id"] for n in topo["nodes"] if n["name"] and not n["intermediate"]}
    assert {m["points"][i]["props"]["name"]: i for i in f["stations"] if m["points"][i]["props"].get("name")} == named, (f["stations"], named)
    zones = {z["name"]: next(x["value"] for x in z["fields"] if x["key"] == "node_list") for z in topo["zones"] if z["type"] == "traffic_zone"}
    assert {z["name"]: z["nodes"] for z in f["zones"]} == zones, (f["zones"], zones)
    assert not f["issues"], f"評測的世界跟它自己的標記要一致：{f['issues']}"


SEMANTIC = re.compile(r"semantic_map|has_semantic|語義地圖|(?<!沒有)語意名稱|[\"']label[\"']\s*:\s*[\"'][^\"']*-\d")


def t_no_semantic_names():
    """模擬：技能（腳本、說明、領域）、提示、模擬系統與維運的情境沒有舊的語意名稱的寫法（semantic_map、has_semantic、語義地圖、「組裝線區-1」
    那種 label）——現在的調度系統（914d6ad3）的拓譜圖沒有語意名稱"""
    roots = [os.path.join(PROJECT, d) for d in ("skills_system", "prompts")] + [SIM_PATH] + [
        os.path.join(DATASET, f) for f in ("sim_world.py", "scenarios.py", "scenarios_holdout.py", "scenarios_inv.py", "reference.py", "fs_world.py")]
    hits = []
    for root in roots:
        files = [root] if os.path.isfile(root) else [os.path.join(dp, fn) for dp, _, fns in os.walk(root) for fn in fns
                                                      if fn.endswith((".py", ".md", ".json", ".yaml")) and "__pycache__" not in dp]
        for path in files:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for no, line in enumerate(fh, 1):
                    if SEMANTIC.search(line):
                        hits.append(f"{os.path.relpath(path, PROJECT)}:{no}: {line.strip()[:100]}")
    assert not hits, "\n".join(hits[:20])


OLD_NAMES = re.compile(r"(?<![A-Za-z0-9_])(a\d|home)(?![A-Za-z0-9_])|組裝線區|authorize_timeout_sec|resource_allocator(?!\.)|tb\d_task_agent")


def t_scenarios_on_world():
    """模擬：維運情境用到的調度系統都在評測的世界裡——每個情境的模擬設定（機器人、站、工作包、參數、行為）模擬系統收得下，檢查裡的站
    （工作包的站、要包含的站）、批次檔裡的站都是世界的站；情境的文字、檢查與設定沒有舊世界的名稱（a3、home 站、組裝線區、舊的參數與節點名）"""
    sys.path.insert(0, DATASET)
    m = _load("rmf_sim_scenarios", SIM_PATH)
    mods = [_load(f"ops_{n}", os.path.join(DATASET, f"{n}.py")) for n in ("scenarios", "scenarios_holdout", "scenarios_inv")]
    with tempfile.TemporaryDirectory(prefix="rmf_sim_scen_") as root:
        world = world_b(root)
        stations = {n["name"] for n in m.World(world).nodes.values() if n["name"]}
        used, bad = 0, []
        # 停用的（paused）也核對：之後要拿回來用，世界改了它也要跟著對
        for sc in [x for mod in mods for x in getattr(mod, "SCENARIOS", getattr(mod, "HOLDOUT", getattr(mod, "INVESTIGATE", None)))
                   + getattr(mod, "PAUSED", [])]:
            cfg = (sc.get("world") or {}).get("sim")
            if cfg is not None:
                used += 1
                try:
                    m.Sim(dict(cfg, map_dir=world))
                except ValueError as e:
                    bad.append(f"{sc['id']}：模擬系統不收這份設定：{e}")
            for chk in sc["checks"]:
                if chk[0] == "sim_new_pkg":
                    for st in chk[1].get("stops", []) + chk[1].get("stops_include", []):
                        if st not in stations:
                            bad.append(f"{sc['id']}：檢查裡的站 {st} 不在世界裡")
            for rel, text in (sc.get("fs_extra") or {}).items():
                if rel.endswith(".csv") and "stations" in text.splitlines()[0]:
                    for row in text.splitlines()[1:]:
                        bad += [f"{sc['id']}：{rel} 的站 {st} 不在世界裡" for st in row.split(",")[-1].split(";") if st not in stations]
            if cfg is not None or sc["domain"] in ("handshake", "ros2", "complex"):
                text = json.dumps({k: sc[k] for k in ("turns", "checks", "world", "fs_extra")}, ensure_ascii=False)
                bad += [f"{sc['id']}：舊世界的名稱 {hit.group(0)}" for hit in OLD_NAMES.finditer(text)]
    assert used >= 40, f"用到模擬調度系統的情境只有 {used} 個"
    assert not bad, "\n".join(bad[:20])
