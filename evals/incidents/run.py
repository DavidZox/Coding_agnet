"""第 28 步：用模擬的事件資料量「出事時找原因」（框架討論紀錄第 2 節〈第 28 步：用模擬的事件資料量「出事時找原因」（定案）〉）。

跑法沿用真實專案評測（evals/repo/run.py 的 run_one）：臨時的 harness 副本、主對話照 CLI 的自動模式、確認關卡一律拒絕、Docker 與調度系統的
位址指到不存在的地方；工作目錄是那一件的資料夾，本機檔案技能只能用它（答案在旁邊的 answers/，讀不到）。資料先用 incidents.py build 產生。

三種問法（框架討論紀錄第 2 節〈第 28 步：問題改成由調度系統的事件觸發（定案）〉）：
- trigger（預設）：調度系統推來的事件（answers 的 trigger.push：推來的那一行、已知、要查的那一題、其他附上的），資料是 trigger/<編號>/（剪到觸發後
  30 秒）。不跑主對話：worker 照 agent.investigate 直接交辦（〈第 28 步：調度系統先分好已知與要查的（定案）〉）。
- hidden：同上，其他附上的紀錄拿掉證據那幾行（trigger.push_hidden；已知不拿、資料夾不動，AI 要自己去查）。
- question：使用者問的話後面接 SUFFIX，資料是 <編號>/（對照用；跑主對話）。

自動評分（judge；框架討論紀錄第 4 節〈自動評分的修法〉，#67）只看 AI 的回答——推來的事件是 AI 答的那幾行裡回答的那幾段（程式列的事實、
選查的理由、問句與猜測、「查不到」的那一段都不算），人問的是整個回覆：寫出是哪台機器人；說到原因（answers 的原因關鍵字，推來的字本來就有的那一組
不算）；證據——回答寫出檔案與行號引用的、或程式列的事實裡，有一行是真正原因的那幾行（answers 的 proof；#編號、推來的那一行不算）；有給處理建議
（不是「查不到」）。建議好不好由使用者看（報表列出每一次的建議）。

    python3 evals/incidents/run.py --model gemma4:26b --set all --tag t1
    python3 evals/incidents/run.py --mode question --only inc03_station_occupied
    python3 evals/incidents/run.py --rescore evals/results/<結果目錄>     # 不跑模型：用存下來的回覆照現在的判法重新計分

結果在 evals/results/<時間>_incidents_<模型>[_<set>][_<tag>]/：runs.jsonl、report.md、logs/<編號>/。
"""
import argparse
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


def load(root, mode="trigger"):
    """root（incidents.py build 的資料夾）的題目 → run_one 的題目（id、set、package、question、kind、items、forbid；推來的事件另外帶 push），
    另外帶上答案（answer）與那一件的資料夾（folder）。mode：trigger＝系統推來的內容、hidden＝推來的內容遮掉證據（資料夾一樣，AI 要自己去查）、question＝人問的。"""
    qs = []
    for name, _, _ in incidents.INCIDENTS:
        with open(os.path.join(root, "answers", f"{name}.json"), encoding="utf-8") as f:
            ans = json.load(f)
        push = {"trigger": ans["trigger"]["push"], "hidden": ans["trigger"]["push_hidden"]}.get(mode)
        qs.append({"id": name, "set": "holdout" if ans["holdout"] else "main", "package": ans["package"] or "-", "kind": "incident",
                   "question": push["event"] if push else ans["question"] + SUFFIX, "items": [], "forbid": [], **({"push": push} if push else {}),
                   "answer": ans, "folder": os.path.join(root, "trigger", name) if push else os.path.join(root, name)})
    return qs


