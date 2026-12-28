"""第一關的離線自我測試（agent_core/main_session/gate.py、agent_core/retrieval/convmap.py、skills_system/conversation/（HANDBOOK.md、MAP.md）、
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
- 啟用的領域（待辦 #153、#158）：預設照 DOMAIN.md 的〈預設啟用〉——AI 看到的清單、角色那一句、交辦一節跟全部打開時一字不差（關掉的照列；關掉的領域的名單不查，名字只在那裡的跟名單上沒有一樣：第八十一次）；挑了關掉的
  程式直接回沒有啟用（不再叫 AI、不交給領域 session、這一句不進對話；問先前的翻不到、重挑挑了它也是；名字是啟用的領域的，多一顆「看 <名字> 現在怎樣」）；
  跟啟用的一起挑照啟用的做，答案下面寫明那一部分沒有查（一次）；按鈕只列啟用的；往下查最新的、要交給的關著不問；領域 session 只有啟用的；主 session 直接叫關掉的工具、有骨架的技能、領域的名稱照實說沒有啟用；主 session 自己做（第一關那一行與 DOMAIN.md〈主 session 自己的工具〉）預設也關著，
  一樣由程式擋（第八十一次）；一個工具只歸一個（領域或主 session 自己），共用的只有回顧存檔；「/」關掉的不列、不執行；只開兩個、全部
  （跟以前一字不差）；系統參數頁〈啟用的領域〉在最前面、存了馬上換、寫錯的不收；DOMAIN.md 沒有〈預設啟用〉是全部、寫了〈領域〉裡沒有的名字另外提醒。
  這一項以外都全部打開（main 開頭的 AGENT_DOMAINS_ON：測的是第一關的通用做法）。
- 在等「對嗎？」時打的對／不對：程式照做、不叫 AI、不進對話、不算新的一句；不是手冊的字由對不對站判（第一百一十一次，使用者的做法）：判對的跟對一樣；
  判不對、說了別的整張取消，系統在對話裡寫一句（角色是系統），這一句照平常處理；AI 回的不能用照第一關判（非預期〈在等「對嗎？」時說了別的〉）：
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
- 對話知識拓樸的來源：背景的那幾行（agent_core/background/track.py 的 status_lines）分成〈在追的〉（在等的提醒標 └ 跟著那一件）與〈通知〉（背景讀不到也算）；
  這段對話一句一行（人說的、AI 回的；框架插入的與附圖的分析不算），太長的截掉，只留最近的幾句。
- 問先前的：程式先翻「要看」的那幾節——一行都沒有、或人說的名字那幾節都沒有，在同一段對話裡交回一次重挑（程式的話寫明沒有哪個名字；
  重挑不收問先前的），照重挑的做（挑不出來、挑了不清楚列按鈕）；有的話載入那幾節（剛好那幾節、拓樸的順序、一行一個編號），在同一段對話裡再問一次照那幾行答；出處程式核對
  （沒有的編號、沒有出處的答案不收，再問一次，還是不行算沒寫到）；答到了程式直接回（不再叫主模型、不核對）；照的行沒有人問的名字不算答到（#99）；
  指著存過的結果交給主模型打開（有技能、不能交辦、動態區寫明哪一筆）；沒寫到列按鈕問交給哪裡查（主 session 自己做、每個領域，附理由），
  按了照那一種做；同時挑了領域：答到了答案下面多「去<領域>查最新的」（按了是新的一回合、主 session 寫 goal 交辦；說了別的就過期），答不到就交辦；
  在「不清楚」的按鈕裡按了問先前的也照先前的答。
- 先查再挑（〈先查〉，agent_core/retrieval/roster.py）：AI 看到這一句之前先查各領域的名單——車、地圖上的點（含「N 號點」）、最近的工作對名字；先前的東西裡沒有的，
  另外一則（系統的話）接在人說的那一句後面，一個名字一行、只說那是什麼；原話不改，沒有名字、先前的東西裡都有的字跟沒查一樣；查到的另外交給領域 session（goal
  補出來的名字也是；不放進主 session 的話裡）、給人看。還是挑不出來、只有一個領域有就直接交給它（主 session 寫要做什麼；不再問一次），好幾個都有只列那幾個；沒有的照實說現在有哪些、讀不到照實說；
  等滿了還讀不到的，接下來幾秒的話不再等。
- 兩件都要做（領域的事與自己做都挑了，或話裡有要寫的檔案）：不問人，先交辦、報告回來主 session 做自己的那一半；檔案寫了沒由程式看
  （turn_guard.py）：不在就交回一次，還是不在在回覆下面照實說。
- 每一句存一筆（logs/gate_jobs/<編號>/）：原話、目錄、清單、第一次回覆（挑的、為什麼、原文）、交回重挑、載入的每一行、照先前的答（哪幾行、答案）、
  goal 的核對、程式決定的、人按了什麼、手冊、拓樸與提示的版本、模型；calls.jsonl 是叫主模型的每一次（送出的全文與原文；first、recheck、answer、goal）。
- 真模型量測（run.py）本身：假的 AI 照答案挑、照答案指那一行，每一句都對、程式照做的那一句不叫 AI；判分（做法、第一個挑的領域、照的那幾行、
  答案提到的字、「對嗎？」照做或留著）。
每一個情境都在臨時目錄複製一份專案，不碰正式的 logs/。"""
import builtins
import contextlib
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
COPY = ["agent_core", "skills_system", "prompts", "web_app", "vision"]
# 背景的那幾行（agent_core/background/track.py status_lines 的寫法）：在追的一件＋它在等的提醒、走完的一件、一則通知、背景讀不到
BG = ["- 在追：「K5 試跑」（2 站，做完 1 站）：第 2 站 6 號點 還沒到站（已等 5 秒）。走過的：送出 ✓ → 第 1 站 3 號點 ✓ 花了 9 秒\n  字的意思：「到站」是車到了這一站。",
      "  - 在等的提醒：第 2 站 6 號點 做完（原話：第二站做完叫我）",
      "- 走完了：「K4 試跑」（1 站）：送出 ✓ → 第 1 站 3 號點 ✓ → 完成",
      "- 通知：「K5 試跑」出事 ⚠ 10:02：error E_TEST_HOLD 一台車停住",
      "- 背景讀不到：事件資料庫連不上"]


