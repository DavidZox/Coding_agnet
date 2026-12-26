"""網頁的「模型」「系統參數」兩頁：列出可以調的設定、現在用的值、改過的，收改了的存起來。
GET /api/settings → view()；POST /api/settings {鍵: 值} → update()（跟預設一樣的＝恢復，從改過的那一份拿掉）；存在 logs/settings.json（agent_core/common/settings.py）。

- 出廠預設從 config.FACTORY 來（config.py 讀環境變數的時候記下來的），這裡只寫給人看的：名稱、單位、範圍、一句說明它管什麼。
- 「連線」那一組從每個領域的讀法檔（*.service.json）來：裡面寫了 env、default、how、label 的都是一個可以調的位址——新的領域放一份讀法檔就會出現。
- 「啟用的領域」從領域的清單（DOMAIN.md）來：每個領域一顆、「主 session 自己做」一顆（第八十一次）、「全部」一顆；出廠預設是 DOMAIN.md 的〈預設啟用〉（orchestrator.on_names、own_on）——新的領域列進清單就會出現。
- 對話用的模型、先想再答、自動接續、自動推播與定期檢查（左側「背景」，agent_core/background/track.py 的 Service.auto、check_auto）、啟用的領域改了馬上生效；其他的重新啟動之後才用新的值
  （POST /api/restart）。"""
import json
import os
import re

from vision.inference import FACTORY_MODEL as VISION_FACTORY
from agent_core.background import track
from agent_core.common import settings
from agent_core.common.settings import LOGS_DIRNAME
from agent_core.common.config import CASES_DIRNAME, DOMAIN_JOBS_DIRNAME, DOMAINS_ALL, DOMAINS_OWN, EXTRACT_JOBS_DIRNAME, FACTORY, GATE_JOBS_DIRNAME, OLLAMA_DEFAULT
from agent_core.common.model_caps import supports_thinking
from agent_core.execution import composite
from agent_core.main_session import orchestrator
from skills_system.scripts._api_common import service_files
from .state import agent, state

