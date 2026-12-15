"""入口 A（你在對話裡問）的紀錄：用現在的程式重跑一題真實專案評測，另外把每一次送給模型的全文（messages、format）與回的原文記下來
（評測平常只記 token 數，主 session 送出去的字沒有存）。不是專案的程式；副本、環境、計分都照 evals/repo/run.py，只在副本裡把 worker 包一層。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/capture.py [--model gemma4:26b] [--only doc_sched_iter]
寫到 evals/results/<時間>_flow_<模型>/：runs.jsonl、logs/<題目>/（同真實專案評測，多一份 model_calls.jsonl：一次呼叫一行，
{model, messages, format, options, think, response, ms}）。目錄名不含 _repo_，階段驗證不會把它當成真實專案評測。
"""
import argparse
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(P, "evals", "repo"))
import run as repo  # noqa: E402  真實專案評測：副本、環境、跑一題、計分
import questions  # noqa: E402
import snapshot  # noqa: E402

# 副本裡的 evals/ops/worker.py 換成這一支：先把 ollama.chat 包一層（每一次呼叫記一行），再照原樣跑原本的 worker（改名 worker_real.py）
WRAPPER = '''import json, os, runpy, time
import ollama
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "..", "..", "logs", "model_calls.jsonl")
_chat = ollama.chat


def chat(**kw):
    t0 = time.time()
    res = _chat(**kw)
    rec = {k: kw.get(k) for k in ("model", "messages", "format", "options", "think")}
    rec.update(response=res["message"]["content"], ms=round((time.time() - t0) * 1000))
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\\n")
    return res


ollama.chat = chat
runpy.run_path(os.path.join(HERE, "worker_real.py"), run_name="__main__")
'''


def wrapped_copy(make_copy=repo.make_copy):
    tmp = make_copy()
    ops = os.path.join(tmp, "evals", "ops")
    os.rename(os.path.join(ops, "worker.py"), os.path.join(ops, "worker_real.py"))
    with open(os.path.join(ops, "worker.py"), "w", encoding="utf-8") as f:
        f.write(WRAPPER)
    return tmp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma4:26b")
    ap.add_argument("--only", default="doc_sched_iter")
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()
    args.keep = False
    answers = questions.load()
    if answers["digest"] != snapshot.DIGEST:
        sys.exit("answers.json 不是這份快照算的（python3 evals/repo/questions.py --write）")
    qs = [q for q in answers["questions"] if q["id"] in args.only.split(",")]
    if not qs:
        sys.exit(f"找不到題目：{args.only}")
    repo.make_copy = wrapped_copy
    out_dir = os.path.join(P, "evals", "results", f"{time.strftime('%Y%m%d_%H%M%S')}_flow_{args.model.replace(':', '-')}")
    os.makedirs(out_dir, exist_ok=True)
    snap_dir = tempfile.mkdtemp(prefix="repo_snapshot_")
    try:
        src_root = snapshot.extract(snap_dir)
        for q in qs:
            print(f"▶ {q['id']} …", flush=True)
            r = repo.run_one(q, args, src_root, out_dir)
            r["question"] = q["question"]
            with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            calls = os.path.join(out_dir, "logs", q["id"], "model_calls.jsonl")
            n = sum(1 for _ in open(calls, encoding="utf-8")) if os.path.exists(calls) else 0
            print(f"  {'✅' if r['score']['passed'] else '❌'} {r['wall_seconds']} 秒、記下 {n} 次模型呼叫"
                  + (f"｜{r['error'][-300:]}" if r.get("error") else ""), flush=True)
    finally:
        snapshot.remove(snap_dir)
    print(out_dir)


if __name__ == "__main__":
    main()
