"""推來的事件與定期檢查的白話簡報（同一個資料夾的 build_deck.py 排）的資料（不是專案的程式）：照現在的程式、內容與錄好的一段算出簡報要的事實，
寫成一個 JSON。做法照 docs/harness說明/deck_data.py：檔案:行號、數字與原文都現找，程式改了重產一次就跟著改；要指的那一行找不到就停，不產生。

- 程式在哪（WHERE）：背景監看的三支（track.py 每秒一圈、watch.py 推來的事件、checks.py 定期檢查）、推來的事件表的讀法（pushtable.py）、
  網頁的入口與畫法、設定——每一個要指的地方照那一行的字找行號。
- 內容（人改的）：推來的事件表（幾列、是與否、這一段用到的那幾列）、讀法檔的 checks 一節與它讀的查法、流程卡（對象、名字從哪一筆來、結束的幾種）、
  資料地圖的關係（欄位 → 東西）。
- 數字：config.py 的秒數、上限與兩個開關的出廠值。
- 一段真的（預設：車斷線最新錄的；evals/rmf_sim/incidents.py run 錄的事件與每秒的「要人處理」清單）：照 incidents.replay_checks 的做法重播——
  假時鐘每秒一圈、同一圈先定期檢查再推來的事件（跟 track.Service 一樣）、兩個開關都開著、不用 docker、不叫 AI——每一圈記下變了什麼：每一筆 WARN、ERROR
  對到表上哪一列、合進哪一件與為什麼，定期檢查寫的每一則，清單上出現過與都不在了，每一版通知（多了哪幾行），結束；學起來的名字與結束了的工作包。
- 你加的（③b 後半）：讀法檔的 check_add 一節（每一種東西：看哪一樣、哪幾欄能比低於、太久沒動看哪幾欄、什麼算還沒做完、相關的東西）、「新增一項」按鈕的數字；
  同一段重播再跑一次、加上 MINE 那兩項（跟同一個資料夾的 web_add.py 在網頁上點的一樣，在第一圈之後加——時間才跟它拍的圖一樣）：名字與那一句、說的每一則、
  太久沒動每一次看到的（從幾點起算、換一步重算、做完不再看）與夠久了先不說的每一次（清單上有它、還是靠相關的東西認得）、寫進推來的那一件的每一行。
- 怎麼量的：每一個劇本最新錄的一段照現在的程式重播、核對（incidents.watch_check、checks_check；只讀，不寫回錄好的資料夾）。
- 交給 AI 寫（④a）：evals/rmf_sim/incident_ai.py 量的結果（~/cah_eval/rmf_sim/incident_ai/，只讀）——走一次＝26b 第 1 次車斷線開頭那一件（AI 收到的字照
  calls.jsonl 原樣、照來源分段，回的、核對）；量到的＝不加的兩層（facts）、26b 與 e4b 每一次、七段疊在一起（overlay）、盲判（*_blind：verdicts.json 與 blind_key.json）。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/推來的事件與定期檢查/deck_data.py <輸出的 JSON> [錄好的一段的資料夾]
"""
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path[0:0] = [str(PROJECT), str(PROJECT / "evals" / "rmf_sim")]
import incidents                                   # noqa: E402  重播與核對（evals/rmf_sim/incidents.py）
import sim                                         # noqa: E402  模擬的設定：技能書在哪、讀法檔
from agent_core.background import checks, watch    # noqa: E402
from agent_core.common import config               # noqa: E402
from agent_core.retrieval import flowcards, pushtable, walker  # noqa: E402

DOMAIN = incidents.DOMAIN_DIR
CASE = "offline"                                   # 預設拿來走一次的劇本（車斷線）
MINE = ({"kind": "now", "thing": "車", "which": "tb1", "field": "battery_pct", "below": 30, "every": 60, "wake": True},   # 你加的兩項：跟 web_add.py 點的一樣
        {"kind": "still", "thing": "工作包", "which": "", "minutes": 1, "every": 5, "wake": True})                    # （錄的一段只有幾分鐘：1 分鐘、每 5 秒）
