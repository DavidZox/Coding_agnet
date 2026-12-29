"""領域手冊的「人問的事」那一部分（框架討論紀錄〈領域手冊〉第二部分）：一個領域一份 skills_system/<領域>/<HANDBOOK_NAME>（「推來的事件」那一部分是 playbook.py），
一件事一節（`## 名稱`），每一節幾行「- 標籤：內容」（LABELS；讀法是知識文件通用的 knowledge.py）；有「人會怎麼說」的節是這一部分的。寫法寫在手冊自己的開頭。
內容只在手冊（人改），這裡是通用的骨架，全部是程式、不叫 AI：
- 讀（parse、load）：寫錯的指出哪一節——技能要在這個領域的清單上、不能是會改變系統的，格子（{…}）要是「對象」寫的那幾種或 {原話}。
- 這一句是不是手冊的哪一節（spoken）：有「認得的字」、又說到這個領域的東西（名單上的名字，或對象的字）——主 session 挑之前寫在這一句的旁邊（gate._gate_look），領域 session 寫在目錄前面。
  要它做事的那幾節（requests：在背景跑的、寫「做不到」的）的字在句型站判成在問、不要時不算（doing；mood.NOT_DOING）；說到了，主 session 就只能交給這個領域（gate._gate_asked）。
- 給 AI 挑的目錄（menu）：這一句說到的名字是哪幾種（roster 的 kind），只列有那一種的節；一行寫名稱、對象、查得到哪些事、例子（只有名稱與例子時，「S1 是哪一台車在做」會被當成手冊沒有）。AI 挑之前先寫問的是哪一個東西，那個東西不是手冊管的（每一節的對象），就是手冊沒有（fits）——
  手冊沒寫的事會被硬挑成最像的一節（「<某個程式> 的佇列有幾筆」挑成〈工作包走到哪〉）。做法有一步拿整句話（{原話}）的節不對：那一步自己讀整句；同一項別的寫的不是東西的也不算（accept）。
- 做法寫「自己查」（OPEN）的那一節（要找原因、沒有固定做法的）：挑到它就跟手冊沒有一樣，照原來的方式做——寫成一節，AI 才不會挑最像的那一節（〈為什麼卡住〉挑成〈走到哪〉）。
  這種節可以寫「提示」（好幾行，下面縮排；hints）：照技能清單自己找時給 AI 的做法，放在技能清單原本〈做法〉的位置（標準框架：〈做法〉搬進手冊）。
  手冊只有這種節（open_only：還沒有固定做法的領域，先寫一節通用的）時不叫 AI 挑節——挑到哪一節都一樣是自己找。
- 照挑的排要做什麼（plan）：格子換成這一句說的那一種名字（說了好幾個就一個一份，各答各的；名單上沒有的照人說的填——讓技能照實說沒有，做法有一步拿整句話的節不填進名單讀到了的那一種、交給那一步說）；一個都填不出來就做「沒說是哪一個」。
- 沒有模型、AI 挑不了的時候（offer；A①，框架討論紀錄第九十三次）：程式照同一套（認得的字、名字的種類、對象的字）列這一句能用的節與要做的，給人按（gate._gate_nomodel）。
執行、AI 回答與核對在領域 session（domain_session._book）。手冊不寫回答要說什麼：以前有一行「回答要有」，小的模型照它抄、不答人問的那一件（設計筆記 2.267）。
"""
import os
import re

from ..common import knowledge
from ..common.config import GUARDED_SKILLS, HANDBOOK_NAME
from ..common.protocol import quote_cli_arg

