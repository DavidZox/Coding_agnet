"""回報裡還沒查清楚的地方 → 具體的問句（框架討論紀錄第 55 輪的（Q1a）；第 3 節第 9 步、使用者的「反問」）。

領域 session 第一次回報時（domain_session._report_state），程式從回報找出還沒查清楚的地方，寫成問句交回一次。重播量過（框架討論紀錄
第 4 節〈（Q1）程式寫的問句：量過〉）：籠統的「每一項都查清楚了嗎」幾乎沒用（查到線索上 26b 5／24、e4b 5／45），照線索寫的具體問句會讓
模型接著查（程式寫的 26b 18／24、e4b 28／45）。都只看寫法，不放評測的名稱（給模型的字在 prompts/domain/session.md 的 gap_*）：
- R1 回答用到常數名稱（大寫加底線）、工具的結果裡它出現在程式檔的那一行（_in_code：收據記的程式檔那一行、程式檔的「## <檔案>」底下，或那一行開頭
  就是程式檔的 路徑:行號；只是提到程式檔的行不算——規格書的狀態名稱、存檔開頭的資料）、項目與使用者的原始問題裡沒有、回答沒寫值 → 問值與定義在哪；
- R2 回答用到屬性鏈 a.b.c（第一段小寫、不是檔名）→ 問 a.b 是在哪裡建立、從哪裡讀進來的；
- R3 回答自己寫了查不到的那一段 → 那一段寫成問句（附那一段裡像程式名稱的字）；
- R5 項目（使用者的原話）提到、做過的步驟與回答都沒用過的程式名稱 → 問那個名稱；
- R6 回答引用的那一行（檔案:行號；「第 N 行」「(行 N)」接在前面最近提到的檔案）由程式從檔案讀：說明用的註解看下一行（引用常常差一行），
  註解掉的寫法問實際用的設定在哪，標頭檔的宣告問實作在哪，宣告參數帶預設值問執行時有沒有被設定成別的值，那一行的屬性鏈與常數照 R2、R1——
  後面接著「(」的屬性鏈（呼叫）不問：那一行多半是函式被呼叫的地方，問物件從哪裡來是問偏了（第 55 輪的評測：答對的題目也被問、照著查到用完步數）；
- R7 回答引用的那一行（Python）把所在函式的參數存進屬性（`self.x = <用到參數的式子>`）：值是建立（`__init__`）或呼叫那個函式的人傳進來的 → 問是哪裡建立／呼叫、
  傳進來的參數是怎麼來的（那一行在哪個函式、函式有哪些參數照 AST 認；第 56 輪：往上追兩層的題目，第一次交回之後的回報停在「是傳進來的」）；
- R8 回答的出處只寫了整份 #N、#N 是在一份文件裡搜尋的結果（領域 session 照收據算好傳進來）→ 問是 #N 裡哪一行（寫成 #N: 行號），使用者會看到那一行的
  原文（第 60 輪：規格書表格那一列的開頭就是編號；只寫 #N 的不附）。
同樣的問句只問一次。每一句記著是從第幾項來的（R1、R2、R3、R6 是那一項的回答，R5 是那一項的原話）：交回的說明照項目分組（message；第 55 輪的
評測：兩個模型都把沒分組的問句當成使用者新的追問，查到的也沒寫回那一項）。
"""
import ast
import os
import re

from skills_system.scripts._path_common import DEFAULT_EXCLUDES
from . import prompt_files

