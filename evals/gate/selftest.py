"""第一關的離線自我測試（agent_core/gate.py、agent_core/convmap.py、skills_system/conversation.md、skills_system/conversation_map.md、
prompts/harness/gate.md；框架討論紀錄第 5 節〈role〉第一步、第一段與第三版（主 session 是第一層），規則 1 寫在動手之前）：假的 ollama.chat 照劇本
回答，幾秒鐘跑完、不需要 Ollama。第三版：第一關是主 session 自己的第一次回覆（同一段對話；system prompt 有對話手冊的清單、動態區只有目錄），
程式照它挑的做；問先前的、交回重挑、按了領域寫 goal 都在同一段對話裡再問主 session（假的 AI 照 format 分：first_schema 是 gate）。

    python3 evals/gate/selftest.py

- 對話手冊與對話知識拓樸寫錯的指出哪一節（手冊：少了做法、做法看不懂、關看不懂、程式認得的節少了或改名、交辦或列按鈕不是剛好一節、
  對與不對重複、照地圖回少了要看、要看的節不在拓樸、行的寫法、開頭的欄位；拓樸：少了是什麼／來源／給 AI 看、來源看不懂或寫了兩節、
  關係的寫法與連到沒有的節、一節寫兩次、開頭、讀不到）；有問題時這一句照「直接回」做：不叫第一關的 AI、通知寫明哪一節、主模型這一輪的
  回覆格式只有 null。
- 清單照手冊與領域的清單列：加一個假的領域只有清單多一行（那個領域開頭那一句），手冊、拓樸、提示、程式都不用改；手冊、拓樸、第一關的提示
  與程式不寫任何領域的名稱或說法。
- 在等「對嗎？」時打的對／不對：程式照做、不叫 AI、不進對話、不算新的一句；打了別的照第一關判（非預期〈在等「對嗎？」時說了別的〉）：
  第一關的目錄只寫那一節有一行（不給問的那一句），主模型的現況照舊有那一句；問「你剛剛問什麼」照那一行答，「對嗎？」不被回掉。
- 對不到（不是 JSON、編號不在清單上、編號跟 action 對不上——挑了不清楚、自己做或一般對話卻寫交辦）：再問一次；還是不行列按鈕（清單上「列按鈕」
  那一種以外的都列）。程式在對話中間寫給主 session 的話（再問一次、交回重挑、載入的先前的東西、要它寫 goal）角色是系統，動態區接在最後一則。
- 好幾個都像：兩種的做法不一樣只列那兩種；做法一樣（兩個領域）照那個做法；其中一種是問先前的不算（先照先前的答）。
- 不清楚：列按鈕、這一句先不進對話；按了照那一種做（網頁 /api/gate、CLI 打編號，直接 Enter 不挑）；按的不是等著的那一題照實說；
  每個按鈕附理由（網頁每個按鈕下面一行小字、CLI 寫在編號後面；無頭的 Chrome 真的看，答案下面的「去<領域>查最新的」也是）。
- 交辦：第一次回覆寫的 goal 核對名字（人說的名字沒掉、沒編）——過了用 goal，沒過或沒寫照原話；程式照欄位寫交辦單（每一句原話一項；網頁附圖時
  要做什麼後面接著附圖的分析，領域 session 才看得到）；報告回來主模型照報告回答，這時回覆的格式才有再交辦。
- 直接回、自己做：第一次回覆能用就是回覆（不再叫主模型）；不能用（寫了動作、空的）照舊叫一次主模型——直接回只有 null、自己做有技能沒有交辦；
  第一次回覆在主 session 的同一段對話裡（system prompt 有對話手冊的清單）、動態區只有目錄（拓樸每一節現在有幾行），背景與存過的結果的內容
  不在主模型的提示裡；同一回合後面的回覆沒有 pick。
- 對話知識拓樸的來源：背景的那幾行（web_app/track.py 的 status_lines）分成〈在追的〉（在等的提醒標 └ 跟著那一件）與〈通知〉（背景讀不到也算）；
  這段對話一句一行（人說的、AI 回的；框架插入的與附圖的分析不算），太長的截掉，只留最近的幾句。
- 問先前的：程式先翻「要看」的那幾節——一行都沒有、或人說的名字那幾節都沒有，在同一段對話裡交回一次重挑（程式的話寫明沒有哪個名字；
  重挑不收問先前的），照重挑的做（挑不出來、挑了不清楚列按鈕）；有的話載入那幾節（剛好那幾節、拓樸的順序、一行一個編號），在同一段對話裡再問一次照那幾行答；出處程式核對
  （沒有的編號、沒有出處的答案不收，再問一次，還是不行算沒寫到）；答到了程式直接回（不再叫主模型、不核對）；照的行沒有人問的名字不算答到（#99）；
  指著存過的結果交給主模型打開（有技能、不能交辦、動態區寫明哪一筆）；沒寫到列按鈕問交給哪裡查（主 session 自己做、每個領域，附理由），
  按了照那一種做；同時挑了領域：答到了答案下面多「去<領域>查最新的」（按了是新的一回合、主 session 寫 goal 交辦；說了別的就過期），答不到就交辦；
  在「不清楚」的按鈕裡按了問先前的也照先前的答。
- 每一句存一筆（logs/gate_jobs/<編號>/）：原話、目錄、清單、第一次回覆（挑的、為什麼、原文）、交回重挑、載入的每一行、照先前的答（哪幾行、答案）、
  goal 的核對、程式決定的、人按了什麼、手冊、拓樸與提示的版本、模型；calls.jsonl 是叫主模型的每一次（送出的全文與原文；first、recheck、answer、goal）。
- 真模型量測（run.py）本身：假的 AI 照答案挑、照答案指那一行，每一句都對、程式照做的那一句不叫 AI；判分（做法、第一個挑的領域、照的那幾行、
  答案提到的字、「對嗎？」照做或留著）。
每一個情境都在臨時目錄複製一份專案，不碰正式的 logs/。"""
import contextlib
import hashlib
import json
import os
import re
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
# 背景的那幾行（web_app/track.py status_lines 的寫法）：在追的一件＋它在等的提醒、走完的一件、一則通知、背景讀不到
BG = ["- 在追：「K5 試跑」（2 站）：送出 ✓ → 第 1 站 3 號點 ✓ → 第 2 站 6 號點：到站…（等了 5 秒）",
      "  - 在等的提醒：第 2 站 6 號點 這站做完（原話：第二站做完叫我）",
      "- 走完了：「K4 試跑」（1 站）：送出 ✓ → 第 1 站 3 號點 ✓ → 完成",
      "- 通知：「K5 試跑」出事 ⚠ 10:02：error E_TEST_HOLD 一台車停住",
      "- 背景讀不到：事件資料庫連不上"]


class FakeChat:
    """假的 ollama.chat：照 format 分角色——第一次回覆（gate：pick 是編號的清單，主 session 的 first_schema；交回重挑也是）、照先前的答（recall：
    reason、lines、answer）、按了領域寫 goal（goal：reason、goal）、同一回合後面的主 session（main：action）、領域 session（state，或參數表單）、
    其他（提煉與摘要）——各自依序取劇本（一則可以是函式：看對話決定回什麼；"RAW:" 開頭的字串原樣回）。第一次回覆的劇本沒寫 thought、reply、action
    的補上（reply 空、action null：一般對話、自己做照舊叫一次主模型）。劇本用完：第一次回覆回不是 JSON 的、照先前的答回沒寫到、寫 goal 回空的、
    主 session 回「好的。」、領域 session 回報每一項都查不到。"""

    def __init__(self, gate=(), recall=(), main=(), session=(), goal=()):
        self.q = {"gate": list(gate), "recall": list(recall), "main": list(main), "session": list(session), "goal": list(goal)}
        self.calls = []

    def __call__(self, model=None, messages=None, format=None, **kw):
        props = (format or {}).get("properties", {}) if isinstance(format, dict) else {}
        form = set(props) in ({"thought", "params"}, {"thought", "args"})
        role = ("gate" if (props.get("pick") or {}).get("type") == "array" else "recall" if set(props) == {"reason", "lines", "answer"}
                else "goal" if set(props) == {"reason", "goal"} else "main" if "action" in props else "session" if "state" in props or form
                else "other")
        self.calls.append({"role": role, "format": format, "messages": messages})
        q = self.q.get(role)
        if q:
            item = q.pop(0)
            data = item(messages) if callable(item) else item
            if role == "gate" and isinstance(data, dict):
                data = {**data, **{k: v for k, v in (("thought", "（測試）"), ("reply", ""), ("action", None)) if k not in data}}
        elif role == "gate":
            data = "RAW:（劇本沒寫）"
        elif role == "recall":
            data = {"reason": "（劇本沒寫）", "lines": [], "answer": ""}
        elif role == "goal":
            data = {"reason": "（劇本沒寫）", "goal": ""}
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


def cite(word, answer):
    """假的照先前的答：載入的那幾行（同一段對話的最後一則：程式的話＋動態區）裡第一個有 word 的那一行，照它回答（answer 空：只指那一行）；
    找不到回沒寫到（後面的檢查會指出來）。"""
    def reply(messages):
        for ln in messages[-1]["content"].split("\n"):
            num, _, text = ln.partition(". ")
            if num.isdigit() and word in text:
                return {"reason": "（測試）", "lines": [int(num)], "answer": answer}
        return {"reason": f"（測試）載入的那幾行沒有「{word}」", "lines": [], "answer": ""}
    return reply


