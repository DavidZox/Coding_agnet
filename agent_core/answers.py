"""依報告回答的核對（agent_core/orchestrator.py）與領域 session 回報的核對（agent_core/domain_session.py）共用的部分：
出處的寫法（檔案:行號、#編號）、照收據從檔案讀那幾行、answers 每一項的核對（answer_problems；要建議的項目別的項目查到了就不收「查不到」）、
報告的編號與數字回答裡有沒有漏（dropped，主對話用）、相近的寫法、顯示用的出處；主 session 直接回答時使用者列的編號項目（numbered_items）
與回覆漏了哪幾項（unanswered）。
兩邊只差「出處要在哪裡」：主對話的出處在這一回合的報告與自己執行過的工具結果，領域 session 的出處在它自己執行過的工具結果（cited 由呼叫的一方給）。"""
import difflib
import json
import os
import re
from datetime import datetime

from skills_system.scripts import _results_common

from . import prompt_files
from .extract import _NUM, _REF_TEXT, _drop_ordinals, _has_name, _num_values, missing_tokens

REF = re.compile(r"[\w./-]*\w\.[A-Za-z][A-Za-z0-9]*:\d+")      # 出處：檔案:行號（副檔名是字母開頭，時間、IP 不算）
_ARCHIVE_ID = re.compile(r"(?<![\w#])#\d+(?!\d)")                  # 存檔的編號（#12）：寫在回答的文字裡的交回（框架討論紀錄第 27 輪的 R2）
CITE = re.compile(r"(" + REF.pattern + r")(?:\s*[-~～]\s*(\d+))?")    # 出處：檔案:行號，可以是一段（a.py:31-35）
ID = re.compile(r"#(\d+)")
# 出處寫成存檔的編號加行號（#2: 595、#2:595、#2 第 595 行、#2 行 595、#2:行 595；幾個行號：#2: 575, 595、#2:575, #2:595、#2:行 3, 行 6；一段：#2: 10-12）
# 或只寫行號（4521）：e4b 常這樣寫，照存檔的收據對到檔案的那一行（archive_lines，框架討論紀錄第 60 輪；行號是檔案的或存檔原文的，第 60 輪（續））
_LINE_SEP = r"\s*(?:[:：]\s*[第行]?|[第行])\s*"
_LINE_NUM = r"\d+(?:\s*[-~～–]\s*\d+)?(?:\s*行)?"
_ARCHIVE_LINES = re.compile(r"#(?P<rid>\d+)" + _LINE_SEP + r"(?P<nums>" + _LINE_NUM + r"(?:\s*[,，、]\s*(?:#(?P=rid)" + _LINE_SEP + r"|[第行]\s*)?"
                            + _LINE_NUM + r")*)")
# 出處寫成存檔的編號加那一行的內容（#1: 暫停派遣中、#6: 41：種類 WORKSTATION｜停著 amr_07…）：查 API 拿到的結果沒有行號，AI 常照抄那一行
# （規劃書 4.3 第 1 步；archive_lines 照內容找那一份裡唯一的一行）
_ARCHIVE_TEXT = re.compile(r"#(?P<rid>\d+)\s*[:：]\s*(?P<text>\S.*)", re.S)
_ELLIPSIS = re.compile(r"…+|\.{3,}|⋯+")
_SHOWN_NUM = re.compile(r"^[ >]\s*(\d+)→")      # 看另一份存檔的結果每一行前面的「k→」（_results_common.numbered）
# 程式換好的出處：沒有檔案的結果（查 API 拿到的、看另一份存檔的）裡的一行＝存檔 #N 原文（_results_common.read_body）的第 k 行，第一行是 [PASS] 那一行
# （archive_lines 換成這種寫法、result_row 讀；寫明「原文第 k 行」，數法只有一種，AI 照抄也不會讀錯）
ROW = re.compile(r"#(\d+) 原文第 (\d+) 行")
_BARE_LINES = re.compile(r"\d+(?:\s*[,，、]\s*\d+)*")
_LINE_SPANS = re.compile(r"(\d+)(?:\s*[-~～–]\s*(\d+))?")
# 回答的內文寫的 檔案:行號（待辦 4l ①）：只認英數字的路徑（CITE 的 \w 連中文也算，「定義在pkg/a.py:3」會整串當成路徑）
_TEXT_CITE = re.compile(r"(?<![A-Za-z0-9_./-])([A-Za-z0-9_./-]*[A-Za-z0-9_]\.[A-Za-z][A-Za-z0-9]*:\d+)(?:\s*[-~～]\s*(\d+))?")
_WORD = re.compile(r"[A-Za-z_][\w./-]*[\w]")
# 要建議的項目（框架討論紀錄第 2 節〈第 28 步：第四次量之後…（定案）〉）：項目的字寫著要建議或要怎麼處理。只寫「怎麼處理」不算——
# 也用來問程式的行為（收到某種輸入之後怎麼處理），要有「要／該」，或寫「建議」「怎麼辦」「對策」
ADVICE = re.compile(r"建議|[要該]怎麼處理|應該怎麼|怎麼辦|對策")
# 使用者這一則列的編號項目（「1. 原因 2. 處理建議」）：編號在行首或空白、標點後面，後面不接數字（0.37、22.100 不算）
_NUMBERED = re.compile(r"(?:^|(?<=[\s：:，,。；;（(]))(\d{1,2})[.．、](?!\d)[ \t]*")
# 編號（dropped）：英數字用 - 或 _ 接起來的一段，最後一段有數字（XX-F23-B04、WP_0815、amr_07）；路徑與檔名裡的不算（前面接 / .、後面接 .副檔名）
# log 行的秒數（ROS 2 的 [1795849921.630312398]）：AI 照已知的寫法寫成時:分:秒，核對兩種都認（with_clock，設計筆記 2.178）
_EPOCH = re.compile(r"(?<![\d.])1\d{9}\.\d{3,9}(?!\d)")
_SEEN_MIN = 16      # 收據沒記的行，原文出現在讀過的結果裡就算看過（設計筆記 2.178）：太短的行（「}」、「return x」）到處都有，不算
_KEPT_ID = re.compile(r"(?<![A-Za-z0-9_./-])[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)+(?![A-Za-z0-9_-]|\.[A-Za-z0-9])")


