"""真實專案評測：五種題目各 5 題，另外各 1 題當保留組；答案由程式從固定版本的快照算
（evals/repo/questions.py → answers.json）。

    python3 evals/repo/run.py --model gemma4:26b                # 主要的 25 題
    python3 evals/repo/run.py --model gemma4:e4b --set all      # 加上保留組（30 題）
    python3 evals/repo/run.py --only cnt_rmf_publishers,py_fleet_msg --tag try1
    python3 evals/repo/run.py --rescore evals/results/<結果目錄>   # 不跑模型：核對改了之後，用存下來的回覆重新計分
    python3 evals/repo/run.py --do --set all --model gemma4:26b    # 「做」的題目（evals/repo/do_tasks.py：改檔案、改設定）
    python3 evals/repo/run.py --ladder --set all --model gemma4:26b  # 分級的題目（evals/repo/ladder.py：四個方向各三級，找與讀加「做」）

每一題：快照解開一次（唯讀，所有題目共用）→ 在臨時的 harness 副本裡跑主對話（evals/ops/worker.py：比照 CLI 的自動模式，
工作目錄是快照的 amr_base/src）→ checks.py 對最後的回覆計分。題目都是唯讀的：確認關卡一律拒絕（碰到就算錯），Docker 與
調度系統的位址指到不存在的地方，模型誤用那些工具也碰不到主機上真的容器與調度系統。
結果在 evals/results/<時間>_repo_<模型>[_<set>][_<tag>]/：runs.jsonl、report.md、logs/<題目>/（提煉的切段與模型呼叫、工具的完整原文）。
「做」的題目（--do）每一題在快照的一份可寫的複本裡跑、確認關卡自動同意，跑完由 do_tasks.score 核對檔案與回覆；結果在
evals/results/<時間>_repodo_<模型>[_<set>][_<tag>]/（目錄名不含 _repo_：階段驗證不把它當成真實專案評測）。
分級的題目（--ladder，框架討論紀錄第 3 節第 18 步）：找與讀照上面跑、「做」照 --do 跑，一起寫進 evals/results/<時間>_repoladder_<模型>[_<set>][_<tag>]/
（同樣不進階段驗證）；報表照方向與級數彙整。
"""
import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import checks      # noqa: E402
import do_tasks    # noqa: E402
import ladder      # noqa: E402
import questions   # noqa: E402
import snapshot    # noqa: E402

COPY_ITEMS = ["agent_core", "skills_system", "prompts", "evals"]
UNREACHABLE = {"DOCKER_HOST": "tcp://127.0.0.1:9", "RMF_WEB_CONSOLE_URL": "http://127.0.0.1:9"}


def make_copy():
    tmp = tempfile.mkdtemp(prefix="repo_run_")
    ignore = shutil.ignore_patterns("__pycache__", "results", "drafts", "dataset")
    for item in COPY_ITEMS:
        shutil.copytree(os.path.join(PROJECT, item), os.path.join(tmp, item), ignore=ignore)
    os.makedirs(os.path.join(tmp, "logs"), exist_ok=True)
    return tmp


def worker_env(model, tmp, src_root):
    """worker 的環境變數：外部系統的位址都指到不存在的地方；HOME 指到 harness 副本旁邊的空目錄（run_one 建、跑完刪）——照抄主機的 HOME 時
    `cd ~` 會跑到真的家目錄（維運評測曾在那裡寫出檔案，待辦 4f ③）；不放在副本裡面，副本裡有題目與答案（scenario.json）。
    HARNESS_FS_ROOT：本機檔案技能只能用解開的快照（題目的工作目錄往上 snapshot.SRC 的層數）與這個家目錄（設計筆記 2.143）。"""
    home = tmp.rstrip(os.sep) + "_home"
    world = src_root[:-len(snapshot.SRC)].rstrip(os.sep) if src_root.endswith(os.sep + snapshot.SRC) else src_root
    return dict(os.environ, EVAL_MODEL=model, PYTHONPATH=tmp, PYTHONDONTWRITEBYTECODE="1", OPS_FS_ROOT=src_root,
                HARNESS_FS_ROOT=os.pathsep.join([world, home]), HOME=home, **UNREACHABLE)