B = "agent_core/background/"
WHERE = {                                          # 簡報要指的地方：鍵 → (檔案, 那一行有的字, 從有這個字的那一行之後找)
    "tick": (B + "track.py", "def tick(self):", "class Service"),
    "tick_checks": (B + "track.py", "self._check(c)", "def tick(self):"),
    "tick_watch": (B + "track.py", "self._look(w)", "def tick(self):"),
    "wire": (B + "track.py", "w.listed, w.wake, c.name = c.listed, c.wake, w.name_of", "class Service"),
    "build": (B + "track.py", "def service():", None),
    "w_read": (B + "watch.py", "def _read(self):", None),
    "w_row": (B + "watch.py", "def _row(self, r):", None),
    "w_level": (B + "watch.py", "not in pushtable.LEVELS:", "def _row"),
    "w_match": (B + "watch.py", "hit = pushtable.match(self.table", "def _row"),
    "w_values": (B + "watch.py", "def _values(self, r):", None),
    "w_learn": (B + "watch.py", "def _learn(self, r, values):", None),
    "w_name": (B + "watch.py", 'st["names"][values[obj][0]] =', "def _learn"),
    "w_ended": (B + "watch.py", 'say = self.ends.get(r["code"])', "def _learn"),
    "w_things": (B + "watch.py", "def _things(self, values):", None),
    "w_find": (B + "watch.py", "def _find(self, row):", None),
    "r1": (B + "watch.py", "# ① 壓住", "def _find"),
    "r2": (B + "watch.py", "# ② 同一個東西", "def _find"),
    "r188": (B + "watch.py", "（#188）", "def _find"),
    "r3": (B + "watch.py", "# ③ 沒有東西", "def _find"),
    "r4": (B + "watch.py", "# ④ 同時同一種", "def _find"),
    "r5_start": (B + "watch.py", "self._start(row)", "def _row"),
    "r5_loose": (B + "watch.py", "self.loose = [x for x in self.loose", "def _row"),
    "r5_pull": (B + "watch.py", "# ⑤ 前面放著的「否」", "def _join"),
    "w_settle": (B + "watch.py", "def _settle(self, now):", None),
    "w_mark": (B + "watch.py", 'inc["listed"] = mark = {', "def _settle"),
    "w_gone": (B + "watch.py", 'mark["gone"] = read', "def _settle"),
    "end_listed": (B + "watch.py", "跟對象都結束一樣再等 merge 秒", "def _settle"),
    "end_objects": (B + "watch.py", "elif objs and all(objs.values())", "def _settle"),
    "end_quiet": (B + "watch.py", 'elif now - inc["last"] >= self.nums["quiet"]:', "def _settle"),
    "w_notify": (B + "watch.py", "def _notify(self, now):", None),
    "n_first": (B + "watch.py", 'first = inc["version"] == 0 and', "def _notify"),
    "n_again": (B + "watch.py", 'again = inc["version"] > 0', "def _notify"),
    "n_chat": (B + "watch.py", 'inc["in_chat"] = n < self.nums["chat"]', "def _notify"),
    "w_rank": (B + "watch.py", "def rank(self, inc):", None),
    "w_switch": (B + "watch.py", "def _switch(self, now):", None),
    "w_render": (B + "watch.py", "def render(self, inc):", None),
    "w_save": (B + "watch.py", "def _save(self):", None),
    "w_archive": (B + "watch.py", "def _archive(self, inc):", None),
    "c_items": (B + "checks.py", "def items_from(spec):", None),
    "c_tick": (B + "checks.py", 'def tick(self, force=""):', None),
    "c_due": (B + "checks.py", 'now - st["at"] < it["every"]:', "def tick"),
    "c_rows": (B + "checks.py", "def _rows(self, it, now):", None),
    "c_skip": (B + "checks.py", 'if any(_hit(r, c) for c in it["skip"]):', "def _rows"),
    "c_look": (B + "checks.py", "def _look(self, it, st, now, on):", None),
    "c_problem": (B + "checks.py", 'st["problem"] = f"{_hms(now)} {err}"', "def _look"),
    "c_first": (B + "checks.py", 'if st["first"]:', "def _look"),
    "c_compare": (B + "checks.py", 'new = [k for k in cur if k not in st["keys"]]', "def _look"),
    "c_line": (B + "checks.py", 'self._line(it["name"],', "def _look"),
    "c_switch": (B + "checks.py", "def _switch(self, now):", None),
    "c_listed": (B + "checks.py", "def listed(self):", None),
    "c_save": (B + "checks.py", "def _save(self):", None),
    "c_kinds": (B + "checks.py", "def kinds_from(spec):", None),
    "c_options": (B + "checks.py", 'def options(self, thing="", kind="now"):', None),
    "c_add": (B + "checks.py", 'def add(self, raw, replace="", dry=False):', None),
    "c_words": (B + "checks.py", "def _words(self, sp, roster):", None),
    "c_mine": (B + "checks.py", "def _look_mine(self, it, st, now, on, quiet=False):", None),
    "c_since": (B + "checks.py", 'v["since"], v["said"] = (o["since"], o["said"])', "def _look_mine"),
    "c_with": (B + "checks.py", 'not any(tuple(x) in listed for x in v["with"])', "def _look_mine"),
    "c_wake": (B + "checks.py", "def wake(self, things):", None),
    "w_wake": (B + "watch.py", 'inc.setdefault("looked", []).extend(self.wake(fresh))', "def _join"),
    "t_change": (B + "track.py", "def check_change(self, what, body):", None),
    "cfg_add": ("agent_core/common/config.py", "CHECK_ADD_EVERY = ", None),
    "s_change": ("web_app/server.py", 'self.path.startswith("/api/checks/")', None),
    "h_form": ("web_app/static/index.html", "function drawCheckForm(", None),
    "cmd_add": ("web_app/commands.py", 'if lower == "/check add":', None),
    "t_load": ("agent_core/retrieval/pushtable.py", "def load(folder):", None),
    "t_match": ("agent_core/retrieval/pushtable.py", "def match(", None),
    "cfg_pushed": ("agent_core/common/config.py", "PUSHED_AUTO = ", None),
    "cfg_check": ("agent_core/common/config.py", "CHECK_AUTO = ", None),
    "cfg_tick": ("agent_core/common/config.py", "TRACK_TICK_SEC = ", None),
    "s_pushed": ("web_app/server.py", '"/api/pushed/state"', None),
    "s_checks": ("web_app/server.py", '"/api/checks/state"', None),
    "s_now": ("web_app/server.py", '"/api/checks/now"', None),
    "s_page": ("web_app/server.py", '"/api/pushed"', None),
    "p_switch": ("web_app/params.py", '"AGENT_PUSHED_AUTO": (', None),
    "p_page": ("web_app/pushed.py", "def view(", None),
    "h_pushed": ("web_app/static/index.html", "function renderPushed(", None),
    "h_card": ("web_app/static/index.html", "function drawPushedEntry(", None),
    "h_checks": ("web_app/static/index.html", "function renderChecks(", None),
    "h_page": ("web_app/static/index.html", "function drawChecks(", None),
    "cmd_check": ("web_app/commands.py", "def check_text(rest):", None),
    "ai_top": (B + "watch.py", 'top = {i["id"] for i in told[:self.nums["ai"]]}', "def _notify"),
    "ai_queue": (B + "watch.py", "def _ai_queue(", None),
    "ai_want": (B + "watch.py", "def want_ai(", None),
    "ai_done": (B + "watch.py", "def ai_done(", None),
    "ai_take": (B + "track.py", "def _take(", None),
    "ai_one": (B + "track.py", "def _ai_one(", None),
    "ai_looker": (B + "track.py", "def _looker(", None),
    "ai_snapshot": (B + "pushed_ai.py", "def snapshot(", None),
    "ai_gather": (B + "pushed_ai.py", "def gather(", None),
    "ai_write": (B + "pushed_ai.py", "def write(", None),
    "ai_check": (B + "pushed_ai.py", "def _check(", None),
    "ai_run": (B + "pushed_ai.py", "def run(", None),
    "ai_schema": ("agent_core/common/schemas.py", "def incident_answer_schema(", None),
    "ai_prompt": ("prompts/harness/pushed.md", "<!-- @incident_system -->", None),
    "ai_cfg": ("agent_core/common/config.py", "PUSHED_AI_MAX = ", None),
    "h_ai": ("web_app/static/index.html", "function pushedAi(", None),
}
AI_DIR = Path.home() / "cah_eval" / "rmf_sim" / "incident_ai"      # evals/rmf_sim/incident_ai.py 寫結果的地方（模擬的資料，不進專案）


