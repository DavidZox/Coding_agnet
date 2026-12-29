"""主 session 這一側的交辦（2026-11-23 框架，docs/框架討論紀錄.md）：SkillAgent 的 mixin。

1. **領域**（skills_system/DOMAIN.md）：〈領域〉每個領域一行，連到它的 SKILLS.md（說明、不包含什麼、〈做法〉、有骨架的技能、工具）；
   〈共用的工具〉主 session 與領域 session 都直接用（回顧存檔）；〈主 session 自己的工具〉是第一關「主 session 自己做」用的（本機的目錄、檔案、表格、指令），
   跟著開關（DOMAINS_OWN）——其他的工具都只歸一個領域（第八十一次：一個工具一個主人，開關的規則就一條）。
   主 session 的 system prompt 多一節「交辦」（domain_block）：怎麼交辦，與每個領域一行（標題、說明的第一句），讓主模型知道哪些事要交辦。
   領域的工具（共用的與主 session 自己的以外）從主 session 的技能索引拿掉（skills_index_text），主模型直接叫的時候程式擋下來（domain_gate；有骨架的技能的
   名稱也擋）；領域 session 裡只能用它選的領域的工具與共用的工具（agent._sub_allowed）。規格有問題的領域不列、它的工具也不擋，問題放進通知。
   啟用的領域（with_on；設定 AGENT_DOMAINS_ON，空的照 DOMAIN.md 的〈預設啟用〉）：主 session 看到的（角色那一句、交辦一節、第一關的清單、先查的名單）照全部的領域寫（all），
   跟全部打開時一字不差——問的是哪個領域的事由 AI 判，有沒有啟用由程式擋（gate.py：挑了關掉的，程式直接回沒有啟用；使用者第七十六次）；領域 session 只看啟用的（domains）；
   關掉的另外放（off），它的工具照舊擋（hidden、skills 涵蓋全部），主模型叫了回「沒有啟用」（tool_off）；「主 session 自己做」關掉時（own_on），
   主 session 自己的工具也一樣（own_off）。關掉的誰都不能用：網頁打「/」也不執行（switched_off；第八十一次）。
2. **交辦**（run_task，F1）：主模型在 action 填 {"task": {"goal", "background", "constraints", "items"}}——子目標、使用者說明的背景、要求的
   限制與要回答的項目，不指定領域；每一筆 {quote}：一字不改地抄使用者的原話（這段對話裡使用者說過的任何一則，_user_words；框架討論紀錄
   第 6 輪的 B、第 27 輪：關鍵資訊由程式原樣帶著走，領域 session 照原話判斷項目的意思；背景與限制是第 32 輪的 U1，只用來理解）。
   三欄不是原話的由程式拿掉、不交回（第 33 輪的 V1、第 34 輪的 W1b）；一輪還沒有收下的交辦時，最新這一則的問句有一段不在項目的，程式把整句
   放進項目（_ask_items，第 34 輪）。程式核對（子目標不是空的、項目 1～DOMAIN_ITEMS_MAX 項、最新這一則的每一段都有放進一欄、
   跟這一回合交辦過的不一樣、同一個項目最多 DOMAIN_ITEM_TRIES 次），交給領域 session
   （agent_core/domain_session/domain_session.py：選領域、一次一個技能、太長就提煉、決定回報或再選）。同一個問題再交辦時，之前幾次的經過（每一步的技能
   與結果）一起交下去。結果存成 #編號，報告交回主模型（DOMAIN_RESULT_HEAD 開頭：程式整理好的，不再提煉），後面接依報告回答的說明。
3. **問使用者**：領域 session 停在確認關卡時，程式把問題直接給使用者（domain_pending、domain_ask_text），answer_domain 接回同一步、
   cancel_domain 取消（照做到的收尾）。
4. **依報告回答**（F6）：這一回合有交辦的報告時，回覆的 schema 多 answers（domain_items 的每一項一筆：答到／查不到、回答、出處）。
   domain_reply_check 核對（answers.answer_problems）：每一項都有、答到的出處在報告裡（#編號要是交辦的結果或這一回合執行過的工具結果，
   _known_ids）、回答裡的數字與名稱在出處那幾段裡、查不到的寫了原因，回覆開頭寫的出處也要在報告裡；報告裡這一項的回答寫的編號與數字，
   回答裡也要有（answers.dropped：漏了報告的編號，B）；沒過的只把那幾項交回修一次。
   domain_render 照項目排使用者看到的回答，每一項附出處那一行的原文（從報告取），還是沒過的標「沒有通過核對」。
   這一回合沒有交辦的報告、主模型直接回答時，使用者這一則列了編號的項目（1. … 2. …）就核對每一項都答了（direct_reply_check），漏了交回一次。
"""
import json
import os
import re

from ..verification import answers, limits
from ..execution import composite, skill_spec
from ..domain_session import domain_session
from ..common import prompt_files
from ..common.protocol import answers_text, no_answer, parse_agent_reply
from ..common.config import DOMAIN_INDEX_NAME, DOMAIN_ITEM_TRIES, DOMAIN_ITEMS_MAX, DOMAIN_MODEL, DOMAIN_QUOTE_LINES, DOMAIN_RESULT_HEAD, DOMAINS_ALL, DOMAINS_OWN

_ENTRY = re.compile(r"^- \[([A-Za-z0-9_]+)\]\(([^)]+)\)")
_INDEX_LINE = re.compile(r"^- \[([A-Za-z0-9_]+)\]\([^)\s]+\.md\)")     # 連到 tools/ 或領域資料夾裡的技能檔（標準框架第 2 步）
_YES = ("y", "yes", "是", "好", "同意", "可以", "1")
ON_SECTION = "預設啟用"          # DOMAIN.md 的那一節：網頁沒改過時啟用的領域（with_on）
OWN_SECTION = "主 session 自己的工具"    # DOMAIN.md 的那一節：第一關「主 session 自己做」用的工具（跟著開關 DOMAINS_OWN）


def _d(key, /, **fields):
    """prompts/harness/domain.md 的一則：交辦的結果、核對沒過的說明。"""
    return prompt_files.load("harness/domain.md", key, **fields)


_SENTENCE_END = re.compile(r"[？。！]|[?!](?=\s|$)")   # 一句的結尾：「？」「。」「！」，或「?」「!」後面是空白或結尾（a?b 這種寫法裡的不算）


_WIDTH = {c: chr(c - 0xFEE0) for c in range(0xFF01, 0xFF5F)} | {0x3000: " "}   # 全形的英數與標點 → 半形；全形空白 → 空白