LABELS = ("人會怎麼說", "認得的字", "對象", "查得到", "做法", "沒說是哪一個", "做不到", "編號", "提示")
WRAPPED = ("提示",)                              # 可以寫好幾行的標籤（knowledge.sections 的 wrapped）
MARK = f"- {LABELS[0]}："                       # 有這一行的節是「人問的事」（playbook.parse 跳過）
NONE = "手冊沒有"                                # 目錄最後多的那一行
OPEN = "自己查"                                  # 做法這樣寫的那一節：沒有固定的做法，照技能清單自己找
CAR, RAW = "車", "原話"                          # 名單上的車叫什麼（roster.match）、人說的那一句的格子
_SLOT = re.compile(r"\{([^{}]+)\}")
_NAME = re.compile(r"[A-Za-z][\w.\-]*\d")
_IT = re.compile(r"[它他]|那[個台包]|這[個台包]")
PART, ASKS = re.compile(r"[^，,。；;！!？?\n]+[？?]?"), re.compile(r"(嗎|呢|沒|[？?])$")        # 一句話的每一小句（問號留著）；是在問的（gate.asking：只剩一小句一小句判有沒有關的領域；整句是不是在問看句型站）


def _steps(text):
    """「技能 參數；技能 參數」→ [(技能, 參數)]。"""
    return [(p.split(None, 1)[0], (p.split(None, 1) + [""])[1].strip()) for p in (x.strip() for x in (text or "").split("；")) if p]


def words_of(flow):
    """這個領域的「對象」可以寫哪幾個字 → {字: 名單上的種類（roster 的 kind）}：車、流程卡的對象（例：工作包）、一輪叫什麼（例：站）。"""
    return {k: v for k, v in ((CAR, "car"), (flow["object"], "thing"), (flow["round"], "point")) if k}


def parse(text, path, kinds, tools):
    """手冊的原文 → ([一節 {id, no（編號：不變的，題目照它編；AI 看不到）, name, says, words, of（對象的字）, kinds, got（查得到）, do, bare: [(技能, 參數)], cannot, open（做法是自己查）,
    raw（做法有一步拿整句話：{原話}）}], [寫錯的地方])。kinds：words_of 的結果；tools：這個領域的技能清單。"""
    asks, problems = [], []
    for s in knowledge.sections(text, LABELS, WRAPPED)[1]:
        ln = s["lines"]
        if LABELS[0] not in ln:
            continue                                            # 推來的事件那一部分（playbook.py）
        where, bad = f"{path}〈{s['name']}〉", list(s["bad"])
        ask = {"id": str(len(asks) + 1), "no": ln.get("編號", ""), "name": s["name"], "says": ln[LABELS[0]], "words": _list(ln.get("認得的字")), "of": _list(ln.get("對象")), "got": ln.get("查得到", ""),
               "do": _steps(ln.get("做法")), "bare": _steps(ln.get("沒說是哪一個")), "cannot": ln.get("做不到", ""), "open": ln.get("做法", "").strip() == OPEN,
               "hint": ln.get("提示", "")}
        ask["do"] = [] if ask["open"] else ask["do"]
        ask["raw"] = any(RAW in _SLOT.findall(args) for _, args in ask["do"])
        ask["kinds"] = [kinds[w] for w in ask["of"] if w in kinds]
        if s["name"] == NONE or s["name"] in {a["name"] for a in asks}:
            bad.append("名稱重複，或跟目錄最後那一行一樣")
        bad += [f"對象「{w}」不是這個領域名單上的（可以寫 {'、'.join(kinds) or '（這個領域沒有讀法檔）'}）" for w in ask["of"] if w not in kinds]
        if [bool(ask["do"]), bool(ask["cannot"]), ask["open"]].count(True) != 1:
            bad.append("「做法」與「做不到」要剛好寫一種")
        if ask["open"] and (ask["bare"] or ask["words"]):
            bad.append(f"做法寫「{OPEN}」的，不寫「沒說是哪一個」「認得的字」")
        if ask["hint"] and not ask["open"]:
            bad.append(f"「提示」只寫在做法是「{OPEN}」的節（照技能清單自己找時給 AI 的做法）")
        for label, steps in (("做法", ask["do"]), ("沒說是哪一個", ask["bare"])):
            for skill, args in steps:
                slots = set(_SLOT.findall(args)) - {RAW}
                if skill not in tools:
                    bad.append(f"{label}：「{skill}」不在這個領域的技能清單")
                elif skill in GUARDED_SKILLS:
                    bad.append(f"{label}：「{skill}」會改變系統，手冊只能寫查的、在背景跑的")
                if slots - set(ask["of"] if label == "做法" else ()):
                    bad.append(f"{label}：格子「{'、'.join(sorted(slots))}」{'不是「對象」寫的那幾種' if label == '做法' else '填不出來（這一句沒說到名字）'}")
        if ask["do"] and not ask["bare"] and all(set(_SLOT.findall(a)) - {RAW} for _, a in ask["do"]):
            bad.append("「做法」每一個都要有名字才能做：要寫「沒說是哪一個」")
        problems += [f"{where}：{b}" for b in bad]
        asks.append(ask)
    return asks, problems


