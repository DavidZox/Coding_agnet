"""低階執行器（agent_core/execution/edg.py：有骨架的技能的圖由它執行）的離線自我測試：用寫好的圖、假的修正模型，不用真模型（幾秒）。

檢查圖、照收據守門（expect、complete）、從收據帶入參數（一項一個實例、去重、上限）、第 1 級（執行前的參數檢查、修一次、程式核對修正、
逾時只照規格的 narrow 縮小、env 不修）、依賴沒成功就跳過、只收工具節點、確認關卡停下來與接回、存檔（job.json、收據、軌跡、#編號）、
修正的模型呼叫（prompt 只給規格、錯誤、子目標）、沒有腳本的技能當一步（在網頁背景跑的、程式自己做的；收據照文字記）。

    python3 evals/edg/selftest.py
"""
import json
import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
COPY = ["agent_core", "skills_system", "prompts"]


class Skip(Exception):
    pass


PROBE_HEAD = "---\ntype: Tool\ntitle: 測試用\ndescription: 測試用\nversion: 1.0.0\ndependencies: []\n"
PROBE_REVIEW = 'review: {"source": "測試", "kind": "通用"}\n---\n\n# 用途\n測試用。\n\n'
PROBE_TAIL = 'receipt: {"counts": [], "items": [], "fields": []}\n' + PROBE_REVIEW
BG_SPEC = PROBE_HEAD + "background: true\n" + PROBE_TAIL + "# 語法\n`EXECUTE: bg_probe <名字>`\n"      # 在網頁背景跑的（沒有腳本）
RECALL_SPEC = PROBE_HEAD + PROBE_TAIL + '# 語法\n`EXECUTE: scripts/result_recall_cmd.py <編號> "<問題>"`\n'   # 程式自己做的（沒有腳本檔）
# 規格沒寫 receipt 的腳本（34 支腳本的規格都寫了；以前拿 docker_containers 當例子）
NO_RECEIPT_SPEC = PROBE_HEAD + PROBE_REVIEW + "# 語法\n`EXECUTE: scripts/ls_cmd.py <路徑>`\n"


class FakeFixer:
    """照劇本回修正（None＝沒有回覆）；記下每一次收到的 req。"""

    def __init__(self, *outs):
        self.outs = list(outs)
        self.reqs = []

    def __call__(self, req, log):
        self.reqs.append(req)
        log({"role": "fix", "node": req["node"], "fake": True})
        return self.outs.pop(0) if self.outs else None


