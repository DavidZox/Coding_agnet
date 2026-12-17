"""流程卡（docs/調度系統資訊統整規劃書.md 第 4 步的流程卡，第 2 步之二先寫）：一個流程每一步等哪一筆紀錄——一個系統一份 .md
（skills_system/<FLOWS_DIRNAME>/<系統>.md，開頭是 OKF 的 frontmatter），一個流程一節（`## 名稱`）：幾行「- 標籤：內容」（LABELS）與一張步驟表（HEAD）。
系統專用的（代碼、欄位、跟著哪一種東西走）只寫在卡與資料地圖；這裡是通用的骨架：讀卡（寫錯的地方指出哪一節）、照卡把一串紀錄走一遍（walk）。
紀錄怎麼串照資料地圖事件的「關係」（欄位 → 節，datamap.py）：卡的「對象」「重複」寫地圖的節名，帶著連到那一節的欄位的紀錄才認得出來。
走法：
- 帶著對象的值的紀錄算它的；帶著「重複」那一節的值、這個值又是這個對象的（有一筆紀錄同時帶著兩個）也算；只帶別的（例：只寫車）不算。
- 步驟照表的順序，「重複」那幾步每一個值走一輪：後面的步驟到了往前走；到過的步驟又出現＝退回那一步、記一次（例：授權逾時之後重新配車）；
  沒到過的前面的步驟晚到（不同程式幾乎同時記的）只補時間，不退回。
- 出事不寫在卡上：不是步驟、紀錄自己的等級是 WARN 或 ERROR 的，一筆一筆記下；太久也照系統自己記的（做太久、逾時的紀錄）。
- 結束：走到表的最後一步，或出現「結束」寫的那幾種。
什麼情況怎麼處理寫在手冊（playbook.py），不在這裡。
"""
import os
import re

from . import datamap
from .config import FLOWS_DIRNAME

LABELS = ("是什麼", "對象", "重複", "名字", "結束", "依據")
NEEDED = ("是什麼", "對象")
HEAD = ["步驟", "等哪一筆", "重複"]
MARK = "✓"
TROUBLE = ("WARN", "ERROR")                                    # 紀錄自己的等級是這幾種＝出事
_CODE = re.compile(r"[A-Z][A-Z0-9_]+$")
_NAME = re.compile(r"([A-Z][A-Z0-9_]+) 的 ([A-Za-z_]\w*)$")
_END = re.compile(r"([A-Z][A-Z0-9_]+) (\S+)$")


def _check(flow, rows):
    """一節的標籤與步驟表（rows：表的每一列的格子）→ [寫錯的地方]；把 object、repeat、label、ends、steps 填進 flow。"""
    bad = [f"少了 {x}" for x in NEEDED if x not in flow["lines"]]
    steps = []
    if not rows or rows[0] != HEAD:
        bad.append(f"要有一張步驟表，欄位是 {'｜'.join(HEAD)}")
        rows = []
    for k, r in enumerate([r for r in rows[1:] if not all(set(c) <= set("-: ") for c in r)], 1):
        codes = [c.strip() for c in r[1].split("、")] if len(r) == len(HEAD) else []
        if len(r) != len(HEAD) or not r[0] or not codes or not all(_CODE.match(c) for c in codes) or r[2] not in ("", MARK):
            bad.append(f"第 {k} 步「{r[0]}」看不懂（步驟寫說法；等哪一筆寫事件的代碼，好幾種用「、」隔開；重複空著或打 {MARK}）")
            continue
        steps.append({"say": r[0], "codes": codes, "repeat": r[2] == MARK})
    seen = {}
    for st in steps:
        bad += [f"{c} 寫在「{seen[c]}」和「{st['say']}」兩步（一種紀錄只能是一步）" for c in st["codes"] if c in seen]
        seen.update({c: seen.get(c, st["say"]) for c in st["codes"]})
    marks = [k for k, st in enumerate(steps) if st["repeat"]]
    if rows and len(steps) < 2:
        bad.append("至少要有兩步")
    if marks and marks != list(range(marks[0], marks[-1] + 1)):
        bad.append(f"打 {MARK} 的步驟要連在一起")
    if steps and steps[-1]["repeat"]:
        bad.append(f"最後一步不能打 {MARK}（走到最後一步＝整個走完）")
    if bool(marks) != ("重複" in flow["lines"]):
        bad.append(f"有打 {MARK} 的步驟要寫「- 重複：」，寫了就要有打 {MARK} 的步驟")
    label = flow["lines"].get("名字")
    m = _NAME.match(label) if label else None
    if label and not m:
        bad.append(f"名字「{label}」看不懂（寫 代碼 的 欄位）")
    ends = {}
    for part in [p.strip() for p in flow["lines"].get("結束", "").split("、") if p.strip()]:
        e = _END.match(part)
        if not e or e.group(1) in seen:
            bad.append(f"結束「{part}」看不懂或是一步（寫 代碼 說法，好幾種用「、」隔開；不寫步驟的代碼）")
            continue
        ends[e.group(1)] = e.group(2)
    flow.update(object=flow["lines"].get("對象"), repeat=flow["lines"].get("重複"), label=m.groups() if m else None, ends=ends, steps=steps)
    return bad


