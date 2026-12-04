"""先查再回答（第 28 步，使用者提議的精簡版；框架討論紀錄第 2 節〈第 28 步：遮掉證據的量測之後（定案）〉）。

系統推來的訊息（有 config.PUSHED_FACTS_MARK：標記前面是要求，後面是程式附上的事實）在附上的事實「看起來夠、其實缺了關鍵那幾行」時，
主 session 不查就照表面的現象回答（設計筆記 2.166：遮掉證據的 A 組 0／12）。這一段讓它先查再回答：
1. 主 session 這一回合第一次呼叫模型之前（ensure_directions，ask_ai 呼叫），程式把要求與附上的事實交給乾淨的 session（不帶這段對話），
   列出最多 DIRECTIONS_MAX 個方向（可能的原因、要去哪裡查），另外寫附上的紀錄裡是不是已經有解釋原因的那一行（explained、explained_line）。
   呼叫與結果存在 logs/plan_jobs/<編號>/。
   什麼時候可以直接回答（_direct；框架討論紀錄第 2 節〈第 28 步：先查再回答量完之後（定案）〉）：乾淨 session 說已經有，而且程式核對那一行
   在附上的紀錄裡、來自觸發事件以外的另一份紀錄（要求裡寫的觸發事件的 檔名:行號）——都成立就不列方向、照一般的回答；其他走下面的 2～4。
2. 主 session 每次呼叫時，動態區附上方向的清單與查過的結果（directions_block）；交辦的 schema 多 direction（編號）。
3. 交辦時照編號選一個（pick_direction，run_task 呼叫）：編號不對、選過的不交辦；選了先記成選過，交辦做完記有沒有查到（報告裡有答到的項目）。
4. 回答之前（directions_reply_check，回答前的核對串）：一個方向都沒查、或查過的都查不到而還有沒選的，交回一次。
沒有標記的訊息不走這一段（方向是空的，schema 跟之前一樣）。"""
import json
import os
import re
import time

from . import prompt_files
from .answers import REF
from .config import DIRECTIONS_MAX, NUM_CTX, PLAN_JOBS_DIRNAME, PUSHED_FACTS_MARK
from .jobstore import JobStore
from .schemas import directions_schema


def _p(key, /, **fields):
    """prompts/harness/directions.md 的一則。"""
    return prompt_files.load("harness/directions.md", key, **fields)


def _direct(plan, asked, facts):
    """可以直接回答嗎 → (True／False, 沒成立的原因)。乾淨 session 說附上的紀錄裡已經有解釋原因的那一行（explained），程式核對：那一行的 檔名:行號
    在附上的紀錄裡（not_in_facts）、要求裡寫了觸發事件的 檔名:行號（no_trigger_source）、兩者是不同的紀錄（same_source：同一份紀錄的多半是
    觸發事件的前後，是現象不是原因——遮掉證據的量測裡乾淨 session 說「有」的 11 次都是這種，設計筆記 2.167）。"""
    if not plan["explained"]:
        return False, "not_explained"
    said = REF.search(plan["explained_line"])
    if not said:
        return False, "no_line"
    ref = said.group(0)
    if not re.search(rf"(?m)^{re.escape(ref)}(?!\d)", facts):
        return False, "not_in_facts"
    trigger = REF.findall(asked)
    if not trigger:
        return False, "no_trigger_source"
    if os.path.basename(trigger[-1].rsplit(":", 1)[0]) == os.path.basename(ref.rsplit(":", 1)[0]):
        return False, "same_source"
    return True, ""


