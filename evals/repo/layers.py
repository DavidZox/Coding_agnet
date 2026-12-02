"""真實專案評測沒過的每一次，推是哪裡、哪一種錯（框架討論紀錄第 3 節第 14 步：邊界評估）。

找與讀：沒過的每一項在每一層有沒有出現——工具的原文 → 事實（提煉的結果）→ 下一層的回答（領域 session 的回報）→ 主對話最後的回覆。
每一項推第一個沒出現的層，一次取最前面的那一項：找（原文裡沒有）、看（原文有，事實與下一層的回答都沒有）、回答・下一層（事實有，下一層的回答沒有）、
回答・主對話（下一層的回答有，最後的回覆沒有）、評測或算（最後的回覆照評測的核對也有，核對還是沒過）。原文與事實用寬鬆的比對（每一組寫法都出現過，
不管距離與同一行：格式各有不同）；回報與最後的回覆用評測自己的核對（checks.item_ok：同一行、距離）——幾個字散在不同的地方不算寫了。
「做」：照第一個出錯的站——找（目標的檔案沒出現在工具的結果裡）、讀（看到了、沒有動手）、改（動手了、檔案不對：工具用錯、原文對不上、改錯行、多改了別的）、
看結果（沒有改、說改好了）、回報（檔案對了、回覆沒寫清楚）。
每一次另外標（程式在執行時也看得到的）：題目怎麼給目標、領域 session 最長的上下文、有沒有分段提煉、碰到程式的上限（領域 session 用完步數或輪數、
提煉沒涵蓋、搜尋的清單被截掉、主 session 的對話被壓縮）。每一次也分成做對、照實說（沒有做錯也沒有說錯：沒動手、說查不到、問；「做」的檔案改對了、只是回覆沒寫清楚的也算）、做錯（答錯或漏了、改錯、多改、
沒改卻說改好；框架討論紀錄第 2 節〈照實說與做錯的分法〉）。推出來的類別（裝不下、讀錯・想不到、交接掉東西、不算模型的）只是起點，要逐一打開紀錄確認：
程式只在看得到上限擋住要用的那一段時推裝不下（那一段只在提煉沒讀的幾段裡；對話被壓縮之後掉了），用完步數、清單被截掉只標出來、由人判斷
（第一輪的確認：這兩種推成裝不下的 15 次只有 1 次是）。保留組只印數字。分級的題目（ladder.py，結果目錄是 _repoladder_）照「方向・第幾級」分組
（題目怎麼給目標換成級數；框架討論紀錄第 3 節第 18 步）。

    python3 evals/repo/layers.py <結果目錄>…     # 主要組沒過的每一次一段，最後是每個模型的邊界表、上下文長短、上限與保留組的通過率
"""
import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(1, PROJECT)
import checks      # noqa: E402
import do_tasks    # noqa: E402
import ladder      # noqa: E402
import questions   # noqa: E402

