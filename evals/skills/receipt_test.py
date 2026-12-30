"""技能的收據（skills_system/scripts/_receipt_common.py）。第一版領域的技能（search_text、find_file、list_dir、view_file、
code_ast_reader、result_list、result_grep、result_view，與領域 session 用的 code_defs）：每一種出口都記收據（pass、empty、error 與錯誤的種類）；
數量跟給模型的文字一致；收據比文字完整（文字只列前幾筆，收據記全部）；給模型的文字有沒有寫收據都一模一樣。
全部 35 支：規格的 receipt 格式、寫收據的腳本都有規格寫（欄位跟腳本寫的一致在全部跑完時核對：receipts.spec_problems）；純函式 parse_args。

    python3 evals/skills/selftest.py receipt
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile

import receipts
from receipts import V1
from selftest import PROJECT, SCRIPTS, run_script

IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
RECEIPTS = tempfile.mkdtemp(prefix="skills_receipt_out_")   # 收據寫在被測的目錄外面（不然 search_text 會搜到收據本身）


def _tmp():
    d = tempfile.mkdtemp(prefix="skills_receipt_")
    os.makedirs(os.path.join(d, "_logs"), exist_ok=True)
    return d


def _w(d, rel, text):
    p = os.path.join(d, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w" if isinstance(text, str) else "wb") as f:
        f.write(text)
    return p


def run(skill, *args, d, **env):
    """執行腳本、讀收據 → (給模型的文字, 收據)。另外不寫收據再跑一次：給模型的文字要一模一樣。"""
    path = os.path.join(RECEIPTS, "receipt.json")
    if os.path.exists(path):
        os.remove(path)
    base = {"HARNESS_LOGS_DIR": os.path.join(d, "_logs"), "TARGET_CONTAINER": "", **env}
    _, out = run_script(V1[skill], *args, cwd=d, env={**base, "AGENT_RECEIPT_PATH": path})
    _, plain = run_script(V1[skill], *args, cwd=d, env={**base, "AGENT_RECEIPT_PATH": ""})
    assert out == plain, f"{skill} 寫收據時給模型的文字變了：\n{out[:300]}\n---\n{plain[:300]}"
    with open(path, encoding="utf-8") as f:
        r = json.load(f)
    assert r["tool"] == skill and r["version"] == 1 and r["status"] in ("pass", "empty", "error"), r
    assert (r["status"] == "error") == out.startswith("[ERROR]"), (r, out[:200])
    return out, r


def _error(skill, kind, *args, d, **env):
    out, r = run(skill, *args, d=d, **env)
    assert r["status"] == "error" and r["error_kind"] == kind, (skill, args, r, out[:200])
    return out


# ---------------------------------------------------------------- search_text
def t_search_text():
    """search_text：數量跟標頭一致；每個檔案的筆數與命中的行全部記（命中的檔案少時文字每份多列）；0 筆＝empty；參數、路徑錯＝args"""
    d = _tmp()
    _w(d, "a/x.py", "foo\nfoo bar\nbaz\nfoo\n")
    _w(d, "a/y.md", "nothing\nFOO here\n")
    _w(d, "b/z.py", "".join(f"foo {k}\n" for k in range(25)))
    _w(d, "build/skip.py", "foo\n")                      # 預設略過的目錄
    out, r = run("search_text", "foo", ".", d=d)
    m = re.search(r"共 (\d+) 筆命中，分布在 (\d+) 個檔案", out)
    assert m and r["status"] == "pass" and r["counts"] == {"hits": int(m.group(1)), "files": int(m.group(2))}, (out[:200], r["counts"])
    assert r["counts"] == {"hits": 29, "files": 3} and sum(r["per_file"].values()) == 29, r["per_file"]
    z = os.path.join(d, "b", "z.py")
    assert r["per_file"][z] == 25 and [i["line"] for i in r["items"] if i["path"] == z] == list(range(1, 26)), "收據要有全部 25 行"
    assert "只列前" not in out and not r["truncated"], ("三個檔案命中：每份分得到 66 筆，25 筆都列", out[:300])
    assert [i["line"] for i in r["items"] if i["path"].endswith("x.py")] == [1, 2, 4]
    assert "build" in r["excluded_dirs"] and r["pattern"] == "foo" and r["paths"] == [d]
    _, r = run("search_text", "foo", ".", "--include", "*.py", "-w", d=d)
    assert set(r["per_file"]) == {os.path.join(d, "a", "x.py"), z} and r["options"]["word"] and r["options"]["include"] == ["*.py"]
    out, r = run("search_text", "foo", ".", "--include", "*.md|*.py", d=d)
    assert r["options"]["include"] == ["*.md", "*.py"] and r["counts"] == {"hits": 29, "files": 3}, ("用 | 寫在一起的幾種檔名拆開搜", r["options"], r["counts"])
    assert "--include 一次一種寫法：「*.md|*.py」拆成 *.md、*.py" in out, out[-400:]
    _, r = run("search_text", "foo|bar", "a", "--rank", d=d)
    assert r["options"]["rank"] and [(i["line"], i["words"]) for i in r["items"] if i["path"].endswith("x.py")] == [(1, 1), (2, 2), (4, 1)], r["items"]
    _, r = run("search_text", "foo", "a", "--rank", d=d)
    assert all("words" not in i for i in r["items"]), "只有一個字：不記 words"
    _, r = run("search_text", "zzz_not_here", ".", d=d)
    assert r["status"] == "empty" and r["counts"] == {"hits": 0, "files": 0} and r["items"] == []
    _error("search_text", "args", "foo", "nope_dir", d=d)
    _error("search_text", "args", "foo", ".", "--bogus", d=d)
    _error("search_text", "args", d=d)


# ---------------------------------------------------------------- find_file
def t_search_spread():
    """search_text：每個檔案最多列幾筆照有命中的檔案數分、總數的上限不變——只有一個檔案命中就跟直接指定那個檔案一樣多，兩個檔案各一半，
    檔案多時照原本的每檔上限；標頭寫實際的每檔上限、「要看其他筆」寫實際的單一檔案上限"""
    d = _tmp()
    _w(d, "logs/a.log", "".join(f"step {k} amr_07 moved\n" for k in range(32)))
    _w(d, "logs/b.txt", "nothing here\n")
    out, r = run("search_text", "amr_07", ".", "--include", "a.log", "-C", "2", d=d)
    assert r["counts"] == {"hits": 32, "files": 1} and "只列前" not in out and out.count("amr_07 moved") == 32, ("只有一個檔案命中：全部列", out[:300])
    _w(d, "logs/c.log", "".join(f"turn {k} amr_07 moved\n" for k in range(40)))
    out, r = run("search_text", "amr_07", ".", "--include", "*.log", "-C", "2", d=d)
    assert "只列前 50 筆（每個檔案最多 25 筆、總共最多 50 筆）" in out and "單一檔案最多列 50 筆" in out, ("兩個檔案各一半", out[:400])
    marked = sum(1 for ln in out.split("\n") if ln.startswith(">"))
    assert marked == 50, ("標成命中的行跟筆數一致：沒挑到的命中當前後行列、不標", marked)
    for k in range(8):
        _w(d, f"many/f{k}.log", "".join(f"row {j} p0 seen\n" for j in range(15)))
    out, r = run("search_text", "p0", "many", "-C", "2", d=d)
    assert "只列前 50 筆（每個檔案最多 10 筆、總共最多 50 筆）" in out and r["counts"] == {"hits": 120, "files": 8}, ("檔案多：照原本的每檔上限", out[:300])
    out, r = run("search_text", "p0", "many", d=d)
    assert "只列前" not in out, ("沒有前後行：8 個檔案每份分得到 25 筆，15 筆都列", out[:300])


def t_find_file():
    """find_file：總數、檔案數、目錄數跟標頭一致；每個項目的路徑與種類；0 個＝empty；路徑與選項錯＝args"""
    d = _tmp()
    for rel in ("src/launch/a.launch.py", "src/launch/b.launch.py", "src/x.py", "docs/launch.md"):
        _w(d, rel, "x\n")
    out, r = run("find_file", "launch", ".", d=d)
    m = re.search(r"找到 (\d+) 個.*?（(\d+) 個檔案、(\d+) 個目錄", out)
    assert m and r["counts"] == {"total": int(m.group(1)), "files": int(m.group(2)), "dirs": int(m.group(3))}, (out[:200], r)
    assert r["counts"] == {"total": 4, "files": 3, "dirs": 1} and r["match"] == "contains" and r["root"] == d
    assert {(os.path.relpath(i["path"], d), i["kind"]) for i in r["items"]} == {
        ("src/launch", "dir"), ("src/launch/a.launch.py", "file"), ("src/launch/b.launch.py", "file"), ("docs/launch.md", "file")}
    _, r = run("find_file", "*.py", "src", "--type", "f", d=d)
    assert r["match"] == "glob" and r["type"] == "f" and r["counts"]["total"] == 3
    _, r = run("find_file", "nothing_like_this", ".", d=d)
    assert r["status"] == "empty" and r["counts"] == {"total": 0, "files": 0, "dirs": 0}
    _error("find_file", "args", "launch", "nope_dir", d=d)
    _error("find_file", "args", "launch", ".", "--type", "x", d=d)


# ---------------------------------------------------------------- list_dir
def t_list_dir():
    """list_dir：數量跟標頭一致；收據列全部的項目（不受 200 行限制）；--filter 記符合的數量；空目錄＝empty；錯誤的種類"""
    d = _tmp()
    for k in range(205):
        _w(d, f"big/f{k:03d}.txt", "x")
    _w(d, "big/sub/inner.txt", "x")
    os.symlink(os.path.join(d, "big", "f000.txt"), os.path.join(d, "big", "link.txt"))
    os.makedirs(os.path.join(d, "empty"))
    out, r = run("list_dir", "big", d=d)
    m = re.search(r"共 (\d+) 項（(\d+) 個檔案、(\d+) 個目錄", out)
    c = r["counts"]
    assert m and (c["total"], c["files"], c["dirs"]) == tuple(int(x) for x in m.groups()), (out[:200], c)
    assert c == {"total": 207, "files": 206, "dirs": 1, "links": 1, "unreadable": 0} and len(r["items"]) == 207, c
    assert "只列前 200 行" in out and r["items"][0]["name"] == "sub" and r["items"][0]["kind"] == "dir"
    assert any(i["link"] for i in r["items"]) and r["path"] == os.path.join(d, "big")
    _, r = run("list_dir", "big", "--filter", "f00", d=d)
    assert r["counts"]["matched"] == 10 and len(r["items"]) == 10 and r["filter"] == "f00"
    _, r = run("list_dir", "big", "--newest", "3", d=d)
    assert len(r["items"]) == 3 and r["newest"] == 3
    _, r = run("list_dir", "empty", d=d)
    assert r["status"] == "empty" and r["counts"]["total"] == 0
    _error("list_dir", "args", "nope_dir", d=d)
    _error("list_dir", "args", "big/f000.txt", d=d)          # 是檔案不是目錄
    _error("list_dir", "args", "big", "--bogus", d=d)
    if not IS_ROOT:
        locked = os.path.join(d, "locked")
        os.makedirs(locked)
        os.chmod(locked, 0)
        try:
            _error("list_dir", "env", "locked", d=d)
        finally:
            os.chmod(locked, 0o755)


# ---------------------------------------------------------------- view_file
def t_view_file():
    """view_file：總行數與顯示的範圍；沒看完＝truncated；空檔案＝empty；二進位檔、超出範圍、目錄、找不到＝args"""
    d = _tmp()
    _w(d, "ten.txt", "".join(f"line {k}\n" for k in range(1, 11)))
    _w(d, "empty.txt", "")
    _w(d, "bin.dat", b"\x00\x01\x02binary")
    out, r = run("view_file", "ten.txt", d=d)
    size = os.path.getsize(os.path.join(d, "ten.txt"))
    assert r["status"] == "pass" and r["counts"] == {"total_lines": 10, "from": 1, "to": 10, "bytes": size} and not r["truncated"], r
    assert r["items"] == [{"path": os.path.join(d, "ten.txt"), "from": 1, "to": 10}] and r["encoding"] == "utf-8"
    _, r = run("view_file", "ten.txt", "--from", "3", "--lines", "2", d=d)
    assert (r["counts"]["from"], r["counts"]["to"]) == (3, 4) and r["truncated"], r
    _, r = run("view_file", "ten.txt", "--tail", "3", d=d)
    assert (r["counts"]["from"], r["counts"]["to"]) == (8, 10) and r["tail"] and r["around"] is None
    _, r = run("view_file", "ten.txt", "--around", "5", "-C", "1", d=d)
    assert (r["counts"]["from"], r["counts"]["to"], r["around"]) == (4, 6, 5) and r["truncated"], r
    _error("view_file", "args", "ten.txt", "--around", "11", d=d)
    _, r = run("view_file", "empty.txt", d=d)
    assert r["status"] == "empty" and r["counts"]["total_lines"] == 0
    _error("view_file", "args", "bin.dat", d=d)
    _error("view_file", "args", "ten.txt", "--from", "99", d=d)
    _error("view_file", "args", ".", d=d)
    _error("view_file", "args", "nope.txt", d=d)


def t_near_paths():
    """找不到路徑：收據記相近的路徑（near，低階執行器的第 1 級照它判斷：好幾個時不替上一層選）；給模型的文字照舊列「相近的路徑」；
    沒有相近的不記"""
    d = _tmp()
    for rel in ("proj_x/specs/a.md", "proj_y/specs/b.md", "solo/notes/c.md"):
        _w(d, rel, "spec\n")
    out, r = run("search_text", "spec", "specs", d=d)
    assert r["status"] == "error" and r["error_kind"] == "args" and sorted(r["near"]) == ["proj_x/specs", "proj_y/specs"], r
    assert "相近的路徑：" in out and "proj_x/specs" in out and "proj_y/specs" in out, out
    _, r = run("list_dir", "notes", d=d)
    assert r["status"] == "error" and r["near"] == ["solo/notes"], r
    _, r = run("view_file", "zzz_nothing.md", d=d)
    assert r["status"] == "error" and r["error_kind"] == "args" and "near" not in r, r


def t_near_paths_forms():
    """相近的路徑多認的三種寫法（框架討論紀錄第 53 輪）：名稱只寫了一部分 → 名稱含這一段的（照相似度排；走訪最後一層的目錄也比對）；
    整個包在 [ ] 裡 → 拿掉方括號的排第一個；<目錄>/*.md → 只列那個目錄（目錄寫錯就照它找相近的目錄）。名稱一樣的找得到時照舊只列那些"""
    d = _tmp()
    for rel in ("hw/cam_driver/driver/src/cam_segment_xd/config.cpp", "hw/cam_driver/include/cam_segment_xd/config.h",
                "hw/cam_driver/launch/cam_segment_xd.launch.py", "docs/specs/nodes/a.md", "docs/specs/nodes/b.md",
                "solo/notes/c.md", "keep/notes_archive/d.md"):
        _w(d, rel, "port spec\n")
    deep = {"hw/cam_driver/driver/src/cam_segment_xd", "hw/cam_driver/include/cam_segment_xd"}
    out, r = run("search_text", "port", "hw/cam_driver/segment_xd", d=d)
    assert r["status"] == "error" and set(r["near"][:2]) == deep and r["near"][2:] == ["hw/cam_driver/launch/cam_segment_xd.launch.py"], r
    assert "相近的路徑：" in out and "hw/cam_driver/driver/src/cam_segment_xd" in out, out
    _, r = run("find_file", "config", "hw/cam_driver/segment_xd", d=d)
    assert set(r["near"]) == deep, r
    _, r = run("list_dir", "notes", d=d)
    assert r["near"] == ["solo/notes"], r
    _, r = run("list_dir", "[.]", d=d)
    assert r["status"] == "error" and r["near"][0] == ".", r
    _, r = run("find_file", "config", "[./hw]", d=d)
    assert r["near"][0] == "hw", r
    _, r = run("code_defs", "[hw]", "--kind", "class", d=d)
    assert r["near"][0] == "hw", r
    out, r = run("search_text", "spec", "docs/specs/nodes/*.md", d=d)
    assert r["status"] == "error" and r["near"] == ["docs/specs/nodes"], r
    assert "相近的路徑：docs/specs/nodes" in out, out
    _, r = run("search_text", "spec", "specs/nodes/*.md", d=d)
    assert r["near"] == ["docs/specs/nodes"], r


def t_search_inside_names():
    """search_text（框架討論紀錄第 59 輪與（續））：搜的字在一行裡每一處都是較長名稱的一部分（搜 x 只對到 _x_list）時另外數——標題與每個檔案的筆數
    先寫只算整個名稱是幾筆、再寫另外幾筆只在較長的名稱裡（列出名稱）、加起來幾筆，收據記 inside_per_file、inside_names（筆數照舊是加起來的）。
    同一行也有整個名稱的照舊算；開頭或結尾是符號的那一邊不看；用了 -w、沒有這種行的輸出不變；照字面搜（-F）也一樣"""
    d = _tmp()
    _w(d, "pkg/node.py", "class W:\n    def __init__(self):\n        self._register_widgets()\n\n    def _register_widgets(self):\n"
                         "        self.register_widget(\"a\")\n        self.register_widget(\"b\")\n        bus.run(x)  # register_widget, _register_widgets\n")
    _w(d, "pkg/other.py", "register_widgets = []\nREGISTER_WIDGET(\"c\")\n")
    node, other = os.path.join(d, "pkg", "node.py"), os.path.join(d, "pkg", "other.py")
    out, r = run("search_text", "register_widget", "pkg", d=d)
    head = out.splitlines()[0]
    assert head.startswith("[PASS] 搜尋「register_widget」：只算整個名稱是 4 筆；另外 3 行的「register_widget」只出現在較長的名稱裡"
                           "（_register_widgets 2 行、register_widgets 1 行）；加起來共 7 筆命中，分布在 2 個檔案"), head
    assert "## pkg/node.py（只算整個名稱 3 筆；另外 2 筆只在較長的名稱裡，加起來 5 筆）" in out, out
    assert "## pkg/other.py（只算整個名稱 1 筆；另外 1 筆只在較長的名稱裡，加起來 2 筆）" in out, out
    assert r["per_file"] == {node: 5, other: 2} and r["counts"]["hits"] == 7, "筆數照舊（一行算一筆）"
    assert r["inside_per_file"] == {node: 2, other: 1} and r["inside_names"] == {"_register_widgets": 2, "register_widgets": 1}, r
    out, _ = run("search_text", "register_widget", "pkg", "-l", d=d)
    assert "- pkg/node.py（只算整個名稱 3 筆；另外 2 筆只在較長的名稱裡，加起來 5 筆）" in out and "只算整個名稱是 4 筆" in out.splitlines()[0], out
    out, r = run("search_text", "register_widget", "pkg", "-w", d=d)
    assert "較長的名稱" not in out and r["inside_per_file"] == {} and r["inside_names"] == {} and r["counts"]["hits"] == 4, ("-w 照舊", out)
    out, r = run("search_text", r"\.run\(", "pkg", d=d)
    assert "較長的名稱" not in out and r["counts"]["hits"] == 1, ("開頭或結尾是符號的那一邊不看", out)
    out, r = run("search_text", "widget", "pkg/other.py", "-F", d=d)
    assert "只算整個名稱是 0 筆；另外 2 行的「widget」只出現在較長的名稱裡（REGISTER_WIDGET 1 行、register_widgets 1 行）；加起來共 2 筆命中" in out, out
    out, r = run("search_text", "class", "pkg", d=d)
    assert "較長的名稱" not in out and r["inside_per_file"] == {}, ("沒有這種行：輸出不變", out)



def t_globs_comma():
    """--include、--exclude-dir 用逗號接在一起的幾種寫法也拆開（框架討論紀錄第 59 輪（續）：「*.py,*.yaml」整串當成一個檔名、一份都對不到，
    回「找不到」）；有大括號的不拆逗號；search_text、code_defs 都用 _path_common.split_globs"""
    d = _tmp()
    _w(d, "cfg/launch/run.launch.py", "params = {'rate_hz' : 15.0}\n")
    _w(d, "cfg/config/run.yaml", "rate_hz: 15.0\n")
    _w(d, "cfg/src/run.cpp", "double rate_hz = 5.0;\n")
    out, r = run("search_text", "rate_hz", "cfg", "--include", "*.py,*.yaml", d=d)
    assert r["options"]["include"] == ["*.py", "*.yaml"] and r["counts"] == {"hits": 2, "files": 2}, ("逗號接在一起的拆開搜", r["options"], r["counts"])
    assert "--include 一次一種寫法：「*.py,*.yaml」拆成 *.py、*.yaml" in out, out[-400:]
    _, r = run("search_text", "rate_hz", "cfg", "--include", "*.py, *.yaml", d=d)
    assert r["counts"] == {"hits": 2, "files": 2}, ("逗號後面有空白也拆", r["counts"])
    _, r = run("search_text", "rate_hz", "cfg", "--exclude-dir", "launch,config", d=d)
    assert r["options"]["exclude_dir"] == ["launch", "config"] and r["counts"] == {"hits": 1, "files": 1}, r["per_file"]
    _, r = run("search_text", "rate_hz", "cfg", "--include", "*.{py,yaml}", d=d)
    assert r["options"]["include"] == ["*.{py,yaml}"], ("有大括號的不拆逗號", r["options"])
    _, r = run("code_defs", "cfg", "--include", "*.py,*.cpp", d=d)
    assert r["include"] == ["*.py", "*.cpp"], ("code_defs 也拆", r["include"])

def t_near_paths_plain_word():
    """一般的單字找不到時不列名稱含它的檔案（框架討論紀錄第 58 輪：多半是被拆開的關鍵字，列出來只會帶偏）；像程式名稱的照舊列。
    search_text 找不到的路徑是一般的單字、後面還有存在的路徑：錯誤多一句整段加引號的寫法，相近的路徑（收據的 near）照舊帶著"""
    d = _tmp()
    for rel in ("hw/cam_driver/src/a.cpp", "docs/reports/late-stop-report.md"):
        _w(d, rel, "emergency stop\n")
    out, r = run("search_text", "emergency", "stop", "hw", d=d)
    assert r["status"] == "error" and not r.get("near"), r
    assert "late-stop-report" not in out and '"emergency stop" hw' in out, out
    _, r = run("list_dir", "stop", d=d)
    assert r["status"] == "error" and not r.get("near"), r
    out, r = run("search_text", "emergency", "cam_drive", "hw", d=d)
    assert r["near"] == ["hw/cam_driver"], ("像程式名稱的字照舊列名稱含它的", r)
    assert '"emergency cam_drive" hw' in out and "相近的路徑：hw/cam_driver" in out, out
    out, r = run("search_text", "emergency", "docs/stop", "hw", d=d)
    assert "整段加引號" not in out, ("寫成路徑的（有 /）不提示", out)


# ---------------------------------------------------------------- code_ast_reader
_PY = '''"""模組"""
LIMIT = 3
_HIDDEN = 1


class Box(Base):
    def open(self):
        def helper():
            return 1
        return helper()

    def _secret(self):
        return 2

    @staticmethod
    async def fetch():
        return 3


def top(a, b=1):
    return a
'''


def t_code_ast_reader():
    """code_ast_reader：收據列全部的定義（含私有、巢狀；文字預設不列私有）——qualname、所在的類別或函式、行號範圍（從 def 那一行算，
    裝飾器另記 decorator，文字另寫一行）；拿行號查得到在哪個函式裡；不是 Python、語法錯誤＝args"""
    d = _tmp()
    _w(d, "m.py", _PY)
    _w(d, "bad.py", "def broken(:\n")
    _w(d, "notes.txt", "x")
    out, r = run("code_ast_reader", "m.py", d=d)
    assert "_secret" not in out and r["status"] == "pass", "文字預設不列私有的，收據要列"
    defs = {i["qualname"]: i for i in r["items"]}
    assert set(defs) == {"Box", "Box.open", "Box.open.helper", "Box._secret", "Box.fetch", "top"}, set(defs)
    assert defs["Box._secret"]["private"] and defs["Box._secret"]["kind"] == "method" and defs["Box._secret"]["parent"] == "Box"
    assert defs["Box.open.helper"]["kind"] == "function" and defs["Box.open.helper"]["parent"] == "open"
    assert defs["Box.fetch"]["async"] and (defs["Box.fetch"]["line"], defs["Box.fetch"]["decorator"], defs["Box.fetch"]["end"]) == (16, 15, 17), \
        ("定義的行號是 def 那一行，裝飾器另記", defs["Box.fetch"])
    assert "decorator" not in defs["Box.open"] and "start" not in defs["Box.open"], defs["Box.open"]
    assert "\n  @staticmethod  行 15\n  async def fetch()  行 16-17\n" in out, out
    assert r["counts"] == {"lines": len(_PY.splitlines()), "classes": 1, "functions": 5, "constants": 2}, r["counts"]
    assert {c["name"] for c in r["constants"]} == {"LIMIT", "_HIDDEN"}
    line = 9                                              # helper 的 return：最內層的函式是 helper
    inner = [i for i in r["items"] if i["kind"] != "class" and i["line"] <= line <= i["end"]]
    assert min(inner, key=lambda i: i["end"] - i["line"])["qualname"] == "Box.open.helper"
    _error("code_ast_reader", "args", "bad.py", d=d)
    _error("code_ast_reader", "args", "notes.txt", d=d)
    _error("code_ast_reader", "args", "m.py", "--bogus", d=d)


def t_code_ast_reader_refs():
    """code_ast_reader --refs：收據一處一筆（種類、行號、所在的函式、檔案的路徑；定義另有 qualname、in_class、行號範圍——從 def 那一行算，
    裝飾器另記 decorator、文字另寫）；數量跟標頭一致；沒有＝empty"""
    d = _tmp()
    _w(d, "m.py", _PY + "\n\nBox().open()\nx = top\nfrom m import top\n")
    out, r = run("code_ast_reader", "m.py", "--refs", "open", d=d)
    assert r["status"] == "pass" and r["refs"] == "open" and r["path"] == os.path.join(d, "m.py"), r
    assert r["counts"] == {"lines": len(_PY.splitlines()) + 5, "refs": 2, "defs": 1, "calls": 1, "imports": 0, "assigns": 0, "others": 0}
    defn = [i for i in r["items"] if i["kind"] == "def"][0]
    assert defn["qualname"] == "Box.open" and defn["in_class"] == "Box" and defn["line"] == 7 and defn["end"] == 10 and "decorator" not in defn, defn
    call = [i for i in r["items"] if i["kind"] == "call"][0]
    assert call["scope"] is None and call["path"] == r["path"] and call["text"] == "Box().open()", call
    out, r = run("code_ast_reader", "m.py", "--refs", "top", d=d)
    assert {i["kind"] for i in r["items"]} == {"def", "ref", "import"} and r["counts"]["refs"] == 3, r["items"]
    assert "出現 3 處" in out
    out, r = run("code_ast_reader", "m.py", "--refs", "fetch", d=d)
    defn = [i for i in r["items"] if i["kind"] == "def"][0]
    assert (defn["line"], defn["decorator"], defn["end"]) == (16, 15, 17) and "- 行 16-17（在 Box；裝飾器在行 15）：async def fetch():" in out, (defn, out)
    out, r = run("code_ast_reader", "m.py", "--refs", "absent_name", d=d)
    assert r["status"] == "empty" and r["items"] == [] and r["counts"]["refs"] == 0, r
    _error("code_ast_reader", "args", "m.py", "--refs", "a.b", d=d)


# ---------------------------------------------------------------- code_defs（領域 session 用）
def t_code_defs():
    """code_defs：數量跟標頭一致；每一個定義一筆（路徑、行號、結束的行、種類、名稱、qualname；行號從 def 那一行算，裝飾器另記），
    每份檔案的行數與數量（per_file）；文字只列前幾個時收據照樣全部記；沒有符合的檔案＝empty；路徑、選項錯＝args"""
    d = _tmp()
    _w(d, "p/a.py", "class A:\n    def m(self):\n        pass\n\n\ndef f():\n    pass\n")
    _w(d, "p/b.cpp", "struct S { int x; };\nint S2::get() const {\n  return 1;\n}\n")
    _w(d, "p/doc.md", "x\ny\n")
    out, r = run("code_defs", "p", d=d)
    m = re.search(r"(\d+) 份檔案、共 (\d+) 行；定義：類別 (\d+)、函式／方法 (\d+)", out)
    assert m and r["status"] == "pass" and r["counts"] == {"files": int(m.group(1)), "lines": int(m.group(2)), "classes": int(m.group(3)),
                                                           "functions": int(m.group(4))}, (out[:200], r["counts"])
    assert r["counts"] == {"files": 3, "lines": 13, "classes": 2, "functions": 3}, r["counts"]
    by = {(os.path.basename(i["path"]), i["qualname"]): i for i in r["items"]}
    assert set(by) == {("a.py", "A"), ("a.py", "A.m"), ("a.py", "f"), ("b.cpp", "S"), ("b.cpp", "S2::get")}, set(by)
    assert by[("a.py", "A.m")]["kind"] == "method" and by[("a.py", "A.m")]["line"] == 2 and by[("b.cpp", "S2::get")]["end"] == 4
    assert [(os.path.basename(x["path"]), x["lines"]) for x in r["per_file"]] == [("a.py", 7), ("b.cpp", 4), ("doc.md", 2)], r["per_file"]
    assert r["paths"] == [os.path.join(d, "p")] and "build" in r["exclude_dirs"]
    _w(d, "big/many.py", "".join(f"def f{k}():\n    pass\n" for k in range(700)))
    out, r = run("code_defs", "big", d=d)
    assert "定義只列前 600 個" in out and len(r["items"]) == 700 and r["counts"]["functions"] == 700, "收據要有全部的定義"
    _w(d, "q/k.py", "class K:\n    @classmethod\n    def make(cls):\n        return cls()\n")
    out, r = run("code_defs", "q", d=d)
    make = [i for i in r["items"] if i["qualname"] == "K.make"][0]
    assert (make["line"], make["decorator"], make["end"]) == (3, 2, 4) and "  - def K.make（行 3-4；裝飾器在行 2）" in out, ("定義從 def 那一行算", make, out)
    _, r = run("code_defs", "p", "--include", "*.cpp|*.md", d=d)
    assert r["include"] == ["*.cpp", "*.md"] and r["counts"]["files"] == 2, ("用 | 寫在一起的幾種檔名拆開", r["include"], r["counts"])
    out, r = run("code_defs", "p", "--include", "*.rs", d=d)
    assert r["status"] == "empty" and r["counts"]["files"] == 0 and r["items"] == [] and "has" not in r
    out, r = run("code_defs", "p", "--has", "s2", d=d)
    assert r["has"] == ["s2"] and [i["qualname"] for i in r["items"]] == ["S2::get"] and r["counts"]["functions"] == 1, ("--has 記篩選的字", r)
    _error("code_defs", "args", "nope_dir", d=d)
    _error("code_defs", "args", "p", "--kind", "x", d=d)


# ---------------------------------------------------------------- result_list／result_grep／result_view
def _archive(d, session, rid, stem, body):
    name = f"{session}_{rid:03d}_{stem}.md"
    head = f"---\nid: {rid}\nsession: {session}\nscript: {stem}_cmd.py\ncommand: x\nstatus: PASS\n---\n"
    _w(d, os.path.join("results", name), head + body)
    with open(os.path.join(d, "results", "index.md"), "a", encoding="utf-8") as f:
        f.write(f"#{rid} | 2026-11-18 12:00 | {stem}_cmd.py | PASS | {len(body)} 字 | {name} | 任務：t | 回答：\n")


def t_results():
    """result_list／result_grep／result_view：存檔的編號、命中的行、看的範圍；沒有存檔＝empty；編號不存在、起始行超過、不認得的選項＝args"""
    d = _tmp()
    os.makedirs(os.path.join(d, "results"))
    env = {"TOOL_RESULTS_DIR": os.path.join(d, "results"), "HARNESS_SESSION": "20261118_120000"}
    _, r = run("result_list", d=d, **env)
    assert r["status"] == "empty" and r["counts"]["total"] == 0
    _error("result_view", "args", "5", d=d, **env)
    _archive(d, "20261118_120000", 5, "grep", "[PASS] 搜尋：共 3 筆\n## a.py（2 筆）\n    3→ timeout here\n    9→ TIMEOUT again\n## b.py\n    1→ fine\n")
    _archive(d, "20261118_120000", 6, "ls", "".join(f"row {k}\n" for k in range(1, 101)))
    _, r = run("result_list", d=d, **env)
    assert r["status"] == "pass" and [i["id"] for i in r["items"]] == [6, 5] and r["counts"]["total"] == 2
    _, r = run("result_grep", "5", "timeout", d=d, **env)
    assert r["counts"] == {"hits": 2, "files": 1} and [(i["id"], i["line"]) for i in r["items"]] == [(5, 3), (5, 4)], r
    assert r["per_file"] == {"5": 2}
    _, r = run("result_grep", "5", "nothing_here", d=d, **env)
    assert r["status"] == "empty"
    _, r = run("result_view", "6", "--from", "10", "--lines", "5", d=d, **env)
    assert r["counts"] == {"total_lines": 100, "from": 10, "to": 14} and r["truncated"] and r["mode"] == "lines" and r["id"] == 6
    _, r = run("result_view", "5", "--outline", d=d, **env)
    assert r["mode"] == "outline" and [i["line"] for i in r["items"]] == [2, 5], r["items"]
    _error("result_view", "args", "99", d=d, **env)
    _error("result_view", "args", "6", "--from", "500", d=d, **env)
    _error("result_grep", "args", "99", "x", d=d, **env)
    _error("result_list", "args", "--no-such-option", d=d, **env)


# ---------------------------------------------------------------- 收據的進入點
def t_receipt_main():
    """_receipt_common.main：未預期的例外＝parse（exit code 1、[ERROR] 到 stderr）；回 [ERROR] 卻沒記收據＝parse；
    共用層的 ToolError 帶著種類；沒有 AGENT_RECEIPT_PATH 不寫"""
    sys.path.insert(0, SCRIPTS)
    import _receipt_common as rc
    d = _tmp()
    path = os.path.join(d, "r.json")

    def go(execute):
        if os.path.exists(path):
            os.remove(path)
        out, err = io.StringIO(), io.StringIO()
        code = 0
        old = os.environ.get(rc.ENV)
        os.environ[rc.ENV] = path
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc.main(execute, "t")
        except SystemExit as e:
            code = e.code
        finally:
            if old is None:
                os.environ.pop(rc.ENV, None)
            else:
                os.environ[rc.ENV] = old
        with open(path, encoding="utf-8") as f:
            return code, out.getvalue(), err.getvalue(), json.load(f)

    def boom(argv):
        raise ValueError("bad")
    code, _, err, r = go(boom)
    assert code == 1 and "未預期的例外" in err and r["error_kind"] == "parse", (code, err, r)
    _, out, _, r = go(lambda argv: "[ERROR] 沒有記收據")
    assert out.startswith("[ERROR]") and r["status"] == "error" and r["error_kind"] == "parse" and "沒有記收據" in r["note"]
    _, _, _, r = go(lambda argv: rc.ToolError("[ERROR] 沒有權限", "env"))
    assert r["error_kind"] == "env"

    def recorded_pass_but_error(argv):
        rc.result("pass", counts={"n": 1})
        return "[ERROR] 後來失敗了"
    _, _, _, r = go(recorded_pass_but_error)
    assert r["error_kind"] == "parse", "記成 pass 卻回 [ERROR]：當成腳本的錯"
    _, _, _, r = go(lambda argv: (rc.result("pass", items=list(range(rc.ITEMS_MAX + 5))), "[PASS] ok")[1])
    assert len(r["items"]) == rc.ITEMS_MAX and r["truncated"]
    os.environ.pop(rc.ENV, None)
    os.remove(path)
    with contextlib.redirect_stdout(io.StringIO()):
        rc.main(lambda argv: (rc.result("empty"), "[PASS] 0 筆")[1], "t")
    assert not os.path.exists(path), "沒有 AGENT_RECEIPT_PATH 就不寫"


# ---------------------------------------------------------------- 規格（放最後：用上面收到的收據）
def t_spec_matches_receipts():
    """規格的 receipt（35 支）：寫收據的腳本都有規格寫、規格寫的腳本都寫收據；格式是 counts、items、fields 三個清單；第一版領域以外的
    不用核對回答的程式認得的鍵；有寫 parameters 的，必填的一定寫 fetch 或 ask；載入給模型時拿掉這些欄位（欄位跟腳本實際寫的一致：
    全部跑完時核對，receipts.spec_problems）"""
    sys.path.insert(0, PROJECT)
    from agent_core.execution import skill_spec
    declared = receipts.specs()
    writers = {fn for fn in os.listdir(SCRIPTS) if receipts.writes_receipt(fn)}
    scripts = {script for script, _ in declared.values()}
    assert scripts == writers and len(writers) == 35, ("寫收據、規格沒寫的", sorted(writers - scripts), "規格寫了、腳本沒寫的", sorted(scripts - writers))
    for skill, (script, want) in declared.items():
        with open(skill_spec.spec_path(receipts.TOOLS, skill), encoding="utf-8") as f:
            text = f.read()
        model = skill_spec.for_model(text)
        skill_file = model.startswith("---\ntype: Skill")       # 換成技能檔的（標準框架第 2 步起）
        assert "\nparameters:" not in model and "\nreceipt:" not in model and (model.startswith("---\ntype: Tool") or skill_file), skill
        assert set(want) == {"counts", "items", "fields"} and all(isinstance(x, str) for k in want for x in want[k]), (skill, want)
        if skill not in V1:
            used = {x.rstrip("?") for x in want["items"] + want["fields"]} & receipts.RESERVED
            assert not used, (skill, "用了核對回答的程式認得的鍵", used)
        params = skill_spec.contract(text).get("parameters")
        if params is None:           # 參數表（parameters）是換成技能檔時寫（標準框架第 2～5 步）
            assert skill not in V1, skill
            continue
        assert len({p["name"] for p in params}) == len(params), skill
        if skill_file:               # 技能檔的參數表是複合技能的寫法（必填的可以先 fetch、找不到再 ask），composite.validate_skill 核對
            continue
        for p in params:
            if p["required"]:
                assert ("fetch" in p) != ("ask" in p), (skill, p, "必填的參數要寫 fetch 或 ask（只寫一個）")


def t_parse_args_contract():
    """寫收據的腳本（35 支）都有純函式 parse_args（最後一個回傳值是錯誤；低階執行器執行前用它檢查參數）：對的參數沒有錯、錯的參數回
    [ERROR]，都不執行外面的程式、不連網路（docker_runcmd／docker_ctl 要分辨第一個參數是不是容器，容器清單由呼叫端給：names）；
    規格的 narrow 寫的是 parse_args 結果的鍵；規格的腳本（skill_spec.script）就是這支；載入給模型時 narrow 也拿掉。規格寫了 listing 的
    （程式整理好的清單，放得進一段時直接給原文；設計筆記 2.68）只有五個清單型的技能、值是 true、載入給模型時拿掉"""
    import importlib
    import socket
    import subprocess
    sys.path.insert(0, PROJECT)
    from agent_core.execution import skill_spec
    ok_args = {"search_text": ["x", "."], "find_file": ["x", "."], "list_dir": ["."], "view_file": ["a.txt"],
               "code_ast_reader": ["a.py", "--refs", "x"], "result_list": [], "result_grep": ["latest", "x"], "result_view": ["latest"],
               "code_defs": ["."], "api_query": ["svc", "events"], "change_dir": ["/tmp"], "csv_query": ["a.csv"], "docker_containers": [],
               "docker_images": [], "docker_open": ["box"], "docker_est": ["ubuntu:24.04", "--name", "box"], "docker_runcmd": ["ls"],
               "docker_ctl": ["status"], "event_log": ["svc"], "file_ops": ["mkdir", "x"], "handbook_check": ["svc", "x"], "status_check": ["svc", "x"],
               "host_runcmd": ["ls"], "image_inspect": ["a.png"], "image_zoom": ["a.png", "q"], "site_map": [], "stt_engine": ["--file", "a.wav"],
               "ROS2_domain_id": [], "ROS2_node_info": ["/n"], "ROS2_node_list": [], "ROS2_param": ["list", "/n"], "ROS2_topic_echo": ["/x"],
               "ROS2_topic_list": [], "ROS2_topic_pub": ["/x", "std_msgs/msg/String", "{data: hi}"], "ROS2_workspace_env": ["--discover"]}
    # 不認得的選項會當成內容的（關鍵字、指令、提示詞）另外給錯的參數
    bad_args = {"docker_containers": ["a", "b"], "host_runcmd": ["--timeout", "abc", "ls"], "docker_runcmd": ["--timeout", "abc", "ls"],
                "image_inspect": [], "docker_ctl": ["frob"]}
    names = {"docker_runcmd": {"target": "box", "names": ["box"]}, "docker_ctl": {"target": "box", "names": ["box"]}}
    declared = receipts.specs()
    assert set(declared) == set(ok_args), set(declared) ^ set(ok_args)

    def outside(*a, **k):
        raise AssertionError(f"parse_args 執行了外面的程式或連網路：{(a or [k])[0]}")
    real = (subprocess.run, subprocess.Popen, socket.create_connection)
    narrowed, listed = [], []
    for skill, (script, _want) in declared.items():
        with open(skill_spec.spec_path(receipts.TOOLS, skill), encoding="utf-8") as f:
            text = f.read()
        assert script == V1.get(skill, script) and os.path.exists(os.path.join(SCRIPTS, script)), (skill, script)
        mod = importlib.import_module(f"skills_system.scripts.{script[:-3]}")
        subprocess.run = subprocess.Popen = socket.create_connection = outside
        try:
            out = mod.parse_args(ok_args[skill], **names.get(skill, {}))
            bad = mod.parse_args(bad_args.get(skill, ok_args[skill] + ["--no-such-option"]), **names.get(skill, {}))
        finally:
            subprocess.run, subprocess.Popen, socket.create_connection = real
        assert isinstance(out, tuple) and out[-1] is None, (skill, out)
        assert isinstance(bad, tuple) and str(bad[-1]).startswith("[ERROR]"), (skill, bad)
        narrow = skill_spec.contract(text).get("narrow")
        if narrow:
            narrowed.append(skill)
            assert isinstance(out[0], dict) and set(narrow) <= set(out[0]), (skill, set(narrow) - set(out[0] or {}))
            assert all(r["rule"] in ("inside", "added") and r.get("arg") for r in narrow.values()), (skill, narrow)
            assert "\nnarrow:" not in skill_spec.for_model(text), skill
        if "listing" in skill_spec.contract(text):
            listed.append(skill)
            assert skill_spec.contract(text)["listing"] is True and "\nlisting:" not in skill_spec.for_model(text), skill
    assert sorted(narrowed) == ["code_defs", "find_file", "search_text"], narrowed
    assert sorted(listed) == ["code_defs", "find_file", "list_dir", "result_grep", "search_text"], listed