_CONST = re.compile(r"(?<![\w.])[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+(?![\w])")          # 常數名稱：大寫加底線
_HAS_VALUE = r"\s*(?:=|：|:|為|是)\s*[\"'`/\d-]"                                 # 名稱後面接著寫了值
_CHAIN = re.compile(r"(?<![\w.])([a-z_]\w*(?:\.[A-Za-z_]\w*){2,})")             # 屬性鏈 a.b.c
_FILE_EXT = re.compile(r"\.(py|cpp|cc|cxx|h|hpp|yaml|yml|launch|xml|md|json|txt|cfg|ini)$", re.I)   # 屬性鏈其實是檔名
_CODE_FILE = re.compile(r"[\w./-]+\.(?:py|cpp|cc|cxx|h|hpp)\b")
_CODE_HEAD = re.compile(r"##\s+" + _CODE_FILE.pattern)                         # search_text 一個檔案一節：「## <程式檔>」
_CODE_LEAD = re.compile(r"\s*(?:[>*-]\s*)?" + _CODE_FILE.pattern + r":\d+")       # 那一行開頭就是程式檔的位置（路徑:行號）
_GAP = re.compile(r"未找到|找不到|查不到|未被查到|未查到|沒有找到|未明確|無法確定|未能找到|沒查到|未指出|不明確|未能確定|無法找到")
_NAME = re.compile(r"[A-Za-z_][\w./-]*[A-Za-z0-9_]")
_REF = re.compile(r"(?P<path>(?:/?[\w.-]+/)*[\w.-]+\.(?:py|cpp|cc|cxx|h|hpp|launch|yaml|yml))(?::(?P<colon>\d+))?"
                  r"|第\s*(?P<n1>\d+)\s*行|[（(]\s*(?:行|Line|line)\s*(?P<n2>\d+)\s*[)）]|[（(]\s*(?P<n3>\d+)\s*行\s*[)）]|行\s*(?P<n4>\d+)")
_PARAM_DECL = re.compile(r"(declare_parameter(?:<[^>]*>)?|get_parameter_or|param<[^>]*>|\.param|get_param)\s*\(\s*[\"']([\w./-]+)[\"']\s*,")
_COMMENT = re.compile(r"^(/\*\*?|\*|//|#)")
_WALK_MAX = 5000            # 只寫檔名時在工作目錄找，最多看幾個項目（跟 _path_common.near_paths 一樣）


def _q(key, /, **fields):
    """prompts/domain/session.md 的一則。"""
    return prompt_files.load("domain/session.md", key, **fields)


def _code_like(name):
    return len(name) >= 3 and ("_" in name or "/" in name or "." in name or re.search(r"[a-z][A-Z]", name))


def _in_code(const, outputs, receipts=()):
    """工具的結果裡，這個常數出現在程式檔的那一行：收據記的程式檔那一行（code_ast_reader 的定義、呼叫、指定，收據的 items 有那一行的內容）；
    原文裡上面最近的「## <檔案>」是程式檔（search_text 一個檔案一節），或那一行開頭就是程式檔的 路徑:行號。只是提到程式檔的行不算（框架討論
    紀錄第 60 輪（續））：規格書表格的列最後附的程式位置（`<檔案>.py:12`）、存檔開頭的資料（command 那一行有腳本的檔名與搜尋的字）、
    「<檔案>.py 裡沒有「X」」——以前這幾種也算，使用者問題裡的狀態名稱被當成程式的常數問值。"""
    for r in receipts:
        for it in (r or {}).get("items") or []:
            if const in str(it.get("text") or "") and _CODE_FILE.search(str(it.get("path") or r.get("path") or "")):
                return True
    for text in outputs:
        header = ""
        for line in text.splitlines():
            if line.startswith("## "):
                header = line
            if const in line and (_CODE_HEAD.match(header) or _CODE_LEAD.match(line)):
                return True
    return False


def _unique(cwd, base):
    """工作目錄底下叫 base 的檔案只有一個 → 它（略過 build、install、log 這些目錄與 . 開頭的；最多看 _WALK_MAX 個項目）；沒有、好幾個或沒看完回 None。"""
    hits, seen = [], 0
    for dirpath, dirnames, filenames in os.walk(cwd):
        dirnames[:] = [d for d in dirnames if d not in DEFAULT_EXCLUDES and not d.startswith(".")]
        seen += len(dirnames) + len(filenames)
        if base in filenames:
            hits.append(os.path.join(dirpath, base))
        if len(hits) > 1 or seen > _WALK_MAX:
            return None
    return hits[0] if hits else None