def at(rel, needle, after=None):
    """rel 裡（after 那一行之後）第一個有 needle 的那一行 → 「檔案:行號」；找不到就停（簡報要指的那一行不在了：程式改了，先改 WHERE）。"""
    lines = (PROJECT / rel).read_text(encoding="utf-8").splitlines()
    start = 0
    if after:
        start = next((k for k, x in enumerate(lines) if after in x), None)
        if start is None:
            sys.exit(f"[停下來] {rel} 找不到「{after}」：程式改了，先改 deck_data.py 的 WHERE")
    for k in range(start, len(lines)):
        if needle in lines[k]:
            return f"{rel}:{k + 1}"
    sys.exit(f"[停下來] {rel} 找不到「{needle}」：程式改了，先改 deck_data.py 的 WHERE")


def hms(t):
    return datetime.fromtimestamp(t).strftime("%H:%M:%S")


def head():
    """現在的 commit，程式的資料夾有沒有還沒 commit 的改動（簡報封面寫）。"""
    got = subprocess.run(["git", "-C", str(PROJECT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(PROJECT), "status", "--porcelain", "--", "agent_core", "web_app", "skills_system"],
                           capture_output=True, text=True, check=True).stdout.strip()
    return got + ("（程式有還沒 commit 的改動）" if dirty else "")


def content():
    """人改的那幾份：推來的事件表、讀法檔的 checks 一節與它讀的查法、流程卡、資料地圖的關係；網頁多久來讀一次（index.html 的常數）。"""
    table = pushtable.load(str(DOMAIN))
    if not table or not table["rows"]:
        sys.exit(f"[停下來] {DOMAIN.name} 沒有推來的事件表，或讀不了：{(table or {}).get('problems')}")
    rows = table["rows"]
    spec = json.loads((DOMAIN / "rmf.service.json").read_text(encoding="utf-8"))
    items, bad = checks.items_from(spec)
    if bad or not items:
        sys.exit(f"[停下來] 讀法檔的 checks 一節：{bad or '沒有'}")
    views = []
    for it in items:
        v = spec["views"][it["view"]]
        fields = {f["path"]: f for f in v.get("fields") or []}
        views.append({"name": it["view"], "desc": v.get("desc", ""), "get": v.get("get", ""), "key": (v.get("key") or {}).get("path", ""),
                      "state": [{"path": p, "label": (fields.get(p) or {}).get("label") or (fields.get(p) or {}).get("title") or p}
                                for p in v.get("state") or []]})
    kinds, bad = checks.kinds_from(spec)
    if bad or not kinds:
        sys.exit(f"[停下來] 讀法檔的 check_add 一節：{bad or '沒有'}")

    def label(view, path, short=False):
        f = next((x for x in spec["views"][view].get("fields") or [] if x["path"] == path), {})
        name = f.get("label") or f.get("title") or path
        return name.split("（")[0] if short else name
    add = [{"thing": n, "view": k["view"], "view_label": spec["views"][k["view"]].get("label") or k["view"], "name": k["name"],
            "fields": [label(k["view"], x) for x in k["fields"]], "below": [label(k["view"], x) for x in k["below"]],
            "still": [label(k["view"], x, True) for x in k["still"]], "open": [f"{label(k['view'], c.partition('=')[0], True)} {c.partition('=')[2]}" for c in k["open"]],
            "with": {node: label(k["view"], x, True) for node, x in k["with"].items()}} for n, k in kinds.items()]
    parts, bad = walker.setup(str(sim.SKILLS), str(DOMAIN / "rmf.service.json"))
    if not parts:
        sys.exit(f"[停下來] 讀法檔的 track 一節：{'；'.join(bad)}")
    flow = parts["flow"]
    links = flowcards.related(flow, parts["maps"])[0]
    pairs = []
    for field, node in links(flow["label"][0]):     # 資料地圖〈事件〉的關係：每一種事件同一套（欄位 → 東西）
        if [field, node] not in pairs:
            pairs.append([field, node])
    html = (PROJECT / "web_app" / "static" / "index.html").read_text(encoding="utf-8")
    poll = {k: int(m.group(1)) / 1000 for k in ("PUSHED_POLL_MS", "CHECKS_POLL_MS") if (m := re.search(rf"const {k} = (\d+);", html))}
    if len(poll) < 2:
        sys.exit("[停下來] web_app/static/index.html 找不到 PUSHED_POLL_MS、CHECKS_POLL_MS（網頁多久來讀一次）")
    return {"table": {"file": f"skills_system/{DOMAIN.name}/{config.PUSHED_NAME}", "sheet": config.PUSHED_SHEET, "rows": len(rows),
                      "yes": sum(1 for r in rows if r["on"]), "no": sum(1 for r in rows if not r["on"]),
                      "bad": sum(1 for r in rows if r["problems"]), "unselected": len(table["unselected"]),
                      "head": table["head"], "by": {c: sum(1 for r in rows if r["category"] == c) for c in dict.fromkeys(r["category"] for r in rows)},
                      "press": [{"n": r["n"], "code": r["code"], "plain": r["plain"], "press": [x["code"] for x in r["press"]]} for r in rows if r["press"]]},
            "checks": [dict(it, every=int(it["every"])) for it in items], "views": views, "check_add": add, "add_kinds": dict(checks.KINDS),
            "flow": {"name": flow["name"], "object": flow["object"], "repeat": flow["repeat"], "label": list(flow["label"]),
                     "done": {"say": flow["steps"][-1]["say"], "codes": flow["steps"][-1]["codes"]}, "ends": flow["ends"]},
            "links": pairs, "poll": poll, "_table": table}


def walk(run_dir, table):
    """錄好的一段照現在的程式重播（incidents.replay_checks 的做法；事件資料庫與一圈的時間照 docs/harness說明/web_back.py：一筆紀錄在事件的時間
    之後 sim.TRACK_SEEN 秒才看得到（量過的），錄清單的那幾秒、錄完之後每秒一圈——時間才跟網頁的截圖一樣），每一圈記下變了什麼 → {name, title, events（照時間）, others（沒進任何一件的 WARN、ERROR）, incidents, back_on（車回來的時間）, nums, every, start}。"""
    rows = incidents.read_jsonl(run_dir / "events.jsonl")
    live = incidents.read_jsonl(run_dir / "api" / "live.jsonl")
    if not rows or not live:
        sys.exit(f"[停下來] {run_dir} 沒有事件或沒有錄清單（要 incidents.py run 錄的）")
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    parts, _ = walker.setup(str(sim.SKILLS), str(DOMAIN / "rmf.service.json"))
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]["rmf"]
    end = max(incidents.epoch_of(rows[-1]["ts"]), live[-1]["at"])
    now = [live[0]["at"]]

    class Source(sim.Recorded):                     # 錄下來的這一段當成事件資料庫（跟 web_back.py 的 Events 一樣：從頭讀）
        def latest(self):
            return 0
    out, seen = [], {"lines": set(), "rows": set(), "names": set(), "ended": set(), "ver": {}, "mark": {}, "status": {}, "told": {}}
    with tempfile.TemporaryDirectory(prefix="deck_walk_") as tmp:
        w = watch.Watch(str(DOMAIN), str(Path(tmp) / "pushed"), Source(rows, lambda: now[0]), parts, on=lambda: True, clock=lambda: now[0])
        c = checks.Checks(svc, "http://replay", str(Path(tmp) / "checks" / DOMAIN.name), fetch=incidents.live_fetch(live, now),
                          on=lambda: True, clock=lambda: now[0])
        w.listed, w.wake, c.name = c.listed, c.wake, w.name_of     # 跟 track.Service 接的一樣
        label = w.flow["label"]
        steps = [x["at"] for x in live]
        while steps[-1] < end + w.nums["quiet"] + 60:
            steps.append(steps[-1] + 1)
        for now[0] in steps:
            c.tick()
            for ln in c.state["lines"]:
                if ln["id"] not in seen["lines"]:
                    seen["lines"].add(ln["id"])
                    out.append({"kind": "check", "t": hms(now[0]), "text": ln["text"], "new": len(ln["new"]), "gone": len(ln["gone"])})
            w.tick()
            for k, name in w.state["names"].items():
                if k not in seen["names"]:
                    seen["names"].add(k)
                    src = next(r for r in rows if r["code"] == label[0] and str((r.get("fields") or {}).get(label[1])) == name)
                    out.append({"kind": "name", "t": hms(incidents.epoch_of(src["ts"])), "code": src["code"], "level": src["level"].upper(),
                                "field": label[1], "name": name, "thing": watch._words(w.flow["object"], w.name_of(w.flow["object"], k))})
            for k, e in w.state["ended"].items():
                if k not in seen["ended"]:
                    seen["ended"].add(k)
                    out.append({"kind": "ended", "t": hms(e["t"]), "code": e["code"], "say": e["say"],
                                "thing": watch._words(w.flow["object"], w.name_of(w.flow["object"], k))})
            for inc in w.state["incidents"]:
                iid = inc["id"]
                for s in inc["rows"]:
                    if s["id"] not in seen["rows"]:
                        seen["rows"].add(s["id"])
                        hit = pushtable.match(table, s["code"], s["fields"])
                        out.append({"kind": "row", "t": hms(s["t"]), "read": hms(now[0]), "inc": iid, "code": s["code"], "level": s["level"],
                                    "on": s["on"], "n": hit["n"] if hit else None, "plain": w._fill(s["plain"], [s]), "fields": s["fields"],
                                    "things": [watch._words(n, w.name_of(n, v)) for n, v in s["things"]], "why": s["why"]})
                mark = inc.get("listed")
                sig = json.dumps(mark and [mark["things"], mark["gone"]])              # 每一次讀都會換「那一次讀的時間」：只看說到的東西與都不在了
                if mark and seen["mark"].get(iid) != sig:
                    seen["mark"][iid] = sig
                    out.append({"kind": "mark", "t": hms(now[0]), "inc": iid, "label": mark["label"],
                                "things": [watch._words(n, w.name_of(n, v)) for n, v in mark["things"]],
                                "gone": hms(mark["gone"]) if mark["gone"] is not None else None})
                if inc["version"] != seen["ver"].get(iid, 0):
                    seen["ver"][iid] = inc["version"]
                    told, before = inc["told"], seen["told"].get(iid) or {"lines": [], "status": "open"}
                    seen["told"][iid] = told
                    out.append({"kind": "notice", "t": hms(inc["told_at"]), "inc": iid, "version": inc["version"], "title": told["title"],
                                "status": told["status"], "count": told["count"], "things": told["things"], "lines": told["lines"],
                                "added": [x for x in told["lines"] if x not in before["lines"]], "asks": told["asks"], "end": told["end"],
                                "chat": inc["in_chat"]})
                if inc["status"] != seen["status"].get(iid):
                    seen["status"][iid] = inc["status"]
                    out.append({"kind": "status", "t": hms(now[0]), "inc": iid, "status": inc["status"], "end": inc["end"]})
        others = []
        for r in rows:
            if str(r.get("level", "")).upper() not in pushtable.LEVELS or r["id"] in seen["rows"]:
                continue
            hit = pushtable.match(table, r["code"], r.get("fields") or {})
            others.append({"t": hms(incidents.epoch_of(r["ts"])), "code": r["code"], "level": r["level"].upper(), "n": hit["n"] if hit else None,
                           "on": bool(hit and hit["on"]), "part": (w.events.get(r["code"]) or {}).get("part", ""), "plain": w._fill(hit["plain"], [{"code": r["code"], "fields": r.get("fields") or {}}]) if hit else ""})
        incs = [w.render(i) for i in w.state["incidents"] if i["status"] != watch.MERGED]
    back_on = next((hms(incidents.epoch_of(r["ts"])) for r in rows                 # 車回來：車隊資料彙整的分類離開 OFFLINE（第 19 頁）
                    if r["code"] == "REG_ROBOT_STATUS" and (r.get("fields") or {}).get("prev") == "OFFLINE"), "")
    order = {"check": 0, "name": 1, "row": 2, "ended": 3, "mark": 4, "notice": 5, "status": 6}
    out.sort(key=lambda e: (e["t"], order[e["kind"]]))
    return {"name": run_dir.name, "title": meta.get("title", ""), "stops": meta.get("stops") or [], "events": out, "others": others, "incidents": incs, "back_on": back_on,
            "nums": dict(w.nums), "every": int(c.items[0]["every"]), "start": hms(live[0]["at"]), "seen_sec": sim.TRACK_SEEN}


