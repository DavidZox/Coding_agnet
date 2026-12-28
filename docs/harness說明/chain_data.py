"""白話版「一句話走到 AI」那四張的資料（不是專案的程式；deck_data.py --talk 叫它）：模擬 run s1 --talk 的那一次（網頁真的問的）裡，
「現在每台車的電量剩多少？」四次叫 AI——句型站另外判一次（第一百零八次起）、主 session 挑是哪一種、領域 session 挑手冊的哪一節、看結果用一兩句回答——與「S1 到哪了？」問先前的那一條，
每一段送出去的原文標明從哪裡來（對話手冊、領域清單、程式查的、對話知識拓樸的目錄、調度系統手冊、程式照手冊查的、知識拓樸翻的、人說的）。
使用者 2026-12-25 第八十二次之二：「能把兩個session目前從使用者問題到給AI的上下文中，這中間的鏈路白話的對照實際文本內容跟我說一遍嗎」「你上面這個說明加入說明簡報中」。
錄的那一次不是這兩條路、送出去的字的記號對不上（程式或提示改了）就停：簡報不寫不存在的東西。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
PROMPT = "prompts/domain/handbook.md"

POWER, WHERE = "現在每台車的電量剩多少？", "S1 到哪了？"
DOCS = {"對話手冊": "skills_system/conversation/HANDBOOK.md", "對話知識拓樸": "skills_system/conversation/MAP.md",
        "調度系統手冊": "skills_system/rmf_dispatch/HANDBOOK.md", "調度系統的知識拓樸": "skills_system/rmf_dispatch/MAP.md",
        "流程卡": "skills_system/rmf_dispatch/FLOWS.md", "事件字典": "skills_system/rmf_dispatch/dictionary.json",
        "讀法檔": "skills_system/rmf_dispatch/rmf.service.json"}


def _jobs(talk, kind, key):
    """那一次的某一種過程 → {那一句: [(job, calls)]}。"""
    d = os.path.join(talk, "tracking_web", "logs", kind)
    out = {}
    for j in sorted(os.listdir(d)):
        with open(os.path.join(d, j, "job.json"), encoding="utf-8") as f:
            job = json.load(f)
        with open(os.path.join(d, j, "calls.jsonl"), encoding="utf-8") as f:
            calls = [json.loads(x) for x in f if x.strip()]
        out.setdefault(job.get(key), []).append((job, calls))
    return out


def _one(found, said, what):
    assert len(found.get(said) or []) == 1, f"錄的那一次「{said}」的{what}要剛好一筆：{len(found.get(said) or [])} 筆（換一次錄的，或改 chain_data.py）"
    return found[said][0]


def _call(calls, role, said):
    hit = [c for c in calls if c["role"] == role]
    assert len(hit) == 1, f"「{said}」叫 AI 的 {role} 要剛好一次：{len(hit)} 次"
    return hit[0]


def _block(text, head, stop="【"):
    """「【head】…」那一塊（到下一個 stop 為止）→ (標題同一行後面的字, 下面每一行（去掉空行）)；找不到就停。"""
    assert head in text, f"送出去的字裡找不到「{head}」：格式變了，chain_data.py 要跟著改"
    part = text.split(head, 1)[1]
    part = part.split("\n" + stop, 1)[0] if stop else part
    rest, _, body = part.partition("\n")
    return rest.strip(), [ln.rstrip() for ln in body.split("\n") if ln.strip()]


def prompt_says(tag, needle=""):
    """領域 session 那兩次的固定的字（prompts/domain/handbook.md 的 @tag）：第一行，加上含 needle 的那一行；找不到就停。"""
    with open(os.path.join(P, PROMPT), encoding="utf-8") as f:
        text = f.read()
    mark = f"<!-- @{tag} -->"
    assert mark in text, f"{PROMPT} 沒有 {mark}：提示改了，chain_data.py 要跟著改"
    body = [ln for ln in text.split(mark, 1)[1].split("<!-- @", 1)[0].split("\n") if ln.strip()]
    more = [ln.lstrip("- ") for ln in body if needle and needle in ln]
    assert not needle or more, f"{PROMPT} 的 @{tag} 沒有「{needle}」：提示改了，chain_data.py 要跟著改"
    return [body[0]] + more[:1]


def _json(raw):
    return json.loads(raw) if isinstance(raw, str) else raw


def first_station(job, call):
    """第 1 站：主 session 第一次回覆送出去的四樣（系統提示、前面的對話、人說的那一句、程式加的那一則）與 AI 回的。"""
    m = call["messages"]
    head, said, tail = m[0]["content"], m[-2]["content"], m[-1]
    assert m[0]["role"] == "system" and m[-2]["role"] == "user" and said == POWER, "第一次回覆的訊息排法變了：chain_data.py 要跟著改"
    assert tail["role"] == "system" and tail["content"].startswith("系統先查過"), "電量那一句最後一則不是程式查的（系統）：格式變了"
    assert "\n清單：\n" in head, "system prompt 沒有對話手冊的清單：格式變了"
    options = [ln for ln in head.split("\n清單：\n", 1)[1].split("\n") if ln[:1].isdigit()]
    look = [ln for ln in tail["content"].split("\n\n", 1)[0].split("\n") if ln.strip()]
    index = [ln for ln in tail["content"].split("## 先前的東西", 1)[1].split("\n")[1:] if ln[:2] in ("2a", "2b", "2c", "2d", "2e")]
    assert len(index) == 5, f"先前的東西的目錄要 5 行（2a～2e）：{len(index)}"
    got = _json(call["raw"])
    labels = {o["id"]: o["label"] for o in job["options"]}
    return {"system_chars": len(head), "options": options, "history": len(m) - 3, "said": said, "look": look, "index": index,
            "pick": got["pick"], "picked": [labels.get(p, p) for p in got["pick"]], "goal": ((got.get("action") or {}).get("task") or {}).get("goal", ""),
            "ms": call["ms"], "action": job["decision"]["action"]}


def domain_stations(job, calls):
    """第 2 站（挑手冊的哪一節）與第 3 站（看結果回答）送出去的、AI 回的。"""
    pick, answer = _call(calls, "pick", POWER), _call(calls, "answer", POWER)
    _, items = _block(pick["user"], "【要回答的項目】")
    _, names = _block(pick["user"], "【系統查過的名字】")
    _, menu = _block(pick["user"], "【手冊】", stop=None)
    assert names and menu and menu[-1].split(". ", 1)[-1].startswith("手冊沒有"), "沒有查過的名字、或目錄最後一行不是「手冊沒有」：格式變了"
    got = _json(pick["response"])["picks"]
    assert len(got) == 1, f"電量那一句 AI 挑了 {len(got)} 筆：例子要一筆"
    skill, did = _block(answer["user"], "【系統照手冊查的】")
    asked, _ = _block(answer["user"], "【使用者問的】", stop=None)
    read_line = next((ln for ln in did if ln.startswith("（讀法：")), None)
    assert skill and read_line, "查到的結果沒有技能那一行或「讀法」那一行：讀法檔或技能的寫法變了"
    reply = _json(answer["response"])["answers"][0]["text"]
    return {"items": items, "names": names, "menu": menu, "pick": got[0], "pick_ms": pick["ms"],
            "skill": skill, "result": [ln for ln in did if not ln.startswith("（讀法：")], "read": read_line,
            "asked": asked, "reply": reply, "answer_ms": answer["ms"], "book": job.get("book", {}).get("none", "")}


def recall_path(job, calls):
    """另一條路：問先前的（主 session 自己答）——第一次回覆挑了哪一節，程式載入的那幾行，AI 照哪一行答。"""
    first, ans = _call(calls, "first", WHERE), _call(calls, "answer", WHERE)
    assert job["decision"]["action"] == "照地圖回", f"錄的那一次「{WHERE}」不是問先前的（{job['decision']['action']}）：換一次錄的"
    loaded = ans["messages"][-1]["content"]
    assert loaded.startswith("你挑了「問先前的」"), "照先前的答那一則的開頭變了：chain_data.py 要跟著改"
    body = loaded.split("\n只能照這幾行回答", 1)[0].split("\n")[1:]
    got, said = _json(first["raw"]), _json(ans["raw"])
    lines = [ln for ln in body if ln.strip()]
    used = [ln for ln in lines if ln.split(".", 1)[0].strip() in {str(n) for n in said.get("lines", [])}]
    assert used, f"AI 照的那幾行（{said.get('lines')}）在載入的裡面找不到"
    track = next((k for k, ln in enumerate(lines) if ln.startswith("〈在追的〉")), None)
    assert track is not None, "載入的沒有〈在追的〉：例子要問在追的"
    return {"pick": got["pick"], "heads": [ln for ln in lines if ln.startswith("〈")], "track": lines[track + 1:track + 4],
            "written": said.get("written"), "lines": said.get("lines"), "answer": said.get("answer", ""), "ms": [first["ms"], ans["ms"]]}


def collect(talk, ref):
    """talk：模擬 run s1 --talk 的那一次 → 白話版那四張的資料。"""
    gates, doms = _jobs(talk, "gate_jobs", "said"), _jobs(talk, "domain_jobs", "question")
    gj, gc = _one(gates, POWER, "第一關")
    dj, dc = _one(doms, POWER, "領域 session")
    wj, wc = _one(gates, WHERE, "第一關")
    one = first_station(gj, _call(gc, "first", POWER))
    assert one["action"] == "交辦", f"錄的那一次電量那一句沒有交給領域（{one['action']}）：換一次錄的"
    _call(gc, "mood", POWER)                                            # 句型站：另外叫一次（不帶對話），要剛好一次
    mood = gj.get("mood_call") or {}
    assert mood.get("mood") and not mood.get("error"), f"錄的那一次電量那一句句型站沒有判出來（{mood}）：換一次錄的"
    for name, rel in DOCS.items():
        ref(rel, "")                                                    # 文件要在（不在 deck_data.ref 會停）
    sites = {"mood": ref("agent_core/main_session/mood.py", "def judge"),
             "several": ref("agent_core/main_session/gate.py", "if decision[\"case\"] == SEVERAL and {o[\"action\"]"),
             "only": ref("agent_core/domain_session/handbook.py", "def _only"),
             "look": ref("agent_core/retrieval/lookup.py", "def _gate_look"),
             "menu": ref("agent_core/domain_session/domain_session.py", "def _book_pick"),
             "map": ref("agent_core/main_session/gate.py", "def drawer_index")}
    sites["prompt"] = ref(PROMPT, "<!-- @pick_system -->")
    dom = domain_stations(dj, dc)
    title, none = one["picked"][0].split("：", 1)[-1], dom["menu"][-1].split(". ", 1)[-1].split("：", 1)[0]

    def filled(says):                                                   # 程式填的值照錄的那一次填（{things} 太長，寫「…」）
        return [x.replace("{title}", title).replace("（{things}）", "（…）").replace("{none}", none) for x in says]
    return {"run": os.path.basename(os.path.normpath(talk)), "power": POWER, "where": WHERE, "first": one, "domain": dom, "recall": recall_path(wj, wc),
            "mood": {"kind": mood["mood"], "ms": mood["ms"]},
            "docs": DOCS, "sites": sites, "pick_says": filled(prompt_says("pick_system", "不要硬挑最像的")), "answer_says": filled(prompt_says("answer_system"))}
