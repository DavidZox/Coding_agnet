"""定期檢查與追蹤的白話簡報（同一個資料夾的 build_deck.py 排）的資料（不是專案的程式）：照現在的程式、內容與錄好的資料算出簡報要的事實，
寫成一個 JSON。做法照 docs/harness說明/deck_data.py：檔案:行號、數字與原文都現找，程式改了重產一次就跟著改；要指的那一行找不到就停，不產生。

- 程式在哪（WHERE）：背景每秒一圈（track.py）、定期檢查（checks.py：內建那一項怎麼比、你加的兩種、名字怎麼學）、追蹤（tracking.py：照流程卡走、
  到了說）、用說的設提醒（track.Service.ask、hear.pick）——每一個要指的地方照那一行的字找行號。
- 內容（人改的）：讀法檔的 checks 一節（看什麼、多久一次）與 check_add 一節（每一種東西能看哪幾欄＝「可以盯的項目」的選單）。
- 走一次定期檢查：車斷線那一段（evals/rmf_sim/incidents.py run offline 錄的，要有每秒的清單）照 incidents.replay_checks 重播（不用 docker、不叫 AI），
  加上 MINE 那兩項你加的（跟用點的新增一樣），記下對話裡說的每一則。
- 走一次追蹤：evals/rmf_sim/page_live.py 最新一次的 report.md（用說的設提醒、按「對」、到了說、做完說的時間與原文；誰送的、幾點送的照那一次 logs/trajectory.jsonl 裡 status_check 寫的，不照 AI 的回答）；那一次的截圖
  「<編號>_通知_完成.png」（編號跟著 page_live 的步驟變，照名字找）複製到這個資料夾（網頁_追蹤.png）。
- 收起來的推來的事件：git 5a259be 裡那幾支的行數（git show，只讀）。
- 用說的設（第一百次）：evals/results 最新一次 watch_ask（26b、e4b）的每一句每一次（runs.jsonl：卡片、誰挑的、AI 寫的理由）——四句的卡片照 26b 第 1 次的原句；
  車斷線那一段用說的設的那幾句照 incidents.said_vs_clicked 重播（按「對」存的跟用點的比、說的時候的原文）。
- 六層各適合盯什麼（第一百零三次）：規劃書第 16 節的兩張表（16.3 六層、16.4「要人處理的」每一種網頁上可以按什麼）照原文讀，16.4 的狀況跟讀法檔、調度系統的 interruptions.py（git show，只讀）
  對過；追蹤的步驟照流程卡〈工作包〉、定期檢查人加的可以挑的照讀法檔的 check_add。
- #197（人說的對到選項，第一百零三次寫了草案）：watch_ask 的那個世界照現在的程式問 WORDS 那幾句，不叫 AI，記下程式自己挑了什麼、交給 AI 的有幾個、對的錯的在不在裡面。
  第一百零四次做好：真的模型第一次量的（FIRST104，交給 AI 時還沒附上沒用上的數字）跟最新一次比——兩次都交給 AI 的送出去的字一樣幾句（sent_same），#28 兩次 AI 看到的、程式附上的、AI 寫的理由；錨點的守住的與在練的、背景那 6 個情境（ANCHOR_TAG4、BG_TAG4）。
- 名字對不到（第一百零一次修的）：watch_ask 的那個世界照現在的程式問 LOST 那三句（第三句網頁換成這台沒有服務的位址），記下程式寫的卡片。
- 規則在哪裡（第一百零五次，使用者「目前都是改檢索部分的程式去解決這些問題的嗎？…我想清楚知道有哪些，在哪裡做的」）：每一條規則指的程式位置照 WHERE；
  最近四輪改在哪幾個模組、各幾行照 git 讀這個專案自己的 commit（ROUNDS、rounds）。#205 的草案（寫之前照現在的程式跑）：WORDS205 那幾句照 walk 問（不叫 AI）。
- #205 做好（第一百零六次，使用者「這部分其實蠻跳的，感覺需要用說明簡報圖文並茂說清楚」）：「程式對字、AI 判斷意思」那一張的兩句照 two_ways 現跑（AI 挑的照最新一次 watch_ask）；
  WORDS205 重跑就是「之後」；量到多少照最新一次 watch_ask（38 句）、2.289 新舊各 6 次（R106）、背景的 6 個情境（BG_TAG6、WHERE_TAG6）。#197 那三張固定讀第一百零四次修好之後的（R104FIX）。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/定期檢查與追蹤/deck_data.py <輸出的 JSON> [錄好的一段的資料夾] [page_live 的那一次的資料夾]
"""
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path[0:0] = [str(PROJECT), str(PROJECT / "evals" / "rmf_sim")]
import incidents                                   # noqa: E402  重播（evals/rmf_sim/incidents.py）
import watch_ask                                   # noqa: E402  用說的設的句子與答案（evals/rmf_sim/watch_ask.json）
import sim                                         # noqa: E402  模擬的設定：錄的資料在哪
from agent_core.common import config               # noqa: E402
from agent_core.background import checks           # noqa: E402
from agent_core.retrieval import flowcards          # noqa: E402  流程卡（追蹤照它走）

ARCHIVE = "5a259be"                                # 推來的事件收起來之前最後一個 commit（doc/收起來的部分.md 第 4 節）
CASE = "offline"                                   # 走一次定期檢查用的劇本（車斷線）
MINE = ({"kind": "now", "thing": "車", "which": "tb1", "field": "battery_pct", "below": 30, "every": 60},     # 你加的兩項（錄的一段只有幾分鐘：
        {"kind": "still", "thing": "工作包", "which": "", "minutes": 1, "every": 5})                          # 太久沒動用 1 分鐘、每 5 秒看一次）
