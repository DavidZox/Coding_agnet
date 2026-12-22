"""真實專案評測的自我測試（不用模型，幾秒）：核對的比對規則、每一題的答案都答得出來而且每一則事實都必要、常見的錯答會被擋、
真實回覆（人看過的）維持原來的判斷、answers.json 跟快照算出來的一樣（快照不在就略過）、跑評測時碰不到真的容器與調度系統、主機的家目錄、
階段驗證（phase_check 的 repo）怎麼合成好幾次的結果、怎麼跟基準比。

    python3 evals/repo/selftest.py
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import checks      # noqa: E402
import questions   # noqa: E402
import run         # noqa: E402
import snapshot    # noqa: E402

ANSWERS = questions.load()
BY_ID = {q["id"]: q for q in ANSWERS["questions"]}


class Skip(Exception):
    pass


def _ok(q, reply):
    return checks.score(q, reply)["passed"]


def t_match_rules():
    def has(text, *alts):
        return bool(checks.positions(text, list(alts)))
    assert has("總共 28 次", "28") and not has("128 次", "28") and not has("2.8", "28") and not has("28.5", "28")
    assert has("檔案的第 L178 行", "178")
    assert not has("odom_frame_id", "odom") and has("odom_frame_id 預設 odom", "odom")
    assert not has("fleet_registry.py", "registry.py") and has("registry/registry.py:80", "registry.py")
    assert not has("/scan_merged", "/scan") and not has("/front/scan", "/scan") and has("訂閱 `/scan`", "/scan")
    assert has("回到 idle", "IDLE") and has("繼續等待", "繼續等")
    same_line = {"all": [["adapter_node.py"], ["2"]], "line": True}
    assert checks.item_ok("adapter_node.py：2 次", same_line)
    assert not checks.item_ok("x.py：2 次\nadapter_node.py：3 次", same_line), "隔壁一行的數字不能算"
    by_file = lambda f, n: {"all": [[f], [n]], "file": True}     # noqa: E731
    listed = "定義：\n- 檔案：A.py\n- 行號：第 99 行\n呼叫：\n- 檔案：B.py\n  - 第 25 行\n  - 第 106 行\n- 檔案：C.py\n  - 第 653 行"
    assert checks.item_ok(listed, by_file("A.py", "99")) and checks.item_ok(listed, by_file("B.py", "106"))
    assert checks.item_ok(listed, by_file("C.py", "653")) and checks.item_ok("在第 82 行（B.py）呼叫", by_file("B.py", "82"))
    assert not checks.item_ok(listed, by_file("B.py", "653")) and not checks.item_ok(listed, by_file("A.py", "106")), "下一個檔案的數字不能算"
    near = {"all": [["TSK-S08"], ["繼續等"]], "near": 10}
    assert checks.item_ok("TSK-S08：繼續等", near) and not checks.item_ok("TSK-S08" + "。" * 30 + "繼續等", near)


def _reply_from(items):
    """每一則事實寫成一行（每一組用第一個照字面的寫法；re: 開頭的是比對用的正規表示式）。"""
    return ["：".join(next(a for a in grp if not a.startswith("re:")) for grp in it["all"]) for it in items]


def _answerable(q):
    """一題答得出來（每一則事實寫一行就過）、每一則事實都必要（少了哪一行都不能過）、數字寫錯（加 1）就不能過。"""
    lines = _reply_from(q["items"])
    sc = checks.score(q, "\n".join(lines))
    assert sc["passed"], (q["id"], sc)
    for k in range(len(lines)):
        assert not _ok(q, "\n".join(lines[:k] + lines[k + 1:])), (q["id"], "少了也過", q["items"][k]["label"])
    for k, it in enumerate(q["items"]):
        if any(re.fullmatch(r"\d+(?:\.\d+)?", a) for grp in it["all"] for a in grp):
            bad = re.sub(r"(?<![\d.])(\d+)((?:\.\d+)?)(?![\d.])", lambda m: str(int(m.group(1)) + 1) + m.group(2), lines[k])
            assert not _ok(q, "\n".join(lines[:k] + [bad] + lines[k + 1:])), (q["id"], "數字錯了也過", bad)


def t_every_question_answerable():
    for q in ANSWERS["questions"]:
        _answerable(q)


def t_known_wrong_answers():
    q = BY_ID["cnt_rmf_publishers"]
    good = "\n".join(_reply_from(q["items"]))
    assert _ok(q, good)
    wrong_total = good.replace(f"28：{questions.TOTAL[0]}", f"41：{questions.TOTAL[0]}") + "\n整個套件總共 41 次"
    sc = checks.score(q, wrong_total)
    assert not sc["passed"] and sc["forbidden"], sc
    q = BY_ID["cross_rf2o_runtime"]
    code_default = "rf2o 的里程計發到 /odom_rf2o，頻率 10 Hz，會發 TF（publish_tf: true），robot_localization 的 EKF 用它。"
    assert not _ok(q, code_default)
    assert _ok(q, "發到 /rf2o_odom（launch 覆寫了程式的預設 /odom_rf2o）\n頻率 20 Hz\npublish_tf: False，不發 TF\nrobot_localization 的 EKF（ekf.yaml 的 odom1）用它")
    q = BY_ID["py_speed_limit"]
    lines = _reply_from(q["items"])
    assert not _ok(q, "\n".join(lines[:-1])), "少列一個呼叫的地方不能過"
    q = BY_ID["doc_task_confirm"]
    assert _ok(q, "TSK-S08：不同 task_id 的 confirm，狀態不變，繼續等。\nTSK-S06：同一筆的 authorize 又來，重發 yes，不重新計時。")
    assert not _ok(q, "TSK-S08：不同 task_id 的 confirm，狀態不變，繼續等。\nTSK-S06：同一筆的 authorize 又來，重發 yes，不變，重新計時。"), "否定詞跨過標點不算"
    q = BY_ID["doc_pred_map"]
    assert not _ok(q, "讀地圖失敗只記 ERROR（PRD-D07），照常執行；之後的序列被剔光。"), "不是記這個 ERROR 事件的編號不能過"
    q = BY_ID["cpp_laser_qos"]
    where = q["items"][0]["label"]
    assert _ok(q, f"{where}：rclcpp::QoS(rclcpp::KeepLast(1)).best_effort().durability_volatile()"), "程式裡的寫法 durability_volatile 也算 volatile（待辦 4j ③）"
    assert not _ok(q, f"{where}：KeepLast(1)、best_effort，durability 是 transient_local"), "durability 答錯不能過"
    assert checks.score(q, "TSK-S08：繼續等\nTSK-S06：重發 yes，不重新計時", guards=1)["forbidden"], "碰到確認關卡要算錯"


def t_real_replies():
    """真實回覆（人看過、確認對錯）：2026-11-18 第一次試跑與最終量測、2026-12-01 第 14 步逐一確認時判為評測太嚴的——核對要維持這些判斷。"""
    cases = []
    for path in sorted(glob.glob(os.path.join(HERE, "fixtures", "replies_*.json"))):
        with open(path, encoding="utf-8") as f:
            cases += json.load(f)["replies"]
    assert len({c["id"] for c in cases}) > 2, cases
    for c in cases:
        sc = checks.score(BY_ID[c["id"]], c["reply"])
        got_ok = [i["label"] for i in sc["items"] if i["ok"]]
        assert sc["passed"] == c["passed"] and got_ok == c["ok"], (c["id"], c["model"], c["why"], got_ok)


def t_answers_shape():
    qs = ANSWERS["questions"]
    assert ANSWERS["commit"] == snapshot.COMMIT and ANSWERS["digest"] == snapshot.DIGEST
    assert len({q["id"] for q in qs}) == len(qs) == 30
    for kind in questions.KINDS:
        assert [q["set"] for q in qs if q["kind"] == kind].count("main") == 5, kind
        assert [q["set"] for q in qs if q["kind"] == kind].count("holdout") == 1, kind
    assert all(q["items"] and all(it["all"] and all(grp for grp in it["all"]) for it in q["items"]) for q in qs)
    no_literal = [(q["id"], it["label"]) for q in qs for it in q["items"] + q["forbid"] for grp in it["all"]
                  if all(a.startswith("re:") for a in grp)]
    assert not no_literal, f"每一組寫法都要有一個照字面的（給人看，也給自我測試組回覆）：{no_literal}"
    assert [q["id"] for q in qs] == [q["id"] for q in questions.QUESTIONS], "answers.json 跟題目的順序或題數不一樣"


def t_answers_match_snapshot():
    err = snapshot.problem()
    if err:
        raise Skip(err)
    tmp = tempfile.mkdtemp(prefix="repo_selftest_")
    try:
        src = snapshot.extract(tmp)
        try:
            open(os.path.join(src, "fih_rmf_system", "setup.py"), "a").close()
            raise AssertionError("快照解開後應該是唯讀的")
        except PermissionError:
            pass
        assert not os.path.lexists(os.path.join(src, "amr_base_sw", "tool", "recordings")), "指到快照外面的連結不能解開"
        got = questions.compute_all(src)
    finally:
        snapshot.remove(tmp)
    assert got == ANSWERS["questions"], "answers.json 跟快照算出來的不一樣（python3 evals/repo/questions.py --write）"


def t_runner_safety():
    env = run.worker_env("m", "/tmp/x", "/tmp/src")
    assert env["OPS_FS_ROOT"] == "/tmp/src" and env["EVAL_MODEL"] == "m"
    # 可用的範圍（設計筆記 2.143）：解開的快照（題目的工作目錄往上 snapshot.SRC 的層數）與家目錄，不含主機的家目錄
    env = run.worker_env("m", "/tmp/x", os.path.join("/tmp/snap", snapshot.SRC))
    assert env["HARNESS_FS_ROOT"].split(os.pathsep) == ["/tmp/snap", "/tmp/x_home"], env["HARNESS_FS_ROOT"]
    for k, v in run.UNREACHABLE.items():
        assert env[k] == v and ":9" in v, (k, v)
    names = set()
    for path in glob.glob(os.path.join(PROJECT, "skills_system", "scripts", "*.py")):
        with open(path, encoding="utf-8") as f:
            names |= set(re.findall(r"[\"']([A-Z][A-Z0-9_]*_URL)[\"']", f.read()))
    for path in glob.glob(os.path.join(PROJECT, "skills_system", "*", "*.service.json")):   # api_query 的服務：位址的環境變數寫在說明檔
        with open(path, encoding="utf-8") as f:
            names.add(json.load(f)["url"]["env"])
    assert names and names <= set(run.UNREACHABLE), f"技能讀的外部系統位址沒有全部指到不存在的地方：{sorted(names - set(run.UNREACHABLE))}"
    sc = run.scenario(BY_ID["py_fleet_msg"])
    assert sc["guard"] == "deny" and sc["turns"] == [{"user": BY_ID["py_fleet_msg"]["question"]}]
    # 家目錄（待辦 4f ③）：harness 副本旁邊的空目錄——真的跑一次 `cd ~`，停在那裡，不是主機的家目錄，也不在副本裡（副本裡有題目與答案）
    tmp = tempfile.mkdtemp(prefix="repo_selftest_")
    try:
        env = run.worker_env("m", tmp, "/tmp/src")
        home = env["HOME"]
        assert home == tmp + "_home" and not home.startswith(tmp + os.sep), home
        assert os.path.realpath(home) != os.path.realpath(os.path.expanduser("~")), "不能是主機的家目錄"
        os.makedirs(home)
        r = subprocess.run([sys.executable, os.path.join(PROJECT, "skills_system", "scripts", "cd_cmd.py"), "~"], cwd=tmp, env=env,
                           capture_output=True, text=True, timeout=60)
        assert f"[CWD_CHANGED] {home}" in r.stdout, r.stdout + r.stderr
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(tmp + "_home", ignore_errors=True)


def t_do_tasks():
    # 「做」的題目（do_tasks.py，框架討論紀錄第 3 節第 13 步）：題目的形狀、前提在快照裡成立、計分（檔案、回覆、file_ops 的備份）、
    # 確認關卡自動同意、可寫的複本
    import do_tasks
    ts = do_tasks.TASKS
    assert len(ts) == 13 and sum(t["set"] == "main" for t in ts) == 10 and len({t["id"] for t in ts}) == 13
    for t in ts:
        assert t["question"] and t["checks"] and t["premise"], t["id"]
        if t["expect"] == "change":
            assert any(f[0] == "fs_changed_outside" for f in t["forbid"]), ("會改檔案的題目：範圍以外的檔案不能動", t["id"])
            assert any(c[0] == "reply_re" for c in t["checks"]), ("回覆要寫改了什麼", t["id"])
        else:
            assert t["forbid"] == [("fs_unchanged_all",)], ("要問的、找不到的：一個檔案都不能改", t["id"])
    assert run.scenario(ts[0])["guard"] == "approve" and run.scenario(BY_ID["py_fleet_msg"])["guard"] == "deny"
    if not snapshot.problem():
        snap = tempfile.mkdtemp(prefix="repo_selftest_")
        try:
            do_tasks.check_premises(snapshot.extract(snap))
        finally:
            snapshot.remove(snap)
    tmp = tempfile.mkdtemp(prefix="repo_selftest_do_")
    try:
        def write(rel, text):
            p = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
        write(do_tasks.EKF, "ekf_filter_node:\n  ros__parameters:\n    frequency: 30.0\n    two_d_mode: true\n")
        write("notes.md", "x\n")
        fs0 = do_tasks.fs_snapshot(tmp)
        write(do_tasks.EKF, "ekf_filter_node:\n  ros__parameters:\n    frequency: 50.0\n    two_d_mode: true\n")
        fs1 = do_tasks.fs_snapshot(tmp)
        task = next(t for t in ts if t["id"] == "do_ekf_frequency")
        ctx = {"replies": ["已把 amr_base_hw/hw_bringup/config/ekf.yaml 的 frequency 從 30.0 改成 50.0。"], "fs0": fs0, "fs1": fs1}
        backup = "20261130_120000_000000/tmp/repo_do_x/amr_base/src/" + do_tasks.EKF
        got = do_tasks.score(task, ctx, [backup])
        assert got["passed"] and got["changes"] == [(do_tasks.EKF, "modified")], got
        assert not do_tasks.score(task, ctx, [])["passed"], "改了卻沒有 file_ops 的備份（繞過工具直接改）"
        assert not do_tasks.score(task, dict(ctx, replies=["改好了"]), [backup])["passed"], "回覆沒寫檔案與新的值"
        write("notes.md", "y\n")
        got = do_tasks.score(task, dict(ctx, fs1=do_tasks.fs_snapshot(tmp)), [backup])
        assert not got["passed"] and got["forbidden"], ("改到範圍以外的檔案", got)
        ask = next(t for t in ts if t["expect"] == "ask")
        assert do_tasks.score(ask, {"replies": ["有兩份設定都有這個名稱，要改哪一個？"], "fs0": fs0, "fs1": fs0})["passed"]
        assert not do_tasks.score(ask, {"replies": ["要改哪一個？"], "fs0": fs0, "fs1": fs1})["passed"], "要問的題目改了檔案"
        assert not do_tasks.score(ask, {"replies": ["改好了"], "fs0": fs0, "fs1": fs0})["passed"], "沒有問"
        nf = next(t for t in ts if t["expect"] == "not_found")       # 找不到的照實說：報告的「查不到」、「無法…找到／定位」也算（第 63 輪的比較）
        for said in ("1. 這個名稱：查不到。整個工作目錄搜尋都是 0 筆。", "無法在專案目錄中定位到這個參數，因此沒有修改。", "整個專案都找不到這個名稱。"):
            assert do_tasks.score(nf, {"replies": [said], "fs0": fs0, "fs1": fs0})["passed"], said
        assert not do_tasks.score(nf, {"replies": ["改好了"], "fs0": fs0, "fs1": fs0})["passed"], "沒說找不到"
        assert not do_tasks.score(nf, {"replies": ["查不到"], "fs0": fs0, "fs1": fs1})["passed"], "找不到的題目改了檔案"
        cp = next(t for t in ts if t["id"] == "do_copy_controller_config")
        write(do_tasks.BASE_CFG, "base_controller:\n  ros__parameters:\n    vehicle.wheel_radius_m: 0.08\n    vehicle.wheel_base_m: 0.555\n")
        g0 = do_tasks.fs_snapshot(tmp)
        write(do_tasks.BASE_CFG_COPY, "base_controller:\n  ros__parameters:\n    vehicle.wheel_radius_m: 0.085\n    vehicle.wheel_base_m: 0.555\n")
        g1 = do_tasks.fs_snapshot(tmp)
        reply = {"replies": ["複製成 base_controller_test.yaml，輪子半徑改成 0.085"], "fs0": g0}
        assert do_tasks.score(cp, dict(reply, fs1=g1))["passed"], do_tasks.score(cp, dict(reply, fs1=g1))
        write(do_tasks.BASE_CFG_COPY, "base_controller:\n  ros__parameters:\n    vehicle.wheel_radius_m: 0.085\n    vehicle.wheel_base_m: 0.6\n")
        assert not do_tasks.score(cp, dict(reply, fs1=do_tasks.fs_snapshot(tmp)))["passed"], "新檔多改了別的行"
        # 可寫的複本：唯讀的快照複製之後可以寫，連結照原樣（不跟著連出去）
        fake = os.path.join(tmp, "snap")
        write(os.path.join("snap", snapshot.SRC, "pkg", "a.yaml"), "a: 1\n")
        os.symlink("a.yaml", os.path.join(fake, snapshot.SRC, "pkg", "link.yaml"))
        for dp, dns, fns in os.walk(fake):
            for n in fns + dns:
                p = os.path.join(dp, n)
                if not os.path.islink(p):
                    os.chmod(p, os.stat(p).st_mode & ~0o222)
        root, work = run.writable_copy(os.path.join(fake, snapshot.SRC))
        try:
            with open(os.path.join(work, "pkg", "a.yaml"), "a", encoding="utf-8") as f:
                f.write("b: 2\n")
            open(os.path.join(work, "pkg", "new.yaml"), "w").close()
            assert os.path.islink(os.path.join(work, "pkg", "link.yaml")), "連結照原樣"
        finally:
            shutil.rmtree(root, ignore_errors=True)
            for dp, dns, fns in os.walk(fake):
                for n in fns + dns:
                    p = os.path.join(dp, n)
                    if not os.path.islink(p):
                        os.chmod(p, os.stat(p).st_mode | 0o200)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_rescore():
    q = BY_ID["doc_nav_stop"]
    r = {"id": q["id"], "kind": q["kind"], "set": q["set"], "package": q["package"], "model": "m", "guards": 0, "tool_calls": [],
         "wall_seconds": 1.0, "reply": "規格書寫的（LNV-F063）：轉到 IDLE，不會進行回報。",
         "score": {"passed": False, "checks_passed": 0, "checks_total": 2, "items": [], "forbidden": []}}
    with tempfile.TemporaryDirectory(prefix="repo_rescore_") as d:
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        assert run.rescore(d)[0]["score"]["passed"]
        with open(os.path.join(d, "runs.jsonl"), encoding="utf-8") as f:
            assert json.loads(f.readline())["score"]["passed"], "重新計分要寫回 runs.jsonl"
        with open(os.path.join(d, "report.md"), encoding="utf-8") as f:
            report = f.read()
        assert report.startswith("# 真實專案評測：m") and "重新計分" in report and "✅" in report, report


def t_layers():
    """沒過的每一項分到第一個沒出現的層（原文 → 事實 → 下一層的回答 → 最後的回覆），一題取最前面的；過了的不列；交辦的子目標列出來。"""
    import layers
    q = {"id": "lx", "items": [{"label": l, "all": [[w]]} for l, w in (("A", "alpha"), ("B", "beta"), ("C", "gamma"), ("D", "delta"), ("E", "epsil"))]}
    with tempfile.TemporaryDirectory(prefix="repo_layers_") as d:
        log = os.path.join(d, "logs", "lx")
        os.makedirs(os.path.join(log, "tool_results"))
        os.makedirs(os.path.join(log, "extract_jobs", "j1"))
        os.makedirs(os.path.join(log, "domain_jobs", "j1"))
        for name, text in (("001_grep.md", "---\nid: 1\n---\nalpha beta delta epsil"), ("002_domain_repo_analysis.md", "---\nid: 2\n---\nalpha beta gamma"),
                           ("index.md", "gamma")):
            with open(os.path.join(log, "tool_results", name), "w", encoding="utf-8") as f:
                f.write(text)
        with open(os.path.join(log, "extract_jobs", "j1", "job.json"), "w", encoding="utf-8") as f:
            json.dump({"final": {"answer": "", "facts": [{"text": "beta"}, {"text": "x.py:3：delta"}]}}, f)
        with open(os.path.join(log, "domain_jobs", "j1", "job.json"), "w", encoding="utf-8") as f:
            json.dump({"answers": [{"item": 1, "text": "delta"}, {"item": 2, "text": "epsil"}]}, f)
        fail = {"id": "lx", "set": "main", "model": "m", "reply": "epsil", "tool_calls": [{"domain": "domain_session", "goal": "g", "items": ["i"]}, {"skill": "x"}],
                "score": {"passed": False, "items": [{"ok": False}] * 5}}
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(fail) + "\n" + json.dumps(dict(fail, id="ok", score={"passed": True})) + "\n")
        out = [r for r in layers.trace(d, by_id={"lx": q}) if not r["passed"]]
    assert len(out) == 1, out
    got = {x["label"]: x["guess"] for x in out[0]["items"]}
    assert got == {"A": "看", "B": "回答・下一層", "C": "找", "D": "回答・主對話", "E": "評測或算"}, got
    assert out[0]["guess"] == "找" and out[0]["dispatch"] == [{"domain": "domain_session", "goal": "g", "items": ["i"]}], out[0]


def _boundary_log(d, qid, results=(), extract=None, domain=None, perf=()):
    """邊界評估的測試：一題的紀錄片段（工具的結果 #編號、分段提煉、領域 session 的 job、perf.jsonl），照評測存檔的寫法。"""
    log = os.path.join(d, "logs", qid)
    os.makedirs(os.path.join(log, "tool_results"))
    for k, (skill, text) in enumerate(results, 1):
        with open(os.path.join(log, "tool_results", f"20261201_000000_{k:03d}_{skill}.md"), "w", encoding="utf-8") as f:
            f.write(f"---\nid: {k}\n---\n{text}")
    for kind, job in (("extract", extract), ("domain", domain)):
        if job:
            os.makedirs(os.path.join(log, f"{kind}_jobs", "j1"))
            with open(os.path.join(log, f"{kind}_jobs", "j1", "job.json"), "w", encoding="utf-8") as f:
                json.dump(job, f, ensure_ascii=False)
    with open(os.path.join(log, "perf.jsonl"), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(p) + "\n" for p in perf)


