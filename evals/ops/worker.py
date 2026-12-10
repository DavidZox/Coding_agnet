"""跑一個多步驟維運情境（evals/ops/run.py 在臨時的 harness 副本裡呼叫；不要直接在正式專案目錄執行）。真實專案評測
（evals/repo/run.py）也用它跑一題：工作目錄是快照，確認關卡一律拒絕，Docker 與調度系統的位址指到不存在的地方。

    python3 evals/ops/worker.py <情境 json> <輸出 json>
情境可以帶 state（agent 的屬性，例：target_container、analysis_data），開始前照它設好（分析的真的題目 evals/analysis/qa.py 用）；
帶 pushed（系統推來的事件：event、ask、known、facts）時不跑主對話，照 agent.investigate 直接交辦（第 28 步的事件題，evals/incidents/run.py）。
環境變數：EVAL_MODEL、OPS_FS_ROOT（agent 的工作目錄：檔案沙盒或快照）、DOCKER_HOST（沙盒 daemon）、RMF_WEB_CONSOLE_URL（沙盒的調度系統）。

跟 evals/chat/worker.py 一樣比照 CLI 的 auto 模式（工具結果自動加入上下文、連續執行到模型不再下 action），差別是工具都真的執行
（在沙盒裡），確認關卡依情境自動回答。模型呼叫數另外計數（agent.perf_calls 只留最近 200 筆）。"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

MAX_STEPS = 25


def main():
    sc_path, out_path = sys.argv[1], sys.argv[2]
    with open(sc_path, encoding="utf-8") as f:
        sc = json.load(f)
    from agent_core.agent import SkillAgent
    from agent_core.protocol import action_text, tool_result_message
    from evals import domain_calls
    from agent_core.turn import _content_for_context, after_turn_compression

    agent = SkillAgent(model=os.environ.get("EVAL_MODEL", "gemma4:26b"))
    agent.reset_conversation()
    fs_root = os.environ["OPS_FS_ROOT"]
    agent.current_cwd = fs_root
    for k, v in (sc.get("state") or {}).items():      # 情境帶的 agent 狀態（分析的真的題目：目標容器、目前的數據；evals/analysis/qa.py）
        setattr(agent, k, v)
    all_perf = []                            # 不設上限的模型呼叫紀錄（agent.perf_calls 只留最近 200 筆）
    record = agent._perf_record

    def _perf_record(kind, response, model, wall_ms=None, **extra):
        record(kind, response, model, wall_ms=wall_ms, **extra)
        all_perf.append(agent.last_perf)
    agent._perf_record = _perf_record
    skill_map = agent._script_skill_map()
    started = time.time()
    turns, replies = [], []
    if sc.get("pushed"):        # 系統推來的事件：不經過主 session，程式直接交辦（agent_core/pushed.py）；確認關卡照情境的 guard
        res = agent.investigate(sc["pushed"], answer=(lambda what: True) if sc.get("guard", "approve") == "approve" else None)
        turns.append({"user": sc["pushed"]["event"], "steps": [{"thought": "", "reply": res["reply"], "action": None, "valid": True}],
                      "tool_calls": domain_calls.job_steps(res["job"]), "guards": len(res["asked"]), "hit_step_limit": False,
                      "known": res["known"], "answers_text": res["answers"],     # 已知（程式放的，含手冊查到的）與 AI 答的那幾行分開記（評測另算 AI 的部分）
                      "plan": res["plan"], "directions": res["directions"],              # 方向清單的存檔與查過的每一個方向
                      "playbook": res["playbook"],                                       # 對上的手冊、查到原因沒有
                      "session_model": res["session_model"],                             # 領域 session 用的模型（照情境切換，#65）
                      "main_calls": 0, "side_calls": len(all_perf), "seconds": round(time.time() - started, 1)})
        replies.append(res["reply"])
    for spec in sc.get("turns") or []:
        t0 = time.time()
        perf_before = len(all_perf)
        agent.set_current_task(spec["user"])
        agent.messages.append({"role": "user", "content": spec["user"]})
        turn = {"user": spec["user"], "steps": [], "tool_calls": [], "guards": 0, "hit_step_limit": False}
        for _ in range(MAX_STEPS):
            raw = agent.ask_ai()
            parsed = agent.parse_reply(raw)
            agent.messages.append({"role": "assistant", "content": raw})
            turn["steps"].append({"thought": parsed["thought"], "reply": parsed["reply"],
                                  "action": action_text(parsed["action"]) if parsed["action"] else None, "valid": parsed["valid"]})
            if parsed["reply"]:
                replies.append(parsed["reply"])
            guard = agent.guard_check(parsed)
            if guard:
                turn["guards"] += 1
                if sc.get("guard", "approve") != "approve":
                    agent.messages.append({"role": "user", "content": tool_result_message(agent.guard_denied_text(guard), parsed["action"])})
                    break
            # 領域 session 停在確認關卡：照情境的 guard 回答（evals/domain_calls.py）
            result = domain_calls.settle(agent, parsed, agent.run_tool(parsed, approved=bool(guard)), turn, guard=sc.get("guard", "approve"))
            if not result:
                # 跟 CLI／Web 一樣：沒執行卻說做完了、依數據分析的報告回答卻寫成因果、依領域的報告回答時 answers 沒有通過核對，提醒一次
                claim = agent.reply_check(parsed)
                domain_calls.record_answers(agent, parsed, turn)
                if claim:
                    turn.setdefault("claim_nudges", 0)
                    turn["claim_nudges"] += 1
                    agent.messages.append({"role": "user", "content": claim})
                    continue
                rendered = domain_calls.finalize(agent, parsed, turn)    # 依報告回答：使用者看到的是程式照項目排好的回答
                if rendered is not None:
                    if replies and parsed["reply"] and replies[-1] == parsed["reply"]:
                        replies[-1] = rendered
                    else:
                        replies.append(rendered)
                break
            payload = action_text(parsed["action"])
            token = os.path.basename(payload.split()[0]) if payload else ""
            script = agent._normalize_script_name(token)
            is_doc = os.path.exists(os.path.join(agent.tools_dir, (token[:-3] if token.endswith(".md") else token) + ".md"))
            if parsed["action"].get("task"):                   # 交辦：領域 session 與它用到的技能（evals/domain_calls.py）
                turn["tool_calls"] += domain_calls.calls(agent, parsed, result)
            elif not is_doc:
                args = agent._parse_script_args(script, payload.split(maxsplit=1)[1] if len(payload.split(maxsplit=1)) > 1 else "")
                receipt = agent.last_receipt or {}      # 寫收據的腳本（第一版領域的技能）才有
                turn["tool_calls"].append({"script": script, "skill": skill_map.get(script), "args": args,
                                           "status": "ERROR" if result.lstrip().startswith(("[ERROR]", "[DENIED]")) else "PASS",
                                           "head": result.strip().splitlines()[0][:200] if result.strip() else "",
                                           "receipt": {k: receipt.get(k) for k in ("status", "error_kind", "counts", "truncated")}
                                           if receipt else None})
            content = _content_for_context(result, agent.count_tokens(result), agent=agent, use_summary=True)
            agent.messages.append({"role": "user", "content": tool_result_message(content, parsed["action"])})
            if agent.stuck:
                turn["stuck"] = agent.stuck
                break
        else:
            turn["hit_step_limit"] = True
        after_turn_compression(agent, False, lambda text: turn.setdefault("notices", []).append(text))
        perf = all_perf[perf_before:]
        turn["main_calls"] = sum(1 for p in perf if p["kind"] == "main")
        turn["side_calls"] = sum(1 for p in perf if p["kind"] != "main")
        turn["seconds"] = round(time.time() - t0, 1)
        turns.append(turn)
    out = {"scenario": sc["id"], "model": agent.model, "turns": turns, "replies": replies,
           "tool_calls": [c for t in turns for c in t["tool_calls"]], "guards": sum(t["guards"] for t in turns),
           "cwd": os.path.relpath(agent.current_cwd, fs_root) if agent.current_cwd.startswith(fs_root) else agent.current_cwd,
           "seconds": round(time.time() - started, 1), "perf": all_perf,
           "model_calls": len(all_perf)}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
