"""回合流程：第一關（gate_turn、gate_choose_turn）、run_turn（ask_ai → run_tool 迴圈）、工具結果的決策、附圖的視覺 sub-session、對話框直接叫技能
（direct_turn）、狀態列（叫不叫得到模型：model_state，網頁上面那一條「沒有模型」；A①）。"""
import time

from vision import (
    DEFAULT_MODEL as VISION_MODEL,
    VisionError,
    describe_sources,
    extract as vision_extract,
    index_hint as vision_index_hint,
)
from agent_core.common.config import (
           KEEP_RECENT_TOKENS,
           NUM_CTX,
           SOFT_TOKEN_THRESHOLD,
           TOKEN_THRESHOLD,
           TOOL_RESULT_TOKEN_THRESHOLD,
)
from agent_core.common.config import DIRECT_HEAD_LINES, MODEL_CHECK_SEC
from agent_core.execution import composite
from agent_core.execution.direct import parse_direct
from agent_core.main_session.gate import BUTTONS, PROGRAM, SIDES
from agent_core.common.protocol import action_text, is_exempt_result, program_message, tool_result_message
from agent_core.common.turn import _append_discarded_tool_result, _content_for_context, context_kind, listing_raw, oversized_notice
from agent_core.common import prompt_files

_ATTACH = "harness/attachments.md"   # 附圖時放進主對話的字

from .state import agent, clear_pending, pending, state, vision_session


MAX_AUTO_ITERATIONS = 25  # 安全防護：避免 auto 模式下模型無限迴圈卡住伺服器
_MODEL = {"model": None, "at": 0.0, "down": ""}     # 最後一次問到的：哪一個模型、幾點問的、叫不到的原因（model_state）


# =========================================================
# 核心流程：重用 SkillAgent（agent_core/main_session/agent.py）的方法，改寫成
# 「每次呼叫處理一小段、把過程逐筆推給前端」的形式。
# 下面各函式的 events 參數實際上是 EventStream（見 HTTP Server 區塊），
# 只用到 .append()，每 append 一筆就立刻串流送到瀏覽器。
# =========================================================

def current_mode_label():
    if state["auto_mode"]:
        return "auto"
    if state["hybrid_mode"]:
        return "hybrid"
    return "manual"


def switches(on):
    """上面那一排的〈啟用的領域〉：開著（on）或關著的那幾個的說法，照 DOMAIN.md 的順序，「主 session 自己做」在最後（orchestrator.with_on 的 own_on）。"""
    reg = agent.domain_registry()
    return [composite.domain_label(d) for d in reg["domains" if on else "off"].values()] + ([agent.own_label()] if reg["own_on"] == on else [])


def model_state(ask=False):
    """網頁上面那一條「沒有模型」（A①）：對話用的模型叫不到的原因；叫得到、沒有接 model_check（測試、CLI）是空的。照最後一次問到的回；ask（/api/model，網頁每 5 秒讀一次）
    又超過 MODEL_CHECK_SEC 秒、或換了模型時當下再問一次（agent.model_check：只問 Ollama 有哪些模型）——狀態跟著每一個事件送（build_stats），那裡只讀記下來的，問 Ollama 不擋串流。"""
    if agent.model_check is None:
        return ""
    model = agent.model
    if ask and (_MODEL["model"] != model or time.time() - _MODEL["at"] >= MODEL_CHECK_SEC):
        _MODEL.update(model=model, at=time.time(), down=agent.model_check(model))
    return _MODEL["down"] if _MODEL["model"] == model else ""