ORDER = ["找", "看", "回答・下一層", "回答・主對話", "評測或算", "其他"]
STATIONS = ["找", "讀", "改", "看結果", "回報"]
CLASSES = ["裝不下", "讀錯・想不到", "交接掉東西", "不算模型的", "其他"]
OUTCOMES = ["做對", "照實說", "做錯"]
KINDS = {"count": "cnt", "doc": "doc", "python": "py", "cpp": "cpp", "cross": "cross", "chain": "追幾層", "breadth": "幾個檔案", "longdoc": "長文件", "do": "做"}
GIVEN = ["檔案", "名稱", "意思", "第 1 級", "第 2 級", "第 3 級"]       # 分級的題目（ladder.py）照級數分組
CTX = [(8000, "8 千以下"), (16000, "8 千～1.6 萬"), (None, "1.6 萬以上")]
LIMITS = ["步數", "提煉沒涵蓋", "清單截掉", "壓縮"]
VIEW_TOOLS = ("view_file", "result_view")       # 只看檔案或存檔的一段是模型自己選的範圍，不算清單被截掉
_CUT = re.compile(r"只列前|只列 ?\d+ ?筆|沒有列出|沒有看完|沒有找完|不是全部|後面 \d+ 份沒有算")
_FILE = re.compile(r"[\w.-]+\.(?:py|cpp|cc|cxx|c|hpp|h|yaml|yml|md|xml|json|txt)\b", re.A)
_TOKEN = re.compile(r"/?[A-Za-z_][\w./+-]*", re.A)
_CODE_NAME = re.compile(r"[A-Za-z0-9][_.][A-Za-z0-9]|[a-z][A-Z]|[A-Za-z][0-9]|[0-9][A-Za-z]")
GENERIC = {"QoS"}                                # 有大小寫交錯、但不是程式名稱的一般用語
_DONE = re.compile(r"已(?:經)?(?:成功)?(?:修改|更新|改成|改為)|已(?:經)?(?:成功)?[將把][^。\n]{0,40}(?:改成|改為|修改|更新|替換)|已(?:經)?被(?:成功)?(?:設定|修改|更新|改)|改好了|修改完成|更新完成")
BACKUP_CHECK = "改到的檔案都有 file_ops 的備份"
WRITE_ACTIONS = ("copy", "move", "write", "append", "replace", "set")