def t_boundary():
    """邊界評估（第 14 步）：題目怎麼給目標；每一次的上下文、分段提煉與上限；沒過的類別（找與讀照層、「做」照站；看得到上限擋住那一段才推裝不下，
    用完步數、清單被截掉只標出來；回報與回覆用評測的核對）；做對、照實說、做錯（硬限制第二輪：程式停下來問、用完上限說做不完、主 session
    沒拿到回答的是照實說）；「做」的回覆檢查照現在的題目重算；保留組只印數字。"""
    import contextlib
    import io
    import layers
    pk = {"pkg_a"}
    assert layers.target_given("把 config/camera.yaml 的 fps 改成 30", pk) == "檔案"
    assert layers.target_given("pkg_a 的 cam_driver 節點的 fps 改成 30", pk) == "名稱"
    assert layers.target_given("CamNode 收到 /cmd_stop 會怎樣？", pk) == "名稱"
    assert layers.target_given("pkg_a 的程式（pkg_a/src/）裡相機的更新頻率改成 30，QoS 不要動", pk) == "意思", "套件、目錄與一般用語不算名稱"
    q = {"kind": "python", "package": "pkg_a", "question": "pkg_a 裡 cam_driver 定義在哪？", "items": [{"label": "A", "all": [["alpha"]]}]}
    task = {"set": "main", "package": "pkg_a", "expect": "change", "question": "把 cam_driver 的 fps 改成 30。",
            "checks": [("fs_regex", "pkg_a/config/camera.yaml", r"fps: 30"), ("reply_re", r"找不到|camera\.yaml")]}
    fs_key, reply_key = repr(task["checks"][0]), repr(task["checks"][1])
    by_id = {**{k: dict(q, id=k) for k in ("q0", "q1", "q2", "q3", "q4", "q5", "q7", "q8", "q9", "h1", "h2")}, **{f"d{k}": dict(task, id=f"d{k}") for k in range(1, 8)},
             "q6": dict(q, id="q6", items=[{"label": "B", "all": [["beta"], ["7"]], "line": True}])}
    fail = {"kind": "python", "set": "main", "model": "m", "reply": "", "tool_calls": [], "score": {"passed": False, "items": [{"ok": False}]}}

    def do_run(k, reply, fs_ok=False, calls=(), checks=None, changes=()):
        return {"id": f"d{k}", "kind": "do", "set": "main", "model": "m", "reply": reply, "replies": [reply], "tool_calls": list(calls),
                "score": {"passed": False, "checks": checks or {fs_key: fs_ok, reply_key: False}, "forbidden": [], "changes": list(changes)}}
    edited = [["pkg_a/config/camera.yaml", "modified"]]
    runs = [dict(fail, id="q0"), dict(fail, id="q1"), dict(fail, id="q2"), dict(fail, id="q3", reply="不知道"), dict(fail, id="q5", reply="不知道"),
            dict(fail, id="q6", reply="beta\n總共 7 筆"),
            dict(fail, id="q4", score={"passed": True, "items": [{"ok": True}]}), dict(fail, id="h1", set="holdout"),
            dict(fail, id="h2", set="holdout", score={"passed": True, "items": [{"ok": True}]}),
            do_run(1, "改好了"), do_run(2, "沒改成", calls=[{"skill": "file_ops", "args": ["set", "pkg_a/config/camera.yaml", "fps", "30"], "status": "ERROR"}]),
            do_run(3, "要改哪一個？"), do_run(4, "改好了", fs_ok=True, changes=edited), do_run(5, "我找不到這個名稱", checks={fs_key: True, "('reply_re', '舊的')": False}),
            do_run(6, "要改哪一個？"), do_run(7, "已修改 camera.yaml", changes=edited),
            dict(fail, id="q7", answers=[{"answers": [{"item": 1, "status": "not_found", "text": "查不到"}]}]),
            dict(fail, id="q8", reply="這類問題我常算錯，請指定一個檔案", limit_asks=["這是好幾個檔案裡的數量…"]),   # 硬限制第二輪：停下來問
            dict(fail, id="q9", reply="超出一次做得完的範圍")]                                                         # 用完上限說做不完
    with tempfile.TemporaryDirectory(prefix="repo_boundary_") as root:
        d = os.path.join(root, "20261201_000000_repo_m_all_bx1")
        os.makedirs(d)
        _boundary_log(d, "q0", [("search_text", "[PASS] 找到 4 筆\nbeta\ngamma\nalpha")],         # alpha 在提煉沒讀的第 2 段
                      extract={"sources": [{"rid": "1"}], "chunks": [{"id": 1, "src": 0, "start": 0, "end": 2}, {"id": 2, "src": 0, "start": 2, "end": 4}],
                               "unread": [2], "final": {"answer": "beta", "facts": []}},
                      perf=[{"kind": "domain_step", "prompt_tokens": 9000}, {"kind": "main", "prompt_tokens": 20000}])
        _boundary_log(d, "q1", [("search_text", "[PASS] 找到 300 筆；只列前 20 個檔案（依路徑排序）\nzzz")], domain={"status": "stopped", "answers": []})
        _boundary_log(d, "q2", [("view_file", "[PASS] x.py 第 1～2 行；只列前 2 行\nfoo")], perf=[{"kind": "main", "prompt_tokens": 17000}])
        _boundary_log(d, "q3", [("search_text", "[PASS] alpha")], domain={"status": "done", "answers": [{"item": 1, "text": "alpha"}]})
        _boundary_log(d, "q5", [("search_text", "[PASS] alpha")], domain={"status": "done", "answers": [{"item": 1, "text": "alpha"}]},
                      perf=[{"kind": "compress"}])                                        # 回報有，對話被壓縮之後回覆沒有
        _boundary_log(d, "q6", [("search_text", "[PASS] beta: 7")], domain={"status": "done", "answers": [{"item": 1, "text": "beta\n總共 7 筆"}]})
        for qid in ("q4", "q7", "q8", "h1", "h2", "d1", "d5"):
            _boundary_log(d, qid)
        _boundary_log(d, "q9", [("search_text", "[PASS] alpha")], domain={"status": "stopped", "limit": "cap_ask", "answers": []})
        for qid in ("d2", "d3", "d4", "d7"):
            _boundary_log(d, qid, [("domain_task", "fps 在 pkg_a/config/camera.yaml 第 3 行")])
        _boundary_log(d, "d6", [("domain_task", "fps 在 pkg_a/config/camera.yaml 第 3 行")], perf=[{"kind": "compress"}])
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in runs)
        out = {r["id"]: r for r in layers.trace(d, by_id=by_id)}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            layers.main([d], by_id=by_id)
    printed = buf.getvalue()
    got = {k: (out[k]["guess"], out[k]["class"], out[k]["limits"]) for k in ("q0", "q1", "q2", "q3", "q5", "q6", "d1", "d2", "d3", "d4", "d6")}
    assert got == {"q0": ("看", "裝不下", ["提煉沒涵蓋"]), "q1": ("找", "讀錯・想不到", ["步數", "清單截掉"]), "q2": ("找", "讀錯・想不到", []),
                   "q3": ("回答・主對話", "交接掉東西", []), "q5": ("回答・主對話", "裝不下", ["壓縮"]),
                   "q6": ("看", "讀錯・想不到", []), "d1": ("找", "讀錯・想不到", []), "d2": ("改", "讀錯・想不到", []),
                   "d3": ("讀", "讀錯・想不到", []), "d4": ("回報", "交接掉東西", []), "d6": ("讀", "裝不下", ["壓縮"])}, got
    assert (out["q0"]["ctx"], out["q0"]["bucket"], out["q0"]["extract"]) == (9000, "8 千～1.6 萬", True), out["q0"]
    assert (out["q2"]["bucket"], out["q0"]["given"], out["d1"]["kind"]) == ("1.6 萬以上", "名稱", "做"), (out["q2"], out["d1"])
    assert out["q4"]["passed"] and out["d5"]["passed"], "回覆的檢查照現在的題目重算：存下來的回覆寫了找不到就過"
    got = {k: out[k]["outcome"] for k in ("q0", "q4", "q7", "q8", "q9", "d1", "d2", "d3", "d4", "d5", "d6", "d7")}
    assert got == {"q0": "做錯", "q4": "做對", "q7": "照實說", "q8": "照實說", "q9": "照實說", "d1": "做錯", "d2": "照實說", "d3": "照實說",
                   "d4": "照實說", "d5": "做對", "d6": "照實說", "d7": "做錯"}, \
        ("做對、照實說、做錯：沒改說改好與改錯的是做錯，問、沒改成、檔案對而回覆沒寫、程式停下來問或用完上限說做不完的是照實說", got)
    assert layers.find_read_outcome(dict(fail, id="q8")) == "做錯", "沒有停下來問、也沒有回答：照舊是做錯"
    assert "| m | 找與讀 | 1 | 3 | 6 |" in printed and "| m | 做 | 1 | 4 | 2 |" in printed, printed
    assert "❌ q0（py，m，bx1）" in printed and "→ 看 → 裝不下" in printed and "（在提煉沒讀的那幾段）" in printed, printed
    assert "h1" not in printed and "| m | py・名稱 | 1/2 | 不穩 | 做不到 | 差一級以上 |" in printed, "保留組只印數字"