def walk_mine(run_dir):
    """同一段重播（時鐘跟 walk 一樣）再跑一次，第一圈之後加上 MINE 那兩項（跟 web_add.py 在網頁上存起來的那一刻一樣）→ {added（幾點加的）,
    items（名字、那一句、那時「哪一個」列的名單）, lines（說的每一則）, now（某個東西的現況每一次看到的）,
    still（太久沒動每一次變了的：誰、從幾點起算、說了沒、那時每一欄的值、不再看）, held（夠久了先不說的每一次：清單上直接有它、還是靠相關的東西認得）,
    looked（寫進推來的那一件的每一行）}。"""
    rows = incidents.read_jsonl(run_dir / "events.jsonl")
    live = incidents.read_jsonl(run_dir / "api" / "live.jsonl")
    parts, _ = walker.setup(str(sim.SKILLS), str(DOMAIN / "rmf.service.json"))
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]["rmf"]
    end = max(incidents.epoch_of(rows[-1]["ts"]), live[-1]["at"])
    now = [live[0]["at"]]

    class Source(sim.Recorded):
        def latest(self):
            return 0
    out = {"added": hms(live[0]["at"]), "items": [], "lines": [], "now": [], "still": [], "held": [], "looked": []}
    slow = next(sp for sp in MINE if sp["kind"] == "still")
    with tempfile.TemporaryDirectory(prefix="deck_mine_") as tmp:
        w = watch.Watch(str(DOMAIN), str(Path(tmp) / "pushed"), Source(rows, lambda: now[0]), parts, on=lambda: True, clock=lambda: now[0])
        c = checks.Checks(svc, "http://replay", str(Path(tmp) / "checks" / DOMAIN.name), fetch=incidents.live_fetch(live, now),
                          on=lambda: True, clock=lambda: now[0])
        w.listed, w.wake, c.name = c.listed, c.wake, w.name_of
        steps = [x["at"] for x in live]
        while steps[-1] < end + w.nums["quiet"] + 60:
            steps.append(steps[-1] + 1)
        seen, last = {"lines": set(), "looked": set()}, {}
        for k, now[0] in enumerate(steps):
            c.tick()
            w.tick()
            if k == 0:
                for sp in MINE:
                    got = c.add(sp)
                    if not got["ok"]:
                        sys.exit(f"[停下來] 你加的那一項加不進去：{got['error']}")
                    out["items"].append({"name": got["spec"]["name"], "say": got["say"], "kind": sp["kind"], "thing": sp["thing"], "which": sp["which"],
                                         "every": sp["every"], "minutes": sp.get("minutes"), "below": sp.get("below"),
                                         "roster": list(c.roster(sp["thing"], sp["kind"])[0])})      # 那時「哪一個」列的（系統現在的名單）
            names = [x["name"] for x in out["items"]]
            for ln in c.state["lines"]:
                if ln["id"] not in seen["lines"] and ln["check"] in names:
                    seen["lines"].add(ln["id"])
                    out["lines"].append({"t": hms(ln["at"]), "check": ln["check"], "text": ln["text"]})
            for inc in w.state["incidents"]:
                for x in inc.get("looked") or []:
                    if x not in seen["looked"]:
                        seen["looked"].add(x)
                        out["looked"].append({"t": hms(now[0]), "title": w.render(inc)["title"], "text": x})
            for x in out["items"]:
                st = c.state["items"].get(x["name"]) if x["kind"] == "now" else None
                if st and st.get("read") == now[0]:      # 某個東西的現況每一次看到的（到時間看的、系統推來時看的都算）
                    out["now"].append({"t": hms(now[0]), "check": x["name"], "last": st["last"].split(" ", 1)[1]})
            still = next((x["name"] for x in out["items"] if x["kind"] == "still"), None)
            st = c.state["items"].get(still) if still else None
            if st and st.get("read") == now[0]:
                for key, v in st["keys"].items():
                    mark = (v["since"], v["said"])
                    if last.get(key, (None, None))[:2] != mark:
                        out["still"].append({"t": hms(now[0]), "who": v["who"], "since": hms(v["since"]), "said": v["said"], "parts": v["parts"]})
                    last[key] = (*mark, v["who"])
                for key in [x for x in last if x not in st["keys"]]:
                    out["still"].append({"t": hms(now[0]), "who": last.pop(key)[2], "gone": True})
                listed = c.listed()[0]
                for key, v in st["keys"].items():          # 夠久了還沒說：內建那一項的清單上有它（direct）或它相關的東西（via：[節, 值]）——系統自己判了
                    if not v["said"] and now[0] - v["since"] >= slow["minutes"] * 60:
                        out["held"].append({"t": hms(now[0]), "who": v["who"], "direct": (slow["thing"], key) in listed,
                                            "via": next(([n, x] for n, x in v["with"] if (n, x) in listed), None)})
    return out