def why(key, /, **fields):
    """prompts/harness/domain.md 的一則：answers 沒有通過核對的原因（why_*）與交回修的寫法。"""
    return prompt_files.load("harness/domain.md", key, **fields)


def norm(text):
    return " ".join(str(text or "").split()).lower()


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def line_of(path, n, cache):
    """檔案的第 n 行（去掉前後空白）；讀不到或沒有這一行回 None。"""
    if path not in cache:
        text = read(path)
        cache[path] = text.split("\n") if text else None
    lines = cache[path]
    return lines[n - 1].strip() if lines and 1 <= n <= len(lines) else None


def rel(path, cwd):
    cwd = os.path.abspath(cwd or ".")
    return os.path.relpath(path, cwd) if path.startswith(cwd.rstrip("/") + "/") else path


def near(bad, evidence):
    """對不上的字在出處那幾段裡相近的寫法（拼錯一兩個字母的檔名、名稱）：交回修的時候附上，模型知道要改成什麼。"""
    words = sorted({x for w in _WORD.findall(evidence) for x in [w] + w.split("/") if x})   # 路徑也拆成每一段（回答常只寫檔名）
    out = []
    for w in bad:
        out += [x for x in difflib.get_close_matches(w, words, n=2, cutoff=0.8) if x != w and x not in out]
    return out[:4]


def ref_label(ref):
    """顯示用的出處：只留 檔案:行號（一段的寫成 a.py:31-35）、程式換好的「#N 原文第 k 行」或 #編號（模型常把報告的整行抄進 refs）；看不懂的照原樣。"""
    if ROW.fullmatch(str(ref).strip()):
        return str(ref).strip()
    m = CITE.search(ref)
    if m:
        return m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")
    m = ID.search(ref)
    return f"#{m.group(1)}" if m else ref


def sections(report):
    """報告切成節：開頭（問題、子目標、參數）與每一個 ## 到下一個 ##。"""
    out, cur = [], []
    for ln in report.split("\n"):
        if ln.startswith("## ") and cur:
            out.append("\n".join(cur))
            cur = []
        cur.append(ln)
    if cur:
        out.append("\n".join(cur))
    return out


def span(match):
    """CITE 的一筆 → (路徑, 第一行, 最後一行)：一段最多 20 行，寫反了或太長的當成只有第一行。"""
    path, line = match.group(1).rsplit(":", 1)
    first = int(line)
    last = int(match.group(2)) if match.group(2) and 0 <= int(match.group(2)) - first <= 20 else first
    return path, first, last


