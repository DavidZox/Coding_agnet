"""定期檢查與追蹤的白話簡報（同一個資料夾的 build_deck.py 排）的資料（不是專案的程式）：照現在的程式、內容與錄好的資料算出簡報要的事實，
寫成一個 JSON。做法照 docs/harness說明/deck_data.py：檔案:行號、數字與原文都現找，程式改了重產一次就跟著改；要指的那一行找不到就停，不產生。

- 程式在哪（WHERE）：背景每秒一圈（track.py）、定期檢查（checks.py：內建那一項怎麼比、你加的兩種、名字怎麼學）、追蹤（tracking.py：照流程卡走、
  到了說）、用說的設提醒（track.Service.ask、hear.pick）——每一個要指的地方照那一行的字找行號。
- 內容（人改的）：讀法檔的 checks 一節（看什麼、多久一次）與 check_add 一節（每一種東西能看哪幾欄＝「可以盯的項目」的選單）。
- 走一次定期檢查：車斷線那一段（evals/rmf_sim/incidents.py run offline 錄的，要有每秒的清單）照 incidents.replay_checks 重播（不用 docker、不叫 AI），
  加上 MINE 那兩項你加的（跟用點的新增一樣），記下對話裡說的每一則。
- 走一次追蹤：evals/rmf_sim/page_live.py 最新一次的 report.md（用說的設提醒、按「對」、到了說、做完說的時間與原文）；那一次的截圖
  14_通知_完成.png 複製到這個資料夾（網頁_追蹤.png）。
- 收起來的推來的事件：git 5a259be 裡那幾支的行數（git show，只讀）。
- 用說的設（第一百次）：evals/results 最新一次 watch_ask（26b、e4b）的每一句每一次（runs.jsonl：卡片、誰挑的、AI 寫的理由）——四句的卡片照 26b 第 1 次的原句；
  車斷線那一段用說的設的那幾句照 incidents.said_vs_clicked 重播（按「對」存的跟用點的比、說的時候的原文）。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/定期檢查與追蹤/deck_data.py <輸出的 JSON> [錄好的一段的資料夾] [page_live 的那一次的資料夾]
"""
import json
import re
import shutil
import subprocess
import sys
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

ARCHIVE = "5a259be"                                # 推來的事件收起來之前最後一個 commit（doc/收起來的部分.md 第 4 節）
CASE = "offline"                                   # 走一次定期檢查用的劇本（車斷線）
MINE = ({"kind": "now", "thing": "車", "which": "tb1", "field": "battery_pct", "below": 30, "every": 60},     # 你加的兩項（錄的一段只有幾分鐘：
        {"kind": "still", "thing": "工作包", "which": "", "minutes": 1, "every": 5})                          # 太久沒動用 1 分鐘、每 5 秒看一次）
