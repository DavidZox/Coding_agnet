"""內建的指令：「/」選單的指令（SLASH_COMMANDS）、/menu 的說明文字、handle_slash_command。「/<技能名> <參數>」直接叫技能不在這裡
（agent_core/execution/direct.py、flows.direct_turn；技能的名字不能跟這裡的指令撞到，evals/chat/selftest.py 的 t_direct 擋）。
「/check」（定期檢查，agent_core/background/checks.py）也在這裡：程式列每一項與最後一次的結果、「/check now <名字>」馬上看一次、「/check add」打開「定期檢查」那一頁的
新增一項（同一組按鈕；③b 後半），不叫 AI。"""
from agent_core.background import track
from . import params
from .state import agent, clear_pending, state


# 「/」選單裡的指令（可以直接叫的技能另由 agent.direct_catalog() 提供）。args=True：選了只填進輸入框，等人接著打。
SLASH_COMMANDS = [
    {"cmd": "/clear", "desc": "清空這段對話，重新開始（在追的工作包不受影響）", "group": "對話"},
    {"cmd": "/compress", "desc": "現在就把前面的對話整理成摘要", "group": "對話"},
    {"cmd": "/objective set ", "desc": "設一個目標，一直提醒 AI（後面接內容）", "group": "對話", "args": True},
    {"cmd": "/objective show", "desc": "看現在的目標", "group": "對話"},
    {"cmd": "/objective clear", "desc": "拿掉目標", "group": "對話"},
    {"cmd": "/menu", "desc": "怎麼用、每個指令做什麼", "group": "說明與查看"},
    {"cmd": "/skills", "desc": "可以直接叫的技能與用法", "group": "說明與查看"},
    {"cmd": "/trajectory", "desc": "這次用過哪些技能、成功或失敗", "group": "說明與查看"},
    {"cmd": "/check", "desc": "定期檢查：每一項看什麼、多久一次、最後一次的結果（程式，不叫 AI）", "group": "說明與查看"},
    {"cmd": "/check now ", "desc": "定期檢查的那一項馬上看一次（後面接名字；只有一項可以不寫）", "group": "說明與查看", "args": True},
    {"cmd": "/check add", "desc": "定期檢查新增一項：打開「定期檢查」那一頁的新增一項，用點的（程式列的按鈕，不叫 AI）", "group": "說明與查看"},
    {"cmd": "/auto on", "desc": "查到的結果自動接著用（跟左側的「自動接續」是同一個）", "group": "開關"},
    {"cmd": "/auto off", "desc": "每一步的結果先問你要不要用", "group": "開關"},
    {"cmd": "/hybrid on", "desc": "每一步先問你；說不用的，也讓 AI 知道、接著做", "group": "開關"},
    {"cmd": "/hybrid off", "desc": "關掉上面那個", "group": "開關"},
    {"cmd": "/summarize on", "desc": "查到的太長時，先請 AI 挑出重點（預設）", "group": "開關"},
    {"cmd": "/summarize off", "desc": "查到的太長時，只告訴 AI 成功或失敗", "group": "開關"},
    {"cmd": "/parallel_cal on", "desc": "整理對話放在背景做", "group": "開關"},
    {"cmd": "/parallel_cal off", "desc": "答完之後接著整理（預設）", "group": "開關"},
    {"cmd": "/guard on", "desc": "會改變系統的動作先問你（預設）", "group": "開關"},
    {"cmd": "/guard off", "desc": "會改變系統的動作不問你（只到下次重新啟動，不建議）", "group": "開關"},
]

MENU_TEXT = """左邊是對話：問工作包走到哪、車在哪、站能不能用，或請它盯著、到了叫你。照手冊答的，下面附「系統查到的」原文；
不是你要的就按「不是問這個」。答案下面的 👍／👎 會記下來，之後拿來改手冊。
右邊是執行過程：系統查了什麼、AI 收到什麼；「#編號」是存起來的那一筆，點「打開全文」看整份。

- 會改變系統的動作（改檔案、重啟容器、發 ROS 2 訊息…）做之前一定先問你；調度系統只看，不改。
- 查到的太長時，先請 AI 挑出跟問題有關的再放進對話；對話太長時，前面的整理成摘要。原文都有存，之後問得到。
- 「附圖」可以框選畫面或選圖片檔：先由看圖的模型寫成文字，再跟你的話一起交給 AI。
- 換模型、改系統的位址、調參數：左側的「模型」「系統參數」。

可以打的指令：
""" + "\n".join(f"{c['cmd']:<18}{c['desc']}" for c in SLASH_COMMANDS) + """
/<技能名> <參數>    直接叫一個技能，不經過 AI，結果一樣存成 #編號。例：/track <工作包的名字>（一直看著）、/remind <什麼時候提醒你>"""


