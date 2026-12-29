"""DirectMixin：對話框打「/<技能名> <參數>」直接叫一個技能（框架討論紀錄第 5 節〈mc1〉；使用者 2026-12-18 定的）——不叫 AI、不經過交辦。

- 認得的名字（direct_catalog）：skills_system/tools/ 有規格的技能（執行腳本的；在網頁的背景跑的——規格寫了 background）與領域的有骨架的技能
  （skills_system/<領域>/<名稱>.md）。內建的指令（/skills、/model…）由呼叫端先接；名字撞到的由測試擋（evals/chat/selftest.py 的 t_direct）。
  「/」後面要是一個名字（英文字母、數字、底線），後面接空白或中文字（「/track第一單」也算）：「/home/…」這種路徑開頭的一句不算（回 None），
  照舊交給主對話。關掉的領域（或「主 session 自己做」）的技能認得、不列、不執行（orchestrator.switched_off；第八十一次）。
- 參數照那個技能自己的規格讀：腳本有 parse_args 的先用它檢查（edg.parse），讀不懂照實說用法（規格〈語法〉的那幾行），不交給 AI 猜；
  有骨架的技能照規格的 parameters（照順序填，或 `--<參數名> <值>`；清單用「、」或「,」分開），值是人自己打的、不核對原文（核對原文是怕 AI 抄錯）。
- 會改東西的經過同一個確認關卡（guard_check）：回 guard，呼叫端問了人、按了同意再用 approved=True 叫一次。有骨架的技能是跑到會改東西的
  那一步才停（composite 的 need_user）：跑到哪裡記在問的那一筆（paused），按了同意從那裡接著跑（composite.Runner.resume），前面的步驟不重跑。
- 執行：腳本照 run_script（#編號、收據）；在網頁背景跑的交給網頁登記的那一段（background_skills；run_background，CLI 沒有登記照實說）；
  有骨架的照領域 session 一樣的 composite.Runner（補路徑、照圖執行、回退），不交給修正的模型（fixer=False）——要人決定的（路徑找到好幾個、
  少了參數）照實列出來，候選附上改好的那一句（網頁做成按鈕，點了放進輸入框），不替人挑。
- 結果給呼叫端顯示，也寫進主對話的紀錄（prompts/harness/direct.md 的 called；門檻內原文，超過的只寫成功／失敗與 #編號——不提煉、不叫 AI）。
- 每一次存一筆（logs/direct_jobs/<編號>/job.json：原話、認成什麼、參數怎麼讀的、確認關卡怎麼判、#編號、花多久；規劃書第 0 節第 7 條）。"""
import difflib
import os
import re
import shlex
import time

from . import composite, edg, skill_spec
from ..common import prompt_files
from ..common.config import DIRECT_HEAD_LINES, DIRECT_JOBS_DIRNAME
from ..common.settings import logs_path
from ..records.jobstore import JobStore
from ..records.transcript import HUMAN, SYSTEM
from ..common.turn import _content_for_context

DIRECT = re.compile(r"^/([A-Za-z_][A-Za-z0-9_]*)(?:(?:\s+|(?=[^\x00-\x7f]))(.*))?$", re.S)   # 名字後面空白或中文字都算分開
_SYNTAX = re.compile(r"`EXECUTE:\s*(?:scripts/)?[\w.-]+\s*([^`]*)`")   # 在網頁背景跑的技能沒有腳本：寫 `EXECUTE: <技能名> <參數>`
_LIST = re.compile(r"[、,，;；]+")
_TYPE_SAY = {"name": "一個名稱（英文字母或底線開頭，只有英數字與底線）", "words": "名稱或短詞（好幾個用「、」或「,」分開；不要有 | 與括號）",
             "names": "目錄的名稱（好幾個用「、」或「,」分開）", "number": "整數", "id": "存檔編號（#數字）"}