B = "agent_core/background/"
WHERE = {                                          # 鍵 → (檔案, 那一行有的字, 從有這個字的那一行之後找)
    "tick": (B + "track.py", "def tick(self):", "class Service"),
    "ask": (B + "track.py", "def ask(self, said, heard, note):", "class Service"),
    "pick": (B + "hear.py", "def pick(chat, model, said, lines, unused=()):", None),
    "board_tick": (B + "tracking.py", "def tick(self):", "class Board"),
    "remind": (B + "tracking.py", "def remind(self, key, now, memory=None, said=\"\"):", "class Tracker"),
    "narrow": (B + "tracking.py", "def narrow(text, options):", None),
    "c_tick": (B + "checks.py", "def tick(self, force=\"\"):", "class Checks"),
    "c_look": (B + "checks.py", "def _look(self, it, st, now, on):", "class Checks"),
    "c_diff": (B + "checks.py", "def _diff(old, new):", None),
    "c_mine": (B + "checks.py", "def _look_mine(self, it, st, now, on):", "class Checks"),
    "c_learn": (B + "checks.py", "def _learn(self, it, rows):", "class Checks"),
    "c_add": (B + "checks.py", "def add(self, raw, replace=\"\", dry=False):", "class Checks"),
    "c_options": (B + "checks.py", "def options(self, thing=\"\", kind=\"now\"):", "class Checks"),
    "c_asks": (B + "checks.py", "def asks(self, said, drop=()):", "class Checks"),
    "c_each": (B + "checks.py", "def each(self, cand):", "class Checks"),
    "c_menu": (B + "checks.py", "def menu(self):", "class Checks"),
    "c_event": (B + "checks.py", "def _look_event(self, it, st, now, on):", "class Checks"),
    "numbers": ("agent_core/retrieval/roster.py", "def numbers(text, units=(), drop=()):", None),
    "said": ("agent_core/retrieval/roster.py", "def said(text, words):", None),
    "fill": (B + "checks.py", "def _fill(look, words, said, nums, units):", "class Checks"),
    "unused": (B + "track.py", "def _unused(said, found, opts):", "class Service"),
    "lost": (B + "track.py", "def _lost(said, times, lists):", "class Service"),
    "named": ("agent_core/domain_session/handbook.py", "def _named(ask, word, text, found, lost, read=()):", None),
    "read": ("agent_core/retrieval/roster.py", 'out["read"].append("thing")', None),
    "accept": ("agent_core/domain_session/handbook.py", "def accept(rows, asks, acts, items, found, lost, none, others=()):", None),
    "gate_lost": ("agent_core/main_session/gate.py", '"lost": [w for w in names(f"{said} {goal}")', None),
    "s_add": (B + "track.py", "def _add(self, tid, key, ask, job):", "class Service"),
    "guard": ("agent_core/execution/guard.py", "def guard_check(self, parsed):", "class GuardMixin"),
    "gate_look": ("agent_core/retrieval/lookup.py", "def _gate_look(self, job, current, said):", None),       # 規則在哪裡（第一百零五次）
    "quantity": ("agent_core/retrieval/roster.py", "def quantity(token):", None),
    "walker": ("agent_core/retrieval/walker.py", "class Walker:", None),
    "whole": (B + "tracking.py", "def whole(text, flow, options):", None),
    "always": (B + "tracking.py", "def always(flow, names):", None),
    "moved": (B + "tracking.py", "def _moved(self, t):", "class Board"),
    "reminded": (B + "tracking.py", "def _reminded(self, w, now, memory):", "class Tracker"),
    "menu_": (B + "track.py", "def _menu(self, tracked):", "class Service"),
    "unpressed": (B + "track.py", "def unpressed(self):", "class Service"),
    "items_from": (B + "checks.py", "def items_from(spec):", None),
    "kinds_from": (B + "checks.py", "def kinds_from(spec):", None),
    "becomes": (B + "checks.py", "def _becomes(view, sp, target):", None),       # #205（第一百零六次）
    "hold": (B + "checks.py", "def _hold(sp, view):", None),
    "becomes_line": ("skills_system/rmf_dispatch/rmf.service.json", '"becomes": [', '"check_add"'),     # 讀法檔：check_add 的車那一行的 becomes
    "online_codes": ("skills_system/rmf_dispatch/rmf.service.json", '{"path": "online"', '"robots"'),       # 讀法檔：在線那一欄的代碼
}
GONE = ["agent_core/background/watch.py", "agent_core/background/pushed_ai.py", "agent_core/background/pushed.py",
        "agent_core/retrieval/pushtable.py", "web_app/pushed.py", "prompts/harness/pushed.md", "evals/rmf_sim/incident_ai.py"]


def where():
    out = {}
    for key, (rel, text, after) in WHERE.items():
        lines = (PROJECT / rel).read_text(encoding="utf-8").split("\n")
        start = 0
        if after:
            start = next((i for i, x in enumerate(lines) if after in x), None)
            if start is None:
                raise SystemExit(f"{rel} 找不到「{after}」（{key}）：程式改了，改 WHERE")
        hit = next((i for i in range(start, len(lines)) if text in lines[i]), None)
        if hit is None:
            raise SystemExit(f"{rel} 在「{after}」之後找不到「{text}」（{key}）：程式改了，改 WHERE")
        out[key] = f"{rel}:{hit + 1}"
    return out


def hms(t):
    return datetime.fromtimestamp(t).strftime("%H:%M:%S")