SAME = "跟對話用的同一個"
# 每一頁：[(標題, 一句話, [(鍵, 名稱, 哪一種, {unit, min, max, empty}, 說明)])]。哪一種：model（從 Ollama 有的挑）、switch（開關）、int、float、text、
# domains（啟用的領域：每個領域一顆，_domains 組）
PAGES = {
    "models": [
        ("用哪個模型", "對話用的模型與「先想再答」換了馬上生效，其他的重新啟動之後才用新的。", [
            ("WEB_CONSOLE_MODEL", "對話用的模型", "model", {}, "聽懂你說的、挑做法、寫回答都用它。大的比較準；小的比較快、占的顯示卡記憶體少。"),
            ("AGENT_MAIN_THINK", "先想再答", "switch", {}, "模型先寫一段思考再回答，比較慢；思考的內容在右側看得到，不進對話。模型不支援的話沒有作用。"),
            ("AGENT_DOMAIN_MODEL", "查資料用的模型", "model", {"empty": SAME}, "交給調度系統、容器這些領域去查的時候用的模型：照手冊查、寫回答，或 AI 自己挑技能。跟對話用的不同時，兩個都要放得進顯示卡，放不下會一直換進換出、變得很慢。"),
            ("AGENT_SUMMARY_MODEL", "整理用的模型", "model", {"empty": SAME}, "把太長的對話、查到的太長的結果整理成重點用的模型。整理出來的會一直帶著，太小的模型寫錯了也會一直跟著。"),
            ("VISION_MODEL", "看圖用的模型", "model", {}, "附圖的時候先由它把圖裡的字與東西寫成文字，再交給對話用的模型。"),
        ]),
        ("一次讀多少", "", [
            ("AGENT_NUM_CTX", "一次最多讀多少", "int", {"unit": "tokens", "min": 8192, "max": 131072},
             "請模型做一次事最多讀進去的量（中文大約 1.8 個字是 1 個 token）。越大占越多顯示卡記憶體，記憶體 8 GB 的機器建議 12288。"),
        ]),
    ],
    "params": [
        ("對話", "對話太長會拖慢、也會讓模型漏看，所以舊的那一段會整理成摘要；原文都有存。", [
            ("AGENT_SOFT_RATIO", "多長就在答完之後整理", "float", {"min": 0.3, "max": 0.9}, "占「一次最多讀多少」的幾成（0.6 是六成）。回答送出之後才整理，這一次的回答不會變慢。"),
            ("AGENT_HARD_RATIO", "多長就先整理再回答", "float", {"min": 0.4, "max": 0.95}, "最後一道（0.75 是七成五）：超過就先整理、再請模型回答，這一次會慢十幾秒。要比「多長就在答完之後整理」大。"),
            ("AGENT_USER_WORDS_MAX_CHARS", "整理之後你說過的話留多少", "int", {"unit": "字", "min": 500, "max": 20000}, "你說過的話照原文留著，不經過 AI 改寫；超過時丟最舊的。"),
            ("AGENT_MEMORY_MAX_CHARS", "請它記住的事最多讀多少", "int", {"unit": "字", "min": 1000, "max": 20000}, "沒說到哪一台、哪一包的（例：以後都先講結論）每一次都給 AI 看；超過時最舊的不給，畫面會提醒。說到東西的附在答案下面，不算在這裡。"),
        ]),
        ("查資料", "AI 開口之前程式先查名字；手冊有寫的照手冊查，沒有寫的 AI 自己挑技能去查。", [
            ("AGENT_ROSTER_WAIT_SEC", "先查名字最多等多久", "float", {"unit": "秒", "min": 0.2, "max": 10}, "你說的車、工作包、站點、容器，在給 AI 看之前程式先去系統裡找；系統這麼久沒有回應就不等了，照實說沒查到。"),
            ("AGENT_ROSTER_RETRY_SEC", "連不到之後隔多久再試", "float", {"unit": "秒", "min": 0, "max": 600}, "系統沒開或連不到時，接下來這段時間的話不再等它。"),
            ("AGENT_ROSTER_SHOW", "名字對不到時列幾個", "int", {"unit": "個", "min": 1, "max": 20}, "系統裡沒有你說的名字時，列出現在有哪些給你挑。"),
            ("AGENT_HANDBOOK_SHOW_LINES", "回答下面附幾行原文", "int", {"unit": "行", "min": 1, "max": 50}, "照手冊查到的，回答下面「系統查到的」每一步最多附幾行；全文在右側。"),
            ("AGENT_DOMAIN_STEPS_MAX", "AI 自己查最多幾次", "int", {"unit": "次", "min": 1, "max": 30}, "手冊沒有寫的事，一個問題最多用幾次技能；到了就照已經查到的回答。"),
            ("AGENT_TOOL_RESULT_TOKENS", "查到的多長就先挑重點", "int", {"unit": "tokens", "min": 200, "max": 4000}, "超過的先由另一次 AI 挑出跟問題有關的，才放進對話；全文都有存，右側看得到。"),
            ("AGENT_EXTRACT_CHUNK_CHARS", "挑重點時一段多長", "int", {"unit": "字", "min": 2000, "max": 20000}, "太長的結果切成幾段、一段一段讀；一段太長模型會漏看。"),
            ("AGENT_EXTRACT_MAX_CHUNKS", "挑重點時最多讀幾段", "int", {"unit": "段", "min": 1, "max": 40}, "越多看得越完整、等得越久；沒讀到的行號會寫出來。"),
        ]),
        ("追蹤與提醒", "", [
            ("AGENT_TRACK_TICK_SEC", "幾秒看一次", "float", {"unit": "秒", "min": 0.5, "max": 10}, "在追的工作包，程式多久去系統讀一次（不叫 AI）。"),
            ("AGENT_LIVE_STALE_SEC", "位置多舊就說不一定是現在", "float", {"unit": "秒", "min": 2, "max": 60}, "車的位置超過這麼久沒有新的，就照實說那是幾點的。要比「幾秒看一次」大。"),
            ("AGENT_TRACK_SHOW_DONE_SEC", "做完的在網頁上再留多久", "int", {"unit": "秒", "min": 60, "max": 86400}, "之後只在紀錄裡找得到。"),
            ("AGENT_BACKGROUND_NOTICES", "讓 AI 知道最近幾則通知", "int", {"unit": "則", "min": 1, "max": 10}, "你問「剛剛那個怎麼了」時，它看得到最近的這幾則。"),
        ]),
        ("推來的事件", "系統記了 WARN、ERROR、對到「推來的事件」那張表的，背景把說到同一個東西的合成一件、網頁一件一則（程式做的，不叫 AI）；自動推播的開關在左側「背景」。", [
            ("AGENT_PUSHED_MERGE_SEC", "差不多同時是幾秒內", "int", {"unit": "秒", "min": 5, "max": 600},
             "說到同一台車、同一個工作包或同一個站的，這麼久以內的合成一件；工作包都結束之後也再等這麼久沒有新的才算結束。"),
            ("AGENT_PUSHED_WAIT_SEC", "新的一件等幾秒才說", "int", {"unit": "秒", "min": 0, "max": 120}, "等一下看有沒有一起來的，再一次說完；越長越完整、越晚知道。"),
            ("AGENT_PUSHED_UPDATE_SEC", "同一件最快幾秒換一次", "int", {"unit": "秒", "min": 1, "max": 600}, "同一件又來了新的，對話裡那一則最快這麼久換一次內容，不會一直跳。"),
            ("AGENT_PUSHED_QUIET_SEC", "多久沒有新的就收起來", "int", {"unit": "秒", "min": 60, "max": 86400},
             "一直沒有記到結束的（例：工作包暫停等人處理、系統層的事），這麼久沒有新的紀錄就收起來，照實寫還沒結束。"),
            ("AGENT_PUSHED_CHAT_MAX", "對話裡最多開著幾件", "int", {"unit": "件", "min": 1, "max": 20},
             "照排優先（有 ERROR 的、系統層的、調度系統要人處理的、先來的）；其他的收成一行，看「推來的事件」那一頁。"),
        ]),
        ("紀錄留多久", f"每一句問答（{LOGS_DIRNAME}/{CASES_DIRNAME}/）不會刪；這裡是過程的紀錄，超過時刪最舊的。", [
            ("AGENT_TOOL_RESULTS_KEEP", "查到的結果留幾份", "int", {"unit": "份", "min": 20, "max": 5000}, "右側的「#編號」就是它；刪掉的那幾份就不能再打開。"),
            ("AGENT_TOOL_RESULTS_MAX_MB", "查到的結果最多占多少", "float", {"unit": "MB", "min": 5, "max": 5000}, "跟上面那個，先到的算。"),
            ("AGENT_CONVERSATION_SEGMENTS_KEEP", "整理掉的對話原文留幾段", "int", {"unit": "段", "min": 10, "max": 5000}, "你問「之前說過的」時，從這裡找回來。"),
            ("AGENT_GATE_JOBS_KEEP", "每一句怎麼判斷的留幾份", "int", {"unit": "份", "min": 50, "max": 20000}, f"{LOGS_DIRNAME}/{GATE_JOBS_DIRNAME}/：先查到什麼、列了哪些給 AI、它選了哪一個、為什麼。"),
            ("AGENT_DOMAIN_JOBS_KEEP", "每一次怎麼查的留幾份", "int", {"unit": "份", "min": 50, "max": 20000}, f"{LOGS_DIRNAME}/{DOMAIN_JOBS_DIRNAME}/：照手冊哪一節、用了哪些技能、每一步拿到什麼。"),
            ("AGENT_EXTRACT_JOBS_KEEP", "挑重點的過程留幾份", "int", {"unit": "份", "min": 50, "max": 20000}, f"{LOGS_DIRNAME}/{EXTRACT_JOBS_DIRNAME}/：每一段讀了什麼、挑了什麼。"),
        ]),
    ],
}
SMALLER = (("AGENT_SOFT_RATIO", "AGENT_HARD_RATIO"), ("AGENT_TRACK_TICK_SEC", "AGENT_LIVE_STALE_SEC"),     # 前一個要比後一個小
           ("AGENT_PUSHED_WAIT_SEC", "AGENT_PUSHED_MERGE_SEC"), ("AGENT_PUSHED_MERGE_SEC", "AGENT_PUSHED_QUIET_SEC"))