def _resolve(cwd, path, found):
    """回答寫的路徑 → 檔案：照寫的（相對於工作目錄）；對不到的照路徑的結尾找（回答常寫成從別的目錄開始的路徑）；只寫檔名的在工作目錄
    找唯一的一個（found：這一次已經找過的檔名）。"""
    p = path if os.path.isabs(path) else os.path.join(cwd, path)
    if os.path.isfile(p):
        return p
    parts = [x for x in path.split("/") if x]
    for k in range(1, len(parts) - 1):
        p = os.path.join(cwd, *parts[k:])
        if os.path.isfile(p):
            return p
    base = parts[-1] if parts else path
    if base not in found:
        found[base] = _unique(cwd, base)
    return found[base]


def _source(cwd, path, found, files):
    """回答寫的路徑 → (檔案, 每一行)；讀不到的回 (None, [])。files：這一次已經讀過的檔案。"""
    p = _resolve(cwd, path, found)
    if p not in files:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                files[p] = f.read().splitlines()
        except (OSError, TypeError):
            files[p] = []
    return p, files[p]


def _injected(p, rows, n, trees):
    """（R7）Python 檔的第 n 行把所在函式的參數存進屬性（self.x = <用到參數的式子>）→ (函式的名稱或 __init__ 的類別, 參數, 是不是 __init__)；
    不是的回 None。trees：這一次已經解析過的檔案。"""
    if not (p and p.endswith(".py") and 1 <= n <= len(rows)):
        return None
    m = re.match(r"\s*self\.\w+\s*=\s*(.+)", rows[n - 1])
    if not m:
        return None
    if p not in trees:
        try:
            trees[p] = ast.parse("\n".join(rows))
        except (SyntaxError, ValueError):
            trees[p] = None
    best, owner = None, None
    for node in ast.walk(trees[p]) if trees[p] else []:
        if isinstance(node, ast.ClassDef):
            for f in node.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.lineno <= n <= (f.end_lineno or f.lineno):
                    best, owner = f, node.name
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno <= n <= (node.end_lineno or node.lineno):
            if best is None or node.lineno > best.lineno:
                best, owner = node, None
    if best is None:
        return None
    params = [a.arg for a in best.args.args + best.args.kwonlyargs if a.arg not in ("self", "cls")]
    used = [x for x in params if re.search(r"(?<![\w.])" + re.escape(x) + r"(?!\w)", m.group(1))]
    if not used:
        return None
    init = best.name == "__init__" and owner is not None
    return (owner if init else best.name), used[0], init


def _cites(text):
    """回答裡引用的 (檔案, 行號)：檔案:行號，或「第 N 行」「(行 N)」接在前面最近提到的檔案。"""
    out, cur = [], None
    for m in _REF.finditer(text):
        if m.group("path"):
            cur = m.group("path")
            if m.group("colon"):
                out.append((cur, int(m.group("colon"))))
        elif cur:
            out.append((cur, int(next(g for g in m.group("n1", "n2", "n3", "n4") if g))))
    return out


