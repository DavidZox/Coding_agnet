"""handbook_check（照排查手冊看一個對象出了什麼事；框架討論紀錄〈問轉推〉、第一百二十四次之十三）：參數、每一種 [ERROR] 的寫法（第一行、原因與下一步）、
讀不到事件資料庫照實說（不連真的資料庫：連線設定檔裡沒有那個名稱）、[PASS] 的第一行、出處是事件的編號、車自己的 log 照實說、存檔只有 job.json
（換成假的讀法——技能 event_log 的 Reader 那幾個——在同一個行程裡跑；收據也核對）。照手冊查的細節在 evals/domain/selftest.py 的 t_asked*、t_playbook*。"""
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta

import receipts
from selftest import PROJECT, SCRIPTS, assert_error, run_script

if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)
from evals import fake_events  # noqa: E402  照條件讀：跟真的一樣挑

USAGE_HEAD = "用法: scripts/handbook_check_cmd.py <服務> <對象>"


def _module():
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    return importlib.import_module("handbook_check_cmd")


class _Reader:
    """假的讀法（技能 event_log 的 Reader 那幾個：select、values、window_h；select 照真的一樣挑，evals/fake_events.py）：紀錄放在清單裡；
    broken 時每一種讀法都丟例外（資料庫斷了）。"""

    def __init__(self, rows, broken=False):
        self.rows, self.broken, self.window_h = rows, broken, 24

    def _check(self):
        if self.broken:
            raise RuntimeError("server closed the connection unexpectedly")

    def select(self, **kw):
        self._check()
        return fake_events.select(self.rows, **kw)

    def values(self, fields):
        self._check()
        return fake_events.values(self.rows, fields)


def _rows():
    start = datetime(2026, 1, 2, 3, 30).astimezone()
    spec = [(0.0, "scheduler", "SCH_PLAN_PUBLISHED", {"robots": "amr_07"}),
            (3.0, "adapter", "ADP_FALLBACK_START", {"robot": "amr_07", "reason": "no_plan", "pct": "50"}),
            (5.0, "adapter", "ADP_FALLBACK_END", {"robot": "amr_07", "reason": "plan"})]
    return [{"id": k, "ts": (start + timedelta(seconds=s)).isoformat(), "node": node, "level": "info", "code": code, "fields": fs,
             "line": " ".join([code] + [f"{a}={b}" for a, b in fs.items()])} for k, (s, node, code, fs) in enumerate(spec, 1)]


def t_args():
    """參數：沒有、少了、多了、空白、選項都回 [ERROR] 附用法；parse_args 是純函式"""
    m = _module()
    assert m.parse_args(["fleet_mgr", " amr_07 "]) == ({"service": "fleet_mgr", "who": "amr_07"}, None)
    for argv in ([], ["fleet_mgr"], ["fleet_mgr", "amr_07", "x"], ["fleet_mgr", " "], ["fleet_mgr", "amr_07", "--all"]):
        assert_error(m.parse_args(argv)[-1], USAGE_HEAD)
    code, out = run_script("handbook_check_cmd.py", "fleet_mgr")
    assert code == 0, (code, out)
    assert_error(out, "要給兩個參數", USAGE_HEAD)