def _loose(text):
    """原話的寬鬆比對用（框架討論紀錄第 46 輪）：全形的英數與標點換成半形、拿掉空白 → (比對用的字串, 每一個字在 text 的位置)。"""
    out, where = [], []
    for i, ch in enumerate(text):
        ch = _WIDTH.get(ord(ch), ch)
        if not ch.isspace():
            out.append(ch)
            where.append(i)
    return "".join(out), where


def _in_words(quote, said):
    """交辦抄的一則原話（項目、背景、限制）→ 要存的原話，不是原話回 None。先照原樣找（使用者說過的話 _user_words；空白正規化、去掉外面的
    引號）：找到就照模型抄的存（以前的做法，字不變）。找不到再寬鬆比——全形與半形的英數、標點當成一樣，空白不算（框架討論紀錄第 46 輪）——
    比得到的存使用者原本的那一段：項目、背景、限制裡永遠是原話，歸屬（_uncovered）、問句放進項目（_ask_items）照舊找得到。
    「、」與「,」、「。」與「.」、大小寫不一樣還是算改寫。"""
    q = composite._unquote(quote)
    if not q:
        return None
    if q in said:
        return quote
    lq, _ = _loose(q)
    ls, where = _loose(said)
    k = ls.find(lq) if lq else -1
    return said[where[k]:where[k + len(lq) - 1] + 1] if k >= 0 else None


def _sentence_ends(text):
    """照句尾分句 → [(這一句的開始, 句尾的位置, 句尾之後的位置)]；最後沒有句尾的那一段也算（句尾的位置＝之後的位置＝字串長度）。"""
    out, start = [], 0
    for stop, nxt in [(m.start(), m.end()) for m in _SENTENCE_END.finditer(text)] + [(len(text), len(text))]:
        out.append((start, stop, nxt))
        start = nxt
    return out


def ask_parts(text):
    """使用者這一則裡每一段要交辦的話（框架討論紀錄第 31 輪）→ [(開始, 結束, 顯示的寫法)]：照句尾分句，最後沒有句尾的那一段也算；
    一句裡用「、」接的每一段各算一段（「發布到哪個 topic、頻率多少、會不會發 TF？」是三段）。結束是那一段最後一個字的下一個位置；句子的最後一段
    顯示時附上句尾。沒有字的不算。"""
    out = []
    for start, stop, nxt in _sentence_ends(text):
        pieces = text[start:stop].split("、")
        pos = start
        for k, piece in enumerate(pieces):
            body = piece.strip()
            if body:
                s = pos + len(piece) - len(piece.lstrip())
                out.append((s, s + len(body), body + (text[stop:nxt] if k == len(pieces) - 1 else "")))
            pos += len(piece) + 1
    return out


def ask_sentences(text):
    """使用者這一則的每一句（分句跟 ask_parts 一樣；框架討論紀錄第 34 輪）→ [(開始, 結束, 那一句（含句尾）, 是不是問句（「？」「?」結尾）)]；沒有字的不算。"""
    out = []
    for start, stop, nxt in _sentence_ends(text):
        raw = text[start:nxt]
        body = raw.strip()
        if body:
            s = start + len(raw) - len(raw.lstrip())
            out.append((s, s + len(body), body, text[stop:nxt] in ("？", "?")))
    return out


def said_items(text):
    """使用者這一則照原話分成要回答的項目：每一句一項；超過 DOMAIN_ITEMS_MAX 句的整則一項。"""
    parts = [s for _, _, s, _ in ask_sentences(text)]
    return parts if 0 < len(parts) <= DOMAIN_ITEMS_MAX else [text]


def _spans(text, quotes):
    """每一則原話（_unquote）在 text 裡出現的每一個位置 → [(開始, 結束)]。"""
    out = []
    for it in quotes:
        q = composite._unquote(it)
        at = text.find(q) if q else -1
        while at >= 0:
            out.append((at, at + len(q)))
            at = text.find(q, at + 1)
    return out


def load_registry(base_path, tools_dir):
    """DOMAIN.md → {"domains": {名稱: composite.load_domain 的結果}, "shared": [工具], "own": [主 session 自己的工具], "hidden": {工具: 領域}, "skills": {有骨架的技能: 領域},
    "problems": [...], "ask_problems": [...], "default_on": 〈預設啟用〉的領域（沒有那一節是 None＝全部；DOMAINS_OWN 是主 session 自己做）, "on_problems": 〈預設啟用〉寫了〈領域〉裡沒有的名字
    （那幾行不算）}。hidden 是領域的工具裡不是共用的、也不是主 session 自己的：主 session 不直接用。沒有 DOMAIN.md＝沒有領域（主對話照舊）；
    規格有問題的領域不列，它的工具也不擋；手冊「人問的事」寫錯的（ask_problems）領域照列、那幾句照沒有手冊的方式做。"""
    out = {"domains": {}, "shared": [], "own": [], "hidden": {}, "skills": {}, "problems": [], "ask_problems": [], "default_on": None, "on_problems": []}
    try:
        with open(os.path.join(base_path, DOMAIN_INDEX_NAME), encoding="utf-8") as f:
            lines = f.read().split("\n")
    except OSError:
        return out
    section, names = None, []
    for ln in lines:
        if ln.startswith("## "):
            section = ln[3:].strip()
            if section == ON_SECTION:
                out["default_on"] = []
        elif (m := _ENTRY.match(ln)) and section in ("領域", "共用的工具", OWN_SECTION, ON_SECTION):
            {"領域": names, "共用的工具": out["shared"], OWN_SECTION: out["own"], ON_SECTION: out["default_on"]}[section].append(m.group(1))
    out["on_problems"] = [n for n in out["default_on"] or [] if n not in names and n != DOMAINS_OWN]
    for name in names:
        d = composite.load_domain(base_path, tools_dir, name)
        if d["problems"]:
            out["problems"] += [f"{name}：{p}" for p in d["problems"]]
            continue
        out["domains"][name] = d
        out["ask_problems"] += d["ask_problems"]
        for t in d["tools"]:
            if t not in out["shared"] and t not in out["own"]:
                out["hidden"].setdefault(t, name)
        for sk in d["skills"]:
            out["skills"].setdefault(sk, name)
    return out


def _picked(reg, on):
    """設定 AGENT_DOMAINS_ON 的字 → 打開的名稱（set）；全部打開是 None。空的照〈預設啟用〉（沒有那一節＝全部）、DOMAINS_ALL 是全部、其他是逗號隔開的名稱。"""
    on = (on or "").strip()
    if on == DOMAINS_ALL or not on and reg["default_on"] is None:
        return None
    return set(reg["default_on"]) if not on else {x.strip() for x in on.split(",")}