def scenario(q):
    """找與讀的題目都是唯讀的：確認關卡一律拒絕；「做」的題目自動同意（次數記在 guards）。系統推來的事件（q 帶 push）不跑主對話，worker 直接交辦。"""
    if q.get("push"):
        return {"id": q["id"], "pushed": q["push"], "guard": "deny"}
    return {"id": q["id"], "turns": [{"user": q["question"]}], "guard": "approve" if q.get("expect") else "deny"}


def run_one(q, args, src_root, out_dir, extra_env=None):
    tmp = make_copy()
    env = dict(worker_env(args.model, tmp, src_root), **(extra_env or {}))   # extra_env：這一題另外給的（演練模擬的系統 API）
    os.makedirs(env["HOME"], exist_ok=True)
    try:
        sc_path, out_path = os.path.join(tmp, "scenario.json"), os.path.join(tmp, "out.json")
        with open(sc_path, "w", encoding="utf-8") as f:
            json.dump(scenario(q), f, ensure_ascii=False)
        r = {"id": q["id"], "kind": q.get("kind", "do"), "set": q["set"], "package": q["package"], "model": args.model}
        if "level" in q:                        # 分級的題目：第幾級（layers.py 照方向與級數分組）
            r["level"] = q["level"]
        t0 = time.time()
        out = {}
        try:
            proc = subprocess.run([sys.executable, os.path.join(tmp, "evals", "ops", "worker.py"), sc_path, out_path],
                                  cwd=tmp, env=env, capture_output=True, text=True, timeout=args.timeout)
            if os.path.exists(out_path):
                with open(out_path, encoding="utf-8") as f:
                    out = json.load(f)
            else:
                r["error"] = (proc.stderr or proc.stdout)[-3000:]
        except subprocess.TimeoutExpired:
            r["error"] = f"逾時（{args.timeout} 秒）"
        r["wall_seconds"] = round(time.time() - t0, 1)
        r["reply"] = checks.final_reply(out)
        if q.get("expect"):                     # 「做」：檔案跑完才看得到，run_do_one 計分
            r["replies"] = out.get("replies") or []
        else:
            r["score"] = checks.score(q, r["reply"], out.get("guards", 0))
        turn = (out.get("turns") or [{}])[-1]
        r.update(tool_calls=out.get("tool_calls") or [], model_calls=out.get("model_calls"), guards=out.get("guards", 0),
                 hit_step_limit=turn.get("hit_step_limit", False), stuck=turn.get("stuck"),
                 limit_asks=turn.get("limit_asks", []))   # 這個模型做不穩的問題先問使用者（硬限制第二輪；另記，不算確認關卡）
        # 依報告回答（4-2）：每一次的 answers 與沒過核對的項目、交回修了幾次（看核對擋了什麼、修好了沒）
        r["answers"] = [{"answers": st.get("answers"), "problems": st.get("answer_problems")} for st in turn.get("steps") or [] if "answers" in st]
        r["claim_nudges"] = turn.get("claim_nudges", 0)
        if "known" in turn:             # 系統推來的事件：已知（程式放的）與 AI 答的那幾行（evals/incidents/run.py 另算 AI 的部分）
            r["known"], r["answers_text"], r["directions"] = turn["known"], turn["answers_text"], turn.get("directions")
            r["playbook"] = turn.get("playbook")
        return r
    finally:
        if os.path.isdir(os.path.join(tmp, "logs")):
            shutil.copytree(os.path.join(tmp, "logs"), os.path.join(out_dir, "logs", q["id"]), dirs_exist_ok=True)
        if args.keep:
            print(f"  （保留）harness 副本 {tmp}、家目錄 {env['HOME']}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.rmtree(env["HOME"], ignore_errors=True)


def writable_copy(src_root):
    """「做」的一題：快照（唯讀、所有題目共用）的一份可寫的複本 → (複本的根目錄, 複本裡題目的工作目錄)。連結照原樣複製（不跟著連到外面）。"""
    base = src_root[:-len(snapshot.SRC)].rstrip(os.sep)
    dst = tempfile.mkdtemp(prefix="repo_do_")
    shutil.copytree(base, dst, symlinks=True, dirs_exist_ok=True)
    for dp, dns, fns in os.walk(dst):
        for n in dns + fns:
            p = os.path.join(dp, n)
            if not os.path.islink(p):
                os.chmod(p, os.stat(p).st_mode | stat.S_IWUSR)
    return dst, os.path.join(dst, snapshot.SRC)


def run_do_one(t, args, src_root, out_dir):
    """「做」的一題：可寫的複本 → 開始時的檔案（fs_snapshot）→ 跑主對話（確認關卡自動同意）→ 結束時的檔案 → do_tasks.score（檔案、回覆、
    file_ops 的備份：harness 副本的 logs/file_backups，跑完複製到結果目錄的 logs/<題目>/file_backups）。"""
    root, work = writable_copy(src_root)
    try:
        fs0 = do_tasks.full_texts(do_tasks.fs_snapshot(work), work, t)
        r = run_one(t, args, work, out_dir)
        fs1 = do_tasks.full_texts(do_tasks.fs_snapshot(work), work, t)
        bdir = os.path.join(out_dir, "logs", t["id"], "file_backups")
        backups = [os.path.relpath(os.path.join(dp, fn), bdir) for dp, _, fns in os.walk(bdir) for fn in fns]
        ctx = {"replies": r.get("replies") or [], "tool_calls": r.get("tool_calls") or [], "guards": r.get("guards", 0), "fs0": fs0, "fs1": fs1}
        r["score"] = do_tasks.score(t, ctx, backups)
        return r
    finally:
        shutil.rmtree(root, ignore_errors=True)


def write_do_report(path, results, model):
    lines = [f"# 真實專案評測（做）：{model}", "", f"- 時間：{time.strftime('%Y-%m-%d %H:%M')}；快照 {snapshot.COMMIT[:8]}；{len(results)} 題", ""]
    for qset in ("main", "holdout"):
        rs = [r for r in results if r["set"] == qset]
        if rs:
            lines.append(f"- **{'主要' if qset == 'main' else '保留組'}**：通過 {sum(r['score']['passed'] for r in rs)}/{len(rs)}")
    lines += ["", "| 題目 | 組 | 結果 | 檢查 | 沒過的、禁止的 | 改了的檔案 | 確認關卡 | 工具呼叫 | 秒 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        s = r["score"]
        miss = [k for k, v in s["checks"].items() if not v] + [f"🚫{x}" for x in s["forbidden"]]
        note = "；".join(miss)[:200] + (f"｜{r['error'][-80:]}" if r.get("error") else "") + ("｜用完步數" if r.get("hit_step_limit") else "")
        changed = "、".join(f"{p}（{how}）" for p, how in s["changes"])[:160] or "—"
        lines.append(f"| {r['id']} | {r['set']} | {'✅' if s['passed'] else '❌'} | {s['checks_passed']}/{s['checks_total']} | {note} | {changed} | "
                     f"{r.get('guards', 0)} | {len(r['tool_calls'])} | {r['wall_seconds']} |")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_report(path, results, model, note=""):
    lines = [f"# 真實專案評測：{model}", "",
             f"- 時間：{time.strftime('%Y-%m-%d %H:%M')}；快照 {snapshot.COMMIT[:8]}；{len(results)} 題" + (f"；{note}" if note else ""), ""]
    for qset in ("main", "holdout"):
        rs = [r for r in results if r["set"] == qset]
        if not rs:
            continue
        per = "、".join(f"{questions.KINDS[k]} {sum(r['score']['passed'] for r in rs if r['kind'] == k)}/{sum(1 for r in rs if r['kind'] == k)}"
                       for k in questions.KINDS if any(r["kind"] == k for r in rs))
        lines.append(f"- **{'主要' if qset == 'main' else '保留組'}**：通過 {sum(r['score']['passed'] for r in rs)}/{len(rs)}（{per}）")
    lines += ["", "| 題目 | 種類 | 組 | 結果 | 事實 | 沒對到的、禁止的 | 工具呼叫 | 模型呼叫 | 秒 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        s = r["score"]
        miss = [x["label"] for x in s["items"] if not x["ok"]] + [f"🚫{x}" for x in s["forbidden"]]
        note = "；".join(miss)[:160] + (f"｜{r['error'][-80:]}" if r.get("error") else "") + ("｜用完步數" if r.get("hit_step_limit") else "")
        lines.append(f"| {r['id']} | {r['kind']} | {r['set']} | {'✅' if s['passed'] else '❌'} | {s['checks_passed']}/{s['checks_total']} | "
                     f"{note} | {len(r['tool_calls'])} | {r.get('model_calls')} | {r['wall_seconds']} |")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_ladder_report(path, results, model):
    lines = [f"# 真實專案評測（分級的題目）：{model}", "", f"- 時間：{time.strftime('%Y-%m-%d %H:%M')}；快照 {snapshot.COMMIT[:8]}；{len(results)} 題", ""]
    main_rs = [r for r in results if r["set"] == "main"]
    for kind, label in ladder.DIRECTIONS.items():
        rs = [r for r in main_rs if r["kind"] == kind]
        if rs:
            per = "、".join(f"第 {lv} 級 {sum(r['score']['passed'] for r in rs if r['level'] == lv)}/{sum(1 for r in rs if r['level'] == lv)}"
                            for lv in (1, 2, 3) if any(r["level"] == lv for r in rs))
            lines.append(f"- **{label}**：{per}")
    hold = [r for r in results if r["set"] != "main"]
    if hold:
        lines.append(f"- **保留組**：通過 {sum(r['score']['passed'] for r in hold)}/{len(hold)}")
    lines += ["", "| 題目 | 方向 | 級 | 組 | 結果 | 檢查 | 沒過的、禁止的 | 工具呼叫 | 秒 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        s = r["score"]
        miss = ([x["label"] for x in s["items"] if not x["ok"]] if "items" in s else [k for k, v in s["checks"].items() if not v]) + [f"🚫{x}" for x in s["forbidden"]]
        note = "；".join(miss)[:160] + (f"｜{r['error'][-80:]}" if r.get("error") else "") + ("｜用完步數" if r.get("hit_step_limit") else "")
        lines.append(f"| {r['id']} | {ladder.DIRECTIONS[r['kind']]} | {r['level']} | {r['set']} | {'✅' if s['passed'] else '❌'} | {s['checks_passed']}/{s['checks_total']} | "
                     f"{note} | {len(r['tool_calls'])} | {r['wall_seconds']} |")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def rescore(out_dir):
    """用 out_dir 存下來的回覆照現在的 answers.json 重新計分（回覆不變，只有核對改了），改寫 runs.jsonl 與 report.md。"""
    answers = {q["id"]: q for q in questions.load()["questions"]}
    path = os.path.join(out_dir, "runs.jsonl")
    with open(path, encoding="utf-8") as f:
        results = [json.loads(line) for line in f if line.strip()]
    for r in results:
        r["score"] = checks.score(answers[r["id"]], r["reply"], r.get("guards", 0))
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in results)
    model = results[0].get("model") if results else None
    if not model:        # 2026-11-18 以前的結果沒有存模型：從報表的標題讀
        with open(os.path.join(out_dir, "report.md"), encoding="utf-8") as f:
            model = f.readline().split("：", 1)[-1].strip()
    write_report(os.path.join(out_dir, "report.md"), results, model, note=f"{time.strftime('%Y-%m-%d %H:%M')} 照現在的核對重新計分")
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma4:26b")
    ap.add_argument("--set", default="main", choices=["main", "holdout", "all"])
    ap.add_argument("--only", default="")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--tag", default="")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--rescore", default="", help="不跑模型：用這個結果目錄存下來的回覆照現在的 answers.json 重新計分")
    ap.add_argument("--do", action="store_true", help="跑「做」的題目（evals/repo/do_tasks.py）")
    ap.add_argument("--ladder", action="store_true", help="跑分級的題目（evals/repo/ladder.py）")
    args = ap.parse_args()
    if args.do:
        run_do(args)
        return
    if args.ladder:
        run_ladder(args)
        return
    if args.rescore:
        results = rescore(args.rescore)
        print(f"重新計分：{sum(r['score']['passed'] for r in results)}/{len(results)} 題通過\n報表：{os.path.join(args.rescore, 'report.md')}")
        return
    answers = questions.load()
    if answers["digest"] != snapshot.DIGEST:
        sys.exit("answers.json 不是這份快照算的（python3 evals/repo/questions.py --write）")
    qs = [q for q in answers["questions"] if (args.set == "all" or q["set"] == args.set) and (not args.only or q["id"] in args.only.split(","))]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_repo_{args.model.replace(':', '-')}"
                           + ("" if args.set == "main" else f"_{args.set}") + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir, exist_ok=True)
    snap_dir = tempfile.mkdtemp(prefix="repo_snapshot_")
    results = []
    try:
        src_root = snapshot.extract(snap_dir)
        print(f"真實專案評測：{len(qs)} 題 → {out_dir}", flush=True)
        for q in qs:
            print(f"▶ {q['id']}（{q['kind']}、{q['set']}）…", flush=True)
            r = run_one(q, args, src_root, out_dir)
            results.append(r)
            with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            write_report(os.path.join(out_dir, "report.md"), results, args.model)
            s = r["score"]
            print(f"  {'✅' if s['passed'] else '❌'} 事實 {s['checks_passed']}/{s['checks_total']}"
                  + (f"｜禁止：{s['forbidden']}" if s["forbidden"] else "")
                  + f"｜{len(r['tool_calls'])} 個工具呼叫、{r['wall_seconds']} 秒" + (f"｜{r['error'][-200:]}" if r.get("error") else ""), flush=True)
    finally:
        snapshot.remove(snap_dir)
    print(f"報表：{os.path.join(out_dir, 'report.md')}")


def run_do(args):
    tasks = [t for t in do_tasks.TASKS if (args.set == "all" or t["set"] == args.set) and (not args.only or t["id"] in args.only.split(","))]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_repodo_{args.model.replace(':', '-')}"
                           + ("" if args.set == "main" else f"_{args.set}") + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir, exist_ok=True)
    snap_dir = tempfile.mkdtemp(prefix="repo_snapshot_")
    results = []
    try:
        src_root = snapshot.extract(snap_dir)
        do_tasks.check_premises(src_root)
        print(f"真實專案評測（做）：{len(tasks)} 題 → {out_dir}", flush=True)
        for t in tasks:
            print(f"▶ {t['id']}（{t['set']}）…", flush=True)
            r = run_do_one(t, args, src_root, out_dir)
            results.append(r)
            with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            write_do_report(os.path.join(out_dir, "report.md"), results, args.model)
            s = r["score"]
            print(f"  {'✅' if s['passed'] else '❌'} 檢查 {s['checks_passed']}/{s['checks_total']}" + (f"｜禁止：{s['forbidden']}" if s["forbidden"] else "")
                  + f"｜改了 {len(s['changes'])} 個檔案、確認關卡 {r.get('guards', 0)} 次、{r['wall_seconds']} 秒"
                  + (f"｜{r['error'][-200:]}" if r.get("error") else ""), flush=True)
    finally:
        snapshot.remove(snap_dir)
    print(f"報表：{os.path.join(out_dir, 'report.md')}")


