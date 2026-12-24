"""對話知識拓樸（框架討論紀錄第 5 節〈role〉第一段，2026-12-19 使用者定的流程：挑 → 按需載入 → 補齊 → 按鈕附理由 → 程式寫交辦單）：
主 session 這段對話裡先前的東西——有哪幾種（一種一節）、程式從哪裡讀（來源）、給 AI 看什麼、人會怎麼說、彼此的關係。
- 文件 skills_system/<CONVERSATION_DIRNAME>/<MAP_NAME>（FILE），讀法是知識文件通用的那一份（knowledge.py），寫錯的指出哪一節（parse）。
- 來源只能寫 SOURCES 那幾個（程式讀得到的；每一個怎麼讀在 lookup.LookupMixin.map_sources），每個剛好一節：文件與程式對不上時程式不能用。
- 對話手冊（gate.py）第一關的那一種寫「- 要看：」連到這裡的節：第一關只看目錄（index：每一節的名稱、是什麼、現在有幾行），挑了那一種
  程式才照「要看」載入那幾節（numbered：一行一個編號）。
"""
import os

from ..common import knowledge
from ..common.config import CONVERSATION_DIRNAME, MAP_NAME

TYPE = "ConversationMap"
FILE = f"{CONVERSATION_DIRNAME}/{MAP_NAME}"     # 寫錯時指出是哪一份（跟領域的「<領域>/<檔名>」同一種寫法）
LABELS = ("是什麼", "來源", "給 AI 看", "人會怎麼說", "關係")
NEEDED = ("是什麼", "來源", "給 AI 看")
SOURCES = ("這段對話", "檢索清單", "背景的追蹤", "背景的通知", "在等的對嗎", "記住的事")
KEPT = "記住的事"            # 跨對話留著的那一個來源（agent_core/records/memory.py）：其他的都是這段對話、這次開機的


def parse(text, path=FILE):
    """拓樸的原文 → (拓樸 {version, sections: [{name, what, source}]（照原文的順序）}, [寫錯的地方：附檔名與哪一節])。"""
    meta, found = knowledge.sections(text, LABELS)
    problems = [f"{path}〈{s['name']}〉：{b}" for s in found for b in s["bad"]]
    if meta.get("type") != TYPE:
        problems.append(f"{path}：開頭的 type 要是 {TYPE}")
    problems += [f"{path}：開頭少了 {k}" for k in ("description", "version") if not meta.get(k)]
    names = [s["name"] for s in found]
    problems += [f"{path}：〈{n}〉寫了兩節" for n in sorted({n for n in names if names.count(n) > 1})]
    out = {"version": meta.get("version", ""), "sections": []}
    for s in found:
        where, lines = f"{path}〈{s['name']}〉", s["lines"]
        missing = [k for k in NEEDED if not lines.get(k)]
        problems += [f"{where}：少了 {k}" for k in missing]
        source = lines.get("來源", "")
        if source and source not in SOURCES:
            problems.append(f"{where}：來源「{source}」看不懂（只能寫 {'、'.join(SOURCES)} 其中一個）")
        for rel in [r.strip() for r in lines.get("關係", "").split("；") if r.strip()]:
            what, arrow, target = rel.rpartition("→")
            if not arrow or not what.strip() or not target.strip():
                problems.append(f"{where}：關係「{rel}」要寫成「X → 另一節」")
            elif target.strip() not in names:
                problems.append(f"{where}：關係「{rel}」連到沒有的節〈{target.strip()}〉")
        if not missing and source in SOURCES:
            out["sections"].append({"name": s["name"], "what": lines["是什麼"], "source": source})
    used = [s["source"] for s in out["sections"]]
    problems += [f"{path}：來源「{src}」寫了 {used.count(src)} 節（每個來源剛好一節）" for src in SOURCES if used.count(src) != 1]
    return out, problems


def load(base):
    """skills_system/<FILE> → (拓樸, [寫錯的地方])；讀不到也是寫錯。"""
    try:
        with open(os.path.join(base, CONVERSATION_DIRNAME, MAP_NAME), encoding="utf-8") as f:
            return parse(f.read())
    except OSError as e:
        return None, [f"{FILE}：讀不到（{type(e).__name__}）"]


def index(cmap, current):
    """第一關的目錄：[(節的名稱, 是什麼, 現在有幾行)]（拓樸的順序）。current：{來源: [這個來源現在的每一行]}。"""
    return [(s["name"], s["what"], len(current.get(s["source"]) or [])) for s in cmap["sections"]]


def kept(cmap):
    """跨對話留著的那一節的名稱。"""
    return [s["name"] for s in cmap["sections"] if s["source"] == KEPT]


def numbered(cmap, current, names):
    """照「要看」載入：names 那幾節（拓樸的順序）的每一行編號（1 起）→ [{n, section, what, text, rid（存過的結果才有）}]。"""
    out = []
    for s in cmap["sections"]:
        if s["name"] in names:
            for row in current.get(s["source"]) or []:
                out.append({"n": len(out) + 1, "section": s["name"], "what": s["what"], **row})
    return out