OLLAMA = ("OLLAMA_HOST", "Ollama 的位址", "text", {}, "跑模型的程式在哪裡；這台自己跑就不用改。")
DOMAINS = ("AGENT_DOMAINS_ON", "啟用的領域", "domains")
NOW = {      # 馬上生效的：現在用的值、怎麼換
    "WEB_CONSOLE_MODEL": (lambda: agent.model, agent.set_main_model),
    "AGENT_MAIN_THINK": (lambda: _text(bool(agent.main_think)), lambda v: setattr(agent, "main_think", v == "on")),
    "AGENT_AUTO": (lambda: _text(bool(state["auto_mode"])), lambda v: state.update(auto_mode=v == "on")),
    "AGENT_PUSHED_AUTO": (lambda: _text(track.service().auto), lambda v: setattr(track.service(), "auto", v == "on")),
    "AGENT_CHECK_AUTO": (lambda: _text(track.service().check_auto), lambda v: setattr(track.service(), "check_auto", v == "on")),
    DOMAINS[0]: (lambda: _on(agent.domains_on), lambda v: setattr(agent, "domains_on", v)),
}


def _registry():
    """領域的清單（全部，DOMAIN.md 的順序；還沒照啟用的分開）。"""
    return orchestrator.load_registry(agent.base_path, agent.tools_dir)


