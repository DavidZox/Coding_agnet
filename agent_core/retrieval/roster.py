"""名單：人說的名字是哪個領域的什麼（框架討論紀錄〈先查〉、〈先查再問〉）——AI 看到這一句之前，程式先查系統現在有沒有這個名字、那是什麼，不用 AI 猜
（使用者 2026-12-22：關鍵字先找系統狀態，確認有沒有，才決定要不要請人補充；背景資訊先補齊，原始問題才是重點）。全部是程式、不叫 AI；系統的東西
只在資料（領域的 SKILLS.md「名單：」連到的讀法檔、流程卡、地圖、字典），這裡沒有任何系統的名稱。
- 名單（read）：即時狀態列的車、拓樸上的點、往前看的範圍裡的工作（例：工作包）——跟技能 status_check 同一份讀法（walker.setup）。
- 對（match）：人說的名字（words：英文加數字的那種）照問現況的方法——車名，再來工作（walker.match，前後不能再接英文數字）；「N 號點」「N 號站」
  照編號對點、只差最後號碼的一群點說前面那幾個字也算；名單上的名字反過來到句子裡找（中文的名字也對得到，字和字之間有空白也算；長的先，被對到的包住的不再算）。
- 沒有讀法檔的領域，名單就是一個現成的唯讀技能的輸出（scan；規格的 names 寫怎麼取名字，skill_spec.py）：一次全部列出來的（主機上的容器），或一個名字查一次的
  （工作目錄底下的檔案；只查別的名單上沒有的名字，或這一句說到那個領域管的東西時——不然每一個名字都去翻檔案，翻到的又不相關）。清單就是全部的，這一句說到那種東西
  又沒有這個名字，照實說沒有（gone）；不是全部的，找不到不說。
- 一邊讀不到（網頁、事件資料庫、docker）另一邊照樣對，原因記下來，讀到了哪幾種也記（read：上面沒有的名字不是那一種；讀不到的那一種不知道是不是——領域手冊照它填格子，handbook._named）；
  網頁一個路由最多等 ROSTER_WAIT_SEC 秒，資料庫連線等 DB_WAIT 秒（libpq 最少 2 秒）。"""
import json
import os
import re
import subprocess
import sys
import urllib.request

from . import places, status, walker
from ..common.config import ROSTER_ASK_MAX, ROSTER_SHOW, ROSTER_WAIT_SEC

DB_WAIT = "2"
STATEMENT_MS = "2000"
_PATH = re.compile(r"/|\.[A-Za-z]\w{0,4}$")                              # 路徑、檔名、topic：不是在叫清單上的一個東西
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.\-])(\d+)\s*號\s*[點站]")          # 人用編號說一個點：「15 號點」「15號站」（前面接著英文數字的不算）


def reader(parts):
    """照讀法檔連真的 → (讀事件的, 讀網頁的)；讀事件的用完要關（close）。"""
    def get(path):
        with urllib.request.urlopen(parts["url"].rstrip("/") + path, timeout=ROSTER_WAIT_SEC) as r:
            return json.loads(r.read().decode("utf-8"))
    return walker.Source(parts["db"], connect_timeout=DB_WAIT, options=f"-c statement_timeout={STATEMENT_MS}"), get


def read(parts, source, get):
    """讀一次 → ({"cars": [車], "points": {編號: 名字}, "things": [walker.candidates 的每一個], "read": [讀到了的那幾種：car、point、thing（match 的 kind）]}, [讀不到的原因])。
    網頁第一頁就讀不到的，第二頁不再等。"""
    cfg, out, bad = parts["places"], {"cars": [], "points": {}, "things": [], "read": []}, []
    state, why = status.page(get, cfg["state"]["get"])
    if why:
        bad.append(why)
    else:
        out["cars"] = [str(r[cfg["state"]["robot"]]) for r in state.get(cfg["state"]["robots"]) or [] if r.get(cfg["state"]["robot"])]
        out["read"].append("car")
        topo, why = status.page(get, cfg["topology"]["get"])
        if why:
            bad.append(why)
        else:
            out["points"] = places.points(cfg, topo)
            out["read"].append("point")
    try:
        out["things"] = walker.candidates(parts["flow"], parts["maps"], source.recent(walker.codes(parts["flow"])))
        out["read"].append("thing")
    except Exception as e:          # noqa: BLE001  讀不到事件資料庫：照原因記
        bad.append(f"事件資料庫：{type(e).__name__}: {' '.join(str(e).split())[:200]}")
    return out, bad


