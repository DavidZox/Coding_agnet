"""event_log：讀一個服務的事件紀錄（事件資料庫；框架討論紀錄第一百二十四次之十二〈3b〉）——對象、代碼、往前多久、最多幾筆由參數給，程式照說明檔
（<服務>.service.json 的 events_db）組查詢（agent_core/retrieval/eventdb.py 的 select），一筆一行（編號、時間、記的程式、原文；照時間，舊→新），
後面附讀到的代碼在字典裡的意思（說明檔 track 一節寫的字典；沒有字典的服務不附、代碼也不核對）。只讀：資料庫的連線唯讀，不改系統。
排查手冊（handbook_check：agent_core/background/asked.py、domain_session/playbook.py、retrieval/datamap.py）每一步也照這裡讀（Reader），服務的檢查、
連線、讀不到時的說法也共用這裡的（service、connect、unreachable）。連線最多等 PGCONNECT_TIMEOUT 秒、每個查詢最多 STATEMENT_MS 毫秒（環境變數有設照環境變數）。
parse_args(argv) 是純函式；收據（_receipt_common）記服務、對象、代碼、讀到幾筆（rows）、最後一筆的編號（last_id；讀到 0 筆是 empty）。"""
import difflib
import json
import os
import sys
from datetime import datetime

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
import _api_common as ac  # noqa: E402  說明檔在哪裡（跟 api_query 同一個）
from _receipt_common import fail, main, result  # noqa: E402
from agent_core.retrieval import eventdb  # noqa: E402
from agent_core.common.config import EVENT_LOG_MAX, EVENT_LOG_ROWS  # noqa: E402

CONNECT_SEC = "10"
STATEMENT_MS = "10000"
USAGE = ("用法: scripts/event_log_cmd.py <服務> [對象] [--code 代碼,代碼] [--minutes 分鐘] [--last 筆數] [--fields 欄位,欄位] [--upto 編號]\n"
         "  服務：登記過、說明檔寫了事件資料庫讀法（events_db）的服務\n"
         "  對象：名稱或編號，照系統紀錄裡的寫法（任一個欄位的值是它就算；不給是全部）\n"
         "  --code：只讀這幾種代碼（字典裡的寫法）　--minutes：往前讀幾分鐘（不給照說明檔）\n"
         f"  --last：照時間列最後幾筆（不給 {EVENT_LOG_ROWS}，最多 {EVENT_LOG_MAX}）\n"
         "  --fields：對象只看這幾個欄位　--upto：讀到這一筆為止（含；事件的編號）")
_LISTS = {"--code": "codes", "--fields": "fields"}
_NUMBERS = {"--minutes": "minutes", "--last": "last", "--upto": "upto"}


def parse_args(argv):
    """純函式（只解析，不連線）：回傳 ({"service", "who", "codes", "fields", "minutes", "last", "upto"}, error)。"""
    out = {"service": None, "who": None, "codes": [], "fields": [], "minutes": None, "last": EVENT_LOG_ROWS, "upto": None}
    pos, k = [], 0
    while k < len(argv):
        a = argv[k]
        if not a.startswith("--"):
            pos.append(a)
            k += 1
            continue
        if a not in _LISTS and a not in _NUMBERS:
            return None, f"[ERROR] 不認得的選項 {a}。\n{USAGE}"
        v = argv[k + 1].strip() if k + 1 < len(argv) else ""
        if not v or v.startswith("--"):
            return None, f"[ERROR] {a} 後面要接值。\n{USAGE}"
        if a in _LISTS:
            out[_LISTS[a]] = list(dict.fromkeys(x.strip() for x in v.split(",") if x.strip()))
        elif not v.isdigit() or int(v) < 1:
            return None, f"[ERROR] {a} 要是正整數（收到「{v}」）。\n{USAGE}"
        elif a == "--last" and int(v) > EVENT_LOG_MAX:
            return None, f"[ERROR] --last 最多 {EVENT_LOG_MAX} 筆（收到 {v}）。下一步：少列一點，或加對象、代碼縮小範圍。\n{USAGE}"
        else:
            out[_NUMBERS[a]] = int(v)
        k += 2
    if not pos or not pos[0].strip():
        return None, f"[ERROR] 要給服務。\n{USAGE}"
    if len(pos) > 2:
        return None, f"[ERROR] 最多兩個參數：服務與對象（收到 {len(pos)} 個；名字裡有空白時整個用引號包起來）。\n{USAGE}"
    if len(pos) == 2 and not pos[1].strip():
        return None, f"[ERROR] 對象是空的。\n{USAGE}"
    out["service"], out["who"] = pos[0].strip(), (pos[1].strip() if len(pos) == 2 else None)
    if out["fields"] and out["who"] is None:
        return None, f"[ERROR] --fields 要跟對象一起給（對象只看這幾個欄位）。\n{USAGE}"
    return out, None


