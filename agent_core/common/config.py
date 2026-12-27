"""常數與環境變數：水位、門檻、檔名、標記。其他模組都從這裡取值，調設定只要看這一個檔案。
可以調的那幾個用 _env 讀：環境變數有設就用它，沒有就是寫在這裡的出廠預設。網頁的「模型」「系統參數」改過的，程式開始時先放進環境變數
（settings.py），所以也從這裡進來。"""
import os

FACTORY = {}        # 可以調的參數的出廠預設：環境變數的名稱 → 值（_env 讀的時候記下來；網頁照這一份列、恢復成這個；web_app/params.py）
_ON_OFF = {"1": True, "on": True, "true": True, "yes": True, "0": False, "off": False, "false": False, "no": False}


def _env(key, default):
    """環境變數 key 的值，照出廠預設的型別；沒有設、空的就是出廠預設（開關寫了看不懂的字也是）。"""
    FACTORY[key] = default
    text = os.environ.get(key, "").strip()
    if not text:
        return default
    return _ON_OFF.get(text.lower(), default) if isinstance(default, bool) else type(default)(text)


# 專案根目錄（prompts/、skills_system/、logs/ 所在）：agent_core/ 的上一層
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # agent_core/common/ 往上兩層
# 給模型的文字都在 prompts/（可以直接改，不用改程式；讀法見 agent_core/common/prompt_files.py，各檔案給誰見 prompts/README.md）：
# AGENT.md（主對話的 system prompt）、harness/（主對話的 system prompt
# 與動態區裡程式組的部分、程式核對後的提醒、工具結果的包裝）、summary/（滾動摘要）、extract/（工具回傳的提煉）、vision/（附圖的影像提取）
PROMPTS_DIR = os.path.join(PROJECT_ROOT, "prompts")


# =========================================================
# 🔢 Token 計量與上下文預算（全部為「真實 token」尺度）
# =========================================================
# 計量來源：
#   - AI 回覆        → Ollama 回報的 eval_count（精確）
#   - 整體上下文大小 → Ollama 回報的 prompt_eval_count（精確；快取命中時仍為完整值，已實測），
#                     兩次呼叫之間新增的訊息以校準比估算增量
#   - 使用者輸入、工具回傳 → 字元數 ÷ chars_per_token，chars_per_token 每次呼叫後用
#                     prompt_eval_count 重新校準（Ollama 沒有 tokenize API，無法精確計數）
# 下面所有門檻因此都與 num_ctx 同一尺度，可以直接比較。

# Ollama 一次請求的 context 上限。模型本身支援更長（gemma4:e4b 為 131072），這裡是為了記憶體
# 與速度自設的；主對話、壓縮摘要、工具摘要三種 session 共用同一個值。可用 AGENT_NUM_CTX 覆寫。
# 預設從 12288 提高到 32768：system prompt（AGENT.md + SKILLS.md + 記住的事 + 滾動摘要）本身約
# 3000～4000 tokens，在 12288 下佔了三成，各水位之間只剩幾百 tokens 給對話，實測兩分鐘內連壓四次、
# 每次 10～15 秒，使用上明顯遲滯。記憶體較小的設備請用環境變數設回 12288 或更低。
NUM_CTX = _env("AGENT_NUM_CTX", 32768)

# 🌊 雙水位線（dual watermark）比例，皆可用環境變數覆寫。
# 硬水位（TOKEN_THRESHOLD）：呼叫模型前的最後防線，超過一定同步壓縮（ensure_context_budget），
#   確保壓縮先於 Ollama 在 num_ctx 處的靜默截斷；剩下 25% 留給模型輸出與下一則訊息。
#   （更早的版本寫死 8000 且以「字元÷4」計量，換算真實 token 約 17000，早已超過 num_ctx，永遠來不及觸發。）
# 軟水位（SOFT_TOKEN_THRESHOLD）：回合結束後（最終答案已送出、模型閒著）若超過就順手壓縮，切點落在
#   任務邊界、不擋在下一次回覆前面（after_turn_compression）；/parallel_cal on 時改在背景執行緒做。
HARD_RATIO = _env("AGENT_HARD_RATIO", 0.75)
SOFT_RATIO = _env("AGENT_SOFT_RATIO", 0.60)
TOKEN_THRESHOLD = int(NUM_CTX * HARD_RATIO)
SOFT_TOKEN_THRESHOLD = int(NUM_CTX * SOFT_RATIO)

# low watermark：壓縮時保留最新這麼多 token 的原文（在訊息邊界切、不拆開 EXECUTE／tool result
# 這一組），其餘與上一份滾動摘要融合成新摘要。舊版固定「保留最新 2 則」，兩則可能只有 50 tokens
# 也可能 1500 tokens，銜接感不穩定。
KEEP_RATIO = 0.15
KEEP_RECENT_TOKENS = int(NUM_CTX * KEEP_RATIO)

