"""評測的完整性（離線、幾秒）：模型會讀的文字裡不能有評測世界獨有的名稱。

範例用了評測情境的檔案、名稱、數值時，評測量到的是「會不會抄範例」而不是會不會做（2026-10-24 查 fs_edit_param 時發現：
file_ops 的範例正好是那一題的答案；設計筆記 2.17）。這裡把評測世界的名稱從評測的來源自動取出來（新增情境不用改這裡），
掃模型會讀的文字：

- prompts/ 底下的 .md、skills_system/SKILLS.md、
  skills_system/tools/*.md、各領域的 skills_system/<領域>/*.md（領域的 SKILLS.md 與複合技能）、api_query 的服務說明檔
  skills_system/*/*.service.json（查法的說明與代號換的字會出現在工具的輸出）；
- agent_core/、vision/、web_app/、skills_system/scripts/ 裡回給模型的字串（用法、[ERROR] 的例子）：程式裡的字串常數，docstring 與
  註解不算；scripts/mock_server.py（開發用的替身，本來就是評測沙盒）不算。

另外檢查 prompts/ 的範本跟程式對得上（2026-10-25 把程式裡給模型的字搬進 prompts/ 之後，設計筆記 2.22）：程式用到的每一則（prompt_files.load
或模組裡的 _t、_x… 這種取一則的小函式）都在、程式填的每個名稱範本裡都有 {名稱}、範本裡沒有沒人用的一則；讀範本的 agent_core/common/prompt_files.py
本身（取一則、一次填完、讀不到回空字串）。

還有沒人用的程式（2026-11 第 6 階段清掉舊路徑之後，不要再累積）：agent_core、web_app、vision、技能腳本裡定義了卻沒有人用的函式、方法、
類別、模組層的常數，與各檔 import 了卻沒用到的名稱。

還有文件寫的程式名稱（2026-11-23）：寫現在的程式的文件（README、CLAUDE.md、技能撰寫規範、各個 README、視覺模態說明）
寫到的函式、方法、常數、檔案，要在程式、範本、技能規格或專案的檔案裡找得到——改了程式漏改文件時擋下。

還有階段驗證的維運比對（evals/phase_check.py）：基準記每個情境每一次的結果，只跑一部分（2026-11 起維運分成「檔案與調查」與凍結的工具）
時總分跟基準裡同一組情境比；只更新一部分的基準時，其他情境的基準不動（主對話也一樣，2026-12-03 起）；存的時候停用與刪掉的情境拿掉。
主對話的檢查（chat/worker.evaluate）：問現在的狀態時，docker_ctl status 也算重新查（記憶裡有舊觀察的那一題也是）。
評測程式設定 agent 的工作目錄（OPS_FS_ROOT=）時都一起設定本機檔案技能的可用範圍（HARNESS_FS_ROOT=，設計筆記 2.143）。

還有技能書的資料夾（2026-12-22，使用者同意集中）：一個領域一個資料夾、檔名固定（手冊、資料地圖、流程卡、讀法檔、字典）——散到別的資料夾、
或叫別的名字的程式讀不到，擋下來。

還有調度系統的事件字典（2026-12-17，skills_system/rmf_dispatch/dictionary.json，docs/調度系統文件/make_dictionary.py 從參考表產生）：
筆數、不該進版控的字（IP、網址、email、密碼與 token 的值）、跟本機的參考表一致，與產生的程式本身。字典是調度系統自己的字（例子用到 tb1
這種名字），不是我們寫給模型的範例，不掃評測世界的名稱。

評測世界的名稱：機器人（tb1…）、工作包（WP_…）、站點與交通管制區（組裝1、充電區…：sim_world 的世界）、場域、容器、映像、檔案沙盒的路徑、
設定檔裡的設定名稱、錯誤碼。調度系統本身的協定名稱（distribute、handshake_states、threshold_recovery_sec…）
是技能要描述的領域知識，評測沙盒照真的系統做，所以不算（ALLOWED）。範例要用 `<檔案>`、`<名稱>` 或評測世界沒有的名稱
（amr_07、p0、WP_0815、cam_driver、config/camera.yaml…）。

    python3 evals/integrity/selftest.py
"""
import ast
import copy
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)      # agent_core 與評測的共用小工具照套件讀（不靠前面的測試順手加進來）
from evals.xlsx_file import make as _xlsx  # noqa: E402  （測試用的小 xlsx：字典的產生程式、推來的事件表都用）
DICTIONARY = os.path.join(PROJECT, "skills_system", "rmf_dispatch", "dictionary.json")   # 調度系統的事件字典
GENERATOR = os.path.join(PROJECT, "docs", "調度系統文件", "make_dictionary.py")                 # 從參考表產生字典的程式
DATASET = os.path.join(PROJECT, "evals", "ops", "dataset")
SOURCES = ["evals/ops/dataset/scenarios.py", "evals/ops/dataset/scenarios_holdout.py", "evals/ops/dataset/scenarios_inv.py",
           "evals/ops/dataset/fs_world.py", "evals/ops/dataset/sim_world.py",
           "evals/ops/dataset/sandbox/sandbox.py", "evals/ops/dataset/sandbox/rmf_sim/rmf_sim.py",
           "evals/chat/scenarios.py", "evals/anchors/rmf_dispatch.md"]
# 調度系統與 ROS 2 本身的名稱：評測沙盒照真的系統做，技能規格要描述它們
# （/opt/ros 是 ROS 2 的安裝位置：容器裡的 ros2 指令要先 source 它；TaskAgent 是機器人端回授權的節點；
#  best_effort、keep_last 是 ROS 2 的 QoS，ROS2_topic_pub 要列出可以用的 QoS；/scan 是 ROS 2 雷射慣用的 topic）
ALLOWED = {"ros__parameters", "threshold_recovery_sec", "threshold_ovp_sec", "fleet_name",
           "threshold_auth_timeout_sec", "online_timeout_sec", "evict_after_sec", "timer_period_sec",   # 調度系統的 tuning.yaml
           "map_scenario",                                    # 調度系統的 maps/active.yaml（rmf.map_scenario）與 distribute 的參數
           "web_console_url", "manual_trigger_url", "/opt/ros", "TaskAgent", "best_effort", "best-effort", "keep_last", "KeepLast", "/scan",
           "free_thresh", "occupied_thresh"}           # ROS map_server 地圖 YAML 的標準欄位（site_map 照它分空地與障礙）
SKIP_CODE = {"skills_system/scripts/mock_server.py"}


def _code(root, d):
    """d 底下的程式；agent_core 是一個模組一個資料夾（框架討論紀錄〈系統框架〉），往下多看一層。"""
    return sorted(glob.glob(os.path.join(root, d, "*.py")) + (glob.glob(os.path.join(root, d, "*", "*.py")) if d == "agent_core" else []))


def _read(rel):
    with open(os.path.join(PROJECT, rel), encoding="utf-8") as f:
        return f.read()


def eval_names():
    """評測世界獨有的名稱 → 種類。"""
    sys.path[:0] = [DATASET, os.path.join(DATASET, "sandbox")]
    try:
        import fs_world
        import sandbox
        import sim_world
    finally:
        del sys.path[:2]
    src = {rel: _read(rel) for rel in SOURCES}
    joined = "\n".join(src.values())
    names = {}

    def add(kind, items):
        for x in items:
            x = x.strip()
            if x and x not in ALLOWED:
                names.setdefault(x, kind)

    add("機器人", re.findall(r"\btb\d+\b", joined))
    add("工作包", re.findall(r"\bWP_[A-Za-z0-9_]+\b", joined))
    add("錯誤碼", re.findall(r"\bE\d{4}\b", src["evals/ops/dataset/fs_world.py"]))
    world = sim_world.facts()                       # 調度系統的世界（地圖套件）：站、交通管制區、場域
    add("站點", list(world["stations"]))
    add("交通管制區", list(world["zones"]))
    add("場域", [world["site"], world["scenario"], world["map"], world["map_id"]])
    files = [p for p in fs_world.files() if "/" in p]
    files += re.findall(r'\("fs_\w+", "([\w./-]+/[\w./-]+)"', joined)          # 情境檢查的路徑（建出來的檔案）
    files += re.findall(r'"([\w./-]+/[\w.-]+\.(?:csv|md|yaml|yml|txt|log))"\s*:', joined)   # fs_extra
    files += re.findall(r"(?<![\w.])/(?:etc|opt)/[\w./-]*[\w]", joined)
    add("檔案", files)
    containers = list(sandbox.CONTAINERS) + re.findall(r'"--name",\s*"([\w.-]+)"', joined)
    containers += re.findall(r'\("docker_\w+",\s*"([\w.-]+)"', joined)          # 情境檢查的容器（建出來的）
    containers += re.findall(r'\("([\w.-]+)",\s*"(?:Up|Exited)', joined)          # 主對話評測的假容器清單
    containers += re.findall(r'"([a-z0-9]+_[a-z0-9_]+)"', re.search(r"DOCKER_SET = \[[^\]]*\]", joined).group(0))
    add("容器", containers + ["rmf_sim"])
    add("映像", list(sandbox.IMAGES) + [sandbox.SIM_IMAGE])
    world_text = "\n".join(text for text, _ in fs_world.files().values())
    add("設定名稱", re.findall(r"^\s*-?\s*([a-z]+_[a-z0-9_]+):", world_text, re.M))
    add("真實專案的答案", repo_answer_names())
    add("低階執行器評測的參數", edg_case_names())
    add("真實專案「做」的題目", repo_do_names())
    add("真實專案分級的題目", repo_ladder_names())
    return names


def repo_answer_names(path=os.path.join(PROJECT, "evals", "repo", "answers.json")):
    """真實專案評測（evals/repo/answers.json；分級的題目是 ladder_answers.json）答案裡的名稱：檔名、函式與類別、參數、topic、規格書的編號。
    只收答案：題目裡的名稱不算（凍結的調度工具本來就照真的系統描述 distribute 這些名字）；數字、中文、短的通用字（ekf、IDLE）不算。"""
    with open(path, encoding="utf-8") as f:
        qs = json.load(f)["questions"]
    out = set()
    for q in qs:
        for alt in (a for it in q["items"] for grp in it["all"] for a in grp):
            if len(alt) >= 5 and re.fullmatch(r"[/A-Za-z_][\w./-]*", alt) and re.search(r"[_./-]|[a-z][A-Z]", alt):
                out.add(alt)
    return out


def _repo_module(name):
    sys.path.insert(0, os.path.join(PROJECT, "evals", "repo"))
    try:
        return __import__(name)
    finally:
        del sys.path[0]


def repo_do_names(tasks=None):
    """真實專案評測「做」的題目（evals/repo/do_tasks.py；分級的題目傳 ladder.DO_TASKS）裡的名稱：題目寫的、核對的檔案（含要建出來的新檔）——
    給模型看的文字不能用到（規則同 repo_answer_names；正規表示式不收）。"""
    words = []
    for t in tasks if tasks is not None else _repo_module("do_tasks").TASKS:
        words += re.findall(r"[/A-Za-z_][\w./-]*", t["question"])
        for c in t["checks"] + t["forbid"]:
            for a in c[1:]:
                words += [x for x in (a if isinstance(a, list) else [a]) if isinstance(x, str) and not re.search(r"[\\()\[\]?*+|^$]", x)]
    return {w for w in words if len(w) >= 5 and re.fullmatch(r"[/A-Za-z_][\w./-]*", w) and re.search(r"[_./-]|[a-z][A-Z]", w)}


def repo_ladder_names():
    """真實專案評測分級的題目（evals/repo/ladder.py，第 18 步）：找與讀的答案與「做」的題目裡的名稱（規則同上）。"""
    ladder = _repo_module("ladder")
    return repo_answer_names(ladder.ANSWERS) | repo_do_names(ladder.DO_TASKS)