def open_only(asks):
    """手冊「人問的事」每一節都寫「自己查」（還沒有固定的做法）：不用叫 AI 挑節，挑到哪一節都是照技能清單自己找。"""
    return bool(asks) and all(a["open"] for a in asks)


def hints(asks, names=None):
    """寫「自己查」的節的提示（放在技能清單原本〈做法〉的位置）：names 給了只拿那幾節（AI 挑到的），沒給是全部。"""
    return [a["hint"] for a in asks if a["open"] and a["hint"] and (names is None or a["name"] in names)]


def _list(text):
    return [w.strip() for w in (text or "").split("、") if w.strip()]


def load(base, name, flow, tools):
    """skills_system/<領域>/<HANDBOOK_NAME> 的「人問的事」→ ([節], [寫錯的地方])；沒有這一份、沒有這一部分是 ([], [])。flow：讀法檔的流程卡（沒有是 None）。"""
    try:
        with open(os.path.join(base, name, HANDBOOK_NAME), encoding="utf-8") as f:
            return parse(f.read(), f"{name}/{HANDBOOK_NAME}", words_of(flow) if flow else {}, tools)
    except OSError:
        return [], []


def _flat(text):
    return "".join((text or "").split()).casefold()


def said(name, text):
    """text 裡說到 name（字和字之間有空白也算、不分大小寫）。"""
    return _flat(name) in _flat(text)


def spoken(asks, text, kinds, requests=(), doing=True):
    """這一句說到的「認得的字」→ [(字, 節的名稱)]；要說到那一節的對象才算（kinds：這一句說的名字在名單上是哪幾種；或直接寫到對象的字，例：站）——
    「檔案找到了跟我說」不是在說這個領域的事。要它做事的那幾節（requests：節的名稱）的字只在 doing（句型站判成在問、不要以外的；框架討論紀錄第一百零八、一百一十次）時算：
    問「S1 取消了嗎？」旁邊寫「『取消』是〈要改調度系統的〉的說法」，e4b 會照著回做不到（第八十二次 RMF-Q7-10 3／3 → 0／3）；「不要取消 S1」也不是要它取消。
    以前程式看那一小句是不是問句（「嗎、呢」結尾），否定的字不看。沒有模型時照手冊列按鈕（offer）照舊算，人自己挑。"""
    out = []
    for a in asks:
        if a["name"] in requests and not doing:
            continue
        got = next((w for w in a["words"] if said(w, text)), None)
        if got and (set(a["kinds"]) & set(kinds) or any(said(w, text) for w in a["of"])):
            out.append((got, a["name"]))
    return out


def acts_of(asks, background):
    """請它做的那幾節：做法的每一步都是在背景跑的技能（background(技能) 是真的）；其他的是問的。"""
    return [a for a in asks if a["do"] and all(background(skill) for skill, _ in a["do"])]


def requests(asks, background):
    """人要它做事的那幾節的名稱：請它做的（acts_of），加上寫「做不到」的——人還是在要它做事，只是答案是做不到（「把 S1 取消」；待辦 #167）。"""
    return {a["name"] for a in acts_of(asks, background)} | {a["name"] for a in asks if a["cannot"]}