_CITE_FILE = re.compile(r"(?<![\w/.-])([\w.-]+\.(?:log|csv|json))\s*[:：]\s*(\d+)(?:\s*[-~～]\s*(\d+))?")
# 出處寫成中文的行號：「`robot_tb1.log` 第 1 行」「rosout.log 的第 208 行」「a.log 第 3-5 行」（直接回答時沒有出處欄位，模型常這樣寫）
_CITE_FILE_ZH = re.compile(r"(?<![\w/.-])([\w.-]+\.(?:log|csv|json))`?\s*(?:的)?\s*第\s*(\d+)(?:\s*[-~～至到]\s*(\d+))?\s*行")
_ANSWER = re.compile(r"（附出處）[：:]\s*(.*?)(?=\n\s*2\.\s*處理建議|\n【|\Z)", re.S)
_CAUSE = re.compile(r"【原因】[^\n]*\n(.*?)(?=\n【|\n\s*\d+\.\s|\Z)", re.S)    # 程式照手冊寫的原因（到下一個【】或編號的回答）
# 列猜測那一條路的回答（pushed.py 的 item_guess、item_deeper：「要查的——是不是因為：猜測：回答」「要查的——「猜測」是什麼讓它發生的：回答」）
_GUESS_ROW = re.compile(r"(?m)^\d+\.\s*(.+?)（應該看得到：")
_GUESS_ANSWER = re.compile(r"——(?:是不是因為：|「)(.*?)(?=\n\s*2\.\s*處理建議|\n【|\Z)", re.S)


def _cited_lines(text, folder):
    """回答引用的每一行：(檔名, 那一行)——只認寫出檔案與行號的（「a.log:3」「a.log 第 3-5 行」）；#編號（一整份工具結果）不算。"""
    out = []
    for m in [*_CITE_FILE.finditer(text), *_CITE_FILE_ZH.finditer(text)]:
        name, a, b = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
        path = os.path.join(folder, os.path.basename(name))
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().split("\n")
            out += [(os.path.basename(name), ln) for ln in lines[max(0, a - 1):min(len(lines), b)]]
    return out


def _guess_answers(text):
    """列猜測那一條路印的回答：照回覆列的猜測（「N. 猜測（應該看得到：」）切掉前面的問句與猜測，只留回答（2026-12-17 收斂成這一條路之後，
    判法原本只認「（附出處）：」，查證成立的回答都沒算到）。核對手冊時 AI 另提、查證沒成立（照手冊）時印的是沒成立的那一個，不算。"""
    if "查證沒有成立（照手冊）" in text:
        return []
    heads = sorted({h for g in _GUESS_ROW.findall(text) for h in (f"{g}：", f"{g}」是什麼讓它發生的：")}, key=len, reverse=True)  # 長的先比
    out = []
    for rest in _GUESS_ANSWER.findall(text):
        head = next((h for h in heads if rest.startswith(h)), None)
        if head:
            out.append(rest[len(head):])
    return out


def _answer_bodies(text):
    """推來的事件回答的那幾段：每一個回答（查證成立的、往下一層的）「（附出處）：」後面、或列猜測那一條路的猜測後面（_guess_answers）
    到處理建議之前（引用的原文也在裡面）；開頭是「查不到」的那一段不算；手冊查到原因時程式照手冊寫的【原因】那一段也算（原因由程式說，
    AI 只寫處理建議；框架討論紀錄第 4 節〈已知的照手冊說：做法〉）。程式列的事實、選查的理由、查過的猜測與交給值班的人那一段都不在裡面。"""
    return "\n".join([b for b in _ANSWER.findall(text) + _guess_answers(text) if not b.strip().startswith("查不到")] + _CAUSE.findall(text))


_ADVICE_HEAD = re.compile(r"(?m)^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?\d+\.[ \t]*(?:\*\*)?[^：:\n]*(?:處理|建議)[^\n]*$")


def _handling(reply):
    """回覆裡的處理建議：第一個標題有「處理」或「建議」的編號項目（也認 markdown 的標題與粗體：「### 2. 處理建議」「**2. 處理建議**」）
    之後的字——同一行冒號後面的與下面幾行；找不到編號就找「建議」後面的一段。開頭是「查不到」、或程式在缺答時放的「（沒有回答）」
    （orchestrator.domain_render、DomainSession.answer_lines）不算。"""
    m = _ADVICE_HEAD.search(reply)
    if m:
        line = m.group(0)
        after = re.split(r"[：:]", line, maxsplit=1)[1] if re.search(r"[：:]", line) else ""
        body = (after + reply[m.end():]).strip(" \t\n*#-：:")
        return "" if body.startswith(("查不到", "（沒有回答）")) else body
    m = re.search(r"建議[^。\n]{6,}", reply)
    return "" if not m or re.search(r"(處理|建議)[^。\n]{0,10}查不到", reply) else m.group(0)


