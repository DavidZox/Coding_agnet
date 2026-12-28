"""第 1 章最後「問車在哪、工作包走到哪」、第 2 章「設提醒」、第 5 章「一句話一份」的資料（不是專案的程式；deck_data.py --talk 叫它）：
模擬的調度系統真的跑、網頁真的開的那一次（evals/rmf_sim/sim.py run s1 --talk <模型>：在對話框打「第二站到了跟我說」→ 回「對嗎？」按「對」→ 到站通知），
那一句的每一筆過程與一句話一份都在那一次的 tracking_web/logs。問現況的例子：那一次重播時問到的（meta.json 的 status）；「全部」與對不到的，
用同一份程式（agent_core/retrieval/status.py）在那一次的第一站路上重問一次。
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


def one(folder, line, kind):
    """那一句（一句話一份的那一行）的那一種過程（剛好一筆）→ job.json。"""
    assert len(line["jobs"].get(kind) or []) == 1, f"「{line['said']}」的 {kind} 要剛好一筆：{line['jobs']}"
    with open(os.path.join(folder, "logs", kind, line["jobs"][kind][0], "job.json"), encoding="utf-8") as f:
        return json.load(f)


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def status_examples(sim, run, meta):
    """問現況的五種（第一行 [PASS]／[ERROR] 與下面那一句都照原文）。"""
    from pathlib import Path

    from agent_core.retrieval import status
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

    with open(os.path.join(run, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    web = os.path.join(run, "tracking_web")
    line = sim.talk_record(Path(web), sim.TALK_SAY)
    assert line and meta["tracking_web"]["problems"] == [], f"{run} 不是 run s1 --talk 走完的那一次（沒有一句話一份，或核對沒過）"
    g, d, m = (one(web, line, k) for k in ("gate_jobs", "domain_jobs", "remind_jobs"))
    said, shown, book = line["said"], meta["tracking_web"]["reminded"], d["book"]
    card, press = m["card"], m["pressed"][0]
    files = glob.glob(os.path.join(web, "files", "*"))
    assert len(files) == 1 and [x["skill"] for x in d["steps"]] == ["track", "remind"] and len(book["parts"]) == 1, (files, [x["skill"] for x in d["steps"]])
    notice = next(n for n in rows(os.path.join(files[0], "notices.jsonl")) if n["kind"] == "提醒")
    picked = [c for c in rows(os.path.join(web, "logs", "domain_jobs", d["id"], "calls.jsonl")) if c["role"] == "pick"][-1]
    look = [ln.lstrip("- ") for ln in (g.get("look") or "").split("\n") if ln.strip()][1:]
    mc = g.get("mood_call") or {}
    assert mc.get("mood") and not mc.get("error"), f"{run} 那一句句型站沒有判出來（{mc}）：換一次錄的"
    after = notice["at"] - sim.epoch(notice["ts"])
    conds = [sum(o.get("engine") != "check" for o in m["options"]), sum(o.get("engine") == "check" for o in m["options"])]   # 一個入口（框架討論紀錄第一百次）：時機、條件各幾個
    steps = [
        {"who": "人", "name": "說一句", "at": hms(line["at"]), "say": [said], "refs": []},
        {"who": "AI", "name": "句型站：判一種", "at": f"{mc['ms'] / 1000:.1f} 秒", "say": [f"判成「{mc['mood']}」（{mc['group']}）", f"為什麼：{mc['reason']}"],
         "refs": [ref("agent_core/main_session/gate.py", "def _gate_mood")]},            # 第一百一十次加進來：查名字之前另外判一次
        {"who": "程式", "name": "先查", "at": "", "say": look or ["這一句沒有名字；背景正在追「S1」"], "refs": [ref("agent_core/retrieval/lookup.py", "def _gate_look")]},
        {"who": "AI", "name": "主 session：挑一種", "at": f"{g['ai']['ms'] / 1000:.1f} 秒", "say": [f"挑：{line['label']}", f"為什麼：{g['ai']['reason']}"],
         "refs": [ref("agent_core/main_session/gate.py", "def _gate_first")]},
        {"who": "AI", "name": "領域 session：挑一節", "at": f"{picked['ms'] / 1000:.1f} 秒", "say": [f"〈{line['book'][0]}〉", f"為什麼：{book['thought']}"],
         "refs": [ref("agent_core/domain_session/domain_session.py", "def _book_pick")]},
        {"who": "程式", "name": "照那一節做", "at": "", "say": ["手冊寫「做法：track {工作包}；remind {原話}」", "→ " + "；".join(f"{x['skill']} {x['args']}" for x in d["steps"]), "名字由程式填，不靠 AI"],
         "refs": [ref("agent_core/domain_session/handbook.py", "def plan")]},
        {"who": "程式＋AI", "name": "對是哪一個", "at": f"AI {m['hear']['ms'] / 1000:.1f} 秒" if m.get("hear") else "不叫 AI",
         "say": [f"程式先對按鈕上的字：{'、'.join(m['found']) or '沒對到'}（按鈕寫「第 2 站」）",
                 f"→ 請 AI 從列的 {len(m['options'])} 個（時機 {conds[0]}、定期檢查的條件 {conds[1]}）裡挑：{card['pick']['text']}" if m.get("hear") else f"→ 剩一個：{card['pick']['text']}"],
         "refs": [ref("agent_core/background/tracking.py", "def narrow"), ref("agent_core/background/hear.py", "def pick")]},
        {"who": "程式", "name": "給人看一張", "at": hms(m["at"]), "say": [f"我會在 {card['pick']['text']} 時提醒你。對嗎？", f"［對］　別的時機 {len(card['others'])} 個也列成按鈕"],
         "refs": [ref("agent_core/background/track.py", "def ask(")]},
        {"who": "程式", "name": "直接回", "at": hms(line["at"] + line["sec"]), "say": [line["reply"].split("\n")[0], "用技能自己的話，不再叫 AI 重講"], "refs": [ref("agent_core/domain_session/domain_session.py", "def _book_lead")]},
        {"who": "人", "name": "按「對」", "at": hms(press["at"]), "say": ["這時候才開始等"], "refs": [ref("agent_core/background/tracking.py", "    def remind(self, key")]},
        {"who": "程式", "name": "到站就說", "at": f"到站後 {after:.1f} 秒", "say": [notice["text"]], "refs": [ref("agent_core/background/tracking.py", "def _reminded")]}]
    kinds = {"gate_jobs": "第一關", "domain_jobs": "領域 session", "remind_jobs": "提醒", "extract_jobs": "提煉"}
    fields = [("編號（id）", line["id"], "第一關那一筆的編號；按 👍／👎 也記在它下面"), ("原話（said）", said, "之後照原話找同一類的句子"),
              ("第一關、手冊哪一節（label、book）", f"{line['label']}｜〈{'〉〈'.join(line['book'])}〉", "挑錯的一眼看得到；手冊沒有的，是下一節的材料"),
              ("過程（jobs）", "、".join(f"{kinds.get(k, k)} {len(v)} 筆" for k, v in line["jobs"].items()), "每一筆都有 AI 收到的字與回的原文，點得進去"),
              ("技能（skills）", "、".join(f"{x['name']}{' ✓' if x['ok'] else ' ✗'}（#{x['id']}）" for x in line["skills"]), "用了什麼、成功了沒、結果的全文在哪"),
              ("回覆（reply）", line["reply"].split("\n")[0], "人最後看到的那一則"), ("有問題的地方（flags）", "、".join(line["flags"]) or "沒有", "有東西的先看；整包過程另外留一份"),
              ("模型、版本、花幾秒", f"{line['model']}、{line['version'] or '（這次是複製一份來跑，沒有版本；平常是 git 的編號）'}、{line['sec']} 秒", "改了程式或手冊之後，前後比得出來")]
    return {"run": os.path.basename(os.path.normpath(run)), "model": line["model"], "said": said, "steps": steps, "sec": line["sec"], "lag": round(after, 1),
            "case": {"fields": fields, "path": f"logs/cases/{line['id'][:6]}.jsonl",
                     "refs": [(ref("agent_core/records/cases.py", "def case_begin"), "一句開始"), (ref("agent_core/records/cases.py", "def case_reply"), "回給人的那一則、有問題的地方"),
                              (ref("agent_core/records/cases.py", "def case_end"), "做完了：記一行"), (ref("agent_core/records/cases.py", "def _case_keep"), "整包過程複製一份"),
                              (ref("web_app/server.py", "/api/feedback"), "👍／👎")]},
            "status": {"examples": status_examples(sim, run, meta),
                       "refs": [(ref("agent_core/retrieval/status.py", "def ask"), "看名字決定"), (ref("agent_core/retrieval/status.py", "def _sentences"), "每一台一句、工作包寫名字"),
                                (ref("agent_core/retrieval/status.py", "def _thing_answer"), "工作包：照流程卡走到現在"), (ref("agent_core/retrieval/walker.py", "def find"), "對名字"),
                                (ref("agent_core/retrieval/status.py", "def _when"), "資料是幾點的")]}}