def t_services():
    """服務：沒有登記、說明檔沒有事件資料庫的讀法、讀法寫錯，都回 [ERROR] 列出寫了讀法的服務、附下一步"""
    d = tempfile.mkdtemp(prefix="handbook_services_")
    try:
        db = {"service": {"default": "fleet_read"}, "view": "fleet.events", "window_h": 6,
              "columns": {k: k for k in ("id", "ts", "node", "level", "code", "fields", "line")}}
        for name, spec in (("fleet_mgr", {"title": "車隊", "events_db": db}), ("wms", {"title": "倉庫"}),
                           ("broken", {"title": "壞的", "events_db": dict(db, view="a.b.c")})):
            os.makedirs(os.path.join(d, name))
            with open(os.path.join(d, name, f"{name}.service.json"), "w", encoding="utf-8") as f:
                json.dump(spec, f, ensure_ascii=False)
        env = {"API_SKILLS_DIR": d}
        code, out = run_script("handbook_check_cmd.py", "nosuch", "amr_07", env=env)
        assert code == 0, (code, out)
        assert_error(out, "「nosuch」沒有登記這個服務", "寫了讀法的服務：broken、fleet_mgr", "下一步：")
        code, out = run_script("handbook_check_cmd.py", "wms", "amr_07", env=env)
        assert_error(out, "「wms」說明檔沒有事件資料庫的讀法（events_db）", "下一步：")
        code, out = run_script("handbook_check_cmd.py", "broken", "amr_07", env=env)
        assert_error(out, "「broken」說明檔的事件資料庫讀法寫錯了：view「a.b.c」不是合格的名稱", "下一步：")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_unreachable():
    """讀不到事件資料庫（連線設定檔裡沒有那個名稱；不連真的資料庫）：[ERROR] 照原因說、下一步照實告訴使用者、先用 api_query"""
    d = tempfile.mkdtemp(prefix="handbook_db_")
    try:
        os.makedirs(os.path.join(d, "fleet"))
        with open(os.path.join(d, "fleet", "fleet_mgr.service.json"), "w", encoding="utf-8") as f:
            json.dump({"title": "車隊", "events_db": {"service": {"default": "cah_no_such_service"}, "view": "fleet.events", "window_h": 6,
                                                      "columns": {k: k for k in ("id", "ts", "node", "level", "code", "fields", "line")}}}, f)
        conf = os.path.join(d, "pg_service.conf")
        open(conf, "w").close()
        code, out = run_script("handbook_check_cmd.py", "fleet_mgr", "amr_07", env={"API_SKILLS_DIR": d, "PGSERVICEFILE": conf})
        assert code == 0, (code, out)
        assert_error(out, "讀不到「fleet_mgr」的事件資料庫：", "下一步：把這個原因照實告訴使用者", "api_query fleet_mgr")
        assert "\n" not in out, ("一行說完", out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_pass_and_broken():
    """換成假的讀法（同一個行程，走腳本的進入點）：[PASS] 第一行寫筆數、查的那一筆與手冊有沒有查到原因，最後一行是存檔；讀到一半斷了回
    [ERROR] 讀不到。收據：pass 記服務、對象、存檔的編號；讀不到＝env"""
    m = _module()
    d = tempfile.mkdtemp(prefix="handbook_jobs_")
    keep = m.ac.SKILLS_DIR
    m.ac.SKILLS_DIR = os.path.dirname(SCRIPTS)
    try:
        out, r = receipts.once(types.SimpleNamespace(execute=lambda argv: m.execute(argv, reader=_Reader(_rows()), root=d),
                                                     __file__=m.__file__), "handbook_check", ["rmf", "amr_07"])
        first = out.split("\n")[0]
        assert first.startswith("[PASS] amr_07：往前 24 小時排查手冊管的事件 1 筆（〈沒有計畫、改用保底速度〉1 筆）") and first.endswith("——手冊沒有查到原因"), out
        assert "——2 秒後結束（ADP_FALLBACK_END，03:30:05）" in out and out.split("\n")[-1].startswith(f"存檔：{d}"), out
        assert "\n- 編號 2　03:30:03.000 [INFO] adapter：ADP_FALLBACK_START robot=amr_07 reason=no_plan pct=50\n" in out, ("出處是事件的編號", out)
        assert "：這一步要看 amr_07 自己的 log；系統的事件紀錄裡沒有、沒有技能讀得到，請值班的人看" in out and "自己的 log（目前的路段與目標）：查過、沒有" not in out, out
        assert os.listdir(out.split("\n")[-1][len("存檔："):]) == ["job.json"], ("存檔只有 job.json（不再轉成一份 log）", out)
        assert r["status"] == "pass" and (r["service"], r["who"]) == ("rmf", "amr_07") and out.split("\n")[-1].endswith(os.sep + r["job"]), r
        out, r = receipts.once(types.SimpleNamespace(execute=lambda argv: m.execute(argv, reader=_Reader(_rows(), broken=True), root=d),
                                                     __file__=m.__file__), "handbook_check", ["rmf", "amr_07"])
        assert_error(out, "讀不到「rmf」的事件資料庫：RuntimeError: server closed the connection unexpectedly", "api_query rmf")
        assert r["error_kind"] == "env", r
    finally:
        m.ac.SKILLS_DIR = keep
        shutil.rmtree(d, ignore_errors=True)
