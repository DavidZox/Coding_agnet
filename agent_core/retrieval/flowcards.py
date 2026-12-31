"""流程卡（docs/調度系統資訊統整規劃書.md 第 4 步的流程卡，第 2 步之二先寫）：一個流程每一步等哪一筆紀錄——一個領域一份 .md
（skills_system/<領域>/<FLOWS_NAME>，開頭是 OKF 的 frontmatter），一個流程一節（`## 名稱`）：幾行「- 標籤：內容」（LABELS）與一張步驟表（HEAD）；
讀法是知識文件通用的那一份（knowledge.py），這裡只寫流程卡自己的標籤與核對。
系統專用的（代碼、欄位、跟著哪一種東西走）只寫在卡與資料地圖；這裡是通用的骨架：讀卡（寫錯的地方指出哪一節）、照卡把一串紀錄走一遍（walk）；
追蹤（tracking.py）照走出來的寫進度，「一輪」「計畫」是給進度用的（一輪叫什麼、一開始寫了要走哪幾輪）；「提醒」寫哪幾步可以設提醒
（追蹤照它列時機給人點，框架討論紀錄第 5 節〈st4r〉）；步驟表的「意思」與「一輪的意思」是進度那一行用的字的解釋，每一個都要寫（進度下面附現在這一步的；
框架討論紀錄〈再確認〉第五十七次：AI 與人都把沒解釋過的「派出」「第 1 站」看成別的意思）。
紀錄怎麼串照資料地圖事件的「關係」（欄位 → 節，datamap.py）：卡的「對象」「重複」寫地圖的節名，帶著連到那一節的欄位的紀錄才認得出來。
走法：
- 帶著對象的值的紀錄算它的；帶著「重複」那一節的值、這個值又是這個對象的（有一筆紀錄同時帶著兩個）也算；只帶別的（例：只寫車）不算。
- 步驟照表的順序，「重複」那幾步每一個值走一輪：後面的步驟到了往前走；到過的步驟又出現＝退回那一步、記一次（例：授權逾時之後重新配車）；
  沒到過的前面的步驟晚到（不同程式幾乎同時記的）只補時間，不退回。
- 同一輪重來：新的一個值第一次出現時，它的「一輪」的值（例：站）跟現在還沒走完、也還沒結束的那一輪一樣，算同一輪又從那一步走（退回、記一次），
  不算新的一輪——不認任何代碼（例：同一站換車重做、自動重試、重送都用新的工作項編號；待辦 #178）。
- 一輪的結束（卡上寫的，例：略過）：那一輪用卡寫的說法結束，之後它的步驟不算；紀錄帶著是哪一輪就是那一輪，沒帶的是現在這一輪。
- 暫停（卡上寫的，例：做太久轉暫停、等人處置）：整個停下來，記下是哪一種（卡寫的說法）與幾點；之後再到任何一步、或一輪照卡結束，算接著走了。
  不是步驟也不是結束（待辦 #189：沒有這一種時，工作包暫停之後進度還寫「做的車是 …」，人與 AI 都以為還有車在做）。
- 出事不寫在卡上：不是步驟、紀錄自己的等級是 WARN 或 ERROR 的，一筆一筆記下；太久也照系統自己記的（做太久、逾時的紀錄）。
- 結束：走到表的最後一步，或出現「結束」寫的那幾種。
什麼情況怎麼處理寫在手冊（playbook.py），不在這裡。
"""
import re

from . import datamap
from ..common import knowledge
from ..common.config import FLOWS_NAME

PAUSE = "暫停"                                                # 卡的標籤，也是進度裡的字（walker 照它寫；意思照卡的「暫停的意思」）
LABELS = ("是什麼", "對象", "重複", "一輪", "一輪的意思", "名字", "計畫", "送的人", "開始", "結束", "一輪的結束", PAUSE, PAUSE + "的意思",
          "整個的說法", "提醒", "依據")