def rows_from_archives(archives, path, first, last, cwd):
    """這幾份存檔（工具結果的 .md）的收據裡有沒有 path:first～last（search_text 命中的行、view_file 看的那一段、code_ast_reader 的定義與
    呼叫）→ (那幾行（程式從檔案讀，寫成 檔案:行號：內容）, 那幾份存檔的原文)。路徑的結尾一樣就算。收據沒記的行（搜尋附的前後幾行、在結果裡
    再搜看到的），那一行的原文（至少 _SEEN_MIN 個字）出現在這幾份存檔裡也算看過（設計筆記 2.178）：檔案是收據裡路徑對得上的、或 cwd 底下的那一份。"""
    rows, texts, cache, seen, files = [], [], {}, set(), []
    for archive in archives:
        receipt = load_json(archive[:-3] + ".receipt.json")
        hits = []
        for it in (receipt or {}).get("items") or []:
            p = str(it.get("path") or "")
            if not (p == path or p.endswith("/" + path)):
                continue
            files.append(p)
            if isinstance(it.get("line"), int) and first <= it["line"] <= last:
                hits.append((p, it["line"]))
            elif isinstance(it.get("from"), int) and isinstance(it.get("to"), int):
                hits += [(p, n) for n in range(max(first, it["from"]), min(last, it["to"]) + 1)]
        for p, n in dict.fromkeys(hits):
            text = line_of(p, n, cache)
            if text is not None:
                rows.append(f"{rel(p, cwd)}:{n}：{text}")
                seen.add(n)
        if hits:
            texts.append(read(archive))
    own = os.path.join(os.path.abspath(cwd or "."), path)
    files = list(dict.fromkeys(files + ([own] if os.path.isfile(own) else [])))
    bodies = {}
    for n in range(first, last + 1):
        if n in seen:
            continue
        for p in files:
            text = line_of(p, n, cache)
            if not text or len(text) < _SEEN_MIN:
                continue
            where = [a for a in archives if text in bodies.setdefault(a, read(a))]
            if where:
                rows.append(f"{rel(p, cwd)}:{n}：{text}")
                texts += [bodies[a] for a in where if bodies[a] not in texts]
                break
    return rows, texts


def with_clock(text):
    """原文裡 log 行的秒數（1795849921.630312398）照已知的寫法換算成時:分:秒（15:12:01.630、15:12:01），也照原文的小數位數寫一次（15:12:01.630312398：
    AI 有時照原文把小數寫到 9 位，設計筆記 2.179），接在後面：推來的已知與手冊查到的行寫時:分:秒，AI 照那種寫法寫時間，核對都認（設計筆記 2.178）。
    換算跟 playbook.line_text 同一種（本機時區）。"""
    clocks = []
    for m in _EPOCH.finditer(text or ""):
        s = datetime.fromtimestamp(float(m.group())).strftime("%H:%M:%S.%f")[:-3]
        clocks += [s, s[:8], f"{s[:8]}.{m.group().split('.')[1]}"]
    return (text or "") + ("\n" + " ".join(dict.fromkeys(clocks)) if clocks else "")


def given_lines(lines):
    """程式給的、附 檔名:行號 的行（「檔名:行號　內容」：系統推來的事件的已知與附上的紀錄，檔名是工作目錄底下的寫法；回答引用的行
    ——DomainSession.cited_lines——也可能是沒有檔案的結果裡的「#N 原文第 k 行」）→ [(檔名:行號, 內容)]；其他的行（標題、說明）略過。"""
    out = []
    for ln in lines or []:
        head, sep, body = str(ln).partition("　")
        if sep and (REF.fullmatch(head) or ROW.fullmatch(head)):
            out.append((head, body))
    return out


def given_rows(given, path, first, last, cwd):
    """程式給的行（given_lines 的寫法）裡有沒有 path:first～last → (那幾行（檔案:行號：內容）, 那幾行的原文)：沒有用工具讀過也可以當出處
    （框架討論紀錄第 2 節〈第 28 步：第 4 步量完之後（定案）〉），核對照樣看那一行。路徑的結尾一樣就算（同 rows_from_archives）。"""
    rows, texts, root = [], [], os.path.abspath(cwd or ".")
    for head, body in given_lines(given):
        p, n = head.rsplit(":", 1)
        full = os.path.join(root, p)
        if (full == path or full.endswith("/" + path)) and first <= int(n) <= last:
            rows.append(f"{p}:{n}：{body}")
            texts.append(f"{head}　{body}")
    return rows, texts


def rows_with(archives, token, cwd, given=()):
    """這幾份存檔（[(#編號, 存檔的路徑)]）的收據裡、與程式給的行（given，given_lines 的寫法）裡寫著 token（整個字）的那幾行 → [檔案:行號]
    （cwd 底下的寫法，照存檔的順序、程式給的行在後，不重複）：照原文寫的事實沒有引用到寫著它的那一行時，交回附上（exact_facts）。"""
    out, cache = [], {}
    pat = re.compile(rf"(?<![\w.]){re.escape(token)}(?!\w)")
    for _, archive in archives:
        for it in (load_json(archive[:-3] + ".receipt.json") or {}).get("items") or []:
            p = str(it.get("path") or "")
            nums = [it["line"]] if isinstance(it.get("line"), int) else (
                list(range(it["from"], it["to"] + 1)) if isinstance(it.get("from"), int) and isinstance(it.get("to"), int) else [])
            for n in nums:
                text = line_of(p, n, cache)
                if text is not None and pat.search(text):
                    out.append(f"{rel(p, cwd)}:{n}")
    out += [head for head, body in given_lines(given) if pat.search(body)]
    return list(dict.fromkeys(out))


