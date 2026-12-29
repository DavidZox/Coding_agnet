"""記住（按鈕；框架討論紀錄第一百一十三、一百一十四次）：人在網頁輸入框旁按「記住」（命令列打「/記住 <一段話>」），另外叫一次 AI 看這段對話從頭到尾
（原始紀錄：agent_core/records/transcript.py）整理人寫的那一段，程式補齊、核對，做成一張卡，人按「存」才存（存在哪、之後怎麼用在 agent_core/records/memory.py）。
對話裡說「記住…」不會記（第一關不認、程式不看字）。
- 另外叫的那一次（使用者 2026-12-29：「他應該是一個獨立session在做的事情，不要把現有功能跟他結合，這樣會很混亂」「需要整段對話，才能讓他理解，他也要看到主session
  AI的回答才行」）：不帶主 session 的對話與 system prompt（_timed_chat：跟其他獨立 session 同一條），只送 system 與 user 兩則——user 是原始紀錄從頭到尾（一句一個編號，
  照原始紀錄的編號；太長的一句截掉後面：MEMORY_LINE_CHARS）＋人寫的那一段。壓縮掉的那一段也在（原始紀錄壓縮不動它）；整段放不下（超過 NUM_CTX 的
  MEMORY_LINES_RATIO）取最近放得下的，卡片寫「只看了最近 N 句（整段 M 句）」。主 session 的對話一則都不多（整理的、存了的都不寫進去；網頁把結果寫在卡片上）。
- AI 只寫兩樣（schemas.memory_schema）：要記的事（what：一句，照人的意思、不加人沒說的）、指的是哪幾句（lines：只收列出來的編號）。第幾句是空的（AI 說這件事
  沒有指著對話）就存人寫的原話，不用它寫的那一句（第一百一十四次最後，使用者定 A：114b 的 e4b 把自己就看得懂的「早上八點以前充電站1 不能用」寫成「充電站1 不能用」；
  只標指著對話的字、由程式換字的那一版——第二種，git d1260c6——兩個模型都比較差：常沒標、標太多）。
- 其他都是程式：照編號抄那幾句（引用的句子：AI 看到的那樣）；名單上查說到的東西（第一關先查用的同一支：_gate_roster）；什麼時候用照說到的東西定（memory.scope）；
  核對（check_draft）——要記的事裡的名字都要在原話或引用的句子裡、原話裡的名字不能掉（跟交辦的 goal 同一種核對：lookup.lost）；名單上查到的東西照是哪一個對
  （同一個東西換個叫法也算：<站名> 跟 <號碼> 號點是同一個，跟記住的事之後怎麼對同一套——memory.memory_about）。沒過的改存原話，卡片寫為什麼（設計筆記 2.270：
  以前讓 26b 改寫，把「急件」弄丟、加了人沒說的）。可能要取代的舊的也由程式列（memory.replaceable），不先勾，人勾了才取代。
- 叫不到模型（網頁的 model_check、叫的時候才知道的 ModelDown）或 AI 回的兩次都不能用：原話直接當成要記的事（手冊、技能沒有 AI 也要能用：使用者 12-25）。
- 每按一次存一筆（logs/<MEMORY_JOBS_DIRNAME>/<編號>/job.json：原話、那時候原始紀錄是哪一份與寫到第幾句、列給 AI 的那幾句、AI 回的、程式核對的結果、卡片、最後存了沒、
  取代了哪幾件；calls.jsonl 是送出去的全文與原文——規劃書第 0 節第 7 條「程式記決定的理由」）。
給模型的字在 prompts/harness/memory.md。"""
import json
import time

from ..common import prompt_files
from ..common.config import MEMORY_JOBS_DIRNAME, MEMORY_JOBS_KEEP, MEMORY_LINE_CHARS, MEMORY_LINES_RATIO, NUM_CTX
from ..common.protocol import program_message
from ..common.schemas import memory_schema
from ..common.settings import logs_path
from ..common.stopping import ModelDown
from ..records import memory
from ..records.jobstore import JobStore
from ..retrieval.lookup import lost

OWN = "AI 看過：沒有指著對話，照你寫的存"      # 卡片的怎麼來的：AI 填的第幾句是空的（memory_draft）


def _m(key, /, **fields):
    return prompt_files.load("harness/memory.md", key, **fields)


def row_text(row):
    """原始紀錄的一句（transcript.py 的一行）寫成列給 AI 的樣子：「誰：原文」（空白併成一個，太長的截掉後面：MEMORY_LINE_CHARS）。引用的句子存的也是這一段（AI 看到的那樣）。"""
    text = " ".join(row["text"].split())
    if len(text) > MEMORY_LINE_CHARS:
        text = f"{text[:MEMORY_LINE_CHARS]}…（後面還有 {len(text) - MEMORY_LINE_CHARS} 字）"
    return f"{row['who']}：{text}"