def parse(text, path=""):
    """流程卡的原文 → ([{name, path, lines: {標籤: 內容}, object, repeat, label: (代碼, 欄位) 或 None, ends: {代碼: 說法},
    steps: [{say, codes, repeat}]}], [寫錯的地方])；寫錯的那一節不收。"""
    body = text.split("\n---\n", 1)[1] if text.startswith("---\n") and "\n---\n" in text else text
    found, cur = [], None
    for ln in body.split("\n"):
        if ln.startswith("## "):
            cur = ({"name": ln[3:].strip(), "path": path, "lines": {}}, [], [])
            found.append(cur)
        elif ln.startswith("# "):
            cur = None                                           # 給人看的那幾節（寫法）
        elif cur and ln.startswith("- "):
            label, sep, rest = ln[2:].partition("：")
            if sep and label in LABELS and rest.strip():
                cur[0]["lines"][label] = rest.strip()
            else:
                cur[2].append(f"「{ln}」看不懂（寫 - 標籤：內容，標籤是 {'、'.join(LABELS)}）")
        elif cur and ln.startswith("|"):
            cur[1].append([c.strip() for c in ln.strip().strip("|").split("|")])
    flows, problems = [], []
    for flow, rows, bad in found:
        bad += _check(flow, rows)
        problems += [f"{path}〈{flow['name']}〉：{b}" for b in bad]
        if not bad:
            flows.append(flow)
    return flows, problems


def load(base):
    """skills_system/<FLOWS_DIRNAME>/ 每一份流程卡的每一節 → ([流程], [寫錯的地方（附檔名）])；卡的「對象」「重複」要有事件的欄位照資料地圖的
    關係連到它，不然程式串不起來。"""
    root = os.path.join(base, FLOWS_DIRNAME)
    maps, _ = datamap.load(base)
    targets = {to for _, ns in maps for n in ns if (n["source"] or {}).get("events") for _, to in n["relations"]}
    flows, problems = [], []
    for fn in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if fn.endswith(".md"):
            with open(os.path.join(root, fn), encoding="utf-8") as f:
                got, bad = parse(f.read(), fn)
            problems += bad
            for fl in got:
                problems += [f"{fn}〈{fl['name']}〉：{say}「{fl[k]}」沒有事件的欄位連到它（資料地圖事件的關係寫 欄位 → {fl[k]}）"
                             for say, k in (("對象", "object"), ("重複", "repeat")) if fl[k] and fl[k] not in targets]
            flows += got
    return flows, problems


def _state(key):
    return {"key": key, "at": -1, "reached": set(), "steps": {}, "again": 0, "values": {}}


