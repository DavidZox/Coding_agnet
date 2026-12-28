"""規則地圖〈你問的那條路〉的資料（deck_data.py 叫它；投影片在 rules_slides.py）：使用者第一百零五次「「你問的」那條路（第一關、手冊、核對）也要一份規則地圖嗎」、
第一百零六次「3.可以，基本上我覺得這塊跟關鍵字有關，或是這些跟語意判斷有關的要寫清楚，不然很難掌握整個上下文的邏輯，因為這裡很多都是在進AI前就處理了，我需要知道清楚一點，請白話說明」。

- 每一條規則指的程式位置（WHERE）照那一行的字現找行號，找不到就停（程式改了，改這裡）。
- 程式對的字照手冊的原文讀：對話手冊（skills_system/conversation/HANDBOOK.md）〈回「對嗎？」〉的對、不對與〈記住一件事〉的認得的字、拿掉；
  調度系統手冊第二部分（skills_system/rmf_dispatch/HANDBOOK.md）照程式自己的讀法讀（composite.load_domain，跟執行時同一份）：每一節的認得的字、對象、是不是要它做事的。
- 「在問」的字照程式的規則讀（gate._WHAT、handbook.ASKS），不另外抄一份。
- 第三張的例子（PROBES）每一次產生都照現在的程式實際判一次（不叫模型、不連調度系統）；判的跟寫好的不一樣就停：程式改了，改這裡的例子與投影片的說明。
- 第一百零八次起句型（在問、要它做事、不要）交給句型站（mood.py）：那幾句的「現在怎麼判」寫句型站量到的（rules_slides.py 的 MOOD_SEEN），不是程式對字。
"""
import os
import re
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJECT)
from agent_core.common.config import CONVERSATION_DIRNAME, HANDBOOK_NAME   # noqa: E402
from agent_core.domain_session import handbook                            # noqa: E402
from agent_core.execution import composite                                # noqa: E402
from agent_core.execution.direct import DirectMixin                       # noqa: E402
from agent_core.main_session import gate                                  # noqa: E402
from agent_core.retrieval.lookup import names as name_words               # noqa: E402

DOMAIN = "rmf_dispatch"                     # 例子用的領域（只開調度系統）
G, R, H = "agent_core/main_session/gate.py", "agent_core/retrieval/", "agent_core/domain_session/"
WHERE = {                                   # 鍵 → (檔案, 那一行有的字)
    "slash": ("web_app/commands.py", "def handle_slash_command(message, events):"),
    "direct": ("agent_core/execution/direct.py", "def parse_direct(text):"),
    "yes_no": (G, "def yes_no(book, said):"),
    "asking": (G, "def asking(said):"),
    "mood": ("agent_core/main_session/mood.py", "def judge(chat, model, said, now=None):"),
    "gate_mood": (G, "def _gate_mood(self, job, said):"),
    "agree": ("agent_core/main_session/agree.py", "def judge(chat, model, asked, said):"),
    "gate_agree": (G, "def _gate_agree(self, job, asked, said):"),
    "asked": (G, "def _gate_asked(self, job):"),
    "unlooked": (G, "def unlooked(job, decision, got):"),
    "goal": (G, "def _gate_goal(self, job, wrote, said, current):"),
    "things": (R + "lookup.py", "def _things_said(self, said):"),
    "book_pick": (H + "domain_session.py", "def _book_pick(self, job, d):"),
    "only_name": (H + "handbook.py", "def only_name(text, found):"),
    "problems": ("agent_core/verification/report_checks.py", "def _problems(self, job, given, items=None):"),
    "book_done": ("agent_core/main_session/orchestrator.py", "self._book_done = {\"domain\""),
    "book_button": (G, "def book_button(self, jid, content=None):"),
    "load": (G, "def load(base):"),
    "lists": (G, "def lists(words, said):"),
    "names": (R + "lookup.py", "def names(text):"),
    "match": (R + "roster.py", "def match(said, words, listed, thing):"),
    "spoken": (H + "handbook.py", "def spoken(asks, text, kinds, requests=(), doing=True):"),
    "look": (R + "lookup.py", "def _gate_look(self, job, current, said):"),
    "barred": (G, "def _gate_barred(self, job):"),
    "near": (G, "def _gate_near(self, job):"),
    "nomodel": (G, "def _gate_nomodel(self, job, said, down):"),
    "first": (G, "def _gate_first(self, job, role, opts, extra):"),
    "check_pick": (G, "def check_pick(obj, opts):"),
    "claims": (G, "def claims(words, reply):"),
    "menu": (H + "handbook.py", "def menu(asks, kinds):"),
    "book_ask": (H + "domain_session.py", "def _book_ask(self, job, role, system, user, schema, check):"),
    "accept": (H + "handbook.py", "def accept(rows, asks, acts, items, found, lost, none, others=()):"),
    "plan": (H + "handbook.py", "def plan(asks, picks, items, found, lost=(), read=(), whole=lambda skill: False):"),
    "book_answer": (H + "domain_session.py", "def _book_answer(self, job, d):"),
    "answers": ("agent_core/verification/answers.py", "def answer_problems("),
    "reply_check": ("agent_core/verification/turn_guard.py", "def reply_check(self, parsed):"),
}