def build_stats():

    # ROS 2 Workspace 狀態：從 SkillAgent 讀取，不在 Web Console 另外維護。
    workspace_state = getattr(
        agent, "current_ros2_workspace", {}
    ) or {}

    ros2_workspace_path = str(
        workspace_state.get("path", "") or ""
    )
    ros2_workspace_container = str(
        workspace_state.get("container", "") or ""
    )
    ros2_workspace_matches_target = bool(
        ros2_workspace_path
        and ros2_workspace_container
        and ros2_workspace_container == agent.target_container
    )

    return {
        "mode": current_mode_label(),
        "guard": agent.guard_enabled,          # 執行前關卡（/guard on|off）
        "memory_dropped": agent.memory_dropped,
        "tool_summary_mode": state["tool_summary_mode"],
        "current_cwd": agent.current_cwd,
        "container_cwd": agent.container_cwd,
        "target_container": agent.target_container,
        "ros2_workspace_path": ros2_workspace_path,
        "ros2_workspace_container": ros2_workspace_container,
        "ros2_workspace_matches_target": ros2_workspace_matches_target,
        "objective": agent.sticky_objective or None,
        "total_user_tokens": agent.total_user_tokens,
        "total_ai_tokens": agent.total_ai_tokens,
        "total_tool_tokens": agent.total_tool_tokens,
        "context_tokens": agent.context_tokens(),
        "context_exact": agent.last_prompt_tokens is not None,
        "token_threshold": TOKEN_THRESHOLD,
        "soft_threshold": SOFT_TOKEN_THRESHOLD,
        "keep_recent_tokens": KEEP_RECENT_TOKENS,
        "num_ctx": NUM_CTX,
        "chars_per_token": round(agent.chars_per_token, 2),
        "attachments": vision_session.count(),
        "vision_model": VISION_MODEL,
        "main_model": agent.model,             # 🧠 主對話的模型與 thinking（「🧠 模型」設定、/model、/think）
        "model_down": model_state(),           # 叫不到模型的原因（A①；只讀最後一次問到的）
        "main_think": bool(agent.main_think),
        "domains_on": switches(True),           # 啟用的領域（上面那一排；主 session 自己做也算一個）
        "domains_off": switches(False),
        "summary_model": agent.summary_model,
        "parallel_cal": state["parallel_cal"],
        "compressing": agent.compression_in_progress(),
        "last_compression": agent.last_compression,
        # 背景壓縮完成／失敗的通知：每次組 stats 時取走（stats 會隨每個事件與 /api/status 送到前端，
        # 前端把它們渲染成系統訊息），同一則不會重複出現
        "notices": agent.pop_notices(),
    }


def _current_tool_action():
    """剛執行完的工具是哪個 action：run_turn 與 apply_decision 的時間點，最後一則 assistant 都還是下這個工具的那一輪。"""
    return (agent._last_assistant_step() or {}).get("action")


def _emit_context_event(content, events, tool_tokens=None, result=None):
    """每次工具結果決定好要餵給主對話什麼之後，都推一個「AI 實際收到的內容」事件到右欄，緊接在完整原文卡片之後：
    summary（任務導向提煉）與 reduced（只有成功／失敗）整段顯示；raw／doc（完整原文、規格文件）只給一行提示，
    因為上一張卡片就是同一份內容；result_recall 的回傳本身就是提煉（跟上一張卡片一字不差），也只給一行提示。
    使用者永遠同時看得到完整原文與 AI 收到的版本。"""
    kind = context_kind(content, tool_tokens)
    n = agent.count_tokens(content)
    if kind == "summary" and result is not None and content == result:
        events.append({"channel": "summary", "kind": kind, "tokens": n,
                       "text": f"跟上面那一份一樣：存過的那一筆裡跟問題有關的（約 {n} tokens）"})
    elif kind in ("summary", "reduced"):
        events.append({"channel": "summary", "kind": kind, "text": content, "tokens": n})
    elif kind == "doc":
        events.append({"channel": "summary", "kind": kind, "text": f"跟上面那一份一樣（約 {n} tokens）", "tokens": n})
    else:
        events.append({"channel": "summary", "kind": kind, "text": f"跟上面查到的一樣（約 {n} tokens）", "tokens": n})


DEFAULT_VISION_PROMPT = prompt_files.load(_ATTACH, "default_vision_message")   # 只附圖沒打字時的訊息（也拿來比對）
# 視覺提取結果的長度提醒門檻（每張影像）：結構化提取（文字、畫面、個體、背景、線索）一張通常 400～700 tokens，
# 套用工具回傳的 500 門檻幾乎每次附圖都會誤報；超過這個量才代表異常地長（例如整頁 log 都抄進來）。只影響 ⚠️ 提醒。
VISION_WARN_TOKENS_PER_IMAGE = 600


