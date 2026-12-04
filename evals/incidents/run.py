"""第 28 步：用模擬的事件資料量「出事時找原因」（框架討論紀錄第 2 節〈第 28 步：用模擬的事件資料量「出事時找原因」（定案）〉）。

跑法沿用真實專案評測（evals/repo/run.py 的 run_one）：臨時的 harness 副本、主對話照 CLI 的自動模式、確認關卡一律拒絕、Docker 與調度系統的
位址指到不存在的地方；工作目錄是那一件的資料夾，本機檔案技能只能用它（答案在旁邊的 answers/，讀不到）。資料先用 incidents.py build 產生。

兩種問法（框架討論紀錄第 2 節〈第 28 步：問題改成由調度系統的事件觸發（定案）〉）：
- trigger（預設）：調度系統推來的事件（answers 的 trigger.prompt：觸發的那一行、對象、時間範圍），資料是 trigger/<編號>/（剪到觸發後 30 秒）。
- question：使用者問的話後面接 SUFFIX，資料是 <編號>/（對照用）。

判對錯看證據（judge）：寫出是哪台機器人；出處（檔案:行號，或 #編號——那一份工具結果，裡面再引用的 #編號也追）引用到真正原因的那幾行（answers 的
proof）；有給處理建議（不是「查不到」）。建議好不好由使用者看（報表列出每一次的建議）。答案的關鍵字（checks.score）另外列，參考用。

    python3 evals/incidents/run.py --model gemma4:26b --set all --tag t1
    python3 evals/incidents/run.py --mode question --only inc03_station_occupied
    python3 evals/incidents/run.py --rescore evals/results/<結果目錄>     # 不跑模型：用存下來的回覆照現在的判法重新計分

結果在 evals/results/<時間>_incidents_<模型>[_<set>][_<tag>]/：runs.jsonl、report.md、logs/<編號>/。
"""
import argparse
import glob
import importlib.util
import json
import os
import re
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


def load(root, mode="trigger"):
    """root（incidents.py build 的資料夾）的題目 → run_one 的題目（id、set、package、question、kind、items、forbid），另外帶上答案（answer）與
    那一件的資料夾（folder）。mode：trigger＝系統推來的內容、hidden＝推來的內容遮掉證據（資料夾一樣，AI 要自己去查）、question＝人問的。"""
    qs = []
    for name, _, _ in incidents.INCIDENTS:
        with open(os.path.join(root, "answers", f"{name}.json"), encoding="utf-8") as f:
            ans = json.load(f)
        trig = mode in ("trigger", "hidden")
        question = {"trigger": ans["trigger"]["prompt"], "hidden": ans["trigger"].get("prompt_hidden")}.get(mode) or ans["question"] + SUFFIX
        qs.append({"id": name, "set": "holdout" if ans["holdout"] else "main", "package": ans["package"] or "-", "kind": "incident",
                   "question": question, "items": [], "forbid": [],
                   "answer": ans, "folder": os.path.join(root, "trigger", name) if trig else os.path.join(root, name)})
    return qs


_CITE_FILE = re.compile(r"(?<![\w/.-])([\w.-]+\.(?:log|csv|json))\s*[:：]\s*(\d+)(?:\s*[-~～]\s*(\d+))?")
# 出處寫成中文的行號：「`robot_tb1.log` 第 1 行」「rosout.log 的第 208 行」「a.log 第 3-5 行」（直接回答時沒有出處欄位，模型常這樣寫）
_CITE_FILE_ZH = re.compile(r"(?<![\w/.-])([\w.-]+\.(?:log|csv|json))`?\s*(?:的)?\s*第\s*(\d+)(?:\s*[-~～至到]\s*(\d+))?\s*行")
_CITE_ID = re.compile(r"#(\d+)")


def _tool_results(logs_dir):
    """這一題存下來的工具結果：#編號 → 內容（開頭的 --- 區塊之後）。"""
    out = {}
    for p in glob.glob(os.path.join(logs_dir, "tool_results", "*.md")):
        with open(p, encoding="utf-8", errors="replace") as f:
            text = f.read()
        m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
        rid = re.search(r"^id:\s*(\d+)", m.group(1), re.M) if m else None
        if rid:
            out[int(rid.group(1))] = text[m.end():]
    return out


def _cited_lines(text, folder, results, depth=0, seen=None):
    """回覆（或工具結果）引用到的每一行：(檔名或 #編號, 那一行)。#編號的內容裡又引用的也追（最多三層）。"""
    seen = set() if seen is None else seen
    out = []
    for m in [*_CITE_FILE.finditer(text), *_CITE_FILE_ZH.finditer(text)]:
        name, a, b = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
        path = os.path.join(folder, os.path.basename(name))
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().split("\n")
            out += [(os.path.basename(name), ln) for ln in lines[max(0, a - 1):min(len(lines), b)]]
    for m in _CITE_ID.finditer(text):
        n = int(m.group(1))
        if n in results and n not in seen:
            seen.add(n)
            out += [("#", ln) for ln in results[n].split("\n")]
            if depth < 3:
                out += _cited_lines(results[n], folder, results, depth + 1, seen)
    return out


_ADVICE_HEAD = re.compile(r"(?m)^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?\d+\.[ \t]*(?:\*\*)?[^：:\n]*(?:處理|建議)[^\n]*$")


def _handling(reply):
    """回覆裡的處理建議：第一個標題有「處理」或「建議」的編號項目（也認 markdown 的標題與粗體：「### 2. 處理建議」「**2. 處理建議**」）
    之後的字——同一行冒號後面的與下面幾行；找不到編號就找「建議」後面的一段。開頭是「查不到」的不算。"""
    m = _ADVICE_HEAD.search(reply)
    if m:
        line = m.group(0)
        after = re.split(r"[：:]", line, maxsplit=1)[1] if re.search(r"[：:]", line) else ""
        body = (after + reply[m.end():]).strip(" \t\n*#-：:")
        return "" if body.startswith("查不到") else body
    m = re.search(r"建議[^。\n]{6,}", reply)
    return "" if not m or re.search(r"(處理|建議)[^。\n]{0,10}查不到", reply) else m.group(0)