def _latest(kind, runs=0):
    """incident_ai.py 最新一次的結果（<時間>_<kind>）→ (資料夾, result.json)；ai 的要跑滿 runs 次。沒有 → (None, None)。"""
    for d in sorted(AI_DIR.glob(f"*_{kind}"), reverse=True):
        f = d / "result.json"
        got = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        if got and len(got.get("runs", [None] * runs)) >= runs:
            return d, got
    return None, None


TOP = ("要答的", "程式查的事實", "推來的這一件", "每一筆的原文", "這幾種事件的意思", "現在的狀態", "照手冊查")   # pushed_ai.gather 與 incident_user 的段名


def _parts(text):
    """AI 收到的 user 那一段 → [(段名, 字數, 內容)]：照 TOP 那幾個「【…】」分段（段名那一行算在那一段；技能輸出裡自己的【…】算在它那一段）。"""
    out = []
    for line in text.splitlines():
        m = re.match(r"【(.+?)】", line)
        if m and m.group(1) in TOP:
            out.append([m.group(1), 0, []])
        if out:
            out[-1][1] += len(line)
            out[-1][2].append(line)
    return [(name, n, "\n".join(lines)) for name, n, lines in out]


CASES_AI = (("rule", "fault", "工作包會怎麼處理", "做的車是"), ("fixed", "overtime", "現在是誰在做", "沒有車在做"))   # 各舉一個：(種類, 劇本, 問句有的字, 事實那一行有的字)；fixed＝#189 修了之後
# 第九十五次（#189、A）的對照：每一種跑過的資料夾（26b, e4b；好幾個的合起來算）。只有 #189 的第一組在暫存區的副本跑（程式跟留下的一樣），#189＋只收一次也是副本（排法照舊、同一節手冊只附一次）
BEFORE_189 = "20261226_232707_ai_gemma4_26b"                    # 第九十四次 26b：做太久那一件問「現在是誰在做」答 tb1
COMPARE_95 = (("第九十四次（都沒改）", ("20261226_232707_ai_gemma4_26b",), ("20261226_232907_ai_gemma4_e4b",)),
              ("只有 #189（留下的）", ("20261227_020825_ai_gemma4_26b", "20261227_021415_ai_gemma4_26b"), ("20261227_020922_ai_gemma4_e4b", "20261227_021508_ai_gemma4_e4b")),
              ("#189＋A（重排、標籤、只收一次）", ("20261227_020519_ai_gemma4_26b",), ("20261227_020628_ai_gemma4_e4b",)),
              ("#189＋只收一次（排法照舊）", ("20261227_021058_ai_gemma4_26b",), ("20261227_021146_ai_gemma4_e4b",)))
