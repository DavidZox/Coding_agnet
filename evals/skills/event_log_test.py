"""event_log（讀事件紀錄；框架討論紀錄第一百二十四次之十二〈3b〉）：參數（parse_args 是純函式）、每一種 [ERROR] 的寫法（服務、代碼不在字典、
讀不到事件資料庫、沒有那一號以前的紀錄）、[PASS] 的寫法（一筆一行、出處是事件的編號、字典的意思、讀法、讀滿了寫怎麼往前讀）與讀到 0 筆、收據；
假的第二個系統（車隊，名字、代碼都跟調度系統不一樣）換成假的讀法在同一個行程裡跑（照條件挑的細節：evals/domain/selftest.py 的 t_eventdb_select
與 evals/fake_events.py）；假的讀法跟真的資料庫挑的一樣（t_real_db：臨時的 Postgres 容器，這台有 docker 與 postgres:17 才跑）。技能檔的「最多幾筆」跟程式的上限一樣。"""
import importlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import types
from datetime import datetime, timedelta

import receipts
from selftest import PROJECT, SCRIPTS, Skip, assert_error, run_script

if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)
from evals import fake_events  # noqa: E402  照條件讀：跟真的一樣挑

USAGE_HEAD = "用法: scripts/event_log_cmd.py <服務> [對象]"
PG_IMAGE, PG_NAME = "postgres:17", "cah_selftest_pg"     # t_real_db 的臨時資料庫：只綁本機、用完就刪（名字固定：上一次被中斷留下的先刪）
DB = {"service": {"default": "fleet_read"}, "view": "fleet.events", "window_h": 24,
      "columns": {k: k for k in ("id", "ts", "node", "level", "code", "fields", "line")}}
WORDS = {"events": {"FLT_GO": {"meaning": "車開始走（測試）"}, "FLT_HALT": {"meaning": "車停下來（測試）"}, "FLT_PLAN": {"meaning": "排好的路線（測試）"}}}


def _module():
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    return importlib.import_module("event_log_cmd")


class _Reader:
    """假的讀法（Reader 的 select、upto、window_h）：select 照真的一樣挑（evals/fake_events.py）、問了什麼記在 calls；broken 時丟例外（資料庫斷了）。"""

    def __init__(self, rows, broken=False):
        self.rows, self.broken, self.window_h, self.calls = rows, broken, 24, []

    def _check(self):
        if self.broken:
            raise RuntimeError("server closed the connection unexpectedly")

    def select(self, **kw):
        self._check()
        self.calls.append(kw)
        return fake_events.select(self.rows, **kw)

    def upto(self, ident):
        self._check()
        return fake_events.upto(self.rows, ident)


def _rows():
    start = datetime(2026, 1, 2, 3, 30).astimezone()
    spec = [(0.0, "fleet", "FLT_GO", {"car": "c7"}), (3.0, "fleet", "FLT_HALT", {"car": "c7", "why": "gate"}),
            (4.0, "planner", "FLT_PLAN", {"cars": "c9,c7"}), (5.0, "fleet", "FLT_GO", {"car": "c9"})]
    return [{"id": k, "ts": (start + timedelta(seconds=s)).isoformat(), "node": node, "level": "info", "code": code, "fields": fs,
             "line": " ".join([code] + [f"{a}={b}" for a, b in fs.items()])} for k, (s, node, code, fs) in enumerate(spec, 1)]


