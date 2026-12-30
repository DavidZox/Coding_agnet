"""harness 系統說明的資料（不是專案的程式）：照現在的程式與文件算出簡報要的檔案:行號、數字與原文，寫成一個 JSON 給 build_deck.py；
知識拓樸的圖由同一份資料地圖畫（本機的 PlantUML；圖的來源不留檔，只留 知識拓樸.png）；「程式框架與所有文件」的圖與表由 framework.py 照現在的檔案算。要引用的那一行在程式裡找不到就停——簡報不會寫到不存在的程式。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/harness說明/deck_data.py <輸出的 JSON> [--ask <capture.py 錄的資料夾>] [--talk <模擬 run s1 --talk 的那一次>]
        [--recall <第一關的真模型量測>] [--run <模擬錄的一次>] [--anchors <錨點的結果目錄>,…]
--ask 沒給就不產第 1 章；--talk 沒給就不產「問車在哪」那一張、第 2 章與第 5 章；--run 是第 4 章「導航拓樸＋狀態記憶」那一張的例子（沒給用 --ask 那一次錄的 S1，再沒有用最新的一次），第 8 章「用最新的調度系統再看一次」也讀這一次的網頁 API 與地圖套件。
"""
import argparse
import ast
import collections
import glob
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, P)
from agent_core.execution import composite  # noqa: E402
from agent_core.retrieval import convmap, datamap, flowcards, lookup  # noqa: E402
from agent_core.main_session import gate, orchestrator  # noqa: E402
from agent_core.domain_session import playbook  # noqa: E402

RUNS = os.path.expanduser("~/cah_eval/rmf_sim/runs")
PLANTUML = os.path.expanduser("~/tools/plantuml")
SK = os.path.join(P, "skills_system")


def read(rel):
    with open(os.path.join(P, rel), encoding="utf-8") as f:
        return f.read()


def ref(rel, needle):
    """程式裡第一個含 needle 的那一行 → 「檔案:行號」；找不到就停。"""
    for n, line in enumerate(read(rel).splitlines(), 1):
        if needle in line:
            return f"{rel}:{n}"
    sys.exit(f"[ERROR] {rel} 找不到「{needle}」：程式改了，deck_data.py 的引用要跟著改")


def lines(rel, start, end):
    """原文的第 start～end 行（含）→ {path, start, lines}。"""
    got = read(rel).splitlines()[start - 1:end]
    return {"path": rel, "start": start, "lines": got}


def find_line(rel, needle, after=0):
    for n, line in enumerate(read(rel).splitlines(), 1):
        if n > after and needle in line:
            return n
    sys.exit(f"[ERROR] {rel} 找不到「{needle}」")


def git(*args):
    return subprocess.run(["git", "-C", P, *args], capture_output=True, text=True, check=True).stdout.strip()


# ---------------------------------------------------------------- 第 0 章最前面：系統框架（使用者 2026-12-24：「像我做機器人就會有感知 全域規劃 區域規劃 區域控制這樣的框架」；框架討論紀錄〈系統框架〉）
MODULE_DIRS = ["interface", "retrieval", "main_session", "domain_session", "execution", "verification", "background", "records", "common"]
# 每一個模組讀的內容（人改的；換一個系統就換這些）：(模組的資料夾, [(檔案或資料夾, 一句)])，每一份都要在
MODULE_CONTENT = {
    "interface": [],
    "retrieval": [("skills_system/rmf_dispatch/rmf.service.json", "讀法檔"), ("skills_system/rmf_dispatch/MAP.md", "資料地圖"),
                  ("skills_system/rmf_dispatch/FLOWS.md", "流程卡"), ("skills_system/rmf_dispatch/dictionary.json", "事件字典")],
    "main_session": [("skills_system/conversation/HANDBOOK.md", "對話手冊"), ("skills_system/conversation/MAP.md", "對話知識拓樸"), ("skills_system/DOMAIN.md", "領域清單"),
                     ("prompts/harness/", "給 AI 的字"), ("prompts/AGENT.md", "角色")],
    "domain_session": [("skills_system/rmf_dispatch/HANDBOOK.md", "領域手冊"), ("skills_system/rmf_dispatch/SKILLS.md", "領域說明"), ("prompts/domain/", "給 AI 的字")],
    "execution": [("skills_system/tools/", "技能說明"), ("skills_system/repo_analysis/", "技能檔"), ("skills_system/rmf_dispatch/", "技能檔")],
    "verification": [("prompts/extract/", "提煉的字")],
    "background": [("skills_system/rmf_dispatch/FLOWS.md", "等哪一步"), ("skills_system/rmf_dispatch/rmf.service.json", "定期檢查看什麼"),
                   ("skills_system/rmf_dispatch/HANDBOOK.md", "第一部分：排查（handbook_check）")],
    "records": [("prompts/summary/", "摘要的字")],
    "common": [],
}
# 先看的那一支（表上粗體）：出了問題多半從它看起
MODULE_FIRST = {"interface": "web_app/flows.py", "retrieval": "agent_core/retrieval/lookup.py", "main_session": "agent_core/main_session/gate.py",
                "domain_session": "agent_core/domain_session/domain_session.py", "execution": "agent_core/execution/dispatch.py",
                "verification": "agent_core/verification/report_checks.py", "background": "agent_core/background/tracking.py",
                "records": "agent_core/records/archive.py", "common": "agent_core/common/config.py"}
# 模組之間誰叫誰：照 import 算；由上往下＝叫的比被叫的高（介面 → 主 session／背景監看 → 領域 session → 技能 → 檢索、核對）；紀錄與記憶、設定與共用誰都可以叫
MODULE_RANK = {"interface": 0, "main_session": 1, "background": 1, "domain_session": 2, "execution": 3, "retrieval": 4, "verification": 4}
MODULE_FREE = ("records", "common")
HELPERS = ("skills_system/scripts/_results_common.py", "skills_system/scripts/_path_common.py")   # 技能的腳本也用的小工具（腳本另外跑，放在 scripts/）
BOOKS = ("agent_core/domain_session/handbook.py", "agent_core/domain_session/playbook.py", "agent_core/execution/composite.py")   # 讀手冊與技能清單的


def module_of(rel):
    """一支程式屬於哪一個模組（資料夾的名字）；不是 harness 的程式回 None。網頁算介面；技能的腳本與看圖算技能。"""
    parts = rel.split("/")
    if parts[0] == "agent_core":
        return parts[1] if len(parts) == 3 else "common" if rel == "agent_core/__init__.py" else None
    if parts[0] == "web_app" and len(parts) == 2 or rel in ("web_console.py", "Agent_Runner.py"):
        return "interface"
    if rel.startswith("skills_system/scripts/") and len(parts) == 3 or parts[0] == "vision" and len(parts) == 2:
        return "execution"
    return None


def module_edges():
    """模組之間的 import 一條一條（同一對檔案算一條）→ {"down": 由上往下的條數, "up": [(從, 到, 檔案:行, 被叫的檔案)]}。"""
    files = [os.path.relpath(f, P) for pat in ("agent_core/*.py", "agent_core/*/*.py", "web_app/*.py", "skills_system/scripts/*.py", "vision/*.py", "*.py")
             for f in glob.glob(os.path.join(P, pat))]
    mod = {f: module_of(f) for f in files if module_of(f)}
    pairs = {}
    for f, m in mod.items():
        pkg = os.path.dirname(f).split("/")
        for n in ast.walk(ast.parse(read(f))):
            tgt = []
            if isinstance(n, ast.ImportFrom):
                base = (n.module or "").split(".") if n.module else []
                if n.level:
                    base = pkg[:len(pkg) - (n.level - 1)] + base
                for a in n.names:
                    tgt += [c for c in ("/".join(base + [a.name]) + ".py", "/".join(base) + ".py") if c in mod][:1]
            elif isinstance(n, ast.Import):
                tgt += [a.name.replace(".", "/") + ".py" for a in n.names if a.name.replace(".", "/") + ".py" in mod]
            for c in tgt:
                if mod[c] != m and mod[c] not in MODULE_FREE:
                    pairs.setdefault((f, c), (m, mod[c], n.lineno))
    up = sorted((m, mc, f"{f}:{ln}", c) for (f, c), (m, mc, ln) in pairs.items() if m in MODULE_FREE or MODULE_RANK[mc] <= MODULE_RANK[m])
    return {"total": len(pairs), "down": len(pairs) - len(up), "up": up,
            "helpers": sum(c in HELPERS for *_, c in up), "books": sum(c in BOOKS for *_, c in up)}


