"""一句話一份（框架討論紀錄〈成長〉；待辦 #114）：每一句話從第一關到最後回給人的那一則串成一行，人按的 👍／👎 記在同一個編號下；有問題的整包過程留下來，
不受「留最近幾筆」（各種 *_KEEP）的限制。之後整理經驗、改手冊與知識拓樸從這裡讀。全部是程式：不叫 AI、AI 看到的字一個都不變；寫不進去只放一則通知，不影響這一句。
- logs/<CASES_DIRNAME>/<年月>.jsonl：只加不改，一行一件事；編號是第一關那一筆的編號（logs/gate_jobs/<編號>）。
  - kind＝turn：這一句做完了（按了第一關列的按鈕、答案下面的按鈕接著做完的再記一行，同一個編號）——said、at、sec（從說到回完）、model、version（程式的版本）、
    label 與 action（第一關挑的、做法）、book（交給領域之後用了手冊的哪幾節；手冊沒有是「手冊沒有」、沒有翻手冊是空的——手冊沒有而做對的是下一節的材料）、jobs（{種類: [編號]}）、skills（[{name, ok, id, file}]）、reply（回給人的那一則）、flags（有問題的地方，沒有是空的）。
  - kind＝feedback：人按的——good、text（哪裡不對，可以不寫）、at。
- 這一句用到的過程＝這一句開始之後各種 logs/*_jobs 裡多出來的（不用改它們）；技能與工具結果照軌跡的 #編號。
- flags 有東西、或人按了 👎：每一筆過程的資料夾與工具結果的存檔複製到 logs/<CASES_DIRNAME>/<編號>/。"""
import glob
import json
import os
import re
import shutil
import subprocess
import time

from ..domain_session import handbook
from ..common.config import CASES_DIRNAME, DOMAIN_JOBS_DIRNAME, GATE_JOBS_DIRNAME, TOOL_RESULTS_DIRNAME
from ..common.settings import logs_path
from .transcript import AI, SYSTEM

ASKED, MISSING, UNCHECKED, UNDONE, STOPPED, DOWN = "列按鈕問了人", "有查不到的", "有沒過核對的", "沒做完", "使用者中止", "叫不到模型"     # flags
CASE_ID = re.compile(r"\d{8}_\d{6}(_\d+)?")             # 編號（網頁按 👍／👎 帶回來的只收這種寫法：會拿來組路徑）


def _version(base):
    """程式的版本（git 的短編號，有改過沒 commit 的加 -dirty）；不是從 git 跑的是空的。"""
    try:
        got = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=base, capture_output=True, text=True, timeout=10)
        return got.stdout.strip() if got.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


