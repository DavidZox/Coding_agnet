"""記住（按鈕；框架討論紀錄第一百一十三、一百一十四次）：人在網頁輸入框旁按「記住」（命令列打「/記住 <一段話>」），另外叫一次 AI 看這段對話從頭到尾
（原始紀錄：agent_core/records/transcript.py），找出人寫的那一段裡指著對話的字、指的是什麼；要記的事由程式照它說的換字做，核對過做成一張卡，人按「存」才存
（存在哪、之後怎麼用在 agent_core/records/memory.py）。對話裡說「記住…」不會記（第一關不認、程式不看字）。
- 另外叫的那一次（使用者 2026-12-29：「他應該是一個獨立session在做的事情，不要把現有功能跟他結合，這樣會很混亂」「需要整段對話，才能讓他理解，他也要看到主session
  AI的回答才行」）：不帶主 session 的對話與 system prompt（_timed_chat：跟其他獨立 session 同一條），只送 system 與 user 兩則——user 是原始紀錄從頭到尾（一句一個編號，
  照原始紀錄的編號；太長的一句截掉後面：MEMORY_LINE_CHARS）＋人寫的那一段。壓縮掉的那一段也在（原始紀錄壓縮不動它）；整段放不下（超過 NUM_CTX 的
  MEMORY_LINES_RATIO）取最近放得下的，卡片寫「只看了最近 N 句（整段 M 句）」。主 session 的對話一則都不多（整理的、存了的都不寫進去；網頁把結果寫在卡片上）。
- AI 只寫兩樣（schemas.memory_schema；使用者 12-29 定「第二種」：人寫的字程式留著，AI 只補指的是什麼——參考資料 R219～R222：只做小修改、補的字從對話抄）：
  指的是哪幾句（lines：只收列出來的編號）、換哪幾個字（swaps：from 照抄人寫的、指著對話的那幾個字，to 照抄那幾句裡的一段）。哪幾個字指著對話、指的是什麼，
  是 AI 看整段對話判斷的——程式沒有字的清單（使用者 12-28：AI 判斷意思，不用字的清單）。
- 其他都是程式：要記的事照 swaps 換字（swapped：人寫的其他字一字不改；比對時空白不算，換上去的照那一句原本的寫法；同樣的字出現幾次換幾次；沒有要換的就是人寫的原話）。
  每一次回的都核對（_memory_take）——from 在人寫的話裡、to 在填的那幾句裡、不是空的、不重疊（swapped）、人寫的名字沒有被換掉（dropped：像名字的詞 lookup.lost，
  名單上的東西照是哪一個對，同一個東西換個叫法也算：<站名> 跟 <號碼> 號點是同一個——跟記住的事之後怎麼對同一套，memory.memory_about），沒過再問一次（系統的話寫原因）、
  還是沒過改存原話，卡片寫為什麼（設計筆記 2.270：以前讓 26b 改寫，把「急件」弄丟、加了人沒說的；2.315：e4b 整句重寫把「早上八點以前」弄丟）。換上去的都是填的
  那幾句裡抄的，引用的句子裡一定有，不用另外核對有沒有編名字。照編號抄那幾句（引用的句子：AI 看到的那樣）；名單上查說到的東西（第一關先查用的同一支：_gate_roster）；
  什麼時候用照說到的東西定（memory.scope）。可能要取代的舊的也由程式列（memory.replaceable），不先勾，人勾了才取代。
- 叫不到模型（網頁的 model_check、叫的時候才知道的 ModelDown）或 AI 回的兩次都不能用：原話直接當成要記的事（手冊、技能沒有 AI 也要能用：使用者 12-25）。
- 每按一次存一筆（logs/<MEMORY_JOBS_DIRNAME>/<編號>/job.json：原話、那時候原始紀錄是哪一份與寫到第幾句、列給 AI 的那幾句、AI 最後一次回的、程式核對的結果、卡片、
  最後存了沒、取代了哪幾件；calls.jsonl 是送出去的全文與原文——規劃書第 0 節第 7 條「程式記決定的理由」）。
給模型的字在 prompts/harness/memory.md。"""
import json
import re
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


def spans(part, text):
    """part 在 text 裡出現的每一段 [(開頭, 結尾)]，照順序、不重疊（比對時空白不算；part 只有空白是 []）。"""
    chars = "".join(part.split())
    return [m.span() for m in re.finditer(r"\s*".join(map(re.escape, chars)), text)] if chars else []