def recent(rows, budget, count):
    """原始紀錄的每一句 → 列給 AI 的那幾句 [{n（原始紀錄的第幾句）, text}]，舊的在前：從最新的往回取，每一行「第幾句. 誰：原文」的份量（count：估 token）
    加起來不超過 budget（最新的那一句一定列）。"""
    out, used = [], 0
    for row in reversed(rows):
        r = {"n": row["n"], "text": row_text(row)}
        cost = count(f"{r['n']}. {r['text']}\n")
        if out and used + cost > budget:
            break
        out.append(r)
        used += cost
    return out[::-1]


def check_reply(obj, shown):
    """AI 回的 → {what, lines}；不能用丟 ValueError（再問一次）：what 是空的，或 lines 有不是列出來的編號（shown：原始紀錄的第幾句）。"""
    if not isinstance(obj, dict) or not isinstance(obj.get("lines"), list):
        raise ValueError("要回 what、lines")
    what = " ".join(str(obj.get("what") or "").split())
    if not what:
        raise ValueError("what 是空的")
    lines = list(dict.fromkeys(obj["lines"]))
    if any(not isinstance(k, int) or isinstance(k, bool) or k not in shown for k in lines):
        raise ValueError(f"lines 有不是上面列的編號（{lines}）")
    return {"what": what, "lines": sorted(lines)}


def check_draft(said, what, quoted, found):
    """程式核對 AI 整理的那一句 → 沒過的原因（過了是 ""）。quoted：引用的句子的原文；found：{said、quote、what: 那一段說到的名單上的東西 [{domain, key, name}]}。
    要記的事裡的名字（像名字的詞：lookup.names）與說到的東西都要在原話或引用的句子裡；原話裡的名字與東西不能掉。名單上的東西照是哪一個對（domain、key），不照字。"""
    keys = lambda *parts: {(h["domain"], h["key"]) for p in parts for h in found[p]}
    made = list(dict.fromkeys(lost(what, "\n".join([said, *quoted])) + [h["name"] for h in found["what"] if (h["domain"], h["key"]) not in keys("said", "quote")]))
    if made:
        return f"AI 寫的「{'、'.join(made)}」在你寫的話和引用的句子裡都找不到"
    gone = list(dict.fromkeys(lost(said, what) + [h["name"] for h in found["said"] if (h["domain"], h["key"]) not in keys("what")]))
    return f"AI 寫的少了你說的「{'、'.join(gone)}」" if gone else ""


