"""第 1 章開頭「四份文件怎麼匯集成 AI 看的卷宗」那六張與「領域 session 怎麼挑技能」那三張的資料（不是專案的程式；deck_data.py --ask 叫它，接在 ask_data.collect 後面；
後面三張要 --talk：手冊沒有的那一句照真的網頁那一次）。
使用者 2026-12-24 要的：「從原始問題一直到 AI 回答出來」——對話手冊、對話知識拓樸、領域手冊、領域知識拓樸各寫什麼、哪一支程式讀、最後哪一段
放進 AI 的卷宗（上下文）；主 session 叫一次、領域 session 叫兩次，卷宗照 capture.py 錄的那一次送給模型的全文切，文件的原文照現在的檔案找（行號現算）。
錄的那一次的格式、文件的寫法對不上就停（簡報不寫不存在的東西）。
"""
import glob
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
CONV, DOM = "skills_system/conversation", "skills_system/rmf_dispatch"
SERVICE = f"{DOM}/rmf.service.json"

sys.path.insert(0, P)
from agent_core.execution import skill_spec  # noqa: E402  技能的規格與腳本照程式找的


def read(rel):
    with open(os.path.join(P, rel), encoding="utf-8") as f:
        return f.read()


def heads(rel, top=None):
    """markdown 的 `## ` 節名（top 給了：只算那一個 `# ` 大節後面的；寫的是 (之前, 之後) 的分界字）。"""
    out, after = [], top is None
    for line in read(rel).splitlines():
        if top and line.startswith("# "):
            after = line.startswith(top)
        elif after and line.startswith("## "):
            out.append(line[3:].strip())
    return out


def gates(rel):
    """對話手冊每一節的「- 關：」→ {關: 幾節}（第一關、程式、非預期）。"""
    out = {}
    for line in read(rel).splitlines():
        if line.startswith("- 關："):
            out[line[4:].strip()] = out.get(line[4:].strip(), 0) + 1
    return out


def section(rel, head, labels):
    """`## head` 那一節裡「- 標籤：」開頭的那幾行（照 labels 的順序）→ {path, lines: [[行號, 字]]}；找不到就停。"""
    rows = read(rel).splitlines()
    start = next((n for n, line in enumerate(rows) if line.strip() == f"## {head}"), None)
    assert start is not None, f"{rel} 沒有〈{head}〉這一節：文件改了，route_data.py 要跟著改"
    body = []
    for n in range(start + 1, len(rows)):
        if rows[n].startswith("#"):
            break
        body.append((n + 1, rows[n]))
    got = [[start + 1, rows[start]]]
    for label in labels:
        hit = next(([n, line] for n, line in body if line.startswith(f"- {label}：")), None)
        assert hit, f"{rel}〈{head}〉沒有「- {label}：」：文件改了，route_data.py 要跟著改"
        got.append(hit)
    return {"path": rel, "lines": got}


def line_of(rel, needle):
    """文件裡第一個含 needle 的那一行 → {path, lines: [[行號, 字]]}；找不到就停。"""
    for n, line in enumerate(read(rel).splitlines(), 1):
        if needle in line:
            return {"path": rel, "lines": [[n, line]]}
    raise AssertionError(f"{rel} 找不到「{needle}」：文件改了，route_data.py 要跟著改")


def cut(messages, marks):
    """一次叫 AI 送出去的每一則 → 照記號切成幾塊：marks 是 [(第幾則, 那一塊開頭的字（"" 是那一則的開頭）, 名稱, 來源, 說明)]，同一則照出現的
    順序；每一塊到下一個記號為止 → [{i, role, n, blocks: [{label, src, note, n, lines}]}]。記號找不到就停（錄的那一次的格式變了）。"""
    out = []
    for i, m in enumerate(messages):
        text, mine = m["content"], [x for x in marks if x[0] == i]
        assert mine, f"第 {i + 1} 則沒有寫怎麼切（{m['role']}，{len(text)} 字）"
        at = []
        for _, mark, label, src, note in mine:
            k = text.find(mark) if mark else 0
            assert k >= 0, f"第 {i + 1} 則找不到「{mark}」：錄的那一次的格式變了，route_data.py 要跟著改"
            at.append((k, label, src, note))
        assert at[0][0] == 0 and [k for k, *_ in at] == sorted(k for k, *_ in at), f"第 {i + 1} 則的記號順序不對：{[(k, label) for k, label, *_ in at]}"
        blocks = []
        for j, (k, label, src, note) in enumerate(at):
            part = text[k:at[j + 1][0] if j + 1 < len(at) else len(text)]
            shown = [ln.strip() for ln in part.split("\n") if ln.strip()]
            blocks.append({"label": label, "src": src, "note": note, "n": len(part), "lines": shown})
        out.append({"i": i + 1, "role": m["role"], "n": len(text), "blocks": blocks})
    return out


