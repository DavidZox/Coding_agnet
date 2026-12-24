"""領域 session（2026-11-23 框架，docs/框架討論紀錄.md）：主 session 交辦的任務（子目標、要回答的項目）在這裡做完，經過與結果交回主 session。
每一項附使用者的原話（主 session 抄、程式核對過；框架討論紀錄第 6 輪的 B）：第一則訊息、提煉的錨點與報告都帶著，項目的意思以原話為準。

一個迴圈，每一輪模型回一個 JSON，state 是三種之一，由程式核對、照它接著做（F4）：
1. **domains**（選領域，可以多個）：要在 DOMAIN.md 的清單裡。程式載入這些領域的技能清單交給它——領域的〈做法〉、有骨架的技能（說明、
   什麼時候用、參數）、單步的工具（技能索引的那一行與〈語法〉的參數寫法）、共用的工具。第一輪一定是這個；重選最多 DOMAIN_RESELECT_MAX 次。
2. **skill**（用一個技能）：只寫技能的名稱；程式接著給那個技能的參數表單，下一輪只填表單（_form_turn，schema 只有該填的欄位：
   schemas.domain_form_schema；表單的那一輪不算在回的輪數裡）。
   - 有骨架的技能（composite.py）：每個參數一欄（quote、value），原文要一字不改（F3），程式核對（composite.verify_param；原文＝問題、
     子目標、項目、前面每一步交給它的結果；開頭多抄了程式的標題「【子目標】」這種的，拿掉標題再核對；quote 抄了別段、值本身就在原文裡的也收；
     空的與預設值當成沒提到（路徑的預設值配的 quote 寫了別的名稱的照核對交回），工作目錄底下的絕對路徑換成相對的；範圍是 path 的技能的搜尋字
     原文裡沒有、要搜的範圍裡有的也收：_contract、_scope_hits）。沒過的只把那幾個參數交回重填
     一次，還是沒過就回到選技能，都不算一步；過了交給 composite.Runner 跑骨架與回退。缺參數、路徑有好幾個也交回它決定（附候選）。
   - 工具：表單只有 args（一行參數，照工具的〈語法〉寫，不是 JSON），程式照技能名稱找腳本執行（agent._run_tool_once：跟主對話同一條路——
     確認關卡、存檔 #編號、收據、狀態標記的同步）；只能用選的領域的工具與共用的工具（orchestrator.domain_gate 看 agent._sub_allowed）。
     args 整個是 JSON、照抄了〈語法〉的佔位符（<…>、[…]）、或可以不寫的部分填成「[]」的不執行，交回重填一次，還是一樣就回到選技能，
     都不算一步（_args_problem）。
   - 有骨架的技能跑完，程式照收據算的彙整（composite.Runner._totals：每個檔案的數量與總數）存成 #編號，接在技能的狀態後面（回報時可以當出處；
     彙整只有數量，出處寫它時核對連同那一步的其他結果一起看，_totals_sources）。
   - 結果太長就分段提煉（turn._content_for_context；錨點是子目標與項目，事實附 檔案:行號），短的照原文；每份結果附 #編號。
   - 跟之前某一步一模一樣的技能＋參數、執行時的狀態也一樣（工作目錄、目標容器與容器裡的目錄、ROS 2 工作區、數據：_state_now）的不執行
     （附那一步的結果）；最多 DOMAIN_STEPS_MAX 步。
   - 選的技能不在目前的清單、domains 寫了別的領域（選技能時一起改選）：照改選的規則換成那些領域、交新的清單，技能在新的清單裡就接著給表單。
3. **report**（回報）：answers 照項目一項一筆（answered／not_found、回答、出處），程式核對（answers.answer_problems：出處是這個 session 的
   結果、數字與名稱在出處裡、查不到的寫原因），沒過的交回修一次；整理成報告交回主 session（F6）。第一次回報裡還沒查清楚的地方（常數沒寫值、
   屬性鏈、自己寫了查不到、項目提到卻沒查過的名稱、引用的那一行）先由程式寫成問句、照項目分組交回（gaps.py；框架討論紀錄第 55 輪）；交回過的，
   下一次回報再看一次、只問新的（往下一層，最多看 DOMAIN_GAP_CHECKS_MAX 次；第 56 輪）。
   回報過、被交回之後用到上限或模型沒有回覆的，照最後一次回報收尾（_end）；還沒回報過就用到上限的，先交回一則請它照做到的回報（_cap_report：
   這一輪只能回報，照舊核對、不再交回；回覆不能用的照做到的收尾；框架討論紀錄第 19 步的 (A)）——模型有 cap_ask 這條限制的（config.MODEL_LIMITS）
   不請它回報，照做到的收尾、job 記 limit（硬限制第二輪）。
領域手冊「人問的事」（handbook.py；框架討論紀錄〈領域手冊〉第二部分）：第一關只挑了一個領域、那個領域的手冊有這一部分時，迴圈之前先照手冊做（_book）——
AI 從目錄挑每一項是哪一件事 → 程式照那一節做 → AI 用一兩句回答 → 程式核對、附系統查到的原文；手冊沒有、挑不出來的才進迴圈（AI 看到的字跟沒有手冊時一樣）。
確認關卡：會改狀態的工具停下來（need_user），主 session 轉問使用者，resume 接回同一步；拒絕就把 [DENIED] 交給它接著做；cancel 照做到的收尾。
使用者這一句話裡拒絕過的技能（這個 job 的步驟、同一回合之前的交辦：start 的 denied）再選、又是要問的寫法：不問、不執行，直接記成拒絕（_denied_again）。
回覆不是 JSON 或空的重問一次；寫到字串上限被截斷的不執行、重問一次。對話太長時，送給模型的那一份把舊的結果換成存檔編號（存著的對話不動）。
存檔：logs/domain_jobs/<編號>/——job.json（每一步：選的領域、技能、參數與原文、核對、結果的 #編號）、calls.jsonl（每次模型呼叫）、
events.jsonl（進度）、report.md。
"""
import json
import os
import re
import time

from skills_system.scripts import _results_common
from . import answers, composite, gaps, handbook, limits, prompt_files, skill_spec
from .config import (DOMAIN_GAP_CHECKS_MAX, DOMAIN_JOBS_DIRNAME, DOMAIN_JOBS_KEEP, DOMAIN_MODEL, DOMAIN_QUOTE_LINES, DOMAIN_RESELECT_MAX,
                     DOMAIN_STEPS_MAX, DOMAIN_SYNTAX_LINES, DOMAIN_TURNS_MAX, DOMAIN_UNREACHABLE_MARKS, GUARD_DENIED_TAG, HANDBOOK_SHOW_LINES, NUM_CTX, REPLY_ARGS_CHARS,
                     REPLY_THOUGHT_CHARS, TOKEN_THRESHOLD, TOOL_RESULT_TOKEN_THRESHOLD, TOOL_SUMMARY_DEFAULT)
from .jobstore import JobStore
from .protocol import CANNOT, no_answer, parse_answers, tool_result_message
from .schemas import DOMAIN_REPLY_CHARS, domain_form_schema, domain_session_schema, handbook_answer_schema, handbook_pick_schema
from .stopping import ModelDown, REPEAT_ABORT, Stopped
from .turn import _content_for_context

STATES = ("domains", "skill", "report")
STATUS_TEXT = {"running": "執行中", "need_user": "等使用者回答", "done": "做完", "stopped": "停下來（步數用完或卡住）",
               "cancelled": "使用者取消", "failed": "失敗（模型沒有回覆）"}
_KEEP_RESULTS = 3                           # 對話太長時，最新的這幾份結果不清
_SYNTAX = re.compile(r"`EXECUTE:\s*(?:scripts/)?[\w.-]+\s*([^`]*)`")   # 在網頁背景跑的技能沒有腳本：寫 `EXECUTE: <技能名> <參數>`
_PLACEHOLDER = re.compile(r"<[^<>`\s][^<>`]*>|\[[^\[\]`]+\]")   # 〈語法〉的佔位符：<名稱>、[路徑]（args 照抄了它＝沒有換成值）
_EMPTY_ARG = re.compile(r"(?<!\S)\[\s*\](?!\S)")    # args 裡單獨的「[]」：〈語法〉裡可以不寫的部分填成空的中括號（沒有換成值；引號裡的不算）
# args 裡照抄了表單欄位的名稱（「docker_containers args: ""」「api_query rmf args: "rmf robots"」）：取最後一個後面的部分（s6～s8 22 次，
# cx_shift_report 把「args:」當成篩選的字、回「沒有容器」；框架討論紀錄第 2 節〈工具表單寫不出很短的 args（定案）〉）；寫成等號的
# （「docker_containers args=""」，s11 一次，「args=」被當成容器的名稱；12-01～12-04 的 9799 張工具表單沒有別的 args=）一樣
_ARGS_LABEL = re.compile(r"(?i)(?<![A-Za-z_])args\s*[:：=]")
# Ollama（0.32 起）同一個 token 連續輸出太多次就中止、回這段錯誤（沒有選項可調）：重試的提醒寫明原因，不寫「不是 JSON」（設計筆記 2.147）
# 程式給模型看的標題（「【子目標】」「【要回答的項目】（…）」「【第 2 步的結果】…（…）」）：表單的原文開頭抄了它、核對沒過時拿掉再核對
# 一次（第 3 步 e4b 合約沒過的 191 個參數裡 110 個是這樣，值是對的；設計筆記 2.57 ①）
_LABEL = re.compile(r"^【[^】]{1,20}】\s*(?:（[^）]{0,60}）)?\s*")


def _s(key, /, **fields):
    """prompts/domain/session.md 的一則。"""
    return prompt_files.load("domain/session.md", key, **fields)


def _h(key, /, **fields):
    """prompts/domain/handbook.md 的一則。"""
    return prompt_files.load("domain/handbook.md", key, **fields)


def _tail_marks(args):
    """工具參數結尾不成對的引號與逗號拿掉（「--running', 」：工具回不支援的選項；s12x 同一個 session 連 4 次，叫它改改不掉；設計筆記 2.179）：結尾的那一種引號
    在整段裡是單數個才拿，連同後面的逗號與空白；成對的照舊（「"a, b"」「"it's" pkg」）。"""
    s = args.rstrip()
    while True:
        m = re.search(r"""(['"])[\s,]*$""", s)
        if not m or s.count(m.group(1)) % 2 == 0:
            return s
        s = s[:m.start()].rstrip(" ,")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _json_object(raw):
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def parse_reply(raw):
    """模型回覆（JSON 字串）→ {"thought", "state", "domains", "skill", "answers", "reply", "cut"}；不是 JSON 物件回 None。
    state 不是三種之一時是空字串；cut：寫到字串上限（被截斷）的欄位。"""
    data = _json_object(raw)
    if data is None:
        return None
    state = str(data.get("state") or "").strip()
    domains = data.get("domains") if isinstance(data.get("domains"), list) else []
    out = {"thought": str(data.get("thought") or "").strip(), "state": state if state in STATES else "",
           "domains": list(dict.fromkeys(str(x).strip() for x in domains if str(x).strip())),
           "skill": str(data.get("skill") or "").strip(), "answers": parse_answers(data.get("answers")),
           "reply": str(data.get("reply") or "").strip()}
    caps = (("thought", REPLY_THOUGHT_CHARS), ("reply", DOMAIN_REPLY_CHARS))
    out["cut"] = [k for k, n in caps if isinstance(data.get(k), str) and len(data[k]) >= n]
    return out


def parse_form(raw, params=None):
    """表單那一輪的回覆 → {"thought", "params": {名稱: {"quote", "value"}}, "args", "cut"}；不是 JSON 物件回 None。
    params＝有骨架的技能這一輪要填的參數名稱（沒寫的當成空的）；None＝工具，只取 args。"""
    data = _json_object(raw)
    if data is None:
        return None
    out = {"thought": str(data.get("thought") or "").strip(), "params": {}, "args": "", "cut": []}
    caps = [("thought", REPLY_THOUGHT_CHARS)]
    if params is None:
        out["args"] = str(data.get("args") or "").strip()
        caps.append(("args", REPLY_ARGS_CHARS))
    else:
        cells = data.get("params") if isinstance(data.get("params"), dict) else {}
        for name in params:
            cell = cells.get(name) if isinstance(cells.get(name), dict) else {}
            out["params"][name] = {"quote": str(cell.get("quote") or ""), "value": str(cell.get("value") or "")}
    out["cut"] = [k for k, n in caps if isinstance(data.get(k), str) and len(data[k]) >= n]
    return out


