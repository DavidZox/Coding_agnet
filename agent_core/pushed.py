"""系統推來的事件（框架討論紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：推的那一邊（例如調度系統）先分好——已知是系統自己的
事件、程式找好的行；要查的是一句「為什麼」。不經過主 session。只有一條路（docs/調度系統資訊統整規劃書.md 第 3 節；2026-12-18 整理 repo：
找原因的「列猜測、程式查證」收起來，doc/收起來的部分.md）：
1. 先照排查手冊查（agent_core/playbook.py；〈第 28 步：排查手冊的初稿（定案）〉）：對上的那一節查到的行照原文加進已知、其他附上的拿掉重複的行。
2. 推來之前改了什麼（datamap.changes；框架討論紀錄第 4 節〈f4 量完之後〉）：程式照資料地圖的「影響」查，放進已知。
3. 手冊對上的那一節有「查（固定）」的建議時（第 4 節〈建議帶著 AI 去查與做（草案）〉第 2 步），先讓 AI 一次選一個（或已知夠了、建議都不對），
   程式照選項查、查到的行加進已知，最多選 PICKS_MAX 次（_pick）。
4. 手冊查到原因：原因由程式照手冊說（第 4 節〈已知的照手冊說：做法〉）；照要查的那一題交辦給領域 session，只問處理建議。
5. 手冊沒查到原因：照實說系統的紀錄只到這裡、列手冊寫的做法，交給值班的人——系統沒記的原因不補（規劃書原則 1），不叫 AI。
回覆由程式組——推來的那一行、已知（照原文，含手冊查到的）、查過的建議、【原因】、處理建議的回答。沒有要查的那一題時不叫模型。
"""
import json
import os
import time

from . import datamap, domain_session, playbook, prompt_files
from .config import CHANGES_LINES, NUM_CTX, PICKS_MAX, PLAN_JOBS_DIRNAME
from .jobstore import JobStore
from .schemas import pick_schema


def _p(key, /, **fields):
    return prompt_files.load("harness/pushed.md", key, **fields)