def runner(scripts_dir, cwd):
    """真的跑一個唯讀技能的腳本（scan 的 run）：(腳本, 參數) → 輸出；從 cwd（這個目錄不在了就是目前的）跑，最多等 ROSTER_WAIT_SEC 秒，等滿了丟 TimeoutError。"""
    cwd = cwd if os.path.isdir(cwd or "") else None

    def run(script, args):
        try:
            res = subprocess.run([sys.executable, os.path.join(scripts_dir, script), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 stdin=subprocess.DEVNULL, cwd=cwd, timeout=ROSTER_WAIT_SEC)
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"{script} 等了 {ROSTER_WAIT_SEC:g} 秒沒有回來") from None
        return (res.stdout or res.stderr).strip()
    return run


def scan(lister, run, words):
    """名單是一個現成的唯讀技能（composite 的 lister）→ ({"items": [{name, what}]}, [讀不到的原因])。一次全部列出來的跑一次；一個名字查一次的，words 的每一個各查一次
    （最多 ROSTER_ASK_MAX 個；只收名字一樣的，副檔名可以不寫；「/」開頭的是 topic 之類的，不查）。"""
    row, one = re.compile(lister["row"]), lister.get("args") == "{name}"
    asks = [w for w in words if not w.startswith("/")][:ROSTER_ASK_MAX] if one else [""]
    items, bad = {}, []
    for w in asks:
        try:
            text = run(lister["script"], [w] if one else [])
        except Exception as e:      # noqa: BLE001  逾時、跑不起來：照原因記
            bad.append(f"{type(e).__name__}: {e}")
            break
        if not text.startswith("[PASS]"):
            bad.append(" ".join(text.split())[:200])
            break
        for ln in text.split("\n"):
            m = row.match(ln)
            name = m.group("name") if m else ""
            if not name or name in lister.get("skip", ()) or one and w.casefold() not in (name.casefold(), name.casefold().split(".")[0]):
                continue
            what = lister["dir"] if m.groupdict().get("dir") else lister["what"]
            key = w if one else name
            if key not in items or what == lister.get("dir"):               # 同一個名字好幾處：有資料夾的寫資料夾
                items[key] = {"name": key, "what": what + (f"（{name}）" if name.casefold() != key.casefold() else "")}
    return {"items": list(items.values())}, bad


def _part(word, name):
    """人只說了名字的一段（從頭或分隔的符號後面開始：nav2 → nav2_test、test → nav2_test）。"""
    return re.search(r"(?:^|[-_.])" + re.escape(word), name, re.I)


def match_items(said, words, lister, items):
    """這一句說的名字是清單上的哪一個（不分大小寫；字和字之間有空白也算、長的先；清單就是全部的，只說了一段的也算：一個寫是哪一個、好幾個都列）
    → [{name: 人說的那一段, what, state: "", whole: True（what 整句念得通，不用再寫是哪個領域的）, key: 清單上的那一個}]。"""
    hits, text = [], said
    for it in sorted((i for i in items if len(i["name"]) > 1), key=lambda i: -len(i["name"])):
        found = re.search(_loose(it["name"]), text, re.I)
        if found:
            hits.append((found.start(), {"name": found.group(0), "what": it["what"], "state": "", "whole": True, "key": it["name"]}))
            text = text[:found.start()] + "\n" * (found.end() - found.start()) + text[found.end():]
    seen = {_flat(h["name"]) for _, h in hits}                               # 整個名字對到過的（一句裡說了兩次）不再當成只說了一段
    for w in (w for w in words if lister.get("all") and w in text and _flat(w) not in seen):
        near = [i["name"] for i in items if _part(w, i["name"])]
        if near:
            what = f"{lister['what']} {near[0]}" if len(near) == 1 else f"{lister['what']}：名字裡有它的有 {len(near)} 個——{'、'.join(near[:ROSTER_SHOW])}"
            hits.append((text.index(w), {"name": w, "what": what, "state": "", "whole": True, "key": near[0] if len(near) == 1 else w}))
    return [h for _, h in sorted(hits, key=lambda x: x[0])]