A_CASE = ("offline", "那一站現在怎麼辦")                       # A 讓它變差的那一句：(劇本, 問句有的字)
C_31B = "20261227_022232_ai_gemma4_31b"                         # C：換 gemma4:31b、事實跟只有 #189 的一樣（對照，沒有盲判）


def _case(run, key, q_has, fact_has):
    """26b 第 1 次裡劇本 key 的那一件：問句有 q_has 的那一句 → {call, q, said（AI 回的）, fact（程式查的事實裡有 fact_has 的那一行）}；找不到就停。"""
    for job in run["jobs"]:
        part = next((p for a in job["answers"] for p in a["parts"] if q_has in p["q"]), None) if job["segment"].endswith("_" + key) else None
        fact = next((x.strip() for x in job["facts"].splitlines() if fact_has in x), None) if part else None
        if part and fact:
            return {"call": job["call"], "q": part["q"], "said": part["text"], "fact": fact}
    sys.exit(f"[停下來] 量的結果裡找不到 {key} 的「{q_has}」與事實「{fact_has}」：重量過了，先改 deck_data.py 的 CASES_AI")


def _said(folder, key, q_has):
    """某一次量的 26b 第 1 次，劇本 key 的問句有 q_has 的那一句 → (問, AI 回的, 沒答到的點)。"""
    run = json.loads((AI_DIR / folder / "result.json").read_text(encoding="utf-8"))["runs"][0]
    for a in run["judge"]["asks"]:
        for part in a["parts"]:
            if a["key"] == key and q_has in part["q"]:
                return {"call": a["call"], "q": part["q"], "said": part["text"], "miss": [m["id"] for m in a["must"] if not m["part"]]}
    sys.exit(f"[停下來] {folder} 找不到 {key} 的「{q_has}」：改 deck_data.py 的 A_CASE")


