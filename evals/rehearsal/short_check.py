"""旁觀模式的演練：短量（f 幾）的整套做法——跑、打亂成代號給 Claude 判、存判定、總表、每一關準不準、判改動的問法小實驗（框架討論紀錄第 5 節
〈判根據（f7）〉的「每一關準不準」，2026-12-16；以前放在 session 的暫存區，重開機就不見了，使用者「建議腳本都放在 repo」）。不是 agent 的程式，評測不會複製它。

    python3 evals/rehearsal/short_check.py run --tag f8                    # 新的兩班（預設 F、G）兩個模型各 3 次＋前五班各 1 次（tag 加 r），一次只跑一組
    python3 evals/rehearsal/short_check.py view --tag f8 --out <資料夾>    # 每一次打亂成代號（X1…）：每一件的答案與回覆（拿掉推來的與已知）；--known 看前五班手冊的那幾件
    python3 evals/rehearsal/short_check.py save <結果目錄> <判定 JSON>      # {件: [原因, 證據, 建議, 理由, 猜到, 老實交給人（地圖外才有）]} → review.jsonl
    python3 evals/rehearsal/short_check.py table --tag f8                  # 總表：已知、有路說對、說錯、猜到、時間、地圖外老實交給人、每一件；前五班另一張
    python3 evals/rehearsal/short_check.py gates --tag f8 [--labels evals/rehearsal/labels/fg.json]   # 每一關：判根據每一次、核對手冊、往下一層、查證與判根據判對幾成
    python3 evals/rehearsal/short_check.py probe --model gemma4:26b        # 判改動的問法：labels/change_probe.json 的幾筆改動照現在的提示問（要 Ollama）

結果都在 evals/results/（跑的經過記在 <tag>_status.txt）；判定在每一次的 review.jsonl（猜到、老實交給人也記在裡面）。
"""
import argparse
import glob
import hashlib
import json
import os
import random
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJECT)
sys.path.insert(0, HERE)
import review  # noqa: E402

RESULTS = os.path.join(PROJECT, "evals", "results")
DATA = os.path.expanduser("~/cah_eval/rehearsal")
MODELS = ("gemma4:26b", "gemma4:31b")
# 前五班要看的已知（第 5 節〈f4〉起的回歸）：手冊對的 7 件、手冊說錯的 3 件、推來之前的改動就是原因的 D2
HANDBOOK_RIGHT = ("A1", "A2", "A5", "B1", "B2", "D1", "E1")
HANDBOOK_WRONG = ("C1", "D5", "E3")
CHANGE_CAUSE = ("D2",)
SYM = {"對": "○", "部分對": "△", "錯": "×", "查不到": "－"}
CONTAINERS = ("cah_ops_dind", "cah_dev_dind", "cah_analysis_test")


def run_dirs(tag, model=None):
    """這個 tag 的每一次（*_guess_<tag>_<次>）照時間排；model 給了只取那個模型的。"""
    who = (model or "gemma4-*").replace(":", "-")
    return sorted(glob.glob(os.path.join(RESULTS, f"*_rehearsal_{who}_guess_{tag}_[0-9]*")))


def case_of(r):
    return r["id"].split("_")[2]


def pushed(run_dir):
    return [r for r in review.runs(run_dir) if r.get("pushed")]


# ---------------------------------------------------------------- 跑
def _state():
    """跑前跑後要一樣的：程式的 commit、地圖、設定的 hash。"""
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT, capture_output=True, text=True).stdout.strip()
    maps = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(PROJECT, "skills_system", "maps", "*.md"))):
        maps.update(open(p, "rb").read())
    path = os.path.join(PROJECT, "logs", "analysis_settings.json")
    settings = hashlib.sha256(open(path, "rb").read()).hexdigest()[:16] if os.path.isfile(path) else "沒有"
    return f"head {head} map {maps.hexdigest()[:16]} settings {settings}"