def _flat(name):
    return "".join(name.split()).casefold()


def shown(names):
    return "、".join(names[:ROSTER_SHOW]) + (f"…（共 {len(names)} 個）" if len(names) > ROSTER_SHOW else "")


def gone(said, words, lister, items, hits):
    """清單就是全部的（lister 的 all）、這一句說到那種東西（word）、說的名字一個都不在上面（hits：match_items 對到的；對到一個就是在說它，別的名字不算）
    → {names: 那幾個, what, have: 現在有哪些}；沒有這回事是 None。"""
    lost = [w for w in words if not _PATH.search(w)] if lister.get("all") and lister["word"] in said and not hits else []
    return {"names": "、".join(lost), "what": lister["what"], "have": shown([i["name"] for i in items]) or "一個都沒有"} if lost else None


def _state(c):
    return "已經結束" if c["ended"] else "還沒做完"


def _one(c):
    """一個工作：「名字」（還沒做完／已經結束）。"""
    return f"「{c['name']}」（{_state(c)}）"


def _loose(name):
    """名單上的名字 → 在句子裡找的寫法：字和字之間有空白也算；英文數字開頭、結尾的前後不能再接英文數字（amr_1 不算寫到 amr_12）。"""
    body = r"\s*".join(re.escape(ch) for ch in name if not ch.isspace())
    return (r"(?<![A-Za-z0-9_])" if re.match(r"[A-Za-z0-9_]", name) else "") + body + (r"(?![A-Za-z0-9_])" if re.search(r"[A-Za-z0-9_]$", name) else "")


def match(said, words, listed, thing):
    """這一句說的名字是名單上的什麼 → [{"name": 人說的那一段, "what": 那是什麼, "state": 對到一個工作時它還沒做完或已經結束（其他是空的）,
    "kind": 哪一種（car 車、thing 工作、point 點；領域手冊照它列有關的節，handbook.words_of）, "key": 是哪一個（同一個東西不管怎麼叫都一樣：記住的事照它對）}]（一樣東西只列一次；沒有是空的）。thing：流程卡的對象叫什麼。"""
    hits, seen = [], set()

    def add(name, kind, key, what, state=""):
        if (kind, key) not in seen:
            seen.add((kind, key))
            hits.append({"name": name, "what": what, "state": state, "kind": "thing" if kind == "things" else kind, "key": key})

    def car(name):
        same = [c for c in listed["cars"] if c == name] or [c for c in listed["cars"] if c.casefold() == name.casefold()]
        return same[0] if len(same) == 1 else None
    for w in words:
        if car(w):
            add(w, "car", car(w), f"車 {car(w)}" if car(w) != w else "車")
            continue
        got = [c for c in walker.match(listed["things"], w) if c["key"].startswith(w) or re.search(_loose(w), c["name"])]     # K1 不算對到「K10 …」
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
    for base in dict.fromkeys(n.rstrip("0123456789 ") for n in listed["points"].values()):      # 一群點只差最後的號碼（<名字>1、<名字>2）：只說前面那幾個字的，是那一群
        group = [n for n in listed["points"].values() if n != base and n.rstrip("0123456789 ") == base]
        if group and base not in listed["points"].values():
            names.append((base, "point", base, f"點：名字是它的有 {len(group)} 個——{shown(group)}", ""))
    for name, kind, key, what, state in sorted((x for x in names if len(x[0]) > 1), key=lambda x: -len(x[0])):
        found = re.search(_loose(name), text)
        if found:
            add(name, kind, key, what, state)
            text = text[:found.start()] + "\n" + text[found.end():]          # 對到的那一段拿掉：短的名字不在裡面再對一次
    return hits


def numbered(text):
    """這一句用編號說的點（「15 號點」「15號站」），照人說的那一段。"""
    return [m.group(0) for m in _NUMBER.finditer(text or "")]