def line_owners(archives, n, cwd):
    """出處寫成 #N、N 卻不是存檔的編號時（框架討論紀錄第 31 輪：把原文的行號寫成出處 #488）：這幾份存檔（[(#編號, 存檔的路徑)]）的收據裡
    有某個檔案的第 N 行的（search_text 命中的行、view_file 看的那一段、定義與呼叫）→ [(#編號, 檔案（cwd 底下的寫法）)]。"""
    out = []
    for rid, archive in archives:
        for it in (load_json(archive[:-3] + ".receipt.json") or {}).get("items") or []:
            p = str(it.get("path") or "")
            if p and (it.get("line") == n or (isinstance(it.get("from"), int) and isinstance(it.get("to"), int) and it["from"] <= n <= it["to"])):
                if (rid, rel(p, cwd)) not in out:
                    out.append((rid, rel(p, cwd)))
    return out


def _shown(archive, cwd):
    """存檔原文（_results_common.read_body，摘要的「行 N」、result_view、result_grep 用的行號）每一行在檔案裡的位置：{存檔原文的行號:
    (檔案（cwd 底下的寫法）, 檔案的行號, 那一行的內容)}；照收據（_results_common.file_lines），沒有收據的回空的。"""
    receipt = load_json(archive[:-3] + ".receipt.json")
    if not isinstance(receipt, dict):
        return {}
    _, lines = _results_common.read_body(archive)
    base = str(receipt.get("cwd") or "")
    return {k: (rel(os.path.join(base, p), cwd), n, lines[k - 1].split("→", 1)[-1])
            for k, (p, n) in _results_common.file_lines(lines, receipt).items()}


def _fit(text, row, source):
    """回答的文字（text）跟一行原文（row）對得上的名稱與數字有幾個：missing_tokens 核對的那些字（拿空的原文核對時全部對不上），扣掉拿這一行
    核對時還是對不上的（跟「在出處的那幾段裡找不到」同一套；log 行的秒數也換算成時:分:秒，with_clock——回答照已知的寫法寫時間）。"""
    return len(missing_tokens(text, "", source)) - len(missing_tokens(text, with_clock(row), source))


def _numbers(spec):
    """行號的寫法（575, 595、10-12）→ 每一個行號：一段最多 20 行，寫反了或太長的當成只有第一行（同 span）。"""
    out = []
    for a, b in _LINE_SPANS.findall(spec):
        first = int(a)
        last = int(b) if b and 0 <= int(b) - first <= 20 else first
        out += range(first, last + 1)
    return out


def _has_files(archive):
    """存檔的收據記了檔案（讀檔案的工具記絕對路徑）→ 行號照檔案對（line_owners、_shown）。查 API 拿到的結果沒有收據、看另一份存檔的結果
    （result_view、result_grep）收據記的是存檔的編號：這兩種的行就是存檔原文的行（_result_lines、result_row）。"""
    r = load_json(archive[:-3] + ".receipt.json")
    if not isinstance(r, dict):
        return False
    paths = [it.get("path") for it in r.get("items") or [] if isinstance(it, dict)] + [r.get("path")]
    return any(str(p or "").startswith("/") for p in paths)


def _source_id(archive):
    """看另一份存檔的結果（收據的 items 記 id）只看了一份 → 那一份的編號（字串）；不是、或看了好幾份回 None。"""
    r = load_json(archive[:-3] + ".receipt.json")
    ids = {str(it["id"]) for it in (r.get("items") or []) if isinstance(it, dict) and it.get("id") is not None} if isinstance(r, dict) else set()
    return ids.pop() if len(ids) == 1 else None


def result_row(key, archives):
    """程式換好的出處「#N 原文第 k 行」（ROW，archive_lines 換的）→ cited 的 (種類, 對到的行, 那幾段的文字, 行號)：存檔 #N 原文的第 k 行
    （寫成「#N 原文第 k 行：內容」；那幾段是那一份存檔，同 rows_from_archives）。不是這種寫法、不是 archives（[(#編號, 存檔的路徑)]）裡的、
    沒有這一行回 None。"""
    m = ROW.fullmatch(str(key or "").strip())
    path = next((p for r, p in archives if str(r) == m.group(1)), None) if m else None
    if not path:
        return None
    lines, k = _results_common.read_body(path)[1], int(m.group(2))
    if not 1 <= k <= len(lines):
        return None
    return "line", [f"{m.group()}：{lines[k - 1].strip()}"], [read(path)], [k]


