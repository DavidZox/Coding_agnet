"""回覆協議與訊息包裝：解析主模型的 JSON 回覆、把工具結果包成主對話訊息、判斷回傳是不是規格文件或已提煉的結果。"""
import json
import os
import re
from .config import (DOMAIN_RESULT_HEAD, REPLY_ARGS_CHARS, REPLY_COMMAND_CHARS, REPLY_THOUGHT_CHARS, SKILL_DOC_PREFIX, TOOL_RESULT_FRAME,
                     TOOL_SUMMARY_TAG)
from . import prompt_files

_FRAME = "harness/tool_results.md"   # 工具結果的框架句（【系統回傳】是程式認的標記，留在程式）
_CAPS = (("thought", REPLY_THOUGHT_CHARS),)            # 回覆的字串上限（schemas.agent_reply_schema；reply 不設上限）
_ACTION_CAPS = (("command", REPLY_COMMAND_CHARS), ("args", REPLY_ARGS_CHARS))
_TASK_COMMANDS = ("task", "交辦")                      # 交辦寫成了技能（_task_command）


def quote_cli_arg(arg):
    """含空白／引號的參數以雙引號包住（與規格範例一致，shlex 可還原）。"""
    arg = str(arg)
    if arg == "" or any(c.isspace() for c in arg) or '"' in arg or "'" in arg:
        return '"' + arg.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return arg


def parse_answers(value):
    """依報告回答的 answers（主對話與領域 session 的回報）→ [{"item": int, "status": "answered"／"not_found", "text": str, "refs": [str]}]；
    格式不對的那一筆不要。開頭寫「現在做不到」（CANNOT）的一律是沒有答到、不帶出處：沒有查任何東西（AI 常寫成答到了，再編一個出處）。"""
    out = []
    for a in value if isinstance(value, list) else []:
        if not isinstance(a, dict):
            continue
        try:
            item = int(a.get("item"))
        except (TypeError, ValueError):
            continue
        refs = a.get("refs")
        refs = [" ".join(str(x).split()) for x in (refs if isinstance(refs, list) else [refs]) if x is not None and str(x).strip()]
        status = str(a.get("status") or "").strip()
        status = status if status in ("answered", "not_found") else "answered"
        text = str(a.get("text") or "").strip()
        if text.startswith(CANNOT):
            status, refs = "not_found", []
        out.append({"item": item, "status": status, "text": text, "refs": refs})
    return out


def _quotes(raw):
    """[{"quote"}]：去掉多餘的空白與空的。另外寫了 item 的舊寫法只取 quote、quote 是空的才用 item，只寫成字串的也當成原話。"""
    out = []
    for x in raw if isinstance(raw, list) else [raw]:
        if x is None:
            continue
        quote = " ".join(str((x.get("quote") or x.get("item") or "") if isinstance(x, dict) else x).split())
        if quote:
            out.append({"quote": quote})
    return out


def _task(e):
    """交辦 → {"goal", "background", "constraints", "items"}：每一筆是使用者的原話（_quotes）——都由 run_task 核對是不是使用者說過的話
    （框架討論紀錄第 27 輪）；背景與限制是第 32 輪的 U1，沒寫的是空的。"""
    return {"goal": " ".join(str(e.get("goal") or "").split()), "background": _quotes(e.get("background") or []),
            "constraints": _quotes(e.get("constraints") or []), "items": _quotes(e.get("items"))}


def _task_command(args):
    """寫成技能的交辦（command 是 task 或 交辦）的參數 → 交辦（_task）：JSON（多包一層 task 的也收）或一句要做什麼；讀不懂的 goal 是空的（run_task 會說怎麼寫）。
    第一關挑了「自己做」的回合，後面的回覆格式只給寫技能，程式的提醒卻叫它填「交辦」（harness/domain.md 的 tool_blocked）：它只能這樣寫（設計筆記 2.275）。"""
    if not isinstance(args, dict):
        text = str(args or "").strip()
        try:
            args = json.loads(text) if text.startswith("{") else {"goal": text if re.search(r"\w", text) else ""}
        except ValueError:
            args = {}
    return _task(args["task"] if isinstance(args.get("task"), dict) else args)


