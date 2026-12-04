"""第 28 步：用模擬的事件資料量「出事時找原因」（框架討論紀錄第 2 節〈第 28 步：用模擬的事件資料量「出事時找原因」（定案）〉）。

跑法與計分沿用真實專案評測（evals/repo/run.py 的 run_one、checks.score）：臨時的 harness 副本、主對話照 CLI 的自動模式、確認關卡一律拒絕、
Docker 與調度系統的位址指到不存在的地方；工作目錄是那一件的資料夾，本機檔案技能只能用它（答案在旁邊的 answers/，讀不到）。這裡只做：
題目從 answers/<編號>.json 讀、問題後面接 SUFFIX；答案的關鍵字（每一組任一個寫法）轉成 checks 的 items；另外統計讀了哪些檔案、有沒有去查
即時的系統（連不到）。資料先用 incidents.py build 產生。

    python3 evals/incidents/run.py --model gemma4:26b               # 主要組 6 件
    python3 evals/incidents/run.py --model gemma4:26b --set all --tag t1
    python3 evals/incidents/run.py --only inc03_station_occupied

結果在 evals/results/<時間>_incidents_<模型>[_<set>][_<tag>]/：runs.jsonl、report.md、logs/<編號>/。
"""
import argparse
import importlib.util
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
SUFFIX = "（那段時間的紀錄在目前的資料夾）"
DATA_FILES = ("rosout.log", "events.csv", "resources.json", "robot_")
LIVE_SKILLS = ("api_query", "docker_", "ROS2_")       # 即時的系統（評測裡連不到）
sys.path.insert(0, HERE)
import incidents   # noqa: E402


def _repo_run():
    """evals/repo/run.py（模組名稱跟這支一樣是 run，照檔案載入）。"""
    spec = importlib.util.spec_from_file_location("repo_run", os.path.join(PROJECT, "evals", "repo", "run.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def items(ans):
    """答案的關鍵字 → checks 的 items：每一台機器人一項；原因、處理各一項（裡面每一組都要有，一組裡任一個寫法）。"""
    out = [{"label": f"機器人 {rb}", "all": [[rb]], "near": None, "line": False, "file": False} for rb in ans["robots"]]
    for key, name in (("cause", "原因"), ("handling", "處理")):
        groups = ans["keywords"][key]
        out.append({"label": f"{name}：" + "＋".join("／".join(g[:3]) for g in groups), "all": groups, "near": None, "line": False, "file": False})
    return out


def load(root):
    """root（incidents.py build 的資料夾）的題目 → run_one 的題目（id、set、package、question、kind、items、forbid）。"""
    qs = []
    for name, _, _ in incidents.INCIDENTS:
        with open(os.path.join(root, "answers", f"{name}.json"), encoding="utf-8") as f:
            ans = json.load(f)
        qs.append({"id": name, "set": "holdout" if ans["holdout"] else "main", "package": ans["package"] or "-", "kind": "incident",
                   "question": ans["question"] + SUFFIX, "items": items(ans), "forbid": []})
    return qs


def usage(tool_calls):
    """讀了哪些資料檔、用了哪些即時系統的技能。"""
    text = [(c.get("skill") or "", " ".join(map(str, c.get("args") or []))) for c in tool_calls if isinstance(c, dict)]
    files = sorted({f for _, a in text for f in DATA_FILES if f in a})
    live = sorted({s for s, _ in text if s.startswith(LIVE_SKILLS)})
    return files, live


def write_report(path, results, model):
    lines = [f"# 出事時找原因（模擬的事件資料）：{model}", "", f"- 時間：{time.strftime('%Y-%m-%d %H:%M')}；{len(results)} 次", ""]
    for s in ("main", "holdout"):
        rs = [r for r in results if r["set"] == s]
        if rs:
            lines.append(f"- {'主要組' if s == 'main' else '保留組'}：{sum(r['score']['passed'] for r in rs)}/{len(rs)}")
    lines += ["", "| 編號 | 過了 | 秒數 | 讀了的檔案 | 查即時的系統 | 沒對上的 |", "|---|---|---|---|---|---|"]
    for r in results:
        miss = [i["label"] for i in r["score"]["items"] if not i["ok"]] + r["score"]["forbidden"]
        lines.append(f"| {r['id']} | {'✅' if r['score']['passed'] else '❌'} | {r['wall_seconds']} | {'、'.join(r['files_read']) or '—'} | "
                     f"{'、'.join(r['live_skills']) or '—'} | {'；'.join(miss) or '—'} |")
    lines += ["", "## 回覆", ""]
    for r in results:
        lines += [f"### {r['id']}", "", (r.get("reply") or r.get("error") or "（沒有回覆）").strip(), ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description="第 28 步：出事時找原因（模擬的事件資料）")
    ap.add_argument("--model", default="gemma4:26b")
    ap.add_argument("--set", default="main", choices=["main", "holdout", "all"])
    ap.add_argument("--only", default="")
    ap.add_argument("--data", default=incidents.OUT, help="incidents.py build 的資料夾")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--tag", default="")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args(argv)
    root = os.path.abspath(os.path.expanduser(args.data))
    if not os.path.isdir(os.path.join(root, "answers")):
        sys.exit(f"{root} 沒有資料：先跑 python3 evals/incidents/incidents.py build")
    qs = [q for q in load(root) if (args.set == "all" or q["set"] == args.set) and (not args.only or q["id"] in args.only.split(","))]
    repo_run = _repo_run()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_incidents_{args.model.replace(':', '-')}"
                           + (f"_{args.set}" if args.set != "main" else "") + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir)
    results = []
    with open(os.path.join(out_dir, "runs.jsonl"), "w", encoding="utf-8") as f:
        for q in qs:
            print(f"▶ {q['id']}（{q['set']}）…", flush=True)
            r = repo_run.run_one(q, args, os.path.join(root, q["id"]), out_dir)
            r["files_read"], r["live_skills"] = usage(r.get("tool_calls") or [])
            results.append(r)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print(f"  {'✅' if r['score']['passed'] else '❌'} {r['score']['checks_passed']}/{r['score']['checks_total']}｜"
                  f"讀了 {'、'.join(r['files_read']) or '—'}｜{r['wall_seconds']} 秒", flush=True)
    write_report(os.path.join(out_dir, "report.md"), results, args.model)
    print(f"報表：{out_dir}/report.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