THING = {"thing"}                           # 例子裡的 S1 在模擬的名單上是工作包（roster 的 kind）
PROBES = [                                  # 第三張的例子：(鍵, 說法, 照哪一條判, 名字是哪幾種, 現在的程式判的)
    ("cancel_not", "不要取消 S1", "spoken", THING, [("取消", "做事")]),            # 句型站判成不要時 doing 是 False，這幾個字就不算（第三張照句型站寫）
    ("keep_next", "S1 之後要去哪", "keep", None, ["之後"]),
    ("yes_ah", "對啊", "yes_no", None, "不算"),
    ("yes_ok", "OK", "yes_no", None, "不算"),
    ("cn_name", "一號車在哪", "names", None, []),
    ("robot", "每台機器人的電量剩多少", "spoken", set(), []),
    ("car", "每台車的電量剩多少", "spoken", set(), [("電量", "問")]),
]


def probes(book, asks, requests):
    """PROBES 照現在的程式判一次 → {鍵: {said, rule, got, sections（spoken 對到的節）}}；判的跟寫好的不一樣就停。"""
    out = {}
    for key, said, rule, kinds, want in PROBES:
        hits = handbook.spoken(asks, said, kinds, requests) if rule == "spoken" else []          # doing 照預設（要它做事的字算）：只看字對不對得到
        got = {"spoken": [(w, "做事" if name in requests else "問") for w, name in hits],
               "keep": gate.lists(book["keep"], said) if rule == "keep" else None,
               "yes_no": {True: "對", False: "不對", None: "不算"}[gate.yes_no(book, said)] if rule == "yes_no" else None,
               "asking": gate.asking(said) if rule == "asking" else None,
               "names": name_words(said) if rule == "names" else None}[rule]
        if got != want:
            sys.exit(f"[ERROR] 「{said}」現在的程式判成 {got}，rules_data.py 寫的是 {want}：程式改了，改 PROBES 與第三張的說明")
        out[key] = {"said": said, "rule": rule, "got": got, "sections": [name for _, name in hits]}
    return out


def where():
    out = {}
    for key, (rel, text) in WHERE.items():
        with open(os.path.join(PROJECT, rel), encoding="utf-8") as f:
            lines = f.read().split("\n")
        hit = next((i for i, x in enumerate(lines) if text in x), None)
        if hit is None:
            sys.exit(f"[ERROR] {rel} 找不到「{text}」（{key}）：程式改了，改 rules_data.py 的 WHERE")
        out[key] = f"{rel}:{hit + 1}"
    return out


def sections(rel):
    """手冊 → [(節的名稱, {標籤: 內容}, 那一節的第一行)]（## 開頭的每一節，「- 標籤：內容」的每一行；# 開頭的大標題到下一節之間的說明不算哪一節的）。"""
    with open(os.path.join(PROJECT, rel), encoding="utf-8") as f:
        lines = f.read().split("\n")
    out = []
    for i, x in enumerate(lines):
        if x.startswith("# ") or x.startswith("## "):
            out.append((x[3:].strip() if x.startswith("## ") else None, {}, i + 1))
        elif out and (m := re.match(r"- ([^：]{1,8})：(.+)", x)):
            out[-1][1].setdefault(m.group(1), m.group(2).strip())
    return [x for x in out if x[0]]


def words(text):
    return [w.strip() for w in text.split("、") if w.strip()]


def collect():
    conv = os.path.join("skills_system", CONVERSATION_DIRNAME, HANDBOOK_NAME)
    book = {name: (tags, at) for name, tags, at in sections(conv)}
    need = {"回「對嗎？」": ("對", "不對"), "記住一件事": ("認得的字", "拿掉", "說做了")}
    for name, keys in need.items():
        if name not in book or any(k not in book[name][0] for k in keys):
            sys.exit(f"[ERROR] {conv} 沒有〈{name}〉的「{'」「'.join(keys)}」：對話手冊改了，改 rules_data.py")
    dom = os.path.join("skills_system", DOMAIN, HANDBOOK_NAME)
    base = os.path.join(PROJECT, "skills_system")
    tools = os.path.join(base, "tools")
    d = composite.load_domain(base, tools, DOMAIN)                  # 程式讀到的那一份（跟執行時同一個讀法）
    if d["problems"] or d["ask_problems"] or not d["asks"]:
        sys.exit(f"[ERROR] {DOMAIN} 的手冊程式讀不了：{(d['problems'] + d['ask_problems'])[:3]}")
    requests = handbook.requests(d["asks"], lambda skill: DirectMixin.background_spec(SimpleNamespace(tools_dir=tools), skill))
    at = {name: line for name, _, line in sections(dom)}
    asks = [{"name": a["name"], "words": a["words"], "of": a["of"], "cannot": bool(a["cannot"]), "request": a["name"] in requests,
             "line": at.get(a["name"])} for a in d["asks"]]
    book_ = gate.load(base)[0]
    return {"where": where(), "conv": conv, "domain_book": dom, "probes": probes(book_, d["asks"], requests),
            "yes": words(book["回「對嗎？」"][0]["對"]), "no": words(book["回「對嗎？」"][0]["不對"]), "yes_line": book["回「對嗎？」"][1],
            "keep": words(book["記住一件事"][0]["認得的字"]), "drop": words(book["記住一件事"][0]["拿掉"]), "keep_line": book["記住一件事"][1],
            "done": words(book["記住一件事"][0]["說做了"]), "kinds": [k["name"] for k in book_["kinds"]], "things": composite.thing_words(d),
            "what": gate._WHAT.pattern.split("|"), "ends": re.findall(r"[^|()\[\]$？?]+", handbook.ASKS.pattern), "asks": asks}