def wanted(acts, text):
    """這一項的話裡有沒有要求做事：請它做的那幾節（acts；在背景跑的）「認得的字」有其中一個（「整包做完提醒我」挑〈一直看著〉也對，「提醒我」寫在另一節）；都沒寫的當成有。
    沒有就不做：只是問「到了嗎？」，AI 會多挑〈到了叫我〉，做了沒人要求的事（設計筆記 2.267）。"""
    words = [w for a in acts for w in a["words"]]
    return not words or any(said(w, text) for w in words)


def menu(asks, kinds):
    """目錄列哪幾節：這一句說到的名字是哪幾種（kinds）就列對象有其中一種的，加上沒寫對象的；沒說到名字的全部列。"""
    return [a for a in asks if not kinds or not a["kinds"] or set(a["kinds"]) & set(kinds)]


def offer(asks, text, found, background=lambda skill: False):
    """沒有模型、AI 挑不了的時候，程式照手冊列這一句能用的做法給人按 → [{"ask": 那一節, "why": 為什麼列, "steps": [(技能, 參數)]}]（照手冊的順序；一節說了好幾個名字的一個一份，同 plan）：
    - 這一句有「認得的字」的節（spoken）：只列那幾節（why：說了「<字>」）；
    - 沒有的：名單上對到的名字（found）是哪幾種，列對象有那一種的節（menu；why：<名字> 是<那一種>）；沒說名字、說了對象的字（例：車）的，列對象有那個字的節，照「沒說是哪一個」做；都沒有就不列；
    - 要它做事的節（acts_of）要這一句說到它的認得的字才列（wanted：只是問「到了嗎？」不列〈到了叫我〉）；寫「自己查」的不列（要 AI）；寫「做不到」的只在說到它的認得的字時列（steps 是空的，呼叫端寫那一句）。
    名單上沒有的名字不填進格子：技能也只會說沒有，呼叫端寫名單上現在有哪些。"""
    kinds = {h["kind"] for h in found}
    heard = {name: word for word, name in spoken(asks, text, kinds, requests(asks, background))}
    if heard:
        picked = [(a, f"說了「{heard[a['name']]}」") for a in asks if a["name"] in heard]
    elif kinds:
        picked = [(a, "、".join(f"{h['name']} 是{a['of'][a['kinds'].index(h['kind'])]}" for h in found if h["kind"] in a["kinds"]) or "這一節沒寫對象") for a in menu(asks, kinds)]
    else:
        picked = [(a, f"說了「{w}」") for a in asks for w in [next((w for w in a["of"] if said(w, text)), None)] if w]
    acts, out = acts_of(asks, background), []
    for a, why in picked:
        if a["open"] or (a["cannot"] and a["name"] not in heard) or (a in acts and not wanted([a], text)):
            continue
        out += [{"ask": a, "why": why, "steps": [s[:2] for s in g["steps"]]} for g in plan([a], [(1, a["id"])], [text], found, whole=background)]
    return out


def fits(asks, what, found):
    """AI 寫的「問的是哪一個東西」（what）是手冊管的東西嗎：這一句裡名單上的名字（found：[{name, what, kind}]；只寫了名字的一段、號碼一樣、寫成系統說的那個名字也算——「<站名>」寫成「15 號點」）、
    每一節對象的字（最後一個字也算：每一包、第二站）、像名字的（英文加數字，AI 從前文補出來的）、「它」「那個」、沒寫的都算是；「<某個程式> 的佇列」「交通管制區」這種不是。"""
    flat, nums = _flat(what), set(re.findall(r"\d+", what))
    return not flat or any(nums & set(re.findall(r"\d+", h["name"])) for h in found) or any(said(h["name"], what) or said(what, h["what"]) or len(flat) > 1 and said(what, h["name"]) for h in found) or any(w[-1] in flat for a in asks for w in a["of"]) or bool(_NAME.search(what) or _IT.search(what))