def frame():
    """九個模組：名稱、像機器人的哪一塊、做什麼照 agent_core/<資料夾>/__init__.py 的那一句（「名稱（像機器人的X）：做什麼」，寫錯就停）；
    程式照資料夾現在的檔案；內容照 MODULE_CONTENT（每一份都要在）；模組之間誰叫誰照 import 現算；三個拆出來的檔照現在的行數。"""
    dirs = sorted(d for d in os.listdir(os.path.join(P, "agent_core")) if os.path.isdir(os.path.join(P, "agent_core", d)) and d != "__pycache__")
    assert sorted(MODULE_DIRS) == dirs, f"agent_core/ 的資料夾變了：{dirs}"
    mods = []
    for d in MODULE_DIRS:
        doc = ast.get_docstring(ast.parse(read(f"agent_core/{d}/__init__.py"))) or ""
        m = re.match(r"([^（\n]+)（像機器人的([^）\n]+)）：(.+)", doc, re.S)
        assert m, f"agent_core/{d}/__init__.py 的第一句要寫成「名稱（像機器人的X）：做什麼」"
        say = re.sub(r"（[^）]*）", "", " ".join(m.group(3).split()).split("。")[0]) + "。"
        code = sorted(os.path.basename(f)[:-3] for f in glob.glob(os.path.join(P, "agent_core", d, "*.py")) if not f.endswith("__init__.py"))
        extra = []
        if d == "interface":
            extra = [("web_app/", sorted(os.path.basename(f)[:-3] for f in glob.glob(os.path.join(P, "web_app", "*.py")) if not f.endswith("__init__.py")) + ["static/index.html"])]
        if d == "execution":
            extra = [("skills_system/scripts/", [f"{len(glob.glob(os.path.join(SK, 'scripts', '*_cmd.py')))} 個技能的腳本"]), ("vision/", ["看圖（凍結）"])]
        for path, _ in MODULE_CONTENT[d]:
            assert os.path.exists(os.path.join(P, path)), f"{path} 不在了：deck_data.py 的 MODULE_CONTENT 要跟著改"
        first = MODULE_FIRST[d]
        assert os.path.exists(os.path.join(P, first)), first
        mods.append({"dir": d, "name": m.group(1).strip(), "robot": m.group(2), "say": say, "code": code, "extra": extra, "first": first,
                     "content": MODULE_CONTENT[d], "lines": sum(read(os.path.relpath(f, P)).count("\n") for f in glob.glob(os.path.join(P, "agent_core", d, "*.py")))})
    splits = [{"to": t, "from": f, "lines": read(t).count("\n"), "left": read(f).count("\n"), "what": w} for t, f, w in (
        ("agent_core/retrieval/walker.py", "agent_core/background/tracking.py", "照流程卡走到哪（問的時候與背景等的時候同一份走法）"),
        ("agent_core/retrieval/lookup.py", "agent_core/main_session/gate.py", "AI 看到之前先查名字、先前談過什麼"),
        ("agent_core/verification/report_checks.py", "agent_core/domain_session/domain_session.py", "回報的核對：出處、號碼、名字"))]
    logs = {"roster": ref("agent_core/retrieval/lookup.py", 'job["roster"] = '), "decision": ref("agent_core/main_session/gate.py", '"decision": {k: v'),
            "book": ref("agent_core/domain_session/domain_session.py", 'book = job["book"] = '), "problems": ref("agent_core/domain_session/domain_session.py", 'p["problems"] = '),
            "archive": ref("agent_core/records/archive.py", "def _archive_tool_result")}
    return {"modules": mods, "edges": module_edges(), "splits": splits, "logs": logs, "check": ref("evals/integrity/selftest.py", "def module_problems"),
            "n_code": sum(len(m["code"]) for m in mods)}


# ---------------------------------------------------------------- 第 0 章：通用的五步（使用者 2026-12-22 第四十八、四十九次：框架討論紀錄〈領域手冊〉）
def asks():
    """領域手冊第二部分「人問的事」的每一節：照現在的 HANDBOOK.md 讀（名稱、對象、查得到、做法、人會怎麼說）。寫錯的就停。"""
    d = orchestrator.load_registry(SK, os.path.join(SK, "tools"))["domains"]["rmf_dispatch"]
    assert d["asks"] and not d["ask_problems"], d["ask_problems"]
    raw = read("skills_system/rmf_dispatch/HANDBOOK.md").split("# 第二部分", 1)[1]
    rows = []
    for a in d["asks"]:
        part = raw.split(f"\n## {a['name']}\n", 1)[1].split("\n## ", 1)[0]
        got = dict(re.findall(r"^- ([^：\n]+)：(.+)$", part, re.M))
        rows.append({"title": a["name"], "of": got["對象"], "got": got.get("查得到", ""), "says": got["人會怎麼說"].split("；")[:3],
                     "does": got.get("做法") or "直接說做不到：" + got["做不到"], "open": bool(a["open"]), "cannot": bool(a["cannot"])})
    return rows


def five():
    """通用的框架那幾張：數字照現在的文件算；每一格說的事在程式裡找得到那一行（找不到就停），領域資料夾的檔案都要在。"""
    from agent_core.common.config import DOMAIN_STEPS_MAX, FLOWS_NAME, HANDBOOK_NAME, MAP_NAME
    from skills_system.scripts import _api_common
    dom = os.path.join(SK, "rmf_dispatch")
    conv, bad = gate.parse(read("skills_system/conversation/HANDBOOK.md"), "conversation/HANDBOOK.md")
    cmap, bad2 = convmap.parse(read("skills_system/conversation/MAP.md"), "conversation/MAP.md")
    books, bad3 = playbook.load(SK)
    maps, bad4 = datamap.load(SK)
    flows, bad5 = flowcards.load(SK)
    assert not (bad or bad2 or bad3 or bad4 or bad5), (bad, bad2, bad3, bad4, bad5)
    service = next(p for p in _api_common.service_files().values() if os.path.dirname(p) == dom)
    for name in ("SKILLS.md", HANDBOOK_NAME, MAP_NAME, FLOWS_NAME, "dictionary.json"):
        assert os.path.exists(os.path.join(dom, name)), name
    return {"kinds": [k["name"] for k in conv["kinds"]], "drawers": [s["name"] for s in cmap["sections"]], "books": [b["title"] for b in books],
            "maps": sum(len(ns) for _, ns in maps), "flows": len(flows), "events": len(json.load(open(os.path.join(dom, "dictionary.json"), encoding="utf-8"))["events"]),
            "tools": len(glob.glob(os.path.join(SK, "tools", "*.md"))), "scripts": len(glob.glob(os.path.join(SK, "scripts", "*_cmd.py"))),
            "domains": len(orchestrator.load_registry(SK, os.path.join(SK, "tools"))["domains"]), "steps": DOMAIN_STEPS_MAX,
            "names": {"handbook": HANDBOOK_NAME, "map": MAP_NAME, "flows": FLOWS_NAME, "service": os.path.basename(service)}, "asks": asks(),
            "refs": {"main": ref("agent_core/main_session/gate.py", "def start_turn"), "roster": ref("agent_core/retrieval/lookup.py", "def _gate_look"),
                     "domain": ref("agent_core/domain_session/domain_session.py", "class DomainSession"), "book": ref("agent_core/domain_session/domain_session.py", "def _book("),
                     "match": ref("agent_core/domain_session/playbook.py", "def matches"), "run": ref("agent_core/domain_session/playbook.py", "def run_book"),
                     "changes": ref("agent_core/retrieval/datamap.py", "def changes"), "status": ref("agent_core/retrieval/status.py", "def ask")}}


def standard():
    """標準框架那一張（框架討論紀錄第一百一十七次：每個資料夾一樣的格子、每一支技能都有骨架與參數表）：照現在的檔案算每個資料夾的每一格——
    技能清單有沒有、〈做法〉還在不在，手冊、知識拓樸有沒有，技能有骨架的幾支／全部幾支（還沒換成技能檔的一般技能也算進全部）。
    主 session 的資料夾還沒有自己的技能清單：它的技能照 DOMAIN.md 的〈共用的工具〉〈主 session 自己的工具〉與總索引裡不歸任何領域的算
    （列目錄、找檔案歸找檔案、讀程式；共用的那三支歸主 session）。統一的每一步改了檔案，重產這一張就跟著變。"""
    from agent_core.common.config import CONVERSATION_DIRNAME, HANDBOOK_NAME, MAP_NAME
    reg = orchestrator.load_registry(SK, os.path.join(SK, "tools"))
    indexed = re.findall(r"^- \[([A-Za-z0-9_]+)\]\(tools/", read("skills_system/SKILLS.md"), re.M)
    in_domain = {t for d in reg["domains"].values() for t in d["tools"]}
    mine = list(reg["shared"]) + [t for t in reg["own"] + indexed if t not in in_domain and t not in reg["shared"]]
    conv = os.path.join(SK, CONVERSATION_DIRNAME)
    conv_skills = [f for f in glob.glob(os.path.join(conv, "*.md")) if re.search(r"^type:\s*Skill\s*$", read(os.path.relpath(f, P)), re.M)]

    def row(label, folder, skeleton, tools, practice):
        path = os.path.join(SK, folder)
        return {"label": label, "folder": folder, "listed": os.path.exists(os.path.join(path, "SKILLS.md")), "practice": practice,
                "handbook": os.path.exists(os.path.join(path, HANDBOOK_NAME)), "map": os.path.exists(os.path.join(path, MAP_NAME)),
                "skeleton": skeleton, "total": skeleton + len(dict.fromkeys(tools))}
    return [row("主 session", CONVERSATION_DIRNAME, len(conv_skills), mine, False)] + [
        row(composite.domain_label(d), name, len(d["skills"]), [t for t in d["tools"] if t not in reg["shared"] and t not in d["skills"]], bool(d.get("practice")))
        for name, d in reg["domains"].items()]