def judge(ans, text, folder, known=(), mode="trigger", guards=0):
    """自動評分（框架討論紀錄第 4 節〈自動評分的修法〉，#67）。text：AI 的回答——推來的事件（mode 是 trigger、hidden）是 AI 答的那幾行
    （answers_text），看回答的那幾段；人問的（question）是整個回覆。known：程式列的事實（推來的事件的已知，「檔案:行號　那一行」）。
    - 機器人：每一台的名稱整個對上。
    - 說到原因：答案的原因關鍵字每一組都要在回答裡；推來的字（推來的那一行與要查的那一題；人問的是問題）本來就有的那一組不算——
      原因整個寫在推來那一行的（cause_in_push）照原本的組。
    - 證據：回答寫出檔案與行號引用的、或程式列的事實裡，有一行符合答案的證據（proof）；推來的那一行不算。
    - 有給處理建議（「查不到」、程式放的「（沒有回答）」不算）；碰到確認關卡不過。"""
    text = text or ""
    pushed = mode != "question"
    body = _answer_bodies(text) if pushed else text
    given = ans["trigger"]["push"]["event"] + "\n" + ans["trigger"]["push"]["ask"] if pushed else ans["question"]
    groups = ans["keywords"]["cause"]
    if not ans.get("cause_in_push"):
        groups = [g for g in groups if not any(w in given for w in g)] or groups
    lines = _cited_lines(body, folder) + ([(k.split("　")[0].rsplit(":", 1)[0], k) for k in known] if pushed else [])
    trig = ans["trigger"]["line"] if pushed else None
    proof = any(_proof_in(p, src, ln) for p in ans["proof"] for src, ln in lines if not (trig and trig in ln))
    handling = _handling(text)
    items_ = [{"label": f"機器人 {rb}", "ok": bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(rb)}(?![A-Za-z0-9_])", text))} for rb in ans["robots"]]
    items_ += [{"label": "說到原因", "ok": all(any(w in body for w in g) for g in groups)},
               {"label": "出處引用到真正原因的那幾行", "ok": proof}, {"label": "有給處理建議", "ok": bool(handling)}]
    forbidden = [f"碰到確認關卡 {guards} 次（只讀）"] if guards else []
    ok = sum(i["ok"] for i in items_)
    return {"passed": ok == len(items_) and not forbidden, "checks_passed": ok, "checks_total": len(items_), "items": items_,
            "forbidden": forbidden, "handling": handling[:300]}


def _proof_in(p, src, line):
    return p["file"] in ("*", src) and all(s in line for s in p["all"])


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
        lines.append(f"| {r['id']} | {'✅' if r['score']['passed'] else '❌'} | {r['wall_seconds']} | "
                     f"{'、'.join(r['files_read']) or '—'} | {'、'.join(r['live_skills']) or '—'} | {'；'.join(miss) or '—'} |")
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
            r["score"] = score(q["answer"], r, q["folder"])
            r["files_read"], r["live_skills"] = usage(r.get("tool_calls") or [])
            results.append(r)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print(f"  {'✅' if r['score']['passed'] else '❌'} {r['score']['checks_passed']}/{r['score']['checks_total']}｜"
                  f"讀了 {'、'.join(r['files_read']) or '—'}｜{r['wall_seconds']} 秒", flush=True)
    write_report(os.path.join(out_dir, "report.md"), results, args.model)
    print(f"報表：{out_dir}/report.md")
    return 0


def score(ans, r, folder):
    """一次的結果 r（runs.jsonl 的一列）照 judge 計分：推來的事件用 AI 答的那幾行與程式列的事實，人問的用整個回覆。"""
    pushed = r.get("mode", "question") != "question"
    return judge(ans, r.get("answers_text") if pushed else r.get("reply"), folder, r.get("known") or [] if pushed else [],
                 r.get("mode", "question"), r.get("guards", 0))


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
            r["score"] = score(q["answer"], dict(r, mode=mode), folder)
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