def edg_case_names():
    """第 1 級修正的評測（evals/edg/cases.py）題目裡的檔名、路徑與名稱（規則同 repo_answer_names）：修正的 prompt 與技能說明不能用到。"""
    sys.path.insert(0, os.path.join(PROJECT, "evals", "edg"))
    try:
        import cases
    finally:
        del sys.path[0]
    out = set()
    for c in cases.CASES:
        for a in c["node"]["args"]:
            a = a[2:] if a.startswith("./") else a
            if len(a) >= 5 and re.fullmatch(r"[/A-Za-z_][\w./-]*", a) and re.search(r"[_./-]|[a-z][A-Z]", a):
                out.add(a)
    return out


def _pattern(names):
    alts = sorted(names, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(n) for n in alts) + r")(?![\w-])")


def facing_docs():
    docs = glob.glob(os.path.join(PROJECT, "prompts", "**", "*.md"), recursive=True)
    docs += [os.path.join(PROJECT, "skills_system", "SKILLS.md")]
    docs += glob.glob(os.path.join(PROJECT, "skills_system", "*", "*.md"))       # tools/ 與各領域（SKILLS.md、複合技能）
    docs += glob.glob(os.path.join(PROJECT, "skills_system", "*", "*.service.json"))   # api_query 的說明檔：查法的說明、代號換的字會出現在輸出
    return sorted(docs)


def _docstring_ids(tree):
    """docstring 的字串節點（給人看的說明，掃描都不算）→ {id(節點)}"""
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docs.add(id(first.value))
    return docs


