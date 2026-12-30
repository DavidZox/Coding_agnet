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

# 程式：一個模組一個框（key, 名稱, 誰判斷, 一句話, [檔案]）——agent_core/ 一個模組一個資料夾（框架討論紀錄〈系統框架〉），另外兩組是看圖（凍結）與評測；
# 每一個程式檔都要在某一組（照順序，先對到的算）；SHORT 是圖上「誰讀」寫的簡稱
CODE = [
    ("interface", "介面", "程式", "收一句話、顯示回答與按鈕；設定頁（含啟用的領域）、原始文本、定期檢查；指令列；換主機的檢查", ["web_app/*.py", "web_app/static/*", "web_console.py", "Agent_Runner.py",
                                                                   "agent_core/interface/*.py"]),
    ("main", "主 session", "AI", "第一關挑一種、交給誰；缺資訊先問人；挑到關著的領域由程式回", ["agent_core/main_session/*.py"]),
    ("domain", "領域 session", "AI", "照領域手冊的一節做，寫成一兩句；沒有的才自己選技能", ["agent_core/domain_session/*.py"]),
    ("skill", "技能", "程式", "照規格執行、會改東西的先問人；「/」直接叫", ["agent_core/execution/*.py", "skills_system/scripts/*.py"]),
    ("retrieval", "檢索", "程式", "AI 看到之前先查：說到的是什麼、現在怎樣", ["agent_core/retrieval/*.py"]),
    ("background", "背景監看", "程式＋AI", "照流程卡等、時機到了說；定期看系統的清單與你加的幾項；人問出了什麼事照排查手冊查", ["agent_core/background/*.py"]),
    ("check", "核對", "程式＋AI", "出處、號碼、名字照結果核對；太長先摘", ["agent_core/verification/*.py"]),
    ("records", "紀錄與記憶", "程式", "#編號、一句話一份、原始紀錄、請它記住的、壓縮；遮名稱（打包）", ["agent_core/records/*.py"]),
    ("common", "設定與共用", "程式", "常數與改過的設定；讀 prompts/ 與知識文件（大家都用，不畫線）", ["agent_core/common/*.py", "agent_core/__init__.py"]),
    ("vision", "看圖與聽（凍結）", "AI", "切塊放大、語音轉文字", ["vision/*.py"]),
    ("evals", "評測與守門", "程式", "自我測試、真模型評測、模擬調度系統、完整性檢查", ["evals/**/*.py"]),
]
SHORT = {"interface": "介面", "main": "主 session", "domain": "領域", "skill": "技能", "retrieval": "檢索", "background": "背景", "check": "核對",
         "records": "紀錄", "common": "設定", "vision": "看圖", "evals": "評測"}
NOT_WIRED = ()   # 整組寫好、還沒接上網頁的（圖上畫虛線）；推來的事件 2026-12-27 收起來（git 5a259be），現在沒有
CODE_SCOPE = ["agent_core/*.py", "agent_core/*/*.py", "web_app/*.py", "web_app/static/*", "vision/*.py", "skills_system/scripts/*.py", "*.py"]

# 程式讀的文件（執行時）：(key, 名稱, 哪一包, [檔案])
RUNTIME = [
    ("p_agent", "主對話的身分", "給 AI 的字", ["prompts/AGENT.md"]),
    ("p_harness", "harness 的字", "給 AI 的字", ["prompts/harness/*.md"]),
    ("p_domain", "領域 session 的字", "給 AI 的字", ["prompts/domain/*.md"]),
    ("p_extract", "提煉與壓縮的字", "給 AI 的字", ["prompts/extract/*.md", "prompts/summary/*.md"]),
    ("p_edg", "低階執行器的字", "給 AI 的字", ["prompts/edg/*.md"]),
    ("p_vision", "看圖的字", "給 AI 的字", ["prompts/vision/*.md"]),
    ("s_index", "技能索引、領域清單、對話手冊與對話知識拓樸", "技能說明", ["skills_system/SKILLS.md", "skills_system/DOMAIN.md", "skills_system/conversation/HANDBOOK.md",
                                                          "skills_system/conversation/MAP.md"]),
    ("s_domain", "每個領域的說明", "技能說明", ["skills_system/*/SKILLS.md"]),
    ("s_tools", "技能的規格", "技能說明", ["skills_system/tools/*.md"]),
    ("k_service", "讀法檔", "系統的知識", ["skills_system/*/*.service.json"]),
    ("k_map", "資料地圖（知識拓樸）與事件字典", "系統的知識", ["skills_system/*/MAP.md", "skills_system/*/dictionary.json"]),
    ("k_flow", "流程卡", "系統的知識", ["skills_system/*/FLOWS.md"]),
    ("k_book", "領域手冊（排查、人問的事）", "系統的知識", ["skills_system/*/HANDBOOK.md"]),
    # 領域資料夾裡剩下的 .md＝技能檔（有骨架的、一步做完的、背景的都是；放最後：先分的是 SKILLS.md、手冊、知識拓樸、流程卡；畫圖時照同一類裡的順序，這一組照舊排在技能的規格後面）
    ("s_composite", "技能檔", "技能說明", ["skills_system/*/*.md"]),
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
    ("h_decks", "簡報（系統怎麼運作）", "harness 系統說明、調度系統剪報、定期檢查與追蹤、網頁使用說明、看圖的說明，與產生它們的程式", "改了程式重產；改了流程重錄",
     ["docs/harness說明/*", "docs/調度系統剪報/*", "docs/定期檢查與追蹤/*", "docs/網頁使用說明/*", "docs/視覺模態*", "docs/images/**"]),
    ("h_source", "調度系統自己的文件", "使用說明、參考表（原檔不進版控）；產生事件字典的程式", "調度系統改版", ["docs/調度系統文件/*"]),
]
HUMAN_SCOPE = ["*.md", "doc/**", "docs/**", "prompts/README.md", "evals/README.md", "evals/*/README.md"]  # evals 底下更深的是評測的資料

