"""旁觀模式的演練：值班的人的判定（框架討論紀錄第 4 節〈上線前的準備〉3.；還沒有場域，值班的人由 Claude 代勞）。判法先寫好、不在判的時候改：
- 原因：對／部分對／錯／查不到；證據：有（引用的那一行寫著原因）／沒有；建議：可行／有風險／沒有；每一筆寫理由（why）與引用的行（lines）。
判定存在那一輪的 review.jsonl（同一件再判一次換掉舊的）；總表照事件的組（保留組、手冊查到原因、手冊對上但沒查到原因、沒對上手冊）與那一輪的設定列。

    python3 evals/rehearsal/review.py show <結果目錄> [--id 名稱]     # 一件一件列：推來的、AI 的回答、自動評分、標準答案
    python3 evals/rehearsal/review.py add <結果目錄> <名稱> --cause 對 --evidence 有 --advice 可行 --why "…" [--lines "…"]
    python3 evals/rehearsal/review.py summary <結果目錄> [<結果目錄> …]
"""
import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(PROJECT, "evals", "incidents"))
import incidents  # noqa: E402

CAUSE = ("對", "部分對", "錯", "查不到")
EVIDENCE = ("有", "沒有")
ADVICE = ("可行", "有風險", "沒有")
GROUPS = ("保留組", "手冊查到原因", "手冊對上、沒查到原因", "沒對上手冊")


def runs(run_dir):
    with open(os.path.join(run_dir, "runs.jsonl"), encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def verdicts(run_dir):
    """review.jsonl → {名稱: 判定}（同一件後判的蓋掉先判的）。"""
    path = os.path.join(run_dir, "review.jsonl")
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for x in f:
                if x.strip():
                    v = json.loads(x)
                    out[v["id"]] = v
    return out


def add(run_dir, name, cause, evidence, advice, why, lines="", extra=None):
    """記一筆判定（值要是判法裡的；理由不能空）→ 寫回 review.jsonl（同一件換掉舊的）。extra：另外記的（短量的猜到 guessed、老實交給人 honest，short_check.save）。"""
    if cause not in CAUSE or evidence not in EVIDENCE or advice not in ADVICE:
        raise ValueError(f"判定要是 原因 {CAUSE}、證據 {EVIDENCE}、建議 {ADVICE} 之一")
    if not why.strip():
        raise ValueError("要寫理由")
    if name not in {r["id"] for r in runs(run_dir)}:
        raise ValueError(f"{name} 不在這一輪")
    got = verdicts(run_dir)
    got[name] = {"id": name, "cause": cause, "evidence": evidence, "advice": advice, "why": why.strip(), "lines": lines.strip(), **(extra or {})}
    with open(os.path.join(run_dir, "review.jsonl"), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(v, ensure_ascii=False) + "\n" for v in got.values())
    return got[name]


def group(r):
    """事件的組：保留組（模擬資料的保留組）、手冊查到原因、手冊對上但沒查到原因、沒對上手冊。"""
    if r.get("set") == "holdout":
        return GROUPS[0]
    pb = r.get("playbook") or {}
    return GROUPS[1] if pb.get("settled") else GROUPS[2] if pb.get("titles") else GROUPS[3]


def summary(run_dirs):
    """每一輪（設定）每一組：件數、原因的四種、證據有、建議可行、自動評分過、Claude 判「對」跟自動評分一致的、秒數中位數 → 表格的每一列。"""
    rows = []
    for d in run_dirs:
        got = verdicts(d)
        setup = next((r.get("setup") for r in runs(d) if r.get("setup")), {}) or {}
        label = setup.get("model", "") + ("（自由查看）" if setup.get("free") else "") + ("（只留猜測）" if setup.get("guess") else "")
        for g in GROUPS:
            rs = [r for r in runs(d) if r.get("pushed") and group(r) == g]
            if not rs:
                continue
            vs = [got[r["id"]] for r in rs if r["id"] in got]
            auto = [bool((r.get("score") or {}).get("passed")) for r in rs]
            same = sum(1 for r in rs if r["id"] in got and (got[r["id"]]["cause"] == "對") == bool((r.get("score") or {}).get("passed")))
            rows.append({"setup": label, "group": g, "n": len(rs), "judged": len(vs), **{c: sum(v["cause"] == c for v in vs) for c in CAUSE},
                         "evidence": sum(v["evidence"] == "有" for v in vs), "advice": sum(v["advice"] == "可行" for v in vs),
                         "auto": sum(auto), "agree": same, "seconds": statistics.median(r.get("wall_seconds") or 0 for r in rs)})
    return rows


def _show(run_dir, name=None):
    data = os.path.abspath(os.path.expanduser(incidents.OUT))
    for r in runs(run_dir):
        if name and r["id"] != name:
            continue
        print(f"\n==== {r['id']}（{group(r) if r.get('pushed') else '沒有推'}；{r.get('setup')}；{r.get('wall_seconds')} 秒）")
        if not r.get("pushed"):
            continue
        print(f"推來的：{r['push']['event']}\n要查的：{r['push']['ask']}")
        print(f"方向：{[(t['n'], t['question'], t['found']) for t in r.get('directions') or []]}")
        print(f"AI 的回答：\n{r.get('answers_text')}")
        print(f"自動評分：{(r.get('score') or {}).get('passed')}　{[(i['label'], i['ok']) for i in (r.get('score') or {}).get('items') or []]}")
        if r.get("follow_ups"):
            print(f"附在這一件的連帶觸發：{[x['code'] for x in r['follow_ups']]}")
        path = os.path.join(data, "answers", f"{r['id']}.json")
        ans = r.get("key")             # 第二輪（一段班）的標準答案記在每一次的結果裡
        if not ans and os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                ans = json.load(f)
        if ans:
            print(f"標準答案：原因：{ans['cause']}\n　證據：{ans['evidence']}\n　處理：{ans['handling']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="旁觀模式的演練：值班的人的判定")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("show")
    p.add_argument("run_dir")
    p.add_argument("--id", default=None)
    p = sub.add_parser("add")
    p.add_argument("run_dir")
    p.add_argument("name")
    p.add_argument("--cause", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--advice", required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--lines", default="")
    p = sub.add_parser("summary")
    p.add_argument("run_dirs", nargs="+")
    args = ap.parse_args(argv)
    if args.cmd == "show":
        _show(args.run_dir, args.id)
    elif args.cmd == "add":
        print(add(args.run_dir, args.name, args.cause, args.evidence, args.advice, args.why, args.lines))
    else:
        print("| 設定 | 組 | 件數 | 判了 | 對 | 部分對 | 錯 | 查不到 | 證據有 | 建議可行 | 自動評分過 | 跟自動評分一致 | 秒數 |\n" + "|" + "---|" * 13)
        for x in summary(args.run_dirs):
            print(f"| {x['setup']} | {x['group']} | {x['n']} | {x['judged']} | {x['對']} | {x['部分對']} | {x['錯']} | {x['查不到']} | {x['evidence']} | "
                  f"{x['advice']} | {x['auto']} | {x['agree']} | {x['seconds']:.0f} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
