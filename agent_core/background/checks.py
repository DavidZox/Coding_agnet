"""定期檢查（框架討論紀錄第八十七、八十九次）：每一項＝看什麼（讀法檔的一個查法）＋多久一次＋什麼時候說。
跟追蹤在同一圈（agent_core/background/track.py 的 Service），不另做排程；全部是程式，不叫 AI。

- 有哪幾項：讀法檔的 checks 一節（內建的，人改；例：「要人處理」＝讀 interruptions、5 秒一次、有新的與解除的才說、等級 info 的不說）。
- 讀：跟 api_query 同一套（Ctx.fetch → view_rows、key_text、render_field；ready 不成立＝清單還算不出來）；重播與測試把 fetch 換成照錄到的回答給。
- 比：照查法的 key 跟上一次比——多了的＝新的一件、少了的＝解除；一次讀到的變化程式寫成一則（幾點、每一件一行：查法的 state 欄位加上「多久前」的欄位，
  東西照 name() 寫名字；解除的寫列了多久）。第一次讀只記下來（之前就在清單上的不算新的）；讀不到（連不上、清單還算不出來）記在那一項的 problem，
  不當成「都解除了」。
- 說不說：開關（on）開著才在對話裡出；關著照樣讀、照樣比、那一頁看得到；打開時不補發，只說一次「關著的時候（幾點～幾點）新的 N 件、解除 M 件」。
  第一圈接著存檔看上一次停下來時開著嗎（關著停的、這一次開著開始，照「打開了」說）。
- 名字：清單說到的東西（checks 一節的 objects：知識拓樸的節 → 欄位），check_add 一節那一種東西寫了名字的欄位（例：工作包寫 task）就照它的查法現在的名單寫名字
  （還沒學過的讀一次名單學起來，名字不會變；名單上沒有的寫原樣）。
- 存：<存檔>/state.json（每一項上一次的清單、最後一次的結果、對話裡的那幾則、開關關著的那一段）；重新啟動接著比，已經在清單上的不再當成新的說。
- 你加的（③b 後半，框架討論紀錄第九十一、九十二次；網頁「新增一項」與 /check add 用點的，按鈕都是程式從讀法檔的 check_add 一節與系統現在的名單列的，不叫 AI）：
  某個東西的現況（一個或全部的車、工作包、站；看現況或一欄；變了才說，或低於多少才說，或變成某個值才說——讀法檔 becomes 寫的欄位，值照那一欄的 codes，待辦 #205；
  低於多少與變成某個值成立、不成立了各說一次，新加的一項第一次看條件已經成立也說）、
  太久沒動（還沒做完的工作包，讀法檔寫的那幾欄都沒變超過幾分鐘才說，同一步只說一次；從第一次看起算；內建那一項的清單上有它（系統自己判了，例：調度系統的「要人處理」）就不另外說）。
  記了某一種事件（框架討論紀錄第一百次：check_add 那一種東西寫了 events——人說的字 → 紀錄的等級；接著讀事件資料庫新記下來的，第一次從現在最後一號開始、之前的不算，
  資料庫重建或還原過認得出來；等級對、說到那個東西——資料地圖〈事件〉的關係連到那一節——的寫成一則）。
  一項一個開關（關著不看）；存在 <存檔>/added.json（重新開還在），改了從第一次看重新開始。
- 用說的設（框架討論紀錄第一百次：一個入口、兩個引擎；agent_core/background/track.py 的 Service.ask）：asks 照 check_add 一節列每一種東西的每一種看法，
  「哪一個」只照句子裡對到的名單上的名字（一個都沒對到是全部），數字只照句子裡的（roster.numbers）；人按了「對」才 add，跟用點的同一支、多存說的那一句（said），說的時候附上原話。
秒數在讀法檔（every_sec），留幾則在 config.py 的 CHECK_LINES_MAX、你加的最短幾秒、預設與按鈕是 CHECK_ADD_*，開關是 AGENT_CHECK_AUTO（網頁左側「背景」）。"""
import json
import os
import re
import time
from datetime import datetime

from skills_system.scripts import api_query_cmd as aq
from ..retrieval import roster
from ..common.config import (CHECK_ADD_EVERY, CHECK_ADD_EVERY_DEFAULT, CHECK_ADD_EVERY_MIN, CHECK_ADD_STILL, CHECK_ADDED_NAME, CHECK_EVENT_ROWS_MAX,
                             CHECK_LINES_MAX)

KINDS = {"now": "某個東西的現況", "still": "太久沒動", "event": "記了某一種事件"}     # 你加的三種（用點的、用說的都一樣）
NOW_ALL = "現況"                                             # 「看哪一樣」的第一個：查法的 state 欄位
BELOW = "低於"                                               # 「什麼時候說」可以比大小的那一種（按鈕上的字；用說的程式先對它）
AGAINST = {"below": roster.HIGH, "minutes": roster.LOW}      # 用說的設：數字的方向跟這一種相反的不填（低於多少不拿「超過 90」，太久沒動不拿「不到 5 分鐘」；待辦 #197）
NAMES_MAX = 500                                              # 學過的名字一種東西最多記幾個（_learn）
EVENT_VIEW = "事件資料庫"                                     # 記了某一種事件那一項讀的（網頁寫「讀 …」）


def _hms(t):
    return datetime.fromtimestamp(t).strftime("%H:%M:%S")


def _span(sec):
    sec = int(round(sec))
    return f"{sec // 60} 分 {sec % 60} 秒" if sec >= 60 else f"{sec} 秒"


def _hit(row, cond):
    """skip 的一個條件「欄位=值」：那一筆的欄位照 api_query 的寫法等於那個值。"""
    path, _, want = cond.partition("=")
    return aq.as_text(aq.get_path(row, path)) == want


def items_from(spec):
    """讀法檔的 checks 一節 → ([{name, label（沒寫就是名字）, view, every, skip, objects, say}], [寫錯的地方])：查法要在 views、有 key 與 get（或 stream）；
    skip 要寫成「欄位=值」；objects 是 {知識拓樸的節: 欄位}。「_」開頭的是說明。"""
    out, bad = [], []
    views = spec.get("views") or {}
    for name, c in (spec.get("checks") or {}).items():
        if name.startswith("_"):
            continue
        c = c if isinstance(c, dict) else {}
        view = views.get(c.get("view"))
        if not view or not view.get("key") or not (view.get("get") or view.get("stream")):
            bad.append(f"checks 的「{name}」：查法 {c.get('view')} 不在 views，或沒有 key 與 get／stream")
            continue
        try:
            every = float(c.get("every_sec", 5))
        except (TypeError, ValueError):
            bad.append(f"checks 的「{name}」：every_sec 不是數字")
            continue
        skip = c.get("skip") or []
        if not isinstance(skip, list) or not all(isinstance(x, str) and "=" in x for x in skip):
            bad.append(f"checks 的「{name}」：skip 要寫成 [\"欄位=值\"]")
            continue
        objects = c.get("objects") or {}
        if not isinstance(objects, dict) or not all(isinstance(v, str) and v for v in objects.values()):
            bad.append(f"checks 的「{name}」：objects 要寫成 {{\"節\": \"欄位\"}}")
            continue
        out.append({"name": name, "label": c.get("label") or name, "view": c["view"], "every": max(1.0, every),
                    "skip": skip, "objects": objects, "say": c.get("say") or "有新的、解除的才說"})
    return out, bad



def _num(x):
    """數字（bool 不算）或 None。"""
    if isinstance(x, bool):
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _every(sec):
    """秒數 → 給人看的「每多久」：整分鐘寫分鐘，其他寫秒。"""
    sec = int(round(sec))
    return f"{sec // 60} 分鐘" if sec >= 60 and sec % 60 == 0 else f"{sec} 秒"


def _field(view, path):
    return next((f for f in view.get("fields") or [] if f["path"] == path), {"path": path})


def _label(view, path):
    f = _field(view, path)
    return f.get("label") or f.get("title") or path


