"""TurnGuardMixin：主對話一個回合裡的三個程式把關（前兩個從 coding worker 移植過來；CLI、Web、評測共用）。

1. 卡住偵測（run_tool 的外層呼叫 note_tool_result）：同一個回合裡，同樣的動作（command＋args）得到同樣的結果——
   第 REPEAT_HINT_AT 次在工具回傳後面附一句提醒（換做法，不要再重複）；第 REPEAT_STOP_AT 次設 self.stuck，回合迴圈看到就停下來
   交回使用者。同一個錯誤（同樣的動作、同樣的 [ERROR] 開頭）不管中間做了什麼，第 REPEAT_STOP_AT 次也算卡住。
   實測小模型在這種狀態下幾乎不會自己跳出來（coding worker 一直重送同一份內容、主對話一直重查同一個不存在的路徑），
   只靠步數上限（MAX_AUTO_ITERATIONS＝25）要白跑很多輪。
2. 沒有執行卻宣稱做完了（claim_without_action）：這一回合一個工具都沒有執行，回覆卻說「已重新啟動／已建立／已刪除…」，
   多半是模型以為說了就等於做了（跟 coding worker「沒有改任何檔案就回報完成」同一類）。提醒一次：要做就填 action，
   只是說明就不要說已經做了。用否定、疑問、條件句的回覆（還沒、如果、要不要…嗎）不算。
3. 要寫的檔案寫了沒（own_half、unwritten；框架討論紀錄〈先查再問〉，待辦 #113）：使用者這一則要寫在本機、現在還沒有的檔案由程式從話裡認
   （asked_files），寫檔是主 session 自己的事：交辦時告訴領域 session 不用做（domain_session）、報告回來提醒主 session 現在寫（orchestrator），
   要回答時檔案還是不在就交回一次（own_check），還是沒有就在回覆下面照實寫（畫面那一側）。
回合的起點是使用者送出新訊息（set_current_task 會呼叫 begin_turn）。
"""
import os
import re

from ..common import prompt_files
from ..common.protocol import action_text

REPEAT_HINT_AT = 2
# 第 2 次提醒、第 3 次加強提醒（要它換技能或參數）、第 4 次才停——E6 穩健性實驗裡「第 3 次就停」切斷了模型自己
# 換做法的機會；不連續、但同樣的錯誤也提醒。
REPEAT_STOP_AT = int(os.environ.get("AGENT_REPEAT_STOP_AT", "4"))
# 只認子句開頭（回覆開頭、標點之後）或「我／我們」後面的「已經…」：前面有主詞的「指令已停止發布」「系統已完成初始化」
# 是在描述數據或系統的狀態，不是 AI 說自己做了（實測：回答數據分析報告的追問被當成宣稱已停止，模型改口道歉、沒回答問題）
_CLAIM_RE = re.compile(
    r"(?:^|(?<=[，。；！!、：:「（(\n])|(?<=我)|(?<=我們))(已經?|剛剛?)(?:幫你|為你|替你|順利|成功)?(?:地)?"
    r"(執行|完成|重新啟動|重啟|啟動|停止|關閉|建立|新增|刪除|移除|修改|更新|切換|設定|安裝|寫入|儲存|送出|發布|部署|下載|上傳|複製|搬移|清除|派送|派工)")
_HEDGE_RE = re.compile(r"(沒有|尚未|還沒|未能|無法|不能|失敗|如果|若是|假如|要不要|是否|可以幫|需要我|請問|嗎[？?]|\?|？)")
# 說要去做、卻沒有動作（「我會先查…」「讓我找一下…」，action 是 null 就結束）：要有表示「接下來要做」的字，動詞後面不是了／過／到／完
# （「我查到…」「我先查了…」是做過的事）。2026-10-23 fs_find_value：第一步只回「我會先查…」，使用者看到的是沒有結果的承諾（待辦 16）
_PROMISE_RE = re.compile(
    r"(?:讓我|我(?:現在|馬上|立刻|接著|這就)?(?:會|將|來|去)|我先|接下來我?(?:會|將)?|我們(?:先|來|會))\s*(?:先|再|來|去)?\s*"
    r"(?:幫你|為你|替你)?\s*(查詢|查看|查一下|查|檢查|確認|讀取|讀|看一下|看看|搜尋|尋找|找出|找|列出|執行|分析|重新啟動|重啟|啟動|修改|改|派)"
    r"(?![了過到完])")