def compare_95():
    """第九十五次的對照（COMPARE_95）→ {rows: [(名字, [26b 每一次的點], [e4b 每一次的點])], of, storm（風暴四台在哪 26b 答到幾次：只有 #189 → 加上 A）, with_a, without_a（A_CASE 那一句）}。"""
    def points(folders):
        out = []
        for f in folders:
            r = json.loads((AI_DIR / f / "result.json").read_text(encoding="utf-8"))
            out += [sum(m["part"] for a in run["judge"]["asks"] for m in a["must"]) for run in r["runs"]]
        return out

    def hits(folders, ids):
        got = [m["part"] for f in folders for run in json.loads((AI_DIR / f / "result.json").read_text(encoding="utf-8"))["runs"]
               for a in run["judge"]["asks"] for m in a["must"] if m["id"] in ids]
        return sum(got), len(got)
    def ms(folder):                                                 # 每一次叫 AI 多久的中位數（秒）：第一次叫的要先載入模型，不算
        got = sorted(j["ai_ms"] for run in json.loads((AI_DIR / folder / "result.json").read_text(encoding="utf-8"))["runs"]
                     for j in run["jobs"][1:] if j.get("ai_ms"))
        return round(got[len(got) // 2] / 1000, 1)
    rows = [(name, points(a), points(b)) for name, a, b in COMPARE_95]
    of = sum(len(a["must"]) for a in json.loads((AI_DIR / COMPARE_95[0][1][0] / "result.json").read_text(encoding="utf-8"))["runs"][0]["judge"]["asks"])
    storm = ("t1", "t2", "t3", "t4")
    return {"rows": rows, "of": of, "storm": [hits(COMPARE_95[1][1], storm), hits(COMPARE_95[2][1], storm)],
            "with_a": _said(COMPARE_95[2][1][0], *A_CASE), "without_a": _said(COMPARE_95[1][1][-1], *A_CASE),
            "c31": points((C_31B,)), "c31_s": ms(C_31B), "c26_s": ms(COMPARE_95[1][1][-1])}


def walk_ai():
    """推來的一件交給 AI 寫（④a）：incident_ai.py 量的結果（只讀）→ 走一次（26b 第 1 次，車斷線開頭那一件：AI 收到的字照來源分段、回的）與量到的。還沒量過就停。
    走一次的秒數（ms）是同一則在幾次裡的中位數、不是第 1 次的：那一則是每一次的第一則，前面跑過別的模型就要先載入（第九十五次：5.2 秒，另外兩次 0.9、1.0 秒）。"""
    d26, r26 = _latest("ai_gemma4_26b", 3)
    de4, re4 = _latest("ai_gemma4_e4b", 3)
    df, rf = _latest("facts")
    do, ro = _latest("overlay")
    blind = next(iter(sorted(AI_DIR.glob("*_blind"), reverse=True)), None)
    if not (d26 and df and do and blind):
        sys.exit("[停下來] 還沒有 incident_ai.py 量的結果（facts、overlay、ai --model gemma4:26b --runs 3、盲判的 *_blind）")
    job = next(j for j in r26["runs"][0]["jobs"] if j["segment"].endswith("_" + CASE))
    call = json.loads((d26 / "run1" / "jobs" / job["job"] / "calls.jsonl").read_text(encoding="utf-8").splitlines()[0])
    system, user = call["messages"][0]["content"], call["messages"][1]["content"]
    same = sorted(j["ai_ms"] for run in r26["runs"] for j in run["jobs"] if (j["segment"], j["call"]) == (job["segment"], job["call"]) and j.get("ai_ms"))
    one = {"segment": job["segment"], "first": job["first"], "call": job["call"], "asks": job["asks"], "model": call["model"], "ms": same[len(same) // 2],
           "system": system, "parts": _parts(user), "reply": json.loads(call["response"])["answers"], "looked": job["looked"],
           "answers": job["answers"], "calls": job["calls"]}
    layers = rf["layers"]
    verdicts = {v["code"]: v["verdict"] for v in json.loads((blind / "verdicts.json").read_text(encoding="utf-8"))}
    key = json.loads((blind / "blind_key.json").read_text(encoding="utf-8"))

    def runs(r, model):
        out = []
        for k, run in enumerate(r["runs"], 1):
            asks = run["judge"]["asks"]
            must = [m for a in asks for m in a["must"]]
            bad = [c for c, b in key.items() if b["model"] == model and b["run"] == k and verdicts.get(c) != "ok"]
            out.append({"answered": sum(a["answered"] for a in asks), "asks": len(asks), "must": sum(m["part"] for m in must), "of": len(must),
                        "never_ok": sum(n["ok"] for a in asks for n in a.get("never", [])), "never": sum(len(a.get("never", [])) for a in asks),
                        "blind_bad": len(bad), "blind": sum(1 for b in key.values() if b["model"] == model and b["run"] == k),
                        "ms": sorted(j["ai_ms"] for j in run["jobs"] if j.get("ai_ms")), "calls": sum(j["calls"] for j in run["jobs"]),
                        "jobs": len(run["jobs"]), "twice": len(run["twice"]), "changed": len(run["changed"])})
        return out
    where = {}                                                       # 26b 第 1 次沒答到的，事實裡在哪一層
    for a in r26["runs"][0]["judge"]["asks"]:
        for m in a["must"]:
            if not m["part"]:
                lay = next((x for x in layers if x["call"] == a["call"] and x["id"] == m["id"]), {})
                k = "card" if lay.get("card") else "facts" if lay.get("facts") else "none"
                where[k] = where.get(k, 0) + 1
    blind_what = {b["code"]: b["what"] for b in json.loads((blind / "blind.json").read_text(encoding="utf-8"))}
    bad26 = sorted({blind_what[c] for c, b in key.items() if b["model"] == "gemma4:26b" and b["run"] == 1 and verdicts.get(c) != "ok"})
    before = json.loads((AI_DIR / BEFORE_189 / "result.json").read_text(encoding="utf-8"))
    return {"one": one, "cases": {kind: _case(r26["runs"][0], *rest) for kind, *rest in CASES_AI}, "blind_bad": bad26, "compare": compare_95(),
            "before_189": _case(before["runs"][0], "overtime", "現在是誰在做", "做的車是"), "dirs": {"26b": d26.name, "e4b": de4.name if de4 else "", "facts": df.name, "overlay": do.name, "blind": blind.name},
            "layers": {"of": len(layers), "card": sum(x["card"] for x in layers), "facts": sum(x["facts"] for x in layers),
                       "missing": [x["fact"] for x in layers if not x["facts"]], "jobs": len(rf["jobs"]), "problems": len(rf["problems"])},
            "runs": {"26b": runs(r26, "gemma4:26b"), "e4b": runs(re4, "gemma4:e4b") if re4 else []}, "miss_where": where,
            "overlay": {k: ro.get(k) for k in ("ai_max", "incidents", "most_open", "asked", "calls", "facts_only", "button")}}


def measure():
    """每一個劇本最新錄的一段：照現在的程式重播、核對（只讀）→ [{name, title, incidents, titles（每一件的標題）, watch（對不上的）, checks（對不上的）, observed}]。"""
    out = []
    for d in incidents.latest_each():
        rows = incidents.read_jsonl(d / "events.jsonl")
        got = incidents.replay(rows)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
        incs = [i for i in got["watch"].state["incidents"] if i["status"] != watch.MERGED]
        one = {"name": d.name, "title": meta.get("title", ""), "incidents": len(incs), "titles": [got["watch"].render(i)["title"] for i in incs],
               "watch": incidents.watch_check(rows, got), "checks": None, "observed": []}
        live_file = d / "api" / "live.jsonl"
        if live_file.exists():
            live = incidents.read_jsonl(live_file)
            problems, short = incidents.checks_check(live, incidents.replay_checks(rows, live))
            one["checks"], one["observed"] = problems, short
        out.append(one)
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    run_dir = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else next(
        (d for d in incidents.latest_each(need="api/live.jsonl") if d.name.endswith("_" + CASE)), None)
    if run_dir is None:
        sys.exit(f"[停下來] 還沒有錄好的「{CASE}」（要 incidents.py run {CASE}；錄了每秒的清單的）")
    got = content()
    data = {"made": datetime.now().strftime("%Y-%m-%d %H:%M"), "head": head(), "where": {k: at(*v) for k, v in WHERE.items()},
            "nums": {"merge": config.PUSHED_MERGE_SEC, "wait": config.PUSHED_WAIT_SEC, "update": config.PUSHED_UPDATE_SEC,
                     "quiet": config.PUSHED_QUIET_SEC, "chat": config.PUSHED_CHAT_MAX, "tick": config.TRACK_TICK_SEC,
                     "pushed_auto": bool(config.PUSHED_AUTO), "check_auto": bool(config.CHECK_AUTO), "lines_max": config.CHECK_LINES_MAX,
                     "add_every": list(config.CHECK_ADD_EVERY), "add_still": list(config.CHECK_ADD_STILL), "add_min": config.CHECK_ADD_EVERY_MIN,
                     "added_name": config.CHECK_ADDED_NAME, "ai": config.PUSHED_AI_MAX, "look": config.PUSHED_LOOK_MAX},
            **{k: v for k, v in got.items() if not k.startswith("_")}}
    data["case"] = walk(run_dir, got["_table"])
    data["mine"] = walk_mine(run_dir)
    used = sorted({e["n"] for e in data["case"]["events"] if e["kind"] == "row" and e["n"]} | {e["n"] for e in data["case"]["others"] if e["n"]})
    data["table"]["used"] = [{"n": r["n"], "on": r["on"], "category": r["category"], "code": r["code"], "cond": r["cond"], "plain": r["plain"],
                              "ask": r["ask"], "need": r["need"]} for r in got["_table"]["rows"] if r["n"] in used]
    data["measure"] = measure()
    data["ai"] = walk_ai()
    Path(sys.argv[1]).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"寫好 {sys.argv[1]}：程式 {data['head']}；走一次 {run_dir.name}（{len(data['case']['events'])} 個變化）；"
          f"量了 {len(data['measure'])} 個劇本")


if __name__ == "__main__":
    main()
