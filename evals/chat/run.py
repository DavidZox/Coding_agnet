"""評測：主對話的情境（scenarios.py）照順序跑，看成功率、呼叫次數、token 與時間。

    python3 evals/chat/run.py                          # 全部情境 × 1 次
    python3 evals/chat/run.py --runs 5                 # 每個情境跑 5 次（temperature 0.2 仍有隨機性，建議 ≥5）
    python3 evals/chat/run.py --only fleet_battery,fleet_followup
    python3 evals/chat/run.py --fake                   # 假模型，只驗證評測流程本身（幾秒鐘）
    python3 evals/chat/run.py --suite now --run ~/cah_eval/rmf_sim/runs/<時間> --runs 3
                                                       # 錄下來的那一秒（〈問現況〉第 0 步；now_world.py）：先算好答案存成 now.json 再跑
    python3 evals/chat/run.py --suite anchors --runs 3     # 錨點：手冊的每一節都有固定的題目守著（evals/anchors/<領域>.md；報表多一張照手冊的節與種類分的表）
    python3 evals/chat/run.py --suite anchors --only RMF-Q5,RMF-Q2-01      # 只跑一節、幾題（編號的開頭也行）
    python3 evals/chat/run.py --suite mixed --runs 3   # 一句話說到兩個地方的東西（〈再確認〉）
    python3 evals/chat/run.py --suite again --runs 3   # 剛問過又問（〈時效〉）
    python3 evals/chat/run.py --rejudge evals/results/<結果目錄>
                                                       # 不叫模型：存的回覆照現在的判法重判（錄下來的那一秒重算答案），寫成新的結果目錄

每一次都在臨時目錄複製一份專案（agent_core、skills_system、prompts、evals）來跑，
不會動到正式的 logs/。結果寫到 evals/results/<時間>/：runs.jsonl（每一次的完整紀錄，含每一步的
thought／reply／action 與每次模型呼叫的耗時）與 report.md（彙整表）。改 prompt、門檻或切換邏輯之後重跑一次，
跟上一次的 report.md 比，才知道是變好還是變壞。"""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJECT)
from evals.chat import now_world  # noqa: E402
from evals.anchors import table  # noqa: E402
from evals.chat.scenarios import AGAIN_SCENARIOS, MIXED_SCENARIOS, NOW_FILE, ROBUST_SCENARIOS, SCENARIOS, anchor_scenarios, anchors, now_scenarios  # noqa: E402

COPY_ITEMS = ["agent_core", "skills_system", "prompts", "evals"]
POOLS = {"main": SCENARIOS, "robust": ROBUST_SCENARIOS, "mixed": MIXED_SCENARIOS, "again": AGAIN_SCENARIOS, "anchors": anchor_scenarios()}       # now 照錄的那一次算（now_scenarios）


def make_copy():
    tmp = tempfile.mkdtemp(prefix="agent_eval_")
    ignore = shutil.ignore_patterns("__pycache__", "results", "drafts")
    for item in COPY_ITEMS:
        src = os.path.join(PROJECT, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(tmp, item), ignore=ignore)
        elif os.path.exists(src):
            shutil.copy2(src, os.path.join(tmp, item))
    os.makedirs(os.path.join(tmp, "logs"), exist_ok=True)
    return tmp


def run_one(scenario_id, args):
    tmp = make_copy()
    out_path = os.path.join(tmp, "result.json")
    env = dict(os.environ, EVAL_MODEL=args.model, AGENT_PERF_LOG="1",
               PYTHONPATH=tmp, PYTHONDONTWRITEBYTECODE="1")
    if args.fake:
        env["EVAL_FAKE"] = "1"
    t0 = time.time()
    try:
        proc = subprocess.run([sys.executable, os.path.join(tmp, "evals", "chat", "worker.py"), scenario_id, out_path],
                              cwd=tmp, env=env, capture_output=True, text=True, timeout=args.timeout)
        if os.path.exists(out_path):
            with open(out_path, encoding="utf-8") as f:
                result = json.load(f)
        else:
            result = {"scenario": scenario_id, "passed": False, "error": (proc.stderr or proc.stdout)[-2000:]}
    except subprocess.TimeoutExpired:
        result = {"scenario": scenario_id, "passed": False, "error": f"逾時（{args.timeout} 秒）"}
    result["wall_seconds"] = round(time.time() - t0, 1)
    if args.keep:
        result["copy_dir"] = tmp
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    return result


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else 0


