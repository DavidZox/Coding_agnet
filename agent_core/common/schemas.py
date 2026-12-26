"""給 Ollama format= 的 JSON schema：主對話回覆、領域 session 的回覆、滾動摘要、工具摘要、提煉、第 1 級修正、聽懂人說的話（從程式列的挑）。"""
from .config import (DOMAIN_ANSWER_CHARS, DOMAIN_GOAL_CHARS, DOMAIN_ITEM_CHARS, DOMAIN_ITEMS_MAX, DOMAIN_REFS_MAX, PICK_REASON_CHARS,
                     REPLY_ARGS_CHARS, REPLY_COMMAND_CHARS, REPLY_THOUGHT_CHARS, SCHEMA_MAX_CHARS)

DOMAIN_REPLY_CHARS = 600         # 領域 session 每一輪的 reply（一句這一步在做什麼，回報時一句總結）
DOMAIN_SKILL_CHARS = 80          # 領域 session 選的技能名稱
DOMAIN_MUST_MIN_CHARS = 8        # 程式保證要答的項目（_answer 的 must）的回答至少幾個字


def _text(n):
    """字串欄位都有上限（同視覺提取的教訓：小模型偶爾會在陣列或字串裡失控，有上限就一定是合法的 JSON）。上限要在 SCHEMA_MAX_CHARS（2000）
    以內：Ollama（llama.cpp 的文法）不套用更大的 maxLength，寫大了就在這裡報錯，不會默默沒有上限。"""
    if n > SCHEMA_MAX_CHARS:
        raise ValueError(f"maxLength {n} 超過 {SCHEMA_MAX_CHARS}：Ollama 不會套用這個上限")
    return {"type": "string", "maxLength": n}


# 🧷 回覆協議：模型每次回覆都是一個 JSON 物件 {thought, reply, action}。執行與否只看 action 欄位，
# reply 裡不論寫了什麼（包括解釋、舉例時抄出來的 `EXECUTE: ...` 字串）都不會被執行——這是「實體隔離」：
# 給人看的文字與給系統執行的指令分開存放，不再用文字比對從回覆裡找指令。以 Ollama 的 format= schema 強制
# 結構（與摘要同一機制），小模型不需要自律「解釋時不要輸出指令」。
# action 為 null、{"command": 技能名稱｜規格標明的腳本路徑, "args": 參數字串}，或（有領域時）「交辦」{"task": {"goal": 子目標,
# "background": [{"quote"}], "constraints": [{"quote"}], "items": [{"quote": 使用者的原話}]}}（agent_core/main_session/orchestrator.py：交給領域 session，
# 不指定領域；每一筆一字不改地抄使用者的原話、程式核對，items 的原話就是要回答的項目，背景與限制只用來理解——框架討論紀錄第 6 輪的 B、第 27、32 輪）。
# args 是字串而不是物件，因為所有技能腳本都吃位置參數、規格文件的寫法也是位置參數，這樣既有的 tools/*.md 一份都不用改：
# 規格裡的 `EXECUTE: <路徑> <參數>` 範例就對應 command=<路徑>、args=<參數>。
# items：這一回合交辦、有報告的項目數。有的時候多一個 answers：每一項一筆 {item: 編號, status: answered／not_found,
# text: 回答或查不到的原因, refs: 報告裡的出處}，程式核對之後照項目排給使用者；還要做別的動作時填 []。
# 欄位順序就是生成順序（Ollama 照 schema 的順序輸出）：action 一律放最後，回覆寫完 action 就結束，跟 AGENT.md 的範例一樣
# （answers 排在 action 後面時，模型照範例寫完 action 要收尾的 `"}}` 不合法，結尾的符號就寫進了 args）。
# thought、command、args 也有上限（REPLY_*_CHARS）：寫到上限＝被截斷，protocol.parse_agent_reply 記在 cut。reply 不設上限
# （給使用者的回答可能比 2000 字長，Ollama 又不套用超過 2000 的上限；config 的說明）。


