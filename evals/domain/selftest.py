"""交辦與領域 session（agent_core/main_session/orchestrator.py、domain_session.py、composite.py；docs/框架討論紀錄.md）的離線自我測試：假的主模型與
領域 session 的模型照劇本回，真的有骨架的技能、低階與工具（工作目錄是臨時的小專案），直接驅動 Web 的回合（web_app.flows.run_turn），
幾秒跑完、不需要 Ollama。

- 主 session：system prompt 的「交辦」一節（每個領域一行）、技能索引拿掉領域的工具、回覆的 schema 多「交辦」；回覆的欄位順序（主 session 的
  action 最後、AGENT.md 的範例與存回對話的 JSON 也一樣；領域 session 照說明的順序）；擋領域的工具與有骨架的技能
  （領域 session 裡只能用它選的領域的工具與共用的工具）；交辦的核對（子目標是空的、項目數、一樣的再交一次、同一個項目最多 3 次）；
- 交辦的每一項是使用者的原話（quote 不在使用者說過的話裡擋下；之前幾則訊息裡的也可以）：領域 session 的第一則訊息、提煉的錨點、報告與
  要回答的項目都用原話；一輪的第一次交辦要把最新這一則的每一個問句放進項目（漏了交回一次、交回過照收）；
- 交辦帶前文：這一則之前的對話（使用者的話與當時的回覆）附在領域 session 的第一則訊息、算可以抄的原文，錨點帶使用者前面的話；長的存檔並提煉；
  每一項從新的對話開始（前文只看這一段對話）；
- 領域 session 用工具：選領域 → 技能清單（做法、有骨架的技能與參數、工具與 args 的寫法、共用的工具）→ 用一個工具（存檔 #編號）→ 回報（核對過）
  → 報告交回主 session（不提煉）＋依報告回答的說明 → 主 session 照項目回答（附出處那一行的原文）；
- 選了技能之後的參數表單：schema 只有該填的欄位（有骨架的技能每個參數一欄、參數名稱就是欄位；工具只有 args）、表單的那一輪不算在回的輪數裡；
  工具的 args 整個是 JSON、照抄了〈語法〉的佔位符、或可以不寫的部分填成「[]」的交回重填一次、還是一樣就回到選技能（不算一步；有中括號的搜尋字、
  引號裡的「[]」不誤擋）；
- 有骨架的技能：合約（原文要在給它看過的字裡）沒過的只把那幾個參數交回重填一次、還是沒過就回到選技能，都不算一步；原文開頭抄了程式的
  標題（「【子目標】」）的拿掉再核對；照骨架執行、每個節點的結果附 #編號；一模一樣的不執行；路徑的一段混了說明的字或結尾的萬用字元時
  只留原文裡的那個名稱（結果裡寫明；好幾個名稱、翻譯、接在一起的照舊交回）；值對得上原文的不擋：quote 抄了別段或沒抄、值本身就在原文裡，
  搜尋的字不分大小寫，預設值與空的當成沒提到，工作目錄與底下的絕對路徑換成「.」與相對路徑（編的檔名、翻成英文的字、搜尋的文字寫成好幾個、
  原文沒有的值照舊交回；路徑的預設值配的 quote 寫了別的名稱的交回，quote 是工作目錄或它路徑上的一段的照收；「.」「..」不算名稱；
  骨架對搜尋的字加 --case 的載入時擋下）；原文沒有的搜尋字，要搜的範圍（同一張表單的 path、files、exclude）裡有才收、出處寫範圍
  （範圍裡沒有的、詞組照字面沒有的、| 分開的有一個沒有的、正規表示式的符號、寫成好幾個的、path 沒過的、doc_lookup 的字、自己選的檔名寫法照舊
  交回；agent 自己的 logs 不數）；
  回退換技能（.py 沒有、C++ 檔有 → cpp_symbol）；路徑有好幾個交回它決定（附候選）；0 筆照實交回（跑完、結果是 0 筆）；
  cpp_symbol 先列有本體的定義（code_defs --has：.cpp 的成員函式、標頭檔的類別；; 結尾的宣告不列），再搜名稱（宣告與用到的地方）；
  程式照收據算的彙整（AST 的定義、呼叫與 import 每個檔案幾處、總共幾處；名稱符合的檔案扣掉不含的子目錄）存成 #編號、接在技能的狀態後面，
  回報的總數照它寫、出處寫它的 #編號就過核對；
- 選技能時寫了別的領域、技能不在目前的清單：照改選的規則換（上限照舊），技能在新的清單裡接著給表單；「一模一樣」連同執行時的狀態
  （目標容器等）比，狀態變了照樣執行；選領域照使用者的原話、要回答的項目一項一項對照（system prompt 與第一則）；
- 狀態與上限：第一輪不是選領域、回覆不是 JSON、重選領域超過上限、技能用完上限；技能或輪數用到上限、還沒回報過時交回一次請它照做到的回報
  （這一輪只能回報、照舊核對、不再交回；回覆不能用的照做到的收尾；第 19 步的 (A)）；
- 模型的硬限制（agent_core/verification/limits.py，硬限制第二輪）：e4b 收到好幾個檔案裡的數量，這一回合第一次動手（主 session 的工具或交辦）之前先問使用者、用完技能的上限改成做不完；26b 照舊；
- 確認關卡：停下來、主 session 轉問使用者（Web）、不同意 → [DENIED] 交給它接著做；
- 長的結果照舊提煉（錨點是交辦的子目標與項目）；
- 主 session 依報告回答的核對（出處不在報告 → 交回修一次；漏了報告這一項寫的編號或數字 → 交回修一次，名稱不核對）；同一個問題再交辦時
  帶著上一次的經過；
- 評測的 worker 怎麼記（evals/domain_calls.py）。

    python3 evals/domain/selftest.py
"""
import json
import os
import re
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
COPY = ["agent_core", "skills_system", "prompts", "web_app", "vision"]
DICTIONARY = os.path.join(PROJECT, "skills_system", "rmf_dispatch", "dictionary.json")   # 調度系統的事件字典（make_dictionary.py 產生）
HIDDEN = ("search_text", "view_file", "code_ast_reader")     # 領域讀內容的工具：主 session 不直接用
SHARED = ("list_dir", "find_file", "result_list", "result_grep", "result_view")   # 主 session 的索引照列的：共用的（回顧存檔）與主 session 自己的（列目錄、找檔案；DOMAIN.md）
FILES = {
    "pkg/mod.py": "def alpha(x):\n    return x + 1\n\n\ndef beta():\n    return alpha(2)\n",
    "pkg/use.py": "from pkg.mod import alpha\n\n\ndef gamma():\n    return alpha(3)\n",
    "cpp/node.hpp": "int delta(int x);\n",
    "cpp/node.cpp": "#include \"node.hpp\"\n\nint delta(int x) {\n  return x * 2;\n}\n",
    "left/sub/a.cpp": "// alpha\n",
    "right/sub/b.cpp": "// alpha\n",
    "docs/spec.md": "# 規格\n\n| 編號 | 狀態 | 情境 | 結果 |\n|---|---|---|---|\n| SPEC-A12 | WAITING | 不同編號的確認 | 不變：繼續等，最多 30 秒 |\n",
    "amr_07/docs/cam_driver.md": "# cam_driver\n\n| 編號 | 指令 | 結果 |\n|---|---|---|\n| WP_0815 | stop | 停下、不回報 |\n",
    "amr_07/test/test_cam_driver.md": "# cam_driver 的測試\n\nWP_0815 stop\n",
    "amr_08/docs/lidar.md": "# lidar\n",
    "amr_08/old/lidar.md": "# lidar（舊）\n",
    "logs/big.log": "".join(f"2026-01-01 00:00:{k % 60:02d} worker_{k % 7} step {k} value {k * 3}\n" for k in range(600)),
}
CAM_FILES = {       # cpp_symbol 分開宣告與定義（t_cpp_defs 寫進臨時的小專案）：標頭檔有類別與宣告、.cpp 有成員函式的定義
    "cam/frame_grabber.h": "#pragma once\nnamespace cam {\nclass FrameGrabber {\n public:\n  void grabFrame();\n  int count() const { return n_; }\n"
                           " private:\n  int n_ = 0;\n};\n}  // namespace cam\n",
    "cam/frame_grabber.cpp": "#include \"frame_grabber.h\"\nnamespace cam {\n// FrameGrabber::grabFrame 寫進畫面\nvoid FrameGrabber::grabFrame()\n{\n"
                             "  ++n_;\n}\n}  // namespace cam\n",
}
SESSION_MARK = "你是領域 session"
NO_ETA = "還要多久：系統沒有預計（排程只算在路上的車幾點到站）。"     # 進度下面第一行：系統沒有排幾點到（walker.left）
SCHED = ("class Sched:\n    def __init__(self, params=None, rate=5):\n        self.params = params if params is not None else {}\n"
         "        self.rate = 5\n\n    def set(self, value):\n        self.value = value\n")    # 往下一層的 R7（t_gap_questions）
NODE_FILES = {   # ROS 節點的參數與預設值（框架討論紀錄第 52 輪的 node_params）：一個 C++ 節點、一個 Python 節點
    "ndemo/src/demo_node.cpp": (
        '#include "rclcpp/rclcpp.hpp"\n'
        'class DemoNode : public rclcpp::Node {\n'
        ' public:\n'
        '  DemoNode() : Node("demo_node") {\n'
        '    this->declare_parameter<std::string>("input_topic", "/demo_in");\n'
        '    this->declare_parameter<double>("rate_hz", 5.0);\n'
        '    rate_ = this->get_parameter("rate_hz").as_double();\n'
        '  }\n'
        ' private:\n'
        '  double rate_;\n'
        '};\n'),
    "ndemo/scripts/demo_py.py": (
        "from rclpy.node import Node\n\n\n"
        "class DemoPy(Node):\n"
        "    def __init__(self):\n"
        '        super().__init__("demo_py")\n'
        '        self.declare_parameter("frame_name", "demo_frame")\n'),
}



def task(goal, items):
    """主 session 的交辦：items 的每一項是使用者的原話（項目就是原話，框架討論紀錄第 27 輪）。"""
    return {"thought": "交辦", "reply": "交辦給領域 session。", "action": {"task": {"goal": goal, "items": [{"quote": x} for x in items]}}}


def say(reply):
    return {"thought": "回覆", "reply": reply, "action": None}


def gate_pick(action, nth=0):
    """主 session 每一句的第一次回覆（FakeChat 的 gate 劇本；〈role〉第三版）：挑清單上做法是 action 的第 nth 行，reply 空、action null——不能直接
    當回覆，程式照舊叫一次主模型（劇本從那一次開始取）。哪幾種是那個做法照對話手冊讀，清單是程式寫在主 session 的 system prompt 的
    「清單：」後面「編號. 名稱：…」（領域那幾行的名稱是手冊那一種的名稱）。"""
    def fn(messages):
        from agent_core.main_session import gate
        book, _ = gate.load(os.path.join(PROJECT, "skills_system"))
        names = {k["name"] for k in book["kinds"] if k["action"] == action}
        listed = messages[0]["content"].split("清單：")[-1]
        ids = [m.group(1) for m in re.finditer(r"^(\d+)\. ([^：\n]+)：", listed, re.M) if m.group(2) in names]
        return {"reason": f"（測試）{action}", "pick": [ids[nth]], "thought": "", "reply": "", "action": None}
    return fn


def answer(reply, rows):
    """依報告回答的回覆：rows＝[(項目編號, status, text, refs)]。"""
    return {"thought": "依報告回答", "reply": reply, "action": None,
            "answers": [{"item": k, "status": st, "text": t, "refs": list(refs)} for k, st, t, refs in rows]}


def ds(state, domains=(), skill="", answers=(), reply="這一步", thought="想法"):
    """領域 session 每一輪的決定：answers＝[(項目編號, status, text, refs)]。選技能只寫名稱，參數在下一輪的表單（fill）。"""
    return {"thought": thought, "state": state, "domains": list(domains), "skill": skill,
            "answers": [{"item": k, "status": st, "text": t, "refs": list(r)} for k, st, t, r in answers],
            "reply": reply}


def fill(params=None, args=None, thought="填表單"):
    """選了技能的下一輪（參數表單）：有骨架的技能 params＝[(名稱, 值, 原文)]；工具 args＝字串。"""
    if params is None:
        return {"thought": thought, "args": args or ""}
    return {"thought": thought, "params": {n: {"quote": q, "value": v} for n, v, q in params}}


def st_fill(keyword, path=None, path_quote=None):
    """search_text（標準框架第 2 步換成技能檔）的表單：要找的字、範圍（沒給＝沒提到，用預設的「.」）；抄的原文就是值，範圍可以另給。"""
    return fill(params=[("keyword", keyword, keyword)] + ([("path", path, path_quote or path)] if path else []))


def out_rid(msgs, tool="search_text"):
    """技能那一步的結果裡，骨架跑 tool 的那一份存檔的編號（最後一個；小標題「— <說明>：<工具> <參數> → <狀態>（#編號）」）。
    「存檔 #」開頭的是程式算的彙整，不是那一份。"""
    return re.findall(rf"：{tool} [^\n]*（#(\d+)）", "\n".join(str(m.get("content") or "") for m in msgs))[-1]


def _items(fmt):
    """回報的 schema 裡可以答的項目編號（照項目分開寫的 anyOf 也算，schemas._answer 的 must）。"""
    try:
        one = fmt["properties"]["answers"]["items"]
        return sorted(k for row in one.get("anyOf", [one]) for k in row["properties"]["item"]["enum"])
    except (KeyError, TypeError):
        return []


class FakeEvents:
    """假的事件資料庫（追蹤、提醒、定期檢查「記了某一種事件」的測試；人問一個對象出了什麼事的測試用 select、values、window_h——技能 event_log 的
    Reader 那幾個）：rows 的前 n 筆看得到（rows 之後再加的也算）；recent 問過哪幾種記在 asked，select、values 問了什麼記在 calls（select 的 upto 記編號）。
    select 照真的一樣的條件與順序挑（evals/fake_events.py）。"""

    def __init__(self, rows, n=0, window_h=24):
        self.rows, self.n, self.asked, self.calls, self.window_h = rows, n, [], [], window_h

    def visible(self):
        return self.rows[:self.n]

    def first(self, pairs):
        ids = [r["id"] for r in self.visible() if any(str(r["fields"].get(f)) == str(v) for f, v in pairs)]
        return min(ids) if ids else None

    def after(self, last):
        got = [r for r in self.visible() if r["id"] > last]
        return got, (got[-1]["id"] if got else last)

    def latest(self):
        return self.visible()[-1]["id"] if self.visible() else 0

    def recent(self, wanted):
        self.asked.append(sorted(wanted))
        return [r for r in reversed(self.visible()) if r["code"] in wanted]

    def upto(self, ident):
        from evals import fake_events
        return fake_events.upto(self.visible(), ident)

    def select(self, codes=(), who=None, fields=(), where=None, word=None, upto=None, after=None, minutes=None, last=200):
        from evals import fake_events
        kw = {"codes": codes, "who": who, "fields": fields, "where": where, "word": word, "upto": upto, "after": after, "minutes": minutes, "last": last}
        self.calls.append(("select", dict(kw, upto=upto["id"] if upto else None)))
        return fake_events.select(self.visible(), **kw)

    def values(self, fields):
        from evals import fake_events
        self.calls.append(("values", list(fields)))
        return fake_events.values(self.visible(), fields)


class FakeChat:
    """假的 ollama.chat：照 format 的欄位分角色（主 session 每一句的第一次回覆（gate：pick 是編號的清單）、主 session、領域 session（每一輪的決定與參數表單）、
    第 1 級修正、用說的設提醒的挑（pick：hear）、其他＝提煉與摘要），各自依序取劇本；一則可以是函式（看對話決定回什麼），或 "RAW:" 開頭的字串
    （原樣回，測回覆不是 JSON）。第一次回覆的劇本用完了挑「自己做」、不能直接當回覆（主 session 照舊用自己的技能、照劇本回；第一次回覆本身在
    evals/gate/selftest.py 測）。"""

    def __init__(self, main=(), session=(), pick=(), gate=(), mood=()):
        self.q = {"main": list(main), "session": list(session), "pick": list(pick), "gate": list(gate)}
        self.calls = []
        self.mood_q, self.moods = list(mood), []            # 句型站：劇本（五種之一、函式、"RAW:"）；沒寫照 evals/fake_mood.kind_of

    def __call__(self, model=None, messages=None, format=None, **kw):
        from evals import fake_mood                         # 句型站（mood.py）那一次：另外記在 moods，不算進 calls（舊的題目照舊數 AI 的那幾次）
        if fake_mood.is_mood(format):
            item = self.mood_q.pop(0) if self.mood_q else None
            item = item(messages) if callable(item) else item
            self.moods.append({"messages": messages, "kind": item})
            content = item[4:] if isinstance(item, str) and item.startswith("RAW:") else fake_mood.answer(messages, item)
            return {"message": {"content": content}, "prompt_eval_count": 100, "eval_count": 20}
        props = set((format or {}).get("properties", {})) if isinstance(format, dict) else set()
        form = props in ({"thought", "params"}, {"thought", "args"})
        listed = "pick" in props and format["properties"]["pick"].get("type") == "array"
        role = ("fix" if "fixable" in props else "gate" if listed else "pick" if "pick" in props
                else "session" if "state" in props or form else "main" if "action" in props else "other")
        self.calls.append({"role": role, "format": format, "messages": messages})
        if role == "gate" and not self.q["gate"]:
            from agent_core.main_session.gate import OWN
            data = gate_pick(OWN)(messages)
        elif role == "fix":
            data = {"reason": "（測試）不修", "fixable": False, "args": []}
        elif role == "pick" and not self.q["pick"]:      # 用說的設提醒的挑：劇本沒寫回一個不在清單上的（程式當成 AI 回的不能用）
            data = {"pick": "answer", "reason": "（測試）已知夠了"}
        elif role == "other":
            data = {"answer": "（摘要）", "facts": [], "errors": [], "not_covered": "無", "suggested_questions": [], "index_hint": "（摘要）",
                    "related_records": [], "overview": "（摘要）", "key_progress": [], "results_and_errors": [], "user_preferences": [],
                    "open_items": [], "relevant": False, "summary": "（摘要）"}
        else:
            q = self.q[role]
            if q:
                item = q.pop(0)
            elif role == "session" and form:        # 劇本用完時的表單：什麼都不填
                item = fill(args="") if "args" in props else fill(params=[])
            elif role == "session":                 # 劇本用完：還沒選領域就選 repo_analysis，選過了每一項都查不到（附原因），回報
                last = messages[-1]["content"] if messages else ""
                item = (ds("domains", domains=["repo_analysis"]) if "先選領域" in last or "還沒選領域" in last else
                        ds("report", answers=[(k, "not_found", "（測試）沒有查到", []) for k in _items(format)], reply="查不到"))
            else:
                item = say("好的。")
            data = item(messages) if callable(item) else item
        content = data[4:] if isinstance(data, str) and data.startswith("RAW:") else json.dumps(data, ensure_ascii=False)
        return {"message": {"content": content}, "prompt_eval_count": 100, "eval_count": 20}

    def session_msgs(self, k=-1):
        """領域 session 第 k 次被呼叫時看到的對話（最後一則）。"""
        return [c["messages"] for c in self.calls if c["role"] == "session"][k]


def dictionary_problems(maps, books, flows, events):
    """資料地圖（datamap.load 的 [(檔名, 節)]）、排查手冊（playbook.load 的節）與流程卡（flowcards.load 的流程）照調度系統的事件字典
    （events：代碼 → fields、in_use）核對 → [對不上的地方]：寫到的代碼要在字典裡、是使用中；手冊篩的欄位（適用與查哪裡的 欄位=值）那一列的
    每一種代碼都要有（沒有的那一種永遠篩不到），記下的欄位至少一種有（從最後一筆記、有才記；code 是代碼本身）、結束的代碼帶著對象的欄位；地圖同一次的欄位要有好幾種事件帶著；
    流程卡每一步的代碼要帶著照地圖的關係連到對象的欄位（打 ✓ 的連到重複那一節）、結束的連到對象、名字與計畫的欄位是那一種事件有的，
    寫了一輪時打 ✓ 的步驟至少一種帶著連到它的欄位（一輪叫得出名字），有重複時要有一步同時帶著兩個（名字那一格不算）——不然程式串不起來
    （框架討論紀錄第 5 節〈st2b〉規則 1、〈st4t〉）。"""
    from agent_core.background import asked
    out = []

    def codes(where, cs):
        out.extend(f"{where}：{c} 不在字典" if c not in events else f"{where}：{c} 已移除" for c in cs
                   if c not in events or not events[c]["in_use"])

    def filters(where, cs, names):
        out.extend(f"{where}：{c} 沒有欄位 {n}" for c in cs if c in events for n in names if n not in events[c]["fields"])

    def takes(where, cs, names):
        known = [c for c in cs if c in events]
        out.extend(f"{where}：{'、'.join(known)} 都沒有欄位 {n}" for n in names
                   if known and n != "code" and not any(n in events[c]["fields"] for c in known))

    for fn, nodes in maps:
        for n in nodes:
            codes(f"{fn}〈{n['name']}〉", (n["source"] or {}).get("codes", []) + n.get("affects", []))
            out.extend(f"{fn}〈{n['name']}〉：同一次的 {f} 不到兩種事件帶著" for f in n["same"]
                       if sum(f in e["fields"] for e in events.values()) < 2)
    for b in books:
        for a in b["applies"]:
            codes(f"〈{b['title']}〉適用", [a["code"]])
            filters(f"〈{b['title']}〉適用", [a["code"]], a["where"])
        for st in b["steps"]:
            codes(f"〈{b['title']}〉查法 {st['id']}", st.get("code", []))
            filters(f"〈{b['title']}〉查法 {st['id']}", st.get("code", []), st.get("where", {}))
            takes(f"〈{b['title']}〉查法 {st['id']}", st.get("code", []), st["take"])
        for a in b["advice"]:
            src = a.get("source", {})
            codes(f"〈{b['title']}〉建議「{a['say']}」", src.get("code", []))
            filters(f"〈{b['title']}〉建議「{a['say']}」", src.get("code", []), src.get("where", {}))
        for a in b["ends"]:      # 結束的代碼也要帶著對象的欄位（人問的時候程式照它算多久結束，agent_core/background/asked.py）
            codes(f"〈{b['title']}〉結束", [a["code"]])
            filters(f"〈{b['title']}〉結束", [a["code"]], a["where"])
            who = asked.subjects(b)
            if a["code"] in events and who and not any(f in events[a["code"]]["fields"] for f in who):
                out.append(f"〈{b['title']}〉結束：{a['code']} 沒有對象的欄位（{'、'.join(who)}）")

    def linked(code, node, skip):
        """這種事件帶著的欄位裡，照地圖的關係連到 node 的（skip：名字那一格）。"""
        return [f for _, ns in maps for n in ns if (n["source"] or {}).get("events") and code in (n["source"].get("codes") or [code])
                for f, to in n["relations"] if to == node and f != skip and f in events.get(code, {}).get("fields", [])]

    for fl in flows:
        where, skip = f"{fl['path']}〈{fl['name']}〉", {c: f for c, f, _ in fl["label"] if f}
        for st in fl["steps"]:
            node = fl["repeat"] if st["repeat"] else fl["object"]
            codes(f"{where}「{st['say']}」", st["codes"])
            out.extend(f"{where}「{st['say']}」：{c} 沒有連到{node}的欄位" for c in st["codes"] if c in events and not linked(c, node, skip.get(c)))
        codes(f"{where}結束", list(fl["ends"]))
        out.extend(f"{where}結束：{c} 沒有連到{fl['object']}的欄位" for c in fl["ends"] if c in events and not linked(c, fl["object"], None))
        for c, f, called in fl["label"]:                       # 名字：那個欄位，或「叫」的名字裡 {欄位} 帶的欄位，事件都要有
            codes(f"{where}名字", [c])
            filters(f"{where}名字", [c], [f] if f else re.findall(r"\{(\w+)\}", called))
        if fl["plan"]:
            codes(f"{where}計畫", fl["plan"][:1])
            filters(f"{where}計畫", fl["plan"][:1], fl["plan"][1:])
        if fl["round"] and not any(linked(c, fl["round"], skip.get(c)) for st in fl["steps"] if st["repeat"] for c in st["codes"]):
            out.append(f"{where}一輪：打 ✓ 的步驟都沒有連到{fl['round']}的欄位（一輪叫不出名字）")
        if fl["repeat"] and not any(linked(c, fl["object"], skip.get(c)) and linked(c, fl["repeat"], skip.get(c))
                                    for st in fl["steps"] for c in st["codes"]):
            out.append(f"{where}：沒有一步同時帶著連到{fl['object']}與{fl['repeat']}的欄位（程式不知道哪些{fl['repeat']}是這個{fl['object']}的）")
    return out


def make_env():
    tmp = tempfile.mkdtemp(prefix="domain_selftest_")
    for item in COPY:
        shutil.copytree(os.path.join(PROJECT, item), os.path.join(tmp, item), ignore=shutil.ignore_patterns("__pycache__"))
    for rel, text in FILES.items():
        os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
        with open(os.path.join(tmp, rel), "w", encoding="utf-8") as f:
            f.write(text)
    return tmp


def main():
    tmp = make_env()
    os.environ["AGENT_PERF_LOG"] = "0"
    os.environ["AGENT_DOMAINS_ON"] = "all"      # 這裡測交辦與領域 session 的通用做法（好幾個領域）：全部打開；預設由 evals/gate/selftest.py 的 t_domains_on 測（待辦 #153）
    # 工具結果的存檔平常只留最近 200 份（TOOL_RESULTS_KEEP）：測試放的舊存檔（t_stale_refs）在存檔多了之後會先被清掉；這裡不測這一條
    os.environ["AGENT_TOOL_RESULTS_KEEP"] = "100000"
    sys.path.insert(0, tmp)
    sys.path.append(PROJECT)                  # evals/domain_calls.py（評測的 worker 用的）從專案讀
    cwd = os.getcwd()
    os.chdir(tmp)
    results = []

    def check(name, fn):
        try:
            agent.reset_conversation()      # 每一項從新的對話開始：前文只看這一段對話（框架討論紀錄第 28 輪）
            fn()
            results.append((name, True, ""))
            print(f"✅ {name}")
        except Exception:   # noqa: BLE001
            results.append((name, False, traceback.format_exc()))
            print(f"❌ {name}")

    try:
        import ollama
        ollama.list = lambda: {"models": []}
        from agent_core.verification import answers
        from agent_core.execution import composite, skill_spec
        from agent_core.domain_session import domain_session
        from agent_core.common.config import DOMAIN_RESULT_HEAD, TOOL_RESULT_TOKEN_THRESHOLD
        from agent_core.records.jobstore import JobStore
        from agent_core.common.config import REPLY_ARGS_CHARS
        from agent_core.common.protocol import action_text, drop_cut, parse_agent_reply
        from agent_core.common.schemas import agent_reply_schema, domain_form_schema, domain_session_schema
        from web_app import flows
        from web_app.state import agent, state
        from evals import domain_calls
        from evals.domain import wms_world
        agent.current_cwd = tmp
        agent.set_main_model("gemma4:26b")   # 沒有硬限制的模型（config.MODEL_LIMITS）；Web 的預設 e4b 有，硬限制在 t_model_limits 切成 e4b 另測
        state["auto_mode"] = True

        def turn(user, fake):
            ollama.chat = fake
            agent.set_current_task(user)
            agent.messages.append({"role": "user", "content": user})
            events = []
            agent.progress_callback = lambda text: events.append({"channel": "progress", "text": text})
            try:
                return events, flows.run_turn(events)
            finally:
                agent.progress_callback = None

        def tools_of(events):
            return [e["text"] for e in events if e["channel"] == "tool"]

        def last_job():
            store = JobStore(os.path.join(tmp, "logs", "domain_jobs"))
            jid = agent._domain_turn["tasks"][-1]["job"]
            return store.load(jid)

        def final_reply(events):
            return [e["text"] for e in events if e["channel"] == "chat" and e.get("role") == "assistant"][-1]

        # ------------------------------------------------------------ 主 session
        def t_prompt_schema():
            fake = FakeChat(main=[say("你好")])
            turn("你好", fake)
            call = next(c for c in fake.calls if c["role"] == "main")
            system = call["messages"][0]["content"]
            assert "## Tasks（交辦" in system, "system prompt 要有交辦一節"
            reg = agent.domain_registry()
            tasks = system.split("## Tasks（交辦")[1]
            for name, d in reg["domains"].items():
                assert composite.domain_label(d) in tasks and composite.domain_label(d) != d["title"], ("交辦一節列領域做什麼", d["title"])
                assert name not in system, f"主 session 看到的字不寫領域的名稱（它不指定領域）：{name}"
            avail = system.split("## Available Skills")[1].split("## Tasks")[0]
            for t in HIDDEN:
                assert f"[{t}]" not in avail, f"{t} 是領域的工具，主 session 的索引不列"
            for t in SHARED:
                assert f"[{t}]" in avail, f"{t} 是共用的工具"
            actions = call["format"]["properties"]["action"]["anyOf"]
            assert not any("task" in (a.get("properties") or {}) for a in actions), \
                "這一回合還沒交辦：同一回合後面的回覆不寫第一次的交辦（第一次回覆挑到領域、寫 goal，程式核對後寫交辦單，〈role〉第三版）"
            assert "task" not in str(agent_reply_schema(False, 0)), "沒有領域時沒有交辦"
            actions = agent_reply_schema(True)["properties"]["action"]["anyOf"]      # 這一回合程式交辦過：報告沒答到可以再交辦
            assert any("task" in (a.get("properties") or {}) for a in actions), "交辦過的回合，回覆的 schema 要有交辦"
            assert not any("domains" in (a.get("properties") or {}) for a in actions)
            items = next(a for a in actions if "task" in (a.get("properties") or {}))["properties"]["task"]["properties"]["items"]["items"]
            assert list(items["properties"]) == ["quote"], "交辦的每一項只寫使用者的原話（項目就是原話）"
            raw = {"goal": " 找  alpha ", "items": [{"quote": " 在 哪 ", "item": " 哪裡 "}, {"quote": "", "item": " "}, {"quote": "", "item": "在哪"}, "只寫字串"]}
            parsed = parse_agent_reply(json.dumps({"thought": "", "reply": "", "action": {"task": raw}}, ensure_ascii=False))
            assert parsed["action"] == {"task": {"goal": "找 alpha", "background": [], "constraints": [],
                                                 "items": [{"quote": "在 哪"}, {"quote": "在哪"}, {"quote": "只寫字串"}]}}, \
                ("另外寫了 item 的只取 quote、quote 是空的才用 item、字串當成原話；沒寫背景與限制的是空的", parsed["action"])
            task_props = next(a for a in actions if "task" in (a.get("properties") or {}))["properties"]["task"]
            assert list(task_props["properties"]) == ["goal", "background", "constraints", "items"] and task_props["required"] == list(task_props["properties"]), \
                ("先挑出背景與限制、剩下的才是項目（框架討論紀錄第 32 輪的 U1）", task_props)
            assert action_text(parsed["action"]).startswith("→ 交辦：找 alpha")

        def t_index_lines():
            reg = agent.domain_registry()
            tools = sorted({t for d in reg["domains"].values() for t in d["tools"]} | set(reg["shared"]))
            bare = [t for t in tools if f"- [{t}](tools/{t}.md)" in agent._index_lines(tools).split("\n")]
            assert not bare, ("每個領域〈工具〉列的工具與共用的工具，技能索引（skills_system/SKILLS.md）都要有那一行說明；"
                              "沒有的話領域 session 的清單上只有名稱，不知道它做什麼", bare)
            listing = domain_session.DomainSession(agent, reg)._skills_text({"domains": ["multimodal"]})
            assert "- [image_zoom](tools/image_zoom.md) — " in listing and "- [image_inspect](tools/image_inspect.md) — " in listing, listing
            assert "看影像檔選哪一個" in listing and "--find 人,車輛" in listing, ("多模態的〈做法〉跟著清單給領域 session", listing)

        def t_domain_limits():
            # 現在做不到的（框架討論紀錄〈再確認〉；使用者 2026-12-22「提醒目前他無法派送，未來有的時候再拿掉」）：領域的 SKILLS.md 開頭「現在做不到的：」那一行，
            # 選了那個領域才放在它的技能清單最上面；領域清單與主 session 都看不到；沒寫的領域清單跟以前一樣
            from agent_core.common import prompt_files
            from agent_core.common.protocol import answers_text, no_answer, parse_answers
            reg = agent.domain_registry()
            home = next(n for n, d in reg["domains"].items() if d["limits"])          # 有寫那一行的領域（照文件讀，不寫死）
            plain = next(n for n, d in reg["domains"].items() if not d["limits"])
            limits = reg["domains"][home]["limits"]
            session = domain_session.DomainSession(agent, reg)
            row = prompt_files.load("domain/session.md", "skills_limits", limits=limits)
            text = session._skills_text({"domains": [home]})
            first = prompt_files.load("domain/session.md", "skills_singles", entries="").split("\n")[0]       # 技能那一段（標準框架第 3 步起調度系統沒有〈做法〉）
            assert f"### {reg['domains'][home]['title']}（{home}）\n{row}\n" in text and text.index(row) < text.index(first), text[:900]
            mark = prompt_files.load("domain/session.md", "skills_limits", limits="").split("\n")[0].rstrip()
            assert mark not in session._skills_text({"domains": [plain]}), "沒寫的領域不多一行"
            assert limits not in session._system() and composite.LIMITS_MARK not in session._system() and limits not in agent.get_system_prompt(), "選了領域才看到"
            base = tempfile.mkdtemp(prefix="limits_")
            try:
                os.makedirs(os.path.join(base, "zz"))
                with open(os.path.join(base, "zz", "SKILLS.md"), "w", encoding="utf-8") as f:
                    f.write(f"# zz：假的倉儲\n\n假的倉儲的庫存（唯讀）。\n{composite.LIMITS_MARK}出貨、改庫存\n不包含：別的。\n\n## 做法\n- 看庫存\n")
                got = composite.load_domain(base, agent.tools_dir, "zz")
                assert got["limits"] == "出貨、改庫存" and got["intro"] == "假的倉儲的庫存（唯讀）。\n不包含：別的。" and not got["problems"], got
            finally:
                shutil.rmtree(base, ignore_errors=True)
            # 回報寫「現在做不到」的：報告、給人看的、壓縮用的都照它寫，不再加「查不到」；其他沒有答到的照舊
            said = "現在做不到：這裡只能看，請在網頁操作。"
            fake = FakeChat(main=[task("改庫存", ["把庫存改成 3"]), answer("這件事現在做不到。", [(1, "not_found", said, [])])],
                            session=[ds("domains", domains=[plain]), ds("report", answers=[(1, "not_found", said, [])], reply="做不到")])
            events, _ = turn("把庫存改成 3", fake)
            assert f"1. 把庫存改成 3：{said}" in final_reply(events) and f"1. 把庫存改成 3：{said}" in tools_of(events)[0], (final_reply(events), tools_of(events)[0])
            assert "查不到" not in final_reply(events), final_reply(events)
            # 沒有查任何東西：領域寫成答到了、沒有出處也收（不交回）；主 session 自己換句話說、編了出處，照領域寫的那一句給人看，不交回、不標沒過核對
            fake = FakeChat(main=[task("改庫存", ["把庫存改成 3"]), answer("沒辦法改。", [(1, "answered", "目前沒有辦法直接改。", ["#領域的結果"])])],
                            session=[ds("domains", domains=[plain]), ds("report", answers=[(1, "answered", said, [])], reply="做不到")])
            events, _ = turn("把庫存改成 3", fake)
            roles = [c["role"] for c in fake.calls if c["role"] in ("main", "session")]
            assert roles == ["main", "session", "session", "main"], ("兩邊都不交回", roles)
            assert f"1. 把庫存改成 3：{said}" in final_reply(events) and "沒有通過核對" not in final_reply(events) and "#領域的結果" not in final_reply(events), final_reply(events)
            assert parse_answers([{"item": 1, "status": "answered", "text": said, "refs": ["#9"]}]) == [{"item": 1, "status": "not_found", "text": said, "refs": []}]
            assert no_answer("沒有這個檔案") == "查不到。沒有這個檔案" and answers_text([{"item": 1, "status": "not_found", "text": said, "refs": []},
                {"item": 2, "status": "not_found", "text": "沒有", "refs": []}]) == f"1. {said}\n2. 查不到。沒有"

        def t_param_types():
            # 參數表的新種類（第一百一十八次，標準框架第 1 步）：從清單挑（清單從資料拿，選項路由）、數字、存檔編號、AI 寫的指令，與「沒提到時用現在的」；
            # 核對、補值、給 AI 看的參數說明、表單（從清單挑的只能寫清單上的）、「/」的讀法——以前只有名稱、文字、路徑、檔名寫法、名稱清單、搜尋的字
            from agent_core.execution.direct import composite_args
            base = tempfile.mkdtemp(prefix="params_")
            params = [{"name": "view", "type": "option", "options_from": {"file": "zz.service.json", "key": "views"}, "required": True, "desc": "查哪一種"},
                      {"name": "lines", "type": "number", "min": 1, "max": 500, "default": 20, "desc": "幾行"},
                      {"name": "rid", "type": "id", "desc": "哪一份存檔"}, {"name": "cmd", "type": "command", "desc": "要跑的指令"},
                      {"name": "where", "type": "path", "state": "cwd", "desc": "在哪裡"}, {"name": "box", "type": "name", "state": "container", "desc": "哪個容器"}]
            skeleton = {"nodes": [{"id": "a", "tool": "list_dir", "args": [{"if": "where", "args": ["{where}"]}]}]}

            def skill(ps):
                return ("---\ntype: Skill\ntitle: 測試用\ndescription: 測試用的新參數\nversion: 1.0.0\nanswers: [\"內容\"]\n"
                        'topology: {"depends_on": [], "sub_skills": ["list_dir"]}\n'
                        f"parameters: {json.dumps(ps, ensure_ascii=False)}\n---\n\n# 什麼時候用\n測試。\n\n"
                        f"# 骨架\n```json\n{json.dumps(skeleton)}\n```\n\n# 回退\n```json\n[]\n```\n\n# 策略與 SOP\n測試。\n")
            try:
                os.makedirs(os.path.join(base, "zz"))
                files = {"SKILLS.md": "# zz：假的系統\n\n假的系統（唯讀）。\n\n## 複合技能\n- [probe](probe.md) — 測試用\n- [pick](pick.md) — 清單從檔名與唯一一份檔案拿\n- [bad](bad.md) — 寫錯的\n\n"
                                      "## 工具\n- [list_dir](../tools/list_dir.md) — 看資料夾\n",
                         "zz.service.json": json.dumps({"views": {"robots": {}, "stations": {}, "queue": {}},
                                                        "kinds": {"a": {"desc": "第一種"}, "b": {"desc": " 第二\n  種 "}, "c": {}}}),
                         "words.json": "{}",
                         "probe.md": skill(params),
                         "pick.md": skill([{"name": "service", "type": "option", "options_from": {"files": "*.service.json"}, "desc": "哪個系統"},
                                           {"name": "kind", "type": "option", "options_from": {"file": "*.service.json", "key": "kinds"}, "desc": "哪一種"},
                                           {"name": "where", "type": "path", "desc": "骨架用到"}]),
                         "bad.md": skill([{"name": "a", "type": "option", "desc": "沒寫清單"}, {"name": "b", "type": "number", "min": "1", "desc": "範圍不是整數"},
                                          {"name": "c", "type": "name", "state": "box", "desc": "沒有這種現在的值"},
                                          {"name": "d", "type": "path", "state": "cwd", "default": ".", "desc": "兩個都寫"},
                                          {"name": "e", "type": "option", "options_from": {"file": "*.json", "key": "views"}, "desc": "對到兩份"},
                                          {"name": "f", "type": "option", "options_from": {"files": "*.nothing"}, "desc": "沒有這種檔"},
                                          {"name": "where", "type": "path", "desc": "骨架用到"}])}
                for name, text in files.items():
                    with open(os.path.join(base, "zz", name), "w", encoding="utf-8") as f:
                        f.write(text)
                got = composite.load_domain(base, os.path.join(tmp, "skills_system", "tools"), "zz")
                assert "probe" in got["skills"] and not [x for x in got["problems"] if x.startswith("probe")], got["problems"]
                assert {x.split("：")[1] for x in got["problems"] if x.startswith("bad")} == {"a", "b", "c", "d", "e", "f"}, got["problems"]
                assert "bad：e：options_from：*.json 在這個資料夾對到 2 份（要剛好一份）" in got["problems"] \
                    and "bad：f：options_from：這個資料夾沒有 *.nothing" in got["problems"], got["problems"]
                assert "pick" in got["skills"] and not [x for x in got["problems"] if x.startswith("pick")], got["problems"]
                spec = got["skills"]["probe"]
                P = {p["name"]: p for p in spec["parameters"]}
                assert P["view"]["options"] == ["robots", "stations", "queue"], "清單從資料拿（讀法檔的 views），參數表不再抄一次"
                # 核對：從清單挑的不核對原文、只看是不是清單上的（照清單的寫法）；數字與存檔編號要在原文裡；指令不核對原文
                vp = composite.verify_param
                assert vp(P["view"], "車子", "Robots", "車子在哪") == ("robots", None)
                assert vp(P["view"], "車子", "cars", "車子在哪")[0] is None and "robots、stations、queue" in vp(P["view"], "車子", "cars", "車子在哪")[1]
                assert vp(P["view"], "", "queue", "車子在哪") == ("queue", None) and vp(P["view"], "不在原文的字", "stations", "車子在哪") == ("stations", None) \
                    and vp(P["view"], "", "", "車子在哪") == (None, None), "從清單挑的不核對原文（清單上常是系統的字，人的話裡不會有；第一百二十四次之三）"
                assert vp(P["lines"], "前 50 行", "50", "看前 50 行") == ("50", None) and vp(P["lines"], "前 500 行", "50", "看前 500 行")[0] is None
                assert "1～500" in (vp(P["lines"], "前 900 行", "900", "看前 900 行")[1] or ""), "超出範圍"
                assert vp(P["rid"], "#12 那份", "#12", "#12 那份說什麼") == ("12", None) and vp(P["rid"], "#12 那份", "13", "#12 那份說什麼")[0] is None
                assert vp(P["cmd"], "", "  ros2 topic list  ", "原文沒有") == ("ros2 topic list", None), "AI 寫的指令不核對原文"
                # 補值：沒提到的先用現在的（工作目錄有、目標容器沒有就不補），再用預設值
                was = agent.target_container
                agent.target_container = ""
                st = {"params": {"view": {"value": "robots", "source": "contract"}}, "cwd": tmp, "auto_filled": [], "fetches": []}
                assert composite.Runner(agent)._complete(st, spec) is None
                assert st["params"]["where"] == {"value": agent.current_cwd, "source": "state"} and "box" not in st["params"] \
                    and st["params"]["lines"]["value"] == 20, st["params"]
                agent.target_container = "cam_box"
                st = {"params": {"view": {"value": "robots", "source": "contract"}}, "cwd": tmp, "auto_filled": [], "fetches": []}
                composite.Runner(agent)._complete(st, spec)
                agent.target_container = was
                assert st["params"]["box"] == {"value": "cam_box", "source": "state"}, st["params"]
                # 給 AI 看的參數說明與表單
                rows = domain_session.DomainSession._param_rows(spec)
                assert "- view（從這幾個挑一個、不用抄原文：robots、stations、queue，必填）：查哪一種" in rows and "- where（路徑，沒有提到就用現在的工作目錄）：在哪裡" in rows \
                    and "- rid（存檔編號（#數字），沒有提到就不用）" in rows and "- box（名稱，沒有提到就用現在的目標容器）" in rows, rows
                schema = domain_form_schema(["view", "lines"], {"view": P["view"]["options"]})["properties"]["params"]["properties"]
                assert schema["view"]["properties"]["value"]["enum"] == ["robots", "stations", "queue", ""] and "enum" not in schema["lines"]["properties"]["value"], schema
                # 清單從檔名拿（登記了哪幾個服務）與從「唯一一份這樣結尾的檔」拿（技能檔不寫是哪一套系統）；資料裡寫了說明的附在表單上；只有一個的沒提到就用它（標準框架第 3 步）
                pick = got["skills"]["pick"]
                Q = {p["name"]: p for p in pick["parameters"]}
                assert Q["service"]["options"] == ["zz"] and Q["service"]["default"] == "zz", Q["service"]
                assert Q["kind"]["options"] == ["a", "b", "c"] and Q["kind"]["option_desc"] == {"a": "第一種", "b": "第二 種"} and "default" not in Q["kind"], Q["kind"]
                rows2 = domain_session.DomainSession._param_rows(pick)
                assert "- service（從這幾個挑一個、不用抄原文：zz，沒有提到就用 zz）：哪個系統" in rows2 \
                    and "- kind（從下面這幾個挑一個、不用抄原文，沒有提到就不用）：哪一種\n    - a：第一種\n    - b：第二 種\n    - c：—" in rows2, rows2
                st = {"params": {}, "cwd": tmp, "auto_filled": [], "fetches": []}
                assert composite.Runner(agent)._complete(st, pick) is None and st["params"] == {"service": {"value": "zz", "source": "default"}}, st["params"]
                # 「/」：照種類讀
                got2, err = composite_args(spec["parameters"], "Robots 50 #12 'ls -la'")
                assert err is None and {k: v["value"] for k, v in got2.items()} == {"view": "robots", "lines": "50", "rid": "12", "cmd": "ls -la"}, (got2, err)
                assert composite_args(spec["parameters"], "cars")[1] == "view「cars」要是這幾個之一：robots、stations、queue"
                assert composite_args(spec["parameters"], "robots 900")[1] == "lines「900」要是整數（1～500）"
                assert composite_args(spec["parameters"], "robots 5 x12")[1] == "rid「x12」要是存檔編號（#數字）"
            finally:
                shutil.rmtree(base, ignore_errors=True)

        def t_dispatch_skill_files():
            # 調度系統的 5 支技能換成技能檔（標準框架第 3 步 3a）：放在領域資料夾、技能清單只列一行（挑了才給表單），舊的工具規格拿掉；技能清單的〈做法〉拆回
            # 手冊（「自己查」那一節的提示：AI 挑到那一節才放）與讀法檔（查法的說明附在表單上）；表單照核對收下，代進骨架就是原本腳本的寫法
            from agent_core.common import prompt_files
            reg = agent.domain_registry()
            d = reg["domains"]["rmf_dispatch"]
            five = ["status_check", "api_query", "site_map", "track", "remind"]
            assert all(n in d["skills"] and n in d["tools"] for n in five) and d["practice"] == "", (list(d["skills"]), d["tools"], d["practice"][:200])
            assert not [n for n in five if os.path.exists(os.path.join(tmp, "skills_system", "tools", n + ".md"))], "技能檔只有一份（舊的工具規格拿掉）"
            assert agent.background_spec("track") == "track" and agent.background_spec("api_query") is None, "在網頁背景跑的照技能檔的規格"
            sess = domain_session.DomainSession(agent, reg)
            text = sess._skills_text({"domains": ["rmf_dispatch"]})
            assert all(prompt_files.load("domain/session.md", "single_entry", name=n, description=d["skills"][n]["meta"]["description"]) in text
                       for n in five), text[:1500]
            assert "args 的寫法" not in text.split("### 共用的工具")[0], "這個領域的技能都填表單，不再照 args 的寫法"
            ask = next(a for a in d["asks"] if a["open"])
            assert ask["hint"] and ask["hint"] not in text, "沒挑到「自己查」那一節不放提示"
            assert ask["hint"] in sess._skills_text({"domains": ["rmf_dispatch"], "book": {"opened": [ask["name"]]}}), "挑到才放"
            job = {"cwd": tmp, "sources": "tb1 現在的狀態怎麼樣？\n要回答的項目：tb1 的狀態"}
            params, problems, _ = sess._contract(job, d["skills"]["api_query"], {"view": {"quote": "tb1 的狀態", "value": "Robots"},
                                                                               "target": {"quote": "tb1", "value": "tb1"}, "limit": {"quote": "", "value": ""}})
            assert not problems and {k: v["value"] for k, v in params.items()} == {"view": "robots", "target": "tb1"}, (params, problems)
            values = {"service": "rmf", "view": "robots", "target": "tb1"}
            nodes, _ = composite.expand_nodes(d["skills"]["api_query"]["skeleton"]["nodes"], values)
            assert [(n["tool"], n["args"]) for n in nodes] == [("api_query", ["rmf", "robots", "tb1"])], nodes
            _, problems, bad = sess._contract(job, d["skills"]["api_query"], {"view": {"quote": "tb1 的狀態", "value": "cars"}})
            assert bad == ["view"] and problems, ("查法要是讀法檔上的", problems)
            # 查法是系統的字、人的話裡沒有：沒抄原文照收；對象（名字）照舊要在原文裡（第一百二十四次之二：「S2 怎麼還沒出發？」查法被擋兩次、改用別的技能查錯）
            job = {"cwd": tmp, "sources": "S2 怎麼還沒出發？\n要回答的項目：S2 怎麼還沒出發？"}
            params, problems, _ = sess._contract(job, d["skills"]["api_query"], {"view": {"quote": "", "value": "robots"}, "target": {"quote": "S2", "value": "S2"}})
            assert not problems and {k: v["value"] for k, v in params.items()} == {"view": "robots", "target": "S2"}, (params, problems)
            _, problems, bad = sess._contract(job, d["skills"]["api_query"], {"view": {"quote": "", "value": "robots"}, "target": {"quote": "", "value": "tb9"}})
            assert bad == ["target"], ("對象沒抄、原文也沒有：照舊擋", problems)

        def t_handbook_open():
            # 通用的手冊（第一百一十八次，標準框架第 1 步）：還沒有固定做法的領域先寫一節「自己查」，〈做法〉搬進那一節的「提示」（好幾行，下面縮排）——
            # 手冊只有這種節時不叫 AI 挑節、提示全部放在技能清單原本〈做法〉的位置；混著固定做法的手冊，AI 挑到那一節才放（字跟原本〈做法〉一樣）
            from agent_core.common import knowledge, prompt_files
            from agent_core.domain_session import handbook
            hint = "- 先看 A（`list_dir .`）\n- **常見情況**：\n  - 停了：看 B"
            open_part = "## 這個領域的事\n- 人會怎麼說：這個領域的任何事\n- 做法：自己查\n- 提示：\n" + "".join(f"  {x}\n" for x in hint.split("\n"))
            fixed = "## 看資料夾\n- 人會怎麼說：資料夾裡有什麼\n- 認得的字：資料夾\n- 做法：list_dir .\n"
            head = "---\ntype: Handbook\ntitle: 測試\n---\n\n# 寫法\n給人看的。\n\n"
            asks, bad = handbook.parse(head + open_part, "zz/HANDBOOK.md", {}, ["list_dir"])
            assert not bad and len(asks) == 1 and asks[0]["open"] and asks[0]["hint"] == hint, (bad, asks)
            _, bad = handbook.parse(head + fixed.replace("- 做法：list_dir .\n", "- 做法：list_dir .\n- 提示：不行\n"), "zz/HANDBOOK.md", {}, ["list_dir"])
            assert bad and "「提示」只寫在做法是「自己查」的節" in bad[0], bad
            assert knowledge.sections("## a\n- x：1\n  2\n", ("x",))[1][0]["lines"] == {"x": "1"}, "別的標籤下面縮排的行照舊不收（給人看的換行）"
            assert knowledge.sections("## a\n- x：1\n  2\n\n  3\n", ("x",), ("x",))[1][0]["lines"] == {"x": "1\n2"}, "空行就結束"
            base = tempfile.mkdtemp(prefix="handbook_open_")
            try:
                for name, book in (("zz", open_part), ("yy", open_part + "\n" + fixed)):
                    os.makedirs(os.path.join(base, name))
                    with open(os.path.join(base, name, "SKILLS.md"), "w", encoding="utf-8") as f:
                        f.write(f"# {name}：假的系統\n\n假的系統（唯讀）。\n\n## 工具\n- [list_dir](../tools/list_dir.md) — 看資料夾\n")
                    with open(os.path.join(base, name, "HANDBOOK.md"), "w", encoding="utf-8") as f:
                        f.write(head + book)
                reg = agent.domain_registry()
                reg = dict(reg, domains=dict(reg["domains"], **{n: composite.load_domain(base, os.path.join(tmp, "skills_system", "tools"), n) for n in ("zz", "yy")}))
                assert [len(reg["domains"][n]["asks"]) for n in ("zz", "yy")] == [1, 2] and not reg["domains"]["zz"]["problems"], reg["domains"]["zz"]["problems"]
                session = domain_session.DomainSession(agent, reg)
                row = prompt_files.load("domain/session.md", "skills_practice", practice=hint)
                assert row in session._skills_text({"domains": ["zz"]}), "手冊只有自己查的節：提示放在〈做法〉的位置（字跟原本〈做法〉一樣）"
                assert row not in session._skills_text({"domains": ["yy"]}) and row in session._skills_text({"domains": ["yy"], "book": {"opened": ["這個領域的事"]}}), \
                    "混著固定做法的：AI 挑到那一節才放"
                job = {"id": session.store.new_id(), "items": ["zz 那邊怎麼了"], "question": "zz 那邊怎麼了"}

                def boom(**kw):
                    raise AssertionError("手冊只有自己查的節：不叫 AI 挑節")
                ollama.chat = boom
                assert session._book(job, {"domain": "zz", "found": [], "lost": [], "read": [], "whole": False}) is None and "自己查" in job["book"]["none"], job["book"]
            finally:
                shutil.rmtree(base, ignore_errors=True)

        def t_reply_order():
            # 回覆的欄位順序就是生成順序（Ollama 照 schema 的順序輸出）。主 session：action 一律放最後——answers 排在 action 後面時，
            # 模型照範例寫完 action 要收尾的 `"}}` 不合法，結尾的符號寫進了 args（三階層第 5 步 5-3 的評測）；AGENT.md 的每個範例照這個順序、
            # 寫完 action 就結束；存回對話的 JSON（drop_cut）也一樣。領域 session：照 domain/session.md 寫的順序（先理由與狀態，最後一句 reply）。
            full = ["thought", "reply", "answers", "action"]
            orders = [list(agent_reply_schema(True)["properties"]), list(agent_reply_schema(True, 2)["properties"]),
                      list(agent_reply_schema(False, 2)["properties"])]
            assert orders == [["thought", "reply", "action"], full, full], orders
            with open(os.path.join(tmp, "prompts", "AGENT.md"), encoding="utf-8") as f:
                examples = re.findall(r"範例（[^）]*）：`([^`]+)`", f.read())
            for ex in examples:
                keys = list(json.loads(ex))
                assert keys == [k for k in full if k in keys] and keys[-1] == "action", keys
            assert len(examples) == 4, len(examples)
            parsed = parse_agent_reply(json.dumps({"thought": "t", "reply": "r", "action": {"command": "c", "args": "a" * REPLY_ARGS_CHARS}}))
            _, raw = drop_cut(parsed)
            assert parsed["cut"] == ["args"] and list(json.loads(raw)) == full and json.loads(raw)["action"] is None, raw[:200]
            order = list(domain_session_schema(["repo_analysis"], 2)["properties"])
            assert order == ["thought", "state", "domains", "skill", "answers", "reply"], order
            system = domain_session.DomainSession(agent, agent.domain_registry())._system()
            assert "、".join(order) in system, "domain/session.md 寫的欄位順序跟 schema 一樣"
            assert list(domain_form_schema()["properties"]) == ["thought", "args"], "工具的表單只有 args"
            form = domain_form_schema(["name", "path"])["properties"]
            assert list(form) == ["thought", "params"] and list(form["params"]["properties"]) == ["name", "path"], form
            assert list(form["params"]["properties"]["name"]["properties"]) == ["quote", "value"], "每一欄先抄原文再寫值"

        def t_gate():
            assert "交辦" in (agent.domain_gate("search_text") or ""), "主 session 叫領域的工具要擋"
            assert "交辦" in (agent.domain_gate("scripts/grep_cmd.py") or ""), "腳本也擋"
            assert "有骨架的技能" in (agent.domain_gate("py_usage") or ""), "有骨架的技能的名稱也擋"
            assert agent.domain_gate("list_dir") is None, "主 session 自己的工具照用（自己做打開時）"
            named = agent.domain_gate("repo_analysis") or ""
            assert "是領域的名稱，不是技能" in named and "交辦" in named, named
            assert "repo_analysis" not in agent.domain_gate("search_text") and "repo_analysis" not in agent.domain_gate("py_usage"), \
                "擋下的說明寫領域做什麼、不寫識別名稱"
            assert agent.domain_gate("pkg") is None, "只認領域的名稱"
            agent._sub_allowed = {"domain": "repo_analysis", "tools": {"search_text", "list_dir"}}
            try:
                assert agent.domain_gate("search_text") is None, "領域 session 裡選的領域的工具可以用"
                blocked = agent.domain_gate("docker_ctl") or ""
                assert "不在你選的領域的技能清單裡" in blocked and "search_text" in blocked, blocked
            finally:
                agent._sub_allowed = None
            # 一個工具一個主人（第八十一次）：共用的只有回顧存檔；列目錄、找檔案是主 session 自己的（也在找檔案的領域的清單上）；其他的工具只歸一個領域
            reg = agent.domain_registry()
            assert reg["shared"] == ["result_list", "result_grep", "result_view"] and {"list_dir", "find_file", "host_runcmd", "file_ops"} <= set(reg["own"]) \
                and not set(reg["own"]) & set(reg["hidden"]), (reg["shared"], reg["own"])
            owners = {}
            for n, d in reg["all"].items():
                for t in d["tools"]:
                    if t not in reg["shared"] and t not in reg["own"]:
                        owners.setdefault(t, []).append(n)
            assert not {t: ns for t, ns in owners.items() if len(ns) > 1}, ("一個工具只歸一個領域", {t: ns for t, ns in owners.items() if len(ns) > 1})
            session = domain_session.DomainSession(agent, reg)
            rmf = session._available({"domains": ["rmf_dispatch"]})[1]
            assert not {"list_dir", "find_file", "ROS2_topic_echo", "docker_containers", "docker_open", "ROS2_workspace_env"} & set(rmf) and set(reg["shared"]) <= set(rmf), \
                ("調度系統只讀調度系統：別的領域的工具、列目錄與找檔案都不在它的清單上", rmf)
            assert {"list_dir", "find_file"} <= set(session._available({"domains": ["repo_analysis"]})[1]), "找檔案的領域照用列目錄、找檔案"
            # 主 session 自己做關著（網頁的預設）：它用的工具主 session 也不能用，照實說沒有啟用；回顧存檔照用；打開照用
            saved = agent.domains_on
            try:
                agent.domains_on = "rmf_dispatch"
                for t in ("list_dir", "host_runcmd", "scripts/ls_cmd.py"):
                    got = agent.domain_gate(t) or ""
                    assert got.startswith("[ERROR] ") and "沒有啟用" in got and agent.own_label() in got, (t, got)
                assert agent.domain_gate("result_view") is None, "回顧存檔照用"
                agent.domains_on = "rmf_dispatch,own"
                assert agent.domain_gate("host_runcmd") is None and agent.domain_gate("list_dir") is None, "打開照用"
            finally:
                agent.domains_on = saved

        def t_task_checks():
            agent.set_current_task("檢查")
            assert "goal" in agent.run_task({"task": {"goal": "", "items": [{"quote": "檢查"}]}}), "子目標是空的要擋"
            assert "1～6 項" in agent.run_task({"task": {"goal": "g", "items": [{"quote": "檢查"}] * 7}}), "項目數要擋"
            fake = FakeChat(main=[task("找 alpha", ["定義在哪"]), task("找 alpha", ["定義在哪"]), say("好")])
            events, _ = turn("找 alpha 定義在哪", fake)
            outs = tools_of(events)
            assert outs[0].startswith(DOMAIN_RESULT_HEAD) and "交辦的報告" in outs[0], outs[0][:200]
            assert "一模一樣" in outs[1], outs[1][:200]
            fake = FakeChat(main=[task(f"找 alpha 第 {k} 次", ["找 alpha"]) for k in range(4)] + [say("好")])
            events, _ = turn("找 alpha", fake)
            assert "最多 3 次" in tools_of(events)[3], tools_of(events)[3][:200]

        def t_quote():
            # 交辦的每一項是使用者的原話（框架討論紀錄第 27 輪）：帶進領域 session 的第一則訊息、報告、主 session 要回答的項目與提煉的錨點；之前幾則訊息
            # 裡的也可以。改寫的項目由程式拿掉、問句由程式整句放進項目（第 34 輪，t_ask_items）
            q = "pkg 裡的 beta 定義在哪？它還被誰用到？"
            fake = FakeChat(main=[task("找 pkg 裡的 beta", ["beta 定義在哪", "它還被誰用到"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            events, _ = turn(q, fake)
            outs = tools_of(events)
            first = fake.session_msgs(0)
            assert "每一項是使用者的原話" in first[0]["content"], "system prompt 寫明項目是使用者的原話"
            assert "【要回答的項目】（使用者的原話；回報時 answers 照這個編號）\n1. beta 定義在哪\n2. 它還被誰用到\n" in first[-1]["content"], \
                first[-1]["content"][:600]
            job = last_job()
            assert job["items"] == ["beta 定義在哪", "它還被誰用到"] and "quotes" not in job, job["items"]
            assert "- 要回答的項目 2：它還被誰用到\n" in job["result"]["report"], job["result"]["report"][:400]
            assert "1. beta 定義在哪\n2. 它還被誰用到" in outs[0], "主 session 要回答的項目也是原話"
            assert "它還被誰用到" in domain_session.DomainSession._anchor(job), "提煉的錨點是原話"
            fake = FakeChat(main=[task("找 pkg 裡呼叫 beta 的函式", ["那呼叫它的函式呢", "它還被誰用到"]), say("好")])
            events, _ = turn("那呼叫它的函式呢？", fake)
            assert tools_of(events)[0].startswith(DOMAIN_RESULT_HEAD), ("之前一則訊息裡的原話也可以（這一則的問句也放進了項目）", tools_of(events)[0][:200])

        def t_task_as_command():
            # 做到一半才想交辦：這一回合第一關挑的是「自己做」，後面的回覆格式只給寫技能，程式的提醒卻叫它填「交辦」——它只好寫成技能 task／交辦（存過的 12,755 個回合裡
            # 18 個這樣，只有 3 個做得完）。照它的意思交辦：寫 JSON、多包一層、只寫一句話的都收；沒寫項目的由程式照原話分；沒寫要做什麼的說清楚怎麼寫，不說成沒有這個技能
            for command, args, goal, items in (("task", '{"goal": "找 alpha"}', "找 alpha", []), ("task", '{"task": {"goal": "找 alpha"}}', "找 alpha", []), ("交辦", "找 alpha 定義在哪", "找 alpha 定義在哪", []),
                                               ("task", '{"goal": "找 alpha", "background": [], "items": [{"quote": "在哪"}]}', "找 alpha", ["在哪"]), ("task", {"goal": "找 alpha"}, "找 alpha", []),
                                               ('交辦 {"task": {"goal": "找 alpha"}}', "", "找 alpha", []), ("交辦", "", "", []), ("task", '{"goal": "找 al', "", []), ("task", "...", "", [])):
                got = parse_agent_reply(json.dumps({"thought": "", "reply": "交辦", "action": {"command": command, "args": args}}, ensure_ascii=False))["action"]
                assert got == {"task": {"goal": goal, "background": [], "constraints": [], "items": [{"quote": x} for x in items]}}, (command, args, got)
            assert parse_agent_reply(json.dumps({"thought": "", "reply": "", "action": {"command": "task_ctl", "args": "list"}}))["action"] == {"command": "task_ctl", "args": "list"}
            for said, step, items in (("看一下有哪些檔案，再把 alpha 的定義寫進 note.txt。", {"command": "task", "args": '{"goal": "找 alpha 的定義"}'}, ["看一下有哪些檔案，再把 alpha 的定義寫進 note.txt。"]),
                                      ("看一下有哪些檔案。alpha 定義在哪？", {"command": "交辦", "args": "找 alpha 定義在哪"}, ["看一下有哪些檔案。", "alpha 定義在哪？"])):
                fake = FakeChat(main=[{"thought": "", "reply": "先看", "action": {"command": "scripts/ls_cmd.py", "args": "."}}, {"thought": "", "reply": "交辦", "action": step}, say("好")],
                                session=[ds("domains", domains=["repo_analysis"])])
                outs = tools_of(turn(said, fake)[0])
                assert outs[1].startswith(DOMAIN_RESULT_HEAD) and last_job()["items"] == items, (said, outs[1][:300], last_job()["items"])
            fake = FakeChat(main=[{"thought": "", "reply": "先看", "action": {"command": "scripts/ls_cmd.py", "args": "."}}, {"thought": "", "reply": "...", "action": {"command": "交辦", "args": ""}}, say("好")])
            told = tools_of(turn("alpha 定義在哪", fake)[0])[1]
            assert told.startswith("[ERROR]") and "goal 是空的" in told and "command 填 task" in told and "沒有 `" not in told, told[:300]

        # ------------------------------------------------------------ 領域 session：工具
        def t_domain_named():
            fake = FakeChat(main=[{"thought": "找檔案", "reply": "用 repo_analysis 找。", "action": {"command": "repo_analysis", "args": ""}},
                                  task("找 pkg 裡的 alpha 定義在哪", ["定義在哪"]), say("好")])
            turn("pkg 裡的 alpha 定義在哪？", fake)
            mains = [c for c in fake.calls if c["role"] == "main"]
            told = mains[1]["messages"][-1]["content"]
            assert "repo_analysis 是領域的名稱，不是技能" in told and "交辦" in told, told[:400]
            assert "已經移除" not in told and "沒有這個功能" not in told, ("不要說成移除的技能（e4b 會因此放棄）", told[:400])
            report = mains[2]["messages"][-1]["content"]
            head = [ln for ln in report.split("\n") if ln.startswith("- 領域：")]
            assert head and "repo_analysis" not in head[0] and "找檔案" in head[0], ("報告給主 session：領域寫它做什麼", report[:400])

        def t_tool_flow():
            # search_text 換成技能檔（標準框架第 2 步，框架討論紀錄第一百二十一次之二）：清單上只列一行（第一百二十一次之三），選了給參數表單、
            # 照一個節點的骨架跑腳本；還是工具的（find_file）照舊附 args 的寫法（工具表單本身：t_form_tool）
            q = "pkg 裡的 alpha 定義在哪個檔案的第幾行？"
            fake = FakeChat(
                main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]),
                      answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:1（def alpha）", ["pkg/mod.py:1"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha", "pkg"),
                         ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")])
            events, _ = turn(q, fake)
            first = fake.session_msgs(0)
            assert SESSION_MARK in first[0]["content"] and "repo_analysis" in first[0]["content"], "system prompt 有領域清單"
            # 領域 session 接自己的動態區（build_domain_tail）：工作目錄、目標容器、ROS 2 Workspace；主 session 的先前的東西的目錄、
            # 要打開哪幾筆不接（〈role〉拆乾淨）
            from agent_core.common import prompt_files
            heads = [prompt_files.load("harness/state_tail.md", name, lines="", rids="").split("\n")[0] for name in ("drawers", "recall_open")]
            for msgs in (first, fake.session_msgs(1)):
                assert "CURRENT_TARGET_CONTAINER" in msgs[-1]["content"] and "CURRENT_ROS2_WORKSPACE" in msgs[-1]["content"] \
                    and not any(h in msgs[-1]["content"] for h in heads), msgs[-1]["content"][-600:]
            main_tail = next(c for c in fake.calls if c["role"] == "main")["messages"][-1]["content"]
            assert heads[0] in main_tail and "CURRENT_TARGET_CONTAINER" not in main_tail, main_tail[-600:]
            agent._gate_open = ["7"]
            try:
                assert not any(h in agent.build_domain_tail() for h in heads) and heads[1] in agent.build_state_tail()
            finally:
                agent._gate_open = None
            assert "【子目標】" in first[-1]["content"] and "先選領域" in first[-1]["content"]
            listing = fake.session_msgs(1)[-1]["content"]
            assert "【技能清單】" in listing and "py_usage" in listing and "參數：" in listing, listing[:500]
            assert "- search_text：" in listing and "args 的寫法：`\"<關鍵字>\"" not in listing and "`search_text " not in listing, \
                ("換成技能檔的不是工具的 args 寫法", listing[:1500])
            nxt = listing.split("- search_text：", 1)[1].split("\n")
            assert not nxt[1].startswith("  "), ("技能檔只列一行，挑了才給表單", nxt[:3])
            assert "args 的寫法：`\"<名稱關鍵字>\"" in listing and "`find_file " not in listing, "工具附 args 的寫法（只有參數的部分）"
            form = fake.session_msgs(2)[-1]["content"]
            assert form.startswith("【參數表單】search_text（有骨架的技能）") and "- keyword（" in form, form[:300]
            props = [c for c in fake.calls if c["role"] == "session"][2]["format"]["properties"]
            assert list(props) == ["thought", "params"] and list(props["params"]["properties"]) == ["keyword", "path", "files", "exclude", "all_dirs"], \
                "技能的表單：參數名稱就是欄位"
            job = last_job()
            assert job["status"] == "done" and job["domains"] == ["repo_analysis"], job["status"]
            assert [s["skill"] for s in job["steps"]] == ["search_text"] and job["steps"][0]["result_ids"], job["steps"]
            st = job["steps"][0]
            assert st["kind"] == "composite" and st["params"]["keyword"]["value"] == "alpha" and st["params"]["path"]["value"] == "pkg", st["params"]
            assert [(o["tool"], o["args"]) for o in st["composite"]["outputs"]] == [("search_text", ["alpha", "pkg"])], "骨架照參數跑腳本"
            assert job["turns"] == 3 and job["forms"] == 1, ("表單的那一輪不算在回的輪數裡", job["turns"], job["forms"])
            assert not job["problems"], job["problems"]
            result = fake.session_msgs(3)[-1]["content"]
            assert result.startswith("[tool result]") and "【第 1 步的結果】search_text" in result and "：search_text alpha pkg → " in result, result[:600]
            report = tools_of(events)[0]
            assert report.startswith(DOMAIN_RESULT_HEAD) and "交辦的報告（做完）" in report and "這一回合要回答的項目" in report, report[:300]
            assert "> " in report and "pkg/mod.py:1" in report, "報告的回答附出處那一行"
            shown = final_reply(events)
            assert "1. alpha 定義在哪個檔案的第幾行：定義在 pkg/mod.py:1" in shown and "> " in shown, ("照項目（原話）排", shown)

        def t_tool_records():
            fake = FakeChat(    # 這一項自己交辦一次（每一項從新的對話開始；之前用的是上一項留下的）
                main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]),
                      answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:1（def alpha）", ["pkg/mod.py:1"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha", "pkg"),
                         ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")])
            turn("pkg 裡的 alpha 定義在哪個檔案的第幾行？", fake)
            parsed = {"action": {"task": {"goal": "在 pkg 找 alpha 定義在哪",
                                          "items": [{"quote": "alpha 定義在哪個檔案的第幾行"}]}}}
            recs = domain_calls.calls(agent, parsed, DOMAIN_RESULT_HEAD + "報告")
            head = recs[0]
            assert head["skill"] == "domain_session" and head["job"] and head["domains"] == ["repo_analysis"] and head["steps"] == 1, head
            assert head["turns"] == 3 and head["forms"] == 1, head
            # 換成技能檔的（標準框架第 2 步）：那一步一筆（參數的值），骨架跑的腳本再一筆（via＝那個技能）——情境的「用了哪個工具」照樣看得到
            assert recs[1]["skill"] == "search_text" and recs[1]["via"] == "domain_session" and recs[1]["kind"] == "composite" \
                and recs[1]["args"][:2] == ["alpha", "pkg"], recs[1]
            assert len(recs) == 3 and recs[2]["skill"] == "search_text" and recs[2]["via"] == "search_text" and recs[2]["args"] == ["alpha", "pkg"], recs[2:]
            err = domain_calls.calls(agent, parsed, "[ERROR] 不行")
            assert len(err) == 1 and err[0]["status"] == "ERROR"
            # 工具（args）：那一步一筆，參數照指令列拆開
            fake = FakeChat(main=[task("在 pkg 找 mod 這個檔案", ["mod 在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_file"), fill(args='"mod" pkg'),
                                     ds("report", answers=[(1, "not_found", "（測試）沒有查", [])], reply="查不到")])
            turn("pkg 裡的 mod 在哪？", fake)
            recs = domain_calls.calls(agent, {"action": {"task": {"goal": "在 pkg 找 mod 這個檔案", "items": [{"quote": "mod 在哪"}]}}},
                                      DOMAIN_RESULT_HEAD + "報告")
            assert len(recs) == 2 and recs[1]["skill"] == "find_file" and recs[1]["kind"] == "tool" and recs[1]["args"] == ["mod", "pkg"], recs

        # ------------------------------------------------------------ 領域 session：有骨架的技能
        def t_composite():
            q = "pkg 裡的 alpha 定義在哪、哪裡用到？"
            fake = FakeChat(
                main=[task("找 pkg 裡的 alpha 定義在哪、哪裡用到", ["定義在哪", "哪裡用到"]), say("好")],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                         fill(params=[("name", "omega", "omega"), ("path", "pkg", "pkg")]), fill(params=[("name", "alpha", "alpha")]),
                         ds("skill", skill="py_usage"), fill(params=[("name", "alpha", "alpha"), ("path", "pkg", "pkg")])])
            turn(q, fake)
            calls = [c for c in fake.calls if c["role"] == "session"]
            form = fake.session_msgs(2)[-1]["content"]
            assert form.startswith("【參數表單】py_usage（有骨架的技能）") and "- name（名稱，必填）" in form, form[:400]
            assert list(calls[2]["format"]["properties"]["params"]["properties"]) == ["name", "path", "exclude"], "表單：參數名稱就是欄位"
            rejected = fake.session_msgs(3)[-1]["content"]
            assert "參數沒有通過核對" in rejected and "omega" in rejected and "只重填這幾個參數" in rejected, rejected[:300]
            assert list(calls[3]["format"]["properties"]["params"]["properties"]) == ["name"], "交回重填時只有沒過的參數"
            job = last_job()
            comp = [s for s in job["steps"] if s["kind"] == "composite"]
            assert len(comp) == 1, f"合約沒過不算一步、一模一樣的不執行：{[s['skill'] for s in job['steps']]}"
            st = comp[0]
            assert st["status"] == "done" and st["params"]["name"]["value"] == "alpha", st["params"]
            assert st["params"]["path"]["value"] == "pkg", "重填時沒過的以外照第一次填的"
            assert len(st["result_ids"]) >= 2 and {o["tool"] for o in st["composite"]["outputs"]} >= {"search_text", "code_ast_reader"}, st
            shown = fake.session_msgs(4)[-1]["content"]
            assert "技能的狀態：跑完" in shown and "— 名稱的每一處：code_ast_reader" in shown, shown[:500]
            same = fake.session_msgs(6)[-1]["content"]
            assert "一模一樣" in same, same[:200]

        def t_path_names():
            goal = "找 pkg 裡的 alpha 定義在哪、哪裡用到"
            fake = FakeChat(main=[task(goal, ["定義在哪", "哪裡用到"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                                     fill(params=[("name", "alpha", "alpha"), ("path", "pkg 裡", "pkg 裡的 alpha")])])
            turn("pkg 裡的 alpha 定義在哪、哪裡用到？", fake)
            shown = fake.session_msgs(3)[-1]["content"]
            assert "系統只留原文裡的名稱：path「pkg 裡」→ pkg" in shown and "技能的狀態：跑完" in shown, shown[:500]
            st = next(s for s in last_job()["steps"] if s["kind"] == "composite")
            assert st["params"]["path"]["value"] == "pkg" and st["params"]["path"]["given"] == "pkg 裡", st["params"]
            assert "given" not in st["params"]["name"], ("照寫的不記", st["params"])
            P = {"name": "doc", "type": "path"}
            q = "amr_07 的 cam_driver 規格書"

            def vp(quote, value):
                return composite.verify_param(P, quote, value, quote)

            assert vp(q, "amr_07/cam_driver 規格書") == ("amr_07/cam_driver", None), "名稱＋說明的字：只留名稱"
            assert vp(q, "amr_07/cam_driver*") == ("amr_07/cam_driver", None), "結尾的萬用字元：只留名稱"
            assert vp(q, "cam_driver 規格書") == ("cam_driver", None)
            assert vp("amr_07/", "./amr_07/") == ("amr_07", None), "開頭的 ./、結尾的 / 照舊"
            for quote, value in ((q, "amr_07 的 cam_driver 規格書"), (q, "amr_07/cam_driver_spec"), (q, "amr_07/cam_driver_規格書"),
                                 (q, "amr_07/driver 規格書"), ("amr_07", "../amr_07"), ("docs 底下的 *.md", "docs/*.md"),
                                 ("Camera Driver Spec.md", "Camera Driver Spec.md"), (q, "amr_07/規格書 cam_driver x")):
                got = vp(quote, value)
                assert got[0] is None and "不是抄的原文" in got[1], ("好幾個名稱、翻譯、接在一起、名稱的一部分、原文沒有的目錄、開頭的萬用字元、"
                                                                    "沒有拿掉東西、有別的英數字：照舊交回", value, got)

        def t_form():
            q = "pkg 裡的 alpha 定義在哪？"
            goal = "找 pkg 裡的 alpha 定義在哪"
            fake = FakeChat(main=[task(goal, ["定義在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]),
                                     ds("skill", skill="cpp_symbol"), fill(params=[("names", "zzz", "zzz"), ("path", ".", "")]),
                                     fill(params=[("names", "nosuch_name", "")]),
                                     ds("skill", skill="py_usage"),
                                     fill(params=[("name", "alpha", f"【子目標】\n{goal}"), ("path", "pkg", f"【子目標】{goal}")])])
            turn(q, fake)
            calls = [c for c in fake.calls if c["role"] == "session"]
            assert list(calls[3]["format"]["properties"]["params"]["properties"]) == ["names"], "照寫了預設值（沒抄原文）的 path 不算沒過"
            failed = fake.session_msgs(4)[-1]["content"]
            assert "重填之後還是沒有通過核對" in failed and "值「nosuch_name」沒有抄原文" in failed, failed[:300]
            assert "state" in calls[4]["format"]["properties"], "重填還是沒過：回到每一輪的決定"
            job = last_job()
            assert [s["skill"] for s in job["steps"]] == ["py_usage"], f"沒過的不算一步：{[s['skill'] for s in job['steps']]}"
            st = job["steps"][0]
            assert st["params"]["name"]["quote"] == goal and st["params"]["path"]["value"] == "pkg", ("抄了程式的標題：拿掉再核對", st["params"])
            whys = [b["why"] for b in job["blocked"]]
            assert whys[:2] == ["cpp_symbol 的參數沒有通過核對", "cpp_symbol 的參數重填之後還是沒有通過核對"], whys
            assert job["turns"] == 4 and job["forms"] == 3, (job["turns"], job["forms"])

        def t_grounded():
            goal = "找 pkg 裡的 alpha 定義在哪"
            fake = FakeChat(main=[task(goal, ["定義在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                                     fill(params=[("name", "alpha", "沒有出現過的一段"), ("path", os.path.join(tmp, "pkg"), ""),
                                                  ("exclude", "", "隨便一句")])])
            turn("pkg 裡的 alpha 定義在哪？", fake)
            job = last_job()
            assert job["forms"] == 1 and not [b for b in job["blocked"] if "核對" in b["why"]], ("第一次就過", job["blocked"])
            st = job["steps"][0]
            assert st["params"]["name"] == {"value": "alpha", "quote": "alpha", "source": "contract"}, ("值本身在原文裡", st["params"])
            assert st["params"]["path"]["value"] == "pkg" and "given" not in st["params"]["path"], ("工作目錄底下的絕對路徑", st["params"])
            assert "exclude" not in st["params"] and "技能的狀態：跑完" in fake.session_msgs(3)[-1]["content"], ("空的當成沒提到", st["params"])
            fake = FakeChat(main=[task(goal, ["定義在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                                     fill(params=[("name", "alpha", "alpha"), ("path", ".", goal)]), fill(params=[("path", "pkg", goal)])])
            turn("pkg 裡的 alpha 定義在哪？", fake)
            fix = fake.session_msgs(3)[-1]["content"]
            assert "參數沒有通過核對" in fix and "路徑「.」" in fix, ("預設值配寫著 pkg 的 quote：照核對交回重填", fix[:300])
            assert last_job()["steps"][0]["params"]["path"]["value"] == "pkg", ("重填成 quote 寫的範圍", last_job()["steps"])
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            specs = agent.domain_registry()["domains"]["repo_analysis"]["skills"]
            job = {"cwd": "/w/src", "sources": "照 amr_07 的 cam_driver 規格書：QoS 設定在哪？頻率多少？WP_0815、cam_driver 在哪一行？\n"
                                             "【第 1 步的結果】find_file\namr_07/config/cam.yaml"}

            def form(skill, cells):
                return sess._contract(job, specs[skill], {k: {"quote": q, "value": v} for k, (v, q) in cells.items()})

            params, problems, _ = form("find_lines", {"keyword": ("qos", "qos"), "path": (".", "沒有提到路徑"), "exclude": ("", "隨便一句")})
            assert not problems and set(params) == {"keyword"} and params["keyword"]["value"] == "qos", ("大小寫、預設值配沒有名稱的 quote、空的", params, problems)
            for quote in ("/w/src", "src 底下", "."):
                params, problems, _ = form("find_lines", {"keyword": ("QoS", "QoS"), "path": (".", quote)})
                assert not problems and set(params) == {"keyword"}, ("預設值配的 quote 是工作目錄或它路徑上的一段：當成沒提到", quote, params, problems)
            for quote, why in (("照 amr_07 的 cam_driver 規格書", "路徑「.」"), ("amr_07/config/cam.yaml", "路徑「.」"), ("amr_07 的設定檔", "不在子目標")):
                params, problems, bad = form("find_lines", {"keyword": ("QoS", "QoS"), "path": (".", quote)})
                assert bad == ["path"] and why in problems[0], ("預設值配寫著別的名稱的 quote：照核對交回（quote 裡有「.」也一樣）", quote, params, problems)
            params, problems, _ = form("find_lines", {"keyword": ("QoS", ""), "path": ("/w/src/", "")})
            assert not problems and set(params) == {"keyword"}, ("沒抄 quote、值在原文裡；工作目錄本身＝預設值", params, problems)
            params, problems, _ = form("find_lines", {"keyword": ("QoS", "別段"), "path": ("/w/src/amr_07/config/", "")})
            assert not problems and params["path"]["value"] == "amr_07/config" and "given" not in params["path"], ("絕對路徑換成相對的", params, problems)
            params, problems, _ = form("doc_lookup", {"doc": ("amr_07/cam_driver", "amr_07 的 cam_driver 規格書"), "words": ("wp_0815, CAM_DRIVER", "沒有的一段")})
            assert not problems and params["words"]["value"] == ["wp_0815", "CAM_DRIVER"], ("搜尋的字每一個在原文裡（不分大小寫）", params, problems)
            for skill, cells, why in (("doc_lookup", {"doc": ("amr_07/cam_driver_spec.md", "amr_07 的 cam_driver 規格書"), "words": ("WP_0815", "WP_0815")}, "編的檔名"),
                                      ("find_lines", {"keyword": ("frequency", "頻率多少")}, "翻成英文的字"),
                                      ("find_lines", {"keyword": ("QoS、cam_driver", "QoS")}, "搜尋的文字寫成好幾個"),
                                      ("find_lines", {"keyword": ("map", "")}, "原文沒有的值"),
                                      ("find_lines", {"keyword": ("QoS", "QoS"), "path": ("/etc/amr_07", "amr_07")}, "工作目錄外的絕對路徑照每一段核對")):
                params, problems, bad = form(skill, cells)
                assert problems and len(bad) == 1, (why, params, problems)
            assert "值「map」沒有抄原文" in form("find_lines", {"keyword": ("map", "")})[1][0], "沒抄 quote 的說明照舊"
            assert composite.verify_param({"name": "path", "type": "path"}, "/opt/amr_07", "/opt/amr_07", "/opt/amr_07") == ("/opt/amr_07", None), \
                "絕對路徑開頭的空段照收"
            vp = {"name": "path", "type": "path"}
            assert composite.verify_param(vp, "amr_07/../cam.yaml", "../amr_07", "amr_07/../cam.yaml")[0] is None, "「..」不是名稱"
            assert composite.verify_param(vp, "文件/設計.md", "文件/設計.md", "文件/設計.md") == ("文件/設計.md", None), "中文的名稱照收"
            text = open(os.path.join(tmp, "skills_system", "repo_analysis", "find_lines.md"), encoding="utf-8").read()
            assert text.count('"-C", "2"],') == 1, "骨架的寫法變了：改這個測試"
            spec = dict(skill_spec.composite(text.replace('"-C", "2"],', '"-C", "2", "--case"],')), name="find_lines", text=text)
            problems = composite.validate_skill(spec, os.path.join(tmp, "skills_system", "tools"),
                                                agent.domain_registry()["domains"]["repo_analysis"]["tools"])
            assert any("--case" in x for x in problems), ("搜尋的字不分大小寫：骨架加 --case 的擋下", problems)

        def t_scope():
            # 原文沒有的搜尋字：要搜的範圍裡有才收；檔名寫法照舊照原文核對（框架討論紀錄第 20、21 輪，設計筆記 2.71、2.72）
            fake = FakeChat(main=[task("找 pkg 裡的函式", ["在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_lines"),
                                     fill(params=[("keyword", "beta", "函式的名稱"), ("path", "pkg", "pkg 裡")])])
            turn("pkg 裡的函式在哪？", fake)
            job = last_job()
            assert job["forms"] == 1 and not [b for b in job["blocked"] if "核對" in b["why"]], ("範圍裡有：第一次就過", job["blocked"])
            kw = job["steps"][0]["params"]["keyword"]
            assert kw["source"] == "scope" and kw["value"] == "beta" and kw["hits"]["beta"] >= 1, ("出處寫範圍與筆數", kw)
            assert "def beta" in fake.session_msgs(3)[-1]["content"], "照那個字搜到"
            with open(os.path.join(tmp, "logs", "note.txt"), "w", encoding="utf-8") as f:
                f.write("uniq_logword\n")
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            specs = agent.domain_registry()["domains"]["repo_analysis"]["skills"]
            assert composite.scope_param(specs["find_lines"]) == "path" and composite.scope_param(specs["doc_lookup"]) is None
            job = {"cwd": tmp, "sources": "找 pkg、cpp 與 sub 目錄裡的定義（hpp 檔也看）；照 docs/spec.md 回答"}

            def form(skill, cells):
                return sess._contract(job, specs[skill], {k: {"quote": q, "value": v} for k, (v, q) in cells.items()})

            params, problems, _ = form("find_lines", {"keyword": ("beta|gamma", ""), "path": ("pkg", "pkg")})
            assert not problems and params["keyword"]["source"] == "scope" and set(params["keyword"]["hits"]) == {"beta", "gamma"}, \
                ("| 分開的每一個都有", params, problems)
            params, problems, bad = form("find_lines", {"keyword": ("def beta", "定義"), "files": ("*.py", ""), "path": ("pkg", "pkg")})
            assert bad == ["files"] and params["keyword"]["source"] == "scope", ("自己選的檔名寫法範圍裡有也照舊交回；詞組照字面有", params, problems)
            params, problems, _ = form("cpp_symbol", {"names": ("delta", ""), "path": ("cpp", "cpp")})
            assert not problems and params["names"]["value"] == ["delta"] and params["names"]["source"] == "scope", ("搜尋的字", params, problems)
            params, problems, _ = form("py_usage", {"name": ("gamma", ""), "path": ("pkg", "pkg")})
            assert not problems and params["name"]["source"] == "scope", ("名稱", params, problems)
            params, problems, _ = form("find_lines", {"keyword": ("beta", "")})
            assert not problems and params["keyword"]["source"] == "scope", ("沒寫 path：數工作目錄", params, problems)
            params, problems, _ = form("find_lines", {"keyword": ("beta", ""), "path": ("sub", "sub 目錄")})
            assert not problems and params["path"]["value"] == "sub", ("path 還找不到（執行時才照 fetch 查）：數工作目錄", params, problems)
            params, problems, bad = form("find_lines", {"keyword": ("delta", ""), "files": ("*.py", ""), "path": ("cpp", "cpp")})
            assert bad == ["files"] and params["keyword"]["source"] == "scope", ("檔名寫法照原文核對、沒過的交回；搜尋字照 path 數", params, problems)
            for cells, why in (({"keyword": ("beta", ""), "path": ("cpp", "cpp")}, "換了範圍就沒有"),
                               ({"keyword": ("return", ""), "files": ("*.hpp", "hpp 檔"), "path": ("cpp", "cpp")}, "照原文核對過的 files 縮小之後沒有"),
                               ({"keyword": ("omega", "函式"), "path": ("pkg", "pkg")}, "範圍裡沒有"),
                               ({"keyword": ("beta def", ""), "path": ("pkg", "pkg")}, "詞組照字面沒有"),
                               ({"keyword": ("beta|omega", ""), "path": ("pkg", "pkg")}, "| 分開的有一個沒有"),
                               ({"keyword": ("bet.*", ""), "path": ("pkg", "pkg")}, "正規表示式的符號"),
                               ({"keyword": ("beta、gamma", ""), "path": ("pkg", "pkg")}, "用「、」寫成好幾個（另外談）"),
                               ({"keyword": ("beta", ""), "exclude": ("pkg", "pkg")}, "exclude 拿掉之後沒有"),
                               ({"keyword": ("uniq_logword", "")}, "agent 自己的 logs 不數（剛填的表單記在裡面）")):
                params, problems, bad = form("find_lines", cells)
                assert bad == ["keyword"] and "keyword" not in params, (why, params, problems)
            assert "抄的原文「函式」" in form("find_lines", {"keyword": ("omega", "函式"), "path": ("pkg", "pkg")})[1][0], "沒過的說明照舊"
            params, problems, bad = form("find_lines", {"keyword": ("beta", ""), "path": ("pkgx", "pkgx")})
            assert bad == ["keyword", "path"], ("path 沒過：不數，一起交回", params, problems)
            params, problems, bad = form("doc_lookup", {"doc": ("docs/spec.md", "docs/spec.md"), "words": ("WAITING", "")})
            assert bad == ["words"], ("doc_lookup 不數（要搜的文件執行時才找）", params, problems)

        def t_doc_of():
            # 要讀的那一份只寫了上層、或上層與名稱寫在同一段：照原文的「<a> 的 <b>」找到那一份（框架討論紀錄第 24 輪，設計筆記 2.74）
            q = "照 amr_07 的 cam_driver 規格書"
            goal = f"{q}：WP_0815 收到 stop 會怎樣"
            fake = FakeChat(main=[task(goal, ["收到 stop 會怎樣"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="doc_lookup"),
                                     fill(params=[("doc", "amr_07", q), ("words", "WP_0815", "WP_0815")])])
            turn(f"{goal}？", fake)
            job = last_job()
            assert job["forms"] == 1 and not [b for b in job["blocked"] if "核對" in b["why"]], ("第一次就過", job["blocked"])
            doc = job["steps"][0]["params"]["doc"]
            assert doc == {"value": "amr_07/docs/cam_driver.md", "quote": q, "source": "contract", "given": "amr_07", "of": "amr_07 的 cam_driver"}, doc
            shown = fake.session_msgs(3)[-1]["content"]
            assert "系統照原文的「amr_07 的 cam_driver」找到要讀的那一份：doc「amr_07」→ amr_07/docs/cam_driver.md" in shown, shown[:600]
            assert "停下、不回報" in shown and "test_cam_driver" not in shown, ("照那一份搜到、沒有搜整個 amr_07", shown[:800])
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            specs = agent.domain_registry()["domains"]["repo_analysis"]["skills"]
            job = {"cwd": tmp, "sources": f"{q}；amr_08 的 lidar 規格書；amr_07 的 imu 規格書；amr_07 的 cam_driver 與 amr_07 的 imu；"
                                          "amr_07 底下的 cam_driver 規格書；WP_0815"}

            def doc_cell(value, quote):
                params, _, bad = sess._contract(job, specs["doc_lookup"], {"doc": {"quote": quote, "value": value},
                                                                           "words": {"quote": "WP_0815", "value": "WP_0815"}})
                return params.get("doc"), bad

            for value in ("amr_07", "amr_07 cam_driver 規格書", "amr_07 的 cam_driver 規格書", "amr_07的cam_driver規格書"):
                got, bad = doc_cell(value, q)
                assert not bad and got == {"value": "amr_07/docs/cam_driver.md", "quote": q, "source": "contract", "given": value,
                                           "of": "amr_07 的 cam_driver"}, ("只寫上層、兩個名稱寫在同一段：照原文找到那一份（檔名一樣的才算，測試規格不算）", value, got, bad)
            for value, quote, kept, why in (("amr_07/cam_driver 規格書", q, "amr_07/cam_driver", "已經寫成 <a>/<b>：照舊只留名稱，執行時照補路徑的做法找"),
                                            ("cam_driver", q, "cam_driver", "只寫 <b>：照舊"),
                                            ("amr_08", "amr_08 的 lidar 規格書", "amr_08", "好幾份：照舊用整個上層"),
                                            ("amr_07", "amr_07 的 imu 規格書", "amr_07", "找不到：照舊"),
                                            ("amr_07", "amr_07 的 cam_driver 與 amr_07 的 imu", "amr_07", "<a> 開頭的有好幾種：看不出是哪一個"),
                                            ("amr_07", "amr_07 底下的 cam_driver 規格書", "amr_07", "原文沒有「<a> 的 <b>」"),
                                            ("amr_07", "amr_07 的 cam_driver 說明", "amr_07", "抄的不在原文裡：不照它找（值本身在原文裡照舊收）")):
                got, bad = doc_cell(value, quote)
                assert not bad and got["value"] == kept and "of" not in got, (why, got, bad)
            for value, quote, why in (("amr_08 lidar 規格書", "amr_08 的 lidar 規格書", "好幾份：同一段兩個名稱照舊交回"),
                                      ("amr_07 imu 規格書", "amr_07 的 imu 規格書", "找不到：照舊交回"),
                                      ("amr_07/cam_driver_spec.md", q, "編的檔名：照舊交回")):
                got, bad = doc_cell(value, quote)
                assert bad == ["doc"] and got is None, (why, got, bad)
            params, problems, _ = sess._contract(job, specs["find_lines"], {"keyword": {"quote": "WP_0815", "value": "WP_0815"},
                                                                            "path": {"quote": q, "value": "amr_07"}})
            assert not problems and params["path"]["value"] == "amr_07" and "of" not in params["path"], ("有預設值的路徑（要搜的範圍）不在這一項", params, problems)
            assert composite.path_of("x 的 amr_07 的 cam_driver", "amr_07") == ("amr_07/cam_driver", "amr_07 的 cam_driver"), "「x 的 <a> 的 <b>」也找得到"

        def t_on_disk():
            # 要讀的那一份與它的行號：工作目錄裡找得到就不照原文核對，出處寫 disk（提案 C，框架討論紀錄第一百二十三次，設計筆記 2.320）；
            # 最後幾行、要搜的範圍、找不到的、工作目錄外與工作目錄本身照舊照原文核對；超過檔案的行數由腳本說
            goal = "看 pkg 裡 beta 的定義"
            fake = FakeChat(main=[task(goal, ["beta 回傳什麼"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="view_file"),
                                     fill(params=[("path", "pkg/mod.py", "前一次交辦看過的路徑"), ("from", "5", "第 9 行")])])
            turn("pkg 裡 beta 回傳什麼？", fake)
            job = last_job()
            assert job["forms"] == 1 and not [b for b in job["blocked"] if "核對" in b["why"]], ("檔案在、行號在檔案裡：第一次就過", job["blocked"])
            got = {k: {x: v[x] for x in ("value", "quote", "source")} for k, v in job["steps"][0]["params"].items()}
            assert got == {"path": {"value": "pkg/mod.py", "quote": "前一次交辦看過的路徑", "source": "disk"},
                           "from": {"value": "5", "quote": "第 9 行", "source": "disk"}}, got
            shown = fake.session_msgs(3)[-1]["content"]
            assert "def beta" in shown and "def alpha" not in shown, ("從第 5 行看", shown[:600])
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            specs = agent.domain_registry()["domains"]["repo_analysis"]["skills"]
            job = {"cwd": tmp, "sources": "看 pkg/gone.py 第 9 行；WP_0815"}

            def form(skill, cells):
                return sess._contract(job, specs[skill], {k: {"quote": q, "value": v} for k, (v, q) in cells.items()})

            for skill, cells in (("view_file", {"path": ("pkg/mod.py", "沒有的一段"), "around": ("6", "")}),
                                 ("view_file", {"path": (os.path.join(tmp, "pkg", "mod.py"), ""), "from": ("5000", "x")}),
                                 ("code_ast_reader", {"path": ("pkg/use.py", "沒有的一段")}),
                                 ("node_params", {"node": ("pkg", "沒有的一段")}),
                                 ("doc_lookup", {"doc": ("amr_07/docs/cam_driver.md", "沒有的一段"), "words": ("WP_0815", "WP_0815")})):
                params, problems, _ = form(skill, cells)
                assert not problems and all(params[k]["source"] == "disk" for k in cells if k != "words"), (skill, cells, params, problems)
            for skill, cells, want, why in (
                    ("view_file", {"path": ("pkg/mod.py", "x"), "tail": ("3", "x")}, ["tail"], "最後幾行照舊要原文"),
                    ("view_file", {"path": ("pkg/gone.py", "pkg/gone.py"), "from": ("2", "第 9 行")}, ["from"], "檔案還找不到：行號照舊要原文"),
                    ("view_file", {"path": ("pkg/mod.py", "x"), "from": ("0", "x")}, ["from"], "範圍外的行號照舊交回"),
                    ("view_file", {"path": ("pkg/nothere.py", "x")}, ["path"], "找不到的檔案照舊要原文"),
                    ("view_file", {"path": (sys.executable, "x")}, ["path"], "工作目錄外照舊要原文"),
                    ("view_file", {"path": (".", "x")}, ["path"], "工作目錄本身不是一份"),
                    ("find_lines", {"keyword": ("WP_0815", "WP_0815"), "path": ("amr_07", "x")}, ["path"], "要搜的範圍照舊要原文（寫錯只會安靜地回 0 筆）")):
                params, problems, bad = form(skill, cells)
                assert bad == want, (why, params, problems)
            text = open(os.path.join(tmp, "skills_system", "repo_analysis", "view_file.md"), encoding="utf-8").read()
            assert text.count('"line_of": "path"') == 2, "看檔案的 from、around 是 path 那個檔案的行號：規格改了就改這個測試"
            spec = dict(skill_spec.composite(text.replace('"line_of": "path"', '"line_of": "tail"', 1)), name="view_file", text=text)
            problems = composite.validate_skill(spec, os.path.join(tmp, "skills_system", "tools"),
                                                agent.domain_registry()["domains"]["repo_analysis"]["tools"])
            assert any("line_of" in x for x in problems), ("line_of 要寫沒有預設值的路徑參數", problems)

        def t_args_copied():
            # 照抄的寫法程式清掉（設計筆記 2.179）：拿掉「args:」之後整段剛好被一對引號包住的拆掉——單引號一律拆
            # （〈語法〉只用雙引號），雙引號在〈語法〉本來就有加雙引號的參數的工具（find_file "<名稱關鍵字>"、docker_runcmd "<command>"）不拆，那可能是一句要搜的話或指令；
            # 工具名稱後面接「()」也是照抄的名稱；結尾不成對的引號與逗號（「--running', 」）拿掉，只剩引號的是不用參數
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            assert sess._own_args("docker_ctl", "docker_ctl args: 'logs nav2_test'") == "logs nav2_test", "單引號包住整段：拆"
            assert sess._own_args("docker_runcmd", "docker_runcmd args: 'scratch_tools \"docker ps -a\"'") == 'scratch_tools "docker ps -a"', "裡面的雙引號照留"
            assert sess._own_args("find_file", 'find_file args: "a b"') == '"a b"', "要搜的一句話：不拆"
            assert sess._own_args("docker_runcmd", 'args: "ls /"') == '"ls /"', "指令本來就加雙引號：不拆"
            assert sess._own_args("find_file", 'args: "docker" .') == '"docker" .' and sess._own_args("find_file", "args: \"a\" 'b'") == "\"a\" 'b'", \
                "不是整段被一對引號包住：照舊"
            assert sess._own_args("docker_containers", "docker_containers()") == "" and \
                sess._own_args("docker_containers", "docker_containers() --running") == "--running", "工具名稱後面接括號"
            assert sess._own_args("docker_containers", "--running', ") == "--running" and sess._own_args("docker_containers", "'''" + ", ") == "", \
                "結尾不成對的引號與逗號"
            assert sess._own_args("find_file", "\"it's\" pkg") == "\"it's\" pkg" and sess._own_args("find_file", '"a, b"') == '"a, b"', "引號裡的、成對的照舊"

        def t_form_tool():
            # 工具的表單（args）：用還是工具的 find_file（search_text 換成技能檔，標準框架第 2 步；〈語法〉一樣是加雙引號的第一個參數）
            fake = FakeChat(main=[task("找 pkg 裡的 mod 在哪", ["在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_file"),
                                     fill(args='{"<名稱關鍵字>": "mod", "[路徑]": "pkg"}'), fill(args='"<名稱關鍵字>" pkg'),
                                     ds("skill", skill="find_file"), fill(args='"m[o]d*" pkg')])
            turn("pkg 裡的 mod 在哪？", fake)
            calls = [c for c in fake.calls if c["role"] == "session"]
            form = fake.session_msgs(2)[-1]["content"]
            assert form.startswith("【參數表單】find_file（工具）") and "不是 JSON" in form, form[:300]
            fix = fake.session_msgs(3)[-1]["content"]
            assert "args 沒有通過核對" in fix and "args 寫成了 JSON" in fix and "`\"<名稱關鍵字>\" [路徑] [--type f|d] [--all-dirs]`" in fix, fix[:400]
            assert set(calls[3]["format"]["properties"]) == {"thought", "args"}, "重填：一樣只有 args"
            failed = fake.session_msgs(4)[-1]["content"]
            assert "重填之後還是沒有通過核對" in failed and "照抄了寫法裡的 <名稱關鍵字>" in failed, failed[:300]
            assert "state" in calls[4]["format"]["properties"], "重填還是沒過：回到每一輪的決定"
            job = last_job()
            assert [(s["skill"], s["args"]) for s in job["steps"]] == [("find_file", '"m[o]d*" pkg')], job["steps"]
            assert [b["why"] for b in job["blocked"]][:2] == ["find_file 的 args 寫法不對", "find_file 的 args 重填之後還是寫法不對"], job["blocked"]
            assert job["forms"] == 3 and job["turns"] == 4, (job["forms"], job["turns"])
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            assert sess._args_problem("find_file", '"[A-Z]*_ERR" pkg --type f') == "", "中括號的搜尋字不是佔位符"
            assert sess._args_problem("find_file", '["mod", "pkg"]') and sess._args_problem("find_file", "<名稱關鍵字> pkg"), "陣列、照抄佔位符"
            assert "[]" in sess._args_problem("find_file", '"mod" pkg [] []'), "可以不寫的部分填成「[]」：沒有換成值"
            assert sess._args_problem("find_file", '"[]" pkg') == "" and sess._args_problem("find_file", '"a[]" pkg --type f') == "", "引號裡的「[]」照搜"
            # 可以不寫的部分不要用 "" 佔位；api_query 每一行最多一個可以不寫的位置（以前 `[服務] [查法或路徑] [對象]`：寫成 rmf "" "" …、停不下來，
            # Ollama 中止；框架討論紀錄第 2 節〈Ollama 中止與本機、容器分不清（定案）〉），而且三行都列得出來
            assert '""' not in domain_session._s("form_tool", skill="x", syntax="y") and "args 留空" in form, form[:400]
            # 工具名稱與腳本路徑不寫進 args：程式會拿掉照抄的名稱，但這一句讓模型少抄（s12 拿掉之後維運照抄 6 → 39 次，
            # `<工具> args: '<整段參數>'` 讓一次連錯到步數用完；設計筆記 2.152）
            assert "不含工具名稱與腳本路徑" in form, form[:400]
            # 照抄了表單欄位的名稱「args:」：取最後一個後面的部分；引號裡的是要搜的字（框架討論紀錄第 2 節〈工具表單寫不出很短的 args（定案）〉）
            assert sess._own_args("docker_containers", 'docker_containers args: ""') == ""
            assert sess._own_args("docker_containers", "docker_containers() [args: ]") == "" and sess._own_args("docker_images", "args: ()") == "", \
                "拿掉 args: 之後只剩括號與引號：不用參數（待辦 #53）"
            assert sess._own_args("list_dir", "args: ..") == ".." and sess._own_args("find_file", "args: * /") == "* /", "路徑的標點照舊"
            assert sess._own_args("api_query", 'api_query rmf robots args: "rmf robots"') == "rmf robots", "包住整段的引號拆掉（t_args_copied）"
            assert sess._own_args("list_dir", "list_dir args: .") == "." and sess._own_args("list_dir", "args：pkg") == "pkg"
            assert sess._own_args("find_file", '"args:" launch') == '"args:" launch', "引號裡的照搜"
            assert sess._own_args("find_file", "find_file mod pkg") == "mod pkg"
            # 欄位名稱寫成等號（s11：「docker_containers args=""」，args= 被當成容器的名稱）：跟冒號一樣（設計筆記 2.152）
            assert sess._own_args("docker_containers", 'docker_containers args=""') == "" and \
                sess._own_args("docker_containers", "args= --running") == "--running", "照抄的 args= 跟 args: 一樣拿掉"
            assert sess._own_args("find_file", '"args=" pkg') == '"args=" pkg', "引號裡的 args= 照搜"
            rows = sess._syntax_args("api_query")
            assert len(rows) <= domain_session.DOMAIN_SYNTAX_LINES, rows
            assert all(len(re.findall(r"\[(?!-)[^\]]*\]", r.split(" [--")[0])) <= 1 for r in rows), rows

        def t_repeat_abort():
            # 模型的服務因為一直重複同一段中止（Ollama 的 token repeat limit）：重試的提醒寫明原因——工具的表單再提醒不要用 "" 佔位，每一輪的決定
            # 只寫不要一直重複；其他的錯照舊寫「不是表單的 JSON」；中止記在 calls.jsonl
            def abort(_messages):
                raise RuntimeError("prediction aborted, token repeat limit reached (status code: 500)")

            def down(_messages):
                raise RuntimeError("unexpected end of stream")

            fake = FakeChat(main=[task("找 alpha", ["alpha 定義在哪"]), say("好")],
                            session=[abort, ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_file"), abort,
                                     fill(args="mod pkg"), ds("skill", skill="list_dir"), down, fill(args="pkg"),
                                     ds("skill", skill="find_file"), abort, abort, ds("skill", skill="result_list"), fill(args="")])
            turn("alpha 定義在哪？", fake)
            msgs = [c["messages"] for c in fake.calls if c["role"] == "session"]
            note = msgs[1][-1]["content"]
            assert "一直重複同一段字" in note and "不要用" not in note and msgs[1][-2] == {"role": "assistant", "content": ""}, msgs[1][-2:]
            note = msgs[4][-1]["content"]
            assert "args 一直重複同一段字" in note and "args 留空" in note and '""' not in note and "不是" not in note, note
            assert "不是表單的 JSON" in msgs[7][-1]["content"], ("別的錯照舊", msgs[7][-1]["content"])
            job = last_job()
            assert [(s["skill"], s["args"]) for s in job["steps"]][:3] == [("find_file", "mod pkg"), ("list_dir", "pkg"), ("result_list", "")], job["steps"]
            # 表單兩次都沒填成：交回一則說明、回到選技能（不算一步），領域 session 沒有結束
            assert job["status"] == "done" and "find_file 的參數表單兩次都沒有填成" in [b["why"] for b in job["blocked"]], (job["status"], job["blocked"])
            back, calls = msgs[11][-1]["content"], [c for c in fake.calls if c["role"] == "session"]
            assert "兩次都沒有填成" in back and msgs[11][-2] == {"role": "assistant", "content": ""}, msgs[11][-2:]
            assert "state" in calls[11]["format"]["properties"], "下一輪是選技能的決定"
            with open(os.path.join(tmp, "logs", "domain_jobs", job["id"], "calls.jsonl"), encoding="utf-8") as f:
                errors = [json.loads(x).get("error") or "" for x in f]
            assert sum("token repeat limit" in e for e in errors) == 4 and sum("unexpected end" in e for e in errors) == 1, errors

        def t_totals():
            def report(messages):
                text = "\n".join(m["content"] for m in messages if m["role"] == "user")
                rid = re.findall(r"【程式照收據算的彙整】（存檔 #(\d+)", text)[-1]
                return ds("report", answers=[(1, "answered", "呼叫總共 2 次：pkg/mod.py 1 次、pkg/use.py 1 次", [f"#{rid}"])], reply="數好了")
            fake = FakeChat(main=[task("數 pkg 裡的 alpha 呼叫幾次", ["pkg 裡的 alpha 在哪些檔案呼叫、各幾次、總共幾次？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                                     fill(params=[("name", "alpha", "alpha"), ("path", "pkg", "pkg")]), report])
            turn("pkg 裡的 alpha 在哪些檔案呼叫、各幾次、總共幾次？", fake)
            shown = fake.session_msgs(3)[-1]["content"]
            for want in ("【程式照收據算的彙整】（存檔 #", "## 名稱的每一處（code_ast_reader）", "- 定義（1）：\n    - pkg/mod.py:1　def alpha",
                         "- 呼叫：總共 2 次（2 個檔案）：\n    - pkg/mod.py：1 次\n    - pkg/use.py：1 次", "- import：總共 1 處（1 個檔案）",
                         "- 定義以外的每一種加起來：總共 3 處（2 個檔案）"):
                assert want in shown, (want, shown[:1500])
            assert shown.index("【程式照收據算的彙整】") < shown.index("— 名稱的每一處：code_ast_reader"), "彙整接在技能的狀態後面、各節點的結果前面"
            rid = int(re.search(r"【程式照收據算的彙整】（存檔 #(\d+)", shown).group(1))
            job = last_job()
            assert job["steps"][0]["result_ids"][0] == rid and len(job["steps"][0]["result_ids"]) >= 3, job["steps"][0]["result_ids"]
            assert job["status"] == "done" and not job["blocked"], ("總數照彙整寫、出處是彙整的 #編號：核對過", job["blocked"])
            with open(agent.result_file_path(rid), encoding="utf-8") as f:
                assert "[PASS] py_usage 的彙整" in f.read(), "彙整存成 #編號"
            fake = FakeChat(main=[task("數 . 底下名稱符合 *.cpp 的檔案，不含 left", ["有幾個"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="count_in_scope"),
                                     fill(params=[("files", "*.cpp", "*.cpp"), ("exclude", "left", "left")])])
            turn("數 . 底下名稱符合 *.cpp 的檔案有幾個，不含 left 目錄", fake)
            shown = fake.session_msgs(3)[-1]["content"]
            head = shown.split("\n— ")[0]
            assert "- 名稱符合「*.cpp」的檔案：總共 2 個（從 . 開始找）；不含 left 裡的 1 個：" in head, shown[:1500]
            assert "right/sub/b.cpp" in head and "left/sub/a.cpp" not in head, ("扣掉的不列", head)
            # 搜的字只出現在較長名稱裡的行（第 59 輪與（續））：彙整先寫只算整個名稱是幾筆、再寫另外幾筆是這種、加起來幾筆（總數照舊）
            fake = FakeChat(main=[task("數 pkg 裡有幾行提到 alph", ["有幾行"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="count_in_scope"),
                                     fill(params=[("keyword", "alph", "alph"), ("path", "pkg", "pkg")])])
            turn("數 pkg 裡有幾行提到 alph", fake)
            head = fake.session_msgs(3)[-1]["content"].split("\n— ")[0]
            assert "- 只算整個名稱是 0 筆；另外 4 筆的「alph」只出現在較長的名稱裡（alpha 4 行）；加起來總共 4 筆（2 個檔案；一行算一筆）：" in head, head[:1500]
            assert "    - pkg/mod.py：只算整個名稱 0 筆；另外 2 筆只在較長的名稱裡，加起來 2 筆" in head, head[:1500]

        def t_totals_sources():
            # 出處寫有骨架的技能的彙整 #N（框架討論紀錄第 61 輪）：彙整只有數量，每一處的原文在同一步的其他結果——核對連同那幾份一起看，
            # 名稱在節點的結果裡就不交回；那一步的結果裡都沒有的照舊交回；不是彙整的 #編號只看那一份
            def report(messages):
                text = "\n".join(m["content"] for m in messages if m["role"] == "user")
                rid = re.findall(r"【程式照收據算的彙整】（存檔 #(\d+)", text)[-1]
                return ds("report", answers=[(1, "answered", "pkg/use.py 用 from pkg.mod import alpha 匯入", [f"#{rid}"])], reply="找到了")
            q = "pkg 裡的 alpha 在哪個檔案匯入、怎麼匯入的？"
            fake = FakeChat(main=[task("找 pkg 裡的 alpha 在哪裡匯入", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                                     fill(params=[("name", "alpha", "alpha"), ("path", "pkg", "pkg")]), report])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and not job["problems"] and not job["nudged"], \
                ("出處寫彙整、名稱在同一步的節點結果裡：不交回", job["status"], job["problems"])
            st = next(s for s in job["steps"] if s["kind"] == "composite")
            rid = st["totals"]
            assert rid == st["result_ids"][0] and len(st["result_ids"]) >= 3, ("那一步記下哪一份是彙整", st["result_ids"], rid)
            assert "pkg.mod" not in answers.read(agent.result_file_path(rid)), "彙整只有數量"
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            archives = sess._archives(job)
            source = "\n".join(answers.read(p) for _, p in archives)

            def problems(text, ref):
                return answers.answer_problems(job["items"], [{"item": 1, "status": "answered", "text": text, "refs": [ref]}],
                                               lambda r, t="", rs=(): sess._cited(job, r, archives, t, rs), sess._allowed(job), source)
            assert not problems("pkg/use.py 用 from pkg.mod import alpha 匯入", f"#{rid}"), "同一步的節點結果裡有"
            assert problems("pkg/use.py 用 from pkg.core import alpha 匯入", f"#{rid}"), "那一步的結果裡都沒有的照舊交回"
            node = next((r for r in st["result_ids"][1:] if "pkg.mod" not in answers.read(agent.result_file_path(r))), None)
            assert node is not None and problems("pkg/use.py 用 from pkg.mod import alpha 匯入", f"#{node}"), ("不是彙整的 #編號只看那一份", node)

        def t_composite_switch():
            q = "cpp 底下的 delta 定義在哪？"
            fake = FakeChat(main=[task("找 cpp 底下的 delta 定義在哪", ["定義在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                                     fill(params=[("name", "delta", "delta"), ("path", "cpp", "cpp")])])
            turn(q, fake)
            st = last_job()["steps"][0]
            assert st["composite"]["skill"] == "cpp_symbol" and st["composite"]["switched"], st["composite"]
            shown = fake.session_msgs(3)[-1]["content"]
            assert "py_usage 換成 cpp_symbol" in shown and "node.cpp" in shown, shown[:600]

        def t_composite_need_and_empty():
            q = "sub 裡的 alpha 在哪？找不到的 zeta 呢？"
            fake = FakeChat(main=[task("找 sub 裡的 alpha，與 zeta", ["alpha 在哪", "找不到的 zeta 呢"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]),
                                     ds("skill", skill="cpp_symbol"), fill(params=[("names", "alpha", "alpha"), ("path", "sub", "sub")]),
                                     ds("skill", skill="cpp_symbol"), fill(params=[("names", "zeta", "zeta")])])
            turn(q, fake)
            steps = last_job()["steps"]
            assert steps[0]["status"] == "need" and not steps[0]["result_ids"], steps[0]
            need = fake.session_msgs(3)[-1]["content"]
            assert "有好幾個" in need and "left/sub" in need and "right/sub" in need, need[:400]
            assert steps[1]["status"] == "done" and steps[1]["result_ids"], "0 筆照實交回：跑完、附結果"
            empty = fake.session_msgs(5)[-1]["content"]
            assert "技能的狀態：跑完" in empty and "範圍外提到這些名稱的 C++ 檔" in empty, empty[:500]

        def t_composite_no_fix():
            # 參數錯不交給修正的模型（第一百二十四次之六，使用者選 B）：以前照骨架交給低階、參數錯（args）就叫第 1 級修正的模型——它看不到使用者的原話，
            # 曾經把對不到的「S3」換成「還沒做完的工作包」、程式照收，回答成別的工作包的進度（錨點 RMF-Q2-25；直接重現 10 次換了 2 次）；
            # 現在錯誤原文（含程式列的現在有的名字）照實交回領域 session，由看得到原話的 AI 決定，不多叫一次 AI
            real = agent._exec_script
            said = "[ERROR] 「pkg/use.py」對不到（測試）：現在有的是 pkg/mod.py、pkg/__init__.py。下一步：照上面的名字再查一次；不知道是哪一個就問使用者。"

            def fake_exec(script_name, script_path, clean_args, extra_env=None):
                if script_name != "cat_cmd.py":
                    return real(script_name, script_path, clean_args, extra_env=extra_env)
                agent.last_receipt = {"version": 1, "tool": "cat", "cwd": agent.current_cwd, "status": "error", "error_kind": "args",
                                      "counts": [], "items": [], "truncated": False}
                return said
            agent._exec_script = fake_exec
            try:
                fake = FakeChat(main=[task("看 pkg/use.py 寫了什麼", ["寫了什麼"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="view_file"),
                                         fill(params=[("path", "pkg/use.py", "pkg/use.py")])])
                turn("pkg/use.py 寫了什麼？", fake)
            finally:
                agent._exec_script = real
            assert not [c for c in fake.calls if c["role"] == "fix"], "參數錯不叫修正的模型"
            comp = [s for s in last_job()["steps"] if s["kind"] == "composite"]
            assert len(comp) == 1 and comp[0]["status"] == "stopped", comp
            shown = fake.session_msgs(3)[-1]["content"]
            assert "對不到" in shown and "pkg/mod.py、pkg/__init__.py" in shown and "沒有修正" not in shown, shown[:800]

        # ------------------------------------------------------------ 狀態與上限
        def t_states_limits():
            fake = FakeChat(main=[task("找 alpha", ["找 alpha"]), say("好")],
                            session=["RAW:不是 JSON", ds("skill", skill="search_text"), ds("domains", domains=["repo_analysis"]),
                                     ds("domains", domains=["repo_analysis"]), ds("domains", domains=["repo_analysis"]),
                                     ds("domains", domains=["repo_analysis"])])
            turn("找 alpha", fake)
            job = last_job()
            whys = [b["why"] for b in job["blocked"]]
            assert "還沒選領域" in whys and "重選領域超過上限" in whys, whys
            assert len(job["picks"]) == 3, "第一次加上再選 2 次"
            saved = domain_session.DOMAIN_STEPS_MAX
            domain_session.DOMAIN_STEPS_MAX = 2
            try:
                fake = FakeChat(main=[task("找 alpha 與 beta", ["找 alpha 與 beta"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_file"), fill(args="alpha"),
                                         ds("skill", skill="find_file"), fill(args="beta"), ds("skill", skill="find_file"), fill(args="gamma")])
                turn("找 alpha 與 beta", fake)
            finally:
                domain_session.DOMAIN_STEPS_MAX = saved
            job = last_job()
            assert job["status"] == "stopped" and len(job["steps"]) == 2, (job["status"], len(job["steps"]))

        def t_cap_report():
            # 第 19 步的 (A)：技能或輪數用到上限、還沒回報過 → 程式交回一則請它照做到的回報（這一輪 schema 的 state 只有 report）、回報照舊核對、
            # 帶回主 session（狀態照舊是 stopped）；沒過核對的標出來、不再交回；回覆不能用的照做到的收尾；回報過的照最後一次回報（t_gap_questions）
            def cite(text, ref=None):
                def make(msgs):
                    rid = re.findall(r"存檔 #(\d+)", "\n".join(str(m.get("content") or "") for m in msgs))[-1]
                    return ds("report", answers=[(1, "answered", text, [ref or f"#{rid}"])], reply="照做到的")
                return make
            saved = domain_session.DOMAIN_STEPS_MAX
            domain_session.DOMAIN_STEPS_MAX = 2
            try:
                fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_file"), fill(args="beta"),
                                         ds("skill", skill="search_text"), st_fill("alpha", "pkg"), cite("alpha 定義在 pkg/mod.py")])
                turn("pkg 裡的 alpha 定義在哪？", fake)
                job = last_job()
                assert job["status"] == "stopped" and len(job["steps"]) == 2, (job["status"], len(job["steps"]))
                assert job["answers"] and job["answers"][0]["text"] == "alpha 定義在 pkg/mod.py" and not job["problems"], (job["answers"], job["problems"])
                assert "技能用了 2 次（上限），照做到的回報" in job["result"]["note"], job["result"]["note"]
                last_call = [c for c in fake.calls if c["role"] == "session"][-1]
                assert last_call["format"]["properties"]["state"]["enum"] == ["report"], "這一輪只能回報"
                asked = last_call["messages"][-1]["content"]
                assert "技能用了 2 次（上限）" in asked and "不能再用技能" in asked, asked[:300]
                assert any(b["why"] == "技能用了 2 次（上限）：請它照做到的回報一次" for b in job["blocked"]), job["blocked"]
                main_seen = "\n".join(str(m.get("content") or "") for m in [c for c in fake.calls if c["role"] == "main"][-1]["messages"])
                assert "alpha 定義在 pkg/mod.py" in main_seen and "照做到的回報" in main_seen, "回報帶回主 session"
                # 回報沒過核對（出處對不到）：標出來帶回、不再交回
                fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_file"), fill(args="beta"),
                                         ds("skill", skill="search_text"), st_fill("alpha", "pkg"), cite("alpha 定義在 pkg/mod.py", "#999"),
                                         ds("report", answers=[(1, "answered", "不該再被問", [])])])
                turn("pkg 裡的 alpha 定義在哪？", fake)
                job = last_job()
                assert job["status"] == "stopped" and job["problems"].get("1"), job["problems"]
                assert len(fake.q["session"]) == 1, "沒過核對也不再交回修"
                assert "⚠️ 沒有通過核對" in job["result"]["report"], job["result"]["report"][-400:]
                # 回覆不是 JSON（兩次）：照做到的收尾
                fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_file"), fill(args="beta"),
                                         ds("skill", skill="search_text"), st_fill("alpha", "pkg"), "RAW:不是 JSON", "RAW:還是不是 JSON"])
                turn("pkg 裡的 alpha 定義在哪？", fake)
                job = last_job()
                assert job["status"] == "stopped" and not job["answers"] and "照做到的收尾" in job["result"]["note"], (job["answers"], job["result"]["note"])
            finally:
                domain_session.DOMAIN_STEPS_MAX = saved
            # 輪數用到上限也一樣
            saved = domain_session.DOMAIN_TURNS_MAX
            domain_session.DOMAIN_TURNS_MAX = 2
            try:
                fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha", "pkg"),
                                         cite("alpha 定義在 pkg/mod.py")])
                turn("pkg 裡的 alpha 定義在哪？", fake)
            finally:
                domain_session.DOMAIN_TURNS_MAX = saved
            job = last_job()
            assert job["status"] == "stopped" and job["answers"] and "回了 2 輪還沒有回報（上限），照做到的回報" in job["result"]["note"], job["result"]["note"]

        def t_model_limits():
            # 硬限制第二輪（agent_core/verification/limits.py）：e4b 收到「好幾個檔案裡的數量」→ 這一回合第一次動手（主 session 的工具或交辦）之前先問使用者
            # （（H1），框架討論紀錄第 2 節〈硬限制第二輪（續，定案）〉）：回「否」那個動作與之後的工具、交辦都不執行、照實說；回「是」執行那個動作、
            # 同一回合不再問；Web 按「同意執行」之後才執行的工具也一樣先問；26b 照舊；e4b 用完技能的上限 → 不請它照做到的回報、主 session 收到
            # 做不完的說明、同一回合再交辦擋下；評測的紀錄另記 limit_asks
            from agent_core.verification import limits
            q = "pkg 裡哪些檔案呼叫了 alpha？各幾次、總共幾次？"
            assert limits.multi_file_count(q) and limits.multi_file_count("test/ 底下有幾個測試檔？")
            for t in ("容器裡有幾個 node？", "總共有幾個 topic？", "alpha 定義在哪個檔案的第幾行？", "這份數據裡發生了什麼？各在第幾秒？"):
                assert not limits.multi_file_count(t), t
            assert limits.applies("gemma4:e4b", "multi_file_count") and limits.applies("gemma4:e4b", "cap_ask") and not limits.applies("gemma4:26b", "cap_ask")
            ls = {"thought": "自己數", "reply": "", "action": {"command": "scripts/ls_cmd.py", "args": "pkg"}}
            saved = agent.model
            try:
                agent.model = "gemma4:e4b"
                # 第一個動作是交辦：不開領域 session，先問
                fake = FakeChat(main=[task("數 pkg 裡呼叫 alpha 的次數", [q]), task("再數一次", [q]), say("這類問題我常算錯，請指定一個檔案。")])
                events, waiting = turn(q, fake)
                assert waiting and agent.domain_pending and agent.domain_pending["kind"] == "limit", agent.domain_pending
                assert not [c for c in fake.calls if c["role"] == "session"], "沒有開領域 session"
                assert "常算錯" in agent.domain_ask_text() and "gemma4:e4b" in agent.domain_ask_text()
                assert any(e["channel"] == "domain_ask" and e["kind"] == "limit" and e["candidates"] == ["是", "否"] for e in events), \
                    ("Web 一樣有是／否的按鈕", [e for e in events if e["channel"] == "domain_ask"])
                events2 = []
                flows.answer_domain_turn("否", events2)
                shown = tools_of(events2)
                assert not agent.domain_pending and agent._domain_turn["limit_stop"] == "declined"
                assert any("使用者沒有要照樣查" in t for t in shown) and any("已經說不照樣查，這個動作沒有執行" in t for t in shown), shown
                assert not [c for c in fake.calls if c["role"] == "session"] and not agent._domain_turn["tasks"], "交辦沒有收下、也沒有開"
                # 第一個動作是主 session 自己的工具（不交辦、自己數）：一樣先問、工具沒有執行；回「否」之後再用工具也不執行
                fake = FakeChat(main=[ls, dict(ls), say("這類問題我常算錯，請指定一個檔案。")])
                events, waiting = turn(q, fake)
                assert waiting and agent.domain_pending["kind"] == "limit" and agent.domain_pending["parsed"]["action"]["command"] == "scripts/ls_cmd.py"
                assert not any("mod.py" in t for t in tools_of(events)), "工具沒有執行"
                events2 = []
                flows.answer_domain_turn("否", events2)
                shown = tools_of(events2)
                assert not any("mod.py" in t for t in shown) and any("已經說不照樣查，這個動作沒有執行" in t for t in shown), shown
                # 回「是」：執行停下來的那個工具；同一回合再交辦不再問、照常開領域 session
                fake = FakeChat(main=[ls, task("數 pkg 裡呼叫 alpha 的次數", [q]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
                events, waiting = turn(q, fake)
                assert waiting and agent.domain_pending["kind"] == "limit"
                events2 = []
                flows.answer_domain_turn("是", events2)
                assert any("mod.py" in t for t in tools_of(events2)), ("回是：執行那個工具", tools_of(events2))
                assert not agent.domain_pending and agent._domain_turn["limit_ok"] and [c for c in fake.calls if c["role"] == "session"], "同一回合不再問"
                assert last_job()["status"] == "done"
                # Web：按「同意執行」之後才執行的工具也一樣先問；回「否」不執行
                mk = {"thought": "建目錄", "reply": "", "action": {"command": "scripts/file_ops_cmd.py", "args": "mkdir limit_dir"}}
                fake = FakeChat(main=[mk, say("好")])
                events, waiting = turn(q, fake)
                assert waiting and flows.pending["mode"] == "guard", flows.pending.get("mode")
                events2 = []
                assert flows.apply_decision("y", events2) == "await" and agent.domain_pending["kind"] == "limit", agent.domain_pending
                assert any(e["channel"] == "domain_ask" and e["kind"] == "limit" for e in events2)
                flows.answer_domain_turn("否", [])
                assert not agent.domain_pending and not os.path.exists(os.path.join(agent.current_cwd, "limit_dir")), "回否：沒有執行"
                # 評測的紀錄：這個問題另記、不算確認關卡
                fake = FakeChat(main=[task("數 pkg 裡呼叫 alpha 的次數", [q]), say("好")])
                turn(q, fake)
                rec = {"guards": 0}
                domain_calls.settle(agent, None, "", rec, guard="deny")
                assert rec["guards"] == 0 and len(rec["limit_asks"]) == 1 and not agent.domain_pending, rec
                # 用完技能的上限：不請它照做到的回報，主 session 收到做不完的說明，同一回合再交辦擋下
                steps = domain_session.DOMAIN_STEPS_MAX
                domain_session.DOMAIN_STEPS_MAX = 1
                try:
                    fake = FakeChat(main=[task("找 alpha", ["alpha 在哪？"]), task("再找 alpha", ["alpha 在哪？"]), say("做不完")],
                                    session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha")])
                    events, _ = turn("alpha 在哪？", fake)
                finally:
                    domain_session.DOMAIN_STEPS_MAX = steps
                job = last_job()
                assert job["status"] == "stopped" and job.get("limit") == "cap_ask" and not job["answers"], (job["status"], job.get("limit"))
                assert not any("請它照做到的回報一次" in b["why"] for b in job["blocked"]), "不請它照做到的回報"
                shown = tools_of(events)
                assert any("超出這個模型一次做得完的範圍" in t for t in shown) and any("沒有再交辦" in t for t in shown), shown
                assert agent._domain_turn["limit_stop"] == "too_big" and len(agent._domain_turn["tasks"]) == 1
                # 26b：主 session 的工具與交辦都不問
                agent.model = "gemma4:26b"
                fake = FakeChat(main=[ls, task("數 pkg 裡呼叫 alpha 的次數", [q]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
                events, waiting = turn(q, fake)
                assert not agent.domain_pending and any("mod.py" in t for t in tools_of(events)), "26b 沒有這條限制"
                assert [c for c in fake.calls if c["role"] == "session"]
            finally:
                agent.model = saved

        def t_domain_unreachable():
            # 第 15 步第 1 條：領域的工具回連不到正在跑的系統 → 那個領域這一次交辦拿掉、交回重選；再選它擋下、schema 的選項也拿掉；
            # 程式要的重選不算在上限裡；同一個工具回別的錯誤照舊；程式認的字跟 Docker 工具寫的一樣
            from agent_core.common.config import DOMAIN_UNREACHABLE_MARKS
            with open(os.path.join(PROJECT, "skills_system", "scripts", "_docker_common.py"), encoding="utf-8") as f:
                assert DOMAIN_UNREACHABLE_MARKS[0] in f.read(), "程式認的字要跟 Docker 工具寫的一樣"
            saved = os.environ.get("DOCKER_HOST")
            os.environ["DOCKER_HOST"] = "tcp://127.0.0.1:9"      # 沒有 daemon：工具自己回連不到（碰不到真的容器）
            try:
                fake = FakeChat(main=[task("找 alpha", ["找 alpha"]), say("好")],
                                session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_containers"), fill(args=""),
                                         ds("domains", domains=["robotics_infra"]), ds("domains", domains=["repo_analysis"]),
                                         ds("domains", domains=["repo_analysis"]), ds("domains", domains=["repo_analysis"]),
                                         ds("domains", domains=["repo_analysis"])])
                turn("找 alpha", fake)
                job = last_job()
                fake2 = FakeChat(main=[task("列出容器", ["列出容器"]), say("好")],
                                 session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_containers"), fill(args="web cam")])
                turn("列出容器", fake2)
                job2 = last_job()
            finally:
                if saved is None:
                    os.environ.pop("DOCKER_HOST", None)
                else:
                    os.environ["DOCKER_HOST"] = saved
            first = job["steps"][0]
            assert first["status"] == "ERROR" and DOMAIN_UNREACHABLE_MARKS[0] in first["head"], first
            assert list(job["unreachable"]) == ["robotics_infra"] and job["unreachable"]["robotics_infra"]["tool"] == "docker_containers", job["unreachable"]
            whys = [b["why"] for b in job["blocked"]]
            assert "robotics_infra 連不到，交回重選" in whys and "選了連不到的領域" in whys and "重選領域超過上限" in whys, whys
            assert [p["domains"] for p in job["picks"]] == [["robotics_infra"]] + [["repo_analysis"]] * 3, ("第一次、程式要的重選、再選 2 次", job["picks"])
            told = [m["content"] for m in job["messages"] if m["role"] == "user" and "現在連不到" in m["content"]]
            assert told and "repo_analysis" in told[0] and "robotics_infra" not in told[0].split("從這些選：")[1], told
            enums = [c["format"]["properties"]["domains"]["items"]["enum"] for c in fake.calls
                     if c["role"] == "session" and "state" in (c["format"] or {}).get("properties", {})]
            assert "robotics_infra" in enums[0] and enums[2:] and all("robotics_infra" not in e for e in enums[2:]), enums
            assert not job2["unreachable"] and [p["domains"] for p in job2["picks"]] == [["robotics_infra"]], (job2["unreachable"], job2["picks"])

        # ------------------------------------------------------------ 確認關卡
        def t_guard():
            fake = FakeChat(main=[task("重新啟動 cam_driver 容器", ["重新啟動 cam_driver"]), say("沒有重新啟動。")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("report", answers=[(1, "not_found", "使用者沒有同意重新啟動", [])], reply="沒有做")])
            events, waiting = turn("重新啟動 cam_driver", fake)
            assert waiting and agent.domain_pending and agent.domain_pending["kind"] == "guard", "停在確認關卡"
            assert any(e["channel"] == "domain_ask" and e["kind"] == "guard" and e["candidates"] == ["是", "否"] for e in events), "Web 的按鈕照事件的選項"
            events2 = []
            flows.answer_domain_turn("否", events2)
            job = last_job()
            assert job["steps"][0]["status"] == "DENIED" and job["asked"][0]["approve"] is False, job["steps"]
            assert job["status"] == "done" and not agent.domain_pending
            assert "使用者回答「否」之後" in tools_of(events2)[0], tools_of(events2)[0][:200]

        def t_composite_guard():
            # 骨架裡會改東西的一步（第一百一十八次，標準框架第 1 步）：以前整個技能當成失敗；現在停在確認關卡、轉問人，
            # 同意從那一步接著跑（前面跑過的不重跑），拒絕的那一步記成沒有成功、技能的狀態照實寫
            real = agent.guard_check

            def guard(parsed):
                a = parsed.get("action") or {}
                if "code_ast_reader" in str(a.get("command")) and "use.py" in str(a.get("args")):
                    return {"skill": "code_ast_reader", "script": "code_ast_reader_cmd.py", "command": f"{a['command']} {a['args']}", "reason": "測試用"}
                return real(parsed)
            agent.guard_check = guard
            try:
                for said, approve, status in (("是", True, "done"), ("否", False, "stopped")):
                    fake = FakeChat(main=[task("找 pkg 裡的 alpha 哪裡用到", ["哪裡用到"]), say("好")],
                                    session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="py_usage"),
                                             fill(params=[("name", "alpha", "alpha"), ("path", "pkg", "pkg")])])
                    events, waiting = turn("pkg 裡的 alpha 哪裡用到？", fake)
                    assert waiting and agent.domain_pending and agent.domain_pending["kind"] == "guard", "停在確認關卡（以前整個技能當成失敗、沒有問人）"
                    assert "use.py" in agent.domain_pending["question"], agent.domain_pending["question"][:300]
                    job = last_job()
                    assert job["status"] == "need_user" and not job["steps"], "停下來時還沒記成一步"
                    ran = len(agent.trajectory)
                    flows.answer_domain_turn(said, [])
                    job = last_job()
                    comp = [s for s in job["steps"] if s["kind"] == "composite"]
                    assert len(comp) == 1 and comp[0]["status"] == status and comp[0]["guard"] == {"approve": approve}, comp
                    refs = [o for o in comp[0]["composite"]["outputs"] if o["tool"] == "code_ast_reader"]
                    assert sorted(o["state"] for o in refs) == (["done", "done"] if approve else ["denied", "done"]), refs
                    scripts = [r["script"] for r in agent.trajectory[ran:]]
                    assert scripts.count("code_ast_reader_cmd.py") == (1 if approve else 0) and "grep_cmd.py" not in scripts, \
                        ("接著跑只跑停下來的那一步（前面跑過的不重跑）", scripts)
                    assert job["asked"][-1]["approve"] is approve and not agent.domain_pending, job["asked"]
            finally:
                agent.guard_check = real

        def t_guard_previous_domain():
            # 確認關卡寫出之前做過同樣的動作（框架討論紀錄第 45 輪）：領域 session 停在確認關卡時，問使用者的說明與交回主模型的文字都有那一行
            rec = agent._record_trajectory("docker_ctl_cmd.py", ["restart", "cam_driver"], "[PASS] 已重新啟動 cam_driver", tmp, "", "")
            fake = FakeChat(main=[task("重新啟動 cam_driver 容器", ["重新啟動 cam_driver"]), say("沒有重新啟動。")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("report", answers=[(1, "not_found", "使用者沒有同意重新啟動", [])], reply="沒有做")])
            events, waiting = turn("重新啟動 cam_driver", fake)
            note = f"之前做過：#{rec['id']}"
            assert waiting and agent.domain_pending and note in agent.domain_pending["question"], agent.domain_pending
            assert any(note in (m.get("content") or "") for m in agent.messages if m["role"] == "user"), "交回主模型的文字也有"
            flows.answer_domain_turn("否", [])
            assert not agent.domain_pending

        def t_denied_again():
            # 使用者這一句話裡拒絕過的技能（框架討論紀錄第 54 輪的（a））：同一個技能換參數再選、又是要問的寫法——不問、不執行，直接記成拒絕
            # （guard 記 asked＝False，說明寫第幾步）；不用問的寫法照常執行；同一回合主 session 再交辦一次也一樣；下一句話照常問
            store = JobStore(os.path.join(tmp, "logs", "domain_jobs"))
            fake = FakeChat(main=[task("重新啟動 cam_driver 容器", ["重新啟動 cam_driver"]),
                                  task("改用 stop 讓 cam_driver 重來", ["重新啟動 cam_driver"]), say("沒有重新啟動。")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("skill", skill="docker_ctl"), fill(args="stop cam_driver"),
                                     ds("skill", skill="docker_ctl"), fill(args="status cam_driver"),
                                     ds("report", answers=[(1, "not_found", "使用者沒有同意重新啟動", [])], reply="沒有做"),
                                     ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("report", answers=[(1, "not_found", "使用者沒有同意重新啟動", [])], reply="沒有做")])
            events, waiting = turn("重新啟動 cam_driver", fake)
            assert waiting and agent.domain_pending and agent.domain_pending["kind"] == "guard", "第一次照舊停在確認關卡"
            flows.answer_domain_turn("否", [])
            assert not agent.domain_pending, "同一句話裡換參數再選、再交辦：不再問使用者"
            first, second = (store.load(x["job"]) for x in agent._domain_turn["tasks"])
            assert [s["status"] for s in first["steps"]][:2] == ["DENIED", "DENIED"] and len(first["asked"]) == 1, first["steps"]
            again = first["steps"][1]
            assert again["guard"] == {"approve": False, "asked": False} and again["args"] == "stop cam_driver", again
            told = [m["content"] for m in first["messages"] if m["role"] == "user" and "第 1 步" in m["content"]]
            assert told and "沒有執行" in told[0], "說明寫使用者在第幾步拒絕過、這一步沒有執行"
            assert first["steps"][2]["args"] == "status cam_driver" and first["steps"][2]["status"] != "DENIED" and first["steps"][2]["guard"] is None, \
                "不用問的寫法照常執行"
            assert second["denied_before"] == ["docker_ctl"] and not second["asked"], second
            assert second["steps"][0]["status"] == "DENIED" and second["steps"][0]["guard"]["asked"] is False, "同一回合再交辦：不再問"
            fake = FakeChat(main=[task("重新啟動 cam_driver 容器", ["重新啟動 cam_driver"]), say("沒有重新啟動。")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("report", answers=[(1, "not_found", "使用者沒有同意重新啟動", [])], reply="沒有做")])
            events, waiting = turn("重新啟動 cam_driver", fake)
            assert waiting and agent.domain_pending and agent.domain_pending["kind"] == "guard", "下一句話照常問"
            flows.answer_domain_turn("否", [])
            assert not agent.domain_pending

        def t_guard_parse_error():
            # 參數照腳本自己的解析就錯（腳本自己會拒絕、不會執行）：確認關卡不問（框架討論紀錄第 54 輪的（b））；解析得過的照舊問，
            # 唯讀的用法照舊不問（2026-12-03 以前用派工單，調度系統改狀態的技能先拿掉了）
            def info(args):
                return agent.state_change_info({"action": {"command": "scripts/docker_ctl_cmd.py", "args": args}})
            for args in ("", "--help", "frobnicate cam_driver"):
                assert info(args) is None, (args, info(args))
            assert info("restart cam_driver"), "解析得過的照舊問"
            assert info("status cam_driver") is None and info("logs cam_driver --tail 5") is None, "唯讀的用法不問"

        # ------------------------------------------------------------ 提煉、再交辦、主 session 的核對
        def t_long_output():
            goal = "看 logs/big.log 最後的 step 是多少"
            fake = FakeChat(main=[task(goal, ["最後的 step"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="view_file"),
                                     fill(params=[("path", "logs/big.log", "logs/big.log")])])
            turn(goal, fake)
            st = last_job()["steps"][0]
            assert st["kind"] == "composite" and st["status"] == "done" and st["summarized"], st
            extract = [c for c in fake.calls if c["role"] == "other"]
            assert extract and any(goal in json.dumps(c["messages"], ensure_ascii=False) for c in extract), "提煉的錨點是交辦的子目標"

        def t_previous():
            fake = FakeChat(main=[task("找 alpha 定義", ["定義在哪"]), task("在 pkg 找 alpha 定義", ["定義在哪"]), say("好")])
            turn("alpha 定義在哪", fake)
            first = fake.session_msgs(-1)[1]["content"]
            assert "【上一次的經過】" in first and "第 1 次" in first, first[:600]

        def t_main_check():
            fake = FakeChat(
                main=[task("在 pkg 找 alpha 定義在哪", ["定義在哪"]),
                      answer("找到了。", [(1, "answered", "定義在 pkg/use.py:4", ["pkg/use.py:4"])]),
                      answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:1（def alpha）", ["pkg/mod.py:1"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha", "pkg"),
                         ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")])
            events, _ = turn("alpha 定義在哪", fake)
            mains = [c for c in fake.calls if c["role"] == "main"]
            assert "沒有通過核對" in mains[2]["messages"][-1]["content"], "出處不在報告：交回修一次"
            assert "⚠️" not in final_reply(events), final_reply(events)

        def t_kept():
            fake = FakeChat(
                main=[task("照 docs/spec.md 回答", ["WAITING 時收到不同編號的確認會怎樣？引用規格的編號。"]),
                      answer("查到了。", [(1, "answered", "不變、繼續等", ["docs/spec.md:5"])]),
                      answer("查到了。", [(1, "answered", "不變、繼續等，最多 30 秒（SPEC-A12）", ["docs/spec.md:5"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                         ds("report", answers=[(1, "answered", "不變、繼續等，最多 30 秒（SPEC-A12）", ["docs/spec.md:5"])], reply="查到了")])
            events, _ = turn("照 docs/spec.md：WAITING 時收到不同編號的確認會怎樣？引用規格的編號。", fake)
            mains = [c for c in fake.calls if c["role"] == "main"]
            fix = mains[2]["messages"][-1]["content"]
            assert "沒有通過核對" in fix and "報告裡這一項寫了「SPEC-A12、30」，回答裡沒有" in fix, fix[:400]
            shown = final_reply(events)
            assert "⚠️" not in shown and "SPEC-A12" in shown, shown
            assert answers.dropped("總共 42 次（a.py 28 次、b.py 14 次），編號 REQ-7、WP_0815；見 a.py:12、第 40 行",
                                   "共 42 次：a.py 28、b.py 14；REQ-7、WP_0815") == [], "都寫了"
            assert answers.dropped("規格 TSK-F23-B04：重發，15.5 秒", "重發，15.50 秒") == ["TSK-F23-B04"], "數值一樣算有、編號漏了"
            assert answers.dropped("由 safety_node 合併，來源 3 個；設定在 config/nav2_v2.yaml", "由節點合併") == [], "名稱、10 以下的數、路徑不核對"
            assert answers.dropped("等 30 秒", "等一下", allowed="最多 30 秒嗎") == [], "問題裡本來就有的不核對"

        def t_archive_id():
            # 回答的文字寫了存檔的 #編號：交回修一次，#編號只寫在 refs（框架討論紀錄第 27 輪的 R2）
            fake = FakeChat(
                main=[task("照 docs/spec.md 回答", ["WAITING 時收到不同編號的確認會怎樣？引用規格的編號。"]),
                      answer("查到了。", [(1, "answered", "不變、繼續等（SPEC-A12，見 #3）", ["docs/spec.md:5"])]),
                      answer("查到了。", [(1, "answered", "不變、繼續等（SPEC-A12）", ["docs/spec.md:5"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                         ds("report", answers=[(1, "answered", "不變、繼續等，規格書的編號 #9", ["docs/spec.md:5"])], reply="查到了"),
                         ds("report", answers=[(1, "answered", "不變、繼續等（SPEC-A12）", ["docs/spec.md:5"])], reply="查到了")])
            events, _ = turn("照 docs/spec.md：WAITING 時收到不同編號的確認會怎樣？引用規格的編號。", fake)
            fix = fake.session_msgs(4)[-1]["content"]
            assert "沒有通過核對" in fix and "存檔的編號「#9」" in fix, ("領域 session 的回報：交回修一次", fix[:400])
            mains = [c for c in fake.calls if c["role"] == "main"]
            told = mains[2]["messages"][-1]["content"]
            assert "沒有通過核對" in told and "存檔的編號「#3」" in told, ("主 session 的回答：交回修一次", told[:400])
            shown = final_reply(events)
            assert "⚠️" not in shown and "SPEC-A12" in shown, shown

            def cited(ref, text="", refs=()):
                return ("id", [], ["#4 第 2 行：alpha"], [])

            said = [{"item": 1, "status": "answered", "text": "#4 裡寫 alpha", "refs": ["#4"]}]
            assert not answers.answer_problems(["x"], said, cited, "#4 寫了什麼", "alpha"), "使用者自己寫了 #編號的不擋"
            got = answers.answer_problems(["x"], said, cited, "", "alpha")
            assert any("#4" in w for w in got.get(1, [])), got
            assert not answers.answer_problems(["x"], [{"item": 1, "status": "not_found", "text": "#4 裡沒有", "refs": []}], cited, "", ""), \
                "查不到的原因不擋"

        def t_advice():
            # 要建議的項目（框架討論紀錄第 2 節〈第 28 步：第四次量之後…（定案）〉）：別的項目查到了，領域 session 的回報與主 session 的回答
            # 都不收「查不到」，交回一次；都查不到、只問程式收到某種輸入怎麼處理（事實）的照收（寫了原因）。答到時不要求出處（〈第五次量之後（定案）〉）
            items = ["WAITING 時收到不同編號的確認會怎樣？", "要怎麼處理？"]
            found = (1, "answered", "不變、繼續等，最多 30 秒（SPEC-A12）", ["docs/spec.md:5"])
            fake = FakeChat(
                main=[task("照 docs/spec.md 回答", items),
                      answer("查到了。", [found, (2, "not_found", "規格書沒寫怎麼處理", [])]),
                      answer("查到了。", [found, (2, "answered", "照 SPEC-A12 繼續等，最多 30 秒", ["docs/spec.md:5"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                         ds("report", answers=[found, (2, "not_found", "規格書沒寫", [])], reply="查到了"),
                         ds("report", answers=[found, (2, "answered", "照 SPEC-A12 繼續等，最多 30 秒", ["docs/spec.md:5"])], reply="查到了")])
            events, _ = turn("照 docs/spec.md：WAITING 時收到不同編號的確認會怎樣？要怎麼處理？", fake)
            fix = fake.session_msgs(4)[-1]["content"]
            assert "這一項要的是建議" in fix and "第 1 項" in fix, ("領域 session 的回報：交回修一次", fix[:400])
            mains = [c for c in fake.calls if c["role"] == "main"]
            told = mains[2]["messages"][-1]["content"]
            assert "這一項要的是建議" in told, ("主 session 的回答：交回修一次", told[:400])
            assert "⚠️" not in final_reply(events), final_reply(events)

            def cited(ref, text="", refs=()):
                return ("line", ["docs/spec.md:5"], ["| SPEC-A12 | WAITING | 不同編號的確認 | 不變：繼續等，最多 30 秒 |"], [5])

            got = {"item": 1, "status": "answered", "text": "繼續等，最多 30 秒", "refs": ["docs/spec.md:5"]}
            lost = {"item": 2, "status": "not_found", "text": "規格書沒寫", "refs": []}
            assert any("建議" in w for w in answers.answer_problems(items, [got, lost], cited, "", "").get(2, [])), "別的項目查到了不收查不到"
            none = [{"item": 1, "status": "not_found", "text": "規格書沒寫", "refs": []}, lost]
            assert not answers.answer_problems(items, none, cited, "", ""), "都查不到的照收（寫了原因）"
            fact = ["WAITING 時收到不同編號的確認會怎樣？", "收到之後的序列怎麼處理？"]
            assert 2 not in answers.answer_problems(fact, [got, lost], cited, "", ""), "問程式怎麼處理（事實）的照收"
            # 建議答到時不要求出處、名稱也不用在出處裡（建議是根據查到的事實提出的做法）；寫了出處的照樣核對寫法
            plan = {"item": 2, "status": "answered", "text": "重新執行 colcon build、確認 install 目錄", "refs": []}
            assert 2 not in answers.answer_problems(items, [got, plan], cited, "", ""), "建議不要求出處"
            assert 2 in answers.answer_problems(fact, [got, dict(plan, item=2)], cited, "", ""), "事實的項目照樣要出處"
            bad = dict(plan, refs=["第三段"])
            assert 2 in answers.answer_problems(items, [got, bad], lambda ref, text="", refs=(): ("form", [], [], []), "", ""), "寫了出處的照樣核對寫法"

        def t_direct_items():
            # 沒有交辦、直接回答（框架討論紀錄第 2 節〈第 28 步：第四次量之後…（定案）〉）：使用者列了編號的項目時核對每一項都答了，漏了交回一次、
            # 交回過照收；第 1 項裡縮排的 1. 2. 不算第 2 項；句子中間提到項目的字不算答了（〈第七次量之後（定案）〉）；沒有編號的問題、時間與小數裡的點不算編號
            q = "tb2 停住了。請查這件事：1. 原因（附出處） 2. 處理建議。"
            part = "### 1. 原因\n安全模式：前方有障礙物。\n    1. 偵測到障礙物\n    2. 轉成安全模式"
            full = part + "\n\n### 2. 處理建議\n移開障礙物。"
            fake = FakeChat(main=[say(part), say(full)])
            events, _ = turn(q, fake)
            mains = [c for c in fake.calls if c["role"] == "main"]
            assert len(mains) == 2 and "漏了：第 2 項（處理建議）" in mains[1]["messages"][-1]["content"], mains[-1]["messages"][-1]["content"][:300]
            assert "移開障礙物" in final_reply(events), final_reply(events)
            fake = FakeChat(main=[say(part), say(part)])
            turn(q, fake)
            assert len([c for c in fake.calls if c["role"] == "main"]) == 2, "交回過一次照收"
            fake = FakeChat(main=[say(full)])
            turn(q, fake)
            assert len([c for c in fake.calls if c["role"] == "main"]) == 1, "都答了不交回"
            promise = "我將針對 tb2 停住的事件進行分析，找出其原因並提供處理建議。"
            fake = FakeChat(main=[say(promise), say(full)])
            turn(q, fake)
            mains = [c for c in fake.calls if c["role"] == "main"]
            assert len(mains) == 2 and "第 1 項（原因（附出處））、第 2 項（處理建議）" in mains[1]["messages"][-1]["content"], "句子中間提到項目的字不算答了"
            assert answers.unanswered(["原因（附出處）", "處理建議"], "原因（附出處）：A\n**處理建議**\n- B") == [], "標籤加冒號、粗體開頭的一行都算"
            fake = FakeChat(main=[say("安全模式：前方有障礙物。")])
            turn("tb2 為什麼停住？", fake)
            assert len([c for c in fake.calls if c["role"] == "main"]) == 1, "沒有編號的項目不核對"
            assert answers.numbered_items("距離 0.37 m、13:59:22.100、v1.2") == [] and answers.numbered_items("1. 只有一項") == []
            assert answers.numbered_items("步驟：\n1. 開機\n2. 連線\n\n請回答：1. 為什麼斷線？ 2. 要怎麼處理？") == ["為什麼斷線", "要怎麼處理"]

        def t_cover():
            # 每一句都要有歸屬（框架討論紀錄第 28 輪的 1；第 31 輪起「。」結尾的句子也算）：問句由程式整句放進項目（第 34 輪，t_ask_items）；
            # 「。」結尾的句子漏了，一輪的第一次交辦交回一次、補上就過；交回過一次照收；之後的交辦不核對
            q = "pkg 裡的 alpha 定義在哪？引用規格的編號。"
            fake = FakeChat(main=[task("找 pkg 裡的 alpha", ["pkg 裡的 alpha 定義在哪"]),
                                  task("找 pkg 裡的 alpha", ["pkg 裡的 alpha 定義在哪", "引用規格的編號"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            events, _ = turn(q, fake)
            outs = tools_of(events)
            assert outs[0].startswith("[ERROR]") and "「引用規格的編號。」沒有放進交辦的任何一欄" in outs[0], ("漏了的句子交回", outs[0][:300])
            assert last_job()["items"] == ["pkg 裡的 alpha 定義在哪", "引用規格的編號"], "補上就過"
            fake = FakeChat(main=[task("找 pkg 裡的 alpha", ["pkg 裡的 alpha 定義在哪"]), task("找 pkg 裡的 alpha", ["pkg 裡的 alpha 定義在哪"]),
                                  task("找呼叫 alpha 的地方", ["pkg 裡的 alpha 定義在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            events, _ = turn(q, fake)
            outs = tools_of(events)
            assert outs[0].startswith("[ERROR]") and not outs[1].startswith("[ERROR]"), ("交回過一次照收", [o[:80] for o in outs])
            assert len(outs) > 2 and not outs[2].startswith("[ERROR]"), ("之後的交辦不核對", [o[:80] for o in outs])
            agent.current_task = "照 docs/spec.md：alpha 在哪？預設多少？引用規格的編號。"
            assert agent._uncovered(["alpha 在哪"]) == ["預設多少？", "引用規格的編號。"], agent._uncovered(["alpha 在哪"])
            assert agent._uncovered(["alpha 在哪？預設多少"]) == ["引用規格的編號。"], "原話跨兩句：兩句都算（第三句沒抄到）"
            agent.current_task = "alpha 在哪? 誰用到?"
            assert agent._uncovered(["alpha 在哪"]) == ["誰用到?"], agent._uncovered(["alpha 在哪"])
            agent.current_task = "列出 pkg 底下符合 a?b 的檔案"
            assert agent._uncovered(["列出"]) == [], "「?」在字中間不算句尾；項目抄了這一句的一段就算"

        def t_context():
            # 交辦帶前文（第 28 輪的 2、3）：第一句沒有前文；第二句附上一句與當時的回覆、算可以抄的原文；前文裡使用者的話不用在出處裡找、
            # 當時的回覆要；錨點帶使用者前面的話；最新這一則的標示寫明項目照前後文讀；短的照原文、不提煉
            fake = FakeChat(main=[task("找 pkg 裡的 alpha", ["pkg 裡的 alpha 定義在哪"]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
            turn("pkg 裡的 alpha 定義在哪？", fake)
            assert last_job()["context"] is None and "【前文】" not in fake.session_msgs(0)[-1]["content"], "第一句沒有前文"
            agent.reset_conversation()
            turn("pkg 裡的 alpha 定義在哪？", FakeChat(main=[say("alpha 定義在 pkg/mod.py 的第 1 行。")]))
            fake = FakeChat(main=[task("找呼叫 pkg 裡的 alpha 的地方", ["誰呼叫它"]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
            turn("誰呼叫它？", fake)
            first = task_text = fake.session_msgs(0)[-1]["content"]
            assert "要回答的項目是從這一則切出來的" in first, first[:600]
            assert "【前文】" in first and "- 使用者：pkg 裡的 alpha 定義在哪？\n  當時的回覆：alpha 定義在 pkg/mod.py 的第 1 行。" in first, first[:900]
            job = last_job()
            assert job["context"] and job["context"]["result_id"] is None, job["context"]
            assert "當時的回覆：alpha 定義在 pkg/mod.py 的第 1 行。" in job["sources"], "前文算可以抄的原文"
            allowed = domain_session.DomainSession._allowed(job)
            assert "pkg 裡的 alpha 定義在哪？" in allowed and "pkg/mod.py 的第 1 行" not in allowed, "前文裡使用者的話不核對、當時的回覆要"
            assert "使用者前面說的" in domain_session.DomainSession._anchor(job) and "pkg 裡的 alpha 定義在哪？" in domain_session.DomainSession._anchor(job)
            assert not [c for c in fake.calls if c["role"] == "other"], "前文短的照原文：不提煉"
            # 系統先查到的名字是什麼（〈先查〉；第一關放在 _task_looked）：第一則多一段、全名算可以抄的原文、寫在回答裡不用在出處裡找、提煉的錨點也有；
            # 沒有的那一則字一樣（上面那幾句），下一句就清掉
            looked = "系統查過各領域現在的名單：K7 是某系統的訂單「K7 早上那單」（還沒做完）。"
            fake = FakeChat(main=[lambda m: setattr(agent, "_task_looked", looked) or task("看 K7 現在怎樣", ["K7 現在怎樣"]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
            turn("K7 現在怎樣？", fake)
            job, first = last_job(), fake.session_msgs(0)[-1]["content"]
            assert "【名字是什麼】" in first and looked in first and first.index("【使用者的原始問題】") < first.index(looked) < first.index("先選領域") and "【子目標】\n看 K7 現在怎樣\n" in first, first[:900]
            assert job["looked"] == looked and all("K7 早上那單" in f(job) for f in (lambda j: j["sources"], domain_session.DomainSession._allowed, domain_session.DomainSession._anchor)), job["looked"]
            assert "名字是什麼" not in task_text and agent._task_looked == looked, "上一句沒有先查到的：沒有這一段"
            turn("誰呼叫它？", FakeChat(main=[say("好")]))
            assert agent._task_looked == ""

        def t_context_long():
            # 前文超過門檻：存成一份存檔（dispatch_context）、照錨點提煉，附提煉的結果（跟工具結果一樣）
            turn("把 pkg 的說明都列出來", FakeChat(main=[say("alpha 的說明：" + "、".join(f"第 {k} 段 value {k * 3}" for k in range(400)))]))
            fake = FakeChat(main=[task("找呼叫 alpha 的地方", ["誰呼叫它"]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
            turn("誰呼叫它？", fake)
            ctx = last_job()["context"]
            assert ctx and ctx["result_id"] and ctx["tokens"] > TOOL_RESULT_TOKEN_THRESHOLD, ctx
            first = fake.session_msgs(0)[-1]["content"]
            assert f"系統存成 #{ctx['result_id']}" in first and ctx["shown"] in first, first[:600]
            extract = [c for c in fake.calls if c["role"] == "other"]
            assert extract and any("誰呼叫它" in json.dumps(c["messages"], ensure_ascii=False) for c in extract), "照錨點（子目標與項目）提煉"
            rec = next(r for r in reversed(agent.trajectory) if r.get("id") == ctx["result_id"])
            assert rec["script"] == "dispatch_context", rec

        def t_cpp_defs():
            # cpp_symbol 分開宣告與定義：先列有本體的定義（code_defs --has），再搜名稱（標頭檔的宣告與用到的地方）——框架討論紀錄第 29 輪
            for rel, text in CAM_FILES.items():
                os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
                with open(os.path.join(tmp, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            q = "cam 裡 FrameGrabber 的哪個成員函式抓畫面？定義在哪個檔案的第幾行？"
            fake = FakeChat(main=[task("找 cam 裡 FrameGrabber 抓畫面的成員函式與定義的位置", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="cpp_symbol"),
                                     fill(params=[("names", "FrameGrabber", "FrameGrabber"), ("path", "cam", "cam")])])
            turn(q, fake)
            st = next(s for s in last_job()["steps"] if s["kind"] == "composite")
            assert st["status"] == "done" and [o["tool"] for o in st["composite"]["outputs"]] == ["code_defs", "search_text"], st["composite"]
            shown = fake.session_msgs(3)[-1]["content"]
            assert "— 有本體的定義：code_defs" in shown and "— 提到這些名稱的行" in shown, shown[:800]
            defs = shown.split("— 有本體的定義：code_defs", 1)[1].split("\n— ", 1)[0]
            for want in ("def FrameGrabber::grabFrame（行 4-7）", "class FrameGrabber（行 3-9）", "def FrameGrabber::count（行 6）"):
                assert want in defs, (want, defs)
            assert "grabFrame();" not in defs, ("標頭檔裡 ; 結尾的宣告不在定義那一份", defs)
            hits = shown.split("— 提到這些名稱的行", 1)[1]
            assert "grabFrame();" in hits, ("宣告在搜尋那一份", hits[:600])

        def t_node_params():
            # ROS 節點的參數與預設值（框架討論紀錄第 52 輪的（B2b））：node_params 在節點的目錄搜宣告參數的那一行（C++ 與 Python，預設值寫在那一行）
            # ——搜的寫法在〈骨架〉，給模型看的規格沒有；讀取參數的那一行（沒有預設值）不列
            for rel, text in NODE_FILES.items():
                os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
                with open(os.path.join(tmp, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            q = "ndemo 這個節點宣告了哪些參數？預設值是多少？"
            fake = FakeChat(main=[task("找 ndemo 節點宣告的參數與預設值", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="node_params"),
                                     fill(params=[("node", "ndemo", "ndemo")])])
            turn(q, fake)
            st = next(s for s in last_job()["steps"] if s["kind"] == "composite")
            assert st["skill"] == "node_params" and st["status"] == "done", (st["skill"], st["status"])
            assert [o["tool"] for o in st["composite"]["outputs"]] == ["search_text"], st["composite"]
            shown = fake.session_msgs(3)[-1]["content"]
            for want in ('"input_topic", "/demo_in"', '"rate_hz", 5.0', '"frame_name", "demo_frame"'):
                assert want in shown, (want, shown[:900])
            assert 'get_parameter("rate_hz")' not in shown, ("讀取的那一行不列", shown[:900])
            spec = skill_spec.for_model(open(os.path.join(tmp, "skills_system", "repo_analysis", "node_params.md"), encoding="utf-8").read())
            assert "declare_parameter" not in spec, "搜的寫法只在骨架"

        def t_cover_parts():
            # 交辦的核對看每一句與「、」接的每一段（框架討論紀錄第 31 輪）：「。」結尾、要你做的句子也算；一句裡用「、」接的只抄一段不算——
            # 問句由程式整句放進項目（第 34 輪）、「。」結尾的交回，說明列出缺的那幾段；整句抄了、用「、」接的幾段抄在同一項就過
            from agent_core.main_session.orchestrator import ask_parts, ask_sentences
            assert ask_parts("a、b？c。d") == [(0, 1, "a"), (2, 3, "b？"), (4, 5, "c。"), (6, 7, "d")], ask_parts("a、b？c。d")
            assert ask_sentences("a、b？c。d") == [(0, 4, "a、b？", True), (4, 6, "c。", False), (6, 7, "d", False)], ask_sentences("a、b？c。d")
            agent.current_task = "照 docs/spec.md：alpha 的預設值是多少？引用規格的編號。"
            assert agent._uncovered(["alpha 的預設值是多少？"]) == ["引用規格的編號。"], agent._uncovered(["alpha 的預設值是多少？"])
            assert agent._uncovered(["alpha 的預設值是多少？引用規格的編號。"]) == [], "原話跨兩句：兩句都算"
            agent.current_task = "啟動時 cam_driver 的影像發布到哪個 topic、頻率多少、會不會發 TF？誰用這個影像？"
            got = agent._uncovered(["cam_driver 的影像發布到哪個 topic"])
            assert got == ["頻率多少", "會不會發 TF？", "誰用這個影像？"], got
            assert agent._uncovered(["啟動時 cam_driver 的影像發布到哪個 topic、頻率多少、會不會發 TF？", "誰用這個影像？"]) == [], "整句抄了就過"
            q = "pkg 裡的 alpha 發布到哪個 topic、頻率多少？"
            fake = FakeChat(main=[task("找 pkg 裡的 alpha", ["pkg 裡的 alpha 發布到哪個 topic"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q, fake)[0])
            assert not outs[0].startswith("[ERROR]") and last_job()["items"] == ["pkg 裡的 alpha 發布到哪個 topic、頻率多少？"], \
                ("只抄一段的問句由程式整句放進項目", outs[0][:300])
            q = "照 docs/spec.md 列出 alpha 的預設值、引用規格的編號。"
            fake = FakeChat(main=[task("照 docs/spec.md 查 alpha", ["照 docs/spec.md 列出 alpha 的預設值"]),
                                  task("照 docs/spec.md 查 alpha", ["照 docs/spec.md 列出 alpha 的預設值、引用規格的編號。"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q, fake)[0])
            assert outs[0].startswith("[ERROR]") and "「引用規格的編號。」沒有放進交辦的任何一欄" in outs[0] and "「、」接的每一段都要抄到" in outs[0], outs[0][:300]
            assert last_job()["items"] == ["照 docs/spec.md 列出 alpha 的預設值、引用規格的編號。"], "補上就過"

        def t_ref_line():
            # 出處把原文的行號寫成 #N（框架討論紀錄第 31 輪）：#N 不是存檔、但收據裡有某個檔案的第 N 行 → 交回的說明寫明檔案與存檔、出處怎麼寫；
            # 對不到的照舊
            q = "照 docs/spec.md：WAITING 時收到不同編號的確認會怎樣？"
            fake = FakeChat(
                main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]), say("好")],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                         ds("report", answers=[(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", ["#5"])], reply="找到了"),
                         ds("report", answers=[(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", ["docs/spec.md:5"])], reply="改好了")])
            turn(q, fake)
            job = last_job()
            rid = job["steps"][0]["result_ids"][-1]        # 技能那一步：第一份是程式算的彙整，搜尋的原文在後面
            fix = fake.session_msgs(4)[-1]["content"]
            assert "出處 #5 不在這個 session 的結果裡" in fix and f"5 是 #{rid} 裡 docs/spec.md 的第 5 行" in fix and "「docs/spec.md:5」" in fix, fix[:600]
            assert job["status"] == "done" and not job["problems"], (job["status"], job["problems"])
            path = agent.result_file_path(rid)
            assert answers.line_owners([(rid, path)], 5, job["cwd"]) == [(rid, "docs/spec.md")], answers.line_owners([(rid, path)], 5, job["cwd"])
            assert answers.line_owners([(rid, path)], 9, job["cwd"]) == [], "收據裡沒有第 9 行"
            assert domain_session.DomainSession._ref_unknown(job, "#9", [(rid, path)]) == "出處 #9 不在這個 session 的結果裡", "對不到的照舊"

        def t_archive_lines():
            # 出處寫成 #N 加行號（#2: 5、#2 第 5 行）或只寫行號：照那份結果的收據對到 檔案:行號，跟「檔案:行號」一樣核對、報告與使用者看到的回答附那一行的
            # 原文；出處只寫了整份 #N、#N 是在一份文件裡搜的結果：交回一次問是哪一行（gaps 的 R8），目錄裡搜的不問（框架討論紀錄第 60 輪）
            q = "照 docs/spec.md：WAITING 時收到不同編號的確認會怎樣？"
            seen = {}

            def rid_of(msgs):
                seen["rid"] = out_rid(msgs)       # 搜尋的那一份（技能那一步也有程式算的彙整）
                return seen["rid"]

            def report(how, reply="找到了"):
                return lambda msgs: ds("report", answers=[(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", [how.format(rid=rid_of(msgs))])], reply=reply)

            row = "docs/spec.md:5：| SPEC-A12 | WAITING | 不同編號的確認 | 不變：繼續等，最多 30 秒 |"
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]),
                                  lambda msgs: answer("查到了。", [(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", [f"#{seen['rid']}: 5"])])],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                                     report("#{rid}: 5")])
            events, _ = turn(q, fake)
            job = last_job()
            rid = seen["rid"]
            assert job["status"] == "done" and not job["problems"] and not job.get("gaps"), (job["status"], job["problems"], job.get("gaps"))
            rep = job["result"]["report"]
            assert "（出處：docs/spec.md:5）" in rep and f"   > {row}" in rep, ("報告列對到的 檔案:行號、附那一行的原文", rep[-600:])
            shown = final_reply(events)
            assert "（出處：docs/spec.md:5）" in shown and f"   > {row}" in shown and "⚠️" not in shown, ("使用者看到的回答附那一行的原文", shown)
            path = agent.result_file_path(rid)
            arch = [(rid, path)]
            assert answers.doc_search(path).endswith("docs/spec.md"), answers.doc_search(path)
            for ref in (f"#{rid}: 5", f"#{rid}:5", f"#{rid} 第 5 行", f"#{rid} 行 5", f"#{rid}: 5, 9", f"#{rid}：5"):
                assert answers.archive_lines(ref, arch, job["cwd"]) == ["docs/spec.md:5"], (ref, answers.archive_lines(ref, arch, job["cwd"]))
            assert answers.archive_lines(f"#{rid}: 9", arch, job["cwd"]) == [], "收據裡沒有第 9 行：照舊當成整份 #N"
            assert answers.archive_lines(f"#{int(rid) + 50}: 5", arch, job["cwd"]) == [], "不是這個 session 的存檔"
            assert answers.archive_lines(f"#{rid}", arch, job["cwd"]) == [] and answers.archive_lines("docs/spec.md:5", arch, job["cwd"]) == []
            assert answers.archive_lines("5", arch, job["cwd"]) == ([] if rid == "5" else ["docs/spec.md:5"]), "只寫行號：剛好一份的收據有這一行"
            assert answers.archive_lines(rid, arch, job["cwd"]) == [], "只寫的數字是存檔的編號：多半是要寫 #N，不當成行號"
            # 行號是存檔原文的（摘要的「行 N＝檔案:行號」、result_view 用的那一套；第 60 輪（續））：存檔的第 3 行是 docs/spec.md 的第 5 行
            assert answers.archive_lines(f"#{rid}: 3", arch, job["cwd"]) == ["docs/spec.md:5"], answers.archive_lines(f"#{rid}: 3", arch, job["cwd"])
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]),
                                  lambda msgs: answer("查到了。", [(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", [f"#{seen['rid']}: 3"])])],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                                     report("#{rid}: 3")])
            events, _ = turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and not job["problems"] and not job.get("gaps"), (job["status"], job["problems"], job.get("gaps"))
            assert f"   > {row}" in job["result"]["report"] and f"   > {row}" in final_reply(events), ("存檔的行號也附那一行的原文", final_reply(events))
            # 兩種讀法讀到不同的行：照這一項的回答選（名稱與數字在哪一行對得上的比較多），一樣多的不認；只寫行號的只照檔案的行號
            table = ("# 表\n\n| 編號 | 類 | 狀態 | 情境 | 結果 |\n|---|---|---|---|---|\n| TBL-B01 | ROW | IDLE | 開機 | 進 READY |\n"
                     "| TBL-B02 | ROW | READY | 收到任務 | 進 RUN，計時 45 秒 |\n| TBL-B03 | ROW | RUN | 收到停止 | 停車、不回報 |\n"
                     "| TBL-B04 | ROW | RUN | 逾時 | 回 IDLE，記 TIMEOUT_RUN |\n")
            with open("docs/table.md", "w", encoding="utf-8") as f:
                f.write(table)
            q2 = "照 docs/table.md：ROW 那幾列裡，收到任務之後會怎樣？"
            try:
                fake = FakeChat(main=[task("照 docs/table.md 查收到任務之後會怎樣", [q2]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("ROW", "docs/table.md"),
                                         lambda msgs: ds("report", answers=[(1, "answered", "進 RUN，計時 45 秒（TBL-B02）", [f"#{rid_of(msgs)}: 6"])],
                                                         reply="找到了")])
                turn(q2, fake)
                job = last_job()
                tid = seen["rid"]
                tarch = [(tid, agent.result_file_path(tid))]

                def lines(ref, text=""):
                    return answers.archive_lines(ref, tarch, job["cwd"], text)
                assert job["status"] == "done" and not job.get("gaps") and "   > docs/table.md:6：| TBL-B02 |" in job["result"]["report"], \
                    (job["status"], job.get("gaps"), job["result"]["report"][-500:])
                assert lines(f"#{tid}: 6", "進 RUN，計時 45 秒（TBL-B02）") == ["docs/table.md:6"], "檔案的第 6 行（TBL-B02）"
                assert lines(f"#{tid}: 6", "回 IDLE，記 TIMEOUT_RUN（TBL-B04）") == ["docs/table.md:8"], "存檔的第 6 行是檔案的第 8 行（TBL-B04）"
                assert lines(f"#{tid}: 6") == [] and lines(f"#{tid}: 6", "回到 IDLE") == [], "對得上的一樣多：不認（照舊當成整份 #N）"
                assert lines(f"#{tid}: 5", "停車、不回報（TBL-B03）") == ["docs/table.md:7"], lines(f"#{tid}: 5", "停車、不回報（TBL-B03）")
                assert lines(f"#{tid}: 3-4") == ["docs/table.md:5", "docs/table.md:6"], ("只有存檔原文的行號讀得通", lines(f"#{tid}: 3-4"))
                assert lines("6") == ([] if tid == "6" else ["docs/table.md:6"]), "只寫行號：只照檔案的行號"
            finally:
                os.remove("docs/table.md")
            # 出處只寫了整份 #N（在一份文件裡搜的）：交回一次問是哪一行；改寫到行之後附原文
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                                     report("#{rid}", reply="第一次"), report("#{rid}: 5", reply="改到行")])
            turn(q, fake)
            job = last_job()
            asked = fake.session_msgs(4)[-1]["content"]
            assert f"出處只寫了整份 #{seen['rid']}（在 spec.md 裡搜的結果）" in asked and f"#{seen['rid']}: 行號" in asked, asked[:600]
            assert [g["rule"] for g in job["gaps"]] == ["R8"] and job["status"] == "done" and not job["problems"], (job["gaps"], job["status"], job["problems"])
            assert f"   > {row}" in job["result"]["report"], job["result"]["report"][-400:]
            # 只問一次：第二次還是整份 #N 的照收，不標沒通過
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs/spec.md"),
                                     report("#{rid}", reply="第一次"), report("#{rid}", reply="沒改")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and not job["problems"] and len(job["gaps"]) == 1, (job["status"], job["problems"], job["gaps"])
            # 目錄裡搜的結果：不問
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("WAITING", "docs", "docs/spec.md"),
                                     report("#{rid}")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and "R8" not in [g["rule"] for g in job.get("gaps") or []], (job["status"], job.get("gaps"))
            assert answers.doc_search(agent.result_file_path(seen["rid"])) is None, "範圍是目錄"
            assert not any("出處只寫了整份" in str(m.get("content")) for c in fake.calls if c["role"] == "session" for m in c["messages"])

        def t_result_rows():
            # 沒有檔案的結果（查 API 拿到的、看另一份存檔的）裡的行當出處（規劃書 4.3 第 1 步；演練 s0ab 判成立、出處卻寫成「#4:4」「#1: 那一行的內容」
            # 被擋下）：#N: 那一行的內容照內容找那一份裡唯一的一行；#N: 行號照三種數法（存檔原文的第 k 行、第一行之後的第 k 行、看另一份存檔的「k→」）
            # 跟同一項回答的全部出處一起選、一樣多不認；換成「#N 原文第 k 行」——核對、報告的原文都讀得到那一行
            d = agent.results_dir()
            os.makedirs(d, exist_ok=True)
            rid = max(getattr(agent, "trajectory_seq", 0), agent._max_archived_id()) + 1
            vid = rid + 1
            head = ["---", "session: 20260926_103000", "ts: 2026-09-26 10:30:00", "container: ", "status: PASS", "chars: 300", "task: ", "memory: live", "---"]
            body = ["[PASS] 調度系統｜站點：5 筆；0.4 秒前的資料", "- 41：種類 WORKSTATION｜停著 amr_01｜要來 amr_01",
                    "- 42：種類 WORKSTATION｜停著 amr_02｜要來 amr_02", "- 43：種類 WORKSTATION｜停著 amr_07｜要來 amr_07",
                    "- 71：種類 CHARGER｜停著 amr_03｜要來 amr_03", "- 72：種類 CHARGER｜停著 amr_05｜要來 amr_05", "（名稱表讀不到：只寫 id）"]
            api = os.path.join(d, f"20260926_103000_{rid:03d}_api_query.md")
            with open(api, "w", encoding="utf-8") as f:
                f.write("\n".join(head[:1] + [f"id: {rid}", "script: api_query_cmd.py", "skill: api_query", f"cwd: {tmp}",
                                              "command: EXECUTE: scripts/api_query_cmd.py <服務> stations"] + head[1:] + body) + "\n")
            view = os.path.join(d, f"20260926_103000_{vid:03d}_result_view.md")
            with open(view, "w", encoding="utf-8") as f:
                f.write("\n".join(head[:1] + [f"id: {vid}", "script: result_view_cmd.py", "skill: result_view", f"cwd: {tmp}",
                                              f"command: EXECUTE: scripts/result_view_cmd.py {rid}"] + head[1:]
                                  + [f"[PASS] #{rid} api_query_cmd.py｜原文共 7 行；顯示第 1～7 行，已到最後一行：", f"（#{rid} 是查的即時狀態）"]
                                  + [f"{k:>6}→{x}" for k, x in enumerate(body, 1)]) + "\n")
            with open(view[:-3] + ".receipt.json", "w", encoding="utf-8") as f:
                json.dump({"id": vid, "tool": "result_view", "cwd": tmp, "status": "pass", "items": [{"id": rid, "from": 1, "to": 7}]}, f)
            arch = [(rid, api), (vid, view)]
            both = "成立：充電站都有車，71 停著 amr_03、72 停著 amr_05，amr_07 沒有地方充電"
            refs = [f"#{rid}:4", f"#{rid}:5"]

            def lines(ref, text=both, every=()):
                return answers.archive_lines(ref, arch, tmp, text, list(every) or [ref])
            # 從資料的第一筆數（26b 寫的）：兩個行號一起選——第一行之後的第 4、5 行（71、72）比原文的第 4、5 行（43、71）對得上的多
            assert lines(refs[0], every=refs) == [f"#{rid} 原文第 5 行"] and lines(refs[1], every=refs) == [f"#{rid} 原文第 6 行"], lines(refs[0], every=refs)
            assert answers.expand_refs(refs, arch, tmp, both) == [f"#{rid} 原文第 5 行", f"#{rid} 原文第 6 行"], answers.expand_refs(refs, arch, tmp, both)
            assert lines(refs[1]) == [], "只看一個行號：原文第 5 行（71）與第 6 行（72）對得上的一樣多，不認（照舊當成整份 #N）"
            # 連 [PASS] 那一行一起數（e4b 寫的；「:行 5, 行 6」也認得）；只寫一個數字的也照回答選
            assert lines(f"#{rid}:行 5, 行 6") == [f"#{rid} 原文第 5 行", f"#{rid} 原文第 6 行"], lines(f"#{rid}:行 5, 行 6")
            assert lines(f"#{rid}: 行 4", "amr_07 停在 43") == [f"#{rid} 原文第 4 行"] and lines(f"#{rid}: 9") == [], "超出範圍的數法不算"
            # 照內容找：唯一的一行才認；可以只抄一段、用 … 省略、前後加引號
            for ref in (f"#{rid}: 71：種類 CHARGER", f"#{rid}: 「- 71：種類 CHARGER｜停著 amr_03｜要來 amr_03」", f"#{rid}：71…停著 amr_03"):
                assert lines(ref) == [f"#{rid} 原文第 5 行"], (ref, lines(ref))
            assert lines(f"#{rid}: CHARGER") == [] and lines(f"#{rid}: amr_99") == [] and lines(f"#{rid + 50}: amr_03") == [], "不只一行、沒有、不是這個 session 的"
            # 看另一份存檔的結果：「k→」是那一份原文的第 k 行
            assert lines(f"#{vid}:5", "71 停著 amr_03") == [f"#{rid} 原文第 5 行"], lines(f"#{vid}:5", "71 停著 amr_03")
            # 程式換好的寫法：讀那一行、顯示照原樣、程式給的行也認得
            row = f"#{rid} 原文第 5 行：- 71：種類 CHARGER｜停著 amr_03｜要來 amr_03"
            assert answers.result_row(f"#{rid} 原文第 5 行", arch)[:2] == ("line", [row]) and answers.result_row(f"#{rid} 原文第 99 行", arch) is None
            assert answers.result_row(f"#{rid + 50} 原文第 1 行", arch) is None and answers.result_row(f"#{rid}:5", arch) is None
            assert answers.ref_label(f"#{rid} 原文第 5 行") == f"#{rid} 原文第 5 行"
            # 領域 session 的核對：出處是那兩行 → 沒有交回；報告附的原文是那兩行
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            job = {"items": ["amr_07 為什麼找不到充電站", "處理建議"], "steps": [{"result_ids": [rid, vid]}], "cwd": tmp,
                   "question": "amr_07 為什麼找不到充電站", "goal": "查充電站", "earlier": [],
                   "answers": [{"item": 1, "status": "answered", "text": both, "refs": refs},
                                            {"item": 2, "status": "answered", "text": "等 amr_03 或 amr_05 充完", "refs": []}]}
            first = getattr(agent, "_turn_first_id", None)
            agent._turn_first_id = rid
            try:
                assert not sess._problems(job, job["answers"]), sess._problems(job, job["answers"])
                shown = "\n".join(sess.answer_lines(job, {}))
                assert f"（出處：#{rid} 原文第 5 行、#{rid} 原文第 6 行）" in shown and f"   > {row}" in shown, shown
            finally:
                agent._turn_first_id = first

        def t_stale_refs():
            # 回報的出處引用了這一回合之前存的即時狀態（框架討論紀錄第 42 輪的 D3）：交回一次，說明附那一份是什麼時候查的、問現在的要重新執行工具
            d = agent.results_dir()
            os.makedirs(d, exist_ok=True)
            # 編號接在目前最大的後面：寫死的編號會跟前面的測試存的撞號（前面多一項測試、存檔多了，就對到另一份）
            rid = max(getattr(agent, "trajectory_seq", 0), agent._max_archived_id()) + 1
            fn = f"20260926_101500_{rid}_docker_containers.md"
            with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
                f.write("\n".join(["---", f"id: {rid}", "session: 20260926_101500", "ts: 2026-09-26 10:20:00", "script: docker_containers_cmd.py",
                                   "skill: docker_containers", "command: EXECUTE: scripts/docker_containers_cmd.py", f"cwd: {tmp}", "container: ",
                                   "status: PASS", "chars: 40", "task: 有哪些容器在跑", "---", "NAME       STATUS", "nav2_test  Up 20 hours"]) + "\n")
            q = "nav2_test 現在還在跑嗎？"
            fake = FakeChat(
                main=[task("查 nav2_test 現在的狀態", [q]), say("好")],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="result_view"), fill(args=str(rid)),
                         ds("report", answers=[(1, "answered", "nav2_test 正在運行（Up 20 hours）", [f"#{rid}"])], reply="找到了"),
                         ds("report", answers=[(1, "not_found", "只有之前的存檔，現在的狀態要重新查", [])], reply="改好了")])
            turn(q, fake)
            assert agent._turn_first_id > rid, (agent._turn_first_id, rid)
            fix = fake.session_msgs(4)[-1]["content"]
            assert "出處是這一回合之前存的資料" in fix and f"#{rid}" in fix and "即時狀態" in fix and "重新執行工具" in fix, fix[:700]
            view = fake.session_msgs(3)[-1]["content"]
            assert f"#{rid} 是 docker_containers 在 2026-09-26 10:20:00" in view, ("讀回的結果開頭寫事實", view[:600])

        def t_other_source():
            # 一句話說到兩個地方的東西（第一關的 sides，框架討論紀錄〈再確認〉）：回答說到另一個領域管的東西、出處卻都是查名字那個領域的 → 交回一次、寫明那是誰的狀況
            # （「<車> 的容器有在跑嗎？」拿「<車> 在線」答成容器在跑）；沒說到那個東西的、一句只說到一個地方的不管
            sides = {"home": "repo_analysis", "other": "docker_ros2", "names": "alpha", "what": "程式裡的函式", "words": ["容器"]}

            def run(text, given):
                cite = lambda m: ds("report", answers=[(1, "answered", text, [f"#{agent.trajectory_seq}"])], reply="找到了")
                fake = FakeChat(main=[lambda m: setattr(agent, "_task_sides", given) or task("看 pkg 裡 alpha 的容器有沒有在跑", ["pkg 裡 alpha 的容器有在跑嗎？"]),
                                      say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha", "pkg"), cite,
                                         ds("report", answers=[(1, "not_found", "沒有找到 alpha 的容器", [])], reply="改好了")])
                turn("pkg 裡 alpha 的容器有在跑嗎？", fake)
                return last_job(), [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]

            job, seen = run("alpha 的容器有在跑", sides)
            assert job["sides"] == sides and len(seen) == 5, (job.get("sides"), len(seen))
            assert "沒有通過核對" in seen[4] and "說到「容器」" in seen[4] and "是 alpha 的狀況，不是「容器」的" in seen[4], seen[4][:700]
            assert job["answers"][0]["status"] == "not_found" and not job["problems"], (job["answers"], job["problems"])
            for text, given in (("alpha 有定義", sides), ("alpha 的容器有在跑", None)):
                job, seen = run(text, given)
                assert len(seen) == 4 and job["answers"][0]["status"] == "answered" and not job["problems"], (text, given, len(seen), job["problems"])

        def task3(goal, items, background=(), constraints=()):
            t = task(goal, items)
            t["action"]["task"].update(background=[{"quote": x} for x in background], constraints=[{"quote": x} for x in constraints])
            return t

        def t_task_context():
            # 交辦時分清楚問題、限制與背景（框架討論紀錄第 32 輪的 U1）：背景與限制放進自己的欄就不交回；沒放進任何一欄的交回；問句只放進背景或限制的
            # 由程式整句放進項目（第 34 輪）；背景與限制只記在 job，領域 session 的第一則訊息與提煉的錨點不放（第 36 輪的 L1）；評測的紀錄記下三欄
            q = "pkg 的 alpha 最近改過。alpha 定義在哪？先不要改任何檔案。"
            fake = FakeChat(main=[task3("找 pkg 裡的 alpha 定義在哪", ["alpha 定義在哪？"], ["pkg 的 alpha 最近改過。"], ["先不要改任何檔案。"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            events, _ = turn(q, fake)
            outs = tools_of(events)
            assert not outs[0].startswith("[ERROR]"), ("背景與限制放進自己的欄：不交回", outs[0][:300])
            job = last_job()
            assert (job["items"], job["background"], job["constraints"]) == (["alpha 定義在哪？"], ["pkg 的 alpha 最近改過。"], ["先不要改任何檔案。"]), job
            first = fake.session_msgs(0)[-1]["content"]
            assert "【限制】" not in first and "【背景】" not in first and "- 先不要改任何檔案。" not in first, ("第一則訊息不放背景與限制", first[:900])
            assert "【要回答的項目】（使用者的原話；回報時 answers 照這個編號）\n1. alpha 定義在哪？\n\n【使用者的原始問題】" in first, first[:900]
            anchor = domain_session.DomainSession._anchor(job)
            assert "要回答的項目：alpha 定義在哪？" in anchor and "最近改過" not in anchor and "先不要改" not in anchor, ("錨點不放背景與限制", anchor)
            fake = FakeChat(main=[task3("找 pkg 裡的 alpha", ["alpha 定義在哪？"]),
                                  task3("找 pkg 裡的 alpha", ["alpha 定義在哪？"], ["pkg 的 alpha 最近改過。"], ["先不要改任何檔案。"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q, fake)[0])
            assert outs[0].startswith("[ERROR]") and "「pkg 的 alpha 最近改過。」、「先不要改任何檔案。」沒有放進交辦的任何一欄" in outs[0], outs[0][:400]
            assert not outs[1].startswith("[ERROR]"), "補上就過"
            q2 = "alpha 定義在哪？誰呼叫它？"
            fake = FakeChat(main=[task3("找 pkg 裡的 alpha", ["alpha 定義在哪？"], ["誰呼叫它？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q2, fake)[0])
            assert not outs[0].startswith("[ERROR]"), outs[0][:400]
            assert (last_job()["items"], last_job()["added"]) == (["alpha 定義在哪？", "誰呼叫它？"], ["誰呼叫它？"]), "問句只放進背景：程式整句放進項目"
            parsed = {"action": {"task": {"goal": "g", "background": [{"quote": "b"}], "constraints": [{"quote": "c"}], "items": [{"quote": "i"}]}}}
            rec = domain_calls.calls(agent, parsed, "[ERROR] 不行")[0]
            assert rec["background"] == ["b"] and rec["constraints"] == ["c"] and rec["items"] == ["i"], rec

        pb_book = ("# 測試手冊\n\n## 停住：讓路\n\n- 適用：X_STOP reason=wait；X_HALT\n- 說明：（測試）\n- 依據：（測試）\n\n"
                   "| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |\n|---|---|---|---|---|\n"
                   "| ① | 要它讓誰 | 事件 X_YIELD，robot={robot}，最後 1 筆 | | other、kind |\n"
                   "| ② | {①.other} 的狀態 | 事件 X_STATE，robot={①.other}，最後 2 筆 | ①.kind=parked | next |\n"
                   "| ③ | {①.other} 自己的 log | {①.other} 的 log，最後 1 行 | ①.kind=parked | |\n"
                   "| ④ | 沒有的東西 | 事件 X_NONE，robot={robot}，最後 1 筆 | | |\n\n"
                   "| 查到 | 建議的做法 |\n|---|---|\n| ①.kind=parked，② 查到 | 把 {①.other} 開走（它 {②.next}） |\n| ④ 查到 | 不會給 |\n"
                   "| 其他 | 看 {robot} 自己的 log |\n")

        # 流程卡的測試（t_flowcards、t_dictionary_real）：假的第二個系統——倉庫的訂單，名字、代碼、欄位都跟調度系統不一樣；
        # 收單那一筆的 sku 寫的是訂單的名字（跟調度系統送出那一筆的 task 一樣：欄位照地圖連到貨品，寫的卻是名字）、bins 寫要去哪幾個架位（計畫）
        fc_map, fc_card = wms_world.FC_MAP, wms_world.FC_CARD

        def handbook(name, text, root="skills_system"):
            """在技能書（root）多放一個領域 name 的手冊 → 那一份的路徑（用完 os.remove）。"""
            path = os.path.join(tmp, root, name, "HANDBOOK.md")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return path

        # 領域手冊「人問的事」的測試（t_handbook_asks、t_handbook_book）：假的第二個系統（倉庫）自己的手冊，跟「推來的事件」寫在同一本
        ask_book = (pb_book + "\n# 第二部分：人問的事\n\n這是寫法，給人看的：\n- 人會怎麼說：（這一行不讀）\n- 做法：（這一行不讀）\n\n"
                    "## 推車在哪\n- 人會怎麼說：c9 在哪；推車都在哪\n- 對象：車\n- 查得到：在哪、載著哪一張單\n- 做法：status_check wms {車}\n- 沒說是哪一個：status_check wms 全部\n\n"
                    "## 訂單揀到哪\n- 人會怎麼說：ORD_9 揀好了沒\n- 對象：訂單\n- 做法：status_check wms {訂單}\n- 沒說是哪一個：status_check wms 還沒做完的訂單\n\n"
                    "## 揀好叫我\n- 人會怎麼說：ORD_9 揀好叫我\n- 認得的字：叫我、通知我\n- 對象：訂單、架位\n- 做法：track {訂單}；remind {原話}\n\n"
                    "## 改訂單\n- 人會怎麼說：取消 ORD_9\n- 做不到：這裡只能看；請在倉庫的網頁改。\n")

        def t_handbook_asks():
            # 領域手冊「人問的事」（agent_core/domain_session/handbook.py；框架討論紀錄〈領域手冊〉第二部分）：跟排查手冊寫在同一本、各讀各的；一節幾行「- 標籤：內容」，
            # 寫錯的指出哪一節；認得的字要說到這個領域的東西才算；目錄只列跟這一句的名字有關的節；照挑的排要做什麼（好幾個名字、名單上沒有的、沒說是哪一個、兩項一樣的只做一次）
            from agent_core.retrieval import flowcards
            from agent_core.domain_session import handbook, playbook
            from agent_core.common.config import GUARDED_SKILLS
            card = flowcards.parse(fc_card, "f.md")[0][0]
            kinds, tools = handbook.words_of(card), ["status_check", "track", "remind", "docker_ctl"]
            assert kinds == {"車": "car", "訂單": "thing", "架位": "point"}, kinds
            asks, bad = handbook.parse(ask_book, "wms/HANDBOOK.md", kinds, tools)
            assert bad == [] and [(a["id"], a["name"], a["kinds"]) for a in asks] == [("1", "推車在哪", ["car"]), ("2", "訂單揀到哪", ["thing"]), ("3", "揀好叫我", ["thing", "point"]), ("4", "改訂單", [])], (bad, asks)
            assert asks[2]["do"] == [("track", "{訂單}"), ("remind", "{原話}")] and asks[2]["words"] == ["叫我", "通知我"] and asks[3]["cannot"] == "這裡只能看；請在倉庫的網頁改。" and asks[3]["do"] == []
            books, wrong = playbook.parse(ask_book, "t.md")
            assert wrong == [] and [b["title"] for b in books] == ["停住：讓路"], ("推來的事件那一部分照舊、不讀人問的事", wrong)
            assert "docker_ctl" in GUARDED_SKILLS
            for old, now, want in (("做法：status_check wms {車}", "做法：no_such wms {車}", "〈推車在哪〉：做法：「no_such」不在這個領域的技能清單"),
                                   ("做法：status_check wms {車}", "做法：docker_ctl stop {車}", "〈推車在哪〉：做法：「docker_ctl」會改變系統"),
                                   ("- 對象：車\n", "- 對象：桌子\n", "〈推車在哪〉：對象「桌子」不是這個領域名單上的（可以寫 車、訂單、架位）"),
                                   ("status_check wms {車}", "status_check wms {訂單}", "〈推車在哪〉：做法：格子「訂單」不是「對象」寫的那幾種"),
                                   ("status_check wms 全部", "status_check wms {車}", "〈推車在哪〉：沒說是哪一個：格子「車」填不出來"),
                                   ("- 沒說是哪一個：status_check wms 全部\n", "", "〈推車在哪〉：「做法」每一個都要有名字才能做：要寫「沒說是哪一個」"),
                                   ("- 做不到：這裡只能看；請在倉庫的網頁改。\n", "", "〈改訂單〉：「做法」與「做不到」要剛好寫一種"),
                                   ("## 改訂單", "## 推車在哪", "〈推車在哪〉：名稱重複"), ("## 改訂單", f"## {handbook.NONE}", f"〈{handbook.NONE}〉：名稱重複，或跟目錄最後那一行一樣"),
                                   ("- 沒說是哪一個：status_check wms 全部\n", "- 沒說是哪一個：status_check wms 全部\n- 回答要有：停在哪裡\n", "〈推車在哪〉：「- 回答要有：停在哪裡」看不懂")):
                text = ask_book.replace(old, now, 1)
                assert text != ask_book, old
                got = handbook.parse(text, "wms/HANDBOOK.md", kinds, tools)[1]
                assert any(x.startswith("wms/HANDBOOK.md" + want) for x in got), (want, got)
            # 做法寫「自己查」的一節：沒有要執行的，記 open；跟它一起寫別的做法不行
            why = "\n## 為什麼沒動\n- 人會怎麼說：c9 為什麼不走\n- 對象：車\n- 查得到：原因\n- 做法：自己查\n"
            more, bad = handbook.parse(ask_book + why, "wms/HANDBOOK.md", kinds, tools)
            assert bad == [] and [(a["open"], a["do"]) for a in more[-2:]] == [(False, []), (True, [])] and not any(a["open"] for a in asks), (bad, more[-1])
            assert any("〈為什麼沒動〉：做法寫「自己查」的，不寫「沒說是哪一個」「認得的字」" in x for x in handbook.parse(ask_book + why + "- 沒說是哪一個：status_check wms 全部\n", "wms/HANDBOOK.md", kinds, tools)[1])
            assert any("〈為什麼沒動〉：「做法」與「做不到」要剛好寫一種" in x for x in handbook.parse(ask_book + why + "- 做不到：不行。\n", "wms/HANDBOOK.md", kinds, tools)[1])
            # 認得的字：這一句說到名單上的名字，或那一節對象的字才算
            said = lambda text, *kinds: handbook.spoken(asks, text, kinds)
            assert said("訂單好了 叫 我") == [("叫我", "揀好叫我")] and said("w-1 好了通知我", "thing") == [("通知我", "揀好叫我")] and said("檔案找到了叫我") == [] and said("訂單在哪") == []
            assert said("c1 停下來叫我", "car") == [], "說的名字不是那一節的對象：不算"
            # 要它做事的那幾節（requests：請它做的、寫「做不到」的）的字只在句型站判成要它做事（doing：現在就做、之後叫我）時算——問「好了有通知我嗎？」、
            # 「不要通知我」都不算（第八十二次 e4b「S1 取消了嗎？」照提示回做不到；第一百零八次以前看那一小句是不是問句，否定的字不看）
            req = handbook.requests(asks, {"track", "remind"}.__contains__)
            assert req == {"揀好叫我", "改訂單"}, req
            assert [handbook.spoken(asks, x, ["thing"], req, doing=d) for x, d in (("w-1 好了通知我", True), ("w-1 好了有通知我嗎？", False), ("w-1 不要通知我", False))] \
                == [[("通知我", "揀好叫我")], [], []], "要它做事的字只在 doing 時算"
            assert handbook.spoken(asks, "w-1 好了有通知我嗎？", ["thing"]) == [("通知我", "揀好叫我")] \
                and handbook.spoken(asks, "w-1 好了有通知我嗎？", ["thing"], req) == [("通知我", "揀好叫我")], "沒給 requests、沒給 doing（沒有模型時列按鈕）的照舊每一節都算"
            assert not hasattr(handbook, "told"), "程式不再看那一小句是不是問句（交給句型站）"
            assert [handbook.wanted(asks[1:3], x) for x in ("揀好 叫我", "揀好了嗎？")] == [True, False] and handbook.wanted(asks[:1], "c1 在哪") and [bool(a["got"]) for a in asks] == [True, False, False, False]
            # 目錄：說到車只列車的那一節與沒寫對象的；沒說到名字全部列
            assert [a["name"] for a in handbook.menu(asks, {"car"})] == ["推車在哪", "改訂單"] and [a["name"] for a in handbook.menu(asks, {"point"})] == ["揀好叫我", "改訂單"]
            assert handbook.menu(asks, set()) == asks
            # 照挑的排要做什麼
            c1, w1, w2 = {"name": "c1", "kind": "car"}, {"name": "第一單", "kind": "thing"}, {"name": "第二單", "kind": "thing"}
            todo = lambda picks, items, found, lost=(), read=(): [(g["ask"]["name"], g["items"], [x[:2] for x in g["steps"]]) for g in handbook.plan(asks, picks, items, found, lost, read)]
            assert todo([(1, "1")], ["c1 在哪"], [c1]) == [("推車在哪", [1], [("status_check", "wms c1")])]
            assert todo([(1, "1")], ["推車都在哪"], []) == [("推車在哪", [1], [("status_check", "wms 全部")])], "沒說是哪一個"
            assert todo([(1, "1")], ["c7 在哪"], [], ["c7"]) == [("推車在哪", [1], [("status_check", "wms c7")])], "名單上沒有的照人說的填：讓技能照實說沒有，不拿別的來答"
            assert todo([(1, "2")], ["第一單 跟第 二單揀到哪"], [w1, w2]) == [("訂單揀到哪", [1], [("status_check", "wms 第一單")]), ("訂單揀到哪", [1], [("status_check", "wms 第二單")])], "說了兩個就各做一次、各一份（字和字之間有空白也算）"
            assert todo([(1, "3")], ["第一單跟第二單揀好叫我"], [w1, w2]) == [("揀好叫我", [1], [("track", "第一單"), ("track", "第二單"), ("remind", "第一單跟第二單揀好叫我")])], "做法有好幾步的不拆：後面的步驟要等前面的都做完"
            assert todo([(1, "2"), (2, "1")], ["第一單揀到哪？", "c1 在哪？"], [w1, w2, c1]) == [("訂單揀到哪", [1], [("status_check", "wms 第一單")]), ("推車在哪", [2], [("status_check", "wms c1")])]
            assert todo([(1, "2"), (2, "3")], ["第一單揀到哪？", "好了叫我"], [w1]) == [("訂單揀到哪", [1], [("status_check", "wms 第一單")]),
                                                                           ("揀好叫我", [2], [("track", "第一單"), ("remind", "好了叫我")])], "這一項沒說名字就用這一句說到的"
            assert todo([(1, "3")], ["揀好叫我"], []) == [("揀好叫我", [1], [("remind", "揀好叫我")])], "填不出來的那一步不做"
            # 做法有一步拿整句話（{原話}）的節：名單讀到了、上面沒有的名字不填進那一種的格子——不是那一種，交給那一步照實說（待辦 #201：讀不到車的名單時
            # 「tb1 電量低於 30 叫我」的 tb1 被填進 {工作包}，track 說沒有這個工作包、remind 不做）；那一種的名單讀不到的照樣填——不知道是不是，讓那一步照實說讀不到
            # （第一百零二次錨點 RMF-Q4-12：事件資料庫連不到時「S1 到第二站的時候叫我」不填，track 不做，remind 從網頁讀得到名單、只說盯不了）；對到的照填；沒有那一步的節照舊照人說的填（上面「c7 在哪」）
            assert [a["raw"] for a in asks] == [False, False, True, False], [a["raw"] for a in asks]
            every = ["car", "point", "thing"]
            assert todo([(1, "3")], ["c7 好了叫我"], [], ["c7"], every) == [("揀好叫我", [1], [("remind", "c7 好了叫我")])], "名單讀到了、上面沒有：不是訂單，不填進 {訂單}"
            assert todo([(1, "3")], ["c7 好了叫我"], [], ["c7"], ["car", "point"]) == [("揀好叫我", [1], [("track", "c7"), ("remind", "c7 好了叫我")])], "訂單的名單讀不到：照人說的填，讓 track 照實說讀不到"
            assert todo([(1, "3")], ["第一單跟 c7 好了叫我"], [w1], ["c7"], every) == [("揀好叫我", [1], [("track", "第一單"), ("remind", "第一單跟 c7 好了叫我")])], "對到的照填、對不到的交給整句"
            assert todo([(1, "1")], ["c7 在哪"], [], ["c7"], every) == [("推車在哪", [1], [("status_check", "wms c7")])], "沒有拿整句那一步的節：名單讀到了也照人說的填（技能照實說沒有）"
            assert todo([(1, "1"), (2, "1")], ["c1 在動嗎？", "還是停著？"], [c1]) == [("推車在哪", [1, 2], [("status_check", "wms c1")])], "兩項一樣的只做一次"
            assert todo([(1, "4")], ["取消第一單"], [w1]) == [("改訂單", [1], [])]
            # 沒有模型時程式照手冊列的（offer；A①，第九十三次）：同一套換到倉庫照樣列——說了認得的字只列那幾節；沒有的照名字的種類列（要它做事的要說到它的字才列、做不到的要說到它的字、
            # 自己查的不列）；沒說名字、說了對象的字的照「沒說是哪一個」；都沒有就不列
            bg = {"track", "remind"}.__contains__
            offer = lambda book, text, found: [(o["ask"]["name"], o["why"], o["steps"]) for o in handbook.offer(book, text, found, bg)]
            assert offer(asks, "c1 在哪", [c1]) == [("推車在哪", "c1 是車", [("status_check", "wms c1")])]
            assert offer(asks, "第一單揀到哪", [w1]) == [("訂單揀到哪", "第一單 是訂單", [("status_check", "wms 第一單")])], "要它做事的、做不到的沒說到它的字：不列"
            assert offer(asks, "第一單揀好叫我", [w1]) == [("揀好叫我", "說了「叫我」", [("track", "第一單"), ("remind", "第一單揀好叫我")])]
            assert offer(asks, "推車都在哪", []) == [("推車在哪", "說了「車」", [("status_check", "wms 全部")])] and offer(asks, "今天天氣如何", []) == []
            assert offer(more, "c1 為什麼不走", [c1]) == [("推車在哪", "c1 是車", [("status_check", "wms c1")])], "自己查的不列（要 AI）"
            said_cancel = handbook.parse(ask_book.replace("- 做不到：", "- 認得的字：取消\n- 對象：訂單\n- 做不到：", 1), "wms/HANDBOOK.md", kinds, tools)[0]
            assert offer(said_cancel, "取消第一單", [w1]) == [("改訂單", "說了「取消」", [])], "做不到的說到它的字：列出來（沒有要做的，呼叫端寫那一句）"
            # 名字中間有空白的（「W-1 號架」）：指令列的加引號（不加會變成兩個參數），整段交給它的（在背景跑的、原話）不加；一步一步記是第幾步
            w3, given = {"name": "第 三單", "kind": "thing"}, ["第 三單揀好叫 我"]
            assert [g["steps"] for g in handbook.plan(asks, [(1, "2"), (1, "3")], given, [w3], whole=lambda skill: skill != "status_check")] == [
                [("status_check", 'wms "第 三單"', 0)], [("track", "第 三單", 0), ("remind", "第 三單揀好叫 我", 1)]]
            # AI 寫的「問的是哪一個東西」：名單上的名字、系統說它是什麼、對象的字、像名字的、代名詞、沒寫的都算手冊管的；別的東西不算
            found = [{"name": "月台", "what": "D-1 號點", "kind": "point"}]
            found += [{"name": "北側月台", "what": "D-9 號點", "kind": "point"}]
            assert all(handbook.fits(asks, x, found + [{"name": "15 號點", "what": "點", "kind": "point"}]) for x in ("月台", "北側", "點 15", "D-1 號點", "每一張單", "第二個架位", "ord-0001", "它", "")) and not any(handbook.fits(asks, x, found) for x in ("輸送帶", "倉庫的系統"))
            # 請它做的那幾節：AI 寫的東西對不上（「好了叫我」不是東西），這一項只說到一個那一種的東西 → 照它；說到兩個、或是問的那幾節，照舊是手冊沒有（待辦 #172）——
            # 做法只有 track 的節（真的那一本〈一直看著一個工作包〉）；做法有拿整句那一步的節不對寫的東西，說到兩個也照做（兩個都追、整句交給 remind；待辦 #202）
            acts = {a["id"]: a for a in handbook.acts_of(asks, {"track", "remind"}.__contains__)}
            watch = handbook.parse(ask_book.replace("- 做法：track {訂單}；remind {原話}\n", "- 做法：track {訂單}\n- 沒說是哪一個：track 全部\n", 1), "wms/HANDBOOK.md", kinds, tools)
            assert watch[1] == [] and not watch[0][2]["raw"], watch[1]
            one, two = {"name": "第一單", "what": "訂單「第一單」", "kind": "thing"}, {"name": "第二單", "what": "訂單「第二單」", "kind": "thing"}
            took = lambda matter, item, found, book=watch[0]: handbook.accept([{"item": 1, "what": "好了叫我", "matter": matter}], book, {a["id"]: a for a in handbook.acts_of(book, bg)}, [item], found, [], "5")
            assert took("3", "幫我看第一單，好了叫我", [one]) == ([(1, "3")], ["好了叫我（這一項只說到「第一單」，照它）"]) and took("3", "第一單跟第二單好了叫我", [one, two])[0] == [(1, "5")] \
                and took("2", "第一單好了叫我", [one])[0] == [(1, "5")], "問的那幾節不替它填"
            assert took("3", "第一單跟第二單好了叫我", [one, two], asks) == ([(1, "3")], ["好了叫我"]), "拿整句話的節：不對寫的東西，說到兩個也照做"
            # 挑到拿整句話的那一節（揀好叫我）：不對 AI 寫的東西（那一步自己讀整句）；同一項收下了它，別的寫的不是東西的那一筆不算、不讓整項變成手冊沒有（待辦 #202：
            # 「任何一台車電量低於 15 都要叫我」寫成〈…條件成立時叫我〉＋〈電量與充電〉兩筆、整項開放給 AI 去翻容器）；說到別的領域的東西、明寫手冊沒有、話裡沒有要求、沒挑那一節的照舊
            pick = lambda rows, item, found=(), others=(): handbook.accept([{"item": 1, "what": w, "matter": m} for w, m in rows], asks, acts, [item], list(found), [], "5", others)
            assert pick([("任何一張單", "3"), ("揀超過 10 分鐘", "1")], "任何一張單揀超過 10 分鐘都叫我") == ([(1, "3")], ["任何一張單", "揀超過 10 分鐘（整句交給〈揀好叫我〉）"]), "量到的那一種拆法"
            assert pick([("任何一張單", "1"), ("揀超過 10 分鐘", "3")], "任何一張單揀超過 10 分鐘都叫我")[0] == [(1, "1"), (1, "3")], "對調：挑到那一節的那一筆寫的不是東西也收"
            assert pick([("揀超過 10 分鐘", "3")], "揀超過 10 分鐘都叫我")[0] == [(1, "3")] and pick([("揀超過 10 分鐘", "3")], "揀超過 10 分鐘了嗎？")[0] == [(1, "5")], "只有這一筆、寫的不是東西也收；話裡沒有要求照舊不做"
            assert pick([("第一單", "3"), ("輸送帶", "1")], "第一單好了、輸送帶停了都叫我", [one], ["輸送帶"])[0] == [(1, "3"), (1, "5")], "說到別的領域的東西：照舊手冊沒有"
            assert pick([("第一單", "3"), ("揀超過 10 分鐘", "5")], "第一單揀超過 10 分鐘叫我", [one])[0] == [(1, "3"), (1, "5")], "明寫手冊沒有的照舊"
            assert pick([("c1", "1"), ("電力", "2")], "c1 在哪、電力多少", [{"name": "c1", "what": "車「c1」", "kind": "car"}])[0] == [(1, "1"), (1, "5")], "沒挑拿整句的那一節：照舊"
            # 回答只有他說的那個名字、沒有說它怎樣：不算回答；答的是別的東西（哪一台車）、幾站，一個字也是回答
            w1 = [{"name": "第一單", "what": "訂單「第一單 兩件」", "kind": "thing"}]
            assert [handbook.only_name(x, w1) for x in ("第一單", "「第一單　兩件」。", "訂單「第一單 兩件」", "c1", "兩件", "第一單揀好了", "有。")] == [True, True, True, False, False, False, False] and not handbook.only_name("c1", [])
            assert [handbook.quoted(x, w1) for x in ("第一單 兩件」還沒揀好。", "「第一單 兩件」還沒揀好。", "第一單還沒揀好。", "月台」有車")] == ["「第一單 兩件」還沒揀好。", "「第一單 兩件」還沒揀好。", "第一單還沒揀好。", "月台」有車"], "開頭的全名少了前面那個「：補回來"
            # 真的那一本：沒有寫錯的、每一步的技能都在那個領域、都是查的或在背景跑的；排查手冊那一部分照舊讀得懂
            reg = agent.domain_registry()
            assert reg["ask_problems"] == [] and [n for n, d in reg["domains"].items() if d["asks"]] == ["repo_analysis", "rmf_dispatch"] \
                and handbook.open_only(reg["domains"]["repo_analysis"]["asks"]) and not handbook.open_only(reg["domains"]["rmf_dispatch"]["asks"]), \
                ("找檔案、讀程式的那一本只有一節通用的「自己查」（標準框架第 2 步）", reg["ask_problems"])
            real = reg["domains"]["rmf_dispatch"]
            assert all(sk in real["tools"] and sk not in GUARDED_SKILLS for a in real["asks"] for sk, _ in a["do"] + a["bare"]) and len(real["asks"]) >= 6
            assert [a["no"] for a in real["asks"] if a["raw"]] == ["RMF-Q4"], "拿整句話的節（對不到的名字不填、寫的東西不對）只有〈…條件成立時叫我〉"
            assert playbook.load(os.path.join(tmp, "skills_system"))[1] == []
            # 請它看著的那一節認得「追」：網頁上就叫「在追的」（2026-12-23 漏了，「幫我追 <工作包>」兩個模型 6 次都只查一次就結束）
            assert [[n for _, n in handbook.spoken(real["asks"], x, {"thing"})] for x in ("幫我追 WP_0815", "追蹤 WP_0815", "幫我監控 WP_0815")] == [["一直看著一個工作包，做完或出事通知我"]] * 3 and handbook.spoken(real["asks"], "WP_0815 到哪了", {"thing"}) == []

        def t_handbook_book():
            # 照手冊「人問的事」做（domain_session._book）：第一關只挑了一個領域、它的手冊有這一部分 → 領域 session 先叫 AI 挑一節（只列有關的）→ 程式照做 → AI 用一兩句回答 →
            # 程式核對、附系統查到的原文；叫 AI 兩次、不選領域、不選技能、不填參數。手冊沒有的照原來的迴圈做、AI 看到的字跟沒有手冊時一樣。假的第二個系統（倉庫）同一份程式照樣能用
            from agent_core.domain_session import handbook
            from agent_core.main_session import orchestrator
            base = os.path.join(tmp, "ask_base")
            os.makedirs(os.path.join(base, "wms"), exist_ok=True)
            cols = {"id": "seq", "ts": "at", "node": "source", "level": "sev", "code": "kind", "fields": "data", "line": "raw"}
            spec = {"title": "倉庫", "url": {"env": "WMS_WEB_URL", "default": "http://127.0.0.1:9"}, "places": wms_cfg, "track": {"flow": "訂單", "dictionary": "words.json"},
                    "events_db": {"service": {"env": "WMS_PG_SERVICE", "default": "wms_read"}, "view": "wms.journal", "columns": cols, "window_h": 2}}
            for rel, text in {"DOMAIN.md": "# 領域\n\n## 領域\n- [wms](wms/SKILLS.md)\n\n## 共用的工具\n", "wms/HANDBOOK.md": ask_book, "wms/FLOWS.md": wms_world.REMIND_CARD, "wms/MAP.md": wms_world.CART_MAP,
                              "wms/words.json": json.dumps({"topology": wms_words, "events": {}}, ensure_ascii=False), "wms/wms.service.json": json.dumps(spec, ensure_ascii=False),
                              "wms/SKILLS.md": "# wms：倉庫\n\n倉庫的訂單與推車（唯讀）。\n管的東西：訂單、架位、推車\n名單：[讀法檔](wms.service.json)\n\n## 工具\n- [status_check](../rmf_dispatch/status_check.md)\n- [track](../rmf_dispatch/track.md)\n- [remind](../rmf_dispatch/remind.md)\n"}.items():
                with open(os.path.join(base, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            reg = orchestrator.load_registry(base, agent.tools_dir)
            assert reg["problems"] == [] and reg["ask_problems"] == [] and [a["name"] for a in reg["domains"]["wms"]["asks"]] == ["推車在哪", "訂單揀到哪", "揀好叫我", "改訂單"], reg
            calls = []

            class Book:
                """照 schema 分：手冊的挑（picks）、手冊的回答（answers 只有 part、text）依序取劇本；其他交給 FakeChat。"""
                def __init__(self, picks=(), answers=(), session=()):
                    self.picks, self.answers, self.rest, self.sent = list(picks), list(answers), FakeChat(session=session), []

                def __call__(self, model=None, messages=None, format=None, **kw):
                    props = (format or {}).get("properties") or {}
                    role = "pick" if "picks" in props else "answer" if set(props) == {"answers"} else ""
                    self.sent.append((role or "其他", [dict(m) for m in messages], format))
                    if not role:
                        return self.rest(model=model, messages=messages, format=format, **kw)
                    got = (self.picks if role == "pick" else self.answers).pop(0)
                    data = ({"thought": "（測試）", "picks": [{"item": p[0], "what": (p + ("",))[2], "matter": p[1]} for p in got]} if role == "pick" else
                            {"answers": [{"part": n, "text": t} for n, t in enumerate(got, 1)]}) if not isinstance(got, str) else got
                    return {"message": {"content": data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)}, "prompt_eval_count": 1, "eval_count": 1}
            told = {"wms c1": "[PASS] c1 現在在哪（網頁的資料是 08:00:09 的）\nc1：在 D-1 號點「月台」。", "wms 第一單": "[PASS] 「第一單」走到哪（08:00:09 的）\n「第一單」：揀貨 ✓ → 還沒裝箱（已等 7 秒）",
                    "wms c7": "[ERROR] 「c7」對不到：即時狀態裡的車：c1、c3。下一步：照上面的名字再查一次。"}
            real_exec, real_bg = agent._exec_script, dict(agent.background_skills)
            agent._exec_script = lambda name, path, args, extra_env=None: calls.append((name, " ".join(args))) or told[" ".join(args)]
            agent.background_skills = {"track": lambda raw: (calls.append(("track", raw)) or f"[PASS] 開始追「{raw}」：做完、出事另外通知。", []),
                                       "remind": lambda raw: (calls.append(("remind", raw)) or "[ERROR] 沒有可以設提醒的時機。下一步：先追那一張。", [])}

            def ask(said, found=(), lost=(), items=None, home=True, other=None, whole=True, read=("car", "point", "thing"), doing=False, **script):
                ollama.chat, calls[:] = Book(**script), []
                job = domain_session.DomainSession(agent, reg).start(said, said, items or [said], home={"domain": "wms", "found": list(found), "lost": list(lost), "whole": whole, "read": list(read),
                                                                                                         "doing": doing, "other": other} if home else None)      # doing：第一關句型站判成要它做事
                return job, ollama.chat
            c1, w1 = {"name": "c1", "what": "車", "kind": "car"}, {"name": "第一單", "what": "訂單「第一單」", "kind": "thing"}
            try:
                # 挑一節 → 程式做 → 回答：叫 AI 兩次；目錄只列有關的（最後一行「手冊沒有」）、名字是什麼寫在前面；回答附原文（[PASS] 拿掉）；報告、出處照舊
                job, chat = ask("c1 在哪？", [c1], picks=[[(1, "1")]], answers=[["c1 停在 D-1 號點「月台」。"]])
                assert [r for r, _, _ in chat.sent] == ["pick", "answer"] and calls == [("status_check_cmd.py", "wms c1")], (chat.sent, calls)
                first, second = chat.sent[0][1], chat.sent[1][1]
                assert "倉庫（訂單、架位、推車）" in first[0]["content"] and "- c1 是車" in first[1]["content"] and "1. 推車在哪（對象：車；查得到：在哪、載著哪一張單；例：c9 在哪；推車都在哪）\n4. 改訂單（例：取消 ORD_9）\n5. 手冊沒有：" in first[1]["content"], first
                assert chat.sent[0][2]["properties"]["picks"]["items"]["properties"]["matter"]["enum"] == ["1", "4", "5"]
                assert "【系統照手冊查的】status_check wms c1\n[PASS] c1 現在在哪" in second[1]["content"] and second[1]["content"].endswith("月台」。\n【使用者問的】c1 在哪？"), ("他問的放最後", second)
                assert job["status"] == "done" and job["domains"] == ["wms"] and len(job["steps"]) == 1 and job["problems"] == {}
                assert job["book"]["reply"] == "c1 停在 D-1 號點「月台」。\n> c1 現在在哪（網頁的資料是 08:00:09 的）\n> c1：在 D-1 號點「月台」。" and job["book"]["said"] == "c1 停在 D-1 號點「月台」。", job["book"]
                assert [(a["item"], a["status"], a["refs"]) for a in job["answers"]] == [(1, "answered", [f"#{job['steps'][0]['result_ids'][0]}"])] and "照手冊〈推車在哪〉做" in job["result"]["report"]
                assert domain_calls.book(job) == {"asks": ["推車在哪"], "none": "", "listed": ["推車在哪", "改訂單"], "thought": "（測試）", "dropped": [], "said": "c1 停在 D-1 號點「月台」。"}
                store = JobStore(os.path.join(tmp, "logs", "domain_jobs"))
                with open(store.path(job["id"], "calls.jsonl"), encoding="utf-8") as f:
                    assert [json.loads(x)["role"] for x in f] == ["pick", "answer"]
                # 寫了結果裡沒有的數字：附原因交回一次；還是沒有就不給人看 AI 寫的、只給系統查到的
                job, chat = ask("第一單揀好了沒", [w1], picks=[[(1, "2")]], answers=[["還沒，等了 99 秒。"], ["還沒裝箱，已等 7 秒。"]])
                assert [r for r, _, _ in chat.sent] == ["pick", "answer", "answer"] and "99" in chat.sent[2][1][-1]["content"] and job["book"]["reply"].startswith("還沒裝箱，已等 7 秒。\n> 「第一單」走到哪"), (chat.sent[-1][1][-1], job["book"])
                job, _ = ask("第一單揀好了沒", [w1], picks=[[(1, "2")]], answers=[["等了 99 秒。"], ["等了 98 秒。"]])
                assert job["book"]["reply"].startswith("系統查到的：\n> 「第一單」走到哪") and job["book"]["said"] == "" and domain_calls.book(job)["dropped"] and "98" not in job["result"]["report"], job["book"]
                # 只回了他說的那個名字、沒有說它怎樣：也附原因交回一次
                job, chat = ask("第一單揀好了沒", [w1], picks=[[(1, "2")]], answers=[["訂單「第一單」。"], ["還沒裝箱。"]])
                assert [r for r, _, _ in chat.sent] == ["pick", "answer", "answer"] and "只寫了名字" in chat.sent[2][1][-1]["content"] and job["book"]["said"] == "還沒裝箱。", (chat.sent[-1][1][-1], job["book"])
                # 問了兩個：一個一份、各答各的（一份裡放兩個，小的模型只答第一個）；沒過核對的那一份只給系統查到的，另一份照給
                w2 = {"name": "第二單", "what": "訂單「第二單」", "kind": "thing"}
                told["wms 第二單"] = "[PASS] 「第二單」走到哪（08:00:09 的）\n「第二單」：還沒揀貨"
                job, chat = ask("第一單跟第二單呢", [w1, w2], picks=[[(1, "2")]], answers=[["第一單還沒裝箱。", "第二單還沒揀貨。"]])
                assert [r for r, _, _ in chat.sent] == ["pick", "answer"] and [p.split("\n")[0] for p in job["book"]["reply"].split("\n\n")] == ["第一單還沒裝箱。", "第二單還沒揀貨。"] and len(job["answers"]) == 1, (chat.sent[-1][1][-1], job["book"])
                assert domain_session.book_asks(job) == domain_calls.book(job)["asks"] == ["訂單揀到哪"] and "照手冊〈訂單揀到哪〉做" in job["result"]["report"], "兩份同一節：名稱只寫一次"
                job, _ = ask("第一單跟第二單呢", [w1, w2], picks=[[(1, "2")]], answers=[["第一單還沒裝箱。", "還要 99 秒。"], ["第一單還沒裝箱。", "還要 98 秒。"]])
                assert [p.split("\n")[0] for p in job["book"]["reply"].split("\n\n")][1] == "系統查到的：" and "「第二單」：還沒揀貨" in job["book"]["reply"], job["book"]
                # 兩份都要做同一步：只做一次
                job, _ = ask("第一單呢，揀好叫我", [w1], picks=[[(1, "2"), (1, "3")]], answers=[["第一單還沒裝箱。"]])
                assert calls == [("status_check_cmd.py", "wms 第一單"), ("track", "第一單"), ("remind", "第一單呢，揀好叫我")], calls
                job, _ = ask("第一單呢", [w1], items=["第一單呢", "它呢"], picks=[[(1, "2"), (2, "2")]], answers=[["第一單還沒裝箱。"]])
                assert calls == [("status_check_cmd.py", "wms 第一單")] and len(job["book"]["parts"]) == 1, (calls, job["book"])
                # 做不到的：不查、不叫 AI 回答
                # 要它做事的那幾節的字只在第一關的句型站判成要它做事時寫「是〈…〉的說法」（交辦單的 doing；第八十二次 e4b「S1 取消了嗎？」照它回做不到）
                for text, hint in (("第一單揀好通知我", True), ("第一單揀好了有通知我嗎？", False)):
                    job, chat = ask(text, [w1], picks=[[(1, "2")]], answers=[["還沒裝箱。"]], doing=hint)
                    assert ("「通知我」是〈揀好叫我〉的說法" in chat.sent[0][1][1]["content"]) == hint, (text, chat.sent[0][1][1]["content"])
                job, chat = ask("取消第一單", [w1], picks=[[(1, "4")]])
                assert [r for r, _, _ in chat.sent] == ["pick"] and calls == [] and job["book"]["reply"] == "現在做不到：這裡只能看；請在倉庫的網頁改。" and domain_session.cannot_items(job) == [("取消第一單", job["book"]["reply"])], job["book"]
                # 名單上沒有的：照人說的查，技能說對不到 → 程式照它說的原因寫、不問 AI（給它看錯誤訊息會照人問的話編），不拿別的來答；寫給 AI 的「下一步」不給人看
                job, chat = ask("c7 在哪？", lost=["c7"], picks=[[(1, "1")]])
                assert calls == [("status_check_cmd.py", "wms c7")] and [r for r, _, _ in chat.sent] == ["pick"] and job["book"]["reply"] == job["book"]["said"] == "查不到。「c7」對不到：即時狀態裡的車：c1、c3。" \
                    and job["answers"][0]["status"] == "not_found", job["book"]
                # 說了兩個、一個對不到：查得到的照答，對不到的照技能說的原因寫
                job, _ = ask("c1 跟 c7 在哪？", [c1], lost=["c7"], items=["c1 跟 c7 在哪？"], picks=[[(1, "1")]], answers=[["c1 在月台。"]])
                assert calls == [("status_check_cmd.py", "wms c1"), ("status_check_cmd.py", "wms c7")] and [p.split("\n")[0] for p in job["book"]["reply"].split("\n\n")] == ["c1 在月台。", "查不到。「c7」對不到：即時狀態裡的車：c1、c3。"], (calls, job["book"]["reply"])
                # 請它做的有一步沒做成：程式說沒有做成與原因，不問 AI（它常說成設好了）；做成的那一步附著
                job, chat = ask("第一單揀好叫我", [w1], picks=[[(1, "3")]])
                assert calls == [("track", "第一單"), ("remind", "第一單揀好叫我")] and [r for r, _, _ in chat.sent] == ["pick"] \
                    and job["book"]["reply"] == "沒有做成。沒有可以設提醒的時機。\n> 開始追「第一單」：做完、出事另外通知。", job["book"]["reply"]
                # 前一步沒做成，後面的不做
                agent.background_skills["track"] = lambda raw: (calls.append(("track", raw)) or "[ERROR] 沒有這一張。下一步：換名字。", [])
                job, _ = ask("第一單揀好叫我", [w1], picks=[[(1, "3")]])
                assert calls == [("track", "第一單")] and job["book"]["reply"] == "沒有做成。沒有這一張。", (calls, job["book"])
                # 整句交給 remind 的那一節、說了名單上沒有的名字（待辦 #201；第一百零二次）：訂單的名單讀到了 → 不是訂單，track 不做、整句交給 remind 照實說；
                # 訂單的名單讀不到 → 不知道是不是，照人說的填，讓 track 照實說（錨點 RMF-Q4-12：事件資料庫連不到時 track 說讀不到；不填的話 remind 從網頁讀得到名單、只說盯不了）
                job, _ = ask("c7 好了叫我", lost=["c7"], picks=[[(1, "3")]])
                assert calls == [("remind", "c7 好了叫我")] and job["book"]["reply"] == "沒有做成。沒有可以設提醒的時機。", (calls, job["book"])
                job, _ = ask("c7 好了叫我", lost=["c7"], picks=[[(1, "3")]], whole=False, read=["car", "point"])
                assert calls == [("track", "c7")] and job["book"]["reply"] == "沒有做成。沒有這一張。", (calls, job["book"])
                # 都做成的（請它做的事：每一步都在背景跑）：系統直接說做了什麼、還要按什麼，不叫 AI（它會說成已經設好了、或正在等）；技能寫給 AI 的「使用者」換成「你」
                agent.background_skills = {"track": lambda raw: ("[PASS] 開始追。", []), "remind": lambda raw: ("[PASS] 問使用者：對嗎？——使用者按了才開始等。", [])}
                job, chat = ask("第一單揀好叫我", [w1], picks=[[(1, "3")]])
                assert [r for r, _, _ in chat.sent] == ["pick"] and len(job["steps"]) == 2 and job["answers"][0]["status"] == "answered" \
                    and job["book"]["reply"] == job["book"]["said"] == "開始追。\n問你：對嗎？——你按了才開始等。", job["book"]
                # 兩件都要先做同一步（追）：做一次、也只寫一次；那一步沒做成的，兩件都做不了，也只寫一次
                pair = dict(items=["第一單揀好叫我", "裝好也叫我"], picks=[[(1, "3"), (2, "3")]])
                agent.background_skills["remind"] = lambda raw: (f"[PASS] 問使用者：{raw}？", [])
                job, _ = ask("第一單揀好叫我，裝好也叫我", [w1], **pair)
                assert job["book"]["reply"] == "開始追。\n問你：第一單揀好叫我？\n\n問你：裝好也叫我？" and len(job["steps"]) == 3, job["book"]["reply"]
                agent.background_skills["track"] = lambda raw: ("[ERROR] 沒有這一張。下一步：換名字。", [])
                job, _ = ask("第一單揀好叫我，裝好也叫我", [w1], **pair)
                assert job["book"]["reply"] == job["book"]["said"] == "沒有做成。沒有這一張。" and len(job["steps"]) == 1, job["book"]
                agent.background_skills["track"] = lambda raw: ("[PASS] 開始追。", [])
                # 一句裡一件問的、一件請它做的：問的那一件才叫 AI 回答
                job, chat = ask("第一單呢，揀好叫我", [w1], picks=[[(1, "2"), (1, "3")]], answers=[["第一單還沒裝箱。"]])
                assert [r for r, _, _ in chat.sent] == ["pick", "answer"] and chat.sent[1][2]["properties"]["answers"]["maxItems"] == 1 \
                    and [p.split("\n")[0] for p in job["book"]["reply"].split("\n\n")] == ["第一單還沒裝箱。", "開始追。"], job["book"]
                # 又說到別的領域管的東西：寫明那是哪裡管的；問的還是這一邊的照答，問的是那個東西就當手冊沒有（不拿車的位置答它的馬達）
                belt = {"words": ["馬達"], "text": "「馬達」是別的地方管的"}
                job, chat = ask("馬達修好了，c1 在哪？", [c1], other=belt, picks=[[(1, "1", "c1")]], answers=[["c1 在月台。"]])
                assert "- c1 是車\n- 「馬達」是別的地方管的" in chat.sent[0][1][1]["content"] and job["book"]["said"] == "c1 在月台。", (chat.sent[0][1][1]["content"], job["book"])
                job, _ = ask("c1 的馬達還好嗎？", [c1], other=belt, picks=[[(1, "1", "c1 的馬達")]])
                assert job["book"]["none"].startswith("手冊沒有：c1 的馬達（手冊沒有管這個東西）") and calls == [], job["book"]
                job, _ = ask("c1 在哪？它的馬達呢？", [c1], items=["c1 在哪？", "它的馬達呢？"], other=belt, picks=[[(1, "1", "c1"), (2, "1", "c1")]])          # 那一項只說到馬達：不拿車的位置答
                assert job["book"]["none"].startswith("手冊沒有：c1、c1（手冊沒有管這個東西）") and calls == [], job["book"]
                # 只是問，AI 多挑了請它做的那一節：話裡沒有「認得的字」就不做，問的照答；只挑了請它做的：當成手冊沒有
                agent.background_skills["track"] = lambda raw: (calls.append(("track", raw)) or "[PASS] 開始追。", [])
                job, _ = ask("第一單裝箱了嗎？", [w1], picks=[[(1, "2"), (1, "3")]], answers=[["第一單還沒裝箱。"]])
                assert [p["ask"] for p in job["book"]["parts"]] == ["訂單揀到哪"] and calls == [("status_check_cmd.py", "wms 第一單")] and any("話裡沒有要求" in x for x in job["book"]["whats"]), (calls, job["book"])
                job, _ = ask("第一單揀好叫我", [w1], picks=[[(1, "3", "第一單"), (1, "3", "揀好")]])            # 同一節寫了兩筆、有一筆不是東西：照有一筆對的做
                assert [p["ask"] for p in job["book"]["parts"]] == ["揀好叫我"] and job["book"]["none"] == "", job["book"]
                calls.clear()
                job, _ = ask("第一單裝箱了嗎？", [w1], picks=[[(1, "3")]])
                assert job["book"]["none"].startswith("手冊沒有：（話裡沒有要求）") and job["book"]["parts"] == [] and calls == [], job["book"]
                # 問的東西手冊沒有管（AI 自己寫的那一欄）：不管它挑了哪一節，照原來的做；漏挑的那一項沒說名字，跟前一項同一節
                job, _ = ask("輸送帶上有幾件？", picks=[[(1, "2", "輸送帶")]])
                assert job["book"]["none"].startswith("手冊沒有：輸送帶（手冊沒有管這個東西）") and job["book"]["reply"] == "" and calls == [], job["book"]
                job, chat = ask("c1 在動嗎？還是停著？", [c1], items=["c1 在動嗎？", "還是停著？"], picks=[[(1, "1", "c1")]], answers=[["c1 停在月台。"]])
                assert [r for r, _, _ in chat.sent] == ["pick", "answer"] and len(job["book"]["parts"]) == 1 and job["book"]["parts"][0]["items"] == [1, 2] and [a["status"] for a in job["answers"]] == ["answered"] * 2, job["book"]
                # 一句兩件事：兩份各一段；漏挑一項、那一項自己說了名字的再問一次
                job, chat = ask("c1 在哪？第一單呢？", [c1, w1], items=["c1 在哪？", "第一單呢？"], picks=[[(1, "1")], [(1, "1"), (2, "2")]], answers=[["c1 在月台。", "第一單還沒裝箱。"]])
                assert [r for r, _, _ in chat.sent] == ["pick", "pick", "answer"] and "第 2 項沒有挑" in chat.sent[1][1][-1]["content"] and [p.split("\n")[0] for p in job["book"]["reply"].split("\n\n")] == ["c1 在月台。", "第一單還沒裝箱。"], job["book"]
                # 手冊沒有、挑不出來：照原來的迴圈做，AI 看到的字跟沒有手冊時一模一樣；什麼都沒做
                plain = ask("c1 的輪子是什麼牌子？", home=False)[1].sent[0][1]
                for script in ({"picks": [[(1, "5")]]}, {"picks": ["不是 JSON", "也不是"]}):
                    job, chat = ask("c1 的輪子是什麼牌子？", [c1], **script)
                    rest = [m for r, m, _ in chat.sent if r == "其他"]
                    assert rest and rest[0] == plain and job["book"]["none"] and job["book"]["reply"] == "" and calls == [] and domain_calls.book(job)["asks"] == [], (job["book"], rest[0][-1]["content"][:300], plain[-1]["content"][:300])
                # 照手冊查了卻沒拿到（讀不到、連不到）：真的不行就開放——做過的那一步與原因留在對話裡，照原來的迴圈接著找（2026-12-23 維運題：事件資料庫沒開就回「查不到」，
                # 「一直沒有開始，查一下原因」以前改看網頁答得出來）。名單整份讀不到時，上面沒有的名字也一樣：不能說沒有
                told["wms 第三單"] = told["wms c3"] = "[ERROR] 要讀事件資料庫，讀不到：OperationalError。下一步：把這個原因照實告訴使用者。"
                c3 = {"name": "c3", "what": "車", "kind": "car"}
                for said, given, n in (("第三單呢", {"lost": ["第三單"], "whole": False}, "2"), ("c3 在哪？", {"found": [c3]}, "1"), ("c3 在哪？跟 c1 呢", {"found": [c3, c1]}, "1")):
                    plain = ask(said, home=False)[1].sent[0][1]
                    job, chat = ask(said, picks=[[(1, n)]], answers=[["不該叫到"]], session=[{"thought": "（測試）", "state": "domains", "domains": ["wms"], "skill": "", "answers": [], "reply": ""}], **given)
                    sent = [m for r, m, _ in chat.sent if r == "其他"]
                    first = [m["content"].split("\n\n[harness state]")[0] for m in plain]
                    assert [r for r, _, _ in chat.sent][:2] == ["pick", "其他"] and [m["content"] for m in sent[0]][:len(plain)] == first and "讀不到：OperationalError" in sent[0][len(plain)]["content"] \
                        and "改照技能清單自己查" in sent[0][-1]["content"] and "技能清單" in sent[1][-1]["content"], (said, sent[0][len(plain):])
                    assert job["book"]["none"].startswith("照手冊〈") and "沒有拿到" in job["book"]["none"] and job["book"]["reply"] == "" and job["book"]["parts"] == [] and job["steps"][0]["status"] == "ERROR" \
                        and domain_calls.book(job)["asks"] == [], job["book"]
                # 整個系統連不到（網頁沒開）：直接照實說，不去別的地方翻、不叫 AI 回答；兩件都問的只說一次。程式認的字跟 status.py 寫的一樣
                from agent_core.retrieval import status as status_mod
                from agent_core.common.config import DOMAIN_UNREACHABLE_MARKS
                with open(status_mod.__file__, encoding="utf-8") as f:
                    assert DOMAIN_UNREACHABLE_MARKS[1] in f.read()
                told["wms c3"] = told["wms c1"] = f"[ERROR] {DOMAIN_UNREACHABLE_MARKS[1]} http://x:1：網頁沒開，或位址不對（/api：Connection refused）。下一步：把這個原因照實告訴使用者。"
                for said, given in (("c3 在哪？", {"found": [c3]}), ("c3 在哪？跟 c1 呢", {"found": [c3, c1]})):
                    job, chat = ask(said, picks=[[(1, "1")]], **given)
                    assert [r for r, _, _ in chat.sent] == ["pick"] and job["status"] == "done" and job["book"]["reply"] == "查不到。讀不到網頁 http://x:1：網頁沒開，或位址不對（/api：Connection refused）。" \
                        and job["book"]["none"] == "" and list(job["unreachable"]) == ["wms"] and domain_calls.book(job)["asks"] == ["推車在哪"], (said, [r for r, _, _ in chat.sent], job["book"])
                # 問了兩件不同的事、第一件就連不到：第二件不用再試（只去連了一次），算在說了連不到的那一份裡
                job, chat = ask("c3 在哪？第三單呢？", items=["c3 在哪？", "第三單呢？"], picks=[[(1, "1"), (2, "2")]], found=[c3], lost=["第三單"], whole=False)
                assert len(calls) == 1 and [r for r, _, _ in chat.sent] == ["pick"] and [p["items"] for p in job["book"]["parts"]] == [[1, 2]] and job["book"]["reply"].count("讀不到網頁") == 1, (calls, job["book"])
                # 手冊寫了「自己查」的那一節：什麼都不做，AI 看到的字跟沒有手冊時一樣；排在別的節一起挑的也是
                with open(os.path.join(base, "wms", "HANDBOOK.md"), "w", encoding="utf-8") as f:
                    f.write(ask_book + "\n## 為什麼沒動\n- 人會怎麼說：c9 為什麼不走\n- 對象：車\n- 查得到：原因\n- 做法：自己查\n")
                reg = orchestrator.load_registry(base, agent.tools_dir)
                assert reg["ask_problems"] == [] and reg["domains"]["wms"]["asks"][-1]["open"], reg["ask_problems"]
                plain = ask("c1 為什麼不走？", home=False)[1].sent[0][1]
                for rows in ([(1, "5")], [(1, "1"), (1, "5")]):
                    job, chat = ask("c1 為什麼不走？", [c1], picks=[rows])
                    assert "5. 為什麼沒動（對象：車；查得到：原因；例：c9 為什麼不走）\n6. 手冊沒有：" in chat.sent[0][1][1]["content"] and chat.sent[1][1] == plain and calls == [] \
                        and job["book"]["none"] == "手冊〈為什麼沒動〉寫自己查" and domain_calls.book(job)["asks"] == [], (job["book"], chat.sent[0][1][1]["content"])
                # 手冊有寫錯的地方：領域照列、這一部分不用
                with open(os.path.join(base, "wms", "HANDBOOK.md"), "w", encoding="utf-8") as f:
                    f.write(ask_book.replace("status_check wms {車}", "no_such {車}"))
                broken = orchestrator.load_registry(base, agent.tools_dir)
                assert broken["problems"] == [] and broken["domains"]["wms"]["asks"] == [] and broken["ask_problems"] == ["wms/HANDBOOK.md〈推車在哪〉：做法：「no_such」不在這個領域的技能清單"], broken["ask_problems"]
            finally:
                agent._exec_script, agent.background_skills = real_exec, real_bg

        def pb_rows():
            """排查手冊的測試的紀錄（標準的七欄，編號照時間）：amr_08 停著（第 1 筆）、amr_07 要讓它（第 2 筆）、停住兩次（第 3、5 筆），中間 amr_07 又要讓一台在動的。"""
            return ev_rows([(100.0, "x.event", "X_STATE", {"robot": "amr_08", "prev": "RUNNING", "next": "STANDBY"}),
                            (101.0, "x.event", "X_YIELD", {"robot": "amr_07", "other": "amr_08", "kind": "parked"}),
                            (105.0, "x.event", "X_STOP", {"robot": "amr_07", "reason": "wait"}),
                            (106.0, "x.event", "X_YIELD", {"robot": "amr_07", "other": "amr_09", "kind": "moving"}),
                            (107.0, "x.event", "X_STOP", {"robot": "amr_07", "reason": "wait"})])

        def t_playbook():
            # 排查手冊（框架討論紀錄第 2 節〈第 28 步：排查手冊的初稿（定案）〉；第一百二十四次之十三起每一步用技能 event_log 的讀法）：手冊是一份人看得懂的 .md
            # （一類事件一節、查法表與建議表），通用的骨架照表查——對上問的那一筆、照列的順序讀那一筆之前（含）對得上的最後幾筆（代碼、欄位=值），後面的列用前面記下的值、
            # 條件沒對上不查；要看對象自己的 log 的列照實寫請值班的人看（不讀、算沒有查到）；建議有條件的對上了＝查到原因；寫錯的地方指出哪一節哪一列；
            # 技能書裡的手冊每一節都讀得懂（寫到的代碼照字典核對在 t_dictionary_real）
            from agent_core.domain_session import playbook
            books, problems = playbook.parse(pb_book, "t.md")
            assert problems == [] and [b["title"] for b in books] == ["停住：讓路"], problems
            book = books[0]
            assert book["explain"] == "（測試）", ("讀得到「- 說明：」", book["explain"])
            assert book["applies"] == [{"code": "X_STOP", "where": {"reason": "wait"}}, {"code": "X_HALT", "where": {}}], book["applies"]
            assert playbook.matches(book, "X_STOP", {"reason": "wait"}) and playbook.matches(book, "X_HALT", {}) and not playbook.matches(book, "X_STOP", {"reason": "go"})
            rows = pb_rows()
            db = FakeEvents(rows, len(rows))
            got = playbook.run_book(book, {"robot": "amr_07", "reason": "wait"}, db, rows[2])
            assert got["settled"] and got["advice"] == ["把 amr_08 開走（它 STANDBY）"], got["advice"]
            text = "\n".join(got["lines"])
            assert "① 要它讓誰：\n編號 2　" in text and "kind=moving" not in text, ("那一筆之前最後一筆", text)
            assert "② amr_08 的狀態：\n編號 1　" in text and "④ 沒有的東西：查過、沒有" in text, text
            assert "③ amr_08 自己的 log：這一步要看 amr_08 自己的 log；系統的事件紀錄裡沒有、沒有技能讀得到，請值班的人看\n④" in text \
                and [x["found"] for x in got["steps"]] == [True, True, False, False], ("車自己的 log：照實說、不讀、算沒有查到", text, got["steps"])
            reads = [(c[1]["codes"], c[1]["where"], c[1]["upto"], c[1]["last"]) for c in db.calls]
            assert reads == [(["X_YIELD"], {"robot": "amr_07"}, 3, 1), (["X_STATE"], {"robot": "amr_08"}, 3, 2), (["X_NONE"], {"robot": "amr_07"}, 3, 1)], \
                ("每一步照代碼、欄位=值（後面的列用前面記下的值）、那一筆之前、最後幾筆讀；車自己的 log 那一步不讀", reads)
            later = playbook.run_book(book, {"robot": "amr_07", "reason": "wait"}, db, rows[4])
            assert not later["settled"] and later["advice"] == ["看 amr_07 自己的 log"] and "amr_08 的狀態" not in "\n".join(later["lines"]), ("條件沒對上：不查、給其他", later)
            handbook("test", pb_book, "pb_skills")
            res = playbook.run(rows[2], db, os.path.join(tmp, "pb_skills"))
            assert res["settled"] and res["titles"] == ["停住：讓路"] and res["lines"] == got["lines"], res
            assert res["causes"] == [{"title": "停住：讓路", "explain": "（測試）", "advice": ["把 amr_08 開走（它 STANDBY）"]}], ("查到原因：說明與對上的做", res["causes"])
            assert playbook.run(rows[4], db, os.path.join(tmp, "pb_skills"))["causes"] == [], "沒查到原因：沒有 causes"
            assert playbook.run(dict(rows[2], code="X_OTHER"), db, os.path.join(tmp, "pb_skills")) is None
            bad = pb_book.replace("事件 X_YIELD，robot={robot}，最後 1 筆", "事件 X_YIELD，robot={robot}")
            assert playbook.parse(bad, "t.md")[1][0].startswith("〈停住：讓路〉查法第 ① 列：查哪裡「事件 X_YIELD，robot={robot}」看不懂"), playbook.parse(bad, "t.md")
            assert playbook.parse(pb_book.replace("①.kind=parked，② 查到", "①.kind 是 parked"), "t.md")[1][0].startswith("〈停住：讓路〉建議「①.kind 是 parked」：條件")
            real, bad = playbook.load(os.path.join(tmp, "skills_system"))
            assert bad == [] and len(real) >= 6, bad
            assert all(any(a["kind"] == "查（固定）" for a in b["advice"]) for b in real), [b["title"] for b in real]

        def t_playbook_options():
            # 建議表的四欄（框架討論紀錄第 4 節〈建議帶著 AI 去查與做（草案）〉第 1 步）：查到｜種類｜建議｜怎麼做——種類是做、查（固定）、查（開放）；
            # 查（固定）的怎麼做跟查法表的查哪裡同一種寫法、查（開放）要寫範圍、查到、最多幾步與技能、做可以寫動手前、步驟、做完核對、復原；值照記下的填好；
            # 給人的建議與「手冊查到原因」只看做；選項照順序編號；舊的兩欄都讀成做、結果不變；寫錯指出哪一列
            from agent_core.domain_session import playbook
            head = pb_book.split("| 查到 | 建議的做法 |")[0]
            book4 = head + ("| 查到 | 種類 | 建議 | 怎麼做 |\n|---|---|---|---|\n"
                            "| ①.kind=parked，② 查到 | 做 | 把 {①.other} 開走（它 {②.next}） | 動手前：{①.other} 還停著；步驟：在網頁上派它走；做完核對：{robot} 開始動 |\n"
                            "| ①.kind=parked | 查（固定） | 看 {①.other} 自己的 log | {①.other} 的 log，最後 2 行 |\n"
                            "| ①.kind=parked | 查（開放） | 找 {①.other} 為什麼停下來 | 範圍：事件、{①.other} 的 log；查到：X_CANCEL、reason=cancelled；最多 6 步；"
                            "技能：find_lines、view_file |\n"
                            "| 其他 | 做 | 看 {robot} 自己的 log | |\n")
            books, problems = playbook.parse(book4, "t.md")
            assert problems == [] and [a["kind"] for a in books[0]["advice"]] == ["做", "查（固定）", "查（開放）", "做"], problems
            rows = pb_rows()
            db = FakeEvents(rows, len(rows))
            got = playbook.run_book(books[0], {"robot": "amr_07", "reason": "wait"}, db, rows[2])
            assert got["settled"] and got["advice"] == ["把 amr_08 開走（它 STANDBY）"], ("只有做進給人的建議", got["advice"])
            do, fixed, open_ = got["options"]
            assert do == {"kind": "做", "say": "把 amr_08 開走（它 STANDBY）",
                          "do": {"動手前": "amr_08 還停著", "步驟": "在網頁上派它走", "做完核對": "amr_07 開始動"}}, do
            assert fixed == {"kind": "查（固定）", "say": "看 amr_08 自己的 log", "source": {"log": "amr_08", "last": 2}}, fixed
            assert open_ == {"kind": "查（開放）", "say": "找 amr_08 為什麼停下來", "open": {"scope": "事件、amr_08 的 log", "found": ["X_CANCEL", "reason=cancelled"],
                                                                              "max": 6, "skills": ["find_lines", "view_file"]}}, open_
            later = playbook.run_book(books[0], {"robot": "amr_07", "reason": "wait"}, db, rows[4])
            assert not later["settled"] and later["options"] == [{"kind": "做", "say": "看 amr_07 自己的 log", "do": {}}], ("條件沒對上：給其他", later["options"])
            only_find = book4.replace("| ①.kind=parked，② 查到 | 做 |", "| ①.kind=parked，② 查到 | 查（固定） |").replace(
                "動手前：{①.other} 還停著；步驟：在網頁上派它走；做完核對：{robot} 開始動", "事件 X_STATE，robot={①.other}，最後 1 筆")
            got = playbook.run_book(playbook.parse(only_find, "t.md")[0][0], {"robot": "amr_07", "reason": "wait"}, db, rows[2])
            assert not got["settled"] and got["advice"] == [] and len(got["options"]) == 3, ("只有查的對上：還不算查到原因", got)
            old = playbook.run_book(playbook.parse(pb_book, "t.md")[0][0], {"robot": "amr_07", "reason": "wait"}, db, rows[2])
            assert old["options"] == [{"kind": "做", "say": "把 amr_08 開走（它 STANDBY）", "do": {}}] and old["advice"] == ["把 amr_08 開走（它 STANDBY）"], old
            handbook("test", book4, "pb4_skills")
            res = playbook.run(rows[2], db, os.path.join(tmp, "pb4_skills"))
            assert [(o["id"], o["kind"]) for o in res["options"]] == [("S1", "做"), ("S2", "查（固定）"), ("S3", "查（開放）")], res["options"]
            for bad, want in (("| 查（開放） | 找 {①.other} 為什麼停下來 |", "種類「查（亂寫）」看不懂"),
                              ("{①.other} 的 log，最後 2 行 |", "查哪裡「{①.other} 的 log」看不懂"),
                              ("最多 6 步；", "查（開放）要寫"), ("步驟：在網頁上派它走", "「步驟在網頁上派它走」看不懂")):
                text = {"種類「查（亂寫）」看不懂": book4.replace(bad, "| 查（亂寫） | 找 {①.other} 為什麼停下來 |"),
                        "查哪裡「{①.other} 的 log」看不懂": book4.replace(bad, "{①.other} 的 log |"),
                        "查（開放）要寫": book4.replace(bad, ""),
                        "「步驟在網頁上派它走」看不懂": book4.replace(bad, "步驟在網頁上派它走")}[want]
                errs = playbook.parse(text, "t.md")[1]
                assert errs and errs[0].startswith("〈停住：讓路〉建議「") and want in errs[0], (want, errs)

        def pick_rows():
            """固定查法的測試的紀錄：排查手冊的那幾筆，加上問的那一筆之後 amr_08 的狀態又變了（第 6 筆，不算）。"""
            return pb_rows() + ev_rows([(108.0, "x.event", "X_STATE", {"robot": "amr_08", "prev": "STANDBY", "next": "RUNNING"})], first=6)

        def t_playbook_look():
            # 照一個「查（固定）」的選項查（第 2 步；第一百二十四次之十三起用技能 event_log 的讀法）：問的那一筆之前的最後 N 筆；已經在已知裡的不重複放
            # （寫明幾行已經在已知裡）；都沒有寫查過、沒有；要看對象自己的 log 的照實寫請值班的人看（不讀）
            from agent_core.domain_session import playbook
            rows = pick_rows()
            db = FakeEvents(rows, len(rows))
            opt = {"id": "S2", "kind": "查（固定）", "say": "看 amr_08 自己的 log 更早的紀錄", "source": {"log": "amr_08", "last": 3}}
            assert playbook.look(opt, db, rows[2]) == {"lines": ["【固定查法】S2 看 amr_08 自己的 log 更早的紀錄：這一步要看 amr_08 自己的 log；系統的事件紀錄裡沒有、"
                                                                "沒有技能讀得到，請值班的人看"], "found": 0} and db.calls == [], ("車自己的 log：照實說、不讀", db.calls)
            ev = {"id": "S3", "kind": "查（固定）", "say": "看 amr_08 的狀態", "source": {"code": ["X_STATE"], "where": {"robot": "amr_08"}, "last": 1}}
            got = playbook.look(ev, db, rows[2])
            assert got["found"] == 1 and got["lines"][1].startswith("編號 1　") and "X_STATE robot=amr_08 prev=RUNNING" in got["lines"][1], ("那一筆之後的（編號 6）不算", got)
            assert playbook.look(ev, db, rows[2], skip={"編號 1"}) == {"lines": ["【固定查法】S3 看 amr_08 的狀態：（另外 1 行已經在已知裡）"], "found": 0}
            none = dict(ev, source={"code": ["X_NONE"], "where": {}, "last": 1})
            assert playbook.look(none, db, rows[2]) == {"lines": ["【固定查法】S3 看 amr_08 的狀態：查過、沒有"], "found": 0}

        def ev_rows(spec, first=1):
            """[(秒, 程式, 代碼, {欄位})] → 標準七欄的紀錄（編號從 first 照順序；時間從本機時區的 2026-01-02 03:30:00 起算，給人看的時間跟著本機）。"""
            from datetime import datetime, timedelta
            start = datetime(2026, 1, 2, 3, 30).astimezone()
            return [{"id": k, "ts": (start + timedelta(seconds=s)).isoformat(), "node": node, "level": "info", "code": code, "fields": fs,
                     "line": " ".join([code] + [f"{a}={b}" for a, b in fs.items()])} for k, (s, node, code, fs) in enumerate(spec, first)]

        def slow_rows():
            """照 S1 的樣子（問轉推的規則 1）：amr_07 三次沒有計畫、改用保底速度，前兩次 1 秒、7 秒後結束，最後一次還沒有；別台的一次不算；
            送給 predictor 的請求與計畫的發布在前面，地圖讀進來在最前面，最後一次之後還有三筆。"""
            run = {"robot": "amr_07", "reason": "no_plan", "pct": "50"}
            return ev_rows([(0.0, "predictor", "PRD_MAP_LOADED", {"stations": "12", "edges": "11"}),
                            (3.0, "supervisor", "SUP_PREDICT_REQUEST", {"reason": "initial", "robots": "amr_07", "request": "r-1"}),
                            (3.1, "adapter", "ADP_FALLBACK_START", run),
                            (4.1, "adapter", "ADP_FALLBACK_END", {"robot": "amr_07", "reason": "plan"}),
                            (34.1, "adapter", "ADP_FALLBACK_START", run),
                            (36.0, "supervisor", "SUP_PREDICT_REQUEST", {"reason": "composition", "robots": "amr_09", "request": "r-2"}),
                            (39.9, "supervisor", "SUP_PREDICT_REQUEST", {"reason": "composition", "robots": "amr_07", "request": "r-3"}),
                            (40.0, "scheduler", "SCH_PLAN_PUBLISHED", {"robots": "amr_07", "request": "r-3"}),
                            (41.1, "adapter", "ADP_FALLBACK_END", {"robot": "amr_07", "reason": "plan"}),
                            (60.0, "adapter", "ADP_FALLBACK_START", dict(run, robot="amr_08")),
                            (85.1, "adapter", "ADP_FALLBACK_START", run),
                            (85.2, "adapter", "ADP_SPEED_CHANGED", {"robot": "amr_07", "pct": "50", "prev": "58"}),
                            (86.0, "distribute", "DST_TASK_FIN", {"robot": "amr_07", "task": "t-2"}),
                            (87.0, "registry", "REG_ROBOT_STATUS", {"robot": "amr_07", "prev": "RUNNING", "next": "STANDBY"})])

        def section(text, head):
            """技能輸出裡某一節（## 開頭的那一行之後、下一節或讀法之前）的每一行。"""
            out, on = [], False
            for ln in text.split("\n"):
                if ln.startswith(("## ", "（讀法：")):
                    on = ln.startswith(head)
                    continue
                if on:
                    out.append(ln)
            return out

        def t_playbook_ends():
            # 手冊的「- 結束：」（問轉推，框架討論紀錄〈問轉推〉）：選填、寫法同適用；寫錯指出是結束那一行；對象欄位是查法寫成 {欄位} 的那幾個
            # （{①.x} 不算）；技能書的手冊：保底速度那一節寫了結束、授權逾時的對象是工作與車、讀不到地圖沒有對象；結束的代碼沒有對象的欄位會擋
            from agent_core.background import asked
            from agent_core.domain_session import playbook
            text = pb_book.replace("- 說明：（測試）", "- 結束：X_GO；X_DONE reason=ok\n- 說明：（測試）")
            books, problems = playbook.parse(text, "t.md")
            assert problems == [] and books[0]["ends"] == [{"code": "X_GO", "where": {}}, {"code": "X_DONE", "where": {"reason": "ok"}}], \
                (problems, books[0]["ends"])
            assert playbook.parse(pb_book, "t.md")[0][0]["ends"] == [], "沒寫結束：空的（選填）"
            errs = playbook.parse(pb_book.replace("- 說明：（測試）", "- 結束：x_go\n- 說明：（測試）"), "t.md")[1]
            assert errs == ["〈停住：讓路〉：結束「x_go」看不懂（寫 代碼 欄位=值）"], errs
            assert asked.subjects(books[0]) == ["robot"], ("查法寫成 {欄位} 的才是對象（{①.other} 不算）", asked.subjects(books[0]))
            real, bad = playbook.load(os.path.join(tmp, "skills_system"))
            by = {b["title"]: b for b in real}
            assert bad == [] and by["沒有計畫、改用保底速度"]["ends"] == [{"code": "ADP_FALLBACK_END", "where": {}}], (bad, by["沒有計畫、改用保底速度"]["ends"])
            assert set(asked.subjects(by["授權逾時"])) == {"task", "robot"} and asked.subjects(by["讀不到地圖"]) == [], \
                (asked.subjects(by["授權逾時"]), asked.subjects(by["讀不到地圖"]))
            fev = {"X_STOP": ["robot", "reason"], "X_HALT": ["robot"], "X_YIELD": ["robot", "other", "kind"], "X_STATE": ["robot", "next"],
                   "X_NONE": ["robot"], "X_GO": ["robot"], "X_DONE": ["reason"]}
            got = dictionary_problems([], books, [], {c: {"fields": fs, "in_use": True} for c, fs in fev.items()})
            assert got == ["〈停住：讓路〉結束：X_DONE 沒有對象的欄位（robot）"], ("結束的代碼要帶著對象的欄位（程式才知道是誰結束了）", got)

        def t_asked():
            # 人問一個對象出了什麼事（agent_core/background/asked.py；框架討論紀錄〈問轉推〉規則 1，第一百二十四次之十三起直接照事件資料庫的紀錄查）：照 S1 的樣子——
            # 對象往前看的範圍裡手冊管的事件幾筆（別台的不算）、每一次多久結束（還沒結束的照實寫）、照手冊查最新的那一筆（查到的行、這一筆之前改了什麼；
            # 出處是事件資料庫的編號）、要看車自己的 log 的那一步照實寫請值班的人看、固定查法程式全部先查（已經在已知裡的不重複）、這一筆之後對象的紀錄、原因照手冊寫；
            # 讀了什麼（對象的欄位與手冊的代碼、照手冊與地圖讀的都是那一筆之前、之後最多 10 筆）；存檔只有 job.json（問了誰、選了哪一筆與為什麼）
            from datetime import datetime
            from agent_core.background import asked
            from agent_core.common.config import ASKED_ROWS_MAX
            rows = slow_rows()
            db = FakeEvents(rows, len(rows))
            root = os.path.join(tmp, "asked_jobs")
            res = asked.run(os.path.join(tmp, "skills_system"), "amr_07", db, root)
            text = res["text"]
            lines = text.split("\n")
            zone = datetime.fromisoformat(rows[10]["ts"]).isoformat()[-6:]
            assert res["ok"] and lines[0] == ("[PASS] amr_07：往前 24 小時排查手冊管的事件 3 筆（〈沒有計畫、改用保底速度〉3 筆）；照手冊查最新的那一筆"
                                             f"（2026-01-02 03:31:25 {zone}，〈沒有計畫、改用保底速度〉）——手冊沒有查到原因"), lines[0]
            assert lines[1] == "## 對到的事件（3 筆，舊→新）" and lines[2].endswith("——1 秒後結束（ADP_FALLBACK_END，03:30:04）") \
                and lines[3].endswith("——7 秒後結束（ADP_FALLBACK_END，03:30:41）") and lines[4].endswith("——到讀的這一刻還沒有記到結束"), lines[1:5]
            assert lines[4].startswith(f"- 2026-01-02 03:31:25 {zone}〈沒有計畫、改用保底速度〉ADP_FALLBACK_START robot=amr_07") \
                and "amr_08" not in "\n".join(lines[2:5]), ("別台的不算", lines[2:5])
            known = section(text, "## 已知")
            assert known[0] == "- 編號 11　03:31:25.100 [INFO] adapter：ADP_FALLBACK_START robot=amr_07 reason=no_plan pct=50", ("出處是事件資料庫的編號、記的程式照紀錄", known[0])
            assert "- ① predictor 有沒有剔掉這台的站點、這台預測失敗：查過、沒有" in known, known
            assert "- ④ 這台自己的 log（目前的路段與目標）：這一步要看 amr_07 自己的 log；系統的事件紀錄裡沒有、沒有技能讀得到，請值班的人看" in known, ("照實說，不寫查過、沒有", known)
            k3 = known.index("- ③ 最近發布的計畫有哪幾台：")
            assert known[k3 + 1] == "- 編號 8　03:30:40.000 [INFO] scheduler：SCH_PLAN_PUBLISHED robots=amr_07 request=r-3", known[k3:k3 + 2]
            assert "- 編號 1　03:30:00.000 [INFO] predictor：PRD_MAP_LOADED stations=12 edges=11" in known, ("這一筆之前改了什麼：照地圖的影響", known)
            fixed = section(text, "## 手冊的固定查法")
            assert fixed[0] == "【固定查法】S2 看送給 predictor 的請求與計畫的發布：（另外 1 行已經在已知裡）" and len(fixed) == 3 \
                and "request=r-2" in fixed[1] and "request=r-3" in fixed[2], ("程式全部先查、已經在已知裡的不重複", fixed)
            after = section(text, "## 這一筆之後 amr_07 的紀錄")
            assert [a.split("：")[1].split()[0] for a in after] == ["ADP_SPEED_CHANGED", "DST_TASK_FIN", "REG_ROBOT_STATUS"], after
            assert section(text, "## 原因")[:3] == ["【原因】排查手冊沒有查到這一次的原因；系統的紀錄只到上面這些（系統沒記的原因不補）", "【手冊寫的做法】",
                                                 "- 計畫裡有 amr_07、它那一份是空的：看 supervisor 送給 predictor 的請求有沒有它、它的序列與目前的路段"], section(text, "## 原因")
            assert lines[-2].startswith("（讀法：時間是本機的時間") and "「編號 N」是那一筆在事件資料庫的編號" in lines[-2] \
                and lines[-1] == f"存檔：{os.path.join(root, res['job'])}", lines[-2:]
            reads = [c[1] for c in db.calls]
            assert all(c[0] == "select" for c in db.calls) and reads[0]["who"] == "amr_07" and "robot" in reads[0]["fields"] and reads[0]["last"] == ASKED_ROWS_MAX \
                and {"ADP_FALLBACK_START", "ADP_FALLBACK_END"} <= set(reads[0]["codes"]) and reads[0]["upto"] is None, reads[0]
            mid = reads[1:-1]
            assert mid and all(r["upto"] == 11 and r["after"] is None for r in mid) and not any("ADP_FALLBACK_START" in r["codes"] for r in mid) \
                and {"SCH_PLAN_PUBLISHED", "SUP_PREDICT_REQUEST", "PRD_MAP_LOADED"} <= {c for r in mid for c in r["codes"]}, ("照手冊與地圖讀的都是那一筆之前（含）", mid)
            assert (reads[-1]["who"], reads[-1]["after"], reads[-1]["last"], reads[-1]["fields"]) == ("amr_07", 11, 10, reads[0]["fields"]), ("這一筆之後對象的紀錄：最多 10 筆", reads[-1])
            with open(os.path.join(root, res["job"], "job.json"), encoding="utf-8") as f:
                job = json.load(f)
            assert (job["who"], job["event"]["id"], job["covered"], job["settled"], job["why"]) == ("amr_07", 11, [3, 5, 11], False, asked.WHY) and "push" not in job, job
            assert os.listdir(os.path.join(root, res["job"])) == ["job.json"], "不再轉成一份 log：存檔只有 job.json"

        def t_asked_errors():
            # 問轉推的規則 3：對象在紀錄裡找不到——[ERROR] 附下一步、列每個對象欄位出現過的值（每個最多 10 個，截了就說）；有紀錄、沒有手冊管的事件——
            # [PASS] 照實說、列它最後幾筆、下一步用 api_query；兩種都不存檔
            from agent_core.background import asked
            base, root = os.path.join(tmp, "skills_system"), os.path.join(tmp, "asked_err")
            extra = ev_rows([(90.0 + k, "registry", "REG_ROBOT_STATUS", {"robot": f"amr_{k + 10}", "prev": "IDLE", "next": "STANDBY"}) for k in range(11)],
                            first=100)
            rows = slow_rows() + extra
            db = FakeEvents(rows, len(rows))
            res = asked.run(base, "amr_10", db, root)
            text = res["text"].split("\n")
            assert res["ok"] and res["job"] is None and text[0].startswith("[PASS] amr_10：往前 24 小時沒有排查手冊管的事件") and "api_query" in text[0], text
            assert text[1] == "## amr_10 最後的紀錄（1 筆，舊→新）" and text[2].endswith("registry：REG_ROBOT_STATUS robot=amr_10 prev=IDLE next=STANDBY"), text
            res = asked.run(base, "amr_99", db, root)
            text = res["text"]
            assert not res["ok"] and res["job"] is None and text.startswith("[ERROR] 往前 24 小時的紀錄裡，欄位 robot、task 都沒有「amr_99」這個值。下一步："), text
            assert "## robot 出現過的值（13 個，列前 10 個）\n- amr_07\n- amr_08\n- amr_10" in text and "## task 出現過的值（1 個）\n- t-2" in text, text
            assert not os.path.isdir(root) or os.listdir(root) == [], "沒有對到：不存"

        def t_asked_generic():
            # 問轉推的規則 4：假的第二個系統（倉庫的訂單：代碼、欄位、程式都不一樣），手冊與地圖照它寫——對象是訂單（查法的 {order}）、
            # 結束照它的代碼算（2 分 5 秒）、手冊查到原因時原因照手冊寫、固定查法照樣先查、推來之前改了什麼照它的地圖；往前看幾小時照它的讀法
            from agent_core.background import asked
            base = os.path.join(tmp, "asked_wms")
            os.makedirs(os.path.join(base, "wms"), exist_ok=True)
            with open(os.path.join(base, "wms", "HANDBOOK.md"), "w", encoding="utf-8") as f:
                f.write("# 倉庫的手冊\n\n## 訂單卡住\n\n- 適用：Y_HOLD reason=short\n- 結束：Y_RELEASE\n- 說明：（測試）揀貨時缺貨，訂單先扣住\n- 依據：（測試）\n\n"
                        "| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |\n|---|---|---|---|---|\n"
                        "| ① | 這張訂單最近揀了什麼 | 事件 Y_PICK，order={order}，最後 1 筆 | | sku |\n"
                        "| ② | 那樣貨品的庫存 | 事件 Y_STOCK，sku={①.sku}，最後 1 筆 | ① 查到 | qty |\n\n"
                        "| 查到 | 種類 | 建議 | 怎麼做 |\n|---|---|---|---|\n"
                        "| ②.qty=0 | 做 | {①.sku} 沒有庫存了：補貨後放行 {order} | |\n"
                        "| ②.qty=0 | 查（固定） | 看收單 | 事件 Y_IN，order={order}，最後 1 筆 |\n"
                        "| 其他 | 做 | 看 {order} 的揀貨紀錄 | |\n")
            with open(os.path.join(base, "wms", "MAP.md"), "w", encoding="utf-8") as f:
                f.write(fc_map + "\n## 庫存設定\n- 是什麼：每樣貨品的最低庫存\n- 查法：看設定\n- 資料：事件 Y_STOCK_CFG\n- 影響：Y_HOLD\n")
            rows = ev_rows([(0.0, "intake", "Y_IN", {"order": "o-1", "sku": "s-9"}),
                            (5.0, "picker", "Y_PICK", {"order": "o-1", "sku": "s-9", "bin": "A-1"}),
                            (6.0, "picker", "Y_HOLD", {"order": "o-1", "reason": "short"}),
                            (131.0, "picker", "Y_RELEASE", {"order": "o-1"}),
                            (200.0, "admin", "Y_STOCK_CFG", {"sku": "s-9", "min": "0"}),
                            (300.0, "stock", "Y_STOCK", {"sku": "s-9", "qty": "0"}),
                            (301.0, "picker", "Y_HOLD", {"order": "o-1", "reason": "short"}),
                            (302.0, "picker", "Y_PICK", {"order": "o-2", "sku": "s-1", "bin": "B-2"})])
            res = asked.run(base, "o-1", FakeEvents(rows, len(rows), window_h=2), os.path.join(tmp, "asked_wms_jobs"))
            lines = res["text"].split("\n")
            assert lines[0].startswith("[PASS] o-1：往前 2 小時排查手冊管的事件 2 筆（〈訂單卡住〉2 筆）") and lines[0].endswith("——手冊查到原因"), lines[0]
            assert lines[2].endswith("——2 分 5 秒後結束（Y_RELEASE，03:32:11）") and lines[3].endswith("——到讀的這一刻還沒有記到結束"), lines[2:4]
            assert section(res["text"], "## 原因") == ["【原因】手冊查到的（程式照手冊寫的，AI 不改）：", "〈訂單卡住〉（測試）揀貨時缺貨，訂單先扣住",
                                                    "- 這一次對上的：s-9 沒有庫存了：補貨後放行 o-1"], section(res["text"], "## 原因")
            known = section(res["text"], "## 已知")
            assert any(k.endswith("admin：Y_STOCK_CFG sku=s-9 min=0") for k in known) and any(k.endswith("stock：Y_STOCK sku=s-9 qty=0") for k in known), known
            fixed = section(res["text"], "## 手冊的固定查法")
            assert fixed[0] == "【固定查法】S2 看收單：" and fixed[1].endswith("intake：Y_IN order=o-1 sku=s-9"), fixed

        def t_eventdb_select():
            # 照條件讀（agent_core/retrieval/eventdb.py 的 select；技能 event_log 與排查手冊共用）：假的第二個系統照它的讀法組查詢——名稱加引號、值都當參數帶、
            # 每次都帶時間範圍（往前幾分鐘有給照它）；代碼、對象（給了欄位只看那幾個，沒給看每一個欄位；值一樣，或值是「,」連起來的、其中一個是它）、欄位=值
            # （值裡有「,」只比一樣）、原文含字（照字面：% _ 不當萬用字元）、那一筆之前（編號與時間都不大於它）；最後幾筆照時間從新的往前讀、讀滿了接著往前讀，
            # 往後讀照編號；一筆一行的寫法與出處；欄位出現過的值；沒有欄位不查
            from datetime import datetime, timedelta
            from agent_core.retrieval import eventdb
            from agent_core.common.config import EVENT_READ_ROWS
            path = os.path.join(tmp, "wms_select.json")
            cols = {"id": "seq", "ts": "at", "node": "source", "level": "sev", "code": "kind", "fields": "data", "line": "raw"}
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"events_db": {"service": {"default": "wms_read"}, "view": "wms.journal", "columns": cols, "window_h": 2}}, f)
            wms, bad = eventdb.load(path)
            assert bad == [], bad
            calls, answers = [], []

            class Cur:
                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

                def execute(self, sql, params):
                    calls.append((sql, params))
                    self.out = answers.pop(0) if answers else []

                def fetchall(self):
                    return self.out

            class Conn:
                def cursor(self):
                    return Cur()
            conn, window, at = Conn(), timedelta(hours=2), "2026-01-02T08:00:00+08:00"
            sel = 'SELECT "seq", "at", "source", "sev", "kind", "data", "raw" FROM "wms"."journal"'
            val = 'COALESCE("data" ->> %s, \'\')'
            one = f"({val} = %s OR ',' || {val} || ',' LIKE %s)"

            def row(i):
                return (i, at, "picker", "info", "Y_PICK", {"order": "o1"}, "Y_PICK order=o1")
            answers[:] = [[row(i) for i in range(1000, 1000 - EVENT_READ_ROWS, -1)], [row(800), row(799)]]
            got = eventdb.select(conn, wms, codes=["Y_PICK", "Y_HOLD", "Y_PICK"], who="o1", fields=["order", "ref"], last=EVENT_READ_ROWS + 5)
            head = sel + f' WHERE "at" >= now() - %s AND "kind" = ANY(%s) AND ({one} OR {one})'
            params = (window, ["Y_HOLD", "Y_PICK"], "order", "o1", "order", "%,o1,%", "ref", "o1", "ref", "%,o1,%")
            assert [r["id"] for r in got] == list(range(799, 1001)) and calls == [
                (head + ' ORDER BY "at" DESC, "seq" DESC LIMIT %s', params + (EVENT_READ_ROWS,)),
                (head + ' AND ("at", "seq") < (%s::timestamptz, %s) ORDER BY "at" DESC, "seq" DESC LIMIT %s', params + (at, 801, 5))], \
                ("照時間從新的往前讀、讀滿了接著往前讀（最多幾筆）、不滿就停；回來是舊→新", calls)
            calls.clear()
            answers[:] = [[row(5), row(3)]]
            got = eventdb.select(conn, wms, who="o1", where={"bin": "A-1", "tags": "a,b"}, word="50%_off", upto={"id": 7, "ts": at}, minutes=30, last=10)
            want = (sel + ' WHERE "at" >= now() - %s AND EXISTS (SELECT 1 FROM jsonb_each_text("data"::jsonb) AS kv(k, v) WHERE (kv.v = %s OR \',\' || kv.v || \',\' LIKE %s))'
                    f' AND {one} AND {val} = %s AND "raw" LIKE %s AND "seq" <= %s AND "at" <= %s::timestamptz ORDER BY "at" DESC, "seq" DESC LIMIT %s')
            assert [r["id"] for r in got] == [3, 5] and calls == [(want, (timedelta(minutes=30), "o1", "%,o1,%", "bin", "A-1", "bin", "%,A-1,%", "tags", "a,b",
                                                                         "%50\\%\\_off%", 7, at, 10))], calls
            calls.clear()
            answers[:] = [[row(10), row(11)]]
            assert [r["id"] for r in eventdb.select(conn, wms, who="o1", fields=["order"], after=9, last=10)] == [10, 11]
            assert calls == [(sel + f' WHERE "at" >= now() - %s AND ({one}) AND "seq" > %s ORDER BY "seq" LIMIT %s', (window, "order", "o1", "order", "%,o1,%", 9, 10))], calls
            r = {"id": 12, "ts": datetime(2026, 1, 2, 3, 4, 5, 678901).astimezone().isoformat(), "node": "picker", "level": "warn", "line": "Y_HOLD order=o1\nreason=short"}
            assert eventdb.ref(r) == "編號 12" and eventdb.line(r) == "編號 12　03:04:05.678 [WARN] picker：Y_HOLD order=o1 reason=short", eventdb.line(r)
            calls.clear()
            answers[:] = [[("o1",), ("o2",)]]
            assert eventdb.values(conn, wms, ["order", "ref"], rows=5) == ["o1", "o2"]
            part = 'SELECT ("data" ->> %s) COLLATE "C" AS v FROM "wms"."journal" WHERE "at" >= now() - %s'
            assert calls == [(f"SELECT DISTINCT v FROM ({part} UNION {part}) AS x WHERE v IS NOT NULL ORDER BY v LIMIT %s", ("order", window, "ref", window, 5))], calls
            assert eventdb.values(conn, wms, []) == [] and len(calls) == 1, "沒有欄位：不查"
            # 假的事件資料庫（evals/fake_events.py）跟真的一樣挑：對象看每一個欄位、「,」連起來的其中一個也算、沒有這個欄位當成空的、那一筆之前、往後照編號
            from evals import fake_events
            rows = ev_rows([(0.0, "a", "Y_PICK", {"order": "o1"}), (1.0, "a", "Y_PLAN", {"orders": "o2,o1"}), (2.0, "a", "Y_PICK", {"order": "o10"}),
                            (3.0, "a", "Y_HOLD", {"order": "o1", "bin": ""}), (4.0, "a", "Y_PICK", {"order": "o1"})])
            assert [x["id"] for x in fake_events.select(rows, who="o1")] == [1, 2, 4, 5] and [x["id"] for x in fake_events.select(rows, who="o1", fields=["order"])] == [1, 4, 5]
            assert [x["id"] for x in fake_events.select(rows, where={"bin": ""})] == [1, 2, 3, 4, 5] and [x["id"] for x in fake_events.select(rows, codes=["Y_PICK"], upto=rows[3], last=1)] == [3]
            assert [x["id"] for x in fake_events.select(rows, who="o1", after=2, last=1)] == [4] and fake_events.select(rows, last=0) == []

        def t_datamap():
            # 資料地圖（框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 1 步）：一個系統一份、一種東西一節（- 標籤：內容）；寫錯的地方指出哪一節
            # （標籤看不懂、少了是什麼／查法／資料、資料看不懂、關係連到沒有的節）；同一次、變更與設定（指定的那幾行、影響）的寫法
            from agent_core.retrieval import datamap
            text = ("---\ntype: Map\ntitle: 測試\n---\n\n# 寫法\n- 給人看的\n\n"
                    "## 站\n- 是什麼：停車的點\n- 查法：問系統\n- 資料：stations\n- 欄位：occupants 停著的車\n- 種類：object_type\n"
                    "- 關係：occupants → 車\n- 依據：（測試的出處）\n\n"
                    "## 車\n- 是什麼：一台\n- 查法：問系統\n- 資料：robots\n- 種類：activity\n\n"
                    "## 事件\n- 是什麼：系統的事件\n- 查法：看 log\n- 資料：事件\n- 種類：代碼\n- 關係：robot、other → 車\n- 同一次：request\n\n"
                    "## 自己的紀錄\n- 是什麼：車的 log\n- 查法：看檔案\n- 資料：{車} 的 log\n\n"
                    "## 設定\n- 是什麼：系統的參數\n- 查法：看紀錄\n- 資料：事件 X_SET、X_CFG\n- 欄位：changes 改了什麼\n- 種類：changes\n- 影響：X_STOP、X_GONE\n\n"
                    "## 車上的圖\n- 是什麼：車自己載入的圖\n- 查法：看車的 log\n- 資料：log 裡含「map_v」、「reload」的那幾行\n- 影響：X_STOP\n\n"
                    "## 名冊\n- 是什麼：有哪幾台\n- 查法：問系統\n- 資料：事件 X_ROSTER\n- 欄位：op 做了什麼\n- 種類：op、actor\n- 影響：X_NONE\n")
            nodes, problems = datamap.parse(text, "t.md")
            assert problems == [] and [n["name"] for n in nodes] == ["站", "車", "事件", "自己的紀錄", "設定", "車上的圖", "名冊"], problems
            # 同一次（框架討論紀錄第 4 節〈f8 量完之後〉）：事件的哪幾個欄位是同一次處理的編號，只寫在資料是事件的節、寫欄位的名稱
            assert [n["same"] for n in nodes] == [[], [], ["request"], [], [], [], []], [n["same"] for n in nodes]
            got3, bad3 = datamap.parse("## 戊\n- 是什麼：x\n- 查法：y\n- 資料：stations\n- 同一次：request\n\n"
                                       "## 己\n- 是什麼：x\n- 查法：y\n- 資料：事件 X_SET\n- 同一次：req id、cycle\n", "s.md")
            assert [n["same"] for n in got3] == [[], ["cycle"]] and len(bad3) == 2 and "〈戊〉：同一次「request」看不懂" in bad3[0] \
                and "〈己〉：同一次「req id」看不懂" in bad3[1], ("寫在不是事件的節、不是欄位的名稱", bad3)
            # 變更與設定（框架討論紀錄第 4 節〈補知識拓樸：變更與設定〉）：資料可以是指定代碼的事件、或 log 裡含某些字的那幾行（只記在車自己的 log 的變更），
            # 「影響」寫這一節管哪幾種事件的行為
            assert nodes[4]["source"] == {"events": True, "codes": ["X_SET", "X_CFG"]} and nodes[4]["affects"] == ["X_STOP", "X_GONE"], (nodes[4]["source"], nodes[4].get("affects"))
            assert nodes[5]["source"] == {"words": ["map_v", "reload"]} and nodes[5]["affects"] == ["X_STOP"], nodes[5]["source"]
            got2, bad2 = datamap.parse("## 甲\n- 是什麼：x\n- 查法：y\n- 資料：事件 x_set\n\n## 乙\n- 是什麼：x\n- 查法：y\n- 資料：事件 X_SET\n- 影響：x_stop、X_OK\n\n"
                                       "## 丙\n- 是什麼：x\n- 查法：y\n- 資料：stations\n- 影響：X_OK\n", "c.md")
            assert [n["affects"] for n in got2] == [[], ["X_OK"], []] and len(bad2) == 3 and "〈甲〉：資料「事件 x_set」看不懂" in bad2[0] \
                and "〈乙〉：影響「x_stop」看不懂" in bad2[1] and "〈丙〉：影響「X_OK」看不懂" in bad2[2], ("代碼寫錯、影響寫在不是指定的那幾行的節", bad2)
            assert datamap.parse("## 丁\n- 是什麼：x\n- 查法：y\n- 資料：log 裡含的那幾行\n", "d.md")[1] != [], "含的字一個都沒寫：看不懂"
            assert nodes[0]["source"] == {"list": "stations"} and nodes[2]["source"] == {"events": True} and nodes[3]["source"] == {"log": "車"}
            assert nodes[0]["relations"] == [("occupants", "車")] and nodes[2]["relations"] == [("robot", "車"), ("other", "車")], nodes[2]["relations"]
            bad = ("## 甲\n- 是什麼：x\n- 查法：y\n- 資料：a b\n- 關係：f → 乙\n- 東西：z\n\n## 丙\n- 是什麼：x\n")
            _, problems = datamap.parse(bad, "b.md")
            assert len(problems) == 4 and all(p.startswith("b.md〈") for p in problems), problems

        def t_datamap_real():
            # 技能書裡的資料地圖：每一節都讀得懂（是什麼、查法、資料；關係連到有的節）、清單是資源監控快照有的那幾份（調度系統的 RSM-D08）；
            # 代碼與同一次的欄位照事件字典核對在 t_dictionary_real
            from agent_core.retrieval import datamap
            maps, problems = datamap.load(os.path.join(PROJECT, "skills_system"))
            assert maps and problems == [], problems
            lists = {"robots", "stations", "occupancies", "areas", "items", "wait_requests"}
            for fn, nodes in maps:
                for n in nodes:
                    src = n["source"] or {}
                    assert "list" not in src or src["list"] in lists, (fn, n["name"], src)

        def t_dictionary_real():
            # 知識拓樸與手冊照調度系統的事件字典（skills_system/rmf_dispatch/dictionary.json，docs/調度系統文件/make_dictionary.py 從參考表產生；
            # 框架討論紀錄第 5 節〈st2a〉規則 3、5）：地圖（資料與影響）與手冊（適用、查法、建議）寫的代碼都在字典、都使用中，手冊篩的欄位每一種代碼都有、
            # 記下的至少一種有，地圖同一次的欄位有好幾種事件帶著；放到錯的上面會擋：字典沒有的代碼、已移除的代碼、事件沒有的欄位、只有一種帶著的同一次。
            # 流程卡（〈st2b〉規則 1）：每一步、結束、名字的代碼都在字典、都使用中，每一步帶著連到對象（打 ✓ 的連到重複那一節）的欄位，有一步同時帶著兩個；
            # 放到錯的上面會擋：字典沒有的、已移除的、連不到的、名字與計畫的欄位沒有、沒有一步同時帶著兩個（名字那一格不算）、一輪叫不出名字
            from agent_core.retrieval import datamap, flowcards
            from agent_core.domain_session import playbook
            with open(DICTIONARY, encoding="utf-8") as f:
                events = json.load(f)["events"]
            maps, bad = datamap.load(os.path.join(PROJECT, "skills_system"))
            books, bad2 = playbook.load(os.path.join(PROJECT, "skills_system"))
            cards, bad3 = flowcards.load(os.path.join(PROJECT, "skills_system"))
            assert maps and books and cards and bad == bad2 == bad3 == [], (bad, bad2, bad3)
            got = dictionary_problems(maps, books, cards, events)
            assert got == [], got
            fmap, _ = datamap.parse(fc_map, "f.md")
            fcard, _ = flowcards.parse(fc_card, "f.md")
            fok = {"Y_IN": ["order", "sku", "bins"], "Y_PICK": ["order", "sku", "bin"], "Y_PACK": ["sku", "bin"], "Y_BOX": ["sku"], "Y_OUT": ["order"],
                   "Y_DROP": ["order"]}
            fev = {c: {"fields": fs, "in_use": True} for c, fs in fok.items()}
            assert dictionary_problems([("f.md", fmap)], [], fcard, fev) == [], dictionary_problems([("f.md", fmap)], [], fcard, fev)
            del fev["Y_BOX"]
            fev["Y_OUT"]["in_use"] = False
            fev["Y_PACK"]["fields"] = ["bin"]                               # 裝箱連不到貨品
            fev["Y_DROP"]["fields"] = ["reason"]                            # 結束連不到訂單
            fev["Y_IN"]["fields"] = ["order"]                               # 名字、計畫的欄位沒有
            fev["Y_PICK"]["fields"] = ["sku", "bin"]                        # 揀貨不再帶著訂單：沒有一步同時帶著兩個（收單的 sku 是名字，不算）
            got = dictionary_problems([("f.md", fmap)], [], fcard, fev)
            assert got == ["f.md〈訂單〉「裝箱」：Y_BOX 不在字典", "f.md〈訂單〉「裝箱」：Y_PACK 沒有連到貨品的欄位", "f.md〈訂單〉「出貨」：Y_OUT 已移除",
                           "f.md〈訂單〉結束：Y_DROP 沒有連到訂單的欄位", "f.md〈訂單〉名字：Y_IN 沒有欄位 sku", "f.md〈訂單〉計畫：Y_IN 沒有欄位 bins",
                           "f.md〈訂單〉：沒有一步同時帶著連到訂單與貨品的欄位（程式不知道哪些貨品是這個訂單的）"], got
            fev["Y_IN"]["fields"] = ["order", "sku"]
            assert "f.md〈訂單〉：沒有一步同時帶著連到訂單與貨品的欄位（程式不知道哪些貨品是這個訂單的）" in dictionary_problems([("f.md", fmap)], [], fcard, fev), \
                "名字那一格（收單的 sku）不算帶著貨品"
            binless = {c: {"fields": [f for f in fs if f != "bin"], "in_use": True} for c, fs in fok.items()}
            assert dictionary_problems([("f.md", fmap)], [], fcard, binless) == ["f.md〈訂單〉一輪：打 ✓ 的步驟都沒有連到架位的欄位（一輪叫不出名字）"], \
                dictionary_problems([("f.md", fmap)], [], fcard, binless)
            small, _ = datamap.parse("## 事件\n- 是什麼：系統的事件\n- 查法：看 log\n- 資料：事件\n- 同一次：request\n\n"
                                     "## 設定\n- 是什麼：參數\n- 查法：看紀錄\n- 資料：事件 X_SET、X_CFG\n- 影響：X_STOP、X_GONE\n", "t.md")
            book, _ = playbook.parse(pb_book, "t.md")
            ok = {"X_STOP": ["robot", "reason", "request"], "X_HALT": ["robot"], "X_YIELD": ["robot", "other", "kind"],
                  "X_STATE": ["robot", "next", "request"], "X_NONE": ["robot"], "X_SET": ["changes"], "X_CFG": ["changes"], "X_GONE": []}
            fake = {c: {"fields": fs, "in_use": True} for c, fs in ok.items()}
            assert dictionary_problems([("t.md", small)], book, [], fake) == [], dictionary_problems([("t.md", small)], book, [], fake)
            del fake["X_GONE"], fake["X_NONE"]
            fake["X_CFG"]["in_use"] = fake["X_HALT"]["in_use"] = False
            fake["X_STOP"]["fields"] = ["robot", "request"]                 # 適用篩 reason=wait
            fake["X_YIELD"]["fields"] = ["robot", "other"]                  # ① 記下 other、kind
            fake["X_STATE"]["fields"] = ["next"]                            # ② 照 robot 篩；同一次的 request 只剩一種帶著
            got = dictionary_problems([("t.md", small)], book, [], fake)
            assert got == ["t.md〈事件〉：同一次的 request 不到兩種事件帶著", "t.md〈設定〉：X_CFG 已移除", "t.md〈設定〉：X_GONE 不在字典",
                           "〈停住：讓路〉適用：X_STOP 沒有欄位 reason", "〈停住：讓路〉適用：X_HALT 已移除",
                           "〈停住：讓路〉查法 ①：X_YIELD 都沒有欄位 kind", "〈停住：讓路〉查法 ②：X_STATE 沒有欄位 robot",
                           "〈停住：讓路〉查法 ④：X_NONE 不在字典"], got

        def t_flowcards():
            # 流程卡（agent_core/retrieval/flowcards.py；框架討論紀錄第 5 節〈st2b〉規則 3、4）：照假的第二個系統（倉庫的訂單）的卡走——跟著對象、一樣貨品一輪、
            # 後面的步驟往前走、到過的又出現退回並記一次、沒到過的前面的步驟晚到只補時間、不是步驟的 WARN 記成出事、名字那一格不算貨品、
            # 別的訂單與沒帶對象的不算、走到最後一步或結束的紀錄就停（結束那一筆的欄位帶著）；出事記下等級；計畫照收單那一筆的 bins
            # （字用「、」「,」隔開、清單照原樣）；寫錯的卡指出哪一節哪一步；對象、重複、一輪沒有欄位連到它時指出
            from agent_core.retrieval import datamap, flowcards
            cards, bad = flowcards.parse(fc_card, "f/FLOWS.md")
            assert bad == [] and [c["name"] for c in cards] == ["訂單"], ("給人看的那一節不讀", cards, bad)
            card = cards[0]
            assert (card["object"], card["repeat"], card["round"], card["label"], card["plan"], card["ends"]) == (
                "訂單", "貨品", "架位", [("Y_IN", "sku", None)], ("Y_IN", "bins"), {"Y_DROP": "取消"}), card
            assert [(s["say"], s["codes"], s["repeat"]) for s in card["steps"]] == [
                ("收單", ["Y_IN"], False), ("揀貨", ["Y_PICK"], True), ("裝箱", ["Y_PACK", "Y_BOX"], True), ("出貨", ["Y_OUT"], False)], card["steps"]
            # 進度用的字都要有解釋（框架討論紀錄〈再確認〉第五十七次）：每一步的意思、一輪的意思；沒寫的指出是哪一步
            assert [s["meaning"] for s in card["steps"]] == ["訂單建好了，還沒開始揀", "貨拿下來了，還沒裝箱", "這一架位的貨裝好了", "整張訂單送出去了"] \
                and card["round_meaning"] == "這張訂單要去的架位，不是車現在的位置", card
            # 提醒（〈st4r〉規則 5、8）：寫哪幾步可以設提醒（照步驟表的順序）；沒寫是空的；不是一步、最後一步指出來
            assert card["remind"] == [], ("沒寫提醒：不列", card["remind"])
            asks = flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", "- 結束：Y_DROP 取消\n- 提醒：裝箱、揀貨\n"), "f.md")
            assert asks[1] == [] and asks[0][0]["remind"] == ["揀貨", "裝箱"], ("提醒照步驟表的順序", asks)
            # 人說「整個對象」的字（待辦 #134）：沒寫是空的；可以跟步驟同名（沒說第幾輪時說的是整個）
            said = flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", "- 結束：Y_DROP 取消\n- 整個的說法：整張單、 裝箱\n"), "f.md")
            assert card["whole"] == [] and said[1] == [] and said[0][0]["whole"] == ["整張單", "裝箱"], ("整個的說法", card["whole"], said)
            # 誰送的在哪一種紀錄的哪個欄位（待辦 #135）：沒寫是 None、寫法不對指出來
            by = {x: flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", f"- 送的人：{x}\n- 結束：Y_DROP 取消\n"), "f.md") for x in ("Y_IN 的 by", "Y_IN")}
            assert card["sender"] is None and by["Y_IN 的 by"][1] == [] and by["Y_IN 的 by"][0][0]["sender"] == ("Y_IN", "by") and by["Y_IN"][1][0].startswith("f.md〈訂單〉：送的人「Y_IN」看不懂"), by
            # 哪一步算開始（人問「開始了沒」程式照它說）：沒寫是 None；要是打 ✓ 的一步
            begin = {x: flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", f"- 開始：{x}\n- 結束：Y_DROP 取消\n"), "f.md") for x in ("揀貨", "收單", "上車")}
            assert card["start"] is None and begin["揀貨"][1] == [] and begin["揀貨"][0][0]["start"] == "揀貨" \
                and [b[1][0].split("（")[0] for b in (begin["收單"], begin["上車"])] == ["f.md〈訂單〉：開始「收單」不是步驟表打 ✓ 的一步", "f.md〈訂單〉：開始「上車」不是步驟表打 ✓ 的一步"], begin
            got, bad = flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", "- 結束：Y_DROP 取消\n- 提醒：揀貨、打包、出貨\n"), "f.md")
            assert got == [] and [b.split("（")[0] for b in bad] == ["f.md〈訂單〉：提醒「打包」不是步驟表的一步", "f.md〈訂單〉：提醒不寫最後一步「出貨」"], bad
            wrong = ("## 甲\n- 是什麼：x\n- 對像：訂單\n- 名字：Y_IN sku\n- 計畫：bins\n- 一輪：架位\n- 結束：Y_IN 收單、Y_DROP\n\n"
                     "| 步驟 | 等哪一筆 | 重複 | 意思 |\n|---|---|---|---|\n"
                     "| 收單 | Y_IN | | 收到 |\n| 揀貨 | y_pick | ✓ | 揀了 |\n| 裝箱 | Y_PACK | x | 裝了 |\n| 再收 | Y_IN | | |\n| 出貨 | Y_OUT | ✓ | 出了 |\n\n"
                     "## 乙\n- 是什麼：y\n- 對象：訂單\n\n| 步 | 代碼 |\n|---|---|\n| a | Y_A |\n\n"
                     "## 丙\n- 是什麼：z\n- 對象：訂單\n- 重複：貨品\n\n| 步驟 | 等哪一筆 | 重複 | 意思 |\n|---|---|---|---|\n| 一 | Y_A | ✓ | 甲 |\n| 二 | Y_B | | 乙 |\n"
                     "| 三 | Y_C | ✓ | 丙 |\n| 四 | Y_D | | 丁 |\n")
            got, bad = flowcards.parse(wrong, "w.md")
            assert got == [] and [b.split("（")[0] for b in bad] == [
                "w.md〈甲〉：「- 對像：訂單」看不懂", "w.md〈甲〉：少了 對象", "w.md〈甲〉：第 2 步「揀貨」看不懂", "w.md〈甲〉：第 3 步「裝箱」看不懂",
                "w.md〈甲〉：第 4 步「再收」沒有寫意思", "w.md〈甲〉：Y_IN 寫在「收單」和「再收」兩步", "w.md〈甲〉：最後一步不能打 ✓", "w.md〈甲〉：有打 ✓ 的步驟要寫「- 重複：」，寫了就要有打 ✓ 的步驟",
                "w.md〈甲〉：名字「Y_IN sku」看不懂", "w.md〈甲〉：計畫「bins」看不懂", "w.md〈甲〉：寫了「- 一輪：」就要有「- 重複：」",
                "w.md〈甲〉：「- 一輪：」與「- 一輪的意思：」要一起寫",
                "w.md〈甲〉：結束「Y_IN 收單」看不懂或是一步", "w.md〈甲〉：結束「Y_DROP」看不懂或是一步",
                "w.md〈乙〉：要有一張步驟表，欄位是 步驟｜等哪一筆｜重複｜意思", "w.md〈丙〉：打 ✓ 的步驟要連在一起"], bad
            # 名字也可以是系統自己取、紀錄裡沒有寫的固定的字（代碼 叫「名字」，{欄位} 換成那一筆的值；待辦 #232：調度系統自己開的工作包在網頁上叫「去充電」）
            got, bad = flowcards.parse(fc_card.replace("- 名字：Y_IN 的 sku\n", "- 名字：Y_IN 的 sku、Y_AUTO 叫「{cart} 自己補貨」\n"), "f.md")
            assert bad == [] and got[0]["label"] == [("Y_IN", "sku", None), ("Y_AUTO", None, "{cart} 自己補貨")], (got, bad)
            assert [flowcards.named(got[0], {"code": c, "fields": f}) for c, f in (("Y_AUTO", {"cart": "c9"}), ("Y_AUTO", {}), ("Y_IN", {"sku": "A-1"}), ("Y_IN", {}), ("Y_OUT", {"sku": "x"}))] \
                == ["c9 自己補貨", "自己補貨", "A-1", None, None], "叫的名字照那一筆的欄位填（沒有那個欄位就空著）；欄位是空的、不是寫名字的那幾種回 None"
            got, bad = flowcards.parse(fc_card.replace("- 名字：Y_IN 的 sku\n", "- 名字：Y_AUTO 叫 自己補貨\n"), "f.md")
            assert got == [] and [b.split("（")[0] for b in bad] == ["f.md〈訂單〉：名字「Y_AUTO 叫 自己補貨」看不懂"], bad
            base = os.path.join(tmp, "flowcard_base")
            for rel, text in (("f/MAP.md", fc_map.replace("；sku → 貨品", "").replace("；bin → 架位", "")), ("f/FLOWS.md", fc_card)):
                os.makedirs(os.path.dirname(os.path.join(base, rel)), exist_ok=True)
                with open(os.path.join(base, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            assert flowcards.load(base)[1] == ["f/FLOWS.md〈訂單〉：重複「貨品」沒有事件的欄位連到它（資料地圖事件的關係寫 欄位 → 貨品）",
                                               "f/FLOWS.md〈訂單〉：一輪「架位」沒有事件的欄位連到它（資料地圖事件的關係寫 欄位 → 架位）"], flowcards.load(base)[1]
            with open(os.path.join(base, "f", "MAP.md"), "w", encoding="utf-8") as f:
                f.write(fc_map)
            assert flowcards.load(base) == (cards, []), flowcards.load(base)
            maps = datamap.load(base)[0]

            def rec(t, code, level="info", **fields):
                return {"ts": f"2026-12-17T08:00:{t:02d}+08:00", "code": code, "level": level, "fields": fields}
            rows = [rec(1, "Y_IN", order="o1", sku="第一單", bins="b7、b9,"), rec(2, "Y_PICK", order="o1", sku="s1", bin="b7"),
                    rec(3, "Y_PACK", sku="s1", bin="b8"),
                    rec(4, "Y_PICK", order="o1", sku="s1", bin="b7"),          # 到過的步驟又出現：退回揀貨、記一次
                    rec(5, "Y_BOX", sku="s1"),                                  # 裝箱的另一種紀錄
                    rec(6, "Y_BOX", sku="s2"), rec(7, "Y_PICK", order="o1", sku="s2", bin="b9"),   # s2 的揀貨晚到：只補時間
                    rec(8, "Y_JAM", "warn", sku="s2"), rec(9, "Y_NOTE", order="o1"),             # 不是步驟：WARN 是出事、INFO 不是
                    rec(10, "Y_PACK", sku="第一單"),                            # 名字那一格不是貨品
                    rec(11, "Y_PICK", order="o2", sku="s3"), rec(12, "Y_PACK", sku="s3"), rec(13, "Y_JAM", "warn"),   # 別的訂單、沒帶對象
                    rec(14, "Y_OUT", order="o1"), rec(15, "Y_PACK", sku="s1")]  # 最後一步：走完，之後的不看
            t = [r["ts"] for r in rows]
            got = flowcards.walk(card, rows, "o1", maps)
            assert {k: got[k] for k in ("flow", "key", "name", "plan", "at", "since", "steps", "ended", "records")} == {
                "flow": "訂單", "key": "o1", "name": "第一單", "plan": ["b7", "b9"], "at": "出貨", "since": t[13],
                "steps": {"收單": [t[0]], "出貨": [t[13]]}, "ended": {"code": "Y_OUT", "say": "出貨", "ts": t[13], "fields": {"order": "o1"}},
                "records": 10}, got
            assert got["rounds"] == [
                {"key": "s1", "at": "裝箱", "since": t[4], "again": 1, "values": {"架位": "b7"}, "steps": {"揀貨": [t[1], t[3]], "裝箱": [t[2], t[4]]}},
                {"key": "s2", "at": "裝箱", "since": t[5], "again": 0, "values": {"架位": "b9"}, "steps": {"揀貨": [t[6]], "裝箱": [t[5]]}}], got["rounds"]
            assert got["trouble"] == [{"ts": t[7], "code": "Y_JAM", "level": "WARN", "round": "s2", "fields": {"sku": "s2"}}], got["trouble"]
            cut = flowcards.walk(card, rows[:2] + [rec(16, "Y_DROP", "warn", order="o1"), rows[13]], "o1", maps)
            assert (cut["at"], cut["ended"], cut["trouble"], [r["at"] for r in cut["rounds"]]) == (
                "揀貨", {"code": "Y_DROP", "say": "取消", "ts": rec(16, "")["ts"], "fields": {"order": "o1"}}, [], ["揀貨"]), \
                ("結束的紀錄：停在那裡，不算出事", cut)
            listed = flowcards.walk(card, [rec(1, "Y_IN", order="o1", bins=["b7", 9]), rec(2, "Y_IN", order="o1", bins="b1")], "o1", maps)
            assert (listed["plan"], listed["name"]) == (["b7", "9"], "o1"), ("清單照原樣、第一筆的計畫為準；沒有名字用對象的值", listed)
            assert flowcards.walk(card, [rec(1, "Y_IN", order="o1", bins=" 、")], "o1", maps)["plan"] is None, "計畫是空的：None"
            plain = flowcards.parse("## 收發\n- 是什麼：收到再發出\n- 對象：訂單\n\n| 步驟 | 等哪一筆 | 重複 | 意思 |\n|---|---|---|---|\n| 收 | Y_IN | | 收到了 |\n"
                                    "| 發 | Y_OUT | | 發出了 |\n", "p.md")[0][0]
            got = flowcards.walk(plain, rows, "o1", maps)
            assert (got["name"], got["plan"], got["at"], got["rounds"], got["ended"]["say"], got["records"]) == ("o1", None, "發", [], "發", 6), \
                ("沒有重複的卡：只跟著對象，名字沒寫用對象的值、沒寫計畫是 None", got)
            # 同一輪重來（待辦 #178）：新的貨品第一次出現時，架位跟還沒裝完、也沒結束的那一輪一樣＝同一輪重來（退回、記一次；它之後的紀錄、先出現在出事的紀錄的
            # 也算那一輪）；那一輪裝完了、或卡沒寫「一輪」的不併（調度系統換車重做、自動重試、重送都用新的工作項再派同一站）
            redo = [rec(1, "Y_IN", order="o1", sku="第一單", bins="b7、b9"), rec(2, "Y_PICK", order="o1", sku="s1", bin="b7"),
                    rec(3, "Y_JAM", "warn", sku="s1x"),                         # 重來的貨品先出現在出事的紀錄
                    rec(4, "Y_PICK", order="o1", sku="s1x", bin="b7"),          # 同一架位、上一輪還沒裝完：同一輪重來
                    rec(5, "Y_PACK", sku="s1x", bin="b7"),
                    rec(6, "Y_PICK", order="o1", sku="s2", bin="b9"), rec(7, "Y_PACK", sku="s2", bin="b9"),
                    rec(8, "Y_PICK", order="o1", sku="s3", bin="b9")]           # 同一架位、可是上一輪裝完了：新的一輪（計畫可以走同一架位兩次）
            t = [r["ts"] for r in redo]
            got = flowcards.walk(card, redo, "o1", maps)
            assert [(r["key"], r["at"], r["again"], r["values"], r["steps"]) for r in got["rounds"]] == [
                ("s1", "裝箱", 1, {"架位": "b7"}, {"揀貨": [t[1], t[3]], "裝箱": [t[4]]}), ("s2", "裝箱", 0, {"架位": "b9"}, {"揀貨": [t[5]], "裝箱": [t[6]]}),
                ("s3", "揀貨", 0, {"架位": "b9"}, {"揀貨": [t[7]]})] and [x["round"] for x in got["trouble"]] == ["s1"], got
            bare = flowcards.parse(fc_card.replace("- 一輪：架位\n- 一輪的意思：這張訂單要去的架位，不是車現在的位置\n", ""), "f.md")[0][0]
            assert [r["key"] for r in flowcards.walk(bare, redo, "o1", maps)["rounds"]] == ["s1", "s1x", "s2", "s3"], "卡沒寫一輪：不知道是不是同一個地方，不併"
            # 一輪的結束（待辦 #178）：卡寫 代碼 說法、或 代碼 欄位=值 說法；帶著貨品的結束那一輪、只帶訂單的結束現在這一輪（最後開始的），值不合的不算；結束的那一輪
            # 之後的步驟不算、新的貨品不再併進去；已經裝完的那一輪不改；那一筆是 WARN 照樣記成出事；卡沒寫的不認；寫錯的指出來
            ends = fc_card.replace("- 結束：Y_DROP 取消\n", "- 開始：揀貨\n- 結束：Y_DROP 取消\n- 一輪的結束：Y_SKIP 略過、Y_DEC result=skip 跳過\n")
            skip_card, bad = flowcards.parse(ends, "f.md")
            assert bad == [] and skip_card[0]["round_ends"] == [{"code": "Y_SKIP", "field": None, "value": None, "say": "略過"},
                                                              {"code": "Y_DEC", "field": "result", "value": "skip", "say": "跳過"}], (skip_card, bad)
            skip_card = skip_card[0]
            gone = [rec(1, "Y_IN", order="o1", sku="第一單", bins="b7、b9、b5"), rec(2, "Y_PICK", order="o1", sku="s1", bin="b7"),
                    rec(3, "Y_SKIP", "warn", sku="s1", why="缺貨"),               # 帶著貨品：結束那一輪
                    rec(4, "Y_PACK", sku="s1", bin="b7"),                       # 結束了的那一輪：之後的步驟不算
                    rec(5, "Y_PICK", order="o1", sku="s1x", bin="b7"),          # 同一架位，可是上一輪結束了：新的一輪
                    rec(6, "Y_DEC", order="o1", result="retry"),                # 欄位的值不合：不算
                    rec(7, "Y_DEC", order="o1", result="skip"),                 # 只帶訂單：結束現在這一輪
                    rec(8, "Y_PICK", order="o1", sku="s2", bin="b9"), rec(9, "Y_PACK", sku="s2", bin="b9"),
                    rec(10, "Y_SKIP", sku="s2")]                                 # 已經裝完的那一輪：不改
            t = [r["ts"] for r in gone]
            got = flowcards.walk(skip_card, gone, "o1", maps)
            assert [(r["key"], r["at"], r["steps"], r.get("ended")) for r in got["rounds"]] == [
                ("s1", "揀貨", {"揀貨": [t[1]]}, {"code": "Y_SKIP", "say": "略過", "ts": t[2], "fields": {"sku": "s1", "why": "缺貨"}}),
                ("s1x", "揀貨", {"揀貨": [t[4]]}, {"code": "Y_DEC", "say": "跳過", "ts": t[6], "fields": {"order": "o1", "result": "skip"}}),
                ("s2", "裝箱", {"揀貨": [t[7]], "裝箱": [t[8]]}, None)] and [x["code"] for x in got["trouble"]] == ["Y_SKIP"], got
            assert "ended" not in flowcards.walk(card, gone, "o1", maps)["rounds"][0], "卡沒寫一輪的結束：不認"
            got, bad = flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", "- 結束：Y_DROP 取消\n- 一輪的結束：Y_SKIP、Y_PICK 略過、Y_DROP 略過、Y_DEC result=skip、y_skip 略過\n"), "f.md")
            assert got == [] and [b.split("（")[0] for b in bad] == [f"f.md〈訂單〉：一輪的結束「{x}」看不懂、是一步或是整個的結束" for x in (
                "Y_SKIP", "Y_PICK 略過", "Y_DROP 略過", "Y_DEC result=skip", "y_skip 略過")], ("沒有說法、是一步、是整個的結束、只有條件、代碼不對", bad)
            nobody = ("## 收發\n- 是什麼：收到再發出\n- 對象：訂單\n- 一輪的結束：Y_SKIP 略過\n\n| 步驟 | 等哪一筆 | 重複 | 意思 |\n|---|---|---|---|\n"
                      "| 收 | Y_IN | | 收到了 |\n| 發 | Y_OUT | | 發出了 |\n")
            assert [b.split("（")[0] for b in flowcards.parse(nobody, "p.md")[1]] == ["p.md〈收發〉：寫了「- 一輪的結束：」就要有「- 重複：」"], flowcards.parse(nobody, "p.md")
            # 進度的字（walker）：結束的那一輪寫卡的說法（「第 1 架位 b7：略過」），不算做完；之後在等下一步、從結束的那一筆算等了多久、不說要去那一架位；
            # 開始了沒、做完了沒、完成的通知也照寫；字的意思不解釋它走過的步驟
            from agent_core.retrieval import walker

            class Seen:
                """即時狀態：認得推車 c3、排程說 30 秒後到（點沒有名字）。"""
                def knows(self, v):
                    return v == "c3"

                def point(self, _):
                    return None

                def eta(self, robot, point, now):
                    return 30.0
            cmaps = [("f.md", datamap.parse(wms_world.CART_MAP, "f.md")[0])]
            carted = [dict(r, fields={**r["fields"], "cart": "c3"}) if r["code"] == "Y_PICK" else r for r in gone]
            half = flowcards.walk(skip_card, carted[:3], "o1", cmaps)
            now = walker._sec(t[2]) + 4
            assert walker.line(skip_card, half, now) == "「第一單」（3 架位，做完 0 架位）：在等下一步的紀錄（已等 4 秒）。走過的：收單 ✓ → 第 1 架位 b7：略過", \
                walker.line(skip_card, half, now)
            assert (walker.started(skip_card, half, Seen(), now), walker.meaning(skip_card, half), walker.left(skip_card, half, now, Seen())) == (
                "開始了沒：開始了，做完 0 架位。", "", f"{walker.LEFT}：{walker.NO_ETA}。"), half
            full = flowcards.walk(skip_card, carted + [rec(11, "Y_OUT", order="o1")], "o1", cmaps)
            out = rec(11, "")["ts"]
            assert walker.line(skip_card, full, now) == "「第一單」（3 架位）：收單 ✓ → 第 1 架位 b7：略過 → 第 2 架位 b7：跳過 → 第 3 架位 b9 ✓ 花了 1 秒 → 出貨 ✓", \
                walker.line(skip_card, full, now)
            assert walker.finished(skip_card, full, Seen()) == f"做完了沒：做完了（{walker._clock(out)}），第 1 架位 b7 略過，第 2 架位 b7 跳過，做的車是 c3。", \
                walker.finished(skip_card, full, Seen())
            assert [n["text"] for n in walker._notices(skip_card, full, now, None, {}) if n["kind"] == walker.DONE] == [
                f"「第一單」出貨 ✓ {walker._clock(out)}，收單後 10 秒（第 1 架位 略過、第 2 架位 跳過、第 3 架位 1 秒）"], walker._notices(skip_card, full, now, None, {})
            # 暫停（待辦 #189）：卡寫 代碼 說法（好幾種用「、」）與暫停的意思；那一筆來了整個停下來（不是一步、不是結束；WARN 照樣記成出事），之後再到任何一步
            # （往前走、或退回重做：重揀）、一輪照卡結束（人選略過）、整個結束都算接著走了。進度寫「暫停（說法；幾點起）」、不寫還沒到哪一步；開始了沒寫現在沒有車在做、
            # 暫停之前是哪一台（以前照最後一輪寫「開始了，做的車是 …」）；還要多久寫等人處置之前不會往下走；字的意思附暫停、不解釋在等的那一步；寫錯的指出來
            halt = ends.replace("- 一輪的結束：Y_SKIP 略過、Y_DEC result=skip 跳過\n", "- 一輪的結束：Y_SKIP 略過、Y_DEC result=skip 跳過\n"
                                "- 暫停：Y_HALT 缺貨、Y_HOLD 車被叫走\n- 暫停的意思：訂單停在這一架位，等人決定重揀、略過或取消；決定之前沒有車在揀\n")
            halt_card, bad = flowcards.parse(halt, "f.md")
            assert bad == [] and halt_card[0]["pauses"] == {"Y_HALT": "缺貨", "Y_HOLD": "車被叫走"} \
                and halt_card[0]["pause_meaning"] == "訂單停在這一架位，等人決定重揀、略過或取消；決定之前沒有車在揀", (halt_card, bad)
            halt_card = halt_card[0]
            stuck = [rec(1, "Y_IN", order="o1", sku="第一單", bins="b7、b9"), rec(2, "Y_PICK", order="o1", sku="s1", bin="b7", cart="c3"),
                     rec(3, "Y_HALT", "warn", order="o1", sku="s1", why="缺貨")]
            t = [r["ts"] for r in stuck]
            got = flowcards.walk(halt_card, stuck, "o1", cmaps)
            assert got["paused"] == {"code": "Y_HALT", "say": "缺貨", "ts": t[2], "fields": {"order": "o1", "sku": "s1", "why": "缺貨"}} \
                and (got["at"], got["since"], got["ended"]) == ("揀貨", t[1], None) and [x["code"] for x in got["trouble"]] == ["Y_HALT"], got
            assert flowcards.walk(skip_card, stuck, "o1", cmaps)["paused"] is None, "卡沒寫暫停：不認"
            now = walker._sec(t[2]) + 5
            assert walker.line(halt_card, got, now) == f"「第一單」（2 架位，做完 0 架位）：第 1 架位 b7 暫停（缺貨；{walker._clock(t[2])} 起，已等 5 秒）。走過的：收單 ✓ → 第 1 架位：揀貨 ✓", \
                walker.line(halt_card, got, now)
            assert walker.started(halt_card, got, Seen(), now) == f"開始了沒：開始了，現在暫停（缺貨；{walker._clock(t[2])} 起），沒有車在做；暫停之前做的車是 c3。", \
                walker.started(halt_card, got, Seen(), now)
            assert walker.left(halt_card, got, now, Seen()) == f"{walker.LEFT}：暫停著，等人處置之前不會往下走，系統沒有預計什麼時候接著走。", walker.left(halt_card, got, now, Seen())
            assert walker.meaning(halt_card, got) == ("字的意思：「第 1 架位」是這張訂單要去的架位，不是車現在的位置；「揀貨」是貨拿下來了，還沒裝箱；"
                                                      "「暫停」是訂單停在這一架位，等人決定重揀、略過或取消；決定之前沒有車在揀。"), walker.meaning(halt_card, got)
            before = flowcards.walk(halt_card, stuck[:2], "o1", cmaps)
            assert walker._view(halt_card, got) == {**walker._view(halt_card, before), "paused": "Y_HALT"} and "paused" not in walker._view(halt_card, before), \
                ("暫停寫一則新的進度；沒有暫停的跟以前一樣", walker._view(halt_card, got))
            assert (walker.started(halt_card, before, Seen(), now), "裝箱" in walker.meaning(halt_card, before)) == ("開始了沒：開始了，做的車是 c3。", True), \
                "沒有暫停：照舊"
            for more, at, again, ended in ((rec(4, "Y_PICK", order="o1", sku="s1", bin="b7", cart="c3"), "揀貨", 1, None),   # 重揀：退回重做，接著走
                                           (rec(4, "Y_PACK", sku="s1", bin="b7"), "裝箱", 0, None),                          # 往前走
                                           (rec(4, "Y_DEC", order="o1", result="skip"), "揀貨", 0, "跳過")):                  # 人選略過：一輪的結束
                go = flowcards.walk(halt_card, stuck + [more], "o1", cmaps)
                assert (go["paused"], go["rounds"][0]["at"], go["rounds"][0]["again"], (go["rounds"][0].get("ended") or {}).get("say")) == (None, at, again, ended), \
                    (more, go)
                assert "暫停" not in walker.line(halt_card, go, now) + walker.started(halt_card, go, Seen(), now) + walker.meaning(halt_card, go), (more, go)
            off = flowcards.walk(halt_card, stuck + [rec(4, "Y_DROP", "warn", order="o1")], "o1", cmaps)
            assert (off["paused"], off["ended"]["say"], walker.left(halt_card, off, now), walker.meaning(halt_card, off)) == (None, "取消", "", ""), ("取消：結束了，不算暫停", off)
            early = flowcards.walk(halt_card, stuck[:1] + [rec(2, "Y_HOLD", "warn", order="o1")], "o1", cmaps)
            assert walker.line(halt_card, early, now).startswith("「第一單」（2 架位，做完 0 架位）：暫停（車被叫走；") and \
                walker.started(halt_card, early, Seen(), now) == f"開始了沒：還沒開始，現在暫停（車被叫走；{walker._clock(t[1])} 起），沒有車在做。" and \
                walker.meaning(halt_card, early) == "字的意思：「收單」是訂單建好了，還沒開始揀；「暫停」是訂單停在這一架位，等人決定重揀、略過或取消；決定之前沒有車在揀。", \
                ("還沒開始就暫停：沒有車、不寫在等收單的下一步", early)
            for wrong, want in (("- 暫停：Y_PICK 缺貨、Y_DROP 缺貨、Y_SKIP 缺貨、Y_HALT、y_halt 缺貨\n- 暫停的意思：等人\n",
                                 [f"暫停「{x}」看不懂、是一步或是結束" for x in ("Y_PICK 缺貨", "Y_DROP 缺貨", "Y_SKIP 缺貨", "Y_HALT", "y_halt 缺貨")]),
                                ("- 暫停：Y_HALT 缺貨\n", ["「- 暫停：」與「- 暫停的意思：」要一起寫"]),
                                ("- 暫停的意思：等人\n", ["「- 暫停：」與「- 暫停的意思：」要一起寫"])):
                got, bad = flowcards.parse(ends.replace("- 結束：Y_DROP 取消\n", "- 結束：Y_DROP 取消\n" + wrong), "f.md")
                assert got == [] and [b.split("（")[0] for b in bad] == [f"f.md〈訂單〉：{x}" for x in want], ("步驟、結束、一輪的結束的代碼、沒有說法、代碼不對、少了一半", wrong, bad)

        def t_eventdb():
            # 讀服務的事件資料庫（agent_core/retrieval/eventdb.py；框架討論紀錄第 5 節〈st3r〉規則 4、5）：技能書的讀法檔讀得懂；假的第二個系統（倉庫的日誌：
            # view、欄位名都不一樣）照它的讀法組查詢——名稱加上引號、值都當參數帶（不進查詢的字）、每次都帶時間範圍與筆數上限；讀到的換成標準的七欄；
            # 讀滿了接著讀、問到不滿才停；帶著某個值的第一筆；編號不大於某一號的最後一筆（〈st4d〉）；某幾種代碼往前看的範圍裡全部（新的在前、讀滿了接著往前讀；追蹤對名字用）；照時間、再照編號排；
            # 連線設定檔的名稱可以用環境變數換；寫錯的讀法指出哪裡（名稱不合格的擋下）
            from datetime import datetime, timedelta, timezone
            from agent_core.retrieval import eventdb
            real, bad = eventdb.load(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"))
            assert bad == [] and real["view"] == '"analytics"."events"' and real["window"] == timedelta(hours=24), (real, bad)
            path = os.path.join(tmp, "wms.json")

            def spec(events_db):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"title": "倉庫", "events_db": events_db} if events_db else {"title": "倉庫"}, f)
                return path
            cols = {"id": "seq", "ts": "at", "node": "source", "level": "sev", "code": "kind", "fields": "data", "line": "raw"}
            wms, bad = eventdb.load(spec({"service": {"env": "WMS_PG_SERVICE", "default": "wms_read"}, "view": "wms.journal",
                                          "columns": cols, "window_h": 2}))
            assert bad == [] and wms["service"] == "wms_read", (wms, bad)
            os.environ["WMS_PG_SERVICE"] = "wms_night"
            try:
                assert eventdb.load(path)[0]["service"] == "wms_night", "連線設定檔的名稱可以用環境變數換"
            finally:
                del os.environ["WMS_PG_SERVICE"]
            tz = timezone(timedelta(hours=8))
            journal = [(i, datetime(2026, 1, 2, 8, 0, i, tzinfo=tz), "picker", "info", "Y_PICK", {"order": f"o{i % 2}"}, f"Y_PICK order=o{i % 2}")
                       for i in range(1, 8)]
            calls = []

            class Cur:
                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

                def execute(self, sql, params):
                    calls.append((sql, params))
                    if sql.startswith("SELECT max("):
                        self.out = [(journal[-1][0],)]
                    elif sql.startswith("SELECT min("):
                        pairs = list(zip(params[1::2], params[2::2]))
                        hit = [r[0] for r in journal if any(r[5].get(k) == v for k, v in pairs)]
                        self.out = [(min(hit) if hit else None,)]
                    elif "= ANY(" in sql:
                        wanted, n, before = params[0], params[-1], (params[2] if len(params) == 4 else None)
                        self.out = sorted((r for r in journal if r[4] in wanted and (before is None or r[0] < before)), key=lambda r: -r[0])[:n]
                    elif sql.endswith("DESC LIMIT 1"):
                        self.out = [r[:2] for r in journal if r[0] <= params[0]][-1:]
                    else:
                        last, _, n = params
                        self.out = [r for r in journal if r[0] > last][:n]

                def fetchall(self):
                    return self.out

            class Conn:
                def cursor(self):
                    return Cur()
            conn, window = Conn(), timedelta(hours=2)
            assert eventdb.latest(conn, wms) == 7
            assert calls[-1] == ('SELECT max("seq") FROM "wms"."journal" WHERE "at" >= now() - %s', (window,)), calls[-1]
            rows = eventdb.after(conn, wms, 2, 3)
            assert calls[-1] == ('SELECT "seq", "at", "source", "sev", "kind", "data", "raw" FROM "wms"."journal" '
                                 'WHERE "seq" > %s AND "at" >= now() - %s ORDER BY "seq" LIMIT %s', (2, window, 3)), calls[-1]
            assert rows[0] == {"id": 3, "ts": "2026-01-02T08:00:03+08:00", "node": "picker", "level": "info", "code": "Y_PICK",
                               "fields": {"order": "o1"}, "line": "Y_PICK order=o1"}, ("換成標準的七欄、時間是 ISO 8601", rows[0])
            n = len(calls)
            got, last = eventdb.catch_up(conn, wms, 0, 3)
            assert [r["id"] for r in got] == list(range(1, 8)) and last == 7 and len(calls) - n == 3, "讀滿了接著讀（3、3、1 筆），不滿就停"
            n = len(calls)
            got, last = eventdb.catch_up(conn, wms, 1, 3)
            assert [r["id"] for r in got] == list(range(2, 8)) and len(calls) - n == 3, "剛好讀滿（3、3）還要再問一次，問到不滿才停"
            assert eventdb.catch_up(conn, wms, 7, 3) == ([], 7), "沒有新的：編號不變"
            assert eventdb.first(conn, wms, [("order", "o0"), ("ref", "o0")]) == 2
            assert calls[-1] == ('SELECT min("seq") FROM "wms"."journal" WHERE "at" >= now() - %s AND ("data" ->> %s = %s OR "data" ->> %s = %s)',
                                 (window, "order", "o0", "ref", "o0")), calls[-1]
            assert eventdb.first(conn, wms, [("order", "o9")]) is None and eventdb.first(conn, wms, []) is None
            assert eventdb.upto(conn, wms, 5) == {"id": 5, "ts": "2026-01-02T08:00:05+08:00"} and eventdb.upto(conn, wms, 0) is None
            assert calls[-1] == ('SELECT "seq", "at" FROM "wms"."journal" WHERE "seq" <= %s ORDER BY "seq" DESC LIMIT 1', (0,)), \
                ("編號不大於它的最後一筆：照主鍵往回找一筆、不帶時間範圍（很久沒有新紀錄時不用一直往回掃）", calls[-1])
            journal.append((8, datetime(2026, 1, 2, 8, 0, 8, tzinfo=tz), "packer", "warn", "Y_PACK", {"order": "o0"}, "Y_PACK order=o0"))
            n = len(calls)
            got = eventdb.recent(conn, wms, ["Y_PICK", "Y_PACK", "Y_PICK"], 3)
            head = 'SELECT "seq", "at", "source", "sev", "kind", "data", "raw" FROM "wms"."journal" WHERE "kind" = ANY(%s) AND "at" >= now() - %s'
            assert calls[n:] == [(head + ' ORDER BY "seq" DESC LIMIT %s', (["Y_PACK", "Y_PICK"], window, 3)),
                                 (head + ' AND "seq" < %s ORDER BY "seq" DESC LIMIT %s', (["Y_PACK", "Y_PICK"], window, 6, 3)),
                                 (head + ' AND "seq" < %s ORDER BY "seq" DESC LIMIT %s', (["Y_PACK", "Y_PICK"], window, 3, 3))], calls[n:]
            assert [r["id"] for r in got] == [8, 7, 6, 5, 4, 3, 2, 1], ("往前看的範圍裡全部、新的在前：讀滿了接著往前讀（3、3、2 筆），不滿就停", got)
            n = len(calls)
            assert [r["id"] for r in eventdb.recent(conn, wms, ["Y_PACK"], 1)] == [8] and len(calls) - n == 2, "剛好讀滿還要再問一次，問到不滿才停"
            n = len(calls)
            assert eventdb.recent(conn, wms, [], 3) == [] and len(calls) == n, "沒有要看的代碼：不查"
            journal.pop()
            assert all("o0" not in q and "o9" not in q for q, _ in calls), "值都當參數帶，不進查詢的字"
            assert [r["id"] for r in eventdb.ordered([{"id": 5, "ts": "2026-01-02T08:00:00.000010+08:00"},
                                                      {"id": 6, "ts": "2026-01-02T08:00:00.000005+08:00"},
                                                      {"id": 4, "ts": "2026-01-02T00:00:00.000010+00:00"}])] == [6, 4, 5], \
                "照時間（同一個時間點寫法不同也一樣）、再照編號"
            assert eventdb.load(spec(None)) == (None, []), "沒有 events_db：沒有讀法、不算寫錯"
            got = eventdb.load(spec({"service": {}, "view": "wms.journal; DROP TABLE x",
                                     "columns": {**{k: v for k, v in cols.items() if k != "line"}, "ts": "j.at", "colour": "c"}, "window_h": True}))
            assert got == (None, ["service 要寫 env 或 default（連線設定檔裡的名稱）",
                                  "view「wms.journal; DROP TABLE x」不是合格的名稱（英文、數字、底線，可以寫 schema.名稱）",
                                  "columns 的 ts「j.at」不是合格的名稱", "columns 少了 line",
                                  "columns 多了 colour（只認 id、ts、node、level、code、fields、line）", "window_h 要是大於 0 的數字（往前看幾小時）"]), got

        # 位置、狀態記憶、追蹤的測試（t_places、t_livestate、t_tracking）：假的第二個系統——倉庫（貨架、走道、單行區），讀法、欄位名、編號、
        # 路段的寫法都跟調度系統不一樣
        wms_cfg, wms_words, wms_topo = wms_world.WMS_CFG, wms_world.WMS_WORDS, wms_world.WMS_TOPO

        def t_places():
            # 位置（agent_core/retrieval/places.py；框架討論紀錄第 5 節〈st3p〉規則 5）：技能書的讀法檔讀得懂；假的第二個系統（倉庫：貨架、走道、單行區，
            # 欄位名、編號、路段的寫法都不一樣）照它的讀法與字典寫出一樣格式的句子——停在、到了、在路上、停在路段上（未確認）、定位不到、沒有位置、
            # 離線；屬性的值照字典說（括號裡的補充不說、數字帶單位、指到點的寫點）；只說讀法檔說的那幾種區域與區域裡幾台；附近的區域只在停著時量、
            # 超過距離不說；手上的工作、就在要去的那一點、兩站之間保留給哪一包（系統沒有這一欄就說手上沒有工作）；拓樸沒有的點、路段、區域與
            # 字典沒有的值照實寫、列出來；寫錯的讀法指出哪裡；追蹤用的簡短位置（點只寫名字、不帶屬性）與點的名字（namer）；
            # 讀法檔要寫 state.age（資料多舊，狀態記憶用；系統沒有這一欄寫空字串）
            from agent_core.retrieval import places
            real, bad = places.load(os.path.join(PROJECT, "skills_system", "rmf_dispatch", "rmf.service.json"))
            assert bad == [] and real["say"]["near"] and real["moving"]["under"] and real["state"]["reserved"], (real, bad)
            cfg, words, topo = wms_cfg, wms_words, wms_topo
            path = os.path.join(tmp, "wms_places.json")

            def spec(section):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"title": "倉庫", **({"places": section} if section is not None else {})}, f, ensure_ascii=False)
                return path
            wms, bad = places.load(spec(cfg))
            assert bad == [] and wms == cfg, bad
            carts = [("c1", True, "SO-9", "D-1"), ("c2", True, "", ""), ("c3", True, "SO-7", "A-1"), ("c4", False, "", ""),
                     ("c5", True, "", ""), ("c6", True, "", ""), ("c7", True, "SO-1", "Z-9"), ("c8", True, "", "")]
            state = {"carts": [{"cart": c, "connected": on, "order": o, "goal": g} for c, on, o, g in carts],
                     "holds": [{"cart": "c2", "on": "spot", "what": "A-1", "sure": True}, {"cart": "c4", "on": "aisle", "what": "X-1~D-1", "sure": False},
                               {"cart": "c7", "on": "spot", "what": "D-1", "sure": True}, {"cart": "c8", "on": "spot", "what": "W-1"}],
                     "zones": [{"zone": 7, "carts": ["c2", "c1"]}, {"zone": 10, "carts": ["c2"]}, {"zone": 99, "carts": ["c7"]}]}
            state["carts"][4].update(lost=True, near_spot="W-1", near_m=1.25)
            state["carts"][7].update(hold_for="SO-3")
            motion = {"carts": [{"cart": "c1", "leg": "X-1~D-1", "done": False}, {"cart": "c3", "leg": "X-1~A-1", "done": True},
                                {"cart": "c6", "leg": "A-1~D-1", "done": False}]}
            facts, problems = places.describe(wms, words, topo, state, motion)
            said = {f["robot"]: f["text"] for f in facts}
            zone7 = "在單行區「A 走道」裡（最多 1 台，入口 X-1 號點，先到先進，裡面現在 2 台：c2、c1）"
            shelf = "A-1 號點「A 排貨架」（貨架，車位 1 台，等候位 W-1 號點「等候位」）"
            assert said == {
                "c1": f"c1：在 X-1 號點往 D-1 號點「月台」的路上；{zone7}；手上有訂單 SO-9，要去 D-1 號點「月台」。",
                "c2": f"c2：停在 {shelf}；{zone7}；離 8 號禁區 1.5 公尺；手上沒有工作。",
                "c3": f"c3：到了 {shelf}；離 8 號禁區 1.5 公尺；手上有訂單 SO-7，就在要去的這一點。",
                "c4": "c4（離線）：停在 X-1 號點與 D-1 號點「月台」之間的路上（未確認）；手上沒有工作。",
                "c5": "c5：定位不到，離 W-1 號點「等候位」最近（1.25 公尺）；手上沒有工作。",
                "c6": "c6：沒有位置的資料（沒有占著點或路段，也沒有在走的路段）；手上沒有工作。",
                "c7": "c7：停在 D-1 號點「月台」（月台，車位 2 台）；在禁區「冷凍庫」裡面；手上有訂單 SO-1，要去的點寫 Z-9（拓樸上沒有）。",
                "c8": "c8：停在 W-1 號點「等候位」（COLD）；保留給訂單 SO-3，還沒有要去的點。",
            }, said
            assert sorted(problems) == sorted(["路段 A-1~D-1 不在拓樸上", "區域 99 不在拓樸上", "要去的點 Z-9 不在拓樸上",
                                               "字典沒有 Spot:role 的值 COLD 的說法"]), problems
            assert {f["robot"]: f["place"] for f in facts} == {
                "c1": "在 X-1 號點往 D-1 號點「月台」的路上", "c2": "停在 A-1 號點「A 排貨架」", "c3": "到了 A-1 號點「A 排貨架」",
                "c4": "停在 X-1 號點與 D-1 號點「月台」之間的路上（未確認）", "c5": "定位不到，離 W-1 號點「等候位」最近（1.25 公尺）",
                "c6": "沒有位置的資料（沒有占著點或路段，也沒有在走的路段）", "c7": "停在 D-1 號點「月台」", "c8": "停在 W-1 號點「等候位」"}, \
                ("簡短的位置（追蹤的進度用）：點只寫名字、不帶屬性", facts)
            name = places.namer(wms, topo)
            assert (name("A-1"), name("X-1"), name("Z-9")) == ("A-1 號點「A 排貨架」", "X-1 號點", None), "點的編號 → 名字；拓樸沒有的回 None"
            c1 = next(f for f in facts if f["robot"] == "c1")
            assert (c1["where"], c1["work"], c1["near"], [z["id"] for z in c1["zones"]]) == (
                {"kind": "on_edge", "from": "X-1", "to": "D-1"}, {"package": "SO-9", "target": "D-1", "reserved": ""}, [], ["7"]), "結構化的事實跟句子一樣"
            assert facts[7]["work"] == {"package": "", "target": "", "reserved": "SO-3"}, facts[7]
            unheld = {**wms, "state": {**wms["state"], "reserved": ""}}
            assert places.describe(unheld, words, topo, state, motion)[0][7]["text"] == "c8：停在 W-1 號點「等候位」（COLD）；手上沒有工作。", \
                "系統沒有「保留給哪一包」這一欄：照舊說手上沒有工作"
            assert places.describe(wms, words, topo, state)[0][0]["text"].startswith("c1：沒有位置的資料"), "沒有在走的資料：只看占用"
            ever = {**wms, "state": {**wms["state"], "seen": "ever"}}
            quiet = {**state, "carts": [{"cart": "c9", "connected": False, "ever": False, "order": "", "goal": ""}] + state["carts"][1:2]}
            assert [f["text"] for f in places.describe(ever, words, topo, quiet)[0]] == [
                "c9：還沒收過它的回報，不知道在哪；手上沒有工作。", f"c2：停在 {shelf}；{zone7}；離 8 號禁區 1.5 公尺；手上沒有工作。"], \
                ("有「收過回報沒」那一欄的系統：沒收過的照實說（不說離線）；收過的照舊", places.describe(ever, words, topo, quiet)[0])
            bare = places.describe(wms, {}, topo, state, motion)
            assert "字典沒有 Spot:role" in bare[1] and "字典沒有區域種類 ONEWAY 的說法" in bare[1] and "（role：SHELF，slots：1" in bare[0][1]["text"], \
                ("沒有字典：照原樣寫、列出來", bare)
            assert places.load(spec(None)) == (None, []), "沒有 places：沒有讀法、不算寫錯"
            broken = {**cfg, "topology": {k: v for k, v in cfg["topology"].items() if k != "ring"}, "state": "x",
                      "say": {**cfg["say"], "near": {"NOGO": -1}, "point": [], "sep": 3}}
            broken["topology"]["ends"] = ["a"]
            assert places.load(spec(broken)) == (None, ["places.topology.ends 沒寫或寫錯", "places.topology.ring 沒寫或寫錯", "places 少了 state",
                                                        "places.say.sep 沒寫或寫錯", "places.say.point 沒寫或寫錯", "places.say.near 沒寫或寫錯"]), \
                places.load(spec(broken))
            ageless = {**cfg, "state": {k: v for k, v in cfg["state"].items() if k != "age"}}
            assert places.load(spec(ageless))[1] == ["places.state.age 沒寫或寫錯"], places.load(spec(ageless))
            assert places.load(spec({**cfg, "state": {**cfg["state"], "age": ""}}))[1] == [], "系統沒有資料多舊這一欄：寫空字串"
            none = {**cfg["moving"], **dict.fromkeys(("steps", "step", "step_point", "step_in", "clock", "clock_unit"), "")}
            assert places.load(spec({**cfg, "moving": none}))[1] == [], "系統沒有排每一步幾點到：寫空字串"
            for bad_key in ({"clock": ""}, {"clock_unit": "min"}):
                assert places.load(spec({**cfg, "moving": {**cfg["moving"], **bad_key}}))[1] == [
                    "places.moving 寫了 steps（每一步幾點到），step、step_in、clock 也要寫、clock_unit 要是 s 或 ms"], bad_key
            with open(path, "w", encoding="utf-8") as f:
                f.write("{")
            assert places.load(path)[1][0].startswith("讀法檔讀不到"), "讀法檔壞了"

        def t_livestate():
            # 狀態記憶（agent_core/retrieval/livestate.py；框架討論紀錄第 5 節〈st4t〉規則 4）：假的第二個系統（倉庫）——還沒讀到、讀不到、資料太舊
            # （超過 LIVE_STALE_SEC 秒沒有新的）、即時狀態沒有這一台都照實說，不拿舊的當現在；讀不到時舊的留著、照樣變舊；資料的時間是讀到的時間
            # 減掉資料多舊（讀法檔 state.age；系統沒有這一欄、值不是數字或小於 0 當成剛讀的）；位置那一段照 places 的簡短位置（離線的照寫）；
            # 點的名字照拓樸；對不上的照 places 列出來
            from agent_core.common.config import LIVE_STALE_SEC
            from agent_core.retrieval.livestate import Memory
            state = {"carts": [{"cart": "c1", "connected": True, "order": "SO-9", "goal": "Z-9"}, {"cart": "c4", "connected": False, "order": "", "goal": ""}],
                     "holds": [{"cart": "c4", "on": "aisle", "what": "X-1~D-1", "sure": False}], "zones": [], "stale_s": 0.4}
            motion = {"carts": [{"cart": "c1", "leg": "X-1~D-1", "done": False}]}
            m = Memory(wms_cfg, wms_words, wms_topo)
            assert m.say("c1", 100.0) == "c1 的位置：還沒有讀到即時狀態" and not m.knows("c1")
            m.update(100.0, None)
            assert m.say("c1", 100.5) == "c1 的位置：還沒有讀到即時狀態（即時狀態讀不到）", m.say("c1", 100.5)
            m.update(101.0, state, motion)
            assert abs(m.at - 100.6) < 1e-9 and m.error == "" and m.problems == ["要去的點 Z-9 不在拓樸上"], (m.at, m.error, m.problems)
            assert (m.say("c1", 102.0), m.say("c4", 102.0)) == (
                "c1 在 X-1 號點往 D-1 號點「月台」的路上", "c4（離線） 停在 X-1 號點與 D-1 號點「月台」之間的路上（未確認）"), m.robots
            assert m.knows("c1") and m.knows("c4") and not m.knows("SO-9") and m.say("c9", 102.0) == "c9：即時狀態裡沒有這一台"
            assert m.say("c1", 100.6 + LIVE_STALE_SEC) == "c1 在 X-1 號點往 D-1 號點「月台」的路上", "剛好 LIVE_STALE_SEC 秒還算新的"
            assert m.say("c1", 100.6 + LIVE_STALE_SEC + 1.2) == f"c1 的位置：{int(LIVE_STALE_SEC + 1.2)} 秒沒有新的資料", m.say("c1", 107.0)
            m.update(110.0, None)                                          # 讀不到：舊的留著、照樣變舊、說原因
            assert m.knows("c1") and m.say("c1", 110.0) == "c1 的位置：9 秒沒有新的資料（即時狀態讀不到）", m.say("c1", 110.0)
            for age in ("x", -1, True, None):
                m.update(120.0, {**state, "stale_s": age}, motion)
                assert m.at == 120.0 and m.error == "", (age, m.at)
            m.update(121.0, {**state, "carts": state["carts"][1:]}, motion)
            assert m.say("c1", 121.0) == "c1：即時狀態裡沒有這一台" and not m.knows("c1"), "新的一份沒有列它：不留舊的"
            plain = Memory({**wms_cfg, "state": {**wms_cfg["state"], "age": ""}}, wms_words, wms_topo)
            plain.update(50.0, state, motion)
            assert plain.at == 50.0, "系統沒有資料多舊這一欄：當成讀到的那一刻"
            assert (m.point("A-1"), m.point("X-1"), m.point("Z-9")) == ("A-1 號點「A 排貨架」", "X-1 號點", None)
            # 還要幾秒到要去的那一點（eta）：照資料是幾點的扣到現在；不是問那一點、資料太舊、離線、沒有排是 None
            run = {"cart": "c1", "leg": "X-1~D-1", "done": False, "reported": 7.0, "path": [{"spot": "X-1", "due": 1.0}, {"spot": "D-1", "due": 27.0}]}
            go = {**state, "carts": [{**state["carts"][0], "goal": "D-1"}, {**state["carts"][1], "order": "SO-2", "goal": "D-1"}]}
            m.update(200.4, go, {"carts": [run, {**run, "cart": "c4"}]})
            assert m.at == 200.0 and m.eta("c1", "D-1", 203.0) == 17.0 and m.eta("c1", "X-1", 203.0) is None and m.eta("c4", "D-1", 203.0) is None, m.robots
            assert m.eta("c1", "D-1", 200.0 + LIVE_STALE_SEC + 1) is None and m.eta("c9", "D-1", 203.0) is None
            m.update(200.4, go, {"carts": [{**run, "path": []}]})
            assert m.eta("c1", "D-1", 203.0) is None

        def t_tracking():
            # 追蹤（agent_core/background/tracking.py；框架討論紀錄第 5 節〈st4t〉規則 3～7）：假的第二個系統（倉庫的訂單與推車：自己的卡、地圖、讀法與字典，
            # 系統的名稱只在資料）照同一份程式追——「/track」「追蹤」後面那一段；名字一樣的先、編號開頭（至少 TRACK_ID_MIN 個字）、名字裡有，
            # 好幾個列出來（還沒結束的只有一個就是它）、對不到交回（「追蹤是什麼意思」不搶）；只留帶著這一張或它的貨品的紀錄；進度照卡寫（名字、
            # 幾個架位、做完的一輪收成一格與花多久、正在走的每一步、退回幾次、等的那一步與等了多久、走完一輪寫「下一步」、車在哪照狀態記憶），
            # 到過的步驟或位置變了才寫新的一則；出事、完成、結束各說一次（字典的說明、欄位、停在哪）；狀態記憶太舊照實說；存檔、重新開從存檔
            # 接著讀（送過的不再送、沒變不重寫；走完的、別的卡、讀不到的不接）；沒有在追不讀網頁、不留狀態記憶
            from datetime import datetime, timedelta, timezone
            from agent_core.retrieval import datamap, flowcards, walker
            from agent_core.background import tracking
            from agent_core.execution.direct import parse_direct
            from agent_core.common.config import TRACK_ID_MIN
            tmap, bad = datamap.parse(wms_world.CART_MAP, "f.md")
            assert bad == [], bad
            maps, card = [("f.md", tmap)], flowcards.parse(fc_card, "f.md")[0][0]
            base = datetime(2026, 12, 17, 8, 0, 0, tzinfo=timezone(timedelta(hours=8)))

            def rec(i, t, code, level="info", **fields):
                return {"id": i, "ts": (base + timedelta(seconds=t)).isoformat(), "node": "wms", "level": level, "code": code, "fields": fields,
                        "line": code}

            def hms(t):
                return (base + timedelta(seconds=t)).astimezone().strftime("%H:%M:%S")
            rows = [rec(1, 0, "Y_IN", order="ord-0001", sku="第一單", bins="A-1、D-1"), rec(2, 1, "Y_IN", order="ord-0002", sku="第二單", bins="D-1"),
                    rec(3, 2, "Y_PICK", order="ord-0001", sku="s1", bin="A-1", cart="c3"),
                    rec(4, 3, "Y_MOVE", cart="c3"),                                         # 只寫車：不留
                    rec(5, 5, "Y_PACK", sku="s1", bin="A-1"),
                    rec(6, 6, "Y_PICK", order="ord-0002", sku="s9", bin="D-1"), rec(7, 7, "Y_PACK", sku="s9", bin="D-1"),   # 別的訂單與它的貨品
                    rec(8, 8, "Y_PICK", order="ord-0001", sku="s2", bin="D-1", cart="c1"), rec(9, 9, "Y_JAM", "warn", sku="s2", belt="3"),
                    rec(10, 10, "Y_PICK", order="ord-0001", sku="s2", bin="D-1", cart="c1"),   # 到過的又出現：退回揀貨
                    rec(11, 12, "Y_BOX", sku="s2"), rec(12, 14, "Y_OUT", order="ord-0001"), rec(13, 15, "Y_DROP", order="ord-0002", reason="缺貨")]
            assert [parse_direct(x) for x in ("/track 第一單", "/track「第一單」", "/track第一單", "/track", "/track  ", "/tracking 第一單", "追蹤 「第一單」",
                                              "請追蹤第一單", "/home/x 第一單", "/track/第一單")] == [
                ("track", "第一單"), ("track", "「第一單」"), ("track", "第一單"), ("track", ""), ("track", ""), ("tracking", "第一單"),
                None, None, None, None], "開頭是「/track」（直接叫技能；名字後面空白或中文字都算分開）；「追蹤 …」不再是程式認的開頭，交給 AI"
            assert walker.codes(card) == ["Y_DROP", "Y_IN", "Y_OUT"], walker.codes(card)
            seen = [rec(3, 2, "Y_IN", order="ord-0003", sku="第一單-補"), rec(2, 1, "Y_IN", order="ord-0002", sku="第二單"),
                    rec(1, 0, "Y_IN", order="ord-0001", sku="第一單")]                     # 最近的紀錄：新的在前

            def keys(target, got=seen):
                return [c["key"] for c in walker.find(card, maps, got, target)]
            everyone = ["ord-0003", "ord-0002", "ord-0001"]
            assert keys("第一單") == ["ord-0001"] and keys("單") == everyone, "名字一樣的先；名字裡有的好幾個都列"
            assert keys("ord-0002") == ["ord-0002"] and keys("ord-0001"[:TRACK_ID_MIN]) == everyone and keys("ord-0001"[:TRACK_ID_MIN - 1]) == []
            assert keys("是什麼意思") == [] and keys("「」") == [], "對不到：交回一般的對話"
            assert keys("「第一單」") == ["ord-0001"] and keys(" 『第一單』 ") == ["ord-0001"], "引號與前後的空白去掉再對"
            closed = [rec(5, 4, "Y_DROP", order="ord-0003"), rec(4, 3, "Y_OUT", order="ord-0002")] + seen
            assert keys("單", closed) == ["ord-0001"] and keys("第二單", closed) == ["ord-0002"], "好幾個都對到時還沒結束的只有一個就是它；名字一樣的結束了也對得到"
            listed = walker.candidates(card, maps, closed)
            assert [(c["key"], c["name"], c["ended"], c["since"]) for c in listed] == [
                ("ord-0003", "第一單-補", True, seen[0]["ts"]), ("ord-0002", "第二單", True, seen[1]["ts"]), ("ord-0001", "第一單", False, seen[2]["ts"])], \
                "看得到的最早那一筆的時間（新的在前讀，留最後一筆的）"
            assert [walker.choice(c) for c in listed[1:]] == [f"「第二單」{hms(1)}，已經結束", f"「第一單」{hms(0)}，還沒做完"], "按鈕的字：名字、時間、走完了沒"

            src, web, reads, now = FakeEvents(rows), {}, [], [0.0]           # 假的事件資料庫：前 n 筆看得到

            def get(path):
                reads.append(path)
                return {"/v1/layout": wms_topo, **web}.get(path)

            def clock():
                return base.timestamp() + now[0]

            def fleet(c3="W-1", c1_leg=None):
                web["/v1/fleet"] = {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}, {"cart": "c1", "connected": True, "order": "", "goal": ""}],
                                    "holds": [{"cart": "c3", "on": "spot", "what": c3, "sure": True}], "zones": [], "stale_s": 0.3}
                web["/v1/motion"] = {"carts": [{"cart": "c1", "leg": c1_leg, "done": False}] if c1_leg else []}
            root = os.path.join(tmp, "tracking_test")
            meanings = {"Y_JAM": {"meaning": "輸送帶卡住了。要人去清。"}, "Y_DROP": {"meaning": "訂單取消了"}}

            def board():
                return tracking.Board(root, card, maps, src, get, wms_cfg, wms_words, meanings, clock)
            folder = ""

            def lines():
                with open(os.path.join(folder, "progress.jsonl"), encoding="utf-8") as f:
                    return [json.loads(x)["line"] for x in f]

            def notices():
                path = os.path.join(folder, "notices.jsonl")
                if not os.path.exists(path):
                    return []
                with open(path, encoding="utf-8") as f:
                    return [(n["kind"], n["text"]) for n in map(json.loads, f)]

            def saved():
                with open(os.path.join(folder, "track.json"), encoding="utf-8") as f:
                    return json.load(f)
            b = board()
            fleet()
            b.tick()
            assert reads == [] and b.memory is None, "沒有在追：不讀網頁"
            src.n, now[0] = 2, 1.6
            got = b.start("單")
            assert [c["name"] for c in got["choices"]] == ["第二單", "第一單"] and reads == [] and not os.path.exists(root), ("好幾個：列出來、不開始", got)
            assert b.start("是什麼意思") is None and src.asked[-1] == ["Y_DROP", "Y_IN", "Y_OUT"] and reads == []
            tid = b.start("「第一單」")["started"]
            assert tid.endswith("_ord-0001") and reads == ["/v1/layout", "/v1/fleet", "/v1/motion"] and b.start("第一單") == {"already": tid}, (tid, reads)
            folder = os.path.join(root, tid)
            def says(done, now_at, past):
                """還沒做完的那一則：做完幾架位、現在那一段、走過的（收單 ✓ 之後）。"""
                return f"「第一單」（2 架位，做完 {done} 架位）：{now_at}。走過的：收單 ✓{past}"
            assert lines() == [says(0, "還沒揀貨（已等 2 秒）", "")] and notices() == [], lines()
            src.n, now[0] = 3, 3.2
            b.tick()
            first = "第 1 架位 A-1 號點「A 排貨架」"
            assert lines()[-1] == says(0, f"{first}還沒裝箱（已等 1 秒）｜c3 停在 W-1 號點「等候位」", " → 第 1 架位：揀貨 ✓"), lines()
            assert b.view(3600)[0]["notes"] == [NO_ETA, "字的意思：「第 1 架位」是這張訂單要去的架位，不是車現在的位置；「揀貨」是貨拿下來了，還沒裝箱；"
                                                "「裝箱」是這一架位的貨裝好了。"], ("還要多久、現在這一步的字：正在走的那一架位、最後走過的、在等的", b.view(3600)[0])
            now[0] = 4.5
            b.tick()
            assert len(lines()) == 2, "沒有新的紀錄、位置沒變：不寫新的一則（等了幾秒不算變）"
            fleet(c3="A-1")
            src.n, now[0] = 4, 4.8
            b.tick()
            assert lines()[-1] == says(0, f"{first}還沒裝箱（已等 3 秒）｜c3 停在 A-1 號點「A 排貨架」", " → 第 1 架位：揀貨 ✓"), lines()
            src.n, now[0] = 7, 7.4
            b.tick()
            assert [r["id"] for r in b.trackers[0].rows] == [1, 3, 5], "只留帶著這一張、或它的貨品的紀錄"
            assert lines()[-1] == says(1, "在等下一步的紀錄（已等 2 秒）｜c3 停在 A-1 號點「A 排貨架」", f" → {first} ✓ 花了 3 秒"), lines()
            assert b.view(3600)[0]["notes"] == [NO_ETA, "字的意思：「裝箱」是這一架位的貨裝好了。"], "走完一架位、下一筆還沒到：只說最後走過的"
            fleet(c3="A-1", c1_leg="X-1~D-1")
            src.n, now[0] = 9, 9.3
            b.tick()
            second, c1 = "第 2 架位 D-1 號點「月台」", "c1 在 X-1 號點往 D-1 號點「月台」的路上"
            assert lines()[-1] == says(1, f"{second}還沒裝箱（已等 1 秒）｜{c1}", f" → {first} ✓ 花了 3 秒 → 第 2 架位：揀貨 ✓"), lines()
            jam, jam_id = ("出事", f"「第一單」出事 ⚠ {hms(9)}（{second}）：WARN Y_JAM 輸送帶卡住了。（belt=3）｜{c1}"), f"出事 {rows[8]['ts']} Y_JAM"
            assert notices() == [jam], notices()
            now[0] = 9.6
            b.tick()
            assert notices() == [jam] and len(lines()) == 5, "出事只說一次"
            b2 = board()                                                   # harness 重新開
            assert b2.resume() == [tid] and b2.resume() == [] and b2.trackers[0].sent == {jam_id}, "從存檔接著追；在追的不再加"
            b2.tick()
            assert notices() == [jam] and len(lines()) == 5, "重新開：送過的不再送、沒變不重寫"
            src.n, now[0] = 10, 10.7
            b2.tick()
            assert lines()[-1] == says(1, f"{second}（退回 1 次）還沒裝箱（剛開始等）｜{c1}", f" → {first} ✓ 花了 3 秒 → 第 2 架位：揀貨 ✓"), lines()
            src.n, now[0] = 11, 13.1
            b2.tick()
            both = f"{first} ✓ 花了 3 秒 → {second} ✓ 花了 4 秒"
            assert lines()[-1] == says(2, f"在等下一步的紀錄（已等 1 秒）｜{c1}", f" → {both}"), lines()
            web["/v1/fleet"] = None
            now[0] = 19.3
            b2.tick()
            assert lines()[-1] == says(2, "在等下一步的紀錄（已等 7 秒）｜c1 的位置：6 秒沒有新的資料（即時狀態讀不到）", f" → {both}"), lines()
            fleet(c3="A-1", c1_leg="X-1~D-1")
            src.n, now[0] = 12, 20.2
            b2.tick()
            final = f"「第一單」（2 架位）：收單 ✓ → {both} → 出貨 ✓｜{c1}"
            assert lines()[-1] == final and notices() == [jam, ("完成", f"「第一單」出貨 ✓ {hms(14)}，收單後 14 秒（第 1 架位 3 秒、第 2 架位 4 秒）｜{c1}")], \
                (lines()[-1], notices())
            assert b2.trackers == [] and [t.id for t in b2.finished] == [tid] and b2.memory is None, "走完：拿掉、狀態記憶清掉"
            assert {k: saved()[k] for k in ("status", "name", "key", "first", "last", "line", "sent")} == {
                "status": "done", "name": "第一單", "key": "ord-0001", "first": 1, "last": 12, "line": final, "sent": sorted(["完成", jam_id])}, saved()
            done = b2.finished[0]
            kept = len(done.rows)
            done.feed(rows[:12])
            assert len(done.rows) == kept and jam_id in done.sent, "讀過的（編號不大於讀到的）不再收"
            n = len(reads)
            now[0] = 21.0
            b2.tick()
            assert len(reads) == n and b2.memory is None and board().resume() == [], "沒有在追：不讀網頁；走完的不再接著追"
            src.n, now[0] = 13, 21.5
            folder = os.path.join(root, b2.start("第二單")["started"])
            assert lines() == ["「第二單」（1 架位）：收單 ✓ → 第 1 架位 D-1 號點「月台」 ✓ 花了 1 秒 → 取消 ✗"], lines()
            assert notices() == [("結束", f"「第二單」取消 ✗ {hms(15)}，收單後 14 秒，停在第 1 架位 D-1 號點「月台」的「裝箱」：訂單取消了（reason=缺貨）")], notices()
            assert saved()["status"] == "ended" and b2.trackers == [], saved()
            for name, text in (("x_other", json.dumps({"status": "tracking", "flow": "別的", "key": "k", "first": 1})), ("x_broken", "{")):
                os.makedirs(os.path.join(root, name), exist_ok=True)
                with open(os.path.join(root, name, "track.json"), "w", encoding="utf-8") as f:
                    f.write(text)
            assert board().resume() == [], "別的卡、讀不到的存檔：不接"
            # 找得到的範圍（〈st4w〉規則 1；使用者 2026-12-18 問「送出去一陣子還抓得到嗎」）：要追的那一張之後又收、出 300 張（一張兩筆，超過以前看的
            # 最近 500 筆），名字與編號照樣對得到——對名字看往前看的範圍裡那幾種代碼的全部（範圍是讀法檔的 window_h，SQL 的測試在 t_eventdb）
            busy = [rec(1, 0, "Y_IN", order="ord-0100", sku="早上那單", bins="A-1")]
            for k in range(300):
                busy += [rec(2 + 2 * k, 1 + k, "Y_IN", order=f"ord-{k + 200:04d}", sku=f"後來的 {k}", bins="D-1"),
                         rec(3 + 2 * k, 2 + k, "Y_OUT", order=f"ord-{k + 200:04d}")]
            rows[:] = busy
            src.n, now[0] = len(busy), 400.0
            far = tracking.Board(os.path.join(tmp, "tracking_far"), card, maps, src, get, wms_cfg, wms_words, meanings, clock)
            assert far.start("早上那單")["started"].endswith("_ord-0100") and far.start("ord-0100") == {"already": far.trackers[0].id}, \
                "之後又收、出了 300 張：名字與編號照樣對得到"

        def t_case_flags():
            # 一句話一份（〈成長〉；待辦 #114；agent_core/records/cases.py）：交辦的句子——領域 session 的那一筆與它用的技能串在同一行；查不到的、沒過核對的、領域 session
            # 沒做完的標出來、整包過程留下來；都好的不標、不留（網頁那一半與 👍／👎 在 evals/gate/selftest.py 的 t_cases）
            from agent_core.records import cases
            q = "pkg 裡的 alpha 定義在哪個檔案的第幾行？"

            def go(main_answer, session):
                jid = agent.gate_store().new_id()
                agent.gate_store().save({"id": jid, "said": q})
                agent.case_begin(q)
                agent.case_gate({"job": jid, "label": "領域的事", "action": "交辦"}, False)
                events, _ = turn(q, FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"])] + main_answer, session=session))
                assert agent.case_end() == jid, "有回覆：給網頁放 👍／👎 的編號"
                return agent._case_lines(jid)[-1], [e["text"] for e in events if e["channel"] == "chat"][-1], os.path.isdir(os.path.join(tmp, "logs", "cases", jid))
            found = [ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha", "pkg"),
                     ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")]
            line, shown, kept = go([answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:1（def alpha）", ["pkg/mod.py:1"])])], found)
            assert line["flags"] == [] and not kept and line["reply"] == shown and [x["name"] for x in line["skills"]] == ["search_text", "search_text_totals", "domain_task"] \
                and len(line["jobs"]["domain_jobs"]) == 1, line
            line, _, kept = go([answer("沒找到。", [(1, "not_found", "找不到 alpha 的定義", [])])], found)
            assert line["flags"] == [cases.MISSING] and kept, line
            wrong = answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:999", ["pkg/mod.py:999"])])
            line, shown, kept = go([wrong, wrong], found)
            assert line["flags"] == [cases.UNCHECKED] and "沒有通過核對" in shown and kept, line
            line, _, kept = go([answer("沒做完。", [(1, "not_found", "領域 session 沒有回覆", [])])], ["RAW:不是 JSON"] * 8)
            assert line["flags"] == [cases.MISSING, cases.UNDONE] and kept, line

        def t_background_tail():
            # 領域 session 看得到現在在背景追的（待辦 #112；框架討論紀錄〈說提醒〉）：交辦單只有使用者的原話，不附的話它不知道在追哪一個，只能查了再猜。
            # 選的領域有在背景跑的技能（規格寫了 background：追蹤、提醒）、網頁登記了背景時，每一輪接在最後的動態區多在追的與在等的提醒（系統寫的那幾行，
            # 最近的通知不附）；沒在追的照實寫；選領域之前、別的領域、沒登記背景（CLI）都不附；主 session 的動態區照舊只有目錄
            from agent_core.domain_session import domain_session
            from agent_core.common import prompt_files
            head = prompt_files.load("harness/state_tail.md", "background", lines="").rstrip()
            none = prompt_files.load("harness/state_tail.md", "background_none")
            lines = ["- 在追：「第一單」（2 架位）：收單 ✓ → 第 2 架位：還沒揀貨（已等 3 秒）", "  - 在等的提醒：第 2 架位裝箱（原話：裝箱好叫我）",
                     "- 通知：「第一單」第 1 架位裝箱 ✓ 08:00:05"]
            want = f"{head}\n{lines[0]}\n  └ 在等的提醒：第 2 架位裝箱（原話：裝箱好叫我）"
            keep = (agent.background_status, agent.background_skills)
            try:
                agent.background_status = lambda: list(lines)
                assert agent.build_domain_tail(["rmf_dispatch"]).endswith("\n\n" + want), agent.build_domain_tail(["rmf_dispatch"])[-500:]
                assert agent.build_domain_tail(["repo_analysis", "rmf_dispatch"]).endswith(want)
                assert not any(head in t for t in (agent.build_domain_tail(), agent.build_domain_tail(["repo_analysis", "robotics_infra"]),
                                                   agent.build_state_tail())), "沒選領域、別的領域、主 session 不附"
                job = {"system": "", "messages": [{"role": "user", "content": "x"}], "steps": [], "domains": ["rmf_dispatch"]}
                session = domain_session.DomainSession(agent, agent.domain_registry())
                assert want in session._fit(job)[-1]["content"], "領域 session 的動態區看得到在追的"
                agent.background_status = lambda: []
                assert agent.build_domain_tail(["rmf_dispatch"]).endswith(f"{head}\n{none}"), "沒在追的照實寫"
                # 整個走一次：選領域之前沒有、選了調度系統的下一輪開始有；設的提醒沒有另外追別的，回覆後面程式補還沒按的那一句
                agent.background_status = lambda: list(lines)
                asked, rids = [], []

                def remind(raw):
                    asked.append(raw)
                    return "[PASS] 問使用者：「我會在 第 2 架位裝箱 時提醒你。對嗎？」——使用者在輸入框上面按了「對」才開始等。", [
                        {"channel": "track", "ask": {"ask": "x", "pick": {"id": "t", "key": "2:裝箱", "text": "第 2 架位裝箱"}}}]
                agent.background_skills = {"remind": remind}
                agent.unpressed = lambda: "提醒還沒開始等：要你在輸入框上面按「對」才會開始。"

                def report(messages):
                    rids.append(re.search(r"（存檔 #(\d+)", messages[-1]["content"]).group(1))
                    return ds("report", answers=[(1, "answered", "設好了：第 2 架位裝箱時提醒", [f"#{rids[0]}"])], reply="設好了")
                fake = FakeChat(main=[task("設提醒", ["裝箱好了跟我說"]),
                                      lambda m: answer("已經設好提醒了。", [(1, "answered", "第 2 架位裝箱時會提醒您", [f"#{rids[0]}"])])],
                                session=[ds("domains", domains=["rmf_dispatch"]), ds("skill", skill="remind"),
                                         fill(params=[("phrase", "裝箱好了跟我說", "裝箱好了跟我說")]), report])      # 提醒是技能檔：填表單（標準框架第 3 步）
                events, _ = turn("裝箱好了跟我說", fake)
                asks = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert len(asks) == 4 and head not in asks[0] and all(a.endswith(want) for a in asks[1:]) and asked == ["裝箱好了跟我說"], [a[-300:] for a in asks]
                shown = [e for e in events if e["channel"] in ("track", "chat")]
                assert shown[-1] == {"channel": "track", "note": agent.unpressed()} and shown[-2]["role"] == "assistant" \
                    and "已經設好提醒了" in shown[-2]["text"] and any("ask" in e for e in shown[:-2]), shown
            finally:
                agent.background_status, agent.background_skills = keep
                agent.unpressed = type(agent).unpressed

        def t_status():
            # 人問一台車在哪、一張訂單走到哪（agent_core/retrieval/status.py；框架討論紀錄〈問現況〉規則 1～3）：假的第二個系統（倉庫的訂單與推車：自己的卡、
            # 地圖、讀法與字典）照同一份程式答——車照 places.describe 那一句（手上、保留給的那一張寫名字；沒有工作不讀事件；讀不到事件時寫編號、附一句；
            # 大小寫不同只有一台的也算）；訂單照追蹤的那一行（跟背景的追蹤同一秒那一則一樣；做完、結束的不接車在哪）與通知（出事、完成、結束，不接車在哪；
            # 最近 BACKGROUND_NOTICES 則）；開頭寫資料是幾點的（網頁：讀的時間減掉多舊；事件：讀到的最後一筆），太舊照實說；好幾張列出來、
            # 對不到列車與最近的；只有在走的那一頁讀不到照樣答、開頭照實寫；沒寫、網頁讀不到、事件資料庫讀不到照原因說
            from datetime import datetime, timedelta, timezone
            from agent_core.retrieval import datamap, flowcards, places, status, walker
            from agent_core.background import tracking
            from agent_core.common.config import BACKGROUND_NOTICES, LIVE_STALE_SEC
            tmap, bad = datamap.parse(wms_world.CART_MAP, "f.md")
            assert bad == [], bad
            maps, card = [("f.md", tmap)], flowcards.parse(fc_card, "f.md")[0][0]
            base = datetime(2026, 12, 17, 8, 0, 0, tzinfo=timezone(timedelta(hours=8)))
            meanings = {"Y_JAM": {"meaning": "輸送帶卡住了。要人去清。"}, "Y_DROP": {"meaning": "訂單取消了"}}
            parts = {"flow": card, "maps": maps, "places": wms_cfg, "words": wms_words, "events": meanings, "db": {"window": timedelta(hours=2)},
                     "url": "http://127.0.0.1:9", "title": "倉庫"}

            def rec(i, t, code, level="info", **fields):
                return {"id": i, "ts": (base + timedelta(seconds=t)).isoformat(), "node": "wms", "level": level, "code": code, "fields": fields,
                        "line": code}

            def hms(t):
                return datetime.fromtimestamp(base.timestamp() + t).strftime("%H:%M:%S")
            rows = [rec(1, 0, "Y_IN", order="ord-0001", sku="第一單", bins="A-1、D-1"), rec(2, 1, "Y_IN", order="ord-0002", sku="第二單", bins="D-1"),
                    rec(3, 2, "Y_PICK", order="ord-0001", sku="s1", bin="A-1", cart="c3"), rec(4, 5, "Y_PACK", sku="s1", bin="A-1"),
                    rec(5, 6, "Y_PICK", order="ord-0002", sku="s9", bin="D-1"), rec(6, 7, "Y_PACK", sku="s9", bin="D-1"),
                    rec(7, 8, "Y_PICK", order="ord-0001", sku="s2", bin="D-1", cart="c1"), rec(8, 9, "Y_JAM", "warn", sku="s2", belt="3"),
                    rec(9, 12, "Y_BOX", sku="s2"), rec(10, 14, "Y_OUT", order="ord-0001"), rec(11, 15, "Y_DROP", order="ord-0002", reason="缺貨")]
            fleet = {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": "", "hold_for": "ord-0002"},
                               {"cart": "c1", "connected": True, "order": "ord-0001", "goal": "D-1"}],
                     "holds": [{"cart": "c3", "on": "spot", "what": "A-1", "sure": True}], "zones": [], "stale_s": 0.3}
            web = {"/v1/layout": wms_topo, "/v1/fleet": fleet, "/v1/motion": {"carts": [{"cart": "c1", "leg": "X-1~D-1", "done": False}]}}

            def get(path):
                return web.get(path)

            class Broken:
                calls = 0

                def recent(self, wanted):
                    Broken.calls += 1
                    raise RuntimeError("server closed the connection unexpectedly")
                first = after = recent
            src = FakeEvents(rows, n=8)
            now = base.timestamp() + 10.0
            said = {f["robot"]: f["text"] for f in places.describe(wms_cfg, wms_words, wms_topo, fleet, web["/v1/motion"])[0]}
            got = status.ask(parts, " 「c1」 ", src, get, now)
            want = said["c1"].replace("訂單 ord-0001", "訂單「第一單」")
            assert "訂單 ord-0001" in said["c1"] and want == "c1：在 X-1 號點往 D-1 號點「月台」的路上；手上有訂單「第一單」，要去 D-1 號點「月台」。", said
            assert (got["kind"], got["key"], got["say"]) == (status.ROBOT, "c1", want), got
            assert got["text"] == f"[PASS] c1 現在在哪（網頁的資料是 {hms(9.7)} 的）\n{want}\n{NO_ETA}\n{status.LINKED[True]}", ("在路上的多一句還要多久、在不在線", got["text"])
            assert status.ask(parts, "C1", src, get, now)["say"] == want, "大小寫不同、只有一台：就是它"
            assert "保留給訂單 ord-0002，還沒有要去的點" in said["c3"], said["c3"]
            assert status.ask(parts, "c3", src, get, now)["say"] == said["c3"].replace("保留給訂單 ord-0002", "保留給訂單「第二單」"), "保留給的那一張也寫名字"
            got = status.ask(parts, "c1", Broken(), get, now)
            assert got["kind"] == status.ROBOT and got["text"].split("\n")[1:] == [
                said["c1"], NO_ETA, status.LINKED[True], "（訂單的名字讀不到：事件資料庫讀不到，RuntimeError: server closed the connection unexpectedly；上面寫的是編號）"], got["text"]
            idle = {**fleet, "carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}]}
            web["/v1/fleet"], Broken.calls = idle, 0
            got = status.ask(parts, "c3", Broken(), get, now)
            assert got["say"].endswith("手上沒有工作。") and Broken.calls == 0, ("沒有工作：不讀事件", got)
            keep = web["/v1/fleet"]                                 # 在不在線另外一行（離線的寫上面是最後收到的；問每一台時不寫）
            web["/v1/fleet"] = {**fleet, "carts": [{"cart": "c3", "connected": False, "order": "", "goal": ""}]}
            assert status.ask(parts, "c3", src, get, now)["text"].split("\n")[-1] == status.LINKED[False] and "連線：" not in status.ask(parts, "全部", src, get, now)["text"]
            web["/v1/fleet"] = keep
            web["/v1/fleet"] = {**fleet, "stale_s": LIVE_STALE_SEC + 2.4}
            got = status.ask(parts, "c1", src, get, now)
            assert got["text"].split("\n")[0] == f"[PASS] c1 現在在哪（網頁的資料是 {hms(10 - LIVE_STALE_SEC - 2.4)} 的，已經 {int(LIVE_STALE_SEC + 2.4)} 秒沒有新的，不一定是現在）", got
            web["/v1/fleet"] = {**fleet, "carts": fleet["carts"] + [{"cart": k, "connected": True, "order": "", "goal": ""} for k in ("cx", "CX")]}
            assert status.ask(parts, "C1", src, get, now)["say"] == want and status.ask(parts, "CX", src, get, now)["say"].startswith("CX：")
            assert status.ask(parts, "Cx", src, get, now)["text"].startswith("[ERROR] 「Cx」對不到：即時狀態裡沒有這一台車"), "大小寫不同的有兩台：不猜"
            web["/v1/fleet"] = fleet

            # 對象寫「全部」（待辦 #110）：即時狀態列的每一台各一句，跟一台一台問的一樣（手上、保留給的那一張寫名字）；事件只讀一次、都沒有工作不讀；
            # 讀不到名字附一句；在走的那一頁讀不到照舊在開頭寫；一台都沒有照實寫
            both = {r: status.ask(parts, r, src, get, now)["say"] for r in ("c3", "c1")}
            got = status.ask(parts, "「全部」", src, get, now)
            assert (got["kind"], got["robots"], got["data_at"]) == (status.ROBOTS, both, now - 0.3) and "「第二單」" in both["c3"] and "「第一單」" in both["c1"], got
            assert got["text"] == f"[PASS] 即時狀態裡的 2 台車現在在哪（網頁的資料是 {hms(9.7)} 的）\n- {both['c3']}\n- {both['c1']}", got["text"]
            Broken.calls = 0
            got = status.ask(parts, "全部", Broken(), get, now)
            assert Broken.calls == 1 and got["robots"] == said and got["text"].split("\n")[-1].startswith("（訂單的名字讀不到："), got["text"]
            web["/v1/fleet"], web["/v1/motion"], Broken.calls = idle, None, 0
            got = status.ask(parts, "全部", Broken(), get, now)
            assert got["text"].split("\n")[0].endswith("；在走的路段讀不到（/v1/motion：讀不到），位置只照即時狀態）") and Broken.calls == 0 \
                and len(got["robots"]) == 1, got["text"]
            web["/v1/fleet"] = {**fleet, "carts": []}
            assert status.ask(parts, "全部", src, get, now)["text"].startswith("[PASS] 即時狀態裡的 0 台車現在在哪（")
            web["/v1/fleet"], web["/v1/motion"] = fleet, {"carts": [{"cart": "c1", "leg": "X-1~D-1", "done": False}]}

            # 問一個點現在能不能用（待辦 #138；讀法檔 places 的 spots，欄位名跟調度系統不一樣）：先說能不能用、再說為什麼——在充電、停著、給了誰（在不在路上）、有人先排了、空著；
            # 不能用的下面多一行什麼時候空出來（系統沒有預計；不寫車幾點到，小的模型會拿它當空出來的時間）；
            # 人說編號、「N 號點」「N 號站」、名字、後面多接幾個字都對得到；有事的全部列、其他的說幾個；系統沒有記的點只說有沒有車停著；工作寫名字，讀不到事件寫編號附一句
            spots = {"slots": [{"slot": "D-1", "parked": [], "given": ["j1"], "waiting": ["j2", "j9"], "room": 1}, {"slot": "A-1", "parked": ["c3"], "given": [], "waiting": [], "room": 2},
                               {"slot": "W-1", "parked": [], "given": [], "waiting": [], "room": 1}],
                     "jobs": [{"no": "j1", "by": "c1", "order": "ord-0001"}, {"no": "j2", "by": "", "order": "ord-0002"}]}
            motion = web["/v1/motion"]
            web["/v1/fleet"] = {**fleet, **spots}
            web["/v1/motion"] = {"carts": [{**motion["carts"][0], "reported": 50.0, "path": [{"spot": "D-1", "due": 78.3}]}]}
            dock = "D-1 號點「月台」現在不能用：已經留給 c1（還在路上）；有 2 個在排隊：訂單「第二單」（還沒配到車）、一個工作（還沒配到車）；沒有車停著。"
            freed = lambda asked, **more: (say(asked, **more), status.ask(parts, asked, src, get, now)["text"].split("\n"))[1][2:]
            for asked in ("D-1", "D-1 號點", "d-1號站", "月台", "「月台」", "D-1 號點「月台」", "月台 那邊"):
                got = status.ask(parts, asked, src, get, now)
                assert (got["kind"], got["key"], got["say"]) == (status.POINT, "D-1", dock), (asked, got)
            wait = "什麼時候空出來：系統沒有預計（要等 c1 用完離開）。"
            assert got["text"] == f"[PASS] D-1 號點「月台」現在怎樣（網頁的資料是 {hms(9.7)} 的）\n{dock}\n{wait}", got["text"]
            assert status.ask(parts, "D-1", Broken(), get, now)["text"].split("\n")[1:] == [
                dock.replace("訂單「第二單」", "訂單 ord-0002"), wait, "（訂單的名字讀不到：事件資料庫讀不到，RuntimeError: server closed the connection unexpectedly；上面寫的是編號）"]
            say = lambda asked, **more: (web.update({"/v1/fleet": {**fleet, **spots, **more}}), status.ask(parts, asked, src, get, now)["say"])[1]
            slot = lambda pid, **more: {"slots": [{"slot": pid, "parked": [], "given": [], "waiting": [], "room": 1, **more}]}
            assert say("A-1") == "A-1 號點「A 排貨架」還有 1 個位置：c3 停在這裡；沒有人在排隊。" and say("W-1") == "W-1 號點「等候位」現在空著，可以用：沒有車停著、沒有留給哪一台、沒有人在排隊。"
            assert say("A-1", **slot("A-1", parked=["c3"])) == "A-1 號點「A 排貨架」現在不能用：c3 停在這裡；沒有人在排隊。"
            plugged = [{**c, "plugged": True, "connected": False} for c in fleet["carts"]]
            assert say("A-1", carts=plugged, **slot("A-1", parked=["c3"])).startswith("A-1 號點「A 排貨架」現在不能用：c3 停在這裡充電（離線）；")
            assert say("W-1", **slot("W-1", waiting=["j2"])) == "W-1 號點「等候位」現在空著，可是有人先排了：有 1 個在排隊：訂單「第二單」（還沒配到車）；沒有車停著、沒有留給哪一台。"
            assert say("W-1", **slot("W-1", given=["j2"])).startswith("W-1 號點「等候位」現在不能用：已經留給訂單「第二單」（還沒配到車）；")
            assert [freed("A-1"), freed("W-1"), freed("W-1", **slot("W-1", waiting=["j2"])), freed("X-1")] == [[]] * 4, "能用的、有人先排的、系統沒有管的：不寫什麼時候空出來"
            assert freed("A-1", **slot("A-1", parked=["c3"])) == ["什麼時候空出來：系統沒有預計（要等 c3 用完離開）。"] and freed("W-1", **slot("W-1", given=["j2"])) == ["什麼時候空出來：系統沒有預計（要等排到的那一個用完離開）。"]
            assert say("X-1") == "X-1 號點：系統沒有在管誰可以用這一點（不是可以排隊的站）；現在沒有車停在這裡。" and "現在 c3 停在這裡。" in say("A-1", slots=[])
            web["/v1/fleet"] = {**fleet, **spots}
            got = status.ask(parts, "全部的架位", src, get, now)
            assert (got["kind"], list(got["points"])) == (status.POINTS, ["D-1", "A-1"]) and got["points"]["D-1"] == dock and got["text"].split("\n")[0] == f"[PASS] 全部的架位現在怎樣（網頁的資料是 {hms(9.7)} 的）" \
                and got["text"].split("\n")[-1] == "- 空著、可以用的：等候位。", got["text"]
            web["/v1/fleet"] = {**fleet, "slots": slot("W-1")["slots"] + slot("X-1")["slots"]}
            assert status.ask(parts, "全部的架位", src, get, now)["text"].split("\n")[1:] == ["- 空著、可以用的：等候位；沒有名字的點 1 個。"]
            web["/v1/fleet"] = {**fleet, **spots}                  # 只說了名字的一段：名字裡有它的每一個各一句
            got = status.ask(parts, "候位", src, get, now)
            assert got["kind"] == status.POINTS and got["text"].split("\n") == [f"[PASS] 名字裡有「候位」的 1 個架位現在怎樣（網頁的資料是 {hms(9.7)} 的）", "- " + say("W-1")], got["text"]
            web["/v1/fleet"] = {**fleet, **slot("X-1")}
            assert status.ask(parts, "全部的架位", src, get, now)["text"].split("\n")[1:] == ["- 空著、可以用的：沒有名字的點 1 個。"]
            bare = {**parts, "places": {k: v for k, v in wms_cfg.items() if k != "spots"}}
            assert status.ask(bare, "全部的架位", src, get, now)["kind"] is None and status.ask(bare, "A-1", src, get, now)["say"].endswith("現在 c3 停在這裡。"), "讀法檔沒有 spots：只說有沒有車停著"
            web["/v1/fleet"], web["/v1/motion"] = fleet, motion
            # 對象寫「還沒做完的<對象>」（領域手冊「沒說是哪一個」用）：還沒結束的每一個各一行進度（跟問一個時同一行）、新的在前，最後一行是這些字的意思（一樣的字只寫一次）；都結束了寫 0 個
            both = status.ask(parts, "還沒做完的訂單", src, get, now)
            each = [status.ask(parts, n, src, get, now) for n in ("第二單", "第一單")]
            assert (both["kind"], list(both["things"])) == (status.THINGS, ["ord-0002", "ord-0001"]) and both["text"].split("\n")[:3] == [f"[PASS] 還沒做完的訂單有 2 個（網頁的資料是 {hms(9.7)} 的）"] + [f"- {x['line']}" for x in each], both["text"]
            words = both["text"].split("\n")[3]
            assert len(both["text"].split("\n")) == 4 and words.startswith("字的意思：") and words.count("「揀貨」是") <= 1 and words.count("「裝箱」是") <= 1, words
            assert status.ask(parts, "「還沒做完的訂單」", FakeEvents(rows, n=11), get, now)["text"] == f"[PASS] 還沒做完的訂單有 0 個（網頁的資料是 {hms(9.7)} 的）。"
            assert status.ask(parts, "還沒做完的訂單", Broken(), get, now)["kind"] is None
            assert [c["key"] for c in walker.find(card, maps, src.recent(walker.codes(card)), "還沒做完的訂單")] == ["ord-0002", "ord-0001"], "背景的追蹤也認這個說法"

            # 卡寫了「開始」：多一行開始了沒、是哪一台在做（人常問；只給進度那一行時 AI 把收下、交給派工說成開始跑了）；做完一輪、下一筆還沒到的不猜；即時狀態不認得、沒記車的只說開始了；
            # 走完、結束的不寫；重新找車（退回到開始之前）的那一輪照現在的說
            begun = {**parts, "flow": flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", "- 開始：揀貨\n- 結束：Y_DROP 取消\n"), "f.md")[0][0]}
            # 沒說是哪一個：每一個下面多一行開始了沒（跟問一個時同一行）
            lines = status.ask(begun, "還沒做完的訂單", src, get, now)["text"].split("\n")
            assert [x.strip() for x in lines if x.startswith("  ")] == [x for one in ("第二單", "第一單") for x in status.ask(begun, one, src, get, now)["text"].split("\n") if x.startswith("開始了沒")] and len(lines) == 6, lines
            # 卡寫了「送的人」：多一行誰送的、幾點送的，走完的也寫；紀錄裡沒有照實說
            whose, sent = {**parts, "flow": flowcards.parse(fc_card.replace("- 結束：Y_DROP 取消\n", "- 送的人：Y_IN 的 by\n- 結束：Y_DROP 取消\n"), "f.md")[0][0]}, [dict(r, fields={**r["fields"], "by": "user07"}) if r["id"] == 1 else r for r in rows]
            assert [[x for x in status.ask(whose, one, FakeEvents(sent, n=n), get, now)["text"].split("\n") if x.startswith("誰送的")] for one, n in (("第一單", 3), ("第一單", 10), ("第二單", 3))] == [
                [f"誰送的、幾點送的：user07，{hms(0)}。"], [f"誰送的、幾點送的：user07，{hms(0)}。"], [f"誰送的、幾點送的：紀錄裡沒有寫是誰，{hms(1)}。"]]
            assert walker.sender(whose["flow"], {"sender": "", "sent": None}) == "誰送的：紀錄裡沒有寫。" and walker.sender(parts["flow"], {"sender": "", "sent": None}) == "", "沒有那一筆紀錄（別的地方送的）：時間也沒有；卡沒寫的不說"
            told = lambda n, one: [x for x in status.ask(begun, one, FakeEvents(rows, n=n), get, now)["text"].split("\n") if x.startswith("開始了沒")]
            no = lambda sec: [f"開始了沒：還沒開始，還沒有車在做（還沒揀貨，已等 {sec} 秒）。"]
            assert [told(n, "第一單") for n in (1, 3, 4, 7, 9, 10)] == [no(10), ["開始了沒：開始了，做的車是 c3。"], ["開始了沒：開始了，做完 1 架位。"], ["開始了沒：開始了，做的車是 c1。"],
                                                                 ["開始了沒：開始了，做完 2 架位。"], []] and [told(n, "第二單") for n in (2, 5, 11)] == [no(9), ["開始了沒：開始了。"], []], [told(n, "第一單") for n in range(1, 12)]
            assert status.ask(begun, "第一單", src, get, now)["text"].split("\n")[1:5] == [status.ask(parts, "第一單", src, get, now)["line"], NO_ETA, "開始了沒：開始了，做的車是 c1。",
                                                                                      "要去的架位：第 1 架位 A-1 號點「A 排貨架」、第 2 架位 D-1 號點「月台」。"], "人常問的，一件一行直接說"
            # 訂單：跟背景的追蹤同一秒那一則一樣（規則 1）
            def board_at(n, target):
                clock = [now]
                b = tracking.Board(os.path.join(tmp, f"status_board_{n}"), card, maps, FakeEvents(rows, n=n), get, wms_cfg, wms_words, meanings,
                                   lambda: clock[0])
                tid = b.start(target)["started"]
                view = next(v for v in b.view(3600) if v["id"] == tid)
                return view["line"], [x["text"] for x in view["notices"]]
            line, said_bg = board_at(8, "第一單")
            got = status.ask(parts, "第一單", src, get, now)
            assert (got["kind"], got["key"], got["name"], got["status"]) == (status.THING, "ord-0001", "第一單", walker.TRACKING), got
            assert got["line"] == line == ("「第一單」（2 架位，做完 1 架位）：第 2 架位 D-1 號點「月台」還沒裝箱（已等 2 秒）｜c1 在 X-1 號點往 D-1 號點「月台」的路上。"
                                           "走過的：收單 ✓ → 第 1 架位 A-1 號點「A 排貨架」 ✓ 花了 3 秒 → 第 2 架位：揀貨 ✓"), (got["line"], line)
            words = "字的意思：「第 2 架位」是這張訂單要去的架位，不是車現在的位置；「揀貨」是貨拿下來了，還沒裝箱；「裝箱」是這一架位的貨裝好了。"
            assert got["notes"] == [NO_ETA, words], ("進度下面：還要多久、現在這一步的字是什麼意思（流程卡寫的）", got["notes"])
            jam = f"「第一單」出事 ⚠ {hms(9)}（第 2 架位 D-1 號點「月台」）：WARN Y_JAM 輸送帶卡住了。（belt=3）"
            assert said_bg == [jam + "｜c1 在 X-1 號點往 D-1 號點「月台」的路上"] and got["notices"] == [jam], "通知一樣、不接車在哪"
            way = "要去的架位：第 1 架位 A-1 號點「A 排貨架」、第 2 架位 D-1 號點「月台」。"        # 這一張要走哪幾輪（卡的「計畫」）：還沒開始的那幾輪也寫
            assert got["text"] == "\n".join([f"[PASS] 「第一單」走到哪（事件讀到 {hms(9)}、網頁的資料是 {hms(9.7)} 的）", line, NO_ETA, way, words, f"- 通知：{jam}"]), got["text"]
            # 系統排好了幾點到（讀法檔 moving 的 steps；〈再確認〉第五十九次）：最後一步是要去的那一點，用車回報的時刻減、再扣掉資料多舊（0.3 秒）——工作與車都寫；
            # 排的不是去那一點（上一趟的）、已經到了：照沒有排的寫；過了 LATE_SEC 秒還沒到照實說慢了
            motion = web["/v1/motion"]

            def planned(due, last="D-1", spot=None):
                web["/v1/motion"] = {"carts": [{**motion["carts"][0], "reported": 50.0, "path": [{"spot": "X-1", "due": 40.0}, {"spot": last, "due": due}]}]}
                web["/v1/fleet"] = {**fleet, "holds": fleet["holds"] + ([{"cart": "c1", "on": "spot", "what": spot, "sure": True}] if spot else [])}
                try:
                    return [status.ask(parts, x, src, get, now)["text"].split("\n") for x in ("第一單", "c1")]
                finally:
                    web["/v1/motion"], web["/v1/fleet"] = motion, fleet
            order, cart = planned(78.3)
            soon = f"照排程約 28 秒後到 D-1 號點「月台」（{hms(38)}）"
            assert order[2:5] == [f"還要多久：{soon}；整個訂單做完的時間系統沒有預計。", way, words] and cart[2] == f"還要多久：{soon}。", (order, cart)
            assert planned(50.9)[1][2] == "還要多久：照排程現在就要到 D-1 號點「月台」了。" and planned(45.0)[1][2].endswith("現在就要到 D-1 號點「月台」了。"), planned(45.0)
            order, cart = planned(30.3)
            assert cart[2] == f"還要多久：照排程 {hms(-10)} 就該到 D-1 號點「月台」了，慢了 20 秒、還沒到。" and "慢了 20 秒" in order[2], (order, cart)
            for due, last, spot in ((78.3, "A-1", None), (None, "D-1", None), (78.3, "D-1", "D-1")):
                order, cart = planned(due, last, spot)
                assert order[2] == NO_ETA and (cart[2:] == [NO_ETA, status.LINKED[True]] if spot is None else len(cart) == 3), (due, last, spot, order, cart)
            assert status.ask(parts, "ord-0001", src, get, now)["key"] == "ord-0001", "編號開頭也對得到"
            src.n = 10
            got = status.ask(parts, "第一單", src, get, now)
            line, said_bg = board_at(10, "第一單")
            done = f"「第一單」出貨 ✓ {hms(14)}，收單後 14 秒（第 1 架位 3 秒、第 2 架位 4 秒）"
            assert got["status"] == "done" and got["line"] == line.split("｜")[0] and "｜" not in got["line"], (got["line"], line)
            assert got["notices"] == [jam, done] and [x.split("｜")[0] for x in said_bg] == [jam, done], (got["notices"], said_bg)
            assert got["text"].split("\n")[0] == f"[PASS] 「第一單」已經走完（事件讀到 {hms(14)}）", got["text"]
            src.n = 11
            got = status.ask(parts, "第二單", src, get, now)
            assert got["status"] == "ended" and got["text"].split("\n")[0] == f"[PASS] 「第二單」已經結束（事件讀到 {hms(15)}）", got
            assert got["notices"] == [f"「第二單」取消 ✗ {hms(15)}，收單後 14 秒，停在第 1 架位 D-1 號點「月台」的「裝箱」：訂單取消了（reason=缺貨）"], got
            src.n = 2
            got = status.ask(parts, "單", src, get, now)
            assert got["kind"] == status.CHOICES and got["text"] == (f"[PASS] 「單」對到 2 個訂單，請使用者說是哪一個（再用那一個的名字查一次）：\n"
                                                                    f"- 「第二單」{hms(1)}，還沒做完\n- 「第一單」{hms(0)}，還沒做完"), got["text"]
            got = status.ask(parts, "沒有這張", src, get, now)
            assert got["kind"] is None and got["text"] == (
                "[ERROR] 「沒有這張」對不到：即時狀態裡沒有這一台車，地圖上沒有這個編號或名字的點，往前 2 小時的紀錄裡也沒有名字或編號對得到的訂單。即時狀態裡的車：c3、c1；"
                f"最近的訂單（新的在前）：「第二單」{hms(1)}，還沒做完、「第一單」{hms(0)}，還沒做完。下一步：照上面的名字再查一次（要每一台車時對象寫「全部」）；"
                "不知道是哪一個就問使用者。"), got["text"]
            # 通知最多 BACKGROUND_NOTICES 則（跟背景現況一樣）
            jams = rows[:2] + [rec(20 + k, 3 + k, "Y_JAM", "warn", order="ord-0001", belt=str(k)) for k in range(BACKGROUND_NOTICES + 2)]
            got = status.ask(parts, "第一單", FakeEvents(jams, n=len(jams)), get, now)
            assert len(got["notices"]) == BACKGROUND_NOTICES and got["notices"][-1].endswith(f"（belt={BACKGROUND_NOTICES + 1}）") \
                and got["text"].endswith("（之前還有 2 則通知沒列）"), got["text"]
            # 只有在走的那一頁讀不到（第四十三次）：照樣答，位置只照即時狀態（跟背景的追蹤一樣），開頭寫哪一頁、為什麼讀不到；還沒做完的訂單也一樣
            web["/v1/motion"], src.n = None, 8
            alone = {f["robot"]: f["text"] for f in places.describe(wms_cfg, wms_words, wms_topo, fleet, None)[0]}
            got = status.ask(parts, "c1", src, get, now)
            assert got["text"] == (f"[PASS] c1 現在在哪（網頁的資料是 {hms(9.7)} 的；在走的路段讀不到（/v1/motion：讀不到），位置只照即時狀態）\n"
                                   + alone["c1"].replace("訂單 ord-0001", "訂單「第一單」") + f"\n{status.LINKED[True]}") and alone["c1"] != said["c1"], got["text"]
            got = status.ask(parts, "第一單", src, get, now)
            assert got["text"].split("\n")[0] == (f"[PASS] 「第一單」走到哪（事件讀到 {hms(9)}、網頁的資料是 {hms(9.7)} 的；"
                                                  "在走的路段讀不到（/v1/motion：讀不到），位置只照即時狀態）") and "｜c1 沒有位置的資料" in got["line"], got
            web["/v1/motion"] = []
            assert "；在走的路段讀不到（/v1/motion：回應不是 JSON 物件）" in status.ask(parts, "c1", src, get, now)["text"]
            web["/v1/motion"] = {"carts": []}
            # 例外
            assert status.ask(parts, " 『』 ", src, get, now)["text"] == "[ERROR] 沒有寫要查哪一個：參數寫車的名字（每一台寫「全部」）、點的編號或名字，或訂單的名字、編號的開頭。"
            web["/v1/fleet"] = None
            assert status.ask(parts, "c1", src, get, now)["text"] == ("[ERROR] 讀不到網頁 http://127.0.0.1:9：網頁沒開，或位址不對（/v1/fleet：讀不到）。"
                                                                    "下一步：把這個原因照實告訴使用者。")
            web["/v1/fleet"] = []
            assert "（/v1/fleet：回應不是 JSON 物件）" in status.ask(parts, "c1", src, get, now)["text"]
            web["/v1/fleet"] = fleet

            def boom(path):
                raise ConnectionRefusedError(111, "Connection refused")
            assert status.ask(parts, "c1", src, boom, now)["text"].startswith("[ERROR] 讀不到網頁 http://127.0.0.1:9：網頁沒開，或位址不對（/v1/layout：ConnectionRefusedError: [Errno 111] Connection refused）")
            got = status.ask(parts, "第一單", Broken(), get, now)
            assert got["text"] == ("[ERROR] 「第一單」不是即時狀態裡的車；要對訂單得讀事件資料庫，讀不到：RuntimeError: server closed the connection unexpectedly。"
                                   "下一步：把這個原因照實告訴使用者（事件資料庫沒開、連線設定或帳號不對）。"), got["text"]

        def t_tracking_rebuild():
            # 事件資料庫重建或還原過（agent_core/background/tracking.py；框架討論紀錄第 5 節〈st4d〉規則 1、2）：假的第二個系統（倉庫的訂單）——跟一份照編號
            # 一直接下去的資料庫（沒有重建）比：中途換成編號從 1 重新算的，在追的每一張各說一次、之後的步驟與完成照樣說、進度一樣；新的資料庫還沒有
            # 紀錄時看不出來、不說；新的資料庫已經長過讀到的那一號也看得出來；還原成比較舊的備份（前面幾筆一樣）同一筆不再留（不多一次、不變成退回）；
            # 很久沒有新紀錄、斷線重連、那一號之前的都清掉了都不說；重新開照存檔接著讀（不回資料庫重讀：資料庫裡已經沒有前面的，進度照樣不倒退）；
            # 重建的時候沒在跑、之後才重新開也說一次；存檔多記這一張自己的紀錄（rows.jsonl）、讀到的那一筆的時間、別人的重複的值；
            # 讀不到事件資料庫的時候車的位置照樣讀、進度照樣寫（網頁的那一則跟存檔一樣）
            from datetime import datetime, timedelta, timezone
            from agent_core.retrieval import datamap, flowcards, walker
            from agent_core.background import tracking
            tmap, bad = datamap.parse(wms_world.CART_MAP, "f.md")
            assert bad == [], bad
            maps, card = [("f.md", tmap)], flowcards.parse(fc_card, "f.md")[0][0]
            base = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone(timedelta(hours=8)))

            def rec(t, code, **fields):
                return {"id": 0, "ts": (base + timedelta(seconds=t)).isoformat(), "node": "wms", "level": "info", "code": code, "fields": fields,
                        "line": f"{code} " + " ".join(f"{k}={v}" for k, v in fields.items())}

            def numbered(rows, start=1):
                return [dict(r, id=start + k) for k, r in enumerate(rows)]
            before = numbered([rec(0, "Y_IN", order="ord-0001", sku="第一單", bins="A-1、D-1"), rec(1, "Y_IN", order="ord-0002", sku="第二單", bins="D-1"),
                               rec(2, "Y_PICK", order="ord-0001", sku="s1", bin="A-1", cart="c3"), rec(3, "Y_MOVE", cart="c3"),
                               rec(5, "Y_PACK", sku="s1", bin="A-1")])
            later = [rec(8, "Y_PICK", order="ord-0001", sku="s2", bin="D-1", cart="c1"), rec(9, "Y_PICK", order="ord-0002", sku="s9", bin="D-1"),
                     rec(12, "Y_BOX", sku="s2"), rec(14, "Y_OUT", order="ord-0001")]
            whole = before + numbered(later, 6)                            # 沒有重建：一份資料庫照編號接下去
            fresh = numbered(later)                                         # 重建：新的資料庫從 1 重新算

            class Source:                                                  # 假的事件資料庫：db 是現在的那一份（重建、還原時換掉），前 n 筆看得到
                def __init__(self, db, n):
                    self.db, self.n, self.reads, self.down = db, n, [], False

                def visible(self):
                    if self.down:
                        raise OSError("連不上")
                    return self.db[:self.n]

                def first(self, pairs):
                    ids = [r["id"] for r in self.visible() if any(str(r["fields"].get(f)) == str(v) for f, v in pairs)]
                    return min(ids) if ids else None

                def after(self, last):
                    self.reads.append(last)
                    got = [r for r in self.visible() if r["id"] > last]
                    return got, (got[-1]["id"] if got else last)

                def recent(self, wanted):
                    return [r for r in reversed(self.visible()) if r["code"] in wanted]

                def upto(self, ident):
                    from evals import fake_events
                    return fake_events.upto(self.visible(), ident)
            web = {"/v1/layout": wms_topo, "/v1/motion": {"carts": []},
                   "/v1/fleet": {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}],
                                 "holds": [{"cart": "c3", "on": "spot", "what": "A-1", "sure": True}], "zones": [], "stale_s": 0.3}}
            now = [5.5]

            def board(src, name):
                return tracking.Board(os.path.join(tmp, "rebuild", name), card, maps, src, web.get, wms_cfg, wms_words, {},
                                      lambda: base.timestamp() + now[0])

            def files(b, tid, name):
                path = os.path.join(b.root, tid, name)
                if not os.path.exists(path):
                    return []
                with open(path, encoding="utf-8") as f:
                    return json.load(f) if name.endswith(".json") else [json.loads(x) for x in f if x.strip()]

            def said(b, tid, kind=None):
                return [(n["kind"], n["text"]) for n in files(b, tid, "notices.jsonl") if kind is None or n["kind"] == kind]

            def lines(b, tid):
                return [p["line"] for p in files(b, tid, "progress.jsonl")]

            def reset(name, k):
                return (walker.RESET, f"「{name}」⚠ 事件資料庫重建或還原過（讀到的第 {k} 號已經不是原來那一筆）：進度照已經記下的，之後照新的編號接著追")

            def go(b, src, steps):
                """照 steps（[(看得到幾筆, 時間)]）一次一次讀。"""
                for n, t in steps:
                    src.n, now[0] = n, t
                    b.tick()
            ref_src = Source(whole, 5)                                      # 對照：沒有重建
            now[0] = 5.5
            ref = board(ref_src, "ref")
            r1, r2 = ref.start("第一單")["started"], ref.start("第二單")["started"]
            go(ref, ref_src, [(5, 7.0), (7, 9.5), (7, 10.5), (9, 14.5)])
            done = f"「第一單」出貨 ✓ {(base + timedelta(seconds=14)).astimezone().strftime('%H:%M:%S')}，收單後 14 秒（第 1 架位 3 秒、第 2 架位 4 秒）"
            assert [k for k, _ in said(ref, r1)] == ["完成"] and said(ref, r1)[0][1].startswith(done) and said(ref, r2) == [], said(ref, r1)
            src = Source(before, 5)                                         # 重建：讀到第 5 號之後換成從 1 重新算的
            now[0] = 5.5
            b = board(src, "rebuilt")
            t1, t2 = b.start("第一單")["started"], b.start("第二單")["started"]
            src.db = fresh
            go(b, src, [(0, 7.0)])
            assert said(b, t1) == said(b, t2) == [] and lines(b, t1) == lines(ref, r1)[:len(lines(b, t1))], "新的資料庫還沒有紀錄：看不出來、不說"
            go(b, src, [(2, 9.5)])
            assert said(b, t1) == [reset("第一單", 5)] and said(b, t2) == [reset("第二單", 5)], ("在追的每一張各說一次", said(b, t1), said(b, t2))
            go(b, src, [(2, 10.5), (4, 14.5)])
            assert said(b, t1) == [reset("第一單", 5)] + said(ref, r1) and said(b, t2, walker.RESET) == [reset("第二單", 5)], \
                ("只說一次；之後的步驟與完成照樣說", said(b, t1))
            assert lines(b, t1) == lines(ref, r1) and lines(b, t2) == lines(ref, r2), ("進度跟沒有重建的一樣", lines(b, t1), lines(ref, r1))
            kept = files(b, t1, "rows.jsonl")
            assert [(r["id"], r["code"]) for r in kept] == [(1, "Y_IN"), (3, "Y_PICK"), (5, "Y_PACK"), (1, "Y_PICK"), (3, "Y_BOX"), (4, "Y_OUT")], \
                ("存檔多記這一張自己的紀錄：重建前後的都在", kept)
            info = files(b, t2, "track.json")
            assert (info["last"], info["last_ts"], info["foreign"], info["status"]) == (4, fresh[3]["ts"], ["s1", "s2"], "tracking"), info
            # 新的資料庫已經長過讀到的那一號（第 5 號換成別的）：看得出來
            grown = numbered([rec(6 + k / 10, "Y_MOVE", cart="c9") for k in range(5)] + later)
            src = Source(before, 5)
            now[0] = 5.5
            b = board(src, "grown")
            tg = b.start("第一單")["started"]
            src.db = grown
            go(b, src, [(9, 14.5)])
            assert said(b, tg) == [reset("第一單", 5)] + said(ref, r1) and lines(b, tg)[-1] == lines(ref, r1)[-1], said(b, tg)
            # 還原成比較舊的備份：前 3 筆一樣（同一筆不再留），之後的編號接著 3 往下
            restored = before[:3] + numbered(later, 4)
            src = Source(before, 5)
            now[0] = 5.5
            b = board(src, "restored")
            tr = b.start("第一單")["started"]
            src.db = restored
            go(b, src, [(7, 14.5)])
            kept = files(b, tr, "rows.jsonl")
            assert said(b, tr) == [reset("第一單", 5)] + said(ref, r1) and lines(b, tr)[-1] == lines(ref, r1)[-1] and "退回" not in lines(b, tr)[-1], \
                ("還原過：再讀到的同一筆不再留（不會多一次、不會變成退回）", lines(b, tr))
            assert len(kept) == len({(r["ts"], r["line"]) for r in kept}) == 6, kept
            # 不是重建：很久沒有新紀錄、斷線重連、那一號之前的都清掉了——都不說；重新開照存檔接著讀，不回資料庫重讀
            src = Source(whole, 5)
            now[0] = 5.5
            b = board(src, "plain")
            tp = b.start("第一單")["started"]
            go(b, src, [(5, 60.0), (5, 3600.0)])
            src.down = True
            try:
                b.tick()
                raise AssertionError("斷線要往外拋（網頁照實說讀不到）")
            except OSError:
                pass
            src.down = False
            go(b, src, [(5, 3601.0)])
            src.db = whole[5:]                                              # 那一號之前的都清掉了（例：過了往前看的範圍），新的還沒來
            go(b, src, [(0, 3602.0)])
            assert said(b, tp) == [], ("很久沒有新紀錄、斷線重連、那一號之前的都清掉了：不說", said(b, tp))
            src.reads.clear()
            b2 = board(src, "plain")                                        # harness 重新開：資料庫裡已經沒有前 5 筆
            assert b2.resume() == [tp] and src.reads == [], ("重新開：照存檔接著讀，不回資料庫重讀", src.reads)
            go(b2, src, [(2, 3603.0)])
            assert src.reads == [5] and said(b2, tp) == [] and "走過的：收單 ✓ → 第 1 架位" in lines(b2, tp)[-1], \
                ("從讀到的那一號接著讀、進度不倒退", src.reads, lines(b2, tp)[-1])
            # 重建的時候 harness 沒在跑，之後才重新開：也說一次、進度跟沒有重建的一樣
            src = Source(before, 5)
            now[0] = 5.5
            b = board(src, "down")
            td = b.start("第一單")["started"]
            src.db, src.n, now[0] = fresh, 2, 9.5
            b2 = board(src, "down")
            assert b2.resume() == [td]
            go(b2, src, [(2, 9.5), (2, 10.5), (4, 14.5)])
            assert said(b2, td) == [reset("第一單", 5)] + said(ref, r1) and lines(b2, td)[-1] == lines(ref, r1)[-1], (said(b2, td), lines(b2, td))
            # 事件資料庫讀不到的時候（重建中、唯讀帳號還沒建好）：車的位置照樣讀、進度照樣寫（位置變了寫一則），讀不到照樣往外拋（網頁照實說）——
            # 網頁上的那一則跟存檔一樣，不會因為讀不到事件資料庫就說車「幾秒沒有新的資料」（12.7 實際重建資料庫的試跑看到的）
            src = Source(whole, 5)
            now[0] = 5.5
            b = board(src, "outage")
            to = b.start("第一單")["started"]
            go(b, src, [(5, 7.0)])
            fleet = web["/v1/fleet"]
            web["/v1/fleet"] = dict(fleet, holds=[{"cart": "c3", "on": "spot", "what": "D-1", "sure": True}])
            src.down = True
            for t in (8.0, 10.0, 12.0, 14.0):                               # 讀不到超過 LIVE_STALE_SEC 秒
                now[0] = t
                try:
                    b.tick()
                    raise AssertionError("讀不到要往外拋（網頁照實說讀不到）")
                except OSError:
                    pass
            web["/v1/fleet"], src.down = fleet, False
            shown = next(v["line"] for v in b.view(0) if v["id"] == to)

            def unwaited(text):
                return re.sub(r"（(?:已等 [^）]*|剛開始等)）", "", text)
            assert "D-1" in lines(b, to)[-1] and "沒有新的資料" not in shown and unwaited(shown) == unwaited(lines(b, to)[-1]), \
                ("讀不到事件資料庫：位置照樣讀、進度照樣寫，網頁的那一則跟存檔一樣", lines(b, to)[-1], shown)

        def t_checks():
            # 定期檢查（agent_core/background/checks.py；框架討論紀錄第八十九次 ③b 前半的規則 B～E）：假的第二個系統（倉庫：自己的讀法檔、查法「要人看的」、checks 一節）照同一份程式——
            # 第一次讀只記下來；之後照 key 比，新的、解除的一次讀一則（state 欄位＋多久前；解除的寫列了多久）；skip 的（等級 low）不說；讀不到、清單算不出來記成
            # problem、不當成都解除；開關關著照樣比、不出，打開時說一次關著的時候幾件、不補發；重新開接著比（已經在清單上的不再說）；關著停下開著開始也說一次；
            # checks 一節寫錯的指出來；清單上說到的東西（listed）；名字照 check_add 一節寫了名字的那一種東西的名單（推來的事件收起來之後，第九十九次：還沒學過的
            # 讀一次、學過的不再讀；名單上沒有的寫原樣、不再讀；讀不到名單寫原樣、下一次再讀）；Service 接上開關、check_state、check_now、出錯照實記
            from datetime import datetime, timedelta, timezone
            from agent_core.background import checks, track
            from skills_system.scripts._api_common import Service
            alarms = {"label": "要人看的", "desc": "倉庫自己算好的要人看的每一件", "get": "/api/alarms", "stamp": "stamp",
                      "ready": {"field": "ok", "stop": True, "text": "倉庫還算不出來"}, "rows": "alarms", "key": {"path": "id"},
                      "fields": [{"path": "what", "codes": {"J": "卡住", "L": "斷線"}, "show_code": True}, {"path": "level", "label": "等級", "codes": {"high": "要處理", "low": "告知"}},
                                 {"path": "cart", "label": "推車"}, {"path": "order", "label": "訂單"}, {"path": "since", "label": "開始", "ago": True}, {"path": "note", "label": "備註"}],
                      "state": ["what", "level", "cart", "order"]}
            spec = {"title": "倉庫", "url": {"env": "X", "default": "http://wms", "how": "x"}, "views": {"alarms": alarms},
                    "checks": {"_說明": "x", "要人看": {"view": "alarms", "every_sec": 5, "skip": ["level=low"], "objects": {"車": "cart", "訂單": "order"}}}}
            items, bad = checks.items_from(spec)
            assert bad == [] and [(i["name"], i["label"], i["every"]) for i in items] == [("要人看", "要人看", 5.0)], (items, bad)
            wrong = dict(spec, checks={"a": {"view": "nope"}, "b": {"view": "alarms", "skip": ["level"]}, "c": {"view": "alarms", "objects": ["cart"]},
                                       "d": {"view": "alarms", "every_sec": "x"}})
            assert [b.split("：")[0] for b in checks.items_from(wrong)[1]] == ["checks 的「a」", "checks 的「b」", "checks 的「c」", "checks 的「d」"], checks.items_from(wrong)
            t0 = datetime(2026, 12, 26, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))
            at = lambda t: (t0 + timedelta(seconds=t)).timestamp()                         # noqa: E731
            hms = lambda t: datetime.fromtimestamp(at(t)).strftime("%H:%M:%S")             # noqa: E731

            def fetch_at(now):
                def fetch(_view):
                    t = round(now[0] - at(0))
                    if 50 <= t < 60:
                        return None, "連不上"
                    row = lambda k, what, lvl, cart, order="", since=0: {"id": k, "what": what, "level": lvl, "cart": cart, "order": order,     # noqa: E731
                                                                           "since": at(since), "note": "x"}
                    got = ([row("a0", "J", "high", "c0", since=-30)] if t < 70 else []) + ([row("a1", "L", "high", "c1", "o-1", 11)] if 12 <= t < 40 else []) \
                        + ([row("a2", "J", "low", "c2")] if 20 <= t < 30 else [])
                    return {"ok": not 60 <= t < 65, "stamp": now[0], "alarms": got}, None
                return fetch
            svc = Service("wms", spec)

            def run(store, until, on=lambda t: True, start=-1, c=None):
                now = [at(start)]
                c = c or checks.Checks(svc, "http://wms", store, fetch=fetch_at(now), clock=lambda: now[0])
                c.fetch, c.clock = fetch_at(now), lambda: now[0]
                for t in range(start, until + 1):
                    now[0] = at(t)
                    c.on = (lambda v: (lambda: v))(on(t))
                    c.tick()
                return c
            store = os.path.join(tmp, "checks_logs", "wms")
            c = run(store, 100)
            said = [(round(ln["at"] - at(0)), ln["new"], ln["gone"], ln["shown"]) for ln in c.state["lines"]]
            assert said == [(14, ["a1"], [], True), (44, [], ["a1"], True), (74, [], ["a0"], True)], said
            assert c.state["lines"][0]["text"] == f"「要人看」{hms(14)}：\n多了 1 件：\n- 斷線（L）｜等級 要處理｜推車 c1｜訂單 o-1｜開始 3 秒前", c.state["lines"][0]["text"]
            assert c.state["lines"][1]["text"] == f"「要人看」{hms(44)}：\n解除 1 件：\n- 斷線（L）｜等級 要處理｜推車 c1｜訂單 o-1（列了 30 秒）", c.state["lines"][1]["text"]
            assert c.state["lines"][2]["text"].endswith("- 卡住（J）｜等級 要處理｜推車 c0（列了 1 分 15 秒）"), c.state["lines"][2]["text"]
            st = c.state["items"]["要人看"]
            assert st["problem"] == "" and st["last"] == f"{hms(99)} 清單上 0 件，沒有變", st
            c2 = run(os.path.join(tmp, "checks_logs_p", "wms"), 62)
            assert c2.state["items"]["要人看"]["problem"] == f"{hms(59)} 讀不到：連不上" and len(c2.state["lines"]) == 2, c2.state["items"]["要人看"]
            c2 = run(os.path.join(tmp, "checks_logs_p", "wms"), 66, start=63, c=c2)
            assert c2.state["items"]["要人看"]["problem"] == f"{hms(64)} 倉庫還算不出來" and len(c2.state["lines"]) == 2, "讀不到、算不出來都不當成解除"
            # 開關：全程關著照樣比、不出；第 30 秒才打開：之前的不補發，說一次幾件
            off = run(os.path.join(tmp, "checks_logs_off", "wms"), 100, on=lambda t: False)
            assert [(round(ln["at"] - at(0)), ln["new"], ln["gone"], ln["shown"]) for ln in off.state["lines"]] == [x[:3] + (False,) for x in said], off.state["lines"]
            late = run(os.path.join(tmp, "checks_logs_late", "wms"), 100, on=lambda t: t >= 30)
            assert [(round(ln["at"] - at(0)), ln["check"], ln["shown"]) for ln in late.state["lines"]] == [(14, "要人看", False), (30, "", True), (44, "要人看", True), (74, "要人看", True)]
            assert late.state["lines"][1]["text"] == f"定期檢查打開了：關著的時候（{hms(-1)}～{hms(30)}）新的 1 件、解除 0 件，不補發，看「定期檢查」那一頁", late.state["lines"][1]
            # 重新開（存檔還在）：接著比，已經在清單上的 a1 不再當成新的；關著停下、開著開始說一次
            rs = os.path.join(tmp, "checks_logs_rs", "wms")
            run(rs, 30)
            again = run(rs, 100, start=31, c=checks.Checks(svc, "http://wms", rs))
            assert [(round(ln["at"] - at(0)), ln["new"], ln["gone"]) for ln in again.state["lines"]] == [x[:3] for x in said], again.state["lines"]
            ro = os.path.join(tmp, "checks_logs_ro", "wms")
            run(ro, 20, on=lambda t: False)
            back = run(ro, 25, start=21, c=checks.Checks(svc, "http://wms", ro))
            assert back.state["lines"][-1]["text"] == f"定期檢查打開了：關著的時候（{hms(-1)}～{hms(21)}）新的 1 件、解除 0 件，不補發，看「定期檢查」那一頁", back.state["lines"]
            assert c.listed() == {}, c.listed()
            mid = run(os.path.join(tmp, "checks_logs_mid", "wms"), 30)
            assert mid.listed() == {("車", "c0"): "要人看", ("車", "c1"): "要人看", ("訂單", "o-1"): "要人看"}, mid.listed()
            # 名字：訂單寫名字（check_add 一節的訂單讀 orders、名字是 title）；o-1 在 12～40 秒的清單上，每 5 秒讀一次（-1、4、9、14…）
            orders = {"label": "訂單", "get": "/api/orders", "rows": "orders", "key": {"path": "id"}, "fields": [{"path": "title", "label": "名字"}]}
            named = dict(spec, views=dict(spec["views"], orders=orders), check_add={"訂單": {"view": "orders", "name": "title"}})

            def named_run(store, roster, broken=()):
                reads, now = [], [at(-1)]
                alarms_at = fetch_at(now)

                def fetch(view):
                    if view.get("get") != "/api/orders":
                        return alarms_at(view)
                    reads.append(round(now[0] - at(0)))
                    return (None, "連不上") if reads[-1] in broken else ({"orders": roster}, None)
                k = checks.Checks(Service("wms", named), "http://wms", store, fetch=fetch, clock=lambda: now[0])
                for t in range(-1, 50):
                    now[0] = at(t)
                    k.tick()
                return k, reads
            one = [{"id": "o-1", "title": "揀貨單 1"}]
            k, reads = named_run(os.path.join(tmp, "checks_named", "wms"), one)
            texts = [ln["text"] for ln in k.state["lines"]]
            assert reads == [14] and texts[0].endswith("｜推車 c1｜訂單「揀貨單 1」｜開始 3 秒前") and "｜訂單「揀貨單 1」（列了 30 秒）" in texts[1], (reads, texts)
            k, reads = named_run(os.path.join(tmp, "checks_named_miss", "wms"), [])
            assert reads == [14] and k.state["lines"][0]["text"].endswith("｜推車 c1｜訂單 o-1｜開始 3 秒前"), ("名單上沒有的寫原樣、不再讀", reads, k.state["lines"])
            k, reads = named_run(os.path.join(tmp, "checks_named_down", "wms"), one, broken=(14,))
            texts = [ln["text"] for ln in k.state["lines"]]
            assert reads == [14, 19] and "｜訂單 o-1｜" in texts[0] and "｜訂單「揀貨單 1」（列了 30 秒）" in texts[1], ("讀不到名單寫原樣、下一次再讀", reads, texts)
            # Service：接上開關；check_state、check_now；出錯照實記、背景不停
            jobs = os.path.join(tmp, "checks_jobs")
            svc_c = checks.Checks(svc, "http://wms", os.path.join(tmp, "checks_svc", "wms"), fetch=fetch_at([at(15)]), clock=lambda: at(15))
            service = track.Service([track.Group(board=None, hours=1, thing="訂單")], jobs, checks=[svc_c], check_auto=False)
            assert svc_c.on() is False, "開關照 Service"
            service.check_auto = True
            assert svc_c.on() is True and service.check_state()["auto"] is True
            got = service.check_now("要人看")
            assert got["ok"] and got["item"]["last"] == f"{hms(15)} 第一次讀：清單上 2 件（之前就在的不算新的）" and len(got["item"]["now"]) == 2, got
            assert service.check_now("沒有的") == {"ok": False, "error": "沒有「沒有的」這一項（有 要人看）"}
            svc_c.fetch = lambda view: 1 / 0
            assert not service.check_now("要人看")["ok"] and service.check_state()["checks"][0]["problem"].startswith("定期檢查出錯：ZeroDivisionError"), service.check_state()

        def t_checks_mine():
            # 定期檢查你加的（③b 後半，框架討論紀錄第九十一、九十二次；量法在設計筆記 2.299）：假的第二個系統（倉庫：推車、訂單，自己的讀法檔與 check_add 一節）照同一份程式——
            # check_add 寫錯指出來；新增一項的按鈕（種類、名單、欄位）照讀法檔與現在的名單；核對（種類、東西、欄位、低於只配寫了的、秒數、分鐘、名單上沒有、讀不到名單、
            # 名字重複）；程式取的名字與那一句；某個東西的現況：低於多少（第一次看已經低於也說、變成低於與不低於了才說、代碼寫的值不算數字）、變了才說（第一次只記、
            # 寫哪幾欄從什麼變成什麼）；太久沒動（同一步說一次、它或相關的推車在內建那一項的清單上先不說、做完的不再看、換了一步重算）；存在 added.json、重新開接著比
            # 不重說、移除、內建的不能移除、關掉不看、改了從第一次看重新開始；Service 的 check_change
            from datetime import datetime, timedelta, timezone
            from agent_core.background import checks, track
            from agent_core.common.config import CHECK_ADD_EVERY_DEFAULT, CHECK_ADDED_NAME
            from skills_system.scripts._api_common import Service
            alarms = {"label": "要人看的", "desc": "倉庫自己算好的要人看的每一件", "get": "/api/alarms", "stamp": "stamp",
                      "ready": {"field": "ok", "stop": True, "text": "倉庫還算不出來"}, "rows": "alarms", "key": {"path": "id"},
                      "fields": [{"path": "what", "codes": {"L": "斷線"}, "show_code": True}, {"path": "cart", "label": "推車"}, {"path": "order", "label": "訂單"}],
                      "state": ["what", "cart", "order"]}
            carts = {"label": "推車", "desc": "每台推車", "get": "/api/carts", "stamp": "stamp", "ready": {"field": "ok", "stop": True, "text": "倉庫還算不出來"},
                     "rows": "carts", "key": {"path": "id"}, "state": ["state", "spot"],
                     "fields": [{"path": "state", "title": "在做什麼", "codes": {"go": "在走", "idle": "閒著"}}, {"path": "spot", "label": "位置"},
                                {"path": "power", "label": "電力", "codes": {"-1": "沒有回報"}}]}
            orders = {"label": "訂單", "desc": "每張訂單", "get": "/api/orders", "stamp": "stamp", "rows": "orders", "key": {"path": "oid"}, "state": ["phase", "step", "cart"],
                      "fields": [{"path": "title", "label": "名稱"}, {"path": "phase", "label": "階段"}, {"path": "step", "label": "第幾步"}, {"path": "cart", "label": "推車"}]}
            spec = {"title": "倉庫", "url": {"env": "X", "default": "http://wms", "how": "x"}, "views": {"alarms": alarms, "carts": carts, "orders": orders},
                    "checks": {"要人看": {"view": "alarms", "every_sec": 5, "objects": {"車": "cart", "訂單": "order"}}},
                    "check_add": {"_說明": "x", "車": {"view": "carts", "fields": ["power"], "below": ["power"]},
                                  "訂單": {"view": "orders", "name": "title", "fields": ["phase"], "still": ["phase", "step", "cart"], "open": ["phase=doing", "phase=held"],
                                           "with": {"車": "cart"}}}}
            kinds, bad = checks.kinds_from(spec)
            assert bad == [] and list(kinds) == ["車", "訂單"] and kinds["訂單"]["with"] == {"車": "cart"}, (kinds, bad)
            wrong = dict(spec, check_add={"a": {"view": "nope"}, "b": {"view": "carts", "fields": ["nope"]}, "c": {"view": "carts", "fields": ["power"], "below": ["state"]},
                                          "d": {"view": "orders", "open": ["phase"]}, "e": {"view": "orders", "with": ["cart"]}, "f": {"view": "orders", "name": "nope"}})
            assert [b.split("：")[0] for b in checks.kinds_from(wrong)[1]] == [f"check_add 的「{x}」" for x in "abcdef"], checks.kinds_from(wrong)
            t0 = datetime(2026, 12, 26, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))
            at = lambda t: (t0 + timedelta(seconds=t)).timestamp()                         # noqa: E731
            hms = lambda t: datetime.fromtimestamp(at(t)).strftime("%H:%M:%S")             # noqa: E731
            down = []                                                                      # 讀不到的那幾秒（核對「讀不到名單不存」）

            def fetch_at(now):
                def fetch(view):
                    t = round(now[0] - at(0))
                    if t in down:
                        return None, "連不上"
                    if view.get("get") == "/api/alarms":
                        return {"ok": True, "stamp": now[0], "alarms": [{"id": "a1", "what": "L", "cart": "c1", "order": ""}] if 10 <= t < 80 else []}, None
                    if view.get("get") == "/api/carts":
                        got = [{"id": "c1", "state": "go" if t < 30 else "idle", "spot": "A" if t < 30 else "B", "power": 50 if t < 20 else 25 if t < 40 else 40},
                               {"id": "c2", "state": "idle", "spot": "D", "power": 20 if t < 60 else -1}] + ([{"id": "c3", "state": "idle", "spot": "C", "power": 90}] if t >= 70 else [])
                        return {"ok": True, "stamp": now[0], "carts": got}, None
                    if view.get("get") == "/api/orders":
                        got = [{"oid": "o-1", "title": "撿貨單一", "phase": "doing" if t < 200 else "done", "step": 1 if t < 150 else 2, "cart": "c1"}] \
                            + ([{"oid": "o-2", "title": "撿貨單二", "phase": "doing" if t < 50 else "done", "step": 1, "cart": "c2"}] if t >= 30 else [])
                        return {"ok": True, "stamp": now[0], "orders": got}, None
                    return None, f"沒有 {view.get('get')}"
                return fetch
            svc = Service("wms", spec)

            def make(store, now):
                return checks.Checks(svc, "http://wms", store, fetch=fetch_at(now), clock=lambda: now[0], on=lambda: True)

            def run(c, now, start, until):
                for t in range(start, until + 1):
                    now[0] = at(t)
                    c.tick()
                return c
            # 新增一項的按鈕：照讀法檔與現在的名單（太久沒動只列還沒做完的）
            now = [at(-1)]
            store = os.path.join(tmp, "checks_mine", "wms")
            c = make(store, now)
            opt = c.options("車")
            assert opt["things"] == [{"name": "車", "still": False, "event": False}, {"name": "訂單", "still": True, "event": False}] \
                and opt["roster"] == [{"key": "c1", "label": "c1"}, {"key": "c2", "label": "c2"}] and opt["every_default"] == CHECK_ADD_EVERY_DEFAULT, opt
            assert opt["fields"] == [{"path": "", "label": "現況（在做什麼、位置）", "below": False, "to": []}, {"path": "power", "label": "電力", "below": True, "to": []}], opt["fields"]
            noted = dict(carts, fields=[dict(carts["fields"][0], title="在做什麼（推車自己報的）")] + carts["fields"][1:])
            noted = checks.Checks(Service("wms", dict(spec, views=dict(spec["views"], carts=noted))), "http://wms", os.path.join(tmp, "checks_noted", "wms"),
                                  fetch=fetch_at(now), clock=lambda: now[0])
            assert noted.options("車")["fields"][0]["label"] == "現況（在做什麼、位置）", "欄位名字括號裡的說明不放進「現況」那個按鈕"
            now[0] = at(40)
            opt = c.options("訂單", "still")
            assert [x["label"] for x in opt["roster"]] == ["撿貨單一", "撿貨單二"] and opt["still"] == ["階段", "第幾步", "推車"], opt
            assert c.options("船", "still")["thing"] == "訂單", "沒有的東西：太久沒動先選能選的那一種"
            assert c.options("車", "still")["thing"] == "訂單", "網頁從現況換到太久沒動（東西還是車）：換成能選的那一種，不停在不能選的"
            now[0] = at(-1)
            # 核對：哪裡不對照實說、不存
            bad_ones = [({"kind": "x"}, "看什麼要是某個東西的現況、太久沒動、記了某一種事件其中一種"), ({"kind": "now", "thing": "船", "every": 30}, "哪一種東西要是車、訂單其中一種"),
                        ({"kind": "still", "thing": "車", "minutes": 5, "every": 30}, "車不能選太久沒動（讀法檔沒有寫看哪幾欄）"),
                        ({"kind": "now", "thing": "車", "every": 3}, "多久看一次要寫秒數，至少 5 秒"), ({"kind": "now", "thing": "車", "every": "x"}, "多久看一次要寫秒數，至少 5 秒"),
                        ({"kind": "now", "thing": "車", "field": "spot", "every": 30}, "看哪一樣要是現況或電力"),
                        ({"kind": "now", "thing": "車", "below": 30, "every": 30}, "「低於」只能配電力，要寫數字"),
                        ({"kind": "now", "thing": "車", "field": "power", "below": "x", "every": 30}, "「低於」只能配電力，要寫數字"),
                        ({"kind": "still", "thing": "訂單", "minutes": 0, "every": 30}, "多久算太久要寫分鐘數（大於 0）"),
                        ({"kind": "now", "thing": "車", "which": "c9", "every": 30}, "現在的名單上沒有這個車（c9）")]
            for raw, say in bad_ones:
                got = c.add(raw)
                assert not got["ok"] and got["error"] == say, (raw, got)
            down.append(-1)
            assert c.add({"kind": "now", "thing": "車", "which": "c1", "every": 30})["error"] == "讀不到車的名單（讀不到：連不上），先不存"
            down.clear()
            dry = c.add({"kind": "now", "thing": "車", "field": "power", "below": 30, "every": 5}, dry=True)
            assert dry == {"ok": True, "spec": dict(dry["spec"], name="全部的車的電力低於 30"), "say": "每 5 秒看全部的車的電力，低於 30 才說", "error": ""} and c.added == [], dry
            # 加三項：某個東西的現況（低於、變了才說）、太久沒動；名字與那一句是程式寫的
            want = [({"kind": "now", "thing": "車", "field": "power", "below": 30, "every": 5}, "全部的車的電力低於 30", "每 5 秒看全部的車的電力，低於 30 才說"),
                    ({"kind": "now", "thing": "車", "which": "c1", "every": 5}, "c1 的現況", "每 5 秒看 c1 的現況，變了才說"),
                    ({"kind": "still", "thing": "訂單", "minutes": 1, "every": 5}, "訂單停超過 1 分鐘",
                     "每 5 秒看全部還沒做完的訂單，階段、第幾步、推車都沒變超過 1 分鐘才說；同一步只說一次；「要人看」的清單上有它或它的推車（系統自己判了）就不另外說")]
            for raw, name, say in want:
                got = c.add(raw)
                assert got["ok"] and (got["spec"]["name"], got["say"]) == (name, say), got
            assert c.add(want[0][0])["error"] == "已經有「全部的車的電力低於 30」這一項：要改的話按那一張的「改」"
            with open(os.path.join(store, CHECK_ADDED_NAME), encoding="utf-8") as f:
                assert [x["name"] for x in json.load(f)] == [w[1] for w in want], "存在 added.json"
            run(c, now, -1, 130)
            said = [(round(ln["at"] - at(0)), ln["check"], ln["text"].split("\n", 1)[1]) for ln in c.state["lines"]]
            assert said == [(-1, "全部的車的電力低於 30", "低於 30 了（第一次看就是）：\n- 車 c2｜電力 20"),
                            (14, "要人看", "多了 1 件：\n- 斷線（L）｜推車 c1"),                                    # 內建的照舊
                            (24, "全部的車的電力低於 30", "低於 30 了：\n- 車 c1｜電力 25（上一次 50）"),
                            (34, "c1 的現況", "變了：\n- 車 c1｜在做什麼：在走 → 閒著；位置：A → B"),
                            (44, "全部的車的電力低於 30", "不低於 30 了：\n- 車 c1｜電力 40"),
                            (64, "全部的車的電力低於 30", "不低於 30 了：\n- 車 c2｜電力 沒有回報"),
                            (84, "要人看", "解除 1 件：\n- 斷線（L）｜推車 c1（列了 1 分 10 秒）"),
                            (84, "訂單停超過 1 分鐘", f"停在同一步超過 1 分鐘：\n- 訂單「撿貨單一」｜階段 doing｜第幾步 1｜推車 c1｜{hms(-1)} 起沒變")], said
            assert c.state["lines"][0]["text"].startswith(f"「全部的車的電力低於 30」{hms(-1)}：") and all(ln["shown"] for ln in c.state["lines"]), c.state["lines"][0]
            view = {it["name"]: it for it in c.view()["items"]}
            assert view["c1 的現況"]["last"] == f"{hms(129)} 在做什麼 閒著｜位置 B，沒有變" and view["c1 的現況"]["now"] == ["車 c1｜在做什麼 閒著｜位置 B"], view["c1 的現況"]
            assert view["訂單停超過 1 分鐘"]["now"] == [f"訂單「撿貨單一」｜階段 doing｜第幾步 1｜推車 c1｜2 分 10 秒沒變（{hms(-1)} 起）"], view["訂單停超過 1 分鐘"]["now"]
            assert view["要人看"]["mine"] is None and view["c1 的現況"]["mine"]["kind"] == "now" and c.listed() == {}, "內建的沒有 mine；你加的不進清單上說到的東西"
            # 重新開（存檔還在）：你加的還在、接著比（不重說）；換了一步重算、做完的不再看
            c = run(make(store, now), now, 131, 260)
            assert [it["name"] for it in c.items] == ["要人看"] + [w[1] for w in want] and len(c.state["lines"]) == len(said), c.state["lines"][len(said):]
            assert c.state["items"]["訂單停超過 1 分鐘"]["keys"] == {}, "做完的不再看"
            # 關掉不看（「現在看」照樣看）、移除、內建的不能移除、改了從第一次看重新開始
            assert c.switch("c1 的現況", False) == {"ok": True, "error": ""}
            read = c.state["items"]["c1 的現況"]["read"]
            run(c, now, 261, 280)
            assert c.state["items"]["c1 的現況"]["read"] == read, "關著的不看"
            c.tick("c1 的現況")
            assert c.state["items"]["c1 的現況"]["read"] == at(280), "現在看照樣看"
            assert c.remove("c1 的現況") == {"ok": True, "error": ""} and "c1 的現況" not in c.state["items"] and [x["name"] for x in c.added] == [want[0][1], want[2][1]]
            assert c.remove("c1 的現況") == {"ok": False, "error": "沒有你加的「c1 的現況」這一項"}
            assert c.remove("要人看") == {"ok": False, "error": "內建的寫在讀法檔（人改），這裡不能移除"}
            assert c.switch("訂單停超過 1 分鐘", False)["ok"]
            got = c.add(dict(want[2][0], minutes=2, on=True), replace="訂單停超過 1 分鐘")
            assert got["ok"] and [x["name"] for x in c.added] == ["全部的車的電力低於 30", "訂單停超過 2 分鐘"] and "訂單停超過 1 分鐘" not in c.state["items"], got
            assert c.added[1]["on"] is False, "改不動開關（表單上沒有開關，送來的開著不算；開關只在卡片上）"
            assert c.add(want[1][0], replace="沒有的")["error"] == "沒有你加的「沒有的」這一項"
            # Service：check_change 交給同一個領域的 Checks
            now2 = [at(25)]
            kw = make(os.path.join(tmp, "checks_svc_mine", "wms"), now2)
            kw.add({"kind": "now", "thing": "車", "which": "c1", "every": 10})
            service = track.Service([track.Group(board=None, hours=1, thing="訂單")], os.path.join(tmp, "checks_mine_jobs"), checks=[kw])
            assert service.check_change("options", {"thing": "車"})["roster"][0]["key"] == "c1"
            assert service.check_change("add", {"spec": {"kind": "now", "thing": "車", "every": 30}, "dry": True})["say"] == "每 30 秒看全部的車的現況，變了才說"
            assert service.check_change("switch", {"name": "c1 的現況", "on": False})["ok"] and service.check_change("remove", {"name": "c1 的現況"})["ok"]
            try:
                service.check_change("nope", {})
                raise AssertionError("沒有的動作要拋出")
            except ValueError:
                pass

        def t_checks_said():
            # 用說的設定期檢查（一個入口、兩個引擎，框架討論紀錄第一百次）與「記了某一種事件」：假的第二個系統（倉庫的推車、訂單，自己的 check_add 一節寫了 events）——
            # 句子裡的數字程式取（第幾不算、對到的名字先拿掉、單位）；events 寫錯指出來；記了某一種事件：按鈕（等級）照讀法檔、事件資料庫與資料地圖〈事件〉的關係，核對、名字與那一句；
            # 看一次：第一次從現在最後一號之後開始（之前的不算）、等級對又說到那個東西的才說（頓號分開的也算、學過的名字）、最多列幾筆、資料庫重建或還原過接著讀（那一句只跟著對到的說）、
            # 讀不到記下來下一次接著讀、說的時候附上人說的那一句、重新開不重說；asks：哪一個只照名單上的名字（只有數字的不算）、沒對到是全部、數字與單位、要數字的沒說照樣列（need）；
            # Service.ask 一個入口：程式對到一個條件不叫 AI、按了才加（跟用點的同一支、多存那一句）、網頁送來的對不上不加、沒說哪一個列名單上的每一個、還少數字照實問（沒有「對」）、
            # 已經有一樣的照實說、都沒對到照實說盯不了並列可以盯的（條件不列成按鈕）、在追的時機與條件一起列（給 AI 的條件寫「條件：」；按鈕上的字的提示只在 AI 挑到時機、沒有列可以盯的時附）、整個走完照舊；打字回對／不對；還沒按補的那一句；
            # 只列句子說到的東西的條件（第一百零一次，待辦 #195：名字、東西的字、按鈕上的字；沒說到的不給 AI）、兩邊都沒有可以列的不叫 AI（程式說盯不了、照樣存一筆）、名字裡的數字不算
            from datetime import datetime, timedelta, timezone
            from agent_core.background import checks, track, tracking
            from agent_core.retrieval import datamap, flowcards, lookup, roster
            from agent_core.common.config import CHECK_ADD_EVERY_DEFAULT, CHECK_ADDED_NAME
            from skills_system.scripts._api_common import Service
            # 句子裡的數字（程式取；待辦 #197 起在 roster：單位、比大小的方向——低、高，沒有是空的）
            assert roster.numbers("15 號點的車電力低於 30 叫我", drop=["15 號點"]) == [(30.0, "", "低")] \
                and roster.numbers("15 號點的車電力低於 30 叫我") == [(15.0, "", ""), (30.0, "", "低")], "對到的字先拿掉"
            assert roster.numbers("電力掉到 2 0% 以下、第 2 張單、第3步", ["%"]) == [(20.0, "%", "低")], "空白不算；「第」開頭的是第幾；以下寫在後面"
            assert roster.numbers("停超過 10 分鐘、1.5 小時、90秒、3 鐘頭、5分") == [(10.0, "分", "高"), (1.5, "小時", ""), (90.0, "秒", ""), (3.0, "小時", ""), (5.0, "分", "")]
            assert roster.numbers("tb9 電力低於 30 叫我") == [(30.0, "", "低")] and roster.numbers("amr_07 低於5%", ["%"]) == [(5.0, "%", "低")], "名單上沒有的名字裡的數字不算（名字的一部分）"
            # 待辦 #197：中文數字只在三種地方換（「第」後面、單位前面、比大小的字旁邊；百分之二十 → 20%），名字裡的、單獨一個「分」（十分＝很、三分之一）不動；
            # 英文的時間單位；單位只認時間的與讀法檔那一欄寫的（公尺、度當成沒有單位）；數字接著時間的單位不是名字（lookup.names）
            assert [roster._cn(x) for x in ("三十", "十二", "一百零五", "兩千三百", "一萬二千", "二〇二六")] == [30, 12, 105, 2300, 12000, 2026]
            assert roster.numerals("低於三十、二十以下、百分之十五、第十二站、十五分鐘、兩小時、三號倉、十分感謝、三分之一、一出錯誤") \
                == "低於30、20以下、15%、第12站、15分鐘、2小時、三號倉、十分感謝、三分之一、一出錯誤", roster.numerals("低於三十、二十以下、百分之十五、第十二站、十五分鐘")
            assert roster.numbers("電量低於三十叫我") == [(30.0, "", "低")] and roster.numbers("掉到百分之二十以下", ["%"]) == [(20.0, "%", "低")] \
                and roster.numbers("超過 10min、2h、3 hrs、90sec、5s、10hz") == [(10.0, "分", "高"), (2.0, "小時", ""), (3.0, "小時", ""), (90.0, "秒", ""), (5.0, "秒", ""), (10.0, "", "")]
            assert roster.numbers("速度低於 0.5 公尺、溫度超過 60 度", ["%"]) == [(0.5, "", "低"), (60.0, "", "高")], "不認得的單位當成沒有單位"
            assert lookup.names("停超過 10min、5s、1.5hr 就叫我，amr_07 跟 p0") == ["amr_07", "p0"], "數字接著時間的單位是多久，不是名字"
            # 待辦 #197：名字的開頭一段（到空白、符號、中英文交界；至少兩個字、不能只有數字）也算說了那個名字；整個名字對到的優先；同一段對到好幾個都列；第二站對得到「第 2 站」
            assert [roster.head(w) for w in ("夜班 WP_0815：三站", "p0取貨", "K-9 號點", "amr_07", "15 號點", "第 2 站", "東 區", "倉儲：二樓")] == [
                "夜班", "p0", "K-9", "", "", "", "", "倉儲"]
            assert roster.said("夜班 卡住了", ["夜班 甲", "夜班 乙", "早班"]) == {"夜班 甲": "夜班", "夜班 乙": "夜班"}, "同一段對到好幾個：都列"
            assert roster.said("夜班 甲 卡住了", ["夜班 甲", "夜班 乙"]) == {"夜班 甲": "夜班 甲"}, "整個名字對到的優先"
            assert roster.said("amr_07 卡住了", ["amr_08", "amr"]) == {} and roster.said("p0 到了", ["p0取貨"]) == {"p0取貨": "p0"} \
                and roster.said("P0取貨 到了", ["p0取貨"]) == {"p0取貨": "P0取貨"}, "英文數字的前後不能再接英文數字；不分大小寫"
            assert roster.said("第二站做完叫我", ["第 2 站", "做完", "第 1 站"]) == {"第 2 站": "第2站", "做完": "做完"} and roster.said("第十二站", ["第 1 站", "第 2 站"]) == {}
            assert checks._name_words("c1", "") == ["c1"] and checks._name_words("o-1", "「撿貨單一」") == ["撿貨單一"] and checks._name_words("7", "7") == [], \
                "按鈕上的字：名字（沒有是 key）；只有數字的不算"
            carts = {"label": "推車", "desc": "每台推車", "get": "/api/carts", "stamp": "stamp", "rows": "carts", "key": {"path": "id"}, "state": ["state"],
                     "fields": [{"path": "state", "label": "在做什麼"}, {"path": "power", "label": "電力", "unit": "%"}]}
            orders = {"label": "訂單", "desc": "每張訂單", "get": "/api/orders", "stamp": "stamp", "rows": "orders", "key": {"path": "oid"}, "state": ["phase", "step"],
                      "fields": [{"path": "title", "label": "名稱"}, {"path": "phase", "label": "階段"}, {"path": "step", "label": "第幾步"}]}
            spec = {"title": "倉庫", "url": {"env": "X", "default": "http://wms", "how": "x"}, "views": {"carts": carts, "orders": orders},
                    "check_add": {"車": {"view": "carts", "fields": ["power"], "below": ["power"], "events": {"錯誤": "error", "警告": "WARN"}},
                                  "訂單": {"view": "orders", "name": "title", "fields": ["phase"], "still": ["phase", "step"], "open": ["phase=doing"], "events": {"警告": "WARN"}}}}
            kinds, bad = checks.kinds_from(spec)
            assert bad == [] and kinds["車"]["events"] == {"錯誤": "ERROR", "警告": "WARN"} and kinds["訂單"]["events"] == {"警告": "WARN"}, (kinds, bad)
            for wrong in (["ERROR"], {"": "ERROR"}, {"錯誤": ""}, {"錯誤": 3}):
                got = checks.kinds_from(dict(spec, check_add={"車": dict(spec["check_add"]["車"], events=wrong)}))
                assert got[0] == {} and got[1][0].startswith("check_add 的「車」：events 寫錯"), (wrong, got)
            t0 = datetime(2026, 12, 27, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))
            at = lambda t: (t0 + timedelta(seconds=t)).timestamp()                         # noqa: E731
            hms = lambda t: datetime.fromtimestamp(at(t)).strftime("%H:%M:%S")             # noqa: E731
            now, down, cut = [at(0)], [], set()                                            # cut：讀不到的那幾個查法（待辦 #203）

            def fetch(view):
                if down or view["get"] in cut:
                    return None, "連不上" + (f" {view['get']}" if view["get"] in cut else "")
                t = round(now[0] - at(0))
                if view["get"] == "/api/carts":
                    return {"stamp": now[0], "carts": [{"id": "c1", "state": "go", "power": 50 if t < 100 else 25}, {"id": "c2", "state": "idle", "power": 80},
                                                       {"id": "7", "state": "idle", "power": 90}]}, None
                return {"stamp": now[0], "orders": [{"oid": "o-1", "title": "撿貨單一", "phase": "doing", "step": 1},
                                                    {"oid": "o-2", "title": "撿貨單二", "phase": "done", "step": 3}]}, None

            def rec(i, t, code, level, **fields):
                return {"id": i, "ts": (t0 + timedelta(seconds=t)).isoformat(), "node": "wms", "level": level, "code": code, "fields": fields, "line": code}
            rows = [rec(1, -50, "Y_JAM", "ERROR", cart="c1"),                              # 第一次看之前記的：不算
                    rec(2, 6, "Y_JAM", "ERROR", cart="c1", order="o-1"), rec(3, 7, "Y_JAM", "error", cart="c2"),
                    rec(4, 8, "Y_SLOW", "WARN", cart="c1、c2", order="o-1"),               # 頓號分開的兩台都算
                    rec(5, 9, "Y_PICK", "INFO", cart="c1"), rec(6, 10, "Y_JAM", "ERROR", sku="s1")]   # 等級不對、沒說到車的不算
            src = FakeEvents(rows, 1)
            tmap, bad = datamap.parse(wms_world.CART_MAP, "f.md")
            assert bad == [], bad
            events = {"source": src, "links": flowcards.related(None, [("f.md", tmap)])[0], "words": {"Y_JAM": {"meaning": "推車卡住了。要人去看"}, "Y_SLOW": {"meaning": "推車走得慢"}}}
            svc = Service("wms", spec)

            def make(name, ev=events):
                return checks.Checks(svc, "http://wms", os.path.join(tmp, name, "wms"), fetch=fetch, clock=lambda: now[0], on=lambda: True, events=ev)
            # 記了某一種事件：按鈕、核對、名字與那一句
            c = make("checks_said")
            opt = c.options("車", "event")
            assert [t["event"] for t in opt["things"]] == [True, True] and opt["thing"] == "車" \
                and opt["levels"] == [{"level": "ERROR", "label": "錯誤（ERROR）"}, {"level": "WARN", "label": "警告（WARN）"}], opt
            assert [t["event"] for t in make("checks_said_bare", None).options("車")["things"]] == [False, False], "沒有事件資料庫：不能選"
            only = make("checks_said_only", dict(events, links=lambda code: [("cart", "車")]))
            assert [t["event"] for t in only.options("車")["things"]] == [True, False], "資料地圖〈事件〉沒有連到訂單：訂單不能選"
            assert only.add({"kind": "event", "thing": "訂單", "level": "WARN", "every": 30})["error"] == \
                "訂單不能選記了某一種事件（讀法檔沒有寫 events，或沒有事件資料庫、資料地圖〈事件〉沒有連到訂單）"
            assert c.add({"kind": "event", "thing": "車", "level": "INFO", "every": 30})["error"] == "哪一種事件要是錯誤（ERROR）、警告（WARN）其中一種"
            one = c.add({"kind": "event", "thing": "車", "which": "c1", "level": "ERROR", "every": 5, "field": "power", "below": 3, "minutes": 2})
            assert one["ok"] and one["spec"]["name"] == "c1 記了錯誤" and one["say"] == "每 5 秒看新記下來的事件，說到 c1、等級是錯誤（ERROR）的才說" \
                and (one["spec"]["field"], one["spec"]["below"], one["spec"]["minutes"]) == ("", None, None), one
            two = c.add({"kind": "event", "thing": "訂單", "level": "WARN", "every": 5, "said": "訂單有警告就跟我說"})
            assert two["spec"]["name"] == "全部的訂單記了警告" and two["say"] == "每 5 秒看新記下來的事件，說到全部的訂單、等級是警告（WARN）的才說", two
            assert c.add({"kind": "event", "thing": "車", "level": "WARN", "every": 5})["spec"]["name"] == "全部的車記了警告"
            assert [it["view"] for it in c.items if it.get("mine")] == ["事件資料庫"] * 3
            # 看一次：第一次只記下現在最後一號；之後等級對、說到它的才說
            now[0] = at(5)
            c.tick()
            assert c.state["lines"] == [] and c.state["items"]["c1 記了錯誤"]["last"] == f"{hms(5)} 第一次看：從現在最後一筆（第 1 號）之後開始，之前記的不算"
            src.n = 6
            now[0] = at(11)
            c.tick()
            said = {ln["check"]: ln["text"] for ln in c.state["lines"]}
            assert said == {"c1 記了錯誤": f"「c1 記了錯誤」{hms(11)}：\n記了錯誤 1 筆：\n- {hms(6)} Y_JAM｜車 c1｜推車卡住了",
                            "全部的訂單記了警告": f"「全部的訂單記了警告」{hms(11)}：\n記了警告 1 筆：\n- {hms(8)} Y_SLOW｜訂單「撿貨單一」｜推車走得慢\n你說：「訂單有警告就跟我說」",
                            "全部的車記了警告": f"「全部的車記了警告」{hms(11)}：\n記了警告 1 筆：\n- {hms(8)} Y_SLOW｜車 c1、c2｜推車走得慢"}, said
            assert c.state["items"]["c1 記了錯誤"]["last"] == f"{hms(11)} 新記下來的 5 筆，1 筆是錯誤、說到它", c.state["items"]["c1 記了錯誤"]
            # 最多列幾筆
            rows += [rec(7, 12, "Y_JAM", "ERROR", cart="c1"), rec(8, 13, "Y_JAM", "ERROR", cart="c1")]
            src.n, keep = 8, checks.CHECK_EVENT_ROWS_MAX
            checks.CHECK_EVENT_ROWS_MAX = 1
            try:
                now[0] = at(17)
                c.tick()
            finally:
                checks.CHECK_EVENT_ROWS_MAX = keep
            assert len(c.state["lines"]) == 4 and c.state["lines"][-1]["text"] == \
                f"「c1 記了錯誤」{hms(17)}：\n記了錯誤 2 筆：\n- {hms(12)} Y_JAM｜車 c1｜推車卡住了\n（還有 1 筆沒列）", c.state["lines"][-1]
            # 資料庫重建或還原過：讀到的那一號換了一筆——從新的資料庫接著讀，時間不比讀過的那一筆新的不算；那一句跟著對到的說，沒對到的只寫在那一頁
            src.rows, src.n = [rec(1, -50, "Y_JAM", "ERROR", cart="c1"), rec(2, 12, "Y_JAM", "ERROR", cart="c1"), rec(3, 20, "Y_JAM", "ERROR", cart="c1")], 3
            now[0] = at(23)
            c.tick()
            note = f"事件資料庫重建或還原過（讀到的第 8 號已經不是原來那一筆）：從新的資料庫接著讀，時間不比 {hms(13)} 新的不算"
            assert [ln["text"] for ln in c.state["lines"][4:]] == [f"「c1 記了錯誤」{hms(23)}：\n{note}\n記了錯誤 1 筆：\n- {hms(20)} Y_JAM｜車 c1｜推車卡住了"], c.state["lines"][4:]
            assert c.state["items"]["全部的車記了警告"]["last"] == f"{hms(23)} {note}；新記下來的 1 筆，沒有對到的", c.state["items"]["全部的車記了警告"]
            # 讀不到：記在那一項，下一次接著讀
            src.after = lambda last: (_ for _ in ()).throw(RuntimeError("連不到\n第二行"))
            now[0] = at(29)
            c.tick()
            assert c.state["items"]["c1 記了錯誤"]["problem"] == f"{hms(29)} 讀不到事件資料庫：RuntimeError：連不到" and len(c.state["lines"]) == 5
            del src.after
            src.rows.append(rec(4, 30, "Y_JAM", "ERROR", cart="c1"))
            src.n = 4
            now[0] = at(35)
            c.tick()
            assert c.state["items"]["c1 記了錯誤"]["problem"] == "" and c.state["lines"][-1]["text"].endswith(f"- {hms(30)} Y_JAM｜車 c1｜推車卡住了"), c.state["lines"][-1]
            again = make("checks_said")
            now[0] = at(41)
            again.tick()
            assert [it["name"] for it in again.items if it.get("mine")] == ["c1 記了錯誤", "全部的訂單記了警告", "全部的車記了警告"] \
                and len(again.state["lines"]) == 6, "重新開：你加的還在、接著讀、不重說"
            # asks：用說的可以挑的（哪一個、數字由程式取）
            s2 = make("checks_said_asks")

            def left(said, drop=()):
                got, problems, _ = s2.asks(said, drop)
                assert problems == [], problems
                return tracking.narrow(said, got)
            found, kept = left("c1 電力低於 30 叫我")
            assert found == ["c1", "電力", "低於"] and [(o["engine"], o["domain"], o["thing"], o["which"], o["name"], o["text"], o["spec"], o["need"]) for o in kept] == [
                ("check", "wms", "車", "c1", "c1", "c1 的電力低於 30",
                 {"kind": "now", "thing": "車", "which": "c1", "field": "power", "below": 30.0, "every": CHECK_ADD_EVERY_DEFAULT, "minutes": None, "level": "", "to": ""}, "")], kept
            kept = left("電力低於 30")[1]
            assert [(o["which"], o["text"]) for o in kept] == [("", "全部的車的電力低於 30")], kept
            assert [(o["which"], o["name"], o["text"], o["spec"]["which"]) for o in s2.each(kept[0])] == [
                ("c1", "c1", "c1 的電力低於 30", "c1"), ("c2", "c2", "c2 的電力低於 30", "c2"), ("7", "", "7 的電力低於 30", "7")], "沒說哪一個：名單上的每一個"
            kept = left("c1 電力太低")[1]
            assert [(o["text"], o["spec"], o["need"]) for o in kept] == [("c1 的電力變了", kept[0]["spec"], ""), ("c1 的電力低於多少（還沒說數字）", None, "低於多少")], kept
            kept = left("撿貨單一 太久沒動就叫我")[1]
            assert [(o["which"], o["text"], o["need"]) for o in kept] == [("o-1", "「撿貨單一」停在同一步超過幾分鐘（還沒說數字；階段、第幾步都沒變）", "幾分鐘算太久")], kept
            assert [o["spec"]["minutes"] for o in left("撿貨單一 太久沒動超過 5 分鐘")[1]] == [5.0] and [o["spec"]["minutes"] for o in left("撿貨單一 太久沒動 1.5 小時")[1]] == [90.0]
            assert [o["need"] for o in left("撿貨單一 太久沒動 30 秒")[1]] == ["幾分鐘算太久"], "秒不算分鐘：照實問"
            assert [o["spec"]["below"] for o in left("c1 電力低於 30 或 20")[1]] == [30.0, 20.0], "兩個數字：兩個候選（交給 AI）"
            assert [o["spec"]["below"] for o in left("A-15 的 c1 電力低於 30", ["A-15"])[1]] == [30.0], "別的地方對到的字（追蹤的時機）裡的數字不算"
            # 待辦 #197：中文數字；比大小要說到那一欄（名字或讀法檔寫的單位）、數字只拿沒寫單位或那一欄單位的；方向相反的不拿（全是相反的不列、也不問數字）；英文的時間單位
            assert [o["text"] for o in left("c1 電力低於三十叫我")[1]] == ["c1 的電力低於 30"], "中文數字"
            assert [o["text"] for o in left("c1 電力掉到百分之二十以下")[1]] == ["c1 的電力變了", "c1 的電力低於 20"], "百分之二十：20%"
            assert [o["uses"] for o in left("c1 電力掉到百分之二十以下")[1]] == [None, 20.0] and [(o["spec"]["minutes"], o["uses"]) for o in left("撿貨單一 太久沒動 2 小時")[1]] == [(120.0, 2.0)], \
                "候選記下用了句子裡的哪一個數字（照人說的值：2 小時填 120 分鐘、用的是 2；track.Service._unused 看有沒有都用上）"
            assert [o["text"] for o in left("c1 低於 30% 叫我")[1]] == ["c1 的電力低於 30"], "只說了單位（讀法檔那一欄寫的 %）也算說到那一欄"
            below = lambda said: [o["text"] for o in s2.asks(said)[0] if o["spec"] is None or o["spec"]["below"] is not None]       # noqa: E731
            assert below("c1 速度低於 0.5 公尺叫我") == [] and below("c1 的溫度超過 60 度叫我") == [] and below("c1 電力超過 90 叫我") == [], \
                ("沒說到那一欄、方向相反：不列低於，也不問數字", below("c1 速度低於 0.5 公尺叫我"), below("c1 電力超過 90 叫我"))
            assert below("c1 電力超過 90 或低於 20") == ["c1 的電力低於 20"] and below("c1 電力低於 30 秒") == ["c1 的電力低於多少（還沒說數字）"], "單位不合的不拿"
            assert [o["spec"]["minutes"] for o in left("撿貨單一 太久沒動超過 10min")[1]] == [10.0] and [o["spec"]["minutes"] for o in left("撿貨單一 太久沒動 2h")[1]] == [120.0] \
                and [o["spec"]["minutes"] for o in left("撿貨單一 太久沒動三十分鐘")[1]] == [30.0], "英文的時間單位、中文數字"
            assert not [o for o in s2.asks("撿貨單一 太久沒動不到 5 分鐘")[0] if o["spec"] is None or o["spec"]["kind"] == "still"], "太久沒動不拿「不到」的"
            # 待辦 #197：名字的開頭一段（另一份訂單的名單：夜班 甲、夜班 乙、早班 WP_0815）——對到好幾個都列、不猜；整個名字對到的優先
            night = [{"oid": "o-7", "title": "夜班 甲", "phase": "doing", "step": 1}, {"oid": "o-8", "title": "夜班 乙", "phase": "doing", "step": 2},
                     {"oid": "o-9", "title": "早班 WP_0815", "phase": "doing", "step": 1}]
            spec2 = dict(spec, views=dict(spec["views"], orders=dict(orders, get="/api/night")))
            heads = checks.Checks(Service("wms", spec2), "http://wms", os.path.join(tmp, "checks_said_heads", "wms"), clock=lambda: now[0], on=lambda: True,
                                  fetch=lambda view: ({"stamp": now[0], "orders": night}, None) if view["get"] == "/api/night" else fetch(view))
            still = lambda said: [(o["which"], o["spec"]["minutes"]) for o in tracking.narrow(said, heads.asks(said)[0])[1]]      # noqa: E731
            assert still("夜班 太久沒動超過 5 分鐘") == [("o-7", 5.0), ("o-8", 5.0)], still("夜班 太久沒動超過 5 分鐘")
            assert still("夜班 甲 太久沒動超過 5 分鐘") == [("o-7", 5.0)] and still("早班 太久沒動超過 5 分鐘") == [("o-9", 5.0)]
            got = heads.asks("早班 有變就說")
            assert {o["which"] for o in got[0]} == {"o-9"} and track.Service._lost("早班 WP_0815 有變就說", [], got[2]) == [] \
                and track.Service._lost("WP_08 有變就說", [], got[2]) == ["WP_08"], "名單上的名字對得到；只說了前面幾個字的不算"
            assert [(o["text"], o["spec"]["level"]) for o in left("c1 一出錯誤就叫我")[1]] == [("事件紀錄記了 c1 的錯誤（ERROR）", "ERROR")]
            assert {o["which"] for o in left("7 號車電力低於 30")[1]} == {""}, "只有數字的名字不算哪一個"
            assert s2.asks("倉庫的門打開時叫我")[0] == [], "句子沒說到任何一種東西：一個條件都不列（待辦 #195）"
            assert {o["thing"] for o in s2.asks("車子停下來的時候叫我")[0]} == {"車"} and {o["thing"] for o in s2.asks("訂單的貨放好了叫我")[0]} == {"訂單"}, "說到東西的字：只列那一種"
            assert {o["thing"] for o in s2.asks("電力低於 30")[0]} == {"車"} and {o["thing"] for o in s2.asks("撿貨單一 有變就說")[0]} == {"訂單"}, "按鈕上的字、名單上的名字：只列那一種"
            got = s2.asks("c1 電力低於 30")[2]
            assert set(got) == {"車", "訂單"} and [m[0] for m in got["車"]] == ["c1", "c2", "7"], ("名單也回（同一次讀的；第一百零一次）", got)
            down.append(1)
            assert s2.asks("c1 電力低於 30")[1:] == (["讀不到車、訂單的名單（讀不到：連不上）"], {}), "讀不到的幾種寫成一段、原因一個（待辦 #203：網頁連不到時一句五百多字）"
            down.clear()
            cut.add("/api/orders")
            assert s2.asks("c1 電力低於 30")[1] == ["讀不到訂單的名單（讀不到：連不上 /api/orders）"], "只有一種讀不到：只寫那一種"
            cut.add("/api/carts")
            assert s2.asks("c1 電力低於 30")[1] == ["讀不到車、訂單的名單（讀不到：連不上 /api/carts）"], "原因只差網址：寫第一個讀不到的"
            cut.clear()
            # Service.ask：一個入口（沒有在追的，只有條件）
            jobs = os.path.join(tmp, "checks_said_jobs")
            mine = make("checks_said_svc")
            bg = track.Service([], jobs, checks=[mine])
            heard, notes = [], []

            def fake(pick=None, none=False, error=None):                        # 假的 AI：照劇本挑（hear.pick 的結果的樣子）
                def call(said, lines, unused):
                    heard.append((said, lines, unused))
                    return {"pick": pick, "none": none, "reason": "（測試）為什麼", "model": "假的", "ms": 7, "error": error,
                            "system": "（測試）system", "user": f"人說的話：{said}", "raw": "{}"}
                return call

            def job(jid):
                with open(os.path.join(jobs, jid, "job.json"), encoding="utf-8") as f:
                    return json.load(f)
            # 說了名字、名單上沒有：不挑、不叫 AI，照實說現在有哪些（以前當成沒說是哪一台，變成全部的車；第一百零一次）；名單讀不到的說讀不到、原因，不替人換成全部
            card = bg.ask("c9 電力低於 30 叫我", fake(), notes.append)
            assert heard == [] and notes == [] and card["by"] == "程式" and "pick" not in card and card["lost"] == ["c9"] and card["others"] == [] and "menu" not in card \
                and card["none"].startswith("名單上沒有「c9」（現在有——車：c1、c2、7；訂單：") and card["none"].endswith("）：照名單上的名字再說一次"), card
            assert (job(card["ask"])["card"]["lost"], job(card["ask"])["chosen"], mine.added) == (["c9"], None, []), "照樣存一筆、不加"
            assert track.run_remind("c9 電力低於 30 叫我", bg, fake())[0].startswith("[ERROR] 名單上沒有「c9」（現在有——"), "技能回的第一行就說"
            down.append(1)
            card = bg.ask("c1 電力低於 30 叫我", fake(), notes.append)
            down.clear()
            assert heard == [] and "pick" not in card and card["lost"] == ["c1"] \
                and card["none"] == "讀不到名單，對不出「c1」是哪一個（讀不到車、訂單的名單（讀不到：連不上））", card
            card = bg.ask("c1 電力低於 30 叫我", fake(), notes.append)
            say = "每 1 分鐘看 c1 的電力，低於 30 才說"
            assert heard == [] and notes == [] and card["by"] == "程式" and card["pick"] == {"id": "check:wms", "key": card["pick"]["key"], "text": "c1 的電力低於 30", "say": say} \
                and card["others"] == [] and "menu" not in card, ("程式對到一個條件：不叫 AI、先核對一次（程式寫的那一句）", card)
            assert mine.added == [] and not os.path.exists(os.path.join(tmp, "checks_said_svc", "wms", CHECK_ADDED_NAME)), "按之前不加"
            assert bg.pending_ask() == {"ask": card["ask"], "text": "我會在 c1 的電力低於 30 時提醒你。對嗎？"}
            assert bg.unpressed() == "定期檢查還沒加：要你在輸入框上面按「對」才會開始。" and bg.unpressed() == ""
            saved = job(card["ask"])
            picked = next(o for o in saved["options"] if str(o["n"]) == card["pick"]["key"])
            assert set(picked) == set(track.CHECK_KEYS) and picked["engine"] == "check" and picked["spec"]["below"] == 30.0 and saved["left"] == [picked["n"]] \
                and saved["hear"] is None and saved["pressed"] == [], saved
            for tid, key, ask in (("check:wms", "999", card["ask"]), ("check:nope", card["pick"]["key"], card["ask"]), ("check:wms", card["pick"]["key"], "")):
                assert bg.remind(tid, key, ask) == {"problem": "找不到這一項：要從用說的那一張卡片上按"}, (tid, key, ask)
            assert mine.added == [], "網頁送來的對不上：不加"
            assert bg.remind("check:wms", card["pick"]["key"], card["ask"]) == {"added": "c1 的電力低於 30", "say": say}
            click = make("checks_said_click").add({"kind": "now", "thing": "車", "which": "c1", "field": "power", "below": 30, "every": CHECK_ADD_EVERY_DEFAULT})["spec"]
            with open(os.path.join(tmp, "checks_said_svc", "wms", CHECK_ADDED_NAME), encoding="utf-8") as f:
                assert json.load(f) == [dict(click, said="c1 電力低於 30 叫我")], "跟用點的同一支、同一份：多存人說的那一句"
            assert job(card["ask"])["pressed"][-1]["answer"] == {"added": "c1 的電力低於 30", "say": say} and bg.pending_ask() is None
            now[0] = at(60)
            mine.tick()
            now[0] = at(121)
            mine.tick()
            assert [ln["text"] for ln in mine.state["lines"]] == [f"「c1 的電力低於 30」{hms(121)}：\n低於 30 了：\n- 車 c1｜電力 25（上一次 50）\n你說：「c1 電力低於 30 叫我」"], \
                mine.state["lines"]
            card = bg.ask("c1 電力低於 30 叫我", fake(), notes.append)
            assert "pick" not in card and card["none"] == "已經有「c1 的電力低於 30」這一項：要改的話按那一張的「改」" and card["others"] == [] and "menu" not in card, card
            assert track.run_remind("c1 電力低於 30 叫我", bg, fake())[0] == "[ERROR] 已經有「c1 的電力低於 30」這一項：要改的話按那一張的「改」。下一步：照實告訴使用者。"
            # 沒說哪一個：名單上的每一個列成按鈕，點了加那一個
            card = bg.ask("電力低於 20 叫我", fake(), notes.append)
            assert card["pick"]["text"] == "全部的車的電力低於 20" and [o["text"] for o in card["others"]] == ["c1 的電力低於 20", "c2 的電力低於 20", "7 的電力低於 20"], card
            assert bg.unpressed() == "定期檢查還沒加：要你在輸入框上面按「對」才會開始（不是這個就點別的）。"
            assert bg.remind(card["others"][1]["id"], card["others"][1]["key"], card["ask"])["added"] == "c2 的電力低於 20" and [sp["which"] for sp in mine.added] == ["c1", "c2"]
            # 還少一個數字：照實問、沒有「對」、不替人填
            card = bg.ask("c1 電力太低的時候叫我", fake(pick=1), notes.append)
            assert heard[-1][1] == ["條件：c1 的電力變了", "條件：c1 的電力低於多少（還沒說數字）"] and notes[-1] == "⏰ 程式對不出是哪一個（對到的字：c1、電力），請 AI 從 2 個條件裡挑一個…", heard
            need = "要盯的是「c1 的電力低於多少（還沒說數字）」：還少一個數字（低於多少），再說一次、帶數字（程式不替你填）"
            assert card["need"] == need and "pick" not in card and card["others"] == [] and bg.pending_ask() is None and card["by"] == "AI", card
            assert track.run_remind("c1 電力太低的時候叫我", bg, fake(pick=1))[0] == f"[PASS] {need}。"
            # 都沒對到：照實說盯不了，列可以盯的（條件不列成按鈕）；AI 連不到不說盯不了，照樣列可以盯的；給 AI 的只有說到的那一種東西的條件
            menu = ["定期檢查——車：現況、電力變了；電力低於多少；記了錯誤、警告的事件", "定期檢查——訂單：現況、階段變了；太久沒動（幾分鐘）；記了警告的事件"]
            for answer, none in ((fake(none=True), "現在盯不了你說的這個：可以提醒的時機、可以盯的條件裡都沒有對到"), (fake(error="連不到"), "程式對不出是哪一個（AI 連不到或回的不能用）")):
                card = bg.ask("車子停下來的時候叫我", answer, notes.append)
                assert card["none"] == none and card["menu"] == menu and card["others"] == [] and heard[-1][1] \
                    and all(x.startswith("條件：") and "全部的車" in x for x in heard[-1][1]), (card, heard[-1])
            # 句子沒說到任何一種東西、也沒有在追的：兩邊都沒有可以列的，不叫 AI（連不到也一樣），程式直接說盯不了、列可以盯的，照樣存一筆
            calls = len(heard)
            card = bg.ask("倉庫的門打開時叫我", fake(error="連不到"), notes.append)
            assert len(heard) == calls and card["by"] == "程式" and card["none"] == "現在盯不了你說的這個：可以提醒的時機、可以盯的條件裡都沒有對到" \
                and card["menu"] == menu and card["others"] == [] and job(card["ask"])["hear"] is None and job(card["ask"])["options"] == [], card
            text = track.run_remind("倉庫的門打開時叫我", bg, fake(none=True))[0]
            assert text == "[ERROR] 現在盯不了你說的這個：可以提醒的時機、可以盯的條件裡都沒有對到。下一步：照實告訴使用者現在盯不了，可以盯的是：\n- " + "\n- ".join(menu), text
            # 打字回「對嗎？」：對＝跟按對一樣，不對＝不加
            card = bg.ask("c2 一出錯誤就叫我", fake(), notes.append)
            assert bg.answer_ask(card["ask"], True)["text"] == "⏰ 好，加了定期檢查「c2 記了錯誤」：每 1 分鐘看新記下來的事件，說到 c2、等級是錯誤（ERROR）的才說。"
            card = bg.ask("撿貨單一 太久沒動超過 5 分鐘叫我", fake(), notes.append)
            assert card["pick"]["text"] == "「撿貨單一」停在同一步超過 5 分鐘（階段、第幾步都沒變）" and bg.answer_ask(card["ask"], False)["text"] == "⏰ 好，不加這一項。"
            assert [sp["name"] for sp in mine.added] == ["c1 的電力低於 30", "c2 的電力低於 20", "c2 記了錯誤"] and job(card["ask"])["pressed"][-1]["answer"] == "不對"
            # 待辦 #197：中文數字程式照樣對到；句子裡的數字沒用上的不自己挑（「超過 90」只剩「電力變了」：交給 AI）
            calls = len(heard)
            card = bg.ask("c2 電力低於四十叫我", fake(), notes.append)
            assert card["by"] == "程式" and card["pick"]["text"] == "c2 的電力低於 40" and len(heard) == calls, card
            gone = bg.answer_ask(card["ask"], None)                              # 對不對站判成其他（第一百一十一次）：整張取消，不加、那一筆記「取消」
            assert gone == {"text": "⏰ 剛剛那一項定期檢查沒有加（那一張收起來了）；要的話再說一次。", "events": [{"channel": "track", "answered": {
                "ask": card["ask"], "yes": False, "text": gone["text"], "others": [], "more": 0}}]} and job(card["ask"])["pressed"][-1]["answer"] == "取消" \
                and [sp["name"] for sp in mine.added][-1] == "c2 記了錯誤" and bg.pending_ask() is None, gone
            card = bg.ask("c1 電力超過 90 叫我", fake(none=True), notes.append)
            assert card["by"] == "AI" and heard[-1][1] == ["條件：c1 的電力變了"] and "pick" not in card and card["menu"] == menu, (card, heard[-1])
            # 交給 AI 時，句子裡的數字清單上都沒用上的照實附上（第一百零四次：只交清單，兩個模型都把「超過 90」挑成「變了」）；沒有就是空的（送出去的字跟以前一樣）
            assert heard[-1][2] == [90.0], heard[-1]
            bg.ask("c1 電力低於 30 或 20 叫我", fake(none=True), notes.append)
            assert heard[-1][1] == ["條件：c1 的電力低於 30", "條件：c1 的電力低於 20"] and heard[-1][2] == [], heard[-1]
            bg.ask("c1 電力太低的時候叫我", fake(none=True), notes.append)
            assert heard[-1][2] == [], heard[-1]
            # 在追的時機與條件一起列（假的第二個系統的卡：揀貨、裝箱）：程式先對兩邊一起；給 AI 的條件寫「條件：」；整個走完照舊；盯不了時列在追的時機與可以盯的
            flow = flowcards.parse(wms_world.REMIND_CARD, "f.md")[0][0]
            trows = [rec(1, 0, "Y_IN", "info", order="ord-0001", sku="第一單", bins="A-1、D-1"), rec(2, 2, "Y_PICK", "info", order="ord-0001", sku="s1", bin="A-1", cart="c3")]
            web = {"/v1/layout": wms_topo, "/v1/motion": {"carts": []},
                   "/v1/fleet": {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}], "holds": [], "zones": [], "stale_s": 0.3}}
            board = tracking.Board(os.path.join(tmp, "checks_said_track"), flow, [("f.md", tmap)], FakeEvents(trows, 2), web.get, wms_cfg, wms_words, {},
                                   lambda: t0.timestamp() + 3)
            both = track.Service([track.Group(board, 2, "訂單")], os.path.join(tmp, "checks_said_jobs2"), checks=[make("checks_said_both")])
            both.start("第一單")
            d1 = "第 2 架位 D-1 號點「月台」"
            card = both.ask("月台 裝箱叫我", fake(), notes.append)
            assert card["by"] == "程式" and card["pick"]["text"] == d1 + "裝箱" and not any(o["id"].startswith("check:") for o in card["others"]), card
            card = both.ask("c1 電力低於 30 叫我", fake(), notes.append)
            assert card["by"] == "程式" and card["pick"]["text"] == "c1 的電力低於 30", card
            card = both.ask("第二架位裝箱叫我", fake(), notes.append)
            assert card["by"] == "程式" and card["pick"]["text"] == d1 + "裝箱", ("第二架位對得到「第 2 架位」（待辦 #197）", card)
            card = both.ask("訂單的貨放好了叫我", fake(pick=0), notes.append)
            lines = heard[-1][1]
            assert notes[-1].endswith("個時機與條件裡挑一個…") and lines[0].startswith("「第一單」第 1 架位") and any(x.startswith("條件：") for x in lines) \
                and all(x.startswith(("「第一單」", "條件：")) for x in lines), lines
            assert card["hint"] == tracking.hint(flow), ("AI 挑到時機：教人下次用按鈕上的字", card)
            assert all("訂單" in x for x in lines if x.startswith("條件：")), ("說到訂單：只列訂單的條件", lines)
            card = both.ask("訂單的貨放好了叫我", fake(pick=next(k for k, x in enumerate(lines) if x.startswith("條件："))), notes.append)
            assert card["by"] == "AI" and (card.get("pick") or {"id": "check:"})["id"].startswith("check:") and "hint" not in card, \
                ("AI 挑到條件：不附追蹤的時機的字（跟挑到的不相干）", card)
            card = both.ask("倉庫的門打開時叫我", fake(none=True), notes.append)
            assert card["menu"][0] == f"在追的工作：{tracking.hint(flow)}" and "hint" not in card, ("列了可以盯的：第一行就是它，不重複附", card)
            assert heard[-1][1] and not any(x.startswith("條件：") for x in heard[-1][1]), ("沒說到東西：AI 只從在追的時機挑，條件都不列；盯不了照樣列可以盯的", heard[-1])
            assert both.ask("整張單出完叫我", fake(), notes.append)["whole"], "整個走完：照舊（本來就會說）"
            text = track.run_remind("倉庫的門打開時叫我", both, fake(none=True))[0]
            assert text.startswith("[PASS] 現在盯不了你說的這個：可以提醒的時機、可以盯的條件裡都沒有對到；列了按鈕給使用者點一個（點了才開始）：\n- ") \
                and "\n可以盯的：\n- 在追的工作：卡上可以提醒的是每一架位的「揀貨」「裝箱」" in text and text.endswith("\n- " + "\n- ".join(menu)), text

        def t_checks_becomes():
            # 某一欄變成某個值才說（待辦 #205；框架討論紀錄第一百零五次的草案與量法）：假的第二個系統（倉庫的推車，自己的讀法檔，check_add 寫了 becomes）照同一份程式——
            # becomes 寫錯指出來（不在查法、不是清單、跟 fields 重複）；按鈕（值照那一欄的 codes、括號裡的說明不放、是非題是欄位的名字）；核對（選了變成的欄位要挑值、值要是讀法檔的、
            # 只有 becomes 的欄位能選變成、不能配低於、網頁送來的 false 照 api_query 的寫法存）；程式取的名字與那一句；看一次：變成、不是了各說一次、第一次看就是也說、
            # 讀不到不當成不是、畫不出來的（if 不成立）不算是、不在清單上了說沒有了；最後一次與卡片上「現在」；盯不了時列可以盯的；
            # 用說的（Service.ask）：說到值的說法程式自己挑（開頭一段也算）、說法不一樣的交給 AI（說到那一種東西就列每一個值）、句子裡的數字沒用上不自己挑、按了「對」存的跟用點的一樣
            from datetime import datetime, timedelta, timezone
            from agent_core.background import checks, track
            from agent_core.common.config import CHECK_ADD_EVERY_DEFAULT
            from skills_system.scripts._api_common import Service
            carts = {"label": "推車", "desc": "每台推車", "get": "/api/carts", "stamp": "stamp", "rows": "carts", "key": {"path": "id"}, "state": ["state", "spot"],
                     "fields": [{"path": "state", "title": "在做什麼", "codes": {"go": "在走", "idle": "閒著", "stuck": "卡住（30 秒沒前進）"}}, {"path": "spot", "label": "位置"},
                                {"path": "link", "title": "連線", "codes": {"true": "連著", "false": "斷線、等重連"}, "if": "seen"},
                                {"path": "paused", "label": "暫停接單中"}, {"path": "power", "label": "電力", "unit": "%"}]}
            spec = {"title": "倉庫", "url": {"env": "X", "default": "http://wms", "how": "x"}, "views": {"carts": carts},
                    "check_add": {"車": {"view": "carts", "fields": ["power"], "below": ["power"], "becomes": ["state", "link", "paused"]}}}
            kinds, bad = checks.kinds_from(spec)
            assert bad == [] and kinds["車"]["becomes"] == ["state", "link", "paused"], (kinds, bad)
            for wrong in ({"becomes": ["nope"]}, {"becomes": "state"}, {"fields": ["power", "paused"], "becomes": ["paused"]}):
                got = checks.kinds_from(dict(spec, check_add={"車": dict(spec["check_add"]["車"], **wrong)}))
                assert got[0] == {} and got[1][0].startswith("check_add 的「車」：becomes 寫錯") and "becomes 不能跟 fields 重複" in got[1][0], (wrong, got)
            t0 = datetime(2026, 12, 28, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))
            at = lambda t: (t0 + timedelta(seconds=t)).timestamp()                         # noqa: E731
            hms = lambda t: datetime.fromtimestamp(at(t)).strftime("%H:%M:%S")             # noqa: E731
            now, down = [at(-1)], set(range(95, 105))                                      # 95～104 秒讀不到

            def fetch(view):
                t = round(now[0] - at(0))
                if t in down:
                    return None, "連不上"
                c1 = {"id": "c1", "state": "go" if t < 30 else "stuck" if t < 60 else "idle", "spot": "A", "seen": True, "link": True, "paused": 40 <= t < 70, "power": 80}
                c2 = {"id": "c2", "state": "idle", "spot": "B", "seen": True, "link": not 20 <= t < 50, "paused": True, "power": 50}      # 100 秒起不在清單上
                c3 = {"id": "c3", "state": "idle", "spot": "C", "seen": False, "link": False, "power": 90}                               # 沒看到過：連線畫不出來
                return {"stamp": now[0], "carts": [c1] + ([c2] if t < 100 else []) + [c3]}, None
            svc = Service("wms", spec)

            def make(name):
                return checks.Checks(svc, "http://wms", os.path.join(tmp, name, "wms"), fetch=fetch, clock=lambda: now[0], on=lambda: True)

            def run(c, start, until):
                for t in range(start, until + 1):
                    now[0] = at(t)
                    c.tick()
            c = make("checks_becomes")
            assert c.options("車")["fields"] == [
                {"path": "", "label": "現況（在做什麼、位置）", "below": False, "to": []}, {"path": "power", "label": "電力", "below": True, "to": []},
                {"path": "state", "label": "在做什麼", "below": False, "to": [{"value": "go", "label": "在走"}, {"value": "idle", "label": "閒著"}, {"value": "stuck", "label": "卡住"}]},
                {"path": "link", "label": "連線", "below": False, "to": [{"value": "true", "label": "連著"}, {"value": "false", "label": "斷線、等重連"}]},
                {"path": "paused", "label": "暫停接單中", "below": False, "to": [{"value": "true", "label": "暫停接單中"}]}], \
                ("值照那一欄的 codes（括號裡的說明不放）；是非題是欄位的名字", c.options("車")["fields"])
            assert c.menu() == ["車：現況、電力變了；電力低於多少；在做什麼變成「在走」／「閒著」／「卡住」、連線變成「連著」／「斷線、等重連」、變成「暫停接單中」"], c.menu()
            # 核對：哪裡不對照實說、不存
            values = "「在走」、「閒著」、「卡住」"
            for raw, say in [({"kind": "now", "thing": "車", "field": "state", "every": 30}, f"在做什麼要選變成哪一個：{values}"),
                             ({"kind": "now", "thing": "車", "field": "state", "to": "fly", "every": 30}, f"在做什麼要選變成哪一個：{values}"),
                             ({"kind": "now", "thing": "車", "field": "power", "to": "go", "every": 30}, "「變成」只能配在做什麼、連線、暫停接單中"),
                             ({"kind": "now", "thing": "車", "to": "go", "every": 30}, "「變成」只能配在做什麼、連線、暫停接單中"),
                             ({"kind": "now", "thing": "車", "field": "state", "to": "go", "below": 3, "every": 30}, "「低於」只能配電力，要寫數字"),
                             ({"kind": "now", "thing": "車", "field": "spot", "every": 30}, "看哪一樣要是現況或電力、在做什麼、連線、暫停接單中")]:
                got = c.add(raw)
                assert not got["ok"] and got["error"] == say, (raw, got)
            # 加三項（寫了代碼的兩種、是非題一種）：名字與那一句是程式寫的；網頁送來的 false 存成 api_query 的寫法
            want = [({"kind": "now", "thing": "車", "which": "c1", "field": "state", "to": "stuck", "every": 5}, "c1 的在做什麼變成「卡住」",
                     "每 5 秒看 c1 的在做什麼，變成「卡住」或不是「卡住」了才說", "stuck"),
                    ({"kind": "now", "thing": "車", "field": "link", "to": False, "every": 5}, "全部的車的連線變成「斷線、等重連」",
                     "每 5 秒看全部的車的連線，變成「斷線、等重連」或不是「斷線、等重連」了才說", "false"),
                    ({"kind": "now", "thing": "車", "field": "paused", "to": "true", "every": 5}, "全部的車變成「暫停接單中」",
                     "每 5 秒看全部的車的暫停接單中，變成「暫停接單中」或不是「暫停接單中」了才說", "true")]
            for raw, name, say, to in want:
                got = c.add(raw)
                assert got["ok"] and (got["spec"]["name"], got["say"], got["spec"]["to"], got["spec"]["below"]) == (name, say, to, None), got
            a, b, p = (w[1] for w in want)
            run(c, -1, 49)
            assert c.state["items"][p]["last"] == f"{hms(49)} 2 個是「暫停接單中」", c.state["items"][p]
            run(c, 50, 104)
            assert c.state["items"][p]["problem"] == f"{hms(104)} 讀不到：連不上", c.state["items"][p]
            run(c, 105, 130)
            said = [(round(ln["at"] - at(0)), ln["check"], ln["text"].split("\n", 1)[1]) for ln in c.state["lines"]]
            assert said == [(-1, p, "變成「暫停接單中」了（第一次看就是）：\n- 車 c2｜暫停接單中 是"),
                            (24, b, "變成「斷線、等重連」了：\n- 車 c2｜連線 斷線、等重連（上一次 連著）"),
                            (34, a, "變成「卡住」了：\n- 車 c1｜在做什麼 卡住（30 秒沒前進）（上一次 在走）"),
                            (44, p, "變成「暫停接單中」了：\n- 車 c1｜暫停接單中 是（上一次 沒有）"),
                            (54, b, "不是「斷線、等重連」了：\n- 車 c2｜連線 連著"),
                            (64, a, "不是「卡住」了：\n- 車 c1｜在做什麼 閒著"),
                            (74, p, "不是「暫停接單中」了：\n- 車 c1｜暫停接單中 沒有"),
                            (109, p, "不是「暫停接單中」了：\n- 車 c2（推車裡沒有了）")], \
                ("變成、不是了各說一次；第一次看就是也說；沒看到過的 c3 不算斷線；讀不到的 99、104 秒不當成不是；不在清單上了說沒有了", said)
            view = {it["name"]: it for it in c.view()["items"]}
            assert view[a]["last"] == f"{hms(129)} 在做什麼 閒著，不是「卡住」" and view[a]["now"] == ["車 c1｜在做什麼 閒著（不是「卡住」）"], view[a]
            assert view[b]["now"] == ["車 c1｜連線 連著（不是「斷線、等重連」）", "車 c3｜連線 沒有（不是「斷線、等重連」）"] and view[p]["problem"] == "", (view[b], view[p])
            # 用說的：一個入口（Service.ask）
            mine = make("checks_becomes_said")
            bg = track.Service([], os.path.join(tmp, "checks_becomes_jobs"), checks=[mine])
            heard = []

            def fake(pick=None, none=False):                                      # 假的 AI：照劇本挑（hear.pick 的結果的樣子）
                def call(said, lines, unused):
                    heard.append((said, lines, unused))
                    return {"pick": pick, "none": none, "reason": "（測試）", "model": "假的", "ms": 1, "error": None, "system": "", "user": "", "raw": "{}"}
                return call
            now[0] = at(0)
            words = {o["text"]: o["words"] for o in mine.asks("c1 停下來")[0]}
            assert words["c1 的在做什麼變成「卡住」"] == ["c1", "在做什麼", "卡住"] and words["c1 變成「暫停接單中」"] == ["c1", "暫停接單中"], ("按鈕上的字：欄位的名字與值的說法；是非題只有名字", words)
            for said, text in (("c1 卡住就叫我", "c1 的在做什麼變成「卡住」"), ("c2 斷線的時候叫我", "c2 的連線變成「斷線、等重連」"),
                               ("推車暫停接單中就叫我", "全部的車變成「暫停接單中」")):
                card = bg.ask(said, fake(), lambda _n: None)
                assert card["by"] == "程式" and card["pick"]["text"] == text and heard == [], ("說到值的說法：程式自己挑、不叫 AI（「斷線」是「斷線、等重連」的開頭一段）", said, card)
            assert [o["text"] for o in card["others"]] == ["c1 變成「暫停接單中」", "c2 變成「暫停接單中」", "c3 變成「暫停接單中」"], ("沒說哪一台：名單上的每一台列成按鈕", card)
            card = bg.ask("c1 停下來不動的時候叫我", fake(none=True), lambda _n: None)
            lines = heard[-1][1]
            assert [x for x in lines if "變成" in x] == ["條件：c1 的在做什麼變成「在走」", "條件：c1 的在做什麼變成「閒著」", "條件：c1 的在做什麼變成「卡住」",
                                                    "條件：c1 的連線變成「連著」", "條件：c1 的連線變成「斷線、等重連」", "條件：c1 變成「暫停接單中」"] \
                and card["by"] == "AI" and "pick" not in card and card["menu"] == ["定期檢查——" + mine.menu()[0]], ("說法不一樣：說到那一種東西就列每一個值，交給 AI；盯不了列可以盯的", lines, card)
            card = bg.ask("c1 停下來不動的時候叫我", fake(pick=lines.index("條件：c1 的在做什麼變成「卡住」")), lambda _n: None)
            assert card["by"] == "AI" and card["pick"]["text"] == "c1 的在做什麼變成「卡住」", card
            card = bg.ask("c1 斷線超過 5 分鐘就叫我", fake(none=True), lambda _n: None)
            assert heard[-1][1:] == (["條件：c1 的連線變成「斷線、等重連」"], [5.0]) and card["by"] == "AI" and "pick" not in card, ("數字沒用上：程式不自己挑，交給 AI 時照實附上", heard[-1])
            # 按了「對」：存的跟用點的一樣（多存人說的那一句）
            card = bg.ask("c1 卡住就叫我", fake(), lambda _n: None)
            got = bg.remind(card["pick"]["id"], card["pick"]["key"], card["ask"])
            clicked = make("checks_becomes_clicked").add({"kind": "now", "thing": "車", "which": "c1", "field": "state", "to": "stuck", "every": CHECK_ADD_EVERY_DEFAULT})
            plain = lambda sp: {k: v for k, v in sp.items() if k not in ("said", "at")}         # noqa: E731
            assert got == {"added": "c1 的在做什麼變成「卡住」", "say": clicked["say"]} and plain(mine.added[0]) == plain(clicked["spec"]) and mine.added[0]["said"] == "c1 卡住就叫我", \
                (got, mine.added, clicked)

        def t_reminders():
            # 提醒（agent_core/background/tracking.py、agent_core/background/track.py；框架討論紀錄第 5 節〈st4r〉規則 1、3～6）：假的第二個系統（倉庫的訂單）的卡寫
            # 「- 提醒：揀貨、裝箱」，照同一份程式——還沒到的時機照卡、計畫與拓樸列（一個架位兩個，照會發生的順序，字是程式寫的；在等的、到了的
            # 不再列；網頁最多列 TRACK_CHOICES_MAX 個、其餘說還有幾個；卡上沒寫提醒不列）；點了等，那一步第一次出現時跟進度同一次讀說一次
            # （字照實際的那一站）；點的時候已經到了直接說幾點到（說過的不再說）；不是時機的照實說；取消的、停止追蹤的不說；這一個結束了
            # 還沒到的說一次「沒等到」、寫停在哪；同一次讀到時先說到了的、再說完成；存檔、重新開接著等（說過的不再說）；不重複的步驟一個時機
            from datetime import datetime, timedelta, timezone
            from agent_core.retrieval import datamap, flowcards
            from agent_core.background import tracking
            from agent_core.common.config import TRACK_CHOICES_MAX
            from agent_core.background import track
            tmap, bad = datamap.parse(wms_world.CART_MAP, "f.md")
            assert bad == [], bad
            maps = [("f.md", tmap)]
            card = flowcards.parse(wms_world.REMIND_CARD, "f.md")[0][0]
            base = datetime(2026, 12, 18, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))

            def rec(i, t, code, level="info", **fields):
                return {"id": i, "ts": (base + timedelta(seconds=t)).isoformat(), "node": "wms", "level": level, "code": code, "fields": fields,
                        "line": code}

            def hms(t):
                return (base + timedelta(seconds=t)).astimezone().strftime("%H:%M:%S")
            rows = [rec(1, 0, "Y_IN", order="ord-0001", sku="第一單", bins="A-1、D-1"),
                    rec(2, 2, "Y_PICK", order="ord-0001", sku="s1", bin="A-1", cart="c3"), rec(3, 5, "Y_PACK", sku="s1", bin="A-1"),
                    rec(4, 8, "Y_PICK", order="ord-0001", sku="s2", bin="D-1", cart="c3"), rec(5, 12, "Y_BOX", sku="s2"),
                    rec(6, 14, "Y_OUT", order="ord-0001"),
                    rec(7, 15, "Y_IN", order="ord-0002", sku="第二單", bins="A-1、D-1"),
                    rec(8, 16, "Y_PICK", order="ord-0002", sku="s5", bin="D-1", cart="c3"),   # 計畫先去 A-1，實際先去 D-1
                    rec(9, 18, "Y_DROP", order="ord-0002", reason="缺貨"),
                    rec(10, 19, "Y_IN", order="ord-0003", sku="第三單", bins="A-1"),
                    rec(11, 20, "Y_IN", order="ord-0004", sku="第四單", bins="A-1、D-1、A-1、D-1、A-1")]

            src, now = FakeEvents(rows, 1), [1.0]                          # 假的事件資料庫：前 n 筆看得到
            web = {"/v1/layout": wms_topo, "/v1/motion": {"carts": []},
                   "/v1/fleet": {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}],
                                 "holds": [{"cart": "c3", "on": "spot", "what": "A-1", "sure": True}], "zones": [], "stale_s": 0.3}}
            root = os.path.join(tmp, "remind_test")

            def board(flow=card, folder=root):
                return tracking.Board(folder, flow, maps, src, web.get, wms_cfg, wms_words, {"Y_DROP": {"meaning": "訂單取消了"}},
                                      lambda: base.timestamp() + now[0])

            def view(b, tid):
                return next(v for v in b.view(3600) if v["id"] == tid)

            def notices(tid):
                path = os.path.join(root, tid, "notices.jsonl")
                if not os.path.exists(path):
                    return []
                with open(path, encoding="utf-8") as f:
                    return [json.loads(x) for x in f]

            def saved(tid, name="track.json"):
                with open(os.path.join(root, tid, name), encoding="utf-8") as f:
                    return json.load(f) if name == "track.json" else [json.loads(x) for x in f]
            b = board()
            tid = b.start("第一單")["started"]
            a1, d1, spot = "第 1 架位 A-1 號點「A 排貨架」", "第 2 架位 D-1 號點「月台」", "｜c3 停在 A-1 號點「A 排貨架」"
            opts = view(b, tid)["options"]
            assert opts == [{"key": "1:揀貨", "text": a1 + "揀貨"}, {"key": "1:裝箱", "text": a1 + "裝箱"},
                            {"key": "2:揀貨", "text": d1 + "揀貨"}, {"key": "2:裝箱", "text": d1 + "裝箱"}], ("照卡、計畫與拓樸列，照會發生的順序", opts)
            assert b.remind(tid, "2:揀貨") == {"wait": d1 + "揀貨"} and b.remind(tid, "2:揀貨") == {"wait": d1 + "揀貨"}, "點了等；再點一次照舊"
            assert b.remind(tid, "9:揀貨") == {"problem": "「9:揀貨」不是這一個可以設提醒的時機"} and "problem" in b.remind(tid, "0:收單")
            assert b.remind("沒有", "1:揀貨") == {"problem": "沒有在追這一個"} and not b.unremind("沒有", "1:揀貨")
            assert b.remind(tid, "1:揀貨") == {"wait": a1 + "揀貨"} and b.unremind(tid, "1:揀貨") and not b.unremind(tid, "1:揀貨"), "取消在等的"
            v = view(b, tid)
            assert [r["key"] for r in v["reminders"]] == ["2:揀貨"] and [o["key"] for o in v["options"]] == ["1:揀貨", "1:裝箱", "2:裝箱"], \
                ("在等的不再列；取消的不算設的、又可以點", v)
            assert b.remind(tid, "1:裝箱") == {"wait": a1 + "裝箱"}
            assert b.remind(tid, "1:揀貨") == {"wait": a1 + "揀貨"} and [r["key"] for r in view(b, tid)["reminders"]] == ["2:揀貨", "1:裝箱", "1:揀貨"] \
                and b.unremind(tid, "1:揀貨"), ("取消了又設的排到最後（照設的順序）", view(b, tid)["reminders"])
            src.n, now[0] = 2, 2.5
            b.tick()
            assert notices(tid) == [] and [o["key"] for o in view(b, tid)["options"]] == ["2:裝箱"], "取消的到了不說；到了的不再列"
            src.n, now[0] = 3, 5.4
            b.tick()
            got = notices(tid)
            assert [(n["kind"], n["text"]) for n in got] == [("提醒", f"「第一單」{a1}裝箱 ✓ {hms(5)}{spot}")], got
            last = saved(tid, "progress.jsonl")[-1]
            assert last["at"] == got[0]["at"] and f"{a1} ✓" in last["line"], ("跟進度同一次讀說", last, got)
            now[0] = 6.0
            b.tick()
            assert len(notices(tid)) == 1, "說一次"
            b2 = board()                                                   # harness 重新開
            assert b2.resume() == [tid] and {k: r["status"] for k, r in b2.trackers[0].reminders.items()} == {
                "2:揀貨": "waiting", "1:揀貨": "cancelled", "1:裝箱": "said"}, saved(tid)["reminders"]
            b2.tick()
            assert len(notices(tid)) == 1, "重新開：說過的不再說"
            now[0] = 6.5
            early = b2.remind(tid, "1:揀貨")
            assert early == {"said": a1 + "揀貨", "ts": rows[1]["ts"]}, early
            assert notices(tid)[-1]["text"] == f"「第一單」{a1}揀貨 ✓ {hms(2)}（點的時候已經到了）{spot}", notices(tid)[-1]
            assert b2.remind(tid, "1:揀貨") == early and len(notices(tid)) == 2, "點的時候已經到了：說過的不再說"
            src.n, now[0] = 4, 8.3
            b2.tick()
            assert notices(tid)[-1]["text"] == f"「第一單」{d1}揀貨 ✓ {hms(8)}{spot}", notices(tid)[-1]
            assert b2.remind(tid, "2:裝箱") == {"wait": d1 + "裝箱"}
            src.n, now[0] = 6, 14.5
            b2.tick()
            kinds = [n["kind"] for n in notices(tid)]
            assert kinds == ["提醒", "提醒", "提醒", "提醒", "完成"] and notices(tid)[3]["text"] == f"「第一單」{d1}裝箱 ✓ {hms(12)}{spot}", \
                ("同一次讀到：先說到了的、再說完成", notices(tid))
            assert view(b2, tid)["options"] is None and b2.trackers == [], "走完：不列"
            src.n, now[0] = 7, 15.5
            tid2 = b2.start("第二單")["started"]
            assert view(b2, tid2)["options"][0]["text"] == a1 + "揀貨", "還沒開始的那幾輪：站照計畫"
            assert [b2.remind(tid2, k)["wait"] for k in ("1:揀貨", "1:裝箱", "2:揀貨")] == [a1 + "揀貨", a1 + "裝箱", d1 + "揀貨"]
            src.n, now[0] = 9, 18.2
            b2.tick()
            first = "第 1 架位 D-1 號點「月台」"
            stopped = f"取消 ✗ {hms(18)}，"
            assert [(n["kind"], n["text"]) for n in notices(tid2)] == [
                ("提醒", f"「第二單」{first}揀貨 ✓ {hms(16)}{spot}"),
                ("結束", f"「第二單」{stopped}收單後 3 秒，停在{first}的「揀貨」：訂單取消了（reason=缺貨）{spot}"),
                ("沒等到", f"「第二單」{first}裝箱沒等到：{stopped}停在{first}的「揀貨」{spot}"),
                ("沒等到", f"「第二單」{d1}揀貨沒等到：{stopped}停在{first}的「揀貨」{spot}")], \
                ("字照實際的那一站；結束了還沒到的各說一次沒等到、寫停在哪", notices(tid2))
            assert [(r["key"], r["status"]) for r in view(b2, tid2)["reminders"]] == [("1:揀貨", "said"), ("1:裝箱", "missed"), ("2:揀貨", "missed")]
            src.n, now[0] = 10, 19.5
            tid3 = b2.start("第三單")["started"]
            assert b2.remind(tid3, "1:揀貨") == {"wait": a1 + "揀貨"} and b2.stop(tid3)
            v = view(b2, tid3)
            assert (v["reminders"], v["options"], saved(tid3)["reminders"][0]["status"]) == ([], None, "dropped"), ("停止追蹤：收掉、不列", v)
            assert b2.remind(tid3, "1:揀貨") == {"problem": "沒有在追這一個"} and not b2.unremind(tid3, "1:揀貨") and notices(tid3) == []
            src.n, now[0] = 11, 20.5
            svc = track.Service([track.Group(b2, 2, "訂單")], os.path.join(tmp, "remind_jobs"))
            tid4 = svc.start("第四單")["started"]
            v = next(x for x in svc.state()["trackings"] if x["id"] == tid4)
            assert len(v["options"]) == TRACK_CHOICES_MAX and v["more"] == 10 - TRACK_CHOICES_MAX and v["options"][-1]["key"] == "4:裝箱", \
                ("網頁最多列幾個、其餘說還有幾個", v)
            assert svc.remind(tid4, "5:裝箱") == {"wait": "第 5 架位 A-1 號點「A 排貨架」裝箱"} and svc.unremind(tid4, "5:裝箱") \
                and not svc.unremind(tid4, "5:裝箱") and svc.remind("沒有", "1:揀貨") == {"problem": "沒有在追這一個"}
            plain = board(flowcards.parse(fc_card, "f.md")[0][0], os.path.join(tmp, "remind_plain"))
            tid5 = plain.start("第四單")["started"]
            assert view(plain, tid5)["options"] is None and plain.remind(tid5, "1:揀貨") == {"problem": "「1:揀貨」不是這一個可以設提醒的時機"}, \
                "卡上沒寫提醒：不列、點了照實說"
            three = flowcards.parse("## 收發\n- 是什麼：收到、檢查再發出\n- 對象：訂單\n- 提醒：檢\n\n| 步驟 | 等哪一筆 | 重複 | 意思 |\n|---|---|---|---|\n"
                                    "| 收 | Y_IN | | 收到了 |\n| 檢 | Y_CHECK | | 檢查完了 |\n| 發 | Y_OUT | | 發出了 |\n", "p.md")[0][0]
            assert tracking.options(three, flowcards.walk(three, rows[:1], "ord-0001", maps)) == [{"key": "0:檢", "text": "檢"}], "不重複的步驟：一個時機"
            assert tracking.options(three, flowcards.walk(three, rows[:1] + [rec(12, 3, "Y_CHECK", order="ord-0001")], "ord-0001", maps)) == []

        def t_remind_ask():
            # 用說的設提醒（agent_core/background/tracking.py 的 asked、Board.asks、narrow、hint；agent_core/background/hear.py；agent_core/background/track.py 的 Service.ask、remind；
            # 框架討論紀錄第 5 節〈st4r2〉規則 1、7、8）：假的第二個系統（倉庫的訂單）照它自己的卡（「揀貨」「裝箱」）——程式只認按鈕上的字
            # （名字、第幾架位、點與點的名字、步驟；空白不算；數字前後不能接數字），剩一個不叫 AI；剩好幾個或一個都不剩才叫 AI 從程式列的挑
            # （格式只允許編號或「沒有」；回的不能用、連不到當成沒有）；給人看一次、按了才等（原話照那一筆存的，不收網頁送的字）；挑到的已經到了
            # 直接說；叫了 AI 的都給照卡的通用說法（不寫哪一站）；好幾包在追時字前面加名字；每一句存一筆固定的欄位；到了、沒等到附上原話；
            # 重新開接著等（原話也在）
            from datetime import datetime, timedelta, timezone
            from agent_core.retrieval import datamap, flowcards
            from agent_core.background import hear, tracking
            from agent_core.execution.direct import parse_direct
            from agent_core.common.schemas import hear_schema
            from agent_core.background import track
            tmap, bad = datamap.parse(wms_world.CART_MAP, "f.md")
            assert bad == [], bad
            maps = [("f.md", tmap)]
            card = flowcards.parse(wms_world.REMIND_CARD, "f.md")[0][0]
            base = datetime(2026, 12, 18, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))

            def rec(i, t, code, **fields):
                return {"id": i, "ts": (base + timedelta(seconds=t)).isoformat(), "node": "wms", "level": "info", "code": code, "fields": fields,
                        "line": code}

            def hms(t):
                return (base + timedelta(seconds=t)).astimezone().strftime("%H:%M:%S")
            rows = [rec(1, 0, "Y_IN", order="ord-0001", sku="第一單", bins="A-1、D-1"),
                    rec(2, 2, "Y_PICK", order="ord-0001", sku="s1", bin="A-1", cart="c3"),
                    rec(3, 3, "Y_IN", order="ord-0002", sku="補貨單", bins="D-1、A-1"),
                    rec(4, 5, "Y_PACK", sku="s1", bin="A-1"), rec(5, 8, "Y_PICK", order="ord-0001", sku="s2", bin="D-1", cart="c3"),
                    rec(6, 9, "Y_DROP", order="ord-0002", reason="缺貨"), rec(7, 12, "Y_BOX", sku="s2")]
            src, now = FakeEvents(rows, 2), [2.5]
            web = {"/v1/layout": wms_topo, "/v1/motion": {"carts": []},
                   "/v1/fleet": {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}],
                                 "holds": [{"cart": "c3", "on": "spot", "what": "A-1", "sure": True}], "zones": [], "stale_s": 0.3}}
            root, jobs = os.path.join(tmp, "remind_ask"), os.path.join(tmp, "remind_ask_jobs")

            def service():
                board = tracking.Board(root, card, maps, src, web.get, wms_cfg, wms_words, {"Y_DROP": {"meaning": "訂單取消了"}},
                                       lambda: base.timestamp() + now[0])
                return track.Service([track.Group(board, 2, "訂單")], jobs)

            def job(jid):
                with open(os.path.join(jobs, jid, "job.json"), encoding="utf-8") as f:
                    return json.load(f)

            def notices(tid):
                with open(os.path.join(root, tid, "notices.jsonl"), encoding="utf-8") as f:
                    return [json.loads(x) for x in f]
            heard, notes = [], []

            def fake(pick=None, none=False, error=None):                        # 假的 AI：照劇本挑（hear.pick 的結果的樣子）
                def call(said, lines, unused):
                    heard.append((said, lines, unused))
                    return {"pick": pick, "none": none, "reason": "（測試）為什麼", "model": "假的", "ms": 7, "error": error,
                            "system": "（測試）system", "user": f"人說的話：{said}", "raw": "{}"}
                return call
            # 說法：「/remind <原話>」後面那一段照抄（引號留著，direct.parse_direct）；「提醒 …」不再是程式認的開頭，交給 AI
            assert [parse_direct(x) for x in ("/remind 「月台」揀貨叫我", "/remind 月台", "/remind月台揀貨", "提醒 月台", "/reminder 月台")] == [
                ("remind", "「月台」揀貨叫我"), ("remind", "月台"), ("remind", "月台揀貨"), None, ("reminder", "月台")]
            svc = service()
            assert svc.occasions() == [] and svc.ask("月台揀貨", fake(0), notes.append) == {
                "said": "月台揀貨", "none": "沒有可以設提醒的時機：提醒掛在在追的那一包上（先「/track <名字>」），時機照流程卡的「提醒」那一行"} \
                and heard == [] and not os.path.exists(jobs), "沒有在追：照實說、不叫 AI、不存"
            tid = svc.start("第一單")["started"]
            board = svc.groups[0].board
            a1, d1, spot = "第 1 架位 A-1 號點「A 排貨架」", "第 2 架位 D-1 號點「月台」", "｜c3 停在 A-1 號點「A 排貨架」"
            occ = svc.occasions()
            assert [(o["group"], o["id"], o["name"], o["key"], o["text"], o["ts"], o["waiting"]) for o in occ] == [
                (0, tid, "第一單", "1:揀貨", a1 + "揀貨", rows[1]["ts"], False), (0, tid, "第一單", "1:裝箱", a1 + "裝箱", None, False),
                (0, tid, "第一單", "2:揀貨", d1 + "揀貨", None, False), (0, tid, "第一單", "2:裝箱", d1 + "裝箱", None, False)], \
                ("照卡、計畫與拓樸列（到了的也列、寫幾點到）", occ)
            assert occ[0]["words"] == ["第一單", "揀貨", "第 1 架位", "A-1 號點", "A 排貨架"] and occ[3]["words"] == [
                "第一單", "裝箱", "第 2 架位", "D-1 號點", "月台"], ("按鈕上的字：名字、步驟、第幾架位、點與點的名字", occ[0]["words"], occ[3]["words"])

            def left(text):
                found, kept = tracking.narrow(text, occ)
                return found, [o["key"] for o in kept]
            assert left("月台 揀貨") == (["揀貨", "月台"], ["2:揀貨"]), "對到的字都對得上的剩一個"
            assert left("第2架位要裝箱的時候") == (["裝箱", "第 2 架位"], ["2:裝箱"]), "空白不算"
            assert left("到月台跟我說") == (["月台"], ["2:揀貨", "2:裝箱"]), "剩好幾個"
            assert left("A 排貨架的月台") == (["A 排貨架", "月台"], []), "對到的字互相衝突：一個都不剩"
            assert left("車去充電的時候") == ([], []), "一個字都沒對到：一個都不剩"
            assert left("第二架位要裝箱的時候") == (["裝箱", "第 2 架位"], ["2:裝箱"]) and left("D-1 揀貨") == (["揀貨", "D-1 號點"], ["2:揀貨"]), \
                ("第二對得到「第 2」；點的名字的開頭一段（待辦 #197）", left("第二架位要裝箱的時候"), left("D-1 揀貨"))
            two = [{"words": ["夜班 甲", "到站"]}, {"words": ["夜班 乙", "到站"]}, {"words": ["早班", "到站"]}]
            assert tracking.narrow("夜班 到站叫我", two) == (["夜班 甲", "到站", "夜班 乙"], two[:2]) and tracking.narrow("夜班 甲 到站", two) == (["夜班 甲", "到站"], two[:1]), \
                "名字的開頭一段對到兩個：兩個都留（哪一個都算），不猜；整個名字對到的優先"
            near = [{"words": ["2 號點"]}, {"words": ["12 號點"]}, {"words": ["車 1"]}]
            assert tracking.narrow("12號點到了", near) == (["12 號點"], [near[1]]) and tracking.narrow("提醒 2 號點", near) == (["2 號點"], [near[0]]) \
                and tracking.narrow("車12 到了", near) == ([], []), "數字開頭、結尾的字：前後不能接數字"
            # 說的是整個走完（卡的「整個的說法」；待辦 #134）：認得出來；說到第幾架位（中文的數字也算）、哪一點的不是整個，照步驟對；卡沒寫這一行的不認；
            # 那一包的名字不算點（「第一單全部出完」還是整個）
            assert [tracking.whole(x, card, occ) for x in ("整張單出完叫我", "全 部裝箱好了再說", "第一單全部出完跟我說")] == ["整張單", "全部", "全部"]
            assert [tracking.whole(x, card, occ) for x in ("第 2 架位全部裝箱", "第二個架位全部裝好", "月台全部裝箱叫我", "D-1 號點全部揀完", "裝箱叫我", "")] == [""] * 6
            assert tracking.whole("整張單出完叫我", {**card, "whole": []}, occ) == ""
            same = {**card, "whole": ["裝箱"]}                  # 跟步驟同名：沒說哪一架位是整個，說了照步驟對
            assert [tracking.whole(x, same, occ) for x in ("裝箱好叫我", "第一單 裝箱跟我說", "第 1 架位裝箱叫我", "月台裝箱叫我", "揀貨叫我")] == ["裝箱", "裝箱", "", "", ""]
            ends = "在追的「第一單」出貨、出事、取消時本來就會通知，不用另外設提醒"
            assert tracking.always(card, ["第一單"]) == ends and tracking.always(card, ["甲", "乙"]).startswith("在追的「甲」、「乙」出貨、"), tracking.always(card, ["第一單"])
            hint = "卡上可以提醒的是每一架位的「揀貨」「裝箱」；要別的時機可以再說一次，例：「/remind 第幾架位揀貨」"
            assert tracking.hint(card) == hint, tracking.hint(card)
            three = flowcards.parse("## 收發\n- 是什麼：收到、檢查再發出\n- 對象：訂單\n- 提醒：檢\n\n| 步驟 | 等哪一筆 | 重複 | 意思 |\n|---|---|---|---|\n"
                                    "| 收 | Y_IN | | 收到了 |\n| 檢 | Y_CHECK | | 檢查完了 |\n| 發 | Y_OUT | | 發出了 |\n", "p.md")[0][0]
            assert tracking.hint(three) == "卡上可以提醒的是「檢」；要別的時機可以再說一次，例：「/remind 檢」", tracking.hint(three)
            # hear.pick（假的 chat）：格式只允許程式給的編號或「沒有」（reason 在前；2026-12-18 起不問「是不是剛好」）；回的不能用、連不到當成沒有、記下原因
            calls = []

            def chat(answer):
                def call(**kw):
                    calls.append(kw)
                    if isinstance(answer, Exception):
                        raise answer
                    return {"message": {"content": answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)}}
                return call
            lines = ["「第一單」" + d1 + "揀貨", "「第一單」" + d1 + "裝箱"]
            got = hear.pick(chat({"reason": "  放好\n是裝箱 ", "pick": "2"}), "m", "月台放好叫我", lines)
            assert (got["pick"], got["none"], got["reason"], got["error"], got["model"]) == (1, False, "放好 是裝箱", None, "m") and "exact" not in got, got
            kw = calls[-1]
            assert kw["format"] == hear_schema(["1", "2"], hear.NONE) and list(kw["format"]["properties"]) == ["reason", "pick"] \
                and kw["format"]["properties"]["pick"]["enum"] == ["1", "2", "沒有"] and kw["think"] is False and kw["options"]["temperature"] == 0.2, kw
            assert kw["messages"][0]["content"] == got["system"] and kw["messages"][1]["content"] == got["user"] \
                and got["user"].endswith(f"人說的話：月台放好叫我\n\n程式列出來的：\n1. {lines[0]}\n2. {lines[1]}"), got["user"]
            assert hear.pick(chat({"reason": "不是", "pick": "沒有"}), "m", "x", lines)["none"]
            # 句子裡的數字清單上都沒用上的：清單後面照實附一行（程式對過的；待辦 #197）——沒有就不附（上面那一則結尾就是清單）
            got = hear.pick(chat({"reason": "不是", "pick": "沒有"}), "m", "x 超過 90 或 0.5", lines, [90.0, 0.5])
            assert got["none"] and calls[-1]["messages"][1]["content"] == got["user"] \
                and got["user"].endswith(f"2. {lines[1]}\n\n程式對過：人說的數字 90、0.5，上面列的每一行都沒有用到。"), got["user"]
            for answer in ({"reason": "x", "pick": "9"}, "不是 JSON", RuntimeError("連不到")):
                got = hear.pick(chat(answer), "m", "x", lines)
                assert got["pick"] is None and not got["none"] and got["error"], (answer, got)
            assert re.fullmatch("[0-9a-f]{12}", hear.version()) and hear.version() == hear.version()
            # 說了名字、在追的裡沒有（英文加數字的才算名字）：不挑、不叫 AI，照實說在追的有哪些（以前「S9 第一站做完提醒我」回在追的那一包已經到了；第一百零一次）；
            # 點的名字（按鈕上的字）與它的開頭一段算有；名單上的編號只說了前面幾個字的不算（o-1 不是 o-12；待辦 #197：跟定期檢查、追蹤同一條）
            lost = svc.ask("X9 第 1 架位揀貨叫我", fake(0), notes.append)
            assert heard == [] and notes == [] and lost["lost"] == ["X9"] and "pick" not in lost and "already" not in lost \
                and lost["none"] == "名單上沒有「X9」（現在有——在追的：「第一單」）：照名單上的名字再說一次；還沒追的要先追蹤（/track <名字>）", lost
            assert [track.Service._lost(x, occ, {}) for x in ("A-1 號點揀貨叫我", "第一單 揀貨", "x9 跟 A-1")] == [[], [], ["x9"]] \
                and track.Service._lost("o-1 有變就說", [], {"訂單": [("o-12", "「撿貨單一」", ["撿貨單一"])]}) == ["o-1"] \
                and track.Service._lost("b-1 有變就說", [], {"訂單": [("o-1", "「撿貨單一」", ["撿貨單一"])]}) == ["b-1"]
            # 句子裡的數字每一個候選都沒用上的（待辦 #197）：對到的字裡的、「第」幾的不算；時機一個都不用；條件用的記在 uses
            unused = track.Service._unused
            assert unused("c1 電力超過 90 叫我", ["c1", "電力"], [{"uses": None}]) == [90.0] and unused("A-1 號點揀貨叫我", ["A-1 號點", "揀貨"], occ) == [] \
                and unused("第 2 架位揀貨", ["揀貨"], occ) == [] and unused("c1 電力低於 30 或 20", ["c1", "電力"], [{"uses": 30.0}, {"uses": 20.0}]) == [] \
                and unused("c1 電力低於 30 或 20", ["c1", "電力"], [{"uses": 30.0}]) == [20.0] and unused("x 等 5 分鐘", [], occ) == [5.0], "沒用上的數字"
            # 說的是整個走完：照實說本來就會通知——不叫 AI、不設、沒有要按的；一樣存一筆
            card0 = svc.ask("整張單出完叫我", fake(0), notes.append)
            assert card0 == {"said": "整張單出完叫我", "by": "程式", "found": ["整張單"], "none": ends, "whole": True, "others": [], "more": 0, "ask": card0["ask"]} \
                and heard == [] and notes == [] and svc.unpressed() == "" and svc.pending_ask() is None and board.trackers[0].reminders == {}, card0
            assert (job(card0["ask"])["found"], job(card0["ask"])["left"], job(card0["ask"])["hear"]) == (["整張單"], [], None), job(card0["ask"])
            # 程式對到一個：不叫 AI、不寫右欄；給人看一次，沒按之前不等；存一筆（固定的欄位）
            card1 = svc.ask("月台 揀貨", fake(0), notes.append)
            jid1 = card1.get("ask") or ""
            assert card1 == {"said": "月台 揀貨", "by": "程式", "found": ["揀貨", "月台"], "pick": {"id": tid, "key": "2:揀貨", "text": d1 + "揀貨"},
                             "others": [{"id": tid, "key": "1:裝箱", "text": a1 + "裝箱"}, {"id": tid, "key": "2:裝箱", "text": d1 + "裝箱"}],
                             "more": 0, "ask": jid1} and track.ASK_ID.fullmatch(jid1), card1
            assert heard == [] and notes == [] and board.trackers[0].reminders == {}, "程式對到的：不叫 AI、不寫右欄；沒按之前不等"
            # 還沒有人按：程式接在 AI 回覆後面的那一句（待辦 #111；AI 常說成「已經設好」），一張只說一次；按過了、挑到的已經到了是空的
            press = "提醒還沒開始等：要你在輸入框上面按「對」才會開始（不是這個時機就點別的）。"
            assert [svc.unpressed(), svc.unpressed()] == [press, ""], "還沒按：說一次"
            j = job(jid1)
            assert set(j) == {"id", "at", "said", "options", "found", "left", "chosen", "hear", "card", "pressed", "versions"} and j["said"] == "月台 揀貨" \
                and [o["n"] for o in j["options"]] == [1, 2, 3, 4] and j["options"][2] == {
                    "n": 3, "group": 0, "id": tid, "name": "第一單", "key": "2:揀貨", "text": d1 + "揀貨", "words": occ[2]["words"], "ts": None, "waiting": False} \
                and (j["found"], j["left"], j["chosen"], j["hear"], j["pressed"]) == (["揀貨", "月台"], [3], 3, None, []) \
                and j["card"] == {k: v for k, v in card1.items() if k != "ask"} and j["versions"]["prompt"] == hear.version() \
                and len(j["versions"]["cards"]) == 1 and re.fullmatch("[0-9a-f]{12}", j["versions"]["cards"][0]), j
            assert not os.path.exists(os.path.join(jobs, jid1, "calls.jsonl")), "沒叫 AI：沒有 calls.jsonl"
            # 按了才等：原話照那一筆存的（網頁只帶編號）；人按了什麼記進那一筆；編號不對的不讀（例：路徑）
            now[0] = 3.0
            assert svc.remind(tid, "2:揀貨", jid1) == {"wait": d1 + "揀貨"} and board.trackers[0].reminders["2:揀貨"]["said"] == "月台 揀貨"
            assert [(p["id"], p["key"], p["answer"]) for p in job(jid1)["pressed"]] == [(tid, "2:揀貨", {"wait": d1 + "揀貨"})], job(jid1)["pressed"]
            assert svc.remind(tid, "1:裝箱", "../" + jid1) == {"wait": a1 + "裝箱"} and board.trackers[0].reminders["1:裝箱"]["said"] == "" \
                and svc.unremind(tid, "1:裝箱") and len(job(jid1)["pressed"]) == 1, "編號不對：照第一段（沒有原話）"
            # 剩好幾個才叫 AI（只給剩下的、一定寫名字、在等的照寫）；右欄寫一行；AI 挑的照它的編號；存 AI 的那一次
            card2 = svc.ask("到月台跟我說，我要去排下一包", fake(1), notes.append)
            assert heard == [("到月台跟我說，我要去排下一包", [f"「第一單」{d1}揀貨（已經在等了）", f"「第一單」{d1}裝箱"], [])], heard
            assert notes == ["⏰ 程式對不出是哪一個（對到的字：月台），請 AI 從 2 個時機裡挑一個…"], notes
            assert {k: v for k, v in card2.items() if k != "ask"} == {
                "said": "到月台跟我說，我要去排下一包", "by": "AI", "found": ["月台"], "reason": "（測試）為什麼",
                "pick": {"id": tid, "key": "2:裝箱", "text": d1 + "裝箱"}, "others": [{"id": tid, "key": "1:裝箱", "text": a1 + "裝箱"}],
                "more": 0, "hint": hint}, ("挑到的問「對嗎？」；其他還沒到、還沒在等的列成按鈕；叫了 AI 的都給照卡的通用說法", card2)
            j = job(card2["ask"])
            assert j["left"] == [3, 4] and j["hear"] == {"model": "假的", "pick": 1, "none": False, "reason": "（測試）為什麼", "ms": 7,
                                                        "error": None}, j
            with open(os.path.join(jobs, card2["ask"], "calls.jsonl"), encoding="utf-8") as f:
                kept = [json.loads(x) for x in f]
            assert [(c["role"], c["model"], c["user"], c["response"], c["error"], c["ms"]) for c in kept] == [
                ("hear", "假的", "人說的話：到月台跟我說，我要去排下一包", "{}", None, 7)], kept
            # 打字回「對嗎？」（第一關接到這裡，〈role〉）：在等的是最新那一張；「不對」不設、記下來，其他還沒到的照舊給人點；回過的照實說
            assert svc.pending_ask() == {"ask": card2["ask"], "text": f"我會在 {d1}裝箱 時提醒你。對嗎？"}, svc.pending_ask()
            no = svc.answer_ask(card2["ask"], False)
            assert no["events"] == [{"channel": "track", "answered": {"ask": card2["ask"], "yes": False, "text": no["text"], "others": card2["others"],
                                                                      "more": 0}}] and no["text"].startswith("⏰ 好，不設這個時機。") \
                and "2:裝箱" not in board.trackers[0].reminders and job(card2["ask"])["pressed"][-1]["answer"] == "不對" and svc.pending_ask() is None, no
            assert svc.answer_ask(card2["ask"], True) == {"text": "那一張「對嗎？」已經回過了。", "events": []}
            assert svc.unpressed() == "", "回過了（不對）：不再說還沒按"
            # 同一個時機換個說法再問一次（下面「又說了一次」用）；AI 說沒有、回的不能用：列全部還沒到的、說法照實、給通用的說法（不寫哪一站）
            card3 = svc.ask("月台把貨放好的時候", fake(1), notes.append)
            assert (card3["pick"]["key"], card3["hint"]) == ("2:裝箱", hint), card3
            yes = svc.answer_ask(card3["ask"], True)                             # 打字回「對」：跟按「對」一樣（原話照那一筆）
            assert yes == {"text": f"⏰ 好，{d1}裝箱 時提醒你。", "events": [{"channel": "track", "answered": {"ask": card3["ask"], "yes": True,
                                                                                                     "text": yes["text"]}}]} \
                and board.trackers[0].reminders["2:裝箱"]["said"] == "月台把貨放好的時候" and svc.pending_ask() is None and svc.unpressed() == "", yes
            assert svc.unremind(tid, "2:裝箱")                                   # 還原成沒在等（取消；下面照沒在等的往下測）
            # 對不對站判成其他（第一百一十一次）：整張取消——別的時機也不列（others 是空的，網頁整張收掉），那一筆記「取消」；不設、不再等、不再說還沒按
            card3b = svc.ask("月台把貨放好的時候", fake(1), notes.append)
            gone = svc.answer_ask(card3b["ask"], None)
            assert gone == {"text": "⏰ 剛剛的提醒沒有設（那一張收起來了）；要的話再說一次。", "events": [{"channel": "track", "answered": {
                "ask": card3b["ask"], "yes": False, "text": gone["text"], "others": [], "more": 0}}]} and card3b["others"] \
                and job(card3b["ask"])["pressed"][-1]["answer"] == "取消" and board.trackers[0].reminders["2:裝箱"]["status"] == tracking.CANCELLED \
                and svc.pending_ask() is None and svc.unpressed() == "", (gone, card3b)
            assert svc.answer_ask(card3b["ask"], None) == {"text": "那一張「對嗎？」已經回過了。", "events": []}
            heard.clear()
            card4 = svc.ask("車去充電的時候", fake(None, none=True), notes.append)
            assert [x for x in heard[0][1]] == [f"「第一單」{a1}揀貨（已經到了 {hms(2)}）", f"「第一單」{a1}裝箱", f"「第一單」{d1}揀貨（已經在等了）",
                                               f"「第一單」{d1}裝箱"], ("一個字都沒對到：給全部（到了的寫幾點到）", heard)
            assert {k: v for k, v in card4.items() if k != "ask"} == {
                "said": "車去充電的時候", "by": "AI", "found": [], "reason": "（測試）為什麼", "none": "卡上可以提醒的時機裡沒有對到你說的",
                "others": [{"id": tid, "key": "1:裝箱", "text": a1 + "裝箱"}, {"id": tid, "key": "2:裝箱", "text": d1 + "裝箱"}], "more": 0, "hint": hint}, card4
            card5 = svc.ask("A 排貨架的月台", fake(None, error="ValueError: 不是 JSON"), notes.append)
            assert (card5["found"], card5["none"], card5["hint"], len(card5["others"])) == (
                ["A 排貨架", "月台"], "卡上可以提醒的時機裡沒有對到你說的（AI 連不到或回的不能用）", hint, 2), card5
            assert job(card5["ask"])["hear"]["error"] == "ValueError: 不是 JSON" and job(card5["ask"])["left"] == []
            assert svc.pending_ask() is None, "沒挑到：沒有在等的「對嗎？」"
            assert svc.unpressed() == "提醒還沒開始等：要你在輸入框上面點一個時機才會開始。", "沒挑到、列了時機：要點一個"
            card5b = svc.ask("A 排貨架的月台", fake(None, none=True), notes.append)
            assert svc.remind(tid, "2:裝箱", card5b["ask"]) == {"wait": d1 + "裝箱"} and svc.unpressed() == "" and svc.unremind(tid, "2:裝箱"), \
                "AI 還沒回覆完人就點了：不說"
            # 挑到的已經到了：直接說到了幾點（不用按、附上原話）；說過的不再說
            card6 = svc.ask("第 1 架位揀貨", fake(0), notes.append)
            assert (card6["by"], card6["pick"]["key"], card6["already"]) == ("程式", "1:揀貨", hms(2)), card6
            assert svc.pending_ask() is None and svc.unpressed() == "", "挑到的已經到了：不問「對嗎？」、不用按"
            early = f"「第一單」{a1}揀貨 ✓ {hms(2)}（點的時候已經到了）{spot}｜你說：「第 1 架位揀貨」"
            assert [n["text"] for n in notices(tid)] == [early], notices(tid)
            # 兩包同時在追：字前面加名字；名字對得到的就是那一包
            src.n, now[0] = 3, 3.5
            tid2 = svc.start("補貨單")["started"]
            m1 = "「補貨單」第 1 架位 D-1 號點「月台」"
            card7 = svc.ask("補貨單 月台揀貨", fake(0), notes.append)
            assert (card7["by"], card7["pick"], card7["found"]) == ("程式", {"id": tid2, "key": "1:揀貨", "text": m1 + "揀貨"}, ["揀貨", "月台", "補貨單"]), card7
            assert [o["text"] for o in card7["others"]][:2] == ["「第一單」" + a1 + "裝箱", "「第一單」" + d1 + "裝箱"], card7["others"]
            heard.clear()
            card8 = svc.ask("月台 裝箱", fake(1), notes.append)
            assert heard[0][1] == [f"「第一單」{d1}裝箱", f"「補貨單」第 1 架位 D-1 號點「月台」裝箱"] and card8["pick"] == {
                "id": tid2, "key": "1:裝箱", "text": m1 + "裝箱"}, (heard, card8)
            assert svc.remind(tid2, "1:揀貨", card7["ask"]) == {"wait": "第 1 架位 D-1 號點「月台」揀貨"}
            # 又說了一次同一個時機：換成新的原話
            assert svc.remind(tid, "2:裝箱", card2["ask"]) == {"wait": d1 + "裝箱"} and svc.remind(tid, "2:裝箱", card3["ask"]) == {"wait": d1 + "裝箱"}
            assert board.trackers[0].reminders["2:裝箱"]["said"] == "月台把貨放好的時候"
            # 到了附上原話（跟進度同一次讀）；結束了沒等到也附上
            src.n, now[0] = 6, 9.4
            svc.tick()
            assert notices(tid)[-1]["text"] == f"「第一單」{d1}揀貨 ✓ {hms(8)}{spot}｜你說：「月台 揀貨」", notices(tid)
            missed = [n for n in notices(tid2) if n["kind"] == "沒等到"]
            assert len(missed) == 1 and missed[0]["text"].startswith(f"「補貨單」第 1 架位 D-1 號點「月台」揀貨沒等到：取消 ✗ {hms(9)}，") \
                and missed[0]["text"].endswith("｜你說：「補貨單 月台揀貨」"), notices(tid2)
            # 重新開：接著等、原話也在
            svc = service()
            svc.groups[0].board.resume()
            assert svc.groups[0].board.trackers[0].reminders["2:裝箱"]["said"] == "月台把貨放好的時候"
            src.n, now[0] = 7, 12.5
            svc.tick()
            assert notices(tid)[-1]["text"] == f"「第一單」{d1}裝箱 ✓ {hms(12)}{spot}｜你說：「月台把貨放好的時候」", notices(tid)[-1]
            assert len([n for n in notices(tid) if n["kind"] == "提醒"]) == 3, "每一個說一次"

        def t_tracking_web():
            # 追蹤放進網頁（agent_core/background/track.py；框架討論紀錄第 5 節〈st4w〉規則 1～7）：假的第二個系統（倉庫的訂單）照讀法檔的 track 一節建
            # （walker.setup：流程卡、地圖、字典、讀法都在資料；沒有這一節不追、寫錯指出哪裡），走網頁真的路由——「/track」對到好幾張列按鈕
            # （程式寫的字、最多 TRACK_CHOICES_MAX 顆、其餘說還有幾張），點了開始那一張；/api/tracking/state 的那一則跟存檔最新那一則只差
            # 「等了幾秒」（讀的時候照現在算）、通知照存檔一個 id 一則；AI 回答到一半停住時狀態照樣讀得到、進度照樣變（背景跟對話分開）；
            # 「/track」「/remind」是直接叫技能（〈mc1〉，agent_core/execution/direct.py）：不叫 AI，你打的那一句與結果寫進主對話的紀錄（之後問得到），
            # 進度與通知不寫（主對話每一輪接在最後的只有先前的東西的目錄——在追的、通知各幾行，內容挑了問先前的才載入，〈role〉第三版）；
            # 「追蹤 …」不再是程式認的開頭，整句交給 AI、不寫右欄的那一行；
            # /track 對不到照實說（往前幾小時、對象叫什麼照資料）；「/tracking」沒有這個技能照實說、列名字接近的、不叫 AI；
            # 伺服器重新開接著追、送過的不再送；「停止追蹤」之後不讀、不寫、重新開不接；網頁每 1 秒讀、照通知的 id 只顯示一次
            import threading
            import time
            import urllib.request
            from datetime import datetime, timedelta, timezone
            from http.server import ThreadingHTTPServer
            import ollama
            from agent_core.background import tracking
            from agent_core.retrieval import walker
            from agent_core.common.config import TRACK_CHOICES_MAX
            from evals import browser
            from web_app import server
            from agent_core.background import track
            base = os.path.join(tmp, "track_web_base")
            os.makedirs(os.path.join(base, "wms"), exist_ok=True)
            meanings = {"Y_JAM": {"meaning": "輸送帶卡住了。要人去清。"}, "Y_DROP": {"meaning": "訂單取消了"}}
            files = {"wms/FLOWS.md": wms_world.REMIND_CARD,
                     "wms/words.json": json.dumps({"topology": wms_words, "events": meanings}, ensure_ascii=False),
                     "wms/MAP.md": wms_world.CART_MAP}
            for rel, text in files.items():
                with open(os.path.join(base, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            path = os.path.join(base, "wms", "wms.service.json")
            cols = {"id": "seq", "ts": "at", "node": "source", "level": "sev", "code": "kind", "fields": "data", "line": "raw"}
            spec = {"title": "倉庫", "url": {"env": "WMS_WEB_URL", "default": "http://127.0.0.1:9"},
                    "events_db": {"service": {"env": "WMS_PG_SERVICE", "default": "wms_read"}, "view": "wms.journal", "columns": cols, "window_h": 2},
                    "places": wms_cfg, "track": {"flow": "訂單", "dictionary": "words.json"}}

            def write(s):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(s, f, ensure_ascii=False)
            write({k: v for k, v in spec.items() if k != "track"})
            assert walker.setup(base, path) == (None, []), "沒有 track 一節：不追、不算寫錯"
            write({**spec, "track": {"flow": "沒有這張", "dictionary": "沒有.json"}})
            got = walker.setup(base, path)
            assert got == (None, ["流程卡沒有〈沒有這張〉這一節", "讀不到字典 沒有.json：FileNotFoundError"]), got
            write(spec)
            parts, bad = walker.setup(base, path)
            assert bad == [] and (parts["flow"]["name"], parts["url"], parts["title"], parts["events"]) == ("訂單", "http://127.0.0.1:9", "倉庫", meanings), bad
            os.environ["WMS_WEB_URL"] = "http://127.0.0.1:8"
            try:
                assert walker.setup(base, path)[0]["url"] == "http://127.0.0.1:8", "網頁的位址可以用環境變數換"
            finally:
                del os.environ["WMS_WEB_URL"]
            groups, bad = track.groups_from(base, os.path.join(tmp, "track_web_files"))
            assert bad == [] and [(g.hours, g.thing) for g in groups] == [(2.0, "訂單")], "技能書底下有 track 一節的讀法檔一份一組"
            real, bad = walker.setup(os.path.join(tmp, "skills_system"), os.path.join(tmp, "skills_system", "rmf_dispatch", "rmf.service.json"))
            assert real is not None and bad == [], ("技能書的讀法檔讀得懂", bad)

            when = datetime(2026, 12, 18, 8, 0, 0, tzinfo=timezone(timedelta(hours=8)))
            rows = []

            def rec(t, code, level="info", **fields):
                rows.append({"id": len(rows) + 1, "ts": (when + timedelta(seconds=t)).isoformat(), "node": "wms", "level": level, "code": code,
                             "fields": fields, "line": code})

            def hms(t):
                return (when + timedelta(seconds=t)).astimezone().strftime("%H:%M:%S")
            rec(0, "Y_IN", order="ord-0001", sku="同名單", bins="A-1")
            rec(1, "Y_IN", order="ord-0002", sku="同名單", bins="D-1")
            rec(2, "Y_IN", order="ord-0003", sku="同名單", bins="D-1")
            rec(3, "Y_OUT", order="ord-0003")                                   # 三張同名：一張出貨了
            for k in range(TRACK_CHOICES_MAX + 2):                              # 名字裡有「批」的比按鈕多兩張
                rec(4, "Y_IN", order=f"ord-{100 + k}", sku=f"批 {k}", bins="D-1")
            heads = len(rows)
            rec(5, "Y_PICK", order="ord-0001", sku="s1", bin="A-1", cart="c3")
            rec(6, "Y_JAM", "warn", sku="s1", belt="2")
            rec(7, "Y_PACK", sku="s1", bin="A-1")
            rec(8, "Y_PICK", order=f"ord-{100 + TRACK_CHOICES_MAX + 1}", sku="s7", bin="D-1", cart="c3")   # 網頁上點的那一張（提醒）
            rec(8, "Y_PACK", sku="s7", bin="D-1")
            rec(9, "Y_OUT", order="ord-0001")

            src, reads, now = FakeEvents(rows, heads), [], [20.0]             # 假的事件資料庫：前 n 筆看得到
            web = {"/v1/layout": wms_topo, "/v1/motion": {"carts": []},
                   "/v1/fleet": {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}],
                                 "holds": [{"cart": "c3", "on": "spot", "what": "A-1", "sure": True}], "zones": [], "stale_s": 0.3}}

            def get(p):
                reads.append(p)
                return web.get(p)
            root = os.path.join(tmp, "track_web_logs")

            def service():
                board = tracking.make(parts, root, src, get, lambda: when.timestamp() + now[0])
                return track.Service([track.Group(board, 2, parts["flow"]["object"])], os.path.join(tmp, "track_web_jobs"), every=0.05)
            svc = track._service["it"] = service()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{httpd.server_address[1]}"

            def call(p, body=None):
                req = urllib.request.Request(url + p, data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                             headers={"Content-Type": "application/json"})
                t0 = time.monotonic()
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read().decode("utf-8")
                call.took = time.monotonic() - t0
                return [json.loads(x) for x in raw.splitlines() if x.strip()] if p == "/api/send" else json.loads(raw)

            def said(lines, channel):
                return [m["event"] for m in lines if m.get("type") == "event" and m["event"].get("channel") == channel]

            def strip(text):
                return re.sub(r"（(?:已等 [^）]*|剛開始等)）", "", text)
            folder = ""

            def saved_lines():
                with open(os.path.join(folder, "progress.jsonl"), encoding="utf-8") as f:
                    return [json.loads(x)["line"] for x in f]

            def saved_notices():
                with open(os.path.join(folder, "notices.jsonl"), encoding="utf-8") as f:
                    return [json.loads(x) for x in f]
            try:
                ollama.chat = FakeChat()                                         # 追蹤的路上不叫模型：叫了就會看到這一個的紀錄
                lines = call("/api/send", {"message": "/track 同名單"})
                got = said(lines, "track")
                assert got == [{"channel": "track", "more": 0, "choices": [
                    {"key": "ord-0003", "text": f"「同名單」{hms(2)}，已經結束"}, {"key": "ord-0002", "text": f"「同名單」{hms(1)}，還沒做完"},
                    {"key": "ord-0001", "text": f"「同名單」{hms(0)}，還沒做完"}]}], got
                chat = said(lines, "chat")
                assert [(e["role"], e["text"]) for e in chat] == [("user", "/track 同名單")] and chat[0]["tokens"] > 0, chat
                card = [e["text"] for e in said(lines, "tool")]
                assert len(card) == 1 and card[0].startswith("[PASS] 「同名單」對到 3 個，列成按鈕給使用者點一個（點了才開始追）："), card
                told = [m["content"] for m in agent.messages[1:]]
                assert len(told) == 1 and told[0].startswith("[harness] 使用者在對話框直接叫了技能") and "/track 同名單" in told[0] \
                    and card[0] in told[0], ("你打的那一句與結果寫進主對話的紀錄（之後問得到）", told)
                assert ollama.chat.calls == [] and reads == [] and not os.path.exists(root), "列出來：不開始、不讀網頁、不叫模型"
                some = said(call("/api/send", {"message": "/track 還沒做完的訂單"}), "track")[0]       # 沒說是哪一張：還沒結束的列成按鈕（只有一張就是它）
                assert "ord-0003" not in [c["key"] for c in some["choices"]] and len(some["choices"]) + some["more"] == TRACK_CHOICES_MAX + 4, some
                many = said(call("/api/send", {"message": "/track 批"}), "track")[0]
                assert [c["key"] for c in many["choices"]] == [f"ord-{100 + k}" for k in range(TRACK_CHOICES_MAX + 1, 1, -1)] and many["more"] == 2, many
                started = call("/api/tracking/start", {"key": "ord-0001"})
                tid = started.get("started") or ""
                assert started == {"started": tid, "name": "同名單"} and tid.endswith("_ord-0001"), started
                assert call("/api/tracking/start", {"key": "ord-0001"}) == {"already": tid, "name": "同名單"}
                folder = os.path.join(root, tid)
                # 提醒（〈st4r〉規則 5）：網頁讀的狀態帶還沒到的時機（程式寫的字）；點了等、取消、不是時機的照實說；取消的到了不說
                a1, spot = "第 1 架位 A-1 號點「A 排貨架」", "｜c3 停在 A-1 號點「A 排貨架」"
                one = call("/api/tracking/state")["trackings"][0]
                assert (one["options"], one["more"], one["reminders"]) == (
                    [{"key": "1:揀貨", "text": a1 + "揀貨"}, {"key": "1:裝箱", "text": a1 + "裝箱"}], 0, []), one
                assert [call("/api/tracking/remind", {"id": tid, "key": k}) for k in ("1:揀貨", "1:裝箱", "2:揀貨")] == [
                    {"wait": a1 + "揀貨"}, {"wait": a1 + "裝箱"}, {"problem": "「2:揀貨」不是這一個可以設提醒的時機"}]
                assert [call("/api/tracking/unremind", {"id": tid, "key": "1:揀貨"}) for _ in range(2)] == [{"ok": True}, {"ok": False}]
                one = call("/api/tracking/state")["trackings"][0]
                assert ([o["key"] for o in one["options"]], [(r["key"], r["status"]) for r in one["reminders"]]) == (["1:揀貨"], [("1:裝箱", "waiting")]), one
                now[0] = 27.0
                one = call("/api/tracking/state")["trackings"][0]
                head = "「同名單」（1 架位，做完 0 架位）：還沒揀貨（已等 %d 秒）。走過的：收單 ✓"
                assert saved_lines() == [head % 20] and one["line"] == head % 27, (saved_lines(), one)
                assert (one["status"], one["name"], one["key"], one["notices"]) == ("tracking", "同名單", "ord-0001", []), one
                src.n, now[0] = heads + 2, 30.0
                svc.tick()
                jam = f"「同名單」出事 ⚠ {hms(6)}（第 1 架位 A-1 號點「A 排貨架」）：WARN Y_JAM 輸送帶卡住了。（belt=2）｜c3 停在 A-1 號點「A 排貨架」"
                svc.tick()
                one = call("/api/tracking/state")["trackings"][0]
                assert [n["text"] for n in one["notices"]] == [n["text"] for n in saved_notices()] == [jam], (one["notices"], saved_notices())
                assert strip(one["line"]) == strip(saved_lines()[-1]) and len(saved_lines()) == 2, (one["line"], saved_lines())
                # AI 回答到一半停住（對話的鎖拿著）：背景照樣讀、狀態照樣讀得到、進度照樣變；「追蹤 …」整句交給 AI
                gate, entered = threading.Event(), threading.Event()
                fake = FakeChat(main=[say("追蹤就是一直看著它走到哪。")])

                def slow(**kw):
                    entered.set()
                    gate.wait(20)
                    return fake(**kw)
                ollama.chat = slow
                box = {}
                talk = threading.Thread(target=lambda: box.update(lines=call("/api/send", {"message": "追蹤是什麼意思"})))
                talk.start()
                svc.begin()
                try:
                    assert entered.wait(10), "AI 開始回答了"
                    before = call("/api/tracking/state")["trackings"][0]["line"]
                    src.n, now[0] = heads + 3, 33.0
                    took, changed = [], False
                    for _ in range(40):                                  # 「等了幾秒」讀的時候照現在算，不算變：要背景讀到新的那一筆
                        changed = strip(call("/api/tracking/state")["trackings"][0]["line"]) != strip(before)
                        took.append(call.took)
                        if changed:
                            break
                        time.sleep(0.05)
                    assert changed and max(took) < 0.5 and not box, ("AI 在回答：狀態照樣讀得到（不等對話的鎖）、進度照樣變", changed, took)
                finally:
                    gate.set()
                    talk.join(30)
                    svc.end()
                remind_text = f"「同名單」{a1}裝箱 ✓ {hms(7)}{spot}"
                assert [(n["kind"], n["text"]) for n in saved_notices()] == [("出事", jam), ("提醒", remind_text)], \
                    ("背景讀到裝箱：提醒說一次；取消的揀貨不說", saved_notices())
                note = [e["text"] for e in said(box["lines"], "system") if e["text"].startswith("📍")]
                assert note == [] and said(box["lines"], "track") == [], ("「追蹤 …」不是程式認的開頭：不對、不寫右欄", note)
                assert [e["text"] for e in said(box["lines"], "chat") if e.get("role") == "assistant"] == ["追蹤就是一直看著它走到哪。"]
                said_to_ai = [m["content"] for m in agent.messages if m["role"] == "user" and not m["content"].startswith("[harness]")]
                assert said_to_ai == ["追蹤是什麼意思"], ("那一句照舊給 AI；進度與通知不寫進對話紀錄", said_to_ai)
                tail = next(c for c in fake.calls if c["role"] == "main")["messages"][-1]["content"]
                import agent_core.main_session.gate as gate_mod
                book, _ = gate_mod.load(agent.base_path)
                sec = {x["source"]: x["name"] for x in book["map"]["sections"]}
                assert f". {sec['背景的追蹤']}：1 行——" in tail and re.search(rf". {sec['背景的通知']}：[1-9] 行——", tail) \
                    and "「同名單」" not in tail and jam not in tail, \
                    ("主對話每一輪接在最後的只有先前的東西的目錄（在追的、通知各幾行），內容挑了問先前的才載入", tail[-600:])
                ollama.chat = FakeChat(main=[say("沒有這個指令。")])
                lines = call("/api/send", {"message": "/tracking 同名單"})
                wrong = [e["text"] for e in said(lines, "chat") if e.get("role") == "skill"]
                assert said(lines, "track") == [] and ollama.chat.calls == [] and len(wrong) == 1 \
                    and wrong[0].startswith("[ERROR] 沒有 /tracking 這個指令或技能。名字接近的：/track"), ("/tracking 不是追蹤：照實說、列名字接近的、不叫 AI", wrong)
                lines = call("/api/send", {"message": "/track 沒有這單"})
                none = said(lines, "track")
                assert len(none) == 1 and none[0]["none"] == "往前 2 小時的紀錄裡，沒有名字或編號對得到「沒有這單」的訂單" and none[0]["more"] == 4 \
                    and [c["key"] for c in none[0]["choices"]] == [f"ord-1{n:02d}" for n in range(9, 1, -1)] and all(c["text"].endswith("還沒做完") for c in none[0]["choices"]), \
                    ("對不到：照實說，還沒做完的列成按鈕（最多 TRACK_CHOICES_MAX 個、多的說還有幾個；待辦 #232）", none)
                assert [e["text"].split("。")[0] for e in said(lines, "tool")] == ["[ERROR] 往前 2 小時的紀錄裡，沒有名字或編號對得到「沒有這單」的訂單"], \
                    said(lines, "tool")
                # 網頁本身（無頭的 Chrome，evals/browser.py；這台沒有 Chrome 就略過、照實印出來）：一包一則、同一則照讀到的一直更新；通知一則
                # （重新整理也一樣）；一般的對話照樣通；好幾張列成按鈕（字是程式寫的、多的說還有幾張），點了開始那一張；停止追蹤；/track 對不到照實說
                chrome = browser.chrome_path()
                if chrome is None:
                    print("   （這台沒有 Chrome：t_tracking_web 的網頁本身那一段略過）")
                else:
                    page = browser.Page(chrome, os.path.join(tmp, "browser"))
                    entries = ("[...chatLog.querySelectorAll('.entry.track')].map(e => [e.children[0].textContent, e.children[1].textContent, "
                               "e.querySelector('.track-stop').style.display])")
                    shown = "[...chatLog.querySelectorAll('.entry.notice')].map(e => e.children[1].textContent)"

                    def lines_now():
                        return {t["id"]: t for t in call("/api/tracking/state")["trackings"]}

                    def js_text(text):
                        return json.dumps(text, ensure_ascii=False)
                    try:
                        page.go(url, ready=f"{entries}.length === 1")
                        assert page.js(entries) == [["追蹤中", lines_now()[tid]["line"], "inline-block"]] and page.js(shown) == [jam, remind_text], \
                            ("打開網頁：在追的一則、通知與提醒各一則", page.js(entries), page.js(shown))
                        words = page.js("chatLog.querySelector('.entry.track .track-words').textContent")
                        assert words == "\n".join(lines_now()[tid]["notes"]) and "字的意思：" in words and words.startswith("還要多久："), ("進度下面寫還要多久與這一步的字是什麼意思（跟 AI 看到的同一份）", words)
                        # 看圖的按鈕留著；右側可以放大、縮小（看查到的原文）
                        assert page.js("document.getElementById('attach-btn').textContent") == "附圖", "看圖的按鈕留著"
                        widen = "[document.getElementById('right-panel').classList.contains('wide'), document.getElementById('widen-btn').textContent]"
                        page.js("document.getElementById('widen-btn').click(); 1")
                        assert page.js(widen) == [True, "縮小"], ("右欄放大", page.js(widen))
                        page.js("document.getElementById('widen-btn').click(); 1")
                        assert page.js(widen) == [False, "放大"], ("右欄縮小", page.js(widen))
                        # 對話：網頁上打一般的一句，送到伺服器、AI（假的模型）回答，對話欄多「你」與「AI Agent」兩則；追蹤那一則照舊在
                        ollama.chat = FakeChat(main=[say("網頁上的對話照樣通。")])
                        talks = "[...chatLog.querySelectorAll('.entry.user, .entry.assistant')].map(e => [e.children[0].textContent, e.children[1].textContent])"
                        n_talk = len(page.js(talks))
                        page.js("msgBox.value = '網頁上問一句'; sendMessage(); 1")
                        got = page.until(f"{talks}.length === {n_talk + 2} && {talks}", what="網頁上的對話")
                        assert got[-2:] == [["你", "網頁上問一句"], ["AI Agent", "網頁上的對話照樣通。"]] and len(page.js(entries)) == 1, \
                            ("網頁上的對話：你說的、AI 回的都在對話欄", got[-2:])
                        now[0] = 36.0                                                  # 伺服器照現在算的「等了幾秒」變了：同一則跟著變
                        page.until(f"{entries}.length === 1 && {entries}[0][1] === {js_text(lines_now()[tid]['line'])}", what="同一則照讀到的更新")
                        page.js("msgBox.value = '/track 批'; sendMessage(); 1")
                        bar = page.until("trackBar.classList.contains('show') && [...document.querySelectorAll('#track-cands button')].map(b => b.textContent)",
                                         what="好幾張列成按鈕")
                        assert bar == [c["text"] for c in many["choices"]] and "還有 2 個" in page.js("document.getElementById('track-more').textContent") \
                            and len(page.js(entries)) == 1, ("按鈕的字是程式寫的、多的說還有幾張；還沒開始", bar)
                        page.js("document.querySelectorAll('#track-cands button')[0].click(); 1")
                        two = page.until(f"{entries}.length === 2 && !trackBar.classList.contains('show') && {entries}", what="點了：開始那一張")
                        picked = next(t for t in lines_now().values() if t["key"] == many["choices"][0]["key"])
                        assert two[1] == ["追蹤中", picked["line"], "inline-block"] and picked["line"].startswith(f"「{picked['name']}」"), two
                        # 用說的設提醒（〈st4r2〉規則 2）：打「/remind …」→ 對話裡「對嗎？」與按鈕，沒按之前一個都沒在等；按「對」→「等：…」那一行（原話跟著存）；
                        # AI 回的不能用 → 照實說、列全部還沒到的按鈕（不擋）、給照卡的通用說法，點一個就等那一個；AI 挑的 → 也給通用的說法，點下面別的 →
                        # 等的是點的那一個；程式對不出時右欄寫一行；主對話的紀錄只多你打的那一句與結果（〈mc1〉）。每一次試完按「不用了」取消（下面點按鈕的那一段照舊）
                        cards = "[...chatLog.querySelectorAll('.entry.track')]"
                        waits = f"[...{cards}[1].querySelectorAll('.track-remind')].map(r => r.firstChild.textContent)"
                        ask_cards = ("[...chatLog.querySelectorAll('.entry.system')].filter(e => e.children[0].textContent === '提醒')"
                                     ".map(e => e.children[1].textContent)")
                        bar_now = ("remindBar.classList.contains('show') && [document.getElementById('remind-head').textContent, "
                                   "...[...document.querySelectorAll('#remind-opts button')].map(b => b.textContent)]")
                        noted = "[...toolLog.querySelectorAll('.entry.progress')].map(e => e.children[1].textContent).filter(t => t.startsWith('程式對不出'))"
                        name, m1 = picked["name"], "第 1 架位 D-1 號點「月台」"
                        hint = "卡上可以提醒的是每一架位的「揀貨」「裝箱」；要別的時機可以再說一次，例：「/remind 第幾架位揀貨」"
                        talk_before = list(agent.messages)

                        def say_remind(text, n, pick=None):
                            ollama.chat = FakeChat(pick=[pick] if pick else [])
                            page.js(f"msgBox.value = {js_text(text)}; sendMessage(); 1")
                            return page.until(f"{ask_cards}.length === {n} && {bar_now}", what=f"「{text}」：給人看一次")

                        def press(k, want, said_text):
                            page.js(f"document.querySelectorAll('#remind-opts button')[{k}].click(); 1")
                            assert page.until(f"!remindBar.classList.contains('show') && {waits}.length === 1 && {waits}", what="按了：等") == [f"等：{want}"]
                            r = lines_now()[picked["id"]]["reminders"]
                            assert [(x["text"], x["status"], x["said"]) for x in r] == [(want, "waiting", said_text)], r
                            page.js(f"{cards}[1].querySelector('.track-remind button').click(); 1")
                            page.until(f"{waits}.length === 0", what="按「不用了」取消")
                        got = say_remind("/remind 月台 裝箱", 1)
                        assert got == ["對嗎？不是的話點一個：", "對", f"「{name}」{m1}揀貨"], ("程式對到一個：問對嗎；其他還沒到的列成按鈕（兩包加名字）", got)
                        assert page.js(ask_cards) == [f"我會在 「{name}」{m1}裝箱 時提醒你。對嗎？\n（程式對到的字：裝箱、月台）"], page.js(ask_cards)
                        assert lines_now()[picked["id"]]["reminders"] == [] and ollama.chat.calls == [] and page.js(noted) == [], \
                            "沒按之前不等；程式對到的不叫模型、右欄不寫"
                        press(0, m1 + "裝箱", "月台 裝箱")
                        got = say_remind("/remind 車去充電的時候", 2)                                  # 劇本沒寫：AI 回的不是程式給的編號
                        assert got == ["點一個時機，到了跟你說：", f"「{name}」{m1}揀貨", f"「{name}」{m1}裝箱"], ("AI 回的不能用：列按鈕、不擋", got)
                        assert page.js(ask_cards)[-1] == f"卡上可以提醒的時機裡沒有對到你說的（AI 連不到或回的不能用）\n{hint}", page.js(ask_cards)[-1]
                        heard_lines = ollama.chat.calls[0]["messages"][1]["content"].split("程式列出來的：\n")[1].splitlines()
                        assert [c["role"] for c in ollama.chat.calls] == ["pick"] and len(heard_lines) == 4 \
                            and heard_lines[2:] == [f"3. 「{name}」{m1}揀貨", f"4. 「{name}」{m1}裝箱"] and "（已經到了 " in heard_lines[0], \
                            ("一個字都沒對到：給 AI 全部（一定寫名字、到了的寫幾點到）", heard_lines)
                        assert page.js(noted) == ["程式對不出是哪一個（對到的字：沒有），請 AI 從 4 個時機裡挑一個…"], page.js(noted)
                        press(1, m1 + "裝箱", "車去充電的時候")
                        got = say_remind("/remind 月台把貨放好", 3, {"reason": "（測試）放好是裝箱", "pick": "2"})
                        assert got == ["對嗎？不是的話點一個：", "對", f"「{name}」{m1}揀貨"], got
                        assert page.js(ask_cards)[-1] == (f"我會在 「{name}」{m1}裝箱 時提醒你。對嗎？\n"
                                                          f"（AI：（測試）放好是裝箱）\n{hint}"), page.js(ask_cards)[-1]
                        press(1, m1 + "揀貨", "月台把貨放好")
                        # AI 幫人設的（交辦的領域 session 叫 remind）：AI 回覆說完、還沒有人按時程式補的那一句畫在回覆下面（待辦 #111；畫完拿掉，後面照舊數）
                        page.js("renderEvents([{channel: 'chat', role: 'assistant', text: '已經設好提醒了。'}, {channel: 'track', note: '提醒還沒開始等。'}]); 1")
                        assert page.js("[...chatLog.children].slice(-2).map(e => [e.children[0].textContent, e.children[1].textContent])") == [
                            ["AI Agent", "已經設好提醒了。"], ["提醒", "提醒還沒開始等。"]], page.js("[...chatLog.children].slice(-2).map(e => e.textContent)")
                        page.js("chatLog.lastElementChild.remove(); chatLog.lastElementChild.remove(); 1")
                        added = [m["content"] for m in agent.messages[len(talk_before):]]
                        assert agent.messages[:len(talk_before)] == talk_before and [a.split("\n")[1] for a in added] == [
                            "/remind 月台 裝箱", "/remind 車去充電的時候", "/remind 月台把貨放好"] \
                            and all(a.startswith("[harness] 使用者在對話框直接叫了技能") for a in added), ("主對話的紀錄只多你打的那一句與結果", added)
                        # 提醒（〈st4r〉規則 7）：還有沒到的時機的那一則才有「提醒我」；點了輸入框上面列時機（字照伺服器的），點一個就等、
                        # 進度下面寫「等：…」、在等的不再列；「不用了」取消；那一步到了另外一則（提醒），取消的不說
                        asks = f"{cards}.map(e => e.querySelector('.track-ask').style.display)"
                        assert page.js(asks) == ["none", "inline-block"], ("第一張的時機都到了；點的那一張有", page.js(asks))
                        texts = [o["text"] for o in picked["options"]]
                        opened = "remindBar.classList.contains('show') && [...document.querySelectorAll('#remind-opts button')].map(b => b.textContent)"
                        page.js(f"{cards}[1].querySelector('.track-ask').click(); 1")
                        assert page.until(opened, what="列時機") == texts and len(texts) == 2, (page.js(opened), texts)
                        page.js("document.querySelectorAll('#remind-opts button')[0].click(); 1")
                        page.until(f"!remindBar.classList.contains('show') && {waits}.length === 1", what="點了：等")
                        page.js(f"{cards}[1].querySelector('.track-ask').click(); 1")
                        assert page.until(opened, what="在等的不再列") == texts[1:], page.js(opened)
                        page.js("document.querySelectorAll('#remind-opts button')[0].click(); 1")
                        assert page.until(f"{waits}.length === 2 && {waits}", what="兩個都在等") == [f"等：{t}" for t in texts]
                        page.js(f"{cards}[1].querySelectorAll('.track-remind button')[1].click(); 1")
                        page.until(f"{waits}.length === 1", what="按「不用了」取消")
                        assert [r["key"] for r in lines_now()[picked["id"]]["reminders"]] == ["1:揀貨"], "網頁按的取消：伺服器取消了"
                        src.n = heads + 5                                              # 點的那一張揀貨、裝箱都到了：揀貨說一次，取消的裝箱不說
                        svc.tick()
                        picked_said = f"「{picked['name']}」{texts[0]} ✓ {hms(8)}{spot}"
                        reminds = "[...chatLog.querySelectorAll('.entry.notice.remind')].map(e => [e.children[0].textContent, e.children[1].textContent])"
                        got = page.until(f"{reminds}.length === 2 && {reminds}", what="到了：另外一則")
                        assert got == [["提醒", remind_text], ["提醒", picked_said]], got
                        assert page.until(f"{waits}[0].includes('✓') && {waits}", what="打勾") == [f"{texts[0]} ✓ {hms(8)}"], page.js(waits)
                        page.js("[...chatLog.querySelectorAll('.entry.track')][1].querySelector('.track-stop').click(); 1")
                        page.until(f"{entries}[1][0] === '追蹤：已停止' && {entries}[1][2] === 'none'", what="停止追蹤")
                        assert lines_now()[picked["id"]]["status"] == "stopped", "網頁按的停止：伺服器停了"
                        page.reload(ready=f"{entries}.length === 2 && {shown}.length === 3")
                        time.sleep(1.5)                                                 # 再讀一兩次：不多出來
                        assert [x[0] for x in page.js(entries)] == ["追蹤中", "追蹤：已停止"] and page.js(shown) == [jam, remind_text, picked_said], \
                            ("重新整理：每一則一次", page.js(entries), page.js(shown))
                        said_none = f"[...chatLog.querySelectorAll('.entry.system')].filter(e => e.textContent.includes({js_text(none[0]['none'])})).length"
                        before = page.js(said_none)
                        page.js("msgBox.value = '/track 沒有這單'; sendMessage(); 1")
                        page.until(f"{said_none} === {before + 1}", what="/track 對不到照實說")
                    finally:
                        page.close()
                # 伺服器重新開：接著追、送過的不再送；停止之後不讀、不寫、重新開不接
                svc = track._service["it"] = service()
                svc.tick()
                one = call("/api/tracking/state")["trackings"][0]
                assert one["id"] == tid and [n["text"] for n in one["notices"]] == [jam, remind_text] and len(saved_notices()) == 2, \
                    "重新開：接著追，送過的（提醒也是）不再送"
                assert call("/api/tracking/stop", {"id": tid}) == {"ok": True} and call("/api/tracking/stop", {"id": tid}) == {"ok": False}
                n, kept = len(reads), saved_lines()
                src.n, now[0] = heads + 4, 40.0
                svc.tick()
                one = call("/api/tracking/state")["trackings"][0]
                assert len(reads) == n and saved_lines() == kept and (one["status"], one["line"]) == ("stopped", kept[-1]), "停了：不讀、不寫"
                with open(os.path.join(folder, "track.json"), encoding="utf-8") as f:
                    assert json.load(f)["status"] == "stopped"
                svc = track._service["it"] = service()
                svc.tick()
                assert call("/api/tracking/state")["trackings"] == [], "停掉的：重新開不接"
                assert call("/api/tracking/stop", {"id": "沒有"}) == {"ok": False}
                # 沒有在追的時候（〈st4r2〉做法 1）：「/remind …」照實說、不叫模型；「提醒 …」不再是程式認的開頭，整句交給 AI、不寫右欄的那一行
                ollama.chat = FakeChat(main=[say("提醒要先追蹤。")])
                lines = call("/api/send", {"message": "提醒 月台揀貨"})
                assert [e["text"] for e in said(lines, "system") if e["text"].startswith("⏰")] == [] and said(lines, "track") == [] \
                    and [e["text"] for e in said(lines, "chat") if e.get("role") == "assistant"] == ["提醒要先追蹤。"], lines
                ollama.chat = FakeChat()
                lines = call("/api/send", {"message": "/remind 月台揀貨"})
                got = said(lines, "track")
                assert got == [{"channel": "track", "ask": {"said": "月台揀貨", "none": "沒有可以設提醒的時機：提醒掛在在追的那一包上（先「/track <名字>」），"
                                                                                       "時機照流程卡的「提醒」那一行"}}] and ollama.chat.calls == [], got
                assert [e["text"].split("。")[0] for e in said(lines, "tool")] == ["[ERROR] 沒有可以設提醒的時機：提醒掛在在追的那一包上（先「/track <名字>」），"
                                                                                  "時機照流程卡的「提醒」那一行"], said(lines, "tool")
            finally:
                httpd.shutdown()
                httpd.server_close()
                track._service.pop("it", None)
            # 網頁：每 1 秒讀一次、照通知的 id 只顯示一次；網頁與伺服器這一層的字沒有系統的名稱（系統的東西只在資料）
            with open(os.path.join(tmp, "web_app", "static", "index.html"), encoding="utf-8") as f:
                page = f.read()
            part = page.split("// ===== 追蹤")[1].split("// ===== 影像附件")[0]
            assert "const TRACK_POLL_MS = 1000;" in part and "fetch('/api/tracking/state')" in part and "setTimeout(pollTracking, TRACK_POLL_MS)" in part
            assert "track.shown.has(k)" in part and "const k = t.id + '|' + n.id;" in part, "通知照 id 只顯示一次"
            with open(os.path.join(tmp, "agent_core", "background", "track.py"), encoding="utf-8") as f:
                code = f.read()
            for word in ("工作包", "調度", "rmf", "tb1", "WEB_PLATFORM"):
                assert word not in part and word not in code, word

        def t_datamap_changes():
            # 這一筆之前改了什麼（框架討論紀錄第 4 節〈f4 量完之後〉，2026-12-15 定案；第一百二十四次之十三起用技能 event_log 的讀法）：從問的那一筆出發，地圖「影響」
            # 寫著那一種事件的節，那一筆之前每一節最後幾筆紀錄（指定代碼的每一種、原文含字的每一段字各讀；整頁存檔只列跟前一次存檔不一樣的；沒有前一次列記這一筆的
            # 程式的參數；只有一個的照原文；出處是事件資料庫的編號），那一筆之前沒有紀錄的節寫一行；已經在已知的不再列；那一筆之後的不算；
            # 沒有地圖、那一筆不歸任何一節管是空的
            from agent_core.retrieval import datamap
            from agent_core.common.config import EVENT_READ_ROWS
            base = os.path.join(tmp, "chg_base")
            os.makedirs(os.path.join(base, "t"), exist_ok=True)
            rows = ev_rows([(90.0, "web.event", "X_SET", {"changes": "x.timeout:3,x.speed:1,y.gap:5"}),       # 1：第一次整頁存檔
                            (95.0, "web.event", "X_SET", {"changes": "x.timeout:0.3,x.speed:1,y.gap:5"}),     # 2：改了 x.timeout
                            (96.0, "web.event", "X_AUTO", {"actor": "admin", "changes": "idle:false"}),       # 3：一次一個
                            (97.0, "web.event", "X_ROSTER", {"op": "upsert"}),                                 # 4：不歸它管
                            (98.0, "x.event", "X_NOTE", {"text": "reload_map_v2"}),                            # 5：原文含「map_v」
                            (105.0, "x.event", "X_STOP", {"robot": "amr_07", "reason": "wait"}),
                            (107.0, "x.event", "X_STOP", {"robot": "amr_07", "reason": "wait"}),               # 7：問的那一筆
                            (108.0, "web.event", "X_SET", {"changes": "x.timeout:3,x.speed:1,y.gap:5"})])      # 8：那一筆之後
            db, ev = FakeEvents(rows, len(rows)), rows[6]
            assert datamap.changes(base, db, ev, 3) == [] and db.calls == [], "沒有地圖：空的、不讀"
            with open(os.path.join(base, "t", "MAP.md"), "w", encoding="utf-8") as f:
                f.write("## 車\n- 是什麼：一台\n- 查法：問系統\n- 資料：robots\n\n"
                        "## 參數\n- 是什麼：系統的參數\n- 查法：看紀錄\n- 資料：事件 X_SET\n- 影響：X_STOP\n\n"
                        "## 自動\n- 是什麼：自動調度\n- 查法：看紀錄\n- 資料：事件 X_AUTO\n- 影響：X_STOP\n\n"
                        "## 重啟\n- 是什麼：服務重新啟動\n- 查法：看紀錄\n- 資料：事件 X_RESTART\n- 影響：X_STOP\n\n"
                        "## 車上的圖\n- 是什麼：車自己載入的圖\n- 查法：看紀錄\n- 資料：log 裡含「map_v」的那幾行\n- 影響：X_STOP\n\n"
                        "## 名冊\n- 是什麼：有哪幾台\n- 查法：問系統\n- 資料：事件 X_ROSTER\n- 影響：X_NONE\n")
            got = datamap.changes(base, db, ev, 3)
            assert got[0] == "【這一筆之前改了什麼】X_STOP 照資料地圖的「影響」歸〈參數〉〈自動〉〈重啟〉〈車上的圖〉管；程式查的這一筆之前這幾節的紀錄（每一節最後 3 筆）：", got[0]
            assert got[1].startswith("編號 1　") and got[1].endswith("web.event：X_SET changes=x.timeout:3,x.speed:1（整頁存檔 3 個參數，沒有前一次存檔可以比，"
                                                                    "列記這一筆的程式（x）的 2 個）"), ("沒有前一次：列記問的那一筆的程式（x.event → x）的參數", got[1])
            assert got[2].startswith("編號 2　") and got[2].endswith("X_SET changes=x.timeout:3→0.3（整頁存檔 3 個參數，跟前一次存檔（編號 1）不一樣的 1 個）"), \
                ("有前一次：只列改了的，寫成舊→新", got[2])
            assert got[3].startswith("編號 3　") and got[3].endswith("X_AUTO actor=admin changes=idle:false"), ("只有一個的照原文", got[3])
            assert got[4].startswith("編號 5　") and got[4].endswith("X_NOTE text=reload_map_v2"), ("原文含字的那一節", got[4])
            assert got[5:] == ["這一筆之前沒有紀錄：〈重啟〉"] and not any(x.startswith(("編號 4　", "編號 8　")) for x in got), ("不歸它管的、那一筆之後的不列；沒有紀錄的節寫一行", got[5:])
            reads = [(c[1]["codes"], c[1]["word"], c[1]["upto"], c[1]["last"]) for c in db.calls]
            assert reads == [(["X_SET"], None, 7, EVENT_READ_ROWS), (["X_AUTO"], None, 7, EVENT_READ_ROWS), (["X_RESTART"], None, 7, EVENT_READ_ROWS),
                             ((), "map_v", 7, EVENT_READ_ROWS)], ("每一種代碼、每一段字各讀那一筆之前的最後幾筆", reads)
            last1 = datamap.changes(base, db, ev, 1)
            assert [x.split("　")[0] for x in last1[1:4]] == ["編號 2", "編號 3", "編號 5"] and "跟前一次存檔（編號 1）" in last1[1], ("每一節最後 last 筆；前一次存檔照樣拿來比", last1)
            assert not any(x.startswith("編號 3　") for x in datamap.changes(base, db, ev, 3, given={"編號 3"})[1:]), "已經在已知的不再列"
            assert datamap.changes(base, db, dict(ev, code="X_YIELD"), 3) == [], "那一筆不歸任何一節管：空的"

        def delegate(push):
            """交辦給領域 session 一次：問題是那一筆與要查的那一題，項目是要查的那一題（附出處）與處理建議 → {"job", "answers": 回覆裡每一項的回答}。
            測回答的核對（出處、時間的寫法、程式補上的出處）。"""
            agent.begin_turn()
            session = domain_session.DomainSession(agent, agent.domain_registry())
            job = session.start(f"{push['event']}\n{push['ask']}", push["ask"], [f"{push['ask']}（附出處）", "處理建議"])
            return {"job": job, "answers": "\n".join(session.answer_lines(job))}

        def t_cite_clock():
            # 時間的兩種寫法（設計筆記 2.178）：工具讀到的 log 行寫秒數（ROS 2 的 [1795849921.630…]），手冊查到的行（handbook_check）寫時:分:秒；AI 照那種寫法寫時間、引用工具讀到的那一行，
            # 核對把那一行的秒數換算成時:分:秒（跟 eventdb.line 同一種：本機的時區）一起比——以前在原文找不到「01.630」而交回
            from datetime import datetime
            d = os.path.join(tmp, "clock_logs")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [1795849921.630312398] [x.event]: X_CAUSE robot=amr_07 code=e42\n"
                        "[INFO] [1795849922.000000000] [x.event]: X_STOP robot=amr_07\n")
            clock = lambda t: datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-3]
            seen = answers.with_clock("[INFO] [1795849921.630312398] [x.event]: X_CAUSE")
            assert f"{clock(1795849921.630312398)[:8]}.630312398" in seen and clock(1795849921.630312398) in seen, ("照原文的小數位數也換算（設計筆記 2.179）", seen)
            agent.current_cwd = d
            try:
                push = {"event": f"{clock(1795849922.0)[:8]} x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了"}
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("robot=amr_07"),
                                         ds("report", answers=[(1, "answered", f"{clock(1795849921.630312398)} 先有 X_CAUSE code=e42", ["rosout.log:1"]),
                                                               (2, "answered", "先處理 X_CAUSE 再復歸", [])], reply="找到了")])
                ollama.chat = fake
                res = delegate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert not any("在出處的那幾段裡找不到" in m for m in sent) and not res["job"].get("problems"), \
                    ("照已知的寫法寫的時間：換算之後對得上就收", sent[-1][-600:])
            finally:
                agent.current_cwd = tmp

        def t_cite_seen():
            # 看得到的行都可以引用（設計筆記 2.178）：搜尋附的前後幾行（-C；find_lines 的骨架帶前後兩行）收據沒記，AI 引用其中一行以前被當成對不到；那一行的原文出現在 AI 讀過的結果裡就算看過，
            # 核對照樣看那一行（寫的事實不在那一行、讀過的結果裡只有一行寫著時，程式補進出處：t_cite_fix）
            d = os.path.join(tmp, "seen_logs")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [100.000000000] [x.event]: X_OTHER robot=amr_09 mode=idle\n"
                        "[INFO] [101.000000000] [x.event]: X_CAUSE robot=amr_07 code=e42\n"
                        "[INFO] [102.000000000] [x.event]: X_STOP robot=amr_07\n"
                        "[INFO] [103.000000000] [x.event]: X_DONE robot=amr_08 reason=cancelled\n")
            agent.current_cwd = d
            try:
                push = {"event": "08:01:42 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了"}
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_lines"), fill(params=[("keyword", "X_STOP", "X_STOP")]),
                                         ds("report", answers=[(1, "answered", "停下來之前先有 X_CAUSE code=e42", ["rosout.log:2"]),
                                                               (2, "answered", "先處理 X_CAUSE 再復歸", [])], reply="找到了")])
                ollama.chat = fake
                res = delegate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert not any("不在這個 session 的結果裡" in m for m in sent) and not res["job"].get("problems"), ("搜尋的前後幾行看到的行：收", sent[-1][-600:])
                assert "> rosout.log:2：[INFO] [101.000000000] [x.event]: X_CAUSE" in res["answers"], ("回覆附那一行", res["answers"])

                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="find_lines"),
                                         fill(params=[("keyword", "X_STOP|X_DONE", "X_STOP")]),
                                         ds("report", answers=[(1, "answered", "旁邊那一筆是 reason=cancelled", ["rosout.log:2"]), (2, "answered", "看 amr_08", [])],
                                            reply="找到了")])
                ollama.chat = fake
                res = delegate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert not any("不在你引用的那幾行裡" in m for m in sent) and "rosout.log:4（程式補上）" in res["answers"], \
                    ("寫的事實不在看過的那一行、只有一行寫著：程式補進出處", res["answers"])
            finally:
                agent.current_cwd = tmp

        def t_cite_fix():
            # 引用錯行時程式補上（設計筆記 2.180）：照原文寫的事件代碼與欄位=值不在引用的那幾行，讀過的結果裡寫著它的只有一行——程式直接把那一行補進出處、不交回
            # （AI 查到原因卻引用錯行、交回附了對的那一行也不照著改，那個方向就算查不到）；補上的那一行也寫著別的字時一起算；回覆標「程式補上」、job 記 program_refs
            d = os.path.join(tmp, "fix_logs")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [100.000000000] [x.event]: X_OTHER robot=amr_09 mode=idle\n"
                        "[INFO] [101.000000000] [x.event]: X_CAUSE robot=amr_07 code=e42\n"
                        "[INFO] [102.000000000] [x.event]: X_STOP robot=amr_07\n")
            agent.current_cwd = d
            try:
                push = {"event": "08:01:42 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了"}
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("robot="),
                                         ds("report", answers=[(1, "answered", "停下來之前先有 X_CAUSE code=e42", ["rosout.log:1"]), (2, "answered", "先處理 X_CAUSE", [])],
                                            reply="找到了")])
                ollama.chat = fake
                res = delegate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert not any("不在你引用的那幾行裡" in m for m in sent) and not res["job"].get("problems"), ("只有一行寫著：程式補上、不交回", sent[-1][-600:])
                got = {a["item"]: a for a in res["job"]["answers"]}
                assert got[1]["refs"] == ["rosout.log:1", "rosout.log:2"] and got[1].get("program_refs") == ["rosout.log:2"], got[1]
                assert "rosout.log:2（程式補上）" in res["answers"] and "> rosout.log:2：" in res["answers"], ("回覆標出來、附那一行", res["answers"])
            finally:
                agent.current_cwd = tmp

        def t_context_dropped():
            # 背景與限制不是使用者的原話的由程式拿掉、不交回（框架討論紀錄第 33 輪的 V1）：填的「無」、自己整理的經過拿掉，交辦照收；job 只記原話的
            # 那幾則（領域 session 看不到背景與限制，第 36 輪）；拿掉的記在 job 與評測的紀錄。歸屬只算原話的：改寫的限制拿掉之後，那一段照樣算沒放進任何一欄
            q = "pkg 的 alpha 最近改過。alpha 定義在哪？先不要改任何檔案。"
            act = task3("找 pkg 裡的 alpha 定義在哪", ["alpha 定義在哪？"], ["pkg 的 alpha 最近改過。", "之前查過一次沒找到"], ["無", "先不要改任何檔案。"])
            fake = FakeChat(main=[act, say("好")], session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q, fake)[0])
            assert not outs[0].startswith("[ERROR]"), ("不是原話的背景與限制拿掉、交辦照收", outs[0][:300])
            job = last_job()
            assert (job["background"], job["constraints"], job["dropped"]) == (["pkg 的 alpha 最近改過。"], ["先不要改任何檔案。"],
                                                                              ["之前查過一次沒找到", "無"]), job
            first = fake.session_msgs(0)[-1]["content"]
            assert "之前查過一次沒找到" not in first and "- 無" not in first, first[:900]
            assert "之前查過一次沒找到" not in domain_session.DomainSession._anchor(job), "提煉的錨點也沒有"
            rec = domain_calls.calls(agent, act, outs[0])[0]
            assert rec["background"] == ["pkg 的 alpha 最近改過。", "之前查過一次沒找到"] and rec["dropped"] == ["之前查過一次沒找到", "無"], rec
            fake = FakeChat(main=[task3("找 pkg 裡的 alpha", ["alpha 定義在哪？"], ["pkg 的 alpha 最近改過。"], ["不要改檔案"]),
                                  task3("找 pkg 裡的 alpha", ["alpha 定義在哪？"], ["pkg 的 alpha 最近改過。"], ["先不要改任何檔案。"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q, fake)[0])
            assert outs[0].startswith("[ERROR]") and "「先不要改任何檔案。」沒有放進交辦的任何一欄" in outs[0], ("改寫的限制拿掉，那一段照樣交回", outs[0][:400])
            assert not outs[1].startswith("[ERROR]") and last_job()["dropped"] == [], "補上原話就過"

        def t_quote_width():
            # 原話的核對把全形與半形當成一樣（框架討論紀錄第 46 輪）：只差全形與半形的逗號、空白的限制照收、存成使用者原本的寫法（不再交回歸屬）；
            # 模型寫的照舊記在評測的紀錄；「、」寫成「,」還是算改寫、拿掉
            q = "先不要改任何檔案，只看 pkg。pkg 的 alpha 定義在哪？"
            act = task3("找 pkg 的 alpha 定義", ["pkg 的 alpha 定義在哪？"], [], ["先不要改任何檔案, 只看 pkg。"])
            fake = FakeChat(main=[act, say("好")], session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q, fake)[0])
            assert not outs[0].startswith("[ERROR]"), ("只差全形與半形的逗號、空白：照收", outs[0][:300])
            job = last_job()
            assert (job["constraints"], job["dropped"]) == (["先不要改任何檔案，只看 pkg。"], []), (job["constraints"], job["dropped"])
            rec = domain_calls.calls(agent, act, outs[0])[0]
            assert rec["constraints"] == ["先不要改任何檔案, 只看 pkg。"], rec["constraints"]
            q2 = "alpha、beta 定義在哪？"
            fake = FakeChat(main=[task("找 alpha 與 beta", ["alpha,beta 定義在哪？"]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
            tools_of(turn(q2, fake)[0])
            assert last_job()["dropped"] == ["alpha,beta 定義在哪？"], last_job()["dropped"]

        def t_report_constraints():
            # 交辦帶著限制：回報之前先交回一次、列出限制的原話（框架討論紀錄第 50 輪的（Da））；再回報就收（只交回一次）。沒有限制的照舊直接收（其他項目）。
            # 第一次回報寫了查不到的那一段：先交回程式寫的問句（第 55 輪，t_gap_questions），再回報才對照限制
            q = "pkg 的 alpha 定義在哪？回答時附上檔名。"
            act = task3("找 pkg 的 alpha 定義在哪", ["pkg 的 alpha 定義在哪？"], [], ["回答時附上檔名。"])
            fake = FakeChat(main=[act, say("好")],
                            session=[ds("domains", domains=["repo_analysis"]),
                                     ds("report", answers=[(1, "not_found", "沒有找到 alpha 的定義", [])], reply="第一次"),
                                     ds("report", answers=[(1, "not_found", "沒有找到 alpha 的定義", [])], reply="查過了"),
                                     ds("report", answers=[(1, "not_found", "沒有找到 alpha 的定義（沒有對應的檔名）", [])], reply="第三次")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and job.get("report_constraints_asked"), (job["status"], job.get("report_constraints_asked"))
            assert "還沒查到的：「沒有找到 alpha 的定義」" in fake.session_msgs(2)[-1]["content"], "先交回程式寫的問句"
            told = fake.session_msgs(3)[-1]["content"]
            assert "回答時附上檔名。" in told and "回報之前" in told, told[:300]
            assert job["answers"][0]["text"].endswith("（沒有對應的檔名）"), job["answers"]

        def t_gap_questions():
            # 第一次回報：程式從回報找出還沒查清楚的地方、寫成具體的問句、照項目分組交回一次（框架討論紀錄第 55 輪；agent_core/verification/gaps.py）；
            # 交回之後再回報照舊收（只交回一次）；寫不出問句的照舊直接收（其他項目，例：t_tool_flow 的 turns）；交回之後用到上限或模型沒有回覆時
            # 照最後一次回報收尾（第 55 輪的 R55a ②）
            from agent_core.verification import gaps
            d = tempfile.mkdtemp(prefix="gaps_")
            extra = {"cfg/limits.py": "# 速度的上限\nSPEED_CAP_LOW = 0.3\n# OLD_CAP = 0.5\n",
                     "pkg2/node.py": "class Node:\n    def run(self):\n        self.pub.publish(self.core.make_msg())\n        delay = self.params.delay_ms\n",
                     "pkg3/sched.py": SCHED}
            for rel, text in dict(NODE_FILES, **CAM_FILES, **extra).items():
                os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
                with open(os.path.join(d, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            outs = ["## cfg/limits.py\n2: SPEED_CAP_LOW = 0.3\n", "## docs/spec.md\n| SPEC-A12 | WAIT_ACK | 等確認 |\n",
                    "## docs/flow.md\n| FLOW-C03 | WAIT_DONE | 等完成 | `pkg/flow.py:12` |\n",
                    "---\nid: 3\nscript: grep_cmd.py\ncommand: EXECUTE: scripts/grep_cmd.py HOLD_TIMEOUT docs/flow.md\n---\n[PASS] 搜尋「HOLD_TIMEOUT」：共 0 筆\n",
                    "[PASS] 定義 1 處\n## 定義（1）\npkg/cap.py:4: SPEED_CAP_HIGH = 0.9\n"]

            def ask(text, items=("rate 從哪裡來？",)):
                return gaps.questions(list(items), [{"item": 1, "status": "answered", "text": text, "refs": []}], outs, d)
            try:
                # R1：程式檔那一行出現的常數、回答沒寫值 → 問；寫了值的、只在規格書出現的（狀態名稱）不問
                got = ask("上限送到 SPEED_CAP_LOW")
                assert got == [("R1", 1, "SPEED_CAP_LOW 這個常數的值是什麼、在哪裡定義？")], got
                assert ask("上限是 SPEED_CAP_LOW = 0.3") == [] and ask("狀態是 WAIT_ACK") == []
                # 只是提到程式檔的行不算（第 60 輪（續））：規格書表格的列最後附的程式位置、存檔開頭的資料（command 有腳本的檔名與搜尋的字）；
                # 那一行開頭就是程式檔的 路徑:行號 照問；使用者原始問題裡就有的名稱不問（項目省略了它）
                assert ask("狀態是 WAIT_DONE") == [] and ask("逾時用 HOLD_TIMEOUT") == [], (ask("狀態是 WAIT_DONE"), ask("逾時用 HOLD_TIMEOUT"))
                got = ask("上限送到 SPEED_CAP_HIGH")
                assert got == [("R1", 1, "SPEED_CAP_HIGH 這個常數的值是什麼、在哪裡定義？")], got
                said = [{"item": 1, "status": "answered", "text": "上限送到 SPEED_CAP_LOW", "refs": []}]
                assert gaps.questions(["送到哪裡？"], said, outs, d, question="SPEED_CAP_LOW 送到哪裡？") == [], "原始問題裡就有的名稱"
                assert gaps.questions(["送到哪裡？"], said, outs, d) == [("R1", 1, "SPEED_CAP_LOW 這個常數的值是什麼、在哪裡定義？")]
                # 收據記的程式檔那一行（code_ast_reader 的定義、呼叫、指定）也算；原文寫「<檔案>.py 裡沒有」、收據的那一行在文件裡的不算
                said = [{"item": 1, "status": "answered", "text": "命名空間取自 RANGE_NS", "refs": []}]
                found_in = [{"tool": "code_ast_reader", "path": "/w/pkg/env.py", "items": [{"kind": "assign", "line": 3, "text": "RANGE_NS = 'r1'",
                                                                                          "path": "/w/pkg/env.py"}]}]
                assert gaps.questions(["從哪裡來？"], said, ["[PASS] /w/pkg/env.py 裡「RANGE_NS」出現 1 處（AST）"], d, receipts=found_in) == \
                    [("R1", 1, "RANGE_NS 這個常數的值是什麼、在哪裡定義？")]
                assert gaps.questions(["從哪裡來？"], said, ["[PASS] /w/pkg/other.py 裡沒有「RANGE_NS」（AST）"], d) == [], "工具說程式檔裡沒有"
                in_doc = [{"tool": "code_ast_reader", "items": [{"line": 3, "text": "RANGE_NS 是命名空間", "path": "/w/docs/env.md"}]}]
                assert gaps.questions(["從哪裡來？"], said, [""], d, receipts=in_doc) == [], "收據的那一行在文件裡"
                # R2：屬性鏈 → 問前面那一段從哪裡來；檔名不算
                got = ask("由 self.cfg.rate_hz 決定")
                assert got == [("R2", 1, "self.cfg 是在哪裡建立、從哪裡讀進來的？（self.cfg.rate_hz）")], got
                assert ask("寫在 demo.launch.py") == []
                # R3：自己寫了查不到的那一段 → 那一段寫成問句（附像程式名稱的字）
                got = ask("rate 用 5.0；input_topic 的來源未找到")
                assert got == [("R3", 1, "還沒查到的：「input_topic 的來源未找到」——input_topic 要從哪個檔案或名稱查？")], got
                # 項目提到、步驟與回答都沒用過的程式名稱不問（第 62 輪拿掉 R5：量過 16 次沒有一次讓答案變好）
                got = ask("是 5.0", items=("rate_hz 的預設值是多少？",))
                assert got == [], ("項目提到的名稱不再問", got)
                # R6：引用的那一行由程式讀——宣告參數帶預設值、標頭檔的宣告（只寫檔名：工作目錄裡唯一的一個）、註解掉的寫法、說明用的註解看下一行
                got = ask("預設 5.0（ndemo/src/demo_node.cpp:6）")
                assert got == [("R6", 1, "rate_hz 在 demo_node.cpp 第 6 行宣告了預設值：實際執行時有沒有被 launch 檔或設定檔設定成別的值？")], got
                got = ask("宣告在 frame_grabber.h 第 5 行")
                assert got == [("R6", 1, "grabFrame 在 frame_grabber.h 第 5 行附近是宣告：它的實作（定義）在哪個檔案、哪一行？")], got
                got = ask("舊的上限在 cfg/limits.py:3")
                assert got == [("R6", 1, "limits.py 第 3 行是註解掉的寫法：實際用的設定寫在哪裡？")], got
                got = ask("上限寫在 other/place/cfg/limits.py:1")
                assert got == [("R6", 1, "SPEED_CAP_LOW 這個常數的值是什麼、在哪裡定義？")], ("路徑的結尾對到 cfg/limits.py、註解看下一行", got)
                # R6：那一行的屬性鏈後面接著「(」（呼叫）不問，讀一個值的照問
                assert ask("在 pkg2/node.py:3 呼叫") == [], ask("在 pkg2/node.py:3 呼叫")
                got = ask("在 pkg2/node.py:4 讀")
                assert got == [("R6", 1, "self.params 是在哪裡建立、從哪裡讀進來的？（self.params.delay_ms）")], got
                # R7：引用的那一行把所在函式的參數存進屬性 → 問是哪裡建立（__init__）或呼叫、傳進什麼；存常數的不問
                got = ask("由 pkg3/sched.py:3 決定")
                assert got == [("R7", 1, "params 是建立 Sched 時傳進來的：是哪裡建立 Sched、傳進來的 params 是怎麼來的？")], got
                assert ask("在 pkg3/sched.py:4") == [], ask("在 pkg3/sched.py:4")
                got = ask("在 pkg3/sched.py:7")
                assert got == [("R7", 1, "value 是呼叫 set 時傳進來的：是哪裡呼叫 set、傳進來的 value 是怎麼來的？")], got
                # 答完整的：沒有要問的；項目編號不在項目裡的回答不看
                assert ask("rate 的預設值是 5.0（ndemo/src/demo_node.cpp:7 讀進 rate_）") == []
                assert gaps.questions(["a 是多少？"], [{"item": 3, "status": "answered", "text": "由 self.cfg.rate_hz 決定", "refs": []}], outs, d) == []
                # 交回的說明照項目分組：每一項列出原話與它的問句
                found = [("R2", 2, "q2"), ("R1", 1, "q1a"), ("R3", 1, "q1b")]
                text = gaps.message(["甲是多少？", "乙在哪？"], found)
                assert "第 1 項（甲是多少？）：\n- q1a\n- q1b\n第 2 項（乙在哪？）：\n- q2" in text and "不是使用者新的問題" in text, text
            finally:
                shutil.rmtree(d, ignore_errors=True)
            q = "pkg 的 alpha 回傳什麼？"
            fake = FakeChat(main=[task("找 pkg 的 alpha 回傳什麼", ["pkg 的 alpha 回傳什麼？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]),
                                     ds("report", answers=[(1, "answered", "回傳 self.cfg.offset 加 1", [])], reply="第一次"),
                                     ds("report", answers=[(1, "not_found", "self.cfg 的來源查過了，沒有這個設定", [])], reply="第二次")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done", job["status"]
            assert job["gaps"] == [{"rule": "R2", "item": 1, "question": "self.cfg 是在哪裡建立、從哪裡讀進來的？（self.cfg.offset）", "round": 1}], job.get("gaps")
            told = fake.session_msgs(2)[-1]["content"]
            assert told.startswith("系統核對你的回報") and "第 1 項（pkg 的 alpha 回傳什麼？）：\n- self.cfg 是在哪裡建立" in told, told[:300]
            assert "不是使用者新的問題" in told and "查到的改寫那一項的回答" in told and "只改上面列出的那幾項" in told, told[:400]
            assert job["answers"][0]["text"].startswith("self.cfg 的來源查過了"), ("交回之後再回報、沒有新的問句就收", job["answers"])
            assert job["gap_checks"] == [1, 0], job.get("gap_checks")
            # 往下一層（第 56 輪）：交回之後的回報引用了存起傳進來的參數的那一行 → 再交回一次、只問新的；第三次回報不再看（最多看兩次）
            os.makedirs("pkg3", exist_ok=True)
            with open("pkg3/sched.py", "w", encoding="utf-8") as f:
                f.write(SCHED)
            try:
                fake = FakeChat(main=[task("找 pkg 的 alpha 回傳什麼", ["pkg 的 alpha 回傳什麼？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "answered", "回傳 self.cfg.offset 加 1", [])], reply="第一次"),
                                         ds("report", answers=[(1, "answered", "self.cfg 在 pkg3/sched.py:3 由傳入的 params 設定", [])], reply="第二次"),
                                         ds("report", answers=[(1, "not_found", "params 的來源查過了，沒有找到建立的地方", [])], reply="第三次")])
                turn(q, fake)
            finally:
                shutil.rmtree("pkg3", ignore_errors=True)
            job = last_job()
            assert job["status"] == "done" and job["gap_checks"] == [1, 1], (job["status"], job.get("gap_checks"))
            assert [(g["rule"], g["round"]) for g in job["gaps"]] == [("R2", 1), ("R7", 2)], job["gaps"]
            told2 = fake.session_msgs(3)[-1]["content"]
            assert "params 是建立 Sched 時傳進來的" in told2 and "self.cfg 是在哪裡建立" not in told2, ("第二次只問新的", told2[:300])
            assert job["answers"][0]["text"].startswith("params 的來源查過了"), ("第三次回報照舊收（最多看兩次）", job["answers"])
            # 同一項的同一種問句不再問（換個說法的查不到）
            fake = FakeChat(main=[task("找 pkg 的 alpha 回傳什麼", ["pkg 的 alpha 回傳什麼？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]),
                                     ds("report", answers=[(1, "not_found", "alpha 的來源未找到", [])], reply="第一次"),
                                     ds("report", answers=[(1, "not_found", "alpha 的設定檔也未找到", [])], reply="第二次")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and job["gap_checks"] == [1, 0] and len(job["gaps"]) == 1, (job.get("gap_checks"), job.get("gaps"))
            # 第一次回報寫不出問句的，之後的回報不再看（交回修出處之後的回報寫了屬性鏈也不問）
            fake = FakeChat(main=[task("找 pkg 的 alpha 回傳什麼", ["pkg 的 alpha 回傳什麼？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]),
                                     ds("report", answers=[(1, "answered", "回傳 x 加 1", [])], reply="第一次"),
                                     ds("report", answers=[(1, "not_found", "self.cfg.offset 的值查不到", [])], reply="第二次")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and job["gap_checks"] == [0] and job["gaps"] == [], (job.get("gap_checks"), job.get("gaps"))
            assert not any("系統核對你的回報" in m["content"] for m in job["messages"] if m["role"] == "user"), "沒有交回問句"
            # 交回之後去查、用到技能的上限：照最後一次回報收尾（不丟掉已經寫好的回答）
            saved = domain_session.DOMAIN_STEPS_MAX
            domain_session.DOMAIN_STEPS_MAX = 1
            try:
                fake = FakeChat(main=[task("找 pkg 的 alpha 回傳什麼", ["pkg 的 alpha 回傳什麼？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "answered", "回傳 self.cfg.offset 加 1", [])], reply="第一次"),
                                         ds("skill", skill="list_dir"), fill(args="pkg")])
                turn(q, fake)
            finally:
                domain_session.DOMAIN_STEPS_MAX = saved
            job = last_job()
            assert job["status"] == "stopped" and len(job["steps"]) == 1, (job["status"], len(job["steps"]))
            assert job["answers"] and job["answers"][0]["text"] == "回傳 self.cfg.offset 加 1", job["answers"]
            assert "照最後一次回報收尾" in job["result"]["note"] and job["result"]["report"].count("回傳 self.cfg.offset 加 1") == 1, job["result"]["note"]
            assert not any("請它照做到的回報一次" in b["why"] for b in job["blocked"]), "回報過的不再請它回報"
            # 交回之後模型沒有回覆（兩次都不是 JSON）：一樣照最後一次回報收尾
            fake = FakeChat(main=[task("找 pkg 的 alpha 回傳什麼", ["pkg 的 alpha 回傳什麼？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]),
                                     ds("report", answers=[(1, "answered", "回傳 self.cfg.offset 加 1", [])], reply="第一次"),
                                     "RAW:不是 JSON", "RAW:還是不是 JSON"])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "failed" and job["answers"][0]["text"] == "回傳 self.cfg.offset 加 1", (job["status"], job["answers"])
            # 使用者原始問題裡就有的常數（項目省略了它）：R1 不問——領域 session 把原始問題傳給 gaps（第 60 輪（續））
            os.makedirs("cfg", exist_ok=True)
            with open("cfg/limits.py", "w", encoding="utf-8") as f:
                f.write("# 速度的上限\nSPEED_CAP_LOW = 0.3\n")
            seen = {}

            def whole(reply):
                def make(msgs):
                    seen["rid"] = out_rid(msgs)       # 搜尋的那一份（不是程式算的彙整）
                    return ds("report", answers=[(1, "answered", "上限送到 SPEED_CAP_LOW", [f"#{seen['rid']}"])], reply=reply)
                return make
            q = "照 cfg/limits.py：SPEED_CAP_LOW 送到哪裡？"
            try:
                fake = FakeChat(main=[task("照 cfg/limits.py 查 SPEED_CAP_LOW 送到哪裡", ["送到哪裡？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"),
                                         st_fill("SPEED_CAP_LOW", "cfg/limits.py"), whole("第一次"), whole("第二次")])
                turn(q, fake)
            finally:
                shutil.rmtree("cfg", ignore_errors=True)
            job = last_job()
            assert job["status"] == "done" and [g["rule"] for g in job.get("gaps") or []] == ["R8"], (job["status"], job.get("gaps"))

        def t_constraint_check():
            # 交辦帶著限制、選了會改狀態的一步：程式先交回一次，列出限制的原話與這一步（框架討論紀錄第 49 輪的（G2））——改成回報就不問使用者、
            # 不執行；再選一次同樣的就照舊停在確認關卡（沒有限制的照舊直接停在確認關卡：t_guard）
            q = "cam_driver 一直起不來，查原因。不要改任何東西。"
            act = task3("查 cam_driver 起不來的原因", ["cam_driver 一直起不來，查原因。"], [], ["不要改任何東西。"])
            fake = FakeChat(main=[act, say("沒有重新啟動。")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("report", answers=[(1, "not_found", "使用者說不要改任何東西，沒有重新啟動", [])], reply="沒有做")])
            events, waiting = turn(q, fake)
            assert not waiting and not agent.domain_pending, "改成回報：不問使用者"
            job = last_job()
            assert not [s for s in job["steps"] if s["skill"] == "docker_ctl"], job["steps"]
            assert job["constraint_asked"] == ["docker_ctl restart cam_driver"], job.get("constraint_asked")
            told = fake.session_msgs(3)[-1]["content"]
            assert "不要改任何東西。" in told and "docker_ctl restart cam_driver" in told, told[:400]
            fake = FakeChat(main=[act, say("沒有重新啟動。")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("report", answers=[(1, "not_found", "使用者沒有同意", [])], reply="沒有做")])
            events, waiting = turn(q, fake)
            assert waiting and agent.domain_pending and agent.domain_pending["kind"] == "guard", "再選一次同樣的：停在確認關卡"
            flows.answer_domain_turn("否", [])
            assert not agent.domain_pending

        def t_args_backticks_domain():
            # 領域 session 的工具表單填「``」（框架討論紀錄第 48 輪）：當成沒有參數照樣執行，不是當成路徑或名稱的關鍵字
            fake = FakeChat(main=[task("看目前目錄有什麼", ["目前目錄有什麼？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="list_dir"), fill(args="``"),
                                     ds("report", answers=[(1, "answered", "有檔案", [])], reply="看完了")])
            turn("目前目錄有什麼？", fake)
            step = last_job()["steps"][0]
            assert step["skill"] == "list_dir" and step["status"] == "PASS" and "找不到" not in step["head"], (step["status"], step["head"])

        def t_ask_items():
            # 問句由程式整句放進項目（框架討論紀錄第 34 輪的 W1b）：一輪還沒有收下的交辦時，最新這一則的問句有一段不在項目，程式把整句照原話放進項目
            # （項目裡是這一句一部分的換成整句、放在原本的位置，沒有就加在最後）；改寫的項目拿掉；一項都沒留下、也沒有問句可放時交回第一項；
            # 第二次以後的交辦照模型挑的項目；放進去的與拿掉的記在 job 與評測的紀錄
            q = "pkg 的 alpha 最近改過。pkg 裡的 alpha 定義在哪、誰呼叫它？它的預設值是多少？"
            act = task3("找 pkg 裡的 alpha", ["alpha 的預設值是什麼？", "alpha 定義在哪"], ["pkg 的 alpha 最近改過。", "pkg 裡的 alpha 定義在哪、誰呼叫它？"])
            fake = FakeChat(main=[act, say("好")], session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn(q, fake)[0])
            assert not outs[0].startswith("[ERROR]"), ("問句由程式放進項目、改寫的拿掉：不交回", outs[0][:300])
            job = last_job()
            whole = ["pkg 裡的 alpha 定義在哪、誰呼叫它？", "它的預設值是多少？"]
            assert (job["items"], job["added"], job["dropped"]) == (whole, whole, ["alpha 的預設值是什麼？"]), job
            assert "1. pkg 裡的 alpha 定義在哪、誰呼叫它？\n2. 它的預設值是多少？\n" in fake.session_msgs(0)[-1]["content"], "領域 session 看到的是整句"
            rec = domain_calls.calls(agent, act, outs[0])[0]
            assert rec["items"] == ["alpha 的預設值是什麼？", "alpha 定義在哪"] and rec["added"] == whole and rec["dropped"] == ["alpha 的預設值是什麼？"], rec
            fake = FakeChat(main=[task("改 alpha 的名稱", ["將 alpha 改名為 beta"]), say("好")], session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn("把 pkg 的 alpha 改名成 beta。", fake)[0])
            assert outs[0].startswith("[ERROR]") and "第 1 項「將 alpha 改名為 beta」不在使用者說過的話裡" in outs[0], ("一項都沒留下：交回", outs[0][:300])
            fake = FakeChat(main=[task("找 alpha 的定義", ["alpha 定義在哪？", "誰呼叫它？"]), task("再找呼叫 alpha 的地方", ["誰呼叫它？"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"])])
            outs = tools_of(turn("alpha 定義在哪？誰呼叫它？", fake)[0])
            assert not outs[1].startswith("[ERROR]") and (last_job()["items"], last_job()["added"]) == (["誰呼叫它？"], []), \
                ("第二次以後的交辦照模型挑的項目", outs[1][:200])

        def t_skill_switch():
            # 選技能的那一步寫了別的領域、技能不在目前的清單（s4 有 10 個次＋情境這樣寫，程式不換時它一直以為換了；設計筆記 2.140）：
            # 照改選的規則換、交新的清單，技能在新的清單裡就接著給表單（同一則）；技能沒有的換了之後說明沒有；技能在目前的清單裡照舊、不換；
            # 改選超過上限照舊擋；沒寫別的領域的擋下說明寫要先改選領域
            found = ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")
            fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]), say("好")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", domains=["repo_analysis"], skill="search_text"),
                                     st_fill("alpha", "pkg"), found])
            turn("pkg 裡的 alpha 定義在哪個檔案的第幾行？", fake)
            job = last_job()
            assert [p["domains"] for p in job["picks"]] == [["robotics_infra"], ["repo_analysis"]], job["picks"]
            assert job["picks"][1].get("via") == "skill" and job["picks"][1].get("skill") == "search_text", job["picks"][1]
            assert [s["skill"] for s in job["steps"]] == ["search_text"] and job["status"] == "done", (job["steps"], job["status"])
            shown = fake.session_msgs(2)[-1]["content"]
            assert "照改選領域處理" in shown and "【技能清單】" in shown and "【參數表單】search_text（有骨架的技能）" in shown, shown[:600]
            assert shown.index("【技能清單】") < shown.index("【參數表單】"), "清單在前、表單接在後面"
            assert not [b for b in job["blocked"] if "技能清單裡沒有" in b["why"]], job["blocked"]

            fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]), say("好")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", domains=["repo_analysis"], skill="station_lookup"),
                                     ds("skill", skill="search_text"), st_fill("alpha", "pkg"), found])
            turn("pkg 裡的 alpha 定義在哪個檔案的第幾行？", fake)
            job = last_job()
            shown = fake.session_msgs(2)[-1]["content"]
            assert "照改選領域處理" in shown and "技能清單裡沒有「station_lookup」" in shown and "【技能清單】" in shown, shown[:400]
            assert "【參數表單】" not in shown, "技能沒有：只換領域、不給表單"
            assert [p["domains"] for p in job["picks"]] == [["robotics_infra"], ["repo_analysis"]] and [s["skill"] for s in job["steps"]] == ["search_text"], \
                (job["picks"], job["steps"])

            fake = FakeChat(main=[task("在 pkg 找 mod.py", ["mod.py 在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", domains=["robotics_infra"], skill="find_file"),
                                     fill(args="mod.py ."), ds("report", answers=[(1, "not_found", "（測試）沒有查", [])], reply="查不到")])
            turn("mod.py 在哪？", fake)
            job = last_job()
            assert [p["domains"] for p in job["picks"]] == [["repo_analysis"]] and [s["skill"] for s in job["steps"]] == ["find_file"], \
                ("技能在目前的清單裡：照舊執行、不換領域", job["picks"], job["steps"])

            fake = FakeChat(main=[task("找 alpha", ["找 alpha"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("domains", domains=["repo_analysis"]),
                                     ds("domains", domains=["repo_analysis"]), ds("skill", domains=["robotics_infra"], skill="docker_containers")])
            turn("找 alpha", fake)
            job = last_job()
            assert "重選領域超過上限" in [b["why"] for b in job["blocked"]] and len(job["picks"]) == 3 and not job["steps"], \
                ("選技能時改選也算一次改選、上限照舊", job["blocked"], job["picks"])

            fake = FakeChat(main=[task("找 alpha", ["找 alpha"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", domains=["repo_analysis"], skill="station_lookup")])
            turn("找 alpha", fake)
            shown = fake.session_msgs(2)[-1]["content"]
            assert "技能清單裡沒有「station_lookup」" in shown and "先改選領域（state 寫 domains）" in shown, shown[:300]

        def t_pick_by_items():
            # 選領域照使用者的原話、一項一項對照（設計筆記 2.143：s5 有 2 次照主 session 轉述的子目標「分析數據」選了數據分析、
            # 2 次問電量和在哪一站只選了 ROS 2）：system prompt 的選領域規則與第一則都寫明
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            system = sess._system()
            first = sess._first({"goal": "g", "items": ["項目一", "項目二"], "question": "原話", "previous": [], "context": None})
            for text in (system, first):
                assert "一項一項對照" in text and "每一項用到的領域都選上" in text and "「不包含」" in text, text[-600:]
            assert "照使用者的原話選（【子目標】是主 session 的轉述）" in system and "照【使用者的原始問題】選" in first, first[-300:]
            # 選錯了可以改選、最多幾次也寫出來：程式只擋超過上限，「可以改選」要靠這一句（s12 拿掉之後，第一輪沒選到調度的 5 次都沒有改選、
            # ros_moving 1／6，s9＋s11 6／6；設計筆記 2.152）
            assert "第一輪一定是這個" in system and f"最多再選 {domain_session.DOMAIN_RESELECT_MAX} 次" in system, system[:900]

        def t_skill_files():
            # 自己帶腳本的技能檔（標準框架第 2 步，框架討論紀錄第一百二十一次之二）：規格在哪裡只有 skill_spec 找——先 tools/，再領域資料夾裡 frontmatter 寫
            # type: Skill、〈語法〉有自己的腳本的那一份；複合技能（沒有自己的腳本）、手冊、知識拓樸、技能清單、名字不對的都不算；同名時 tools/ 先
            from agent_core.execution import skill_spec
            tools_dir = agent.tools_dir
            assert skill_spec.spec_path(tools_dir, "view_file") == os.path.join(tmp, "skills_system", "repo_analysis", "view_file.md")
            assert skill_spec.spec_path(tools_dir, "find_file") == os.path.join(tools_dir, "find_file.md"), "tools/ 的照舊"
            assert all(skill_spec.spec_path(tools_dir, n) is None for n in ("py_usage", "HANDBOOK", "MAP", "SKILLS", "../tools/find_file", "", None)), \
                "複合技能、手冊、名字不對的不算"
            files = skill_spec.spec_files(tools_dir)
            assert {"search_text", "view_file", "code_ast_reader", "code_defs"} <= set(files) and "py_usage" not in files, sorted(files)
            # 別的章節提到腳本的複合技能不算（只看〈語法〉）
            fake_spec = os.path.join(tmp, "skills_system", "repo_analysis", "zz_mention.md")
            with open(fake_spec, "w", encoding="utf-8") as f:
                f.write("---\ntype: Skill\ntitle: x\n---\n\n# 策略與 SOP\n照 `EXECUTE: scripts/grep_cmd.py` 的結果。\n")
            dup = os.path.join(tmp, "skills_system", "repo_analysis", "find_file.md")
            shutil.copy2(skill_spec.spec_path(tools_dir, "view_file"), dup)
            try:
                assert skill_spec.spec_path(tools_dir, "zz_mention") is None and "zz_mention" not in skill_spec.spec_files(tools_dir), "〈語法〉沒有腳本"
                assert skill_spec.spec_path(tools_dir, "find_file") == os.path.join(tools_dir, "find_file.md") \
                    and skill_spec.spec_files(tools_dir)["find_file"] == os.path.join(tools_dir, "find_file.md"), "同名時 tools/ 先"
            finally:
                os.remove(fake_spec)
                os.remove(dup)
            # 換成技能檔的：是領域的工具（主 session 看不到；骨架的節點與 sub_skills 用得到），也是有骨架的技能；領域 session 的清單只列一行、
            # 挑了才給表單（標準框架「清單一行，挑了才給參數表」；第一百二十一次之三：列成整項時「什麼時候用」跟組合技能的用途重疊，AI 挑錯）
            reg = agent.domain_registry()
            d = reg["domains"]["repo_analysis"]
            for n in ("search_text", "view_file", "code_ast_reader", "code_defs"):
                assert n in d["tools"] and n in d["skills"] and d["catalog"][n] and n in reg["hidden"], n
            listing = domain_session.DomainSession(agent, reg)._skills_text({"domains": ["repo_analysis"]})
            assert listing.count("- view_file：") == 1 and "`view_file " not in listing and "- [view_file](" not in listing, listing[:2000]
            singles = listing.split("一步就做完的技能", 1)[-1]
            for n in ("search_text", "view_file", "code_ast_reader", "code_defs"):
                rest = listing.split(f"- {n}：", 1)[1].split("\n")
                assert f"- {n}：" in singles and not rest[1].startswith("  "), ("技能檔只列一行（不附什麼時候用與參數）", n, rest[:3])
            py = listing.split("- py_usage：", 1)[1].split("\n")
            assert py[1].startswith("  什麼時候用：") and "  參數：" in py[:4], ("組合技能照舊附什麼時候用與參數表", py[:4])
            # 看檔案讀多少由程式決定（第一百二十一次之三）：表單只問哪個檔案、從哪裡看；骨架不傳讀幾行、前後幾行
            vf = d["skills"]["view_file"]
            assert [p["name"] for p in vf["parameters"]] == ["path", "from", "around", "tail"], [p["name"] for p in vf["parameters"]]
            assert "--lines" not in json.dumps(vf["skeleton"]) and "--context" not in json.dumps(vf["skeleton"]), vf["skeleton"]
            assert not any(f"- [{n}](" in agent.skills_index_text() for n in ("search_text", "view_file", "code_ast_reader", "code_defs")), \
                "主 session 的索引照舊不列（連結指到領域資料夾也認得）"

        def t_same_context():
            # 「一模一樣」連同執行時的狀態比（設計筆記 2.140：以前只比技能與參數，換了容器同樣的指令被擋、交回別的容器的結果）：
            # 目標容器換了照樣執行、狀態一樣的照舊擋
            saved = agent.target_container

            def moved(messages):
                agent.target_container = "box_b"            # 跟 docker_open 換了目標容器一樣
                return ds("skill", skill="search_text")
            fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), st_fill("alpha", "pkg"),
                                     moved, st_fill("alpha", "pkg"), ds("skill", skill="search_text"), st_fill("alpha", "pkg"),
                                     ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")])
            try:
                turn("pkg 裡的 alpha 定義在哪個檔案的第幾行？", fake)
            finally:
                agent.target_container = saved
            job = last_job()
            assert [s["skill"] for s in job["steps"]] == ["search_text", "search_text"], [s["skill"] for s in job["steps"]]
            assert job["steps"][0]["ctx"] != job["steps"][1]["ctx"] and job["steps"][1]["ctx"][2] == "box_b", [s["ctx"] for s in job["steps"]]
            assert [b["why"] for b in job["blocked"] if "一樣" in b["why"]] == ["跟第 2 步一樣，沒有執行"], job["blocked"]

        for name, fn in [("主 session：交辦一節、索引、回覆的 schema 與解析", t_prompt_schema),
                         ("技能清單：每個領域的工具與共用的工具在技能索引都有一行說明（沒有的只列名稱，領域 session 不知道它做什麼）；"
                          "多模態的清單有 image_zoom 的說明與〈做法〉", t_index_lines),
                         ("現在做不到的（〈再確認〉）：領域文件開頭那一行，選了那個領域才放在技能清單最上面，領域清單與主 session 看不到、沒寫的不變；"
                          "回報寫「現在做不到」的照它寫，不加「查不到」", t_domain_limits),
                         ("參數表的新種類：從清單挑（清單從資料拿）、數字、存檔編號、AI 寫的指令，與沒提到時用現在的；核對、補值、參數說明、表單、「/」的讀法", t_param_types),
                         ("調度系統的 5 支技能是技能檔：清單一行、挑了才給表單；〈做法〉拆回手冊（挑到才放）與讀法檔（查法的說明在表單上）；表單核對、代進骨架", t_dispatch_skill_files),
                         ("通用的手冊：只有「自己查」的節時不叫 AI 挑節、提示（好幾行）放在〈做法〉的位置；混著固定做法的 AI 挑到才放；提示只寫在自己查的節", t_handbook_open),
                         ("回覆的欄位順序（主 session 的 action 最後；領域 session 照說明的順序）", t_reply_order), ("擋領域的工具與有骨架的技能；一個工具一個主人（調度系統只讀調度系統），主 session 自己做關著時它的工具也擋", t_gate),
                         ("主 session 把領域的名稱當技能：說明要交辦；看到的字不寫識別名稱", t_domain_named),
                         ("交辦的核對", t_task_checks), ("交辦的每一項是使用者的原話（核對、帶到領域 session、追問時用之前的訊息）", t_quote),
                         ("做到一半才想交辦、寫成了技能（task、交辦）：照它的意思交辦，沒寫的項目由程式照原話分；沒寫要做什麼的說清楚怎麼寫", t_task_as_command),
                         ("領域 session 用技能檔（search_text，標準框架第 2 步）：選領域、技能清單（技能檔只列一行；工具照舊附 args 的寫法）、參數表單、結果、回報、主 session 照項目回答；領域 session 接自己的動態區（目標容器、ROS 2 Workspace），不接主 session 的先前的東西的目錄", t_tool_flow),
                         ("評測的紀錄（domain_calls）：技能檔那一步與骨架跑的腳本各一筆、工具一筆", t_tool_records),
                         ("自己帶腳本的技能檔（標準框架第 2 步）：規格只由 skill_spec 找（tools/ 先、再領域資料夾；只看〈語法〉；複合技能、手冊不算）；"
                          "是領域的工具也是有骨架的技能（清單只列一行、挑了才給表單；看檔案讀多少由程式決定），主 session 的索引照舊不列", t_skill_files),
                         ("有骨架的技能：合約、執行、一模一樣的不執行", t_composite),
                         ("路徑的一段混了說明的字或萬用字元：只留原文裡的名稱、結果裡寫明", t_path_names),
                         ("參數表單：抄到程式的標題照樣核對、重填還是沒過回到選技能", t_form),
                         ("參數表單：值對得上原文的不擋（值本身在原文裡、大小寫、預設值、工作目錄的絕對路徑）、編的與翻譯的照舊交回、"
                          "預設值配寫著別的名稱的 quote 交回", t_grounded),
                         ("參數表單：原文沒有的搜尋字，要搜的範圍裡有才收（出處寫範圍）、範圍裡沒有的與自己選的檔名寫法照舊交回", t_scope),
                         ("參數表單：要讀的那一份只寫了上層、或上層與名稱寫在同一段，照原文的「<a> 的 <b>」找到剛好一份才換（找不到、好幾份照舊）", t_doc_of),
                         ("參數表單：要讀的那一份與它的行號在工作目錄裡找得到就不照原文核對（出處寫 disk）；最後幾行、要搜的範圍、找不到的、"
                          "工作目錄外與工作目錄本身照舊照原文核對", t_on_disk),
                         ("工具的參數表單：args 寫成 JSON、照抄佔位符、填「[]」的交回重填；說明不出現 \"\"、照抄的「args:」拿掉、api_query 每一行最多一個可以不寫的位置", t_form_tool),
                         ("照抄的寫法程式清掉：包住整段的引號（〈語法〉本來就加雙引號的不拆）、工具名稱後面的「()」、結尾不成對的引號與逗號", t_args_copied),
                         ("模型的服務因為一直重複同一段中止：重試的提醒寫明原因（工具的表單：不用參數時留空）；表單兩次都沒填成回到選技能", t_repeat_abort),
                         ("有骨架的技能的彙整：程式照收據算的數量存成 #編號、總數照它寫就過核對", t_totals),
                         ("出處寫有骨架的技能的彙整：核對連同同一步的其他結果（名稱在節點的結果裡不交回、都沒有的照舊交回、不是彙整的 #編號只看那一份）", t_totals_sources),
                         ("回退換技能", t_composite_switch),
                         ("路徑有好幾個交回決定、0 筆照實交回", t_composite_need_and_empty),
                         ("參數錯不交給修正的模型：錯誤原文照實交回領域 session（第一百二十四次之六）", t_composite_no_fix), ("狀態與上限", t_states_limits),
                         ("技能或輪數用到上限、還沒回報過：交回一次請它照做到的回報（這一輪只能回報）、回報照舊核對、帶回主 session；"
                          "沒過核對的標出來不再交回；回覆不是 JSON 照做到的收尾", t_cap_report),
                         ("模型的硬限制（e4b）：好幾個檔案裡的數量在這一回合第一次動手（主 session 的工具或交辦）之前先問使用者"
                          "（否＝那個動作與之後的工具、交辦都不執行、照實說；是＝執行那個動作、同一回合不再問；Web 同意執行之後的工具也問）、"
                          "用完技能的上限改成做不完（不請它回報、同一回合不再交辦）、26b 照舊、評測另記 limit_asks", t_model_limits),
                         ("領域的工具回連不到正在跑的系統：那個領域這一次交辦拿掉、交回重選、再選擋下、schema 不列、程式要的重選不算上限；別的錯誤照舊", t_domain_unreachable),
                         ("ROS 節點的參數與預設值：node_params 列出 C++ 與 Python 節點宣告參數的那幾行", t_node_params), ("確認關卡", t_guard), ("骨架裡會改東西的一步：停在確認關卡、轉問人；同意從那一步接著跑（前面的不重跑），拒絕的那一步記成沒有成功", t_composite_guard), ("確認關卡寫出之前做過同樣的動作（領域 session 的說明與交回主模型的文字）", t_guard_previous_domain), ("使用者這一句話裡拒絕過的技能：換參數再選不再問、記成拒絕；查詢照常執行；同一回合再交辦也不問；下一句話照常問", t_denied_again), ("派工單的參數解析就錯時確認關卡不問（腳本自己會拒絕）", t_guard_parse_error), ("長的結果照舊提煉", t_long_output), ("再交辦帶著上一次的經過", t_previous),
                         ("主 session 依報告回答的核對", t_main_check), ("依報告回答漏了報告的編號與數字：交回修一次", t_kept),
                         ("回答的文字寫了存檔的 #編號：交回修一次（回報與主 session 的回答；使用者自己寫了的、查不到的原因不擋）", t_archive_id),
                         ("要建議的項目：別的項目查到了，回報與主 session 的回答都不收「查不到」、交回一次；都查不到、問程式怎麼處理（事實）的照收；"
                          "答到時不要求出處（寫了的照樣核對寫法）", t_advice),
                         ("沒有交辦直接回答：使用者列了編號的項目時核對每一項都答了，漏了交回一次、交回過照收；縮排的編號、沒有編號的問題不核對", t_direct_items),
                         ("排查手冊：一份人看得懂的 .md（查法表與建議表）、通用的骨架照表查（對上事件、推來的那一刻之前的行、後面的列用前面記下的值、條件沒對上不查）、"
                          "建議有條件的對上了＝查到原因；寫錯指出哪一節哪一列；事件的欄位值有全形冒號照整行認；技能書裡的手冊每一節都讀得懂", t_playbook),
                         ("建議表的四欄：種類是做、查（固定）、查（開放），怎麼做照種類讀（查哪裡的寫法；範圍、查到、最多幾步、技能；動手前、步驟、做完核對）、"
                          "值照記下的填好；給人的建議與查到原因只看做；選項照順序編號（S1…）；舊的兩欄讀成做、結果不變；寫錯指出哪一列", t_playbook_options),
                         ("資料地圖：一種東西一節、寫錯指出哪一節；同一次、變更與設定（指定的那幾行、影響）的寫法", t_datamap),
                         ("技能書裡的資料地圖每一節都讀得懂、關係連到有的節、清單是資源監控快照有的", t_datamap_real),
                         ("知識拓樸與手冊照調度系統的事件字典：地圖與手冊寫的代碼都在字典、都使用中，手冊篩的欄位每一種代碼都有、記下的至少一種有，"
                          "地圖同一次的欄位有好幾種事件帶著；流程卡的代碼在字典、每一步連得到對象或重複那一節、有一步同時帶著兩個、"
                          "名字與計畫的欄位那一種事件有、一輪叫得出名字；字典沒有的、已移除的代碼與事件沒有的欄位、連不到的步驟會擋", t_dictionary_real),
                         ("流程卡（假的第二個系統）：跟著對象、一樣東西一輪；後面的步驟往前走、到過的又出現退回並記一次、沒到過的晚到只補時間；"
                          "不是步驟的 WARN 記成出事（帶著等級）；名字那一格不算；別的對象不算；走到最後一步或結束的紀錄就停（帶著那一筆的欄位）；"
                          "計畫照卡寫的那一格（字、清單、空的）；寫錯指出哪一節哪一步（名字、計畫看不懂、一輪沒有重複）；"
                          "對象、重複、一輪在地圖沒有欄位連到它時指出；同一個地方新的一個（還沒走完的那一輪）算同一輪重來；卡寫的一輪的結束（例：略過）"
                          "結束那一輪、進度寫那個說法、不算做完（待辦 #178）；卡寫的暫停：進度寫暫停與說法、開始了沒寫沒有車在做、還要多久寫等人處置，"
                          "再到任何一步、一輪照卡結束、整個結束就接著走（待辦 #189）", t_flowcards),
                         ("讀服務的事件資料庫（假的第二個系統）：照讀法組查詢（名稱加引號、值當參數、每次都帶時間範圍與筆數上限），讀到的換成標準的七欄；"
                          "讀滿了接著讀、問到不滿才停；帶著某個值的第一筆；編號不大於某一號的最後一筆（照主鍵找一筆、不帶時間範圍）；某幾種代碼往前看的範圍裡全部（新的在前、讀滿了接著往前讀，沒有代碼不查）；照時間再照編號排；"
                          "連線設定檔的名稱可以用環境變數換；寫錯的讀法指出哪裡；技能書的讀法檔讀得懂", t_eventdb),
                         ("位置（假的第二個系統：倉庫，欄位名、編號、路段的寫法都不一樣）：照讀法與字典寫出一樣格式的句子——停在、到了、在路上、"
                          "停在路段上（未確認）、定位不到、沒有位置、離線；值照字典說、數字帶單位、指到點的寫點；只說讀法檔說的區域、區域裡幾台；"
                          "附近的區域只在停著時量、超過距離不說；手上的工作與就在要去的那一點；拓樸沒有的、字典沒有的照實寫並列出來；"
                          "追蹤用的簡短位置（點只寫名字）與點的名字；寫錯的讀法指出哪裡（要寫 state.age，可以空）；技能書的讀法檔讀得懂", t_places),
                         ("狀態記憶（假的第二個系統）：還沒讀到、讀不到、太舊、即時狀態沒有這一台都照實說，不拿舊的當現在（讀不到時舊的照樣變舊）；"
                          "資料的時間是讀到的時間減掉資料多舊（沒有這一欄、值不對當成剛讀的）；位置那一段照簡短的位置、離線照寫", t_livestate),
                         ("追蹤（假的第二個系統：倉庫的訂單與推車）：「/track」後面那一段（引號去掉）照名字、編號開頭、名字裡有對，好幾個列出來"
                          "（還沒結束的只有一個就是它）、對不到交回；只留帶著這一張或它的貨品的紀錄；進度照卡寫（做完的一輪收成一格、退回幾次、"
                          "等了多久、走完一輪寫下一步、車在哪），變了才寫新的一則；出事、完成、結束各說一次；狀態記憶太舊照實說；"
                          "重新開從存檔接著讀、送過的不再送；沒有在追不讀網頁、不留狀態記憶；之後又收、出了 300 張照樣對得到", t_tracking),
                         ("一句話一份（〈成長〉）：交辦的句子把領域 session 的那一筆與技能串在同一行；查不到、沒過核對、沒做完的標出來、整包過程留下來", t_case_flags),
                         ("領域 session 看得到現在在背景追的（待辦 #112）：選的領域有在背景跑的技能、網頁登記了背景時，動態區多在追的與在等的提醒（通知不附）；沒在追的照實寫；選領域之前、別的領域、CLI 不附；整個走一次：設提醒之後回覆下面程式補還沒按的那一句（#111）", t_background_tail),
                         ("人問一台車在哪、一張訂單走到哪（假的第二個系統）：車照位置那一句（手上、保留給的那一張寫名字；沒有工作不讀事件、讀不到寫編號附一句；大小寫不同只有一台的也算）；訂單照追蹤同一秒那一行、通知不接車在哪（做完、結束的那一行也不接）、最多幾則；開頭寫資料是幾點的、太舊照實說；好幾張列出來、對不到列車與最近的；沒寫、網頁讀不到、事件資料庫讀不到照原因說", t_status),
                         ("追蹤時事件資料庫重建或還原過（假的第二個系統）：在追的每一張各說一次、之後的步驟與完成照樣說、進度跟沒有重建的一樣；"
                          "新的資料庫還沒有紀錄時不說、已經長過讀到的那一號也看得出來；還原成舊的備份同一筆不再留；很久沒有新紀錄、斷線重連、"
                          "前面的清掉了不說；重新開照存檔接著讀、不回資料庫重讀；重建之後才重新開也說一次；存檔多記這一張自己的紀錄；讀不到事件資料庫時車的位置與進度照樣寫", t_tracking_rebuild),
                         ("定期檢查（假的第二個系統：倉庫自己的讀法檔、查法、checks 一節）：第一次讀只記下來；新的、解除的一次讀一則（state 欄位＋多久前；解除的寫列了多久）、skip 的不說；"
                          "讀不到、算不出來不當成解除；開關關著照樣比、不出，打開時說一次幾件、不補發；重新開接著比、關著停下開著開始說一次；checks 一節寫錯指出來；清單上說到的東西；"
                          "名字照 check_add 一節寫了名字的那一種東西的名單（還沒學過的讀一次、學過的不再讀；名單上沒有的寫原樣、不再讀；讀不到名單寫原樣、下一次再讀）；"
                          "Service 接上開關、check_state、check_now、出錯照實記", t_checks),
                         ("定期檢查你加的（假的第二個系統：倉庫的推車、訂單，自己的 check_add 一節）：寫錯指出來；按鈕照讀法檔與現在的名單；核對（種類、東西、欄位、低於、秒數、分鐘、名單、讀不到名單、名字重複）；"
                          "程式取的名字與那一句；低於多少（第一次看已經低於也說、變成低於與不低於了才說、代碼的值不算）、變了才說（寫哪幾欄怎麼變）；太久沒動（同一步一次、它或相關的推車在清單上先不說、"
                          "做完的不再看）；存檔、重新開不重說、關掉不看、移除、內建的不能移除、改了重新開始；Service 的 check_change", t_checks_mine),
                         ("用說的設定期檢查與記了某一種事件（假的第二個系統，check_add 寫了 events）：句子裡的數字程式取（第幾不算、名字先拿掉、單位）；events 寫錯指出來；"
                          "記了某一種事件的按鈕、核對、名字與那一句；看一次（第一次之前的不算、等級對又說到它、頓號分開、學過的名字、最多幾筆、重建接著讀、讀不到下一次接著讀、附上那一句、重新開不重說）；"
                          "asks（哪一個只照名單上的名字、只有數字的不算、沒對到是全部、數字與單位、要數字的照樣列、讀不到的幾種寫成一段）；一個入口：程式對到一個條件不叫 AI、按了才加（跟用點的同一份、多存那一句）、"
                          "對不上不加、沒說哪一個列每一個、還少數字照實問、已經有照實說、都沒對到照實說盯不了並列可以盯的、時機與條件一起列（挑到條件、列了可以盯的不附時機的提示）、整個走完照舊、打字回對／不對、還沒按補的那一句", t_checks_said),
                         ("某一欄變成某個值才說（假的第二個系統：倉庫的推車，check_add 寫了 becomes；待辦 #205）：寫錯指出來；按鈕（值照 codes、括號裡的說明不放、是非題是欄位的名字）；"
                          "核對（要挑值、值要是讀法檔的、只有 becomes 的欄位、不配低於、false 照 api_query 的寫法存）；名字與那一句；變成、不是了各說一次、第一次看就是也說、讀不到不當成不是、"
                          "畫不出來的不算是、不在清單上說沒有了；最後一次與「現在」；盯不了列可以盯的；用說的：說到值的說法程式自己挑（開頭一段也算）、說法不一樣交給 AI（列每一個值）、"
                          "數字沒用上不自己挑、按「對」存的跟用點的一樣", t_checks_becomes),
                         ("提醒（假的第二個系統：卡寫「提醒：揀貨、裝箱」）：還沒到的時機照卡、計畫與拓樸列（照會發生的順序、在等的與到了的不再列、"
                          "網頁最多列幾個、卡上沒寫不列）；點了等，第一次出現時跟進度同一次讀說一次（字照實際的那一站）；點的時候已經到了直接說幾點到；"
                          "不是時機的照實說；取消的、停止追蹤的不說；結束了還沒到的說一次沒等到、寫停在哪；先說到了的再說完成；重新開接著等、不重說；"
                          "不重複的步驟一個時機", t_reminders),
                         ("用說的設提醒（假的第二個系統，照它自己的卡）：「/remind …」後面照抄；程式只認按鈕上的字（空白不算、數字前後不接數字），剩一個不叫 AI；說的是整個走完（卡的「整個的說法」）的照實說本來就會通知、不設；"
                          "剩好幾個或一個都不剩才叫 AI 從程式列的挑（只給剩下的、寫名字；格式只允許編號或沒有；回的不能用當成沒有）；給人看一次、按了才等"
                          "（原話照那一筆存的）；已經到了直接說；叫了 AI 的都給照卡的通用說法；兩包時加名字；每一句存一筆；到了、沒等到附原話；"
                          "重新開接著等；打字回「對嗎？」（第一關）：對＝跟按對一樣、不對＝不設記下來、回過的照實說、沒挑到或已經到了不問", t_remind_ask),
                         ("追蹤放進網頁（假的第二個系統，照讀法檔的 track 一節建）：/track 對到好幾張列按鈕（程式寫的字、最多幾顆）、點了開始；"
                          "網頁讀的那一則跟存檔只差等了幾秒、通知照存檔；AI 回答到一半時照樣讀得到、進度照樣變；對不到照實說；「追蹤 …」整句交給 AI；"
                          "「/track」「/remind」不叫 AI、你打的那一句與結果寫進主對話的紀錄，進度與通知在主對話只有目錄（幾行）；「/tracking」照實說、列名字接近的；"
                          "重新開接著追、送過的不再送；停了不讀不寫、重新開不接；網頁每 1 秒讀、通知只顯示一次；"
                          "提醒的路由（列的時機、設、取消、不是時機的照實說；到了的通知寫進存檔）；"
                          "無頭的 Chrome 真的開網頁（沒有 Chrome 略過）：一包一則照讀到的更新、看圖的按鈕留著、右側放大縮小、一般的對話照樣通、按鈕、點了開始、停止、重新整理不重複、對不到照實說；"
                          "「提醒我」列時機、點了一行在等、按「不用了」取消的不說、到了另外一則與打勾、重新整理與重新啟動不重複", t_tracking_web),
                         ("領域手冊「人問的事」（假的第二個系統：倉庫）：跟排查手冊寫在同一本、各讀各的；寫錯指出哪一節；認得的字要說到這個領域的東西才算；目錄只列跟這一句的名字有關的節；"
                          "照挑的排要做什麼——好幾個名字各做一次、名單上沒有的照人說的填（拿整句話的節不填）、沒說是哪一個、兩項一樣的只做一次；拿整句話的節不對寫的東西、同一項別的寫的不是東西的不算；真的那一本沒有寫錯的", t_handbook_asks),
                         ("照手冊「人問的事」做（假的第二個系統）：AI 挑一節 → 程式照做 → AI 一兩句 → 程式核對、附原文；叫 AI 兩次；數字不在結果裡的交回一次、還是不對只給原文；做不到的不查；"
                          "沒做成的程式先說；手冊沒有的照原來的迴圈做、AI 看到的字一模一樣；手冊寫錯時不用", t_handbook_book),
                         ("這一筆之前改了什麼：從問的那一筆出發，地圖「影響」寫著它的節那一筆之前的最後幾筆（每一種代碼、每一段字各讀；整頁存檔只列改了的、沒有前一次列那個程式的參數；"
                          "出處是事件的編號）、沒有紀錄的節寫一行；已知裡有的不再列；那一筆之後的不算；沒有地圖、不歸任何一節管是空的", t_datamap_changes),
                         ("照一個查（固定）的選項查：問的那一筆之前的最後 N 筆、已經在已知裡的不重複（寫明幾行）、都沒有寫查過、沒有；要看車自己的 log 的照實寫請值班的人看", t_playbook_look),
                         ("手冊的結束（選填、寫法同適用、寫錯指出結束那一行）；對象欄位是查法寫成 {欄位} 的那幾個；技能書的手冊讀得懂；結束的代碼沒有對象的欄位會擋", t_playbook_ends),
                         ("人問一個對象出了什麼事（照 S1 的樣子，直接照事件資料庫的紀錄查）：手冊管的事件幾筆（別台的不算）、每一次多久結束（還沒結束的照實寫）、照手冊查最新的那一筆、這一筆之前改了什麼（出處是事件的編號）、"
                          "車自己的 log 照實寫請值班的人看、固定查法全部先查（已在已知裡的不重複）、之後的紀錄、原因照手冊寫；讀了什麼（照手冊讀的都是那一筆之前）；存檔只有 job.json", t_asked),
                         ("問轉推的錯誤：對象找不到時 [ERROR] 附下一步、列出現過的值（截了就說）；沒有手冊管的事件時 [PASS] 照實說、列最後幾筆；都不存檔", t_asked_errors),
                         ("問轉推（假的第二個系統：倉庫的訂單）：對象、結束、原因、固定查法、推來之前改了什麼都照它的手冊與地圖", t_asked_generic),
                         ("照條件讀事件資料庫（技能 event_log 與排查手冊共用，假的第二個系統）：代碼、對象（給了欄位只看那幾個、沒給看每一個；「,」連起來的其中一個也算）、欄位=值、原文含字（照字面）、"
                          "那一筆之前；最後幾筆照時間從新的往前讀、讀滿了接著讀，往後讀照編號；一筆一行的寫法與出處；欄位出現過的值；值都當參數帶；假的事件資料庫跟真的一樣挑", t_eventdb_select),
                         ("時間的兩種寫法：工具讀到的行寫秒數、AI 照已知寫時:分:秒，核對把秒數換算之後一起比", t_cite_clock),
                         ("看得到的行都可以引用：搜尋的前後幾行（收據沒記）的原文出現在讀過的結果裡就算看過；寫的事實不在那一行、只有一行寫著的程式補進出處", t_cite_seen),
                         ("引用錯行時程式補上：照原文寫的事實只有一行寫著，程式把那一行補進出處、不交回，回覆標出來、job 記下；好幾行的照舊交回", t_cite_fix),
                         ("每一句都要有歸屬：「。」結尾的句子漏了，一輪的第一次交辦交回一次、補上就過、交回過照收、之後的交辦不核對（「?」在字中間的不算句尾；問句由程式放進項目）", t_cover),
                         ("交辦帶前文：附上一句與當時的回覆、算可以抄的原文、錨點帶使用者前面的話；第一句沒有前文", t_context),
                         ("交辦帶前文：長的存檔並照錨點提煉", t_context_long),
                         ("cpp_symbol 分開宣告與定義：有本體的定義那一份列 .cpp 的成員函式與標頭檔的類別、不列 ; 結尾的宣告，搜尋那一份照舊", t_cpp_defs),
                         ("交辦的核對看每一句與「、」接的每一段：「。」結尾的句子也算、只抄一段不算（問句由程式整句放進項目、「。」結尾的交回並列出缺的那幾段）、整句抄了就過", t_cover_parts),
                         ("出處把原文的行號寫成 #N：收據裡有某個檔案的第 N 行時交回的說明寫明檔案與存檔，對不到的照舊", t_ref_line),
                         ("出處寫成 #N 加行號、只寫行號：照收據對到 檔案:行號、附原文（#N 的行號是檔案的或存檔原文的，兩種讀到不同的行照回答的字選、一樣多不認）；"
                          "在一份文件裡搜的結果只寫 #N 時交回一次問是哪一行", t_archive_lines),
                         ("沒有檔案的結果（查 API 拿到的、看另一份存檔的）裡的行當出處：#N: 那一行的內容找唯一的一行；#N: 行號的三種數法跟同一項回答的出處一起選、"
                          "一樣多不認；換成 #N 原文第 k 行，核對、報告的原文都讀得到", t_result_rows),
                         ("交辦時分清楚問題、限制與背景：各放進自己的欄、沒有歸屬的交回、問句只放進背景的由程式放進項目、背景與限制只記在 job（第一則訊息與提煉的錨點不放）、評測的紀錄", t_task_context),
                         ("背景與限制不是使用者的原話的由程式拿掉、不交回：交辦照收、job 只記原話的、拿掉的記在 job 與評測的紀錄、改寫的那一段照樣算沒放進", t_context_dropped),
                         ("工具表單填「``」當成沒有參數照樣執行", t_args_backticks_domain),
                         ("交辦帶著限制、選了會改狀態的一步：先交回一次列出限制的原話；改成回報就不問使用者，再選一次同樣的就停在確認關卡", t_constraint_check),
                         ("交辦帶著限制：回報之前先交回一次、列出限制的原話；再回報就收", t_report_constraints),
                         ("第一次回報裡還沒查清楚的地方由程式寫成問句、照項目分組交回一次（常數、屬性鏈、查不到的那一段、引用的那一行；"
                          "呼叫的屬性鏈不問、存起傳進來的參數問是誰傳的）；寫了值的、只是提到程式檔的行（規格書的列、存檔開頭的資料）、使用者問題裡就有的名稱、項目提到卻沒查過的名稱（第 62 輪拿掉）、答完整的不問；"
                          "交回之後的下一次回報再看一次、只問新的（最多兩次）；"
                          "交回之後用到上限或沒有回覆時照最後一次回報收尾", t_gap_questions),
                         ("原話的核對把全形與半形當成一樣：只差全形與半形、空白的照收、存使用者原本的寫法；「、」寫成「,」照舊拿掉", t_quote_width),
                         ("問句由程式整句放進項目：只抄一段或只放進背景的換成整句、改寫的項目拿掉、一項都沒留下時交回、第二次以後的交辦不放、記在 job 與評測的紀錄", t_ask_items),
                         ("回報的出處是這一回合之前存的即時狀態：交回一次、說明附什麼時候查的；讀回的結果開頭寫事實", t_stale_refs),
                         ("一句話說到兩個地方的東西：回答說到另一邊的東西、出處卻都是查名字那一邊的 → 交回一次；其他的不管", t_other_source),
                         ("選技能時寫了別的領域、技能不在目前的清單：照改選的規則換、交新的清單，技能在新的清單裡接著給表單；技能沒有的說明沒有；技能在目前的清單裡照舊不換；上限照舊；沒寫別的領域的擋下說明寫要先改選領域", t_skill_switch),
                         ("「一模一樣」連同執行時的狀態（目標容器等）：狀態變了照樣執行、一樣的照舊擋", t_same_context),
                         ("選領域照使用者的原話、要回答的項目一項一項對照領域的說明與「不包含」，用到的都選上（system prompt 與第一則）", t_pick_by_items)]:
            check(name, fn)
    finally:
        os.chdir(cwd)
        shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(1 for _, passed, _ in results if passed)
    print(f"\n交辦與領域 session 的自我測試：{ok}/{len(results)} 通過")
    for name, passed, tb in results:
        if not passed:
            print(f"\n--- {name} ---\n{tb}")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
