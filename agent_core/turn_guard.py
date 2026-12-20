"""TurnGuardMixin：主對話一個回合裡的兩個程式把關（從 coding worker 移植過來的做法，CLI、Web、評測共用）。

1. 卡住偵測（run_tool 的外層呼叫 note_tool_result）：同一個回合裡，同樣的動作（command＋args）得到同樣的結果——
   第 REPEAT_HINT_AT 次在工具回傳後面附一句提醒（換做法，不要再重複）；第 REPEAT_STOP_AT 次設 self.stuck，回合迴圈看到就停下來
   交回使用者。同一個錯誤（同樣的動作、同樣的 [ERROR] 開頭）不管中間做了什麼，第 REPEAT_STOP_AT 次也算卡住。
   實測小模型在這種狀態下幾乎不會自己跳出來（coding worker 一直重送同一份內容、主對話一直重查同一個不存在的路徑），
   只靠步數上限（MAX_AUTO_ITERATIONS＝25）要白跑很多輪。
2. 沒有執行卻宣稱做完了（claim_without_action）：這一回合一個工具都沒有執行，回覆卻說「已重新啟動／已建立／已刪除…」，
   多半是模型以為說了就等於做了（跟 coding worker「沒有改任何檔案就回報完成」同一類）。提醒一次：要做就填 action，
   只是說明就不要說已經做了。用否定、疑問、條件句的回覆（還沒、如果、要不要…嗎）不算。
回合的起點是使用者送出新訊息（set_current_task 會呼叫 begin_turn）。
"""
import os
import re

from . import prompt_files
from .protocol import action_text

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

    def reply_check(self, parsed):
        """回答前的核對（cli、Web、主對話與維運的評測共用）：沒動作卻說做了、依交辦的報告（orchestrator.domain_reply_check）、
        沒有交辦直接回答時使用者列的編號項目都答了（orchestrator.direct_reply_check）——
        第一個沒過的回提醒的文字（呼叫端用 protocol.program_message 接進對話——程式的話，角色是系統——再問一次），都過了回 None。引用之前存的即時狀態或動作不交回：清單與讀回寫了程式算的事實
        （什麼時候查的、即時狀態、動作的紀錄），問的是現在還是當時由模型判斷（框架討論紀錄第 43 輪；第 42 輪交回之後，模型把問之前查的當成問現在）。"""
        if self.last_reply_program:     # 第一關程式寫好的那一則（照先前的答到了；gate.py）：不是模型說的，不核對、不交回
            return None
        return self.claim_without_action(parsed) or self.domain_reply_check(parsed) or self.direct_reply_check(parsed)
