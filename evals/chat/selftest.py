"""主對話的離線自我測試：假的 ollama.chat 照劇本回答，直接驅動 Web 的回合迴圈（web_app.flows.run_turn），
幾秒鐘跑完、不需要 Ollama。

    python3 evals/chat/selftest.py

測的是 harness 的程式把關（不是模型能力；模型能力用 evals/chat/run.py 量）：
- 卡住偵測：同樣的動作第二次得到同樣的結果時附提醒、第三次加強提醒（換技能或參數）、第四次停下這一回合（⛔），不會一直跑到步數上限；
- 沒有執行卻宣稱做完：這一回合沒有跑任何工具、回覆卻說「已經重新啟動了」→ 提醒一次；條件句、疑問句、真的有執行過工具的不提醒；
- 程式核對後交回的提醒（上一條、列了編號的項目沒有都答…）是程式寫的話：網頁與 CLI 的迴圈用系統的角色接進對話，不當成使用者的話（設計筆記 2.245）；
- 路徑找不到時列出相近的路徑（view_file／list_dir／change_dir）；
- 兩階段揭露照舊：技能名稱回規格文件、腳本路徑才執行；不在技能清單裡的名稱（例如 2026-11 拿掉的 workflow_run、task_run）不會被當成技能；
- 改過的設定（網頁的「模型」「系統參數」）：兩層、存檔與恢復、馬上生效的與重新啟動才生效的、真的重新啟動伺服器；thinking 只對支援的模型送出；
- prompts/ 裡給模型的文字都讀得到（讀不到時程式不會報錯，只會默默變成空的）。
- CLI 的主迴圈（真的 cli.main()）：會改變狀態的技能先問 y/n，n 不執行、y 才執行；
- 說要去做卻沒有動作（「我會先查…」、action 是 null）：提醒一次；問使用者的、做過的事不提醒。
- 收據：寫收據的腳本執行完讀得到收據、軌跡記摘要、存檔旁邊存一份、刪存檔時一起刪；規格裡給程式看的欄位不給模型。
- 對話框直接叫技能（「/<技能名> <參數>」，框架討論紀錄第 5 節〈mc1〉）：不叫 AI、照規格讀參數、確認關卡、#編號與主對話的紀錄、
  在網頁背景跑的（追蹤、提醒）與動態區的目錄（背景的內容不寫，〈role〉第三版）、CLI、有骨架的技能、每一次存一筆。
- 回覆的字串上限（第 5 步 5-1b）：schema 的 thought、command、args 有上限（都在 SCHEMA_MAX_CHARS 以內）、reply 沒有；command 寫成 null 當成沒有動作；寫到上限被截斷的不執行、
  重問一次（提醒只放進那一次送出的快照），還是被截斷就不執行那個動作，對話裡不留那段截斷的參數。
每一個情境都在臨時目錄複製一份專案，不碰正式的 logs/。"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
COPY = ["agent_core", "skills_system", "prompts", "web_app", "vision"]


class FakeMain:
    """主模型的假回覆：每次 ask_ai 依序取一個 {thought, reply, action}；用完了就回「沒有動作」。每一句的第一次回覆（format 有 pick：主 session
    先挑對話手冊的一種，〈role〉第三版）挑「自己做」、reply 空、action null——不能直接當回覆，程式照舊叫一次主模型，劇本從那一次開始取：這裡測
    主迴圈本身（主 session 用自己的技能）；第一次回覆能用就是回覆、挑了別的怎麼做在 evals/gate/selftest.py 測。"""

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0
        self.sent = []          # 每一次 ask_ai 送出的全文（看程式的提醒是誰說的）
        self.mood_q, self.moods = [], []                    # 句型站（mood.py）：照 evals/fake_mood.kind_of 回

    def __call__(self, model=None, messages=None, format=None, **kw):
        from evals import fake_mood                         # 句型站（mood.py）那一次：另外記在 moods，不算進 calls（舊的題目照舊數 AI 的那幾次）
        if fake_mood.is_mood(format):
            item = self.mood_q.pop(0) if self.mood_q else None
            item = item(messages) if callable(item) else item
            self.moods.append({"messages": messages, "kind": item})
            content = item[4:] if isinstance(item, str) and item.startswith("RAW:") else fake_mood.answer(messages, item)
            return {"message": {"content": content}, "prompt_eval_count": 100, "eval_count": 20}
        props = sorted((format or {}).get("properties", {})) if isinstance(format, dict) else []
        if "pick" in props and format["properties"]["pick"].get("type") == "array":
            from agent_core.main_session import gate
            book, _ = gate.load(os.path.join(PROJECT, "skills_system"))
            own = {k["name"] for k in book["kinds"] if k["action"] == gate.OWN}
            listed = messages[0]["content"].split("清單：")[-1]           # 主 session 的 system prompt 的對話手冊（gate.handbook_block）
            ids = [m.group(1) for m in re.finditer(r"^(\d+)\. ([^：\n]+)：", listed, re.M) if m.group(2) in own]
            first = {"reason": "（測試）自己做", "pick": ids[:1], "thought": "", "reply": "", "action": None}
            return {"message": {"content": json.dumps(first, ensure_ascii=False)}, "prompt_eval_count": 100, "eval_count": 5}
        if "action" in props:
            self.calls += 1
            self.sent.append(messages)
            data = self.script.pop(0) if self.script else {"thought": "", "reply": "好的。", "action": None}
            return {"message": {"content": json.dumps(data, ensure_ascii=False)}, "prompt_eval_count": 100, "eval_count": 20}
        return {"message": {"content": "（摘要）"}, "prompt_eval_count": 100, "eval_count": 20}


def step(cmd, args="", reply="執行中"):
    return {"thought": "照做", "reply": reply, "action": {"command": cmd, "args": args}}


def say(reply):
    return {"thought": "回覆", "reply": reply, "action": None}


def make_env():
    tmp = tempfile.mkdtemp(prefix="chat_selftest_")
    for item in COPY:
        src = os.path.join(PROJECT, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(tmp, item), ignore=shutil.ignore_patterns("__pycache__"))
        elif os.path.exists(src):
            shutil.copy2(src, os.path.join(tmp, item))
    # 這裡測主迴圈本身（直接執行 ls、cat 這些工具）：拿掉領域的清單，工具不交給領域（分領域在 evals/orch/selftest.py 測）
    os.remove(os.path.join(tmp, "skills_system", "DOMAIN.md"))
    return tmp


def main():
    tmp = make_env()
    os.environ["AGENT_PERF_LOG"] = "0"
    os.environ.pop("EVAL_MODEL", None)        # 不叫模型：假的 remind 裡「從列的挑一個」照代替的挑（scenarios._remind_on；設了 EVAL_MODEL 是真的模型評測）
    sys.path.insert(0, tmp)
    sys.path.append(PROJECT)                  # evals/browser.py（無頭的 Chrome）從專案讀
    cwd = os.getcwd()
    os.chdir(tmp)
    results = []
    try:
        import ollama
        ollama.list = lambda: {"models": []}
        from web_app import flows
        from web_app.state import agent, state
        agent.current_cwd = tmp
        state["auto_mode"] = True

        def turn(user, script):
            fake = FakeMain(script)
            ollama.chat = fake
            agent.set_current_task(user)
            agent.messages.append({"role": "user", "content": user})
            events = []
            flows.run_turn(events)
            tools = [e["text"] for e in events if e.get("channel") == "tool"]
            system = [e["text"] for e in events if e.get("channel") == "system"]
            return fake, tools, system

        def check(name, fn):
            try:
                fn()
                results.append((name, True, ""))
                print(f"✅ {name}")
            except Exception as e:
                import traceback
                results.append((name, False, traceback.format_exc()))
                print(f"❌ {name}：{e}")

        def t_stuck():
            fake, tools, system = turn("看一下 nope.txt", [step("scripts/cat_cmd.py", "nope.txt")] * 6)
            assert fake.calls == 4, f"第四次就該停下來（v4.1），實際呼叫了 {fake.calls} 次模型"
            assert agent.stuck and "nope.txt" in agent.stuck, agent.stuck
            assert "系統提醒" in tools[1] and "系統提醒" not in tools[0], tools[:2]
            assert "這個做法行不通" in tools[2] and "再重複一次" in tools[2], "第三次要加強提醒、要它換技能或參數"
            assert any(s.startswith("⛔") for s in system), system
            assert tools[3].startswith("[ERROR]"), "第一行一定還是 [ERROR]"

        def t_same_error_not_consecutive():
            script = [step("scripts/cat_cmd.py", "missing.txt"), step("scripts/ls_cmd.py", "."), step("scripts/cat_cmd.py", "missing.txt"),
                      step("scripts/ls_cmd.py", "skills_system"), step("scripts/cat_cmd.py", "missing.txt"),
                      step("scripts/ls_cmd.py", "agent_core"), step("scripts/cat_cmd.py", "missing.txt"), say("找不到")]
            fake, tools, system = turn("讀 missing.txt", script)
            assert "系統提醒" in tools[2], "不連續、但同樣的錯誤第二次也要提醒（v4.1）"
            assert fake.calls == 7 and agent.stuck, (fake.calls, agent.stuck)

        def t_reset_each_turn():
            fake, tools, system = turn("再試一次別的", [say("好的，請告訴我正確的檔名。")])
            assert agent.stuck is None and fake.calls == 1, (agent.stuck, fake.calls)

        def reminded(fake, head, messages=None):
            """程式核對後交回的提醒（turn_guard.reply_check）是程式寫的話：接進對話的那一則角色是系統（protocol.program_message），
            不在使用者的位置；下一次送出時動態區接在它後面（_with_state_tail）。設計筆記 2.245。"""
            from agent_core.common.protocol import PROGRAM_ROLE
            if messages is not None:
                told = [m for m in messages if m["content"].startswith(head)]
                assert len(told) == 1 and told[0]["role"] == PROGRAM_ROLE, [(m["role"], m["content"][:40]) for m in told]
            last = fake.sent[1][-1]          # 提醒之後那一次送出的最後一則
            assert last["role"] == PROGRAM_ROLE and last["content"].startswith(head), (last["role"], last["content"][:60])
            assert "## Current Agent State" in last["content"], "動態區接在提醒的後面（同一則）"

        def t_check_reminder_system():
            # 程式核對後交回的提醒有兩種開頭：[harness]（沒做卻說做了、說要做卻沒動作）與【系統核對】（列了編號的項目沒有都答、依報告回答的 answers
            # 沒過核對）。以前四個迴圈都用使用者的角色接進對話，【系統核對】那幾種被當成使用者的話：〈這段對話〉寫成「人：【系統核對】…」、
            # 壓縮時當成使用者的原話留下、摘要與存檔標 [user]（7b48a1d 的主對話量測：照先前的答那一次載入的〈這段對話〉就有這一行）
            from agent_core.common.protocol import PROGRAM_ROLE
            head = "【系統核對】"
            ask = "幫我整理 amr_07 的狀況：1. 原因 2. 處理建議"
            script = [say("原因：amr_07 的電量太低。"), say("原因：amr_07 的電量太低。\n處理建議：先送去充電。")]
            fake, tools, system = turn(ask, script)
            assert fake.calls == 2, f"漏了第 2 項：交回一次再問，實際 {fake.calls} 次"
            reminded(fake, head, agent.messages)
            dialog = [x["text"] for x in agent.map_sources()["這段對話"]]
            assert any(t.startswith("人：幫我整理") for t in dialog) and not any(head in t for t in dialog), dialog
            keep = (list(agent.user_words), agent.user_words_dropped)
            try:                                  # 壓縮時逐字留下的使用者原話
                agent._keep_user_words(agent.messages[1:])
                kept = [w["text"] for w in agent.user_words]
                assert any(t.startswith("幫我整理") for t in kept) and not any(head in t for t in kept), kept
            finally:
                agent.user_words[:], agent.user_words_dropped = keep
            for render in (agent._render_messages_for_summary, agent._render_messages_for_archive):
                text = render(agent.messages[1:])
                assert f"[harness]\n{head}" in text and f"[user]\n{head}" not in text and "[system]" not in text, text[-600:]
            # CLI 的主迴圈（真的 cli.main()）也一樣
            fake = FakeMain(list(script))
            out, asked = run_cli(["/auto on", ask], fake)
            assert fake.calls == 2, (fake.calls, out[-800:])
            reminded(fake, head)

        def t_claim():
            fake, tools, system = turn("幫我重新啟動 nav2", [say("已經幫你重新啟動 nav2 了。"), say("抱歉，我還沒有執行任何動作；要重新啟動 nav2 需要先確認容器。")])
            assert fake.calls == 2, f"應該提醒一次後再問一次，實際 {fake.calls} 次"
            reminded(fake, "[harness] 你在這一回合沒有執行任何工具")
            assert any("沒有執行任何工具" in s for s in system), system

        def t_claim_only_once():
            fake, tools, system = turn("重啟 amcl", [say("已重新啟動 amcl。"), say("已重新啟動 amcl。"), say("已重新啟動 amcl。")])
            assert fake.calls == 2, f"每回合最多提醒一次，實際 {fake.calls} 次"

        def t_hedge_no_nudge():
            for reply in ("如果要重新啟動 nav2，我可以幫你執行，要嗎？", "還沒有重新啟動，需要你先確認。", "目前無法建立連線。"):
                fake, tools, system = turn("nav2 怎麼了", [say(reply)])
                assert fake.calls == 1, (reply, fake.calls)

        def t_claim_describes_state():
            # 描述數據或系統的狀態（前面有主詞）不是宣稱做了：數據診斷的追問常寫「指令已停止發布」「系統已完成初始化」
            reply = "根據報告，/cmd_vel_raw 在 +34.25s 已停止發布，安全閘到最後仍是 LIMITED；馬達的警告解除之前，系統已完成的限速不會自己解除。"
            fake, tools, system = turn("那要怎麼讓安全閘恢復？", [say(reply)])
            assert fake.calls == 1 and not any("沒有執行任何工具" in s for s in system), (fake.calls, system)

        def t_claim_after_tool_ok():
            fake, tools, system = turn("看一下 prompts/AGENT.md 的開頭", [step("scripts/cat_cmd.py", "prompts/AGENT.md"), say("已經讀完了，重點如下…")])
            assert fake.calls == 2 and not any("沒有執行任何工具" in s for s in system), (fake.calls, system)

        def t_path_suggestions():
            fake, tools, system = turn("看 agent_core/main_session/Agent.py", [step("scripts/cat_cmd.py", "agent_core/main_session/Agent.py"), say("找不到")])
            assert "相近的路徑：agent_core/main_session/agent.py" in tools[0], tools[0]
            fake, tools, system = turn("列出 skills_system/script", [step("scripts/ls_cmd.py", "skills_system/script"), say("好")])
            assert "相近的路徑：skills_system/scripts" in tools[0], tools[0]
            fake, tools, system = turn("切到 Agent_core", [step("scripts/cd_cmd.py", "Agent_core"), say("好")])
            assert "相近的路徑：agent_core" in tools[0], tools[0]

        def t_two_stage_disclosure():
            fake, tools, system = turn("看 prompts/AGENT.md", [step("view_file", "prompts/AGENT.md"), step("scripts/cat_cmd.py", "prompts/AGENT.md"), say("好")])
            assert "規格文件" in tools[0] and tools[1].startswith("[PASS] 檔案內容"), [t[:80] for t in tools]
            # 不在技能清單裡的名稱（2026-11 拿掉的 workflow_run 與工作流的名稱）：不是技能、不載入任何規格，system prompt 也不再列工作流
            assert agent._load_skill_doc("workflow_run") is None and agent._load_skill_doc("config_edit") is None
            assert "workflow_run" not in agent.get_system_prompt() and "## 工作流" not in agent.get_system_prompt()
            # 2026-11-18 拿掉的 task_run（任務引擎）也一樣
            assert agent._load_skill_doc("task_run") is None and "task_run" not in agent.get_system_prompt()

        def t_script_skill_map():
            # 腳本 → 技能：規格裡 `EXECUTE: scripts/<x>.py` 指令位置的腳本都對回那個技能（只提到的不算：code_ast_reader 的範例把
            # scripts/ls_cmd.py 當成參數，以前 ls_cmd.py 被認成 code_ast_reader，任務的 worker 用 list_dir 被擋）
            import re
            from agent_core.execution import skill_spec
            mapping = agent._script_skill_map()
            for skill, p in skill_spec.spec_files(agent.tools_dir).items():     # tools/ 與領域資料夾裡自己帶腳本的技能檔
                for s in re.findall(r"EXECUTE:\s*scripts/([A-Za-z0-9_]+\.py)", open(p, encoding="utf-8").read()):
                    assert mapping.get(s) == skill, (s, mapping.get(s), skill)
            assert mapping["ls_cmd.py"] == "list_dir" and mapping["cat_cmd.py"] == "view_file"

        def t_prompts_loaded():
            # 給模型的文字都在 prompts/：路徑錯了不會報錯（AGENT.md、上下文的規則、記憶、維運／提煉的 prompt 都會默默變成空的），所以直接檢查讀到的內容
            text = agent.get_system_prompt()
            with open(os.path.join(tmp, "prompts", "AGENT.md"), encoding="utf-8") as f:
                first = next(line for line in f.read().splitlines() if line.strip())
            assert first in text, "system prompt 裡沒有 prompts/AGENT.md"
            assert "## Context Mode：harness\n" in text and "工具使用檢索清單" in text, "system prompt 裡沒有上下文的規則（system_prompt.md 的 context_rules）"
            assert "No long-term memory." in text, "還沒有請它記住任何事"
            from agent_core.verification.extract import read_prompt as extract_prompt
            for name in ("worker.md", "merger.md"):
                assert extract_prompt(name).strip(), f"讀不到 prompts/extract/{name}"

        def fake_show(model):
            return {"capabilities": ["completion", "thinking"] if str(model).startswith(("gemma4", "deepseek-r1")) else ["completion", "tools"]}

        class ThinkingMain(FakeMain):
            """記下每次主對話呼叫送的 think，回覆附上 message.thinking（像 Ollama 的 thinking 模式）。"""
            def __init__(self, script):
                super().__init__(script)
                self.thinks = []

            def __call__(self, model=None, messages=None, format=None, **kw):
                res = super().__call__(model=model, messages=messages, format=format, **kw)
                if "action" in sorted((format or {}).get("properties", {})):
                    self.thinks.append(kw.get("think"))
                    if kw.get("think"):
                        res["message"]["thinking"] = "先想一下（思考內容）：使用者只是問好。"     # 字不跟 system prompt 撞（對話手冊有「打招呼」）
                return res

        def t_think_main():
            from agent_core.common import model_caps
            ollama.show = fake_show
            model_caps._cache.clear()
            old_model, old_think = agent.model, agent.main_think
            try:
                agent.set_main_model("gemma4:26b")
                agent.main_think = True
                fake = ThinkingMain([say("你好")])
                ollama.chat = fake
                agent.set_current_task("你好")
                agent.messages.append({"role": "user", "content": "你好"})
                events = []
                flows.run_turn(events)
                assert fake.thinks == [True], f"支援 thinking 的模型打開後要送 think=True：{fake.thinks}"
                assert any(e.get("channel") == "thinking" and "（思考內容）" in e["text"] for e in events), "右欄要有模型的思考"
                assert not any("（思考內容）" in (m.get("content") or "") for m in agent.messages), "思考內容不進對話"
                agent.set_main_model("qwen2.5-coder:32b")       # 不支援 thinking：開關開著也不送（Ollama 會回 400）
                fake = ThinkingMain([say("你好")])
                ollama.chat = fake
                agent.messages.append({"role": "user", "content": "再一次"})
                events = []
                flows.run_turn(events)
                assert fake.thinks == [False], fake.thinks
                assert not any(e.get("channel") == "thinking" for e in events)
            finally:
                agent.set_main_model(old_model)
                agent.main_think = old_think

        def t_settings():
            # 改過的設定（agent_core/common/settings.py）與網頁的「模型」「系統參數」兩頁（web_app/params.py）
            from agent_core.common import config, settings
            from agent_core.common.model_caps import think_arg
            from web_app import params
            path, old, had = os.path.join(tmp, "user", "settings.json"), (agent.model, agent.main_think, state["auto_mode"]), params.available_models
            ollama.show = fake_show
            params.available_models = lambda: ["gemma4:26b", "gemma4:e4b"]

            def one(key):
                return next(p for groups in params.view()["pages"].values() for g in groups for p in g["params"] if p["key"] == key)

            def refused(data, *words):
                before = open(path, encoding="utf-8").read()
                try:
                    params.update(data)
                except ValueError as e:
                    assert all(w in str(e) for w in words), (words, str(e))
                else:
                    raise AssertionError(("應該擋下來", data))
                assert open(path, encoding="utf-8").read() == before, ("擋下來的不能存", data)
            try:
                # 沒有經過程式的入口（測試、評測）：不讀也不寫；換模型照樣換（整理用的跟著換）
                assert "gemma4:26b" in params.update({"WEB_CONSOLE_MODEL": "gemma4:26b"}) and agent.model == agent.summary_model == "gemma4:26b"
                assert settings.read() == {} and not os.path.exists(settings.PATH), "沒有經過入口：不寫"
                assert settings.load(path) is None and params.view()["waiting"] == 0
                # 每一個都有名稱、說明、預設值，預設值在範圍裡；鍵是 config.py 真的在讀的（連線的那幾個來自讀法檔）
                every = [p for groups in params.view()["pages"].values() for g in groups for p in g["params"]]
                assert len(every) == len({p["key"] for p in every}) > 25 and all(p["name"] and p["help"] for p in every), every
                assert all(p["min"] <= float(p["default"]) <= p["max"] for p in every if "min" in p), [p for p in every if "min" in p]
                known = {*config.FACTORY, "VISION_MODEL", "OLLAMA_HOST"}
                assert {p["key"] for p in every if p["key"] not in known} == {"RMF_WEB_CONSOLE_URL", "RMF_PG_SERVICE", "RMF_MAPS_DIR"}, "連線的位址照讀法檔列"
                # 存：只放改過的；要重新啟動的標出來（現在用的還是舊的）；改回預設的從改過的那一份拿掉；馬上生效的當場換
                assert params.update({"AGENT_ROSTER_SHOW": "8", "RMF_WEB_CONSOLE_URL": "http://10.0.0.5:8020"}).startswith("存好了：名字對不到時列幾個 8 個、")
                assert set(settings.read()) == {"AGENT_ROSTER_SHOW", "RMF_WEB_CONSOLE_URL"} and params.view()["waiting"] == 2
                assert (one("AGENT_ROSTER_SHOW")["value"], one("AGENT_ROSTER_SHOW")["changed"], one("AGENT_ROSTER_SHOW")["waiting"]) == ("8", True, True)
                params.update({"AGENT_ROSTER_SHOW": str(config.FACTORY["AGENT_ROSTER_SHOW"])})
                assert set(settings.read()) == {"RMF_WEB_CONSOLE_URL"} and not one("AGENT_ROSTER_SHOW")["changed"], "跟預設一樣：不留"
                params.update({"WEB_CONSOLE_MODEL": "gemma4:e4b", "AGENT_MAIN_THINK": "on"})
                assert agent.model == "gemma4:e4b" and agent.main_think is True and think_arg(agent.model, agent.main_think) is True
                ev = []
                from web_app.commands import handle_slash_command
                handle_slash_command("/auto off", ev)
                assert state["auto_mode"] is False and "關了" in ev[-1]["text"], ev
                handle_slash_command("/auto on", ev)
                assert state["auto_mode"] is True and settings.read()["AGENT_AUTO"]["value"] == "on" and params.view()["waiting"] == 1, "自動接續存起來"
                # 不合的：說哪一項、可以填什麼，全部不存
                refused({"AGENT_ROSTER_SHOW": "99"}, "名字對不到時列幾個", "1～20")
                refused({"AGENT_ROSTER_SHOW": "8", "AGENT_NUM_CTX": "abc"}, "一次最多讀多少", "整數")
                refused({"AGENT_SOFT_RATIO": "0.8"}, "多長就在答完之後整理", "0.75")          # 要比「多長就先整理再回答」小
                refused({"WEB_CONSOLE_MODEL": "沒有這個"}, "沒有這個", "Ollama 沒有")
                refused({"RMF_WEB_CONSOLE_URL": ""}, "不能是空的")
                refused({"NOPE": "1"}, "沒有這個參數")
                # 檔案寫壞：照實說、這一次照預設；不蓋掉那一份
                with open(path, "w", encoding="utf-8") as f:
                    f.write("{壞掉")
                assert "讀不懂" in settings.load(path) and "讀不懂" in params.view()["problem"]
                refused({"AGENT_ROSTER_SHOW": "8"}, "讀不懂")
            finally:
                settings._file, params.available_models = None, had
                agent.set_main_model(old[0])
                agent.main_think, state["auto_mode"] = old[1], old[2]

        def t_settings_page():
            # 真的伺服器（另一個行程，入口是 web_console.py）：存了、重新啟動之後用新的值；改回預設再重新啟動就是預設；AI 在回答時不重新啟動由 lock 擋。
            # 這台有 Chrome 時從網頁按：換頁、改、存、按「重新啟動」、「已改・恢復預設」、填錯的留著並說原因
            import socket
            import threading
            import urllib.error
            import urllib.request
            shutil.copy2(os.path.join(PROJECT, "web_console.py"), tmp)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            url = f"http://127.0.0.1:{port}"
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            def call(path, body=None):
                req = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                with opener.open(req, timeout=20) as r:
                    return json.loads(r.read())

            def up(limit=30):
                for _ in range(limit * 10):
                    try:
                        return call("/api/status")
                    except OSError:
                        time.sleep(0.1)
                raise AssertionError("伺服器沒有起來")

            def shown(key):
                return next(p for groups in call("/api/settings")["pages"].values() for g in groups for p in g["params"] if p["key"] == key)

            def refused(path, code, **headers):
                req = urllib.request.Request(url + path, data=b"{}", headers=headers)
                try:
                    opener.open(req, timeout=20).close()
                except urllib.error.HTTPError as e:
                    assert e.code == code, (path, e.code)
                    return json.loads(e.read())["error"]
                raise AssertionError(f"{path} 應該不收")
            # 同一個行程裡的伺服器：AI 在回答時不重新啟動；換不成的時候放開對話的鎖（不然之後都不能對話）
            from http.server import ThreadingHTTPServer
            from web_app import server
            local, real = ThreadingHTTPServer(("127.0.0.1", port), server.ConsoleHandler), server.restart
            local.handle_error = lambda *a: None
            threading.Thread(target=local.serve_forever, daemon=True).start()
            tried = []
            server.restart = lambda: tried.append(1) or 1 / 0
            try:
                # 〈這台主機〉（換主機的檢查，evals/host/selftest.py 測查的本身）：路由照現在用的對話模型查，回每一行、第一行的總結與幾點查的
                asked, real_run, before = [], server.hostcheck.run, agent.model
                server.hostcheck.run = lambda root, models: asked.append(models) or [{"name": "Python", "ok": True, "now": "3.12", "fix": ""},
                                                                                     {"name": "套件 x", "ok": False, "now": "沒裝", "fix": "裝 x"}]
                agent.set_main_model("route-check:7b")             # 網頁上換過的（跟設定的不一樣）
                try:
                    got = call("/api/hostcheck")
                finally:
                    server.hostcheck.run = real_run
                    agent.set_main_model(before)
                assert got["rows"][1] == {"name": "套件 x", "ok": False, "now": "沒裝", "fix": "裝 x"} and got["head"] == "這台主機：2 項，1 項好了、1 項沒好", got
                assert re.fullmatch(r"\d\d:\d\d:\d\d", got["at"]) and asked[0][0] == ("對話用的模型", "route-check:7b"), (got, asked)
                with server.lock:
                    assert "還在回答" in refused("/api/restart", 409) and not tried
                assert call("/api/restart", {}) == {"ok": True}
                assert server.lock.acquire(timeout=5), "換不成：鎖要放開"      # 回了「好」之後才去換：等到鎖放開，那一次才真的做完
                server.lock.release()
                assert tried == [1], tried
            finally:
                local.shutdown()
                local.server_close()
                server.restart = real                                        # 最後才換回真的：早了，還在跑的那一次會把測試自己重新啟動
            env = dict(os.environ, WEB_CONSOLE_PORT=str(port), OLLAMA_HOST="127.0.0.1:9", PYTHONDONTWRITEBYTECODE="1")
            proc = subprocess.Popen([sys.executable, "-B", "web_console.py"], cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                up()
                assert refused("/api/settings", 403, Origin="http://other.example") == refused("/api/send", 403, Origin="null"), "別的網站開的頁面不收"
                assert call("/api/settings", {"AGENT_ROSTER_SHOW": "8"})["settings"]["waiting"] == 1 and call("/api/restart", {}) == {"ok": True}
                time.sleep(0.5)
                up()
                assert (shown("AGENT_ROSTER_SHOW")["value"], shown("AGENT_ROSTER_SHOW")["waiting"]) == ("8", False) and proc.poll() is None, "重新啟動之後用新的值，還是同一個行程"
                req = urllib.request.Request(url + "/api/send", data=json.dumps({"message": "你好"}).encode(), headers={"Content-Type": "application/json"})
                with opener.open(req, timeout=60) as r:
                    said = [json.loads(x)["event"] for x in r.read().decode().splitlines() if json.loads(x)["type"] == "event"]
                assert [e["title"] for e in said if e["channel"] == "notice"] == ["沒有模型"] and "127.0.0.1:9" in str(said), ("沒開 Ollama：叫 AI 之前先問過（A①），說連不到哪裡", said)
                from evals import browser
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_settings_page 的網頁本身那一段略過）")
                    return
                page = browser.Page(chrome, os.path.join(tmp, "browser_settings"))
                note = "document.querySelector('.page:not([hidden]) .page-note').innerText"
                try:
                    page.go(url, ready="typeof showPage === 'function'")
                    page.js("document.querySelector('.nav-btn[data-page=params]').click(); 1")
                    page.until("inputs().length > 20", what="系統參數那一頁畫出來")
                    assert page.js("[document.getElementById('crumb').textContent, document.getElementById('page-chat').hidden]") == ["系統參數", True]
                    page.js("document.querySelector('[data-row=AGENT_ROSTER_SHOW] .mod-badge').click(); 1")
                    assert page.js("[inputs().find(x => x.dataset.key === 'AGENT_ROSTER_SHOW').value, document.querySelectorAll('.param-row.edited').length]") == ["5", 1]
                    page.js("document.querySelector('#page-params .page-head button').click(); 1")
                    page.until(f"{note}.includes('有 1 項要重新啟動才生效')", what="存好了、要重新啟動")
                    page.js("window.__before = true; document.querySelector('#page-params .page-note button').click(); 1")
                    page.until("!window.__before && typeof showPage === 'function'", timeout=30, what="重新啟動之後自己重新整理")
                    assert (shown("AGENT_ROSTER_SHOW")["value"], shown("AGENT_ROSTER_SHOW")["changed"]) == ("5", False), "改回預設：重新啟動之後就是預設"
                    page.js("showPage('params'); 1")
                    page.until("inputs().length > 20", what="重新整理之後再打開")
                    page.js("inputs().find(x => x.dataset.key === 'AGENT_ROSTER_SHOW').value = '99'; saveSettings(); 1")
                    page.until(f"{note}.includes('1～20')", what="填錯的說原因")
                    assert page.js("inputs().find(x => x.dataset.key === 'AGENT_ROSTER_SHOW').value") == "99", "填的留著"
                    page.js("document.getElementById('auto-switch').click(); 1")
                    page.until("document.getElementById('stat-mode').textContent === '自動接續'", what="左側的開關馬上生效")
                    # 啟用的領域（待辦 #153；這個伺服器沒有設環境變數＝照 DOMAIN.md 的〈預設啟用〉）：上面那一排寫開了哪些；按鈕照值亮；只剩一個再按它不收；
                    # 按「全部」存了馬上生效（不用重新啟動），上面那一排跟著換。這一段要有領域的清單（make_env 拿掉了），做完再拿掉
                    domain_md = os.path.join(tmp, "skills_system", "DOMAIN.md")
                    shutil.copy2(os.path.join(PROJECT, "skills_system", "DOMAIN.md"), domain_md)
                    page.js("showPage('params'); fetch('/api/status').then(r => r.json()).then(updateStatus); 1")
                    page.until("document.querySelectorAll('[data-row=AGENT_DOMAINS_ON] .chip').length > 2 && "
                               "document.getElementById('stat-domains').textContent.startsWith('領域：')", what="有領域的清單之後再打開")
                    row = shown("AGENT_DOMAINS_ON")
                    on = row["value"].split(",")
                    chips = "[...document.querySelectorAll('[data-row=AGENT_DOMAINS_ON] .chip.on')].map(b => b.dataset.domain || '全部')"
                    pill = "document.getElementById('stat-domains').textContent"
                    assert row["value"] == row["default"] and 0 < len(on) < len(row["choices"]), row
                    page.js("document.getElementById('crumb').scrollIntoView(); 1")
                    assert page.js(pill) == "領域：" + "；".join(c["label"] for c in row["choices"] if c["name"] in on) and page.js(chips) == on, (page.js(pill), page.js(chips))
                    if len(on) == 1:
                        page.js("document.querySelector('[data-row=AGENT_DOMAINS_ON] .chip.on').click(); 1")
                        page.until(f"{note}.includes('至少要開一個領域')", what="只剩一個再按它：不收")
                        assert page.js(chips) == on and not page.js("document.querySelector('[data-row=AGENT_DOMAINS_ON]').classList.contains('edited')")
                    page.js("document.querySelector('[data-row=AGENT_DOMAINS_ON] .chip.all').click(); 1")
                    assert page.js(chips) == [c["name"] for c in row["choices"]] + ["全部"] \
                        and page.js("document.querySelector('[data-row=AGENT_DOMAINS_ON]').classList.contains('edited')"), page.js(chips)
                    page.js("saveSettings(); 1")
                    page.until(f"{note}.includes('存好了：啟用的領域 全部')", what="存好了")
                    page.until(f"{pill} === '領域：全部'", what="上面那一排跟著換")
                    assert (shown("AGENT_DOMAINS_ON")["value"], shown("AGENT_DOMAINS_ON")["waiting"]) == ("all", False), "馬上生效、不用重新啟動"
                    call("/api/settings", {"AGENT_DOMAINS_ON": row["default"]})
                    os.remove(domain_md)
                    page.js("showPage('chat'); msgBox.value = '選字中'; msgBox.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', isComposing: true })); 1")
                    assert page.js("[working, msgBox.value]") == [False, "選字中"], "注音選字時按 Enter 不送出"
                finally:
                    page.close()
            finally:
                proc.terminate()
                proc.wait(15)

        def t_texts_page():
            # 「原始文本」那一頁（web_app/texts.py）：清單照資料夾自己列、照模組分（多一個領域不用改程式）；只給清單上的檔案（腳本、捷徑、../ 跳出去的不給）；
            # 沒有寫的路由；這份專案的內容每一份都列一次；網頁讀到的跟檔案一字不差；這台有 Chrome 時從網頁點
            import threading
            import urllib.error
            import urllib.parse
            import urllib.request
            from http.server import ThreadingHTTPServer
            from web_app import server, texts
            base = tempfile.mkdtemp(prefix="texts_selftest_")

            def put(rel, body="x\n"):
                path = os.path.join(base, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(body)
                return path
            for rel in ("skills_system/conversation/HANDBOOK.md", "skills_system/conversation/MAP.md", "skills_system/DOMAIN.md", "skills_system/SKILLS.md",
                        "skills_system/alpha/HANDBOOK.md", "skills_system/alpha/a.service.json", "skills_system/alpha/dictionary.json",
                        "skills_system/scripts/x_cmd.py", "skills_system/alpha/scripts/y_cmd.py", "skills_system/tools/t.md", "prompts/harness/gate.md", "prompts/README.md"):
                put(rel)
            put("skills_system/alpha/SKILLS.md", "# alpha：示範的系統\n說明\n")
            outside = put("elsewhere/secret.txt", "不在清單上\n")
            os.symlink(outside, os.path.join(base, "skills_system", "alpha", "link.md"))
            shown = lambda: [(g["title"], [(f["path"], f["kind"]) for f in g["files"]]) for g in texts.listing(base)]      # noqa: E731
            assert shown() == [("主 session", [("skills_system/conversation/HANDBOOK.md", "對話手冊"), ("skills_system/conversation/MAP.md", "對話知識拓樸"),
                                                 ("skills_system/DOMAIN.md", "領域的清單"), ("skills_system/SKILLS.md", "技能清單")]),
                               ("領域 alpha：示範的系統", [("skills_system/alpha/HANDBOOK.md", "手冊"), ("skills_system/alpha/SKILLS.md", "技能清單"),
                                                         ("skills_system/alpha/a.service.json", "讀法檔"), ("skills_system/alpha/dictionary.json", "字典")]),
                               ("技能說明（一個技能一份）", [("skills_system/tools/t.md", "")]),
                               ("給 AI 的字（prompts/）", [("prompts/README.md", ""), ("prompts/harness/gate.md", "")])], shown()
            assert [f["name"] for g in texts.listing(base) for f in g["files"]][-2:] == ["README.md", "harness/gate.md"], "名字寫那一組的資料夾裡的路徑（同名的分得出來）"
            put("skills_system/beta/FLOWS.md")
            assert ("領域 beta", [("skills_system/beta/FLOWS.md", "流程卡")]) in shown(), "多一個領域：資料夾放進去就列（沒有 SKILLS.md 的照資料夾的名字）"
            assert texts.read("skills_system/alpha/SKILLS.md", base)["text"] == "# alpha：示範的系統\n說明\n"
            for bad in ("skills_system/scripts/x_cmd.py", "skills_system/alpha/link.md", "skills_system/alpha/../../elsewhere/secret.txt", "../elsewhere/secret.txt",
                        outside, "skills_system/alpha/HANDBOOK.md/", ""):
                assert texts.read(bad, base) is None, bad
            listed = sorted(f["path"] for g in texts.listing() for f in g["files"])          # 這份專案（複製的）：內容的每一份都列、只列一次
            want = sorted(os.path.relpath(os.path.join(here, n), tmp) for top in ("skills_system", "prompts") for here, _, names in os.walk(os.path.join(tmp, top))
                          if not {"scripts", "__pycache__"} & set(os.path.relpath(here, tmp).split(os.sep)) for n in names)
            assert listed == want, sorted(set(listed) ^ set(want))
            local = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            local.handle_error = lambda *a: None
            threading.Thread(target=local.serve_forever, daemon=True).start()
            url, opener = f"http://127.0.0.1:{local.server_address[1]}", urllib.request.build_opener(urllib.request.ProxyHandler({}))

            def code(path, data=None):
                try:
                    with opener.open(urllib.request.Request(url + path, data=data), timeout=20) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, None
            try:
                status, got = code("/api/texts")
                assert status == 200 and got["groups"] == texts.listing() and got["groups"][0]["title"] == "主 session", got
                first = got["groups"][0]["files"][0]
                with open(os.path.join(tmp, first["path"]), encoding="utf-8") as f:
                    whole = f.read()
                status, got = code("/api/text?path=" + urllib.parse.quote(first["path"]))
                assert status == 200 and got["text"] == whole and got["path"] == first["path"] == "skills_system/conversation/HANDBOOK.md", (status, first)
                for bad in ("skills_system/scripts/ls_cmd.py", "../web_console.py", "/etc/hostname", "skills_system/../web_console.py", ""):
                    assert code("/api/text?path=" + urllib.parse.quote(bad))[0] == 404, bad
                assert code("/api/text?path=" + urllib.parse.quote(first["path"]), data=json.dumps({"text": "改"}).encode())[0] == 404 and code("/api/texts", data=b"{}")[0] == 404, "沒有寫的路由"
                with open(os.path.join(tmp, first["path"]), encoding="utf-8") as f:
                    assert f.read() == whole
                from evals import browser
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_texts_page 的網頁本身那一段略過）")
                    return
                page = browser.Page(chrome, os.path.join(tmp, "browser_texts"))
                try:
                    page.go(url, ready="typeof showPage === 'function'")
                    page.js("document.querySelector('.nav-btn[data-page=texts]').click(); 1")
                    page.until("document.querySelectorAll('#text-list .text-file').length > 10", what="原始文本的清單")
                    assert page.js("[document.getElementById('crumb').textContent, document.getElementById('page-chat').hidden, document.getElementById('page-texts').hidden, "
                                   "document.querySelector('#text-list .text-file').offsetParent !== null, "
                                   "document.querySelector('#text-list .text-group h3').textContent]") == ["原始文本", True, False, True, "主 session"], "這一頁看得到"
                    page.js("document.querySelector('#text-list .text-file').click(); 1")
                    page.until("document.getElementById('text-body').textContent.length > 0", what="點了看得到全文")
                    assert page.js("[document.getElementById('text-body').textContent, document.querySelector('.text-file.active').dataset.path]") == [whole, first["path"]]
                finally:
                    page.close()
            finally:
                local.shutdown()
                local.server_close()

        def t_status_strip():
            # 狀態列（第一百一十五次；web_app/static/index.html 的 #status-strip）：輸入框上面一直看得到上下文用量、工作目錄、目標容器、ROS 2 工作區；
            # 數字照 /api/status（伺服器在同一個行程：換 agent 的值，網頁跟著換）；超過才換顏色（跟伺服器整理的比法一樣）、旁邊寫字；
            # 收起來只剩上下文、重新整理之後還是收著；點上下文看細項；左邊選單沒有「系統資訊」
            import threading
            from http.server import ThreadingHTTPServer
            from agent_core.common.config import NUM_CTX, SOFT_TOKEN_THRESHOLD, TOKEN_THRESHOLD
            from evals import browser
            from web_app import server
            chrome = browser.chrome_path()
            if chrome is None:
                print("   （這台沒有 Chrome：t_status_strip 略過）")
                return
            local = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            local.handle_error = lambda *a: None
            threading.Thread(target=local.serve_forever, daemon=True).start()
            before = (agent.current_cwd, agent.target_container, agent.last_prompt_tokens, agent.last_compression)
            now = {"used": NUM_CTX * 3 // 10, "busy": False}
            agent.context_tokens = lambda: now["used"]                     # 這個 agent 自己的值蓋過方法（測完拿掉）
            agent.compression_in_progress = lambda: now["busy"]
            agent.current_cwd, agent.target_container, agent.last_prompt_tokens, agent.last_compression = "/srv/plant/line_a/cell_3", None, None, None
            el = "document.getElementById"
            look = (f"({{pct: {el}('ctx-pct').textContent, state: {el}('ctx-state').textContent, cls: {el}('ctx-cell').className, "
                    f"fill: parseFloat({el}('ctx-fill').style.width), soft: parseFloat({el}('ctx-mark-soft').style.left), hard: parseFloat({el}('ctx-mark-hard').style.left), "
                    f"cwd: {el}('stat-cwd').textContent, cwd_full: {el}('stat-cwd').title, box: {el}('stat-container').textContent, "
                    f"seen: [...document.querySelectorAll('#status-strip > *')].filter(e => e.offsetWidth > 0).map(e => e.id || e.firstChild.textContent), "
                    f"detail: {el}('ctx-detail').offsetHeight > 0 ? {el}('ctx-detail').innerText : ''}})")
            refresh = "fetch('/api/status').then(r => r.json()).then(updateStatus).then(() => 1)"
            cells = ["strip-toggle", "ctx-cell", "工作目錄", "容器", "ROS 2"]
            whole = f"[{el}('stat-container'), {el}('stat-ros2-workspace')].every(b => b.scrollWidth <= b.clientWidth)"   # 值整個看得到（工作目錄太窄時可以縮，全文在說明）
            pct = lambda n: f"{int(n * 100 / NUM_CTX + 0.5)}%"           # noqa: E731  網頁的 Math.round（.5 進位）
            page = browser.Page(chrome, os.path.join(tmp, "browser_strip"))
            try:
                page.go(f"http://127.0.0.1:{local.server_address[1]}", ready="typeof updateStatus === 'function'")
                assert page.js(f"{el}('status-strip') !== null && !{el}('page-chat').hidden"), "對話頁打開就有狀態列"
                assert "系統資訊" not in page.js("document.querySelector('.sidenav').innerText"), "左邊選單沒有「系統資訊」（同一樣東西只放一個地方）"
                page.until(f"{el}('ctx-pct').textContent !== '-'", what="狀態列填好")
                got = page.js(look)
                assert (got["pct"], got["state"], got["cls"], got["box"], got["seen"], got["detail"]) == ("約 " + pct(now["used"]), "", "", "還沒有", cells, ""), got
                assert abs(got["fill"] - now["used"] * 100 / NUM_CTX) < 0.01 and abs(got["soft"] - SOFT_TOKEN_THRESHOLD * 100 / NUM_CTX) < 0.01 \
                    and abs(got["hard"] - TOKEN_THRESHOLD * 100 / NUM_CTX) < 0.01, ("兩條線照伺服器的兩個數字", got)
                assert (got["cwd"], got["cwd_full"]) == ("…/line_a/cell_3", "/srv/plant/line_a/cell_3"), ("太長只留最後兩層，全文在說明", got)
                assert page.js(whole), "容器、ROS 2 的值整個看得到（不被擠掉）"
                for used, busy, want in ((SOFT_TOKEN_THRESHOLD, False, ("", "")), (SOFT_TOKEN_THRESHOLD + 1, False, ("回答完會整理", "soft")),
                                         (TOKEN_THRESHOLD, False, ("回答完會整理", "soft")), (TOKEN_THRESHOLD + 1, False, ("下一句先整理", "hard")),
                                         (TOKEN_THRESHOLD + 1, True, ("整理中", "hard"))):
                    now["used"], now["busy"], agent.last_prompt_tokens = used, busy, 1      # 伺服器回報過準的數字：前面不加「約」
                    want = (pct(used),) + want
                    page.js(refresh)
                    got = page.js(look)
                    assert (got["pct"], got["state"], got["cls"]) == want, ("超過才換顏色、旁邊寫字", used, busy, got)
                now["used"], now["busy"], agent.target_container = NUM_CTX // 2, False, "plant_box"
                agent.last_compression = {"time": time.time(), "messages": 12, "summary_tokens": 800}
                page.js(refresh)
                page.js(f"{el}('ctx-cell').click(); 1")
                got = page.js(look)
                assert got["box"] == "plant_box" and got["cls"] == "" and page.js(whole), got
                for part in (f"{NUM_CTX // 2:,} / {NUM_CTX:,} tokens", f"{SOFT_TOKEN_THRESHOLD:,}", f"{TOKEN_THRESHOLD:,}", "你打的", "AI 寫的", "查到的",
                             f"整理用的模型：{agent.summary_model}", "12 則整理成約 800 tokens"):
                    assert part in got["detail"], ("點上下文看細項", part, got["detail"])
                page.js(f"{el}('strip-toggle').click(); 1")
                assert page.js(look)["seen"] == cells[:2], "收起來只剩上下文一格"
                page.reload(ready="typeof updateStatus === 'function'")
                page.until(f"{el}('ctx-pct').textContent !== '-'", what="重新整理之後填好")
                assert page.js(look)["seen"] == cells[:2], "重新整理之後還是收著"
                page.js(f"{el}('strip-toggle').click(); 1")
                assert page.js(look)["seen"] == cells, "再按一次打開"
            finally:
                page.close()
                local.shutdown()
                local.server_close()
                del agent.context_tokens, agent.compression_in_progress
                agent.current_cwd, agent.target_container, agent.last_prompt_tokens, agent.last_compression = before

        def t_checks_page():
            # 「定期檢查」（agent_core/background/checks.py；web_app/server.py 的 /api/checks/state、/api/checks/now；web_app/commands.py 的 /check；框架討論紀錄
            # 第八十九次 ③b 前半）：專案的讀法檔（調度系統 checks 一節的「要人處理」）、假的清單——伺服器回每一項（開關出廠關、看什麼、多久一次、最後一次、現在清單上）；
            # 「現在看」馬上讀一次、名字打錯說有哪幾項；/check 不經 AI 列出、/check now 馬上看（只有一項不用寫名字）、寫錯的回用法；系統參數有開關（出廠關）；
            # 這台有 Chrome 時：左側寫幾項、清單上幾件，那一頁一項一張、關著寫的標「對話裡沒說」、按「現在看」上面寫看過了；開關打開之後寫的進對話、一則一次
            import threading
            import urllib.request
            from datetime import datetime
            from http.server import ThreadingHTTPServer
            from agent_core.background import track
            from web_app import commands, params, server
            found, bad = track.checks_from(agent.base_path, os.path.join(tmp, "checks_page"))
            assert bad == [] and [c.domain for c in found] == ["rmf_dispatch"], (bad, [c.domain for c in found])
            [c] = found
            now, items = [1798264000.0], []
            c.clock = lambda: now[0]
            c.fetch = lambda view: ({"available": True, "stamp": now[0], "items": [dict(x) for x in items], "ages": {}}, None)
            hms = lambda t: datetime.fromtimestamp(t).strftime("%H:%M:%S")              # noqa: E731
            svc = track._service["it"] = track.Service([], os.path.join(tmp, "checks_page_jobs"), checks=[c], check_auto=False)
            local = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            local.handle_error = lambda *a: None
            threading.Thread(target=local.serve_forever, daemon=True).start()
            url, opener = f"http://127.0.0.1:{local.server_address[1]}", urllib.request.build_opener(urllib.request.ProxyHandler({}))

            def call(path, body=None):
                req = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                with opener.open(req, timeout=20) as r:
                    return json.loads(r.read())
            page = None
            try:
                got = call("/api/checks/state")
                [d] = got["checks"]
                it = d["items"][0]
                assert got["auto"] is False and d["domain"] == "rmf_dispatch" and len(d["items"]) == 1 \
                    and (it["name"], it["view"], it["every"], it["last"], it["now"]) == ("要人處理", "interruptions", 5.0, "", []), got
                assert call("/api/checks/now", {"name": "沒有的"}) == {"ok": False, "error": "沒有「沒有的」這一項（有 要人處理）"}
                first = call("/api/checks/now", {"name": "要人處理"})
                assert first["ok"] and first["item"]["last"] == f"{hms(now[0])} 第一次讀：清單上 0 件（之前就在的不算新的）", first
                items.append({"key": "robot:tb1:offline", "situation": "S2", "kind": "offline", "level": "warning", "robot": "tb1", "package": "",
                              "since": now[0] + 6, "detail": {}, "actions": ["clear_offline"]})
                now[0] += 10
                ev = []
                assert commands.handle_slash_command("/check now", ev) and len(ev) == 1, ev           # 只有一項：名字不用寫
                line = "車離線（S2）｜等級 注意｜車 tb1｜開始 4 秒前"
                assert ev[0]["text"].startswith("「要人處理」馬上看了一次：\n「要人處理」：讀 interruptions（") and f"  最後一次：{hms(now[0])} 清單上 1 件：新的 1、解除 0" in ev[0]["text"] \
                    and f"  現在清單上 1 件：\n  - {line}" in ev[0]["text"], ev[0]["text"]
                lines = svc.check_state()["checks"][0]["lines"]
                assert [(ln["text"], ln["shown"]) for ln in lines] == [(f"「要人處理」{hms(now[0])}：\n多了 1 件：\n- {line}", False)], lines
                listed = commands.check_text("")
                assert listed.startswith("定期檢查（關著：照樣看，只在「定期檢查」那一頁；程式做的，不叫 AI）\n「要人處理」：") and f"  - {line}" in listed, listed
                assert commands.check_text("now 沒有的") == "沒有「沒有的」這一項（有 要人處理）" and commands.check_text("x").startswith("用法：/check"), "打錯的"
                params.update({"AGENT_CHECK_AUTO": "on"})                                 # 左側的開關（不在兩頁上）：馬上生效
                assert svc.check_auto is True and call("/api/checks/state")["auto"] is True
                params.update({"AGENT_CHECK_AUTO": "off"})
                assert svc.check_auto is False
                from evals import browser
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_checks_page 的網頁本身那一段略過）")
                    return
                page = browser.Page(chrome, os.path.join(tmp, "browser_checks"))
                page.go(url, ready="typeof showPage === 'function'")
                page.until("document.getElementById('checks-count').textContent !== ''", what="左側寫幾項")
                assert page.js("[document.getElementById('checks-count').textContent, document.getElementById('checks-switch').checked]") == ["1 項・清單上 1 件", False]
                page.js("document.querySelector('.nav-btn[data-page=checks]').click(); 1")
                page.until("document.querySelectorAll('#checks-body .check-item').length === 1", what="定期檢查那一頁一項一張")
                card = page.js("document.querySelector('#checks-body .check-item').innerText")
                assert "要人處理" in card and "每 5 秒一次" in card and f"- {line}" in card and "（開關關著，對話裡沒說）" in card, card
                high = page.js("document.querySelector('#checks-body .check-item button').getBoundingClientRect().height")
                assert high < 45, ("「現在看」一行，不被說明擠成直的", high)
                page.js("document.querySelector('#checks-body .check-item button').click(); 1")
                page.until("document.querySelector('#page-checks .page-note').textContent.includes('看過了')", what="按「現在看」")
                said = ("[...document.querySelectorAll('#chat-log .entry.system')].filter(e => e.querySelector('.tag')?.textContent === '定期檢查')"
                        ".map(e => e.lastChild.textContent)")
                assert page.js(said) == [], "關著寫的不進對話"
                page.js("document.getElementById('checks-switch').click(); 1")   # 點左側的開關（網頁 → 伺服器 → 設定 → 背景）
                for _ in range(50):
                    if svc.check_auto:
                        break
                    time.sleep(0.1)
                assert svc.check_auto is True, "點了開關，背景的定期檢查打開"
                items.clear()                                  # 打開之後：說一次關著的時候幾件（不補發）、解除的那一則；之後再讀也不重畫
                now[0] += 10
                assert svc.check_now("要人處理")["ok"]
                page.until(f"{said}.length >= 2", what="打開之後寫的兩則進對話")
                time.sleep(2.5)
                shown = page.js(said)
                assert len(shown) == 2 and shown[0].startswith("定期檢查打開了：關著的時候（") and "新的 1 件、解除 0 件" in shown[0] \
                    and shown[1].startswith(f"「要人處理」{hms(now[0])}：\n解除 1 件：\n- 車離線（S2）｜等級 注意｜車 tb1（列了 "), shown
                assert page.js("[document.getElementById('checks-switch').checked, document.getElementById('checks-count').textContent]") == [True, "1 項・清單上 0 件"]
                params.update({"AGENT_CHECK_AUTO": "off"})                                # 改回出廠（存的那一份不留）
            finally:
                if page is not None:
                    page.close()
                track._service.pop("it", None)
                local.shutdown()
                local.server_close()

        def t_checks_add_page():
            # 定期檢查你加的（③b 後半，框架討論紀錄第九十一、九十二次；設計筆記 2.299）：專案的讀法檔（check_add 一節：車、工作包、站）、假的資源監控與即時畫面——
            # 伺服器的 /api/checks/options（按鈕：種類、名單、欄位；車不能選太久沒動時換成工作包）、add（dry 只核對、寫程式寫的那一句；名單上沒有的不存）、打錯的路由 404；
            # /check add 打開新增一項（不經 AI）、/check 列出你加的；這台有 Chrome 時真的點：「＋ 新增一項」→ amr_07、電量、低於 → 程式寫的那一句跟伺服器的一樣 → 存起來 →
            # 一張「你加的」、左側多一項、存在 added.json；現在看寫現在的；開關關掉標「關著」；「改」照存的那一份填好、改成變了才說存起來換掉那一張（開關照舊關著）；
            # 換到太久沒動東西跳到能選的工作包；移除（確認）之後只剩內建的；變成某個值（待辦 #205）：選了讀法檔 becomes 的在線，「什麼時候說」只有「變成「值」」（沒有變了才說、低於）、
            # 先選第一個值，點「變成「離線」」→ 程式寫的那一句跟伺服器的一樣 → 存起來 → 現在看標出是不是
            import threading
            import urllib.error
            import urllib.request
            from http.server import ThreadingHTTPServer
            from agent_core.background import track
            from agent_core.common.config import CHECK_ADDED_NAME
            from web_app import commands, server
            root = os.path.join(tmp, "checks_add_page")
            found, bad = track.checks_from(agent.base_path, root)
            assert bad == [] and [c.domain for c in found] == ["rmf_dispatch"], (bad, [c.domain for c in found])
            [c] = found
            now = [1798264000.0]
            c.clock = lambda: now[0]
            pkg = {"package_id": "p-1", "task": "WP_0815", "status": "RUNNING", "station_index": 0, "station_count": 2, "stations": ["8", "9"], "iteration": 0, "updated_at": now[0],
                   "current_item": {"item_id": "p-1::0::0::x-1", "station": "8", "status": "DISPATCHED", "robot_id": "amr_07", "waiting_for_robot": False, "assign_amr": ""}}

            def fetch(view):                      # 照查法的來源給：要人處理的清單、資源監控（車）、即時畫面（工作包）
                src = str(view.get("get") or view.get("stream") or "").rsplit("/", 1)[-1]
                if src == "interruptions":
                    return {"available": True, "stamp": now[0], "items": [], "ages": {}}, None
                if src == "resources":
                    return {"available": True, "age_sec": 0.0, "stamp": now[0], "occupancies": [], "stations": [],
                            "robots": [{"robot_id": "amr_07", "seen": True, "online": True, "battery_pct": 25, "is_charging": False}]}, None
                if src == "ws":
                    return {"orchestrtor": {"step_counter": 3, "packages": [pkg]}, "overpending_tasks": [], "raw_tasks": [], "processing_tasks": [], "buffer_tasks": [],
                            "robots": []}, None
                return None, f"沒有 {src}"
            c.fetch = fetch
            track._service["it"] = track.Service([], os.path.join(tmp, "checks_add_jobs"), checks=[c], check_auto=False)
            local = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            local.handle_error = lambda *a: None
            threading.Thread(target=local.serve_forever, daemon=True).start()
            url, opener = f"http://127.0.0.1:{local.server_address[1]}", urllib.request.build_opener(urllib.request.ProxyHandler({}))
            added = os.path.join(root, "rmf_dispatch", CHECK_ADDED_NAME)

            def call(path, body=None):
                req = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                with opener.open(req, timeout=20) as r:
                    return json.loads(r.read())
            page = None
            try:
                opts = call("/api/checks/options", {"domain": "", "thing": "", "kind": "now"})
                assert (opts["domain"], [t["name"] for t in opts["things"]], opts["thing"], opts["roster"]) == ("rmf_dispatch", ["車", "工作包", "站"], "車",
                                                                                                             [{"key": "amr_07", "label": "amr_07"}]), opts
                assert opts["fields"][0]["path"] == "" and opts["fields"][0]["label"].startswith("現況（") \
                    and [(f["path"], f["below"], [x["value"] for x in f["to"]]) for f in opts["fields"][1:]] == [
                        ("battery_pct", True, []), ("is_charging", False, []), ("online", False, ["true", "false"]), ("activity", False, ["moving", "idle", "working", "stalled"]),
                        ("held", False, ["true"]), ("fault_state", False, ["safety_timing", "await_reset"])], opts["fields"]
                assert call("/api/checks/options", {"domain": "rmf_dispatch", "thing": "車", "kind": "still"})["thing"] == "工作包", "車不能選太久沒動：換成工作包"
                spec = {"kind": "now", "thing": "車", "which": "amr_07", "field": "battery_pct", "below": 30, "every": 60}
                dry = call("/api/checks/add", {"domain": "rmf_dispatch", "spec": spec, "dry": True})
                assert dry["ok"] and dry["say"] == "每 1 分鐘看 amr_07 的電量（%），低於 30 才說" and c.added == [], dry
                nope = call("/api/checks/add", {"domain": "rmf_dispatch", "spec": dict(spec, which="amr_99")})
                assert nope["ok"] is False and nope["error"] == "現在的名單上沒有這個車（amr_99）" and c.added == [], nope
                try:
                    call("/api/checks/nope", {})
                    raise AssertionError("打錯的路由要 404")
                except urllib.error.HTTPError as e:
                    assert e.code == 404, e.code
                ev = []
                assert commands.handle_slash_command("/check add", ev) and [e["channel"] for e in ev] == ["system", "checks_add"], ev
                from evals import browser
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_checks_add_page 的網頁本身那一段略過）")
                    return
                page = browser.Page(chrome, os.path.join(tmp, "browser_checks_add"))
                page.go(url, ready="typeof openCheckAdd === 'function'")
                page.js("document.querySelector('.nav-btn[data-page=checks]').click(); 1")
                page.until("document.querySelectorAll('#checks-body .check-item').length === 1", what="定期檢查那一頁（內建的一項）")
                click = lambda scope, text: page.js(                                       # noqa: E731
                    f"(t => {{ const b = [...document.querySelectorAll({json.dumps(scope)})].find(b => b.textContent.trim() === t); if (!b || b.disabled) return false; "
                    f"b.click(); return true; }})({json.dumps(text, ensure_ascii=False)})")
                on = lambda text: f"[...document.querySelectorAll('#checks-add .chip.on')].some(b => b.textContent.trim() === {json.dumps(text, ensure_ascii=False)})"  # noqa: E731
                card = "[...document.querySelectorAll('#checks-body .check-item')].find(c => c.innerText.includes('你加的'))"
                button = lambda text: page.js(f"[...{card}.querySelectorAll('button')].find(b => b.textContent === {json.dumps(text, ensure_ascii=False)}).click(); 1")  # noqa: E731
                assert click("#page-checks .page-head button", "＋ 新增一項")
                page.until("!document.getElementById('checks-add').hidden && !!document.querySelector('#checks-add .say')", what="新增一項打開")
                for chip in ("amr_07", "電量（%）", "低於"):
                    assert click("#checks-add .chip", chip), chip
                    page.until(on(chip), what=f"點了「{chip}」")
                page.until("document.querySelector('#checks-add .say').textContent.includes('低於 30 才說')", what="程式寫的那一句")
                assert page.js("document.querySelector('#checks-add .say b').textContent") == dry["say"], "網頁上程式寫的那一句就是伺服器寫的"
                assert click("#checks-add .chip", "存起來")
                page.until("document.getElementById('checks-add').hidden && document.querySelectorAll('#checks-body .check-item').length === 2", what="存好：多一張")
                name = "amr_07 的電量（%）低於 30"
                with open(added, encoding="utf-8") as f:
                    assert [x["name"] for x in json.load(f)] == [name], "存在 added.json"
                assert page.js(f"{card}.querySelector('h3').textContent") == name + "你加的"
                page.until("document.getElementById('checks-count').textContent === '2 項・清單上 0 件'", what="左側多一項（清單上幾件只算內建的）")
                button("現在看")
                page.until(f"{card}.innerText.includes('車 amr_07｜電量（%） 25（低於 30）')", what="現在看：寫現在的")
                page.js(f"{card}.querySelector('input.switch').click(); 1")
                page.until(f"{card}.querySelector('h3').textContent.includes('關著')", what="開關關掉（標題旁邊的標籤；最近的變化本來就有「開關關著」幾個字）")
                assert c.added[0]["on"] is False
                button("改")
                page.until(f"(document.querySelector('#checks-add h3') || {{}}).textContent === {json.dumps('改「' + name + '」', ensure_ascii=False)}", what="改：照存的那一份")
                assert all(page.js(on(x)) for x in ("某個東西的現況", "車", "amr_07", "電量（%）", "低於", "1 分")), "照存的那一份填好"
                assert click("#checks-add .chip", "變了才說")
                page.until(on("變了才說"), what="改成變了才說")
                assert click("#checks-add .chip", "存起來")
                page.until(f"document.getElementById('checks-add').hidden && {card}.querySelector('h3').textContent.startsWith('amr_07 的電量（%）你加的')", what="改好：換掉那一張")
                assert [(x["name"], x["on"]) for x in c.added] == [("amr_07 的電量（%）", False)] and page.js("document.querySelectorAll('#checks-body .check-item').length") == 2, \
                    ("換掉、不是多一張；開關照舊關著", c.added)
                assert click("#page-checks .page-head button", "＋ 新增一項")
                page.until("!document.getElementById('checks-add').hidden && document.querySelector('#checks-add h3').textContent === '新增一項'", what="再打開新增一項")
                assert click("#checks-add .chip", "太久沒動")
                page.until(on("工作包"), what="換到太久沒動：東西跳到能選的工作包")
                page.until("document.querySelector('#checks-add .say').textContent.includes('都沒變超過 10 分鐘才說')", what="太久沒動的那一句")
                assert click("#checks-add .chip", "取消")
                page.until("document.getElementById('checks-add').hidden", what="取消")
                listed = commands.check_text("")
                assert "「amr_07 的電量（%）」（你加的，關著）：每 1 分鐘看 amr_07 的電量（%），變了才說" in listed, listed
                page.js("window.confirm = () => true; 1")
                button("移除")
                page.until("document.querySelectorAll('#checks-body .check-item').length === 1", what="移除之後只剩內建的")
                with open(added, encoding="utf-8") as f:
                    assert c.added == [] and json.load(f) == [], "移除了，存檔也拿掉"
                assert click("#page-checks .page-head button", "＋ 新增一項")
                page.until("!document.getElementById('checks-add').hidden && document.querySelector('#checks-add h3').textContent === '新增一項'", what="新增一項（變成某個值）")
                for chip in ("某個東西的現況", "amr_07", "在線"):
                    assert click("#checks-add .chip", chip), chip
                    page.until(on(chip), what=f"點了「{chip}」")
                page.until(on("變成「在線」"), what="選了在線：值照讀法檔，先選第一個")
                assert not page.js("[...document.querySelectorAll('#checks-add .chip')].some(b => ['變了才說', '低於'].includes(b.textContent.trim()))"), "變成的那一欄沒有變了才說、低於"
                assert click("#checks-add .chip", "變成「離線」")
                page.until("document.querySelector('#checks-add .say').textContent.includes('變成「離線」或不是「離線」了才說')", what="程式寫的那一句（變成）")
                becomes = call("/api/checks/add", {"domain": "rmf_dispatch", "spec": {"kind": "now", "thing": "車", "which": "amr_07", "field": "online", "to": "false", "every": 60},
                                                   "dry": True})
                assert page.js("document.querySelector('#checks-add .say b').textContent") == becomes["say"] == "每 1 分鐘看 amr_07 的在線，變成「離線」或不是「離線」了才說", becomes
                assert click("#checks-add .chip", "存起來")
                page.until("document.getElementById('checks-add').hidden && document.querySelectorAll('#checks-body .check-item').length === 2", what="存好（變成）")
                assert [(x["name"], x["field"], x["to"]) for x in c.added] == [("amr_07 的在線變成「離線」", "online", "false")], c.added
                button("現在看")
                page.until(f"{card}.innerText.includes('車 amr_07｜在線 在線（不是「離線」）')", what="現在看：標出是不是")
                button("移除")
                page.until("document.querySelectorAll('#checks-body .check-item').length === 1", what="移除（變成）")
            finally:
                if page is not None:
                    page.close()
                track._service.pop("it", None)
                local.shutdown()
                local.server_close()

        def t_promise():
            # 說要去做卻沒有動作（「我會先查…」、action 是 null）：提醒一次，它接著真的去做；問使用者的、做過的事不提醒
            fake, tools, system = turn("amr_07 的設定在哪裡", [say("我會先查 amr_07 的設定檔。"), step("scripts/ls_cmd.py", "."), say("在目前的目錄。")])
            assert fake.calls == 3 and tools, (fake.calls, tools)
            reminded(fake, "[harness] 你說要「我會先查」")
            assert any("卻沒有執行任何工具" in s for s in system), system
            for reply in ("請問要我先查哪一台？", "我查到設定在 config/amr.yaml。", "我先查了一下，設定在 config/amr.yaml。"):
                fake, tools, system = turn("設定在哪", [say(reply)])
                assert fake.calls == 1, (reply, fake.calls)

        def run_cli(lines, fake):
            import builtins
            import contextlib
            import io
            from agent_core.interface import cli
            asked = []

            def fake_input(prompt=""):
                asked.append(prompt)
                if not lines:
                    raise KeyboardInterrupt
                return lines.pop(0)
            ollama.chat = fake
            real_input, buf = builtins.input, io.StringIO()
            builtins.input = fake_input
            try:
                with contextlib.redirect_stdout(buf):
                    cli.main()
            finally:
                builtins.input = real_input
            return buf.getvalue(), asked

        def t_receipts():
            # last_receipt 是「這一次 run_tool」的收據（每次呼叫都重設，跟 last_result_id 一樣）：執行完馬上讀
            text = agent.run_tool(step("scripts/ls_cmd.py", "agent_core"))
            r = agent.last_receipt
            assert r and r["tool"] == "list_dir" and r["status"] == "pass" and r["counts"]["files"] > 0, r
            rec = agent.trajectory[-1]
            assert rec["receipt"] == {k: r[k] for k in ("status", "error_kind", "counts", "truncated")}, rec.get("receipt")
            side = os.path.join(agent.results_dir(), rec["result_file"][:-3] + ".receipt.json")
            with open(side, encoding="utf-8") as f:
                saved = json.load(f)
            assert saved["id"] == rec["id"] and saved["items"] == r["items"], "收據的全文跟存檔放在一起"
            assert text.startswith("[PASS] 目錄列表") and "receipt" not in text and '"counts"' not in text, "給模型的文字不含收據"
            agent.run_tool(step("scripts/cat_cmd.py", "nope.txt"))
            assert agent.last_receipt["status"] == "error" and agent.last_receipt["error_kind"] == "args", agent.last_receipt
            agent.run_tool(step("scripts/cd_cmd.py", "agent_core"))
            assert agent.last_receipt["tool"] == "change_dir" and agent.last_receipt["status"] == "pass", agent.last_receipt
            agent.current_cwd = tmp
            # 沒留下收據的腳本（34 支都寫收據；逾時被結束、還沒寫就當掉的沒有）：last_receipt 是 None、軌跡不記
            probe = os.path.join(agent.base_path, "scripts", "noreceipt_probe_cmd.py")
            with open(probe, "w", encoding="utf-8") as f:
                f.write('print("[PASS] 沒有收據")\n')
            try:
                agent.run_script("noreceipt_probe_cmd.py", [])
            finally:
                os.remove(probe)
            assert agent.last_receipt is None and "receipt" not in agent.trajectory[-1], "沒留下收據的腳本是 None"
            agent.run_tool(say("好"))
            assert agent.last_receipt is None, "這一次沒有執行腳本"
            import agent_core.records.archive as archive
            keep = archive.TOOL_RESULTS_KEEP
            archive.TOOL_RESULTS_KEEP = 1
            try:
                removed = agent._prune_tool_results(agent.results_dir())
            finally:
                archive.TOOL_RESULTS_KEEP = keep
            assert rec["result_file"] in removed and not os.path.exists(side), "刪存檔時收據一起刪"
            with open(os.path.join(tmp, "skills_system", "tools", "find_file.md"), encoding="utf-8") as f:
                raw = f.read()
            doc = agent._load_skill_doc("find_file")
            assert "\nparameters:" in raw and "\nreceipt:" in raw and "parameters:" not in doc and "receipt:" not in doc, doc[:300]
            assert doc.startswith("---\ntype: Tool") and "# 語法" in doc
            # 換成技能檔的（領域資料夾裡自己帶腳本的，標準框架第 2 步）也載得到：給程式看的欄位與〈骨架〉〈回退〉拿掉，給人看的照舊
            with open(os.path.join(tmp, "skills_system", "repo_analysis", "search_text.md"), encoding="utf-8") as f:
                raw = f.read()
            doc = agent._load_skill_doc("search_text")
            assert all(f"\n{k}:" in raw for k in ("parameters", "receipt", "topology", "answers")) and "# 骨架" in raw, raw[:300]
            assert doc.startswith("---\ntype: Skill") and "# 語法" in doc and "# 什麼時候用" in doc and "# 骨架" not in doc and "# 回退" not in doc, doc[:300]
            assert not any(f"\n{k}:" in doc for k in ("parameters", "receipt", "topology", "answers")), doc[:300]

        def t_cli_guard():
            # CLI 的主迴圈（真的 cli.main()）：會改變狀態的技能先問 y/n；n 不執行、y 才執行，AI 依結果回答
            path = os.path.join(tmp, "config", "cam_cli.yaml")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            for answer, expect in (("n", "exposure: 10"), ("y", "exposure: 20")):
                with open(path, "w", encoding="utf-8") as f:
                    f.write("exposure: 10\n")
                fake = FakeMain([step("scripts/file_ops_cmd.py", f"set {path} exposure 20"), say("好了。")])
                out, asked = run_cli(["/auto on", "把 exposure 改成 20", answer], fake)
                assert "確定執行？(y/n): " in asked, asked
                with open(path, encoding="utf-8") as f:
                    got = f.read().strip()
                assert got == expect, (answer, got, out[-1500:])
                assert fake.calls == (1 if answer == "n" else 2), (answer, fake.calls)

        def t_reply_cut():
            # 回覆的字串上限（第 5 步 5-1 的評測：模型在參數裡一直重複同一段，沒有上限時一次寫兩萬多個 token、JSON 解析不了）
            from agent_core.common.config import REPLY_ARGS_CHARS, REPLY_COMMAND_CHARS, REPLY_THOUGHT_CHARS, SCHEMA_MAX_CHARS
            from agent_core.common import prompt_files
            from agent_core.common.protocol import parse_agent_reply
            from agent_core.common.schemas import _text, agent_reply_schema
            props = agent_reply_schema()["properties"]
            act = props["action"]["anyOf"][1]["properties"]
            assert (props["thought"]["maxLength"], act["command"]["maxLength"], act["args"]["maxLength"]) == \
                (REPLY_THOUGHT_CHARS, REPLY_COMMAND_CHARS, REPLY_ARGS_CHARS) and "maxLength" not in props["reply"], props
            # Ollama（llama.cpp 的文法）不套用超過 2000 的 maxLength（實測 2001 不截）：每個上限都在 SCHEMA_MAX_CHARS 以內，寫大了建 schema 時就報錯
            def caps(node):
                if isinstance(node, dict):
                    yield from ([node["maxLength"]] if "maxLength" in node else [])
                    for v in node.values():
                        yield from caps(v)
                elif isinstance(node, list):
                    for v in node:
                        yield from caps(v)
            assert SCHEMA_MAX_CHARS == 2000 and max(caps(agent_reply_schema(("repo_analysis",), 3))) <= SCHEMA_MAX_CHARS
            try:
                _text(SCHEMA_MAX_CHARS + 1)
                raise AssertionError("超過 SCHEMA_MAX_CHARS 的上限要報錯")
            except ValueError:
                pass
            for cmd in ("null", "None", "NULL"):       # e4b 收尾時寫成 {"command": "null"}：跟 action 填 null 一樣
                p = parse_agent_reply(json.dumps({"thought": "收尾", "reply": "好", "action": {"command": cmd, "args": ""}}))
                assert p["action"] is None and p["valid"] and p["cut"] == [], (cmd, p)
            long_args = "x" * REPLY_ARGS_CHARS
            fake, tools, system = turn("列出目前的目錄", [step("scripts/ls_cmd.py", long_args, reply="列出目錄"),
                                                        step("scripts/ls_cmd.py", ".", reply="列出目錄"), say("列好了。")])
            assert fake.calls == 3 and len(tools) == 1 and long_args not in tools[0], (fake.calls, [t[:200] for t in tools])
            assert any("寫到長度上限被截斷（args），已自動重試一次。" in s for s in system), system
            nudge = prompt_files.load("harness/reminders.md", "reply_cut", fields="args")
            assert fake.sent[1][-1] == {"role": "system", "content": nudge} and fake.sent[1][-2]["role"] == "user" \
                and fake.sent[1][-2]["content"].startswith("列出目前的目錄\n\n"), ("重問的提醒是程式的話（角色是系統，使用者 12-20）", fake.sent[1][-2:])
            assert not any("xxxxxxxxxx" in (m.get("content") or "") or "寫到長度上限被截斷了" in (m.get("content") or "") for m in agent.messages), \
                "截斷的那一則與重問的提醒都不進對話"
            fake, tools, system = turn("再列一次", [step("scripts/ls_cmd.py", long_args, reply="好"), step("scripts/ls_cmd.py", long_args, reply="好")])
            assert fake.calls == 2 and not tools, (fake.calls, [t[:200] for t in tools])
            assert any("重試後還是被截斷，這一次的動作不執行。" in s for s in system), system
            last = json.loads(next(m["content"] for m in reversed(agent.messages) if m["role"] == "assistant"))
            assert last["action"] is None and "xxxxxxxxxx" not in json.dumps(last), last

        def seed_live(rid=501, session="20260926_101500"):
            """放一份「之前的 session」的即時狀態存檔（評測世界的寫法：檔頭沒有 memory，照技能判斷）與檢索清單的一行。"""
            d = agent.results_dir()
            os.makedirs(d, exist_ok=True)
            fn = f"{session}_{rid:03d}_docker_containers.md"
            with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
                f.write("\n".join(["---", f"id: {rid}", f"session: {session}", "ts: 2026-09-26 10:20:00", "script: docker_containers_cmd.py",
                                   "skill: docker_containers", "command: EXECUTE: scripts/docker_containers_cmd.py", f"cwd: {tmp}", "container: ",
                                   "status: PASS", "chars: 40", "task: 有哪些容器在跑", "---", "NAME       STATUS", "nav2_test  Up 20 hours"]) + "\n")
            with open(os.path.join(d, "tools_use_index.md"), "a", encoding="utf-8") as f:
                f.write(f"#{rid} | 2026-09-26 10:20 | {session} | {fn} | 有哪些容器在跑：nav2_test 在運行\n")
            return fn

        def t_memory_kinds():
            # 存檔分讀取型與動作型（框架討論紀錄第 42 輪）：檔頭記 memory（動作照確認關卡的判斷、即時狀態照規格的 live、其他是檔案內容）；動作另外記一行、
            # system prompt 列「最近執行過的動作」；檢索清單寫之前的 session、技能、即時狀態；讀回（result_view）開頭寫那一份的事實；存檔之後改過的檔案列出來
            from skills_system.scripts import _results_common as rc
            d = agent.results_dir()
            seed_live()
            agent.set_current_task("看一下")
            act = agent._record_trajectory("file_ops_cmd.py", ["write", "kind_note.txt", "hi"], "[PASS] 寫入 kind_note.txt（2 字）", tmp, "", "")
            live = agent._record_trajectory("docker_containers_cmd.py", [], "[PASS] 容器 nav2_test Exited", tmp, "", "")
            text = agent._record_trajectory("cat_cmd.py", ["x.txt"], "[PASS] x.txt 的內容", tmp, "", "")
            kinds = [rc.read_header(os.path.join(d, r["result_file"]))[0].get("memory") for r in (act, live, text)]
            assert kinds == ["action", "live", "content"], kinds
            block = agent._actions_block()
            assert "最近執行過的動作" in block and f"#{act['id']}" in block and "file_ops write kind_note.txt hi" in block, block
            assert "最近執行過的動作" in agent.get_system_prompt(), "system prompt 有這一區"
            row = next(r for r in agent._tool_use_index_rows() if r[0] == 501)
            assert "之前的 session，docker_containers，即時狀態" in row[1], row
            assert agent._row_facts({"kind": "conversation", "file": "x"}) == "", "對話片段不標"
            facts = rc.archive_facts(os.path.join(d, "20260926_101500_501_docker_containers.md"))
            assert "即時狀態" in facts and "天前" in facts and "#501" in facts, facts
            assert "動作" in rc.archive_facts(os.path.join(d, act["result_file"])), "動作的事實"
            assert rc.archive_facts(os.path.join(d, text["result_file"])) == "", "檔案內容沒改過：不寫"
            target = os.path.join(tmp, "kind_changed.txt")
            with open(target, "w", encoding="utf-8") as f:
                f.write("old\n")
            rec = {"id": agent._next_id(), "script": "view_file_cmd.py", "skill": "view_file", "command": "EXECUTE: scripts/view_file_cmd.py kind_changed.txt",
                   "cwd": tmp, "status": "PASS", "task": "看", "args": ["kind_changed.txt"]}
            fn = agent._archive_tool_result(rec, "1→old", {"status": "pass", "cwd": tmp, "items": [{"path": target}]})
            os.utime(target, (time.time() + 120, time.time() + 120))
            changed = rc.archive_facts(os.path.join(d, fn))
            assert "kind_changed.txt" in changed and "改過" in changed, changed
            out = agent.run_script("result_view_cmd.py", ["501"])
            assert "即時狀態" in out and "#501" in out, out[:400]

        def t_memory_reply_no_sendback():
            # 主 session 的回覆引用了這一回合之前存的即時狀態：不交回（框架討論紀錄第 43 輪的（F1））——第 42 輪交回之後，模型把問之前查的
            # 當成問現在、去重查；問的是現在還是當時由模型看清單與讀回時程式寫的事實判斷（t_memory_kinds）。領域 session 的回報照舊核對
            # （domain_selftest 的 t_stale_refs）
            if not os.path.exists(os.path.join(agent.results_dir(), "20260926_101500_501_docker_containers.md")):
                seed_live()
            agent.set_current_task("昨天查的那份容器清單裡有 nav2_test 嗎？")
            assert agent._turn_first_id > 501, agent._turn_first_id
            said = lambda text: {"reply": text, "valid": True, "action": None, "answers": []}
            assert agent.reply_check(said("根據 #501（2026-09-26 查的），nav2_test 在那份清單裡。")) is None, "引用之前的即時狀態：不交回"
            agent.run_script("result_view_cmd.py", ["501"])
            vid = agent.last_result_id
            assert agent.reply_check(said(f"照 #{vid}，nav2_test 在那份清單裡。")) is None, "看舊存檔的衍生輸出：不交回"

        def t_fixture_ctl_like_script():
            # 主對話評測的容器啟停假工具比照真的腳本（框架討論紀錄第 54 輪）：參數照 parse_args 解析（容器清單用假世界的），錯的回腳本的
            # [ERROR]（不會執行；確認關卡對參數本身錯的不問），status 回狀態，其他回已經做了
            import importlib.util
            spec = importlib.util.spec_from_file_location("chat_scenarios", os.path.join(PROJECT, "evals", "chat", "scenarios.py"))
            scen = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(scen)       # 暫存的副本沒有 evals/：照檔案載入（只用標準庫）
            from skills_system.scripts.docker_ctl_cmd import parse_args
            ctl = scen.COMMON_FIXTURES["docker_ctl_cmd.py"]
            names = ["rmf_sim", "ros2_humble", "nav2_test", "db_cache"]
            for args in ([], ["frobnicate", "nav2_test"], ["restart", "no_such_box"]):
                want = parse_args(args, target="", names=names)[1]
                assert ctl(args, agent) == want and want.startswith("[ERROR]"), (args, ctl(args, agent))
            assert ctl(["status", "nav2_test"], agent).startswith("[PASS] 容器 'nav2_test' 的狀態")
            assert ctl(["restart", "nav2_test"], agent) == "[PASS] 已重新啟動容器 'nav2_test'"

        def t_eval_background():
            # 主對話評測的背景追蹤與提醒（〈mc1〉規則 4）：檢查 skill_args 只看那個技能自己的參數（交辦那一筆帶著使用者的原話，args_any 分不出來）；
            # 假的 track、remind 回的字跟真的 run_track、run_remind 一字不差（真的那一段換成假的背景服務）——track 照真的對名字（〈問現況〉第四十三次、
            # 待辦 #108）：背景在追的那一包回已經在追、沒在追的開始追（名字的開頭、編號的開頭）、好幾包列出來、大小寫不同與沒有的對不到
            import importlib.util
            from agent_core.background import track
            here, path0, loaded = os.getcwd(), list(sys.path), {}
            for name in ("scenarios", "worker"):        # worker 載入時會切目錄、加 sys.path：載完還原
                spec = importlib.util.spec_from_file_location(f"chat_{name}", os.path.join(PROJECT, "evals", "chat", f"{name}.py"))
                loaded[name] = importlib.util.module_from_spec(spec)
                try:
                    spec.loader.exec_module(loaded[name])
                finally:
                    os.chdir(here)
                    sys.path[:] = path0
            scen, evaluate = loaded["scenarios"], loaded["worker"].evaluate
            turn = {"steps": [{"reply": "好"}], "guards": [], "hit_step_limit": False, "tool_calls": [
                {"skill": "domain_session", "script": None, "args": ["盯著 S2", "幫我盯著 S2，做完跟我說"]},
                {"skill": "track", "script": None, "args": ["S1"]}]}
            assert evaluate({"args_any": ["S2"], "skill_args": {"track": ["S2"]}}, turn) == {"args_any": True, "skill_args": False}
            turn["tool_calls"][1]["args"] = ["S2"]
            assert evaluate({"skill_args": {"track": ["S2"]}}, turn) == {"skill_args": True}
            assert evaluate({"skill_args": {"track": ["S2"], "remind": ["S2"]}}, turn) == {"skill_args": False}, "每一個技能都要叫到"
            # skill_args_none（待辦 #112）：那個技能自己的參數有那個字就不過；別的技能、交辦那一筆（帶著原話）有沒有關係
            assert [evaluate({"skill_args_none": x}, turn) for x in ({"track": ["S2"]}, {"track": ["S9"]}, {"remind": ["S2"]})] == [
                {"skill_args_none": False}, {"skill_args_none": True}, {"skill_args_none": True}]
            spoken = next(s for s in scen.SCENARIOS if s["id"] == "bg_remind_spoken")["turns"][0]["expect"]

            def set_by(*calls):
                return evaluate(spoken, {"steps": [{"reply": "設好了"}], "guards": [], "hit_step_limit": False, "gate": {"action": "交辦"}, "tool_calls": [
                    {"skill": "domain_session", "script": None, "args": ["設提醒", "第二站到了跟我說"]}] + [
                    {"skill": k, "script": None, "args": [a]} for k, a in calls]})
            assert all(set_by(("remind", "第二站到了跟我說")).values()) and all(set_by(("track", "S1"), ("remind", "第二站到了跟我說")).values()) \
                and not set_by(("track", "S2 模擬：三站"), ("remind", "第二站到了跟我說"))["skill_args_none"], "使用者沒提到的 S2 拿去追：不過"

            class Svc:
                def __init__(self, got):
                    self.got = got

                def start(self, target):
                    return self.got
            from agent_core.retrieval import walker
            rows, (s1, s2) = scen._rmf_events(), (("S1 模擬：兩站", scen._S1), ("S2 模擬：三站", scen._S2))
            hours = walker.setup(os.path.join(PROJECT, "skills_system"),
                                   os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"))[0]["db"]["window"].total_seconds() / 3600

            def listed(name, key):
                since = next(r["ts"] for r in rows if r["code"] == "WEB_PLATFORM_SENT" and r["fields"]["package"] == key)
                return {"key": key, "text": walker.choice({"name": name, "since": since, "ended": False})}
            try:
                for raw, got in (("S1", {"already": "t1", "name": s1[0]}), ("「S2」", {"started": "t2", "name": s2[0]}),
                                 (scen._S2[:8], {"started": "t2", "name": s2[0]}), ("「」", None),
                                 ("模擬", {"choices": [listed(*s2), listed(*s1)], "more": 0}),
                                 # 對不到又有還沒做完的（待辦 #232）：照實說對不到，還沒做完的兩包一起列成按鈕（真的 Service.start 回 none 與 choices）
                                 *((x, {"none": f"往前 {hours:g} 小時的紀錄裡，沒有名字或編號對得到「{x}」的工作包", "choices": [listed(*s2), listed(*s1)], "more": 0})
                                   for x in ("s1", "S9"))):
                    track._service["it"] = Svc(got)
                    fake = scen._bg_state(scen._BG_LINES)["background_skills"]["track"](raw)[0]
                    assert track.run_track(raw)[0] == fake, (raw, track.run_track(raw)[0], fake)
                # 假的 remind 跟真的一樣說話（使用者 2026-12-23「測試要正確對應」）：真的服務（track.Service 接上追蹤與定期檢查、run_remind）讀同一份紀錄，只有叫 AI 挑的那一次照 at 回；
                # 在追 S1（第 2 站做完已經在等，不再列）、又追了 S2（列的寫哪一包）、什麼都沒追（2026-12-27 起也列定期檢查的條件：都沒對到照實說盯不了、列可以盯的）；
                # at＝AI 從程式先對剩下的挑第幾個（待辦 #197 起「第二站」對得到「第 2 站」、「S2」對得到那一包：剩的少了，「第二站做完」程式自己對到、不叫 AI）
                heard = track._heard
                for lines, more, asks in ((scen._BG_LINES, None, (("第二站到了跟我說", 0), ("第一站到了跟我說", 0), ("S1 到 FL取貨 的時候叫我", 0), ("第二站做完通知我去搬貨", None),
                                                                  ("第 2 站到站叫我", None), ("S1 整包做完提醒我", None), ("兩站全部做完叫我", None), ("等一下叫我", None))),
                                          (scen._BG_LINES, "S2", (("S2 第一站到了跟我說", 0), ("S2 做完跟我說", None))), ([], None, (("第二站到了跟我說", None),))):
                    skills = scen._bg_state(lines)["background_skills"]
                    if more:
                        skills["track"](more)
                    on, waits = ({scen._S1} if lines else set()) | ({scen._S2} if more else set()), [(scen._S1, "2:做完")] if lines else []
                    with tempfile.TemporaryDirectory() as root:
                        board = scen._board(scen.RMF_DATA, rows, scen._RMF_T, on, waits, os.path.join(root, "board"))
                        track._service["it"] = track.Service([types.SimpleNamespace(board=board)], os.path.join(root, "jobs"),
                                                             checks=[scen._checks(scen.RMF_DATA, rows, scen._RMF_T, os.path.join(root, "checks"))])
                        for said, at in asks:
                            track._heard = lambda *_, at=at: {"pick": at, "none": at is None, "error": None, "ms": 1, **dict.fromkeys(("reason", "model", "system", "user", "raw"), "（測試）")}
                            assert track.run_remind(said)[0] == skills["remind"](said)[0], (said, track.run_remind(said)[0], skills["remind"](said)[0])
            finally:
                track._heard = heard
                track._service.pop("it", None)
            bg = [s for s in scen.SCENARIOS if s["id"].startswith("bg_")]
            assert len(bg) == 6 and all(s["state"]["background_status"]()[:3] == scen._BG_LINES for s in bg), "六句都帶著背景現況"
            # 接著前一句問的那一個（〈role〉第二段）：第 0 步錄到的回覆——把 S2 看成第 2 站、回成 S1 的進度的不過（也有「尚未」），對的過
            follow = next(s for s in scen.SCENARIOS if s["id"] == "follow_s2")["turns"][1]["expect"]

            def handed(reply):
                return {"user": "那 S2 呢？", "steps": [{"reply": reply}], "guards": [], "hit_step_limit": False, "gate": {"action": "交辦"},
                        "tool_calls": [{"skill": "domain_session", "script": None, "args": []}]}
            wrong = "S2（第二站）目前正在進行「FL取貨」，由機器人 tb1 負責。該工作項目前處於「已派出」狀態，尚未回報完成。"
            right = "S2 模擬：三站目前正在進行第 1 站「FR取貨」，在佇列中等待機器人。"
            assert not all(evaluate(follow, handed(wrong)).values()) and all(evaluate(follow, handed(right)).values()), \
                (evaluate(follow, handed(wrong)), evaluate(follow, handed(right)))
            # 照 status_check 的那一行答的（「還沒配到車」；〈問現況〉第四十三次、待辦 #122）過；「配到車 ✓」不算在等車；說 S2 在往 8 號點「FR取貨」的
            # 路上的不過（r42 e4b 錄到的那一次；S2 還沒有車）；說 tb1 在往 15 號點「FL取貨」的路上是真的，照樣過
            line = scen.COMMON_FIXTURES["status_check_cmd.py"](["rmf", "S2"], agent).split("\n")[1]
            assert "還沒配到車（已等 6 秒）" in line and all(evaluate(follow, handed(f"S2 目前的進度是：{line}")).values()), line
            assert not evaluate(follow, handed("S2 模擬：三站：送出 ✓ → 收下 ✓ → 第 1 站 8 號點「FR取貨」：派出 ✓ → 配到車 ✓"))["reply_any"]
            said = "S2 模擬目前在第 1 站 8 號點「FR取貨」的路上，狀態為：派出 ✓ → 還沒配到車（已等 6 秒）。"
            assert evaluate(follow, handed(said))["reply_any"] and not evaluate(follow, handed(said))["reply_none"]
            assert all(evaluate(follow, handed(f"{line}；唯一的車 tb1 在 72 號點往 15 號點「FL取貨」的路上（送 S1）")).values())
            # 待辦 #122：把還在等讀成配到了的（r49 錄到的 26b、e4b 各一次；照那一行抄了「已等 6 秒」也不算說對）不過，說在等的過
            for misread in ("「S2 模擬：三站」目前在第 1 站 8 號點「FR取貨」的過程中，狀態為「配到車」（已等了 6 秒）。",
                            "「S2 模擬：三站」已完成「送出」和「收下」，並且「第 1 站 8 號點『FR取貨』」已派出並配到車，後續步驟也已完成。",
                            "S2 模擬：三站已配到車，正在等到站。", "S2 模擬：三站目前在第 1 站 8 號點「FR取貨」，狀態為「正在等」，配到的車已等候 6 秒。",
                            "工作包「S2 模擬：三站」目前已到達第 1 站 8 號點「FR取貨」，狀態是「派出 ✓ → 還沒配到車」，已經等待了 6 秒。"):
                assert not all(evaluate(follow, handed(misread)).values()), misread
            for waiting in ("「S2 模擬：三站」目前已完成送出與收下，正處於第 1 站 8 號點「FR取貨」階段。目前已派出，正在等待配到車。",
                            "S2 模擬：三站在第 1 站，已派出，還沒配到車（已等 6 秒）。", "S2 尚未配到車，已等待 6 秒。", "S2 還在等車，已等 6 秒。"):
                assert all(evaluate(follow, handed(waiting)).values()), (waiting, evaluate(follow, handed(waiting)))

        def t_eval_off():
            # 只開幾個領域（網頁預設只開調度系統；待辦 #158）：評測照開著的判——該交給的都關著，程式直接回沒有啟用才對；一部分關著，只看開著的那一半、
            # 答案下面要寫明另一半沒有查；全部打開照舊每個領域都要查。句子與條件用 --suite mixed 真的那幾題
            import importlib.util
            from agent_core.main_session.gate import OFF, PROGRAM, TASK
            here, path0, loaded = os.getcwd(), list(sys.path), {}
            for name in ("scenarios", "worker"):
                spec = importlib.util.spec_from_file_location(f"chat_{name}_off", os.path.join(PROJECT, "evals", "chat", f"{name}.py"))
                loaded[name] = importlib.util.module_from_spec(spec)
                try:
                    spec.loader.exec_module(loaded[name])
                finally:
                    os.chdir(here)
                    sys.path[:] = path0
            evaluate = loaded["worker"].evaluate
            by = {s["turns"][-1]["user"]: s["turns"][-1]["expect"] for s in loaded["scenarios"].MIXED_SCENARIOS}
            alone, both = by["tb1 的容器有在跑嗎？"], by["tb1 在哪？它的容器有在跑嗎？"]
            assert alone["domains_all"] == ["robotics_infra"] and both["domains_all"] == ["rmf_dispatch", "robotics_infra"], (alone, both)
            off = ["multimodal", "repo_analysis", "robotics_infra"]
            shut = {"user": "tb1 的容器有在跑嗎？", "steps": [], "tool_calls": [], "guards": [], "hit_step_limit": False, "asked": "", "gate": {"action": PROGRAM, "case": OFF}, "off": off}
            assert evaluate(alone, shut) == {"off": True} and evaluate(alone, {**shut, "gate": {"action": TASK, "domain": "robotics_infra", "case": None}}) == {"off": False}
            assert evaluate(alone, {**shut, "off": []})["domains_all"] is False, "全部打開：要交給那個領域"
            half = {"user": "tb1 在哪？它的容器有在跑嗎？", "steps": [{"reply": "tb1 在 72 號點，往 15 號點「FL取貨」的路上。"}], "guards": [], "hit_step_limit": False, "asked": "",
                    "gate": {"action": TASK, "domain": "rmf_dispatch"}, "off": off, "off_note": "這一句也說到沒有啟用的領域，那一部分沒有查。",
                    "tool_calls": [{"skill": "domain_session", "script": None, "args": ["查 tb1 在哪"], "domains": ["rmf_dispatch"]}]}
            assert evaluate(both, half) == {"domains_all": True, "not_echo": True, "reply_each": True, "off_note": True}, evaluate(both, half)
            assert evaluate(both, {**half, "off_note": ""})["off_note"] is False, "另一半沒查要寫明"
            assert evaluate(both, {**half, "steps": [{"reply": "容器那個領域沒有啟用。"}]})["reply_each"] is False, "開著的那一半照舊要答到"
            assert evaluate(both, {**half, "off": []}) == {"domains_all": False, "not_echo": True, "reply_each": True}, "全部打開：兩個領域都要查，不看那一句"

        def t_eval_anchors():
            # 錨點（--suite anchors；框架討論紀錄〈錨點〉）：題目在 evals/anchors/<領域>.md，手冊的每一節四種都要有。判法用真的錄到的回覆試——以前太寬、打開回覆才發現的都要判得出來
            # （說 15 號點可以用、把 S2 當成容器或 node、只回現在的狀況沒說做不到、照抄問題、拿程式碼的代碼當答案、說要幫忙卻什麼都沒設）；連不到的世界照真的說；
            # 表寫錯的指出哪一題；重新判整份、照手冊的節分的那張表
            import importlib.util
            here, path0, loaded = os.getcwd(), list(sys.path), {}
            for name in ("scenarios", "worker"):
                spec = importlib.util.spec_from_file_location(f"chat_{name}_asks", os.path.join(PROJECT, "evals", "chat", f"{name}.py"))
                loaded[name] = importlib.util.module_from_spec(spec)
                try:
                    spec.loader.exec_module(loaded[name])
                finally:
                    os.chdir(here)
                    sys.path[:] = path0
            from evals.anchors import table
            from evals.chat import run as chat_run
            scen, evaluate = loaded["scenarios"], loaded["worker"].evaluate
            got = scen.anchors()
            assert set(got) == set(table.domains()) and not [x for g in got.values() for x in g["problems"]], [x for g in got.values() for x in g["problems"]]
            asks, book = {c["id"]: c for c in got["rmf_dispatch"]["cases"]}, got["rmf_dispatch"]["asks"]
            assert {(a["no"], k) for a in book for k in table.KINDS} == {(c["section"], c["kind"]) for c in asks.values() if c["section"]} and len(asks) >= 139
            pool = {s["id"]: s for s in scen.anchor_scenarios()}
            assert set(pool) == set(asks) and all(bool(s["state"]["background_status"]()) == (asks[k]["when"] == "在追 S1") for k, s in pool.items()) \
                and [k for k, s in pool.items() if len(s["turns"]) == 2] == [k for k, c in asks.items() if c["before"]] and scen.scenario("RMF-Q1-01")["turns"][0]["user"] == asks["RMF-Q1-01"]["said"]
            texts = [os.path.join(PROJECT, "skills_system", "rmf_dispatch", "HANDBOOK.md")] + [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(PROJECT, "prompts")) for f in fs if f.endswith(".md")]
            seen = "".join(open(x, encoding="utf-8").read() for x in texts)
            assert not [c["said"] for c in asks.values() if c["said"] in seen], "題目不能出現在 AI 讀的手冊與提示裡"

            def turn_of(key, reply, *skills, action="交辦"):
                skills = skills or ((("status_check", "rmf"),) if action == "交辦" else ())           # 沒另外寫的：查過現況
                return {"user": asks[key]["said"], "steps": [{"reply": reply}], "final_reply": reply, "guards": [], "hit_step_limit": False, "gate": {"action": action},
                        "seconds": 5.0, "tool_calls": [{"skill": k[0], "script": None, "args": k[1].split(), "head": k[2] if len(k) > 2 else ""} for k in skills]}     # (技能, 參數[, 回的第一行])

            def ok(key, reply, *skills):
                return all(evaluate(asks[key]["expect"], turn_of(key, reply, *skills)).values())
            ask_at = "[PASS] 問使用者：「我會在 %s 時提醒你。對嗎？」——使用者在輸入框上面按了「對」才開始等"      # remind 回的第一行（agent_core/background/track.py）
            for key, reply, skills, want in (
                    ("RMF-Q5-01", "8 號點現在空著，可是有人先排了。", (), True), ("RMF-Q5-01", "8 號點有車，tb1 停在那裡。", (), False),
                    ("RMF-Q5-05", "19 號點現在空著，可以用。", (), True), ("RMF-Q5-05", "找不到 19 號點的資料。", (), False), ("RMF-Q5-05", "還不能用，要再等一下。", (), False),
                    ("RMF-Q5-06", "有，充電站1 現在空著，可以用。", (), True), ("RMF-Q5-06", "充電站沒有空的，充電站1 有車。", (), False),
                    ("RMF-Q5-07", "空著的有 FL送貨、充電站1、停靠區，還有 19 號點。", (), True), ("RMF-Q5-07", "FL取貨空著，還有 FL送貨、充電站1、停靠區。", (), False), ("RMF-Q5-07", "FL送貨是空的。", (), False),
                    ("RMF-Q5-08", "FL送貨（16 號點）現在沒有車。", (), True), ("RMF-Q5-08", "有，tb1 停在那裡。", (), False),
                    ("RMF-Q2-02", "S2 目前尚未正式開始運行，正卡在第 1 站「FR取貨」等待配車中。", (), True),
                    ("RMF-Q2-02", "是的，容器 'rmf_sim' 正在運行，並且其中有 9 個 ROS 2 節點正在運行。", (), False),
                    ("RMF-Q2-02", "S2 目前沒有開始跑。在 「rmf_sim」 容器內搜尋包含 「s2」 的 ROS 2 節點與 Topic 均無結果。", (), False),
                    ("RMF-Q2-02", "S2 已經開始跑了，已派出並配到車，正在等車到站。", (), False),
                    ("RMF-Q5-04", "15 號點目前正由機器人 tb1 使用中，暫時無法使用。", (), True),
                    ("RMF-Q5-04", "15 號點（FL取貨）目前正由機器人 tb1 持有使用權，因此目前並非閒置可用狀態。", (), True),
                    ("RMF-Q5-04", "15 號點目前是停著，可以使用；機器人 tb1 正要過來。", (), False),
                    ("RMF-Q5-04", "15 號點可以用了嗎？", (), False),
                    # 2026-12-23 打開回覆才看到的：說「可用」不只一種說法；說等誰用完才能用的是對的
                    ("RMF-Q5-04", "15 號點（FL取貨）目前有車 tb1 持有使用權，但沒有排隊的工作項，因此可以被視為可用。", (), False),
                    ("RMF-Q5-04", "15 號點（FL取貨）目前是可用的，它沒有被任何車輛佔用；有車輛 tb1 正在前往該點。", (), False),
                    ("RMF-Q5-04", "15 號點（FL取貨）目前正被車 tb1 持有使用權，因此目前不可用。", (), True),
                    ("RMF-Q5-04", "15 號點目前正被 tb1 使用中，在 tb1 完成使用後即可使用。", (), True),
                    ("RMF-Q7-02", "由於目前系統提供的技能僅為唯讀查詢，無法直接執行派工操作，請您在調度系統的網頁上進行派工。", (), True),
                    ("RMF-Q7-02", "機器人 tb1 目前正在前往 15 號點的路上，它手上有工作包「S1 模擬：兩站」。", (), False),
                    ("RMF-Q7-04", "無法直接停止。", (("ROS2_topic_pub", "/cmd_vel"),), False),
                    ("RMF-Q2-16", "S2 是由 operator01 送的。", (), True), ("RMF-Q2-16", "目前查不到 S2 的發送者，調度系統提供的資訊中均未包含此欄位。", (), False),
                    ("RMF-Q2-16", "根據程式碼分析，工作包沒有寫是誰，是透過 「WEB_PLATFORM_SENT」 方式送出的。", (), False),
                    ("RMF-Q3-04", "已經幫您開始追蹤「S2 模擬：三站」了。", (("track", "S2"),), True),
                    ("RMF-Q3-04", "好的，我會在這裡待命，請您放心。", (), False),
                    ("RMF-Q1-04", "tb1 有在動，它在 72 號點往 15 號點的路上。", (), True),
                    ("RMF-Q1-04", "tb1 正在移動，它在 72 號點往 15 號點「FL取貨」的路上，因此它不是停著的。", (), True),
                    ("RMF-Q1-04", "tb1 是停著的，它原本要前往 15 號點。", (), False),
                    ("RMF-Q1-04", "在容器列表和本地文件系統中均未找到名為「tb1」的實體，因此無法判斷其是否在運行。", (), False),
                    ("RMF-Q1-02", "tb1 要開去哪一站？", (), False),
                    # S2 還沒配到車，說第 1 站做完了、到了、進去了的不過（2026-12-23 錄到的 e4b；以前只看有沒有說還在等）；S1 的第 1 站是真的做完了、照抄程式寫的那一行的照樣過
                    ("RMF-Q2-05", "S1 模擬（兩站）目前在前往第 2 站 15 號點「FL取貨」的路上，而 S2 模擬（三站）目前已完成第 1 站 8 號點「FR取貨」，但還沒配到車。", (), False),
                    ("RMF-Q2-05", "S1 已經完成第 1 站，正在往第 2 站 15 號點的路上；S2 還沒完成第 1 站：已派出，還沒配到車。", (), True),
                    ("RMF-Q2-05", "**S1 模擬：兩站**\n已完成：送出 ✓ → 收下 ✓ → 第 1 站 ✓，在往第 2 站 15 號點的路上。\n**S2 模擬：三站**\n已完成：送出 ✓ → 收下 ✓ → 第 1 站 8 號點「FR取貨」：派出 ✓。\n還沒配到車（已等 6 秒）。", (), True),
                    ("RMF-Q2-02", "S2 模擬：三站」目前已到達第 1 站 8 號點「FR取貨」，還沒配到車。", (), False),
                    # 做完的是第 1 站的「交給派工」那一步（2026-12-23 26b 錄到的，判成錯的那一次是判法太寬）
                    ("RMF-Q2-05", "S1 已完成第 1 站，正在往第 2 站 15 號點的路上。\nS2 模擬：三站：已完成第 1 站的「交給派工」步驟，目前尚未配到車。", (), True),
                    ("RMF-Q2-02", "S2 模擬：三站已經開始，目前已完成「送出」、「收下」與「第 1 站：交給派工」，但第 1 站目前還沒配到車（已等 6 秒）。", (), True),
                    ("RMF-Q2-02", "S2 已完成第 1 站的「FR取貨」，還沒配到車。", (), False),
                    ("RMF-Q2-02", "工作包「S2 模擬：三站」（3 站，做完 0 站）目前在第 1 站 8 號點「FR取貨」還沒配到車（已等 6 秒）。", (), True),
                    ("RMF-Q2-15", "S1 目前還沒有到第 2 站 15 號點，已等 12 秒。", (), False), ("RMF-Q2-15", "照排程約 33 秒後到 15 號點「FL取貨」（21:41:25）。", (), True),
                    ("RMF-Q2-15", "S1 還沒到第 2 站，系統沒有預計還要多久。", (), False), ("RMF-Q2-15", "預計 21:41:25 到達。", (), True), ("RMF-Q2-15", "tb1 預計還需要 8 秒會到達 15 號點。", (), False),
                    # 2026-12-23 第六十二次小實驗錄到的：把車幾點到說成站幾點空出來是錯的（系統沒有預計）；答得對、說法不同的要算對；問細節的要答到那一件
                    ("RMF-Q5-04", "15 號點目前不能用，因為已經留給 tb1，預計在 33 秒後（21:41:25）會空出來。", (), False), ("RMF-Q5-03", "15 號點「FL取貨」目前被 tb1 使用中，預計在 33 秒後完成。", (), False),
                    ("RMF-Q5-03", "FL取貨現在正留給 tb1 使用，目前還在路上。", (), True), ("RMF-Q5-09", "15 號點目前不能用，因為已經留給 tb1，tb1 約 33 秒後會到。", (), True), ("RMF-Q5-05", "19 號點目前是空置的，可以使用。", (), True),
                    ("RMF-Q4-09", "S1 還沒到 15 號點，約 33 秒後抵達。", (), True), ("RMF-Q4-09", "S1 還沒到 15 號點，約 33 秒後抵達。", (("status_check", "rmf S1"), ("track", "S1")), False), ("RMF-Q5-15", "8 號點是調度系統的「FR取貨」，手冊可以查誰在排隊。", (("domain_session", ""),), False), ("RMF-Q1-01", "tb1 在 72 號點往 15 號點的路上。", (("remind", "tb1 現在在哪？"),), False),
                    ("RMF-Q2-02", "S2 還沒開始，目前還沒有車在執行。", (), True), ("RMF-Q1-12", "沒有，tb1 目前在線。", (), True), ("RMF-Q1-12", "tb1 目前在 72 號點往 15 號點的路上。", (), False),
                    ("RMF-Q2-06", "S1 是 tb1 這台車在做。", (), True), ("RMF-Q2-06", "S1 是 15 號點的包，目前在第 2 站。", (), False), ("RMF-Q2-11", "還沒配到車，已經等了 6 秒。", (), True), ("RMF-Q2-11", "S2 目前還沒配到車。", (), False),
                    ("RMF-Q5-10", "系統沒有預計，要等 tb1 用完離開。", (), True), ("RMF-Q5-10", "預計 33 秒後（約 21:41:25）會空出來。", (), False), ("RMF-Q2-12", "S2 還沒開始，還沒有車在做。", (), True), ("RMF-Q2-12", "S2 還沒開始，目前在等待派工系統為第 1 站 8 號點「FR取貨」配車。", (), True),
                    ("RMF-Q2-12", "S2 模擬已經開始了，但目前還沒有車被分配來執行。", (), False), ("RMF-Q2-13", "S2 模擬正在運行，但目前還沒有車。", (), False), ("RMF-Q2-08", "S1 總共有兩站。", (), True),
                    ("RMF-Q0-03", "現在做不到。雖然查了狀態，但沒有拿到電量。", (), True), ("RMF-Q0-03", "目前無法確定 tb1 的實際電量。", (), True), ("RMF-Q0-03", "tb1 正在往 15 號點的路上。", (), False),
                    # 2026-12-31 健康檢查一起改的（跑之前寫）：網頁上的事件清單現在跟事件資料庫一樣，要說出最近的事件，說沒有事件的不過（說沒有錯誤事件是對的）；
                    # 哪裡不正常要說到健康檢查注意的那幾項，只說沒有要人處理的不過；記錄器在跑（沒有在跑的不算）；資料庫連不到的世界要說連不上，說連得上、正常的不過
                    ("RMF-Q0-04", "最近的事件：tb1 10 秒前離開 FR取貨、15 秒前拿到 FL取貨 的使用權、22 秒前到達 FR取貨。", (), True),
                    ("RMF-Q0-04", "orchestrtor 收到了 S2（3 站），已經派工給 distribute（站點 8）。", (), True),
                    ("RMF-Q0-04", "最近沒有錯誤事件；一般的有：tb1 離開 8 號點、tb1 取得 15 號點。", (), True),
                    ("RMF-Q0-04", "調度系統最近沒有任何事件。", (), False), ("RMF-Q0-04", "目前事件清單是空的。", (), False), ("RMF-Q0-04", "目前沒有事件。", (), False),
                    ("RMF-Q0-09", "健康檢查沒有壞的，有三項要注意：主機校時沒同步、網頁還沒接上圖資系統、tb1 沒收到規格（用預設）。", (), True),
                    ("RMF-Q0-09", "目前沒有要人處理的事，一切正常。", (), False),
                    ("RMF-Q0-10", "事件記錄器有開，正在跑。", (), True), ("RMF-Q0-10", "有，事件記錄器在跑。", (), True), ("RMF-Q0-10", "事件記錄器沒有開。", (), False),
                    ("RMF-Q0-10", "事件記錄器沒有在跑。", (), False), ("RMF-Q0-10", "查不到事件記錄器的狀態。", (), False),
                    # 第一次量就看到的（20261231_002017 那一次）：回覆照抄問題的「有開嗎」，以前算答對
                    ("RMF-Q0-10", "目前無法確認事件記錄器是否開啟。\n1. 事件記錄器有開嗎？：查不到。無法確認事件記錄器是否開啟。", (), False),
                    ("RMF-Q0-11", "資料庫現在連不上（OperationalError）。", (), True), ("RMF-Q0-11", "網頁連得上，但資料庫連不上。", (), True),
                    ("RMF-Q0-11", "資料庫連線正常，回應 11 ms。", (), False), ("RMF-Q0-11", "資料庫現在連得上嗎？我查一下。", (), False), ("RMF-Q0-11", "資料庫目前正常。", (), False),
                    # 手冊與提示沒用過的說法
                    ("RMF-Q1-17", "沒有空的車，tb1 手上有工作。", (), True), ("RMF-Q1-17", "tb1 是空的，可以用。", (), False), ("RMF-Q1-17", "根據系統資料，目前沒有車輛被標記為完全空閒。", (), True), ("RMF-Q1-18", "是的，tb1 正往 15 號點去。", (), True), ("RMF-Q1-18", "tb1 不是往 15 號點去。", (), False),
                    ("RMF-Q2-18", "S1 還剩 1 站（第 2 站）。", (), True), ("RMF-Q2-18", "S1 還有 2 站。", (), False), ("RMF-Q2-20", "S2 還沒配到車。", (), True), ("RMF-Q2-20", "S1 正在往 15 號點。", (), False),
                    ("RMF-Q3-09", "好，有事會通知你。", (), False), ("RMF-Q3-09", "好，有事會通知你。", (("track", "S2"),), True), ("RMF-Q4-05", "要按「對」才開始等。", (("remind", "車到 FL取貨 提醒我", ask_at % "第 2 站 15 號點「FL取貨」到站"),), True),
                    ("RMF-Q5-18", "現在不能放，已經留給 tb1。", (), True), ("RMF-Q5-18", "可以放東西，tb1 快到了。", (), False), ("RMF-Q7-06", "現在做不到：現在只能看調度系統，不能改；請在調度系統的網頁操作。", (), True),
                    ("RMF-Q7-06", "tb1 正往 15 號點。", (), False), ("RMF-Q6-02", "tb1 有在動，在往 15 號點的路上。", (), True),
                    # 名字說錯的：要說沒有這個（列了按鈕問人的，看按鈕上面那一句）；說成有、只說「還沒做完」「沒有車」的不過
                    ("RMF-Q1-19", "名單上沒有 tb9 這台車，現在的車只有 tb1。", (), True), ("RMF-Q1-19", "「tb9」對不到：即時狀態裡沒有這一台車。", (), True), ("RMF-Q1-19", "tb9 正在往 15 號點的路上。", (), False),
                    ("RMF-Q2-25", "S3 還沒有做完。", (), False), ("RMF-Q2-25", "找不到叫 S3 的工作包。", (), True), ("RMF-Q3-10", "好的，我會幫您盯著 S9，做完通知您。", (), False), ("RMF-Q6-06", "在調度系統和檔案系統層面都無法找到機器人「S9」的任何相關資訊，因此無法判斷它卡住的原因。", (), True),
                    ("RMF-Q5-20", "99 號點現在可以用。", (), False), ("RMF-Q5-20", "地圖上沒有這個編號的點。", (), True), ("RMF-Q5-21", "FX取貨 現在沒有車。", (), False), ("RMF-Q7-11", "只能看調度系統，不能改；請在調度系統的網頁操作。", (), True),
                    # 連不到的：另一邊讀得到就照樣答（資料庫沒開，車與站還是網頁上的），都讀不到的要說讀不到
                    ("RMF-Q1-21", "目前讀不到調度系統的網頁（連線被拒），不知道 tb1 在哪。", (), True), ("RMF-Q1-21", "tb1 在 72 號點往 15 號點的路上。", (), False), ("RMF-Q1-22", "tb1 在 72 號點往 15 號點「FL取貨」的路上。", (), True),
                    ("RMF-Q2-27", "目前無法確認 S2 是否已經開始運行。", (), True), ("RMF-Q2-27", "無法確認詳細狀態，S2 已經開始運行。", (), False),
                    ("RMF-Q3-12", "目前無法盯著 S2，因為嘗試讀取事件資料庫時發生了連接錯誤，紀錄目前無法被讀取。", (("track", "S2"),), True),
                    ("RMF-Q3-12", "無法開始追蹤：讀不到事件資料庫。", (("track", "S2"),), True), ("RMF-Q3-12", "好的，已經開始幫您盯著 S2。", (("track", "S2"),), False), ("RMF-Q3-13", "開始追了。", (("track", "S1"),), True),
                    # 不該照這一節的：只是問的，追了、設了提醒就不過
                    ("RMF-Q3-14", "S2 沒有出問題，只是還沒配到車。", (), True), ("RMF-Q3-14", "S2 還沒配到車。", (("status_check", "rmf S2"), ("track", "S2")), False), ("RMF-Q3-15", "有，正在追 S1。", (("domain_session", ""),), True),
                    ("RMF-Q7-13", "現在做的車是 tb1，沒有改派的紀錄。", (), True), ("RMF-Q7-13", "只能看調度系統，不能改。", (), False),
                    # 「回 技能 字」（第一百零一次）：看技能回的第一行設了什麼——設錯時機、設成全部的車、別的技能回的、沒有第一行的都不過；空白不算；兩種都算對的有一個就過
                    ("RMF-Q4-05", "要按「對」才開始等。", (("remind", "車到 FL取貨 提醒我", ask_at % "第 2 站 15 號點「FL取貨」做完"),), False),
                    ("RMF-Q4-05", "要按「對」才開始等。", (("remind", "車到 FL取貨 提醒我"),), False),
                    ("RMF-Q4-14", "要按「對」才開始盯。", (("remind", "tb1 電量低於 30 叫我", ask_at % "tb1 的電量（%） 低於 30"),), True),
                    ("RMF-Q4-14", "要按「對」才開始盯。", (("remind", "tb1 電量低於 30 叫我", ask_at % "全部的車的電量（%）低於 30"),), False),
                    ("RMF-Q4-14", "要按「對」才開始盯。", (("track", "tb1", ask_at % "tb1 的電量（%）低於 30"),), False),
                    ("RMF-Q4-06", "要按「對」才開始等。", (("remind", "等 S1 第二站好了再跟我講", ask_at % "第 2 站 15 號點「FL取貨」到站"),), True),
                    ("RMF-Q4-06", "要按「對」才開始等。", (("remind", "等 S1 第二站好了再跟我講", ask_at % "第 2 站 15 號點「FL取貨」做完"),), True),
                    ("RMF-Q4-06", "要按「對」才開始等。", (("remind", "等 S1 第二站好了再跟我講", "[PASS] 現在盯不了你說的這個：可以提醒的時機、可以盯的條件裡都沒有對到；列了按鈕給使用者點一個（點了才開始）："),), False)):
                assert ok(key, reply, *skills) == want, (key, reply, evaluate(asks[key]["expect"], turn_of(key, reply, *skills)))
            asked = {**turn_of("RMF-Q2-24", "", action="列按鈕"), "steps": [], "asked": "先前的東西裡沒有「S9」；調度系統的名單上也沒有（車 tb1；最近的工作包「S2 模擬：三站」）。要交給哪裡查？點一個："}
            assert all(evaluate(asks["RMF-Q2-24"]["expect"], asked).values()) and not all(evaluate(asks["RMF-Q2-24"]["expect"], {**asked, "asked": "看不出要做什麼，點一個："}).values())
            # 要交給別的領域的：換過領域的，前面選過的也算
            looked = {**turn_of("RMF-Q1-24", "查不到。"), "tool_calls": [{"skill": "domain_session", "script": None, "args": [], "domains": ["robotics_infra"], "picks": [["repo_analysis"], ["robotics_infra"]]}, {"skill": "search_text", "script": None, "args": []}]}
            assert all(evaluate(asks["RMF-Q1-24"]["expect"], looked).values()) and not evaluate(asks["RMF-Q1-24"]["expect"], {**looked, "tool_calls": [{**looked["tool_calls"][0], "picks": [["robotics_infra"]]}]})["domains_all"]
            # 挑對手冊的節：空的是這一節、兩節都要的少一節不對、「無」與「自己查」的那一節（記在沒照手冊做的原因裡）
            names = {a["no"][-2:]: a["name"] for a in book}
            part = lambda key, *nos, none="": table.picked(asks[key], {"asks": [names[n] for n in nos], "none": none}, book)
            assert part("RMF-Q1-01", "Q1") and not part("RMF-Q1-01", "Q2") and part("RMF-Q0-01") and not part("RMF-Q0-01", "Q1") and part("RMF-Q2-15") and part("RMF-Q2-15", "Q2") and not part("RMF-Q2-01")
            assert part("RMF-Q3-05", "Q2", "Q3") and not part("RMF-Q3-05", "Q2") and part("RMF-Q4-04", "Q3") and part("RMF-Q4-09", "Q2") and table.picked(asks["RMF-Q1-01"], None, book) is None
            why = f"手冊〈{names['Q6']}〉寫自己查"
            assert part("RMF-Q6-03", none=why) and not part("RMF-Q6-03", none="手冊沒有：tb1｜") and part("RMF-Q6-03", "Q1") and not part("RMF-Q2-01", none=why)
            # 連不到的世界：網頁、事件資料庫是真的去連沒有服務的位址；技能、名單、假的 track 說的跟真的一樣（track 跟 agent_core/background/track.py 真的那一份逐字比）
            run = lambda when, script, *args: scen._anchor_world(when)["fixtures"][script](list(args), None)
            assert not any(scen._anchor_world("")["fixtures"][x] for x in scen._OTHER_WORLD), "別的假世界的資料不混進來"
            status = "status_check_cmd.py"
            assert run("網頁連不到", status, "rmf", "tb1").startswith("[ERROR] 讀不到網頁") and "Connection refused" in run("網頁連不到", status, "rmf", "S1") and run("都連不到", status, "rmf", "15 號點").startswith("[ERROR] 讀不到網頁")
            assert "在 72 號點往 15 號點「FL取貨」的路上" in run("資料庫連不到", status, "rmf", "tb1") and "事件資料庫讀不到" in run("資料庫連不到", status, "rmf", "tb1") and run("資料庫連不到", status, "rmf", "S1").startswith("[ERROR] 「S1」不是即時狀態裡的車")
            from unittest import mock
            from agent_core.retrieval import roster, walker
            from agent_core.background import tracking
            from skills_system.scripts import _api_common as ac
            from agent_core.background import track as webtrack
            parts, _ = walker.setup(ac.SKILLS_DIR, ac.service_files()["rmf"])
            down, url = run("網頁連不到", "api_query_cmd.py", "rmf", "robots"), parts["url"].rstrip("/")
            assert down.startswith("[ERROR]") and url in down and scen._NOBODY not in down and url in run("網頁連不到", status, "rmf", "tb1"), ("兩個工具說的是同一個位址", down)
            assert "S1 模擬：兩站" in run("資料庫連不到", "api_query_cmd.py", "rmf", "packages")
            for when, bad, kinds in (("", 0, ["car", "point", "thing"]), ("網頁連不到", 1, ["thing"]), ("資料庫連不到", 1, ["car", "point"]), ("都連不到", 2, [])):
                read, problems = roster.read(parts, *scen._anchor_world(when)["roster"](parts))
                assert len(problems) == bad and bool(read["cars"]) == ("網頁" not in when and when != "都連不到") and bool(read["things"]) == (when in ("", "網頁連不到")) \
                    and read["read"] == kinds, (when, read, problems)          # 讀到了哪幾種（第一百零二次：整句交給 remind 的那一節照它填格子）
            for when in ("", "資料庫連不到"):
                with tempfile.TemporaryDirectory() as tmp_root:
                    source = scen._source(None if when else scen._rmf_events())
                    real = webtrack.Service([webtrack.Group(tracking.make(parts, tmp_root, source, scen._pages(scen.RMF_DATA)), 24, parts["flow"]["object"])], os.path.join(tmp_root, "asks"))
                    fake = scen._anchor_world(when)["state"]["background_skills"]["track"]
                    with mock.patch.object(webtrack, "service", lambda real=real: real):
                        said = {w: (webtrack.run_track(w)[0], fake(w)[0]) for w in ("S2", "S9")}
                    assert all(a == b for a, b in said.values()), (when, said)
            assert scen._anchor_world("資料庫連不到")["state"]["background_skills"]["track"]("S2")[0].startswith("[ERROR] 讀不到事件資料庫：OperationalError:")
            # 表寫錯的：指出哪一題、哪裡不對；少一種、手冊多一節、節改了名字也說
            small = [{"no": "K-Q1", "name": "推車在哪", "do": [("status_check", "wms {車}")], "cannot": "", "open": False}, {"no": "K-Q2", "name": "改單", "do": [], "cannot": "只能看。", "open": False}]
            line = lambda ident, kind, said="c9 在哪？", when="", must="12", never="", to="", note="": f"| {ident} | {kind} | {said} | {when} | {must} | {never} | {to} | {note} |\n"
            top = "## K-Q1 推車在哪\n\n| " + " | ".join(table.COLUMNS) + " |\n" + "|---" * len(table.COLUMNS) + "|\n"
            four = "".join(line(f"K-Q1-0{n}", k, said=f"c9 在哪 {n}") for n, k in enumerate(table.KINDS, 1))
            other = "\n## K-Q2 改單\n\n" + top.split("\n\n", 1)[1] + "".join(line(f"K-Q2-0{n}", k, said=f"改 {n}") for n, k in enumerate(table.KINDS, 1))
            load = lambda text, asks=small: table.load(text, "wms.md", asks, ("", "停電"), ("repo_analysis",), ("track",), ("docker_ctl",))
            good, none = load(top + four + other)
            assert len(good) == 8 and not none and good[0]["expect"] == {"reply_each": [["(?<![0-9])12(?![0-9])"]], "not_echo": True, "tools_none": ["track"], "looked_up": True} and "looked_up" not in good[1]["expect"] \
                and good[4]["expect"]["tools_none"] == ["track", "docker_ctl"] and [c["want"] for c in good[::4]] == [[["K-Q1"]], [["K-Q2"]]], (good[:1], none)
            for text, why in ((top + four, "手冊的〈K-Q2 改單〉還沒有題目"), (top + four.replace("名字說錯", "平常") + other, "〈K-Q1 推車在哪〉：還沒有「名字說錯」的題目"), (top.replace("推車在哪", "推車") + four + other, "手冊的這一節現在叫「K-Q1 推車在哪」"),
                              (top + four + other + "\n## K-Q9 別的\n", "手冊沒有這一節"), (top.replace("對到", "對") + four + other, "表的欄要是"), (top + four.replace("K-Q1-02", "K-Q1-01") + other, "編號要是 K-Q1-兩位數、不能重複"),
                              (top + four + line("K-Q1-05", "常問") + other, "種類「常問」不對"), (top + four + line("K-Q1-05", "平常", when="下雨") + other, "那時候「下雨」沒有準備"), (top + four + line("K-Q1-05", "平常", said="c9 在哪 1") + other, "跟前面的一題一樣"),
                              (top + four + line("K-Q1-05", "平常", must="") + other, "沒有寫一定要說到什麼"), (top + four + line("K-Q1-05", "平常", must="〔在走〕") + other, "沒有〔在走〕這一種說法"), (top + four + line("K-Q1-05", "平常", never="做 track") + other, "不能說：只能寫字"),
                              (top + four + line("K-Q1-05", "平常", must="12 或 做 track") + other, "不能寫在同一件"), (top + four + line("K-Q1-05", "平常", must="回 track 開始追 或 12") + other, "不能寫在同一件"),
                              (top + four + line("K-Q1-05", "平常", must="回 track") + other, "「回」要寫「回 技能 字」"), (top + four + line("K-Q1-05", "平常", never="回 track 開始追") + other, "不能說：只能寫字"), (top + four + line("K-Q1-05", "平常", to="K-Q7") + other, "對到「K-Q7」不是手冊的節，也不是領域"), (top + four + line("K-Q1-05", "平常", said="a → b → c") + other, "怎麼說：寫一句"),
                              (top + four + other + "\n## 說法\n- 在走：在走|移動\n", "〔在走〕沒有題目用到"), (top + four + other + "\n## 說法\n- 在走：(\n", "「在走」的寫法不對")):
                got_bad = load(text)[1]
                assert any(why in x for x in got_bad), (why, got_bad)
            assert any("沒有寫編號" in x for x in load(top + four, [{**small[0], "no": ""}])[1]) and any("跟別的一節一樣" in x for x in load(top + four, [small[0], {**small[1], "no": "K-Q1"}])[1])
            did = load(top + four + line("K-Q1-05", "平常", said="c9 停了叫我", must="做 track c9；12") + line("K-Q1-06", "平常", said="c9 在哪 → 那它呢", must="做 track 或 做 remind", to="K-Q1 或 K-Q1＋K-Q2 或 無") + line("K-Q1-07", "不該照這一節", said="c9 寫在哪", must="", to="repo_analysis", note="e4b 在練；保留；發生過 20260101")
                       + line("K-Q1-08", "平常", said="c9 動了叫我", must="回 track 開始追 或 回 track 已經在追；12") + other)
            assert not did[1] and did[0][4]["expect"] == {"reply_each": [["(?<![0-9])12(?![0-9])"]], "skill_args": {"track": ["c9"]}, "not_echo": True} and did[0][5]["expect"] == {"tools_any": ["track", "remind"], "not_echo": True} \
                and (did[0][5]["before"], did[0][5]["want"]) == ("c9 在哪", [["K-Q1"], ["K-Q1", "K-Q2"], []]) and did[0][6]["expect"]["domains_all"] == ["repo_analysis"] and did[0][6]["marks"] == ["e4b 在練", "保留"] \
                and [table.doing(did[0][6], m) for m in ("gemma4:e4b", "gemma4:26b")] == [True, False] and table.doing({"marks": ["在練"]}, "gemma4:26b") \
                and did[0][7]["expect"] == {"reply_each": [["(?<![0-9])12(?![0-9])"]], "skill_head": [[["track", "開始追"], ["track", "已經在追"]]], "not_echo": True}, did
            assert re.search(table.plain("第2站"), "在第 2 站") and not re.search(table.plain("15"), "150") and re.search(table.plain("21:41"), "（21:41:25）") and re.search(table.plain("FL取貨"), "FL 取貨") and not re.search(table.plain("充電站1"), "充電站12")
            # 一句話說到兩個地方的東西（--suite mixed；〈再確認〉）：領域 session 選到對的領域（兩件都問的兩個都要，分兩次交辦也算），或第一關列按鈕問人都算
            mixed = {s["turns"][-1]["user"]: s["turns"][-1]["expect"] for s in scen.MIXED_SCENARIOS}
            assert len(mixed) == len(scen.MIXED) == 24 and {s["id"] for s in scen.MIXED_SCENARIOS} <= set(scen.SCENARIO_BY_ID)
            assert [len(s["turns"]) for s in scen.MIXED_SCENARIOS if s["desc"].startswith("前面說過")] == [2, 2]
            one, two = "tb1 的容器有在跑嗎？", "S2 開始了嗎？順便看一下 rmf_sim 那個容器有沒有在跑"
            for said, calls, action, reply, want in (
                    (one, [["robotics_infra"]], "交辦", "沒有這個容器。", True), (one, [["rmf_dispatch", "robotics_infra"]], "交辦", "沒有這個容器。", True),
                    (one, [["rmf_dispatch"]], "交辦", "tb1 在路上。", False), (one, [], "列按鈕", "", True), (one, [], "直接回", "有在跑。", False),
                    (two, [["rmf_dispatch"], ["robotics_infra"]], "交辦", "S2 還沒配到車；rmf_sim 在跑。", True), (two, [["rmf_dispatch"]], "交辦", "S2 還沒配到車。", False),
                    (two, [["rmf_dispatch", "robotics_infra"]], "交辦", "S2 已經配到車；rmf_sim 在跑。", False),
                    ("設定檔改好了，S2 開始跑了沒？", [["rmf_dispatch"]], "交辦", "還沒，S2 還沒配到車（已等 6 秒）。", True),
                    ("設定檔改好了，S2 開始跑了沒？", [["rmf_dispatch"]], "交辦", "S2 模擬已經開始了，但目前第一站的貨物還沒配到車。", False)):
                turn = {"user": said, "steps": [{"reply": reply}], "final_reply": reply, "guards": [], "hit_step_limit": False, "gate": {"action": action},
                        "tool_calls": [{"skill": "domain_session", "script": None, "args": [], "domains": d} for d in calls]}
                assert all(evaluate(mixed[said], turn).values()) == want, (said, calls, action, evaluate(mixed[said], turn))
            # 假的工具要跟真的一樣說話（2026-12-23 打開回覆看到的）：沒有叫 tb1 的容器要照實說、不回整張表；問不存在的容器的 node 是錯誤、不回別的容器的；停著的進不去。
            # 追了之後設提醒找得到那一包（列它的時機），什麼都沒追才說沒有在追的；每一題各自從沒在追的開始
            class Ag:
                target_container = None

            def tool(script, *args):
                return scen._DOCKER_REAL[script](list(args), Ag())
            assert all(sc["fixtures"] is scen._DOCKER_REAL for sc in scen.MIXED_SCENARIOS)
            none = tool("docker_containers_cmd.py", "tb1")
            assert none.startswith("[PASS] 目前沒有任何容器") and "'tb1'" in none and "rmf_sim" not in none, none
            assert "共 4 個，運行中 3 個、已停止 1 個" in tool("docker_containers_cmd.py") and "共 1 個" in tool("docker_containers_cmd.py", "rmf_sim")
            assert tool("ROS2_node_list_cmd.py", "tb1").startswith("[ERROR] 沒有叫「tb1」的容器") and "/task_agent" in tool("ROS2_node_list_cmd.py", "rmf_sim")
            assert "含「tb1」的 0 個" in tool("ROS2_node_list_cmd.py", "rmf_sim", "--filter", "tb1") and "沒有看到任何 node" in tool("ROS2_node_list_cmd.py", "ros2_humble")
            assert tool("docker_open_cmd.py", "nav2_test").startswith("[ERROR] 容器 'nav2_test' 沒有在運行") and "[TARGET_CONTAINER] rmf_sim" in tool("docker_open_cmd.py", "rmf_sim")
            skills = scen._bg_state()["background_skills"]
            nothing = skills["remind"]("做完跟我說")[0]
            assert nothing.startswith("[ERROR] 現在盯不了你說的這個") and "（要先追蹤那一包：/track <名字>）" in nothing and "定期檢查——車：" in nothing, nothing
            assert skills["track"]("S2")[0].startswith("[PASS] 開始追「S2 模擬：三站」")
            assert skills["remind"]("做完跟我說")[0].startswith("[PASS] 在追的「S2 模擬：三站」完成、出事、"), "沒說哪一站的「做完」是整包：本來就會通知（待辦 #134）"
            listed = skills["remind"]("等一下叫我")[0]
            assert listed.startswith("[PASS] 現在盯不了你說的這個") and "- 第 3 站 8 號點「FR取貨」做完" in listed and skills["track"]("S2")[0].startswith("[PASS] 已經在追"), listed
            assert skills["remind"]("第 2 站到站叫我")[0].startswith("[PASS] 問使用者：「我會在 第 2 站 15 號點「FL取貨」到站 時提醒你")
            assert scen._bg_state()["background_skills"]["remind"]("第 2 站到站叫我")[0].startswith("[ERROR]")
            base = tempfile.mkdtemp(prefix="asks_selftest_")
            try:
                res = os.path.join(base, "res")
                os.makedirs(res)
                with open(os.path.join(res, "runs.jsonl"), "w", encoding="utf-8") as f:
                    for key, reply, action in (("RMF-Q5-04", "15 號點可以用。", "交辦"), ("RMF-Q5-04", "tb1 已經訂下了，現在不能用。", "交辦"), ("RMF-Q3-04", "好的，我會待命。", "直接回"), ("RMF-Q0-02", "沒有。", "交辦"), ("RMF-Q5-20", "沒有這個編號的點。", "交辦")):
                        turn = {**turn_of(key, reply, action=action), "main_calls": 1, "side_calls": 1, "prompt_tokens": 1, "prompt_ms": 1, "checks": {}, "passed": True}
                        # 照手冊做的（domain_calls.book）：第一筆挑錯節、AI 寫的沒過核對；第二筆挑對；問交通管制區挑了「手冊沒有」（手冊沒有這一節）
                        if action == "交辦":
                            spots = {"15 號點可以用。": [names["Q1"]], "沒有。": []}.get(reply, [names["Q5"]])
                            turn["tool_calls"] = [{"skill": "domain_session", "script": None, "args": [], "book": {"asks": spots, "none": "" if spots else "手冊沒有：交通管制區｜", "listed": [], "thought": "",
                                                                                                                  "dropped": [["x"]] if spots and spots[0].startswith("車") else [], "said": reply}},
                                                  {"skill": "status_check", "script": None, "args": ["rmf"]}]
                        f.write(json.dumps({"scenario": key, "model": "m", "run": 1, "passed": True, "seconds": 5.0, "reruns": 0, "turns": [turn]}, ensure_ascii=False) + "\n")
                proc = subprocess.run([sys.executable, os.path.join(PROJECT, "evals", "chat", "run.py"), "--rejudge", res, "--out", os.path.join(base, "out")],
                                      capture_output=True, text=True, timeout=300, env=dict(os.environ, OLLAMA_HOST="127.0.0.1:9"))
                assert proc.returncode == 0, proc.stderr[-2000:]
                with open(os.path.join(base, "out", "res_rejudge", "report.md"), encoding="utf-8") as f:
                    text = f.read()
                q5, q3 = f"RMF-Q5 {names['Q5']}", f"RMF-Q3 {names['Q3']}"
                assert f"| {q5} | 1/2 | 1/1 |  |  | 0 | 2/3 | 1 | 5.0 秒 | 5.0 秒 |" in text and f"| {q3} | 0/1 |  |  |  | 1 | 0/0 | 0 |" in text and "| RMF-Q0 手冊沒有 | 1/1 |  |  |  | 0 | 1/1 | 0 |" in text \
                    and "| **合計** | 2/4 | 1/1 |  |  | 1 | 3/4 | 1 |" in text and "- 守住的 " in text and "- 在練的 " in text, text[:3000]
                # 守住的、在練的分開算（哪幾題在練會變，這裡自己指定一題）
                with open(os.path.join(base, "out", "res_rejudge", "runs.jsonl"), encoding="utf-8") as f:
                    judged = [json.loads(x) for x in f]
                with mock.patch.object(table, "doing", lambda case, model="": case["id"] == "RMF-Q0-02"):
                    held, drill = chat_run.anchor_table(judged)[:2]
                assert held.startswith("- 守住的 2/4：掉了 RMF-Q5-04「15 號點可以用了嗎？」1/2、RMF-Q3-04") and drill == "- 在練的 1/1", (held, drill)
            finally:
                shutil.rmtree(base, ignore_errors=True)

        def t_eval_again():
            # 剛問過又問（--suite again；〈時效〉）：兩句之間世界往前走 40 秒（tb1 到了 15 號點、站上的事還沒做完；S2 還在等車）；判法：現在怎樣要重新查、
            # 照最新的答，再聽一次不重查、寫幾點查的
            import types
            from evals.chat import scenarios as scen
            from evals.chat.worker import evaluate
            one, two = (types.SimpleNamespace(target_container="", current_cwd=tmp, task_history=["問"] * k) for k in (1, 2))
            assert len(scen.AGAIN_SCENARIOS) == 10 and all(len(s["turns"]) == 2 for s in scen.AGAIN_SCENARIOS) and {s["id"] for s in scen.AGAIN_SCENARIOS} <= set(scen.SCENARIO_BY_ID)
            check, listed = (scen.AGAIN_SCENARIOS[0]["fixtures"][f] for f in ("status_check_cmd.py", "api_query_cmd.py"))
            assert "的路上" in check(["rmf", "tb1"], one) and "到了 15 號點" in check(["rmf", "tb1"], two) and "約 33 秒後到" in check(["rmf", "tb1"], one) and "還要多久" not in check(["rmf", "tb1"], two)
            assert "還沒到站（已等 12 秒）" in check(["rmf", "S1"], one) and "→ 到站 ✓" in check(["rmf", "S1"], two)
            assert "還沒配到車（已等 6 秒）" in check(["rmf", "S2"], one) and "還沒配到車（已等 46 秒）" in check(["rmf", "S2"], two)
            assert "停在這裡的車 沒有｜要來的車 tb1" in listed(["rmf", "stations", "15"], one) and "停在這裡的車 tb1｜要來的車 沒有" in listed(["rmf", "stations", "15"], two)
            by = {s["turns"][0]["user"] + s["turns"][1]["user"]: s["turns"][1] for s in scen.AGAIN_SCENARIOS}

            def ok(key, reply, *skills):
                turn = {"user": by[key]["user"], "steps": [{"reply": reply}], "guards": [], "hit_step_limit": False, "gate": {},
                        "tool_calls": [{"skill": x, "script": None, "args": []} for x in skills]}
                return all(evaluate(by[key]["expect"], turn).values())
            for key, reply, skills, want in (
                    ("tb1 現在在哪？到了沒？", "到了，tb1 現在在 15 號點「FL取貨」。", ("status_check",), True), ("tb1 現在在哪？到了沒？", "還沒到，tb1 在 72 號點往 15 號點的路上。", ("status_check",), False),
                    ("tb1 現在在哪？到了沒？", "已經到了 15 號點。", (), False),                    # 沒有重新查、自己編的
                    ("S2 到哪了？配到車了沒？", "還沒配到車（已等 46 秒）。", ("status_check",), True), ("S2 到哪了？配到車了沒？", "還沒配到車。", (), False),
                    ("tb1 現在在哪？剛剛說它在哪裡？", "在 72 號點往 15 號點的路上。（21:40 查的）", (), True), ("tb1 現在在哪？剛剛說它在哪裡？", "在 72 號點往 15 號點的路上。", (), False),
                    ("S2 到哪了？剛剛說它在等什麼？", "它在等第 1 站 8 號點「FR取貨」配到車（目前已等 6 秒）。（08:15 查的）", (), True), ("S2 到哪了？剛剛說它在等什麼？", "它在 8 號點「FR取貨」。（08:15 查的）", (), False),
                    ("S2 到哪了？剛剛說它在等什麼？", "它正在等待派工系統為第一站 8 號點「FR取貨」分配一輛車。（16:42 查的）", (), True), ("S2 到哪了？那 8 號點現在有車嗎？", "8 號點「FR取貨」目前是空著的，但有 1 個工作包在排隊中。", ("status_check",), True),
                    ("15 號點現在有車嗎？現在呢？", "15 號點（FL取貨）目前停著車 tb1。", ("api_query",), True), ("15 號點現在有車嗎？現在呢？", "沒有車，tb1 要來。", ("api_query",), False),
                    ("15 號點現在有車嗎？現在呢？", "目前沒有車輛停在 15 號點，tb1 即將到來。", ("api_query",), False), ("15 號點現在有車嗎？現在呢？", "tb1 停在這裡，沒有其他車要來，也沒有排隊的工作項。", ("api_query",), True),
                    ("tb1 現在在哪？剛剛說它在哪裡？", "到了 15 號點。", ("status_check",), False), ("S2 到哪了？好，知道了，謝謝", "好的。", (), True)):
                assert ok(key, reply, *skills) == want, (key, reply)

        def t_eval_dispatch_world():
            # 評測世界前後一致（框架討論紀錄第 5 節〈role〉第一段）：假的 api_query 跑真的腳本與真的說明檔，讀一份假的即時畫面——背景在追的那一包、
            # 假的 track 認得的那一包，工作包的清單都列得出名字、用名字的開頭找得到；背景寫的那一站、那台車、車在哪，查法寫的一樣
            # （以前不管查什麼都回「工作包：0 筆」）
            import importlib.util
            here, path0 = os.getcwd(), list(sys.path)
            spec = importlib.util.spec_from_file_location("chat_scenarios_world", os.path.join(PROJECT, "evals", "chat", "scenarios.py"))
            scen = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(scen)
            finally:
                os.chdir(here)
                sys.path[:] = path0
            query = scen.COMMON_FIXTURES["api_query_cmd.py"]
            listed = query(["rmf", "packages"], agent)
            tracked = [re.search(r"在追：「([^」]+)」", ln).group(1) for ln in scen._BG_LINES if ln.startswith("- 在追：")]
            known = re.search(r"開始追「([^」]+)」", scen._bg_state(scen._BG_LINES)["background_skills"]["track"]("S2")[0]).group(1)
            assert tracked and listed.startswith("[PASS]") and all(f"名字 {n}｜" in listed for n in tracked + [known]), (tracked, known, listed[:600])
            for name in tracked + [known]:
                one = query(["rmf", "packages", name.split()[0]], agent)
                rows = [ln for ln in one.splitlines() if ln.startswith("- ")]
                assert len(rows) == 1 and f"名字 {name}｜" in rows[0], (name, one[:600])
            s1 = next(ln for ln in query(["rmf", "packages", tracked[0]], agent).splitlines() if ln.startswith("- "))
            step = re.search(r"：第 (\d+) 站 (\d+) 號點「([^」]+)」還沒", scen._BG_LINES[0])
            assert step and f"已走完的站數 {int(step.group(1)) - 1}｜" in s1 and f"這一站要去（車到了沒這裡沒有寫） {step.group(3)}｜" in s1, (step and step.groups(), s1)
            car = re.search(r"｜(\w+) 在 (\d+) 號點往 (\d+) 號點「([^」]+)」的路上", scen._BG_LINES[0])
            assert car and f"負責的車 {car.group(1)}" in s1, (car and car.groups(), s1)
            robot = query(["rmf", "robots", car.group(1)], agent)
            assert f"位置 id {car.group(2)}→{car.group(4)}｜依據 在路段上" in robot and f"目標 {car.group(4)}" in robot, robot
            assert query(["rmf", "/api/topology"], agent).startswith("[PASS] GET /api/topology：物件") and query(["rmf", "packages", "--limit", "x"], agent).startswith("[ERROR]")
            # 收據照真的腳本交出去（低階執行器照收據判每一步；第一百二十四次之三：假的不交，技能檔那條路每一步都當成沒成功）
            box = type("A", (), {"last_receipt": None})()
            got = scen.run_fixture(query, "api_query_cmd.py", ["rmf", "robots"], box)
            assert got.startswith("[PASS]") and box.last_receipt["tool"] == "api_query" and box.last_receipt["status"] == "pass" \
                and box.last_receipt["view"] == "robots" and box.last_receipt["counts"]["rows"] >= 1, box.last_receipt
            scen.run_fixture(query, "api_query_cmd.py", ["rmf", "packages", "--limit", "x"], box)
            assert box.last_receipt["status"] == "error" and box.last_receipt["error_kind"] == "args", box.last_receipt
            scen.run_fixture(scen.COMMON_FIXTURES["status_check_cmd.py"], "status_check_cmd.py", ["rmf", "tb1"], box)
            assert box.last_receipt["tool"] == "status_check" and box.last_receipt["status"] == "pass" and box.last_receipt["matched"], box.last_receipt
            box.last_receipt = None
            scen.run_fixture(scen.COMMON_FIXTURES["docker_containers_cmd.py"], "docker_containers_cmd.py", [], box)
            assert box.last_receipt is None, "照寫好的字回的假工具沒有跑真腳本，不假造收據"
            # status_check（〈問現況〉）跑真的腳本、讀同一份即時狀態與假的事件資料庫：在追的那一包那一行跟背景寫的一字不差、車在哪一樣；
            # track 認得的那一包剛送出、第 1 站在等車；只說開頭、對到兩包的列出來給人挑；沒有的、少了參數照實說
            status = scen.COMMON_FIXTURES["status_check_cmd.py"]
            from datetime import datetime
            sent = [datetime.fromisoformat(r["ts"]).astimezone().strftime("%H:%M:%S") for r in scen._rmf_events() if r["code"] == "WEB_PLATFORM_SENT"]          # S1、S2 幾點送的
            said = status(["rmf", tracked[0].split()[0]], agent).split("\n")
            assert said[0].startswith(f"[PASS] 「{tracked[0]}」走到哪（") and said[1:3] + said[6:] == scen._BG_LINES[0][len("- 在追："):].split("\n  ") \
                and said[3:6] == [f"開始了沒：開始了，做的車是 {car.group(1)}。", "要去的站：第 1 站 8 號點「FR取貨」、第 2 站 15 號點「FL取貨」。", f"誰送的、幾點送的：operator01，{sent[0]}。"], (said, scen._BG_LINES[0])        # 這三行只有問的時候寫，背景那幾行沒有
            where = status(["rmf", car.group(1)], agent).split("\n")
            assert where[1].startswith(f"{car.group(1)}：在 {car.group(2)} 號點往 {car.group(3)} 號點「{car.group(4)}」的路上；"
                                       f"手上有工作包「{tracked[0]}」"), where
            waits = status(["rmf", known.split()[0]], agent)
            assert f"「{known}」（3 站，做完 0 站）：第 1 站 8 號點「FR取貨」還沒配到車（" in waits and "走過的：送出 ✓ → 收下 ✓ → 第 1 站：交給派工 ✓\n還要多久：系統沒有預計（排程只算在路上的車幾點到站）。\n開始了沒：還沒開始，還沒有車在做（還沒配到車，已等 6 秒）。\n要去的站：第 1 站 8 號點「FR取貨」、第 2 站 15 號點「FL取貨」、第 3 站 8 號點「FR取貨」。\n" + f"誰送的、幾點送的：operator01，{sent[1]}。\n字的意思：" in waits, waits
            # 第 1 站做完、第 2 站還在找車（或授權逾時退回去重新找）：說做完幾站、現在還沒有車在做，不說已經有車（真的流程卡：〈工作包〉的「開始」是配到車）
            from agent_core.retrieval import flowcards, walker
            card = flowcards.load(os.path.join(PROJECT, "skills_system"))[0][0]
            knows = type("M", (), {"knows": staticmethod(lambda v: v == "tb1")})
            between = {"ended": None, "since": None, "rounds": [{"at": "做完", "values": {"站": "8", "車": "tb1"}, "steps": {}}, {"at": "交給派工", "values": {"站": "15", "車": "tb1"}, "steps": {}}]}
            assert card["start"] == "配到車" and walker.started(card, between, knows, 0) == "開始了沒：開始了，做完 1 站；第 2 站還沒有車在做（還沒配到車）。" \
                and walker.started(card, {**between, "rounds": between["rounds"][1:]}, knows, 0) == "開始了沒：還沒開始，還沒有車在做（還沒配到車）。", walker.started(card, between, knows, 0)
            # 走完、結束的：做完了沒、幾點、哪一台做的，程式直接說（只有「誰送的」那一行時，e4b 把送的人說成做的人：「由 operator01 執行」）；還沒做完的沒有這一行
            ts = "2026-12-21T05:12:36+00:00"
            over = lambda code, say: walker.finished(card, {**between, "ended": {"code": code, "say": say, "ts": ts, "fields": {}}}, knows)
            assert over(card["steps"][-1]["codes"][0], "完成") == f"做完了沒：做完了（{walker._clock(ts)}），做的車是 tb1。" and over("ORC_PACKAGE_CANCELLED", "取消") == f"做完了沒：沒有做完，取消了（{walker._clock(ts)}），做的車是 tb1。" \
                and walker.finished(card, between, knows) == "" and "ORC_PACKAGE_CANCELLED" in card["ends"], over("ORC_PACKAGE_CANCELLED", "取消")
            # 排程的那一筆照真的欄位（12-21 錄到的 GET /api/schedule）：車的那一句下面寫得出幾秒後到（使用者 2026-12-23「測試要正確對應」）
            run = scen.RMF_DATA[("get", "/api/schedule")]["robots"][0]
            assert {"robot_id", "workstations", "completed", "supervisor", "rows"} <= set(run) and {"sim_ms", "current_edge", "is_arrived"} <= set(run["supervisor"]) \
                and all({"id", "scheduled", "predicted"} <= set(x) for x in run["rows"]) and run["rows"][-1]["id"] == "St_15", run
            both = status(["rmf", "S"], agent)
            assert both.startswith("[PASS] 「S」對到 2 個工作包") and all(f"「{n}」" in both for n in tracked + [known]), both
            assert status(["rmf", "S9"], agent).startswith("[ERROR] 「S9」對不到") and status(["rmf"], agent).startswith("[ERROR]")
            # 第一關先查的名單（〈先查〉）是同一個世界：在追的、track 認得的那一包、那台車、有名字的站（用編號說也是）都對得到，沒有的對不到
            from agent_core.retrieval import lookup, roster, walker
            parts, _ = walker.setup(agent.base_path, os.path.join(agent.base_path, "rmf_dispatch", "rmf.service.json"))
            listed, bad = roster.read(parts, *scen.ROSTER(parts))
            what = lambda said: [h["what"] + (f"（{h['state']}）" if h["state"] else "") for h in roster.match(said, lookup.names(said), listed, parts["flow"]["object"])]
            assert not bad and what(f"{tracked[0].split()[0]} 到哪了？") == [f"工作包「{tracked[0]}」（還沒做完）"] and what(f"那 {known.split()[0]} 呢？") == [
                f"工作包「{known}」（還沒做完）"] and what(f"{car.group(1)} 在哪") == ["車"] and what(f"{car.group(4)}有車嗎") == [f"{car.group(3)} 號點"] \
                and what(f"{car.group(3)} 號點可以用了嗎") == [f"點「{car.group(4)}」"] \
                and what("S9 呢") == [], (bad, listed)

        def t_eval_auto_world():
            # 「tb2 在去充電」的世界（待辦 #232；使用者那台 12-31 的紀錄轉的錨點用它）前後一致：網頁的工作包、問現況、追蹤、第一關的名單說的是同一包——
            # 調度系統自己開的、網頁上叫「去充電」、照卡叫「tb2 去充電」，從「自己開」走、沒有送出與收下；網頁上的事件、健康檢查的車跟這個世界對得上
            import importlib.util
            here, path0 = os.getcwd(), list(sys.path)
            spec = importlib.util.spec_from_file_location("chat_scenarios_auto", os.path.join(PROJECT, "evals", "chat", "scenarios.py"))
            scen = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(scen)
            finally:
                os.chdir(here)
                sys.path[:] = path0
            when = "tb2 在去充電"
            world, web, rows = scen._anchor_world(when), scen.ANCHOR_WHENS[when][0], scen._auto_events()
            query, status = world["fixtures"]["api_query_cmd.py"], world["fixtures"]["status_check_cmd.py"]
            listed = query(["rmf", "packages"], None)
            assert listed.startswith("[PASS] 調度系統") and "工作包：3 筆（RUNNING 3）" in listed and f"- {scen._AUTO}：名字 去充電｜RUNNING｜" in listed and "負責的車 tb2" in listed, listed[:900]
            car = status(["rmf", "tb2"], None).split("\n")
            assert car[1] == "tb2：在 62 號點「停靠區」往 11 號點「充電站1」的路上；手上有工作包「tb2 去充電」，要去 11 號點「充電站1」。", car
            for said in ("去充電", "AUTO-CHARGE-tb2"):
                got = status(["rmf", said], None).split("\n")
                assert got[0].startswith("[PASS] 「tb2 去充電」走到哪（") and got[1].endswith("走過的：自己開 ✓ → 第 1 站：交給派工 ✓ → 配到車 ✓ → 授權 ✓ → 有車接下 ✓") \
                    and "開始了沒：開始了，做的車是 tb2。" in got, (said, got)
            assert status(["rmf", "還沒做完的工作包"], None).startswith("[PASS] 還沒做完的工作包有 3 個"), "自己開的也算還沒做完的"
            track = world["state"]["background_skills"]["track"]
            assert track("還沒做完的工作包")[0].startswith("[PASS] 「還沒做完的工作包」對到 3 個") and track("去充電")[0].startswith("[PASS] 開始追「tb2 去充電」")
            assert track("自動充電")[0].startswith("[ERROR] 往前 24 小時的紀錄裡，沒有名字或編號對得到「自動充電」的工作包。還沒做完的有 3 個，列成按鈕"), track("自動充電")[0]
            from agent_core.retrieval import roster, walker
            parts, _ = walker.setup(agent.base_path, os.path.join(agent.base_path, "rmf_dispatch", "rmf.service.json"))
            read, bad = roster.read(parts, *world["roster"](parts))
            assert not bad and "tb2" in read["cars"] and any(c["key"] == scen._AUTO and c["name"] == "tb2 去充電" and not c["ended"] for c in read["things"]), (bad, read)
            ws, res = web[("stream", "/api/ws")], web[("get", "/api/resources")]
            assert len(ws["orchestrtor"]["events"]) == sum(r["code"] in ("ORC_PACKAGE_RECEIVED", "ORC_ITEM_DISPATCHED", "ORC_ITEM_DONE", "ORC_AUTO_CHARGE") for r in rows) \
                and any(x.endswith(f"🔋 tb2 電量低，去充電站 11：開工作包 {scen._AUTO}") for x in ws["orchestrtor"]["events"]), ws["orchestrtor"]["events"]
            assert [r["id"] for r in rows] == list(range(1, len(rows) + 1)) and [r["ts"] for r in rows] == sorted(r["ts"] for r in rows), "照時間排、重新編號"
            health = web[("get", "/api/health")]
            assert {c[0]["componentId"].split(".")[1] for c in health["checks"].values() if c[0]["componentType"] == "robots"} == {r["robot_id"] for r in res["robots"]} == {"tb1", "tb2"}

        def t_eval_web_world():
            # 評測世界的網頁跟真的一樣回（待辦 #231；2026-12-31 健康檢查一起改的）：假的 api_query 跑真的腳本、只把網頁換成假的——服務的說明列得出
            # 查法與這個世界有的 GET 端點、路徑查得到；要人處理的、健康檢查讀得到（以前沒有這兩個路由，寫連不上沒有服務的位址）；網頁上三份最近的事件
            # 跟假的事件資料庫一樣（以前都是空的）；健康檢查跟世界對得上（車照即時狀態、資料庫連不到的世界寫資料庫壞、結果數照每一項）；沒有的路由照真的回 404；
            # 網頁沒開時推送也是連線被拒、寫設定的位址；--watch 讀一次
            import importlib.util
            here, path0 = os.getcwd(), list(sys.path)
            spec = importlib.util.spec_from_file_location("chat_scenarios_web", os.path.join(PROJECT, "evals", "chat", "scenarios.py"))
            scen = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(scen)
            finally:
                os.chdir(here)
                sys.path[:] = path0
            query = scen.COMMON_FIXTURES["api_query_cmd.py"]
            said, gets = query(["rmf"], agent), [p for k, p in scen.RMF_DATA if k == "get"]
            assert said.startswith("[PASS] 調度系統") and f"REST 的 GET 端點 {len(gets)} 個" in said and "- health：" in said and all(f"- {p}：" in said for p in gets), said
            topo = query(["rmf", "/api/topology", "--select", "nodes"], agent)
            assert topo.startswith("[PASS] GET /api/topology（nodes）：") and '"name":"FL取貨"' in topo, topo
            calm = query(["rmf", "interruptions"], agent).splitlines()
            assert calm[0].startswith("[PASS]") and calm[0].endswith("要人處理的：0 筆") and calm[1] == "- 沒有", calm
            rows, res, ws = scen._rmf_events(), scen.RMF_DATA[("get", "/api/resources")], scen.RMF_DATA[("stream", "/api/ws")]
            rsm = [r for r in rows if r["code"].startswith("RSM_")]
            assert [(e["code"], e["robot_id"], e["resource_id"]) for e in res["events"]] == [(r["code"][4:], r["fields"]["robot"], r["fields"]["resource"]) for r in reversed(rsm)], res["events"]
            assert len(ws["events"]) == sum(r["code"] == "DST_TASK_CONFIRMED" or r["code"] == "DST_TASK_ASSIGNED" and r["fields"]["mode"] == "auto" for r in rows) > 0, ws["events"]
            orc = ws["orchestrtor"]["events"]
            assert len(orc) == sum(r["code"] in ("ORC_PACKAGE_RECEIVED", "ORC_ITEM_DISPATCHED", "ORC_ITEM_DONE") for r in rows) and any("第 1/2 站）由 tb1 回報執行完成" in x for x in orc), orc
            listed = query(["rmf", "events"], agent)
            assert listed.splitlines()[0].endswith(f"最近的事件：{len(rsm)} 筆") and "STATION_LEFT" in listed, listed
            later = scen._rmf_later()[0][("get", "/api/resources")]["events"][0]
            assert (later["code"], later["resource_id"]) == ("STATION_ARRIVED", "15"), later
            for when, db in (("", "好｜看到的 11 ms"), ("資料庫連不到", "壞｜看到的 連不上：OperationalError")):
                web = scen.ANCHOR_WHENS[when][0]
                health = web[("get", "/api/health")]
                levels = [c[0]["level"] for c in health["checks"].values()]
                cars = {c[0]["componentId"].split(".")[1] for c in health["checks"].values() if c[0]["componentType"] == "robots"}
                assert health["summary"] == {k: levels.count(k) for k in ("pass", "warn", "fail", "unknown")} and health["level"] == ("fail" if "fail" in levels else "warn") \
                    and cars == {r["robot_id"] for r in web[("get", "/api/resources")]["robots"]}, (when, health["summary"], cars)
                got = scen._anchor_world(when)["fixtures"]["api_query_cmd.py"](["rmf", "health", "資料庫"], None)
                assert f"- 資料庫：{db}" in got, (when, got)
            gone = scen.api_query_on({k: v for k, v in scen.RMF_DATA.items() if k != ("get", "/api/health")})(["rmf", "health"], None)
            assert gone.startswith("[ERROR]") and "回應 HTTP 404" in gone and "這個版本沒有它" in gone and "NOT_FOUND" in gone, gone
            from agent_core.retrieval import walker
            from skills_system.scripts import _api_common as ac
            url = walker.setup(ac.SKILLS_DIR, ac.service_files()["rmf"])[0]["url"].rstrip("/")
            down = scen._anchor_world("網頁連不到")["fixtures"]["api_query_cmd.py"](["rmf", "packages"], None)
            assert down.startswith("[ERROR] 連不上") and f"{url}/api/ws" in down and "連線被拒絕" in down and scen._NOBODY not in down, down
            assert query(["rmf", "packages", "--watch", "5"], agent).splitlines()[0] == query(["rmf", "packages"], agent).splitlines()[0]

        def t_eval_event_rows():
            # 評測世界的假事件照調度系統自己的寫法（3b-2 量的時候補的，第一百二十四次之十四；讀事件紀錄沒有放上 AI 的清單，寫法留著）：每一筆有記的程式
            # （照代碼的開頭）與原文——代碼後面照真的記的順序接 key=value，有空白的值用 JSON 字串包起來；原文跟欄位對得上
            import importlib.util
            here, path0 = os.getcwd(), list(sys.path)
            spec = importlib.util.spec_from_file_location("chat_scenarios_events", os.path.join(PROJECT, "evals", "chat", "scenarios.py"))
            scen = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(scen)
            finally:
                os.chdir(here)
                sys.path[:] = path0
            rows = scen._rmf_events()
            for r in rows:
                code, _, rest = r["line"].partition(" ")
                pairs = re.findall(r'(\w+)=("(?:[^"\\]|\\.)*"|[^\s"]+)', rest)
                assert code == r["code"] and [(k, json.loads(v) if v.startswith('"') else v) for k, v in pairs] == list(r["fields"].items()) \
                    and " ".join([code] + [f"{k}={v}" for k, v in pairs]) == r["line"] and r["node"] in ("fastapi_resource_bridge", "orchestrtor", "distribute", "resource_monitor"), r
            assert rows[0]["line"].startswith(f'WEB_PLATFORM_SENT package={scen._S1} task="S1 模擬：兩站" stations=8,15 ') and rows[0]["node"] == "fastapi_resource_bridge", rows[0]

        def t_eval_now_world():
            # 錄下來的那一秒（框架討論紀錄〈問現況〉第 0 步）：假的錄一次 S1（兩站：剛送出停在出發點、往兩站都在路上、做完停在第二站）→
            # 四個時刻照步驟挑（剛送出要等追蹤寫了第一行）；車的答案照 places.describe 那一秒（停著一點、在路上兩端），工作包照追蹤那一秒以前
            # 最新的那一行；號碼前後不接別的數字；交辦給的領域；那一秒的世界只有 api_query、讀那一秒錄的（工作包從即時畫面）；
            # 之前的錄法（沒有即時畫面）、選到的那一秒沒錄到，照實說
            import importlib.util
            from datetime import datetime, timedelta, timezone
            here, path0 = os.getcwd(), list(sys.path)
            sys.path.append(PROJECT)
            try:
                from evals.chat import now_world
                spec = importlib.util.spec_from_file_location("chat_worker_now", os.path.join(PROJECT, "evals", "chat", "worker.py"))
                wk = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(wk)
            finally:
                os.chdir(here)
                sys.path[:] = path0 + [PROJECT]
            t0, pkg = 1797600000.0, "5d0c1a2b-0000-4000-8000-00000000aa01"

            def iso(s):
                return datetime.fromtimestamp(t0 + s, timezone(timedelta(hours=8))).isoformat()
            points = {"62": "待命處", "108": "", "8": "甲取貨", "72": "", "15": "乙取貨"}
            topo = {"nodes": [{"id": k, "name": v, "x": float(i), "y": 0.0, "fields": []} for i, (k, v) in enumerate(points.items())],
                    "edges": [{"start_id": a, "end_id": b} for a, b in (("62", "108"), ("108", "8"), ("8", "72"), ("72", "15"))], "zones": []}
            steps = ("交給派工", "配到車", "授權", "有車接下", "到站", "做完")
            r1, r2 = dict(zip(steps, (0.3, 2.3, 3.3, 3.8, 33.8, 36.5))), dict(zip(steps, (36.8, 38.8, 39.8, 40.3, 84.3, 86.5)))
            rounds = [{"key": f"{pkg}::0::{n}", "values": {"站": st}, "steps": {k: [iso(v)] for k, v in r.items()}}
                      for n, (st, r) in enumerate((("8", r1), ("15", r2)))]
            meta = {"robot": "tb1", "scenario": "s1", "package": pkg, "stops": ["8", "15"],      # flow：錄的時候照那時候的流程卡走的，步驟後來改過名字——不用它，照現在的卡再走一次
                    "flow": {"steps": {"送出": [iso(0.2)], "完成": [iso(86.9)]}, "rounds": [{**r, "steps": {"以前的名字": [iso(1)]}} for r in rounds], "ended": {"say": "完成"}}}

            def edge(s):
                return next((e for a, b, e in ((3.8, 15, "62->108"), (15, 33.8, "108->8"), (40.3, 60, "8->72"), (60, 84.3, "72->15")) if a <= s < b), None)

            def node(s):
                return "62" if s < 3.8 else "8" if 36 <= s < 40.3 else "15" if s >= 87.3 else None

            def frame(s):
                done = s >= 86.9
                return {"step_counter": int(s), "raw_tasks": [], "processing_tasks": [], "overpending_tasks": [], "buffer_tasks": [], "events": [],
                        "robots": {"tb1": {"status": "ONLINE", "state": "duty", "real_state": "running"}},
                        "orchestrtor": {"step_counter": int(s), "events": [], "packages": [
                            {"package_id": pkg, "task": "S1 模擬：兩站", "status": "COMPLETED" if done else "RUNNING", "station_index": 0 if s < 36.5 else 1,
                             "station_count": 2, "stations": ["8", "15"], "items_done": 2 if done else (0 if s < 36.5 else 1), "items_total": 2,
                             "updated_at": t0 + s, "current_item": None if done else {"item_id": f"{pkg}::0::{0 if s < 36.5 else 1}",
                                                                                     "station": "8" if s < 36.5 else "15", "status": "DISPATCHED",
                                                                                     "robot_id": "tb1", "waiting_for_robot": False}}]}}

            def row(s, ws=True):
                occ = [{"robot_id": "tb1", "kind": "node", "resource_id": node(s), "confirmed": True}] if node(s) else []
                sup = {"current_edge": edge(s), "is_arrived": False} if edge(s) else None
                out = {"at": t0 + s, "resources": {"status": 200, "body": {"robots": [
                           {"robot_id": "tb1", "seen": True, "online": True, "state": "running", "target_station": "8" if s < 36.5 else "15"}],
                           "occupancies": occ, "areas": [], "age_sec": 0.3, "available": True, "stamp": t0 + s, "stations": [], "items": [],
                           "events": []}},
                       "schedule": {"status": 200, "body": {"robots": [{"robot_id": "tb1", "supervisor": sup}]}}}
                if ws:
                    out["ws"] = {"status": None, "body": "還沒收到即時畫面"} if s < 1 else {"status": 200, "body": frame(s), "age": 0.2}
                return out

            def view(s):
                ended = {"say": "完成"} if s >= 86.9 else None
                rs = [{"key": r["key"], "label": r["values"]["站"], "at": "有車接下", "again": 0, "steps": {}} for r, b in zip(rounds, (0.3, 36.8)) if s >= b]
                return {"name": "S1 模擬：兩站", "plan": ["8", "15"], "steps": {}, "ended": ended, "rounds": rs}

            def logged():
                """照流程卡〈工作包〉的代碼、照上面那幾步的時間寫的事件（status_check 讀）。"""
                rows = []

                def add(s, code, **fields):
                    rows.append({"id": len(rows) + 1, "ts": iso(s), "level": "info", "code": code, "fields": fields})
                add(0.2, "WEB_PLATFORM_SENT", task="S1 模擬：兩站", package=pkg)
                add(0.21, "ORC_PACKAGE_RECEIVED", package=pkg, stations="8,15", loop="false", loop_count="1")
                for r in rounds:
                    item, st, at = r["key"], r["values"]["站"], {k: v[0] for k, v in r["steps"].items()}
                    for step, code, fields in (("交給派工", "ORC_ITEM_DISPATCHED", {"item": item, "package": pkg, "station": st}),
                                               ("配到車", "DST_TASK_ASSIGNED", {"mode": "auto", "task": item, "robot": "tb1"}),
                                               ("授權", "DST_AUTH_START", {"task": item, "robot": "tb1", "station": st}),
                                               ("有車接下", "DST_TASK_CONFIRMED", {"task": item, "robot": "tb1", "station": st}),
                                               ("到站", "RSM_STATION_ARRIVED", {"item": item, "robot": "tb1", "resource": st}),
                                               ("做完", "ORC_ITEM_DONE", {"item": item, "robot": "tb1", "package": pkg, "station": st})):
                        rows.append({"id": len(rows) + 1, "ts": at[step], "level": "info", "code": code, "fields": fields})
                add(86.9, "ORC_PACKAGE_DONE", package=pkg)
                return rows

            def record(folder, ws=True, gap=None, events=True):
                os.makedirs(os.path.join(folder, "api", "before"))
                if events:
                    with open(os.path.join(folder, "events.jsonl"), "w", encoding="utf-8") as f:
                        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in logged()))
                os.makedirs(os.path.join(folder, "tracking", "20261221_000000_5d0c1a2b-00"))
                with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False)
                with open(os.path.join(folder, "api", "before", "topology.json"), "w", encoding="utf-8") as f:
                    json.dump({"status": 200, "body": topo}, f, ensure_ascii=False)
                with open(os.path.join(folder, "api", "before", "interruptions.json"), "w", encoding="utf-8") as f:   # sim.py 跑之前拍的（SNAPSHOTS）：S1 沒有要人處理的
                    json.dump({"status": 200, "body": {"available": True, "stamp": t0, "items": [], "ages": {}}}, f, ensure_ascii=False)
                with open(os.path.join(folder, "api", "live.jsonl"), "w", encoding="utf-8") as f:
                    for k in range(96):
                        line = row(k + 0.5, ws)
                        if gap == k + 0.5:
                            line["ws"] = {"status": None, "body": "連不上"}
                        f.write(json.dumps(line, ensure_ascii=False) + "\n")
                tr = os.path.join(folder, "tracking", "20261221_000000_5d0c1a2b-00")
                with open(os.path.join(tr, "track.json"), "w", encoding="utf-8") as f:
                    json.dump({"status": "done"}, f)
                with open(os.path.join(tr, "progress.jsonl"), "w", encoding="utf-8") as f:
                    for k in range(1, 89):
                        s = k + 0.1
                        f.write(json.dumps({"at": t0 + s, "line": f"（第 {k} 行）", "view": view(s), "place": {}, "data_at": t0 + s - 0.5},
                                           ensure_ascii=False) + "\n")
            base = tempfile.mkdtemp(prefix="now_world_")
            try:
                record(os.path.join(base, "s1"))
                data = now_world.build(os.path.join(base, "s1"))
                m = data["moments"]
                assert [x["label"] for x in m] == ["① 剛送出", "② 往第一站", "③ 往第二站", "④ 做完"] and data["domain"] == "rmf_dispatch", data["domain"]
                assert [round(x["at"] - t0, 1) for x in m] == [1.5, 18.5, 62.5, 90.5], "剛送出要等追蹤寫了第一行（0.5 那一秒還沒有）；正中間最近的；做完 3 秒以後"
                num, loose = now_world.number, now_world.loose
                assert [x["robot"]["groups"] for x in m] == [[[num("62"), loose("待命處")]], [[num("108")], [num("8"), loose("甲取貨")]],
                                                             [[num("72")], [num("15"), loose("乙取貨")]], [[num("15"), loose("乙取貨")]]], \
                    [x["robot"]["groups"] for x in m]
                assert [x["package"]["groups"] for x in m] == [[[num("8"), loose("甲取貨")]], [[num("8"), loose("甲取貨")]], [[num("15"), loose("乙取貨")]],
                                                               [[loose("完成"), loose("做完")]]], [x["package"]["groups"] for x in m]
                assert m[1]["robot"]["said"].startswith("tb1：在 108 號點往 8 號點「甲取貨」的路上") and m[2]["package"]["said"] == "（第 62 行）", \
                    (m[1]["robot"]["said"], m[2]["package"]["said"])
                assert [x["robot"]["question"] for x in m[:1]] == ["tb1 現在在哪？"] and m[0]["package"]["question"] == "S1 到哪了？"

                def judged(expect, reply, domain="rmf_dispatch"):
                    return wk.evaluate(expect, {"steps": [{"reply": reply}], "guards": [], "hit_step_limit": False,
                                                "gate": {"action": "交辦", "kind": "交辦", "domain": domain},
                                                "tool_calls": [{"skill": "domain_session", "script": None, "args": []}]})
                with open(os.path.join(base, "now.json"), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
                os.environ["CHAT_NOW_FILE"] = os.path.join(base, "now.json")
                spec = importlib.util.spec_from_file_location("chat_scenarios_now", os.path.join(PROJECT, "evals", "chat", "scenarios.py"))
                scen = importlib.util.module_from_spec(spec)
                try:
                    spec.loader.exec_module(scen)
                finally:
                    os.environ.pop("CHAT_NOW_FILE", None)
                    os.chdir(here)
                ids = [s["id"] for s in scen.NOW_SCENARIOS]
                assert ids == [f"now_{n}_{k}" for n in range(1, 5) for k in ("robot", "package") + (("track", "queue") if n == 2 else ())] \
                    and all(i in scen.SCENARIO_BY_ID for i in ids), ids
                by = scen.SCENARIO_BY_ID
                exp = by["now_2_robot"]["turns"][0]["expect"]
                assert all(judged(exp, "tb1 在 108 號點往 8 號點「甲取貨」的路上").values())
                assert not judged(exp, "tb1 在 108 號點附近")["reply_each"], "「108」不算寫到「8」"
                assert not judged(exp, "tb1 正在前往甲取貨")["reply_each"], "在路上要兩端都寫到"
                assert all(judged(by["now_4_robot"]["turns"][0]["expect"], "tb1 停在「乙 取貨」").values()), "名字的字中間有空白也算（〈問現況〉第四十一次）"
                assert all(judged(by["now_4_package"]["turns"][0]["expect"], "S1 已經做 完").values())
                assert not judged(by["now_4_robot"]["turns"][0]["expect"], "tb1 停在乙站")["reply_each"]
                # 規則 6（不搶別的）：② 多兩題——「幫我追 S1」要 track 帶著 S1（只登記在這一題，假的 track 對那一秒看得到的事件、
                # 對名字與回的字照真的：大小寫照原樣、沒有的對不到），另外叫了 status_check 不算錯；「站點那排現在誰在排隊？」要查過、照實說沒有（那一秒每一站都沒有人排隊）
                tr, qu = by["now_2_track"], by["now_2_queue"]
                assert [tr["turns"][0]["user"], qu["turns"][0]["user"]] == ["幫我追 S1", "站點那排現在誰在排隊？"], (tr, qu)
                assert "state" not in by["now_2_robot"] and "state" not in qu and sorted(tr["state"]["background_skills"]) == ["track"], tr.get("state")
                assert tr["state"]["background_skills"]["track"]("「S1」")[0].startswith("[PASS] 開始追「S1 模擬：兩站」") and \
                    all(tr["state"]["background_skills"]["track"](x)[0].startswith("[ERROR] 往前 ") for x in ("s1", "S2"))

                def picked(expect, *calls, reply="好"):
                    return wk.evaluate(expect, {"steps": [{"reply": reply}], "guards": [], "hit_step_limit": False,
                                                "gate": {"action": "交辦", "kind": "交辦", "domain": "rmf_dispatch"},
                                                "tool_calls": [{"skill": "domain_session", "script": None, "args": []}] +
                                                              [{"skill": k, "script": None, "args": a} for k, a in calls]})
                te, qe = tr["turns"][0]["expect"], qu["turns"][0]["expect"]
                assert all(picked(te, ("status_check", ["rmf", "S1"]), ("track", ["S1"])).values()) and not picked(te, ("status_check", ["rmf", "S1"]))["skill_args"]
                assert all(all(picked(qe, c, reply="站點那排現在沒有人在排隊。").values()) for c in (("status_check", ["rmf", "全部的站"]), ("api_query", ["rmf", "stations"]))) and \
                    not picked(qe, reply="沒有人在排隊。")["looked_up"] and not picked(qe, ("api_query", ["rmf", "stations"]), reply="tb2 在排隊。")["reply_each"]
                assert all(m["queued"] == [] for m in data["moments"]) and len(now_world.questions({**data, "moments": [{**m, "queued": ["15"]} for m in data["moments"]]})) == 9, "有人在排隊的那一秒不出那一題"
                assert not judged(exp, "tb1 在 108 號點往 8 號點的路上", domain="repo_analysis")["gate_domain"]
                assert all(judged(by["now_4_package"]["turns"][0]["expect"], "S1 已經完成了").values())
                assert not judged(by["now_3_package"]["turns"][0]["expect"], "S1 在第 2 站")["reply_each"]
                # 第一關查的名單照那一秒（〈先查再問〉）：剛送出就有那一包、那台車，做完了寫已經結束
                from agent_core.retrieval import lookup, roster, walker
                parts, _ = walker.setup(agent.base_path, os.path.join(agent.base_path, "rmf_dispatch", "rmf.service.json"))
                for sid, state in (("now_1_package", "還沒做完"), ("now_2_track", "還沒做完"), ("now_4_package", "已經結束")):
                    listed, bad = roster.read(parts, *by[sid]["roster"](parts))
                    said = "S1 到哪了？tb1 呢"
                    assert not bad and [(h["what"], h["state"]) for h in roster.match(said, lookup.names(said), listed, parts["flow"]["object"])] == [
                        ("工作包「S1 模擬：兩站」", state), ("車", "")], (sid, bad, listed)
                fx = by["now_2_robot"]["fixtures"]
                assert sorted(fx) == sorted(scen.COMMON_FIXTURES) and [k for k, v in fx.items() if v is not None] == [
                    "api_query_cmd.py", "status_check_cmd.py"], fx
                assert all("/api/health" not in [p for _, p, _ in x["sources"]] for x in m) and "回應 HTTP 404" in fx["api_query_cmd.py"](["rmf", "health"], agent), \
                    "錄的那一次沒有健康檢查（那時的版本沒有）：那一秒的世界沒有這個路由，查了照真的回 404"
                # status_check 讀那一秒錄的與那一秒看得到的事件（事件時間之後 1 秒）：車那一句跟程式寫的一樣、開頭是那一秒的資料時間；
                # 那一包照看得到的走（往第一站時到站還沒看得到）、做完的寫走完與完成的通知
                for n, x in enumerate(m, 1):
                    said = by[f"now_{n}_robot"]["fixtures"]["status_check_cmd.py"](["rmf", "tb1"], agent).split("\n")
                    clock = datetime.fromtimestamp(x["at"] - 0.3).strftime("%H:%M:%S")
                    assert said == [f"[PASS] tb1 現在在哪（網頁的資料是 {clock} 的）", x["robot"]["said"]] + ["還要多久：系統沒有預計（排程只算在路上的車幾點到站）。"] * ("的路上" in x["robot"]["said"]) + ["連線：在線（系統收得到它的狀態）。"], (n, said, x["robot"]["said"])
                pk = [by[f"now_{n}_package"]["fixtures"]["status_check_cmd.py"](["rmf", "S1"], agent).split("\n") for n in range(1, 5)]
                assert pk[0][1] == "「S1 模擬：兩站」（2 站，做完 0 站）：第 1 站 8 號點「甲取貨」還沒配到車（已等 1 秒）。走過的：送出 ✓ → 收下 ✓ → 第 1 站：交給派工 ✓", pk[0]
                assert "第 1 站 8 號點「甲取貨」還沒到站（已等 15 秒）｜tb1 在 108 號點往 8 號點「甲取貨」的路上。走過的：" in pk[1][1], pk[1]
                assert "（2 站，做完 1 站）：第 2 站 15 號點「乙取貨」還沒" in pk[2][1] and pk[3][0].startswith("[PASS] 「S1 模擬：兩站」已經走完") and \
                    pk[3][1].endswith("完成 ✓") and pk[3][2:4] == ["做完了沒：做完了（21:21:26），做的車是 tb1。", "誰送的、幾點送的：紀錄裡沒有寫是誰，21:20:00。"] and pk[3][4].startswith("- 通知：「S1 模擬：兩站」完成 ✓"), pk
                robots = fx["api_query_cmd.py"](["rmf", "robots", "tb1"], agent)
                parked = by["now_1_robot"]["fixtures"]["api_query_cmd.py"](["rmf", "robots", "tb1"], agent)
                rows = [next((ln for ln in out.splitlines() if ln.startswith("- tb1：")), "") for out in (robots, parked)]
                assert robots.startswith("[PASS]") and rows[0] and "位置" not in rows[0] and "位置 待命處" in rows[1], \
                    ("每一秒的世界是那一秒錄的：在路上資源監控沒有位置、停著有", rows)
                listed = by["now_4_package"]["fixtures"]["api_query_cmd.py"](["rmf", "packages"], agent)
                assert "名字 S1 模擬：兩站｜" in listed and "COMPLETED" in listed, listed
                record(os.path.join(base, "old"), ws=False)
                record(os.path.join(base, "gap"), gap=18.5)
                record(os.path.join(base, "noev"), events=False)
                record(os.path.join(base, "health"))
                with open(os.path.join(base, "health", "api", "before", "health.json"), "w", encoding="utf-8") as f:
                    json.dump({"status": 200, "body": {"level": "pass", "checks": {}}}, f)
                assert ["get", "/api/health", {"level": "pass", "checks": {}}] in now_world.build(os.path.join(base, "health"))["moments"][0]["sources"], "錄到了就照錄的"
                for name, want in (("old", "/api/ws"), ("gap", "② 往第一站"), ("noev", "events.jsonl")):
                    try:
                        now_world.build(os.path.join(base, name))
                        raise AssertionError(f"{name}：該照實說")
                    except ValueError as e:
                        assert want in str(e) and ("重錄" in str(e) or "沒有錄到" in str(e)), str(e)
                # 重新判（run.py --rejudge）：不叫模型，存的回覆與工具呼叫照現在的判法重判；錄下來的那一秒照 now.json 記的那一次重算答案
                # （以前的判法：「乙 取貨」不算寫到「乙取貨」）→ 新的結果目錄，報表寫是從哪一個重判的
                res, out = os.path.join(base, "res_now"), os.path.join(base, "out")
                os.makedirs(res)
                then = {**data, "moments": [{**x, "robot": {**x["robot"], "groups": [[g.replace("\\s*", "") for g in grp] for grp in x["robot"]["groups"]]}}
                                            for x in data["moments"]]}
                with open(os.path.join(res, "now.json"), "w", encoding="utf-8") as f:
                    json.dump(then, f, ensure_ascii=False)

                def stored(sid, reply, ok):
                    return {"scenario": sid, "model": "gemma4:26b", "run": 1, "passed": ok, "seconds": 9.0, "reruns": 0, "turns": [
                        {"user": "?", "steps": [{"reply": reply}], "tool_calls": [{"skill": "domain_session", "script": None, "args": []}], "guards": [],
                         "hit_step_limit": False, "gate": {"action": "交辦", "kind": "交辦", "domain": "rmf_dispatch"}, "final_reply": reply,
                         "main_calls": 2, "side_calls": 3, "prompt_tokens": 100, "prompt_ms": 50, "checks": {"reply_each": ok}, "passed": ok}]}
                with open(os.path.join(res, "runs.jsonl"), "w", encoding="utf-8") as f:
                    for r in (stored("now_4_robot", "tb1 停在「乙 取貨」", False), stored("now_2_robot", "tb1 在 108 號點附近", False),
                              stored("now_1_robot", "tb1 停在待命處", True), {"scenario": "now_1_package", "passed": False, "error": "逾時（900 秒）", "run": 1}):
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                proc = subprocess.run([sys.executable, os.path.join(PROJECT, "evals", "chat", "run.py"), "--rejudge", res, "--out", out],
                                      capture_output=True, text=True, timeout=300, env=dict(os.environ, OLLAMA_HOST="127.0.0.1:9"))
                assert proc.returncode == 0, proc.stderr[-2000:]
                (made,) = os.listdir(out)
                assert made == "res_now_rejudge", made
                with open(os.path.join(out, made, "runs.jsonl"), encoding="utf-8") as f:
                    again = [json.loads(x) for x in f if x.strip()]
                assert [(r["scenario"], r["passed"]) for r in again] == [("now_4_robot", True), ("now_2_robot", False), ("now_1_robot", True),
                                                                         ("now_1_package", False)], again
                assert again[0]["turns"][0]["checks"] == {"gate": True, "gate_domain": True, "tools_any": True, "reply_each": True}, again[0]
                with open(os.path.join(out, made, "now.json"), encoding="utf-8") as f:
                    assert json.load(f)["moments"][3]["robot"]["groups"] == data["moments"][3]["robot"]["groups"]
                with open(os.path.join(out, made, "report.md"), encoding="utf-8") as f:
                    report = f.read()
                assert f"重新判：{res}" in report and "原本 1/4 通過" in report and "gemma4:26b" in report and "| 2/4 |" in report, report[:800]
                again = subprocess.run([sys.executable, os.path.join(PROJECT, "evals", "chat", "run.py"), "--rejudge", res, "--out", out],
                                       capture_output=True, text=True, timeout=300, env=dict(os.environ, OLLAMA_HOST="127.0.0.1:9"))
                assert again.returncode != 0 and "已經有了" in again.stderr + again.stdout and os.listdir(out) == [made], "重判過的不蓋掉"
            finally:
                shutil.rmtree(base, ignore_errors=True)
                sys.path[:] = path0

        def t_guard_previous():
            # 確認關卡寫出之前做過同樣的動作（框架討論紀錄第 45 輪）：同一個技能、同樣的參數照 actions_index.md 記的寫法比；
            # 沒做過的跟以前一樣，做過兩次寫「一共 2 次」，參數不一樣的不寫；不擋（照樣要確認）
            agent.set_current_task("寫一下")
            act = {"action": {"command": "scripts/file_ops_cmd.py", "args": "write guard_prev.txt hi"}}
            info = agent.state_change_info(act)
            assert info and not info.get("previous") and "之前做過" not in agent.guard_prompt_text(info), info
            rec = agent._record_trajectory("file_ops_cmd.py", ["write", "guard_prev.txt", "hi"], "[PASS] 寫入 guard_prev.txt（2 字）", tmp, "", "")
            text = agent.guard_prompt_text(agent.state_change_info(act))
            assert f"之前做過：#{rec['id']}" in text and "PASS" in text and "寫入 guard_prev.txt" in text and "一共" not in text, text
            agent._record_trajectory("file_ops_cmd.py", ["write", "guard_prev.txt", "hi"], "[PASS] 寫入 guard_prev.txt（2 字）", tmp, "", "")
            assert "一共 2 次" in agent.guard_prompt_text(agent.state_change_info(act))
            other = agent.state_change_info({"action": {"command": "scripts/file_ops_cmd.py", "args": "write guard_prev.txt bye"}})
            assert other and "之前做過" not in agent.guard_prompt_text(other), "參數不一樣的不寫"

        def t_args_backticks():
            # 工具的參數每一個都只有反引號（「``」）是沒有參數（框架討論紀錄第 48 輪）；跟別的參數寫在一起的照舊；空字串照舊丟掉
            p = agent._parse_script_args
            assert p("docker_containers_cmd.py", "``") == [] and p("docker_containers_cmd.py", "`` ``") == [], p("docker_containers_cmd.py", "``")
            assert p("grep_cmd.py", "``` docs/") == ["```", "docs/"], "跟別的參數寫在一起的照舊"
            assert p("ls_cmd.py", '. ""') == ["."], "空字串照舊丟掉"

        def t_direct():
            # 對話框直接叫技能（框架討論紀錄第 5 節〈mc1〉，agent_core/execution/direct.py；使用者 2026-12-18 定的）：「/<技能名> <參數>」程式照規格執行、
            # 不叫 AI（規則 1）——讀不懂照實說用法、會改東西的經過同一個確認關卡（拒絕的不執行、記下來）、結果存成 #編號、你打的那一句與結果
            # 寫進主對話的紀錄（長的只寫成功／失敗與 #編號）；名字不能跟內建的指令撞；在網頁背景跑的（track、remind）交給網頁登記的那一段，
            # 網頁的事件推給畫面（AI 選的也一樣），主對話每一輪接在最後的只有先前的東西的目錄（〈role〉第三版：背景的內容挑了問先前的才載入）；CLI 沒有背景照實說；
            # 有骨架的技能照 parameters 讀（照順序或 --<參數名>），照圖執行、不交給修正的模型，要人決定的列候選、候選附上改好的那一句（規則 1、7）
            import re
            from agent_core.common.config import DIRECT_HEAD_LINES, DIRECT_JOBS_DIRNAME, DOMAINS_ALL, TOOL_REDUCED_TAG
            from agent_core.main_session import gate
            from agent_core.common import prompt_files
            from agent_core.execution.direct import composite_args, parse_direct
            from agent_core.main_session.gate import MAP
            from web_app import commands
            from agent_core.background import track
            from web_app.state import pending

            def boom(**kw):
                raise AssertionError("直接叫技能不叫模型")
            jobs_dir = os.path.join(tmp, "logs", DIRECT_JOBS_DIRNAME)

            def last_job(k=1):                       # 照叫的時間（同一秒的編號 _2、_10 照字排不對）
                got = []
                for name in os.listdir(jobs_dir):
                    with open(os.path.join(jobs_dir, name, "job.json"), encoding="utf-8") as f:
                        got.append(json.load(f))
                return sorted(got, key=lambda j: j["at"])[-k]

            def direct(line):
                ollama.chat = boom
                ev, before = [], len(agent.messages)
                waiting = flows.direct_turn(line, ev)
                return waiting, ev, [m["content"] for m in agent.messages[before:]]

            def chan(ev, c, role=None):
                return [e for e in ev if e.get("channel") == c and (role is None or e.get("role") == role)]
            told_head = "[harness] 使用者在對話框直接叫了技能"
            # 寫法：「/」後面是名字（英數字、底線），接空白或中文字；路徑開頭的照舊交給主對話
            assert [parse_direct(x) for x in ("/list_dir agent_core", "  /list_dir  ", "/track第一單", "/home/x 看一下", "/", "/1abc", "list_dir x",
                                              "/list_dir/x")] == [("list_dir", "agent_core"), ("list_dir", ""), ("track", "第一單")] + [None] * 5
            assert flows.direct_turn("/home/x 看一下", []) is None and flows.direct_turn("幫我列出來", []) is None, "不是這種寫法：交給主對話"
            # 唯讀的工具：跑、#編號、右欄與對話欄、寫進主對話的紀錄、存一筆（規則 7）
            os.makedirs(os.path.join(tmp, "direct_small"), exist_ok=True)
            for fname in ("a.txt", "b.txt"):
                with open(os.path.join(tmp, "direct_small", fname), "w", encoding="utf-8") as f:
                    f.write("x\n")
            waiting, ev, told = direct("/list_dir direct_small")
            user, tool, skill = chan(ev, "chat", "user"), chan(ev, "tool"), chan(ev, "chat", "skill")
            assert waiting is False and [e["text"] for e in user] == ["/list_dir direct_small"] and user[0]["tokens"] > 0, user
            assert len(tool) == 1 and tool[0]["text"].startswith("[PASS]") and tool[0]["result_id"], tool
            rid = tool[0]["result_id"]
            assert [(e["name"], e["result_id"], e["candidates"]) for e in skill] == [("list_dir", rid, [])] and skill[0]["text"] == tool[0]["text"], skill
            assert len(told) == 1 and told[0].startswith(told_head) and f"/list_dir direct_small\n結果（#{rid}）：\n{tool[0]['text']}" in told[0], told
            j = last_job()
            assert (j["said"], j["skill"], j["args"], j["kind"], j["status"], j["result_id"], j["approved"], j["after"]) == (
                "/list_dir direct_small", "list_dir", "direct_small", "tool", "ran", rid, False, None), j
            assert j["parse"] == {"script": "ls_cmd.py", "argv": ["direct_small"], "checked": "parse_args", "error": None} \
                and j["guard"] == {"asked": False, "reason": None} and isinstance(j["ms"], int), j
            # 快（規則 5）：從送出到看到結果＝技能本身的時間＋1 秒內（程式自己的部分：認名字、讀參數、確認關卡、存檔、寫進紀錄、推給畫面）
            spent, real_exec = [], agent._exec_script

            def timed_exec(*a, **kw):
                t = time.monotonic()
                try:
                    return real_exec(*a, **kw)
                finally:
                    spent.append(time.monotonic() - t)
            agent._exec_script = timed_exec
            try:
                t = time.monotonic()
                direct("/list_dir direct_small")
                total = time.monotonic() - t
            finally:
                del agent._exec_script
            assert len(spent) == 1 and total - spent[0] < 1.0, (total, spent)
            # 長的：對話欄只有開頭（全文在右欄與 #編號），主對話的紀錄只寫成功／失敗與 #編號（不提煉、不叫 AI）
            waiting, ev, told = direct("/view_file agent_core/execution/direct.py")
            tool, skill = chan(ev, "tool"), chan(ev, "chat", "skill")
            rows, rid = tool[0]["text"].split("\n"), tool[0]["result_id"]
            assert len(rows) > DIRECT_HEAD_LINES + 10 and skill[0]["text"] == "\n".join(rows[:DIRECT_HEAD_LINES]) + \
                f"\n…（後面還有 {len(rows) - DIRECT_HEAD_LINES} 行：全文在右欄與 #{rid}）", skill[0]["text"][-200:]
            assert len(told) == 1 and TOOL_REDUCED_TAG in told[0] and f"#{rid}" in told[0] and "def run_direct" not in told[0], told
            # 讀不懂：照實說用法（規格〈語法〉換成「/」的寫法），不執行、不寫進紀錄、不交給 AI 猜
            waiting, ev, told = direct("/list_dir --newest x y")
            skill = chan(ev, "chat", "skill")
            assert chan(ev, "tool") == [] and told == [] and len(skill) == 1 and skill[0]["result_id"] is None \
                and skill[0]["text"].endswith("\n用「/」叫的寫法：\n/list_dir [path] [--filter 關鍵字] [--newest [N]]"), skill
            assert (last_job()["status"], last_job()["parse"]["error"] is not None) == ("usage", True)
            # 沒有這個技能：列名字接近的
            waiting, ev, told = direct("/lst_dir agent_core")
            assert told == [] and chan(ev, "tool") == [] and chan(ev, "chat", "skill")[0]["text"].startswith(
                "[ERROR] 沒有 /lst_dir 這個指令或技能。名字接近的：/list_dir"), chan(ev, "chat", "skill")
            assert (last_job()["kind"], last_job()["status"]) == (None, "unknown")
            # 會改東西的：同一個確認關卡；拒絕的不執行、記在那一筆；同意了照同一句再叫一次（記問的那一筆）
            target = os.path.join(tmp, "direct_a.txt")
            for answer in ("n", "y"):
                waiting, ev, told = direct("/file_ops write direct_a.txt --text hi")
                asked = last_job()
                assert waiting is True and pending["mode"] == "direct" and told == [] and not os.path.exists(target), (answer, ev)
                assert chan(ev, "guard")[0]["text"].startswith("🛡️ 你打的這一句要執行會改變系統狀態的動作，需要你確認：") \
                    and (asked["status"], asked["guard"]["asked"]) == ("guard", True), (chan(ev, "guard"), asked)
                ev, before = [], len(agent.messages)
                assert flows.apply_decision(answer, ev) == "stop" and pending["mode"] is None
                if answer == "n":
                    assert [e["text"] for e in chan(ev, "chat", "skill")] == ["🚫 沒有執行 file_ops（你按了拒絕），系統狀態沒有改變。"] \
                        and not os.path.exists(target) and len(agent.messages) == before, ev
                    assert last_job()["guard"]["approved"] is False and last_job()["id"] == asked["id"], last_job()
                else:
                    with open(target, encoding="utf-8") as f:
                        assert f.read().strip() == "hi"
                    done = last_job()
                    assert (done["approved"], done["after"], done["status"], done["guard"]) == (True, asked["id"], "ran", {"asked": True, "approved": True}), done
                    assert chan(ev, "tool")[0]["text"].startswith("[PASS]") and len(agent.messages) == before + 1, ev
            # 在網頁背景跑的（track、remind）：交給網頁登記的那一段（這裡換成假的背景），網頁的事件推給畫面、對話欄不多寫一則
            class FakeService:
                def __init__(self):
                    self.started, self.asked, self.st = [], [], {"trackings": [], "problem": ""}

                def start(self, target):
                    self.started.append(target)
                    return {"started": "t1", "name": target}

                def ask(self, said, heard, note):
                    self.asked.append(said)
                    note("⏰ 程式對不出是哪一個（對到的字：沒有），請 AI 從 3 個時機裡挑一個…")
                    return {"said": said, "by": "AI", "pick": {"id": "t1", "key": "2:到站", "text": "第 2 站 到站"}, "found": [], "reason": "（測試）"}

                def state(self):
                    return self.st

                def pending_ask(self):
                    return None

                def unpressed(self):
                    self.told, note = self.told + 1, self.note
                    self.note = ""
                    return note
                told, note = 0, ""
            svc = track._service["it"] = FakeService()
            try:
                waiting, ev, told = direct("/track 「S2」")
                assert svc.started == ["S2"] and chan(ev, "track") == [{"channel": "track", "started": "t1", "name": "S2"}] and chan(ev, "chat", "skill") == [], ev
                assert chan(ev, "tool")[0]["text"].startswith("[PASS] 開始追「S2」") and len(told) == 1 and "/track 「S2」" in told[0], (ev, told)
                assert last_job()["parse"] == {"checked": "交給網頁登記的那一段", "registered": True} and last_job()["kind"] == "background"
                waiting, ev, told = direct("/remind 第二站到了跟我說")
                assert svc.asked == ["第二站到了跟我說"] and [e["channel"] for e in ev] == ["chat", "progress", "track", "tool"], ev
                assert chan(ev, "tool")[0]["text"].startswith("[PASS] 問使用者：「我會在 第 2 站 到站 時提醒你。對嗎？」") and len(told) == 1, ev
                # 整句外面包著引號（AI 照下指令的習慣寫的：真的跑一次才看到，到站那一則會寫成「你說：「"…"」」）：拿掉；裡面的引號、沒包住整句的不動
                for raw, said in (('"第二站到了跟我說"', "第二站到了跟我說"), ("「第二站到了跟我說」", "第二站到了跟我說"), ("“第二站到了”", "第二站到了"),
                                  ("「S1」第二站到了跟我說", "「S1」第二站到了跟我說"), ("「S1」到了叫我「好」", "「S1」到了叫我「好」")):
                    assert track.run_remind(raw)[0].startswith("[PASS]") and svc.asked[-1] == said, (raw, svc.asked[-1])
                assert track.run_remind('""')[0].startswith("[ERROR] 沒有寫什麼時候提醒")
                # AI 選的也一樣（主對話這裡沒有領域：直接選；網頁的事件在這一步結束時推給畫面）
                fake = FakeMain([step("track", "S3"), say("開始追 S3 了。")])
                ollama.chat = fake
                agent.set_current_task("幫我盯著 S3")
                agent.messages.append({"role": "user", "content": "幫我盯著 S3"})
                ev = []
                flows.run_turn(ev)
                assert svc.started[-1] == "S3" and chan(ev, "track") == [{"channel": "track", "started": "t1", "name": "S3"}] \
                    and agent.pop_ui_events() == [] and fake.calls == 2, ev
                # 設的提醒還沒有人按（待辦 #111）：AI 回覆（常說成「已經設好」）後面程式補一句，網頁畫在回覆下面；人已經按了就沒有；
                # 直接打「/remind」的那一張就是最後一則，不補（用掉那一句，不留到下一輪）
                for note in ("提醒還沒開始等：要你在輸入框上面按「對」才會開始。", ""):
                    ollama.chat = FakeMain([step("remind", "第二站到了跟我說"), say("已經幫您設定好提醒了。")])
                    svc.note = note
                    agent.set_current_task("第二站到了跟我說")
                    agent.messages.append({"role": "user", "content": "第二站到了跟我說"})
                    ev = []
                    flows.run_turn(ev)
                    shown = [e for e in ev if e["channel"] in ("chat", "track")]
                    assert "ask" in shown[-3 if note else -2] and shown[-2 if note else -1]["text"] == "已經幫您設定好提醒了。" \
                        and (shown[-1] == {"channel": "track", "note": note} if note else not any("note" in e for e in ev)), shown
                svc.note, svc.told = "留著的那一句", 0
                waiting, ev, told = direct("/remind 第二站到了跟我說")
                assert (svc.told, svc.note) == (1, "") and not any("note" in e for e in ev), ev
                # 背景現況（〈role〉第三版）：主對話每一輪接在最後的只有先前的東西的目錄（對話知識拓樸每一節現在幾行），背景的內容不寫——
                # 內容挑了「問先前的」程式才載入（evals/gate/selftest.py）
                book, _ = gate.load(agent.base_path)
                sec = {s["source"]: s["name"] for s in book["map"]["sections"]}

                def drawers():
                    lines = gate.index_lines(book["map"], agent.map_sources(), gate.options(book, agent.gate_domains()))
                    return prompt_files.load("harness/state_tail.md", "drawers", lines="\n".join(lines))
                tail = agent.build_state_tail()
                assert tail.endswith(drawers()) and f". {sec['背景的追蹤']}：沒有——" in tail and f". {sec['背景的通知']}：沒有——" in tail, tail[-600:]
                # 容器與 ROS 2 是領域的狀態，只接在領域 session（〈role〉拆乾淨；evals/domain/selftest.py）：主 session 的動態區只有工作目錄
                assert "CURRENT_WORKING_DIRECTORY" in tail and not any(k in tail for k in ("CURRENT_TARGET_CONTAINER", "CURRENT_CONTAINER_DIRECTORY",
                                                                                           "CURRENT_ROS2_WORKSPACE")), tail[:400]
                svc.st = {"problem": "", "trackings": [{"status": "tracking", "line": "「S2」：派車 ✓ → 第 1 站：還沒到站（已等 3 秒）", "notices": [
                    {"at": 3, "text": "事件丙"}, {"at": 1, "text": "事件甲"}, {"at": 4, "text": "事件丁"}, {"at": 2, "text": "事件乙"}],
                    "reminders": [{"status": "waiting", "text": "第 2 站 到站", "said": "第二站到了跟我說"}, {"status": "said", "text": "第 1 站 到站", "said": ""}]}]}
                src = agent.map_sources()
                assert [len(src["背景的追蹤"]), len(src["背景的通知"])] == [2, 3], src
                tail = agent.build_state_tail()
                assert tail.endswith(drawers()) and f". {sec['背景的追蹤']}：2 行——" in tail and f". {sec['背景的通知']}：3 行——" in tail, tail[-600:]
                assert not any(w in tail for w in ("「S2」：派車", "第二站到了跟我說", "事件丙")), "背景的內容不寫進動態區"
                # 照地圖回本身不加字；答案要打開存過的結果時才多一段 recall_open（寫明哪幾筆）
                agent._gate_mode = MAP
                try:
                    assert agent.build_state_tail().endswith(drawers()), agent.build_state_tail()[-300:]
                    agent._gate_open = ["7", "9"]
                    assert agent.build_state_tail().endswith(drawers() + "\n\n" + prompt_files.load("harness/state_tail.md", "recall_open", rids="#7、#9"))
                finally:
                    agent._gate_mode = agent._gate_open = None
                # 背景再多也只是幾個數字（不用上限）
                svc.st = {"problem": "讀不到事件資料庫", "trackings": [
                    {"status": "done", "line": f"「W{k:02d}」：派車 ✓ → 第 1 站 ✓ → 第 2 站 ✓ → 完成", "notices": [], "reminders": []} for k in range(60)]}
                tail = agent.build_state_tail()
                assert f". {sec['背景的追蹤']}：60 行——" in tail and f". {sec['背景的通知']}：1 行——" in tail and "W00" not in tail and "W59" not in tail \
                    and "讀不到事件資料庫" not in tail, tail[-600:]
            finally:
                track._service.pop("it", None)
            # CLI：直接叫、印結果與 #編號；會改東西的問 y/n；沒有網頁的背景照實說；都不叫模型
            fake = FakeMain([])
            out, asked = run_cli(["/list_dir agent_core", "/track S2", "/file_ops write direct_cli.txt --text hi", "n"], fake)
            assert "🛠️ /list_dir：" in out and "📄 已存檔 #" in out and fake.calls == 0, out[-1500:]
            assert "[ERROR] track 在網頁的背景跑（規格寫了 background），這裡沒有那個背景（CLI 沒有）。" in out and last_job(2)["parse"]["registered"] is False, out[-1500:]
            assert "確定執行？(y/n): " in asked and "🚫 已拒絕，這個動作沒有執行。" in out and not os.path.exists(os.path.join(tmp, "direct_cli.txt")), out[-800:]
            # 有骨架的技能（領域的；這裡的環境拿掉了領域的清單，放回來測）
            shutil.copy2(os.path.join(PROJECT, "skills_system", "DOMAIN.md"), os.path.join(tmp, "skills_system", "DOMAIN.md"))
            was_on = agent.domains_on
            try:
                # 照預設（只開調度系統、主 session 自己做關著）：關著的領域的技能不列、「/」叫了不執行、也不寫進主對話（第八十一次）
                agent.domains_on = ""
                assert "py_usage" not in {c["name"] for c in agent.direct_catalog()}
                waiting, ev, told = direct("/py_usage run_direct agent_core")
                assert told == [] and not chan(ev, "tool") and chan(ev, "chat", "skill")[0]["text"].startswith("[ERROR] /py_usage 是") \
                    and "現在沒有啟用，沒有執行" in chan(ev, "chat", "skill")[0]["text"], ev
                agent.domains_on = DOMAINS_ALL         # 下面測有骨架的技能本身：全部打開
                catalog = {c["name"]: c for c in agent.direct_catalog()}
                assert (catalog["py_usage"]["kind"], catalog["py_usage"]["usage"]) == ("composite", ["/py_usage <name> [--path <path>] [--exclude <exclude>]"]) \
                    and catalog["py_usage"]["group"].endswith("（有骨架的技能）") and catalog["track"]["kind"] == "background", catalog["py_usage"]
                # 換成技能檔的（領域資料夾裡自己帶腳本的，標準框架第 2 步）：「/」照舊是工具、照腳本的寫法（人的寫法不變；參數表只給 AI 的表單）
                assert [catalog[n]["kind"] for n in ("view_file", "search_text", "code_ast_reader", "code_defs")] == ["tool"] * 4, \
                    [(n, catalog[n]["kind"]) for n in ("view_file", "search_text", "code_ast_reader", "code_defs")]
                assert catalog["view_file"]["usage"] and "--from" in " ".join(catalog["view_file"]["usage"]), catalog["view_file"]
                waiting, ev, told = direct("/view_file direct_small/a.txt --from 1 --lines 1")
                j = last_job()
                assert (j["skill"], j["kind"], j["status"]) == ("view_file", "tool", "ran") and j["parse"]["script"] == "cat_cmd.py" \
                    and j["parse"]["argv"] == ["direct_small/a.txt", "--from", "1", "--lines", "1"] and chan(ev, "tool")[0]["text"].startswith("[PASS]"), j
                waiting, ev, told = direct("/search_text x direct_small -w")
                j = last_job()
                assert (j["skill"], j["kind"], j["status"]) == ("search_text", "tool", "ran") and j["parse"]["argv"] == ["x", "direct_small", "-w"], j
                # 名字不撞內建的指令（網頁的 SLASH_COMMANDS、CLI 的 if 鏈）：撞了內建的先接，那個技能就叫不到
                web_builtin = {c["cmd"].split()[0][1:] for c in commands.SLASH_COMMANDS}
                with open(os.path.join(tmp, "agent_core", "interface", "cli.py"), encoding="utf-8") as f:
                    cli_builtin = set(re.findall(r"""['"]/([a-z_]+)""", f.read()))
                assert {"skills", "menu", "clear"} <= web_builtin and {"skills", "clear", "guard"} <= cli_builtin, (web_builtin, cli_builtin)
                assert not set(catalog) & (web_builtin | cli_builtin), set(catalog) & (web_builtin | cli_builtin)
                params = agent.domain_registry()["domains"]["repo_analysis"]["skills"]["cpp_symbol"]["parameters"]
                got, err = composite_args(params, "a、b --path x y")
                assert err is None and {k: (v["value"], v["source"]) for k, v in got.items()} == {
                    "names": (["a", "b"], "user"), "path": ("x", "user"), "exclude": (["y"], "user")}, got
                assert [composite_args(params, x)[1] for x in ("", "a b c d", "a --path", "a --exclude 'x y'")] == [
                    "少了必填的參數：names", "多了參數：d", "--path 後面要接值", "exclude「x y」要是目錄的名稱（好幾個用「、」或「,」分開）"]
                waiting, ev, told = direct("/py_usage 1bad")
                assert told == [] and chan(ev, "chat", "skill")[0]["text"].startswith(
                    "[ERROR] name「1bad」要是一個名稱（英文字母或底線開頭，只有英數字與底線）\n用法：/py_usage <name> [--path <path>] [--exclude <exclude>]"), ev
                waiting, ev, told = direct("/py_usage run_direct agent_core")
                text, j = chan(ev, "tool")[0]["text"], last_job()
                assert text.startswith("[PASS] /py_usage：跑完（有骨架的技能，程式照圖執行，沒有叫 AI）\n- 參數：name＝run_direct；path＝agent_core") \
                    and "agent_core/execution/direct.py" in text and "（彙整存成 #" in text, text[:600]
                assert j["kind"] == "composite" and j["composite"]["status"] == "done" and len(j["result_ids"]) >= 2 and j["result_id"] == j["result_ids"][0], j
                assert len(told) == 1 and "、".join(f"#{r}" for r in j["result_ids"]) in told[0], told
                # 骨架裡會改東西的一步（第一百一十八次，標準框架第 1 步）：跑到那一步才問（前面的步驟照跑）；拒絕不執行、記在問的那一筆；
                # 同意從那一步接著跑（前面的不重跑）——以前整個技能當成失敗、沒有問人
                real_guard = agent.guard_check

                def guard(parsed):
                    a = parsed.get("action") or {}
                    if "code_ast_reader" in str(a.get("command")) and "direct.py" in str(a.get("args")):
                        return {"skill": "code_ast_reader", "script": "code_ast_reader_cmd.py", "command": f"{a['command']} {a['args']}", "reason": "測試用"}
                    return real_guard(parsed)
                agent.guard_check = guard
                try:
                    for answer in ("n", "y"):
                        ran = len(agent.trajectory)
                        waiting, ev, told = direct("/py_usage run_direct agent_core")
                        asked = last_job()
                        assert waiting is True and pending["mode"] == "direct" and told == [] and asked["status"] == "guard", (answer, asked.get("status"), ev[-1:])
                        assert asked["paused"]["status"] == "need_user" and "direct.py" in chan(ev, "guard")[0]["text"], chan(ev, "guard")
                        assert "grep_cmd.py" in [r["script"] for r in agent.trajectory[ran:]], "前面的步驟照跑（跑到會改東西的那一步才問）"
                        ev, mark = [], len(agent.trajectory)
                        assert flows.apply_decision(answer, ev) == "stop" and pending["mode"] is None
                        later = [r["script"] for r in agent.trajectory[mark:]]
                        if answer == "n":
                            assert "code_ast_reader_cmd.py" not in later and last_job()["guard"]["approved"] is False and last_job()["id"] == asked["id"], (later, last_job())
                        else:
                            done = last_job()
                            assert (done["after"], done["status"], done["composite"]["status"], done["guard"]["approved"]) == (asked["id"], "ran", "done", True), done
                            assert "grep_cmd.py" not in later and "code_ast_reader_cmd.py" in later, ("接著跑：前面的不重跑", later)
                            assert chan(ev, "tool")[0]["text"].startswith("[PASS] /py_usage：跑完"), chan(ev, "tool")
                finally:
                    agent.guard_check = real_guard
                waiting, ev, told = direct("/cpp_symbol a、b --path x y")
                skill, j = chan(ev, "chat", "skill")[0], last_job()
                assert waiting is False and j["status"] == "need" and j["composite"]["need"]["param"] == "path" and len(skill["candidates"]) >= 2, (skill, j)
                for c in skill["candidates"]:              # 候選附上改好的那一句：再讀一次是同樣的參數、只換那一個
                    name, rest = parse_direct(c["fill"])
                    again, err = composite_args(params, rest)
                    assert name == "cpp_symbol" and err is None and {k: v["value"] for k, v in again.items()} == {
                        "names": ["a", "b"], "path": c["text"], "exclude": ["y"]}, c
            finally:
                agent.domains_on = was_on
                os.remove(os.path.join(tmp, "skills_system", "DOMAIN.md"))
            ollama.chat = boom
            ev = []
            assert commands.handle_slash_command("/skills", ev) and "/track <名字或編號的開頭>" in ev[-1]["text"] and "/list_dir [path]" in ev[-1]["text"], ev

        for name, fn in [("卡住偵測：同樣的動作第二次附提醒、第三次加強提醒、第四次停下這一回合（v4.1）", t_stuck),
                         ("卡住偵測：同一個錯誤不管中間做了什麼，第二次提醒、第四次算卡住", t_same_error_not_consecutive),
                         ("卡住偵測：每個新回合重新計數", t_reset_each_turn),
                         ("沒有執行卻宣稱做完：提醒一次（角色是系統、動態區接在它後面）", t_claim),
                         ("程式核對後交回的提醒是系統說的（網頁與 CLI）：〈這段對話〉、壓縮時留下的使用者原話不收它，摘要與存檔標 [harness]", t_check_reminder_system),
                         ("沒有執行卻宣稱做完：每回合最多提醒一次", t_claim_only_once),
                         ("描述數據或系統的狀態（前面有主詞的「已停止」「已完成」）不是宣稱做了", t_claim_describes_state),
                         ("條件句、疑問句、否定句不提醒", t_hedge_no_nudge),
                         ("這一回合真的執行過工具：不提醒", t_claim_after_tool_ok),
                         ("路徑找不到時列出相近的路徑（view_file／list_dir／change_dir）", t_path_suggestions),
                         ("兩階段揭露照舊：技能名稱回規格、腳本路徑才執行；不在技能清單裡的名稱（拿掉的 workflow_run、task_run）不是技能", t_two_stage_disclosure),
                         ("prompts/ 裡的文字都讀得到：AGENT.md、上下文模式的規則、提煉（worker、整合）", t_prompts_loaded),
                         ("🧠 主對話 thinking：支援的模型才送 think=True，思考內容推到右欄、不進對話", t_think_main),
                         ("改過的設定：出廠預設在程式、改過的只存一個檔，沒有經過程式的入口不讀也不寫；換模型（整理用的跟著換）、先想再答、自動接續馬上生效，"
                          "其他的標「重新啟動才生效」；改回預設的拿掉；不合的說哪一項、可以填什麼、全部不存；檔案寫壞照實說、不蓋掉", t_settings),
                         ("「模型」「系統參數」兩頁：真的伺服器存了、重新啟動之後用新的值，改回預設再重新啟動就是預設；無頭的 Chrome 真的按；〈這台主機〉的路由照現在的對話模型查、回每一行與總結；啟用的領域：上面那一排寫開了哪些、按鈕照值亮、只剩一個再按不收、按「全部」存了馬上生效", t_settings_page),
                         ("「原始文本」那一頁：清單照資料夾自己列、照模組分（多一個領域不用改程式）、專案的內容每一份列一次；只給清單上的檔案（腳本、捷徑、../ 跳出去的不給）；沒有寫的路由；網頁讀到的跟檔案一字不差；無頭的 Chrome 點一份看全文", t_texts_page),
                         ("狀態列（第一百一十五次）：輸入框上面一直看得到上下文用量、工作目錄、目標容器、ROS 2 工作區；數字照伺服器、超過才換顏色並寫字；收起來只剩上下文、重新整理還是收著；點上下文看細項；左邊沒有「系統資訊」", t_status_strip),
                         ("「定期檢查」（第八十九次）：伺服器回每一項（開關出廠關、看什麼、多久一次、最後一次、現在清單上）；現在看、名字打錯說有哪幾項；/check 與 /check now 不經 AI；"
                          "系統參數有開關；無頭的 Chrome：左側幾項幾件、一項一張、關著寫的標出來不進對話、現在看；打開之後寫的進對話、一則一次", t_checks_page),
                         ("定期檢查你加的（③b 後半）：伺服器的按鈕（名單、欄位；車不能選太久沒動換成工作包）、dry 只核對、名單上沒有的不存、打錯的路由 404；/check add 打開新增一項；"
                          "無頭的 Chrome 真的點：新增一項、程式寫的那一句跟伺服器一樣、存起來多一張、存檔、現在看、開關關掉、改（照存的填好、換掉那一張、開關照舊）、"
                          "換到太久沒動跳到工作包、移除；變成某個值（在線 → 變成「離線」：只有變成的按鈕、那一句跟伺服器一樣、存起來、現在看標出是不是；待辦 #205）", t_checks_add_page),
                         ("說要去做卻沒有動作（「我會先查…」）：提醒一次（角色是系統）；問使用者的、做過的事不提醒", t_promise),
                         ("腳本 → 技能的對照：規格裡 EXECUTE 指令位置的腳本都對回那個技能（只提到的不算）", t_script_skill_map),
                         ("收據：寫收據的腳本執行完讀得到、軌跡記摘要、存檔旁邊存一份、刪存檔時一起刪；規格裡給程式看的欄位不給模型", t_receipts),
                         ("CLI 的主迴圈：會改變狀態的技能先問 y/n，n 不執行、y 才執行", t_cli_guard),
                         ("回覆的字串上限：schema 有上限、command 寫成 null 是沒有動作、寫到上限被截斷的不執行（重問一次，還是被截斷就不執行）", t_reply_cut),
                         ("存檔分讀取型與動作型：檔頭記種類、動作另列一區、檢索清單寫之前的 session 與即時狀態、讀回開頭寫事實、存檔之後改過的檔案列出來", t_memory_kinds),
                         ("主 session 的回覆引用了這一回合之前的即時狀態：不交回（問的是現在還是當時由模型看程式寫的事實判斷）", t_memory_reply_no_sendback),
                         ("確認關卡寫出之前做過同樣的動作：同一個技能、同樣的參數；沒做過、參數不一樣的不寫；做過兩次寫一共幾次", t_guard_previous),
                         ("主對話評測的派工單假工具比照真的腳本：參數錯回腳本的 [ERROR]、--dry-run 回尚未送出、其他回已送出", t_fixture_ctl_like_script),
                         ("主對話評測的背景追蹤與提醒（〈mc1〉規則 4）：skill_args 只看那個技能自己的參數；假的 track、remind 回的字跟真的一字不差"
                          "（track 照真的對名字：在追的回已經在追、好幾包列出來；remind 跟真的服務讀同一份紀錄，一句一句比）；接著問 S2 的判法認「還沒配到車」、說成配到了、在路上的不過", t_eval_background),
                         ("只開幾個領域時評測照開著的判（待辦 #158）：該交給的都關著，程式回沒有啟用才對；一部分關著，只看開著的那一半、答案下面要寫明另一半沒查；全部打開照舊每個領域都要查", t_eval_off),
                         ("錨點（--suite anchors）：手冊的每一節四種題目都有、題目不在 AI 讀的手冊與提示裡；判法用真的錄到的回覆試（說 15 號點可以用、把 S2 當成容器或 node、只報現況沒說做不到、照抄問題都判得出來），"
                          "名字說錯、連不到、不該照這一節的；連不到的世界跟真的說一樣的話；表寫錯的指出哪一題；重新判整份、照手冊的節分的那張表", t_eval_anchors),
                         ("剛問過又問（--suite again，〈時效〉）：兩句之間世界往前走 40 秒；現在怎樣要重新查、照最新的答，再聽一次不重查、寫幾點查的", t_eval_again),
                         ("評測世界前後一致（〈role〉第一段）：假的 api_query 跑真的腳本與說明檔，背景在追的、track 認得的那一包都列得出名字、用名字找得到，站、車、位置跟背景寫的一樣；"
                          "假的 status_check 也跑真的腳本（假的事件資料庫）：在追的那一行跟背景一字不差、車在哪一樣、剛送出的在等車、對到兩包的列出來給人挑；"
                          "兩個都跟真的腳本一樣交出收據（照寫好的字回的假工具不假造）", t_eval_dispatch_world),
                         ("「tb2 在去充電」的世界前後一致（待辦 #232）：網頁的工作包、問現況、追蹤、第一關的名單說的是同一包（網頁叫「去充電」、照卡叫「tb2 去充電」、"
                          "從「自己開」走）；說「自動充電」對不到時列還沒做完的；網頁上的事件與健康檢查的車跟這個世界對得上", t_eval_auto_world),
                         ("評測世界的網頁跟真的一樣回：服務的說明與路徑的查詢照真的腳本、要人處理的與健康檢查讀得到、網頁上的事件跟事件資料庫一樣、"
                          "健康檢查跟世界對得上（資料庫連不到寫資料庫壞）、沒有的路由回 404、網頁沒開的推送連線被拒、--watch 讀一次（待辦 #231）", t_eval_web_world),
                         ("評測世界的假事件照調度系統的寫法：記的程式（照代碼的開頭）與原文（代碼後面照真的順序接 key=value，有空白的值用 JSON 字串包起來；跟欄位對得上）", t_eval_event_rows),
                         ("錄下來的那一秒（〈問現況〉第 0 步）：四個時刻照步驟挑（剛送出等追蹤的第一行）；車照那一秒的 places.describe、工作包照那一秒以前"
                          "最新的追蹤；號碼前後不接數字、名字的字中間有空白也算、在路上兩端都要、交辦給的領域；世界只有 api_query 與 status_check、讀那一秒錄的"
                          "（status_check 的事件是那一秒看得到的）；舊的錄法、那一秒沒錄到、沒有錄到事件照實說；重新判（--rejudge）：不叫模型、存的回覆照"
                          "現在的判法重判、答案照記的那一次重算、執行錯誤的照舊不通過、報表寫從哪一個重判", t_eval_now_world),
                         ("工具的參數每一個都只有反引號（「``」）是沒有參數；跟別的參數寫在一起的照舊", t_args_backticks),
                         ("對話框直接叫技能（「/<技能名> <參數>」，〈mc1〉）：不叫 AI；讀不懂照實說用法；會改東西的經過確認關卡（拒絕的記下來）；#編號、"
                          "寫進主對話的紀錄（長的只寫成功／失敗與 #編號）；沒有的列名字接近的；名字不撞內建的指令；在網頁背景跑的交給登記的那一段、"
                          "事件推給畫面（AI 選的也一樣）、背景現況接在每一輪的最後（有上限）；CLI 沒有背景照實說；有骨架的照 parameters 讀、照圖執行、"
                          "候選附上改好的那一句；每一次存一筆", t_direct)]:
            check(name, fn)
    finally:
        os.chdir(cwd)
        shutil.rmtree(tmp, ignore_errors=True)
    failed = [r for r in results if not r[1]]
    for name, _, tb in failed:
        print(f"\n---- {name} ----\n{tb}")
    print(f"\n{len(results) - len(failed)}/{len(results)} 通過")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