class PushedMixin:
    def investigate(self, push, answer=None):
        """push：{"event": 推來的那一行, "ask": 要查的那一題（空的＝系統自己說得完、不用查）, "known": [已知的每一行], "facts": 其他附上的（文字）}。
        answer(要確認的事) → True／False：領域 session 停在確認關卡時問誰（CLI、Web 問使用者）；None＝一律不同意。
        → {"reply": 使用者看到的回覆, "answers": 回覆裡【要查的】以下那幾行（文字）, "job": 問處理建議的那一次交辦的領域 session 的 job
        （手冊沒查到原因時不叫，是 None）, "asked": [停下來問過的], "playbook": 對上的手冊（{titles, settled, steps}；沒有對上的是 None）,
        "known": 交給 AI 的已知（推來的加上手冊查到的、推來之前改了什麼、選的查查到的）, "picks": 選的查（{id, say, reason, found}）,
        "pick": 選完怎麼走（answer、own；選的查都試過或到上限是 None）, "pick_job": 選的存檔編號}。"""
        self.begin_turn()
        if not push.get("ask"):
            return {"reply": self._pushed_reply(push, []), "answers": "", "job": None, "asked": [], "playbook": None, "known": push["known"],
                    "picks": [], "pick": None, "pick_job": None}
        book = playbook.run(push, self.current_cwd, self.base_path)
        if book:      # 手冊查到的照原文加進已知（程式查的事實），其他附上的拿掉重複的行
            push = dict(push, known=push["known"] + book["lines"], facts=book["facts"])
        # 推來之前改了什麼（框架討論紀錄第 4 節〈f4 量完之後〉）：從推來的那一行出發，照資料地圖的「影響」找管這種事件的節，推來那一刻之前的紀錄與
        # 設定頁現在的值，程式先查、放進已知；附上的紀錄拿掉重複的行
        changed = datamap.changes(self.base_path, self.current_cwd, push, CHANGES_LINES)
        if changed:
            heads = {x.split("　")[0] for x in changed if "　" in x}
            push = dict(push, known=push["known"] + changed,
                        facts="\n".join(ln for ln in push["facts"].split("\n") if ln.split("　")[0] not in heads))
        looks = [o for o in (book or {}).get("options", []) if o["kind"] == "查（固定）"]
        chose = self._pick(push, book, looks) if looks else {"push": push, "tried": [], "choice": None, "job": None}
        push = chose["push"]
        causes, advice = (book or {}).get("causes") or [], (book or {}).get("advice") or []
        rows = [f"【要查的】{push['ask']}"]
        if chose["tried"]:
            rows += ["【查過的建議】"] + [f"{t['id']} {t['say']}（{t['reason'] or '沒寫理由'}）——" + (f"查到 {t['found']} 行" if t["found"] else "沒有新的行")
                                         for t in chose["tried"]]
        job, asked = None, []
        if causes:    # 原因一律照手冊寫（AI 不改）；照要查的那一題交辦一次，只問處理建議
            rows += ["【原因】手冊查到的（程式照手冊寫的，AI 不改）："] + [x for c in causes for x in
                                                         [f"〈{c['title']}〉{c['explain']}"] + [f"- 這一次對上的：{a}" for a in c["advice"]]]
            question = "\n\n".join([_p("question", event=push["event"], ask=push["ask"], known="\n".join(push["known"]), facts=push["facts"]),
                                    _p("playbook_cause", cause="\n".join(f"〈{c['title']}〉{c['explain']}" for c in causes))]
                                   + ([_p("playbook_advice", advice="\n".join(f"- {a}" for a in advice))] if advice else []))
            # 回答的核對裡本來就有的字：推來的那一行、要查的、已知（程式給的事實，含手冊查到的）、手冊的建議與說明；附上的紀錄不算，寫到要在引用的行裡
            allowed = "\n".join([push["event"], push["ask"]] + push["known"] + advice + [c["explain"] for c in causes])
            session = domain_session.DomainSession(self, self.domain_registry())
            # 已知與附上的紀錄裡附 檔名:行號 的行：沒有用工具讀過也可以當出處（提示說已知可以直接引用），核對照樣看那一行
            job = session.start(question, push["ask"], [_p("item_advice")], known=push["known"], allowed=allowed,
                                given=list(dict.fromkeys(push["known"] + push["facts"].split("\n"))))
            while job and job["status"] == "need_user":     # 停在確認關卡：照 answer 問（問過的記進 asked）
                what = job["need_user"].get("question") or job["need_user"].get("command") or ""
                asked.append(what)
                job = session.resume(job["id"], approve=bool(answer and answer(what)))
            rows += session.answer_lines(job) if job else []
        else:         # 手冊沒查到原因：照實說、列手冊寫的做法，交給值班的人（系統沒記的原因不補，不叫 AI）
            rows += ["【原因】排查手冊沒有查到這一次的原因；系統的紀錄只到上面這些（系統沒記的原因不補）"]
            rows += ["【手冊寫的做法】"] + [f"- {a}" for a in advice] if advice else []
            rows += ["【請值班的人確認】請到現場或系統上看"]
        return {"reply": self._pushed_reply(push, rows), "answers": "\n".join(rows), "job": job, "asked": asked,
                "playbook": book and {"titles": book["titles"], "settled": book["settled"], "steps": book["steps"]},
                "known": push["known"], "picks": chose["tried"], "pick": chose["choice"], "pick_job": chose["job"]}

    def _pick(self, push, book, looks):
        """手冊有「查（固定）」的建議：每次選之前程式先照每個還沒查的試查（playbook.look，跳過已經在已知裡的行），只給有新行的（寫明幾行）；
        AI 一次選一個（pick：給的編號、answer、own），選了的那幾行加進已知，最多 PICKS_MAX 次；都沒有新行就不叫（第 2 步的小修正：查不到新東西的選項
        讓 AI 白選一次）→ {push（已知多了查到的行）, tried: [{id, say, reason, found}], choice: answer、own 或 None（沒有可以給的、到上限）, job}。
        選不出來（不是 JSON、呼叫失敗）當成 answer，照現在的路走。存在 logs/plan_jobs/<編號>/（kind=pick；calls.jsonl 每次選的 prompt 與原文；一次都沒叫不存）。"""
        store, jid = None, None
        system = _p("pick_system")
        left, tried, choice = list(looks), [], None
        while len(tried) < PICKS_MAX:
            have = {k.split("　")[0] for k in push["known"] if "　" in k}
            offer = [(o, g) for o, g in ((o, playbook.look(o, push, self.current_cwd, skip=have)) for o in left) if g["found"]]
            if not offer:
                break
            if store is None:
                store = JobStore(os.path.join(self.script_dir, "logs", PLAN_JOBS_DIRNAME))
                jid = store.new_id()
            user = _p("pick_user", event=push["event"], ask=push["ask"], known="\n".join(push["known"]),
                      advice="\n".join(f"- {a}" for a in book["advice"]) or "（沒有）",
                      tried="\n".join(f"- {t['id']} {t['say']}——查到 {t['found']} 行（加進已知了）" for t in tried) or "（還沒有）",
                      options="\n".join(f"- {o['id']}：{o['say']}（有 {g['found']} 行新的）" for o, g in offer))
            t0, raw, err, pick, reason = time.time(), "", None, "answer", ""
            try:
                res = self._timed_chat("pick", perf={"job": jid}, model=self.model,
                                       messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                       format=pick_schema([o["id"] for o, _ in offer]), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
                raw = (res["message"]["content"] or "").strip()
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("回覆不是 JSON 物件")
                pick, reason = str(data.get("pick") or "answer"), " ".join(str(data.get("reason") or "").split())
            except Exception as e:   # noqa: BLE001  選不出來：當成可以回答了，照現在的路（不擋）
                err = f"{type(e).__name__}: {e}"
            store.append(jid, "calls.jsonl", {"role": "pick", "model": self.model, "system": system, "user": user, "response": raw, "error": err,
                                              "ms": round((time.time() - t0) * 1000)})
            hit = next(((o, g) for o, g in offer if o["id"] == pick), None)
            if hit is None:
                choice = pick if pick in ("answer", "own") else "answer"
                break
            opt, got = hit
            push = dict(push, known=push["known"] + got["lines"])
            tried.append({"id": opt["id"], "say": opt["say"], "reason": reason, "found": got["found"]})
            left.remove(opt)
        if store is not None:
            store.save({"id": jid, "kind": "pick", "ask": push["ask"], "tried": tried, "choice": choice})
        return {"push": push, "tried": tried, "choice": choice, "job": jid}

    @staticmethod
    def _pushed_reply(push, rows):
        """使用者看到的回覆：推來的那一行、已知（照原文、程式放的，模型改不掉也丟不掉）、要查的那一題、查過的與每一項的回答。"""
        return "\n".join([f"【系統推來的事件】{push['event']}", "【已知】系統自己的紀錄（程式整理）："]
                         + [f"- {k}" for k in push["known"]] + rows)
