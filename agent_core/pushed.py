"""系統推來的事件（框架討論紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：推的那一邊（例如調度系統）先分好——已知是系統自己的
事件、程式找好的行；要查的是一句「為什麼」。不經過主 session：程式直接交辦給領域 session（子目標是要查的那一題，項目是那一題與處理建議；附上的已知
讓「建議」那一項不收查不到），回覆由程式組——推來的那一行、已知（照原文）、每一項的回答（領域 session 寫、程式核對過）。沒有要查的那一題時不叫模型。
"""
from . import domain_session, prompt_files


def _p(key, /, **fields):
    return prompt_files.load("harness/pushed.md", key, **fields)


class PushedMixin:
    def investigate(self, push, answer=None):
        """push：{"event": 推來的那一行, "ask": 要查的那一題（空的＝系統自己說得完、不用查）, "known": [已知的每一行], "facts": 其他附上的（文字）}。
        answer(要確認的事) → True／False：領域 session 停在確認關卡時問誰（CLI、Web 問使用者）；None＝一律不同意。
        → {"reply": 使用者看到的回覆, "answers": 每一項的回答那幾行（文字）, "job": 領域 session 的 job（沒有叫是 None）, "asked": [停下來問過的]}。"""
        self.begin_turn()
        if not push.get("ask"):
            return {"reply": self._pushed_reply(push, []), "answers": "", "job": None, "asked": []}
        items = [_p("item_ask", ask=push["ask"]), _p("item_advice")]
        question = _p("question", event=push["event"], ask=push["ask"], known="\n".join(push["known"]), facts=push["facts"])
        session = domain_session.DomainSession(self, self.domain_registry())
        job, asked = session.start(question, push["ask"], items, known=push["known"]), []
        while job and job["status"] == "need_user":
            what = job["need_user"].get("question") or job["need_user"].get("command") or ""
            asked.append(what)
            job = session.resume(job["id"], approve=bool(answer and answer(what)))
        rows = [f"【要查的】{push['ask']}"] + session.answer_lines(job) if job else []
        return {"reply": self._pushed_reply(push, rows), "answers": "\n".join(rows), "job": job, "asked": asked}

    @staticmethod
    def _pushed_reply(push, rows):
        """使用者看到的回覆：推來的那一行、已知（照原文、程式放的，模型改不掉也丟不掉）、要查的那一題與每一項的回答。"""
        return "\n".join([f"【系統推來的事件】{push['event']}", "【已知】系統自己的紀錄（程式整理）："]
                         + [f"- {k}" for k in push["known"]] + rows)
