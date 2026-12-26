"""推來的事件表（使用者第八十三次之三：「調度系統看起來常見的WARN ERROR這兩類事件…對應觸發會問AI agent的問題也請幫我寫成一個excel檔案」）：
人改的 Excel（skills_system/<領域>/PUSHED.xlsx 的〈推來的事件〉那一張），程式照它判一筆事件算不算推來、推來時要問 AI 哪一題。都是程式，不叫 AI。

- 讀（load）：照表頭認欄（欄的順序可以換，表頭的開頭對得上就算：COLUMNS），一列一種事件。程式用的是啟用、事件代碼、條件、預設問題、白話（背景監看照它寫
  發生了什麼）、壓住（同一段時間把哪幾種併到這一件底下）、要人處理（調度系統自己的清單有這一種：排優先用，有寫就算），類別給網頁分組；其他的欄（為什麼、
  參考的那幾欄）照原樣給人看。讀 Excel 只用標準函式庫（common/xlsx.py）。
- 條件：「欄位=值」，好幾個值用「、」、好幾個條件用「，」；空的是這個代碼都算。判法跟手冊第一部分的「適用」一樣（欄位的值是逗號分開的清單時，裡面有一個就算）。
- 壓住：寫法同手冊第一部分的「適用」（`代碼 欄位=值；代碼`；Alertmanager 的 inhibition）：這一列的事件在開著的一件裡時，寫到的那幾種事件併到那一件底下、不另外開。
- 檢查（load 一起做）：每一列對同一個領域的事件字典（讀法檔 *.service.json 的 track.dictionary）——代碼在、現在的版本在用、等級有 WARN 或 ERROR、
  條件與問題、白話裡的 {欄位} 是那個事件有的、同一個代碼與條件只有一列、問題是問句、啟用寫是或否、壓住寫的代碼字典有、不是自己、條件的欄位那種事件有。
  寫錯的那一列照樣列出來、標出哪裡錯，但不拿來對。
  網頁「推來的事件」那一頁與完整性檢查（evals/integrity）都看這個：人改了 Excel、按「重新讀取」就看得到哪一列不對。
- 對（match）：一筆事件（代碼、欄位）→ 對到的那一列（條件寫得越多越先比——比較細的先算；啟用是否也回，由呼叫的一方看：否的是「不另外問」）；沒對到回 None。
  背景監看（agent_core/background/watch.py）照它判推不推。
- 還沒選的（unselected，load 一起算）：字典裡現在在用、等級有 WARN 或 ERROR、表裡沒有的代碼——網頁列在最下面，要加就在 Excel 加一列。
"""
import glob
import json
import os
import re

from ..common import xlsx
from ..common.config import PUSHED_NAME, PUSHED_SHEET
from ..domain_session import playbook

COLUMNS = (("on", "啟用", True), ("category", "類別", False), ("code", "事件代碼", True), ("cond", "條件", True),
           ("plain", "白話", False), ("ask", "預設問題", True), ("press", "壓住", False), ("need", "要人處理", False))     # (鍵, 表頭的開頭, 一定要有)
YES, NO = "是", "否"
LEVELS = ("WARN", "ERROR")
_CODE = re.compile(r"[A-Z][A-Z0-9_]+$")
_PAIR = re.compile(r"([a-z_][a-z0-9_]*)=(.+)$")
SLOT = re.compile(r"\{(\w+)\}")              # 白話、問題裡的 {欄位}（背景監看照它換成這一件的值）


