"""換主機的檢查（agent_core/interface/hostcheck.py，待辦 #147）的離線自我測試：假的服務，不用模型，幾秒。

照框架討論紀錄〈先打通〉第 1 段的規則 2：
- 全部好：每一行都好（選用的沒有是 ➖，不算沒好）。
- 一次壞一樣：只有那一行說沒好、附怎麼修，其他行跟全部好的時候一樣（查不了的先不列：Ollama 連不到就不列模型）。
- 連不到的每一樣最多等 WAIT_SEC 秒（每一樣一起查，全部也差不多這麼久）。
- 除了紀錄的資料夾不在時建一個，什麼都不寫。
- 剛換的主機（套件都沒裝）照樣跑完：只說套件沒裝、怎麼裝（系統的 Python 先開 venv），用到套件的那幾樣先不列。
- 指令 python3 web_console.py --check：印同一份、有沒好的結束碼是 1（選用的不算）、不開網頁。

假的只換外面的系統，說的話照真的：Ollama（/api/tags 的欄位照真的）、網頁（本機的 HTTP 伺服器）、docker（PATH 上的假指令，錯誤照真的 docker 說的）、
資料庫（好的那一種用假的 psycopg2；壞的用真的 psycopg2 連沒有服務的位址、設定檔沒有那一段，錯誤就是真的那一種）、一直不回的（收了連線不回話）。

    python3 evals/host/selftest.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time
import traceback
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJECT)
from agent_core.interface import hostcheck  # noqa: E402
from agent_core.retrieval.eventdb import COLUMNS  # noqa: E402
from skills_system.scripts._api_common import service_files  # noqa: E402

MODELS = [("對話用的模型", "m-main"), ("查資料用的模型", "m-main"), ("整理用的模型", "m-sum"), ("看圖用的模型", "m-vis")]
HAVE = ("m-main", "m-sum:latest", "m-vis", "other:7b")      # 整理用的只下載成 m-sum:latest（ollama 照 m-sum 也找得到）
SERVICE = "hostcheck_demo"                                    # 假的連線名稱（連線設定檔裡的一段）
MISSING = "hostcheck-missing-demo"                            # 沒有這個套件
SPARE = "hostcheck-optional-demo"                             # 選用的、沒裝
DAEMON_DOWN = "Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?"   # 真的 docker 在服務沒開時說的
REAL_PG = importlib.util.find_spec("psycopg2") is not None   # 真的 psycopg2：壞的資料庫用它連，錯誤是真的那一種
DOCKER = "docker（選用"
OLLAMA = "跑模型的程式（Ollama）"
WEB, MAPS, DB = "示範網頁的位址（demo）", "示範的資料夾（demo）", "示範資料庫的連線名稱（demo）"
LOGS = "紀錄的資料夾"


def serve(routes):
    """本機的 HTTP 伺服器：routes {路徑: (狀態碼, 本體)}（可以中途換）；沒有的路徑 404。→ (伺服器, 網址)。"""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            code, body = routes.get(self.path.split("?")[0], (404, b"not found"))
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            """不印每一個請求。"""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def tags(names):
    """Ollama 的 /api/tags：欄位照真的（name、model、modified_at、size、digest、details）。"""
    details = {"parent_model": "", "format": "gguf", "family": "demo", "families": ["demo"], "parameter_size": "1B", "quantization_level": "Q4_K_M"}
    return json.dumps({"models": [{"name": n, "model": n, "modified_at": "2026-12-01T08:00:00.000000000+08:00", "size": 1_000_000, "digest": "0" * 64,
                                   "details": details} for n in names]}).encode()


class Silent:
    """收了連線、一直不回話（網頁、Ollama、資料庫都可以指到這裡）。"""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(16)
        self.port, self.held = self.sock.getsockname()[1], []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                self.held.append(self.sock.accept()[0])
            except OSError:
                return

    def close(self):
        for c in self.held:
            c.close()
        self.sock.close()


def closed_port():
    """沒有服務的 port（連線被拒）。"""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeConn:
    """假的資料庫連線：查 max(編號) 回 last；記下 set_session、查詢、有沒有關掉。"""

    def __init__(self, last, seen):
        self.last, self.seen, self.closed = last, seen, False

    def set_session(self, **kw):
        self.seen.append(("set_session", kw))

    def cursor(self):
        conn = self

        class Cur:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, sql, params=None):
                conn.seen.append(("execute", sql, params))

            def fetchall(self):
                return [(conn.last,)]
        return Cur()

    def close(self):
        self.closed = True


def fake_psycopg2(seen, conns, last):
    """假的 psycopg2（資料庫好的那一種）：connect(dsn, **連線參數) 記下來。帶 __spec__，importlib.util.find_spec 才找得到它（跟裝了一樣）。"""
    mod = types.ModuleType("psycopg2")
    mod.__spec__ = importlib.machinery.ModuleSpec("psycopg2", None)

    def connect(dsn, **kw):
        seen.append(("connect", dsn, kw))
        conns.append(FakeConn(last, seen))
        return conns[-1]
    mod.connect = connect
    return mod


@contextlib.contextmanager
def patched(env=None, modules=None, attrs=None):
    """暫時換環境變數、sys.modules（值是 None＝拿掉）與 hostcheck 的名稱；離開時換回來。"""
    env, modules, attrs = env or {}, modules or {}, attrs or {}
    saved = ({k: os.environ.get(k) for k in env}, {k: sys.modules.get(k) for k in modules}, {k: getattr(hostcheck, k) for k in attrs})

    def put(table, key, value):
        if value is None:
            table.pop(key, None)
        else:
            table[key] = value
    try:
        for k, v in env.items():
            put(os.environ, k, v)
        for k, v in modules.items():
            put(sys.modules, k, v)
        for k, v in attrs.items():
            setattr(hostcheck, k, v)
        yield
    finally:
        for k, v in saved[0].items():
            put(os.environ, k, v)
        for k, v in saved[1].items():
            put(sys.modules, k, v)
        for k, v in saved[2].items():
            setattr(hostcheck, k, v)


class World:
    """一台假的主機：專案的根（requirements.txt、一個領域的讀法檔）、假的 Ollama、網頁、docker、資料庫。run() 照全部好的設定查，參數是這一次換掉的。"""

    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="host_selftest_")
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.root, "skills_system", "demo"))
        shutil.copy2(os.path.join(PROJECT, hostcheck.REQUIREMENTS), self.root)
        self.maps = os.path.join(self.tmp, "maps")
        os.makedirs(self.maps)
        self.ollama_routes = {"/api/tags": (200, tags(HAVE))}
        self.ollama, self.ollama_url = serve(self.ollama_routes)
        self.web_routes = {"/": (200, b"ok")}
        self.web, self.web_url = serve(self.web_routes)
        self.spec = {"url": {"label": "示範網頁的位址", "env": "HOSTCHECK_DEMO_URL", "default": self.web_url + "/"},
                     "maps": {"label": "示範的資料夾", "env": "HOSTCHECK_DEMO_DIR", "default": self.maps},
                     "events_db": {"service": {"label": "示範資料庫的連線名稱", "env": "HOSTCHECK_DEMO_PG", "default": SERVICE},
                                   "view": "demo.events", "columns": {k: k for k in COLUMNS}, "window_h": 24}}
        self.write_spec(self.spec)
        self.bins = {kind: self._docker(kind, body) for kind, body in
                     (("good", "echo 27.0.1"), ("down", f"echo '{DAEMON_DOWN}' >&2\nexit 1"), ("hang", f"exec {shutil.which('sleep')} 30"), ("none", None))}
        self.seen, self.conns, self.last, self.took = [], [], 1234, 0.0

    def _docker(self, kind, body):
        """PATH 只放這個資料夾：裡面的 docker 照 body 回話（None：沒有 docker）。"""
        folder = os.path.join(self.tmp, f"bin_{kind}")
        os.makedirs(folder)
        if body is not None:
            path = os.path.join(folder, "docker")
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(path, 0o755)
        return folder

    def write_spec(self, spec):
        with open(os.path.join(self.root, "skills_system", "demo", "demo.service.json"), "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False)

    def pg_files(self, section):
        """真的 libpq 讀的連線設定檔（section 是它的內容）、空的密碼檔、系統的設定資料夾 → 環境變數。"""
        service = os.path.join(self.tmp, "pg_service.conf")
        with open(service, "w", encoding="utf-8") as f:
            f.write(section)
        open(os.path.join(self.tmp, "pgpass"), "w").close()
        os.chmod(os.path.join(self.tmp, "pgpass"), 0o600)          # 密碼檔別人讀得到，libpq 會警告
        return {"PGSERVICEFILE": service, "PGPASSFILE": os.path.join(self.tmp, "pgpass"), "PGSYSCONFDIR": self.tmp}

    def run(self, env=None, modules=None, attrs=None, models=MODELS):
        base_env = {"OLLAMA_HOST": self.ollama_url[len("http://"):], "PATH": self.bins["good"], "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
                    "HOSTCHECK_DEMO_URL": None, "HOSTCHECK_DEMO_DIR": None, "HOSTCHECK_DEMO_PG": None}
        mods = {"psycopg2": fake_psycopg2(self.seen, self.conns, self.last), **(modules or {})}
        with patched({**base_env, **(env or {})}, mods, {"OPTIONAL": ((SPARE, "測試用"),), **(attrs or {})}):
            start = time.monotonic()
            rows = hostcheck.run(self.root, models)
            self.took = time.monotonic() - start
        return rows


def find(rows, prefix):
    hit = [r for r in rows if r["name"].startswith(prefix)]
    assert len(hit) == 1, (prefix, [r["name"] for r in rows])
    return hit[0]


def only_bad(rows, good, prefix, *fix, gone=()):
    """只有 prefix 那一行沒好、怎麼修有 fix 的每一段；其他行跟全部好的時候一樣（gone 開頭的那幾行查不了、不列）。"""
    bad = [r for r in rows if r["ok"] is False]
    assert len(bad) == 1 and bad[0]["name"].startswith(prefix), ("只有這一行沒好", prefix, hostcheck.text(rows))
    assert all(f in bad[0]["fix"] for f in fix), ("怎麼修", fix, bad[0])
    rest = {r["name"]: r["ok"] for r in rows if r is not bad[0]}
    want = {r["name"]: r["ok"] for r in good if not r["name"].startswith(prefix) and not r["name"].startswith(tuple(gone))}
    assert rest == want, ("其他行跟全部好的時候一樣", rest, want)
    return bad[0]


def snapshot(top):
    """資料夾裡每一個檔案與資料夾 → {相對路徑: (大小, 修改時間)}（資料夾的大小記 -1）。"""
    out = {}
    for here, dirs, files in os.walk(top):
        for name in dirs + files:
            path = os.path.join(here, name)
            st = os.stat(path)
            out[os.path.relpath(path, top)] = (-1 if name in dirs else st.st_size, st.st_mtime_ns)
    return out


def t_all_good():
    w = World()
    rows = w.run()
    assert [r["name"] for r in rows] == ["Python", "套件 ollama", "套件 pillow", "套件 psycopg2-binary", f"套件 {SPARE}（選用：測試用）", OLLAMA,
                                         "對話用的模型、查資料用的模型", "整理用的模型", "看圖用的模型", WEB, MAPS, DB,
                                         "docker（選用：看容器、讀系統資料區的檔）", LOGS], hostcheck.text(rows)
    assert [r["ok"] for r in rows] == [True] * 4 + [None] + [True] * 9, hostcheck.text(rows)
    assert all(r["fix"] == "" for r in rows if r["ok"] is True) and "pip install" in find(rows, f"套件 {SPARE}")["fix"]
    assert "有 4 個模型" in find(rows, OLLAMA)["now"] and find(rows, "整理用的模型")["now"] == "m-sum", "只下載成 :latest 的也算有"
    assert find(rows, WEB)["now"] == f"{w.web_url}/ 連得到（HTTP 200）" and find(rows, MAPS)["now"] == w.maps
    assert find(rows, DB)["now"] == f"{SERVICE} 讀得到（往前 24 小時最後一筆的編號 1234）", find(rows, DB)
    assert find(rows, DOCKER)["now"] == "27.0.1" and find(rows, LOGS)["now"] == os.path.join(w.root, "logs") + "（原本沒有，建好了）"
    # 資料庫：照連線名稱連（不經過密碼）、帶等多久的上限、唯讀、查一次最後的編號、關掉
    assert [s for s in w.seen if s[0] == "connect"] == [("connect", f"service={SERVICE}", {"connect_timeout": hostcheck.WAIT_SEC,
                                                                                         "options": f"-c statement_timeout={hostcheck.WAIT_SEC * 1000}"})], w.seen
    sql = [s[1] for s in w.seen if s[0] == "execute"]
    assert ("set_session", {"readonly": True, "autocommit": True}) in w.seen and len(sql) == 1 and sql[0].startswith("SELECT max(") and '"demo"."events"' in sql[0], w.seen
    assert len(w.conns) == 1 and w.conns[0].closed
    assert hostcheck.summary(rows) == "這台主機：14 項，13 項好了、1 項選用的沒有" == hostcheck.text(rows).splitlines()[0]
    assert "➖ 套件 hostcheck-optional-demo（選用：測試用）：沒裝\n   怎麼修：" in hostcheck.text(rows) and "✅ Python：" in hostcheck.text(rows)
    w.last = 0
    again = w.run()
    assert find(again, LOGS)["now"] == os.path.join(w.root, "logs"), "紀錄的資料夾在了：不再說建好了"
    assert find(again, DB)["now"] == f"{SERVICE} 讀得到（往前 24 小時沒有紀錄）"


def t_one_broken():
    w = World()
    good = w.run()
    req = os.path.join(w.root, hostcheck.REQUIREMENTS)
    with open(req, encoding="utf-8") as f:
        text = f.read()
    with open(req, "w", encoding="utf-8") as f:
        f.write(text + f"\n# 說明的行不算\n{MISSING}>=1.0  # 後面是說明\n")
    bad = only_bad(w.run(), good, f"套件 {MISSING}", f"pip install {MISSING}", "裝好再查一次")
    assert bad["now"] == "沒裝"
    os.remove(req)
    rows = w.run()
    bad = [r for r in rows if r["ok"] is False]
    assert len(bad) == 1 and bad[0]["name"] == "套件清單 requirements.txt" and "git" in bad[0]["fix"], hostcheck.text(rows)
    with open(req, "w", encoding="utf-8") as f:
        f.write(text)
    # Ollama 連不到：只有那一行，模型那幾行查不了、不列
    bad = only_bad(w.run(env={"OLLAMA_HOST": f"127.0.0.1:{closed_port()}"}), good, OLLAMA, "ollama serve", "「Ollama 的位址」",
                   gone=("對話用的模型", "整理用的模型", "看圖用的模型"))
    assert "連不到" in bad["now"]
    w.ollama_routes["/api/tags"] = (200, tags([n for n in HAVE if n != "m-vis"]))
    only_bad(w.run(), good, "看圖用的模型", "ollama pull m-vis", "「模型」那一頁")
    w.ollama_routes["/api/tags"] = (200, tags(HAVE))
    bad = only_bad(w.run(env={"HOSTCHECK_DEMO_URL": f"http://127.0.0.1:{closed_port()}/"}), good, WEB, "「系統參數」的〈連線〉改「示範網頁的位址」")
    assert "連不到" in bad["now"] and "Connection refused" in bad["now"], bad
    bad = only_bad(w.run(env={"HOSTCHECK_DEMO_DIR": os.path.join(w.tmp, "nope")}), good, MAPS, "「示範的資料夾」")
    assert bad["now"].endswith(" 不在")
    broken = json.loads(json.dumps(w.spec))
    del broken["events_db"]["window_h"]
    w.write_spec(broken)
    bad = only_bad(w.run(), good, DB, "照讀法檔的說明改 demo.service.json")
    assert bad["now"] == "讀法檔寫錯：window_h 要是大於 0 的數字（往前看幾小時）", bad
    w.write_spec(w.spec)
    if REAL_PG:      # 真的 psycopg2：設定檔沒有這一段、連線被拒
        bad = only_bad(w.run(env=w.pg_files("[other]\nhost=127.0.0.1\n"), modules={"psycopg2": None}), good, DB, "~/.pg_service.conf", "「示範資料庫的連線名稱」")
        assert f'definition of service "{SERVICE}" not found' in bad["now"], bad
        bad = only_bad(w.run(env=w.pg_files(f"[{SERVICE}]\nhost=127.0.0.1\nport={closed_port()}\ndbname=demo\nuser=demo\n"), modules={"psycopg2": None}), good, DB, "~/.pgpass")
        assert "Connection refused" in bad["now"], bad
    else:
        print("   （這個 Python 沒有 psycopg2：真的資料庫連不到的那兩種略過）")
    bad = only_bad(w.run(attrs={"PY_MIN": (99, 0)}), good, "Python", "要 99.0 以上")
    if os.geteuid() != 0:       # root 不受權限擋，這一種略過
        other = World()
        os.chmod(other.root, 0o555)
        try:
            bad = [r for r in other.run() if r["ok"] is False]
        finally:
            os.chmod(other.root, 0o755)
        assert len(bad) == 1 and bad[0]["name"] == LOGS and "建不了" in bad[0]["now"] and "能寫" in bad[0]["fix"], bad
    # 不算壞的：網頁要登入（有回應就是開著）、docker 的服務沒開或沒有 docker（選用的）
    w.web_routes["/"] = (401, b"{}")
    row = find(w.run(), WEB)
    assert row["ok"] is True and row["now"].endswith("（HTTP 401）"), row
    w.web_routes["/"] = (200, b"ok")
    for kind, says in (("down", DAEMON_DOWN), ("none", "沒有 docker 指令")):
        rows = w.run(env={"PATH": w.bins[kind]})
        row = find(rows, DOCKER)
        assert row["ok"] is None and row["now"] == says and "docker 群組" in row["fix"] and not [r for r in rows if r["ok"] is False], (kind, row)


def t_wait():
    w, silent = World(), Silent()
    env = {"OLLAMA_HOST": f"127.0.0.1:{silent.port}", "HOSTCHECK_DEMO_URL": f"http://127.0.0.1:{silent.port}/", "PATH": w.bins["hang"]}
    mods = {}
    if REAL_PG:
        env.update(w.pg_files(f"[{SERVICE}]\nhost=127.0.0.1\nport={silent.port}\ndbname=demo\nuser=demo\n"))
        mods = {"psycopg2": None}
    try:
        rows = w.run(env=env, modules=mods, attrs={"WAIT_SEC": 1})
    finally:
        silent.close()
    assert w.took < 5, (f"每一樣一起查、每一樣最多等 1 秒：花了 {w.took:.1f} 秒", hostcheck.text(rows))
    assert find(rows, OLLAMA)["ok"] is False and find(rows, WEB)["ok"] is False, hostcheck.text(rows)
    assert find(rows, DOCKER)["ok"] is None and find(rows, DOCKER)["now"] == "1 秒沒有回應"
    if REAL_PG:
        assert find(rows, DB)["ok"] is False and "timeout" in find(rows, DB)["now"], find(rows, DB)


def t_writes_nothing():
    w = World()
    before = snapshot(w.tmp)
    w.run()
    after = snapshot(w.tmp)
    assert set(after) - set(before) == {os.path.join("proj", "logs")}, sorted(set(after) ^ set(before))
    same = lambda shot: {k: v for k, v in shot.items() if k not in ("proj", os.path.join("proj", "logs"))}     # noqa: E731  建了 logs，上一層的修改時間跟著變
    assert same(after) == same(before), "別的都沒動"
    w.run()
    assert snapshot(w.tmp) == after, "紀錄的資料夾在了：什麼都不寫"


def t_fresh_host():
    # 剛換的主機：用 -S 跑（不載入裝好的套件，跟還沒裝一樣）；指令照樣跑完，只說套件沒裝、怎麼裝，用到套件的那幾樣先不列；只建紀錄的資料夾
    w = World()
    copy = os.path.join(w.tmp, "copy")
    for item in ("agent_core", "skills_system", "prompts", "vision", "web_console.py", hostcheck.REQUIREMENTS):
        src, dst = os.path.join(PROJECT, item), os.path.join(copy, item)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__")) if os.path.isdir(src) else shutil.copy2(src, dst)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "PYTHON"))}
    env.update(PATH=w.bins["good"], OLLAMA_HOST=f"127.0.0.1:{closed_port()}", NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost", PYTHONDONTWRITEBYTECODE="1")
    shown, hidden = [], []
    for name, path in service_files(os.path.join(copy, "skills_system")).items():      # 每個領域的讀法檔：網頁指到假的、資料夾指到暫存的
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
        for key, value in (("url", w.web_url + "/"), ("maps", w.maps)):
            if (spec.get(key) or {}).get("env"):
                env[spec[key]["env"]] = value
                shown.append(f"✅ {spec[key].get('label') or spec[key]['env']}（{name}）")
        node = (spec.get("events_db") or {}).get("service") or {}
        if node.get("env"):
            hidden.append(f"{node.get('label') or node['env']}（{name}）")
    assert shown, "專案裡至少有一個讀法檔寫了網頁或資料夾"
    before = snapshot(copy)
    done = subprocess.run([sys.executable, "-S", "-B", "web_console.py", "--check"], cwd=copy, env=env, capture_output=True, text=True, timeout=60)
    out = done.stdout.splitlines()
    assert done.returncode == 1 and done.stderr == "", (done.returncode, done.stderr[-1500:])
    assert re.fullmatch(r"這台主機：\d+ 項，\d+ 項好了、3 項沒好(、\d+ 項選用的沒有)?", out[0]), out[:3]
    assert [ln.split("：")[0] for ln in out if ln.startswith("❌")] == ["❌ 套件 ollama", "❌ 套件 pillow", "❌ 套件 psycopg2-binary"], done.stdout
    assert all(any(ln.startswith(s + "：") for ln in out) for s in shown), (shown, done.stdout)
    assert not [ln for ln in out if OLLAMA in ln or "用的模型" in ln or any(h in ln for h in hidden)], ("用到套件的那幾樣先不列", done.stdout)
    fixes = [ln for ln in out if ln.startswith("   怎麼修：") and "pip install" in ln]
    managed = os.path.exists(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED"))     # -S 跑的時候 sys.prefix 跟 base_prefix 一樣（像系統的 Python）
    assert len(fixes) >= 3 and all(("先開一個 venv" in ln) == managed and "裝好再查一次" in ln for ln in fixes[:3]), (managed, fixes)
    after = snapshot(copy)
    assert set(after) - set(before) == {"logs"} and {k: v for k, v in after.items() if k != "logs"} == before, sorted(set(after) ^ set(before))      # 專案的根不在清單裡（只記底下的）


def t_main():
    # 指令的結束碼：有沒好的是 1，選用的沒有不算；印的就是 text()；查的是專案的根、照設定的模型
    got = []
    for rows, code in (([{"name": "a", "ok": True, "now": "1", "fix": ""}, {"name": "b", "ok": None, "now": "沒裝", "fix": "裝"}], 0),
                       ([{"name": "a", "ok": True, "now": "1", "fix": ""}, {"name": "c", "ok": False, "now": "連不到", "fix": "開"}], 1)):
        buf = io.StringIO()
        with patched(attrs={"run": lambda root, models, r=rows: got.append((root, models)) or r}), contextlib.redirect_stdout(buf):
            assert hostcheck.main() == code
        assert buf.getvalue() == hostcheck.text(rows) + "\n", buf.getvalue()
    assert got[0] == (hostcheck.PROJECT_ROOT, hostcheck.configured()), got[0]
    from vision.inference import DEFAULT_MODEL
    names = hostcheck.configured("x")
    assert [u for u, _ in names] == ["對話用的模型", "查資料用的模型", "判句型用的模型", "整理用的模型", "看圖用的模型"] and names[0] == ("對話用的模型", "x") and names[-1] == ("看圖用的模型", DEFAULT_MODEL)
    assert names[1][1] == (hostcheck.DOMAIN_MODEL or "x") and names[2][1] == (hostcheck.MOOD_MODEL or "x") and names[3][1] == (hostcheck.SUMMARY_MODEL or "x"), "沒設的跟對話用的同一個"


def main():
    tests = [("全部好：每一行都好（選用的沒有是 ➖），只下載成 :latest 的模型也算有，同一個模型只列一行；資料庫照連線名稱連、帶等多久的上限、唯讀、查一次就關；"
              "紀錄的資料夾沒有就建、說建好了；第一行的數量", t_all_good),
             ("一次壞一樣，只有那一行沒好、附怎麼修，其他行一樣：套件沒裝（說明的行不算）、套件清單不見、Ollama 連不到（模型先不列）、模型沒下載、網頁連不到、"
              "資料夾不在、讀法檔寫錯、資料庫設定檔沒有那一段與連線被拒（真的 psycopg2）、Python 太舊、紀錄的資料夾建不了；網頁要登入與 docker 沒開、沒有 docker 不算沒好", t_one_broken),
             ("連不到的每一樣最多等幾秒（收了連線不回話的網頁、Ollama、資料庫與不回的 docker 一起查）", t_wait),
             ("除了紀錄的資料夾不在時建一個，什麼都不寫", t_writes_nothing),
             ("剛換的主機（套件都沒裝）：指令照樣跑完、結束碼 1，只說套件沒裝與怎麼裝（系統的 Python 先開 venv），用到套件的那幾樣先不列，只建紀錄的資料夾", t_fresh_host),
             ("指令的結束碼（選用的沒有不算）、印的跟 text() 一樣、照專案的根與設定的模型查", t_main)]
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
