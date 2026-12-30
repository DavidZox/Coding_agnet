"""讀服務的事件資料庫（docs/調度系統資訊統整規劃書.md 第 3 步的「讀」、12.1 第 2 點、12.5〈讀事件〉）：照編號往後讀，不漏、不重複。

系統的部分只寫在讀法檔（skills_system/<領域>/<服務>.service.json 的 events_db）：連線設定檔裡的名稱（libpq 的 service；位址、帳號在
~/.pg_service.conf，密碼在 ~/.pgpass，程式與對話裡都沒有密碼）、讀哪一個 view、標準的七欄（COLUMNS）各叫什麼、往前看多久（window_h）。
這裡是通用的骨架：
- 查詢只照讀法檔組：名稱照讀法檔、檢查過再加上引號，值一律用參數帶；沒有收別人給的查詢的入口。每次都帶時間範圍與筆數上限
  （時間範圍用資料庫自己的時鐘；往前看的要放得下資料庫斷線後補寫的、時間比較舊的紀錄）；只有 upto 照編號往回找一筆、不帶時間範圍（見那裡）。
- 連線一律唯讀（帳號本身也該是唯讀的，這裡多一層）。
- 讀到的每一筆換成標準的樣子：{id, ts（ISO 8601，帶時區）, node, level, code, fields, line}；flowcards.walk 照這個走。
- 照條件讀（select：代碼、對象、欄位=值、原文的字、那一筆之前或之後）是技能 event_log 與排查手冊共用的；給人與 AI 看的一行照 line 寫，出處是「編號 N」（ref）。
- 編號是寫進去的順序；不同程式幾乎同時記的幾筆，時間可能跟編號差幾微秒：要照時間走的用 ordered 排。
"""
import json
import os
import re
from datetime import datetime, timedelta

from ..common.config import EVENT_READ_ROWS

COLUMNS = ("id", "ts", "node", "level", "code", "fields", "line")    # 標準的七欄：編號、時間、哪個程式、等級、代碼、欄位、原文
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")


def _quote(name):
    """一個名稱（可以是 schema.名稱）→ 加上引號的寫法；不合格的回 None。"""
    parts = str(name or "").split(".")
    if not 1 <= len(parts) <= 2 or not all(_NAME.match(p) for p in parts):
        return None
    return ".".join(f'"{p}"' for p in parts)


def load(path):
    """讀法檔（<服務>.service.json）的 events_db → (讀法, [寫錯的地方])；沒有這一節回 (None, [])。
    讀法：{service, view, cols（標準欄名 → 加上引號的欄名）, window（timedelta）}。"""
    with open(path, encoding="utf-8") as f:
        spec = (json.load(f) or {}).get("events_db")
    if spec is None:
        return None, []
    problems = []
    svc = spec.get("service") or {}
    service = os.environ.get(svc.get("env") or "") or svc.get("default") or ""
    if not service:
        problems.append("service 要寫 env 或 default（連線設定檔裡的名稱）")
    view = _quote(spec.get("view"))
    if view is None:
        problems.append(f"view「{spec.get('view')}」不是合格的名稱（英文、數字、底線，可以寫 schema.名稱）")
    given = spec.get("columns") or {}
    cols = {k: _quote(given.get(k)) for k in COLUMNS}
    problems += [f"columns 少了 {k}" if not given.get(k) else f"columns 的 {k}「{given[k]}」不是合格的名稱"
                 for k in COLUMNS if cols[k] is None or "." in str(given.get(k))]
    problems += [f"columns 多了 {k}（只認 {'、'.join(COLUMNS)}）" for k in given if k not in COLUMNS]
    window = spec.get("window_h")
    if not isinstance(window, (int, float)) or isinstance(window, bool) or window <= 0:
        problems.append("window_h 要是大於 0 的數字（往前看幾小時）")
    if problems:
        return None, problems
    return {"service": service, "view": view, "cols": cols, "window": timedelta(hours=window)}, []


def connect(cfg, **limits):
    """照連線設定檔裡的名稱連（libpq：PGSERVICEFILE、PGPASSFILE 可以指到別的檔），唯讀、自動 commit（每個查詢一個交易，看得到最新寫進去的）。
    limits：libpq 的連線參數（例：connect_timeout、options），不能等太久的時候給。"""
    import psycopg2
    conn = psycopg2.connect(f"service={cfg['service']}", **limits)
    conn.set_session(readonly=True, autocommit=True)
    return conn


def _select(cfg):
    return "SELECT " + ", ".join(cfg["cols"][k] for k in COLUMNS) + f" FROM {cfg['view']}"