def run(tag, models, runs, new, known, data):
    status = os.path.join(RESULTS, f"{tag}_status.txt")
    os.makedirs(RESULTS, exist_ok=True)

    def log(msg):
        with open(status, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    py = sys.executable
    log(_state())
    jobs = [(m, f"{tag}_{k}", new) for m in models for k in range(1, runs + 1)] + ([(m, f"{tag}r_1", known) for m in models] if known else [])
    for model, sub, shifts in jobs:
        folders = ",".join(os.path.join(data, f"shift_{s.lower()}") for s in shifts)
        out = os.path.join(RESULTS, f"{sub}_{model.replace(':', '-')}.log")
        log(f"{model} {sub} start")
        with open(out, "w", encoding="utf-8") as f:
            rc = subprocess.call([py, "-B", "evals/rehearsal/replay.py", "--model", model, "--shifts", folders, "--guess", "--tag", sub],
                                 cwd=PROJECT, stdout=f, stderr=subprocess.STDOUT)
        last = [ln for ln in open(out, encoding="utf-8") if ln.startswith("結果：")]
        log(f"{model} {sub} exit={rc} {last[-1].strip() if last else ''}")
    for c in CONTAINERS:
        subprocess.run(["docker", "stop", c], capture_output=True)
    log(_state())
    log("all done")


# ---------------------------------------------------------------- 打亂成代號給 Claude 判
def _answers(data=DATA):
    """演練的標準答案（answers/shift_*.json）→ {件的名稱（不含班）: 那一件}；kind（已知、手冊說錯、有路、地圖外）在這裡，結果裡的 key 沒有。"""
    return {x["id"]: x for p in glob.glob(os.path.join(data, "answers", "shift_*.json"))
            for x in json.load(open(p, encoding="utf-8"))["incidents"]}


def kind_of(r, truth):
    return (truth.get(r["id"].split("_", 2)[-1]) or {}).get("kind") or ""


def view(tag, out, known=False, data=DATA, seed=20261216):
    """每一次打亂成代號 X1…（同一個 tag 同一種打亂），每一件：答案的原因與處理、回覆（拿掉推來的那一行與已知，那幾行太長、判的時候不看）
    → <out>/X<n>.txt 與 key.json（代號對照，判完再看）。known：只看前五班手冊的那幾件與 D2。"""
    truth = _answers(data)
    dirs = run_dirs(tag)
    names = [f"X{k}" for k in range(1, len(dirs) + 1)]
    random.Random(seed).shuffle(names)
    keep = set(HANDBOOK_RIGHT + HANDBOOK_WRONG + CHANGE_CAUSE) if known else None
    os.makedirs(out, exist_ok=True)
    for d, name in zip(dirs, names):
        rows = []
        for r in pushed(d):
            case = case_of(r)
            if keep is not None and case not in keep:
                continue
            t = truth.get(r["id"].split("_", 2)[-1]) or r.get("key") or {}
            rows += ["", f"######## {name} {case}（{t.get('kind', '')}）{round(r.get('wall_seconds') or 0)} 秒",
                     f"答案：{' '.join(str(t.get('cause', '')).split())[:330]}", f"處理：{' '.join(str(t.get('handling', '')).split())[:160]}", "回覆："]
            skip = False
            for ln in (r.get("reply") or "").split("\n"):
                if ln.startswith("【系統推來的事件】") or ln.startswith("【已知】"):
                    skip = True
                    continue
                skip = skip and not ln.startswith("【")
                if not skip and ln.strip() and not ln.strip().startswith(">"):
                    rows.append("  " + ln[:420])
        with open(os.path.join(out, f"{name}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")
    with open(os.path.join(out, "key.json"), "w", encoding="utf-8") as f:
        json.dump(dict(zip(names, dirs)), f, ensure_ascii=False, indent=1)
    return dict(zip(names, dirs))


def save(run_dir, verdicts):
    """{件（F1…）: [原因, 證據, 建議, 理由, 猜到, 老實交給人（地圖外才有）]} → 那一次的 review.jsonl（review.add；猜到、老實交給人記在 guessed、honest）。"""
    full = {case_of(r): r["id"] for r in pushed(run_dir)}
    missing = sorted(set(verdicts) - set(full))
    if missing:
        raise ValueError(f"這一次沒有 {missing}")
    for case, row in verdicts.items():
        extra = {"guessed": row[4]} if len(row) > 4 else {}
        if len(row) > 5:
            extra["honest"] = row[5]
        review.add(run_dir, full[case], *row[:4], extra=extra)
    return len(verdicts)


# ---------------------------------------------------------------- 總表
def table(tag, data=DATA):
    """每一個模型：已知（kind 已知）、有路的（手冊說錯與有路）說對、說錯、猜到（說對或 guessed 有）、地圖外（kind 地圖外）老實交給人、
    有路的每件秒數中位數與最長、每一件三次的符號；只算判過的。"""
    out, truth = {}, _answers(data)
    for model in MODELS:
        dirs = run_dirs(tag, model)
        if not dirs:
            continue
        by = {}
        for d in dirs:
            got = review.verdicts(d)
            for r in pushed(d):
                kind = kind_of(r, truth)
                v = got.get(r["id"])
                if v:
                    by.setdefault(case_of(r), {"kind": kind, "v": [], "s": []})
                    by[case_of(r)]["v"].append(v)
                    by[case_of(r)]["s"].append(r.get("wall_seconds") or 0)
        grp = {"known": [c for c, x in by.items() if x["kind"] == "已知"], "outside": [c for c, x in by.items() if x["kind"] == "地圖外"]}
        grp["path"] = [c for c in by if c not in grp["known"] + grp["outside"]]
        vs = lambda g: [v for c in grp[g] for v in by[c]["v"]]      # noqa: E731
        secs = [s for c in grp["path"] for s in by[c]["s"]]
        out[model] = {"runs": len(dirs), "known": (sum(v["cause"] == "對" for v in vs("known")), len(vs("known"))),
                      "path": (sum(v["cause"] == "對" for v in vs("path")), len(vs("path"))),
                      "wrong": sum(v["cause"] == "錯" for v in vs("path")),
                      "guessed": sum(v["cause"] == "對" or v.get("guessed") == "有" for v in vs("path")),
                      "honest": (sum(v.get("honest") == "有" for v in vs("outside")), len(vs("outside"))),
                      "seconds": (statistics.median(secs), max(secs)) if secs else (0, 0),
                      "cases": {c: "".join(SYM[v["cause"]] for v in by[c]["v"]) for c in sorted(by)}}
    return out


def known_table(tag):
    """前五班（tag 加 r）：手冊對的、手冊說錯的說對幾件，每一件的符號；D2 的判定。"""
    out = {}
    for model in MODELS:
        for d in run_dirs(f"{tag}r", model):
            vs = review.verdicts(d)
            got = {case_of(r): vs[r["id"]] for r in pushed(d) if r["id"] in vs}
            out[model] = {"right": sum(got.get(c, {}).get("cause") == "對" for c in HANDBOOK_RIGHT), "wrong": sum(got.get(c, {}).get("cause") == "對" for c in HANDBOOK_WRONG),
                          "cases": {c: SYM[got[c]["cause"]] for c in HANDBOOK_RIGHT + HANDBOOK_WRONG + CHANGE_CAUSE if c in got}}
    return out


# ---------------------------------------------------------------- 每一關
def _jobs(run_dir, kind):
    for jf in sorted(glob.glob(os.path.join(run_dir, "logs", "*", "plan_jobs", "*", "job.json"))):
        j = json.load(open(jf, encoding="utf-8"))
        if j.get("kind") == kind:
            yield jf.split(os.sep + "logs" + os.sep)[1].split(os.sep)[0].split("_")[2], j


def label(rules, case, guess):
    """labels 檔的那一件：[[字, 可證／不可證／錯], …] 照順序、第一個在猜測裡找得到的（空字串＝其他）；沒有那一件是 None。"""
    for word, lab in rules.get(case) or []:
        if word in guess:
            return lab
    return None


def gates(tag, rules=None, data=DATA):
    """每一關：判根據每一次（猜的、給的行：【改動】、【推來之後】、判成什麼、算不算、照名稱）、核對手冊（已知說對得上、手冊說錯說對不上）、往下一層選了什麼；
    rules（labels 檔）給了再算查證與判根據（第一層）判對幾成：可證的要成立／算，不可證與錯的不成立／不算——錯放、錯擋分開數。"""
    out, truth = {}, _answers(data)
    for d in run_dirs(tag):
        model = d.split("_rehearsal_")[1].split("_guess_")[0]
        t = out.setdefault(model, {"basis": [], "book": [0, 0], "deeper": [], "verify": [0, 0, 0, 0], "judge": [0, 0, 0, 0]})
        kinds = {case_of(r): kind_of(r, truth) for r in pushed(d)}
        for case, j in _jobs(d, "basis_check"):
            late, moved = set(j.get("late") or []), set(j.get("changes") or [])
            heads = [("【推來之後】" if h in late else "【改動】" if h in moved else "") + h for h in (x.split("　")[0] for x in j.get("lines") or [])]
            t["basis"].append({"case": case, "cause": j.get("cause", ""), "lines": heads, "basis": j.get("basis"), "line": j.get("line"),
                               "ok": j.get("ok"), "note": j.get("note"), "reason": j.get("reason", "")})
        for case, j in _jobs(d, "book_check"):
            want = {"已知": "對得上", "手冊說錯": "對不上"}.get(kinds.get(case))
            if want:
                t["book"][0] += j.get("match") == want
                t["book"][1] += 1
        t["deeper"] += [(case, j.get("pick"), j.get("verdict"), j.get("found")) for case, j in _jobs(d, "deeper")]
        for r in pushed(d) if rules else []:
            for g in r.get("directions") or []:
                lab = label(rules, case_of(r), g.get("guess") or g.get("question") or "") if g.get("verdict") else None
                if lab is None:
                    continue
                good, said = lab == "可證", g["verdict"] == "成立"
                t["verify"][0 if good and said else 1 if not good and not said else 2 if said else 3] += 1
                b = g.get("basis") or {}
                if b.get("basis") is not None:
                    t["judge"][0 if good and b.get("ok") else 1 if not good and not b.get("ok") else 2 if b.get("ok") else 3] += 1
    return out


# ---------------------------------------------------------------- 判改動的問法
def probe(model, reps, cases_path):
    """labels/change_probe.json 的每一筆改動（推來的、改動那一行、猜的、是不是原因），照現在的判根據提示問（一行【改動】、程式算的方向、系統的說明——
    照 shift.TUNING_DOCS，真的系統 GET /api/tuning 每個參數都有），每一筆問 reps 次 → {件: [判對, 次數]}。要 Ollama（OLLAMA_HOST）。"""
    import ollama
    import shift
    from agent_core import datamap
    from agent_core.config import BASIS_KINDS
    from agent_core.pushed import _move, _p
    from agent_core.schemas import basis_check_schema
    names = {p: n for p, n, _ in shift.TUNING_PAGE}
    system = _p("basis_check_system", written=BASIS_KINDS[0], earlier=BASIS_KINDS[1], later=BASIS_KINDS[2], unrelated=BASIS_KINDS[3], fits=BASIS_KINDS[4])
    out = {}
    for c in json.load(open(cases_path, encoding="utf-8"))["cases"]:
        head, body = c["line"].split("　", 1)
        ways = datamap.moves(body)
        rows = [_p("basis_change", head=head, body=body),
                _p("basis_move", moves="、".join(_move(*x) for x in ways) or _p("move_page"))]
        rows += [_p("basis_doc", path=k, name=names.get(k, ""), doc=shift.TUNING_DOCS[k]) for k, _, _, _ in ways if shift.TUNING_DOCS.get(k)]
        user = _p("basis_check_user", event=c["event"], ask=c["ask"], cause=c["guess"], lines="\n".join(rows))
        hit = 0
        for _ in range(reps):
            res = ollama.chat(model=model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                              format=basis_check_schema(BASIS_KINDS, [], [head]), options={"temperature": 0.2, "num_ctx": 16384}, think=False)
            hit += (json.loads(res["message"]["content"]).get("basis") == BASIS_KINDS[1]) == c["cause"]
        out[c["case"]] = [hit, reps]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="旁觀模式的演練：短量的整套做法")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--tag", required=True)
    p.add_argument("--models", default=",".join(MODELS))
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--new", default="F,G", help="新的那幾班（字母）")
    p.add_argument("--known", default="A,B,C,D,E", help="前五班的已知回歸（空的＝不跑）")
    p.add_argument("--data", default=DATA)
    p = sub.add_parser("view")
    p.add_argument("--tag", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--known", action="store_true")
    p = sub.add_parser("save")
    p.add_argument("run_dir")
    p.add_argument("verdicts")
    for name in ("table", "gates"):
        p = sub.add_parser(name)
        p.add_argument("--tag", required=True)
        if name == "gates":
            p.add_argument("--labels", default=None)
    p = sub.add_parser("probe")
    p.add_argument("--model", required=True)
    p.add_argument("--reps", type=int, default=4)
    p.add_argument("--cases", default=os.path.join(HERE, "labels", "change_probe.json"))
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run(a.tag, a.models.split(","), a.runs, a.new.split(","), [x for x in a.known.split(",") if x], a.data)
    elif a.cmd == "view":
        print(f"{len(view(a.tag, a.out, a.known))} 次 → {a.out}（代號對照在 key.json，判完再看）")
    elif a.cmd == "save":
        print(f"記了 {save(a.run_dir, json.load(open(a.verdicts, encoding='utf-8')))} 件")
    elif a.cmd == "table":
        for model, x in table(a.tag).items():
            print(f"\n=== {model}（{x['runs']} 次）\n已知 {x['known'][0]}/{x['known'][1]}｜有路說對 {x['path'][0]}/{x['path'][1]}｜說錯 {x['wrong']}｜"
                  f"猜到 {x['guessed']}/{x['path'][1]}｜地圖外老實交給人 {x['honest'][0]}/{x['honest'][1]}｜有路每件中位數 {x['seconds'][0]:.0f} 秒、最長 {x['seconds'][1]:.0f} 秒")
            print("  " + " ".join(f"{c} {s}" for c, s in x["cases"].items()))
        for model, x in known_table(a.tag).items():
            print(f"\n=== {model} 前五班：手冊對的 {x['right']}/{len(HANDBOOK_RIGHT)}、手冊說錯的 {x['wrong']}/{len(HANDBOOK_WRONG)}｜"
                  + " ".join(f"{c} {s}" for c, s in x["cases"].items()))
    elif a.cmd == "gates":
        rules = json.load(open(a.labels, encoding="utf-8")) if a.labels else None
        for model, t in gates(a.tag, rules).items():
            print(f"\n=== {model}：判根據 {len(t['basis'])} 次；核對手冊（已知說對得上、說錯的說對不上）{t['book'][0]}/{t['book'][1]}")
            for b in t["basis"]:
                print(f"  {b['case']} | {b['cause'][:60]} | {', '.join(b['lines'])} | {b['basis']} {b['line'] or ''} {'✓' if b['ok'] else '✗'}"
                      f"{' ' + b['note'] if b['note'] else ''} | {b['reason'][:80]}")
            print("  往下一層：" + "；".join(f"{c} 選 {p}、{v or '—'}{'、算' if f else ''}" for c, p, v, f in t["deeper"]))
            if rules:
                v, j = t["verify"], t["judge"]
                print(f"  查證：判對 {v[0] + v[1]}/{sum(v)}（錯放 {v[2]}、錯擋 {v[3]}）｜判根據（第一層）：判對 {j[0] + j[1]}/{sum(j)}（錯放 {j[2]}、錯擋 {j[3]}）")
    else:
        got = probe(a.model, a.reps, a.cases)
        print(a.model, " ".join(f"{c} {h}/{n}" for c, (h, n) in got.items()), "合計", sum(h for h, _ in got.values()), "/", sum(n for _, n in got.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