def _state_paths(view):
    return view.get("state") or [f["path"] for f in view.get("fields") or [] if not f.get("ago")]


def _after(text):
    """名字後面接「的」：名字是中文或全形的「」、括號結尾的不空格（「名字」的、全部的車的、名字（id 8）的），其他空一格（amr_07 的）。"""
    return text if not text or text.endswith(("」", "）")) or "\u3400" <= text[-1] <= "\u9fff" else text + " "


def _lead(text):
    """接在中文後面的名字：英文、數字開頭的前面空一格（看 amr_07 的），其他不空。"""
    return " " if text[:1].isascii() and text[:1].isalnum() else ""


def _epoch(ts):
    return datetime.fromisoformat(ts).timestamp()


def _now_label(view):
    """「現況」那一個按鈕的字：括號裡是它看哪幾欄（欄位名字括號裡的說明不放進來）。"""
    names = [_label(view, p).split("（")[0] for p in _state_paths(view)]
    return f"{NOW_ALL}（{'、'.join(names[:6])}{'…' if len(names) > 6 else ''}）"


def _name_words(key, plain):
    """一個東西在按鈕上的字（用說的設程式先對）：名字（沒有名字是 key）；只有數字的不算（太容易撞到別的數字，跟追蹤一樣）。"""
    word = str(plain or key or "").strip("「」 ")
    return [word] if word and not re.fullmatch(r"[0-9.\s]+", word) else []


def _values(view, path):
    """「變成某個值才說」可以挑的值（待辦 #205）→ [(值：照 api_query 的寫法，例：false、stalled, 人說的字)]：那一欄寫了 codes 的照 codes（括號裡的說明不放進來）；
    沒寫 codes 的當成是非題：true 一個、字是欄位的名字（跟 api_query 畫的一樣：true 而且沒寫 codes 只寫欄位的名字，field_text）。"""
    codes = _field(view, path).get("codes") or {}
    if codes:
        return [(code, text.split("（")[0]) for code, text in codes.items()]
    return [("true", _label(view, path).split("（")[0])]


def _to_word(view, sp):
    """變成的那個值人說的字（_values；讀法檔改了認不得的寫原樣）。"""
    return next((w for v, w in _values(view, sp["field"]) if v == sp["to"]), sp["to"])


def _becomes(view, sp, target):
    """變成某個值的那一句（名字、候選、卡片都是這一句）：寫了 codes 的「<哪一個>的<欄位>變成「<值>」」，是非題「<哪一個>變成「<欄位>」」。"""
    if _field(view, sp["field"]).get("codes"):
        return f"{_after(target)}的{_label(view, sp['field'])}變成「{_to_word(view, sp)}」"
    return f"{_after(target)}變成「{_to_word(view, sp)}」"


def _hold(sp, view):
    """低於多少、變成某個值（成立與不成立了同一段；待辦 #205）的說法 → (成立了, 不成立了, 現在是, 現在不是)。"""
    if sp["to"]:
        word = f"「{_to_word(view, sp)}」"
        return f"變成{word}了", f"不是{word}了", f"是{word}", f"不是{word}"
    return f"低於 {sp['below']:g} 了", f"不低於 {sp['below']:g} 了", f"低於 {sp['below']:g}", f"沒有低於 {sp['below']:g}"


def kinds_from(spec):
    """讀法檔的 check_add 一節（網頁「新增一項」與 /check add 可以挑的；人改）→ ({東西: {view, name, fields, below, still, open}}, [寫錯的地方])：
    東西用知識拓樸的節（例：車、工作包）；view 是讀哪一個查法（要有 key；名單就是它現在的每一筆）；name 是寫名字的欄位（沒寫照 key 的寫法）；
    fields 是「看哪一樣」除了現況以外可以挑的欄位、below 是其中可以選「低於多少才說」的；becomes 是可以選「變成某個值才說」的欄位（值照那一欄的 codes，沒寫 codes 的當成是非題：
    變成 true；待辦 #205）——跟 fields 分開寫、不能重複（兩邊都放，AI 會看到兩行差不多的）；still 是「太久沒動」看哪幾欄都沒變（沒寫就不能選）；
    open 是還沒做完的條件（欄位=值，對到一個就算；沒寫是名單上每一個）；with 是跟它相關的東西（{節: 欄位}，例：工作包負責的車）——它或相關的東西在內建那一項的清單上，
    太久沒動先不說；events 是「記了某一種事件」可以挑的等級（{人說的字: 紀錄的等級}，例：錯誤 → ERROR；沒寫就不能選）。欄位都要在查法的 fields；「_」開頭的是說明。"""
    out, bad = {}, []
    views = spec.get("views") or {}
    for thing, k in (spec.get("check_add") or {}).items():
        if thing.startswith("_"):
            continue
        k = k if isinstance(k, dict) else {}
        view = views.get(k.get("view"))
        if not view or not (view.get("key") or {}).get("path") or not (view.get("get") or view.get("stream")):
            bad.append(f"check_add 的「{thing}」：查法 {k.get('view')} 不在 views，或沒有 key 與 get／stream")
            continue
        paths = {f["path"] for f in view.get("fields") or []}
        lists = {n: k.get(n) or [] for n in ("fields", "below", "still", "open", "becomes")}
        wrong = [n for n in ("fields", "below", "still", "becomes") if not isinstance(lists[n], list) or not all(isinstance(p, str) and p in paths for p in lists[n])]
        if not isinstance(lists["open"], list) or not all(isinstance(x, str) and "=" in x for x in lists["open"]):
            wrong.append("open")
        if "below" not in wrong and not set(lists["below"]) <= set(lists["fields"]):
            wrong.append("below")
        if not {"becomes", "fields"} & set(wrong) and set(lists["becomes"]) & set(lists["fields"]):
            wrong.append("becomes")
        if k.get("name") is not None and k.get("name") not in paths:
            wrong.append("name")
        if not isinstance(k.get("with") or {}, dict) or not all(isinstance(p, str) and p in paths for p in (k.get("with") or {}).values()):
            wrong.append("with")
        events = k.get("events") or {}
        if not isinstance(events, dict) or not all(isinstance(w, str) and w and isinstance(lv, str) and lv for w, lv in events.items()):
            wrong.append("events")
        if wrong:
            bad.append(f"check_add 的「{thing}」：{'、'.join(wrong)} 寫錯（欄位要在查法 {k['view']} 的 fields；below 要在 fields 裡；becomes 不能跟 fields 重複；open 寫成「欄位=值」；with 寫成 {{節: 欄位}}；"
                       f"events 寫成 {{人說的字: 紀錄的等級}}）")
            continue
        out[thing] = {"view": k["view"], "name": k.get("name") or "", "with": dict(k.get("with") or {}), "events": {w: lv.upper() for w, lv in events.items()}, **lists}
    return out, bad


def _spec(raw):
    """你加的一項（網頁、/check add 送來的，用說的按了「對」的，或 added.json 讀的）→ 固定的欄位：kind（KINDS）、thing（東西）、which（哪一個的 key；空的＝全部）、
    field（看哪一欄；空的＝現況）、below（低於多少才說；None＝變了才說）、to（變成哪一個值才說：照 api_query 的寫法，例：false；空的＝不是這一種）、every（幾秒看一次）、minutes（太久沒動：幾分鐘）、level（記了某一種事件：紀錄的等級）、
    on（開關）、name、say（程式取的名字與那一句）、said（用說的設的：人說的那一句，說的時候附上；用點的是空的）、at（加的時間）。型別不對的留原樣給 Checks.check 說。"""
    raw = raw if isinstance(raw, dict) else {}
    return {"kind": str(raw.get("kind") or ""), "thing": str(raw.get("thing") or ""), "which": str(raw.get("which") or ""),
            "field": str(raw.get("field") or ""), "below": raw.get("below"), "to": "" if raw.get("to") in (None, "") else aq.as_text(raw.get("to")),
            "every": raw.get("every"), "minutes": raw.get("minutes"),
            "level": str(raw.get("level") or ""), "on": raw.get("on", True) is not False, "name": str(raw.get("name") or ""),
            "say": str(raw.get("say") or ""), "said": str(raw.get("said") or ""), "at": raw.get("at")}


