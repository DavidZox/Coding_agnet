"""定期檢查（框架討論紀錄第八十七、八十九次；推來的事件第 3 段之 ③b）：每一項＝看什麼（讀法檔的一個查法）＋多久一次＋什麼時候說。
跟追蹤、推來的事件監看在同一圈（agent_core/background/track.py 的 Service），不另做排程；全部是程式，不叫 AI。

- 有哪幾項：讀法檔的 checks 一節（內建的，人改；例：「要人處理」＝讀 interruptions、5 秒一次、有新的與解除的才說、等級 info 的不說）。
- 讀：跟 api_query 同一套（Ctx.fetch → view_rows、key_text、render_field；ready 不成立＝清單還算不出來）；重播與測試把 fetch 換成照錄到的回答給。
- 比：照查法的 key 跟上一次比——多了的＝新的一件、少了的＝解除；一次讀到的變化程式寫成一則（幾點、每一件一行：查法的 state 欄位加上「多久前」的欄位，
  東西照 name() 寫名字；解除的寫列了多久）。第一次讀只記下來（之前就在清單上的不算新的）；讀不到（連不上、清單還算不出來）記在那一項的 problem，
  不當成「都解除了」。
- 說不說：開關（on）開著才在對話裡出；關著照樣讀、照樣比、那一頁看得到；打開時不補發，只說一次「關著的時候（幾點～幾點）新的 N 件、解除 M 件」。
  第一圈接著存檔看上一次停下來時開著嗎（關著停的、這一次開著開始，照「打開了」說；跟推來的事件的開關一樣）。
- 給推來的事件（待辦 #185）：listed()——現在清單上說到的東西（checks 一節的 objects：知識拓樸的節 → 欄位）、是哪一項的清單、最後一次讀到的時間；
  監看拿來判一件說到的東西是不是都不在清單上了。
- 存：<存檔>/state.json（每一項上一次的清單、最後一次的結果、對話裡的那幾則、開關關著的那一段）；重新啟動接著比，已經在清單上的不再當成新的說。
- 你加的（③b 後半，框架討論紀錄第九十一、九十二次；網頁「新增一項」與 /check add 用點的，按鈕都是程式從讀法檔的 check_add 一節與系統現在的名單列的，不叫 AI）：
  某個東西的現況（一個或全部的車、工作包、站；看現況或一欄；變了才說，或低於多少才說——新加的一項第一次看條件已經成立也說）、
  太久沒動（還沒做完的工作包，讀法檔寫的那幾欄都沒變超過幾分鐘才說，同一步只說一次；從第一次看起算；內建那一項的清單上有它（系統自己判了，例：調度系統的「要人處理」）就不另外說）。
  一項一個開關（關著不看）；存在 <存檔>/added.json（重新開還在），改了從第一次看重新開始。
- 系統推來時馬上看一次（wake）：推來的一件開了或多了東西，勾了這一格、說到同一個東西的你加的那幾項馬上看一次，看到的寫進推來的那一件（監看叫），對話裡不另外說。
秒數在讀法檔（every_sec），留幾則在 config.py 的 CHECK_LINES_MAX、你加的最短幾秒與按鈕是 CHECK_ADD_*，開關是 AGENT_CHECK_AUTO（網頁左側「背景」）。"""
import json
import os
import time
from datetime import datetime

from skills_system.scripts import api_query_cmd as aq
from ..common.config import CHECK_ADD_EVERY, CHECK_ADD_EVERY_MIN, CHECK_ADD_STILL, CHECK_ADDED_NAME, CHECK_LINES_MAX

KINDS = {"now": "某個東西的現況", "still": "太久沒動"}      # 你加的兩種（第三種「自己寫一句」要 AI 看，第 ④ 段才做）
NOW_ALL = "現況"                                             # 「看哪一樣」的第一個：查法的 state 欄位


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
    """名字後面接「的」：名字是中文或「」結尾的不空格（「名字」的、全部的車的），其他空一格（amr_07 的）。"""
    return text if not text or text.endswith("」") or "\u3400" <= text[-1] <= "\u9fff" else text + " "