def book_asks(job):
    """照領域手冊做的（_book）：用了哪幾節（好幾份同一節只列一次）；沒有翻手冊、手冊沒有是 []。"""
    return list(dict.fromkeys(p["ask"] for p in (job.get("book") or {}).get("parts") or []))


def steps_text(job):
    """每一步的一行（主 session 再交辦時的「上一次的經過」、評測的紀錄）。"""
    return "；".join(f"{st['skill']}（{st['how']}）→ {st['status']}" for st in job.get("steps") or []) or "沒有用技能"


def answered_items(job):
    """回報裡答到、而且過了核對的每一項：[(項目, 回答)]（主 session 依報告回答時核對有沒有漏了報告的編號與數字，orchestrator._answer_problems）。"""
    bad, items = set(job.get("problems") or {}), job.get("items") or []
    return [(items[a["item"] - 1], a["text"]) for a in job.get("answers") or []
            if a.get("status") == "answered" and 1 <= a.get("item", 0) <= len(items) and str(a["item"]) not in bad]


def cannot_items(job):
    """回報「現在做不到」的每一項：[(項目, 那一句)]（領域的文件寫了現在做不到的；沒有查任何東西、沒有出處）——主 session 依報告回答時這一項
    不用出處，給人看的照這一句（orchestrator._cannot）。"""
    items = job.get("items") or []
    return [(items[a["item"] - 1], a["text"]) for a in job.get("answers") or []
            if a.get("status") == "not_found" and 1 <= a.get("item", 0) <= len(items) and a["text"].startswith(CANNOT)]


def denied_skills(job):
    """這個 job 裡被拒絕的技能（照順序、不重複；確認關卡回不同意的，與因此直接記成拒絕的）：同一回合再交辦時交給新的 job
    （orchestrator._turn_denied；框架討論紀錄第 54 輪的（a））。"""
    out = []
    for st in job.get("steps") or []:
        if st["status"] == "DENIED" and st["skill"] not in out:
            out.append(st["skill"])
    return out