def anchor_table(results):
    """--suite anchors 的報表多的兩張表：守住的、在練的各對幾次（守住的掉了哪幾題）；手冊的每一節照種類對幾次，沒對的裡有幾次停在第一關（沒有交辦出去）、
    翻了手冊的裡挑對節的幾次、AI 寫的沒過核對只給原文的幾次、最後那一句的時間。"""
    found = {c["id"]: (c, got["asks"]) for got in anchors().values() for c in got["cases"]}
    rows = [(*found[r["scenario"]], r) for r in results]
    ok = lambda rs: f"{sum(bool(r.get('passed')) for *_, r in rs)}/{len(rs)}"
    held, doing = [x for x in rows if not table.doing(x[0], x[2].get("model") or "")], [x for x in rows if table.doing(x[0], x[2].get("model") or "")]
    lost = [f"{c['id']}「{c['said']}」{ok([x for x in held if x[0] is c])}" for c in {x[0]["id"]: x[0] for x in held}.values() if not all(x[2].get("passed") for x in held if x[0] is c)]
    lines = [f"- 守住的 {ok(held)}" + (f"：掉了 {'、'.join(lost)}" if lost else ""), f"- 在練的 {ok(doing)}",
             f"- 手冊與提示沒用過的說法（保留）{ok([x for x in rows if table.KEPT_OUT in x[0]['marks']])}", "",
             "| 手冊的節 | " + " | ".join(table.KINDS) + " | 沒對的裡停在第一關 | 挑對手冊的節 | 只給原文 | 中位數 | 最慢 |", "|---" * (len(table.KINDS) + 6) + "|"]
    for title in [*dict.fromkeys(c["title"] for c, *_ in rows), None]:
        mine = [x for x in rows if title in (None, x[0]["title"])]
        turns = [(c, asks, r, r["turns"][-1]) for c, asks, r in mine if r.get("turns")]
        books = [(c, asks, next((k["book"] for k in t["tool_calls"] if k.get("book")), None)) for c, asks, _, t in turns]
        picked = [table.picked(c, b, asks) for c, asks, b in books if b]
        secs = [t["seconds"] for *_, t in turns] or [0]
        lines.append(f"| {title or '**合計**'} | " + " | ".join(ok(k) if (k := [x for x in mine if x[0]["kind"] == kind]) else "" for kind in table.KINDS)
                     + f" | {sum(1 for *_, r, t in turns if not r.get('passed') and (t.get('gate') or {}).get('action') != '交辦')} | {sum(picked)}/{len(picked)} | "
                     f"{sum(bool(b and b['dropped']) for *_, b in books)} | {statistics.median(secs):.1f} 秒 | {max(secs):.1f} 秒 |")
    return lines


