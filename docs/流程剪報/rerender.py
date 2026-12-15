"""用現在的程式重組演練的回覆（不叫模型）：重放那一次的紀錄——乾淨的那幾次（核對手冊、列猜測、選、往下一層）回紀錄裡 AI 回的原文，
送出去的 system、user 要跟紀錄一字不差；交辦照順序用那一次的 job（子目標、項目、問題要跟紀錄一樣）——只重組回覆。回覆的組法改了
（例：#76 的甲，設計筆記 2.211）、給模型看的字沒改的時候，用它比改前改後。不是專案的程式。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/rerender.py <輸出資料夾> [run 的資料夾的 glob]
預設重組 f3 六次（evals/results/*rehearsal_gemma4-*_guess_f3_[123]）裡核對過手冊的每一件 → <輸出資料夾>/<run>__<情境>.json（{id, old, new, recheck}）。
在 harness 的副本裡跑（照真實專案評測的 make_copy），那一件的 logs 複製進副本（回答那幾行要讀領域 session 存的執行結果）。
"""
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))


def one(run_dir, case, out_path):
    """在副本裡（PYTHONPATH＝副本）重組一件。"""
    os.environ["AGENT_PUSHED_GUESS"] = "1"
    root = os.environ["PYTHONPATH"].split(os.pathsep)[0]
    sys.path.insert(0, root)
    os.chdir(root)
    r = next(x for x in map(json.loads, open(os.path.join(run_dir, "runs.jsonl"), encoding="utf-8")) if x["id"] == case)
    src = os.path.join(run_dir, "logs", case)
    shutil.rmtree(os.path.join(root, "logs"), ignore_errors=True)
    shutil.copytree(src, os.path.join(root, "logs"))
    import ollama
    from agent_core import domain_session
    from agent_core.agent import SkillAgent
    from agent_core.pushed import PushedMixin

    def jobs(kind):
        d = os.path.join(src, f"{kind}_jobs")
        out = []
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            calls = os.path.join(d, name, "calls.jsonl")
            out.append((json.load(open(os.path.join(d, name, "job.json"), encoding="utf-8")),
                        [json.loads(x) for x in open(calls, encoding="utf-8")] if os.path.exists(calls) else []))
        return out
    plan_calls = [c for _, calls in jobs("plan") for c in calls]
    domain_jobs = [job for job, _ in jobs("domain")]
    used = {"plan": 0, "domain": 0}

    def chat(**kw):
        if used["plan"] >= len(plan_calls):
            raise SystemExit(f"多叫了一次模型（紀錄裡沒有）：{kw['messages'][0]['content'][:60]}")
        c = plan_calls[used["plan"]]
        if kw["messages"][0]["content"] != c["system"] or kw["messages"][-1]["content"] != c["user"]:
            raise SystemExit(f"送出去的跟紀錄不一樣（{c['role']}）：給模型看的字改了，不能用重組比")
        used["plan"] += 1
        return {"message": {"content": c["response"]}, "prompt_eval_count": 0, "eval_count": 0}

    def delegate(session, question, goal, items, answer, asked, **kw):
        if used["domain"] >= len(domain_jobs):
            raise SystemExit("多交辦了一次（紀錄裡沒有）")
        job = domain_jobs[used["domain"]]
        if job["question"] != question or job["goal"] != goal.strip() or job["items"] != list(items):
            raise SystemExit("交辦的跟紀錄不一樣：給模型看的字改了，不能用重組比")
        used["domain"] += 1
        return job, any(it == items[0] for it, _ in domain_session.answered_items(job))
    ollama.chat = chat
    PushedMixin._delegate = staticmethod(delegate)
    agent = SkillAgent(model=r["model"])
    agent.reset_conversation()
    agent.current_cwd = r["folder"]
    res = agent.investigate(r["push"])
    if used["plan"] != len(plan_calls) or used["domain"] != len(domain_jobs):
        raise SystemExit(f"紀錄裡的呼叫沒有用完：{used}，紀錄 {len(plan_calls)}、{len(domain_jobs)}")
    json.dump({"id": case, "old": r["reply"], "new": res["reply"], "recheck": res.get("recheck")}, open(out_path, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


def main():
    out = sys.argv[1]
    pattern = sys.argv[2] if len(sys.argv) > 2 else os.path.join(P, "evals", "results", "*rehearsal_gemma4-*_guess_f3_[123]")
    sys.path.insert(0, os.path.join(P, "evals", "repo"))
    import run as repo      # 真實專案評測的副本（agent_core、skills_system、prompts、evals）
    os.makedirs(out, exist_ok=True)
    tmp = repo.make_copy()
    try:
        n = bad = 0
        for d in sorted(glob.glob(pattern)):
            for r in map(json.loads, open(os.path.join(d, "runs.jsonl"), encoding="utf-8")):
                kinds = {json.load(open(f, encoding="utf-8"))["kind"] for f in glob.glob(os.path.join(d, "logs", r["id"], "plan_jobs", "*", "job.json"))}
                if "book_check" not in kinds:
                    continue
                p = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "--one", d, r["id"], os.path.join(out, f"{os.path.basename(d)}__{r['id']}.json")],
                                   cwd=tmp, env=dict(os.environ, PYTHONPATH=tmp, OLLAMA_HOST="127.0.0.1:9", AGENT_PERF_LOG="0"), capture_output=True, text=True)
                n += 1
                if p.returncode:
                    bad += 1
                    print("✗", os.path.basename(d), r["id"], ((p.stderr or p.stdout).strip().splitlines() or [""])[-1][:300])
        print(f"{n} 件，{bad} 件沒重組成 → {out}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--one"]:
        one(*sys.argv[2:5])
    else:
        main()