def _with_db():
    """說明檔寫了事件資料庫讀法的服務（名稱）。"""
    names = []
    for name, path in ac.service_files().items():
        try:
            with open(path, encoding="utf-8") as f:
                if "events_db" in (json.load(f) or {}):
                    names.append(name)
        except (OSError, ValueError):
            continue
    return names


def service(name):
    """服務的名稱 → (讀法, 說明檔的路徑, None)；沒有登記、沒有讀法、讀法寫錯 → (None, None, (給模型的 [ERROR], 錯誤的種類))。"""
    path = ac.service_files().get(name)
    cfg, problems = eventdb.load(path) if path else (None, [])
    if cfg is not None:
        return cfg, path, None
    why = (f"說明檔的事件資料庫讀法寫錯了：{'；'.join(problems)}" if problems else
           "說明檔沒有事件資料庫的讀法（events_db）" if path else "沒有登記這個服務")
    return None, None, (f"[ERROR] 「{name}」{why}；寫了讀法的服務：{'、'.join(_with_db()) or '（沒有）'}。"
                        f"下一步：照上面的名稱再查；都沒有時用 api_query 讀這個服務現在的狀態。", "env" if problems else "args")


def connect(cfg):
    """照讀法連資料庫（唯讀）；連線與每個查詢都有時間上限（環境變數有設照環境變數）。"""
    os.environ.setdefault("PGCONNECT_TIMEOUT", CONNECT_SEC)
    os.environ.setdefault("PGOPTIONS", f"-c statement_timeout={STATEMENT_MS}")
    return eventdb.connect(cfg)


def unreachable(name, e):
    """連不上、查詢出錯 → 一行 [ERROR]：照原因說、下一步。"""
    msg = " ".join(str(e).split())[:300]
    return (f"[ERROR] 讀不到「{name}」的事件資料庫：{type(e).__name__}: {msg}。下一步：把這個原因照實告訴使用者"
            f"（資料庫沒開、連線設定或帳號不對）；要看現在的狀態先用 api_query {name}。")


class Reader:
    """讀服務的事件資料庫（eventdb）給這個技能與排查手冊：select（照條件讀，eventdb.select）、upto（編號不大於它的最後一筆 {id, ts}）、
    values（欄位出現過的值）、window_h（往前看幾小時）。"""

    def __init__(self, conn, cfg):
        self.conn, self.cfg = conn, cfg
        self.window_h = cfg["window"].total_seconds() / 3600

    def select(self, **kw):
        return eventdb.select(self.conn, self.cfg, **kw)

    def upto(self, ident):
        return eventdb.upto(self.conn, self.cfg, ident)

    def values(self, fields):
        return eventdb.values(self.conn, self.cfg, fields)


def dictionary(path):
    """說明檔 track 一節寫的字典裡每一種事件的意思 → {代碼: 意思}；沒有字典（或讀不到）是 None（代碼不核對、不附意思）。"""
    try:
        with open(path, encoding="utf-8") as f:
            name = ((json.load(f) or {}).get("track") or {}).get("dictionary")
        if not name:
            return None
        with open(os.path.join(os.path.dirname(path), str(name)), encoding="utf-8") as f:
            events = (json.load(f) or {}).get("events") or {}
    except (OSError, ValueError):
        return None
    return {c: " ".join(str((e or {}).get("meaning") or "").split()) for c, e in events.items()}


