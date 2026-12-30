"""換主機的檢查（agent_core/interface/hostcheck.py，待辦 #147）的離線自我測試：假的服務，不用模型，幾秒。

照框架討論紀錄〈先打通〉第 1 段的規則 2：
- 全部好：每一行都好（選用的沒有是 ➖，不算沒好）。
- 一次壞一樣：只有那一行說沒好、附怎麼修，其他行跟全部好的時候一樣（查不了的先不列：Ollama 連不到就不列模型）。
- 連不到的每一樣最多等 WAIT_SEC 秒（每一樣一起查，全部也差不多這麼久）。
- 除了紀錄的資料夾不在時建一個，什麼都不寫。
- 剛換的主機（套件都沒裝）照樣跑完：只說套件沒裝、怎麼裝（系統的 Python 先開 venv），用到套件的那幾樣先不列。
- 指令 python3 web_console.py --check：印同一份、有沒好的結束碼是 1（選用的不算）、不開網頁。
- 事件資料庫的設定（dbsetup.py，python3 web_console.py --setup-db）：SCRAM 照 RFC 7677 的例子驗；先列出要做的、打「對」才做；查得出來的問題問密碼之前就停、
  什麼都不改；密碼不在指令列與送給 psql 的字、資料庫收到的雜湊跟密碼檔的是同一個；兩個檔只換同一段、同一行，權限 600。假的 docker 照真的 docker 與 psql 回話。
- 打包紀錄（agent_core/records/pack.py，python3 web_console.py --pack）：假的紀錄資料夾（名字都是假的；第一關的紀錄、工具結果、事件照真的寫法，誰送的那一行照
  walker 寫的）打包之後，原名與位址一個都不留、代號整包一樣；換完還找得到的檔不放進遮好的；印的與給外面讀的說明不寫原名。

假的只換外面的系統，說的話照真的：Ollama（/api/tags 的欄位照真的）、網頁（本機的 HTTP 伺服器）、docker（PATH 上的假指令，錯誤照真的 docker 說的）、
資料庫（好的那一種用假的 psycopg2；壞的用真的 psycopg2 連沒有服務的位址、設定檔沒有那一段，錯誤就是真的那一種）、一直不回的（收了連線不回話）。

    python3 evals/host/selftest.py
"""
import base64
import contextlib
import hashlib
import hmac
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
from agent_core.interface import dbsetup, hostcheck  # noqa: E402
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
        bad = only_bad(w.run(env=w.pg_files("[other]\nhost=127.0.0.1\n"), modules={"psycopg2": None}), good, DB, "python3 web_console.py --setup-db", "~/.pg_service.conf", "「示範資料庫的連線名稱」")
        assert f'definition of service "{SERVICE}" not found' in bad["now"], bad
        bad = only_bad(w.run(env=w.pg_files(f"[{SERVICE}]\nhost=127.0.0.1\nport={closed_port()}\ndbname=demo\nuser=demo\n"), modules={"psycopg2": None}), good, DB, "python3 web_console.py --setup-db", "~/.pgpass")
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


FAKE_DOCKER = r'''#!@PYTHON@
"""假的 docker（--setup-db 的自我測試）：照同一個資料夾的 world.json 回話，說的話照真的 docker 與容器裡的 psql（-At 只印值、遇錯結束碼 3）；
每一次的參數與 stdin 記進 calls.jsonl。"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "world.json"), encoding="utf-8") as f:
    w = json.load(f)
args = sys.argv[1:]
data = sys.stdin.read() if args[:2] == ["exec", "-i"] else ""
with open(os.path.join(HERE, "calls.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": args, "stdin": data}, ensure_ascii=False) + "\n")


def done(out="", err="", code=0):
    sys.stdout.write(out)
    sys.stderr.write(err)
    sys.exit(code)


if args[:1] == ["ps"]:
    done("".join(f"{n}\t{i}\n" for n, i in w["ps"]))
name = {"exec": args[2] if args[1:2] == ["-i"] else args[1], "port": args[1]}.get(args[0], args[-1])
c = w["containers"].get(name)
if c is None:
    done(err=f"Error response from daemon: No such container: {name}\n", code=1)
if args[0] == "exec" and args[2] == "printenv":
    value = c["env"].get(args[3])
    done("" if value is None else value + "\n", code=1 if value is None else 0)
if args[0] == "port":
    if not c.get("port"):
        done(err=f"Error: No public port '5432/tcp' published for {name}\n", code=1)
    done(f"0.0.0.0:{c['port']}\n[::]:{c['port']}\n")
if args[0] == "inspect":
    done(c["ip"] + " \n")
if args[:2] == ["exec", "-i"] and "psql" in args:
    if "FROM pg_roles" in data:
        rows = [f"group|{int(c['group'])}"] + ([f"role|{'t' if c['role'] == 'admin' else 'f'}"] if c.get("role") else [])
        done("\n".join(rows) + "\n")
    if c.get("fail"):
        done(err=f"psql:<stdin>:1: ERROR:  {c['fail']}\n", code=3)
    done()
done(err=f"unknown command: {args}\n", code=2)
'''
DEMO_READER = {"group": "demo_reader", "timeout_s": 7, "max_conn": 3, "how": "示範：群組是示範系統連上資料庫時自己建的"}


