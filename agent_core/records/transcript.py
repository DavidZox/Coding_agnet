"""原始紀錄（框架討論紀錄第一百一十四次；使用者 2026-12-29：「目前的自動摘要不會存原文，我覺得不好」「需要整段對話，才能讓他理解，他也要看到主session AI的回答才行」）：
一段對話一份 logs/<TRANSCRIPTS_DIRNAME>/<編號>.jsonl（編號是那段對話開始的時間：啟動、按「新對話」；第一句寫進去時才建檔，同一秒已經有一份的編號後面加 _2、_3…），
一句一行 {n（第幾句）, who（人、AI、系統）, at, text（原文）}。只加不改、不刪（跟一句話一份 cases.py 一樣不受「留最近幾筆」的限制）；壓縮不動它，
摘要的存檔記下那時候是哪一份、寫到第幾句（compression._archive_summary）。全部是程式：不叫 AI、AI 看到的字一個都不變；寫不進檔案只放一則通知，不影響這一句。
- 人：打的那一句（第一關開始：gate.start_turn）、按了第一關列的按鈕（gate.gate_choose：「按了「…」」）、打「/」直接叫技能的那一句（direct.run_direct）。
- 回給人的那一則：一回合做完時最後回給人的那一則（cases.case_end：AI 寫的是 AI；列按鈕問人、程式寫好的那一則是系統）；「/」的結果（系統，前面幾行，跟對話欄一樣）。
- 還沒寫的（待辦 #219）：背景的通知（網頁自己讀、自己畫的）、確認關卡按的同意／拒絕、答案下面附的那幾句（你請我記住的、沒有啟用）。
讀的：人按「記住」時另外叫的那一次 AI 看整段（agent_core/main_session/remember.py）。"""
import json
import os
import time

from ..common.config import TRANSCRIPTS_DIRNAME
from ..common.settings import logs_path

HUMAN, AI, SYSTEM = "人", "AI", "系統"      # 誰說的


class TranscriptMixin:
    """agent 的這一半：transcript_begin（一段新的對話：啟動、新對話）→ transcript_add（一句）→ transcript_lines（到現在的每一句）。"""
    _transcript_id = None
    _transcript = None
    _transcript_file = None     # 這一份的檔案（第一句寫進去時才建：還沒說話的不留空檔）

    def transcript_begin(self):
        """一段新的對話：換一份（編號是現在的時間）。"""
        self._transcript_id, self._transcript, self._transcript_file = time.strftime("%Y%m%d_%H%M%S"), [], None

    def transcript_add(self, who, text):
        """寫一句（只加不改）→ 那一句 {n, who, at, text}；text 是空的不寫（回 None）。寫不進檔案：放一則通知，記憶體裡的照樣留著（記住照樣看得到）。"""
        text = (text or "").strip()
        if not text:
            return None
        line = {"n": len(self._transcript) + 1, "who": who, "at": time.time(), "text": text}
        self._transcript.append(line)
        try:
            self._transcript_write(line)
        except OSError as e:
            with self._compress_state_lock:
                self._notices.append(f"⚠️ 原始紀錄寫不進去（不影響回答）：{e}")
        return line

    def transcript_lines(self):
        """這一段對話到現在的每一句，舊的在前（複本）。"""
        return list(self._transcript)

    def transcript_mark(self):
        """現在是哪一份、寫到第幾句（摘要的存檔記這個：compression._archive_summary）。"""
        return {"id": self._transcript_id, "lines": len(self._transcript)}

    def _transcript_write(self, line):
        if self._transcript_file is None:     # 第一句：建這一份；同一秒已經有一份（另一個 agent、重新啟動）的，編號後面加 _2、_3…
            base, k = self._transcript_id, 2
            os.makedirs(logs_path(self.script_dir, TRANSCRIPTS_DIRNAME), exist_ok=True)
            while True:
                path = logs_path(self.script_dir, TRANSCRIPTS_DIRNAME, f"{self._transcript_id}.jsonl")
                try:
                    with open(path, "x", encoding="utf-8"):
                        pass
                    break
                except FileExistsError:
                    self._transcript_id, k = f"{base}_{k}", k + 1
            self._transcript_file = path
        with open(self._transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