def docs(ref):
    """四份文件（2×2：主 session／領域 × 手冊／知識拓樸）與把兩邊接起來的三樣。"""
    conv_book, conv_map, dom_book = f"{CONV}/HANDBOOK.md", f"{CONV}/MAP.md", f"{DOM}/HANDBOOK.md"
    dom_map, flows = f"{DOM}/MAP.md", f"{DOM}/FLOWS.md"
    events = json.loads(read(f"{DOM}/dictionary.json")).get("events") or {}
    part1, part2 = heads(dom_book, "# 第一部分"), heads(dom_book, "# 第二部分")
    svc, g = json.loads(read(SERVICE)), gates(conv_book)
    return [
        {"key": "conv_book", "name": "對話手冊", "layer": "主 session", "kind": "手冊", "path": conv_book,
         "count": f"第一關 {g.get('第一關', 0)} 種（AI 挑）、程式自己接 {g.get('程式', 0)} 種、程式判出來的狀況 {g.get('非預期', 0)} 種"
                  f"（版本 {read(conv_book).split('version:', 1)[1].split()[0]}）",
         "what": "人說的一句分哪幾種、每一種程式接著怎麼做（直接回、照先前的答、自己做、交辦、列按鈕）",
         "snip": section(conv_book, "問先前的", ["做法", "要看"]),
         "reads": [(ref("agent_core/main_session/gate.py", "def load("), "讀手冊、核對寫法"),
                   (ref("agent_core/main_session/gate.py", "def handbook_block"), "清單：一種一行放進 system prompt")],
         "ai": "主 session 第一次回覆：system prompt 裡的清單（第一關的每一種一行，領域的事每個領域一行，關掉的也照列——挑了關掉的由程式回沒有啟用）"},
        {"key": "conv_map", "name": "對話知識拓樸", "layer": "主 session", "kind": "知識拓樸", "path": conv_map,
         "count": f"{len(heads(conv_map))} 節（版本 {read(conv_map).split('version:', 1)[1].split()[0]}）",
         "what": "這段對話先前的東西有哪幾種（一種一節）、程式從哪裡讀、載入時一行長怎樣、彼此的關係",
         "snip": section(conv_map, "在追的", ["來源", "給 AI 看"]),
         "reads": [(ref("agent_core/main_session/gate.py", "def index_lines"), "目錄：每一節現在幾行"),
                   (ref("agent_core/retrieval/convmap.py", "def numbered"), "挑了問先前的：照「要看」載入那幾行")],
         "ai": "主 session：動態區的目錄（每一節現在幾行，不給內容）；挑了問先前的，才把那幾節的每一行載入給它"},
        {"key": "dom_book", "name": "領域手冊", "layer": "領域", "kind": "手冊", "path": dom_book,
         "count": f"第一部分（排查）{len(part1)} 節、第二部分（人問的事）{len(part2)} 節",
         "what": "這個領域的事該怎麼做，一件事一節；人問的：對象、查得到什麼、做法（程式照著做）",
         "snip": section(dom_book, "工作包走到哪、要去哪幾站、做完了沒", ["對象", "做法"]),
         "reads": [(ref("agent_core/domain_session/handbook.py", "def menu"), "目錄：只列跟查到的名字有關的節"),
                   (ref("agent_core/domain_session/handbook.py", "def plan"), "挑到的那一節：做法的格子填名字")],
         "ai": "領域 session 挑一節：目錄（第二部分每一節一行，只列跟查到的名字有關的）；做法由程式照著做，AI 不看"},
        {"key": "dom_map", "name": "領域知識拓樸", "layer": "領域", "kind": "知識拓樸", "path": dom_map,
         "count": f"資料地圖 {len(heads(dom_map))} 節、流程卡 {len(heads(flows))} 張、事件字典 {len(events)} 種",
         "what": "系統有哪些東西、記在哪、欄位的意思、彼此的關係（資料地圖）；一個流程每一步等哪一筆紀錄、字的意思（流程卡）；事件代碼（字典）",
         "snip": {"path": dom_map, "lines": section(dom_map, "車", ["資料", "欄位"])["lines"]},
         "snip2": section(flows, "工作包", ["送的人", "一輪的意思"]),
         "reads": [(ref("agent_core/retrieval/walker.py", "def setup"), "照讀法檔載入地圖、流程卡、字典"),
                   (ref("agent_core/retrieval/roster.py", "def read(parts"), "名單：車、站、工作包"),
                   (ref("agent_core/retrieval/walker.py", "def meaning"), "字的意思（照流程卡）")],
         "ai": "不直接給 AI 看全文：程式照它查名字、走流程、寫字的意思，查到的才放進卷宗（名單那一句、#1 的「誰送的」「字的意思」）"},
    ], [
        {"name": "領域清單", "path": "skills_system/DOMAIN.md＋每個領域的 SKILLS.md 開頭那一句", "snip": line_of(f"{DOM}/SKILLS.md", "調度系統的工作包、站點與機器人"),
         "say": "主 session 清單上「領域的事」每個領域一行、交辦一節；啟用哪幾個照〈預設啟用〉與網頁的按鈕",
         "reads": [(ref("agent_core/main_session/orchestrator.py", "def load_registry"), "讀領域的清單")]},
        {"name": "名單那一行", "path": f"{DOM}/SKILLS.md", "snip": line_of(f"{DOM}/SKILLS.md", "名單："),
         "say": "人說的名字去哪裡查：連到讀法檔", "reads": [(ref("agent_core/retrieval/lookup.py", "def _gate_roster"), "每個領域查一次")]},
        {"name": "讀法檔", "path": SERVICE, "say": "去哪裡讀、讀哪一欄",
         "routes": [("車（資源監控的快照）", svc["places"]["state"]["get"]), ("站（導航地圖）", svc["places"]["topology"]["get"]),
                    ("工作包（事件資料庫）", svc["events_db"]["view"]), ("流程卡、字典", f"〈{svc['track']['flow']}〉、{svc['track']['dictionary']}")],
         "reads": [(ref("agent_core/retrieval/roster.py", "def reader"), "照讀法檔連真的")]},
    ]