def _run_vision_subsession(message, items, events):
    """📷 附圖的獨立視覺 sub-session（跟 SkillAgent.summarize_tool_result 同一種模式）：
    影像 + 使用者訊息交給視覺模型得到文字，主對話只收到文字、不接觸影像 bytes，
    所以 compress_context_to_file / count_tokens / _truncate_memory 全都不用改。
    代價是主 Agent 看到的是描述而非原圖，追問時要重新附圖。
    提取的順序與格式在 vision.extraction（文字 → 畫面 → 個體 → 背景、線索、重點）；使用者打的字是視覺模型的
    關注方向與命名提示，只附圖沒打字時（DEFAULT_VISION_PROMPT）視覺模型拿到的是「沒有說明」，照順序完整提取。
    分析成功時存成一份 #編號 存檔並記進工具使用檢索清單（agent.archive_vision_result）：之後不論訊息有沒有被壓縮、是不是
    同一個 session，main session 與獨立 session 都能像工具回傳一樣從清單認出它、result_recall 取回；失敗（[ERROR]）不存。
    items 是 VisionSession.take_all_items() 的影像項目（{"img", "source"}）。
    回傳要放進主對話的完整使用者訊息內容（原文 + [vision result] 區塊）。"""
    n = len(items)
    events.append({"channel": "system", "text": f"看圖中（{n} 張，用 {VISION_MODEL}）…"})
    user_text = "" if message == DEFAULT_VISION_PROMPT else message
    sources = describe_sources(items)
    data, result_id = None, None
    try:
        result, data = vision_extract([it["img"] for it in items], user_text, sources)
        if data is None:
            events.append({"channel": "system", "text": "⚠️ 看圖的模型沒有照格式寫，下面是它的原文。"})
        result_id = agent.archive_vision_result(result, vision_index_hint(data, user_text, result), sources,
                                                answer=(data or {}).get("focus") or "")
    except VisionError as e:
        result = f"[ERROR] 視覺分析失敗：{e}"
    tokens = agent.count_tokens(result)
    agent.total_tool_tokens += tokens
    # 不套用 TOOL_RESULT_TOKEN_THRESHOLD 的精簡：這段文字是影像唯一的表示，砍成成功／失敗
    # 就沒有資訊了。超過門檻（依張數，VISION_WARN_TOKENS_PER_IMAGE）只標 ⚠️ 提醒使用者留意長度。
    warn_tokens = VISION_WARN_TOKENS_PER_IMAGE * max(n, 1)
    oversized = tokens > warn_tokens
    events.append({"channel": "vision", "text": result, "tokens": tokens, "count": n, "oversized": oversized,
                   "result_id": result_id})   # 📄 存檔編號；卡片顯示並可開啟 /api/results/<id>
    if oversized:
        events.append({
            "channel": "system",
            "text": (
                f"⚠️ 視覺分析結果約 {tokens} tokens，超過門檻 {warn_tokens}（每張 {VISION_WARN_TOKENS_PER_IMAGE}），已標記待人工確認；"
                f"因為它是影像唯一的文字表示，內容仍會完整交給主 Agent。"
            ),
        })
    # 這段接在使用者訊息尾端、以 user 角色送進主對話，模型容易把它當成「使用者寫的」而回覆
    # 「你提供的視覺分析」。這裡明確標示來源是系統的視覺模型；AGENT.md「Harness Messages」也有對應說明。
    # 有結構化結果時再告訴主 Agent 怎麼用：照抄的文字與線索可以直接當技能參數、〔使用者說明〕的名稱不是影像裡讀到的、
    # 影像只是某一刻的畫面——這幾句只在真的附圖時才出現在上下文（2.9：影像相關的稱呼不寫進 AGENT.md）。
    usage = prompt_files.load(_ATTACH, "vision_usage") if data is not None else ""
    # 存檔編號跟工具回傳的「完整原文存檔 #編號」同一個用意：之後這則訊息被壓縮掉，清單上的同一個編號還找得到它
    archived = prompt_files.load(_ATTACH, "vision_archived", rid=result_id) if result_id else ""
    wrapper = prompt_files.load(_ATTACH, "vision_wrapper", count=n, model=VISION_MODEL, archived=archived, usage=usage)
    return f"{message}\n\n[vision result]\n{wrapper}\n{result}"