def anchors(dirs):
    """錨點那一張：題目照現在的 evals/anchors/（每一節、每一種幾題，另外挑一節給人看題目長什麼樣）；量到的照結果目錄（evals/chat/run.py --suite anchors，一個模型一個）的
    runs.jsonl 算——每一節對幾次、一句幾秒（中位數）、兩個模型每一次都對的有幾題。沒給結果目錄就只有題目。
    held 是算過不過的那一把尺（接續開發說明 4.5）：守住的（沒有在練）、答案在預設啟用的領域裡的（問別的領域的只觀察）。"""
    from evals.anchors import table
    from evals.chat import scenarios
    got = scenarios.anchors()["rmf_dispatch"]
    assert not got["problems"], got["problems"]
    cases, runs = got["cases"], {}
    on = set(orchestrator.on_names(orchestrator.load_registry(SK, os.path.join(SK, "tools")), ""))
    held = [c for c in cases if not any(m != table.KEPT_OUT for m in c["marks"]) and set(c["domains"]) <= on]
    for d in dirs:
        for line in open(os.path.join(d, "runs.jsonl"), encoding="utf-8"):
            r = json.loads(line)
            runs.setdefault(r["model"], {}).setdefault(r["scenario"], []).append((bool(r.get("passed")), r["turns"][-1]["seconds"] if r.get("turns") else None))
    for m, by in runs.items():
        assert set(by) == {c["id"] for c in cases}, (m, sorted({c["id"] for c in cases} ^ set(by))[:5])
    score = lambda m, cs: (sum(ok for c in cs for ok, _ in runs[m][c["id"]]), sum(len(runs[m][c["id"]]) for c in cs))
    rows = [{"title": t.split(" ", 1), "kinds": [sum(c["kind"] == k for c in mine) for k in table.KINDS], "scores": [score(m, mine) for m in runs]}
            for t in dict.fromkeys(c["title"] for c in cases) for mine in [[c for c in cases if c["title"] == t]]]
    return {"kinds": list(table.KINDS), "rows": rows, "total": len(cases), "models": list(runs), "scores": [score(m, cases) for m in runs],
            "held": len(held), "watch": sum(not set(c["domains"]) <= on for c in cases), "held_scores": [score(m, held) for m in runs],
            "secs": [statistics.median(s for by in runs[m].values() for _, s in by if s) for m in runs], "runs": max((len(v) for by in runs.values() for v in by.values()), default=0),
            "solid": sum(all(ok for by in runs.values() for ok, _ in by[c["id"]]) for c in cases) if runs else None, "practice": sum(any(m != table.KEPT_OUT for m in c["marks"]) for c in cases),
            "sample": [{"kind": k, "said": next(c["said"] for c in cases if c["section"] == "RMF-Q5" and c["kind"] == k)} for k in table.KINDS]}


# ---------------------------------------------------------------- 第 0 章：每一塊做什麼、在哪裡
def parts():
    """一塊一列：名稱、做什麼（一句）、誰判斷、程式（檔案:行號）、讀的資料；在哪一個模組照程式的位置算（mods）。
    推來的事件監看、推來的一件交給 AI 那兩列 2026-12-27 跟著收起來（git 5a259be）。"""
    R = ref
    out = [
        {"name": "網頁", "lane": "人", "who": "程式", "what": "左邊對話、右邊執行過程，另外三頁是記住的事、模型與系統參數；輸入框旁的「記住」做成一張卡、按「存」才存；一次處理一句（一把鎖），按「中止」就停；追蹤與提醒另外每秒讀；「/」開頭的程式直接叫技能",
         "refs": [(R("web_app/server.py", "/api/send"), "收一句"), (R("web_app/flows.py", "def run_turn"), "跑一回合"),
                  (R("web_app/flows.py", "def direct_turn"), "「/」直接叫")],
         "data": []},
        {"name": "第一關", "lane": "前景", "who": "程式＋AI", "what": "人說的每一句先過：程式先接確定的（「/」、按鈕、在等「對嗎？」時打的對／不對——不是手冊的字由對不對站另外問 AI）；"
                                                              "其他的先查句子裡的名字在各領域的名單（車、站、工作包）上是什麼，寫一行接在那一句後面，再由主 session 在同一段對話裡的第一次回覆從對話手冊的清單挑一種，"
                                                              "程式照那一種做（直接回、問先前的、自己做、交辦、列按鈕）；程式已經知道不是的做法、跟這一句無關的領域，不給它挑；"
                                                              "問先前的：程式照「要看」載入對話知識拓樸那幾節，名字在存過的結果的內容裡就打開那一筆，其他的在同一段對話裡照那幾行答、程式核對出處；"
                                                              "挑不出來、只有一個領域有這個名字就交給它；領域的事與自己做都挑了，先交辦、報告回來再自己做",
         "refs": [(R("agent_core/main_session/gate.py", "def start_turn"), "一句進來"), (R("agent_core/main_session/gate.py", "def options"), "照手冊列清單"),
                  (R("agent_core/main_session/gate.py", "def _gate_first"), "第一次回覆"), (R("agent_core/main_session/gate.py", "def decide"), "照挑的決定"),
                  (R("agent_core/main_session/gate.py", "def _gate_recall"), "問先前的"), (R("agent_core/main_session/gate.py", "def settle"), "照結果決定"),
                  (R("agent_core/retrieval/lookup.py", "def _gate_look"), "先查名字"), (R("agent_core/main_session/gate.py", "def _gate_known"), "問人之前再看名單")],
         "data": ["skills_system/conversation/HANDBOOK.md", "skills_system/conversation/MAP.md", "prompts/harness/gate.md"]},
        {"name": "主對話（主 session）", "lane": "前景", "who": "AI", "what": "管對話與存檔回想：第一次回覆能用就是回覆；打開存過的結果（問先前的答案在那一筆裡面）；交辦的報告回來依報告回答",
         "refs": [(R("agent_core/main_session/prompt.py", "def get_system_prompt"), "組 system prompt"), (R("agent_core/main_session/prompt.py", "def build_state_tail"), "動態區"),
                  (R("agent_core/main_session/conversation.py", "def ask_ai"), "叫模型")],
         "data": ["prompts/AGENT.md"]},
        {"name": "交辦", "lane": "前景", "who": "程式", "what": "交辦單第一次由程式寫（要做什麼＝第一次回覆寫的 goal，名字核對過、沒過照原話；每一句原話一項）；主對話只帶沒答到的再交辦；核對原話，開領域 session",
         "refs": [(R("agent_core/main_session/gate.py", "def task_of"), "照欄位寫"), (R("agent_core/main_session/orchestrator.py", "def run_task"), "交辦")],
         "data": ["skills_system/DOMAIN.md"]},
        {"name": "領域 session", "lane": "前景", "who": "程式＋AI", "what": "先照這個領域的手冊：AI 挑一節 → 程式照那一節做 → AI 寫一兩句、程式核對。手冊沒有的（或照做沒拿到）才讓 AI 選技能、填參數、看結果再決定；每一步全部存檔",
         "refs": [(R("agent_core/domain_session/domain_session.py", "def _book("), "照手冊做"), (R("agent_core/domain_session/handbook.py", "def plan"), "手冊的做法填上名字"),
                  (R("agent_core/domain_session/domain_session.py", "class DomainSession"), "領域 session"), (R("agent_core/main_session/prompt.py", "def build_domain_tail"), "自己的動態區：容器、ROS 2")],
         "data": ["skills_system/<領域>/HANDBOOK.md", "skills_system/<領域>/SKILLS.md", "prompts/domain/handbook.md", "prompts/domain/session.md"]},
        {"name": "技能", "lane": "前景", "who": "程式", "what": "照規格執行腳本（第一行 [PASS]／[ERROR]）；會改狀態的先過確認關卡；人打「/技能名 參數」的照規格讀參數、直接執行（不叫 AI）",
         "refs": [(R("agent_core/execution/dispatch.py", "def run_tool"), "執行"), (R("agent_core/execution/guard.py", "def guard_check"), "確認關卡"),
                  (R("agent_core/execution/direct.py", "def run_direct"), "「/」直接叫")],
         "data": ["skills_system/tools/*.md", "skills_system/<領域>/<技能>.md（自己帶腳本的）", "skills_system/scripts/"]},
        {"name": "問車在哪、工作走到哪", "lane": "前景", "who": "程式", "what": "技能 status_check：參數只有服務與人說的名字，是車、每一台、還是工作包由程式對；車寫一句在哪，工作包照流程卡走到現在；"
                                                                      "開頭寫資料是幾點的，不用先追蹤",
         "refs": [(R("agent_core/retrieval/status.py", "def ask"), "看名字決定"), (R("agent_core/retrieval/places.py", "def describe"), "車在哪的一句"), (R("agent_core/retrieval/walker.py", "def find"), "對名字")],
         "data": ["skills_system/rmf_dispatch/rmf.service.json", "skills_system/rmf_dispatch/FLOWS.md"]},
        {"name": "提煉", "lane": "前景", "who": "AI", "what": "結果太長時分段摘重點；事實由程式核對過才收",
         "refs": [(R("agent_core/verification/extract.py", "class Extraction"), "分段、核對")], "data": ["prompts/extract/"]},
        {"name": "回報與核對", "lane": "前景", "who": "程式", "what": "每一項的回答要有出處，程式照存檔核對；對不上交回修一次",
         "refs": [(R("agent_core/verification/answers.py", "def rows_from_archives"), "照收據讀那一行"), (R("agent_core/verification/turn_guard.py", "def reply_check"), "沒做卻說做了"),
                  (R("agent_core/verification/turn_guard.py", "def own_check"), "要寫的檔案寫了沒")],
         "data": []},
        {"name": "存檔與回憶", "lane": "存檔", "who": "程式", "what": "每一次結果存成 #編號（有收據另存）、每一件工作存一個資料夾；對話太長壓縮成摘要，之後照 #編號讀回",
         "refs": [(R("agent_core/records/archive.py", "def _archive_tool_result"), "#編號"), (R("agent_core/records/jobstore.py", "class JobStore"), "工作的資料夾"),
                  (R("agent_core/records/compression.py", "def summarize_messages"), "壓縮")],
         "data": ["logs/"]},
        {"name": "一句話一份", "lane": "存檔", "who": "程式", "what": "人說的每一句，從第一關到最後的回覆串成一行；網頁的 👍／👎 記在同一個編號；有問題的整包過程另外留一份、不刪；之後整理經驗從這裡讀",
         "refs": [(R("agent_core/records/cases.py", "def case_end"), "記一行"), (R("agent_core/records/cases.py", "def case_feedback"), "👍／👎")],
         "data": ["logs/cases/"]},
        {"name": "追蹤", "lane": "背景", "who": "程式", "what": "技能 track：照流程卡一步一步等一個工作包，每秒讀事件資料庫，進度一直更新，做完、出事另外說；主 session 只看目錄（在追的幾行），領域 session 看得到現在在追的",
         "refs": [(R("agent_core/background/tracking.py", "class Board"), "一組追蹤"), (R("agent_core/retrieval/flowcards.py", "def walk"), "照卡走"),
                  (R("agent_core/retrieval/eventdb.py", "def after"), "照編號讀"), (R("agent_core/background/track.py", "def status_lines"), "背景現況")],
         "data": ["skills_system/rmf_dispatch/FLOWS.md", "skills_system/rmf_dispatch/rmf.service.json"]},
        {"name": "狀態記憶", "lane": "背景", "who": "程式", "what": "追的時候每秒記住每一台車最新的一句（在哪、往哪）與那份資料是幾點的",
         "refs": [(R("agent_core/retrieval/livestate.py", "class Memory"), "記住"), (R("agent_core/retrieval/places.py", "def describe"), "寫成一句")],
         "data": ["skills_system/rmf_dispatch/rmf.service.json"]},
        {"name": "提醒", "lane": "背景", "who": "程式＋AI", "what": "技能 remind：照卡列可以等的時機，跟定期檢查可以盯的條件一起列（一個入口）；用說的：程式先對按鈕上的字，對不出來才叫 AI 從列的挑；問「對嗎？」，按了才等（挑到條件的才加進定期檢查），還沒按時程式在回覆後面補一句",
         "refs": [(R("agent_core/background/tracking.py", "def narrow"), "程式先對"), (R("agent_core/background/hear.py", "def pick"), "AI 挑")],
         "data": ["skills_system/rmf_dispatch/FLOWS.md", "prompts/harness/hear.md"]},
        {"name": "定期檢查", "lane": "背景", "who": "程式", "what": "每隔幾秒讀系統自己的清單（調度系統的「要人處理的」，寫在讀法檔），跟上一次比，有新的、解除的才說；你加的（某個東西的現況、太久沒動、記了某一種事件；用點的或用說的加）照條件說；說到的工作包寫名字（自己照工作包清單學）",
         "refs": [(R("agent_core/background/checks.py", "class Checks"), "一個領域的定期檢查"), (R("agent_core/background/checks.py", "def _look"), "跟上一次比"),
                  (R("agent_core/background/checks.py", "def _look_mine"), "你加的"), (R("agent_core/background/track.py", "def check_state"), "網頁每 2 秒讀")],
         "data": ["skills_system/rmf_dispatch/rmf.service.json"]},
    ]
    names = {d: ast.get_docstring(ast.parse(read(f"agent_core/{d}/__init__.py"))).split("（", 1)[0] for d in MODULE_DIRS}
    for p in out:      # 在哪一個模組：照程式的位置（第 0 章〈系統框架〉）
        p["mods"] = list(dict.fromkeys(names[m] for m in (module_of(r.rsplit(":", 1)[0]) for r, _ in p["refs"]) if m))
    return out


