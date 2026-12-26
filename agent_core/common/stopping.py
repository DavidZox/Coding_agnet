"""⏹ 中止這一回合（待辦 #144；使用者 2026-12-23：「我按送出後，沒辦法像使用gemini或是GPT claude code，再按一次中止」）。全部是程式、不叫 AI。
- 停在哪裡：叫模型的那一刻馬上停（_model：主對話與獨立 session 叫模型都走這裡）；技能等正在跑的那一個跑完、下一個不做（dispatch._exec_script 開頭的 stop_check）——
  從中間硬切會留下做到一半的狀態。
- 怎麼停：丟 Stopped。它是 BaseException：一路上的 except Exception 是處理叫不到模型、回的不能用的（再問一次、照原因說），中止不能被當成那一種。網頁的伺服器接住（web_app/server.py）。
- 停了之後（stopped）：對話裡留人說的那一句，後面系統寫「使用者中止了、做到哪裡」——接著問下一句時 AI 知道這一件沒有做完。背景的追蹤、提醒是別的執行緒，不受影響。
- 叫不到模型（ModelDown；也在 _model 認）：Ollama 沒開、位址不對、沒有這個模型、載不起來——說清楚是哪一種、怎麼修，這一回合照中止的方式收好。它不是 AI 沒答好，再問一次沒有用。
- 先問叫不叫得到（model_down；A①，框架討論紀錄第九十三次）：只問 Ollama 有哪些模型、不叫它寫字——網頁上面那一條「沒有模型」、第一關要叫 AI 之前（叫不到就由程式照手冊列按鈕，gate._gate_nomodel）。
  接在 model_check：網頁開的時候接上（web_app/server.py）；CLI、評測沒有接，照舊直接叫。
stop_event 由網頁每一回合換一個新的；沒有的（CLI、評測）照舊直接叫模型。"""
import os
import threading
import time

import httpx
import ollama

from ..records import cases
from . import prompt_files
from .config import OLLAMA_DEFAULT
from .protocol import program_message

POLL_SEC = 0.05                 # 等模型寫的時候，多久看一次有沒有按中止
RETRY_SEC = 1.0
LIST_SEC = 3                    # 問 Ollama 有哪些模型最多等幾秒：位址寫錯時不能一直等（網頁「模型」那一頁要開得了才改得回來）
REPEAT_ABORT = "token repeat limit"     # Ollama 因為模型一直重複同一段而中止：是回的不能用，不是叫不到


class Stopped(BaseException):
    """使用者按了中止。"""


class ModelDown(Exception):
    """叫不到模型；訊息是給人看的一句（哪裡不對、怎麼修）。「回的不能用就再問一次」的地方看到它要往外丟：全新的一份沒開 Ollama 時，畫面說的是「AI 沒有挑出是哪一種，
    點一個」（2026-12-23）。"""


def said_error(e):
    """錯誤寫給人看的一段：叫不到模型的已經是一句話，不寫程式的名稱；其他的寫是哪一種。"""
    return str(e) if isinstance(e, ModelDown) else f"{type(e).__name__}: {e}"


def _missing(model):
    return f"Ollama 裡沒有 {model} 這個模型。到「模型」那一頁換一個有的，或先下載：ollama pull {model}"


def _unreachable():
    return f"連不到跑模型的 Ollama（{os.environ.get('OLLAMA_HOST') or OLLAMA_DEFAULT}）。先確認它開著；它在別台的話，到「系統參數」的〈連線〉改位址"


def why_down(e, model):
    """叫模型時丟的錯 → 給人看的一句；不是叫不到的（參數、格式、模型自己寫壞的）是空的。"""
    if isinstance(e, ollama.ResponseError) and e.status_code == 404:
        return _missing(model)
    if isinstance(e, ollama.ResponseError) and e.status_code >= 500 and REPEAT_ABORT not in str(e):
        return f"Ollama 沒辦法跑 {model}（{e.error}）。換小一點的模型，或看 Ollama 的紀錄"
    if isinstance(e, (ConnectionError, httpx.TransportError)):
        return _unreachable()
    return ""


