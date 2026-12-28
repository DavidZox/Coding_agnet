"""第一關（框架討論紀錄第 5 節〈role〉；2026-12-20 第三版：主 session 是第一層）：人說的每一句，程式先做它確定的（「/」開頭與按鈕在網頁、CLI
前面已經接走；在等「對嗎？」時回的在這裡——整句是手冊的字程式直接照做，不是的另外叫一次 AI 判對、不對、說了別的：對不對站 agree.py，第一百一十一次），
剩下的由主 session 在同一段對話裡第一次回覆時先挑對話手冊的一種，程式照它挑的做——
不照 reply 說的做（「我會通知你」不會變成真的設了：程式看的是挑了領域、有交辦單）。不另外叫看不到這段對話的 AI（使用者 12-20：上下文斷裂）。
- 對話手冊（skills_system/<CONVERSATION_DIRNAME>/<HANDBOOK_NAME>，知識文件通用的讀法 knowledge.py）與對話知識拓樸（convmap.py）：寫錯的指出哪一節（parse、load）。
  第一關的做法只有 ACTIONS 那幾種，「交辦」「列按鈕」各一節；程式與非預期的那幾節（名稱程式認得：FIXED）一定要有；「照地圖回」的那一種寫「要看」
  （拓樸的哪幾節，程式核對連得到）。
- 清單（options）：手冊第一關的每一種一行（名稱：是什麼（例：…））；做法是「交辦」的那一種換成每個領域一行（領域開頭的那一句，DOMAIN.md 列的順序）。
  沒有啟用的領域（網頁「系統參數」的〈啟用的領域〉；orchestrator.with_on）照樣一行、字不變（那一行多一個程式看的 off）：AI 看到的跟全部打開時一字不差，問的是哪個領域的事
  由 AI 判，有沒有啟用由程式擋（使用者第七十六次）——只挑了關掉的，程式直接回沒有啟用（OFF：不交給領域 session、不再叫 AI、不進對話）；跟啟用的一起挑的，照啟用的做，
  答案下面由程式寫明沒有啟用的那一部分沒有查（off_note）；程式自己要交給一個領域時（往下查最新的）也先看有沒有啟用，按鈕只列啟用的；關掉的領域的名單不查。
  「主 session 自己做」也有開關（orchestrator.own_on；設定的字 DOMAINS_OWN）：關著時那一行一樣照寫、多一個 off（第八十一次）。
  放在主 session 的 system prompt（handbook_block）；動態區只有先前的東西的目錄（drawer_index：拓樸每一節現在幾行，不給內容）。
- 叫不到模型（NOMODEL、_gate_nomodel；A①，第九十三次）：要叫 AI 挑之前先問一次（model_check，網頁開的時候才接上），叫不到就不叫 AI——程式寫原因與查到的名字，
  照各領域的手冊列這一句能用的做法（handbook.offer），一顆按鈕一句「/」指令；這一句照叫不到時一樣留在對話裡。程式會的（回「對嗎？」、查名字）在它前面，照舊。
- 先查再挑：AI 看到這一句之前程式先查的（名字在各領域現在的名單上是什麼、先前的東西、背景現在在追的）在 lookup.py（檢索）；
  只挑了另一個領域的，答案下面由程式多一個「看 <名字> 現在怎樣」（_gate_side）。
- 挑（_gate_first）：主 session 的第一次回覆（schemas.first_schema：reason、pick，後面照舊 thought、reply、action）；pick 不在清單、格式不對、
  action 寫了交辦 pick 卻沒有領域（check_pick），在同一段對話裡再問一次（那一次 pick 填名稱），還是不行當「不清楚」；理由寫的是哪一行（剛好是那一行的名稱，或寫了只有
  問先前的才有的目錄裡的一節，或挑了領域、理由卻用「」寫出另一個領域的名稱）、編號卻是別行，照它寫的字（不再問；job 的 ai 記 filled：它原來填的編號）。程式在對話中間寫給主 session 的話（先查到的、再問一次、交回重挑、
  載入的先前的東西、按了領域要它寫 goal）角色都是系統（protocol.program_message；使用者 12-20：AI 才不會說成使用者說的）。
- 決定（decide）：挑一個照那一種做；挑了「問先前的」先照先前的答，挑的另一個是答不到時的下一步；挑兩個、做法一樣照那個做法（例如兩個都是領域：
  領域 session 自己會選），一個是領域的事、一個是自己做的是兩件都要做（BOTH：先交辦，報告回來主 session 做自己的那一半；話裡要寫的檔案由程式看，
  turn_guard.py），其他做法不一樣的只把那兩種列成按鈕（好幾個都像）；挑「不清楚」把其他的列成按鈕，跟另一種一起挑的照另一種做。
- 還是挑不出來（不清楚、對不到、先前的沒寫到、兩種都像），要列按鈕問人之前（_gate_known；框架討論紀錄〈先查再問〉）：名單上有這個名字的領域只有一個就直接
  交給它、好幾個只列那幾個；兩種都像、其中一個領域有，就是它。都沒有的照實寫在問人的那一句（_roster_ask：現在有哪些、讀不到）。
- 照挑的做：
  - 一般對話、自己做：第一次回覆能用就是這一回合的回覆（usable：一般對話有 reply、沒有動作；自己做用了主 session 的技能，或沒有動作、問人一句），
    不再叫主模型；不能用（寫了不該寫的動作、空的、被截斷）照舊叫一次主模型（這一輪的格式只給那一種能用的：一般對話只有 null、自己做不能交辦）。
  - 交辦：第一次回覆寫的 goal 核對名字（checked_goal：人說的名字沒掉、goal 裡的名字人說過或在先前的東西裡）——過了用 goal，沒過或空的用原話；
    程式照欄位寫交辦單（task_of：要回答的項目照原話分），ask_ai 先回這一則。名單上查到的那幾個名字是什麼（_gate_names：這一句裡的，加上 goal 補出來的——
    「它」）另外交給領域 session（_task_looked → 它的第一則訊息），不放進交辦的話：那是主 session 說的，留在對話裡它會照著編一句「系統查過…」。
  - 問先前的（_gate_recall）：程式先翻手冊「要看」的那幾節（convmap.numbered）；人說的名字那幾行沒有，再翻那幾行裡存過的結果的內容（inside）——
    都在某一筆的內容裡：交給主模型打開那幾筆（不再問一次）；一行都沒有、或有名字哪裡都沒有：答案不可能在先前的東西裡，
    在同一段對話裡交回一次重挑（附上名單上查到的，那時只收領域那幾行與不清楚；重挑不收問先前的），照重挑的做（挑不出來、挑了不清楚列按鈕問人交給哪裡查）；其他的在同一段對話裡再問一次，照那幾行答
    （schemas.recall_schema：AI 先照抄「有寫到」「沒寫到」其中一個，挑了沒寫到程式照沒寫到做、它引的行與答案不用——待辦 #130；有寫到卻沒指行的不收、再問一次），程式核對出處與名字（settle）——答到了程式寫好那一則；指著存過的結果交給主模型打開（不能交辦）；沒寫到照挑的另一個做
    （領域：goal 用第一次回覆寫的），沒有就列按鈕。答到了而挑的另一個是領域，下面多一個「去<領域>查最新的」。
  - 記住（〈記住一件事〉；_gate_keep、memory.py）：程式照原話存、寫好回給人的那一則，不再叫 AI；說到手冊「拿掉」那幾個字的，把記過的列成按鈕讓人點。跟別的一起挑的
    （例：記下來、再幫我盯著它），程式先記、另一件照做。這一句說到的東西使用者請它記住過什麼，回合做完由程式附在答案下面（memory_note）。
  - 列按鈕：這一句先不進對話，人按了（gate_choose）再照那一種做（按了領域：主 session 在同一段對話裡寫 goal；按了問先前的：照上面答）。
  每個按鈕附理由（那一種是什麼、那個領域開頭那一句）；按鈕上面問的那一句照這一句的情況（ASKS），網頁與 CLI 共用。
- 每一句存一筆（logs/<GATE_JOBS_DIRNAME>/<編號>/job.json：原話、目錄、清單、先查名單的（roster：哪個領域對到什麼、讀不到的原因、花多久；look：寫給 AI 的
  那一則）、第一次回覆（挑的、為什麼、原文）、交回重挑、載入的每一行、名字在哪一筆的內容裡（inside）、照先前的答、
  goal 的核對、程式決定的、人按了什麼、手冊、拓樸與提示的版本、模型；calls.jsonl 是叫模型的每一次——另外叫的兩站（agree、mood）、first、recheck、back、answer、goal；規劃書第 0 節
  第 7 條「程式記決定的理由」）。
給模型的字在 prompts/harness/gate.md。
"""
import hashlib
import json
import os
import re
import time

from ..execution import composite
from ..retrieval import convmap, roster
from ..domain_session import handbook
from ..common import knowledge, prompt_files
from ..records import memory
from ..common.config import CONVERSATION_DIRNAME, GATE_JOBS_DIRNAME, GATE_JOBS_KEEP, HANDBOOK_NAME, MEMORY_SHOW, MOOD_MODEL
from ..records.jobstore import JobStore
from ..retrieval.lookup import _FILE, _clip, _clock, absent, inside, lost, names
from . import agree, mood
from .orchestrator import said_items
from ..common.protocol import parse_agent_reply, program_message
from ..common.settings import logs_path
from ..common.schemas import back_schema, first_schema, goal_schema, recall_schema

TYPE = "Conversation"
FILE = f"{CONVERSATION_DIRNAME}/{HANDBOOK_NAME}"     # 寫錯時指出是哪一份（跟領域的「<領域>/<檔名>」同一種寫法）
LABELS = ("關", "是什麼", "例", "做法", "要看", "什麼時候", "對", "不對", "認得的字", "說做了", "拿掉", "問有哪些", "指前面的")
PROGRAM, FIRST, ODD = "程式", "第一關", "非預期"
DIRECT, MAP, OWN, TASK, BUTTONS, KEEP = "直接回", "照地圖回", "自己做", "交辦", "列按鈕", "記住"
ACTIONS = (DIRECT, MAP, OWN, TASK, BUTTONS, KEEP)
CONFIRM, UNMATCHED, SEVERAL, OTHER = "回「對嗎？」", "對不到", "好幾個都像", "在等「對嗎？」時說了別的"
BOTH, KNOWN = "兩件都要做", "名單上有"           # 〈先查再問〉：挑了領域的事也挑了自己做／還是挑不出來、可是名單上有人說的名字
OFF = "沒有啟用"                                 # 〈先只開放〉：挑了關掉的領域（清單那一行的 off）→ 程式直接回（決定的 action 與 case）
NOMODEL = "沒有模型"                             # A①（第九十三次）：要叫 AI 挑之前問了，叫不到模型 → 程式照手冊列按鈕（_gate_nomodel）
SIDES = "說到兩個地方的東西"                      # 〈再確認〉：名字是一個領域的，說的卻是另一個領域管的東西 → AI 看到這一句時，兩邊各是什麼都寫了
AGAIN = "剛查過又問"                              # 〈時效〉：挑了問先前的，照的那一則是查來的、會變的 → 先問這一句跟前面的對話是什麼關係（BACK／ONWARD，照抄名稱）
BACK, ONWARD = "回顧", "往下"
NOT_THIS = "again"                                # 照領域手冊答的下面那一顆「不是問這個」的編號（book_button）
FIXED = {CONFIRM: PROGRAM, UNMATCHED: ODD, SEVERAL: ODD, OTHER: ODD, BOTH: ODD, KNOWN: ODD, SIDES: ODD, AGAIN: ODD, OFF: ODD, NOMODEL: ODD}     # 程式認得的節：名稱 → 關
FOUND, OPEN, MISSING = "照先前的答", "打開存過的結果", "先前的沒有寫到"   # 照先前的答之後程式怎麼判（settle）
WRITTEN, UNWRITTEN = "有寫到", "沒寫到"                                    # 照先前的答：AI 先挑那幾行有沒有寫到人問的（照抄名稱），程式照它走（待辦 #130）
ASKS = {None: "看不出要做什麼，點一個：", SEVERAL: "這兩種都像，點一個：", UNMATCHED: "AI 沒有挑出是哪一種，點一個：",
        MISSING: "先前的紀錄裡沒有寫到，要交給哪裡查？點一個：", KNOWN: "好幾個領域都有這個名字，點一個：", FOUND: "上面是照先前的紀錄回答的；要現在的，點：",
        OPEN: "上面是照先前存的結果回答的；要現在的，點："}         # 按鈕上面問的那一句（給人看的；網頁與 CLI 共用）