def _result_lines(rid, path, archives, nums, text, refs):
    """沒有檔案的存檔 #rid（查 API 拿到的、看另一份存檔的）的行號 nums → [#N 原文第 k 行]（規劃書 4.3 第 1 步）。結果沒有標行號，AI 自己數，
    數法有三種：存檔原文的第 k 行（第一行是 [PASS] 那一行）、第一行之後的第 k 行（從資料的第一筆數）、看另一份存檔的結果裡標「k→」的那一行
    （那一份原文的第 k 行，那一份要是 archives 裡的）。同一項回答引用這一份的行號（refs 裡寫 #rid 加行號的）一起照回答（text）的名稱與數字選：
    每一種數法把那幾行合起來，對得上的多的那一種（_fit；有一個行號超出範圍的那一種不算）；一樣多的不認（回 []，照舊當成整份 #N）。"""
    lines = _results_common.read_body(path)[1]
    every = list(nums)
    for r in refs or []:
        m = _ARCHIVE_LINES.fullmatch(str(r or "").strip())
        if m and m.group("rid") == rid:
            every += [n for n in _numbers(re.sub(r"#\d+", " ", m.group("nums"))) if n not in every]
    src = _source_id(path)
    src_path = next((p for r, p in archives if str(r) == src), None)
    src_lines = _results_common.read_body(src_path)[1] if src_path else []
    marked = {int(x.group(1)) for x in map(_SHOWN_NUM.match, lines) if x}
    ways = [(rid, 0, lines, range(1, len(lines) + 1)), (rid, 1, lines, range(1, len(lines) + 1))]
    if src_lines:
        ways.append((src, 0, src_lines, marked))
    scored = []
    for owner, shift, body, ok in ways:
        if all(n + shift in ok for n in every):
            rows = "\n".join(body[n + shift - 1] for n in every)
            scored.append((_fit(text, rows, "\n".join(body)), owner, shift))
    scored.sort(key=lambda s: -s[0])
    if not scored or (len(scored) > 1 and scored[0][0] == scored[1][0]):
        return []
    _, owner, shift = scored[0]
    return [f"#{owner} 原文第 {n + shift} 行" for n in nums]


def _content_lines(ref, archives, cwd):
    """出處寫成 #N: 那一行的內容（_ARCHIVE_TEXT；可以只抄一段，中間用 … 省略；前後的引號、空白不算）→ 存檔 #N 原文裡唯一寫著它的那一行：
    照收據對到檔案的寫成 檔案:行號（_shown），其他的寫成 #N 原文第 k 行；#N 不是 archives 裡的、沒有或不只一行寫著它的回 []（規劃書 4.3 第 1 步）。"""
    m = _ARCHIVE_TEXT.fullmatch(ref)
    path = next((p for r, p in archives if str(r) == m.group("rid")), None) if m else None
    if not path:
        return []
    parts = [norm(x) for x in _ELLIPSIS.split(m.group("text").strip(" 「」『』\"'`")) if norm(x)]
    hits = [k for k, ln in enumerate(_results_common.read_body(path)[1], 1) if parts and all(x in norm(ln) for x in parts)]
    if len(hits) != 1:
        return []
    at = _shown(path, cwd).get(hits[0])
    return [f"{at[0]}:{at[1]}" if at else f"#{m.group('rid')} 原文第 {hits[0]} 行"]


def archive_lines(ref, archives, cwd, text="", refs=()):
    """出處寫成 #N 加行號（_ARCHIVE_LINES）或只寫行號 → [檔案:行號]（框架討論紀錄第 60 輪）：照存檔的收據對到檔案，一段最多 20 行，寫反了或
    太長的當成只有第一行（同 span）。#N 要是 archives（[(#編號, 存檔的路徑)]）裡的，每個行號照兩種讀法各找一次（第 60 輪（續））——檔案的行號
    （line_owners：收據裡 search_text 命中的行、view_file 看的那一段、定義與呼叫，只對到一個檔案的才算）與存檔原文的行號（_shown：摘要寫的
    「行 N＝檔案:行號」、result_view、result_grep 用的那一套）：只有一種讀得通、或兩種是同一行 → 那一行；兩種是不同的行 → 回答（text）的名稱與
    數字在哪一行對得上的比較多就是哪一行（_fit），一樣多的不認。只寫行號的只照檔案的行號、看全部的存檔，這個數字是 archives 的 #編號時不算
    （「2」多半是要寫 #2）。#N 是沒有檔案的結果（查 API 拿到的、看另一份存檔的）→ 換成 #N 原文第 k 行（_result_lines：數法照同一項回答的
    refs 一起選）；寫成 #N: 那一行的內容的照內容找（_content_lines）。一個都對不到回空清單（照舊當成 #N，或寫法看不懂）。"""
    ref = str(ref or "").strip()
    m = _ARCHIVE_LINES.fullmatch(ref)
    if m:
        pool, spec = [(r, p) for r, p in archives if str(r) == m.group("rid")], re.sub(r"#\d+", " ", m.group("nums"))
    elif _BARE_LINES.fullmatch(ref) and not set(re.findall(r"\d+", ref)) & {str(r) for r, _ in archives}:
        pool, spec = list(archives), ref
    else:
        return _content_lines(ref, archives, cwd)
    if m and len(pool) == 1 and not _has_files(pool[0][1]):
        return _result_lines(m.group("rid"), pool[0][1], archives, _numbers(spec), text, refs)
    shown = _shown(pool[0][1], cwd) if m and len(pool) == 1 else {}
    source = "\n".join(read(p) for _, p in pool) if shown else ""
    out = []
    for n in _numbers(spec):
        paths = {p for _, p in line_owners(pool, n, cwd)}
        by_file = (paths.pop(), n) if len(paths) == 1 else None
        by_archive = shown[n][:2] if n in shown else None
        if by_file and by_archive and by_file != by_archive:
            rows = [next((v[2] for v in shown.values() if v[:2] == by_file), ""), shown[n][2]]     # 兩種讀法各是存檔裡的哪一行
            fits = [_fit(text, r, source) for r in rows]
            pick = by_file if fits[0] > fits[1] else by_archive if fits[1] > fits[0] else None
        else:
            pick = by_file or by_archive
        if pick:
            out.append(f"{pick[0]}:{pick[1]}")
    return list(dict.fromkeys(out))