def _diff(old, new):
    """現況變了：哪幾欄、從什麼變成什麼（沒有寫「沒有」）。"""
    names = list(dict.fromkeys(list(old) + list(new)))
    return "；".join(f"{n}：{old.get(n, '沒有')} → {new.get(n, '沒有')}" for n in names if old.get(n) != new.get(n))


class Checks:
    """一個領域的定期檢查。svc：讀法檔（_api_common.Service）；base：它的網址；store：存檔的資料夾（<根>/<領域>，名字就是網頁上寫的領域）；fetch(view) → (data, error)（沒給用 api_query 的
    Ctx.fetch，每一次讀一份新的）；on()：開關（第一圈才開始問：網頁的背景建好之後由 track.Service 接上）；clock：現在的時間（重播換成假的）。
    events：讀事件（記了某一種事件那一種用；沒有事件資料庫是 None）——{source（latest()、upto(編號)、after(編號) → (紀錄, 最後一號)：walker.Source 或重播用的）,
    links（代碼 → [(欄位, 知識拓樸的節)]：flowcards.related，資料地圖〈事件〉的關係）, words（字典的每一種事件：說一筆時寫它的意思）}。
    problem：程式出錯的原因（Service 寫）。items：內建的（讀法檔的 checks 一節）加上你加的（mine 是存的那一份，added.json）；kinds：讀法檔的 check_add 一節（kinds_from）；
    names：學過的名字（{節: {值: 名字}}，_learn）。"""

    def __init__(self, svc, base, store, fetch=None, on=lambda: False, clock=time.time, events=None):
        self.svc, self.base, self.store, self.fetch, self.on, self.clock, self.events = svc, base, store, fetch, on, clock, events
        self.domain, self.problem, self.names = os.path.basename(store.rstrip("/")), "", {}
        self.event_nodes = {node for code in list((events or {}).get("words") or {}) or [""] for _, node in events["links"](code)} if events else set()
        self.builtin, self.problems = items_from(svc.spec)
        self.kinds, bad = kinds_from(svc.spec)
        self.problems += bad
        self.added = [_spec(x) for x in self._load(CHECK_ADDED_NAME) or [] if isinstance(x, dict)]
        self.items = []
        self._rebuild()
        loaded = self._load()
        self.resumed = loaded is not None
        self.state = loaded or {"items": {}, "lines": [], "off": None, "seq": 0}
        self.was_on, self.saved = None, None

    def _rebuild(self):
        """內建的加上你加的（還認得的種類與東西；讀法檔改了認不得的留在 added.json，不看、那一頁說）。"""
        mine = [{"name": sp["name"], "label": sp["name"], "view": EVENT_VIEW if sp["kind"] == "event" else self.kinds[sp["thing"]]["view"], "every": float(sp["every"]),
                 "skip": [], "objects": {}, "say": sp["say"], "mine": sp}
                for sp in self.added if sp["kind"] in KINDS and sp["thing"] in self.kinds and _num(sp["every"])
                and (sp["kind"] != "event" or sp["level"] in self._levels(sp["thing"]).values())]
        self.items = self.builtin + mine

    def _levels(self, thing):
        """那一種東西可以挑的事件等級 {人說的字: 紀錄的等級}：讀法檔 check_add 寫了 events、有事件資料庫、資料地圖〈事件〉連得到這一節才有。"""
        k = self.kinds.get(thing) or {}
        return dict(k.get("events") or {}) if self.events and thing in self.event_nodes else {}

    def _word(self, thing, level):
        return next((w for w, lv in self._levels(thing).items() if lv == level), level)

    def _st(self, it):
        return self.state["items"].setdefault(it["name"], {"keys": {}, "at": 0, "read": 0, "first": True, "problem": "", "last": ""})

    # ---- 一圈 ----
    def tick(self, force=""):
        """到時間的每一項讀一次（force：這一項馬上讀，你加的關著也讀）；你加的關著的不讀；開關剛打開時說一次關著的時候有幾件。"""
        now = self.clock()
        on = self._switch(now)
        for it in self.items:
            if it.get("mine") and not it["mine"]["on"] and force != it["name"]:
                continue
            st = self._st(it)
            if force != it["name"] and now - st["at"] < it["every"]:
                continue
            st["at"] = now
            (self._look_mine if it.get("mine") else self._look)(it, st, now, on)
        self._save()

    def _switch(self, now):
        on, st = bool(self.on()), self.state
        if self.was_on is None:                         # 第一圈：接著存檔的看上一次停下來時開著嗎
            self.was_on = st["off"] is None if self.resumed else on
            if not self.was_on and st["off"] is None:
                st["off"] = {"from": now, "new": 0, "gone": 0}
        if on != self.was_on:
            if on:
                off = st["off"] or {"from": now, "new": 0, "gone": 0}
                self._line("", f"定期檢查打開了：關著的時候（{_hms(off['from'])}～{_hms(now)}）"
                           + (f"新的 {off['new']} 件、解除 {off['gone']} 件，不補發，看「定期檢查」那一頁" if off["new"] or off["gone"] else "沒有變化"), now, True)
                st["off"] = None
            else:
                st["off"] = {"from": now, "new": 0, "gone": 0}
            self.was_on = on
        return on

    def _ctx(self):
        ctx = aq.Ctx(self.svc, self.base)
        if self.fetch:
            ctx.fetch = self.fetch
        return ctx

    def _say(self, it, view, row, ctx, lk, at, ago=True):
        """一件寫成一行：查法的 state 欄位（沒寫是不算「多久前」的全部）加上「多久前」的欄位；東西（objects 的欄位）照 name() 寫（學過的名字）。"""
        fields = view.get("fields") or []
        paths = view.get("state") or [f["path"] for f in fields if not f.get("ago")]
        use = [next((f for f in fields if f["path"] == p), {"path": p}) for p in paths] + ([f for f in fields if f.get("ago")] if ago else [])
        nodes = {path: node for node, path in it["objects"].items()}
        out = []
        for f in use:
            value = aq.get_path(row, f["path"])
            if f["path"] in nodes and not aq.is_empty(value):
                said = self.name(nodes[f["path"]], aq.as_text(value))
                out.append(f"{f.get('label') or nodes[f['path']]}{'' if said.startswith('「') else ' '}{said}")
                continue
            text = aq.render_field(f, row, ctx, lk, at)
            if text:
                out.append(text)
        return "｜".join(out)

    def _read(self, view, now):
        """讀一個查法 → (每一筆, ctx, lookups, 那一份是幾點的, 讀不到的原因)：讀不到、清單還算不出來（ready 不成立）照實說。"""
        ctx = self._ctx()
        data, err = ctx.fetch(view)
        if err:
            return None, ctx, {}, now, f"讀不到：{str(err).splitlines()[0][:160]}"
        ready = view.get("ready")
        if ready and not aq.get_path(data, ready["field"]):          # 空的、0、false 都算還沒好（跟 api_query 一樣）
            return None, ctx, {}, now, ready.get("text") or f"{ready['field']} 是空的"
        stamp = aq.get_path(data, view["stamp"]) if view.get("stamp") else None
        at = float(stamp) if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) else now
        return aq.view_rows(view, data), ctx, aq.lookups(view, data), at, ""

    def _rows(self, it, now):
        """讀那個查法 → ({key: {line, plain, objs}}, 讀不到的原因)。line 帶「多久前」（那一次讀的），plain 不帶（解除時用）。"""
        view = self.svc.spec["views"][it["view"]]
        rows, ctx, lk, at, err = self._read(view, now)
        if err:
            return None, err
        rows = [r for r in rows if not any(_hit(r, c) for c in it["skip"])]
        self._learn(it, rows)
        out = {}
        for r in rows:
            out[aq.key_text(view, r, ctx)] = {
                "line": self._say(it, view, r, ctx, lk, at), "plain": self._say(it, view, r, ctx, lk, at, ago=False),
                "objs": [[node, aq.as_text(aq.get_path(r, path))] for node, path in it["objects"].items() if not aq.is_empty(aq.get_path(r, path))]}
        return out, ""

    def _look(self, it, st, now, on):
        cur, err = self._rows(it, now)
        if err:
            st["problem"] = f"{_hms(now)} {err}"
            return
        st["problem"], st["read"] = "", now
        if st["first"]:                                   # 第一次讀：只記下來
            st["first"], st["keys"] = False, {k: dict(v, seen=now) for k, v in cur.items()}
            st["last"] = f"{_hms(now)} 第一次讀：清單上 {len(cur)} 件（之前就在的不算新的）"
            return
        new = [k for k in cur if k not in st["keys"]]
        gone = [k for k in st["keys"] if k not in cur]
        if new or gone:
            text = [f"「{it['label']}」{_hms(now)}："]
            if new:
                text += [f"多了 {len(new)} 件："] + [f"- {cur[k]['line']}" for k in new]
            if gone:
                text += [f"解除 {len(gone)} 件："] + [f"- {st['keys'][k]['plain']}（列了 {_span(now - st['keys'][k]['seen'])}）" for k in gone]
            self._line(it["name"], "\n".join(text), now, on, new, gone)
            if not on:
                off = self.state["off"]
                off["new"], off["gone"] = off["new"] + len(new), off["gone"] + len(gone)
        st["keys"] = {k: dict(v, seen=st["keys"][k]["seen"] if k in st["keys"] else now) for k, v in cur.items()}
        st["last"] = f"{_hms(now)} 清單上 {len(cur)} 件" + (f"：新的 {len(new)}、解除 {len(gone)}" if new or gone else "，沒有變")

    def _line(self, check, text, now, shown, new=(), gone=()):
        """對話裡的一則：哪一項（開關那一則是空的）、幾點、字、開關開著嗎（shown）、哪幾筆新的與解除的（key）。"""
        st = self.state
        st["seq"] += 1
        st["lines"] = (st["lines"] + [{"id": st["seq"], "check": check, "at": now, "text": text, "shown": bool(shown), "new": list(new),
                                       "gone": list(gone)}])[-CHECK_LINES_MAX:]

    # ---- 你加的（③b 後半） ----
    def _who(self, thing, k, view, r, ctx):
        """一個東西的名字（不帶種類）：讀法檔寫了名字的欄位用它（加「」）；key 有名稱表的照名稱表；其他寫 key 原樣。"""
        name = aq.get_path(r, k["name"]) if k["name"] else None
        if not aq.is_empty(name):
            return f"「{aq.as_text(name)}」"
        if view["key"].get("name"):
            return aq.key_text(view, r, ctx)
        return aq.as_text(aq.get_path(r, view["key"]["path"]))

    def _members(self, thing, kind="now"):
        """系統現在的名單 → ([(key, 名字（照 _who）, 按鈕上的字（_name_words：名字，或名稱表的寫法，或 key）)], 讀不到的原因)：那一種東西的查法現在的每一筆；
        太久沒動只列還沒做完的。"""
        k = self.kinds[thing]
        view = self.svc.spec["views"][k["view"]]
        rows, ctx, _, _, err = self._read(view, self.clock())
        if err:
            return [], err
        out, seen = [], set()
        for r in rows:
            key = aq.get_path(r, view["key"]["path"])
            if aq.is_empty(key) or aq.as_text(key) in seen or (kind == "still" and k["open"] and not any(_hit(r, c) for c in k["open"])):
                continue
            key = aq.as_text(key)
            seen.add(key)
            name = aq.get_path(r, k["name"]) if k["name"] else None
            plain = aq.as_text(name) if not aq.is_empty(name) else ctx.name_of(view["key"]["name"], key) if view["key"].get("name") else key
            out.append((key, self._who(thing, k, view, r, ctx), _name_words(key, plain)))
        return out, ""

    def roster(self, thing, kind="now"):
        """系統現在的名單（「哪一個」的按鈕）→ ({key: 名字}, 讀不到的原因)。"""
        got, err = self._members(thing, kind)
        return {key: who for key, who, _ in got}, err

    def _target(self, sp, roster):
        if sp["which"]:
            return roster.get(sp["which"]) or sp["which"]
        return ("全部還沒做完的" if sp["kind"] == "still" and self.kinds[sp["thing"]]["open"] else "全部的") + sp["thing"]

    def _words(self, sp, roster):
        """程式取的名字（看什麼、哪一個、低於多少或幾分鐘、哪一種事件都在名字裡：同一個東西可以加兩個門檻）與那一句（網頁「程式寫的」、存好的卡片、/check 都是這一句）。"""
        k, target = self.kinds[sp["thing"]], self._target(sp, roster)
        view = self.svc.spec["views"][k["view"]]
        lead = _lead(target)
        if sp["kind"] == "event":
            word = self._word(sp["thing"], sp["level"])
            return (f"{_after(target)}記了{word}", f"每 {_every(sp['every'])}看新記下來的事件，說到{lead}{target}、等級是{word}（{sp['level']}）的才說")
        if sp["kind"] == "still":
            lists = "、".join(f"「{it['label']}」" for it in self.builtin)
            near = "或它的" + "、".join(_label(view, p).split("（")[0] for p in k["with"].values()) if k["with"] else ""
            return (f"{target if sp['which'] else sp['thing']}停超過 {sp['minutes']:g} 分鐘",
                    f"每 {_every(sp['every'])}看{lead}{target}，{'、'.join(_label(view, p).split('（')[0] for p in k['still'])}都沒變超過 {sp['minutes']:g} 分鐘才說；同一步只說一次"
                    + (f"；{lists}的清單上有它{near}（系統自己判了）就不另外說" if lists else ""))
        what = _label(view, sp["field"]) if sp["field"] else NOW_ALL
        if sp["to"]:
            word = _to_word(view, sp)
            return _becomes(view, sp, target), f"每 {_every(sp['every'])}看{lead}{_after(target)}的{what}，變成「{word}」或不是「{word}」了才說"
        when = f"低於 {sp['below']:g}" if sp["below"] is not None else ""
        return (f"{_after(target)}的{what}{when}", f"每 {_every(sp['every'])}看{lead}{_after(target)}的{what}，{when + ' 才說' if when else '變了才說'}")

    def check(self, raw, replace=""):
        """你加的一項 → (存的那一份, 程式寫的那一句, [哪裡不對])：照 check_add 一節與系統現在的名單核對（選了特定一個時要在名單上，讀不到名單不存）；
        名字由程式取，跟別的項目一樣的不存（replace：改的那一項原本的名字）。"""
        sp, bad = _spec(raw), []
        k = self.kinds.get(sp["thing"])
        if sp["kind"] not in KINDS:
            return sp, "", [f"看什麼要是{'、'.join(KINDS.values())}其中一種"]
        if k is None:
            return sp, "", [f"哪一種東西要是{'、'.join(self.kinds) or '…（讀法檔沒有寫 check_add 一節）'}其中一種"]
        view = self.svc.spec["views"][k["view"]]
        every = _num(sp["every"])
        if every is None or every < CHECK_ADD_EVERY_MIN:
            bad.append(f"多久看一次要寫秒數，至少 {CHECK_ADD_EVERY_MIN} 秒")
        else:
            sp["every"] = every
        if sp["kind"] == "event":
            levels = self._levels(sp["thing"])
            if not levels:
                bad.append(f"{sp['thing']}不能選{KINDS['event']}（讀法檔沒有寫 events，或沒有事件資料庫、資料地圖〈事件〉沒有連到{sp['thing']}）")
            elif sp["level"] not in levels.values():
                bad.append(f"哪一種事件要是{'、'.join(f'{w}（{lv}）' for w, lv in levels.items())}其中一種")
            sp["field"], sp["below"], sp["minutes"], sp["to"] = "", None, None, ""
        elif sp["kind"] == "now":
            sp["level"] = ""
            if sp["field"] and sp["field"] not in k["fields"] + k["becomes"]:
                bad.append(f"看哪一樣要是{NOW_ALL}或{'、'.join(_label(view, p) for p in k['fields'] + k['becomes'])}")
            elif sp["field"] in k["becomes"]:
                if sp["to"] not in [v for v, _ in _values(view, sp["field"])]:
                    bad.append(f"{_label(view, sp['field'])}要選變成哪一個：{'、'.join(f'「{w}」' for _, w in _values(view, sp['field']))}")
            elif sp["to"]:
                bad.append(f"「變成」只能配{'、'.join(_label(view, p) for p in k['becomes']) or '…（讀法檔沒有寫可以選變成的欄位）'}")
            if sp["below"] is not None:
                n = _num(sp["below"])
                if n is None or sp["field"] not in k["below"]:
                    bad.append(f"「低於」只能配{'、'.join(_label(view, p) for p in k['below']) or '…（讀法檔沒有寫可以比大小的欄位）'}，要寫數字")
                else:
                    sp["below"] = n
            sp["minutes"] = None
        else:
            sp["level"] = ""
            if not k["still"]:
                bad.append(f"{sp['thing']}不能選太久沒動（讀法檔沒有寫看哪幾欄）")
            m = _num(sp["minutes"])
            if m is None or m <= 0:
                bad.append("多久算太久要寫分鐘數（大於 0）")
            else:
                sp["minutes"] = m
            sp["field"], sp["below"], sp["to"] = "", None, ""
        roster = {}
        if sp["which"]:
            roster, err = self.roster(sp["thing"], sp["kind"])
            if err:
                bad.append(f"讀不到{sp['thing']}的名單（{err}），先不存")
            elif sp["which"] not in roster:
                bad.append(f"現在的名單上沒有這個{sp['thing']}（{sp['which']}）")
        if bad:
            return sp, "", bad
        sp["name"], say = self._words(sp, roster)
        if sp["name"] != replace and any(it["name"] == sp["name"] for it in self.items):
            bad.append(f"已經有「{sp['name']}」這一項：要改的話按那一張的「改」")
        return sp, say, bad

    def add(self, raw, replace="", dry=False):
        """新增或改（replace：原本的名字）你加的一項 → {ok, spec, say, error}；dry：只核對、取名字與那一句（網頁邊點邊看「程式寫的」），不存。
        改了的那一項從第一次看重新開始；開關照原本的（表單上沒有開關，開關只在卡片上：送來的不算）。"""
        old = next((sp for sp in self.added if sp["name"] == replace), None) if replace else None
        if replace and old is None:
            return {"ok": False, "spec": None, "say": "", "error": f"沒有你加的「{replace}」這一項"}
        sp, say, bad = self.check(raw, replace)
        if bad or dry:
            return {"ok": not bad, "spec": sp, "say": say, "error": "；".join(bad)}
        sp["say"], sp["at"] = say, old["at"] if old else self.clock()
        if old:
            sp["on"] = old["on"]
            self.added[self.added.index(old)] = sp
            self.state["items"].pop(old["name"], None)
        else:
            self.added.append(sp)
        self._keep()
        return {"ok": True, "spec": sp, "say": say, "error": ""}

    def remove(self, name):
        """移除你加的一項（之前說過的那幾則留著）→ {ok, error}；內建的寫在讀法檔，這裡不能移除。"""
        sp = next((x for x in self.added if x["name"] == name), None)
        if sp is None:
            return {"ok": False, "error": "內建的寫在讀法檔（人改），這裡不能移除" if any(it["name"] == name for it in self.builtin) else f"沒有你加的「{name}」這一項"}
        self.added.remove(sp)
        self.state["items"].pop(name, None)
        self._keep()
        return {"ok": True, "error": ""}

    def switch(self, name, on):
        """你加的一項的開關（關著不看）→ {ok, error}。"""
        sp = next((x for x in self.added if x["name"] == name), None)
        if sp is None:
            return {"ok": False, "error": f"沒有你加的「{name}」這一項"}
        sp["on"] = bool(on)
        self._keep()
        return {"ok": True, "error": ""}

    def _keep(self):
        self._write(CHECK_ADDED_NAME, json.dumps(self.added, ensure_ascii=False, indent=1))
        self._rebuild()
        self._save()

    def options(self, thing="", kind="now"):
        """「新增一項」的按鈕（程式從讀法檔的 check_add 一節與系統現在的名單列的，不叫 AI）→ {domain, kinds, things [{name, still, event}], thing, view, roster [{key, label}],
        roster_error, fields [{path（空的＝現況）, label, below, to（變成某個值才說可以挑的 [{value, label}]；其他的是空的）}], still（太久沒動看的那幾欄）, levels [{level, label}]（記了某一種事件可以挑的）, every, every_default,
        still_min, min_every, problems}。"""
        things = [{"name": n, "still": bool(k["still"]), "event": bool(self._levels(n))} for n, k in self.kinds.items()]
        can = {"still": "still", "event": "event"}.get(kind)
        if thing not in self.kinds or (can and not next(t[can] for t in things if t["name"] == thing)):     # 換到太久沒動、事件時，不能選的那一種換成第一個能選的
            thing = next((t["name"] for t in things if not can or t[can]), "")
        out = {"domain": self.domain, "kinds": KINDS, "things": things, "thing": thing, "every": list(CHECK_ADD_EVERY), "every_default": CHECK_ADD_EVERY_DEFAULT,
               "still_min": list(CHECK_ADD_STILL), "min_every": CHECK_ADD_EVERY_MIN, "problems": self.problems}
        if thing:
            k = self.kinds[thing]
            view = self.svc.spec["views"][k["view"]]
            roster, err = self.roster(thing, kind)
            out.update(view=view.get("label") or k["view"], roster=[{"key": key, "label": label.strip("「」")} for key, label in roster.items()], roster_error=err,
                       fields=[{"path": "", "label": _now_label(view), "below": False, "to": []}]
                       + [{"path": p, "label": _label(view, p), "below": p in k["below"], "to": []} for p in k["fields"]]
                       + [{"path": p, "label": _label(view, p), "below": False, "to": [{"value": v, "label": w} for v, w in _values(view, p)]} for p in k["becomes"]],
                       still=[_label(view, p).split("（")[0] for p in k["still"]],              # 括號裡的說明不放進按鈕
                       levels=[{"level": lv, "label": f"{w}（{lv}）"} for w, lv in self._levels(thing).items()])
        return out

    # ---- 用說的設（一個入口，框架討論紀錄第一百次） ----
    def _looks(self, thing):
        """那一種東西可以看的每一種（不含哪一個、數字）→ [(spec 的 kind、field、level、to 與要不要比大小, 按鈕上的字)]：現況與 fields 的每一欄變了、below 的欄位低於多少、
        becomes 的每一欄變成每一個值（按鈕上的字：欄位的名字與值的說法，是非題只有欄位的名字；待辦 #205）、太久沒動（寫了 still 的）、記了每一個等級的事件（寫了 events 的）。"""
        k = self.kinds[thing]
        view = self.svc.spec["views"][k["view"]]
        short = lambda p: _label(view, p).split("（")[0]                                 # noqa: E731
        out = [({"kind": "now", "field": "", "below": False}, [NOW_ALL])]
        out += [({"kind": "now", "field": p, "below": False}, [short(p)]) for p in k["fields"]]
        out += [({"kind": "now", "field": p, "below": True}, [short(p), BELOW]) for p in k["below"]]
        out += [({"kind": "now", "field": p, "below": False, "to": v}, list(dict.fromkeys([short(p), w]))) for p in k["becomes"] for v, w in _values(view, p)]
        out += [({"kind": "still"}, [KINDS["still"]])] if k["still"] else []
        out += [({"kind": "event", "level": lv}, [w]) for w, lv in self._levels(thing).items()]
        return out

    def _text(self, sp, roster, need=False):
        """一個候選給人與 AI 看的那一句（卡片寫「我會在 <這一句> 時提醒你」）：照那一份 spec 寫；need：要數字的那一種還沒說數字。"""
        k, target = self.kinds[sp["thing"]], self._target(sp, roster)
        view = self.svc.spec["views"][k["view"]]
        if sp["kind"] == "event":
            return f"事件紀錄記了{_lead(target)}{_after(target)}的{self._word(sp['thing'], sp['level'])}（{sp['level']}）"
        if sp["kind"] == "still":
            cols = "、".join(_label(view, p).split("（")[0] for p in k["still"])
            return f"{target}停在同一步超過" + ("幾分鐘（還沒說數字；" if need else f" {sp['minutes']:g} 分鐘（") + f"{cols}都沒變）"
        if sp["to"]:
            return _becomes(view, sp, target)
        what = _label(view, sp["field"]) if sp["field"] else _now_label(view)
        if need:
            return f"{_after(target)}的{what}{BELOW}多少（還沒說數字）"
        return f"{_after(target)}的{what}" + (f"{BELOW} {sp['below']:g}" if sp["below"] is not None else "變了")

    @staticmethod
    def _fill(look, words, said, nums, units):
        """一種看法要填的數字（用說的設；待辦 #197）→ (填哪一個：below／minutes, [(填的值, 句子裡說的那個數字)])、不用填的 (None, [])、這一句不該列它的是 None：
        低於多少——句子要說到那一欄（它的名字，或讀法檔那一欄寫的單位 unit，例：%），數字只拿沒寫單位或寫了那一欄單位的（那一欄是 % 的，0.5 公尺不算）；太久沒動——數字要寫分鐘或小時（填的是分鐘，2 小時填 120）；
        方向跟這一種相反的不拿（AGAINST）；句子裡合用的數字都是方向相反的（低於多少遇到「超過 90」）不列、也不問數字。"""
        if look.get("below"):
            unit = units.get(look["field"], "")
            if not (roster.said(said, words[:1]) or unit and any(u == unit for _, u, _ in nums)):
                return None
            fill, fit = "below", [(v, v, d) for v, u, d in nums if u in ("", unit)]
        elif look["kind"] == "still":
            fill, fit = "minutes", [(v * 60 if u == "小時" else v, v, d) for v, u, d in nums if u in ("分", "小時")]
        else:
            return None, []
        values = [(x, v) for x, v, d in fit if d != AGAINST[fill]]
        return None if fit and not values else (fill, values)

    def asks(self, said, drop=()):
        """用說的設可以挑的（track.Service.ask 跟追蹤的時機合在一起列）→ ([候選], [讀不到名單的原因：讀不到的幾種寫成一段、原因寫第一個——網頁連不到時每一種只差網址，
        以前一種一段，一句五百多字（待辦 #203）], {東西: 名單（_members；讀得到的）})——名單是同一次讀的，
        給呼叫端對人說的名字（track.Service.ask：在追的、名單上都對不到的照實說，不換成全部；第一百零一次）。
        只列句子說到的那幾種東西（〈先查再挑〉只給跟這一句有關的；待辦 #195）：說到＝名單上的名字對到、那種東西的字（check_add 的鍵，例：車）在句子裡、或它按鈕上的字（_looks）有一個在句子裡；
        沒說到的那幾種一個都不列（程式不對、也不給 AI 挑）。名字、字怎麼算說到跟追蹤同一條（roster.said：整個名字，或名字的開頭一段——「夜班」是「夜班 WP_0815」；待辦 #197）。
        每一種東西的每一種看法（_looks）× 哪一個：句子裡對到名單上的名字的那幾個（只有數字的名字不算；開頭一段對到好幾個都列，程式不猜），一個都沒對到是全部（卡片另外列名單上的每一個：each）。
        數字只照句子裡的（roster.numbers：中文數字也算；drop 是別的地方已經對到的字，跟名字一樣先拿掉）、照 _fill 填：要數字的那一種一個數字一個候選，句子裡沒有的照樣列，
        spec 是 None、need 寫缺什麼（挑到了照實問，不替人填）。
        候選：{engine: "check", domain, thing, which, name（對到的那一個在按鈕上的字；全部是空的）, words（按鈕上的字：名字、欄位的名字、低於、變成的值的說法、太久沒動、事件的等級的字）,
        text（_text）, spec（按了「對」交給 add 的那一份；多久看一次照用點的預設）, uses（填進去的是句子裡的哪一個數字，照人說的值：「2 小時」是 2；沒用數字的是 None——
        track.Service._unused 看句子裡的數字有沒有都用上）, need}。"""
        unread, members = [], {}
        for thing in self.kinds:
            got, err = self._members(thing)
            unread += [(thing, err)] if err else []
            members[thing] = got
        hits = roster.said(said, [w for got in members.values() for m in got for w in m[2]] + list(drop))
        units = {thing: {p: _field(self.svc.spec["views"][k["view"]], p).get("unit") or "" for p in k["below"]} for thing, k in self.kinds.items()}
        nums = roster.numbers(said, {u for us in units.values() for u in us.values() if u}, list(hits.values()))
        out = []
        for thing in self.kinds:
            looks, found = self._looks(thing), [m for m in members[thing] if any(w in hits for w in m[2])]
            if not (found or roster.said(said, [thing]) or roster.said(said, [w for _, words in looks for w in words])):
                continue                                            # 句子沒說到這一種東西：它的條件不列
            roster_of = {key: who for key, who, _ in members[thing]}
            fills = [self._fill(look, words, said, nums, units[thing]) for look, words in looks]
            for key, _, names in found or [("", "", [])]:
                for (look, words), fill in zip(looks, fills):
                    if fill is None:
                        continue
                    base = {"kind": look["kind"], "thing": thing, "which": key, "field": look.get("field", ""), "below": None, "every": CHECK_ADD_EVERY_DEFAULT,
                            "minutes": None, "level": look.get("level", ""), "to": look.get("to", "")}
                    for value, uses in fill[1] or [(None, None)]:
                        sp = dict(base, **({fill[0]: value} if fill[0] else {}))
                        need = bool(fill[0]) and value is None
                        out.append({"engine": "check", "domain": self.domain, "thing": thing, "which": key, "name": names[0] if names else "", "words": names + words,
                                    "text": self._text(sp, roster_of, need), "spec": None if need else sp, "uses": uses,
                                    "need": ("低於多少" if fill[0] == "below" else "幾分鐘算太久") if need else ""})
        problems = [f"讀不到{'、'.join(t for t, _ in unread)}的名單（{unread[0][1]}）"] if unread else []
        return out, problems, {thing: members[thing] for thing in self.kinds if members[thing]}

    def each(self, cand):
        """「全部」的那一個候選 → 名單上的每一個各一個（卡片上列成按鈕：沒說哪一個、或說的名單上沒有，人點一個；缺資訊就問人）。"""
        got, _ = self._members(cand["thing"], cand["spec"]["kind"])
        roster = {key: who for key, who, _ in got}
        return [dict(cand, which=key, name=names[0] if names else "", words=names + cand["words"], spec=dict(cand["spec"], which=key),
                     text=self._text(dict(cand["spec"], which=key), roster)) for key, _, names in got]

    def menu(self):
        """盯不了的時候給人看的：定期檢查看得到的，一種東西一行（現況與每一欄變了；可以比大小的低於多少；變成哪幾個值；太久沒動；記了哪幾種事件）。"""
        out = []
        for thing, k in self.kinds.items():
            view = self.svc.spec["views"][k["view"]]
            parts = ["、".join([NOW_ALL] + [_label(view, p) for p in k["fields"]]) + "變了"]
            parts += ["、".join(_label(view, p) for p in k["below"]) + f"{BELOW}多少"] if k["below"] else []
            parts += ["、".join((f"{_label(view, p)}變成" if _field(view, p).get("codes") else "變成") + "／".join(f"「{w}」" for _, w in _values(view, p))
                                for p in k["becomes"])] if k["becomes"] else []
            parts += [f"{KINDS['still']}（幾分鐘）"] if k["still"] else []
            parts += ["記了" + "、".join(self._levels(thing)) + "的事件"] if self._levels(thing) else []
            out.append(f"{thing}：{'；'.join(parts)}")
        return out

    def _things(self, sp, now):
        """你加的一項讀一次 → ({key: {who, parts（欄位的名字 → 字）, line, 低於多少與變成某個值：hit（條件成立嗎）；太久沒動：sig、with}}, 讀不到的原因)。"""
        k = self.kinds[sp["thing"]]
        view = self.svc.spec["views"][k["view"]]
        rows, ctx, lk, at, err = self._read(view, now)
        if err:
            return None, err
        paths = k["still"] if sp["kind"] == "still" else [sp["field"]] if sp["field"] else _state_paths(view)
        out = {}
        for r in rows:
            key = aq.get_path(r, view["key"]["path"])
            if aq.is_empty(key) or (sp["which"] and aq.as_text(key) != sp["which"]):
                continue
            if sp["kind"] == "still" and k["open"] and not any(_hit(r, c) for c in k["open"]):
                continue
            name = self._who(sp["thing"], k, view, r, ctx)
            who = sp["thing"] + ("" if name.startswith("「") else " ") + name
            parts = {}
            for p in paths:
                f = _field(view, p)
                text = aq.field_text(f, r, ctx, lk, at)
                if text is not None or sp["field"]:
                    parts[f.get("label") or f.get("title") or p] = "沒有" if text is None else text or "是"
            v = {"who": who, "parts": parts, "line": "｜".join([who] + [f"{n} {t}" for n, t in parts.items()])}
            if sp["kind"] == "still":
                v["sig"] = [aq.as_text(aq.get_path(r, p)) for p in paths]
                v["with"] = [[node, aq.as_text(aq.get_path(r, p))] for node, p in k["with"].items() if not aq.is_empty(aq.get_path(r, p))]
            elif sp["to"]:                                      # 變成某個值：照 api_query 畫的——那一欄畫得出來（if 成立、不是空的）而且值是它
                f = _field(view, sp["field"])
                v["hit"] = aq.field_text(f, r, ctx, lk, at) is not None and aq.as_text(aq.get_path(r, sp["field"])) == sp["to"]
            elif sp["below"] is not None:                       # 低於多少：代碼寫的值（例：-1＝沒有回報）不算數字
                raw = aq.get_path(r, sp["field"])
                num = None if aq.as_text(raw) in (_field(view, sp["field"]).get("codes") or {}) else _num(raw)
                v["hit"] = num is not None and num < sp["below"]
            out[aq.as_text(key)] = v
        return out, ""

    def _look_mine(self, it, st, now, on):
        """你加的一項看一次：變了才說（第一次只記下來）、低於多少與變成某個值（同一段：成立、不成立了才說；第一次看已經成立也說；待辦 #205）、太久沒動（超過幾分鐘、同一步說一次；
        內建那一項的清單上有它或相關的東西（with，例：負責的車離線）就先不說）。"""
        sp = it["mine"]
        if sp["kind"] == "event":
            return self._look_event(it, st, now, on)
        cur, err = self._things(sp, now)
        if err:
            st["problem"] = f"{_hms(now)} {err}"
            return
        old, first = st["keys"], st["first"]
        st["problem"], st["read"], st["first"] = "", now, False
        text, said, view = [], [], self.svc.spec["views"][it["view"]]
        out = f"{view.get('label') or it['view']}裡沒有了"
        if sp["kind"] == "still":
            listed = self.listed()
            for key, v in cur.items():
                o = old.get(key)
                v["since"], v["said"] = (o["since"], o["said"]) if o and o.get("sig") == v["sig"] else (now, False)
            said = [key for key, v in cur.items() if not v["said"] and now - v["since"] >= sp["minutes"] * 60
                    and (sp["thing"], key) not in listed and not any(tuple(x) in listed for x in v["with"])]
            for key in said:
                cur[key]["said"] = True
            if said:
                text = [f"停在同一步超過 {sp['minutes']:g} 分鐘："] + [f"- {cur[key]['line']}｜{_hms(cur[key]['since'])} 起沒變" for key in said]
            summary = f"還沒做完的 {len(cur)} 個，" + (f"{len(said)} 個超過 {sp['minutes']:g} 分鐘" if said else f"沒有新的超過 {sp['minutes']:g} 分鐘")
        elif sp["below"] is None and not sp["to"]:
            changed = [key for key in cur if key in old and cur[key]["parts"] != old[key]["parts"]] if not first else []
            new = [key for key in cur if key not in old] if not first else []
            gone = [key for key in old if key not in cur]
            if changed:
                text += ["變了：" if len(changed) == 1 else f"變了 {len(changed)} 個："] + [f"- {cur[key]['who']}｜{_diff(old[key]['parts'], cur[key]['parts'])}" for key in changed]
            if new:
                text += [f"多了 {len(new)} 個："] + [f"- {cur[key]['line']}" for key in new]
            if gone:
                text += [f"{out} {len(gone)} 個："] + [f"- {old[key]['who']}" for key in gone]
            said = changed + new + gone
            summary = "第一次看，之後變了才說" if first else "、".join(x for x in (f"變了 {len(changed)} 個" if changed else "", f"多了 {len(new)} 個" if new else "",
                                                                         f"沒有了 {len(gone)} 個" if gone else "") if x) or "沒有變"
        else:                                                 # 低於多少、變成某個值：成立與不成立了才說
            became, back, yes, no = _hold(sp, view)
            down = [key for key, v in cur.items() if v["hit"] and not (old.get(key) or {}).get("hit")]
            up = [key for key, v in old.items() if v.get("hit") and not (cur.get(key) or {}).get("hit")]
            if down:
                text += [became + ("（第一次看就是）" if first else "") + "："] + [
                    f"- {cur[key]['line']}" + (f"（上一次 {'、'.join(old[key]['parts'].values())}）" if key in old else "") for key in down]
            if up:
                text += [f"{back}："] + [f"- {cur[key]['line']}" if key in cur else f"- {old[key]['who']}（{out}）" for key in up]
            said = down + up
            hit = [key for key, v in cur.items() if v["hit"]]
            summary = f"{len(hit)} 個{yes}" if hit else no
        if sp["which"] and sp["kind"] != "still":
            one = cur.get(sp["which"])
            summary = (f"{'｜'.join(f'{n} {t}' for n, t in one['parts'].items())}，{summary}" if one else f"名單上沒有這個{sp['thing']}（{sp['which']}）")
        st["keys"] = cur
        st["last"] = f"{_hms(now)} {summary}"
        if text:
            self._line(it["name"], "\n".join([f"「{it['label']}」{_hms(now)}："] + text + self._yours(sp)), now, on, said)
            if not on:
                self.state["off"]["new"] += len(said)

    @staticmethod
    def _yours(sp):
        """用說的設的：說的時候最後一行附上人說的那一句（跟追蹤的提醒一樣）。"""
        return [f"你說：「{sp['said']}」"] if sp.get("said") else []

    def _look_event(self, it, st, now, on):
        """記了某一種事件看一次：接著讀事件資料庫新記下來的（第一次從現在最後一號開始，之前的不算；讀到的那一號不見了或換了——資料庫重建或還原過——
        從新的資料庫接著讀，時間不比讀過的那一筆新的不算），等級對、說到那個東西（_event_values）的寫成一則（最多 CHECK_EVENT_ROWS_MAX 筆，其他的寫還有幾筆）；
        讀不到記在這一項，下一次接著讀。"""
        sp, src = it["mine"], self.events["source"]
        note, since = "", None
        try:
            if st.get("after") is None:
                st.update(after=src.latest(), after_ts=None, problem="", read=now, first=False)
                st["last"] = f"{_hms(now)} 第一次看：從現在最後一筆（第 {st['after']} 號）之後開始，之前記的不算"
                return
            if st.get("after_ts"):
                got = src.upto(st["after"])
                if got is None or got["id"] != st["after"] or _epoch(got["ts"]) != _epoch(st["after_ts"]):
                    note = f"事件資料庫重建或還原過（讀到的第 {st['after']} 號已經不是原來那一筆）：從新的資料庫接著讀，時間不比 {_hms(_epoch(st['after_ts']))} 新的不算"
                    since, st["after"] = _epoch(st["after_ts"]), 0
            rows, last = src.after(st["after"])
        except Exception as e:     # noqa: BLE001  讀不到：記在這一項，下一次接著讀
            st["problem"] = f"{_hms(now)} 讀不到事件資料庫：{type(e).__name__}" + (f"：{str(e).splitlines()[0][:160]}" if str(e) else "")
            return
        if rows:
            st["after"], st["after_ts"] = last, rows[-1]["ts"]
        rows = [r for r in rows if since is None or _epoch(r["ts"]) > since]
        hits = [(r, vals) for r in rows if str(r.get("level") or "").upper() == sp["level"]
                for vals in [self._event_values(r, sp["thing"])] if vals and (not sp["which"] or sp["which"] in vals)]
        st["problem"], st["read"] = "", now
        st["last"] = f"{_hms(now)} " + (f"{note}；" if note else "") + f"新記下來的 {len(rows)} 筆，" \
            + (f"{len(hits)} 筆是{self._word(sp['thing'], sp['level'])}、說到它" if hits else "沒有對到的")
        if hits:                                             # 重建的那一句只跟著對到的說（每一項各自認得出來，沒對到的只寫在那一頁）
            self._learn_node(sp["thing"], {v for _, vals in hits for v in vals})
            text = ([note] if note else []) + [f"記了{self._word(sp['thing'], sp['level'])} {len(hits)} 筆："]
            text += [self._event_line(sp, r, vals) for r, vals in hits[:CHECK_EVENT_ROWS_MAX]]
            text += [f"（還有 {len(hits) - CHECK_EVENT_ROWS_MAX} 筆沒列）"] if len(hits) > CHECK_EVENT_ROWS_MAX else []
            self._line(it["name"], "\n".join([f"「{it['label']}」{_hms(now)}："] + text + self._yours(sp)), now, on, [str(r["id"]) for r, _ in hits])
            if not on:
                self.state["off"]["new"] += len(hits)

    def _event_values(self, r, node):
        """一筆紀錄說到的那一種東西的值：照資料地圖〈事件〉的關係（哪幾欄連到這一節）；逗號、頓號分開的拆開；空的、「-」不算。"""
        fields, out = r.get("fields") or {}, []
        for f, to in self.events["links"](r.get("code")):
            value = fields.get(f)
            if to != node or value is None:
                continue
            for v in re.split("[,、]", str(value)):
                if v.strip() and v.strip() != "-" and v.strip() not in out:
                    out.append(v.strip())
        return out

    def _event_line(self, sp, r, vals):
        """對到的一筆：幾點、代碼、說到誰（學過名字的寫名字）、字典寫的意思的第一句。"""
        who = "、".join(self.name(sp["thing"], v) for v in vals)
        meaning = str((self.events["words"].get(r.get("code")) or {}).get("meaning") or "").split("。")[0]
        return (f"- {_hms(_epoch(r['ts']))} {r.get('code')}｜{sp['thing']}{'' if who.startswith('「') else ' '}{who}"
                + (f"｜{meaning[:80]}{'…' if len(meaning) > 80 else ''}" if meaning else ""))

    def _now_line(self, sp, v, at):
        """卡片上「現在」的一行：太久沒動加上多久沒變；低於多少、變成某個值的標出來是不是。"""
        if sp["kind"] == "still":
            return f"{v['line']}｜{_span(max(0.0, at - v['since']))}沒變（{_hms(v['since'])} 起）"
        if sp["below"] is not None or sp["to"]:
            _, _, yes, no = _hold(sp, self.svc.spec["views"][self.kinds[sp["thing"]]["view"]])
            return v["line"] + f"（{yes if v.get('hit') else no}）"
        return v["line"]

    # ---- 給別的部分讀 ----
    def listed(self):
        """內建那幾項現在清單上說到的東西 {(節, 值): 那一項的名字}（太久沒動用：系統自己判了的不另外說；還沒讀過的不算）。"""
        objs = {}
        for it in self.builtin:
            st = self.state["items"].get(it["name"]) or {}
            if st.get("first", True):
                continue
            for v in st["keys"].values():
                for o in v["objs"]:
                    objs.setdefault(tuple(o), it["label"])
        return objs

    def name(self, node, value):
        """東西怎麼寫：學過名字的寫「名字」（_learn），其他寫原樣。"""
        return self.names.get(node, {}).get(value) or value

    def _learn(self, it, rows):
        """一次讀到的清單說到的東西（objects 的欄位）學名字（_learn_node）。"""
        for node, path in it["objects"].items():
            self._learn_node(node, {aq.as_text(aq.get_path(r, path)) for r in rows if not aq.is_empty(aq.get_path(r, path))})

    def _learn_node(self, node, values):
        """說到的那一種東西，check_add 一節寫了名字的欄位（例：工作包寫 task）而還沒學過的值：讀一次那一種東西的名單學起來
        （名字不會變；名單上沒有的記成空的、寫原樣，不再讀；讀不到名單下一次再試；一種東西最多記 NAMES_MAX 個，舊的先丟）。"""
        k = self.kinds.get(node)
        if not k or not k["name"]:
            return
        seen = self.names.setdefault(node, {})
        want = set(values) - set(seen)
        if not want:
            return
        roster, err = self.roster(node)
        if err:
            return
        seen.update({v: roster.get(v, "") for v in want})
        for old in list(seen)[:max(0, len(seen) - NAMES_MAX)]:
            del seen[old]

    def view(self):
        """網頁讀的：{on, items（每一項：名字、看什麼、多久一次、什麼時候說、不算的、最後一次、讀不到的原因、現在清單上的每一件；你加的多帶 mine＝存的那一份）,
        lines（對話裡的那幾則，shown＝開著開關時寫的）, problems（checks、check_add 兩節寫錯的地方；你加的讀法檔改了認不得的）}。"""
        views = self.svc.spec.get("views") or {}
        items = []
        for it in self.items:
            st = self.state["items"].get(it["name"]) or {}
            sp = it.get("mine")
            now = [self._now_line(sp, v, st["read"]) for v in st["keys"].values()] if sp and st else [x["line"] for x in (st.get("keys") or {}).values()]
            items.append({"name": it["name"], "label": it["label"], "view": it["view"], "what": (views.get(it["view"]) or {}).get("desc", ""),
                          "every": it["every"], "say": it["say"], "skip": it["skip"], "last": st.get("last", ""), "problem": st.get("problem", ""),
                          "now": now, "mine": sp})
        lost = [f"你加的「{sp['name']}」讀法檔的 check_add 一節認不得（{sp['thing']}），沒有看：改讀法檔或移除" for sp in self.added
                if not any(it.get("mine") is sp for it in self.items)]
        return {"domain": self.domain, "on": bool(self.on()), "items": items, "lines": self.state["lines"], "problems": self.problems + lost}

    # ---- 存檔 ----
    def _load(self, name="state.json"):
        try:
            with open(os.path.join(self.store, name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _write(self, name, text):
        os.makedirs(self.store, exist_ok=True)
        path = os.path.join(self.store, name)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)

    def _save(self):
        text = json.dumps(self.state, ensure_ascii=False)
        if text == self.saved:
            return
        self._write("state.json", text)
        self.saved = text