class RememberMixin:
    _memory_cards = None        # 還沒按「存」的卡片 {編號: 卡片}

    def memory_store(self):
        return JobStore(logs_path(self.script_dir, MEMORY_JOBS_DIRNAME))

    def memory_draft(self, said):
        """人按了「記住」、寫了 said → 卡片 {job, what, said, quote: [{n, text}], about: [{domain, key, name}], scope（什麼時候用）, how（AI 整理的、OWN，或存原話：為什麼）,
        seen（整段放不下時「只看了最近 N 句（整段 M 句）」；放得下是空的）, replace（可能要取代的舊的 [{id, what, when}]，不先勾）}。還沒存（人按「存」才存：memory_save）。
        said 是空的、記住的事的檔案讀不懂（列不出可能要取代的：memory_items）丟 ValueError。不要在 AI 回答的時候叫（網頁、命令列拿著對話的 lock 才叫：那一則還沒寫進原始紀錄）。"""
        said = (said or "").strip()
        if not said:
            raise ValueError("沒有寫要記住什麼")
        items, lines = self.memory_items(), self.transcript_lines()
        rows = recent(lines, int(NUM_CTX * MEMORY_LINES_RATIO), self.count_tokens)
        job = {"said": said, "at": time.time(), "model": self.model, "transcript": self.transcript_mark(), "lines": rows, "calls": []}
        down = self.model_check(self.model) if self.model_check else ""      # 叫 AI 之前先問叫不叫得到（網頁才接）
        got, why = None, f"叫不到模型（{down}）" if down else ""
        if not down:
            try:
                got, err, calls, ms = self._memory_ask(rows, len(lines), said)
            except ModelDown as e:             # 叫的時候才知道叫不到（命令列、評測沒有先問）
                got, err, calls, ms, down = None, str(e), [], 0, str(e)
            job["calls"] = calls
            job["ai"] = {**(got or {"what": "", "lines": []}), "error": None if got else err, "ms": ms}
            why = "" if got else f"叫不到模型（{down}）" if down else f"AI 回的不能用（{err}）"
        quote = [r for r in rows if got and r["n"] in got["lines"]]
        own = bool(got) and not got["lines"]            # AI 說沒有指著對話：存人寫的原話，不用它寫的那一句
        found = self._memory_found({"said": said, "quote": "\n".join(r["text"] for r in quote), "what": got["what"] if got and not own else ""})
        why = why or ("" if own else check_draft(said, got["what"], [r["text"] for r in quote], found))
        use = bool(got) and not why and not own
        what, about = (got["what"], found["what"]) if use else (said, found["said"])
        card = {"what": what, "said": said, "quote": quote if use else [], "about": about, "how": "AI 整理的" if use else OWN if own else f"存你寫的原話：{why}",
                "seen": f"只看了最近 {len(rows)} 句（整段 {len(lines)} 句）" if len(rows) < len(lines) else ""}
        card["scope"] = memory.scope(card)
        card["replace"] = [{"id": x["id"], "what": x["what"], "when": memory.when(x["at"])} for x in memory.replaceable(items, about)]
        store = self.memory_store()
        jid = store.new_id()
        store.prune(MEMORY_JOBS_KEEP)
        for call in job.pop("calls"):
            store.append(jid, "calls.jsonl", {"model": self.model, **call})
        store.save({**job, "id": jid, "found": found, "check": why, "card": card, "saved": None})
        self._memory_cards = {**(self._memory_cards or {}), jid: card}
        return {"job": jid, **card}

    def memory_save(self, jid, keep=True, replace=()):
        """人按了卡片上的「存」（keep；replace：勾了要取代的那幾件的編號，只收這張卡列的）或「取消」→ {text: 給人看的（網頁寫在卡片上）, item（存了才有）}。
        卡片不在了（按過了、重新啟動過）、勾了這張卡沒列的丟 ValueError；記住的事的檔案讀不懂也丟 ValueError（memory_items），卡片留著——把檔案改名或刪掉之後
        同一張再按一次就好。主 session 的對話一則都不多。記進那一筆（saved：存的那一件的編號，取消是 False；replaced：取代了哪幾件）。"""
        card = (self._memory_cards or {}).get(jid)
        if card is None:
            raise ValueError("這張卡已經按過了，或程式重新啟動過；要記的話再按一次「記住」")
        replace = list(dict.fromkeys(replace)) if keep else []
        bad = [r for r in replace if r not in {c["id"] for c in card["replace"]}]
        if bad:
            raise ValueError(f"要取代的 {'、'.join(bad)} 不是這張卡列的；照卡片上列的勾")
        item = self.memory_add(card["what"], card["said"], card["quote"], card["about"], card["how"], replace) if keep else None
        self._memory_cards.pop(jid)
        store = self.memory_store()
        job = store.load(jid) or {"id": jid}
        store.save({**job, "saved": item["id"] if item else False, "replaced": replace})
        if not item:
            return {"text": "沒有存。"}
        gone = "；".join(f"「{c['what']}」" for c in card["replace"] if c["id"] in replace)
        return {"text": memory.kept(item) + (f"取代了{gone}（「記住的事」那一頁標被取代）。" if gone else ""), "item": item}

    def _memory_ask(self, rows, total, said):
        """另外叫一次 AI（不帶主 session 的對話與 system prompt：_timed_chat，跟其他獨立 session 同一條），送 system 與 user 兩則（rows：列給它的那幾句；total：整段幾句）
        → (用得到的或 None, 最後的錯, 每一次 {role, messages（送出的全文）, raw, error, ms}, 全部花多久（毫秒）)。回的不能用再問一次（接上這一次的原文與 again——
        程式的話，角色是系統：program_message）；叫不到模型丟 ModelDown。"""
        shown = [r["n"] for r in rows]
        cut = _m("cut", shown=len(rows), total=total) if len(rows) < total else ""
        messages = [{"role": "system", "content": _m("system")},
                    {"role": "user", "content": _m("user", cut=cut, lines="\n".join(f"{r['n']}. {r['text']}" for r in rows) or _m("none"), said=said)}]
        calls, got, err, t_all = [], None, None, time.time()
        for _ in range(2):
            t0, raw, err = time.time(), "", None
            try:
                res = self._timed_chat("memory", model=self.model, messages=messages, format=memory_schema(shown),
                                       options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
                raw = (res["message"]["content"] or "").strip()
                got = check_reply(json.loads(raw), shown)
            except ModelDown:
                raise
            except Exception as e:   # noqa: BLE001  回的不能用：再問一次
                err = f"{type(e).__name__}: {e}"
            calls.append({"role": "memory", "messages": messages, "raw": raw, "error": err, "ms": round((time.time() - t0) * 1000)})
            if got:
                break
            messages = messages + [{"role": "assistant", "content": raw or "（沒有回）"}, program_message(_m("again", why=err))]
        return got, err, calls, round((time.time() - t_all) * 1000)

    def _memory_found(self, texts):
        """這幾段字各說到名單上的哪些東西 → {段: [{domain, key（是哪一個：換個叫法也一樣）, name（那一段裡的叫法）}]}：照全部的字查一次名單（第一關先查用的同一支
        _gate_roster），再一段一段對（_gate_listed）。"""
        self._gate_roster({}, "\n".join(t for t in texts.values() if t))
        return {k: [{"domain": d, "key": h["key"], "name": h["name"]} for d, match in self._gate_listed.items() for h in (match(t) if t else [])] for k, t in texts.items()}
