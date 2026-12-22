"""名單：人說的名字是哪個領域的什麼（框架討論紀錄〈先查〉、〈先查再問〉）——AI 看到這一句之前，程式先查系統現在有沒有這個名字、那是什麼，不用 AI 猜
（使用者 2026-12-22：關鍵字先找系統狀態，確認有沒有，才決定要不要請人補充；背景資訊先補齊，原始問題才是重點）。全部是程式、不叫 AI；系統的東西
只在資料（領域的 SKILLS.md「名單：」連到的讀法檔、流程卡、地圖、字典），這裡沒有任何系統的名稱。
- 名單（read）：即時狀態列的車、拓樸上的點、往前看的範圍裡的工作（例：工作包）——跟技能 status_check 同一份讀法（tracking.setup）。
- 對（match）：人說的名字（words：英文加數字的那種）照問現況的方法——車名，再來工作（tracking.match，前後不能再接英文數字）；「N 號點」「N 號站」
  照編號對點；名單上的名字反過來到句子裡找（中文的名字也對得到，字和字之間有空白也算；長的先，被對到的包住的不再算）。
- 一邊讀不到（網頁、事件資料庫）另一邊照樣對，原因記下來；網頁一個路由最多等 ROSTER_WAIT_SEC 秒，資料庫連線等 DB_WAIT 秒（libpq 最少 2 秒）。"""
import json
import re
import urllib.request

from . import places, status, tracking
from .config import ROSTER_SHOW, ROSTER_WAIT_SEC

DB_WAIT = "2"
STATEMENT_MS = "2000"
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.\-])(\d+)\s*號\s*[點站]")          # 人用編號說一個點：「15 號點」「15號站」（前面接著英文數字的不算）


def reader(parts):
    """照讀法檔連真的 → (讀事件的, 讀網頁的)；讀事件的用完要關（close）。"""
    def get(path):
        with urllib.request.urlopen(parts["url"].rstrip("/") + path, timeout=ROSTER_WAIT_SEC) as r:
            return json.loads(r.read().decode("utf-8"))
    return tracking.Source(parts["db"], connect_timeout=DB_WAIT, options=f"-c statement_timeout={STATEMENT_MS}"), get


def read(parts, source, get):
    """讀一次 → ({"cars": [車], "points": {編號: 名字}, "things": [tracking.candidates 的每一個]}, [讀不到的原因])。網頁第一頁就讀不到的，第二頁不再等。"""
    cfg, out, bad = parts["places"], {"cars": [], "points": {}, "things": []}, []
    state, why = status.page(get, cfg["state"]["get"])
    if why:
        bad.append(why)
    else:
        out["cars"] = [str(r[cfg["state"]["robot"]]) for r in state.get(cfg["state"]["robots"]) or [] if r.get(cfg["state"]["robot"])]
        topo, why = status.page(get, cfg["topology"]["get"])
        if why:
            bad.append(why)
        else:
            out["points"] = places.points(cfg, topo)
    try:
        out["things"] = tracking.candidates(parts["flow"], parts["maps"], source.recent(tracking.codes(parts["flow"])))
    except Exception as e:          # noqa: BLE001  讀不到事件資料庫：照原因記
        bad.append(f"事件資料庫：{type(e).__name__}: {' '.join(str(e).split())[:200]}")
    return out, bad


def _state(c):
    return "已經結束" if c["ended"] else "還在走"


def _one(c):
    """一個工作：「名字」（還在走／已經結束）。"""
    return f"「{c['name']}」（{_state(c)}）"


def _loose(name):
    """名單上的名字 → 在句子裡找的寫法：字和字之間有空白也算；英文數字開頭、結尾的前後不能再接英文數字（amr_1 不算寫到 amr_12）。"""
    body = r"\s*".join(re.escape(ch) for ch in name if not ch.isspace())
    return (r"(?<![A-Za-z0-9_])" if re.match(r"[A-Za-z0-9_]", name) else "") + body + (r"(?![A-Za-z0-9_])" if re.search(r"[A-Za-z0-9_]$", name) else "")


def match(said, words, listed, thing):
    """這一句說的名字是名單上的什麼 → [{"name": 人說的那一段, "what": 那是什麼, "state": 對到一個工作時它還在走或已經結束（其他是空的）}]
    （一樣東西只列一次；沒有是空的）。thing：流程卡的對象叫什麼。"""
    hits, seen = [], set()

    def add(name, kind, key, what, state=""):
        if (kind, key) not in seen:
            seen.add((kind, key))
            hits.append({"name": name, "what": what, "state": state})

    def car(name):
        same = [c for c in listed["cars"] if c == name] or [c for c in listed["cars"] if c.casefold() == name.casefold()]
        return same[0] if len(same) == 1 else None
    for w in words:
        if car(w):
            add(w, "car", car(w), f"車 {car(w)}" if car(w) != w else "車")
            continue
        got = [c for c in tracking.match(listed["things"], w) if c["key"].startswith(w) or re.search(_loose(w), c["name"])]     # K1 不算對到「K10 …」
        if len(got) == 1:
            add(w, "thing", got[0]["key"], f"{thing}「{got[0]['name']}」", _state(got[0]))
        elif got:
            add(w, "things", w, f"{thing}：名字裡有它的有 {len(got)} 個——" + "、".join(_one(c) for c in got[:ROSTER_SHOW]))
    for m in _NUMBER.finditer(said):
        if m.group(1) in listed["points"]:
            called = listed["points"][m.group(1)]
            add(m.group(0), "point", m.group(1), f"點「{called}」" if called else "點（沒有名字）")
    text = said
    names = [(c, "car", c, "車", "") for c in listed["cars"]] + [(n, "point", p, f"{p} 號點", "") for p, n in listed["points"].items()]
    names += [(c["name"], "thing", c["key"], f"{thing}「{c['name']}」", _state(c)) for c in listed["things"]]
    for name, kind, key, what, state in sorted((x for x in names if len(x[0]) > 1), key=lambda x: -len(x[0])):
        found = re.search(_loose(name), text)
        if found:
            add(name, kind, key, what, state)
            text = text[:found.start()] + "\n" + text[found.end():]          # 對到的那一段拿掉：短的名字不在裡面再對一次
    return hits


def have(listed, thing):
    """名單上現在有哪些（對不到時照實說的那一段；每一種最多 ROSTER_SHOW 個）：「車 A、B；最近的<工作>「…」…」。"""
    def few(items):
        return "、".join(items[:ROSTER_SHOW]) + (f"…（共 {len(items)} 個）" if len(items) > ROSTER_SHOW else "")
    return "；".join(x for x in (f"車 {few(listed['cars'])}" if listed["cars"] else "",
                                f"最近的{thing}{few([_one(c) for c in listed['things']])}" if listed["things"] else "") if x)