_TRIM = re.compile(r"[\s。．.！!～~，,、]+$")
_PART, _ASKS = handbook.PART, handbook.ASKS        # 一句話的每一小句（問號留著）；是在問的（只剩 asking 一小句一小句判有沒有關的領域、claims；整句是不是在問看句型站 mood）
_WHAT, _DONE = re.compile(r"哪|幾|什麼|誰|多少|多久|怎麼|有沒有|是不是"), re.compile(r"已|會|了")               # 沒有問號、也是在問的；說做了、會做的


_PAST = re.compile(r"[了過]$")                            # 已經發生的事（「設定檔改好了」「容器剛重開過」）


def _g(key, /, **fields):
    return prompt_files.load("harness/gate.md", key, **fields)


def _words(text):
    return [w.strip() for w in (text or "").split("、") if w.strip()]


# ---------------------------------------------------------------- 對話手冊
def parse(text, path=FILE):
    """手冊的原文 → (手冊, [寫錯的地方：附檔名與哪一節])。手冊：{version, description, kinds: [第一關的每一種 {name, what, examples, action, look}]
    （照原文的順序；look：要看的拓樸的節）, yes: [算「對」的字], no: [算「不對」的字], keep、done、drop、asks、points: [記住的那一節：認得的字、AI 說做了、要拿掉、問記過什麼、指著前面說的說法]}。要看的節連不連得到由 load 對拓樸核對。"""
    meta, found = knowledge.sections(text, LABELS)
    problems = [f"{path}〈{s['name']}〉：{b}" for s in found for b in s["bad"]]
    if meta.get("type") != TYPE:
        problems.append(f"{path}：開頭的 type 要是 {TYPE}")
    problems += [f"{path}：開頭少了 {k}" for k in ("description", "version") if not meta.get(k)]
    book = {"version": meta.get("version", ""), "description": meta.get("description", ""), "kinds": [], "yes": [], "no": [], "keep": [], "done": [], "drop": [], "asks": [], "points": []}
    names_ = [s["name"] for s in found]
    problems += [f"{path}：〈{n}〉寫了兩節" for n in sorted({n for n in names_ if names_.count(n) > 1})]
    for s in found:
        where, lines = f"{path}〈{s['name']}〉", s["lines"]
        stage, action = lines.get("關"), lines.get("做法")
        if stage not in (PROGRAM, FIRST, ODD):
            problems.append(f"{where}：關要寫 {PROGRAM}、{FIRST} 或 {ODD}")
            continue
        if not action:
            problems.append(f"{where}：少了 做法")
        if stage == FIRST:
            if s["name"] in FIXED:
                problems.append(f"{where}：這個名稱是程式認得的那幾節，關要寫 {FIXED[s['name']]}")
            if not lines.get("是什麼"):
                problems.append(f"{where}：少了 是什麼")
            if action == KEEP:
                need = {"認得的字": "keep", "說做了": "done", "拿掉": "drop", "問有哪些": "asks", "指前面的": "points"}
                book.update({k: _words(lines.get(x)) for x, k in need.items()})
                if not all(book[k] for k in need.values()):
                    problems.append(f"{where}：做法是「{KEEP}」的要寫 {'、'.join(need)}（哪幾個字，用「、」隔開）")
            if action == MAP and not lines.get("要看"):
                problems.append(f"{where}：做法是「{MAP}」的要寫 要看（對話知識拓樸的哪幾節，用「、」隔開）")
            if action and action not in ACTIONS:
                problems.append(f"{where}：做法「{action}」看不懂（第一關的做法寫 {'、'.join(ACTIONS)} 其中一個）")
            elif action:
                book["kinds"].append({"name": s["name"], "what": lines.get("是什麼", ""), "examples": lines.get("例", ""), "action": action,
                                      "look": _words(lines.get("要看"))})
            continue
        if FIXED.get(s["name"]) != stage:
            problems.append(f"{where}：{stage}的節只有程式認得的那幾個（{'、'.join(n for n, st in FIXED.items() if st == stage)}）")
            continue
        if not lines.get("什麼時候"):
            problems.append(f"{where}：少了 什麼時候")
        if s["name"] == CONFIRM:
            book["yes"], book["no"] = _words(lines.get("對")), _words(lines.get("不對"))
            if not book["yes"] or not book["no"]:
                problems.append(f"{where}：對、不對都要寫（哪幾個字，用「、」隔開）")
            elif set(book["yes"]) & set(book["no"]):
                problems.append(f"{where}：「{'、'.join(sorted(set(book['yes']) & set(book['no'])))}」寫在對也寫在不對")
    problems += [f"{path}：少了〈{n}〉（{st}，程式認得的節）" for n, st in FIXED.items() if n not in names_]
    for act in (TASK, BUTTONS, KEEP):
        got = [k["name"] for k in book["kinds"] if k["action"] == act]
        if len(got) != 1:
            problems.append(f"{path}：第一關做法是「{act}」的要剛好一節（現在 {len(got)} 節{'：' + '、'.join(got) if got else ''}）")
    return book, problems


def lists(words, said):
    """這一句說到手冊列的哪幾個字（不管空白）。"""
    flat = "".join(said.split())
    return [w for w in words if "".join(w.split()) in flat]


def asking(said):
    """這一句是在問的（有一小句是問句，或說到「哪、幾、什麼…」）。"""
    return bool(_WHAT.search(said)) or any(_ASKS.search(p.strip()) for p in _PART.findall(said))


def claims(words, reply):
    """AI 的回覆說自己做了（或會做）手冊「說做了」的那件事：同一小句有那幾個字、又有「已、會、了」，不是在問人。"""
    return any(_DONE.search(p) and lists(words, p) and not _ASKS.search(p.strip()) for p in _PART.findall(reply))


def load(base):
    """skills_system/<FILE> 與對話知識拓樸（convmap.load）→ (手冊（book["map"] 是拓樸）, [寫錯的地方])；手冊「要看」的每一節都要在拓樸裡；
    讀不到也是寫錯（第一關不能用）。"""
    try:
        with open(os.path.join(base, CONVERSATION_DIRNAME, HANDBOOK_NAME), encoding="utf-8") as f:
            book, problems = parse(f.read())
    except OSError as e:
        return None, [f"{FILE}：讀不到（{type(e).__name__}）"]
    cmap, more = convmap.load(base)
    problems += more
    have = {s["name"] for s in (cmap or {}).get("sections", [])}
    for k in book["kinds"]:
        gone = [n for n in k["look"] if n not in have]
        if gone:
            problems.append(f"{FILE}〈{k['name']}〉：要看的〈{'〉〈'.join(gone)}〉不是對話知識拓樸（{convmap.FILE}）的節")
    book["map"] = cmap
    return book, problems


def yes_no(book, said):
    """在等「對嗎？」時人打的整句（去掉空白與句尾的標點）是手冊寫的對或不對 → True／False；都不是 None。"""
    word = _TRIM.sub("", (said or "").strip())
    return True if word in book["yes"] else False if word in book["no"] else None


def options(book, domains, kept=True, off=(), own_off=False):
    """第一關的清單：[{id（"1" 起）, kind（手冊的那一種）, action, domain（領域的那幾行才有）, label（按鈕上的字）, text（給 AI 看的那一行）,
    title（短的名字：那一種的名稱、領域的說法）, why（按鈕的理由：那一種是什麼、那個領域開頭那一句）, look（要看的拓樸的節）, codes（那幾節各自的編號 {編號: 節}）}]。
    domains：[(名稱, 說法, 開頭那一句)]。kept：這一句說到記住的事（_gate_keeps）——沒說到就不列〈記住一件事〉，問先前的也不看「請你記住的」那一節（設計筆記 2.276）。
    off：關掉的領域的名稱——那幾行照寫、字不變，每一行多一個 off（程式看的：只挑了關掉的，程式直接回沒有啟用；不列成按鈕）；own_off：「主 session 自己做」關著，
    那一行一樣（第八十一次）。"""
    out, hidden = [], () if kept else convmap.kept(book["map"])
    for k in book["kinds"]:
        if k["action"] == TASK:
            out += [{"kind": k["name"], "action": TASK, "domain": name, "label": f"{k['name']}：{label}", "text": f"{k['name']}：{label}——{intro}",
                     "title": label, "why": intro, "look": k["look"], "off": name in off} for name, label, intro in domains]
        elif k["action"] != KEEP or kept:
            out.append({"kind": k["name"], "action": k["action"], "domain": None, "label": k["name"], "off": own_off and k["action"] == OWN,
                        "text": f"{k['name']}：{k['what']}" + (f"（例：{k['examples']}）" if k["examples"] else ""),
                        "title": k["name"], "why": k["what"], "look": [s for s in k["look"] if s not in hidden]})
    for n, o in enumerate(out, 1):
        o["id"] = str(n)
        o["codes"] = {f"{n}{chr(97 + i)}": s for i, s in enumerate(o["look"])}      # 「問先前的」要看的每一節也有編號（2a、2b…），寫在目錄那一行的前面（index_lines）
    return out


def version(book):
    """這一句照哪一版判的：手冊與拓樸開頭的 version＋主 session 挑的時候看的提示（第一關的字、程式組的 system prompt 的字、AGENT.md，
    三份整份照這個順序）的雜湊。"""
    text = prompt_files.load("harness/gate.md") + prompt_files.load("harness/system_prompt.md") + prompt_files.load("AGENT.md")
    prompt = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return {"handbook": (book or {}).get("version", ""), "map": ((book or {}).get("map") or {}).get("version", ""), "prompt": prompt}


