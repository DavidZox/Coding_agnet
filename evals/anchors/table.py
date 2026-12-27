"""錨點：手冊的每一節都有固定的題目守著（框架討論紀錄〈錨點〉）——改了手冊、提示或程式之後重跑同一份，掉了哪一題就知道改壞了哪一節。

題目在 evals/anchors/<領域>.md（人改得動的表，寫法寫在那一份的開頭）；一節一張表，編號接在手冊那一節的編號後面、不再改。這裡是通用的：讀表、換成判分的條件
（worker.evaluate 的 expect）、看缺什麼、挑對節了沒，沒有任何一個領域的東西；那時候的狀況（假的世界）由 evals/chat/scenarios.py 準備。
agent_core 用到時才讀（第一關的評測先把路徑換成複本才讀它）。

    python3 evals/anchors/table.py          # 每一節有幾題、哪一種還沒有、哪幾題還在練、寫錯的地方（不叫 AI）
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)

COLUMNS = ["編號", "種類", "怎麼說", "那時候", "一定要說到", "不能說", "對到", "備註"]
KINDS = ("平常", "名字說錯", "連不到", "不該照這一節")          # 手冊的每一節，每一種至少一題
USUAL, WRONG, DOWN, ALIKE = KINDS
PHRASES = "說法"                                                # 這一節不是題目：一行一個「- 名稱：寫法」，表裡用〔名稱〕
DOING, KEPT_OUT = "在練", "保留"                                # 備註的記號：還沒穩的（「e4b 在練」是只有那個模型）；手冊與提示沒用過的說法（不照它改字）
NOWHERE, MAIN = "無", "主 session"                              # 對到：手冊沒有；不用交給領域、主 session 自己就答得出來的
_TOKEN = re.compile(r"[0-9]+|[A-Za-z_]+|\s+|.")


def plain(text):
    """直接寫的字 → 找它的寫法（正規表示式）：中文、英文、數字之間有沒有空白都算；頭尾是數字的，前後不能再接別的數字（15 不算寫到 150，21:41 算寫到 21:41:25）。"""
    parts = [re.escape(t) for t in _TOKEN.findall(text) if t.strip()]
    kind = [t[0].isascii() and (t[0].isdigit() and "0" or t[0].isalpha() and "a") or "中" for t in _TOKEN.findall(text) if t.strip()]
    body = "".join(p + ("" if k + 1 == len(parts) or kind[k] == kind[k + 1] == "中" else r"\s*") for k, p in enumerate(parts))
    return ("(?<![0-9])" if text[:1].isdigit() else "") + body + ("(?![0-9])" if text[-1:].isdigit() else "")


def _split(cell, sep):
    return [x.strip() for x in cell.split(sep) if x.strip()]


def domains():
    """有題目的領域（evals/anchors/ 的檔名）→ {領域: 檔案}。"""
    return {os.path.splitext(os.path.basename(p))[0]: p for p in sorted(glob.glob(os.path.join(HERE, "*.md")))}


def read(domain):
    with open(domains()[domain], encoding="utf-8") as f:
        return f.read()


def phrases(text):
    """題目的〈說法〉那一節「- 名稱：寫法」→ ({名稱: 寫法（正規表示式）}, [寫錯的])。"""
    out, bad, on, lines = {}, [], False, []
    for ln in text.split("\n"):
        if ln.startswith("#"):
            on = ln == f"## {PHRASES}"
        elif on and ln.startswith("- "):
            lines.append(ln)
    for ln in lines:
        name, sep, pattern = ln[2:].partition("：")
        try:
            re.compile(pattern)
        except re.error as e:
            bad.append(f"〈{PHRASES}〉「{name}」的寫法不對：{e}")
        if not (sep and name.strip() and pattern.strip()) or name.strip() in out:
            bad.append(f"〈{PHRASES}〉「{ln}」看不懂，或名稱重複（寫 - 名稱：寫法）")
        else:
            out[name.strip()] = pattern.strip()
    return out, bad


def _said(cell, known, used, bad):
    """「一定要說到」「不能說」的一格 → ([[寫法…]…], {技能: [字…]}, [技能…], [[[技能, 字]…]…])：；隔開的每一件一組，或 隔開的是同一件的幾種說法；〔名稱〕是〈說法〉的那一種，
    「做 技能 字」是真的用了那個技能（給它的參數有那個字），「回 技能 字」是那個技能程式回的第一行有那個字（設了什麼、答了什麼；第一百零一次）。"""
    groups, did, any_of, heads = [], {}, [], []
    for part in _split(cell, "；"):
        words, acts, says = [], [], []
        for one in _split(part, " 或 "):
            if one.startswith("〔") and one.endswith("〕"):
                used.add(one[1:-1])
                words += [known[one[1:-1]]] if one[1:-1] in known else []
                bad += [] if one[1:-1] in known else [f"沒有〔{one[1:-1]}〕這一種說法"]
            elif one.startswith("做 "):
                acts.append(one[2:].split(None, 1))
            elif one.startswith("回 "):
                says.append(one[2:].split(None, 1))
            else:
                words.append(plain(one))
        if sum(map(bool, (acts, words, says))) > 1:
            bad.append(f"「{part}」：「做」「回」跟要說的字不能寫在同一件")
        elif says and not all(len(s) == 2 for s in says):
            bad.append(f"「{part}」：「回」要寫「回 技能 字」")
        elif says:
            heads.append([list(s) for s in says])
        elif len(acts) == 1 and len(acts[0]) == 2:
            did[acts[0][0]] = [acts[0][1]]
        elif acts:
            any_of += [a[0] for a in acts]
        elif words:
            groups.append(words)
    return groups, did, any_of, heads


def _want(cell, own, asks, domains, bad):
    """「對到」→ ([[手冊的節的編號…]…]（任一組都算對；[] 是手冊沒有）, [要用到的別的領域], 主 session 自己答也算對)。空的是這一節。"""
    ids, want, others, main = {a["no"] for a in asks}, [], [], False
    for one in _split(cell, " 或 ") or [own or NOWHERE]:
        names = [] if one == NOWHERE else _split(one, "＋")
        if one == MAIN:
            main = True
            continue
        others += [n for n in names if n in domains]
        bad += [f"對到「{n}」不是手冊的節，也不是領域" for n in names if n not in ids and n not in domains]
        want.append([n for n in names if n in ids])
    return want, list(dict.fromkeys(others)), main


def load(text, path, asks, whens=("",), domains=(), background=(), changing=()):
    """題目的原文 → ([{id, section, kind, said, before, when, expect, want, domains, marks, note}], [寫錯的地方])。asks：這個領域的手冊（handbook.load 的節，no 是編號）；
    whens：準備了哪幾種「那時候」；domains：別的領域的資料夾名；background、changing：在背景跑的、會改變系統的技能（只是問的，做了就算錯）。

    判分的條件（worker.evaluate）：一定要說到＝reply_each、不能說＝reply_not、「做 技能 字」＝skill_args（好幾個技能都行的是 tools_any）、「回 技能 字」＝skill_head、對到別的領域＝domains_all；
    只是問的：不能追、不能設提醒，要真的查過（接著問的、主 session 自己答得出來的、名字說錯的、連不到的不要求）；手冊寫做不到的：不能真的去做；照抄問題一律不算。"""
    from agent_core.domain_session import handbook
    from agent_core.common import knowledge
    cases, used = [], set()
    whole = knowledge.sections(text, ())[1]
    known, problems = phrases(text)
    names = {a["no"]: f"{a['no']} {a['name']}" for a in asks}
    problems += [f"手冊的〈{a['name']}〉沒有寫編號，或跟別的一節一樣" for a in asks if not a["no"] or sum(b["no"] == a["no"] for b in asks) > 1]
    for s in whole:
        if s["name"] == PHRASES:
            continue
        no, _, title = s["name"].partition(" ")
        ask = next((a for a in asks if a["no"] == no), None)
        where = f"{path}〈{s['name']}〉"
        if not ask and title != handbook.NONE:
            problems.append(f"{where}：手冊沒有這一節（標題寫「編號 名稱」，手冊沒有的那一節名稱寫「{handbook.NONE}」）")
            continue
        if ask and names[no] != s["name"]:
            problems.append(f"{where}：手冊的這一節現在叫「{names[no]}」")
        rows = s["rows"]
        if rows[:1] != [COLUMNS] or not rows[1:2] or set("".join(rows[1])) - set("-: "):
            problems.append(f"{where}：表的欄要是 {'｜'.join(COLUMNS)}")
            continue
        for row in rows[2:]:
            row = row + [""] * (len(COLUMNS) - len(row))
            ident, kind, says, when, must, never, to, note = row[:len(COLUMNS)]
            bad, turns = [], _split(says, " → ")
            if len(row) != len(COLUMNS):
                bad.append(f"多了 {len(row) - len(COLUMNS)} 格")
            if not re.fullmatch(re.escape(no) + r"-\d\d", ident) or ident in {c["id"] for c in cases}:
                bad.append(f"編號要是 {no}-兩位數、不能重複")
            if kind not in KINDS:
                bad.append(f"種類「{kind}」不對（{'、'.join(KINDS)}）")
            if when not in whens:
                bad.append(f"那時候「{when}」沒有準備（{'、'.join(w for w in whens if w)}）")
            if len(turns) not in (1, 2):
                bad.append("怎麼說：寫一句，或「先問的 → 接著問的」")
            each, did, any_of, heads = _said(must, known, used, bad)
            never_say, no_did, no_any, no_heads = _said(never, known, used, bad)
            if no_did or no_any or no_heads:
                bad.append("不能說：只能寫字（做了什麼、回了什麼不能寫在這裡）")
            want, others, main = _want(to, no if ask else "", asks, domains, bad)
            if not (each or did or any_of or heads or others):
                bad.append("沒有寫一定要說到什麼")
            before, said = ([""] + turns)[-2:]
            if (said, before, when) in {(c["said"], c["before"], c["when"]) for c in cases}:
                bad.append("跟前面的一題一樣")
            problems += [f"{where} {ident}：{b}" for b in bad]
            if bad:
                continue
            expect = {**({"reply_each": each} if each else {}), **({"reply_not": [w for g in never_say for w in g]} if never_say else {}),
                      **({"skill_args": did} if did else {}), **({"tools_any": any_of} if any_of else {}), **({"skill_head": heads} if heads else {}),
                      **({"domains_all": others} if others else {}), "not_echo": True}
            own = ask if not to or no in [x for w in want for x in w] else None
            if own and own["cannot"]:
                expect["tools_none"] = [*background, *changing]
            elif not (did or any_of or heads or own and own["do"] and all(skill in background for skill, _ in own["do"])):        # 只是問的（請它做的那幾節照手冊做，不算多做）
                expect.update(tools_none=list(background), **({"looked_up": True} if not (before or main) and kind in (USUAL, ALIKE) else {}))
            cases.append({"id": ident, "section": no if ask else "", "title": s["name"], "kind": kind, "said": said, "before": before, "when": when, "expect": expect, "want": want,
                          "domains": others, "marks": [m for m in _split(note, "；") if m == KEPT_OUT or m.split(" ")[-1] == DOING], "note": note})
    problems += [f"{path}〈{PHRASES}〉：〔{n}〕沒有題目用到" for n in known if n not in used]
    problems += [f"{path}：手冊的〈{names[a['no']]}〉還沒有題目" for a in asks if a["no"] not in {c["section"] for c in cases}]
    problems += [f"{path}〈{names[a['no']]}〉：還沒有「{k}」的題目" for a in asks for k in KINDS
                 if a["no"] in {c["section"] for c in cases} and k not in {c["kind"] for c in cases if c["section"] == a["no"]}]
    return cases, problems


def doing(case, model=""):
    """這一題還在練嗎（model：只有那個模型還在練的，寫「<模型的標記> 在練」：gemma4:e4b 是「e4b 在練」）。"""
    return any(m in (DOING, f"{model.rsplit(':', 1)[-1]} {DOING}") for m in case["marks"])


def picked(case, book, asks):
    """這一題 AI 挑的手冊的節對不對（book：evals/domain_calls.book）→ True／False；沒有翻手冊（沒交給這個領域）是 None。做法寫「自己查」的那一節沒有照著做的步驟，記在沒照手冊做的原因裡。"""
    if not book:
        return None
    got = {a["no"] for a in asks if a["name"] in book["asks"] or a["open"] and f"〈{a['name']}〉" in book["none"]}
    return any(got == set(w) for w in case["want"])


def summary(cases, asks):
    """每一節有幾題（照種類）、幾題還在練（有一個模型還在練就算）→ 一張表（給人看）。"""
    lines = ["| 手冊的節 | " + " | ".join(KINDS) + f" | {DOING} |", "|---" * (len(KINDS) + 2) + "|"]
    for title in dict.fromkeys(c["title"] for c in cases):
        mine = [c for c in cases if c["title"] == title]
        lines.append(f"| {title} | " + " | ".join(str(sum(c["kind"] == k for c in mine)) for k in KINDS) + f" | {sum(any(m != KEPT_OUT for m in c['marks']) for c in mine)} |")
    lines.append(f"| **合計 {len(cases)} 題** | " + " | ".join(str(sum(c["kind"] == k for c in cases)) for k in KINDS) + f" | {sum(any(m != KEPT_OUT for m in c['marks']) for c in cases)} |")
    return "\n".join(lines)


def main():
    from evals.chat import scenarios
    for domain, got in scenarios.anchors().items():
        print(f"# {domain}\n\n{summary(got['cases'], got['asks'])}\n")
        print("\n".join(f"- 寫錯、還沒有的：{p}" for p in got["problems"]) or "寫法都對，每一節四種都有。")


if __name__ == "__main__":
    main()
