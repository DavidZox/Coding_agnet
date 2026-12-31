"""通用的唯讀 API 查詢（api_query）的自我測試。

api_query 本身不寫任何一套系統的知識：服務的說明檔（skills_system/<領域>/<服務>.service.json）寫查法，系統自己公開的 API 說明（OpenAPI）寫有哪些
端點。這裡測兩種服務：
- 調度系統（rmf.json）：測試伺服器是評測沙盒的 rmf_sim（evals/ops/dataset/sandbox/rmf_sim/rmf_sim.py --no-ros，照真的 fih_rmf_system
  914d6ad3 維護）：每個情境在 127.0.0.1 的空 port 上起一個新的，世界是評測的世界（evals/ops/dataset/sim_world.py 的地圖套件；另有節點都
  沒有名稱的小場域），機器人的行為各自不同（忙碌、離線）；工作包由模擬系統預先放（技能不改任何東西）。技能以環境變數 RMF_WEB_CONSOLE_URL
  指過去。另有幾個假的伺服器（接受連線但不回、一連上就斷、沒有 /api/resources 的舊版）測錯誤訊息。
- 跟調度系統無關的假服務（示範倉庫）：暫存目錄裡另寫一份說明檔（API_SKILLS_DIR 指過去）、一個假的 HTTP 伺服器，同一支程式照樣查——
  證明換一套系統只要換說明檔。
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
Q = "api_query_cmd.py"


def fleet(**behaviors):
    """五台的設定；behaviors 改某幾台的行為（fleet(tb3="busy")）。"""
    return [dict(r, behavior=behaviors.get(r["id"], "normal"), speed=SPEED) for r in ROBOTS]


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
    spec = importlib.util.spec_from_file_location("sim_world_for_api_test", WORLD)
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
        self.root = tempfile.mkdtemp(prefix="api_test_")
        self.world(os.path.join(self.root, "world"))
        self.cfg_path = os.path.join(self.root, "config.json")
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(dict(self.cfg, map_dir=os.path.join(self.root, "world")), f, ensure_ascii=False)
        self.web = free_port()
        self.url = f"http://127.0.0.1:{self.web}"
        self.proc = subprocess.Popen([sys.executable, SIM, "--no-ros", "--host", "127.0.0.1", "--web-port", str(self.web),
                                      "--trigger-port", str(free_port()), "--config", self.cfg_path,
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
        return dict({"RMF_WEB_CONSOLE_URL": self.url, "DOCKER_HOST": NO_DOCKER, "TARGET_CONTAINER": ""}, **extra)

    def q(self, *args, timeout=120):
        code, out = run_script(Q, *args, env=self.env(), timeout=timeout)
        assert code == 0, f"api_query {' '.join(args)} exit code {code}：{out[:800]}"
        return out

    def state(self):
        return http_json(self.url + "/api/sim_state")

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
    spec = importlib.util.spec_from_file_location(f"api_{name}", os.path.join(SCRIPTS, f"{name}.py"))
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
def json_server(routes):
    """假的 HTTP 伺服器：routes {路徑: (狀態碼, 內容)}；內容是 bytes 時照樣送（text/html），其他送 JSON；沒有的 404。"""
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            st, body = routes.get(self.path, (404, {"detail": "Not Found"}))
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(st)
            self.send_header("Content-Type", "text/html" if isinstance(body, bytes) else "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()


@contextlib.contextmanager
def raw_server(kind):
    """silent：接受連線、不回任何東西；close：一連上就關。"""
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


# ================================================================ 跟調度系統無關的假服務（示範倉庫）
DEMO_SPEC = {
    "title": "示範倉庫", "url": {"env": "DEMO_URL", "default": "http://127.0.0.1:9", "how": "測試用的假服務"}, "openapi": "/openapi.json",
    "notes": ["溫度不在這個服務"],
    "names": {"place": {"get": "/api/places", "rows": "places", "key": "pid", "name": "label"}},
    "views": {"items": {"label": "貨物", "desc": "每件貨物在哪、放多久、要搬到哪", "get": "/api/items", "stamp": "stamp", "rows": "items",
                        "key": {"path": "code"}, "join": {"move": {"from": "moves", "on": "code", "by": "code"}}, "sort": ["-since"],
                        "fields": [{"path": "kind", "codes": {"box": "箱子"}, "show_code": True}, {"path": "place", "label": "在", "name": "place"},
                                   {"path": "since", "label": "放了", "ago": True}, {"path": "tags", "label": "標籤", "or": "—"},
                                   {"path": "ok", "label": "檢查過"}, {"path": "move.to", "label": "要搬到", "name": "place"}],
                        "count": "kind", "match": ["code", "place"]}}}
DEMO_DATA = {
    "/api/items": (200, {"stamp": 1000.0, "items": [{"code": "A1", "kind": "box", "place": "p1", "since": 990.0, "tags": ["x", "y"], "ok": True},
                                                    {"code": "B2", "kind": "bag", "place": "p2", "since": 995.0, "tags": [], "ok": False}],
                         "moves": [{"code": "A1", "to": "p2"}]}),
    "/api/places": (200, {"places": [{"pid": "p1", "label": "Dock"}, {"pid": "p2", "label": ""}]}),
    "/api/hidden": (200, {"x": 1}),
    "/page": (200, b"<html></html>"),
    "/openapi.json": (200, {"openapi": "3.1.0", "paths": {
        "/api/items": {"get": {"summary": "Get Items", "description": "每件貨物\n第二行不列", "responses": {"200": {"content": {"application/json": {}}}}},
                       "post": {"summary": "Add Item"}},
        "/api/places": {"get": {"summary": "Get Places"}},
        "/page": {"get": {"summary": "Page", "responses": {"200": {"content": {"text/html": {}}}}}}}}),
}


@contextlib.contextmanager
def demo_services(**extra_specs):
    """暫存的技能書目錄（一個服務一個領域的資料夾）：示範倉庫的說明檔（加上 extra_specs）＋一個假的伺服器；回傳 (環境變數, 伺服器位址)。"""
    with json_server(DEMO_DATA) as url, tempfile.TemporaryDirectory() as d:
        for name, spec in dict({"demo": DEMO_SPEC}, **extra_specs).items():
            os.makedirs(os.path.join(d, name))
            with open(os.path.join(d, name, f"{name}.service.json"), "w", encoding="utf-8") as f:
                f.write(spec if isinstance(spec, str) else json.dumps(spec, ensure_ascii=False))
        yield {"API_SKILLS_DIR": d, "DEMO_URL": url, "PLAIN_URL": url, "DOCKER_HOST": NO_DOCKER}, url


def demo(env, *args):
    code, out = run_script(Q, *args, env=env, timeout=60)
    assert code == 0, out
    return out


# ================================================================ 參數（純函式）
def t_parse_args():
    """parse_args：服務、查法或路徑、對象；--watch 只給查法、--select／--where／--fields 只給路徑、對象不給路徑、--limit 的範圍；不連網路"""
    qc = load("api_query_cmd")
    with no_network():
        assert qc.parse_args([])[0]["service"] is None and qc.parse_args(["svc"])[0]["query"] is None
        p, err = qc.parse_args(["svc", "robots", "amr_07", "--watch", "20"])
        assert (p["query"], p["target"], p["watch"], err) == ("robots", "amr_07", 20, None), p
        p, _ = qc.parse_args(["svc", "/api/topology", "--select", "nodes", "--where", "object_type=WORKSTATION,name=p0", "--fields", "id,name",
                              "--limit", "5"])
        assert p["where"] == [("object_type", "WORKSTATION"), ("name", "p0")] and p["fields"] == ["id", "name"] and p["limit"] == 5, p
        for argv, word in ((["svc", "a", "b", "c"], "參數太多"), (["svc", "/api/x", "--watch", "5"], "只能用在查法"),
                           (["svc", "/api/x", "p0"], "不帶對象"), (["svc", "robots", "--select", "x"], "只能用在路徑"),
                           (["svc", "/api/x", "--limit", "999"], "1～200"), (["svc", "robots", "--watch", "0"], "1～300"),
                           (["svc", "/api/x", "--where", "nope"], "欄位=值"), (["--limit", "3"], "先寫服務"),
                           (["svc", "--watch", "3"], "要接在查法或路徑後面"), (["svc", "robots", "--at", "1,2"], "不認識的選項")):
            _, err = qc.parse_args(argv)
            assert err and err.startswith("[ERROR]") and word in err, (argv, err)


# ================================================================ 一筆一行（純函式，假的資料）
def t_rows_render():
    """欄位的寫法照說明檔：空的不寫或寫 or、true 只寫 label、false 不寫（codes 有寫除外）、代號換字（附原值）、相對時間、id 換名稱
    （附 id、a->b 兩邊都換、沒有名稱寫 id）、清單（查對照、編號、太長只列頭尾、拿掉另一個欄位的值）、if 條件、當成空的值"""
    qc, ac = load("api_query_cmd"), load("_api_common")
    ctx = qc.Ctx(ac.Service("demo", DEMO_SPEC), "http://127.0.0.1:9")
    ctx.tables["place"] = {"p1": "Dock", "p2": ""}
    lk = {"who": {"i1": "amr_07"}}
    row = {"k": "K1", "a": "", "b": True, "c": False, "code": "box", "t": 940.0, "p": "p1", "e": "p1->p2", "q": ["i1", "i2"],
           "l": list(range(10)), "r": ["amr_07", "amr_12"], "me": "amr_07", "s": "None", "st": "RUNNING"}

    def f(**field):
        return qc.render_field(field, row, ctx, lk, 1000.0)
    assert f(path="a", label="空") is None and f(path="a", label="空", **{"or": "—"}) == "空 —"
    assert f(path="b", label="BLOCKED") == "BLOCKED" and f(path="c", label="BLOCKED") is None
    assert f(path="c", codes={"false": "離線"}) == "離線" and f(path="b", codes={"true": "在線"}, label="狀態") == "狀態 在線"
    assert f(path="code", codes={"box": "箱子"}, show_code=True) == "箱子（box）" and f(path="code", codes={"bag": "袋"}) == "box"
    assert f(path="t", label="開始", ago=True) == "開始 60 秒前"
    assert f(path="p", name="place", with_id=True) == "Dock（id p1）" and f(path="e", name="place") == "Dock→id p2"
    assert f(path="q", each="who", numbered=True) == "1. amr_07（i1）、2. —（i2）"
    assert f(path="q", each="who", each_or="還沒配車") == "amr_07（i1）、還沒配車（i2）", "先寫對到的，原來的值（一長串編號）放括號"
    assert f(path="l", sep=" → ", max=8) == "0 → 1 → 2 → 3 → …（中間 3 個，共 10 個） → 7 → 8 → 9"
    assert f(path="r", minus="me", label="相關") == "相關 amr_12" and f(path="r", minus="r") == "amr_07、amr_12"
    assert f(path="code", label="x", **{"if": "a"}) is None and f(path="code", **{"if": "st=RUNNING"}) == "box" and f(path="code", **{"if": "st=DONE"}) is None
    assert f(path="s", label="手上", empty=["None"]) is None and f(path="s", label="手上") == "手上 None"
    view = {"key": {"path": "k"}, "fields": [{"path": "code"}, {"path": "a", "label": "空"}, {"path": "b", "label": "B"}]}
    assert qc.render_row(view, row, ctx, lk, 1000.0) == "- K1：box｜B"
    assert qc.render_row({"fields": [{"path": "code"}]}, row, ctx, lk, 1000.0) == "- box", "沒有 key 的（事件）"
    assert qc.state_fields({"fields": [{"path": "code", "title": "種類"}, {"path": "b", "label": "B"}, {"path": "t", "ago": True}]},
                           row, ctx, lk, 1000.0) == {"種類": "box", "B": "是"}, "--watch 不記相對時間；true 記成「是」"
    s = qc.Series()                    # --watch：第一次讀的時候還沒有任何一筆，之後才出現的也算「觀察開始後才出現」
    s.begin(0)
    s.put("z1", 5_000_000_000, {"裡面的車": "amr_07"})
    assert s.late("z1") == 5_000_000_000
    s.gone("z1", 7_000_000_000)
    assert s.points["z1"]["清單裡"] == [(5_000_000_000, "在"), (7_000_000_000, "（不在清單）")], s.points


def t_views_from_snapshot_data():
    """查法照說明檔讀一幀推送（假的快照，不連網路）：RUNNING 排在前、已完成的很多時寫另有幾筆沒列（--limit 調整）、工作項在 distribute 的
    哪一個佇列、手上是這一筆的車、路線的站名；帶工作項 id 只看它所屬的；說明檔寫的 ready 不成立時寫在那一段"""
    qc, ac = load("api_query_cmd"), load("_api_common")
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"), encoding="utf-8") as fh:
        spec = json.load(fh)
    ctx = qc.Ctx(ac.Service("rmf", spec), "http://127.0.0.1:9")
    ctx.tables.update({"node": {"7": "p7", "3": ""}, "area": {}})
    pk = [{"package_id": f"OLD{i:02d}", "status": "COMPLETED", "iteration": 1, "station_count": 1, "stations": ["3"], "updated_at": i}
          for i in range(40)]
    pk.append({"package_id": "NEW1", "status": "RUNNING", "station_index": 0, "station_count": 1, "stations": ["7"], "updated_at": 0,
               "current_item": {"item_id": "NEW1::0::0::x-1", "station": "7", "status": "DISPATCHED", "robot_id": None, "waiting_for_robot": True}})
    frame = {"step_counter": 5, "raw_tasks": [], "processing_tasks": [{"id": "NEW1::0::0::x-1", "robot": "amr_07", "station": "7"}],
             "robots": {"amr_07": {"status": "ONLINE", "state": "duty", "real_state": "running", "last_task_id": "NEW1::0::0::x-1"}},
             "orchestrtor": {"step_counter": 0, "packages": pk, "events": []}, "events": []}
    ctx.cache[("stream", "/api/ws")] = frame
    out = qc.run_view(ctx, "packages", None, None)
    assert first_line(out).startswith("[PASS] 調度系統") and "41 筆（COMPLETED 40、RUNNING 1）" in first_line(out), out
    lines = out.splitlines()
    assert lines[2].startswith("- NEW1：RUNNING｜已走完的站數 0｜共幾站 1｜這一站要去（車到了沒這裡沒有寫） p7｜工作項 NEW1::0::0::x-1"), lines[1:4]
    assert "在 distribute 的 processing（配到車了）｜配到 amr_07｜手上是這一筆的車 amr_07" in lines[2] and "⏳ 等待機器人" in lines[2], lines[2]
    assert lines[1] == "- ⚠️ orchestrtor 沒有回報過狀態（step_counter 0）：orchestrtor 可能沒在跑，或 web_console 剛啟動", lines[1]
    assert "- OLD39：COMPLETED｜共幾站 1" in out and "路線 id 3" in out and "- OLD00" not in out, "已完成的照時間新的在前"
    assert "…另有 11 筆沒列出（--limit 調整）" in out, out
    out = qc.run_view(ctx, "snapshot", "NEW1::0::0::x-1", None)
    assert "（只看 NEW1::0::0::x-1）" in first_line(out) and "工作包 1 筆、distribute 的佇列 1 筆、distribute 看到的機器人 1 筆" in first_line(out), out
    assert "- OLD" not in out, out



def t_health_view():
    """健康檢查的查法照說明檔讀 GET /api/health（形狀照調度系統 2026-12-30 在模擬錄到的：checks 是 {項目: [一筆]}，level 是好、注意、壞、不知道；
    不連網路）：開頭照結果數（多的在前）；壞的、注意的、不知道的、好的依序排；名字是那一項的名字；怎麼處理只有壞的與注意的寫；哪一層寫中文；
    帶對象只看名字有它的（例：一台車的五項）；讀法照說明檔的 note 附在最後"""
    qc, ac = load("api_query_cmd"), load("_api_common")
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"), encoding="utf-8") as fh:
        spec = json.load(fh)
    ctx = qc.Ctx(ac.Service("rmf", spec), "http://127.0.0.1:9")

    def item(cid, name, level, seen, threshold="", fix=""):
        return cid, [{"componentId": cid, "componentType": cid.split(".")[0], "status": "pass" if level == "unknown" else level, "level": level,
                      "observedValue": seen, "threshold": threshold, "output": name, "fix": fix, "time": "2026-12-30T23:43:40+08:00"}]
    checks = dict([item("host.disk", "磁碟剩餘", "pass", "剩 67.7%", "注意 < 15%、壞 < 5%", "清舊的備份"),
                   item("host.ntp", "主機校時", "warn", "沒同步", "", "在主機打開校時"),
                   item("deps.db", "資料庫", "fail", "連不上：OperationalError", "超過 1000 ms 算注意", "先看 docker ps"),
                   item("deps.mqtt", "MQTT broker", "unknown", "沒開 MQTT", "", "看 broker 的容器"),
                   item("robots.amr_07.online", "amr_07 連線", "pass", "在線", "", "看車與網路"),
                   item("robots.amr_07.factsheet", "amr_07 規格（尺寸、最高速度）", "warn", "沒收到（用預設）", "", "看機器人端有沒有送 factsheet")])
    ctx.cache[("get", "/api/health")] = {"status": "fail", "level": "fail", "time": "2026-12-30T23:43:40+08:00",
                                         "summary": {"pass": 2, "warn": 2, "fail": 1, "unknown": 1}, "layers": [], "checks": checks}
    out = qc.run_view(ctx, "health", None, None)
    lines = out.splitlines()
    assert first_line(out).startswith("[PASS] 調度系統") and "健康檢查：6 筆（好 2、注意 2、不知道 1、壞 1）" in first_line(out), first_line(out)
    assert [ln.split("：", 1)[0] for ln in lines[1:7]] == ["- 資料庫", "- 主機校時", "- amr_07 規格（尺寸、最高速度）", "- MQTT broker", "- 磁碟剩餘", "- amr_07 連線"], lines
    assert lines[1] == "- 資料庫：壞｜看到的 連不上：OperationalError｜門檻 超過 1000 ms 算注意｜怎麼處理 先看 docker ps｜哪一層 依賴的服務", lines[1]
    assert "怎麼處理 在主機打開校時" in lines[2] and "怎麼處理" not in lines[4] + lines[5] and "哪一層 這台主機" in lines[5], lines
    assert lines[-1].startswith("（讀法：") and "不知道是沒有資料或那個功能沒開，不算壞" in lines[-1], lines[-1]
    one = qc.run_view(ctx, "health", "amr_07", None)
    assert "（只看 amr_07）" in first_line(one) and [ln.split("：", 1)[0] for ln in one.splitlines() if ln.startswith("- ")] == [
        "- amr_07 規格（尺寸、最高速度）", "- amr_07 連線"], one


def t_package_names():
    """工作包的查法列人取的名字、用名字的開頭找得到（〈role〉第一段的評測世界一致：調度系統的快照每一包帶著 task——網頁的標題看它、
    fih_rmf_system 的 ORC-D09——說明檔以前沒列，查法看不到名字、也不能用名字找）；沒有名字的包（舊的網頁格式）那一行不寫名字（假的快照，不連網路）"""
    qc, ac = load("api_query_cmd"), load("_api_common")
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"), encoding="utf-8") as fh:
        spec = json.load(fh)
    ctx = qc.Ctx(ac.Service("rmf", spec), "http://127.0.0.1:9")
    ctx.tables.update({"node": {"7": "p7", "9": "p9"}, "area": {}})
    pk = [{"package_id": "a1b2-0001", "task": "P1 試跑：兩站", "status": "RUNNING", "station_index": 1, "station_count": 2, "stations": ["7", "9"],
           "updated_at": 2, "current_item": {"item_id": "a1b2-0001::0::1::x-2", "station": "9", "status": "DISPATCHED", "robot_id": "amr_07"}},
          {"package_id": "a1b2-0002", "task": "P12 試跑：三站", "status": "RUNNING", "station_index": 0, "station_count": 3,
           "stations": ["9", "7", "9"], "updated_at": 1},
          {"package_id": "a1b2-0003", "task": "", "status": "COMPLETED", "station_count": 1, "stations": ["7"], "updated_at": 0}]
    ctx.cache[("stream", "/api/ws")] = {"step_counter": 5, "raw_tasks": [], "processing_tasks": [], "robots": {},
                                        "orchestrtor": {"step_counter": 9, "packages": pk, "events": []}, "events": []}
    out = qc.run_view(ctx, "packages", None, None)
    assert "- a1b2-0001：名字 P1 試跑：兩站｜RUNNING｜已走完的站數 1｜共幾站 2｜這一站要去（車到了沒這裡沒有寫） p9" in out, out
    assert "- a1b2-0003：COMPLETED｜共幾站 1" in out and "名字 ｜" not in out, "沒有名字的包不寫名字"
    for target in ("P1", "P1 試跑：兩站"):
        out = qc.run_view(ctx, "packages", target, None)
        assert f"（只看 {target}）" in first_line(out) and "a1b2-0001" in out and "a1b2-0002" not in out and "a1b2-0003" not in out, (target, out)
    assert first_line(qc.run_view(ctx, "packages", "P", None)).startswith("[ERROR]"), "名字的開頭要是整個字（P 不算 P1 的開頭）"
    assert "a1b2-0002" in qc.run_view(ctx, "snapshot", "P12", None), "即時畫面也用名字找得到"


def t_rmf_hidden_fields():
    """資源監控的機器人與站點也列查證要用的欄位（第 28 步，框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉：資料地圖寫的欄位，查法要看得到）：
    暫停派遣與原因、失效判斷與原因、定位不到與最近的點（只在是的時候寫）、站的種類；平常的車那一行不變；電量與充電中（-1 是沒有回報）（假的快照，不連網路）"""
    qc, ac = load("api_query_cmd"), load("_api_common")
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"), encoding="utf-8") as fh:
        spec = json.load(fh)
    ctx = qc.Ctx(ac.Service("rmf", spec), "http://127.0.0.1:9")
    ctx.tables.update({"node": {"7": "p7", "8": "p8"}, "area": {}})
    ctx.cache[("get", "/api/resources")] = {
        "available": True, "age_sec": 0.3, "stamp": 1000.0, "occupancies": [], "areas": [], "items": [], "events": [],
        "robots": [{"robot_id": "amr_07", "seen": True, "state": "standby", "online": True, "activity": "working", "held": True,
                    "hold_reason": "遙控交接", "fault_state": "await_reset", "fault_reason": "safety_timeout", "unlocated": True, "nearest": "8"},
                   {"robot_id": "amr_08", "seen": True, "state": "standby", "online": True, "activity": "idle", "held": False,
                    "hold_reason": "", "fault_state": "", "fault_reason": "", "unlocated": False, "nearest": ""}],
        "stations": [{"station_id": "7", "name": "p7", "object_type": "CHARGING_STATION", "occupants": ["amr_07"], "users": [],
                      "granted": [], "queue": []}]}
    out = qc.run_view(ctx, "robots", None, None)
    assert ("- amr_07：在目標站作業（working）｜自報 standby｜在線｜暫停派遣中｜暫停的原因 遙控交接｜失效判斷 判失效、等現場復位｜"
            "失效的原因 safety_timeout｜定位不到｜最近的點 p8") in out.splitlines(), out
    assert "- amr_08：閒著（idle）｜自報 standby｜在線" in out.splitlines(), ("平常的車那一行不變", out)
    out = qc.run_view(ctx, "stations", None, None)
    assert "- p7（id 7）：種類 CHARGING_STATION｜停在這裡的車 amr_07｜要來的車 沒有｜持有使用權的車 沒有｜排隊的工作項 沒有" in out.splitlines(), out
    # 電量與充電中（新版調度系統的 battery_pct、is_charging；第八十一次電量改讀調度系統）：百分比照寫，-1 是沒有回報
    robots = ctx.cache[("get", "/api/resources")]["robots"]
    robots[0].update(is_charging=True, battery_pct=85.0)
    robots[1].update(is_charging=False, battery_pct=-1.0)
    out = qc.run_view(ctx, "robots", None, None).splitlines()
    assert "｜在線｜充電中｜電量（%） 85｜暫停派遣中｜" in next(x for x in out if x.startswith("- amr_07：")) \
        and "- amr_08：閒著（idle）｜自報 standby｜在線｜電量（%） 沒有回報" in out, out

# ================================================================ 服務與說明檔
def t_services_and_spec():
    """登記的服務：不帶參數列出（位址、環境變數、查法數）、說明檔有問題的列出來不載入；服務打錯附相近的；說明檔的檢查抓得到
    缺欄位、不存在的查法與名稱表、REST 與推送混在一組；調度系統的說明檔沒有問題"""
    ac = load("_api_common")
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"), encoding="utf-8") as fh:
        assert ac.spec_problems(json.load(fh)) == []
    bad = {"title": "x", "url": {"env": "X", "default": "http://h:1"}, "names": {"n": {"get": "/a"}},
           "views": {"a": {"get": "/a", "stream": "/s", "rows": "r", "key": {"path": "k"}},
                     "b": {"get": "/b", "rows": "r", "fields": [{"path": "x", "name": "zz", "each": "yy"}]},
                     "c": {"sections": ["a", "nope"]}, "d": {"stream": "/ws", "rows": "r", "key": {"path": "k"}}, "e": {"sections": ["b", "d"]}}}
    problems = "；".join(ac.spec_problems(bad))
    for word in ("url 少了 how", "名稱表 n 少了", "要寫 get", "少了 key", "沒有的名稱表 zz", "沒有的對照 yy", "不存在", "stream /ws 不在 streams",
                 "要都是 REST 或都是推送"):
        assert word in problems, (word, problems)
    with demo_services(broken="{not json", half={"title": "半套"}) as (env, _):
        out = demo(env)
        assert first_line(out).startswith("[PASS] 登記的服務 1 個") and "- demo：示範倉庫（位址 http://127.0.0.1:" in out and "環境變數 DEMO_URL" in out, out
        assert "broken：讀不到或不是 JSON" in out and "half：少了 url" in out, out
        assert_error(demo(env, "dem"), "沒有登記「dem」", "相近的：demo", "下一步")


def t_domain_lists_views():
    """調度領域的查法照說明檔列在 api_query 的表單上（標準框架第 3 步）：技能檔的查法從讀法檔的 views 挑、每一種附說明檔寫的 desc，
    查法只寫在說明檔一份，技能清單不再有〈做法〉（以前列在〈做法〉、也不再叫模型先查一次：只想看查法的那張表單寫不出很短的 args（s6～s8 每 3 次約
    40 張、失敗兩到三成；框架討論紀錄第 2 節〈工具表單寫不出很短的 args（定案）〉）——現在查法是從清單挑，不寫 args）；服務只登記一個時程式自己補；
    技能索引的 api_query 那一行也不叫模型先查"""
    sys.path.insert(0, PROJECT)
    from agent_core.execution import composite
    from agent_core.domain_session.domain_session import DomainSession
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"), encoding="utf-8") as fh:
        views = json.load(fh)["views"]
    d = composite.load_domain(os.path.join(PROJECT, "skills_system"), os.path.join(PROJECT, "skills_system", "tools"), "rmf_dispatch")
    assert not d["problems"] and d["practice"] == "", (d["problems"], d["practice"][:200])
    spec = d["skills"]["api_query"]
    P = {p["name"]: p for p in spec["parameters"]}
    assert P["view"]["options"] == list(views) and P["service"]["options"] == ["rmf"] and P["service"]["default"] == "rmf", (P["view"], P["service"])
    rows = DomainSession._param_rows(spec)
    missing = [v for v, x in views.items() if f"    - {v}：{' '.join(x['desc'].split())}" not in rows]
    assert not missing, f"表單沒有列的查法：{missing}"
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "SKILLS.md"), encoding="utf-8") as fh:
        domain = fh.read()
    assert "## 做法" not in domain and "第一次用先" not in domain
    with open(os.path.join(PROJECT, "skills_system", "SKILLS.md"), encoding="utf-8") as fh:
        line = next(ln for ln in fh if ln.startswith("- [api_query]"))
    assert "先看有哪些查法" not in line, line


def t_generic_service():
    """跟調度系統無關的服務（示範倉庫）用同一支程式：說明檔的查法（代號換字、id 換名稱、相對時間、另一份清單相關的那一筆、排序、
    計數）、帶對象（名稱也認得）、系統自己的 API 說明列出 GET 端點（網頁不列、POST 不列、說明只取第一行）、路徑的查詢只收說明裡的 GET；
    沒有 API 說明時照說明檔的 paths，都沒有就只能用查法"""
    plain = dict(DEMO_SPEC, title="沒有 API 說明的倉庫", url=dict(DEMO_SPEC["url"], env="PLAIN_URL"), paths=["/api/items"])
    plain.pop("openapi")
    bare = dict(plain, title="什麼都沒寫的倉庫")
    bare.pop("paths")
    with demo_services(plain=plain, bare=bare) as (env, _):
        out = demo(env, "demo")
        assert first_line(out).startswith("[PASS] 示範倉庫（http://127.0.0.1:") and "查法 1 個、REST 的 GET 端點 2 個" in first_line(out), out
        assert "- items：每件貨物在哪、放多久、要搬到哪（GET /api/items）" in out and "- /api/items：每件貨物" in out and "第二行" not in out, out
        assert "- /api/places：Get Places" in out and "/page" not in out and "- 溫度不在這個服務" in out, out
        out = demo(env, "demo", "items")
        assert first_line(out) == "[PASS] 示範倉庫｜貨物：2 筆（bag 1、箱子 1）", out
        assert out.splitlines()[1:] == ["- B2：bag｜在 id p2｜放了 5 秒前｜標籤 —",
                                        "- A1：箱子（box）｜在 Dock｜放了 10 秒前｜標籤 x、y｜檢查過｜要搬到 id p2"], out
        out = demo(env, "demo", "items", "Dock")
        assert "（只看 Dock）：1 筆" in first_line(out) and "- A1：" in out and "- B2" not in out, out
        assert_error(demo(env, "demo", "items", "Dok"), "沒有跟「Dok」相關的", "相近的：Dock", "下一步")
        assert_error(demo(env, "demo", "item"), "不是 示範倉庫 的查法", "相近的：items", "以 / 開頭")
        out = demo(env, "demo", "/api/items", "--select", "items", "--where", "ok=true", "--fields", "code,place")
        assert out.splitlines() == ["[PASS] GET /api/items（items）：1 筆（照 ok=true 篩過，原本 2 筆）；一筆一行", '{"code":"A1","place":"p1"}'], out
        for path in ("/api/hidden", "/page"):
            assert_error(demo(env, "demo", path), f"{path} 不在 示範倉庫 公開的 GET 端點", "只讀", "下一步")
        assert first_line(demo(env, "plain", "/api/items")).startswith("[PASS] GET /api/items：物件")
        assert_error(demo(env, "plain", "/api/places"), "不在 沒有 API 說明的倉庫 公開的 GET 端點")
        assert "- 說明檔沒有寫 openapi；說明檔寫的路徑：/api/items" in demo(env, "plain")
        assert_error(demo(env, "bare", "/api/items"), "沒有公開 API 說明", "只能用查法")


# ================================================================ 調度系統：資源監控（REST）
def t_rmf_resources():
    """調度系統的資源監控照說明檔一台一行、一站一行——派到別台停著的站：排隊（第幾位、配到的車）、擋著的車寫在事件、手上的工作項
    「等站點」；從沒收到狀態的寫明；忙碌的在動；帶機器人或站名只看相關的；找不到的回 [ERROR]（附相近的）；一次看全部（resources）"""
    with Sim(robots=fleet(tb5="busy", tb4="offline"), packages=[pkg("WP_Q", "tb1", "收料")]) as sim:
        sim.wait_for(lambda st: [e for e in st["resources"]["events"] if e["code"] == "STATION_QUEUED"], 15, "WP_Q 排在收料")
        sim.wait_for(lambda st: next(r for r in st["resources"]["robots"] if r["robot_id"] == "tb1")["item_stage"] == "waiting", 5, "tb1 等站點")
        item = sim.current_item("WP_Q")
        out = sim.q("rmf", "robots")
        assert first_line(out).startswith("[PASS] 調度系統（fih_rmf_system 的 web_console）｜機器人：5 筆（") and "秒前的資料" in first_line(out), out
        assert f"- tb1：在動或拿著工作項（moving）｜自報 standby｜在線｜手上 {item}｜工作項 等站點｜目標 收料｜位置 待命1｜依據 在點上｜到那裡 " in out, out
        assert "- tb4：從沒收到它的狀態" in out and "- tb2：閒著（idle）" in out and "- tb5：在動或拿著工作項（moving）｜自報 running" in out, out
        out = sim.q("rmf", "stations", "收料")
        assert "（只看 收料）：1 筆" in first_line(out) and f"- 收料（id 7）：種類 WORKSTATION｜停在這裡的車 tb2｜要來的車 tb1｜持有使用權的車 沒有｜排隊的工作項 1. tb1（{item}）" in out, out
        assert out.rstrip().endswith("別的車要等它用完離開）") and "（讀法：「持有使用權」是" in out, "清單用到的字，下面附意思"
        out = sim.q("rmf", "events", "tb1")
        assert "STATION_QUEUED｜收料｜車 tb1｜相關的車 tb2｜item=" in out and "position=1" in out, out
        out = sim.q("rmf", "resources", "收料")
        assert "（只看 收料）：機器人 2 筆、站點 1 筆" in first_line(out), out
        assert "## 機器人（2 筆" in out and "- tb1：" in out and "- tb2：" in out and "- tb3：" not in out, out
        # 系統的寫法的意思（說明檔每一段的 note）跟著那一段的結果印出來，寫成「（讀法：…）」（整理成重點時照原文保留，設計筆記 2.140）：
        # 「在動」也包含還沒出發的、反覆核准又收回是授權沒被接受；停的站、要去的站照這裡的位置與目標
        assert "（讀法：「在動或拿著工作項」也包含手上有工作項、還沒出發的" in out and "（讀法：同一個工作項一再 STATION_GRANTED 又 GRANT_DROPPED" in out, out
        assert "停在哪一站、要去哪一站照這裡的位置與目標" in out and "robot_state" not in out, out
        # 反覆核准又收回：根本沒回還是一直回 no，調度系統分不出（交握只在 ROS 2）——照實說，不叫它改去聽 ROS 2
        # （只以調度系統得到的為主：使用者第八十次；以前的「聽 handshake_states」見設計筆記 2.142、2.287）
        assert "根本沒回還是一直回 no，調度系統分不出（交握只在 ROS 2）" in out and "ROS2_topic_echo" not in out and "handshake_states" not in out, out
        out = sim.q("rmf", "robots", "tb9")
        assert_error(out, "沒有跟「tb9」相關的", "相近的", "下一步：確認 id 或名稱")
        assert "裡有。下一步" not in out, out


def t_rmf_unnamed_map():
    """節點都沒有名稱的場域：點寫成 id、工作包照 id 走完、路線寫 id"""
    with Sim(robots=[{"id": "tb1", "station": "1", "speed": SPEED}], packages=[pkg("WPU", "tb1", "3", "4")], world=unnamed_world) as sim:
        sim.wait_for(lambda st: st["packages"]["WPU"]["status"] == "COMPLETED", 20, "WPU 完成（機器人照 id 走）")
        out = sim.q("rmf", "packages", "WPU")
        assert "- WPU：COMPLETED｜共幾站 2" in out and "路線 id 3 → id 4" in out, out
        assert "位置 id 4" in sim.q("rmf", "robots", "tb1")


# ================================================================ 調度系統：即時畫面（推送）
def t_rmf_snapshot():
    """即時畫面照說明檔：工作包（RUNNING 在前）、distribute 的佇列、distribute 看到的機器人、事件；帶工作包只看相關的；工作項 id 也認得；
    找不到附相近的；忙碌的車手上不是指定給它的那一筆；工作包列出指定的車；名稱在別的查法裡時寫出那個查法（名稱的一部分不算）"""
    with Sim(robots=fleet(tb3="busy"), packages=[pkg("WP_A", "tb1", "組裝1"), pkg("WP_C3", "tb3", "出貨1")],
             threshold_auth_timeout_sec=2.0, threshold_recovery_sec=3.0) as sim:
        sim.wait_for(lambda st: st["packages"]["WP_A"]["status"] == "COMPLETED", 20, "WP_A 完成")
        out = sim.q("rmf", "snapshot")
        assert first_line(out).startswith("[PASS] 調度系統（fih_rmf_system 的 web_console）｜即時畫面：工作包 2 筆"), out
        for sec in ("## 工作包（2 筆：COMPLETED 1、RUNNING 1）", "## distribute 的佇列", "## distribute 看到的機器人（5 筆", "## 即時畫面的事件"):
            assert sec in out, (sec, out)
        assert out.index("- WP_C3：RUNNING") < out.index("- WP_A：COMPLETED"), "RUNNING 要在前"
        assert "（讀法：授權逾時（某台 未回應）：時限內這台沒有接受這一筆的授權" in out, "事件那一段後面要印授權逾時的意思：" + out
        # 工作包那一段的讀法：processing 卻沒有手上是這一筆的車＝配到的車在忙或離線，下一步看那台車（s5 有 3 次只看工作包就回報，設計筆記 2.142）
        assert "（讀法：工作項在 processing、卻沒有「手上是這一筆的車」：配到的車在忙別的或離線" in out, out
        assert "配到的車（還沒配到時看指定的車）在做什麼看 api_query rmf resources <車>" in out, out
        # 工作包列出指定的車（current_item.assign_amr；s6 工作項剛進 raw 時看不出要哪台車，設計筆記 2.146）
        assert "｜指定的車 tb3｜" in out, out
        out = sim.q("rmf", "packages", "WP_C")
        assert_error(out, "沒有跟「WP_C」相關的", "相近的", "WP_C3", "下一步")
        assert "裡有。下一步" not in out, f"名稱的一部分（WP_C 是 WP_C3 的一部分）不算在別的查法裡有：{out}"
        # 名稱不在這個查法裡時，程式到同一個服務的其他查法找，下一步寫那個查法（s6 把工作包當成機器人查，設計筆記 2.146）
        assert_error(sim.q("rmf", "resources", "WP_C3"), "沒有跟「WP_C3」相關的", "工作包", "裡有。下一步：api_query rmf packages WP_C3")
        item = sim.current_item("WP_C3")
        out = sim.q("rmf", "snapshot", item)
        assert "- WP_C3：RUNNING" in out and "- WP_A" not in out, out
        assert "手上是這一筆的車 tb3" not in out, f"忙碌的 tb3 手上不是指定給它的那一筆（配對被攔下）：{out}"


def t_rmf_watch_stream():
    """--watch（推送）：每一筆哪個欄位在什麼時候從什麼變成什麼、時間占比、結束時的樣子在前、期間新增的事件；帶工作包只看相關的；
    一直沒有的回 [ERROR]"""
    with Sim(packages=[pkg("WP_A", "tb1", "組裝1", "組裝3"), pkg("WP_B", "tb2", "充電2")]) as sim:
        out = sim.q("rmf", "snapshot", "WP_A", "--watch", "6")
        lines = out.splitlines()
        assert lines[0].startswith("[PASS] 調度系統（fih_rmf_system 的 web_console）｜即時畫面：觀察 6.") and "只看 WP_A" in lines[0], out
        assert lines[1].startswith("## 結束時") and "### 工作包（1 筆" in out and "WP_B" not in out, out
        assert "## 工作包的變化（1 筆有變化）" in out and "--- #1 WP_A：變化 " in out and "時間占比：" in out, out
        assert any(ln.startswith("  +") and "：" in ln and " → " in ln for ln in lines), "一個欄位一行：+秒 名稱：前 → 後"
        assert "## 期間新增的事件" in out, out
        assert_error(sim.q("rmf", "packages", "NOPE", "--watch", "2"), "一直沒有跟「NOPE」相關的", "下一步")


def t_rmf_watch_rest():
    """--watch（REST，照說明檔的 poll_sec 讀）：觀察開始之後才派的工作——機器人從閒著到在動、拿到工作項；站點觀察中途才出現；
    期間新增的事件只寫 +秒（不再寫幾秒前）"""
    with Sim() as sim:
        p = subprocess.Popen([sys.executable, os.path.join(SCRIPTS, Q), "rmf", "resources", "tb1", "--watch", "10"], cwd=PROJECT,
                             env=dict(os.environ, **sim.env()), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        time.sleep(1.5)
        http_json(sim.url + "/api/send_tasks", "POST", [pkg("WP_A", "tb1", "組裝1")])
        out = p.communicate(timeout=60)[0].strip()
        assert first_line(out).startswith("[PASS] 調度系統（fih_rmf_system 的 web_console）｜資源監控：觀察 10.") and "讀了" in first_line(out), out
        assert "## 機器人的變化（1 筆有變化）" in out and "在做什麼：閒著（idle） → 在動或拿著工作項（moving）" in out, out
        assert "手上：— → WP_A::" in out, out
        assert "- 組裝1（id 9）：" in out and "組裝1（id 9）：觀察開始後才出現" in out, out
        events = out[out.index("## 期間新增的事件"):].splitlines()[1:]
        assert events and all(ln.startswith("- +") and "秒前" not in ln for ln in events), events


def t_watch_answers_pings():
    """--watch 會回 pong：服務每 1 秒 ping、1 秒內沒 pong 就斷（同 uvicorn 20＋20 秒），觀察 6 秒不會中斷；不回 pong 的會被斷（對照）"""
    with Sim(ping=(1, 1)) as sim:
        out = sim.q("rmf", "fleet", "--watch", "6")
        assert "⚠️" not in first_line(out) and "ping" in first_line(out) and "都已回應" in first_line(out), out
        ac = load("_api_common")

        class NoPong(ac.WsStream):
            def _send(self, opcode, payload=b""):
                if opcode != 0xA:
                    super()._send(opcode, payload)
        svc = ac.Service("rmf", {"title": "web_console", "url": {"env": "X", "default": sim.url, "how": "x"}})
        with NoPong(svc, sim.url, "/api/ws") as ws:
            for _ in ws.frames(duration=8):
                pass
            assert ws.end == "close" and ws.close_code == 1011 and ws.elapsed < 6, (ws.end, ws.close_code, ws.elapsed)
            assert "1011" in ws.end_text()


def t_watch_early_end():
    """--watch 途中服務斷線：第一行寫只觀察到幾秒、原因，附中斷前的整理與下一步（同一個指令接著看）"""
    with Sim(packages=[pkg("WP_A", "tb1", "組裝1")]) as sim:
        p = subprocess.Popen([sys.executable, os.path.join(SCRIPTS, Q), "rmf", "packages", "--watch", "20"], cwd=PROJECT,
                             env=dict(os.environ, **sim.env()), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        time.sleep(3)
        sim.stop()
        out = p.communicate(timeout=60)[0].strip()
    head = first_line(out)
    assert head.startswith("[PASS] ⚠️ 只觀察到") and "就中斷（要求 20 秒" in head, out
    assert "api_query rmf packages --watch 20 接著看" in out.splitlines()[1] and "## 結束時" in out, out


# ================================================================ 調度系統：路徑的查詢（GET）
def t_rmf_paths():
    """路徑的查詢：清單一筆一行、--select 選到裡面、--where 篩（值照 JSON 的寫法也認得、篩不到列出有哪些值、每一筆都沒有的欄位回
    [ERROR]）、--fields；物件列欄位；選不到、篩物件回 [ERROR]；不在系統的 API 說明裡的（只有 POST 的、評測自己用的）不查；路徑的參數照樣"""
    with Sim() as sim:
        out = sim.q("rmf", "/api/topology", "--select", "nodes", "--where", "object_type=WORKSTATION", "--fields", "id,name")
        head, rows = first_line(out), out.splitlines()[1:]
        assert head.startswith("[PASS] GET /api/topology（nodes）：6 筆（照 object_type=WORKSTATION 篩過，原本 20 筆）"), head
        assert {"id": 9, "name": "組裝1"} in [json.loads(r) for r in rows], rows
        nodes = http_json(sim.url + "/api/topology")["nodes"]
        spaced = sum(1 for n in nodes if n.get("intermediate") is True)
        assert 0 < spaced < len(nodes), spaced
        assert first_line(sim.q("rmf", "/api/topology", "--select", "nodes", "--where", "intermediate=true")).startswith(
            f"[PASS] GET /api/topology（nodes）：{spaced} 筆")
        out = sim.q("rmf", "/api/topology", "--select", "nodes", "--where", "object_type=STATION")
        assert first_line(out).startswith("[PASS] GET /api/topology（nodes）：照 object_type=STATION 篩過沒有符合的（原本 20 筆）"), out
        assert "- object_type 的值有：" in out and "WORKSTATION" in out, out
        assert_error(sim.q("rmf", "/api/topology", "--select", "nodes", "--where", "kind=WORKSTATION"), "沒有欄位「kind」", "object_type", "--where")
        out = sim.q("rmf", "/api/tuning")
        assert first_line(out).startswith("[PASS] GET /api/tuning：物件，2 個欄位") and "- sections：清單 2 筆" in out, out
        assert '- name："評測工廠"' in sim.q("rmf", "/api/map_info")
        assert "- id：1" in sim.q("rmf", "/api/topology", "--select", "nodes.0")
        assert_error(sim.q("rmf", "/api/topology", "--select", "nope"), "沒有「nope」", "nodes", "--select")
        assert_error(sim.q("rmf", "/api/map_info", "--where", "name=x"), "只能篩清單")
        for path in ("/api/send_tasks", "/api/sim_state", "/"):
            assert_error(sim.q("rmf", path), f"{path} 不在 調度系統", "只讀", "下一步")
        assert '- work_package_id："WP_X"' in sim.q("rmf", "/api/work_packages/WP_X"), "路徑的參數照樣"
        out = sim.q("rmf", "/api/resources", "--select", "robots", "--where", "robot_id=tb1")
        assert first_line(out).startswith("[PASS] GET /api/resources（robots）：1 筆") and '"robot_id":"tb1"' in out, out


# ================================================================ 連線的錯誤
def t_connection_errors():
    """連線的錯誤都有原因與下一步（說明檔的位址與環境變數）：拒絕連線、接受連線但不握手（不會當掉）、一連上就斷、舊版沒有這個端點、位址不合法"""
    port = free_port()
    out = run_script(Q, "rmf", "robots", "--url", f"127.0.0.1:{port}")[1]
    assert_error(out, "連不上 調度系統", "--url", "RMF_WEB_CONSOLE_URL", "下一步")
    with raw_server("silent") as addr:
        t = time.time()
        code, out = run_script(Q, "rmf", "packages", "--url", addr, timeout=60)
        assert code == 0 and time.time() - t < 15, (code, time.time() - t, out)
        assert_error(out, "沒有完成 WebSocket 握手", "--url", "下一步")
    with raw_server("close") as addr:
        code, out = run_script(Q, "rmf", "robots", "--url", addr)
        assert code == 0, out
        assert_error(out, "中途關閉連線", "下一步")
    with json_server({"/api/robots": (200, {"robots": ["tb1"]})}) as url:
        assert_error(run_script(Q, "rmf", "robots", "--url", url)[1], "404", "下一步")
    assert_error(run_script(Q, "rmf", "--url", "http://:x")[1], "不合法", "http://主機:port")


def t_mock_server_launcher():
    """mock_server.py：啟動 rmf_sim（--no-ros，只綁 127.0.0.1），沒給地圖套件時用評測的世界；/api/stations 回節點 id 與名稱"""
    web = free_port()
    p = subprocess.Popen([sys.executable, os.path.join(SCRIPTS, "mock_server.py"), "--port", str(web), "--trigger-port", str(free_port())],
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
    """沙盒（ROS 2）：容器裡的 rmf_sim 的資源監控——派到別台停著的站的工作項排隊；工作包與路徑的查詢也讀得到"""
    sandbox = _sandbox()
    import scenarios
    sandbox.reset({"sim": scenarios.sim(packages=[scenarios.pkg("WP_Q", "tb1", "收料")]), "wait": 6})
    env = {"RMF_WEB_CONSOLE_URL": sandbox.urls()["web_console"]}
    code, out = run_script(Q, "rmf", "stations", "收料", env=env, timeout=120)
    # 站的欄名照讀法檔現在的說法（2026-12-23 改成「停在這裡的車」「排隊的工作項 1. <車>（<工作項>）」；這一題只在 --tools 跑，之前沒跟著改）
    assert first_line(out).startswith("[PASS] 調度系統") and "排隊的工作項 1. tb1（WP_Q::" in out and "停在這裡的車 tb2" in out, out
    code, out = run_script(Q, "rmf", "packages", "WP_Q", env=env, timeout=120)
    assert "- WP_Q：RUNNING" in out, out
    code, out = run_script(Q, "rmf", "/api/robots", env=env, timeout=120)
    assert first_line(out).startswith("[PASS] GET /api/robots：物件") and "- robots：清單 5 筆" in out, out