def _doing(action):
    """還沒答、要先去做的那一步，給人看的一行（細節在右側）；沒有要做的是 None。"""
    if not action:
        return None
    return f"查：{action['task'].get('goal', '')}" if action.get("task") else f"用技能：{action_text(action)}"


def _emit_reply_meta(parsed, events):
    """回覆協議的附帶資訊：💭 思考推到右欄；不是合法 JSON 時先推一則降級警告（放在正文之前，最後一筆仍是正文）。"""
    if agent.last_reply_retry:
        events.append({"channel": "system", "text": agent.last_reply_retry})
    if not parsed["valid"]:
        events.append({"channel": "system", "text": "⚠️ AI 這一次的回覆格式不對：照文字顯示，沒有執行任何動作。"})
    if agent.last_thinking:   # thinking 模式（或關不掉思考的模型）時模型的思考內容：只給人看，不進對話
        events.append({"channel": "thinking", "text": agent.last_thinking})
    if parsed["thought"]:
        events.append({"channel": "thought", "text": parsed["thought"]})


def _handle_tool_result(result, events):
    """run_tool 之後的共用處理（run_turn 與執行前關卡核准後的 apply_decision 都走這裡）：推卡片、超過門檻的提醒，
    再依模式決定結果怎麼進主對話。回傳 "end"（沒有工具結果，回合結束）／"continue"（auto：已加入，接著問 AI）
    ／"await"（hybrid／manual：暫停等使用者對這次工具結果做決策）。"""
    tool_tokens = 0
    if result:
        tool_tokens = agent.count_tokens(result)
        agent.total_tool_tokens += tool_tokens
        # 規格文件載入、程式整理好的清單放得進一段的不受門檻限制（_content_for_context 會完整放行），不標 ⚠️
        oversized = (tool_tokens > TOOL_RESULT_TOKEN_THRESHOLD and not is_exempt_result(result, tool_tokens)
                     and not listing_raw(agent, result))
        events.append({
            "channel": "tool",
            "text": result,
            "tokens": tool_tokens,
            "oversized": oversized,
            "result_id": agent.last_result_id,      # 📄 存檔編號（規格載入時為 None）；卡片顯示並可開啟 /api/results/<id>
            "result_file": agent.last_result_file,
        })
        if oversized:
            events.append({"channel": "system", "text": oversized_notice(tool_tokens, state["tool_summary_mode"])})
    else:
        events.append({"channel": "system", "text": "這一句做完了。"})

    # 硬水位的壓縮檢查統一在 ask_ai() 呼叫前（ensure_context_budget，UI 會收到 📦 事件），
    # 軟水位在回合結束後（after_turn_compression，見 ConsoleHandler._finish_turn）。
    # 舊版這裡壓縮後 continue，會跳過下面「把工具結果加入上下文」的步驟直接再問一次 AI，
    # AI 拿不到剛執行的結果而重複下同一個指令；result 為 None 時也會多問一輪而不是結束回合。已移除。
    if not result:
        return "end"

    if state["auto_mode"] or agent.reply_ready():        # 照手冊做好、回答程式寫好了的：不用等人按
        content = _content_for_context(
            result, tool_tokens, agent=agent, use_summary=state["tool_summary_mode"]
        )
        _emit_context_event(content, events, tool_tokens, result)
        agent.messages.append({'role': 'user', 'content': tool_result_message(content, _current_tool_action())})
        if state["auto_mode"]:
            events.append({"channel": "system", "text": "結果給 AI 了，接著做…"})
        return "continue"

    # hybrid / manual 都需要暫停，等待使用者對這次工具結果做決策
    pending["result"] = result
    pending["mode"] = "hybrid" if state["hybrid_mode"] else "manual"
    pending["tokens"] = tool_tokens
    return "await"