def accept(rows, asks, acts, items, found, lost, none, others=()):
    """AI 挑的（rows：[{item, what, matter}]）程式對過 → ([(第幾項, 節的編號；不收的是 none)], [問的是哪一個東西，不收的附原因])：
    - 請它做的那幾節（acts：{編號: 節}）：話裡沒有要求（wanted）就不做——同一項還挑了問的，只照問的做；沒有就是手冊沒有。AI 寫的東西對不上（「做完跟我說」），
      這一項又只說到一個那一節對象那一種的東西（S1 是工作包），照它做（_only；待辦 #172：寫成要盯「做完跟我說」，整項變成手冊沒有、開放給 AI）。
    - 問的東西要是手冊管的（fits）；同一項、同一節寫了好幾筆（「第二站」「做完」），有一筆是就算。說了名單上沒有的名字（lost）時不對：照人說的查，技能會照實說沒有。
    - 做法有一步拿整句話（{原話}）的節：不對 AI 寫的東西——那一步自己讀整句，盯不了、對不到它照實說；同一項挑了它、收下了，別的寫的不是東西的那幾筆不算
      （待辦 #202：「任何一台車電量低於 15 都要叫我」寫成〈…條件成立時叫我〉與〈電量與充電〉兩筆，「電量低於 15」讓整項變成手冊沒有、開放給 AI 去翻容器。同一項真的還有一件
      手冊沒有的事會漏答——使用者 2026-12-27「漏答比都不答跟答錯好」）。
    - 問的是別的領域管的東西（others：這一句說到的那幾個字，例：「容器」）→ 手冊沒有：「<車> 的容器有在跑嗎？」不能拿那台車的位置來答；那一項只說到那個東西、沒有說這個領域的
      名字（「它的容器有在跑嗎？」）也是。"""
    what = [" ".join(str(r["what"] or "").split()) for r in rows]
    away = {r["item"] for r in rows if any(said(x, items[r["item"] - 1]) for x in others) and not any(said(h["name"], items[r["item"] - 1]) for h in found)}
    elsewhere = [r["item"] in away or any(said(x, w) for x in others) for r, w in zip(rows, what)]
    raw = {a["id"]: a["name"] for a in asks if a["raw"]}
    fit = {(r["item"], r["matter"]) for r, w, out in zip(rows, what, elsewhere) if not out and (lost or r["matter"] in raw or fits(asks, w, found))}
    whole = {k: raw[m] for k, m in fit if m in raw and (m not in acts or wanted(acts.values(), items[k - 1]))}       # 這一項整句交給那一節
    picks, whats = [], []
    for r, w, out in zip(rows, what, elsewhere):
        key, why = (r["item"], r["matter"]), ""
        if r["matter"] in acts and not wanted(acts.values(), items[r["item"] - 1]):
            why = "（話裡沒有要求）"
            key = None if any(q["item"] == r["item"] and q["matter"] not in acts for q in rows) else (r["item"], none)
        elif r["matter"] != none and key not in fit and not out and r["item"] in whole:
            why, key = f"（整句交給〈{whole[r['item']]}〉）", None
        elif r["matter"] != none and key not in fit:
            one = _only(acts[r["matter"]], items[r["item"] - 1], found) if r["matter"] in acts and r["item"] not in away else None
            why, key = (f"（這一項只說到「{one}」，照它）", key) if one else ("（手冊沒有管這個東西）", (r["item"], none))
        picks += [key] if key else []
        whats.append(w + why)
    return list(dict.fromkeys(picks)), whats


def _only(ask, text, found):
    """這一項（text）說到的名單上的東西裡，是這一節對象那一種的只有一個 → 它的名字；沒有或好幾個是 None（不替人挑是哪一個）。"""
    hits = list(dict.fromkeys(h["name"] for h in found if h["kind"] in ask["kinds"] and said(h["name"], text)))
    return hits[0] if len(hits) == 1 else None