def parse_direct(text):
    """「/<名字> <參數>」→ (名字, 參數的原文)；不是這種寫法的（路徑開頭、「/」後面不是名字）回 None。"""
    m = DIRECT.match((text or "").strip())
    return (m.group(1), (m.group(2) or "").strip()) if m else None


def composite_args(params, rest):
    """有骨架的技能的「/」參數 → ({名稱: {"value", "quote", "source": "user"}}, 錯誤的文字或 None)。照規格 parameters 的順序填（用 --<參數名>
    填過的跳過），或 --<參數名> <值>；words 與 names 的值是清單（「、」「,」分開）。值照種類檢查（名稱、搜尋的字、目錄名稱；從清單挑的要是清單上的
    一個（大小寫不同照清單的寫法）、數字是整數而且在範圍裡、存檔編號是 #數字、指令照原樣），不核對原文。"""
    try:
        argv = shlex.split(rest)
    except ValueError:
        argv = rest.split()
    by = {p["name"]: p for p in params}
    got, pos, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--") and a[2:] in by:
            if i + 1 >= len(argv):
                return None, f"--{a[2:]} 後面要接值"
            got[a[2:]], i = argv[i + 1], i + 2
            continue
        pos.append(a)
        i += 1
    free = [p["name"] for p in params if p["name"] not in got]
    if len(pos) > len(free):
        return None, f"多了參數：{' '.join(pos[len(free):])}"
    got.update(zip(free, pos))
    missing = [p["name"] for p in params if p.get("required") and p["name"] not in got]
    if missing:
        return None, "少了必填的參數：" + "、".join(missing)
    out = {}
    for name, raw in got.items():
        p = by[name]
        t = p["type"]
        if t == "option":
            hit = next((o for o in p["options"] if o.lower() == raw.lower()), None)
            if hit is None:
                return None, f"{name}「{raw}」要是這幾個之一：{'、'.join(p['options'])}"
            out[name] = {"value": hit, "quote": raw, "source": "user"}
            continue
        m = re.fullmatch(r"#?(\d+)", raw) if t == "id" else None
        value = (composite.words_of(raw) if t == "words" else [x.strip() for x in _LIST.split(raw) if x.strip()] if t == "names"
                 else m.group(1) if m else raw)
        bad = (t == "name" and not composite._IDENT.match(value)) or \
              (t == "words" and (not value or any(not composite.WORD.match(x) or x.startswith("-") for x in value))) or \
              (t == "names" and (not value or any(not composite._DIRNAME.match(x) for x in value))) or \
              (t == "number" and not (re.fullmatch(r"-?\d+", raw) and p.get("min", int(raw)) <= int(raw) <= p.get("max", int(raw)))) or \
              (t == "id" and m is None)
        if bad:
            return None, f"{name}「{raw}」要是{_TYPE_SAY[t]}" + (f"（{p.get('min', '—')}～{p.get('max', '—')}）" if t == "number" and ("min" in p or "max" in p) else "")
        out[name] = {"value": value, "quote": raw, "source": "user"}
    return out, None


def _head(text, lines=DIRECT_HEAD_LINES):
    """長的只留開頭幾行 → (開頭, 有沒有截)。"""
    rows = (text or "").split("\n")
    return ("\n".join(rows[:lines]), True) if len(rows) > lines else (text or "", False)