def check_text(rest):
    """「/check」後面的字 → 給人看的（程式寫的）：空的＝每一項；「now <名字>」＝那一項馬上看一次（只有一項時名字可以不寫）。"""
    svc = track.service()
    word, _, name = rest.partition(" ")
    got = svc.check_state()
    items = [it for c in got["checks"] for it in c["items"]]
    head = []
    if word == "now":
        name = name.strip() or (items[0]["name"] if len(items) == 1 else "")
        done = svc.check_now(name)
        if "item" not in done:
            return done["error"]
        items = [done["item"]]
        head = [f"「{name}」馬上看了一次" + (f"：{done['error']}" if done["error"] else "：")]
    elif rest:
        return "用法：/check（每一項看什麼、最後一次的結果）、/check now <名字>（那一項馬上看一次）、/check add（新增一項，用點的）"
    if not items:
        return "沒有定期檢查（讀法檔沒有寫 checks 一節）"
    out = head or [f"定期檢查（{'開著：有變化在對話裡說' if got['auto'] else '關著：照樣看，只在「定期檢查」那一頁'}；程式做的，不叫 AI）"]
    for it in items:
        mine = it.get("mine")
        out += [f"「{it['name']}」（你加的{'' if mine['on'] else '，關著'}）：{it['say']}" if mine else f"「{it['name']}」：讀 {it['view']}（{it['what']}），每 {it['every']:g} 秒一次；{it['say']}",
                f"  最後一次：{it['last'] or '還沒讀過'}"]
        if it["problem"]:
            out.append(f"  讀不到：{it['problem']}")
        out += (["  現在：" if it["now"] else "  現在：還沒看過"] if mine else [f"  現在清單上 {len(it['now'])} 件" + ("：" if it["now"] else "")]) + [f"  - {x}" for x in it["now"]]
    out += [f"⚠ {p}" for c in got["checks"] for p in c["problems"] + ([c["problem"]] if c["problem"] else [])]
    return "\n".join(out)


def handle_slash_command(message, events):
    """處理 /指令。回傳 True 代表已被當作指令處理，不需再送去給 AI。"""
    text = message.strip()
    lower = text.lower()

    if lower == "/menu":
        events.append({"channel": "system", "text": MENU_TEXT})
        return True
    if lower == "/clear":
        agent.reset_conversation()    # 領域 session 還在等使用者確認的話一起取消（agent.cancel_domain）
        clear_pending()
        events.append({"channel": "system", "text": "這段對話清掉了，重新開始。"})
        return True
    if lower == "/compress":
        if agent.compress_context_to_file():
            events.append({"channel": "system", "text": "前面的對話整理成摘要了（原文有存）。"})
        else:
            events.append({"channel": "system", "text": "對話還不長，沒有要整理的。"})
        return True
    if lower in ("/parallel_cal on", "/parallel_cal off"):
        state["parallel_cal"] = lower.endswith(" on")
        events.append({"channel": "system", "text": (
            "整理對話改在背景做：答完就可以接著問。整理用的模型跟對話用的同一個時，下一句還是要排隊等它。" if state["parallel_cal"] else
            "整理對話改回答完之後接著做。")})
        return True
    if lower in ("/auto on", "/auto off"):
        params.update({"AGENT_AUTO": lower.split()[1]})
        events.append({"channel": "system", "text": "自動接續開了：查到的結果自動接著用。" if state["auto_mode"] else "自動接續關了：每一步的結果先問你要不要用（照手冊做的不用問）。"})
        return True
    if lower in ("/hybrid on", "/hybrid off"):
        state["hybrid_mode"] = lower.endswith(" on")
        events.append({"channel": "system", "text": "每一步的結果先問你；說不用的，也讓 AI 知道、接著做。" if state["hybrid_mode"] else "關掉了。"})
        return True
    if lower in ("/summarize on", "/summarize off"):
        state["tool_summary_mode"] = lower.endswith(" on")
        events.append({"channel": "system", "text": "查到的太長時，先請 AI 挑出跟問題有關的（預設）。" if state["tool_summary_mode"] else
                       "查到的太長時，只告訴 AI 成功或失敗。"})
        return True
    if lower in ("/guard on", "/guard off"):
        agent.guard_enabled = lower.endswith(" on")
        events.append({"channel": "system", "text": "會改變系統的動作，做之前先問你。" if agent.guard_enabled else
                       "⚠️ 會改變系統的動作（建容器、重啟容器、改檔案…）不問你就做，到下次重新啟動為止。"})
        return True
    if lower.startswith("/objective set "):
        agent.sticky_objective = text[len("/objective set "):].strip()
        events.append({"channel": "system", "text": "目標設好了，會一直提醒 AI。"})
        return True
    if lower == "/objective show":
        events.append({"channel": "system", "text": f"現在的目標：{agent.sticky_objective or '沒有'}"})
        return True
    if lower == "/objective clear":
        agent.sticky_objective = ""
        events.append({"channel": "system", "text": "目標拿掉了。"})
        return True
    if lower == "/trajectory":
        events.append({"channel": "system", "text": agent.format_trajectory()})
        return True
    if lower == "/skills":
        events.append({"channel": "system", "text": agent.skills_text()})
        return True
    if lower == "/check add":
        events.append({"channel": "system", "text": "定期檢查新增一項：打開了「定期檢查」那一頁的新增一項，用點的（按鈕是程式從系統現在的名單與讀法檔列的，不叫 AI）。"})
        events.append({"channel": "checks_add"})
        return True
    if lower == "/check" or lower.startswith("/check "):
        events.append({"channel": "system", "text": check_text(text[len("/check"):].strip())})
        return True
    return False