def _named(ask, word, text, found, lost, read=()):
    """格子 {word} 在這一項填哪幾個：這一項的字裡說到的那一種名字，加上說了、名單上沒有的（lost；照人說的填，讓技能照實說沒有）；這一項都沒說到就是這一句
    （found：連主 session 補出來的）說到的，再沒有就是 lost。做法有一步拿整句話的節（raw）不把 lost 填進名單讀到了的那一種（read）：上面沒有就不是那一種，交給那一步照實說
    （待辦 #201：讀不到車的名單時「amr_07 電量低於 30 叫我」的 amr_07 被填進 {工作包}，track 說沒有這個工作包、後面的 remind 不做）；那一種的名單讀不到的照樣填——
    不知道是不是，讓那一步照實說讀不到（第一百零二次：事件資料庫連不到時「WP_0815 到第二站的時候叫我」不填，track 不做，remind 從網頁讀得到名單、只說盯不了）。"""
    kind = ask["kinds"][ask["of"].index(word)]
    mine = [h["name"] for h in found if h["kind"] == kind]
    lost = () if ask["raw"] and kind in read else lost
    return [n for n in mine + list(lost) if said(n, text)] or mine or list(lost)


def only_name(text, found):
    """回答只有他說的那個名字、沒有說它怎樣（「S1 到哪了？」只回「<全名>」；設計筆記 2.267）：拿掉這一句的名字（found：人說的、名單上的全名、是哪一種東西）與標點之後什麼都不剩。"""
    rest = _bare(text)
    for w in sorted({_bare(x) for h in found for x in [h["name"], *re.split("[「」]", h["what"])]}, key=len, reverse=True):
        rest = rest.replace(w, "") if w else rest
    return not rest


def quoted(text, found):
    """開頭的全名少了前面那個「的補回來（e4b 6% 會漏：「<全名>」目前… 寫成 <全名>」目前…）。"""
    return next(("「" + text for h in found for full in re.findall("「([^「」]+)」", h["what"]) if text.startswith(full + "」")), text)


def _bare(text):
    return re.sub(r"[\W_]+", "", text or "").casefold()


def plan(asks, picks, items, found, lost=(), read=(), whole=lambda skill: False):
    """AI 挑的 picks（[(第幾項, 節的編號)]）→ 一份一份要做的 [{ask, items: [第幾項], steps: [(技能, 參數, 第幾步)]}]：同一節、要做的一樣的併成一份（兩項只做一次）；做法只有一步、說了好幾個名字的，
    一個名字一份（一份裡放兩個，小的模型只答第一個）；做不到的節 steps 是空的。found：名單上對到的名字 [{name, kind}]；lost：說了、名單上沒有的名字；read：名單讀到了的那幾種（roster.read）；
    whole(技能)：參數整段交給它的（在背景跑的）——其他的是指令列，
    名字中間有空白的要加引號（「15 號點」不加會變成兩個參數）。"""
    by_id, out = {a["id"]: a for a in asks}, []
    for k, aid in picks:
        ask, text = by_id[aid], items[k - 1]
        steps = []
        for n, (skill, args) in enumerate(ask["do"]):
            slot = next((w for w in _SLOT.findall(args) if w != RAW), None)
            for name in [None] if slot is None else _named(ask, slot, text, found, lost, read):
                name = name if name is None or whole(skill) else quote_cli_arg(name)
                steps.append((skill, _SLOT.sub(lambda m, name=name: text if m.group(1) == RAW else name, args), n))
        steps = steps or [(skill, args.replace("{" + RAW + "}", text), n) for n, (skill, args) in enumerate(ask["bare"])]
        steps = list(dict.fromkeys(steps))
        for mine in [[s] for s in steps] if len(ask["do"]) == 1 else [steps]:
            same = next((g for g in out if g["ask"] is ask and g["steps"] == mine), None)
            if same:
                same["items"] += [k] if k not in same["items"] else []
            else:
                out.append({"ask": ask, "items": [k], "steps": mine})
    return out