class DomainSession:
    """start(問題, 子目標, 項目) → job（也存成 job.json）；停在確認關卡時 resume(編號, approve=…)，使用者取消 cancel(編號)。
    registry：orchestrator.load_registry 的結果。fixer：有骨架的技能交給低階的第 1 級修正（None＝預設的模型）。"""

    def __init__(self, agent, registry, fixer=None):
        self.agent = agent
        self.reg = registry
        self.fixer = fixer
        self.store = JobStore(os.path.join(agent.script_dir, "logs", DOMAIN_JOBS_DIRNAME))

    # ---------------------------------------------------------------- 進入點
    def start(self, question, goal, items, previous=None, attempt=1, earlier=None, background=None, constraints=None, dropped=None, added=None,
              denied=None, known=None, allowed=None, given=None, own=None, looked="", sides=None, home=None):
        """items：要回答的項目——每一項是使用者的原話（orchestrator 核對過；框架討論紀錄第 27 輪）。previous：同一個問題之前交辦的經過
        （[{"n", "job", "status_text", "note", "steps"}]，orchestrator 從這一回合的紀錄取）。earlier：這一則之前的對話（[{"user", "reply"}]，
        orchestrator._earlier_turns）→【前文】（_context；框架討論紀錄第 28 輪）。background、constraints：使用者說明的背景與要求的限制
        （也是原話，第 32 輪的 U1）；dropped：交辦寫了、不是使用者原話而被 orchestrator 拿掉的項目、背景與限制；added：orchestrator 整句放進
        項目的問句（第 33 輪的 V1、第 34 輪的 W1b）——這幾樣只記在 job：第一則訊息與提煉的錨點不放，領域 session 照原始問題理解（第 36 輪的 L1）。
        denied：使用者這一句話（同一回合）之前的交辦裡拒絕過的技能（orchestrator._turn_denied；第 54 輪）→ job 的 denied_before。
        known：系統推來的事件附上的已知（pushed.py；系統自己的紀錄、程式找好的行，也寫在問題裡）→ 要建議的項目不收查不到（answers.answer_problems）。
        allowed：回答的核對裡本來就有的字（_allowed）；None＝問題整則算。系統推來的事件只給推來的那一行、要查的、已知與手冊的建議——問題裡附上的紀錄
        不算，寫到要在引用的行裡（框架討論紀錄第 2 節〈第 28 步：第 3 步量完之後（定案）〉的 1）。
        given：程式給的、附 檔名:行號 的行（系統推來的事件的已知與附上的紀錄；只收「檔名:行號　內容」的）→ 沒有用工具讀過也可以當出處，
        核對照樣看那一行（_cited；〈第 28 步：第 4 步量完之後（定案）〉）。
        own：這一句裡主 session 自己做的那一半（{files: 要寫、現在還沒有的檔案, both: 領域的事與自己做都挑了}；〈先查再問〉）→ 第一則多一段
        寫明不用做（_first）。
        looked：系統先查到這件事裡的名字是什麼（gate._gate_names；〈先查〉）→ 第一則多一段；那幾個名字的全名填參數、寫回答都算有根據（sources、_allowed），
        提煉長輸出時也看得到（_anchor）。
        sides：這一句說到兩個地方的東西（gate._gate_sides 的 {home, other, names, words…}；〈再確認〉）→ 回報時核對出處是不是那個東西的（_other_source）。
        home：第一關只挑了一個領域時的 {domain, found: 這一句的名字在它名單上是什麼 [{name, what, kind}], lost: 說了、名單上沒有的名字, other: 又說到別的領域管的東西時 {words: 那幾個字, text: 那是哪裡管的}}（gate._gate_apply）→ 那個領域的手冊
        有「人問的事」就先照手冊做（_book）；沒給就直接進迴圈。"""
        jid = self.store.new_id()
        self.store.prune(DOMAIN_JOBS_KEEP)
        job = {"id": jid, "kind": "domain", "status": "running", "created": _now(), "updated": _now(), "cwd": self.agent.current_cwd,
               "question": question, "allowed": allowed, "goal": (goal or question).strip(), "items": list(items or []),
               "background": list(background or []), "constraints": list(constraints or []), "dropped": list(dropped or []),
               "added": list(added or []), "attempt": attempt, "denied_before": list(denied or []), "known": list(known or []),
               "given": [f"{h}　{b}" for h, b in answers.given_lines(given)], "own": own or {}, "looked": looked or "", "sides": sides,
               "previous": list(previous or []), "earlier": list(earlier or []), "context": None, "domains": [], "picks": [], "unreachable": {}, "messages": [], "steps": [], "turns": 0, "form": None, "forms": 0,
               "blocked": [], "sources": "", "need_user": None, "asked": [], "nudged": False, "answers": [], "problems": {}, "result": None, "book": None}
        job["system"] = self._system()
        job["context"] = self._context(job)
        job["messages"].append({"role": "user", "content": self._first(job)})
        job["sources"] = "\n".join([job["question"], job["goal"], job["looked"]] + job["items"] + job["background"] + job["constraints"]
                                   + ([job["context"]["text"]] if job["context"] else []))
        self.store.save(job)
        self._note(jid, f"🧭 領域 session 開始：{job['goal'][:80]}")
        return self._go(job, lambda: (self._book(job, home) if home and (self.reg["domains"].get(home["domain"]) or {}).get("asks") else None) or self._loop(job))

    def _go(self, job, run):
        """做到完（run）；使用者中途按了中止、叫不到模型的，紀錄寫明停了（不會一直是進行中），照舊往外丟。"""
        try:
            return run()
        except (Stopped, ModelDown) as e:
            job.update(status="cancelled", need_user=None, updated=_now())
            self.store.save(job)
            self._note(job["id"], f"🧭 {e or '使用者按了中止'}")
            raise

    # ---------------------------------------------------------------- 領域手冊：人問的事
    def _book(self, job, home):
        """照領域手冊「人問的事」做（handbook.py）→ 做完的 job；手冊沒有（或寫了要自己查）、挑不出來、要做的太多的回 None（照原來的迴圈做，AI 看到的字跟沒有手冊時一樣）；
        照做了卻沒拿到（有一邊讀不到）的也回 None：真的不行就開放，做過的那幾步與原因留在對話裡，接著用別的技能找。名單讀得到、上面沒有他說的名字（home 的 lost、whole）不算：沒有就是答案；
        整個系統連不到（_unreachable）也不算：直接照實說——別的地方翻得到的不是這個系統現在的（2026-12-23 網頁沒開時翻了 31 秒，拿容器裡另一個 topic 的位置來答）。
        ① _book_pick：AI 挑每一項是哪一件事；② 程式照那一節一步一步做（_tool：跟迴圈裡用工具同一條路，前一步沒做成就不做後面的）；③ _book_answer：AI 用一兩句回答、程式核對，
        沒過的只給人看系統查到的原文。經過記在 job 的 book：home、listed（列了哪幾節）、picks、whats（AI 寫的問的是哪一個東西）、thought、parts（每一份：節、第幾項、第幾步、AI 寫的、核對沒過的原因）、none（為什麼照原來的做）、
        reply（給人看的那一則）、said（其中 AI 寫的與「做不到」那一句；評測只判這一段）。"""
        d = self.reg["domains"][home["domain"]]
        book = job["book"] = {"home": home, "listed": [], "picks": [], "whats": [], "thought": "", "parts": [], "none": "", "reply": "", "said": ""}
        picks = self._book_pick(job, d)
        plan = handbook.plan(d["asks"], picks, job["items"], home["found"], home["lost"], whole=self.agent.background_spec) if picks else []
        todo = [s for g in plan for s in g["steps"]]
        if plan and len(todo) > DOMAIN_STEPS_MAX:
            book["none"] = f"要做 {len(todo)} 步，超過上限"
        elif plan and any(self.agent.guard_check({"action": self._action(skill, args)}) for skill, args, _ in todo):
            book["none"] = "有要使用者確認的動作"
        if not plan or book["none"]:
            self._note(job["id"], f"🧭 手冊沒有這一件事（{book['none'] or '挑不出來'}）：照技能清單自己查")
            self.store.save(job)
            return None
        job["domains"] = [home["domain"]]
        for g in plan:
            if home["domain"] in job["unreachable"]:            # 整個系統連不到：後面的不做，算在說了連不到的那一份裡
                book["parts"][-1]["items"] += [k for k in g["items"] if k not in book["parts"][-1]["items"]]
                continue
            part = {"ask": g["ask"]["name"], "cannot": g["ask"]["cannot"], "items": g["items"], "steps": [], "failed": None, "text": "", "problems": [],
                    "act": bool(g["steps"]) and all(self.agent.background_spec(skill) for skill, _, _ in g["steps"])}        # 請它做的事：做了什麼、還要按什麼，技能自己說得最準
            book["parts"].append(part)
            self._note(job["id"], f"🧭 照手冊〈{part['ask']}〉")
            for skill, args, n in g["steps"]:
                if part["failed"] is not None and n > part["failed"] or home["domain"] in job["unreachable"]:        # 前一步沒做成：後面的不做（同一步的別的名字照做）
                    break
                st = next((x for x in job["steps"] if (x["skill"], x["args"]) == (skill, args)), None)       # 前面那一份做過一樣的：用它的結果
                if st is None:
                    self._tool(job, {"skill": skill, "args": args, "thought": book["thought"], "reply": ""})
                    st = job["steps"][-1]
                part["steps"].append(st["n"])
                if st["status"] == "ERROR" and part["failed"] is None:
                    part["failed"] = n
        if any(p["failed"] is not None and not p["act"] for p in book["parts"]) and not (home["lost"] and home["whole"]) and home["domain"] not in job["unreachable"]:
            book.update(none=f"照手冊〈{'〉〈'.join(book_asks(job))}〉做了，沒有拿到", parts=[])
            job["domains"] = []
            self._tell(job, _h("opened"), book["none"] + "：改照技能清單自己查")
            return None
        given, told = self._book_answer(job, d), set()
        for p in book["parts"]:
            p["show"] = [n for n in p["steps"] if n not in told]          # 兩份都有的那一步（例：都要先追）只寫一次
            told.update(p["steps"])
            p["lead"] = self._book_lead(job, p)
        book["said"] = "\n".join(p["lead"] for p in book["parts"] if p["lead"] and (p["text"] or p["cannot"] or p["act"] or p["failed"] is not None))
        book["reply"] = "\n\n".join("\n".join([p["lead"]] + self._book_shown(job, p)) for p in book["parts"] if p["lead"])
        return self._finish(job, "done", note=f"照手冊〈{'〉〈'.join(book_asks(job))}〉做", answered=given)

    def _book_ask(self, job, role, system, user, schema, check):
        """照手冊做時叫 AI 一次（_book_pick、_book_answer；各自一份短的對話）→ check(物件) 收下的；不能用（丟 ValueError、不是 JSON）附上原因再問一次，還是不行是 None。
        每次呼叫記進 calls.jsonl（role：pick／answer）。"""
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        model = DOMAIN_MODEL or self.agent.model
        for _ in range(2):
            t0, raw, err, got = time.time(), "", None, None
            try:
                res = self.agent._timed_chat("domain_book", model=model, messages=msgs, format=schema, options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
                raw = (res["message"]["content"] or "").strip()
                got = check(json.loads(raw))
            except ModelDown:
                raise
            except Exception as e:   # noqa: BLE001  不是 JSON、核對沒過：再問一次
                err = str(e) if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError) else f"{type(e).__name__}: {e}"
            self.store.append(job["id"], "calls.jsonl", {"role": role, "model": model, "user": msgs[-1]["content"], "response": raw, "error": err,
                                                         "ms": round((time.time() - t0) * 1000)})
            if got is not None:
                return got
            again = _h("pick_again", why=err) if role == "pick" else _h("answer_again", problems=err)
            msgs = msgs + [{"role": "assistant", "content": raw or "（沒有回）"}, {"role": "user", "content": again}]
        return None

    def _book_pick(self, job, d):
        """AI 從手冊的目錄挑每一項是哪一件事 → [(第幾項, 節的編號)]；有一項手冊沒有、或兩次都不能用是 None。目錄只列跟這一句的名字有關的節（handbook.menu；有名單上沒有的名字時全部列）。"""
        book, home, items = job["book"], job["book"]["home"], job["items"]
        listed = handbook.menu(d["asks"], () if home["lost"] else {h["kind"] for h in home["found"]})
        none = str(len(d["asks"]) + 1)
        rows = [_h("menu_line", n=a["id"], name=a["name"], of=_h("menu_of", of="、".join(a["of"])) if a["of"] else "", got=_h("menu_got", got=a["got"]) if a["got"] else "", says=a["says"]) for a in listed]
        acts = {a["id"]: a for a in handbook.acts_of(listed, self.agent.background_spec)}
        known = [_h("name_line", name=h["name"], what=h["what"]) for h in home["found"]] + [_h("say_line", word=w, name=n) for w, n in handbook.spoken(listed, job["question"], {h["kind"] for h in home["found"]})]
        other = home.get("other")
        known += [f"- {other['text']}"] if other else []
        names = _h("names", lines="\n".join(known)) if known else ""
        user = _h("pick", items="\n".join(f"{k}. {x}" for k, x in enumerate(items, 1)), question=job["question"], context=self._book_context(job), names=names,
                  menu="\n".join(rows + [_h("menu_none", n=none, none=handbook.NONE)]))

        def check(obj):
            picks, whats = handbook.accept(obj["picks"], d["asks"], acts, items, home["found"], home["lost"], none, other["words"] if other else ())
            missing = [k for k in range(1, len(items) + 1) if k not in {p["item"] for p in obj["picks"]}]
            for k in missing:                   # 沒挑到的一項沒說到名字（「還是停著？」）：接著前一項問的，跟它同一節
                if any(handbook.said(h["name"], items[k - 1]) for h in home["found"]) or len(missing) == len(items):
                    raise ValueError(f"第 {'、'.join(map(str, missing))} 項沒有挑")
                near = min((i for i, _ in picks), key=lambda i: (abs(i - k), i > k))
                picks += [(k, m) for i, m in picks if i == near]
            book.update(picks=picks, whats=whats, thought=" ".join(str(obj.get("thought") or "").split()))
            return picks
        book["listed"] = [a["name"] for a in listed]
        of = "、".join(dict.fromkeys(w for a in d["asks"] for w in a["of"]))
        picks = self._book_ask(job, "pick", _h("pick_system", title=composite.domain_label(d), things=d["things"], of=of, none=handbook.NONE), user,
                               handbook_pick_schema(len(items), [a["id"] for a in listed] + [none]), check)
        own = [a["name"] for a in listed if a["open"] and any(m == a["id"] for _, m in picks or [])]          # 手冊寫了要自己查的那幾節
        if picks is None or own or any(m == none for _, m in picks):
            book["none"] = "AI 挑的不能用" if picks is None else f"手冊〈{own[0]}〉寫{handbook.OPEN}" if own else f"{handbook.NONE}：{'、'.join(book['whats'])}｜{book['thought']}"
            return None
        return picks

    @staticmethod
    def _book_context(job):
        """挑與答時附的前文（這一則之前的對話）：同迴圈裡的【前文】那一份。"""
        return _h("context", turns=job["context"]["shown"]) if job["context"] else ""

    def _book_answer(self, job, d):
        """照手冊做好了：AI 一份結果用一兩句回答，程式核對（_problems：號碼、名字、時間要在結果裡），沒過的交回一次；還是沒過、或沒有回的那一份不用它寫的
        （part 的 text 留空，只給人看系統查到的原文）→ 每一項的回答 [{item, status, text, refs}]（報告與主 session 照舊用）。做不到的節、請它做的事（在背景跑的）、
        有一步沒做成的不問 AI：程式照技能說的寫——給它看錯誤訊息，它會照人問的話編一段（2026-12-23 26b：「15 號點目前處於停止狀態」）。"""
        steps = {st["n"]: st for st in job["steps"]}
        for p in job["book"]["parts"]:
            p["results"] = [(steps[n], self._book_text(steps[n])) for n in p["steps"]]
        parts = [p for p in job["book"]["parts"] if p["steps"] and not p["act"] and p["failed"] is None]

        asked = ["；".join(job["items"][k - 1] for k in p["items"]) for p in parts]

        def refs(p):
            return [f"#{r}" for st, _ in p["results"] if st["status"] != "ERROR" for r in st["result_ids"]]

        def check(obj):
            for a in obj["answers"]:
                parts[a["part"] - 1]["text"] = handbook.quoted(" ".join(str(a["text"] or "").split()), job["book"]["home"]["found"])
            wrote = [{"item": n, "status": "answered", "text": p["text"], "refs": refs(p)} for n, p in enumerate(parts, 1)]          # 一份一份核對：照那一份自己的結果
            why = self._problems(job, wrote, items=asked)
            for n, p in enumerate(parts, 1):
                p["problems"] = (why.get(n, []) + (["只寫了名字，沒有回答他問的事"] if handbook.only_name(p["text"], job["book"]["home"]["found"]) else [])) if p["text"] else ["沒有寫"]
            bad = [f"第 {n} 份：{'；'.join(p['problems'])}" for n, p in enumerate(parts, 1) if p["problems"]]
            if bad:
                raise ValueError("\n".join(bad))
            return True
        if parts:
            rows = [_h("part", n=n, items=asked[n - 1], steps="\n".join(_h("step", skill=st["skill"], args=st["args"], result=text) for st, text in p["results"])) for n, p in enumerate(parts, 1)]
            told = _h("answer_memory", memory=self.agent.load_long_term_memory()) if self.agent.memory_always() else ""
            self._book_ask(job, "answer", _h("answer_system", title=composite.domain_label(d)) + told,
                           _h("answer", context=self._book_context(job), parts="\n\n".join(rows)).strip(), handbook_answer_schema(len(parts)), check)
            for p in parts:
                p["text"] = "" if p["problems"] else p["text"]
        out = []
        for k in range(1, len(job["items"]) + 1):
            mine = [p for p in job["book"]["parts"] if k in p["items"]]
            texts = [p["text"] or (f"{CANNOT}：{p['cannot']}" if p["cannot"] else " ".join(" ".join(t for _, t in p["results"]).split())) for p in mine]
            found = [r for p in mine for r in refs(p)]
            out.append({"item": k, "status": "answered" if found else "not_found", "text": " ".join(texts), "refs": found})
        for p in job["book"]["parts"]:
            p.pop("results")
        return out

    def _book_text(self, st):
        """一步的結果的原文（存檔的那一份；沒有存成的用第一行）。"""
        path = self.agent.result_file_path(st["result_ids"][0]) if st["result_ids"] else None
        return "\n".join(_results_common.read_body(path)[1]).strip() if path else st["head"]

    def _book_lead(self, job, part):
        """一份給人看的第一段：AI 寫的那一兩句，或「現在做不到：…」。有一步沒做成的由程式寫（查的是「查不到。」、請它做的是「沒有做成。」，後面是技能說的原因）——做完了沒由程式判。
        請它做的事（在背景跑的）是技能說的每一行。AI 寫的沒過核對（空的）寫「系統查到的：」。要寫的前面那一份都寫過了是空的（那一份不寫）。"""
        if part["cannot"]:
            return f"{CANNOT}：{part['cannot']}"
        steps = [x for x in job["steps"] if x["n"] in part["show"]]
        bad = [x for x in steps if x["status"] == "ERROR"]
        if bad:
            return " ".join(("沒有做成。" if self.agent.background_spec(x["skill"]) else "查不到。") + self._book_rows(x)[0] for x in bad)
        if part["act"]:
            return "\n".join(row for x in steps for row in self._book_rows(x))
        return part["text"] or ("系統查到的：" if steps else "")

    def _book_rows(self, st):
        """一步的結果給人看的每一行：開頭的標記與寫給 AI 的下一步拿掉，「使用者」換成「你」（技能的話是寫給 AI 的）。"""
        return re.sub(r"^\[(PASS|ERROR)\]\s*", "", self._book_text(st)).split("下一步：", 1)[0].rstrip().replace("使用者", "你").split("\n")

    def _book_shown(self, job, part):
        """一份下面附的系統原文（每一步最多 HANDBOOK_SHOW_LINES 行；沒做成的原因、請它做的事第一段寫了，不附）→ [一行]。"""
        lines = []
        for n in part["show"]:
            st = next(x for x in job["steps"] if x["n"] == n)
            if st["status"] == "ERROR" or part["act"] and part["failed"] is None:
                continue
            rows = self._book_rows(st)
            lines += [f"> {x}" for x in rows[:HANDBOOK_SHOW_LINES]] + ([f"> …（後面還有 {len(rows) - HANDBOOK_SHOW_LINES} 行）"] if len(rows) > HANDBOOK_SHOW_LINES else [])
        return lines

    def resume(self, jid, approve=None):
        """接回停在確認關卡的那一步：同意就照原本的動作執行，不同意就把 [DENIED] 交給模型接著做。"""
        job = self.store.load(jid)
        if not job or job["status"] != "need_user":
            return job
        need = job["need_user"]
        if job.get("asked"):
            job["asked"][-1].update(approve=bool(approve), answered=_now())
        job.update(status="running", need_user=None)
        how = {"approved": True} if approve else {"output": self.agent.guard_denied_text(need["guard"])}
        return self._go(job, lambda: self._tool(job, need["pending"], guarded=True, **how) or self._loop(job))

    def cancel(self, jid):
        """使用者取消確認關卡：照做到的收尾（報告寫明停在哪一步）。"""
        job = self.store.load(jid)
        if not job or job["status"] != "need_user":
            return job
        if job.get("asked"):
            job["asked"][-1].update(cancelled=True, answered=_now())
        return self._finish(job, "cancelled", note=f"要確認的是：{job['need_user'].get('command') or job['need_user']['question']}")

    # ---------------------------------------------------------------- 迴圈
    def _loop(self, job):
        while True:
            if job["form"]:                         # 選了技能：這一輪填它的參數表單
                stop = self._form_turn(job)
                if stop:
                    return stop
                continue
            if len(job["steps"]) >= DOMAIN_STEPS_MAX:
                return self._end(job, "stopped", f"技能用了 {DOMAIN_STEPS_MAX} 次（上限）", "照做到的收尾")
            if job["turns"] >= DOMAIN_TURNS_MAX:
                return self._end(job, "stopped", f"回了 {DOMAIN_TURNS_MAX} 輪還沒有回報（上限）", "照做到的收尾")
            parsed, raw = self._ask(job, domain_session_schema(self._selectable(job), len(job["items"]), must=self._must(job)), parse_reply)
            if parsed is None:
                return self._end(job, "failed", "領域 session 的模型沒有回覆（或回覆不是 JSON）")
            job["turns"] += 1
            job["messages"].append({"role": "assistant", "content": raw})
            state = parsed["state"]
            if not job["domains"] and state != "domains" and not (state == "report" and job.get("unreachable")):
                self._tell(job, _s("err_first_domains"), "還沒選領域")
                continue
            if state == "domains":
                self._domains(job, parsed)
                continue
            if state == "report":
                done = self._report_state(job, parsed)
                if done:
                    return done
                continue
            self._skill(job, parsed)

    def _end(self, job, status, why, rest=""):
        """用到上限或模型沒有回覆的收尾：回報過、被交回之後沒有再回報的，照最後一次回報收尾（answers 與總結帶回主 session、照舊核對；
        框架討論紀錄第 55 輪的（R55a）②——第 55 輪的評測：交回問句之後照著查到用完步數，對的第一次回報跟著丟了）；沒回報過、用到上限的
        先請它照做到的回報一次（_cap_report）；還是沒有回報的照做到的收尾。"""
        last = job.get("last_report")
        if not last and status == "stopped":
            if limits.applies(DOMAIN_MODEL or self.agent.model, "cap_ask"):
                # 這個模型用完上限還沒回報過（硬限制第二輪）：不請它照做到的回報（e4b 9 次都沒過、帶回猜的答案），照做到的收尾；
                # 主 session 照實說做到哪裡、請使用者縮小範圍或拆開（orchestrator._task_finish）
                job["limit"] = "cap_ask"
            else:
                done = self._cap_report(job, why)
                if done:
                    return done
        if not last:
            return self._finish(job, status, note=f"{why}，{rest}" if rest else why)
        return self._finish(job, status, note=f"{why}，照最後一次回報收尾（交回之後沒有再回報）", reply=last["reply"], answered=last["answers"],
                            problems=self._problems(job, last["answers"]))

    def _cap_report(self, job, why):
        """技能或輪數用到上限、還沒回報過：交回一則請它照做到的回報（框架討論紀錄第 19 步的 (A)；設計筆記 2.115——容器與 ROS 2 的情境，
        十次用完的交辦 26b 14 次裡 13 次沒回報過，報告每一項「（沒有回答）」，第 10 步收到的訊息內容跟著丟了）。這一輪的 schema 的 state 只有
        report；回報照 _problems 核對、帶著核對的結果收尾（狀態照舊是 stopped；不再交回修、不問程式寫的問句、不對照限制：沒有步數了）。
        回覆不是 JSON、state 不是 report 或沒有 answers 回 None（照做到的收尾）。"""
        self._tell(job, _s("cap_report", why=why), f"{why}：請它照做到的回報一次")
        parsed, raw = self._ask(job, domain_session_schema(self._selectable(job), len(job["items"]), states=("report",), must=self._must(job)),
                                parse_reply)
        if parsed is None:
            return None
        job["turns"] += 1
        job["messages"].append({"role": "assistant", "content": raw})
        if parsed["state"] != "report" or not parsed["answers"]:
            return None
        return self._finish(job, "stopped", note=f"{why}，照做到的回報", reply=parsed["reply"], answered=parsed["answers"],
                            problems=self._problems(job, parsed["answers"]))

    def _tell(self, job, text, short):
        """程式交給模型的一則（擋下、交回改的說明）。"""
        job["messages"].append({"role": "user", "content": text})
        job["blocked"].append({"turn": job["turns"], "time": _now(), "why": short})
        job["updated"] = _now()
        self.store.save(job)
        self._note(job["id"], f"🧭 {short}")

    # ---------------------------------------------------------------- domains：選領域
    def _domains(self, job, parsed, switched=None):
        """選領域：核對過就換成這些領域、交技能清單，回 True；沒過交回說明、回 False。switched：選技能的那一步寫了別的領域（_skill）——
        這一次改選記 via＝skill 與它選的技能，清單前面寫明照改選處理（switched["head"]），技能在新的清單裡時表單接在同一則（switched["form"]）。"""
        names = [d for d in parsed["domains"] if d in self.reg["domains"]]
        if not names:
            self._tell(job, _s("err_domains", names="、".join(self._selectable(job))), "選的領域不在清單裡")
            return False
        gone = [d for d in names if d in (job.get("unreachable") or {})]
        if gone:
            self._tell(job, _s("err_domain_unreachable", names="、".join(gone), others="、".join(self._selectable(job))), "選了連不到的領域")
            return False
        if len(job["picks"]) - len(job.get("unreachable") or {}) > DOMAIN_RESELECT_MAX:      # 連不到時程式要的重選不算
            self._tell(job, _s("err_reselect", count=len(job["picks"])), "重選領域超過上限")
            return False
        job["domains"] = names
        pick, text = {"turn": job["turns"], "time": _now(), "domains": names, "thought": parsed["thought"]}, self._skills_text(job)
        if switched:
            pick.update(via="skill", skill=parsed["skill"])
            text = "\n\n".join(x for x in (switched["head"], text, switched["form"]) if x)
        job["picks"].append(pick)
        job["messages"].append({"role": "user", "content": text})
        job["updated"] = _now()
        self.store.save(job)
        self._note(job["id"], f"🧭 選領域：{'、'.join(names)}{'（選技能時寫的）' if switched else ''}（{parsed['thought'][:60]}）")
        return True

    def _selectable(self, job):
        """這一次交辦還能選的領域：連不到的拿掉。"""
        return [d for d in self.reg["domains"] if d not in (job.get("unreachable") or {})]

    def _unreachable(self, job, tool, output):
        """領域的工具回連不到正在跑的系統（DOMAIN_UNREACHABLE_MARKS 在 [ERROR] 那一行）：那個領域這一次交辦拿掉、存檔；還有別的領域就接著用，
        沒有了交回重選（這時也可以直接回報）。"""
        head = output.strip().splitlines()[0] if output.strip() else ""
        domain = self.reg["hidden"].get(tool)
        if not domain or domain not in job["domains"] or not any(m in head for m in DOMAIN_UNREACHABLE_MARKS):
            return
        job.setdefault("unreachable", {})[domain] = {"tool": tool, "step": len(job["steps"]), "time": _now()}
        job["domains"] = [d for d in job["domains"] if d != domain]
        if job["domains"]:
            self._tell(job, _s("domain_unreachable_rest", domain=domain, tool=tool, rest="、".join(job["domains"])), f"{domain} 連不到，拿掉")
        else:
            self._tell(job, _s("domain_unreachable", domain=domain, tool=tool, names="、".join(self._selectable(job))), f"{domain} 連不到，交回重選")

    def _available(self, job, names=None):
        """選的領域（names：另一組領域）能用的：({有骨架的技能: (領域, 規格)}, [工具（領域的加上共用的）])。"""
        skills, tools = {}, []
        for name in job["domains"] if names is None else names:
            d = self.reg["domains"][name]
            for sk, spec in d["skills"].items():
                skills.setdefault(sk, (name, spec))
            tools += [t for t in d["tools"] if t not in tools]
        tools += [t for t in self.reg["shared"] if t not in tools]
        return skills, tools

    # ---------------------------------------------------------------- skill：用一個技能
    def _skill(self, job, parsed):
        """選了一個技能：在目前的清單裡就交給它那個技能的參數表單（下一輪填，_form_turn；domains 寫什麼都照舊）。不在清單裡、domains 寫了
        別的領域（選技能時一起改選：s4 有 10 個次＋情境這樣寫，程式不換時它一直以為換了、從沒拿到那個領域的清單；設計筆記 2.140）→
        照改選的規則換（_domains：核對、連不到、上限照舊），技能在新的清單裡就接著給表單；都不是就擋下（說明寫要先改選領域）。"""
        skills, tools = self._available(job)
        name = parsed["skill"]
        if name in skills or name in tools:
            self._form(job, name, skills.get(name), parsed)
            return
        names = [d for d in parsed["domains"] if d in self.reg["domains"]]
        if set(names) - set(job["domains"]):
            new_skills, new_tools = self._available(job, names)
            ok = bool(name) and (name in new_skills or name in new_tools)
            head = (_s("switched", names="、".join(names)) if ok else
                    _s("switched_missing", names="、".join(names), skill=name or "（空的）"))
            if self._domains(job, parsed, switched={"head": head, "form": self._form_text(name, new_skills.get(name)) if ok else ""}) and ok:
                self._form(job, name, new_skills.get(name), parsed, shown=True)
            return
        self._tell(job, _s("err_skill", skill=name or "（空的）", names="、".join(list(skills) + tools)), f"技能清單裡沒有「{name}」")

    def _form(self, job, name, entry, parsed, shown=False):
        """把技能的參數表單交給它（下一輪填，_form_turn）。entry：有骨架的技能的（領域, 規格），工具是 None；shown：表單已經接在改選的那一則。"""
        job["form"] = {"skill": name, "composite": entry is not None, "round": 1, "only": None, "kept": {},
                       "thought": parsed["thought"], "reply": parsed["reply"]}
        if not shown:
            job["messages"].append({"role": "user", "content": self._form_text(name, entry)})
        job["updated"] = _now()
        self.store.save(job)
        self._note(job["id"], f"🧭 選技能：{name}（{parsed['thought'][:60]}）")

    def _form_text(self, name, entry):
        """技能的參數表單：有骨架的技能每個參數一行，工具是 args 的寫法。"""
        return (_s("form_composite", skill=name, params=self._param_rows(entry[1])) if entry is not None else
                _s("form_tool", skill=name, syntax=self._syntax(name)))

    def _form_turn(self, job):
        """填表單的那一輪：有骨架的技能照合約核對、工具核對 args 的寫法（_args_problem）——沒過的交回重填一次（有骨架的技能只有沒過的那幾個
        參數），還是沒過就回到選技能（都不算一步）；工具先拿掉照抄的工具名稱。過了就執行（跟之前某一步一模一樣的不執行）。
        表單兩次都沒填成（中止、寫到上限、不是 JSON）也回到選技能。回 job＝停下來（確認關卡），None＝接著做。"""
        form = job["form"]
        name = form["skill"]
        skills, _ = self._available(job)
        spec = skills[name][1] if form["composite"] else None
        names = None if spec is None else [p["name"] for p in spec["parameters"] if form["only"] is None or p["name"] in form["only"]]
        parsed, raw = self._ask(job, domain_form_schema(names), lambda text: parse_form(text, names), form=name)
        job["form"] = None
        if parsed is None:      # 兩次都沒填成（中止、寫到上限、不是 JSON）：交回一則說明、回到選技能，不結束整個領域 session
            job["messages"].append({"role": "assistant", "content": ""})
            self._tell(job, _s("form_no_reply", skill=name), f"{name} 的參數表單兩次都沒有填成")
            return None
        job["forms"] += 1
        job["messages"].append({"role": "assistant", "content": raw})
        pending = {"skill": name, "thought": form["thought"], "reply": form["reply"]}
        if spec is None:
            pending["args"] = self._own_args(name, parsed["args"])
            why = self._args_problem(name, pending["args"])
            if why and form["round"] == 1:
                job["form"] = dict(form, round=2)
                self._tell(job, _s("form_fix_tool", skill=name, problem=why, syntax=self._syntax(name)), f"{name} 的 args 寫法不對")
                return None
            if why:
                self._tell(job, _s("form_failed", skill=name, problems=why), f"{name} 的 args 重填之後還是寫法不對")
                return None
            if self._same(job, name, " ".join(pending["args"].split())):
                return None
            action = {"action": self._action(name, pending["args"])}
            guard = self.agent.guard_check(action)
            if guard and self._denied_again(job, pending):
                return None
            if self.agent.state_change_info(action) and self._constraint_check(job, name, pending["args"]):
                return None
            if guard:
                self._wait(job, pending, guard)
                return job
            self._tool(job, pending)
            return None
        cells = dict(form["kept"], **parsed["params"])
        params, problems, bad = self._contract(job, spec, cells)
        if problems and form["round"] == 1:
            job["form"] = dict(form, round=2, only=bad, kept={k: v for k, v in cells.items() if k not in bad})
            self._tell(job, _s("form_fix", skill=name, problems="\n".join(problems), params=self._param_rows(spec, bad)),
                       f"{name} 的參數沒有通過核對")
            return None
        if problems:
            self._tell(job, _s("form_failed", skill=name, problems="\n".join(problems)), f"{name} 的參數重填之後還是沒有通過核對")
            return None
        how = composite.param_sig({k: v["value"] for k, v in params.items()})
        if self._same(job, name, how):
            return None
        self._composite(job, pending, self.reg["domains"][skills[name][0]], name, params, how)
        return None

    def _denied_again(self, job, pending):
        """使用者這一句話裡拒絕過同一個技能（這個 job 的步驟，或同一回合之前的交辦：job 的 denied_before），這一步又是確認關卡要問的寫法
        （框架討論紀錄第 54 輪的（a））：不問、不執行，直接記成拒絕（guard 記 asked＝False），說明寫使用者剛剛拒絕過。實測被拒絕之後同一個技能
        換參數再送（加 --ros2），使用者被問第二次（26b 4／25、e4b 12／140）。不用問的寫法（查詢、--dry-run）不會到這裡。記成拒絕了回 True。"""
        name = pending["skill"]
        before = [st for st in job["steps"] if st["status"] == "DENIED" and st["skill"] == name]
        if not before and name not in job.get("denied_before", []):
            return False
        why = _s("denied_again", skill=name, n=before[0]["n"]) if before else _s("denied_again_turn", skill=name)
        self._tool(job, pending, output=f"{GUARD_DENIED_TAG} {why}", guarded=True)
        job["steps"][-1]["guard"]["asked"] = False
        self.store.save(job)
        return True

    def _constraint_check(self, job, skill, args):
        """交辦帶著使用者的限制、這一步會改狀態（state_change_info：不看 /guard 開關）時先交回一次（框架討論紀錄第 49 輪的（G2））：列出限制的
        原話與這一步，請它對照——衝突就不做（改用不改狀態的做法，或回報做不到），確定使用者要的再選一次同樣的技能與參數（之後照舊停在確認關卡）。
        同一個（技能、參數）只交回一次，記在 job 的 constraint_asked；限制的意思由模型判斷，程式只在這時候把原話擺出來（實測：領域 session 看到
        「不要改任何東西」還是自己判斷啟動容器不算改，設計筆記 2.91）。交回了回 True。"""
        cons = job.get("constraints") or []
        step = f"{skill} {' '.join(args.split())}".strip()
        asked = job.setdefault("constraint_asked", [])
        if not cons or step in asked:
            return False
        asked.append(step)
        self._tell(job, _s("constraint_check", constraints="\n".join(f"- {c}" for c in cons), step=step),
                   f"{step} 會改狀態、交辦有限制：先交回對照一次")
        return True

    def _own_args(self, tool, args):
        """工具的參數：開頭照抄了工具名稱或腳本路徑的（「find_file x .」「scripts/ls_cmd.py .」，名稱後面接「()」也算）拿掉那一段；照抄了欄位名稱「args:」
        （或「args=」）的取最後一個後面的部分（_ARGS_LABEL；引號裡的不算），剩下的只有括號與引號（`""`、`]`、`()`、`[]`；待辦 #53：「docker_containers() [args: ]」
        剩 `]` 被當成篩選的字、回沒有容器）就是不用參數、整段剛好被一對引號包住的拆掉那一對（_unwrapped）；「.」這種路徑照舊。最後拿掉結尾不成對的引號與逗號
        （_tail_marks），只剩引號的是不用參數。其他照原樣。"""
        quoted = [m.span() for m in re.finditer(r'"[^"]*"|\'[^\']*\'', args)]      # 引號裡的「args:」是要搜的字，不算
        labels = [m for m in _ARGS_LABEL.finditer(args) if not any(s <= m.start() < e for s, e in quoted)]
        if labels:
            args = args[labels[-1].end():].strip()
            if re.fullmatch(r"[\s\[\](){}\"'`]*", args):
                return ""
            args = self._unwrapped(tool, args)
        else:
            head, _, rest = args.strip().partition(" ")
            name = re.sub(r"\(\s*\)$", "", head)        # 「docker_containers()」：名稱後面接括號也是照抄的名稱（設計筆記 2.179）
            script = self._script_of(tool) or ""
            if name in (tool, f"{tool}.md") or (script and os.path.basename(name) == script):
                args = rest.strip()
        args = _tail_marks(args)
        return "" if re.fullmatch(r"[\s\"'`,]*", args) else args

    def _unwrapped(self, tool, args):
        """拿掉「args:」之後整段剛好被一對引號包住（照抄了「args: '<整段參數>'」的寫法，整段變成一個參數；設計筆記 2.179）→ 拆掉那一對。單引號一律拆
        （〈語法〉只用雙引號）；雙引號在〈語法〉本來就有加雙引號的參數的工具（search_text "<關鍵字>"、docker_runcmd [container_name] "<command>"）不拆——
        那可能是要搜的一句話或一個指令。中間還有同一種引號的看不出是不是一對，不拆。"""
        m = re.fullmatch(r"""(['"])(.*)\1""", args.strip(), re.S)
        if not m or m.group(1) in m.group(2):
            return args
        if m.group(1) == '"' and any(re.search(r'"<[^<>"]+>"', row) for row in self._syntax_args(tool)):
            return args
        return m.group(2).strip()

    def _args_problem(self, tool, args):
        """工具表單的 args 寫法：整個是 JSON（物件或陣列）、照抄了〈語法〉的佔位符（<…>、[…]）、或可以不寫的部分填成單獨的「[]」→ 說明；
        過了是 ""。建議 1 的比較裡 26b 一次把佔位符當成鍵寫成 JSON（{"<名稱關鍵字>": …}），連錯 4 步（設計筆記 2.58）；e4b 把〈語法〉裡可以不寫的
        部分填成「[]」照樣執行、回「找不到路徑：[]」（設計筆記 2.70、2.71）。"""
        text = args.strip()
        if text.startswith(("{", "[")):
            try:
                if isinstance(json.loads(text), (dict, list)):
                    return _s("reject_args_json")
            except ValueError:
                pass
        marks = sorted({m.group() for row in self._syntax_args(tool) for m in _PLACEHOLDER.finditer(row)})
        copied = [m for m in marks if m in text] + (["[]"] if _EMPTY_ARG.search(text) else [])
        return _s("reject_args_placeholder", marks="、".join(copied)) if copied else ""

    def _same(self, job, skill, how):
        """跟之前某一步一模一樣（技能、參數，執行時的狀態也一樣：_state_now）：不執行，交給模型那一步的結果（回 True）。狀態變了照樣執行——
        以前只比技能與參數，換了容器同樣的指令被擋、交回別的容器的結果（s4 擋 9 次、7 次是之後換過容器或那一步因為沒有目標容器而失敗，
        設計筆記 2.140）。"""
        now = self._state_now()
        prev = next((st for st in job["steps"] if st["skill"] == skill and st["sig"] == how and st.get("ctx") == now), None)
        if prev:
            self._tell(job, _s("err_same", n=prev["n"], skill=skill, how=prev["how"], head=prev["head"] or "—"), f"跟第 {prev['n']} 步一樣，沒有執行")
        return bool(prev)

    def _state_now(self):
        """執行一步時的狀態（同樣的技能與參數在不同的狀態下結果不同）：工作目錄、目標容器與容器裡的目錄、ROS 2 工作區。"""
        a = self.agent
        ws = getattr(a, "current_ros2_workspace", None) or {}
        return [a.current_cwd or "", a.container_cwd or "", a.target_container or "", ws.get("container") or "", ws.get("path") or ""]

    def _contract(self, job, spec, cells):
        """表單的每一欄（{參數: {"quote", "value"}}）→ ({名稱: {"value", "quote"（核對過的那一段）, "source"}}, [沒過的說明], [沒過的參數])。
        值是空的或規格的預設值（路徑寫工作目錄本身＝「.」）當成沒提到（表單列出每個參數，模型會把「沒有提到就用 .」照寫進 value）——路徑的預設值
        配的 quote 寫了別的名稱的不算，照核對交回（quote 寫的範圍不換成整個工作目錄，設計筆記 2.70）；
        工作目錄底下的絕對路徑先換成相對的（composite.unmentioned、relative）。原文要在這個 session 給模型看過的字裡：照 quote 核對沒過的，原文開頭是
        程式的標題（_LABEL）就拿掉標題再核對一次，再拿值本身當原文核對一次（值就在原文裡就收，composite.own_quote；設計筆記 2.69）。範圍是 path 的
        技能的搜尋字還是沒過的，最後數要搜的範圍裡有沒有（_scope_hits：每一個都有才收，出處寫 scope；檔名寫法不數；設計筆記 2.71、2.72）。要讀的那一份
        （沒有預設值的路徑）只寫了上層、或上層與名稱寫在同一段，抄的原文寫「<a> 的 <b>」的，照補路徑的做法找到剛好一份就換成那一份（_doc_of，記 given、of；
        設計筆記 2.74）。都沒過的交回，說明照模型抄的 quote 寫（沒抄 quote 的寫明沒抄原文）。"""
        params, problems, later = {}, {}, []
        scope = composite.scope_param(spec)
        for p in spec["parameters"]:
            cell = cells.get(p["name"])
            if not cell:
                continue
            quote = composite._unquote(cell["quote"])
            given = composite.relative(p, composite._unquote(cell["value"]), job["cwd"])
            if composite.unmentioned(p, given, quote, job["cwd"]):
                continue
            value, why = (composite.verify_param(p, quote, given, job["sources"]) if quote
                          else (None, _s("reject_no_quote", name=p["name"], value=given)))
            for again in [x for x in (_LABEL.sub("", quote, count=1), composite.own_quote(p, given)) if x and x != quote] if why else []:
                value2, why2 = composite.verify_param(p, again, given, job["sources"])
                if not why2:
                    quote, value, why = again, value2, None
                    break
            of = self._doc_of(job, p, quote, given, value)
            if of:
                params[p["name"]] = {"value": of[0], "quote": quote, "source": "contract", "given": given, "of": of[1]}
            elif why and scope and composite.scope_items(p, given):
                later.append((p, quote, given, why))
            elif why:
                problems[p["name"]] = why
            elif value is not None:
                params[p["name"]] = {"value": value, "quote": quote, "source": "contract"}
                if p["type"] == "path" and value != composite.plain_path(given):
                    params[p["name"]]["given"] = given      # 程式只留了原文裡的名稱（composite._name_only）：結果裡寫明
        for p, quote, given, why in later:
            hits = None if scope in problems else self._scope_hits(job, p, given, params, scope)
            if hits is None:
                problems[p["name"]] = why
            else:
                params[p["name"]] = {"value": composite.words_of(given) if p["type"] == "words" else given, "quote": quote, "source": "scope",
                                     "hits": hits}
        bad = [p["name"] for p in spec["parameters"] if p["name"] in problems]
        return params, [problems[k] for k in bad], bad

    def _scope_hits(self, job, p, value, params, scope):
        """原文沒有的搜尋字：程式數要搜的範圍裡有沒有（composite.scope_items 的每一個；原文裡有的那一個不數）→ {每一個: 筆數}，有一個是 0 就回
        None。範圍＝同一張表單核對過的 path（沒提到、或工作目錄裡還找不到——執行時才照 fetch 查——用工作目錄）與骨架搜尋時的 files、exclude；
        照 search_text 照字面、不分大小寫數幾行（設計筆記 2.71、2.72）。範圍裡有這個 agent 自己的 logs（工作目錄就是它的專案）時不數 logs：
        模型剛填的表單已經記在裡面，會數到它自己寫的字。"""
        root = job["cwd"] or "."
        if not os.path.isdir(root):
            return None
        where = os.path.join(root, (params.get(scope) or {}).get("value") or ".")
        where = where if os.path.exists(where) else root
        inc = (params.get("files") or {}).get("value")
        exc = list((params.get("exclude") or {}).get("value") or [])
        own = os.path.abspath(os.path.join(self.agent.script_dir, "logs"))
        if own.startswith(os.path.abspath(where).rstrip("/") + "/"):
            exc.append(os.path.basename(own))
        out = {}
        for x in composite.scope_items(p, value):
            if composite._in_source(x, job["sources"], p["type"]):
                continue
            n = self._count(f"數「{x}」在範圍裡有沒有（參數 {p['name']}：原文沒有）",
                            [x, where, "-F", "-l"] + (["--include", inc] if inc else []) + (["--exclude-dir", "|".join(exc)] if exc else []))
            if not n:
                return None
            out[x] = n
        return out

    def _count(self, goal, args):
        """程式照 search_text 數一次（composite.Runner.count：不交給修正的模型、讀收據的筆數）。"""
        return composite.Runner(self.agent).count(goal, args)

    def _doc_of(self, job, p, quote, given, value):
        """要讀的那一份（沒有預設值的路徑：doc_lookup 的 doc）只寫了上層、或上層與名稱寫在同一段，抄的原文（在原文裡）寫「<a> 的 <b>」（composite.path_of）
        → 照補路徑的做法找 <a>/<b>（fetch：檔名是 <b>.md、路徑裡有 <a>），剛好一份 → (那一份的路徑, 原文的那一段)；不然 None，照原本的核對（只寫上層的
        照舊用整個上層、同一段兩個名稱的照舊交回）。e4b 文件題 doc 只寫套件的 o～r 16 次：用整個套件當要讀的文件，詞一般的就讀不到那一行（設計筆記 2.74）。"""
        if p["type"] != "path" or "default" in p or not p.get("fetch") or not quote or not composite._in_source(quote, job["sources"], p["type"]):
            return None
        got = composite.path_of(quote, given)
        if not got or got[0] == value:
            return None
        found = self._find(job, p, got[0])
        return (found[0], got[1]) if len(found) == 1 else None

    def _find(self, job, p, value):
        """程式照 fetch 找一次（composite.Runner.find：不交給修正的模型）→ 候選（相對於工作目錄）。"""
        return composite.Runner(self.agent).find(job["cwd"], p, value)

    def _composite(self, job, parsed, domain, name, params, how):
        """執行有骨架的技能（parsed：選技能那一輪的 thought、reply），每個節點的結果接進對話、記一步（連同執行時的狀態 ctx，_same）。"""
        ctx = self._state_now()
        res = composite.Runner(self.agent, fixer=self.fixer, note=lambda t: self._note(job["id"], t)).run(domain, name, params)
        lines = [_s("composite_status", status=composite.STATUS_TEXT[res["status"]], note=f"（{res['note']}）" if res["note"] else "")]
        for sw in res["switched"]:
            lines.append(_s("composite_switched", fallback=sw["fallback"], frm=sw["from"], to=sw["to"]))
        for fb in res["fallbacks"]:
            if fb.get("result") == "replanned":
                lines.append(_s("composite_fallback", say=fb["say"]))
        lines += [_s("composite_of", name=k, given=v["given"], value=v["value"], of=v["of"]) if v.get("of")
                  else _s("composite_kept", name=k, given=v["given"], value=v["value"]) for k, v in params.items() if v.get("given")]
        for a in res["auto_filled"]:
            lines.append(_s("composite_filled", name=a["param"], given=a["given"], value=a["value"]))
        if res["need"]:
            cands = "；".join(res["need"].get("candidates") or [])
            lines.append(_s("composite_need", question=res["need"]["question"], candidates=_s("composite_candidates", candidates=cands) if cands else ""))
        totals, trid = self._totals(res)
        parts, rids, summarized = ["\n".join(lines + ([totals] if totals else []))], [trid] if trid else [], False
        for o in res["outputs"]:
            title = o["report"] or o["why"] or o["node"]
            head = _s("output_head", title=title, tool=o["tool"], args=" ".join(o["args"]), state=o["state"],
                      rid=f"（#{o['result_id']}）" if o["result_id"] else "")
            if not o["result_id"]:
                parts.append(head + (f"\n{o['reason']}" if o["reason"] else ""))
                continue
            rids.append(o["result_id"])
            content, cut = self._shown(job, o["result_id"], {"thought": parsed["thought"], "reply": parsed["reply"],
                                                            "action": self._action(o["tool"], " ".join(o["args"]))})
            summarized = summarized or cut
            parts.append(head + "\n" + content)
        step = {"skill": name, "kind": "composite", "params": params, "args": "", "how": how, "sig": how, "ctx": ctx, "thought": parsed["thought"],
                "reply": parsed["reply"], "status": res["status"], "result_ids": rids, "totals": trid, "head": composite.STATUS_TEXT[res["status"]],
                "summarized": summarized,
                "composite": dict({k: res[k] for k in ("skill", "switched", "fallbacks", "auto_filled", "need", "note", "edg_jobs")},
                                  outputs=[{k: o[k] for k in ("node", "tool", "args", "state", "result_id")} for o in res["outputs"]])}
        self._record(job, step, "\n\n".join(parts))

    def _totals(self, res):
        """有骨架的技能的彙整（composite.Runner._totals）存成 #編號、回報時可以當出處 → (接在技能的狀態後面的那一段, #編號)；沒有是 ("", None)。"""
        if not res.get("totals"):
            return "", None
        a, text = self.agent, "\n".join(res["totals"])
        a.last_receipt = None               # 不是腳本的輸出：軌跡不要記上一支腳本的收據
        a._record_trajectory(f"{res['skill']}_totals", [], text, a.current_cwd, a.container_cwd, a.target_container)
        if not a.last_result_id:              # 存檔失敗：照樣給它看，只是不能當出處
            return text, None
        return _s("composite_totals", rid=a.last_result_id, text=text), a.last_result_id

    def _shown(self, job, rid, step):
        """一份存檔 → (交給模型的文字, 有沒有提煉)：門檻內原文，太長的提煉（錨點是子目標與項目；照收據把行號對到檔案）；開頭寫存檔編號。"""
        path = self.agent.result_file_path(rid)
        text = "\n".join(_results_common.read_body(path)[1]) if path else ""
        self.agent.last_result_id, self.agent.last_result_file = rid, os.path.basename(path) if path else None
        content = _content_for_context(text, self.agent.count_tokens(text), self.agent, use_summary=TOOL_SUMMARY_DEFAULT, step=step,
                                       anchor=self._anchor(job), sub=True)
        return _s("result_id", rid=rid) + "\n" + content, content != text

    def _action(self, tool, args):
        script = self._script_of(tool)
        return {"command": f"scripts/{script}" if script else tool, "args": args}

    def _script_of(self, tool):
        try:
            with open(os.path.join(self.agent.tools_dir, f"{tool}.md"), encoding="utf-8") as f:
                return skill_spec.script(f.read(), tool)
        except OSError:
            return None

    def _tool(self, job, pending, approved=False, output=None, guarded=False):
        """執行一個工具（output 給了＝使用者沒有同意，不執行）；結果接進對話、記一步（連同執行前的狀態 ctx，_same）。"""
        action = self._action(pending["skill"], pending["args"])
        ctx = self._state_now()
        denied = output is not None
        if not denied:
            _, tools = self._available(job)
            self.agent._sub_allowed = {"domain": "、".join(job["domains"]), "tools": set(tools)}
            try:
                output = self.agent._run_tool_once({"action": action, "thought": "", "reply": "", "valid": True}, approved) or ""
            finally:
                self.agent._sub_allowed = None
        rid = None if denied else self.agent.last_result_id
        status = "DENIED" if denied else "ERROR" if output.lstrip().startswith("[ERROR]") else "PASS"
        content = output
        if not denied:
            content = _content_for_context(output, self.agent.count_tokens(output), self.agent, use_summary=TOOL_SUMMARY_DEFAULT,
                                           step={"thought": pending["thought"], "reply": pending["reply"], "action": action},
                                           anchor=self._anchor(job), sub=True)
        summarized = content != output
        if rid:
            content = _s("result_id", rid=rid) + "\n" + content
        how = " ".join(pending["args"].split())
        step = {"skill": pending["skill"], "kind": "tool", "params": {}, "args": pending["args"], "how": how or "—", "sig": how, "ctx": ctx,
                "thought": pending["thought"], "reply": pending["reply"], "status": status, "result_ids": [rid] if rid else [],
                "head": output.strip().splitlines()[0][:200] if output.strip() else "", "summarized": summarized,
                "guard": {"approve": not denied} if guarded else None}
        self._record(job, step, content)
        if status == "ERROR":
            self._unreachable(job, pending["skill"], output)

    def _record(self, job, step, content):
        step.update(n=len(job["steps"]) + 1, time=_now())
        shown = _s("step_head", n=step["n"], skill=step["skill"], how=step["how"]) + "\n" + content
        job["steps"].append(step)
        job["sources"] += "\n" + shown
        job["messages"].append({"role": "user", "content": tool_result_message(shown, self._action(step["skill"], step["args"]))})
        job["updated"] = _now()
        self.store.save(job)
        self._note(job["id"], f"🧭 第 {step['n']} 步：{step['skill']}（{step['how'][:80]}）→ {step['status']}"
                   + (f"（{'、'.join('#' + str(r) for r in step['result_ids'])}）" if step["result_ids"] else ""))

    def _wait(self, job, pending, guard):
        need = {"kind": "guard", "question": self.agent.guard_prompt_text(guard), "command": guard.get("command", ""), "guard": guard,
                "pending": pending, "candidates": []}
        job["asked"].append({"kind": "guard", "question": need["question"], "command": need["command"], "step": len(job["steps"]) + 1, "time": _now()})
        job.update(status="need_user", need_user=need, updated=_now())
        self.store.save(job)
        self._note(job["id"], f"🧭 要問使用者（確認關卡）：{need['command'][:100]}")

    # ---------------------------------------------------------------- report：回報
    def _report_state(self, job, parsed):
        """回報：第一次回報裡還沒查清楚的地方由程式寫成問句交回一次（回 None）；交辦帶著限制時先交回對照限制（回 None）；核對沒過的交回修
        一次（回 None）；過了或修過一次的收尾（回 job）。"""
        if not parsed["answers"]:
            self._tell(job, _s("err_empty_report"), "回報沒有寫 answers")
            return None
        job["last_report"] = {"answers": parsed["answers"], "reply": parsed["reply"]}     # 之後用到上限時照它收尾（_end）
        checks = job.setdefault("gap_checks", [])           # 每一次看寫了幾句
        if len(checks) < DOMAIN_GAP_CHECKS_MAX and (not checks or checks[-1]):
            # 還沒查清楚的地方（常數沒寫值、屬性鏈、自己寫了查不到、引用的那一行…）寫成具體的問句、照項目分組交回（框架討論紀錄第 55 輪，gaps.py）——
            # 重播量過：照線索寫的問句模型會接著查，籠統的「都查清楚了嗎」幾乎沒用。第一次回報看一次；交回過的，下一次回報再看一次、只問新的
            # （同樣的問句、同一項的同一種問句不再問）：往下一層（第 56 輪：第一次交回之後的回報停在「是傳進來的」，下一層的線索這時才看得到）。
            # 寫不出問句的照舊往下，之後不再看
            asked = job.setdefault("gaps", [])
            archives = self._archives(job)
            found = [(r, k, q) for r, k, q in gaps.questions(job["items"], parsed["answers"],
                                                             [answers.read(p) for _, p in archives], job["cwd"],
                                                             whole=self._whole_doc_refs(job, parsed["answers"], archives), question=job["question"],
                                                             receipts=[answers.load_json(p[:-3] + ".receipt.json") or {} for _, p in archives])
                     if q not in {g["question"] for g in asked} and (r, k) not in {(g["rule"], g["item"]) for g in asked}]
            checks.append(len(found))
            asked += [{"rule": r, "item": k, "question": q, "round": len(checks)} for r, k, q in found]
            if found:
                self._tell(job, gaps.message(job["items"], found), f"回報裡還沒查清楚的 {len(found)} 處寫成問句：照項目交回（第 {len(checks)} 次）")
                return None
        if job.get("constraints") and not job.get("report_constraints_asked"):
            # 交辦帶著限制：回報之前先交回一次、列出限制的原話（框架討論紀錄第 50 輪的（Da）；第一則訊息不放限制，L1）——實測「引用規格書的編號」
            # 放在限制時，26b 回答寫了內容、沒寫編號的一半（設計筆記 2.93）
            job["report_constraints_asked"] = True
            self._tell(job, _s("report_constraints", constraints="\n".join(f"- {c}" for c in job["constraints"])),
                       "回報之前對照交辦的限制：交回一次")
            return None
        problems = self._problems(job, parsed["answers"])
        if problems and not job["nudged"]:
            job["nudged"] = True
            rows = [prompt_files.load("harness/domain.md", "answers_problem", k=k, item=job["items"][k - 1], why="；".join(w))
                    for k, w in sorted(problems.items())]
            self._tell(job, _s("answers_fix", problems="\n".join(rows)), f"回報有 {len(problems)} 項沒有通過核對，交回修一次")
            return None
        return self._finish(job, "done", reply=parsed["reply"], answered=parsed["answers"], problems=problems)

    def _whole_doc_refs(self, job, given, archives):
        """回答的出處只寫了整份 #N、#N 是在一份文件裡搜尋的結果（answers.doc_search）、這一項沒有寫到行的出處 → {項目: (#編號, 文件的檔名)}
        （gaps 的 R8：問是哪一行，使用者看到的回答會附那一行的原文——框架討論紀錄第 60 輪）。"""
        docs = {str(r): f for r, p in archives for f in [answers.doc_search(p)] if f}
        out = {}
        for a in given or []:
            k, refs = a.get("item"), [str(r) for r in a.get("refs") or []]
            if a.get("status") != "answered" or not (isinstance(k, int) and 1 <= k <= len(job["items"])):
                continue
            if any(self._cited(job, r, archives, a.get("text") or "", refs)[0] == "line" for r in refs):
                continue
            ids = [m.group(1) for m in (answers.ID.search(r) for r in refs) if m and m.group(1) in docs]
            if ids:
                out[k] = (ids[0], os.path.basename(docs[ids[0]]))
        return out

    def _archives(self, job):
        """這個 session 的結果：[(#編號, 存檔的路徑)]。"""
        out = []
        for st in job["steps"]:
            for rid in st.get("result_ids") or []:
                path = self.agent.result_file_path(rid)
                if path:
                    out.append((rid, path))
        return out

    def _cited(self, job, ref, archives, text="", refs=()):
        """一個出處 → (種類, 對到的行, 那幾段的文字, 行號)：#編號 要是這個 session 的存檔；檔案:行號 要在它們的收據裡（那一行由程式從檔案讀）
        或是交辦時程式給的行（job 的 given：系統推來的事件的已知與附上的紀錄，那幾行的原文就是那一段，框架討論紀錄第 2 節〈第 28 步：第 4 步量完之後
        （定案）〉）；#編號加行號（#2: 595）、只寫行號的照收據對到 檔案:行號（answers.archive_lines，框架討論紀錄第 60 輪；行號是檔案的還是存檔原文的，
        兩種讀到不同的行時照這一項的回答 text 選，第 60 輪（續））；沒有檔案的結果（查 API 拿到的）裡的行、#編號: 那一行的內容換成 #N 原文第 k 行
        （數法照這一項的 text 與全部的出處 refs 一起選；answers.result_row 讀，規劃書 4.3 第 1 步）；#編號 是有骨架的技能的彙整時，那幾段加上
        同一步的其他結果（_totals_sources，第 61 輪）。"""
        got = answers.result_row(ref, archives)
        if got:
            return got
        m = answers.CITE.search(ref)
        if m:
            path, first, last = answers.span(m)
            rows, texts = answers.rows_from_archives([p for _, p in archives], path, first, last, job["cwd"])
            more, shown = answers.given_rows(job.get("given"), path, first, last, job["cwd"])
            rows, texts = rows + more, texts + shown
            return ("line" if rows else "unknown"), rows, texts, list(range(first, last + 1))
        lines = answers.archive_lines(ref, archives, job["cwd"], text, refs)
        if lines:
            return answers.merged([self._cited(job, c, archives) for c in lines])
        m = answers.ID.search(ref)
        if m:
            hit = [p for r, p in archives if str(r) == m.group(1)]
            if not hit:
                return "unknown", [], [], []
            return "id", [], [answers.read(p) for p in hit[:1] + self._totals_sources(job, m.group(1), archives)], []
        return "form", [], [], []

    @staticmethod
    def _totals_sources(job, rid, archives):
        """#rid 是有骨架的技能的彙整（那一步記的 totals）→ 同一步的其他結果的存檔路徑：彙整只有數量，每一處的原文在那幾份，也是模型在同一份
        工具結果裡看到的（框架討論紀錄第 61 輪）；不是彙整回 []。"""
        for st in job["steps"]:
            if st.get("totals") is not None and str(st["totals"]) == rid:
                ids = {str(r) for r in st["result_ids"]} - {rid}
                return [p for r, p in archives if str(r) in ids]
        return []

    def _problems(self, job, given, items=None):
        """回答的每一項跟引用的結果對不對得起來 → {項目: [說明]}；items：given 照哪幾項寫（沒給是交辦單的項目；照手冊做的一份一份對）。"""
        archives = self._archives(job)
        # 讀過的結果：這個 session 的存檔，加上交辦時程式給的行（已知與附上的紀錄）——照原文寫的事實照樣要在引用的那一行（exact_facts）
        source = "\n".join([answers.read(p) for _, p in archives] + list(job.get("given") or []))
        problems = answers.answer_problems(items or job["items"], given, lambda ref, text="", refs=(): self._cited(job, ref, archives, text, refs),
                                           self._allowed(job), source,
                                           unknown=lambda ref: self._ref_unknown(job, ref, archives), known=bool(job.get("known")),
                                           locate=lambda token: answers.rows_with(archives, token, job["cwd"], job.get("given")))
        for k, why in list(self._stale_refs(given).items()) + list(self._other_source(job, given).items()):
            problems.setdefault(k, []).append(why)
        return problems

    def _other_source(self, job, given):
        """一句話說到兩個地方的東西（job 的 sides）：回答說到另一個領域管的東西（例：「容器」），出處卻都是查名字那個領域的（那台車在不在線）→ {項目: 說明}，
        交回改（框架討論紀錄〈再確認〉：「<車> 的容器有在跑嗎？」查不到那個容器，拿「<車> 在線」答成容器在跑）。出處裡有一筆不是名字那個領域查的、沒說到那個東西的不管。"""
        sides = job.get("sides")
        if not sides:
            return {}
        d = self.reg["domains"][sides["home"]]
        made = {str(r): st["skill"] for st in job["steps"] for r in st.get("result_ids") or []}
        out = {}
        for a in given or []:
            ids = [m.group(1) for m in (answers.ID.match(str(r).strip()) for r in a.get("refs") or []) if m]
            text = "".join((a.get("text") or "").split()).casefold()
            if a.get("status") == "answered" and ids and all(made.get(i) in d["tools"] or made.get(i) in d["skills"] for i in ids) \
                    and any("".join(w.split()).casefold() in text for w in sides["words"]):
                out[a["item"]] = _s("why_other_source", words="」、「".join(sides["words"]), refs="、".join(f"#{i}" for i in dict.fromkeys(ids)),
                                    home=composite.domain_label(d), names=sides["names"])
        return out

    def _stale_refs(self, given):
        """回報的出處引用了這一回合之前存的即時狀態、動作的紀錄、存檔之後改過的檔案（看舊存檔的衍生輸出照它讀的那幾份算；
        _results_common.stale_facts）→ {項目: 說明}：問的是現在的狀態要重新執行工具查、問的是當時的要寫明（框架討論紀錄第 42 輪的 D3）。"""
        first, d, session = getattr(self.agent, "_turn_first_id", None), self.agent.results_dir(), getattr(self.agent, "session_id", None)
        out = {}
        for a in given or []:
            facts = []
            for ref in a.get("refs") or []:
                m = answers.ID.match(str(ref).strip())      # 「#12」「#12:5」都算
                path, err = _results_common.resolve_result(m.group(1), d, session=session) if m else (None, "x")
                if path and not err:
                    facts += [f for f in _results_common.stale_facts(path, first, d, session) if f not in facts]
            if facts:
                out[a["item"]] = _s("why_stale", facts="；".join(facts))
        return out

    @staticmethod
    def _ref_unknown(job, ref, archives):
        """出處對不到的說明：#N 不是這個 session 的存檔、但某一份存檔的收據裡有某個檔案的第 N 行（answers.line_owners）→ 寫明是哪個檔案的
        第 N 行、在哪一份存檔，出處怎麼寫（框架討論紀錄第 31 輪）；其他照舊。"""
        m = answers.ID.fullmatch(str(ref).strip())
        owners = answers.line_owners(archives, int(m.group(1)), job["cwd"]) if m else []
        if not owners:
            return _s("why_ref_unknown", ref=ref)
        n = int(m.group(1))
        return _s("why_ref_line", ref=ref, n=n, ids="、".join(f"#{r}" for r, _ in archives),
                  where="、".join(f"#{r} 裡 {p} 的第 {n} 行" for r, p in owners[:3]), cite=f"{owners[0][1]}:{n}")

    @staticmethod
    def _must(job):
        """回報時一定要答的項目：附上了已知（系統推來的事件，pushed.py）時，要建議的項目——已知就是根據，schema 不給它查不到
        （框架討論紀錄第 2 節〈第 28 步：分好已知量完之後（定案）〉）。其他交辦沒有。"""
        return [k for k, it in enumerate(job["items"], 1) if answers.ADVICE.search(it)] if job.get("known") else []

    @staticmethod
    def _allowed(job):
        """回答的核對裡本來就有、不用在出處裡找的字：使用者的話（這一則與前文裡的）、子目標、項目。前文裡當時的回覆不算——答案要是這次查到的。
        交辦時給了 allowed 的（系統推來的事件）用它代替問題整則：問題裡附上的紀錄寫到要在引用的行裡。"""
        head = job["question"] if job.get("allowed") is None else job["allowed"]
        return "\n".join([head, job["goal"], job.get("looked") or ""] + job["items"] + [x["user"] for x in job["earlier"]])

    def _finish(self, job, status, note="", reply="", answered=None, problems=None):
        problems = problems or {}
        job.update(status=status, need_user=None, updated=_now(), answers=answered or [], problems={str(k): v for k, v in problems.items()})
        report = self._report(job, note, reply, problems)
        self.store.write(job["id"], "report.md", report)
        job["result"] = {"status": status, "note": note, "report": report, "sources": [r for r, _ in self._archives(job)]}
        self.store.save(job)
        self._note(job["id"], f"🧭 領域 session 結束：{STATUS_TEXT[status]}" + (f"（{note[:100]}）" if note else ""))
        return job

    def _report(self, job, note, reply, problems):
        lines = [f"# 領域 session 的結果：{STATUS_TEXT[job['status']]}", f"- 問題：{job['question']}"]
        if job["goal"] != job["question"]:
            lines.append(f"- 子目標：{job['goal']}")
        lines += [f"- 要回答的項目 {k}：{x}" for k, x in enumerate(job["items"], 1)]
        if job["previous"]:
            lines.append(f"- 第 {job['attempt']} 次交辦（之前：" + "；".join(f"第 {p.get('n')} 次 {p.get('status_text') or '—'}" for p in job["previous"]) + "）")
        labels = [composite.domain_label(self.reg["domains"][d]) if d in self.reg["domains"] else d for d in job["domains"]]
        lines.append(f"- 領域：{'、'.join(labels) or '（沒有選）'}；用了 {len(job['steps'])} 個技能")    # 報告給主 session：不寫識別名稱
        if note:
            lines.append(f"- 說明：{note}")
        if reply:
            lines.append(f"- 總結：{reply}")
        lines += ["", "## 每一項的回答（領域 session 寫的；出處由程式核對）"] + self.answer_lines(job, problems)
        lines += ["", "## 做了哪些步驟"]
        for st in job["steps"]:
            rids = "、".join(f"#{r}" for r in st["result_ids"])
            if st["status"] == "DENIED":
                lines.append(f"{st['n']}. {st['skill']}（{st['how']}）→ 使用者沒有同意（確認關卡），沒有執行")
            else:
                lines.append(f"{st['n']}. {st['skill']}（{st['how']}）→ {st['head']}" + (f"（{rids}）" if rids else "")
                             + ("（使用者同意）" if st.get("guard") else ""))
        if not job["steps"]:
            lines.append("（沒有用任何技能）")
        return "\n".join(lines)

    def answer_lines(self, job, problems=None):
        """每一項的回答（報告與系統推來的事件的回覆共用，pushed.py）：答到的附出處（#2: 595 列成對到的 檔案:行號）與那一行的原文、查不到的寫原因、
        沒有通過核對的標出來。problems：{項目編號: [原因]}，沒給就用 job 記的。"""
        if problems is None:
            problems = {int(k): v for k, v in (job.get("problems") or {}).items()}
        got = {a["item"]: a for a in job["answers"] if 1 <= a["item"] <= len(job["items"])}
        archives, lines = self._archives(job), []
        for k, item in enumerate(job["items"], 1):
            a = got.get(k)
            if a is None:
                lines.append(f"{k}. {item}：（沒有回答）")
            elif a["status"] == "not_found":
                lines.append(f"{k}. {item}：{no_answer(a['text'])}")
            else:
                cites = answers.expand_refs(a["refs"], archives, job["cwd"], a["text"])
                added = {answers.ref_label(r) for r in a.get("program_refs") or []}     # 程式補上的出處標出來（answers.answer_problems，設計筆記 2.180）
                refs = list(dict.fromkeys(answers.ref_label(r) + ("（程式補上）" if answers.ref_label(r) in added else "") for r in cites))
                lines.append(f"{k}. {item}：{a['text']}" + (f"（出處：{'、'.join(refs)}）" if refs else ""))
                quotes = []
                for ref in cites:
                    kind, rows, _, _ = self._cited(job, ref, archives)
                    quotes += [r for r in rows[:1] if kind == "line" and r not in quotes]
                lines += [f"   > {q}" for q in quotes[:DOMAIN_QUOTE_LINES]]
            if k in problems:
                lines.append(f"   ⚠️ 沒有通過核對：{'；'.join(problems[k])}")
        return lines

    # ---------------------------------------------------------------- 模型
    def _ask(self, job, schema, parse, form=None):
        """模型一次 → (parsed, 原文)。form＝填哪個技能的表單（None＝每一輪的決定：state 要是三種之一）。不是 JSON（或 state 不對）：附上那一則
        與提醒再問一次；寫到字串上限被截斷：不執行，接提醒再問一次；模型的服務因為一直重複同一段中止（REPEAT_ABORT）：提醒寫明原因再問一次
        （工具的表單另外提醒不要用 "" 佔位：s6、s7 的 16 次中止都是 api_query 的表單把可以不寫的位置都寫成 ""、停不下來）。
        兩次都不行回 (None, 原文)。每次呼叫記進 calls.jsonl（送出的最後一則與回覆）。"""
        msgs = self._fit(job)
        model = DOMAIN_MODEL or self.agent.model
        raw = ""
        for attempt in range(2):
            t0, err = time.time(), None
            try:
                res = self.agent._timed_chat("domain_step", model=model, messages=msgs, format=schema,
                                             options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
                raw = (res["message"]["content"] or "").strip()
            except ModelDown:
                raise
            except Exception as e:   # noqa: BLE001  模型呼叫失敗：當成沒有回覆
                raw, err = "", f"{type(e).__name__}: {e}"
            parsed = parse(raw)
            ok = parsed is not None and (form is not None or bool(parsed["state"]))
            cut = parsed["cut"] if ok else []
            error = None if ok and not cut else err or ("寫到長度上限被截斷：" + "、".join(cut) if cut else
                                                         "回覆不是表單的 JSON 或是空的" if form else "回覆不是 JSON、是空的，或 state 不是三種之一")
            self.store.append(job["id"], "calls.jsonl", {"turn": job["turns"] + (0 if form else 1), "form": form, "model": model,
                                                         "user": msgs[-1]["content"], "response": raw, "error": error,
                                                         "ms": round((time.time() - t0) * 1000)})
            if ok and not cut:
                return parsed, raw
            if cut:
                msgs = msgs + [{"role": "user", "content": _s("cut", fields="、".join(cut))}]
                continue
            if err and REPEAT_ABORT in err:
                tool = form and not (job.get("form") or {}).get("composite")
                note = _s("retry_repeat_tool" if tool else "retry_repeat")
            else:
                note = _s("retry_form" if form else "retry")
            msgs = msgs + [{"role": "assistant", "content": raw}, {"role": "user", "content": note}]
        return None, raw

    def _fit(self, job):
        """送給模型的對話：system prompt＋存著的對話，最後一則接上領域 session 的動態區（build_domain_tail：工作目錄、目標容器、ROS 2 Workspace、
        選的領域在背景追的…；主 session 的先前的東西的目錄不接，〈role〉拆乾淨；系統推來的事件（附了已知）不接在追的：那條路看的是推來的那一行）。
        超過硬水位時，舊的結果換成存檔編號（最新 _KEEP_RESULTS 份不動；存著的對話不改）。"""
        msgs = [{"role": "system", "content": job["system"]}] + [dict(m) for m in job["messages"]]
        msgs[-1]["content"] += "\n\n" + self.agent.build_domain_tail(() if job.get("known") else job["domains"])
        results = [i for i, m in enumerate(msgs) if m["role"] == "user" and m["content"].startswith("[tool result]")]
        size = sum(self.agent.count_tokens(m["content"]) for m in msgs)
        for k, i in enumerate(results[:-_KEEP_RESULTS] if len(results) > _KEEP_RESULTS else []):
            if size <= TOKEN_THRESHOLD:
                break
            st = job["steps"][k] if k < len(job["steps"]) else {}
            short = tool_result_message(_s("cleared", n=st.get("n", k + 1), rid="、".join(map(str, st.get("result_ids") or [])) or "—",
                                           head=st.get("head", "")))
            size -= self.agent.count_tokens(msgs[i]["content"]) - self.agent.count_tokens(short)
            msgs[i] = {"role": "user", "content": short}
        return msgs

    # ---------------------------------------------------------------- 給模型看的字
    def _system(self):
        rows = [_s("domain_entry", name=n, title=d["title"], intro=" ".join(d["intro"].split())) for n, d in self.reg["domains"].items()]
        return _s("system", domains="\n".join(rows) or "—", reselect=DOMAIN_RESELECT_MAX, steps=DOMAIN_STEPS_MAX,
                  memory=self.agent.load_long_term_memory())

    def _first(self, job):
        items = "\n".join(f"{k}. {x}" for k, x in enumerate(job["items"], 1))
        prev = ""
        if job["previous"]:
            rows = [_s("previous_attempt", n=p.get("n"), steps=p.get("steps") or "—", status=p.get("status_text") or "—",
                       note=f"（{p['note']}）" if p.get("note") else "") for p in job["previous"]]
            prev = _s("previous", count=len(job["previous"]), attempts="\n".join(rows))
        ctx, context = job["context"], ""
        if ctx:
            context = (_s("context", turns=ctx["shown"]) if ctx["result_id"] is None
                       else _s("context_archived", rid=ctx["result_id"], shown=ctx["shown"]))
        own = job.get("own") or {}
        mine = _s("own_files", files="、".join(own["files"])) if own.get("files") else _s("own_other") if own.get("both") else ""
        looked = _s("looked", text=job["looked"]) if job.get("looked") else ""
        return _s("first", goal=job["goal"], items=items, question=job["question"], looked=looked, context=context, previous=prev, own=mine)

    def _context(self, job):
        """【前文】：這一則之前的對話（job["earlier"]）。跟工具結果進上下文一樣：門檻（TOOL_RESULT_TOKEN_THRESHOLD）內照原文；超過的存成一份
        存檔（dispatch_context）、照錨點提煉（turn._content_for_context）→ {"text", "shown", "result_id", "tokens"}；沒有前文回 None。"""
        if not job["earlier"]:
            return None
        a = self.agent
        text = "\n".join(_s("context_turn", user=x["user"], reply=x["reply"] or "—") for x in job["earlier"])
        tokens = a.count_tokens(text)
        if tokens <= TOOL_RESULT_TOKEN_THRESHOLD:
            return {"text": text, "shown": text, "result_id": None, "tokens": tokens}
        a._record_trajectory("dispatch_context", [], text, a.current_cwd, a.container_cwd, a.target_container)
        rid = a.last_result_id
        shown = _content_for_context(text, tokens, a, use_summary=TOOL_SUMMARY_DEFAULT, step={}, anchor=self._anchor(job), sub=True)
        return {"text": text, "shown": shown, "result_id": rid, "tokens": tokens}

    @staticmethod
    def _param_rows(spec, only=None):
        """有骨架的技能的參數，每個一行（名稱、種類、必填或沒提到時怎麼辦、意思）；only＝只列這幾個（交回重填時）。技能清單與表單共用。"""
        kinds = {"name": _s("type_name"), "text": _s("type_text"), "path": _s("type_path"), "glob": _s("type_glob"),
                 "names": _s("type_names"), "words": _s("type_words")}
        rows = []
        for p in spec["parameters"]:
            if only is not None and p["name"] not in only:
                continue
            common = {"name": p["name"], "kind": kinds[p["type"]], "desc": p["desc"]}
            if p.get("required"):
                rows.append(_s("param_required", **common))
            elif "default" in p:
                rows.append(_s("param_default", default=p["default"], **common))
            else:
                rows.append(_s("param_optional", **common))
        return "\n".join(rows) or "  —"

    def _skills_text(self, job):
        """選了領域之後交給模型的技能清單：每個領域現在做不到的（SKILLS.md 有寫才有）、〈做法〉、有骨架的技能（說明、什麼時候用、參數）、工具（索引的那一行與〈語法〉）；
        最後是共用的工具（選的領域沒有列的）。"""
        blocks, listed = [], set()
        for name in job["domains"]:
            d = self.reg["domains"][name]
            entries = []
            for sk, spec in d["skills"].items():
                entries.append(_s("composite_entry", name=sk, description=spec["meta"]["description"],
                                  when=" ".join(spec["sections"].get("什麼時候用", "").split()) or "—", params=self._param_rows(spec)))
            tools = [t for t in d["tools"] if t not in listed]
            listed |= set(tools)
            blocks.append(_s("skills_domain", name=name, title=d["title"],
                             limits=_s("skills_limits", limits=d["limits"]) + "\n" if d.get("limits") else "",
                             practice=_s("skills_practice", practice=d["practice"]) + "\n" if d.get("practice") else "",
                             composites=_s("skills_composites", entries="\n".join(entries)) + "\n" if entries else "",
                             tools=_s("skills_tools", entries=self._tool_entries(tools)) if tools else ""))
        shared = [t for t in self.reg["shared"] if t not in listed]
        if shared:
            blocks.append(_s("skills_shared", entries=self._tool_entries(shared)))
        return _s("skills", names="、".join(job["domains"]), blocks="\n\n".join(blocks))

    def _tool_entries(self, tools):
        """工具的那幾行：技能索引的說明（agent._index_lines，那一節的說明跟著工具走）加上規格〈語法〉裡 args 的寫法（_syntax：只留參數的部分）。"""
        out = []
        for ln in self.agent._index_lines(tools).split("\n"):
            m = re.match(r"^- \[([A-Za-z0-9_]+)\]", ln)
            if not m:
                out.append(ln)
                continue
            out.append(_s("tool_entry", line=ln, syntax=self._syntax(m.group(1))))
        return "\n".join(out)

    def _syntax_args(self, tool):
        """規格的〈語法〉裡每一個 `EXECUTE: scripts/x.py <參數>` 的參數部分（就是 args 要寫的）。"""
        try:
            with open(os.path.join(self.agent.tools_dir, f"{tool}.md"), encoding="utf-8") as f:
                body = skill_spec.sections(f.read()).get("語法", "")
        except OSError:
            return []
        return [m.group(1).strip() for m in _SYNTAX.finditer(body)]

    def _syntax(self, tool):
        """交給模型看的 args 寫法：〈語法〉的參數部分，最多 DOMAIN_SYNTAX_LINES 行。"""
        rows = [f"`{row}`" if row else _s("syntax_none") for row in self._syntax_args(tool)]
        return "　".join(dict.fromkeys(rows[:DOMAIN_SYNTAX_LINES])) or "—"

    @staticmethod
    def _anchor(job):
        """提煉長輸出時的「想知道什麼」：這一件事的子目標與項目（使用者的原話）；有前文時加上使用者前面的話（跟主 session 的任務線一樣）。
        背景與限制不放（框架討論紀錄第 36 輪的 L1：只在主 session 那一邊用）。"""
        earlier = [x["user"] for x in job["earlier"]]
        goal = "\n".join(x for x in (job["goal"], job.get("looked")) if x)
        return (_s("anchor", goal=goal, items="；".join(job["items"]))
                + (_s("anchor_earlier", words="；".join(earlier)) if earlier else ""))

    def _note(self, jid, text):
        """進度：印出、記進 events.jsonl、交給畫面（progress_callback）。"""
        print(text)
        self.store.append(jid, "events.jsonl", {"text": text})
        cb = getattr(self.agent, "progress_callback", None)
        if cb:
            try:
                cb(text)
            except Exception:   # noqa: BLE001  畫面的問題不能中斷執行
                pass