def parse_agent_reply(raw):
    """模型回覆（JSON 字串）→ {"thought", "reply", "action", "answers", "valid", "cut"}。

    action 正規化為 None、{"command": str, "args": str}，或「交辦」{"task": {"goal": str, "background", "constraints", "items": [{"quote": str}]}}
    （agent_core/main_session/orchestrator.py；項目去掉空白與空的，數量與長度由 run_task 核對）。不是合法 JSON 時 valid=False、reply=原文、
    action=None：降級成「只顯示文字、不執行任何東西」，絕不退回用文字比對找指令（那正是要避免的誤觸發來源）。
    對非 format= 強制的後端保留一點容錯：args 給成陣列／物件、把整行 `EXECUTE: ...` 塞進 command、
    command 裡夾帶參數、交辦寫成技能（_task_command），都會被整理成同一種形狀；command 寫成 null／none 的跟 action 填 null 一樣（e4b 收尾時這樣寫，第 5 步 5-1 的評測）。
    answers 是依交辦的報告回答的每一項（沒有時是空的清單，parse_answers）。cut：寫到字串上限（被截斷）的欄位（thought、command、args；
    REPLY_*_CHARS），呼叫的一方重問一次（conversation.ask_ai），還是被截斷就 drop_cut。"""
    text = (raw or "").strip()
    if text.startswith("```"):  # format= 下不會出現，保險去掉程式碼區塊包裹
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        data = None
    if not isinstance(data, dict):
        return {"thought": "", "reply": (raw or "").strip(), "action": None, "answers": [], "valid": False, "cut": []}

    thought = str(data.get("thought") or "").strip()
    reply = data.get("reply")
    reply = "" if reply is None else str(reply).strip()
    answers = parse_answers(data.get("answers"))
    action = data.get("action")
    cut = [k for k, n in _CAPS if isinstance(data.get(k), str) and len(data[k]) >= n]
    if isinstance(action, dict):
        cut += [k for k, n in _ACTION_CAPS if isinstance(action.get(k), str) and len(action[k]) >= n]
    norm = None
    if isinstance(action, dict) and isinstance(action.get("task"), dict):
        task = _task(action["task"])
        norm = {"task": task} if task["goal"] or task["items"] else None
        return {"thought": thought, "reply": reply, "action": norm, "answers": answers, "valid": True, "cut": cut}
    if isinstance(action, str) and action.strip().lower() not in ("", "null", "none"):
        action = {"command": action, "args": ""}
    if isinstance(action, dict):
        command = str(action.get("command") or "").strip()
        args = action.get("args")
        if isinstance(args, list):
            args = " ".join(quote_cli_arg(a) for a in args)
        elif isinstance(args, dict):
            args = " ".join(quote_cli_arg(v) for v in args.values())
        args = "" if args is None else str(args).strip()
        if command.upper().startswith("EXECUTE:"):
            command = command[len("EXECUTE:"):].strip()
        head, _, rest = command.partition(" ")
        if head in _TASK_COMMANDS:
            return {"thought": thought, "reply": reply, "action": {"task": _task_command(action.get("args") or rest)}, "answers": answers, "valid": True, "cut": cut}
        if rest.strip():  # command 夾帶了參數："scripts/cd_cmd.py /opt" → 拆到 args 前面
            # 同樣的參數 command 與 args 都寫了一次（實測 ops worker 常這樣）：只留一份，不然參數會重複（ls rmf_sim ls）
            same = " ".join(rest.split()) == " ".join(args.split()) or (args and " ".join(args.split()).startswith(" ".join(rest.split())))
            command, args = head, (args if same else rest.strip() + (" " + args if args else ""))
        if command and command.lower() not in ("null", "none"):
            norm = {"command": command, "args": args}
    return {"thought": thought, "reply": reply, "action": norm, "answers": answers, "valid": True, "cut": cut}


def drop_cut(parsed):
    """寫到字串上限、重問一次還是被截斷的回覆 → (不執行動作的 parsed, 存進對話的原文)。command／args 被截斷的，action 換成 None
    （截斷的參數不能執行）；被截斷的 thought 照樣留著、後面接一句說明。存進對話的是重新組的 JSON（沒有那段截斷的參數）：
    對話裡不留下一大段重複的字（跟空白回覆的重試同一個原則，conversation.ask_ai）。"""
    out = dict(parsed, cut=[])
    mark = prompt_files.load("harness/reminders.md", "cut_mark")
    for k, _ in _CAPS:
        if k in parsed["cut"]:
            out[k] = parsed[k] + mark
    if {"command", "args"} & set(parsed["cut"]):
        out["action"] = None
    # 跟 schema 同一個順序（schemas.agent_reply_schema：action 放最後）
    raw = json.dumps({"thought": out["thought"], "reply": out["reply"], "answers": out["answers"], "action": out["action"]}, ensure_ascii=False)
    return out, raw


CANNOT = "現在做不到"      # 領域的文件寫了現在做不到的（SKILLS.md「現在做不到的：」）：回報那一項的字照提示用這幾個字開頭


def no_answer(text):
    """沒有答到的那一項（not_found）給人看的字：寫了現在做不到的照它寫，其他的前面加「查不到。」。"""
    return text if text.startswith(CANNOT) else f"查不到。{text}"


def answers_text(answers):
    """answers 的純文字（壓縮、對話片段存檔用：回答的內容不能因為寫在 answers 就在摘要裡不見）。"""
    return "\n".join(f"{a['item']}. " + (no_answer(a["text"]) if a["status"] == "not_found" else a["text"])
                     + (f"（出處：{'、'.join(a['refs'])}）" if a["refs"] else "") for a in answers or [])