def ai_calls():
    """harness 叫 AI 的每一個地方：什麼時候（由程式判）、給它看什麼、它只能回什麼、程式怎麼收（推來的事件那兩個 2026-12-27 收起來）。"""
    R = ref
    return [
        {"where": "對不對站", "when": "網頁在等「對嗎？」（設提醒的那一張），人打的整句不是對話手冊〈回「對嗎？」〉的字（第一百一十一次）；叫不到模型時不叫",
         "sees": "prompts/harness/agree.md：三種各是什麼（對、不對、說了別的）＋系統問的那一句＋人回的那一句；不帶對話",
         "reply": "reason（一句）、kind（三種挑一種）",
         "check": "kind 要是三種之一；對跟按了「對」一樣（不再叫 AI、不進對話）；不對、說了別的整張取消，系統在對話裡寫一句，這一句照平常處理；判不出來卡片留著、照第一關",
         "refs": [R("agent_core/common/choose.py", "def one"), R("agent_core/main_session/agree.py", "def judge")]},
        {"where": "句型站", "when": "人說了一句（「/」、按鈕、在等「對嗎？」時回的對／不對以外），第一關之前另外叫一次（第一百零八次）；叫不到模型時不叫",
         "sees": "prompts/harness/mood.md：五種各是什麼（在問、現在就做、之後叫我、不要、告訴）＋現在幾點＋人說的那一句；不帶對話、不帶查到的",
         "reply": "reason（一句）、kind（五種挑一種）",
         "check": "kind 要是五種之一，不是或叫不到就當成判不出來、不照句型擋；在問＋說到名字 → 不准直接回；在問、不要 → 手冊要它做事的字不算，其他的（告訴、判不出來也是）都算",
         "refs": [R("agent_core/common/schemas.py", "def kind_schema"), R("agent_core/main_session/mood.py", "def judge")]},
        {"where": "第一關", "when": "人說了一句（「/」、按鈕、在等「對嗎？」時打的對／不對以外）：主 session 這一句的第一次回覆",
         "sees": "主 session 的整段對話＋這一句＋系統先查到的（句子裡的名字是什麼，一個一行；先前已經有的不寫）；system prompt 多對話手冊的清單（第一關的每一種一行、領域的事每個領域一行）；動態區有目錄（對話知識拓樸每一節現在有幾行，不給內容）",
         "reply": "reason、pick（清單上的編號，一個或兩個），後面照舊 thought、reply、action（交辦只寫 goal）",
         "check": "編號不在清單上在同一段對話裡再問一次，還是不行列按鈕；程式照 pick 做、不照 reply 說的；交辦的 goal 核對名字（人說的沒掉、沒有編的），沒過照原話",
         "refs": [R("agent_core/common/schemas.py", "def first_schema"), R("agent_core/main_session/gate.py", "def _gate_first")]},
        {"where": "照先前的答", "when": "第一關挑了問先前的，程式照手冊的「要看」載入的那幾節有東西、人說的名字都在那幾行裡",
         "sees": "同一段對話裡再問一次：prompts/harness/gate.md 的 recall_ask＋程式載入的那幾行（一行一個編號）",
         "reply": "reason、written（照抄一個：有寫到、沒寫到）、lines（答案在哪幾行）、answer",
         "check": "written 要照抄名稱、編號要是載入的、有答案一定要有行、人問的名字要在照的那幾行裡，不對再問一次；挑了沒寫到程式照沒寫到做（引的行、寫的答案不用）；照的是存過的結果一律交給主對話打開，別的節答到了程式直接回，"
                  "沒寫到列按鈕附理由。名字不在那幾行：程式先翻存過的結果的內容，都找到了直接打開那一筆（不問這一次），哪裡都沒有交回重挑一次（附上名單查到的）",
         "refs": [R("agent_core/common/schemas.py", "def recall_schema"), R("agent_core/main_session/gate.py", "def _gate_recall")]},
        {"where": "主對話", "when": "第一次回覆不能直接用、問先前的要打開存過的結果、工具或交辦的結果回來",
         "sees": "prompts/AGENT.md＋程式組的幾節（技能索引、交辦、對話手冊的清單）＋之前的對話（含第一次回覆、「/」直接叫的結果）＋動態區（工作目錄、目錄、要打開的那幾筆）",
         "reply": "thought、reply、answers、action（交辦或技能）", "check": "原話、出處、沒做卻說做了；對不上交回一次",
         "refs": [R("agent_core/common/schemas.py", "def agent_reply_schema"), R("agent_core/verification/turn_guard.py", "def reply_check")]},
        {"where": "記住（按鈕；另外叫一次）", "when": "人按輸入框旁的「記住」（命令列「/記住 <一段話>」）；叫不到模型時不叫，原話直接當要記的事",
         "sees": "另外叫一次（不帶主 session 的對話與 system prompt）：prompts/harness/memory.md＋原始紀錄從頭到尾（連 AI 的回答；一句一個編號，放不下取最近的）＋人寫的那一段（一字不改）",
         "reply": "what（一句要記的事）、lines（指的是哪幾句的編號，沒有就填 []）",
         "check": "編號要是列的、what 不能空，不對再問一次；沒指著對話（[]）存原話；引用照編號抄、名單查說到的東西；名字多了或掉了 → 改存原話、卡片寫為什麼；按「存」才存、勾了才取代",
         "refs": [R("agent_core/common/schemas.py", "def memory_schema"), R("agent_core/main_session/remember.py", "def memory_draft")]},
        {"where": "挑手冊的一節", "when": "交給的領域有手冊〈人問的事〉",
         "sees": "prompts/domain/handbook.md＋人的原話＋先查到的名字是什麼＋手冊的目錄（只列跟這幾個名字有關的節；每一節一行：對象、查得到什麼、例子）",
         "reply": "thought、picks（每一項：問的是哪一個東西、是目錄的哪一行，或「手冊沒有」）",
         "check": "編號只能是目錄上的；問的東西要是那一節管的；漏了一項再問一次。挑「手冊沒有」就改走下面的領域 session",
         "refs": [R("agent_core/common/schemas.py", "def handbook_pick_schema"), R("agent_core/domain_session/domain_session.py", "def _book_pick")]},
        {"where": "照結果寫一兩句", "when": "程式照那一節做完了", "sees": "prompts/domain/handbook.md＋系統查到的原文＋人問的那一項", "reply": "answers：一份結果一筆，一兩句",
         "check": "號碼、名字、時間要在結果裡，不對交回重寫一次；還是不對就只給人看原文",
         "refs": [R("agent_core/common/schemas.py", "def handbook_answer_schema"), R("agent_core/domain_session/domain_session.py", "def _book_answer")]},
        {"where": "領域 session（自己查）", "when": "手冊沒有的、手冊寫「自己查」的、照手冊做沒拿到的：每一步", "sees": "prompts/domain/session.md＋領域與技能清單＋任務＋到目前的經過＋自己的動態區（工作目錄、容器、ROS 2 Workspace；選的領域有背景技能時多現在在背景追的；沒有主 session 的目錄）",
         "reply": "選領域／選技能與參數／回報（三種狀態，程式決定這一步能選哪幾種）", "check": "參數照規格、回報的出處照存檔與收據",
         "refs": [R("agent_core/common/schemas.py", "def domain_session_schema"), R("agent_core/domain_session/domain_session.py", "class DomainSession")]},
        {"where": "提煉", "when": "結果太長，放不進對話", "sees": "prompts/extract/worker.md、merger.md＋那一段原文＋要回答的問題",
         "reply": "事實（附哪一份、哪一行）、回答、還缺什麼", "check": "事實要在原文裡找得到，程式只列核對過的",
         "refs": [R("agent_core/verification/extract.py", "class Extraction")]},
        {"where": "壓縮", "when": "對話太長", "sees": "prompts/summary/rolling.md＋要壓縮的那一段", "reply": "摘要（原話另外存檔，查得回來）",
         "check": "原話與對話片段由程式存檔", "refs": [R("agent_core/records/compression.py", "def summarize_messages")]},
        {"where": "用說的設（提醒、定期檢查）", "when": "程式對不出是哪一個（在追的工作的時機、定期檢查的條件）", "sees": "prompts/harness/hear.md＋人說的話＋程式列的時機與條件",
         "reply": "reason、pick（只能是列的編號或「沒有」）", "check": "人按「對」才等、才加進定期檢查；回的不能用就照實說、列按鈕",
         "refs": [R("agent_core/common/schemas.py", "def hear_schema"), R("agent_core/background/hear.py", "def pick")]},
        {"where": "低階執行器的修正", "when": "有骨架的技能裡一個工具參數錯或逾時", "sees": "prompts/edg/fix.md＋規格、參數、錯誤",
         "reply": "只改字面的參數（修不好就說修不好）", "check": "照規格再檢查一次", "refs": [R("agent_core/execution/edg.py", "class ModelFixer")]},
    ]