class SetupWorld:
    """--setup-db 的假主機：專案的根（一個領域的讀法檔，events_db 帶 reader）、PATH 上只有假的 docker（照 world.json 回話）、
    連線設定檔與密碼檔在暫存的地方（PGSERVICEFILE、PGPASSFILE），最後查的那一次用假的 psycopg2。container：這一次換掉的資料庫容器的設定。"""

    def __init__(self, reader=DEMO_READER, **container):
        self.tmp = tempfile.mkdtemp(prefix="setup_db_selftest_")
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.root, "skills_system", "demo"))
        events_db = {"service": {"label": "示範資料庫的連線名稱", "env": "HOSTCHECK_DEMO_PG", "default": SERVICE},
                     "view": "demo.events", "columns": {k: k for k in COLUMNS}, "window_h": 24}
        with open(os.path.join(self.root, "skills_system", "demo", "demo.service.json"), "w", encoding="utf-8") as f:
            json.dump({"events_db": {**events_db, **({"reader": reader} if reader else {})}}, f, ensure_ascii=False)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "docker"), "w", encoding="utf-8") as f:
            f.write(FAKE_DOCKER.replace("@PYTHON@", sys.executable))
        os.chmod(os.path.join(self.bin, "docker"), 0o755)
        pg = {"env": {"POSTGRES_USER": "demoadmin", "POSTGRES_DB": "demodb"}, "port": 15999, "ip": "172.30.0.9", "group": True, "role": None, **container}
        self.world = {"ps": [["demo-pg", "postgres:17"], ["demo-web", "nginx:1.27"]], "containers": {"demo-pg": pg}}
        self.save()
        self.service_file, self.pass_file = os.path.join(self.tmp, "pg_service.conf"), os.path.join(self.tmp, "pgpass")
        self.seen, self.conns = [], []

    def save(self):
        with open(os.path.join(self.bin, "world.json"), "w", encoding="utf-8") as f:
            json.dump(self.world, f)

    def calls(self):
        path = os.path.join(self.bin, "calls.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(ln) for ln in f]

    def ddl(self):
        """改資料庫的那幾次（psql 收到的 SQL，問群組與帳號的不算）。"""
        return [c["stdin"] for c in self.calls() if c["args"][:2] == ["exec", "-i"] and "FROM pg_roles" not in c["stdin"]]

    def files(self):
        """兩個檔現在的 {路徑: (內容, 權限)}（沒有的不列）。"""
        out = {}
        for path in (self.service_file, self.pass_file):
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    out[path] = (f.read(), os.stat(path).st_mode & 0o777)
        return out

    def run(self, answers, typed=("",), path=None):
        """ask 依序回 answers、secret 依序回 typed，跑一次 → (結束碼, 印的, ask 問的, secret 問的)；回完了還問就算錯。"""
        asked, told, a, s = [], [], iter(answers), iter(typed)

        def ask(q):
            asked.append(q)
            return next(a)

        def secret(q):
            told.append(q)
            return next(s)
        buf = io.StringIO()
        env = {"PATH": self.bin if path is None else path, "PGSERVICEFILE": self.service_file, "PGPASSFILE": self.pass_file, "HOSTCHECK_DEMO_PG": None}
        with patched(env, {"psycopg2": fake_psycopg2(self.seen, self.conns, 77)}), contextlib.redirect_stdout(buf):
            code = dbsetup.main(ask=ask, secret=secret, root=self.root)
        return code, buf.getvalue(), asked, told


def t_setup_parts():
    # SCRAM：RFC 7677 的例子（密碼 pencil、同一個 salt）照 PostgreSQL 存的格式算；資料庫只有存的這兩把，照它驗得過 RFC 的 ClientProof、算得出 RFC 的 ServerSignature
    v = dbsetup.scram("pencil", salt=base64.b64decode("W22ZaJ0SNY7soEsUEjb6gQ=="))
    m = re.fullmatch(r"SCRAM-SHA-256\$4096:W22ZaJ0SNY7soEsUEjb6gQ==\$([^:]+):(.+)", v)
    assert m, v
    stored, server = base64.b64decode(m.group(1)), base64.b64decode(m.group(2))
    auth = ("n=user,r=rOprNGfwEbeRWgbNEkqO,r=rOprNGfwEbeRWgbNEkqO%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096,"
            "c=biws,r=rOprNGfwEbeRWgbNEkqO%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0").encode()
    proof = base64.b64decode("dHzbZapWIk4jUhN+Ute9ytag9zjfMHgsqmmiz7AndVQ=")
    assert hashlib.sha256(bytes(x ^ y for x, y in zip(proof, hmac.new(stored, auth, "sha256").digest()))).digest() == stored, "資料庫照存的驗得過 RFC 的 ClientProof"
    assert base64.b64encode(hmac.new(server, auth, "sha256").digest()).decode() == "6rriTRBi23WpRR/wtup+mMhUZUn/dB5nLTJRsjl95G4="
    assert dbsetup.scram("same") != dbsetup.scram("same"), "每一次的 salt 不一樣"
    # SQL：新建的與已經有的；名字不合格不寫
    sql = dbsetup.reader_sql("ai_agent", "pw123456", DEMO_READER)
    assert sql.splitlines()[0] == 'CREATE ROLE "ai_agent" LOGIN IN ROLE "demo_reader";' and "pw123456" not in sql and sql.endswith("\n"), sql
    assert sql.splitlines()[2:] == ['ALTER ROLE "ai_agent" SET default_transaction_read_only = on;', "ALTER ROLE \"ai_agent\" SET statement_timeout = '7s';",
                                    'ALTER ROLE "ai_agent" CONNECTION LIMIT 3;'], sql
    assert dbsetup.reader_sql("ai_agent", "pw123456", DEMO_READER, exists=True).splitlines()[:2] == ['ALTER ROLE "ai_agent" LOGIN;', 'GRANT "demo_reader" TO "ai_agent";']
    for bad in ('x"; DROP ROLE y; --', "Ai_Agent", ""):
        try:
            dbsetup.reader_sql(bad, "pw123456", DEMO_READER)
            raise AssertionError(f"名字不合格也寫了：{bad!r}")
        except ValueError:
            pass
    # 連線設定檔：換掉同名的那一段、寫在最後，其他段與註解不動
    old = "# 我的設定\n[other]\nhost=10.0.0.1\n\n[demo_pg]\nhost=old\nport=1\n\n[after]\nuser=z\n"
    got = dbsetup.merge_service(old, "demo_pg", {"host": "127.0.0.1", "port": 15999, "dbname": "demodb", "user": "ai_agent"})
    assert got == "# 我的設定\n[other]\nhost=10.0.0.1\n\n[after]\nuser=z\n\n[demo_pg]\nhost=127.0.0.1\nport=15999\ndbname=demodb\nuser=ai_agent\n", got
    assert dbsetup.merge_service("", "s", {"host": "h"}) == "[s]\nhost=h\n"
    # 密碼檔：: 與 \ 照 libpq 的規矩跳脫、讀得回原來的；換掉同一個位址＋port＋資料庫＋帳號的那一行，其他行與註解不動
    line = dbsetup.merge_pgpass("", "127.0.0.1", 15999, "demodb", "ai_agent", "pa:ss\\word")
    assert line == "127.0.0.1:15999:demodb:ai_agent:pa\\:ss\\\\word\n" and dbsetup._fields(line.strip()) == ["127.0.0.1", "15999", "demodb", "ai_agent", "pa:ss\\word"], line
    got = dbsetup.merge_pgpass("#註解\nh:1:d:u:p1\n127.0.0.1:15999:demodb:ai_agent:old\nother:5432:*:*:p2\n", "127.0.0.1", 15999, "demodb", "ai_agent", "new")
    assert got == "#註解\nh:1:d:u:p1\nother:5432:*:*:p2\n127.0.0.1:15999:demodb:ai_agent:new\n", got
    # 寫檔：原本別人讀得到的也變 600；連結照它指到的檔寫；暫存檔不留
    tmp = tempfile.mkdtemp(prefix="setup_db_files_")
    real, link = os.path.join(tmp, "real"), os.path.join(tmp, "link")
    with open(real, "w") as f:
        f.write("old\n")
    os.chmod(real, 0o644)
    os.symlink(real, link)
    dbsetup.write_private(link, "new\n")
    with open(real) as f:
        assert os.path.islink(link) and f.read() == "new\n" and os.stat(real).st_mode & 0o777 == 0o600 and sorted(os.listdir(tmp)) == ["link", "real"]
    # 兩個檔在哪：照 libpq 的規矩（環境變數有設照它）
    with patched({"PGSERVICEFILE": None, "PGPASSFILE": None}):
        assert dbsetup.files() == (os.path.expanduser("~/.pg_service.conf"), os.path.expanduser("~/.pgpass"))
    with patched({"PGSERVICEFILE": "/x/s.conf", "PGPASSFILE": "/x/p"}):
        assert dbsetup.files() == ("/x/s.conf", "/x/p")


def t_setup_flow():
    w = SetupWorld()
    with open(w.service_file, "w") as f:
        f.write("[other]\nhost=10.0.0.1\n")
    with open(w.pass_file, "w") as f:
        f.write("other:5432:*:*:keep\n")
    os.chmod(w.pass_file, 0o644)
    code, out, asked, told = w.run(["", "", "對"])          # 容器只有一個按 Enter、帳號按 Enter、打「對」；密碼按 Enter（程式產生）
    assert code == 0, out
    calls = w.calls()
    assert [c["args"] for c in calls if c["args"][0] == "exec" and c["args"][1] != "-i"] == [["exec", "demo-pg", "printenv", "POSTGRES_USER"],
                                                                                           ["exec", "demo-pg", "printenv", "POSTGRES_DB"]], "只讀這兩個變數，不讀密碼"
    psqls = [c for c in calls if c["args"][:2] == ["exec", "-i"]]
    assert [c["args"][2:] for c in psqls] == [["demo-pg", "psql", "-U", "demoadmin", "-d", "demodb", "-X", "-q", "-At", "-1", "-v", "ON_ERROR_STOP=1", "-f", "-"]] * 2, psqls
    ddl = w.ddl()
    assert len(ddl) == 1 and ddl[0].startswith('CREATE ROLE "ai_agent" LOGIN IN ROLE "demo_reader";'), ddl
    files = w.files()
    assert files[w.service_file] == ("[other]\nhost=10.0.0.1\n\n[hostcheck_demo]\nhost=127.0.0.1\nport=15999\ndbname=demodb\nuser=ai_agent\n", 0o600), files
    text, mode = files[w.pass_file]
    assert mode == 0o600 and text.startswith("other:5432:*:*:keep\n127.0.0.1:15999:demodb:ai_agent:") and text.count("\n") == 2, text
    pw = dbsetup._fields(text.splitlines()[-1])[4]
    assert len(pw) >= 24 and pw not in json.dumps(calls, ensure_ascii=False), "程式產生的密碼只在密碼檔：不在指令列、不在送給 psql 的字"
    m = re.search(r"PASSWORD '(SCRAM-SHA-256\$4096:([^$]+)\$[^']+)'", ddl[0])
    assert m and dbsetup.scram(pw, salt=base64.b64decode(m.group(2))) == m.group(1), "資料庫收到的雜湊跟密碼檔的密碼是同一個"
    plan = out[out.index("要做的事（還沒做）"):]
    assert "建唯讀帳號 ai_agent，加進 demo_reader、預設唯讀、一次查詢最多 7 秒、最多 3 條連線" in plan and plan.count("（新加）") == 2 and "程式產生的" in plan, plan
    assert asked[-1].startswith("照這樣做嗎") and len(told) == 1 and out.index("要做的事") < out.index("[PASS]"), (asked, out)
    assert "✅ 示範資料庫的連線名稱（demo）：hostcheck_demo 讀得到（往前 24 小時最後一筆的編號 77）" in out, out
    assert [s for s in w.seen if s[0] == "connect"][0][1] == f"service={SERVICE}"
    # 再跑一次：帳號已經有了（一般的）→ 改成一樣的設定、換密碼；自己打的密碼（有 : 與 \）打兩次；兩個檔換掉同一段、同一行
    w.world["containers"]["demo-pg"]["role"] = "plain"
    w.save()
    mine = "Ab:cd\\ef12"
    code, out, asked, told = w.run(["1", "", "對"], typed=(mine, mine))
    assert code == 0, out
    assert w.ddl()[-1].splitlines()[:2] == ['ALTER ROLE "ai_agent" LOGIN;', 'GRANT "demo_reader" TO "ai_agent";'] and "CREATE ROLE" not in w.ddl()[-1]
    assert "帳號 ai_agent 已經有了，改成加進 demo_reader" in out and "（換掉原本的這一段）" in out and "（換掉原本的這一行）" in out and "程式產生的" not in out, out
    text = w.files()[w.pass_file][0]
    assert text == "other:5432:*:*:keep\n127.0.0.1:15999:demodb:ai_agent:Ab\\:cd\\\\ef12\n", text
    assert w.files()[w.service_file][0].count("[hostcheck_demo]") == 1
    # 容器沒有開到主機：連容器的位址＋5432
    w2 = SetupWorld(port=None)
    code, out, _, _ = w2.run(["", "", "對"])
    assert code == 0 and "host=172.30.0.9\nport=5432\n" in w2.files()[w2.service_file][0], out


def t_setup_stops():
    def stopped(w, answers, typed=(), want="", path=None, docker_calls=None):
        """停下來：結束碼 1、說了 want、資料庫沒改、兩個檔跟原本一模一樣（沒有的照樣沒有）。"""
        before = w.files()
        code, out, asked, told = w.run(answers, typed, path)
        assert code == 1 and want in out, (want, out)
        assert w.ddl() == [] and w.files() == before, ("什麼都沒改", w.ddl(), w.files())
        if docker_calls is not None:
            assert len(w.calls()) == docker_calls, w.calls()
        return out, asked, told
    w = SetupWorld()
    with open(w.pass_file, "w") as f:
        f.write("other:5432:*:*:keep\n")
    os.chmod(w.pass_file, 0o600)
    stopped(w, ["", "", "不要"], ("",), "沒有做，什麼都沒改")                                   # 沒打「對」
    out, asked, told = stopped(SetupWorld(group=False), ["", ""], (), DEMO_READER["how"])     # 群組還沒建：照讀法檔的 how 說，不問密碼
    assert told == [] and "還沒有唯讀的群組 demo_reader" in out
    _, _, told = stopped(SetupWorld(role="admin"), ["", ""], (), "有管理的權限")              # 帳號已經有、是管理的
    assert told == []
    stopped(SetupWorld(), ["", "demoadmin"], (), "是資料庫的管理帳號", docker_calls=4)       # 打了管理帳號的名字：問資料庫之前就停（ps、兩個變數、port）
    stopped(SetupWorld(), ["", "demo_reader"], (), "是唯讀的群組", docker_calls=4)
    stopped(SetupWorld(), ["", "Bad-Name"], (), "名字要是小寫英文、數字、底線", docker_calls=4)
    w = SetupWorld()
    w.world["ps"] = [["demo-web", "nginx:1.27"]]
    w.save()
    _, asked, _ = stopped(w, [], (), "沒有開著的 PostgreSQL 容器", docker_calls=1)
    assert asked == []
    stopped(SetupWorld(), [], (), "docker 不能用（沒有 docker 指令）", path=tempfile.mkdtemp(prefix="setup_db_nodocker_"))
    stopped(SetupWorld(), ["demo-gone"], (), "讀不到容器「demo-gone」的設定（Error response from daemon: No such container: demo-gone）")
    _, _, told = stopped(SetupWorld(), ["", ""], ("short", "longenough1", "different1", "中文的密碼abcd"), "密碼沒有設好")   # 太短、兩次不一樣、有中文：三次都不行
    assert len(told) == 4
    w = SetupWorld(fail='role "ai_agent" already exists')                                     # 改資料庫失敗：兩個檔不寫
    code, out, _, _ = w.run(["", "", "對"])
    assert code == 1 and 'ERROR:  role "ai_agent" already exists' in out and "兩個檔沒有寫" in out and w.files() == {}, out
    w = SetupWorld(reader=None)                                                               # 讀法檔沒有 reader：不碰 docker
    code, out, _, _ = w.run([])
    assert code == 1 and "events_db 少了 reader" in out and w.calls() == [], out
    w = SetupWorld(reader={**DEMO_READER, "max_conn": 0})
    code, out, _, _ = w.run([])
    assert code == 1 and "reader 的 max_conn 要是大於 0 的整數" in out and w.calls() == [], out


def t_setup_command():
    # 指令 python3 web_console.py --setup-db：照這個專案的讀法檔、叫設定的程式（PATH 上的假 docker 沒有 PostgreSQL 的容器：說了就停、結束碼 1、不開網頁）
    w = SetupWorld()
    w.world["ps"] = [["demo-web", "nginx:1.27"]]
    w.save()
    env = {**os.environ, "PATH": w.bin, "PGSERVICEFILE": w.service_file, "PGPASSFILE": w.pass_file, "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, os.path.join(PROJECT, "web_console.py"), "--setup-db"], cwd=PROJECT, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "事件資料庫的設定：rmf 的讀法檔（skills_system/rmf_dispatch/rmf.service.json）" in r.stdout and "沒有開著的 PostgreSQL 容器" in r.stdout, (r.returncode, r.stdout, r.stderr)
    assert [c["args"] for c in w.calls()] == [["ps", "--format", "{{.Names}}\t{{.Image}}"]] and w.files() == {}
    # 這個專案的讀法檔有寫唯讀帳號（每一個寫了 events_db 的都要有 reader）
    for svc, path in service_files(os.path.join(PROJECT, "skills_system")).items():
        cfg, reader, problems = dbsetup.reader_of(path)
        assert not problems, (svc, problems)


# ---------------------------------------------------------------- 打包紀錄（agent_core/records/pack.py，python3 web_console.py --pack）
def _pack_world(root):
    """假的紀錄資料夾（名字都是假的）→ 這些原名與位址（換完一個都不能留）。第一關的紀錄有整份名單的與舊的（只有對到的）；誰送的那一行照 walker 寫的；
    事件照 fih_rmf_system 的 format_event（CODE k=v，有空白的值加引號）；對話有 \\u 碼的、兩層 JSON 的；路徑有名字的；圖檔、不是 UTF-8 的、捷徑、打包出來的。"""
    from agent_core.retrieval import walker

    def put(rel, data):
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    card = {"sender": ("WEB_PLATFORM_SENT", "submitted_by")}
    sent, nobody = walker.sender(card, {"sender": "wang.xm", "sent": "2026-12-30T10:10:08+08:00"}), walker.sender(card, {"sender": "", "sent": "2026-12-30T10:11:00+08:00"})
    roster = {"hits": {"rmf_dispatch": [{"name": "tb7", "what": "車", "state": "", "kind": "car", "key": "tb7"}]}, "gone": {}, "have": {"rmf_dispatch": "車 tb1、tb7"},
              "listed": {"rmf_dispatch": {"cars": ["tb1", "tb7", "tb70", "1"], "points": ["二號倉入口", "停靠區"], "things": ["FL取貨 兩站"]}}, "problems": {}, "read": {}, "ms": 3}
    put("gate_jobs/20261230_101010/job.json", json.dumps({"said": "tb7 到哪了？", "roster": roster, "task": "S9 到哪了"}, ensure_ascii=False, indent=1))
    old = {"hits": {"rmf_dispatch": [{"name": "tb9", "what": "車", "kind": "car", "key": "tb9"}, {"name": "15 號點", "what": "點「三號門」", "kind": "point", "key": "15"}]},
           "gone": {}, "have": {"rmf_dispatch": "車 tb9"}, "problems": {}, "read": {}, "ms": 2}
    put("gate_jobs/20261230_101500/job.json", json.dumps({"said": "tb9 在 15 號點嗎", "roster": old}, ensure_ascii=True, indent=1))
    put("tool_results/20261230_101011_001_status_check.md", "---\ntask: tb7 到哪了？\n---\n[PASS] 「FL取貨 兩站」走到哪\n「FL取貨 兩站」：第 1 站 8 號點「二號倉入口」還沒到站"
        f"｜tb1 在 62 號點「停靠區」往 137 號點的路上。\n開始了沒：開始了，做的車是 tb7。\n{sent}\n{nobody}\ntb9 在三號門。\n")
    put("tool_results/20261230_101012_002_event_log.md", "[PASS] 事件\n#11 10:10:08 fastapi_resource_bridge WEB_PLATFORM_SENT package=PKG01 task=\"FL取貨 兩站\" "
        "stations=8,15 submitted_by=lee.op\n#12 10:10:09 distribute DST_TASK_ASSIGNED task=\"FL取貨 兩站\" robot=tb7 mode=auto\n"
        "#13 10:10:10 resource_monitor RSM_STATION_GRANTED robot=tb70 resource=15 item=x reason=free\n#14 10:10:11 registry MAP_LOADED map=SiteMapA.geojson host=fleet-srv\n"
        "#15 10:10:12 x XYZ_THING station=Dock_A1 by=auto\n")
    lines = [{"role": "user", "content": "tb7 到哪了？網頁在 http://admin:s3cret@192.0.2.10:8020/api ，問 someone@example.com"},
             {"role": "tool", "content": "MAC 00:1A:2B:3C:4D:5E 在 /home/opuser/ws；password=hunter2；本機 http://127.0.0.1:8020、0.0.0.0；15 號；3.14；12:30:45；"
                                         "fe80::1ff:fe23:4567:890a；項目 1::1；opuser@realbox 登入"},
             {"role": "tool", "content": "WEB_PLATFORM_SENT package=PKG01 task=\"FL取貨 兩站\" robot=tb1", "token": "abcdefgh12345", "pass": True, "password": None},
             {"role": "assistant", "content": "tb70 不是 tb7；S9 跟 二號倉入口；王小明 送的；Authorization: Bearer abcdefghijklmnop"}]
    put("conversations/20261230.jsonl", "\n".join(json.dumps(x, ensure_ascii=(i % 2 == 1)) for i, x in enumerate(lines)) + "\n")
    put("calls.jsonl", json.dumps({"messages": [{"role": "tool", "content": json.dumps({"text": "停靠區 與 FL取貨 兩站"})}]}) + "\n")
    put("tb7/tb7.md", "tb7 的筆記\n")
    put("crlf.txt", "tb1 第一行\r\ntb7 第二行\r\n")
    put("image.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00tb7")
    put("latin1.txt", "caf\xe9 tb7".encode("latin-1"))
    put("打包/對照表.json", json.dumps({"codes": {"車": {"tb7": "車01"}}}))
    os.symlink("/etc", os.path.join(root, "link_out"))
    os.symlink("/etc/hostname", os.path.join(root, "link_file"))
    return ["tb1", "tb7", "tb70", "tb9", "二號倉入口", "停靠區", "三號門", "FL取貨 兩站", "wang.xm", "lee.op", "王小明", "SiteMapA", "fleet-srv", "realbox", "opuser",
            "admin", "s3cret", "192.0.2.10", "someone@example.com", "00:1A:2B:3C:4D:5E", "hunter2", "abcdefgh12345", "abcdefghijklmnop", "fe80::1ff:fe23:4567:890a"]


def _tree(root):
    """資料夾 → {相對路徑: 位元組（捷徑是指到哪裡）}。"""
    out = {}
    for here, _, names in os.walk(root):
        for n in names:
            p = os.path.join(here, n)
            rel = os.path.relpath(p, root)
            if os.path.islink(p):
                out[rel] = os.readlink(p).encode()
            else:
                with open(p, "rb") as f:
                    out[rel] = f.read()
    return out


def t_pack_masks():
    # 打包一次：原名與位址一個都不留（\u 碼還原了也找）、代號整包一樣；本機的位址、編號、時間不換；JSON 照樣讀得懂、CRLF 照留；名字從哪裡來；說明不寫原名；原來的不改
    from agent_core.records import pack
    from agent_core.retrieval import walker
    tmp = tempfile.mkdtemp(prefix="cah_pack_")
    try:
        src, out = os.path.join(tmp, "src"), os.path.join(tmp, "out")
        originals = _pack_world(src)
        os.makedirs(out)
        with open(os.path.join(out, pack.WORDS), "w", encoding="utf-8") as f:
            f.write("帳號 王小明\n")
        before = _tree(src)
        rule, bad = pack.rules(os.path.join(PROJECT, "skills_system"))
        r = pack.pack(src, out, "s1", rule)
        texts = _tree(r["masked"])
        assert _tree(src) == before and not bad, "原來的資料夾不改"
        code = {n: r["codes"].of(n) for n in ("tb1", "tb7", "tb70", "tb9", "二號倉入口", "停靠區", "三號門", "FL取貨 兩站", "wang.xm", "lee.op", "王小明", "SiteMapA")}
        assert all(code.values()) and len(set(code.values())) == len(code), code
        assert sorted(texts) == sorted(["calls.jsonl", "conversations/20261230.jsonl", "crlf.txt", "gate_jobs/20261230_101010/job.json", "gate_jobs/20261230_101500/job.json",
                                        "tool_results/20261230_101011_001_status_check.md", "tool_results/20261230_101012_002_event_log.md", f"{code['tb7']}/{code['tb7']}.md",
                                        pack.README]), sorted(texts)
        for rel, data in texts.items():
            for view in pack._views(data.decode("utf-8")):
                assert not [o for o in originals if o.lower() in view.lower()], (rel, [o for o in originals if o.lower() in view.lower()])
        log = texts["tool_results/20261230_101012_002_event_log.md"].decode()
        assert f"robot={code['tb70']} " in log and f"robot={code['tb7']} " in log and f'task="{code["FL取貨 兩站"]}"' in log and f"submitted_by={code['lee.op']}\n" in log \
            and f"map={code['SiteMapA']}.geojson" in log and "station=Dock_A1" in log and "package=PKG01" in log and "by=auto" in log, log
        status = texts["tool_results/20261230_101011_001_status_check.md"].decode()
        assert f"{walker.SENT}{code['wang.xm']}，" in status and f"{walker.SENT}{walker.NO_SENDER}，" in status and f"{code['tb9']} 在{code['三號門']}" in status, status
        talk = texts["conversations/20261230.jsonl"].decode()
        rows, who = [json.loads(x) for x in talk.splitlines()], r["codes"].of("opuser")
        assert "http://127.0.0.1:8020" in talk and "0.0.0.0" in talk and "；15 號；3.14；12:30:45；" in talk and "項目 1::1" in talk and f"password={pack.HIDE}；本機" in talk, talk
        assert rows[2]["token"] == pack.HIDE and rows[2]["pass"] is True and rows[2]["password"] is None and f"Authorization: {pack.HIDE} {pack.HIDE}" in rows[3]["content"], rows
        assert re.search(rf"http://帳號\d+:{pack.HIDE}@位址\d+:8020/api", rows[0]["content"]) and f"/home/{who}/ws" in rows[1]["content"] \
            and f"{who}@{r['codes'].of('realbox')} 登入" in rows[1]["content"] and re.search(r"；位址\d+；項目", rows[1]["content"]), rows
        assert json.loads(texts["calls.jsonl"])["messages"][0]["content"] == json.dumps({"text": f"{code['停靠區']} 與 {code['FL取貨 兩站']}"}, ensure_ascii=False)
        assert [json.loads(texts[f"gate_jobs/{d}/job.json"])["roster"]["hits"]["rmf_dispatch"][0]["key"] for d in ("20261230_101010", "20261230_101500")] == [code["tb7"], code["tb9"]]
        assert texts["crlf.txt"] == f"{code['tb1']} 第一行\r\n{code['tb7']} 第二行\r\n".encode(), texts["crlf.txt"]
        how = r["codes"].source
        assert (how["tb70"], how["二號倉入口"], how["tb9"], how["三號門"], how["wang.xm"], how["lee.op"], how["王小明"], how["SiteMapA"]) == \
            ("第一關的名單：cars", "第一關的名單：points", "第一關對到的名字", "第一關對到的名字", "固定說法：誰送的", "事件的欄位：submitted_by", "字表", "事件的欄位：map"), how
        assert r["skipped"] == [("車", "1", "第一關的名單：cars")] and r["listed"] == 7 and not r["dirty"], (r["skipped"], r["listed"], r["dirty"])
        readme = texts[pack.README].decode()
        assert not [o for o in originals if o in readme] and "- image.png：讀不成文字（圖片、壓縮檔…）" in readme and "- latin1.txt：讀不成文字（不是 UTF-8）" in readme \
            and "- link_out：捷徑（不跟）" in readme and "- link_file：捷徑（不跟）" in readme and "- 打包：打包出來的（不算）" in readme and "- station：1 次" in readme \
            and "1 個沒有換" in readme and "password" not in readme, readme
        with open(r["checklist"], encoding="utf-8") as f:
            check = f.read()
        assert f"| 車 | {code['tb70']} | tb70 | 第一關的名單：cars | 3 | 3 |" in check and "- station（1 次）：Dock_A1" in check and "- 車：1（第一關的名單：cars）" in check, check
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_pack_again():
    # 第二包沿用對照表：只在句子裡的名字也換成同一個代號；換完還找得到的檔（英文寫成 \u 碼的 tb\u0037）不放進遮好的，說明只寫換好的路徑；「不遮」的不換
    from agent_core.records import pack
    tmp = tempfile.mkdtemp(prefix="cah_pack_")
    try:
        src, out, later = (os.path.join(tmp, x) for x in ("src", "out", "later"))
        _pack_world(src)
        rule, _ = pack.rules(os.path.join(PROJECT, "skills_system"))
        first = pack.pack(src, out, "s1", rule)
        os.makedirs(os.path.join(later, "停靠區"))
        with open(os.path.join(later, "停靠區", "a.txt"), "w", encoding="utf-8") as f:
            f.write("tb9 跟 停靠區 還在；tb7\n")
        with open(os.path.join(later, "b.json"), "w", encoding="utf-8") as f:
            f.write('{"x": "tb\\u0037 到哪"}\n')
        second = pack.pack(later, out, "s2", rule)
        c = second["codes"]
        assert _tree(second["masked"])[os.path.join(c.of("停靠區"), "a.txt")] == f"{c.of('tb9')} 跟 {c.of('停靠區')} 還在；{c.of('tb7')}\n".encode()
        assert c.of("tb7") == first["codes"].of("tb7") and set(pack._sources(second)) == {pack.OLD}, pack._sources(second)
        assert [(a, b, h) for a, b, h in second["dirty"]] == [("b.json", "b.json", [("名字", "tb7")])] and os.path.exists(os.path.join(second["aside"], "b.json")) \
            and "b.json" not in _tree(second["masked"]), second["dirty"]
        readme = _tree(second["masked"])[pack.README].decode()
        assert "- b.json：換完還找得到原名或位址（只留在打包的那一台）" in readme and "停靠區" not in readme and "tb7" not in readme, readme
        with open(os.path.join(out, pack.WORDS), "a", encoding="utf-8") as f:
            f.write("不遮 停靠區\n")
        third = pack.pack(later, out, "s3", rule)
        assert _tree(third["masked"])[os.path.join("停靠區", "a.txt")] == f"{c.of('tb9')} 跟 停靠區 還在；{c.of('tb7')}\n".encode()
        assert sorted(os.listdir(out)) == sorted(["s1", "s2", "s3", pack.CODES, pack.WORDS]), os.listdir(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_pack_command():
    # 指令：沒給資料夾印用法（結束碼 2）、資料夾不在（1）、打包出來的不再打包（1）；打包好了印的只有數量與路徑（沒有原名）；中途出錯只印錯的種類
    # （原因可能有原名，寫在錯誤.txt）、遮好的那一份刪掉
    from agent_core.records import pack
    for args, code, text in (([], 2, "用法: python3 web_console.py --pack <資料夾>"), (["/nonexistent/cah_pack"], 1, "[ERROR] 找不到資料夾 /nonexistent/cah_pack")):
        r = subprocess.run([sys.executable, os.path.join(PROJECT, "web_console.py"), "--pack", *args], cwd=PROJECT, capture_output=True, text=True, timeout=60,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        assert r.returncode == code and text in r.stdout, (args, r.returncode, r.stdout, r.stderr)
    tmp = tempfile.mkdtemp(prefix="cah_pack_")
    saved, real = pack.ROOT, pack.recheck
    try:
        os.symlink(os.path.join(PROJECT, "skills_system"), os.path.join(tmp, "skills_system"))
        pack.ROOT, src = tmp, os.path.join(tmp, "src")
        originals, made = _pack_world(src), os.path.join(tmp, "logs", "打包")

        def run(args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = pack.main(args)
            return code, buf.getvalue()
        code, out = run([src])
        assert code == 0 and "[PASS] 打包好了：放進 8 個檔" in out and "沒放進去 5 個" in out and not [o for o in originals if o in out] and "整份名單" not in out, out
        code, out = run([made])
        assert code == 1 and "是打包出來的資料夾，不再打包一次" in out, out

        def broken(*_):
            raise ValueError("tb7 停靠區 /home/opuser")
        pack.recheck = broken
        code, out = run([src])
        errs = [n for n in os.listdir(made) if n.endswith(pack.ERRORS)]
        assert code == 1 and "[ERROR] 打包到一半停了（ValueError），遮好的那一份刪掉了" in out and not [o for o in originals if o in out] and len(errs) == 1, (out, errs)
        with open(os.path.join(made, errs[0]), encoding="utf-8") as f:
            assert "tb7 停靠區 /home/opuser" in f.read()
        assert sum(os.path.isdir(os.path.join(made, n, pack.MASKED)) for n in os.listdir(made)) == 1, os.listdir(made)
    finally:
        pack.ROOT, pack.recheck = saved, real
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    tests = [("全部好：每一行都好（選用的沒有是 ➖），只下載成 :latest 的模型也算有，同一個模型只列一行；資料庫照連線名稱連、帶等多久的上限、唯讀、查一次就關；"
              "紀錄的資料夾沒有就建、說建好了；第一行的數量", t_all_good),
             ("一次壞一樣，只有那一行沒好、附怎麼修，其他行一樣：套件沒裝（說明的行不算）、套件清單不見、Ollama 連不到（模型先不列）、模型沒下載、網頁連不到、"
              "資料夾不在、讀法檔寫錯、資料庫設定檔沒有那一段與連線被拒（真的 psycopg2）、Python 太舊、紀錄的資料夾建不了；網頁要登入與 docker 沒開、沒有 docker 不算沒好", t_one_broken),
             ("連不到的每一樣最多等幾秒（收了連線不回話的網頁、Ollama、資料庫與不回的 docker 一起查）", t_wait),
             ("除了紀錄的資料夾不在時建一個，什麼都不寫", t_writes_nothing),
             ("剛換的主機（套件都沒裝）：指令照樣跑完、結束碼 1，只說套件沒裝與怎麼裝（系統的 Python 先開 venv），用到套件的那幾樣先不列，只建紀錄的資料夾", t_fresh_host),
             ("指令的結束碼（選用的沒有不算）、印的跟 text() 一樣、照專案的根與設定的模型查", t_main),
             ("事件資料庫的設定的零件：SCRAM 照 RFC 7677 的例子驗得過、每次 salt 不一樣；SQL 新建與已經有的兩種、名字不合格不寫；連線設定檔換同名的一段、"
              "密碼檔換同一行（: 與 \\ 跳脫、讀得回來），其他不動；寫檔 600、連結照指到的寫、不留暫存檔；兩個檔的位置照 libpq 的規矩", t_setup_parts),
             ("事件資料庫的設定走一次：只讀管理帳號與資料庫兩個變數、psql 從 stdin 給 SQL；建帳號、寫兩個檔（600）、最後查一次；程式產生的密碼不在指令列與 SQL、"
              "資料庫收到的雜湊跟密碼檔是同一個；帳號已經有了改設定換密碼、自己打的密碼（: 與 \\）照規矩寫；容器沒開到主機連容器的位址", t_setup_flow),
             ("事件資料庫的設定停下來、什麼都不改：沒打「對」、群組還沒建（照讀法檔說、不問密碼）、帳號是管理的或打了管理帳號與群組的名字、名字不合格、"
              "沒有 PostgreSQL 的容器、沒有 docker、容器不在、密碼三次都不行、改資料庫失敗（兩個檔不寫）、讀法檔沒有 reader 或寫錯（不碰 docker）", t_setup_stops),
             ("指令 python3 web_console.py --setup-db 照這個專案的讀法檔叫設定（沒有容器就停、不開網頁）；這個專案寫了 events_db 的讀法檔都有 reader", t_setup_command),
             ("打包紀錄一次：原名與位址一個都不留（\\u 碼、兩層 JSON 還原了也找）、代號整包一樣、tb7 不算 tb70 的一部分；本機的位址、編號、時間、JSON 的 true 與 null 不換；"
              "JSON 照樣讀得懂、CRLF 照留、路徑也換；名字從整份名單、舊的紀錄對到的、事件的欄位、誰送的那一行、字表來；純數字的不換、列出來；圖檔、不是 UTF-8 的、捷徑、"
              "打包出來的不放；說明不寫原名；原來的不改", t_pack_masks),
             ("第二包沿用對照表（只在句子裡的名字也換成同一個代號）；換完還找得到的檔不放進遮好的、說明只寫換好的路徑；字表寫「不遮」的不換", t_pack_again),
             ("指令 python3 web_console.py --pack：用法（2）、資料夾不在（1）、打包出來的不再打包（1）；印的只有數量與路徑；中途出錯只印錯的種類、原因寫在錯誤.txt、"
              "遮好的那一份刪掉", t_pack_command)]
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