STEP_KIND = {"api_query": "查調度系統", "status_check": "查調度系統", "ROS2_topic_echo": "讀 ROS 2", "docker_containers": "找容器", "docker_open": "找容器",
             "ROS2_workspace_env": "載入 workspace"}      # 「怎麼挑技能」第 3 張的小計（沒列的算「其他」）


LIST_PARTS = (("\n做法：\n", "做法", "領域的 SKILLS.md〈做法〉：先查什麼、常見情況照什麼順序查、欄位怎麼讀（人寫的；換成技能檔的領域沒有了）"),
              ("\n有骨架的技能（", "有骨架的技能：一個幾行", "每一份技能檔的一句說明、什麼時候用與參數（skills_system/<領域>/<技能>.md）"),
              ("\n一步就做完的技能（", "一步就做完的技能：一個一行", "每一份技能檔開頭的一句說明（skills_system/<領域>/<技能>.md）；參數選了才給表單"),
              ("\n工具（選了之後", "工具：一個技能兩行", "說明照技能索引（skills_system/SKILLS.md），「args 的寫法」照那個技能的規格書（tools/<技能>.md〈語法〉）"))
# 技能清單裡領域那一段可能有的幾塊（提示檔 @skills_domain）：錄的那一次有哪幾塊就切哪幾塊


def spec_script(tool):
    """技能的規格（tools/<技能>.md，或領域資料夾裡自己帶腳本的技能檔——照程式找的 skill_spec.spec_path）與它執行的腳本（skill_spec.script：
    〈語法〉的 EXECUTE: scripts/…）；沒有腳本的是網頁的背景跑的（track、remind）。"""
    path = skill_spec.spec_path(os.path.join(P, "skills_system", "tools"), tool)
    assert path, f"技能清單上的 {tool} 找不到規格（tools/ 或領域資料夾的技能檔）"
    rel = os.path.relpath(path, P)
    name = skill_spec.script(read(rel), tool)
    return rel, f"skills_system/scripts/{name}" if name else ""


def after(text, mark):
    """text 裡 mark 之後的字（沒有 mark 就是空的）：交回去的那一則前面還有別的標記，結果的第一行要從這一步的標題後面找。"""
    k = text.find(mark)
    return text[k:] if k >= 0 else ""


def cells(params):
    """技能檔的表單每一格（AI 填的或程式收下的）→ 一行：名字＝值（抄「原文」）；空的不寫。"""
    return "；".join(f"{k}＝{v.get('value')}" + (f"（抄「{v['quote']}」）" if v.get("quote") else "")
                    for k, v in params.items() if str(v.get("value") or "").strip())