def have(listed, thing):
    """名單上現在有哪些（對不到時照實說的那一段；每一種最多 ROSTER_SHOW 個）：「車 A、B；最近的<工作>「…」…」。"""
    return "；".join(x for x in (f"車 {shown(listed['cars'])}" if listed["cars"] else "",
                                f"最近的{thing}{shown([_one(c) for c in listed['things']])}" if listed["things"] else "") if x)


# ---- 人說的字（待辦 #197：用說的設提醒與定期檢查、對不到名字的檢查、第一關認名字都用這一段——名字跟數字一起分，一條規則一個地方） ----
TIME = {"分鐘": "分", "分": "分", "min": "分", "mins": "分", "小時": "小時", "鐘頭": "小時", "h": "小時", "hr": "小時", "hrs": "小時",
        "秒": "秒", "sec": "秒", "secs": "秒", "s": "秒"}                     # 時間的單位 → 分、小時、秒（語言本來就這樣寫，跟領域無關；欄位的單位寫在讀法檔）
LOW, HIGH = "低", "高"                                                          # 比大小的方向
COMPARE = {"低於": LOW, "少於": LOW, "小於": LOW, "不到": LOW, "超過": HIGH, "高於": HIGH, "大於": HIGH, "多於": HIGH}   # 寫在數字前面的（低於三十）
COMPARE_AFTER = {"以下": LOW, "以上": HIGH}                                      # 寫在數字後面的（二十以下）
_CN = "[零〇一二兩三四五六七八九十百千萬]+"
_CN_DIGIT = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_TEN = {"十": 10, "百": 100, "千": 1000}
_ASCII_NAME = "A-Za-z0-9_./\\-"                                                 # 英文名字的字（跟 lookup.names 認名字的同一種：英文、數字、_ . / -）


def _cn(text):
    """中文數字 → 整數（十二、二十、一百零五、兩千三百、一萬二；沒有十百千萬的照位數念：二〇二六）。"""
    if not re.search("[十百千萬]", text):
        return int("".join(str(_CN_DIGIT[ch]) for ch in text))
    total, part, digit = 0, 0, 0
    for ch in text:
        if ch in _CN_DIGIT:
            digit = _CN_DIGIT[ch]
        elif ch == "萬":
            total, part, digit = (total + part + digit) * 10000, 0, 0
        else:
            part, digit = part + (digit or 1) * _CN_TEN[ch], 0
    return total + part + digit


def ordinals(text):
    """「第」後面的中文數字換成阿拉伯數字（第二站 → 第2站）：對名字、按鈕上的字時只換這一種（名字裡的中文數字不動：三號倉）；只拿來對字，原話不改。"""
    return re.sub(rf"(第\s*)({_CN})", lambda m: m.group(1) + str(_cn(m.group(2))), text or "")


def numerals(text, units=()):
    """取數字之前把中文數字換成阿拉伯數字——只在三種地方：「第」後面（ordinals）、單位前面（三十分鐘；百分之二十 → 20%）、比大小的字旁邊（低於三十、二十以下）；
    只拿來取數字，原話不改。units：讀法檔寫的欄位的單位（例：%）；時間的單位都算，但單獨一個「分」接在中文數字後面不算（十分＝很、三分之一）。"""
    after = sorted({u for u in TIME if u != "分"} | set(units) | {"%"} | set(COMPARE_AFTER), key=len, reverse=True)
    text = re.sub(rf"百分之\s*({_CN}|[0-9]+(?:\.[0-9]+)?)", lambda m: (m.group(1) if m.group(1)[0].isdigit() else str(_cn(m.group(1)))) + "%",
                  ordinals(text).replace("％", "%"))
    text = re.sub(rf"((?:{'|'.join(map(re.escape, COMPARE))})\s*)({_CN})", lambda m: m.group(1) + str(_cn(m.group(2))), text)
    return re.sub(rf"({_CN})(?=\s*(?:{'|'.join(map(re.escape, after))}))", lambda m: str(_cn(m.group(1))), text)


def _unit_pattern(units):
    """單位的寫法（長的先）：英文的單位後面不能再接英文字母（10hz 不是 10 小時）。"""
    return "|".join(re.escape(u) + ("(?![A-Za-z])" if u.isascii() else "") for u in sorted(set(TIME) | set(units), key=len, reverse=True))


