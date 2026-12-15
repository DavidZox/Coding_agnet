"""流程剪報說明的資料：從實際的紀錄一站一站剪原文（演練 f2 的 D2、真實專案評測的 doc_sched_iter），寫成 build_deck.py 讀的 JSON。不是專案的程式。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/deck_data.py <輸出的 JSON>
用哪幾次的紀錄寫在下面的 RB、RB1、RB26、RA（evals/results/ 不進版控，要還在這台機器上）；換紀錄時一起換 D2_VERDICT（Claude 盲判那一件的判定）。
手冊、地圖、程式的行號照標題與函式名稱找，檔案改了也剪得到同一段。
"""
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, P)
sys.path.insert(0, os.path.join(P, "evals", "rehearsal"))
sys.path.insert(0, HERE)
from agent_core import answers, datamap  # noqa: E402
import replay  # noqa: E402
import topology  # noqa: E402  拓樸圖與第 5～15 張的表用同一套說法

RES = os.path.join(P, "evals", "results")
RB = os.path.join(RES, "20261215_070154_rehearsal_gemma4-31b_guess_f2_3")      # 入口 B 的主線（31b 第 3 次）
RB1 = os.path.join(RES, "20261215_064009_rehearsal_gemma4-31b_guess_f2_1")     # D2 往下一層沒過核對
RB26 = os.path.join(RES, "20261215_062614_rehearsal_gemma4-26b_guess_f2_1")    # E1 選「可以再查的地方」
RA = os.path.join(RES, "20261208_114659_repo_gemma4-26b_all_phase3")           # 入口 A
D2 = os.path.join(RB, "logs", "shift_d_D2_capped_hold")
# RB 的 D2 的判定（Claude 盲判；框架討論紀錄第 5 節 f2 的結果）：原因、證據、建議、理由、猜到
D2_VERDICT = ["對", "有", "可行", "猜測（到疊代上限）判定成立；往下一層選了系統參數，判成立：09:06:20 scheduler.max_delay_threshold_iter 被設成 6"
              "（rosout.log:382），之後 6 個衝突就到上限、停車——對；建議提高這個參數", "有"]


def rel(path):
    return os.path.relpath(path, P)


def line_of(folder, fn, k):
    return open(os.path.join(folder, fn), encoding="utf-8").read().split("\n")[k - 1]


def run_of(run_dir, case):
    for x in open(os.path.join(run_dir, "runs.jsonl"), encoding="utf-8"):
        r = json.loads(x)
        if case in r["id"]:
            return r
    raise KeyError(case)


def job(path):
    return json.load(open(path, encoding="utf-8"))


def call(path):
    return json.loads(open(path, encoding="utf-8").readline())


def pretty(raw):
    try:
        return json.dumps(json.loads(raw), ensure_ascii=False, indent=1)
    except ValueError:
        return raw


def section(text, start, stop=None):
    """一段提示裡從 start 那一行開始、到 stop 開頭的那一行之前。"""
    lines = text.split("\n")
    a = next(k for k, ln in enumerate(lines) if ln.startswith(start))
    b = next((k for k in range(a + 1, len(lines)) if stop and lines[k].startswith(stop)), len(lines))
    return "\n".join(lines[a:b])


def block(path, first, last=None):
    """專案的檔案裡從開頭是 first 的那一行，到開頭是 last 的那一行（含）；沒給 last 到下一個標題（# 開頭）之前 → [[行號, 那一行]]。"""
    lines = open(os.path.join(P, path), encoding="utf-8").read().split("\n")
    a = next(k for k, ln in enumerate(lines) if ln.startswith(first))
    b = next(k for k in range(a + 1, len(lines)) if lines[k].startswith(last or "#")) + (1 if last else 0)
    return [[k + 1, lines[k]] for k in range(a, b)]


def line_no(path, start):
    """專案的檔案裡第一個（去掉縮排後）開頭是 start 的行號。"""
    for k, ln in enumerate(open(os.path.join(P, path), encoding="utf-8").read().split("\n"), 1):
        if ln.lstrip().startswith(start):
            return k
    raise KeyError((path, start))


