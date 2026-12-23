"""SkillAgent：把各 mixin 組合成一個類別，並定義所有狀態的初始值（__init__）與 token 計量。"""
import json
import ollama
import os
import threading
import time
from .archive import ArchiveMixin
from .cases import CaseMixin
from .compression import CompressionMixin
from .config import (
    DEFAULT_CHARS_PER_TOKEN,
    GUARD_DEFAULT,
    MAIN_THINK_DEFAULT,
    MODEL_SETTINGS_NAME,
    MAX_CHARS_PER_TOKEN,
    MIN_CHARS_PER_TOKEN,
    PROJECT_ROOT,
    PROMPTS_DIR,
    SUMMARY_MODEL,
)
from .conversation import ConversationMixin
from .direct import DirectMixin
from .dispatch import DispatchMixin
from .gate import GateMixin
from .guard import GuardMixin
from .orchestrator import DomainMixin
from .perf import PerfMixin
from .prompt import PromptMixin
from .pushed import PushedMixin
from .stopping import StopMixin
from .tool_summary import ToolSummaryMixin
from .tool_use_index import ToolUseIndexMixin
from .trajectory import TrajectoryMixin
from .turn_guard import TurnGuardMixin


class SkillAgent(ConversationMixin, PromptMixin, DispatchMixin, GuardMixin,
                 ToolSummaryMixin, ToolUseIndexMixin, ArchiveMixin, TrajectoryMixin, CompressionMixin,
                 PerfMixin, TurnGuardMixin, DomainMixin, PushedMixin, DirectMixin, GateMixin, CaseMixin, StopMixin):
    def __init__(self, model="gemma4:e4b", max_history=None, summary_model=None):
        # max_history：訊息「則數」滑動視窗，預設停用（None）。上下文大小統一以 token 門檻
        # （TOKEN_THRESHOLD）觸發壓縮歸檔；這個參數只保留作為極端情境的保險絲，需要時再開。
        # summary_model：壓縮摘要與工具摘要這兩種獨立 session 用的模型，預設與主模型相同；
        # 可用環境變數 AGENT_SUMMARY_MODEL 指定（見檔尾 SUMMARY_MODEL 說明）。
        self.model = model
        self.begin_turn()   # 卡住偵測與「沒執行卻說做完」的回合計數（turn_guard.py）
        self.summary_model = summary_model or SUMMARY_MODEL or model
        # 沒有另外指定摘要模型時，摘要模型「跟著主模型」：Web Console 換主模型時一起換（不會多載一個模型）
        self._summary_follows_main = not (summary_model or SUMMARY_MODEL)
        # 主對話的 thinking 模式（Ollama 的 think 參數；模型不支援時不送，見 model_caps.think_arg）。思考內容放在 last_thinking 給畫面看
        self.main_think = MAIN_THINK_DEFAULT
        self.last_thinking = ""
        self.script_dir = PROJECT_ROOT
        self.base_path = os.path.join(self.script_dir, "skills_system")
        self.index_file = os.path.join(self.base_path, "SKILLS.md")
        self.memory_file = os.path.join(PROMPTS_DIR, "Memory.md")

        # 預設工作目錄以程式所在位置為準，不寫死機器特定路徑
        self.current_cwd = self.script_dir
        self.container_cwd = ""
        # 目標容器：容器相關技能預設操作的容器，預設空。跟工作目錄同一套機制——run_tool 以環境變數
        # TARGET_CONTAINER 傳給腳本（省略容器名稱時用它），腳本成功操作某容器後在輸出末行印
        # [TARGET_CONTAINER] <名稱>，_sync_state_from_tool_output 同步回來（比照 cd 的 [CWD_CHANGED]）。
        # 所以它等於「最近一次成功操作的容器」；docker_open 用來刻意選定／切換。system prompt 的
        # Current Agent State 讓模型直接用、不再問使用者要看哪個容器；Web Console 狀態列顯示。
        self.target_container = ""

        # 目前已確認的 ROS 2 Workspace。
        # Workspace 必須與容器綁定，不能把容器 A 的路徑直接套用到容器 B。
        # 尚未確認時，兩個欄位皆為空字串。
        self.current_ros2_workspace = {
            "container": "",
            "path": "",
        }

        self.messages = []
        self.max_history = max_history

        # 🛡️ 執行前關卡
        self.guard_enabled = GUARD_DEFAULT

        if not os.path.exists(self.index_file):
            raise FileNotFoundError(f"找不到技能索引：{self.index_file}")

        # 技能規格文件（OKF：Open Knowledge Format）目錄，每個技能一份 tools/<name>.md
        self.tools_dir = os.path.join(self.base_path, "tools")

        # =========================
        # 🧠 Token Tracker（真實 token 尺度，見檔尾 NUM_CTX / TOKEN_THRESHOLD 說明）
        # =========================
        self.total_user_tokens = 0
        self.total_ai_tokens = 0
        self.total_tool_tokens = 0
        self.chars_per_token = DEFAULT_CHARS_PER_TOKEN  # 字元→token 校準比，每次 ask_ai 後用 prompt_eval_count 更新
        self.last_prompt_tokens = None   # 最近一次 ask_ai 由 Ollama 回報的完整 prompt token 數（精確）
        self.last_prompt_chars = None    # 該次 prompt 的字元數，之後用來估算增量
        self.last_eval_tokens = None     # 最近一次 ask_ai 產生的 token 數（精確）
        self.auto_compressed = False     # 最近一次 ask_ai 呼叫前是否因超過門檻而自動壓縮（供 UI 顯示）
        self.last_tail_chars = 0         # 最近一次送出時動態區（build_state_tail）的字元數，context_tokens 估算用
        self._tokenize_unavailable = False

        # ⏱️ 模型呼叫耗時（perf.py）：主對話呼叫前 system prompt 有沒有變、歷史有沒有被改寫、中間跑了幾次獨立 session
        self.perf_calls = []
        self.last_perf = None
        self._side_calls_since_main = 0
        self._last_main_sys_hash = None
        self._history_rewritten = False

        # 🧠 長期記憶載入狀態（load_long_term_memory）：超過上限沒載入的條目數，與待送給 UI 的提醒
        self.memory_dropped = 0
        self._memory_warning = None

        # =========================
        # 🎯 Sticky Objective
        # =========================
        self.sticky_objective = None

        # =========================
        # 📌 使用者最近說的話（任務線）
        # current_task 是最新一句、task_history 是連同它在內最近 3 句原話，每次使用者送出新訊息時由
        # set_current_task 更新，/clear 時清空。給獨立 session（summarize_tool_result、_result_recall）當
        # 「使用者的目標」的一部分（與 sticky_objective 一起，見 _build_task_anchor_text）。
        # =========================
        self.current_task = None
        self.task_history = []          # 最近 TASK_HISTORY_KEEP 則使用者任務訊息（舊→新），見 set_current_task／_build_task_anchor_text
        self._user_said = []            # 使用者每句話與時間（最多 200 則），壓縮時逐字保留原話用（_keep_user_words）
        self.last_result_id = None      # 最近一次 run_tool 存檔的結果編號（regard 規格載入時為 None），供摘要附註與 UI 顯示
        self.last_result_file = None
        self.last_receipt = None        # 最近一次執行的腳本寫的收據（dispatch._exec_script；沒有寫收據的腳本是 None）

        # =========================
        # 🗜️ 滾動摘要與背景壓縮（雙水位線，見檔尾 SOFT_TOKEN_THRESHOLD / KEEP_RECENT_TOKENS 說明）
        # rolling_summary：最新一份「融合摘要」，get_system_prompt 每次注入；每次壓縮都是
        #   「上一份摘要 + 這次要壓的訊息 → 新的一份」，system prompt 只帶一份而不是最近 5 個檔案。
        #   啟動時從 logs/ 最新的 summary_*.md 載入，作為跨 session 的延續。
        # messages_lock：保護 self.messages 的快照與整批替換（背景壓縮執行緒會用到）。
        # =========================
        # user_words：被壓縮掉的對話裡使用者的原話（程式逐字保留，不交給摘要模型改寫）；conversation_archives：
        # 被壓縮的對話片段存檔編號。兩者跟滾動摘要一起從最新一份 summary_*.json 接回（_load_latest_summary_state）。
        (self.rolling_summary, self.user_words, self.user_words_dropped,
         self.conversation_archives) = self._load_latest_summary_state()
        self.messages_lock = threading.RLock()
        self._compress_thread = None          # 進行中的背景壓縮執行緒（/parallel_cal on 時才會有）
        self._compress_state_lock = threading.Lock()
        self._notices = []                    # 背景壓縮完成／失敗的通知，下一次互動時顯示
        # 🗺️ 交辦（orchestrator.py）：領域清單的快取（檔案改了才重讀）、領域 session 停在確認關卡要問使用者的事（程式轉問、接回）
        self._domain_cache = None
        self.domain_pending = None
        self._reset_domain_turn()           # 這一回合交辦的紀錄（set_current_task 的 begin_turn 也會歸零）
        self.last_compression = None          # 最近一次壓縮的統計（檔名、則數、摘要 token 數）
        self.last_tool_summary = None         # 最近一次工具回傳任務導向摘要的統計（structured／input_tokens／omitted_chars…）

        # =========================
        # 🧭 操作軌跡：run_tool 每執行一支腳本就記一筆（指令、參數、當時的 cwd、成功／失敗、輸出開頭、存檔編號），
        #   另有 kind="boundary" 的起點記錄（/clear）；同時追加到 logs/trajectory.jsonl（跨 session 的稽核記錄）。
        # =========================
        self.session_id = time.strftime("%Y%m%d_%H%M%S")
        self.trajectory = []
        # 編號跨 session 全域遞增：從既有存檔（logs/tool_results/）的最大編號續編。純數字的 #16 才能在任何一次啟動
        # 都指到同一份存檔——工具使用檢索清單（_tool_use_index_block）就是靠這個讓模型只需要抄編號、不必抄檔名。
        # 配號走 _next_id（上鎖：背景壓縮也會為被壓縮的對話片段配號）。
        self._id_lock = threading.Lock()
        self.trajectory_seq = self._max_archived_id()

        self.last_reply_retry = None  # 最近一次 ask_ai 是否因「空白回覆」或「寫到長度上限被截斷」自動重試過（給 UI 顯示的說明），見 ask_ai
        self.last_reply_program = False  # 最近一次 ask_ai 回的是第一關程式寫好的那一則（不是模型說的：reply_check 不核對）
        # 執行中回報進度的 callback（Web 執行工具時設定，把提煉、領域 session、低階執行器的進度推到右欄；CLI 直接 print）
        self.progress_callback = None
        # 在網頁的背景跑的技能（規格寫了 background：追蹤、提醒；direct.run_background）：網頁登記 名字 → 那一段（web_app/track.py 的 register）；
        # 它們給網頁畫的事件先放在 _ui_events（網頁在這一輪結束時拿出來，pop_ui_events）；background_status 是背景的每一行（在追的、在等的提醒、
        # 最近的通知；對話知識拓樸的〈在追的〉〈通知〉，gate.map_sources——主對話的動態區只有目錄，內容挑了問先前的才載入）。CLI 都沒有。
        self.background_skills = {}
        self._ui_events = []
        self.background_status = None
        # 第一關（gate.py；〈role〉第三版）：這一回合的做法（直接回、照地圖回、自己做、交辦；沒經過第一關是 None）、程式寫好的那一則（照欄位寫的
        # 交辦單、照先前的答到了；ask_ai 先回它）、主 session 的第一次回覆能用的（一般對話、自己做；ask_ai 先回它，不再叫一次）、答案要打開的
        # 存過的結果（#編號，主模型接手）、列了按鈕在等人按的那一題、先查讀到的各領域的名單（這一句的）、等滿了還讀不到的先不再等到什麼時候
        self._gate_mode = None
        self._program_reply = None
        self._first_reply_raw = None
        self._gate_open = None
        self._gate_pending = None
        self._gate_listed = {}
        self._roster_quiet = {}
        self._task_looked = ""      # 交給領域 session 時另外寫的「名字是什麼」（先查到的；沒經過第一關、沒有名字是空的）
        self._task_sides = None     # 這一句說到兩個地方的東西（gate._gate_sides 的結果）：領域 session 核對出處用
        self._task_home = None      # 第一關只挑了一個領域：{domain, found, lost, whole}——領域 session 先照那個領域的手冊做（domain_session._book）
        self._book_done = None      # 這一回合照手冊做、直接回給人了：{domain, goal, asks, tried}——答案下面的「不是問這個」用（gate.book_button）
        self._task_tried = None     # 人按了「不是問這個」：剛剛照手冊那一次的經過，交給領域 session（它的【上一次的經過】）
        # 說過的話是幾點查的（〈時效〉；gate.told_add）：{回覆: {at: 秒, domain: 哪個領域查的}}，只記會變的；_told_from 是這一則照的那幾行的（照先前的答時第一關設）
        self._told = {}
        self._told_from = None

    # ---------------------------------------------------------------- 🧠 主對話的模型與 thinking（Web Console 的「🧠 模型」）
    def set_main_model(self, model):
        """換主對話的模型；下一次呼叫開始生效。摘要模型原本跟著主模型的話一起換。"""
        model = (model or "").strip()
        if not model:
            raise ValueError("模型名稱是空的")
        self.model = model
        if self._summary_follows_main:
            self.summary_model = model
        return model

    def model_settings_file(self):
        return os.path.join(self.script_dir, "logs", MODEL_SETTINGS_NAME)

    def save_model_settings(self):
        path = self.model_settings_file()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"main": self.model, "main_think": bool(self.main_think)}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    def load_model_settings(self, available=None):
        """logs/model_settings.json：使用者在畫面上設定過的主對話模型與 thinking。畫面上的設定比環境變數優先（那是使用者最後一次
        明確的選擇）；存的模型已經不在 Ollama 裡（available 有給時才檢查）就不套用。回傳說明文字（沒有套用任何東西時回 None）。"""
        try:
            with open(self.model_settings_file(), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        notes = []
        model = data.get("main")
        if model and model != self.model:
            if available is not None and model not in available:
                notes.append(f"上次設定的主對話模型 {model} 不在 Ollama 裡，改用 {self.model}")
            else:
                self.set_main_model(model)
                notes.append(f"主對話模型：{model}（上次的設定）")
        if isinstance(data.get("main_think"), bool):
            self.main_think = data["main_think"]
        return "；".join(notes) or None

    def count_tokens(self, text: str) -> int:
        """估算一段文字的 token 數（真實 token 尺度）。

        Ollama 目前沒有 tokenize API（Python 套件與伺服器皆無），無法對任意文字精確計數，
        這裡用「字元數 ÷ chars_per_token」估算。chars_per_token 會在每次 ask_ai 之後，用
        Ollama 回報的 prompt_eval_count 對整個 prompt 重新校準（見 _record_usage），所以
        使用者輸入、工具回傳的估算尺度跟模型實際計算一致（中文為主的內容實測約 1.8～1.9
        字元/token，舊版寫死的 ÷4 會低估一半以上）。若未來 ollama 套件提供 tokenize()
        會優先使用。"""
        if not text:
            return 0
        if not self._tokenize_unavailable:
            tokenize = getattr(ollama, "tokenize", None)
            if tokenize is None:
                self._tokenize_unavailable = True
            else:
                try:
                    return len(tokenize(model=self.model, prompt=text))
                except Exception:
                    self._tokenize_unavailable = True
        return max(1, round(len(text) / self.chars_per_token))

    def _messages_chars(self) -> int:
        """目前要送出的字元數：self.messages 加上動態區（不寫進 messages，用上一次送出時的大小估）。"""
        return sum(len(m['content']) for m in self.messages) + (self.last_tail_chars or 0)

    def context_tokens(self) -> int:
        """目前主對話（system prompt + 全部 messages）的 token 數，真實尺度。

        剛呼叫完模型時，以 Ollama 回報的 prompt_eval_count 為基準（精確，含 chat 模板；
        prompt cache 命中時仍回報完整值，已實測），之後每加入一則訊息就用校準比估算增量
        加上去；還沒呼叫過模型（或剛壓縮過）時整段用校準比估算。"""
        chars = self._messages_chars()
        if self.last_prompt_tokens is not None and self.last_prompt_chars is not None:
            delta = chars - self.last_prompt_chars
            return max(0, self.last_prompt_tokens + round(delta / self.chars_per_token))
        return round(chars / self.chars_per_token)


    def _record_usage(self, response, sent_messages=None):
        """用 Ollama 回應的精確計量更新校準與狀態：
        prompt_eval_count = 這次送出的完整 prompt token 數，eval_count = 這次產生的 token 數。
        sent_messages 是這次實際送出的訊息快照；背景壓縮可能在呼叫期間改動 self.messages，
        校準比必須用「真正送出的那份」的字元數來算。"""
        get = getattr(response, "get", None)
        prompt_tokens = get('prompt_eval_count') if get else None
        eval_tokens = get('eval_count') if get else None
        if sent_messages is not None:
            chars = sum(len(m['content']) for m in sent_messages)
        else:
            chars = self._messages_chars()
        if prompt_tokens and chars:
            self.last_prompt_tokens = int(prompt_tokens)
            self.last_prompt_chars = chars
            ratio = chars / prompt_tokens
            if MIN_CHARS_PER_TOKEN <= ratio <= MAX_CHARS_PER_TOKEN:
                self.chars_per_token = ratio
        self.last_eval_tokens = int(eval_tokens) if eval_tokens else None

    def last_ai_tokens(self, text: str) -> int:
        """最近一次 ask_ai 產生內容的 token 數：優先用 Ollama 回報的 eval_count（精確），沒有才估算。"""
        return self.last_eval_tokens if self.last_eval_tokens is not None else self.count_tokens(text)