def kinds_from(spec):
    """讀法檔的 check_add 一節（網頁「新增一項」與 /check add 可以挑的；人改）→ ({東西: {view, name, fields, below, still, open}}, [寫錯的地方])：
    東西用知識拓樸的節（例：車、工作包）；view 是讀哪一個查法（要有 key；名單就是它現在的每一筆）；name 是寫名字的欄位（沒寫照 key 的寫法）；
    fields 是「看哪一樣」除了現況以外可以挑的欄位、below 是其中可以選「低於多少才說」的；still 是「太久沒動」看哪幾欄都沒變（沒寫就不能選）；
    open 是還沒做完的條件（欄位=值，對到一個就算；沒寫是名單上每一個）；with 是跟它相關的東西（{節: 欄位}，例：工作包負責的車）——它或相關的東西在內建那一項的清單上，
    太久沒動先不說。欄位都要在查法的 fields；「_」開頭的是說明。"""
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
        lists = {n: k.get(n) or [] for n in ("fields", "below", "still", "open")}
        wrong = [n for n in ("fields", "below", "still") if not isinstance(lists[n], list) or not all(isinstance(p, str) and p in paths for p in lists[n])]
        if not isinstance(lists["open"], list) or not all(isinstance(x, str) and "=" in x for x in lists["open"]):
            wrong.append("open")
        if "below" not in wrong and not set(lists["below"]) <= set(lists["fields"]):
            wrong.append("below")
        if k.get("name") is not None and k.get("name") not in paths:
            wrong.append("name")
        if not isinstance(k.get("with") or {}, dict) or not all(isinstance(p, str) and p in paths for p in (k.get("with") or {}).values()):
            wrong.append("with")
        if wrong:
            bad.append(f"check_add 的「{thing}」：{'、'.join(wrong)} 寫錯（欄位要在查法 {k['view']} 的 fields；below 要在 fields 裡；open 寫成「欄位=值」；with 寫成 {{節: 欄位}}）")
            continue
        out[thing] = {"view": k["view"], "name": k.get("name") or "", "with": dict(k.get("with") or {}), **lists}
    return out, bad


def _spec(raw):
    """你加的一項（網頁、/check add 送來的，或 added.json 讀的）→ 固定的欄位：kind（KINDS）、thing（東西）、which（哪一個的 key；空的＝全部）、
    field（看哪一欄；空的＝現況）、below（低於多少才說；None＝變了才說）、every（幾秒看一次）、minutes（太久沒動：幾分鐘）、wake（系統推來時馬上看一次）、
    on（開關）、name、say（程式取的名字與那一句）、at（加的時間）。型別不對的留原樣給 Checks.check 說。"""
    raw = raw if isinstance(raw, dict) else {}
    return {"kind": str(raw.get("kind") or ""), "thing": str(raw.get("thing") or ""), "which": str(raw.get("which") or ""),
            "field": str(raw.get("field") or ""), "below": raw.get("below"), "every": raw.get("every"), "minutes": raw.get("minutes"),
            "wake": bool(raw.get("wake")), "on": raw.get("on", True) is not False, "name": str(raw.get("name") or ""),
            "say": str(raw.get("say") or ""), "at": raw.get("at")}


def _diff(old, new):
    """現況變了：哪幾欄、從什麼變成什麼（沒有寫「沒有」）。"""
    names = list(dict.fromkeys(list(old) + list(new)))
    return "；".join(f"{n}：{old.get(n, '沒有')} → {new.get(n, '沒有')}" for n in names if old.get(n) != new.get(n))


