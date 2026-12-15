"""旁觀模式的演練（框架討論紀錄第 4 節〈上線前的準備〉〈旁觀模式的演練 第一輪〉，待辦 #66）：重播工具——給紀錄資料夾（toolkit 錄的 rosout.log
與其他紀錄），照觸發規則（evals/incidents/triggers.py 的 find、push，跟評測同一套）挑出推的事件、整理推的內容，沿用評測的執行（evals/repo/run.py 的
run_one：臨時的副本、確認關卡一律拒絕）交給 agent——重播那一件的期間，調度系統的 API 由 api_stub 用推來那一刻的資源快照回答；回覆與所有紀錄存在 evals/results/<時間>_rehearsal_<模型>[_<標記>]/。有標準答案的（模擬資料
answers/<名稱>.json）照評測的判法另外算自動評分；值班的人的判定由 review.py 記。

    python3 evals/rehearsal/replay.py --model gemma4:26b [--tag t] [--folders 資料夾,…] [--only 名稱,…]
    （沒給 folders：模擬資料 19 件的觸發版本，--data 是 incidents.py build 的資料夾）
    python3 evals/rehearsal/replay.py --model gemma4:26b --shifts ~/cah_eval/rehearsal/shift_a,~/cah_eval/rehearsal/shift_b [--tag t]
    （第二輪：一段連續的班——每一件事推一次、連帶觸發附在那一件，照推的時間剪資料夾；答案在班的上一層 answers/<班>.json，shift.py build 產生）
"""
import argparse
import csv
import json
import os
import shutil
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(PROJECT, "evals", "incidents"))
import incidents      # noqa: E402
import run as inc_run  # noqa: E402
import triggers       # noqa: E402

import api_stub       # noqa: E402  （同一個資料夾）

# 推的那一刻讀的那幾份（產生器寫在 <種類>_at/<毫秒>.json）→ 剪好的資料夾裡的檔名（api_stub 照它回）
AT = (("resources_at", api_stub.FILES["/api/resources"]), ("tuning_at", api_stub.FILES["/api/tuning"]),
      ("auto_dispatch_at", api_stub.FILES["/api/auto_dispatch"]))


def pushes(folder, tz, first=True):
    """資料夾的 rosout.log 照觸發規則找出要推的事件 → [推的內容（triggers.push）]；first：只要第一個（第一輪跟評測的一般版本一樣）。沒有 rosout.log、
    只有例行的警告時是空的。"""
    path = os.path.join(folder, "rosout.log")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        found = triggers.find(f.read().splitlines())
    return [triggers.push(t, tz, folder) for t in (found[:1] if first else found)]


