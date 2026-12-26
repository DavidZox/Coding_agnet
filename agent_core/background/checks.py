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
秒數在讀法檔（every_sec），留幾則在 config.py 的 CHECK_LINES_MAX，開關是 AGENT_CHECK_AUTO（網頁左側「背景」）。"""
import json
import os
import time
from datetime import datetime

from skills_system.scripts import api_query_cmd as aq
from ..common.config import CHECK_LINES_MAX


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


class Checks:
    """一個領域的定期檢查。svc：讀法檔（_api_common.Service）；base：它的網址；store：存檔的資料夾（<根>/<領域>，名字就是網頁上寫的領域）；fetch(view) → (data, error)（沒給用 api_query 的
    Ctx.fetch，每一次讀一份新的）；on()：開關（第一圈才開始問：網頁的背景建好之後由 track.Service 接上）；clock：現在的時間（重播換成假的）；
    name(節, 值)：東西怎麼寫（同一個領域有推來的事件監看時由 track.Service 接上它的名字：工作包寫「名字」）。problem：程式出錯的原因（Service 寫）。"""

    def __init__(self, svc, base, store, fetch=None, on=lambda: False, clock=time.time, name=lambda node, value: value):
        self.svc, self.base, self.store, self.fetch, self.on, self.clock, self.name = svc, base, store, fetch, on, clock, name
        self.domain, self.problem = os.path.basename(store.rstrip("/")), ""
        self.items, self.problems = items_from(svc.spec)
        loaded = self._load()
        self.resumed = loaded is not None
        self.state = loaded or {"items": {}, "lines": [], "off": None, "seq": 0}
        self.was_on, self.saved = None, None

    # ---- 一圈 ----
    def tick(self, force=""):
        """到時間的每一項讀一次（force：這一項馬上讀）；開關剛打開時說一次關著的時候有幾件。"""
        now = self.clock()
        on = self._switch(now)
        for it in self.items:
            st = self.state["items"].setdefault(it["name"], {"keys": {}, "at": 0, "read": 0, "first": True, "problem": "", "last": ""})
            if force != it["name"] and now - st["at"] < it["every"]:
                continue
            st["at"] = now
            self._look(it, st, now, on)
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

    def _rows(self, it, now):
        """讀那個查法 → ({key: {line, plain, objs}}, 讀不到的原因)。line 帶「多久前」（那一次讀的），plain 不帶（解除時用）。"""
        ctx, view = self._ctx(), self.svc.spec["views"][it["view"]]
        data, err = ctx.fetch(view)
        if err:
            return None, f"讀不到：{str(err).splitlines()[0][:160]}"
        ready = view.get("ready")
        if ready and not aq.get_path(data, ready["field"]):          # 空的、0、false 都算還沒好（跟 api_query 一樣）
            return None, ready.get("text") or f"{ready['field']} 是空的"
        stamp = aq.get_path(data, view["stamp"]) if view.get("stamp") else None
        at = float(stamp) if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) else now
        lk, out = aq.lookups(view, data), {}
        for r in aq.view_rows(view, data):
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

    # ---- 給別的部分讀 ----
    def listed(self):
        """推來的事件用（#185）：(現在清單上說到的東西 {(節, 值): 那一項的名字}, 最後一次讀到的時間——都還沒讀到過是 0)。"""
        objs, read = {}, 0
        for it in self.items:
            st = self.state["items"].get(it["name"]) or {}
            if st.get("first", True):
                continue
            read = max(read, st["read"])
            for v in st["keys"].values():
                for o in v["objs"]:
                    objs.setdefault(tuple(o), it["label"])
        return objs, read

    def view(self):
        """網頁讀的：{on, items（每一項：名字、看什麼、多久一次、什麼時候說、不算的、最後一次、讀不到的原因、現在清單上的每一件）, lines（對話裡的那幾則，
        shown＝開著開關時寫的）, problems（checks 一節寫錯的地方）}。"""
        views = self.svc.spec.get("views") or {}
        items = []
        for it in self.items:
            st = self.state["items"].get(it["name"]) or {}
            items.append({"name": it["name"], "label": it["label"], "view": it["view"], "what": (views.get(it["view"]) or {}).get("desc", ""),
                          "every": it["every"], "say": it["say"], "skip": it["skip"], "last": st.get("last", ""), "problem": st.get("problem", ""),
                          "now": [x["line"] for x in (st.get("keys") or {}).values()]})
        return {"domain": self.domain, "on": bool(self.on()), "items": items, "lines": self.state["lines"], "problems": self.problems}

    # ---- 存檔 ----
    def _load(self):
        try:
            with open(os.path.join(self.store, "state.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _save(self):
        text = json.dumps(self.state, ensure_ascii=False)
        if text == self.saved:
            return
        os.makedirs(self.store, exist_ok=True)
        path = os.path.join(self.store, "state.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)
        self.saved = text