def index_lines(cmap, current, opts):
    """先前的東西的目錄（主 session 的動態區）：拓樸每一節一行（編號、名稱、是什麼、現在有幾行），不給內容。編號是問先前的那一種的編號加字母，pick 直接填它也算挑了問先前的：
    沒有編號的時候，AI 會自己數目錄的第幾行、拿去填清單的編號（「應挑選「通知」這一項（編號 5）」；設計筆記 2.271）。先前的東西一行都沒有時只寫一句（index_none）——
    五節都寫「沒有」又各帶說明，AI 會照著說明硬湊成問先前的（設計筆記 2.240；有東西時只列有的那幾節，量到會把別的句子帶偏，所以只在全空時）。"""
    kept, codes = convmap.kept(cmap), {s: f"{code}." for o in opts for code, s in o["codes"].items()}          # 手冊「要看」沒有寫的那一節沒有編號
    rows = [r for r in convmap.index(cmap, current) if r[0] in codes or r[0] not in kept]                      # 這一句沒說到記住的事：那一行不列（options 的 kept）
    if not any(n for name, _, n in rows if name not in kept):       # 記住的事跨對話都在：這段對話還沒有東西時，照舊只寫一句，後面加它那一行
        return [_g("index_none")] + [_g("index_line", code=codes.get(name, "-"), name=name, what=what, n=n) for name, what, n in rows if n]
    return [_g("index_line", code=codes.get(name, "-"), name=name, what=what, n=n) if n else _g("index_empty", code=codes.get(name, "-"), name=name, what=what) for name, what, n in rows]


def check_pick(obj, opts):
    """第一次回覆 → {pick: [清單的編號], sections: [填的是目錄的編號（2a、2b…）時，那幾節的名稱], reason, filled（換掉的才有：它原來填的編號）}；不能用丟 ValueError（再問一次）：pick 不在清單（opts：這一次能挑的那幾行；
    填編號或名稱都收——再問的那一次填名稱）、不是一個或兩個；
    action 寫了交辦，pick 卻沒有交給領域的那一行——挑了不清楚、自己做或一般對話卻寫交辦，程式照挑的做會問人或自己做，不是它要的（設計筆記 2.244）。
    挑了問先前的不算（程式先翻先前的東西，action 寫的 goal 是答不到時用的），挑了記住的也不算（程式照原話存，它順手寫的交辦不看）；反過來挑了領域、action 沒寫交辦也不算（程式照原話寫交辦單）。
    理由寫的是哪一行、編號卻是別行：照它寫的字（同一件事它寫了兩次，字寫對、編號填錯；設計筆記 2.264）——① 理由剛好是清單上一行的名稱（編號那一行是領域、action 也寫了交辦的
    不換：兩樣對一樣）；② 理由寫了目錄裡的一節（「在追的」…，只有問先前的那一種有）、話留空，編號卻是一般對話或自己做：它把目錄的第幾行當成編號了，照問先前的；
    ③ 挑了領域，理由卻用「」寫出另一個領域那一行的名稱（只寫到一個領域，挑的領域都不是它）：照理由寫的那一個交辦——交辦只說要交給領域、沒說哪一個，跟 ① 的兩樣對一樣不同
    （設計筆記 2.286；只管領域對領域：理由順帶提到記住一件事、問先前的，編號是對的）。"""
    by_id = {o["id"]: o for o in opts}
    raw, act = (obj.get("pick"), obj.get("action")) if isinstance(obj, dict) else (None, None)
    raw = [str(p) for p in raw] if isinstance(raw, list) else []
    named = {**{o["title"]: o["id"] for o in opts}, **{code: o["id"] for o in opts for code in o["codes"]}}
    picks, task = list(dict.fromkeys(named.get(p, p) for p in raw)), isinstance(act, dict) and "task" in act
    reason, filled = " ".join(str(obj.get("reason") or "").split()) if isinstance(obj, dict) else "", None
    acts, silent = {by_id[p]["action"] for p in picks if p in by_id}, isinstance(obj, dict) and not str(obj.get("reply") or "").strip()
    wrote = [o["id"] for o in opts if reason.strip("「」。") in (o["label"], o["title"]) and not (task and TASK in acts)
             or o["action"] == MAP and silent and not task and acts <= {DIRECT, OWN} and any(f"「{s}」" in reason for s in o["look"])]
    if wrote and wrote[0] not in picks and not any(p in named for p in raw):
        picks, filled = wrote[:1], picks
    quoted = [o["id"] for o in opts if o["action"] == TASK and f"「{o['label']}」" in reason]
    domains = [p for p in picks if p in by_id and by_id[p]["action"] == TASK]
    if filled is None and len(quoted) == 1 and domains and quoted[0] not in domains and not any(p in named for p in raw):
        picks, filled = list(dict.fromkeys(quoted[0] if p in domains else p for p in picks)), picks
    if not picks or len(picks) > 2 or any(p not in by_id for p in picks):
        raise ValueError("pick 要是清單上的，一個或兩個")
    if task and not {by_id[p]["action"] for p in picks} & {TASK, MAP, KEEP}:
        raise ValueError("action 寫了交辦，pick 卻沒有交給領域的那一行")
    return {"pick": picks, "sections": [o["codes"][p] for p in raw for o in opts if p in o["codes"]], "reason": reason, **({"filled": filled} if filled is not None else {})}


def check_recall(obj, have):
    """照先前的答 → {written（有寫到／沒寫到）, lines: [編號], answer, reason}：written 照抄那兩個名稱其中一個；編號都是載入的（have）；有寫到的一定要有行
    （寫在哪幾行；問的在一筆存過的結果裡，指那一行——沒有出處的不收：26b 填了有寫到、行與答案都空著，以前照沒寫到做，第七十六次量到 6 次）——
    沒寫到的，引的行與答案照存、程式不用（settle）；不能用丟 ValueError。"""
    if not isinstance(obj, dict) or not isinstance(obj.get("lines"), list):
        raise ValueError("要回 reason、written、lines、answer")
    if obj.get("written") not in (WRITTEN, UNWRITTEN):
        raise ValueError(f"written 要照抄名稱：{WRITTEN}、{UNWRITTEN}")
    lines = list(dict.fromkeys(obj["lines"]))
    if any(not isinstance(n, int) or isinstance(n, bool) or n not in have for n in lines):
        raise ValueError(f"lines 裡有不是載入的那幾行的編號（{lines}）")
    answer = " ".join(str(obj.get("answer") or "").split())
    if obj["written"] == WRITTEN and not lines:
        raise ValueError(f"填了{WRITTEN}，lines 卻是空的：要填寫著的那幾行")
    return {"written": obj["written"], "lines": lines, "answer": answer, "reason": " ".join(str(obj.get("reason") or "").split())}


def check_goal(obj):
    """人按了領域之後寫的 → {goal, reason}；goal 是空的丟 ValueError。"""
    goal = " ".join(str((obj or {}).get("goal") or "").split()) if isinstance(obj, dict) else ""
    if not goal:
        raise ValueError("goal 是空的")
    return {"goal": goal, "reason": " ".join(str(obj.get("reason") or "").split())}


def checked_goal(said, goal, known):
    """主 session 寫的 goal 核對名字 → (用的 goal（沒過或空的是 ""：照原話）, 沒過的原因 {lost: 掉了的, made: 人沒說過、先前也沒有的} 或 None)。
    known：對話與先前的東西的每一行（goal 可以帶進來的名字）。"""
    goal = " ".join((goal or "").split())
    if not goal:
        return "", {"lost": [], "made": []}
    gone, made = lost(said, goal), lost(goal, "\n".join([said, known]))
    return ("", {"lost": gone, "made": made}) if gone or made else (goal, None)


def check_back(obj):
    """這一句跟前面的對話是什麼關係（@back）→ {which, reason, goal}；which 不是那兩種的名稱丟 ValueError。"""
    if not isinstance(obj, dict) or obj.get("which") not in (BACK, ONWARD):
        raise ValueError(f"which 要照抄名稱：{BACK}、{ONWARD}")
    return {"which": obj["which"], "reason": " ".join(str(obj.get("reason") or "").split()), "goal": str(obj.get("goal") or "")}


def task_goal(got):
    """這一次回覆（_gate_first）自己寫的交辦的 goal；沒寫交辦是空的。"""
    act = (got.get("parsed") or {}).get("action")
    return ((act.get("task") or {}).get("goal") or "") if isinstance(act, dict) else ""


def usable(action, parsed):
    """第一次回覆能不能直接當這一回合的回覆（不再叫主模型）：一般對話——有 reply、沒有動作；自己做——用了主 session 的技能，或沒有動作、有 reply
    （問人一句）；不是合法 JSON、被截斷的不用。"""
    if not parsed or not parsed["valid"] or parsed["cut"]:
        return False
    act = parsed["action"]
    if action == DIRECT:
        return not act and bool(parsed["reply"])
    if action == OWN:
        return bool(act and "command" in act) or (not act and bool(parsed["reply"]))
    return False


def unlooked(job, decision, got):
    """挑了自己做、回覆卻沒有要用哪個技能，又是不給直接回的那種話（job 的 barred）：等於沒查就直接回，不收。"""
    return decision["action"] == OWN and DIRECT in job.get("barred", {}) and bool(got["parsed"]) and not got["parsed"]["action"]


def decide(opts, got):
    """AI 挑的 → 程式的決定 {action, case（非預期是哪一種，沒有是 None）, picked: [清單的那幾行], buttons: [清單的那幾行], then（挑了「問先前的」時
    挑的另一個：答不到的下一步，沒有是 None）}。只挑了關掉的領域：action 是 OFF（程式直接回）；跟別的一起挑的照別的做，多一個 off（答案下面寫明）。"""
    by_id = {o["id"]: o for o in opts}
    picked = [by_id[p] for p in got["pick"] if p in by_id]
    off = [o for o in picked if o["off"]]
    if off and len(off) == len(picked):
        return {"action": OFF, "case": OFF, "picked": off, "buttons": [], "then": None}
    out = _decide(opts, [o for o in picked if not o["off"]])
    return {**out, "off": True} if off else out