def expand_refs(refs, archives, cwd, text=""):
    """出處的清單：#N 加行號、只寫行號、#N: 那一行的內容的換成對到的 檔案:行號或 #N 原文第 k 行（archive_lines，text 是這一項的回答、
    數法照整份 refs 一起選；報告與使用者看到的回答照它列出處、附原文），其他照原樣。"""
    out = []
    for r in refs or []:
        for x in archive_lines(r, archives, cwd, text, refs) or [r]:
            if x not in out:
                out.append(x)
    return out


def merged(results):
    """幾個 檔案:行號 各自的 cited 結果（種類, 對到的行, 那幾段的文字, 行號）併成一個：有一個對到就是 line。"""
    rows, texts, nums = [], [], []
    for _, r, t, n in results:
        rows += [x for x in r if x not in rows]
        texts += [x for x in t if x not in texts]
        nums += n
    return ("line" if any(k == "line" for k, _, _, _ in results) else "unknown"), rows, texts, nums


def doc_search(archive):
    """存檔是在一份文件裡搜尋的結果（search_text 的範圍是一個檔案、命中的行都在那個檔案、不是只列檔名）→ 那個檔案的路徑；不是回 None
    （出處只寫整份 #N 時問是哪一行，gaps 的 R8；框架討論紀錄第 60 輪）。只看收據，不看檔案在不在。"""
    r = load_json(archive[:-3] + ".receipt.json") or {}
    paths, items = r.get("paths") or [], r.get("items") or []
    if r.get("tool") != "search_text" or len(paths) != 1 or (r.get("options") or {}).get("files_only") or not items:
        return None
    return paths[0] if all(it.get("path") == paths[0] for it in items) else None


def _located(text, cited, evidence, lines, rows=None):
    """回答的內文寫的 檔案:行號 跟出處一樣照收據核對（cited）：對到的從內文拿掉（那幾段與行號加進 evidence、lines），不當成名稱在原文裡找——
    search_text 的原文每一行寫成「行號→」，沒有這種寫法，以前一定擋（待辦 4l ①）；對不到的留著，照舊當成名稱核對。→ 拿掉之後的內文。"""
    def one(m):
        kind, got, texts, nums = cited(m.group())
        if kind != "line":
            return m.group()
        evidence.extend(texts)
        lines.extend(nums)
        if rows is not None:
            rows.extend(got)
        return " "
    return _TEXT_CITE.sub(one, str(text or ""))


def dropped(reported, answer, allowed=""):
    """報告裡這一項的回答寫了、回答裡沒有的編號與數字（清單；框架討論紀錄第 6 輪的 B：主 session 照報告重寫回答時不能漏掉關鍵資訊）。
    編號＝_KEPT_ID 裡有字母的（只有數字的日期不算編號，裡面的數字照數字核對）；數字照 missing_tokens 的認法——10 以下的整數、行號、
    檔案:行號、清單的序號不算，寫法不同但數值一樣的算有（15.5＝15.50）。名稱不核對（寧可漏掉也不誤擋）；allowed（問題、項目、原話）裡
    本來就有的不核對。"""
    text = _drop_ordinals(_REF_TEXT.sub(" ", _TEXT_CITE.sub(" ", str(reported or ""))))
    said, ok = str(answer or "").lower(), str(allowed or "").lower()
    ids = [m.group() for m in _KEPT_ID.finditer(text) if re.search(r"[A-Za-z]", m.group()) and re.search(r"\d", re.split(r"[-_]", m.group())[-1])]
    lost = [x for x in dict.fromkeys(ids) if not _has_name(x.lower(), said) and not _has_name(x.lower(), ok)]
    rest = text
    for x in ids:                                   # 編號裡的數字不另外當成數字
        rest = rest.replace(x, " ")
    have, given = _num_values(answer), _num_values(allowed)
    for m in _NUM.finditer(rest):
        v = float(m.group())
        if not ((v.is_integer() and abs(v) < 10) or v in have or v in given):
            lost.append(m.group())
    return list(dict.fromkeys(lost))


