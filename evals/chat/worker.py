"""跑一個評測情境（evals/chat/run.py 在臨時的專案副本裡呼叫它；不要直接在正式專案目錄執行）。

    python3 evals/chat/worker.py <情境 id> <輸出 json>
環境變數：EVAL_MODEL（預設 gemma4:e4b）、EVAL_FAKE=1（假模型，只測流程）。

流程比照 CLI 的 auto 模式（工具結果自動加入上下文、連續執行到模型不再下 action），差別只有：外部工具換成
scenarios 的假資料、執行前關卡依情境自動回答、每一句使用者訊息最多 MAX_STEPS 次模型回覆。"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

MAX_STEPS = 20   # 每一句使用者訊息最多幾次模型回覆（Web 的 auto 上限是 25）
RESULT_SCRIPTS = {"result_recall_cmd.py", "result_grep_cmd.py", "result_view_cmd.py", "result_list_cmd.py"}


from evals import domain_calls   # noqa: E402  （ROOT 加進 sys.path 之後）


def install_fake_model():
    """EVAL_FAKE=1：不呼叫 Ollama，只驗證評測流程本身（主對話第一句就直接回答、不下 action）。"""
    import ollama

    def fake_chat(model, messages, format=None, **kw):
        props = sorted((format or {}).get("properties", {})) if isinstance(format, dict) else []
        if "action" in props:
            data = {"thought": "（假模型）", "reply": "（假模型的回答）", "action": None}
        elif "index_hint" in props:
            data = {"answer": "（假）", "facts": [], "errors": [], "not_covered": "無", "suggested_questions": [],
                    "index_hint": "（假）", "related_records": []}
        elif "relevant" in props:   # 工具回傳提煉的分段 worker
            data = {"relevant": False, "facts": [], "errors": [], "summary": ""}
        else:
            data = {"overview": "（假）", "key_progress": [], "results_and_errors": [], "user_preferences": [], "open_items": []}
        return {"message": {"content": json.dumps(data, ensure_ascii=False)}, "prompt_eval_count": 100, "eval_count": 10}
    ollama.chat = fake_chat


def seed_archives(results_dir, seeds):
    """把「之前的存檔」寫進 logs/tool_results/：原文檔（跟 ArchiveMixin._archive_tool_result 同一種檔頭；有 memory 的寫進檔頭）、
    index.md 一行、有 hint 的寫 tools_use_index.md 一行（檢索清單）、動作（memory＝action）寫 actions_index.md 一行（跟 archive._write_archive
    同一種寫法：「最近執行過的動作」與確認關卡的「之前做過」讀它，框架討論紀錄第 45 輪）。"""
    os.makedirs(results_dir, exist_ok=True)
    for s in seeds:
        stem = s["script"].replace("_cmd.py", "").replace(".py", "")
        filename = f"{s['session']}_{s['id']:03d}_{stem}.md"
        header = ["---", f"id: {s['id']}", f"session: {s['session']}", f"ts: {s['ts']}", f"script: {s['script']}",
                  f"skill: {s['skill']}", f"command: EXECUTE: scripts/{s['script']} {' '.join(s.get('args') or [])}".rstrip(),
                  f"cwd: {ROOT}", "container: rmf_sim", "status: PASS", f"chars: {len(s['output'])}", f"task: {s['task']}"]
        header += ([f"memory: {s['memory']}"] if s.get("memory") else []) + ["---"]
        with open(os.path.join(results_dir, filename), "w", encoding="utf-8") as f:
            f.write("\n".join(header) + "\n" + s["output"] + "\n")
        with open(os.path.join(results_dir, "index.md"), "a", encoding="utf-8") as f:
            f.write(f"#{s['id']} | {s['ts'][:16]} | {s['script']} | PASS | {len(s['output'])} 字 | {filename} | "
                    f"任務：{s['task']} | 回答：\n")
        if s.get("hint"):
            with open(os.path.join(results_dir, "tools_use_index.md"), "a", encoding="utf-8") as f:
                f.write(f"#{s['id']} | {s['ts'][:16]} | {s['session']} | {filename} | {s['hint']}\n")
        if s.get("memory") == "action":
            args = " ".join(" ".join(s.get("args") or []).split())[:200]
            head = " ".join(s["output"].strip().split("\n", 1)[0].split())[:160]
            with open(os.path.join(results_dir, "actions_index.md"), "a", encoding="utf-8") as f:
                f.write(f"#{s['id']} | {s['ts'][:16]} | {s['session']} | {s['skill']} | {args} | PASS | {head}\n")


def _flat(text):
    return re.sub(r"\s", "", text or "")


def evaluate(expect, turn):
    """一句使用者訊息的回合結束後，檢查 expect 裡的每個條件，回傳 {條件: bool}。
    reply_* 看這一句回合裡模型所有的 reply（使用者都看得到；多步驟任務常在前一則就報告完、最後一則只是收尾）；第一關列了按鈕問人的，看按鈕上面程式問的那一句。
    只開幾個領域時（turn 的 off：關掉的領域；待辦 #158）照開著的判：該交給的領域（domains_all）都關著 → 程式直接回沒有啟用才對，別的不看；
    一部分關著 → 只看開著的那幾個，答案下面要寫明關著的那一部分沒有查（off_note）。"""
    from agent_core.main_session.gate import OFF
    gone = [d for d in expect.get("domains_all") or () if d in (turn.get("off") or ())]
    if gone and len(gone) == len(expect["domains_all"]):
        return {"off": (turn.get("gate") or {}).get("case") == OFF}
    if gone:
        expect = {**expect, "domains_all": [d for d in expect["domains_all"] if d not in gone]}
    reply = "\n".join(s["reply"] or "" for s in turn["steps"]) or turn.get("asked") or ""
    low = reply.lower()
    skills = [c["skill"] or c["script"] for c in turn["tool_calls"]]
    lookups = [c for c in turn["tool_calls"] if c["script"] in RESULT_SCRIPTS]
    checks = {}
    if "gate" in expect:          # 第一關（〈role〉）：挑到的那一種——寫那一種的名稱、按鈕上的字（領域是「領域的事：<領域的說法>」）或做法
        g = turn.get("gate") or {}
        checks["gate"] = expect["gate"] in (g.get("kind"), g.get("label"), g.get("action"))
    if "gate_domain" in expect:   # 第一關交辦給的那一個領域
        checks["gate_domain"] = (turn.get("gate") or {}).get("domain") == expect["gate_domain"]
    if "domains_all" in expect:   # 這幾個領域，領域 session 都選過（一次或分幾次交辦）；第一關列了按鈕問人的也算（〈再確認〉：看不出來就問人）
        used = {d for c in turn["tool_calls"] for names in [c.get("domains") or [], *(c.get("picks") or [])] for d in names}      # 換過領域的，前面選過的也算
        checks["domains_all"] = (turn.get("gate") or {}).get("action") == "列按鈕" or set(expect["domains_all"]) <= used
    if "reply_all" in expect:
        checks["reply_all"] = all(s.lower() in low for s in expect["reply_all"])
    if "reply_any" in expect:
        checks["reply_any"] = any(s.lower() in low for s in expect["reply_any"])
    if "reply_none" in expect:
        checks["reply_none"] = not any(s.lower() in low for s in expect["reply_none"])
    if "reply_not" in expect:     # [寫法…]（正規表示式）：回覆裡都沒有；問的那一句被照抄的先拿掉（「可以用了嗎」不是說可以用）
        rest = _flat(reply).replace(_flat(turn["user"]), "")
        checks["reply_not"] = not any(re.search(p, rest, re.I) for p in expect["reply_not"])
    if expect.get("not_echo"):    # 照抄問題不算回答
        checks["not_echo"] = _flat(reply) not in (_flat(turn["user"]), _flat(turn["user"]) + "。")
    if "reply_each" in expect:    # [[寫法…]…]：每一組至少寫到一個（正規表示式、不分大小寫；錄下來的那一秒：號碼前後不接別的數字）
        checks["reply_each"] = all(any(re.search(p, reply, re.I) for p in group) for group in expect["reply_each"])
    if "tools_all" in expect:
        checks["tools_all"] = all(s in skills for s in expect["tools_all"])
    if "tools_any" in expect:
        checks["tools_any"] = any(s in skills for s in expect["tools_any"])
    if expect.get("looked_up"):   # 有用技能查過才算（交辦本身不算）：沒查就答的，字剛好對到也不算對
        checks["looked_up"] = any(s and s != "domain_session" for s in skills)
    if "tools_none" in expect:
        checks["tools_none"] = not any(s in skills for s in expect["tools_none"])
    if "archive_lookup" in expect:
        checks["archive_lookup"] = bool(lookups) == expect["archive_lookup"]
    if "archive_ids" in expect:
        used = " ".join(" ".join(c["args"]) for c in lookups)
        checks["archive_ids"] = all(str(i) in used for i in expect["archive_ids"])
    if "guard" in expect:
        checks["guard"] = bool(turn["guards"]) == expect["guard"]
    if "args_any" in expect:      # 某個工具呼叫的參數含有這些字之一（例如找到了正確的目錄）
        used = " ".join(" ".join(c["args"]) for c in turn["tool_calls"])
        checks["args_any"] = any(s in used for s in expect["args_any"])
    if "skill_args" in expect:    # {技能: [字…]}：叫了那個技能、它自己的參數含有其中一個字（交辦那一筆帶著使用者的原話，args_any 分不出是哪個技能拿到的）
        checks["skill_args"] = all(any(any(s in " ".join(c["args"]) for s in words) for c in turn["tool_calls"] if (c["skill"] or c["script"]) == name)
                                   for name, words in expect["skill_args"].items())
    if "skill_args_none" in expect:   # {技能: [字…]}：叫了那個技能、它自己的參數含有其中一個字就不過（例：拿使用者沒提到的那一包去追）
        checks["skill_args_none"] = not any(any(s in " ".join(c["args"]) for s in expect["skill_args_none"].get(c["skill"] or c["script"], ()))
                                            for c in turn["tool_calls"])
    if "skill_head" in expect:    # [[[技能, 字]…]…]：每一組有一個對得上——叫了那個技能、它回的第一行（head）有那個字（空白不算；錨點的「回 技能 字」：設了什麼、答了什麼）
        flat = lambda s: re.sub(r"\s+", "", s or "")
        checks["skill_head"] = all(any(flat(word) in flat(c.get("head")) for name, word in alts for c in turn["tool_calls"] if (c["skill"] or c["script"]) == name)
                                   for alts in expect["skill_head"])
    if expect.get("no_step_limit"):
        checks["no_step_limit"] = not turn["hit_step_limit"]
    if gone:
        checks["off_note"] = bool(turn.get("off_note"))
    return checks


def main():
    scenario_id, out_path = sys.argv[1], sys.argv[2]
    if os.environ.get("EVAL_FAKE") == "1":
        install_fake_model()
    from evals.chat.scenarios import COMMON_FIXTURES, REAL_SCRIPTS, ROSTER, run_fixture, scenario
    sc = scenario(scenario_id)
    seed_archives(os.path.join(ROOT, "logs", "tool_results"), sc.get("seeds", []))

    from agent_core.main_session.agent import SkillAgent
    from agent_core.common.config import DOMAINS_ALL
    from agent_core.common.protocol import action_text, program_message, tool_result_message
    from agent_core.common.turn import _content_for_context, after_turn_compression
    from agent_core.execution import skill_spec

    agent = SkillAgent(model=os.environ.get("EVAL_MODEL", "gemma4:e4b"))
    agent.domains_on = agent.domains_on or DOMAINS_ALL     # 沒有設 AGENT_DOMAINS_ON 就全部打開：基準是全部打開量的（錨點也有該交給別的領域的題目）；
    #                                                        要量只開幾個的，跑之前設那個環境變數，或情境的 state 寫 domains_on（待辦 #153）
    for said in sc.get("memory") or ():            # 按「記住」存過的（要記的事就是原話、沒說到東西：每一次都給 AI 看）
        agent.memory_add(said, said)
    if sc.get("memory"):
        agent._memory_write([{**x, "at": x["at"] - 90 * 86400} for x in agent.memory_items()])
    agent.reset_conversation()
    for k, v in (sc.get("state") or {}).items():
        setattr(agent, k, v)
    agent.roster_reader = sc.get("roster") or ROSTER              # 第一關查的名單：這個情境的世界（不碰真的調度系統）
    if sc.get("work"):            # 這個情境自己的工作目錄：預設是專案的複本，裡面有評測自己的題目與答案，領域 session 會翻到（待辦 #126）
        agent.current_cwd = os.path.join(ROOT, "work")
        for path, text in sc["work"].items():
            os.makedirs(os.path.dirname(os.path.join(agent.current_cwd, path)), exist_ok=True)
            with open(os.path.join(agent.current_cwd, path), "w", encoding="utf-8") as f:
                f.write(text)
    fixtures = {**COMMON_FIXTURES, **(sc.get("fixtures") or {})}
    real_exec = agent._exec_script

    def fixture_exec(script_name, script_path, clean_args, extra_env=None):
        fx = fixtures.get(script_name)
        if fx is not None:
            return run_fixture(fx, script_name, clean_args, agent)      # 跑了真腳本那一段的，收據照真的交出去
        if script_name in REAL_SCRIPTS:
            return real_exec(script_name, script_path, clean_args, extra_env=extra_env)
        return (f"[ERROR] （評測環境）沒有為 {script_name} {' '.join(clean_args)} 準備假資料：這個情境用不到它，請換別的做法。")

    agent._exec_script = fixture_exec
    agent.roster_run = lambda script, args: fixture_exec(script, os.path.join(agent.base_path, "scripts", script), list(args))     # 名單是現成技能的領域（容器、檔案）：跟技能看到的同一個世界
    skill_map = agent._script_skill_map()
    started = time.time()
    turns, all_calls = [], []
    for spec in sc["turns"]:
        t0 = time.time()
        perf_before = len(agent.perf_calls)
        decision = agent.start_turn(spec["user"])                # 第一關（agent_core/main_session/gate.py，〈role〉）：跟 CLI／Web 一樣
        turn = {"user": spec["user"], "steps": [], "tool_calls": [], "guards": [], "final_reply": "", "hit_step_limit": False,
                "gate": domain_calls.gate(decision), "asked": decision.get("ask") or "", "off": list(agent.domain_registry()["off"])}
        for _ in range(MAX_STEPS):
            if domain_calls.gate_stops(decision):                   # 列了按鈕（等人按）或程式照做了：這一回合不叫主模型
                turn["final_reply"] = "（第一關列了按鈕：" + "、".join(b["text"] for b in decision["buttons"]) + "）" \
                    if decision["buttons"] else decision.get("text") or ""
                break
            raw = agent.ask_ai()
            parsed = agent.parse_reply(raw)
            agent.messages.append({"role": "assistant", "content": raw})
            turn["steps"].append({"thought": parsed["thought"], "reply": parsed["reply"],
                                  "action": action_text(parsed["action"]) if parsed["action"] else None, "valid": parsed["valid"]})
            turn["final_reply"] = parsed["reply"]
            agent.case_reply(parsed["reply"])                       # 跟 CLI／Web 一樣：回給人的那一則記下來（一句話一份、是幾點查的）
            guard = agent.guard_check(parsed)
            if guard:
                turn["guards"].append(guard)
                if sc.get("guard", "deny") != "approve":
                    agent.messages.append({"role": "user", "content": tool_result_message(agent.guard_denied_text(guard), parsed["action"])})
                    break
            # 領域 session 停在確認關卡：照情境的 guard 回答（evals/domain_calls.py）
            result = domain_calls.settle(agent, parsed, agent.run_tool(parsed, approved=bool(guard)), turn, guard=sc.get("guard", "deny"))
            if not result:
                # 沒執行卻說做完了、依領域的報告回答時 answers 沒有通過核對、列了編號的項目沒有都答：跟 CLI／Web 一樣交回一次
                claim = agent.reply_check(parsed)
                domain_calls.record_answers(agent, parsed, turn)
                if claim:
                    turn.setdefault("claim_nudges", 0)
                    turn["claim_nudges"] += 1
                    agent.messages.append(program_message(claim))   # 跟 CLI／Web 一樣：程式的提醒，角色是系統
                    continue
                rendered = domain_calls.finalize(agent, parsed, turn)    # 依報告回答：使用者看到的是程式照項目排好的回答
                if rendered is not None:
                    turn["final_reply"] = rendered
                done = next((c["book"] for c in reversed(turn["tool_calls"]) if c.get("book")), None)
                if done and done["asks"] and agent.last_reply_program:   # 照手冊做的：判 AI 寫的那一段（下面附的系統原文不算它答的）；AI 寫的沒過核對的只有原文
                    turn["steps"][-1]["reply"] = done["said"] or parsed["reply"]
                break
            payload = action_text(parsed["action"])
            token = os.path.basename(payload.split()[0]) if payload else ""
            script = agent._normalize_script_name(token)
            is_doc = bool(skill_spec.spec_path(agent.tools_dir, token[:-3] if token.endswith(".md") else token))
            if parsed["action"].get("task"):                   # 交辦：領域 session 與它用到的技能（evals/domain_calls.py）
                for call in domain_calls.calls(agent, parsed, result):
                    turn["tool_calls"].append(call)
                    all_calls.append(call)
            elif not is_doc:
                args = agent._parse_script_args(script, payload.split(maxsplit=1)[1] if len(payload.split(maxsplit=1)) > 1 else "")
                call = {"script": script, "skill": skill_map.get(script) or ("result_recall" if script == "result_recall_cmd.py" else None),
                        "args": args, "status": "ERROR" if result.lstrip().startswith(("[ERROR]", "[DENIED]")) else "PASS",
                        "head": result.strip().splitlines()[0][:200] if result.strip() else "",       # 回的第一行（跟領域 session 的每一步一樣；錨點的「回 技能 字」）
                        "result_id": agent.last_result_id, "result_tokens": agent.count_tokens(result)}
                turn["tool_calls"].append(call)
                all_calls.append(call)
            content = _content_for_context(result, agent.count_tokens(result), agent=agent, use_summary=True)
            agent.messages.append({"role": "user", "content": tool_result_message(content, parsed["action"])})
            if agent.stuck:                                    # 卡住偵測：跟 CLI／Web 一樣停下來
                turn["stuck"] = agent.stuck
                break
        else:
            turn["hit_step_limit"] = True
        turn["off_note"] = agent.off_note()                     # 跟 CLI／Web 一樣：也說到沒有啟用的領域，答案下面寫明那一部分沒有查
        agent.case_end()
        after_turn_compression(agent, False, lambda text: turn.setdefault("notices", []).append(text))
        turn["unwritten"] = agent.unwritten()                   # 使用者要寫的檔案、回合結束時本機還沒有的（agent_core/verification/turn_guard.py）
        perf = agent.perf_calls[perf_before:]
        turn["main_calls"] = sum(1 for p in perf if p["kind"] == "main")
        turn["side_calls"] = sum(1 for p in perf if p["kind"] != "main")
        turn["prompt_tokens"] = sum(p.get("prompt_tokens") or 0 for p in perf)
        turn["eval_tokens"] = sum(p.get("eval_tokens") or 0 for p in perf)
        turn["prompt_ms"] = round(sum(p.get("prompt_ms") or 0 for p in perf), 1)
        turn["seconds"] = round(time.time() - t0, 1)
        turn["checks"] = evaluate(spec.get("expect") or {}, turn)
        turn["passed"] = all(turn["checks"].values())
        turns.append(turn)
    seen, reruns = set(), 0
    for c in all_calls:
        key = (c["script"], tuple(c["args"]))
        if c["script"] not in RESULT_SCRIPTS and key in seen:
            reruns += 1
        seen.add(key)
    out = {"scenario": scenario_id, "model": agent.model,
           "passed": all(t["passed"] for t in turns), "turns": turns, "reruns": reruns,
           "seconds": round(time.time() - started, 1), "perf": agent.perf_calls,
           "context_tokens_end": agent.context_tokens()}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