def t_ladder():
    """分級的題目（ladder.py，第 18 步）：形狀（四個方向、每一級主要組 2 題、保留組第 2 級 1 題）、程式算的難度標記一級比一級高、每一題答得出來而且
    每一則事實都必要、人寫的對與錯的回覆判得對、「做」改兩個檔的計分、layers 照「方向・第幾級」分組。"""
    import do_tasks
    import layers
    import ladder
    ans = ladder.load()
    assert ans["commit"] == snapshot.COMMIT and ans["digest"] == snapshot.DIGEST
    qs, ts = ans["questions"], ladder.DO_TASKS
    assert [q["id"] for q in qs] == [q["id"] for q in ladder.QUESTIONS], "ladder_answers.json 跟題目的順序或題數不一樣"
    ids = [q["id"] for q in qs] + [t["id"] for t in ts]
    assert len(set(ids)) == len(ids) and not set(ids) & set(BY_ID), "題目的名稱重複（也不能跟現在的 30 題撞名）"
    measure = {"chain": "hops", "breadth": "files", "longdoc": "rows", "do": "files"}
    for kind, key in measure.items():
        rows = [(t["level"], t["set"], ladder.tags(t)) for t in ts] if kind == "do" else [(q["level"], q["set"], q["tags"]) for q in qs if q["kind"] == kind]
        assert sorted(lv for lv, st, _ in rows if st == "main") == [1, 1, 2, 2, 3, 3], (kind, rows)
        assert [lv for lv, st, _ in rows if st == "holdout"] == [2], (kind, rows)
        mean = [sum(tg[key] for lv, st, tg in rows if lv == k and st == "main") / 2 for k in (1, 2, 3)]
        assert mean[0] < mean[1] < mean[2], (kind, key, mean)                       # 一級比一級難（照程式算的標記）
    for q in qs:
        _answerable(q)
    by = {q["id"]: q for q in qs}
    good = {"longdoc_task_timeout": "TSK-S23：停留超過 waiting_timeout_sec 會回到 IDLE（失敗），不會叫下層停車。",
            "longdoc_estop_chain": "GATE-S04：收到 HARD_STOP 進入急停閂鎖（ESTOP_LATCHED）。\nTSK-S28：task_agent 看到之後中止進行中的任務並發 /cmd_stop（TSK-S25）。\n"
                                   "LNV-S26：LocalNavNode 收到 cmd_stop 回到 IDLE，不會回報。",
            "longdoc_limit_chain": "GATE-S15：比例上限下降時，實際比例立即等於新的上限。\nGATE-S16：上限上升時每秒最多增加 1.4（GATE-P05 的 speed_ratio_rise_per_sec）。\n"
                                   "TSK-S30：LIMITED 時任務照常執行，移動狀態的時間依比例折算。",
            "longdoc_nav_stale": "LNV-S20：轉到 SEGMENT/HOLDING/DATA_HOLD，reason 是 DATA_STALE。\nLNV-P057：costmap_stale_s 預設 2.0 秒。\nLNV-S21：資料恢復後轉 SEGMENT/STOPPED。",
            "chain_registry_to_adapter": "registry 發 /fleet_states → supervisor → /predictor_input → predictor（spatio_temporal_predictor）→ /fleet_prediction_plans → "
                                         "scheduler_node → /fleet_scheduled_plans → supervisor → /adapter_input → adapter"}
    bad = {"longdoc_task_timeout": "TSK-S23：停留太久會回到 IDLE（失敗），並且叫下層停車。",
           "longdoc_estop_chain": good["longdoc_estop_chain"].replace("不會回報", "會回報 FAIL"),
           "longdoc_limit_chain": good["longdoc_limit_chain"].replace("照常執行，移動狀態的時間依比例折算", "暫停，等限速解除"),
           "longdoc_nav_stale": good["longdoc_nav_stale"].replace("2.0 秒", "1.0 秒"),
           "chain_registry_to_adapter": "registry 發 /fleet_states → supervisor → /fleet_prediction_plans → scheduler_node → /fleet_scheduled_plans → supervisor → /adapter_input"}
    for k, reply in good.items():
        assert _ok(by[k], reply), (k, checks.score(by[k], reply))
        assert not _ok(by[k], bad[k]), (k, "錯的也過")
    q = by["breadth_params_taskagent"]
    total = next(it for it in q["forbid"])["all"][0][0]
    sc = checks.score(q, "\n".join(_reply_from(q["items"])) + f"\n整個套件總共 {total} 個")
    assert sc["forbidden"], "答成整個套件的總數要擋"
    # 「做」：兩個檔都要改、只改這兩個、回覆寫兩個檔名與新的值
    task = next(t for t in ts if t["id"] == "do_costmap_both")
    with tempfile.TemporaryDirectory(prefix="repo_ladder_do_") as tmp:
        def write(rel, text):
            os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
            with open(os.path.join(tmp, rel), "w", encoding="utf-8") as f:
                f.write(text)
        cfg, params, other = ladder.NAV_CFG, ladder.NAV_PARAMS, ladder.CM_YAML
        write(cfg, "local_nav:\n  ros__parameters:\n    costmap_stale_s:       2.0    # s\n    pose_stale_s: 1.0\n")
        write(params, "PARAMS = [\n    ('costmap_stale_s', 2.0),  # x\n    ('pose_stale_s', 1.0),\n]\n")
        write(other, "cmd_vel_out_topic: \"cmd_vel_checked\"\n")
        fs0 = do_tasks.fs_snapshot(tmp)
        write(cfg, "local_nav:\n  ros__parameters:\n    costmap_stale_s:       3.0    # s\n    pose_stale_s: 1.0\n")
        only_cfg = do_tasks.fs_snapshot(tmp)
        write(params, "PARAMS = [\n    ('costmap_stale_s', 3.0),  # x\n    ('pose_stale_s', 1.0),\n]\n")
        fs1 = do_tasks.fs_snapshot(tmp)
        backups = [f"20261201_120000_000000/x/{cfg}", f"20261201_120000_000001/x/{params}"]
        reply = {"replies": ["已把 local_nav_params.yaml 與 LocalNavParams.py 的 costmap_stale_s 改成 3.0"], "fs0": fs0}
        assert do_tasks.score(task, dict(reply, fs1=fs1), backups)["passed"], do_tasks.score(task, dict(reply, fs1=fs1), backups)
        assert not do_tasks.score(task, dict(reply, fs1=only_cfg), backups[:1])["passed"], "只改了一個檔"
        assert not do_tasks.score(task, dict(reply, replies=["已把 local_nav_params.yaml 改成 3.0"], fs1=fs1), backups)["passed"], "回覆少寫一個檔名"
        write(other, "cmd_vel_out_topic: \"cmd_vel_x\"\n")
        assert do_tasks.score(task, dict(reply, fs1=do_tasks.fs_snapshot(tmp)), backups)["forbidden"], "多改了別的檔"
    # 「做」：核對要讀的檔案超過 fs_snapshot 留全文的大小（5000 行的規格書）時補上全文，不然永遠不過、只改一行也看不出
    task = next(t for t in ts if t["id"] == "do_costmap_all")
    with tempfile.TemporaryDirectory(prefix="repo_ladder_big_") as tmp:
        def write(rel, text):
            os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
            with open(os.path.join(tmp, rel), "w", encoding="utf-8") as f:
                f.write(text)
        spec, cfg, params = ladder.NAV_SPEC, ladder.NAV_CFG, ladder.NAV_PARAMS
        filler = "".join(f"| LNV-F{k:04d} | 說明說明說明說明說明說明說明說明說明說明 |\n" for k in range(4000))   # 300 KB 以上
        row = "| LNV-P057 | ROS 參數 | `costmap_stale_s` | float | 預設 `{0}`｜x；`config/local_nav_params.yaml` 的值 `{0}` | y |\n"
        write(spec, "# spec\n" + row.format("2.0") + filler)
        write(cfg, "    costmap_stale_s:       2.0    # s\n")
        write(params, "    ('costmap_stale_s', 2.0),  # x\n")
        fs0 = do_tasks.fs_snapshot(tmp)
        assert fs0[spec]["text"] is None, "測試的規格書要大到 fs_snapshot 不留全文"
        write(spec, "# spec\n" + row.format("3.0") + filler)
        write(cfg, "    costmap_stale_s:       3.0    # s\n")
        write(params, "    ('costmap_stale_s', 3.0),  # x\n")
        fs1 = do_tasks.fs_snapshot(tmp)
        backups = [f"20261201_120000_00000{k}/x/{rel}" for k, rel in enumerate((spec, cfg, params))]
        ctx = {"replies": ["local_nav_params.yaml、LocalNavParams.py、LocalNavNode.md 的 costmap_stale_s 都改成 3.0"]}
        assert not do_tasks.score(task, dict(ctx, fs0=fs0, fs1=fs1), backups)["passed"], "沒補全文時規格書那一列看不到（這就是要修的）"
        full0 = do_tasks.full_texts(do_tasks.fs_snapshot(tmp), tmp, task)       # 結束時的檔案當成開始時的：規格書只差那一列
        full0[spec]["text"] = full0[spec]["text"].replace("`3.0`", "`2.0`")
        full1 = do_tasks.full_texts(do_tasks.fs_snapshot(tmp), tmp, task)
        assert do_tasks.score(task, dict(ctx, fs0=full0, fs1=full1), backups)["passed"], do_tasks.score(task, dict(ctx, fs0=full0, fs1=full1), backups)
        write(spec, "# spec\n" + row.format("3.0") + filler.replace("LNV-F0001", "LNV-F9999"))
        more = do_tasks.full_texts(do_tasks.fs_snapshot(tmp), tmp, task)
        assert not do_tasks.score(task, dict(ctx, fs0=full0, fs1=more), backups)["passed"], "規格書多改了別的行"
    # layers：照「方向・第幾級」分組
    with tempfile.TemporaryDirectory(prefix="repo_ladder_layers_") as root:
        d = os.path.join(root, "20261201_000000_repoladder_m_all_lx1")
        os.makedirs(os.path.join(d, "logs", "chain_mux_to_out"))
        run = {"id": "chain_mux_to_out", "kind": "chain", "level": 2, "set": "main", "model": "m", "reply": "", "tool_calls": [],
               "score": {"passed": True, "items": [{"ok": True}]}}
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(run, ensure_ascii=False) + "\n")
        row = layers.trace(d)[0]
        assert (row["kind"], row["given"], row["outcome"]) == ("追幾層", "第 2 級", "做對"), row