def answer_problems(items, answers, cited, allowed, source, unknown=None, known=False, locate=None):
    """answers 每一項的核對（G4 的步驟 7）→ {項目編號: [沒過的原因]}；全部過了是空的。查不到要寫原因；要建議的項目（ADVICE）在別的項目
    查到了時不收查不到（why_advice）、問題附上了已知時也不收（known：系統推來的事件，程式整理的事實就是根據，why_advice_known；schema 只給 answered，
    文字開頭寫查不到的也交回），答到時不要求出處、
    名稱也不用在出處裡（建議是根據查到的事實提出的做法，事實的出處在別的項目；有寫出處的照樣核對寫法與在不在該在的地方）。
    items：要回答的項目；answers：parse 過的每一項 {item, status, text, refs}；cited(ref, text, refs) → (種類, 對到的行, 那幾段的文字, 行號)，
    text、refs 是這一項的回答與全部的出處（#N 加行號的讀法照它們選，archive_lines），種類是 line／id／unknown（不在該在的地方）／form（寫法看不懂）；allowed：本來就有的字（問題、項目、子目標），不核對；
    source：全部的原文（名稱的寫法看它）；unknown(ref)：出處不在該在的地方時的說法（領域 session 換成自己的，預設是 why_ref_unknown）。
    答到的 text 寫了存檔的 #編號（allowed 裡沒有的）也交回：#編號只寫在 refs（why_archive_id，框架討論紀錄第 27 輪的 R2）。
    照原文寫的事件代碼與「欄位=值」要在引用的那幾行本身（exact_facts，why_exact）；locate(那個字) → [寫著它的 檔案:行號]：只有一行時程式直接補進出處
    （answers 那一項的 refs 加上它、記在 program_refs；設計筆記 2.180），好幾行的交回時附上第一行。"""
    got = {a["item"]: a for a in answers or [] if 1 <= a["item"] <= len(items)}
    found = sorted(k for k, a in got.items() if a["status"] != "not_found")
    out = {}
    for k, item in enumerate(items, 1):
        a, bad_why = got.get(k), []
        if a is None:
            bad_why.append(why("why_missing"))
        elif a["status"] == "not_found":
            base = [j for j in found if j != k]
            if ADVICE.search(item) and base:     # 要建議的那一項：建議不是紀錄裡查得到的事實，別的項目查到了就根據它寫做法
                bad_why.append(why("why_advice", base="、".join(f"第 {j} 項" for j in base)))
            elif ADVICE.search(item) and known:  # 系統推來的事件：附上的已知就是根據（框架討論紀錄第 2 節〈第 28 步：調度系統先分好已知與要查的（定案）〉）
                bad_why.append(why("why_advice_known"))
            elif not a["text"]:                   # 查不到要寫理由
                bad_why.append(why("why_no_reason"))
        else:
            advice = bool(ADVICE.search(item))
            if not a["refs"] and not advice:
                bad_why.append(why("why_no_refs"))
            if advice and known and a["text"].lstrip().startswith("查不到"):    # schema 讓它只能 answered（schemas._answer 的 must），字還是寫查不到
                bad_why.append(why("why_advice_known"))
            ids = [x for x in dict.fromkeys(_ARCHIVE_ID.findall(a["text"]))
                   if not re.search(rf"(?<![\w#]){re.escape(x)}(?!\d)", allowed or "")]
            if ids:          # 存檔的 #編號只寫在 refs；e4b 把規格書的編號寫成「#2」（框架討論紀錄第 26 輪）
                bad_why.append(why("why_archive_id", ids="、".join(ids)))
            evidence, lines, rows, by_line = list(a["refs"]), [], [], True
            for ref in a["refs"]:
                kind, hit_rows, texts, nums = cited(ref, a["text"], a["refs"])
                rows += hit_rows
                by_line = by_line and kind == "line"
                if kind == "form":
                    bad_why.append(why("why_ref_form", ref=ref))
                elif kind == "unknown":
                    bad_why.append(unknown(ref) if unknown else why("why_ref_unknown", ref=ref))
                evidence += texts
                lines += nums
            said = _located(a["text"], cited, evidence, lines, rows)
            read = len(evidence) > len(a["refs"])          # 出處對到了原文（補出處之前算）
            if read and not advice and by_line and rows and locate:
                # 照原文寫的事實不在引用的那幾行、讀過的結果裡寫著它的只有一行：程式直接補進出處，不交回——AI 查到原因卻引用錯行，交回附了對的那一行
                # 也不照著改，這個方向就算查不到（設計筆記 2.177 的 kh1、2.180）。好幾行都寫著的看不出是哪一行，照舊交回；補上的那一行可能也寫著別的字，最多再看兩次
                added = []
                for _ in range(3):
                    new = list(dict.fromkeys(w[0] for t in exact_facts(said, "\n".join(rows), source, allowed) for w in [locate(t)]
                                             if len(w) == 1 and w[0] not in list(a["refs"]) + added))
                    took = []
                    for ref in new:
                        kind, hit_rows, texts, nums = cited(ref, a["text"], a["refs"])
                        if kind == "line":
                            rows += hit_rows
                            evidence += texts
                            lines += nums
                            took.append(ref)
                    if not took:
                        break
                    added += took
                if added:
                    a["refs"] = list(a["refs"]) + added
                    a["program_refs"] = list(a.get("program_refs") or []) + added
            if read and not advice:
                text = with_clock("\n".join(evidence))      # 秒數也換算成時:分:秒（設計筆記 2.178）
                bad = missing_tokens(said, text, source, allowed, refs=lines)
                if bad:
                    close = near(bad, text)
                    bad_why.append(why("why_tokens", tokens="、".join(bad)) + (why("why_near", near="、".join(close)) if close else ""))
                exact = [x for x in exact_facts(said, "\n".join(rows), source, allowed) if x not in bad] if by_line and rows else []
                if exact:       # 照原文寫的事實要在引用的那幾行本身（框架討論紀錄第 2 節〈第 28 步：第 3 步量完之後（定案）〉的 1）
                    at = [x for t in exact for x in (locate(t) if locate else [])[:1]]
                    bad_why.append(why("why_exact", tokens="、".join(exact)) + (why("why_exact_at", at="、".join(dict.fromkeys(at))) if at else ""))
        if bad_why:
            out[k] = bad_why
    return out