def _answer(items, must=()):
    """answers 的一筆。must：程式知道一定答得出來的項目編號（系統推來的事件的建議：附上了已知就是根據；框架討論紀錄第 2 節〈第 28 步：分好已知量完之後
    （定案）〉）——照項目分開寫（anyOf）：這幾項的 status 只有 answered、文字至少 DOMAIN_MUST_MIN_CHARS 個字，Ollama 的文法照它擋；其他項目照舊。"""
    def one(nums, statuses, text):
        p = {"item": {"type": "integer", "enum": nums}, "status": {"type": "string", "enum": statuses},
             "text": text, "refs": {"type": "array", "items": _text(DOMAIN_ITEM_CHARS), "maxItems": DOMAIN_REFS_MAX}}
        return {"type": "object", "properties": p, "required": list(p)}
    free = [k for k in range(1, items + 1) if k not in must]
    rows = ([one(free, ["answered", "not_found"], _text(DOMAIN_ANSWER_CHARS))] if free else []) \
        + ([one(sorted(must), ["answered"], dict(_text(DOMAIN_ANSWER_CHARS), minLength=DOMAIN_MUST_MIN_CHARS))] if must else [])
    return rows[0] if len(rows) == 1 else {"anyOf": rows}


def _task_item():
    """交辦的一項：quote＝使用者的原話裡、這一項在問的那一段（一字不改，orchestrator._check_task 核對），程式把它當成要回答的項目——
    不另外寫項目：主 session 轉述的項目會改了問題的意思（框架討論紀錄第 26、27 輪）。"""
    p = {"quote": _text(DOMAIN_GOAL_CHARS)}
    return {"type": "object", "properties": p, "required": list(p)}


def agent_reply_schema(tasks=False, items=0, tools=True):
    """主模型同一回合後面的回覆 {thought, reply, action}（第一次回覆是 first_schema；agent_core/main_session/gate.py）：tools＝可以用技能（挑了「一般對話」
    的那一種時沒有：action 只能是 null）；tasks＝可以再交辦（這一回合交辦過、報告回來了才有——第一次交辦是第一次回覆寫 goal、程式照欄位寫交辦單；
    挑了自己做、做到一半才想交辦的寫成技能 task，程式收成交辦：protocol._task_command）；
    items＝這一回合交辦的報告要回答的項目數（有才多 answers）。"""
    actions = [{"type": "null"}]
    if tools:
        actions.append({"type": "object", "properties": {"command": _text(REPLY_COMMAND_CHARS), "args": _text(REPLY_ARGS_CHARS)},
                        "required": ["command", "args"]})
    if tasks:
        # 背景與限制排在 items 前面：先挑出使用者說明的現況與要求的限制，剩下的問的、要做的才是要回報的項目（框架討論紀錄第 32 輪的 U1）
        task = {"type": "object", "properties": {
            "goal": _text(DOMAIN_GOAL_CHARS),
            "background": {"type": "array", "items": _task_item(), "maxItems": DOMAIN_ITEMS_MAX},
            "constraints": {"type": "array", "items": _task_item(), "maxItems": DOMAIN_ITEMS_MAX},
            "items": {"type": "array", "items": _task_item(), "minItems": 1, "maxItems": DOMAIN_ITEMS_MAX}},
            "required": ["goal", "background", "constraints", "items"]}
        actions.append({"type": "object", "properties": {"task": task}, "required": ["task"]})
    props = {"thought": _text(REPLY_THOUGHT_CHARS), "reply": {"type": "string"}}
    if items:
        props["answers"] = {"type": "array", "maxItems": items, "items": _answer(items)}
    props["action"] = {"anyOf": actions}
    return {"type": "object", "properties": props, "required": list(props)}