def on_names(reg, on):
    """啟用的領域的名稱（DOMAIN.md 的順序；不在清單上的不算）。"""
    picked = _picked(reg, on)
    return [n for n in reg["domains"] if picked is None or n in picked]


def own_on(reg, on):
    """第一關的「主 session 自己做」與它用的工具（〈主 session 自己的工具〉）有沒有打開：設定的字有 DOMAINS_OWN，或全部打開。"""
    picked = _picked(reg, on)
    return picked is None or DOMAINS_OWN in picked


def on_text(reg, names, own):
    """存進設定的寫法：全部（領域都開、主 session 自己做也開）是 DOMAINS_ALL，其他照 DOMAIN.md 的順序用逗號接、主 session 自己做在最後（網頁的〈啟用的領域〉比對、存的都用這個）。"""
    names = [n for n in reg["domains"] if n in set(names)]
    return DOMAINS_ALL if names == list(reg["domains"]) and own else ",".join(names + ([DOMAINS_OWN] if own else []))


def with_on(reg, on):
    """load_registry 的結果照設定分開：domains 只留啟用的，off 是關掉的，all 是全部（主 session 看到的照它寫）——都照 DOMAIN.md 的順序；hidden、skills 照舊涵蓋全部
    （關掉的工具也不給主 session 直接用）；own_on：主 session 自己做有沒有打開。"""
    names = set(on_names(reg, on))
    return {**reg, "domains": {n: d for n, d in reg["domains"].items() if n in names}, "off": {n: d for n, d in reg["domains"].items() if n not in names}, "all": reg["domains"],
            "own_on": own_on(reg, on)}


def _quote(rows, ref):
    """使用者看到的出處原文：報告裡寫到這個 檔案:行號 的行，先挑以它開頭的那一行（報告附的原文），沒有就用第一行。"""
    label = answers.ref_label(ref)
    rows = [r.lstrip("> ").strip() for r in rows]
    return next((r for r in rows if r.startswith(label)), rows[0] if rows else None)