_PAIR = re.compile(r"(?<![\w.])\w+=[^\s，。、；：（）()「」【】\[\]{}<>\"'`,;]+")
_CODE = re.compile(r"(?<![\w.])[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+(?![\w])")


def exact_facts(text, rows, source, allowed=""):
    """回答照原文寫的事實——事件代碼（CAM_FRAME_LOST）與「欄位=值」（reason=cancelled）——讀過的結果（source）裡有、引用的那幾行本身（rows：
    程式從檔案讀的那幾行）與本來就有的字（allowed）裡都沒有的（清單）。missing_tokens 看的是含那一行的整份工具結果、只有字母的值不核對，結論對、
    行號指錯看不出來（設計筆記 2.172 的 y3、2.175 的 vh3）；讀過的結果裡沒有的不核對（可能是自己的說法）。"""
    def has(x, where, case=True):
        return bool(re.search(rf"(?<![\w.]){re.escape(x)}(?!\w)", where if case else where.lower()))
    out = []
    for m in list(_CODE.finditer(str(text or ""))) + list(_PAIR.finditer(str(text or ""))):
        x = m.group().rstrip(".:-")
        if has(x, source) and not has(x, rows) and not has(x, allowed):
            out.append(x)
    return list(dict.fromkeys(out))


def numbered_items(text):
    """使用者這一則列的編號項目（「1. 原因（附出處） 2. 處理建議」，同一行或分行；從 1 連號、至少 2 項；有好幾串時取最後一串）→
    [每一項的字]，沒有就 []。每一項到下一個編號為止，最後一項到句號、問號或換行為止。"""
    text = text or ""
    best, seq = [], []
    for m in _NUMBERED.finditer(text):
        n = int(m.group(1))
        if n == len(seq) + 1:
            seq.append(m)
        elif n == 1:
            best, seq = (seq if len(seq) >= 2 else best), [m]
    best = seq if len(seq) >= 2 else best
    out = []
    for i, m in enumerate(best):
        end = best[i + 1].start() if i + 1 < len(best) else len(text)
        out.append(re.split(r"[。？?！!\n]", text[m.end():end], maxsplit=1)[0].strip(" ，,；;"))
    return out


def unanswered(items, reply):
    """主 session 直接回答（沒有交辦）時，回覆漏了哪幾項 → [(編號, 項目)]。這一項的字（括號裡的說明不算）要在回答的位置才算答了：
    後面接冒號（「原因：」「**原因**：」「原因（附出處）：」）、在標題或條列開頭的一行（# 開頭、粗體開頭、- * • 開頭），或有一行（不縮排，
    可以是 markdown 的標題、粗體）用這個編號開頭、寫到這一項的一部分（連續兩個字）。句子中間提到（「我將…找出其原因並提供處理建議」）、
    縮排的編號（第 1 項裡列的 1. 2. 3.）不算（框架討論紀錄第 2 節〈第 28 步：第七次量之後（定案）〉）。"""
    reply = reply or ""
    titled = re.findall(r"(?m)^[ \t]*(?:#{1,6}[ \t]*|\*\*|[-*•][ \t]*)[^\n]*", reply)
    out = []
    for k, item in enumerate(items, 1):
        core = re.sub(r"（[^）]*）|\([^)]*\)", "", item).strip(" 。：:？?")
        if not core:
            continue
        labeled = re.search(re.escape(core) + r"(?:\*\*)?(?:（[^）\n]{0,12}）|\([^)\n]{0,12}\))?(?:\*\*)?[ \t]*[：:]", reply)
        heads = re.findall(rf"(?m)^(?:#{{1,6}}[ \t]*)?(?:\*\*)?{k}[.．、](?!\d)[^\n]*", reply)
        numbered = any(core[i:i + 2] in h for h in heads for i in range(max(1, len(core) - 1)))
        if not (labeled or numbered or any(core in h for h in titled)):
            out.append((k, item))
    return out