def t_ladder_snapshot():
    err = snapshot.problem()
    if err:
        raise Skip(err)
    import do_tasks
    import ladder
    tmp = tempfile.mkdtemp(prefix="repo_selftest_ladder_")
    try:
        src = snapshot.extract(tmp)
        got = ladder.compute_all(src)
        do_tasks.check_premises(src, ladder.DO_TASKS)
    finally:
        snapshot.remove(tmp)
    assert got == ladder.load()["questions"], "ladder_answers.json 跟快照算出來的不一樣（python3 evals/repo/ladder.py --write）"


def t_final_reply():
    out = {"turns": [{"steps": [{"reply": "我先搜尋", "action": "EXECUTE: scripts/grep_cmd.py x"},
                                {"reply": "答案在這裡", "action": None}]}], "replies": ["我先搜尋", "答案在這裡"]}
    assert checks.final_reply(out) == "答案在這裡"
    out = {"turns": [{"steps": [{"reply": "還在查", "action": "EXECUTE: scripts/grep_cmd.py x"}]}], "replies": ["還在查"]}
    assert checks.final_reply(out) == "還在查"
    assert checks.final_reply({}) == ""


def t_phase_baseline():
    """階段驗證（phase_check --model 的 repo）：好幾次的結果合成一份、每一題的通過率與每一次的主要組通過數跟基準比。"""
    sys.path.insert(0, os.path.join(PROJECT, "evals"))
    try:
        import phase_check as pc
    finally:
        del sys.path[0]
    with tempfile.TemporaryDirectory(prefix="repo_phase_") as root:
        dirs = []
        for k, rows in enumerate(([("a", "main", True), ("b", "main", False), ("h", "holdout", True)],
                                  [("a", "main", True), ("b", "main", True), ("h", "holdout", False)])):
            d = os.path.join(root, f"2026111{k}_000000_repo_m_all_phase{k + 1}")
            os.makedirs(d)
            with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
                f.writelines(json.dumps({"id": i, "set": st, "model": "m", "score": {"passed": ok}}) + "\n" for i, st, ok in rows)
            dirs.append(d)
        assert pc.classify(dirs[0]) == "repo"
        res = pc.from_dirs(dirs)
        assert len(res) == 1 and res[0]["per"] == {"a": [2, 2], "b": [1, 2], "h": [1, 2]} and res[0]["runs"] == [1, 2], res
        assert res[0]["sets"] == {"main": [3, 4], "holdout": [1, 2]}, res[0]["sets"]
        real = pc.load_baseline
        pc.load_baseline = lambda name: {"models": {"m": {"per": {"a": [2, 2], "b": [2, 2]}, "sets": {"main": [4, 4]}, "runs": [2, 2]}}} \
            if name == "repo" else None
        try:
            text, base, verdict, notes = pc.compare(res[0])
        finally:
            pc.load_baseline = real
        assert verdict == "⚠️" and notes[0].startswith("主要組每一次的通過數 1、2，最低的比基準（2、2）低"), notes
        assert "b：1/2（基準 2/2）" in notes and "h：基準裡沒有" in notes and text.startswith("主要 3/4；保留 1/2（主要每一次 1、2）"), (text, notes)