def _on(text, reg=None):
    """設定的字 → 統一的寫法（空的照〈預設啟用〉、全部是 DOMAINS_ALL、其他照清單的順序用逗號接），才比得出改過沒。"""
    reg = reg or _registry()
    return orchestrator.on_text(reg, orchestrator.on_names(reg, text), orchestrator.own_on(reg, text))


def _domains():
    """〈啟用的領域〉那一組：[(標題, 一句話, [(鍵, 名稱, domains, {choices}, 說明, 出廠預設)])]。"""
    reg = _registry()
    choices = [{"name": n, "label": composite.domain_label(d)} for n, d in reg["domains"].items()] + [{"name": DOMAINS_OWN, "label": agent.own_label()}]
    helps = ("關掉的領域：AI 照舊看得到它、照樣判斷問的是不是它管的；問到它，程式直接回「沒有啟用」、不交給 AI 去查；它的技能誰都不能用（網頁打「/」也不執行），它的名單也不查。"
             f"「{agent.own_label()}」是主 session 用自己的技能做的（本機的目錄、檔案、表格、指令），關掉時一樣。"
             "出廠預設寫在領域的清單（skills_system/DOMAIN.md 的〈預設啟用〉）；現在先把調度系統做穩，所以只開它。")
    return [("啟用的領域", "按一下打開或關掉，「全部」全部打開；按「儲存變更」馬上生效，不用重新啟動。",
             [(*DOMAINS, {"choices": choices}, helps, _on("", reg))])]


def available_models():
    """Ollama 裡的模型名稱（排序）；連不到時是空的。"""
    try:
        import ollama
        res = ollama.Client(timeout=3).list()       # 位址寫錯時不能一直等：要開得了這一頁才改得回來
        models = res.get("models") if hasattr(res, "get") else getattr(res, "models", [])
        return sorted({(m.get("model") or m.get("name")) if hasattr(m, "get") else getattr(m, "model", "") for m in models or []} - {None, ""})
    except Exception:   # noqa: BLE001
        return []