def _scope(p, hours, mark):
    """第一行括號裡的範圍：往前多久、到哪一筆為止、對象、代碼。"""
    parts = [f"往前 {p['minutes']} 分鐘" if p["minutes"] else f"往前 {hours:g} 小時"]
    parts += [f"到編號 {mark['id']} 為止"] if mark else []
    parts += [f"對象「{p['who']}」" + (f"（只看欄位 {'、'.join(p['fields'])}）" if p["fields"] else "")] if p["who"] else ["全部的對象"]
    parts += [f"代碼 {'、'.join(p['codes'])}"] if p["codes"] else []
    return "；".join(parts)


def execute(argv, reader=None):
    """reader 給測試換成假的讀法；沒給就照說明檔連資料庫。"""
    p, err = parse_args(argv)
    if err:
        return fail(err, "args")
    cfg, path, bad = service(p["service"])
    if bad:
        return fail(*bad)
    words = dictionary(path)
    unknown = [c for c in p["codes"] if words is not None and c not in words]
    if unknown:
        close = sorted({m for c in unknown for m in difflib.get_close_matches(c, list(words), n=5, cutoff=0.6)})
        return fail(f"[ERROR] 字典裡沒有 {'、'.join(unknown)} 這種代碼" + (f"（相近的：{'、'.join(close)}）" if close else "")
                    + "。下一步：照字典的寫法再讀；不知道是哪一種時不給 --code，先看對象記了哪些。", "args")
    conn = mark = None
    try:
        if reader is None:
            conn = connect(cfg)
            reader = Reader(conn, cfg)
        if p["upto"] is not None:
            mark = reader.upto(p["upto"])
            if mark is None:
                return fail(f"[ERROR] 「{p['service']}」的事件資料庫裡沒有編號 {p['upto']} 以前的紀錄。下一步：不給 --upto 讀最後幾筆，照讀到的編號再往前讀。", "args")
        rows = reader.select(codes=p["codes"], who=p["who"], fields=p["fields"], upto=mark, minutes=p["minutes"], last=p["last"])
    except Exception as e:      # noqa: BLE001  連不上、查詢出錯：照原因說
        return fail(unreachable(p["service"], e), "env")
    finally:
        if conn is not None:
            conn.close()
    head = f"[PASS] 「{p['service']}」的事件紀錄（{_scope(p, reader.window_h, mark)}）："
    fields = {k: v for k, v in (("who", p["who"]), ("codes", ",".join(p["codes"]))) if v}
    if not rows:
        result("empty", counts={"rows": 0}, service=p["service"], **fields)
        return (head + "讀到 0 筆。下一步：名字或代碼可能跟系統記的寫法不一樣（不給對象或代碼再讀一次，看系統記了哪些），或這段時間真的沒有；"
                "要更早的把 --minutes 放大。")
    full = len(rows) >= p["last"]
    text = [head + f"讀到 {len(rows)} 筆，照時間列（舊→新" + (f"；讀滿 {p['last']} 筆了，更早的沒有列，要看更早的加 --upto {rows[0]['id']}" if full else "") + "）"]
    text += [eventdb.line(r) for r in rows]
    seen = [c for c in dict.fromkeys(r["code"] for r in rows) if c and (words or {}).get(c)]
    if seen:
        text += ["## 讀到的代碼的意思（字典）"] + [f"- {c}：{words[c]}" for c in seen]
    zone = datetime.fromisoformat(rows[-1]["ts"]).astimezone().isoformat()[-6:]
    text += [f"（讀法：時間是本機的時間（{zone}）；「編號 N」是那一筆在事件資料庫的編號，要看某一筆之前的加 --upto 編號；原文照系統記的，沒寫的不要自己補）"]
    result("pass", counts={"rows": len(rows)}, service=p["service"], last_id=rows[-1]["id"], **fields)
    return "\n".join(text)


if __name__ == "__main__":
    main(execute, "event_log")