def check_reply(obj, shown):
    """AI 回的 → {lines, swaps: [(from, to)]}（空白併成一個、一樣的只留一筆）；不能用丟 ValueError（再問一次）：lines 有不是列出來的編號（shown：原始紀錄的第幾句）、
    swaps 不是一筆一筆的 from 與 to、有空的。"""
    if not isinstance(obj, dict) or not isinstance(obj.get("lines"), list) or not isinstance(obj.get("swaps"), list):
        raise ValueError("要回 lines、swaps")
    lines = list(dict.fromkeys(obj["lines"]))
    if any(not isinstance(k, int) or isinstance(k, bool) or k not in shown for k in lines):
        raise ValueError(f"lines 有不是上面列的編號（{lines}）")
    swaps = []
    for s in obj["swaps"]:
        pair = tuple(" ".join(str(s.get(k) or "").split()) for k in ("from", "to")) if isinstance(s, dict) else ("", "")
        if not all(pair):
            raise ValueError("swaps 要一筆一筆寫 from 與 to，都不能是空的")
        swaps.append(pair)
    return {"lines": sorted(lines), "swaps": list(dict.fromkeys(swaps))}


def swapped(said, swaps, quoted):
    """人寫的 said 照 swaps（[(from, to)]）換字 → (要記的事, 換了的 [(from 照人寫的, to 照那一句原本的寫法)])；quoted：填的那幾句的原文（不含「誰：」）。
    from 在 said 裡出現幾次換幾次，其他字一字不改；換不了丟 ValueError（再問一次）：from 在 said 裡找不到、to 在 quoted 裡找不到、幾個 from 重疊。"""
    cuts, done = [], []
    for a, b in swaps:
        hits = spans(a, said)
        if not hits:
            raise ValueError(f"「{a}」在使用者寫的話裡找不到，from 要照抄使用者寫的字")
        to = next((q[x:y] for q in quoted for x, y in spans(b, q)), None)
        if to is None:
            raise ValueError(f"「{b}」在 lines 填的那幾句裡找不到，to 要照抄那幾句裡的字")
        cuts += [(x, y, to) for x, y in hits]
        done.append((said[slice(*hits[0])], to))
    cuts.sort()
    if any(cuts[k][1] > cuts[k + 1][0] for k in range(len(cuts) - 1)):
        raise ValueError("swaps 的幾個 from 重疊了，一個字只能換一次")
    out, at = [], 0
    for x, y, to in cuts:
        out += [said[at:x], to]
        at = y
    return "".join(out + [said[at:]]), done


def dropped(said, what, found):
    """人寫的名字被換掉的 → [名字]（像名字的詞：lookup.lost，不分大小寫、不管空白；名單上的東西照是哪一個對：found {said, what: 那一段說到的名單上的東西 [{domain, key, name}]}）。"""
    keys = {(h["domain"], h["key"]) for h in found["what"]}
    return list(dict.fromkeys(lost(said, what) + [h["name"] for h in found["said"] if (h["domain"], h["key"]) not in keys]))