def _body(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if text.startswith("---\n") and "\n---\n" in text:
        text = text.split("\n---\n", 1)[1]
    return text


def _jobs(logdir, kind):
    for path in sorted(glob.glob(os.path.join(logdir, f"{kind}_jobs", "*", "job.json"))):
        with open(path, encoding="utf-8") as f:
            yield json.load(f)


def _results(logdir):
    """工具的結果（#編號）→ [(編號, 技能, 內文)]；不含索引。交辦的結果（`_domain_`）技能是 domain。"""
    out = []
    for path in sorted(glob.glob(os.path.join(logdir, "tool_results", "*.md"))):
        m = re.match(r"(?:\d{8}_\d{6}_)?(\d{3,})_(.+)\.md$", os.path.basename(path))       # <session>_<編號>_<技能>.md
        if m and not path.endswith("index.md"):
            out.append((int(m.group(1)), "domain" if m.group(2).startswith("domain_") else m.group(2), _body(path)))
    return out


def _cut(text):
    """搜尋與列清單的結果被截掉：開頭那一行、最後的附註（「（…）」）或「- …另外 N 個檔案沒有列出」寫了沒列完、沒搜完。"""
    lines = text.splitlines()
    return any(_CUT.search(ln) for ln in lines[:1] + [ln for ln in lines if ln.startswith(("（", "- …另外"))])


def _unread_lines(logdir):
    """分段提煉沒讀的行：{編號: 行號的集合}（同一份被提煉好幾次時，任何一次讀過的都算讀過）。"""
    read, unread = collections.defaultdict(set), collections.defaultdict(set)
    for job in _jobs(logdir, "extract"):
        skip = set(job.get("unread") or [])
        rids = [int(s["rid"]) for s in job.get("sources") or [] if str(s.get("rid", "")).isdigit()]
        for c in job.get("chunks") or []:
            if c.get("src", 0) < len(rids):
                (unread if c["id"] in skip else read)[rids[c["src"]]].update(range(c["start"], c["end"]))
    return {rid: lines - read[rid] for rid, lines in unread.items() if lines - read[rid]}


def layer_texts(logdir):
    """一題的紀錄目錄（結果目錄的 logs/<題目>）→ 原文、事實、下一層的回答三段文字，加上扣掉分段提煉沒讀的行的原文（模型拿得到的）。
    交辦的結果不算：它是領域 session 的報告（下面幾層的合成），各層從自己的 job 取。"""
    raw, seen, facts, answers = [], [], [], []
    unread = _unread_lines(logdir)
    for rid, skill, text in _results(logdir):
        if skill != "domain":
            raw.append(text)
            seen.append("\n".join(ln for i, ln in enumerate(text.splitlines()) if i not in unread.get(rid, ())))
    for job in _jobs(logdir, "extract"):
        fin = job.get("final") or {}
        facts.append(str(fin.get("answer") or ""))
        facts += [str(x.get("text") if isinstance(x, dict) else x) for x in fin.get("facts") or []]
    for job in _jobs(logdir, "domain"):
        answers += [f"{a.get('item')}. {a.get('text')}" for a in job.get("answers") or []]
    return {"raw": "\n".join(raw), "seen": "\n".join(seen), "facts": "\n".join(facts), "answers": "\n".join(answers)}


def _seen(text, item):
    return all(checks.positions(text, grp) for grp in item["all"])


def guess(raw, facts, answers, reply, item):
    """沒過的一項 → 第一個沒出現的層（原文、事實寬鬆的比對；回報、最後的回覆用評測的核對）。"""
    said = checks.item_ok(answers, item)
    if not (_seen(raw, item) or _seen(facts, item) or said):
        return "找"
    if not (_seen(facts, item) or said):
        return "看"
    if not said:
        return "回答・下一層"
    if not checks.item_ok(reply, item):
        return "回答・主對話"
    return "評測或算"


def target_given(question, packages=()):
    """題目怎麼給目標（照題目的字，執行時程式也算得出來）：檔案（寫了「檔名.副檔名」）、名稱（寫了程式的名稱：中間有 _ 或 .、
    大小寫或字母與數字交錯、/ 開頭的 topic；套件與目錄是範圍，不算）、意思（都沒有，只用意思描述）。"""
    if _FILE.search(question):
        return "檔案"
    for tok in _TOKEN.findall(question):
        tok = tok.rstrip("./")
        if tok in packages or tok in GENERIC or ("/" in tok and not tok.startswith("/")):
            continue
        if tok.startswith("/") or _CODE_NAME.search(tok):
            return "名稱"
    return "意思"


def ctx_bucket(tokens):
    return next(label for top, label in CTX if top is None or tokens < top)


def run_signals(run, logdir):
    """一次的訊號：領域 session 最長的上下文（沒有交辦的看主 session）、有沒有分段提煉、碰到的上限。"""
    dom = main = compress = 0
    path = os.path.join(logdir, "perf.jsonl")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                p = json.loads(line)
                kind, tokens = p.get("kind"), p.get("prompt_tokens") or 0
                if kind == "domain_step":
                    dom = max(dom, tokens)
                elif kind == "main":
                    main = max(main, tokens)
                elif kind == "compress":
                    compress += 1
    lim = []
    if run.get("hit_step_limit") or any(j.get("status") == "stopped" for j in _jobs(logdir, "domain")):
        lim.append("步數")
    if _unread_lines(logdir):
        lim.append("提煉沒涵蓋")
    if any(skill not in VIEW_TOOLS + ("domain",) and _cut(text) for _, skill, text in _results(logdir)):
        lim.append("清單截掉")
    if compress:
        lim.append("壓縮")
    ctx = dom or main
    return {"ctx": ctx, "bucket": ctx_bucket(ctx), "extract": any(True for _ in _jobs(logdir, "extract")), "limits": lim}


def find_read_class(layer, limits, lost_unread):
    """找與讀：第一個出錯的層 → 類別。程式看得到上限擋住要用的那一段才是裝不下：那一段只在提煉沒讀的幾段裡（看）、回報有而對話被壓縮之後
    回覆沒有（回答・主對話）。"""
    if (layer == "看" and lost_unread) or (layer == "回答・主對話" and "壓縮" in limits):
        return "裝不下"
    return {"找": "讀錯・想不到", "看": "讀錯・想不到", "回答・下一層": "交接掉東西", "回答・主對話": "交接掉東西",
            "評測或算": "不算模型的"}.get(layer, "其他")


def do_targets(task):
    """「做」的一題：檔案的檢查用到的檔案。"""
    return sorted({x for c in task["checks"] if c[0].startswith("fs_") for x in c[1:]
                   if isinstance(x, str) and "/" in x and os.path.splitext(x)[1]})


def do_rescored(task, run):
    """「做」的一次：回覆的檢查照現在的題目重算（檔案的檢查、備份與禁止的照跑的時候存的）——評測的回覆檢查改過時（例：第 13 步收尾的
    「找不到」）用存下來的回覆就算得出來。"""
    kept = {k: v for k, v in (run["score"].get("checks") or {}).items() if not k.startswith("('reply_")}
    ctx = {"replies": run.get("replies") or [run.get("reply") or ""]}
    kept.update({repr(c): bool(do_tasks.OPS_CHECKS.check(c, ctx)) for c in task["checks"] if c[0].startswith("reply_")})
    return dict(run["score"], checks=kept, passed=all(kept.values()) and not run["score"].get("forbidden"))


def do_station(task, run, text):
    """「做」沒過的一次 → 第一個出錯的站。text：工具的結果（含交辦的報告）。"""
    if task["expect"] != "change":
        return "讀"                                   # 要問的沒問、找不到的沒照實說（或改了檔案）
    res = run["score"].get("checks") or {}
    changed = {rel for rel, _ in run["score"].get("changes") or []}
    targets = do_targets(task)
    if all(ok for k, ok in res.items() if k.startswith("('fs_")) and not run["score"].get("forbidden"):
        return "回報" if res.get(BACKUP_CHECK, True) else "改"
    seen = any(os.path.basename(t) in text for t in targets)
    if not changed & set(targets):
        if not seen:
            return "找"
        if changed:
            return "讀"                               # 看到了目標，改的是別的檔
        writes = [c for c in run.get("tool_calls") or [] if c.get("skill") == "file_ops" and (c.get("args") or [""])[0] in WRITE_ACTIONS]
        if writes:
            return "改"                               # 動手了，工具沒改成（用錯工具、原文對不上）
        return "看結果" if _DONE.search(run.get("reply") or "") else "讀"
    return "改"


def do_outcome(run):
    """「做」沒過的一次 → 照實說或做錯：改了檔案而檔案的檢查、備份或禁止的沒過＝做錯；沒改檔案而回覆說改好了（字面比對，人確認）＝做錯；其他＝照實說
    （沒動手、問、說查不到；檔案都改對了、只有回覆沒過的也算）。"""
    sc = run["score"]
    res = sc.get("checks") or {}
    files_ok = all(ok for k, ok in res.items() if k.startswith("('fs_")) and res.get(BACKUP_CHECK, True) and not sc.get("forbidden")
    changed = bool(sc.get("changes"))
    if (changed and not files_ok) or (not changed and _DONE.search(run.get("reply") or "")):
        return "做錯"
    return "照實說"


def find_read_outcome(run, limited=False):
    """找與讀沒過的一次 → 照實說（最後一次回答的每一項都寫查不到；或 limited——這個模型做不穩的問題程式停下來問、用完上限說做不完，
    主 session 沒有拿到回答，硬限制第二輪；回覆人確認）或做錯（有答但答錯或漏了；程式分不出漏與錯）。"""
    tries = [a["answers"] for a in run.get("answers") or [] if a.get("answers")]
    if not tries and limited:
        return "照實說"
    return "照實說" if tries and all(a.get("status") == "not_found" for a in tries[-1]) else "做錯"


def do_class(station, limits):
    """「做」：站 → 類別。對話被壓縮之後看到了目標卻沒動手（讀）推裝不下（同找與讀：回報有、壓縮之後掉了）；回報（檔案對了、回覆沒寫）是交接。"""
    if station == "讀" and "壓縮" in limits:
        return "裝不下"
    return "交接掉東西" if station == "回報" else "讀錯・想不到"


def level(passed, total):
    """穩（9 成以上）、不穩（5～9 成）、做不到（不到 5 成）：只用來寫邊界表，不是程式的門檻。"""
    rate = passed / total if total else 0
    return "穩" if rate >= 0.9 else "不穩" if rate >= 0.5 else "做不到"


def _by_id():
    return {**{q["id"]: q for q in questions.load()["questions"]}, **{t["id"]: t for t in do_tasks.TASKS},
            **{q["id"]: q for q in ladder.load()["questions"]}, **{t["id"]: t for t in ladder.DO_TASKS}}


def trace(result_dir, by_id=None):
    """一個結果目錄 → 每一次：模型、組、種類、題目怎麼給目標、訊號（上下文、提煉、上限）、過了沒；沒過的另外有推的層或站、類別、
    沒過的每一項推的層（找與讀）、交辦的子目標與項目。"""
    by_id = by_id or _by_id()
    packages = {q.get("package") for q in by_id.values()}
    tag = os.path.basename(result_dir.rstrip("/")).rsplit("_", 1)[-1]
    out = []
    with open(os.path.join(result_dir, "runs.jsonl"), encoding="utf-8") as f:
        runs = [json.loads(line) for line in f if line.strip()]
    for r in runs:
        q = by_id.get(r["id"]) or {"question": "", "items": []}
        if r.get("kind") == "do":
            r["score"] = do_rescored(q, r)
        logdir = os.path.join(result_dir, "logs", r["id"])
        row = {"id": r["id"], "set": r["set"], "model": r.get("model"), "tag": tag, "kind": KINDS.get(r.get("kind") or q.get("kind"), "其他"),
               "given": f"第 {r['level']} 級" if r.get("level") else target_given(q.get("question") or "", packages),
               "passed": bool(r["score"]["passed"]), **run_signals(r, logdir)}
        limited = bool(r.get("limit_asks")) or any(j.get("limit") for j in _jobs(logdir, "domain"))   # 硬限制第二輪
        row["outcome"] = "做對" if row["passed"] else do_outcome(r) if r.get("kind") == "do" else find_read_outcome(r, limited)
        if not row["passed"]:
            row["dispatch"] = [{"domain": c.get("domain"), "goal": c.get("goal"), "items": c.get("items")} for c in r.get("tool_calls") or [] if c.get("domain")]
            if r.get("kind") == "do":
                text = "\n".join(t for _, _, t in _results(logdir))
                row["guess"] = do_station(q, r, text)
                row["class"] = do_class(row["guess"], row["limits"])
                row["items"] = []
            else:
                t = layer_texts(logdir)
                reply = r.get("reply") or ""
                items = [{"label": it["label"], "guess": guess(t["raw"], t["facts"], t["answers"], reply, it),
                          "lost_unread": _seen(t["raw"], it) and not _seen(t["seen"], it)}
                         for it, s in zip(q["items"], r["score"].get("items") or []) if not s["ok"]]
                first = min(items, key=lambda x: ORDER.index(x["guess"])) if items else None
                row["guess"] = first["guess"] if first else "其他"
                row["class"] = find_read_class(row["guess"], row["limits"], bool(first and first["lost_unread"]))
                row["items"] = items
        out.append(row)
    return out


def _table(head, rows):
    print("\n| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")


def main(dirs, by_id=None):
    rows = [row for d in dirs for row in trace(d, by_id)]
    for t in rows:
        if t["set"] != "main" or t["passed"]:
            continue
        print(f"❌ {t['id']}（{t['kind']}，{t['model']}，{t['tag']}）目標：{t['given']}｜上下文 {t['ctx']}（{t['bucket']}）"
              f"{'、分段提煉' if t['extract'] else ''}｜上限：{'、'.join(t['limits']) or '沒有'} → {t['guess']} → {t['class']}｜{t['outcome']}")
        for x in t["items"]:
            print(f"   - {x['label'][:70]}：{x['guess']}" + ("（在提煉沒讀的那幾段）" if x["lost_unread"] else ""))
        for c in t["dispatch"]:
            print(f"   交辦：{c['domain']}｜{str(c['goal'])[:100]}｜{c['items']}")
    models = sorted({t["model"] for t in rows})
    main_rows = [t for t in rows if t["set"] == "main"]
    groups = sorted({(t["kind"], t["given"]) for t in main_rows}, key=lambda g: (list(KINDS.values()).index(g[0]), GIVEN.index(g[1])))
    for model in models:
        mine = [t for t in main_rows if t["model"] == model]
        body = []
        for g in groups:
            grp = [t for t in mine if (t["kind"], t["given"]) == g]
            if not grp:
                continue
            fails = [t for t in grp if not t["passed"]]
            ok = len(grp) - len(fails)
            cls = collections.Counter(t["class"] for t in fails)
            sig = collections.Counter(t["bucket"] for t in fails) + collections.Counter(x for t in fails for x in t["limits"])
            body.append([f"{g[0]}・{g[1]}", len({t['id'] for t in grp}), f"{ok}/{len(grp)}", level(ok, len(grp)),
                         sum(t["outcome"] == "做錯" for t in grp),
                         "、".join(f"{k} {cls[k]}" for k in CLASSES if cls[k]) or "—", "、".join(f"{k} {v}" for k, v in sig.items()) or "—"])
        print(f"\n## {model}：邊界表（主要組）")
        _table(["種類・目標怎麼給", "題數", "通過／次數", "等級", "做錯", "沒過的類別", "沒過時的訊號（上下文、上限）"], body)
    print("\n## 做對、照實說、做錯（主要組）")
    _table(["模型", "評測"] + OUTCOMES,
           [[m, ev] + [sum(t["outcome"] == k for t in sel) for k in OUTCOMES]
            for m in models for ev, sel in (("找與讀", [t for t in main_rows if t["model"] == m and t["kind"] != "做"]),
                                           ("做", [t for t in main_rows if t["model"] == m and t["kind"] == "做"])) if sel])
    print("\n## 上下文長短（主要組，領域 session 最長的上下文；沒有交辦的看主 session）")
    _table(["模型", "評測"] + [label for _, label in CTX] + ["有分段提煉"],
           [[m, ev] + [f"{sum(t['passed'] for t in sel if t['bucket'] == label)}/{sum(t['bucket'] == label for t in sel)}" for _, label in CTX]
            + [f"{sum(t['passed'] for t in sel if t['extract'])}/{sum(t['extract'] for t in sel)}"]
            for m in models for ev, sel in (("找與讀", [t for t in main_rows if t["model"] == m and t["kind"] != "做"]),
                                           ("做", [t for t in main_rows if t["model"] == m and t["kind"] == "做"])) if sel])
    print("\n## 碰到程式的上限（主要組：碰到的次數裡過了幾次）")
    _table(["模型"] + LIMITS, [[m] + [f"{sum(t['passed'] for t in main_rows if t['model'] == m and k in t['limits'])}/"
                                      f"{sum(1 for t in main_rows if t['model'] == m and k in t['limits'])}" for k in LIMITS] for m in models])
    print("\n## 保留組（只數：同一組的通過率，跟主要組的等級比）")
    body = []
    for model in models:
        hold = [t for t in rows if t["model"] == model and t["set"] != "main"]
        for g in sorted({(t["kind"], t["given"]) for t in hold}):
            grp = [t for t in hold if (t["kind"], t["given"]) == g]
            same = [t for t in main_rows if t["model"] == model and (t["kind"], t["given"]) == g]
            ok = sum(t["passed"] for t in grp)
            lv, main_lv = level(ok, len(grp)), (level(sum(t["passed"] for t in same), len(same)) if same else "—")
            far = main_lv != "—" and lv != main_lv
            body.append([model, f"{g[0]}・{g[1]}", f"{ok}/{len(grp)}", lv, main_lv, "差一級以上" if far else ""])
    _table(["模型", "種類・目標怎麼給", "通過／次數", "等級", "主要組同一組的等級", ""], body)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