# ---------------------------------------------------------------- 第 4 章：資料（程式以外的文件）
def data_items(run, ask=""):
    R = ref
    maps, map_bad = datamap.parse(read("skills_system/rmf_dispatch/MAP.md"), "rmf_dispatch.md")
    flows, flow_bad = flowcards.parse(read("skills_system/rmf_dispatch/FLOWS.md"), "rmf_dispatch.md")
    book = playbook.parse(read("skills_system/rmf_dispatch/HANDBOOK.md"), "rmf_dispatch.md")
    sections = book[0] if isinstance(book, tuple) else book
    dic = json.loads(read("skills_system/rmf_dispatch/dictionary.json"))
    reg = orchestrator.load_registry(SK, os.path.join(SK, "tools"))
    assert reg["domains"] and not reg["problems"], reg["problems"]
    assert not map_bad and not flow_bad, (map_bad, flow_bad)
    car = find_line("skills_system/rmf_dispatch/MAP.md", "## 車")
    pkg = find_line("skills_system/rmf_dispatch/FLOWS.md", "## 工作包")
    stuck = find_line("skills_system/rmf_dispatch/HANDBOOK.md", "## 停住：沒有前進")
    nxt = find_line("skills_system/rmf_dispatch/HANDBOOK.md", "## ", after=stuck)
    dom = find_line("skills_system/DOMAIN.md", "## 領域")
    kits = find_line("skills_system/rmf_dispatch/SKILLS.md", "## 複合技能")      # 第 3a 步起調度系統沒有〈做法〉：技能清單只列技能檔
    ev = dic["events"]["RSM_STATION_ARRIVED"]
    rel = sum(len(n["relations"]) for n in maps)
    conv, conv_bad = gate.parse(read("skills_system/conversation/HANDBOOK.md"), "conversation/HANDBOOK.md")
    assert not conv_bad, conv_bad
    c_conf = find_line("skills_system/conversation/HANDBOOK.md", "## 回「對嗎？」")
    c_chat = find_line("skills_system/conversation/HANDBOOK.md", "## 一般對話")
    c_task = find_line("skills_system/conversation/HANDBOOK.md", "## 領域的事")
    c_recall = find_line("skills_system/conversation/HANDBOOK.md", "## 問先前的")
    cmap, cmap_bad = convmap.parse(read("skills_system/conversation/MAP.md"), "conversation/MAP.md")
    assert not cmap_bad, cmap_bad
    m_saved = find_line("skills_system/conversation/MAP.md", "## 存過的結果")
    m_track = find_line("skills_system/conversation/MAP.md", "## 在追的")
    m_note = find_line("skills_system/conversation/MAP.md", "## 通知")
    items = [
        {"key": "conv", "title": "對話手冊（主 session 的第一關）", "path": "skills_system/conversation/HANDBOOK.md",
         "what": "人說的一句是哪一種事、程式接著怎麼做：程式自己判的一種（回「對嗎？」）、第一關給 AI 挑的幾種、程式判出來的非預期幾種；不寫任何系統的名字",
         "who": [(R("agent_core/main_session/gate.py", "def load"), "讀、寫錯的指出哪一節"), (R("agent_core/main_session/gate.py", "def options"), "照它列第一關的清單"),
                 (R("agent_core/main_session/gate.py", "def yes_no"), "打的對／不對")],
         "grow": "多一種事＝多一節（做法只能是直接回、照地圖回、自己做、交辦、列按鈕；照地圖回的寫「要看」拓樸的哪幾節）；領域那一項不寫名字，程式照領域的清單每個領域列一行",
         "facts": [f"第一關 {len(conv['kinds'])} 種：{'、'.join(k['name'] for k in conv['kinds'])}",
                   f"版本 {conv['version']}；對／不對的字 {len(conv['yes'])}＋{len(conv['no'])} 個（例：{conv['yes'][-1]}、{conv['no'][-1]}）"],
         "snips": [lines("skills_system/conversation/HANDBOOK.md", c_conf, c_conf + 5), lines("skills_system/conversation/HANDBOOK.md", c_recall, c_recall + 5),
                   lines("skills_system/conversation/HANDBOOK.md", c_task, c_task + 3)]},
        {"key": "convmap", "title": "對話知識拓樸（主 session 先前的東西）", "path": "skills_system/conversation/MAP.md",
         "what": "這段對話裡先前的東西有哪幾種、程式從哪裡讀、給 AI 看什麼、人會怎麼說、彼此的關係；主 session 只看它的目錄（每一節現在有幾行），"
                 "挑了問先前的，程式才照手冊的「要看」載入那幾節（一行一個編號），AI 只照那幾行答（名字在存過的結果的內容裡時程式請主 session 打開那一筆）",
         "who": [(R("agent_core/retrieval/convmap.py", "def parse"), "讀、寫錯的指出哪一節"), (R("agent_core/main_session/gate.py", "def index_lines"), "第一關的目錄"),
                 (R("agent_core/retrieval/convmap.py", "def numbered"), "照「要看」載入、一行一個編號"), (R("agent_core/retrieval/lookup.py", "def map_sources"), "每一個來源現在的每一行")],
         "grow": "多一種先前的東西＝多一節＋程式多讀一個來源（來源只能寫程式認得的幾個）；對話手冊的「要看」寫它的名字，程式核對連得到",
         "facts": [f"{len(cmap['sections'])} 節：{'、'.join(s['name'] for s in cmap['sections'])}", f"版本 {cmap['version']}；不寫任何系統的名字"],
         "snips": [lines("skills_system/conversation/MAP.md", m, m + 5) for m in (m_saved, m_track, m_note)]},
        {"key": "domain", "title": "領域清單與技能說明", "path": "skills_system/DOMAIN.md、<領域>/SKILLS.md、tools/<技能>.md 或 <領域>/<技能>.md",
         "what": "有哪些領域、每個領域管什麼（不包含什麼）、怎麼做、有哪些技能；每個技能的規格（怎麼用、參數、給程式看的欄位）",
         "who": [(R("agent_core/main_session/orchestrator.py", "def load_registry"), "主對話的「交辦」一節照它組"),
                 (R("agent_core/execution/composite.py", "def load_domain"), "領域 session 的技能清單照它組"),
                 (R("agent_core/execution/skill_spec.py", "def spec_path"), "技能的規格在哪一份：先 tools/，再領域資料夾")],
         "grow": "加一個領域＝在 DOMAIN.md 加一行、寫那個領域的 SKILLS.md 與技能規格；能派工了就刪掉「現在做不到的」那一行；程式都不用改",
         "facts": [f"現在 {len(reg['domains'])} 個領域：{'、'.join(composite.domain_label(d) for d in reg['domains'].values())}",
                   f"能直接用的技能（SKILLS.md 的索引）與領域的技能分開：主對話叫不到領域的技能（{len(reg['hidden'])} 個）"],
         "snips": [lines("skills_system/DOMAIN.md", dom, dom + 5), lines("skills_system/rmf_dispatch/SKILLS.md", 3, 6),
                   lines("skills_system/rmf_dispatch/SKILLS.md", kits, kits + 3)]},
        {"key": "service", "title": "讀法檔（一個系統一份）", "path": "skills_system/rmf_dispatch/rmf.service.json",
         "what": "怎麼讀這個系統：網頁的網址、有哪些查法、事件資料庫的哪一個 view 與欄位、車與點的欄位叫什麼、要追蹤哪一張卡",
         "who": [(R("skills_system/scripts/api_query_cmd.py", "skills_system/<領域>/<服務>.service.json"), "api_query 照它查"),
                 (R("agent_core/retrieval/eventdb.py", "def load"), "讀事件資料庫"), (R("agent_core/retrieval/walker.py", "def setup"), "追蹤照它建")],
         "grow": "接一套新的系統＝寫一份讀法檔；程式只有通用的讀、串、追",
         "facts": ["欄位的名字照系統自己的 API（不是我們取的）"],
         "snips": [lines("skills_system/rmf_dispatch/rmf.service.json", 1, 6),
                   lines("skills_system/rmf_dispatch/rmf.service.json", find_line("skills_system/rmf_dispatch/rmf.service.json", '"events_db"'),
                         find_line("skills_system/rmf_dispatch/rmf.service.json", '"window_h"'))]},
        {"key": "dictionary", "title": "事件字典", "path": "skills_system/rmf_dispatch/dictionary.json",
         "what": "每一種事件代碼是什麼意思、什麼時候記、帶哪些欄位、等級；從調度系統自己的參考表產生（不手寫）",
         "who": [(R("agent_core/retrieval/walker.py", "track.get(\"dictionary\")"), "追蹤照它寫事件的意思"),
                 (R("evals/integrity/selftest.py", "make_dictionary.py"), "完整性檢查核對它跟參考表一致")],
         "grow": "調度系統改了事件：重新產生（docs/調度系統文件/make_dictionary.py），不手改",
         "facts": [f"{len(dic['events'])} 種事件代碼", "例：RSM_STATION_ARRIVED（車到了一個站點）"],
         "snips": [{"path": "skills_system/rmf_dispatch/dictionary.json（events 的一筆）", "start": 0,
                    "lines": ['"RSM_STATION_ARRIVED": ' + json.dumps(ev, ensure_ascii=False, indent=1).replace("\n", "\n  ")]}]},
        {"key": "map", "title": "資料地圖（知識拓樸）", "path": "skills_system/rmf_dispatch/MAP.md",
         "what": "系統裡有哪些東西（車、站、工作包、事件…）、記在哪、怎麼查、欄位的意思、跟誰有關係——把系統寫成 AI 與程式都讀得懂的字",
         "who": [(R("agent_core/retrieval/flowcards.py", "def related"), "追蹤照「關係」把紀錄串到工作包"),
                 (R("agent_core/retrieval/datamap.py", "def changes"), "人問出了什麼事：照它找那一件之前改了什麼")],
         "grow": "多一種東西＝多一節；關係寫「欄位 → 節」，圖就多一條線",
         "facts": [f"{len(maps)} 節、{rel} 條「關係」", f"版本 {re.search(r'^version:\s*(\S+)', read('skills_system/rmf_dispatch/MAP.md'), re.M).group(1)}"],
         "snips": [lines("skills_system/rmf_dispatch/MAP.md", car, car + 7)]},
        {"key": "flow", "title": "流程卡", "path": "skills_system/rmf_dispatch/FLOWS.md",
         "what": "一個流程每一步等哪一種紀錄（只寫「等哪一筆」，不寫程式）；哪幾步可以設提醒",
         "who": [(R("agent_core/retrieval/flowcards.py", "def walk"), "照卡走"), (R("agent_core/background/tracking.py", "class Tracker"), "追蹤一包")],
         "grow": "多一種流程＝多一節卡；改步驟只改表",
         "facts": [f"{len(flows)} 張卡：{'、'.join(f['name'] for f in flows)}", f"〈工作包〉{len(flows[0]['steps'])} 步"],
         "snips": [lines("skills_system/rmf_dispatch/FLOWS.md", pkg, pkg + 9),
                   lines("skills_system/rmf_dispatch/FLOWS.md", find_line("skills_system/rmf_dispatch/FLOWS.md", "| 步驟 |", after=pkg),
                         find_line("skills_system/rmf_dispatch/FLOWS.md", "| 完成 |", after=pkg))]},
        {"key": "handbook", "title": "調度系統手冊（排查、人問的事）", "path": "skills_system/rmf_dispatch/HANDBOOK.md",
         "what": "調度系統的事該怎麼做，一件事一節。第一部分（排查手冊）：每一類事件查哪裡、什麼條件是什麼原因、建議怎麼做，人問某個對象出了什麼事時技能 handbook_check 照它查；照設計文件寫。第二部分「人問的事」：人會怎麼說、查得到什麼、程式照著做什麼",
         "who": [(R("agent_core/domain_session/playbook.py", "def run("), "照手冊查"), (R("agent_core/background/asked.py", "def run("), "人問出了什麼事（handbook_check）")],
         "grow": "排查多一類、人問的多一種＝多一節，不用改程式",
         "facts": [f"第一部分 {len(sections)} 節：{'、'.join(s['title'] if isinstance(s, dict) and 'title' in s else str(s.get('name', '')) for s in sections)}"
                   if sections and isinstance(sections[0], dict) else "", f"第二部分 {len(asks())} 節：{'、'.join(re.split('[、：]', a['title'])[0] for a in asks())}"],
         "snips": [lines("skills_system/rmf_dispatch/HANDBOOK.md", stuck, min(stuck + 8, nxt - 1)),
                   lines("skills_system/rmf_dispatch/HANDBOOK.md", find_line("skills_system/rmf_dispatch/HANDBOOK.md", "## 車在哪"),
                         find_line("skills_system/rmf_dispatch/HANDBOOK.md", "## 車在哪") + 5)]},
    ]
    items.append(topo_item(run, ask))
    return items