def listed_models(client=None):
    """Ollama 裡有哪些模型 → (名稱的集合, 問不到時丟的錯；問得到是 None)。只列、不叫模型寫字（網頁「模型」那一頁、model_down）。"""
    try:
        res = (client or ollama.Client(timeout=LIST_SEC)).list()
    except Exception as e:      # noqa: BLE001  位址不對、沒開、回的不是 Ollama：都是問不到
        return set(), e
    rows = res.get("models") if hasattr(res, "get") else getattr(res, "models", [])
    return {(m.get("model") or m.get("name")) if hasattr(m, "get") else getattr(m, "model", "") for m in rows or []} - {None, ""}, None


def model_down(model, client=None):
    """叫不叫得到這個模型 → 叫不到的原因（給人看的一句，跟叫的時候叫不到同一句）；叫得到是空的。只問 Ollama 有哪些模型（幾毫秒）；有這個模型、
    卻載不起來（顯示卡放不下）的要真的叫才知道，照舊在叫的時候說（ModelDown）。沒寫版本的照 Ollama 的規矩是 latest。"""
    names, err = listed_models(client)
    if err is not None:
        return _unreachable()
    return "" if model in names or f"{model}:latest" in names else _missing(model)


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
    model_check = None          # model_down（叫不叫得到模型 → 叫不到的原因）：網頁開的時候接上（web_app/server.py），第一關要叫 AI 之前先問；None 是照舊直接叫（CLI、評測）

    def _stoppable(self):
        return self.stop_event is not None and threading.current_thread() is not self._compress_thread        # 背景壓縮不是這一回合的事

    def stop_check(self):
        """按了中止就停（丟 Stopped）：叫模型、執行下一個技能之前看。"""
        if self._stoppable() and self.stop_event.is_set():
            raise Stopped

    def _model(self, **kwargs):
        """叫模型一次（參數與回應跟 ollama.chat 一樣）；叫不到的等 RETRY_SEC 再叫一次（斷一下線、正在重新啟動），還是不行丟 ModelDown。"""
        for last in (False, True):
            try:
                return self._call(**kwargs)
            except Exception as e:
                down = why_down(e, kwargs.get("model"))
                if not down:
                    raise
                if last:
                    raise ModelDown(down) from e
                time.sleep(RETRY_SEC)

    def _call(self, **kwargs):
        """能中止的時候由另一條執行緒串流收，這一條等它收完、或等到使用者按了中止（馬上丟 Stopped，不等那一條）。"""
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

    def stopped(self, down=""):
        """中止（或叫不到模型，down 是原因）之後把這一回合收好 → 給人看的那一句：做到哪裡（執行過的技能；會改變系統的也在裡面，做了就是做了）。"""
        did = [" ".join([r["skill"] or r["script"], *r["args"]]) for r in self.trajectory if r.get("kind") == "exec" and r["id"] >= (self._turn_first_id or 0)]
        done = "做到這裡：" + "；".join(did) if did else "還沒有做任何事"
        with self.messages_lock:
            if self._gate_mode is None and self.current_task:           # 第一關就停了：這一句還沒進對話
                self.messages.append({"role": "user", "content": self.current_task})
            self.messages.append(program_message(prompt_files.load("harness/reminders.md", "down" if down else "stopped", done=done)))
        self._gate_mode = self._gate_mode or ""                         # 進對話了
        self._program_reply = self._first_reply_raw = self._gate_pending = self._gate_open = self._book_done = self.domain_pending = None
        text = f"{down}。這一句{done}；好了之後再問一次。" if down else f"已中止，{done}。"
        if self._case:
            self._case.update(reply=text, flags=[cases.DOWN if down else cases.STOPPED])
        return text