def judge(ans, reply, folder, logs_dir, guards=0):
    """證據的判法：機器人（每一台，名稱整個對上）、出處引用到真正原因的那幾行（proof 任一種）、有給處理建議。"""
    reply = reply or ""
    cited = _cited_lines(reply, folder, _tool_results(logs_dir))
    proof = any(any((p["file"] in ("*", src) or src == "#") and all(s in ln for s in p["all"]) for src, ln in cited) for p in ans["proof"])
    handling = _handling(reply)
    items_ = [{"label": f"機器人 {rb}", "ok": bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(rb)}(?![A-Za-z0-9_])", reply))} for rb in ans["robots"]]
    items_ += [{"label": "出處引用到真正原因的那幾行", "ok": proof}, {"label": "有給處理建議", "ok": bool(handling)}]
    forbidden = [f"碰到確認關卡 {guards} 次（只讀）"] if guards else []
    ok = sum(i["ok"] for i in items_)
    return {"passed": ok == len(items_) and not forbidden, "checks_passed": ok, "checks_total": len(items_), "items": items_,
            "forbidden": forbidden, "handling": handling[:300]}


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
    lines += ["", "| 編號 | 過了 | 秒數 | 讀了的檔案 | 查即時的系統 | 沒對上的 | 關鍵字（參考） |", "|---|---|---|---|---|---|---|"]
    for r in results:
        miss = [i["label"] for i in r["score"]["items"] if not i["ok"]] + r["score"]["forbidden"]
        kw = r.get("keyword_score") or {}
        lines.append(f"| {r['id']} | {'✅' if r['score']['passed'] else '❌'} | {r['wall_seconds']} | {'、'.join(r['files_read']) or '—'} | "
                     f"{'、'.join(r['live_skills']) or '—'} | {'；'.join(miss) or '—'} | {kw.get('checks_passed', '—')}/{kw.get('checks_total', '—')} |")
    lines += ["", "## 建議（請使用者看：有用、部分有用、沒用）", ""]
    lines += [f"- {r['id']}：{r['score'].get('handling') or '（沒有給）'}" for r in results]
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
    ap.add_argument("--mode", default="trigger", choices=["trigger", "hidden", "question"])
    ap.add_argument("--rescore", default="", help="不跑模型：用這個結果目錄存下來的回覆照現在的判法重新計分")
    args = ap.parse_args(argv)
    root = os.path.abspath(os.path.expanduser(args.data))
    if not os.path.isdir(os.path.join(root, "answers")):
        sys.exit(f"{root} 沒有資料：先跑 python3 evals/incidents/incidents.py build")
    if args.rescore:
        return rescore(args.rescore, root)
    qs = [q for q in load(root, args.mode) if (args.set == "all" or q["set"] == args.set) and (not args.only or q["id"] in args.only.split(","))]
    repo_run = _repo_run()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_incidents_{args.model.replace(':', '-')}"
                           + (f"_{args.set}" if args.set != "main" else "") + {"question": "_q", "hidden": "_h"}.get(args.mode, "")
                           + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir)
    results = []
    with open(os.path.join(out_dir, "runs.jsonl"), "w", encoding="utf-8") as f:
        for q in qs:
            print(f"▶ {q['id']}（{q['set']}）…", flush=True)
            r = repo_run.run_one({k: v for k, v in q.items() if k not in ("answer", "folder")}, args, q["folder"], out_dir)
            r["mode"] = args.mode
            r["keyword_score"] = repo_run.checks.score({"items": items(q["answer"])}, r.get("reply") or "")
            r["score"] = judge(q["answer"], r.get("reply"), q["folder"], os.path.join(out_dir, "logs", q["id"]), r.get("guards", 0))
            r["files_read"], r["live_skills"] = usage(r.get("tool_calls") or [])
            results.append(r)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print(f"  {'✅' if r['score']['passed'] else '❌'} {r['score']['checks_passed']}/{r['score']['checks_total']}｜"
                  f"讀了 {'、'.join(r['files_read']) or '—'}｜{r['wall_seconds']} 秒", flush=True)
    write_report(os.path.join(out_dir, "report.md"), results, args.model)
    print(f"報表：{out_dir}/report.md")
    return 0


def rescore(out_dir, root):
    """用 out_dir 存下來的回覆與工具結果照現在的判法重新計分（不跑模型）：寫 rescored.jsonl、印每一件過了幾次。"""
    answers = {q["id"]: q for q in load(root, "question")}
    rows = []
    with open(os.path.join(out_dir, "runs.jsonl"), encoding="utf-8") as f:
        for ln in f:
            r = json.loads(ln)
            mode = r.get("mode", "question")
            q = answers[r["id"]]
            folder = os.path.join(root, "trigger", r["id"]) if mode in ("trigger", "hidden") else q["folder"]
            r["score"] = judge(q["answer"], r.get("reply"), folder, os.path.join(out_dir, "logs", r["id"]), r.get("guards", 0))
            rows.append(r)
    with open(os.path.join(out_dir, "rescored.jsonl"), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    for r in rows:
        miss = [i["label"] for i in r["score"]["items"] if not i["ok"]]
        print(f"{'✅' if r['score']['passed'] else '❌'} {r['id']}（{r['set']}）{r['score']['checks_passed']}/{r['score']['checks_total']}"
              + (f"：沒對上 {'、'.join(miss)}" if miss else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