def action_text(action):
    """action 的單行文字表示（顯示與軌跡用）：`command args`；交辦是「→ 交辦：子目標（項目：…）」。"""
    if not action:
        return ""
    if action.get("task"):
        return f"→ 交辦：{action['task'].get('goal', '')}（項目：{'；'.join(x['quote'] for x in action['task'].get('items') or [])}）"
    return f"{action['command']} {action['args']}".strip()


def tool_result_message(content, action=None):
    """把工具結果包成進主對話的 user 訊息（CLI 三種模式、Web、捨棄通知統一用這個）。
    第一行固定 [tool result]（HARNESS_MARKERS 判定、壓縮切點、軌跡都認它），第二行是框架句：明說這是系統執行
    上一輪 action 的結果、不是使用者提供的、不要感謝使用者。

    為什麼寫在每一則裡而不是只寫在 AGENT.md：工具結果只能以 user 角色進入主對話——實測 Ollama 的 gemma4 模板會把
    role=tool 的訊息整個丟掉（模型完全看不到內容）；而 AGENT.md 的 Harness Messages 規則對 4B 模型不夠，實測仍回
    「感謝您提供的語義地圖」。影像分析結果（web_app.flows._run_vision_subsession）用的是同一招。
    不改成系統的角色（program_message）：工具結果是工具帶回來的外面的資料（檔案、紀錄、網頁的字），不是程式自己寫的話；系統的話模型
    照著做、權限最高，外面的資料不升到那一層（使用者 2026-12-21；參考資料 R68、R69），照舊放使用者的位置、開頭標明是系統回傳的。
    action 可給 parse_reply 的 action dict 或指令字串，只取腳本檔名放進框架句方便模型對應。"""
    label = ""
    if isinstance(action, dict) and action.get("task"):
        label = "交辦"
    elif isinstance(action, dict) and action.get("command"):
        label = os.path.basename(str(action["command"]).strip())
    elif isinstance(action, str) and action.strip():
        label = os.path.basename(action.strip().split()[0])
    what = prompt_files.load(_FRAME, "frame_action", label=label) if label else prompt_files.load(_FRAME, "frame_action_plain")
    frame = TOOL_RESULT_FRAME + prompt_files.load(_FRAME, "frame", what=what)
    tail = TOOL_RESULT_FRAME + prompt_files.load(_FRAME, "frame_tail")   # 結尾再提醒一次：長輸出時開頭那句離模型太遠
    return f"[tool result]\n{frame}\n{content}\n{tail}"


PROGRAM_ROLE = "system"     # 程式寫給模型、放在對話中間的話的角色（使用者 2026-12-20：程式做的，角色都寫系統）


def program_message(text):
    """程式寫給模型、放在對話中間的一則（先查到的、交回重挑、再問一次、載入的先前的東西、提醒）：角色是系統，不是使用者——AI 習慣說「使用者說…」，
    標成系統它才不會把程式的話說成人說的（使用者 2026-12-20；第一關的交回重挑實測兩個模型都說成「使用者指出」，設計筆記 2.244）。
    第一關的那幾則只放進那一次送出的快照；對不對站取消了「對嗎？」的那一句（gate.start_turn、agree.note）放進對話；程式核對後交回的提醒（turn_guard.reply_check）由 CLI、Web、主對話與維運的評測接進對話
    （設計筆記 2.245）——〈這段對話〉、壓縮時留下的使用者原話都只收使用者的角色，摘要與存檔標 [harness]。工具結果不用這個（tool_result_message）。
    Ollama 的 gemma4 把對話中間的 system 照原位放（實測 e4b、26b 都答得出是系統說的、照著它給的事實回答）。"""
    return {"role": PROGRAM_ROLE, "content": text}


def is_skill_doc_result(result):
    """result 是否為 run_tool 載入規格文件的回傳（而非腳本執行結果）。"""
    return bool(result) and result.lstrip().startswith(SKILL_DOC_PREFIX)


def is_exempt_result(result, tool_tokens):
    """不套用工具回傳門檻的結果：技能規格文件，以及本身已經是任務導向擷取的結果（result_recall 的輸出，以
    TOOL_SUMMARY_TAG 開頭）——後者再摘要一次只會摘要的摘要、多一次模型呼叫。所有腳本輸出（包括分析型的
    --watch／--duration、場域地圖）都走同一套規則——超過門檻就交給獨立 session 做任務導向擷取。
    CLI／Web 的 ⚠️ 標記與 _content_for_context 共用這個判斷。"""
    # 交辦的結果（領域 session 的報告，程式整理、出處核對過，DOMAIN_RESULT_HEAD 開頭）同理
    return is_skill_doc_result(result) or result.startswith((TOOL_SUMMARY_TAG, DOMAIN_RESULT_HEAD))