NEEDED = ("是什麼", "對象")
HEAD = ["步驟", "等哪一筆", "重複", "意思"]
MARK = "✓"
TROUBLE = ("WARN", "ERROR")                                    # 紀錄自己的等級是這幾種＝出事
_CODE = re.compile(r"[A-Z][A-Z0-9_]+$")
_NAME = re.compile(r"([A-Z][A-Z0-9_]+) 的 ([A-Za-z_]\w*)$")
_CALLED = re.compile(r"([A-Z][A-Z0-9_]+) 叫「([^「」]+)」$")      # 名字：有那一種紀錄就叫這個名字（{欄位} 換成那一筆的值）
_FILL = re.compile(r"\{([A-Za-z_]\w*)\}")
_END = re.compile(r"([A-Z][A-Z0-9_]+) (\S+)$")
_ROUND_END = re.compile(r"([A-Z][A-Z0-9_]+)(?: ([A-Za-z_]\w*)=(\S+))? (\S+)$")   # 一輪的結束：代碼 [欄位=值] 說法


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
            bad.append(f"第 {k} 步「{r[0]}」看不懂（步驟寫說法；等哪一筆寫事件的代碼，好幾種用「、」隔開；重複空著或打 {MARK}；意思寫一句白話）")
            continue
        if not r[3]:
            bad.append(f"第 {k} 步「{r[0]}」沒有寫意思（到了這一步是什麼情況、還沒有什麼，一句白話）")
        steps.append({"say": r[0], "codes": codes, "repeat": r[2] == MARK, "meaning": r[3]})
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
    labels = []
    for part in [p.strip() for p in flow["lines"].get("名字", "").split("、") if p.strip()]:
        e = _NAME.match(part)
        c = None if e else _CALLED.match(part)
        if not (e or c):
            bad.append(f"名字「{part}」看不懂（寫 代碼 的 欄位，或 代碼 叫「名字」——有那一種紀錄就叫這個名字，{{欄位}} 換成那一筆的值；好幾種用「、」隔開）")
            continue
        labels.append((e.group(1), e.group(2), None) if e else (c.group(1), None, c.group(2)))
    found = {}
    for say in ("計畫", "送的人"):
        text = flow["lines"].get(say)
        found[say] = _NAME.match(text) if text else None
        if text and not found[say]:
            bad.append(f"{say}「{text}」看不懂（寫 代碼 的 欄位）")
    if "一輪" in flow["lines"] and "重複" not in flow["lines"]:
        bad.append("寫了「- 一輪：」就要有「- 重複：」（一輪是重複的那幾步）")
    if ("一輪" in flow["lines"]) != ("一輪的意思" in flow["lines"]):
        bad.append("「- 一輪：」與「- 一輪的意思：」要一起寫（進度裡的「第 k …」是什麼）")
    ends = {}
    for part in [p.strip() for p in flow["lines"].get("結束", "").split("、") if p.strip()]:
        e = _END.match(part)
        if not e or e.group(1) in seen:
            bad.append(f"結束「{part}」看不懂或是一步（寫 代碼 說法，好幾種用「、」隔開；不寫步驟的代碼）")
            continue
        ends[e.group(1)] = e.group(2)
    round_ends = []
    for part in [p.strip() for p in flow["lines"].get("一輪的結束", "").split("、") if p.strip()]:
        e = _ROUND_END.match(part)
        if not e or "=" in e.group(4) or e.group(1) in seen or e.group(1) in ends:
            bad.append(f"一輪的結束「{part}」看不懂、是一步或是整個的結束（寫 代碼 說法，只有某個欄位是某個值才算的寫 代碼 欄位=值 說法，好幾種用「、」隔開）")
            continue
        round_ends.append({"code": e.group(1), "field": e.group(2), "value": e.group(3), "say": e.group(4)})
    if round_ends and "重複" not in flow["lines"]:
        bad.append("寫了「- 一輪的結束：」就要有「- 重複：」（一輪是重複的那幾步）")
    pauses = {}
    for part in [p.strip() for p in flow["lines"].get(PAUSE, "").split("、") if p.strip()]:
        e = _END.match(part)
        if not e or e.group(1) in seen or e.group(1) in ends or any(r["code"] == e.group(1) for r in round_ends):
            bad.append(f"{PAUSE}「{part}」看不懂、是一步或是結束（寫 代碼 說法，好幾種用「、」隔開；不寫步驟、「結束」或「一輪的結束」的代碼）")
            continue
        pauses[e.group(1)] = e.group(2)
    if (PAUSE in flow["lines"]) != (PAUSE + "的意思" in flow["lines"]):
        bad.append(f"「- {PAUSE}：」與「- {PAUSE}的意思：」要一起寫（進度裡的「{PAUSE}」是什麼）")
    says = [st["say"] for st in steps]
    asked = [p.strip() for p in flow["lines"].get("提醒", "").split("、") if p.strip()]
    for part in asked:
        if part not in says:
            bad.append(f"提醒「{part}」不是步驟表的一步（寫步驟的說法，好幾個用「、」隔開）")
        elif part == says[-1]:
            bad.append(f"提醒不寫最後一步「{part}」（走完了追蹤本來就會說）")
    start = flow["lines"].get("開始")
    if start and start not in [st["say"] for st in steps if st["repeat"]]:
        bad.append(f"開始「{start}」不是步驟表打 {MARK} 的一步（寫步驟的說法：那一步到了就算有車在做）")
    whole = [p.strip() for p in flow["lines"].get("整個的說法", "").split("、") if p.strip()]
    flow.update(object=flow["lines"].get("對象"), repeat=flow["lines"].get("重複"), round=flow["lines"].get("一輪"), round_meaning=flow["lines"].get("一輪的意思"),
                label=labels, plan=found["計畫"].groups() if found["計畫"] else None,
                sender=found["送的人"].groups() if found["送的人"] else None,
                start=start, ends=ends, round_ends=round_ends, pauses=pauses, pause_meaning=flow["lines"].get(PAUSE + "的意思"),
                steps=steps, remind=[s for s in says if s in asked], whole=whole)
    return bad