def skills(talk, ref, ask, todo_line):
    """「領域 session 怎麼挑技能」那三張的資料（使用者 2026-12-24：「流程圖中，領域 session 我沒看到，會讓我不知道他怎麼選擇技能的」）。
    手冊有這一件事：照 --ask 那一次（ask；做法寫了哪個技能，程式照做）；手冊沒有：照 --talk 那一次網頁上接著問的手冊沒有的幾句（sim.TALK_LOOK）裡
    用了最多技能的那一句——領域 session 每一輪送出去的全文都在那一次的 job.json（messages）：技能清單、參數表單、每一步的結果。格式對不上就停。
    第八十一次起調度系統只拿得到自己的工具，手冊沒有的那幾句常常一步就查到：一步的也算（投影片照實寫幾步）。"""
    meta = json.load(open(os.path.join(talk, "meta.json"), encoding="utf-8"))
    look = ((meta.get("tracking_web") or {}).get("reminded") or {}).get("look") or []
    assert look, f"{talk} 沒有接著問手冊沒有的幾句（run s1 --talk 的 TALK_LOOK）"
    jobs = {}
    for p in sorted(glob.glob(os.path.join(talk, "tracking_web", "logs", "domain_jobs", "*", "job.json"))):
        j = json.load(open(p, encoding="utf-8"))
        jobs[j["question"]] = j                                   # 同一句問了兩次：用後面那一次
    cands = [(a, jobs[a["said"]]) for a in look if a["said"] in jobs and (jobs[a["said"]].get("book") or {}).get("none") and jobs[a["said"]]["steps"]]
    assert cands, "手冊沒有的那幾句都沒有用到技能：例子要看得到 AI 挑技能"
    said, job = max(cands, key=lambda x: len(x[1]["steps"]))
    msgs = job["messages"]
    k_list = next((k for k, m in enumerate(msgs) if m["role"] == "user" and m["content"].startswith("【技能清單】")), None)
    assert k_list, "那一次沒有【技能清單】那一則：格式變了，route_data.py 要跟著改"
    k_form = next(k for k, m in enumerate(msgs) if k > k_list and m["role"] == "user" and m["content"].startswith("【參數表單】"))
    chose, pick, fill = (json.loads(msgs[k]["content"]) for k in (k_list - 1, k_list + 1, k_form + 1))
    assert chose["state"] == "domains" and pick["state"] == "skill", "技能清單前後不是「選領域 → 選技能」：格式變了，route_data.py 要跟著改"
    text = msgs[k_list]["content"]
    marks = [(0, "", "怎麼挑（規則）", "提示檔", "prompts/domain/session.md 的 skills：這一輪只寫技能的名稱，參數下一輪填"),
             (0, "現在做不到的（", "現在做不到的", "技能說明", "領域的 SKILLS.md 開頭那一行；後半句（照什麼回）是提示檔寫的")]
    marks += [(0, mark, label, "技能說明", note) for mark, label, note in LIST_PARTS if mark in text]
    marks.append((0, "### 共用的工具", "共用的工具", "技能說明", "skills_system/DOMAIN.md〈共用的工具〉：每個領域都能用；「args 的寫法」照那個工具的規格書（tools/<工具>.md〈語法〉）"))
    marks.sort(key=lambda x: text.find(x[1]) if x[1] else -1)
    listed = cut([msgs[k_list]], marks)[0]
    spec0 = spec_script(pick["skill"])[0]
    one_line = "args 的寫法：" in msgs[k_form]["content"]       # 還沒換成技能檔的：AI 照〈語法〉寫一行；技能檔：每個參數先抄原文、再寫值
    form = cut([msgs[k_form]], [(0, "", "怎麼填（規則）", "提示檔", "prompts/domain/session.md 的 " + ("form_tool" if one_line else "form_composite：每個參數先抄原文、再寫值")),
                               (0, "args 的寫法：", "args 的寫法", "技能說明", f"規格書 {spec0} 的〈語法〉") if one_line else
                               (0, "\n參數：\n", "參數：一個一行", "技能說明", f"技能檔 {spec0} 的參數表（從清單挑的清單與每一種的說明照資料，例：讀法檔的查法）")])[0]
    tools = []
    for b in listed["blocks"]:
        for ln in b["lines"]:
            m = re.match(r"^- \[?([A-Za-z0-9_]+)\]?(?:\(|：| —)", ln)
            if m:
                spec, script = spec_script(m.group(1))
                tools.append({"name": m.group(1), "shared": b["label"] == "共用的工具", "spec": spec, "script": script})
    assert pick["skill"] in [t["name"] for t in tools], f"AI 挑的 {pick['skill']} 不在技能清單上"
    t0 = time.mktime(time.strptime(job["created"], "%Y-%m-%d %H:%M:%S"))
    at = lambda s: round(time.mktime(time.strptime(s, "%Y-%m-%d %H:%M:%S")) - t0)      # noqa: E731  領域 session 開始後第幾秒
    results = {}
    for m in msgs:
        hit = re.search(r"【第 (\d+) 步的結果】", m["content"]) if m["role"] == "user" else None
        if hit:
            results[int(hit.group(1))] = m["content"]
    own = lambda s: s.get("kind") == "composite"                                     # noqa: E731  技能檔那一步：參數是表單的每一格，結果的第一行在交回去的那一則
    steps = [{"n": s["n"], "skill": s["skill"], "args": cells(s["params"]) if own(s) else s["args"], "status": s["status"],
              "head": next((ln for ln in after(results.get(s["n"], ""), f"【第 {s['n']} 步的結果】").splitlines() if ln.startswith("[")), s["head"]) if own(s) else s["head"],
              "ran": "、".join(f"{o['tool']} {' '.join(o['args'])}".strip() for o in (s.get("composite") or {}).get("outputs") or []),
              "thought": s["thought"], "at": at(s["time"]), "kind": STEP_KIND.get(s["skill"], "其他"), "rid": (s.get("result_ids") or [None])[0]} for s in job["steps"]]
    assert len(results) == len(steps), f"每一步的結果有 {len(results)} 則、步驟有 {len(steps)} 步：格式變了，route_data.py 要跟著改"
    first, st0 = steps[0], job["steps"][0]
    assert first["skill"] == pick["skill"], "第 1 步跟 AI 挑的對不上"
    assert (first["args"] == fill["args"].strip() if one_line else
            all(str((fill["params"].get(k) or {}).get("value", "")).strip() == str(v["value"]) for k, v in st0["params"].items())), "第 1 步跟 AI 填的對不上"
    kinds = {}
    for s in steps:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    problems = []
    for item, why in (job.get("problems") or {}).items():
        for w in why:
            name = re.match(r"^「([^」]+)」在出處的那幾段裡找不到", w)
            found = [n for n, t in sorted(results.items()) if name and name.group(1) in t] if name else []
            problems.append({"item": item, "why": w, "found": found})
    calls = [json.loads(x) for x in open(os.path.join(talk, "tracking_web", "logs", "domain_jobs", job["id"], "calls.jsonl"), encoding="utf-8") if x.strip()]
    asked = next(a for a in look if a["said"] == said["said"])
    reply = asked["reply"].split("\n")
    items = [ln for ln in reply[1:] if re.match(r"^\d+\. ", ln)]
    for p in problems:                                         # 給人看的那一項（程式照核對過的寫）有沒有留下沒過的那個名字
        name = re.match(r"^「([^」]+)」", p["why"])
        p["kept"] = bool(name) and any(name.group(1) in ln for ln in items)
    R = ref
    D = "agent_core/domain_session/domain_session.py"
    return {
        "book": {"ask": ask["ask"], "part": ask["part"], "todo": todo_line, "step": ask["step"], "seconds": ask["seconds"], "ai_ms": ask["ai_ms"][1:],
                 "spec": spec_script(ask["step"]["skill"])},
        "ask": said["said"], "run": os.path.basename(talk.rstrip("/")), "job": job["id"], "none": job["book"]["none"],
        "seconds": at(job["updated"]), "total_ms": asked["ms"], "calls": len(calls), "model": calls[0]["model"], "limit": job["result"]["note"],
        "chose": {"domains": chose["domains"], "thought": chose["thought"]},
        "pick": {"skill": pick["skill"], "thought": pick["thought"]}, "fill": {"args": fill["args"] if one_line else cells(fill["params"]), "thought": fill["thought"], "one_line": one_line},
        "dossier": {"system": len(job["system"]), "task": len(msgs[0]["content"]), "chose": len(msgs[k_list - 1]["content"]), "list": len(text)},
        "listed": listed, "form": form, "tools": tools, "steps": steps, "kinds": kinds,
        "answers": [{"item": a["item"], "status": a["status"], "text": a["text"], "refs": a.get("refs") or []} for a in job["answers"]],
        "problems": problems, "reply": reply[0], "items": items,
        "refs": {"book": R(D, "def _book(self"), "pick": R(D, "def _book_pick"), "over": R(D, "if plan and len(todo) > DOMAIN_STEPS_MAX"),
                 "guard": R(D, '"有要使用者確認的動作"'), "opened": R(D, 'self._tell(job, _h("opened")'), "list": R(D, "def _skills_text"),
                 "form": R(D, "def _form_text"), "fill": R(D, "def _form_turn"), "args": R(D, "def _args_problem"), "tool": R(D, "def _tool("),
                 "contract": R(D, "def _contract"), "composite": R(D, "def _composite("),
                 "limit": R(D, 'if len(job["steps"]) >= DOMAIN_STEPS_MAX'), "check": R("agent_core/verification/report_checks.py", "def _problems")}}