def numbers(text, units=(), drop=()):
    """句子裡人說的數字（程式取、不叫 AI）→ [(值, 單位, 方向)]：先拿掉已經對到的字（drop：名字、第幾站…對到的那一段）、空白不算，中文數字照 numerals 換；
    「第」開頭的是第幾、不算；接在英文字母、底線後面的是名字的一部分、不算（名單上沒有的名字，例：amr_07、p0）。
    單位：緊接著的時間的單位（TIME，寫成分、小時、秒）或 units 的一個（讀法檔那一欄寫的，例：%），其他的（公尺、度）當成沒有單位。
    方向：緊接在前面的比大小的字（COMPARE：低於三十）或緊接在單位後面的（COMPARE_AFTER：二十以下）——LOW、HIGH，沒有是空的。"""
    flat = re.sub(r"\s+", "", text or "")
    for w in sorted({re.sub(r"\s+", "", x) for x in drop if x}, key=len, reverse=True):
        flat = flat.replace(w, "｜")
    flat = numerals(flat, units)
    out = []
    for m in re.finditer(rf"(第)?(?<![0-9.A-Za-z_])([0-9]+(?:\.[0-9]+)?)({_unit_pattern(units)})?", flat):
        if m.group(1):
            continue
        before = next((d for w, d in COMPARE.items() if flat[:m.start(2)].endswith(w)), "")
        after = next((d for w, d in COMPARE_AFTER.items() if flat[m.end():].startswith(w)), "")
        out.append((float(m.group(2)), TIME.get(m.group(3) or "", m.group(3) or ""), before or after))
    return out


def quantity(token):
    """一個英文加數字的詞是不是「數字接著時間的單位」（10min、5s、1.5hr）：那是多久，不是名字（lookup.names 不收）。"""
    return re.fullmatch(rf"[0-9]+(?:\.[0-9]+)?(?:{'|'.join(map(re.escape, sorted((u for u in TIME if u.isascii()), key=len, reverse=True)))})", token, re.I) is not None


def _segments(word):
    """一個名字切成一段一段：英文名字的字連在一起的是一段、其他的字（中文…）連在一起的是一段，空白與其他符號隔開（夜班 WP_0815：三站 → 夜班、WP_0815、三站；
    p0取貨 → p0、取貨；K-9 號點 → K-9、號點；amr_07 是一段）。"""
    return re.findall(rf"[{_ASCII_NAME}]+|[^\s{_ASCII_NAME}\W]+", word or "")


def head(word):
    """名字的開頭一段（只說了它也算說了這個名字；待辦 #197）：切成兩段以上才有；至少兩個字、不能只有數字（太容易撞到別的數字）；沒有是空的。"""
    seg = _segments(word)
    return seg[0] if len(seg) > 1 and len(seg[0]) > 1 and not re.fullmatch(r"[0-9.]+", seg[0]) else ""


def said(text, words):
    """這一句說到了 words 的哪幾個（名單上的名字、按鈕上的字）→ {字: 句子裡說到的那一段}（照 words 的順序）：
    整個字在句子裡（_loose：字和字之間有空白也算、英文數字開頭結尾的前後不能再接英文數字，不分大小寫；長的先，被對到的包住的不再算），
    或沒有被整個對到的地方說了它的開頭一段（head；整個名字對到的優先）。同一段對到好幾個字（例：「夜班」對到兩包的名字）都列——哪一個由人或 AI 挑，程式不猜。
    「第」後面的中文數字兩邊都先換（ordinals：第二站對得到「第 2 站」）。"""
    text, words = ordinals(text), [w for w in dict.fromkeys(words) if w and w.strip()]
    hits = {}
    for w in sorted(words, key=lambda w: -len(_flat(w))):
        m = re.search(_loose(ordinals(w)), text, re.I)
        if m:
            hits[w] = m.group(0)
            text = text[:m.start()] + "\n" * (m.end() - m.start()) + text[m.end():]
    for w in words:
        m = None if w in hits or not head(w) else re.search(_loose(ordinals(head(w))), text, re.I)
        if m:
            hits[w] = m.group(0)
    return {w: hits[w] for w in words if w in hits}
