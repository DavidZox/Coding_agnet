"""CLI 介面（python3 Agent_Runner.py）：互動迴圈、內建的指令、「/<技能名> <參數>」直接叫技能（agent_core/execution/direct.py；在網頁背景跑的追蹤、提醒 CLI 沒有）、
「/記住 <一段話>」（跟網頁輸入框旁的「記住」一樣：agent_core/main_session/remember.py）。"""

from ..main_session.agent import SkillAgent
from ..common.config import (
            NUM_CTX,
            PARALLEL_CAL_DEFAULT,
            SOFT_TOKEN_THRESHOLD,
            TOKEN_THRESHOLD,
            TOOL_RESULT_TOKEN_THRESHOLD,
            TOOL_RESULTS_DIRNAME,
            TOOL_SUMMARY_DEFAULT,
)
from ..main_session.gate import BUTTONS as GATE_BUTTONS, PROGRAM as GATE_PROGRAM
from ..common.protocol import is_exempt_result, program_message, tool_result_message
from ..common.stopping import ModelDown
from ..common.settings import LOGS_DIRNAME
from ..common.turn import (_append_discarded_tool_result, _content_for_context, after_turn_compression, context_kind, listing_raw,
                           oversized_notice)


def _context_content_for_cli(agent, result, tool_tokens, use_summary):
    """CLI 用：算出要餵給主對話的內容，並印出「主對話實際收到什麼」：完整原文只印一行提示（原文剛才已完整印過），
    任務導向摘要與成功／失敗判定整段印出（Web Console 以 🧠 卡片顯示同一份內容）。"""
    content = _content_for_context(result, tool_tokens, agent=agent, use_summary=use_summary)
    kind = context_kind(content, tool_tokens)
    if kind == "summary":
        print(f"\n🧠 獨立 session 任務導向摘要（主對話實際收到的內容）:\n{'-'*30}\n{content}\n{'-'*30}")
    elif kind == "truncated":
        print(f"🧠 主對話收到：原文頭尾（≈{agent.count_tokens(content)} tokens；中間省略的部分在存檔 #{agent.last_result_id}，AI 自己決定要不要回查）")
    elif kind == "reduced":
        print(f"\n🧠 主對話實際收到的內容（只有成功／失敗判定）:\n{'-'*30}\n{content}\n{'-'*30}")
    elif kind == "doc":
        print(f"🧠 主對話收到：完整規格文件（≈{tool_tokens} tokens，不受門檻限制）")
    else:
        print(f"🧠 主對話收到：完整原文（≈{tool_tokens} tokens，未縮減）")
    return content

def remember_cli(agent, said):
    """「/記住 <一段話>」：跟網頁輸入框旁的「記住」一樣（agent_core/main_session/remember.py）——另外叫一次 AI 看原始紀錄、補指著對話的字指的是什麼（程式換字），做成一張卡、印出來，
    跟以前存的有關的列出來問要取代哪幾件（直接 Enter＝不取代），打 y 才存（叫不到模型時原話直接當成要記的事）。"""
    try:
        card = agent.memory_draft(said)
    except ValueError as e:
        print(f"📌 {e}（用法：/記住 <要系統記住的話>）")
        return
    print("📌 要記住這一件嗎？（還沒存）")
    print(f"  要記的事：{card['what']}")
    for q in card["quote"]:
        print(f"  引用對話裡的：{q['n']}. {q['text']}")
    print(f"  {card['scope']}")
    if card["said"] != card["what"]:
        print(f"  你寫的：{card['said']}")
    print(f"  （{card['how']}" + (f"；{card['seen']}" if card["seen"] else "") + "）")
    replace = []
    if card["replace"]:
        print("  跟這一件有關、以前存的（取代：舊的留著、標「被取代」，之後不再用）：")
        for k, r in enumerate(card["replace"], 1):
            print(f"    {k}. 「{r['what']}」（{r['when']} 存的）")
        picked = input("要取代哪幾件？（編號，用逗號分開；直接 Enter＝不取代）: ").replace("，", ",")
        replace = [card["replace"][int(k) - 1]["id"] for k in picked.split(",") if k.strip().isdigit() and 1 <= int(k) <= len(card["replace"])]
    keep = input("存嗎？(y/n): ").strip().lower() == "y"
    print(f"📌 {agent.memory_save(card['job'], keep, replace)['text']}")