def parse(text, path=""):
    """流程卡的原文 → ([{name, path, lines: {標籤: 內容}, object, repeat, round（一輪叫什麼：地圖的節名，沒寫是 None）, round_meaning（一輪的意思）,
    label（名字）: [(代碼, 欄位, None) 或 (代碼, None, 固定的名字)]（沒寫是 []）, plan、sender（送的人）: (代碼, 欄位) 或 None, start（哪一步到了算開始做；沒寫是 None）, ends: {代碼: 說法}, round_ends（一輪的結束）: [{code, field, value, say}]（沒有條件的 field、value 是 None）,
    pauses（暫停）: {代碼: 說法}（沒寫是 {}）, pause_meaning（暫停的意思；沒寫是 None）,
    steps: [{say, codes, repeat, meaning}], remind（可以設提醒的步驟，照表的順序；沒寫是 []）,
    whole（人說「整個對象」的字；沒寫是 []）}],
    [寫錯的地方])；寫錯的那一節不收。"""
    _, found = knowledge.sections(text, LABELS)                  # 開頭、一件一節、步驟表、標籤寫錯的指出哪一節：通用的讀法
    flows, problems = [], []
    for sec in found:
        flow = {"name": sec["name"], "path": path, "lines": sec["lines"]}
        bad = sec["bad"] + _check(flow, sec["rows"])
        problems += [f"{path}〈{flow['name']}〉：{b}" for b in bad]
        if not bad:
            flows.append(flow)
    return flows, problems


def load(base):
    """每個領域的流程卡（skills_system/<領域>/<FLOWS_NAME>）的每一節 → ([流程], [寫錯的地方（附是哪一份）])；卡的「對象」「重複」「一輪」要有事件的欄位照資料地圖的
    關係連到它，不然程式串不起來。"""
    maps, _ = datamap.load(base)
    targets = {to for _, ns in maps for n in ns if (n["source"] or {}).get("events") for _, to in n["relations"]}
    flows, problems = [], []
    for fn, text in knowledge.files(base, FLOWS_NAME):
        got, bad = parse(text, fn)
        problems += bad
        for fl in got:
            problems += [f"{fn}〈{fl['name']}〉：{say}「{fl[k]}」沒有事件的欄位連到它（資料地圖事件的關係寫 欄位 → {fl[k]}）"
                         for say, k in (("對象", "object"), ("重複", "repeat"), ("一輪", "round")) if fl[k] and fl[k] not in targets]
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


