"""第 1 章「有人問」的紀錄（不是專案的程式）：模擬調度系統跑 S1、車接下工作包開始走的時候，照網頁同一條路問一句
（evals/ops/worker.py 的回合：比照網頁的 auto，工具結果自動帶回去、問到模型不再要做事），另外把每一次送給模型的全文與回的原文記下來
（平常只記 token 數與時間，主 session 送出去的字沒有存）。做法照 2026-12-18 收起來的流程剪報的 capture.py（git c292e5e^）。

用法（專案的 Python；要 docker 與 Ollama，同一時間不要跑別的用 Ollama 的評測、別的模擬）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/harness說明/capture.py [--model gemma4:26b] [--ask "tb1 現在在哪？在做什麼？"]
它會：在背景起模擬、跑 S1（evals/rmf_sim/sim.py run s1 --keep，照常錄一次），等那台車接下工作包（資源監控的 item_confirmed）就問；
問完等 S1 跑完、關掉模擬。確認關卡一律拒絕（只讀；調度系統的技能本來就只讀）。啟用的領域跟網頁沒改過時一樣（DOMAIN.md〈預設啟用〉；
要別的設環境變數 AGENT_DOMAINS_ON，例如 all）。
寫到 evals/results/<時間>_harness_<模型>/（不進版控）：ask.json（問的那一句、幾點問、問的那一刻資源監控的原文、S1 錄在哪）、
out.json（worker 的結果）、logs/（同維運評測：domain_jobs、tool_results、trajectory.jsonl、perf.jsonl，多一份 model_calls.jsonl：
一次呼叫一行 {model, messages, format, options, think, response, ms, t0}）、sim.log。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
PY = sys.executable
COPY_ITEMS = ["agent_core", "skills_system", "prompts", "evals"]      # 跟 evals/ops/run.py 一樣（worker 在副本裡跑，不碰正式的 logs/）
sys.path.insert(0, os.path.join(P, "evals", "rmf_sim"))
import sim  # noqa: E402  模擬調度系統：網頁開在哪（sim.WEB，只開在 127.0.0.1）
WEB = sim.WEB
PG_ENV = {"PGSERVICEFILE": str(sim.PG_SERVICE_FILE), "PGPASSFILE": str(sim.PG_PASS_FILE)}   # 事件資料庫的連線（up 寫的；問車在哪時手上的工作包寫名字要讀它）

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
    rec.update(response=res["message"]["content"], ms=round((time.time() - t0) * 1000), t0=t0)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\\n")
    return res


ollama.chat = chat
runpy.run_path(os.path.join(HERE, "worker_real.py"), run_name="__main__")
'''


def harness_copy():
    tmp = tempfile.mkdtemp(prefix="harness_capture_")
    ignore = shutil.ignore_patterns("__pycache__", "results", "drafts", "dataset")
    for item in COPY_ITEMS:
        shutil.copytree(os.path.join(P, item), os.path.join(tmp, item), ignore=ignore)
    os.makedirs(os.path.join(tmp, "logs"), exist_ok=True)
    ops = os.path.join(tmp, "evals", "ops")
    os.rename(os.path.join(ops, "worker.py"), os.path.join(ops, "worker_real.py"))
    with open(os.path.join(ops, "worker.py"), "w", encoding="utf-8") as f:
        f.write(WRAPPER)
    return tmp


def web_domains():
    """網頁沒改過時啟用的領域（DOMAIN.md〈預設啟用〉，orchestrator.on_names 給空的字那一種）：worker 沒設 AGENT_DOMAINS_ON 會全部打開
    （評測的基準是全部打開量的），錄給簡報看的那一句要跟網頁一樣——2026-12-24 照評測的跑法錄到全部打開的清單，簡報跟網頁對不上。"""
    from agent_core.main_session.orchestrator import load_registry, on_names, on_text, own_on
    base = os.path.join(P, "skills_system")                 # 跟 agent 一樣：base_path 是 skills_system、tools_dir 在它底下
    reg = load_registry(base, os.path.join(base, "tools"))
    return on_text(reg, on_names(reg, ""), own_on(reg, ""))     # 「主 session 自己做」也照網頁的預設（第八十一次多的開關）


def resources():
    try:
        with urllib.request.urlopen(WEB + "/api/resources", timeout=3) as r:
            return json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return None


def wait_confirmed(robot, sim, limit=900):
    """等那一台接下工作包（資源監控的 item_confirmed）→ 那一刻資源監控的原文；模擬先結束了或等太久就停。"""
    t0 = time.time()
    while time.time() - t0 < limit:
        if sim.poll() is not None:
            sys.exit(f"模擬先結束了（exit {sim.returncode}），看 sim.log")
        got = resources()
        mine = [r for r in (got or {}).get("robots") or [] if r.get("robot_id") == robot]
        if mine and mine[0].get("package_id") and mine[0].get("item_confirmed"):
            return got
        time.sleep(0.5)
    sys.exit(f"等了 {limit} 秒，{robot} 還沒接下工作包")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma4:26b")
    ap.add_argument("--ask", default="S1 到哪了？")
    ap.add_argument("--robot", default="tb1", help="等哪一台接下工作包才問")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()
    out_dir = os.path.join(P, "evals", "results", f"{time.strftime('%Y%m%d_%H%M%S')}_harness_{args.model.replace(':', '-')}")
    os.makedirs(out_dir)
    sim_log = open(os.path.join(out_dir, "sim.log"), "w", encoding="utf-8")
    sim = subprocess.Popen([PY, "-B", "evals/rmf_sim/sim.py", "run", "s1", "--keep"], cwd=P, stdout=sim_log, stderr=subprocess.STDOUT)
    tmp = harness_copy()
    box = tempfile.mkdtemp(prefix="harness_fs_")
    fs_root, home = os.path.join(box, "work"), os.path.join(box, "home")
    os.makedirs(fs_root)
    os.makedirs(home)
    try:
        import ollama                       # 先把模型載進顯示卡：第一次呼叫多出來的載入時間不算在這一句裡
        from agent_core.common.config import NUM_CTX
        ollama.chat(model=args.model, messages=[{"role": "user", "content": "好"}], options={"num_ctx": NUM_CTX, "num_predict": 1}, think=False)
        print(f"▶ 起模擬、跑 S1（{out_dir}/sim.log）；等 {args.robot} 接下工作包…", flush=True)
        seen = wait_confirmed(args.robot, sim)
        asked = time.time()
        print(f"▶ {time.strftime('%H:%M:%S')} 問：{args.ask}", flush=True)
        sc = {"id": "harness_ask", "turns": [{"user": args.ask}], "guard": "deny"}
        sc_path, out_path = os.path.join(tmp, "scenario.json"), os.path.join(tmp, "out.json")
        with open(sc_path, "w", encoding="utf-8") as f:
            json.dump(sc, f, ensure_ascii=False)
        env = dict(os.environ, EVAL_MODEL=args.model, PYTHONPATH=tmp, PYTHONDONTWRITEBYTECODE="1", OPS_FS_ROOT=fs_root,
                   HARNESS_FS_ROOT=box, HOME=home, DOCKER_HOST="tcp://127.0.0.1:9", RMF_WEB_CONSOLE_URL=WEB, ROS_DOMAIN_ID="66", **PG_ENV)
        env["AGENT_DOMAINS_ON"] = os.environ.get("AGENT_DOMAINS_ON") or web_domains()     # 跟網頁的預設一樣（要別的就設環境變數）
        proc = subprocess.run([PY, os.path.join(tmp, "evals", "ops", "worker.py"), sc_path, out_path], cwd=tmp, env=env,
                              capture_output=True, text=True, timeout=args.timeout)
        if not os.path.exists(out_path):
            sys.exit("worker 沒有寫出結果：\n" + (proc.stderr or proc.stdout)[-3000:])
        shutil.copy(out_path, os.path.join(out_dir, "out.json"))
        shutil.copytree(os.path.join(tmp, "logs"), os.path.join(out_dir, "logs"))
        print(f"▶ 答完（{time.time() - asked:.1f} 秒）；等 S1 跑完…", flush=True)
        code = sim.wait(timeout=900)
        run_dir = ""
        with open(os.path.join(out_dir, "sim.log"), encoding="utf-8") as f:
            for line in f:
                if "錄好了：" in line:
                    run_dir = line.split("錄好了：", 1)[1].split("；", 1)[0].strip()
        with open(os.path.join(out_dir, "ask.json"), "w", encoding="utf-8") as f:
            json.dump({"ask": args.ask, "model": args.model, "asked": asked, "robot": args.robot, "resources": seen,
                       "sim_exit": code, "run": run_dir}, f, ensure_ascii=False, indent=1)
        print(f"[PASS] 錄好了：{out_dir}（S1：{run_dir or '看 sim.log'}）")
    finally:
        if sim.poll() is None:
            sim.terminate()
            sim.wait(timeout=60)
        subprocess.run([PY, "-B", "evals/rmf_sim/sim.py", "down"], cwd=P, stdout=sim_log, stderr=subprocess.STDOUT)
        sim_log.close()
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(box, ignore_errors=True)


if __name__ == "__main__":
    main()