# 要寫在本機的檔案（asked_files）：同一小句裡叫人寫的四種說法——「寫成／存到／整理進 <檔名>」「寫一份 <檔名>」「在 <檔名> 記一筆」「把…寫在 <檔名>」。
# 要準：認錯了會叫領域 session 不要去找那個檔案。只在描述的（「上限寫在 <檔名>」「<檔名> 裡寫的」）、問句（哪、嗎、幾、什麼…）、附行號的出處不算；
# 只認英文、數字的檔名（中文的檔名跟前後的字分不開）；/ 或 ~ 開頭的不算（多半是別的地方，例：某個系統裡面的檔案）
_FILE = r"(?<![A-Za-z0-9_./~\-])((?:[A-Za-z0-9_\-][A-Za-z0-9_.\-]*/)*[A-Za-z0-9_\-][A-Za-z0-9_.\-]*\.[A-Za-z][A-Za-z0-9]{0,4})(?![A-Za-z0-9_/])(?!:\d)"
_SAME = r"[^，。；！？?\n]*?"
_WRITES = [re.compile(x) for x in (
    r"(?:寫|記|存|輸出|匯出|產生|建立|新增|整理|彙整|統計)" + _SAME + r"[成到進]\s*" + _FILE,
    r"(?:寫|輸出|匯出|產生|建立|新增)(?![在著的好了過法])" + _SAME + _FILE + r"(?!\s*[裡中內上的])",
    r"在\s*" + _FILE + r"\s*(?:裡面|裡|中)?\s*(?:寫|記|加|補|新增|存)(?![著的了過])",
    r"(?:把|將)" + _SAME + r"(?:寫|記|存|放)在\s*" + _FILE)]
_ASKING = re.compile(r"[？?嗎哪幾]|多少|什麼|有沒有|是不是")
# 同一小句另外說了寫在哪裡的（別的資料夾、某個容器或主機裡）不算：「在 <某處> 裡寫一份 X」「寫到 <某處> 裡的 X」「寫一份 X 放到 <某處>」
_AT = re.compile(r"在([^，。；！？?\n]{1,40}?)(?:裡面|裡|內|中|上|底下|下面)\s*(?:寫|記|存|放|建|新增|產生|輸出|加)")
_HERE = re.compile(_FILE + r"|工作目錄|本機|這台|這$")
_INSIDE, _TO = re.compile(r"(?:裡面|裡|內|中|上|底下)的\s*$"), re.compile(r"\s*(?:放|存|寫|傳|複製)?\s*(?:到|進|在)")


def asked_files(text, cwd):
    """使用者這一則要寫在本機、現在還沒有的檔案 → [話裡寫的]（照工作目錄 cwd 看）。已經有的不算（多半是要讀、要改的那一份）。"""
    parts = [p for p in re.split(r"(?<=[，。；！!？?\n])", text or "") if not _ASKING.search(re.sub(r"（[^（）]*）|\([^()]*\)", "", p))]     # 括號裡的不算問
    parts = [p for p in parts if all(_HERE.search(at) for at in _AT.findall(p))]
    found = [m[1] for p in parts for rx in _WRITES for m in rx.finditer(p) if not _INSIDE.search(p[:m.start(1)]) and not _TO.match(p[m.end(1):])]
    return [f for f in dict.fromkeys(found) if not os.path.exists(os.path.join(cwd, f))]


def _g(key, /, **fields):
    """prompts/harness/reminders.md 的一則：程式核對後給主對話的提醒。"""
    return prompt_files.load("harness/reminders.md", key, **fields)


class RepeatTracker:
    """卡住偵測的計數（主對話的一個回合用一個）：同樣的動作（command＋args）得到同樣的結果，第 REPEAT_HINT_AT 次起在結果後面附
    提醒，第 REPEAT_STOP_AT 次算卡住；同一個錯誤（同樣的動作、同樣的 [ERROR] 開頭）不連續也算。"""

    def __init__(self):
        self.key, self.count, self.errors = None, 0, {}

    def note(self, action, output):
        """→ (可能附了提醒的 output, 卡住時是第幾次、沒卡住是 None)。"""
        key = (action.strip(), output.strip()[:500])
        if key == self.key:
            self.count += 1
        else:
            self.key, self.count = key, 1
        errors = 0
        if output.lstrip().startswith("[ERROR]"):
            self.errors[key] = errors = self.errors.get(key, 0) + 1
        times = max(self.count, errors)
        if times >= REPEAT_STOP_AT:
            return output + "\n" + _g("repeat_stop", times=times), times
        if times >= REPEAT_HINT_AT + 1:
            return output + "\n" + _g("repeat_strong", times=times, warn=_g("repeat_last_warning") if times >= REPEAT_STOP_AT - 1 else ""), None
        if times >= REPEAT_HINT_AT:
            warn = _g("repeat_last_warning") if times >= REPEAT_STOP_AT - 1 else ""
            return output + "\n" + _g("repeat_hint", warn=warn), None
        return output, None