def fields_to(maps, node):
    """事件的哪幾個欄位照地圖的關係連到 node（地圖的節名）：要找帶著某個對象的第一筆時，每一個欄位都要找。"""
    return sorted({f for _, ns in maps for n in ns if (n["source"] or {}).get("events") for f, to in n["relations"] if to == node})


def related(flow, maps):
    """一張卡、地圖 → (links, values)：links(代碼) → 那一種紀錄的 [(欄位, 節)]（照地圖事件的關係）；values(紀錄, 節) → 那一筆連到那一節的值
    （名字那一格不算：送出那一筆的名字欄連到別的節，寫的卻是名字）。walk 與追蹤（只留帶著對象或重複的紀錄）共用。"""
    cache = {}

    def links(code):
        if code not in cache:
            cache[code] = [(f, to) for _, ns in maps for n in ns if (n["source"] or {}).get("events")
                           and code in (n["source"].get("codes") or [code]) for f, to in n["relations"]]
        return cache[code]

    def values(row, node):
        name = next((f for c, f, _ in flow["label"] if f and c == row.get("code")), None)
        got = row.get("fields") or {}
        return [str(got[f]) for f, to in links(row.get("code")) if to == node and f != name and got.get(f) not in (None, "", "-")]
    return links, values


def named(flow, row):
    """這一筆紀錄給對象的名字（卡的「名字」：那個欄位的值，或「叫」的那個名字——{欄位} 換成這一筆的值）；不是寫名字的那幾種、或是空的回 None。
    walk 與 walker.candidates（對名字、列給人點的）共用：網頁、追蹤、問現況說的是同一個名字。"""
    fields = row.get("fields") or {}
    for code, field, called in flow["label"]:
        if row.get("code") == code:
            got = str(fields.get(field) or "") if field else _FILL.sub(lambda m: str(fields.get(m.group(1)) or ""), called).strip()
            if got:
                return got
    return None


def _plan(value):
    """計畫那一格的值 → [要走的值]（清單照原樣；字用「,」「、」隔開）；沒有值是 None。"""
    if isinstance(value, list):
        return [str(v) for v in value] or None
    if value in (None, ""):
        return None
    return [v.strip() for v in re.split(r"[,、]", str(value)) if v.strip()] or None