def _ts(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _row(values):
    r = dict(zip(COLUMNS, values))
    r["ts"] = _ts(r["ts"])
    if isinstance(r["fields"], str):
        r["fields"] = json.loads(r["fields"] or "{}")
    r["fields"] = r["fields"] or {}
    return r


def _query(conn, sql, params):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def latest(conn, cfg):
    """現在最後一筆的編號（往前看的範圍裡沒有紀錄時是 0）：從這裡開始跟著讀，之前的不算。"""
    c = cfg["cols"]
    rows = _query(conn, f"SELECT max({c['id']}) FROM {cfg['view']} WHERE {c['ts']} >= now() - %s", (cfg["window"],))
    return int(rows[0][0] or 0) if rows else 0


def upto(conn, cfg, ident):
    """編號不大於 ident 的最後一筆 → {id, ts}（沒有是 None）：追蹤每次讀之前看讀到的那一筆還是不是原來那一筆（〈st4d〉：資料庫重建或還原過，
    那一號不在了、換成別的，或新的資料庫還沒長到那一號）。照主鍵往回找一筆，不帶時間範圍——帶了的話，很久沒有新紀錄時要從那一號一直往回掃。"""
    c = cfg["cols"]
    rows = _query(conn, f"SELECT {c['id']}, {c['ts']} FROM {cfg['view']} WHERE {c['id']} <= %s ORDER BY {c['id']} DESC LIMIT 1", (int(ident),))
    return {"id": int(rows[0][0]), "ts": _ts(rows[0][1])} if rows else None


def after(conn, cfg, last, rows=EVENT_READ_ROWS):
    """編號 last 之後的紀錄，照編號、最多 rows 筆 → [紀錄]。"""
    c = cfg["cols"]
    sql = f"{_select(cfg)} WHERE {c['id']} > %s AND {c['ts']} >= now() - %s ORDER BY {c['id']} LIMIT %s"
    return [_row(v) for v in _query(conn, sql, (int(last), cfg["window"], int(rows)))]


def catch_up(conn, cfg, last, rows=EVENT_READ_ROWS):
    """從編號 last 之後一直讀到沒有新的（每次最多 rows 筆，讀滿了接著再讀）→ ([紀錄], 最後一筆的編號)。"""
    got = []
    while True:
        batch = after(conn, cfg, last, rows)
        got += batch
        if batch:
            last = batch[-1]["id"]
        if len(batch) < rows:
            return got, last


def first(conn, cfg, pairs):
    """帶著某一組欄位的值（[(欄位, 值)]，哪一組都算）的第一筆的編號（沒有是 None）：追蹤已經開始的，從這一筆的前面往後讀（catch_up）。"""
    if not pairs:
        return None
    c = cfg["cols"]
    match = " OR ".join(f"{c['fields']} ->> %s = %s" for _ in pairs)
    rows = _query(conn, f"SELECT min({c['id']}) FROM {cfg['view']} WHERE {c['ts']} >= now() - %s AND ({match})",
                  (cfg["window"], *[str(x) for kv in pairs for x in kv]))
    return int(rows[0][0]) if rows and rows[0][0] is not None else None


def recent(conn, cfg, codes, rows=EVENT_READ_ROWS):
    """往前看的範圍裡某幾種代碼的紀錄全部，新的在前（每次最多 rows 筆，讀滿了接著往前讀）→ [紀錄]：追蹤對名字時看送了哪些、哪些已經結束
    （以前只看最近幾筆，之後又送出、做完的一多就對不到：使用者 2026-12-18 問「送出去一陣子還抓得到嗎」）。"""
    if not codes:
        return []
    c = cfg["cols"]
    got, before = [], None
    while True:
        older = f" AND {c['id']} < %s" if before is not None else ""
        sql = f"{_select(cfg)} WHERE {c['code']} = ANY(%s) AND {c['ts']} >= now() - %s{older} ORDER BY {c['id']} DESC LIMIT %s"
        params = (sorted(set(codes)), cfg["window"], *([before] if before is not None else []), int(rows))
        batch = [_row(v) for v in _query(conn, sql, params)]
        got += batch
        if len(batch) < rows:
            return got
        before = batch[-1]["id"]


def _esc(text):
    """一段字 → LIKE 裡照字面比的寫法（% _ \\ 不當萬用字元）。"""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _is(expr, args, value):
    """一個欄位的值是 value：一樣，或值是好幾個用「,」連起來、其中一個是它（例：robots=a,b 的 b；手冊的「欄位=值」也這樣對，playbook._hit）
    → (SQL, 參數)。expr：取那個欄位的值的寫法（args 是它要的參數；沒有這個欄位當成空的）。"""
    value = str(value)
    if "," in value:
        return f"{expr} = %s", [*args, value]
    return f"({expr} = %s OR ',' || {expr} || ',' LIKE %s)", [*args, value, *args, f"%,{_esc(value)},%"]


def select(conn, cfg, codes=(), who=None, fields=(), where=None, word=None, upto=None, after=None, minutes=None, last=EVENT_READ_ROWS):
    """往前看的範圍裡（minutes 有給：往前幾分鐘）每一個條件都對上的紀錄 → [紀錄]，舊→新。技能 event_log（skills_system/scripts/event_log_cmd.py）
    與排查手冊的每一步（agent_core/background/asked.py、domain_session/playbook.py、retrieval/datamap.py）都照它讀。
    codes：代碼是其中一種；who：某一個欄位的值是它（fields 有給只看那幾個欄位，沒給看每一個欄位；值的對法見 _is）；where：{欄位: 值}，每一個都要對上；
    word：原文含這段字（照字面）；upto：{id, ts}——那一筆之前（含；編號與時間都不大於它）。after 沒給：照時間最後 last 筆（從新的往前讀，
    讀滿了接著往前讀）；after 給了：編號 after 之後、照編號最前面的 last 筆。"""
    c = cfg["cols"]
    value = f"COALESCE({c['fields']} ->> %s, '')"
    conds, params = [f"{c['ts']} >= now() - %s"], [timedelta(minutes=minutes) if minutes else cfg["window"]]
    if codes:
        conds.append(f"{c['code']} = ANY(%s)")
        params.append(sorted(set(codes)))
    if who is not None:
        parts = [_is(value, [f], who) for f in fields] if fields else [_is("kv.v", [], who)]
        sql = " OR ".join(p[0] for p in parts)
        conds.append(f"({sql})" if fields else f"EXISTS (SELECT 1 FROM jsonb_each_text({c['fields']}::jsonb) AS kv(k, v) WHERE {sql})")
        params += [x for p in parts for x in p[1]]
    for f, v in (where or {}).items():
        sql, args = _is(value, [f], v)
        conds.append(sql)
        params += args
    if word:
        conds.append(f"{c['line']} LIKE %s")
        params.append(f"%{_esc(word)}%")
    if upto:
        conds.append(f"{c['id']} <= %s AND {c['ts']} <= %s::timestamptz")
        params += [int(upto["id"]), upto["ts"]]
    head, got = f"{_select(cfg)} WHERE {' AND '.join(conds)}", []
    if after is not None:
        mark = int(after)
        while len(got) < last:
            n = min(EVENT_READ_ROWS, last - len(got))
            batch = [_row(v) for v in _query(conn, f"{head} AND {c['id']} > %s ORDER BY {c['id']} LIMIT %s", (*params, mark, n))]
            got += batch
            if len(batch) < n:
                break
            mark = batch[-1]["id"]
        return got
    key = None
    while len(got) < last:
        n = min(EVENT_READ_ROWS, last - len(got))
        older = f" AND ({c['ts']}, {c['id']}) < (%s::timestamptz, %s)" if key else ""
        batch = [_row(v) for v in _query(conn, f"{head}{older} ORDER BY {c['ts']} DESC, {c['id']} DESC LIMIT %s", (*params, *(key or ()), n))]
        got += batch
        if len(batch) < n:
            break
        key = (batch[-1]["ts"], batch[-1]["id"])
    return got[::-1]


def ref(row):
    """一筆紀錄的出處：「編號 N」（事件資料庫的編號；回答引用、要看它前後的紀錄都照它）。"""
    return f"編號 {row['id']}"


def line(row):
    """一筆紀錄 → 一行：「編號 N　時:分:秒.毫秒 [等級] 記的程式：原文」（本機的時間；原文的換行換成空格）。技能 event_log、排查手冊查到的行都這樣寫。"""
    t = datetime.fromisoformat(row["ts"]).astimezone()
    msg = " ".join(str(row.get("line") or "").splitlines())
    return f"{ref(row)}　{t:%H:%M:%S}.{t.microsecond // 1000:03d} [{str(row.get('level') or 'info').upper()}] {row.get('node') or 'unknown'}：{msg}"


def values(conn, cfg, fields, rows=EVENT_READ_ROWS):
    """往前看的範圍裡這幾個欄位出現過的值（不重複、照字碼排——各地的資料庫語系不同也一樣，最多 rows 個）：人問的對象找不到時列出有哪些（asked.py）。"""
    if not fields:
        return []
    c = cfg["cols"]
    parts = " UNION ".join(f"SELECT ({c['fields']} ->> %s) COLLATE \"C\" AS v FROM {cfg['view']} WHERE {c['ts']} >= now() - %s" for _ in fields)
    params = tuple(x for f in fields for x in (f, cfg["window"])) + (int(rows),)
    return [r[0] for r in _query(conn, f"SELECT DISTINCT v FROM ({parts}) AS x WHERE v IS NOT NULL ORDER BY v LIMIT %s", params)]


def ordered(rows):
    """照時間排，時間一樣照編號（編號是寫進去的順序，不同程式幾乎同時記的可能差幾微秒）。"""
    return sorted(rows, key=lambda r: (datetime.fromisoformat(r["ts"]), r.get("id") or 0))