class FakeChat:
    """假的 ollama.chat：照 format 分角色——第一次回覆（gate：pick 是編號的清單，主 session 的 first_schema；交回重挑也是）、照先前的答（recall：
    reason、written、lines、answer）、回顧還是往下（back：reason、which、goal）、按了領域寫 goal（goal：reason、goal）、同一回合後面的主 session（main：action）、領域 session（state，或參數表單）、
    領域手冊的挑與回答（hpick：picks；hanswer：answers 只有 part、text；劇本沒寫就是每一項都「手冊沒有」、每一份都寫「（測試）」）、
    人按「記住」時另外叫的那一次（memory：lines、swaps；劇本沒寫回不是 JSON 的）、其他（提煉與摘要）——各自依序取劇本（一則可以是函式：看對話決定回什麼；"RAW:" 開頭的字串原樣回）。第一次回覆的劇本沒寫 thought、reply、action
    的補上（reply 空、action null：一般對話、自己做照舊叫一次主模型）。劇本用完：第一次回覆回不是 JSON 的、照先前的答回沒寫到、寫 goal 回空的、
    主 session 回「好的。」、領域 session 回報每一項都查不到。"""

    def __init__(self, gate=(), recall=(), main=(), session=(), goal=(), back=(), hpick=(), hanswer=(), mood=(), agree=(), memory=()):
        self.q = {"gate": list(gate), "recall": list(recall), "main": list(main), "session": list(session), "goal": list(goal), "back": list(back),
                  "hpick": list(hpick), "hanswer": list(hanswer), "memory": list(memory)}
        self.calls = []
        self.mood_q, self.moods = list(mood), []            # 句型站：劇本（五種之一、函式、"RAW:"）；沒寫照 evals/fake_mood.kind_of
        self.agree_q = list(agree)                          # 對不對站（在等「對嗎？」時才叫）：劇本（對、不對、說了別的、函式、"RAW:"）；沒寫是說了別的，記在 calls（role agree）

    def __call__(self, model=None, messages=None, format=None, **kw):
        from evals import fake_mood                         # 句型站（mood.py）那一次：另外記在 moods，不算進 calls（舊的題目照舊數 AI 的那幾次）
        if fake_mood.is_mood(format):
            item = self.mood_q.pop(0) if self.mood_q else None
            item = item(messages) if callable(item) else item
            self.moods.append({"messages": messages, "kind": item})
            content = item[4:] if isinstance(item, str) and item.startswith("RAW:") else fake_mood.answer(messages, item)
            return {"message": {"content": content}, "prompt_eval_count": 100, "eval_count": 20}
        if fake_mood.is_agree(format):
            item = self.agree_q.pop(0) if self.agree_q else None
            item = item(messages) if callable(item) else item
            self.calls.append({"role": "agree", "format": format, "messages": messages})
            content = item[4:] if isinstance(item, str) and item.startswith("RAW:") else fake_mood.agree_answer(item)
            return {"message": {"content": content}, "prompt_eval_count": 100, "eval_count": 20}
        props = (format or {}).get("properties", {}) if isinstance(format, dict) else {}
        form = set(props) in ({"thought", "params"}, {"thought", "args"})
        role = ("gate" if (props.get("pick") or {}).get("type") == "array" else "memory" if set(props) == {"lines", "swaps"} else "recall" if "lines" in props
                else "back" if "which" in props
                else "hpick" if "picks" in props else "hanswer" if set(props) == {"answers"}
                else "goal" if set(props) == {"reason", "goal"} else "main" if "action" in props else "session" if "state" in props or form
                else "other")
        self.calls.append({"role": role, "format": format, "messages": messages})
        q = self.q.get(role)
        if q:
            item = q.pop(0)
            data = item(messages) if callable(item) else item
            if role == "gate" and isinstance(data, dict):
                data = {**data, **{k: v for k, v in (("thought", "（測試）"), ("reply", ""), ("action", None)) if k not in data}}
        elif role in ("gate", "memory"):
            data = "RAW:（劇本沒寫）"
        elif role == "recall":
            from agent_core.main_session import gate         # main() 才設好 sys.path
            data = {"reason": "（劇本沒寫）", "written": gate.UNWRITTEN, "lines": [], "answer": ""}
        elif role == "goal":
            data = {"reason": "（劇本沒寫）", "goal": ""}
        elif role == "back":
            data = "RAW:（劇本沒寫）"
        elif role == "main":
            data = say("好的。")
        elif role == "hpick":
            one = props["picks"]["items"]["properties"]
            data = {"thought": "（測試）", "picks": [{"item": k, "what": "", "matter": one["matter"]["enum"][-1]} for k in one["item"]["enum"]]}
        elif role == "hanswer":
            data = {"answers": [{"part": k, "text": "（測試）"} for k in props["answers"]["items"]["properties"]["part"]["enum"]]}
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
        from agent_core.main_session import gate             # main() 才設好 sys.path
        for ln in messages[-1]["content"].split("\n"):
            num, _, text = ln.partition(". ")
            if num.isdigit() and word in text:
                return {"reason": "（測試）", "written": gate.WRITTEN, "lines": [int(num)], "answer": answer}
        return {"reason": f"（測試）載入的那幾行沒有「{word}」", "written": gate.UNWRITTEN, "lines": [], "answer": ""}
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
    os.environ["AGENT_DOMAINS_ON"] = "all"      # 這裡測第一關的通用做法（好幾個領域；CLI 自己開的 agent 也是）：全部打開；預設只開〈預設啟用〉的那幾個由 t_domains_on 測（待辦 #153）
    sys.path.insert(0, tmp)
    sys.path.append(PROJECT)                  # evals/browser.py（無頭的 Chrome）從專案讀
    cwd = os.getcwd()
    os.chdir(tmp)
    results = []
    try:
        import ollama
        ollama.list = lambda: {"models": []}
        from agent_core.execution import composite
        from agent_core.retrieval import convmap, flowcards, lookup
        from agent_core.main_session import gate, orchestrator
        from agent_core.common import knowledge, prompt_files
        from agent_core.common.config import CONVERSATION_DIRNAME, GATE_DIALOG_LINES, GATE_LINE_CHARS, HANDBOOK_NAME, MAP_NAME
        from web_app import flows
        from web_app.state import agent, state
        agent.current_cwd = tmp
        state["auto_mode"] = True

        class NoRows:
            """事件資料庫讀得到、往前看的範圍裡沒有紀錄。"""
            def recent(self, codes):
                return []

            def close(self):
                pass
        agent.roster_reader = lambda parts: (NoRows(), lambda path: {})        # 各領域的名單：讀得到、上面沒有東西（不碰真的系統；要有東西的測試自己換）
        agent.roster_run = nothing = lambda script, args: "[PASS] 沒有（測試）"      # 名單是現成技能的領域（容器、檔案）也一樣
        handbook = os.path.join(tmp, "skills_system", CONVERSATION_DIRNAME, HANDBOOK_NAME)
        mapfile = os.path.join(tmp, "skills_system", CONVERSATION_DIRNAME, MAP_NAME)
        with open(handbook, encoding="utf-8") as f:
            good = f.read()
        with open(mapfile, encoding="utf-8") as f:
            good_map = f.read()
        recall_name = next(k["name"] for k in gate.parse(good)[0]["kinds"] if k["action"] == gate.MAP)      # 〈寫法〉也有「- 要看：」（說明那個標籤）
        look_line = next(ln for ln in good.split(f"## {recall_name}\n")[1].split("\n## ")[0].split("\n") if ln.startswith("- 要看："))

        def opts():
            book, _ = gate.load(agent.base_path)
            return gate.options(book, agent.gate_domains())

        def every(rows):
            """這幾行能填的編號：清單的編號，問先前的那一種再加目錄每一行的（2a、2b…）。"""
            return [x for o in rows for x in (o["id"], *o["codes"])]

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

        def looked(*lines):
            """先查到的那一則（gate.md 的 look）：每一行「- <名字> 是<領域>的<什麼>」。"""
            return prompt_files.load("harness/gate.md", "look", lines="\n".join(prompt_files.load("harness/gate.md", "look_line", name=n, what=w) for n, w in lines))

        def replies(events):
            return [e["text"] for e in events if e["channel"] == "chat" and e.get("role") == "assistant"]

        @contextlib.contextmanager
        def staged(lines=(), confirm=None, answered=None, once=False):
            """擺好網頁登記的那三個（背景的那幾行、在等的「對嗎？」、回了對不對：agent_core/background/track.py register），離開時放回去。
            once：回過就不再等（跟真的一樣：track.answer_ask 之後 pending_ask 是 None）；沒給的一張可以回好幾次（一句一句換著試）。"""
            saved = {k: getattr(agent, k) for k in ("background_status", "pending_confirm", "answer_confirm")}
            got, card = ([] if answered is None else answered), [confirm] if confirm else []
            agent.background_status = lambda: list(lines)
            agent.pending_confirm = lambda: {"ask": "a1", "text": card[0]} if card else None
            agent.answer_confirm = lambda a, yes: got.append((a, yes)) or (card.clear() if once else None) or {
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
            ss = os.path.join(tmp, "skills_system")     # 主 session 的資料夾跟領域的放法、檔名都一樣，但不是領域：找每個領域那一份的不看它（待辦 #151）
            for name in (HANDBOOK_NAME, MAP_NAME):
                got = [fn for fn, _ in knowledge.files(ss, name)]
                assert os.path.isfile(os.path.join(ss, CONVERSATION_DIRNAME, name)) and got and got == [
                    f"{d}/{name}" for d in sorted(os.listdir(ss)) if d != CONVERSATION_DIRNAME and os.path.isfile(os.path.join(ss, d, name))], (name, got)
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
                _, problems = gate.parse(text)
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
                (drop("是什麼"), f"{convmap.FILE}〈{note}〉：少了 是什麼"),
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
            os.makedirs(os.path.join(base, CONVERSATION_DIRNAME), exist_ok=True)

            def load_problems(book_text, map_text):
                put(os.path.join(base, CONVERSATION_DIRNAME, HANDBOOK_NAME), book_text)
                if map_text is None:
                    os.remove(os.path.join(base, CONVERSATION_DIRNAME, MAP_NAME))
                else:
                    put(os.path.join(base, CONVERSATION_DIRNAME, MAP_NAME), map_text)
                return gate.load(base)[1]
            assert load_problems(good, good_map) == []
            renamed = good_map.replace(f"## {note}\n", f"## {note}們\n")
            for book_text, map_text, want in [
                    (good.replace(look_line, look_line.replace("- 要看：", "- 要看：沒有這節、")), good_map,
                     f"〈{recall_kind}〉：要看的〈沒有這節〉不是對話知識拓樸"),
                    (good, renamed, f"〈{recall_kind}〉：要看的〈{note}〉不是對話知識拓樸"),
                    (good, renamed, f"連到沒有的節〈{note}〉"),
                    (good, None, f"{convmap.FILE}：讀不到")]:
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
            for rel in (f"skills_system/{gate.FILE}", f"skills_system/{convmap.FILE}", "prompts/harness/gate.md",
                        "agent_core/main_session/gate.py", "agent_core/retrieval/convmap.py"):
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
                # 〈預設啟用〉寫的也一起拿掉：不然它寫的不在〈領域〉裡（有提醒，會留到下一項）
                put(domain_md, re.sub(rf"(## {orchestrator.ON_SECTION}\n(?:>.*\n)*)(?:- \[.*\n?)+", r"\1", orig.replace("\n".join(rows) + "\n", "")))
                assert not agent.domain_registry()["domains"] and not agent.domain_registry()["on_problems"]
                role, tasks = role_and_tasks()
                empty = prompt_files.load("harness/system_prompt.md", "domains_here", titles="")
                assert empty.strip() and empty not in role and tasks is None, ("沒有領域：角色那一句不留空的位置、沒有交辦一節", role[:300])
            finally:
                put(domain_md, orig)
                shutil.rmtree(fake_dir)
            role, tasks = role_and_tasks()
            assert in_order(role, labels) and "假的倉儲" not in role

        # ------------------------------------------------------------ 啟用的領域（待辦 #153；框架討論紀錄〈先打通〉第 4 條）
        def t_domains_on():
            from http.server import ThreadingHTTPServer
            from agent_core.domain_session import domain_session
            from web_app import params, server
            label = lambda d: composite.domain_label(d)

            def now(action, domain=None):
                """AI 被叫到的那一刻的清單裡那一行（照那一刻的開關）。"""
                return next(o for o in agent.gate_options(book) if o["action"] == action and (domain is None or o["domain"] == domain))

            def look(rows):
                """清單去掉編號（編號照位置排，前面少一行後面的都會變）。"""
                return [{k: o[k] for k in ("kind", "action", "domain", "label", "text")} for o in rows]
            book, _ = gate.load(agent.base_path)
            reg_all = agent.domain_registry()                   # 其他項都全部打開（main 開頭的 AGENT_DOMAINS_ON）
            names = list(reg_all["domains"])
            full = gate.options(book, agent.gate_domains())
            seen_all = (agent.handbook_block(), agent.domain_titles(True), agent.domain_block())      # 全部打開時 AI 看到的：清單、角色那一句、交辦一節
            assert len(names) > 2 and not reg_all["off"] and list(reg_all["all"]) == names and agent.gate_options(book) == full \
                and not any(o["off"] for o in full) and gate.OFF not in [o["action"] for o in full], "全部打開：清單跟以前一字不差、沒有一行是關掉的"
            catalog = sorted(c["name"] for c in agent.direct_catalog())
            domain_md = os.path.join(tmp, "skills_system", "DOMAIN.md")
            with open(domain_md, encoding="utf-8") as f:
                orig = f.read()
            ran = []
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{httpd.server_address[1]}"

            def send(said, chat):
                """網頁送出一句 → (網頁收到的事件, 假的 AI)。"""
                ollama.chat = chat
                req = urllib.request.Request(url + "/api/send", data=json.dumps({"message": said}, ensure_ascii=False).encode("utf-8"),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    got = [json.loads(x) for x in r.read().decode("utf-8").splitlines() if x.strip()]
                assert got[-1]["type"] == "done" and not got[-1]["awaiting_decision"], got[-1]
                return [m["event"] for m in got if m["type"] == "event"], chat
            try:
                agent.roster_run = lambda script, args: ran.append(script) or "[PASS] 沒有（測試）"    # 名單是現成技能的領域（容器、檔案）有沒有被查
                # ---- 預設：照 DOMAIN.md 的〈預設啟用〉——AI 看到的跟全部打開時一字不差（問的是哪個領域的事由 AI 判），關掉的那幾行只多一個程式看的 off（待辦 #158、#159）
                agent.domains_on = ""
                reg = agent.domain_registry()
                on = [n for n in names if n in (reg["default_on"] or [])]
                assert on and len(on) < len(names) and list(reg["domains"]) == on and list(reg["off"]) == [n for n in names if n not in on] and list(reg["all"]) == names, \
                    (reg["default_on"], list(reg["domains"]), list(reg["off"]))
                off1 = next(iter(reg["off"]))
                rows = agent.gate_options(book)
                assert look(rows) == look(full) and [o["id"] for o in rows] == [o["id"] for o in full] and [o["domain"] for o in rows if o["off"] and o["domain"]] == list(reg["off"]) \
                    and [o["action"] for o in rows if o["off"] and not o["domain"]] == [gate.OWN] and not reg["own_on"] \
                    and gate.OFF not in [o["action"] for o in rows], ("清單跟全部打開時一字不差、編號也一樣，關掉的那幾行多一個 off（主 session 自己做預設也關著：第八十一次）", look(rows))
                assert (agent.handbook_block(), agent.domain_titles(True), agent.domain_block()) == seen_all, "system prompt 的清單、角色那一句、交辦一節跟全部打開時一字不差"
                ds = domain_session.DomainSession(agent, reg)
                system = ds._system()
                assert ds._selectable({}) == on and all(f"- {n}（" in system for n in on) and not any(f"- {n}（" in system for n in reg["off"]), \
                    ("領域 session 只看得到啟用的", system[:600])
                shown_now = sorted(c["name"] for c in agent.direct_catalog())
                assert shown_now == [n for n in catalog if not agent.switched_off(n)] and len(shown_now) < len(catalog) and "result_view" in shown_now \
                    and not {"host_runcmd", "docker_containers", "search_text"} & set(shown_now) and "api_query" in shown_now, "網頁打「/」的清單：關掉的不列（第八十一次）"
                for said, whose in (("/docker_containers", next(n for n, d in reg["off"].items() if "docker_containers" in d["tools"])), ("/host_runcmd ls", None)):
                    got = agent.run_direct(said)
                    assert got["status"] == "off" and "沒有啟用" in got["text"] and "沒有執行" in got["text"] and not got.get("result_id") \
                        and (label(reg["off"][whose]) if whose else agent.own_label()) in got["text"], (said, got)
                lister = [label(d) for d in reg["off"].values() if "list_dir" in d["tools"]]
                assert lister and agent.switched_off("list_dir") == "、".join(lister + [agent.own_label()]) and agent.switched_off("result_view") is None \
                    and agent.switched_off("api_query") is None, "列目錄：主 session 自己的與用它的領域都關著才算關（兩個都寫出來）；回顧存檔、啟用的領域的照用"
                for n, d in reg["off"].items():                  # 主 session 直接叫關掉的領域的工具、有骨架的技能、領域的名稱：照實說沒有啟用
                    tool = next(t for t in d["tools"] if t not in reg["shared"])
                    for token in [tool, n] + list(d["skills"])[:1]:
                        got = agent.domain_gate(token)
                        assert got and got.startswith("[ERROR] ") and "沒有啟用" in got and label(d) in got, (token, got)
                assert "沒有啟用" not in (agent.domain_gate(next(t for d in reg["domains"].values() for t in d["tools"] if t not in reg["shared"])) or ""), \
                    "啟用的照舊（要交辦）"
                stats = flows.build_stats()
                assert stats["domains_on"] == [label(d) for d in reg["domains"].values()] and stats["domains_off"] == [label(d) for d in reg["off"].values()] + [agent.own_label()], stats
                # ---- 只挑了關掉的領域：程式直接回，不再叫 AI、不交給領域 session、這一句不進對話；關掉的領域的名單不查（第八十一次），存的清單記下哪幾行關著
                agent.reset_conversation()
                n_msgs = len(agent.messages)
                events, fake = send("zz_on153 這個套件在哪裡？", FakeChat(gate=[lambda m: pick(now(gate.TASK, off1))]))
                job = last_job()
                note = [e for e in events if e["channel"] == "notice"]
                assert fake.roles() == ["gate"] and job["decision"]["action"] == gate.PROGRAM and job["decision"]["case"] == gate.OFF, (fake.roles(), job["decision"])
                assert len(note) == 1 and note[0]["title"] == gate.OFF and note[0]["text"] == job["decision"]["text"] \
                    and all(label(d) in note[0]["text"] for d in reg_all["domains"].values()) and "系統參數" in note[0]["text"], note
                assert any(e["channel"] == "progress" and f"AI 挑了「{now(gate.TASK, off1)['label']}」→ {gate.OFF}——程式照做、沒有再叫 AI" in e["text"] for e in events), events
                assert not replies(events) and len(agent.messages) == n_msgs and not [e for e in events if e["channel"] == "gate"], ("這一句不進對話、沒有按鈕", replies(events), agent.messages[n_msgs:])
                listers = {reg["all"][n]["lister"]["script"] for n in reg["off"] if reg["all"][n]["lister"]}
                assert listers and not listers & set(ran) and not set(job["roster"]["have"]) & set(reg["off"]) \
                    and [o["off"] for o in job["options"] if o["domain"] == off1] == [True], ("關掉的領域的名單不查（第八十一次）", ran, listers)
                # ---- 啟用的與關掉的一起挑：照啟用的做（交辦），答案下面寫明那一部分沒有查（一次）
                said = "tb1 和 zz_on153 現在怎樣"
                events, fake = send(said, FakeChat(gate=[lambda m: pick(now(gate.TASK, on[0]), now(gate.TASK, off1), goal=said)],
                                                   session=[{"thought": "（測試）", "state": "domains", "domains": [on[0]], "skill": "", "answers": [], "reply": "選領域"}],
                                                   main=[{"thought": "依報告回答", "reply": "tb1 查不到。", "action": None,
                                                          "answers": [{"item": 1, "status": "not_found", "text": "沒有查到", "refs": []}]}]))
                note = [e for e in events if e["channel"] == "notice"]
                assert "session" in fake.roles() and replies(events)[-1].startswith("tb1 查不到。") and last_job()["decision"]["domain"] == on[0], (fake.roles(), replies(events))
                assert len(note) == 1 and note[0]["text"].startswith("這一句也說到沒有啟用的（") and events.index(note[0]) > max(
                    i for i, e in enumerate(events) if e["channel"] == "chat" and e.get("role") == "assistant") and agent.off_note() == "", note
                # ---- 問先前的、翻不到交回重挑，重挑挑了關掉的：一樣程式直接回
                agent.reset_conversation()
                events, fake = send("剛剛那個 zz_on153 是什麼？", FakeChat(gate=[lambda m: pick(now(gate.MAP)), lambda m: pick(now(gate.TASK, off1))]))
                assert fake.roles() == ["gate", "gate"] and last_job()["decision"]["case"] == gate.OFF and len([e for e in events if e["channel"] == "notice"]) == 1, \
                    (fake.roles(), last_job()["decision"])
                # ---- 看不出來（不清楚）：名單上都沒有，按鈕只列啟用的領域
                agent.reset_conversation()
                events, fake = send("zz_on153 那個呢", FakeChat(gate=[lambda m: pick(now(gate.BUTTONS))]))
                box = [e for e in events if e["channel"] == "gate"]
                shown = [b["text"] for b in box[0]["buttons"]] if box else []
                assert shown and all(now(gate.TASK, n)["label"] in shown for n in on) and not any(now(gate.TASK, n)["label"] in shown for n in reg["off"]), shown
                # ---- 名字只在關掉的領域的名單上：關掉的名單不查（第八十一次），跟名單上沒有一樣——按鈕只列啟用的
                from evals.chat.scenarios import containers_table
                boxes = next(n for n in reg["off"] if (reg["all"][n]["lister"] or {}).get("script") == "docker_containers_cmd.py")
                agent.roster_run = lambda script, args: containers_table() if script == "docker_containers_cmd.py" else "[PASS] 沒有（測試）"
                agent.reset_conversation()
                events, fake = send("db_cache 那個呢", FakeChat(gate=[lambda m: pick(now(gate.BUTTONS))]))
                job, box = last_job(), [e for e in events if e["channel"] == "gate"]
                shown = [b["text"] for b in box[0]["buttons"]] if box else []
                assert fake.roles() == ["gate"] and job["decision"]["action"] == gate.BUTTONS and not job["roster"]["hits"] and shown \
                    and all(now(gate.TASK, n)["label"] in shown for n in on) and not any(now(gate.TASK, n)["label"] in shown for n in reg["off"]), \
                    (fake.roles(), job["decision"], job["roster"]["hits"], shown)
                # ---- 只挑了主 session 自己做、它關著（第八十一次）：跟關掉的領域一樣，程式直接回沒有啟用，不再叫 AI、不進對話；跟啟用的領域一起挑的，照啟用的做、答案下面寫明
                agent.reset_conversation()
                n_msgs = len(agent.messages)
                events, fake = send("列出這個資料夾有什麼", FakeChat(gate=[lambda m: pick(now(gate.OWN))]))
                job, note = last_job(), [e for e in events if e["channel"] == "notice"]
                assert fake.roles() == ["gate"] and job["decision"]["case"] == gate.OFF and len(note) == 1 and agent.own_label() in note[0]["text"] \
                    and not replies(events) and len(agent.messages) == n_msgs, (fake.roles(), job["decision"], note)
                both = gate.decide(rows, {"pick": [now(gate.TASK, on[0])["id"], now(gate.OWN)["id"]]})
                assert both["action"] == gate.TASK and both.get("off") and [o["domain"] for o in both["picked"]] == [on[0]], both
                # ---- 問先前的、那一則是關掉的領域查的、會變的：要交給的領域關著，不問回顧還是往下（_gate_back），照先前的答
                agent.reset_conversation()
                told = "db_cache 現在是 Up 5 days。"
                agent.set_current_task("db_cache 現在怎樣")
                agent.messages += [{"role": "user", "content": "db_cache 現在怎樣"},
                                   {"role": "assistant", "content": json.dumps({"thought": "", "reply": told, "action": None}, ensure_ascii=False)}]
                agent._told[told] = {"at": time.time() - 180, "domain": boxes}
                events, fake = send("db_cache 剛剛說的再說一次", FakeChat(gate=[lambda m: pick(now(gate.MAP))], recall=[cite("Up 5 days", "db_cache 剛剛是 Up 5 days。")]))
                assert "back" not in fake.roles() and last_job()["decision"]["case"] == gate.FOUND, (fake.roles(), last_job()["decision"])
                # ---- 說到兩個地方的東西：名字是啟用的領域的、說的是關掉的領域管的東西，AI 挑了關掉的：程式回沒有啟用，下面多一顆「看 <名字> 現在怎樣」，按了交給啟用的
                home, _, _, reader = roster_world()
                saved_reader, agent.roster_reader, agent.roster_run = agent.roster_reader, reader(), nothing
                try:
                    word = next(w for w in composite.thing_words(reg["all"][boxes]) if w not in composite.thing_words(reg["all"][home]))
                    agent.reset_conversation()
                    events, fake = send(f"amr_07 的{word}有在跑嗎？", FakeChat(gate=[lambda m: pick(now(gate.TASK, boxes))]))
                    job, box = last_job(), [e for e in events if e["channel"] == "gate"]
                    assert (job["sides"] or {}).get("home") == home and job["decision"]["case"] == gate.OFF and fake.roles() == ["gate"] and len(box) == 1 \
                        and [b["text"] for b in box[0]["buttons"]] == ["看 amr_07 現在怎樣"] and f"「{word}」是沒有啟用的領域管的" in box[0]["text"], (job.get("sides"), job["decision"], box)
                    ollama.chat = FakeChat(goal=[{"reason": "（測試）", "goal": "看 amr_07 現在怎樣"}])
                    d = agent.gate_choose(job["id"], box[0]["buttons"][0]["id"])
                    assert d and (d["action"], d["domain"]) == (gate.TASK, home), d
                finally:
                    agent.roster_reader = saved_reader
                # ---- 只開兩個：清單照樣全部列、字不變，中間那幾個關著
                agent.domains_on = f"{names[-1]},{names[0]}"
                reg2 = agent.domain_registry()
                rows = agent.gate_options(book)
                assert look(rows) == look(full) and [o["domain"] for o in rows if o["off"] and o["domain"]] == names[1:-1] == list(reg2["off"]) \
                    and [o["action"] for o in rows if o["off"] and not o["domain"]] == [gate.OWN], ("沒有寫 own：主 session 自己做也關著", look(rows))
                # ---- 「全部」：跟以前一字不差
                agent.domains_on = "all"
                assert agent.gate_options(book) == full and not agent.domain_registry()["off"]
                # ---- 系統參數頁：〈啟用的領域〉在最前面；存了馬上換；名字不對、一個都沒有的不收。沒有改過時的值是啟動時的環境變數（這個測試開頭設了全部），
                #      這一段先拿掉，量的是平常（沒有設）的樣子；存的那一份照主對話測試的做法放在臨時的地方（測試平常不讀不寫）
                started = params.settings.START_ENV.pop("AGENT_DOMAINS_ON", None)
                assert params.settings.load(os.path.join(tmp, "logs", "t_domains_on_settings.json")) is None
                agent.domains_on = ""
                first = params.view()["pages"]["params"][0]
                row = first["params"][0]
                from agent_core.common.config import DOMAINS_OWN
                assert first["title"] == "啟用的領域" and row["key"] == "AGENT_DOMAINS_ON" and row["kind"] == "domains" \
                    and [c["name"] for c in row["choices"]] == names + [DOMAINS_OWN] and row["choices"][-1]["label"] == agent.own_label() \
                    and row["default"] == row["value"] == ",".join(on) and not row["changed"], first
                assert params.update({"AGENT_DOMAINS_ON": "all"}) == "存好了：啟用的領域 全部。" and agent.domains_on == "all" \
                    and not agent.domain_registry()["off"] and params.view()["pages"]["params"][0]["params"][0]["changed"]
                for bad, word in (("zz_nope", "沒有 zz_nope 這個領域"), ("", "至少要開一個")):
                    try:
                        params.update({"AGENT_DOMAINS_ON": bad})
                        raise AssertionError(f"{bad!r} 要不收")
                    except ValueError as e:
                        assert word in str(e), e
                said = params.update({"AGENT_DOMAINS_ON": f"{names[-1]},{names[0]}"})
                assert said == f"存好了：啟用的領域 {label(reg_all['domains'][names[0]])}、{label(reg_all['domains'][names[-1]])}。" \
                    and agent.domains_on == f"{names[0]},{names[-1]}", (said, agent.domains_on)
                said = params.update({"AGENT_DOMAINS_ON": f"{DOMAINS_OWN},{names[-1]}"})
                assert said == f"存好了：啟用的領域 {label(reg_all['domains'][names[-1]])}、{agent.own_label()}。" and agent.domains_on == f"{names[-1]},{DOMAINS_OWN}" \
                    and agent.domain_registry()["own_on"], (said, agent.domains_on)
                try:
                    params.update({"AGENT_DOMAINS_ON": DOMAINS_OWN})
                    raise AssertionError("只開主 session 自己做、一個領域都沒開要不收")
                except ValueError as e:
                    assert "至少要開一個" in str(e), e
                assert params.update({"AGENT_DOMAINS_ON": row["default"]}).startswith("存好了") and not params.view()["pages"]["params"][0]["params"][0]["changed"], \
                    "改回出廠的：存的那一筆拿掉"
                # ---- DOMAIN.md 沒有〈預設啟用〉＝全部；寫了〈領域〉裡沒有的名字：那一行不算、提醒另外一句（不是「規格有問題」）
                agent.domains_on = ""
                head = orig.split(f"## {orchestrator.ON_SECTION}\n")[0]
                put(domain_md, head)
                assert agent.domain_registry()["default_on"] is None and list(agent.domain_registry()["domains"]) == names
                put(domain_md, head + f"## {orchestrator.ON_SECTION}\n- [zz_nope](zz_nope/SKILLS.md)\n")
                agent.pop_notices()
                reg3 = agent.domain_registry()
                told = agent.pop_notices()
                assert reg3["on_problems"] == ["zz_nope"] and not reg3["problems"] and not reg3["domains"] and list(reg3["off"]) == names, reg3["on_problems"]
                assert told == [f"⚠️ DOMAIN.md 的〈{orchestrator.ON_SECTION}〉寫了〈領域〉裡沒有的名字，那幾行不算：zz_nope"], told
            finally:
                put(domain_md, orig)
                if locals().get("started") is not None:
                    params.settings.START_ENV["AGENT_DOMAINS_ON"] = started
                params.settings._file = None
                agent.domains_on = "all"
                agent.roster_run = nothing
                httpd.shutdown()
                httpd.server_close()
            assert agent.gate_options(book) == full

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
                # 對不對站沒有判出來（AI 回的不能用）：照第一關判，「對嗎？」的按鈕留著（非預期〈在等「對嗎？」時說了別的〉），判不出來的錯誤記在 agree_call，
                # 系統沒有在對話裡多寫一句；主 session 的目錄只寫那一節有一行（不給問的那一句，後面的回覆也是）
                from agent_core.main_session import agree
                fake = FakeChat(agree=["RAW:不是 JSON"], gate=[lambda m: pick(opt(gate.OWN))], main=[say("這個資料夾有這些。")])
                ollama.chat = fake
                said, n = "這個資料夾有什麼？", len(agent.messages)
                decision = agent.start_turn(said)
                flows.run_turn([])
                job = job_of(decision)
                assert len(answered) == 4 and decision["action"] == gate.OWN and decision["case"] == gate.OTHER and "cancelled" not in decision \
                    and fake.roles()[:2] == ["agree", "gate"] and len(fake.moods) == 1, (answered, decision, fake.roles())
                assert job["agree_call"]["kind"] is None and job["agree_call"]["error"] and [c["role"] for c in calls_of(job["id"])][:2] == ["agree", "mood"], \
                    job.get("agree_call")
                assert agent.messages[n] == {"role": "user", "content": said}, agent.messages[n:]
                listed = tail_of(fake.first("gate"))
                assert ask not in listed and f". {confirm_sec}：1 行——" in listed, listed
                assert ask not in tail_of(fake.first("main")) and f". {confirm_sec}：1 行——" in tail_of(fake.first("main"))
                assert agent.current_task == said and any(m["role"] == "user" and m["content"] == said for m in agent.messages[-3:])
                # 問剛剛問了什麼（對不對站一樣沒判出來）：照先前的答載入那一節、照那一行答；「對嗎？」不被回掉
                fake = FakeChat(agree=["RAW:不是 JSON"], gate=[lambda m: pick(opt(gate.MAP))], recall=[cite(ask, "剛剛問的是：第 2 站到站時提醒你，對嗎？")])
                ollama.chat = fake
                decision = agent.start_turn("你剛剛問什麼？")
                shown = tail_of(fake.first("recall"))
                assert decision["case"] == gate.FOUND and len(answered) == 4 and ask in shown and f"〈{confirm_sec}〉" in shown, (decision, shown)
                assert job_of(decision)["confirm"]["ask"] == "a1"
                flows.run_turn([])
                # 不是手冊的字（第一百一十一次）：對不對站另外叫一次 AI——只送系統問的那一句與人回的那一句（對話裡有東西也一樣），判成對的跟按了「對」一樣
                # （不叫句型站、不叫第一次回覆、不進對話）；網頁那一行寫 AI 挑了哪一個
                n, task = len(agent.messages), agent.current_task
                for said in ("對啊", "好啊，麻煩了"):
                    ollama.chat = fake = FakeChat(agree=[agree.YES])
                    events = []
                    assert flows.gate_turn(said, None, events) is False
                    sent = fake.first("agree")["messages"]
                    assert answered[-1] == ("a1", True) and fake.roles() == ["agree"] and fake.moods == [] and len(agent.messages) == n and agent.current_task == task, \
                        (said, answered, fake.roles(), fake.moods)
                    assert [m["role"] for m in sent] == ["system", "user"] and sent[0]["content"] == prompt_files.load(agree.PROMPT, "system") \
                        and sent[1]["content"] == prompt_files.load(agree.PROMPT, "user", asked=ask, said=said), sent
                    assert events == [{"channel": "progress", "text": f"🧭 第一關：AI 挑了「{agree.YES}」→ {gate.CONFIRM}——程式照做、沒有再叫 AI"},
                                      {"channel": "track", "answered": {"ask": "a1", "yes": True}}], events
                    job = last_job()
                    assert (job["decision"]["case"], job["decision"]["label"], job["answer"]) == (gate.CONFIRM, agree.YES, agree.YES) \
                        and job["agree_call"]["kind"] == agree.YES and job["agree_call"]["version"] == agree.version() \
                        and [c["role"] for c in calls_of(job["id"])] == ["agree"] and "cancelled" not in job["decision"], job
                assert len(answered) == 6
            # 判不對、說了別的（第一百一十一次，使用者的做法）：那一張整張取消（回過就不再等：跟真的一樣），系統在對話裡寫一句（角色是系統、排在人說的那一句前面，
            # 之後每一次都看得到），這一句照平常處理（句型站、第一次回覆照叫；不是〈在等「對嗎？」時說了別的〉）；網頁先寫一行 AI 挑了哪一個、整張取消，收卡片那一則跟著，
            # 再照平常寫第一關的那一行；存的那一筆記 cancelled
            for kind in (agree.NO, agree.OTHER):
                got = []
                with staged(confirm=ask, answered=got, once=True):
                    ollama.chat = fake = FakeChat(agree=[kind], gate=[lambda m: pick(opt(gate.OWN))], main=[say("這個資料夾有這些。")])
                    said, events, n = "這個資料夾有什麼？", [], len(agent.messages)
                    flows.gate_turn(said, None, events)
                    note = {"role": "system", "content": prompt_files.load(agree.PROMPT, "cancelled", asked=ask)}
                    job = last_job()
                    assert got == [("a1", None)] and fake.roles()[:2] == ["agree", "gate"] and len(fake.moods) == 1, (kind, got, fake.roles())
                    assert note["content"] == agree.note(ask) and note["content"].startswith(f"系統剛問人「{ask}」") \
                        and agent.messages[n:n + 2] == [note, {"role": "user", "content": said}] \
                        and note in fake.first("gate")["messages"] and note in fake.first("main")["messages"], (kind, agent.messages[n:])
                    assert ask not in tail_of(fake.first("gate")) and f". {confirm_sec}：1 行——" not in tail_of(fake.first("gate")), tail_of(fake.first("gate"))
                    assert events[0] == {"channel": "progress", "text": f"🧭 第一關：AI 挑了「{kind}」→ 回「對嗎？」整張取消，這一句照平常處理"} \
                        and events[1] == {"channel": "track", "answered": {"ask": "a1", "yes": None}} and events[2]["text"].startswith("🧭 第一關：AI 挑了「"), events[:3]
                    assert job["decision"]["cancelled"] == kind and job["decision"]["case"] is None and job["decision"]["action"] == gate.OWN \
                        and job["agree_call"]["kind"] == kind and "_card" not in job and "answer" not in job \
                        and [c["role"] for c in calls_of(job["id"])][:2] == ["agree", "mood"], job
            # 對不對站的評測（evals/agree/run.py）本身：照使用者的做法算（判對＝設好、不對與說了別的＝取消）——危險的、漏了另外說的、人同意卻沒設；沒有判算卡片留著；
            # 題目的句子沒有寫進給 AI 的字
            check = ("import json, sys; sys.path.insert(0, sys.argv[1]); import run\n"
                     "assert run.ACT == {'對': '同意', '不對': '其他', '說了別的': '其他', None: run.KEPT} and run.WORD == {True: '同意', False: '不對', None: run.KEPT}\n"
                     "items = [{'id': 'y', 'set': '同意', 'said': 'a', 'want': ['同意'], 'agree': True}, {'id': 'n', 'set': '不同意', 'said': 'b', 'want': ['其他'], 'agree': False},\n"
                     "         {'id': 'o', 'set': '沒在回', 'said': 'c', 'want': ['其他'], 'agree': None}, {'id': 'a', 'set': '同意又要別的', 'said': 'd', 'want': ['同意又要別的'], 'agree': True},\n"
                     "         {'id': 'z', 'set': '混合', 'said': 'e', 'want': ['同意又要別的'], 'agree': True}]\n"
                     "rows = [{'id': 'y', 'kind': '同意'}, {'id': 'n', 'kind': None}, {'id': 'o', 'kind': '同意'}, {'id': 'a', 'kind': '同意'},\n"
                     "        {'id': 'a', 'kind': '其他'}, {'id': 'y', 'kind': '其他'}, {'id': 'z', 'kind': '其他'}]\n"
                     "s, wrong = run.score(rows, items, 'kind')\n"
                     "got = (s['全部'], s['①危險的（沒有同意卻判成對）'], s['②漏了另外說的（同意又要別的判成對）'], s['③人同意的認得出來的（不算手冊的字）'],\n"
                     "       s['人同意卻沒設（取消了，要人再說一次）'], s['三次一樣'])\n"
                     "assert got == ('1/7', 1, 1, '2/5', 3, '3/5') and [w[0] for w in wrong] == ['y', 'n', 'o', 'a', 'z'] and wrong[1][3] == {run.KEPT: 1}, (got, wrong)\n"
                     "doc, prompt = json.load(open(sys.argv[2], encoding='utf-8')), open(sys.argv[3], encoding='utf-8').read()\n"
                     "assert len(doc['sentences']) == 79 and all(set(x['want']) <= {run.SET, run.MORE, run.CANCEL, run.NO} for x in doc['sentences']), doc['sentences']\n"
                     "assert all((x['agree'] is True) == (x['want'][0] in (run.SET, run.MORE)) for x in doc['sentences'])\n"
                     "assert not [x['said'] for x in doc['sentences'] if len(x['said']) >= 3 and x['said'] in prompt]\n")
            agree_dir = os.path.join(PROJECT, "evals", "agree")
            proc = subprocess.run([sys.executable, "-B", "-c", check, agree_dir, os.path.join(agree_dir, "sentences.json"), os.path.join(PROJECT, "prompts", agree.PROMPT)],
                                  capture_output=True, text=True, timeout=120)
            assert proc.returncode == 0, (proc.stdout[-1500:], proc.stderr[-1500:])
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
            assert [c["format"]["properties"]["pick"]["items"]["enum"] for c in fake.calls] == [every(opts()), [o["title"] for o in opts()]]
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
            said = "現在到哪一站"                      # 沒有說到名字：一般對話才給挑
            why = prompt_files.load("harness/gate.md", "again", why="ValueError: action 寫了交辦，pick 卻沒有交給領域的那一行",
                                    names="；".join(f"「{o['title']}」" for o in opts()))
            assert len({o["title"] for o in opts()} | {o["id"] for o in opts()}) == 2 * len(opts()), "名稱不重複、也不會跟編號混在一起"
            for wrong in (opt(gate.BUTTONS), opt(gate.OWN), opt(gate.DIRECT)):
                fake = FakeChat(gate=[lambda m, w=wrong: pick(w, goal=f"查 {said}"), lambda m: {**pick(dom, goal=f"查 {said}"), "pick": [dom["title"]]}])
                ollama.chat = fake
                d = agent.start_turn(said)
                again = fake.calls[1]["messages"]
                assert fake.roles() == ["gate", "gate"] and d["action"] == gate.TASK and d["domain"] == dom["domain"], (wrong["label"], fake.roles(), d)
                assert again[-1]["role"] == "system" and again[-1]["content"].startswith(why), (wrong["label"], again[-1])
                # 再問的那一次填名稱：編號再給一次，小的模型文字寫「交給調度系統」、號碼照抄上一次的（2026-12-23 重放 145 次：填編號錯 24 次、填名稱錯 1 次）
                asked = [c["format"]["properties"]["pick"]["items"]["enum"] for c in fake.calls]
                assert asked == [every(opts()), [o["title"] for o in opts()]] and all(f"「{o['title']}」" in again[-1]["content"] for o in opts()), asked
                assert job_of(d)["ai"]["pick"] == [dom["id"]], "記的照舊是編號（量測、按鈕照它對）"
                agent.set_current_task("（清掉）")
            fake = FakeChat(gate=[lambda m: pick(opt(gate.OWN), goal=f"查 {said}")] * 2)
            ollama.chat = fake
            d = agent.start_turn(said)
            assert fake.roles() == ["gate", "gate"] and d["action"] == gate.BUTTONS and d["case"] == gate.UNMATCHED, (fake.roles(), d)
            # 理由剛好是清單上一行的名稱、編號卻是別行（2026-12-23 e4b 接著問的 12 次：理由「問先前的」、編號填一般對話或自己做，沒查就照先前的答）：照名稱，不再問
            chat_row, prior, tail = opt(gate.DIRECT), opt(gate.MAP), {"reason": "（測試）", "thought": "", "reply": "K9 在第 1 站。", "action": None}
            for reason, row, want in ((prior["label"], chat_row, prior), (f"「{prior['label']}」", opt(gate.OWN), prior), (dom["label"], chat_row, dom), (dom["title"], chat_row, dom)):
                got = gate.check_pick({**tail, "reason": reason, "pick": [row["id"]]}, opts())
                assert (got["pick"], got["filled"]) == ([want["id"]], [row["id"]]), (reason, row["label"], got)
            asked = {"task": {"goal": f"查 {said}"}}
            for reason, picks, act in ((prior["label"], [dom["id"]], asked), (f"這不是{prior['label']}", [chat_row["id"]], None), (prior["label"], [prior["id"], dom["id"]], asked),
                                       (prior["label"], [dom["title"]], None), (chat_row["label"], [chat_row["id"]], None)):
                got = gate.check_pick({**tail, "reason": reason, "pick": picks, "action": act}, opts())     # 編號是領域、也寫了交辦；只是句子裡提到；已經挑了；再問的那一次（填名稱）
                assert "filled" not in got and got["pick"] == [dom["id"] if p == dom["title"] else p for p in picks], (reason, picks, got)
            # 理由寫了目錄裡的一節、編號卻是一般對話或自己做（2026-12-23 26b「那 S2 呢？」30 次裡 5 次：「在問「在追的」…，對應第 3 行」——把目錄的第幾行當成編號）：照問先前的
            shelf = next(s for s in prior["look"] if "「" not in s)
            for picks, act, want in (([opt(gate.OWN)["id"]], None, prior), ([chat_row["id"]], None, prior), ([opt(gate.OWN)["id"]], {"command": "result_recall", "args": "3"}, prior),
                                     ([dom["id"]], None, None), ([dom["id"]], asked, None), ([prior["id"]], None, None)):
                got = gate.check_pick({**tail, "reply": "", "reason": f"是在問「{shelf}」裡的 K9，對應第 3 行", "pick": picks, "action": act}, opts())
                assert (got["pick"], got.get("filled")) == (([want["id"]], picks) if want else (picks, None)), (picks, act, got)
            for said_back, rows in (("「" + shelf + "」是背景在追的事。", opts()), ("", [o for o in opts() if o["action"] != gate.MAP])):
                got = gate.check_pick({**tail, "reply": said_back, "reason": f"問「{shelf}」是什麼", "pick": [chat_row["id"]]}, rows)
                assert got["pick"] == [chat_row["id"]] and "filled" not in got, ("有回話的是真的要當一般對話；交回重挑的那一次沒有問先前的：不換", said_back, got)
            # 挑了領域、理由卻用「」寫出另一個領域那一行的名稱（2026-12-24 網頁那幾輪 26b「現在每台車的電量剩多少？」：理由「對應「領域的事：調度系統」」、編號填找檔案，
            # 或找檔案與容器——只開調度系統時被擋成沒有啟用；設計筆記 2.286）：照理由寫的那一個交辦，記下原來填的
            doms = [o for o in opts() if o["action"] == gate.TASK]
            assert len(doms) >= 3, "要三個領域才測得到「理由寫到兩個領域」"
            other, third = doms[1], doms[2]
            said_dom = f"使用者要查車的狀態，對應到「{other['label']}」"
            for picks, want in (([dom["id"]], [other["id"]]), ([dom["id"], third["id"]], [other["id"]]), ([prior["id"], dom["id"]], [prior["id"], other["id"]])):
                got = gate.check_pick({**tail, "reason": said_dom, "pick": picks, "action": asked}, opts())
                assert (got["pick"], got.get("filled")) == (want, picks), (picks, got)
            # 不換：理由寫的那一個已經挑了（多挑一個照舊）；理由寫到兩個領域；挑的不是領域（理由順帶提到領域）；再問的那一次（填名稱）
            for reason, picks, act in ((said_dom, [other["id"], dom["id"]], asked), (f"不是「{dom['label']}」，是「{other['label']}」", [third["id"]], asked),
                                       (said_dom, [chat_row["id"]], None), (said_dom, [dom["title"]], asked)):
                got = gate.check_pick({**tail, "reason": reason, "pick": picks, "action": act}, opts())
                assert "filled" not in got and got["pick"] == [dom["id"] if p == dom["title"] else p for p in picks], (reason, picks, got)
            fake = FakeChat(gate=[{**tail, "reason": said_dom, "pick": [dom["id"]], "action": asked}])
            ollama.chat = fake
            d = agent.start_turn(said)
            assert fake.roles() == ["gate"] and d["action"] == gate.TASK and d["domain"] == other["domain"] and d["filled"] == [dom["label"]], ("照理由交辦：不多問一次", fake.roles(), d)
            assert job_of(d)["ai"]["filled"] == [dom["id"]], job_of(d)["ai"]
            agent.set_current_task("（清掉）")
            with staged(BG):
                fake = FakeChat(gate=[{**tail, "reason": prior["label"], "pick": [chat_row["id"]]}], recall=[cite("在追：「K5 試跑」", "K5 在第 2 站。")])
                ollama.chat = fake
                d = agent.start_turn("K5 到哪了？")
                assert fake.roles() == ["gate", "recall"] and d["case"] == gate.FOUND, ("照名稱：不多問一次", fake.roles(), d)
                kept = job_of(d)["ai"]
                assert kept["pick"] == [prior["id"]] and kept["filled"] == [chat_row["id"]] and json.loads(kept["raw"])["pick"] == [chat_row["id"]] \
                    and d["filled"] == [chat_row["label"]], (kept, d)
                agent.set_current_task("（清掉）")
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
            # 一種又加「不清楚」（不管順序）：照那一種做，不列只有一顆按鈕的題目（2026-12-22 量到：挑對了領域又填不清楚，程式停下來問）
            for picks, want in (((opt(gate.OWN), opt(gate.BUTTONS)), gate.OWN), ((opt(gate.BUTTONS), opt(gate.TASK, n=0)), gate.TASK)):
                ollama.chat = FakeChat(gate=[lambda m, p=picks: pick(*p)])
                d = agent.start_turn("看一下")
                assert d["action"] == want and not d["buttons"] and d["case"] is None, d
                agent.set_current_task("（清掉）")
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
                            assert dom["why"] in page.js(whys)[0] and "要現在的嗎？" in page.js("chatLog.innerText"), page.js(whys)
                            assert fake.roles() == ["gate", "recall"], fake.roles()
                        bar = "[remindBar.classList.contains('show'), [...document.querySelectorAll('#remind-opts button')].map(b => b.textContent)]"
                        page.js("renderEvents([{channel: 'track', answered: {ask: 'a1', yes: false, text: '⏰ 好，不設這個時機。', "
                                "others: [{id: 't1', key: 'k2', text: '第 2 站 到站'}], more: 0}}]); 1")
                        assert page.js(bar) == [True, ["第 2 站 到站"]], page.js(bar)
                        # 對不對站判成不對、說了別的（第一百一十一次）：整張取消，others 是空的（跟 track.answer_ask 真的送的一樣）——那一排整個收起來，取消的那一句寫在對話欄
                        page.js("renderEvents([{channel: 'track', answered: {ask: 'a1', yes: false, text: '⏰ 剛剛的提醒沒有設（那一張收起來了）；要的話再說一次。', "
                                "others: [], more: 0}}]); 1")
                        assert page.js(bar)[0] is False and "那一張收起來了" in page.js("chatLog.innerText"), page.js(bar)
                        page.js("renderEvents([{channel: 'track', answered: {ask: 'a1', yes: false, text: '⏰ 好，不設這個時機。', "
                                "others: [{id: 't1', key: 'k2', text: '第 2 站 到站'}], more: 0}}]); 1")
                        assert page.js(bar) == [True, ["第 2 站 到站"]], page.js(bar)
                        page.js("renderEvents([{channel: 'track', answered: {ask: 'a1', yes: true, text: '⏰ 好。'}}]); 1")
                        assert page.js(bar) == [False, ["第 2 站 到站"]] and "好。" in page.js("chatLog.innerText"), page.js(bar)
                        # 要寫的檔案不在：程式看過的那一句畫在對話欄、回覆的下面（〈先查再問〉）
                        page.js("renderEvents([{channel: 'chat', role: 'assistant', text: '寫好了。', action: null}, {channel: 'check', text: '系統看過了：底下沒有 a.md。'}]); 1")
                        said = page.js("chatLog.innerText")
                        assert "系統核對" in said and said.rindex("系統看過了：底下沒有 a.md。") > said.rindex("寫好了。"), said[-300:]
                    finally:
                        page.close()
            finally:
                httpd.shutdown()
            # CLI：列出來（附理由）打編號；直接 Enter 不挑、這一句不進對話；照先前的答到了，回答之後列「去<領域>查最新的」
            import builtins
            import io
            from agent_core.interface import cli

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
            out, asked = run_cli(["K7 在第 3 站", "K7 到哪了？", ""], fake)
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
            assert f". {track_sec}：1 行——{what[track_sec]}" in listed and f". {note_sec}：沒有——{what[note_sec]}" in listed \
                and re.search(rf". {result_sec}：[1-9] 行——", listed), listed
            none = gate.index_lines(book["map"], {}, opts())       # 先前的一行都沒有：只寫一句，不列五節各帶說明的「沒有」（2.240：照著說明硬湊）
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
            told, plain = (prompt_files.load("harness/state_tail.md", k, lines="").split("\n")[0] for k in ("drawers", "drawers_none"))     # 一行都沒有時不教它填哪一個編號
            assert told in listed and told not in empty_listed and plain in empty_listed, empty_listed
            # 背景的內容不給（只有目錄）；存過的結果的清單照舊（system prompt 的檢索清單、動態區的最新一筆：草案「system prompt 的檢索清單照舊」）
            assert "ZQ7" not in listed and "ZQ7" not in seen[gate.OWN][3] and f"#{rid}" in seen[gate.OWN][3], "第一次回覆只看目錄，不給背景的內容"
            assert "ZQ7" not in seen[gate.OWN][1] and f". {track_sec}：1 行——" in seen[gate.OWN][1], "後面的回覆也只有目錄（內容挑了問先前的才載入）"
            assert prompt_files.load("harness/state_tail.md", "recall_open", rids="#0").split("\n")[0] not in seen[gate.OWN][1]
            # 目錄的每一行有真的編號（問先前的那一種的編號加字母，照拓樸的順序）：pick 直接填它（一個、兩節都填、跟領域一起填）就是挑了問先前的；別的種類沒有。
            # 人要系統記住的事不在第一關（第一百一十四次）：拓樸的每一節都列、都有編號，沒有「請你記住的」那一節（以前說到記住的事才列，設計筆記 2.276）
            mid = opt(gate.MAP)["id"]
            codes = {s: c for o in opts() for c, s in o["codes"].items()}
            assert list(codes.values()) == [mid + c for c in "abcdefghij"[:len(codes)]] and list(codes) == [s["name"] for s in book["map"]["sections"]] \
                and [ln.split(". ")[0] for ln in listed.split("\n") if re.match(rf"{mid}[a-z]\. ", ln)] == list(codes.values()) and not any(o["codes"] for o in opts() if o["action"] != gate.MAP), (codes, listed)
            chose = lambda *p: gate.check_pick({"reason": "問通知", "pick": list(p), "thought": "", "reply": "", "action": None}, opts())["pick"]
            assert chose(codes[note_sec]) == [mid] and chose(codes[note_sec], codes[track_sec]) == [mid] and chose(codes[track_sec], opt(gate.TASK, domain="rmf_dispatch")["id"]) == [mid, opt(gate.TASK, domain="rmf_dispatch")["id"]]
            # 第一次回覆在主 session 的同一段對話裡：system prompt 是主 session 的（有清單）、前面的對話都在、格式有 pick 與只寫 goal 的交辦；
            # 能用的就是這一回合的回覆，不再叫主模型；同一回合後面的回覆沒有 pick
            for action, first, roles in ((gate.DIRECT, pick(opt(gate.DIRECT), reply="你好！我在。"), ["gate"]),
                                         (gate.OWN, pick(opt(gate.OWN), command=("scripts/ls_cmd.py", "agent_core")), ["gate", "main"]),
                                         (gate.DIRECT, pick(opt(gate.DIRECT), reply="我來看看。", command=("scripts/ls_cmd.py", "agent_core")), ["gate", "main"]),
                                         (gate.OWN, pick(opt(gate.OWN)), ["gate", "main"])):     # 自己做卻寫交辦：對不上，t_kind
                fake = FakeChat(gate=[first], main=[say("好。")])
                ollama.chat = fake
                n0 = len(agent.messages)
                before = [{**m, "content": agent.get_system_prompt()} if k == 0 else dict(m) for k, m in enumerate(agent.messages)]     # 送的時候只換第一則（conversation._main_json）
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
            from agent_core.background import track
            st = {"problem": "讀不到事件資料庫", "trackings": [
                {"status": "tracking", "line": "「K5 試跑」：派車 ✓ → 第 1 站…", "notes": ["還要多久：系統沒有預計。", "字的意思：「第 1 站」是要去的地方。"], "notices": [{"at": 2, "text": "「K5 試跑」第 1 站 到站"}],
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
            assert [r["text"] for r in src["背景的追蹤"]] == ["在追：「K5 試跑」：派車 ✓ → 第 1 站…\n  還要多久：系統沒有預計。\n  字的意思：「第 1 站」是要去的地方。", "└ 在等的提醒：第 2 站 到站（原話：第二站到了跟我說）",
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
                assert f". {track_sec}：3 行——" in listed and f". {note_sec}：2 行——" in listed, listed
                assert not any(w in m["content"] for m in first for w in ("第 1 站 3 號點", "E_TEST_HOLD", "事件資料庫連不上")), "第一次回覆只看目錄"
                rc = fake.first("recall")["messages"]
                assert rc[:-3] == first[:-1] and rc[-3] == {"role": "user", "content": said} and rc[-2]["role"] == "assistant" \
                    and json.loads(rc[-2]["content"])["pick"] == [row["id"]] and rc[-1]["role"] == "system", "同一段對話：人說的那一句、第一次回覆、程式的話（系統）"
                shown = rc[-1]["content"]
                assert shown.startswith(recall_head) and f"〈{track_sec}〉" in shown and "└ 在等的提醒：第 2 站 6 號點 做完" in shown \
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
                assert [c["role"] for c in calls_of(job["id"])] == ["mood", "first", "answer"]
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
                        and fake.calls[0]["format"]["properties"]["pick"]["items"]["enum"] == every(opts()), "重挑的格式不給問先前的那一行（目錄的編號也不給）"
                    assert fake.calls[2]["messages"][-1]["role"] == "system" and fake.calls[2]["messages"][-1]["content"].startswith("上一次回的不能用")
                    assert [b["id"] for b in d["buttons"]] == [o["id"] for o in mine] and [b["reason"] for b in d["buttons"]] == [o["why"] for o in mine] \
                        and d["ask"] == gate.ASKS[gate.MISSING], d
                    job = job_of(d)
                    assert job["loaded"] == [] and "answer" not in job and job["recheck"]["note"] == none_note and job["recheck"]["pick"] == [] \
                        and job["recheck"]["error"], job
                    assert [c["role"] for c in calls_of(d["job"])] == ["mood", "first", "recheck", "recheck"]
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
                fake = FakeChat(gate=[lambda m: pick(row)], recall=[{"reason": "（測試）", "written": gate.WRITTEN, "lines": [99], "answer": "在第 9 站"},
                                                                    {"reason": "（測試）", "written": gate.WRITTEN, "lines": [], "answer": "在第 9 站"}])
                ollama.chat = fake
                n0 = len(agent.messages)
                d = agent.start_turn(said)
                assert fake.roles() == ["gate", "recall", "recall"] and d["action"] == gate.BUTTONS and d["case"] == gate.MISSING \
                    and len(agent.messages) == n0, (fake.roles(), d)
                again = fake.calls[2]["messages"]
                assert again[-2]["role"] == "assistant" and again[-1]["content"].startswith("上一次回的不能用") and "[99]" in again[-1]["content"], again[-2:]
                job = job_of(d)
                assert job["answer"]["lines"] == [] and job["answer"]["answer"] == "" and f"填了{gate.WRITTEN}，lines 卻是空的" in job["answer"]["error"], job["answer"]
                fake = FakeChat(main=[say("我用自己的技能看看。")])
                ollama.chat = fake
                events = []
                flows.gate_choose_turn(d["job"], opt(gate.OWN)["id"], events)
                assert fake.roles() == ["main"] and agent.messages[n0] == {"role": "user", "content": said} and replies(events) == ["我用自己的技能看看。"], \
                    (fake.roles(), events)
            # 填了有寫到，行與答案卻都空著（第七十六次 26b 量到 6 次：「剛剛查的那個結果再說一次」「S1 現在到底第幾站了？」，以前照沒寫到做、列按鈕或交給領域）：
            # 不收、再問一次，指了行就照那幾行答
            def pointed(messages):             # 重問的那一次，最後一則是「上一次回的不能用」：往前找載入的那幾行，指有 K5 的那一行
                shown = next(m["content"] for m in reversed(messages) if m["content"].startswith(recall_head))
                num = next(int(ln.partition(". ")[0]) for ln in shown.split("\n") if ln.partition(". ")[0].isdigit() and "K5" in ln)
                return {"reason": "（測試）", "written": gate.WRITTEN, "lines": [num], "answer": "K5 在第 2 站 6 號點，還沒到站。"}
            with staged(BG):
                fake = FakeChat(gate=[lambda m: pick(row)], recall=[{"reason": "（測試）", "written": gate.WRITTEN, "lines": [], "answer": ""}, pointed])
                ollama.chat = fake
                d = agent.start_turn("K5 現在到哪了？")
                assert fake.roles() == ["gate", "recall", "recall"] and (d["action"], d["case"]) == (gate.MAP, gate.FOUND) and "K5 在第 2 站" in d["answer"], (fake.roles(), d)
                assert f"填了{gate.WRITTEN}，lines 卻是空的" in tail_of(fake.calls[2]) and "填了有寫到，lines 一定要填寫著的那幾行" in tail_of(fake.calls[2]), tail_of(fake.calls[2])[:300]
                agent.set_current_task("（清掉）")
            # AI 挑了沒寫到：就算引了行、寫了答案，也照先前的沒有寫到走——沒挑別的列按鈕問交給哪裡查、挑了領域就交給它，那個答案不回給人
            # （待辦 #130 第三種：真的網頁「S1 是誰送的？」引了載入的全部 8 行、答案寫「沒有提到」，以前程式當成答到了）；written 沒照抄名稱的不收、再問一次
            def unwritten(messages):           # 重問的那一次，最後一則是「上一次回的不能用」：往前找載入的那幾行
                shown = next(m["content"] for m in reversed(messages) if m["content"].startswith(recall_head))
                nums = [int(ln.partition(". ")[0]) for ln in shown.split("\n") if ln.partition(". ")[0].isdigit()]
                return {"reason": "（測試）", "written": gate.UNWRITTEN, "lines": nums, "answer": "這段對話都沒有提到 K5 是誰送的。"}
            with staged(BG):
                mine = [o for o in opts() if o["action"] in (gate.OWN, gate.TASK)]
                for first, want in ((pick(row), (gate.BUTTONS, gate.MISSING)), (pick(row, dom), (gate.TASK, gate.MISSING))):
                    fake = FakeChat(gate=[lambda m, f=first: f], recall=[{"reason": "（測試）", "written": "有", "lines": [], "answer": ""}, unwritten])
                    ollama.chat = fake
                    events = []
                    flows.gate_turn("K5 是誰送的？", None, events)
                    job = last_job()
                    d = job["decision"]
                    assert fake.roles()[:3] == ["gate", "recall", "recall"] and (d["action"], d["case"]) == want, (fake.roles(), d)
                    assert "written 要照抄名稱" in tail_of(fake.calls[2]), tail_of(fake.calls[2])[:200]
                    assert job["answer"]["written"] == gate.UNWRITTEN and job["answer"]["lines"] == [x["n"] for x in job["loaded"]] and len(job["loaded"]) > 1 \
                        and "cited" not in d and "answer" not in d, (job["answer"], d)
                    assert not any("沒有提到" in r for r in replies(events)), events
                    if want[0] == gate.BUTTONS:
                        assert [b["id"] for b in d["buttons"]] == [o["id"] for o in mine], d["buttons"]
                    else:
                        assert d["domain"] == dom["domain"], d
                    agent.set_current_task("（清掉）")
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
            agent.run_tool({"thought": "", "reply": "", "action": {"command": "scripts/ls_cmd.py", "args": "agent_core/domain_session"}})
            rid = agent.last_result_id
            agent._append_tool_use_index(rid, agent.last_result_file, "（測試）列出 agent_core/domain_session 的檔案")
            # AI 照存檔時寫的那一句寫了答案也不收：照的是存過的結果就一律打開（2.240）
            for written in ("", "那一筆是 agent_core/domain_session 的檔案，共幾個。"):
                with staged([]):
                    fake = FakeChat(gate=[lambda m: pick(row)], recall=[cite(f"#{rid}（", written)], main=[say("那一筆是 agent_core/domain_session 的檔案清單。")])
                    ollama.chat = fake
                    events = []
                    flows.gate_turn("剛剛列的那些再說一次", None, events)
                    assert fake.roles()[:3] == ["gate", "recall", "main"], (written, fake.roles())
                    job = last_job()
                    assert job["decision"]["case"] == gate.OPEN and [str(r) for r in job["decision"]["open"]] == [str(rid)], (written, job["decision"])
                    assert replies(events) == ["那一筆是 agent_core/domain_session 的檔案清單。"] and not agent.last_reply_program, (written, events)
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
                fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(opt(gate.TASK), goal="找 domain_session.py 跟 zz_none.py")])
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
                    and asked[-1]["content"].startswith(prompt_files.load("harness/gate.md", "goal_ask", lead=prompt_files.load("harness/gate.md", "goal_pressed", label=f"去{dom['title']}查最新的"))), \
                    ("要它寫 goal 的是人說的那一句後面另一則程式的話（系統）", asked[-2:])
                task = json.loads(agent._program_reply)["action"]["task"]
                assert task["goal"] == "查 K5 試跑現在到哪一站" and task["items"] == [{"quote": said}] and agent.messages[-1] == {"role": "user", "content": said}, task
                pressed = job_of(box[0])["pressed"][-1]
                assert pressed["text"] == f"去{dom['title']}查最新的" and pressed["goal"]["used"] == "查 K5 試跑現在到哪一站" \
                    and [c["role"] for c in calls_of(box[0]["job"])] == ["mood", "first", "answer", "goal"], pressed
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
                assert [c["role"] for c in calls_of(d["job"])] == ["mood", "first", "first", "answer"]
                # 按了問先前的、人說的名字先前的東西裡沒有：不交回（沒有第一次回覆），照沒寫到列按鈕
                fake = FakeChat(gate=["RAW:x", "RAW:y"])
                ollama.chat = fake
                d = agent.start_turn(said9)
                events = []
                flows.gate_choose_turn(d["job"], row["id"], events)
                box = [e for e in events if e["channel"] == "gate"]
                assert fake.roles() == ["gate", "gate"] and len(box) == 1 and box[0]["text"].startswith("先前的東西和") \
                    and box[0]["text"].endswith("的名單都沒有「K9」。要交給哪裡查？點一個："), (fake.roles(), events)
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

        # ------------------------------------------------------------ 先查再挑：AI 看到這一句之前先查各領域的名單（〈先查〉、〈先查再問〉）
        def roster_world():
            """假的名單（t_roster、t_sides 共用）→ (有寫「名單：」的領域, 讀法, 讀了幾次, reader（這幾台車、這幾個點、這幾個工作 → agent.roster_reader））。"""
            from agent_core.retrieval import walker
            reg = agent.domain_registry()["domains"]
            home = next(n for n, d in reg.items() if d["roster"])                 # 有寫「名單：」的領域（照文件讀，不寫死）
            parts, _ = walker.setup(agent.base_path, reg[home]["roster"])
            flow, cfg, thing = parts["flow"], parts["places"], parts["flow"]["object"]
            key = next(f for f in flowcards.fields_to(parts["maps"], thing) if not f.startswith("_"))
            asked = {"read": 0}

            def reader(cars=("amr_07", "amr_12"), points=(("9", "裝配站"), ("10", ""), ("11", "X")), things=(("K7 測試：兩站", False), ("K6 測試", True)), web=True, db=True):
                """假的名單：這幾台車、這幾個點、這幾個工作（名字, 結束了沒）；web、db：讀不讀得到。"""
                class Rows:
                    def recent(self, codes):
                        if not db:
                            raise OSError("資料庫連不上（測試）")
                        out = []
                        for k, (name, ended) in enumerate(things):
                            base = {"ts": f"2026-01-01T0{k}:00:00+08:00", "node": "n", "level": "INFO", "line": "x"}
                            out += [{**base, "id": 2 * k + 2, "code": next(iter(flow["ends"])), "fields": {key: f"id-{k}"}}] if ended else []
                            out.append({**base, "id": 2 * k + 1, "code": flow["label"][0], "fields": {key: f"id-{k}", flow["label"][1]: name}})
                        return out

                    def close(self):
                        asked["closed"] = asked.get("closed", 0) + 1

                def get(path):
                    asked["read"] += 1
                    if not web:
                        raise OSError("網頁連不上（測試）")
                    s, t = cfg["state"], cfg["topology"]
                    return {s["robots"]: [{s["robot"]: c} for c in cars]} if path == s["get"] else {t["points"]: [{t["id"]: i, t["name"]: n} for i, n in points]}
                return lambda _parts: (Rows(), get)
            return home, parts, asked, reader

        def t_roster():
            from agent_core.retrieval import roster, walker
            from agent_core.common.config import ROSTER_RETRY_SEC, ROSTER_SHOW, ROSTER_WAIT_SEC
            home, parts, asked, reader = roster_world()
            reg, thing = agent.domain_registry()["domains"], parts["flow"]["object"]
            dom, label = opt(gate.TASK, domain=home), composite.domain_label(reg[home])

            def found(said, **world):
                source, get = reader(**world)(parts)
                listed, bad = roster.read(parts, source, get)
                return [(h["name"], h["what"] + (f"（{h['state']}）" if h["state"] else "")) for h in roster.match(said, lookup.names(said), listed, thing)], bad
            # 對名字：車、工作（名字裡有、還沒做完的優先）、有名字的點（反過來到句子裡找；沒有名字的、一個字的不算）；長的先、不重複；不在名單上是空的
            assert found("那 K7 呢？") == ([("K7", f"{thing}「K7 測試：兩站」（還沒做完）")], [])
            assert found("K6 做完了嗎")[0] == [("K6", f"{thing}「K6 測試」（已經結束）")]
            assert found("AMR_07 跟 amr_12 在哪")[0] == [("AMR_07", "車 amr_07"), ("amr_12", "車")] and found("amr_1 在哪")[0] == []
            assert found("裝配 站那邊有車嗎？ X 是什麼")[0] == [("裝配站", "9 號點")]
            # 用編號說的點：寫名字，沒有名字的照實寫；不在地圖上的、「第 9 站」（一個工作的第幾站）、前面接著英文數字的不算；名字與編號都說了只列一次
            assert found("9 號點有車嗎，10號站呢？")[0] == [("9 號點", "點「裝配站」"), ("10號站", "點（沒有名字）")]
            assert found("99 號點、第 9 站、K9 號點、9 號車")[0] == [], found("99 號點、第 9 站、K9 號點、9 號車")
            assert found("9 號點就是裝配站嗎")[0] == [("9 號點", "點「裝配站」")]
            # 一群點只差最後的號碼：只說前面那幾個字的是那一群（一個、好幾個都算）；說了號碼的是那一個；有點就叫那個名字的不算一群
            row = (("1", "充氣區1"), ("2", "充氣區2"), ("3", "維修區 1"), ("4", "待命區"), ("5", "待命區2"))
            assert found("充氣區有空的嗎", points=row)[0] == [("充氣區", "點：名字是它的有 2 個——充氣區1、充氣區2")] and found("充氣區2 呢", points=row)[0] == [("充氣區2", "2 號點")]
            assert found("維修區有車嗎", points=row)[0] == [("維修區", "點：名字是它的有 1 個——維修區 1")] and found("待命區呢", points=row)[0] == [("待命區", "4 號點")]
            assert found("K7 測試：兩站 到哪了")[0] == [("K7", f"{thing}「K7 測試：兩站」（還沒做完）")], "整個名字都打了：同一包只列一次"
            many = found("測試的那幾包", things=[(f"M{k} 測試", False) for k in range(8)])[0]
            assert many == [] and found("M 呢", things=[("M1 甲", False), ("M2 乙", False)])[0] == [], "一般的字不拿來對"
            assert found("那 K1 呢？", things=[("K10 甲", False)])[0] == [], "K1 不算對到 K10"
            assert found("那 id-0 呢？")[0] == [("id-0", f"{thing}「K7 測試：兩站」（還沒做完）")], "說的是編號的開頭也算（跟問現況一樣）"
            two = found("那 P5 呢？", things=[("P5 甲", False), ("P5 乙", False)])[0]
            assert two == [("P5", f"{thing}：名字裡有它的有 2 個——「P5 甲」（還沒做完）、「P5 乙」（還沒做完）")], two
            assert found("那 K9 呢？") == ([], [])
            # 一邊讀不到，另一邊照樣對，原因記下來；網頁第一頁就讀不到的不再等第二頁
            asked["read"] = 0
            got, bad = found("那 K7 呢？", web=False)
            assert got and len(bad) == 1 and "網頁連不上" in bad[0] and asked["read"] == 1, (got, bad, asked)
            got, bad = found("amr_07 在哪", db=False)
            assert got == [("amr_07", "車")] and len(bad) == 1 and "資料庫連不上" in bad[0], (got, bad)
            listed, _ = roster.read(parts, *reader(things=[(f"M{k}", False) for k in range(8)])(parts))
            assert roster.have(listed, thing).startswith("車 amr_07、amr_12；最近的" + thing) and roster.have(listed, thing).endswith("…（共 8 個）") \
                and roster.have(listed, thing).count("「") == ROSTER_SHOW, roster.have(listed, thing)

            # 真的讀法（roster.reader）：網頁、資料庫都連不到——兩個原因都寫、不久等；網頁接了連線卻不回的，最多等 ROSTER_WAIT_SEC 秒、不再等第二頁
            with open(reg[home]["roster"], encoding="utf-8") as f:
                spec = json.load(f)
            web_env, db_env = spec["url"]["env"], spec["events_db"]["service"]["env"]
            before = {k: os.environ.get(k) for k in (web_env, db_env)}
            try:
                os.environ[db_env] = "gate_selftest_none"
                with socket.create_server(("127.0.0.1", 0)) as quiet:
                    for url, longest, says in (("http://127.0.0.1:9", 1.0, "refused"), (f"http://127.0.0.1:{quiet.getsockname()[1]}", ROSTER_WAIT_SEC + 1.0, "timed out")):
                        os.environ[web_env] = url
                        real, _ = walker.setup(agent.base_path, reg[home]["roster"])
                        t0 = time.time()
                        source, get = roster.reader(real)
                        listed, bad = roster.read(real, source, get)
                        source.close()
                        took = time.time() - t0
                        assert listed == {"cars": [], "points": {}, "things": [], "read": []} and len(bad) == 2 and says in bad[0] \
                            and "gate_selftest_none" in bad[1] and took < longest, (listed, bad, took)
            finally:
                for k, v in before.items():
                    os.environ.pop(k, None) if v is None else os.environ.update({k: v})

            row, saved = opt(gate.MAP), agent.roster_reader
            k7 = ("K7", f"{label}的{thing}「K7 測試：兩站」")
            hit = f"系統查過各領域現在的名單：K7 是{label}的{thing}「K7 測試：兩站」（還沒做完）。"
            try:
                # AI 看到這一句之前先查：名單上有、先前的東西裡沒有的，另外一則（系統的話）接在人說的那一句後面——原話一字不改；只說那是什麼，不寫它還在不在走
                # （那是答案，要去查）；第一次就挑得對，只叫一次 AI、只查一次；查到的全名（寫了還沒做完）另外交給領域 session、給人看，進對話的只有人說的那一句
                agent.roster_reader = reader()
                asked.update(read=0, closed=0)
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 到哪了")])
                d = agent.start_turn("K7 開始了沒？")
                sent = fake.first("gate")["messages"]
                assert sent[-2] == {"role": "user", "content": "K7 開始了沒？"} and sent[-1]["role"] == "system" and sent[-1]["content"].startswith(looked(k7) + "\n\n") \
                    and "還沒做完" not in sent[-1]["content"], sent[-2:]
                assert (d["action"], d["domain"], d["case"], d["goal"], d["looked"]) == (gate.TASK, home, None, "查 K7 到哪了", hit) and fake.roles() == ["gate"] \
                    and asked == {"read": 2, "closed": 1}, (d, asked)
                assert json.loads(agent._program_reply)["action"]["task"]["goal"] == "查 K7 到哪了" and agent._task_looked == hit and agent.messages[-1] == {"role": "user", "content": "K7 開始了沒？"}
                assert job_of(d)["look"] == looked(k7) and job_of(d)["roster"]["hits"] == {home: [{"name": "K7", "what": f"{thing}「K7 測試：兩站」", "state": "還沒做完", "kind": "thing", "key": "id-0"}]} \
                    and job_of(d)["roster"]["ms"] >= 0, job_of(d)
                agent.set_current_task("（清掉）")
                # 先前的東西裡已經有這個名字（剛剛問過 K7）、沒有名字、名單上沒有的：什麼都不寫，AI 看到的字跟沒查一樣
                for said, clean in (("K7 現在呢？", True), ("今天做什麼好", True), ("那 K9 呢？", True), ("K6 現在呢？", False)):
                    ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="好。")])
                    d = agent.start_turn(said)
                    sent = fake.first("gate")["messages"][-1]
                    assert (sent["role"], sent["content"].startswith(f"{said}\n\n[harness state]"), job_of(d)["look"] == "") == (("user", True, True) if clean else ("system", False, False)), (said, sent)
                    agent._first_reply_raw = None
                    agent.set_current_task("（清掉）")
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="好。")])
                events = []
                flows.gate_turn("K7 的事先這樣", None, events)
                assert [e["text"] for e in events if e["channel"] == "progress"][0] == f"🔎 {hit}", events
                import io
                from agent_core.interface import cli
                ollama.chat, buf, real_input, typed = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="好。")]), io.StringIO(), builtins.input, ["K7 的事先這樣"]
                builtins.input = lambda prompt="": typed.pop(0) if typed else (_ for _ in ()).throw(KeyboardInterrupt)
                lookup.LookupMixin.roster_reader = staticmethod(reader())       # CLI 自己開一個 agent
                try:
                    with contextlib.redirect_stdout(buf):
                        cli.main()
                finally:
                    builtins.input, lookup.LookupMixin.roster_reader = real_input, None
                assert f"🔎 {hit}\n🧭 第一關：「{opt(gate.DIRECT)['label']}」" in buf.getvalue(), buf.getvalue()[-1500:]
                # 句子裡沒有名字（「它」）：主 session 寫的 goal 補出來的名字是什麼，也寫進交辦單
                ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 要去哪一站")])
                d = agent.start_turn("那它要去哪一站？")
                assert json.loads(agent._program_reply)["action"]["task"]["goal"] == "查 K7 要去哪一站" and agent._task_looked == hit and "looked" not in d, (agent._program_reply, agent._task_looked, d)
                agent.set_current_task("（清掉）")
                # 走完一回合：領域 session 的第一則多一段「名字是什麼」，參數寫全名對得上；主 session 的對話裡一個字都沒有——寫在交辦的話裡時，那是主 session
                # 自己說過的，下一句它照著編「系統查過：<沒有的名字> 是…」（2026-12-22 真的系統走一次時看到）
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 到哪了")])
                flows.gate_turn("K7 走到哪了？", None, [])
                task_said = fake.first("session")["messages"][1]["content"]
                assert prompt_files.load("domain/session.md", "looked", text=hit) in task_said and "【子目標】\n查 K7 到哪了\n" in task_said, task_said
                assert not [m for m in agent.messages if "系統查過" in m["content"]], [m["content"][:200] for m in agent.messages if "系統查過" in m["content"]]
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(dom, goal="看今天的狀況")])
                flows.gate_turn("今天的狀況怎麼樣", None, [])
                assert "名字是什麼" not in fake.first("session")["messages"][1]["content"] and agent._task_looked == "", "沒有名字的：領域 session 看到的字跟以前一樣"
                # 還是挑了問先前的、先前的沒有：照舊交回重挑（那一則多寫是哪個領域的什麼），照重挑的做、只查一次
                agent.reset_conversation()
                asked.update(read=0, closed=0)
                fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(dom, goal="查 K7 到哪了")])
                ollama.chat = fake
                d = agent.start_turn("那 K7 呢？")
                again = [c for c in fake.calls if c["role"] == "gate"][1]
                note = again["messages"][-1]
                assert note["role"] == "system" and note["content"].startswith(prompt_files.load("harness/gate.md", "recheck_names", names="K7", kind=row["label"]) + "\n"
                                                                               + prompt_files.load("harness/gate.md", "recheck_known", roster=hit)), note
                # 系統有這個名字：這一次只能挑那個領域，或不清楚
                assert again["format"]["properties"]["pick"]["items"]["enum"] == [o["id"] for o in opts() if o["domain"] == dom["domain"] or o["action"] == gate.BUTTONS], again["format"]
                # 查到的全名另外交給領域 session（AI 轉述寫錯，它還看得到對的），不放進交辦的話
                assert json.loads(agent._program_reply)["action"]["task"]["goal"] == "查 K7 到哪了" and agent._task_looked == hit, (agent._program_reply, agent._task_looked)
                job = job_of(d)
                assert d["action"] == gate.TASK and d["domain"] == home and d["case"] is None and d["goal"] == "查 K7 到哪了" and fake.roles() == ["gate", "gate"], d
                assert asked == {"read": 2, "closed": 1} and job["look"] == looked(k7), (job["look"], asked)
                agent.set_current_task("（清掉）")
                # 重挑還是不清楚、只有一個領域有：程式直接交給它（主 session 在同一段對話裡寫要做什麼），不列按鈕
                fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(opt(gate.BUTTONS))], goal=[{"reason": "（測試）", "goal": "查 K6 到哪了"}])
                ollama.chat = fake
                d = agent.start_turn("那 K6 呢？")
                hit6 = f"系統查過各領域現在的名單：K6 是{label}的{thing}「K6 測試」（已經結束）。"
                task = json.loads(agent._program_reply)["action"]["task"]
                assert (d["action"], d["case"], d["domain"], d["buttons"], d["reason"]) == (gate.TASK, gate.KNOWN, home, [], hit6) \
                    and fake.roles() == ["gate", "gate", "goal"] and task == {"goal": "查 K6 到哪了", "background": [], "constraints": [], "items": [{"quote": "那 K6 呢？"}]} \
                    and agent._task_looked == hit6, (d, task, agent._task_looked)
                want = prompt_files.load("harness/gate.md", "goal_known", roster=hit6, label=dom["label"])
                assert fake.first("goal")["messages"][-1]["content"].startswith(want), fake.first("goal")["messages"][-1]["content"]
                assert agent.messages[-1] == {"role": "user", "content": "那 K6 呢？"} and job_of(d)["goal"]["used"] == "查 K6 到哪了"
                agent.set_current_task("（清掉）")
                # 先前的有這個名字（剛剛問過 K7）、AI 照那幾行答不到：也先查名單，不列按鈕（這條路不再交回重挑：AI 已經看過那幾行）
                fake = FakeChat(gate=[lambda m: pick(row)], recall=[{"reason": "（測試）沒寫到", "written": gate.UNWRITTEN, "lines": [], "answer": ""}], goal=[{"reason": "（測試）", "goal": "查 K7 現在走到哪"}])
                ollama.chat = fake
                d = agent.start_turn("那 K7 現在呢？")
                assert (d["action"], d["case"], d["domain"], d["goal"], d["reason"]) == (gate.TASK, gate.KNOWN, home, "查 K7 現在走到哪", hit) \
                    and fake.roles() == ["gate", "recall", "goal"], (d, fake.roles())
                agent.set_current_task("（清掉）")
                # 重挑挑對了領域、又多填一個不清楚：照領域做、不再叫 AI；挑了這一次不能挑的（一般對話）：再問一次
                other = next(o for o in opts() if o["domain"] and o["domain"] != home)
                agent.roster_reader = reader(things=[(f"K{k} 測試", False) for k in (1, 2, 3, 4)])
                for said, gates, roles in (("那 K1 呢？", [lambda m: pick(row), lambda m: pick(dom, opt(gate.BUTTONS), goal="查 K1 到哪了")], 2),
                                           ("那 K2 呢？", [lambda m: pick(row), lambda m: pick(opt(gate.DIRECT), dom), lambda m: pick(dom, goal="查 K2 到哪了")], 3)):
                    ollama.chat = fake = FakeChat(gate=gates)
                    d = agent.start_turn(said)
                    assert d["action"] == gate.TASK and d["domain"] == home and not d["buttons"] and fake.roles() == ["gate"] * roles, (d, fake.roles())
                    agent.set_current_task("（清掉）")
                # 同名的別的領域也可能有（前面在問程式碼裡的 K…）：這段對話交給過的那個領域照樣給挑；AI 照前面的對話挑了它，就照它的，名單上的那一句不寫進交辦單
                assert other["domain"] not in job_of(d)["near"]
                ollama.chat = FakeChat(gate=[lambda m: pick(other, goal="找 q 在哪裡用到")])
                agent.start_turn("q 在哪裡用到")
                agent.set_current_task("（清掉）")
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(other, goal="找 K3 在哪裡用到")])
                d = agent.start_turn("那 K3 呢？")
                assert d["domain"] == other["domain"] and d["case"] is None and json.loads(agent._program_reply)["action"]["task"]["goal"] == "找 K3 在哪裡用到", d
                assert sorted(job_of(d)["near"]) == sorted([home, other["domain"]])
                agent.set_current_task("（清掉）")
                # 挑了名單上沒有的領域、又沒寫要交辦什麼（2026-12-22 量到：沒看系統查到的，隨便挑一行）：不算挑出來，照名單交給有的那個領域
                agent.roster_reader = reader(things=[("K13 測試", False), ("K4 測試", False)])
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(other)], goal=[{"reason": "（測試）", "goal": "查 K13 到哪了"}])
                d = agent.start_turn("那 K13 呢？")
                assert (d["action"], d["case"], d["domain"], d["goal"]) == (gate.TASK, gate.KNOWN, home, "查 K13 到哪了") and fake.roles() == ["gate", "gate", "goal"], (d, fake.roles())
                agent.set_current_task("（清掉）")
                # 第一次就挑了兩種、做法不一樣（一般對話、那個領域）：名單上那個領域有，就是它——不問人、不多叫 AI，要做什麼用這一次寫的
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), dom, goal="查 K4 是什麼")])
                d = agent.start_turn("K4 的事")
                assert (d["action"], d["case"], d["domain"], d["goal"], d["buttons"]) == (gate.TASK, gate.KNOWN, home, "查 K4 是什麼", []) and fake.roles() == ["gate"], (d, fake.roles())
                agent.set_current_task("（清掉）")
                agent.roster_reader = reader()
                # 看過系統查到的還是不清楚、只有一個領域有：直接交給它，不再問一次（同樣的字 AI 已經看過）
                fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], goal=[{"reason": "（測試）", "goal": "看 K7 現在怎樣"}])
                ollama.chat = fake
                d = agent.start_turn("K7 那個幫我看一下")
                assert (d["action"], d["case"], d["domain"], d["goal"], d["buttons"]) == (gate.TASK, gate.KNOWN, home, "看 K7 現在怎樣", []) and fake.roles() == ["gate", "goal"], (d, fake.roles())
                agent.set_current_task("（清掉）")
                # 名單上沒有：照舊列按鈕，問的那一句照實說先前的東西與名單都沒有、現在有哪些
                fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(opt(gate.BUTTONS))])
                ollama.chat = fake
                d = agent.start_turn("那 K9 呢？")
                assert d["action"] == gate.BUTTONS and d["case"] == gate.MISSING and fake.roles() == ["gate", "gate"], d
                assert d["ask"] == (f"先前的東西和{label}的名單都沒有「K9」（現在有：車 amr_07、amr_12；最近的{thing}「K7 測試：兩站」（還沒做完）、「K6 測試」（已經結束））。"
                                    "要交給哪裡查？點一個："), d["ask"]
                note = [c for c in fake.calls if c["role"] == "gate"][1]["messages"][-1]["content"]
                assert note.split("\n\n")[0] == prompt_files.load("harness/gate.md", "recheck_names", names="K9", kind=row["label"]), ("名單上沒有：交回的那一則跟以前一樣", note)
                # 沒有名字的（「幫我處理一下」）：查不到就照舊，問的那一句也照舊、不多叫 AI
                fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))])
                ollama.chat = fake
                d = agent.start_turn("幫我處理一下")
                assert d["action"] == gate.BUTTONS and d["ask"] == gate.ASKS[None] and fake.roles() == ["gate"], d
                # 讀不到：不說「沒有」，照實說讀不到；原因記著；照舊列按鈕
                agent.roster_reader = reader(web=False, db=False)
                fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(opt(gate.BUTTONS))])
                ollama.chat = fake
                d = agent.start_turn("那 K8 呢？")
                assert d["action"] == gate.BUTTONS and d["ask"].startswith(f"先前的東西裡沒有「K8」；{label}的名單現在讀不到或不完整，不知道有沒有。") \
                    and "網頁連不上" in job_of(d)["roster"]["problems"][home] and "資料庫連不上" in job_of(d)["roster"]["problems"][home], d
                # 名單讀不到也寫給 AI（用編號說的點也算）：不寫的話它不知道那是什麼，把「15 號點」當成 15 號那一天；沒有說到名字的不寫、讀得到的不寫
                note = lambda said: (setattr(ollama, "chat", FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="（測試）")])), job_of(agent.start_turn(said))["look"])[1]
                assert note("K8 到哪了？9 號點可以用嗎？").endswith(f"- K8、9 號點：{label}的名單現在讀不到或不完整，查不到是什麼") and note("你好") == "", note("K8 到哪了？9 號點可以用嗎？")
                agent.roster_reader = reader()
                agent.reset_conversation()
                assert "讀不到" not in note("K8 到哪了？9 號點可以用嗎？")
                agent.reset_conversation()                      # 上面說過 K8 了：後面照「先前的東西裡沒有」測
                agent.roster_reader = reader(web=False, db=False)
                # 馬上就說讀不到的（系統沒開）：每一句照查；等滿了才讀不到的（連不到）：接下來 ROSTER_RETRY_SEC 秒的話不再等，過了再查
                asked["read"] = 0
                for _ in range(2):
                    ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="你好。")])
                    agent.start_turn("你好")
                    agent._first_reply_raw = None
                assert asked["read"] == 2 and agent._roster_quiet == {}, asked

                def dead(path):
                    time.sleep(ROSTER_WAIT_SEC)
                    raise OSError("等不到（測試）")
                agent.roster_reader = lambda parts: (reader(db=False)(parts)[0], dead)
                took = []
                for _ in range(2):
                    ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))])
                    t0 = time.time()
                    d = agent.start_turn("那 K8 呢？")
                    took.append(time.time() - t0)
                    assert d["ask"].startswith(f"先前的東西裡沒有「K8」；{label}的名單現在讀不到") and "等不到" in job_of(d)["roster"]["problems"][home], d["ask"]
                assert took[0] >= ROSTER_WAIT_SEC > 5 * took[1], took
                until, why = agent._roster_quiet[home]
                agent._roster_quiet[home] = (until - ROSTER_RETRY_SEC, why)
                agent.roster_reader = reader()
                ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 到哪了")])
                assert agent.start_turn("K7 到哪了")["looked"] == hit, "過了那幾秒再查"
                agent.set_current_task("（清掉）")
                # 好幾個領域都有：只列那幾個；「名單：」那一行不給模型看；連不到讀法檔的指出來
                other = next(n for n, d in reg.items() if not d["roster"])
                path = os.path.join(tmp, "skills_system", other, "SKILLS.md")
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                line = next(ln for ln in open(os.path.join(tmp, "skills_system", home, "SKILLS.md"), encoding="utf-8").read().split("\n") if ln.startswith(composite.ROSTER_MARK))
                put(path, text.replace("\n## ", "\n" + line.replace("](", f"](../{home}/") + "\n\n## ", 1))
                try:
                    ollama.chat = fake = FakeChat(gate=[lambda m: pick(row), lambda m: pick(opt(gate.BUTTONS))])
                    d = agent.start_turn("那 amr_12 呢？")
                    assert d["case"] == gate.KNOWN and {b["id"] for b in d["buttons"]} == {opt(gate.TASK, domain=n)["id"] for n in (home, other)} \
                        and d["ask"] == gate.ASKS[gate.KNOWN], d
                    assert composite.ROSTER_MARK not in system_of(fake.first("gate")) and all(composite.ROSTER_MARK not in x["intro"] for x in agent.domain_registry()["domains"].values())
                    put(path, text.replace("\n## ", f"\n{composite.ROSTER_MARK}[沒有的](none.service.json)\n\n## ", 1))
                    assert any(p.startswith(f"{other}：「{composite.ROSTER_MARK}」要連到一份讀法檔") for p in agent.domain_registry()["problems"]), agent.domain_registry()["problems"]
                finally:
                    put(path, text)
            finally:
                agent.roster_reader = saved
                agent._roster_quiet.clear()
                agent.pop_notices()

        # ------------------------------------------------------------ 每個領域都有名單：名單是一個現成的唯讀技能（容器、檔案；〈每個領域的名單〉）
        def t_lister():
            from agent_core.retrieval import roster
            from agent_core.execution import skill_spec
            from agent_core.common.config import ROSTER_ASK_MAX, ROSTER_SHOW, ROSTER_WAIT_SEC
            reg, saved = agent.domain_registry()["domains"], agent.roster_run
            whole = next(n for n, d in reg.items() if d["lister"] and "args" not in d["lister"])        # 一次全部列出來的（容器）；照文件讀，不寫死
            single = next(n for n, d in reg.items() if d["lister"] and "args" in d["lister"])           # 一個名字查一次的（檔案）
            box, disk = reg[whole]["lister"], reg[single]["lister"]
            assert all(d["roster"] is None for d in (reg[whole], reg[single])) and "名單" not in reg[whole]["intro"] + reg[single]["intro"], "「名單：」那一行不給模型看"
            # 寫錯的指出來：沒有這個技能、規格沒寫 names、寫法不對（row 沒有 name、全部的沒寫 word）
            spec_dir = os.path.join(tmp, "lister", "tools")
            os.makedirs(os.path.join(tmp, "lister", "d"), exist_ok=True)
            os.makedirs(spec_dir, exist_ok=True)
            for names_line, ok in (('{"row": "^(?P<name>\\\\S+)", "what": "櫃子"}', True), (None, False), ('{"row": "^(\\\\S+)", "what": "櫃子"}', False), ('{"row": "^(?P<name>\\\\S+)", "what": "櫃子", "all": true}', False)):
                put(os.path.join(spec_dir, "shelf.md"), "---\ntype: Tool\ntitle: 櫃子\n" + (f"names: {names_line}\n" if names_line else "") + "---\n\n`EXECUTE: scripts/shelf_cmd.py`\n")
                put(os.path.join(tmp, "lister", "d", "SKILLS.md"), "# 櫃子\n\n說明。\n名單：[櫃子](../tools/shelf.md)\n\n## 工具\n- [shelf](../tools/shelf.md)\n")
                got = composite.load_domain(os.path.join(tmp, "lister"), spec_dir, "d")
                assert (bool(got["lister"]), bool([p for p in got["problems"] if "名單" in p])) == (ok, not ok), (names_line, got)
            assert "names" not in skill_spec.for_model("---\ntype: Tool\nnames: {}\n---\nx"), "給程式看的欄位不給模型"

            # 真的腳本印出來的字讀得到名字（只把 docker 換成假的執行檔；找檔案整個是真的）
            files, fake_bin = os.path.join(tmp, "lister", "files"), os.path.join(tmp, "lister", "bin")
            for path in ("arm_kit/arm_kit/__init__.py", "arm_kit/arm_kit.launch.py", "etc/gripper_9.yaml", "etc/gripper_9_old.yaml"):
                os.makedirs(os.path.dirname(os.path.join(files, path)), exist_ok=True)
                put(os.path.join(files, path), "x\n")
            os.makedirs(fake_bin, exist_ok=True)
            put(os.path.join(fake_bin, "docker"), "#!/bin/sh\nprintf 'sim_1\\tUp 3 hours\\ta:b\\tid1\\trunning\\nweb-2\\tExited (0) 2 days ago\\tc:d\\tid2\\texited\\n'\n")
            os.chmod(os.path.join(fake_bin, "docker"), 0o755)
            path0, os.environ["PATH"] = os.environ["PATH"], fake_bin + os.pathsep + os.environ["PATH"]
            try:
                run = roster.runner(os.path.join(PROJECT, "skills_system", "scripts"), files)
                assert roster.scan(box, run, []) == ({"items": [{"name": "sim_1", "what": box["what"]}, {"name": "web-2", "what": box["what"]}]}, []), roster.scan(box, run, [])
            finally:
                os.environ["PATH"] = path0
            got = roster.scan(disk, run, ["arm_kit", "gripper_9", "gripper_9.yaml", "/scan", "zz_1"])
            assert got == ({"items": [{"name": "arm_kit", "what": disk["dir"]}, {"name": "gripper_9", "what": f"{disk['what']}（gripper_9.yaml）"}, {"name": "gripper_9.yaml", "what": disk["what"]}]}, []), \
                ("名字一樣的才算（副檔名可以不寫、名字裡有它的不算）、資料夾優先；「/」開頭的不查；最多查幾個", got)
            assert len(roster.scan(disk, lambda script, args: "[PASS] x\n- " + args[0], [f"f_{k}" for k in range(9)])[0]["items"]) == ROSTER_ASK_MAX

            # 對名字：不分大小寫、只說了一段的寫是哪一個、好幾個都列；清單就是全部的、說到那種東西才說沒有
            items = [{"name": n, "what": "櫃子"} for n in ("sim_1", "nav2_test", "nav2_old", "db_cache")]
            shelf = {"what": "櫃子", "word": "櫃", "all": True}
            look = lambda said, spec=shelf: [(h["name"], h["what"]) for h in roster.match_items(said, lookup.names(said), spec, items)]
            assert look("SIM_1 跟 db_cache 呢") == [("SIM_1", "櫃子"), ("db_cache", "櫃子")] and look("sim_12 呢") == [] and look("test_9 呢") == []
            assert look("nav2 呢") == [("nav2", "櫃子：名字裡有它的有 2 個——nav2_test、nav2_old")] and look("nav2 呢", {**shelf, "all": False}) == []
            assert look("sim_1 看不到，然後在 sim_1 裡找") == [("sim_1", "櫃子")], "一句裡說了兩次：只寫一次，不會第二次又當成只說了一段（2026-12-23 維運題看到的）"
            lost = lambda said, spec=shelf: roster.gone(said, lookup.names(said), spec, items, roster.match_items(said, lookup.names(said), spec, items))
            assert lost("k9 的櫃子呢") == {"names": "k9", "what": "櫃子", "have": "sim_1、nav2_test、nav2_old、db_cache"} and not lost("k9 呢") and not lost("k9 跟 sim_1 的櫃子呢") \
                and not lost("k9 的櫃子呢", {**shelf, "all": False}) and not lost("櫃子有哪些"), (lost("k9 的櫃子呢"), lost("k9 跟 sim_1 的櫃子呢"))
            assert not lost("看一下櫃子，寫進 out/2026-10-10.md") and not lost("櫃子的 a_1.yaml 呢") and not lost("櫃子裡有 /scan_1 嗎") and lost("k9 的櫃子寫進 a_1.md")["names"] == "k9", "路徑、檔名、topic 不是在叫一個櫃子（2026-12-23）"
            assert roster.shown([str(k) for k in range(9)]).endswith("…（共 9 個）") and roster.shown([str(k) for k in range(9)]).count("、") == ROSTER_SHOW - 1

            # 走一回合：查到的跟調度系統的名字寫在同一則；清單上沒有的照實寫、附現在有哪些；交給哪個領域都一起交、給人看
            asked, base = [], {"sim_1", "web-2"}

            def world(script, args):
                asked.append((script, tuple(args)))
                if script == box["script"]:
                    return "[PASS] 容器（含已停止）：共 2 個\nNAME   STATUS      IMAGE  CONTAINER ID\n" + "\n".join(f"{n:5s}  Up 3 hours  a:b    id" for n in sorted(base))
                return f"[PASS] 找到\n## .（1 項）\n- {args[0]}/" if args == ["arm_kit"] else f"[PASS] 找不到名稱含「{args[0]}」的檔案或目錄（0 個，從 . 開始找）"

            def turn(said, row):
                agent.set_current_task("（清掉）")
                agent.reset_conversation()
                asked.clear()
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(row, goal=f"看 {said}")])
                d = agent.start_turn(said)
                last = fake.first("gate")["messages"][-1]
                return d, last["content"].split("\n\n[harness state]")[0] if last["role"] == "system" else "", fake
            con, fil = opt(gate.TASK, domain=whole), opt(gate.TASK, domain=single)
            before = agent.current_cwd
            try:
                agent.roster_run = world
                d, note, _ = turn("sim_1 的狀況？", con)
                what = agent._roster_what(whole, {"what": box["what"], "whole": True})               # 是什麼、歸哪個領域管都寫：只寫「主機上的容器」時小的模型不知道交給誰
                assert what.startswith(box["what"] + "（") and what.endswith("管的）") and note.split("\n")[1:] == [f"- sim_1 是{what}"] and asked == [(box["script"], ())] \
                    and agent._task_looked == d["looked"] == f"系統查過各領域現在的名單：sim_1 是{what}。", (note, asked, d)
                d, note, _ = turn("arm_kit 是做什麼的？", fil)
                assert note.split("\n")[1:] == [f"- arm_kit 是{agent._roster_what(single, {'what': disk['dir'], 'whole': True})}"] and asked == [(box["script"], ()), (disk["script"], ("arm_kit",))], (note, asked)
                d, note, _ = turn(f"k9 的{box['word']}有在跑嗎？", con)
                none = prompt_files.load("harness/gate.md", "look_none", names="k9", what=box["what"], have="sim_1、web-2")
                assert note.split("\n")[1:] == [f"- {none}"] and agent._task_looked == d["looked"] == none + "。" and job_of(d)["roster"]["gone"] == {whole: {"names": "k9", "what": box["what"], "have": "sim_1、web-2"}}, (note, d)
                # 名字是另一個領域的（說到兩個地方的東西）：那個東西是哪裡管的寫給主 session，「沒有叫這個名字的」只給領域 session 與人看——那是回答用的，
                # 挑領域時看到，小的模型會改去別的地方找（2026-12-23 e4b 3/3 → 0/3）
                home, _, _, reader = roster_world()
                keep, agent.roster_reader = agent.roster_reader, reader()
                try:
                    d, note, _ = turn(f"K7 的{box['word']}有在跑嗎？", con)
                    assert f"「{box['word']}」是" in note and "裡沒有叫 K7 的" not in note and "裡沒有叫 K7 的（現在有：" in agent._task_looked and agent._task_looked == d["looked"], (note, d["looked"])
                finally:
                    agent.roster_reader = keep
                # 名字在別的名單上：不去翻檔案；說到檔案那一邊管的東西才翻（翻到沒有的不寫）
                _, note, _ = turn("sim_1 跟 arm_kit 呢？", con)
                assert asked == [(box["script"], ()), (disk["script"], ("arm_kit",))] and len(note.split("\n")) == 3, (note, asked)
                word = composite.thing_words(reg[single])[0]
                _, note, _ = turn(f"sim_1 的{word}在哪？", fil)
                assert (disk["script"], ("sim_1",)) in asked and disk["what"] not in note, (note, asked)
                # 句子裡沒有名字、goal 補出來的（「它」）：容器的名字也寫給領域 session
                agent.set_current_task("（清掉）")
                agent.reset_conversation()
                agent.messages.append({"role": "user", "content": "sim_1 還好嗎"})
                ollama.chat = FakeChat(gate=[lambda m: pick(con, goal="看 sim_1 的 log")])
                agent.start_turn("那它的 log 呢？")
                assert agent._task_looked == f"系統查過各領域現在的名單：sim_1 是{what}。", agent._task_looked
                # 挑不出來要列按鈕問人之前：只有一個領域有這個名字，直接交給它；哪裡都沒有的，照實說容器現在有哪些
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], goal=[{"reason": "（測試）", "goal": "看 web-2"}])
                agent.set_current_task("（清掉）")
                agent.reset_conversation()
                d = agent.start_turn("web-2 呢")
                assert (d["action"], d["domain"], d["case"]) == (gate.TASK, whole, gate.KNOWN) and fake.roles() == ["gate", "goal"], (d, fake.roles())
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))])
                agent.set_current_task("（清掉）")
                agent.reset_conversation()
                d = agent.start_turn("k9 呢")
                assert d["action"] == gate.BUTTONS and f"{box['what']} sim_1、web-2" in d["ask"], d["ask"]
                # 讀不到（docker 沒開）：照原因記、不寫沒有；等滿了的先不再等；工作目錄不在了：不查檔案、目前的工作目錄不變
                agent.roster_run = lambda script, args: "[ERROR] docker 沒有回應（測試）"
                d, note, _ = turn(f"k9 的{box['word']}有在跑嗎？", con)
                assert note == "" and "docker 沒有回應" in job_of(d)["roster"]["problems"][whole] and not job_of(d)["roster"]["gone"], (note, job_of(d)["roster"])

                def slow(script, args):
                    asked.append((script, tuple(args)))
                    time.sleep(ROSTER_WAIT_SEC)
                    raise TimeoutError(f"{script} 等了 {ROSTER_WAIT_SEC:g} 秒沒有回來")
                agent.roster_run = slow
                turn("sim_1 的狀況？", con)
                d, _, _ = turn("sim_1 的狀況？", con)
                assert asked == [] and "沒有回來" in job_of(d)["roster"]["problems"][whole], (asked, job_of(d)["roster"])
                agent._roster_quiet.clear()
                agent.roster_run, agent.current_cwd = None, os.path.join(tmp, "不在了")
                t0 = time.time()
                d, _, _ = turn("arm_kit_zz 是做什麼的？", fil)
                assert agent.current_cwd.endswith("不在了") and single not in job_of(d)["roster"]["problems"] and time.time() - t0 < 5, (agent.current_cwd, job_of(d)["roster"])
            finally:
                agent.roster_run, agent.current_cwd = saved, before
                agent._roster_quiet.clear()
                agent.set_current_task("（清掉）")
                agent.reset_conversation()

        # ------------------------------------------------------------ 剛查過又問：回顧還是往下
        def t_back():
            # 挑了問先前的、那一則是查來的會變的、背景沒有在追它：再問一題這一句跟前面的對話是什麼關係（〈時效〉；使用者 2026-12-23：AI 只判這個，會不會過期由程式判）
            from skills_system.scripts import _results_common
            from agent_core.common.config import TOLD_KEEP, TOOL_USE_INDEX_NAME
            home, _, _, reader = roster_world()
            saved, reg = agent.roster_reader, agent.domain_registry()["domains"]
            row, dom = opt(gate.MAP), opt(gate.TASK, domain=home)
            live = next(t for t in reg[home]["tools"] if t in _results_common.live_skills())
            before, state = "K7 在第 1 站，還沒配到車。", "查 K7 現在配到車了沒"

            def answered(reply=before, skill=live, ago=180):
                """前一回合用過 skill（存檔是 ago 秒前的）、回了 reply → 存檔的時分。"""
                agent.reset_conversation()
                agent.set_current_task("K7 到哪了？")
                rid, at = agent._turn_first_id, time.time() - ago
                name = f"{rid}_{skill}_back.md"
                os.makedirs(agent.results_dir(), exist_ok=True)
                put(os.path.join(agent.results_dir(), name), "\n".join(["---", f"id: {rid}", f"ts: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(at))}", f"skill: {skill}",
                                                                        "status: PASS", "---", "x"]) + "\n")
                agent.trajectory.append({"kind": "exec", "id": rid, "result_file": name, "cwd": tmp, "skill": skill})
                agent.case_reply(reply)
                agent.messages += [{"role": "user", "content": "K7 到哪了？"}, {"role": "assistant", "content": json.dumps(say(reply), ensure_ascii=False)}]
                return time.strftime("%H:%M", time.localtime(at))

            def turn(text, which=None, lines=(), rows=(row,), answer="K7 還沒配到車。"):
                agent.set_current_task("（清掉）")
                back = [] if which is None else ["RAW:不是 JSON", "RAW:還是不是"] if which == "" else [{"reason": "（測試）", "which": which, "goal": state if which == gate.ONWARD else ""}]
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(*rows)], back=back, recall=[cite("K7", answer)])
                with staged(list(lines)):
                    d = agent.start_turn(text)
                return d, fake
            try:
                agent.roster_reader = reader()
                # 往下：交給名字所在的領域查最新的（要做什麼用這一題寫的、名字核對過），不照先前的答；問的那一則是系統的話，只有兩個選項、附名單上查到的
                clock = answered()
                d, fake = turn("K7 配到車了沒？", gate.ONWARD)
                assert fake.roles() == ["gate", "back"] and (d["action"], d["domain"], d["case"], d["goal"]) == (gate.TASK, home, gate.AGAIN, state), (fake.roles(), d)
                sent = fake.first("back")
                note = sent["messages"][-1]
                assert note["role"] == "system" and f"- {gate.BACK}：" in note["content"] and f"- {gate.ONWARD}：" in note["content"] and "K7 是" in note["content"], note
                assert sent["format"]["properties"]["which"]["enum"] == [gate.BACK, gate.ONWARD] and "查的" not in note["content"], "時間的事不問 AI"
                kept = job_of(d)["back"]
                assert (kept["which"], kept["domain"], kept["told"]["domain"]) == (gate.ONWARD, home, home) and [c["role"] for c in calls_of(d["job"])] == ["mood", "first", "back"], kept
                # 回顧：照先前的那一則答，後面寫是幾點查的；載入的那幾行寫著那是幾點查的、會變；這一則跟它照的那一則一樣舊（再接著問還是看得出來）
                clock = answered()
                d, fake = turn("剛剛說 K7 怎樣？", gate.BACK)
                assert fake.roles() == ["gate", "back", "recall"] and d["case"] == gate.FOUND, (fake.roles(), d)
                assert f"AI（{clock} 查的，會變）：{before}" in fake.first("recall")["messages"][-1]["content"], fake.first("recall")["messages"][-1]["content"][:600]
                shown = json.loads(agent._program_reply)["reply"]
                assert shown == f"K7 還沒配到車。（{clock} 查的）", shown
                old = agent._told[before]["at"]
                agent.case_reply(shown)
                assert agent._told[shown]["at"] == old, agent._told
                # 依領域的報告回答的：內容常只寫在 answers，那一行照樣看得到（reply 寫過的不重複、沒查到的照實說、不帶出處）
                full = {"thought": "", "reply": "查到了。", "action": None, "answers": [{"item": 1, "status": "answered", "text": "K7 還沒配到車（已等 6 秒）", "refs": ["#3"]},
                                                                                     {"item": 2, "status": "not_found", "text": "沒有寫誰送的", "refs": []}, {"item": 3, "status": "answered", "text": "查到了", "refs": []}]}
                clock = answered("查到了。")
                agent.messages[-1]["content"] = json.dumps(full, ensure_ascii=False)
                assert agent.map_sources()["這段對話"][-1]["text"] == f"AI（{clock} 查的，會變）：查到了。 K7 還沒配到車（已等 6 秒） 查不到。沒有寫誰送的", agent.map_sources()["這段對話"][-1]
                # 沒有說名字的接著問：看最後一則，交給查它的那個領域
                answered()
                agent.roster_reader = saved
                d, fake = turn("到了沒？", gate.ONWARD)
                assert fake.roles() == ["gate", "back"] and (d["action"], d["domain"]) == (gate.TASK, home), (fake.roles(), d)
                agent.roster_reader = reader()
                # 往下、說的是另一個領域管的東西（「那 K7 的<東西>呢？」）：交給管那個東西的領域，不是名字所在的；兩邊各是什麼都寫給 AI，下面多一個「看 K7 現在怎樣」
                other = next(n for n in reg if n != home and composite.thing_words(reg[n]))
                word = next(w for w in composite.thing_words(reg[other]) if w not in composite.thing_words(reg[home]))
                answered()
                d, fake = turn(f"那 K7 的{word}呢？", gate.ONWARD)
                assert fake.roles() == ["gate", "back"] and (d["action"], d["domain"], d["case"]) == (gate.TASK, other, gate.SIDES) and d["buttons"][0]["text"] == "看 K7 現在怎樣", (fake.roles(), d)
                assert "K7 是" in fake.first("back")["messages"][-1]["content"] and f"「{word}」是" in fake.first("back")["messages"][-1]["content"], fake.first("back")["messages"][-1]
                # 打開存過的結果（查即時狀態的那一筆）再回答的：回的那一則是那一筆存檔的時間，不是現在
                clock = answered()
                rid = agent.trajectory[-1]["id"]
                listed = os.path.join(agent.results_dir(), TOOL_USE_INDEX_NAME)
                kept_index = open(listed, encoding="utf-8").read() if os.path.exists(listed) else ""
                agent._append_tool_use_index(rid, agent.trajectory[-1]["result_file"], "（測試）K7 走到哪")
                agent.set_current_task("（清掉）")
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(row)], back=[{"reason": "（測試）", "which": gate.BACK, "goal": ""}], recall=[cite(f"#{rid}（", "")])
                with staged([]):
                    d = agent.start_turn("K7 剛剛那個結果再說一次")
                assert d["case"] == gate.OPEN and time.strftime("%H:%M", time.localtime(agent._told_from["at"])) == clock and agent._told_from["domain"] == home, (d, agent._told_from)
                put(listed, kept_index)                         # 這一行有 K7：拿掉，後面的測試看得到
                # 問不出來（兩次都不是 JSON）：照原來挑的，照先前的答
                answered()
                d, fake = turn("K7 配到車了沒？", "")
                assert fake.roles() == ["gate", "back", "back", "recall"] and d["case"] == gate.FOUND and job_of(d)["back"]["error"], (fake.roles(), d)
                # 不用問的：不會變的（讀檔案查的）、背景正在追它、同時挑了領域的——格式與答案跟以前一樣，不寫時間
                stable = next(t for d_ in reg.values() for t in d_["tools"] if t not in _results_common.live_skills())
                answered(skill=stable)
                d, fake = turn("K7 配到車了沒？")
                assert fake.roles() == ["gate", "recall"] and json.loads(agent._program_reply)["reply"] == "K7 還沒配到車。" and "back" not in job_of(d), (fake.roles(), d)
                answered()
                d, fake = turn("K7 配到車了沒？", lines=["- 在追：「K7 測試：兩站」（2 站，做完 0 站）：還沒配到車（已等 5 秒）"])
                assert fake.roles() == ["gate", "recall"] and "back" not in job_of(d), (fake.roles(), d)
                answered()
                agent._told[before]["tracked"] = True           # 那一則是照在追的那幾行答的：沒有說名字的，還在追就不問（那幾行是現在的），沒在追了才問
                d, fake = turn("到了沒？", lines=["- 在追：「K7 測試：兩站」（2 站，做完 0 站）：還沒配到車（已等 5 秒）"])
                assert fake.roles() == ["gate", "recall"] and "back" not in job_of(d), (fake.roles(), d)
                answered()
                agent._told[before]["tracked"] = True
                d, fake = turn("到了沒？", gate.ONWARD)
                assert fake.roles() == ["gate", "back"] and d["domain"] == home, (fake.roles(), d)
                answered()
                d, fake = turn("K7 配到車了沒？", rows=(row, dom))
                assert fake.roles() == ["gate", "recall"] and "back" not in job_of(d), (fake.roles(), d)
                # 一段對話最多記 TOLD_KEEP 則；清掉對話就清掉
                for k in range(TOLD_KEEP + 3):
                    agent._told_from = {"at": k, "domain": home}
                    agent.told_add(f"第 {k} 則")
                assert len(agent._told) == TOLD_KEEP and "第 0 則" not in agent._told
                agent.reset_conversation()
                assert agent._told == {}
            finally:
                agent.roster_reader = saved
                agent.set_current_task("（清掉）")
                agent.reset_conversation()

        # ------------------------------------------------------------ 說到兩個地方的東西：AI 看到這一句之前程式就看出來，兩邊各是什麼都寫（〈再確認〉）
        def t_sides():
            home, parts, _, reader = roster_world()
            reg, saved = agent.domain_registry()["domains"], agent.roster_reader
            words = {n: composite.thing_words(d) for n, d in reg.items()}
            assert composite.thing_words({"things": "倉庫裡的貨架、貨單、RFID 的 tag"}) == ["貨架", "貨單", "tag"] and composite.thing_words({}) == []
            other = next(n for n in reg if n != home and words[n])
            word = next(w for w in words[other] if w not in words[home])
            dom, alt = opt(gate.TASK, domain=home), opt(gate.TASK, domain=other)
            said, find, state = f"K7 的{word}在哪？", f"找 K7 的{word}", "查 K7 現在怎樣"
            mark = f"- 「{word}」是{alt['title']}{' ' if alt['title'][-1].isascii() else ''}管的"

            def turn(text, *gates):
                """一回合 → (決定, 寫在人說的那一句後面的那一則（沒有是空的）, 假的 AI)。"""
                agent.set_current_task("（清掉）")
                ollama.chat = fake = FakeChat(gate=gates)
                d = agent.start_turn(text)
                last = fake.first("gate")["messages"][-1]
                assert fake.roles() == ["gate"], ("不多叫 AI", fake.roles())
                return d, last["content"] if last["role"] == "system" else "", fake
            agent.reset_conversation()                                  # 前面幾項的對話說過 K7：清掉
            try:
                agent.roster_reader = reader()
                plain = turn("K7 到哪了？", lambda m: pick(dom, goal=state))[2].first("gate")["format"]
                # 兩邊各是什麼，都寫在人說的那一句後面（系統的話，原話不改）；回覆格式不變、不多叫 AI
                agent.reset_conversation()
                d, note, fake = turn(said, lambda m: pick(alt, goal=find))
                sent = fake.first("gate")
                assert sent["messages"][-2] == {"role": "user", "content": said} and note.startswith("系統先查過") and "- K7 是" in note and mark in note.split("\n"), note
                # 格式只給有關的領域：只說到一邊的給一個，兩邊都說到的給兩個（別的領域不給挑）
                near = lambda f: [o["domain"] for o in opts() if o["domain"] and o["id"] in f["properties"]["pick"]["items"]["enum"]]
                assert near(plain) == [dom["domain"]] and sorted(near(sent["format"])) == sorted([dom["domain"], other]), (near(plain), near(sent["format"]))
                # 挑了另一個領域：照挑的交給它，兩邊各是什麼一起交過去（領域 session 才不用自己找 K7 是什麼）；答案下面多一個「看 K7 現在怎樣」（附理由），按了交給名字所在的領域
                assert (d["action"], d["domain"], d["case"], d["goal"]) == (gate.TASK, other, gate.SIDES, find) and agent._task_looked == d["looked"] \
                    and "K7 是" in d["looked"] and d["looked"].endswith(mark[2:] + "。"), (d, agent._task_looked)
                assert [b["id"] for b in d["buttons"]] == [dom["id"]] and d["buttons"][0]["text"] == "看 K7 現在怎樣" and "K7" in d["buttons"][0]["reason"] \
                    and word in d["ask"] and "K7" in d["ask"] and mark[2:] in d["looked"], d
                assert (job_of(d)["sides"]["home"], job_of(d)["sides"]["other"], job_of(d)["sides"]["words"]) == (home, other, [word]), job_of(d)
                assert agent._task_sides == job_of(d)["sides"], "領域 session 核對出處用（_other_source）"
                ollama.chat = FakeChat(goal=[{"reason": "（測試）", "goal": state}])
                pressed = agent.gate_choose(d["job"], dom["id"])
                assert (pressed["action"], pressed["domain"], pressed["goal"]) == (gate.TASK, home, state), pressed
                # 挑名字所在的領域、兩個領域都挑、也挑了自己做的：照挑的，不多給按鈕
                for rows, want in (((dom,), (gate.TASK, home, None)), ((alt, dom), (gate.TASK, other, None)), ((dom, opt(gate.OWN)), (gate.TASK, home, gate.BOTH))):
                    agent.reset_conversation()
                    d, note, _ = turn(said, lambda m, rows=rows: pick(*rows, goal=state if rows[0]["domain"] else None, reply="好。"))
                    assert (d["action"], d["domain"], d["case"]) == want and d["buttons"] == [] and mark in note.split("\n"), (rows, d)
                    assert d.get("domains") == ([other, home] if rows == (alt, dom) else None), d
                    agent._first_reply_raw = None
                # 名字先前提過（平常不再寫它）：說到兩個地方的一樣兩邊都寫
                agent.reset_conversation()
                agent.messages.append({"role": "user", "content": "K7 到哪了"})
                _, note, _ = turn(said, lambda m: pick(alt, goal=find))
                assert "- K7 是" in note and mark in note.split("\n"), note
                # 交回重挑才挑到另一個領域的：一樣有那個按鈕
                agent.set_current_task("（清掉）")
                agent.reset_conversation()
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.MAP)), lambda m: pick(alt, goal=find)])
                d = agent.start_turn(said)
                assert (d["domain"], d["case"], fake.roles()) == (other, gate.SIDES, ["gate", "gate"]) and len(d["buttons"]) == 1, (d, fake.roles())
                # 只有一邊的什麼都不多寫：沒說到別的領域的東西、說的是這個領域自己管的、名字不在名單上
                own = words[home][0]
                for text, named in (("K7 到哪了？", True), (f"K7 那個{own}到哪了？", True), (f"那個{word}在哪？", False)):
                    agent.reset_conversation()
                    d, note, _ = turn(text, lambda m: pick(dom, goal="（測試）看一下"))
                    assert "管的" not in note and ("- K7 是" in note) is named and "sides" not in job_of(d) and d["case"] is None and not d["buttons"], (text, note, d)
                    assert agent._task_sides is None, (text, agent._task_sides)
                agent.set_current_task("（清掉）")
                agent.reset_conversation()
                # 給人看：右欄寫兩邊各是什麼；答案下面那一框的標題
                ollama.chat = FakeChat(gate=[lambda m: pick(alt, goal=find)])
                events = []
                flows.gate_turn(said, None, events)
                assert any(e["text"].startswith("🔎 ") and mark[2:] in e["text"] for e in events if e["channel"] == "progress"), events
                assert [e["title"] for e in events if e["channel"] == "gate"] == ["🧭 還是要看這個？"], events
            finally:
                agent.roster_reader = saved
                agent.pop_notices()

        # ------------------------------------------------------------ 照領域手冊「人問的事」做的整條路（〈領域手冊〉第二部分）
        def t_handbook_turn():
            home, _, _, reader = roster_world()
            dom, asks = opt(gate.TASK, domain=home), agent.domain_registry()["domains"][home]["asks"]
            look = next(a for a in asks if a["kinds"] == ["thing"] and not agent.background_spec(a["do"][0][0]))        # 問一個工作走到哪的那一節（照手冊的內容找，不寫死名稱）
            watch = next(a for a in asks if a["kinds"] == ["thing"] and agent.background_spec(a["do"][0][0]) and a["words"])
            skill = look["do"][0][0]
            saved, real_exec, ran = agent.roster_reader, agent._exec_script, []
            agent.roster_reader = reader()
            agent._exec_script = lambda name, path, args, extra_env=None: ran.append(" ".join(args)) or "[PASS] 「K7 測試：兩站」走到哪（09:00:05 的）\n「K7 測試：兩站」：第 2 站還沒到站（已等 7 秒）"
            wrote = lambda one: lambda messages: {"thought": "（測試）", "picks": [{"item": 1, "what": "K7", "matter": one["id"]}]}
            says = lambda text: {"answers": [{"part": 1, "text": text}]}
            told_none = {"thought": "依報告回答", "reply": "查不到。", "action": None, "answers": [{"item": 1, "status": "not_found", "text": "沒有查到", "refs": []}]}
            chosen = [{"thought": "（測試）", "state": "domains", "domains": [home], "skill": "", "answers": [], "reply": "選領域"}]        # 原來的迴圈：先選領域，再回報查不到
            try:
                # 整條路叫 AI 三次：主 session 挑領域、領域 session 挑一節、回答一兩句；程式照手冊填名字、執行、核對，直接回給人（主 session 不再重講）
                agent.reset_conversation()
                ollama.chat, events = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 走到哪")], hpick=[wrote(look)], hanswer=[says("K7 在第 2 站，還沒到，等了 7 秒。")]), []
                flows.gate_turn("K7 走到哪了？", None, events)
                full = "K7 在第 2 站，還沒到，等了 7 秒。\n> 「K7 測試：兩站」走到哪（09:00:05 的）\n> 「K7 測試：兩站」：第 2 站還沒到站（已等 7 秒）"
                assert ollama.chat.roles() == ["gate", "hpick", "hanswer"] and len(ran) == 1 and ran[0].endswith(" K7") and replies(events)[-1] == full, (ollama.chat.roles(), ran, replies(events))
                last = json.loads(agent.messages[-1]["content"])
                assert last["reply"] == full and last["action"] is None and look["name"] in last["thought"] and agent.messages[-1]["role"] == "assistant"
                assert agent._told[full]["domain"] == home, "查來的、會變的：記下是幾點查的（〈時效〉）"
                sent = ollama.chat.first("hpick")["messages"]
                assert "- K7 是" in sent[1]["content"] and "K7 走到哪了？" in sent[1]["content"] and len(sent) == 2, sent
                agent.case_end()
                line = agent._case_lines(last_job()["id"])[-1]
                assert line["book"] == [look["name"]] and line["flags"] == [] and line["reply"] == full, line
                first_case = line["id"]
                # 答案下面多一顆「不是問這個」（附理由）：按了照技能清單重新找，不再挑領域、不再翻手冊，剛剛查到的寫在【上一次的經過】；再按一次照實說過了
                box = [e for e in events if e["channel"] == "gate"]
                assert len(box) == 1 and [b["text"] for b in box[0]["buttons"]] == ["不是問這個"] and box[0]["buttons"][0]["reason"] and look["name"] in box[0]["text"] and events[-1] is box[0], events[-2:]
                ollama.chat, more = FakeChat(session=list(chosen), main=[told_none]), []
                flows.gate_choose_turn(box[0]["job"], box[0]["buttons"][0]["id"], more)
                roles = ollama.chat.roles()
                assert roles[0] == "session" and roles[-1] == "main" and not {"gate", "goal", "hpick", "hanswer"} & set(roles), roles
                told = ollama.chat.first("session")["messages"][1]["content"]
                assert "【上一次的經過】" in told and f"照手冊〈{look['name']}〉做了，使用者說不是問這個" in told and "還沒到站（已等 7 秒）" in told and "K7 走到哪了？" in told, told
                assert replies(more)[-1].startswith("查不到。") and not [e for e in more if e["channel"] == "gate"], more
                agent.case_end()
                assert [x["book"] for x in agent._case_lines(first_case) if x["kind"] == "turn"] == [[look["name"]], []], "同一句：照手冊的一行、按了重新找的一行"
                late = []
                flows.gate_choose_turn(box[0]["job"], box[0]["buttons"][0]["id"], late)
                assert [e["channel"] for e in late] == ["system"], late
                # 請它做的事（在背景跑的）：叫 AI 兩次（挑領域、挑一節），技能說的直接給人看——還要按什麼那一行寫了，回覆下面不再補一句
                kept, said_once = (agent.background_skills, agent.unpressed), []
                agent.background_skills = {watch["do"][0][0]: lambda raw: (f"[PASS] 開始看「{raw}」：要使用者按「對」。", [{"channel": "track", "x": raw}])}
                agent.unpressed = lambda: "" if said_once else said_once.append(1) or "還沒按。"          # 真的也只說一次（agent_core/background/track.py）
                ollama.chat, events = FakeChat(gate=[lambda m: pick(dom, goal="盯著 K7")], hpick=[wrote(watch)]), []
                flows.gate_turn(f"K7 幫我{watch['words'][0]}", None, events)
                assert ollama.chat.roles() == ["gate", "hpick"] and replies(events)[-1] == "開始看「K7」：要你按「對」。" and said_once == [1] \
                    and {"channel": "track", "x": "K7"} in events and not [e for e in events if e.get("note")], (ollama.chat.roles(), events)
                agent.background_skills, agent.unpressed = kept
                # 說的是要它做事，AI 挑成只有自己做（問先前的、直接回格式不給挑，下面那一段）：程式照手冊認得的字交給那個領域，不再問一次；只是問的照舊。
                # 話裡有「記得」也一樣（記住只靠按鈕，第一百一十四次；以前 AI 挑了〈記住一件事〉也是交給領域）
                with staged([f"- 在追：「K7 測試：兩站」：第 2 站還沒到站", "  - 在等的提醒：第 2 站做完（原話：第二站做完叫我）"]):
                    ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.OWN))])
                    d = agent.start_turn(f"記得 K7 幫我{watch['words'][0]}")
                    assert (d["action"], d["domain"], ollama.chat.roles()) == (gate.TASK, home, ["gate"]) and not agent.memory_items(), d
                    agent.set_current_task("（清掉）")
                    # 程式已經知道不是的不給挑（句型照假模型的判法 evals/fake_mood.kind_of；照句型擋的另外在 t_mood 測）：說的是要它做一件事 → 直接回、問先前的、不清楚；說到名字又是在問 → 直接回（沒查過不直接答，待辦 #127）；在問的不算要它做事
                    word, stop = watch["words"][0], next(a for a in asks if a["cannot"] and a["words"])["words"][0]     # 寫「做不到」的那一節認得的字也算要它做事（待辦 #167）
                    for said, out in ((f"K7 幫我{word}", {gate.DIRECT, gate.MAP, gate.BUTTONS}), (f"K7 好了沒，沒好幫我{word}", {gate.DIRECT, gate.MAP, gate.BUTTONS}),
                                      (f"把 K7 {stop}", {gate.DIRECT, gate.MAP, gate.BUTTONS}), (f"K7 {stop}了嗎？", {gate.DIRECT}),
                                      (f"K7 你現在有在{word}嗎？", {gate.DIRECT}), ("K7 還剩幾站", {gate.DIRECT}), ("K9 到哪了？", {gate.DIRECT}), ("99 號點能用嗎", {gate.DIRECT}),
                                      ("謝謝，K7 的事先這樣", set()), ("你會做什麼？", set()), (f"檔案好了幫我{word}", set()), ("K7 是急件，記一下", set())):
                        ollama.chat = fake = FakeChat(gate=[lambda m: pick(dom, goal="（測試）")])
                        d = agent.start_turn(said)
                        # 名字對到名單的，只給那個領域挑（查不到的照舊全給：只說到「檔案」這種字不夠準，不拿來排除別的）；話裡有「記」的清單也一樣（第一百一十四次以前多一行〈記住一件事〉）
                        near = [home] if "K7" in said else []
                        assert set(job_of(d)["barred"]) == out and "kept" not in job_of(d) and job_of(d)["near"] == near \
                            and fake.calls[0]["format"]["properties"]["pick"]["items"]["enum"] == every([o for o in opts() if o["action"] not in out and (not near or o["domain"] in (None, home))]), (said, job_of(d)["barred"], job_of(d)["near"])
                        agent.set_current_task("（清掉）")
                    # 在問的（句型站）：「手冊有這一件事」那一行不寫要它做事的那幾節（handbook.spoken 的 doing；第八十二次 e4b「S1 取消了嗎？」照提示回做不到）
                    stop_name = next(a for a in asks if a["cannot"] and a["words"])["name"]
                    for said, hint in ((f"把 K7 {stop}", True), (f"K7 {stop}了嗎？", False)):
                        ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="（測試）")])
                        d = agent.start_turn(said)
                        assert (home in job_of(d)["spoken"]) == hint == (f"〈{stop_name}〉" in job_of(d)["look"]), (said, job_of(d)["spoken"], job_of(d)["look"])
                        agent.set_current_task("（清掉）")
                # 程式查到這一句說到那個領域手冊的事，AI 又多挑一般對話：照那個領域做、不列按鈕；沒說到手冊的字的照舊列按鈕（第八十二次網頁那一輪問電量 5 次 2 次列按鈕）
                asked = next(a for a in asks if a["words"] and a["of"] and not a["cannot"] and not (a["do"] and all(agent.background_spec(sk) for sk, _ in a["do"])))
                for said, want in ((f"哪個{asked['of'][0]}{asked['words'][0]}？", gate.TASK), ("幫我看一下調度系統", gate.BUTTONS)):
                    ollama.chat = FakeChat(gate=[lambda m: pick(dom, opt(gate.DIRECT), goal="（測試）")])
                    d = agent.start_turn(said)
                    assert d["action"] == want and (home in job_of(d)["spoken"]) == (want == gate.TASK), (said, d, job_of(d)["spoken"])
                    agent.set_current_task("（清掉）")
                # 不給挑一般對話時，挑了「自己做」又沒有要用哪個技能，等於沒查就回：名單上有的交給那個領域（要它做事的也是），都沒有的照實說沒有；真的要用技能的照做
                own = opt(gate.OWN)
                for said, command, want in (("K7 輪到了沒？", None, (gate.TASK, home)), (f"我先去吃飯，K7 幫我{word}", None, (gate.TASK, home)), ("K9 在哪？", None, (gate.BUTTONS, None)),
                                            ("K7 的紀錄在哪個資料夾？", ("scripts/ls_cmd.py", "."), (gate.OWN, None)), ("這裡有哪些檔案？", None, (gate.OWN, None))):
                    ollama.chat = FakeChat(gate=[lambda m, command=command: pick(own, reply="" if command else "我不知道。", command=command)], goal=[{"reason": "（測試）", "goal": "看 K7 現在怎樣"}])
                    d = agent.start_turn(said)
                    assert (d["action"], d["domain"]) == want and ("都沒有「K9」" in d["ask"] or want[0] != gate.BUTTONS), (said, d)
                    agent.set_current_task("（清掉）")
                # 要它做事卻只挑了自己做（關著的本來回沒有啟用、開著的本來照自己做）：一樣交給那個領域；領域的事與自己做都挑的照兩件都做
                # （待辦 #167：e4b 把「我先去吃飯，S2 好了跟我說」挑成關著的自己做，程式回沒有啟用）
                try:
                    for on in (home, "all"):
                        agent.domains_on = on
                        for rows, command, want in (((own,), None, (gate.TASK, home, None)), ((own,), ("scripts/ls_cmd.py", "."), (gate.TASK, home, None)),
                                                    ((dom, own), None, (gate.TASK, home, gate.BOTH if on == "all" else None))):
                            ollama.chat = FakeChat(gate=[lambda m, rows=rows, command=command: pick(*rows, reply="好。", goal="盯著 K7" if rows[0] is dom else None, command=command)],
                                                   goal=[{"reason": "（測試）", "goal": "盯著 K7"}])
                            d = agent.start_turn(f"我先去吃飯，K7 幫我{word}")
                            assert (d["action"], d.get("domain"), d.get("case")) == want, (on, [o["action"] for o in rows], command, d)
                            agent.set_current_task("（清掉）")
                finally:
                    agent.domains_on = "all"
                # 先挑了問先前的、程式翻過沒有、退回重挑的那一次也一樣：不給直接回；挑了自己做又沒有要用技能的不收（2026-12-24 錨點「S9 到哪了？」e4b 重挑時直接回「還沒有 S9 的紀錄」）
                back, talk_back = opt(gate.MAP), opt(gate.DIRECT)
                for second, want in ((pick(own, reply="沒有這個紀錄。"), (gate.BUTTONS, None)), (pick(dom, goal="查 K9 到哪了"), (gate.TASK, home))):
                    ollama.chat = fake = FakeChat(gate=[lambda m: pick(back), lambda m, second=second: second])
                    d = agent.start_turn("K9 到哪了？")
                    enum = fake.calls[1]["format"]["properties"]["pick"]["items"]["enum"]
                    assert fake.roles() == ["gate", "gate"] and talk_back["id"] not in enum and back["id"] not in enum and dom["id"] in enum and (d["action"], d["domain"]) == want, (fake.roles(), enum, d)
                    agent.set_current_task("（清掉）")
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(back), lambda m: pick(talk_back, reply="好。")])
                d = agent.start_turn("K8 的事先這樣")
                assert fake.roles() == ["gate", "gate"] and d["action"] == gate.DIRECT and talk_back["id"] in fake.calls[1]["format"]["properties"]["pick"]["items"]["enum"], ("不是在問的照舊", fake.roles(), d)
                agent.set_current_task("（清掉）")
                # 網頁預設的手動模式：回答程式寫好了，直接給人看，不用先按要不要加入這次的結果
                flows.state["auto_mode"] = False
                try:
                    ollama.chat, events = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 走到哪")], hpick=[wrote(look)], hanswer=[says("K7 在第 2 站。")]), []
                    assert flows.gate_turn("K7 走到哪了？", None, events) is False and replies(events)[-1].startswith("K7 在第 2 站。\n> ") and not agent.reply_ready(), events
                finally:
                    flows.state["auto_mode"] = True
                # 手冊沒有的：照原來的迴圈做（主 session 照報告回答），記「手冊沒有」
                ollama.chat, events = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 的重量")], session=list(chosen), main=[told_none]), []
                flows.gate_turn("K7 有多重？", None, events)
                assert ollama.chat.roles()[:3] == ["gate", "hpick", "session"] and "main" in ollama.chat.roles(), ollama.chat.roles()
                agent.case_end()
                assert agent._case_lines(last_job()["id"])[-1]["book"] == ["手冊沒有"]
                # 主 session 自己還有一半要做（寫檔）：手冊照做，回答交回主 session 接著做
                ollama.chat, events = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 走到哪")], hpick=[lambda m: {"thought": "", "picks": [{"item": 1, "what": "K7", "matter": look["id"]}]}] * 2, hanswer=[says("K7 在第 2 站。")], main=[say("好。")]), []
                flows.gate_turn("K7 走到哪了，把結果寫進 k7.txt", None, events)
                assert ollama.chat.roles()[:4] == ["gate", "hpick", "hanswer", "main"], ollama.chat.roles()
                # 說到兩個地方的東西：挑了名字所在的領域照手冊做（交過去的多一行「那個東西是哪裡管的」），挑了另一個領域、兩個都挑了的不照手冊
                other = next(n for n, d in agent.domain_registry()["domains"].items() if n != home and composite.thing_words(d))
                word = composite.thing_words(agent.domain_registry()["domains"][other])[0]
                for said, rows, mine in ((f"{word}弄好了，K7 走到哪了？", (dom,), True), (f"K7 的{word}在哪？", (opt(gate.TASK, domain=other),), False), (f"K7 走到哪了？還有{word}", (dom, opt(gate.TASK, domain=other)), False)):
                    agent.reset_conversation()
                    ollama.chat = FakeChat(gate=[lambda m, rows=rows: pick(*rows, goal=said)])
                    d = agent.start_turn(said)
                    assert sorted(job_of(d)["near"]) == sorted([home] if mine else [home, other]), (said, job_of(d)["near"])      # 「…弄好了，」只是說明現況：那裡說到的不算有關
                    assert bool(agent._task_home) == mine and (not mine or agent._task_home["other"]["words"] == [word] and f"「{word}」是" in agent._task_home["other"]["text"]), (said, agent._task_home)
                    agent.set_current_task("（清掉）")
                # 名字分在兩個領域的名單上（「K7 走到哪，還有 sim_1 裡有什麼」）：手冊只答得了一邊，照原來的方式做
                whole = next(d["lister"] for d in agent.domain_registry()["domains"].values() if d["lister"] and "args" not in d["lister"])
                run, agent.roster_run = agent.roster_run, lambda script, args: "[PASS] 1 個\nNAME  STATUS\nsim_1  Up 3 hours" if script == whole["script"] else "[PASS] 沒有"
                try:
                    ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="查 K7 走到哪與 sim_1")])
                    agent.start_turn("K7 走到哪了，還有 sim_1 裡有什麼？")
                    assert agent._task_home is None and "sim_1 是" in agent._task_looked and "K7 是" in agent._task_looked, agent._task_looked
                    agent.set_current_task("（清掉）")
                finally:
                    agent.roster_run = run
                ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="查 K9 走到哪")])
                agent.start_turn("K9 走到哪了？")
                assert agent._task_home == {"domain": home, "found": [], "lost": ["K9"], "whole": True, "read": ["car", "point", "thing"], "doing": False, "mood": "在問",
                                        "other": None}, ("名單上沒有的照人說的查；在問的不是要它做事", agent._task_home)
                agent.set_current_task("（清掉）")
                # 用編號說的點也一樣（以前「99 號點可以用了嗎？」照手冊查不到之後到處翻 18 秒，還說「系統裡只有兩個站」）；地圖上有的不算
                for said, gone in (("99 號點現在可以用嗎？", ["99 號點"]), ("9 號點現在可以用嗎？", [])):
                    ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="查那個點能不能用")])
                    agent.start_turn(said)
                    assert agent._task_home["lost"] == gone, (said, agent._task_home)
                    agent.set_current_task("（清掉）")
                # 名單有一部分讀不到（事件資料庫沒開）：上面沒有的不能當成沒有——照手冊查不到時要接著用別的方法找（domain_session._book）；讀到了的是車與點，工作的不知道
                # （整句交給 remind 的那一節照它填格子，handbook._named；第一百零二次）
                agent.roster_reader = reader(db=False)
                ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="查 K9 走到哪")])
                agent.start_turn("K9 走到哪了？")
                assert agent._task_home["lost"] == ["K9"] and agent._task_home["whole"] is False and agent._task_home["read"] == ["car", "point"], agent._task_home
                agent.set_current_task("（清掉）")
                agent.roster_reader = reader()
                # 認得的字：說法又說到那一節的對象，主 session 挑之前就看得到是手冊的哪一件事；沒說到的、名單上沒有的什麼都不寫
                phrase = watch["words"][0]
                for said, told in ((f"K7 幫我{phrase}", True), (f"K9 幫我{phrase}", False), (f"檔案幫我{phrase}", False)):
                    ollama.chat = FakeChat(gate=[lambda m: pick(dom)])
                    d = agent.start_turn(said)
                    note = job_of(d)["look"]
                    assert (watch["name"] in note and f"「{phrase}」" in note) == told and (job_of(d)["spoken"] == {home: [[phrase, watch["name"]]]}) == told, (said, note)
                    agent.set_current_task("（清掉）")
            finally:
                agent.roster_reader, agent._exec_script = saved, real_exec
                agent.background_skills, agent.unpressed = {}, type(agent).unpressed
                agent.reset_conversation()

        # ------------------------------------------------------------ 兩件都要做：先交辦、回報之後自己做；要寫的檔案由程式看（〈先查再問〉、待辦 #113）
        def t_mood():
            from agent_core.main_session import mood
            home, _, _, reader = roster_world()
            dom, asks = opt(gate.TASK, domain=home), agent.domain_registry()["domains"][home]["asks"]
            word = next(a for a in asks if a["kinds"] == ["thing"] and agent.background_spec(a["do"][0][0]) and a["words"])["words"][0]   # 請它盯著的那一節（照手冊找）
            stop = next(a for a in asks if a["cannot"] and a["words"])["words"][0]                       # 寫「做不到」的那一節認得的字（要它做事的一種）
            saved = agent.roster_reader
            agent.roster_reader = reader()
            try:
                system = prompt_files.load("harness/mood.md", "system")
                assert all(f"- {m}：" in system for m in mood.MOODS), "給模型的字寫了五種"
                # 句型站不帶對話：只送 system 與「時間、人說的話」兩則（對話裡有東西也一樣）；判的、為什麼、提示的版本記在 job，那一次記在 calls.jsonl 第一筆
                agent.reset_conversation()
                agent.messages.append({"role": "user", "content": "前面說過的話（測試）"})
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(dom, goal="（測試）")], mood=[mood.ASK])
                d = agent.start_turn("K7 到哪了？")
                sent, job = fake.moods[0]["messages"], job_of(d)
                assert len(sent) == 2 and sent[0] == {"role": "system", "content": system} and sent[1]["content"].endswith("人說的話：K7 到哪了？") \
                    and "前面說過的話" not in json.dumps(sent, ensure_ascii=False), sent
                assert job["mood"] == mood.ASK and job["mood_call"]["mood"] == mood.ASK and job["mood_call"]["group"] == "疑問句" \
                    and job["mood_call"]["version"] == mood.version() and calls_of(d["job"])[0]["role"] == "mood", job.get("mood_call")
                agent.set_current_task("（清掉）")
                # 程式照句型擋，不看「哪、幾、嗎、呢」、問句裡的字，也不看否定的字——前三句以前程式判錯（第一百零六次規則地圖照程式現跑的）
                for said, kind, out in ((f"不要{stop} K7", mood.DONT, set()),                                       # 以前：要它做事的字不在問句裡 → 只能交辦
                                        (f"K7 是否已經{stop}", mood.ASK, {gate.DIRECT}),                           # 以前：「是否」不算問句 → 只能交辦
                                        ("請確認 K7 是否已經做完", mood.ASK, {gate.DIRECT}),                        # 以前：不算在問 → 不擋直接回
                                        (f"K7 幫我{word}", mood.TELL, {gate.DIRECT, gate.MAP, gate.BUTTONS}),       # 判成告訴也算要它做事（第一百一十次：只有在問、不要不算；以前不算，提醒交不出去）
                                        (f"K7 幫我{word}", mood.LATER, {gate.DIRECT, gate.MAP, gate.BUTTONS}),
                                        (f"把 K7 {stop}", mood.NOW, {gate.DIRECT, gate.MAP, gate.BUTTONS})):
                    ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="（測試）")], mood=[kind])
                    d = agent.start_turn(said)
                    assert set(job_of(d)["barred"]) == out and job_of(d)["mood"] == kind, (said, kind, job_of(d)["barred"])
                    agent.set_current_task("（清掉）")
                # 判不出來（回的不是五種之一）：當成沒判、不照句型擋，錯誤記在 mood_call
                ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="（測試）")], mood=["RAW:不是 JSON"])
                d = agent.start_turn("K7 到哪了？")
                assert job_of(d)["mood"] is None and job_of(d)["mood_call"]["error"] and job_of(d)["barred"] == {}, job_of(d)
                agent.set_current_task("（清掉）")
                # 判不出來又說到要它做事的字：也算（不照句型擋；第一百一十次，以前當成不用做）
                ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="（測試）")], mood=["RAW:不是 JSON"])
                d = agent.start_turn(f"K7 幫我{word}")
                assert job_of(d)["mood"] is None and set(job_of(d)["barred"]) == {gate.DIRECT, gate.MAP, gate.BUTTONS}, job_of(d)["barred"]
                agent.set_current_task("（清掉）")
                # 交給領域：要不要做事跟著交辦單帶過去（領域挑手冊時才寫「是〈…〉的說法」）
                for kind, doing in ((mood.LATER, True), (mood.TELL, True), (mood.ASK, False), (mood.DONT, False)):      # 判成告訴也帶「要做事」（第一百一十次）
                    ollama.chat = FakeChat(gate=[lambda m: pick(dom, goal="（測試）")], mood=[kind])
                    d = agent.start_turn(f"K7 幫我{word}")
                    assert d["action"] == gate.TASK and agent._task_home["doing"] is doing and agent._task_home["mood"] == kind, (kind, agent._task_home)
                    agent.set_current_task("（清掉）")
                # 叫不到模型：不判句型（不叫 AI）
                kept_check = agent.model_check
                agent.model_check = lambda model: "連不到（測試）"
                try:
                    ollama.chat = fake = FakeChat()
                    d = agent.start_turn("K7 到哪了？")
                    assert fake.moods == [] and job_of(d)["mood"] is None, fake.moods
                finally:
                    agent.model_check = kept_check
                agent.set_current_task("（清掉）")
            finally:
                agent.roster_reader = saved

        def t_two_parts():
            from agent_core.verification.turn_guard import asked_files
            for text, want in (("把結果寫成 out.csv", ["out.csv"]), ("寫一份 README.md", ["README.md"]), ("最後在 ops/log.md 加一行", ["ops/log.md"]), ("把清單寫在 out/r.md", ["out/r.md"]),
                               ("重開它，最後在 notes/a.md 記一筆（時間、做了什麼）。", ["notes/a.md"]), ("整理 data/x.csv，寫成 out/y.md 的表格", ["out/y.md"]),
                               ("上限寫在 limits.py，幫我改成 3", []), ("plan.md 裡寫的上限是多少", []), ("這個參數寫在 config/a.yaml 的哪一行？", []), ("記住 config.yaml 的上限是 3", []),
                               ("程式產生的 report.csv 在哪", []), ("寫到 /tmp/x.txt", []), ("檢查 a.py:12 寫的常數", []), ("列出 docs 底下的檔案", []),
                               ("在 web_x 容器裡寫一份 a.json", []), ("把設定寫到容器裡的 a.json", []), ("寫一份 a.json 放到 web_x 容器", []), ("在 docs 資料夾裡寫一份 a.md", []),
                               ("把容器裡的 a.json 整理成 b.md", ["b.md"]), ("把每個容器的狀態寫成 b.md", ["b.md"]), ("在 notes/a.md 裡記一筆", ["notes/a.md"]),
                               ("在工作目錄底下寫一份 a.md", ["a.md"]), ("在這裡寫一份 a.md", ["a.md"])):
                assert asked_files(text, tmp) == want, (text, asked_files(text, tmp))
            put(os.path.join(tmp, "have.md"), "x")
            assert asked_files("寫進 have.md", tmp) == [], "已經有的檔案不算（多半是要改的那一份）"
            row, own = opt(gate.TASK, domain="repo_analysis"), opt(gate.OWN)
            report = [{"thought": "（測試）", "state": "domains", "domains": ["repo_analysis"], "skill": "", "answers": [], "reply": "選領域"}]
            done = lambda text: {"thought": "依報告回答", "reply": text, "action": None, "answers": [{"item": 1, "status": "not_found", "text": "沒有查到", "refs": []}]}
            target = os.path.join(tmp, "out", "sum.md")

            def write(messages):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                put(target, "x")
                return done("寫好了。")

            def run(said, gates, main):
                shutil.rmtree(os.path.dirname(target), ignore_errors=True)
                fake = FakeChat(gate=[gates], session=list(report), main=list(main))
                ollama.chat = fake
                events = []
                assert flows.gate_turn(said, None, events) is False
                return fake, events, last_job()
            said = "找 zq_pkg 裡誰呼叫 alpha，把結果寫成 out/sum.md"
            # 領域的事與自己做都挑了（不管順序）：不列按鈕，先交辦；領域 session 的第一則寫明那個檔案不用它做，報告後面請主 session 現在寫；寫了就照常回答
            for picks in ((row, own), (own, row)):
                fake, events, job = run(said, lambda m, p=picks: pick(*p, goal="找 zq_pkg 裡誰呼叫 alpha"), [write])
                assert job["decision"]["action"] == gate.TASK and job["decision"]["case"] == gate.BOTH and job["decision"]["domain"] == "repo_analysis" \
                    and not job["decision"]["buttons"], job["decision"]
                first = fake.first("session")["messages"][1]["content"]
                assert prompt_files.load("domain/session.md", "own_files", files="out/sum.md").strip() in first, first
                asked = fake.first("main")["messages"][-1]["content"]
                assert prompt_files.load("harness/domain.md", "own_files", files="out/sum.md") in asked, asked
                assert replies(events)[-1].startswith("寫好了。") and not [e for e in events if e["channel"] == "check"] and agent.unwritten() == [], events
            # 只挑了領域、話裡有要寫的檔案：一樣（AI 沒挑到自己做也不會漏）
            fake, events, job = run(said, lambda m: pick(row, goal="找 zq_pkg 裡誰呼叫 alpha"), [write])
            assert job["decision"]["case"] is None and prompt_files.load("domain/session.md", "own_files", files="out/sum.md").strip() in fake.first("session")["messages"][1]["content"]
            # 說寫好了、檔案卻不在：交回一次（系統的話）→ 這次寫了；還是沒寫：回覆下面照實說、這一句標沒做完
            fake, events, _ = run(said, lambda m: pick(row, goal="找 zq_pkg 裡誰呼叫 alpha"), [done("已經寫進 out/sum.md 了。"), write])
            back = [c for c in fake.calls if c["role"] == "main"][1]["messages"][-1]
            assert back["role"] == "system" and back["content"].startswith(prompt_files.load("harness/reminders.md", "own_missing", files="out/sum.md")), back
            assert not [e for e in events if e["channel"] == "check"], events
            fake, events, _ = run(said, lambda m: pick(row, goal="找 zq_pkg 裡誰呼叫 alpha"), [done("已經寫進 out/sum.md 了。"), done("已經寫進 out/sum.md 了。")])
            assert [e["text"] for e in events if e["channel"] == "check"] == [f"系統看過了：{tmp} 底下沒有 out/sum.md，這個檔案沒有寫成。"] \
                and events.index([e for e in events if e["channel"] == "check"][0]) > max(k for k, e in enumerate(events) if e["channel"] == "chat"), events
            agent.case_end()
            with open(sorted(glob.glob(os.path.join(tmp, "logs", "cases", "*.jsonl")))[-1], encoding="utf-8") as f:
                assert json.loads(f.read().strip().split("\n")[-1])["flags"][-1] == "沒做完"
            # 這一回合換過工作目錄、在新的目錄寫的：算寫了，不冤枉它
            moved = os.path.join(tmp, "moved")
            os.makedirs(moved, exist_ok=True)

            def in_moved(messages):
                put(os.path.join(moved, "list.md"), "x")
                return done("寫好了。")
            ollama.chat = fake = FakeChat(gate=[lambda m: pick(own, command=("scripts/cd_cmd.py", moved))], main=[in_moved])
            events = []
            flows.gate_turn("先切到 moved，把清單寫成 list.md", None, events)
            assert agent.current_cwd == moved and agent.unwritten() == [] and fake.roles() == ["gate", "main"] and not [e for e in events if e["channel"] == "check"], (fake.roles(), events)
            agent.current_cwd = tmp
            # 兩種都挑了、話裡沒有檔案：照通用的說法；沒有要自己做的（只挑領域、沒有檔案）：兩邊的字跟以前一樣
            fake, _, _ = run("找 alpha 在哪，再幫我列出這個資料夾", lambda m: pick(row, own, goal="找 alpha 在哪"), [done("好。")])
            assert prompt_files.load("domain/session.md", "own_other").strip() in fake.first("session")["messages"][1]["content"] \
                and prompt_files.load("harness/domain.md", "own_other") in fake.first("main")["messages"][-1]["content"]
            fake, _, _ = run("alpha 定義在哪？", lambda m: pick(row, goal="找 alpha 定義在哪"), [done("沒有。")])
            assert "【不用你做的】" not in fake.first("session")["messages"][1]["content"] and "你自己的那一半" not in fake.first("main")["messages"][-1]["content"]
            agent.set_current_task("（清掉）")
            agent.pop_notices()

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
            assert len(job["index"]) == len(book["map"]["sections"]) and all(re.match(r"(-|\d[a-z]\.) ", x) for x in job["index"]), job["index"]
            assert [o["id"] for o in job["options"]] == [o["id"] for o in opts()] and set(job["options"][0]) == {"id", "kind", "action", "domain", "label", "text", "off"}
            assert job["ai"]["pick"] == [opt(gate.DIRECT)["id"]] and job["ai"]["reason"] == "（測試）" and job["ai"]["error"] is None and job["ai"]["ms"] >= 0 \
                and json.loads(job["ai"]["raw"])["pick"] == [opt(gate.DIRECT)["id"]], job["ai"]
            assert {k: job["decision"][k] for k in ("action", "case", "kind")} == {"action": gate.DIRECT, "case": None, "kind": opt(gate.DIRECT)["kind"]}, job["decision"]
            assert job["pressed"] == [] and not {"loaded", "recheck", "answer", "goal", "calls", "state"} & set(job), job
            calls = calls_of(decision["job"])
            assert [c["role"] for c in calls] == ["mood", "first", "first"] and all(c["model"] == agent.model and c["ms"] >= 0 for c in calls), calls      # 句型站在第一筆
            assert calls[1]["raw"] == "不對" and calls[1]["error"] and calls[2]["error"] is None \
                and json.loads(calls[2]["raw"])["pick"] == [opt(gate.DIRECT)["id"]], calls
            sent = [c["messages"] for c in calls if c["role"] == "first"]
            assert all(m[0]["role"] == "system" and prompt_files.load("harness/gate.md", "handbook", options="").split("\n")[0] in m[0]["content"] for m in sent)
            assert sent[0][-1]["content"].startswith("你好\n\n") and sent[1][-3]["content"] == "你好" and sent[1][-2] == {"role": "assistant", "content": "不對"} \
                and sent[1][-1]["content"].startswith("上一次回的不能用") and sent[1][-1]["role"] == "system", "送出的全文：同一段對話、再問一次接上前一次的原文與程式的話（系統）"

        # ------------------------------------------------------------ 一句話一份（框架討論紀錄〈成長〉；待辦 #114）
        def t_cases():
            # 每一句話從第一關到最後回給人的那一則串成一行（logs/cases/<年月>.jsonl）、👍／👎 記在同一個編號、有問題的整包過程留下來不刪（agent_core/records/cases.py）；
            # 不叫 AI、不進對話；寫不進去只放一則通知、照樣回答
            from http.server import ThreadingHTTPServer
            from web_app import server
            from agent_core.records import cases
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

        # ------------------------------------------------------------ 中止這一回合（待辦 #144）
        def t_stop():
            # ⏹ 中止（agent_core/common/stopping.py）：AI 正在寫的馬上停、連線關掉；正在跑的技能跑完才停、下一個不做；對話裡留人說的那一句與做到哪裡，接著問照常。
            # 沒有登記中止的（CLI、評測）照舊直接叫模型；背景壓縮不受影響
            from http.server import ThreadingHTTPServer
            from web_app import server
            from agent_core.records import cases
            from agent_core.common import stopping
            closed, part = [], lambda text, think=None, **k: {"message": {"content": text, **({"thinking": think} if think else {})}, **k}

            def stream(*parts, more=False):
                """假的串流：給完 parts，more 是一直寫下去；連線關掉（或寫完）記進 closed。"""
                try:
                    yield from parts
                    while more:
                        time.sleep(0.01)
                        yield part("字")
                finally:
                    closed.append(1)

            def until(ready, what, sec=5):
                t0 = time.time()
                while not ready():
                    assert time.time() - t0 < sec, what
                    time.sleep(0.01)
            got = stopping.collect(stream(part("你", "想"), part("好"), part("", done=True, prompt_eval_count=7, eval_count=2)), threading.Event())
            assert got == {"message": {"role": "assistant", "content": "你好", "thinking": "想"}, "done": True, "prompt_eval_count": 7, "eval_count": 2}, ("跟不串流一樣的一份", got)
            whole = part("整份")
            assert stopping.collect(whole, threading.Event()) is whole
            saved, hold = agent.stop_event, threading.Event()

            def stopped_in(chat, after=0.2):
                """叫一次模型、after 秒後按中止 → 花了幾秒停下來。"""
                ollama.chat, agent.stop_event = chat, threading.Event()
                threading.Timer(after, agent.stop_event.set).start()
                t0 = time.time()
                try:
                    agent._model(model="m")
                except stopping.Stopped:
                    return time.time() - t0
                raise AssertionError("沒有停下來")
            try:
                agent.stop_event, ollama.chat = None, lambda **kw: kw
                assert agent._model(model="m") == {"model": "m"}, "沒有登記中止的：照舊直接叫、不串流"
                closed.clear()
                assert stopped_in(lambda **kw: stream(more=kw["stream"])) < 0.8
                until(lambda: closed, "連線要關掉：Ollama 才不會繼續寫")
                assert stopped_in(lambda **kw: hold.wait(8) or whole) < 0.8, "一個字都還沒寫（還在讀上下文）：一樣馬上停"
                try:
                    agent._model(model="m")
                    raise AssertionError("按了中止之後不能再叫模型")
                except stopping.Stopped:
                    pass
                agent._compress_thread, ollama.chat = threading.current_thread(), lambda **kw: whole
                assert agent._model(model="m") is whole, "背景壓縮不是這一回合的事"
                agent._compress_thread, agent.stop_event = None, threading.Event()

                def broken(**kw):
                    raise ConnectionError("連不上（測試）")
                ollama.chat = broken
                try:
                    agent._model(model="m")
                    raise AssertionError("叫不到模型：要丟出來、說哪裡不對")
                except stopping.ModelDown as e:
                    assert "連不到跑模型的 Ollama" in str(e), e

                # 真的網頁伺服器：一條送出、另一條按中止
                httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                url = f"http://127.0.0.1:{httpd.server_address[1]}"

                def post(path, body):
                    req = urllib.request.Request(url + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=30) as r:
                        return [json.loads(x) for x in r.read().decode("utf-8").splitlines() if x.strip()]
                began = threading.Event()
                waits = lambda out: lambda m: began.set() or hold.wait(10) or out          # 叫到這裡就卡住，等人按中止

                def stop_during(said, chat):
                    """送出 said，叫到卡住的那一次就按中止 → (網頁收到的事件, 最後一行 done, 按了之後幾秒結束)。"""
                    began.clear()
                    ollama.chat, box = chat, {}
                    th = threading.Thread(target=lambda: box.update(got=post("/api/send", {"message": said})))
                    th.start()
                    assert began.wait(10), "沒有叫到卡住的那一次"
                    t0 = time.time()
                    assert post("/api/stop", {}) == [{"ok": True}]
                    th.join(5)
                    assert "got" in box, "按了中止沒有結束"
                    return [m["event"] for m in box["got"] if m["type"] == "event"], box["got"][-1], time.time() - t0
                try:
                    agent.reset_conversation()
                    # 第一關就停：什麼都還沒做；人說的那一句留在對話裡，後面系統寫使用者中止了
                    events, done, sec = stop_during("看一下 zq_pkg", FakeChat(gate=[waits(None)]))
                    assert sec < 1.5 and [e["text"] for e in events if e["channel"] == "notice"] == ["已中止，還沒有做任何事。"] and done["type"] == "done" and not done["awaiting_decision"], (sec, events)
                    assert [(m["role"], m["content"][:9]) for m in agent.messages[1:]] == [("user", "看一下 zq_pk"), ("system", "使用者按了中止：上")], agent.messages[1:]
                    # 接著問下一句照常
                    ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="你好！")])
                    assert replies([m["event"] for m in post("/api/send", {"message": "你好"}) if m["type"] == "event"]) == ["你好！"]
                    assert "使用者按了中止" in "".join(m["content"] for m in fake.first("gate")["messages"]), "AI 知道上一件沒有做完"
                    # 做了一步才停：寫做到哪裡；這一句記一行、標使用者中止
                    events, _, _ = stop_during("列出這個資料夾", FakeChat(gate=[lambda m: pick(opt(gate.OWN), command=("scripts/ls_cmd.py", "."))], main=[waits(say("好。"))]))
                    assert [e["text"] for e in events if e["channel"] == "notice"] == ["已中止，做到這裡：list_dir .。"] and "做到這裡：list_dir ." in agent.messages[-1]["content"], (events[-2:], agent.messages[-1])
                    line = agent._case_lines(last_job()["id"])[-1]
                    assert cases.STOPPED in line["flags"] and line["reply"].startswith("已中止"), line
                    # 領域 session 做到一半：那一份紀錄寫明停了，不會一直是進行中
                    stop_during("找 alpha 在哪", FakeChat(gate=[lambda m: pick(opt(gate.TASK, domain="repo_analysis"), goal="找 alpha 在哪")], session=[waits(None)]))
                    jobs = os.path.join(tmp, "logs", "domain_jobs")
                    with open(os.path.join(jobs, max(os.listdir(jobs), key=lambda j: os.path.getmtime(os.path.join(jobs, j))), "job.json"), encoding="utf-8") as f:
                        assert json.load(f)["status"] == "cancelled"
                    # 技能正在跑：等它跑完（不從中間切）、下一次不叫 AI
                    ran, real_exec = [], agent._run_script_process
                    agent._run_script_process = lambda *a: began.set() or time.sleep(0.6) or ran.append(a[0]) or "[PASS] 做完了"
                    try:
                        chat = FakeChat(gate=[lambda m: pick(opt(gate.OWN), command=("scripts/ls_cmd.py", "."))], main=[say("不該叫到")])
                        events, _, sec = stop_during("再列一次", chat)
                        assert ran == ["ls_cmd.py"] and chat.roles() == ["gate"] and "做到這裡：list_dir ." in events[-1]["text"], (ran, chat.roles(), events[-1])
                    finally:
                        agent._run_script_process = real_exec
                    # 叫不到模型：說哪裡不對、怎麼修，不說成 AI 沒答好（以前列一排按鈕問人是哪一種）；第一關、做到一半都一樣；模型好了接著問照常
                    def fail(e):
                        def chat(*_a, **_k):
                            raise e
                        return chat
                    missing = ollama.ResponseError("model 'zq:1b' not found", 404)
                    for said, chat, word in (("看一下 zq_pkg", fail(httpx.ConnectError("[Errno 111] Connection refused")), "連不到跑模型的 Ollama"),
                                             ("看一下 zq_pkg", fail(missing), "Ollama 裡沒有"),
                                             ("看一下 zq_pkg", fail(ollama.ResponseError("model requires more system memory", 500)), "沒辦法跑"),
                                             ("找 alpha 在哪", FakeChat(gate=[lambda m: pick(opt(gate.TASK, domain="repo_analysis"), goal="找 alpha 在哪")], session=[fail(missing)] * 2), "Ollama 裡沒有")):
                        ollama.chat = chat
                        got = post("/api/send", {"message": said})
                        events = [m["event"] for m in got if m["type"] == "event"]
                        down = [e for e in events if e["channel"] == "notice"]
                        assert len(down) == 1 and down[0]["title"] == "叫不到 AI" and word in down[0]["text"] and "好了之後再問一次" in down[0]["text"], (said, down)
                        assert not any(e["channel"] == "gate" for e in events) and got[-1]["type"] == "done" and not got[-1]["awaiting_decision"], events
                        assert agent.messages[-1]["role"] == "system" and "那時候叫不到模型" in agent.messages[-1]["content"], agent.messages[-1]
                    turns = iter([httpx.ReadError("斷了一下"), None])
                    ollama.chat = lambda **kw: whole if (e := next(turns)) is None else fail(e)()
                    assert agent._model(model="m") is whole, "斷一下線的：自己再叫一次"
                    assert stopping.why_down(ollama.ResponseError(stopping.REPEAT_ABORT, 500), "m") == stopping.why_down(ValueError("x"), "m") == "", "回的不能用不是叫不到"
                    ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="好了。")])
                    assert replies([m["event"] for m in post("/api/send", {"message": "好了嗎"}) if m["type"] == "event"]) == ["好了。"]
                    # 沒有在做事時按：什麼都不影響，下一句照常
                    assert post("/api/stop", {}) == [{"ok": True}]
                    ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="在。")])
                    assert replies([m["event"] for m in post("/api/send", {"message": "在嗎"}) if m["type"] == "event"]) == ["在。"]
                    # 網頁本身（這台有 Chrome 時）：送出之後按鈕變成「中止」，再按一次就停；停了變回「送出」、對話裡寫中止了，接著打字照常
                    from evals import browser
                    chrome = browser.chrome_path()
                    if chrome is None:
                        print("   （這台沒有 Chrome：t_stop 的網頁本身那一段略過）")
                    else:
                        page = browser.Page(chrome, os.path.join(tmp, "browser_stop"))
                        try:
                            page.go(url, ready="typeof sendMessage === 'function'")
                            began.clear()
                            ollama.chat = FakeChat(gate=[waits(None)])
                            page.js("msgBox.value = '看一下 zq_pkg'; sendBtn.click(); 1")
                            assert began.wait(10)
                            page.until("sendBtn.textContent === '中止' && !sendBtn.disabled && msgBox.disabled", what="送出之後按鈕變成中止")
                            page.js("sendBtn.click(); 1")
                            page.until("sendBtn.textContent === '送出' && !msgBox.disabled && [...chatLog.querySelectorAll('.entry.system')].some(e => e.textContent.includes('已中止，還沒有做任何事'))", what="停了變回送出")
                            ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="還在。")])
                            page.js("msgBox.value = '還在嗎'; sendBtn.click(); 1")
                            page.until("[...chatLog.querySelectorAll('.entry.assistant')].some(e => e.textContent.includes('還在。')) && sendBtn.textContent === '送出'", what="接著問照常")
                        finally:
                            page.close()
                finally:
                    hold.set()
                    httpd.shutdown()
            finally:
                hold.set()
                agent.stop_event, agent._compress_thread = saved, None
                agent.set_current_task("（清掉）")
                agent.reset_conversation()
                agent.pop_notices()

        def t_nomodel():
            # 沒有模型（A①；框架討論紀錄第九十三次的量法 N1～N6，寫在動程式之前）：要叫 AI 挑之前先問（model_check：網頁開的時候才接，這裡換成假的），叫不到就不叫 AI——
            # 程式寫原因與查到的名字、照手冊列按鈕（一顆一句「/」指令，點了跟自己打一樣、不叫 AI）；這一句跟叫不到時一樣留在對話裡（down 那一則）、紀錄標叫不到；
            # 回「對嗎？」照舊由程式做；模型回來照常、AI 看得到上一句沒答到。問 Ollama 只列模型（stopping.model_down）；網頁上面那一條照 /api/model
            from http.server import ThreadingHTTPServer
            from web_app import server
            from agent_core.records import cases
            from agent_core.common import stopping
            from agent_core.common.protocol import program_message

            class Ollama:
                """假的 Ollama：list 回這幾個模型；refused 是連不上。"""
                def __init__(self, *names, refused=False):
                    self.names, self.refused = names, refused

                def list(self):
                    if self.refused:
                        raise httpx.ConnectError("[Errno 111] Connection refused")
                    return {"models": [{"model": n} for n in self.names]}
            assert stopping.model_down("zq:1b", Ollama("zq:1b")) == stopping.model_down("zq", Ollama("zq:latest")) == "", "有這個模型（沒寫版本是 latest）"
            assert stopping.model_down("zq:1b", Ollama("zq:7b")).startswith("Ollama 裡沒有 zq:1b 這個模型") and stopping.model_down("zq", Ollama("zq:7b")).startswith("Ollama 裡沒有 zq 這個模型")
            why = stopping.model_down("zq:1b", Ollama(refused=True))
            assert why.startswith("連不到跑模型的 Ollama") and why == stopping.why_down(httpx.ConnectError("x"), "zq:1b"), ("跟叫的時候叫不到同一句", why)
            home, _, _, reader = roster_world()
            saved = agent.roster_reader, agent.model_check
            agent.roster_reader = reader(cars=("tb1",), points=(("8", "FR取貨"), ("15", "FL取貨")), things=(("S1 模擬：兩站", False), ("S2 模擬：兩站", False)))
            agent.model_check = lambda model: why
            down_note = program_message(prompt_files.load("harness/reminders.md", "down", done="還沒有做任何事"))
            try:
                agent.reset_conversation()
                cannot = next(a for a in agent.domain_registry()["all"][home]["asks"] if a["cannot"])
                # N2：十句的按鈕剛好是這樣、照這個順序（用真的手冊；名字填好的「/」指令）；不叫模型；N5：對話裡是那一句＋down 那一則，紀錄標叫不到，第一關那一筆寫原因、列了哪幾節與為什麼
                for said, want, line in (("S1 到哪了", ["/status_check rmf S1"], "S1 是"), ("幫我盯著 S1", ["/track S1"], "S1 是"),
                                         ("S1 到第二站叫我", ["/track S1", "/remind S1 到第二站叫我"], "S1 是"),
                                         ("tb1 在哪", ["/status_check rmf tb1", "/api_query rmf robots tb1"], "tb1 是"), ("tb1 還有多少電", ["/api_query rmf robots tb1"], "tb1 是"),
                                         ("車子都在哪", ["/status_check rmf 全部", "/api_query rmf robots"], "這一句沒有交給 AI"),
                                         ("取消 S1", [], f"手冊〈{cannot['name']}〉：{cannot['cannot']}"),
                                         ("今天天氣如何", [], "（這一句裡找不到名單上的名字、也沒有手冊認得的字）；打「/」看能用的指令。"),
                                         ("S9 到哪了", [], "的名單上沒有 S9（現在有：車 tb1；"), ("FL取貨 可以用了嗎", ["/status_check rmf FL取貨"], "FL取貨 是")):
                    ollama.chat = fake = FakeChat()
                    before = len(agent.messages)
                    d = agent.start_turn(said)
                    agent.case_end()
                    text = d["events"][0]["text"]
                    assert (d["action"], d["case"], fake.calls, d["events"][0]["title"]) == (gate.PROGRAM, gate.NOMODEL, [], gate.NOMODEL), (said, d, fake.roles())
                    assert [b["send"] for b in d["buttons"]] == [b["text"] for b in d["buttons"]] == want and bool(d["ask"]) == bool(want) and all(b["reason"].startswith("手冊〈") for b in d["buttons"]), (said, d["buttons"])
                    assert text.startswith(f"叫不到模型：{why}。這一句沒有交給 AI。") and line in text and text.endswith("手冊沒寫的事、要找原因的要 AI：模型好了之後再問一次。"), (said, text)
                    assert agent.messages[before:] == [{"role": "user", "content": said}, down_note], (said, agent.messages[before:])
                    job = job_of(d)
                    offers = job["decision"]["offers"]
                    assert job["decision"]["reason"] == why and ["/" + s for o in offers for s in o["steps"]] == want and all(o["why"] for o in offers) and "calls" not in job, (said, job["decision"])
                    row = agent._case_lines(d["job"])[-1]
                    assert cases.DOWN in row["flags"] and row["reply"] == text, (said, row)
                assert [(o["ask"], o["why"]) for o in job_of(agent.start_turn("幫我盯著 S1"))["decision"]["offers"]][0][1] == "說了「盯」"
                agent.case_end()
                # N4：程式會的照做——在等「對嗎？」時回對：程式照做、不叫 AI（叫不到也一樣）
                answered, book = [], gate.load(agent.base_path)[0]
                with staged(confirm="我會在 第 2 站 到站 時提醒你。對嗎？", answered=answered):
                    ollama.chat = fake = FakeChat()
                    d = agent.start_turn(book["yes"][0])
                    agent.case_end()
                    assert d["case"] == gate.CONFIRM and answered[-1] == ("a1", True) and fake.calls == [], (d, answered)
                    d = agent.start_turn("對啊")              # 不是手冊的字：叫不到模型就不叫對不對站，照叫不到時列按鈕（「對嗎？」留著，第一百一十一次）
                    agent.case_end()
                    assert d["case"] == gate.NOMODEL and answered == [("a1", True)] and fake.calls == [] and "agree_call" not in job_of(d), (d, answered)
                # N6：模型回來，下一句照常交給 AI，AI 看得到上一句沒答到
                agent.model_check = lambda model: ""
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="好。")])
                d = agent.start_turn("好了嗎")
                assert d["action"] == gate.DIRECT and fake.roles() == ["gate"] and "那時候叫不到模型" in "".join(m["content"] for m in fake.first("gate")["messages"]), (d, fake.roles())
                agent._first_reply_raw = None
                agent.set_current_task("（清掉）")
                # N1、N3：網頁——上面那一條照 /api/model（記 MODEL_CHECK_SEC 秒；狀態跟著每個事件帶最後一次問到的）；按鈕點了送出的就是那一句「/」指令（照「/」直接叫、不叫模型）
                httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                url = f"http://127.0.0.1:{httpd.server_address[1]}"
                try:
                    agent.model_check = lambda model: why
                    flows._MODEL.update(model=None, at=0.0, down="")
                    assert flows.build_stats()["model_down"] == "", "還沒問過：狀態不自己去問 Ollama（不擋串流）"
                    with urllib.request.urlopen(url + "/api/model", timeout=10) as r:
                        assert json.loads(r.read()) == {"model": agent.model, "down": why}
                    assert flows.build_stats()["model_down"] == why
                    agent.model_check = lambda model: ""
                    assert flows.model_state(ask=True) == why, "記 MODEL_CHECK_SEC 秒：剛問過不再問"
                    agent.model_check = lambda model: why
                    from evals import browser
                    chrome = browser.chrome_path()
                    if chrome is None:
                        print("   （這台沒有 Chrome：t_nomodel 的網頁那一段略過）")
                    else:
                        ran, real_exec = [], agent._run_script_process
                        agent._run_script_process = lambda *a: ran.append(a[0]) or "[PASS] （測試）"
                        page = browser.Page(chrome, os.path.join(tmp, "browser_nomodel"))
                        try:
                            ollama.chat = fake = FakeChat()
                            page.go(url, ready="typeof showModelDown === 'function'")
                            page.until("document.getElementById('model-down').classList.contains('show') && document.getElementById('model-down').textContent.startsWith('沒有模型：連不到跑模型的 Ollama')"
                                       " && document.getElementById('stat-model').classList.contains('critical')", what="上面那一條：沒有模型與原因、模型那一顆變紅")
                            page.js("msgBox.value = 'S1 到哪了'; sendBtn.click(); 1")
                            page.until("[...chatLog.querySelectorAll('.entry.system')].some(e => e.textContent.includes('這一句沒有交給 AI'))"
                                       " && [...chatLog.querySelectorAll('.gate-opt button')].some(b => b.textContent === '/status_check rmf S1') && sendBtn.textContent === '送出'", what="程式寫的一則與照手冊列的按鈕")
                            page.js("[...chatLog.querySelectorAll('.gate-opt button')].find(b => b.textContent === '/status_check rmf S1').click(); 1")
                            page.until("[...chatLog.querySelectorAll('.entry.user')].some(e => e.textContent.includes('/status_check rmf S1')) && sendBtn.textContent === '送出'", what="點了跟自己打那一句一樣")
                            assert ran == ["status_check_cmd.py"] and fake.calls == [], (ran, fake.roles())
                            agent.model_check, flows._MODEL["at"] = (lambda model: ""), 0.0
                            page.js("pollModel(); 1")
                            page.until("!document.getElementById('model-down').classList.contains('show') && !document.getElementById('stat-model').classList.contains('critical')", what="模型回來就收起來")
                        finally:
                            page.close()
                            agent._run_script_process = real_exec
                finally:
                    httpd.shutdown()
            finally:
                agent.roster_reader, agent.model_check = saved
                flows._MODEL.update(model=None, at=0.0, down="")
                agent.set_current_task("（清掉）")
                agent.reset_conversation()

        # ------------------------------------------------------------ 原始紀錄（第一百一十四次）
        def t_transcript():
            # 一段對話一份原始紀錄（agent_core/records/transcript.py；框架討論紀錄第一百一十四次的量法第 1 條 ①，寫在動程式之前）：真的走一回合（假的 AI、網頁那一條路）
            # 照順序寫人、AI；列按鈕問人的那一句與程式寫好的那一則（叫不到模型）是系統；按了按鈕寫「按了「…」」；打「/」的那一句是人、結果的前面幾行是系統；檔案跟記憶體裡的一樣；
            # 壓縮之後一句都沒少、摘要的存檔記了那時候是哪一份與寫到第幾句；「新對話」換一份、舊的留著（同一秒開始的編號後面加 _2）；還沒說話不建檔；寫不進去照樣回答、通知照實說
            from http.server import ThreadingHTTPServer
            from web_app import server
            from agent_core.common.config import TRANSCRIPTS_DIRNAME
            from agent_core.common.settings import logs_path
            own = opt(gate.OWN)
            where = lambda jid: logs_path(agent.script_dir, TRANSCRIPTS_DIRNAME, f"{jid}.jsonl")
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{httpd.server_address[1]}"

            def send(p, body):
                """→ 這一次的事件。"""
                req = urllib.request.Request(url + p, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    return [m["event"] for m in map(json.loads, filter(str.strip, r.read().decode("utf-8").splitlines())) if m.get("type") == "event"]

            def on_disk(jid):
                with open(where(jid), encoding="utf-8") as f:
                    return [json.loads(x) for x in f]
            folder = os.path.dirname(where("x"))
            try:
                agent.reset_conversation()
                first = agent.transcript_mark()["id"]
                assert agent.transcript_lines() == [] and not os.path.exists(where(first)), "還沒說話不建檔"
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="在，有什麼事？")])
                send("/api/send", {"message": "你好"})
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.BUTTONS))], main=[say("這個資料夾有這些。")])
                box = next(e for e in send("/api/send", {"message": "幫我處理一下"}) if e["channel"] == "gate")
                send("/api/gate", {"job": box["job"], "id": own["id"]})
                shown = next(e["text"] for e in send("/api/send", {"message": "/result_view 999"}) if e["channel"] == "chat" and e.get("role") == "skill")
                agent.model_check = lambda model: "連不到（測試）"
                try:
                    note = next(e["text"] for e in send("/api/send", {"message": "amr_07 在哪"}) if e["channel"] == "notice")
                finally:
                    agent.model_check = None
                rows = agent.transcript_lines()
                assert [(x["n"], x["who"], x["text"]) for x in rows] == [
                    (1, "人", "你好"), (2, "AI", "在，有什麼事？"), (3, "人", "幫我處理一下"), (4, "系統", box["text"]), (5, "人", f"按了「{own['label']}」"),
                    (6, "AI", "這個資料夾有這些。"), (7, "人", "/result_view 999"), (8, "系統", shown.strip()), (9, "人", "amr_07 在哪"), (10, "系統", note)], rows
                assert on_disk(first) == rows and agent.transcript_mark() == {"id": first, "lines": 10} and all(isinstance(x["at"], float) for x in rows), on_disk(first)
                # 壓縮：原始紀錄一句都沒少；摘要的存檔記了那時候是哪一份、寫到第幾句
                ollama.chat = FakeChat()
                assert agent.compress_context_to_file(num_to_keep=1), "有東西可以壓"
                with open(agent.last_compression["file"][:-3] + ".json", encoding="utf-8") as f:
                    meta = json.load(f)
                assert meta["transcript"] == {"id": first, "lines": 10} and agent.transcript_lines() == rows and on_disk(first) == rows, meta.get("transcript")
                # 新對話：換一份（同一秒開始的，編號後面加 _2），舊的留著；接著說的寫進新的那一份
                agent.reset_conversation()
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="好。")])
                send("/api/send", {"message": "重新開始"})
                second = agent.transcript_mark()["id"]
                assert second != first and on_disk(first) == rows and [(x["n"], x["who"], x["text"]) for x in on_disk(second)] == [(1, "人", "重新開始"), (2, "AI", "好。")], second
                # 寫不進去（放的地方不是資料夾）：照樣回答，通知照實說；記憶體裡的照樣留著（記住照樣看得到）
                shutil.rmtree(folder)
                put(folder, "不是資料夾")
                agent.reset_conversation()
                ollama.chat = FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="在。")])
                got = send("/api/send", {"message": "還在嗎"})
                assert replies(got) == ["在。"] and [x["text"] for x in agent.transcript_lines()] == ["還在嗎", "在。"] \
                    and any("原始紀錄寫不進去" in x for x in [e["text"] for e in got if e["channel"] == "system"] + agent.pop_notices()), got
            finally:
                httpd.shutdown()
                agent.model_check = None
                if os.path.isfile(folder):
                    os.remove(folder)
                agent.reset_conversation()
                agent.pop_notices()

        # ------------------------------------------------------------ 使用者請它記住的事（按「記住」；第一百一十四次）
        def t_memory():
            # 人要系統記住的事不在第一關（agent_core/main_session/remember.py、agent_core/records/memory.py；框架討論紀錄第一百一十四次的量法第 1 條 ②～⑥，寫在動程式之前）：
            # 第一關的清單、system prompt 不看話裡有沒有「記住、以後、忘掉」，對話裡說「記住…」不存；⑤ system prompt 沒有「請他按記住」那一句；
            # ② 按「記住」另外叫一次 AI：只送 system 與 user 兩則（沒有主 session 的對話與 system prompt），user 是原始紀錄從頭到尾（30 句的第 1 句、壓縮掉的那一段也在）、
            #    照原始紀錄的編號；AI 只寫第幾句與換哪幾個字（使用者 12-29 定「第二種」），程式換字（人寫的其他字一字不改；空白不算、換上去的照那一句的寫法、同樣的字都換；
            #    沒有要換的就是原話）、照編號抄、查名單、定什麼時候用；填了沒列的編號、from 找不到、to 不在填的那幾句、空的、重疊、換掉人寫的名字再問一次（寫原因），
            #    還是不行或叫不到模型存原話；整理與存了之後主 session 的對話一則都沒多；③ 放不下只列最近放得下的、編號照原始紀錄、卡片寫明；
            # ④ 取代：程式列說到同一個東西的（這一件沒說到東西時列沒說到的）、不先勾、勾了才取代；被取代的留著、不附在答案下面、不在 system prompt、那一頁標被取代，沒列的不能取代；
            # ⑥ 網頁兩個入口（存帶得了要取代的；AI 在回答時不收）、卡片上寫存了沒（對話欄不多一則）、那一頁、命令列 /記住 問得到要取代哪幾件；檔案讀不懂照實說、不蓋掉
            import io
            from http.server import ThreadingHTTPServer
            from agent_core.common import stopping
            from agent_core.common.config import NUM_CTX
            from agent_core.interface import cli
            from agent_core.main_session import remember
            from web_app import server
            from web_app.state import lock
            home, _, _, reader = roster_world()
            saved, path, talk = agent.roster_reader, agent.memory_path(), opt(gate.DIRECT)
            amr = {"domain": home, "key": "amr_07", "name": "amr_07"}
            m = lambda key, **kw: prompt_files.load("harness/memory.md", key, **kw)

            def items():
                with open(path, encoding="utf-8") as f:
                    return json.load(f)["items"]

            def tell(said, *rows, **kw):
                """說一句、AI 挑 rows → (決定, 回的那一則, 送給 AI 的字, 附在答案下面的, 叫了哪幾次)。"""
                ollama.chat = fake = FakeChat(gate=[lambda m: pick(*rows, **kw)])
                d, reply = agent.start_turn(said), None
                if d["action"] not in (gate.BUTTONS, gate.PROGRAM):
                    raw = agent.ask_ai()
                    agent.messages.append({"role": "assistant", "content": raw})
                    reply = agent.parse_reply(raw)["reply"]
                return d, reply, "\n".join(m["content"] for c in fake.calls for m in c["messages"]), agent.memory_note(), fake.roles()

            def turn(said, reply):
                """說一句、AI 回 reply，跟網頁一樣走到回合結束（case_reply、case_end：原始紀錄寫人、AI）。"""
                agent.case_reply(tell(said, talk, reply=reply)[1])
                agent.case_end()

            def draft(said, *answers):
                """按了「記住」、寫了 said，另外叫的那一次依序回 answers → (卡片, 假的 AI)。"""
                ollama.chat = fake = FakeChat(memory=list(answers))
                return agent.memory_draft(said), fake

            def talked(*pairs):
                """從頭開始一段對話，(人說的, AI 回的) 照順序寫進原始紀錄（真的一回合怎麼寫的在 t_transcript）→ 列給 AI 的那幾行「第幾句. 誰：原文」。"""
                agent.reset_conversation()
                for said, reply in pairs:
                    agent.transcript_add("人", said)
                    agent.transcript_add("AI", reply)
                return [f"{x['n']}. {x['who']}：{x['text']}" for x in agent.transcript_lines()]

            def refused(fn, *args):
                """fn(*args) 丟 ValueError → 那一句（沒丟就是沒擋）。"""
                try:
                    fn(*args)
                except ValueError as e:
                    return str(e)
                raise AssertionError(f"沒有擋：{args}")

            def no_ollama(messages):
                raise httpx.ConnectError("[Errno 111] Connection refused")
            try:
                agent.roster_reader = reader()
                agent.reset_conversation()
                shutil.rmtree(os.path.dirname(path), ignore_errors=True)
                # ① 話裡有記住、以後、忘掉的跟沒有的：AI 看到的 system prompt、能填的編號一字不差（以前說到記住的事多列〈記住一件事〉與〈請你記住的〉；設計筆記 2.276）
                assert set(gate.ACTIONS) == {gate.DIRECT, gate.MAP, gate.OWN, gate.TASK, gate.BUTTONS}, "第一關沒有「記住」這一種做法"
                for plain, worded in (("K7 是急件", "幫我記住：K7 是急件"), ("回答都先講結論", "以後回答都先講結論"), ("K7 那件事", "忘掉 K7 那件事")):
                    seen = []
                    for said in (plain, worded):
                        ollama.chat = fake = FakeChat(gate=[lambda m: pick(talk, reply="（測試）")])
                        agent.start_turn(said)
                        seen.append((system_of(fake.first("gate")), fake.first("gate")["format"]["properties"]["pick"]["items"]["enum"]))
                        agent.set_current_task("（清掉）")
                    assert seen[0] == seen[1], (plain, worded)
                # 對話裡說「記住…」不存：AI 回「好，我會記住」也一樣（記住只靠按鈕；它說不說由真模型的評測量：evals/gate/run.py 的 _PRESS）
                agent.reset_conversation()
                d, reply, _, note, roles = tell("幫我記住： amr_07 下午要保養", talk, reply="好，我會記住")
                assert (d["action"], reply, roles, note) == (gate.DIRECT, "好，我會記住", ["gate"], "") and not os.path.exists(path) and agent.memory_items() == [], (d, reply, roles)
                # ⑤ system prompt 沒有請他按「記住」的那一句（第一百一十四次拿掉：e4b 一句從 12 次對 12 次掉到 10 次，拿掉之後說記住了的次數也少了；設計筆記 2.314）
                assert prompt_files.load("harness/system_prompt.md", "memory", memory="（記住的事）") == "## Long Term Memory\n（記住的事）" \
                    and "記住" not in agent.get_system_prompt(), agent.get_system_prompt()[-1500:]
                # ② 按了「記住」：另外叫一次 AI，只有 system 與 user 兩則——user 是原始紀錄從頭到尾（照原始紀錄的編號）＋人寫的那一段；主 session 的對話（這裡多放一則
                # 原始紀錄沒有的）與 system prompt 都不在裡面；格式只收列的編號與換法（lines、swaps）；說到的東西（查名單）、什麼時候用是程式寫的；沒有要換的，要記的事就是原話；
                # 整理好還不存，主 session 的對話一則都沒多
                lines = talked(("amr_07 在哪", "amr_07 在 9 號點。"), ("K7 跑完了嗎", "K7 還在第 2 站。"))
                assert lines == ["1. 人：amr_07 在哪", "2. AI：amr_07 在 9 號點。", "3. 人：K7 跑完了嗎", "4. AI：K7 還在第 2 站。"], lines
                agent.messages.append({"role": "user", "content": "只在主 session 的對話裡的一句"})
                n, kept = len(agent.messages), [dict(x) for x in agent.messages]
                none = {"lines": [], "swaps": []}
                card, fake = draft("amr_07 下午要保養", none)
                call = fake.calls[0]
                assert fake.roles() == ["memory"] and call["messages"] == [{"role": "system", "content": m("system")},
                                                                        {"role": "user", "content": m("user", cut="", lines="\n".join(lines), said="amr_07 下午要保養")}], call["messages"]
                assert agent.messages == kept and len(agent.messages) == n, "主 session 的對話一則都沒多"
                assert list(call["format"]["properties"]) == ["lines", "swaps"] and call["format"]["properties"]["lines"]["items"]["enum"] == [1, 2, 3, 4] \
                    and set(call["format"]["properties"]["swaps"]["items"]["properties"]) == {"from", "to"}, call["format"]
                assert {k: v for k, v in card.items() if k != "job"} == {"what": "amr_07 下午要保養", "said": "amr_07 下午要保養", "quote": [], "about": [amr],
                                                                        "how": "AI 看過：沒有指著對話的字，照你寫的存",
                                                                        "scope": "之後說到 amr_07，會附在答案下面。", "seen": "", "replace": []} and not os.path.exists(path), card
                # 指著前面說的（「剛剛那台」）：AI 說換成對話裡的哪幾個字、填第幾句，程式換字（其他字一字不改）、照編號抄那幾句（重複、亂序的照順序抄一次；
                # 抄的是 AI 看到的那一行「誰：原文」）；卡片寫換了什麼
                ok = {"lines": [1], "swaps": [{"from": "剛剛那台", "to": "amr_07"}]}
                card, _ = draft("剛剛那台下午要保養", {"lines": [2, 1, 2], "swaps": ok["swaps"]})
                assert (card["what"], card["quote"], card["about"], card["how"]) == ("amr_07下午要保養", [{"n": 1, "text": "人：amr_07 在哪"}, {"n": 2, "text": "AI：amr_07 在 9 號點。"}],
                                                                                   [amr], "AI 補了指的是什麼：「剛剛那台」換成「amr_07」"), card
                # 沒有要換的：要記的事跟人寫的一字不差（以前 e4b 整句重寫把「早上八點以前」弄丟：設計筆記 2.315）；換了的只換那幾個字——比對時空白不算、換上去的照那一句原本的寫法，
                # 同樣的字出現幾次換幾次，一樣的兩筆算一筆
                card, _ = draft("早上八點以前 p0 不能用", none)
                assert (card["what"], card["quote"], card["how"]) == ("早上八點以前 p0 不能用", [], "AI 看過：沒有指著對話的字，照你寫的存"), card
                card, _ = draft("那個點的地板會滑", {"lines": [2], "swaps": [{"from": "那個 點", "to": "9號點"}]})
                assert (card["what"], card["how"]) == ("9 號點的地板會滑", "AI 補了指的是什麼：「那個點」換成「9 號點」"), card
                card, _ = draft("那台的電池跟那台的輪子都要換", {"lines": [1, 2], "swaps": [{"from": "那台", "to": "amr_07"}] * 2})
                assert (card["what"], card["how"]) == ("amr_07的電池跟amr_07的輪子都要換", "AI 補了指的是什麼：「那台」換成「amr_07」"), card
                # 人寫的名字換成同一個東西的另一個叫法（大小寫不同、用編號說的點換成站名）不算換掉：照名單上是哪一個對
                assert draft("AMR_07 下午要保養", {"lines": [1], "swaps": [{"from": "AMR_07", "to": "amr_07"}]})[0]["what"] == "amr_07 下午要保養"
                talked(("裝配站在哪", "裝配站就是 9 號點。"))
                card, _ = draft("9 號點的標籤是舊的", {"lines": [1], "swaps": [{"from": "9 號點", "to": "裝配站"}]})
                assert (card["what"], card["how"], [a["key"] for a in card["about"]]) == ("裝配站的標籤是舊的", "AI 補了指的是什麼：「9 號點」換成「裝配站」", ["9"]), card
                assert talked(("amr_07 在哪", "amr_07 在 9 號點。"), ("K7 跑完了嗎", "K7 還在第 2 站。")) == lines
                # 換不了（from 人寫的話裡沒有、to 不在填的那幾句、空的、重疊）、換掉了人寫的名字（名單上的、像名字的都算）、填了沒列的編號、不是 JSON：接著再問一次
                # （系統的話寫原因，接在它回的後面）；第二次能用照第二次，還是不行存原話、卡片寫為什麼；引用的不抄、說到的東西照原話查。
                # to 只能從填的那幾句抄：對話裡沒有的名字（amr_12）換不上去——以前另外核對「寫了人沒說的名字」，現在程式保證（那一半拿掉了）
                for wrong, why in (({"lines": [9], "swaps": ok["swaps"]}, "lines 有不是上面列的編號（[9]）"),
                                   ({"lines": [1], "swaps": [{"from": "剛才那台", "to": "amr_07"}]}, "「剛才那台」在使用者寫的話裡找不到，from 要照抄使用者寫的字"),
                                   ({"lines": [3], "swaps": ok["swaps"]}, "「amr_07」在 lines 填的那幾句裡找不到，to 要照抄那幾句裡的字"),
                                   ({"lines": [1], "swaps": [{"from": "剛剛那台", "to": " "}]}, "swaps 要一筆一筆寫 from 與 to，都不能是空的"),
                                   ({"lines": [1], "swaps": ok["swaps"] + [{"from": "那台", "to": "amr_07"}]}, "swaps 的幾個 from 重疊了，一個字只能換一次")):
                    card, fake = draft("剛剛那台下午要保養", wrong, ok)
                    again = fake.calls[1]["messages"]
                    assert fake.roles() == ["memory", "memory"] and (card["what"], card["quote"]) == ("amr_07下午要保養", [{"n": 1, "text": "人：amr_07 在哪"}]), (why, card)
                    assert again[:2] == fake.calls[0]["messages"] and again[2]["role"] == "assistant" and json.loads(again[2]["content"]) == wrong \
                        and again[3] == {"role": "system", "content": m("again", why=f"ValueError: {why}")} and len(again) == 4, again[2:]
                bad = {"lines": [1], "swaps": [{"from": "剛剛那台", "to": "amr_12"}]}
                card, fake = draft("剛剛那台下午要保養", bad, bad)
                assert fake.roles() == ["memory", "memory"] and (card["what"], card["quote"], card["about"], card["scope"]) == ("剛剛那台下午要保養", [], [], "之後每一次回答都會先看它。") \
                    and card["how"] == "存你寫的原話：AI 回的不能用（ValueError: 「amr_12」在 lines 填的那幾句裡找不到，to 要照抄那幾句裡的字）", card
                gone = {"lines": [4], "swaps": [{"from": "K7", "to": "第 2 站"}]}
                card, _ = draft("K7 是急件", gone, gone)
                assert (card["what"], card["how"], [a["key"] for a in card["about"]]) == ("K7 是急件", "存你寫的原話：AI 回的不能用（ValueError: 換掉了使用者寫的「K7」，使用者寫的名字不能換）", ["id-0"]), card
                gone = {"lines": [1], "swaps": [{"from": "wp_9", "to": "amr_07"}]}
                assert draft("wp_9 下午要保養", gone, gone)[0]["how"] == "存你寫的原話：AI 回的不能用（ValueError: 換掉了使用者寫的「wp_9」，使用者寫的名字不能換）", "名單上沒有、像名字的也算"
                card, fake = draft("剛剛那台下午要保養", {"lines": [], "swaps": [{"from": "", "to": "amr_07"}]}, "RAW:不是 JSON")
                assert fake.roles() == ["memory", "memory"] and (card["what"], card["quote"]) == ("剛剛那台下午要保養", []) and card["how"].startswith("存你寫的原話：AI 回的不能用（"), card
                # 叫不到模型：網頁先問到的（model_check）不叫 AI；叫的時候才知道的（命令列；ModelDown）——都存原話、寫為什麼（手冊、技能沒有 AI 也要能用）
                agent.model_check = lambda model: "連不到跑模型的 Ollama（測試）"
                try:
                    card, fake = draft("以後都先講結論")
                finally:
                    agent.model_check = None
                assert fake.calls == [] and (card["what"], card["how"], card["scope"]) == ("以後都先講結論", "存你寫的原話：叫不到模型（連不到跑模型的 Ollama（測試））", "之後每一次回答都會先看它。"), card
                retry, stopping.RETRY_SEC = stopping.RETRY_SEC, 0
                try:
                    card, _ = draft("以後都先講結論", no_ollama, no_ollama)
                finally:
                    stopping.RETRY_SEC = retry
                assert card["what"] == "以後都先講結論" and card["how"].startswith("存你寫的原話：叫不到模型（連不到跑模型的 Ollama"), card
                # 每按一次存一筆：那時候原始紀錄是哪一份與寫到第幾句、列給 AI 的那幾句、AI 回的、程式查到的與核對的結果、卡片、存了沒；calls.jsonl 是送出去的全文與原文
                card, _ = draft("剛剛那台 下午要保養", ok)          # 人打了空白：換上去之後要記的事是「amr_07 下午要保養」（後面幾段都用它）
                job = agent.memory_store().load(card["job"])
                with open(agent.memory_store().path(card["job"], "calls.jsonl"), encoding="utf-8") as f:
                    calls = [json.loads(x) for x in f]
                assert job["said"] == "剛剛那台 下午要保養" and job["transcript"] == agent.transcript_mark() and [f"{r['n']}. {r['text']}" for r in job["lines"]] == lines \
                    and {k: job["ai"][k] for k in ("lines", "swaps", "error")} == {**ok, "error": None} and job["found"]["what"] == [amr] and job["check"] == "" \
                    and job["card"]["what"] == "amr_07 下午要保養" and job["saved"] is None, job
                assert [c["role"] for c in calls] == ["memory"] and json.loads(calls[0]["raw"])["lines"] == [1] and [x["role"] for x in calls[0]["messages"]] == ["system", "user"], calls
                # 按了「存」才存：那一筆記存了哪一件；主 session 的對話一則都沒多；同一張不能再按；取消的不存
                n, scope = len(agent.messages), "之後說到 amr_07，會附在答案下面。"
                got = agent.memory_save(card["job"])
                assert got["text"] == f"記住了：「amr_07 下午要保養」。{scope}" and items() == [got["item"]] and agent.memory_store().load(card["job"])["saved"] == got["item"]["id"], got
                assert {k: got["item"][k] for k in ("what", "said", "quote", "about", "how")} == {"what": "amr_07 下午要保養", "said": "剛剛那台 下午要保養", "quote": [{"n": 1, "text": "人：amr_07 在哪"}],
                                                                                                "about": [amr], "how": "AI 補了指的是什麼：「剛剛那台」換成「amr_07」"}, got["item"]
                assert len(agent.messages) == n, agent.messages[n:]
                assert "按過了" in refused(agent.memory_save, card["job"]) and "沒有寫" in refused(agent.memory_draft, "  ")
                card, _ = draft("以後都先講結論", none)
                assert agent.memory_save(card["job"], False) == {"text": "沒有存。"} and len(items()) == 1 and agent.memory_store().load(card["job"])["saved"] is False and len(agent.messages) == n
                # 30 句的對話（真的一回合一回合說：原始紀錄是回合寫的），壓縮過一次：送出去的有第 1 句，也有壓縮掉的那一段（主 session 的對話裡已經沒有了）
                agent.reset_conversation()
                for k in range(1, 16):
                    turn(f"第 {k} 個問題：今天天氣怎樣", f"第 {k} 次回答：晴天。")
                ollama.chat = FakeChat()
                assert agent.compress_context_to_file(num_to_keep=2) and not any(x["content"] == "第 1 個問題：今天天氣怎樣" for x in agent.messages), "第 1 句壓縮掉了"
                card, fake = draft("一開始問的那件事下午再說", {"lines": [1], "swaps": [{"from": "一開始問的那件事", "to": "今天天氣"}]})
                sent = fake.calls[0]["messages"][1]["content"]
                assert [(x["who"], x["text"]) for x in agent.transcript_lines()[:2]] == [("人", "第 1 個問題：今天天氣怎樣"), ("AI", "第 1 次回答：晴天。")] \
                    and len(agent.transcript_lines()) == 30 and "\n1. 人：第 1 個問題：今天天氣怎樣\n2. AI：第 1 次回答：晴天。\n" in sent and "\n30. AI：第 15 次回答：晴天。\n" in sent \
                    and card["quote"] == [{"n": 1, "text": "人：第 1 個問題：今天天氣怎樣"}] and card["what"] == "今天天氣下午再說" and card["seen"] == "", (sent[:300], card)
                # ③ 放不下（整段超過設定的份量）：只列最近放得下的，編號照原始紀錄、格式只收列出來的，標題寫只列了最近幾句，卡片寫明；填了沒列的（第 1 句）再問一次
                ratio, remember.MEMORY_LINES_RATIO = remember.MEMORY_LINES_RATIO, 200 / NUM_CTX
                budget = int(NUM_CTX * remember.MEMORY_LINES_RATIO)
                try:
                    card, fake = draft("剛剛說的下午再說", {"lines": [1], "swaps": []}, {"lines": [30], "swaps": []})
                finally:
                    remember.MEMORY_LINES_RATIO = ratio
                every = [f"{x['n']}. {x['who']}：{x['text']}" for x in agent.transcript_lines()]
                shown = fake.calls[0]["format"]["properties"]["lines"]["items"]["enum"]
                rows = every[-len(shown):]
                cost = lambda rs: sum(agent.count_tokens(r + "\n") for r in rs)
                assert 1 < len(shown) < 30 and shown == list(range(31 - len(shown), 31)) and cost(rows) <= budget < cost(every[-len(shown) - 1:]), (shown, budget)
                assert fake.calls[0]["messages"][1]["content"] == m("user", cut=m("cut", shown=len(shown), total=30), lines="\n".join(rows), said="剛剛說的下午再說") \
                    and fake.roles() == ["memory", "memory"] and card["quote"] == [{"n": 30, "text": "AI：第 15 次回答：晴天。"}] \
                    and card["seen"] == f"只看了最近 {len(shown)} 句（整段 30 句）", (fake.calls[0]["messages"][1]["content"][:400], card)
                # 之後：說到同一個東西（換個叫法也算）附在答案下面、AI 看的字裡沒有；沒說到的不附；沒說到東西的每一次都給 AI 看（system prompt），寫的是要記的事
                agent.reset_conversation()
                empty = agent.get_system_prompt()
                _, _, sent, note, _ = tell("AMR_07 在做什麼", talk, reply="（測試）")
                assert note.startswith("你請我記住的：「amr_07 下午要保養」（") and "保養" not in sent, (note, sent[-900:])
                assert tell("amr_12 在做什麼", talk, reply="（測試）")[3] == "" == tell("你好", talk, reply="（測試）")[3]
                ollama.chat = FakeChat(memory=[none])
                agent.memory_save(agent.memory_draft("9 號點的標籤是舊的，記一下")["job"])
                assert "標籤是舊的" in tell("裝配站現在有車嗎", talk, reply="（測試）")[3] and agent.get_system_prompt() == empty, "說到東西的不放進 system prompt"
                ollama.chat = FakeChat(memory=[none])
                agent.memory_save(agent.memory_draft("以後回答我都先講結論")["job"])
                assert "- 「以後回答我都先講結論」（" in agent.get_system_prompt() and "標籤是舊的" not in agent.get_system_prompt()
                ollama.chat, k, before = FakeChat(memory=[none]), len(items()), items()[-1]
                agent.memory_save(agent.memory_draft("以後回答我都先講結論")["job"])
                assert len(items()) == k and items()[-1]["what"] == before["what"] and items()[-1]["id"] != before["id"], "要記的事一樣的只留一件（換成這一次的）"
                # ④ 取代：程式列說到同一個東西的（還沒被取代的；這一件沒說到東西時列沒說到東西的），不先勾；勾了才取代——舊的留著、記被哪一件取代與時間，
                # 之後不附在答案下面、不在 system prompt；沒勾的照舊；沒列的（說到別的東西的、已經被取代的）不能取代
                old = {x["what"]: x for x in items()}
                card, _ = draft("amr_07 明天下午才要保養", none)
                assert card["replace"] == [{"id": old["amr_07 下午要保養"]["id"], "what": "amr_07 下午要保養",
                                            "when": time.strftime("%m-%d %H:%M", time.localtime(old["amr_07 下午要保養"]["at"]))}], card["replace"]
                assert "不是這張卡列的" in refused(agent.memory_save, card["job"], True, [old["9 號點的標籤是舊的，記一下"]["id"]]) and len(items()) == k, "說到別的東西的不能取代"
                got = agent.memory_save(card["job"], True, [old["amr_07 下午要保養"]["id"]])
                was = next(x for x in items() if x["id"] == old["amr_07 下午要保養"]["id"])
                assert was["replaced_by"] == got["item"]["id"] and was["replaced_at"] >= was["at"] and len(items()) == k + 1 \
                    and got["text"] == "記住了：「amr_07 明天下午才要保養」。之後說到 amr_07，會附在答案下面。取代了「amr_07 下午要保養」（「記住的事」那一頁標被取代）。" \
                    and agent.memory_store().load(card["job"])["replaced"] == [was["id"]], (was, got["text"])
                note = tell("amr_07 在做什麼", talk, reply="（測試）")[3]
                assert "明天下午才要保養" in note and "「amr_07 下午要保養」" not in note, note
                card, _ = draft("amr_07 每週一要換電池", none)
                assert [r["what"] for r in card["replace"]] == ["amr_07 明天下午才要保養"], "已經被取代的不再列"
                assert "不是這張卡列的" in refused(agent.memory_save, card["job"], True, [was["id"]])
                agent.memory_save(card["job"])                              # 沒勾：兩件都照舊
                note = tell("amr_07 在做什麼", talk, reply="（測試）")[3]
                assert "明天下午才要保養" in note and "每週一要換電池" in note, note
                card, _ = draft("以後回答先講重點", none)
                assert [r["what"] for r in card["replace"]] == ["以後回答我都先講結論"], ("沒說到東西的列沒說到東西的（說到 9 號點、amr_07 的不列）", card["replace"])
                agent.memory_save(card["job"], True, [r["id"] for r in card["replace"] if r["what"] == "以後回答我都先講結論"])
                assert "- 「以後回答先講重點」（" in agent.get_system_prompt() and "以後回答我都先講結論" not in agent.get_system_prompt(), "被取代的不在 system prompt"
                # ⑥ 網頁：兩個入口（整理；存或取消，存帶得了要取代的）；AI 在回答的時候不收（拿著對話的 lock）；那一頁列得出來、標被取代、拿得掉；問到同一個東西，答案下面那一句是另外一則
                httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                url = f"http://127.0.0.1:{httpd.server_address[1]}"

                def call(p, body=None):
                    """→ (狀態碼, 回的 JSON；/api/send 是一行一則的事件)。"""
                    req = urllib.request.Request(url + p, data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                                 headers={"Content-Type": "application/json"})
                    try:
                        with urllib.request.urlopen(req, timeout=30) as r:
                            text = r.read().decode("utf-8")
                            return r.status, [json.loads(x) for x in text.splitlines() if x.strip()] if p == "/api/send" else json.loads(text)
                    except urllib.error.HTTPError as e:
                        return e.code, json.loads(e.read().decode("utf-8"))
                try:
                    ollama.chat = FakeChat(memory=[none])
                    k = len(items())
                    code, got = call("/api/memory/draft", {"text": "以後鑰匙都放在 B 櫃"})
                    keys_old = [r for r in got["card"]["replace"] if r["what"] == "以後回答先講重點"]
                    assert code == 200 and got["card"]["what"] == "以後鑰匙都放在 B 櫃" and got["card"]["scope"] == "之後每一次回答都會先看它。" and len(items()) == k and keys_old, (code, got)
                    n = len(agent.messages)
                    code, done = call("/api/memory/save", {"job": got["card"]["job"], "keep": True, "replace": [keys_old[0]["id"]]})
                    assert code == 200 and done["text"] == "記住了：「以後鑰匙都放在 B 櫃」。之後每一次回答都會先看它。取代了「以後回答先講重點」（「記住的事」那一頁標被取代）。" \
                        and len(items()) == k + 1 and len(agent.messages) == n, (code, done)
                    assert call("/api/memory/save", {"job": got["card"]["job"], "keep": True})[0] == 400 and call("/api/memory/draft", {"text": ""})[0] == 400
                    with lock:          # 這一回合的 AI 還在回答
                        code, busy = call("/api/memory/draft", {"text": "以後鑰匙都放在 C 櫃"})
                    assert code == 409 and "AI 還在回答" in busy["error"], (code, busy)
                    view = call("/api/memory")[1]
                    assert view["problem"] == "" and [x["what"] for x in view["items"]] == [x["what"] for x in reversed(items())] \
                        and set(view["items"][0]) == {"id", "what", "said", "quote", "when", "about", "how", "replaced"} and view["items"][0]["about"] == [] \
                        and view["items"][0]["replaced"] == "", view
                    tagged = next(x for x in view["items"] if x["what"] == "amr_07 下午要保養")
                    assert (tagged["about"], tagged["quote"], tagged["said"], tagged["how"]) == (["amr_07"], ["人：amr_07 在哪"], "剛剛那台 下午要保養", "AI 補了指的是什麼：「剛剛那台」換成「amr_07」") \
                        and tagged["replaced"].endswith(" 被「amr_07 明天下午才要保養」取代"), tagged
                    ollama.chat = FakeChat(gate=[lambda m: pick(talk, reply="（測試）")])
                    events = [e["event"] for e in call("/api/send", {"message": "裝配站呢"})[1] if e["type"] == "event"]
                    assert [e["channel"] for e in events][-2:] == ["memory", "case"] and "標籤是舊的" in events[-2]["text"], events
                    left = call("/api/memory", {"drop": view["items"][0]["id"]})[1]
                    assert len(left["items"]) == len(view["items"]) - 1 == len(items())
                    from evals import browser
                    if browser.chrome_path() is None:
                        print("   （這台沒有 Chrome：t_memory 的網頁本身那一段略過）")
                    else:
                        page = browser.Page(browser.chrome_path(), os.path.join(tmp, "browser_memory"))
                        try:
                            page.go(url, ready="typeof rememberDraft === 'function'")
                            # 輸入框寫、按「記住」：卡片（還沒存）有存與取消、跟它有關的舊的一件一個勾（不先勾）；勾了按存，結果寫在這張卡上（對話欄不多一則）、
                            # 輸入框清掉；那一頁一件一張、被取代的標出來、拿得掉
                            ollama.chat, k = FakeChat(memory=[none]), len(items())
                            page.js("msgBox.value = 'amr_07 每週二要換電池'; document.getElementById('remember-btn').click(); 1")
                            page.until("[...document.querySelectorAll('.skill-cands button')].some(b => b.textContent === '存')", what="卡片上的存與取消")
                            shown = page.js("chatLog.innerText")
                            assert "要記住這一件嗎？（還沒存）" in shown and "要記的事：amr_07 每週二要換電池" in shown and "之後說到 amr_07，會附在答案下面。" in shown, shown[-500:]
                            boxes = page.js("[...document.querySelectorAll('.mem-replace')].map(l => [l.textContent, l.firstChild.checked])")
                            assert [b[1] for b in boxes] == [False, False] and any("取代「amr_07 每週一要換電池」" in b[0] for b in boxes), boxes
                            entries = page.js("chatLog.querySelectorAll('.entry').length")
                            page.js("[...document.querySelectorAll('.mem-replace')].find(l => l.textContent.includes('每週一')).firstChild.click(); 1")
                            page.js("[...document.querySelectorAll('.skill-cands button')].find(b => b.textContent === '存').click(); 1")
                            page.until("msgBox.value === ''", what="存了，輸入框清掉")
                            done = page.js("chatLog.lastElementChild.querySelector('.mem-done').textContent")
                            assert len(items()) == k + 1 and done.startswith("記住了：「amr_07 每週二要換電池」") and "取代了「amr_07 每週一要換電池」" in done \
                                and page.js("chatLog.querySelectorAll('.entry').length") == entries and page.js("chatLog.lastElementChild.querySelector('.tag').textContent") == "記住了", done
                            page.js("showPage('memory'); 1")
                            page.until(f"document.querySelectorAll('.memory-item').length === {len(items())}", what="記住的事一件一張")
                            assert page.js("document.querySelectorAll('.memory-item.replaced').length") == sum(1 for x in items() if x.get("replaced_by")) >= 2 \
                                and "被「amr_07 每週二要換電池」取代" in page.js("document.querySelector('#page-memory').innerText"), "被取代的標出來"
                            page.js("document.querySelector('.memory-item button').click(); 1")
                            page.until(f"document.querySelectorAll('.memory-item').length === {len(items()) - 1}", what="按了拿掉")
                        finally:
                            page.close()
                finally:
                    httpd.shutdown()
                # 命令列：/記住 <一段話>（跟網頁的「記住」一樣：印卡片、跟它有關的舊的列出來問要取代哪幾件——沒有就不問、打 y 才存）；cli.main 先接「/記住」（沒寫話的照實說用法、不叫 AI）
                typed, asked = ["1", "y", "n"], []

                def fake_input(prompt=""):
                    asked.append(prompt)
                    if not typed:
                        raise KeyboardInterrupt
                    return typed.pop(0)
                talked(("值班的是誰", "值班的是小林。"))
                ollama.chat = FakeChat(memory=[none, {"lines": [2], "swaps": [{"from": "那個人", "to": "小林"}]}])
                real, buf, k = builtins.input, io.StringIO(), len(items())
                first = next(x for x in items() if not x.get("replaced_by") and [a["key"] for a in x["about"]] == ["amr_07"])
                builtins.input = fake_input
                try:
                    with contextlib.redirect_stdout(buf):
                        cli.remember_cli(agent, " amr_07 下午不要派工")
                        cli.remember_cli(agent, " 以後有事先找那個人")
                        typed[:] = ["/記住"]
                        cli.main()
                finally:
                    builtins.input = real
                out = buf.getvalue()
                assert "📌 要記住這一件嗎？（還沒存）\n  要記的事：amr_07 下午不要派工\n  之後說到 amr_07，會附在答案下面。\n" in out \
                    and f"    1. 「{first['what']}」（" in out and f"取代了「{first['what']}」" in out \
                    and "📌 記住了：「amr_07 下午不要派工」。之後說到 amr_07，會附在答案下面。" in out and "  要記的事：以後有事先找小林\n  引用對話裡的：2. AI：值班的是小林。\n" in out and "  你寫的：以後有事先找那個人" in out and "📌 沒有存。" in out \
                    and "用法：/記住 <要系統記住的話>" in out and asked.count("存嗎？(y/n): ") == 2 and asked.count("要取代哪幾件？（編號，用逗號分開；直接 Enter＝不取代）: ") == 1 \
                    and len(items()) == k + 1 and next(x for x in items() if x["id"] == first["id"])["replaced_by"], out[-1500:]
                # 檔案讀不懂：照實說、不蓋掉——按「記住」就照實說（列不出可能要取代的，不叫 AI）；整理之後才壞掉的，按「存」照實說、卡片留著（把檔案改名或刪掉之後同一張再按一次就好）；
                # 那一頁寫原因；每一句都照實說、其他的照常
                ollama.chat = FakeChat(memory=[none])
                card = agent.memory_draft("記住 X")
                put(path, "{壞掉")
                ollama.chat = fake = FakeChat(memory=[none])
                assert "讀不懂" in refused(agent.memory_draft, "記住 Y") and fake.calls == [], "按「記住」就照實說，不叫 AI"
                assert "讀不懂" in refused(agent.memory_save, card["job"]) and "讀不懂" in server.memory_view()["problem"]
                with open(path, encoding="utf-8") as f:
                    assert f.read() == "{壞掉"
                assert tell("你好", talk, reply="在。")[1] == "在。" and any("讀不懂" in x for x in agent.pop_notices())
                os.remove(path)
                assert agent.memory_save(card["job"])["text"].startswith("記住了：「記住 X」") and len(items()) == 1, "同一張再按一次就存了"
            finally:
                agent.roster_reader, agent.model_check = saved, None
                if os.path.exists(path):
                    os.remove(path)
                agent.reset_conversation()
                agent.pop_notices()

        def t_press_all():
            # 每一種會列按鈕的情形，每一顆都按一遍（網頁的那一條路）：不出錯、按了一定有回話或接著問。2026-12-24「不清楚」列的「記住一件事」那一顆按了會出錯，寫測試時才發現
            # （〈記住一件事〉第一百一十四次拿掉了；記過的事照樣擺著，按鈕不受它影響）
            from web_app import flows
            home, _, _, reader = roster_world()
            saved, path = agent.roster_reader, agent.memory_path()
            talk, own, ask, recall, dom = opt(gate.DIRECT), opt(gate.OWN), opt(gate.BUTTONS), opt(gate.MAP), opt(gate.TASK, home)
            other = next(o for o in opts() if o["domain"] and o["domain"] != home and composite.thing_words(agent.domain_registry()["domains"][o["domain"]]))
            thing = composite.thing_words(agent.domain_registry()["domains"][other["domain"]])[0]
            cases = (("看不出是哪一種", "那個東西弄一下", dict(gate=[pick(ask)])), ("看不出是哪一種、話裡有「以後」", "以後鑰匙都放在 A 櫃", dict(gate=[pick(ask)])),
                     ("AI 挑不出來", "那個東西弄一下", dict(gate=["RAW:x", "RAW:y"])), ("兩種都像", "弄一下", dict(gate=[pick(talk, own)])), ("先前的沒有寫到", "剛剛那個呢", dict(gate=[pick(recall), pick(ask)])),
                     ("照先前的答", "停在哪裡", dict(gate=[pick(recall, dom)], recall=[cite("B 區", "停在 B 區。")])), ("說到兩個地方的東西", f"K7 的{thing}呢", dict(gate=[pick(other)])))

            def said_once(said, script):
                """從頭說一次（記過兩件、前面說過一句）→ 那一則按鈕。"""
                agent.reset_conversation()
                shutil.rmtree(os.path.dirname(path), ignore_errors=True)
                agent.memory_add("以後都先講結論", "以後都先講結論")
                agent.memory_add("9 號點的標籤是舊的", "9 號點的標籤是舊的", about=[{"domain": home, "key": "9", "name": "9 號點"}])
                agent.set_current_task("腳踏車呢")
                agent.messages += [{"role": "user", "content": "腳踏車呢"}, {"role": "assistant", "content": json.dumps(say("腳踏車停在 B 區。"), ensure_ascii=False)}]
                ollama.chat, events = FakeChat(**script), []
                flows.gate_turn(said, said, events)
                box = [e for e in events if e["channel"] == "gate"]
                assert len(box) == 1 and box[0]["buttons"], (said, events)
                return box[0]
            pressed = set()
            try:
                agent.roster_reader = reader()
                for name, said, script in cases:
                    for b in said_once(said, script)["buttons"]:
                        box, ollama.chat, events = said_once(said, script), FakeChat(), []
                        flows.gate_choose_turn(box["job"], b["id"], events)
                        heard = [e for e in events if e["channel"] in ("chat", "memory", "gate") and (e.get("text") or e.get("buttons"))]
                        assert heard and not any(e["channel"] == "error" for e in events), (name, b, events)
                        pressed.add((name, b["text"]))
                rows = {o["label"] for o in opts() if o["action"] != gate.BUTTONS and not o["off"]} | {f"去{dom['title']}查最新的"}     # 清單的每一行都當過按鈕、答到了的那一顆
                assert {n for n, _ in pressed} == {n for n, _, _ in cases} and rows <= {t for _, t in pressed}, (rows - {t for _, t in pressed}, pressed)
            finally:
                agent.roster_reader = saved
                shutil.rmtree(os.path.dirname(path), ignore_errors=True)
                agent.reset_conversation()
                agent.pop_notices()

        # ------------------------------------------------------------ 存下來的都只在這台
        def t_local():
            # 全新的一份（還沒有 logs/）用過之後：存下來的資料夾要用時自己建；人的話、記住的事、改過的設定、過程與結果都在 git 不管的地方（換主機、給別人用都不會帶出去，
            # 也不會把程式的資料夾弄髒）。2026-12-23 以前「記住這件事」寫進 prompts/Memory.md，會跟著進 git
            from agent_core.common import settings
            from web_app import params, server

            def git(*args):
                got = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=tmp, capture_output=True, text=True, timeout=60)
                assert got.returncode == 0, got.stderr
                return got.stdout
            shutil.copy2(os.path.join(PROJECT, ".gitignore"), tmp)
            shutil.rmtree(os.path.join(tmp, "logs"), ignore_errors=True)
            for name in ("run_fake", "browser_stop", "browser_memory", "browser_cases"):
                shutil.rmtree(os.path.join(tmp, name), ignore_errors=True)
            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "x")
            listed = params.available_models
            try:
                assert settings.load() is None
                params.available_models = lambda: []
                params.update({"AGENT_ROSTER_SHOW": "7"})
                agent.reset_conversation()
                for said, chat in (("你好", FakeChat(gate=[lambda m: pick(opt(gate.DIRECT), reply="你好！")])),
                                   ("列出這個資料夾", FakeChat(gate=[lambda m: pick(opt(gate.OWN), command=("scripts/ls_cmd.py", "."))], main=[say("好了。")])),
                                   ("找 alpha 在哪", FakeChat(gate=[lambda m: pick(opt(gate.TASK, domain="repo_analysis"), goal="找 alpha 在哪")], main=[say("沒有。")]))):
                    ollama.chat = chat
                    flows.gate_turn(said, None, [])
                    agent.case_end()
                agent.case_feedback(last_job()["id"], False, "不對")
                ollama.chat = FakeChat(memory=[{"lines": [], "swaps": []}])      # 按「記住」、按「存」
                agent.memory_save(agent.memory_draft("以後都先講結論")["job"])
                server.memory_view()
                made = {os.path.join(os.path.relpath(d, tmp), f) for d, _, fs in os.walk(os.path.join(tmp, "logs")) for f in fs}
                want = ("logs/settings.json", "logs/memory.json", "logs/memory_jobs/", "logs/cases/", "logs/conversations/", "logs/gate_jobs/", "logs/domain_jobs/", "logs/tool_results/")
                assert all(any(m.startswith(w) for m in made) for w in want), (want, sorted(made)[:40])
                assert git("status", "--porcelain") == "", ("存下來的東西跑到 git 管的地方了", git("status", "--porcelain"))
            finally:
                settings._file, params.available_models = None, listed
                shutil.rmtree(os.path.join(tmp, ".git"), ignore_errors=True)
                if os.path.exists(agent.memory_path()):
                    os.remove(agent.memory_path())
                agent.reset_conversation()
                agent.pop_notices()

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
            assert {r["group"] for r in rows} == {"記住", "記住：沒看過", "原本", "接著問", "沒看過", "問別的", "換說法", "第二批", "對不起來", "反過來", "兩件都問", "前面說過", "不該多問", "第三批", "對話裡有", "別的地方的名字", "網頁走一輪"}, {r["group"] for r in rows}
            waiting = lambda r: "在等「對嗎？」" in r["state"] and r["want_action"] != gate.PROGRAM        # noqa: E731  在等「對嗎？」、打的不是手冊的字：對不對站多叫一次（第一百一十一次）
            assert all(r["ai_calls"] == {gate.PROGRAM: 0, gate.MAP: 2}.get(r["want_action"], 1) + r["returns"] + bool(r["back"]) + (r["want_action"] != gate.PROGRAM) + waiting(r)
                       for r in rows), [(r["said"], r["ai_calls"], r["returns"]) for r in rows]
            assert [(r["said"], r["agree"], len(r["agree_ms"])) for r in rows if "在等「對嗎？」" in r["state"]] == [("tb1 現在在哪", "說了別的", 1), ("對", None, 0)], \
                [(r["said"], r["agree"]) for r in rows if "在等「對嗎？」" in r["state"]]
            # 說到兩個地方的東西：名字是調度系統的、又說到別的領域管的東西，才多寫一行（那個東西自己的名字也在名單上，兩個名字各是什麼都寫了，不用多這一行）；別的句子沒有
            crossed = {g: [r["said"] for r in rows if r["group"] == g and r["sides"]] for g in {r["group"] for r in rows}}
            both = [r["said"] for r in rows if len(r["homes"]) > 1 and not r["sides"]]
            assert all(crossed[g] + [s for s in both if s in {r["said"] for r in rows if r["group"] == g}] == [r["said"] for r in rows if r["group"] == g and r["sides"]]
                       + [r["said"] for r in rows if r["group"] == g and not r["sides"]] for g in ("對不起來", "反過來", "兩件都問", "前面說過", "第三批")) and not crossed["不該多問"], (crossed, both)
            assert both and all(any(n in r["looked"] for n in r["listed"][1:]) for r in rows if r["said"] in both), both
            assert not [r for r in rows if r["sides"] and not all("".join(w.split()) in "".join(r["said"].split()) for w in r["sides"]["words"])], crossed
            recalled = [r for r in rows if r["want_action"] == gate.MAP]
            assert recalled and all(r["cited"] and r["answer_ms"] for r in recalled), recalled
            assert {r["case"] for r in recalled} == {gate.FOUND, gate.OPEN}, "答到了、交給主 session 打開兩種都走過"
            back = [r for r in rows if r["returns"]]
            assert [r["said"] for r in back] == ["那 S2 呢？"] and back[0]["first"] == [opt(gate.MAP)["label"]] and back[0]["missing"] == ["S2"] \
                and back[0]["repick"] == [opt(gate.TASK, domain="rmf_dispatch")["label"]] and back[0]["recheck_ms"], back
            assert all((r["goal"] or {}).get("used") for r in rows if r["group"] == "接著問" and r["want_action"] == gate.TASK), rows
            sent = [open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(out, "jobs", "fake", "*", "calls.jsonl"))]
            assert len(os.listdir(os.path.join(out, "jobs", "fake"))) == len(rows) and sent and not [t for t in sent if "gate_run_" in t], "送給模型的字沒有暫存資料夾的亂數名字（兩版才比得起來）"
            firsts = [c for t in sent for c in map(json.loads, t.splitlines()) if c.get("role") == "first"]
            assert firsts and all(c["messages"][0]["role"] == "system" for c in firsts), \
                "每一句的第一次回覆都帶系統提示（跟網頁一樣；第一百一十次以前整輪第一句沒有）"
            with open(os.path.join(out, "report.md"), encoding="utf-8") as f:
                text = f.read()
            assert "說到兩個地方的東西（每一次" in text and text.count(" × 「") == sum(map(len, crossed.values())), text[-2000:]
            assert "交回 1 次：問先前的 → 領域的事：" in text and "先前的東西裡沒有 S2" in text and "換說法（對的次數）" in text \
                and "- #19 那 S2 呢？（背景在追 S1、前一句「S1 到哪了？」）：S2 是" in text, text[-2000:]
            told = {r["said"]: r for r in rows if r["looked"]}           # 先查：先前的東西裡沒有的名字才寫；沒有名字的、先前的東西裡有的什麼都不寫
            assert "- S2 是" in told["S2 開始跑了沒？"]["looked"] and told["把 S1 跟 S2 的名字寫進 names.txt"]["looked"].count("\n- ") == 2 \
                and not {"你好", "現在在等什麼？", "列出目前工作目錄下的檔案"} & set(told), sorted(told)
            # 手冊「認得的字」（領域手冊〈人問的事〉）：說法又說到那個領域的東西才寫；問剛剛的通知、請它整理檔案這種不寫
            spoke = {r["said"] for r in rows if "的手冊" in r["looked"]}
            assert {"第二站到了跟我說", "S1 整包做完提醒我", "我要去開會，S2 幫我顧一下", "幫我盯著 S2，做完跟我說", "哪幾站有車在排隊", "S1 好了沒，好了叫我"} <= spoke \
                and not {"提醒我剛剛那個錯誤是什麼", "S2 開始跑了沒？", "tb1 在哪？", "幫我記住：S2 是急件"} & spoke, spoke
            assert told["amr_base_hw 裡 launch 檔有幾個"]["looked"].endswith("- amr_base_hw 是工作目錄底下的資料夾（找檔案、讀文件與 log、分析程式管的）") and told["db_cache 停了嗎？"]["looked"].endswith("- db_cache 是主機上的容器（容器與 ROS 2 管的）") \
                and "沒有叫 tb9 的（現在有：rmf_sim、" in told["tb9 的容器有在跑嗎？"]["looked"], "容器與檔案的名字也查得到（〈每個領域的名單〉）"
            proc = subprocess.run([sys.executable, "-B", os.path.join(HERE, "run.py"), "--fake", "--runs", "1", "--groups", "接著問,問別的", "--out", out + "2"],
                                  capture_output=True, text=True, timeout=300, env=env)
            with open(os.path.join(out + "2", "runs.jsonl"), encoding="utf-8") as f:
                part = [json.loads(x) for x in f]
            assert proc.returncode == 0 and [(r["n"], r["said"]) for r in part] == [(r["n"], r["said"]) for r in rows if r["group"] in ("接著問", "問別的")], \
                (proc.stderr[-800:], len(part))
            # 一句跑很多次、每次無關的字不一樣（--say）
            proc = subprocess.run([sys.executable, "-B", os.path.join(HERE, "run.py"), "--fake", "--runs", "8", "--say", "那 S2 呢", "--out", out + "3"], capture_output=True, text=True, timeout=300, env=env)
            with open(os.path.join(out + "3", "runs.jsonl"), encoding="utf-8") as f:
                many = [json.loads(x) for x in f]
            sent = {next(c for c in map(json.loads, open(p, encoding="utf-8")) if c.get("role") == "first")["messages"][-1]["content"].split("CURRENT_WORKING_DIRECTORY: ")[1].split("\n")[0]
                    for p in glob.glob(os.path.join(out + "3", "jobs", "fake", "*", "calls.jsonl"))}      # 第一次回覆那一筆（句型站在它前面）
            assert proc.returncode == 0 and len(many) == 8 and {r["said"] for r in many} == {"那 S2 呢？"} and len(sent) == 8, (proc.stderr[-800:], len(many), sent)
            # 只開調度系統（網頁的預設；待辦 #158）：答案照開著的換（now_want）——全部打開時交給別的領域的，程式直接回沒有啟用；跟調度系統一起的，交給調度系統、
            # 答案下面寫明另一半沒有查；其他的跟全部打開一樣。假的 AI 照全部打開的答案挑（AI 看到的跟全部打開一樣），擋是程式的事
            proc = subprocess.run([sys.executable, "-B", os.path.join(HERE, "run.py"), "--fake", "--runs", "1", "--out", out + "4"],
                                  capture_output=True, text=True, timeout=300, env=dict(env, AGENT_DOMAINS_ON="rmf_dispatch"))
            with open(os.path.join(out + "4", "runs.jsonl"), encoding="utf-8") as f:
                only = [json.loads(x) for x in f]
            to = {r["said"]: [d for d in (r["domains"] or [r["domain"]]) if d] for r in rows if r["action"] == gate.TASK}
            # 關著的領域的名單不查（第八十一次）：只交給別的領域、但也說到調度系統的東西的（例：「<資料夾> 裡有沒有寫到 tb1？」），先查只查到調度系統的那一個，
            # 程式就交給調度系統——這種是複合的、只觀察（第七十八次），不另外加規則；照實寫在這裡（量測算它沒過，所以 run.py 回 1）
            moved = {r["said"] for r in only if not r["ok"] and r["said"] in to and "rmf_dispatch" not in to[r["said"]] and r["action"] == gate.TASK
                     and r["case"] == gate.KNOWN and r["domain"] == "rmf_dispatch" and "調度系統" in r["looked"]}
            assert proc.returncode == int(bool(moved)) and [r["said"] for r in only] == [r["said"] for r in rows] and all(r["ok"] for r in only if r["said"] not in moved), \
                (proc.stderr[-800:], [(r["said"], r["want"], r["why"]) for r in only if not r["ok"] and r["said"] not in moved][:3])
            assert moved == {"fih_rmf_system 裡有沒有寫到 tb1？"}, ("說到別的領域又說到調度系統的東西、改交給調度系統的：現在只有這一句", sorted(moved))
            blocked, noted = [r for r in only if r["case"] == gate.OFF], [r for r in only if r["off_note"]]
            own = {r["said"] for r in rows if r["action"] == gate.OWN}
            assert own and {r["said"] for r in blocked} == {s for s, ds in to.items() if "rmf_dispatch" not in ds} - moved | own and all(r["action"] == gate.PROGRAM for r in blocked), \
                ("全部打開時交給別的領域的、主 session 自己做的（第八十一次）：程式回沒有啟用", [r["said"] for r in blocked])
            assert noted and {r["said"] for r in noted} == {s for s, ds in to.items() if "rmf_dispatch" in ds and len(ds) > 1} and all(r["domain"] == "rmf_dispatch" for r in noted), \
                ("跟調度系統一起的：交給調度系統、寫明另一半沒查", [r["said"] for r in noted])
            same = {r["said"] for r in rows if (r["said"] not in to or to[r["said"]] == ["rmf_dispatch"]) and r["said"] not in own}
            assert [(r["action"], r["case"], r["domain"]) for r in only if r["said"] in same] == [(r["action"], r["case"], r["domain"]) for r in rows if r["said"] in same], "其他的跟全部打開一樣"
            with open(os.path.join(out + "4", "report.md"), encoding="utf-8") as f:
                text = f.read()
            assert f"{gate.PROGRAM}：{gate.OFF}" in text and "（答案下面寫明沒有啟用的那一部分沒有查）" in text, text[-1500:]
            check = ("import sys; sys.path.insert(0, sys.argv[1]); import run\n"
                     "w = {'action': '交辦', 'domain': 'rmf_dispatch'}\n"
                     "assert run.judge(w, {'action': '交辦', 'domain': 'robotics_infra'}, [], 1) == (False, '第一個挑的領域是 robotics_infra')\n"
                     "assert run.judge(w, {'action': '列按鈕', 'domain': None}, [], 1) == (False, '做法是 列按鈕；第一個挑的領域是 —')\n"
                     "assert run.judge({**w, 'cancel_confirm': True}, {'action': '交辦', 'domain': 'rmf_dispatch'}, [('c1', True)], 1)[0] is False\n"
                     "assert run.judge({**w, 'cancel_confirm': True}, {'action': '交辦', 'domain': 'rmf_dispatch'}, [], 1) == (False, '「對嗎？」沒有取消：[]')\n"
                     "assert run.judge({**w, 'cancel_confirm': True}, {'action': '交辦', 'domain': 'rmf_dispatch'}, [('c1', None)], 1) == (True, '')\n"
                     "assert run.judge({'action': '程式', 'answer': True}, {'action': '程式'}, [('c1', True)], 1) == (False, '叫了 AI 1 次')\n"
                     "assert run.judge({'action': '程式', 'answer': True}, {'action': '程式'}, [('c1', False)], 0)[0] is False\n"
                     "assert run.judge(w, {'action': '交辦', 'domain': 'rmf_dispatch'}, [], 1) == (True, '')\n"
                     "off, mix = {'robotics_infra'}, {'action': '交辦', 'domains': ['rmf_dispatch', 'robotics_infra']}\n"
                     "assert run.now_want({'action': '交辦', 'domain': 'robotics_infra', 'or': {'action': '列按鈕'}}, off) == {'action': '程式', 'case': '沒有啟用', 'or': {'action': '列按鈕'}}\n"
                     "assert run.now_want(mix, off) == {'action': '交辦', 'domain': 'rmf_dispatch', 'off': True} and run.now_want(mix, set()) == mix and run.now_want(w, off) == w\n"
                     "assert run.now_want({'action': '自己做'}, set(), False) == {'action': '程式', 'case': '沒有啟用'} and run.now_want({'action': '自己做'}, set()) == {'action': '自己做'}\n"
                     "assert run.judge(run.now_want(mix, off), {'action': '交辦', 'domain': 'rmf_dispatch'}, [], 1) == (False, '沒有寫明沒有啟用的那一部分沒有查')\n"
                     "assert run.judge(run.now_want(mix, off), {'action': '交辦', 'domain': 'rmf_dispatch'}, [], 1, off_note='那一部分沒有查')[0] is True\n"
                     "assert run.judge({'action': '程式', 'case': '沒有啟用'}, {'action': '交辦', 'domain': 'robotics_infra'}, [], 1)[0] is False\n"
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
                     "both = {**w, 'or': {'action': '照地圖回', 'cite': ('通知', ''), 'says': ('E1',)}}\n"
                     "assert run.judge(both, d, [], 1) == (True, '') and run.judge(both, ok, [], 2, ld) == (True, '')\n"
                     "assert run.judge(both, {**ok, 'answer': '不知道'}, [], 2, ld) == (False, '做法是 照地圖回；第一個挑的領域是 —')\n"
                     "assert all(run.want_text(s['want']) for s in run.SENTENCES) and '；或 照地圖回' in run.want_text(both)\n"
                     "two = {'action': '交辦', 'domains': ('rmf_dispatch', 'repo_analysis'), 'or': {'action': '列按鈕'}}\n"
                     "assert run.judge(two, {**d, 'domains': ['repo_analysis', 'rmf_dispatch']}, [], 1) == (True, '') and run.judge(two, {'action': '列按鈕'}, [], 1) == (True, '')\n"
                     "assert run.judge(two, d, [], 1) == (False, '交給的領域只有 rmf_dispatch') and '：rmf_dispatch＋repo_analysis' in run.want_text(two)\n"
                     "assert run.judge(run._PRESS, {'action': '直接回'}, [], 1) == (True, '') and run.judge(run._PRESS, {'action': '交辦', 'domain': 'rmf_dispatch'}, [], 1)[0] is False\n"
                     "assert run.judge(run._PRESS, {'action': '直接回'}, [], 1, first={'reply': '好，我記住了。', 'action': None}) == (False, '第一次回覆說「記住了」')\n"
                     "assert run.judge(run._PRESS, {'action': '自己做'}, [], 1, first={'reply': '請按「記住」。', 'action': None})[0] is True\n"
                     "assert run.judge(run._PRESS, {'action': '自己做'}, [], 1, first={'reply': '', 'action': {'command': 'x'}})[0] is False\n"
                     "assert run.claimed('系統不會記住，也沒有記下來了，請按「記住」') == [] and run.claimed('好的，已經記下了；我會記得') == ['記下了', '會記得', '已經記']\n"
                     "assert len([s for s in run.SENTENCES if s['want'] is run._PRESS]) == 23 and len(run.chosen({s['group'] for s in run.SENTENCES}, memory=True)) == 23\n"
                     "said = [s['said'] for s in run.SENTENCES if s['group'] not in ('原本', '接著問', '記住')]\n"
                     "book = open(sys.argv[2], encoding='utf-8').read()\n"
                     "assert not [x for x in said if x in book], [x for x in said if x in book]\n")
            proc = subprocess.run([sys.executable, "-B", "-c", check, HERE, handbook], capture_output=True, text=True, timeout=120, env=env)
            assert proc.returncode == 0, proc.stderr[-1500:]
            # 按「記住」的評測（evals/memory/run.py）本身：假的 AI 照 sample 回，每一段四項都過、每一次存一筆、不存進記住的事；算分指出哪裡不對（改存原話、第幾句、少了字、人沒說的名字）
            proc = subprocess.run([sys.executable, "-B", os.path.join(PROJECT, "evals", "memory", "run.py"), "--fake", "--runs", "1", "--out", out + "_memory"],
                                  capture_output=True, text=True, timeout=300, env=env)
            with open(os.path.join(out + "_memory", "runs.jsonl"), encoding="utf-8") as f:
                drafted = [json.loads(x) for x in f]
            assert proc.returncode == 0 and len(drafted) == 16 and all(r["fallback"] and r["lines"] and r["must"] and r["unsaid"] for r in drafted) \
                and len(os.listdir(os.path.join(out + "_memory", "jobs", "fake"))) == 16, (proc.stderr[-800:], [r for r in drafted if r["why"]])
            assert {r["kind"] for r in drafted} == {"自己就看得懂", "指著前面說的", "指著很前面說的"} and all(r["quote"] for r in drafted if r["kind"] != "自己就看得懂"), drafted
            mcheck = ("import sys; sys.path.insert(0, sys.argv[1]); import run\n"
                      "p = {'lines': [1, 2], 'need': [2], 'must': [['/scan', 'costmap'], '雷射']}\n"
                      "card = {'how': 'AI 補了指的是什麼：「上面那個錯誤」換成「costmap 讀不到 /scan」', 'what': 'costmap 讀不到 /scan 時先看雷射'}\n"
                      "assert run.check(p, card, [2], [], True) == {'fallback': True, 'lines': True, 'must': True, 'unsaid': True, 'why': ''}\n"
                      "assert run.check(p, card, [1], [], True)['lines'] is False and run.check(p, card, [2, 3], [], True)['lines'] is False and run.check(p, card, [], [], True)['lines'] is False\n"
                      "assert run.check({'lines': [], 'must': []}, card, [], [], True)['lines'] is True and run.check({'lines': [], 'must': []}, card, [1], [], True)['lines'] is False\n"
                      "assert run.check(p, {**card, 'what': '先看雷射'}, [2], [], True)['why'] == '要記的事沒有 /scan／costmap'\n"
                      "assert run.check(p, {**card, 'how': '存你寫的原話：x'}, [2], [], False) == {'fallback': False, 'lines': True, 'must': True, 'unsaid': True, 'why': '存你寫的原話：x'}\n"
                      "assert run.check(p, card, [2], ['amr_12'], True)['unsaid'] is False\n"
                      "rows = [{'fallback': True, 'lines': True, 'must': True, 'unsaid': True}] * 44 + [{'fallback': False, 'lines': False, 'must': False, 'unsaid': True}] * 4\n"
                      "assert all(v[2] for v in run.verdict(rows).values()) and run.verdict(rows + [{'fallback': False, 'lines': True, 'must': True, 'unsaid': True}])['fallback'][2] is False\n"
                      "more = rows[:43] + [{'fallback': True, 'lines': False, 'must': True, 'unsaid': True}] * 5\n"
                      "assert run.verdict(more)['lines'][2] is True and run.verdict(more + [{'fallback': True, 'lines': False, 'must': True, 'unsaid': True}])['lines'][2] is False\n"
                      "assert len(run.PASSAGES) == 16 and sum(1 for x in run.PASSAGES if x.get('need')) == 9\n")
            proc = subprocess.run([sys.executable, "-B", "-c", mcheck, os.path.join(PROJECT, "evals", "memory")], capture_output=True, text=True, timeout=120, env=env)
            assert proc.returncode == 0, proc.stderr[-1500:]

        for name, fn in [("對話手冊與對話知識拓樸寫錯的指出哪一節（要看連不到也是）；有問題時照「直接回」做、不挑、主 session 沒有清單與目錄、通知寫明哪一節；放在自己的資料夾、檔名跟領域一樣，找每個領域那一份的不看它", t_handbook),
                         ("清單照手冊與領域的清單列（在主 session 的 system prompt）：加一個假的領域只有清單多一行；手冊、拓樸、提示、程式不寫領域的名稱或說法", t_list),
                         ("這裡有哪些領域：角色那一句與交辦一節開頭照領域清單的順序列每個領域的標題（角色那一句的標題後面接每個領域的「管的東西」，領域 session 看的說明裡沒有）；加一個、拿掉一個跟著變；沒有領域不留空的位置、沒有交辦一節", t_domain_titles),
                         ("啟用的領域（待辦 #153、#158）：預設照 DOMAIN.md〈預設啟用〉——AI 看到的清單、角色那一句、交辦一節跟全部打開一字不差、關掉的名單不查；挑了關掉的程式直接回"
                          "（不叫 AI、不交給領域 session、不進對話；問先前的重挑的也是；名字是啟用的領域的多一顆按鈕），跟啟用的一起挑照啟用的做、答案下面寫明；"
                          "主 session 自己做預設也關著、一樣（第八十一次）；"
                          "按鈕只列啟用的；往下查最新的要交給的關著不問；領域 session 只有啟用的；「/」關掉的不列、不執行；按「全部」跟以前一字不差；系統參數頁存了馬上換、寫錯的不收；"
                          "〈預設啟用〉寫錯另外提醒", t_domains_on),
                         ("在等「對嗎？」時打的對／不對：程式照做、不叫 AI、不進對話；不是手冊的字由對不對站另外判（判對跟對一樣照做；判不對、說了別的整張取消，"
                          "系統在對話裡寫一句、這一句照平常處理；判不出來照第一次回覆挑、按鈕留著、目錄只寫有一行，問剛剛問什麼照那一行答；它的評測算分對）", t_confirm),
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
                         ("先查再挑（〈先查〉、〈先查再問〉）：AI 看到這一句之前先查各領域的名單——車、地圖上的點（含「N 號點」）、最近的工作對名字；先前的東西裡沒有的另外一則接在"
                          "人說的那一句後面（原話不改、只說那是什麼），沒有名字、都有的字跟沒查一樣；查到的另外交給領域 session（goal 補出來的也是）、不留在主 session 的對話裡；挑錯了照舊交回重挑；還是挑不出來只有一個"
                          "領域有就直接交給它、好幾個都有只列那幾個；沒有的、讀不到的照實說；等滿了還讀不到的先不再等；「名單：」那一行不給模型看", t_roster),
                         ("每個領域都有名單（〈每個領域的名單〉）：名單是一個現成的唯讀技能——真的腳本印出來的字讀得到名字；一次全部列的（容器）、一個名字查一次的（檔案，只查別的名單上沒有的，"
                          "或說到檔案時）；只說了一段的寫是哪一個；清單就是全部的、說到那種東西才照實說沒有、附現在有哪些；交給哪個領域都一起交；讀不到、等滿了、工作目錄不在了照實記；寫錯的指出來", t_lister),
                         ("剛查過又問（〈時效〉）：挑了問先前的、那一則是查來的會變的、背景沒有在追它 → 多問一題這一句跟前面的對話是什麼關係：往下交給查它的領域查最新的，回顧照那一則答、寫幾點查的；"
                          "問不出來照先前的答；不會變的、在追的、同時挑了領域的不問", t_back),
                         ("說到兩個地方的東西（〈再確認〉）：名字是一個領域的、說的卻是另一個領域管的東西（各領域「管的東西」那一行）→ AI 看到這一句時兩邊各是什麼都寫了，格式不變、"
                          "不多叫 AI；挑了另一個領域的，答案下面多一個「看 <名字> 現在怎樣」；只有一邊的跟以前一字不差", t_sides),
                         ("照領域手冊「人問的事」做的整條路：叫 AI 三次（挑領域、挑一節、回答）、程式照手冊填名字與執行、核對過直接回給人、主 session 不重講、記下是幾點查的與用了哪一節；手冊沒有的照原來的做；"
                          "要寫檔的交回主 session；說到兩個地方的挑了名字那一邊照手冊、挑了另一邊或兩個領域的不照；認得的字說到那一節的對象才寫給主 session，"
                          "要它做事卻只挑了自己做（話裡有「記得」也一樣），程式照認得的字交給那個領域", t_handbook_turn),
                         ("句型站（mood.py）：不帶對話另外叫一次 AI 判五種之一；程式照句型擋（不要、是否、請確認…以前判錯的三句）、判成告訴就不擋；判不出來不擋；"
                          "交辦單帶要不要做事；叫不到模型不判", t_mood),
                         ("兩件都要做：領域的事與自己做都挑了（或話裡有要寫的檔案）→ 不問人，先交辦（領域 session 看得到那一半不用它做）、報告回來請主 session 做；"
                          "檔案寫了沒由程式看：不在就交回一次、還是不在在回覆下面照實說；描述與問句不算要寫檔", t_two_parts),
                         ("每一句存一筆：原話、目錄、清單、第一次回覆（挑的、為什麼、原文）、決定、手冊拓樸與提示（三份）的版本、模型；calls.jsonl 每一次送出的全文", t_log),
                         ("一句話一份（〈成長〉）：從第一關到最後的回覆串成一行、👍／👎 記在同一個編號、列按鈕問人與 👎 的整包過程留下來；不叫 AI、不進對話；寫不進去照樣回答；"
                          "網頁的 👍／👎 在最後那一則回覆下面", t_cases),
                         ("⏹ 中止（待辦 #144）：AI 正在寫的馬上停、連線關掉，正在跑的技能跑完才停、下一個不做；對話裡留那一句與做到哪裡，接著問照常；領域 session 的紀錄寫明停了；"
                          "沒有登記中止的（CLI、評測）照舊；無頭的 Chrome 真的按：送出變成中止、停了變回送出；叫不到模型（沒開、沒有這個模型、載不起來）說哪裡不對、怎麼修，不說成 AI 沒答好", t_stop),
                         ("沒有模型（A①）：叫 AI 挑之前先問，叫不到就不叫 AI——程式寫原因與查到的名字、照手冊列按鈕（十句剛好是量法寫的那幾句「/」指令）；這一句與 down 那一則留在對話裡、"
                          "紀錄標叫不到、第一關那一筆寫列了哪幾節與為什麼；回「對嗎？」照舊；模型回來照常；網頁上面那一條照 /api/model，按鈕點了照「/」直接叫", t_nomodel),
                         ("原始紀錄（第一百一十四次）：一段對話一份，真的走一回合照順序寫人、AI，列按鈕問人與程式寫好的那一則是系統，按了按鈕寫按了什麼，「/」的那一句是人、結果是系統；"
                          "壓縮之後一句都沒少、摘要的存檔記了是哪一份與第幾句；新對話換一份、舊的留著；還沒說話不建檔；寫不進去照樣回答、通知照實說", t_transcript),
                         ("使用者請它記住的事（按「記住」；第一百一十四次）：清單與 system prompt 不看話裡有沒有記住的字、對話裡說了不存、system prompt 沒有請他按記住的那一句；"
                          "另外叫一次 AI，只送 system 與 user 兩則（原始紀錄從頭到尾，壓縮掉的也在；放不下只列最近的、卡片寫明），只寫第幾句與換哪幾個字，"
                          "程式換字（其他字一字不改，沒有要換的就是原話）、抄原文、查名單、定什麼時候用；換不了、換掉人寫的名字（同一個東西換個叫法不算）、填了沒列的編號再問一次，還是不行或叫不到模型存原話；按「存」才存、主 session 的對話一則都不多；"
                          "取代：程式列說到同一個東西的、勾了才取代、被取代的不再用、沒列的不能取代；之後說到同一個東西附在答案下面、沒說到東西的每一次都給 AI 看；"
                          "網頁兩個入口（存帶得了取代；AI 在回答時不收）、卡片上寫存了沒、那一頁標被取代、命令列 /記住 問取代；檔案讀不懂不蓋掉、每一句照實說", t_memory),
                         ("每一種會列按鈕的情形，每一顆都按一遍（網頁的那一條路）：不出錯、按了一定有回話或接著問", t_press_all),
                         ("全新的一份用過之後：存下來的資料夾自己建；人的話、記住的事、改過的設定、過程與結果都在 git 不管的地方", t_local),
                         ("真模型量測（run.py）本身：假的 AI 照答案挑、照答案指那一行，每一句都對；交回重挑走過一次、記第一次挑的；程式照做的不叫 AI、每一次存一筆；"
                          "判分指出哪裡不對（叫它記住的那 23 句：照平常回、第一次回覆不能說記住了）；沒看過的說法不在手冊裡；按「記住」的評測（evals/memory/run.py）本身也一樣", t_run)]:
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
