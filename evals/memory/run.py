"""人按「記住」時另外叫的那一次 AI（agent_core/main_session/remember.py：看整段原始紀錄）的真模型評測：題目在 sentences.json（16 段：7 段自己就看得懂、
9 段指著前面說的——m13～m16 是改成看整段對話之前加的：指著很前面說的、長的對話裡指著 AI 的回答、長的對話裡自己就看得懂的；答案量之前寫好），每一段的對話照順序寫進
原始紀錄（跟真的一回合寫的一樣：人、AI），再走跟網頁同一條路（agent.memory_draft：程式從原始紀錄列這段對話從頭到尾、另外叫一次 AI 寫第幾句與換哪幾個字、
程式換字、抄原文、查名單、核對），只到卡片為止（按「取消」收掉，不存）。框架討論紀錄第一百一十四次的量法第 2 條（量之前寫的；使用者 12-29 定「第二種」之後的量法
第 2 條照舊，只寫明下面兩項怎麼算）：每個模型 16 段 × 3 次＝48 次裡——
① 沒有改存原話（AI 回的程式核對過、用上了：照它的換字做，或它說沒有要換的；程式擋下來存原話、叫不到模型是沒過）最多沒過 4 次；② 第幾句填得對（自己就看得懂的填 []；指著前面說的至少填一句說到那個東西的、填的都在可以填的那幾句裡；照 AI 最後一次回的算，
程式擋下來存原話時也是）最多沒過 5 次；③ 要記的事有一定要有的字最多沒過 5 次；④ 卡片上沒有人沒說的名字（不在人寫的、也不在卡片引用的句子裡的）0 次。每一筆都要人看過（報告列全部）。
跑的次數不是 3 次時，允許沒過的次數照比例算。當時的狀況照第一關的評測（evals/gate/run.py：名單、工作目錄寫死的幾個名字），在臨時目錄複製一份專案跑，不碰正式的 logs/。

    python3 evals/memory/run.py --model gemma4:26b,gemma4:e4b --runs 3
    python3 evals/memory/run.py --fake --runs 1        # 假的 AI 照 sample 回（一種對的換法）：只驗證評測本身（第一關的自我測試跑這個）

結果寫到 evals/results/memory_<時間>/：runs.jsonl（每一段每一次：卡片、AI 最後一次回的第幾句與換法、四項的結果、送出去的全文在 jobs/<模型>/）、report.md。"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path.insert(0, str(PROJECT))
from evals.gate.run import COPY, WORK_DIRS, fleet_roster, names_run, warm  # noqa: E402  名單、工作目錄、先叫一次：跟第一關的評測同一份

DOC = json.loads((HERE / "sentences.json").read_text(encoding="utf-8"))
PASSAGES = DOC["passages"]
BASE = 48                                                         # 16 段 × 3 次
LIMITS = {"fallback": 4, "lines": 5, "must": 5, "unsaid": 0}      # BASE 次裡最多幾次沒過（第一百一十四次量之前寫的）
NAMES = {"fallback": "沒有改存原話", "lines": "第幾句填得對", "must": "有一定要有的字", "unsaid": "卡片上沒有人沒說的名字"}


def _flat(text):
    return "".join((text or "").split()).casefold()


def check(p, card, lines, unsaid, used):
    """一段的一次 → {fallback, lines, must, unsaid: 過了沒（True 是過了）, why: 沒過的原因}。card：卡片；lines：AI 最後一次回的第幾句（程式核對前的：job 的 ai.lines）；
    unsaid：卡片上人沒說的名字（unsaid_names）；used：AI 回的用上了沒（job 的 check 是空的：照它的換字做，或它說沒有要換的）。"""
    why = []
    ok = {"fallback": used}
    if not ok["fallback"]:
        why.append(card["how"])
    want = set(p["lines"])
    ok["lines"] = set(lines) <= want and (bool(set(lines) & set(p["need"])) if p.get("need") else not lines)
    if not ok["lines"]:
        why.append(f"第幾句填了 {lines}（可以填 {sorted(want) or '[]'}" + (f"，至少要有 {p['need']} 其中一句" if p.get("need") else "") + "）")
    miss = [m if isinstance(m, str) else "／".join(m) for m in p["must"] if not any(_flat(w) in _flat(card["what"]) for w in ([m] if isinstance(m, str) else m))]
    ok["must"] = not miss
    if miss:
        why.append("要記的事沒有 " + "、".join(miss))
    ok["unsaid"] = not unsaid
    if unsaid:
        why.append("卡片上有人沒說的 " + "、".join(unsaid))
    return {**ok, "why": "；".join(why)}


def unsaid_names(agent, card):
    """卡片上的要記的事裡，人寫的與卡片引用的句子裡都沒有的名字（像名字的詞：lookup.names；名單上的東西照是哪一個對）。"""
    from agent_core.retrieval.lookup import lost
    src = "\n".join([card["said"], *(q["text"] for q in card["quote"])])
    found = agent._memory_found({"src": src, "what": card["what"]})
    keys = {(h["domain"], h["key"]) for h in found["src"]}
    return list(dict.fromkeys(lost(card["what"], src) + [h["name"] for h in found["what"] if (h["domain"], h["key"]) not in keys]))


def setup(tmp):
    for item in COPY:
        shutil.copytree(PROJECT / item, Path(tmp) / item, ignore=shutil.ignore_patterns("__pycache__"))
    sys.path.insert(0, tmp)
    os.chdir(tmp)
    from agent_core.common.config import DOMAINS_ALL
    from agent_core.main_session.agent import SkillAgent
    agent = SkillAgent(model="gemma4:26b", max_history=None)
    agent.domains_on = agent.domains_on or DOMAINS_ALL
    agent.roster_reader = fleet_roster("tb2")                   # 題目裡的車、工作包都在名單上
    agent.roster_run = names_run(Path(tmp) / "_files")          # 容器、工作目錄裡的檔案也查得到
    return agent


def fake_chat(p):
    """假的 AI（只驗證評測本身）：第幾句回可以填的那幾句，換法回 sample（一種對的換法）。"""
    def chat(**kw):
        return {"message": {"content": json.dumps({"lines": p["lines"], "swaps": p["sample"]}, ensure_ascii=False)}, "prompt_eval_count": 1, "eval_count": 1}
    return chat


def measure(agent, model, runs, fake, jobs_dir):
    import ollama
    real, got = ollama.chat, []
    agent.set_main_model(model)
    for p in PASSAGES:
        for run in range(1, runs + 1):
            agent.reset_conversation()
            for who, text in p["dialog"]:                             # 寫進原始紀錄（記住從這裡讀；真的一回合怎麼寫的在第一關的自我測試 t_transcript）
                agent.transcript_add(who, text)
            agent.current_cwd = WORK_DIRS[(run - 1) % len(WORK_DIRS)]
            ollama.chat = fake_chat(p) if fake else real
            try:
                card = agent.memory_draft(p["said"])
            finally:
                ollama.chat = real
            store = agent.memory_store()
            job = store.load(card["job"]) or {}
            agent.memory_save(card["job"], False)                     # 按「取消」：不存
            shutil.copytree(store.path(card["job"]), jobs_dir / f"{p['id']}_{run}_{card['job']}")
            ai = job.get("ai") or {}
            lines, used = ai.get("lines") or [], not job.get("check")
            res = check(p, card, lines, unsaid_names(agent, card), used)
            got.append({"model": model, "id": p["id"], "kind": p["kind"], "run": run, "said": p["said"], "what": card["what"], "ai_lines": lines,
                        "quote": [q["text"] for q in card["quote"]], "about": [a["name"] for a in card["about"]], "scope": card["scope"], "how": card["how"],
                        "used": used, "ai_swaps": ai.get("swaps") or [], "error": ai.get("error"), "ms": ai.get("ms"),
                        **{k: res[k] for k in LIMITS}, "why": res["why"], "job": card["job"]})
    return got


def verdict(rows):
    """一個模型的每一項 → {項: (過了幾次, 允許沒過幾次, 過了沒)}（允許沒過的次數照 BASE 次的比例）。"""
    total = len(rows)
    return {k: (sum(r[k] for r in rows), LIMITS[k] * total // BASE, total - sum(r[k] for r in rows) <= LIMITS[k] * total // BASE) for k in LIMITS}


def report(got, models, runs, warmed, fake):
    lines = [f"# 按「記住」時另外叫的那一次 AI（看整段原始紀錄；{datetime.now():%Y-%m-%d %H:%M}）", "",
             f"- 模型：{'假的 AI（照 sample 回）' if fake else '、'.join(models)}；每一段 {runs} 次；題目與答案在 evals/memory/sentences.json（量之前寫的）",
             "- 開始前先叫一次模型：" + ("（假的，不叫）" if fake else "、".join(f"{m} {warmed[m]} 秒" for m in models)),
             f"- 標準（第一百一十四次量之前寫的；{BASE} 次裡最多沒過幾次）：" + "、".join(f"{NAMES[k]} {LIMITS[k]}" for k in LIMITS) + "（跑的次數不同照比例）", "",
             "| 模型 | " + " | ".join(NAMES.values()) + " | 毫秒（中位數／最慢） |", "|---|" + "---|" * (len(NAMES) + 1)]
    for m in models:
        rows = [g for g in got if g["model"] == m]
        v = verdict(rows)
        ms = sorted(r["ms"] for r in rows if r["ms"] is not None)
        lines.append(f"| {m} | " + " | ".join(f"{v[k][0]}/{len(rows)}（{'過' if v[k][2] else '沒過'}）" for k in LIMITS) + " | "
                     + (f"{ms[len(ms) // 2]}／{ms[-1]}" if ms else "—") + " |")
    lines += ["", "| # | 種類 | 人寫的 | " + " | ".join(models) + " |", "|---|---|---|" + "---|" * len(models)]
    for p in PASSAGES:
        cells = []
        for m in models:
            rows = [g for g in got if g["model"] == m and g["id"] == p["id"]]
            marks = "".join("✓" if all(r[k] for k in LIMITS) else "✗" for r in rows)
            wrong = "；".join(sorted({r["why"] for r in rows if r["why"]}))
            cells.append(f"{marks}" + (f"（{wrong}）" if wrong else ""))
        lines.append(f"| {p['id']} | {p['kind']} | {p['said']} | " + " | ".join(cells) + " |")
    lines += ["", "每一筆（要人看過：要記的事｜AI 填的第幾句｜引用的句子｜說到的東西｜怎麼來的；存原話的附 AI 最後一次回的換法）：", ""]
    for g in got:
        swaps = "、".join(f"「{s.get('from')}」→「{s.get('to')}」" if isinstance(s, dict) else str(s) for s in g["ai_swaps"]) or "沒有要換的"
        lines.append(f"- {g['model']} {g['id']}-{g['run']} 「{g['said']}」→ 「{g['what']}」｜{g['ai_lines']}｜" + ("／".join(g["quote"]) or "—") + "｜"
                     + ("、".join(g["about"]) or "—") + f"｜{g['how']}" + ("" if g["used"] else f"（AI 最後一次回的換法：{swaps}）"))
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="gemma4:26b", help="逗號隔開可以量好幾個")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--fake", action="store_true", help="假的 AI 照 sample 回（只驗證評測本身）")
    ap.add_argument("--out", type=Path, help="結果放哪裡（預設 evals/results/memory_<時間>/）")
    args = ap.parse_args(argv)
    models = ["fake"] if args.fake else [m.strip() for m in args.model.split(",") if m.strip()]
    out = (args.out or PROJECT / "evals" / "results" / f"memory_{datetime.now():%Y%m%d_%H%M%S}").resolve()
    out.mkdir(parents=True, exist_ok=True)
    cwd, tmp = os.getcwd(), tempfile.mkdtemp(prefix="memory_run_")
    os.environ.setdefault("AGENT_PERF_LOG", "0")
    try:
        agent = setup(tmp)
        got, warmed = [], {}
        for m in models:
            warmed[m] = None if args.fake else warm(m)
            jobs = out / "jobs" / m.replace(":", "-")
            jobs.mkdir(parents=True, exist_ok=True)
            rows = measure(agent, "gemma4:26b" if args.fake else m, args.runs, args.fake, jobs)
            got += [{**r, "model": m} for r in rows]
    finally:
        os.chdir(cwd)
        shutil.rmtree(tmp, ignore_errors=True)
    with open(out / "runs.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(g, ensure_ascii=False) + "\n" for g in got)
    text = report(got, models, args.runs, warmed, args.fake)
    (out / "report.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"報表：{out}/report.md")
    return 0 if all(v[2] for m in models for v in verdict([g for g in got if g["model"] == m]).values()) else 1


if __name__ == "__main__":
    sys.exit(main())
