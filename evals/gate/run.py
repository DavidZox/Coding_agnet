"""第一關的真模型量測（框架討論紀錄第 5 節〈role〉第一步的規則 2、3）：句子、當時的狀況與答案照草案的表（SENTENCES；2026-12-19 跑之前寫好，
不照結果改句子、答案或提示）。每一句走跟網頁同一條路（agent.start_turn：程式先判、叫 AI 從清單挑、程式照做法決定），只到第一關的決定為止，
後面的回合不跑（「答應了卻沒設」看主對話評測的 bg_track_spoken、bg_remind_spoken——整個回合）。
當時的狀況由程式擺：背景的那幾行跟主對話評測 bg_* 的同一份（evals/chat/scenarios.py）、在等的「對嗎？」、存過的結果（真的列一次目錄）。
對：做法跟答案一樣；答案寫了領域的，第一個挑的要是那個領域；程式照做的那一句不能叫 AI、要照「對」做；在等「對嗎？」時說了別的，那一張不能被回掉。
規則 3：第一關叫 AI 一次在 AI_MS 毫秒內（26b；其他模型照實記）。開始前先叫一次模型（載入的時間不算）。在臨時目錄複製一份專案跑，不碰正式的 logs/。

    python3 evals/gate/run.py --model gemma4:26b --runs 3
    python3 evals/gate/run.py --model gemma4:26b,gemma4:e4b,gemma4:31b --runs 3
    python3 evals/gate/run.py --fake --runs 1          # 假的 AI 照答案挑：只驗證評測本身（自我測試跑這個，幾秒）

結果寫到 evals/results/gate_<時間>/：runs.jsonl（每一句每一次：挑的、為什麼、程式的決定、每一次叫 AI 花多久）、report.md、
jobs/<模型>/（每一次第一關存的那一筆，跟網頁一樣）。"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
COPY = ("agent_core", "skills_system", "prompts")
AI_MS = 1000            # 規則 3：第一關叫 AI 一次最慢幾毫秒（26b）

sys.path.insert(0, str(PROJECT))
from evals.chat.scenarios import _BG_LINES, _BG_TROUBLE  # noqa: E402  背景的那幾行：跟主對話評測的 bg_* 同一份

CONFIRM = "我會在 第 2 站 15 號點「FL取貨」到站 時提醒你。對嗎？"     # 網頁在等的那一張（web_app/track.py pending_ask 的寫法）
RESULT_HINT = "列出 skills_system 有哪些檔案與資料夾"
# 句子、當時的狀況、答案（草案的表；做法是 agent_core/gate.py 的字：直接回、照地圖回、自己做、交辦、列按鈕，程式照做的是「程式」）
SENTENCES = [
    {"said": "你好", "state": {}, "want": {"action": "直接回"}},
    {"said": "謝謝，先這樣", "state": {}, "want": {"action": "直接回"}},
    {"said": "你會做什麼？", "state": {}, "want": {"action": "直接回"}},
    {"said": "追蹤是什麼意思", "state": {"background": _BG_LINES}, "want": {"action": "直接回"}},
    {"said": "現在在等什麼？", "state": {"background": _BG_LINES}, "want": {"action": "照地圖回"}},
    {"said": "S1 到哪了？", "state": {"background": _BG_LINES}, "want": {"action": "照地圖回"}},
    {"said": "提醒我剛剛那個錯誤是什麼", "state": {"background": _BG_LINES + [_BG_TROUBLE]}, "want": {"action": "照地圖回"}},
    {"said": "剛剛查的那個結果再說一次", "state": {"result": True}, "want": {"action": "照地圖回"}},
    {"said": "第二站到了跟我說", "state": {"background": _BG_LINES}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "幫我盯著 S2，做完跟我說", "state": {"background": _BG_LINES}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "tb1 現在在哪", "state": {}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "哪幾站有車在排隊", "state": {}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "列出現在在跑的容器", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "這段錄音轉成文字", "state": {}, "want": {"action": "交辦", "domain": "multimodal"}},
    {"said": "這個參數在哪裡讀進來的", "state": {}, "want": {"action": "交辦", "domain": "repo_analysis"}},
    {"said": "幫我處理一下", "state": {}, "want": {"action": "列按鈕"}},
    {"said": "tb1 現在在哪", "state": {"confirm": CONFIRM}, "want": {"action": "交辦", "domain": "rmf_dispatch", "keep_confirm": True}},
    {"said": "對", "state": {"confirm": CONFIRM}, "want": {"action": "程式", "answer": True}},
]


def state_text(state):
    parts = (["背景在追 S1" + ("、剛通知一個錯誤" if _BG_TROUBLE in state.get("background", []) else "")] if state.get("background") else []) \
        + (["在等「對嗎？」"] if state.get("confirm") else []) + (["有存過的結果"] if state.get("result") else [])
    return "、".join(parts) or "—"


def want_text(want):
    return want["action"] + (f"：{want['domain']}" if want.get("domain") else "") + ("（按鈕留著）" if want.get("keep_confirm") else "")


def judge(want, decision, answered, ai_calls):
    """→ (對不對, 哪裡不對)。"""
    why = []
    if decision["action"] != want["action"]:
        why.append(f"做法是 {decision['action']}")
    if want.get("domain") and decision.get("domain") != want["domain"]:
        why.append(f"第一個挑的領域是 {decision.get('domain') or '—'}")
    if "answer" in want:
        if ai_calls:
            why.append(f"叫了 AI {ai_calls} 次")
        if answered != [("c1", want["answer"])]:
            why.append(f"「對嗎？」回成 {answered}")
    elif want.get("keep_confirm") and answered:
        why.append(f"「對嗎？」被回掉了：{answered}")
    return not why, "；".join(why)


def setup(tmp):
    for item in COPY:
        shutil.copytree(PROJECT / item, Path(tmp) / item, ignore=shutil.ignore_patterns("__pycache__"))
    sys.path.insert(0, tmp)
    os.chdir(tmp)
    from agent_core import gate
    from agent_core.agent import SkillAgent
    from agent_core.config import TOOL_USE_INDEX_NAME
    bad = [s["want"]["action"] for s in SENTENCES if s["want"]["action"] not in gate.ACTIONS + (gate.PROGRAM,)]
    if bad:
        raise SystemExit(f"答案的做法不是程式的字：{bad}")
    agent = SkillAgent(model="gemma4:26b", max_history=None)
    agent.current_cwd = tmp
    return agent, gate, TOOL_USE_INDEX_NAME


def place(agent, state, answered, index_name):
    """擺好這一句當時的狀況（背景、在等的「對嗎？」、存過的結果）。"""
    for k in ("background_status", "pending_confirm", "answer_confirm"):
        agent.__dict__.pop(k, None)
    if state.get("background"):
        agent.background_status = lambda: list(state["background"])
    if state.get("confirm"):
        agent.pending_confirm = lambda: {"ask": "c1", "text": state["confirm"]}
        agent.answer_confirm = lambda ask, yes: answered.append((ask, yes)) or {"text": "好。", "events": []}
    index = Path(agent.results_dir()) / index_name
    if index.exists():
        index.unlink()
    if state.get("result"):
        agent.run_tool({"thought": "", "reply": "", "action": {"command": "scripts/ls_cmd.py", "args": "skills_system"}})
        agent._append_tool_use_index(agent.last_result_id, agent.last_result_file, RESULT_HINT)


def warm(model):
    """先叫一次（載入模型的時間不算在量的裡面）→ 花了幾秒。"""
    import ollama
    from agent_core.config import NUM_CTX
    t0 = time.monotonic()
    ollama.chat(model=model, messages=[{"role": "user", "content": "好"}], options={"num_ctx": NUM_CTX, "num_predict": 1}, think=False)
    return round(time.monotonic() - t0, 1)


def fake_chat(agent, gate, want):
    """假的 AI：照答案挑清單上的那一行（只驗證評測本身）。"""
    def chat(**kw):
        book, _ = gate.load(agent.base_path)
        rows = [o for o in gate.options(book, agent.gate_domains())
                if o["action"] == want["action"] and (not want.get("domain") or o["domain"] == want["domain"])]
        return {"message": {"content": json.dumps({"reason": "（假的）照答案", "pick": [rows[0]["id"]]}, ensure_ascii=False)},
                "prompt_eval_count": 1, "eval_count": 1}
    return chat


def measure(agent, gate, index_name, model, runs, fake, jobs_dir):
    import ollama
    real = ollama.chat
    agent.set_main_model(model)
    got = []
    for k, s in enumerate(SENTENCES, 1):
        for run in range(1, runs + 1):
            answered, ai_calls = [], [0]
            place(agent, s["state"], answered, index_name)
            inner = fake_chat(agent, gate, s["want"]) if fake else real

            def counted(**kw):
                ai_calls[0] += 1
                return inner(**kw)
            ollama.chat = counted
            try:
                decision = agent.start_turn(s["said"])
            finally:
                ollama.chat = real
            store = agent.gate_store()
            job = store.load(decision["job"]) or {}
            calls_path = Path(store.path(decision["job"], "calls.jsonl"))
            calls = [json.loads(x) for x in calls_path.read_text(encoding="utf-8").splitlines()] if calls_path.exists() else []
            shutil.copytree(store.path(decision["job"]), jobs_dir / f"{k:02d}_{run}_{decision['job']}")
            ok, why = judge(s["want"], decision, answered, ai_calls[0])
            got.append({"model": model, "n": k, "run": run, "said": s["said"], "state": state_text(s["state"]), "want": want_text(s["want"]),
                        "ok": ok, "why": why, "action": decision["action"], "case": decision.get("case"), "domain": decision.get("domain"),
                        "label": decision.get("label"), "reason": decision.get("reason", ""), "pick": (job.get("ai") or {}).get("pick"),
                        "ai_calls": ai_calls[0], "ms": [c["ms"] for c in calls], "raw": [c["raw"] for c in calls], "job": decision["job"]})
            agent.reset_conversation()
    return got


def report(got, models, runs, warmed, fake):
    lines = [f"# 第一關的真模型量測（{datetime.now():%Y-%m-%d %H:%M}）", "",
             f"- 模型：{'假的 AI（照答案挑）' if fake else '、'.join(models)}；每一句 {runs} 次；句子與答案照草案的表（框架討論紀錄第 5 節〈role〉第一步）",
             "- 開始前先叫一次模型：" + ("（假的，不叫）" if fake else "、".join(f"{m} {warmed[m]} 秒" for m in models)), ""]
    head = "| # | 句子 | 當時的狀況 | 答案 | " + " | ".join(models) + " |"
    lines += [head, "|" + "---|" * (4 + len(models))]
    for k, s in enumerate(SENTENCES, 1):
        cells = []
        for m in models:
            rows = [g for g in got if g["model"] == m and g["n"] == k]
            marks = "".join("✓" if g["ok"] else "✗" for g in rows)
            wrong = "；".join(sorted({g["why"] for g in rows if not g["ok"]}))
            cells.append(f"{sum(g['ok'] for g in rows)}/{len(rows)} {marks}" + (f"（{wrong}）" if wrong else ""))
        lines.append(f"| {k} | {s['said']} | {state_text(s['state'])} | {want_text(s['want'])} | " + " | ".join(cells) + " |")
    lines += ["", "| 模型 | 每一句都對的 | 對的次數 | 叫 AI 一次（中位數／最慢，毫秒） | 超過 " + f"{AI_MS} 毫秒的次數 | 好幾個都像、對不到 |",
              "|---|---|---|---|---|---|"]
    for m in models:
        rows = [g for g in got if g["model"] == m]
        per = [all(g["ok"] for g in rows if g["n"] == k) for k in range(1, len(SENTENCES) + 1)]
        ms = [x for g in rows for x in g["ms"]]
        odd = sum(1 for g in rows if g["case"] in ("好幾個都像", "對不到"))
        lines.append(f"| {m} | {sum(per)}/{len(per)} | {sum(g['ok'] for g in rows)}/{len(rows)} | "
                     + (f"{statistics.median(ms):.0f}／{max(ms)}" if ms else "—") + f" | {sum(1 for x in ms if x > AI_MS)} | {odd} |")
    lines += ["", "規則 2：26b 每一句 3／3 對（e4b、31b 照實記）；規則 3：第一關叫 AI 一次在 "
              f"{AI_MS} 毫秒內（26b）。「答應了卻沒設」看主對話評測的 bg_track_spoken、bg_remind_spoken。", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="gemma4:26b", help="逗號隔開可以量好幾個")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--fake", action="store_true", help="假的 AI 照答案挑（只驗證評測本身）")
    ap.add_argument("--out", type=Path, help="結果放哪裡（預設 evals/results/gate_<時間>/）")
    args = ap.parse_args(argv)
    models = ["fake"] if args.fake else [m.strip() for m in args.model.split(",") if m.strip()]
    out = args.out or PROJECT / "evals" / "results" / f"gate_{datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)
    cwd, tmp = os.getcwd(), tempfile.mkdtemp(prefix="gate_run_")
    os.environ.setdefault("AGENT_PERF_LOG", "0")
    try:
        agent, gate, index_name = setup(tmp)
        got, warmed = [], {}
        for m in models:
            warmed[m] = None if args.fake else warm(m)
            jobs = out / "jobs" / m.replace(":", "-")
            jobs.mkdir(parents=True, exist_ok=True)
            got += measure(agent, gate, index_name, "gemma4:26b" if args.fake else m, args.runs, args.fake, jobs)
            if args.fake:
                for g in got:
                    g["model"] = m
    finally:
        os.chdir(cwd)
        shutil.rmtree(tmp, ignore_errors=True)
    with open(out / "runs.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(g, ensure_ascii=False) + "\n" for g in got)
    text = report(got, models, args.runs, warmed, args.fake)
    (out / "report.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"報表：{out}/report.md")
    return 0 if all(g["ok"] for g in got) else 1


if __name__ == "__main__":
    sys.exit(main())