B = "agent_core/background/"
WHERE = {                                          # 鍵 → (檔案, 那一行有的字, 從有這個字的那一行之後找)
    "tick": (B + "track.py", "def tick(self):", "class Service"),
    "ask": (B + "track.py", "def ask(self, said, heard, note):", "class Service"),
    "pick": (B + "hear.py", "def pick(chat, model, said, lines):", None),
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
    "numbers": (B + "checks.py", "def numbers(text, drop=()):", None),
    "s_add": (B + "track.py", "def _add(self, tid, key, ask, job):", "class Service"),
    "guard": ("agent_core/execution/guard.py", "def guard_check(self, parsed):", "class GuardMixin"),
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
    sent = re.search(r"由 (\w+) 在 (\d\d:\d\d:\d\d) 送出", rep)
    remind = re.search(r"^- (\d\d:\d\d:\d\d) 通知：提醒 (.+)$", rep, re.M)
    done = re.search(r"^- (\d\d:\d\d:\d\d) 通知：完成 (.+)$", rep, re.M)
    if not (said and sent and remind and done):
        raise SystemExit(f"{page}：report.md 找不到用說的設提醒、送出、提醒、完成那幾行（page_live 改了？）")
    shot = page / "14_通知_完成.png"
    shutil.copyfile(shot, HERE / "網頁_追蹤.png")
    return {"page": page.name, "said_at": said.group(1), "said": said.group(2), "card_sec": float(said.group(3)),
            "sent_by": sent.group(1), "sent_at": sent.group(2), "remind_at": remind.group(1), "remind": remind.group(2),
            "done_at": done.group(1), "done": done.group(2)}


CARDS = (1, 15, 4, 20)                             # 簡報走一次的四句（watch_ask.json 的第幾句）：程式對到的低於、程式對到的事件、AI 挑了還少數字、AI 說沒有
SAID_SHOW = ("tb1 有警告的時候跟我說", "tb2 電量低於 90 叫我")   # 重播時說的那幾則挑這兩句的（incidents.SAID 裡的）


def watch_results(model):
    """evals/results 最新一次 watch_ask（那個模型）→ 總數、每一類、程式對得到的叫了幾次 AI、沒過的（說的、挑了什麼、AI 寫的理由）、CARDS 那幾句第 1 次的卡片。"""
    found = sorted((PROJECT / "evals" / "results").glob(f"watch_ask_*_{model.replace(':', '_')}"))
    if not found:
        raise SystemExit(f"evals/results 沒有 {model} 的 watch_ask（evals/rmf_sim/watch_ask.py --model {model} --runs 3 跑一次）")
    rows = [json.loads(x) for x in (found[-1] / "runs.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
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
    return {"dir": found[-1].name, "ok": sum(not r["wrong"] for r in rows), "total": len(rows), "runs": max(r["run"] for r in rows), "kinds": kinds,
            "program_ai": sum(1 for r in rows if data["sentences"][r["n"] - 1].get("by") == "程式" and r["by"] != "程式"),
            "changed": max(r["changed"] for r in rows), "cards": cards,
            "wrong": [dict({"run": r["run"], "n": r["n"], "said": r["said"], "wrong": r["wrong"], "reason": (r["hear"] or {}).get("reason", "")}, **seen(found[-1], r)) for r in rows if r["wrong"]]}


def seen(folder, r):
    """那一句 AI 看到的（存的 calls.jsonl 第一次呼叫給的字）：列了幾行、其中幾行是條件。"""
    calls = folder / "jobs" / r["card"]["ask"] / "calls.jsonl"
    if not calls.exists():
        return {"lines": 0, "conds": 0}
    user = json.loads(calls.read_text(encoding="utf-8").splitlines()[0])["user"]
    return {"lines": len(re.findall(r"^\d+\. ", user, re.M)), "conds": len(re.findall(r"^\d+\. 條件：", user, re.M))}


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


def gone():
    out = []
    for rel in GONE:
        text = subprocess.run(["git", "--no-optional-locks", "-C", str(PROJECT), "show", f"{ARCHIVE}:{rel}"], capture_output=True, text=True, check=True).stdout
        out.append({"file": rel, "lines": text.count("\n")})
        if (PROJECT / rel).exists():
            raise SystemExit(f"{rel} 還在專案裡：推來的事件收了沒？")
    return out


def main():
    out = Path(sys.argv[1])
    folder = Path(sys.argv[2]) if len(sys.argv) > 2 else max(p for p in (sim.ROOT / "incidents").glob(f"*_{CASE}") if (p / "api" / "live.jsonl").exists())
    page = Path(sys.argv[3]) if len(sys.argv) > 3 else max(p for p in (sim.ROOT / "page").iterdir() if (p / "report.md").exists()
                                                             and "通知：提醒" in (p / "report.md").read_text(encoding="utf-8"))
    data = {"made": datetime.now().strftime("%Y-%m-%d %H:%M"), "archive": ARCHIVE, "where": where(), "menu": menu(),
            "checks": checks_walk(folder), "tracking": tracking_walk(page), "gone": gone(),
            "watch": {"26b": watch_results("gemma4:26b"), "e4b": watch_results("gemma4:e4b")}, "said": said_walk(folder),
            "nums": {"tick": config.TRACK_TICK_SEC, "names_max": checks.NAMES_MAX, "every_default": config.CHECK_ADD_EVERY_DEFAULT}}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out, "；定期檢查說了", len(data["checks"]["lines"]), "則；追蹤", data["tracking"]["page"])


if __name__ == "__main__":
    main()