class Checks:
    """一個領域的定期檢查。svc：讀法檔（_api_common.Service）；base：它的網址；store：存檔的資料夾（<根>/<領域>，名字就是網頁上寫的領域）；fetch(view) → (data, error)（沒給用 api_query 的
    Ctx.fetch，每一次讀一份新的）；on()：開關（第一圈才開始問：網頁的背景建好之後由 track.Service 接上）；clock：現在的時間（重播換成假的）；
    name(節, 值)：東西怎麼寫（同一個領域有推來的事件監看時由 track.Service 接上它的名字：工作包寫「名字」）。problem：程式出錯的原因（Service 寫）。
    items：內建的（讀法檔的 checks 一節）加上你加的（mine 是存的那一份，added.json）；kinds：讀法檔的 check_add 一節（kinds_from）。"""

    def __init__(self, svc, base, store, fetch=None, on=lambda: False, clock=time.time, name=lambda node, value: value):
        self.svc, self.base, self.store, self.fetch, self.on, self.clock, self.name = svc, base, store, fetch, on, clock, name
        self.domain, self.problem = os.path.basename(store.rstrip("/")), ""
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
        mine = [{"name": sp["name"], "label": sp["name"], "view": self.kinds[sp["thing"]]["view"], "every": float(sp["every"]), "skip": [], "objects": {},
                 "say": sp["say"], "mine": sp} for sp in self.added if sp["kind"] in KINDS and sp["thing"] in self.kinds and _num(sp["every"])]
        self.items = self.builtin + mine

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
        """一件寫成一行：查法的 state 欄位（沒寫是不算「多久前」的全部）加上「多久前」的欄位；東西（objects 的欄位）照 name() 寫。"""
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
        out = {}
        for r in rows:
            if any(_hit(r, c) for c in it["skip"]):
                continue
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
        """一個東西的名字（不帶種類）：讀法檔寫了名字的欄位用它（加「」）；key 有名稱表的照名稱表；其他照 name()（同一個領域的監看學到的名字）。"""
        name = aq.get_path(r, k["name"]) if k["name"] else None
        if not aq.is_empty(name):
            return f"「{aq.as_text(name)}」"
        if view["key"].get("name"):
            return aq.key_text(view, r, ctx)
        return self.name(thing, aq.as_text(aq.get_path(r, view["key"]["path"])))

    def roster(self, thing, kind="now"):
        """系統現在的名單（「哪一個」的按鈕）→ ({key: 名字}, 讀不到的原因)：那一種東西的查法現在的每一筆；太久沒動只列還沒做完的。"""
        k = self.kinds[thing]
        view = self.svc.spec["views"][k["view"]]
        rows, ctx, _, _, err = self._read(view, self.clock())
        if err:
            return {}, err
        out = {}
        for r in rows:
            key = aq.get_path(r, view["key"]["path"])
            if aq.is_empty(key) or (kind == "still" and k["open"] and not any(_hit(r, c) for c in k["open"])):
                continue
            out.setdefault(aq.as_text(key), self._who(thing, k, view, r, ctx))
        return out, ""

    def _target(self, sp, roster):
        if sp["which"]:
            return roster.get(sp["which"]) or sp["which"]
        return ("全部還沒做完的" if sp["kind"] == "still" and self.kinds[sp["thing"]]["open"] else "全部的") + sp["thing"]

    def _words(self, sp, roster):
        """程式取的名字（看什麼、哪一個、低於多少或幾分鐘都在名字裡：同一個東西可以加兩個門檻）與那一句（網頁「程式寫的」、存好的卡片、/check 都是這一句）。"""
        k, target = self.kinds[sp["thing"]], self._target(sp, roster)
        view = self.svc.spec["views"][k["view"]]
        lead = " " if target[:1].isascii() and target[:1].isalnum() else ""
        wake = "；系統推來時馬上看一次（結果併進推來的那一件）" if sp["wake"] else ""
        if sp["kind"] == "still":
            lists = "、".join(f"「{it['label']}」" for it in self.builtin)
            near = "或它的" + "、".join(_label(view, p).split("（")[0] for p in k["with"].values()) if k["with"] else ""
            return (f"{target if sp['which'] else sp['thing']}停超過 {sp['minutes']:g} 分鐘",
                    f"每 {_every(sp['every'])}看{lead}{target}，{'、'.join(_label(view, p).split('（')[0] for p in k['still'])}都沒變超過 {sp['minutes']:g} 分鐘才說；同一步只說一次"
                    + (f"；{lists}的清單上有它{near}（系統自己判了）就不另外說" if lists else "") + wake)
        what = _label(view, sp["field"]) if sp["field"] else NOW_ALL
        when = f"低於 {sp['below']:g}" if sp["below"] is not None else ""
        return (f"{_after(target)}的{what}{when}", f"每 {_every(sp['every'])}看{lead}{_after(target)}的{what}，{when + ' 才說' if when else '變了才說'}{wake}")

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
        if sp["kind"] == "now":
            if sp["field"] and sp["field"] not in k["fields"]:
                bad.append(f"看哪一樣要是{NOW_ALL}或{'、'.join(_label(view, p) for p in k['fields'])}")
            if sp["below"] is not None:
                n = _num(sp["below"])
                if n is None or sp["field"] not in k["below"]:
                    bad.append(f"「低於」只能配{'、'.join(_label(view, p) for p in k['below']) or '…（讀法檔沒有寫可以比大小的欄位）'}，要寫數字")
                else:
                    sp["below"] = n
            sp["minutes"] = None
        else:
            if not k["still"]:
                bad.append(f"{sp['thing']}不能選太久沒動（讀法檔沒有寫看哪幾欄）")
            m = _num(sp["minutes"])
            if m is None or m <= 0:
                bad.append("多久算太久要寫分鐘數（大於 0）")
            else:
                sp["minutes"] = m
            sp["field"], sp["below"] = "", None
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
        """「新增一項」的按鈕（程式從讀法檔的 check_add 一節與系統現在的名單列的，不叫 AI）→ {domain, kinds, things [{name, still}], thing, view, roster [{key, label}],
        roster_error, fields [{path（空的＝現況）, label, below}], still（太久沒動看的那幾欄）, every, still_min, min_every, problems}。"""
        things = [{"name": n, "still": bool(k["still"])} for n, k in self.kinds.items()]
        if thing not in self.kinds or (kind == "still" and not self.kinds[thing]["still"]):       # 換到太久沒動時，不能選的那一種換成第一個能選的
            thing = next((t["name"] for t in things if kind != "still" or t["still"]), "")
        out = {"domain": self.domain, "kinds": KINDS, "things": things, "thing": thing, "every": list(CHECK_ADD_EVERY), "still_min": list(CHECK_ADD_STILL),
               "min_every": CHECK_ADD_EVERY_MIN, "problems": self.problems}
        if thing:
            k = self.kinds[thing]
            view = self.svc.spec["views"][k["view"]]
            roster, err = self.roster(thing, kind)
            names = [_label(view, p).split("（")[0] for p in _state_paths(view)]            # 括號裡的說明不放進按鈕（太久沒動那一列也一樣）
            out.update(view=view.get("label") or k["view"], roster=[{"key": key, "label": label.strip("「」")} for key, label in roster.items()], roster_error=err,
                       fields=[{"path": "", "label": f"{NOW_ALL}（{'、'.join(names[:6])}{'…' if len(names) > 6 else ''}）", "below": False}]
                       + [{"path": p, "label": _label(view, p), "below": p in k["below"]} for p in k["fields"]],
                       still=[_label(view, p).split("（")[0] for p in k["still"]])
        return out

    def _things(self, sp, now):
        """你加的一項讀一次 → ({key: {who, parts（欄位的名字 → 字）, line, 低於：value、low；太久沒動：sig}}, 讀不到的原因)。"""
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
            elif sp["below"] is not None:
                raw = aq.get_path(r, sp["field"])
                num = None if aq.as_text(raw) in (_field(view, sp["field"]).get("codes") or {}) else _num(raw)
                v["value"], v["low"] = num, num is not None and num < sp["below"]
            out[aq.as_text(key)] = v
        return out, ""

    def _look_mine(self, it, st, now, on, quiet=False):
        """你加的一項看一次：變了才說（第一次只記下來）、低於多少（變成低於、不低於了才說；第一次看已經低於也說）、太久沒動（超過幾分鐘、同一步說一次；
        內建那一項的清單上有它或相關的東西（with，例：負責的車離線）就先不說）；quiet（系統推來時看的）：照樣記，不在對話裡說。"""
        sp = it["mine"]
        cur, err = self._things(sp, now)
        if err:
            st["problem"] = f"{_hms(now)} {err}"
            return
        old, first = st["keys"], st["first"]
        st["problem"], st["read"], st["first"] = "", now, False
        text, said, view = [], [], self.svc.spec["views"][it["view"]]
        out = f"{view.get('label') or it['view']}裡沒有了"
        if sp["kind"] == "still":
            listed = self.listed()[0]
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
        elif sp["below"] is None:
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
        else:
            b = sp["below"]
            down = [key for key, v in cur.items() if v["low"] and not (old.get(key) or {}).get("low")]
            up = [key for key, v in old.items() if v.get("low") and not (cur.get(key) or {}).get("low")]
            if down:
                text += [f"低於 {b:g} 了" + ("（第一次看就是）" if first else "") + "："] + [
                    f"- {cur[key]['line']}" + (f"（上一次 {'、'.join(old[key]['parts'].values())}）" if key in old else "") for key in down]
            if up:
                text += [f"不低於 {b:g} 了："] + [f"- {cur[key]['line']}" if key in cur else f"- {old[key]['who']}（{out}）" for key in up]
            said = down + up
            low = [key for key, v in cur.items() if v["low"]]
            summary = f"{len(low)} 個低於 {b:g}" if low else f"沒有低於 {b:g}"
        if sp["which"] and sp["kind"] != "still":
            one = cur.get(sp["which"])
            summary = (f"{'｜'.join(f'{n} {t}' for n, t in one['parts'].items())}，{summary}" if one else f"名單上沒有這個{sp['thing']}（{sp['which']}）")
        st["keys"] = cur
        st["last"] = f"{_hms(now)} {summary}"
        if text and not quiet:
            self._line(it["name"], "\n".join([f"「{it['label']}」{_hms(now)}："] + text), now, on, said)
            if not on:
                self.state["off"]["new"] += len(said)

    def _now_line(self, sp, v, at):
        """卡片上「現在」與推來的那一件看到的一行：太久沒動加上多久沒變；低於多少的標出來。"""
        if sp["kind"] == "still":
            return f"{v['line']}｜{_span(max(0.0, at - v['since']))}沒變（{_hms(v['since'])} 起）"
        if sp["below"] is not None:
            return v["line"] + (f"（低於 {sp['below']:g}）" if v.get("low") else f"（沒有低於 {sp['below']:g}）")
        return v["line"]

    def wake(self, things):
        """推來的一件開了或多了東西（推來的事件監看叫；things：[[節, 值]]）→ [寫進那一件的字]：開著、勾了「系統推來時」、說到同一個東西的你加的那幾項
        馬上看一次；看到的變化照樣記，不在對話裡另外說（結果在推來的那一件）。"""
        out, now = [], self.clock()
        for it in self.items:
            sp = it.get("mine")
            keys = [v for n, v in things if sp and n == sp["thing"] and (not sp["which"] or v == sp["which"])]
            if not keys or not sp["on"] or not sp["wake"]:
                continue
            st = self._st(it)
            self._look_mine(it, st, now, False, quiet=True)
            if st["problem"]:
                out.append(f"定期檢查「{it['label']}」{_hms(now)} 看了：{st['problem'][9:]}")
                continue
            seen = [self._now_line(sp, st["keys"][key], now) for key in keys if key in st["keys"]]
            out.append(f"定期檢查「{it['label']}」{_hms(now)} 看了：" + ("；".join(seen) or f"名單上沒有{'、'.join(keys)}"))
        if out:
            self._save()
        return out

    # ---- 給別的部分讀 ----
    def listed(self):
        """推來的事件用（#185）：(現在清單上說到的東西 {(節, 值): 那一項的名字}, 最後一次讀到的時間——都還沒讀到過是 0)。"""
        objs, read = {}, 0
        for it in self.builtin:
            st = self.state["items"].get(it["name"]) or {}
            if st.get("first", True):
                continue
            read = max(read, st["read"])
            for v in st["keys"].values():
                for o in v["objs"]:
                    objs.setdefault(tuple(o), it["label"])
        return objs, read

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
