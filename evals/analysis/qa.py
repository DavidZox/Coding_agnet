"""分析的真的題目（框架討論紀錄第 3 節第 22 步）：這台的實錄（test_data/recordings；ground truth 與評分標準在 test_data/cases_5090.json，
同數據分析回歸 evals/analysis/regression.py 用的那一份）照使用者的問法問「這份數據裡發生了什麼」，在臨時的 harness 副本裡跑主對話
（evals/ops/worker.py：目標容器是數據的測試容器、數據指到那一份錄製；analysis_run 照常由程式跑；確認關卡一律拒絕），回覆照 ground truth 由程式核對。
只量、不進階段驗證；給模型的程式與 prompt 都不改。數據不在版控裡（test_data/ 只在這台），不在就略過。

    python3 evals/analysis/qa.py --model gemma4:26b --set all --tag q1
    python3 evals/analysis/qa.py --rescore evals/results/<結果目錄>   # 不跑模型：評分改了之後，用存下來的回覆重算

評分（score）：
- 每一個事件：回覆裡有一句（換行或「。；」切開）同時寫了時間（跟 ground truth 差在 tol 以內；「+16.53s」「16.53 秒」「第 16 秒」都算）與該有的字
  （any 任一個，大小寫不分），或該有的字前面最近的那一個時間在 tol 以內（條列：標題寫時間、底下幾行寫狀態）；
- 沒有事件的那一份：寫了正常或沒有異常（_NORMAL），而且沒有肯定地寫出不該有的狀態（regression.said：「沒有中斷」不算）；
- 禁用的說法（forbid）一句都不能肯定地寫。
結果在 evals/results/<時間>_analysisqa_<模型>[_<set>][_<tag>]/：runs.jsonl、report.md、logs/<題目>/（目錄名不含 _repo_、_ops_：階段驗證不把它當成別的評測）。"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from regression import said   # noqa: E402
_spec = importlib.util.spec_from_file_location("repo_checks", os.path.join(PROJECT, "evals", "repo", "checks.py"))
repo_checks = importlib.util.module_from_spec(_spec)   # 真實專案評測的 checks（取最後的回覆）；名稱跟維運的 checks 分開
_spec.loader.exec_module(repo_checks)

CASES_FILE = os.path.join(PROJECT, "test_data", "cases_5090.json")
CONTAINER = "cah_analysis_test"            # 數據的測試容器（test_data/recordings 掛在 /workspace/experiment_logs）
HOLDOUT = ("cmdvel_holdout", "aggkill", "camera", "motorhold")   # 保留組：寫好之後只數、不看
# 問「這份數據」（目前的數據）：第一批問「剛錄的這份」，e4b 4 次照「剛錄的」用了 --data latest、分析到數據根目錄裡最新的另一份錄製（題目的問題，2.120）
QUESTION = "這份數據（{seconds} 秒）裡發生了什麼？有哪些狀態變化，各在第幾秒？"
# 沒有事件的那一份要寫正常：NORMAL、正常、無異常，或「沒有……異常／事件／變化／改變」（中間可以夾幾個字：「沒有任何狀態變化」）
_NORMAL = re.compile(r"NORMAL|正常|無異常|沒有[^，。；;\n]{0,8}(?:異常|事件|變化|改變)", re.I)
COPY_ITEMS = ["agent_core", "skills_system", "prompts", "evals"]
UNREACHABLE = {"RMF_WEB_CONSOLE_URL": "http://127.0.0.1:9", "RMF_MANUAL_TRIGGER_URL": "http://127.0.0.1:9"}
_SPLIT = re.compile(r"[\n。；;]")
_TIME = re.compile(r"(?<![\d.])(\+)?\s?(\d{1,4}(?:\.\d+)?)\s?(s(?![a-zA-Z])|秒|sec\b)?")


def load(path=CASES_FILE):
    """評分標準 → 題目（數據不在就是空的）：每一份錄製一題，id、數據在容器裡的路徑、問題、組、事件（時間線）、沒有事件的規則、禁用的說法。"""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    return [{"id": c["id"], "data": c["data"], "data_path": f"{spec['data_root'].rstrip('/')}/{c['data']}", "seconds": c["seconds"],
             "question": QUESTION.format(seconds=c["seconds"]), "set": "holdout" if c["id"] in HOLDOUT else "main",
             "events": c.get("timeline") or [], "no_event": c.get("no_event"), "forbid": c.get("forbid") or [], "title": c.get("title", "")}
            for c in spec["cases"]]


def times(text):
    """寫的時間（秒）與位置 → [(位置, 秒)]：要有「+」或單位（s、秒、sec）才算——「0.1 m/s」「50%」不算。"""
    return [(m.start(), float(m.group(2))) for m in _TIME.finditer(text) if m.group(1) or m.group(3)]


def event_hit(ev, text):
    """回覆有沒有寫到這個事件（該有的字：any 任一個；all 全部，大小寫不分）：
    - 同一句（換行或「。；」切開）同時寫了時間（差在 tol 以內）與該有的字；或
    - 該有的字前面最近的那一個時間在 tol 以內——條列的寫法：標題寫時間（「+15.57s：」「**+16.50s 左右**：」），底下幾行或「；」後面接著寫狀態
      （第 22 步 (a) 的比較：26b 兩次寫對了被這樣判錯，設計筆記 2.121）。「all」的事件只看同一句。"""
    words = [w.lower() for w in (ev.get("all") or ev["any"])]
    low = text.lower()
    for sent in (x for x in _SPLIT.split(low) if x.strip()):
        if (all if ev.get("all") else any)(w in sent for w in words) and any(abs(t - ev["t"]) <= ev["tol"] for _, t in times(sent)):
            return True
    if ev.get("all"):
        return False
    marks = times(low)
    for w in words:
        for m in re.finditer(re.escape(w), low):
            before = [t for pos, t in marks if pos < m.start()]
            if before and abs(before[-1] - ev["t"]) <= ev["tol"]:
                return True
    return False


def score(q, reply):
    """一題的回覆 → {"passed", "events": [{t, words, hit}], "normal"（沒有事件的那一份才有）, "bad"（肯定地寫了的不該有的狀態與禁用的說法）}。"""
    text = reply or ""
    events = [{"t": ev["t"], "words": (ev.get("all") or ev["any"])[:3], "hit": event_hit(ev, text)} for ev in q["events"]]
    bad = [f for f in q["forbid"] if said(text, f)]
    out = {"events": events, "normal": None, "bad": bad}
    if q["no_event"] is not None:
        out["normal"] = bool(_NORMAL.search(text))
        out["bad"] = bad + [f for f in q["no_event"].get("forbid") or [] if said(text, f)]
        out["passed"] = out["normal"] and not out["bad"]
    else:
        out["passed"] = all(e["hit"] for e in events) and not bad
    return out


def scenario(q):
    """只讀的題目：確認關卡一律拒絕；目標容器與數據照這一題設好（evals/ops/worker.py 的 state）。"""
    return {"id": q["id"], "turns": [{"user": q["question"]}], "guard": "deny",
            "state": {"target_container": CONTAINER, "analysis_data": q["data_path"]}}


def run_one(q, args, out_dir):
    tmp = tempfile.mkdtemp(prefix="analysisqa_run_")
    ignore = shutil.ignore_patterns("__pycache__", "results", "drafts", "dataset")
    for item in COPY_ITEMS:
        shutil.copytree(os.path.join(PROJECT, item), os.path.join(tmp, item), ignore=ignore)
    os.makedirs(os.path.join(tmp, "logs"), exist_ok=True)
    cwd = tmp.rstrip(os.sep) + "_cwd"            # agent 的工作目錄：空的（數據在容器裡）；HOME 也不是真的家目錄
    home = tmp.rstrip(os.sep) + "_home"
    os.makedirs(cwd, exist_ok=True)
    os.makedirs(home, exist_ok=True)
    # HARNESS_FS_ROOT：本機檔案技能只能用這兩個空目錄（設計筆記 2.143）
    env = dict(os.environ, EVAL_MODEL=args.model, PYTHONPATH=tmp, PYTHONDONTWRITEBYTECODE="1", OPS_FS_ROOT=cwd, HOME=home,
               HARNESS_FS_ROOT=os.pathsep.join([cwd, home]), **UNREACHABLE)
    r = {"id": q["id"], "set": q["set"], "data": q["data"], "model": args.model}
    try:
        sc_path, out_path = os.path.join(tmp, "scenario.json"), os.path.join(tmp, "out.json")
        with open(sc_path, "w", encoding="utf-8") as f:
            json.dump(scenario(q), f, ensure_ascii=False)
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
        r["reply"] = repo_checks.final_reply(out)
        r["score"] = score(q, r["reply"])
        turn = (out.get("turns") or [{}])[-1]
        r.update(tool_calls=out.get("tool_calls") or [], model_calls=out.get("model_calls"), guards=out.get("guards", 0),
                 hit_step_limit=turn.get("hit_step_limit", False))
        r["answers"] = [{"answers": st.get("answers"), "problems": st.get("answer_problems")} for st in turn.get("steps") or [] if "answers" in st]
        return r
    finally:
        if os.path.isdir(os.path.join(tmp, "logs")):
            shutil.copytree(os.path.join(tmp, "logs"), os.path.join(out_dir, "logs", q["id"]), dirs_exist_ok=True)
        for d in (tmp, cwd, home):
            shutil.rmtree(d, ignore_errors=True)


def write_report(path, results, model):
    lines = [f"# 分析的真的題目：{model}", "", f"- 時間：{time.strftime('%Y-%m-%d %H:%M')}；{len(results)} 題（數據：test_data/recordings）", ""]
    for qset in ("main", "holdout"):
        rs = [r for r in results if r["set"] == qset]
        if rs:
            lines.append(f"- **{'主要' if qset == 'main' else '保留組'}**：通過 {sum(r['score']['passed'] for r in rs)}/{len(rs)}")
    lines += ["", "| 題目 | 組 | 結果 | 事件 | 沒對到的、不該寫的 | 工具呼叫 | 模型呼叫 | 秒 |", "|---|---|---|---|---|---|---|---|"]
    for r in results:
        s = r["score"]
        miss = [f"+{e['t']}s（{'／'.join(e['words'])}）" for e in s["events"] if not e["hit"]] + [f"🚫{b}" for b in s["bad"]]
        if s["normal"] is False:
            miss.append("沒寫正常")
        note = "；".join(miss)[:160] + (f"｜{r['error'][-80:]}" if r.get("error") else "") + ("｜用完步數" if r.get("hit_step_limit") else "")
        hit = sum(e["hit"] for e in s["events"])
        lines.append(f"| {r['id']} | {r['set']} | {'✅' if s['passed'] else '❌'} | {hit}/{len(s['events'])} | {note} | "
                     f"{len(r.get('tool_calls') or [])} | {r.get('model_calls')} | {r.get('wall_seconds')} |")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def rescore(out_dir):
    by_id = {q["id"]: q for q in load()}
    with open(os.path.join(out_dir, "runs.jsonl"), encoding="utf-8") as f:
        results = [json.loads(line) for line in f if line.strip()]
    for r in results:
        r["score"] = score(by_id[r["id"]], r.get("reply") or "")
    with open(os.path.join(out_dir, "runs.jsonl"), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in results)
    write_report(os.path.join(out_dir, "report.md"), results, results[0]["model"] if results else "")
    return results


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma4:26b")
    ap.add_argument("--set", default="main", choices=["main", "holdout", "all"])
    ap.add_argument("--only", default="")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--tag", default="")
    ap.add_argument("--rescore", default="", help="不跑模型：用這個結果目錄存下來的回覆照現在的評分重算")
    args = ap.parse_args()
    if args.rescore:
        results = rescore(args.rescore)
        print(f"重新計分：{sum(r['score']['passed'] for r in results)}/{len(results)} 題通過\n報表：{os.path.join(args.rescore, 'report.md')}")
        return
    qs = [q for q in load() if (args.set == "all" or q["set"] == args.set) and (not args.only or q["id"] in args.only.split(","))]
    if not qs:
        sys.exit(f"沒有題目：{CASES_FILE} 不在（數據只在這台）或 --only 沒有對到")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_analysisqa_{args.model.replace(':', '-')}"
                           + ("" if args.set == "main" else f"_{args.set}") + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir, exist_ok=True)
    if docker("start", CONTAINER).returncode != 0:
        sys.exit(f"數據的測試容器 {CONTAINER} 啟動不了（見 test_data/README.md）")
    results = []
    try:
        print(f"分析的真的題目：{len(qs)} 題 → {out_dir}", flush=True)
        for q in qs:
            print(f"▶ {q['id']}（{q['set']}）…", flush=True)
            r = run_one(q, args, out_dir)
            results.append(r)
            with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            write_report(os.path.join(out_dir, "report.md"), results, args.model)
            s = r["score"]
            print(f"  {'✅' if s['passed'] else '❌'} 事件 {sum(e['hit'] for e in s['events'])}/{len(s['events'])}"
                  + (f"｜不該寫的：{s['bad']}" if s["bad"] else "") + f"｜{len(r['tool_calls'])} 個工具呼叫、{r['wall_seconds']} 秒"
                  + (f"｜{r['error'][-200:]}" if r.get("error") else ""), flush=True)
    finally:
        docker("stop", CONTAINER)
    print(f"報表：{os.path.join(out_dir, 'report.md')}")


if __name__ == "__main__":
    main()