class DirectMixin:

    # ---------------------------------------------------------------- 認得的名字
    def _direct_specs(self):
        """{名字: (種類, 規格的內容或 (領域, 規格))}：tools/ 的規格（background 的是 background，其他是 tool）與領域的有骨架的技能（composite）。"""
        out = {}
        if os.path.isdir(self.tools_dir):
            for fname in sorted(os.listdir(self.tools_dir)):
                if not fname.endswith(".md"):
                    continue
                with open(os.path.join(self.tools_dir, fname), encoding="utf-8") as f:
                    text = f.read()
                try:
                    bg = skill_spec.contract(text).get("background")
                except ValueError:
                    bg = None
                out[fname[:-3]] = ("background" if bg else "tool", text)
        reg = self.domain_registry()
        every = reg["all"]                               # 關掉的領域的也認得：叫了回沒有啟用（run_direct；switched_off）
        for name, domain in reg["skills"].items():
            out.setdefault(name, ("composite", (every[domain], every[domain]["skills"][name])))
        return out

    def direct_catalog(self):
        """「/」的清單（網頁的選單、/skills）：[{name, kind, group, description, usage}]。腳本與背景的照技能索引的分類與那一行的說明
        （list_skills；索引沒列的接在最後「其他」），有骨架的照領域（「<領域的說法>（有骨架的技能）」、領域 SKILLS.md 那一行的說明）。"""
        specs = {n: v for n, v in self._direct_specs().items() if not self.switched_off(n)}      # 關掉的不列（第八十一次）
        out, seen = [], set()
        for sk in self.list_skills():
            if sk["name"] in specs:
                kind, spec = specs[sk["name"]]
                out.append({"name": sk["name"], "kind": kind, "group": sk["category"], "description": sk["description"], "usage": self._usage(sk["name"], kind, spec)})
                seen.add(sk["name"])
        reg = self.domain_registry()
        for name, (kind, spec) in specs.items():
            if name in seen:
                continue
            if kind == "composite":
                domain = reg["all"][reg["skills"][name]]
                out.append({"name": name, "kind": kind, "group": f"{composite.domain_label(domain)}（有骨架的技能）",
                            "description": domain["catalog"].get(name, ""), "usage": self._usage(name, kind, spec)})
            else:
                out.append({"name": name, "kind": kind, "group": "其他", "description": "", "usage": self._usage(name, kind, spec)})
        return out

    def skills_text(self):
        """/skills（網頁與 CLI）：可以直接叫的技能照分類列，每個附用法的第一行與說明。"""
        lines, group = ["📘 可以直接叫的技能（打「/<技能名> <參數>」：程式照規格執行、不叫 AI）："], None
        for sk in self.direct_catalog():
            if sk["group"] != group:
                group = sk["group"]
                lines.append(f"\n【{group}】")
            lines.append(f"  {sk['usage'][0]}" + (f" — {sk['description']}" if sk["description"] else ""))
        return "\n".join(lines)

    @staticmethod
    def _usage(name, kind, spec):
        """用法的那幾行：腳本與背景的照規格〈語法〉的 `EXECUTE: …` 換成「/<名字> …」；有骨架的照 parameters（必填的 <名稱>，選填的 [--名稱 值]）。"""
        if kind == "composite":
            parts = [f"<{p['name']}>" if p.get("required") else f"[--{p['name']} <{p['name']}>]" for p in spec[1]["parameters"]]
            return [" ".join([f"/{name}"] + parts)]
        syntax = skill_spec.sections(spec).get("語法", "")
        rows = [f"/{name} {m.group(1).strip()}".strip() for m in _SYNTAX.finditer(syntax)]
        return rows or [f"/{name}"]

    # ---------------------------------------------------------------- 叫一次
    def run_direct(self, text, approved=False, after=None):
        """「/<名字> <參數>」→ dict：status＝unknown（沒有這個技能）／off（關掉的領域或主 session 自己做的，沒有執行）／usage（參數讀不懂）／guard（要確認，沒有執行）／ran（跑了，[ERROR] 也算）／
        need（有骨架的技能要人決定）；text（給人看的）、result_id、result_file、guard、candidates（[{text, fill}]）、events（網頁背景那一段的畫面）、
        job（存的那一筆的編號）。不是這種寫法的回 None。跑了的（ran、need）照樣寫進主對話的紀錄（direct_message）。
        approved：人按了同意（after 是問的那一筆的編號，記在這一筆）。原始紀錄（records/transcript.py）：打的那一句（按了同意再叫的那一次不再寫）是人，
        結果的前面幾行（跟對話欄一樣：DIRECT_HEAD_LINES）是系統。"""
        got = parse_direct(text)
        if got is None:
            return None
        if not approved:
            self.transcript_add(HUMAN, text)
        name, rest = got
        t0 = time.monotonic()
        store = JobStore(logs_path(self.script_dir, DIRECT_JOBS_DIRNAME))
        job = {"id": store.new_id(), "at": time.time(), "said": text.strip(), "skill": name, "args": rest, "approved": approved, "after": after}
        specs = self._direct_specs()
        kind, spec = specs.get(name, (None, None))
        job["kind"] = kind
        off = self.switched_off(name) if kind else None
        if kind is None:
            close = difflib.get_close_matches(name, list(specs), n=5, cutoff=0.6)
            close += [n for n in specs if n not in close and (name.lower() in n.lower() or n.lower() in name.lower())][:5 - len(close)]
            out = {"status": "unknown", "text": f"[ERROR] 沒有 /{name} 這個指令或技能。" + (f"名字接近的：{'、'.join('/' + c for c in close)}。" if close else "")
                                               + "打「/」看可以直接叫的技能（/skills 列出全部）。"}
        elif off:                                       # 關掉的領域（或主 session 自己做）的技能：誰都不能用，不執行（第八十一次）
            out = {"status": "off", "text": f"[ERROR] /{name} 是{off}的技能，現在沒有啟用，沒有執行。要用的話到「系統參數」的〈啟用的領域〉打開。"}
        elif kind == "composite":
            out = self._direct_composite(name, spec, rest, job, store.load(after) if approved and after else None)
        elif kind == "background":
            out = self._direct_background(name, rest, job)
        else:
            out = self._direct_tool(name, spec, rest, approved, job)
        out.update(name=name, kind=kind, job=job["id"])
        job.update(status=out["status"], result_id=out.get("result_id"), ms=round((time.monotonic() - t0) * 1000))
        store.save(job)
        if out["status"] in ("ran", "need"):
            self.direct_message(text.strip(), out)
        rows = out["text"].split("\n")
        more = len(rows) - DIRECT_HEAD_LINES
        self.transcript_add(SYSTEM, "\n".join(rows[:DIRECT_HEAD_LINES]) + (f"\n…（後面還有 {more} 行" + (f"：全文在 #{out['result_id']}" if out.get("result_id") else "") + "）"
                                                                         if more > 0 else ""))
        return out

    def direct_denied(self, jid):
        """人按了拒絕（確認關卡問的那一筆）：記在那一筆（沒有執行）。"""
        store = JobStore(logs_path(self.script_dir, DIRECT_JOBS_DIRNAME))
        job = store.load(jid)
        if job:
            job["guard"] = dict(job.get("guard") or {}, approved=False)
            store.save(job)

    def _direct_tool(self, name, spec, rest, approved, job):
        script = skill_spec.script(spec, name)
        usage = "\n".join(self._usage(name, "tool", spec))
        if script is None:
            return {"status": "usage", "text": f"[ERROR] {name} 的規格沒有寫要執行哪一支腳本（〈語法〉的 EXECUTE），不能直接叫。"}
        args = self._parse_script_args(script, rest)
        _, err = edg.parse(script, args)
        job["parse"] = {"script": script, "argv": args, "checked": "parse_args" if edg._parser(script) else "交給腳本", "error": err}
        if err:
            return {"status": "usage", "text": f"{err}\n用「/」叫的寫法：\n{usage}"}
        action = {"command": f"scripts/{script}", "args": rest}
        if not approved:
            guard = self.guard_check({"action": action})
            job["guard"] = {"asked": bool(guard), "reason": (guard or {}).get("reason")}
            if guard:
                return {"status": "guard", "guard": guard,
                        "text": self.guard_prompt_text(guard, by="你打的這一句")}
        else:
            job["guard"] = {"asked": True, "approved": True}
        output = self._result_recall(rest) if script == "result_recall_cmd.py" else self.run_script(script, args, rest)
        return {"status": "ran", "text": output, "result_id": self.last_result_id, "result_file": self.last_result_file}

    def _direct_background(self, name, rest, job):
        output = self.run_background(name, rest)
        job["parse"] = {"checked": "交給網頁登記的那一段", "registered": name in self.background_skills}
        return {"status": "ran", "text": output, "result_id": self.last_result_id, "result_file": self.last_result_file,
                "events": self.pop_ui_events()}

    def _direct_composite(self, name, spec, rest, job, asked=None):
        """asked：人按了同意的那一筆（問的時候存的；有 paused＝骨架停在確認關卡，從那裡接著跑）。"""
        domain, sk = spec
        runner = composite.Runner(self, fixer=False, note=self._direct_note)
        if asked and asked.get("paused"):
            job.update(parse=asked.get("parse"), guard={"asked": True, "approved": True, "node": (asked.get("guard") or {}).get("node")})
            res = runner.resume(domain, asked["paused"], True)
        else:
            usage = self._usage(name, "composite", spec)[0]
            params, err = composite_args(sk["parameters"], rest)
            job["parse"] = {"checked": "規格的 parameters", "params": {k: v["value"] for k, v in (params or {}).items()}, "error": err}
            if err:
                return {"status": "usage", "text": f"[ERROR] {err}\n用法：{usage}\n" + "\n".join(f"- {p['name']}：{p['desc']}" for p in sk["parameters"])}
            res = runner.run(domain, name, params)
        job["composite"] = {k: res[k] for k in ("skill", "status", "note", "need", "switched", "auto_filled", "edg_jobs")}
        if res["status"] == "need_user":            # 跑到會改東西的那一步：先問人（跑到哪裡存在這一筆，按了同意再接著跑）
            guard = res["guard"]["guard"]
            job.update(paused=res, guard={"asked": True, "reason": guard.get("reason"), "node": res["guard"]["node"]})
            return {"status": "guard", "guard": guard, "text": self.guard_prompt_text(guard, by="你打的這一句")}
        lines = [f"[PASS] /{name}：{composite.STATUS_TEXT[res['status']]}（有骨架的技能，程式照圖執行，沒有叫 AI）" if res["status"] == "done"
                 else f"[ERROR] /{name}：{composite.STATUS_TEXT[res['status']]}" + (f"（{res['note']}）" if res["note"] else "")]
        lines.append("- 參數：" + "；".join(f"{k}＝{'、'.join(v['value']) if isinstance(v['value'], list) else v['value']}" for k, v in res["params"].items()))
        lines += [f"- 系統補的參數：{a['param']}「{a['given']}」→ {a['value']}" for a in res["auto_filled"]]
        lines += [f"- 換技能：{sw['fallback']}：{sw['from']} 換成 {sw['to']}" for sw in res["switched"]]
        lines += [f"- 回退：{fb['say']}" for fb in res["fallbacks"] if fb.get("result") == "replanned"]
        out = {"status": "need" if res["need"] else "ran"}
        if res["need"]:
            cands = res["need"].get("candidates") or []
            lines.append(f"要你決定：{res['need']['question']}")
            if cands:
                lines.append("候選：" + "；".join(cands))
            out["candidates"] = [{"text": c, "fill": self._refill(name, sk, res["params"], res["need"]["param"], c)} for c in cands]
        rids = []
        if res.get("totals"):
            text = "\n".join(res["totals"])
            self.last_receipt = None          # 不是腳本的輸出：軌跡不要記上一支腳本的收據
            self._record_trajectory(f"{res['skill']}_totals", [], text, self.current_cwd, self.container_cwd, self.target_container)
            lines += ["", f"（彙整存成 #{self.last_result_id}）" if self.last_result_id else "", text]
            rids.append(self.last_result_id)
        for o in res["outputs"]:
            title = o["report"] or o["why"] or o["node"]
            lines += ["", f"— {title}：{o['tool']} {' '.join(o['args'])} → {o['state']}" + (f"（#{o['result_id']}）" if o["result_id"] else "")]
            body = self._result_body(o["result_id"]) if o["result_id"] else o["reason"]
            head, cut = _head(body)
            lines.append(head + (f"\n…（全文在 #{o['result_id']}）" if cut and o["result_id"] else ""))
            rids.append(o["result_id"])
        rids = [r for r in rids if r]
        out.update(text="\n".join(x for x in lines if x is not None).strip(), result_id=rids[0] if rids else None, result_ids=rids)
        job["result_ids"] = rids
        return out

    def _refill(self, name, sk, params, param, value):
        """要人決定的那一個參數換成候選 → 改好的那一句（「/<名字> --<參數名> <值> …」，照規格的順序；網頁做成按鈕，點了放進輸入框）。"""
        parts = [f"/{name}"]
        for p in sk["parameters"]:
            v = value if p["name"] == param else (params.get(p["name"]) or {}).get("value")
            if v in (None, "", []) or (p["name"] != param and (params.get(p["name"]) or {}).get("source") == "default"):
                continue
            parts += [f"--{p['name']}", shlex.quote("、".join(v) if isinstance(v, list) else str(v))]
        return " ".join(parts)

    def _result_body(self, rid):
        """存檔的內文（不含存檔的標頭）。"""
        from skills_system.scripts import _results_common
        path = self.result_file_path(rid)
        return "\n".join(_results_common.read_body(path)[1]) if path else ""

    def _direct_note(self, text):
        cb = getattr(self, "progress_callback", None)
        if cb:
            cb(text)

    # ---------------------------------------------------------------- 在網頁的背景跑的技能（規格寫了 background）
    def run_background(self, name, raw):
        """交給網頁登記的那一段（background_skills[名字](參數的原文) → (給 AI／人看的文字, 網頁的事件)）；結果照樣存成 #編號，網頁的事件放進
        pop_ui_events（交辦的領域 session 叫的也一樣：網頁在這一輪結束時拿出來畫）。CLI 沒有登記：照實說。"""
        self.stop_check()
        handler = self.background_skills.get(name)
        if handler is None:
            text = (f"[ERROR] {name} 在網頁的背景跑（規格寫了 background），這裡沒有那個背景（CLI 沒有）。"
                    f"下一步：在網頁的對話框打 /{name}，或告訴使用者這裡做不到。")
        else:
            text, events = handler(raw)
            self._ui_events += events
        cwd, ccwd, target = self.current_cwd, self.container_cwd, self.target_container
        self.last_receipt = None
        self._record_trajectory(name, [raw] if raw else [], text, cwd, ccwd, target)
        return text

    def pop_ui_events(self):
        out, self._ui_events = self._ui_events, []
        return out

    def background_spec(self, token):
        """技能名稱（或規格檔名）是在網頁的背景跑的（規格寫了 background）→ 名稱；不是回 None。"""
        name = os.path.basename(token)
        name = name[:-3] if name.endswith(".md") else name
        path = os.path.join(self.tools_dir, f"{name}.md")
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            try:
                return name if skill_spec.contract(f.read()).get("background") else None
            except ValueError:
                return None

    # ---------------------------------------------------------------- 寫進主對話的紀錄
    def direct_message(self, said, out):
        """「/」跑了的寫進主對話的紀錄（之後可以追問「剛剛那個結果裡…」）：門檻內原文，超過的只寫成功／失敗與 #編號（不提煉、不叫 AI）；
        有骨架的那一段本來就是程式整理好、每一節只留開頭（_direct_composite）。"""
        text = out["text"]
        if out["kind"] != "composite":
            text = _content_for_context(text, self.count_tokens(text), agent=self, use_summary=False)
        rid = "、".join(f"#{r}" for r in out.get("result_ids") or ([out["result_id"]] if out.get("result_id") else []))
        content = prompt_files.load("harness/direct.md", "called", said=said, rid=f"（{rid}）" if rid else "", result=text)
        with self.messages_lock:
            self.messages.append({"role": "user", "content": content})