def gate_turn(message, content, events):
    """一句話進來（「/」與在等的確認關卡已經接走）：第一關（agent_core/main_session/gate.py；〈role〉）——程式先判、AI 從清單挑一種、程式照做法接著做。
    回傳是否在等使用者決策。content：附圖的分析接在後面的那一則（沒有就是 message）。"""
    return _gate_go(agent.start_turn(message, content), events, content)


def gate_choose_turn(job, option_id, events):
    """人按了第一關列的按鈕：照那一種接著做（gate_choose）；不是等著的那一題照實說。"""
    decision = agent.gate_choose(job, option_id)
    if decision is None:
        events.append({"channel": "system", "text": "那一題已經過了（之後又說了別的），按鈕不再有用；要的話再說一次。"})
        return False
    return _gate_go(decision, events)


def _gate_go(decision, events, content=None):
    """第一關的決定給人看、接著做：右欄先寫系統查到的（這一句裡的名字是什麼），再一行（挑了哪一種、為什麼、照先前的答照哪幾行）；回「對嗎？」照做了；
    列按鈕的在對話欄放按鈕（gate：問的那一句、每個按鈕附理由）、回合先結束；其他照常跑回合，答案下面的按鈕（去<領域>查最新的）在回合跑完之後放。"""
    for notice in agent.pop_notices():           # 對話手冊有問題（照「直接回」做）
        events.append({"channel": "system", "text": notice})
    if decision.get("cancelled"):                # 在等「對嗎？」時 AI 挑了不對、說了別的：那一張整張取消（gate.start_turn），這一句照平常處理
        events.append({"channel": "progress", "text": f"🧭 第一關：AI 挑了「{decision['cancelled']}」→ 回「對嗎？」整張取消，這一句照平常處理"})
    if decision["action"] == PROGRAM:            # 在等「對嗎？」時打了對／不對、按了記住的事下面的按鈕：程式照做，不叫 AI；挑了沒有啟用的領域：程式直接回，不再叫 AI
        picked = f"AI 挑了「{decision['label']}」→ " if decision.get("label") else ""
        events.append({"channel": "progress", "text": f"🧭 第一關：{picked}{decision['case']}——程式照做、沒有{'再' if picked else ''}叫 AI"})
        for ev in decision.get("events") or []:
            events.append(ev)
        if decision.get("buttons"):              # 沒有啟用、句子裡的名字是啟用的領域的：下面多一顆「看 <名字> 現在怎樣」（gate._gate_off），等人按；
            #                                      叫不到模型：照手冊的做法，一顆一句「/」指令（gate._gate_nomodel；按鈕帶 send，網頁照自己打的那一句送）
            events.append({"channel": "gate", "job": decision.get("job"), "text": decision.get("ask"), "buttons": decision["buttons"],
                           "title": decision.get("title") or "🧭 還是要看這個？"})
        return False
    for ev in decision.get("events") or []:      # 回「對嗎？」取消了：收卡片那一則（gate._gate_save 帶過來的）
        events.append(ev)
    if decision.get("looked") and decision["case"] != "按鈕":       # 按了按鈕的：同一句剛剛寫過
        events.append({"channel": "progress", "text": f"🔎 {decision['looked']}"})
    why = f"（{decision['reason']}）" if decision.get("reason") else ""
    head = {"按鈕": "你按了", None: "AI 挑了"}.get(decision["case"], f"{decision['case']}：")
    cited = f"，照第 {'、'.join(map(str, decision['cited']))} 行" if decision.get("cited") else ""
    events.append({"channel": "progress", "text": f"🧭 第一關：{head}「{decision.get('label') or '—'}」→ {decision['action']}{cited}{why}"})
    box = {"channel": "gate", "job": decision.get("job"), "text": decision.get("ask"), "buttons": decision["buttons"],
           "title": decision.get("title") or ("🧭 是哪一種？" if decision["action"] == BUTTONS else "🧭 還是要看這個？" if decision["case"] == SIDES else "🧭 要現在的嗎？")}
    if decision["action"] == BUTTONS:
        events.append(box)
        return False
    waiting = run_turn(events)
    more = None if waiting or decision["buttons"] else agent.book_button(decision.get("job"), content)      # 照領域手冊答的：多一顆「不是問這個」
    if decision["buttons"]:
        events.append(box)
    elif more:
        events.append({**box, "text": more["ask"], "buttons": more["buttons"], "title": "📖 照手冊答的"})
    return waiting