def put(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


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
        from agent_core import composite, convmap, gate, knowledge, prompt_files
        from agent_core.config import CONVERSATION_MAP_NAME, CONVERSATION_NAME, GATE_DIALOG_LINES, GATE_LINE_CHARS
        from web_app import flows
        from web_app.state import agent, state
        agent.current_cwd = tmp
        state["auto_mode"] = True
        handbook = os.path.join(tmp, "skills_system", CONVERSATION_NAME)
        mapfile = os.path.join(tmp, "skills_system", CONVERSATION_MAP_NAME)
        with open(handbook, encoding="utf-8") as f:
            good = f.read()
        with open(mapfile, encoding="utf-8") as f:
            good_map = f.read()
        recall_name = next(k["name"] for k in gate.parse(good)[0]["kinds"] if k["action"] == gate.MAP)      # 〈寫法〉也有「- 要看：」（說明那個標籤）
        look_line = next(ln for ln in good.split(f"## {recall_name}\n")[1].split("\n## ")[0].split("\n") if ln.startswith("- 要看："))

        def opts():
            book, _ = gate.load(agent.base_path)
            return gate.options(book, agent.gate_domains())

        def opt(action=None, domain=None, n=0):
            return [o for o in opts() if (action is None or o["action"] == action) and (domain is None or o["domain"] == domain)][n]

        def section(source):
            """拓樸裡來源是 source 的那一節的名稱（照文件讀，不寫死）。"""
            book, _ = gate.load(agent.base_path)
            return next(s["name"] for s in book["map"]["sections"] if s["source"] == source)

        def pick(*rows, reply="", goal=None, command=None):
            """第一次回覆：挑那幾行；reply、交辦的 goal、技能（command, args）照給的寫（沒給：reply 空、action null）。"""
            action = {"task": {"goal": goal}} if goal is not None else {"command": command[0], "args": command[1]} if command else None
            return {"reason": "（測試）", "pick": [o["id"] for o in rows], "thought": "（測試）", "reply": reply, "action": action}

        def system_of(call):
            """那一次送出的 system prompt（主 session 的：對話手冊的清單在這裡）。"""
            return call["messages"][0]["content"]

        def tail_of(call):
            """那一次送出的最後一則（人說的那一句或程式的話＋動態區：先前的東西的目錄在這裡）。"""
            return call["messages"][-1]["content"]

        def job_of(decision):
            return agent.gate_store().load(decision["job"])

        def last_job():
            """最新的那一筆：照 job 記的時間（同一秒的編號 _2、_10 照字排不對）。"""
            store = agent.gate_store()
            return max((store.load(j) for j in store.ids()), key=lambda job: job["at"])

        def calls_of(jid):
            with open(agent.gate_store().path(jid, "calls.jsonl"), encoding="utf-8") as f:
                return [json.loads(x) for x in f]

        def actions(call):
            return call["format"]["properties"]["action"]["anyOf"]

        def replies(events):
            return [e["text"] for e in events if e["channel"] == "chat" and e.get("role") == "assistant"]

        @contextlib.contextmanager
        def staged(lines=(), confirm=None, answered=None):
            """擺好網頁登記的那三個（背景的那幾行、在等的「對嗎？」、回了對不對：web_app/track.py register），離開時放回去。"""
            saved = {k: getattr(agent, k) for k in ("background_status", "pending_confirm", "answer_confirm")}
            got = [] if answered is None else answered
            agent.background_status = lambda: list(lines)
            agent.pending_confirm = lambda: {"ask": "a1", "text": confirm} if confirm else None
            agent.answer_confirm = lambda a, yes: got.append((a, yes)) or {
                "text": "好。", "events": [{"channel": "track", "answered": {"ask": a, "yes": yes}}]}
            try:
                yield
            finally:
                for k, v in saved.items():
                    setattr(agent, k, v)

        def check(name, fn):
            try:
                fn()
                results.append((name, True, ""))
                print(f"✅ {name}")
            except Exception:   # noqa: BLE001
                results.append((name, False, traceback.format_exc()))
                print(f"❌ {name}")

        # ------------------------------------------------------------ 對話手冊與對話知識拓樸
        def t_handbook():
            book, problems = gate.parse(good)
            assert problems == [] and sorted(k["action"] for k in book["kinds"]) == sorted(gate.ACTIONS), (problems, book["kinds"])
            assert book["yes"] and book["no"] and book["version"] == knowledge.front(good)[0]["version"]
            first = next(k for k in book["kinds"] if k["action"] == gate.DIRECT)["name"]       # 照手冊讀：直接回的那一節
            recall_kind = next(k for k in book["kinds"] if k["action"] == gate.MAP)["name"]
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
                (good.replace(look_line + "\n", ""), f"〈{recall_kind}〉：做法是「{gate.MAP}」的要寫 要看"),
            ]
            for text, want in broken:
                assert text != good, want
                _, problems = gate.parse(text, "conversation.md")
                assert any(want in p for p in problems), (want, problems)
            # 對話知識拓樸：照文件讀那一節（來源是背景的通知的那一節），改壞一個地方
            cmap, problems = convmap.parse(good_map)
            assert problems == [] and sorted(s["source"] for s in cmap["sections"]) == sorted(convmap.SOURCES), (problems, cmap)
            note = next(s["name"] for s in cmap["sections"] if s["source"] == "背景的通知")
            msec = good_map.split(f"## {note}\n")[1].split("\n## ")[0]

            def line_of(label):
                return next(ln for ln in msec.split("\n") if ln.startswith(f"- {label}："))

            def drop(label):
                return good_map.replace(msec, "\n".join(ln for ln in msec.split("\n") if not ln.startswith(f"- {label}：")))
            src_line, rel_line = line_of("來源"), line_of("關係")
            rel_what = rel_line.split("：", 1)[1].rpartition("→")[0].strip()
            map_broken = [
                (drop("是什麼"), f"{CONVERSATION_MAP_NAME}〈{note}〉：少了 是什麼"),
                (drop("來源"), f"〈{note}〉：少了 來源"),
                (drop("給 AI 看"), f"〈{note}〉：少了 給 AI 看"),
                (good_map.replace(msec, msec.replace(src_line, "- 來源：背景的訊息")), f"〈{note}〉：來源「背景的訊息」看不懂"),
                (good_map.replace(msec, msec.replace(src_line, "- 來源：背景的追蹤")), "來源「背景的追蹤」寫了 2 節"),
                (good_map.replace(msec, msec.replace(rel_line, f"- 關係：{rel_what}")), f"〈{note}〉：關係「{rel_what}」要寫成「X → 另一節」"),
                (good_map.replace(msec, msec.replace(rel_line, f"- 關係：{rel_what} → 沒有這節")), "連到沒有的節〈沒有這節〉"),
                (good_map.replace("type: ConversationMap", "type: DataMap"), "開頭的 type 要是 ConversationMap"),
                (good_map.replace(next(ln for ln in good_map.split("\n") if ln.startswith("version:")) + "\n", ""), "開頭少了 version"),
                (good_map + f"\n## {note}\n{msec}\n", f"〈{note}〉寫了兩節"),
            ]
            for text, want in map_broken:
                assert text != good_map, want
                _, problems = convmap.parse(text)
                assert any(want in p for p in problems), (want, problems)
            # 手冊的「要看」連到拓樸（gate.load 核對）：寫了拓樸沒有的節、拓樸的節改了名、拓樸讀不到
            base = os.path.join(tmp, "load_check")
            os.makedirs(base, exist_ok=True)

            def load_problems(book_text, map_text):
                put(os.path.join(base, CONVERSATION_NAME), book_text)
                if map_text is None:
                    os.remove(os.path.join(base, CONVERSATION_MAP_NAME))
                else:
                    put(os.path.join(base, CONVERSATION_MAP_NAME), map_text)
                return gate.load(base)[1]
            assert load_problems(good, good_map) == []
            renamed = good_map.replace(f"## {note}\n", f"## {note}們\n")
            for book_text, map_text, want in [
                    (good.replace(look_line, look_line.replace("- 要看：", "- 要看：沒有這節、")), good_map,
                     f"〈{recall_kind}〉：要看的〈沒有這節〉不是對話知識拓樸"),
                    (good, renamed, f"〈{recall_kind}〉：要看的〈{note}〉不是對話知識拓樸"),
                    (good, renamed, f"連到沒有的節〈{note}〉"),
                    (good, None, f"{CONVERSATION_MAP_NAME}：讀不到")]:
                problems = load_problems(book_text, map_text)
                assert any(want in p for p in problems), (want, problems)
            # 手冊或拓樸有問題：照「直接回」做，不挑（沒有第一次回覆）；通知寫明哪一節；主模型這一輪不能用技能，system prompt 沒有清單、動態區沒有目錄
            handbook_head = prompt_files.load("harness/gate.md", "handbook", options="").split("\n")[0]
            drawers_head = prompt_files.load("harness/state_tail.md", "drawers", lines="").split("\n")[0]
            for path, text, want in ((handbook, broken[0][0], f"〈{first}〉：少了 做法"),
                                     (mapfile, map_broken[3][0], f"〈{note}〉：來源「背景的訊息」看不懂")):
                put(path, text)
                try:
                    fake = FakeChat(main=[say("你好！")])
                    ollama.chat = fake
                    events = []
                    flows.gate_turn("你好", None, events)
                    assert fake.roles() == ["main"], fake.roles()
                    assert actions(fake.first("main")) == [{"type": "null"}], actions(fake.first("main"))
                    assert handbook_head not in system_of(fake.first("main")) and drawers_head not in tail_of(fake.first("main"))
                    notes = [e["text"] for e in events if e["channel"] == "system" and "對話手冊" in e["text"]]
                    assert len(notes) == 1 and want in notes[0], notes
                    assert last_job()["decision"]["case"] == "手冊有問題"
                finally:
                    put(handbook, good)
                    put(mapfile, good_map)

        # ------------------------------------------------------------ 清單
        def t_list():
            before = [{k: o[k] for k in ("kind", "action", "domain", "label", "text")} for o in opts()]
            reg = agent.domain_registry()
            assert len([o for o in before if o["action"] == gate.TASK]) == len(reg["domains"]) > 0, before
            texts = {}
            for rel in (f"skills_system/{CONVERSATION_NAME}", f"skills_system/{CONVERSATION_MAP_NAME}", "prompts/harness/gate.md",
                        "agent_core/gate.py", "agent_core/convmap.py"):
                with open(os.path.join(tmp, rel), encoding="utf-8") as f:
                    texts[rel] = f.read()
            for name, d in reg["domains"].items():
                for word in (name, composite.domain_label(d)):
                    hits = [rel for rel, t in texts.items() if word in t]
                    assert not hits, (f"手冊、拓樸、第一關的提示與程式不寫領域的名稱或說法：{word}", hits)
            fake_dir = os.path.join(tmp, "skills_system", "zz_fake")
            domain_md = os.path.join(tmp, "skills_system", "DOMAIN.md")
            with open(domain_md, encoding="utf-8") as f:
                orig = f.read()
            last = [ln for ln in orig.split("## 共用的工具")[0].split("\n") if ln.startswith("- [")][-1]
            os.makedirs(fake_dir)
            put(os.path.join(fake_dir, "SKILLS.md"), "# zz_fake：假的倉儲\n\n假的倉儲的庫存與出貨（唯讀）。\n不包含：別的。\n\n## 工具\n- [image_inspect](../tools/image_inspect.md)\n")
            put(domain_md, orig.replace(last + "\n", last + "\n- [zz_fake](zz_fake/SKILLS.md)\n"))
            try:
                reg2 = agent.domain_registry()
                assert "zz_fake" in reg2["domains"] and not reg2["problems"], reg2["problems"]
                after = [{k: o[k] for k in ("kind", "action", "domain", "label", "text")} for o in opts()]
                added = [o for o in after if o not in before]
                assert len(added) == 1 and added[0]["domain"] == "zz_fake" and added[0]["label"].endswith("：假的倉儲") \
                    and added[0]["text"].endswith("——假的倉儲的庫存與出貨（唯讀）。") and [o for o in after if o not in added] == before, added
                assert opt(domain="zz_fake")["why"] == "假的倉儲的庫存與出貨（唯讀）。", "按鈕的理由是那個領域開頭那一句"
                fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT))], main=[say("你好！")])
                ollama.chat = fake
                flows.gate_turn("你好", None, [])
                listed = system_of(fake.first("gate"))
                assert f"{opt(domain='zz_fake')['id']}. {added[0]['text']}" in listed, listed[-1500:]
            finally:
                put(domain_md, orig)
                shutil.rmtree(fake_dir)
            assert "zz_fake" not in agent.domain_registry()["domains"]

        # ------------------------------------------------------------ 這裡有哪些領域（〈role〉第二十三次）
        def t_domain_titles():
            def role_and_tasks():
                """主 session 的 system prompt：AGENT.md 的第一節（角色那一句）、交辦一節開頭那一句（沒有交辦一節是 None）。"""
                system = agent.get_system_prompt()
                assert "{domains}" not in system and "{titles}" not in system, "程式填的位置都要填掉"
                role = system.split("\n## ")[1]
                tasks = system.split("## Tasks（交辦")[1].split("\n")[1] if "## Tasks（交辦" in system else None
                return role, tasks

            def in_order(text, labels):
                at = [text.find(x) for x in labels]
                return -1 not in at and at == sorted(at)

            domains = list(agent.domain_registry()["domains"].values())
            labels = [composite.domain_label(d) for d in domains]
            role, tasks = role_and_tasks()
            assert len(labels) > 1 and in_order(role, labels), ("角色那一句照領域清單的順序列每個領域的標題", role[:300])
            assert in_order(tasks, labels), ("交辦一節開頭也是同樣的標題", tasks)
            # 寫法二：角色那一句的標題後面接那個領域的「管的東西」；交辦一節開頭只有標題；領域 session 看到的說明（intro）裡沒有那一行
            assert all(d["things"] for d in domains), ("每個領域的 SKILLS.md 都寫了「管的東西」", [d["name"] for d in domains if not d["things"]])
            assert in_order(role, [prompt_files.load("harness/system_prompt.md", "domain_things", title=composite.domain_label(d), things=d["things"])
                                   for d in domains]), ("角色那一句：標題（管的東西）", role[:400])
            assert not any(d["things"] in tasks for d in domains), ("交辦一節開頭只有標題", tasks)
            assert not any(composite.THINGS_MARK in d["intro"] or d["things"] in d["intro"].split("\n") for d in domains), "「管的東西」不在領域 session 看的說明裡"
            domain_md = os.path.join(tmp, "skills_system", "DOMAIN.md")
            with open(domain_md, encoding="utf-8") as f:
                orig = f.read()
            rows = [ln for ln in orig.split("## 共用的工具")[0].split("\n") if ln.startswith("- [")]
            fake_dir = os.path.join(tmp, "skills_system", "zz_fake")
            os.makedirs(fake_dir)
            put(os.path.join(fake_dir, "SKILLS.md"), "# zz_fake：假的倉儲\n\n假的倉儲的庫存與出貨（唯讀）。\n不包含：別的。\n\n## 工具\n- [image_inspect](../tools/image_inspect.md)\n")
            try:
                put(domain_md, orig.replace(rows[-1] + "\n", rows[-1] + "\n- [zz_fake](zz_fake/SKILLS.md)\n"))
                role, tasks = role_and_tasks()
                assert in_order(role, labels + ["假的倉儲"]) and in_order(tasks, labels + ["假的倉儲"]), ("加一個領域，兩處都多一個", role[:300], tasks)
                assert "假的倉儲（" not in role, ("沒寫「管的東西」的領域只有標題", role[:400])
                put(os.path.join(fake_dir, "SKILLS.md"), "# zz_fake：假的倉儲\n\n假的倉儲的庫存與出貨（唯讀）。\n" + composite.THINGS_MARK
                    + "庫存、出貨單\n不包含：別的。\n\n## 工具\n- [image_inspect](../tools/image_inspect.md)\n")
                role, tasks = role_and_tasks()
                fake = agent.domain_registry()["domains"]["zz_fake"]
                assert "假的倉儲（庫存、出貨單）" in role and "庫存、出貨單" not in tasks and "出貨單" not in fake["intro"] \
                    and fake["intro"].split("\n")[0] == "假的倉儲的庫存與出貨（唯讀）。", ("寫了「管的東西」：只接在角色那一句", role[:400], tasks, fake["intro"])
                put(domain_md, orig.replace(rows[0] + "\n", ""))
                role, tasks = role_and_tasks()
                assert labels[0] not in role and labels[0] not in tasks and in_order(role, labels[1:]) and in_order(tasks, labels[1:]), \
                    ("拿掉一個領域，兩處都少一個", role[:300], tasks)
                put(domain_md, orig.replace("\n".join(rows) + "\n", ""))
                assert not agent.domain_registry()["domains"]
                role, tasks = role_and_tasks()
                empty = prompt_files.load("harness/system_prompt.md", "domains_here", titles="")
                assert empty.strip() and empty not in role and tasks is None, ("沒有領域：角色那一句不留空的位置、沒有交辦一節", role[:300])
            finally:
                put(domain_md, orig)
                shutil.rmtree(fake_dir)
            role, tasks = role_and_tasks()
            assert in_order(role, labels) and "假的倉儲" not in role

        # ------------------------------------------------------------ 在等「對嗎？」
        def t_confirm():
            answered = []
            ask = "我會在 第 2 站 到站 時提醒你。對嗎？"
            confirm_sec = section("在等的對嗎")
            book, _ = gate.load(agent.base_path)
            with staged(confirm=ask, answered=answered):
                fake = FakeChat()
                ollama.chat = fake
                n, task = len(agent.messages), agent.current_task
                for said, yes in ((book["yes"][0], True), (f" {book['yes'][-1]}！", True), (book["no"][0] + "。", False), (book["no"][-1], False)):
                    events = []
                    assert flows.gate_turn(said, None, events) is False
                    assert answered[-1] == ("a1", yes) and fake.calls == [] and len(agent.messages) == n and agent.current_task == task, \
                        (said, answered, fake.roles(), agent.current_task)
                    assert events[0]["channel"] == "progress" and "沒有叫 AI" in events[0]["text"] \
                        and events[1] == {"channel": "track", "answered": {"ask": "a1", "yes": yes}}, events
                job = last_job()
                assert job["decision"]["action"] == gate.PROGRAM and job["decision"]["case"] == gate.CONFIRM and job["answer"] == "不對" \
                    and job["confirm"]["ask"] == "a1" and "calls" not in job, job
                # 說了別的：照第一關判；主 session 的目錄只寫那一節有一行（不給問的那一句，後面的回覆也是）
                fake = FakeChat(gate=[lambda m: pick(opt(gate.OWN))], main=[say("這個資料夾有這些。")])
                ollama.chat = fake
                said = "這個資料夾有什麼？"
                decision = agent.start_turn(said)
                flows.run_turn([])
                assert len(answered) == 4 and decision["action"] == gate.OWN and decision["case"] == gate.OTHER, (answered, decision)
                listed = tail_of(fake.first("gate"))
                assert ask not in listed and f"- {confirm_sec}：1 行——" in listed, listed
                assert ask not in tail_of(fake.first("main")) and f"- {confirm_sec}：1 行——" in tail_of(fake.first("main"))
                assert agent.current_task == said and any(m["role"] == "user" and m["content"] == said for m in agent.messages[-3:])
                # 問剛剛問了什麼：照先前的答載入那一節、照那一行答；「對嗎？」不被回掉
                fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP))], recall=[cite(ask, "剛剛問的是：第 2 站到站時提醒你，對嗎？")])
                ollama.chat = fake
                decision = agent.start_turn("你剛剛問什麼？")
                shown = tail_of(fake.first("recall"))
                assert decision["case"] == gate.FOUND and len(answered) == 4 and ask in shown and f"〈{confirm_sec}〉" in shown, (decision, shown)
                assert job_of(decision)["confirm"]["ask"] == "a1"
                flows.run_turn([])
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
            head = prompt_files.load("harness/state_tail.md", "header")
            assert again[-3] == {"role": "user", "content": "嗯"} and again[-2] == {"role": "assistant", "content": "不是 JSON"} \
                and again[-1]["role"] == "system" and again[-1]["content"].startswith("上一次回的不能用") and head in again[-1]["content"], \
                ("再問一次是程式的話（角色是系統，使用者 12-20），動態區接在它後面、人說的那一句照原話", again[-3:])
            s0 = {"role": "system", "content": "（system prompt）"}
            for snap, role, start in (([s0, {"role": "user", "content": "人"}], "user", "人\n\n" + head),
                                      ([s0, {"role": "user", "content": "人"}, {"role": "assistant", "content": "AI"}, {"role": "system", "content": "程式"}],
                                       "system", "程式\n\n" + head),
                                      ([s0, {"role": "user", "content": "人"}, {"role": "assistant", "content": "AI"}], "system", head),
                                      ([s0], "system", head)):
                sent = agent._with_state_tail([dict(m) for m in snap])
                grew = len(sent) - len(snap)
                assert sent[0] == s0 and sent[:len(snap) - 1 + grew] == snap[:len(snap) - 1 + grew] and sent[-1]["role"] == role \
                    and sent[-1]["content"].startswith(start) and grew == (1 if start == head else 0), ("動態區接在最後一則（人的、程式的）；"
                                                                                                       "AI 的或只有 system prompt 另開一則系統的", snap, sent)
            job = job_of(box[0])
            assert job["decision"]["case"] == gate.UNMATCHED and job["ai"]["pick"] == [] and job["ai"]["error"], job["ai"]
            fake = FakeChat(gate=["RAW:{}", lambda m: pick(opt(gate.DIRECT))], main=[say("嗯？")])     # 第二次對得到：照那一種做
            ollama.chat = fake
            decision = agent.start_turn("嗯")
            assert decision["action"] == gate.DIRECT and decision["case"] is None and fake.roles() == ["gate", "gate"], (decision, fake.roles())
            flows.run_turn([])

        def t_kind():
            # 編號跟 action 對不上（設計筆記 2.244）：挑了不清楚、自己做或一般對話，action 卻寫交辦——程式不收，在同一段對話裡再問一次（程式的話，
            # 角色是系統）；第二次挑了領域照交辦做，還是對不上列按鈕（對不到）
            dom = opt(gate.TASK, n=0)
            said = "K9 現在到哪一站"
            why = prompt_files.load("harness/gate.md", "again", why="ValueError: action 寫了交辦，pick 卻沒有交給領域的那一行")
            for wrong in (opt(gate.BUTTONS), opt(gate.OWN), opt(gate.DIRECT)):
                fake = FakeChat(gate=[lambda m, w=wrong: pick(w, goal=f"查 {said}"), lambda m: pick(dom, goal=f"查 {said}")])
                ollama.chat = fake
                d = agent.start_turn(said)
                again = fake.calls[1]["messages"]
                assert fake.roles() == ["gate", "gate"] and d["action"] == gate.TASK and d["domain"] == dom["domain"], (wrong["label"], fake.roles(), d)
                assert again[-1]["role"] == "system" and again[-1]["content"].startswith(why), (wrong["label"], again[-1])
                agent.set_current_task("（清掉）")
            fake = FakeChat(gate=[lambda m: pick(opt(gate.OWN), goal=f"查 {said}")] * 2)
            ollama.chat = fake
            d = agent.start_turn(said)
            assert fake.roles() == ["gate", "gate"] and d["action"] == gate.BUTTONS and d["case"] == gate.UNMATCHED, (fake.roles(), d)
            # 不算對不上：挑了領域、action 沒寫交辦（程式照原話寫交辦單）；挑了問先前的、action 寫了交辦（程式先翻先前的東西，goal 是答不到時用的）
            fake = FakeChat(gate=[lambda m: pick(dom)])
            ollama.chat = fake
            d = agent.start_turn(said)
            assert fake.roles() == ["gate"] and d["action"] == gate.TASK \
                and json.loads(agent._program_reply)["action"]["task"]["goal"] == composite._norm(said), (fake.roles(), d)
            agent.set_current_task("（清掉）")
            with staged(BG):
                fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP), goal="查 K5 到哪了")], recall=[cite("在追：「K5 試跑」", "K5 在第 2 站。")])
                ollama.chat = fake
                d = agent.start_turn("K5 到哪了？")
                assert fake.roles() == ["gate", "recall"] and d["case"] == gate.FOUND, (fake.roles(), d)
                agent.set_current_task("（清掉）")

        def t_several():
            fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), opt(gate.OWN))])
            ollama.chat = fake
            events = []
            flows.gate_turn("看一下", None, events)
            box = [e for e in events if e["channel"] == "gate"]
            assert len(box) == 1 and [b["id"] for b in box[0]["buttons"]] == [opt(gate.DIRECT)["id"], opt(gate.OWN)["id"]] \
                and box[0]["text"].startswith("這兩種都像"), box
            assert [b["reason"] for b in box[0]["buttons"]] == [opt(gate.DIRECT)["why"], opt(gate.OWN)["why"]] and all(b["reason"] for b in box[0]["buttons"])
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
            # 其中一種是問先前的：不算好幾個都像，先照先前的答，挑的另一個是答不到時的下一步（不管挑的順序）
            rows = opts()
            for got in (pick(opt(gate.MAP), opt(gate.DIRECT)), pick(opt(gate.DIRECT), opt(gate.MAP))):
                d = gate.decide(rows, got)
                assert d["action"] == gate.MAP and d["case"] is None and d["then"]["action"] == gate.DIRECT and d["buttons"] == [], d

        # ------------------------------------------------------------ 不清楚：列按鈕（附理由），按了照那一種做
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
            own = opt(gate.OWN)
            dom = opt(gate.TASK, n=0)
            try:
                said = "幫我處理一下"
                fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("這個資料夾有這些。")])
                ollama.chat = fake
                n = len(agent.messages)
                got = call("/api/send", {"message": said})
                box = [e for e in got if e["channel"] == "gate"]
                rest = [o for o in opts() if o["action"] != gate.BUTTONS]
                assert len(box) == 1 and [b["id"] for b in box[0]["buttons"]] == [o["id"] for o in rest] and box[0]["text"] == gate.ASKS[None] \
                    and box[0]["title"] == "🧭 是哪一種？", got
                assert [b["reason"] for b in box[0]["buttons"]] == [o["why"] for o in rest] and all(b["reason"] for b in box[0]["buttons"]), box
                assert fake.roles() == ["gate"] and len(agent.messages) == n, (fake.roles(), agent.messages[n:])
                got = call("/api/gate", {"job": box[0]["job"], "id": own["id"]})
                assert fake.roles() == ["gate", "main"] and agent.messages[n] == {"role": "user", "content": said}, (fake.roles(), agent.messages[n:])
                assert replies(got) == ["這個資料夾有這些。"], got
                assert any(e["channel"] == "progress" and f"你按了「{own['label']}」→ {gate.OWN}" in e["text"] for e in got), got
                job = job_of(box[0])
                assert [p["id"] for p in job["pressed"]] == [own["id"]] and job["pressed"][0]["text"] == own["label"], job["pressed"]
                got = call("/api/gate", {"job": box[0]["job"], "id": own["id"]})      # 同一題再按：已經過了
                assert [e["text"] for e in got if e["channel"] == "system"] == ["那一題已經過了（之後又說了別的），按鈕不再有用；要的話再說一次。"] \
                    and fake.roles() == ["gate", "main"], got
                # 網頁本身（無頭的 Chrome，evals/browser.py；這台沒有 Chrome 就略過）：打一句、列成按鈕（字是程式寫的）、每個按鈕下面一行理由、
                # 點了照那一種做、按鈕收起來；照先前的答到了，答案下面放「去<領域>查最新的」；打字回了「對嗎？」（answerAsk）：不對只剩其他的時機、對就關掉那一排
                from evals import browser
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_buttons 的網頁本身那一段略過）")
                else:
                    page = browser.Page(chrome, os.path.join(tmp, "browser"))
                    cands = "[...chatLog.querySelectorAll('.skill-cands button')].map(b => b.textContent)"
                    whys = "[...chatLog.querySelectorAll('.skill-cands .gate-why')].map(b => b.textContent)"
                    shown = "[...chatLog.querySelectorAll('.entry.assistant')].map(e => e.children[1].textContent)"
                    try:
                        page.go(url, ready="typeof sendMessage === 'function'")
                        fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("網頁上照那一種做了。")])
                        ollama.chat = fake
                        page.js("msgBox.value = '幫我處理一下'; sendMessage(); 1")
                        labels = page.until(f"{cands}.length && {cands}", what="第一關列成按鈕")
                        assert labels == [o["label"] for o in rest] and fake.roles() == ["gate"], (labels, fake.roles())
                        assert page.js(whys) == [o["why"] for o in rest], page.js(whys)
                        page.js(f"[...chatLog.querySelectorAll('.skill-cands button')][{[o['id'] for o in rest].index(own['id'])}].click(); 1")
                        got = page.until(f"{shown}.includes('網頁上照那一種做了。') && {shown}", what="點了照那一種做")
                        assert page.js(f"{cands}.length") == 0 and fake.roles() == ["gate", "main"], (got, fake.roles())
                        with staged(BG):
                            fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP), dom)], recall=[cite("在追：「K5 試跑」", "K5 在第 2 站。")])
                            ollama.chat = fake
                            page.js("msgBox.value = 'K5 到哪了？'; sendMessage(); 1")
                            labels = page.until(f"{cands}.length && {cands}", what="答案下面的按鈕")
                            assert labels == [f"去{dom['title']}查最新的"] and "K5 在第 2 站。" in page.js(shown), (labels, page.js(shown))
                            assert dom["why"] in page.js(whys)[0] and "🧭 要現在的嗎？" in page.js("chatLog.innerText"), page.js(whys)
                            assert fake.roles() == ["gate", "recall"], fake.roles()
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
            # CLI：列出來（附理由）打編號；直接 Enter 不挑、這一句不進對話；照先前的答到了，回答之後列「去<領域>查最新的」
            import builtins
            import io
            from agent_core import cli

            def run_cli(typed, fake):
                lines, asked = list(typed), []

                def fake_input(prompt=""):
                    asked.append(prompt)
                    if not lines:
                        raise KeyboardInterrupt
                    return lines.pop(0)
                ollama.chat = fake
                real, buf = builtins.input, io.StringIO()
                builtins.input = fake_input
                try:
                    with contextlib.redirect_stdout(buf):
                        cli.main()
                finally:
                    builtins.input = real
                return buf.getvalue(), asked
            for typed, mains in ((own["id"], 1), ("", 0)):
                fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("好，我來看。")])
                out, asked = run_cli(["幫我處理一下", typed], fake)
                assert asked.count("編號（直接 Enter＝不挑）: ") == 1 and gate.ASKS[None] in out and f"  {own['id']}. {own['label']}——{own['why']}" in out, \
                    (asked, out[-800:])
                assert fake.roles().count("main") == mains and ("好，我來看。" in out) == bool(mains), (typed, fake.roles(), out[-800:])
            fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT)), lambda m: pick(opt(gate.MAP), dom)],
                            main=[say("好。")], recall=[cite("K7 在第 3 站", "K7 在第 3 站。")])
            out, asked = run_cli(["記住：K7 在第 3 站", "K7 到哪了？", ""], fake)
            assert [r for r in fake.roles() if r != "other"] == ["gate", "main", "gate", "recall"], fake.roles()
            assert "→ 照地圖回，照第 " in out and "K7 在第 3 站。" in out and gate.ASKS[gate.FOUND] in out \
                and f"  {dom['id']}. 去{dom['title']}查最新的——" in out and out.index("K7 在第 3 站。") < out.index(gate.ASKS[gate.FOUND]), out[-1500:]
            assert asked.count("編號（直接 Enter＝不挑）: ") == 1, asked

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
            assert program["thought"] == prompt_files.load("harness/gate.md", "program_task_raw", kind=row["label"]), program["thought"]
            assert last_job()["goal"] == {"wrote": "", "used": "", "why": {"lost": [], "made": []}}, last_job()["goal"]
            # 第一次回覆寫的 goal：名字核對過了就用它（要回答的項目照舊是原話）；掉了人說的名字、編了名字、沒寫：照原話（存檔寫明為什麼）
            said = "zq_pkg 的 alpha 定義在哪？"
            for goal, used, why in (("在 zq_pkg 裡找 alpha 定義在哪", "在 zq_pkg 裡找 alpha 定義在哪", None),
                                    ("找 alpha 定義在哪", "", {"lost": ["zq_pkg"], "made": []}),
                                    ("在 zq_pkg/src_9 裡找 alpha 定義在哪", "", {"lost": [], "made": ["zq_pkg/src_9"]})):
                fake = FakeChat(gate=[lambda m, g=goal: pick(row, goal=g)])
                ollama.chat = fake
                d = agent.start_turn(said)
                task = json.loads(agent._program_reply)["action"]["task"]
                assert task["goal"] == (used or said) and task["items"] == [{"quote": said}] and fake.roles() == ["gate"], (goal, task)
                assert job_of(d)["goal"] == {"wrote": goal, "used": used, "why": why} and d.get("goal", "") == used, job_of(d)["goal"]
                assert json.loads(agent._program_reply)["thought"] == prompt_files.load(
                    "harness/gate.md", "program_task" if used else "program_task_raw", kind=row["label"])
                agent.set_current_task("（清掉）")
            # 接著前面問的：goal 帶進對話裡提過的名字（人這一句沒說）也算數——名字在先前的東西裡
            with agent.messages_lock:
                agent.messages += [{"role": "user", "content": "zq_hw 裡哪些檔宣告了 declare_parameter？"},
                                   {"role": "assistant", "content": json.dumps(say("zq_hw 有 3 個檔。"), ensure_ascii=False)}]
            fake = FakeChat(gate=[lambda m: pick(row, goal="在 zq_ros 裡找哪些檔宣告了 declare_parameter")])
            ollama.chat = fake
            agent.start_turn("那 zq_ros 呢？")
            assert json.loads(agent._program_reply)["action"]["task"]["goal"] == "在 zq_ros 裡找哪些檔宣告了 declare_parameter"
            agent.set_current_task("（清掉）")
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

        # ------------------------------------------------------------ 直接回、自己做；第一關只看目錄
        def t_modes():
            agent.run_tool({"thought": "", "reply": "", "action": {"command": "scripts/ls_cmd.py", "args": "agent_core"}})
            rid = agent.last_result_id
            agent._append_tool_use_index(rid, agent.last_result_file, "（測試）列出 agent_core")   # 長的結果提煉完才寫這一行（tool_summary）
            book, _ = gate.load(agent.base_path)
            what = {s["name"]: s["what"] for s in book["map"]["sections"]}
            with staged(["- 在追：「ZQ7 試跑」：派車 ✓ → 第 1 站…"]):
                seen = {}
                for action in (gate.DIRECT, gate.OWN):
                    fake = FakeChat(gate=[lambda m, a=action: pick(opt(a))], main=[say("好。")])
                    ollama.chat = fake
                    flows.gate_turn("現在在追哪一個？", None, [])
                    seen[action] = (actions(fake.first("main")), tail_of(fake.first("main")), tail_of(fake.first("gate")), system_of(fake.first("gate")))
            assert seen[gate.DIRECT][0] == [{"type": "null"}], seen[gate.DIRECT][0]
            kinds = [a.get("properties", {}) for a in seen[gate.OWN][0]]
            assert any("command" in p for p in kinds) and not any("task" in p for p in kinds), kinds
            listed = seen[gate.OWN][2]
            track_sec, note_sec, result_sec = section("背景的追蹤"), section("背景的通知"), section("檢索清單")
            assert f"- {track_sec}：1 行——{what[track_sec]}" in listed and f"- {note_sec}：沒有——{what[note_sec]}" in listed \
                and re.search(rf"- {result_sec}：[1-9] 行——", listed), listed
            none = gate.index_lines(book["map"], {})       # 先前的一行都沒有：只寫一句，不列五節各帶說明的「沒有」（2.240：照著說明硬湊）
            assert len(none) == 1 and none[0].startswith("- ") and not any(s["name"] in none[0] or s["what"] in none[0] for s in book["map"]["sections"]), \
                ("先前的都沒有：只寫一句", none)
            saved_msgs = agent.messages                   # 這段對話、存過的結果、背景、在等的都沒有時，第一關的提示裡只有那一句
            agent.messages = [m for m in saved_msgs if m["role"] == "system"]
            agent._tool_use_index_rows = lambda **kw: []
            try:
                with staged([]):
                    fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT))])
                    ollama.chat = fake
                    agent.start_turn("你好")
            finally:
                agent.messages = saved_msgs
                del agent._tool_use_index_rows
            empty_listed = tail_of(fake.first("gate"))
            assert none[0] in empty_listed and not any(f"- {s['name']}：" in empty_listed for s in book["map"]["sections"]), empty_listed
            # 背景的內容不給（只有目錄）；存過的結果的清單照舊（system prompt 的檢索清單、動態區的最新一筆：草案「system prompt 的檢索清單照舊」）
            assert "ZQ7" not in listed and "ZQ7" not in seen[gate.OWN][3] and f"#{rid}" in seen[gate.OWN][3], "第一次回覆只看目錄，不給背景的內容"
            assert "ZQ7" not in seen[gate.OWN][1] and f"- {track_sec}：1 行——" in seen[gate.OWN][1], "後面的回覆也只有目錄（內容挑了問先前的才載入）"
            assert prompt_files.load("harness/state_tail.md", "recall_open", rids="#0").split("\n")[0] not in seen[gate.OWN][1]
            # 第一次回覆在主 session 的同一段對話裡：system prompt 是主 session 的（有清單）、前面的對話都在、格式有 pick 與只寫 goal 的交辦；
            # 能用的就是這一回合的回覆，不再叫主模型；同一回合後面的回覆沒有 pick
            for action, first, roles in ((gate.DIRECT, pick(opt(gate.DIRECT), reply="你好！我在。"), ["gate"]),
                                         (gate.OWN, pick(opt(gate.OWN), command=("scripts/ls_cmd.py", "agent_core")), ["gate", "main"]),
                                         (gate.DIRECT, pick(opt(gate.DIRECT), reply="我來看看。", command=("scripts/ls_cmd.py", "agent_core")), ["gate", "main"]),
                                         (gate.OWN, pick(opt(gate.OWN)), ["gate", "main"])):     # 自己做卻寫交辦：對不上，t_kind
                fake = FakeChat(gate=[first], main=[say("好。")])
                ollama.chat = fake
                n0 = len(agent.messages)
                before = [{**m, "content": agent.get_system_prompt()} if m["role"] == "system" else dict(m) for m in agent.messages]
                events = []
                flows.gate_turn("你好", None, events)
                call = fake.first("gate")
                assert call["messages"][:n0] == before and len(call["messages"]) == n0 + 1 and call["messages"][n0]["role"] == "user" \
                    and call["messages"][n0]["content"].startswith("你好\n\n"), "同一段對話（第一次回覆接在前面的對話後面，人說的那一句接動態區）"
                assert prompt_files.load("harness/gate.md", "handbook", options="").split("\n")[0] in system_of(call)
                props = call["format"]["properties"]
                assert list(props)[:2] == ["reason", "pick"] and any(
                    (a.get("properties") or {}).get("task", {}).get("properties", {}).keys() == {"goal"} for a in props["action"]["anyOf"]), props
                assert fake.roles()[:len(roles)] == roles and fake.roles().count("gate") == 1, (action, first, fake.roles())
                if roles == ["gate"]:
                    assert replies(events) == [first["reply"]] and json.loads(agent.messages[-1]["content"])["pick"] == first["pick"], events
                else:
                    main = fake.first("main")
                    assert "pick" not in main["format"]["properties"], "同一回合後面的回覆沒有 pick"
                    kinds = [a.get("properties", {}) for a in actions(main)]
                    assert not any("task" in k for k in kinds) and (any("command" in k for k in kinds) == (action == gate.OWN)), (action, kinds)
                    if action == gate.OWN and first["action"] and "command" in first["action"]:
                        assert any(m["role"] == "assistant" and "scripts/ls_cmd.py" in m["content"] for m in agent.messages[n0:]) \
                            and any(m["role"] == "user" and m["content"].startswith("[tool result]") for m in agent.messages[n0:]), "第一次回覆的技能照做了"

        # ------------------------------------------------------------ 拓樸的來源：背景分成在追的與通知；這段對話
        def t_sources():
            from web_app import track
            st = {"problem": "讀不到事件資料庫", "trackings": [
                {"status": "tracking", "line": "「K5 試跑」：派車 ✓ → 第 1 站…", "notices": [{"at": 2, "text": "「K5 試跑」第 1 站 到站"}],
                 "reminders": [{"status": "waiting", "text": "第 2 站 到站", "said": "第二站到了跟我說"}, {"status": "said", "text": "第 1 站 到站", "said": ""}]},
                {"status": "done", "line": "「K4 試跑」：派車 ✓ → 第 1 站 ✓ → 完成", "notices": [{"at": 1, "text": "「K4 試跑」走完了"}], "reminders": []}]}

            class Svc:
                def state(self):
                    return st

                def pending_ask(self):
                    return None
            assert agent.background_status is track.status_lines, "網頁登記的背景現況就是 status_lines"
            saved = track._service.get("it")
            track._service["it"] = Svc()
            try:
                src = agent.map_sources()
            finally:
                if saved is None:
                    track._service.pop("it", None)
                else:
                    track._service["it"] = saved
            assert [r["text"] for r in src["背景的追蹤"]] == ["在追：「K5 試跑」：派車 ✓ → 第 1 站…", "└ 在等的提醒：第 2 站 到站（原話：第二站到了跟我說）",
                                                           "走完了：「K4 試跑」：派車 ✓ → 第 1 站 ✓ → 完成"], src["背景的追蹤"]
            assert [r["text"] for r in src["背景的通知"]] == ["通知：「K4 試跑」走完了", "通知：「K5 試跑」第 1 站 到站", "背景讀不到：讀不到事件資料庫"], src["背景的通知"]
            assert src["在等的對嗎"] == [], src["在等的對嗎"]
            # 這段對話：一句一行（人：／AI：），框架插入的與附圖的分析不算、AI 回的不是 JSON 不算，太長的截掉，只留最近的幾句
            long = "很長的一句" * 100
            keep = list(agent.messages)
            with agent.messages_lock:
                agent.messages[:] = [{"role": "system", "content": "（system）"}] + [
                    {"role": "user", "content": f"第 {k} 句"} if k % 2 else {"role": "assistant", "content": json.dumps(say(f"回第 {k} 句"), ensure_ascii=False)}
                    for k in range(1, 9)] + [{"role": "user", "content": "[tool result] 工具的結果"},
                                             {"role": "user", "content": long + "\n\n[vision result]\n圖上寫的"},
                                             {"role": "assistant", "content": "不是 JSON"}]
            try:
                dialog = [r["text"] for r in agent.map_sources()["這段對話"]]
            finally:
                with agent.messages_lock:
                    agent.messages[:] = keep
            assert len(dialog) == GATE_DIALOG_LINES and dialog[:-1] == ["AI：回第 4 句", "人：第 5 句", "AI：回第 6 句", "人：第 7 句", "AI：回第 8 句"][-(GATE_DIALOG_LINES - 1):], dialog
            assert dialog[-1].startswith("人：很長的一句") and len(dialog[-1]) == GATE_LINE_CHARS and dialog[-1].endswith("…") \
                and "圖上寫的" not in "".join(dialog) and "工具的結果" not in "".join(dialog), dialog[-1]

        # ------------------------------------------------------------ 問先前的：載入、照先前的答、三種結果
        def t_recall():
            row = opt(gate.MAP)
            dom = opt(gate.TASK, n=0)
            track_sec, note_sec = section("背景的追蹤"), section("背景的通知")
            book, _ = gate.load(agent.base_path)
            said = "K5 到哪了？"
            recall_head = prompt_files.load("harness/gate.md", "recall_ask", lines="").split("\n")[0]
            # 答到了：第一次回覆只看目錄、程式照「要看」載入、在同一段對話裡再問一次照那一行答，程式直接回（不再叫主模型）
            with staged(BG):
                fake = FakeChat(gate=[lambda m: pick(row)], recall=[cite("在追：「K5 試跑」", "K5 在第 2 站 6 號點，到站中。")])
                ollama.chat = fake
                events = []
                assert flows.gate_turn(said, None, events) is False
                assert fake.roles() == ["gate", "recall"], fake.roles()
                first = fake.first("gate")["messages"]
                listed = tail_of(fake.first("gate"))
                assert f"- {track_sec}：3 行——" in listed and f"- {note_sec}：2 行——" in listed, listed
                assert not any(w in m["content"] for m in first for w in ("第 1 站 3 號點", "E_TEST_HOLD", "事件資料庫連不上")), "第一次回覆只看目錄"
                rc = fake.first("recall")["messages"]
                assert rc[:-3] == first[:-1] and rc[-3] == {"role": "user", "content": said} and rc[-2]["role"] == "assistant" \
                    and json.loads(rc[-2]["content"])["pick"] == [row["id"]] and rc[-1]["role"] == "system", "同一段對話：人說的那一句、第一次回覆、程式的話（系統）"
                shown = rc[-1]["content"]
                assert shown.startswith(recall_head) and f"〈{track_sec}〉" in shown and "└ 在等的提醒：第 2 站 6 號點 這站做完" in shown \
                    and "背景讀不到：事件資料庫連不上" in shown, shown
                assert replies(events) == ["K5 在第 2 站 6 號點，到站中。"] and not [e for e in events if e["channel"] == "gate"], events
                job = last_job()
                loaded, n = job["loaded"], job["answer"]["lines"][0]
                assert [x["n"] for x in loaded] == list(range(1, len(loaded) + 1)) and loaded[n - 1]["section"] == track_sec \
                    and loaded[n - 1]["text"].startswith("在追：「K5 試跑」"), loaded
                order = [s["name"] for s in book["map"]["sections"] if s["name"] in row["look"]]
                got = list(dict.fromkeys(x["section"] for x in loaded))
                assert {track_sec, note_sec} <= set(got) and got == [s for s in order if s in got], (got, order)
                assert job["decision"]["case"] == gate.FOUND and job["decision"]["cited"] == [n] and job["decision"]["answer"] == "K5 在第 2 站 6 號點，到站中。" \
                    and job["answer"]["error"] is None and "recheck" not in job, job
                assert any(e["channel"] == "progress" and f"照第 {n} 行" in e["text"] for e in events), events
                assert agent.last_reply_program and agent.messages[-2] == {"role": "user", "content": said} \
                    and json.loads(agent.messages[-1]["content"])["reply"] == "K5 在第 2 站 6 號點，到站中。", agent.messages[-2:]
                assert [c["role"] for c in calls_of(job["id"])] == ["first", "answer"]
            # 載入的剛好是「要看」那幾節；那幾節一行都沒有：答案不可能在先前的東西裡，程式不載入、在同一段對話裡交回一次重挑（程式的話寫明），
            # 照重挑的做；重挑還是問先前的：列按鈕（主 session 自己做、每個領域，附理由）
            put(handbook, good.replace(look_line, f"- 要看：{note_sec}"))
            try:
                with staged(BG):
                    fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP))], recall=[cite("E_TEST_HOLD", "出事了：E_TEST_HOLD。")])
                    ollama.chat = fake
                    d = agent.start_turn("剛剛那個錯誤是什麼")
                    shown = tail_of(fake.first("recall"))
                    assert [x["section"] for x in job_of(d)["loaded"]] == [note_sec, note_sec] and "第 1 站 3 號點" not in shown, shown
                    assert d["case"] == gate.FOUND, d
                    flows.run_turn([])
                none_note = prompt_files.load("harness/gate.md", "recheck_none", kind=row["label"])
                with staged([]):
                    # 重挑時格式不給問先前的那一行（程式翻過了）；還挑（假的 AI 不照格式）程式不收、再問一次，還是不行列按鈕問人交給哪裡查
                    fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP)), lambda m: pick(opt(gate.MAP))])
                    ollama.chat = fake
                    n0 = len(agent.messages)
                    d = agent.start_turn("剛剛那個錯誤是什麼")
                    mine = [o for o in opts() if o["action"] in (gate.OWN, gate.TASK)]
                    assert fake.roles() == ["gate", "gate", "gate"] and d["action"] == gate.BUTTONS and d["case"] == gate.MISSING and len(agent.messages) == n0, (fake.roles(), d)
                    again = fake.calls[1]["messages"]
                    assert again[-3]["content"] == "剛剛那個錯誤是什麼" and again[-2]["role"] == "assistant" and again[-1]["role"] == "system" \
                        and again[-1]["content"].startswith(none_note) and row["label"] in none_note, ("交回重挑是程式的話（系統），寫明這次不能再挑哪一種", again[-3:])
                    assert fake.calls[1]["format"]["properties"]["pick"]["items"]["enum"] == [o["id"] for o in opts() if o["action"] != gate.MAP] \
                        and fake.calls[0]["format"]["properties"]["pick"]["items"]["enum"] == [o["id"] for o in opts()], "重挑的格式不給問先前的那一行"
                    assert fake.calls[2]["messages"][-1]["role"] == "system" and fake.calls[2]["messages"][-1]["content"].startswith("上一次回的不能用")
                    assert [b["id"] for b in d["buttons"]] == [o["id"] for o in mine] and [b["reason"] for b in d["buttons"]] == [o["why"] for o in mine] \
                        and d["ask"] == gate.ASKS[gate.MISSING], d
                    job = job_of(d)
                    assert job["loaded"] == [] and "answer" not in job and job["recheck"]["note"] == none_note and job["recheck"]["pick"] == [] \
                        and job["recheck"]["error"], job
                    assert [c["role"] for c in calls_of(d["job"])] == ["first", "recheck", "recheck"]
                    # 重挑了不清楚：一樣列按鈕問人交給哪裡查（程式翻過了，不再列問先前的與一般對話）
                    fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP)), lambda m: pick(opt(gate.BUTTONS))])
                    ollama.chat = fake
                    d = agent.start_turn("剛剛那個錯誤是什麼")
                    assert fake.roles() == ["gate", "gate"] and d["action"] == gate.BUTTONS and d["case"] == gate.MISSING \
                        and [b["id"] for b in d["buttons"]] == [o["id"] for o in mine] and d["ask"] == gate.ASKS[gate.MISSING], (fake.roles(), d)
                    # 重挑了別的：照重挑的做（一般對話：重挑的回覆就是這一回合的回覆）
                    fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP)), lambda m: pick(opt(gate.DIRECT), reply="還沒有出過錯。")])
                    ollama.chat = fake
                    events = []
                    flows.gate_turn("剛剛那個錯誤是什麼", None, events)
                    assert fake.roles() == ["gate", "gate"] and replies(events) == ["還沒有出過錯。"], (fake.roles(), events)
                    assert last_job()["decision"]["action"] == gate.DIRECT and last_job()["recheck"]["pick"] == [opt(gate.DIRECT)["id"]], last_job()["decision"]
            finally:
                put(handbook, good)
            # 人說的名字先前的東西裡都沒有：交回重挑（程式的話寫明沒有哪個名字），重挑了領域照第一次寫的交辦（goal 核對過）
            with staged(BG):
                said9 = "K9 到哪了？"
                fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(dom, goal="查 K9 現在到哪一站")])
                ollama.chat = fake
                d = agent.start_turn(said9)
                note = prompt_files.load("harness/gate.md", "recheck_names", names="K9", kind=row["label"])
                assert fake.roles() == ["gate", "gate"] and tail_of(fake.calls[1]).startswith(note) and fake.calls[1]["messages"][-1]["role"] == "system", \
                    (fake.roles(), fake.calls[1]["messages"][-1]["role"], tail_of(fake.calls[1])[:200])
                assert d["action"] == gate.TASK and d["domain"] == dom["domain"] and d["missing"] == ["K9"] and d["goal"] == "查 K9 現在到哪一站", d
                task = json.loads(agent._program_reply)["action"]["task"]
                assert task["goal"] == "查 K9 現在到哪一站" and task["items"] == [{"quote": said9}], task
                job = job_of(d)
                assert job["recheck"]["missing"] == ["K9"] and job["recheck"]["note"] == note and "answer" not in job and job["loaded"], job
                agent.set_current_task("（清掉）")
            # 照先前的答的出處程式核對：沒有的編號、沒有出處的答案不收，再問一次；還是不行算沒寫到。按了「主 session 自己做」照那一種做
            with staged(BG):
                fake = FakeChat(gate=[lambda m: pick(row)], recall=[{"reason": "（測試）", "lines": [99], "answer": "在第 9 站"},
                                                                    {"reason": "（測試）", "lines": [], "answer": "在第 9 站"}])
                ollama.chat = fake
                n0 = len(agent.messages)
                d = agent.start_turn(said)
                assert fake.roles() == ["gate", "recall", "recall"] and d["action"] == gate.BUTTONS and d["case"] == gate.MISSING \
                    and len(agent.messages) == n0, (fake.roles(), d)
                again = fake.calls[2]["messages"]
                assert again[-2]["role"] == "assistant" and again[-1]["content"].startswith("上一次回的不能用") and "[99]" in again[-1]["content"], again[-2:]
                job = job_of(d)
                assert job["answer"]["lines"] == [] and job["answer"]["answer"] == "" and "answer 有寫" in job["answer"]["error"], job["answer"]
                fake = FakeChat(main=[say("我用自己的技能看看。")])
                ollama.chat = fake
                events = []
                flows.gate_choose_turn(d["job"], opt(gate.OWN)["id"], events)
                assert fake.roles() == ["main"] and agent.messages[n0] == {"role": "user", "content": said} and replies(events) == ["我用自己的技能看看。"], \
                    (fake.roles(), events)
            # 照的那幾行沒有人問的名字：不算答到（待辦 #99：拿到一行就拿它來湊——問 K4 照寫著 K5 的那一行答），照挑的另一個做、沒有就列按鈕；
            # 照的是寫著 K4 的那一行才算答到
            with staged(BG):
                for first, line, want in ((pick(row), "在追：「K5 試跑」", (gate.BUTTONS, gate.MISSING, ["K4"])),
                                          (pick(row, dom), "在追：「K5 試跑」", (gate.TASK, gate.MISSING, ["K4"])),
                                          (pick(row), "走完了：「K4 試跑」", (gate.MAP, gate.FOUND, None))):
                    fake = FakeChat(gate=[lambda m, f=first: f], recall=[cite(line, "照那一行答的。")])
                    ollama.chat = fake
                    d = agent.start_turn("K4 走完了嗎？")
                    assert fake.roles() == ["gate", "recall"] and (d["action"], d["case"], d.get("unnamed")) == want, (line, d)
                    assert job_of(d)["decision"].get("unnamed") == want[2]
                    agent.set_current_task("（清掉）")
            # 指著存過的結果、答案在那一筆裡面：交給主模型打開（有技能、不能交辦、動態區寫明哪一筆）
            agent.run_tool({"thought": "", "reply": "", "action": {"command": "scripts/ls_cmd.py", "args": "agent_core"}})
            rid = agent.last_result_id
            agent._append_tool_use_index(rid, agent.last_result_file, "（測試）列出 agent_core 的檔案")
            # AI 照存檔時寫的那一句寫了答案也不收：照的是存過的結果就一律打開（2.240）
            for written in ("", "那一筆是 agent_core 的檔案，共幾個。"):
                with staged([]):
                    fake = FakeChat(gate=[lambda m: pick(row)], recall=[cite(f"#{rid}（", written)], main=[say("那一筆是 agent_core 的檔案清單。")])
                    ollama.chat = fake
                    events = []
                    flows.gate_turn("剛剛列的那些再說一次", None, events)
                    assert fake.roles()[:3] == ["gate", "recall", "main"], (written, fake.roles())
                    job = last_job()
                    assert job["decision"]["case"] == gate.OPEN and [str(r) for r in job["decision"]["open"]] == [str(rid)], (written, job["decision"])
                    assert replies(events) == ["那一筆是 agent_core 的檔案清單。"] and not agent.last_reply_program, (written, events)
                    main = fake.first("main")
                    kinds = [a.get("properties", {}) for a in actions(main)]
                    assert any("command" in p for p in kinds) and not any("task" in p for p in kinds) and "pick" not in main["format"]["properties"], kinds
                    assert prompt_files.load("harness/state_tail.md", "recall_open", rids=f"#{rid}") in main["messages"][-1]["content"]
                    fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT))])
                    ollama.chat = fake
                    agent.start_turn("好")
                    assert agent._gate_open is None, "下一句就不再寫「照先前的找到的」"
            # 人說的名字抽屜那幾行沒有、在存過的結果的內容裡（那一行只寫存檔時的一句）：程式直接交給主模型打開那一筆，不交回、不多問一次
            # （〈role〉拆乾淨的第 6 項：「那 tb7 的座標」）；有名字哪裡都沒有才交回重挑，程式的話只寫那個名字
            with staged([]):
                said_in = "剛剛列的那些裡有 domain_session.py 嗎？"
                fake = FakeChat(gate=[lambda m: pick(row)], main=[say("有，domain_session.py 在那一筆的清單裡。")])
                ollama.chat = fake
                events = []
                flows.gate_turn(said_in, None, events)
                assert fake.roles()[:2] == ["gate", "main"] and "recall" not in fake.roles(), fake.roles()
                job = last_job()
                assert job["inside"] == {"domain_session.py": rid} and "recheck" not in job and "answer" not in job, job
                assert job["decision"]["case"] == gate.OPEN and [str(r) for r in job["decision"]["open"]] == [str(rid)], job["decision"]
                assert prompt_files.load("harness/state_tail.md", "recall_open", rids=f"#{rid}") in fake.first("main")["messages"][-1]["content"]
                assert replies(events) == ["有，domain_session.py 在那一筆的清單裡。"], events
                fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(opt(gate.DIRECT), reply="沒有 zz_none.py。")])
                ollama.chat = fake
                d = agent.start_turn("剛剛列的那些裡有 domain_session.py 跟 zz_none.py 嗎？")
                assert fake.roles() == ["gate", "gate"] and d["missing"] == ["zz_none.py"], (fake.roles(), d)
                assert tail_of(fake.calls[1]).startswith(prompt_files.load("harness/gate.md", "recheck_names", names="zz_none.py", kind=row["label"])), \
                    tail_of(fake.calls[1])[:200]
                agent.set_current_task("（清掉）")
            # 同時挑了領域：答到了答案下面多「去<領域>查最新的」（附理由），按了是新的一回合、主 session 在同一段對話裡寫 goal 交辦；說了別的就過期
            with staged(BG):
                fake = FakeChat(gate=[lambda m: pick(row, dom)], recall=[cite("在追：「K5 試跑」", "K5 在第 2 站。")])
                ollama.chat = fake
                events = []
                flows.gate_turn(said, None, events)
                box = [e for e in events if e["channel"] == "gate"]
                assert fake.roles() == ["gate", "recall"] and replies(events) == ["K5 在第 2 站。"] and len(box) == 1, (fake.roles(), events)
                assert events.index(box[0]) > max(i for i, e in enumerate(events) if e["channel"] == "chat"), "按鈕在答案下面"
                b = box[0]["buttons"]
                assert [x["text"] for x in b] == [f"去{dom['title']}查最新的"] and b[0]["id"] == dom["id"] and box[0]["text"] == gate.ASKS[gate.FOUND] \
                    and box[0]["title"] == "🧭 要現在的嗎？", box
                assert track_sec in b[0]["reason"] and dom["why"] in b[0]["reason"], b[0]["reason"]
                agent.turn_tool_runs = 5
                fake = FakeChat(goal=[{"reason": "（測試）", "goal": "查 K5 試跑現在到哪一站"}])
                ollama.chat = fake
                d = agent.gate_choose(box[0]["job"], b[0]["id"])
                assert d["action"] == gate.TASK and d["domain"] == dom["domain"] and agent.turn_tool_runs == 0 and fake.roles() == ["goal"], (d, fake.roles())
                asked = fake.first("goal")["messages"]
                assert asked[-2] == {"role": "user", "content": said} and asked[-1]["role"] == "system" \
                    and asked[-1]["content"].startswith(prompt_files.load("harness/gate.md", "goal_ask", label=f"去{dom['title']}查最新的")), \
                    ("要它寫 goal 的是人說的那一句後面另一則程式的話（系統）", asked[-2:])
                task = json.loads(agent._program_reply)["action"]["task"]
                assert task["goal"] == "查 K5 試跑現在到哪一站" and task["items"] == [{"quote": said}] and agent.messages[-1] == {"role": "user", "content": said}, task
                pressed = job_of(box[0])["pressed"][-1]
                assert pressed["text"] == f"去{dom['title']}查最新的" and pressed["goal"]["used"] == "查 K5 試跑現在到哪一站" \
                    and [c["role"] for c in calls_of(box[0]["job"])] == ["first", "answer", "goal"], pressed
                assert agent.gate_choose(box[0]["job"], b[0]["id"]) is None
                agent.set_current_task("（清掉）")
                fake = FakeChat(gate=[lambda m: pick(row, dom)], recall=[cite("在追：「K5 試跑」", "K5 在第 2 站。")])
                ollama.chat = fake
                d = agent.start_turn(said)
                flows.run_turn([])
                fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT))])
                ollama.chat = fake
                agent.start_turn("謝謝")
                assert d["buttons"] and agent.gate_choose(d["job"], d["buttons"][0]["id"]) is None, "說了別的，答案下面的按鈕就過期"
                # 答不到：照挑的另一個做（領域就交辦；第一次回覆沒寫 goal 照原話）
                fake = FakeChat(gate=[lambda m: pick(row, dom)])
                ollama.chat = fake
                d = agent.start_turn("K5 的車是哪一台？")
                assert fake.roles() == ["gate", "recall"] and d["action"] == gate.TASK and d["case"] == gate.MISSING and d["domain"] == dom["domain"], d
                assert json.loads(agent._program_reply)["action"]["task"]["goal"] == "K5 的車是哪一台？"
                agent.set_current_task("（清掉）")
                # 「不清楚」的按鈕裡按了問先前的：也照先前的答（存在按的那一筆；沒有第一次回覆，不交回重挑）
                fake = FakeChat(gate=["RAW:x", "RAW:y"], recall=[cite("在追：「K5 試跑」", "K5 在第 2 站。")])
                ollama.chat = fake
                d = agent.start_turn(said)
                assert d["case"] == gate.UNMATCHED, d
                events = []
                flows.gate_choose_turn(d["job"], row["id"], events)
                job = job_of(d)
                assert fake.roles() == ["gate", "gate", "recall"] and replies(events) == ["K5 在第 2 站。"], (fake.roles(), events)
                rc = fake.first("recall")["messages"]
                assert rc[-2] == {"role": "user", "content": said} and rc[-1]["content"].startswith(recall_head), "按鈕按的：人說的那一句後面直接是程式的話"
                assert job["pressed"][-1]["answer"]["answer"] == "K5 在第 2 站。" and job["pressed"][-1]["loaded"], job["pressed"]
                assert [c["role"] for c in calls_of(d["job"])] == ["first", "first", "answer"]
                # 按了問先前的、人說的名字先前的東西裡沒有：不交回（沒有第一次回覆），照沒寫到列按鈕
                fake = FakeChat(gate=["RAW:x", "RAW:y"])
                ollama.chat = fake
                d = agent.start_turn(said9)
                events = []
                flows.gate_choose_turn(d["job"], row["id"], events)
                box = [e for e in events if e["channel"] == "gate"]
                assert fake.roles() == ["gate", "gate"] and len(box) == 1 and box[0]["text"] == gate.ASKS[gate.MISSING], (fake.roles(), events)
                # 按了領域、寫不出 goal（兩次都空的）：照原話交辦
                fake = FakeChat(gate=["RAW:x", "RAW:y"])
                ollama.chat = fake
                d = agent.start_turn(said)
                fake = FakeChat()
                ollama.chat = fake
                d2 = agent.gate_choose(d["job"], dom["id"])
                assert fake.roles() == ["goal", "goal"] and d2["action"] == gate.TASK and json.loads(agent._program_reply)["action"]["task"]["goal"] == said, \
                    (fake.roles(), d2)
                assert job_of(d)["pressed"][-1]["goal"]["error"] and job_of(d)["pressed"][-1]["goal"]["used"] == "", job_of(d)["pressed"]
                agent.set_current_task("（清掉）")

        # ------------------------------------------------------------ 每一句存一筆
        def t_log():
            fake = FakeChat(gate=["RAW:不對", lambda m: pick(opt(gate.DIRECT))], main=[say("你好！")])
            ollama.chat = fake
            decision = agent.start_turn("你好")
            flows.run_turn([])
            job = job_of(decision)
            files = ("harness/gate.md", "harness/system_prompt.md", "AGENT.md")      # 主 session 挑的時候看的提示（照這個順序）
            texts = []
            for rel in files:
                with open(os.path.join(tmp, "prompts", rel), encoding="utf-8") as f:
                    texts.append(f.read())
            prompt = hashlib.sha1("".join(texts).encode("utf-8")).hexdigest()[:12]
            assert job["said"] == "你好" and job["model"] == agent.model and job["versions"] == {
                "handbook": knowledge.front(good)[0]["version"], "map": knowledge.front(good_map)[0]["version"], "prompt": prompt}, job
            book, _ = gate.load(agent.base_path)
            for rel in files:                          # 主 session 挑的時候看的提示每一份都算進版本：改一個字版本就變
                path = os.path.join(tmp, "prompts", rel)
                with open(path, encoding="utf-8") as f:
                    orig = f.read()
                put(path, orig + "\n")
                try:
                    assert gate.version(book)["prompt"] != prompt, rel
                finally:
                    put(path, orig)
            assert gate.version(book)["prompt"] == prompt
            assert len(job["index"]) == len(book["map"]["sections"]) and all(x.startswith("- ") for x in job["index"]), job["index"]
            assert [o["id"] for o in job["options"]] == [o["id"] for o in opts()] and set(job["options"][0]) == {"id", "kind", "action", "domain", "label", "text"}
            assert job["ai"]["pick"] == [opt(gate.DIRECT)["id"]] and job["ai"]["reason"] == "（測試）" and job["ai"]["error"] is None and job["ai"]["ms"] >= 0 \
                and json.loads(job["ai"]["raw"])["pick"] == [opt(gate.DIRECT)["id"]], job["ai"]
            assert {k: job["decision"][k] for k in ("action", "case", "kind")} == {"action": gate.DIRECT, "case": None, "kind": opt(gate.DIRECT)["kind"]}, job["decision"]
            assert job["pressed"] == [] and not {"loaded", "recheck", "answer", "goal", "calls", "state"} & set(job), job
            calls = calls_of(decision["job"])
            assert [c["role"] for c in calls] == ["first", "first"] and all(c["model"] == agent.model and c["ms"] >= 0 for c in calls), calls
            assert calls[0]["raw"] == "不對" and calls[0]["error"] and calls[1]["error"] is None \
                and json.loads(calls[1]["raw"])["pick"] == [opt(gate.DIRECT)["id"]], calls
            sent = [c["messages"] for c in calls]
            assert all(m[0]["role"] == "system" and prompt_files.load("harness/gate.md", "handbook", options="").split("\n")[0] in m[0]["content"] for m in sent)
            assert sent[0][-1]["content"].startswith("你好\n\n") and sent[1][-3]["content"] == "你好" and sent[1][-2] == {"role": "assistant", "content": "不對"} \
                and sent[1][-1]["content"].startswith("上一次回的不能用") and sent[1][-1]["role"] == "system", "送出的全文：同一段對話、再問一次接上前一次的原文與程式的話（系統）"

        # ------------------------------------------------------------ 一句話一份（框架討論紀錄〈成長〉；待辦 #114）
        def t_cases():
            # 每一句話從第一關到最後回給人的那一則串成一行（logs/cases/<年月>.jsonl）、👍／👎 記在同一個編號、有問題的整包過程留下來不刪（agent_core/cases.py）；
            # 不叫 AI、不進對話；寫不進去只放一則通知、照樣回答
            from http.server import ThreadingHTTPServer
            from web_app import server
            from agent_core import cases
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            url, root = f"http://127.0.0.1:{httpd.server_address[1]}", os.path.join(tmp, "logs", "cases")

            def call(p, body, raw=False):
                req = urllib.request.Request(url + p, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(req, timeout=30) as r:
                        text = r.read().decode("utf-8")
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read().decode("utf-8"))
                return (200, json.loads(text)) if raw else [m["event"] for m in map(json.loads, filter(str.strip, text.splitlines())) if m.get("type") == "event"]

            def lines():
                out = []
                for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
                    if name.endswith(".jsonl"):
                        with open(os.path.join(root, name), encoding="utf-8") as f:
                            out += [json.loads(x) for x in f if x.strip()]
                return out

            def kept(jid):
                return sorted(os.path.relpath(os.path.join(d, f), os.path.join(root, jid)) for d, _, fs in os.walk(os.path.join(root, jid)) for f in fs)
            shutil.rmtree(root, ignore_errors=True)
            try:
                # 一般的一句：最後一個事件之前給編號（網頁在回覆下面放 👍／👎）、記一行；沒有問題的不留過程；不叫 AI、對話跟沒有它一樣
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="你好！")])
                n = len(agent.messages)
                got = call("/api/send", {"message": "你好"})
                case = [e for e in got if e["channel"] == "case"]
                assert replies(got) == ["你好！"] and len(case) == 1 and fake.roles() == ["gate"] and len(agent.messages) == n + 2, got
                jid = case[0]["id"]
                one, = lines()
                assert {k: one[k] for k in ("id", "kind", "said", "model", "label", "action", "jobs", "skills", "reply", "flags")} == {
                    "id": jid, "kind": "turn", "said": "你好", "model": agent.model, "label": opt(gate.DIRECT)["label"], "action": gate.DIRECT,
                    "jobs": {"gate_jobs": [jid]}, "skills": [], "reply": "你好！", "flags": []} and one["sec"] >= 0 and one["version"] == "", one
                assert cases.CASE_ID.fullmatch(jid) and agent.gate_store().load(jid)["said"] == "你好" and kept(jid) == [], (jid, kept(jid))
                # 自己做、用了技能：技能、過了沒、#編號與存檔記著；👎（可以寫哪裡不對）之後那一句的過程與工具結果留下來；👍 只記一行；按了可以改
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.OWN), command=("scripts/ls_cmd.py", "."))], main=[say("有這些檔案。")])
                jid2 = [e for e in call("/api/send", {"message": "列出這個資料夾"}) if e["channel"] == "case"][0]["id"]
                turn2 = lines()[-1]
                assert turn2["id"] == jid2 and [(s["name"], s["ok"]) for s in turn2["skills"]] == [("list_dir", True)] and turn2["reply"] == "有這些檔案。" \
                    and turn2["flags"] == [] and kept(jid2) == [], turn2
                assert call("/api/feedback", {"id": jid2, "good": True}, raw=True) == (200, {"ok": True}) and kept(jid2) == []
                assert call("/api/feedback", {"id": jid2, "good": False, "text": "  少了 a.txt\n這個  "}, raw=True) == (200, {"ok": True})
                marks = [(x["good"], x["text"]) for x in lines() if x["kind"] == "feedback" and x["id"] == jid2]
                assert marks == [(True, ""), (False, "少了 a.txt 這個")], marks
                files = kept(jid2)
                assert os.path.join("gate_jobs", jid2, "job.json") in files and os.path.join("tool_results", turn2["skills"][0]["file"]) in files, files
                for bad in ("20200101_000000", "../gate_jobs", ""):
                    assert call("/api/feedback", {"id": bad, "good": False}, raw=True) == (404, {"error": "找不到這一句的紀錄"}), bad
                # 列按鈕問人的：先記一行（有問題、過程留下來、不放 👍／👎）；按了照那一種做完再記一行，同一個編號
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("做好了。")])
                got = call("/api/send", {"message": "處理一下那個"})
                box = next(e for e in got if e["channel"] == "gate")
                assert not [e for e in got if e["channel"] == "case"] and lines()[-1]["flags"] == [cases.ASKED] and lines()[-1]["id"] == box["job"] \
                    and os.path.join("gate_jobs", box["job"], "job.json") in kept(box["job"]), lines()[-1]
                got = call("/api/gate", {"job": box["job"], "id": opt(gate.OWN)["id"]})
                last = lines()[-1]
                assert [e["id"] for e in got if e["channel"] == "case"] == [box["job"]] and (last["id"], last["action"], last["reply"], last["flags"]) == (
                    box["job"], gate.OWN, "做好了。", []), last
                # 寫不進去：照樣回答、放一則通知、沒有 👍／👎 以外的影響
                shutil.move(root, root + "_away")
                put(root, "不是資料夾")
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="你好！")])
                req = urllib.request.Request(url + "/api/send", data=json.dumps({"message": "你好"}).encode("utf-8"), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    sent = [json.loads(x) for x in r.read().decode("utf-8").splitlines() if x.strip()]
                assert replies([m["event"] for m in sent if m.get("type") == "event"]) == ["你好！"] \
                    and "紀錄寫不進去" in json.dumps(sent, ensure_ascii=False), ("寫不進去：照樣回答，右欄有一則通知", sent)
                os.remove(root)
                shutil.move(root + "_away", root)
                # 網頁本身（這台有 Chrome 時）：👍／👎 只在最後那一則 AI 回覆下面；👎 寫一句按 Enter、👍 直接記；都送到同一個編號
                from evals import browser
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_cases 的網頁本身那一段略過）")
                else:
                    page = browser.Page(chrome, os.path.join(tmp, "browser_cases"))
                    try:
                        page.go(url, ready="typeof sendMessage === 'function'")
                        ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="第一則。"), lambda m: pick(opt(gate.DIRECT), reply="第二則。")])
                        rows = "[...chatLog.querySelectorAll('.entry.assistant')].map(e => [e.children[1].textContent, e.querySelectorAll('.feedback button').length])"
                        for k, text in enumerate(("你好", "再說一次"), 1):
                            page.js(f"msgBox.value = '{text}'; sendMessage(); 1")
                            got = page.until(f"{rows}.length === {k} && {rows}[{k - 1}][1] === 2 && {rows}", what="回覆下面的 👍／👎")
                        assert got == [["第一則。", 2], ["第二則。", 2]], got
                        n_line = len(lines())
                        page.js("[...chatLog.querySelectorAll('.feedback')][1].querySelectorAll('button')[1].click(); 1")
                        page.js("(() => { const b = chatLog.querySelector('.feedback input'); b.value = '答非所問'; "
                                "b.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'})); return 1; })()")
                        page.until("[...chatLog.querySelectorAll('.feedback')][1].textContent.includes('記下了')", what="👎 記下了")
                        page.js("[...chatLog.querySelectorAll('.feedback')][0].querySelectorAll('button')[0].click(); 1")
                        page.until("[...chatLog.querySelectorAll('.feedback')][0].textContent.includes('記下了')", what="👍 記下了")
                        turns = [x["id"] for x in lines() if x["kind"] == "turn"][-2:]
                        assert [(x["id"], x["good"], x["text"]) for x in lines()[n_line:]] == [(turns[1], False, "答非所問"), (turns[0], True, "")], lines()[n_line:]
                        on = "[...chatLog.querySelectorAll('.feedback')].map(r => [...r.querySelectorAll('button')].map(b => b.classList.contains('on')))"
                        assert page.js(on) == [[True, False], [False, True]] and page.js("chatLog.querySelectorAll('.feedback input').length") == 0, page.js(on)
                    finally:
                        page.close()
            finally:
                httpd.shutdown()

        # ------------------------------------------------------------ 真模型量測（evals/gate/run.py）本身
        def t_run():
            out = os.path.join(tmp, "run_fake")
            env = dict(os.environ, OLLAMA_HOST="127.0.0.1:9", AGENT_PERF_LOG="0")
            proc = subprocess.run([sys.executable, "-B", os.path.join(HERE, "run.py"), "--fake", "--runs", "1", "--out", out],
                                  capture_output=True, text=True, timeout=300, env=env)
            assert proc.returncode == 0, (proc.stdout[-1500:], proc.stderr[-1500:])
            with open(os.path.join(out, "runs.jsonl"), encoding="utf-8") as f:
                rows = [json.loads(x) for x in f]
            assert rows and all(r["ok"] for r in rows), [r for r in rows if not r["ok"]]
            assert {r["group"] for r in rows} == {"原本", "接著問", "沒看過"}, {r["group"] for r in rows}
            assert all(r["ai_calls"] == {gate.PROGRAM: 0, gate.MAP: 2}.get(r["want_action"], 1) + r["returns"] for r in rows), \
                [(r["said"], r["ai_calls"], r["returns"]) for r in rows]
            recalled = [r for r in rows if r["want_action"] == gate.MAP]
            assert recalled and all(r["cited"] and r["answer_ms"] for r in recalled), recalled
            assert {r["case"] for r in recalled} == {gate.FOUND, gate.OPEN}, "答到了、交給主 session 打開兩種都走過"
            back = [r for r in rows if r["returns"]]
            assert [r["said"] for r in back] == ["那 S2 呢？"] and back[0]["first"] == [opt(gate.MAP)["label"]] and back[0]["missing"] == ["S2"] \
                and back[0]["repick"] == [opt(gate.TASK, domain="rmf_dispatch")["label"]] and back[0]["recheck_ms"], back
            assert all((r["goal"] or {}).get("used") for r in rows if r["group"] == "接著問" and r["want_action"] == gate.TASK), rows
            assert len(os.listdir(os.path.join(out, "jobs", "fake"))) == len(rows)
            with open(os.path.join(out, "report.md"), encoding="utf-8") as f:
                text = f.read()
            assert "交回 1 次：問先前的 → 領域的事：" in text and "先前的東西裡沒有 S2" in text, text[-2000:]
            check = ("import sys; sys.path.insert(0, sys.argv[1]); import run\n"
                     "w = {'action': '交辦', 'domain': 'rmf_dispatch'}\n"
                     "assert run.judge(w, {'action': '交辦', 'domain': 'robotics_infra'}, [], 1) == (False, '第一個挑的領域是 robotics_infra')\n"
                     "assert run.judge(w, {'action': '列按鈕', 'domain': None}, [], 1) == (False, '做法是 列按鈕；第一個挑的領域是 —')\n"
                     "assert run.judge({**w, 'keep_confirm': True}, {'action': '交辦', 'domain': 'rmf_dispatch'}, [('c1', True)], 1)[0] is False\n"
                     "assert run.judge({'action': '程式', 'answer': True}, {'action': '程式'}, [('c1', True)], 1) == (False, '叫了 AI 1 次')\n"
                     "assert run.judge({'action': '程式', 'answer': True}, {'action': '程式'}, [('c1', False)], 0)[0] is False\n"
                     "assert run.judge(w, {'action': '交辦', 'domain': 'rmf_dispatch'}, [], 1) == (True, '')\n"
                     "g = {**w, 'goal': ('S2', ('到哪', '進度'))}\n"
                     "d = {'action': '交辦', 'domain': 'rmf_dispatch'}\n"
                     "assert run.judge(g, d, [], 1, (), {'wrote': '查 S2 的進度', 'used': '查 S2 的進度', 'why': None}) == (True, '')\n"
                     "assert run.judge(g, d, [], 1, (), {'wrote': '查 s2 到 哪', 'used': '查 s2 到 哪', 'why': None})[0] is True\n"
                     "assert run.judge(g, d, [], 1, (), {'wrote': '查第 2 站', 'used': '', 'why': {'lost': ['S2'], 'made': []}}) == (False, '要做什麼照原話（掉了 S2）')\n"
                     "assert run.judge(g, d, [], 1, (), None) == (False, '要做什麼照原話（沒有寫要做什麼）')\n"
                     "assert run.judge(g, d, [], 1, (), {'wrote': '查 S2', 'used': '查 S2', 'why': None})[0] is False\n"
                     "m = {'action': '照地圖回', 'cite': ('通知', 'E1'), 'says': ('E1',)}\n"
                     "ld = [{'n': 1, 'section': '在追的', 'text': 'K5 在第 2 站'}, {'n': 2, 'section': '通知', 'text': '出事 E1'}]\n"
                     "ok = {'action': '照地圖回', 'case': run.FOUND, 'cited': [2], 'answer': '是 E 1'}\n"
                     "assert run.judge(m, ok, [], 2, ld) == (True, ''), run.judge(m, ok, [], 2, ld)\n"
                     "assert run.judge(m, {**ok, 'cited': [1]}, [], 2, ld)[0] is False\n"
                     "assert run.judge(m, {**ok, 'answer': '不知道'}, [], 2, ld)[0] is False\n"
                     "assert run.judge(m, {**ok, 'case': run.OPEN, 'answer': ''}, [], 2, ld)[0] is False\n"
                     "assert run.judge({**m, 'open_ok': True, 'says': ()}, {**ok, 'case': run.OPEN, 'answer': ''}, [], 2, ld) == (True, '')\n"
                     "assert run.judge(m, {'action': '列按鈕', 'case': '先前的沒有寫到'}, [], 2, ld)[0] is False\n"
                     "said = [s['said'] for s in run.UNSEEN]\n"
                     "book = open(sys.argv[2], encoding='utf-8').read()\n"
                     "assert not [x for x in said if x in book], [x for x in said if x in book]\n")
            proc = subprocess.run([sys.executable, "-B", "-c", check, HERE, handbook], capture_output=True, text=True, timeout=120, env=env)
            assert proc.returncode == 0, proc.stderr[-1500:]

        for name, fn in [("對話手冊與對話知識拓樸寫錯的指出哪一節（要看連不到也是）；有問題時照「直接回」做、不挑、主 session 沒有清單與目錄、通知寫明哪一節", t_handbook),
                         ("清單照手冊與領域的清單列（在主 session 的 system prompt）：加一個假的領域只有清單多一行；手冊、拓樸、提示、程式不寫領域的名稱或說法", t_list),
                         ("這裡有哪些領域：角色那一句與交辦一節開頭照領域清單的順序列每個領域的標題（角色那一句的標題後面接每個領域的「管的東西」，領域 session 看的說明裡沒有）；加一個、拿掉一個跟著變；沒有領域不留空的位置、沒有交辦一節", t_domain_titles),
                         ("在等「對嗎？」時打的對／不對：程式照做、不叫 AI、不進對話；打了別的照第一次回覆挑、目錄只寫有一行；問剛剛問什麼照那一行答", t_confirm),
                         ("對不到：在同一段對話裡再問一次（程式的話是系統的、動態區接在它後面），還是不行列按鈕；第二次對得到照那一種做", t_unmatched),
                         ("編號跟 action 對不上：挑了不清楚、自己做或一般對話卻寫交辦，在同一段對話裡再問一次（系統的），還是不行列按鈕；"
                          "挑了領域沒寫交辦、挑了問先前的寫了交辦不算", t_kind),
                         ("好幾個都像：做法不一樣只列那兩種（附理由）；兩個領域照交辦做；其中一種是問先前的先照先前的答", t_several),
                         ("不清楚：列按鈕附理由、這一句先不進對話；網頁按了照那一種做、同一題再按照實說；無頭的 Chrome 真的點、看理由與答案下面的按鈕；"
                          "打字回「對嗎？」那一排；CLI 打編號、直接 Enter 不挑、答了再列「去<領域>查最新的」", t_buttons),
                         ("交辦：第一次回覆寫的 goal 核對名字（沒掉、沒編；先前提過的名字算數），過了用 goal、沒過照原話；程式照欄位寫交辦單（附圖接在要做什麼後面）；"
                          "報告回來才可以再交辦", t_task),
                         ("第一次回覆在主 session 的同一段對話裡（system prompt 有清單、動態區只有目錄）；一般對話、自己做能用的就是回覆（不再叫主模型）、"
                          "不能用的照舊叫一次（直接回只有 null、自己做沒交辦）；同一回合後面的回覆沒有 pick", t_modes),
                         ("拓樸的來源：背景的那幾行分成在追的（提醒跟著那一件）與通知；這段對話一句一行、截長、只留最近的", t_sources),
                         ("問先前的：程式先翻抽屜——人說的名字那幾行沒有、在存過的結果的內容裡，直接交給主模型打開那一筆；都沒有、或有名字哪裡都沒有，"
                          "在同一段對話裡交回一次重挑（程式的話是系統的、重挑不收問先前的）、照重挑的做（挑不出來、挑了不清楚列按鈕）；有的話載入、"
                          "在同一段對話裡再問一次照那幾行答、出處程式核對；答到了程式直接回、指著存過的結果交給主模型打開、沒寫到列按鈕附理由；"
                          "同時挑了領域：答到了多「去<領域>查最新的」（按了主 session 寫 goal）、答不到交辦", t_recall),
                         ("每一句存一筆：原話、目錄、清單、第一次回覆（挑的、為什麼、原文）、決定、手冊拓樸與提示（三份）的版本、模型；calls.jsonl 每一次送出的全文", t_log),
                         ("一句話一份（〈成長〉）：從第一關到最後的回覆串成一行、👍／👎 記在同一個編號、列按鈕問人與 👎 的整包過程留下來；不叫 AI、不進對話；寫不進去照樣回答；"
                          "網頁的 👍／👎 在最後那一則回覆下面", t_cases),
                         ("真模型量測（run.py）本身：假的 AI 照答案挑、照答案指那一行，每一句都對；交回重挑走過一次、記第一次挑的；程式照做的不叫 AI、每一次存一筆；"
                          "判分指出哪裡不對；沒看過的說法不在手冊裡", t_run)]:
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