# 技能說明與系統的知識誰讀：(文件, 讀它的程式, 那一行的字, 讀來做什麼)；給 AI 的字誰讀照檔名找（prompt_reads）
READS = [
    ("skills_system/SKILLS.md", "agent_core/main_session/agent.py", 'os.path.join(self.base_path, "SKILLS.md")', "主對話的技能索引"),
    ("skills_system/DOMAIN.md", "agent_core/main_session/orchestrator.py", "os.path.join(base_path, DOMAIN_INDEX_NAME)", "領域清單 → 主對話的「交辦」一節"),
    ("skills_system/conversation/HANDBOOK.md", "agent_core/main_session/gate.py", "os.path.join(base, CONVERSATION_DIRNAME, HANDBOOK_NAME)", "對話手冊 → 第一關的清單與做法"),
    ("skills_system/conversation/MAP.md", "agent_core/retrieval/convmap.py", "os.path.join(base, CONVERSATION_DIRNAME, MAP_NAME)", "對話知識拓樸 → 第一關的目錄、問先前的載入哪幾節"),
    ("skills_system/*/SKILLS.md", "agent_core/execution/composite.py", 'os.path.join(base_path, name, "SKILLS.md")', "領域的說明、做法、技能清單"),
    ("skills_system/repo_analysis/*.md", "agent_core/execution/composite.py", "os.path.join(base_path, name, rel)", "有骨架的技能的規格"),
    ("skills_system/tools/*.md", "agent_core/execution/skill_spec.py", "def spec_path(", "技能的規格在哪一份：先找 tools/，沒有才找領域資料夾裡自己帶腳本的技能檔（只有這裡找）"),
    ("skills_system/repo_analysis/*.md", "agent_core/execution/skill_spec.py", "def spec_files(", "自己帶腳本的技能檔也是規格（search_text、view_file…：「/」直接叫、照〈語法〉執行）"),
    ("skills_system/tools/*.md", "agent_core/execution/direct.py", "skill_spec.spec_files(self.tools_dir)", "「/」直接叫的清單、用法與參數"),
    ("skills_system/tools/*.md", "agent_core/domain_session/domain_session.py", "skill_spec.spec_path(self.agent.tools_dir, tool)", "領域 session 選了技能，給它看規格"),
    ("skills_system/tools/*.md", "agent_core/execution/composite.py", "skill_spec.spec_path(tools_dir, t)", "領域的技能清單裡每一個都要有規格"),
    ("skills_system/*/*.service.json", "skills_system/scripts/_api_common.py", "def service_files", "每個領域的讀法檔；api_query 照它查"),
    ("skills_system/*/*.service.json", "agent_core/retrieval/eventdb.py", "def load(", "事件資料庫的讀法"),
    ("skills_system/*/*.service.json", "agent_core/retrieval/places.py", "def load(", "車與點的欄位、怎麼說"),
    ("skills_system/*/*.service.json", "agent_core/retrieval/lookup.py", 'walker.setup(self.base_path, d["roster"])', "第一關之前先查句子裡的名字"),
    ("skills_system/*/*.service.json", "agent_core/background/track.py", "api_common.service_files(base)", "有 track 一節的一份一組追蹤；有 checks 一節的一份一個定期檢查"),
    ("skills_system/*/MAP.md", "agent_core/retrieval/datamap.py", "knowledge.files(base, MAP_NAME)", "地圖的每一節與「關係」"),
    ("skills_system/*/dictionary.json", "agent_core/retrieval/walker.py", 'track.get("dictionary")', "事件代碼的意思"),
    ("skills_system/*/FLOWS.md", "agent_core/retrieval/flowcards.py", "knowledge.files(base, FLOWS_NAME)", "流程卡"),
    ("skills_system/*/HANDBOOK.md", "agent_core/domain_session/playbook.py", "knowledge.files(base, HANDBOOK_NAME)", "手冊第一部分：排查（人問出了什麼事）"),
    ("skills_system/*/HANDBOOK.md", "agent_core/domain_session/handbook.py", "def load(", "手冊第二部分：人問的事"),
]

