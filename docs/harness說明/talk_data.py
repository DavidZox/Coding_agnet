"""第 1 章最後「問車在哪、工作包走到哪」、第 2 章「設提醒」、第 5 章「一句話一份」的資料（不是專案的程式；deck_data.py --talk 叫它）：
模擬的調度系統真的跑、網頁真的開的那一次（evals/rmf_sim/sim.py run s1 --talk <模型>：在對話框打「第二站到了跟我說」→ 回「對嗎？」按「對」→ 到站通知），
那一句的每一筆過程與一句話一份都在那一次的 tracking_web/logs。問現況的例子：那一次重播時問到的（meta.json 的 status）；「全部」與對不到的，
用同一份程式（agent_core/status.py）在那一次的第一站路上重問一次。
"""
import glob
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
NOBODY = "S9"                       # 沒有這一台、也沒有這一包：對不到的例子


def hms(at):
    return time.strftime("%H:%M:%S", time.localtime(at))


def one(folder, kind):
    """那一次的那一種過程（剛好一筆）→ (job.json, 編號)。"""
    found = glob.glob(os.path.join(folder, "logs", kind, "*", "job.json"))
    assert len(found) == 1, f"{folder} 的 {kind} 要剛好一筆，有 {len(found)} 筆"
    with open(found[0], encoding="utf-8") as f:
        return json.load(f), os.path.basename(os.path.dirname(found[0]))


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def status_examples(sim, run, meta):
    """問現況的五種（第一行 [PASS]／[ERROR] 與下面那一句都照原文）。"""
    from pathlib import Path

    from agent_core import status
    parts, name, more = sim.status_parts(), meta["document"]["task"], {}

    def each(board, source, get, at):
        if more or not status.ask(parts, name, source, get, at).get("line") or "路上" not in status.ask(parts, meta["robot"], source, get, at)["text"]:
            return
        for key, who in (("all", status.ALL), ("nobody", NOBODY)):
            more[key] = status.ask(parts, who, source, get, at)["text"]
    with tempfile.TemporaryDirectory(prefix="deck_status_") as tmp:
        sim.replay(Path(run), meta, Path(tmp) / "replay", each=each)
    ex = meta["status"]["examples"]
    assert more and {"robot_on_road", "package_running", "package_done"} <= set(ex), (list(more), list(ex))
    return [{"ask": f"{meta['robot']} 在哪？", "how": "即時狀態裡有這一台 → 車", "text": ex["robot_on_road"]},
            {"ask": "每一台車在哪？", "how": "對象寫「全部」→ 每一台各一句；沒回報過的照實說", "text": more["all"]},
            {"ask": f"{name} 到哪了？", "how": "不是車 → 照名字對到這一包，從第一筆走到現在", "text": ex["package_running"]},
            {"ask": f"{name} 做完了沒？", "how": "同一個技能；走完了就說花多久", "text": ex["package_done"]},
            {"ask": f"{NOBODY} 到哪了？", "how": "車、包都對不到 → 照實說，列現在有的", "text": more["nobody"]}]