def _reach(state, k, ts):
    """第 k 步的紀錄到了 → 現在是不是在這一步：後面的步驟往前走；到過的又出現退回那一步、記一次；沒到過的前面的步驟（晚到）只補時間。"""
    state["steps"].setdefault(k, []).append(ts)
    if k in state["reached"] and k <= state["at"]:
        state["reached"] = {i for i in state["reached"] if i <= k}
        state["at"], state["again"] = k, state["again"] + 1
        return True
    state["reached"].add(k)
    if k > state["at"]:
        state["at"] = k
        return True
    return False


def walk(flow, rows, key, maps):
    """照流程卡（parse 的一節）把一串紀錄（[{ts, code, fields, level}]，照時間排好）走一遍，跟著 key（對象的值；maps：datamap.load 的地圖）→
    {flow, key, name（卡寫的名字，沒有是 key）, at（現在在哪一步，還沒有是 None）, since（那一步幾點到）, steps: {不重複的步驟: [幾點到]},
     rounds: [{key, at, since, steps: {步驟: [幾點到]}, again（退回幾次）, values: {地圖的節: 值}（這一輪的步驟紀錄連到的別的東西，例：車、站）}],
     trouble: [{ts, code, round, fields}], ended: None 或 {code, say, ts}, records（算這個對象的有幾筆）}。"""
    cache = {}

    def links(code):
        if code not in cache:
            cache[code] = [(f, to) for _, ns in maps for n in ns if (n["source"] or {}).get("events")
                           and code in (n["source"].get("codes") or [code]) for f, to in n["relations"]]
        return cache[code]

    def values(row, node):
        name = flow["label"][1] if flow["label"] and row.get("code") == flow["label"][0] else None   # 名字那一格不是別的東西的值
        fields = row.get("fields") or {}
        return [str(fields[f]) for f, to in links(row.get("code")) if to == node and f != name and fields.get(f) not in (None, "", "-")]

    owned = {v for r in rows if key in values(r, flow["object"]) for v in values(r, flow["repeat"])} if flow["repeat"] else set()
    index = {c: k for k, st in enumerate(flow["steps"]) for c in st["codes"]}
    top, rounds = _state(None), {}
    out = {"flow": flow["name"], "key": key, "name": key, "at": None, "since": None, "trouble": [], "ended": None, "records": 0}
    for r in rows:
        code, fields, ts = r.get("code"), r.get("fields") or {}, r.get("ts")
        rep = next((v for v in values(r, flow["repeat"]) if v in owned), None) if flow["repeat"] else None
        if key not in values(r, flow["object"]) and rep is None:
            continue
        out["records"] += 1
        if flow["label"] and code == flow["label"][0] and fields.get(flow["label"][1]):
            out["name"] = str(fields[flow["label"][1]])
        if code in flow["ends"]:
            out["ended"] = {"code": code, "say": flow["ends"][code], "ts": ts}
            break
        k = index.get(code)
        if k is None:
            if str(r.get("level") or "").upper() in TROUBLE:
                out["trouble"].append({"ts": ts, "code": code, "round": rep, "fields": fields})
            continue
        step = flow["steps"][k]
        if step["repeat"] and rep is None:
            continue                                             # 一輪的步驟沒帶著是哪一輪：不知道算哪一輪
        state = rounds.setdefault(rep, _state(rep)) if step["repeat"] else top
        if _reach(state, k, ts):
            out["at"], out["since"] = step["say"], ts
        if step["repeat"]:
            state["values"].update({to: str(fields[f]) for f, to in links(code)
                                    if to not in (flow["object"], flow["repeat"]) and fields.get(f) not in (None, "", "-")})
        if k == len(flow["steps"]) - 1:
            out["ended"] = {"code": code, "say": step["say"], "ts": ts}
            break
    say = [st["say"] for st in flow["steps"]]
    return {**out, "steps": {say[k]: t for k, t in sorted(top["steps"].items())},
            "rounds": [{"key": s["key"], "at": say[s["at"]], "since": s["steps"][s["at"]][-1], "again": s["again"], "values": s["values"],
                        "steps": {say[k]: t for k, t in sorted(s["steps"].items())}} for s in rounds.values()]}