class TurnGuardMixin:
    def begin_turn(self):
        """使用者送出新訊息：清掉上一回合的重複計數、卡住旗標、執行次數。"""
        self._rep = RepeatTracker()
        self.stuck = None
        self.turn_tool_runs = 0
        self._claim_nudged = False
        self._own_files, self._own_cwd, self._own_both, self._own_nudged = [], "", False, False     # 要寫的檔案、那時的工作目錄、兩件都要做（第一關設：own_half）
        # 這一回合第一份存檔的編號：比它小的是之前的回合或之前的 session 存的（領域 session 的回報核對 _stale_refs；框架討論紀錄第 42 輪）
        self._turn_first_id = (max(getattr(self, "trajectory_seq", 0), self._max_archived_id()) + 1
                               if getattr(self, "script_dir", None) else None)     # 建立 agent 時（還沒有存檔目錄）沒有回合
        self._reset_domain_turn()     # 交過的領域、排除的領域、放行的工具（orchestrator.py）

    def note_tool_result(self, parsed, output):
        """run_tool 執行完一個動作之後呼叫：計數、必要時在 output 後面附提醒或設 self.stuck。回傳（可能附了提醒的）output。"""
        if not isinstance(output, str) or not parsed or not parsed.get("action"):
            return output
        if not hasattr(self, "_rep"):
            self.begin_turn()
        self.turn_tool_runs += 1
        action = action_text(parsed["action"]).strip()
        output, times = self._rep.note(action, output)
        if times:
            self.stuck = f"「{action[:80]}」已經 {times} 次得到同樣的結果"
            self._add_notice(f"⛔ AI 用同樣的動作 {times} 次都得到同樣的結果（{action[:60]}），這一回合先停在這裡，避免一直重試；"
                             "可以補充說明、指出正確的路徑或參數，或換個方式要求。")
        return output

    def claim_without_action(self, parsed):
        """這一回合沒有執行任何工具、回覆卻宣稱已經做了某件事，或說要去做卻沒有動作：回傳要接在對話後面的提醒（每回合最多一次），
        否則 None。在問使用者（嗎？、請問、要不要…）或有條件（如果…）的不算。"""
        if not hasattr(self, "_rep"):
            self.begin_turn()
        if self._claim_nudged or self.turn_tool_runs or not parsed or parsed.get("action") or not parsed.get("valid", True):
            return None
        reply = (parsed.get("reply") or "").strip()
        if _HEDGE_RE.search(reply):
            return None
        m = _CLAIM_RE.search(reply)
        if not m:
            p = _PROMISE_RE.search(reply)
            if not p:
                return None
            self._claim_nudged = True
            self._add_notice(f"⚠️ AI 說要「{p.group(0)}」卻沒有執行任何工具：已提醒它直接做（或把要問的問清楚）。")
            return _g("claim_promise", said=p.group(0))
        self._claim_nudged = True
        self._add_notice(f"⚠️ AI 的回覆說「{m.group(0)}」，但這一回合沒有執行任何工具：已提醒它確認（要做就實際執行，沒做就照實說）。")
        return _g("claim_done", said=m.group(0))

    def own_half(self, said, both=False):
        """這一則裡主 session 自己的那一半（第一關照挑的做之前叫，gate._gate_apply）：要寫的檔案（asked_files）；both：領域的事與自己做都挑了。"""
        self._own_files, self._own_cwd, self._own_both = asked_files(said, self.current_cwd), self.current_cwd, both

    def unwritten(self):
        """使用者這一則要寫的檔案裡，本機現在還沒有的（話裡寫的那個名字）。這一回合換過工作目錄的，在哪一個裡寫的都算。"""
        if not getattr(self, "_own_files", None):
            return []
        dirs = {self._own_cwd, self.current_cwd, *(r["cwd"] for r in self.trajectory if r.get("kind") == "exec" and r["id"] >= (self._turn_first_id or 0))}
        return [f for f in self._own_files if not any(os.path.exists(os.path.join(d, f)) for d in dirs if d)]

    def unwritten_text(self):
        """回覆下面給人看的那一句（要寫的檔案還是不在；程式寫的，CLI、Web 共用）。"""
        return f"系統看過了：{self.current_cwd} 底下沒有 {'、'.join(self.unwritten())}，這個檔案沒有寫成。"

    def own_check(self, parsed):
        """要回答了、使用者要寫的檔案還不在：交回一次（現在寫，或照實說沒寫成）；每回合最多一次。"""
        gone = self.unwritten()
        if not gone or self._own_nudged or not parsed or parsed.get("action") or not parsed.get("valid", True):
            return None
        self._own_nudged = True
        self._add_notice(f"🔎 系統看過了：本機還沒有 {'、'.join(gone)}，已請 AI 現在寫（或照實說沒寫成）。")
        return _g("own_missing", files="、".join(gone))

    def reply_check(self, parsed):
        """回答前的核對（cli、Web、主對話與維運的評測共用）：沒動作卻說做了、要寫的檔案還不在（own_check）、依交辦的報告（orchestrator.domain_reply_check）、
        沒有交辦直接回答時使用者列的編號項目都答了（orchestrator.direct_reply_check）——
        第一個沒過的回提醒的文字（呼叫端用 protocol.program_message 接進對話——程式的話，角色是系統——再問一次），都過了回 None。引用之前存的即時狀態或動作不交回：清單與讀回寫了程式算的事實
        （什麼時候查的、即時狀態、動作的紀錄），問的是現在還是當時由模型判斷（框架討論紀錄第 43 輪；第 42 輪交回之後，模型把問之前查的當成問現在）。"""
        if self.last_reply_program:     # 第一關程式寫好的那一則（照先前的答到了；gate.py）：不是模型說的，不核對、不交回
            return None
        return self.claim_without_action(parsed) or self.own_check(parsed) or self.domain_reply_check(parsed) or self.direct_reply_check(parsed)