def topo_item(run, ask=""):
    """導航拓樸（調度系統自己的 /api/topology，開始追的時候讀一次）＋狀態記憶（追的時候每秒讀資源監控與排程）：為什麼有它、用在哪、
    錄到的例子（ask 給了：問的那一刻 AI 答的與狀態記憶寫的對照）、還沒做的。"""
    R = ref
    from agent_core.common.config import LIVE_STALE_SEC
    topo = json.load(open(os.path.join(run, "api", "before", "topology.json"), encoding="utf-8"))
    body = topo.get("body", topo)
    prog = []
    for f in sorted(glob.glob(os.path.join(run, "tracking", "*", "progress.jsonl"))):
        prog += [json.loads(x) for x in open(f, encoding="utf-8")]
    said = [p["line"] for p in prog if "｜" in p["line"]]
    picks, seen = [], set()
    for line in said:
        tail = line.split("｜", 1)[1]
        kind = "路上" if "路上" in tail else "停在"
        if kind not in seen:
            seen.add(kind)
            picks.append(line)
    snips = [{"path": "為什麼有它（2026-12-18）", "start": 0,
              "lines": ["使用者看到追蹤的例子寫「96 秒」，以為要等那麼久才知道車在哪：「要花96秒會不會太久，有考慮用網頁嗎，做狀態記憶就好，不然等判完事情都是一分鍾前了」。",
                        "（96 秒是那一趟車走的時間；讀一次網頁約 3 毫秒。）決定：「追蹤時就好，有需要在記感覺比較合理」——只在有追蹤的時候開。"]},
             {"path": f"現在做什麼（有追蹤時每秒一次；超過 {LIVE_STALE_SEC:g} 秒沒有新的就照實說，不拿舊的當現在）", "start": 0,
              "lines": ["每秒讀資源監控與排程，每一台車只記最新的一句（在哪、往哪）與那份資料是幾點的；用在三個地方：",
                        "・進度那一行「｜」後面：" + R("agent_core/background/tracking.py", "line(self.flow, t.walked, now, self.memory)"),
                        "・提醒的選項（按鈕）寫點的名字：" + R("agent_core/background/tracking.py", "options(self.flow, t.walked, self.memory, waiting)"),
                        "・設提醒時說車在哪：" + R("agent_core/background/tracking.py", "t.remind(key, now, self.memory, said)"),
                        "那一次（" + os.path.basename(run) + "）的進度，「｜」後面就是它寫的："] + [f"「{x}」" for x in picks[:2]]}]
    if ask:
        import ask_data   # noqa: E402  同一個資料夾
        a = json.load(open(os.path.join(ask, "ask.json"), encoding="utf-8"))
        o = json.load(open(os.path.join(ask, "out.json"), encoding="utf-8"))
        p = ask_data.progress_at(a)
        ans = o["replies"][-1].split("\n> ", 1)[0]
        snips.append({"path": "走一次那一次的對照（同一刻）", "start": 0,
                      "lines": [f"人在對話裡問「{a['ask']}」，照手冊用技能 status_check 自己讀一次，答：「{ans}」",
                                f"同一刻（問完 {p['after']:.2f} 秒）狀態記憶寫的：「{p['tail']}」——同一份寫位置的程式（places.describe）；對話問不用先追蹤。"]})
    snips.append({"path": "還沒做的", "start": 0, "lines": ["・「停了多久」：只記最新的一句，沒記從什麼時候開始。"]})
    return {"key": "topology", "title": "導航拓樸＋狀態記憶", "path": "調度系統的 /api/topology、/api/resources、排程（讀法檔的 places 一節）",
            "what": "導航拓樸是調度系統自己的（點、路段、區域，不是我們的檔）；狀態記憶是追蹤的時候每秒記住每一台車最新的一句與資料是幾點的",
            "who": [(R("agent_core/retrieval/places.py", "def describe"), "點與路段 → 一句話"), (R("agent_core/retrieval/livestate.py", "class Memory"), "記住每一台最新的一句"),
                    (R("agent_core/retrieval/livestate.py", "def say"), "問某一台：太舊、沒讀到照實說")],
            "grow": "換一套系統：讀法檔的 places 寫欄位叫什麼；句子怎麼說照字典",
            "facts": [f"拓樸 {len(body.get('nodes', []))} 個點、{len(body.get('edges', []))} 條路段、{len(body.get('zones', []))} 個區域（{os.path.basename(run)} 那一次）",
                      f"那一次的進度 {len(prog)} 則，{len(said)} 則帶「｜車在哪」"],
            "snips": snips}


