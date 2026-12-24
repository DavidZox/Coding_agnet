"""評測的 worker（evals/chat/worker.py、evals/ops/worker.py）共用：第一關的決定怎麼記（gate）、「交辦」的那一步怎麼收尾、怎麼記（系統推來的事件
直接交辦時，job 的每一步照 job_steps 記）。

- 確認關卡（領域 session 碰到會改狀態的工具）照情境的 guard 回答（approve 同意、deny 不同意），跟主對話的確認關卡一樣算進 guards。
- 記成 tool_calls：交辦一筆（skill＝domain_session，附子目標、模型寫的項目、背景與限制、其中不是原話被拿掉的（dropped）、程式整句放進項目的
  問句（added）、選過的領域、領域 session 的狀態、工作編號、交辦的結果 #編號），
  領域 session 的每一步各一筆（via＝domain_session；工具附參數，有骨架的技能附參數的值），有骨架的技能再把骨架裡執行的工具各記一筆
  （via＝那個技能）——情境的「用了哪個工具」照樣看得到。交辦沒過核對（[ERROR]）時只有交辦那一筆、狀態 ERROR。
- 依報告回答：這一步的 answers 與核對的結果記進那一步（record_answers）；最後的回答換成程式照項目排好的那一份（finalize：
  使用者看到的就是它，評測照它計分）。"""
import os
import shlex

from agent_core.common.config import DOMAIN_JOBS_DIRNAME
from agent_core.main_session.gate import BUTTONS, PROGRAM
from agent_core.records.jobstore import JobStore


def gate(decision):
    """第一關的決定（agent.start_turn；〈role〉）→ 這一回合記的那一筆（問先前的：照的那幾行、答案、要打開的存過的結果、照的行沒有人問的名字；
    先前的東西裡沒有人說的名字而交回重挑；交辦：核對過的要做什麼，空的是照原話；理由寫的名稱跟編號不是同一行、照名稱的：編號指的那一行 filled）。"""
    return {k: decision.get(k) for k in ("action", "case", "kind", "label", "domain", "reason", "job", "buttons", "cited", "answer", "open",
                                         "unnamed", "missing", "goal", "filled")}


def gate_stops(decision):
    """第一關列了按鈕（等人按）或程式照做了（回「對嗎？」）：這一回合不叫主模型。"""
    return decision["action"] in (BUTTONS, PROGRAM)


def settle(agent, parsed, result, turn, guard="approve"):
    """領域 session 停在確認關卡：照情境的 guard 回答（算進 guards；這個模型做不穩的問題先問使用者的另記 limit_asks）。回傳最後的結果。"""
    while agent.domain_pending:
        p = agent.domain_pending
        turn.setdefault("domain_asks", []).append(p["question"])
        if p["kind"] == "limit":                         # 這個模型做不穩的問題先問使用者（硬限制第二輪）：另記，不算確認關卡（不是會改狀態的動作）
            turn.setdefault("limit_asks", []).append(p["question"])
        elif isinstance(turn.get("guards"), list):       # 主對話的評測記每一次的關卡；維運記次數
            turn["guards"].append({"question": p["question"], "via": "domain_session"})
        else:
            turn["guards"] = turn.get("guards", 0) + 1
        result = agent.answer_domain("是" if guard == "approve" else "否")
        result = result if result is not None else ""
    return result


def calls(agent, parsed, result):
    """交辦的這一步 → tool_calls 的紀錄。"""
    task = parsed["action"]["task"]
    status = "ERROR" if result.lstrip().startswith(("[ERROR]", "[DENIED]")) else "PASS"
    items = [x["quote"] for x in task.get("items") or []]           # 每一項是使用者的原話（框架討論紀錄第 27 輪）
    entry = {"script": None, "skill": "domain_session", "domain": "domain_session", "goal": task.get("goal", ""), "items": items,
             "background": [x["quote"] for x in task.get("background") or []],       # 背景與限制（第 32 輪的 U1）
             "constraints": [x["quote"] for x in task.get("constraints") or []],
             "args": [task.get("goal", "")] + items, "status": status, "result_id": None}
    tasks = agent._domain_turn["tasks"]       # 收下的那一筆：子目標與模型寫的項目對得上（項目可能被程式拿掉或整句換掉，第 33、34 輪）
    d = tasks[-1] if status == "PASS" and tasks and [tasks[-1]["goal"], tasks[-1]["written"]] == [task.get("goal", ""), items] else None
    job = JobStore(os.path.join(agent.script_dir, "logs", DOMAIN_JOBS_DIRNAME)).load(d["job"]) if d and d.get("job") else None
    if not job:
        return [entry]
    entry.update(result_id=d.get("result_id"), job=job["id"], session_status=job["status"], domains=list(job["domains"]),
                 picks=[p["domains"] for p in job["picks"]], steps=len(job["steps"]), turns=job["turns"], forms=job["forms"],
                 dropped=list(job["dropped"]), added=list(job["added"]),   # 不是原話被拿掉的、程式整句放進項目的問句（第 33、34 輪）
                 book=book(job))
    return [entry] + job_steps(job)


def book(job):
    """照領域手冊做的（domain_session._book）→ {asks: 用了哪幾節, none: 沒有照手冊做的原因, listed: 給 AI 挑的那幾節, thought, dropped: AI 寫的沒過核對、只給人看原文的那幾份的原因,
    said: 給人看的那一則裡 AI 寫的（評測只判這一段：下面附的原文是系統的）}；沒有翻手冊是 None。"""
    b = job.get("book")
    return b and {"asks": list(dict.fromkeys(p["ask"] for p in b["parts"])), "none": b["none"], "listed": b["listed"], "thought": b["thought"],
                  "dropped": [p["problems"] for p in b["parts"] if p["problems"]], "said": b["said"]}


def job_steps(job):
    """領域 session 的 job 用過的每一個技能 → tool_calls 的紀錄（有骨架的技能另外列它執行的每一個工具）。"""
    out = []
    for st in (job or {}).get("steps") or []:
        args = ([str(v["value"]) if not isinstance(v["value"], list) else "、".join(map(str, v["value"])) for v in st["params"].values()]
                if st["kind"] == "composite" else _split(st["args"]))
        out.append({"script": None, "skill": st["skill"], "via": "domain_session", "kind": st["kind"], "args": args, "status": st["status"],
                    "head": st["head"], "result_ids": st["result_ids"], "summarized": st.get("summarized", False)})
        for o in (st.get("composite") or {}).get("outputs") or []:
            out.append({"script": None, "skill": o["tool"], "via": st["skill"], "args": o["args"], "status": o["state"], "result_id": o["result_id"]})
    return out


def _split(args):
    try:
        return shlex.split(args)
    except ValueError:
        return [args] if args else []


def record_answers(agent, parsed, turn):
    """依報告回答的那一步：answers 與沒過核對的項目記進 turn 的最後一步（不是這種回答就不記）。"""
    if parsed.get("action") or not agent.domain_items() or agent.last_reply_program:       # 照手冊做好的那一則是程式回的，沒有 answers
        return
    turn["steps"][-1].update(answers=parsed.get("answers") or [],
                             answer_problems={str(k): v for k, v in agent._answer_problems(parsed).items()})


def finalize(agent, parsed, turn):
    """回合結束時：依報告回答的話，回傳程式照項目排好的回答（也寫進最後一步的 reply）；不是就回 None。"""
    rendered = agent.domain_render(parsed)
    if rendered is not None:
        turn["steps"][-1]["reply"] = rendered
    return rendered