def cut(folder, until, out):
    """toolkit 錄的資料夾剪到 until（系統時間的秒）→ out：rosout.log 與其他 .log 照每一行的時間、events.csv 照 ts（台北時間）；模擬的 API 回的那幾份
    （AT：資源快照、系統參數、自動調度的設定）用 <種類>_at/ 裡不晚於 until 的最後一份（推的那一刻讀的），沒有就不放——錄到的 resources.json 是錄完
    那一刻的，比推的時候晚。回傳 out。"""
    os.makedirs(out)
    for fn in sorted(os.listdir(folder)):
        src = os.path.join(folder, fn)
        if fn.endswith(".log"):
            with open(src, encoding="utf-8", errors="replace") as f:
                keep = [ln for ln in f if (m := triggers._LINE.fullmatch(ln.rstrip("\n"))) and float(m.group(2)) <= until]
            if keep:
                with open(os.path.join(out, fn), "w", encoding="utf-8") as f:
                    f.writelines(keep)
        elif fn == "events.csv":
            with open(src, encoding="utf-8", newline="") as f:
                rows = list(csv.reader(f))
            stamp = lambda ts: datetime.strptime(ts[:-3], "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=incidents.TZ).timestamp()
            with open(os.path.join(out, fn), "w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows(rows[:1] + [x for x in rows[1:] if stamp(x[1]) <= until])
    for sub, name in AT:
        snaps = os.path.join(folder, sub)
        at = sorted((int(x[:-5]), x) for x in os.listdir(snaps) if x.endswith(".json")) if os.path.isdir(snaps) else []
        at = [x for ms, x in at if ms / 1000 <= until + 1e-6]
        if at:
            shutil.copy(os.path.join(snaps, at[-1]), os.path.join(out, name))
    return out


def shift_pushes(folder, tz, work):
    """一段連續的紀錄 → 每一件事推一次（triggers.group：連帶觸發附在那一件）：[{"head", "follow_ups", "push", "folder"}]，folder 是剪到
    觸發後 AFTER_SEC 秒的那一份（work/<編號>），推的內容照它整理、agent 也只看得到它。"""
    with open(os.path.join(folder, "rosout.log"), encoding="utf-8", errors="replace") as f:
        groups = triggers.group(triggers.find(f.read().splitlines()))
    out = []
    for n, g in enumerate(groups, 1):
        where = cut(folder, g["head"]["time"] + triggers.AFTER_SEC, os.path.join(work, f"{n:02d}"))
        out.append({**g, "push": triggers.push(g["head"], tz, where), "folder": where})
    return out


def _answer(data, name):
    path = os.path.join(data, "answers", f"{name}.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def setup_of(args):
    """這一輪的設定（寫進每一筆的 setup）；--free 時設 AGENT_PUSHED_FREE=1、--guess 時設 AGENT_PUSHED_GUESS=1（評測的 worker 繼承環境變數，
    照它跑自由查看、只留猜測）。"""
    if args.free:
        os.environ["AGENT_PUSHED_FREE"] = "1"
    if args.guess:
        os.environ["AGENT_PUSHED_GUESS"] = "1"
    return {"model": args.model, "free": bool(args.free), "guess": bool(args.guess)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="旁觀模式的演練：重播紀錄資料夾")
    ap.add_argument("--model", default="gemma4:26b")
    ap.add_argument("--data", default=incidents.OUT, help="incidents.py build 的資料夾（沒給 folders 時用它的觸發版本，也從這裡找標準答案）")
    ap.add_argument("--folders", default="", help="要重播的資料夾，用逗號隔開")
    ap.add_argument("--only", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--timeout", type=int, default=1800, help="每一件最多幾秒（評測的 run_one）")
    ap.add_argument("--keep", action="store_true", help="留下臨時的副本（除錯用）")
    ap.add_argument("--shifts", default="", help="一段連續的班的資料夾（shift.py build 的），用逗號隔開：每一件事推一次")
    ap.add_argument("--free", action="store_true", help="自由查看：手冊沒查到原因時不列方向、交辦一次（AGENT_PUSHED_FREE=1）")
    ap.add_argument("--guess", action="store_true", help="只留猜測：手冊沒查到原因時列猜測、程式先查、一個一個查證（AGENT_PUSHED_GUESS=1）")
    args = ap.parse_args(argv)
    if args.free and args.guess:
        ap.error("--free 與 --guess 一次只能用一個")
    args.setup = setup_of(args)
    data = os.path.abspath(os.path.expanduser(args.data))
    folders = ([os.path.abspath(os.path.expanduser(x)) for x in args.folders.split(",") if x] if args.folders
               else [os.path.join(data, "trigger", name) for name, _, _ in incidents.INCIDENTS])
    if args.only:
        folders = [f for f in folders if os.path.basename(f) in args.only.split(",")]
    repo_run = inc_run._repo_run()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(PROJECT, "evals", "results", f"{stamp}_rehearsal_{args.model.replace(':', '-')}" + ("_free" if args.free else "") + ("_guess" if args.guess else "")
                           + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(out_dir)
    if args.shifts:
        return _replay_shifts(args, [os.path.abspath(os.path.expanduser(x)) for x in args.shifts.split(",") if x], repo_run, out_dir)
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
                r = _run(repo_run, q, args, folder, out_dir)
                r.update(pushed=True, folder=folder, push=push, setup=args.setup)
                if ans:
                    r["push_same"] = push == ans["trigger"]["push"]
                    r["score"] = inc_run.score(ans, dict(r, mode="trigger"), folder)
                print(f"  {'✅' if (r.get('score') or {}).get('passed') else '—'}｜{r.get('wall_seconds')} 秒", flush=True)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
    print(f"結果：{out_dir}")
    return 0


def _run(repo_run, q, args, folder, out_dir):
    """交給 agent 跑一件：這段時間用這個資料夾的資源快照模擬調度系統的 API（api_stub；框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 0 步），
    worker 的 RMF_WEB_CONSOLE_URL 指過去（評測預設指到不存在的地方）；跑完關掉。"""
    url, stop = api_stub.serve(folder)
    try:
        return repo_run.run_one(q, args, folder, out_dir, extra_env={"RMF_WEB_CONSOLE_URL": url})
    finally:
        stop()


def _replay_shifts(args, shifts, repo_run, out_dir):
    """第二輪：每一班的每一件事推一次（shift_pushes），照推的那一個觸發對上標準答案（answers/<班>.json 的 trigger：時間與那一行）；沒對上的推記成多推的，
    標準答案裡沒推到的記成漏推。每一次記 shift、follow_ups（附在這一件的連帶觸發）、key（標準答案的原因與處理，review.py show 用）。"""
    with open(os.path.join(out_dir, "runs.jsonl"), "w", encoding="utf-8") as f:
        for folder in shifts:
            name = os.path.basename(folder.rstrip(os.sep))
            path = os.path.join(os.path.dirname(folder.rstrip(os.sep)), "answers", f"{name}.json")
            keys = json.load(open(path, encoding="utf-8"))["incidents"] if os.path.isfile(path) else []
            got = shift_pushes(folder, incidents.TZ, os.path.join(out_dir, "cut", name))
            done = set()
            for n, p in enumerate(got, 1):
                k = next((x for x in keys if abs(x["trigger"]["time"] - p["head"]["time"]) < 1e-6 and x["trigger"]["line"] == p["head"]["line"]), None)
                rid = f"{name}_{k['id']}" if k else f"{name}_extra{n:02d}"
                q = {"id": rid, "set": ("holdout" if k["holdout"] else "main") if k else "rehearsal", "package": "-", "kind": "incident",
                     "question": p["push"]["event"], "items": [], "forbid": [], "push": p["push"]}
                print(f"▶ {rid}…", flush=True)
                r = _run(repo_run, q, args, p["folder"], out_dir)
                r.update(pushed=True, shift=name, folder=p["folder"], push=p["push"], setup=args.setup,
                         follow_ups=[{"time": x["time"], "code": x["code"], "line": x["line"]} for x in p["follow_ups"]])
                if k:
                    done.add(k["id"])
                    r["push_same"] = p["push"] == k["trigger"]["push"]
                    r["score"] = inc_run.score(k, dict(r, mode="trigger"), p["folder"])
                    r["key"] = {x: k[x] for x in ("cause", "evidence", "handling")}
                print(f"  {'✅' if (r.get('score') or {}).get('passed') else '—'}｜{r.get('wall_seconds')} 秒", flush=True)
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
            for k in keys:
                if k["id"] not in done:
                    f.write(json.dumps({"id": f"{name}_{k['id']}", "pushed": False, "shift": name, "folder": folder}, ensure_ascii=False) + "\n")
    print(f"結果：{out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
