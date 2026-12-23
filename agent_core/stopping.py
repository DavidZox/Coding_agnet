"""⏹ 中止這一回合（待辦 #144；使用者 2026-12-23：「我按送出後，沒辦法像使用gemini或是GPT claude code，再按一次中止」）。全部是程式、不叫 AI。
- 停在哪裡：叫模型的那一刻馬上停（_model：主對話與獨立 session 叫模型都走這裡）；技能等正在跑的那一個跑完、下一個不做（dispatch._exec_script 開頭的 stop_check）——
  從中間硬切會留下做到一半的狀態。
- 怎麼停：丟 Stopped。它是 BaseException：一路上的 except Exception 是處理叫不到模型、回的不能用的（再問一次、照原因說），中止不能被當成那一種。網頁的伺服器接住（web_app/server.py）。
- 停了之後（stopped）：對話裡留人說的那一句，後面系統寫「使用者中止了、做到哪裡」——接著問下一句時 AI 知道這一件沒有做完。背景的追蹤、提醒是別的執行緒，不受影響。
stop_event 由網頁每一回合換一個新的；沒有的（CLI、評測）照舊直接叫模型。"""
import threading

import ollama

from . import cases, prompt_files
from .protocol import program_message

POLL_SEC = 0.05                 # 等模型寫的時候，多久看一次有沒有按中止


class Stopped(BaseException):
    """使用者按了中止。"""


def collect(parts, stop):
    """串流收回來的每一段 → 跟不串流一樣的一份（回覆、思考各自接起來，計量在最後一段）；按了中止就關掉連線（Ollama 看到斷線就不再寫）、回 None。本來就是整份的照原樣回。"""
    if hasattr(parts, "get"):
        return parts
    text, think, last = [], [], {}
    for last in parts:
        if stop.is_set():
            parts.close()
            return None
        text.append(last["message"].get("content") or "")
        think.append(last["message"].get("thinking") or "")
    return {**dict(last), "message": {"role": "assistant", "content": "".join(text), "thinking": "".join(think)}}


class StopMixin:
    stop_event = None           # threading.Event：網頁按了中止就設；None 是不能中止（CLI、評測）

    def _stoppable(self):
        return self.stop_event is not None and threading.current_thread() is not self._compress_thread        # 背景壓縮不是這一回合的事

    def stop_check(self):
        """按了中止就停（丟 Stopped）：叫模型、執行下一個技能之前看。"""
        if self._stoppable() and self.stop_event.is_set():
            raise Stopped

    def _model(self, **kwargs):
        """叫模型一次（參數與回應跟 ollama.chat 一樣）。能中止的時候由另一條執行緒串流收，這一條等它收完、或等到使用者按了中止（馬上丟 Stopped，不等那一條）。"""
        if not self._stoppable():
            return ollama.chat(**kwargs)
        self.stop_check()
        stop, box, done = self.stop_event, {}, threading.Event()

        def work():
            try:
                box["got"] = collect(ollama.chat(stream=True, **kwargs), stop)
            except BaseException as e:      # noqa: BLE001  交回叫的那一條執行緒丟
                box["error"] = e
            done.set()
        threading.Thread(target=work, name="model-call", daemon=True).start()
        while not done.wait(POLL_SEC):
            self.stop_check()
        self.stop_check()
        if "error" in box:
            raise box["error"]
        return box["got"]

    def stopped(self):
        """中止之後把這一回合收好 → 給人看的那一句：做到哪裡（執行過的技能；會改變系統的也在裡面，做了就是做了）。"""
        did = [" ".join([r["skill"] or r["script"], *r["args"]]) for r in self.trajectory if r.get("kind") == "exec" and r["id"] >= (self._turn_first_id or 0)]
        done = "做到這裡：" + "；".join(did) if did else "還沒有做任何事"
        with self.messages_lock:
            if self._gate_mode is None and self.current_task:           # 第一關就停了：這一句還沒進對話
                self.messages.append({"role": "user", "content": self.current_task})
            self.messages.append(program_message(prompt_files.load("harness/reminders.md", "stopped", done=done)))
        self._gate_mode = self._gate_mode or ""                         # 進對話了
        self._program_reply = self._first_reply_raw = self._gate_pending = self._gate_open = self._book_done = self.domain_pending = None
        text = f"已中止，{done}。"
        if self._case:
            self._case.update(reply=text, flags=[cases.STOPPED])
        return text