# ---------- 讀實際的紀錄 ----------
d2 = run_of(RB, "D2_")
d5 = run_of(RB, "D5_")
push = d2["push"]
plan_ids = sorted(os.listdir(os.path.join(D2, "plan_jobs")))
g_call = call(os.path.join(D2, "plan_jobs", plan_ids[0], "calls.jsonl"))          # 第一個是列猜測
assert job(os.path.join(D2, "plan_jobs", plan_ids[0], "job.json"))["kind"] == "guess"
assert job(os.path.join(D2, "plan_jobs", plan_ids[1], "job.json"))["kind"] == "deeper"
dp_call = call(os.path.join(D2, "plan_jobs", plan_ids[1], "calls.jsonl"))
dp_job = job(os.path.join(D2, "plan_jobs", plan_ids[1], "job.json"))
dom_ids = sorted(os.listdir(os.path.join(D2, "domain_jobs")))
v_job = job(os.path.join(D2, "domain_jobs", dom_ids[0], "job.json"))                     # 查證猜測 1
dd_job = job(os.path.join(D2, "domain_jobs", dom_ids[1], "job.json"))                    # 往下一層再交辦
assert v_job["goal"].startswith("查證這個猜測") and dd_job["goal"].startswith("往下一層")
cut = os.path.join(RB, "cut", "shift_d", "02")
assert "SCH_TRAFFIC_HOLD" in line_of(cut, "rosout.log", 589)
fail_job = [j for j in (job(f) for f in sorted(glob.glob(os.path.join(RB1, "logs", "shift_d_D2_capped_hold", "domain_jobs", "*", "job.json"))))
            if j["goal"].startswith("往下一層")][0]
e1_dir = os.path.join(RB26, "logs", "shift_e_E1_dock_marker", "plan_jobs")
e1_call = call(sorted(glob.glob(os.path.join(e1_dir, "*", "calls.jsonl")))[0])
e5_dir = os.path.join(RB, "logs", "shift_e_E5_robot_map_old", "plan_jobs")
e5_deeper = [call(os.path.join(e5_dir, d, "calls.jsonl")) for d in sorted(os.listdir(e5_dir))
             if job(os.path.join(e5_dir, d, "job.json"))["kind"] == "deeper"][0]
qa = run_of(RA, "doc_sched_iter")
qa_path = sorted(glob.glob(os.path.join(RA, "logs", "doc_sched_iter", "domain_jobs", "*", "job.json")))[0]
qa_msgs = job(qa_path)["messages"]

# E5：修正之後（c91d288 的 datamap.stops）用同一份推來的內容重算那一站
work = tempfile.mkdtemp(prefix="clip_")
try:
    e5_after = None
    for p in replay.shift_pushes(os.path.expanduser("~/cah_eval/rehearsal/shift_e"), replay.incidents.TZ, os.path.join(work, "e")):
        if "RSM_UNLOCATED robot=tb2" in p["push"]["event"]:
            given = list(dict.fromkeys(p["push"]["known"] + p["push"]["facts"].split("\n")))
            st = datamap.stops(os.path.join(P, "skills_system"), p["folder"], p["push"], p["push"]["known"],
                               {h for h, _ in answers.given_lines(given)}, 15, 4)
            e5_after = [s for s in st if s["say"].startswith("車上的地圖與軟體")][0]
finally:
    shutil.rmtree(work, ignore_errors=True)
assert e5_after and any("robot_tb2.log:2" in x for x in e5_after["lines"])

book = open(os.path.join(P, "skills_system/handbooks/rmf_dispatch.md"), encoding="utf-8").read().split("\n")
map_text = open(os.path.join(P, "skills_system/maps/rmf_dispatch.md"), encoding="utf-8").read()
gu = g_call["user"]
m0 = v_job["messages"][0]["content"]
tc = qa["tool_calls"][0]
rows = []
for k, s in enumerate(dd_job["steps"], 1):
    params = "、".join(f"{p}={v['value']}" for p, v in (s.get("params") or {}).items() if isinstance(v, dict) and v.get("value"))
    rows.append([k, s.get("skill"), params, s.get("status")])
saved = sorted(rel(os.path.join(dp, f)) for dp in glob.glob(os.path.join(D2, "*_jobs", "*")) for f in os.listdir(dp)
               if f.endswith((".json", ".jsonl", ".md")))
maps, _ = datamap.load(os.path.join(P, "skills_system"))
nodes = []
for _, ns in maps:
    for n in ns:
        rel_ = {}
        for f, tgt in n["relations"]:
            rel_.setdefault(tgt, []).append(f)
        nodes.append({"name": n["name"], "kind": topology.kind(n), "relations": [[tgt, "、".join(fs)] for tgt, fs in rel_.items()],
                      "affects": len(n["affects"]), "example": topology.example(n)})