def dictionary(folder):
    """領域的資料夾 → (讀法檔寫的事件字典的 events：{代碼: {level, fields, in_use, part, meaning…}}, 讀不到的原因或 None)。"""
    for path in sorted(glob.glob(os.path.join(folder, "*.service.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                name = (json.load(f).get("track") or {}).get("dictionary")
        except (OSError, ValueError) as e:
            return {}, f"讀不到讀法檔 {os.path.basename(path)}：{type(e).__name__}"
        if not name:
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                return json.load(f).get("events") or {}, None
        except (OSError, ValueError) as e:
            return {}, f"讀不到事件字典 {name}：{type(e).__name__}"
    return {}, "這個領域的讀法檔（*.service.json）沒有寫事件字典（track.dictionary）"


def _where(text):
    """條件的原文 → ({欄位: [值]}, 看不懂的地方或 None)。"""
    out = {}
    for part in [p.strip() for p in re.split(r"[，,]", text or "") if p.strip()]:
        m = _PAIR.match(part)
        values = [v.strip() for v in m.group(2).split("、") if v.strip()] if m else []
        if not values:
            return {}, f"條件「{part}」看不懂（寫 欄位=值，好幾個值用「、」，好幾個條件用「，」）"
        out[m.group(1)] = values
    return out, None


def _hit(value, want):
    value = "" if value is None else str(value)
    return any(value == w or w in value.split(",") for w in want)


def _check(row, ev, have_dictionary):
    """一列 → [這一列寫錯的地方]。ev 是字典裡那個代碼的那一筆（沒有是 None）。"""
    out = []
    if row["on_cell"] not in (YES, NO):
        out.append(f"啟用寫「{YES}」或「{NO}」（現在是「{row['on_cell']}」）")
    if not row["code"]:
        out.append("沒有事件代碼")
    elif not _CODE.match(row["code"]):
        out.append(f"事件代碼「{row['code']}」不像代碼（大寫英文、數字、底線）")
    elif have_dictionary and ev is None:
        out.append(f"事件字典沒有 {row['code']}")
    if ev is not None:
        if not ev.get("in_use"):
            out.append(f"{row['code']} 在現在的版本沒有在用（字典的狀態：{ev.get('level', '')}）")
        elif not any(lv in str(ev.get("level", "")) for lv in LEVELS):
            out.append(f"{row['code']} 的等級是 {ev.get('level', '')}（這張表只收 WARN、ERROR）")
        have = set(ev.get("fields") or [])
        miss = [f for f in dict.fromkeys(list(row["where"]) + SLOT.findall(row["ask"]) + SLOT.findall(row["plain"])) if f not in have]
        if miss:
            out.append(f"{row['code']} 的紀錄沒有 {'、'.join(miss)} 這個欄位（有：{'、'.join(ev.get('fields') or []) or '沒有欄位'}）")
    if not row["ask"]:
        out.append("沒有預設問題")
    elif not row["ask"].endswith(("？", "?")):
        out.append("預設問題要是問句（「？」結尾）")
    return out


def _press(text, code, events):
    """「壓住」那一格（寫法同手冊的適用：`代碼 欄位=值；代碼`）→ ([{code, where}], [寫錯的地方])：代碼要在事件字典、不能寫這一列自己的代碼、
    條件的欄位要是那種事件有的。空的是不壓住別的。"""
    if not text.strip():
        return [], []
    try:
        got = playbook._applies(text, "「壓住」那一格", "寫的")
    except ValueError as e:
        return [], [str(e)]
    bad = []
    for p in got:
        ev = events.get(p["code"])
        if p["code"] == code:
            bad.append(f"「壓住」寫了這一列自己的代碼 {code}")
        elif events and ev is None:
            bad.append(f"「壓住」的 {p['code']} 事件字典沒有")
        elif ev is not None and [f for f in p["where"] if f not in (ev.get("fields") or [])]:
            bad.append(f"「壓住」的 {p['code']} 的紀錄沒有 {'、'.join(f for f in p['where'] if f not in (ev.get('fields') or []))} 這個欄位")
    return got, bad


def load(folder):
    """領域的資料夾 → {file, head（表頭）, used（程式讀的是第幾欄，從 0 起算）, rows, problems（整張的與每一列的，「第 N 列：…」）, unselected}；這個領域沒有這張表回 None。
    rows 的每一列：{n（Excel 的第幾列）, cells（照表頭的每一格）, on, category, code, cond, where, plain, ask, need, press（[{code, where}]）, problems（這一列寫錯的地方）}。
    讀不了（壞的、沒有那一張、少了一定要有的欄）rows 是空的、problems 寫原因。"""
    path = os.path.join(folder, PUSHED_NAME)
    if not os.path.isfile(path):
        return None
    out = {"file": path, "head": [], "used": [], "rows": [], "problems": [], "unselected": []}
    try:
        sheet = xlsx.read(path).get(PUSHED_SHEET)
    except (OSError, ValueError) as e:
        out["problems"].append(f"讀不到 {PUSHED_NAME}：{e}")
        return out
    if sheet is None:
        out["problems"].append(f"{PUSHED_NAME} 沒有〈{PUSHED_SHEET}〉這一張")
        return out
    head = [h.strip() for h in (sheet[0] if sheet else [])]
    col = {key: next((i for i, h in enumerate(head) if h.startswith(start)), None) for key, start, _ in COLUMNS}
    lack = [start for key, start, must in COLUMNS if must and col[key] is None]
    if lack:
        out["problems"].append(f"〈{PUSHED_SHEET}〉第 1 列（表頭）少了「{'」「'.join(lack)}」")
        return out
    events, bad = dictionary(folder)
    if bad:
        out["problems"].append(bad + "：代碼與欄位沒有核對")
    out["head"], out["used"], seen = head, sorted(i for i in col.values() if i is not None), {}
    for n, raw in enumerate(sheet[1:], start=2):
        cells = [str(c).strip() for c in raw][:len(head)]
        cells += [""] * (len(head) - len(cells))
        if not any(cells):
            continue
        get = {key: cells[i] if i is not None else "" for key, i in col.items()}
        row = {"n": n, "cells": cells, "on_cell": get["on"], "on": get["on"] == YES, "category": get["category"], "code": get["code"],
               "cond": get["cond"], "plain": get["plain"], "ask": get["ask"], "need": get["need"]}
        row["where"], wrong = _where(row["cond"])
        row["press"], bad_press = _press(get["press"], row["code"], events)
        problems = ([wrong] if wrong else []) + _check(row, events.get(row["code"]), bool(events)) + bad_press
        key = (row["code"], tuple(sorted((k, tuple(sorted(v))) for k, v in row["where"].items())))
        if not wrong and key in seen:                   # 條件看不懂的不比（看起來會像沒寫條件，指錯地方）
            problems.append(f"跟第 {seen[key]} 列是同一個代碼與條件")
        if not wrong:
            seen.setdefault(key, n)
        row["problems"] = problems
        out["problems"] += [f"第 {n} 列：{p}" for p in problems]
        out["rows"].append({k: v for k, v in row.items() if k != "on_cell"})
    listed = {r["code"] for r in out["rows"]}
    out["unselected"] = [{"code": c, "level": e.get("level", ""), "part": e.get("part", ""), "meaning": e.get("meaning", "")}
                         for c, e in sorted(events.items()) if c not in listed and e.get("in_use") and any(lv in str(e.get("level", "")) for lv in LEVELS)]
    return out


def match(table, code, fields):
    """一筆事件（代碼、{欄位: 值}）→ 表裡對到的那一列（寫錯的不算；條件寫得越多越先比）；沒對到回 None。啟用是否也回（否的是「不另外問」，由呼叫的一方看）。"""
    rows = [r for r in (table or {}).get("rows", []) if r["code"] == code and not r["problems"]]
    return next((r for r in sorted(rows, key=lambda r: -len(r["where"])) if all(_hit(fields.get(k), v) for k, v in r["where"].items())), None)


def tables(base):
    """技能書（skills_system/）→ [(領域, load 的結果)]：每個放了這張表的領域資料夾，照名稱排。"""
    return [(os.path.basename(os.path.dirname(p)), load(os.path.dirname(p))) for p in sorted(glob.glob(os.path.join(base, "*", PUSHED_NAME)))]
