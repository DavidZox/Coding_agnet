"""旁觀模式的演練（框架討論紀錄第 4 節〈上線前的準備〉〈旁觀模式的演練 第一輪〉，待辦 #66）：重播工具——給紀錄資料夾（toolkit 錄的 rosout.log
與其他紀錄），照觸發規則（evals/incidents/triggers.py 的 find、push，跟評測同一套）挑出推的事件、整理推的內容，沿用評測的執行（evals/repo/run.py 的
run_one：臨時的副本、確認關卡一律拒絕）交給 agent；回覆與所有紀錄存在 evals/results/<時間>_rehearsal_<模型>[_<標記>]/。有標準答案的（模擬資料
answers/<名稱>.json）照評測的判法另外算自動評分；值班的人的判定由 review.py 記。照情境切換模型（#65）：--settled-model 設手冊查到原因時用的模型。

    python3 evals/rehearsal/replay.py --model gemma4:26b [--settled-model gemma4:e4b] [--tag t] [--folders 資料夾,…] [--only 名稱,…]
    （沒給 folders：模擬資料 19 件的觸發版本，--data 是 incidents.py build 的資料夾）
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(PROJECT, "evals", "incidents"))
import incidents      # noqa: E402
import run as inc_run  # noqa: E402
import triggers       # noqa: E402


def pushes(folder, tz, first=True):
    """資料夾的 rosout.log 照觸發規則找出要推的事件 → [推的內容（triggers.push）]；first：只要第一個（第一輪跟評測的一般版本一樣）。沒有 rosout.log、
    只有例行的警告時是空的。"""
    path = os.path.join(folder, "rosout.log")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        found = triggers.find(f.read().splitlines())
    return [triggers.push(t, tz, folder) for t in (found[:1] if first else found)]


def _answer(data, name):
    path = os.path.join(data, "answers", f"{name}.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description="旁觀模式的演練：重播紀錄資料夾")
    ap.add_argument("--model", default="gemma4:26b")
    ap.add_argument("--settled-model", default="", help="手冊查到原因時用的模型（照情境切換，#65；空＝照舊用 --model）")
    ap.add_argument("--data", default=incidents.OUT, help="incidents.py build 的資料夾（沒給 folders 時用它的觸發版本，也從這裡找標準答案）")
    ap.add_argument("--folders", default="", help="要重播的資料夾，用逗號隔開")
    ap.add_argument("--only", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--timeout", type=int, default=1800, help="每一件最多幾秒（評測的 run_one）")
    ap.add_argument("--keep", action="store_true", help="留下臨時的副本（除錯用）")
    args = ap.parse_args(argv)
    data = os.path.abspath(os.path.expanduser(args.data))
    folders = ([os.path.abspath(os.path.expanduser(x)) for x in args.folders.split(",") if x] if args.folders
               else [os.path.join(data, "trigger", name) for name, _, _ in incidents.INCIDENTS])
    if args.only:
        folders = [f for f in folders if os.path.basename(f) in args.only.split(",")]
    os.environ["AGENT_PUSHED_SETTLED_MODEL"] = args.settled_model      # worker 的環境照抄這個行程的（repo/run.py 的 worker_env）
    repo_run = inc_run._repo_run()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_rehearsal_{args.model.replace(':', '-')}"
                           + (f"_s-{args.settled_model.replace(':', '-')}" if args.settled_model else "") + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir)
    with open(os.path.join(out_dir, "runs.jsonl"), "w", encoding="utf-8") as f:
        for folder in folders:
            name = os.path.basename(folder.rstrip(os.sep))
            got = pushes(folder, incidents.TZ)
            ans = _answer(data, name)
            if not got:
                r = {"id": name, "pushed": False, "folder": folder}
            else:
                push = got[0]
                q = {"id": name, "set": ("holdout" if ans["holdout"] else "main") if ans else "rehearsal", "package": "-", "kind": "incident",
                     "question": push["event"], "items": [], "forbid": [], "push": push}
                print(f"▶ {name}…", flush=True)
                r = repo_run.run_one(q, args, folder, out_dir)
                r.update(pushed=True, folder=folder, push=push, setup={"model": args.model, "settled_model": args.settled_model})
                if ans:
                    r["push_same"] = push == ans["trigger"]["push"]
                    r["score"] = inc_run.judge(ans, r.get("reply"), folder, os.path.join(out_dir, "logs", name), r.get("guards", 0))
                print(f"  {'✅' if (r.get('score') or {}).get('passed') else '—'}｜{r.get('wall_seconds')} 秒", flush=True)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
    print(f"結果：{out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