class CaseMixin:
    """agent 的這一半：case_begin（一句話開始：gate.start_turn、按了按鈕 gate_choose）→ case_gate（第一關挑的）→ case_reply（回給人的那一則）→ case_end
    （回合真的結束，網頁與 CLI 各叫一次）；case_feedback（網頁的 👍／👎）。"""
    _case = None
    _case_version = None

    def case_begin(self, said, jid=None):
        self._case = {"id": jid, "said": said, "at": time.time(), "before": self._case_jobs(), "seq": self.trajectory_seq,
                      "label": None, "action": None, "book": [], "reply": "", "who": AI, "flags": []}

    def case_gate(self, out, asked):
        """第一關的決定（out：gate._gate_apply 回的）；asked：列了按鈕等人挑，這一句先停在這裡。"""
        if self._case:
            self._case.update(id=out["job"], label=out.get("label"), action=out["action"])
            if asked:
                self._case.update(reply=out.get("ask") or "", flags=[ASKED], who=SYSTEM)

    def case_book(self, book):
        """交給領域之後照手冊做的（domain_session._book 的紀錄；沒有翻手冊是 None）：記用了哪幾節、有沒有查不到的、AI 寫的沒過核對（只給人看原文）。"""
        if self._case and book:
            self._case["book"] = list(dict.fromkeys(p["ask"] for p in book["parts"])) or [handbook.NONE]
            self._case["checked"] = [UNCHECKED] if any(p["problems"] for p in book["parts"]) else []

    def case_reply(self, text, parsed=None, program=False):
        """回給人的那一則（之後還有就蓋過去）；parsed：依交辦的報告回答的——有查不到的、沒過核對的記進 flags。這一則是幾點查的也記下來（〈時效〉）。
        program：程式寫好的（不是 AI 說的；ask_ai 回第一關寫好的那一則看 last_reply_program）——原始紀錄寫成系統（case_end）。"""
        self.told_add((parsed or {}).get("reply") or text)
        if not self._case:
            return
        found = [MISSING] if any(a["status"] == "not_found" for a in (parsed or {}).get("answers") or []) else []
        found += self._case.get("checked") or [] if self.last_reply_program else [UNCHECKED] if parsed and self._answer_problems(parsed) else []
        self._case.update(reply=text, flags=found, who=SYSTEM if program or self.last_reply_program else AI)

    def case_end(self):
        """這一句做完了：最後回給人的那一則寫進原始紀錄（records/transcript.py；誰說的照 who）、記一行、有問題的把過程留下來 → 編號（網頁在回覆下面放 👍／👎）；
        沒有回覆（列按鈕等人挑、程式直接接走的）是 None。"""
        case, self._case = self._case, None
        if case and case["reply"]:
            self.transcript_add(case["who"], case["reply"])
        if not case or not case["id"]:
            return None
        jobs = {GATE_JOBS_DIRNAME: [case["id"]]}
        for kind, j in sorted(self._case_jobs() - case["before"]):
            if j not in jobs.setdefault(kind, []):
                jobs[kind].append(j)
        skills = [{"name": r["skill"] or r["script"], "ok": r["status"] == "PASS", "id": r["id"], "file": r["result_file"]}
                  for r in self.trajectory if r.get("kind") == "exec" and r["id"] > case["seq"]]
        if self.stuck or self.unwritten() or any(self._case_status(j) != "done" for j in jobs.get(DOMAIN_JOBS_DIRNAME, [])):
            case["flags"].append(UNDONE)
        if self._case_version is None:
            type(self)._case_version = _version(self.script_dir)
        line = {"id": case["id"], "kind": "turn", "at": case["at"], "sec": round(time.time() - case["at"], 1), "said": case["said"], "model": self.model,
                "version": self._case_version, "label": case["label"], "action": case["action"], "book": case["book"], "jobs": jobs, "skills": skills, "reply": case["reply"],
                "flags": case["flags"]}
        try:
            self._case_write(line)
            if case["flags"]:
                self._case_keep(line)
        except OSError as e:
            with self._compress_state_lock:
                self._notices.append(f"⚠️ 這一句的紀錄寫不進去（不影響回答）：{e}")
        return case["id"] if case["reply"] and ASKED not in case["flags"] else None

    def case_feedback(self, jid, good, text=""):
        """人按了 👍／👎（text：哪裡不對，可以不寫）→ 記一行，👎 的把過程留下來；沒有這一句的紀錄回 False。"""
        if not CASE_ID.fullmatch(jid or ""):
            return False
        turns = [x for x in self._case_lines(jid) if x["kind"] == "turn"]
        if not turns:
            return False
        self._case_write({"id": jid, "kind": "feedback", "at": time.time(), "good": bool(good), "text": " ".join((text or "").split())})
        for line in turns if not good else ():
            self._case_keep(line)
        return True

    # ---------------------------------------------------------------- 檔案
    def _case_dir(self, *rel):
        return logs_path(self.script_dir, CASES_DIRNAME, *rel)

    def _case_jobs(self):
        """現在有的每一筆過程：{(種類, 編號)}（logs/*_jobs/*）。"""
        return {tuple(p.split(os.sep)[-2:]) for p in glob.glob(logs_path(self.script_dir, "*_jobs", "*"))}

    def _case_write(self, line):
        path = self._case_dir(f"{line['id'][:6]}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")

    def _case_lines(self, jid):
        try:
            with open(self._case_dir(f"{jid[:6]}.jsonl"), encoding="utf-8") as f:
                return [x for x in map(json.loads, filter(str.strip, f)) if x["id"] == jid]
        except OSError:
            return []

    def _case_status(self, jid):
        try:
            with open(logs_path(self.script_dir, DOMAIN_JOBS_DIRNAME, jid, "job.json"), encoding="utf-8") as f:
                return json.load(f).get("status")
        except (OSError, ValueError):
            return None

    def _case_keep(self, line):
        """這一句用到的每一筆過程與工具結果（連收據）複製到 logs/<CASES_DIRNAME>/<編號>/；已經刪掉的跳過、留過的不重複。"""
        logs = logs_path(self.script_dir)
        found = [os.path.join(logs, kind, j) for kind, ids in line["jobs"].items() for j in ids]
        for s in line["skills"]:
            if s["file"]:
                found += glob.glob(os.path.join(logs, TOOL_RESULTS_DIRNAME, glob.escape(os.path.splitext(s["file"])[0]) + ".*"))
        for src in found:
            dst = self._case_dir(line["id"], os.path.relpath(src, logs))
            if os.path.exists(src) and not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