class DomainMixin:

    # ---------------------------------------------------------------- 領域的清單
    def domain_registry(self):
        """load_registry 的結果照啟用的領域分開（with_on；self.domains_on 是設定的字，網頁改了馬上換）；DOMAIN.md 與領域的檔案改了才重讀（system prompt 每一輪都會組）。"""
        sig = (self._domain_signature(), self.domains_on)
        cache = getattr(self, "_domain_cache", None)
        if cache is None or cache[0] != sig:
            reg = with_on(load_registry(self.base_path, self.tools_dir), self.domains_on)
            self._domain_cache = (sig, reg)
            if reg["problems"]:
                with self._compress_state_lock:
                    self._notices.append("⚠️ 領域的規格有問題，這些領域先不交辦（主對話照舊用它們的工具）：" + "；".join(reg["problems"][:5]))
            if reg["ask_problems"]:
                with self._compress_state_lock:
                    self._notices.append("⚠️ 手冊「人問的事」有寫錯的地方，先照沒有手冊的方式做：" + "；".join(reg["ask_problems"][:5]))
            if reg["on_problems"]:                  # 打錯字不是那個領域的規格壞了：另外一句（待辦 #153）
                with self._compress_state_lock:
                    self._notices.append(f"⚠️ DOMAIN.md 的〈{ON_SECTION}〉寫了〈領域〉裡沒有的名字，那幾行不算：" + "、".join(reg["on_problems"][:5]))
        return self._domain_cache[1]

    def _domain_signature(self):
        out = []
        for path in [os.path.join(self.base_path, DOMAIN_INDEX_NAME)] + [
                os.path.join(self.base_path, d) for d in sorted(os.listdir(self.base_path))
                if os.path.isfile(os.path.join(self.base_path, d, "SKILLS.md"))]:
            try:
                files = [path] if os.path.isfile(path) else [os.path.join(path, f) for f in sorted(os.listdir(path))]
                out += [(f, os.path.getmtime(f)) for f in files]
            except OSError:
                out.append((path, None))
        return tuple(out)

    def domain_titles(self, things=False):
        """這裡有哪些領域：每個領域的標題（DOMAIN.md 的順序），用「；」接（標題裡有頓號）；沒有領域是空的。主 session 自己的檔案不寫領域，
        程式照領域清單填進角色那一句與交辦一節開頭（〈role〉第二十三次），加一個領域就多一個。things：標題後面接那個領域 SKILLS.md 的
        「管的東西」（角色那一句用；沒寫那一行的領域只有標題；〈role〉寫法二）。關掉的領域照寫（all）：跟全部打開時一字不差，有沒有啟用由程式擋（gate.py）。"""
        return "；".join(prompt_files.load("harness/system_prompt.md", "domain_things", title=composite.domain_label(d), things=d["things"])
                        if things and d["things"] else composite.domain_label(d)
                        for d in self.domain_registry()["all"].values())

    def domain_block(self):
        """system prompt 的「交辦」一節；沒有領域時是空的。關掉的領域照列（all，跟角色那一句一樣）。"""
        reg = self.domain_registry()
        if not reg["all"]:
            return ""
        rows = [prompt_files.load("harness/system_prompt.md", "task_domain", title=composite.domain_label(d), intro=(d["intro"].split("\n") or [""])[0])
                for d in reg["all"].values()]
        return prompt_files.load("harness/system_prompt.md", "tasks", titles=self.domain_titles(), domains="\n".join(rows),
                                 max=DOMAIN_ITEMS_MAX, tries=DOMAIN_ITEM_TRIES)

    def _index_blocks(self):
        """技能索引（SKILLS.md）→ [[一節的每一行]]：第一塊是第一個 ## 之前的開頭，之後每一塊從 ## 標題開始（標題、> 開頭的說明、工具）。"""
        with open(self.index_file, "r", encoding="utf-8") as f:
            lines = f.read().strip().split("\n")
        blocks = [[]]
        for ln in lines:
            if ln.startswith("## "):
                blocks.append([])
            blocks[-1].append(ln)
        return blocks

    def skills_index_text(self):
        """主 session 的技能索引（SKILLS.md）拿掉領域的工具（共用的以外）：那些交辦給領域 session。一節的工具全部拿掉時，整節
        （標題與說明，例如目標容器、ROS 2 Workspace）都不列。"""
        hidden = self.domain_registry()["hidden"]
        out = []
        for k, block in enumerate(self._index_blocks()):
            tools = [m.group(1) for ln in block if (m := _INDEX_LINE.match(ln))]
            if k and tools and all(t in hidden for t in tools):
                continue
            out += [ln for ln in block if not ((m := _INDEX_LINE.match(ln)) and m.group(1) in hidden)]
        return "\n".join(out)

    def _index_lines(self, tools):
        """技能索引裡這幾個工具的那一行（領域 session 的技能清單，照 tools 的順序）。工具所在的那一節有說明（> 開頭的，例如目標容器、
        ROS 2 Workspace）時，放在那一節第一個工具的前面：說明跟著工具走。"""
        rows, where, notes = {}, {}, {}
        for k, block in enumerate(self._index_blocks()):
            notes[k] = [ln for ln in block if ln.startswith(">")] if k else []
            for ln in block:
                if (m := _INDEX_LINE.match(ln)):
                    rows[m.group(1)], where[m.group(1)] = ln, k
        out, shown = [], set()
        for t in tools:
            k = where.get(t)
            if k is not None and k not in shown:
                shown.add(k)
                out += notes[k]
            out.append(rows.get(t, f"- [{t}](tools/{t}.md)"))
        return "\n".join(out)

    # ---------------------------------------------------------------- 一回合的狀態
    def _reset_domain_turn(self):
        """使用者送出新的問題：這一回合交辦過的、報告歸零（回答確認關卡不算新的問題）。"""
        self._domain_turn = {"tasks": [], "reports": [], "reply_nudged": False, "direct_nudged": False, "cover_asked": False,
                             "since": len(getattr(self, "trajectory", None) or [])}     # 這一回合的工具結果從軌跡的第幾筆開始

    def _tool_of(self, token):
        """技能名稱、規格（.md）或腳本 → 技能名稱；不是任何技能回 None。"""
        name = os.path.basename(token)
        name = name[:-3] if name.endswith(".md") else name
        if skill_spec.spec_path(self.tools_dir, name):
            return name
        return self._script_skill_map().get(self._normalize_script_name(name))

    def domain_gate(self, token):
        """主模型直接叫領域的工具（技能名稱或腳本）回 [ERROR]（附下一步）；叫有骨架的技能的名稱（或寫成腳本的 <名稱>_cmd.py）也一樣；
        寫的是領域的名稱，說明要交辦（domain_named）。說明裡的領域寫它做什麼、不寫識別名稱（composite.domain_label）。
        領域 session 裡（agent._sub_allowed）只能用它選的領域的工具與共用的工具。可以用回 None（不是任何技能的照舊交給後面的檢查）。"""
        skill = self._tool_of(token)
        reg = self.domain_registry()
        name = os.path.basename(token)
        name = name[:-3] if name.endswith(".md") else name[:-len("_cmd.py")] if name.endswith("_cmd.py") else name
        composite_of = reg["skills"].get(name) if skill is None else None
        off = next((d for d in (name if skill is None else None, composite_of, reg["hidden"].get(skill)) if d in reg["off"]), None)
        allowed = getattr(self, "_sub_allowed", None)
        if allowed is not None:
            if (skill is None and composite_of is None) or skill in allowed["tools"]:
                return None
            return "[ERROR] " + prompt_files.load("domain/session.md", "not_my_tool", tool=skill or name, tools="、".join(sorted(allowed["tools"])))
        if off:                                           # 關掉的領域的名稱、技能、工具：照實說沒有啟用，不交辦
            return "[ERROR] " + _d("tool_off", tool=skill or name, domain=composite.domain_label(reg["off"][off]))
        if skill in reg["own"] and not reg["own_on"]:     # 主 session 自己做關著：它用的工具也不用（第八十一次）
            return "[ERROR] " + _d("own_off", tool=skill, name=self.own_label())
        if skill is None and name in reg["domains"]:      # 主 session 把領域的名稱當技能叫（e4b；設計筆記 2.64）：寫明要交辦
            return "[ERROR] " + _d("domain_named", name=name)
        if composite_of:
            return "[ERROR] " + _d("skill_blocked", skill=name, domain=composite.domain_label(reg["domains"][composite_of]))
        if skill not in reg["hidden"]:
            return None
        return "[ERROR] " + _d("tool_blocked", tool=skill, domain=composite.domain_label(reg["domains"][reg["hidden"][skill]]))

    def switched_off(self, name):
        """這個技能（腳本、背景或有骨架的；人在網頁打「/」直接叫的、「/」的清單）現在關著嗎 → 關掉的那幾個的說法（領域、主 session 自己做；用「、」接）；
        開著、共用的、不歸誰的回 None。歸好幾個的（列目錄、找檔案：主 session 自己的，也在找檔案的領域的清單上）有一個開著就能用（第八十一次：關掉的誰都不能用）。"""
        reg = self.domain_registry()
        if name in reg["shared"]:
            return None
        owners = [n for n, d in reg["all"].items() if name in d["tools"] or name in d["skills"]]
        own = name in reg["own"]
        if not owners and not own or any(n in reg["domains"] for n in owners) or own and reg["own_on"]:
            return None
        return "、".join([composite.domain_label(reg["all"][n]) for n in owners] + ([self.own_label()] if own else []))

    # ---------------------------------------------------------------- 交辦
    def run_task(self, action):
        """交辦（F1）：核對 → 交給領域 session → 報告存成 #編號交回（後面接依報告回答的說明）；停在確認關卡時回等回答的說明。
        核對沒過回 [ERROR]（附下一步），不執行。"""
        task = action.get("task") or {}
        goal = task.get("goal") or ""
        written = [x["quote"] for x in task.get("items") or []]       # 每一項是使用者的原話（框架討論紀錄第 27 輪）
        # 三欄都只留使用者說過的原話：不是原話的（「無」、改寫、自己整理的經過）由程式拿掉、不交回、記在 job（第 33 輪的 V1、第 34 輪的 W1b）；
        # 背景與限制只用來理解（第 32 輪的 U1），原始問題整則本來就附著
        said = self._user_words()
        kept = {"items": [], "background": [], "constraints": []}
        dropped = []
        for field, out in kept.items():
            for x in task.get(field) or []:
                found = _in_words(x["quote"], said)     # 只差全形與半形、空白的換成使用者原本的寫法（第 46 輪）
                if found:
                    out.append(found)
                else:
                    dropped.append(x["quote"])
        items, background, constraints, added = kept["items"], kept["background"], kept["constraints"], []
        if not self._domain_turn["tasks"]:      # 一輪還沒有收下的交辦：問句由程式整句放進 items（第 34 輪的 W1b）；只寫了要做什麼的（第一次交辦本來就只寫這個），項目照原話分
            items, added = self._ask_items(items) if written else [said_items(composite._norm(self.current_task or "")) for _ in range(2)]
        lost = [(k, q) for k, q in enumerate(written, 1) if not _in_words(q, said)]
        why = self._check_task(goal, items, background, constraints, lost)
        if why:
            return "[ERROR] " + why
        turn = self._domain_turn
        if turn.get("limit_stop") == "too_big":     # 這一回合的交辦用完技能的上限（這個模型一次做不完）：不再交辦（硬限制第二輪）
            return "[ERROR] " + _d("limit_too_big_again")
        entry = {"key": [goal, items], "written": written, "goal": goal, "items": items, "background": background, "constraints": constraints,
                 "n": len(turn["tasks"]) + 1, "job": None, "status": None, "steps": "", "note": "", "report": "", "result_id": None,
                 "answered": [], "cannot": [], "previous": (self._task_tried or []) + self._previous()}
        self._task_tried = None
        turn["tasks"].append(entry)
        before = (self.current_cwd, self.container_cwd, self.target_container)
        job = domain_session.DomainSession(self, self.domain_registry()).start(self.current_task or goal, goal, items,
                                                                               previous=entry["previous"], attempt=entry["n"],
                                                                               earlier=self._earlier_turns(),
                                                                               background=background, constraints=constraints,
                                                                               dropped=dropped, added=added, denied=self._turn_denied(),
                                                                               looked=self._task_looked, sides=self._task_sides, own={"files": self.unwritten(), "both": self._own_both},
                                                                               home=self._task_home)
        self._task_home = None                  # 只有第一關程式寫的那一次先照手冊做；主 session 再交辦的照原來的
        self.case_book(job.get("book"))
        return self._task_finish(entry, job, before)

    def limit_check(self, parsed, approved=False):
        """主 session 這一回合要動手（主 session 的工具或交辦）之前：做事的模型做不穩的問題先問使用者（硬限制第二輪，agent_core/verification/limits.py；
        框架討論紀錄第 2 節〈硬限制第二輪（續，定案）〉）。第一次動手時問、每一回合最多一次，跟確認關卡同一套（CLI、Web、評測照它回答，answer_domain）；
        使用者這一回合說不照樣查之後，工具與交辦都不執行。要停下來時回交給呼叫端的文字，不用停回 None。"""
        turn = self._domain_turn
        if turn.get("limit_stop") == "declined":
            return "[ERROR] " + _d("limit_declined_again")
        if turn.get("limit_ok") or not limits.multi_file_count(self.current_task):
            return None
        model = (DOMAIN_MODEL or self.model) if parsed["action"].get("task") else self.model     # 做事的模型：交辦是領域 session 的
        if not limits.applies(model, "multi_file_count"):
            return None
        question = _d("limit_count_question", model=model)
        self.domain_pending = {"job": None, "kind": "limit", "question": question, "parsed": parsed, "approved": approved}
        return _d("limit_waiting", question=question)

    def _ask_items(self, items):
        """一輪還沒有收下的交辦時（框架討論紀錄第 34 輪的 W1b）：最新這一則的每一個問句（ask_sentences）只要有一段（ask_parts）不在 items，
        把整句照原話放進 items——items 裡是這一句一部分的那幾項換成整句（放在第一項的位置，其他拿掉），沒有就加在最後，加到 DOMAIN_ITEMS_MAX 項為止。
        問句一定要回答：程式判斷得了，不用模型分。→ (items, 放進去的問句)"""
        text = composite._norm(self.current_task or "")
        parts = ask_parts(text)
        items, added = list(items), []
        for s, e, sentence, asked in ask_sentences(text):
            spans = _spans(text, items)
            if not asked or all(any(a < pe and b > ps for a, b in spans) for ps, pe, _ in parts if s <= ps and pe <= e):
                continue
            inside = [k for k, it in enumerate(items) if composite._unquote(it) in sentence]
            if inside:
                items = [sentence if k == inside[0] else it for k, it in enumerate(items) if k == inside[0] or k not in inside]
            elif len(items) < DOMAIN_ITEMS_MAX:
                items.append(sentence)
            else:
                continue
            added.append(sentence)
        return items, added

    def _check_task(self, goal, items, background=(), constraints=(), lost=()):
        """交辦的核對（items、背景、限制是 run_task 留下的原話：不是原話的已經拿掉，第 33、34 輪；問句已經由程式放進 items）：有領域、子目標不是空的、
        items 拿掉之後還有（一項都沒有、又有被拿掉的：交回第一項被拿掉的原話，lost＝[(第幾項, 原話)]）、項目 1～DOMAIN_ITEMS_MAX 項、
        一輪的第一次交辦要把最新這一則的每一句、一句裡用「、」接的每一段放進項目、背景或限制（_uncovered；交回一次，交回過照收——框架討論紀錄
        第 28、31、32 輪）、跟這一回合交辦過的不一樣（一樣的再交一次結果也一樣）、同一個項目最多 DOMAIN_ITEM_TRIES 次。過了回 None，沒過回說明（不含 [ERROR]）。"""
        turn = self._domain_turn
        if not self.domain_registry()["domains"]:
            return _d("err_no_domain")
        if not goal:
            return _d("err_goal")
        if not items and lost:
            return _d("err_quote", k=lost[0][0], quote=lost[0][1] or "（空的）")
        if not 1 <= len(items) <= DOMAIN_ITEMS_MAX:
            return _d("err_items", count=len(items), max=DOMAIN_ITEMS_MAX)
        if not turn["tasks"] and not turn["cover_asked"]:
            missing = self._uncovered(list(items) + list(background) + list(constraints))
            if missing:
                turn["cover_asked"] = True
                return _d("err_cover", questions="、".join(f"「{q}」" for q in missing))
        same = next((x for x in turn["tasks"] if x["key"] == [goal, items]), None)
        if same:
            return _d("err_same", n=same["n"], status=domain_session.STATUS_TEXT.get(same["status"], same["status"] or "—"))
        for it in items:
            tries = [x for x in turn["tasks"] if answers.norm(it) in {answers.norm(y) for y in x["items"]}]
            if len(tries) >= DOMAIN_ITEM_TRIES:
                return _d("err_item_tries", item=it, n=len(tries), max=DOMAIN_ITEM_TRIES, history=self._task_history(tries))
        return None

    def _uncovered(self, quotes):
        """最新這一則裡，沒有跟這幾則原話任何一則重疊的那幾段（ask_parts：每一句、一句裡用「、」接的每一段；照 _user_words 的方式正規化空白）。"""
        text = composite._norm(self.current_task or "")
        spans = _spans(text, quotes)
        return [shown for s, e, shown in ask_parts(text) if not any(a < e and b > s for a, b in spans)]

    def _earlier_turns(self):
        """【前文】的來源（框架討論紀錄第 28 輪）：任務線上這一則之前的使用者的話（最多 TASK_HISTORY_KEEP − 1 則），各附那一回合最後的回覆
        （reply 與 answers；不含 thought、工具結果）→ [{"user", "reply"}]。程式從 messages 取：使用者的訊息以那一句開頭（後面可能接了技能規格
        或影像分析）；那一回合被壓縮掉了的只有使用者的話。/clear 之後沒有。"""
        now = self.current_task or ""
        earlier = [t for t in (self.task_history or [])[:-1] if t and t != now]
        if not earlier:
            return []
        msgs = list(self.messages)

        def said(i, t):
            m = msgs[i]
            return m.get("role") == "user" and str(m.get("content") or "").strip().startswith(t.strip())

        end = max((i for i in range(len(msgs)) if said(i, now)), default=len(msgs))
        out = []
        for t in earlier:
            start = max((i for i in range(end) if said(i, t)), default=None)
            reply = ""
            if start is not None:
                stop = next((i for i in range(start + 1, end) if any(said(i, u) for u in earlier)), end)
                last = next((msgs[i] for i in range(stop - 1, start, -1) if msgs[i].get("role") == "assistant"), None)
                parsed = parse_agent_reply(last["content"]) if last else {"valid": False}
                if parsed["valid"]:
                    reply = "\n".join(x for x in (parsed["reply"], answers_text(parsed["answers"])) if x)
            out.append({"user": t, "reply": reply})
        return out

    def _user_words(self):
        """交辦的原話要在這裡：這段對話裡使用者說過的每一則（set_current_task 記的 _user_said，加上這一則），空白正規化之後接在一起。"""
        said = [x["text"] for x in getattr(self, "_user_said", None) or []] + [self.current_task or ""]
        return "\n".join(composite._norm(x) for x in said)

    def _turn_denied(self):
        """這一回合（使用者這一句話）之前的交辦裡使用者拒絕過的技能（框架討論紀錄第 54 輪的（a））：新的交辦再選同一個、又是要問的寫法時
        直接記成拒絕，不再問。回答確認關卡不算新的一句話（_reset_domain_turn）。"""
        out = []
        for x in self._domain_turn["tasks"]:
            out += [s for s in x.get("denied") or [] if s not in out]
        return out

    def _previous(self):
        """這一回合之前的交辦 → 領域 session 的「上一次的經過」（每一次的步驟、結果、原因；程式從紀錄取）。"""
        return [{"n": x["n"], "job": x["job"], "status_text": domain_session.STATUS_TEXT.get(x["status"], x["status"] or "—"),
                 "note": x["note"], "steps": x["steps"]} for x in self._domain_turn["tasks"] if x["job"]]

    def _task_history(self, entries):
        return "\n".join(_d("history_line", n=x["n"], goal=x["goal"], status=domain_session.STATUS_TEXT.get(x["status"], x["status"] or "—"))
                         for x in entries)

    def _task_finish(self, entry, job, before, prefix=""):
        """領域 session 的 job → 交回主模型的文字（存成 #編號）；停在確認關卡時設 domain_pending、回等回答的說明。"""
        entry.update(job=job["id"], status=job["status"], steps=domain_session.steps_text(job), note=(job.get("result") or {}).get("note") or "",
                     answered=domain_session.answered_items(job), cannot=domain_session.cannot_items(job), denied=domain_session.denied_skills(job))
        if job["status"] == "need_user":
            need = job["need_user"]
            self.domain_pending = {"job": job["id"], "kind": need["kind"], "question": need.get("question") or "", "entry": entry, "before": before}
            return _d("ask_waiting", question=self.domain_pending["question"])
        self.domain_pending = None
        too_big = job.get("limit") == "cap_ask"       # 這個模型用完技能的上限還沒做完（硬限制第二輪）：請使用者縮小或拆開，這一回合不再交辦
        if too_big:
            self._domain_turn["limit_stop"] = "too_big"
        report = (job.get("result") or {}).get("report") or ""
        self._domain_turn["reports"].append(report)
        entry["report"] = report
        text = prefix + _d("report", status=domain_session.STATUS_TEXT.get(job["status"], job["status"]), report=report)
        self.last_receipt = None
        self._record_trajectory("domain_task", [entry["goal"]] + entry["items"], DOMAIN_RESULT_HEAD + text, *before)
        entry["result_id"] = self.last_result_id
        items = self.domain_items()
        hint = _d("answer_hint", items="\n".join(f"{k}. {x}" for k, x in enumerate(items, 1))) if items else ""
        gone = self.unwritten()                       # 主 session 自己的那一半（〈先查再問〉）：要寫的檔案還沒有，或領域的事與自己做都挑了
        book = job.get("book") or {}
        if book.get("reply") and not gone and not self._own_both:       # 照手冊做好、核對過了：程式直接回給人（下一次 ask_ai），主 session 不再重講一次
            if self.unpressed:                        # 還要按什麼，技能說的那一行寫了：回覆下面不用再補一句
                self.unpressed()
            asks = "〉〈".join(domain_session.book_asks(job))
            self._book_done = {"domain": book["home"]["domain"], "goal": entry["goal"], "asks": asks,
                               "tried": [{"n": 1, "job": job["id"], "steps": entry["steps"], "status_text": f"照手冊〈{asks}〉做了，使用者說不是問這個", "note": f"查到的是：{' '.join(book['reply'].split())}"}]}
            self._program_reply = json.dumps({"thought": prompt_files.load("domain/handbook.md", "thought", names=asks), "reply": book["reply"], "action": None}, ensure_ascii=False)
            return DOMAIN_RESULT_HEAD + text
        if gone or self._own_both:
            hint += "\n\n" + (_d("own_files", files="、".join(gone)) if gone else _d("own_other"))
        if too_big:
            hint = _d("limit_too_big") + ("\n\n" + hint if hint else "")
        return DOMAIN_RESULT_HEAD + text + ("\n\n" + hint if hint else "")

    def reply_ready(self):
        """照手冊做好、要回給人的那一則程式已經寫好了（_task_finish）：網頁與 CLI 的手動模式也直接接著回，不用人先決定這次的結果要不要加入。"""
        return bool(self._program_reply)

    # ---------------------------------------------------------------- 問使用者（程式轉、程式接回）
    def domain_ask_text(self):
        """給使用者看的：領域 session 停在確認關卡要問的事。"""
        p = self.domain_pending
        if not p:
            return ""
        return "\n".join([f"🗺️ 要確認：{p['question']}", "回答「是」照做，「否」不做；也可以取消。"])

    def answer_domain(self, text):
        """使用者回答確認關卡：交給領域 session 接回同一步。還要再問（下一個確認關卡）回 None（domain_pending 已更新）；做完回交給主模型的文字。"""
        p = self.domain_pending
        if not p:
            return None
        text = (text or "").strip()
        if p["kind"] == "limit":                # 這個模型做不穩的問題：回「是」才執行停下來的那個動作，回別的就照實說（這一回合不再動手）
            self.domain_pending = None
            if text.lower() not in _YES:
                return self._limit_declined(p)
            self._domain_turn["limit_ok"] = True
            out = self.run_tool(p["parsed"], approved=p["approved"])
            return None if self.domain_pending else out         # 交辦之後領域 session 停在確認關卡：接著問
        job = domain_session.DomainSession(self, self.domain_registry()).resume(p["job"], approve=text.lower() in _YES)
        if not job:
            self.domain_pending = None
            return "[ERROR] " + _d("err_lost")
        out = self._task_finish(p["entry"], job, p["before"], prefix=_d("answered", answer=text))
        return None if job["status"] == "need_user" else out

    def cancel_domain(self, follow=True):
        """使用者取消確認關卡：領域 session 照做到的收尾，交回主模型的文字（follow＝False 是 /clear：只照實記下）。"""
        p = self.domain_pending
        if not p:
            return None
        if p["kind"] == "limit":
            self.domain_pending = None
            return self._limit_declined(p) if follow else DOMAIN_RESULT_HEAD + _d("cancelled")
        job = domain_session.DomainSession(self, self.domain_registry()).cancel(p["job"])
        self.domain_pending = None
        if not job:
            return "[ERROR] " + _d("err_lost")
        text = self._task_finish(p["entry"], job, p["before"])
        return text if follow else DOMAIN_RESULT_HEAD + _d("cancelled")

    def _limit_declined(self, p):
        """使用者不照樣查（或取消）這個模型做不穩的問題：停下來的那個動作不執行、這一回合不再動手，交回主模型照實說的說明。"""
        self._domain_turn["limit_stop"] = "declined"
        return DOMAIN_RESULT_HEAD + _d("limit_declined", question=p["question"])

    # ---------------------------------------------------------------- 依報告回答（每一項的回答由程式核對、照項目排）
    def domain_items(self):
        """這一回合交辦、有報告的項目（依報告回答時 answers 照這個編號；同樣的項目只列一次，照第一次出現的順序）。"""
        out, seen = [], set()
        for x in (getattr(self, "_domain_turn", None) or {}).get("tasks") or []:
            if x.get("report"):
                for it in x["items"]:
                    if answers.norm(it) not in seen:
                        seen.add(answers.norm(it))
                        out.append(it)
        return out

    def _turn_results(self):
        """這一回合執行過、有存檔的工具結果（交辦的結果本身不算；領域 session 的工具結果也在軌跡裡）：[(軌跡的紀錄, 存檔的路徑)]。"""
        recs = (getattr(self, "trajectory", None) or [])[self._domain_turn.get("since", 0):]
        return [(r, os.path.join(self.results_dir(), r["result_file"])) for r in recs
                if r.get("result_file") and not str(r.get("script") or "").startswith("domain_")]

    def _known_ids(self):
        """依報告回答時能當出處的 #編號：交辦的結果本身、這一回合執行過的工具結果。報告文字裡出現、但不是這些的不算。"""
        turn = self._domain_turn
        return {str(x["result_id"]) for x in turn["tasks"] if x.get("result_id")} | {str(r["id"]) for r, _ in self._turn_results()}

    def _cited(self, ref, text="", refs=()):
        """一個出處 → (種類, 對到的行, 那幾段的文字, 行號)；text、refs 是這一項的回答與全部的出處（#編號加行號的讀法照它們選，answers.archive_lines；
        沒有檔案的結果裡的行換成 #N 原文第 k 行，answers.result_row）。種類：line（檔案:行號）、id（#編號）、unknown（報告與這一回合的工具結果都沒有）、
        form（寫法看不懂）。報告裡沒有的，再看這一回合執行過的工具（收據裡有的 檔案:行號、存檔的 #編號）。行號的出處要在報告的某一行
        （後面不能再接數字：a.py:4 不算 a.py:48），那幾段是那幾行所在的整節；#編號 是報告裡出現的編號或交辦的結果本身，那幾段是提到它的節，
        加上那份存檔的原文。"""
        reports = self._domain_turn["reports"]
        got = answers.result_row(ref, self._ref_archives())
        if got:
            return got
        m = answers.CITE.search(ref)
        if m:
            path, first, last = answers.span(m)
            rows, texts = self._rows_for(path, first, last, reports)       # 路徑的結尾一樣就算（報告寫完整路徑、回答只寫後面幾段）
            if not rows and "/" in path:                    # 目錄寫錯或省略了一段：檔名與行號在報告裡只對到一個檔案就算
                rows, texts = self._rows_for(os.path.basename(path), first, last, reports)
                if len({answers.REF.search(r).group().rsplit(":", 1)[0] for r in rows if answers.REF.search(r)}) != 1:
                    rows, texts = [], []
            if not rows:                                    # 報告裡沒有：這一回合執行過的工具（收據裡有這一行）
                rows, texts = answers.rows_from_archives([a for _, a in self._turn_results()], path, first, last, self.current_cwd)
            return ("line" if rows else "unknown"), rows, texts, list(range(first, last + 1))
        lines = answers.archive_lines(ref, self._ref_archives(), self.current_cwd, text, refs)     # #2: 595、只寫行號（框架討論紀錄第 60 輪、（續））
        if lines:
            return answers.merged([self._cited(c) for c in lines])
        m = answers.ID.search(ref)
        if m:
            rid = m.group(1)
            if rid not in self._known_ids():
                return "unknown", [], [], []
            texts = [sec for rep in reports for sec in answers.sections(rep) if re.search(rf"#{rid}(?!\d)", sec)]
            if rid in {str(x["result_id"]) for x in self._domain_turn["tasks"] if x.get("result_id")}:
                texts += reports
            path = self.result_file_path(rid)
            if path:
                texts.append(answers.read(path))
            return "id", [], texts, []
        return "form", [], [], []

    def _ref_archives(self):
        """#編號加行號的出處對照的存檔：這一回合執行過的工具結果（領域 session 的也在）[(#編號, 存檔的路徑)]。"""
        return [(str(r["id"]), p) for r, p in self._turn_results()]

    @staticmethod
    def _rows_for(path, first, last, reports):
        """報告裡寫到 path:行號（first～last）的行與它們所在的節。path 前面要是路徑的分隔或行首（a.py 不算 xa.py），行號後面不能再接數字。"""
        wants = [re.compile(r"(?<![\w.-])" + re.escape(f"{path}:{n}") + r"(?!\d)") for n in range(first, last + 1)]
        rows, texts = [], []
        for rep in reports:
            for sec in answers.sections(rep):
                hit = [ln.strip().lstrip("-").strip() for ln in sec.split("\n") if any(w.search(ln) for w in wants)]
                if hit:
                    rows += hit
                    texts.append(sec)
        return rows, texts

    def _cannot(self):
        """領域回報「現在做不到」的項目 → {正規化的項目: 那一句}（同一個項目交辦好幾次的看最後一次）：沒有查任何東西，不用出處。"""
        out = {}
        for x in self._domain_turn["tasks"]:
            for it in x["items"]:
                out.pop(answers.norm(it), None)
            out.update({answers.norm(it): text for it, text in x.get("cannot") or []})
        return out

    def _answer_problems(self, parsed):
        """answers 的核對 → {項目編號: [沒過的原因]}（0＝回覆的開頭）；全部過了是空的。答到的照 answers.answer_problems；另外報告裡這一項的
        回答（領域 session 寫的、過了它的核對）寫的編號與數字，回答裡要有（answers.dropped；同一個項目交辦好幾次的看最後一次）。領域回報
        「現在做不到」的那幾項不核對（_cannot）：給人看的照領域寫的那一句。"""
        items, turn = self.domain_items(), self._domain_turn
        allowed = "\n".join([self.current_task or ""] + items + [x["goal"] for x in turn["tasks"]])
        out = answers.answer_problems(items, parsed.get("answers"), self._cited, allowed, "\n".join(turn["reports"]))
        reported = {answers.norm(it): text for x in turn["tasks"] for it, text in x.get("answered") or []}
        given = {a["item"]: a for a in parsed.get("answers") or [] if 1 <= a["item"] <= len(items)}
        for k, it in enumerate(items, 1):
            a, text = given.get(k), reported.get(answers.norm(it))
            lost = answers.dropped(text, " ".join([a["text"]] + list(a["refs"])), allowed) if a and text else []
            if lost:
                out.setdefault(k, []).append(_d("why_dropped", tokens="、".join(lost)))
        cannot = self._cannot()
        out = {k: why for k, why in out.items() if answers.norm(items[k - 1]) not in cannot}
        lead = [r for r in dict.fromkeys(answers.REF.findall(parsed.get("reply") or "")) if self._cited(r)[0] != "line"]
        if lead:
            out[0] = [_d("why_lead_refs", refs="、".join(lead))]
        return out

    def domain_reply_check(self, parsed):
        """這一回合有交辦的報告、主模型回答了（沒有動作）：核對 answers（_answer_problems），沒過的只把那幾項交回修一次（回傳交回的文字）；
        修過一次還是沒過的不再交回，使用者看到的回答會標「沒有通過核對」（domain_render）。"""
        turn = self._domain_turn
        items = self.domain_items()
        if not items or turn["reply_nudged"] or not parsed or parsed.get("action") or not parsed.get("valid", True):
            return None
        problems = self._answer_problems(parsed)
        if not problems:
            return None
        turn["reply_nudged"] = True
        rows = [_d("answers_lead", why="；".join(w)) if k == 0 else _d("answers_problem", k=k, item=items[k - 1], why="；".join(w))
                for k, w in sorted(problems.items())]
        return _d("answers_fix", problems="\n".join(rows))

    def direct_reply_check(self, parsed):
        """這一回合沒有交辦的報告、主模型直接回答（沒有動作）：使用者這一則列了編號的項目（answers.numbered_items）時，核對每一項都答了
        （answers.unanswered），漏了的交回一次（框架討論紀錄第 2 節〈第 28 步：第四次量之後…（定案）〉：照推來的內容直接回答時只寫了原因、
        漏了建議）。有報告的回合由 domain_reply_check 核對 answers。"""
        turn = self._domain_turn
        if self.domain_items() or turn["direct_nudged"] or not parsed or parsed.get("action") or not parsed.get("valid", True):
            return None
        lost = answers.unanswered(answers.numbered_items(self.current_task or ""), parsed.get("reply") or "")
        if not lost:
            return None
        turn["direct_nudged"] = True
        return _d("items_missing", items="、".join(f"第 {k} 項（{it}）" for k, it in lost))

    def domain_render(self, parsed):
        """照手冊做好、程式直接回的那一則（last_reply_program）照原樣（None）。使用者看到的回答：回覆的開頭，接著照項目排——每一項的回答與出處，答到的附出處那一行的原文（從報告取，最多 DOMAIN_QUOTE_LINES 行），
        查不到的寫原因，沒有通過核對的標出來附報告的 #編號；領域回報「現在做不到」的照領域寫的那一句（_cannot）。這一回合沒有交辦的報告、或還有動作時
        回 None（照模型的回覆）。"""
        items = self.domain_items()
        if self.last_reply_program or not items or not parsed or parsed.get("action") or not parsed.get("valid", True):
            return None
        turn = self._domain_turn
        problems = self._answer_problems(parsed)
        given = {a["item"]: a for a in parsed.get("answers") or [] if 1 <= a["item"] <= len(items)}
        ids = "、".join(f"#{x['result_id']}" for x in turn["tasks"] if x.get("report") and x.get("result_id")) or "—"
        out = [parsed["reply"]] if parsed.get("reply") else []
        if 0 in problems:
            out.append(f"⚠️ 回覆的開頭沒有通過核對：{'；'.join(problems[0])}")
        cannot = self._cannot()
        for k, item in enumerate(items, 1):
            a = given.get(k)
            if answers.norm(item) in cannot:
                out.append(f"{k}. {item}：{cannot[answers.norm(item)]}")
                continue
            if a is None:
                out.append(f"{k}. {item}：（沒有回答）⚠️ 沒有通過核對，見報告 {ids}")
                continue
            if a["status"] == "not_found":
                out.append(f"{k}. {item}：{no_answer(a['text'])}")
            else:
                cites = answers.expand_refs(a["refs"], self._ref_archives(), self.current_cwd, a["text"])     # #2: 595 列成 檔案:行號、附原文
                refs = list(dict.fromkeys(answers.ref_label(r) for r in cites))
                out.append(f"{k}. {item}：{a['text']}" + (f"（出處：{'、'.join(refs)}）" if refs else ""))
                quotes = []
                for ref in cites:
                    kind, rows, _, _ = self._cited(ref)
                    q = _quote(rows, ref) if kind == "line" else None
                    if q and q not in quotes:
                        quotes.append(q)
                out += [f"   > {q}" for q in quotes[:DOMAIN_QUOTE_LINES]]
            if k in problems:
                out.append(f"   ⚠️ 沒有通過核對：{'；'.join(problems[k])}（報告：{ids}）")
        return "\n".join(out)
