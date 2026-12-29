"""api_query：讀任一個登記過的服務（唯讀：REST 只用 GET，加上 WebSocket 的推送）。

程式不寫任何一套系統的知識——那些寫在服務的說明檔（skills_system/<領域>/<服務>.service.json），程式照說明檔做；系統自己公開的 API 說明
（OpenAPI，FastAPI 預設的 /openapi.json）直接讀，知道有哪些端點。

  api_query                                     列出登記的服務
  api_query <服務>                              這個服務的查法（說明檔）、REST 的 GET 端點（系統自己的 API 說明）、推送與提醒
  api_query <服務> <查法> [對象] [--watch 秒] [--limit N]
                                                說明檔整理好的查法：一筆一行；帶對象（id 或名稱）只看相關的；--watch 看一段時間裡每一筆的變化
  api_query <服務> <路徑> [--select a.b] [--where 欄位=值,..] [--fields a,b] [--limit N]
                                                任一個 GET 端點（要在系統公開的 API 說明裡）：--select 選到裡面的清單或物件、--where 篩、
                                                --fields 只留這些欄位；清單一筆一行（JSON）

說明檔（JSON）：title、url {env, default, how}、openapi（API 說明的路徑，選填）、paths（沒有 API 說明時可以查的路徑，選填）、
streams {路徑: 說明}、poll_sec（--watch 讀 REST 的間隔秒數）、notes [提醒]、names {表: {get, rows, key, name}}（id 換名稱）、
views {查法: {label, desc, sections｜get 或 stream, rows, key, keep, sort, limit, tail, events, ready, age, stamp, join, lookup, fields,
count, match, state, note}}。
- rows：清單在回應的哪裡（a.b）；好幾份時每一筆加上 _in（哪一份）；物件時每一筆加上 _key（它的鍵）；不是物件的值放在 _value。
- join {名稱: {from, on, by}}：在 from（一份或好幾份清單）找 on 等於這一筆 by 的那一筆，掛在「名稱」底下（另一份清單裡相關的那一筆）。
- lookup {名稱: {from, key, value}}：對照表（清單的每個值換成另一個欄位，each 用）。
- keep：這幾個欄位都是空的就不列；sort：欄位（-欄位＝大的在前，欄位=值＝那個值在前）；tail N：每一份只取最後 N 筆；
  events：這是事件（--watch 列期間新增的）；ready {field, text, stop}：field 是空的時寫 text（stop＝不列）；age、stamp：回應裡資料的
  新舊（秒）與現在的時間（相對時間用它）。
- 欄位（fields）：path、label、title（--watch 寫變化時的名稱，沒寫用 label 或路徑）、codes（值換字，true／false 也可以）、show_code、name（名稱表，a->b 兩邊都換）、with_id、unit（值的單位，例：%；這裡不寫出來，定期檢查用說的設時對
  數字的單位）、ago（時間戳 → 幾秒前）、each＋each_or（清單的每一個查對照：先寫對到的、原來的值放括號——一長串編號放前面，要找的那個字會被看漏）、numbered、sep、max、minus（清單拿掉另一個欄位的值）、or（空的時候寫什麼）、
  empty（也當成空的值）、if（另一個欄位有值、或 欄位=值 時才寫）。空的（None、""、[]、{}）不寫；true 只寫 label，false 不寫（codes 有寫除外）。
- match：帶對象時比對的欄位（清單裡有它也算）；a>對照＝先查對照、a^＝以它開頭（後面不是英數字）、a~＝含它。對象是名稱表裡的名稱時
  也比對它的 id。這個查法裡一筆都沒有時，到同一個服務的其他查法找（只認整個值或開頭，a~ 不算），有的寫出來、下一步照那個查法查
  （_elsewhere，最多列 ELSEWHERE_MAX 個）。state：--watch 記哪些欄位的變化（沒寫就是全部、相對時間除外）。
- note：這個查法的結果怎麼讀（系統的寫法的意思、什麼不在這裡），有資料時印在那一段後面，寫成「（讀法：…）」（_results_common.NOTE_MARK：
  結果太長整理成重點時照原文保留）。
parse_args(argv) 是純函式。收據（_receipt_common）：查法記幾筆、有沒有沒列出的（truncated）；--watch 記讀了幾次、新增幾則事件、提早中斷（truncated）；
路徑記幾筆（篩過的、原本的、列出的）或欄位數；服務的清單與說明記幾個。這支自己寫的 [ERROR] 都是參數錯（服務、查法、對象、路徑、欄位對不上）；
連不上、服務回錯、逾時的是共用層的錯誤，帶自己的種類（_api_common）。
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _api_common as ac   # noqa: E402
import _results_common as rc   # noqa: E402
from _receipt_common import ToolError, fail, main, result   # noqa: E402
from _ros2_data_common import state_features, trim_changes   # noqa: E402

VIEW_ROWS = 50              # 查法沒寫 limit 時最多列幾筆
ELSEWHERE_MAX = 3           # 對象在這個查法裡找不到、在別的查法裡有時，最多列幾個查法
API_LIMIT, API_LIMIT_MAX = 30, 200
WHERE_VALUES = 12           # --where 篩不到時，每個欄位列出幾種值
LIST_UNCHANGED = 12         # --watch 沒變的列幾個
LIST_CHANGES = 24           # --watch 每一筆最多列幾次變化（前一半與後一半）
LIST_NEW_EVENTS = 40        # --watch 列期間新增事件的上限（最後 N 則）
DESC_CHARS = 100
GONE = "（不在清單）"

USAGE = (
    "用法: scripts/api_query_cmd.py                                   列出登記的服務\n"
    "      scripts/api_query_cmd.py <服務>                            這個服務的查法、GET 端點、推送與提醒\n"
    "      scripts/api_query_cmd.py <服務> <查法> [對象] [--watch 秒] [--limit N]\n"
    "      scripts/api_query_cmd.py <服務> <路徑> [--select a.b] [--where 欄位=值[,欄位=值]] [--fields a,b] [--limit N]\n"
    f"  共通：--url 位址（預設照服務的說明檔）。--watch 1～{ac.MAX_WATCH_SECONDS} 秒；路徑以 / 開頭、只讀（GET）。"
)


def parse_args(argv):
    """純函式：回傳 ({service、query、target、watch、limit、select、where、fields、url}, error)。"""
    pos, opts, err = ac.parse_cli(argv, values={"--watch": f"秒數（1～{ac.MAX_WATCH_SECONDS}）", "--limit": f"最多列幾筆（1～{API_LIMIT_MAX}）",
                                                "--select": "欄位的路徑（例如 nodes）", "--where": "篩選（欄位=值，好幾個用逗號）",
                                                "--fields": "要留的欄位（逗號分隔）", "--url": "服務的位址（例如 http://localhost:8020）"},
                                  usage=USAGE)
    if err:
        return None, err
    out = {"service": None, "query": None, "target": None, "watch": None, "limit": None, "select": None, "where": [],
           "fields": [], "url": opts.get("--url")}
    if len(pos) > 3:
        return None, f"[ERROR] 參數太多（{' '.join(pos)}）：最多三個——服務、查法或路徑、對象。\n{USAGE}"
    out["service"], out["query"], out["target"] = (pos + [None, None, None])[:3]
    query = out["query"]
    is_path = bool(query) and query.startswith("/")
    shaping = [o for o in ("--select", "--where", "--fields") if o in opts]
    if not out["service"] and opts:
        return None, f"[ERROR] 先寫服務的名稱（不帶參數列出登記的服務）。\n{USAGE}"
    if not query and (shaping or "--watch" in opts or "--limit" in opts):
        return None, f"[ERROR] {'、'.join(shaping + [o for o in ('--watch', '--limit') if o in opts])} 要接在查法或路徑後面。\n{USAGE}"
    if is_path and out["target"]:
        return None, f"[ERROR] 路徑的查詢不帶對象（{out['target']}）：要篩就用 --where 欄位=值。\n{USAGE}"
    if is_path and "--watch" in opts:
        return None, f"[ERROR] --watch 只能用在查法（查法寫了每一筆的 key，才分得出誰變了）。\n{USAGE}"
    if query and not is_path and shaping:
        return None, f"[ERROR] {'、'.join(shaping)} 只能用在路徑的查詢（/…）；查法的欄位已經整理好，要別的欄位就查它的路徑。\n{USAGE}"
    if "--watch" in opts:
        out["watch"], err = ac.parse_seconds(opts["--watch"], "--watch")
        if err:
            return None, err
    if "--limit" in opts:
        try:
            out["limit"] = int(str(opts["--limit"]).strip())
        except ValueError:
            out["limit"] = 0
        if not 1 <= out["limit"] <= API_LIMIT_MAX:
            return None, f"[ERROR] --limit 要是 1～{API_LIMIT_MAX} 的整數，收到 {opts['--limit']!r}。"
    for cond in [c.strip() for c in str(opts.get("--where") or "").split(",") if c.strip()]:
        key, eq, value = cond.partition("=")
        if not eq or not key.strip():
            return None, f"[ERROR] --where 要寫成 欄位=值（好幾個用逗號），收到 {cond!r}。\n{USAGE}"
        out["where"].append((key.strip(), value.strip()))
    out["fields"] = [f.strip() for f in str(opts.get("--fields") or "").split(",") if f.strip()]
    if "--select" in opts:
        out["select"] = str(opts["--select"]).strip()
    return out, None


# ---------------------------------------------------------------- 取值與比對
def get_path(obj, path):
    """a.b.0 這種路徑的值（清單用數字）；沒有回 None。"""
    cur = obj
    for part in str(path).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def is_empty(value, extra=()):
    return value is None or value == "" or value == [] or value == {} or (isinstance(value, str) and value in extra)


def as_text(value):
    """--where 比對與列值用的寫法：字串照原樣，其他照 JSON（true、false、null、數字）。"""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _holds(row, cond):
    """if 的條件：「欄位」＝有值（不是 false），「欄位=值」＝等於那個值。"""
    path, eq, want = cond.partition("=")
    value = get_path(row, path)
    if eq:
        return as_text(value) == want
    return not is_empty(value) and value is not False


def _as_rows(src, name=None):
    if isinstance(src, dict):
        return [dict(v, _key=k) if isinstance(v, dict) else {"_key": k, "_value": v} for k, v in src.items()]
    if isinstance(src, list):
        return [dict(x, **({"_in": name} if name else {})) if isinstance(x, dict) else {"_value": x, **({"_in": name} if name else {})}
                for x in src]
    return []


def view_rows(view, data):
    """照查法的 rows、join、keep、sort 取出每一筆（還沒照對象篩）。"""
    paths = view["rows"] if isinstance(view["rows"], list) else [view["rows"]]
    rows = []
    for p in paths:
        items = _as_rows(get_path(data, p), p if len(paths) > 1 else None)
        if view.get("tail"):
            items = items[-int(view["tail"]):]
        rows += items
    for name, j in (view.get("join") or {}).items():
        index = {}
        for src in (j["from"] if isinstance(j["from"], list) else [j["from"]]):
            for it in _as_rows(get_path(data, src), src):
                key = it.get(j["on"])
                if not is_empty(key) and str(key) not in index:
                    index[str(key)] = it
        for r in rows:
            by = get_path(r, j["by"])
            r[name] = None if is_empty(by) else index.get(str(by))
    if view.get("keep"):
        rows = [r for r in rows if any(not is_empty(get_path(r, k)) for k in view["keep"])]
    for rule in reversed(view.get("sort") or []):
        path, eq, want = rule.lstrip("-").partition("=")
        if eq:
            rows.sort(key=lambda r: as_text(get_path(r, path)) != want)
        else:
            present = [r for r in rows if isinstance(get_path(r, path), (int, float))]
            rest = [r for r in rows if not isinstance(get_path(r, path), (int, float))]
            rows = sorted(present, key=lambda r: get_path(r, path), reverse=rule.startswith("-")) + rest
    return rows


def lookups(view, data):
    out = {}
    for name, lk in (view.get("lookup") or {}).items():
        out[name] = {str(it.get(lk["key"])): it.get(lk["value"]) for it in _as_rows(get_path(data, lk["from"])) if not is_empty(it.get(lk["key"]))}
    return out


def row_matches(view, row, cands, lk):
    for m in view.get("match") or []:
        mode = "prefix" if m.endswith("^") else "contains" if m.endswith("~") else "eq"
        path, _, look = m.rstrip("^~").partition(">")
        value = get_path(row, path)
        values = value if isinstance(value, list) else [value]
        if look:
            values = [lk.get(look, {}).get(str(x)) for x in values]
        for x in values:
            if is_empty(x):
                continue
            s = str(x)
            if mode == "eq" and s in cands:
                return True
            if mode == "prefix" and any(re.match(re.escape(c) + r"(?![A-Za-z0-9_])", s) for c in cands):
                return True
            if mode == "contains" and any(c in s for c in cands):
                return True
    return False


# ---------------------------------------------------------------- 一次執行：讀過的回應、名稱表
class Ctx:
    def __init__(self, svc, base):
        self.svc, self.base, self.spec = svc, base, svc.spec
        self.cache, self.tables, self.notes, self.api = {}, {}, [], None

    def fetch(self, view):
        """查法的資料（REST 的 GET 或推送的一幀）→ (data, error)；同一個來源一次執行只讀一次。"""
        src = ("get", view["get"]) if view.get("get") else ("stream", view["stream"])
        if src not in self.cache:
            if src[0] == "get":
                _, data, err = ac.http_get_json(self.svc, self.base, src[1])
            else:
                data, err = ac.ws_first(self.svc, self.base, src[1])
            if err:
                return None, err
            self.cache[src] = data
        return self.cache[src], None

    def table(self, name):
        """名稱表 {id: 名稱}；讀不到時是空的，輸出最後註明一次。"""
        if name not in self.tables:
            t = (self.spec.get("names") or {}).get(name) or {}
            data, err = self.fetch({"get": t.get("get")})
            if err:
                self.notes.append(f"名稱表 {name} 讀不到（{err.splitlines()[0][:120]}）：只寫 id")
                self.tables[name] = {}
            else:
                self.tables[name] = {str(r.get(t["key"])): (r.get(t["name"]) or "").strip() for r in _as_rows(get_path(data, t["rows"]))
                                     if not is_empty(r.get(t["key"]))}
        return self.tables[name]

    def name_of(self, tables, value, with_id=False):
        tables = [tables] if isinstance(tables, str) else list(tables)
        s = str(value)
        if "->" in s:
            a, b = s.split("->", 1)
            return f"{self.name_of(tables, a)}→{self.name_of(tables, b)}"
        for t in tables:
            table = self.table(t)
            if s in table:
                if table[s]:
                    return f"{table[s]}（id {s}）" if with_id else table[s]
                return f"id {s}"
        return s

    def candidates(self, target):
        """對象，加上名稱表裡叫這個名稱的 id。"""
        out = {target}
        for t in self.spec.get("names") or {}:
            out |= {k for k, v in self.table(t).items() if v == target}
        return out

    def openapi_gets(self):
        """系統自己公開的 API 說明（OpenAPI）裡回 JSON 的 GET 端點：([(路徑, 說明)], 讀不到的原因)。"""
        if self.api is None:
            path = self.spec.get("openapi")
            if not path:
                self.api = ([], "說明檔沒有寫 openapi")
            else:
                _, data, err = ac.http_get_json(self.svc, self.base, path)
                if err:
                    self.api = ([], f"讀不到 {path}：{err.splitlines()[0][:120]}")
                else:
                    eps = []
                    for p, ops in ((data or {}).get("paths") or {}).items():
                        op = ops.get("get") if isinstance(ops, dict) else None
                        if not isinstance(op, dict):
                            continue
                        content = ((op.get("responses") or {}).get("200") or {}).get("content")
                        if isinstance(content, dict) and content and "application/json" not in content:
                            continue                                 # 網頁、圖檔：不是 JSON
                        desc = (op.get("description") or op.get("summary") or "").strip().splitlines()
                        eps.append((p, ac.clip(desc[0] if desc else "", DESC_CHARS)))
                    self.api = (eps, "" if eps else f"{path} 裡沒有 GET 的端點")
        return self.api


# ---------------------------------------------------------------- 一筆一行
def _scalar(field, x, ctx, now):
    if field.get("ago"):
        try:
            return f"{max(0.0, now - float(x)):.0f} 秒前"
        except (TypeError, ValueError):
            return str(x)
    if field.get("name"):
        return ctx.name_of(field["name"], x, field.get("with_id"))
    text = (field.get("codes") or {}).get(as_text(x))
    if text:
        return f"{text}（{x}）" if field.get("show_code") else text
    if isinstance(x, (dict, list)):
        return json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    return f"{x:g}" if isinstance(x, float) else str(x)


def field_text(field, row, ctx, lk, now):
    """一個欄位的值（不含 label）：不寫的回 None；true 而且 codes 沒寫時回 ""（只寫 label）。"""
    if field.get("if") and not _holds(row, field["if"]):
        return None
    value = get_path(row, field["path"])
    if isinstance(value, list) and field.get("minus"):
        drop = get_path(row, field["minus"])
        value = [x for x in value if x != drop]
    if is_empty(value, field.get("empty") or ()):
        return field.get("or")
    if isinstance(value, bool):
        text = (field.get("codes") or {}).get(as_text(value))
        return text if text else ("" if value else None)
    if not isinstance(value, list):
        return _scalar(field, value, ctx, now)
    texts = [_scalar(field, x, ctx, now) for x in value]
    if field.get("each"):
        table = lk.get(field["each"], {})
        texts = [f"{table.get(str(x)) or field.get('each_or', '—')}（{t}）" for t, x in zip(texts, value)]
    if field.get("numbered"):
        texts = [f"{i}. {t}" for i, t in enumerate(texts, 1)]
    most = field.get("max")
    if most and len(texts) > most:
        head, tail = most // 2, most - most // 2 - 1
        texts = texts[:head] + [f"…（中間 {len(texts) - head - tail} 個，共 {len(texts)} 個）"] + texts[-tail:]
    return field.get("sep", "、").join(texts)


def render_field(field, row, ctx, lk, now):
    """一個欄位的字（label＋值）；不寫的回 None。"""
    text = field_text(field, row, ctx, lk, now)
    if text is None:
        return None
    label = field.get("label") or ""
    return f"{label} {text}".strip() if text else (label or None)


def key_text(view, row, ctx):
    key = view.get("key")
    if not key:
        return ""
    value = get_path(row, key["path"])
    if is_empty(value):
        return "?"
    return ctx.name_of(key["name"], value, key.get("with_id")) if key.get("name") else str(value)


def render_row(view, row, ctx, lk, now):
    parts = [t for t in (render_field(f, row, ctx, lk, now) for f in view.get("fields") or []) if t]
    head = key_text(view, row, ctx)
    return f"- {head}：" + "｜".join(parts) if head else "- " + "｜".join(parts)


def _field(view, path):
    return next((f for f in view.get("fields") or [] if f["path"] == path), {"path": path})


def state_fields(view, row, ctx, lk, now):
    """--watch 記的狀態：state 的每個欄位（沒寫就是全部、相對時間除外）→ {名稱: 值}；名稱是 title、label 或路徑，空的寫 —。"""
    out = {}
    for path in view.get("state") or [f["path"] for f in view.get("fields") or [] if not f.get("ago")]:
        field = _field(view, path)
        text = field_text(field, row, ctx, lk, now)
        out[field.get("title") or field.get("label") or path] = "—" if text is None else (text or "是")
    return out


def count_text(view, rows, ctx, now):
    path = view.get("count")
    if not path:
        return ""
    field = dict(_field(view, path), show_code=False, label="", **{"or": "沒有資料"})
    field.pop("if", None)
    counts = {}
    for r in rows:
        text = render_field(field, r, ctx, {}, now) or "沒有資料"
        counts[text] = counts.get(text, 0) + 1
    return "、".join(f"{k} {n}" for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


# ---------------------------------------------------------------- 查法
def _sections(ctx, name):
    views = ctx.spec["views"]
    return [(s, views[s]) for s in views[name]["sections"]] if "sections" in views[name] else [(name, views[name])]


def _read(ctx, sections):
    """每個段落讀資料、取出每一筆；回傳 (段落的清單, error)。ready 不成立而且要停的，error 是 [PASS] 的說明。"""
    parts = []
    for name, v in sections:
        data, err = ctx.fetch(v)
        if err:
            return None, err
        warn = ""
        ready = v.get("ready")
        if ready and not get_path(data, ready["field"]):          # 空的、0、false 都算還沒好
            if ready.get("stop", True):
                result("empty", service=ctx.svc.name, ready=ready["text"])
                return None, f"[PASS] {ctx.svc.title}：{ready['text']}"
            warn = ready["text"]
        stamp = get_path(data, v["stamp"]) if v.get("stamp") else None
        parts.append({"name": name, "view": v, "rows": view_rows(v, data), "lk": lookups(v, data), "warn": warn,
                      "now": float(stamp) if isinstance(stamp, (int, float)) else time.time(),
                      "age": get_path(data, v["age"]) if v.get("age") else None})
    return parts, None


def _filter(ctx, parts, target, name=None):
    """只留跟對象相關的；一筆都沒有時回 error（附相近的）。帶 name（這一次的查法）時另外到同一個服務的其他查法找，找到了下一步寫那個查法
    （_elsewhere；把工作包當成機器人查的，設計筆記 2.146）。"""
    cands = ctx.candidates(target)
    pool = set()
    for part in parts:
        v = part["view"]
        for r in part["rows"]:
            for m in ([v["key"]["path"]] if v.get("key") else []) + [x.rstrip("^~").partition(">")[0] for x in v.get("match") or []]:
                value = get_path(r, m)
                pool |= {str(x) for x in (value if isinstance(value, list) else [value]) if not is_empty(x) and not isinstance(x, (dict, list))}
        part["rows"] = [r for r in part["rows"] if row_matches(v, r, cands, part["lk"])]
    if any(part["rows"] for part in parts):
        return None
    names = {n for t in ctx.spec.get("names") or {} for n in ctx.table(t).values() if n}
    close = ac.close_matches(target, pool | names)
    labels = "、".join(p["view"].get("label") or p["name"] for p in parts)
    head = f"[ERROR] {ctx.svc.title} 的{labels}裡沒有跟「{target}」相關的" + (f"（相近的：{'、'.join(close)}）" if close else "")
    found = _elsewhere(ctx, name, target) if name else []
    if found:
        return (head + "；" + "、".join(label for _, label in found[:ELSEWHERE_MAX]) + f"裡有。下一步：api_query {ctx.svc.name} {found[0][0]} {target}")
    return head + f"。下一步：確認 id 或名稱（不帶對象看全部）；名稱與 id 的對照可以查 api_query {ctx.svc.name} 的端點。"


def _elsewhere(ctx, name, target):
    """對象在這個查法裡找不到時，同一個服務的其他查法裡有沒有：[(查法, 標籤)]，照說明檔的順序。只看能帶對象的單一查法，只認整個值或開頭
    （內文含有的「~」不算：名稱的一部分會對到別的東西）；同一個來源一次執行只讀一次（Ctx.fetch），讀不到的略過。"""
    here = {s for s, _ in _sections(ctx, name)}
    found = []
    for other, v in ctx.spec["views"].items():
        match = [m for m in v.get("match") or [] if not m.endswith("~")]
        if other in here or "sections" in v or not match:
            continue
        parts, err = _read(ctx, [(other, dict(v, match=match))])
        if not err and _filter(ctx, parts, target) is None:
            found.append((other, v.get("label") or other))
    return found


def _render(ctx, parts, limit, mark):
    lines = []
    for part in parts:
        v, rows = part["view"], part["rows"]
        shown = rows[:limit or v.get("limit") or VIEW_ROWS]
        if mark:
            counts = count_text(v, rows, ctx, part["now"])
            lines.append(f"{mark} {v.get('label') or part['name']}（{len(rows)} 筆" + (f"：{counts}" if counts else "") + "）")
        if part["warn"]:
            lines.append(f"- ⚠️ {part['warn']}")
        lines += [render_row(v, r, ctx, part["lk"], part["now"]) for r in shown] or ["- 沒有"]
        if len(rows) > len(shown):
            lines.append(f"- …另有 {len(rows) - len(shown)} 筆沒列出（--limit 調整）")
        if v.get("note") and rows:
            lines.append(f"{rc.NOTE_MARK}{v['note']}）")      # 讀法：整理成重點時照原文保留
    return lines


def _age(parts):
    ages = [p["age"] for p in parts if isinstance(p["age"], (int, float))]
    return f"；{max(ages):g} 秒前的資料" if ages else ""


def run_view(ctx, name, target, limit):
    view = ctx.spec["views"][name]
    parts, err = _read(ctx, _sections(ctx, name))
    if err:
        return err
    if target:
        err = _filter(ctx, parts, target, name)
        if err:
            return err
    label = view.get("label") or name
    scope = f"（只看 {target}）" if target else ""
    if "sections" in view:
        head = (f"[PASS] {ctx.svc.title}｜{label}{scope}："
                + "、".join(f"{p['view'].get('label') or p['name']} {len(p['rows'])} 筆" for p in parts) + _age(parts))
        lines = [head] + _render(ctx, parts, limit, "##")
    else:
        p = parts[0]
        counts = count_text(view, p["rows"], ctx, p["now"])
        lines = [f"[PASS] {ctx.svc.title}｜{label}{scope}：{len(p['rows'])} 筆" + (f"（{counts}）" if counts else "") + _age(parts)]
        lines += _render(ctx, parts, limit, "")
    total = sum(len(p["rows"]) for p in parts)
    result("pass" if total else "empty", counts={"rows": total},
           truncated=any(len(p["rows"]) > (limit or p["view"].get("limit") or VIEW_ROWS) for p in parts), service=ctx.svc.name, view=name, target=target)
    return "\n".join(lines + [f"（{n}）" for n in ctx.notes])


# ---------------------------------------------------------------- 一段時間的變化（--watch）
class Series:
    """每一筆、每個欄位的 (t_ns, 值)；只記改變的那一刻（占比照樣算得對）。不在清單時只記「清單裡」這一欄，其他欄位留在最後的值。"""
    PRESENT = "清單裡"

    def __init__(self):
        self.points, self.last, self.first_t, self.t_start = {}, {}, {}, None

    def begin(self, t_ns):
        """觀察的第一次讀取（還沒有任何一筆也算）：之後才出現的就是「觀察開始後才出現」。"""
        if self.t_start is None:
            self.t_start = t_ns

    def put(self, key, t_ns, fields):
        self.begin(t_ns)
        self.first_t.setdefault(key, t_ns)
        prev = self.last.get(key) or {}
        now = dict(fields, **{self.PRESENT: "在"})
        for name, value in now.items():
            if prev.get(name) != value:
                self.points.setdefault(key, {}).setdefault(name, []).append((t_ns, value))
        self.last[key] = now

    def gone(self, key, t_ns):
        prev = self.last.get(key)
        if prev and prev.get(self.PRESENT) == "在":
            self.points[key][self.PRESENT].append((t_ns, GONE))
            prev[self.PRESENT] = GONE

    def late(self, key):
        """觀察開始之後才出現的：回傳出現的時間（奈秒），否則 0。"""
        t = self.first_t.get(key, 0)
        return t if self.t_start is not None and t > self.t_start else 0


def _final(feats):
    """沒變的那一筆最後的狀態（「清單裡」不寫）。"""
    return ac.clip("｜".join(f"{name} {f['last']}" for name, f in feats.items() if name != Series.PRESENT), 60)


def _changes(title, series, end_ns):
    """一個段落的變化：每一筆列出哪個欄位在什麼時候從什麼變成什麼、各欄位的時間占比；沒變的列在最後。"""
    rows = []
    for key, per in series.points.items():
        feats = {name: trim_changes(state_features(pts, end_ns)) for name, pts in per.items()}
        rows.append((key, feats, {n: f for n, f in feats.items() if f["transition_count"]}))
    moved = [r for r in rows if r[2] or series.late(r[0])]
    still = [r for r in rows if not (r[2] or series.late(r[0]))]
    lines = [f"## {title}（{len(moved)} 筆有變化" + (f"、{len(still)} 筆沒變" if still else "") + "）"]
    order = sorted(moved, key=lambda r: series.late(r[0]) or min((tr["t_ns"] for f in r[2].values() for tr in f["transitions"]), default=0))
    for n, (key, feats, changed) in enumerate(order, 1):
        trs = sorted((tr["t_ns"], name, tr["from"], tr["to"]) for name, f in changed.items() for tr in f["transitions"])
        total = sum(f["transition_count"] for f in changed.values())
        late = series.late(key)
        if late and not total:
            lines.append(f"--- #{n} {key}：觀察開始後才出現（{ac.fmt_s(late / 1e9)}），之後沒有變化")
            continue
        lines.append(f"--- #{n} {key}：變化 {total} 次" + (f"｜觀察開始後才出現（{ac.fmt_s(late / 1e9)}）" if late else ""))
        if len(trs) > LIST_CHANGES:
            trs = trs[:LIST_CHANGES // 2] + [None] + trs[-(LIST_CHANGES // 2):]
        for tr in trs:
            lines.append("  …中間省略" if tr is None else f"  {ac.fmt_s(tr[0] / 1e9)} {tr[1]}：{tr[2]} → {tr[3]}")
        if total > sum(len(f["transitions"]) for f in changed.values()):
            lines.append(f"  （共 {total} 次；每個欄位只列前幾次與最後幾次）")
        busiest = sorted(changed.items(), key=lambda kv: -kv[1]["transition_count"])[:3]
        if busiest:
            lines.append("  時間占比：" + "；".join(f"{name} " + "、".join(f"{v} {round(p * 100)}%" for v, p in f["time_share"][:3])
                                                for name, f in busiest))
    if still:
        lines.append("- 沒有變化：" + "、".join(f"{key}（{_final(feats)}）" for key, feats, _ in still[:LIST_UNCHANGED])
                     + (f"…另有 {len(still) - LIST_UNCHANGED} 筆" if len(still) > LIST_UNCHANGED else ""))
    if not rows:
        lines.append("- 觀察期間沒有")
    return lines, len(moved)


def watch_view(ctx, name, target, seconds, limit):
    sections = _sections(ctx, name)
    stream = sections[0][1].get("stream")
    series = {s: Series() for s, _ in sections}
    seen, new_events = {}, []
    state = {"last": None, "reads": 0, "cands": ctx.candidates(target) if target else None}

    def take(parts, t):
        tn = int(t * 1e9)
        for part in parts:
            v = part["view"]
            if state["cands"] is not None:
                part["rows"] = [r for r in part["rows"] if row_matches(v, r, state["cands"], part["lk"])]
            if v.get("events"):
                ids = [(json.dumps(r, sort_keys=True, ensure_ascii=False, default=str), r) for r in part["rows"]]
                if part["name"] not in seen:
                    seen[part["name"]] = {i for i, _ in ids}
                    continue
                timeless = dict(v, fields=[f for f in v.get("fields") or [] if not f.get("ago")])   # 前面已經寫 +秒
                for i, r in ids:
                    if i not in seen[part["name"]]:
                        seen[part["name"]].add(i)
                        new_events.append((t, render_row(timeless, r, ctx, part["lk"], part["now"])))
                continue
            series[part["name"]].begin(tn)
            present = set()
            for r in part["rows"]:
                k = key_text(v, r, ctx)
                present.add(k)
                series[part["name"]].put(k, tn, state_fields(v, r, ctx, part["lk"], part["now"]))
            for k in list(series[part["name"]].last):
                if k not in present:
                    series[part["name"]].gone(k, tn)
        state["last"] = parts
        state["reads"] += 1

    t0, end_text, span, pings = time.monotonic(), "", 0.0, 0
    if stream:
        try:
            with ac.WsStream(ctx.svc, ctx.base, stream) as ws:
                for t, data in ws.frames(duration=seconds):
                    ctx.cache[("stream", stream)] = data
                    parts, err = _read(ctx, sections)
                    if err:
                        if not state["reads"]:
                            return err
                        continue
                    take(parts, t)
                end_text, span, pings = ws.end_text(), ws.elapsed, ws.pings
        except ac.WsError as e:
            return ToolError(str(e), e.kind)
    else:
        poll = float(ctx.spec.get("poll_sec") or 1.0)
        while True:
            t = time.monotonic() - t0
            for _, v in sections:
                ctx.cache.pop(("get", v["get"]), None)
            parts, err = _read(ctx, sections)
            if err:
                if not state["reads"]:
                    return err
                end_text = err.splitlines()[0]
                break
            take(parts, t)
            if t >= seconds:
                break
            time.sleep(max(0.0, min(poll, seconds - (time.monotonic() - t0))))
        span = time.monotonic() - t0
    end_ns = int(span * 1e9)
    if target and not any(s.points for s in series.values()) and not any(p["rows"] for p in state["last"] or []) and not new_events:
        return (f"[ERROR] 觀察 {span:.1f} 秒，{ctx.svc.title} 一直沒有跟「{target}」相關的。"
                f"下一步：確認 id 或名稱（不帶對象看全部）；剛送出的工作包先等幾秒再看。")
    blocks, counts = [], []
    for s, v in sections:
        if v.get("events"):
            continue
        lines, n = _changes(f"{v.get('label') or s}的變化", series[s], end_ns)
        blocks += lines
        counts.append(f"{v.get('label') or s} 有變化 {n} 筆")
    if any(v.get("events") for _, v in sections):
        counts.append(f"期間新增事件 {len(new_events)} 則")
    scope = f"只看 {target}；" if target else ""
    label = ctx.spec["views"][name].get("label") or name
    if end_text:
        head = (f"[PASS] ⚠️ 只觀察到 {span:.1f} 秒就中斷（要求 {seconds} 秒；{end_text}），以下是中斷前讀到的 {state['reads']} 次的整理：{scope}"
                f"{'、'.join(counts)}\n下一步：再執行一次 api_query {ctx.svc.name} {name}{' ' + target if target else ''} --watch {seconds} 接著看；"
                f"一直中斷就請使用者檢查 {ctx.svc.title}。")
    else:
        head = (f"[PASS] {ctx.svc.title}｜{label}：觀察 {span:.1f} 秒（要求 {seconds} 秒，讀了 {state['reads']} 次；時間＝距觀察開始的秒數）："
                f"{scope}{'、'.join(counts)}" + (f"（ping {pings} 次，都已回應）" if pings else ""))
    lines = [head, f"## 結束時（{ac.fmt_s(span)}）"] + _render(ctx, state["last"] or [], limit, "###") + blocks
    if new_events:
        shown = new_events[-LIST_NEW_EVENTS:]
        lines.append(f"## 期間新增的事件（{len(new_events)} 則" + (f"，列最後 {len(shown)} 則" if len(shown) < len(new_events) else "") + "）")
        lines += [f"- {ac.fmt_s(t)} {text[2:]}" for t, text in shown]
    result("pass", counts={"reads": state["reads"], "events": len(new_events)}, truncated=bool(end_text), service=ctx.svc.name, view=name,
           target=target, seconds=round(span, 1))
    return "\n".join(lines + [f"（{n}）" for n in ctx.notes])


# ---------------------------------------------------------------- 路徑的查詢（GET）
def _path_ok(template, path):
    pattern = "".join("[^/]+" if re.fullmatch(r"\{[^}]+\}", seg) else re.escape(seg) for seg in re.split(r"(\{[^}]+\})", template))
    return re.fullmatch(pattern, path.split("?", 1)[0]) is not None


def run_path(ctx, path, select, where, fields, limit):
    eps, note = ctx.openapi_gets()
    allowed = [p for p, _ in eps] or list(ctx.spec.get("paths") or [])
    if not allowed:
        return (f"[ERROR] {ctx.svc.title} 沒有公開 API 說明（{note}），說明檔也沒寫可以查的路徑：只能用查法。"
                f"下一步：api_query {ctx.svc.name} 看有哪些查法。")
    if not any(_path_ok(t, path) for t in allowed):
        close = ac.close_matches(path, allowed)
        return (f"[ERROR] {path} 不在 {ctx.svc.title} 公開的 GET 端點" + (f"（相近的：{'、'.join(close)}）" if close else "")
                + f"。這個技能只讀：POST、PUT、DELETE 不提供。下一步：api_query {ctx.svc.name} 看全部的端點。")
    _, data, err = ac.http_get_json(ctx.svc, ctx.base, path)
    if err:
        return err
    node, trail = data, []
    for key in [k for k in (select or "").split(".") if k]:
        nxt = get_path(node, key)
        if nxt is None and not (isinstance(node, dict) and key in node):
            keys = (f"清單（{len(node)} 筆，用數字選一筆）" if isinstance(node, list) else "、".join(map(str, node)) if isinstance(node, dict)
                    else "（不是物件）")
            return f"[ERROR] {path} 的 {'.'.join(trail) or '最上層'} 沒有「{key}」：有的是 {keys}。下一步：照這些名稱改 --select。"
        node = nxt
        trail.append(key)
    label = f"GET {path}" + (f"（{select}）" if select else "")
    if isinstance(node, list):
        rows = node
        if where:
            dicts = [r for r in node if isinstance(r, dict)]
            missing = [k for k, _ in where if not any(get_path(r, k) is not None or k in r for r in dicts)]
            if missing:
                have = sorted({str(k) for r in dicts for k in r})
                return (f"[ERROR] {label} 的每一筆都沒有欄位「{'、'.join(missing)}」：有的是 {'、'.join(have) or '（清單裡不是物件）'}。"
                        f"下一步：照這些名稱改 --where。")
            rows = [r for r in dicts if all(as_text(get_path(r, k)) == v or str(get_path(r, k)) == v for k, v in where)]
            if not rows:
                lines = [f"[PASS] {label}：照 {'，'.join(f'{k}={v}' for k, v in where)} 篩過沒有符合的（原本 {len(node)} 筆）"]
                for k, _ in where:
                    seen = list(dict.fromkeys(as_text(get_path(r, k)) for r in dicts))
                    lines.append(f"- {k} 的值有：{'、'.join(seen[:WHERE_VALUES])}" + (f"…（共 {len(seen)} 種）" if len(seen) > WHERE_VALUES else ""))
                result("empty", counts={"rows": 0, "total": len(node)}, service=ctx.svc.name, query=path)
                return "\n".join(lines)
        shown = rows[:limit]
        if fields:
            shown = [{f: get_path(r, f) for f in fields} if isinstance(r, dict) else r for r in shown]
        head = (f"[PASS] {label}：{len(rows)} 筆" + (f"（照 {'，'.join(f'{k}={v}' for k, v in where)} 篩過，原本 {len(node)} 筆）" if where else "")
                + (f"，列前 {len(shown)} 筆（--limit 調整）" if len(rows) > len(shown) else "") + "；一筆一行")
        result("pass" if rows else "empty", counts={"rows": len(rows), "total": len(node), "shown": len(shown)}, truncated=len(rows) > len(shown),
               service=ctx.svc.name, query=path)
        return "\n".join([head] + [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in shown])
    if where:
        return f"[ERROR] --where 只能篩清單，{label} 是{'物件' if isinstance(node, dict) else '單一的值'}。下一步：先用 --select 選到裡面的清單。"
    if isinstance(node, dict):
        items = [(f, get_path(node, f)) for f in fields] if fields else list(node.items())
        lines = [f"[PASS] {label}：物件，{len(node)} 個欄位" + (f"，列出 {len(items)} 個" if fields else "") + "（清單與物件只寫筆數，用 --select 看裡面）"]
        for k, v in items:
            if isinstance(v, list):
                lines.append(f"- {k}：清單 {len(v)} 筆")
            elif isinstance(v, dict):
                lines.append(f"- {k}：物件（{'、'.join(map(str, list(v)[:8]))}{'…' if len(v) > 8 else ''}）")
            else:
                lines.append(f"- {k}：{json.dumps(v, ensure_ascii=False)}")
        result("pass", counts={"fields": len(node)}, service=ctx.svc.name, query=path)
        return "\n".join(lines)
    result("pass", service=ctx.svc.name, query=path)
    return f"[PASS] {label}：{json.dumps(node, ensure_ascii=False)}"


# ---------------------------------------------------------------- 服務的清單與說明
def list_services(services, problems):
    lines = [f"[PASS] 登記的服務 {len(services)} 個（每個領域資料夾裡的 .service.json）" + ("" if services else "：沒有")]
    for name, svc in services.items():
        url, _ = ac.resolve_url(svc)
        lines.append(f"- {name}：{svc.title}（位址 {url or svc.default}，環境變數 {svc.env}；查法 {len(svc.spec['views'])} 個）")
    if problems:
        lines += ["## 說明檔有問題、沒有載入的"] + [f"- {p}" for p in problems]
    lines.append("下一步：api_query <服務> 看那個服務有哪些查法與端點。")
    result("pass" if services else "empty", counts={"services": len(services)})
    return "\n".join(lines)


def describe(ctx):
    spec, name = ctx.spec, ctx.svc.name
    views, streams, notes = spec["views"], spec.get("streams") or {}, spec.get("notes") or []
    eps, note = ctx.openapi_gets()
    lines = [f"[PASS] {ctx.svc.title}（{ctx.base}）：查法 {len(views)} 個、REST 的 GET 端點 {len(eps)} 個"
             + (f"（系統自己的 API 說明 {spec.get('openapi')}）" if eps else "") + f"、推送 {len(streams)} 個",
             f"## 查法（api_query {name} <查法> [對象] [--watch 秒] [--limit N]）"]
    for vname, v in views.items():
        src = ("＋".join(v["sections"]) if "sections" in v else f"GET {v['get']}" if v.get("get") else f"推送 {v['stream']}")
        lines.append(f"- {vname}：{v.get('desc') or v.get('label') or ''}（{src}）")
    lines.append(f"## REST 的 GET 端點（api_query {name} <路徑> [--select 欄位] [--where 欄位=值] [--fields 欄位,欄位] [--limit N]）")
    lines += [f"- {p}：{d}" if d else f"- {p}" for p, d in eps] or [f"- {note}" + (f"；說明檔寫的路徑：{'、'.join(spec['paths'])}" if spec.get("paths") else "")]
    if streams:
        lines += ["## 推送（WebSocket，寫在查法裡）"] + [f"- {p}：{d}" for p, d in streams.items()]
    if notes:
        lines += ["## 提醒"] + [f"- {n}" for n in notes]
    result("pass", counts={"views": len(views), "endpoints": len(eps), "streams": len(streams)}, service=name)
    return "\n".join(lines)


def _run(argv):
    p, err = parse_args(argv)
    if err:
        return err
    services, problems = ac.load_services()
    if not p["service"]:
        return list_services(services, problems)
    svc = services.get(p["service"])
    if svc is None:
        close = ac.close_matches(p["service"], services)
        return (f"[ERROR] 沒有登記「{p['service']}」這個服務" + (f"（相近的：{'、'.join(close)}）" if close else "")
                + f"；登記的：{'、'.join(services) or '（沒有）'}" + (f"；說明檔有問題的：{'；'.join(problems)}" if problems else "")
                + "。下一步：api_query 不帶參數看登記的服務。")
    base, err = ac.resolve_url(svc, p["url"])
    if err:
        return err
    ctx = Ctx(svc, base)
    query = p["query"]
    if not query:
        return describe(ctx)
    if query.startswith("/"):
        return run_path(ctx, query, p["select"], p["where"], p["fields"], p["limit"] or API_LIMIT)
    if query not in svc.spec["views"]:
        close = ac.close_matches(query, svc.spec["views"])
        return (f"[ERROR] 「{query}」不是 {svc.title} 的查法" + (f"（相近的：{'、'.join(close)}）" if close else "")
                + f"；查法有 {'、'.join(svc.spec['views'])}。要查 REST 的端點就寫路徑（以 / 開頭）。下一步：api_query {svc.name} 看每個查法在查什麼。")
    if p["watch"]:
        return watch_view(ctx, query, p["target"], p["watch"], p["limit"])
    return run_view(ctx, query, p["target"], p["limit"])


def execute(argv):
    """這支自己寫的 [ERROR] 是參數錯（args）；共用層的錯誤（連不上、服務回錯、逾時）帶自己的種類。"""
    text = _run(argv)
    if str(text).startswith("[ERROR]"):
        return fail(text, getattr(text, "kind", None) or "args")
    return text


if __name__ == "__main__":
    main(execute, "api_query")
