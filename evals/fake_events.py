"""假的事件資料庫的「照條件讀」共用（evals/domain 的 selftest 的 FakeEvents、evals/skills 的 handbook_test 與 event_log_test）：照
agent_core/retrieval/eventdb.py 的 select 一樣的條件與順序，從一串紀錄（標準的七欄）挑——代碼、對象與「欄位=值」的對法（一樣，或值是好幾個用「,」連起來、
其中一個是它；沒有這個欄位當成空的）、原文含字、那一筆之前（編號與時間都不大於它）、往後讀（照編號）、最後幾筆（照時間）；欄位出現過的值（values，照字碼排）、
編號不大於它的最後一筆（upto）。往前看多久不算（測試的紀錄都在範圍裡）。真的查詢怎麼組在 evals/domain/selftest.py 的 t_eventdb_select 核對；
跟真的資料庫挑的一不一樣在 evals/skills/event_log_test.py 的 t_real_db 核對（有 docker 與 postgres:17 時）。"""
from datetime import datetime


def _is(value, want):
    value, want = str(value), str(want)
    return value == want or ("," not in want and want in value.split(","))


def _t(row):
    return datetime.fromisoformat(row["ts"])


def _keep(r, codes, who, fields, where, word, upto):
    fs = r.get("fields") or {}
    if codes and r["code"] not in codes:
        return False
    if who is not None:
        values = [fs.get(f, "") for f in fields] if fields else list(fs.values())     # 沒給欄位：看每一個欄位
        if not any(_is(v, who) for v in values):
            return False
    if any(not _is(fs.get(f, ""), v) for f, v in (where or {}).items()):
        return False
    if word and word not in str(r.get("line") or ""):
        return False
    return not upto or (r["id"] <= upto["id"] and _t(r) <= _t(upto))


def select(rows, codes=(), who=None, fields=(), where=None, word=None, upto=None, after=None, minutes=None, last=200):
    """rows 裡照 eventdb.select 的條件挑 → [紀錄]：after 沒給是照時間（時間一樣照編號）舊→新的最後 last 筆；給了是編號 after 之後、照編號最前面的 last 筆。"""
    got = [r for r in rows if _keep(r, codes, who, fields, where, word, upto)]
    if after is not None:
        return sorted((r for r in got if r["id"] > after), key=lambda r: r["id"])[:last]
    return sorted(got, key=lambda r: (_t(r), r["id"]))[-last:] if last > 0 else []


def values(rows, fields, most=200):
    """這幾個欄位出現過的值（不重複、照字碼排，最多 most 個）：跟 eventdb.values 一樣。"""
    return sorted({str(r["fields"][f]) for r in rows for f in fields if (r.get("fields") or {}).get(f) is not None})[:most]


def upto(rows, ident):
    """編號不大於 ident 的最後一筆 → {id, ts}（沒有是 None）：跟 eventdb.upto 一樣。"""
    got = max((r for r in rows if r["id"] <= ident), key=lambda r: r["id"], default=None)
    return {"id": got["id"], "ts": got["ts"]} if got else None