def domain_session_schema(domains, items, states=("domains", "skill", "report"), must=()):
    """領域 session 每一輪的回覆（agent_core/domain_session/domain_session.py，F4）：state 是三種之一——domains（選領域）、skill（用一個技能：只寫名稱，
    參數在下一輪的表單填，domain_form_schema）、report（回報）。欄位都要寫（用不到的寫空的），程式照 state 取用與核對；欄位的順序就是
    生成的順序（先寫理由與狀態，最後一句 reply）。states：這一輪可以寫的 state（用到上限、請它照做到的回報時只有 report）；
    must：回報時一定要答的項目（_answer）。"""
    props = {"thought": _text(REPLY_THOUGHT_CHARS),
             "state": {"type": "string", "enum": list(states)},
             "domains": {"type": "array", "items": {"type": "string", "enum": list(domains)}, "maxItems": max(1, len(domains))},
             "skill": _text(DOMAIN_SKILL_CHARS),
             "answers": {"type": "array", "items": _answer(max(1, items), must), "maxItems": max(1, items)},
             "reply": _text(DOMAIN_REPLY_CHARS)}
    return {"type": "object", "properties": props, "required": list(props)}


def pick_schema(ids):
    """系統推來的事件的「選」（agent_core/background/pushed.py）：pick——還沒查的「查（固定）」的編號、answer（已知夠回答了）或 own（建議都不對）；reason：為什麼。"""
    props = {"pick": {"type": "string", "enum": list(ids) + ["answer", "own"]}, "reason": _text(PICK_REASON_CHARS)}
    return {"type": "object", "properties": props, "required": list(props)}


def first_schema(ids):
    """主 session 每一句的第一次回覆（agent_core/main_session/gate.py；框架討論紀錄第 5 節〈role〉第三版：主 session 是第一層）：reason——一句為什麼（先寫，
    再挑）；pick——對話手冊的清單的編號（ids；再問的那一次是名稱），一個或兩個（兩種都像時兩個，最像的在前面）；後面照舊 thought、reply、action——action 是 null、
    主 session 的技能，或第一次的交辦（只寫 goal：要做什麼，一句做事的話；要回答的項目由程式照原話分，gate.task_of）。挑的跟 action 對不對得上
    由程式核對（gate.check_pick），schema 不分。"""
    task = {"type": "object", "properties": {"goal": _text(DOMAIN_GOAL_CHARS)}, "required": ["goal"]}
    actions = [{"type": "null"},
               {"type": "object", "properties": {"command": _text(REPLY_COMMAND_CHARS), "args": _text(REPLY_ARGS_CHARS)}, "required": ["command", "args"]},
               {"type": "object", "properties": {"task": task}, "required": ["task"]}]
    props = {"reason": _text(PICK_REASON_CHARS),
             "pick": {"type": "array", "items": {"type": "string", "enum": list(ids)}, "minItems": 1, "maxItems": 2},
             "thought": _text(REPLY_THOUGHT_CHARS), "reply": {"type": "string"}, "action": {"anyOf": actions}}
    return {"type": "object", "properties": props, "required": list(props)}


def back_schema(names):
    """這一句跟前面的對話是什麼關係（gate._gate_back；框架討論紀錄〈時效〉）：reason（一句為什麼）、which（回顧／往下，照抄名稱）、goal（往下的寫一句要做什麼；
    回顧是空的）。"""
    props = {"reason": _text(PICK_REASON_CHARS), "which": {"type": "string", "enum": list(names)}, "goal": _text(DOMAIN_GOAL_CHARS)}
    return {"type": "object", "properties": props, "required": list(props)}


def goal_schema():
    """人按了清單上的一個領域（gate.gate_choose）：主 session 在同一段對話裡寫要交給它做什麼——reason（一句為什麼）、goal（一句做事的話）。"""
    props = {"reason": _text(PICK_REASON_CHARS), "goal": _text(DOMAIN_GOAL_CHARS)}
    return {"type": "object", "properties": props, "required": list(props)}


