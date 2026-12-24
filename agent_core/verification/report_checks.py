"""核對回報（核對；從 domain_session.py 拆出來的：框架討論紀錄〈系統框架〉）：領域 session 回報時（state 是 report），程式先核對再收尾——
還沒查清楚的地方寫成問句交回（gaps.py）、交辦帶著限制時先交回對照、出處與數字對不上的交回修一次（answers.py），過了照回答寫給主 session 的那幾行
（answer_lines）。都是程式，不叫 AI；交回的話與收尾照舊由 DomainSession 說（_tell、_finish）。給模型的字在 prompts/domain/session.md。
"""
import os

from skills_system.scripts import _results_common
from . import answers, gaps
from ..execution import composite
from ..common import prompt_files
from ..common.config import DOMAIN_GAP_CHECKS_MAX, DOMAIN_QUOTE_LINES
from ..common.protocol import no_answer


def _s(key, /, **fields):
    """prompts/domain/session.md 的一則。"""
    return prompt_files.load("domain/session.md", key, **fields)


class ReportChecks:
    """領域 session 回報時程式做的核對（DomainSession 繼承它；job 是那一個交辦的狀態）。"""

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