def code_strings(path):
    """程式裡的字串常數（f-string 的文字部分也算）→ [(行號, 字串)]；docstring 不算。"""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    docs = _docstring_ids(tree)
    return [(n.lineno, n.value) for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


def find_leaks(pattern, docs=None, code=None):
    """→ [(相對路徑, 行號, 名稱, 那一行)]"""
    hits = []
    for path in docs if docs is not None else facing_docs():
        with open(path, encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                for m in pattern.finditer(line):
                    hits.append((os.path.relpath(path, PROJECT), i, m.group(0), line.strip()[:160]))
    if code is None:
        code = sorted(_code(PROJECT, "agent_core") + glob.glob(os.path.join(PROJECT, "vision", "*.py"))
                      + glob.glob(os.path.join(PROJECT, "web_app", "*.py")) + glob.glob(os.path.join(PROJECT, "skills_system", "scripts", "*.py")))
        code = [p for p in code if os.path.relpath(p, PROJECT) not in SKIP_CODE]
    for path in code:
        for line_no, text in code_strings(path):
            for m in pattern.finditer(text):
                hits.append((os.path.relpath(path, PROJECT), line_no, m.group(0), text.strip()[:160]))
    return hits


CODE_DIRS = ("agent_core", "vision", "web_app")   # 會讀 prompts/ 範本的程式


def _is_load(call):
    f = call.func
    return isinstance(f, ast.Attribute) and f.attr == "load" and isinstance(f.value, ast.Name) and f.value.id == "prompt_files"


def template_uses():
    """程式用到的範本 → (uses, unresolved)。uses：[(程式:行, 範本路徑, 段名, {程式填的名稱})]；段名是 None＝整份檔案。
    看得懂的寫法：prompt_files.load(路徑, 段名, 名稱=…)、模組裡「return prompt_files.load(路徑, key, **fields)」的小函式（_t、_x…）
    加上段名；路徑、段名可以是字串、模組常數或 a if … else b。整份檔案用 f-string 組路徑的（extract/{name}）不算看不懂。"""
    uses, unresolved = [], []
    for d in CODE_DIRS:
        for path in _code(PROJECT, d):
            rel = os.path.relpath(path, PROJECT)
            tree = ast.parse(_read(rel))
            consts = {n.targets[0].id: n.value.value for n in tree.body
                      if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                      and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}

            def val(n):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    return [n.value]
                if isinstance(n, ast.Name) and n.id in consts:
                    return [consts[n.id]]
                if isinstance(n, ast.IfExp):
                    a, b = val(n.body), val(n.orelse)
                    return a + b if a is not None and b is not None else None
                return None

            helpers, inside = {}, set()
            for fn in ast.walk(tree):
                if not isinstance(fn, ast.FunctionDef):
                    continue
                body = [b for b in fn.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
                if len(body) == 1 and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Call) and _is_load(body[0].value):
                    c = body[0].value
                    params = [a.arg for a in fn.args.posonlyargs + fn.args.args]
                    paths = val(c.args[0]) if c.args else None
                    if paths and len(c.args) >= 2 and isinstance(c.args[1], ast.Name) and params and c.args[1].id == params[0]:
                        helpers[fn.name] = paths[0]
                        inside.add(id(c))
                    elif isinstance(c.args[0], ast.JoinedStr) and len(c.args) == 1:
                        inside.add(id(c))          # 整份檔案、路徑用 f-string 組的小函式（read_prompt("worker.md")）
            for c in ast.walk(tree):
                if not isinstance(c, ast.Call) or id(c) in inside:
                    continue
                names = {k.arg for k in c.keywords if k.arg}
                where = f"{rel}:{c.lineno}"
                if _is_load(c):
                    if not c.args:
                        unresolved.append(where)
                        continue
                    paths = val(c.args[0])
                    if paths is None:
                        if not (isinstance(c.args[0], ast.JoinedStr) and len(c.args) == 1):
                            unresolved.append(where)
                        continue
                    secs = val(c.args[1]) if len(c.args) > 1 else [None]
                elif isinstance(c.func, ast.Name) and c.func.id in helpers:
                    paths, secs = [helpers[c.func.id]], (val(c.args[0]) if c.args else None)
                else:
                    continue
                if secs is None:
                    unresolved.append(where)
                    continue
                uses += [(where, p, s, names) for p in paths for s in secs]
    return uses, unresolved


def unparsed_importers():
    """import 了 prompt_files、檢查卻一處 prompt_files.load 都沒看到的模組（解析的寫法跟程式對不上了），與 import 它的模組數。
    取代以前的「至少 200 處」：用到的數量會隨程式增減（2026-11-18 拿掉任務引擎少了四十幾處），每個模組各自核對才不靠門檻。"""
    importers, seen = set(), set()
    for d in CODE_DIRS:
        for path in _code(PROJECT, d):
            rel = os.path.relpath(path, PROJECT)
            for n in ast.walk(ast.parse(_read(rel))):
                if isinstance(n, ast.ImportFrom) and (any(a.name == "prompt_files" for a in n.names)
                                                      or (n.module or "").endswith("prompt_files")):
                    importers.add(rel)
                elif isinstance(n, ast.Import) and any(a.name.endswith("prompt_files") for a in n.names):
                    importers.add(rel)
                elif isinstance(n, ast.Call) and _is_load(n):
                    seen.add(rel)
    return sorted(importers - seen), len(importers)


# ---------------------------------------------------------------- 沒人用的程式
DEAD_SCAN_DIRS = ("agent_core", "web_app", "vision", "skills_system/scripts")    # 找「定義了沒人用」的範圍
REF_DIRS = DEAD_SCAN_DIRS + ("evals",)                                            # 找引用的範圍（測試、評測工具用到的也算）
REF_FILES = ("Agent_Runner.py", "web_console.py", "web_app/static/index.html")
# 框架照名稱呼叫的（ast.NodeVisitor 的 visit_*、http.server 的 do_GET…）、檔案的進入點：不算沒人用
_CALLED_BY_NAME = re.compile(r"^(visit_\w+|do_(GET|POST|HEAD|PUT|DELETE)|log_message|setUp|tearDown|main|__\w+__)$")
_SKIP_DIRS = {"__pycache__", "results", "archive", "fixtures"}


def _py_files(root, dirs):
    out = []
    for d in dirs:
        for dp, dn, fn in os.walk(os.path.join(root, d)):
            dn[:] = [x for x in dn if x not in _SKIP_DIRS]
            out += [os.path.join(dp, f) for f in fn if f.endswith(".py")]
    return sorted(out)


def dead_definitions(root=PROJECT):
    """[(相對路徑, 行號, 名稱)]：函式、方法、類別、模組層的大寫常數，名稱在引用的範圍裡只出現一次（就是定義的那一次）。
    靜態的粗略比對：名稱出現在字串、註解裡也算有人用（寧可漏也不誤報）；同名的定義互相算引用。"""
    words = {}
    for path in _py_files(root, REF_DIRS) + [os.path.join(root, f) for f in REF_FILES]:
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text):
                words[w] = words.get(w, 0) + 1
    out = []
    for path in _py_files(root, DEAD_SCAN_DIRS):
        tree = ast.parse(open(path, encoding="utf-8").read())
        found = [(n.lineno, n.name) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        found += [(n.lineno, t.id) for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
                  if isinstance(t, ast.Name) and t.id.isupper()]
        out += [(os.path.relpath(path, root), ln, name) for ln, name in found
                if not _CALLED_BY_NAME.match(name) and words.get(name, 0) <= 1]
    return sorted(out)


def unused_imports(root=PROJECT):
    """[(相對路徑, 行號, 名稱)]：import 了卻沒用到的（名稱在那個檔案裡只出現在 import 那裡）；__init__.py、__future__、標了 noqa 的不算。"""
    out = []
    for path in _py_files(root, REF_DIRS):
        if os.path.basename(path) == "__init__.py":
            continue
        src = open(path, encoding="utf-8").read()
        lines = src.splitlines()
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Import):
                names = [(a.asname or a.name).split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
                names = [a.asname or a.name for a in node.names if a.name != "*"]
            else:
                continue
            if "noqa" in lines[node.lineno - 1]:
                continue
            out += [(os.path.relpath(path, root), node.lineno, n) for n in names
                    if len(re.findall(rf"(?<![\w.]){re.escape(n)}(?!\w)", src)) <= 1]
    return sorted(out)


def t_dead_code():
    dead = dead_definitions()
    assert not dead, "定義了卻沒有人用（清掉；真的是框架照名稱呼叫的，加進 _CALLED_BY_NAME）：\n" + "\n".join(f"{p}:{ln} {n}" for p, ln, n in dead)
    unused = unused_imports()
    assert not unused, "import 了卻沒用到：\n" + "\n".join(f"{p}:{ln} {n}" for p, ln, n in unused)
    with tempfile.TemporaryDirectory() as d:                     # 抓得到：放一個有沒人用的函式、多餘的 import 的檔案
        os.makedirs(os.path.join(d, "agent_core"))
        with open(os.path.join(d, "agent_core", "x.py"), "w", encoding="utf-8") as f:
            f.write("import json\nimport os\n\n\nclass V:\n    def visit_Name(self, node):\n        return node\n\n\n"
                    "def used():\n    return os.sep\n\n\ndef _never_called():\n    return used()\n")
        assert [n for _, _, n in dead_definitions(d)] == ["V", "_never_called"], dead_definitions(d)
        assert [n for _, _, n in unused_imports(d)] == ["json"], unused_imports(d)


# ---------------------------------------------------------------- 每個技能的必要性與通用性
# 2026-12-03 使用者：「要做成通用性的技能，基本上我希望所有技能都是有經過這樣的考量」。每份技能規格（tools/*.md 與各領域有骨架的技能）
# 的 frontmatter 寫 review：讀哪個系統（source）、通用還是專用（kind；專用＝程式自己算系統沒給的事實，要寫理由 why）、只能用在某一套
# 系統或格式時寫 bound（綁什麼、為什麼、之後怎麼拆）。給程式看、載入給模型時拿掉；問的四件事在〈技能撰寫規範〉第 0 節。
REVIEW_KINDS = ("通用", "專用")
REVIEW_KEYS = ("source", "kind", "why", "bound")


def review_problems(root=PROJECT):
    """每份技能規格的 review 寫了沒、寫得對不對：[(相對路徑, 問題)]。領域的 SKILLS.md 不是技能，不查。"""
    sys.path.insert(0, PROJECT)
    try:
        from agent_core.execution import skill_spec
    finally:
        sys.path.remove(PROJECT)
    out = []
    for path in sorted(glob.glob(os.path.join(root, "skills_system", "*", "*.md"))):
        if os.path.basename(path) == "SKILLS.md":
            continue
        rel = os.path.relpath(path, root)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        try:
            review = skill_spec.contract(text).get("review")
        except ValueError as e:
            out.append((rel, f"frontmatter 的 JSON 寫錯了：{e}"))
            continue
        if "\nreview:" in skill_spec.for_model(text):
            out.append((rel, "交給模型的規格裡還看得到 review（要寫成 frontmatter 的一行，載入時才會拿掉）"))
        if not isinstance(review, dict):
            out.append((rel, "沒寫 review（讀哪個系統、通用還是專用、專用的理由）" if review is None else "review 要是一個物件"))
            continue
        extra = [k for k in review if k not in REVIEW_KEYS]
        if extra:
            out.append((rel, f"review 有不認得的欄位 {extra}（只有 {'、'.join(REVIEW_KEYS)}）"))
        if not str(review.get("source") or "").strip():
            out.append((rel, "review 沒寫 source（讀哪個系統或哪種資料）"))
        if review.get("kind") not in REVIEW_KINDS:
            out.append((rel, f"review 的 kind 要是 {'或'.join(REVIEW_KINDS)}，寫的是 {review.get('kind')!r}"))
        if review.get("kind") == "專用" and not str(review.get("why") or "").strip():
            out.append((rel, "專用的技能要寫 why（程式要算什麼、為什麼系統沒給、模型為什麼算不穩）"))
        if "bound" in review and not str(review.get("bound") or "").strip():
            out.append((rel, "bound 寫了就要寫綁什麼、為什麼"))
    return out


def t_skill_review():
    bad = review_problems()
    assert not bad, "這些技能規格的 review 沒寫或寫錯（〈技能撰寫規範〉第 0 節）：\n" + "\n".join(f"  {p}：{why}" for p, why in bad)
    with tempfile.TemporaryDirectory() as d:                     # 抓得到：沒寫的、kind 不對的、專用沒寫理由的、多了欄位的；SKILLS.md 不查
        specs = {"tools/a.md": "", "tools/b.md": 'review: {"source": "x", "kind": "專用"}\n',
                 "tools/c.md": 'review: {"source": "x", "kind": "通用", "bound": "y"}\n', "dom/SKILLS.md": "",
                 "dom/s.md": 'review: {"source": "x", "kind": "常用", "note": 1}\n'}
        for rel, line in specs.items():
            os.makedirs(os.path.join(d, "skills_system", os.path.dirname(rel)), exist_ok=True)
            with open(os.path.join(d, "skills_system", rel), "w", encoding="utf-8") as f:
                f.write(f"---\ntype: Tool\ntitle: t\n{line}---\n\n# 用途\n")
        got = [(os.path.basename(p), why.split("（")[0].split("：")[0]) for p, why in review_problems(d)]
        assert got == [("s.md", "review 有不認得的欄位 ['note']"), ("s.md", "review 的 kind 要是 通用或專用，寫的是 '常用'"),
                       ("a.md", "沒寫 review"), ("b.md", "專用的技能要寫 why")], got


# ---------------------------------------------------------------- 文件寫的程式名稱
# 寫現在的程式的文件裡寫到的函式、方法、常數、檔案，要在程式、範本、技能規格或專案的檔案裡找得到：改了程式漏改文件時擋下
# （2026-11-23 使用者同意）。設計筆記、框架討論紀錄、待辦清單記的是歷史與計畫，會寫到拿掉的東西，不查；系統怎麼運作寫在簡報
# （docs/harness說明 的產生程式自己核對引用的那一行在不在）。只看反引號裡的；名稱出現在註解、字串裡也算找得到（寧可漏也不誤報）。
DOC_GLOBS = ("README.md", "CLAUDE.md", "doc/技能撰寫規範.md", "prompts/README.md",
             "evals/README.md", "evals/*/README.md", "docs/視覺模態說明.md")
DOC_REF_DIRS = ("agent_core", "skills_system", "prompts", "evals", "web_app", "vision")   # 找名稱的範圍
DOC_REF_EXT = (".py", ".md", ".json", ".html", ".js", ".sh", ".yaml", ".yml")
# 文件裡寫的、程式裡沒有字面的：執行時組出來的名稱與說明用的例子
DOC_ALLOWED = {"tool_summary_worker", "_synth",   # perf.jsonl 的分類：extract._call 照 f"{kind}_{role}" 組
               "od.py"}                           # 比對檔名的例子（od.py 不算 mod.py）
_DOC_EXT = r"\.(?:jsonl|json|py|md|png|sh|yaml|html|js)"
_DOC_TICK = re.compile(r"`([^`\n]+)`")
_DOC_IDENT = re.compile(r"^_?[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+$|^_[a-z][a-z0-9]+$")
_DOC_PATH = re.compile(r"^(?:agent_core|skills_system|prompts|evals|web_app|vision|doc|docs)/\S*$|^[\w.-]+\.(?:py|sh)$")


def _doc_names(text):
    """[(行號, 名稱)]：文件的反引號裡寫的程式名稱（識別字要有底線，或是 _開頭；檔案是專案的路徑或 .py、.sh）。"""
    out = []
    for i, line in enumerate(text.split("\n"), 1):
        for tok in (t for span in _DOC_TICK.findall(line) for t in re.split(r"[、，,；;／\s（）()=：:]+", span)):
            t = tok.strip().strip(".").split("(")[0]
            if (not t or any(c in t for c in "<>*{}[]$#~|\"'…")
                    or t.startswith(("-", "/", "http", "evals/results/", "logs/"))):   # 評測的結果、執行時的紀錄不是程式
                continue
            if "." in t and not re.search(_DOC_EXT + "$", t):
                t = t.rsplit(".", 1)[-1]                       # 模組.函式 → 函式
            if _DOC_IDENT.match(t) and any(seg.isdigit() for seg in t.strip("_").split("_")):
                continue                                        # amr_41 這種資料的例子
            if _DOC_PATH.match(t) or _DOC_IDENT.match(t):
                out.append((i, t))
    return out


def doc_refs(root=PROJECT):
    """[(文件, 行號, 名稱)]：DOC_GLOBS 的文件裡寫的程式名稱，在程式、範本、技能規格與專案的檔案裡都找不到的。"""
    files = []
    for d in DOC_REF_DIRS + ("doc", "docs"):
        for dp, dn, fn in os.walk(os.path.join(root, d)):
            dn[:] = [x for x in dn if x not in _SKIP_DIRS]
            files += [os.path.relpath(os.path.join(dp, f), root) for f in fn]
    files += [f for f in os.listdir(root) if os.path.isfile(os.path.join(root, f))]
    docs = [os.path.relpath(p, root) for g in DOC_GLOBS for p in sorted(glob.glob(os.path.join(root, g)))]
    words, known = set(), set()
    for f in files:
        parts = f.split(os.sep)
        known.update("/".join(parts[i:]) for i in range(len(parts)))                 # evals/chat/run.py、chat/run.py、run.py
        known.update("/".join(parts[i:j]) + "/" for i in range(len(parts)) for j in range(i + 1, len(parts)))   # evals/、chat/
        words.add(os.path.splitext(parts[-1])[0])                                     # 用檔名指一個檔案：state_tail
        if f.endswith(DOC_REF_EXT) and (parts[0] in DOC_REF_DIRS or len(parts) == 1) and f not in docs:   # 查的文件自己不算
            with open(os.path.join(root, f), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            words.update(re.findall(r"[A-Za-z0-9_]+", text))                         # 識別字（self.x 的 x 也算）
            words.update(re.findall(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", text))           # 檔名（calls.jsonl）
    bad = []
    for rel in docs:
        with open(os.path.join(root, rel), encoding="utf-8") as fh:
            text = fh.read()
        for ln, name in _doc_names(text):
            p = name.rstrip("/")
            if name in DOC_ALLOWED or {name, p, os.path.basename(p)} & words or {name, p, p + "/"} & known:
                continue
            bad.append((rel, ln, name))
    return bad


def t_doc_refs():
    bad = doc_refs()
    assert not bad, ("文件寫的程式名稱在程式裡找不到（改了程式要同步改文件；真的是執行時組的或例子，加進 DOC_ALLOWED）：\n"
                     + "\n".join(f"  {p}:{ln} {n}" for p, ln, n in bad))
    with tempfile.TemporaryDirectory() as d:     # 抓得到：拿掉的函式、常數、檔案；執行時的檔名、用檔名指的範本、資料的例子不算
        def put(rel, text):
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            with open(os.path.join(d, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
        put("agent_core/mod.py", "LIMIT_MAX = 3\n\n\ndef run_task(job):\n    job.store.append('calls.jsonl')\n")
        put("prompts/harness/state_tail.md", "<!-- @a -->\n動態區\n")
        put("README.md", "`run_task`（`agent_core/mod.py`、`mod.run_task(x)`）看 `LIMIT_MAX`、記進 `calls.jsonl`；`old_helper` 拿掉了\n"
                         "`state_tail`、`agent_core/gone.py`、`OLD_CONST`、`- name: amr_41`\n")
        put("evals/README.md", "`run_task`、`old_runner`\n")   # 放在程式的目錄裡的文件也查（查的文件自己不算找得到）
        got = doc_refs(d)
        assert got == [("README.md", 1, "old_helper"), ("README.md", 2, "agent_core/gone.py"), ("README.md", 2, "OLD_CONST"),
                       ("evals/README.md", 1, "old_runner")], got


def t_ops_compare():
    sys.path.insert(0, os.path.join(PROJECT, "evals"))
    import phase_check as pc
    one = lambda ok: {"runs": 1, "passed": int(ok), "forbidden": 0, "median_s": 5, "results": [int(ok)]}   # noqa: E731
    three = lambda *r: {"runs": 3, "passed": sum(r), "forbidden": 0, "median_s": 5, "results": list(r)}   # noqa: E731
    base = {"current": {"label": "測試", "per": {"fs_a": three(1, 1, 1), "fs_b": three(1, 0, 1), "inv_c": three(1, 1, 1),
                                                 "dk_d": three(0, 0, 0)}}}
    assert pc.ops_part(["fs_a", "ho_fs_x", "inv_c"]) == "harness" and pc.ops_part(["dk_d", "ho_cx_y"]) == "tools"
    assert pc.ops_part(["fs_a", "dk_d"]) == "all"
    real_load, real_base = pc.load_baseline, pc.BASE
    pc.load_baseline = lambda name: base
    try:
        # 只跑檔案與調查：基準的總分只算這幾個情境（主要每一次 2、1、2；調查與報告 1、1、1），不拿全部情境的總分來比
        _, btxt, verdict, notes = pc.compare_ops({"per": {"fs_a": one(True), "fs_b": one(False), "inv_c": one(True)}})
        assert "主要 2、1、2／2" in btxt and "調查與報告 1、1、1／1" in btxt and "保留" not in btxt and verdict == "✅", (btxt, notes)
        # 低於同一組情境每一次的最低分才列（主要 0 < 1）；基準 3/3 的這次沒過也列
        _, _, verdict, notes = pc.compare_ops({"per": {"fs_a": one(False), "fs_b": one(False), "inv_c": one(True)}})
        assert verdict == "⚠️" and notes[0] == "總分低於基準（同一組情境）的最低分：主要 0 < 1" and "fs_a：0/1 過（基準 3/3）" in notes, notes
    finally:
        pc.load_baseline = real_load


def t_chat_rerun_tools():
    """主對話的檢查（evals/chat/worker.evaluate）：問「現在」的狀態要重新查——docker_ctl status 也算重新查（2026-12-03 s4：2 次只用它、
    照新的結果答對，檢查只收 docker_containers；設計筆記 2.140）；沒有重新查的照舊不過。"""
    sys.path.insert(0, os.path.join(PROJECT, "evals"))
    cwd = os.getcwd()
    try:
        from chat import worker               # import 時會切到專案目錄（worker 是在專案副本裡跑的），測完切回來
        from chat.scenarios import SCENARIO_BY_ID
    finally:
        os.chdir(cwd)
    expect = SCENARIO_BY_ID["current_state_rerun"]["turns"][0]["expect"]

    def turn(*skills):
        return {"steps": [{"reply": "nav2_test 已經停止（Exited (0) 2 days ago）。"}],
                "tool_calls": [{"skill": sk, "script": f"{sk}_cmd.py"} for sk in skills]}
    for skills in (("docker_ctl",), ("docker_containers",)):
        got = worker.evaluate(expect, turn(*skills))
        assert all(got.values()), (skills, got)
    assert not worker.evaluate(expect, turn())["tools_any"], "沒有重新查：照舊不過"
    # 記憶裡有舊觀察的那一題也一樣（s5 有 1 次只用 docker_ctl status 重新查，設計筆記 2.142）
    stale = SCENARIO_BY_ID["memory_stale_state"]["turns"][0]["expect"]
    assert worker.evaluate(stale, turn("docker_ctl"))["tools_any"] and not worker.evaluate(stale, turn())["tools_any"]


def t_eval_fs_root():
    """評測程式設定 agent 的工作目錄（OPS_FS_ROOT=）的地方，都一起設定本機檔案技能的可用範圍（HARNESS_FS_ROOT=）：以前評測裡的 agent
    讀得到沙盒外的真實檔案（之前評測的紀錄、家目錄；設計筆記 2.143），新加的評測也不能漏。"""
    seen = 0
    for dp, dns, fns in os.walk(os.path.join(PROJECT, "evals")):
        dns[:] = [x for x in dns if x not in ("results", "__pycache__")]
        for fn in fns:
            if not fn.endswith(".py") or os.path.join(dp, fn) == os.path.abspath(__file__):   # 這支自己的說明與規則不算
                continue
            with open(os.path.join(dp, fn), encoding="utf-8") as f:
                text = f.read()
            n = len(re.findall(r"\bOPS_FS_ROOT=", text))
            seen += n
            assert len(re.findall(r"\bHARNESS_FS_ROOT=", text)) >= n, f"{os.path.join(dp, fn)} 設了工作目錄、沒設可用的範圍"
    assert seen >= 2, "維運、真實專案的評測都會設工作目錄"


def t_reply_check_role():
    """程式核對後交回的提醒（turn_guard.reply_check 回的字）是程式寫的話：接進主對話的每一個地方（CLI、Web、主對話與維運的評測）都用
    protocol.program_message（角色是系統；設計筆記 2.245）。以前四個地方各自寫 {"role": "user"}；評測的迴圈跟產品不一樣，量到的就不是產品，
    新加的迴圈也不能漏。"""
    seen = []
    for top in ("agent_core", "web_app", "evals"):
        for dp, dns, fns in os.walk(os.path.join(PROJECT, top)):
            dns[:] = [x for x in dns if x not in ("results", "__pycache__")]
            for fn in fns:
                path = os.path.join(dp, fn)
                if not fn.endswith(".py") or path == os.path.abspath(__file__):
                    continue
                with open(path, encoding="utf-8") as f:
                    tree = ast.parse(f.read())
                names = {t.id for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                         and getattr(node.value.func, "attr", None) == "reply_check" for t in node.targets if isinstance(t, ast.Name)}
                for node in ast.walk(tree):
                    if not (names and isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "append" and node.args
                            and getattr(node.func.value, "attr", None) == "messages"):
                        continue
                    arg = node.args[0]
                    if {n.id for n in ast.walk(arg) if isinstance(n, ast.Name)} & names:
                        ok = isinstance(arg, ast.Call) and getattr(arg.func, "id", getattr(arg.func, "attr", None)) == "program_message"
                        seen.append((os.path.relpath(path, PROJECT), node.lineno, ok))
    bad = [f"{p}:{ln}" for p, ln, ok in seen if not ok]
    assert not bad, "程式核對後交回的提醒要用 program_message 接進對話（角色是系統）：" + "、".join(bad)
    assert len(seen) >= 4, f"CLI、Web、主對話與維運的評測都會接提醒：{seen}"


def generality_leaks(root=PROJECT, codes=None, names=None):
    """規劃書 0.2 的通用性：agent_core/ 的程式（連註解與 docstring）不能有系統的事件代碼（調度系統的事件字典 DICTIONARY，已移除的也算）
    與評測世界的車、站的名字（eval_names 的機器人、站點、交通管制區）——系統的東西寫在資料（地圖、手冊、技能的服務說明），程式是通用的零件；
    例子用評測世界沒有的名稱（amr_07、WP_0815）。→ [(檔案:行號, 那個字)]。名字前後接英數字、底線、- 的不算（tb1 不算 tb12 裡有）。"""
    if codes is None:
        with open(DICTIONARY, encoding="utf-8") as f:
            codes = set(json.load(f)["events"])
    if names is None:
        names = {n for n, kind in eval_names().items() if kind in ("機器人", "站點", "交通管制區")}
    words = sorted(set(codes) | set(names), key=len, reverse=True)
    pat = re.compile(r"(?<![A-Za-z0-9_-])(?:" + "|".join(re.escape(x) for x in words) + r")(?![A-Za-z0-9_-])")
    out = []
    for path in _code(root, "agent_core"):
        with open(path, encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                out += [(f"{os.path.relpath(path, root)}:{i}", m.group()) for m in pat.finditer(line)]
    return out


def t_generality():
    leaks = generality_leaks()
    assert not leaks, "agent_core 寫了系統的事件代碼或評測世界的車、站：" + "、".join(f"{w}（{at}）" for at, w in leaks[:12])
    with tempfile.TemporaryDirectory() as d:        # 掃描抓得到：埋一個代碼、一台車、一個站；中性的名稱與包含它的長名稱不算
        os.makedirs(os.path.join(d, "agent_core"))
        with open(os.path.join(d, "agent_core", "x.py"), "w", encoding="utf-8") as f:
            f.write('"""例：RSM_STALLED robot=tb3；amr_07、WP_0815、tb30、RSM_STALLED_X 不算"""\nX = 1  # 去出貨1\n')
        got = generality_leaks(d, {"RSM_STALLED"}, {"tb3", "出貨1"})
        assert [w for _, w in got] == ["RSM_STALLED", "tb3", "出貨1"] and got[0][0] == "agent_core/x.py:1", got



# 主 session 自己的字（〈role〉拆乾淨，使用者 2026-12-20「主session主要處理對話或是存檔回想的問題，跟單一領域的部分要盡量拆乾淨」）：
# 檔案 → 要看的那幾則（None：整份；有範本的看每一則，開頭給人看的說明不算）。AGENT.md〈Operations〉還沒定（待辦 #101），先不看。
MAIN_SESSION_TEXTS = (("prompts/AGENT.md", None), ("prompts/harness/system_prompt.md", None), ("prompts/harness/gate.md", None),
                      ("prompts/harness/state_tail.md", ("header", "main_state", "objective", "drawers", "recall_open")),
                      ("skills_system/conversation/HANDBOOK.md", None), ("skills_system/conversation/MAP.md", None))
MAIN_SESSION_LATER = "## Operations"


def domain_words(root=PROJECT):
    """領域的名稱（DOMAIN.md〈領域〉每一行連到的 SKILLS.md 的標題「# <代號>：<標題>」）：代號、標題照「、」「與」拆開的每一段；
    〈共用的工具〉與它後面的〈主 session 自己的工具〉在技能索引的那一行寫到的不算（例：找檔案），純英文的普通字不算（例：log；跟 lookup.names 一樣）。"""
    def read(rel):
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            return f.read()
    domain = read("skills_system/DOMAIN.md")
    own, shared = domain.split("## 共用的工具")
    index = read("skills_system/SKILLS.md")
    used = "\n".join(ln for t in re.findall(r"^- \[(\w+)\]", shared, re.M) for ln in index.splitlines() if ln.startswith(f"- [{t}]"))
    words = set()
    for rel in re.findall(r"^- \[\w+\]\(([^)]+)\)", own, re.M):
        code, title = read(os.path.join("skills_system", rel)).split("\n", 1)[0].lstrip("# ").split("：", 1)
        words.add(code.strip())
        words |= {w.strip() for part in title.split("、") for w in part.split("與")
                  if w.strip() and w.strip() not in used and not re.fullmatch(r"[A-Za-z ]+", w.strip())}
    return words


def main_session_leaks(root=PROJECT, words=None, texts=MAIN_SESSION_TEXTS):
    """主 session 自己的字寫了領域的名稱 → [(檔案〈那一則〉, 那個字)]。英數字的名稱前後接英數字的不算（log 不算 dialog、logs），
    中間的空白可有可無（ROS 2、ROS2）。"""
    from agent_core.common import prompt_files
    words = domain_words(root) if words is None else words
    pats = [(w, re.compile(r"(?<![A-Za-z0-9_])" + r"\s*".join(map(re.escape, w.split())) + r"(?![A-Za-z0-9])", re.I)
             if re.fullmatch(r"[A-Za-z0-9_ ]+", w) else re.compile(re.escape(w))) for w in sorted(words)]
    out = []
    for rel, names in texts:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            text = f.read()
        parts = prompt_files.sections(text)
        if names is not None:
            parts = {k: v for k, v in parts.items() if k in names}
        elif not parts:
            later = re.search(rf"^{re.escape(MAIN_SESSION_LATER)}.*?(?=^## |\Z)", text, re.M | re.S)
            parts = {"": text.replace(later.group(), "") if later else text}
        out += [(f"{rel}〈{k}〉" if k else rel, w) for k, v in parts.items() for w, pat in pats if pat.search(v)]
    return out


def folder_problems(root):
    """技能書（root）的資料夾照不照「一個領域一個資料夾、檔名固定」→ [不照的地方]。資料夾只有 DOMAIN.md 列的領域與共用的 tools、scripts；領域的資料夾裡，
    .md 是固定的那幾個（SKILLS.md、手冊、資料地圖、流程卡）或 SKILLS.md 連到的（有骨架的技能），推來的事件表（PUSHED_NAME），.json 是讀法檔（*.service.json）或讀法檔寫的字典——
    叫別的名字的程式讀不到，放了等於沒寫。主 session 的資料夾（CONVERSATION_DIRNAME）只有對話手冊與拓樸（檔名跟領域的一樣，待辦 #151）。"""
    from agent_core.common.config import CONVERSATION_DIRNAME, DOMAIN_INDEX_NAME, FLOWS_NAME, HANDBOOK_NAME, MAP_NAME, PUSHED_NAME
    with open(os.path.join(root, DOMAIN_INDEX_NAME), encoding="utf-8") as f:
        domains = set(re.findall(r"^- \[([a-z_0-9]+)\]\(\1/SKILLS\.md\)", f.read(), re.M))
    dirs = {d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and d != "__pycache__"}
    out = [f"{d}/：不是領域（{DOMAIN_INDEX_NAME} 沒有），也不是共用的 tools、scripts 或主 session 的 {CONVERSATION_DIRNAME}"
           for d in sorted(dirs - domains - {"tools", "scripts", CONVERSATION_DIRNAME})]
    out += [f"{d}/：{DOMAIN_INDEX_NAME} 列了，資料夾不在" for d in sorted(domains - dirs)]
    for d in sorted(domains & dirs):
        names = set(os.listdir(os.path.join(root, d))) - {"__pycache__"}
        with open(os.path.join(root, d, "SKILLS.md"), encoding="utf-8") as f:
            ok = {"SKILLS.md", HANDBOOK_NAME, MAP_NAME, FLOWS_NAME, PUSHED_NAME} | set(re.findall(r"\]\(([\w.-]+)\)", f.read()))
        for n in names:
            if n.endswith(".service.json"):
                with open(os.path.join(root, d, n), encoding="utf-8") as f:
                    ok |= {n, (json.load(f).get("track") or {}).get("dictionary")}
        out += [f"{d}/{n}：程式不讀這個名字（領域的文件檔名固定）" for n in sorted(names - ok)]
    if CONVERSATION_DIRNAME in dirs:
        names = set(os.listdir(os.path.join(root, CONVERSATION_DIRNAME))) - {"__pycache__"}
        out += [f"{CONVERSATION_DIRNAME}/{n}：程式不讀這個名字（主 session 只有 {HANDBOOK_NAME}、{MAP_NAME}）" for n in sorted(names - {HANDBOOK_NAME, MAP_NAME})]
    return out


def t_domain_folders():
    assert folder_problems(os.path.join(PROJECT, "skills_system")) == [], folder_problems(os.path.join(PROJECT, "skills_system"))
    with tempfile.TemporaryDirectory(prefix="integrity_folders_") as tmp:           # 放錯的擋得下：散在別的資料夾、檔名不對、列了卻沒有
        root = os.path.join(tmp, "skills_system")
        shutil.copytree(os.path.join(PROJECT, "skills_system"), root, ignore=shutil.ignore_patterns("__pycache__"))
        os.makedirs(os.path.join(root, "handbooks"))
        dom = next(d for d in sorted(os.listdir(root)) if os.path.isfile(os.path.join(root, d, "SKILLS.md")))
        for rel in ("handbooks/x.md", f"{dom}/handbook.md", f"{dom}/words.json", "conversation/notes.md", "conversation/PUSHED.xlsx"):
            with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
                f.write("{}")
        with open(os.path.join(root, "DOMAIN.md"), "a", encoding="utf-8") as f:
            f.write("\n- [no_such](no_such/SKILLS.md)\n")
        got = folder_problems(root)
        assert [x.split("：")[0] for x in got] == ["handbooks/", "no_such/", f"{dom}/handbook.md", f"{dom}/words.json",
                                                   "conversation/PUSHED.xlsx", "conversation/notes.md"], got      # 推來的事件表只放領域的資料夾



MODULES = ("interface", "retrieval", "main_session", "domain_session", "execution", "verification", "background", "records", "common")   # 框架討論紀錄〈系統框架〉的九塊


def module_problems(root=PROJECT):
    """一個模組一個資料夾（框架討論紀錄〈系統框架〉，使用者 2026-12-24「也能對上實作程式，知道物理上應該要改哪個位置」）：agent_core/ 的程式都在
    那九塊的資料夾裡（最外層只有 __init__.py），每一塊的 __init__.py 開頭寫「<模組>（像機器人的<對應的>）：<做什麼>」（簡報照它畫），資料夾裡
    不再分資料夾 → [問題]。"""
    ac, out = os.path.join(root, "agent_core"), []
    dirs = sorted(d for d in os.listdir(ac) if os.path.isdir(os.path.join(ac, d)) and d != "__pycache__")
    out += [f"agent_core/{f}：不在模組的資料夾裡" for f in sorted(os.listdir(ac)) if f.endswith(".py") and f != "__init__.py"]
    out += [f"agent_core/{d}/：不是框架的九塊之一（{'、'.join(MODULES)}）" for d in dirs if d not in MODULES]
    out += [f"agent_core/{d}/：少了這一塊" for d in MODULES if d not in dirs]
    for d in dirs:
        init = os.path.join(ac, d, "__init__.py")
        doc = ast.get_docstring(ast.parse(open(init, encoding="utf-8").read())) if os.path.isfile(init) else None
        if not doc or not re.match(r"[^（\n]+（像機器人的[^）\n]+）：\S", doc):
            out.append(f"agent_core/{d}/：__init__.py 開頭要寫「<模組>（像機器人的<對應的>）：<做什麼>」")
        out += [f"agent_core/{d}/{x}/：模組的資料夾裡不再分資料夾" for x in sorted(os.listdir(os.path.join(ac, d)))
                if os.path.isdir(os.path.join(ac, d, x)) and x != "__pycache__"]
    return out


def t_modules():
    assert module_problems() == [], module_problems()
    with tempfile.TemporaryDirectory(prefix="integrity_modules_") as tmp:      # 放錯的擋得下：散在最外層、資料夾沒寫是哪一塊、不是九塊之一、資料夾裡再分
        ac = os.path.join(tmp, "agent_core")
        shutil.copytree(os.path.join(PROJECT, "agent_core"), ac, ignore=shutil.ignore_patterns("__pycache__"))
        open(os.path.join(ac, "loose.py"), "w").close()
        open(os.path.join(ac, MODULES[0], "__init__.py"), "w").close()
        os.makedirs(os.path.join(ac, MODULES[1], "more"))
        os.rename(os.path.join(ac, MODULES[2]), os.path.join(ac, "misc"))
        got = module_problems(tmp)
        assert [x.split("：")[0] for x in got] == ["agent_core/loose.py", "agent_core/misc/", f"agent_core/{MODULES[2]}/", f"agent_core/{MODULES[0]}/",
                                                  f"agent_core/{MODULES[1]}/more/"], got


def logs_literals(root=PROJECT, name=None):
    """harness 自己的紀錄資料夾（logs/）的名字只寫在 agent_core/common/settings.py（LOGS_DIRNAME、logs_path；待辦 #151「「logs」寫在二十幾個地方」）：
    程式（DEAD_SCAN_DIRS 與入口）把那個名字當路徑的一段（os.path.join 的參數、Path 的 /），或字串裡寫「<名字>/」的 → [(相對路徑, 行號, 字串)]。
    docstring 是給人看的說明、不算；docker 的 logs 指令、工作資料夾裡收來的機器人 logs 不是這個資料夾（不是 join 的一段、後面沒有 /），也不算。
    評測與簡報的腳本照舊寫自己的結果目錄，不在範圍裡。"""
    if name is None:
        with open(os.path.join(root, "agent_core", "common", "settings.py"), encoding="utf-8") as f:
            name = re.search(r'^LOGS_DIRNAME = "([^"]+)"', f.read(), re.M).group(1)
    slash, out = re.compile(r"(?<![\w.\-])" + re.escape(name) + "/"), []
    for path in _py_files(root, DEAD_SCAN_DIRS) + [p for p in (os.path.join(root, f) for f in REF_FILES if f.endswith(".py")) if os.path.isfile(p)]:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        docs, parts = _docstring_ids(tree), set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) == "join":
                parts.update(map(id, n.args))
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
                parts.update((id(n.left), id(n.right)))
        out += [(os.path.relpath(path, root), n.lineno, n.value[:60]) for n in ast.walk(tree)
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
                and ((n.value == name and id(n) in parts) or slash.search(n.value))]
    return sorted(out)


def t_logs_path():
    assert logs_literals() == [], logs_literals()
    with tempfile.TemporaryDirectory(prefix="integrity_logs_") as tmp:      # 擋得下：join 的一段、Path 的 /、字串裡的 logs/；docstring、docker 的指令、別的東西的 logs 不算
        os.makedirs(os.path.join(tmp, "agent_core", "common"))
        shutil.copy(os.path.join(PROJECT, "agent_core", "common", "settings.py"), os.path.join(tmp, "agent_core", "common"))
        with open(os.path.join(tmp, "agent_core", "x.py"), "w", encoding="utf-8") as f:
            f.write('"""存在 logs/x 底下"""\nimport os\nfrom pathlib import Path\n\n'
                    'A = os.path.join("r", "logs", "x")\nB = Path("r") / "logs"\nC = f"存在 {A}/logs/y"\nD = "見 logs/z"\n'
                    'E = ("logs", "ps")\nF = store.path("j", "logs")\nG = "robot_logs/a"\n')
        assert [x[1] for x in logs_literals(tmp)] == [5, 6, 7, 8], logs_literals(tmp)


def t_main_session_words():
    words = domain_words()
    assert {"repo_analysis", "調度系統", "容器", "ROS 2", "音檔"} <= words and not {"找檔案", "log"} & words, sorted(words)
    leaks = main_session_leaks()
    assert not leaks, "主 session 自己的字寫了領域的名稱（單一領域的事放那個領域）：" + "、".join(f"{w}（{at}）" for at, w in leaks[:12])
    with tempfile.TemporaryDirectory() as d:        # 掃描抓得到：埋的領域名稱、ROS2 寫在一起；共用的工具與包含它的英文字、待辦的那一節不算
        os.makedirs(os.path.join(d, "p"))
        with open(os.path.join(d, "p", "a.md"), "w", encoding="utf-8") as f:
            f.write("# x\n你是調度系統的助理；看 ROS2_topic 與 dialog、logs。找檔案。\n## Operations\n容器\n## 下一節\n")
        with open(os.path.join(d, "p", "b.md"), "w", encoding="utf-8") as f:
            f.write("說明\n<!-- @one -->\n查 log 檔\n<!-- @two -->\n容器\n")
        got = main_session_leaks(d, {"調度系統", "容器", "ROS 2", "log"}, (("p/a.md", None), ("p/b.md", ("one",))))
        assert sorted(got) == [("p/a.md", "ROS 2"), ("p/a.md", "調度系統"), ("p/b.md〈one〉", "log")], got

def _generator():
    spec = importlib.util.spec_from_file_location("make_dictionary", GENERATOR)
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


def _strings(x, at=""):
    """JSON 裡每一個字（鍵也算）→ (在哪裡, 字)。"""
    if isinstance(x, dict):
        for k, v in x.items():
            yield f"{at}/{k}", k
            yield from _strings(v, f"{at}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _strings(v, f"{at}[{i}]")
    elif isinstance(x, str):
        yield at, x


def t_dictionary():
    """調度系統的事件字典（框架討論紀錄第 5 節〈st2a〉規則 1、2）：git 裡的那一份筆數跟它記的〈怎麼讀〉一樣、沒有 IP、網址、email、密碼與 token 的值；
    本機有參考表（只留在本機）時照它重新產生要一模一樣（沒有手改、換了參考表有重新產生）。產生的程式：讀得了行內字串、共用字串（格式化的字、
    注音不算）、跳過的格與數字；只收五張表、不收「給維護的人」那一欄與其他的表；欄位寧可多收、不只是名稱的留原文；
    故意放的 IP、網址、密碼擋下來並指出哪一張哪一格；表頭多一欄、筆數跟〈怎麼讀〉不一樣也擋。
    拓譜欄位（框架討論紀錄第 5 節〈st3p〉）：個數跟它記的一樣；本機也有拓譜欄位表時一起重新產生；收中文名稱、型別、值的說法、指到哪一種、
    什麼物件才有、說明，不收狀態與預設值；一個欄位用在好幾種幾何各一筆；沒有 key、重複、讀不到、空的、夾了密碼都擋。"""
    gen = _generator()
    with open(DICTIONARY, encoding="utf-8") as f:
        text = f.read()
    d = json.loads(text)
    ev = d["events"]
    got = {"events": len(ev), "events_in_use": sum(e["in_use"] for e in ev.values()), "routes": len(d["routes"]),
           "errors": len(d["errors"]), "package_states": len(d["package_states"]), "params": len(d["params"])}
    assert got == d["source"]["counts"], (got, d["source"]["counts"])
    assert len(d["topology"]) == d["source"]["topology"]["fields"] and all(f.get("label") for f in d["topology"].values()), d["source"]
    leaks = [(at, kind) for at, s in _strings(d) for kind, _ in gen.sensitive(s)]
    assert not leaks, ("字典裡有不該進版控的字", leaks[:5])
    if os.path.isfile(gen.SOURCE) and os.path.isfile(gen.TOPOLOGY):
        again, problems = gen.build(gen.SOURCE, gen.TOPOLOGY)
        assert not problems and gen.dump(again) == text, \
            ("字典跟參考表、拓譜欄位表對不上：換了要重新產生（python3 docs/調度系統文件/make_dictionary.py），不要手改", problems[:5])
    with tempfile.TemporaryDirectory() as tmp:
        _dictionary_cases(gen, tmp)


def _topology_file(tmp, name, table):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(table if isinstance(table, str) else json.dumps(table, ensure_ascii=False))
    return path


def _dictionary_cases(gen, tmp):
    """產生的程式（假的參考表與拓譜欄位表；不用本機的原始檔）。"""
    role = {"key": "role", "geometry": ["Point"], "label": "功能", "type": "enum", "when": {"kind": ["DOCK"]}, "help": "停靠的點才有",
            "values": [{"value": "IN", "label": "進貨"}, {"value": "OUT", "label": "出貨（暫名）"}], "status": "新", "default": "IN"}
    ident = {"key": "id", "geometry": ["Point", "Polygon"], "label": "編號", "type": "int", "ref": None}
    near = {"key": "near", "geometry": ["Polygon"], "label": "靠近的點", "type": "id_list", "ref": "Point"}
    topo = _topology_file(tmp, "fields.json", {"fields": [role, ident, near]})
    fields, problems = gen.topology(topo)
    assert problems == [] and fields == {
        "Point:role": {"label": "功能", "type": "enum", "when": {"kind": ["DOCK"]}, "meaning": "停靠的點才有", "values": {"IN": "進貨", "OUT": "出貨（暫名）"}},
        "Point:id": {"label": "編號", "type": "int"}, "Polygon:id": {"label": "編號", "type": "int"},
        "Polygon:near": {"label": "靠近的點", "type": "id_list", "ref": "Point"}}, fields
    bad = [{"geometry": ["Point"], "label": "沒有 key"}, role, dict(role, help="帳號 password=Hunter2xyz")]
    assert gen.topology(_topology_file(tmp, "bad.json", {"fields": bad}))[1] == [
        "拓譜欄位表第 1 個欄位沒有 key 或 geometry", "拓譜欄位表 role：有密碼或 token 的值", "拓譜欄位表 Point:role 重複"], \
        gen.topology(_topology_file(tmp, "bad.json", {"fields": bad}))[1]
    assert gen.topology(_topology_file(tmp, "empty.json", {"fields": []})) == ({}, ["拓譜欄位表沒有欄位（fields）"])
    assert gen.topology(_topology_file(tmp, "broken.json", "{"))[1][0].startswith("拓譜欄位表讀不到")
    assert gen.topology(os.path.join(tmp, "none.json"))[1][0].startswith("拓譜欄位表讀不到")

    assert gen.read_xlsx(_xlsx({"表": [["a", None, 3], ["共用"]]}, shared=["共用"])) == {"表": [["a", "", "3"], ["共用"]]}
    assert gen.fields_of("task、robot、mode；改派另有 prev") == (["task", "robot", "mode", "prev"], "task、robot、mode；改派另有 prev")
    assert gen.fields_of(" robot、reason ") == (["robot", "reason"], None) and gen.fields_of("—") == ([], None)
    assert [gen.sensitive(s) for s in ("http://<主機>:8020/", "http://127.0.0.1:8020", "token_type: Bearer", "VDA 5050 2.0.0")] == [[]] * 4
    assert [k for k, _ in gen.sensitive("寄給 ops@example.com；Bearer eyJhbGciOiJIUzI1NiJ9.x")] == ["email", "金鑰"]
    book = {
        "事件": [["代碼", "哪一個部分", "等級", "說明", "什麼時候記（原文）", "欄位", "狀態", "給維護的人：規格編號"],
                 ["X_GO", "甲", "INFO", "車出發", "出發時", "robot、task", "使用中", "S-1"],
                 ["X_OLD", "甲", "WARN", "舊的", None, "robot（另有 reason）", "已移除（舊的紀錄才有）", "S-2"],
                 ["X_NOW", "乙", "INFO", "開機", "開機時", "—", "使用中"]],
        "工作包狀態": [["狀態", "網頁上的字", "意思", "哪些事件（webhook）會換成這個狀態", "取消（R4）", "處置（R5）", "已經結束", "之後可以怎麼做"],
                     ["running", "執行中", "在做", "step.started", "可以", "不能", "否", "做完是 completed"],
                     ["completed", "已完成", "做完", "completed", "不能", "不能", "是", "已經結束"],
                     ["操作", "看什麼", "回應"]],
        "錯誤代碼": [["代碼", "HTTP 狀態", "意思", "呼叫的一方該怎麼做", "哪些路由會回"], ["NOT_FOUND", 404, "沒有這一筆", "看 id", "GET /api/x"]],
        "HTTP 路由": [["服務", "方法", "路徑", "用途", "誰能用", "request", "response（成功）", "錯誤（狀態碼、代碼、什麼時候）", "給維護的人：規格與程式"],
                     ["網頁", "GET", "/api/x", "看 x", "登入", "沒有", "200 {x}", "404 NOT_FOUND", "x.py:1"],
                     ["平台 API", "GET", "/api/x", "看 x", "token", "沒有", "200 {x}", "—"]],
        "系統參數": [["在網頁哪裡改", "卡片", "參數（tuning.yaml 的路徑）", "中文名稱", "預設值", "單位、範圍", "說明"],
                    ["系統參數", "預測", "p0.speed", "速度", 0.7, "0.01～5", "預測用的速度"]],
        "怎麼讀": [["項目", "內容"], ["數量", "事件 3 種（使用中 2 種）；HTTP 路由 2 個；錯誤代碼 1 種；工作包狀態 2 種；系統參數 1 個"]]
                  + [[n, f"{n}（測試）"] for n in gen.NOTES],
        "憑證（MQTT）": [["檔", "用途"], ["ca.crt", "連 192.0.2.10 的憑證"]],          # 不收的表：裡面的位址不算
    }
    d, problems = gen.build(_xlsx(book, shared=["車出發", "robot、task", "執行中"]), topo)
    assert problems == [] and json.loads(gen.dump(d)) == d, problems
    assert d["topology"] == fields and d["source"]["topology"] == {"file": os.path.relpath(topo, gen.PROJECT), "fields": 4}, d["source"]
    assert d["events"] == {"X_GO": {"part": "甲", "level": "INFO", "meaning": "車出發", "when": "出發時", "fields": ["robot", "task"], "in_use": True},
                           "X_OLD": {"part": "甲", "level": "WARN", "meaning": "舊的", "when": "", "fields": ["robot", "reason"], "in_use": False,
                                     "fields_note": "robot（另有 reason）"},
                           "X_NOW": {"part": "乙", "level": "INFO", "meaning": "開機", "when": "開機時", "fields": [], "in_use": True}}, d["events"]
    assert d["package_states"] == {
        "running": {"label": "執行中", "meaning": "在做", "set_by": "step.started", "cancel": "可以", "action": "不能", "ended": False, "next": "做完是 completed"},
        "completed": {"label": "已完成", "meaning": "做完", "set_by": "completed", "cancel": "不能", "action": "不能", "ended": True, "next": "已經結束"}}, d
    assert d["errors"] == {"NOT_FOUND": {"http": "404", "meaning": "沒有這一筆", "caller": "看 id", "routes": "GET /api/x"}}, d["errors"]
    assert [(r["service"], r["errors"]) for r in d["routes"]] == [("網頁", "404 NOT_FOUND"), ("平台 API", "—")] and "x.py:1" not in str(d), d["routes"]
    assert d["params"] == {"p0.speed": {"where": "系統參數", "card": "預測", "name": "速度", "default": "0.7", "unit": "0.01～5", "meaning": "預測用的速度"}}
    assert d["notes"] == {n: f"{n}（測試）" for n in gen.NOTES} and d["source"]["counts"] == {
        "events": 3, "events_in_use": 2, "routes": 2, "errors": 1, "package_states": 2, "params": 1}, d["source"]
    bad = copy.deepcopy(book)
    bad["事件"][1][3] = "車出發，連 192.0.2.10"
    bad["HTTP 路由"][1][3] = "看 http://intranet.example:8080/x"
    bad["系統參數"][1][6] = "password=Hunter2xyz"
    d, problems = gen.build(_xlsx(bad), topo)
    assert d is None and problems == ["〈事件〉D2：有IP", "〈HTTP 路由〉D2：有網址", "〈系統參數〉G2：有密碼或 token 的值"], problems
    bad = copy.deepcopy(book)
    bad["錯誤代碼"][0].append("新的一欄")
    bad["怎麼讀"][1][1] = bad["怎麼讀"][1][1].replace("事件 3 種", "事件 4 種")
    d, problems = gen.build(_xlsx(bad), topo)
    assert d is None and "〈錯誤代碼〉多了「新的一欄」這幾欄：要不要收，改 make_dictionary.py 的 TABLES" in problems \
        and "〈怎麼讀〉寫 events 有 4 筆，表裡收到 3 筆" in problems, problems


def t_pushed_table():
    """推來的事件表（agent_core/retrieval/pushtable.py；使用者第八十三次之三）：專案裡的每一張都讀得到列、沒有寫錯的地方；欄的順序換了也認得；
    讀 Excel 只用標準函式庫（共用字串、跳過的格、空的列）；每一種寫錯的都指出第幾列、寫錯的不拿來對；條件寫得越多越先比、「否」的那一列也回、
    對不到回 None；少了表頭的欄、沒有那一張、壞的檔、讀不到字典都說原因；還沒選的只列現在在用的 WARN／ERROR；「壓住」（第八十八次）寫法同手冊的適用——
    寫了自己的代碼、字典沒有的代碼、那種事件沒有的欄位、看不懂的各指出，寫對的程式讀成代碼與條件；「要人處理」照原樣讀（背景監看排優先用）。"""
    from agent_core.common.config import PUSHED_NAME, PUSHED_SHEET
    from agent_core.retrieval import pushtable
    got = pushtable.tables(os.path.join(PROJECT, "skills_system"))
    assert got and all(t["rows"] and not t["problems"] for _, t in got), [(d, t["problems"][:3]) for d, t in got]
    with tempfile.TemporaryDirectory(prefix="integrity_pushed_") as tmp:
        folder = os.path.join(tmp, "demo")
        os.makedirs(folder)
        service = os.path.join(folder, "demo.service.json")
        with open(service, "w", encoding="utf-8") as f:
            json.dump({"track": {"dictionary": "words.json"}}, f)
        events = {"A_STOP": {"level": "WARN", "fields": ["unit", "reason"], "in_use": True}, "A_DOWN": {"level": "ERROR", "fields": ["unit"], "in_use": True},
                  "A_MIX": {"level": "WARN、INFO", "fields": ["unit"], "in_use": True}, "A_NOTE": {"level": "INFO", "fields": ["unit"], "in_use": True},
                  "A_OLD": {"level": "已移除", "fields": [], "in_use": False}, "A_LEFT": {"level": "ERROR", "fields": [], "in_use": True}}
        with open(os.path.join(folder, "words.json"), "w", encoding="utf-8") as f:
            json.dump({"events": events}, f)
        head = ["事件代碼", "啟用", "類別", "條件", "預設問題（最重要的一個）", "白話", "壓住（同一段時間）", "要人處理（調度系統自己的清單）"]   # 欄的順序跟專案的那一張不一樣
        rows = [head,
                ["A_STOP", "是", "車", "reason=jam、block", "{unit} 為什麼停？", "{unit} 停住"],         # 2
                ["A_STOP", "否", "車", "reason=off", "{unit} 離線了嗎？", ""],                          # 3 不另外問
                ["A_STOP", "是", "車", "", "{unit} 停了多久？", ""],                                    # 4 沒寫條件
                ["A_DOWN", "是", "系統", None, "哪裡壞了？", ""],                                        # 5 跳過的格
                [],                                                                                       # 6 空的列不算
                ["A_MIX", "要", "車", "", "{unit} 怎麼了？", ""],                                       # 7
                ["A_NOTE", "是", "車", "", "{unit} 怎麼了？", ""],                                      # 8
                ["A_OLD", "是", "車", "", "怎麼了？", ""],                                              # 9
                ["A_GONE", "是", "車", "", "怎麼了？", ""],                                             # 10
                ["a_bad", "是", "車", "", "怎麼了？", ""],                                              # 11
                ["A_DOWN", "是", "系統", "zone=1", "{robot} 在哪？", "{who}"],                         # 12
                ["A_DOWN", "是", "系統", "", "哪裡壞了", ""],                                          # 13
                ["A_STOP", "是", "車", "reason:jam", "{unit} 停了？", ""],                            # 14
                ["A_DOWN", "是", "系統", "unit=u9", "哪一台壞了？", "", "A_DOWN；A_STOP reason=jam", "S1 停滯"],   # 15 壓住自己
                ["A_STOP", "是", "車", "reason=slow", "{unit} 慢了？", "", "A_NONE"],                   # 16 字典沒有
                ["A_STOP", "是", "車", "reason=late", "{unit} 晚了？", "", "A_DOWN zone=1"],            # 17 那種事件沒有這個欄位
                ["A_STOP", "是", "車", "reason=bad", "{unit} 壞了？", "", "這不是代碼"],                 # 18 看不懂
                ["A_DOWN", "是", "系統", "unit=u8", "哪一台壞了？", "", "A_STOP reason=jam；A_MIX", "S2 離線"]]   # 19 寫對的

        def write(sheets, body=None):
            with open(os.path.join(folder, PUSHED_NAME), "wb") as f:
                f.write(body if body is not None else _xlsx(sheets, shared=["{unit} 為什麼停？"]).getvalue())
            return pushtable.load(folder)
        t = write({"說明": [["程式不讀"]], PUSHED_SHEET: rows})
        assert t["head"] == head and [r["n"] for r in t["rows"]] == [2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19], t["rows"]
        assert t["rows"][0]["ask"] == "{unit} 為什麼停？" and t["rows"][0]["where"] == {"reason": ["jam", "block"]} and t["rows"][3]["cond"] == "", t["rows"][:4]
        assert {r["n"]: r["problems"] for r in t["rows"] if r["problems"]} == {
            7: ["啟用寫「是」或「否」（現在是「要」）"],
            8: ["A_NOTE 的等級是 INFO（這張表只收 WARN、ERROR）"],
            9: ["A_OLD 在現在的版本沒有在用（字典的狀態：已移除）"],
            10: ["事件字典沒有 A_GONE"],
            11: ["事件代碼「a_bad」不像代碼（大寫英文、數字、底線）"],
            12: ["A_DOWN 的紀錄沒有 zone、robot、who 這個欄位（有：unit）"],
            13: ["預設問題要是問句（「？」結尾）", "跟第 5 列是同一個代碼與條件"],
            14: ["條件「reason:jam」看不懂（寫 欄位=值，好幾個值用「、」，好幾個條件用「，」）"],
            15: ["「壓住」寫了這一列自己的代碼 A_DOWN"], 16: ["「壓住」的 A_NONE 事件字典沒有"], 17: ["「壓住」的 A_DOWN 的紀錄沒有 zone 這個欄位"],
            18: ["「壓住」那一格：寫的「這不是代碼」看不懂（寫 代碼 欄位=值）"]}, t["rows"]
        assert t["problems"][0] == "第 7 列：啟用寫「是」或「否」（現在是「要」）" and len(t["problems"]) == 13, t["problems"]
        good = next(r for r in t["rows"] if r["n"] == 19)
        assert good["press"] == [{"code": "A_STOP", "where": {"reason": "jam"}}, {"code": "A_MIX", "where": {}}] and good["need"] == "S2 離線" \
            and next(r for r in t["rows"] if r["n"] == 2)["press"] == [] and next(r for r in t["rows"] if r["n"] == 2)["need"] == "", good
        hit = lambda code, fields: (pushtable.match(t, code, fields) or {}).get("n")      # noqa: E731
        assert [hit("A_STOP", {"reason": "jam", "unit": "u1"}), hit("A_STOP", {"reason": "block,jam"}), hit("A_STOP", {"reason": "off"}),
                hit("A_STOP", {"reason": "other"}), hit("A_STOP", {}), hit("A_DOWN", {"zone": "1"}), hit("A_MIX", {}), hit("A_LEFT", {}),
                hit("A_STOP", {"reason": "slow"}), hit("A_DOWN", {"unit": "u8"}), hit("A_DOWN", {"unit": "u9"})] == \
            [2, 2, 3, 4, 4, 5, None, None, 4, 19, 5], "細的先比、清單裡有一個就算、否的也回、寫錯的不拿來對（壓住寫錯的那一列也不拿來對）"
        assert pushtable.match(t, "A_STOP", {"reason": "off"})["on"] is False
        assert [u["code"] for u in t["unselected"]] == ["A_LEFT"], t["unselected"]
        assert write({PUSHED_SHEET: [["事件代碼", "啟用", "條件"], ["A_DOWN", "是", ""]]})["problems"] == ["〈推來的事件〉第 1 列（表頭）少了「預設問題」"]
        assert write({"別的": [head]})["problems"] == [f"{PUSHED_NAME} 沒有〈{PUSHED_SHEET}〉這一張"]
        broken = write(None, b"not a zip file")
        assert broken["rows"] == [] and broken["problems"][0].startswith(f"讀不到 {PUSHED_NAME}：不是讀得了的 xlsx"), broken["problems"]
        os.remove(service)
        blind = write({PUSHED_SHEET: rows})
        assert blind["problems"][0] == "這個領域的讀法檔（*.service.json）沒有寫事件字典（track.dictionary）：代碼與欄位沒有核對" and len(blind["rows"]) == 17 \
            and not any("字典沒有" in p for p in blind["problems"]), blind["problems"]
        os.makedirs(os.path.join(tmp, "other"))
        assert [d for d, _ in pushtable.tables(tmp)] == ["demo"] and pushtable.load(os.path.join(tmp, "other")) is None, "沒有放這張表的領域不列"


def phase_check_bad_args(text):
    """phase_check 的文字裡每一個 [PY, "evals/….py", "--參數", …]：給了、那一支的 --help 裡沒有的參數 → [(腳本, [參數])]。"""
    bad = []
    for script, rest in re.findall(r'\[PY,\s*"(evals/[\w/]+\.py)"(.*?)\]', text, re.S):
        flags = sorted(set(re.findall(r'"(--[\w-]+)"', rest)))
        if not flags:
            continue
        out = subprocess.run([sys.executable, "-B", os.path.join(PROJECT, script), "--help"], capture_output=True, text=True, timeout=120,
                             cwd=PROJECT, env=dict(os.environ, OLLAMA_HOST="127.0.0.1:9")).stdout
        missing = [x for x in flags if not re.search(r"(?<![\w-])" + re.escape(x) + r"(?![\w-])", out)]
        if missing:
            bad.append((script, missing))
    return bad


def t_phase_check_args():
    """phase_check 叫每一支評測時給的參數，那一支都認得：評測拿掉或改了參數、phase_check 沒跟著改時擋下——那幾行只有真模型的階段驗證
    （--model）才跑到，以前離線擋不到（2026-12-17：主對話評測拿掉 --modes，phase_check 還在給）。"""
    with open(os.path.join(PROJECT, "evals", "phase_check.py"), encoding="utf-8") as f:
        text = f.read()
    assert len(re.findall(r'\[PY,\s*"evals/', text)) >= 7, "phase_check 叫評測的寫法變了，這個檢查要跟著改"
    assert phase_check_bad_args(text) == [], phase_check_bad_args(text)
    planted = 'run([PY, "evals/chat/run.py", "--runs", "3",\n "--modes", "harness"])'
    assert phase_check_bad_args(planted) == [("evals/chat/run.py", ["--modes"])], "抓得到：給了評測不認得的參數（跨行也算）"


def t_baseline_save():
    sys.path.insert(0, os.path.join(PROJECT, "evals"))
    import phase_check as pc
    three = lambda *r: {"runs": 3, "passed": sum(r), "forbidden": 0, "median_s": 5, "results": list(r)}   # noqa: E731
    # 現在有效的情境照評測自己的清單：停用的（PAUSED）不算；主對話是 main 與 robust 兩組
    ops, chat = pc.active_scenarios("ops"), pc.active_scenarios("chat")
    paused = {s["id"] for s in sys.modules["scenarios"].PAUSED + sys.modules["scenarios_holdout"].PAUSED}
    assert ops and paused and not ops & paused, paused & ops
    assert chat == set(sys.modules["chat.scenarios"].SCENARIO_BY_ID) and not chat & ops, chat & ops   # 兩邊的 scenarios.py 沒有混
    real_active, real_base = pc.active_scenarios, pc.BASE
    pc.active_scenarios = lambda kind: {"ops": {"fs_a", "fs_b", "inv_c"}, "chat": {"c_a", "c_b"}}[kind]   # noqa: E731
    with tempfile.TemporaryDirectory() as d:
        pc.BASE = d
        try:
            def put(name, data):
                with open(os.path.join(d, name + ".json"), "w", encoding="utf-8") as f:
                    json.dump(data, f)
            ops_name, chat_name = f"ops_{pc.OPS_MODEL.replace(':', '-')}", f"chat_{pc.CHAT_MODEL.replace(':', '-')}"
            put(ops_name, {"current": {"label": "舊", "per": {"fs_a": three(1, 1, 1), "fs_b": three(1, 0, 1), "dk_d": three(0, 0, 0)}}})
            put(chat_name, {"label": "舊", "per": {"c_a": {"passed": 6, "runs": 6}, "c_gone": {"passed": 5, "runs": 6}}})
            # 只更新一部分：這次有跑的換成新的結果、記下是哪一次；沒跑的不動；停用、刪掉的（dk_d、c_gone）拿掉
            pc.save_baseline([{"kind": "ops", "key": "ops", "dirs": ["/x/20261117_ops_all_phase"], "per": {"fs_a": three(0, 1, 0)}},
                              {"kind": "chat", "key": "chat", "dirs": ["/x/20261117_AQ"], "per": {"c_b": {"passed": 3, "runs": 3}}}], "只跑一部分")
            per = pc.load_baseline(ops_name)["current"]["per"]
            assert set(per) == {"fs_a", "fs_b"} and per["fs_a"]["results"] == [0, 1, 0] and per["fs_a"]["since"].startswith("只跑一部分") \
                and per["fs_b"]["results"] == [1, 0, 1] and "since" not in per["fs_b"], per
            per = pc.load_baseline(chat_name)["per"]
            assert set(per) == {"c_a", "c_b"} and per["c_a"] == {"passed": 6, "runs": 6} and per["c_b"]["passed"] == 3 \
                and per["c_b"]["since"].startswith("只跑一部分"), per
            # 主對話的總分只跟基準裡同一組情境比（不是全部情境的總分）
            text, btxt, verdict, notes = pc.compare_chat({"per": {"c_a": {"passed": 1, "runs": 3}}})
            assert (text, btxt, verdict) == ("1/3", "6/6（同一組情境）", "⚠️") and notes == ["c_a：1/3（基準 6/6）"], (text, btxt, notes)
        finally:
            pc.active_scenarios, pc.BASE = real_active, real_base


def main():
    results = []

    def check(name, fn):
        try:
            fn()
            results.append((name, True, ""))
            print(f"✅ {name}")
        except Exception as e:   # noqa: BLE001
            results.append((name, False, traceback.format_exc()))
            print(f"❌ {name}：{e}")

    names = eval_names()
    pattern = _pattern(names)

    def t_names_extracted():
        # 從評測的來源取得到各種名稱（取不到的話下面兩項就是空的檢查）；協定名稱不在裡面
        kinds = set(names.values())
        for kind in ("機器人", "工作包", "錯誤碼", "站點", "交通管制區", "場域", "檔案", "容器", "映像", "設定名稱", "真實專案的答案"):
            assert kind in kinds, f"沒有取到「{kind}」：{sorted(kinds)}"
        for x in ("tb4", "WP_L2", "E1203", "組裝1", "充電區", "DemoPlant_A", "configs/robots.yaml",
                  "configs/nav/nav_params.yaml", "/etc/web_cache.conf", "ops_notes/2026-10-10.md", "web_cache", "talker_box",
                  "scratch_box", "ros2_humble", "ubuntu:24.04", "max_vel_x", "battery_low",
                  "spatio_temporal_scheduler.py", "/rf2o_odom", "TSK-S08"):
            assert x in names, f"沒有取到 {x}"
        assert "distribute" not in names, "真實專案只收答案裡的名稱，題目裡的不收"
        assert not ALLOWED & set(names), ALLOWED & set(names)

    def t_detects_planted():
        # 掃描真的抓得到：放一份含評測名稱的文件與程式，各抓到一次；中性的名稱、docstring 不算
        with tempfile.TemporaryDirectory() as d:
            doc = os.path.join(d, "x.md")
            with open(doc, "w", encoding="utf-8") as f:
                f.write("改一台的值加 `--after \"id: tb4\"`；派 amr_07 從 p0 到 p2；`docker_ctl status cam_driver`\n")
            src = os.path.join(d, "x.py")
            with open(src, "w", encoding="utf-8") as f:
                f.write('"""例：tb1"""\n\ndef f():\n    """tb2"""\n    return f"[ERROR] 例如 set configs/robots.yaml battery_low 18"\n')
            hits = find_leaks(pattern, docs=[doc], code=[src])
            got = sorted(h[2] for h in hits)
            assert got == ["battery_low", "configs/robots.yaml", "tb4"], hits

    def t_docs():
        hits = find_leaks(pattern, code=[])
        assert not hits, ("模型會讀的文件裡有評測世界的名稱（改成 <檔案>、<名稱> 或評測世界沒有的名稱）：\n"
                          + "\n".join(f"  {p}:{i}：{n}（{names[n]}）｜{ln}" for p, i, n, ln in hits))

    def t_code():
        hits = find_leaks(pattern, docs=[])
        assert not hits, ("程式回給模型的字串裡有評測世界的名稱（改成 <名稱> 或評測世界沒有的名稱）：\n"
                          + "\n".join(f"  {p}:{i}：{n}（{names[n]}）｜{ln}" for p, i, n, ln in hits))

    def t_templates():
        sys.path.insert(0, PROJECT)
        try:
            from agent_core.common import prompt_files
        finally:
            sys.path.remove(PROJECT)
        uses, unresolved = template_uses()
        missing, importers = unparsed_importers()
        assert importers and not missing, f"這幾個模組 import 了 prompt_files，檢查卻看不到它怎麼讀範本（寫法跟程式對不上了）：{missing}"
        assert not unresolved, "這幾處的範本路徑或段名靜態看不出來（段名用字串常數，或 a if … else b）：\n" + "\n".join(unresolved)
        bad = []
        for where, rel, sec, names in uses:
            if not prompt_files.exists(rel, sec):
                bad.append(f"{where}：prompts/{rel}" + (f" 沒有「{sec}」這一則" if sec else " 不存在"))
                continue
            if sec is None:
                continue
            text = prompt_files.sections(_read(os.path.join("prompts", rel)))[sec]
            missing = [n for n in sorted(names) if "{" + n + "}" not in text]
            if missing:
                bad.append(f"{where}：prompts/{rel}「{sec}」裡沒有 {'、'.join('{' + n + '}' for n in missing)}（程式填了，範本沒用到）")
        used = {(rel, sec) for _, rel, sec, _ in uses}
        for path in sorted(glob.glob(os.path.join(PROJECT, "prompts", "**", "*.md"), recursive=True)):
            rel = os.path.relpath(path, os.path.join(PROJECT, "prompts"))
            for sec in prompt_files.sections(_read(os.path.relpath(path, PROJECT))):
                if (rel, sec) not in used:
                    bad.append(f"prompts/{rel}「{sec}」沒有程式用到（拿掉，或接上程式）")
        assert not bad, "\n".join(bad)

    def t_loader():
        sys.path.insert(0, PROJECT)
        try:
            from agent_core.common import prompt_files
        finally:
            sys.path.remove(PROJECT)
        text = "給人看的說明\n<!-- @a -->\n\n  第一行 {v}\n  第二行\n\n\n<!-- @b -->\nJSON 例：{\"x\": 1}、{名稱}、{v}{w}\n"
        secs = prompt_files.sections(text)
        assert secs == {"a": "\n  第一行 {v}\n  第二行", "b": "JSON 例：{\"x\": 1}、{名稱}、{v}{w}"}, secs   # 開頭的空行留著、最後的換行不算
        assert prompt_files.fill(secs["b"], {"v": "{w}", "w": "W"}) == "JSON 例：{\"x\": 1}、{名稱}、{w}W"   # 一次填完；別的大括號照留
        with tempfile.TemporaryDirectory() as d:
            real = prompt_files.PROMPTS_DIR
            prompt_files.PROMPTS_DIR = d
            try:
                with open(os.path.join(d, "t.md"), "w", encoding="utf-8") as f:
                    f.write(text)
                assert prompt_files.load("t.md", "a", v="1") == "\n  第一行 1\n  第二行"
                assert prompt_files.load("t.md", "b", key="K", section="S", relpath="R") == secs["b"], "名稱叫 key、section、relpath 也行"
                assert prompt_files.load("t.md") == text, "整份檔案照原樣（不去頭尾）"
                assert prompt_files.load("t.md", "nope") == "" and prompt_files.load("none.md") == "" and prompt_files.load("none.md", "a") == ""
                assert prompt_files.exists("t.md", "a") and not prompt_files.exists("t.md", "c") and not prompt_files.exists("none.md")
                with open(os.path.join(d, "t.md"), "w", encoding="utf-8") as f:
                    f.write("<!-- @a -->\n改過了，大小也不一樣\n")
                os.utime(os.path.join(d, "t.md"), None)
                assert prompt_files.load("t.md", "a") == "改過了，大小也不一樣", "檔案改了就重讀（不用重新啟動）"
            finally:
                prompt_files.PROMPTS_DIR = real

    for name, fn in [("從評測的來源取得評測世界的名稱（機器人、工作包、站點、容器、檔案、設定…）；協定名稱不算", t_names_extracted),
                     ("掃描抓得到：文件與程式字串裡的評測名稱各抓到；中性的名稱、docstring 不算", t_detects_planted),
                     ("prompts、SKILLS.md、技能規格沒有評測世界的名稱", t_docs),
                     ("agent_core、vision、web_app 與技能腳本回給模型的字串沒有評測世界的名稱", t_code),
                     ("prompts/ 的範本跟程式對得上：用到的每一則都在、填的名稱範本裡都有、沒有沒人用的一則", t_templates),
                     ("讀範本（agent_core/common/prompt_files.py）：取一則、一次填完、讀不到回空字串、檔案改了就重讀", t_loader),
                     ("沒人用的程式：定義了卻沒有人用的函式、類別、常數，import 了卻沒用到的（清掉的舊路徑不要再累積）", t_dead_code),
                     ("文件寫的程式名稱（函式、常數、檔案）在程式裡找得到：改了程式漏改文件時擋下", t_doc_refs),
                     ("每個技能的規格都寫了必要性與通用性（讀哪個系統、通用還是專用、專用的理由；〈技能撰寫規範〉第 0 節）", t_skill_review),
                     ("階段驗證的維運比對：只跑一部分時跟基準裡同一組情境的每一次比", t_ops_compare),
                     ("存基準（維運與主對話）：只換這次有跑的情境、其他不動，停用與刪掉的情境拿掉；主對話的總分跟同一組情境比", t_baseline_save),
                     ("主對話的檢查：問現在的狀態，docker_ctl status 也算重新查（記憶裡有舊觀察的那一題也是）；沒有重新查的照舊不過", t_chat_rerun_tools),
                     ("評測程式設定 agent 的工作目錄時，都一起設定本機檔案技能的可用範圍（HARNESS_FS_ROOT）", t_eval_fs_root),
                     ("程式核對後交回的提醒：接進主對話的每一個地方（CLI、Web、評測的迴圈）都用系統的角色（program_message）", t_reply_check_role),
                     ("phase_check 叫每一支評測時給的參數，那一支都認得（看 --help）：評測改了參數、phase_check 沒跟著改時擋下", t_phase_check_args),
                     ("通用性（規劃書 0.2）：agent_core 的程式連註解都沒有系統的事件代碼與評測世界的車、站的名字；掃描抓得到埋的", t_generality),
                     ("技能書的資料夾：一個領域一個資料夾、檔名固定（手冊、資料地圖、流程卡、讀法檔、字典）；散到別的資料夾、叫別的名字的擋下", t_domain_folders),
                     ("一個模組一個資料夾（框架討論紀錄〈系統框架〉）：agent_core 的程式都在九塊的資料夾裡、每一塊開頭寫是哪一塊；散在外面、沒寫、多一塊、再分資料夾的擋下", t_modules),
                     ("harness 的紀錄資料夾（logs/）的名字只寫在 settings.py（LOGS_DIRNAME、logs_path；待辦 #151）：程式裡把它當路徑的一段、字串裡寫 logs/ 的擋下；docstring、docker 的 logs 指令不算", t_logs_path),
                     ("主 session 自己的字（角色、對話的規則、第一關、動態區、對話手冊與拓樸）不寫領域的名稱（從每個領域的標題取；共用的工具不算；〈Operations〉待辦 #101）；掃描抓得到埋的", t_main_session_words),
                     ("調度系統的事件字典：筆數跟〈怎麼讀〉一樣、沒有 IP、網址、email、密碼與 token 的值、跟本機的參考表與拓譜欄位表一致；"
                      "產生的程式讀得了 xlsx、只收五張表、擋得住故意放的位址與密碼、多一欄與筆數不對；拓譜欄位收對、擋得住沒有 key、重複、讀不到",
                      t_dictionary),
                     ("推來的事件表（Excel）：專案裡的沒有寫錯的地方；每一種寫錯的指出第幾列、不拿來對；細的條件先比、否的也回；少了欄、沒有那一張、壞的檔、讀不到字典都說原因",
                      t_pushed_table)]:
        check(name, fn)
    failed = [r for r in results if not r[1]]
    for name, _, tb in failed:
        print(f"\n---- {name} ----\n{tb}")
    print(f"\n{len(results) - len(failed)}/{len(results)} 通過")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