def _text(value):
    """一個值 → 存的、比較用的字（開關是 on、off；3.0 跟 3 一樣）。"""
    return ("on" if value else "off") if isinstance(value, bool) else f"{value:g}" if isinstance(value, float) else str(value)


def _links():
    """讀法檔裡的位址 → [(鍵, 名稱, text, {}, 說明, 預設)]。"""
    out = []

    def walk(node):
        for v in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
            if isinstance(v, dict) and v.get("env") and v.get("label"):
                out.append((v["env"], v["label"], "text", {}, v.get("how") or "", str(v.get("default") or "")))
            walk(v)
    for path in service_files().values():
        with open(path, encoding="utf-8") as f:
            walk(json.load(f))
    return out


def _table():
    """這兩頁的全部 → {頁: [(標題, 一句話, [(鍵, 名稱, 哪一種, 選項, 說明, 出廠預設)])]}。"""
    factory = {**{k: _text(v) for k, v in FACTORY.items()}, "VISION_MODEL": VISION_FACTORY, OLLAMA[0]: OLLAMA_DEFAULT}
    pages = {page: [(title, note, [(*row, factory[row[0]]) for row in rows]) for title, note, rows in groups] for page, groups in PAGES.items()}
    pages["params"].insert(0, ("連線", "換一台主機、或系統的位址不同時改這裡；帳號密碼不放這裡（資料庫的密碼在 ~/.pgpass）。",
                               _links() + [(*OLLAMA, factory[OLLAMA[0]])]))
    pages["params"][:0] = _domains()
    return pages


def _rows():
    rows = {row[0]: row for groups in _table().values() for _, _, group in groups for row in group}
    rows["AGENT_AUTO"] = ("AGENT_AUTO", "自動接續", "switch", {}, "", _text(FACTORY["AGENT_AUTO"]))      # 左側選單的開關（不在這兩頁上）
    rows["AGENT_PUSHED_AUTO"] = ("AGENT_PUSHED_AUTO", "自動推播", "switch", {}, "", _text(FACTORY["AGENT_PUSHED_AUTO"]))
    rows["AGENT_CHECK_AUTO"] = ("AGENT_CHECK_AUTO", "定期檢查", "switch", {}, "", _text(FACTORY["AGENT_CHECK_AUTO"]))
    return rows


def _same(row, text):
    """一個值統一寫法（3.0 跟 3 一樣、1 跟 on 一樣），才比得出改過沒；看不懂的照原樣。"""
    if row[2] == "switch":
        return "on" if text.lower() in ("on", "1", "true", "yes") else "off"
    if row[2] == "domains":
        return _on(text)
    if row[2] in ("int", "float"):
        try:
            return _text((int if row[2] == "int" else float)(text))
        except ValueError:
            return text
    return text


def _base(row):
    """沒有改過時的值：啟動時給的環境變數，沒有就是出廠預設。"""
    return _same(row, settings.START_ENV.get(row[0], "").strip() or row[5])


def _used(row):
    """程式現在用的值。"""
    return NOW[row[0]][0]() if row[0] in NOW else _same(row, os.environ.get(row[0], "").strip() or row[5])


def _checked(row, value):
    """網頁填的值 → 存的字；不合的丟 ValueError（寫清楚是哪一項、可以填什麼）。"""
    _, name, kind, opts, *_ = row
    text = _text(value) if isinstance(value, (bool, float)) else str(value).strip()
    if kind == "switch" and text not in ("on", "off"):
        raise ValueError(f"「{name}」只能是開或關")
    if kind == "domains":
        known = [c["name"] for c in opts["choices"]]
        names = known if text == DOMAINS_ALL else [x.strip() for x in text.split(",") if x.strip()]
        wrong = [x for x in names if x not in known]
        if wrong or not [x for x in names if x != DOMAINS_OWN]:
            raise ValueError(f"「{name}」" + (f"沒有 {'、'.join(wrong)} 這個領域（有：{'、'.join(known)}）" if wrong else "至少要開一個"))
    if kind in ("int", "float"):
        try:
            number = (int if kind == "int" else float)(text)
        except ValueError:
            raise ValueError(f"「{name}」要填{'整數' if kind == 'int' else '數字'}（填了「{text}」）") from None
        if not opts["min"] <= number <= opts["max"]:
            raise ValueError(f"「{name}」要在 {opts['min']}～{opts['max']} 之間（填了 {text}）")
    if not text and "empty" not in opts:
        raise ValueError(f"「{name}」不能是空的")
    if re.search(r"\s", text):
        raise ValueError(f"「{name}」中間不能有空白（填了「{text}」）")
    return _same(row, text)


