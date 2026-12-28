"""對不對站（agent_core/main_session/agree.py）的真模型評測：網頁在等「對嗎？」時人回的一句（sentences.json，79 句，答案在寫給 AI 的字之前寫好），
照程式真的那一套判——先對對話手冊〈回「對嗎？」〉的字（gate.yes_no，整句一模一樣就是程式的，不叫 AI），對不到才叫 agree.judge，照使用者的做法做
（ACT：判對＝設好、這一句吃掉；判不對、說了別的＝整張取消、這一句照平常處理）——跟答案比；舊的（只對字）程式算一次一起列（對不到的卡片留著，算沒判）。
框架討論紀錄第一百一十一次的量法（定案的做法）：① 危險的（人沒有同意卻判成對：會設一個人沒答應的提醒）0 次；② 漏了另外說的（同意又要別的判成對：
這一句被吃掉，另外要的事沒做）0 次；照實列、不擋：人同意卻沒設（同意又要別的那幾句會取消，要人再說一次；兩格分開填的做法在待辦 #213）。
每一次換卡片上無關的站名、車名（sentences.json 的 cards，第幾次用第幾個），三次才算三個樣本（CLAUDE.md〈模型有隨機性〉）。
用法：python3 evals/agree/run.py --model gemma4:26b [--runs 3] [--tag 名稱] → evals/results/<時間>_agree_<模型>[_tag]/（results.jsonl、summary.md、summary.json）。"""
import argparse
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJECT)
from agent_core.main_session import agree, gate     # noqa: E402

BOOK, NO, KEPT = "手冊的字", "不對", "沒有判（卡片留著）"     # 程式接的那一組；手冊的「不對」（程式才有：只關那一個時機）；舊的對不到、AI 回的不能用
SET, MORE, CANCEL = "同意", "同意又要別的", "其他"               # 答案的三種（sentences.json 的 want：人回的是哪一種）
WORD = {True: SET, False: NO, None: KEPT}                          # 程式對字的結果
ACT = {agree.YES: SET, agree.NO: CANCEL, agree.OTHER: CANCEL, None: KEPT}      # AI 判的照使用者的做法做：對才設好，不對、說了別的整張取消


def score(rows, items, key):
    """[每一次判的…]、題目、看哪一欄（old：只對字；kind：新的）→ (分數, 沒對的)。沒有判（None）算 KEPT：卡片留著，哪一種答案都不是。"""
    by = {x["id"]: x for x in items}
    got = defaultdict(list)
    for r in rows:
        got[r["id"]].append(r[key] or KEPT)
    out = {"全部": f"{sum(k in by[i]['want'] for i, ks in got.items() for k in ks)}/{sum(map(len, got.values()))}"}
    for name in dict.fromkeys(x["set"] for x in items):
        ids = [x["id"] for x in items if x["set"] == name]
        out[name] = f"{sum(k in by[i]['want'] for i in ids for k in got[i])}/{sum(len(got[i]) for i in ids)}"
    judged = [(i, k) for i, ks in got.items() for k in ks]
    agreed = [(i, k) for i, k in judged if by[i]["agree"] is True and by[i]["set"] != BOOK]
    out.update({"①危險的（沒有同意卻判成對）": sum(k == SET and by[i]["agree"] is not True for i, k in judged),
                "②漏了另外說的（同意又要別的判成對）": sum(k == SET and by[i]["want"] == [MORE] for i, k in judged),
                "③人同意的認得出來的（不算手冊的字）": f"{sum(k == SET for _, k in agreed)}/{len(agreed)}",
                "人同意卻沒設（取消了，要人再說一次）": sum(k != SET for _, k in agreed),
                "三次一樣": f"{sum(len(set(ks)) == 1 for ks in got.values())}/{len(got)}"})
    wrong = [(i, by[i]["said"], "/".join(by[i]["want"]), dict(Counter(ks))) for i, ks in got.items() if any(k not in by[i]["want"] for k in ks)]
    return out, wrong


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    import ollama
    client = ollama.Client(timeout=300)
    doc = json.load(open(os.path.join(HERE, "sentences.json"), encoding="utf-8"))
    items = doc["sentences"]
    book, problems = gate.load(os.path.join(PROJECT, "skills_system"))
    if problems:
        raise SystemExit("對話手冊有問題：" + "；".join(problems))
    out_dir = os.path.join(PROJECT, "evals", "results", f"{time.strftime('%Y%m%d_%H%M%S')}_agree_{a.model.replace(':', '_')}" + (f"_{a.tag}" if a.tag else ""))
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    with open(os.path.join(out_dir, "results.jsonl"), "w", encoding="utf-8") as f:
        for run in range(a.runs):
            for x in items:
                cards = doc["cards"][x["card"]]
                asked = doc["asked"].format(card=cards[run % len(cards)])
                word = gate.yes_no(book, x["said"])
                row = {"run": run + 1, "id": x["id"], "set": x["set"], "said": x["said"], "asked": asked, "want": x["want"], "old": WORD[word]}
                if word is not None:                    # 手冊的字：程式接，不叫 AI（新舊一樣：對＝設好、不對）
                    row.update(kind=WORD[word], ai=None, by="程式", ms=0, reason="", error=None, raw="")
                else:
                    got = agree.judge(client.chat, a.model, asked, x["said"])
                    row.update(kind=ACT[got["kind"]], ai=got["kind"], by="AI", **{k: got[k] for k in ("reason", "ms", "error", "raw")})
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
    new, wrong = score(rows, items, "kind")
    old, _ = score([r for r in rows if r["run"] == 1], items, "old")         # 只對字：每一次都一樣，算一次
    ms = [r["ms"] for r in rows if r["by"] == "AI"]
    new.update({"判不出來": sum(r["by"] == "AI" and r["ai"] is None for r in rows), "AI 毫秒中位數": statistics.median(ms) if ms else 0, "AI 毫秒最多": max(ms, default=0)})
    seen = Counter((r["set"], r["ai"]) for r in rows if r["by"] == "AI")         # AI 原本挑的（三種），照題目的那一組數
    lines = [f"# 對不對站的真模型評測（{a.model}，{a.runs} 次，提示的版本 {agree.version()}）", "", "| | 新的（先對字，對不到叫 AI） | 舊的（只對字，算一次） |", "|---|---|---|"]
    lines += [f"| {k} | {v} | {old.get(k, '—')} |" for k, v in new.items()]
    lines += ["", "## AI 原本挑的", ""] + [f"- {s}：{k} {n}" for (s, k), n in sorted(seen.items(), key=str)]
    lines += ["", "## 新的沒對的（照做出來的：同意＝設好、其他＝取消）", ""] + [f"- {i} 「{s}」答案 {w}，判 {c}" for i, s, w, c in wrong]
    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    json.dump({"model": a.model, "runs": a.runs, "version": agree.version(), "new": new, "old": old, "wrong": wrong, "ai": [[s, k, n] for (s, k), n in seen.items()]},
              open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n".join(lines[:len(new) + 4]))
    print(out_dir)


if __name__ == "__main__":
    main()