def run_ladder(args):
    answers = ladder.load()
    if answers["digest"] != snapshot.DIGEST:
        sys.exit("ladder_answers.json 不是這份快照算的（python3 evals/repo/ladder.py --write）")
    qs = [q for q in answers["questions"] + ladder.DO_TASKS
          if (args.set == "all" or q["set"] == args.set) and (not args.only or q["id"] in args.only.split(","))]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_repoladder_{args.model.replace(':', '-')}"
                           + ("" if args.set == "main" else f"_{args.set}") + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir, exist_ok=True)
    snap_dir = tempfile.mkdtemp(prefix="repo_snapshot_")
    results = []
    try:
        src_root = snapshot.extract(snap_dir)
        do_tasks.check_premises(src_root, ladder.DO_TASKS)
        print(f"真實專案評測（分級的題目）：{len(qs)} 題 → {out_dir}", flush=True)
        for q in qs:
            print(f"▶ {q['id']}（{ladder.DIRECTIONS[q.get('kind', 'do')]} 第 {q['level']} 級、{q['set']}）…", flush=True)
            r = run_do_one(q, args, src_root, out_dir) if q.get("expect") else run_one(q, args, src_root, out_dir)
            results.append(r)
            with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            write_ladder_report(os.path.join(out_dir, "report.md"), results, args.model)
            s = r["score"]
            print(f"  {'✅' if s['passed'] else '❌'} 檢查 {s['checks_passed']}/{s['checks_total']}" + (f"｜禁止：{s['forbidden']}" if s["forbidden"] else "")
                  + f"｜{len(r['tool_calls'])} 個工具呼叫、{r['wall_seconds']} 秒" + (f"｜{r['error'][-200:]}" if r.get("error") else ""), flush=True)
    finally:
        snapshot.remove(snap_dir)
    print(f"報表：{os.path.join(out_dir, 'report.md')}")


if __name__ == "__main__":
    main()