def _decide(opts, picked):
    """decide 的其餘（關掉的領域已經拿掉；也不列成按鈕：按了只會回沒有啟用）。"""
    picked = [o for o in picked if o["action"] != BUTTONS] or picked            # 挑了一種又加「不清楚」：照那一種做（不列只有一顆按鈕的）
    rest = [o for o in opts if o["action"] != BUTTONS and not o["off"]]
    if not picked:                                                  # 對不到兩次：當成「不清楚」
        return {"action": BUTTONS, "case": UNMATCHED, "picked": [], "buttons": rest, "then": None}
    recall = next((o for o in picked if o["action"] == MAP), None)
    if recall and not any(o["action"] == KEEP for o in picked):     # 問先前的：先照先前的答，挑的另一個是答不到時的下一步（記住先前的：是要記住）
        then = next((o for o in picked if o is not recall), None)
        return {"action": MAP, "case": None, "picked": [recall] + ([then] if then else []), "buttons": [], "then": then}
    if {o["action"] for o in picked} == {TASK, OWN}:                # 兩件都要做：先交辦領域的那一件，報告回來主 session 做自己的那一件（不問人）
        return {"action": TASK, "case": BOTH, "picked": sorted(picked, key=lambda o: o["action"] != TASK), "buttons": [], "then": None}
    keep = [o for o in picked if o["action"] == KEEP]
    if keep and len(picked) > 1:                                    # 記住一件事，再做一件：程式先記（keep），另一件照做；另一件是只要說話的就只記
        other = next(o for o in picked if o["action"] != KEEP)
        if other["action"] in (OWN, TASK):
            return {"action": other["action"], "case": None, "picked": [other], "buttons": [], "then": None, "keep": True}
        picked = keep
    if len({o["action"] for o in picked}) > 1:                      # 好幾個都像：做法不一樣，只列那兩種
        return {"action": BUTTONS, "case": SEVERAL, "picked": picked, "buttons": picked, "then": None}
    if picked[0]["action"] == BUTTONS:                              # 不清楚：其他的都列
        return {"action": BUTTONS, "case": None, "picked": picked, "buttons": rest, "then": None}
    return {"action": picked[0]["action"], "case": None, "picked": picked, "buttons": [], "then": None}


def settle(decision, got, loaded, opts, said):
    """照先前的答之後程式的決定（got：主 session 照那幾行答的；said：人說的話）：
    - 指著存過的結果（OPEN）：照的行裡有存過的結果（帶 #編號的那幾行）就一律交給主模型打開那幾筆再回答（照地圖回、open 是那幾筆的 #編號）——
      那一行只是存檔時寫的一句，內容在那一筆裡面，AI 照那一句寫的答案不收（設計筆記 2.240）；挑的另一個是領域時 buttons 是「去<領域>查最新的」（附理由）。
    - 答到了（FOUND）：照的都是別的節的行、有答案、人說的話裡的名字都在照的那幾行裡：照地圖回、answer 是要回的那一句、cited 是照的那幾行；按鈕同上。
      名字不在（unnamed：哪幾個）不算答到（#99：拿到一行就拿它來湊——問 A 照寫著 B 的那一行答），照沒寫到做。
    - 沒寫到（MISSING）：挑的另一個能做就照它做；沒有就列按鈕（主 session 自己做、每個領域），附理由。AI 挑了沒寫到（written）就是這一種：
      它引的行、寫的答案不用（待辦 #130：引了載入的全部、答案寫「沒有提到」，以前當成答到了）。程式自己組的（got 沒有 written）照上面判。"""
    if got and got.get("written") == UNWRITTEN:
        got = None
    by_n = {x["n"]: x for x in loaded}
    cited = [by_n[n] for n in (got or {}).get("lines", []) if n in by_n]
    then = decision.get("then")
    keep = {"picked": decision["picked"], "then": then, "cited": [c["n"] for c in cited]}
    rids = list(dict.fromkeys(c["rid"] for c in cited if c.get("rid")))
    unnamed = lost(said, "\n".join(c["text"] for c in cited)) if got and got["answer"] and cited and not rids else []
    follow = [dict(then, label=f"去{then['title']}查最新的",
                   why="上面照的是先前的紀錄（" + "、".join(dict.fromkeys(c["section"] for c in cited)) + f"）；這個交給{then['title']}查現在的："
                   + then["why"])] if then and then["action"] == TASK and cited and not unnamed else []
    if rids:
        return {**keep, "action": MAP, "case": OPEN, "open": rids, "buttons": follow}
    if got and got["answer"] and cited and not unnamed:
        return {**keep, "action": MAP, "case": FOUND, "answer": got["answer"], "buttons": follow}
    if unnamed:
        keep["unnamed"] = unnamed
    if then and then["action"] != BUTTONS:
        return {**keep, "action": then["action"], "case": MISSING, "picked": [then], "buttons": []}
    return {**keep, "action": BUTTONS, "case": MISSING, "buttons": [o for o in opts if o["action"] in (OWN, TASK) and not o["off"]]}


def _station_call(job, role, got):
    """另外叫的那一站（句型站、對不對站；common/choose.py）送出去的全文與原文記進 job 的 calls（存成 calls.jsonl 的一筆，role 是哪一站）。"""
    job["calls"].append({"role": role, "messages": [{"role": "system", "content": got["system"]}, {"role": "user", "content": got["user"]}],
                         "raw": got["raw"], "error": got["error"], "ms": got["ms"]})


def task_of(said, attached="", goal=""):
    """交辦單由程式照欄位寫：要做什麼＝主 session 寫、核對過的那一句（goal；沒有就是原話），每一句原話一項（said_items），背景與限制不另外分（領域 session 照原始問題理解；交辦的核對只收原話，程式寫的現況放進去也會被拿掉）。原話先照交辦的核對同一種方式
    正規化空白，核對（_in_words、_uncovered）一定對得到。attached：網頁附圖時接在原話後面的那一段（系統的影像分析）——接在要做什麼的後面，領域
    session 才看得到圖上寫什麼（跟主 session 收到的那一則一樣；項目照舊只有原話）；名單上查到的那一句也接在這裡。"""
    text = composite._norm(said or "")
    items = said_items(text)
    goal = (goal or text) + (f"\n\n{attached.strip()}" if (attached or "").strip() else "")
    return {"goal": goal, "background": [], "constraints": [], "items": [{"quote": x} for x in items]}


