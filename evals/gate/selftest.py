"""第一關的離線自我測試（agent_core/gate.py、skills_system/conversation.md、prompts/harness/gate.md；框架討論紀錄第 5 節〈role〉第一步，
規則 1 寫在動手之前）：假的 ollama.chat 照劇本回答，幾秒鐘跑完、不需要 Ollama。

    python3 evals/gate/selftest.py

- 對話手冊寫錯的指出哪一節（少了做法、做法看不懂、關看不懂、程式認得的節少了或改名、交辦或列按鈕不是剛好一節、對與不對重複、行的寫法、開頭的欄位）；
  手冊有問題時這一句照「直接回」做：不叫第一關的 AI、通知寫明哪一節、主模型這一輪的回覆格式只有 null。
- 清單照手冊與領域的清單列：加一個假的領域只有清單多一行（那個領域開頭那一句），手冊、提示、程式都不用改；手冊、第一關的提示與程式不寫
  任何領域的名稱或說法。
- 在等「對嗎？」時打的對／不對：程式照做、不叫 AI、不進對話、不算新的一句；打了別的照第一關判（非預期〈在等「對嗎？」時說了別的〉），
  那一張「對嗎？」寫在第一關與主模型看到的現況裡。
- 對不到（不是 JSON、編號不在清單上）：再問一次；還是不行列按鈕（清單上「列按鈕」那一種以外的都列）。
- 好幾個都像：兩種的做法不一樣只列那兩種；做法一樣（兩個領域）照那個做法。
- 不清楚：列按鈕、這一句先不進對話；按了照那一種做（網頁 /api/gate、CLI 打編號，直接 Enter 不挑）；按的不是等著的那一題照實說。
- 交辦：程式照原話組交辦單（要做什麼＝原話、每一句一項；網頁附圖時要做什麼後面接著附圖的分析，領域 session 才看得到），主模型不寫第一次的交辦；
  報告回來主模型照報告回答，這時回覆的格式才有交辦。
- 直接回：主模型這一輪的回覆格式只有 null；照地圖回：背景現況後面多一句「照這幾行回答」，別的做法沒有；第一關看得到對話的地圖
  （背景的每一行、最近存過的結果）。
- 每一句存一筆（logs/gate_jobs/<編號>/）：原話、對話的地圖、清單、AI 挑的與為什麼、程式決定的、人按了什麼、手冊與提示的版本、模型；
  calls.jsonl 是叫 AI 的每一次。
- 真模型量測（run.py）本身：假的 AI 照答案挑，每一句都對、程式照做的那一句不叫 AI；判分（做法、第一個挑的領域、「對嗎？」照做或留著）。
每一個情境都在臨時目錄複製一份專案，不碰正式的 logs/。"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
COPY = ["agent_core", "skills_system", "prompts", "web_app", "vision"]


class FakeChat:
    """假的 ollama.chat：照 format 分角色——第一關（gate：pick 是編號的清單）、主 session（action）、領域 session（state，或參數表單）、
    其他（提煉與摘要）——各自依序取劇本（一則可以是函式：看對話決定回什麼；"RAW:" 開頭的字串原樣回）。劇本用完：第一關回不是 JSON 的、
    主 session 回「好的。」、領域 session 回報每一項都查不到。"""

    def __init__(self, gate=(), main=(), session=()):
        self.q = {"gate": list(gate), "main": list(main), "session": list(session)}
        self.calls = []

    def __call__(self, model=None, messages=None, format=None, **kw):
        props = (format or {}).get("properties", {}) if isinstance(format, dict) else {}
        form = set(props) in ({"thought", "params"}, {"thought", "args"})
        role = ("gate" if (props.get("pick") or {}).get("type") == "array" else "main" if "action" in props
                else "session" if "state" in props or form else "other")
        self.calls.append({"role": role, "format": format, "messages": messages})
        q = self.q.get(role)
        if q:
            item = q.pop(0)
            data = item(messages) if callable(item) else item
        elif role == "gate":
            data = "RAW:（劇本沒寫）"
        elif role == "main":
            data = say("好的。")
        elif role == "session":
            items = props["answers"]["items"]["properties"]["item"]["enum"] if "answers" in props else []
            data = {"thought": "（測試）", "state": "report", "domains": [], "skill": "",
                    "answers": [{"item": k, "status": "not_found", "text": "（測試）沒有查到", "refs": []} for k in items], "reply": "查不到"}
        else:
            data = {"answer": "（摘要）", "facts": [], "errors": [], "not_covered": "無", "suggested_questions": [], "index_hint": "（摘要）",
                    "related_records": [], "overview": "（摘要）", "key_progress": [], "results_and_errors": [], "user_preferences": [],
                    "open_items": [], "relevant": False, "summary": "（摘要）"}
        content = data[4:] if isinstance(data, str) and data.startswith("RAW:") else json.dumps(data, ensure_ascii=False)
        return {"message": {"content": content}, "prompt_eval_count": 100, "eval_count": 20}

    def roles(self):
        return [c["role"] for c in self.calls]

    def first(self, role):
        return next(c for c in self.calls if c["role"] == role)


def say(reply):
    return {"thought": "回覆", "reply": reply, "action": None}


def make_env():
    tmp = tempfile.mkdtemp(prefix="gate_selftest_")
    for item in COPY:
        src = os.path.join(PROJECT, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(tmp, item), ignore=shutil.ignore_patterns("__pycache__"))
    return tmp


def main():
    tmp = make_env()
    os.environ["AGENT_PERF_LOG"] = "0"
    sys.path.insert(0, tmp)
    sys.path.append(PROJECT)                  # evals/browser.py（無頭的 Chrome）從專案讀
    cwd = os.getcwd()
    os.chdir(tmp)
    results = []
    try:
        import ollama
        ollama.list = lambda: {"models": []}
        from agent_core import composite, gate, knowledge, prompt_files
        from web_app import flows
        from web_app.state import agent, state
        agent.current_cwd = tmp
        state["auto_mode"] = True
        handbook = os.path.join(tmp, "skills_system", "conversation.md")
        with open(handbook, encoding="utf-8") as f:
            good = f.read()

        def opts():
            book, _ = gate.load(agent.base_path)
            return gate.options(book, agent.gate_domains())

        def opt(action=None, domain=None, n=0):
            return [o for o in opts() if (action is None or o["action"] == action) and (domain is None or o["domain"] == domain)][n]

        def pick(*rows):
            return {"reason": "（測試）", "pick": [o["id"] for o in rows]}

        def job_of(decision):
            return agent.gate_store().load(decision["job"])

        def actions(call):
            return call["format"]["properties"]["action"]["anyOf"]

        def check(name, fn):
            try:
                fn()
                results.append((name, True, ""))
                print(f"✅ {name}")
            except Exception:   # noqa: BLE001
                results.append((name, False, traceback.format_exc()))
                print(f"❌ {name}")

        # ------------------------------------------------------------ 對話手冊
        def t_handbook():
            book, problems = gate.parse(good)
            assert problems == [] and sorted(k["action"] for k in book["kinds"]) == sorted(gate.ACTIONS), (problems, book["kinds"])
            assert book["yes"] and book["no"] and book["version"] == knowledge.front(good)[0]["version"]
            first = next(k for k in book["kinds"] if k["action"] == gate.DIRECT)["name"]       # 照手冊讀：直接回的那一節
            sec = good.split(f"## {first}\n")[1].split("\n## ")[0]
            yes_line = next(ln for ln in good.split("\n") if ln.startswith("- 對："))
            no_line = next(ln for ln in good.split("\n") if ln.startswith("- 不對："))
            ex_line = next(ln for ln in sec.split("\n") if ln.startswith("- 例："))
            broken = [
                (good.replace(sec, sec.replace(f"- 做法：{gate.DIRECT}", "")), f"〈{first}〉：少了 做法"),
                (good.replace(sec, sec.replace(f"- 做法：{gate.DIRECT}", "- 做法：馬上回")), f"〈{first}〉：做法「馬上回」看不懂"),
                (good.replace(sec, sec.replace(f"- 關：{gate.FIRST}", "- 關：第二關")), f"〈{first}〉：關要寫"),
                (good.replace(f"## {gate.UNMATCHED}\n", "## 對不上\n"), f"少了〈{gate.UNMATCHED}〉"),
                (good.replace(f"## {gate.UNMATCHED}\n", "## 對不上\n"), "〈對不上〉：非預期的節只有程式認得的那幾個"),
                (good.replace(f"- 做法：{gate.BUTTONS}", f"- 做法：{gate.TASK}"), f"做法是「{gate.TASK}」的要剛好一節（現在 2 節"),
                (good.replace(f"- 做法：{gate.BUTTONS}", f"- 做法：{gate.TASK}"), f"做法是「{gate.BUTTONS}」的要剛好一節（現在 0 節）"),
                (good.replace(no_line, no_line + "、" + yes_line.split("：")[1].split("、")[0]), f"〈{gate.CONFIRM}〉：「"),
                (good.replace(sec, sec.replace(ex_line, ex_line.replace("- 例：", "- 例 "))), f"〈{first}〉：「{ex_line.replace('- 例：', '- 例 ')}」看不懂"),
                (good.replace("type: Conversation", "type: Handbook"), "開頭的 type 要是 Conversation"),
                (good.replace(next(ln for ln in good.split("\n") if ln.startswith("description:")) + "\n", ""), "開頭少了 description"),
            ]
            for text, want in broken:
                assert text != good, want
                _, problems = gate.parse(text, "conversation.md")
                assert any(want in p for p in problems), (want, problems)
            # 手冊有問題：照「直接回」做，不叫第一關的 AI；通知寫明哪一節；主模型這一輪不能用技能
            with open(handbook, "w", encoding="utf-8") as f:
                f.write(broken[0][0])
            try:
                fake = FakeChat(main=[say("你好！")])
                ollama.chat = fake
                events = []
                flows.gate_turn("你好", None, events)
                assert fake.roles() == ["main"], fake.roles()
                assert actions(fake.first("main")) == [{"type": "null"}], actions(fake.first("main"))
                notes = [e["text"] for e in events if e["channel"] == "system" and "對話手冊" in e["text"]]
                assert len(notes) == 1 and f"〈{first}〉：少了 做法" in notes[0], notes
                assert job_of({"job": agent.gate_store().ids()[-1]})["decision"]["case"] == "手冊有問題"
            finally:
                with open(handbook, "w", encoding="utf-8") as f:
                    f.write(good)

        # ------------------------------------------------------------ 清單
        def t_list():
            before = [{k: o[k] for k in ("kind", "action", "domain", "label", "text")} for o in opts()]
            reg = agent.domain_registry()
            assert len([o for o in before if o["action"] == gate.TASK]) == len(reg["domains"]) > 0, before
            texts = {}
            for rel in ("skills_system/conversation.md", "prompts/harness/gate.md", "agent_core/gate.py"):
                with open(os.path.join(tmp, rel), encoding="utf-8") as f:
                    texts[rel] = f.read()
            for name, d in reg["domains"].items():
                for word in (name, composite.domain_label(d)):
                    hits = [rel for rel, t in texts.items() if word in t]
                    assert not hits, (f"手冊、第一關的提示與程式不寫領域的名稱或說法：{word}", hits)
            fake_dir = os.path.join(tmp, "skills_system", "zz_fake")
            domain_md = os.path.join(tmp, "skills_system", "DOMAIN.md")
            with open(domain_md, encoding="utf-8") as f:
                orig = f.read()
            last = [ln for ln in orig.split("## 共用的工具")[0].split("\n") if ln.startswith("- [")][-1]
            os.makedirs(fake_dir)
            with open(os.path.join(fake_dir, "SKILLS.md"), "w", encoding="utf-8") as f:
                f.write("# zz_fake：假的倉儲\n\n假的倉儲的庫存與出貨（唯讀）。\n不包含：別的。\n\n## 工具\n- [image_inspect](../tools/image_inspect.md)\n")
            with open(domain_md, "w", encoding="utf-8") as f:
                f.write(orig.replace(last + "\n", last + "\n- [zz_fake](zz_fake/SKILLS.md)\n"))
            try:
                reg2 = agent.domain_registry()
                assert "zz_fake" in reg2["domains"] and not reg2["problems"], reg2["problems"]
                after = [{k: o[k] for k in ("kind", "action", "domain", "label", "text")} for o in opts()]
                added = [o for o in after if o not in before]
                assert len(added) == 1 and added[0]["domain"] == "zz_fake" and added[0]["label"].endswith("：假的倉儲") \
                    and added[0]["text"].endswith("——假的倉儲的庫存與出貨（唯讀）。") and [o for o in after if o not in added] == before, added
                fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT))], main=[say("你好！")])
                ollama.chat = fake
                flows.gate_turn("你好", None, [])
                listed = fake.first("gate")["messages"][1]["content"]
                assert f"{opt(domain='zz_fake')['id']}. {added[0]['text']}" in listed, listed
            finally:
                with open(domain_md, "w", encoding="utf-8") as f:
                    f.write(orig)
                shutil.rmtree(fake_dir)
            assert "zz_fake" not in agent.domain_registry()["domains"]

        # ------------------------------------------------------------ 在等「對嗎？」
        def t_confirm():
            answered = []
            saved = {k: agent.__dict__.get(k) for k in ("pending_confirm", "answer_confirm")}
            ask = "我會在 第 2 站 到站 時提醒你。對嗎？"
            agent.pending_confirm = lambda: {"ask": "a1", "text": ask}
            agent.answer_confirm = lambda a, yes: answered.append((a, yes)) or {
                "text": "好。", "events": [{"channel": "track", "answered": {"ask": a, "yes": yes}}]}
            try:
                fake = FakeChat()
                ollama.chat = fake
                book, _ = gate.load(agent.base_path)
                n, task = len(agent.messages), agent.current_task
                for said, yes in ((book["yes"][0], True), (f" {book['yes'][-1]}！", True), (book["no"][0] + "。", False), (book["no"][-1], False)):
                    events = []
                    assert flows.gate_turn(said, None, events) is False
                    assert answered[-1] == ("a1", yes) and fake.calls == [] and len(agent.messages) == n and agent.current_task == task, \
                        (said, answered, fake.roles(), agent.current_task)
                    assert events[0]["channel"] == "progress" and "沒有叫 AI" in events[0]["text"] \
                        and events[1] == {"channel": "track", "answered": {"ask": "a1", "yes": yes}}, events
                job = agent.gate_store().load(agent.gate_store().ids()[-1])
                assert job["decision"]["action"] == gate.PROGRAM and job["decision"]["case"] == gate.CONFIRM and job["answer"] == "不對" \
                    and job["confirm"]["ask"] == "a1" and "calls" not in job, job
                # 說了別的：照第一關判，那一張「對嗎？」寫在第一關與主模型看到的現況
                fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP))], main=[say("在等第 2 站到站。")])
                ollama.chat = fake
                said = "現在在等什麼？"
                decision = agent.start_turn(said)
                flows.run_turn([])
                assert len(answered) == 4 and decision["action"] == gate.MAP and decision["case"] == gate.OTHER, (answered, decision)
                line = prompt_files.load("harness/gate.md", "state_confirm", text=ask)
                assert line in fake.first("gate")["messages"][1]["content"] and line in fake.first("main")["messages"][-1]["content"]
                assert agent.current_task == said and any(m["role"] == "user" and m["content"] == said for m in agent.messages[-3:])
            finally:
                for k, v in saved.items():
                    if v is None:
                        agent.__dict__.pop(k, None)
                    else:
                        setattr(agent, k, v)
            fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT))])          # 沒有在等的「對嗎？」：「對」照第一關判
            ollama.chat = fake
            assert agent.start_turn(book["yes"][0])["action"] == gate.DIRECT and fake.roles() == ["gate"]

        # ------------------------------------------------------------ 非預期
        def t_unmatched():
            bad = str(len(opts()) + 1)
            fake = FakeChat(gate=["RAW:不是 JSON", {"reason": "（測試）", "pick": [bad]}])
            ollama.chat = fake
            n = len(agent.messages)
            events = []
            assert flows.gate_turn("嗯", None, events) is False
            rest = [o["id"] for o in opts() if o["action"] != gate.BUTTONS]
            box = [e for e in events if e["channel"] == "gate"]
            assert fake.roles() == ["gate", "gate"] and len(agent.messages) == n, fake.roles()
            assert len(box) == 1 and [b["id"] for b in box[0]["buttons"]] == rest and box[0]["text"].startswith("AI 沒有挑出"), box
            again = fake.calls[1]["messages"]
            assert again[-2] == {"role": "assistant", "content": "不是 JSON"} and again[-1]["content"].startswith("上一次回的不能用"), again[-2:]
            job = job_of(box[0])
            assert job["decision"]["case"] == gate.UNMATCHED and job["ai"]["pick"] == [] and job["ai"]["error"], job["ai"]
            fake = FakeChat(gate=["RAW:{}", lambda m: pick(opt(gate.DIRECT))], main=[say("嗯？")])     # 第二次對得到：照那一種做
            ollama.chat = fake
            decision = agent.start_turn("嗯")
            assert decision["action"] == gate.DIRECT and decision["case"] is None and fake.roles() == ["gate", "gate"], (decision, fake.roles())
            flows.run_turn([])

        def t_several():
            fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), opt(gate.OWN))])
            ollama.chat = fake
            events = []
            flows.gate_turn("看一下", None, events)
            box = [e for e in events if e["channel"] == "gate"]
            assert len(box) == 1 and [b["id"] for b in box[0]["buttons"]] == [opt(gate.DIRECT)["id"], opt(gate.OWN)["id"]] \
                and box[0]["text"].startswith("這兩種都像"), box
            assert job_of(box[0])["decision"]["case"] == gate.SEVERAL
            fake = FakeChat(gate=[lambda m: pick(opt(gate.OWN), opt(gate.BUTTONS))])      # 一種是「列按鈕」：只列能做的那一種
            ollama.chat = fake
            d = agent.start_turn("看一下")
            assert d["action"] == gate.BUTTONS and [b["id"] for b in d["buttons"]] == [opt(gate.OWN)["id"]], d
            fake = FakeChat(gate=[lambda m: pick(opt(gate.TASK, n=0), opt(gate.TASK, n=1))])  # 兩個領域：做法一樣，照交辦做
            ollama.chat = fake
            d = agent.start_turn("看一下")
            assert d["action"] == gate.TASK and d["domain"] == opt(gate.TASK, n=0)["domain"] and agent._program_reply, d
            agent.set_current_task("（清掉）")

        # ------------------------------------------------------------ 不清楚：列按鈕，按了照那一種做
        def t_buttons():
            from http.server import ThreadingHTTPServer
            from web_app import server
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{httpd.server_address[1]}"

            def call(p, body):
                req = urllib.request.Request(url + p, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    return [m["event"] for m in map(json.loads, filter(str.strip, r.read().decode("utf-8").splitlines())) if m.get("type") == "event"]
            try:
                said = "幫我處理一下"
                fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("這個資料夾有這些。")])
                ollama.chat = fake
                n = len(agent.messages)
                got = call("/api/send", {"message": said})
                box = [e for e in got if e["channel"] == "gate"]
                rest = [o["id"] for o in opts() if o["action"] != gate.BUTTONS]
                assert len(box) == 1 and [b["id"] for b in box[0]["buttons"]] == rest and box[0]["text"].startswith("看不出要做什麼"), got
                assert fake.roles() == ["gate"] and len(agent.messages) == n, (fake.roles(), agent.messages[n:])
                own = opt(gate.OWN)
                got = call("/api/gate", {"job": box[0]["job"], "id": own["id"]})
                assert fake.roles() == ["gate", "main"] and agent.messages[n] == {"role": "user", "content": said}, (fake.roles(), agent.messages[n:])
                assert [e["text"] for e in got if e["channel"] == "chat" and e.get("role") == "assistant"] == ["這個資料夾有這些。"], got
                assert any(e["channel"] == "progress" and f"你按了「{own['label']}」→ {gate.OWN}" in e["text"] for e in got), got
                job = job_of(box[0])
                assert [p["id"] for p in job["pressed"]] == [own["id"]] and job["pressed"][0]["text"] == own["label"], job["pressed"]
                got = call("/api/gate", {"job": box[0]["job"], "id": own["id"]})      # 同一題再按：已經過了
                assert [e["text"] for e in got if e["channel"] == "system"] == ["那一題已經過了（之後又說了別的），按鈕不再有用；要的話再說一次。"] \
                    and fake.roles() == ["gate", "main"], got
                # 網頁本身（無頭的 Chrome，evals/browser.py；這台沒有 Chrome 就略過）：打一句、列成按鈕（字是程式寫的）、點了照那一種做、按鈕收起來；
                # 打字回了「對嗎？」（answerAsk）：不對只剩其他的時機、對就關掉那一排
                from evals import browser
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_buttons 的網頁本身那一段略過）")
                else:
                    page = browser.Page(chrome, os.path.join(tmp, "browser"))
                    cands = "[...chatLog.querySelectorAll('.skill-cands button')].map(b => b.textContent)"
                    replies = "[...chatLog.querySelectorAll('.entry.assistant')].map(e => e.children[1].textContent)"
                    try:
                        page.go(url, ready="typeof sendMessage === 'function'")
                        fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("網頁上照那一種做了。")])
                        ollama.chat = fake
                        page.js("msgBox.value = '幫我處理一下'; sendMessage(); 1")
                        labels = page.until(f"{cands}.length && {cands}", what="第一關列成按鈕")
                        rest = [o for o in opts() if o["action"] != gate.BUTTONS]
                        assert labels == [o["label"] for o in rest] and fake.roles() == ["gate"], (labels, fake.roles())
                        page.js(f"[...chatLog.querySelectorAll('.skill-cands button')][{[o['id'] for o in rest].index(own['id'])}].click(); 1")
                        got = page.until(f"{replies}.includes('網頁上照那一種做了。') && {replies}", what="點了照那一種做")
                        assert page.js(f"{cands}.length") == 0 and fake.roles() == ["gate", "main"], (got, fake.roles())
                        bar = "[remindBar.classList.contains('show'), [...document.querySelectorAll('#remind-opts button')].map(b => b.textContent)]"
                        page.js("renderEvents([{channel: 'track', answered: {ask: 'a1', yes: false, text: '⏰ 好，不設這個時機。', "
                                "others: [{id: 't1', key: 'k2', text: '第 2 站 到站'}], more: 0}}]); 1")
                        assert page.js(bar) == [True, ["第 2 站 到站"]], page.js(bar)
                        page.js("renderEvents([{channel: 'track', answered: {ask: 'a1', yes: true, text: '⏰ 好。'}}]); 1")
                        assert page.js(bar) == [False, ["第 2 站 到站"]] and "⏰ 好。" in page.js("chatLog.innerText"), page.js(bar)
                    finally:
                        page.close()
            finally:
                httpd.shutdown()
            # CLI：列出來打編號；直接 Enter 不挑、這一句不進對話
            import builtins
            import contextlib
            import io
            from agent_core import cli
            for typed, mains in ((opt(gate.OWN)["id"], 1), ("", 0)):
                lines, asked = ["幫我處理一下", typed], []

                def fake_input(prompt=""):
                    asked.append(prompt)
                    if not lines:
                        raise KeyboardInterrupt
                    return lines.pop(0)
                fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("好，我來看。")])
                ollama.chat = fake
                real, buf = builtins.input, io.StringIO()
                builtins.input = fake_input
                try:
                    with contextlib.redirect_stdout(buf):
                        cli.main()
                finally:
                    builtins.input = real
                out = buf.getvalue()
                assert asked.count("編號（直接 Enter＝不挑）: ") == 1 and "是哪一種？" in out, (asked, out[-800:])
                assert fake.roles().count("main") == mains and ("好，我來看。" in out) == bool(mains), (typed, fake.roles(), out[-800:])

        # ------------------------------------------------------------ 交辦：程式照原話組交辦單
        def t_task():
            said = "pkg 裡的 alpha 定義在哪？  誰呼叫它？"
            row = opt(gate.TASK, domain="repo_analysis")
            fake = FakeChat(gate=[lambda m: pick(row)],
                            session=[{"thought": "（測試）", "state": "domains", "domains": ["repo_analysis"], "skill": "", "answers": [], "reply": "選領域"}],
                            main=[{"thought": "依報告回答", "reply": "兩項都沒有查到。", "action": None,
                                   "answers": [{"item": k, "status": "not_found", "text": "沒有查到", "refs": []} for k in (1, 2)]}])
            ollama.chat = fake
            events = []
            flows.gate_turn(said, None, events)
            roles = fake.roles()
            assert roles[0] == "gate" and "session" in roles and "main" in roles and roles.index("main") > max(i for i, r in enumerate(roles) if r == "session"), roles
            program = json.loads(next(m["content"] for m in agent.messages if m["role"] == "assistant" and '"task"' in m["content"] and composite._norm(said) in m["content"]))
            assert program["action"]["task"] == {"goal": composite._norm(said), "background": [], "constraints": [],
                                                 "items": [{"quote": "pkg 裡的 alpha 定義在哪？"}, {"quote": "誰呼叫它？"}]}, program
            entry = agent._domain_turn["tasks"][0]
            assert entry["goal"] == composite._norm(said) and entry["items"] == ["pkg 裡的 alpha 定義在哪？", "誰呼叫它？"], entry
            assert any("task" in (a.get("properties") or {}) for a in actions(fake.first("main"))), "程式交辦過、報告回來了：主模型可以再交辦"
            assert any(e["channel"] == "progress" and f"→ {gate.TASK}" in e["text"] for e in events), events
            assert not [e for e in events if e["channel"] == "system" and "[ERROR]" in e["text"]], events
            # 附圖：要做什麼後面接著附圖的分析（領域 session 才看得到圖上寫什麼）；項目照舊只有原話
            said = "這個錯誤是哪裡印的？"
            seen = "[vision result]\n【系統影像分析】（測試）\n文字：E_TEST_TIMEOUT at step 3"
            fake = FakeChat(gate=[lambda m: pick(row)],
                            session=[{"thought": "（測試）", "state": "domains", "domains": ["repo_analysis"], "skill": "", "answers": [], "reply": "選領域"}],
                            main=[{"thought": "依報告回答", "reply": "沒有查到。", "action": None,
                                   "answers": [{"item": 1, "status": "not_found", "text": "沒有查到", "refs": []}]}])
            ollama.chat = fake
            flows.gate_turn(said, f"{said}\n\n{seen}", [])
            entry = agent._domain_turn["tasks"][0]
            assert entry["goal"] == composite._norm(f"{said}\n\n{seen}") and entry["items"] == [said], entry     # 交辦的解析把空白壓成一個
            assert "E_TEST_TIMEOUT at step 3" in fake.first("session")["messages"][-1]["content"], "領域 session 看得到附圖的分析"
            assert any(m["role"] == "user" and m["content"] == f"{said}\n\n{seen}" for m in agent.messages), "主 session 收到的那一則照舊（原話＋附圖的分析）"

        # ------------------------------------------------------------ 直接回、照地圖回、自己做
        def t_modes():
            agent.run_tool({"thought": "", "reply": "", "action": {"command": "scripts/ls_cmd.py", "args": "agent_core"}})
            rid = agent.last_result_id
            agent._append_tool_use_index(rid, agent.last_result_file, "（測試）列出 agent_core")   # 長的結果提煉完才寫這一行（tool_summary）
            saved = agent.__dict__.get("background_status")
            agent.background_status = lambda: ["- 在追：「S2」：派車 ✓ → 第 1 站…"]
            sentence = prompt_files.load("harness/state_tail.md", "background_answer")
            try:
                seen = {}
                for action in (gate.DIRECT, gate.MAP, gate.OWN):
                    fake = FakeChat(gate=[lambda m, a=action: pick(opt(a))], main=[say("好。")])
                    ollama.chat = fake
                    flows.gate_turn("現在在追哪一個？", None, [])
                    seen[action] = (actions(fake.first("main")), fake.first("main")["messages"][-1]["content"], fake.first("gate")["messages"][1]["content"])
                assert seen[gate.DIRECT][0] == [{"type": "null"}], seen[gate.DIRECT][0]
                for action in (gate.MAP, gate.OWN):
                    kinds = [a.get("properties", {}) for a in seen[action][0]]
                    assert any("command" in p for p in kinds) and not any("task" in p for p in kinds), (action, kinds)
                assert sentence in seen[gate.MAP][1] and sentence not in seen[gate.OWN][1] and sentence not in seen[gate.DIRECT][1]
                listed = seen[gate.OWN][2]
                assert "- 在追：「S2」：派車 ✓ → 第 1 站…" in listed and f"- 存過的結果 #{rid}（" in listed and "（測試）列出 agent_core" in listed, listed
            finally:
                if saved is None:
                    agent.__dict__.pop("background_status", None)
                else:
                    agent.background_status = saved

        # ------------------------------------------------------------ 每一句存一筆
        def t_log():
            fake = FakeChat(gate=["RAW:不對", lambda m: pick(opt(gate.DIRECT))], main=[say("你好！")])
            ollama.chat = fake
            decision = agent.start_turn("你好")
            flows.run_turn([])
            job = job_of(decision)
            store = agent.gate_store()
            with open(os.path.join(tmp, "prompts", "harness", "gate.md"), encoding="utf-8") as f:
                prompt = hashlib.sha1(f.read().encode("utf-8")).hexdigest()[:12]
            assert job["said"] == "你好" and job["model"] == agent.model and job["versions"] == {"handbook": knowledge.front(good)[0]["version"], "prompt": prompt}, job
            assert [o["id"] for o in job["options"]] == [o["id"] for o in opts()] and set(job["options"][0]) == {"id", "kind", "action", "domain", "label", "text"}
            assert job["ai"]["pick"] == [opt(gate.DIRECT)["id"]] and job["ai"]["reason"] == "（測試）" and job["ai"]["error"] is None and job["ai"]["ms"] >= 0
            assert {k: job["decision"][k] for k in ("action", "case", "kind")} == {"action": gate.DIRECT, "case": None, "kind": opt(gate.DIRECT)["kind"]}, job["decision"]
            assert isinstance(job["state"], list) and job["pressed"] == [], job
            with open(store.path(decision["job"], "calls.jsonl"), encoding="utf-8") as f:
                calls = [json.loads(x) for x in f]
            assert [c["raw"] for c in calls] == ["不對", json.dumps(pick(opt(gate.DIRECT)), ensure_ascii=False)] and calls[0]["error"] and calls[1]["error"] is None
            assert all(c["role"] == "gate" and c["model"] == agent.model and c["system"] and "人說的話：你好" in c["user"] for c in calls[:1]), calls

        # ------------------------------------------------------------ 真模型量測（evals/gate/run.py）本身
        def t_run():
            out = os.path.join(tmp, "run_fake")
            env = dict(os.environ, OLLAMA_HOST="127.0.0.1:9", AGENT_PERF_LOG="0")
            proc = subprocess.run([sys.executable, "-B", os.path.join(HERE, "run.py"), "--fake", "--runs", "1", "--out", out],
                                  capture_output=True, text=True, timeout=300, env=env)
            assert proc.returncode == 0, (proc.stdout[-1500:], proc.stderr[-1500:])
            with open(os.path.join(out, "runs.jsonl"), encoding="utf-8") as f:
                rows = [json.loads(x) for x in f]
            assert rows and all(r["ok"] for r in rows) and all(r["ai_calls"] == (0 if r["want"] == gate.PROGRAM else 1) for r in rows), rows
            assert len(os.listdir(os.path.join(out, "jobs", "fake"))) == len(rows)
            check = ("import sys; sys.path.insert(0, sys.argv[1]); import run\n"
                     "w = {'action': '交辦', 'domain': 'rmf_dispatch'}\n"
                     "assert run.judge(w, {'action': '交辦', 'domain': 'robotics_infra'}, [], 1) == (False, '第一個挑的領域是 robotics_infra')\n"
                     "assert run.judge(w, {'action': '列按鈕', 'domain': None}, [], 1) == (False, '做法是 列按鈕；第一個挑的領域是 —')\n"
                     "assert run.judge({**w, 'keep_confirm': True}, {'action': '交辦', 'domain': 'rmf_dispatch'}, [('c1', True)], 1)[0] is False\n"
                     "assert run.judge({'action': '程式', 'answer': True}, {'action': '程式'}, [('c1', True)], 1) == (False, '叫了 AI 1 次')\n"
                     "assert run.judge({'action': '程式', 'answer': True}, {'action': '程式'}, [('c1', False)], 0)[0] is False\n"
                     "assert run.judge(w, {'action': '交辦', 'domain': 'rmf_dispatch'}, [], 1) == (True, '')\n")
            proc = subprocess.run([sys.executable, "-B", "-c", check, HERE], capture_output=True, text=True, timeout=120, env=env)
            assert proc.returncode == 0, proc.stderr[-1500:]

        for name, fn in [("對話手冊寫錯的指出哪一節；手冊有問題時照「直接回」做、不叫第一關的 AI、通知寫明哪一節", t_handbook),
                         ("清單照手冊與領域的清單列：加一個假的領域只有清單多一行；手冊、提示、程式不寫領域的名稱或說法", t_list),
                         ("在等「對嗎？」時打的對／不對：程式照做、不叫 AI、不進對話；打了別的照第一關判、那一張寫在現況裡", t_confirm),
                         ("對不到：再問一次，還是不行列按鈕；第二次對得到照那一種做", t_unmatched),
                         ("好幾個都像：做法不一樣只列那兩種（列按鈕那一種不列）；兩個領域照交辦做", t_several),
                         ("不清楚：列按鈕、這一句先不進對話；網頁按了照那一種做、同一題再按照實說；無頭的 Chrome 真的點；打字回「對嗎？」那一排；CLI 打編號、直接 Enter 不挑", t_buttons),
                         ("交辦：程式照原話組交辦單（每一句一項；附圖時要做什麼接著附圖的分析），主模型不寫第一次的交辦；報告回來才可以再交辦", t_task),
                         ("直接回只能回 null；照地圖回才多「照這幾行回答」；第一關看得到背景與最近存過的結果", t_modes),
                         ("每一句存一筆：原話、地圖、清單、AI 挑的與為什麼、決定、版本、模型；calls.jsonl 每一次", t_log),
                         ("真模型量測（run.py）本身：假的 AI 照答案挑每一句都對、程式照做的不叫 AI、每一次存一筆；判分指出哪裡不對", t_run)]:
            check(name, fn)
    finally:
        os.chdir(cwd)
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [r for r in results if not r[1]]
    for name, _, tb in failed:
        print(f"\n--- {name} ---\n{tb}")
    print(f"\n第一關的自我測試：{len(results) - len(failed)}/{len(results)} 通過")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
