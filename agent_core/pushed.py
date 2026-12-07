"""系統推來的事件（框架討論紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：推的那一邊（例如調度系統）先分好——已知是系統自己的
事件、程式找好的行；要查的是一句「為什麼」。不經過主 session。先照排查手冊查（agent_core/playbook.py；〈第 28 步：排查手冊的初稿（定案）〉）：
對上的那一節查到的行照原文加進已知、其他附上的拿掉重複的行，問題附手冊建議的做法；手冊查到原因時不列方向，照要查的那一題交辦（AI 照已知回答、選建議）。
手冊沒對上或沒查到原因時，乾淨的 session 列出要查的方向（附上的紀錄還沒回答的問題、要去哪裡查；〈第 28 步：第 9 件量完之後（定案）〉，使用者的方向清單），
程式照編號一個一個交辦給領域 session（子目標是那個方向，項目是那個方向的問題與處理建議；附上的已知讓「建議」那一項不收查不到），查到就停、查不到換下一個；
列不出方向時照要查的那一題交辦。回覆由程式組——推來的那一行、已知（照原文，含手冊查到的）、查過的方向與結果、查到的那一個（都查不到時是最後一個）的
每一項回答。沒有要查的那一題時不叫模型。
"""
import json
import os
import time

from . import domain_session, playbook, prompt_files
from .config import DIRECTIONS_MAX, NUM_CTX, PLAN_JOBS_DIRNAME
from .jobstore import JobStore
from .schemas import directions_schema


def _p(key, /, **fields):
    return prompt_files.load("harness/pushed.md", key, **fields)


class PushedMixin:
    def investigate(self, push, answer=None):
        """push：{"event": 推來的那一行, "ask": 要查的那一題（空的＝系統自己說得完、不用查）, "known": [已知的每一行], "facts": 其他附上的（文字）}。
        answer(要確認的事) → True／False：領域 session 停在確認關卡時問誰（CLI、Web 問使用者）；None＝一律不同意。
        → {"reply": 使用者看到的回覆, "answers": 查過的方向與每一項的回答那幾行（文字）, "job": 最後用的領域 session 的 job（沒有叫是 None）,
        "asked": [停下來問過的], "plan": 方向清單的存檔編號, "directions": [{n, question, where, job, found}],
        "playbook": 對上的手冊（{titles, settled, steps}；沒有對上的是 None）, "known": 交給 AI 的已知（推來的加上手冊查到的）}。"""
        self.begin_turn()
        if not push.get("ask"):
            return {"reply": self._pushed_reply(push, []), "answers": "", "job": None, "asked": [], "plan": None, "directions": [],
                    "playbook": None, "known": push["known"]}
        book = playbook.run(push, self.current_cwd, self.base_path)
        if book:      # 手冊查到的照原文加進已知（程式查的事實），其他附上的拿掉重複的行
            push = dict(push, known=push["known"] + book["lines"], facts=book["facts"])
        plan = {"job": None, "directions": [], "error": None} if book and book["settled"] else self._plan(push)
        listed = plan["directions"]
        base = _p("question", event=push["event"], ask=push["ask"], known="\n".join(push["known"]), facts=push["facts"])
        if book and book["advice"]:
            base += "\n\n" + _p("playbook_advice", advice="\n".join(f"- {a}" for a in book["advice"]))
        # 回答的核對裡本來就有的字：推來的那一行、要查的、已知（程式給的事實，含手冊查到的）與手冊的建議；附上的紀錄不算，寫到要在引用的行裡
        allowed = "\n".join([push["event"], push["ask"]] + push["known"] + (book["advice"] if book else []))
        session = domain_session.DomainSession(self, self.domain_registry())
        job, asked, tried = None, [], []
        for n, d in enumerate(listed or [{"question": push["ask"], "where": ""}], 1):
            items = [_p("item_ask", ask=d["question"]), _p("item_advice")]
            question = base + ("\n\n" + _p("direction", n=n, question=d["question"], where=d["where"]) if listed else "")
            # 已知與附上的紀錄裡附 檔名:行號 的行：沒有用工具讀過也可以當出處（提示說已知可以直接引用），核對照樣看那一行
            job = session.start(question, d["question"], items, known=push["known"], allowed=allowed, given=push["known"] + push["facts"].split("\n"))
            while job and job["status"] == "need_user":
                what = job["need_user"].get("question") or job["need_user"].get("command") or ""
                asked.append(what)
                job = session.resume(job["id"], approve=bool(answer and answer(what)))
            found = any(it == items[0] for it, _ in domain_session.answered_items(job or {}))
            tried.append({"n": n, "question": d["question"], "where": d["where"], "job": (job or {}).get("id"), "found": found})
            if found:
                break
        rows = [f"【要查的】{push['ask']}"]
        if listed:
            rows += ["【查過的方向】"] + [f"{t['n']}. {t['question']}（查：{t['where']}）——{'查到' if t['found'] else '查不到'}" for t in tried]
        rows += session.answer_lines(job) if job else []
        return {"reply": self._pushed_reply(push, rows), "answers": "\n".join(rows), "job": job, "asked": asked, "plan": plan["job"],
                "directions": tried, "playbook": book and {"titles": book["titles"], "settled": book["settled"], "steps": book["steps"]},
                "known": push["known"]}

    def _plan(self, push):
        """乾淨的 session（只有 system 與推的內容）列出方向 → {job, directions: [{question, where}], error}；列不出來時是空的（照要查的那一題交辦）。
        存在 logs/plan_jobs/<編號>/（job.json、calls.jsonl）。"""
        store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
        jid = store.new_id()
        system = _p("plan_system", max=DIRECTIONS_MAX)
        user = _p("plan_user", event=push["event"], ask=push["ask"], known="\n".join(push["known"]), facts=push["facts"])
        t0, raw, err = time.time(), "", None
        try:
            res = self._timed_chat("plan", perf={"job": jid}, model=self.model,
                                   messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   format=directions_schema(DIRECTIONS_MAX), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
            raw = (res["message"]["content"] or "").strip()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("回覆不是 JSON 物件")
        except Exception as e:   # noqa: BLE001  列不出方向：照要查的那一題交辦（不擋）
            data, err = {}, f"{type(e).__name__}: {e}"
        rows = [d for d in data.get("directions") or [] if isinstance(d, dict) and " ".join(str(d.get("question") or "").split())]
        directions = [{"question": " ".join(str(d["question"]).split()), "where": " ".join(str(d.get("where") or "").split())}
                      for d in rows[:DIRECTIONS_MAX]]
        store.append(jid, "calls.jsonl", {"role": "plan", "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                          "ms": round((time.time() - t0) * 1000)})
        store.save({"id": jid, "kind": "plan", "ask": push["ask"], "directions": directions, "error": err})
        return {"job": jid, "directions": directions, "error": err}

    @staticmethod
    def _pushed_reply(push, rows):
        """使用者看到的回覆：推來的那一行、已知（照原文、程式放的，模型改不掉也丟不掉）、要查的那一題、查過的方向與每一項的回答。"""
        return "\n".join([f"【系統推來的事件】{push['event']}", "【已知】系統自己的紀錄（程式整理）："]
                         + [f"- {k}" for k in push["known"]] + rows)