def recall_schema(n, written):
    """主 session 挑了「問先前的」之後，在同一段對話裡照程式載入的那幾行答（agent_core/main_session/gate.py；〈role〉第一段、第三版）：reason——一句為什麼
    （先寫）；written——那幾行有沒有寫到人問的（照抄 written 兩個名稱其中一個：有寫到、沒寫到；待辦 #130）；lines——答案寫在程式載入的哪幾行（1～n 的編號，
    可以是空的）；answer——照那幾行回答（沒寫到是空字串）。"""
    props = {"reason": _text(PICK_REASON_CHARS), "written": {"type": "string", "enum": list(written)},
             "lines": {"type": "array", "items": {"type": "integer", "enum": list(range(1, n + 1))}, "maxItems": n},
             "answer": _text(DOMAIN_ANSWER_CHARS)}
    return {"type": "object", "properties": props, "required": list(props)}


def hear_schema(ids, none):
    """聽懂人說的話（agent_core/background/hear.py；〈st4r2〉用說的設提醒）：reason——一句為什麼（先寫，再挑）；pick——程式列的編號或 none（都不是）。
    「是不是剛好那一刻」2026-12-18 拿掉（三個模型都判不準；人反正要按「對」）。"""
    props = {"reason": _text(PICK_REASON_CHARS), "pick": {"type": "string", "enum": list(ids) + [none]}}
    return {"type": "object", "properties": props, "required": list(props)}


def handbook_pick_schema(items, ids):
    """領域手冊「人問的事」的挑（domain_session._book_pick）：thought（一句為什麼，先寫）、picks——每一項是手冊的哪一件事：item（第幾項）、what（問的是哪一個東西，照人說的抄；
    程式核對是不是那一節的對象）、matter（目錄的編號）；一項裡有兩件事就兩筆。what 排在 matter 前面：先想清楚問的是什麼才挑（設計筆記 2.267）。"""
    one = {"item": {"type": "integer", "enum": list(range(1, items + 1))}, "what": _text(DOMAIN_SKILL_CHARS), "matter": {"type": "string", "enum": list(ids)}}
    props = {"thought": _text(PICK_REASON_CHARS),
             "picks": {"type": "array", "items": {"type": "object", "properties": one, "required": list(one)}, "minItems": items, "maxItems": items + 2}}
    return {"type": "object", "properties": props, "required": list(props)}


def handbook_answer_schema(parts):
    """照手冊做好之後的回答（domain_session._book_answer）：answers 一份結果一筆——part（第幾份）、text（一兩句）。"""
    one = {"part": {"type": "integer", "enum": list(range(1, parts + 1))}, "text": _text(DOMAIN_REPLY_CHARS)}
    props = {"answers": {"type": "array", "items": {"type": "object", "properties": one, "required": list(one)}, "minItems": parts, "maxItems": parts}}
    return {"type": "object", "properties": props, "required": list(props)}


def incident_answer_schema(parts):
    """推來的一件交給 AI 寫（background/pushed_ai.write）：answers 每一個問句一格，鍵是問句的編號（"1"、"2"…，照順序都要寫）——一句拆成兩筆、
    少寫一句都寫不出來（第九十四次試跑：「離線前在哪、手上有什麼工作？」26b 拆成兩筆都標第 1 句，第 2 句就沒位置寫）。"""
    keys = [str(n) for n in range(1, parts + 1)]
    props = {"answers": {"type": "object", "properties": {k: _text(DOMAIN_REPLY_CHARS) for k in keys}, "required": keys}}
    return {"type": "object", "properties": props, "required": list(props)}


def domain_form_schema(params=None):
    """選了技能的下一輪：那個技能的參數表單（F3）。params＝有骨架的技能這一輪要填的參數名稱——每個參數一欄 {quote, value}，參數名稱就是
    欄位（先抄原文再寫值；交回重填時只有沒過的那幾個）；None＝工具：只有 args。只有該填的欄位：有骨架的技能的參數寫成 args、工具的參數
    寫成 params、參數那一筆的名稱跟叫 name 的參數撞在一起（第 3 步的紀錄，設計筆記 2.57 ①），都寫不出來。"""
    props = {"thought": _text(REPLY_THOUGHT_CHARS)}
    if params is None:
        props["args"] = _text(REPLY_ARGS_CHARS)
    else:
        cell = {"type": "object", "properties": {"quote": _text(DOMAIN_GOAL_CHARS), "value": _text(DOMAIN_GOAL_CHARS)}, "required": ["quote", "value"]}
        props["params"] = {"type": "object", "properties": {name: cell for name in params}, "required": list(params)}
    return {"type": "object", "properties": props, "required": list(props)}