def write_report(results, out_dir, args, pool, note=""):
    by = {}
    for r in results:
        by.setdefault(r["scenario"], []).append(r)
    lines = [f"# 評測報告（{time.strftime('%Y-%m-%d %H:%M')}）", "",
             f"模型：{args.model}{'（假模型：只驗證流程）' if args.fake else ''}；每個組合跑 {args.runs} 次；"
             f"情境 {len({r['scenario'] for r in results})} 個（{args.suite}）。", ""] + ([note, ""] if note else [])

    turns = [t for r in results for t in r.get("turns", [])]
    lookups = sum(1 for t in turns for c in t["tool_calls"] if (c["script"] or "").startswith("result_"))
    lines += ["## 總覽", "",
              "| 情境通過 | 回合通過 | 每回合主對話呼叫 | 每回合獨立 session 呼叫 | 每回合 prompt tokens | 每回合 prompt 毫秒 | 每個情境秒數 | 回存檔查詢 | 執行前確認 | 重跑同一個工具 |",
              "|---|---|---|---|---|---|---|---|---|---|",
              f"| {sum(1 for r in results if r.get('passed'))}/{len(results)} | {sum(1 for t in turns if t['passed'])}/{len(turns)} | "
              f"{_avg([t['main_calls'] for t in turns])} | {_avg([t['side_calls'] for t in turns])} | "
              f"{_avg([t['prompt_tokens'] for t in turns])} | {_avg([t['prompt_ms'] for t in turns])} | "
              f"{_avg([r.get('seconds') for r in results])} | {lookups} | {sum(len(t['guards']) for t in turns)} | "
              f"{sum(r.get('reruns', 0) for r in results)} |"]
    lines += ["", "（prompt tokens 是每次呼叫 Ollama 回報的完整 prompt 長度加總；KV cache 命中時仍算完整長度，所以另外看 prompt 毫秒。）", ""]

    lines += ["## 各情境", "", "| 情境 | 要測的行為 | 結果 |", "|---|---|---|"]
    for sc in pool:
        rs = by.get(sc["id"], [])
        if not rs:
            cell = "—"
        else:
            ok = sum(1 for r in rs if r.get("passed"))
            fails = sorted({f"第{i + 1}句:{k}" for r in rs for i, t in enumerate(r.get("turns", []))
                            for k, v in t.get("checks", {}).items() if not v})
            err = "；執行錯誤" if any(r.get("error") for r in rs) else ""
            cell = f"{ok}/{len(rs)}（{_avg([r.get('seconds') for r in rs])} 秒）" + (f" ✗ {'、'.join(fails)}" if fails else "") + err
        lines.append(f"| {sc['id']} | {sc['desc']} | {cell} |")

    if args.suite == "anchors":
        lines += ["", "## 照手冊的節分", ""] + anchor_table(results)
    lines += ["", "## 每一次的最後回答與工具呼叫", ""]
    for r in results:
        lines.append(f"### {r['scenario']} · 第 {r.get('run', 1)} 次 · {'✅' if r.get('passed') else '❌'}")
        if r.get("error"):
            lines += ["```", r["error"][-1500:], "```"]
        for i, t in enumerate(r.get("turns", []), 1):
            calls = "、".join(f"{c['skill'] or c['script']}({' '.join(c['args'])[:60]})" for c in t["tool_calls"]) or "（沒有）"
            bad = [k for k, v in t["checks"].items() if not v]
            lines.append(f"- 第 {i} 句「{t['user']}」→ 工具：{calls}" + (f"；未通過：{'、'.join(bad)}" if bad else ""))
            lines.append(f"  - 回答：{(t['final_reply'] or '（空白）')[:300]}")
        lines.append("")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def rejudge(args):
    """--rejudge：不叫模型，把結果目錄存的每一次（回覆、工具呼叫、第一關挑的）照現在的判法（worker.evaluate、情境現在的 expect）重判；錄下來的
    那一秒照它的 now.json 記的那一次重算答案（挑出來的時刻要跟那時一樣）→ 新的結果目錄 <原本的名字>_rejudge（已經有了就停；runs.jsonl、
    report.md 寫從哪一個重判、原本幾個通過；錄下來的那一秒另存重算的 now.json）。執行錯誤的那一次照舊不通過。"""
    src = os.path.abspath(os.path.expanduser(args.rejudge))
    from evals.chat.worker import evaluate        # worker 會切到專案的根目錄：路徑先轉成絕對的
    with open(os.path.join(src, "runs.jsonl"), encoding="utf-8") as f:
        results = [json.loads(x) for x in f if x.strip()]
    now = None
    if os.path.exists(os.path.join(src, "now.json")):
        with open(os.path.join(src, "now.json"), encoding="utf-8") as f:
            then = json.load(f)
        now = now_world.build(then["run"])
        if [(m["label"], m["at"]) for m in now["moments"]] != [(m["label"], m["at"]) for m in then["moments"]]:
            raise SystemExit(f"錄的那一次（{then['run']}）現在挑出來的時刻跟那時不一樣，不能重判：照那時的情境重跑")
        args.suite, pool = "now", now_scenarios(now)
    else:
        ran = {r["scenario"] for r in results}
        args.suite = next((k for k, rows in POOLS.items() if ran <= {s["id"] for s in rows}), "main")
        pool = POOLS[args.suite]
    by = {s["id"]: s for s in pool}
    missing = sorted({r["scenario"] for r in results} - set(by))
    if missing:
        raise SystemExit(f"現在沒有這些情境，不能重判：{'、'.join(missing)}")
    before = sum(1 for r in results if r.get("passed"))
    for r in results:
        for t, spec in zip(r.get("turns") or [], by[r["scenario"]]["turns"]):
            t["checks"] = evaluate(spec.get("expect") or {}, t)
            t["passed"] = all(t["checks"].values())
        if r.get("turns") and not r.get("error"):
            r["passed"] = all(t["passed"] for t in r["turns"])
    args.model = next((r["model"] for r in results if r.get("model")), args.model)
    args.runs = max((r.get("run", 1) for r in results), default=1)
    out_dir = os.path.join(args.out, os.path.basename(src.rstrip(os.sep)) + "_rejudge" + (f"_{args.tag}" if args.tag else ""))
    if os.path.exists(out_dir):
        raise SystemExit(f"{out_dir} 已經有了（重判過）：加 --tag 換一個名字")
    os.makedirs(out_dir)
    with open(os.path.join(out_dir, "runs.jsonl"), "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results))
    if now is not None:
        with open(os.path.join(out_dir, "now.json"), "w", encoding="utf-8") as f:
            json.dump(now, f, ensure_ascii=False)
    write_report(results, out_dir, args, pool, note=f"重新判：{src}（模型的回覆與工具呼叫照那一次存的，判法照現在的；原本 {before}/{len(results)} 通過）")
    print(f"重判 {len(results)} 次：原本 {before} 次通過，現在 {sum(1 for r in results if r.get('passed'))} 次\n報表：{os.path.join(out_dir, 'report.md')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", default="", help="只跑這些情境（逗號分隔；錨點寫編號的開頭也行，例：RMF-Q5）")
    ap.add_argument("--model", default=os.environ.get("EVAL_MODEL", "gemma4:e4b"))
    ap.add_argument("--fake", action="store_true", help="假模型，只驗證評測流程")
    ap.add_argument("--timeout", type=int, default=900, help="單一情境的逾時秒數")
    ap.add_argument("--keep", action="store_true", help="保留每一次的臨時專案副本（除錯用）")
    ap.add_argument("--out", default=os.path.join(PROJECT, "evals", "results"))
    ap.add_argument("--suite", choices=[*POOLS, "now"], default="main",
                    help="main＝主對話的情境；robust＝穩健性情境（路徑打錯、一直回同一個錯誤、宣稱完成、引號）；anchors＝錨點（手冊的每一節固定的題目，evals/anchors/）；"
                         "mixed＝一句話說到兩個地方的東西（24 句）；again＝剛問過又問（10 段，兩句之間世界往前走 40 秒）；"
                         "now＝錄下來的那一秒（四個時刻 ×「車在哪」「工作包到哪」，要 --run）")
    ap.add_argument("--run", default="", help="--suite now：錄的那一次（evals/rmf_sim/sim.py run s1 的結果目錄）")
    ap.add_argument("--tag", default="", help="結果目錄名稱後面加的標記（例如 recheck）")
    ap.add_argument("--rejudge", default="", help="不叫模型：這個結果目錄存的每一次照現在的判法重判，寫成新的結果目錄")
    args = ap.parse_args()
    if args.rejudge:
        rejudge(args)
        return
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    now = None
    if args.suite == "now":
        if not args.run:
            ap.error("--suite now 要 --run <錄的那一次>")
        try:
            now = now_world.build(args.run)                  # 答案跑之前就算好（存進結果目錄，worker 讀那一份）
        except ValueError as e:
            ap.error(str(e))
        pool = now_scenarios(now)
    else:
        pool = POOLS[args.suite]
    scenarios = [s for s in pool if not only or s["id"] in only or args.suite == "anchors" and s["id"].startswith(tuple(only))]
    tag = ("_fake" if args.fake else "") + (f"_{args.suite}" if args.suite != "main" else "") + (f"_{args.tag}" if args.tag else "")
    out_dir = os.path.join(args.out, time.strftime("%Y%m%d_%H%M%S") + tag)
    os.makedirs(out_dir, exist_ok=True)
    if now is not None:
        os.environ[NOW_FILE] = os.path.join(out_dir, "now.json")
        with open(os.environ[NOW_FILE], "w", encoding="utf-8") as f:
            json.dump(now, f, ensure_ascii=False)
    total = len(scenarios) * args.runs
    results, n = [], 0
    for run in range(args.runs):
        for sc in scenarios:
            n += 1
            r = run_one(sc["id"], args)
            r["run"] = run + 1
            results.append(r)
            with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            bad = [f"{k}" for t in r.get("turns", []) for k, v in t.get("checks", {}).items() if not v]
            print(f"[{n}/{total}] {sc['id']:<22} {'PASS' if r.get('passed') else 'FAIL'} "
                  f"{r.get('wall_seconds', 0):>6.1f}s" + (f"  未通過：{','.join(bad)}" if bad else "")
                  + (f"  錯誤：{r['error'][-200:]}" if r.get("error") else ""), flush=True)
            write_report(results, out_dir, args, pool)
    print(f"\n報表：{os.path.join(out_dir, 'report.md')}")


if __name__ == "__main__":
    main()