def collect(d, ref, ask, talk=""):
    """d：capture.py 錄的資料夾；ask：ask_data.collect 的結果；talk：模擬 run s1 --talk 的那一次（有給才有「怎麼挑技能」那三張）→ 那幾張的資料。"""
    calls = [json.loads(x) for x in open(os.path.join(d, "logs", "model_calls.jsonl"), encoding="utf-8") if x.strip()]
    by = {}                                                                     # 照回的格子分：句型站（kind）、主 session（reason）、挑一節（picks）、寫一兩句（answers）
    for c in calls:
        r = json.loads(c["response"])
        by.setdefault("mood" if "kind" in r else "first" if "reason" in r else "pick" if "picks" in r else "say" if "answers" in r else "?", []).append(c)
    assert all(len(by.get(k) or []) == 1 for k in ("first", "pick", "say")), f"錄的那一次主 session、挑一節、寫一兩句要各一次：{ {k: len(v) for k, v in by.items()} }"
    main_call, pick_call, say_call = by["first"][0], by["pick"][0], by["say"][0]
    at = {st["key"]: st["n"] for st in ask["stations"]}                          # 「二、走一次：有人問」的第幾站（照站的名字找）
    gate_job = json.load(open(glob.glob(os.path.join(d, "logs", "gate_jobs", "*", "job.json"))[0], encoding="utf-8"))
    dom_job = json.load(open(glob.glob(os.path.join(d, "logs", "domain_jobs", "*", "job.json"))[0], encoding="utf-8"))
    four, links = docs(ref)
    look = [ln.lstrip("- ") for ln in (gate_job.get("look") or "").split("\n")[1:] if ln.strip()]
    assert look, "錄的那一次第一關沒有查到名字：例子要有名字（S1）"
    head = main_call["messages"][0]["content"]
    assert "\n清單：\n" in head, "錄的那一次 system prompt 沒有對話手冊的清單：格式變了，route_data.py 要跟著改"
    options = [ln for ln in head.split("\n清單：\n", 1)[1].split("\n") if ln[:1].isdigit()]
    off_ids = [o["id"] for o in gate_job["options"] if o.get("off")]          # 關掉的領域那幾行（字跟打開時一樣，程式自己記關著；網頁預設只開調度系統時有）
    dom_ids = [o.split(".")[0] for o in options if "領域的事：" in o and o.split(".")[0] not in off_ids]
    assert dom_ids, "清單上沒有啟用的「領域的事」：例子要交給領域"
    dom_rows = f"第 {dom_ids[0]} 行" if len(dom_ids) == 1 else f"第 {'、'.join(dom_ids)} 行"
    off_rows = f"；第 {'、'.join(off_ids)} 行是關掉的領域（字跟打開時一樣，挑了由程式回沒有啟用）" if off_ids else ""
    tail = main_call["messages"][-1]["content"]
    index = [ln.lstrip("- ") for ln in tail.split("## 先前的東西", 1)[1].split("\n")[1:] if ln.strip()]
    first = json.loads(main_call["response"])
    kind = next(o for o in gate_job["options"] if o["id"] == first["pick"][0])
    main_doss = cut(main_call["messages"], [
        (0, "", "角色與規則", "提示檔", "prompts/AGENT.md、prompts/harness/system_prompt.md：每一次都一樣"),
        (0, "## Tasks", "交辦一節：每個領域一行", "領域清單", "照領域清單（每個啟用的領域 SKILLS.md 開頭那一句）"),
        (0, "## Available Skills", "技能索引", "技能說明", "skills_system/SKILLS.md：主 session 自己的技能"),
        (0, "## 對話手冊", "怎麼挑（規則）", "提示檔", "prompts/harness/gate.md：先寫 reason，pick 填清單的編號"),
        (0, "\n清單：\n", "對話手冊的清單", "對話手冊", f"第一關的每一種一行；{dom_rows}是〈領域的事〉，每個啟用的領域一行（說明照領域清單）{off_rows}"),
        (1, "", "人說的話（原話，一字不改）", "人", "網頁送來的那一句"),
        (2, "", "系統先查到的名字", "名單", "程式照讀法檔讀調度系統、照領域知識拓樸認出來的；只說是什麼，不說答案"),
        (2, "[harness state]", "目前狀態", "提示檔", "工作目錄（程式填的）"),
        (2, "## 先前的東西", "先前的東西的目錄", "對話知識拓樸", "對話知識拓樸每一節現在幾行；內容挑了問先前的才載入")])
    pick_doss = cut(pick_call["messages"], [
        (0, "", "怎麼挑（規則）", "提示檔", "prompts/domain/handbook.md 的 pick_system"),
        (1, "【要回答的項目】", "要回答的項目", "交辦單", "程式照人的原話切，一句一項（交辦單帶過來）"),
        (1, "【使用者的原始問題】", "原話", "人", "交辦單帶過來"),
        (1, "【系統查過的名字】", "系統查過的名字", "名單", "主 session 那一關查到的，跟著交辦單帶過來，不用再找一次"),
        (1, "【手冊】", "領域手冊的目錄", "領域手冊", "第二部分每一節一行（名稱、對象、查得到、例），只列跟查到的名字有關的")])
    say_doss = cut(say_call["messages"], [
        (0, "", "怎麼答（規則）", "提示檔", "prompts/domain/handbook.md 的 answer_system"),
        (1, "【第 1 份】", "#1：程式照那一節的做法查的", "程式查的", "status_check 照讀法檔讀事件資料庫與網頁，照流程卡寫成幾行"),
        (1, "【使用者問的】", "原話", "人", "交辦單帶過來")])
    r1 = next(b for b in say_doss[1]["blocks"] if b["src"] == "程式查的")["lines"]
    flows = f"{DOM}/FLOWS.md"
    card = {k: section(flows, "工作包", [k])["lines"][1] for k in ("開始", "計畫", "送的人", "一輪的意思")}
    svc = json.loads(read(SERVICE))
    origin = [("走過的：", "位置照資源監控的快照（" + svc["places"]["state"]["get"] + "）與導航地圖的點名；走過的照流程卡〈工作包〉的每一步對事件資料庫",
               "領域知識拓樸", None),
              ("還要多久：", "照網頁的排程算；整包做完的時間系統沒有預計，照實說", "程式查的", None),
              ("開始了沒：", "流程卡「開始」：配到車就算開始", "領域知識拓樸", card["開始"]),
              ("要去的站：", "流程卡「計畫」：收下那一筆的 stations＋導航地圖的站名", "領域知識拓樸", card["計畫"]),
              ("誰送的", "流程卡「送的人」：送出那一筆的 actor", "領域知識拓樸", card["送的人"]),
              ("字的意思：", "流程卡「一輪的意思」與每一步的意思（人看了也不會誤會）", "領域知識拓樸", card["一輪的意思"])]
    lines_from = []
    for prefix, say, src, raw in origin:
        hit = next((ln for ln in r1 if prefix in ln), None)
        assert hit, f"#1 沒有「{prefix}」那一行：status_check 寫的變了，route_data.py 要跟著改"
        lines_from.append({"line": hit, "from": say, "src": src, "raw": raw})
    picks = json.loads(pick_call["response"])["picks"]
    say = json.loads(say_call["response"])["answers"][0]["text"]
    menu = next(b for b in pick_doss[1]["blocks"] if b["src"] == "領域手冊")["lines"][1:]
    R = ref
    main = [
        {"n": 1, "name": "人問", "actor": "人", "value": ask["ask"], "link": at["ask"], "refs": [(R("web_app/flows.py", "def gate_turn"), "網頁收到一句")]},
        {"n": 2, "name": "檢索：查名字", "actor": "程式", "value": "；".join(look) + f"（{(gate_job.get('roster') or {}).get('ms', 0)} 毫秒）", "link": at["look"],
         "refs": [(R("agent_core/retrieval/lookup.py", "def _gate_roster"), "每個領域：名單那一行 → 讀法檔"), (R("agent_core/retrieval/roster.py", "def match(said"), "名字對名單")]},
        {"n": 3, "name": "檢索：目錄", "actor": "程式", "value": "；".join(index), "link": at["gate"],
         "refs": [(R("agent_core/main_session/gate.py", "def drawer_index"), "照對話知識拓樸寫目錄")]},
        {"n": 4, "name": "對話手冊的清單", "actor": "程式", "value": f"{len(options)} 行：" + "、".join(o.split("：")[0].split(". ", 1)[1] for o in options[:3]) + "…",
         "link": at["gate"], "refs": [(R("agent_core/main_session/gate.py", "def handbook_block"), "一種一行＋每個領域一行")]},
        {"n": 5, "name": "AI 第一次回覆：挑一種", "actor": "AI", "value": f"pick {first['pick'][0]}「{kind['label']}」；goal：{first['action']['task']['goal']}", "link": at["gate"],
         "refs": [(R("agent_core/main_session/gate.py", "def _gate_first"), "同一段對話裡的第一次回覆")]},
        {"n": 6, "name": "程式寫交辦單", "actor": "程式", "value": f"goal＋原話一句一項（{len(dom_job['items'])} 項）＋查到的名字", "link": at["task"],
         "refs": [(R("agent_core/main_session/gate.py", "def task_of"), "照欄位寫，不叫 AI")]}]
    domain = [
        {"n": 1, "name": "收到交辦單", "actor": "程式", "value": f"goal：{dom_job['goal']}；項目：" + "、".join(dom_job["items"]), "link": at["task"],
         "refs": [(R("agent_core/main_session/orchestrator.py", "def run_task"), "交辦")]},
        {"n": 2, "name": "領域手冊的目錄", "actor": "程式", "value": f"只列跟「工作包」有關的 {len(menu)} 行（含「手冊沒有」）", "link": at["pick"],
         "refs": [(R("agent_core/domain_session/handbook.py", "def menu"), "照查到的名字挑節")]},
        {"n": 3, "name": "AI 挑一節", "actor": "AI", "value": f"第 {picks[0]['matter']} 行〈{ask['part']}〉", "link": at["pick"],
         "refs": [(R("agent_core/domain_session/domain_session.py", "def _book_pick"), "挑；程式核對管不管得到")]},
        {"n": 4, "name": "程式照那一節的做法做", "actor": "程式", "value": f"{ask['step']['skill']} {ask['step']['args']} → #1", "link": at["run"],
         "refs": [(R("agent_core/domain_session/handbook.py", "def plan"), "做法填名字"), (R("skills_system/scripts/status_check_cmd.py", "def execute"), "讀調度系統、照流程卡寫")]},
        {"n": 5, "name": "AI 寫一兩句", "actor": "AI", "value": say, "link": at["say"],
         "refs": [(R("agent_core/domain_session/domain_session.py", "def _book_answer"), "照結果寫")]},
        {"n": 6, "name": "程式核對、給人看", "actor": "程式", "value": "號碼、名字、時間都要在 #1 裡；下面附原文；直接回給人", "link": at["show"],
         "refs": [(R("agent_core/verification/report_checks.py", "def _problems"), "核對"), (R("agent_core/domain_session/domain_session.py", "def _book_shown"), "附原文")]}]
    matrix = [
        ("主 session 第一次回覆：挑一種", [f"清單：第一關的每一種一行、領域的事每個領域一行（關掉的也照列，挑了由程式擋；這一次 {len(options)} 行）",
                                     f"目錄：每一節現在幾行，不給內容（這一次「{index[0]}」）",
                                     "人說了〈人問的事〉的認得的字（例：盯、叫我），系統先查到的多一行「手冊有這一件事」（判成在問、不要的不算；這一次沒有）",
                                     f"不直接給：程式照讀法檔讀系統、照它認名字，查到的放進來（「{look[0]}」）"]),
        ("挑了問先前的才有：照那幾行答", ["—（照它挑了問先前的）", "載入「要看」那幾節的每一行，一行一個編號", "—",
                                     "不直接給：在追的那幾行（走到哪、走過哪幾步）是背景照流程卡寫的"]),
        ("領域 session 挑一節", ["—", "—", f"目錄：只列跟查到的名字有關的節（這一次 {len(menu)} 行，含「手冊沒有」）",
                              "不直接給：系統查過的名字跟著交辦單帶過來"]),
        ("領域 session 寫一兩句", ["—", "—", "不給：那一節的做法程式已經照著做了",
                                "不直接給：#1 的位置、走過的步驟、誰送的、字的意思，是程式照讀法檔讀、照流程卡寫的"])]
    if talk:
        matrix.append(("領域 session 照技能清單自己挑（手冊沒有時）", ["—", "—", "不給：挑了「手冊沒有」才走這裡；改給技能清單（SKILLS.md 的〈做法〉〈工具〉＋規格書的〈語法〉）",
                                                         "不直接給：技能讀到的（#N）才進來；欄位的意思現在寫在 SKILLS.md〈做法〉的讀法，跟知識拓樸重複"]))
    return {"ask": ask["ask"], "model": ask["model"], "time": ask["time"], "docs": four, "links": links, "matrix": matrix,
            "skills": skills(talk, ref, ask, four[2]["snip"]["lines"][-1]) if talk else None,
            "main": {"stations": main, "dossier": main_doss, "total": sum(m["n"] for m in main_doss), "options": options, "index": index, "look": look,
                     "task": {"goal": dom_job["goal"], "items": dom_job["items"]}},
            "domain": {"stations": domain, "dossiers": [pick_doss, say_doss], "totals": [sum(m["n"] for m in pick_doss), sum(m["n"] for m in say_doss)],
                       "menu": menu, "r1": lines_from, "say": say}}