def _services():
    """假的服務資料夾：fleet_mgr（讀法＋字典）、bare（讀法、沒有字典）、wms（沒有讀法）、broken（讀法寫錯）→ 資料夾。"""
    d = tempfile.mkdtemp(prefix="event_log_services_")
    for name, spec in (("fleet_mgr", {"title": "車隊", "events_db": DB, "track": {"dictionary": "words.json"}}), ("bare", {"title": "沒有字典", "events_db": DB}),
                       ("wms", {"title": "倉庫"}), ("broken", {"title": "壞的", "events_db": dict(DB, view="a.b.c")})):
        os.makedirs(os.path.join(d, name))
        with open(os.path.join(d, name, f"{name}.service.json"), "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False)
    with open(os.path.join(d, "fleet_mgr", "words.json"), "w", encoding="utf-8") as f:
        json.dump(WORDS, f, ensure_ascii=False)
    return d


def _run(m, argv, reader):
    return receipts.once(types.SimpleNamespace(execute=lambda a: m.execute(a, reader=reader), __file__=m.__file__), "event_log", argv)


def t_args():
    """參數：服務一定要給、對象可以不給；選項的值、正整數、最多幾筆、--fields 要跟對象一起給，錯了回 [ERROR] 附用法；parse_args 是純函式"""
    m = _module()
    from agent_core.common.config import EVENT_LOG_MAX, EVENT_LOG_ROWS
    assert m.parse_args(["fleet_mgr"]) == ({"service": "fleet_mgr", "who": None, "codes": [], "fields": [], "minutes": None, "last": EVENT_LOG_ROWS, "upto": None}, None)
    got, err = m.parse_args(["fleet_mgr", " c7 ", "--code", "FLT_GO, FLT_HALT,FLT_GO", "--minutes", "30", "--last", "5", "--fields", "car", "--upto", "12"])
    assert err is None and got == {"service": "fleet_mgr", "who": "c7", "codes": ["FLT_GO", "FLT_HALT"], "fields": ["car"], "minutes": 30, "last": 5, "upto": 12}, got
    for argv, word in (([], "要給服務"), (["a", "b", "c"], "最多兩個參數"), (["a", "--nope", "x"], "不認得的選項 --nope"), (["a", "--code"], "--code 後面要接值"),
                       (["a", "--code", "--last"], "--code 後面要接值"), (["a", "--last", "0"], "--last 要是正整數"), (["a", "--minutes", "x"], "--minutes 要是正整數"),
                       (["a", "--last", str(EVENT_LOG_MAX + 1)], f"--last 最多 {EVENT_LOG_MAX} 筆"), (["a", "--fields", "car"], "--fields 要跟對象一起給"),
                       (["a", " "], "對象是空的")):
        assert_error(m.parse_args(argv)[-1], word, USAGE_HEAD)
    code, out = run_script("event_log_cmd.py")
    assert code == 0, (code, out)
    assert_error(out, "要給服務", USAGE_HEAD)


def t_services():
    """服務：沒有登記、說明檔沒有事件資料庫的讀法、讀法寫錯，都回 [ERROR] 列出寫了讀法的服務、附下一步"""
    d = _services()
    try:
        env = {"API_SKILLS_DIR": d}
        code, out = run_script("event_log_cmd.py", "nosuch", env=env)
        assert code == 0, (code, out)
        assert_error(out, "「nosuch」沒有登記這個服務", "寫了讀法的服務：bare、broken、fleet_mgr", "下一步：")
        assert_error(run_script("event_log_cmd.py", "wms", "c7", env=env)[1], "「wms」說明檔沒有事件資料庫的讀法（events_db）", "下一步：")
        assert_error(run_script("event_log_cmd.py", "broken", env=env)[1], "「broken」說明檔的事件資料庫讀法寫錯了：view「a.b.c」不是合格的名稱", "下一步：")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_unreachable():
    """讀不到事件資料庫（連線設定檔裡沒有那個名稱；不連真的資料庫）：[ERROR] 一行照原因說、下一步照實告訴使用者、先用 api_query"""
    d = tempfile.mkdtemp(prefix="event_log_db_")
    try:
        os.makedirs(os.path.join(d, "fleet"))
        with open(os.path.join(d, "fleet", "fleet_mgr.service.json"), "w", encoding="utf-8") as f:
            json.dump({"title": "車隊", "events_db": dict(DB, service={"default": "cah_no_such_service"})}, f)
        conf = os.path.join(d, "pg_service.conf")
        open(conf, "w").close()
        code, out = run_script("event_log_cmd.py", "fleet_mgr", "c7", env={"API_SKILLS_DIR": d, "PGSERVICEFILE": conf})
        assert code == 0, (code, out)
        assert_error(out, "讀不到「fleet_mgr」的事件資料庫：", "下一步：把這個原因照實告訴使用者", "api_query fleet_mgr")
        assert "\n" not in out, ("一行說完", out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_pass_and_errors():
    """換成假的讀法（同一個行程，走腳本的進入點）：全部、對象（「,」連起來的其中一個也算）、代碼、讀滿了寫怎麼往前讀、到某一筆為止；一筆一行
    「編號 N　時間 [等級] 記的程式：原文」、讀到的代碼附字典的意思、最後一行是讀法；讀到 0 筆照實說、下一步；代碼不在字典附相近的（沒有字典的服務不核對）；
    沒有那一號以前的紀錄、讀到一半斷了回 [ERROR]。收據：pass／empty 記服務、對象、代碼、筆數、最後一筆的編號，錯誤記種類"""
    m = _module()
    from agent_core.retrieval import eventdb
    d = _services()
    keep = m.ac.SKILLS_DIR
    m.ac.SKILLS_DIR = d
    rows = _rows()
    zone = datetime.fromisoformat(rows[0]["ts"]).astimezone().isoformat()[-6:]
    try:
        db = _Reader(rows)
        out, r = _run(m, ["fleet_mgr"], db)
        lines = out.split("\n")
        assert lines[0] == "[PASS] 「fleet_mgr」的事件紀錄（往前 24 小時；全部的對象）：讀到 4 筆，照時間列（舊→新）", lines[0]
        assert lines[1:5] == [eventdb.line(x) for x in rows] and lines[1] == "編號 1　03:30:00.000 [INFO] fleet：FLT_GO car=c7", lines[1:5]
        assert lines[5:9] == ["## 讀到的代碼的意思（字典）", "- FLT_GO：車開始走（測試）", "- FLT_HALT：車停下來（測試）", "- FLT_PLAN：排好的路線（測試）"], lines[5:9]
        assert lines[9] == f"（讀法：時間是本機的時間（{zone}）；「編號 N」是那一筆在事件資料庫的編號，要看某一筆之前的加 --upto 編號；原文照系統記的，沒寫的不要自己補）" \
            and len(lines) == 10, lines[9:]
        assert (r["status"], r["counts"], r["service"], r["last_id"]) == ("pass", {"rows": 4}, "fleet_mgr", 4) and "who" not in r and "codes" not in r, r
        out, r = _run(m, ["fleet_mgr", "c7"], db)
        assert out.split("\n")[0].endswith("（往前 24 小時；對象「c7」）：讀到 3 筆，照時間列（舊→新）") and "編號 3　03:30:04.000 [INFO] planner：FLT_PLAN cars=c9,c7" in out, out
        assert (r["who"], r["last_id"]) == ("c7", 3) and db.calls[-1]["who"] == "c7" and db.calls[-1]["fields"] == [], (r, db.calls[-1])
        out, r = _run(m, ["fleet_mgr", "c7", "--code", "FLT_GO,FLT_HALT", "--last", "1"], db)
        assert out.split("\n")[0] == ("[PASS] 「fleet_mgr」的事件紀錄（往前 24 小時；對象「c7」；代碼 FLT_GO、FLT_HALT）：讀到 1 筆，照時間列"
                                      "（舊→新；讀滿 1 筆了，更早的沒有列，要看更早的加 --upto 2）"), out
        assert out.split("\n")[2:4] == ["## 讀到的代碼的意思（字典）", "- FLT_HALT：車停下來（測試）"] and (r["codes"], r["last_id"]) == ("FLT_GO,FLT_HALT", 2), (out, r)
        out, r = _run(m, ["fleet_mgr", "--upto", "2", "--minutes", "30", "--fields", "car", "c7"], db)
        assert "（往前 30 分鐘；到編號 2 為止；對象「c7」（只看欄位 car））：讀到 2 筆" in out.split("\n")[0], out
        assert db.calls[-1]["upto"] == {"id": 2, "ts": rows[1]["ts"]} and db.calls[-1]["minutes"] == 30 and db.calls[-1]["fields"] == ["car"], db.calls[-1]
        out, r = _run(m, ["fleet_mgr", "c8"], db)
        assert out.startswith("[PASS] 「fleet_mgr」的事件紀錄（往前 24 小時；對象「c8」）：讀到 0 筆。下一步：名字或代碼可能跟系統記的寫法不一樣") and "\n" not in out, out
        assert (r["status"], r["counts"], r["who"]) == ("empty", {"rows": 0}, "c8") and "last_id" not in r, r
        out, r = _run(m, ["fleet_mgr", "--code", "FLT_GOO"], db)
        assert_error(out, "字典裡沒有 FLT_GOO 這種代碼（相近的：FLT_GO）", "下一步：照字典的寫法再讀")
        assert r["error_kind"] == "args", r
        out, r = _run(m, ["bare", "--code", "ANY_CODE"], _Reader(rows))
        assert out.startswith("[PASS] 「bare」的事件紀錄（往前 24 小時；全部的對象；代碼 ANY_CODE）：讀到 0 筆") and "字典" not in out, ("沒有字典：代碼不核對、不附意思", out)
        out, r = _run(m, ["fleet_mgr", "--upto", "2"], _Reader(rows[2:]))          # 資料庫從第 3 筆開始（例：重建過）
        assert_error(out, "「fleet_mgr」的事件資料庫裡沒有編號 2 以前的紀錄", "下一步：")
        assert r["error_kind"] == "args", r
        out, r = _run(m, ["fleet_mgr", "c7"], _Reader(rows, broken=True))
        assert_error(out, "讀不到「fleet_mgr」的事件資料庫：RuntimeError: server closed the connection unexpectedly", "api_query fleet_mgr")
        assert r["error_kind"] == "env", r
    finally:
        m.ac.SKILLS_DIR = keep
        shutil.rmtree(d, ignore_errors=True)


def t_skill_file():
    """技能檔（skills_system/rmf_dispatch/event_log.md）：參數表的「最多幾筆」跟程式的上限一樣；語法就是這支腳本的用法；不在 AI 挑的清單上（〈不給 AI 挑的〉）"""
    from agent_core.execution import composite, skill_spec
    from agent_core.common.config import EVENT_LOG_MAX
    tools = os.path.join(PROJECT, "skills_system", "tools")
    path = skill_spec.spec_path(tools, "event_log")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    params = {p["name"]: p for p in skill_spec.contract(text)["parameters"]}
    assert params["last"]["max"] == EVENT_LOG_MAX and skill_spec.script(text, "event_log") == "event_log_cmd.py", params["last"]
    usage = _module().USAGE.split("\n")[0][len("用法: "):]
    assert f"`EXECUTE: {usage}`" in text, ("語法跟腳本的用法一樣", usage)
    home = os.path.basename(os.path.dirname(path))
    domain = composite.load_domain(os.path.join(PROJECT, "skills_system"), tools, home)
    assert domain["problems"] == [] and "event_log" not in domain["tools"] and "handbook_check" not in domain["tools"], (domain["problems"], domain["tools"])


def _docker(*args, timeout=120):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def _db_rows(n=520):
    """t_real_db 的紀錄：四種代碼、對象（一個值，或「,」連起來的好幾個；大小寫混著、名字有底線）、原文有 % 與 _、時間跟前一筆一樣的、
    補寫的（編號大、時間比前面幾十筆早）；時間都在往前看的範圍裡（現在往前兩個小時起）。"""
    rnd, start, cars = random.Random(7), datetime.now().astimezone() - timedelta(hours=2), ["c1", "c7", "c9", "C2", "ab", "a_c"]
    rows = []
    for k in range(1, n + 1):
        code = rnd.choice(["FLT_GO", "FLT_HALT", "FLT_PLAN", "FLT_NOTE"])
        fs = ({"cars": ",".join(rnd.sample(cars, rnd.randint(2, 3)))} if code == "FLT_PLAN" else
              {"car": rnd.choice(cars), "text": rnd.choice(["50%_done", "load_v2", "50% done"])} if code == "FLT_NOTE" else
              {"car": rnd.choice(cars), **({"why": rnd.choice(["gate", "battery"])} if code == "FLT_HALT" else {})})
        sec = (k - 1) * 7 if k % 37 == 0 else k * 7 - (300 if k % 50 == 0 else 0)
        rows.append({"id": k, "ts": (start + timedelta(seconds=sec)).isoformat(), "node": rnd.choice(["fleet", "planner"]),
                     "level": rnd.choice(["info", "warn"]), "code": code, "fields": fs, "line": " ".join([code] + [f"{a}={b}" for a, b in fs.items()])})
    return rows


def _queries(rows, n=200):
    """照條件讀的組合（固定的亂數）：代碼（含沒有的）、對象（「,」連起來的拆一個出來或整串）、只看哪幾個欄位、欄位=值、原文的一段字、
    那一筆之前、往後讀、最後幾筆（含讀滿一批 200 筆要接著讀的）。"""
    rnd, codes = random.Random(11), sorted({r["code"] for r in rows})
    vals = [(f, str(v)) for r in rows for f, v in r["fields"].items()]
    out = []
    for _ in range(n):
        q = {"last": rnd.choice([1, 3, 20, 199, 200, 201, 450])}
        if rnd.random() < 0.5:
            q["codes"] = rnd.sample(codes, rnd.randint(1, 3)) + (["FLT_NONE"] if rnd.random() < 0.2 else [])
        for key in ("who", "where"):
            if rnd.random() < (0.6 if key == "who" else 0.3):
                f, v = rnd.choice(vals)
                v = rnd.choice(v.split(",")) if "," in v and rnd.random() < 0.6 else v
                q[key] = v if key == "who" else {f: v}
                if key == "who" and rnd.random() < 0.5:
                    q["fields"] = [f] if rnd.random() < 0.6 else [f, rnd.choice(vals)[0]]
        if rnd.random() < 0.25:
            line = rnd.choice(rows)["line"]
            i = rnd.randrange(0, len(line) - 3)
            q["word"] = line[i:i + rnd.randint(2, 8)]
        if rnd.random() < 0.4:
            r = rnd.choice(rows)
            q["upto"] = {"id": r["id"], "ts": r["ts"]}
        if rnd.random() < 0.2:
            q["after"] = rnd.choice(rows)["id"] - rnd.randint(0, 3)
        out.append(q)
    return out


def _same(a, b):
    """兩筆紀錄一樣（時間比同一個時刻：真的資料庫照它的時區回）。"""
    return {k: a[k] for k in ("id", "node", "level", "code", "fields", "line")} == {k: b[k] for k in ("id", "node", "level", "code", "fields", "line")} \
        and datetime.fromisoformat(a["ts"]) == datetime.fromisoformat(b["ts"])


def _pg_up(d, rows):
    """起臨時的 Postgres（事件表照調度系統的那一張：fields 是 jsonb、ts 帶時區；view 只給唯讀帳號讀、帳號預設唯讀），灌 rows；
    連線設定檔與密碼檔寫在 d（名稱 fleet_read，跟假的服務的讀法一樣）→ 兩個檔的路徑。密碼每次亂數、不印出來。"""
    import secrets
    import psycopg2
    sup, ro = secrets.token_hex(16), secrets.token_hex(16)
    _docker("rm", "-f", PG_NAME)
    r = _docker("run", "-d", "--rm", "--name", PG_NAME, "-e", f"POSTGRES_PASSWORD={sup}", "-e", "POSTGRES_DB=events", "-p", "127.0.0.1::5432", PG_IMAGE)
    assert r.returncode == 0, r.stderr[-500:]
    port = _docker("port", PG_NAME, "5432/tcp").stdout.split("\n")[0].rsplit(":", 1)[-1].strip()
    deadline = time.time() + 90
    while True:                                  # 映像第一次起來先在裡面建資料庫（那時只開本機的 socket）：連得到 TCP 才是真的起來了
        try:
            conn = psycopg2.connect(host="127.0.0.1", port=port, dbname="events", user="postgres", password=sup, connect_timeout=3)
            break
        except psycopg2.OperationalError:
            assert time.time() < deadline, "臨時的 Postgres 90 秒沒起來"
            time.sleep(0.5)
    try:
        with conn.cursor() as cur:
            cur.execute("CREATE SCHEMA fleet; CREATE TABLE fleet.events_all (id bigint PRIMARY KEY, ts timestamptz NOT NULL, node text NOT NULL, "
                        "level text NOT NULL, code text NOT NULL, fields jsonb NOT NULL DEFAULT '{}', line text NOT NULL); "
                        "CREATE VIEW fleet.events AS SELECT id, ts, node, level, code, fields, line FROM fleet.events_all; "
                        "CREATE ROLE fleet_ro LOGIN PASSWORD %s; ALTER ROLE fleet_ro SET default_transaction_read_only = on; "
                        "GRANT USAGE ON SCHEMA fleet TO fleet_ro; GRANT SELECT ON fleet.events TO fleet_ro;", (ro,))
            cur.executemany("INSERT INTO fleet.events_all VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)",
                            [(x["id"], x["ts"], x["node"], x["level"], x["code"], json.dumps(x["fields"]), x["line"]) for x in rows])
        conn.commit()
    finally:
        conn.close()
    conf, pw = os.path.join(d, "pg_service.conf"), os.path.join(d, "pgpass")
    with open(conf, "w") as f:
        f.write(f"[fleet_read]\nhost=127.0.0.1\nport={port}\ndbname=events\nuser=fleet_ro\n")
    with open(os.open(pw, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
        f.write(f"127.0.0.1:{port}:events:fleet_ro:{ro}\n")
    return conf, pw


def t_real_db():
    """真的資料庫（臨時的 Postgres 容器，事件表照調度系統建的那一張：fields 是 jsonb、ts 帶時區；唯讀帳號照連線設定檔連；這台有 docker 與 postgres:17
    才跑，不下載）：同一批紀錄，真的查詢跟假的讀法（evals/fake_events.py；其他測試都用它）挑的一模一樣——照條件讀的 200 種組合（代碼、對象、欄位、欄位=值、
    原文的字（% 與 _ 照字面）、那一筆之前、往後讀、讀滿一批接著讀；時間一樣的、補寫的照時間排）、欄位出現過的值（照字碼排，跟資料庫的語系無關）、
    那一號以前的最後一筆、event_log 的輸出與收據"""
    if not shutil.which("docker") or _docker("image", "inspect", PG_IMAGE).returncode != 0:
        raise Skip(f"這台沒有 docker 或映像 {PG_IMAGE}（不下載）")
    m = _module()
    d, keep, env = _services(), m.ac.SKILLS_DIR, {k: os.environ.get(k) for k in ("PGSERVICEFILE", "PGPASSFILE", "PGCONNECT_TIMEOUT", "PGOPTIONS")}
    rows = _db_rows()
    conn = None
    try:
        os.environ["PGSERVICEFILE"], os.environ["PGPASSFILE"] = _pg_up(d, rows)
        m.ac.SKILLS_DIR = d
        cfg, _path, bad = m.service("fleet_mgr")
        assert bad is None, bad
        conn = m.connect(cfg)
        real, fake = m.Reader(conn, cfg), _Reader(rows)
        with conn.cursor() as cur:
            cur.execute("SELECT current_user, current_setting('default_transaction_read_only')")
            assert cur.fetchone() == ("fleet_ro", "on")
        paged = 0
        for q in _queries(rows):
            a, b = real.select(**q), fake.select(**q)
            assert len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b)), (q, [x["id"] for x in a][:30], [x["id"] for x in b][:30])
            paged += len(a) > 200
        assert paged >= 3, ("要有讀滿一批 200 筆、接著讀的", paged)
        for fields in (["car"], ["car", "cars"], ["text"], ["why", "nope"]):
            assert real.values(fields) == fake_events.values(rows, fields), (fields, real.values(fields))
        assert real.values(["car"])[:2] == ["C2", "a_c"], ("照字碼排：大寫在前、底線在小寫前", real.values(["car"]))
        for ident in (0, 1, 49, 50, 51, 137, 520, 999):
            a, b = real.upto(ident), fake.upto(ident)
            assert (a is None and b is None) or (a["id"] == b["id"] and datetime.fromisoformat(a["ts"]) == datetime.fromisoformat(b["ts"])), (ident, a, b)
        for argv in (["fleet_mgr"], ["fleet_mgr", "c7"], ["fleet_mgr", "C2", "--fields", "car"], ["fleet_mgr", "c9", "--code", "FLT_PLAN,FLT_GO", "--last", "200"],
                     ["fleet_mgr", "--upto", "137", "--last", "30"], ["fleet_mgr", "a_c", "--last", "5"], ["fleet_mgr", "--code", "FLT_NOTE", "--last", "7"],
                     ["fleet_mgr", "nobody"]):
            assert _run(m, argv, real) == _run(m, argv, fake), argv
    finally:
        if conn is not None:
            conn.close()
        _docker("rm", "-f", PG_NAME)
        m.ac.SKILLS_DIR = keep
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(d, ignore_errors=True)

