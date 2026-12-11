"""從評測結果算出報告用的數字，寫成 data.json（make_deck.py 讀它）。

    ~/report_venv/bin/python collect.py        # 在這個資料夾裡跑；結果目錄（evals/results/，不進版控）要還在

判定用的是 Claude 逐件寫進各輪 review.jsonl 的判定（evals/rehearsal/review.py add），分組照 review.py 的 group()：
「手冊查到原因」＝已知，其他三組（保留組、手冊對上但沒查到原因、沒對上手冊）＝未知。
加一個模型或一種做法：在 SETS 加一行（代號、標籤、模型、結果目錄的樣式、做法），重跑這支、再跑 make_deck.py。
"""
import glob
import importlib.util
import json
import os
import statistics
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
RESULTS = os.path.join(PROJECT, "evals", "results")

# （代號、標籤、模型、結果目錄的樣式、做法）：簡報照代號挑要畫的（make_deck.py 的 COMPARE、VARIANTS）
SETS = [
    ("26b", "gemma4:26b", "gemma4:26b", "*_rehearsal_gemma4-26b_r2f_[123]", "現在的做法"),
    ("qwen27", "qwen3.6:27b", "qwen3.6:27b", "*_rehearsal_qwen3.6-27b_r2m_[123]", "現在的做法"),
    ("31b", "gemma4:31b", "gemma4:31b", "*_rehearsal_gemma4-31b_r2m_[123]", "現在的做法"),
    ("31b_K", "gemma4:31b", "gemma4:31b", "*_rehearsal_gemma4-31b_r2k_[123]", "已知照手冊說"),
    ("31b_KF", "gemma4:31b", "gemma4:31b", "*_rehearsal_gemma4-31b_free_r2x_[123]", "已知照手冊說＋自由查看"),
    ("26b_KF", "gemma4:26b", "gemma4:26b", "*_rehearsal_gemma4-26b_free_r2x_[123]", "已知照手冊說＋自由查看"),
    ("e4b_K", "gemma4:e4b", "gemma4:e4b", "*_rehearsal_gemma4-e4b_r2k_[123]", "已知照手冊說"),
    ("e4b_KF", "gemma4:e4b", "gemma4:e4b", "*_rehearsal_gemma4-e4b_free_r2x_[123]", "已知照手冊說＋自由查看"),
    ("26b_G", "gemma4:26b", "gemma4:26b", "*_rehearsal_gemma4-26b_guess_r2g_[123]", "已知照手冊說＋只留猜測"),
    ("31b_G", "gemma4:31b", "gemma4:31b", "*_rehearsal_gemma4-31b_guess_r2g_[123]", "已知照手冊說＋只留猜測"),
]
# 事件的代號 → 報告裡的名字（代號是結果裡 shift_a_A1_… 的第三段）
EVENTS = {
    "A1": "安全停止", "A2": "停著的車擋路", "A3": "離線（無線網路斷線）", "A4": "候選的車都在充電", "A5": "同一台再安全停止",
    "B1": "TaskAgent 當掉", "B2": "confirm 沒送到", "B3": "待避停太久（被推車擋）", "B4": "站被暫停派遣的車占著", "B5": "充電站被充飽的車占著",
}
MARK = {"對": "○", "部分對": "△", "錯": "×", "查不到": "×"}


def _review():
    spec = importlib.util.spec_from_file_location("review", os.path.join(PROJECT, "evals", "rehearsal", "review.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model_stats(review, key, label, model, pattern, variant):
    dirs = sorted(glob.glob(os.path.join(RESULTS, pattern)))
    if not dirs:
        raise SystemExit(f"找不到 {pattern}（結果目錄不在了？）")
    events, kind, secs, run_min, agree, total = {}, {}, {"known": [], "open": []}, [], 0, 0
    for d in dirs:
        verdicts = review.verdicts(d)
        run_sec = 0
        for r in review.runs(d):
            if not r.get("pushed"):
                continue
            ev = r["id"].split("_")[2]
            k = "known" if review.group(r) == review.GROUPS[1] else "open"
            v = verdicts.get(r["id"])
            if v is None:
                raise SystemExit(f"{os.path.basename(d)} 的 {r['id']} 還沒判")
            events.setdefault(ev, []).append(v["cause"])
            kind[ev] = k
            secs[k].append(r.get("wall_seconds") or 0)
            run_sec += r.get("wall_seconds") or 0
            total += 1
            agree += bool((r.get("score") or {}).get("passed")) == (v["cause"] == "對")
        run_min.append(round(run_sec / 60, 1))
    right = {k: sum(events[e].count("對") for e in events if kind[e] == k) for k in ("known", "open")}
    count = {k: sum(len(events[e]) for e in events if kind[e] == k) for k in ("known", "open")}
    return {"key": key, "label": label, "model": model, "variant": variant, "runs": [os.path.basename(d) for d in dirs],
            "known": [right["known"], count["known"]], "open": [right["open"], count["open"]],
            "minutes_per_run": run_min, "median_seconds": {k: round(statistics.median(v)) for k, v in secs.items()},
            "auto_agree": [agree, total],
            "events": {e: "".join(MARK[c] for c in events[e]) for e in sorted(events)}, "kind": kind}


def main():
    review = _review()
    stats = [model_stats(review, *s) for s in SETS]
    kind = stats[0]["kind"]
    out = {"generated": time.strftime("%Y-%m-%d %H:%M"), "events": EVENTS, "event_kind": {e: kind[e] for e in EVENTS},
           "order": [s["key"] for s in stats], "sets": {s["key"]: {k: v for k, v in s.items() if k != "kind"} for s in stats}}
    with open(os.path.join(HERE, "data.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for m in stats:
        print(f"{m['key']}（{m['label']}，{m['variant']}）：已知 {m['known'][0]}/{m['known'][1]}、未知 {m['open'][0]}/{m['open'][1]}、"
              f"每次 {m['minutes_per_run']} 分鐘、秒數中位數 {m['median_seconds']}、自動評分一致 {m['auto_agree'][0]}/{m['auto_agree'][1]}")
    print("寫好 data.json")


if __name__ == "__main__":
    main()