def checks_walk(folder):
    """車斷線那一段照現在的程式重播（開關開著、加上 MINE）→ 對話裡說的每一則與這一段的時間。"""
    live = [json.loads(x) for x in (folder / "api" / "live.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    got = incidents.replay_checks(live, mine=MINE)
    c = got["checks"]
    lines = [{"at": hms(x["at"]), "check": x["check"], "text": x["text"]} for x in c.state["lines"] if x["shown"]]
    if not any(x["check"] == c.items[0]["name"] for x in lines):
        raise SystemExit(f"{folder.name}：重播之後內建那一項一則都沒說——錄的一段長得不一樣，換一段或改簡報")
    names = {node: dict(v) for node, v in c.names.items()}
    seen = incidents.live_lists(live, c.items[0])                      # 清單上真的幾點出現、幾點拿掉（每 1 秒錄的）：說的時間晚幾秒看那一圈落在哪
    appear = next((at for at, now in seen if now), None)
    gone = next((at for at, now in seen if appear is not None and at > appear and not now), None)
    if appear is None or gone is None:
        raise SystemExit(f"{folder.name}：錄的清單上沒有一件出現又拿掉——錄的一段長得不一樣，換一段或改簡報")
    return {"folder": folder.name, "first": hms(live[0]["at"]), "last": hms(live[-1]["at"]), "every": got["every"],
            "lines": lines, "names": names, "added": [x["name"] for x in c.added], "appear": hms(appear), "gone": hms(gone)}


def tracking_walk(page):
    """page_live 那一次的 report.md：用說的設提醒、到了說、做完說的時間與原文。"""
    rep = (page / "report.md").read_text(encoding="utf-8")
    said = re.search(r"^- (\d\d:\d\d:\d\d) 「(幫我盯著 S1，第二站到了跟我說)」([\d.]+) 秒", rep, re.M)
    heads = [json.loads(x).get("output_head") or "" for x in (page / "logs" / "trajectory.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    sent = re.search(r"誰送的、幾點送的：(\S+?)，(\d\d:\d\d:\d\d)", "\n".join(heads))   # 程式寫的（status_check），不照 AI 的回答：AI 的寫法會變
    remind = re.search(r"^- (\d\d:\d\d:\d\d) 通知：提醒 (.+)$", rep, re.M)
    done = re.search(r"^- (\d\d:\d\d:\d\d) 通知：完成 (.+)$", rep, re.M)
    if not (said and sent and remind and done):
        raise SystemExit(f"{page}：report.md 找不到用說的設提醒、送出、提醒、完成那幾行（page_live 改了？）")
    shots = sorted(page.glob("*_通知_完成.png"))     # 編號跟著 page_live 的步驟變（12-29 起多拍了狀態列），照名字找
    if len(shots) != 1:
        raise SystemExit(f"{page}：「通知_完成」的截圖不是剛好一張：{[p.name for p in shots]}（page_live 改了？）")
    shutil.copyfile(shots[0], HERE / "網頁_追蹤.png")
    return {"page": page.name, "said_at": said.group(1), "said": said.group(2), "card_sec": float(said.group(3)),
            "sent_by": sent.group(1), "sent_at": sent.group(2), "remind_at": remind.group(1), "remind": remind.group(2),
            "done_at": done.group(1), "done": done.group(2)}


CARDS = (1, 15, 4, 20)                             # 簡報走一次的四句（watch_ask.json 的第幾句）：程式對到的低於、程式對到的事件、AI 挑了還少數字、AI 說沒有
SAID_SHOW = ("tb1 有警告的時候跟我說", "tb2 電量低於 90 叫我")   # 重播時說的那幾則挑這兩句的（incidents.SAID 裡的）


RESULTS = PROJECT / "evals" / "results"
BEFORE = {"26b": "watch_ask_20261227_140212_gemma4_26b", "e4b": "watch_ask_20261227_140620_gemma4_e4b"}           # 第一百次量的（#195 之前：條件全部列出來）
REMIND_BEFORE = {"26b": "remind_ask_20261227_before_gemma4_26b", "e4b": "remind_ask_20261227_before_gemma4_e4b"}  # remind_ask 接上條件、程式照 3f9a0a0（#195 之前）
AFTER101 = {"26b": "watch_ask_20261227_r101b_gemma4_26b", "e4b": "watch_ask_20261227_r101b_gemma4_e4b"}             # 第一百零一次最後量的（#195 之後；第 13 張的「之後」、第 28 張舊的 21 句比的上一輪）
FIRST104 = {"26b": "watch_ask_20261227_224311_r104_gemma4_26b", "e4b": "watch_ask_20261227_224311_r104_gemma4_e4b"}   # 第一百零四次第一次量的（交給 AI 時還沒附上沒用上的數字）
R104FIX = {"26b": "watch_ask_20261227_231614_r104fix_gemma4_26b", "e4b": "watch_ask_20261227_231614_r104fix_gemma4_e4b"}  # 第一百零四次補了 #28 之後量的（#197 那三張；第一百零六次之後最新的是 38 句）
R106 = RESULTS / "r106_289"                       # 第一百零六次照 2.289 新舊各 6 次（暫存區的比對程式寫的）：<模型>_old／_new.jsonl 是清單變長的 4 句、more_<模型>_old／_new.jsonl 是沒達到的兩句


def latest(pattern, more=False):
    """evals/results 裡符合的、最新寫完的那一份（照 runs.jsonl 寫完的時間挑：資料夾名有標籤時照名字排不準）；more：只要 --more 的，不然 --more 的不算。"""
    found = sorted((p for p in RESULTS.glob(pattern) if ("_more_" in p.name) == more and (p / "runs.jsonl").exists()), key=lambda p: (p / "runs.jsonl").stat().st_mtime)
    if not found:
        raise SystemExit(f"evals/results 沒有 {pattern}{'（--more）' if more else ''}：先跑那個評測")
    return found[-1]


def rows_of(folder):
    return [json.loads(x) for x in (folder / "runs.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def watch_results(model, folder=None):
    """一次 watch_ask（沒給 folder：那個模型最新一次每句 3 次的）→ 總數、每一類、每一句（per：對幾次、幾次、程式自己對到幾次）、程式對得到的叫了幾次 AI、沒過的（說的、挑了什麼、AI 寫的理由）、CARDS 那幾句第 1 次的卡片、
    每一句第 1 次 AI 看到的那幾行（saw；程式自己對到的沒有）；每一句第 1 次的原句、白話的答案、AI 寫的理由、程式在清單後面附的話（lines）。"""
    folder = folder or latest(f"watch_ask_*_{model.replace(':', '_')}")
    rows = rows_of(folder)
    data = json.loads(watch_ask.DATA.read_text(encoding="utf-8"))
    kinds = {}
    for r in rows:
        kinds.setdefault(r["kind"], [0, 0])
        kinds[r["kind"]][0] += not r["wrong"]
        kinds[r["kind"]][1] += 1
    cards = {}
    for n in CARDS:
        r = next(x for x in rows if x["run"] == 1 and x["n"] == n)
        c = r["card"]
        cards[str(n)] = {"said": r["said"], "by": c["by"], "found": c["found"], "pick": (c.get("pick") or {}).get("text", ""), "say": (c.get("pick") or {}).get("say", ""),
                         "need": c.get("need", ""), "none": c.get("none", ""), "menu": c.get("menu", ""), "others": [o["text"] for o in c.get("others") or []],
                         "reason": (r["hear"] or {}).get("reason", ""), "ms": r["ms"]}
    per, lines = {}, {}
    for r in rows:                                          # 每一句：對幾次、幾次、程式自己對到幾次
        got = per.setdefault(str(r["n"]), [0, 0, 0])
        got[0] += not r["wrong"]
        got[1] += 1
        got[2] += r["by"] == "程式"
    for r in (x for x in rows if x["run"] == 1):            # 每一句的原句與白話的答案（對的那一次卡片上的字；盯不了照寫）
        want = data["sentences"][r["n"] - 1]["want"]
        ok = next((x["card"]["pick"]["text"] for x in rows if x["n"] == r["n"] and not x["wrong"] and (x["card"].get("pick") or {}).get("text")), "")
        lines[str(r["n"])] = {"said": r["said"], "kind": r["kind"], "by": data["sentences"][r["n"] - 1].get("by", ""),
                              "want": "盯不了" if want.get("none") else ok or watch_ask.aim(want),
                              "reason": (r["hear"] or {}).get("reason", "") if r["by"] != "程式" else "", "told": told(folder, r)}
    return {"dir": folder.name, "ok": sum(not r["wrong"] for r in rows), "total": len(rows), "runs": max(r["run"] for r in rows), "kinds": kinds, "per": per, "lines": lines,
            "program_ai": sum(1 for r in rows if data["sentences"][r["n"] - 1].get("by") == "程式" and r["by"] != "程式"),
            "changed": max(r["changed"] for r in rows), "cards": cards, "ai_ms": statistics.median([r["ms"] for r in rows if r["by"] != "程式"] or [0]),
            "wrong": [dict({"run": r["run"], "n": r["n"], "said": r["said"], "wrong": r["wrong"], "reason": (r["hear"] or {}).get("reason", "")}, **seen(folder, r)) for r in rows if r["wrong"]],
            "saw": {str(r["n"]): saw(folder, r) for r in rows if r["run"] == 1 and r["by"] != "程式"}}


def first_call(folder, r):
    """那一句交給 AI 的第一次呼叫（存的 calls.jsonl 第一行：system、user）；程式自己對到的、沒存的是空的。"""
    calls = folder / "jobs" / str((r.get("card") or {}).get("ask", "")) / "calls.jsonl"
    return json.loads(calls.read_text(encoding="utf-8").splitlines()[0]) if calls.is_file() else {}


def saw(folder, r):
    """那一句 AI 看到的程式列的每一行（第一次呼叫給的字，「1. 」之後的字）。"""
    return re.findall(r"^\d+\. (.+)$", first_call(folder, r).get("user", ""), re.M)


def told(folder, r):
    """那一句交給 AI 時，程式在清單後面另外附的話（第一次呼叫給的字，最後一行「N. 」之後的；沒附的是空的）。"""
    user = first_call(folder, r).get("user", "")
    return re.split(r"^\d+\. .+$", user, flags=re.M)[-1].strip() if user else ""


def sent_same(before, after):
    """兩次 watch_ask 都交給 AI 的每一個說法（照原句對）：送給 AI 的字（system、user）一樣的有幾句、不一樣的是哪幾句（#幾）、system 是不是都一樣。"""
    got = []
    for folder in (before, after):
        got.append({r["said"]: (r["n"], c.get("system"), c.get("user")) for r in rows_of(folder) if (c := first_call(folder, r))})
    a, b = got
    both = sorted(set(a) & set(b))
    return {"both": len(both), "same": sum(a[x][1:] == b[x][1:] for x in both), "differ": sorted({a[x][0] for x in both if a[x][1:] != b[x][1:]}),
            "system_same": all(a[x][1] == b[x][1] for x in both)}


def more_results(model):
    """那個模型最新一次 watch_ask --more（換 10 種沒用過的無關的字）→ 總數、錯的是哪幾句各幾次。"""
    folder = latest(f"watch_ask_*_{model.replace(':', '_')}", more=True)
    rows = rows_of(folder)
    wrong = {}
    for r in rows:
        if r["wrong"]:
            wrong[str(r["n"])] = wrong.get(str(r["n"]), 0) + 1
    return {"dir": folder.name, "ok": sum(not r["wrong"] for r in rows), "total": len(rows), "runs": max(r["run"] for r in rows), "wrong": wrong}


ANCHOR_STEP1 = {"26b": "20261227_161719_anchors_r101_q4_before", "e4b": "20261227_162340_anchors_r101_q4_before"}   # #196 第 1 步：評測改好、手冊與程式照舊，只跑 RMF-Q4
ANCHOR_TAG, BG_TAG = "anchors_r101_anchors", "r101_bg"     # #196 第 2 步（手冊改了、程式修了）：錨點全部、背景的 6 個情境（evals/chat/run.py --tag）
ANCHOR_TAG3, BG_TAG3 = "anchors_r102b_anchors", "r102b_bg"   # 第 3 步（第一百零二次之二 #201、#202、#203：整句交給技能的那一節，程式不在前面替它猜；#201 看那一種的名單讀到了沒）
ANCHOR_TAG4, BG_TAG4 = "anchors_r104_anchors", "r104_bg"   # 第一百零四次（#197 名字、數字的讀法；#28 數字要用上）
BG_TAG6, WHERE_TAG6 = "r106_bg", "r106_where"             # 第一百零六次（#205）：背景的 6 個情境；26b 的 bg_ask_where 沒過一次之後重跑的 3 次
NEW_Q4 = [f"RMF-Q4-{k}" for k in range(14, 22)]           # #196 加的題（在練）
HOLE, HOLE_Q = "20261227_191008_anchors_r102_anchors", "RMF-Q4-12"   # 第一百零二次第一輪（#201 只看是不是整句那一節）：守住的 RMF-Q4-12 掉了，26b 第 1 次全部、第 2 次一半就停下改
CMP = {"舊": ("20261227_173946_anchors_cmp_old", "20261227_174307_anchors_cmp_old_b1", "20261227_174506_anchors_cmp_old_b2"),
       "新": ("20261227_174031_anchors_cmp_new", "20261227_174355_anchors_cmp_new_b1", "20261227_174602_anchors_cmp_new_b2")}
# ↑ e4b 守住的掉了的兩題重跑：新＝現在的、舊＝只把手冊與 remind 說明換回 3f9a0a0 的副本，各 6 次，Q0-06 再各兩段 10 次（框架討論紀錄第一百零一次）
CMP3 = {"RMF-Q4-13": ("26b", "r102b_q413"), "RMF-Q3-11": ("e4b", "r102b_q311"), "RMF-Q4-05": ("e4b", "r102b_q405")}
# ↑ 第 3 步守住的掉了的三題：送出去的字新舊（09aa70e）一字不差，新舊各多跑 10 次（--tag <這裡的>_new／_old；框架討論紀錄第一百零二次之二）


def by_model(tag):
    """evals/results 裡 tag 結尾的那幾份 → {26b／e4b: 資料夾}（照 runs.jsonl 第一行的模型；同一個模型有好幾份取最新寫完的）。"""
    out = {}
    for p in sorted((p for p in RESULTS.glob(f"*_{tag}") if (p / "runs.jsonl").exists()), key=lambda p: (p / "runs.jsonl").stat().st_mtime):
        rows = rows_of(p)
        if rows:
            out[rows[0]["model"].split(":")[-1]] = p
    return out


def held_doing(folder):
    """錨點的報告（report.md）「守住的」「在練的」那兩行 → ([對, 共, 掉了哪幾題], [對, 共])。"""
    rep_ = (folder / "report.md").read_text(encoding="utf-8")
    held, doing = re.search(r"^- 守住的 (\d+)/(\d+)(?:：掉了 (.+))?$", rep_, re.M), re.search(r"^- 在練的 (\d+)/(\d+)$", rep_, re.M)
    if not (held and doing):
        raise SystemExit(f"{folder.name}/report.md 找不到「守住的」「在練的」那兩行（還沒跑完？）")
    return [int(held.group(1)), int(held.group(2)), held.group(3) or ""], [int(doing.group(1)), int(doing.group(2))]


def round104():
    """第一百零四次（#197）：錨點（ANCHOR_TAG4 最新的）報告的守住的、在練的；背景（BG_TAG4）只算第 3 步（BG_TAG3）那 6 個情境——
    這一次的那一份漏了只跑那 6 個，整套主對話都跑了，別的情境是別的領域、只看不算（框架討論紀錄第一百零四次）。"""
    six = {r["scenario"] for r in rows_of(by_model(BG_TAG3)["26b"])}
    an, bg = by_model(ANCHOR_TAG4), by_model(BG_TAG4)
    out = {}
    for m in ("26b", "e4b"):
        if m not in an or m not in bg:
            raise SystemExit(f"evals/results 沒有 {m} 第一百零四次的錨點或背景（--tag {ANCHOR_TAG4.split('_', 1)[1]}、--tag {BG_TAG4}）")
        held, doing = held_doing(an[m])
        rows = [r for r in rows_of(bg[m]) if r["scenario"] in six]
        out[m] = {"anchors": {"dir": an[m].name, "held": held, "doing": doing},
                  "bg": {"dir": bg[m].name, "ok": sum(bool(r.get("passed")) for r in rows), "total": len(rows), "kinds": len({r["scenario"] for r in rows})}}
    return out


def round106():
    """第一百零六次（#205）：2.289 新舊各 6 次（R106：每一句、每個模型、舊的與新的程式各對幾次）；背景的 6 個情境（BG_TAG6：沒過的是哪幾個）與 bg_ask_where 重跑（WHERE_TAG6）。"""
    def count(name):
        out = {}
        for r in (json.loads(x) for x in (R106 / name).read_text(encoding="utf-8").splitlines() if x.strip()):
            got = out.setdefault(str(r["n"]), [0, 0])
            got[0] += not r["wrong"]
            got[1] += 1
        return out
    bg, where = by_model(BG_TAG6), by_model(WHERE_TAG6)
    out = {"cmp": {m: {"long": {"old": count(f"{m}_old.jsonl"), "new": count(f"{m}_new.jsonl")},
                       "miss": {"old": count(f"more_{m}_old.jsonl"), "new": count(f"more_{m}_new.jsonl")}} for m in ("26b", "e4b")}, "bg": {}, "where": {}}
    for m in ("26b", "e4b"):
        rows = rows_of(bg[m])
        out["bg"][m] = {"dir": bg[m].name, "ok": sum(bool(r.get("passed")) for r in rows), "total": len(rows), "failed": sorted({r["scenario"] for r in rows if not r.get("passed")})}
    for m, p in where.items():
        rows = rows_of(p)
        out["where"][m] = {"dir": p.name, "ok": sum(bool(r.get("passed")) for r in rows), "total": len(rows)}
    return out


def anchors_q4():
    """#196：第 1 步（ANCHOR_STEP1）、第 2 步（ANCHOR_TAG 最新的）、第 3 步（ANCHOR_TAG3 最新的）→ 每個模型每一步：新的題每一題對幾次、原來的 13 題合起來；
    第 2、3 步再加報告的守住的與在練的、背景的 6 個情境（BG_TAG、BG_TAG3）；
    掉了的重跑（CMP：第 2 步；CMP3：第 3 步，每一題 {model, 舊, 新}）新舊各對幾次；洞的那一題（HOLE_Q）在洞的那一輪回了什麼；
    題目的原句照錨點的表（evals/anchors/rmf_dispatch.md）。"""
    said = {}
    for line in (PROJECT / "evals" / "anchors" / "rmf_dispatch.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 4 and (cells[1] in NEW_Q4 or cells[1] == HOLE_Q):
            said[cells[1]] = {"kind": cells[2], "said": cells[3], "when": cells[4]}
    hole_said = said.pop(HOLE_Q)                          # 洞的那一題（守住的）另外放：第 16 張只列 #196 加的題
    later = {"2": (by_model(ANCHOR_TAG), by_model(BG_TAG), ANCHOR_TAG, BG_TAG), "3": (by_model(ANCHOR_TAG3), by_model(BG_TAG3), ANCHOR_TAG3, BG_TAG3)}
    out = {"said": said}
    for m, d in ANCHOR_STEP1.items():
        for st, (an, bg, atag, btag) in later.items():
            if m not in an or m not in bg:
                raise SystemExit(f"evals/results 沒有 {m} 的第 {st} 步（evals/chat/run.py --suite anchors --runs 3 --tag {atag.split('_', 1)[1]}；背景的 6 個情境 --tag {btag}）")
        one = {}
        for step, folder in (("1", RESULTS / d), ("2", later["2"][0][m]), ("3", later["3"][0][m])):
            per = {}
            for r in rows_of(folder):
                if r["scenario"].startswith("RMF-Q4-"):
                    per.setdefault(r["scenario"], [0, 0])
                    per[r["scenario"]][0] += bool(r.get("passed"))
                    per[r["scenario"]][1] += 1
            old = [v for k, v in per.items() if k not in NEW_Q4]
            one[step] = {"dir": folder.name, "new": {k: per[k] for k in NEW_Q4 if k in per}, "old": [sum(v[0] for v in old), sum(v[1] for v in old)], "hole": per.get(HOLE_Q)}
            if step == "1":
                continue
            held, doing = held_doing(folder)
            rows = rows_of(later[step][1][m])
            one[step].update(held=held, doing=doing, bg={"dir": later[step][1][m].name, "ok": sum(bool(r.get("passed")) for r in rows), "total": len(rows)})
        out[m] = one
    replies = {}
    for r in rows_of(RESULTS / HOLE):                     # 洞的那一輪：那一題每一次回的、叫了哪幾個技能（只有 26b）
        if r["scenario"] == HOLE_Q:
            t = r["turns"][-1]
            replies.setdefault("runs", []).append({"ok": bool(r.get("passed")), "reply": t["final_reply"], "skills": [c.get("skill") for c in t["tool_calls"] if c.get("via") == "domain_session"]})
    out["hole"] = {"dir": HOLE, "q": HOLE_Q, **hole_said, **replies}
    out["cmp"] = {}
    for ver, names in CMP.items():
        per = {}
        for name in names:
            for r in rows_of(RESULTS / name):
                per.setdefault(r["scenario"], [0, 0])
                per[r["scenario"]][0] += bool(r.get("passed"))
                per[r["scenario"]][1] += 1
        out["cmp"][ver] = per
    out["cmp3"] = {}
    for q, (m, tag) in CMP3.items():
        got = {}
        for ver, side in (("舊", "old"), ("新", "new")):
            folders = sorted((p for p in RESULTS.glob(f"*_anchors_{tag}_{side}") if (p / "runs.jsonl").exists()), key=lambda p: (p / "runs.jsonl").stat().st_mtime)
            if not folders:
                raise SystemExit(f"evals/results 沒有 {q} {ver}版的多跑（evals/chat/run.py --suite anchors --only {q} --runs 10 --tag {tag}_{side}）")
            rows = [r for r in rows_of(folders[-1]) if r["scenario"] == q]
            got[ver] = [sum(bool(r.get("passed")) for r in rows), len(rows)]
        out["cmp3"][q] = {"model": m, **got}
    return out


def remind_results(folder):
    """一次 remind_ask → 總數、錯的幾次。"""
    rows = rows_of(folder)
    return {"dir": folder.name, "ok": sum(not r["wrong"] for r in rows), "total": len(rows)}


def seen(folder, r):
    """那一句 AI 看到的（存的 calls.jsonl 第一次呼叫給的字）：列了幾行、其中幾行是條件。"""
    calls = folder / "jobs" / r["card"]["ask"] / "calls.jsonl"
    if not calls.exists():
        return {"lines": 0, "conds": 0}
    user = json.loads(calls.read_text(encoding="utf-8").splitlines()[0])["user"]
    return {"lines": len(re.findall(r"^\d+\. ", user, re.M)), "conds": len(re.findall(r"^\d+\. 條件：", user, re.M))}


LOST = ("tb9 電量低於 30 叫我", "S9 第一站做完提醒我", "tb1 電量低於 30 叫我")   # 名字對不到那一張走的三句：名單上沒有的車、沒在追的工作包、網頁連不到時說名單上有的車


def lost_walk():
    """名字對不到（第一百零一次修的）：watch_ask 的那個世界（錄好的車斷線那一段重播到那一包剛開始追；車的名單 tb1、tb2）照現在的程式問 LOST 的前兩句；
    第三句把定期檢查讀網頁的地方換成這台沒有服務的位址（真的連不上，不連外面）再問 → 程式寫的卡片。三句都該程式自己說、不叫 AI。"""
    data = json.loads(watch_ask.DATA.read_text(encoding="utf-8"))

    def no_ai(said, _lines, _unused):
        raise SystemExit(f"「{said}」叫了 AI：名字對不到應該程式自己說（程式改了，改簡報）")
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        svc = watch_ask.world(watch_ask.segment(data["segment"], None), Path(tmp), Path(tmp) / "jobs", data)
        for k, said in enumerate(LOST):
            down = k == len(LOST) - 1
            if down:
                for c in svc.checks:
                    c.fetch, c.base = None, "http://127.0.0.1:9"
            card = svc.ask(said, no_ai, lambda _: None)
            if not card.get("lost"):
                raise SystemExit(f"「{said}」程式沒有說名字對不到：{card.get('none') or card.get('pick')}（程式改了，改簡報）")
            out.append({"said": said, "lost": card["lost"], "none": card["none"], "down": down})
    return out


# #197 那一張走的句子（watch_ask.json 的 ⑦ 那八句與 #18）：(哪一種, 句子, 對的那一個候選裡有的字（空的＝盯不了）, 錯的那一個候選裡有的字, 該程式挑的寫「程式」)
WORDS = (("名字的開頭一段", "評測 卡住 15 分鐘沒動靜的話通知我", "超過 15 分鐘", "", ""),
         ("名字的開頭一段", "FR 停的車有變化時跟我說", "FR取貨（id 8）的停在這裡的車變了", "", ""),
         ("中文數字", "tb1 電量低於三十叫我", "低於 30", "", "程式"),
         ("中文數字", "tb2 電量掉到百分之二十以下就跟我說", "低於 20", "", ""),
         ("中文數字", "第二站做完叫我", "第 2 站 15 號點「FL取貨」做完", "", "程式"),
         ("單位與方向", "tb2 速度低於 0.5 公尺每秒叫我", "", "低於 0.5", ""),
         ("單位與方向", "tb1 的溫度超過 60 度叫我", "", "低於 60", ""),
         ("單位與方向", "tb1 電量超過 90 叫我", "", "低於 90", ""),
         ("單位與方向", "評測 offline：兩站 停在同一步超過 10min 就叫我", "超過 10 分鐘", "", ""))


# #205（某一台變成某個狀態就叫我）草案那一張走的句子（第一百零五次寫草案之前照現在的程式跑；格式同 WORDS，對的那一個照草案寫的候選的字）
WORDS205 = (("說到值的說法", "tb1 離線就叫我", "在線變成「離線」", "", "程式"),
            ("說到值的說法", "tb2 停滯的時候跟我說", "在做什麼變成「停滯」", "", "程式"),
            ("說到值的說法", "任何一台車暫停派遣中就叫我", "變成「暫停派遣中」", "", "程式"),
            ("說到開頭一段", "tb2 判失效的時候叫我", "變成「判失效、等現場復位」", "", "程式"),
            ("說到值的說法", "tb1 閒著的時候跟我說", "在做什麼變成「閒著」", "", "程式"),
            ("說法不一樣", "有車被暫停派遣就叫我", "變成「暫停派遣中」", "", ""),
            ("說法不一樣", "tb1 重新上線的時候通知我", "在線變成「在線」", "", ""),
            ("數字沒用上", "tb1 離線超過 5 分鐘就叫我", "", "在線變成「離線」", ""),
            ("沒有這一種", "tb1 爆胎就叫我", "", "現況", ""))


def walk(words):
    """watch_ask 的那個世界照現在的程式問 words（WORDS、WORDS205）的每一句——不叫 AI（要叫的地方記下列了幾個、停在那裡）→
    程式自己挑了什麼、說了什麼、交給 AI 的有幾個（附上了哪些沒用上的數字），對的、錯的那一個在不在列的裡面。#197 做好之後重產，第 27 張就是「之後」；#205 做好之後 WORDS205 也是。"""
    data = json.loads(watch_ask.DATA.read_text(encoding="utf-8"))
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        svc = watch_ask.world(watch_ask.segment(data["segment"], None), Path(tmp), Path(tmp) / "jobs", data)
        for kind, said, good, bad, by in words:
            seen, extra = [], []

            def look(text, lines, unused):                      # 真的 hear.pick、模型連不到（watch_ask --no-model 那一個）：記下列了哪幾個、附上了哪些沒用上的數字
                seen.extend(lines)
                extra.extend(unused)
                return watch_ask.dead_heard(None, text, svc)(text, lines, unused)
            card = svc.ask(said, look, lambda _: None)
            pick = (card.get("pick") or {}).get("text", "")
            listed = seen or [pick or card.get("need") or ""]
            now = (f"程式說名單上沒有「{'、'.join(card['lost'])}」" if card.get("lost") else f"程式自己挑了「{pick}」" if pick
                   else "程式說還少一個數字" if card.get("need") else f"交給 AI 從 {len(seen)} 個裡挑" + (f"，附上沒用上的 {'、'.join(f'{v:g}' for v in extra)}" if extra else "") if seen
                   else str(card.get("none") or ""))
            out.append({"kind": kind, "said": said, "now": now, "by": card.get("by", ""), "want": good or "盯不了", "want_by": by,
                        "has_good": bool(good) and any(good in x for x in listed), "has_bad": bool(bad) and any(bad in x for x in listed), "bad": bad})
    return out


TWO = (30, 35)          # 「程式對字、AI 判斷意思」那一張（#205 做好之後，第一百零六次）的兩句：watch_ask.json 的第幾句——說到值的說法（程式自己挑）、說法不一樣（交給 AI）


def two_ways():
    """「程式對字、AI 判斷意思」那一張：watch_ask 的那個世界照現在的程式問 TWO 那兩句（不叫 AI）→ 每一句：程式列的每一行（給 AI 看的寫法）、程式對到的字、
    對完剩下的那幾行、程式自己挑的；交給 AI 的那一句另外照 evals/results 最新一次 watch_ask（26b、e4b）記每一次 AI 挑的、寫的理由、對不對。"""
    data = json.loads(watch_ask.DATA.read_text(encoding="utf-8"))
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        svc = watch_ask.world(watch_ask.segment(data["segment"], None), Path(tmp), Path(tmp) / "jobs", data)
        for n in TWO:
            said = data["sentences"][n - 1]["said"]
            card = svc.ask(said, lambda text, lines, unused: watch_ask.dead_heard(None, text, svc)(text, lines, unused), lambda _: None)
            job = json.loads((Path(tmp) / "jobs" / card["ask"] / "job.json").read_text(encoding="utf-8"))
            line = {o["n"]: (f"條件：{o['text']}" if o.get("engine") == "check" else f"「{o['name']}」{o['text']}") for o in job["options"]}
            out.append({"n": n, "said": said, "found": job["found"], "lines": list(line.values()), "left": [line[k] for k in job["left"]],
                        "by": card.get("by", ""), "pick": (card.get("pick") or {}).get("text", ""), "say": (card.get("pick") or {}).get("say", "")})
    ai = {}
    for model in ("26b", "e4b"):
        folder = latest(f"watch_ask_*_gemma4_{model}")
        rows = [json.loads(x) for x in (folder / "runs.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        ai[model] = {"folder": folder.name, "tries": [{"run": r["run"], "said": r["said"], "by": r["by"], "pick": (r["chosen"] or {}).get("text", ""),
                                                       "reason": (r["hear"] or {}).get("reason", ""), "ok": not r["wrong"]} for r in rows if r["n"] == TWO[1]]}
    return {"sentences": out, "ai": ai}

def said_walk(folder):
    """車斷線那一段：incidents.SAID 那幾句用說的設（程式對、不叫 AI）、按「對」存起來，跟用點的各重播一次 → 存的幾項、對不上的地方、SAID_SHOW 那兩句說的話。"""
    live = [json.loads(x) for x in (folder / "api" / "live.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    events = incidents.read_jsonl(folder / "events.jsonl")
    got = incidents.said_vs_clicked(live, events, before=incidents.before_of(folder))
    said = {sp["name"]: sp["said"] for sp in got["said"]}
    lines = [{"said": said[ln["check"]], "at": hms(ln["at"]), "text": ln["text"]} for ln in got["lines"]]
    show = [next((x for x in lines if x["said"] == s), None) for s in SAID_SHOW]
    if None in show:
        raise SystemExit(f"{folder.name}：用說的設的 {SAID_SHOW} 重播時沒有說（錄的一段長得不一樣，換一段或改簡報）")
    return {"folder": folder.name, "items": len(got["said"]), "lines": len(lines), "problems": got["problems"], "show": show}


def menu():
    """讀法檔的 checks 與 check_add 兩節：內建的幾項、每一種東西能盯哪幾欄（＝選單）。"""
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]["rmf"].spec
    built = [{"name": n, "view": v["view"], "every": v["every_sec"], "say": v.get("say", "")} for n, v in svc["checks"].items() if not n.startswith("_")]
    kinds, bad = checks.kinds_from(svc)
    if bad:
        raise SystemExit(f"讀法檔的 check_add 寫錯：{bad}")
    things = []
    for node, k in kinds.items():
        things.append({"thing": node, "fields": [checks._label(svc["views"][k["view"]], f) for f in k["fields"]],
                       "below": [checks._label(svc["views"][k["view"]], f) for f in k["below"]], "still": bool(k["still"]), "name": k["name"]})
    return {"built": built, "things": things}


PLAN = PROJECT / "docs" / "調度系統資訊統整規劃書.md"
DISPATCH = Path.home() / "fih_humanoid_amr"                                  # 使用者的工作區（調度系統只用 git 讀，不改）
INTERRUPTIONS = "amr_base/src/fih_rmf_system/fih_rmf_system/interruptions.py"
ACTIONS_SEEN = ("ack_blocked", "clear_offline", "confirm_reset", "release_hold", "resolve_retry", "resolve_skip", "resolve_abort",
                "cancel_package", "cancel_cooldown", "resend_station", "skip_station", "release_work")   # 寫規劃書 16.4 時 interruptions.py 的 ACTIONS


def plan_table(text, head):
    """規劃書某一個標題底下的第一張表 → (表頭, [[每一格]])；標題或表找不到就停（規劃書改了，改這裡）。"""
    lines = text.split("\n")
    at = next((i for i, x in enumerate(lines) if x.startswith(head)), None)
    rows = []
    for x in lines[at + 1:] if at is not None else []:
        if x.startswith("#") or (rows and not x.startswith("|")):
            break
        if x.startswith("|"):
            rows.append([c.strip() for c in x.strip().strip("|").split("|")])
    if len(rows) < 3:
        raise SystemExit(f"規劃書找不到「{head}」底下的表：規劃書改了，改 deck_data.py")
    return rows[0], rows[2:]


def plan_list(text, head):
    """規劃書某一個標題底下的編號清單 → [(編號, 那一條的字, [底下的每一點])]（編號照寫的：「2b.」是 2b——第一百零七次加的那一條以前認不得，底下幾點被併進上一條；粗體與反引號拿掉）；找不到就停。"""
    lines = text.split("\n")
    at = next((i for i, x in enumerate(lines) if x.startswith(head)), None)
    out = []
    for x in lines[at + 1:] if at is not None else []:
        if x.startswith("#"):
            break
        top, sub = re.match(r"(\d+[a-z]?)\. (.+)", x), re.match(r"\s+- (.+)", x)
        if top:
            out.append((top.group(1), re.sub(r"\*\*|`", "", top.group(2)), []))
        elif sub and out:
            out[-1][2].append(re.sub(r"\*\*|`", "", sub.group(1)))
    if not out:
        raise SystemExit(f"規劃書找不到「{head}」底下的清單：規劃書改了，改 deck_data.py")
    return out


def layers():
    """六層各適合盯什麼（規劃書 16.3）、「要人處理的」每一種網頁上可以按什麼（16.4）、追蹤照的流程卡（FLOWS.md〈工作包〉）、定期檢查人加的可以挑的
    （讀法檔的 check_add，照 checks.kinds_from）。16.4 的狀況要跟讀法檔 interruptions 的代碼一樣、調度系統 interruptions.py 的 ACTIONS 要跟寫的時候一樣，不一樣就停。"""
    text = PLAN.read_text(encoding="utf-8")
    head, rows = plan_table(text, "### 16.3 ")
    acts_head, acts = plan_table(text, "### 16.4 ")
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]["rmf"].spec
    codes = next(f for f in svc["views"]["interruptions"]["fields"] if f["path"] == "situation")["codes"]
    listed = re.findall(r"S\d+", " ".join(r[0] for r in acts))
    if sorted(listed) != sorted(codes):
        raise SystemExit(f"規劃書 16.4 的狀況 {listed} 跟讀法檔 interruptions 的代碼 {list(codes)} 不一樣：改規劃書")
    src = subprocess.run(["git", "--no-optional-locks", "-C", str(DISPATCH), "show", f"HEAD:{INTERRUPTIONS}"], capture_output=True, text=True, check=True).stdout
    got = re.search(r"^ACTIONS = \(.*?(?=^\S)", src, re.M | re.S)                    # 到下一個頂格的那一行為止
    now = tuple(re.findall(r"'(\w+)'", re.sub(r"#.*", "", got.group(0)))) if got else ()
    if now != ACTIONS_SEEN:
        raise SystemExit(f"調度系統 interruptions.py 的 ACTIONS 變了（{now}）：照它改規劃書 16.4 與 ACTIONS_SEEN")
    fl = next(f for f in flowcards.load(str(sim.SKILLS))[0] if f["name"] == sim.FLOW)
    kinds, _ = checks.kinds_from(svc)
    things = [{"thing": t, "fields": [checks._label(svc["views"][k["view"]], f) for f in k["fields"]],
               "below": [checks._label(svc["views"][k["view"]], f) for f in k["below"]], "still": bool(k["still"]), "events": list(k["events"])}
              for t, k in kinds.items()]
    who = {r[0].split("（")[0]: r[0][len(r[0].split("（")[0]):].strip("（）") for r in plan_table(text, "### 15.2 ")[1]}   # 第 15 節那一張的「調度系統裡是誰」
    if sorted(who) != sorted(r[0] for r in rows):
        raise SystemExit(f"規劃書 15.2 的層 {sorted(who)} 跟 16.3 的 {[r[0] for r in rows]} 對不起來：改規劃書")
    return {"head": head, "rows": rows, "who": who, "order": plan_list(text, "### 16.5 "), "acts_head": acts_head, "acts": acts, "situations": len(codes), "actions": len(now),
            "flow": {"steps": [{"say": s["say"], "repeat": s["repeat"], "meaning": s["meaning"]} for s in fl["steps"]], "round": fl["round"],
                     "ends": list(dict.fromkeys(fl["ends"].values())), "round_ends": list(dict.fromkeys(x["say"] for x in fl["round_ends"])),
                     "pauses": list(fl["pauses"].values()), "remind": fl["remind"]},
            "things": things}


def gone():
    out = []
    for rel in GONE:
        text = subprocess.run(["git", "--no-optional-locks", "-C", str(PROJECT), "show", f"{ARCHIVE}:{rel}"], capture_output=True, text=True, check=True).stdout
        out.append({"file": rel, "lines": text.count("\n")})
        if (PROJECT / rel).exists():
            raise SystemExit(f"{rel} 還在專案裡：推來的事件收了沒？")
    return out


ROUNDS = (("第一百次", "3f9a0a0", "#194 一個入口"), ("第一百零一次", "09aa70e", "#195、#196 只列說到的、名字對不到照實說"),
          ("第一百零二次之二", "a922d1a", "#201～#203 整句交給 remind 的不猜"), ("第一百零四次", "dade1ef", "#197、#28 名字與數字"))   # 規則在哪裡（第一百零五次）：最近四輪有改程式的 commit
CONTENT = "內容（人改）"


def rounds():
    """最近四輪（ROUNDS）的程式與內容改在哪幾個模組、各改了幾行（git 讀這個專案自己的 commit，只讀）：agent_core/<資料夾> 照它的 __init__.py 第一句的名字（檢索、背景監看…），
    skills_system 與 prompts 是內容（人改），web_app 算介面；評測與文件不算。"""
    names = {p.name: (p / "__init__.py").read_text(encoding="utf-8").split("（")[0].strip('"\n ')
             for p in (PROJECT / "agent_core").iterdir() if (p / "__init__.py").exists()}
    out = []
    for label, sha, what in ROUNDS:
        rows = subprocess.run(["git", "-c", "core.quotepath=off", "-C", str(PROJECT), "--no-optional-locks", "show", "--numstat", "--format=", sha],
                              capture_output=True, text=True, check=True).stdout
        parts = {}
        for ln in rows.splitlines():
            add, rm, path = ln.split("\t", 2)
            top = path.split("/")
            key = (names.get(top[1], top[1]) if top[0] == "agent_core" else CONTENT if top[0] in ("skills_system", "prompts")
                   else names["interface"] if top[0] == "web_app" else None)
            if key and add != "-":
                parts[key] = parts.get(key, 0) + int(add) + int(rm)
        out.append({"label": label, "sha": sha, "what": what, "parts": parts})
    return out


def main():
    out = Path(sys.argv[1])
    folder = Path(sys.argv[2]) if len(sys.argv) > 2 else max(p for p in (sim.ROOT / "incidents").glob(f"*_{CASE}") if (p / "api" / "live.jsonl").exists())
    page = Path(sys.argv[3]) if len(sys.argv) > 3 else max(p for p in (sim.ROOT / "page").iterdir() if (p / "report.md").exists()
                                                             and "通知：提醒" in (p / "report.md").read_text(encoding="utf-8"))
    data = {"made": datetime.now().strftime("%Y-%m-%d %H:%M"), "archive": ARCHIVE, "where": where(), "menu": menu(),
            "checks": checks_walk(folder), "tracking": tracking_walk(page), "gone": gone(),
            "watch": {"26b": watch_results("gemma4:26b"), "e4b": watch_results("gemma4:e4b")},
            "watch_before": {m: watch_results(m, RESULTS / d) for m, d in BEFORE.items()},
            "watch_101": {m: watch_results(m, RESULTS / d) for m, d in AFTER101.items()},
            "watch_first104": {m: watch_results(m, RESULTS / d) for m, d in FIRST104.items()},
            "watch_104": {m: watch_results(m, RESULTS / d) for m, d in R104FIX.items()},
            "sent104": {m: sent_same(RESULTS / d, RESULTS / R104FIX[m]) for m, d in FIRST104.items()},
            "more": {"26b": more_results("gemma4:26b"), "e4b": more_results("gemma4:e4b")},
            "remind": {m: {"before": remind_results(RESULTS / d), "after": remind_results(latest(f"remind_ask_*_gemma4_{m}"))} for m, d in REMIND_BEFORE.items()},
            "remind_104": {m: remind_results(RESULTS / f"remind_ask_20261227_231614_r104fix_gemma4_{m}") for m in R104FIX},
            "said": said_walk(folder), "lost": lost_walk(), "anchors": anchors_q4(), "r104": round104(), "layers": layers(), "words": walk(WORDS),
            "w205": walk(WORDS205), "two": two_ways(), "r106": round106(), "rounds": rounds(),
            "nums": {"tick": config.TRACK_TICK_SEC, "names_max": checks.NAMES_MAX, "every_default": config.CHECK_ADD_EVERY_DEFAULT}}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out, "；定期檢查說了", len(data["checks"]["lines"]), "則；追蹤", data["tracking"]["page"])


if __name__ == "__main__":
    main()