def make_env():
    tmp = tempfile.mkdtemp(prefix="edg_selftest_")
    for item in COPY:
        shutil.copytree(os.path.join(PROJECT, item), os.path.join(tmp, item), ignore=shutil.ignore_patterns("__pycache__"))
    work = os.path.join(tmp, "work")
    files = {
        "src/alpha/node_a.py": "def handle_cmd(msg):\n    return msg\n\n\nclass Alpha:\n    def run(self):\n        return handle_cmd('a')\n",
        "src/beta/node_b.py": "from alpha.node_a import handle_cmd\n\n\ndef start():\n    handle_cmd('b')\n    handle_cmd('c')\n",
        "src/beta/README.md": "handle_cmd 的說明\n",
        "docs/long.md": "".join(f"第 {i} 行\n" for i in range(1, 51)),
    }
    for rel, text in files.items():
        path = os.path.join(work, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    os.makedirs(os.path.join(work, "locked", "inner"))
    return tmp, work


def main():
    tmp, work = make_env()
    sys.path.insert(0, tmp)
    os.chdir(tmp)
    import ollama
    ollama.list = lambda: {"models": []}
    ollama.show = lambda *a, **k: {"capabilities": []}
    from agent_core.execution import edg
    from agent_core.main_session.agent import SkillAgent
    from agent_core.common.schemas import EDG_FIX_SCHEMA
    agent = SkillAgent(model="fake-model")
    agent.current_cwd = work

    def run(graph, fixer=None):
        return edg.Executor(agent, fixer=fixer or FakeFixer()).start(graph)

    def node(job, nid):
        return job["nodes"][nid]

    def t_validate():
        def problems(graph):
            return edg.validate(agent.tools_dir, graph)[0]
        with open(os.path.join(agent.tools_dir, "noreceipt_probe.md"), "w", encoding="utf-8") as f:
            f.write(NO_RECEIPT_SPEC)
        ok = {"goal": "g", "nodes": [{"id": "a", "tool": "search_text", "args": ["x", "src"]},
                                     {"id": "b", "tool": "view_file", "args": [{"from": "a", "field": "path"}], "depends_on": ["a"]}]}
        p, specs, order = edg.validate(agent.tools_dir, ok)
        assert p == [] and order == ["a", "b"] and specs["view_file"]["script"] == "cat_cmd.py", (p, order)
        cases = [
            ({"nodes": ok["nodes"]}, "缺少 goal"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "nope_tool"}]}, "沒有 'nope_tool'"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "noreceipt_probe"}]}, "不寫收據"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "search_text", "args": ["x"]},
                                     {"id": "b", "tool": "view_file", "args": [{"from": "a", "field": "path"}]}]}, "depends_on 要有 a"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "search_text", "args": ["x"]},
                                     {"id": "b", "tool": "view_file", "args": [{"from": "a", "field": "lines"}], "depends_on": ["a"]}]},
             "收據項目沒有 lines"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "search_text", "args": ["x"]},
                                     {"id": "j", "kind": "judgment", "goal": "看", "depends_on": ["a"]}]}, "只能是工具節點"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "list_dir", "depends_on": ["b"]},
                                     {"id": "b", "tool": "list_dir", "depends_on": ["a"]}]}, "循環"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "list_dir", "expect": ["ok"]}]}, "expect 只能是"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "list_dir"}, {"id": "a", "tool": "list_dir"}]}, "id 重複"),
            ({"goal": "g", "nodes": [{"id": "a", "tool": "list_dir", "args": [3]}]}, "參數只能是字串"),
        ]
        for graph, want in cases:
            got = problems(graph)
            assert any(want in x for x in got), (want, got)
        before = len(agent.trajectory)
        job = run({"goal": "g", "nodes": [{"id": "a", "tool": "list_dir", "args": ["src"]}, {"id": "b", "tool": "nope_tool"}]})
        assert job["status"] == "invalid" and job["problems"] and len(agent.trajectory) == before, "圖沒過檢查就一個都不執行"

    def t_chain_binding():
        before = len(agent.trajectory)
        job = run({"goal": "找 handle_cmd 定義在哪", "nodes": [
            {"id": "find", "tool": "find_file", "args": ["node_", "src", "--type", "f"], "why": "找節點的程式"},
            {"id": "defs", "tool": "code_ast_reader", "args": [{"from": "find", "field": "path"}], "depends_on": ["find"],
             "report": "每個檔案的定義", "why": "每個檔案用 AST 分出定義"}]})
        assert job["status"] == "done", (job["status"], job["stops"])
        assert node(job, "find")["state"] == "done" and node(job, "defs")["state"] == "done"
        insts = node(job, "defs")["instances"]
        assert sorted(os.path.basename(i["args"][0]) for i in insts) == ["node_a.py", "node_b.py"], insts
        assert node(job, "defs")["each"]["instances"] == 2 and node(job, "defs")["each"]["from"] == "find"
        runs = agent.trajectory[before:]
        assert [r["script"] for r in runs] == ["find_file_cmd.py", "code_ast_reader_cmd.py", "code_ast_reader_cmd.py"], runs
        assert all(r.get("receipt") and r.get("result_file") for r in runs), "每一次都走主對話同一條路：存檔、收據、軌跡"
        d = os.path.join(agent.script_dir, "logs", "edg_jobs", job["id"])
        saved = json.load(open(os.path.join(d, "job.json"), encoding="utf-8"))
        assert saved["status"] == "done" and saved["graph"]["nodes"][0]["why"] == "找節點的程式"
        receipt = json.load(open(os.path.join(d, insts[0]["attempts"][0]["receipt_file"]), encoding="utf-8"))
        assert receipt["tool"] == "code_ast_reader" and receipt["status"] == "pass"
        events = open(os.path.join(d, "events.jsonl"), encoding="utf-8").read()
        assert "照骨架一步一步跑：共 2 步" in events and "骨架跑完：每一步都做完" in events and "決策圖" not in events, events
        assert "找節點的程式（find_file）：做完" in events and "每個檔案的定義（code_ast_reader）：做完" in events, \
            "每一步寫骨架的短標題（report），沒有才寫 why（在做什麼），不寫代號（待辦 #223）"
        assert agent.current_cwd == work, "跑完工作目錄換回主對話的"

    def t_expect_and_complete():
        job = run({"goal": "g", "nodes": [{"id": "s", "tool": "search_text", "args": ["no_such_word_zz", "src"]}]})
        assert job["status"] == "stopped" and node(job, "s")["state"] == "unexpected", node(job, "s")
        assert "預期 pass" in node(job, "s")["reason"] and job["stops"][0]["node"] == "s"
        job = run({"goal": "有沒有人用（0 筆也是答案）", "nodes": [
            {"id": "s", "tool": "search_text", "args": ["no_such_word_zz", "src"], "expect": ["pass", "empty"]}]})
        assert job["status"] == "done", job["stops"]
        job = run({"goal": "g", "nodes": [{"id": "v", "tool": "view_file", "args": ["docs/long.md", "--lines", "10"], "complete": True}]})
        assert node(job, "v")["state"] == "unexpected" and "不完整" in node(job, "v")["reason"], node(job, "v")
        job = run({"goal": "g", "nodes": [{"id": "v", "tool": "view_file", "args": ["docs/long.md", "--lines", "10"]}]})
        assert job["status"] == "done", "沒有要求完整時，讀一段就算做完"

    def t_fix_precheck():
        fixer = FakeFixer({"reason": "--type 只能是 f 或 d", "fixable": True, "args": ["node_", "src", "--type", "f"]})
        before = len(agent.trajectory)
        job = run({"goal": "找節點的程式", "question": "使用者原本的問題", "nodes": [
            {"id": "find", "tool": "find_file", "args": ["--type", "file", "node_", "src"], "why": "列出節點的程式"}]}, fixer)
        inst = node(job, "find")["instances"][0]
        assert job["status"] == "done" and inst["fixed"] and inst["fix"]["accepted"], inst
        assert inst["attempts"][0]["check"] == "pre" and inst["attempts"][0]["error_kind"] == "args", "執行前的檢查擋下來，沒有執行"
        assert len(agent.trajectory) == before + 1, "只有修好的那一次真的執行"
        req = fixer.reqs[0]
        assert req["kind"] == "args" and req["stage"] == "pre" and req["goal"] == "找節點的程式" and req["why"] == "列出節點的程式"
        assert "--type" in req["error"] and req["args"] == ["--type", "file", "node_", "src"]
        assert "receipt:" not in req["spec"] and "parameters:" not in req["spec"] and "# 語法" in req["spec"], "規格是給模型看的那一份"
        assert "使用者原本的問題" not in json.dumps(req, ensure_ascii=False), "修正只給規格、錯誤、子目標（D5）"
        calls = open(os.path.join(agent.script_dir, "logs", "edg_jobs", job["id"], "calls.jsonl"), encoding="utf-8").read()
        assert '"fake": true' in calls

    def t_no_fixer():
        # 沒有給修正的模型（技能的執行 composite.Runner 都這樣給：第一百二十四次之六）：沒有第 1 級——不叫、參數錯照實往上報，
        # 原因只有錯誤本身（以前多寫「沒有修正：沒有修正的模型」，「/」的結果也有這一句，看了像環境壞了）
        g = {"goal": "看檔案", "nodes": [{"id": "v", "tool": "view_file", "args": ["docs/missing.md"]}]}
        job = edg.Executor(agent, fixer=False).start(g)
        inst = node(job, "v")["instances"][0]
        assert job["status"] == "stopped" and inst["state"] == "failed" and len(inst["attempts"]) == 1, inst
        assert "fix" not in inst and inst["reason"].startswith("args：") and "修正" not in inst["reason"], inst
        assert "修正" not in job["stops"][0]["reason"], job["stops"]

    def t_fix_rejected():
        g = {"goal": "看檔案", "nodes": [{"id": "v", "tool": "view_file", "args": ["docs/missing.md"]}]}
        cases = [({"reason": "r", "fixable": True, "args": ["docs/missing.md"]}, "參數沒有改"),
                 ({"reason": "r", "fixable": True, "args": ["a.md", "b.md"]}, "沒有通過檢查"),
                 ({"reason": "要換工具", "fixable": False, "args": []}, "修不好：要換工具"),
                 ({"reason": "r", "fixable": True, "args": ['"docs/long.md" "x"']}, "看不出是幾個參數"),
                 (None, "沒有回覆")]
        for out, want in cases:
            fixer = FakeFixer(out)
            job = run(g, fixer)
            inst = node(job, "v")["instances"][0]
            assert job["status"] == "stopped" and inst["state"] == "failed" and want in inst["reason"], (want, inst)
            assert len(inst["attempts"]) == 1 and len(fixer.reqs) == 1 and fixer.reqs[0]["stage"] == "run"
        g2 = {"goal": "在 src/beta 搜「handle cmd」", "nodes": [{"id": "s", "tool": "search_text", "args": ["handle", "cmd", "src/beta"]}]}
        fixer = FakeFixer({"reason": "合併關鍵字、改搜整個目錄", "fixable": True, "args": ["handle cmd", "."]})
        inst = node(run(g2, fixer), "s")["instances"][0]
        assert inst["state"] == "failed" and "範圍放大" in inst["reason"] and len(inst["attempts"]) == 1, inst
        assert edg.widened("grep_cmd.py", {"paths": {"rule": "inside"}}, ["x", "src/beta"], ["x", "src/beta/node_b.py"], work) is None
        assert edg.widened("grep_cmd.py", {"paths": {"rule": "inside"}}, ["x", "src/alpah"], ["x", "src/alpha"], work) is None, "拼錯改成隔壁的不算放大"
        assert edg.widened("find_file_cmd.py", {"path": {"rule": "inside"}}, ["x", "src/beta"], ["x", "src"], work), "find_file 也一樣"
        fixer = FakeFixer({"reason": "合併關鍵字", "fixable": True, "args": ["handle_cmd", "src/beta"]})
        assert node(run(g2, fixer), "s")["state"] == "done", "範圍不變的修正照常重跑"
        fixer = FakeFixer({"reason": "r", "fixable": True, "args": ["docs/also_missing.md"]}, {"reason": "again", "fixable": True, "args": ["docs/long.md"]})
        job = run(g, fixer)
        inst = node(job, "v")["instances"][0]
        assert inst["state"] == "failed" and "修正之後還是錯" in inst["reason"] and len(inst["attempts"]) == 2, inst
        assert len(fixer.reqs) == 1, "每個節點只修一次"

    def t_fix_unquoted():
        # 新的參數整個包在一對引號裡（照抄了一行寫完的 args 的寫法）：程式拿掉引號再核對、照常重跑，模型的原文記在 unquoted；原本的參數就帶引號的不動
        fixer = FakeFixer({"reason": "路徑打錯", "fixable": True, "args": ['"docs/long.md"']})
        inst = node(run({"goal": "看檔案", "nodes": [{"id": "v", "tool": "view_file", "args": ["docs/missing.md"]}]}, fixer), "v")["instances"][0]
        assert inst["state"] == "done" and inst["fixed"] and inst["fix"]["args"] == ["docs/long.md"], inst
        assert inst["fix"]["unquoted"] == ['"docs/long.md"'] and inst["attempts"][-1]["args"] == ["docs/long.md"], inst
        g = {"goal": "在 src/beta 搜「handle_cmd 的說明」", "nodes": [{"id": "s", "tool": "search_text", "args": ["handle_cmd", "的說明", "src/beta"]}]}
        for q in ('"', "'"):
            fixer = FakeFixer({"reason": "合併關鍵字", "fixable": True, "args": [f"{q}handle_cmd 的說明{q}", "src/beta"]})
            job = run(g, fixer)
            inst = node(job, "s")["instances"][0]
            assert inst["state"] == "done" and inst["fix"]["args"] == ["handle_cmd 的說明", "src/beta"], (q, inst)
            rf = os.path.join(agent.script_dir, "logs", "edg_jobs", job["id"], inst["attempts"][-1]["receipt_file"])
            receipt = json.load(open(rf, encoding="utf-8"))
            assert receipt["pattern"] == "handle_cmd 的說明" and receipt["paths"][0].endswith("src/beta"), (q, receipt)
        fixer = FakeFixer({"reason": "換目錄", "fixable": True, "args": ['"handle_cmd"', "src/beta"]})
        job = run({"goal": "g", "nodes": [{"id": "s", "tool": "search_text", "args": ['"handle_cmd"', "src/gone"]}]}, fixer)
        inst = node(job, "s")["instances"][0]
        assert inst["fix"]["args"] == ['"handle_cmd"', "src/beta"] and "unquoted" not in inst["fix"], ("原本的參數就帶引號的不動", inst)

    def t_fix_ambiguous_path():
        # 找不到路徑、相近的路徑（收據的 near）有好幾個：不交給修正的模型（要哪一個是上一層的決定），候選附在原因裡往上報；只有一個照常修
        for rel in ("proj_x/specs/a.md", "proj_y/specs/b.md", "solo/notes/c.md"):
            path = os.path.join(work, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("spec\n")
        try:
            fixer = FakeFixer({"reason": "用第一個相近的路徑", "fixable": True, "args": ["spec", "proj_x/specs"]})
            job = run({"goal": "在 specs 搜 spec", "nodes": [{"id": "s", "tool": "search_text", "args": ["spec", "specs"]}]}, fixer)
            inst = node(job, "s")["instances"][0]
            assert job["status"] == "stopped" and inst["state"] == "failed" and not fixer.reqs and len(inst["attempts"]) == 1, inst
            assert sorted(inst["attempts"][0]["near"]) == ["proj_x/specs", "proj_y/specs"] and sorted(inst["fix"]["near"]) == sorted(inst["attempts"][0]["near"])
            assert "相近的路徑有 2 個（" in inst["reason"] and "proj_y/specs" in inst["reason"] and "第 1 級不替上一層選，交回上一層決定" in inst["reason"], inst["reason"]
            fixer = FakeFixer({"reason": "照相近的路徑", "fixable": True, "args": ["spec", "solo/notes"]})
            job = run({"goal": "在 notes 搜 spec", "nodes": [{"id": "s", "tool": "search_text", "args": ["spec", "notes"]}]}, fixer)
            inst = node(job, "s")["instances"][0]
            assert inst["state"] == "done" and inst["fixed"] and len(fixer.reqs) == 1 and inst["attempts"][0]["near"] == ["solo/notes"], inst
            assert "solo/notes" in fixer.reqs[0]["error"], "只有一個候選：照常交給修正的模型（錯誤原文附相近的路徑）"
        finally:
            for d in ("proj_x", "proj_y", "solo"):
                shutil.rmtree(os.path.join(work, d), ignore_errors=True)

    def t_env_not_fixed():
        if os.geteuid() == 0:
            raise Skip("root 讀得到沒有權限的目錄")
        locked = os.path.join(work, "locked")
        os.chmod(locked, 0)
        try:
            fixer = FakeFixer({"reason": "r", "fixable": True, "args": ["."]})
            job = run({"goal": "列目錄", "nodes": [{"id": "l", "tool": "list_dir", "args": ["locked"]}]}, fixer)
        finally:
            os.chmod(locked, 0o755)
        inst = node(job, "l")["instances"][0]
        assert inst["state"] == "failed" and inst["attempts"][0]["error_kind"] == "env" and not fixer.reqs, inst

    def t_timeout_narrow():
        assert edg.narrowed("grep_cmd.py", ["x", "src"], ["x", "src", "--include", "*.py"], {"include": {"rule": "added"}}, work)[0]
        assert edg.narrowed("grep_cmd.py", ["x", "src"], ["x", "src/alpha"], {"paths": {"rule": "inside"}}, work)[0]
        assert not edg.narrowed("grep_cmd.py", ["x", "src"], ["x", "docs"], {"paths": {"rule": "inside"}}, work)[0]
        assert not edg.narrowed("grep_cmd.py", ["x", "src"], ["y", "src/alpha"], {"paths": {"rule": "inside"}}, work)[0]
        assert not edg.narrowed("grep_cmd.py", ["x", "src"], ["x", "src", "-w"], {"paths": {"rule": "inside"}}, work)[0]
        real = agent.run_script
        calls = []

        def first_times_out(script, args, raw=""):
            calls.append(list(args))
            if len(calls) == 1:
                agent.last_receipt, agent.last_result_id = {"status": "error", "error_kind": "timeout"}, None
                return "[ERROR] 搜尋逾時（30 秒內沒有搜完，也還沒有找到任何一筆）。下一步：縮小路徑、加 --include。"
            return real(script, args, raw)
        agent.run_script = first_times_out
        try:
            g = {"goal": "找 handle_cmd 在 Python 程式裡的用法", "nodes": [{"id": "s", "tool": "search_text", "args": ["handle_cmd", "src"]}]}
            fixer = FakeFixer({"reason": "只搜 .py", "fixable": True, "args": ["handle_cmd", "src", "--include", "*.py"]})
            job = run(g, fixer)
            inst = node(job, "s")["instances"][0]
            assert job["status"] == "done" and inst["fixed"] and calls[1] == ["handle_cmd", "src", "--include", "*.py"], inst
            assert fixer.reqs[0]["kind"] == "timeout" and set(fixer.reqs[0]["narrow"]) == {"paths", "include"}
            calls.clear()
            fixer = FakeFixer({"reason": "換關鍵字", "fixable": True, "args": ["handle", "src/alpha"]})
            job = run(g, fixer)
            inst = node(job, "s")["instances"][0]
            assert inst["state"] == "failed" and "不是規格列出的縮小方式" in inst["reason"] and len(calls) == 1, inst
            calls.clear()
            fixer = FakeFixer({"reason": "r", "fixable": True, "args": ["src/alpha"]})
            job = run({"goal": "列目錄", "nodes": [{"id": "l", "tool": "list_dir", "args": ["src"]}]}, fixer)
            inst = node(job, "l")["instances"][0]
            assert inst["state"] == "failed" and "規格沒有列逾時時的縮小方式" in inst["reason"] and not fixer.reqs, inst
        finally:
            agent.run_script = real

    def t_blocked_and_independent():
        job = run({"goal": "g", "nodes": [
            {"id": "bad", "tool": "view_file", "args": ["docs/missing.md"]},
            {"id": "after", "tool": "list_dir", "args": ["src"], "depends_on": ["bad"]},
            {"id": "other", "tool": "list_dir", "args": ["docs"]}]}, FakeFixer({"reason": "r", "fixable": False, "args": []}))
        assert node(job, "bad")["state"] == "failed" and node(job, "after")["state"] == "blocked" and node(job, "other")["state"] == "done"
        assert job["status"] == "stopped" and {s["node"] for s in job["stops"]} == {"bad", "after"}, job["stops"]
        assert "bad" in node(job, "after")["reason"]

    def t_dedupe_cap_reuse():
        before = len(agent.trajectory)
        job = run({"goal": "g", "nodes": [
            {"id": "s", "tool": "search_text", "args": ["handle_cmd", "src/beta/node_b.py"]},
            {"id": "v", "tool": "view_file", "args": [{"from": "s", "field": "path"}], "depends_on": ["s"]},
            {"id": "v2", "tool": "view_file", "args": [os.path.join(work, "src/beta/node_b.py")], "depends_on": ["v"]}]})
        assert job["status"] == "done", job["stops"]
        each = node(job, "v")["each"]
        assert each["items"] == 3 and each["instances"] == 1, ("同一個檔案三行命中，只看一次", each)
        reused = node(job, "v2")["instances"][0]["attempts"][0]
        assert reused.get("reused") and reused["result_id"] == node(job, "v")["instances"][0]["attempts"][0]["result_id"], reused
        assert len(agent.trajectory) == before + 2, "同一個工具＋同樣的參數只跑一次"
        keep = edg.EDG_EACH_MAX
        edg.EDG_EACH_MAX = 1
        try:
            g = {"goal": "g", "nodes": [{"id": "s", "tool": "search_text", "args": ["handle_cmd", "src", "--include", "*.py"]},
                                        {"id": "a", "tool": "code_ast_reader", "args": [{"from": "s", "field": "path"}], "depends_on": ["s"]}]}
            job = run(g)
            st = node(job, "a")
            assert st["state"] == "done" and st["each"]["instances"] == 2 and st["each"]["ran"] == 1 and "只跑了前 1 個" in st["reason"], st
            g["nodes"][1]["complete"] = True
            assert node(run(g), "a")["state"] == "unexpected", "要完整的結果時，沒跑完就不算做完"
        finally:
            edg.EDG_EACH_MAX = keep

    def t_guard_resume():
        real = agent.guard_check

        def guard(parsed):
            if "locked" in parsed["action"]["args"]:
                return {"skill": "list_dir", "script": "ls_cmd.py", "command": "scripts/ls_cmd.py " + parsed["action"]["args"], "reason": "測試用"}
            return real(parsed)
        agent.guard_check = guard
        try:
            g = {"goal": "g", "nodes": [{"id": "a", "tool": "list_dir", "args": ["src"]},
                                        {"id": "b", "tool": "list_dir", "args": ["locked"], "depends_on": ["a"]}]}
            ex = edg.Executor(agent, fixer=FakeFixer())
            job = ex.start(g)
            assert job["status"] == "need_user" and job["need_user"]["node"] == "b" and "需要你確認" in job["need_user"]["text"], job
            assert node(job, "a")["state"] == "done" and node(job, "b")["state"] == "need_user"
            before = len(agent.trajectory)
            job = edg.Executor(agent, fixer=FakeFixer()).resume(job["id"], approve=True)
            assert job["status"] == "done" and node(job, "b")["state"] == "done" and len(agent.trajectory) == before + 1, job
            job = edg.Executor(agent, fixer=FakeFixer()).start(g)
            job = edg.Executor(agent, fixer=FakeFixer()).resume(job["id"], approve=False)
            assert job["status"] == "stopped" and node(job, "b")["state"] == "failed", node(job, "b")
            assert "沒有同意" in node(job, "b")["reason"]
        finally:
            agent.guard_check = real

    def t_non_script_nodes():
        # 骨架的一步可以是沒有腳本的技能（第一百一十八次，標準框架第 1 步）：在網頁背景跑的（規格寫了 background）交給登記的那一段、
        # 程式自己做的（result_recall）叫主對話的函式；收據照文字記（[ERROR] 是參數錯、沒有登記是環境擋住）——以前只會跑腳本，排不進圖
        tools = agent.tools_dir
        for name, text in (("bg_probe.md", BG_SPEC), ("recall_probe.md", RECALL_SPEC)):
            with open(os.path.join(tools, name), "w", encoding="utf-8") as f:
                f.write(text)
        seen = []

        def handler(raw):
            seen.append(raw)
            return ("[ERROR] 對不到「bad」" if raw == "bad" else f"[PASS] 開始追 {raw}"), []
        agent.background_skills["bg_probe"] = handler
        try:
            g = {"goal": "g", "nodes": [{"id": "a", "tool": "bg_probe", "args": ["x"]}, {"id": "b", "tool": "recall_probe", "args": ["1", "問"]}]}
            assert not edg.validate(tools, g)[0], edg.validate(tools, g)[0]
            job = run({"goal": "g", "nodes": [{"id": "a", "tool": "bg_probe", "args": ["第一單"]}]})
            a = node(job, "a")["instances"][0]["attempts"][0]
            assert job["status"] == "done" and seen == ["第一單"] and a["status"] == "pass" and a["result_id"], (job["status"], a)
            fixer = FakeFixer({"reason": "不修", "fixable": False, "args": []})
            job = run({"goal": "g", "nodes": [{"id": "a", "tool": "bg_probe", "args": ["bad"]}]}, fixer)
            a = node(job, "a")["instances"][0]["attempts"][0]
            assert job["status"] == "stopped" and a["error_kind"] == "args" and len(fixer.reqs) == 1, (a, fixer.reqs)
            del agent.background_skills["bg_probe"]
            fixer = FakeFixer()
            job = run({"goal": "g", "nodes": [{"id": "a", "tool": "bg_probe", "args": ["第一單"]}]}, fixer)
            a = node(job, "a")["instances"][0]["attempts"][0]
            assert job["status"] == "stopped" and a["error_kind"] == "env" and not fixer.reqs, ("沒有登記（CLI）：環境擋住、不修", a)
            last = agent.last_result_id
            job = run({"goal": "g", "nodes": [{"id": "b", "tool": "recall_probe", "args": ["99999", "那份說了什麼"]}]})
            b = node(job, "b")["instances"][0]["attempts"][0]
            assert b["status"] == "error" and b["error_kind"] == "args" and "99999" in b.get("text", ""), b
            assert b["result_id"] is None and last is not None, "參數錯就回的不存檔：#編號不能是上一支的"
        finally:
            agent.background_skills.pop("bg_probe", None)
            for name in ("bg_probe.md", "recall_probe.md"):
                os.remove(os.path.join(tools, name))

    def t_model_fixer():
        seen = {}

        def fake_chat(**kw):
            seen.update(kw)
            return {"message": {"content": json.dumps({"reason": "只搜 .py", "fixable": True, "args": ["k", "src", "--include", "*.py"]})}}
        ollama.chat = fake_chat
        spec = edg.load_spec(agent.tools_dir, "search_text")
        logs = []
        req = {"job": "j", "node": "s", "tool": "search_text", "spec": edg.skill_spec.for_model(spec["text"]), "args": ["k", "src"],
               "error": "[ERROR] 搜尋逾時", "kind": "timeout", "stage": "run", "goal": "子目標的字", "why": "這一步的字",
               "narrow": spec["contract"]["narrow"]}
        out = edg.ModelFixer(agent)(req, logs.append)
        assert out["fixable"] and out["args"][-1] == "*.py", out
        system, user = seen["messages"][0]["content"], seen["messages"][1]["content"]
        assert "修正「一個工具呼叫」的參數" in system and seen["format"] == EDG_FIX_SCHEMA and seen["model"] == "fake-model"
        for want in ("子目標的字", "這一步的字", "【工具】search_text", '["k", "src"]', "[ERROR] 搜尋逾時", "逾時，還沒有任何結果",
                     "- 路徑：換成原本路徑裡面的", "- --include：多加一項"):
            assert want in user, (want, user)
        assert "\nreceipt:" not in user and "\nnarrow:" not in user
        assert logs and logs[0]["role"] == "fix" and logs[0]["response"] and logs[0]["error"] is None
        ollama.chat = lambda **kw: {"message": {"content": "不是 JSON"}}
        logs.clear()
        assert edg.ModelFixer(agent)(dict(req, kind="args", narrow=None), logs.append) is None and logs[0]["error"] == "回覆不是 JSON"

    def t_eval_cases():
        sys.path[:0] = [HERE, os.path.join(PROJECT, "evals", "repo")]
        try:
            import cases
            import run as edg_run
        finally:
            del sys.path[:2]
        for c in cases.CASES:
            p = edg.validate(agent.tools_dir, {"goal": c["goal"], "nodes": [dict(c["node"], id="n")]})[0]
            assert p == [] and c["want"] in ("fixed", "not_fixable") and c["set"] in ("main", "holdout"), (c["id"], p)
            assert (c["want"] == "fixed") == bool(c.get("receipt")), (c["id"], "修得好的題目要核對收據的欄位（含範圍）")
        assert {c["set"] for c in cases.CASES} == {"main", "holdout"}
        ok = cases.receipt_ok
        assert ok({"paths": ["/s/amr_x/hw"]}, {"paths": {"endswith_all": "/hw"}})[0]
        assert not ok({"paths": ["/s/amr_x"]}, {"paths": {"endswith_all": "/hw"}})[0], "範圍放大要擋"
        assert not ok({"paths": []}, {"paths": {"endswith_all": "/hw"}})[0]
        assert ok({"pattern": "Emergency Stop"}, {"pattern": {"ci": "emergency stop"}})[0] and not ok({"type": "d"}, {"type": "f"})[0]

        def job(state, fixed=False, fix=None, attempts=1, receipt=None):
            inst = {"state": state, "fixed": fixed, "fix": fix, "attempts": [{"args": ["a"]}] * attempts}
            return {"nodes": {"n": {"state": state, "reason": "r", "instances": [inst]}}, "_receipt": receipt}
        fixed_case = {"want": "fixed", "receipt": {"type": "f"}}
        assert edg_run.judge(fixed_case, job("done", True, receipt={"type": "f"}))[0]
        assert not edg_run.judge(fixed_case, job("done", True, receipt={"type": "d"}))[0]
        assert not edg_run.judge(fixed_case, job("done", False, receipt={"type": "f"}))[0], "沒有經過修正就成功不算（題目的參數本來就錯）"
        nf = {"want": "not_fixable"}
        assert edg_run.judge(nf, job("failed", fix={"fixable": False, "reason": "要換工具"}))[0]
        assert not edg_run.judge(nf, job("done", True, fix={"fixable": True}, attempts=2))[0], "修不好的硬修成功也不算"
        sys.path.insert(0, os.path.join(PROJECT, "evals"))
        try:
            import phase_check as pc
        finally:
            del sys.path[0]
        real_load = pc.load_baseline
        pc.load_baseline = lambda name: {"models": {"m": {"per": {"a": [3, 3], "b": [1, 3]}, "sets": {"main": [4, 6]}}}} if name == "edg" else None
        try:
            same = {"model": "m", "per": {"a": [3, 3], "b": [2, 3]}, "sets": {"main": [5, 6]}}
            assert pc.compare_edg(same)[2] == "✅" and pc.compare_edg(same)[0] == "主要 5/6", pc.compare_edg(same)
            worse = {"model": "m", "per": {"a": [2, 3], "b": [1, 3], "c": [1, 1]}, "sets": {"main": [4, 7]}}
            text, base, verdict, notes = pc.compare_edg(worse)
            assert verdict == "⚠️" and notes == ["a：2/3（基準 3/3）", "c：基準裡沒有"], notes
        finally:
            pc.load_baseline = real_load

    def t_replan():
        before = len(agent.trajectory)
        ex = edg.Executor(agent, fixer=FakeFixer())
        g1 = {"goal": "找 handle_cmd", "nodes": [
            {"id": "s", "tool": "search_text", "args": ["handle_cmd", "src/alpha", "-w", "--include", "*.py"], "expect": ["pass", "empty"]},
            {"id": "r", "tool": "code_ast_reader", "args": [{"from": "s", "field": "path"}, "--refs", "handle_cmd"], "depends_on": ["s"]}]}
        job = ex.start(g1)
        assert job["status"] == "done" and len(node(job, "r")["instances"]) == 1, (job["status"], job["stops"])
        assert len(agent.trajectory) - before == 2
        g2 = {"goal": g1["goal"], "nodes": g1["nodes"] + [
            {"id": "w", "tool": "search_text", "args": ["handle_cmd", "src", "-w", "--include", "*.py"], "expect": ["pass", "empty"]},
            {"id": "wr", "tool": "code_ast_reader", "args": [{"from": "w", "field": "path"}, "--refs", "handle_cmd"], "depends_on": ["w"]}]}
        job = edg.Executor(agent, fixer=FakeFixer()).replan(job["id"], g2)
        assert job["status"] == "done" and set(job["order"]) == {"s", "r", "w", "wr"}, (job["status"], job["order"])
        rp = job["replans"][-1]
        assert set(rp["kept"]) == {"s", "r"}, rp
        assert set(rp["added"]) == {"w", "wr"} and rp["dropped"] == [] and rp["rerun"] == [], rp
        wr = node(job, "wr")["instances"]
        assert sorted(os.path.basename(i["args"][0]) for i in wr) == ["node_a.py", "node_b.py"], wr
        reused = [i for i in wr if i["attempts"][0].get("reused")]
        assert len(reused) == 1 and reused[0]["args"][0].endswith("node_a.py"), "跑過的 node_a.py 直接用之前的收據"
        assert len(agent.trajectory) - before == 4, "保留的節點不重跑；新的節點裡跑過的不重跑：只多跑 w 與 node_b.py"
        g3 = {"goal": g1["goal"], "nodes": [dict(g1["nodes"][0], args=["handle_cmd", "src/beta", "-w", "--include", "*.py"]), g1["nodes"][1]]}
        job = edg.Executor(agent, fixer=FakeFixer()).replan(job["id"], g3)
        rp = job["replans"][-1]
        assert rp["kept"] == [] and set(rp["rerun"]) == {"s", "r"} and set(rp["dropped"]) == {"w", "wr"}, rp
        assert rp["replaced"]["s"]["state"] == "done" and rp["replaced"]["s"]["tool"] == "search_text", "原本的狀態記在 replans"
        assert [os.path.basename(i["args"][0]) for i in node(job, "r")["instances"]] == ["node_b.py"]
        assert node(job, "r")["instances"][0]["attempts"][0].get("reused"), "重排前跑過的（被拿掉的 wr）也算"
        old_rf = rp["replaced"]["s"]["instances"][0]["attempts"][-1]["receipt_file"]
        new_rf = node(job, "s")["instances"][0]["attempts"][-1]["receipt_file"]
        assert (old_rf, new_rf) == ("receipts/s_1_1.json", "receipts/s_1_1_v3.json"), (old_rf, new_rf)
        rd = lambda rf: json.load(open(os.path.join(agent.script_dir, "logs", "edg_jobs", job["id"], rf), encoding="utf-8"))   # noqa: E731
        assert rd(old_rf)["paths"][0].endswith("alpha") and rd(new_rf)["paths"][0].endswith("beta"), "重跑不蓋掉之前那一版的收據"
        bad = edg.Executor(agent, fixer=FakeFixer()).replan(job["id"], {"goal": "g", "nodes": [{"id": "x", "tool": "nope_tool"}]})
        assert bad["status"] == "invalid" and bad["problems"], bad
        saved = json.load(open(os.path.join(agent.script_dir, "logs", "edg_jobs", job["id"], "job.json"), encoding="utf-8"))
        assert saved["status"] == "invalid" and len(saved["replans"]) == 2, "沒通過檢查的圖不執行、不算一次重排"

    tests = [("檢查圖：id、依賴、循環、工具要寫收據、帶入的來源與欄位、只收工具節點、expect", t_validate),
             ("照圖執行、從收據帶入參數（一項一個實例）；走主對話同一條路（存檔、收據、軌跡）、job 存檔", t_chain_binding),
             ("守門照收據：expect（0 筆算不算答案）、complete（不完整算不合預期）", t_expect_and_complete),
             ("第 1 級：執行前的參數檢查擋下來 → 修一次 → 執行；修正只拿到規格、錯誤、子目標", t_fix_precheck),
             ("第 1 級：程式核對修正（沒改、過不了檢查、引號裡還有同一種引號、修不好、沒回覆、範圍放大都不重跑）；修完還是錯就往上報，只修一次", t_fix_rejected),
             ("沒有給修正的模型（技能的執行都這樣給）：沒有第 1 級，參數錯照實往上報、原因只有錯誤本身", t_no_fixer),
             ("第 1 級：新的參數整個包在一對引號裡的由程式拿掉引號再核對、照常重跑（原文記在 unquoted）；原本的參數就帶引號的不動", t_fix_unquoted),
             ("第 1 級：找不到路徑而相近的路徑有好幾個時不修（不替上一層選），候選附在原因裡往上報；只有一個照常修", t_fix_ambiguous_path),
             ("第 1 級：環境的錯（沒有權限）不修，往上報", t_env_not_fixed),
             ("第 1 級：逾時只照規格的 narrow 縮小（加 --include、換成裡面的路徑）；規格沒列的工具不修", t_timeout_narrow),
             ("依賴的節點沒成功就跳過；不相干的節點照跑", t_blocked_and_independent),
             ("帶入的參數去重、實例的上限（要完整時不算做完）；同一個工具＋同樣的參數只跑一次", t_dedupe_cap_reuse),
             ("確認關卡：停下來（need_user）→ 同意後接回同一個節點；拒絕就往上報", t_guard_resume),
             ("重排：照新的圖接著跑同一個工作；沒變的節點不重跑、跑過的工具＋參數直接用之前的收據；拿掉與重跑的狀態記在 replans；重跑的收據檔名加上第幾版（不蓋掉之前的）", t_replan),
             ("沒有腳本的技能當一步：在網頁背景跑的交給登記的那一段（沒有登記＝環境擋住、不修）、程式自己做的叫主對話的函式；收據照文字記、參數錯就回的不存檔", t_non_script_nodes),
             ("修正的模型：prompt 在 prompts/edg/、schema、記進 calls.jsonl；回覆不是 JSON 就不修", t_model_fixer),
             ("第 1 級的真模型評測：每一題的圖都過得了檢查；核對收據的欄位與範圍（範圍放大要擋）；修不好的題目要往上交；階段驗證跟基準比", t_eval_cases)]
    passed = skipped = 0
    failed = []
    for name, fn in tests:
        try:
            fn()
            passed += 1
            print(f"✅ {name}")
        except Skip as e:
            skipped += 1
            print(f"⏭️ {name}：略過（{e}）")
        except Exception as e:      # noqa: BLE001
            failed.append((name, traceback.format_exc()))
            print(f"❌ {name}：{e}")
    for name, tb in failed:
        print(f"\n---- {name} ----\n{tb}")
    print(f"\n{passed}/{len(tests) - skipped} 通過" + (f"，{skipped} 個略過" if skipped else ""))
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
