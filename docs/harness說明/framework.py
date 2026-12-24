"""第 0 章「程式框架與所有文件」的資料（不是專案的程式；deck_data.py 叫它，圖由 build_deck.py 直接畫在投影片上）：程式分幾組、文件分幾組，
誰叫誰、誰讀哪一份、誰寫哪裡、哪一份人看的文件寫哪一塊——每一條線都要在現在的檔案裡找得到那一行（找不到就停）；新加的程式檔或文件
沒有分到組也停（圖不會漏）。給 AI 的字（prompts/）誰讀是照程式裡的檔名找出來的，不是手寫的；每一份都要有人讀。
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))

# 程式：一組一個框（key, 名稱, 誰判斷, 一句話, [檔案]）；每一個程式檔都要在某一組（照順序，先對到的算）；SHORT 是圖上「誰讀」寫的簡稱
CODE = [
    ("web", "網頁", "程式", "對話、執行過程、模型與參數；背景的追蹤與提醒", ["web_app/*.py", "web_app/static/*", "web_console.py"]),
    ("main", "主對話", "AI", "第一關挑一種、問先前的照拓樸答；組 prompt、叫模型、讀回覆", ["agent_core/agent.py", "agent_core/gate.py",
                                                         "agent_core/convmap.py", "agent_core/roster.py", "agent_core/stopping.py",
                                                         "agent_core/conversation.py", "agent_core/prompt.py",
                                                         "agent_core/protocol.py", "agent_core/turn.py", "agent_core/tool_use_index.py",
                                                         "agent_core/schemas.py", "agent_core/model_caps.py", "agent_core/limits.py", "agent_core/cli.py",
                                                         "Agent_Runner.py"]),
    ("task", "交辦與領域 session", "AI", "照手冊做；手冊沒有的才選技能自己查", ["agent_core/orchestrator.py", "agent_core/domain_session.py", "agent_core/handbook.py", "agent_core/gaps.py"]),
    ("skill", "技能", "程式", "照規格執行、確認關卡；問車在哪；「/」直接叫", ["agent_core/dispatch.py", "agent_core/guard.py", "agent_core/skill_spec.py",
                                                       "agent_core/direct.py", "agent_core/status.py",
                                                       "agent_core/composite.py", "agent_core/edg.py", "skills_system/scripts/*.py"]),
    ("extract", "提煉", "AI", "結果太長時分段摘、程式核對", ["agent_core/extract.py", "agent_core/tool_summary.py"]),
    ("check", "回報與核對", "程式", "出處照存檔與收據核對；沒做卻說做了", ["agent_core/answers.py", "agent_core/turn_guard.py"]),
    ("archive", "存檔與回憶", "程式", "#編號、收據、一句話一份、請它記住的、壓縮", ["agent_core/archive.py", "agent_core/jobstore.py", "agent_core/cases.py", "agent_core/memory.py", "agent_core/compression.py",
                                                       "agent_core/trajectory.py", "agent_core/perf.py"]),
    ("track", "追蹤、狀態記憶、提醒", "程式＋AI", "照流程卡等、每秒記住車、時機到了說", ["agent_core/tracking.py", "agent_core/livestate.py", "agent_core/places.py",
                                                                "agent_core/geometry.py", "agent_core/flowcards.py", "agent_core/eventdb.py",
                                                                "agent_core/hear.py"]),
    ("pushed", "推來的事件", "程式＋AI", "照手冊查、照地圖找改了什麼（還沒接上網頁）", ["agent_core/pushed.py", "agent_core/playbook.py", "agent_core/datamap.py",
                                                                                "agent_core/asked.py"]),
    ("base", "設定與讀字", "程式", "常數與改過的設定；讀 prompts/、知識文件通用的讀法（大家都用，不畫線）", ["agent_core/config.py", "agent_core/settings.py", "agent_core/prompt_files.py",
                                                                     "agent_core/knowledge.py", "agent_core/__init__.py"]),
    ("vision", "看圖與聽（凍結）", "AI", "切塊放大、語音轉文字", ["vision/*.py"]),
    ("evals", "評測與守門", "程式", "自我測試、真模型評測、模擬調度系統、完整性檢查", ["evals/**/*.py"]),
]
SHORT = {"web": "網頁", "main": "主對話", "task": "交辦", "skill": "技能", "extract": "提煉", "check": "核對", "archive": "存檔",
         "track": "追蹤", "pushed": "推來", "base": "設定", "vision": "看圖", "evals": "評測"}
NOT_WIRED = ("pushed",)   # 寫好、量過，還沒接上網頁（圖上畫虛線）
CODE_SCOPE = ["agent_core/*.py", "web_app/*.py", "web_app/static/*", "vision/*.py", "skills_system/scripts/*.py", "*.py"]

# 程式讀的文件（執行時）：(key, 名稱, 哪一包, [檔案])
RUNTIME = [
    ("p_agent", "主對話的身分", "給 AI 的字", ["prompts/AGENT.md"]),
    ("p_harness", "harness 的字", "給 AI 的字", ["prompts/harness/*.md"]),
    ("p_domain", "領域 session 的字", "給 AI 的字", ["prompts/domain/*.md"]),
    ("p_extract", "提煉與壓縮的字", "給 AI 的字", ["prompts/extract/*.md", "prompts/summary/*.md"]),
    ("p_edg", "低階執行器的字", "給 AI 的字", ["prompts/edg/*.md"]),
    ("p_vision", "看圖的字", "給 AI 的字", ["prompts/vision/*.md"]),
    ("s_index", "技能索引、領域清單、對話手冊與對話知識拓樸", "技能說明", ["skills_system/SKILLS.md", "skills_system/DOMAIN.md", "skills_system/conversation.md",
                                                          "skills_system/conversation_map.md"]),
    ("s_domain", "每個領域的說明", "技能說明", ["skills_system/*/SKILLS.md"]),
    ("s_tools", "技能的規格", "技能說明", ["skills_system/tools/*.md"]),
    ("s_composite", "有骨架的技能", "技能說明", ["skills_system/repo_analysis/*.md"]),
    ("k_service", "讀法檔", "系統的知識", ["skills_system/*/*.service.json"]),
    ("k_map", "資料地圖（知識拓樸）與事件字典", "系統的知識", ["skills_system/*/MAP.md", "skills_system/*/dictionary.json"]),
    ("k_flow", "流程卡", "系統的知識", ["skills_system/*/FLOWS.md"]),
    ("k_book", "領域手冊（推來的事件、人問的事）", "系統的知識", ["skills_system/*/HANDBOOK.md"]),
]
RUNTIME_SCOPE = ["prompts/**", "skills_system/**"]

# 人看的文件：(key, 名稱, 寫什麼, 什麼時候改, [檔案])
HUMAN = [
    ("h_entry", "入口", "專案是什麼、合作的規矩；做到哪、下一步", "每一段做完", ["README.md", "CLAUDE.md", "docs/接續開發說明.md"]),
    ("h_now", "怎麼改、怎麼測", "給 AI 的字放哪裡、技能怎麼寫、測試怎麼跑", "改了程式就改（完整性檢查擋）",
     ["prompts/README.md", "evals/README.md", "evals/*/README.md", "doc/技能撰寫規範.md"]),
    ("h_why", "為什麼、量到什麼", "每一步的設計、實測數字、已知限制；查過的業界做法與論文（跟我們對照）", "量完一步；查了新的資料",
     ["doc/設計筆記與已知限制.md", "docs/參考資料/**"]),
    ("h_plan", "討論與計畫", "每一輪的討論與決定、跑之前寫的規則、調度系統的規劃", "每一輪討論", ["docs/框架討論紀錄.md", "docs/調度系統資訊統整規劃書.md", "doc/長期願景.md", "docs/roadmap/*"]),
    ("h_todo", "還沒做的、收起來的", "記下來還沒做的；收起來的在 git 的哪裡", "記下來、收起來的時候", ["doc/待辦清單.md", "doc/收起來的部分.md"]),
    ("h_decks", "簡報（系統怎麼運作）", "harness 系統說明、調度系統剪報、看圖的說明，與產生它們的程式", "改了程式重產；改了流程重錄",
     ["docs/harness說明/*", "docs/調度系統剪報/*", "docs/視覺模態*", "docs/images/**"]),
    ("h_source", "調度系統自己的文件", "使用說明、參考表（原檔不進版控）；產生事件字典的程式", "調度系統改版", ["docs/調度系統文件/*"]),
]
HUMAN_SCOPE = ["*.md", "doc/**", "docs/**", "prompts/README.md", "evals/README.md", "evals/*/README.md"]  # evals 底下更深的是評測的資料

# 技能說明與系統的知識誰讀：(文件, 讀它的程式, 那一行的字, 讀來做什麼)；給 AI 的字誰讀照檔名找（prompt_reads）
READS = [
    ("skills_system/SKILLS.md", "agent_core/agent.py", 'os.path.join(self.base_path, "SKILLS.md")', "主對話的技能索引"),
    ("skills_system/DOMAIN.md", "agent_core/orchestrator.py", "os.path.join(base_path, DOMAIN_INDEX_NAME)", "領域清單 → 主對話的「交辦」一節"),
    ("skills_system/conversation.md", "agent_core/gate.py", "os.path.join(base, CONVERSATION_NAME)", "對話手冊 → 第一關的清單與做法"),
    ("skills_system/conversation_map.md", "agent_core/convmap.py", "os.path.join(base, CONVERSATION_MAP_NAME)", "對話知識拓樸 → 第一關的目錄、問先前的載入哪幾節"),
    ("skills_system/*/SKILLS.md", "agent_core/composite.py", 'os.path.join(base_path, name, "SKILLS.md")', "領域的說明、做法、技能清單"),
    ("skills_system/repo_analysis/*.md", "agent_core/composite.py", "os.path.join(base_path, name, rel)", "有骨架的技能的規格"),
    ("skills_system/tools/*.md", "agent_core/agent.py", 'os.path.join(self.base_path, "tools")', "技能的規格（「/」直接叫的清單、用法與參數）"),
    ("skills_system/tools/*.md", "agent_core/domain_session.py", 'os.path.join(self.agent.tools_dir, f"{tool}.md")', "領域 session 選了技能，給它看規格"),
    ("skills_system/tools/*.md", "agent_core/composite.py", 'os.path.join(tools_dir, f"{t}.md")', "領域的技能清單裡每一個都要有規格"),
    ("skills_system/*/*.service.json", "skills_system/scripts/_api_common.py", "def service_files", "每個領域的讀法檔；api_query 照它查"),
    ("skills_system/*/*.service.json", "agent_core/eventdb.py", "def load(", "事件資料庫的讀法"),
    ("skills_system/*/*.service.json", "agent_core/places.py", "def load(", "車與點的欄位、怎麼說"),
    ("skills_system/*/*.service.json", "agent_core/gate.py", 'tracking.setup(self.base_path, d["roster"])', "第一關先查句子裡的名字"),
    ("skills_system/*/*.service.json", "web_app/track.py", "api_common.service_files(base)", "有 track 一節的，一份一組追蹤"),
    ("skills_system/*/MAP.md", "agent_core/datamap.py", "knowledge.files(base, MAP_NAME)", "地圖的每一節與「關係」"),
    ("skills_system/*/dictionary.json", "agent_core/tracking.py", 'track.get("dictionary")', "事件代碼的意思"),
    ("skills_system/*/FLOWS.md", "agent_core/flowcards.py", "knowledge.files(base, FLOWS_NAME)", "流程卡"),
    ("skills_system/*/HANDBOOK.md", "agent_core/playbook.py", "knowledge.files(base, HANDBOOK_NAME)", "手冊第一部分：推來的事件"),
    ("skills_system/*/HANDBOOK.md", "agent_core/handbook.py", "def load(", "手冊第二部分：人問的事"),
]

# 程式寫的存檔（logs/ 底下）：(存檔, 寫它的程式, 那一行的字)
WRITES = [
    ("tool_results/：#編號＋收據", "agent_core/archive.py", '"logs", TOOL_RESULTS_DIRNAME'),
    ("domain_jobs/：領域 session 每一步", "agent_core/domain_session.py", '"logs", DOMAIN_JOBS_DIRNAME'),
    ("extract_jobs/：提煉每一段", "agent_core/extract.py", '"logs", EXTRACT_JOBS_DIRNAME'),
    ("edg_jobs/：低階執行器的修正", "agent_core/edg.py", '"logs", EDG_JOBS_DIRNAME'),
    ("plan_jobs/：推來的事件", "agent_core/pushed.py", '"logs", PLAN_JOBS_DIRNAME'),
    ("tracking/：每一包的進度與通知", "web_app/track.py", '"logs", "tracking"'),
    ("remind_jobs/：每一句用說的設的提醒", "web_app/track.py", '"logs", REMIND_JOBS_DIRNAME'),
    ("direct_jobs/：每一次「/」直接叫", "agent_core/direct.py", '"logs", DIRECT_JOBS_DIRNAME'),
    ("gate_jobs/：第一關的每一句", "agent_core/gate.py", '"logs", GATE_JOBS_DIRNAME'),
    ("cases/：一句話一份、有問題的整包", "agent_core/cases.py", '"logs", CASES_DIRNAME'),
    ("memory.json：請它記住的事（原話）", "agent_core/memory.py", '"logs", MEMORY_NAME'),
    ("asked_jobs/：問出了什麼事（還沒用）", "skills_system/scripts/handbook_check_cmd.py", '"logs", ASKED_JOBS_DIRNAME'),
    ("summary_*.md：對話的摘要", "agent_core/compression.py", 'f"summary_{timestamp}.md"'),
    ("trajectory.jsonl：每一次執行", "agent_core/trajectory.py", "os.path.join(log_dir, TRAJECTORY_LOG)"),
    ("perf.jsonl：每一次叫模型多久", "agent_core/perf.py", "os.path.join(log_dir, PERF_LOG)"),
]

# 誰叫誰（執行的路）：(從, 到, 說明, 檔案, 那一行的字)；「系統」是調度系統（只讀）
FLOWS = [
    ("web", "main", "一句話進來", "web_app/flows.py", "ai_msg = agent.ask_ai()"),
    ("web", "skill", "「/」直接叫", "web_app/flows.py", "out = agent.run_direct(message"),
    ("main", "task", "交辦", "agent_core/dispatch.py", "return self.run_task(action)"),
    ("task", "skill", "執行選的技能", "agent_core/domain_session.py", "self.agent._run_tool_once("),
    ("task", "check", "報告的出處", "agent_core/domain_session.py", "from . import answers"),
    ("skill", "extract", "結果太長", "agent_core/tool_summary.py", "Extraction(self, kind, sources"),
    ("skill", "archive", "結果存成 #編號", "agent_core/dispatch.py", "self._record_trajectory(script_name, clean_args, output_text"),
    ("skill", "vision", "看圖的技能", "skills_system/scripts/image_inspect_cmd.py", "from vision import DEFAULT_MODEL, VisionError, analyze"),
    ("web", "vision", "附圖、說話", "web_app/flows.py", "from vision import ("),
    ("web", "track", "背景每秒", "web_app/track.py", "from agent_core import hear, tracking"),
    ("pushed", "task", "請領域 session 給建議", "agent_core/pushed.py", "domain_session.DomainSession(self"),
    ("skill", "系統", "api_query（唯讀）", "skills_system/scripts/_api_common.py", "urllib.request.urlopen(urllib.request.Request(url"),
    ("track", "系統", "事件資料庫、網頁（唯讀）", "agent_core/eventdb.py", "psycopg2.connect("),
]

# 人看的文件寫哪一塊：(文件的組, 寫的那一包或那一組, 那一份文件裡要有的字)
EXPLAINS = [
    ("h_now", "程式框架", "agent_core/"),
    ("h_now", "給 AI 的字", "prompt_files"),
    ("h_why", "程式框架", "agent_core/"),
    ("h_plan", "程式框架", "agent_core/"),
    ("h_decks", "程式框架", "deck_data.py"),
    ("h_source", "系統的知識", "make_dictionary.py"),
    ("h_entry", "h_decks", "docs/harness說明/"),
    ("h_entry", "h_plan", "docs/框架討論紀錄.md"),
]


def read(rel):
    with open(os.path.join(P, rel), encoding="utf-8") as f:
        return f.read()


def tracked():
    """進版控的，加上還沒進、但沒被 .gitignore 擋的（圖跟著工作中的檔案）。"""
    out = subprocess.run(["git", "-C", P, "-c", "core.quotepath=off", "ls-files", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    return [x for x in out if x and os.path.exists(os.path.join(P, x))]


def match(path, pats):
    """glob 的 * 不跨資料夾、** 跨。"""
    for pat in pats:
        rx = re.escape(pat).replace(r"\*\*", "§").replace(r"\*", "[^/]*").replace("§", ".*")
        if re.fullmatch(rx, path):
            return True
    return False


def group_of(path, groups):
    return next((g[0] for g in groups if match(path, g[-1])), None)


def find(rel, needle):
    """rel 裡第一個含 needle 的那一行的行號；找不到就停。"""
    for n, line in enumerate(read(rel).splitlines(), 1):
        if needle in line:
            return n
    sys.exit(f"[ERROR] {rel} 找不到「{needle}」：程式改了，framework.py 的線要跟著改")


def prompt_reads(code_files):
    """prompts/ 每一份（README 以外）→ [(讀它的程式, 行號)]：照程式裡寫的檔名找（"harness/hear.md"、read_prompt("worker.md")、"AGENT.md"）。"""
    out = {}
    for rel in sorted(x for x in tracked() if x.startswith("prompts/") and x.endswith(".md") and not x.endswith("README.md")):
        inner = rel[len("prompts/"):]
        needles = [f'"{inner}"']
        if inner.startswith("extract/"):
            needles.append(f'read_prompt("{os.path.basename(inner)}"')
        hits = []
        for f in code_files:
            if not f.endswith(".py"):
                continue
            for n, line in enumerate(read(f).splitlines(), 1):
                if any(nd in line for nd in needles) and not line.strip().startswith("#"):
                    hits.append((f, n))
        if not hits:
            sys.exit(f"[ERROR] {rel} 沒有程式讀（找不到 {needles}）：沒人用就刪掉，或 framework.py 的找法要補")
        out[rel] = hits
    return out


def files_text(files):
    """一組程式的檔案寫成一段：同一個資料夾的併成「資料夾/：a、b」（.py 拿掉）；一個資料夾 12 支以上、或分散在 6 個以上的資料夾，寫支數。"""
    dirs = {}
    for f in files:
        dirs.setdefault(os.path.dirname(f), []).append(os.path.basename(f)[:-3] if f.endswith(".py") else os.path.basename(f))
    if len(dirs) > 6:
        tops = sorted({d.split("/")[1] for d in dirs if d.count("/") >= 1})
        return f"{os.path.commonpath(list(dirs))}/ 底下 {len(files)} 支：" + "、".join(tops)
    return "；".join((f"{d}/：" if d else "") + (f"{len(n)} 支" if len(n) >= 12 else "、".join(n)) for d, n in dirs.items())


def where(files):
    """一組文件放在哪：同一個資料夾 4 份以上寫「資料夾/：N 份」，其他寫檔名（skills_system/ 拿掉）。"""
    dirs = {}
    for f in files:
        dirs.setdefault(os.path.dirname(f), []).append(f)
    out = []
    for dn, fs in dirs.items():
        out += [f"{dn}/：{len(fs)} 份"] if len(fs) >= 4 else [f[len("skills_system/"):] if f.startswith("skills_system/") else f for f in fs]
    return out


def build():
    files = tracked()
    code_files = [f for f in files if match(f, CODE_SCOPE)]
    lost = [f for f in code_files if group_of(f, CODE) is None]
    docs = [f for f in files if (match(f, RUNTIME_SCOPE) or match(f, HUMAN_SCOPE)) and not match(f, ["skills_system/scripts/*"])]
    lost += [f for f in docs if group_of(f, RUNTIME) is None and group_of(f, HUMAN) is None]
    if lost:
        sys.exit("[ERROR] 這幾個檔案沒有分到組，framework.py 的 CODE、RUNTIME 或 HUMAN 要加：" + "、".join(lost))
    if set(SHORT) != {g[0] for g in CODE}:
        sys.exit("[ERROR] SHORT 要跟 CODE 的組一樣")
    code = [{"key": k, "name": n, "short": SHORT[k], "who": w, "say": s, "wired": k not in NOT_WIRED,
             "files": [f for f in files if group_of(f, CODE) == k]} for k, n, w, s, _ in CODE]
    runtime = [{"key": k, "name": n, "pkg": pkg, "files": [f for f in docs if group_of(f, RUNTIME) == k and group_of(f, HUMAN) is None]}
               for k, n, pkg, _ in RUNTIME]
    human = [{"key": k, "name": n, "what": w, "when": t, "files": [f for f in docs if group_of(f, HUMAN) == k]} for k, n, w, t, _ in HUMAN]
    for g in code + runtime + human:
        if not g["files"]:
            sys.exit(f"[ERROR] 「{g['name']}」一個檔案都沒有：分組要跟著改")
    reads = []
    for doc, refs in prompt_reads(code_files).items():
        reads += [{"doc": doc, "by": f, "line": n, "what": ""} for f, n in refs]
    for doc, f, needle, what in READS:
        if not any(match(x, [doc]) for x in docs):
            sys.exit(f"[ERROR] 沒有符合 {doc} 的文件")
        reads.append({"doc": doc, "by": f, "line": find(f, needle), "what": what})
    for r in reads:
        r["from"] = group_of(r["by"], CODE)
        r["to"] = group_of(r["doc"], RUNTIME) or next(k for k, *_, pats in RUNTIME if any(match(x, pats) for x in docs if match(x, [r["doc"]])))
    unread = [g["name"] for g in runtime if not any(r["to"] == g["key"] for r in reads)]
    if unread:
        sys.exit(f"[ERROR] 沒有程式讀：{'、'.join(unread)}")
    writes = [{"what": w, "by": f, "line": find(f, nd), "from": group_of(f, CODE)} for w, f, nd in WRITES]
    flows = [{"a": a, "b": b, "say": say, "ref": f"{f}:{find(f, nd)}"} for a, b, say, f, nd in FLOWS]
    explains = []
    for h, target, needle in EXPLAINS:
        g = next(x for x in human if x["key"] == h)
        hit = next(((f, n) for f in g["files"] if f.endswith(".md") for n, line in enumerate(read(f).splitlines(), 1) if needle in line), None)
        if hit is None:
            sys.exit(f"[ERROR] 「{g['name']}」的文件裡找不到「{needle}」：它寫的那一塊變了，EXPLAINS 要跟著改")
        explains.append({"from": h, "to": target, "ref": f"{hit[0]}:{hit[1]}"})
    for g in code:
        g["text"] = files_text(g["files"])
    for g in runtime + human:
        g["text"] = "、".join(where(g["files"]))
    return {"code": code, "runtime": runtime, "human": human, "reads": reads, "writes": writes, "flows": flows, "explains": explains}


if __name__ == "__main__":
    got = build()
    print(len(got["reads"]), "條讀", len(got["writes"]), "條寫", len(got["flows"]), "條叫", len(got["explains"]), "條寫哪一塊")