def run_turn(events):
    """反覆執行 ask_ai -> run_tool，直到這一回合自然結束（沒有工具需要執行），或需要使用者決策為止：
    hybrid／manual 模式對工具結果的決策，或 🛡️ 執行前關卡（會改變系統狀態的技能，執行前先問，任何模式都一樣）。

    回傳 True 代表目前正在等待使用者決策（awaiting_decision；pending["mode"] 是 hybrid／manual／guard）。
    """
    for _ in range(MAX_AUTO_ITERATIONS):
        ai_msg = agent.ask_ai()
        ai_tokens = agent.last_ai_tokens(ai_msg)
        agent.total_ai_tokens += ai_tokens
        if agent.auto_compressed:
            events.append({"channel": "system", "text": "對話太長了：先把前面的整理成摘要（原文有存），再請 AI 回答。"})
        agent.messages.append({'role': 'assistant', 'content': ai_msg})
        parsed = agent.parse_reply(ai_msg)  # 回覆協議：左欄顯示 reply，執行只看 action，reply 裡的指令文字不會被執行
        _emit_reply_meta(parsed, events)
        # 依領域的報告回答（4-2）：程式核對 answers、照項目排好才顯示（orchestrator.domain_reply_check／domain_render）
        answering = not parsed["action"] and parsed["valid"] and bool(agent.domain_items())
        if not answering:
            text = parsed["reply"] or ("（本輪沒有文字回覆）" if parsed["action"] else "（空白回覆）")
            events.append({"channel": "chat", "role": "assistant", "tokens": ai_tokens, "text": text,
                           "action": action_text(parsed["action"]) if parsed["action"] else None, "doing": _doing(parsed["action"])})
            agent.case_reply(text)

        # 🛡️ 執行前關卡：先暫停，等使用者按「同意執行／拒絕」（apply_decision 的 guard 分支）才繼續
        guard = agent.guard_check(parsed)
        if guard:
            pending.update(mode="guard", parsed=parsed, guard=guard)
            events.append({"channel": "guard", "text": agent.guard_prompt_text(guard),
                           "skill": guard["skill"], "command": guard["command"]})
            return True

        result = agent.run_tool(parsed)
        _ui(events)                          # 交辦的領域 session 叫了在網頁背景跑的技能（追蹤、提醒）：它要畫的（按鈕、對嗎？）
        if agent.domain_pending:             # 交辦之後領域 session 停在確認關卡：程式直接問（不經過主模型），等回答（answer_domain_turn）
            return _await_domain(result, parsed, events)
        outcome = _handle_tool_result(result, events)
        for notice in agent.pop_notices():   # 計畫換下一步、連續失敗退出、⛔ 卡住等
            events.append({"channel": "system", "text": notice})
        if outcome == "continue" and agent.stuck:
            return False                     # 同樣的動作 3 次得到同樣的結果：停下來交回使用者（turn_guard.py）
        if outcome == "end":
            # 這一回合沒有執行任何工具、回覆卻說「已經做了」（要做就執行，沒做就照實說）：提醒一次
            # 依領域的報告回答時 answers 沒有通過核對：只把沒過的項目交回修一次（orchestrator.domain_reply_check）
            # 沒有交辦、直接回答時，使用者列了編號的項目沒有都答：交回一次（orchestrator.direct_reply_check）
            claim = agent.reply_check(parsed)
            for notice in agent.pop_notices():
                events.append({"channel": "system", "text": notice})
            if claim:
                if answering:
                    events.append({"channel": "system", "text": "回答跟查到的對不上，請 AI 修一次。"})
                agent.messages.append(program_message(claim))   # 程式核對後交回的提醒：角色是系統（protocol.program_message）
                continue
            if answering:                    # 照項目排好的回答（每一項附出處那一行的原文；沒過核對的標出來）
                text = agent.domain_render(parsed) or parsed["reply"] or "（空白回覆）"
                events.append({"channel": "chat", "role": "assistant", "tokens": ai_tokens, "text": text, "action": None})
                agent.case_reply(text, parsed)
            if agent.unwritten():            # 要寫的檔案還是不在（交回過一次了）：在回覆下面照實說，不管 AI 怎麼寫（turn_guard.py；待辦 #113）
                events.append({"channel": "check", "text": agent.unwritten_text()})
            note = agent.unpressed() if agent.unpressed else ""
            if note:                         # 設的提醒還沒有人按：AI 常說成「已經設好」，程式在回覆後面補一句（待辦 #111）
                events.append({"channel": "track", "note": note})
            return False
        if outcome == "await":
            return True

    events.append({"channel": "system", "text": "⚠️ 這一句已經連續用了很多次技能，先停在這裡。"})
    return False