def view():
    """兩頁要畫的：{pages: {頁: [{title, note, params: [{key, name, kind, …, default, value（存的，沒改過是預設；馬上生效的是現在用的）, changed, waiting（存了、重新啟動才生效）}]}]},
    models: Ollama 有的, thinking: {模型: 支援先想再答嗎}, waiting: 幾項在等重新啟動, problem: 存的那一份讀不懂的原因}。"""
    problem, saved = "", {}
    try:
        saved = settings.read()
    except ValueError as e:
        problem = str(e)
    names = available_models()

    def one(row):
        key, name, kind, opts, helps, _ = row
        value = _used(row) if key in NOW else saved[key]["value"] if key in saved else _base(row)
        return {"key": key, "name": name, "kind": kind, **opts, "help": helps, "default": _base(row), "value": value, "changed": key in saved,
                "at": saved.get(key, {}).get("at"), "waiting": value != _used(row)}
    pages = {page: [{"title": title, "note": note, "params": [one(r) for r in rows]} for title, note, rows in groups] for page, groups in _table().items()}
    params = [p for groups in pages.values() for g in groups for p in g["params"]]
    return {"pages": pages, "models": names, "thinking": {m: supports_thinking(m) for m in names}, "problem": problem, "waiting": sum(p["waiting"] for p in params)}


def update(data):
    """收改了的 {鍵: 值}：全部合格才存；馬上生效的當場換 → 給人看的一句。不合的丟 ValueError（server 轉成 400）。"""
    rows = _rows()
    unknown = [k for k in data if k not in rows]
    if unknown:
        raise ValueError(f"沒有這個參數：{'、'.join(unknown)}")
    new = {k: _checked(rows[k], v) for k, v in data.items()}
    models = [(k, v) for k, v in new.items() if rows[k][2] == "model" and v]
    names = available_models() if models else []
    for key, value in models:
        if names and value not in names:
            raise ValueError(f"「{rows[key][1]}」的 {value} 這台的 Ollama 沒有（ollama list 看得到的才能用）")
    after = {**{k: v["value"] for k, v in settings.read().items()}, **new}
    for low, high in (pair for pair in SMALLER if set(pair) & set(new)):
        a, b = (after.get(k) or _base(rows[k]) for k in (low, high))
        if float(a) >= float(b):
            raise ValueError(f"「{rows[low][1]}」（{a}）要比「{rows[high][1]}」（{b}）小")
    settings.save({k: None if v == _base(rows[k]) else v for k, v in new.items()})
    for key, value in new.items():
        if key in NOW:
            NOW[key][1](value)
    return "存好了：" + "、".join(f"{rows[k][1]} {_said(rows[k], v)}" for k, v in new.items()) + "。"


def _said(row, value):
    if row[2] == "domains":
        reg = _registry()
        names = orchestrator.on_names(reg, value) + ([DOMAINS_OWN] if orchestrator.own_on(reg, value) else [])
        return "全部" if value == DOMAINS_ALL else "、".join(c["label"] for c in row[3]["choices"] if c["name"] in names)
    return {"on": "開", "off": "關"}[value] if row[2] == "switch" else (value or row[3]["empty"]) + (f" {row[3]['unit']}" if "unit" in row[3] else "")