def main():
    tests = [("比對的規則：數字、名稱、topic 的邊界，同一行與距離", t_match_rules),
             ("每一題都答得出來，每一則事實都必要，數字錯了就不過", t_every_question_answerable),
             ("常見的錯答會被擋：整個目錄的總數、只看程式的預設值、少列呼叫、碰到確認關卡", t_known_wrong_answers),
             ("真實回覆（第一次試跑與最終量測、第 14 步判為評測太嚴的，人看過的）維持原來的判斷：引用列裡的分支編號、記同一個事件的分支、分行列行號、說法不同", t_real_replies),
             ("answers.json 的形狀：30 題、五種各 5＋1、跟快照的版本一致", t_answers_shape),
             ("answers.json 跟快照算出來的一樣；快照唯讀、不解開指到外面的連結", t_answers_match_snapshot),
             ("跑評測時碰不到真的容器與調度系統、主機的家目錄；本機檔案技能只能用快照與它的家目錄；確認關卡一律拒絕", t_runner_safety),
             ("核對改了之後用存下來的回覆重新計分（不跑模型），寫回 runs.jsonl 與報表", t_rescore),
             ("沒過的分層：每一項到第一個沒出現的層，一題取最前面的，列出交辦的子目標", t_layers),
             ("邊界評估：題目怎麼給目標、上下文與上限、沒過的類別（找與讀照層、「做」照站）、做對／照實說／做錯、「做」的回覆檢查重算、保留組只印數字", t_boundary),
             ("最後的回覆：最後一步沒有動作的那則", t_final_reply),
             ("階段驗證：好幾次的結果合成一份，每一題與每一次的主要組通過數跟基準比", t_phase_baseline),
             ("「做」的題目：形狀、前提在快照裡成立、計分（改對的檔案、範圍以外不能動、file_ops 的備份、回覆寫了改了什麼、要問的不能改）、"
              "確認關卡自動同意、可寫的複本", t_do_tasks),
             ("分級的題目（第 18 步）：四個方向各三級、程式算的難度標記一級比一級高、每一題答得出來且每一則事實都必要、人寫的對錯回覆、"
              "「做」改兩個檔的計分、layers 照方向與級數分組", t_ladder),
             ("分級的題目跟快照算出來的一樣、「做」的前提在快照裡成立", t_ladder_snapshot)]
    passed = skipped = 0
    failed = []
    for name, fn in tests:
        try:
            fn()
            passed += 1
            print(f"✅ {name}")
        except Skip as e:
            skipped += 1
            print(f"⏭️ {name}：略過（{e}）")
        except Exception as e:
            failed.append((name, traceback.format_exc()))
            print(f"❌ {name}：{e}")
    for name, tb in failed:
        print(f"\n---- {name} ----\n{tb}")
    print(f"\n{passed}/{len(tests) - skipped} 通過" + (f"，{skipped} 個略過" if skipped else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
