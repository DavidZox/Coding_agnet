"""句型站（agent_core/main_session/mood.py）的真模型評測：同一批句子（sentences.json，跑之前寫好）照程式真的那一支 mood.judge 判，跟答案比。
框架討論紀錄第一百零八次：實驗量的（~/cah_eval/s108_mood/）新寫的 100 句 e4b 96.0%、26b 97.3%——送出去的字跟實驗一字不差，數字應該一樣；差了先比對送出去的字。
每一次換一個無關的時間（「時間：…」那一行），三次才算三個樣本（CLAUDE.md〈模型有隨機性〉）。
用法：python3 evals/mood/run.py --model gemma4:26b [--runs 3] [--tag 名稱] → evals/results/<時間>_mood_<模型>[_tag]/（results.jsonl、summary.md）。"""
import argparse
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJECT)
from agent_core.main_session import mood          # noqa: E402

TIMES = ("09:12", "13:47", "16:30")               # 跟實驗同樣的三個時間


def epoch_of(hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.now().replace(hour=h, minute=m, second=0, microsecond=0).timestamp()


def score(rows, items):
    """[(id, 判的)…] → 分數：對的比例（全部、每一批）、要緊的錯（「不要…」判成去做——跟程式的 doing 一樣，判成在問、不要以外的都算去做（第一百一十次起；以前只算現在就做、之後叫我）——、取消類判成不要）、之後叫我判得準不準、三次一樣的、秒數。"""
    by = {x["id"]: x for x in items}
    preds = defaultdict(list)
    for r in rows:
        preds[r["id"]].append(r["mood"])
    ok = lambda i, k: k in by[i]["want"]                                                      # noqa: E731
    out = {"全部": f"{sum(ok(i, k) for i, ks in preds.items() for k in ks)}/{sum(map(len, preds.values()))}"}
    for name in dict.fromkeys(x["set"] for x in items):
        ids = [x["id"] for x in items if x["set"] == name]
        out[name] = f"{sum(ok(i, k) for i in ids for k in preds[i])}/{sum(len(preds[i]) for i in ids)}"
    dont = [k for i, ks in preds.items() if by[i]["want"] == [mood.DONT] for k in ks]
    cancel = [k for i, ks in preds.items() if "取消類" in by[i]["note"] for k in ks]
    later_only = [k for i, ks in preds.items() if by[i]["want"] == [mood.LATER] for k in ks]
    said_later = [(i, k) for i, ks in preds.items() for k in ks if k == mood.LATER]
    out.update({"「不要…」判成去做": f"{sum(k not in mood.NOT_DOING for k in dont)}/{len(dont)}", "取消類判成不要": f"{sum(k == mood.DONT for k in cancel)}/{len(cancel)}",
                "之後叫我抓得到": f"{sum(k == mood.LATER for k in later_only)}/{len(later_only)}",
                "判成之後叫我的對": f"{sum(mood.LATER in by[i]['want'] for i, _ in said_later)}/{len(said_later)}",
                "判不出來": sum(k is None for ks in preds.values() for k in ks), "三次一樣": f"{sum(len(set(ks)) == 1 for ks in preds.values())}/{len(preds)}",
                "毫秒中位數": statistics.median(r["ms"] for r in rows) if rows else 0})
    wrong = [(i, by[i]["said"], "/".join(by[i]["want"]), dict(Counter(ks))) for i, ks in preds.items() if any(not ok(i, k) for k in ks)]
    return out, wrong


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    import ollama
    client = ollama.Client(timeout=300)
    items = json.load(open(os.path.join(HERE, "sentences.json"), encoding="utf-8"))["sentences"]
    out_dir = os.path.join(PROJECT, "evals", "results", f"{time.strftime('%Y%m%d_%H%M%S')}_mood_{a.model.replace(':', '_')}" + (f"_{a.tag}" if a.tag else ""))
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    with open(os.path.join(out_dir, "results.jsonl"), "w", encoding="utf-8") as f:
        for run in range(a.runs):
            now = epoch_of(TIMES[run % len(TIMES)])
            for x in items:
                got = mood.judge(client.chat, a.model, x["said"], now=now)
                row = {"run": run + 1, "id": x["id"], "said": x["said"], "want": x["want"], **{k: got[k] for k in ("mood", "reason", "ms", "error", "version", "raw")}}
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
    summary, wrong = score(rows, items)
    lines = [f"# 句型站的真模型評測（{a.model}，{a.runs} 次，提示的版本 {mood.version()}）", ""] + [f"- {k}：{v}" for k, v in summary.items()]
    lines += ["", "## 沒對的", ""] + [f"- {i} 「{s}」答案 {w}，判 {c}" for i, s, w, c in wrong]
    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    json.dump({"model": a.model, "runs": a.runs, "version": mood.version(), "summary": summary, "wrong": wrong},
              open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n".join(lines[:len(summary) + 2]))
    print(out_dir)


if __name__ == "__main__":
    main()