class GateMixin:
    """主 session 一回合的開始：start_turn（網頁、CLI、評測的迴圈都叫它）與人按了第一關的按鈕（gate_choose）；主 session 的 system prompt 的對話手冊
    （handbook_block）與動態區的目錄（drawer_index）。網頁登記 pending_confirm／answer_confirm（在等的「對嗎？」），CLI 沒有。"""

    _gate_kept = False          # 這一句說到記住的事：清單與目錄多列記住的那兩行（options 的 kept；第一關每一句重新設，這一回合後面的呼叫照用）
    pending_confirm = None      # () → {ask: 那一張的編號, text: 問的那一句} 或 None（網頁登記：agent_core/background/track.py）
    answer_confirm = None       # (ask, True 對／False 不對／None 整張取消) → {text: 給人看的, events: [網頁要畫的]}
    unpressed = None            # () → 這一輪給人看的那一張還沒有人按時，程式接在回覆後面的那一句；沒有是空的（待辦 #111）

    def gate_store(self):
        return JobStore(logs_path(self.script_dir, GATE_JOBS_DIRNAME))

    def gate_domains(self):
        """第一關列的領域：[(名稱, 給人看的說法, 開頭那一句)]（DOMAIN.md 的順序；規格有問題的領域不列，跟交辦一樣；關掉的照列——有沒有啟用由程式擋，options 的 off）。"""
        return [(name, composite.domain_label(d), (d["intro"].split("\n") or [""])[0].strip()) for name, d in self.domain_registry()["all"].items()]

    def gate_options(self, book):
        """這一句的清單（options）：每個領域一行（關掉的也列，off 是程式看的；主 session 自己做關著也一樣）、說到記住的事才有的那一行——system prompt、目錄、挑的、按的都用這一份，編號才對得上。"""
        reg = self.domain_registry()
        return options(book, self.gate_domains(), self._gate_kept, reg["off"], not reg["own_on"])

    def own_label(self):
        """「主 session 自己做」那一種的名稱（對話手冊第一關做法是自己做的那一節；開關的按鈕、沒有啟用的那一句都用它）；手冊讀不到時是做法的名稱。"""
        book, _ = load(self.base_path)
        return next((k["name"] for k in (book or {}).get("kinds") or [] if k["action"] == OWN), OWN)

    def handbook_block(self):
        """主 session 的 system prompt 的對話手冊那一節（清單一行一種；字是固定的，KV cache 照樣命中——只有說到記住的事的那一句，最後多一行）；手冊或拓樸有問題時不寫（這一句照直接回）。"""
        book, problems = load(self.base_path)
        if problems:
            return ""
        return _g("handbook", options="\n".join(f"{o['id']}. {o['text']}" for o in self.gate_options(book)))

    def drawer_index(self):
        """主 session 的動態區的目錄（prompt._drawers_block）：拓樸每一節現在幾行（index_lines）；手冊或拓樸有問題時是空的。"""
        book, problems = load(self.base_path)
        return [] if problems else index_lines(book["map"], self.map_sources(), self.gate_options(book))

    def start_turn(self, said, content=None):
        """一回合開始：記下這一句（set_current_task）→ 先查這一句裡的名字（_gate_look）→ 主 session 的第一次回覆挑一種 → 照做法：
        - 在等「對嗎？」時回的對／不對（手冊〈回「對嗎？」〉的字；不是那幾個字的，對不對站另外叫一次 AI 判，判成對的一樣）：程式照做、不進對話、不查；
          AI 判成不對、說了別的：整張取消，系統在對話裡寫一句（agree.note），這一句接著照下面走（AI 回的不能用：卡片留著）；
        - 挑了「問先前的」：_gate_recall（先翻、交回重挑或照那幾行答），再照結果做；
        - 列按鈕：這一句先不進對話，等人按（gate_choose）；
        - 其他：這一句（content：附圖的分析接在後面的那一則；沒有就是 said）進對話，設好這一回合的做法（第一次回覆能用的 ask_ai 先回它；交辦由程式
          寫好那一則；照先前的答到了由程式寫好那一則）。
        對話手冊或拓樸有問題時照「直接回」做（不挑），問題放進通知（寫明哪一節）。
        → 決定 {job, action（程式／ACTIONS）, case, kind, domain, reason, buttons: [{id, text, reason}], ask（按鈕上面問的那一句）, text（程式做的給人看的字）,
        events（網頁要畫的）, cancelled（取消了「對嗎？」才有：AI 挑的那一個）}。"""
        book, problems = load(self.base_path)
        current = self.map_sources()
        job = {"said": said, "at": time.time(), "model": self.model, "versions": version(book), "pressed": [], "calls": []}
        self.case_begin(said)
        confirm = self.pending_confirm() if self.pending_confirm else None
        down = self.model_check(self.model) if self.model_check else ""      # 叫 AI 之前先問叫不叫得到（網頁才接；stopping.model_down）
        if confirm and not problems:
            yes, kind = yes_no(book, said), None                        # 整句是手冊的字：程式確定，不叫 AI
            if yes is None and not down:                                # 不是：對不對站另外叫一次 AI（agree.py），挑對、不對、說了別的——判不出來是 None
                kind = self._gate_agree(job, confirm["text"], said)
                yes = True if kind == agree.YES else None
            if yes is not None:                                         # 回「對嗎？」：程式照做，不是新的一句（不記成任務、不進對話）
                out = self.answer_confirm(confirm["ask"], yes)
                job.update(confirm=confirm, answer=kind or ("對" if yes else "不對"))
                return self._gate_save(job, {"action": PROGRAM, "case": CONFIRM, **({"label": kind} if kind else {}), "text": out["text"],
                                             "events": out.get("events") or []})      # AI 挑的：網頁那一行寫「AI 挑了「對」」
            job["confirm"] = confirm
            if kind:                                                    # AI 判不對、說了別的：整張取消，系統在對話裡寫一句，這一句照平常處理（使用者的做法）
                out = self.answer_confirm(confirm["ask"], None)
                job["_card"] = {"label": kind, "events": out.get("events") or []}      # 記成 decision 的 cancelled（_gate_save）
                with self.messages_lock:
                    self.messages.append(program_message(agree.note(confirm["text"])))
        self.set_current_task(said)
        self._gate_pending = None
        if problems:
            with self._compress_state_lock:
                self._notices.append("⚠️ 對話手冊有問題，這一句先直接回答（不交辦、不用技能）：" + "；".join(problems[:5]))
            return self._gate_apply(job, {"action": DIRECT, "case": "手冊有問題", "picked": [], "buttons": []}, content, problems=problems)
        self._gate_kept = job["kept"] = bool(lists(book["keep"], said) or current["記住的事"] and lists(book["drop"], said))      # 說到記住的事（要拿掉的，要真的記過東西）
        opts = self.gate_options(book)
        extra = [{"role": "user", "content": content or said}]
        job["mood"] = None if down else self._gate_mood(job, said)          # 句型站：不帶對話、另外叫一次 AI，判這一句是哪一種（mood.py）
        job["doing"] = job["mood"] not in mood.NOT_DOING                    # 要它做事（判成在問、不要以外的，告訴、判不出來也算）：手冊「要它做事」的那幾節的字才算
        note = self._gate_look(job, current, said)                      # 先查：這一句裡的名字是什麼，接在人說的那一句後面
        if note:
            extra.append(program_message(note))
        self._memory_said = memory.told(self.memory_about(job["roster"]["hits"])) if current["記住的事"] else ""      # 說到的東西，使用者請它記住過什麼
        job["barred"], job["near"] = self._gate_barred(job), self._gate_near(job)
        able = [o for o in opts if o["action"] not in job["barred"] and (not job["near"] or o["domain"] in (None, *job["near"]))]      # 這一句能挑的：第一次、退回重挑都只給這幾行
        if down:
            return self._gate_nomodel(job, said, down)
        got = self._gate_first(job, "first", able, extra)
        job.update(index=index_lines(book["map"], current, opts), options=[{k: o[k] for k in ("id", "kind", "action", "domain", "label", "text", "off")} for o in opts])
        decision = decide(opts, got)
        words = got["parsed"] if got["parsed"] and not got["parsed"]["action"] else None                 # 只回了話、沒有要用技能
        drop = decision["action"] == MAP and got.get("sections") == convmap.kept(book["map"]) and lists(book["drop"], said)  # 要拿掉記過的：先前的東西只能看
        claimed = (decision["action"] in (DIRECT, OWN) and job["kept"] and words and claims(book["done"], words["reply"])      # 它說記下了、其實沒有：
                   and (job["mood"] != mood.ASK or lists(book["asks"], said)))                                                 # 說了就真的記（設計筆記 2.274；在問看句型站）
        if drop or claimed:                                             # 照〈記住一件事〉做
            decision = decide(opts, {"pick": [o["id"] for o in opts if o["action"] == KEEP]})
        if decision["case"] == SEVERAL and {o["action"] for o in decision["picked"]} == {DIRECT, TASK} and any(o["domain"] in job["spoken"] for o in decision["picked"]):
            decision = decide(opts, {"pick": [o["id"] for o in decision["picked"] if o["action"] == TASK]})   # 程式查到這一句說到那個領域手冊的事，AI 又多挑一般對話（不用查）：
            #                                                             照那個領域做，不列按鈕（第八十二次網頁那一輪「現在每台車的電量剩多少？」5 次 2 次列按鈕）
        idle = unlooked(job, decision, got)
        alone = [o["action"] for o in decision["picked"]] == [OWN] and not decision.get("keep")     # 只挑了主 session 自己做（關著的也是）
        if (idle or alone or decision["action"] == KEEP) and self._gate_asked(job):   # 「記得第二站到了叫我」：是要它做一件事，記下來不會做、自己做也做不了（「S2 好了跟我說」，待辦 #167；
            decision = decide(opts, {"pick": [o["id"] for o in opts if o["domain"] in self._gate_asked(job)][:2]})     # 記住或自己做、再做一件的照兩件都做：decide）
        elif idle:                                                      # 名單上有這個名字的領域直接接，都沒有的照實說沒有、列按鈕（_gate_known）
            decision = decide(opts, {"pick": []})
        if decision["action"] == MAP:                                   # 問先前的，那一則會變：先問這一句是回顧還是往下（〈時效〉）
            decision, got = self._gate_back(job, opts, extra, said, current, decision, got)
        if decision["action"] == BUTTONS:                               # 要列按鈕問人之前：名單上有的領域直接接
            decision, got = self._gate_known(job, opts, extra, said, current, decision, got)
        if decision["action"] == MAP:                                   # 問先前的：先翻、交回重挑或照那幾行答
            decision, got = self._gate_recall(job, book, current, able, decision, got, extra, said)
        decision = self._gate_side(job, opts, decision)
        if decision["action"] == KEEP or decision.get("keep"):
            decision = self._gate_keep(job, book, said, current, decision)
        if confirm and decision["case"] is None and "_card" not in job:  # 對不對站沒有判（AI 回的不能用）：卡片留著
            decision["case"] = OTHER
        if decision["action"] == OFF:                                   # 只挑了關掉的領域（第一次、問先前的之後重挑的、名單上只有它有）：程式直接回，不再叫 AI、不進對話
            return self._gate_off(job, decision, got, content)
        self._off_said = self._off_text(part=True) if decision.get("off") else ""     # 跟啟用的一起挑的：答案下面寫明那一部分沒有查（off_note）
        decision["reason"] = got["reason"]
        if decision["action"] == TASK and "goal" not in decision:
            decision["goal"] = self._gate_goal(job, task_goal(got), said, current)
        return self._gate_apply(job, decision, content, first=got)

    def gate_choose(self, jid, option_id):
        """人按了第一關列的按鈕（不清楚、好幾個都像、先前的沒寫到、答案下面的「去<領域>查最新的」）：照那一種做（start_turn 的「其他」）——
        按了領域：主 session 在同一段對話裡寫 goal（goal_ask，核對名字）；按了問先前的：照先前的答。按的不是等著的那一題回 None。"""
        pend = self._gate_pending
        if not pend or pend["job"] != jid:
            return None
        opt = next((o for o in pend["buttons"] if o["id"] == str(option_id)), None)
        if opt is None:
            return None
        self._gate_pending = None
        if pend.get("after"):                   # 答案下面的按鈕：上一回合已經答完了，按了是新的一回合（計數、交過的領域歸零）
            self.begin_turn()
            self._gate_open = self._program_reply = self._first_reply_raw = None
        store = self.gate_store()
        job = store.load(jid) or {"id": jid}
        said = job.get("said", "")
        self.case_begin(said, jid)
        job.setdefault("pressed", []).append({"at": time.time(), "id": opt["id"], "text": opt["label"]})
        if opt["action"] == KEEP and ("drop" in opt or "keep" in opt):  # 記住的事下面的按鈕：拿掉、還是記住（全部是程式）
            out = self._memory_pressed(opt)
            store.save(job)
            return {"job": jid, "action": PROGRAM, "case": opt["kind"], "text": out, "events": [{"channel": "memory", "text": out}], "buttons": []}
        decision = {"action": opt["action"], "case": "按鈕", "picked": [opt], "buttons": [], "reason": ""}
        extra, press = [{"role": "user", "content": pend["content"]}], {"calls": []}
        current = self.map_sources()
        if opt["action"] == MAP:                                        # 按了「問先前的」：照先前的答（沒有第一次回覆：不交回重挑）
            book, _ = load(self.base_path)
            decision, _ = self._gate_recall(press, book, current, self.gate_options(book), {**decision, "then": None},
                                            {"raw": "", "reason": ""}, extra, said)
            decision["reason"] = ""
        elif opt["action"] == KEEP:                                     # 按了「記住一件事」：跟 AI 挑的一樣，記的是原來那一句
            decision = self._gate_keep(job, load(self.base_path)[0], said, current, decision)
        elif opt.get("tried"):                                          # 照手冊答的下面按了「不是問這個」：同一件事照技能清單重新找，帶著已經查到的
            decision["goal"] = opt["goal"]
        elif opt["action"] == TASK:                                     # 按了領域：主 session 在同一段對話裡寫 goal
            decision["goal"] = self._gate_goal_ask(press, opt, extra, said, current)
        for call in press.pop("calls"):
            store.append(jid, "calls.jsonl", {"model": self.model, **call})
        job["pressed"][-1].update(press)
        store.save(job)
        return self._gate_apply(job, decision, pend["content"], save=False)

    def book_button(self, jid, content=None):
        """這一回合是照領域手冊做、程式直接回的（orchestrator._task_finish 記的 _book_done）→ 答案下面多一顆「不是問這個」：{ask, buttons: [{id, text, reason}]}，按了（gate_choose）
        照技能清單重新找、帶著剛剛查到的；不是照手冊做的是 None。AI 挑錯節、手冊答不到他問的，只有人看得出來（問 AI「有沒有答到」靠不住：設計筆記 2.267）。content：同 start_turn。"""
        done, self._book_done = self._book_done, None
        if not done:
            return None
        book, _ = load(self.base_path)
        opt = next(o for o in options(book, self.gate_domains()) if o["domain"] == done["domain"])
        why = "照技能清單重新找，剛剛查到的一起帶過去"
        self._gate_pending = {"job": jid, "after": True, "content": content or self.current_task,
                              "buttons": [dict(opt, id=NOT_THIS, label="不是問這個", why=why, goal=done["goal"], tried=done["tried"])]}
        return {"ask": f"上面是照手冊〈{done['asks']}〉做的。", "buttons": [{"id": NOT_THIS, "text": "不是問這個", "reason": why}]}

    def _gate_off(self, job, decision, got, content=None):
        """只挑了關掉的領域：程式寫好給人看的那一則、存這一句（PROGRAM，case 是 OFF），不再叫 AI、這一句不進對話。說到兩個地方的東西、名字是啟用的領域的
        （_gate_side），下面多一顆「看 <名字> 現在怎樣」等人按。content：同 start_turn。"""
        text, buttons = self._off_text(), decision.get("buttons") or []
        out = self._gate_save(job, {"action": PROGRAM, "case": OFF, "label": decision["picked"][0]["label"], "reason": got.get("reason", ""), "text": text,
                                    "events": [{"channel": "notice", "title": OFF, "text": text}],
                                    "buttons": [{"id": o["id"], "text": o["label"], "reason": o.get("why", "")} for o in buttons], "ask": decision.get("ask", "") if buttons else ""})
        self.case_gate(out, False)
        self.case_reply(text)
        if buttons:
            self._gate_pending = {"job": out["job"], "buttons": buttons, "content": content or job["said"], "after": True}
        return out

    def _gate_nomodel(self, job, said, down):
        """叫不到模型（A①；框架討論紀錄第九十三次、對話手冊〈沒有模型〉）：不叫 AI。程式寫一則——叫不到的原因、名單上查到的名字是什麼（名單上沒有的寫現在有哪些）——
        再照各領域的手冊列這一句能用的做法（handbook.offer），一顆按鈕一句「/」指令（send：網頁照自己打的那一句送出，照「/」直接叫、不叫 AI）。這一句跟叫的時候叫不到一樣
        留在對話裡（stopped：後面接 down 那一則），模型回來之後 AI 知道這一句沒答到。存一筆（PROGRAM，case 是 NOMODEL）：原因、列了哪幾節、為什麼列、每一顆是哪一句。"""
        reg, got = self.domain_registry(), job["roster"]
        known = {h["name"].casefold() for hs in got["hits"].values() for h in hs}
        offers = [dict(o, domain=n) for n, d in reg["domains"].items() for o in handbook.offer(d["asks"], said, got["hits"].get(n) or [], self.background_spec)]
        unknown = [w for w in names(said) + roster.numbered(said) if w.casefold() not in known and not _FILE.search(w)]
        lines = [f"叫不到模型：{down}。這一句沒有交給 AI。", self._roster_text(got["hits"]) if got["hits"] else "", self._gone_text(job)]
        lines += [f"{self._roster_labels([n])}的名單上沒有 {'、'.join(unknown)}（現在有：{have}）。" for n, have in got["have"].items() if unknown and have and reg["all"][n]["roster"]]
        lines += [f"{self._roster_labels([n])}的名單現在讀不到（{why}）。" for n, why in got["problems"].items()]
        lines += [f"手冊〈{o['ask']['name']}〉：{o['ask']['cannot']}" for o in offers if o["ask"]["cannot"]]
        buttons = []
        for o in offers:
            for k, (skill, args) in enumerate(o["steps"]):
                send = f"/{skill} {args}".strip()
                if send not in {b["send"] for b in buttons}:
                    order = f"第 {k + 1} 步（共 {len(o['steps'])} 步，照順序按）" if len(o["steps"]) > 1 else ""
                    buttons.append({"id": str(len(buttons) + 1), "text": send, "send": send, "reason": f"手冊〈{o['ask']['name']}〉{order}：{o['why']}"})
        if not buttons and not any(o["ask"]["cannot"] for o in offers):
            lines.append("手冊沒有這一句能用的做法" + ("" if got["hits"] else "（這一句裡找不到名單上的名字、也沒有手冊認得的字）") + "；打「/」看能用的指令。")
        lines.append("手冊沒寫的事、要找原因的要 AI：模型好了之後再問一次。")
        text = "\n".join(x for x in lines if x)
        self.stopped(down)
        out = self._gate_save(job, {"action": PROGRAM, "case": NOMODEL, "reason": down, "text": text, "events": [{"channel": "notice", "title": NOMODEL, "text": text}],
                                    "offers": [{"domain": o["domain"], "ask": o["ask"]["name"], "why": o["why"], "steps": [f"{s} {a}".strip() for s, a in o["steps"]]} for o in offers],
                                    "buttons": buttons, "ask": "照手冊的做法（點了跟自己打那一句一樣：程式照做，不叫 AI）：" if buttons else "", "title": "📖 沒有模型：照手冊的做法"})
        self.case_gate(out, False)
        if self._case:
            self._case["reply"] = text
        return out

    def _off_text(self, part=False):
        """挑了沒有啟用的領域（或主 session 自己做）時給人看的（程式寫的）：哪些沒有啟用、現在啟用的是哪些、去哪裡打開。part：跟啟用的一起挑的（答案下面那一句）。"""
        reg = self.domain_registry()
        own = [self.own_label()]
        off = "；".join([composite.domain_label(d) for d in reg["off"].values()] + ([] if reg["own_on"] else own))
        on = "；".join([composite.domain_label(d) for d in reg["domains"].values()] + (own if reg["own_on"] else [])) or "沒有"
        head = f"這一句也說到沒有啟用的（{off}），那一部分沒有查。" if part else f"這一句要用的沒有啟用（沒有啟用的：{off}），沒有查、也沒有交給 AI。"
        return head + f"現在啟用的：{on}；要打開，到「系統參數」的〈啟用的領域〉。"

    def off_note(self):
        """回合做完：跟啟用的領域一起挑了沒有啟用的那一行時，附在答案下面的那一句（那一部分沒有查）；沒有是空的。拿一次就清掉。"""
        text, self._off_said = getattr(self, "_off_said", ""), ""
        return text

    def _gate_first(self, job, role, opts, extra):
        """主 session 這一句的第一次回覆（或交回重挑的那一次）：同一段對話＋extra（人說的這一句；重挑時多前一次的回覆與程式的話），格式 first_schema；
        pick 不能用（check_pick：不在 opts、跟 action 對不上）再問一次，那一次 pick 改填名稱：小的模型文字寫對了（要交給哪個領域）、編號卻照抄上一次的
        （145 次重放錯 24 次，填名稱錯 1 次；第一次就填名稱反而比較差：設計筆記 2.263）→ {pick（清單的編號；挑不出來是 []）, reason, raw（用的那一次的原文）,
        parsed（parse_agent_reply）, error, ms}；記進 job（role：first／recheck）。opts：這一次能挑的那幾行（重挑時沒有問先前的）。"""
        names = [o["title"] for o in opts]
        got, err, calls, ms = self._main_json(extra, first_schema([x for o in opts for x in (o["id"], *o["codes"])]), lambda obj: check_pick(obj, opts),
                                              lambda why: _g("again", why=why, names="；".join(f"「{x}」" for x in names)), then=first_schema(names))
        raw = calls[-1]["raw"] if got else ""
        out = {**(got or {"pick": [], "reason": ""}), "raw": raw, "parsed": parse_agent_reply(raw) if got else None, "error": None if got else err, "ms": ms}
        job[{"first": "ai", "recheck": "recheck"}[role]] = {k: out[k] for k in ("pick", "sections", "filled", "reason", "error", "ms", "raw") if k in out}
        job["calls"] += [{"role": role, **c} for c in calls]
        return out

    def _gate_recall(self, job, book, current, opts, decision, got, extra, said):
        """挑了問先前的：程式先翻手冊「要看」的那幾節（一行一個編號）。人說的名字那幾行沒有的，再翻那幾行裡存過的結果每一筆的內容（inside）：
        都在某一筆的內容裡 → 照先前的答、答案在那幾筆（settle 的打開存過的結果：主 session 打開看了再回答），不再問一次；一行都沒有、或有名字
        哪裡都沒有：答案不可能在先前的東西裡，在同一段對話裡交回一次重挑（有第一次回覆才交回：got["raw"]；重挑不收問先前的；照重挑的做，挑不出來、
        挑了不清楚列按鈕問人交給哪裡查）；
        其他的在同一段對話裡再問一次照那幾行答，程式核對出處與名字（settle）→ (決定, 用的那一次回覆)。"""
        loaded = convmap.numbered(book["map"], current, decision["picked"][0]["look"])
        missing = lost(said, "\n".join(x["text"] for x in loaded)) if loaded else []
        found, missing = inside(missing, [(x["rid"], self._result_body(x["rid"])) for x in loaded if x.get("rid")]) if missing else ({}, [])
        job["loaded"] = loaded
        if found and not missing:                                       # 名字都在存過的結果的內容裡：交給主 session 打開那幾筆
            job["inside"] = found
            rids = set(found.values())
            return settle(decision, {"lines": [x["n"] for x in loaded if x.get("rid") in rids], "answer": "", "reason": ""}, loaded, opts, said), got
        if not loaded or missing:
            if not got.get("raw"):                                      # 按鈕按的：沒有可以交回的，照沒寫到做
                return self._gate_known(job, opts, extra, said, current, settle(decision, None, loaded, opts, said), got)
            kind = decision["picked"][0]["label"]
            seen = self._gate_roster(job, said)                         # 先前的沒有：查各領域的名單，有就寫在交回的那一則
            note = _g("recheck_names", names="、".join(missing), kind=kind) if loaded else _g("recheck_none", kind=kind)
            rest = [o for o in opts if o["action"] != MAP]              # 程式翻過了：重挑不收問先前的（清單照舊，格式與核對不給那一行）
            if seen["hits"]:                                            # 系統有這個名字：只挑交給哪個領域（同名的別處也可能有，照前面的對話挑）
                note += "\n" + _g("recheck_known", roster=self._roster_text(seen["hits"]))
                rest = [o for o in opts if o["action"] in (TASK, BUTTONS)]
            again = self._gate_first(job, "recheck", rest, extra + [{"role": "assistant", "content": got["raw"]}, program_message(note)])
            job["recheck"].update(missing=missing, note=note)
            redo = decide(rest, again)
            stray = seen["hits"] and redo["action"] == TASK and not task_goal(again) and not any(o["domain"] in seen["hits"] for o in redo["picked"])
            if stray or unlooked(job, redo, again):                     # 挑了名單上沒有的領域、又沒寫要交辦什麼（沒看系統查到的），或等於沒查就直接回：不算挑出來
                redo = {**redo, "action": BUTTONS, "case": UNMATCHED, "picked": []}
            redo, again = self._gate_known(job, opts, extra, said, current, redo, again)
            if redo["action"] == BUTTONS and redo["case"] not in (SEVERAL, KNOWN):      # 重挑挑不出來、挑了不清楚：列按鈕問人交給哪裡查
                redo = {**redo, "case": MISSING, "buttons": [o for o in opts if o["action"] in (OWN, TASK) and not o["off"]]}
            return {**redo, "missing": missing}, again
        blocks, last = [], None
        for x in loaded:
            if x["section"] != last:
                blocks.append(_g("answer_section", name=x["section"], what=x["what"]))
                last = x["section"]
            blocks.append(_g("answer_line", n=x["n"], text=x["text"]))
        prior = extra + ([{"role": "assistant", "content": got["raw"]}] if got.get("raw") else [])
        have = {x["n"] for x in loaded}
        ans, err, calls, ms = self._main_json(prior + [program_message(_g("recall_ask", lines="\n".join(blocks)))],
                                              recall_schema(len(loaded), (WRITTEN, UNWRITTEN)), lambda obj: check_recall(obj, have),
                                              lambda why: _g("answer_again", why=why))
        answer = {**(ans or {"lines": [], "answer": "", "reason": ""}), "error": None if ans else err, "ms": ms}
        job["answer"] = answer
        job["calls"] += [{"role": "answer", **c} for c in calls]
        return self._gate_known(job, opts, extra, said, current, settle(decision, answer, loaded, opts, said), got)

    def _gate_barred(self, job):
        """這一句不給挑的做法 → {做法: 為什麼}：程式已經知道不是的，格式就不收（不用多問 AI 一次；退回重挑的那一次也一樣）。存過的第一次回覆裡都找不到例外（設計筆記 2.273）：
        - 直接回、問先前的、不清楚：說的是要它做一件事（_gate_asked）；
        - 直接回：說到名字（名單上的、像名字的、用編號說的點）又是在問（句型站判的在問；以前看「哪、幾、嗎、呢」，「是否」「能否」不算問句）——沒查過的事不直接回答（待辦 #127）。
        句型站判不出來（None）就不照句型擋。"""
        said = job["said"]
        if self._gate_asked(job):
            return dict.fromkeys((DIRECT, MAP, BUTTONS), "說的是要做一件事")
        return {DIRECT: "說到名字又是在問，要查過才能答"} if (job["roster"]["hits"] or names(said) or roster.numbered(said)) and job.get("mood") == mood.ASK else {}

    def _gate_mood(self, job, said):
        """句型站（mood.judge；框架討論紀錄第一百零八次）：不帶對話、另外叫一次 AI（設定 MOOD_MODEL，沒設是主模型）→ 五種之一，判不出來是 None。
        記進 job：mood_call（判的、為什麼、哪個模型、多久、錯誤、提示的版本）與 calls（送出去的全文與原文，role 是 mood）。"""
        got = mood.judge(lambda **kw: self._timed_chat("mood", **kw), MOOD_MODEL or self.model, said)
        job["mood_call"] = {k: got[k] for k in ("mood", "group", "reason", "model", "ms", "error", "version")}
        _station_call(job, "mood", got)
        return got["mood"]

    def _gate_agree(self, job, asked, said):
        """對不對站（agree.judge；第一百一十一次）：在等「對嗎？」、人打的不是手冊的字——不帶對話、另外叫一次 AI（對話的模型）→ 對／不對／說了別的，
        判不出來是 None。記進 job：agree_call（判的、為什麼、哪個模型、多久、錯誤、提示的版本）與 calls（送出去的全文與原文，role 是 agree）。"""
        got = agree.judge(lambda **kw: self._timed_chat("agree", **kw), self.model, asked, said)
        job["agree_call"] = {k: got[k] for k in ("kind", "reason", "model", "ms", "error", "version")}
        _station_call(job, "agree", got)
        return got["kind"]

    def _gate_near(self, job):
        """這一句跟哪幾個領域有關 → [領域]，格式只給這幾個（清單的字不變）：名字對到它的名單、說到它手冊的說法，或說到它管的東西。小的模型理由寫對、編號填成別的領域
        （「第二站到了跟我說」填成音檔影像檔；設計筆記 2.277）。名字都沒對到、也沒說到手冊的說法時是空的（照舊全給）：只說到「node」「文件」這種字不夠準，拿來排除別的領域會擋錯。
        這段對話交給過的領域也算有關：前面在問程式碼裡的 <名字>，接著說「那 <名字> 呢？」，照前面的對話挑。
        只是在說明現況的那一小句（不是在問、以「了、過」結尾：「設定檔改好了，<名字> 開始跑了沒？」），說到的東西不算：兩個領域都挑就不走手冊那條路，26b 花 15～25 秒還答錯。"""
        found = {*job["roster"]["hits"], *job["spoken"]}
        live = "".join(p for p in _PART.findall(job["said"]) if asking(p) or not _PAST.search(p.strip()))
        return [n for n, words in self._things_said(live).items() if words or n in found | self._gate_used] if found else []

    def _gate_asked(self, job):
        """這一句是在要哪幾個領域做事（說到它的手冊要它做事的那幾節認得的字，又說到那個領域的東西：「第二站到了叫我」）→ [領域]。AI 有時把它挑成問先前的（背景剛好有一則很像的
        提醒，就回「已經設好了」）或要記住的，結果什麼都沒做（設計筆記 2.271）。要它做事的那幾節（handbook.requests）也算寫「做不到」的：在追 S1 時說「把 S1 取消」，
        AI 挑了問先前的、照在追的那幾行回「S1 模擬：兩站」，該回的是手冊的「做不到」（待辦 #167）。句型站判成在問、不要的不算，其他的都算（job 的 spoken 已經照這個查：
        handbook.spoken 的 doing）：「S1 你現在有在追嗎？」是在問，「不要取消 S1」是不要，都不算；「第二站到了跟我說」判成告訴也算（第一百一十次）。"""
        reg = self.domain_registry()["all"]
        return [n for n, got in job["spoken"].items() if any(name in handbook.requests(reg[n]["asks"], self.background_spec) for _, name in got)]

    def _roster_ask(self, said, current, seen):
        """列按鈕時問的那一句照實寫：人說的名字先前的東西沒有、名單上也沒有（現在有哪些），或名單讀不到；沒有這種名字的是 None（照 ASKS）。"""
        gone = [w for w in absent(names(said) + roster.numbered(said), "\n".join(x["text"] for rows in current.values() for x in rows))
                if not any(h["name"] == w for hs in seen["hits"].values() for h in hs)]
        if not gone or not (seen["have"] or seen["problems"]):
            return None
        words = "、".join(f"「{w}」" for w in gone)
        if seen["problems"]:
            return f"先前的東西裡沒有{words}；{self._roster_labels(seen['problems'])}的名單現在讀不到或不完整，不知道有沒有。要交給哪裡查？點一個："
        have = "；".join(x for x in seen["have"].values() if x)
        return f"先前的東西和{self._roster_labels(seen['have'])}的名單都沒有{words}" + (f"（現在有：{have}）" if have else "") + "。要交給哪裡查？點一個："

    def _gate_known(self, job, opts, extra, said, current, decision, got):
        """要列按鈕問人之前（不清楚、對不到、先前的沒寫到、兩種都像）都先經過這裡（〈先查再問〉）：各領域的名單上有人說的名字——只有一個領域有，直接交給它
        （跟人按了那顆按鈕走同一條：主 session 寫要做什麼、核對名字）；好幾個領域都有，只列那幾個。兩種都像的只看挑的那兩種：其中一個領域有就是它，
        要做什麼用這一次回覆寫的。都沒有的照舊列按鈕，問的那一句照實寫（_roster_ask）。不列按鈕的照原來的 → (決定, 用的那一次回覆)。
        關掉的領域的名單不查（_gate_roster；第八十一次）：對到的都是啟用的領域。"""
        if decision["action"] != BUTTONS:
            return decision, got
        seen, several = self._gate_roster(job, said), decision["case"] == SEVERAL
        found = [o for o in (decision["picked"] if several else opts) if o["domain"] in seen["hits"]]
        if not found:
            return (decision if several else {**decision, "ask": self._roster_ask(said, current, seen)}), got
        if len(found) == 1 and decision["case"] is None and job.get("kept") and not job["barred"]:       # 話裡有要記住的字、不是在問，AI 又說不清楚：要記著還是要查，只有人知道
            found += [o for o in opts if o["action"] == KEEP]
        if len(found) > 1:
            return {**decision, "case": KNOWN, "buttons": found}, got
        text = self._roster_text(seen["hits"])
        known = {"action": TASK, "case": KNOWN, "picked": found, "buttons": [], "then": None}
        return (known if several else {**known, "goal": self._gate_goal_ask(job, found[0], extra, said, current, known=text)}), {**got, "reason": text}

    def _gate_back(self, job, opts, extra, said, current, decision, got):
        """挑了「問先前的」，而那一則是查來的、會變的，背景也沒有正在追它（_told_about）：在同一段對話裡再問一題，只問這一句跟前面的對話是什麼關係——回顧（照那一則答，
        後面寫幾點查的）、往下（交給查它的那個領域查最新的；這一句說的是另一個領域管的東西——「那 <名字> 的容器呢？」——交給那一個）。會不會過期、要不要重查是程式判的，
        不問 AI（框架討論紀錄〈時效〉；使用者 2026-12-23）→ (決定, 用的那一次回覆)。要交給的那個領域沒有啟用：不問，照先前的答（後面寫幾點查的）。"""
        old, hits, sides = self._told_about(job, said, current), job["roster"]["hits"], job.get("sides")
        home = sides["other"] if sides else next(iter(hits), None) or (old or {}).get("domain")
        row = next((o for o in opts if o["domain"] and o["domain"] == home), None)
        if not old or not row or row["off"] or decision.get("then"):
            return decision, got
        note = _g("back", roster=(self._sides_found(job) if sides else self._roster_text(hits)) + "\n" if hits else "")
        ans, err, calls, ms = self._main_json(extra + [program_message(note)], back_schema((BACK, ONWARD)), check_back, lambda why: _g("back_again", why=why))
        job["calls"] += [{"role": "back", **c} for c in calls]
        job["back"] = {"which": (ans or {}).get("which"), "reason": (ans or {}).get("reason", ""), "told": old, "domain": home, "ms": ms, "error": None if ans else err}
        if not ans or ans["which"] == BACK:                             # 問不出來的照原來挑的（問先前的）
            return decision, got
        return ({"action": TASK, "case": AGAIN, "picked": [row], "buttons": [], "then": None, "goal": self._gate_goal(job, ans["goal"], said, current)},
                {**got, "reason": ans["reason"]})

    def _gate_side(self, job, opts, decision):
        """說到兩個地方的東西、AI 只挑了另一個領域的（那個領域關著、程式回沒有啟用的也一樣）：答案下面多一個「看 <名字> 現在怎樣」的按鈕（程式知道名字是哪個領域的；
        手冊〈說到兩個地方的東西〉；名字的那個領域也關著就不列）。其他的照原來的。"""
        sides = job.get("sides")
        if not sides or decision["action"] not in (TASK, OFF) or decision["buttons"] or [o["domain"] for o in decision["picked"]] != [sides["other"]]:
            return decision
        home, found = next(o for o in opts if o["domain"] == sides["home"]), f"{sides['names']}（{sides['what']}）"
        if home["off"]:
            return decision
        head = f"「{'、'.join(sides['words'])}」是沒有啟用的領域管的" if decision["action"] == OFF else f"上面答的是「{'、'.join(sides['words'])}」"
        return {**decision, "case": SIDES, "ask": f"{head}；要看 {found}，點：",
                "buttons": [dict(home, label=f"看 {sides['names']} 現在怎樣", why=f"{found}是{home['title']}的：{home['why']}")]}

    def _gate_keep(self, job, book, said, current, decision):
        """〈記住一件事〉：存、拿掉都是程式做 → 決定（say：回給人的那一則；kept：存了哪一件；buttons：不要了可以按）。說到手冊「拿掉」「問有哪些」那幾個字的不存，把記過的列出來、
        按了才拿掉（說到的東西記過的那幾件，沒有就全部，最新的在前）——那幾個字不一定是這個意思，最後一顆是「不是，幫我記住這一句」。跟別的一起挑的（keep），存了接著做另一件。"""
        self._memory_said, row = "", {"kind": decision["picked"][0]["kind"] if decision["action"] == KEEP else "記住", "action": KEEP, "domain": None}
        have, before = [], [x["text"] for x in current["這段對話"][-2:]]
        asked = {"hits": job["roster"]["hits"], "before": before, "points": bool(lists(book["points"], said))}
        try:
            have = self.memory_items()
            drop = lists(book["drop"], said)
            if drop or lists(book["asks"], said):
                about = self.memory_about(asked["hits"]) or have
                if not about:
                    return {**decision, "say": "現在沒有記住任何事。", "buttons": []}
                rows = [{**row, "label": _clip(memory.line(x)), "why": "拿掉這一件", "drop": [x["id"]]} for x in reversed(about[-MEMORY_SHOW:])]
                rows += [{**row, "label": "全部拿掉", "why": f"記住的 {len(have)} 件都拿掉", "drop": [x["id"] for x in have]}] if len(have) > 1 else []
                rows.append({**row, "label": "不是，幫我記住這一句", "why": said, "keep": {"said": said, **asked}})
                say = "要拿掉哪一件？點一個。" if drop else "你請我記住的：\n" + "\n".join(f"- {memory.line(x)}" for x in reversed(about))
                return {**decision, "say": say, "title": "記住的事", "ask": "拿掉哪一件：" if drop else "要拿掉的話：", "buttons": [{**r, "id": str(n)} for n, r in enumerate(rows, 1)]}
            item = self.memory_keep(said, **asked)
        except (OSError, ValueError) as e:
            return {**decision, "say": f"沒有記住：{e}。", "buttons": []}
        if decision["action"] != KEEP:                  # 接著做另一件：做完再寫記住了什麼
            self._memory_said = memory.kept(item)
            return {**decision, "kept": item["id"]}
        return {**decision, "say": memory.kept(item), "kept": item["id"], "title": "記住的事", "ask": "不要了的話：",
                "buttons": [{**row, "id": "1", "label": "不用記了", "why": "把剛剛這一件拿掉", "drop": [item["id"]]}]}

    def _memory_pressed(self, opt):
        """按了記住的事下面的按鈕 → 給人看的一句；對話裡也留一句（之後問記得什麼才對得上）。"""
        try:
            if opt.get("keep"):
                text = memory.kept(self.memory_keep(**opt["keep"]))
            else:
                gone = self.memory_drop(opt["drop"])
                text = "拿掉了：" + "、".join(f"「{x['said']}」" for x in gone) + "。" if gone else "這一件已經不在了。"
        except (OSError, ValueError) as e:
            text = f"沒有改成：{e}。"
        with self.messages_lock:
            self.messages.append(program_message(_g("memory_pressed", label=opt["label"], text=text)))
        return text

    def _gate_goal(self, job, wrote, said, current):
        """主 session 寫的交辦的 goal（wrote）核對名字（checked_goal）→ 用的 goal（沒過或沒寫是 ""：照原話）；記進 job。"""
        known = "\n".join(x["text"] for rows in current.values() for x in rows)
        used, why = checked_goal(said, wrote, known)
        job["goal"] = {"wrote": wrote, "used": used, "why": why}
        return used

    def _gate_goal_ask(self, job, opt, extra, said, current, known=""):
        """人按了領域（或只有這個領域的名單上有人說的名字，known：查到的那一句）：主 session 在同一段對話裡寫要交給它做什麼（goal_ask 是人說的那一句
        後面另一則程式的話；格式 goal_schema）→ 核對過的 goal（_gate_goal）。"""
        lead = _g("goal_known", roster=known, label=opt["label"]) if known else _g("goal_pressed", label=opt["label"])
        got, err, calls, ms = self._main_json(extra + [program_message(_g("goal_ask", lead=lead))], goal_schema(), check_goal,
                                              lambda why: _g("goal_again", why=why))
        job["calls"] += [{"role": "goal", **c} for c in calls]
        used = self._gate_goal(job, (got or {}).get("goal", ""), said, current)
        job["goal"].update(reason=(got or {}).get("reason", ""), error=None if got else err, ms=ms)
        return used

    def _gate_apply(self, job, decision, content, problems=None, save=True, first=None):
        """照決定設好這一回合：列按鈕的等人按；其他的這一句進對話、設做法（_gate_mode）——第一次回覆能用的記下來（_first_reply_raw：ask_ai 先回它）、
        交辦寫好程式的那一則、照先前的答到了寫好那一則（_program_reply）、答案要打開存過的結果記下 #編號（_gate_open）；答案下面的按鈕（去<領域>查最新的）
        也等人按。"""
        picked = decision.get("picked") or []
        top = picked[0] if picked else {}
        buttons = decision.get("buttons") or []
        out = {"action": decision["action"], "case": decision.get("case"), "kind": top.get("kind"), "label": top.get("label"), "domain": top.get("domain"),
               "reason": decision.get("reason", ""), "buttons": [{"id": o["id"], "text": o["label"], "reason": o.get("why", "")} for o in buttons],
               "ask": (decision.get("ask") or ASKS.get(decision.get("case"), ASKS[None])) if buttons else ""}
        for k in ("cited", "answer", "open", "unnamed", "missing", "goal", "kept", "title"):
            if decision.get(k):
                out[k] = decision[k]
        filled = (job.get("recheck") or job.get("ai") or {}).get("filled")
        if filled:                              # 照理由寫的名稱、不照編號的（check_pick）：編號原來指的那一行
            out["filled"] = [o["label"] for o in job["options"] if o["id"] in filled]
        domains = [o["domain"] for o in picked if o.get("domain")]
        if len(domains) > 1:                    # 兩個領域都挑了（兩件都問的）：領域 session 照原話自己挑，這裡只記下來
            out["domains"] = domains
        looked = (job.get("roster") or {}).get("hits")
        looked = (self._sides_found(job) if job.get("sides") else self._roster_text(looked) if looked else "") + self._gone_text(job)
        if looked:                              # 給人看的：系統先查到這一句裡的名字是什麼
            out["looked"] = looked
        if problems:
            out["problems"] = problems
        if save:
            out = self._gate_save(job, out)
        else:
            out["job"] = job["id"]
        self.case_gate(out, decision["action"] == BUTTONS)
        if buttons:                             # 列按鈕的、答案下面的（after：答完了才按）都等人按
            self._gate_pending = {"job": out["job"], "buttons": buttons, "content": content or job["said"], "after": decision["action"] != BUTTONS}
        if decision["action"] == BUTTONS:
            return out
        self._gate_mode = decision["action"]
        self._gate_open, self._task_looked, self._task_sides, self._task_home, self._task_tried = None, "", None, None, None
        self.own_half(job["said"], decision.get("case") == BOTH)       # 要寫的檔案、自己還有一半要做（turn_guard.py）
        with self.messages_lock:
            self.messages.append({"role": "user", "content": content or job["said"]})
        if decision["action"] == TASK:
            self._gate_used.update(domains)
            said = job["said"]
            attached = content[len(said):] if content and content != said and content.startswith(said) else ""     # 附圖的分析（web_app/flows.py）
            goal = decision.get("goal") or ""
            hits = self._gate_names(job, top.get("domain"), goal)       # 名字是什麼另外交給領域 session，不放進交辦的話：那是主 session 說的，留在對話裡它會照著編
                                                                        # （說到兩個地方的東西、名字是別的領域的：不管交給哪個領域，各是什麼都寫）
            found = {**((job.get("roster") or {}).get("hits") or {}), **({top.get("domain"): hits} if hits else {})}
            self._task_sides = job.get("sides")
            self._task_looked = (self._sides_found(job) if self._task_sides else self._roster_text(found) if found else "") + self._gone_text(job)
            self._task_tried = top.get("tried")                          # 人按了「不是問這個」：不照手冊，帶著剛剛那一次的經過
            sides = self._task_sides
            # 只挑了一個領域、名字都是它的：領域 session 先照那個領域的手冊做（domain_session._book）。名字分在兩個領域名單上的不照：手冊只答得了這一邊，小的模型會漏掉另一邊
            if len(set(domains)) == 1 and not set(found) - {domains[0]} and (not sides or sides["home"] == domains[0]) and not self._task_tried:
                known = {h["name"].casefold() for hs in found.values() for h in hs}
                self._task_home = {"domain": domains[0], "found": [{"name": h["name"], "what": h["what"], "kind": h.get("kind", "")} for h in found.get(domains[0]) or []],
                                   "lost": [w for w in names(f"{said} {goal}") + (roster.numbered(said) if self.domain_registry()["all"][domains[0]]["roster"] else [])
                                            if w.casefold() not in known and not _FILE.search(w)],       # 用編號說的點也算（「99 號點」）；檔案、路徑、topic 不是領域的東西的名字
                                   "whole": domains[0] not in job["roster"]["problems"],       # 名單整份讀得到：上面沒有的就是沒有，不是讀不到
                                   "read": job["roster"]["read"].get(domains[0], []),          # 讀到了的那幾種：上面沒有的名字不是那一種（handbook._named）
                                   "doing": bool(job.get("doing")), "mood": job.get("mood"),   # 句型站判的：要它做事的才寫「是〈…〉的說法」（domain_session._book_pick）
                                   "other": {"words": sides["words"], "text": self._sides_text(sides)} if sides else None}     # 又說到別的領域管的東西：問的是那個東西就不照手冊
            self._program_reply = json.dumps({"thought": _g("program_task" if goal else "program_task_raw", kind=top.get("label", "")),
                                              "reply": _g("program_task_reply"), "action": {"task": task_of(said, attached, goal)}}, ensure_ascii=False)
        elif decision.get("case") == FOUND:
            cited = [x for x in job.get("loaded") or [] if x["n"] in decision["cited"]]
            old = (job.get("back") or {}).get("told") or {}     # 問過是回顧（AI 照的可能是人問的那一行）
            self._told_from = self._told_cited(cited) or old
            when = f"（{_clock(self._told_from['at'])} 查的）" if old or any(x.get("told") for x in cited) else ""      # 照的是說過的、會變的：寫明那是幾點的（〈時效〉）
            self._program_reply = json.dumps({"thought": _g("program_answer", lines="、".join(map(str, decision["cited"]))),
                                              "reply": decision["answer"] + when, "action": None}, ensure_ascii=False)
        elif decision.get("case") == OPEN:
            self._gate_open = decision["open"]
            self._told_from = self._told_of(self._archive_meta(e["file"]) for e in self._index_entries((), ("tool", "vision"), None) if e["id"] in decision["open"])
        elif decision["action"] == KEEP:
            self._program_reply = json.dumps({"thought": _g("program_keep", kind=top.get("label", "")), "reply": decision["say"], "action": None}, ensure_ascii=False)
        elif first and usable(decision["action"], first.get("parsed")):
            self._first_reply_raw = first["raw"]
        return out

    def _gate_save(self, job, out):
        """存一筆（新的一句）→ out 多帶 job（這一筆的編號）。這一句先把「對嗎？」取消了的（start_turn 的 _card）：多帶 cancelled（AI 挑了哪一個）
        與收卡片的那一則（events 排在前面）——每一條出口都經過這裡，網頁照它寫一行、收卡片。"""
        store = self.gate_store()
        jid = store.new_id()
        store.prune(GATE_JOBS_KEEP)
        for call in job.pop("calls", []):
            store.append(jid, "calls.jsonl", {"model": job["model"], **call})
        card = job.pop("_card", None)
        if card:
            out = {**out, "cancelled": card["label"], "events": card["events"] + (out.get("events") or [])}
        store.save({**job, "id": jid, "decision": {k: v for k, v in out.items() if k != "events"}})
        return {**out, "job": jid}
