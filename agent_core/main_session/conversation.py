"""ConversationMixin：對話與主模型呼叫——set_current_task（任務線）、/clear、ask_ai（動態區、空白回覆重試）、_main_json（第一關在同一段對話裡叫主 session）。"""
import hashlib
import json
import time
from ..common import prompt_files
from ..common.config import NUM_CTX, TASK_HISTORY_KEEP
from .gate import DIRECT
from ..common.model_caps import think_arg, thinking_text
from ..common.protocol import PROGRAM_ROLE, action_text, drop_cut, parse_agent_reply, program_message
from ..common.schemas import agent_reply_schema
from ..common.stopping import ModelDown


class ConversationMixin:

    def set_current_task(self, text):
        """使用者送出新任務（或回答追問）時呼叫：current_task 是最新一句、task_history 保留最近幾句當任務線；
        另外記下說話的時間（_user_said），壓縮時逐字保留使用者原話（_keep_user_words）要用。"""
        self.current_task = text
        self.begin_turn()         # 新的回合：卡住偵測與「沒執行卻說做完」的計數歸零（turn_guard.py）
        self._gate_mode = self._program_reply = self._gate_open = self._first_reply_raw = None    # 這一回合的做法由第一關重新設（gate.start_turn）
        self._task_looked, self._task_sides, self._task_home, self._told_from = "", None, None, None
        self._task_tried = self._book_done = None
        if text:
            self.task_history = (self.task_history + [text])[-TASK_HISTORY_KEEP:]
            self._user_said.append({"ts": time.strftime("%m-%d %H:%M"), "text": text})
            del self._user_said[:-200]

    def reset_conversation(self):
        if self.domain_pending:     # /clear 時領域 session 還在等使用者確認：取消（紀錄寫明使用者取消），不再接著做
            self.cancel_domain(follow=False)
        self.begin_turn()
        self.current_task = None  # /clear：避免舊任務敘述殘留誤導下一次的摘要 session
        self.task_history = []
        self._told, self._gate_used = {}, set()
        self.add_trajectory_boundary("clear")  # 軌跡本身保留（/trajectory 仍看得到），只記一個起點
        self.transcript_begin()                # 原始紀錄換一份（records/transcript.py；舊的那一份留著）
        # 原地替換而不重綁 list：背景壓縮執行緒若正在對舊 list 做原地刪除，不會操作到已被丟棄的物件
        with self.messages_lock:
            self.messages[:] = [{'role': 'system', 'content': self.get_system_prompt()}]

    def _truncate_memory(self):
        """訊息「則數」滑動視窗，預設停用（max_history=None）。啟用時超過則數會直接丟棄最舊訊息、
        不摘要不歸檔，與 token 觸發的 compress_context_to_file 是不同邏輯，只當保險絲用。"""
        if self.max_history and len(self.messages) > self.max_history + 1:
            print(f"⚠️  [記憶優化] 啟動滑動視窗（保留 {self.max_history} 筆）")
            with self.messages_lock:
                self.messages[:] = [self.messages[0]] + self.messages[-self.max_history:]

    def _with_state_tail(self, snapshot):
        """送出快照的最後一則訊息後面接上動態區（build_state_tail：工作目錄、Objective、檢索清單最新一筆、先前的東西的目錄）。
        只改這次送出的副本，不寫進 self.messages：下一輪動態區換新的，歷史本身一個字都沒變，Ollama 的 KV cache
        從 system prompt 一路命中到上一則訊息。跟 Claude Code 把 <system-reminder> 接在最新訊息後面同一種做法；
        接在同一則訊息裡（不另開一則），小模型才不會把狀態當成要回應的對象。最後一則是程式的話（program_message：交回重挑、再問一次…）
        就接在它後面；最後一則是 AI 的（很少）另開一則系統的。"""
        tail = self.build_state_tail()
        self.last_tail_chars = len(tail) + 2
        if snapshot and (snapshot[-1]['role'] == 'user' or (len(snapshot) > 1 and snapshot[-1]['role'] == PROGRAM_ROLE)):
            snapshot[-1] = {**snapshot[-1], 'content': snapshot[-1]['content'] + "\n\n" + tail}
        else:
            snapshot.append(program_message(tail))
        return snapshot

    def ask_ai(self):
        if self._program_reply:       # 第一關程式寫好的這一則（gate.start_turn：挑到領域照欄位寫的交辦單、照先前的答到了），不叫模型
            raw, self._program_reply = self._program_reply, None
            self.last_eval_tokens, self.last_reply_retry, self.auto_compressed, self.last_reply_program = 0, None, False, True
            return raw
        self.last_reply_program = False
        if self._first_reply_raw:     # 主 session 這一句的第一次回覆（gate.start_turn 叫的、照它挑的做；一般對話、自己做能用的），不再叫一次
            raw, self._first_reply_raw = self._first_reply_raw, None
            self.last_reply_retry = None
            return raw
        try:
            with self.messages_lock:
                if self.messages and self.messages[0]['role'] == 'system':
                    self.messages[0]['content'] = self.get_system_prompt()

            self._truncate_memory()

            # 硬水位：呼叫模型前的最後一道檢查（唯一的硬水位檢查點）。使用者貼了一大段文字或工具
            # 回傳剛加入之後就直接送模型，這裡確保壓縮一定發生在 Ollama 於 num_ctx 處靜默截斷之前。
            # 軟水位（回合結束後順手壓縮）在 after_turn_compression。
            self.auto_compressed = self.ensure_context_budget()

            # 送出的是快照：背景壓縮執行緒可能在這次呼叫期間原地修改 self.messages，
            # 校準（_record_usage）也必須以真正送出的這份為準。動態區只接在快照上。
            with self.messages_lock:
                snapshot = self._with_state_tail(list(self.messages))

            self.last_reply_retry = None
            raw_content, eval_tokens = self._chat_once(snapshot)
            spent, notes = [eval_tokens], []

            # 空白回覆的自動重試：合法 JSON、reply 是空字串、action 是 null。實測成因是 thought／reply 的文字裡
            # 出現英文雙引號（例如想寫 關鍵字是 "scheduler"），在 JSON 字串裡它就是「字串結束」，文法接著只允許
            # , "reply":，模型被迫給空字串與 null，思考看起來像被截斷。這種回覆對使用者沒有任何用處，
            # 重試一次並附上暫時的提醒（只放進這次送出的快照，不進 self.messages，歷史裡不會留下壞範例）。
            parsed = parse_agent_reply(raw_content)
            if parsed["valid"] and not parsed["reply"] and not parsed["action"]:
                tail = parsed["thought"][-30:].replace("\n", " ")
                nudge = program_message(prompt_files.load(
                    "harness/reminders.md", "empty_reply",
                    cut=prompt_files.load("harness/reminders.md", "empty_reply_cut", tail=tail) if tail else ""))
                raw_content, eval_retry = self._chat_once(snapshot + [nudge])
                spent.append(eval_retry)
                parsed = parse_agent_reply(raw_content)
                still_blank = parsed["valid"] and not parsed["reply"] and not parsed["action"]
                notes.append("⚠️ 模型第一次回覆為空白（thought 疑似被英文雙引號提前截斷），已自動重試一次"
                             + ("，重試後仍為空白。" if still_blank else "。"))

            # 寫到字串上限被截斷（REPLY_*_CHARS；輸出失控，例如在參數裡一直重複同一段）：這一次不執行，重問一次並附暫時的提醒（同上，只放進
            # 快照）；還是被截斷就 drop_cut——截斷的動作不執行，存進對話的是不含截斷參數的 JSON（第 5 步 5-1 的評測：沒有上限時一次寫兩萬多個
            # token、JSON 解析不了，整段當成回覆、回合結束）
            if parsed["cut"]:
                fields = "、".join(parsed["cut"])
                nudge = program_message(prompt_files.load("harness/reminders.md", "reply_cut", fields=fields))
                raw_content, eval_retry = self._chat_once(snapshot + [nudge])
                spent.append(eval_retry)
                parsed = parse_agent_reply(raw_content)
                still = parsed["cut"]
                if still:
                    _, raw_content = drop_cut(parsed)
                dropped = bool({"command", "args"} & set(still))
                notes.append(f"⚠️ 模型的回覆寫到長度上限被截斷（{fields}），已自動重試一次"
                             + (("；重試後還是被截斷" + ("，這一次的動作不執行。" if dropped else "。")) if still else "。"))

            if len(spent) > 1:
                self.last_eval_tokens = sum(x or 0 for x in spent)  # 幾次呼叫的產出都算這一輪的 AI tokens
            self.last_reply_retry = "\n".join(notes) or None
            return raw_content

        except ModelDown:
            raise
        except Exception as e:
            return f"Ollama 連線錯誤: {e}"

    def _main_json(self, extra, schema, check, again, then=None, tries=2):
        """主 session 在同一段對話裡回一次 JSON（第一次回覆、交回重挑、照先前的答、按了領域寫 goal；agent_core/main_session/gate.py）：照 ask_ai 的做法（system
        prompt 換新、上下文的水位、動態區接在最後一則）送出對話＋extra（extra 不寫進對話）；check(物件) → 用得到的或丟 ValueError；不能用再問一次
        （接上這一次的原文與 again(為什麼)——程式的話，角色是系統：program_message；then 是再問的那一次換的格式，沒給照舊；最多 tries 次）→ (用得到的或 None, 最後的錯,
        每一次 {messages（送出的全文）, raw, error, ms}, 全部花多久（毫秒）)。"""
        with self.messages_lock:
            if self.messages and self.messages[0]['role'] == 'system':
                self.messages[0]['content'] = self.get_system_prompt()
        self._truncate_memory()
        self.auto_compressed = self.ensure_context_budget()
        calls, got, err, t_all = [], None, None, time.time()
        for _ in range(tries):
            t0, raw, err = time.time(), "", None
            with self.messages_lock:
                snapshot = self._with_state_tail(list(self.messages) + list(extra))
            try:
                raw, _ = self._chat_once(snapshot, schema)
                got = check(json.loads(raw))
            except ModelDown:
                raise
            except Exception as e:   # noqa: BLE001  對不到（手冊〈對不到〉）：再問一次
                err = f"{type(e).__name__}: {e}"
            calls.append({"messages": snapshot, "raw": raw, "error": err, "ms": round((time.time() - t0) * 1000)})
            if got:
                break
            extra, schema = list(extra) + [{"role": "assistant", "content": raw or "（沒有回）"}, program_message(again(err))], then or schema
        return got, err, calls, round((time.time() - t_all) * 1000)

    def _chat_once(self, snapshot, schema=None):
        """呼叫一次主模型，回傳 (回覆原文, 這次產出的 token 數)。schema：回覆的格式（沒給是這一回合後面的回覆 agent_reply_schema；第一關的
        第一次回覆、照先前的答、寫 goal 由 _main_json 給）。
        Ollama 的獨立 thinking 模式預設關閉：Ollama 會把推理過程放進 message.thinking 欄位，打開時模型有時會把整個決策都留在
        thinking 裡，導致 content 回傳空字串（空白回覆會自動重試一次，見 ask_ai）。使用者可以在 Web Console 的「🧠 模型」打開
        （self.main_think；模型不支援 thinking 時不送，見 model_caps.think_arg）。
        num_ctx：若不指定，Ollama 會用內建預設值（4096）而非模型實際支援的上限，對話還沒到我們的門檻
        Ollama 就已經在背後截斷最舊的內容；這裡統一用 NUM_CTX（各水位與它同一尺度）。
        每次呼叫記一筆 perf.jsonl（_perf_record）：system prompt 跟上一次比有沒有變、歷史有沒有被清除或壓縮改寫、
        中間跑了幾次獨立 session——這三件事決定 KV cache 能命中多少，prompt_ms 會反映出來。"""
        t0 = time.time()
        response = self._model(
            model=self.model,
            messages=snapshot,
            # 回覆協議：{thought, reply, action}（同一回合後面的回覆；agent_core/main_session/gate.py）：挑了「一般對話」的不能用技能；這一回合交辦過才可以再交辦；
            # 有領域的報告時多 answers（依報告回答，4-2）
            format=schema or agent_reply_schema(bool(self._domain_turn["tasks"]), len(self.domain_items()), tools=self._gate_mode != DIRECT),
            options={'temperature': 0.2, 'num_ctx': NUM_CTX},
            think=think_arg(self.model, getattr(self, "main_think", False))   # 預設關（見上）；使用者可以在畫面上打開
        )
        self.last_thinking = thinking_text(response)   # 開了 thinking（或關不掉的模型）時的思考內容，畫面另外顯示，不進對話
        sys_text = snapshot[0]['content'] if snapshot and snapshot[0]['role'] == 'system' else ""
        sys_hash = hashlib.sha1(sys_text.encode("utf-8")).hexdigest()[:12]
        self._perf_record(
            "main", response, self.model, wall_ms=round((time.time() - t0) * 1000, 1),
            system_changed=None if self._last_main_sys_hash is None else sys_hash != self._last_main_sys_hash,
            history_rewritten=self._history_rewritten, side_calls_before=self._side_calls_since_main,
            tail_chars=self.last_tail_chars, messages=len(snapshot),
        )
        self._last_main_sys_hash = sys_hash
        self._history_rewritten = False
        self._side_calls_since_main = 0
        self._record_usage(response, snapshot)
        raw_content = response['message']['content'].strip()
        if "<thought>" in raw_content:
            raw_content = raw_content.split("</thought>")[-1].strip()
        elif "...done thinking." in raw_content:
            raw_content = raw_content.split("...done thinking.")[-1].strip()
        return raw_content, self.last_eval_tokens

    def parse_reply(self, raw):
        """ask_ai() 的原始回覆 → {"thought", "reply", "action", "valid"}（見 parse_agent_reply）。"""
        return parse_agent_reply(raw)

    @staticmethod
    def format_reply_for_console(parsed):
        """CLI 顯示：思考（有才印）、給使用者的文字、以及這輪要執行的 action（有才印）。"""
        lines = []
        if parsed["thought"]:
            lines.append(f"💭 {parsed['thought']}")
        lines.append(parsed["reply"] or ("（本輪沒有文字回覆）" if parsed["action"] else "（空白回覆）"))
        if parsed["action"]:
            lines.append(f"▶ action: {action_text(parsed['action'])}")
        if not parsed["valid"]:
            lines.append("⚠️ 模型輸出不是合法的 JSON 回覆，已降級為純文字顯示，本輪不執行任何指令。")
        return "\n".join(lines)