def walk(flow, rows, key, maps):
    """照流程卡（parse 的一節）把一串紀錄（[{ts, code, fields, level}]，照時間排好）走一遍，跟著 key（對象的值；maps：datamap.load 的地圖）→
    {flow, key, name（卡寫的名字，沒有是 key）, plan（卡寫的計畫：要走的值，沒有是 None）, sender（卡寫的送的人，紀錄裡沒有是空的）, at（現在在哪一步，還沒有是 None）, since（那一步幾點到）,
     steps: {不重複的步驟: [幾點到]},
     rounds: [{key, at, since, steps: {步驟: [幾點到]}, again（退回幾次）, values: {地圖的節: 值}（這一輪的步驟紀錄連到的別的東西，例：車、站）,
               ended（只有照卡寫的「一輪的結束」結束的那一輪有：{code, say, ts, fields}）}],
     trouble: [{ts, code, level, round, fields}], ended: None 或 {code, say, ts, fields}, paused: None 或 {code, say, ts, fields}（照卡暫停著、還沒接著走）,
     records（算這個對象的有幾筆）}。
    同一輪重來的新的值（新的工作項）都算進第一次的那一輪：rounds 的 key、trouble 的 round 都是第一次的值。"""
    links, values = related(flow, maps)
    owned = {v for r in rows if key in values(r, flow["object"]) for v in values(r, flow["repeat"])} if flow["repeat"] else set()
    index = {c: k for k, st in enumerate(flow["steps"]) for c in st["codes"]}
    last = max((k for k, st in enumerate(flow["steps"]) if st["repeat"]), default=None)   # 一輪的最後一步：到了算這一輪走完
    top, rounds, alias = _state(None), {}, {}                     # alias：同一輪重來的新的值 → 第一次的值
    out = {"flow": flow["name"], "key": key, "name": key, "plan": None, "sender": "", "sent": None, "at": None, "since": None, "trouble": [], "ended": None,
           "paused": None, "records": 0}
    for r in rows:
        code, fields, ts = r.get("code"), r.get("fields") or {}, r.get("ts")
        rep = next((v for v in values(r, flow["repeat"]) if v in owned), None) if flow["repeat"] else None
        if key not in values(r, flow["object"]) and rep is None:
            continue
        rep = alias.get(rep, rep)
        out["records"] += 1
        out["name"] = named(flow, r) or out["name"]
        if flow["plan"] and code == flow["plan"][0] and out["plan"] is None:
            out["plan"] = _plan(fields.get(flow["plan"][1]))
        if flow["sender"] and code == flow["sender"][0]:
            out["sender"], out["sent"] = str(fields.get(flow["sender"][1]) or ""), ts
        if code in flow["ends"]:                                  # 結束了就不算暫停（例：暫停之後人選了中止）
            out["ended"], out["paused"] = {"code": code, "say": flow["ends"][code], "ts": ts, "fields": fields}, None
            break
        stop = next((e for e in flow["round_ends"] if e["code"] == code and (e["field"] is None or str(fields.get(e["field"])) == e["value"])), None)
        if stop:                                                  # 一輪的結束：帶著是哪一輪就是那一輪，沒帶的是現在這一輪（最後開始的）
            target = rounds.get(rep) if rep is not None else next(reversed(rounds.values()), None)
            if target is not None and not target.get("ended") and target["at"] != last:      # 走完的那一輪不改（同時按的略過）
                target["ended"] = {"code": code, "say": stop["say"], "ts": ts, "fields": fields}
            out["paused"] = None                                   # 暫停之後人選了略過：接著走
        if code in flow["pauses"]:                                # 暫停：整個停下來（不是一步、不是結束；WARN 照樣記成出事）
            out["paused"] = {"code": code, "say": flow["pauses"][code], "ts": ts, "fields": fields}
        k = index.get(code)
        if k is None:
            if str(r.get("level") or "").upper() in TROUBLE:
                out["trouble"].append({"ts": ts, "code": code, "level": str(r.get("level") or "").upper(), "round": rep, "fields": fields})
            continue
        step = flow["steps"][k]
        if step["repeat"] and rep is None:
            continue                                             # 一輪的步驟沒帶著是哪一輪：不知道算哪一輪
        if step["repeat"] and rep not in rounds and rounds and flow["round"]:
            cur = next(reversed(rounds.values()))                 # 新的值第一次出現：一輪的值跟還沒走完、沒結束的那一輪一樣＝同一輪重來
            here = values(r, flow["round"])
            if not cur.get("ended") and cur["at"] != last and here and cur["values"].get(flow["round"]) == here[0]:
                alias[rep] = cur["key"]
                rep = cur["key"]
        state = rounds.setdefault(rep, _state(rep)) if step["repeat"] else top
        if state.get("ended"):
            continue                                             # 這一輪已經照卡結束了（例：略過）：之後它的步驟不算
        if _reach(state, k, ts):                                  # 往前走或退回重做（例：重試這一站）：暫停著的也算接著走了；晚到的前面的步驟只補時間，不算
            out["at"], out["since"], out["paused"] = step["say"], ts, None
        if step["repeat"]:
            state["values"].update({to: str(fields[f]) for f, to in links(code)
                                    if to not in (flow["object"], flow["repeat"]) and fields.get(f) not in (None, "", "-")})
        if k == len(flow["steps"]) - 1:
            out["ended"], out["paused"] = {"code": code, "say": step["say"], "ts": ts, "fields": fields}, None
            break
    say = [st["say"] for st in flow["steps"]]
    for t in out["trouble"]:
        t["round"] = alias.get(t["round"], t["round"])           # 重來的值第一次出現在出事的紀錄（還沒走到步驟）也算第一次的那一輪
    return {**out, "steps": {say[k]: t for k, t in sorted(top["steps"].items())},
            "rounds": [{"key": s["key"], "at": say[s["at"]], "since": s["steps"][s["at"]][-1], "again": s["again"], "values": s["values"],
                        "steps": {say[k]: t for k, t in sorted(s["steps"].items())}, **({"ended": s["ended"]} if s.get("ended") else {})}
                       for s in rounds.values()]}