# 程式寫的存檔（logs/ 底下）：(存檔, 寫它的程式, 那一行的字)
WRITES = [
    ("tool_results/：#編號＋收據", "agent_core/records/archive.py", 'logs_path(self.script_dir, TOOL_RESULTS_DIRNAME)'),
    ("domain_jobs/：領域 session 每一步", "agent_core/domain_session/domain_session.py", 'logs_path(agent.script_dir, DOMAIN_JOBS_DIRNAME)'),
    ("extract_jobs/：提煉每一段", "agent_core/verification/extract.py", 'logs_path(agent.script_dir, EXTRACT_JOBS_DIRNAME)'),
    ("edg_jobs/：低階執行器的修正", "agent_core/execution/edg.py", 'logs_path(agent.script_dir, EDG_JOBS_DIRNAME)'),
    ("tracking/：每一包的進度與通知", "agent_core/background/track.py", 'logs_path(agent.script_dir, "tracking")'),
    ("remind_jobs/：每一句用說的設的提醒", "agent_core/background/track.py", 'logs_path(agent.script_dir, REMIND_JOBS_DIRNAME)'),
    ("checks/：定期檢查看到的、說過的、你加的", "agent_core/background/track.py", 'logs_path(agent.script_dir, CHECK_DIRNAME)'),
    ("direct_jobs/：每一次「/」直接叫", "agent_core/execution/direct.py", 'logs_path(self.script_dir, DIRECT_JOBS_DIRNAME)'),
    ("gate_jobs/：第一關的每一句", "agent_core/main_session/gate.py", 'logs_path(self.script_dir, GATE_JOBS_DIRNAME)'),
    ("cases/：一句話一份、有問題的整包", "agent_core/records/cases.py", 'logs_path(self.script_dir, CASES_DIRNAME'),
    ("memory.json：請它記住的事（要記的事＋原話）", "agent_core/records/memory.py", 'logs_path(self.script_dir, MEMORY_NAME)'),
    ("memory_jobs/：按「記住」的每一次", "agent_core/main_session/remember.py", 'logs_path(self.script_dir, MEMORY_JOBS_DIRNAME)'),
    ("conversations/：原始紀錄（一段對話一份、只加不改）", "agent_core/records/transcript.py", 'logs_path(self.script_dir, TRANSCRIPTS_DIRNAME, f"{self._transcript_id}.jsonl")'),
    ("asked_jobs/：問出了什麼事（還沒用）", "skills_system/scripts/handbook_check_cmd.py", 'logs_path(_PROJECT_ROOT, ASKED_JOBS_DIRNAME)'),
    ("summary_*.md：對話的摘要", "agent_core/records/compression.py", 'f"summary_{timestamp}.md"'),
    ("trajectory.jsonl：每一次執行", "agent_core/records/trajectory.py", "os.path.join(log_dir, TRAJECTORY_LOG)"),
    ("perf.jsonl：每一次叫模型多久", "agent_core/records/perf.py", "os.path.join(log_dir, PERF_LOG)"),
    ("打包/：遮好名稱與位址的複本（--pack）", "agent_core/records/pack.py", "settings.logs_path(ROOT, PACK_DIRNAME)"),
]

# 誰叫誰（執行的路）：(從, 到, 說明, 檔案, 那一行的字)；「系統」是調度系統（只讀）
FLOWS = [
    ("interface", "main", "一句話進來", "web_app/flows.py", "ai_msg = agent.ask_ai()"),
    ("interface", "skill", "「/」直接叫", "web_app/flows.py", "out = agent.run_direct(message"),
    ("interface", "background", "背景每秒", "web_app/server.py", "track.service().begin()"),
    ("interface", "vision", "附圖、說話", "web_app/flows.py", "from vision import ("),
    ("main", "retrieval", "先查名字", "agent_core/main_session/gate.py", "note = self._gate_look(job, current, said)"),
    ("main", "domain", "交辦", "agent_core/main_session/orchestrator.py", "job = domain_session.DomainSession(self, self.domain_registry()).start("),
    ("domain", "skill", "執行選的技能", "agent_core/domain_session/domain_session.py", "self.agent._run_tool_once("),
    ("domain", "check", "出處；太長先摘", "agent_core/domain_session/domain_session.py", "class DomainSession(ReportChecks):"),
    ("skill", "records", "結果存成 #編號", "agent_core/execution/dispatch.py", "self._record_trajectory(script_name, clean_args, output_text"),
    ("skill", "vision", "看圖的技能", "skills_system/scripts/image_inspect_cmd.py", "from vision import DEFAULT_MODEL, VisionError, analyze"),
    ("background", "retrieval", "照流程卡走到哪", "agent_core/background/tracking.py", "from agent_core.retrieval.walker import ("),
    ("skill", "系統", "api_query（唯讀）", "skills_system/scripts/_api_common.py", "urllib.request.urlopen(urllib.request.Request(url"),
    ("retrieval", "系統", "事件資料庫、網頁（唯讀）", "agent_core/retrieval/eventdb.py", "psycopg2.connect("),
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
        if f.endswith("__init__.py"):          # 每個資料夾都有，不列
            continue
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