def direct_cli(agent, user_msg):
    """「/<技能名> <參數>」（agent_core/execution/direct.py）：程式直接叫、印結果；會改東西的先問 y/n。不是這種寫法回 False（交給主對話）。"""
    out = agent.run_direct(user_msg)
    if out is None:
        return False
    if out["status"] == "guard":
        print(f"\n{out['text']}")
        if input("確定執行？(y/n): ").strip().lower() != "y":
            agent.direct_denied(out["job"])
            print("🚫 已拒絕，這個動作沒有執行。")
            return True
        out = agent.run_direct(user_msg, approved=True, after=out["job"])
    print(f"\n🛠️ /{out['name']}：\n{'-'*30}\n{out['text']}\n{'-'*30}")
    if out.get("result_file"):
        print(f"📄 已存檔 #{out['result_id']}（{LOGS_DIRNAME}/{TOOL_RESULTS_DIRNAME}/{out['result_file']}）")
    for c in out.get("candidates") or []:
        print(f"  候選：{c['fill']}")
    return True


def main():
    agent = SkillAgent(
        model="gemma4:e4b",
        max_history=None,  # 則數視窗停用，統一以 token 門檻壓縮
    )
    agent.reset_conversation()
    auto_mode = False
    hybrid_mode = False  # 👈 新增狀態
    tool_summary_mode = TOOL_SUMMARY_DEFAULT  # 👈 工具回傳超過門檻時交給獨立 session 做任務導向摘要（預設開；/summarize off 改成只給成功／失敗）
    parallel_cal = PARALLEL_CAL_DEFAULT  # 👈 軟水位壓縮改在背景執行緒做（需 Ollama 有 ≥2 個 parallel slot 才真的平行）

    print("\n" + "="*50)
    print("AI Agent（調度系統的資訊整合）+ Token Tracker 已啟動")
    print(f"執行前關卡：{'開' if agent.guard_enabled else '關'}（/guard on|off）")
    print("="*50)
    for notice in agent.pop_notices():   # 例如記住的事超過載入上限
        print(notice)

    def execute_turn():
        """一個回合：反覆 ask_ai → 執行前確認 → run_tool → 依 auto／hybrid／manual 決定結果怎麼加入，直到模型不再下 action；
        最後做軟水位檢查。模式變數（auto_mode 等）由外層的 slash 指令改，這裡只讀。"""
        while True:
            # --- 🧠 AI 推論 ---
            ai_msg = agent.ask_ai()
            ai_tokens = agent.last_ai_tokens(ai_msg)
            agent.total_ai_tokens += ai_tokens
            if agent.auto_compressed:
                print("📦 上下文超過門檻，呼叫前已自動壓縮並歸檔。")
            parsed = agent.parse_reply(ai_msg)  # 回覆協議：顯示 reply／thought，執行只看 action
            if agent.last_reply_retry:
                print(agent.last_reply_retry)
            # 依領域的報告回答（4-2）：程式核對 answers、照項目排好才印（orchestrator.domain_reply_check／domain_render）
            answering = not parsed["action"] and parsed["valid"] and bool(agent.domain_items())
            if not answering:
                print(f"\n🧠 AI:\n{'-'*30}\n{agent.format_reply_for_console(parsed)}\n{'-'*30}")
            print(f"📤 AI Tokens: {ai_tokens}")
            agent.messages.append({'role': 'assistant', 'content': ai_msg})

            # --- 🛡️ 執行前關卡：會改變系統狀態的技能先問使用者（程式擋，不靠模型記得要問）---
            guard = agent.guard_check(parsed)
            if guard:
                print(f"\n{agent.guard_prompt_text(guard)}")
                if input("確定執行？(y/n): ").strip().lower() != 'y':
                    agent.messages.append({'role': 'user', 'content': tool_result_message(agent.guard_denied_text(guard), parsed["action"])})
                    print("🚫 已拒絕，這個動作沒有執行；請告訴 AI 要怎麼調整。")
                    break

            # --- 🧰 TOOL 執行（只看 action 欄位，reply 裡的文字不會被執行）---
            result = agent.run_tool(parsed, approved=bool(guard))
            # --- 🗺️ 交辦之後領域 session 停在確認關卡：程式直接問、接回同一步（不經過主模型），做完的結果才當成這一次的工具結果 ---
            while agent.domain_pending:
                print(f"\n{agent.domain_ask_text()}")
                answer = input("回答（是／否，0＝取消）: ").strip()
                if answer:
                    result = agent.cancel_domain() if answer == "0" else agent.answer_domain(answer)
            for notice in agent.pop_notices():   # 卡住偵測、背景壓縮完成等
                print(notice)
            tool_tokens = 0
            if result:
                tool_tokens = agent.count_tokens(result)
                agent.total_tool_tokens += tool_tokens
                print(f"\n🚀 系統回傳:\n{'-'*30}\n{result}\n{'-'*30}")
                if agent.last_result_file:
                    print(f"📄 已存檔 #{agent.last_result_id}（{LOGS_DIRNAME}/{TOOL_RESULTS_DIRNAME}/{agent.last_result_file}）；"
                          f"之後可用 result_grep {agent.last_result_id} <關鍵字> 回查")
                print(f"🧰 Tool Tokens: {tool_tokens}")
                if (tool_tokens > TOOL_RESULT_TOKEN_THRESHOLD and not is_exempt_result(result, tool_tokens)
                        and not listing_raw(agent, result)):
                    print(oversized_notice(tool_tokens, tool_summary_mode))
            else:
                print("✅ 無工具需要執行")

            # --- 📊 TOKEN 統計顯示 ---
            print(f"\n📦 Context Tokens: {agent.context_tokens()} / 軟水位 {SOFT_TOKEN_THRESHOLD}"
                  f" / 硬水位 {TOKEN_THRESHOLD}（num_ctx {NUM_CTX}）")
            # 硬水位的壓縮檢查統一在 ask_ai() 呼叫前（ensure_context_budget），軟水位在回合結束後
            # （after_turn_compression）。舊版這裡壓縮後 continue，會跳過「把工具結果加入上下文」
            # 那一步，AI 拿不到剛執行的結果而重複下同一個指令，已移除。
            print(f"📊 Stats | User: {agent.total_user_tokens} | AI: {agent.total_ai_tokens} | Tool: {agent.total_tool_tokens}")

            # --- 模式判定流程 ---
            if not result:
                # 這一回合沒有執行任何工具、回覆卻說「已經做了」、依交辦的報告回答沒有通過核對、列了編號的項目沒有都答：交回一次（turn_guard.reply_check）
                claim = agent.reply_check(parsed)
                for notice in agent.pop_notices():
                    print(notice)
                if claim:
                    if answering:
                        print("🔎 回答沒有通過程式的核對，交回 AI 修一次。")
                    agent.messages.append(program_message(claim))   # 程式核對後交回的提醒：角色是系統（protocol.program_message）
                    continue
                if answering:            # 照項目排好的回答（每一項附出處那一行的原文；沒過核對的標出來）
                    shown = dict(parsed, reply=agent.domain_render(parsed) or parsed["reply"])
                    print(f"\n🧠 AI:\n{'-'*30}\n{agent.format_reply_for_console(shown)}\n{'-'*30}")
                agent.case_reply(shown["reply"] if answering else parsed["reply"], parsed if answering else None)
                if agent.unwritten():    # 要寫的檔案還是不在（交回過一次了）：照實說（turn_guard.py）
                    print(f"\n🔎 {agent.unwritten_text()}")
                break

            # 1. Auto Mode
            if auto_mode or agent.reply_ready():        # 照手冊做好、回答程式寫好了的：不用等人按
                agent.messages.append({'role': 'user', 'content': tool_result_message(_context_content_for_cli(agent, result, tool_tokens, tool_summary_mode), parsed["action"])})
                if agent.stuck:          # 同樣的動作 3 次得到同樣的結果：停下來交回使用者（turn_guard.py）
                    break
                if auto_mode:
                    print("♻️ Auto Continue 中...")
                continue

            # 2. Hybrid Mode
            if hybrid_mode:
                choice = input("\n🤔 Hybrid Mode - 加入上下文？(y/n): ").lower()
                if choice == 'y':
                    agent.messages.append({'role': 'user', 'content': tool_result_message(_context_content_for_cli(agent, result, tool_tokens, tool_summary_mode), parsed["action"])})
                    continue
                else:
                    _append_discarded_tool_result(agent)
                    print("🚫 該結果已被略過 (已告知 Agent 執行結束)")
                    # 這裡不使用 break，讓 AI 根據這個「工具執行完畢」的資訊繼續推論
                    continue

            # 3. Manual Mode
            choice = input("\n是否將系統結果加入上下文？(y/n/stop): ").lower()
            if choice == 'y':
                agent.messages.append({'role': 'user', 'content': tool_result_message(_context_content_for_cli(agent, result, tool_tokens, tool_summary_mode), parsed["action"])})
            elif choice == 'stop':
                break
            else:
                _append_discarded_tool_result(agent)
                print("👀 已略過")
                break

        # --- 🗜️ 回合結束：軟水位檢查（答案已印出，這裡壓縮不影響回覆延遲） ---
        after_turn_compression(agent, parallel_cal, print)

    while True:
        try:
            user_msg = input("\n👤 使用者: ")

            # 背景壓縮（/parallel_cal on）完成或失敗的通知，在使用者下一次輸入後印出
            for notice in agent.pop_notices():
                print(notice)
            if agent.compression_in_progress():
                print("🗜️ 背景壓縮仍在進行中，超過硬水位時會先等它完成。")

            # --- 基礎指令 ---
            if user_msg.lower() in ['exit', 'quit']:
                break
            if user_msg.lower() == '/clear':
                agent.reset_conversation()
                print("🧹 記憶已清空。")
                continue

            # --- 新增：手動壓縮指令 ---
            if user_msg.lower() == '/compress':
                if agent.compress_context_to_file():
                    print("🗜️ 歷史已手動壓縮並歸檔。")
                else:
                    print("ℹ️ 目前沒有需要壓縮的舊對話。")
                continue
            
            # --- 模式切換指令 ---
            if user_msg.lower() == '/auto on':
                auto_mode = True
                print("🤖 已開啟 Auto Continue 模式")
                continue
            if user_msg.lower() == '/auto off':
                auto_mode = False
                print("🛑 已關閉 Auto Continue 模式")
                continue
            if user_msg.lower() == '/hybrid on':
                hybrid_mode = True
                print("🧬 已開啟 Hybrid Mode")
                continue
            if user_msg.lower() == '/hybrid off':
                hybrid_mode = False
                print("🧬 已關閉 Hybrid Mode")
                continue
            if user_msg.lower() == '/summarize on':
                tool_summary_mode = True
                print("🧠 已開啟工具回傳的任務導向摘要（預設）：超過門檻的結果由獨立 session 依使用者目標與這一步的目的擷取重點後再交給主對話")
                continue
            if user_msg.lower() == '/summarize off':
                tool_summary_mode = False
                print("🧠 已關閉工具回傳的任務導向摘要：超過門檻的結果只給主對話成功/失敗判定（不多花一次模型呼叫）")
                continue
            if user_msg.lower() == '/parallel_cal on':
                parallel_cal = True
                print("⚡ 已開啟平行壓縮：回合結束後超過軟水位時在背景執行緒壓縮，不擋下一次對話"
                      "（要真的平行需 Ollama 給此模型多個 slot，或以 AGENT_SUMMARY_MODEL 指定不同的摘要模型；硬水位仍為同步）")
                continue
            if user_msg.lower() == '/parallel_cal off':
                parallel_cal = False
                print("🔁 已關閉平行壓縮：改回序列處理，回合結束後超過軟水位時同步壓縮完再等待輸入")
                continue
            if user_msg.lower() == '/skills':
                print(agent.skills_text())
                continue
            if user_msg.lower() == '/trajectory':
                print(agent.format_trajectory())
                continue
            if user_msg.lower() in ('/guard on', '/guard off'):
                agent.guard_enabled = user_msg.lower() == '/guard on'
                print("🛡️ 已開啟執行前關卡：會改變系統狀態的技能執行前會先問你" if agent.guard_enabled else
                      "⚠️ 已關閉執行前關卡（只限這次執行）：建容器、啟停容器、改檔案、容器內非唯讀指令將不經確認直接執行")
                continue

            # --- 🎯 OBJECTIVE 設定 ---
            if user_msg.lower() == "objective set":
                print("\n🎯 進入任務錨點設定模式 (輸入 objective end 結束)")
                objective_lines = []
                while True:
                    line = input("OBJECTIVE >> ")
                    if line.lower() == "objective end": break
                    objective_lines.append(line)
                agent.sticky_objective = "\n".join(objective_lines).strip()
                continue
            if user_msg.lower() == "objective show":
                print(f"\n🎯 Current: {agent.sticky_objective or 'None'}")
                continue
            if user_msg.lower() == "objective clear":
                agent.sticky_objective = ""
                print("🧹 已清除 Sticky Objective")
                continue

            # --- 📌 「/記住 <一段話>」：另外叫一次 AI 看原始紀錄補指的是什麼、程式換字做成一張卡，打 y 才存（對話裡說「記住…」不會記）---
            if user_msg.startswith("/記住"):
                remember_cli(agent, user_msg[len("/記住"):])
                continue

            # --- 🛠️ 「/<技能名> <參數>」：程式直接叫、不叫 AI（〈mc1〉；內建的指令在上面先接）---
            if direct_cli(agent, user_msg):
                continue

            # --- 📥 USER TOKEN 計算 ---
            user_tokens = agent.count_tokens(user_msg)
            agent.total_user_tokens += user_tokens
            print(f"📥 User Tokens: {user_tokens}")

            # 第一關（agent_core/main_session/gate.py，〈role〉）：記下這句話（任務線）→ AI 從清單挑一種 → 程式照做法接著做；
            # 看不出是哪一種、兩種都像、先前的沒寫到時列出來讓你挑（網頁是按鈕，每個附理由），不挑就照常等下一句；
            # 照先前的答到了，回答之後列「去<領域>查最新的」
            decision = agent.start_turn(user_msg)
            for notice in agent.pop_notices():   # 對話手冊有問題（照「直接回」做）
                print(notice)
            ran = False
            while True:
                cited = f"，照第 {'、'.join(map(str, decision['cited']))} 行" if decision.get("cited") else ""
                if not ran:
                    if decision.get("looked") and decision["case"] != "按鈕":       # 系統先查到這一句裡的名字是什麼（按了按鈕的：剛剛寫過）
                        print(f"🔎 {decision['looked']}")
                    print(f"🧭 第一關：「{decision.get('label') or '—'}」→ {decision['action']}{cited}"
                          + (f"（{decision['reason']}）" if decision.get("reason") else ""))
                if not ran and decision["action"] == GATE_PROGRAM:       # 程式照做的（挑了沒有啟用的領域；回「對嗎？」只有網頁有）
                    print(f"📌 {decision['text']}")
                elif not ran and decision["action"] != GATE_BUTTONS:
                    execute_turn()
                    note = agent.memory_note()   # 這一句說到的東西，使用者請它記住過的
                    if note:
                        print(f"📌 {note}")
                    off = agent.off_note()       # 也說到沒有啟用的領域：那一部分沒有查
                    if off:
                        print(f"📌 {off}")
                agent.case_end()                 # 一句話一份（cases.py）：這一句（或按了按鈕接著做的那一段）做完了，記一行
                ran = True
                if not decision.get("buttons"):
                    decision = {**decision, **(agent.book_button(decision.get("job")) or {})}      # 照領域手冊答的：多一個「不是問這個」
                if not decision.get("buttons"):
                    break
                print(decision["ask"])
                for b in decision["buttons"]:
                    print(f"  {b['id']}. {b['text']}" + (f"——{b['reason']}" if b.get("reason") else ""))
                pick = input("編號（直接 Enter＝不挑）: ").strip()
                if not pick:
                    break
                nxt = agent.gate_choose(decision["job"], pick)
                if nxt is not None:
                    decision, ran = nxt, False

        except ModelDown as e:
            print(f"⚠️ 叫不到 AI：{agent.stopped(str(e))}")
            agent.case_end()
        except KeyboardInterrupt:
            print("\n👋 Bye")
            break