def questions(items, given, searched, outputs, cwd, whole=None, question="", receipts=()):
    """第一次回報 → [(規則, 第幾項, 問句)]。items：要回答的項目（使用者的原話）；given：回報的 answers（項目編號不在 items 裡的不看）；
    searched：做過的步驟的參數（文字）；outputs：這個 session 每一份結果的原文；cwd：工作目錄（引用的那一行從這裡讀）；whole：出處只寫了整份
    #N、#N 是在一份文件裡搜尋的結果的項目 {項目: (#編號, 文件的檔名)}（R8，領域 session 照收據算）；question：使用者的原始問題（裡面就有的
    常數名稱 R1 不問：項目常省略前文提過的名稱，例如「同一筆的又來呢？」）；receipts：這些結果的收據（R1 看收據記的程式檔那一行）。"""
    out, found, files, trees = [], {}, {}, {}
    said = " ".join(a.get("text") or "" for a in given)

    def add(rule, k, question):
        if question not in [q for _, _, q in out]:
            out.append((rule, k, question))

    def const_q(name, text, k, rule):
        if not re.search(re.escape(name) + _HAS_VALUE, text):
            add(rule, k, _q("gap_const", name=name))

    def chain_q(chain, k, rule):
        if not _FILE_EXT.search(chain):
            add(rule, k, _q("gap_chain", owner=chain.rsplit(".", 1)[0], chain=chain))

    for a in given:
        text, k = a.get("text") or "", a.get("item")
        if not (isinstance(k, int) and 1 <= k <= len(items)):
            continue
        item = items[k - 1]
        for c in _CONST.findall(text):
            if c not in item and c not in question and _in_code(c, outputs, receipts):
                const_q(c, text, k, "R1")
        for chain in _CHAIN.findall(text):
            chain_q(chain, k, "R2")
        for clause in re.split(r"[。；;\n]", text):
            if _GAP.search(clause):
                names = [n for n in _NAME.findall(clause) if _code_like(n) and n not in item]
                add("R3", k, _q("gap_admitted", clause=clause.strip()[:80], names="、".join(names[:3]) + " " if names else ""))
        for path, n in _cites(text):
            p, raw = _source(cwd, path, found, files)
            rows = [r.strip() for r in raw[n - 1:n + 2]] if 1 <= n <= len(raw) else []
            if not rows:
                continue
            hit = _injected(p, raw, n, trees)
            if hit:
                add("R7", k, _q("gap_injected_init" if hit[2] else "gap_injected_call", owner=hit[0], param=hit[1]))
            name, line = os.path.basename(path), rows[0]
            if _COMMENT.match(line):
                if re.search(r"[=;]", line):                # 註解掉的寫法
                    add("R6", k, _q("gap_commented", file=name, n=n))
                    continue
                line = next((r for r in rows[1:] if r and not _COMMENT.match(r)), "")    # 說明用的註解：看下一行（引用常常差一行）
            decl = re.findall(r"(\w+)\s*\(", line) if name.endswith((".h", ".hpp")) and "(" in line and "{" not in line else []
            if decl:
                add("R6", k, _q("gap_declared", name=decl[0], file=name, n=n))
                continue
            m = _PARAM_DECL.search(line)
            if m:
                add("R6", k, _q("gap_default", name=m.group(2), file=name, n=n))
            for m in _CHAIN.finditer(line):
                if not line[m.end():].lstrip().startswith("("):         # 呼叫的不問（模組說明的 R6）
                    chain_q(m.group(1), k, "R6")
            for c in _CONST.findall(line):
                const_q(c, said, k, "R6")
    for k, item in enumerate(items, 1):
        for n in _NAME.findall(item):
            if _code_like(n) and n.lower() not in searched.lower() and n.lower() not in said.lower():
                add("R5", k, _q("gap_unsearched", k=k, name=n))
    for k, (rid, name) in sorted((whole or {}).items()):
        if 1 <= k <= len(items):
            add("R8", k, _q("gap_line", rid=rid, file=name))
    return out


def message(items, found):
    """交回的說明（prompts/domain/session.md 的 gaps）：照項目分組，每一項列出原話與它的問句。found：questions 的結果。"""
    by_item = {}
    for _, k, q in found:
        by_item.setdefault(k, []).append(q)
    blocks = [_q("gap_item", k=k, item=items[k - 1], questions="\n".join(f"- {q}" for q in qs)) for k, qs in sorted(by_item.items())]
    return _q("gaps", items="\n".join(blocks))