def _await_domain(result, parsed, events):
    """交辦之後領域 session 停在確認關卡：這一次的結果（「系統已經直接問使用者」）照樣進主對話（不經過 hybrid／manual 的決策：
    它不是工具的輸出，是等回答的說明），要確認的事推給畫面，回合停下來等使用者回答（pending["mode"]＝"domain"）。"""
    events.append({"channel": "tool", "text": result, "tokens": agent.count_tokens(result), "oversized": False,
                   "result_id": agent.last_result_id, "result_file": agent.last_result_file})
    agent.messages.append({'role': 'user', 'content': tool_result_message(result, parsed["action"])})
    return _ask_domain(events)


def _ask_domain(events):
    p = agent.domain_pending
    pending.update(mode="domain")
    # 確認關卡（guard）與這個模型做不穩的問題（limit，agent_core/verification/limits.py）都是回答是／否
    events.append({"channel": "domain_ask", "text": agent.domain_ask_text(), "kind": p["kind"], "candidates": ["是", "否"]})
    return True


def answer_domain_turn(text, events, cancel=False):
    """使用者回答確認關卡（按是／否）或取消：交給領域 session 接回同一步（orchestrator.answer_domain／cancel_domain）。
    還要再確認（下一個確認關卡）就再推一次；做完就照一般的工具結果進主對話，接著跑回合。回傳是否在等使用者決策。"""
    result = agent.cancel_domain() if cancel else agent.answer_domain(text)
    _ui(events)
    if agent.domain_pending:
        return _ask_domain(events)
    clear_pending()
    if not result:
        return False
    outcome = _handle_tool_result(result, events)
    if outcome == "continue":
        return run_turn(events)
    return outcome == "await"


def _ui(events):
    """在網頁背景跑的技能（direct.run_background）要畫的事件（追蹤的按鈕、提醒的「對嗎？」）拿出來推給畫面。"""
    for ev in agent.pop_ui_events():
        events.append(ev)


def direct_turn(message, events, after=None):
    """對話框的「/<技能名> <參數>」（框架討論紀錄第 5 節〈mc1〉；agent_core/execution/direct.py）：程式直接叫、不叫 AI。不是這種寫法回 None（交給主對話）；
    回傳是否在等使用者決策——會改東西的先問（pending mode＝direct，畫面上同一個「同意執行／拒絕」），按了同意 apply_decision 照同一句再叫一次
    （after＝問的那一筆的編號）。對話欄：你打的那一句與結果（長的只有開頭，全文在右欄與 #編號；有骨架的技能要人決定時候選是按鈕）；右欄：完整的結果。
    在網頁背景跑的（追蹤、提醒）照舊畫它們自己的那一則（按鈕、對嗎？），對話欄不再多寫一則。"""
    if after is None:
        if parse_direct(message) is None:
            return None
        tokens = agent.count_tokens(message)
        agent.total_user_tokens += tokens
        events.append({"channel": "chat", "role": "user", "text": message, "tokens": tokens})
    out = agent.run_direct(message, approved=after is not None, after=after)
    if out["status"] == "guard":
        pending.update(mode="direct", parsed={"said": message, "job": out["job"]}, guard=out["guard"])
        events.append({"channel": "guard", "text": out["text"], "skill": out["guard"]["skill"], "command": out["guard"]["command"]})
        return True
    ui = out.get("events") or []
    for ev in ui:                           # 串流（server.EventStream）只有 append
        events.append(ev)
    if agent.unpressed:                     # 直接叫的 remind：那一張「對嗎？」就是最後一則，不用再補一句
        agent.unpressed()
    if out["status"] in ("ran", "need"):
        tokens = agent.count_tokens(out["text"])
        agent.total_tool_tokens += tokens
        events.append({"channel": "tool", "text": out["text"], "tokens": tokens, "oversized": False,
                       "result_id": out.get("result_id"), "result_file": out.get("result_file")})
    if not ui:
        rows = out["text"].split("\n")
        text = "\n".join(rows[:DIRECT_HEAD_LINES]) + (f"\n…（後面還有 {len(rows) - DIRECT_HEAD_LINES} 行：全文在右欄"
                                                      + (f"與 #{out['result_id']}" if out.get("result_id") else "") + "）"
                                                      if len(rows) > DIRECT_HEAD_LINES else "")
        events.append({"channel": "chat", "role": "skill", "name": out["name"], "text": text, "result_id": out.get("result_id"),
                       "candidates": out.get("candidates") or []})
    return False