class RememberMixin:
    _memory_cards = None        # 還沒按「存」的卡片 {編號: 卡片}

    def memory_store(self):
        return JobStore(logs_path(self.script_dir, MEMORY_JOBS_DIRNAME))

    def memory_draft(self, said):
        """人按了「記住」、寫了 said → 卡片 {job, what, said, quote: [{n, text}], about: [{domain, key, name}], scope（什麼時候用）, how（AI 補了指的是什麼、AI 看過沒有要換的，
        或存原話：為什麼）, seen（整段放不下時「只看了最近 N 句（整段 M 句）」；放得下是空的）, replace（可能要取代的舊的 [{id, what, when}]，不先勾）}。還沒存（人按「存」才存：
        memory_save）。said 是空的、記住的事的檔案讀不懂（列不出可能要取代的：memory_items）丟 ValueError。不要在 AI 回答的時候叫（網頁、命令列拿著對話的 lock 才叫：
        那一則還沒寫進原始紀錄）。"""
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
                got, last, err, calls, ms = self._memory_ask(rows, len(lines), said)
            except ModelDown as e:             # 叫的時候才知道叫不到（命令列、評測沒有先問）
                got, last, err, calls, ms, down = None, None, str(e), [], 0, str(e)
            job["calls"] = calls
            job["ai"] = {**(last or {"lines": [], "swaps": []}), "error": None if got else err, "ms": ms}
            why = "" if got else f"叫不到模型（{down}）" if down else f"AI 回的不能用（{err}）"
        if got:
            what, quote, found = got["what"], got["quote"], got["found"]
            how = ("AI 補了指的是什麼：" + "、".join(f"「{a}」換成「{b}」" for a, b in got["swaps"])) if got["swaps"] else "AI 看過：沒有指著對話的字，照你寫的存"
        else:
            what, quote, found, how = said, [], self._memory_found({"said": said, "what": said}), f"存你寫的原話：{why}"
        card = {"what": what, "said": said, "quote": quote, "about": found["what"], "how": how,
                "seen": f"只看了最近 {len(rows)} 句（整段 {len(lines)} 句）" if len(rows) < len(lines) else ""}
        card["scope"] = memory.scope(card)
        card["replace"] = [{"id": x["id"], "what": x["what"], "when": memory.when(x["at"])} for x in memory.replaceable(items, card["about"])]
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
        → (用得到的（_memory_take）或 None, AI 最後一次回的 {lines, swaps}（看得懂的才有；記進那一筆）, 最後的錯, 每一次 {role, messages（送出的全文）, raw, error, ms},
        全部花多久（毫秒）)。回的不能用再問一次（接上這一次的原文與 again——程式的話，角色是系統：program_message）；叫不到模型丟 ModelDown。"""
        shown = [r["n"] for r in rows]
        cut = _m("cut", shown=len(rows), total=total) if len(rows) < total else ""
        messages = [{"role": "system", "content": _m("system")},
                    {"role": "user", "content": _m("user", cut=cut, lines="\n".join(f"{r['n']}. {r['text']}" for r in rows) or _m("none"), said=said)}]
        calls, got, err, t_all = [], None, None, time.time()
        for _ in range(2):
            t0, raw, err, last = time.time(), "", None, None
            try:
                res = self._timed_chat("memory", model=self.model, messages=messages, format=memory_schema(shown),
                                       options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
                raw = (res["message"]["content"] or "").strip()
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    last = {k: obj[k] if isinstance(obj.get(k), list) else [] for k in ("lines", "swaps")}
                got = self._memory_take(obj, rows, said)
            except ModelDown:
                raise
            except Exception as e:   # noqa: BLE001  回的不能用：再問一次
                err = f"{type(e).__name__}: {e}"
            calls.append({"role": "memory", "messages": messages, "raw": raw, "error": err, "ms": round((time.time() - t0) * 1000)})
            if got:
                break
            messages = messages + [{"role": "assistant", "content": raw or "（沒有回）"}, program_message(_m("again", why=err))]
        return got, last, err, calls, round((time.time() - t_all) * 1000)

    def _memory_take(self, obj, rows, said):
        """AI 回的一次 → {lines, swaps（換了的）, what（要記的事）, quote（引用的那幾句 [{n, text}]）, found（說到的東西 {said, what}）}；不能用丟 ValueError（再問一次）：
        格式不對（check_reply）、換不了（swapped）、換掉了人寫的名字（dropped）。"""
        got = check_reply(obj, [r["n"] for r in rows])
        quote = [r for r in rows if r["n"] in got["lines"]]
        what, done = swapped(said, got["swaps"], [r["text"].split("：", 1)[1] for r in quote])
        found = self._memory_found({"said": said, "what": what})
        gone = dropped(said, what, found)
        if gone:
            raise ValueError(f"換掉了使用者寫的「{'、'.join(gone)}」，使用者寫的名字不能換")
        return {"lines": got["lines"], "swaps": done, "what": what, "quote": quote, "found": found}

    def _memory_found(self, texts):
        """這幾段字各說到名單上的哪些東西 → {段: [{domain, key（是哪一個：換個叫法也一樣）, name（那一段裡的叫法）}]}：照全部的字查一次名單（第一關先查用的同一支
        _gate_roster），再一段一段對（_gate_listed）。"""
        self._gate_roster({}, "\n".join(t for t in texts.values() if t))
        return {k: [{"domain": d, "key": h["key"], "name": h["name"]} for d, match in self._gate_listed.items() for h in (match(t) if t else [])] for k, t in texts.items()}