def collect(run, ref):
    sys.path.insert(0, os.path.join(P, "evals", "rmf_sim"))
    import sim  # noqa: E402  模擬調度系統：這一次怎麼錄的、怎麼重播
    from pathlib import Path

    from agent_core import gate, prompt_files
    with open(os.path.join(run, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    web = os.path.join(run, "tracking_web")
    line = sim.talk_record(Path(web), sim.TALK_SAY)
    assert line and meta["tracking_web"]["problems"] == [], f"{run} 不是 run s1 --talk 走完的那一次（沒有一句話一份，或核對沒過）"
    (g, _), (d, _), (m, _) = one(web, "gate_jobs"), one(web, "domain_jobs"), one(web, "remind_jobs")
    said, shown = line["said"], meta["tracking_web"]["reminded"]
    card, press = m["card"], m["pressed"][0]
    files = glob.glob(os.path.join(web, "files", "*"))
    assert len(files) == 1 and d["steps"][0]["skill"] == "remind" and len(d["steps"]) == 1, (files, [s["skill"] for s in d["steps"]])
    notice = next(n for n in rows(os.path.join(files[0], "notices.jsonl")) if n["kind"] == "提醒")
    seen = [x for x in rows(os.path.join(files[0], "progress.jsonl")) if x["at"] <= m["at"]][-1]["line"]            # 領域 session 選技能那時在追的那一行
    tail = prompt_files.load("harness/state_tail.md", "background", lines="\n".join("- " + x["text"] for x in gate.background_parts([f"- 在追：{seen}"])[0]))
    after = notice["at"] - sim.epoch(notice["ts"])
    steps = [
        {"who": "人", "name": "說一句", "at": hms(line["at"]), "say": [said], "refs": []},
        {"who": "AI", "name": "主 session：先挑", "at": f"{g['ai']['ms'] / 1000:.1f} 秒", "say": [f"挑：{line['label']}", f"為什麼：{g['ai']['reason']}"],
         "refs": [ref("agent_core/gate.py", "def _gate_first")]},
        {"who": "程式", "name": "寫交辦單", "at": "", "say": [f"要做什麼：{d['goal']}", f"要回答的：{'、'.join(d['items'])}（原話）"], "refs": [ref("agent_core/gate.py", "def task_of")]},
        {"who": "AI", "name": "領域 session：選技能", "at": "", "say": ["看得到「" + tail.strip().split("\n")[0].lstrip("# ").split("（")[0] + "」：", seen.split("：送出")[0] + "…走到第幾站", f"→ 選 remind，參數照抄原話"],
         "refs": [ref("agent_core/prompt.py", "def _background_block"), ref("agent_core/domain_session.py", "def _skill")]},
        {"who": "程式＋AI", "name": "對時機", "at": f"AI {m['hear']['ms'] / 1000:.1f} 秒" if m.get("hear") else "不叫 AI",
         "say": [f"程式先對按鈕上的字：{'、'.join(m['found']) or '沒對到'}（按鈕寫「第 2 站」）",
                 f"→ 請 AI 從列的 {len(m['options'])} 個裡挑：{card['pick']['text']}" if m.get("hear") else f"→ 剩一個：{card['pick']['text']}"],
         "refs": [ref("agent_core/tracking.py", "def narrow"), ref("agent_core/hear.py", "def pick")]},
        {"who": "程式", "name": "給人看一張", "at": hms(m["at"]), "say": [f"我會在 {card['pick']['text']} 時提醒你。對嗎？", f"［對］　別的時機 {len(card['others'])} 個也列成按鈕"],
         "refs": [ref("web_app/track.py", "def ask(")]},
        {"who": "AI", "name": "主 session：回覆", "at": hms(line["at"] + line["sec"]), "say": [line["reply"].split("\n")[0]], "refs": [ref("agent_core/orchestrator.py", "def domain_render")]},
        {"who": "程式", "name": "補一句", "at": "同一刻", "say": [shown["note"]], "refs": [ref("web_app/track.py", "    def unpressed(self)")]},
        {"who": "人", "name": "按「對」", "at": hms(press["at"]), "say": ["這時候才開始等"], "refs": [ref("agent_core/tracking.py", "    def remind(self, key")]},
        {"who": "程式", "name": "到站就說", "at": f"到站後 {after:.1f} 秒", "say": [notice["text"]], "refs": [ref("agent_core/tracking.py", "def _reminded")]}]
    kinds = {"gate_jobs": "第一關", "domain_jobs": "領域 session", "remind_jobs": "提醒", "extract_jobs": "提煉"}
    fields = [("編號（id）", line["id"], "第一關那一筆的編號；按 👍／👎 也記在它下面"), ("原話（said）", said, "之後照原話找同一類的句子"),
              ("第一關（label、action）", f"{line['label']}｜{line['action']}", "挑錯的一眼看得到"),
              ("過程（jobs）", "、".join(f"{kinds.get(k, k)} {len(v)} 筆" for k, v in line["jobs"].items()), "每一筆都有 AI 收到的字與回的原文，點得進去"),
              ("技能（skills）", "、".join(f"{x['name']}{' ✓' if x['ok'] else ' ✗'}（#{x['id']}）" for x in line["skills"]), "用了什麼、成功了沒、結果的全文在哪"),
              ("回覆（reply）", line["reply"].split("\n")[0], "人最後看到的那一則"), ("有問題的地方（flags）", "、".join(line["flags"]) or "沒有", "有東西的先看；整包過程另外留一份"),
              ("模型、版本、花幾秒", f"{line['model']}、{line['version'] or '（這次是複製一份來跑，沒有版本；平常是 git 的編號）'}、{line['sec']} 秒", "改了程式或手冊之後，前後比得出來")]
    return {"run": os.path.basename(os.path.normpath(run)), "model": line["model"], "said": said, "steps": steps, "sec": line["sec"], "lag": round(after, 1),
            "case": {"fields": fields, "path": f"logs/cases/{line['id'][:6]}.jsonl",
                     "refs": [(ref("agent_core/cases.py", "def case_begin"), "一句開始"), (ref("agent_core/cases.py", "def case_reply"), "回給人的那一則、有問題的地方"),
                              (ref("agent_core/cases.py", "def case_end"), "做完了：記一行"), (ref("agent_core/cases.py", "def _case_keep"), "整包過程複製一份"),
                              (ref("web_app/server.py", "/api/feedback"), "👍／👎")]},
            "status": {"examples": status_examples(sim, run, meta),
                       "refs": [(ref("agent_core/status.py", "def ask"), "看名字決定"), (ref("agent_core/status.py", "def _sentences"), "每一台一句、工作包寫名字"),
                                (ref("agent_core/status.py", "def _thing_answer"), "工作包：照流程卡走到現在"), (ref("agent_core/tracking.py", "def find"), "對名字"),
                                (ref("agent_core/status.py", "def _when"), "資料是幾點的")]}}