# 軟水位的「值不值得」門檻：保留區以外可壓的舊內容少於此數時，回合結束後不壓縮——一次摘要要花
# 一次模型呼叫（10～15 秒），只為了騰出幾百 tokens 不划算；硬水位不受此限。
MIN_COMPRESS_TOKENS = max(1000, NUM_CTX // 20)

# logs/ 歸檔保留份數（summary_*.md 與同名 .json 一起計算、一起刪除）。融合摘要相鄰兩份高度重複，
# 舊檔的價值主要是被融合淘汰的歷史細節，留最近 N 份給日後的反思機制當語料即可。可用 AGENT_SUMMARY_KEEP 覆寫。
SUMMARY_ARCHIVE_KEEP = _env("AGENT_SUMMARY_KEEP", 30)

# 框架自動插入、但以 user 角色送進對話的系統訊息標記（AGENT.md「Harness Messages」有對應說明）。
# 摘要模型渲染對話時用它把這些訊息標成 [harness ...] 而不是 [user]，避免把框架的規則記成使用者偏好。
HARNESS_MARKERS = (
    "[tool result]", "[vision result]",
)


# 融合摘要的長度目標（字，寫進摘要 prompt）與模型輸出硬上限（token，num_predict），
# 讓滾動摘要不會越滾越長；輸出被硬上限截斷時 JSON 會解析失敗、退回原文，因此上限要留得夠寬。
# 舊值 600 字（約 300 tokens，不到 num_ctx 的 1%）：使用者偏好與進度搶同一個額度，多次融合後一路走樣。
# 使用者的原話另外由程式逐字保留（USER_WORDS_MAX_CHARS），摘要只需要寫歸納後的內容。
SUMMARY_MAX_CHARS = 1500
SUMMARY_MAX_PREDICT = 2500

# 🗣️ 使用者原話：被壓縮掉的對話裡，使用者說過的話由程式逐字保留在 system prompt（不交給摘要模型改寫），
# 超過總字數時丟最舊的並註明還有幾則、原文在哪個對話片段存檔。每則最多 USER_WORD_MAX_CHARS 字。
USER_WORDS_MAX_CHARS = _env("AGENT_USER_WORDS_MAX_CHARS", 2000)
USER_WORD_MAX_CHARS = 300
# 被壓縮的對話片段也存成一份工具結果存檔（同一套 #編號，可用 result_recall 取回），存檔的「腳本」欄寫這個名稱
CONVERSATION_ARCHIVE_SCRIPT = "conversation_segment"
# 對話片段在檢索清單裡跟工具回傳分開顯示（system prompt「過去的對話片段」一節），名額與保留上限也各自獨立：
# 對話片段少、價值高，不該被大量工具回傳擠出顯示視窗，也不該被工具存檔的輪替刪掉。
CONVERSATION_ARCHIVES_SHOW = _env("AGENT_CONVERSATION_ARCHIVES_SHOW", 10)
CONVERSATION_SEGMENTS_KEEP = _env("AGENT_CONVERSATION_SEGMENTS_KEEP", 100)
# 附圖的視覺分析結果也存成一份存檔（同一套 #編號，檢索清單標〔附圖分析〕、可以 result_recall），「腳本」欄寫這個名稱。
# 原圖不保存，這份文字是那次附圖唯一留下來的東西、沒辦法重跑拿回來，所以保留上限跟工具回傳分開算。
VISION_ARCHIVE_SCRIPT = "vision_extract"
VISION_RESULTS_KEEP = _env("AGENT_VISION_RESULTS_KEEP", 100)

# 🧠 使用者請它記住的事（agent_core/records/memory.py；存在 logs/<MEMORY_NAME>，只在這台）。沒說到任何東西的那幾件（例：以後都先講結論）每一次都給 AI 看，
# 總共最多 MEMORY_MAX_CHARS 字，超過丟最舊的、畫面提醒；那時候在說的每一行最多留 MEMORY_BEFORE_CHARS 字。
MEMORY_NAME = "memory.json"
MEMORY_MAX_CHARS = _env("AGENT_MEMORY_MAX_CHARS", 4000)
MEMORY_BEFORE_CHARS = 200
MEMORY_SHOW = 8             # 要拿掉哪一件：最多列幾件（最新的）

# 摘要模型（壓縮摘要與工具摘要兩種獨立 session 共用）。預設 None = 與主模型相同。
# 可用 AGENT_SUMMARY_MODEL 指定同家族的小模型以減少摘要耗時（例如 gemma3:1b）；但注意：
# (1) 統一記憶體的機器（Jetson／GB10）上 CPU 卸載省不到記憶體，只省算力；
# (2) 多載一個模型可能把主模型擠出 Ollama，重載主模型的代價遠高於一次摘要；
# (3) 摘要會進入之後每一輪的 system prompt，小模型的錯誤會累積。有足夠記憶體再考慮。
# (4) 反過來說，與主模型不同的摘要模型跑在另一個 runner 程序，/parallel_cal on 的背景摘要才會真的
#     與主對話同時推論——同一個多模態模型（gemma4）目前被 Ollama 強制單 slot，做不到。
SUMMARY_MODEL = _env("AGENT_SUMMARY_MODEL", "") or None

# /parallel_cal 的預設值（CLI 與 Web Console 啟動時的初始狀態），可用 AGENT_PARALLEL_CAL=1 開啟。
PARALLEL_CAL_DEFAULT = _env("AGENT_PARALLEL_CAL", False)

TRAJECTORY_LOG = "trajectory.jsonl"   # logs/ 下的軌跡稽核記錄（每次腳本執行一行，跨 session 追加；已 .gitignore）

# 📄 工具結果存檔：每次腳本執行的完整原始輸出都存成 logs/tool_results/<session>_<id>_<腳本>.md（key: value 檔頭 + 原文），
# 並在 index.md 記一行（編號、時間、腳本、狀態、大小、任務、摘要回答）。摘要只讀頭尾、主對話只拿重點，被省略的細節不再是黑洞：
# 模型用 result_list／result_grep／result_view 三個技能回查，不必重跑觀察型工具。技能規格文件不存（它不是執行結果）。
# 編號＝軌跡 id，啟動時從既有存檔的最大編號續編（跨 session 不重複，見 _max_archived_id），跟軌跡的稽核記錄對得上。
# 保留最近 N 個檔且總大小不超過上限，超過刪最舊的。
TOOL_RESULTS_DIRNAME = "tool_results"
TOOL_RESULTS_INDEX = "index.md"
TOOL_RESULTS_KEEP = _env("AGENT_TOOL_RESULTS_KEEP", 200)
TOOL_RESULTS_MAX_MB = _env("AGENT_TOOL_RESULTS_MAX_MB", 50.0)

# 🔎 工具使用檢索清單（logs/tool_results/tools_use_index.md）：跟 index.md 不同檔、不同用途——index.md 是
# 「每次執行都記一筆」的稽核清單，會隨 _prune_tool_results 一起被裁；這份只有真的觸發過任務導向擷取
# （summarize_tool_result／_result_recall，見 _append_tool_use_index）才會記一筆：編號、時間、session、檔名、
# 「使用者問題 x 原始輸出」的一句話關聯敘述（index_hint；被壓縮的對話片段則是 segment_hint）。描述整句照存、不截斷：
# 截斷後的「…」會把名稱和結論切掉，模型就認不出這筆跟現在的問題有關；長度改由 prompt 要求模型自己寫精簡。編號從啟動時既有存檔的最大編號續編（跨 session 不重複），
# 所以模型只要抄編號執行 result_recall 就能取回正確那份；檔名只是給人看／除錯用。這個檔案永遠只 append，
# 不隨舊存檔被裁掉而刪除對應行；get_system_prompt 只在 system prompt 尾端顯示最近 N 筆（_tool_use_index_block），
# 是「顯示視窗」不是資料上限。
TOOL_USE_INDEX_NAME = "tools_use_index.md"
TOOL_USE_INDEX_SHOW = _env("AGENT_TOOL_USE_INDEX_SHOW", 30)
# 動作的紀錄（框架討論紀錄第 42 輪）：會改狀態的工具每執行一次記一行（存檔的檔頭 memory: action），system prompt 列最近幾筆「最近執行過的動作」
ACTIONS_INDEX_NAME = "actions_index.md"
ACTIONS_SHOW = _env("AGENT_ACTIONS_SHOW", 5)
TOOL_USE_INDEX_HINT_TARGET = 60   # prompt 要求的描述長度（中文字數，一段英數路徑算 1 字）；只是給模型的目標，程式不截斷
# 看舊存檔的衍生輸出：不記進檢索清單（會跟原本那筆重複佔位，recall 到它只拿得到部分內容）
DERIVED_RESULT_SCRIPTS = {"result_grep_cmd.py", "result_view_cmd.py", "result_list_cmd.py", "result_recall_cmd.py",
                          "dispatch_context"}    # 交辦的前文：從對話取的（agent_core/domain_session/domain_session.py，框架討論紀錄第 28 輪）
TASK_HISTORY_KEEP = 3   # 任務線：摘要錨點帶最近幾則使用者訊息（使用者回答追問時，最新一句往往只是關鍵字，原本要做什麼在前一句）
TRAJECTORY_OUTPUT_HEAD = 300          # 每筆軌跡保留的輸出開頭字元數（稽核時看得出結果長什麼樣；完整的在工具結果存檔）

# 使用者角色但實為工具回傳的訊息前綴（見 _split_for_compression 的配對規則）
TOOL_RESULT_PREFIXES = ("[tool result]",)

# 工具結果訊息第二行的框架句開頭（tool_result_message）。壓縮摘要渲染時以它辨認並去掉框架句。
TOOL_RESULT_FRAME = "【系統回傳】"

# 字元→token 校準比的預設值與合理範圍。中文為主的內容實測約 1.8～1.9 字元/token。
DEFAULT_CHARS_PER_TOKEN = 1.9
MIN_CHARS_PER_TOKEN, MAX_CHARS_PER_TOKEN = 1.0, 6.0

# 單一工具回傳內容的 token 門檻：超過此值時，不把完整原始內容塞進主對話（避免一次搜尋／列目錄／
# topic 擷取的大量輸出把 context 灌爆、干擾推理），而是交給獨立的摘要 session（summarize_tool_result）
# 拿「完整原始輸出 + 使用者目標 + 這一步的目的」做任務導向擷取，主對話只收到重點；完整內容仍會顯示給
# 使用者（CLI 印出、或 Web Console 的系統/工具回傳面板）。約 1000 字元。
# （舊值 250 是「字元÷4」尺度，換成真實尺度即為 500。）
TOOL_RESULT_TOKEN_THRESHOLD = _env("AGENT_TOOL_RESULT_TOKENS", 500)

# 🧠 任務導向摘要（Task-Oriented Summarization）：超過門檻的工具回傳一律走這條路，沒有腳本自帶的豁免
# （舊版 [PASS][digest] 讓分析型輸出放寬到 1500 tokens 直接進主對話，等於由腳本決定什麼重要——已移除，
# 腳本改回傳完整資訊，重要與否交給知道任務的獨立 session 判斷）。唯一例外是技能規格文件（SKILL_DOC_PREFIX）。
# 預設開啟；/summarize off 或 AGENT_TOOL_SUMMARY=0 改回只給成功／失敗判定（不多花一次模型呼叫）。
TOOL_SUMMARY_DEFAULT = _env("AGENT_TOOL_SUMMARY", True)
# summarize_tool_result() 產生的內容固定以這個標籤開頭：CLI 據此印出、Web 據此推 🧠 卡片，讓使用者看到主對話實際收到的內容。
TOOL_SUMMARY_TAG = "[tool result - 任務導向摘要]"
# _content_for_context 退回「只給成功／失敗判定」時的固定開頭（/summarize off 或摘要 session 失敗）；UI 據此標示 AI 實際收到的是哪一種。
TOOL_REDUCED_TAG = "[tool result - 已精簡]"
# 🧩 工具回傳的提煉（agent_core/verification/extract.py；summarize_tool_result 與 result_recall 共用）：程式依原文的結構切段 → 每段一個 worker
# 摘出跟問題有關的事實（附原文的行號，程式核對名稱與數值）→ 程式列出核對過的全部、整合寫回答。放得進一段的也是一段、一個 worker。
# 全文都會讀（以前超過 16000 字只讀頭尾，中間的內容主對話永遠看不到）；每一次的切段、各段的結果、核對、整合都存在 logs/extract_jobs/<編號>/。
EXTRACT_CHUNK_CHARS = _env("AGENT_EXTRACT_CHUNK_CHARS", 8000)   # 每段最多幾個字（≈4200 tokens；worker 的輸入）
# 一次提煉最多讀幾段（≈ 8 × 8000 字）：更長的依跟問題的關係（問題裡的名稱、數字出現在哪幾段）挑，沒讀的行號範圍由程式寫進「未涵蓋」，
# 主對話可以用更具體的問題 result_recall（再挑一次）或 result_view 看那一段。模型呼叫是一個一個排隊的（Ollama 同一個模型一個 slot），段數就是等待時間。
EXTRACT_MAX_CHUNKS = _env("AGENT_EXTRACT_MAX_CHUNKS", 8)
EXTRACT_PARALLEL = _env("AGENT_EXTRACT_PARALLEL", 2)   # 同時送出幾個 worker（同一個模型時只是重疊網路與排隊）
EXTRACT_WORKER_FACTS = 12           # 每個 worker 最多摘幾條事實（寫進 prompt）
EXTRACT_EVIDENCE_CHARS = 12000      # 交給整合的「事實引用的原文」最多幾個字（超過的事實只給行號、不附原文）
# 整合寫的部分（回答、未涵蓋…）的長度目標（字，寫進 merger.md）：原文的四分之一，介於 400～1500 字；事實由程式列，不算在內（以前一次寫完的
# 提煉連事實也算在這個篇幅裡，只挑幾條，設計筆記 2.65）。工具回傳門檻 500 tokens ≈ 950 字，提煉不比原文短時直接給原文（turn._content_for_context）。
EXTRACT_SUMMARY_MIN_CHARS, EXTRACT_SUMMARY_MAX_CHARS = 400, 1500
EXTRACT_WORKER_PREDICT = 1500       # worker 輸出的 num_predict 上限（被截斷時 JSON 解析失敗，那一段記成提煉失敗、寫進未涵蓋）
EXTRACT_SYNTH_PREDICT = 2500        # 整合的 num_predict 上限
EXTRACT_JOBS_DIRNAME = "extract_jobs"
EXTRACT_JOBS_KEEP = _env("AGENT_EXTRACT_JOBS_KEEP", 500)   # 提煉的存檔只留最近幾次（每次幾十 KB：prompt 含那一段的原文）
RECALL_MAX_RECORDS = 3   # result_recall 一次最多讀幾份存檔（加起來放得進一段的合成一段、一個 worker 一起讀；同一個整合看全部）

# 🔗 低階執行器（agent_core/execution/edg.py）：有骨架的技能的圖照順序執行工具節點、執行前用腳本的 parse_args 檢查參數、照收據守門、
# 第 1 級修正（每個節點修一次）。每一次執行存在 logs/edg_jobs/<編號>/（圖、每個節點的嘗試與收據、修正的模型呼叫）。
EDG_JOBS_DIRNAME = "edg_jobs"
EDG_JOBS_KEEP = _env("AGENT_EDG_JOBS_KEEP", 300)
# 參數從前一個節點的收據帶入、一項一個實例時，一個節點最多跑幾個實例：多的不跑，節點標「沒跑完」並寫明共幾個
# （資源的上限，不是判斷的門檻：收據的項目最多 1000 筆，全部展開會跑一千次腳本）。
EDG_EACH_MAX = _env("AGENT_EDG_EACH_MAX", 50)
# 第 1 級修正用的模型；空字串＝主對話的模型。
EDG_MODEL = _env("AGENT_EDG_MODEL", "")
EDG_FIX_PREDICT = 600   # 修正的輸出（理由＋參數）的 num_predict 上限
# 有骨架的技能（agent_core/execution/composite.py）：〈回退〉的加節點重排與換技能合計最多幾次，再要就熔斷（預算，不是調來讓某一題過的門檻；
# 收斂與否另外看「加的節點是不是全都跑過」）。
MID_REPLAN_MAX = 3
# 有骨架的技能的彙整（composite.Runner._totals：照收據算的每個檔案的數量與總數）每一節最多列幾行，其他的看各節點的 #編號
# （資源的上限，同三階層的中階報告；總數照收據算全部，不受這個上限影響）。
COMPOSITE_TOTALS_LINES = 120

# 🧷 主對話與領域 session 回覆的字串上限（schemas；資源的上限，跟其他 schema 的字串一樣：小模型偶爾在字串裡一直重複同一段，
# 沒有上限時一次寫兩萬多個 token、寫到 JSON 解析不了）。Ollama（llama.cpp 的文法）只照 2000 字以內的 maxLength 截斷，
# 超過 2000 的上限不會套用（實測 1999 照截、2001 不截；schema 的其他部分照樣強制），所以上限都在 2000 以內（SCHEMA_MAX_CHARS）。
# 主對話的 reply 是給使用者的回答，可能比 2000 字長，不設上限。寫到上限＝輸出被截斷：重問一次，還是寫到上限就不執行那個動作
# （conversation.ask_ai、domain_session.DomainSession._ask、protocol.drop_cut）。
SCHEMA_MAX_CHARS = 2000
REPLY_THOUGHT_CHARS = 2000
REPLY_COMMAND_CHARS = 200
REPLY_ARGS_CHARS = 2000

# 🗺️ 交辦（agent_core/main_session/orchestrator.py、domain_session.py；docs/框架討論紀錄.md）：skills_system/DOMAIN.md 列領域（每個領域一行，
# 連到它的 SKILLS.md）與〈共用的工具〉；第一關挑到領域時程式照使用者的原話組「交辦」{"task": {"goal", "items"}}（agent_core/main_session/gate.py），
# 由領域 session 選領域、一次用一個技能做完；同一回合報告沒答到的，主模型可以在 action 再交辦一次。
DOMAIN_INDEX_NAME = "DOMAIN.md"
# 啟用哪些領域（網頁「系統參數」的〈啟用的領域〉；框架討論紀錄〈先只開放〉〈先打通〉，待辦 #153）：空的＝照 DOMAIN.md 的〈預設啟用〉（沒有那一節＝全部）、
# DOMAINS_ALL＝全部、其他是逗號隔開的領域名稱（DOMAINS_OWN＝第一關的「主 session 自己做」與它用的工具：DOMAIN.md 的〈主 session 自己的工具〉；第八十一次）。
# 關掉的，主 session 看到的跟全部打開時一樣（清單照列），AI 挑了它程式直接回沒有啟用（待辦 #158）；領域 session 不給選；它的工具誰都不能用（網頁打「/」也不執行），
# 它的名單不查（第八十一次）。預設寫在 DOMAIN.md（內容），不寫在這裡：共用的程式不寫領域的名字。
DOMAINS_ON = _env("AGENT_DOMAINS_ON", "")
DOMAINS_ALL = "all"
DOMAINS_OWN = "own"
# 第一關（agent_core/main_session/gate.py；框架討論紀錄第 5 節〈role〉，2026-12-19 定的）：主 session 的對話手冊與對話知識拓樸放在 skills_system/<CONVERSATION_DIRNAME>/，
# 檔名跟領域的一樣（HANDBOOK_NAME、MAP_NAME；待辦 #151）——主 session 不是領域：找每個領域那一份的（knowledge.files）不看這個資料夾；
# 每一句一筆存在 logs/<GATE_JOBS_DIRNAME>/（挑了什麼、為什麼、載入了什麼、用的版本；
# 規劃書第 0 節第 7 條）。拓樸的〈存過的結果〉列最近幾筆（#編號）、〈這段對話〉列最近幾句（每一句最多幾個字）；
# 背景的那幾行開頭是這幾個的算〈通知〉，其他的算〈在追的〉（agent_core/background/track.py 的 status_lines 寫的）
CONVERSATION_DIRNAME = "conversation"
GATE_JOBS_DIRNAME = "gate_jobs"
CASES_DIRNAME = "cases"               # 一句話一份（cases.py；待辦 #114）：logs/<CASES_DIRNAME>/<年月>.jsonl 與有問題的整包過程，不刪
GATE_JOBS_KEEP = _env("AGENT_GATE_JOBS_KEEP", 500)
# 名單（roster.py；框架討論紀錄〈先查〉）：每一句在 AI 看到之前，先查各領域的系統現在有沒有人說的名字——網頁的一個路由最多等幾秒；等滿了還讀不到的
# （系統沒開、連不到），接下來這幾秒的話不再等它；對不到時照實說現在有哪些，每一種最多列幾個；一個名字查一次的技能，一句最多查幾個名字（資源與版面的上限）
ROSTER_WAIT_SEC = _env("AGENT_ROSTER_WAIT_SEC", 1.0)
ROSTER_RETRY_SEC = _env("AGENT_ROSTER_RETRY_SEC", 30.0)
ROSTER_SHOW = _env("AGENT_ROSTER_SHOW", 5)
ROSTER_ASK_MAX = 3
TOLD_KEEP = 50                  # 說過的話是幾點查的（〈時效〉；gate.told_add）：最多記幾則
GATE_RECENT_RESULTS = 3
GATE_DIALOG_LINES = 6
GATE_LINE_CHARS = 300
BACKGROUND_NOTICE_HEADS = ("通知", "背景讀不到")
# 交辦的結果（報告、要確認的事）的開頭：程式整理好的，不再交給提煉（protocol.is_exempt_result）
DOMAIN_RESULT_HEAD = "[PASS] 🗺️ "
# 系統推來的事件（agent_core/background/pushed.py）：乾淨的 session 選建議的存檔在 logs/plan_jobs/
PLAN_JOBS_DIRNAME = "plan_jobs"
REMIND_JOBS_DIRNAME = "remind_jobs"   # 用說的設提醒（〈st4r2〉）：每一句一筆（選了什麼、為什麼；規劃書第 0 節第 7 條）
# 建議帶著 AI 去查與做（框架討論紀錄第 4 節〈建議帶著 AI 去查與做（草案）〉第 2 步）：推來的事件對上手冊、有「查（固定）」的選項時，AI 一次選一個
# （或已知夠了、建議都不對），程式照選項查、查到的行加進已知，最多選 PICKS_MAX 次（agent_core/background/pushed.py；存檔在 logs/plan_jobs/，kind=pick）
PICKS_MAX = 4
PICK_REASON_CHARS = 200
# 一個領域一個資料夾（skills_system/<領域>/；框架討論紀錄〈領域手冊〉，使用者 2026-12-22 同意集中）：檔名固定，程式在每個領域的資料夾找同一個檔名
# （knowledge.files），新的領域放一樣的檔名就讀得到。
# - 領域手冊：這個領域的事該怎麼做，一件事一節。兩部分：「推來的事件」（排查手冊：推來的事件先照它查，playbook.py）、「人問的事」（人用說的問、請它做的，handbook.py）
# - 知識拓樸：資料地圖（有哪些東西、記在哪、欄位的意思、跟誰有關，datamap.py）、流程卡（一個流程每一步等哪一筆紀錄，flowcards.py）、
#   字典（讀法檔的 track 寫檔名）
# - 從哪裡讀：讀法檔 <服務>.service.json（skills_system/scripts/_api_common.py 的 service_files）
HANDBOOK_NAME = "HANDBOOK.md"
MAP_NAME = "MAP.md"
FLOWS_NAME = "FLOWS.md"
# - 推來的事件表（Excel，人改；使用者第八十三次之三）：哪幾種事件算推來、推來時要問 AI 哪一題，讀的是 PUSHED_SHEET 那一張（agent_core/retrieval/pushtable.py）
PUSHED_NAME = "PUSHED.xlsx"
PUSHED_SHEET = "推來的事件"
# 推來的事件監看（框架討論紀錄第八十三～八十八次；agent_core/background/watch.py）：自動推播的開關（網頁左側「背景」；關＝不在對話裡跳通知、不叫 AI，背景照樣讀、照樣合；
# 出廠關，使用者決定才開）；說到同一個東西「差不多同時」是幾秒內（對象都結束之後也再等這麼久才算結束）；新的一件等幾秒才通知（看有沒有一起來的，Alertmanager 的
# group_wait，參考資料 R167；它的預設 30 秒，現場要快）；同一件最快幾秒更新一次（group_interval）；幾秒沒有新的收起來；對話裡開著的最多幾件（其他收成一行，看「推來的事件」那一頁）
PUSHED_AUTO = _env("AGENT_PUSHED_AUTO", False)
PUSHED_MERGE_SEC = _env("AGENT_PUSHED_MERGE_SEC", 60)
PUSHED_WAIT_SEC = _env("AGENT_PUSHED_WAIT_SEC", 5)
PUSHED_UPDATE_SEC = _env("AGENT_PUSHED_UPDATE_SEC", 10)
PUSHED_QUIET_SEC = _env("AGENT_PUSHED_QUIET_SEC", 600)
PUSHED_CHAT_MAX = _env("AGENT_PUSHED_CHAT_MAX", 5)
PUSHED_DIRNAME = "pushed"      # 監看的存檔：logs/pushed/<領域>/（state.json、每天一份結束的件）
# 推來的一件交給 AI 寫（第 4 段之 ④a，框架討論紀錄第九十三、九十四次；agent_core/background/pushed_ai.py）：開著的件照排優先，前幾件有新的題目就自動請 AI 答
# （其他寫「AI 還沒看」，按「請 AI 看這一件」才答）；出廠 0＝都不自動問、只按按鈕才答（第九十四次使用者決定：AI 答的量過答案表那一條才打開；評測自己設 3 量，
# evals/rmf_sim/incident_ai.py 的 AI_MAX）；一次最多查這一件說到的幾個東西（status_check、handbook_check 各算）；一個工作包走過的紀錄最多附最後幾筆（第九十七次）；
# 每一次存一筆在 logs/<PUSHED_AI_DIRNAME>/
PUSHED_AI_MAX = _env("AGENT_PUSHED_AI_MAX", 0)
PUSHED_LOOK_MAX = 6
PUSHED_TRAIL_LAST = 30
PUSHED_AI_DIRNAME = "pushed_ai_jobs"
# 定期檢查（框架討論紀錄第八十七、八十九次；agent_core/background/checks.py）：開關（網頁左側「背景」的「定期檢查」；關＝照樣讀、照樣比、那一頁看得到，對話裡不出；
# 出廠關）；存檔 logs/checks/<領域>/state.json；對話裡的那幾則留最近幾則。看什麼、幾秒一次寫在讀法檔的 checks 一節（人改）
CHECK_AUTO = _env("AGENT_CHECK_AUTO", False)
CHECK_DIRNAME = "checks"
CHECK_LINES_MAX = 200
# 你加的（③b 後半，框架討論紀錄第九十一、九十二次）：網頁「新增一項」與 /check add 用點的加，存在 logs/checks/<領域>/<CHECK_ADDED_NAME>（跟提醒一樣在 logs/）；
# 最短幾秒看一次；「多久看一次」（秒）與「多久算太久」（分鐘）的按鈕，旁邊另有「自訂」
CHECK_ADDED_NAME = "added.json"
CHECK_ADD_EVERY_MIN = 5
CHECK_ADD_EVERY = (30, 60, 300, 600)
CHECK_ADD_STILL = (5, 10, 15, 30)
# 人問一個對象出了什麼事（框架討論紀錄〈問轉推〉，2026-12-21 定的；agent_core/background/asked.py、技能 handbook_check）：轉成推來的格式照排查手冊查，
# 用到的紀錄與挑了哪一筆、為什麼存在 logs/<ASKED_JOBS_DIRNAME>/<編號>/（留最近 ASKED_JOBS_KEEP 次）；對象手冊管的與結束的那幾種紀錄最多讀 ASKED_ROWS_MAX 筆；
# 對到的事件、沒有手冊管的事件時對象最近的紀錄、找不到對象時每個欄位出現過的值，各最多列 ASKED_SHOW 筆；那一筆之後對象的紀錄最多列 ASKED_AFTER_ROWS 筆——都是資源的上限
ASKED_JOBS_DIRNAME = "asked_jobs"
ASKED_JOBS_KEEP = 100
ASKED_ROWS_MAX = 2000
ASKED_SHOW = 10
ASKED_AFTER_ROWS = 10
# 交辦時的欄位上限（schema 的長度與項目數；資源的上限）
DOMAIN_GOAL_CHARS = 300
DOMAIN_ITEM_CHARS = 120
DOMAIN_ITEMS_MAX = 6
# 依報告回答：每一項的回答與出處的上限（回覆的 schema；回答要放得下報告列的每個檔案：20 行左右的完整路徑與次數）；
# 使用者看到的回答由程式照項目排，每一項最多附幾行出處的原文
DOMAIN_ANSWER_CHARS = 1500
DOMAIN_REFS_MAX = 6
DOMAIN_QUOTE_LINES = 3
# 同一個項目在一個問題裡最多交辦幾次（資源的上限；跟這一回合交辦過的一模一樣的另外擋）
DOMAIN_ITEM_TRIES = 3
# 領域 session（agent_core/domain_session/domain_session.py）：自己的對話存在 logs/domain_jobs/<編號>/，主 session 只收到程式整理的報告。
# 都是資源的上限（F4：狀態與上限由程式管），不是調來讓某一題過的門檻：
# 一次交辦最多用幾個技能、選了領域之後最多再選幾次、最多回幾輪（含被擋下、交回改的）；技能清單裡每個工具最多列幾種語法。
DOMAIN_JOBS_DIRNAME = "domain_jobs"
DOMAIN_JOBS_KEEP = _env("AGENT_DOMAIN_JOBS_KEEP", 300)
DOMAIN_STEPS_MAX = _env("AGENT_DOMAIN_STEPS_MAX", 10)
DOMAIN_RESELECT_MAX = 2
DOMAIN_TURNS_MAX = 24
# 推來之前改了什麼（框架討論紀錄第 4 節〈f4 量完之後〉，2026-12-15 定案）：程式從推來的那一行出發，照資料地圖的「影響」找管這種事件的節，
# 推來那一刻之前每一節最後 CHANGES_LINES 筆紀錄與設定頁現在的值放進已知（datamap.changes；選建議、問處理建議都看得到，回覆也照原文列）
CHANGES_LINES = 3
# 推來那一刻的資源快照在紀錄資料夾裡的檔名（系統的 GET /api/resources）：不是設定頁，推來之前改了什麼不讀它（datamap._pages）
RESOURCES_SNAPSHOT = "resources.json"
# 讀服務的事件資料庫（規劃書第 3 步的「讀」；agent_core/retrieval/eventdb.py）：一次查詢最多幾筆（讀滿了接著再讀，catch_up）；
# 讀哪一個 view、欄位叫什麼、往前看多久是系統的事，寫在讀法檔（skills_system/<領域>/<服務>.service.json 的 events_db）
EVENT_READ_ROWS = 200
# 追蹤（規劃書第 14 節；agent_core/background/tracking.py、livestate.py）：編號開頭至少幾個字才對（太短會對到一堆；對名字時看往前看的範圍裡
# 流程卡的名字、不重複的步驟、結束那幾種代碼的全部）；狀態記憶的資料超過幾秒沒有新的就照實說（每秒讀一次，網頁的資料讀到時最多 1.5 秒舊：
# 設計筆記 2.228）
TRACK_ID_MIN = 4
LIVE_STALE_SEC = _env("AGENT_LIVE_STALE_SEC", 5.0)
# 追蹤放進網頁（框架討論紀錄第 5 節〈st4w〉；agent_core/background/track.py）：背景多久讀一次（事件資料庫、狀態記憶；讀網頁的一個路由最多等這麼久）；
# 走完、停掉的在網頁的狀態裡再留多久（重新整理網頁也看得到最後那一則與通知，之後只在存檔）；對到好幾個時最多列幾顆按鈕（新的在前，其餘說還有幾個）
TRACK_TICK_SEC = _env("AGENT_TRACK_TICK_SEC", 1.0)
TRACK_SHOW_DONE_SEC = _env("AGENT_TRACK_SHOW_DONE_SEC", 3600)
TRACK_CHOICES_MAX = 8
# 對話框直接叫技能（「/<技能名> <參數>」，框架討論紀錄第 5 節〈mc1〉；agent_core/execution/direct.py）：每一次存一筆在 logs/direct_jobs/；對話裡與有骨架的技能的每一節
# 只顯示開頭幾行（全文在 #編號）。背景的每一行（agent_core/background/track.py 的 status_lines；對話知識拓樸的〈在追的〉〈通知〉）留最近幾則通知
DIRECT_JOBS_DIRNAME = "direct_jobs"
DIRECT_HEAD_LINES = 30
BACKGROUND_NOTICES = _env("AGENT_BACKGROUND_NOTICES", 3)
# 領域的工具回 [ERROR]、第一行有這幾個字＝連不到正在跑的系統（工具自己寫的字：skills_system/scripts/_docker_common.py、agent_core/retrieval/status.py）：那個領域這一次交辦
# 拿掉，沒有別的領域就交回重選（程式要的重選不算在 DOMAIN_RESELECT_MAX 裡；框架討論紀錄第 15 步第 1 條）；照領域的手冊查的直接照實說（設計筆記 2.272）
DOMAIN_UNREACHABLE_MARKS = ("無法連線到 Docker daemon", "讀不到網頁")
DOMAIN_GAP_CHECKS_MAX = 2     # 回報裡還沒查清楚的地方最多看幾次（第一次回報、交回之後的下一次：往下一層；gaps.py，框架討論紀錄第 56 輪）
DOMAIN_SYNTAX_LINES = 3
HANDBOOK_SHOW_LINES = _env("AGENT_HANDBOOK_SHOW_LINES", 12)     # 照領域手冊做的回答下面，每一步附系統查到的原文最多幾行（給人看的版面；全文在 #編號）
DOMAIN_MODEL = _env("AGENT_DOMAIN_MODEL", "")   # 領域 session 用的模型（空＝主對話的模型）
# 模型的硬限制（agent_core/verification/limits.py；框架討論紀錄第 2 節〈硬限制第二輪（定案）〉）：哪個模型有哪幾條，照做事的那個模型（領域 session 的模型）。
# 根據設計筆記 2.122：e4b 在真實專案「好幾個檔案裡的數量」6 次 ×5 題做對 14、做錯 15；e4b 用完 10 步 9 次都沒過。26b 擋哪一種都是擋掉的做對比做錯多，不設。
MODEL_LIMITS = {"gemma4:e4b": ("multi_file_count", "cap_ask")}

# run_tool 載入技能規格文件時回傳字串的固定開頭。規格文件是「按需載入」機制的核心，
# 內容（尤其是實際腳本路徑與參數格式）必須完整進入上下文，因此 _content_for_context
# 對這類結果一律放行、不套用 TOOL_RESULT_TOKEN_THRESHOLD，Web Console 也不標記 ⚠️。
# 規格書本身仍應維持精簡（以 400 tokens／約 800 字元以內為原則），節省每次載入的上下文成本。
SKILL_DOC_PREFIX = "📘 已載入技能"

# =========================================================
# 🛡️ 執行前關卡：會改變實體／外部狀態的技能，執行前一律由程式要求使用者確認（不靠模型記得要問）。
# 關卡由程式路徑保證：run_tool 沒拿到 approved=True 就不執行這些技能。
# docker_runcmd 的指令若被判定為唯讀（ls、cat、ros2 topic echo…，見 guard.is_readonly_shell）則放行；
# change_dir／docker_open 只改 harness 自己的狀態，不擋。調度系統會改變狀態的技能（派工、取消、手動交握）2026-12-03 拿掉了（先做唯讀）。
# AGENT_GUARDED_SKILLS 可覆寫清單（逗號分隔，none＝全部不擋）；/guard off 只對目前 session 關閉。
# =========================================================
_GUARDED_DEFAULT = ("docker_est,docker_runcmd,host_runcmd,docker_ctl,file_ops,ROS2_param,ROS2_topic_pub,ROS2_domain_id,"
                    "ROS2_workspace_env")
_guarded_env = _env("AGENT_GUARDED_SKILLS", _GUARDED_DEFAULT)
GUARDED_SKILLS = set() if _guarded_env.lower() in ("none", "off") else {s.strip() for s in _guarded_env.split(",") if s.strip()}
GUARD_DEFAULT = _env("AGENT_GUARD", True)
GUARD_DENIED_TAG = "[DENIED]"

# =========================================================
# ⏱️ 每次模型呼叫的耗時記錄（logs/perf.jsonl）：Ollama 回報的 prompt_eval_count 在 KV cache 命中時仍是完整值，
# 看不出 cache 有沒有命中；prompt_eval_duration 才看得出來（命中時只算新的部分）。每筆記呼叫種類、token、毫秒、
# 以及主對話呼叫前「system prompt 有沒有變」「中間跑了幾次獨立 session」，evals/chat/perf_report.py 依此分組比較。
# =========================================================
PERF_LOG = "perf.jsonl"
PERF_LOG_ENABLED = _env("AGENT_PERF_LOG", True)


# 單一工具腳本的總逾時（秒）：harness 的最後防線。各腳本自身應設定更短的逾時
# （容器類腳本可調的上限 570 秒就是為了低於這個值），這裡只處理腳本本身卡死
# （例如程序內無法中斷的重運算、讀取無回應的裝置）的情況，避免整個 Agent
# （CLI 與 Web Console 都在同一條執行緒上等待工具）被無限期卡住。
TOOL_EXEC_TIMEOUT = 600

# =========================================================
# 🧠 網頁的對話用哪個模型、要不要先想再答、查到的結果要不要自動接著用（網頁的「模型」頁與左側的開關可以換，馬上生效、存起來）
# 先想再答（Ollama 的 think）：模型不支援時一律不送（Ollama 會回 400）；預設關：主對話要的是照格式的 JSON 決定，思考會多花時間。
# 有些模型關掉也還是會思考（deepseek-r1）。
# =========================================================
MAIN_MODEL = _env("WEB_CONSOLE_MODEL", "gemma4:e4b")
OLLAMA_DEFAULT = "http://127.0.0.1:11434"     # 跑模型的程式（Ollama）的出廠位址：沒設 OLLAMA_HOST 時 ollama 套件連的就是這裡（網頁〈連線〉列的、連不到時說的都是這個）
MODEL_CHECK_SEC = 5                           # 網頁上面那一條「沒有模型」（A①）：問過 Ollama 叫不叫得到之後記幾秒（網頁每 5 秒讀一次 /api/model；問的是有哪些模型，不叫它寫字）
MAIN_THINK_DEFAULT = _env("AGENT_MAIN_THINK", False)
AUTO_DEFAULT = _env("AGENT_AUTO", False)