# 融合摘要的 JSON schema：交給 Ollama 的 format= 做結構化輸出，再由 _render_summary_markdown 排版。
SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "overview": {"type": "string"},
        "key_progress": {"type": "array", "items": {"type": "string"}},
        "results_and_errors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                    "description": {"type": "string"},
                    "detail": {"type": "string"},
                },
                "required": ["category", "description", "detail"],
            },
        },
        "user_preferences": {"type": "array", "items": {"type": "string"}},
        "open_items": {"type": "array", "items": {"type": "string"}},
        # 只描述「這次被壓掉的那一段」（不是整份滾動摘要），寫進檢索清單的「過去的對話片段」，日後靠它認出要 recall 哪一段
        "segment_hint": {"type": "string"},
    },
    "required": ["overview", "key_progress", "results_and_errors", "user_preferences", "open_items", "segment_hint"],
}

# 工具回傳的提煉（agent_core/verification/extract.py）的整合：交出去的事實與錯誤由程式列（worker 核對過的全部，extract.listed_items；放得進一段的也是），
# 整合不挑、不寫事實，只寫 answer（一到三句回答這一步的目的）、not_covered（原始輸出沒有／沒讀到而無法確認的部分——讓主模型知道
# 「摘要裡沒有」不等於「輸出裡沒有」）與其他欄位。
TOOL_SUMMARY_MERGE_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "not_covered": {"type": "string"},
        "suggested_questions": {
            "type": "array",
            "items": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]},
        },
        "index_hint": {"type": "string"},
        "related_records": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["id", "reason"],
            },
        },
    },
    "required": ["answer", "not_covered", "suggested_questions", "index_hint", "related_records"],
}

# 提煉的 worker：只讀一段原文，摘出跟問題有關的事實（附行號）
_LINED = {"type": "object", "properties": {"text": {"type": "string"}, "lines": {"type": "string"}}, "required": ["text", "lines"]}
EXTRACT_WORKER_SCHEMA = {
    "type": "object",
    "properties": {
        "relevant": {"type": "boolean"},
        "facts": {"type": "array", "items": _LINED},
        "errors": {"type": "array", "items": _LINED},
        "summary": {"type": "string"},
    },
    "required": ["relevant", "facts", "errors", "summary"],
}


def extract_worker_multi_schema(records):
    """好幾份存檔加起來放得進一段、合成一段由一個 worker 一起讀時（agent_core/verification/extract.py）：每條事實與錯誤多一個 record＝出自哪一份存檔，
    只能填這幾份的編號（enum；程式照那一份核對名稱與數值）。record 放第一個：先寫哪一份，再寫事實。"""
    item = {"type": "object", "properties": {"record": {"type": "string", "enum": [str(r) for r in records]}, **_LINED["properties"]},
            "required": ["record", *_LINED["required"]]}
    props = dict(EXTRACT_WORKER_SCHEMA["properties"], facts={"type": "array", "items": item}, errors={"type": "array", "items": item})
    return dict(EXTRACT_WORKER_SCHEMA, properties=props)


# 低階執行器的第 1 級修正（agent_core/execution/edg.py）：一個工具節點參數錯（或逾時）時，只改這個節點的字面參數。先寫理由（哪裡錯、照規格怎麼改），
# 再寫修不修得好（要換工具、要使用者決定的是修不好，往上交）與新的參數（一個一個的字串，不用 shell 的引號）；程式再用腳本的 parse_args
# 檢查、核對逾時的縮小方式與範圍。寫成一行參數（像主對話的 action.args）時，e4b 常漏了引號、把腳本路徑也寫進去（2.29）。
EDG_FIX_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": _text(300),
        "fixable": {"type": "boolean"},
        "args": {"type": "array", "items": _text(300), "maxItems": 20},
    },
    "required": ["reason", "fixable", "args"],
}