class DirectionsMixin:
    def turn_directions(self):
        """這一回合程式列出的方向（沒有、還沒列是空的）：[{n, direction, where, picked, found}]。"""
        return (getattr(self, "_domain_turn", None) or {}).get("directions") or []

    def ensure_directions(self):
        """這一回合第一次呼叫主模型之前（ask_ai）：使用者這一則有 PUSHED_FACTS_MARK 時，交給乾淨的 session 列出方向（每回合一次）。"""
        turn = getattr(self, "_domain_turn", None)
        if turn is None or turn.get("directions") is not None:
            return
        text = self.current_task or ""
        at = text.find(PUSHED_FACTS_MARK)
        turn["directions"] = []
        if at >= 0:
            turn["plan"] = self._plan(text[:at].strip(), text[at:].strip())
            if not turn["plan"]["direct"]:        # 程式核對過可以直接回答的不列方向
                turn["directions"] = [{"n": k, "direction": d["direction"], "where": d["where"], "picked": False, "found": None}
                                      for k, d in enumerate(turn["plan"]["directions"], 1)]

    def _plan(self, asked, facts):
        """乾淨的 session（只有 system 與這一則的要求、附上的事實）→ {job, explained, explained_line, directions, direct, direct_why, error}；
        列不出來時方向是空的（不擋）。"""
        store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
        jid = store.new_id()
        system, user = _p("system", max=DIRECTIONS_MAX), _p("user", asked=asked, facts=facts)
        t0, raw, err = time.time(), "", None
        try:
            res = self._timed_chat("plan", perf={"job": jid}, model=self.model,
                                   messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   format=directions_schema(DIRECTIONS_MAX), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("回覆不是 JSON 物件")
        except Exception as e:   # noqa: BLE001  列不出方向：這一回合照舊（不擋）
            data, err = {}, f"{type(e).__name__}: {e}"
        rows = [d for d in (data.get("directions") or []) if isinstance(d, dict) and str(d.get("direction") or "").strip()][:DIRECTIONS_MAX]
        plan = {"job": jid, "explained": bool(data.get("explained")), "explained_line": str(data.get("explained_line") or ""),
                "directions": [{"direction": str(d["direction"]).strip(), "where": str(d.get("where") or "").strip()} for d in rows],
                "error": err}
        plan["direct"], plan["direct_why"] = _direct(plan, asked, facts)
        store.append(jid, "calls.jsonl", {"role": "plan", "model": self.model, "system": system, "user": user, "response": raw,
                                          "error": err, "ms": round((time.time() - t0) * 1000)})
        store.save({"id": jid, **{k: v for k, v in plan.items() if k != "job"}})
        return plan

    def _direction_status(self, d):
        return _p("status_todo") if not d["picked"] else _p("status_found") if d["found"] else _p("status_none")

    def directions_block(self):
        """動態區的【先查再回答】：方向的清單與每一個查過的結果；沒有方向時是空的。"""
        dirs = self.turn_directions()
        if not dirs:
            return ""
        rows = "\n".join(_p("row", n=d["n"], direction=d["direction"], where=d["where"], status=self._direction_status(d)) for d in dirs)
        return _p("block", rows=rows)

    def pick_direction(self, task):
        """交辦（run_task）時照編號選方向：這一回合沒有方向回 (None, None)；編號不對、選過的回 (None, 說明)；選到的回 (方向, None)，先記成選過了。"""
        dirs = self.turn_directions()
        if not dirs:
            return None, None
        n = task.get("direction")
        d = next((x for x in dirs if x["n"] == n), None)
        if d is None:
            return None, _p("err_direction", max=len(dirs))
        if d["picked"]:
            return None, _p("err_direction_picked", n=n, status=self._direction_status(d))
        d["picked"] = True
        return d, None

    def directions_reply_check(self, parsed):
        """回答前（沒有動作）：這一回合有方向、一個都沒查，或查過的都查不到而還有沒選的 → 交回一次（每回合一次）。"""
        turn = getattr(self, "_domain_turn", None) or {}
        dirs = self.turn_directions()
        if not dirs or turn.get("direction_nudged") or not parsed or parsed.get("action") or not parsed.get("valid", True):
            return None
        picked = [d for d in dirs if d["picked"]]
        if picked and (any(d["found"] for d in picked) or len(picked) == len(dirs)):
            return None
        turn["direction_nudged"] = True
        return _p("nudge_next" if picked else "nudge_none")