data = {
    "made": datetime.date.today().isoformat(),
    "head": subprocess.run(["git", "-C", P, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip(),
    "map_version": re.search(r"^version:\s*(\S+)", map_text, re.M).group(1),
    "code_lines": {"triggers.push": line_no("evals/incidents/triggers.py", "def push("),
                   "pushed.investigate": line_no("agent_core/pushed.py", "def investigate("),
                   "playbook.run": line_no("agent_core/playbook.py", "def run("), "playbook.check": line_no("agent_core/playbook.py", "def check("),
                   "datamap.render": line_no("agent_core/datamap.py", "def render("), "datamap.stops": line_no("agent_core/datamap.py", "def stops("),
                   "answers.answer_problems": line_no("agent_core/answers.py", "def answer_problems("),
                   "guess_system": line_no("prompts/harness/pushed.md", "<!-- @guess_system -->"),
                   "deeper_system": line_no("prompts/harness/pushed.md", "<!-- @deeper_system -->")},
    "nodes": nodes,
    "paths": {"RB": rel(RB), "RA": rel(RA), "RB1": rel(RB1), "RB26": rel(RB26), "D2": rel(D2), "cut": rel(cut),
              "guess_calls": rel(os.path.join(D2, "plan_jobs", plan_ids[0], "calls.jsonl")),
              "deeper_job": rel(os.path.join(D2, "plan_jobs", plan_ids[1], "job.json")),
              "deeper_calls": rel(os.path.join(D2, "plan_jobs", plan_ids[1], "calls.jsonl")),
              "verify_job": rel(os.path.join(D2, "domain_jobs", dom_ids[0], "job.json")),
              "deep_job": rel(os.path.join(D2, "domain_jobs", dom_ids[1], "job.json")),
              "qa_job": rel(qa_path), "e1_calls": rel(sorted(glob.glob(os.path.join(e1_dir, "*", "calls.jsonl")))[0]), "e5_dir": rel(e5_dir)},
    "handbook": block("skills_system/handbooks/rmf_dispatch.md", "## 回報故障"),
    "handbook_apply": [[k + 1, book[k]] for k in range(len(book)) if book[k].startswith("## ") or book[k].startswith("- 適用：")],
    "map_event": block("skills_system/maps/rmf_dispatch.md", "## 事件"),
    "map_param": block("skills_system/maps/rmf_dispatch.md", "## 系統參數"),
    "map_roster": block("skills_system/maps/rmf_dispatch.md", "## 名冊"),
    "config": block("agent_core/config.py", "# 只留猜測、程式查證", "PUSHED_GUESS ="),
    "g_system": g_call["system"], "g_user": gu, "g_response": pretty(g_call["response"]), "g_ms": g_call["ms"],
    "rendered_param": section(gu, "## 系統參數", "## "), "rendered_roster": section(gu, "## 名冊", "## "),
    "rendered_map": section(gu, "【資料地圖】"),
    "push": push, "d2_playbook": d2.get("playbook"),
    "d5_reply": d5["reply"][:d5["reply"].find("（出處") + 60],
    "e1_user": e1_call["user"], "e1_response": pretty(e1_call["response"]),
    "v_check": section(m0, "【程式查證】", "【為什麼推來】"), "v_m0": m0,
    "v_msgs": {str(k): (pretty(v_job["messages"][k]["content"]) if v_job["messages"][k]["role"] == "assistant" else v_job["messages"][k]["content"])
               for k in range(1, len(v_job["messages"]))},
    "v_answer0": v_job["answers"][0], "v_problems": v_job["problems"],
    "line589": line_of(cut, "rosout.log", 589), "line590": line_of(cut, "rosout.log", 590), "line382": line_of(cut, "rosout.log", 382),
    "dp_stops": dp_job["stops"], "dp_system": dp_call["system"], "dp_user": dp_call["user"], "dp_response": pretty(dp_call["response"]),
    "dp_ms": dp_call["ms"], "dd_m0": dd_job["messages"][0]["content"], "dd_steps": rows, "dd_answers": dd_job["answers"],
    "dd_problems": dd_job["problems"], "dd_blocked": len(dd_job.get("blocked") or []), "dd_turns": dd_job.get("turns"),
    "d2_reply": d2["reply"], "saved": saved, "verdict": D2_VERDICT,
    "fail_answer0": fail_job["answers"][0], "fail_problems": fail_job["problems"],
    "e5_before": section(e5_deeper["user"], "- N1", "- N2"),
    "e5_after": "- N1：" + e5_after["say"] + "：\n" + "\n".join("  " + x for x in e5_after["lines"][1:]),
    "qa_question": "照 fih_rmf_system 的 scheduler 規格書：scheduler.max_delay_threshold_iter 實際上是什麼的上限？預設多少？引用規格書的編號。",
    "qa_tool": {k: tc[k] for k in ("goal", "items", "background", "constraints", "dropped", "added")},
    "qa_msgs": [pretty(m["content"]) if m["role"] == "assistant" else m["content"] for m in qa_msgs],
    "qa_reply": qa["reply"], "qa_seconds": qa["wall_seconds"], "qa_calls": qa["model_calls"],
}
json.dump(data, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(sys.argv[1], len(json.dumps(data, ensure_ascii=False)), "chars")