def topology_png():
    """知識拓樸的圖：資料地圖的每一節與「關係」→ 本機的 PlantUML 畫成 知識拓樸.png（圖的來源寫在暫存區，不留檔）。"""
    maps, problems = datamap.load(SK)
    assert maps and not problems, problems
    version = re.search(r"^version:\s*(\S+)", read("skills_system/rmf_dispatch/MAP.md"), re.M).group(1)
    nodes = [n for _, ns in maps for n in ns]
    alias = {n["name"]: f"N{k}" for k, n in enumerate(nodes)}
    things = [n for n in nodes if not n["affects"]]
    changes = [n for n in nodes if n["affects"]]
    out = ["@startuml", f"' 知識拓樸（資料地圖 skills_system/rmf_dispatch/MAP.md {version}）：datamap.load 讀出的 {len(nodes)} 節與「關係」；harness 系統說明用",
           "skinparam shadowing false", 'skinparam defaultFontName "Noto Sans CJK TC"', "skinparam defaultFontSize 15",
           "skinparam roundCorner 12", "skinparam packageStyle rectangle", "left to right direction",
           f'package "東西（{len(things)} 節：狀態與紀錄）" #EEF4FB {{']
    out += [f'  rectangle "**{n["name"]}**" as {alias[n["name"]]} #DAE8FC' for n in things]
    out += ["}", f'package "變更與設定（{len(changes)} 節：出事之前改了什麼）" #FFF4E0 {{']
    out += [f'  rectangle "**{n["name"]}**\\n影響 {len(n["affects"])} 種事件" as {alias[n["name"]]} #FFE6CC' for n in changes]
    out.append("}")
    edges = collections.OrderedDict()
    for n in nodes:
        for field, target in n["relations"]:
            edges.setdefault((n["name"], target), []).append(field)
    out += [f'{alias[a]} --> {alias[b]} : {"、".join(fields)}' for (a, b), fields in edges.items()]
    out += [f'{alias[n["name"]]} ..> {alias["事件"]}' for n in changes]
    tmp = tempfile.mkdtemp(prefix="topo_")
    try:
        with open(os.path.join(tmp, "知識拓樸.puml"), "w", encoding="utf-8") as f:
            f.write("\n".join(out + ["@enduml"]) + "\n")
        subprocess.run([os.path.join(PLANTUML, "jre", "bin", "java"), "-Djava.awt.headless=true", "-DPLANTUML_LIMIT_SIZE=16384",
                        "-jar", os.path.join(PLANTUML, "plantuml.jar"), "-tpng", "-charset", "UTF-8", "-failfast2",
                        os.path.join(tmp, "知識拓樸.puml")], check=True)
        shutil.copy(os.path.join(tmp, "知識拓樸.png"), os.path.join(HERE, "知識拓樸.png"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"png": os.path.join(HERE, "知識拓樸.png"), "nodes": len(nodes), "edges": len(edges), "version": version,
            "things": len(things), "changes": len(changes)}


def recall_walk(gate_dir=""):
    """第 4 章「問先前的怎麼走」（〈role〉第一段；第三版起在主 session 的同一段對話裡）：背景在追 S1 時人問「S1 到哪了？」（背景那幾行是主對話評測
    bg_* 的那一份，照模擬的 S1 寫的）——主 session 看的目錄、程式照「要看」載入的那幾行、答到了答案下面的按鈕與理由、沒寫到列的按鈕，都由現在的
    程式算（gate、convmap）；挑的與 ④ 回的：gate_dir（第一關的真模型量測 evals/gate/run.py 的結果目錄）給了就用 26b 這一句第一次真的回的
    （那一次載入的跟現在的程式算的不一樣就停），沒給是格式的例子。"""
    from evals.chat.scenarios import _BG_LINES
    book, bad = gate.load(SK)
    assert not bad, bad
    reg = orchestrator.load_registry(SK, os.path.join(SK, "tools"))
    domains = [(name, composite.domain_label(d), (d["intro"].split("\n") or [""])[0].strip()) for name, d in reg["domains"].items()]
    opts = gate.options(book, domains)
    track, notes = lookup.background_parts(_BG_LINES)
    current = {"這段對話": [], "檢索清單": [], "背景的追蹤": track, "背景的通知": notes, "在等的對嗎": []}
    recall = next(o for o in opts if o["action"] == gate.MAP)
    dom = next(o for o in opts if o["domain"] == "rmf_dispatch")
    loaded = convmap.numbered(book["map"], current, recall["look"])
    example = {"reason": "問 S1 走到哪；〈在追的〉第 1 行寫著。", "lines": [1],
               "answer": "「S1 模擬：兩站」走到第 2 站 15 號點「FL取貨」：車接下了、正在到站；tb1 在 72 號點往 15 號點的路上。"}
    real = None
    if gate_dir:
        for path in sorted(glob.glob(os.path.join(gate_dir, "jobs", "*", "*", "job.json"))):
            job = json.load(open(path, encoding="utf-8"))
            if job["model"] == "gemma4:26b" and job["said"] == "S1 到哪了？" and (job.get("answer") or {}).get("answer"):
                real = job
                break
        assert real, f"{gate_dir} 沒有 26b「S1 到哪了？」照先前的答到了的那一次"
        assert [x["text"] for x in real["loaded"]] == [x["text"] for x in loaded], "那一次載入的跟現在的程式算的不一樣：背景那幾行或拓樸改了，重量"
        example = {k: real["answer"][k] for k in ("reason", "lines", "answer")}
        names = {o["id"]: o["title"] for o in opts}
        real = {"dir": os.path.basename(os.path.normpath(gate_dir)), "model": real["model"], "pick": [names[i] for i in real["ai"]["pick"]],
                "gate_ms": real["ai"]["ms"], "answer_ms": real["answer"]["ms"], "case": real["decision"]["case"]}
    said = "S1 到哪了？"
    found = gate.settle({"action": gate.MAP, "picked": [recall, dom], "then": dom}, example, loaded, opts, said)
    missing = gate.settle({"action": gate.MAP, "picked": [recall], "then": None}, {"lines": [], "answer": ""}, loaded, opts, said)
    assert found["case"] == gate.FOUND and found["buttons"] and missing["case"] == gate.MISSING, (found, missing)
    R = ref
    return {"said": said, "index": gate.index_lines(book["map"], current, opts), "kind": recall["kind"], "look": recall["look"],
            "domain": dom["title"], "loaded": [{k: x[k] for k in ("n", "section", "text")} for x in loaded], "example": example, "real": real,
            "follow": [{"text": b["label"], "reason": b["why"]} for b in found["buttons"]], "ask_found": gate.ASKS[gate.FOUND],
            "ask_missing": gate.ASKS[gate.MISSING], "missing": [{"text": b["label"], "reason": b["why"]} for b in missing["buttons"]],
            "versions": {"handbook": book["version"], "map": book["map"]["version"]},
            "refs": [(R("agent_core/main_session/gate.py", "def index_lines"), "目錄"), (R("agent_core/retrieval/convmap.py", "def numbered"), "照「要看」載入"),
                     (R("agent_core/retrieval/lookup.py", "def inside"), "名字在存過的結果的內容裡"),
                     (R("agent_core/main_session/gate.py", "def _gate_recall"), "④ 同一段對話再問、核對出處"), (R("agent_core/main_session/gate.py", "def settle"), "照結果決定")]}


def main_calls(calls, gate_dir):
    """第 4 章「主 session 的 AI：同一段對話裡多問一兩次」（〈role〉第三版：第一層就是主 session，使用者 12-20 更正）：什麼時候叫、看到什麼、
    回什麼照 ai_calls（現在的程式）；① 第一次回覆、② 照那幾行答的時間與送出的字數照量的那一次——第一關的真模型量測（evals/gate/run.py 的
    結果目錄：每一句的 calls.jsonl 記每一次送出的全文與花多久），26b 每一種取中位數；③ 主 session 接著回不在第一關評測裡，不寫數字。
    gate_dir 沒給就只有程式的部分。"""
    by_where = {c["where"]: c for c in calls}
    stats = {}
    if gate_dir:
        for path in glob.glob(os.path.join(gate_dir, "jobs", "gemma4-26b", "*", "calls.jsonl")):
            for line in open(path, encoding="utf-8"):
                row = json.loads(line)
                if not row.get("error"):
                    stats.setdefault(row["role"], []).append((sum(len(m["content"]) for m in row["messages"]), row["ms"]))
    sites = {"agree": ref("agent_core/main_session/gate.py", "def _gate_agree"), "mood": ref("agent_core/main_session/gate.py", "def _gate_mood"),
             "first": ref("agent_core/main_session/gate.py", "got, err, calls, ms = self._main_json(extra, first_schema"),
             "answer": ref("agent_core/main_session/gate.py", "ans, err, calls, ms = self._main_json(prior"),
             "main": ref("agent_core/main_session/conversation.py", "def ask_ai")}       # 叫模型的那一行
    out = []
    for kind, where, title in (("agree", "對不對站", "◎ 對不對站：在等「對嗎？」才另外判"), ("mood", "句型站", "◎ 句型站：不帶對話另外判一次"),
                               ("first", "第一關", "① 第一關：第一次回覆，這句是哪一種"),
                               ("answer", "照先前的答", "② 照先前的答：照那幾行答"), ("main", "主對話", "③ 主對話：主 session 接著回")):
        c, ps = by_where[where], stats.get(kind, [])
        assert not gate_dir or kind in ("main", "mood", "agree") or ps, f"{gate_dir} 沒有 26b 的 {kind}"     # 句型站第一百零八次、對不對站第一百一十一次才有，之前量的沒有
        out.append({"kind": kind, "title": title, "when": c["when"], "sees": c["sees"], "reply": c["reply"], "site": sites[kind],
                    "chars": round(statistics.median(x for x, _ in ps)) if ps else None,
                    "ms": round(statistics.median(y for _, y in ps)) if ps else None, "n": len(ps)})
    return {"model": "gemma4:26b" if gate_dir else "", "dir": os.path.basename(os.path.normpath(gate_dir)) if gate_dir else "", "calls": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--ask", default="")
    ap.add_argument("--run", default="")
    ap.add_argument("--talk", default="", help="模擬 run s1 --talk 走完的那一次（第 1 章最後「問車在哪」、第 2 章「設提醒」、第 5 章「一句話一份」）")
    ap.add_argument("--recall", default="", help="第一關的真模型量測的結果目錄（第 4 章「問先前的怎麼走」④ 用 26b 真的回的那一次；"
                                                "「主 session 的 AI」① ② 的時間與字數）")
    ap.add_argument("--anchors", default="", help="錨點的結果目錄（evals/chat/run.py --suite anchors），一個模型一個，用逗號隔開")
    args = ap.parse_args()
    run = args.run
    if not run and args.ask:
        run = json.load(open(os.path.join(args.ask, "ask.json"), encoding="utf-8")).get("run", "")
    if not run:
        run = sorted(d for d in glob.glob(os.path.join(RUNS, "*")) if os.path.isdir(os.path.join(d, "tracking")))[-1]
    head = git("rev-parse", "--short", "HEAD")
    data = {"made": time.strftime("%Y-%m-%d %H:%M"), "head": head + ("（有還沒 commit 的改動）" if git("status", "--porcelain", "--", "agent_core",
                                                                                               "web_app", "prompts", "skills_system") else ""),
            "frame": frame(), "five": {**five(), "anchors": anchors([d for d in args.anchors.split(",") if d])}, "std": standard(), "parts": parts(), "ai_calls": ai_calls(), "data": data_items(run, args.ask), "topology": topology_png(), "ask": None}
    import framework   # noqa: E402  第 0 章「程式框架與所有文件」的圖與表（同一個資料夾）
    data["framework"] = framework.build()
    import rules_data   # noqa: E402  規則地圖：你問的那條路每一條規則的位置、手冊的原文、照現在的程式判的例子（同一個資料夾）
    data["rules"] = rules_data.collect()
    data["recall"] = recall_walk(args.recall)
    data["main_calls"] = main_calls(data["ai_calls"], args.recall)
    import vision_data   # noqa: E402  第 8 章「看圖」：視覺模態說明的例子與數字、最新的格式（同一個資料夾）
    data["vision"] = vision_data.collect(run, ref, os.path.splitext(args.out)[0] + "_v1")   # 〈v1〉的圖寫在 JSON 旁邊
    if args.ask:
        import ask_data   # noqa: E402  第 1 章：capture.py 錄的那一次（同一個資料夾）
        data["ask"] = ask_data.collect(args.ask, ref)
        import route_data   # noqa: E402  第 1 章開頭：四份文件怎麼匯集成 AI 看的卷宗（同一次紀錄）
        data["route"] = route_data.collect(args.ask, ref, data["ask"], args.talk)   # 有 --talk 才有「怎麼挑技能」那三張
    if args.talk:
        import talk_data   # noqa: E402  第 1 章最後、第 2 章、第 5 章：真的網頁那一次（同一個資料夾）
        data["talk"] = talk_data.collect(args.talk, ref)
        import chain_data   # noqa: E402  白話版「一句話走到 AI」：同一次網頁裡電量那一句的三次叫 AI 與「S1 到哪了？」問先前的（同一個資料夾）
        data["chain"] = chain_data.collect(args.talk, ref)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(args.out)


if __name__ == "__main__":
    main()
