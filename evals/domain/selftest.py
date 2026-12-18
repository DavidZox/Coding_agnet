"""交辦與領域 session（agent_core/orchestrator.py、domain_session.py、composite.py；docs/框架討論紀錄.md）的離線自我測試：假的主模型與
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
- 模型的硬限制（agent_core/limits.py，硬限制第二輪）：e4b 收到好幾個檔案裡的數量，這一回合第一次動手（主 session 的工具或交辦）之前先問使用者、用完技能的上限改成做不完；26b 照舊；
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
DICTIONARY = os.path.join(PROJECT, "skills_system", "maps", "rmf_dispatch_dictionary.json")   # 調度系統的事件字典（make_dictionary.py 產生）
HIDDEN = ("search_text", "view_file", "code_ast_reader")     # 領域讀內容的工具：主 session 不直接用
SHARED = ("list_dir", "find_file", "result_list", "result_grep", "result_view")   # 共用的工具（DOMAIN.md）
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


def answer(reply, rows):
    """依報告回答的回覆：rows＝[(項目編號, status, text, refs)]。"""
    return {"thought": "依報告回答", "reply": reply, "action": None,
            "answers": [{"item": k, "status": st, "text": t, "refs": list(refs)} for k, st, t, refs in rows]}


def ds(state, domains=(), skill="", answers=(), reply="這一步", thought="想法"):
    """領域 session 每一輪的決定：answers＝[(項目編號, status, text, refs)]，查證猜測的那一項多寫判定 (…, verdict)。選技能只寫名稱，參數在下一輪的表單（fill）。"""
    return {"thought": thought, "state": state, "domains": list(domains), "skill": skill,
            "answers": [{"item": k, "status": st, "text": t, "refs": list(r)} | ({"verdict": v[0]} if v else {}) for k, st, t, r, *v in answers],
            "reply": reply}


def fill(params=None, args=None, thought="填表單"):
    """選了技能的下一輪（參數表單）：有骨架的技能 params＝[(名稱, 值, 原文)]；工具 args＝字串。"""
    if params is None:
        return {"thought": thought, "args": args or ""}
    return {"thought": thought, "params": {n: {"quote": q, "value": v} for n, v, q in params}}


def _items(fmt):
    """回報的 schema 裡可以答的項目編號（照項目分開寫的 anyOf 也算，schemas._answer 的 must）。"""
    try:
        one = fmt["properties"]["answers"]["items"]
        return sorted(k for row in one.get("anyOf", [one]) for k in row["properties"]["item"]["enum"])
    except (KeyError, TypeError):
        return []


class FakeChat:
    """假的 ollama.chat：照 format 的欄位分角色（主 session、領域 session（每一輪的決定與參數表單）、第 1 級修正、
    推來的事件的選（pick）、列猜測（guess）、核對手冊（book）、判根據（basis：照行分開寫的 anyOf）、其他＝提煉與摘要），各自依序取劇本；一則可以是函式
    （看對話決定回什麼），或 "RAW:" 開頭的字串（原樣回，測回覆不是 JSON）。"""

    def __init__(self, main=(), session=(), pick=(), guess=(), book=(), basis=(), direction=()):
        self.q = {"main": list(main), "session": list(session), "pick": list(pick), "guess": list(guess),
                  "book": list(book), "basis": list(basis), "direction": list(direction)}
        self.calls = []

    def __call__(self, model=None, messages=None, format=None, **kw):
        props = set((format or {}).get("properties", {})) if isinstance(format, dict) else set()
        alt = (format or {}).get("anyOf") if isinstance(format, dict) else None
        form = props in ({"thought", "params"}, {"thought", "args"})
        role = ("fix" if "fixable" in props else "basis" if alt and "basis" in alt[0].get("properties", {}) else "direction" if props == {"reason", "answer"}
                else "book" if "match" in props
                else "pick" if "pick" in props else "guess" if "guesses" in props
                else "session" if "state" in props or form else "main" if "action" in props else "other")
        self.calls.append({"role": role, "format": format, "messages": messages})
        if role == "fix":
            data = {"reason": "（測試）不修", "fixable": False, "args": []}
        elif role == "pick" and not self.q["pick"]:      # 推來的事件的選：劇本沒寫就是可以回答了
            data = {"pick": "answer", "reason": "（測試）已知夠了"}
        elif role == "guess" and not self.q["guess"]:    # 列猜測的乾淨 session：劇本沒寫就是列不出猜測
            data = {"guesses": []}
        elif role == "book" and not self.q["book"]:      # 核對手冊：劇本沒寫就是對得上
            data = {"match": "對得上", "guess": "", "expect": "", "target": "", "check": "無"}
        elif role == "direction" and not self.q["direction"]:   # 判根據的一筆改動：劇本沒寫就是比較早或比較常（算成立）
            data = {"reason": "（測試）", "answer": format["properties"]["answer"]["enum"][0]}
        elif role == "basis" and not self.q["basis"]:    # 判根據：劇本沒寫就是第一種寫法的第一行、第一種判法（有一行寫著：算成立）
            first = alt[0]["properties"]
            data = {"line": first["line"]["enum"][0], "basis": first["basis"]["enum"][0], "reason": "（測試）"}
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
    每一種代碼都要有（沒有的那一種永遠篩不到），記下的欄位至少一種有（從最後一筆記、有才記；code 是代碼本身）；地圖同一次的欄位要有好幾種事件帶著；
    流程卡每一步的代碼要帶著照地圖的關係連到對象的欄位（打 ✓ 的連到重複那一節）、結束的連到對象、名字與計畫的欄位是那一種事件有的，
    寫了一輪時打 ✓ 的步驟至少一種帶著連到它的欄位（一輪叫得出名字），有重複時要有一步同時帶著兩個（名字那一格不算）——不然程式串不起來
    （框架討論紀錄第 5 節〈st2b〉規則 1、〈st4t〉）。"""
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

    def linked(code, node, skip):
        """這種事件帶著的欄位裡，照地圖的關係連到 node 的（skip：名字那一格）。"""
        return [f for _, ns in maps for n in ns if (n["source"] or {}).get("events") and code in (n["source"].get("codes") or [code])
                for f, to in n["relations"] if to == node and f != skip and f in events.get(code, {}).get("fields", [])]

    for fl in flows:
        where, skip = f"{fl['path']}〈{fl['name']}〉", dict([fl["label"]]) if fl["label"] else {}
        for st in fl["steps"]:
            node = fl["repeat"] if st["repeat"] else fl["object"]
            codes(f"{where}「{st['say']}」", st["codes"])
            out.extend(f"{where}「{st['say']}」：{c} 沒有連到{node}的欄位" for c in st["codes"] if c in events and not linked(c, node, skip.get(c)))
        codes(f"{where}結束", list(fl["ends"]))
        out.extend(f"{where}結束：{c} 沒有連到{fl['object']}的欄位" for c in fl["ends"] if c in events and not linked(c, fl["object"], None))
        for say, pick in (("名字", fl["label"]), ("計畫", fl["plan"])):
            if pick:
                codes(f"{where}{say}", pick[:1])
                filters(f"{where}{say}", pick[:1], pick[1:])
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
        from agent_core import answers, composite, domain_session, skill_spec
        from agent_core.config import DOMAIN_RESULT_HEAD, TOOL_RESULT_TOKEN_THRESHOLD
        from agent_core.jobstore import JobStore
        from agent_core.config import REPLY_ARGS_CHARS
        from agent_core.protocol import action_text, drop_cut, parse_agent_reply
        from agent_core.schemas import agent_reply_schema, domain_form_schema, domain_session_schema
        from web_app import flows
        from web_app.state import agent, state
        from evals import domain_calls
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
            assert any("task" in (a.get("properties") or {}) for a in actions), "回覆的 schema 要有交辦"
            assert not any("domains" in (a.get("properties") or {}) for a in actions)
            assert "task" not in str(agent_reply_schema(False, 0)), "沒有領域時沒有交辦"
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
            assert agent.domain_gate("list_dir") is None, "共用的工具照用"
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

        def t_task_checks():
            agent.set_current_task("檢查")
            assert "goal" in agent.run_task({"task": {"goal": "", "items": [{"quote": "檢查"}]}}), "子目標是空的要擋"
            assert "1～6 項" in agent.run_task({"task": {"goal": "g", "items": []}}), "項目數要擋"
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
            q = "pkg 裡的 alpha 定義在哪個檔案的第幾行？"
            fake = FakeChat(
                main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]),
                      answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:1（def alpha）", ["pkg/mod.py:1"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='search_text "def alpha" pkg'),
                         ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")])
            events, _ = turn(q, fake)
            first = fake.session_msgs(0)
            assert SESSION_MARK in first[0]["content"] and "repo_analysis" in first[0]["content"], "system prompt 有領域清單"
            assert "【子目標】" in first[-1]["content"] and "先選領域" in first[-1]["content"]
            listing = fake.session_msgs(1)[-1]["content"]
            assert "【技能清單】" in listing and "py_usage" in listing and "參數：" in listing, listing[:500]
            assert "args 的寫法：`\"<關鍵字>\"" in listing and "`search_text " not in listing, "工具附 args 的寫法（只有參數的部分）"
            form = fake.session_msgs(2)[-1]["content"]
            assert form.startswith("【參數表單】search_text（工具）") and "args 的寫法：`\"<關鍵字>\"" in form, form[:300]
            assert list([c for c in fake.calls if c["role"] == "session"][2]["format"]["properties"]) == ["thought", "args"], "工具的表單只有 args"
            job = last_job()
            assert job["status"] == "done" and job["domains"] == ["repo_analysis"], job["status"]
            assert [s["skill"] for s in job["steps"]] == ["search_text"] and job["steps"][0]["result_ids"], job["steps"]
            assert job["steps"][0]["args"] == '"def alpha" pkg', "args 開頭照抄的工具名稱拿掉"
            assert job["turns"] == 3 and job["forms"] == 1, ("表單的那一輪不算在回的輪數裡", job["turns"], job["forms"])
            assert not job["problems"], job["problems"]
            result = fake.session_msgs(3)[-1]["content"]
            assert result.startswith("[tool result]") and "【第 1 步的結果】search_text" in result and "（存檔 #" in result, result[:300]
            report = tools_of(events)[0]
            assert report.startswith(DOMAIN_RESULT_HEAD) and "交辦的報告（做完）" in report and "這一回合要回答的項目" in report, report[:300]
            assert "> " in report and "pkg/mod.py:1" in report, "報告的回答附出處那一行"
            shown = final_reply(events)
            assert "1. alpha 定義在哪個檔案的第幾行：定義在 pkg/mod.py:1" in shown and "> " in shown, ("照項目（原話）排", shown)

        def t_tool_records():
            fake = FakeChat(    # 這一項自己交辦一次（每一項從新的對話開始；之前用的是上一項留下的）
                main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]),
                      answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:1（def alpha）", ["pkg/mod.py:1"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='search_text "def alpha" pkg'),
                         ds("report", answers=[(1, "answered", "定義在 pkg/mod.py 第 1 行（def alpha）", ["pkg/mod.py:1"])], reply="找到了")])
            turn("pkg 裡的 alpha 定義在哪個檔案的第幾行？", fake)
            parsed = {"action": {"task": {"goal": "在 pkg 找 alpha 定義在哪",
                                          "items": [{"quote": "alpha 定義在哪個檔案的第幾行"}]}}}
            recs = domain_calls.calls(agent, parsed, DOMAIN_RESULT_HEAD + "報告")
            head = recs[0]
            assert head["skill"] == "domain_session" and head["job"] and head["domains"] == ["repo_analysis"] and head["steps"] == 1, head
            assert head["turns"] == 3 and head["forms"] == 1, head
            assert recs[1]["skill"] == "search_text" and recs[1]["via"] == "domain_session" and recs[1]["args"] == ["def alpha", "pkg"], recs[1]
            err = domain_calls.calls(agent, parsed, "[ERROR] 不行")
            assert len(err) == 1 and err[0]["status"] == "ERROR"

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

        def t_args_copied():
            # 照抄的寫法程式清掉（設計筆記 2.179）：拿掉「args:」之後整段剛好被一對引號包住的拆掉——單引號一律拆
            # （〈語法〉只用雙引號），雙引號在〈語法〉本來就有加雙引號的參數的工具（search_text "<關鍵字>"、docker_runcmd "<command>"）不拆，那可能是一句要搜的話或指令；
            # 工具名稱後面接「()」也是照抄的名稱；結尾不成對的引號與逗號（「--running', 」）拿掉，只剩引號的是不用參數
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            assert sess._own_args("docker_ctl", "docker_ctl args: 'logs nav2_test'") == "logs nav2_test", "單引號包住整段：拆"
            assert sess._own_args("docker_runcmd", "docker_runcmd args: 'scratch_tools \"docker ps -a\"'") == 'scratch_tools "docker ps -a"', "裡面的雙引號照留"
            assert sess._own_args("search_text", 'search_text args: "a b"') == '"a b"', "要搜的一句話：不拆"
            assert sess._own_args("docker_runcmd", 'args: "ls /"') == '"ls /"', "指令本來就加雙引號：不拆"
            assert sess._own_args("find_file", 'args: "docker" .') == '"docker" .' and sess._own_args("search_text", "args: \"a\" 'b'") == "\"a\" 'b'", \
                "不是整段被一對引號包住：照舊"
            assert sess._own_args("docker_containers", "docker_containers()") == "" and \
                sess._own_args("docker_containers", "docker_containers() --running") == "--running", "工具名稱後面接括號"
            assert sess._own_args("docker_containers", "--running', ") == "--running" and sess._own_args("docker_containers", "'''" + ", ") == "", \
                "結尾不成對的引號與逗號"
            assert sess._own_args("search_text", "\"it's\" pkg") == "\"it's\" pkg" and sess._own_args("search_text", '"a, b"') == '"a, b"', "引號裡的、成對的照舊"

        def t_form_tool():
            fake = FakeChat(main=[task("找 pkg 裡的 alpha 定義在哪", ["定義在哪"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"),
                                     fill(args='{"<關鍵字>": "def alpha", "[路徑…]": "pkg"}'), fill(args='"<關鍵字>" pkg'),
                                     ds("skill", skill="search_text"), fill(args='"[a-z]+ alpha" pkg')])
            turn("pkg 裡的 alpha 定義在哪？", fake)
            calls = [c for c in fake.calls if c["role"] == "session"]
            form = fake.session_msgs(2)[-1]["content"]
            assert form.startswith("【參數表單】search_text（工具）") and "不是 JSON" in form, form[:300]
            fix = fake.session_msgs(3)[-1]["content"]
            assert "args 沒有通過核對" in fix and "args 寫成了 JSON" in fix and "`\"<關鍵字>\" [路徑…] [選項]`" in fix, fix[:400]
            assert set(calls[3]["format"]["properties"]) == {"thought", "args"}, "重填：一樣只有 args"
            failed = fake.session_msgs(4)[-1]["content"]
            assert "重填之後還是沒有通過核對" in failed and "照抄了寫法裡的 <關鍵字>" in failed, failed[:300]
            assert "state" in calls[4]["format"]["properties"], "重填還是沒過：回到每一輪的決定"
            job = last_job()
            assert [(s["skill"], s["args"]) for s in job["steps"]] == [("search_text", '"[a-z]+ alpha" pkg')], job["steps"]
            assert [b["why"] for b in job["blocked"]][:2] == ["search_text 的 args 寫法不對", "search_text 的 args 重填之後還是寫法不對"], job["blocked"]
            assert job["forms"] == 3 and job["turns"] == 4, (job["forms"], job["turns"])
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            assert sess._args_problem("search_text", '"[A-Z]+_ERR" pkg -C 2') == "", "中括號的搜尋字不是佔位符"
            assert sess._args_problem("search_text", '["def alpha", "pkg"]') and sess._args_problem("view_file", "<檔案> --from 3"), "陣列、照抄佔位符"
            assert "[]" in sess._args_problem("search_text", '"def alpha" pkg [] []'), "可以不寫的部分填成「[]」：沒有換成值"
            assert sess._args_problem("search_text", '"[]" pkg') == "" and sess._args_problem("search_text", '"a[]" pkg -C 2') == "", "引號裡的「[]」照搜"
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
            assert sess._own_args("search_text", '"args:" launch') == '"args:" launch', "引號裡的照搜"
            assert sess._own_args("search_text", "search_text alpha pkg") == "alpha pkg"
            # 欄位名稱寫成等號（s11：「docker_containers args=""」，args= 被當成容器的名稱）：跟冒號一樣（設計筆記 2.152）
            assert sess._own_args("docker_containers", 'docker_containers args=""') == "" and \
                sess._own_args("docker_containers", "args= --running") == "--running", "照抄的 args= 跟 args: 一樣拿掉"
            assert sess._own_args("search_text", '"args=" pkg') == '"args=" pkg', "引號裡的 args= 照搜"
            rows = sess._syntax_args("api_query")
            assert len(rows) <= domain_session.DOMAIN_SYNTAX_LINES, rows
            assert all(len(re.findall(r"\[(?!-)[^\]]*\]", r.split(" [--")[0])) <= 1 for r in rows), rows

        def t_repeat_abort():
            # 模型的服務因為一直重複同一段中止（Ollama 的 token repeat limit）：重試的提醒寫明原因——工具的表單再提醒不要用 "" 佔位，每一輪的決定
            # 只寫不要一直重複；其他的錯照舊寫「不是表單的 JSON」；中止記在 calls.jsonl
            def abort(_messages):
                raise RuntimeError("prediction aborted, token repeat limit reached (status code: 500)")

            def down(_messages):
                raise ConnectionError("connection refused")

            fake = FakeChat(main=[task("找 alpha", ["alpha 定義在哪"]), say("好")],
                            session=[abort, ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), abort,
                                     fill(args="alpha pkg"), ds("skill", skill="view_file"), down, fill(args="pkg/mod.py"),
                                     ds("skill", skill="search_text"), abort, abort, ds("skill", skill="list_dir"), fill(args="pkg")])
            turn("alpha 定義在哪？", fake)
            msgs = [c["messages"] for c in fake.calls if c["role"] == "session"]
            note = msgs[1][-1]["content"]
            assert "一直重複同一段字" in note and "不要用" not in note and msgs[1][-2] == {"role": "assistant", "content": ""}, msgs[1][-2:]
            note = msgs[4][-1]["content"]
            assert "args 一直重複同一段字" in note and "args 留空" in note and '""' not in note and "不是" not in note, note
            assert "不是表單的 JSON" in msgs[7][-1]["content"], ("別的錯照舊", msgs[7][-1]["content"])
            job = last_job()
            assert [(s["skill"], s["args"]) for s in job["steps"]][:3] == [("search_text", "alpha pkg"), ("view_file", "pkg/mod.py"), ("list_dir", "pkg")], job["steps"]
            # 表單兩次都沒填成：交回一則說明、回到選技能（不算一步），領域 session 沒有結束
            assert job["status"] == "done" and "search_text 的參數表單兩次都沒有填成" in [b["why"] for b in job["blocked"]], (job["status"], job["blocked"])
            back, calls = msgs[11][-1]["content"], [c for c in fake.calls if c["role"] == "session"]
            assert "兩次都沒有填成" in back and msgs[11][-2] == {"role": "assistant", "content": ""}, msgs[11][-2:]
            assert "state" in calls[11]["format"]["properties"], "下一輪是選技能的決定"
            with open(os.path.join(tmp, "logs", "domain_jobs", job["id"], "calls.jsonl"), encoding="utf-8") as f:
                errors = [json.loads(x).get("error") or "" for x in f]
            assert sum("token repeat limit" in e for e in errors) == 4 and sum("connection refused" in e for e in errors) == 1, errors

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
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args="alpha"),
                                         ds("skill", skill="search_text"), fill(args="beta"), ds("skill", skill="search_text"), fill(args="gamma")])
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
                fake = FakeChat(main=[task("找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args="beta"),
                                         ds("skill", skill="search_text"), fill(args="alpha"), cite("alpha 定義在 pkg/mod.py")])
                turn("alpha 定義在哪？", fake)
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
                fake = FakeChat(main=[task("找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args="beta"),
                                         ds("skill", skill="search_text"), fill(args="alpha"), cite("alpha 定義在 pkg/mod.py", "#999"),
                                         ds("report", answers=[(1, "answered", "不該再被問", [])])])
                turn("alpha 定義在哪？", fake)
                job = last_job()
                assert job["status"] == "stopped" and job["problems"].get("1"), job["problems"]
                assert len(fake.q["session"]) == 1, "沒過核對也不再交回修"
                assert "⚠️ 沒有通過核對" in job["result"]["report"], job["result"]["report"][-400:]
                # 回覆不是 JSON（兩次）：照做到的收尾
                fake = FakeChat(main=[task("找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args="beta"),
                                         ds("skill", skill="search_text"), fill(args="alpha"), "RAW:不是 JSON", "RAW:還是不是 JSON"])
                turn("alpha 定義在哪？", fake)
                job = last_job()
                assert job["status"] == "stopped" and not job["answers"] and "照做到的收尾" in job["result"]["note"], (job["answers"], job["result"]["note"])
            finally:
                domain_session.DOMAIN_STEPS_MAX = saved
            # 輪數用到上限也一樣
            saved = domain_session.DOMAIN_TURNS_MAX
            domain_session.DOMAIN_TURNS_MAX = 2
            try:
                fake = FakeChat(main=[task("找 alpha 定義在哪", ["alpha 定義在哪？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args="alpha"),
                                         cite("alpha 定義在 pkg/mod.py")])
                turn("alpha 定義在哪？", fake)
            finally:
                domain_session.DOMAIN_TURNS_MAX = saved
            job = last_job()
            assert job["status"] == "stopped" and job["answers"] and "回了 2 輪還沒有回報（上限），照做到的回報" in job["result"]["note"], job["result"]["note"]

        def t_model_limits():
            # 硬限制第二輪（agent_core/limits.py）：e4b 收到「好幾個檔案裡的數量」→ 這一回合第一次動手（主 session 的工具或交辦）之前先問使用者
            # （（H1），框架討論紀錄第 2 節〈硬限制第二輪（續，定案）〉）：回「否」那個動作與之後的工具、交辦都不執行、照實說；回「是」執行那個動作、
            # 同一回合不再問；Web 按「同意執行」之後才執行的工具也一樣先問；26b 照舊；e4b 用完技能的上限 → 不請它照做到的回報、主 session 收到
            # 做不完的說明、同一回合再交辦擋下；評測的紀錄另記 limit_asks
            from agent_core import limits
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
                                    session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args="alpha")])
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
            from agent_core.config import DOMAIN_UNREACHABLE_MARKS
            with open(os.path.join(PROJECT, "skills_system", "scripts", "_docker_common.py"), encoding="utf-8") as f:
                assert all(m in f.read() for m in DOMAIN_UNREACHABLE_MARKS), "程式認的字要跟 Docker 工具寫的一樣"
            saved = os.environ.get("DOCKER_HOST")
            os.environ["DOCKER_HOST"] = "tcp://127.0.0.1:9"      # 沒有 daemon：工具自己回連不到（碰不到真的容器）
            try:
                fake = FakeChat(main=[task("找 alpha", ["找 alpha"]), say("好")],
                                session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_containers"), fill(args="--running"),
                                         ds("domains", domains=["robotics_infra"]), ds("domains", domains=["repo_analysis"]),
                                         ds("domains", domains=["repo_analysis"]), ds("domains", domains=["repo_analysis"]),
                                         ds("domains", domains=["repo_analysis"])])
                turn("找 alpha", fake)
                job = last_job()
                fake2 = FakeChat(main=[task("列出容器", ["列出容器"]), say("好")],
                                 session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_containers"), fill(args="--all")])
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
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="view_file"), fill(args="logs/big.log")])
            turn(goal, fake)
            st = last_job()["steps"][0]
            assert st["status"] == "PASS" and st["summarized"], st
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
                      answer("找到了。", [(1, "answered", "定義在 pkg/use.py:5", ["pkg/use.py:5"])]),
                      answer("找到了。", [(1, "answered", "定義在 pkg/mod.py:1（def alpha）", ["pkg/mod.py:1"])])],
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"def alpha" pkg'),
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
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs'),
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
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs'),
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
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs'),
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
            first = fake.session_msgs(0)[-1]["content"]
            assert "要回答的項目是從這一則切出來的" in first, first[:600]
            assert "【前文】" in first and "- 使用者：pkg 裡的 alpha 定義在哪？\n  當時的回覆：alpha 定義在 pkg/mod.py 的第 1 行。" in first, first[:900]
            job = last_job()
            assert job["context"] and job["context"]["result_id"] is None, job["context"]
            assert "當時的回覆：alpha 定義在 pkg/mod.py 的第 1 行。" in job["sources"], "前文算可以抄的原文"
            allowed = domain_session.DomainSession._allowed(job)
            assert "pkg 裡的 alpha 定義在哪？" in allowed and "pkg/mod.py 的第 1 行" not in allowed, "前文裡使用者的話不核對、當時的回覆要"
            assert "使用者前面說的" in domain_session.DomainSession._anchor(job) and "pkg 裡的 alpha 定義在哪？" in domain_session.DomainSession._anchor(job)
            assert not [c for c in fake.calls if c["role"] == "other"], "前文短的照原文：不提煉"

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
            from agent_core.orchestrator import ask_parts, ask_sentences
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
                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs/spec.md'),
                         ds("report", answers=[(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", ["#5"])], reply="找到了"),
                         ds("report", answers=[(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", ["docs/spec.md:5"])], reply="改好了")])
            turn(q, fake)
            job = last_job()
            rid = job["steps"][0]["result_ids"][0]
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
                seen["rid"] = re.findall(r"存檔 #(\d+)", "\n".join(str(m.get("content") or "") for m in msgs))[-1]
                return seen["rid"]

            def report(how, reply="找到了"):
                return lambda msgs: ds("report", answers=[(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", [how.format(rid=rid_of(msgs))])], reply=reply)

            row = "docs/spec.md:5：| SPEC-A12 | WAITING | 不同編號的確認 | 不變：繼續等，最多 30 秒 |"
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]),
                                  lambda msgs: answer("查到了。", [(1, "answered", "不變：繼續等，最多 30 秒（SPEC-A12）", [f"#{seen['rid']}: 5"])])],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs/spec.md'),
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
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs/spec.md'),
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
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args="ROW docs/table.md"),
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
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs/spec.md'),
                                     report("#{rid}", reply="第一次"), report("#{rid}: 5", reply="改到行")])
            turn(q, fake)
            job = last_job()
            asked = fake.session_msgs(4)[-1]["content"]
            assert f"出處只寫了整份 #{seen['rid']}（在 spec.md 裡搜的結果）" in asked and f"#{seen['rid']}: 行號" in asked, asked[:600]
            assert [g["rule"] for g in job["gaps"]] == ["R8"] and job["status"] == "done" and not job["problems"], (job["gaps"], job["status"], job["problems"])
            assert f"   > {row}" in job["result"]["report"], job["result"]["report"][-400:]
            # 只問一次：第二次還是整份 #N 的照收，不標沒通過
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs/spec.md'),
                                     report("#{rid}", reply="第一次"), report("#{rid}", reply="沒改")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and not job["problems"] and len(job["gaps"]) == 1, (job["status"], job["problems"], job["gaps"])
            # 目錄裡搜的結果：不問
            fake = FakeChat(main=[task("照 docs/spec.md 查 WAITING 時收到不同編號的確認", [q]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"SPEC-A12" docs'),
                                     report("#{rid}")])
            turn(q, fake)
            job = last_job()
            assert job["status"] == "done" and "R8" not in [g["rule"] for g in job.get("gaps") or []], (job["status"], job.get("gaps"))
            assert answers.doc_search(agent.result_file_path(seen["rid"])) is None, "範圍是目錄"
            assert not any("出處只寫了整份" in str(m.get("content")) for c in fake.calls if c["role"] == "session" for m in c["messages"])

        def t_result_rows():
            # 沒有檔案的結果（查 API 拿到的、看另一份存檔的）裡的行當出處（規劃書 4.3 第 1 步；演練 s0ab 判成立、出處卻寫成「#4:4」「#1: 那一行的內容」
            # 被擋下）：#N: 那一行的內容照內容找那一份裡唯一的一行；#N: 行號照三種數法（存檔原文的第 k 行、第一行之後的第 k 行、看另一份存檔的「k→」）
            # 跟同一項回答的全部出處一起選、一樣多不認；換成「#N 原文第 k 行」——核對、報告的原文、判根據都讀得到那一行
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
            assert answers.given_lines([row.replace("：", "　", 1)]) == [(f"#{rid} 原文第 5 行", row.split("：", 1)[1])]
            # 領域 session 的核對：判定成立、出處是那兩行 → 沒有交回；引用的行（判根據看的）與報告附的原文都是那兩行
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            job = {"items": ["amr_07 為什麼找不到充電站——是不是因為：充電站都被占", "處理建議"], "steps": [{"result_ids": [rid, vid]}], "cwd": tmp,
                   "given": [], "judge": [1], "question": "amr_07 為什麼找不到充電站", "goal": "查證充電站都被占", "earlier": [], "allowed": None,
                   "known": [], "answers": [{"item": 1, "status": "answered", "text": both, "refs": refs, "verdict": "成立"},
                                            {"item": 2, "status": "answered", "text": "等 amr_03 或 amr_05 充完", "refs": []}]}
            first = getattr(agent, "_turn_first_id", None)
            agent._turn_first_id = rid
            try:
                assert not sess._problems(job, job["answers"]), sess._problems(job, job["answers"])
                cited = sess.cited_lines(job, item=1)
                assert cited == [row.replace("：", "　", 1), f"#{rid} 原文第 6 行　- 72：種類 CHARGER｜停著 amr_05｜要來 amr_05"], cited
                shown = "\n".join(sess.answer_lines(job, {}))
                assert f"（出處：#{rid} 原文第 5 行、#{rid} 原文第 6 行）" in shown and f"   > {row}" in shown, shown
                # 只寫整份 #N 的照舊交回（這一步不改）
                whole = dict(job["answers"][0], refs=[f"#{rid}"])
                assert "判定寫成立，出處卻沒有寫到行" in "；".join(sess._problems(job, [whole, job["answers"][1]]).get(1, [])), "只寫整份 #N 照舊交回"
                # 判根據看得到、選得到那一行
                fake = FakeChat(basis=[{"line": f"#{rid} 原文第 5 行", "basis": "有一行寫著", "reason": "71 停著 amr_03"}])
                ollama.chat = fake
                push = {"event": "08:01:47 x.event：X_CHARGE_NONE robot=amr_07", "ask": "amr_07 為什麼找不到充電站",
                        "known": ["rosout.log:5　08:01:47.000 [WARN] x.event：X_CHARGE_NONE robot=amr_07"], "facts": ""}
                got = agent._basis_check(push, "充電站都被占", cited, [])
                said = next(c for c in fake.calls if c["role"] == "basis")["messages"][-1]["content"]
                assert got["ok"] and got["line"] == f"#{rid} 原文第 5 行" and f"#{rid} 原文第 6 行" in said, (got, said[-500:])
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

        def t_pushed():
            # 系統推來的事件（框架討論紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）：不經過主 session，程式直接交辦給領域 session——
            # 子目標是要查的那一題、項目是那一題（附出處）與處理建議、問題裡有已知與其他附上的；回覆由程式組（推來的那一行、已知照原文、每一項的回答），
            # AI 答的那幾行另外交回；附上已知時建議那一項不收查不到（交回一次）；確認關卡照 answer 回答（None＝不同意、記下問過的）；沒有要查的那一題不叫模型
            push = {"event": "00:00:05 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了",
                    "known": ["pkg/mod.py:1　00:00:01 [WARN] x.event：X_STOP robot=amr_07"], "facts": "【其他附上的】pkg/use.py 呼叫 alpha"}
            advice_back = "根據問題附上的【已知】"

            def report(messages):
                if advice_back in messages[-1]["content"]:
                    return ds("report", answers=[(1, "not_found", "紀錄裡沒有寫停的原因", []), (2, "answered", "先把 amr_07 復歸再看", [])], reply="給建議")
                return ds("report", answers=[(1, "not_found", "紀錄裡沒有寫停的原因", []), (2, "not_found", "原因查不到，沒有建議", [])], reply="查不到")
            fake = FakeChat(session=[ds("domains", domains=["repo_analysis"])] + [report] * 4)
            ollama.chat = fake
            res = agent.investigate(push)
            assert [c for c in fake.calls if c["role"] == "main"] == [], "不經過主 session"
            assert [c["role"] for c in fake.calls][0] == "guess", ("只有一條路：沒對上手冊先列猜測（列不出照要查的那一題交辦）", [c["role"] for c in fake.calls][:3])
            job = res["job"]
            assert (job["goal"], job["items"], job["known"]) == ("amr_07 為什麼停了", ["amr_07 為什麼停了（附出處）", "處理建議"], push["known"]), job["items"]
            first = fake.session_msgs(0)[-1]["content"]
            assert "【已知】" in first and push["known"][0] in first and "【其他附上的】" in first and "要查：amr_07 為什麼停了" in first, first[:900]
            assert any(advice_back in c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"), "建議回查不到：交回一次"
            # 建議由程式保證有答（框架討論紀錄第 2 節〈第 28 步：分好已知量完之後（定案）〉）：附上了已知時，回報的 schema 讓建議那一項只能是 answered、
            # 文字至少幾個字；其他項目、其他交辦照舊
            rows = {tuple(r["properties"]["item"]["enum"]): r["properties"] for r in
                    next(c for c in fake.calls if c["role"] == "session")["format"]["properties"]["answers"]["items"]["anyOf"]}
            assert rows[(2,)]["status"]["enum"] == ["answered"] and rows[(2,)]["text"]["minLength"] > 0, rows
            assert rows[(1,)]["status"]["enum"] == ["answered", "not_found"] and "minLength" not in rows[(1,)]["text"], rows
            plain = domain_session_schema(["repo_analysis"], 2)["properties"]["answers"]["items"]
            assert "anyOf" not in plain and plain["properties"]["status"]["enum"] == ["answered", "not_found"], "其他交辦照舊"
            said = answers.answer_problems(job["items"], [{"item": 1, "status": "not_found", "text": "沒寫", "refs": []},
                                                          {"item": 2, "status": "answered", "text": "查不到，紀錄裡沒有建議", "refs": []}],
                                           lambda ref, text="", refs=(): ("unknown", [], [], []), "", "", known=True)
            assert list(said) == [2] and advice_back in said[2][0], ("schema 只給 answered、字還是寫查不到：交回", said)
            reply = res["reply"]
            assert reply.startswith("【系統推來的事件】00:00:05 x.event：X_STOP robot=amr_07") and f"- {push['known'][0]}" in reply, reply
            assert "1. amr_07 為什麼停了（附出處）：查不到。紀錄裡沒有寫停的原因" in reply and "2. 處理建議：先把 amr_07 復歸再看" in reply, reply
            assert res["answers"] in reply and push["known"][0] not in res["answers"] and res["answers"].startswith("【要查的】"), res["answers"]
            fake = FakeChat(session=[ds("domains", domains=["robotics_infra"]), ds("skill", skill="docker_ctl"), fill(args="restart cam_driver"),
                                     ds("report", answers=[(1, "not_found", "沒有同意重新啟動", []), (2, "answered", "請現場確認", [])], reply="沒有做")])
            ollama.chat = fake
            res = agent.investigate(dict(push, ask="cam_driver 為什麼停了"))
            assert len(res["asked"]) == 1 and res["job"]["steps"][0]["status"] == "DENIED" and res["job"]["status"] == "done", res["asked"]
            fake = FakeChat()
            ollama.chat = fake
            res = agent.investigate(dict(push, ask=""))
            assert fake.calls == [] and res["job"] is None and push["known"][0] in res["reply"] and res["answers"] == "", "沒有要查的那一題：不叫模型"
            rec = domain_calls.job_steps({"steps": []})
            assert rec == [], rec

        pb_book = ("# 測試手冊\n\n## 停住：讓路\n\n- 適用：X_STOP reason=wait；X_HALT\n- 說明：（測試）\n- 依據：（測試）\n\n"
                   "| # | 查什麼 | 查哪裡 | 只在這時候查 | 記下 |\n|---|---|---|---|---|\n"
                   "| ① | 要它讓誰 | 事件 X_YIELD，robot={robot}，最後 1 筆 | | other、kind |\n"
                   "| ② | {①.other} 的狀態 | 事件 X_STATE，robot={①.other}，最後 2 筆 | ①.kind=parked | next |\n"
                   "| ③ | {①.other} 自己的 log | {①.other} 的 log，最後 1 行 | ①.kind=parked | |\n"
                   "| ④ | 沒有的東西 | 事件 X_NONE，robot={robot}，最後 1 筆 | | |\n\n"
                   "| 查到 | 建議的做法 |\n|---|---|\n| ①.kind=parked，② 查到 | 把 {①.other} 開走（它 {②.next}） |\n| ④ 查到 | 不會給 |\n"
                   "| 其他 | 看 {robot} 自己的 log |\n")

        stop_map = ("## 車\n- 是什麼：一台\n- 查法：問系統\n- 資料：robots\n\n"
                    "## 站\n- 是什麼：點\n- 查法：問系統\n- 資料：stations\n- 關係：occupants → 車\n\n"
                    "## 事件\n- 是什麼：系統的事件\n- 查法：看 log\n- 資料：事件\n- 關係：robot、other → 車；resource → 站\n\n"
                    "## 自己的紀錄\n- 是什麼：車的 log\n- 查法：看檔案\n- 資料：{車} 的 log\n")   # 往下一層的測試地圖（t_datamap_stops、t_pushed_guess_deeper）

        # 流程卡的測試（t_flowcards、t_dictionary_real）：假的第二個系統——倉庫的訂單，名字、代碼、欄位都跟調度系統不一樣；
        # 收單那一筆的 sku 寫的是訂單的名字（跟調度系統送出那一筆的 task 一樣：欄位照地圖連到貨品，寫的卻是名字）、bins 寫要去哪幾個架位（計畫）
        fc_map = ("## 事件\n- 是什麼：系統的事件\n- 查法：看紀錄\n- 資料：事件\n- 關係：order → 訂單；sku → 貨品；bin → 架位\n\n"
                  "## 訂單\n- 是什麼：一張訂單\n- 查法：看訂單\n- 資料：orders\n\n## 貨品\n- 是什麼：一樣貨品\n- 查法：看貨品\n- 資料：skus\n\n"
                  "## 架位\n- 是什麼：放貨品的格子\n- 查法：看架位\n- 資料：bins\n")
        fc_card = ("---\ntype: Flow\ntitle: 測試\n---\n\n# 寫法\n\n- 對象：不是這裡的（給人看的那一節不讀）\n\n"
                   "## 訂單\n- 是什麼：一張訂單從收單到出貨，一樣貨品揀一次、裝一次\n- 對象：訂單\n- 重複：貨品\n- 一輪：架位\n- 名字：Y_IN 的 sku\n"
                   "- 計畫：Y_IN 的 bins\n"
                   "- 結束：Y_DROP 取消\n- 依據：（測試）\n\n| 步驟 | 等哪一筆 | 重複 |\n|---|---|---|\n| 收單 | Y_IN | |\n| 揀貨 | Y_PICK | ✓ |\n"
                   "| 裝箱 | Y_PACK、Y_BOX | ✓ |\n| 出貨 | Y_OUT | |\n")

        def pb_logs():
            d = os.path.join(tmp, "pb_logs")
            os.makedirs(d, exist_ok=True)
            rows = [(100.0, "X_STATE robot=amr_08 prev=RUNNING next=STANDBY"), (101.0, "X_YIELD robot=amr_07 other=amr_08 kind=parked"),
                    (105.0, "X_STOP robot=amr_07 reason=wait"), (106.0, "X_YIELD robot=amr_07 other=amr_09 kind=moving"),
                    (107.0, "X_STOP robot=amr_07 reason=wait")]
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.write("".join(f"[INFO] [{t:.9f}] [x.event]: {m}\n" for t, m in rows))
            with open(os.path.join(d, "robot_amr_08.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [99.000000000] [task_agent]: 收到取消，停在原地\n")
            return d

        def t_playbook():
            # 排查手冊（框架討論紀錄第 2 節〈第 28 步：排查手冊的初稿（定案）〉）：手冊是一份人看得懂的 .md（一類事件一節、查法表與建議表），通用的骨架照表查——
            # 對上推來的事件、照列的順序在資料夾的 log 裡挑推來的那一刻之前的行（事件照代碼與欄位、對象自己的 log 照檔名），後面的列用前面記下的值、條件沒對上不查；
            # 建議有條件的對上了＝查到原因；寫錯的地方指出哪一節哪一列；技能書裡的手冊每一節都讀得懂、寫到的代碼都有模擬事件的說明（events.json；照字典核對在 t_dictionary_real）
            from agent_core import playbook
            books, problems = playbook.parse(pb_book, "t.md")
            assert problems == [] and [b["title"] for b in books] == ["停住：讓路"], problems
            book = books[0]
            assert book["explain"] == "（測試）", ("讀得到「- 說明：」", book["explain"])
            assert book["applies"] == [{"code": "X_STOP", "where": {"reason": "wait"}}, {"code": "X_HALT", "where": {}}], book["applies"]
            assert playbook.matches(book, "X_STOP", {"reason": "wait"}) and playbook.matches(book, "X_HALT", {}) and not playbook.matches(book, "X_STOP", {"reason": "go"})
            rows = playbook.read_logs(pb_logs())
            got = playbook.run_book(book, {"robot": "amr_07", "reason": "wait"}, rows, 105.0)
            assert got["settled"] and got["advice"] == ["把 amr_08 開走（它 STANDBY）"], got["advice"]
            text = "\n".join(got["lines"])
            assert "① 要它讓誰：\nrosout.log:2　" in text and "kind=moving" not in text, ("推來的那一刻之前最後一筆", text)
            assert "② amr_08 的狀態：\nrosout.log:1　" in text and "③ amr_08 自己的 log：\nrobot_amr_08.log:1　" in text and "④ 沒有的東西：查過、沒有" in text, text
            later = playbook.run_book(book, {"robot": "amr_07", "reason": "wait"}, rows, 107.0)
            assert not later["settled"] and later["advice"] == ["看 amr_07 自己的 log"] and "amr_08 的狀態" not in "\n".join(later["lines"]), ("條件沒對上：不查、給其他", later)
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"],
                    "facts": "rosout.log:2　08:01:41.000 [INFO] x.event：X_YIELD robot=amr_07 other=amr_08 kind=parked\n【其他】留著"}
            hb = os.path.join(tmp, "pb_skills", "handbooks")
            os.makedirs(hb, exist_ok=True)
            with open(os.path.join(hb, "test.md"), "w", encoding="utf-8") as f:
                f.write(pb_book)
            res = playbook.run(push, os.path.join(tmp, "pb_logs"), os.path.join(tmp, "pb_skills"))
            assert res["settled"] and res["titles"] == ["停住：讓路"] and "rosout.log:2　" not in res["facts"] and "【其他】留著" in res["facts"], res["facts"]
            assert res["causes"] == [{"title": "停住：讓路", "explain": "（測試）", "advice": ["把 amr_08 開走（它 STANDBY）"]}], ("查到原因：說明與對上的做", res["causes"])
            late = dict(push, known=["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"])
            assert playbook.run(late, os.path.join(tmp, "pb_logs"), os.path.join(tmp, "pb_skills"))["causes"] == [], "沒查到原因：沒有 causes"
            assert playbook.run(dict(push, event="08:01:45 x.event：X_OTHER robot=amr_07"), os.path.join(tmp, "pb_logs"), os.path.join(tmp, "pb_skills")) is None
            bad = pb_book.replace("事件 X_YIELD，robot={robot}，最後 1 筆", "事件 X_YIELD，robot={robot}")
            assert playbook.parse(bad, "t.md")[1][0].startswith("〈停住：讓路〉查法第 ① 列：查哪裡「事件 X_YIELD，robot={robot}」看不懂"), playbook.parse(bad, "t.md")
            assert playbook.parse(pb_book.replace("①.kind=parked，② 查到", "①.kind 是 parked"), "t.md")[1][0].startswith("〈停住：讓路〉建議「①.kind 是 parked」：條件")
            real, bad = playbook.load(os.path.join(tmp, "skills_system"))
            catalog = json.load(open(os.path.join(PROJECT, "evals", "incidents", "events.json"), encoding="utf-8"))["codes"]
            codes = {a["code"] for b in real for a in b["applies"]} | {c for b in real for st in b["steps"] for c in st.get("code", [])}
            codes |= {c for b in real for a in b["advice"] for c in a.get("source", {}).get("code", [])}
            assert bad == [] and len(real) >= 6 and codes <= set(catalog), (bad, codes - set(catalog))
            assert all(any(a["kind"] == "查（固定）" for a in b["advice"]) for b in real), [b["title"] for b in real]

        def t_playbook_options():
            # 建議表的四欄（框架討論紀錄第 4 節〈建議帶著 AI 去查與做（草案）〉第 1 步）：查到｜種類｜建議｜怎麼做——種類是做、查（固定）、查（開放）；
            # 查（固定）的怎麼做跟查法表的查哪裡同一種寫法、查（開放）要寫範圍、查到、最多幾步與技能、做可以寫動手前、步驟、做完核對、復原；值照記下的填好；
            # 給人的建議與「手冊查到原因」只看做；選項照順序編號；舊的兩欄都讀成做、結果不變；寫錯指出哪一列
            from agent_core import playbook
            head = pb_book.split("| 查到 | 建議的做法 |")[0]
            book4 = head + ("| 查到 | 種類 | 建議 | 怎麼做 |\n|---|---|---|---|\n"
                            "| ①.kind=parked，② 查到 | 做 | 把 {①.other} 開走（它 {②.next}） | 動手前：{①.other} 還停著；步驟：在網頁上派它走；做完核對：{robot} 開始動 |\n"
                            "| ①.kind=parked | 查（固定） | 看 {①.other} 自己的 log | {①.other} 的 log，最後 2 行 |\n"
                            "| ①.kind=parked | 查（開放） | 找 {①.other} 為什麼停下來 | 範圍：事件、{①.other} 的 log；查到：X_CANCEL、reason=cancelled；最多 6 步；"
                            "技能：find_lines、view_file |\n"
                            "| 其他 | 做 | 看 {robot} 自己的 log | |\n")
            books, problems = playbook.parse(book4, "t.md")
            assert problems == [] and [a["kind"] for a in books[0]["advice"]] == ["做", "查（固定）", "查（開放）", "做"], problems
            rows = playbook.read_logs(pb_logs())
            got = playbook.run_book(books[0], {"robot": "amr_07", "reason": "wait"}, rows, 105.0)
            assert got["settled"] and got["advice"] == ["把 amr_08 開走（它 STANDBY）"], ("只有做進給人的建議", got["advice"])
            do, fixed, open_ = got["options"]
            assert do == {"kind": "做", "say": "把 amr_08 開走（它 STANDBY）",
                          "do": {"動手前": "amr_08 還停著", "步驟": "在網頁上派它走", "做完核對": "amr_07 開始動"}}, do
            assert fixed == {"kind": "查（固定）", "say": "看 amr_08 自己的 log", "source": {"log": "amr_08", "last": 2}}, fixed
            assert open_ == {"kind": "查（開放）", "say": "找 amr_08 為什麼停下來", "open": {"scope": "事件、amr_08 的 log", "found": ["X_CANCEL", "reason=cancelled"],
                                                                              "max": 6, "skills": ["find_lines", "view_file"]}}, open_
            later = playbook.run_book(books[0], {"robot": "amr_07", "reason": "wait"}, rows, 107.0)
            assert not later["settled"] and later["options"] == [{"kind": "做", "say": "看 amr_07 自己的 log", "do": {}}], ("條件沒對上：給其他", later["options"])
            only_find = book4.replace("| ①.kind=parked，② 查到 | 做 |", "| ①.kind=parked，② 查到 | 查（固定） |").replace(
                "動手前：{①.other} 還停著；步驟：在網頁上派它走；做完核對：{robot} 開始動", "事件 X_STATE，robot={①.other}，最後 1 筆")
            got = playbook.run_book(playbook.parse(only_find, "t.md")[0][0], {"robot": "amr_07", "reason": "wait"}, rows, 105.0)
            assert not got["settled"] and got["advice"] == [] and len(got["options"]) == 3, ("只有查的對上：還不算查到原因", got)
            old = playbook.run_book(playbook.parse(pb_book, "t.md")[0][0], {"robot": "amr_07", "reason": "wait"}, rows, 105.0)
            assert old["options"] == [{"kind": "做", "say": "把 amr_08 開走（它 STANDBY）", "do": {}}] and old["advice"] == ["把 amr_08 開走（它 STANDBY）"], old
            hb = os.path.join(tmp, "pb4_skills", "handbooks")
            os.makedirs(hb, exist_ok=True)
            with open(os.path.join(hb, "test.md"), "w", encoding="utf-8") as f:
                f.write(book4)
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            res = playbook.run(push, os.path.join(tmp, "pb_logs"), os.path.join(tmp, "pb4_skills"))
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

        def pick_logs():
            d = os.path.join(tmp, "pick_logs")
            os.makedirs(d, exist_ok=True)
            pb_logs()
            shutil.copy(os.path.join(tmp, "pb_logs", "rosout.log"), os.path.join(d, "rosout.log"))
            with open(os.path.join(d, "robot_amr_08.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [97.000000000] [task_agent]: 收到取消\n[INFO] [98.000000000] [task_agent]: 停下來等\n"
                        "[INFO] [99.000000000] [task_agent]: 收到取消，停在原地\n[INFO] [108.000000000] [task_agent]: 之後的事\n")
            return d

        def pick_book():
            head = pb_book.split("| 查到 | 建議的做法 |")[0]
            return head + ("| 查到 | 種類 | 建議 | 怎麼做 |\n|---|---|---|---|\n"
                           "| ①.kind=parked，② 查到 | 做 | 把 {①.other} 開走（它 {②.next}） | |\n"
                           "| ①.kind=parked | 查（固定） | 看 {①.other} 自己的 log 更早的紀錄 | {①.other} 的 log，最後 3 行 |\n"
                           "| ①.kind=parked | 查（固定） | 看 {①.other} 的狀態 | 事件 X_STATE，robot={①.other}，最後 1 筆 |\n"
                           "| ①.kind=parked | 查（開放） | 找 {①.other} 為什麼停下來 | 範圍：事件；查到：X_CANCEL；最多 6 步；技能：find_lines |\n"
                           "| 其他 | 做 | 看 {robot} 自己的 log | |\n")

        def t_playbook_look():
            # 照一個「查（固定）」的選項查（第 2 步）：推來的那一刻之前的最後 N 行／筆；已經在已知裡的不重複放（寫明幾行已經在已知裡）；都沒有寫查過、沒有
            from agent_core import playbook
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            opt = {"id": "S2", "kind": "查（固定）", "say": "看 amr_08 自己的 log 更早的紀錄", "source": {"log": "amr_08", "last": 3}}
            got = playbook.look(opt, push, pick_logs())
            assert got["found"] == 3 and got["lines"][0] == "【選的查】S2 看 amr_08 自己的 log 更早的紀錄：", got
            assert [ln.split("　")[0] for ln in got["lines"][1:]] == ["robot_amr_08.log:1", "robot_amr_08.log:2", "robot_amr_08.log:3"], ("之後的那一行不算", got)
            got = playbook.look(opt, push, pick_logs(), skip={"robot_amr_08.log:3"})
            assert got["found"] == 2 and got["known"] == 1 and got["lines"][0].endswith("（另外 1 行已經在已知裡）"), got
            ev = {"id": "S3", "kind": "查（固定）", "say": "看 amr_08 的狀態", "source": {"code": ["X_STATE"], "where": {"robot": "amr_08"}, "last": 1}}
            got = playbook.look(ev, push, pick_logs())
            assert got["found"] == 1 and "X_STATE robot=amr_08" in got["lines"][1], got
            none = dict(ev, source={"code": ["X_NONE"], "where": {}, "last": 1})
            assert playbook.look(none, push, pick_logs()) == {"lines": ["【選的查】S3 看 amr_08 的狀態：查過、沒有"], "found": 0, "known": 0}

        def t_pushed_pick():
            # 推來的事件的「選」（框架討論紀錄第 4 節〈建議帶著 AI 去查與做〉第 2 步）：手冊對上、有查（固定）的選項時，AI 一次選一個（編號、answer、own）——
            # 程式先試查，只給有新行的（寫明幾行；第 2 步的小修正），都沒有就不叫選——
            # 選了查：程式照選項查、新的行加進已知（交辦時看得到、可以直接引用）、再選；查（開放）這一步不給選；可以回答了＝照現在的路交辦一次；自己找＝列猜測；
            # 查的都試過就照現在的路；選不出來當成可以回答了；回覆列查過的建議；沒有查的選項、沒有對上手冊的不叫選
            hb = os.path.join(tmp, "skills_system", "handbooks", "zz_pick.md")
            with open(hb, "w", encoding="utf-8") as f:
                f.write(pick_book())
            agent.current_cwd = pick_logs()
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            try:
                fake = FakeChat(pick=[{"pick": "S2", "reason": "看它停下來之前做了什麼"}])
                ollama.chat = fake
                res = agent.investigate(push)
                picks = [c for c in fake.calls if c["role"] == "pick"]
                assert len(picks) == 1, ("只有一個查的選項：查完就照現在的路", len(picks))
                first = picks[0]["messages"][-1]["content"]
                assert "- S2：看 amr_08 自己的 log 更早的紀錄（有 2 行新的）" in first and "把 amr_08 開走" in first, first[-600:]
                assert "S3" not in first and "S4" not in first, ("沒有新行的（狀態那一筆已經在已知裡）與查（開放）都不給", first[-600:])
                assert picks[0]["format"]["properties"]["pick"]["enum"] == ["S2", "answer", "own"], picks[0]["format"]
                assert res["picks"] == [{"id": "S2", "say": "看 amr_08 自己的 log 更早的紀錄", "reason": "看它停下來之前做了什麼", "found": 2}], res["picks"]
                asked = fake.session_msgs(0)[-1]["content"]
                assert "robot_amr_08.log:1　" in asked and "robot_amr_08.log:2　" in asked and asked.count("robot_amr_08.log:3　") == 1, asked[:1500]
                assert not [c for c in fake.calls if c["role"] == "guess"] and res["pick"] is None, "手冊查到原因、查的都試過：不列猜測"
                assert "【查過的建議】\nS2 看 amr_08 自己的 log 更早的紀錄（看它停下來之前做了什麼）——查到 2 行" in res["reply"], res["reply"][:900]
                assert any(k.startswith("robot_amr_08.log:1") for k in res["known"]), res["known"]
                fake = FakeChat(pick=[{"pick": "own", "reason": "建議都不對"}])
                ollama.chat = fake
                res = agent.investigate(push)
                assert res["pick"] == "own" and res["picks"] == [] and [c for c in fake.calls if c["role"] == "guess"], "自己找：列猜測"
                fake = FakeChat(pick=["RAW:不是 JSON"])
                ollama.chat = fake
                res = agent.investigate(push)
                assert res["pick"] == "answer" and not [c for c in fake.calls if c["role"] == "guess"] and fake.session_msgs(0), "選不出來：照現在的路"
                with open(hb, "w", encoding="utf-8") as f:
                    f.write(pick_book().replace("| ①.kind=parked | 查（固定） | 看 {①.other} 自己的 log 更早的紀錄 | {①.other} 的 log，最後 3 行 |\n", ""))
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(push)
                assert not [c for c in fake.calls if c["role"] == "pick"] and res["pick_job"] is None and fake.session_msgs(0), "查的選項都沒有新行：不叫選、照現在的路"
                assert not [c for c in fake.calls if c["role"] == "guess"], "手冊查到原因：不列猜測"
                with open(hb, "w", encoding="utf-8") as f:
                    f.write(pb_book)
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(push)
                assert not [c for c in fake.calls if c["role"] == "pick"] and res["picks"] == [] and res["pick_job"] is None, "沒有查的選項：不叫選"
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(dict(push, event="08:01:45 x.event：X_OTHER robot=amr_07"))
                assert not [c for c in fake.calls if c["role"] == "pick"] and res["playbook"] is None, "沒有對上的手冊：不叫選"
            finally:
                os.remove(hb)
                agent.current_cwd = tmp

        def t_pushed_playbook():
            # 推來的事件先照手冊查（框架討論紀錄第 2 節〈第 28 步：排查手冊的初稿（定案）〉）：對上的那一節查到的行照原文加進已知（回覆看得到、AI 可以直接引用），
            # 其他附上的拿掉重複的行；手冊查到原因時不列猜測、照要查的那一題交辦、問題裡附手冊的建議；沒查到原因時列猜測（乾淨的 session 看得到手冊查過的）；
            # 沒有對上的手冊也列猜測
            from agent_core import playbook
            hb = os.path.join(tmp, "skills_system", "handbooks", "zz_test.md")
            with open(hb, "w", encoding="utf-8") as f:
                f.write(pb_book)
            agent.current_cwd = pb_logs()
            try:
                push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                        "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"],
                        "facts": "rosout.log:2　08:01:41.000 [INFO] x.event：X_YIELD robot=amr_07 other=amr_08 kind=parked\n【其他】留著"}
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(push)
                assert not [c for c in fake.calls if c["role"] in ("guess", "main")], "手冊查到原因：不列猜測"
                assert res["playbook"]["settled"] and res["playbook"]["titles"] == ["停住：讓路"], res["playbook"]
                first = fake.session_msgs(0)[-1]["content"]
                assert "【手冊：停住：讓路】" in first and first.count("rosout.log:2　") == 1 and "【其他】留著" in first, ("加進已知、附上的拿掉重複的", first[:1200])
                assert "把 amr_08 開走（它 STANDBY）" in first and "robot_amr_08.log:1　" in res["reply"], ("問題附建議、回覆看得到手冊查到的", res["reply"][:600])
                assert any("robot_amr_08.log:1" in k for k in res["job"]["known"]), res["job"]["known"]
                later = dict(push, known=["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"])
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(later)
                listing = [c for c in fake.calls if c["role"] == "guess"]
                assert listing and not res["playbook"]["settled"] and "【手冊：停住：讓路】" in listing[0]["messages"][-1]["content"], "沒查到原因：列猜測，看得到手冊查過的"
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(dict(push, event="08:01:45 x.event：X_OTHER robot=amr_07"))
                assert res["playbook"] is None and [c for c in fake.calls if c["role"] == "guess"], "沒有對上的手冊：列猜測"
            finally:
                os.remove(hb)
                agent.current_cwd = tmp

        def t_pushed_known():
            # 已知的照手冊說（框架討論紀錄第 4 節〈已知的照手冊說：做法〉）：手冊查到原因時原因由程式照手冊說——問題附上那一節的說明、
            # 回覆先放【原因】（說明與這一次對上的做法），照要查的那一題交辦時只問處理建議（AI 推翻不了）；沒查到原因時照舊問兩項、沒有【原因】
            hb = os.path.join(tmp, "skills_system", "handbooks", "zz_known.md")
            with open(hb, "w", encoding="utf-8") as f:
                f.write(pb_book)
            agent.current_cwd = pb_logs()
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            try:
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(push)
                first = fake.session_msgs(0)[-1]["content"]
                items = first.split("【要回答的項目】")[1].split("【")[0]
                assert "處理建議" in items and "為什麼停了（附出處）" not in items, ("查到原因：只問處理建議", items)
                assert "【手冊查到的原因】" in first and "〈停住：讓路〉（測試）" in first, ("問題附上那一節的說明", first[:1500])
                want = "【原因】手冊查到的（程式照手冊寫的，AI 不改）：\n〈停住：讓路〉（測試）\n- 這一次對上的：把 amr_08 開走（它 STANDBY）"
                assert want in res["reply"], ("回覆先放程式寫的原因", res["reply"][:900])
                later = dict(push, known=["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"])
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(later)
                first = fake.session_msgs(0)[-1]["content"]
                assert "為什麼停了（附出處）" in first and "【手冊查到的原因】" not in first and "【原因】" not in res["reply"], "沒查到原因：照舊問兩項"
            finally:
                os.remove(hb)
                agent.current_cwd = tmp

        def t_playbook_check():
            # 列猜測、程式查證（框架討論紀錄第 2 節〈方向只留猜測、程式查證（定案）〉）：猜測寫的那一種程式先查——事件（代碼與 欄位=值）、對象的 log
            # （第一個字照檔名認）照推來的那一刻之前的最後 N 筆／行（同手冊的查法）；資源：推來那一刻的資源快照裡每一個字都對上的項目（值或類別名稱，
            # 不分大小寫、前後不接英數字），附 檔名:行號（那一項開始的行）、空的欄位不列、超過上限寫還有幾項；沒有快照寫明；無、看不懂的不查（None）
            from agent_core import playbook
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            d = os.path.join(tmp, "check_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            snap = {"available": True, "robots": [{"robot_id": "amr_07", "state": "standby", "item_id": "", "held": False, "since": 0.0},
                                                  {"robot_id": "amr_08", "state": "parked", "item_id": "", "held": False, "since": 0.0}],
                    "stations": [{"station_id": "p0", "object_type": "DOCK_STATION", "occupants": ["amr_08"], "queue": []},
                                 {"station_id": "p1", "object_type": "WORK_STATION", "occupants": [], "queue": []}],
                    "extra": {"inner": {"robot_id": "amr_09"}}, "events": []}
            text = json.dumps(snap, ensure_ascii=False, indent=1)
            with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
                f.write(text)
            at = [i for i, ln in enumerate(text.split("\n"), 1) if ln == "  {"]      # 每一項開始的那一行
            head = "【程式查證】猜測 1"
            got = playbook.check("事件", "X_STATE robot=amr_08", push, d, head, 5)
            assert got["found"] == 1 and got["lines"][0] == head + "：" and "X_STATE robot=amr_08" in got["lines"][1], got
            got = playbook.check("對象的 log", "robot_amr_08.log", push, d, head, 5)
            assert [ln.split("　")[0] for ln in got["lines"][1:]] == ["robot_amr_08.log:1"], got
            got = playbook.check("資源", "dock station", push, d, head, 5)
            assert got["lines"] == [head + "：", f'resources.json:{at[2]}　stations：station_id=p0 object_type=DOCK_STATION occupants=["amr_08"]'], (got, at)
            got = playbook.check("資源", "amr_08", push, d, head, 1)
            assert got["found"] == 1 and got["lines"] == [head + "：（另外 1 項沒列）",
                                                         f"resources.json:{at[1]}　robots：robot_id=amr_08 state=parked held=false since=0.0"], (got, at)
            assert playbook.check("資源", "STATIONS", push, d, head, 5)["found"] == 2, "類別的名稱也算、不分大小寫"
            assert playbook.check("資源", "amr_0", push, d, head, 5)["lines"] == [head + "：查過、沒有"], "前後不接英數字"
            assert playbook.check("資源", "amr_09", push, d, head, 5)["lines"] == [head + "：查過、沒有"], "只看最上層清單裡的項目"
            assert playbook.check("資源", "amr_08", push, pb_logs(), head, 5) == {"lines": [head + "：沒有資源快照"], "found": 0, "known": 0}
            assert playbook.check("事件", "x_state", push, d, head, 5) is None and playbook.check("無", "", push, d, head, 5) is None, "看不懂、無：不查"
            # 整串對不到時，快照裡完全沒有的字（例：查詢指令、服務的名稱）不用、剩下的再查一次，寫明沒用哪幾個字（框架討論紀錄第 2 節
            # 〈第 2 步補兩個缺口，與第三班找出的三個通用修正（定案）〉）；每個字都有、只是不在同一項的照舊；一個字都沒有的照舊
            got = playbook.check("資源", "api_query svc stations", push, d, head, 5)
            assert got["found"] == 2 and got["lines"][0] == head + "：（快照裡沒有的字不用：api_query、svc）", ("資料裡沒有的字不用、剩下的再查", got)
            assert playbook.check("資源", "amr_07 DOCK_STATION", push, d, head, 5)["lines"] == [head + "：查過、沒有"], "每個字都有、不在同一項：照舊"
            assert playbook.check("資源", "api_query svc", push, d, head, 5)["lines"] == [head + "：查過、沒有"], "一個字都沒有：照舊"
            # 欄位的值裡有全形冒號的事件（例：error=寫不進：OperationalError）：只有訊息的那一行照整行認（以前在冒號切開、認不出代碼），
            # 前面有時間與 logger 的照舊在第一個冒號切開
            with open(os.path.join(d, "rosout.log"), "a", encoding="utf-8") as f:
                f.write("[WARN] [100.500000000] [x.event]: X_FAIL error=寫不進：E pending=1\n")
            got = playbook.check("事件", "X_FAIL", push, d, head, 5)
            assert got["found"] == 1 and "X_FAIL error=寫不進：E pending=1" in got["lines"][1], got
            assert playbook.event_of("X_FAIL error=寫不進：E pending=1") == ("X_FAIL", {"error": "寫不進：E", "pending": "1"})
            assert playbook.event_of("08:01:45 x.event：X_FAIL error=寫不進：E") == ("X_FAIL", {"error": "寫不進：E"}), "前面有時間與 logger：照舊"

        def t_datamap():
            # 資料地圖（框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 1 步）：一個系統一份、一種東西一節（- 標籤：內容）；寫錯的地方指出哪一節
            # （標籤看不懂、少了是什麼／查法／資料、資料看不懂、關係連到沒有的節）；給模型看的那一份：資料換成資料在哪（快照的檔名、清單與筆數）、
            # 種類附推來那一刻資料裡實際的值與筆數（事件那一節是代碼）、依據、同一次與給人看的 # 那幾節不給；沒有地圖是空的；
            # 兩行是不是同一次處理記的（same_cycle）：同一個程式、同一次寫的欄位值一樣
            from agent_core import datamap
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
            base = os.path.join(tmp, "map_base")
            os.makedirs(os.path.join(base, "maps"), exist_ok=True)
            assert datamap.render(base, pb_logs(), {"known": []}) == "", "沒有地圖：空的"
            with open(os.path.join(base, "maps", "t.md"), "w", encoding="utf-8") as f:
                f.write(text)
            # 同一次處理（推來的那一行、晚 10 毫秒同一個程式記的、同一個編號別的程式記的、同一個程式另一個編號、不是事件）：(秒, 檔名, 行號, 等級, logger, 訊息)
            hold = (120.0, "rosout.log", 9, "ERROR", "sched.event", "X_HOLD robots=amr_07 request=r-9")
            plan = (120.01, "rosout.log", 10, "INFO", "sched.event", "X_PLAN robots=amr_07 capped=true request=r-9")
            other = (120.05, "rosout.log", 11, "INFO", "sup.event", "X_STALE robots=amr_07 request=r-9")
            nxt = (120.06, "rosout.log", 12, "INFO", "sched.event", "X_PLAN robots=amr_07 capped=false request=r-10")
            words = (120.07, "rosout.log", 13, "INFO", "sched.event", "計畫發布 request=r-9")
            assert datamap.same_cycle(base, hold, plan) and not datamap.same_cycle(base, hold, other) and not datamap.same_cycle(base, hold, nxt) \
                and not datamap.same_cycle(base, hold, words) and not datamap.same_cycle(base, None, plan), "同一個程式、同一個編號才是同一次處理"
            assert not datamap.same_cycle(os.path.join(tmp, "no_map_base"), hold, plan), "地圖沒寫：不是"
            d = os.path.join(tmp, "map_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
                json.dump({"stations": [{"station_id": "p0", "object_type": "DOCK_STATION"}, {"station_id": "p1", "object_type": "WORK_STATION"},
                                        {"station_id": "p2", "object_type": "WORK_STATION"}], "robots": [{"robot_id": "amr_07"}]}, f)
            with open(os.path.join(d, "rosout.log"), "a", encoding="utf-8") as f:      # 推來之前改了一次參數、之後又改一次（之後的不算）
                f.write("[INFO] [99.000000000] [x.event]: X_SET changes=a:1\n[INFO] [109.000000000] [x.event]: X_SET changes=b:2\n"
                        "[INFO] [97.000000000] [x.event]: X_ROSTER op=upsert actor=-\n")
            with open(os.path.join(d, "robot_amr_09.log"), "w", encoding="utf-8") as f:   # 車上的圖：推來之前一筆、之後一筆
                f.write("[INFO] [98.000000000] [GP]: map_v 8\n[INFO] [110.000000000] [GP]: reload ok\n")
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"]}
            got = datamap.render(base, d, push)
            assert "# 寫法" not in got and "給人看的" not in got and "依據" not in got and "同一次" not in got and "- 資料：" not in got, got
            assert "- 資料在哪：推來那一刻的資源監控快照（resources.json）的 stations，3 筆" in got, got
            assert "- 種類：object_type（這一次：WORK_STATION 2、DOCK_STATION 1）" in got and "- 種類：activity\n" in got, ("沒有值的種類只寫名稱", got)
            assert "- 種類：代碼（這一次：X_ROSTER 1、X_SET 1、X_STATE 1、X_STOP 1、X_YIELD 1）" in got, ("推來那一刻之前的事件代碼", got)
            assert "## 設定\n" in got and "- 資料在哪：紀錄資料夾的 log 裡這一節的 2 種事件（推來那一刻之前 1 筆：X_SET 1）" in got, ("指定代碼的事件：幾種、這一次幾筆", got)
            assert "- 種類：changes（這一次：a:1 1）" in got, ("種類照那幾行的欄位數", got)
            assert "- 影響：X_STOP（推來的事件裡歸它管的；它一共管 2 種）" in got, ("影響只列推來的那幾行（已知）裡歸它管的，寫一共管幾種", got)
            assert "- 資料在哪：紀錄資料夾的 log 裡含「map_v」、「reload」的那幾行（推來那一刻之前 1 筆）" in got \
                and "- 影響：X_STOP（推來的事件裡歸它管的；它一共管 1 種）" in got, got
            assert got.endswith("## 名冊\n- 是什麼：有哪幾台\n- 查法：問系統\n- 資料在哪：紀錄資料夾的 log 裡這一節的 1 種事件（推來那一刻之前 1 筆：X_ROSTER 1）\n"
                                "- 欄位：op 做了什麼\n- 種類：op（這一次：upsert 1）；actor\n- 影響：推來的事件都不歸它管（它一共管 1 種）"), \
                ("有紀錄、推來的不歸它管：照舊給、影響寫不歸它管；欄位的值是 - 的不算", got)
            assert "- 資料在哪：紀錄資料夾裡檔名寫著那個對象的 log" in got and "- 關係：occupants → 車" in got, got
            nodes_only = datamap.render(base, None, push)
            assert "- 資料在哪：資源監控快照的 stations\n" in nodes_only and "這一次" not in nodes_only, ("沒有資料夾：只寫地圖的字", nodes_only)
            assert "- 資料在哪：紀錄資料夾的 log 裡 X_SET、X_CFG 的那幾行\n" in nodes_only and "- 影響：X_STOP、X_GONE\n" in nodes_only, nodes_only
            assert nodes_only.endswith("## 名冊\n- 是什麼：有哪幾台\n- 查法：問系統\n- 資料在哪：紀錄資料夾的 log 裡 X_ROSTER 的那幾行\n- 欄位：op 做了什麼\n- 種類：op；actor\n- 影響：X_NONE"), nodes_only
            os.remove(os.path.join(d, "robot_amr_09.log"))
            with open(os.path.join(d, "rosout.log"), encoding="utf-8") as f:
                kept = [ln for ln in f if "X_SET" not in ln and "X_ROSTER" not in ln]
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.writelines(kept)
            none = datamap.render(base, d, push)
            part = none.split("## 設定\n")[1].split("## ")[0]
            assert "- 資料在哪：紀錄資料夾的 log 裡這一節的 2 種事件（推來那一刻之前沒有）" in part and "欄位" not in part and "種類" not in part \
                and "- 影響：X_STOP（推來的事件裡歸它管的；它一共管 2 種）" in part, ("推來之前沒有：寫沒有、欄位與種類不給（推來的歸它管，照舊給）", part)
            assert none.endswith("## 名冊\n- 這一次推來之前沒有這一節的紀錄，推來的事件也不歸它管"), ("沒有紀錄、推來的也不歸它管的節只寫一行", none)

        def t_datamap_real():
            # 技能書裡的資料地圖：每一節都讀得懂（是什麼、查法、資料；關係連到有的節）、清單是資源監控快照有的那幾份（調度系統的 RSM-D08）；
            # 代碼與同一次的欄位照事件字典核對在 t_dictionary_real
            from agent_core import datamap
            maps, problems = datamap.load(os.path.join(PROJECT, "skills_system"))
            assert maps and problems == [], problems
            lists = {"robots", "stations", "occupancies", "areas", "items", "wait_requests"}
            for fn, nodes in maps:
                for n in nodes:
                    src = n["source"] or {}
                    assert "list" not in src or src["list"] in lists, (fn, n["name"], src)

        def t_dictionary_real():
            # 知識拓樸與手冊照調度系統的事件字典（skills_system/maps/rmf_dispatch_dictionary.json，docs/調度系統文件/make_dictionary.py 從參考表產生；
            # 框架討論紀錄第 5 節〈st2a〉規則 3、5）：地圖（資料與影響）與手冊（適用、查法、建議）寫的代碼都在字典、都使用中，手冊篩的欄位每一種代碼都有、
            # 記下的至少一種有，地圖同一次的欄位有好幾種事件帶著；放到錯的上面會擋：字典沒有的代碼、已移除的代碼、事件沒有的欄位、只有一種帶著的同一次。
            # 流程卡（〈st2b〉規則 1）：每一步、結束、名字的代碼都在字典、都使用中，每一步帶著連到對象（打 ✓ 的連到重複那一節）的欄位，有一步同時帶著兩個；
            # 放到錯的上面會擋：字典沒有的、已移除的、連不到的、名字與計畫的欄位沒有、沒有一步同時帶著兩個（名字那一格不算）、一輪叫不出名字
            from agent_core import datamap, flowcards, playbook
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
            # 流程卡（agent_core/flowcards.py；框架討論紀錄第 5 節〈st2b〉規則 3、4）：照假的第二個系統（倉庫的訂單）的卡走——跟著對象、一樣貨品一輪、
            # 後面的步驟往前走、到過的又出現退回並記一次、沒到過的前面的步驟晚到只補時間、不是步驟的 WARN 記成出事、名字那一格不算貨品、
            # 別的訂單與沒帶對象的不算、走到最後一步或結束的紀錄就停（結束那一筆的欄位帶著）；出事記下等級；計畫照收單那一筆的 bins
            # （字用「、」「,」隔開、清單照原樣）；寫錯的卡指出哪一節哪一步；對象、重複、一輪沒有欄位連到它時指出
            from agent_core import datamap, flowcards
            cards, bad = flowcards.parse(fc_card, "f.md")
            assert bad == [] and [c["name"] for c in cards] == ["訂單"], ("給人看的那一節不讀", cards, bad)
            card = cards[0]
            assert (card["object"], card["repeat"], card["round"], card["label"], card["plan"], card["ends"]) == (
                "訂單", "貨品", "架位", ("Y_IN", "sku"), ("Y_IN", "bins"), {"Y_DROP": "取消"}), card
            assert [(s["say"], s["codes"], s["repeat"]) for s in card["steps"]] == [
                ("收單", ["Y_IN"], False), ("揀貨", ["Y_PICK"], True), ("裝箱", ["Y_PACK", "Y_BOX"], True), ("出貨", ["Y_OUT"], False)], card["steps"]
            wrong = ("## 甲\n- 是什麼：x\n- 對像：訂單\n- 名字：Y_IN sku\n- 計畫：bins\n- 一輪：架位\n- 結束：Y_IN 收單、Y_DROP\n\n"
                     "| 步驟 | 等哪一筆 | 重複 |\n|---|---|---|\n"
                     "| 收單 | Y_IN | |\n| 揀貨 | y_pick | ✓ |\n| 裝箱 | Y_PACK | x |\n| 再收 | Y_IN | |\n| 出貨 | Y_OUT | ✓ |\n\n"
                     "## 乙\n- 是什麼：y\n- 對象：訂單\n\n| 步 | 代碼 |\n|---|---|\n| a | Y_A |\n\n"
                     "## 丙\n- 是什麼：z\n- 對象：訂單\n- 重複：貨品\n\n| 步驟 | 等哪一筆 | 重複 |\n|---|---|---|\n| 一 | Y_A | ✓ |\n| 二 | Y_B | |\n"
                     "| 三 | Y_C | ✓ |\n| 四 | Y_D | |\n")
            got, bad = flowcards.parse(wrong, "w.md")
            assert got == [] and [b.split("（")[0] for b in bad] == [
                "w.md〈甲〉：「- 對像：訂單」看不懂", "w.md〈甲〉：少了 對象", "w.md〈甲〉：第 2 步「揀貨」看不懂", "w.md〈甲〉：第 3 步「裝箱」看不懂",
                "w.md〈甲〉：Y_IN 寫在「收單」和「再收」兩步", "w.md〈甲〉：最後一步不能打 ✓", "w.md〈甲〉：有打 ✓ 的步驟要寫「- 重複：」，寫了就要有打 ✓ 的步驟",
                "w.md〈甲〉：名字「Y_IN sku」看不懂", "w.md〈甲〉：計畫「bins」看不懂", "w.md〈甲〉：寫了「- 一輪：」就要有「- 重複：」",
                "w.md〈甲〉：結束「Y_IN 收單」看不懂或是一步", "w.md〈甲〉：結束「Y_DROP」看不懂或是一步",
                "w.md〈乙〉：要有一張步驟表，欄位是 步驟｜等哪一筆｜重複", "w.md〈丙〉：打 ✓ 的步驟要連在一起"], bad
            base = os.path.join(tmp, "flowcard_base")
            for rel, text in (("maps/f.md", fc_map.replace("；sku → 貨品", "").replace("；bin → 架位", "")), ("flows/f.md", fc_card)):
                os.makedirs(os.path.dirname(os.path.join(base, rel)), exist_ok=True)
                with open(os.path.join(base, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            assert flowcards.load(base)[1] == ["f.md〈訂單〉：重複「貨品」沒有事件的欄位連到它（資料地圖事件的關係寫 欄位 → 貨品）",
                                               "f.md〈訂單〉：一輪「架位」沒有事件的欄位連到它（資料地圖事件的關係寫 欄位 → 架位）"], flowcards.load(base)[1]
            with open(os.path.join(base, "maps", "f.md"), "w", encoding="utf-8") as f:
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
            plain = flowcards.parse("## 收發\n- 是什麼：收到再發出\n- 對象：訂單\n\n| 步驟 | 等哪一筆 | 重複 |\n|---|---|---|\n| 收 | Y_IN | |\n"
                                    "| 發 | Y_OUT | |\n", "p.md")[0][0]
            got = flowcards.walk(plain, rows, "o1", maps)
            assert (got["name"], got["plan"], got["at"], got["rounds"], got["ended"]["say"], got["records"]) == ("o1", None, "發", [], "發", 6), \
                ("沒有重複的卡：只跟著對象，名字沒寫用對象的值、沒寫計畫是 None", got)

        def t_eventdb():
            # 讀服務的事件資料庫（agent_core/eventdb.py；框架討論紀錄第 5 節〈st3r〉規則 4、5）：技能書的讀法檔讀得懂；假的第二個系統（倉庫的日誌：
            # view、欄位名都不一樣）照它的讀法組查詢——名稱加上引號、值都當參數帶（不進查詢的字）、每次都帶時間範圍與筆數上限；讀到的換成標準的七欄；
            # 讀滿了接著讀、問到不滿才停；帶著某個值的第一筆；某幾種代碼往前看的範圍裡全部（新的在前、讀滿了接著往前讀；追蹤對名字用）；照時間、再照編號排；
            # 連線設定檔的名稱可以用環境變數換；寫錯的讀法指出哪裡（名稱不合格的擋下）
            from datetime import datetime, timedelta, timezone
            from agent_core import eventdb
            real, bad = eventdb.load(os.path.join(PROJECT, "skills_system", "services", "rmf.json"))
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
        wms_cfg = {"topology": {"get": "/v1/layout", "points": "spots", "edges": "aisles", "zones": "areas", "id": "code", "name": "title",
                                "x": "px", "y": "py", "ends": ["a", "b"], "ring": "outline", "kind": "area_type", "fields": "props",
                                "key": "name", "value": "val", "point": "Spot", "zone": "Area"},
                   "state": {"get": "/v1/fleet", "robots": "carts", "robot": "cart", "seen": "", "online": "connected", "unlocated": "lost",
                             "nearest": "near_spot", "nearest_m": "near_m", "package": "order", "target": "goal", "occupancies": "holds",
                             "occupant": "cart", "occupied": "on", "resource": "what", "confirmed": "sure", "at_point": "spot",
                             "at_edge": "aisle", "areas": "zones", "area": "zone", "inside": "carts", "reserved": "hold_for", "age": "stale_s"},
                   "moving": {"get": "/v1/motion", "robots": "carts", "robot": "cart", "under": "", "edge": "leg", "arrived": "done"},
                   "say": {"sep": "~", "point": ["role", "slots", "buffer"], "zone": ["limit", "gate", "rule"], "inside": ["ONEWAY"],
                           "near": {"NOGO": 2.0}, "package": "訂單"}}
        wms_words = {"Spot:role": {"label": "用途", "type": "enum", "values": {"SHELF": "貨架", "DOCK": "月台（卸貨口）"}},
                     "Spot:slots": {"label": "車位（台）", "type": "int"},
                     "Spot:buffer": {"label": "等候位", "type": "id_list", "ref": "Spot"},
                     "Area:area_type": {"label": "區域種類", "type": "enum", "values": {"ONEWAY": "單行區（新）", "NOGO": "禁區", "SLOW": "慢行區"}},
                     "Area:limit": {"label": "最多（台）", "type": "int"},
                     "Area:gate": {"label": "入口", "type": "id_list", "ref": "Spot"},
                     "Area:rule": {"label": "順序", "type": "enum", "values": {"FIFO": "先到先進"}}}

        def wms_spot(code, title, x, y, **props):
            return {"code": code, "title": title, "px": x, "py": y, "props": [{"name": k, "val": v} for k, v in props.items()]}

        def wms_area(code, title, kind, ring, **props):
            return {"code": code, "title": title, "area_type": kind, "outline": ring, "props": [{"name": k, "val": v} for k, v in props.items()]}
        wms_square = [[-1, -1], [6, -1], [6, 1], [-1, 1]]
        wms_topo = {"spots": [wms_spot("A-1", "A 排貨架", 0.0, 0.0, role="SHELF", slots=1, buffer=["W-1"]),
                              wms_spot("W-1", "等候位", 0.0, 2.0, role="COLD"),
                              wms_spot("X-1", "", 5.0, 0.0), wms_spot("D-1", "月台", 10.0, 0.0, role="DOCK", slots=2.0, buffer=[])],
                    "aisles": [{"a": "A-1", "b": "X-1"}, {"a": "X-1", "b": "D-1"}, {"a": "A-1", "b": "W-1"}],
                    "areas": [wms_area(7, "A 走道", "ONEWAY", wms_square, limit=1, gate=["X-1"], rule="FIFO"),
                              wms_area(8, "", "NOGO", [[-1, -3], [1, -3], [1, -1.5], [-1, -1.5]]),
                              wms_area(9, "冷凍庫", "NOGO", [[9, -1], [11, -1], [11, 1], [9, 1]]),
                              wms_area(10, "慢行", "SLOW", wms_square)]}

        def t_places():
            # 位置（agent_core/places.py；框架討論紀錄第 5 節〈st3p〉規則 5）：技能書的讀法檔讀得懂；假的第二個系統（倉庫：貨架、走道、單行區，
            # 欄位名、編號、路段的寫法都不一樣）照它的讀法與字典寫出一樣格式的句子——停在、到了、在路上、停在路段上（未確認）、定位不到、沒有位置、
            # 離線；屬性的值照字典說（括號裡的補充不說、數字帶單位、指到點的寫點）；只說讀法檔說的那幾種區域與區域裡幾台；附近的區域只在停著時量、
            # 超過距離不說；手上的工作、就在要去的那一點、兩站之間保留給哪一包（系統沒有這一欄就說手上沒有工作）；拓樸沒有的點、路段、區域與
            # 字典沒有的值照實寫、列出來；寫錯的讀法指出哪裡；追蹤用的簡短位置（點只寫名字、不帶屬性）與點的名字（namer）；
            # 讀法檔要寫 state.age（資料多舊，狀態記憶用；系統沒有這一欄寫空字串）
            from agent_core import places
            real, bad = places.load(os.path.join(PROJECT, "skills_system", "services", "rmf.json"))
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
            with open(path, "w", encoding="utf-8") as f:
                f.write("{")
            assert places.load(path)[1][0].startswith("讀法檔讀不到"), "讀法檔壞了"

        def t_livestate():
            # 狀態記憶（agent_core/livestate.py；框架討論紀錄第 5 節〈st4t〉規則 4）：假的第二個系統（倉庫）——還沒讀到、讀不到、資料太舊
            # （超過 LIVE_STALE_SEC 秒沒有新的）、即時狀態沒有這一台都照實說，不拿舊的當現在；讀不到時舊的留著、照樣變舊；資料的時間是讀到的時間
            # 減掉資料多舊（讀法檔 state.age；系統沒有這一欄、值不是數字或小於 0 當成剛讀的）；位置那一段照 places 的簡短位置（離線的照寫）；
            # 點的名字照拓樸；對不上的照 places 列出來
            from agent_core.config import LIVE_STALE_SEC
            from agent_core.livestate import Memory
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

        def t_tracking():
            # 追蹤（agent_core/tracking.py；框架討論紀錄第 5 節〈st4t〉規則 3～7）：假的第二個系統（倉庫的訂單與推車：自己的卡、地圖、讀法與字典，
            # 系統的名稱只在資料）照同一份程式追——「/track」「追蹤」後面那一段；名字一樣的先、編號開頭（至少 TRACK_ID_MIN 個字）、名字裡有，
            # 好幾個列出來（還沒結束的只有一個就是它）、對不到交回（「追蹤是什麼意思」不搶）；只留帶著這一張或它的貨品的紀錄；進度照卡寫（名字、
            # 幾個架位、做完的一輪收成一格與花多久、正在走的每一步、退回幾次、等的那一步與等了多久、走完一輪寫「下一步」、車在哪照狀態記憶），
            # 到過的步驟或位置變了才寫新的一則；出事、完成、結束各說一次（字典的說明、欄位、停在哪）；狀態記憶太舊照實說；存檔、重新開從存檔
            # 接著讀（送過的不再送、沒變不重寫；走完的、別的卡、讀不到的不接）；沒有在追不讀網頁、不留狀態記憶
            from datetime import datetime, timedelta, timezone
            from agent_core import datamap, flowcards, tracking
            from agent_core.config import TRACK_ID_MIN
            tmap, bad = datamap.parse(fc_map.replace("bin → 架位", "bin → 架位；cart → 車") + "\n## 車\n- 是什麼：一台推車\n- 查法：看推車\n- 資料：carts\n",
                                      "f.md")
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
            assert [tracking.asked(x) for x in ("/track 第一單", "/track「第一單」", "/tracking 第一單", "追蹤 「第一單」", "追蹤第一單", "追蹤", "/track",
                                                "/track  ", "請追蹤第一單", "追蹤是什麼意思")] == [
                "第一單", "第一單", None, "第一單", "第一單", None, None, None, None, "是什麼意思"]
            assert tracking.codes(card) == ["Y_DROP", "Y_IN", "Y_OUT"], tracking.codes(card)
            seen = [rec(3, 2, "Y_IN", order="ord-0003", sku="第一單-補"), rec(2, 1, "Y_IN", order="ord-0002", sku="第二單"),
                    rec(1, 0, "Y_IN", order="ord-0001", sku="第一單")]                     # 最近的紀錄：新的在前

            def keys(target, got=seen):
                return [c["key"] for c in tracking.find(card, maps, got, target)]
            everyone = ["ord-0003", "ord-0002", "ord-0001"]
            assert keys("第一單") == ["ord-0001"] and keys("單") == everyone, "名字一樣的先；名字裡有的好幾個都列"
            assert keys("ord-0002") == ["ord-0002"] and keys("ord-0001"[:TRACK_ID_MIN]) == everyone and keys("ord-0001"[:TRACK_ID_MIN - 1]) == []
            assert keys("是什麼意思") == [] and keys("「」") == [], "對不到：交回一般的對話"
            closed = [rec(5, 4, "Y_DROP", order="ord-0003"), rec(4, 3, "Y_OUT", order="ord-0002")] + seen
            assert keys("單", closed) == ["ord-0001"] and keys("第二單", closed) == ["ord-0002"], "好幾個都對到時還沒結束的只有一個就是它；名字一樣的結束了也對得到"
            listed = tracking.candidates(card, maps, closed)
            assert [(c["key"], c["name"], c["ended"], c["since"]) for c in listed] == [
                ("ord-0003", "第一單-補", True, seen[0]["ts"]), ("ord-0002", "第二單", True, seen[1]["ts"]), ("ord-0001", "第一單", False, seen[2]["ts"])], \
                "看得到的最早那一筆的時間（新的在前讀，留最後一筆的）"
            assert [tracking.choice(c) for c in listed[1:]] == [f"「第二單」{hms(1)}，已經結束", f"「第一單」{hms(0)}，還在走"], "按鈕的字：名字、時間、走完了沒"

            class Source:                                                  # 假的事件資料庫：前 n 筆看得到
                def __init__(self):
                    self.n, self.asked = 0, []

                def visible(self):
                    return rows[:self.n]

                def first(self, pairs):
                    ids = [r["id"] for r in self.visible() if any(str(r["fields"].get(f)) == str(v) for f, v in pairs)]
                    return min(ids) if ids else None

                def after(self, last):
                    got = [r for r in self.visible() if r["id"] > last]
                    return got, (got[-1]["id"] if got else last)

                def recent(self, wanted):
                    self.asked.append(sorted(wanted))
                    return [r for r in reversed(self.visible()) if r["code"] in wanted]
            src, web, reads, now = Source(), {}, [], [0.0]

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
            tid = b.start(tracking.asked("追蹤「第一單」"))["started"]
            assert tid.endswith("_ord-0001") and reads == ["/v1/layout", "/v1/fleet", "/v1/motion"] and b.start("第一單") == {"already": tid}, (tid, reads)
            folder = os.path.join(root, tid)
            head = "「第一單」（2 架位）：收單 ✓ → "
            assert lines() == [head + "揀貨…（等了 2 秒）"] and notices() == [], lines()
            src.n, now[0] = 3, 3.2
            b.tick()
            first = "第 1 架位 A-1 號點「A 排貨架」"
            assert lines()[-1] == head + f"{first}：揀貨 ✓ → 裝箱…（等了 1 秒）｜c3 停在 W-1 號點「等候位」", lines()
            now[0] = 4.5
            b.tick()
            assert len(lines()) == 2, "沒有新的紀錄、位置沒變：不寫新的一則（等了幾秒不算變）"
            fleet(c3="A-1")
            src.n, now[0] = 4, 4.8
            b.tick()
            assert lines()[-1] == head + f"{first}：揀貨 ✓ → 裝箱…（等了 3 秒）｜c3 停在 A-1 號點「A 排貨架」", lines()
            src.n, now[0] = 7, 7.4
            b.tick()
            assert [r["id"] for r in b.trackers[0].rows] == [1, 3, 5], "只留帶著這一張、或它的貨品的紀錄"
            assert lines()[-1] == head + f"{first} ✓ 3 秒 → 下一步…（等了 2 秒）｜c3 停在 A-1 號點「A 排貨架」", lines()
            fleet(c3="A-1", c1_leg="X-1~D-1")
            src.n, now[0] = 9, 9.3
            b.tick()
            second, c1 = "第 2 架位 D-1 號點「月台」", "c1 在 X-1 號點往 D-1 號點「月台」的路上"
            assert lines()[-1] == head + f"{first} ✓ 3 秒 → {second}：揀貨 ✓ → 裝箱…（等了 1 秒）｜{c1}", lines()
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
            assert lines()[-1] == head + f"{first} ✓ 3 秒 → {second}（退回 1 次）：揀貨 ✓ → 裝箱…（等了不到 1 秒）｜{c1}", lines()
            src.n, now[0] = 11, 13.1
            b2.tick()
            both = f"{first} ✓ 3 秒 → {second} ✓ 4 秒"
            assert lines()[-1] == head + f"{both} → 下一步…（等了 1 秒）｜{c1}", lines()
            web["/v1/fleet"] = None
            now[0] = 19.3
            b2.tick()
            assert lines()[-1] == head + f"{both} → 下一步…（等了 7 秒）｜c1 的位置：6 秒沒有新的資料（即時狀態讀不到）", lines()
            fleet(c3="A-1", c1_leg="X-1~D-1")
            src.n, now[0] = 12, 20.2
            b2.tick()
            final = head + f"{both} → 出貨 ✓｜{c1}"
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
            assert lines() == ["「第二單」（1 架位）：收單 ✓ → 第 1 架位 D-1 號點「月台」 ✓ 1 秒 → 取消 ✗"], lines()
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

        def t_tracking_web():
            # 追蹤放進網頁（web_app/track.py；框架討論紀錄第 5 節〈st4w〉規則 1～7）：假的第二個系統（倉庫的訂單）照讀法檔的 track 一節建
            # （tracking.setup：流程卡、地圖、字典、讀法都在資料；沒有這一節不追、寫錯指出哪裡），走網頁真的路由——「/track」對到好幾張列按鈕
            # （程式寫的字、最多 TRACK_CHOICES_MAX 顆、其餘說還有幾張），點了開始那一張；/api/tracking/state 的那一則跟存檔最新那一則只差
            # 「等了幾秒」（讀的時候照現在算）、通知照存檔一個 id 一則；AI 回答到一半停住時狀態照樣讀得到、進度照樣變（背景跟對話分開）；
            # 「追蹤 …」對不到交回一般的對話（右欄寫一行）、/track 對不到照實說（往前幾小時、對象叫什麼照資料）、「/tracking」不搶；追蹤的字不進
            # AI 的對話紀錄；伺服器重新開接著追、送過的不再送；「停止追蹤」之後不讀、不寫、重新開不接；網頁每 1 秒讀、照通知的 id 只顯示一次
            import threading
            import time
            import urllib.request
            from datetime import datetime, timedelta, timezone
            from http.server import ThreadingHTTPServer
            import ollama
            from agent_core import tracking
            from agent_core.config import TRACK_CHOICES_MAX
            from evals import browser
            from web_app import server, track
            base = os.path.join(tmp, "track_web_base")
            for sub in ("services", "flows", "maps"):
                os.makedirs(os.path.join(base, sub), exist_ok=True)
            meanings = {"Y_JAM": {"meaning": "輸送帶卡住了。要人去清。"}, "Y_DROP": {"meaning": "訂單取消了"}}
            files = {"flows/wms.md": fc_card, "maps/wms_words.json": json.dumps({"topology": wms_words, "events": meanings}, ensure_ascii=False),
                     "maps/wms.md": fc_map.replace("bin → 架位", "bin → 架位；cart → 車") + "\n## 車\n- 是什麼：一台推車\n- 查法：看推車\n- 資料：carts\n"}
            for rel, text in files.items():
                with open(os.path.join(base, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            path = os.path.join(base, "services", "wms.json")
            cols = {"id": "seq", "ts": "at", "node": "source", "level": "sev", "code": "kind", "fields": "data", "line": "raw"}
            spec = {"title": "倉庫", "url": {"env": "WMS_WEB_URL", "default": "http://127.0.0.1:9"},
                    "events_db": {"service": {"env": "WMS_PG_SERVICE", "default": "wms_read"}, "view": "wms.journal", "columns": cols, "window_h": 2},
                    "places": wms_cfg, "track": {"flow": "訂單", "dictionary": "maps/wms_words.json"}}

            def write(s):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(s, f, ensure_ascii=False)
            write({k: v for k, v in spec.items() if k != "track"})
            assert tracking.setup(base, path) == (None, []), "沒有 track 一節：不追、不算寫錯"
            write({**spec, "track": {"flow": "沒有這張", "dictionary": "maps/沒有.json"}})
            got = tracking.setup(base, path)
            assert got == (None, ["流程卡沒有〈沒有這張〉這一節", "讀不到字典 maps/沒有.json：FileNotFoundError"]), got
            write(spec)
            parts, bad = tracking.setup(base, path)
            assert bad == [] and (parts["flow"]["name"], parts["url"], parts["title"], parts["events"]) == ("訂單", "http://127.0.0.1:9", "倉庫", meanings), bad
            os.environ["WMS_WEB_URL"] = "http://127.0.0.1:8"
            try:
                assert tracking.setup(base, path)[0]["url"] == "http://127.0.0.1:8", "網頁的位址可以用環境變數換"
            finally:
                del os.environ["WMS_WEB_URL"]
            groups, bad = track.groups_from(base, os.path.join(tmp, "track_web_files"))
            assert bad == [] and [(g.hours, g.thing) for g in groups] == [(2.0, "訂單")], "技能書底下有 track 一節的讀法檔一份一組"
            real, bad = tracking.setup(os.path.join(tmp, "skills_system"), os.path.join(tmp, "skills_system", "services", "rmf.json"))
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
            rec(9, "Y_OUT", order="ord-0001")

            class Source:                                                       # 假的事件資料庫：前 n 筆看得到
                n = heads

                def visible(self):
                    return rows[:self.n]

                def first(self, pairs):
                    ids = [r["id"] for r in self.visible() if any(str(r["fields"].get(f)) == str(v) for f, v in pairs)]
                    return min(ids) if ids else None

                def after(self, last):
                    got = [r for r in self.visible() if r["id"] > last]
                    return got, (got[-1]["id"] if got else last)

                def recent(self, wanted):
                    return [r for r in reversed(self.visible()) if r["code"] in wanted]
            src, reads, now = Source(), [], [20.0]
            web = {"/v1/layout": wms_topo, "/v1/motion": {"carts": []},
                   "/v1/fleet": {"carts": [{"cart": "c3", "connected": True, "order": "", "goal": ""}],
                                 "holds": [{"cart": "c3", "on": "spot", "what": "A-1", "sure": True}], "zones": [], "stale_s": 0.3}}

            def get(p):
                reads.append(p)
                return web.get(p)
            root = os.path.join(tmp, "track_web_logs")

            def service():
                board = tracking.make(parts, root, src, get, lambda: when.timestamp() + now[0])
                return track.Service([track.Group(board, 2, parts["flow"]["object"])], every=0.05)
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
                return re.sub(r"（等了[^）]*）", "", text)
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
                    {"key": "ord-0003", "text": f"「同名單」{hms(2)}，已經結束"}, {"key": "ord-0002", "text": f"「同名單」{hms(1)}，還在走"},
                    {"key": "ord-0001", "text": f"「同名單」{hms(0)}，還在走"}]}], got
                assert said(lines, "chat") == [{"channel": "chat", "role": "user", "text": "/track 同名單", "tokens": 0}], said(lines, "chat")
                assert agent.messages[1:] == [] and ollama.chat.calls == [] and reads == [] and not os.path.exists(root), \
                    "列出來：不開始、不讀網頁、不進 AI 的對話紀錄、不叫模型"
                many = said(call("/api/send", {"message": "/track 批"}), "track")[0]
                assert [c["key"] for c in many["choices"]] == [f"ord-{100 + k}" for k in range(TRACK_CHOICES_MAX + 1, 1, -1)] and many["more"] == 2, many
                started = call("/api/tracking/start", {"key": "ord-0001"})
                tid = started.get("started") or ""
                assert started == {"started": tid, "name": "同名單"} and tid.endswith("_ord-0001"), started
                assert call("/api/tracking/start", {"key": "ord-0001"}) == {"already": tid, "name": "同名單"}
                folder = os.path.join(root, tid)
                now[0] = 27.0
                one = call("/api/tracking/state")["trackings"][0]
                head = "「同名單」（1 架位）：收單 ✓ → 揀貨…"
                assert saved_lines() == [head + "（等了 20 秒）"] and one["line"] == head + "（等了 27 秒）", (saved_lines(), one)
                assert (one["status"], one["name"], one["key"], one["notices"]) == ("tracking", "同名單", "ord-0001", []), one
                src.n, now[0] = heads + 2, 30.0
                svc.tick()
                jam = f"「同名單」出事 ⚠ {hms(6)}（第 1 架位 A-1 號點「A 排貨架」）：WARN Y_JAM 輸送帶卡住了。（belt=2）｜c3 停在 A-1 號點「A 排貨架」"
                svc.tick()
                one = call("/api/tracking/state")["trackings"][0]
                assert [n["text"] for n in one["notices"]] == [n["text"] for n in saved_notices()] == [jam], (one["notices"], saved_notices())
                assert strip(one["line"]) == strip(saved_lines()[-1]) and len(saved_lines()) == 2, (one["line"], saved_lines())
                # AI 回答到一半停住（對話的鎖拿著）：背景照樣讀、狀態照樣讀得到、進度照樣變；「追蹤 …」對不到交回一般的對話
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
                    for _ in range(40):
                        changed = call("/api/tracking/state")["trackings"][0]["line"] != before
                        took.append(call.took)
                        if changed:
                            break
                        time.sleep(0.05)
                    assert changed and max(took) < 0.5 and not box, ("AI 在回答：狀態照樣讀得到（不等對話的鎖）、進度照樣變", changed, took)
                finally:
                    gate.set()
                    talk.join(30)
                    svc.end()
                note = [e["text"] for e in said(box["lines"], "system") if e["text"].startswith("📍")]
                assert note == ["📍 追蹤：往前 2 小時的紀錄裡，沒有名字或編號對得到「是什麼意思」的訂單；這一句交給 AI。"], note
                assert [e["text"] for e in said(box["lines"], "chat") if e.get("role") == "assistant"] == ["追蹤就是一直看著它走到哪。"]
                said_to_ai = [m["content"] for m in agent.messages if m["role"] == "user"]
                assert said_to_ai == ["追蹤是什麼意思"], ("追蹤的字不進 AI 的對話紀錄；交回的那一句照舊給 AI", said_to_ai)
                ollama.chat = FakeChat(main=[say("沒有這個指令。")])
                assert said(call("/api/send", {"message": "/tracking 同名單"}), "track") == [], "/tracking 不是追蹤"
                none = said(call("/api/send", {"message": "/track 沒有這單"}), "track")
                assert none == [{"channel": "track", "none": "往前 2 小時的紀錄裡，沒有名字或編號對得到「沒有這單」的訂單"}], none
                # 網頁本身（無頭的 Chrome，evals/browser.py；這台沒有 Chrome 就略過、照實印出來）：一包一則、同一則照讀到的一直更新；通知一則
                # （重新整理也一樣）；好幾張列成按鈕（字是程式寫的、多的說還有幾張），點了開始那一張；停止追蹤；/track 對不到照實說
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
                        assert page.js(entries) == [["📍 追蹤中", lines_now()[tid]["line"], "inline-block"]] and page.js(shown) == [jam], \
                            ("打開網頁：在追的一則、通知一則", page.js(entries), page.js(shown))
                        now[0] = 36.0                                                   # 伺服器照現在算的「等了幾秒」變了：同一則跟著變
                        page.until(f"{entries}.length === 1 && {entries}[0][1] === {js_text(lines_now()[tid]['line'])}", what="同一則照讀到的更新")
                        page.js("msgBox.value = '/track 批'; sendMessage(); 1")
                        bar = page.until("trackBar.classList.contains('show') && [...document.querySelectorAll('#track-cands button')].map(b => b.textContent)",
                                         what="好幾張列成按鈕")
                        assert bar == [c["text"] for c in many["choices"]] and "還有 2 個" in page.js("document.getElementById('track-more').textContent") \
                            and len(page.js(entries)) == 1, ("按鈕的字是程式寫的、多的說還有幾張；還沒開始", bar)
                        page.js("document.querySelectorAll('#track-cands button')[0].click(); 1")
                        two = page.until(f"{entries}.length === 2 && !trackBar.classList.contains('show') && {entries}", what="點了：開始那一張")
                        picked = next(t for t in lines_now().values() if t["key"] == many["choices"][0]["key"])
                        assert two[1] == ["📍 追蹤中", picked["line"], "inline-block"] and picked["line"].startswith(f"「{picked['name']}」"), two
                        page.js("[...chatLog.querySelectorAll('.entry.track')][1].querySelector('.track-stop').click(); 1")
                        page.until(f"{entries}[1][0] === '📍 追蹤：已停止' && {entries}[1][2] === 'none'", what="停止追蹤")
                        assert lines_now()[picked["id"]]["status"] == "stopped", "網頁按的停止：伺服器停了"
                        page.reload(ready=f"{entries}.length === 2 && {shown}.length === 1")
                        time.sleep(1.5)                                                 # 再讀一兩次：不多出來
                        assert [x[0] for x in page.js(entries)] == ["📍 追蹤中", "📍 追蹤：已停止"] and page.js(shown) == [jam], \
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
                assert one["id"] == tid and [n["text"] for n in one["notices"]] == [jam] and len(saved_notices()) == 1, "重新開：接著追，送過的不再送"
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
            finally:
                httpd.shutdown()
                httpd.server_close()
                track._service.pop("it", None)
            # 網頁：每 1 秒讀一次、照通知的 id 只顯示一次；網頁與伺服器這一層的字沒有系統的名稱（系統的東西只在資料）
            with open(os.path.join(tmp, "web_app", "static", "index.html"), encoding="utf-8") as f:
                page = f.read()
            part = page.split("// ===== 📍 追蹤")[1].split("// ===== 📷")[0]
            assert "const TRACK_POLL_MS = 1000;" in part and "fetch('/api/tracking/state')" in part and "setTimeout(pollTracking, TRACK_POLL_MS)" in part
            assert "track.shown.has(k)" in part and "const k = t.id + '|' + n.id;" in part, "通知照 id 只顯示一次"
            with open(os.path.join(tmp, "web_app", "track.py"), encoding="utf-8") as f:
                code = f.read()
            for word in ("工作包", "調度", "rmf", "tb1", "WEB_PLATFORM"):
                assert word not in part and word not in code, word

        def t_datamap_stops():
            # 資料地圖第 2 步（框架討論紀錄第 2 節〈資料地圖第 2 步與地圖定稿（定案）〉）：往下一層的下一站——查證成立的回答引用的行提到的對象照地圖的關係認
            # （事件的欄位、程式查的資源快照那一行的欄位；工具讀到的原文也認），每一個對象列地圖連到的地方：自己的紀錄（推來那一刻之前的最後幾行）、
            # 快照清單裡那一筆；已知、附上的、引用過的行不再列，查不到新行的不列，最多 limit 個；沒有地圖是空的
            # （管這種事件的節不列：推來之前改了什麼一開始就放進已知——見最後一段、t_datamap_changes）
            from agent_core import datamap
            base = os.path.join(tmp, "stop_base")
            os.makedirs(os.path.join(base, "maps"), exist_ok=True)
            assert datamap.stops(base, pb_logs(), {"known": []}, ["rosout.log:2　x"], set(), 15, 4) == [], "沒有地圖：空的"
            with open(os.path.join(base, "maps", "t.md"), "w", encoding="utf-8") as f:
                f.write(stop_map)
            d = os.path.join(tmp, "stop_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            with open(os.path.join(d, "robot_amr_07.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [102.000000000] [task_agent]: 等待放行\n[INFO] [108.000000000] [task_agent]: 推來之後的\n")
            with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
                json.dump({"robots": [{"robot_id": "amr_07", "state": "standby"}, {"robot_id": "amr_08", "state": "parked"}],
                           "stations": [{"station_id": "p1", "occupants": ["amr_08"]}]}, f, indent=1)
            push = {"event": "08:01:47 x.event：X_STOP robot=amr_07 reason=wait",
                    "known": ["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"]}
            cited = ["rosout.log:2　08:01:41.000 [INFO] x.event：X_YIELD robot=amr_07 other=amr_08 kind=parked"]
            got = datamap.stops(base, d, push, cited, {"rosout.log:2", "rosout.log:5"}, 15, 4)
            assert [(s["id"], s["say"], s["found"]) for s in got] == [
                ("N1", "amr_07 自己的紀錄（robot_amr_07.log，推來那一刻之前的最後 1 行）", 1), ("N2", "amr_07 在推來那一刻的資源監控快照的 robots（車）", 1),
                ("N3", "amr_08 自己的紀錄（robot_amr_08.log，推來那一刻之前的最後 1 行）", 1), ("N4", "amr_08 在推來那一刻的資源監控快照的 robots（車）", 1)], got
            assert got[0]["lines"][0] == "【往下一層】" + got[0]["say"] + "：" and got[0]["lines"][1].startswith("robot_amr_07.log:1　") and "等待放行" in got[0]["lines"][1], got[0]
            assert got[1]["lines"][1].startswith("resources.json:") and got[1]["lines"][1].endswith("robots：robot_id=amr_07 state=standby"), got[1]
            assert [s["say"] for s in datamap.stops(base, d, push, cited, {"rosout.log:2", "robot_amr_08.log:1"}, 15, 2)] == [got[0]["say"], got[1]["say"]], \
                "最多 limit 個"
            again = datamap.stops(base, d, push, cited, {"rosout.log:2", "robot_amr_07.log:1", "robot_amr_08.log:1"}, 15, 4)
            assert [s["id"] for s in again] == ["N1", "N2"] and "自己的紀錄" not in again[0]["say"] + again[1]["say"], ("已經給過的行不再列、沒有新行的不列", again)
            raw = ["rosout.log:2　[INFO] [101.000000000] [x.event]: X_YIELD robot=amr_07 other=amr_08 kind=parked"]
            assert [s["say"] for s in datamap.stops(base, d, push, raw, set(), 15, 4)] == [s["say"] for s in got], "工具讀到的原文也認"
            snap = ['resources.json:9　stations：station_id=p1 occupants=["amr_08"]']
            assert [s["say"] for s in datamap.stops(base, d, push, snap, set(), 15, 4)] == [got[2]["say"], got[3]["say"]], "快照那一行照清單的關係認"
            assert datamap.stops(base, d, push, ["robot_amr_07.log:1　等待放行"], set(), 15, 4) == [], "不是事件、也不是快照的行：沒有對象"
            # 變更與設定：管這種事件的節（「影響」寫到引用的那一種事件）不再列成下一站——推來之前改了什麼一開始就放進已知（datamap.changes；
            # 框架討論紀錄第 4 節〈f4 量完之後〉的減法；以前先列管它的節、跟對象的站輪流列）；下一站只有對象自己的紀錄與快照那一筆
            with open(os.path.join(base, "maps", "t.md"), "a", encoding="utf-8") as f:
                f.write("\n## 設定\n- 是什麼：系統的參數\n- 查法：看紀錄\n- 資料：事件 X_SET\n- 種類：changes\n- 影響：X_STOP\n"
                        "\n## 車上的圖\n- 是什麼：車自己載入的圖\n- 查法：看車的 log\n- 資料：log 裡含「map_v」的那幾行\n- 影響：X_STOP\n")
            with open(os.path.join(d, "rosout.log"), "a", encoding="utf-8") as f:
                f.write("[INFO] [99.000000000] [x.event]: X_SET changes=a:1\n")
            with open(os.path.join(d, "robot_amr_09.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [98.000000000] [GP]: map_v 8\n")
            stop_line = ["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"]
            only = datamap.stops(base, d, push, stop_line, set(), 15, 5)
            assert [s["say"] for s in only] == ["amr_07 自己的紀錄（robot_amr_07.log，推來那一刻之前的最後 1 行）", "amr_07 在推來那一刻的資源監控快照的 robots（車）"], \
                ("管這種事件的節不列（推來之前改了什麼已經在已知），只列對象", [s["say"] for s in only])

        def t_datamap_changes():
            # 推來之前改了什麼（框架討論紀錄第 4 節〈f4 量完之後〉，2026-12-15 定案）：從推來的那一行出發，地圖「影響」寫著那一種事件的節，推來那一刻之前
            # 每一節最後幾筆紀錄（整頁存檔只列跟前一次存檔不一樣的；沒有前一次列推來那種事件的程式的參數；只有一個的照原文）、查法寫著設定頁、資料夾裡有那一份的
            # 列現在的值（參數頁列那個程式的參數、開關頁列開著的開關與數字），推來之前沒有紀錄的節寫一行；已經在已知的不再列；推來之後的不算；
            # 沒有地圖、推來的不歸任何一節管、沒有資料夾是空的。推來那一刻＝已知裡跟推來的那一行一樣、時間也對得上的那一行（以前取已知的第一行）
            from agent_core import datamap, playbook
            base = os.path.join(tmp, "chg_base")
            os.makedirs(os.path.join(base, "maps"), exist_ok=True)
            d = os.path.join(tmp, "chg_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            push = {"event": "08:01:47 x.event：X_STOP robot=amr_07 reason=wait",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait",
                              "rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"]}
            assert playbook.trigger_time(push, playbook.read_logs(d)) == 107.0, "已知裡同一個訊息有兩行：取時間對得上的那一行（以前取已知的第一行，105）"
            assert datamap.changes(base, d, push, 3) == [], "沒有地圖：空的"
            with open(os.path.join(base, "maps", "t.md"), "w", encoding="utf-8") as f:
                f.write("## 車\n- 是什麼：一台\n- 查法：問系統\n- 資料：robots\n\n"
                        "## 參數\n- 是什麼：系統的參數\n- 查法：api_query rmf /api/x_page（現在的值）\n- 資料：事件 X_SET\n- 影響：X_STOP\n\n"
                        "## 自動\n- 是什麼：自動調度\n- 查法：api_query rmf /api/x_auto\n- 資料：事件 X_AUTO\n- 影響：X_STOP\n\n"
                        "## 重啟\n- 是什麼：服務重新啟動\n- 查法：看紀錄\n- 資料：事件 X_RESTART\n- 影響：X_STOP\n\n"
                        "## 名冊\n- 是什麼：有哪幾台\n- 查法：問系統\n- 資料：事件 X_ROSTER\n- 影響：X_NONE\n")
            with open(os.path.join(d, "rosout.log"), "a", encoding="utf-8") as f:
                f.write("[INFO] [90.000000000] [web.event]: X_SET changes=x.timeout:3,x.speed:1,y.gap:5\n"        # 第 6 行：第一次整頁存檔
                        "[INFO] [95.000000000] [web.event]: X_SET changes=x.timeout:0.3,x.speed:1,y.gap:5\n"      # 第 7 行：改了 x.timeout
                        "[INFO] [96.000000000] [web.event]: X_AUTO actor=admin changes=idle:false\n"              # 第 8 行：一次一個
                        "[INFO] [97.000000000] [web.event]: X_ROSTER op=upsert\n"                                 # 第 9 行：不歸它管
                        "[INFO] [108.000000000] [web.event]: X_SET changes=x.timeout:3,x.speed:1,y.gap:5\n")       # 第 10 行：推來之後
            page = {"sections": [{"key": "x", "groups": [{"params": [{"path": "x.timeout", "value": 0.3, "name": "判成離線的秒數"},
                                                                     {"path": "y.gap", "value": 5, "name": "間隔"}]}]}]}
            auto = {"switches": {"idle": False, "confirm": True}, "numbers": {"sec": 60.0}}
            for fn, data in (("x_page.json", page), ("x_auto.json", auto)):
                with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=1)
            page_at = next(k for k, ln in enumerate(open(os.path.join(d, "x_page.json"), encoding="utf-8").read().split("\n"), 1) if '"x.timeout"' in ln)
            got = datamap.changes(base, d, push, 3)
            assert got[0] == "【推來之前改了什麼】X_STOP 照資料地圖的「影響」歸〈參數〉〈自動〉〈重啟〉管；程式查的推來那一刻之前這幾節的紀錄（每一節最後 3 筆）與設定頁現在的值：", got[0]
            assert got[1].startswith("rosout.log:6　") and got[1].endswith("X_SET changes=x.timeout:3,x.speed:1（整頁存檔 3 個參數，沒有前一次存檔可以比，"
                                                                             "列推來那種事件的程式（x）的 2 個）"), ("沒有前一次：列 x 的參數", got[1])
            assert got[2].startswith("rosout.log:7　") and got[2].endswith("X_SET changes=x.timeout:3→0.3（整頁存檔 3 個參數，跟前一次存檔（rosout.log:6）不一樣的 1 個）"), \
                ("有前一次：只列改了的，寫成舊→新", got[2])
            assert got[3] == f"x_page.json:{page_at}　推來那一刻的設定頁（/api/x_page）x 的參數：x.timeout=0.3（判成離線的秒數）", ("參數頁：那個程式的參數", got[3])
            assert got[4].startswith("rosout.log:8　") and got[4].endswith("X_AUTO actor=admin changes=idle:false"), ("只有一個的照原文", got[4])
            assert got[5].startswith("x_auto.json:") and got[5].endswith("推來那一刻的設定頁（/api/x_auto）開著的開關：confirm；數字：sec=60.0"), ("開關頁", got[5])
            assert got[6:] == ["推來那一刻之前沒有紀錄：〈重啟〉"] and not any("rosout.log:9　" in x or "rosout.log:10　" in x for x in got), \
                ("不歸它管的、推來之後的不列；沒有紀錄的節寫一行", got[6:])
            last1 = datamap.changes(base, d, push, 1)
            assert [x.split("　")[0] for x in last1[1:4]] == ["rosout.log:7", f"x_page.json:{page_at}", "rosout.log:8"] and "跟前一次存檔（rosout.log:6）" in last1[1], \
                ("每一節最後 last 筆；前一次存檔照樣拿來比", last1)
            known = dict(push, known=push["known"] + ["rosout.log:8　08:01:36.000 [INFO] web.event：X_AUTO actor=admin changes=idle:false"])
            assert not any(x.startswith("rosout.log:8　") for x in datamap.changes(base, d, known, 3)[1:]), "已經在已知的不再列"
            assert datamap.changes(base, d, dict(push, event="08:01:41 x.event：X_YIELD robot=amr_07 other=amr_08 kind=parked"), 3) == [], "推來的不歸任何一節管：空的"
            assert datamap.changes(base, None, push, 3) == [], "沒有資料夾：空的"

        def t_pushed_guess_deeper():
            # 資料地圖第 2 步：往下一層（框架討論紀錄第 2 節〈資料地圖第 2 步與地圖定稿（定案）〉；有地圖時）：查證成立之後，程式照地圖的關係列下一站
            # （回答引用的行提到的對象自己的紀錄、快照那一筆），乾淨的 session 問一次「原因還是經過」（answer＝這就是原因、下一站、own＝自己找）；選了下一站，
            # 查到的行加進已知、再交辦一次（子目標往下一層、判定）；成立就用往下一層的回答，查不到照查證成立的回答；回覆多【往下一層】；沒有地圖不問
            real = os.path.join(tmp, "skills_system", "maps")
            aside = os.path.join(tmp, "maps_aside")
            shutil.move(real, aside)
            os.makedirs(real)
            with open(os.path.join(real, "zz_deeper.md"), "w", encoding="utf-8") as f:
                f.write(stop_map)
            d = os.path.join(tmp, "deeper_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
                json.dump({"robots": [{"robot_id": "amr_08", "state": "parked"}]}, f, indent=1)
            agent.current_cwd = d
            later = {"event": "08:01:47 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                     "known": ["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            g = {"guess": "amr_07 在讓 amr_08", "expect": "X_YIELD 寫 other=amr_08", "check": "事件", "target": "X_YIELD robot=amr_07"}
            first = [ds("domains", domains=["repo_analysis"]), ds("report", answers=[(1, "answered", "amr_07 在讓停著的 amr_08", ["rosout.log:2"], "成立"),
                                                                                     (2, "answered", "把 amr_08 開走", [])], reply="成立")]
            store = JobStore(os.path.join(tmp, "logs", "domain_jobs"))
            try:
                # 選下一站：往下一層查證成立——用往下一層的回答
                fake = FakeChat(guess=[{"guesses": [g]}], pick=[{"pick": "N1", "reason": "還沒說 amr_08 為什麼停著"}],
                                session=first + [ds("domains", domains=["repo_analysis"]),
                                                 ds("report", answers=[(1, "answered", "amr_08 收到取消、停在原地", ["robot_amr_08.log:1"], "成立"),
                                                                       (2, "answered", "把 amr_08 派走", [])], reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(later)
                ask = [c for c in fake.calls if c["role"] == "pick"]
                assert len(ask) == 1 and ask[0]["format"]["properties"]["pick"]["enum"] == ["N1", "N2", "answer", "own"], ask[:1]
                user = ask[0]["messages"][-1]["content"]
                assert "【查證成立的猜測】amr_07 在讓 amr_08" in user and "rosout.log:2　" in user and \
                    "- N1：amr_08 自己的紀錄（robot_amr_08.log，推來那一刻之前的最後 1 行）：\n  robot_amr_08.log:1　" in user and "收到取消，停在原地" in user, \
                    ("每個下一站附上程式先查到的行（以前只有名稱與行數，AI 看不到裡面寫了什麼）", user[-700:])
                deep = res["deeper"]
                assert (deep["pick"], deep["found"], deep["verdict"]) == ("N1", True, "成立") and res["job"]["id"] == deep["job"], deep
                job = store.load(deep["job"])
                assert job["goal"] == "往下一層：amr_07 在讓 amr_08——是什麼讓它發生的" and job["items"][0] == "amr_07 為什麼停了——「amr_07 在讓 amr_08」是什麼讓它發生的", job["items"]
                assert "【往下一層】查證成立的猜測：amr_07 在讓 amr_08" in job["question"] and "robot_amr_08.log:1　" in job["question"] and "【資料地圖】" in job["question"], \
                    job["question"][-900:]
                assert any(x.startswith("rosout.log:2　") for x in job["given"]) and any(x.startswith("robot_amr_08.log:1　") for x in job["given"]), \
                    ("查證成立的回答引用的行、下一站查到的行都可以直接引用", job["given"])
                assert "【往下一層】" in res["reply"] and "選了 N1 amr_08 自己的紀錄" in res["reply"] and "往下查的判定：成立" in res["reply"], res["reply"]
                assert res["reply"].index("【往下一層的回答】") > res["reply"].index("amr_07 在讓停著的 amr_08") and "收到取消" in res["reply"], res["reply"]
                saved = json.load(open(os.path.join(tmp, "logs", "plan_jobs", deep["ask_job"], "job.json"), encoding="utf-8"))
                assert saved["kind"] == "deeper" and saved["pick"] == "N1" and [s["id"] for s in saved["stops"]] == ["N1", "N2"], saved
                # 這就是原因：不再交辦
                fake = FakeChat(guess=[{"guesses": [g]}], pick=[{"pick": "answer", "reason": "說到了"}], session=list(first))
                ollama.chat = fake
                res = agent.investigate(later)
                assert res["deeper"]["job"] is None and "這就是原因（說到了）" in res["reply"] and "【往下一層的回答】" not in res["reply"], res["reply"]
                assert res["job"]["id"] == res["directions"][0]["job"], "照查證成立的回答"
                # 自己找、往下查不到：照查證成立的回答，寫明查過
                fake = FakeChat(guess=[{"guesses": [g]}], pick=[{"pick": "own", "reason": "下一站都不對"}],
                                session=first + [ds("domains", domains=["repo_analysis"]),
                                                 ds("report", answers=[(1, "not_found", "沒有更深的紀錄", [], "查不到"), (2, "answered", "把 amr_08 開走", [])],
                                                    reply="查不到")])
                ollama.chat = fake
                res = agent.investigate(later)
                job = store.load(res["deeper"]["job"])
                assert "程式列的下一站都不對，你自己找。" in job["question"] and "robot_amr_08.log:1　" not in job["question"], job["question"][-600:]
                assert "自己找（下一站都不對）；往下查的判定：查不到——照查證成立的回答" in res["reply"] and res["job"]["id"] == res["directions"][0]["job"], res["reply"]
                # 沒有地圖：不問
                os.remove(os.path.join(real, "zz_deeper.md"))
                fake = FakeChat(guess=[{"guesses": [g]}], session=list(first))
                ollama.chat = fake
                res = agent.investigate(later)
                assert not [c for c in fake.calls if c["role"] == "pick"] and res["deeper"] is None and "【往下一層】" not in res["reply"], res["reply"]
            finally:
                shutil.rmtree(real)
                shutil.move(aside, real)
                agent.current_cwd = tmp

        def t_pushed_changes():
            # 推來之前改了什麼放進已知（框架討論紀錄第 4 節〈f4 量完之後〉）：列猜測、查證的交辦都看得到，回答可以直接引用；附上的紀錄拿掉重複的行；
            # 沒有地圖照舊
            real = os.path.join(tmp, "skills_system", "maps")
            aside = os.path.join(tmp, "maps_aside_chg")
            shutil.move(real, aside)
            os.makedirs(real)
            with open(os.path.join(real, "zz_chg.md"), "w", encoding="utf-8") as f:
                f.write(stop_map + "\n## 參數\n- 是什麼：系統的參數\n- 查法：看紀錄\n- 資料：事件 X_SET\n- 影響：X_STOP\n")
            d = os.path.join(tmp, "chg_push_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            with open(os.path.join(d, "rosout.log"), "a", encoding="utf-8") as f:
                f.write("[INFO] [99.000000000] [web.event]: X_SET changes=x.wait:0.5\n")       # 第 6 行
            agent.current_cwd = d
            later = {"event": "08:01:47 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                     "known": ["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"],
                     "facts": "【對象的其他紀錄】\nrosout.log:6　08:01:39.000 [INFO] web.event：X_SET changes=x.wait:0.5\nrosout.log:1　08:01:40.000 [INFO] x.event：X_STATE robot=amr_08"}
            g = {"guess": "等待的秒數被改小", "expect": "X_SET 改了 x.wait", "check": "事件", "target": "X_SET"}
            session = [ds("domains", domains=["repo_analysis"]), ds("report", answers=[(1, "answered", "x.wait 改成 0.5", ["rosout.log:6"], "成立"),
                                                                                       (2, "answered", "改回去", [])], reply="成立")]
            try:
                fake = FakeChat(guess=[{"guesses": [g]}], session=list(session))
                ollama.chat = fake
                res = agent.investigate(later)
                user = next(c for c in fake.calls if c["role"] == "guess")["messages"][-1]["content"]
                assert "【推來之前改了什麼】X_STOP 照資料地圖的「影響」歸〈參數〉管" in user and "web.event：X_SET changes=x.wait:0.5" in user, ("列猜測看得到", user[-900:])
                assert any(k.startswith("rosout.log:6　") for k in res["known"]), ("放進已知", res["known"])
                job = res["directions"][0]["job"]
                question = JobStore(os.path.join(tmp, "logs", "domain_jobs")).load(job)["question"]
                assert question.count("rosout.log:6　") == 1 and "rosout.log:1　" in question, ("附上的紀錄拿掉重複的行，其他的照舊", question[-900:])
                assert res["directions"][0]["verdict"] == "成立", ("回答引用推來之前改了什麼的那一行，核對過得了", res["directions"])
                # 沒有地圖：照舊
                os.remove(os.path.join(real, "zz_chg.md"))
                fake = FakeChat(guess=[{"guesses": [g]}], session=list(session))
                ollama.chat = fake
                res = agent.investigate(later)
                user = next(c for c in fake.calls if c["role"] == "guess")["messages"][-1]["content"] if any(c["role"] == "guess" for c in fake.calls) else ""
                assert "【推來之前改了什麼】" not in user and not any("推來之前改了什麼" in k for k in res["known"]), "沒有地圖：沒有這一段"
            finally:
                shutil.rmtree(real)
                shutil.move(aside, real)
                agent.current_cwd = tmp

        def t_pushed_basis_check():
            # 判根據（框架討論紀錄第 4 節〈f6 量完之後〉、〈f7 量完之後〉；取代判改動）：查證說成立之後，乾淨的 session 只看查證第 1 項引用的那幾行（程式取原文；
            # 推來的那一行、建議那一項引用的不給；查證的說法不給；推來之前改了什麼的行標【改動】、寫程式算的改的方向（變大、看不出改之前），下面附系統設定頁自己寫的
            # 那個參數的說明；推來之後才記的行標【推來之後】、選不到），先寫靠的是哪一行、再寫哪一種——紀錄的行只能是有一行寫著或只是對得上、改動的行只能是
            # 改了之後比較早或比較常、比較晚或比較少、沒有關係（照行分開寫的 schema）；有一行寫著、比較早或比較常才算成立，其他的換下一個猜測、回覆寫明；
            # 靠的改動系統沒寫說明、看不出改之前的值時回覆寫明是照名稱、照現在的值判的；只引用了推來的那一行、或都在推來之後不叫、不算；寫的行不在推來之前的
            # 引用行裡也不算；判不了（不是 JSON）不擋；往下一層成立時一樣判，不算就照查證成立的回答
            from agent_core import pushed as pushed_mod
            real = os.path.join(tmp, "skills_system", "maps")
            aside = os.path.join(tmp, "maps_aside_bc")
            shutil.move(real, aside)
            os.makedirs(real)
            with open(os.path.join(real, "zz_bc.md"), "w", encoding="utf-8") as f:
                f.write(stop_map + "\n## 參數\n- 是什麼：系統的參數\n- 查法：看紀錄、設定頁 /api/tuning\n- 資料：事件 X_SET\n- 影響：X_STOP\n")
            d = os.path.join(tmp, "bc_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            page = {"sections": [{"key": "x", "groups": [{"params": [{"path": "x.wait", "value": 5, "name": "等多久才停（秒）",
                                                                     "doc": "等這麼久還沒動就停下來。調大：比較不會停。"},
                                                                    {"path": "x.waiting", "value": 1, "name": "（另一個）", "doc": "不相干"}]}]}]}
            with open(os.path.join(d, "tuning.json"), "w", encoding="utf-8") as f:      # 推來那一刻的設定頁：每個參數附系統自己寫的說明
                json.dump(page, f, ensure_ascii=False, indent=1)
            with open(os.path.join(d, "rosout.log"), "a", encoding="utf-8") as f:
                f.write("[INFO] [90.000000000] [web.event]: X_SET changes=x.wait:0.5,y.v:1\n"        # 第 6 行
                        "[INFO] [99.000000000] [web.event]: X_SET changes=x.wait:5,y.v:1\n"         # 第 7 行：x.wait 0.5→5
                        "[INFO] [110.000000000] [x.event]: X_LATE robot=amr_07 reason=timeout\n")    # 第 8 行：推來（第 5 行，107 秒）之後才記的
            agent.current_cwd = d
            later = {"event": "08:01:47 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                     "known": ["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"],
                     "facts": "【其他】\nrosout.log:8　08:01:50.000 [INFO] x.event：X_LATE robot=amr_07 reason=timeout"}
            g1 = {"guess": "x.wait 被調大，amr_07 才停", "expect": "X_SET 改了 x.wait", "check": "事件", "target": "X_SET"}
            g2 = {"guess": "amr_07 在讓 amr_08", "expect": "X_YIELD 寫 other=amr_08", "check": "事件", "target": "X_YIELD robot=amr_07"}
            g3 = {"guess": "amr_07 的程式當掉", "expect": "amr_07 之後沒有紀錄", "check": "事件", "target": "X_STATE robot=amr_08"}

            def yes(refs, text, advice_refs=()):
                return [ds("domains", domains=["repo_analysis"]), ds("report", answers=[(1, "answered", text, list(refs), "成立"),
                                                                                        (2, "answered", "改回去", list(advice_refs))], reply="成立")]
            yes1 = yes(["rosout.log:7"], "x.wait 從 0.5 改成 5")
            yes2 = yes(["rosout.log:2"], "amr_07 在讓停著的 amr_08", advice_refs=["rosout.log:7"])     # 建議那一項引用改動：不算進根據
            yes3 = yes(["rosout.log:1", "rosout.log:5"], "（查證的說法）amr_08 待命之後 amr_07 就沒有紀錄了，符合程式當掉")
            try:
                # 只是對得上：猜測 3 不算成立，換猜測 2；判的 AI 看不到查證的說法、推來的那一行、建議那一項引用的行
                fake = FakeChat(guess=[{"guesses": [g3, g2]}], session=yes3 + yes2,
                                basis=[{"line": "rosout.log:1", "basis": "只是對得上", "reason": "只寫著 amr_08 待命"}])
                ollama.chat = fake
                res = agent.investigate(later)
                asks = [c for c in fake.calls if c["role"] == "basis"]
                assert len(asks) == 2, len(asks)
                alt = asks[0]["format"]["anyOf"]
                assert [(b["properties"]["line"]["enum"], b["properties"]["basis"]["enum"]) for b in alt] == \
                    [(["rosout.log:1"], ["有一行寫著", "只是對得上"]), ([""], ["只是對得上"])], ("紀錄的行只能是有一行寫著或只是對得上", alt)
                user = asks[0]["messages"][-1]["content"]
                assert "amr_07 的程式當掉" in user and "rosout.log:1　" in user and "rosout.log:5" not in user and "查證的說法" not in user, \
                    ("給猜的原因與引用的行的原文；推來的那一行與查證的說法不給", user)
                assert "系統的說明" not in user, ("推來的時候沒附事件的說明：不附", user)
                user2 = asks[1]["messages"][-1]["content"]
                assert "rosout.log:2　" in user2 and "rosout.log:7" not in user2 and len(asks[1]["format"]["anyOf"]) == 2, ("建議那一項引用的改動不算", user2)
                d1, d2 = res["directions"][0], res["directions"][1]
                assert (d1["found"], d1["basis"]["basis"], d2["found"], d2["basis"]["ok"]) == (False, "只是對得上", True, True), res["directions"]
                assert "成立，但引用的行沒有一行寫著它，只是對得上（只寫著 amr_08 待命）——不算成立" in res["reply"] and res["job"]["id"] == d2["job"], res["reply"]
                saved = json.load(open(os.path.join(tmp, "logs", "plan_jobs", d1["basis"]["job"], "job.json"), encoding="utf-8"))
                assert saved["kind"] == "basis_check" and saved["basis"] == "只是對得上" and [x.split("　")[0] for x in saved["lines"]] == ["rosout.log:1"], saved
                # 改動：每一筆單獨問方向（不在判紀錄行的那一題裡）；寫舊→新、程式算的方向、系統的說明；比較晚或比較少不算，換下一個猜測
                fake = FakeChat(guess=[{"guesses": [g1, g2]}], session=yes1 + yes2,
                                direction=[{"reason": "等得更久反而比較不會停", "answer": "比較晚或比較少發生"}])
                ollama.chat = fake
                res = agent.investigate(later)
                asks = [c for c in fake.calls if c["role"] == "direction"]
                assert len(asks) == 1 and asks[0]["format"]["properties"]["answer"]["enum"] == ["比較早或比較常發生", "比較晚或比較少發生", "沒有關係"], asks
                assert list(asks[0]["format"]["properties"]) == ["reason", "answer"], "先想再答"
                said = asks[0]["messages"][-1]["content"]
                assert "【推來之前的改動】rosout.log:7　" in said and "x.wait:0.5→5" in said and "程式算的：x.wait 從 0.5 改成 5（變大）" in said, said
                assert "系統的說明：x.wait（等多久才停（秒））：等這麼久還沒動就停下來。調大：比較不會停。" in said and "不相干" not in said, \
                    ("改動旁邊附系統寫的那個參數的說明（整個名稱對上的才附）", said)
                assert "x.wait 被調大，amr_07 才停" in asks[0]["messages"][-1]["content"], "說是原因的照樣給（只讓它知道在講什麼）"
                first = [c for c in fake.calls if c["role"] in ("basis", "direction")]
                assert first[0]["role"] == "direction", "猜測 1 只引用改動：只問方向、不問紀錄行那一題"
                basis_asks = [c for c in fake.calls if c["role"] == "basis"]
                assert basis_asks and list(basis_asks[0]["format"]["anyOf"][0]["properties"]) == ["line", "reason", "basis"], "紀錄行那一題先寫哪一行、怎麼想，再寫哪一種"
                assert (res["directions"][0]["found"], res["directions"][1]["found"]) == (False, True), res["directions"]
                assert "成立，但它靠的改動（rosout.log:7）改了之後，這種事反而比較晚或比較少發生（等得更久反而比較不會停）——不算成立" in res["reply"], res["reply"]
                # 比較早或比較常：照算；有系統的說明、看得出改之前的值，回覆不另外寫
                fake = FakeChat(guess=[{"guesses": [g1, g2]}], session=list(yes1), direction=[{"reason": "會更常停", "answer": "比較早或比較常發生"}])
                ollama.chat = fake
                res = agent.investigate(later)
                assert res["directions"][0]["found"] and len(res["directions"]) == 1 and "不算成立" not in res["reply"], res["directions"]
                assert "照名稱判" not in res["reply"] and res["directions"][0]["basis"]["note"] == "", res["directions"][0]["basis"]
                # 看不出改之前的值（整頁第一次存檔，第 6 行）：照算，回覆寫明是照現在的值判的、請值班的人確認
                fake = FakeChat(guess=[{"guesses": [g1]}], session=yes(["rosout.log:6"], "x.wait 是 0.5"),
                                direction=[{"reason": "等很短就停", "answer": "比較早或比較常發生"}])
                ollama.chat = fake
                res = agent.investigate(later)
                said = next(c for c in fake.calls if c["role"] == "direction")["messages"][-1]["content"]
                assert "程式算的：x.wait 現在是 0.5（紀錄裡看不出改之前是多少）" in said, said
                assert res["directions"][0]["found"] and "成立（靠的改動 rosout.log:6：這是照現在的值判的，看不出改之前的值，請確認）" in res["reply"], res["reply"]
                # 系統沒寫說明（設定頁沒有這個參數的說明）：照算，回覆寫明是照名稱判的、請值班的人確認；不算的那一種也寫
                os.remove(os.path.join(d, "tuning.json"))
                fake = FakeChat(guess=[{"guesses": [g1, g2]}], session=list(yes1), direction=[{"reason": "會更常停", "answer": "比較早或比較常發生"}])
                ollama.chat = fake
                res = agent.investigate(later)
                ask = next(c for c in fake.calls if c["role"] == "direction")
                assert "系統的說明" not in ask["messages"][-1]["content"], ask["messages"][-1]["content"]
                assert res["directions"][0]["found"] and "成立（靠的改動 rosout.log:7：這是照名稱判的，系統沒寫說明，請確認）" in res["reply"], res["reply"]
                fake = FakeChat(guess=[{"guesses": [g1, g2]}], session=yes1 + yes2,
                                direction=[{"reason": "等得更久反而比較不會停", "answer": "比較晚或比較少發生"}])
                ollama.chat = fake
                res = agent.investigate(later)
                assert "反而比較晚或比較少發生（等得更久反而比較不會停；這是照名稱判的，系統沒寫說明）——不算成立" in res["reply"], res["reply"]
                # 改動那一行是事件、推來的時候附了那一種事件的說明（推送端摘自系統的事件目錄，框架討論紀錄第 4 節〈f8s 量完之後〉）：
                # 跟設定頁的說明一樣附上、算系統寫了說明（回覆不寫照名稱判）；沒出現的代碼不附；那一段到空行為止
                told = dict(later, facts=later["facts"] + "\n\n【事件的意思】（摘自系統的事件目錄）\n"
                            "- X_SET（INFO；欄位 changes）：設定頁存檔（changes 是改了的參數與新的值）\n- X_ZZZ（INFO；欄位 a）：不相干\n\n"
                            "【之後】\n- X_YIELD（INFO；欄位 robot）：不是那一段")
                fake = FakeChat(guess=[{"guesses": [g1, g2]}], session=list(yes1), direction=[{"reason": "會更常停", "answer": "比較早或比較常發生"}])
                ollama.chat = fake
                res = agent.investigate(told)
                said = next(c for c in fake.calls if c["role"] == "direction")["messages"][-1]["content"]
                assert "系統的說明：X_SET（INFO；欄位 changes）：設定頁存檔（changes 是改了的參數與新的值）" in said and "X_ZZZ" not in said, said
                assert res["directions"][0]["found"] and "照名稱判" not in res["reply"] and res["directions"][0]["basis"]["note"] == "", res["directions"][0]["basis"]
                assert pushed_mod.meanings(told) == {"X_SET": ("X_SET", "INFO；欄位 changes", "設定頁存檔（changes 是改了的參數與新的值）"),
                                                     "X_ZZZ": ("X_ZZZ", "INFO；欄位 a", "不相干")} and pushed_mod.meanings(later) == {}, \
                    ("只認【事件的意思】那一段、到空行為止", pushed_mod.meanings(told))
                # 改動與紀錄行一起引用：改動判成比較早或比較常就算，不再問紀錄行那一題
                g5 = {"guess": "x.wait 被調大，amr_07 讓 amr_08 讓太久", "expect": "X_YIELD", "check": "事件", "target": "X_YIELD robot=amr_07"}
                fake = FakeChat(guess=[{"guesses": [g5]}], session=yes(["rosout.log:7", "rosout.log:2"], "x.wait 從 0.5 改成 5、amr_07 在讓 amr_08"),
                                direction=[{"reason": "會更常停", "answer": "比較早或比較常發生"}])
                ollama.chat = fake
                res = agent.investigate(later)
                assert res["directions"][0]["found"] and not [c for c in fake.calls if c["role"] == "basis"], [c["role"] for c in fake.calls]
                # 推來之後才記的行：照樣給看（標【推來之後】）、選不到；只引用推來之後的行不叫、不算
                g4 = {"guess": "amr_07 等太久逾時", "expect": "X_LATE", "check": "事件", "target": "X_YIELD robot=amr_07"}
                fake = FakeChat(guess=[{"guesses": [g4]}], session=yes(["rosout.log:8", "rosout.log:2"], "X_LATE reason=timeout"),
                                basis=[{"line": "rosout.log:8", "basis": "有一行寫著", "reason": "寫著逾時"}])
                ollama.chat = fake
                res = agent.investigate(later)
                ask = next(c for c in fake.calls if c["role"] == "basis")
                assert "【推來之後】rosout.log:8　" in ask["messages"][-1]["content"], ask["messages"][-1]["content"]
                assert ask["format"]["anyOf"][0]["properties"]["line"]["enum"] == ["rosout.log:2"], ("推來之後的選不到", ask["format"])
                assert not res["directions"][0]["found"] and "判的 AI 說靠的那一行（rosout.log:8）不在推來之前的引用行裡——不算成立" in res["reply"], res["reply"]
                fake = FakeChat(guess=[{"guesses": [g4]}], session=yes(["rosout.log:8"], "X_LATE reason=timeout"))
                ollama.chat = fake
                res = agent.investigate(later)
                assert not [c for c in fake.calls if c["role"] == "basis"] and "成立，但引用的行都在推來之後（原因一定先發生）——不算成立" in res["reply"], res["reply"]
                # 只引用了推來的那一行：不叫、不算，交給值班的人
                fake = FakeChat(guess=[{"guesses": [g3]}], session=yes(["rosout.log:5"], "amr_07 停了"))
                ollama.chat = fake
                res = agent.investigate(later)
                assert not [c for c in fake.calls if c["role"] == "basis"] and not res["directions"][0]["found"], res["directions"]
                assert "成立，但引用的行只有推來的那一行——不算成立" in res["reply"] and "【請值班的人確認】" in res["reply"], res["reply"]
                # 寫的行不在給的行裡（文法之外程式再看一次）：不算
                fake = FakeChat(guess=[{"guesses": [g2]}], session=list(yes2), basis=[{"line": "rosout.log:9", "basis": "有一行寫著", "reason": "x"}])
                ollama.chat = fake
                res = agent.investigate(later)
                assert not res["directions"][0]["found"] and "判的 AI 說靠的那一行（rosout.log:9）不在推來之前的引用行裡——不算成立" in res["reply"], res["reply"]
                # 判不了（回覆不是 JSON）：不擋
                fake = FakeChat(guess=[{"guesses": [g2]}], session=list(yes2), basis=["RAW:不是 JSON"])
                ollama.chat = fake
                res = agent.investigate(later)
                assert res["directions"][0]["found"] and res["directions"][0]["basis"]["basis"] is None, res["directions"]
                # 往下一層成立時一樣判根據：說是原因的寫成「是什麼讓它發生的」；只是對得上就照查證成立的回答
                deeper = [ds("domains", domains=["repo_analysis"]),
                          ds("report", answers=[(1, "answered", "amr_08 一直待命不走", ["rosout.log:2"], "成立"), (2, "answered", "叫 amr_08 走", [])])]
                fake = FakeChat(guess=[{"guesses": [g2]}], session=yes2 + deeper, pick=[{"pick": "own", "reason": "還要往下"}],
                                basis=[{"line": "rosout.log:2", "basis": "有一行寫著", "reason": "寫著讓路"},
                                       {"line": "rosout.log:2", "basis": "只是對得上", "reason": "沒寫 amr_08 為什麼不走"}])
                ollama.chat = fake
                res = agent.investigate(later)
                asks = [c for c in fake.calls if c["role"] == "basis"]
                assert len(asks) == 2 and "是什麼讓「amr_07 在讓 amr_08」發生的" in asks[1]["messages"][-1]["content"], [a["messages"][-1]["content"] for a in asks]
                assert res["deeper"]["verdict"] == "成立" and not res["deeper"]["found"] and res["deeper"]["basis"]["basis"] == "只是對得上", res["deeper"]
                assert "往下查的判定：成立，但引用的行沒有一行寫著它，只是對得上（沒寫 amr_08 為什麼不走）（不算成立）——照查證成立的回答" in res["reply"], res["reply"]
                assert res["job"]["id"] == res["directions"][0]["job"], "往下一層不算：用查證成立的那一個"
                # 同一次處理（框架討論紀錄第 4 節〈f8 量完之後〉）：推來之後晚 10 毫秒、同一個程式記的、同一個編號的行算推來的那一刻（可以選）；
                # 同一個編號別的程式記的、同一個程式下一個編號的照舊是推來之後；地圖沒寫同一次時只看秒數
                d2 = os.path.join(tmp, "bc_same_logs")
                shutil.copytree(pb_logs(), d2, dirs_exist_ok=True)
                with open(os.path.join(d2, "rosout.log"), "a", encoding="utf-8") as f:
                    f.write("[ERROR] [120.000000000] [sched.event]: X_HOLD robots=amr_07 request=r-9\n"               # 第 6 行：推來的
                            "[INFO] [120.010000000] [sched.event]: X_PLAN robots=amr_07 capped=true request=r-9\n"      # 第 7 行：同一次處理
                            "[INFO] [120.050000000] [sup.event]: X_STALE robots=amr_07 request=r-9\n"                  # 第 8 行：別的程式
                            "[INFO] [120.060000000] [sched.event]: X_PLAN robots=amr_07 capped=false request=r-10\n")   # 第 9 行：下一次
                agent.current_cwd = d2
                held = {"event": "08:02:00 sched.event：X_HOLD robots=amr_07 request=r-9", "ask": "amr_07 為什麼被停住",
                        "known": ["rosout.log:6　08:02:00.000 [ERROR] sched.event：X_HOLD robots=amr_07 request=r-9"],
                        "facts": "【其他】\nrosout.log:7　08:02:00.010 [INFO] sched.event：X_PLAN robots=amr_07 capped=true request=r-9\n"
                                 "rosout.log:8　08:02:00.050 [INFO] sup.event：X_STALE robots=amr_07 request=r-9\n"
                                 "rosout.log:9　08:02:00.060 [INFO] sched.event：X_PLAN robots=amr_07 capped=false request=r-10\n\n"
                                 "【事件的意思】（摘自系統的事件目錄）\n"
                                 "- X_PLAN（INFO；欄位 robots、capped、request）：計畫發布之後（capped=true：到上限，剩下的沒排）\n"
                                 "- X_ZZZ（INFO；欄位 a）：不相干"}
                g6 = {"guess": "排程算到上限、排不開", "expect": "X_PLAN 寫 capped=true", "check": "事件", "target": "X_PLAN"}
                cited = yes(["rosout.log:7", "rosout.log:8", "rosout.log:9"], "X_PLAN capped=true")
                fake = FakeChat(guess=[{"guesses": [g6]}], session=list(cited))
                ollama.chat = fake
                res = agent.investigate(held)
                assert not [c for c in fake.calls if c["role"] == "basis"] and "成立，但引用的行都在推來之後（原因一定先發生）" in res["reply"], \
                    ("地圖沒寫同一次：只看秒數", res["reply"])
                with open(os.path.join(real, "zz_bc.md"), "w", encoding="utf-8") as f:
                    f.write(stop_map.replace("- 資料：事件\n", "- 資料：事件\n- 同一次：request\n"))
                fake = FakeChat(guess=[{"guesses": [g6]}], session=list(cited), basis=[{"line": "rosout.log:7", "basis": "有一行寫著", "reason": "寫著到上限"}])
                ollama.chat = fake
                res = agent.investigate(held)
                ask = next(c for c in fake.calls if c["role"] == "basis")
                said = ask["messages"][-1]["content"]
                assert "- rosout.log:7　" in said and "【推來之後】rosout.log:8　" in said and "【推來之後】rosout.log:9　" in said, said
                assert ask["format"]["anyOf"][0]["properties"]["line"]["enum"] == ["rosout.log:7"], ("同一次處理的可以選", ask["format"])
                # 推來的時候附了事件的說明：那一種代碼第一次出現的那一行下面附上（欄位與值照系統寫的讀）；同一種只附一次、沒出現的代碼不附
                rows7 = said.split("\n")
                at7 = next(i for i, x in enumerate(rows7) if x.startswith("- rosout.log:7　"))
                assert rows7[at7 + 1].strip() == "系統的說明：X_PLAN（INFO；欄位 robots、capped、request）：計畫發布之後（capped=true：到上限，剩下的沒排）", said
                assert said.count("系統的說明：") == 1 and "X_ZZZ" not in said, ("同一種代碼只附一次、沒出現的代碼不附", said)
                assert res["directions"][0]["found"] and res["directions"][0]["basis"]["line"] == "rosout.log:7", res["directions"]
                saved = json.load(open(os.path.join(tmp, "logs", "plan_jobs", res["directions"][0]["basis"]["job"], "job.json"), encoding="utf-8"))
                assert saved["same"] == ["rosout.log:7"] and saved["late"] == ["rosout.log:8", "rosout.log:9"], saved
                # 查證引用的是事件表匯出的一列（逗號分開，沒有「logger：代碼」那種寫法）：一樣照代碼附說明（框架討論紀錄第 4 節〈f8e 量完之後〉）
                with open(os.path.join(d2, "events.csv"), "w", encoding="utf-8") as f:
                    f.write("id,time,source,level,code,fields\n7,08:01:59.990,sched,info,X_PLAN,robots=amr_07 capped=true request=r-9\n")
                read = yes(["events.csv:2"], "X_PLAN 寫著 capped=true")
                fake = FakeChat(guess=[{"guesses": [g6]}], session=read[:1] + [ds("skill", skill="search_text"), fill(args='"capped=true" .')] + read[1:],
                                basis=[{"line": "events.csv:2", "basis": "有一行寫著", "reason": "寫著到上限"}])
                ollama.chat = fake
                res = agent.investigate(held)
                said = next(c for c in fake.calls if c["role"] == "basis")["messages"][-1]["content"]
                rows2 = said.split("\n")
                at2 = next(i for i, x in enumerate(rows2) if x.startswith("- events.csv:2　"))
                assert rows2[at2 + 1].strip().startswith("系統的說明：X_PLAN（INFO；"), ("事件表匯出的一列也照代碼附說明", said)
                assert res["directions"][0]["found"], res["directions"]
            finally:
                shutil.rmtree(real)
                shutil.move(aside, real)
                agent.current_cwd = tmp

        def t_pushed_verdict_line():
            # 要寫判定的那一項寫成立：出處要對到行（框架討論紀錄第 4 節〈f6 量完之後〉）——只寫整份 #編號 的交回、寫明要寫到寫著它的那一行；
            # 補上了照收（再判根據），還是只寫整份 #編號 的不算成立（回答沒通過核對）
            d = os.path.join(tmp, "vl_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            agent.current_cwd = d
            later = {"event": "08:01:47 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                     "known": ["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            g = {"guess": "amr_07 在讓 amr_08", "expect": "X_YIELD 寫 other=amr_08", "check": "事件", "target": "X_YIELD robot=amr_07"}
            back = "判定寫成立，出處卻沒有寫到行"

            def report(fix):
                def one(messages):
                    rid = re.findall(r"存檔 #(\d+)", "\n".join(m["content"] for m in messages if m["role"] == "user"))[-1]
                    refs = ["rosout.log:2"] if fix and back in messages[-1]["content"] else [f"#{rid}"]
                    return ds("report", answers=[(1, "answered", "amr_07 在讓停著的 amr_08", refs, "成立"), (2, "answered", "把 amr_08 開走", [])], reply="成立")
                return one
            try:
                for fix in (True, False):
                    fake = FakeChat(guess=[{"guesses": [g]}], session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"),
                                                                        fill(args='"INFO" .'), report(fix), report(fix)])
                    ollama.chat = fake
                    res = agent.investigate(later)
                    sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                    assert any(back in m for m in sent), ("只寫整份 #編號 的成立交回", sent[-1][-400:])
                    assert res["directions"][0]["found"] is fix, (fix, res["directions"])
                    assert fix or "成立，但回答沒通過核對" in res["reply"], res["reply"]
            finally:
                agent.current_cwd = tmp

        def t_cited_text():
            # 引用的行（框架討論紀錄第 2 節〈第 2 步補兩個缺口，與第三班找出的三個通用修正（定案）〉）：出處只寫整份 #編號時，回答文字裡寫的「檔名:行號」也算——
            # 程式讀得到的（交辦時給的行、讀過的結果）才算；以前只看出處，往下一層對不到引用的行、列不出下一站
            sess = domain_session.DomainSession(agent, agent.domain_registry())
            line = "rosout.log:2　08:01:41.000 [INFO] x.event：X_YIELD robot=amr_07 other=amr_08 kind=parked"
            job = {"items": ["amr_07 為什麼停了", "處理建議"], "steps": [], "cwd": pb_logs(), "given": [line],
                   "answers": [{"item": 1, "status": "answered", "refs": ["#1"], "text": "amr_07 在讓停著的 amr_08（rosout.log:2）；rosout.log:9 沒有寫"},
                               {"item": 2, "status": "answered", "refs": [], "text": "把 amr_08 開走"}]}
            assert sess.cited_lines(job) == [line], ("回答文字的 檔名:行號 也算、讀不到的不算", sess.cited_lines(job))

        def t_pushed_guess():
            # 列猜測、程式查證（框架討論紀錄第 2 節〈方向只留猜測、程式查證（定案）〉；2026-12-17 起是唯一的路，沒有開關）：手冊沒查到原因時，
            # 乾淨的 session 一次列猜測（存檔；有資源快照時列出有哪幾類；拿掉重複的、最多 GUESSES_MAX 個）；一個猜測一個查證——程式先照猜測的那一種查、
            # 查到的行加進那一次交辦的已知（可以直接引用），交辦只給猜測（子目標是查證它、不寫去哪查）；查證成立就停、回覆列查過的猜測；都沒成立
            # 請值班的人確認；列不出猜測照要查的那一題；手冊查到原因的不叫列猜測；沒對上手冊的也列猜測
            from agent_core import playbook
            from agent_core import pushed as pushed_mod
            from agent_core.config import GUESS_VERDICTS, GUESSES_MAX
            hb = os.path.join(tmp, "skills_system", "handbooks", "zz_guess.md")
            with open(hb, "w", encoding="utf-8") as f:
                f.write(pb_book)
            d = os.path.join(tmp, "guess_logs")
            shutil.copytree(pb_logs(), d, dirs_exist_ok=True)
            with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
                json.dump({"robots": [{"robot_id": "amr_08", "state": "parked"}]}, f, indent=1)
            mp = os.path.join(tmp, "skills_system", "maps", "zz_guess.md")
            os.makedirs(os.path.dirname(mp), exist_ok=True)
            with open(mp, "w", encoding="utf-8") as f:
                f.write("## 測試車\n- 是什麼：（測試）\n- 查法：（測試）\n- 資料：robots\n- 種類：state\n")
            agent.current_cwd = d
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            later = dict(push, known=["rosout.log:5　08:01:47.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"])
            g = [{"guess": "amr_08 停著擋路", "expect": "amr_08 的狀態是停著", "check": "事件", "target": "X_STATE robot=amr_08"},
                 {"guess": "amr_08 被取消", "expect": "amr_08 自己的 log 有取消", "check": "對象的 log", "target": "amr_08"},
                 {"guess": "amr_08 在資源裡是停著", "expect": "資源快照裡 amr_08 是 parked", "check": "資源", "target": "amr_08"},
                 {"guess": "多的一個", "expect": "—", "check": "無", "target": ""}]
            store = JobStore(os.path.join(tmp, "logs", "domain_jobs"))
            try:
                # 第 1 個：回答了、判定是不成立（寫了不成立也是回答）——不算成立，換下一個；後面兩個照預設查不到、沒有判定
                fake = FakeChat(guess=[{"guesses": [g[0], g[0]] + g[1:]}],
                                session=[ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "answered", "amr_08 那時是 STANDBY，但沒有擋到 amr_07", ["rosout.log:1"], "不成立"),
                                                               (2, "answered", "看 amr_07 自己的 log", [])], reply="不成立")])
                ollama.chat = fake
                res = agent.investigate(later)
                judged = [r for c in fake.calls if c["role"] == "session" for r in c["format"]["properties"]["answers"]["items"].get("anyOf", [])
                          if "verdict" in r["properties"]]
                assert judged and all(r["properties"]["item"]["enum"] == [1] and r["properties"]["verdict"]["enum"] == list(GUESS_VERDICTS)
                                      for r in judged), ("只有第 1 項要寫判定", judged[:1])
                calls = [c for c in fake.calls if c["role"] == "guess"]
                assert len(calls) == 1, "列一次猜測"
                row = calls[0]["format"]["properties"]["guesses"]
                look, skip = [x["properties"] for x in row["items"]["anyOf"]]
                assert row["maxItems"] == GUESSES_MAX and list(look) == ["guess", "expect", "target", "check"], ("先寫要查的字、再寫哪一種", row)
                assert look["check"]["enum"] == list(playbook.CHECKS) and look["target"]["minLength"] == 1, ("要查就要寫字", look)
                assert skip["check"]["enum"] == [playbook.NO_CHECK] and skip["target"]["maxLength"] == 0, ("寫了字就不能說不查", skip)
                shown = "## 測試車\n- 是什麼：（測試）\n- 查法：（測試）\n- 資料在哪：推來那一刻的資源監控快照（resources.json）的 robots，1 筆\n- 種類：state（這一次：parked 1）"
                assert "【資料地圖】" in calls[0]["messages"][-1]["content"] and shown in calls[0]["messages"][-1]["content"], ("列猜測附上地圖", calls[0]["messages"][-1]["content"][-900:])
                assert [(t["n"], t["question"], t["checked"], t["verdict"], t["found"]) for t in res["directions"]] == \
                    [(1, g[0]["guess"], 1, "不成立", False), (2, g[1]["guess"], 1, None, False), (3, g[2]["guess"], 1, None, False)], \
                    ("拿掉重複的、最多 3 個；回答了但判定不成立的不停、都沒成立查完", res["directions"])
                saved = json.load(open(os.path.join(tmp, "logs", "plan_jobs", res["plan"], "job.json"), encoding="utf-8"))
                assert saved["kind"] == "guess" and saved["guesses"] == g[:3], saved
                jobs = [store.load(t["job"]) for t in res["directions"]]
                assert jobs[0]["goal"] == "查證這個猜測：amr_08 停著擋路" and jobs[0]["items"][0] == "amr_07 為什麼停了——是不是因為：amr_08 停著擋路", \
                    ("給人看的項目只有問題與猜測", jobs[0]["items"])
                assert "【這一次查證的猜測】第 1 個：amr_08 停著擋路" in jobs[0]["question"] and "【這一次查的方向】" not in jobs[0]["question"], jobs[0]["question"][-500:]
                assert "【程式查證】猜測 1（事件 X_STATE robot=amr_08）：" in jobs[0]["question"] and any(x.startswith("rosout.log:1　") for x in jobs[0]["given"]), \
                    ("程式查到的加進已知、可以直接引用", jobs[0]["given"])
                assert any(x.startswith("robot_amr_08.log:1　") for x in jobs[1]["given"]), ("對象的 log 查到的也可以引用", jobs[1]["given"])
                assert "robots：robot_id=amr_08 state=parked" in jobs[2]["question"] and "猜測 1" not in jobs[2]["question"], "每一個猜測只放自己查的"
                assert all("【資料地圖】" in j["question"] and shown in j["question"] for j in jobs), "查證的問題也附上地圖"
                assert "1. amr_08 停著擋路（應該看得到：amr_08 的狀態是停著；程式查：事件 X_STATE robot=amr_08，查到 1 筆）——不成立" in res["reply"], res["reply"]
                assert "2. amr_08 被取消（應該看得到：amr_08 自己的 log 有取消；程式查：對象的 log amr_08，查到 1 筆）——沒有判定" in res["reply"], res["reply"]
                row = dict(g[0], n=1, checked=0, already=2, verdict="成立", found=True)
                assert pushed_mod._guess_row(row).endswith("程式查：事件 X_STATE robot=amr_08，查到的 2 筆已經在已知裡）——成立"), \
                    ("查到的都已經在已知裡：不寫成查過、沒有", pushed_mod._guess_row(row))
                assert pushed_mod._guess_row(dict(row, found=False)).endswith("——成立，但回答沒通過核對") and \
                    pushed_mod._guess_row(dict(row, verdict=None, found=False)).endswith("——沒有判定"), "判定成立、回答沒過核對；沒有判定"
                tail = res["reply"].split("【請值班的人確認】")[-1]
                assert "【請值班的人確認】" in res["reply"] and "- amr_08 被取消（如果是真的，應該看得到：amr_08 自己的 log 有取消）" in tail, ("都沒成立：請值班的人確認", res["reply"])
                # 交給值班的人：只列查過的猜測與應該看得到什麼，不印最後那一個沒成立的回答與建議（框架討論紀錄第 4 節〈f9 量完之後〉的戊1）
                assert "是不是因為：" not in res["reply"] and "處理建議：" not in res["reply"], ("交給值班的人不印沒成立的回答與建議", res["reply"])
                # 第 1 個猜測查證成立：停、回覆放它的回答，不請值班的人確認
                fake = FakeChat(guess=[{"guesses": g[:2]}],
                                session=[ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "answered", "amr_08 變成 STANDBY 停著，擋住 amr_07", ["rosout.log:1"], "成立"),
                                                               (2, "answered", "把 amr_08 開走", [])], reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(later)
                assert [(t["n"], t["found"]) for t in res["directions"]] == [(1, True)], res["directions"]
                assert "——成立" in res["reply"] and "【請值班的人確認】" not in res["reply"] and "擋住 amr_07" in res["reply"], res["reply"]
                # 列不出猜測：照要查的那一題交辦一次
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(later)
                assert len(res["directions"]) == 1 and res["directions"][0]["question"] == later["ask"] and "【查過的猜測】" not in res["reply"], res["directions"]
                # 手冊查到原因：照舊（原因程式說），不叫列猜測
                fake = FakeChat()
                ollama.chat = fake
                res = agent.investigate(push)
                assert not [c for c in fake.calls if c["role"] == "guess"] and "【原因】" in res["reply"], "手冊查到原因的照舊"
            finally:
                os.remove(hb)
                os.remove(mp)
                agent.current_cwd = tmp
            fake = FakeChat()
            ollama.chat = fake
            agent.investigate(dict(later, event="08:01:47 x.event：X_OTHER robot=amr_07"))
            assert [c["role"] for c in fake.calls if c["role"] in ("guess", "book")] == ["guess"], "沒對上手冊：列猜測（只有這一條路，沒有開關）"

        def t_pushed_book_check():
            # 手冊說錯原因（待辦 #76；框架討論紀錄第 2 節〈f2 量完之後（定案）〉、第 4 節〈手冊說錯原因〉）：手冊查到原因時，乾淨的 session
            # 先核對已知的行跟手冊的說法對不對得上——對得上照舊（原因程式照手冊說、只問建議）；對不上：它寫的原因當成一個猜測，程式先查、交辦查證，
            # 判定成立而且回答過了核對：【原因】照手冊寫，查到的放【核對手冊】（甲：不換掉手冊的說法、程式不寫「對不上」，f3 的 B2 讀錯手冊也被換掉）；
            # 不成立照手冊、只問建議，回覆另外寫一行；每一件手冊查到原因的都核對（沒有開關）
            from agent_core.config import BOOK_MATCH
            hb = os.path.join(tmp, "skills_system", "handbooks", "zz_book.md")
            with open(hb, "w", encoding="utf-8") as f:
                f.write(pb_book)
            mp = os.path.join(tmp, "skills_system", "maps", "zz_book.md")
            os.makedirs(os.path.dirname(mp), exist_ok=True)
            with open(mp, "w", encoding="utf-8") as f:
                f.write("## 測試車\n- 是什麼：（測試）\n- 查法：（測試）\n- 資料：robots\n")
            agent.current_cwd = pb_logs()
            push = {"event": "08:01:45 x.event：X_STOP robot=amr_07 reason=wait", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:3　08:01:45.000 [INFO] x.event：X_STOP robot=amr_07 reason=wait"], "facts": ""}
            other = {"match": "對不上", "guess": "amr_08 收到取消、停在原地", "expect": "amr_08 自己的 log 有取消", "check": "對象的 log", "target": "amr_08"}
            store = JobStore(os.path.join(tmp, "logs", "domain_jobs"))
            cause = "【原因】手冊查到的（程式照手冊寫的，AI 不改）：\n〈停住：讓路〉（測試）"

            def told(q):    # 查證、往下一層的工作單只寫手冊說的，不說它就是這一次的原因（框架討論紀錄第 4 節〈f9 量完之後〉的乙1）
                return "【手冊說的原因】" in q and "〈停住：讓路〉（測試）" in q and "就是這一次的原因" not in q
            try:
                # 對得上：照舊（只問處理建議），回覆多一行核對的結果
                fake = FakeChat(book=[{"match": "對得上", "guess": "", "expect": "", "target": "", "check": "無"}])
                ollama.chat = fake
                res = agent.investigate(push)
                book = [c for c in fake.calls if c["role"] == "book"]
                assert len(book) == 1 and not [c for c in fake.calls if c["role"] == "guess"], "手冊查到原因：核對一次、不列猜測"
                user = book[0]["messages"][-1]["content"]
                assert "〈停住：讓路〉（測試）" in user and "把 amr_08 開走（它 STANDBY）" in user and "robot_amr_08.log:1　" in user, \
                    ("核對的那一則附手冊的原因、這一次對上的做法與查到的行", user)
                assert book[0]["format"]["properties"]["match"]["enum"] == list(BOOK_MATCH), book[0]["format"]
                items = fake.session_msgs(0)[-1]["content"].split("【要回答的項目】")[1].split("【")[0]
                assert "處理建議" in items and "是不是因為" not in items, ("對得上：只問處理建議", items)
                assert cause in res["reply"] and "【核對手冊】查到的行跟手冊的說法對得上" in res["reply"], res["reply"]
                assert res["recheck"]["match"] == "對得上" and res["recheck"]["found"] is False, res["recheck"]
                saved = json.load(open(os.path.join(tmp, "logs", "plan_jobs", res["recheck"]["job"], "job.json"), encoding="utf-8"))
                assert saved["kind"] == "book_check" and saved["match"] == "對得上", saved
                # 對不上、查證成立：【原因】照手冊，【核對手冊】放查到的那一句與查證的回答；不再只問建議；跟其他猜測一樣往下一層一次
                # （框架討論紀錄第 4 節〈f9 量完之後〉的乙1：查證與往下一層的工作單只寫手冊說的，不說手冊的原因就是這一次的原因）
                fake = FakeChat(book=[other], pick=[{"pick": "own", "reason": "還沒說 amr_08 為什麼收到取消"}],
                                session=[ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "answered", "amr_08 收到取消，停在原地", ["robot_amr_08.log:1"], "成立"),
                                                               (2, "answered", "重新派 amr_08 的工作", [])], reply="找到了"),
                                         ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "not_found", "沒有更早的紀錄", [], "查不到"), (2, "answered", "重新派 amr_08 的工作", [])],
                                            reply="查不到")])
                ollama.chat = fake
                res = agent.investigate(push)
                jobs = [store.load(t["job"]) for t in res["directions"]]
                assert len(jobs) == 1 and jobs[0]["items"][0] == "amr_07 為什麼停了——是不是因為：amr_08 收到取消、停在原地", ("查證那一個原因", res["directions"])
                assert "【資料地圖】" in jobs[0]["question"], "查證附上地圖"
                assert told(jobs[0]["question"]), ("查證另提的原因：工作單只寫手冊說的", jobs[0]["question"][-900:])
                assert res["deeper"] and res["deeper"]["job"], ("查證成立：往下一層", res["deeper"])
                deep = store.load(res["deeper"]["job"])
                assert told(deep["question"]), ("往下一層的工作單也只寫手冊說的", deep["question"][-900:])
                assert "【往下一層】" in res["reply"] and "自己找（還沒說 amr_08 為什麼收到取消）；往下查的判定：查不到——照查證成立的回答" in res["reply"], \
                    ("核對手冊另提的原因查證成立：跟其他猜測一樣往下一層一次", res["reply"])
                assert res["recheck"]["found"] is True and cause in res["reply"], ("查證成立也照手冊寫原因", res["reply"])
                assert "【核對手冊】這一次的紀錄另外查到的（核對時 AI 提出、程式查證成立；回答與出處在下面）：\n1. amr_08 收到取消、停在原地" in res["reply"] \
                    and "——成立" in res["reply"] and "重新派 amr_08 的工作" in res["reply"], res["reply"]
                assert "對不上" not in res["reply"] and "這一次的紀錄顯示" not in res["reply"], ("程式不說手冊對不上", res["reply"])
                assert "【請值班的人確認】" not in res["reply"], "查證成立不交給人"
                # 對不上、查證不成立：照手冊（只問處理建議），回覆另外寫一行
                # 照手冊只問建議的那一次有回答（建議由程式保證有答）：不能當成查證成立（f3 31b B2 第 1 次換掉了【原因】、寫成查證成立）
                fake = FakeChat(book=[other], session=[ds("domains", domains=["repo_analysis"]),
                                                       ds("report", answers=[(1, "answered", "amr_08 的 log 寫收到取消，可是不是這一次", ["robot_amr_08.log:1"], "不成立"),
                                                                             (2, "answered", "看 amr_07 的 log", [])], reply="不成立"),
                                                       ds("domains", domains=["repo_analysis"]),
                                                       ds("report", answers=[(1, "answered", "照手冊把 amr_08 開走", [])], reply="建議")])
                ollama.chat = fake
                res = agent.investigate(push)
                assert res["recheck"]["found"] is False and res["recheck"]["verdict"] == "不成立", res["recheck"]
                assert cause in res["reply"] and "【核對手冊】核對時 AI 另外提了一個原因，查證沒有成立（照手冊）：" in res["reply"] and "——不成立" in res["reply"], res["reply"]
                assert "對不上" not in res["reply"], ("程式不說手冊對不上", res["reply"])
                assert "這一次的紀錄顯示" not in res["reply"] and "照手冊把 amr_08 開走" in res["reply"], ("查證不成立：不換手冊的說法，放只問建議的回答", res["reply"])
                last = store.load(res["directions"][-1]["job"])["items"]
                assert len(res["directions"]) == 2 and len(last) == 1 and "處理建議" in last[0], ("照手冊：最後只問處理建議", res["directions"], last)
                asks = [store.load(t["job"])["question"] for t in res["directions"]]
                assert told(asks[0]) and "【手冊查到的原因】（程式照手冊查的，就是這一次的原因" in asks[1] and "【手冊說的原因】" not in asks[1], \
                    ("查證另提的原因只寫手冊說的；沒成立、照手冊只問建議的那一次照舊說手冊的原因就是這一次的原因", asks[1][-600:])
                assert res["deeper"] is None, "查證沒有成立不往下一層"
            finally:
                os.remove(hb)
                os.remove(mp)
                agent.current_cwd = tmp

        def t_pushed_cite():
            # 引用的核對（框架討論紀錄第 2 節〈第 28 步：第 3 步量完之後（定案）〉的 1）：推來的事件的問題裡附上的紀錄（其他附上的、事件的意思）不算本來就有的字——
            # 回答寫到附上的紀錄裡的名稱，要在它引用的那幾行裡（以前整個問題都算，寫錯行也不擋）；已知（程式給的事實）照舊算本來就有的。照原文寫的「欄位=值」
            # 在讀過的結果裡有、引用的行裡沒有，也交回（以前只有字母的不核對）；交回附上寫著它的那一行（程式從讀過的結果找）。寫著它的有好幾行時看不出是哪一行，
            # 照舊交回（只有一行的由程式直接補進出處：t_cite_fix）
            d = os.path.join(tmp, "cite_logs")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [100.000000000] [x.event]: X_OTHER robot=amr_09 mode=idle\n"
                        "[INFO] [101.000000000] [x.event]: X_CAUSE robot=amr_07 code=e42\n"
                        "[INFO] [102.000000000] [x.event]: X_STOP robot=amr_07\n"
                        "[INFO] [103.000000000] [x.event]: X_DONE robot=amr_08 reason=cancelled\n"
                        "[INFO] [104.000000000] [x.event]: X_CAUSE robot=amr_06 code=e7\n"
                        "[INFO] [105.000000000] [x.event]: X_DONE robot=amr_06 reason=cancelled\n")
            agent.current_cwd = d
            back = "不在你引用的那幾行裡"
            try:
                push = {"event": "08:01:42 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了",
                        "known": ["rosout.log:3　08:01:42.000 [INFO] x.event：X_STOP robot=amr_07"],
                        "facts": "【對象在這段時間的其他紀錄】\nrosout.log:2　08:01:41.000 [INFO] x.event：X_CAUSE robot=amr_07 code=e42"}

                def report(messages):
                    ref = "rosout.log:2" if back in messages[-1]["content"] else "rosout.log:1"
                    return ds("report", answers=[(1, "answered", "X_STOP 之前先有 X_CAUSE", [ref]), (2, "answered", "先處理 X_CAUSE 再復歸", [])], reply="找到了")
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"robot=" .'),
                                         report, report])
                ollama.chat = fake
                res = agent.investigate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert any("「X_CAUSE」" + back in m and "寫著它的那一行：rosout.log:2" in m for m in sent) and not any("「X_STOP」" + back in m for m in sent), \
                    ("附上的紀錄裡的事件寫錯行：交回；已知裡的照舊算有", sent[-1][-600:])
                assert "rosout.log:2" in res["answers"], ("改成對的行就收", res["answers"])

                def said_pair(messages):
                    ref = "rosout.log:4" if back in messages[-1]["content"] else "rosout.log:1"
                    return ds("report", answers=[(1, "answered", "amr_08 那一筆是 reason=cancelled", [ref]), (2, "answered", "看 amr_08 為什麼被取消", [])], reply="找到了")
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"robot=" .'),
                                         said_pair, said_pair])
                ollama.chat = fake
                res = agent.investigate(dict(push, facts="【其他】沒有附上 amr_08 的紀錄"))
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert any("「reason=cancelled」" + back in m and "寫著它的那一行：rosout.log:4" in m for m in sent), ("照原文寫的欄位=值不在引用的行裡：交回、附寫著它的那一行", sent[-1][-600:])
                assert "rosout.log:4" in res["answers"], res["answers"]
            finally:
                agent.current_cwd = tmp

        def t_pushed_given():
            # 已知與附上的紀錄可以直接當出處（框架討論紀錄第 2 節〈第 28 步：第 4 步量完之後（定案）〉）：推來的事件裡程式給的、附 檔名:行號 的行，沒有用工具
            # 讀過也可以引用（以前只認這個 session 讀過的結果：提示說已知可以直接引用，核對卻當成對不到，2.176 的連環退回）；核對照樣看引用的那一行——
            # 照原文寫的欄位=值在附上的行裡、引用的行裡沒有的，寫著它的只有那一行時程式直接補進出處（t_cite_fix）
            d = os.path.join(tmp, "given_logs")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [101.000000000] [x.event]: X_CAUSE robot=amr_07 code=e42\n"
                        "[INFO] [102.000000000] [x.event]: X_STOP robot=amr_07\n")
            agent.current_cwd = d
            back = "不在你引用的那幾行裡"
            try:
                push = {"event": "08:01:42 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了",
                        "known": ["rosout.log:2　08:01:42.000 [INFO] x.event：X_STOP robot=amr_07"],
                        "facts": "【對象在這段時間的其他紀錄】\nrosout.log:1　08:01:41.000 [INFO] x.event：X_CAUSE robot=amr_07 code=e42"}
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "answered", "08:01:41 先有 X_CAUSE code=e42，接著停下來", ["rosout.log:1", "rosout.log:2"]),
                                                               (2, "answered", "先處理 X_CAUSE 再復歸", [])], reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert len(sent) == 2 and not res["job"].get("problems"), ("已知與附上的行直接引用：不用讀過、一次就收", sent[-1][-600:])
                assert "> rosout.log:1：08:01:41.000 [INFO] x.event：X_CAUSE robot=amr_07 code=e42" in res["answers"], ("回覆附那一行", res["answers"])

                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]),
                                         ds("report", answers=[(1, "answered", "停下來之前那一筆是 code=e42", ["rosout.log:2"]), (2, "answered", "先查 e42 再復歸", [])],
                                            reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert not any(back in m for m in sent) and not res["job"].get("problems"), ("附上的行裡只有一行寫著：程式補進出處、不交回", sent[-1][-600:])
                assert "rosout.log:1（程式補上）" in res["answers"], ("回覆標出程式補上的出處", res["answers"])
            finally:
                agent.current_cwd = tmp

        def t_playbook_own_logs():
            # 對象自己的紀錄（往下一層列下一站時用，datamap.stops）：回答提到的對象（帶數字的名稱）在資料夾裡自己的 log（檔名寫著它），
            # 讀推來那一刻之前的最後 last 行；讀過的跳過、沒提到的對象不讀、最多 limit 份
            from agent_core import playbook
            from agent_core.config import OWN_LOG_LINES
            d = os.path.join(tmp, "own_logs")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [100.000000000] [x.event]: X_WAIT robot=amr_07 other=amr_09\n"
                        "[INFO] [102.000000000] [x.event]: X_STOP robot=amr_07\n")
            with open(os.path.join(d, "robot_amr_09.log"), "w", encoding="utf-8") as f:
                f.write("".join(f"[INFO] [{80 + k}.000000000] [task_agent]: 前進中（{k}）\n" for k in range(OWN_LOG_LINES + 2))
                        + "[WARN] [101.000000000] [task_agent]: amr_09 前方有東西，停車等候\n[INFO] [105.000000000] [task_agent]: 繼續前進\n")
            with open(os.path.join(d, "robot_amr_05.log"), "w", encoding="utf-8") as f:
                f.write("[INFO] [90.000000000] [task_agent]: 待命中\n")
            push = {"event": "08:01:42 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了",
                    "known": ["rosout.log:2　08:01:42.000 [INFO] x.event：X_STOP robot=amr_07"], "facts": ""}
            got = playbook.own_logs(d, "amr_07 在等 amr_09", push, set(), OWN_LOG_LINES, 3)
            assert [fn for fn, _ in got] == ["robot_amr_09.log"], got
            rows = got[0][1]
            assert len(rows) == OWN_LOG_LINES and rows[-1].startswith(f"robot_amr_09.log:{OWN_LOG_LINES + 3}　") and "繼續前進" not in " ".join(rows), \
                ("推來那一刻之前的最後 N 行", rows[-3:])
            assert playbook.own_logs(d, "等 amr_09", push, {"robot_amr_09.log"}, OWN_LOG_LINES, 3) == []
            assert [fn for fn, _ in playbook.own_logs(d, "等 amr_09 與 amr_05", push, set(), OWN_LOG_LINES, 1)] == ["robot_amr_05.log"]
            assert playbook.own_logs(d, "等 amr_07 讓路", push, set(), OWN_LOG_LINES, 3) == []

        def t_cite_clock():
            # 時間的兩種寫法（設計筆記 2.178）：工具讀到的 log 行寫秒數（ROS 2 的 [1795849921.630…]），推來的已知寫時:分:秒；AI 照已知的寫法寫時間、引用工具讀到的那一行，
            # 核對把那一行的秒數換算成時:分:秒（跟 playbook.line_text 同一種）一起比——以前在原文找不到「01.630」而交回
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
                push = {"event": f"{clock(1795849922.0)[:8]} x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了",
                        "known": [f"rosout.log:2　{clock(1795849922.0)} [INFO] x.event：X_STOP robot=amr_07"], "facts": "【其他】沒有附上別的紀錄"}
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"X_CAUSE" .'),
                                         ds("report", answers=[(1, "answered", f"{clock(1795849921.630312398)} 先有 X_CAUSE code=e42", ["rosout.log:1"]),
                                                               (2, "answered", "先處理 X_CAUSE 再復歸", [])], reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert not any("在出處的那幾段裡找不到" in m for m in sent) and not res["job"].get("problems"), \
                    ("照已知的寫法寫的時間：換算之後對得上就收", sent[-1][-600:])
            finally:
                agent.current_cwd = tmp

        def t_cite_seen():
            # 看得到的行都可以引用（設計筆記 2.178）：搜尋附的前後幾行（-C）收據沒記，AI 引用其中一行以前被當成對不到；那一行的原文出現在 AI 讀過的結果裡就算看過，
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
                push = {"event": "08:01:42 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了",
                        "known": ["rosout.log:3　08:01:42.000 [INFO] x.event：X_STOP robot=amr_07"], "facts": "【其他】沒有附上別的紀錄"}
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"X_STOP" . -C 1'),
                                         ds("report", answers=[(1, "answered", "停下來之前先有 X_CAUSE code=e42", ["rosout.log:2"]),
                                                               (2, "answered", "先處理 X_CAUSE 再復歸", [])], reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(push)
                sent = [c["messages"][-1]["content"] for c in fake.calls if c["role"] == "session"]
                assert not any("不在這個 session 的結果裡" in m for m in sent) and not res["job"].get("problems"), ("搜尋的前後幾行看到的行：收", sent[-1][-600:])
                assert "> rosout.log:2：[INFO] [101.000000000] [x.event]: X_CAUSE" in res["answers"], ("回覆附那一行", res["answers"])

                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"X_STOP|X_DONE" . -C 1'),
                                         ds("report", answers=[(1, "answered", "旁邊那一筆是 reason=cancelled", ["rosout.log:2"]), (2, "answered", "看 amr_08", [])],
                                            reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(push)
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
                push = {"event": "08:01:42 x.event：X_STOP robot=amr_07", "ask": "amr_07 為什麼停了",
                        "known": ["rosout.log:3　08:01:42.000 [INFO] x.event：X_STOP robot=amr_07"], "facts": "【其他】沒有附上別的紀錄"}
                fake = FakeChat(session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"robot=" .'),
                                         ds("report", answers=[(1, "answered", "停下來之前先有 X_CAUSE code=e42", ["rosout.log:1"]), (2, "answered", "先處理 X_CAUSE", [])],
                                            reply="找到了")])
                ollama.chat = fake
                res = agent.investigate(push)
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
            # 第一次回報：程式從回報找出還沒查清楚的地方、寫成具體的問句、照項目分組交回一次（框架討論紀錄第 55 輪；agent_core/gaps.py）；
            # 交回之後再回報照舊收（只交回一次）；寫不出問句的照舊直接收（其他項目，例：t_tool_flow 的 turns）；交回之後用到上限或模型沒有回覆時
            # 照最後一次回報收尾（第 55 輪的 R55a ②）
            from agent_core import gaps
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
                    seen["rid"] = re.findall(r"存檔 #(\d+)", "\n".join(str(m.get("content") or "") for m in msgs))[-1]
                    return ds("report", answers=[(1, "answered", "上限送到 SPEED_CAP_LOW", [f"#{seen['rid']}"])], reply=reply)
                return make
            q = "照 cfg/limits.py：SPEED_CAP_LOW 送到哪裡？"
            try:
                fake = FakeChat(main=[task("照 cfg/limits.py 查 SPEED_CAP_LOW 送到哪裡", ["送到哪裡？"]), say("好")],
                                session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"),
                                         fill(args="SPEED_CAP_LOW cfg/limits.py"), whole("第一次"), whole("第二次")])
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
                                     fill(args='"def alpha" pkg'), found])
            turn("pkg 裡的 alpha 定義在哪個檔案的第幾行？", fake)
            job = last_job()
            assert [p["domains"] for p in job["picks"]] == [["robotics_infra"], ["repo_analysis"]], job["picks"]
            assert job["picks"][1].get("via") == "skill" and job["picks"][1].get("skill") == "search_text", job["picks"][1]
            assert [s["skill"] for s in job["steps"]] == ["search_text"] and job["status"] == "done", (job["steps"], job["status"])
            shown = fake.session_msgs(2)[-1]["content"]
            assert "照改選領域處理" in shown and "【技能清單】" in shown and "【參數表單】search_text（工具）" in shown, shown[:600]
            assert shown.index("【技能清單】") < shown.index("【參數表單】"), "清單在前、表單接在後面"
            assert not [b for b in job["blocked"] if "技能清單裡沒有" in b["why"]], job["blocked"]

            fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]), say("好")],
                            session=[ds("domains", domains=["robotics_infra"]), ds("skill", domains=["repo_analysis"], skill="station_lookup"),
                                     ds("skill", skill="search_text"), fill(args='"def alpha" pkg'), found])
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

        def t_same_context():
            # 「一模一樣」連同執行時的狀態比（設計筆記 2.140：以前只比技能與參數，換了容器同樣的指令被擋、交回別的容器的結果）：
            # 目標容器換了照樣執行、狀態一樣的照舊擋
            saved = agent.target_container

            def moved(messages):
                agent.target_container = "box_b"            # 跟 docker_open 換了目標容器一樣
                return ds("skill", skill="search_text")
            fake = FakeChat(main=[task("在 pkg 找 alpha 定義在哪", ["alpha 定義在哪個檔案的第幾行"]), say("好")],
                            session=[ds("domains", domains=["repo_analysis"]), ds("skill", skill="search_text"), fill(args='"def alpha" pkg'),
                                     moved, fill(args='"def alpha" pkg'), ds("skill", skill="search_text"), fill(args='"def alpha" pkg'),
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
                         ("回覆的欄位順序（主 session 的 action 最後；領域 session 照說明的順序）", t_reply_order), ("擋領域的工具與有骨架的技能", t_gate),
                         ("主 session 把領域的名稱當技能：說明要交辦；看到的字不寫識別名稱", t_domain_named),
                         ("交辦的核對", t_task_checks), ("交辦的每一項是使用者的原話（核對、帶到領域 session、追問時用之前的訊息）", t_quote),
                         ("領域 session 用工具：選領域、技能清單、結果、回報、主 session 照項目回答", t_tool_flow),
                         ("評測的紀錄（domain_calls）", t_tool_records),
                         ("有骨架的技能：合約、執行、一模一樣的不執行", t_composite),
                         ("路徑的一段混了說明的字或萬用字元：只留原文裡的名稱、結果裡寫明", t_path_names),
                         ("參數表單：抄到程式的標題照樣核對、重填還是沒過回到選技能", t_form),
                         ("參數表單：值對得上原文的不擋（值本身在原文裡、大小寫、預設值、工作目錄的絕對路徑）、編的與翻譯的照舊交回、"
                          "預設值配寫著別的名稱的 quote 交回", t_grounded),
                         ("參數表單：原文沒有的搜尋字，要搜的範圍裡有才收（出處寫範圍）、範圍裡沒有的與自己選的檔名寫法照舊交回", t_scope),
                         ("參數表單：要讀的那一份只寫了上層、或上層與名稱寫在同一段，照原文的「<a> 的 <b>」找到剛好一份才換（找不到、好幾份照舊）", t_doc_of),
                         ("工具的參數表單：args 寫成 JSON、照抄佔位符、填「[]」的交回重填；說明不出現 \"\"、照抄的「args:」拿掉、api_query 每一行最多一個可以不寫的位置", t_form_tool),
                         ("照抄的寫法程式清掉：包住整段的引號（〈語法〉本來就加雙引號的不拆）、工具名稱後面的「()」、結尾不成對的引號與逗號", t_args_copied),
                         ("模型的服務因為一直重複同一段中止：重試的提醒寫明原因（工具的表單：不用參數時留空）；表單兩次都沒填成回到選技能", t_repeat_abort),
                         ("有骨架的技能的彙整：程式照收據算的數量存成 #編號、總數照它寫就過核對", t_totals),
                         ("出處寫有骨架的技能的彙整：核對連同同一步的其他結果（名稱在節點的結果裡不交回、都沒有的照舊交回、不是彙整的 #編號只看那一份）", t_totals_sources),
                         ("回退換技能", t_composite_switch),
                         ("路徑有好幾個交回決定、0 筆照實交回", t_composite_need_and_empty), ("狀態與上限", t_states_limits),
                         ("技能或輪數用到上限、還沒回報過：交回一次請它照做到的回報（這一輪只能回報）、回報照舊核對、帶回主 session；"
                          "沒過核對的標出來不再交回；回覆不是 JSON 照做到的收尾", t_cap_report),
                         ("模型的硬限制（e4b）：好幾個檔案裡的數量在這一回合第一次動手（主 session 的工具或交辦）之前先問使用者"
                          "（否＝那個動作與之後的工具、交辦都不執行、照實說；是＝執行那個動作、同一回合不再問；Web 同意執行之後的工具也問）、"
                          "用完技能的上限改成做不完（不請它回報、同一回合不再交辦）、26b 照舊、評測另記 limit_asks", t_model_limits),
                         ("領域的工具回連不到正在跑的系統：那個領域這一次交辦拿掉、交回重選、再選擋下、schema 不列、程式要的重選不算上限；別的錯誤照舊", t_domain_unreachable),
                         ("ROS 節點的參數與預設值：node_params 列出 C++ 與 Python 節點宣告參數的那幾行", t_node_params), ("確認關卡", t_guard), ("確認關卡寫出之前做過同樣的動作（領域 session 的說明與交回主模型的文字）", t_guard_previous_domain), ("使用者這一句話裡拒絕過的技能：換參數再選不再問、記成拒絕；查詢照常執行；同一回合再交辦也不問；下一句話照常問", t_denied_again), ("派工單的參數解析就錯時確認關卡不問（腳本自己會拒絕）", t_guard_parse_error), ("長的結果照舊提煉", t_long_output), ("再交辦帶著上一次的經過", t_previous),
                         ("主 session 依報告回答的核對", t_main_check), ("依報告回答漏了報告的編號與數字：交回修一次", t_kept),
                         ("回答的文字寫了存檔的 #編號：交回修一次（回報與主 session 的回答；使用者自己寫了的、查不到的原因不擋）", t_archive_id),
                         ("要建議的項目：別的項目查到了，回報與主 session 的回答都不收「查不到」、交回一次；都查不到、問程式怎麼處理（事實）的照收；"
                          "答到時不要求出處（寫了的照樣核對寫法）", t_advice),
                         ("沒有交辦直接回答：使用者列了編號的項目時核對每一項都答了，漏了交回一次、交回過照收；縮排的編號、沒有編號的問題不核對", t_direct_items),
                         ("系統推來的事件：不經過主 session、程式直接交辦（要查的那一題與處理建議）、回覆由程式組（已知照原文）、AI 答的那幾行另外交回；"
                          "附上已知時建議由程式保證有答（schema 只給 answered、字開頭寫查不到交回）；確認關卡照 answer 回答；沒有要查的那一題不叫模型", t_pushed),
                         ("排查手冊：一份人看得懂的 .md（查法表與建議表）、通用的骨架照表查（對上事件、推來的那一刻之前的行、後面的列用前面記下的值、條件沒對上不查）、"
                          "建議有條件的對上了＝查到原因；寫錯指出哪一節哪一列；技能書裡的手冊每一節都讀得懂、代碼都有模擬事件的說明", t_playbook),
                         ("建議表的四欄：種類是做、查（固定）、查（開放），怎麼做照種類讀（查哪裡的寫法；範圍、查到、最多幾步、技能；動手前、步驟、做完核對）、"
                          "值照記下的填好；給人的建議與查到原因只看做；選項照順序編號（S1…）；舊的兩欄讀成做、結果不變；寫錯指出哪一列", t_playbook_options),
                         ("系統推來的事件先照手冊查：查到的行加進已知（回覆看得到）、附上的拿掉重複的；查到原因時不列猜測、問題附建議；沒查到原因列猜測；"
                          "沒有對上的手冊也列猜測", t_pushed_playbook),
                         ("已知的照手冊說：手冊查到原因時問題附上那一節的說明、只問處理建議、回覆先放程式寫的【原因】（說明與對上的做法）；"
                          "沒查到原因照舊問兩項、沒有【原因】", t_pushed_known),
                         ("列猜測的程式查證：事件（代碼與 欄位=值）、對象的 log 照手冊的查法；資源快照裡每一個字都對上的項目（值或類別名稱）附 檔名:行號、"
                          "空的欄位不列、超過上限寫還有幾項；整串對不到時快照裡沒有的字不用、剩下的再查（寫明）；沒有快照寫明；無、看不懂的不查", t_playbook_check),
                         ("資料地圖：一種東西一節、寫錯指出哪一節；給模型看的那一份資料換成在哪、種類附這一次的值與筆數、依據、同一次與寫法不給；沒有地圖是空的；"
                          "同一個程式、同一次寫的欄位值一樣的兩行是同一次處理", t_datamap),
                         ("技能書裡的資料地圖每一節都讀得懂、關係連到有的節、清單是資源監控快照有的", t_datamap_real),
                         ("知識拓樸與手冊照調度系統的事件字典：地圖與手冊寫的代碼都在字典、都使用中，手冊篩的欄位每一種代碼都有、記下的至少一種有，"
                          "地圖同一次的欄位有好幾種事件帶著；流程卡的代碼在字典、每一步連得到對象或重複那一節、有一步同時帶著兩個、"
                          "名字與計畫的欄位那一種事件有、一輪叫得出名字；字典沒有的、已移除的代碼與事件沒有的欄位、連不到的步驟會擋", t_dictionary_real),
                         ("流程卡（假的第二個系統）：跟著對象、一樣東西一輪；後面的步驟往前走、到過的又出現退回並記一次、沒到過的晚到只補時間；"
                          "不是步驟的 WARN 記成出事（帶著等級）；名字那一格不算；別的對象不算；走到最後一步或結束的紀錄就停（帶著那一筆的欄位）；"
                          "計畫照卡寫的那一格（字、清單、空的）；寫錯指出哪一節哪一步（名字、計畫看不懂、一輪沒有重複）；"
                          "對象、重複、一輪在地圖沒有欄位連到它時指出", t_flowcards),
                         ("讀服務的事件資料庫（假的第二個系統）：照讀法組查詢（名稱加引號、值當參數、每次都帶時間範圍與筆數上限），讀到的換成標準的七欄；"
                          "讀滿了接著讀、問到不滿才停；帶著某個值的第一筆；某幾種代碼往前看的範圍裡全部（新的在前、讀滿了接著往前讀，沒有代碼不查）；照時間再照編號排；"
                          "連線設定檔的名稱可以用環境變數換；寫錯的讀法指出哪裡；技能書的讀法檔讀得懂", t_eventdb),
                         ("位置（假的第二個系統：倉庫，欄位名、編號、路段的寫法都不一樣）：照讀法與字典寫出一樣格式的句子——停在、到了、在路上、"
                          "停在路段上（未確認）、定位不到、沒有位置、離線；值照字典說、數字帶單位、指到點的寫點；只說讀法檔說的區域、區域裡幾台；"
                          "附近的區域只在停著時量、超過距離不說；手上的工作與就在要去的那一點；拓樸沒有的、字典沒有的照實寫並列出來；"
                          "追蹤用的簡短位置（點只寫名字）與點的名字；寫錯的讀法指出哪裡（要寫 state.age，可以空）；技能書的讀法檔讀得懂", t_places),
                         ("狀態記憶（假的第二個系統）：還沒讀到、讀不到、太舊、即時狀態沒有這一台都照實說，不拿舊的當現在（讀不到時舊的照樣變舊）；"
                          "資料的時間是讀到的時間減掉資料多舊（沒有這一欄、值不對當成剛讀的）；位置那一段照簡短的位置、離線照寫", t_livestate),
                         ("追蹤（假的第二個系統：倉庫的訂單與推車）：「/track」「追蹤」後面那一段照名字、編號開頭、名字裡有對，好幾個列出來"
                          "（還沒結束的只有一個就是它）、對不到交回；只留帶著這一張或它的貨品的紀錄；進度照卡寫（做完的一輪收成一格、退回幾次、"
                          "等了多久、走完一輪寫下一步、車在哪），變了才寫新的一則；出事、完成、結束各說一次；狀態記憶太舊照實說；"
                          "重新開從存檔接著讀、送過的不再送；沒有在追不讀網頁、不留狀態記憶；之後又收、出了 300 張照樣對得到", t_tracking),
                         ("追蹤放進網頁（假的第二個系統，照讀法檔的 track 一節建）：/track 對到好幾張列按鈕（程式寫的字、最多幾顆）、點了開始；"
                          "網頁讀的那一則跟存檔只差等了幾秒、通知照存檔；AI 回答到一半時照樣讀得到、進度照樣變；對不到照實說或交回一般的對話；"
                          "追蹤的字不進 AI 的對話紀錄；重新開接著追、送過的不再送；停了不讀不寫、重新開不接；網頁每 1 秒讀、通知只顯示一次；"
                          "無頭的 Chrome 真的開網頁（沒有 Chrome 略過）：一包一則照讀到的更新、按鈕、點了開始、停止、重新整理不重複、對不到照實說", t_tracking_web),
                         ("列猜測、程式查證（唯一的路）：列一次猜測（存檔、附上資料地圖、拿掉重複的、最多 GUESSES_MAX 個）、一個一個查證（程式先查、"
                          "查到的加進那一次的已知、只給猜測）、成立就停、都沒成立請值班的人確認；列不出照要查的那一題；手冊查到原因的不列；沒對上手冊的也列（唯一的路）", t_pushed_guess),
                         ("手冊說錯原因（手冊查到原因時，每一件都核對）：先核對查到的行跟手冊的說法對不對得上；對得上照舊；對不上的原因當成猜測去查證，成立：原因照手冊寫、查到的放【核對手冊】（不寫對不上），不成立照手冊並寫一行", t_pushed_book_check),
                         ("往下一層的下一站：查證成立的回答引用的行提到的對象照地圖的關係認（事件的欄位、快照那一行的欄位、工具讀到的原文也認），列自己的紀錄與快照那一筆；"
                          "給過的行不再列、沒有新行的不列、最多 limit 個；管這種事件的節不列（推來之前改了什麼已經在已知）；沒有地圖是空的", t_datamap_stops),
                         ("往下一層（有地圖）：查證成立之後問一次原因還是經過（下一站、這就是原因、自己找），選了下一站查到的行加進已知、再交辦一次；"
                          "每個下一站附上程式先查到的行；成立用往下一層的回答、查不到照查證成立的回答；回覆多【往下一層】；沒有地圖不問", t_pushed_guess_deeper),
                         ("推來之前改了什麼：從推來的那一行出發，地圖「影響」寫著它的節推來之前的最後幾筆（整頁存檔只列改了的、沒有前一次列那個程式的參數）、"
                          "設定頁現在的值、沒有紀錄的節寫一行；已知裡有的不再列；推來那一刻取已知裡時間對得上的那一行；沒有地圖、不歸任何一節管是空的", t_datamap_changes),
                         ("推來之前改了什麼放進已知：列猜測、查證的交辦都看得到、回答可以直接引用；附上的紀錄拿掉重複的行；沒有地圖照舊", t_pushed_changes),
                         ("判根據：查證成立之後只看第 1 項引用的行（推來的那一行、建議引用的、查證的說法不給；改動標出來、寫程式算的方向，推來之後的行"
                          "標出來、選不到），先寫哪一行、怎麼想，再寫哪一種（照行分開寫）；有一行寫著、改了之後比較早或比較常才算，其他換下一個猜測、回覆寫明"
                          "（沒有說明、看不出舊值的寫明照什麼判的）；只引用推來的那一行或都在推來之後不叫不算；寫的行不在推來之前的引用行裡不算；判不了不擋；"
                          "往下一層一樣判；跟推來的那一行同一次處理記的（同一個程式、同一個編號）算推來的那一刻；推來的時候附了事件的說明的，"
                          "給看的行下面附上（同一種只附一次，改動那一行也附、算系統寫了說明；事件表匯出的一列也照代碼認）", t_pushed_basis_check),
                         ("判定寫成立：出處要對到行——只寫整份 #編號 的交回，補上照收、沒補的不算成立", t_pushed_verdict_line),
                         ("引用的行：出處只寫整份 #編號時，回答文字裡寫的 檔名:行號 也算（程式讀得到的才算）", t_cited_text),
                         ("照一個查（固定）的選項查：推來的那一刻之前的最後 N 行／筆、已經在已知裡的不重複（寫明幾行）、都沒有寫查過、沒有", t_playbook_look),
                         ("推來的事件的選：手冊有查的選項時程式先試查、只給有新行的（寫明幾行）、AI 一次選一個（編號、可以回答了、自己找）、程式照選項查、"
                          "新的行加進已知、回覆列查過的建議；自己找列猜測、選不出來照現在的路；都沒有新行、沒有查的選項或沒對上手冊不叫選", t_pushed_pick),
                         ("引用的核對：推來的事件附上的紀錄不算本來就有的字（寫到要在引用的行裡；已知照舊算有）；照原文寫的欄位=值在讀過的結果裡有、"
                          "引用的行裡沒有也交回", t_pushed_cite),
                         ("推來的事件裡程式給的行（已知與附上的紀錄，附 檔名:行號）沒有用工具讀過也可以當出處、回覆附那一行；核對照樣看引用的那一行，"
                          "照原文寫的欄位=值在附上的行裡、引用的行裡沒有的交回並附寫著它的那一行", t_pushed_given),
                         ("對象自己的紀錄（往下一層列下一站用）：回答提到的對象自己的 log，推來那一刻之前的最後幾行；讀過的、沒提到的不讀、最多幾份", t_playbook_own_logs),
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
                          "一樣多不認；換成 #N 原文第 k 行，核對、報告的原文、判根據都讀得到", t_result_rows),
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
