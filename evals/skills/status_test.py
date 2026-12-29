"""status_check（一台車現在在哪、一個工作走到哪；框架討論紀錄〈問現況〉）：參數、每一種 [ERROR] 的寫法（第一行、原因與下一步）、讀不到網頁與事件資料庫
照實說（不連真的：網頁指到沒有服務的 port、連線設定檔裡沒有那個名稱）、問車不用事件資料庫、只有在走的那一頁讀不到照樣答、[PASS] 的寫法（換成假的技能書、網頁與事件，
在同一個行程裡跑）。對名字、車那一句、進度那一行與通知的細節在 evals/domain/selftest.py 的 t_status。"""
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone

import receipts
from selftest import PROJECT, SCRIPTS, assert_error, run_script

USAGE_HEAD = "用法: scripts/status_check_cmd.py <服務> <對象>"


def _module():
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    return importlib.import_module("status_check_cmd")


def _rmf():
    with open(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"), encoding="utf-8") as f:
        return json.load(f)


def t_args():
    """參數：沒有、少了、多了、空白、選項都回 [ERROR] 附用法；parse_args 是純函式"""
    m = _module()
    assert m.parse_args(["fleet_mgr", " amr_07 "]) == ({"service": "fleet_mgr", "who": "amr_07"}, None)
    for argv in ([], ["fleet_mgr"], ["fleet_mgr", "amr_07", "x"], ["fleet_mgr", " "], ["fleet_mgr", "amr_07", "--all"]):
        assert_error(m.parse_args(argv)[-1], USAGE_HEAD)
    code, out = run_script("status_check_cmd.py", "fleet_mgr")
    assert code == 0, (code, out)
    assert_error(out, "要給兩個參數", USAGE_HEAD)


def t_services():
    """服務：沒有登記、說明檔沒有追蹤的讀法、讀法寫錯，都回 [ERROR] 列出寫了讀法的服務、附下一步"""
    d = tempfile.mkdtemp(prefix="status_services_")
    try:
        real = _rmf()
        for name, spec in (("fleet_mgr", real), ("wms", {"title": "倉庫"}), ("broken", {**real, "track": {**real["track"], "flow": "沒有這張"}})):
            os.makedirs(os.path.join(d, name))
            with open(os.path.join(d, name, f"{name}.service.json"), "w", encoding="utf-8") as f:
                json.dump(spec, f, ensure_ascii=False)
        env = {"API_SKILLS_DIR": d}
        code, out = run_script("status_check_cmd.py", "nosuch", "amr_07", env=env)
        assert code == 0, (code, out)
        assert_error(out, "「nosuch」沒有登記這個服務", "寫了讀法的服務：broken、fleet_mgr", "下一步：")
        code, out = run_script("status_check_cmd.py", "wms", "amr_07", env=env)
        assert_error(out, "「wms」說明檔沒有追蹤的讀法（track）", "下一步：")
        code, out = run_script("status_check_cmd.py", "broken", "amr_07", env=env)
        assert_error(out, "「broken」說明檔的追蹤讀法寫錯了：流程卡沒有〈沒有這張〉這一節", "下一步：")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_web_unreachable():
    """讀不到網頁（位址指到沒有服務的 port）：[ERROR] 寫位址、哪一個路由、原因，下一步照實告訴使用者；一行說完"""
    code, out = run_script("status_check_cmd.py", "rmf", "amr_07", env={"RMF_WEB_CONSOLE_URL": "http://127.0.0.1:9"})
    assert code == 0, (code, out)
    assert_error(out, "讀不到網頁 http://127.0.0.1:9：網頁沒開，或位址不對（/api/topology：URLError:", "下一步：把這個原因照實告訴使用者")
    assert "\n" not in out, ("一行說完", out)


def _web(robot, package=""):
    """假的網頁（調度系統的讀法）：一個點、一台停在那裡的車。"""
    bodies = {"/api/topology": {"nodes": [{"id": "5", "name": "停靠位", "x": 0.0, "y": 0.0, "fields": []}], "edges": [], "zones": []},
              "/api/resources": {"robots": [{"robot_id": robot, "seen": True, "online": True, "package_id": package, "target_station": ""}],
                                 "occupancies": [{"robot_id": robot, "kind": "node", "resource_id": "5", "confirmed": True}], "areas": [], "age_sec": 0.5},
              "/api/schedule": {"robots": []}}
    return bodies.get


def t_db_unreachable():
    """讀不到事件資料庫（連線設定檔裡沒有那個名稱；不連真的資料庫，網頁換成假的）：問車、手上沒有工作照樣答（不用事件）；
    手上有工作的車照樣答、編號照寫、附一句讀不到；問的不是車要讀事件時 [ERROR] 照原因說、下一步照實告訴使用者。收據（走腳本的進入點）：
    pass 記服務、對象、對到的是車；讀不到＝env"""
    m = _module()
    d = tempfile.mkdtemp(prefix="status_db_")
    keep = dict(os.environ)
    try:
        conf = os.path.join(d, "pg_service.conf")
        open(conf, "w").close()
        os.environ.update({"PGSERVICEFILE": conf, "RMF_PG_SERVICE": "cah_no_such_service"})
        out, r = receipts.once(types.SimpleNamespace(execute=lambda argv: m.execute(argv, get=_web("amr_07")), __file__=m.__file__),
                               "status_check", ["rmf", "amr_07"])
        assert r["status"] == "pass" and (r["service"], r["who"]) == ("rmf", "amr_07") and r["matched"], r
        lines = out.split("\n")
        assert lines[0].startswith("[PASS] amr_07 現在在哪（網頁的資料是 ") and lines[1].startswith("amr_07：停在 5 號點「停靠位」") \
            and lines[1].endswith("手上沒有工作。") and lines[2:] == ["連線：在線（系統收得到它的狀態）。"], out
        out = m.execute(["rmf", "amr_07"], get=_web("amr_07", "WP_0815"))
        assert "手上有工作包 WP_0815" in out and out.split("\n")[-1].startswith("（工作包的名字讀不到：事件資料庫讀不到，"), out
        out, r = receipts.once(types.SimpleNamespace(execute=lambda argv: m.execute(argv, get=_web("amr_07")), __file__=m.__file__),
                               "status_check", ["rmf", "WP_0815"])
        assert_error(out, "「WP_0815」不是即時狀態裡的車；要對工作包得讀事件資料庫，讀不到：", "下一步：把這個原因照實告訴使用者")
        assert r["error_kind"] == "env", r
    finally:
        os.environ.clear()
        os.environ.update(keep)
        shutil.rmtree(d, ignore_errors=True)


def t_no_schedule():
    """網頁只有在走的那一頁讀不到（例：那個版本的網頁沒有 /api/schedule，HTTP 404）：照樣答車在哪（位置只照即時狀態），開頭寫哪一頁、
    為什麼讀不到；拓樸或即時狀態讀不到照舊 [ERROR]（第四十三次）"""
    import urllib.error
    m = _module()
    pages = _web("amr_07")

    def get(path, gone="/api/schedule"):
        if path == gone:
            raise urllib.error.HTTPError(f"http://127.0.0.1:9{path}", 404, "Not Found", None, None)
        return pages(path)
    out = m.execute(["rmf", "amr_07"], source=_Events([]), get=get)
    lines = out.split("\n")
    assert lines[0].startswith("[PASS] amr_07 現在在哪（網頁的資料是 ") and lines[0].endswith(
        " 的；在走的路段讀不到（/api/schedule：HTTPError: HTTP Error 404: Not Found），位置只照即時狀態）") \
        and lines[1].startswith("amr_07：停在 5 號點「停靠位」") and lines[2:] == ["連線：在線（系統收得到它的狀態）。"], out
    out = m.execute(["rmf", "amr_07"], source=_Events([]), get=lambda path: get(path, "/api/resources"))
    assert_error(out, "讀不到網頁 ", "（/api/resources：HTTPError: HTTP Error 404: Not Found）", "下一步：把這個原因照實告訴使用者")


class _Events:
    """假的事件資料庫（walker.Events 那幾種讀法）。"""

    def __init__(self, rows):
        self.rows = rows

    def first(self, pairs):
        ids = [r["id"] for r in self.rows if any(str(r["fields"].get(f)) == str(v) for f, v in pairs)]
        return min(ids) if ids else None

    def after(self, last):
        got = [r for r in self.rows if r["id"] > last]
        return got, (got[-1]["id"] if got else last)

    def recent(self, wanted):
        return [r for r in reversed(self.rows) if r["code"] in wanted]


def t_pass():
    """換成假的技能書（假的第二個系統：倉庫的訂單，evals/domain/wms_world.py）、網頁與事件（同一個行程）：車、訂單、好幾張、對不到的寫法；
    服務、對象、網頁、事件、時間照參數與給的讀法走到 agent_core/retrieval/status.py"""
    if PROJECT not in sys.path:
        sys.path.insert(0, PROJECT)
    from evals.domain import wms_world
    m = _module()
    d = tempfile.mkdtemp(prefix="status_base_")
    keep = m.ac.SKILLS_DIR
    try:
        files = {"wms/FLOWS.md": wms_world.FC_CARD, "wms/MAP.md": wms_world.CART_MAP,
                 "wms/words.json": json.dumps({"topology": wms_world.WMS_WORDS, "events": {}}, ensure_ascii=False),
                 "wms/wms.service.json": json.dumps({"title": "倉庫", "url": {"env": "WMS_WEB_URL", "default": "http://127.0.0.1:9"},
                                                  "events_db": {"service": {"default": "wms_read"}, "view": "wms.journal", "window_h": 2,
                                                                "columns": {k: k for k in ("id", "ts", "node", "level", "code", "fields", "line")}},
                                                  "places": wms_world.WMS_CFG, "track": {"flow": "訂單", "dictionary": "words.json"}},
                                                 ensure_ascii=False)}
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            with open(os.path.join(d, rel), "w", encoding="utf-8") as f:
                f.write(text)
        m.ac.SKILLS_DIR = d
        base = datetime(2026, 12, 17, 8, 0, 0, tzinfo=timezone(timedelta(hours=8)))

        def rec(i, t, code, **fields):
            return {"id": i, "ts": (base + timedelta(seconds=t)).isoformat(), "node": "wms", "level": "info", "code": code, "fields": fields,
                    "line": code}
        rows = [rec(1, 0, "Y_IN", order="ord-0001", sku="第一單", bins="A-1"), rec(2, 1, "Y_IN", order="ord-0002", sku="第二單", bins="A-1"),
                rec(3, 2, "Y_PICK", order="ord-0001", sku="s1", bin="A-1", cart="c3")]
        fleet = {"carts": [{"cart": "c3", "connected": True, "order": "ord-0001", "goal": "A-1"}],
                 "holds": [{"cart": "c3", "on": "spot", "what": "A-1", "sure": True}], "zones": [], "stale_s": 0.0}
        web = {"/v1/layout": wms_world.WMS_TOPO, "/v1/fleet": fleet, "/v1/motion": {"carts": []}}
        now = base.timestamp() + 5.0
        clock = datetime.fromtimestamp(now).strftime("%H:%M:%S")
        out = m.execute(["wms", "c3"], source=_Events(rows), get=web.get, now=now)
        assert out.split("\n")[0] == f"[PASS] c3 現在在哪（網頁的資料是 {clock} 的）" and "手上有訂單「第一單」，就在要去的這一點" in out, out
        every = m.execute(["wms", "全部"], source=_Events(rows), get=web.get, now=now).split("\n")
        assert every == [f"[PASS] 即時狀態裡的 1 台車現在在哪（網頁的資料是 {clock} 的）", "- " + out.split("\n")[1]], ("對象寫「全部」：每一台一行", every)
        out = m.execute(["wms", "「第一單」"], source=_Events(rows), get=web.get, now=now)
        lines = out.split("\n")
        assert lines[0].startswith("[PASS] 「第一單」走到哪（事件讀到 ") and lines[1].startswith("「第一單」（1 架位，做完 0 架位）：第 1 架位 ") and "還沒裝箱（已等 " in lines[1] \
            and lines[1].endswith("。走過的：收單 ✓ → 第 1 架位：揀貨 ✓") and lines[3].startswith("要去的架位：第 1 架位 ") and lines[2] == "還要多久：系統沒有預計（排程只算在路上的車幾點到站）。" \
            and lines[4].startswith("字的意思：「第 1 架位」是這張訂單要去的架位，不是車現在的位置；"), out
        out = m.execute(["wms", "單"], source=_Events(rows), get=web.get, now=now)
        assert out.startswith("[PASS] 「單」對到 2 個訂單，請使用者說是哪一個") and out.count("\n- 「") == 2, out
        out = m.execute(["wms", "沒有這張"], source=_Events(rows), get=web.get, now=now)
        assert_error(out, "「沒有這張」對不到：", "即時狀態裡的車：c3", "下一步：")
    finally:
        m.ac.SKILLS_DIR = keep
        shutil.rmtree(d, ignore_errors=True)