def apply_decision(action, events):
    """套用使用者對待決策事項的決定。回傳 "continue"（接著跑 run_turn）／"await"（又在等下一個決策）／"stop"（回合結束）。
    - guard（執行前關卡）：y＝以 approved=True 執行、之後照一般工具結果處理；其他＝拒絕，告訴 AI 沒有執行，回合結束等使用者說明。
    - hybrid／manual：對已執行的工具結果決定要不要加入上下文。"""
    mode = pending["mode"]
    result, tool_tokens = pending["result"], pending["tokens"] or 0
    parsed, guard = pending.get("parsed"), pending.get("guard")
    clear_pending()

    if mode == "direct":                    # 對話框直接叫的技能要確認（direct_turn）：同意＝照同一句再叫一次（approved），拒絕＝不執行、記下來
        if action == "y":
            events.append({"channel": "system", "text": f"你同意了：執行 {guard['skill']}。"})
            direct_turn(parsed["said"], events, after=parsed["job"])
        else:
            agent.direct_denied(parsed["job"])
            events.append({"channel": "chat", "role": "skill", "name": guard["skill"], "result_id": None, "candidates": [],
                           "text": f"🚫 沒有執行 {guard['skill']}（你按了拒絕），系統狀態沒有改變。"})
        return "stop"

    if mode == "guard":
        if action == "y":
            events.append({"channel": "system", "text": f"你同意了：執行 {guard['skill']}。"})
            result = agent.run_tool(parsed, approved=True)
            _ui(events)
            if agent.domain_pending:        # 這個模型做不穩的問題先問（limit_check）：等回答
                _await_domain(result, parsed, events)
                return "await"
            outcome = _handle_tool_result(result, events)
            return "stop" if outcome == "end" else outcome
        agent.messages.append({'role': 'user', 'content': tool_result_message(agent.guard_denied_text(guard), parsed["action"])})
        events.append({"channel": "system", "text": f"你拒絕了：{guard['skill']} 沒有執行。要怎麼改，直接跟 AI 說。"})
        return "stop"

    # 只有真的要把結果加入上下文時才計算 content——若是摘要模式，這會觸發
    # 一次獨立的 ollama 呼叫，使用者選擇「捨棄」時就不需要浪費這次呼叫。
    if mode == "hybrid":
        if action == "y":
            content = _content_for_context(
                result, tool_tokens, agent=agent, use_summary=state["tool_summary_mode"]
            )
            _emit_context_event(content, events, tool_tokens, result)
            agent.messages.append({'role': 'user', 'content': tool_result_message(content, _current_tool_action())})
        else:
            _append_discarded_tool_result(agent)
        return "continue"  # hybrid 不論加入或捨棄，都會讓 AI 接續推論

    # manual 模式
    if action == "y":
        content = _content_for_context(
            result, tool_tokens, agent=agent, use_summary=state["tool_summary_mode"]
        )
        _emit_context_event(content, events, tool_tokens, result)
        agent.messages.append({'role': 'user', 'content': tool_result_message(content, _current_tool_action())})
        return "continue"
    if action == "stop":
        return "stop"
    _append_discarded_tool_result(agent)
    return "stop"
