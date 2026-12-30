"""技能小考共用的收據檢查（收據：skills_system/scripts/_receipt_common.py；欄位寫在規格的 receipt:，doc/技能撰寫規範.md 2.1）。

- selftest.run_script 每一次都另外指定 AGENT_RECEIPT_PATH（小考自己指定的照它的；指定空的＝這一次不要收據），跑完交給 watch()：
  寫收據的腳本（import _receipt_common 的 *_cmd.py）一定要留下收據、成功／失敗跟給 AI 的字一致、正常結束（exit code 0）的不能記成
  parse（腳本自己的錯：漏了記收據或錯誤的種類）；收到的記進 SEEN。
- once()／call()：同一個程式裡跑腳本（把 docker 那一層、資料來源換成假的小考）也走腳本真的進入點（_receipt_common.main；run_main
  跑一次）；一樣核對、記進 SEEN。call 再不寫收據跑一次，給 AI 的字要一模一樣（每次輸出都不同的——存檔的編號、現在的時間——用 once）。
  module 只要有 execute 與 __file__（要帶假的資料來源時包一層）。
- spec_problems()：這次收到的 pass／empty 收據跟規格的 receipt 對不對得上（收據散在各組，selftest.main 全部跑完才核對）。
- uncovered()：整套跑完時，每一支寫收據的腳本至少要收到一張成功（pass）、一張失敗（error）的收據（哪一支少了小考，程式自己列出來）。
"""
import contextlib
import functools
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(PROJECT, "skills_system", "scripts")
TOOLS = os.path.join(PROJECT, "skills_system", "tools")
# 第一版領域的技能（收據先做的 9 支）：它們的 path、line、from、to、per_file、id、text 是核對回答的程式認得的鍵
V1 = {"search_text": "grep_cmd.py", "find_file": "find_file_cmd.py", "list_dir": "ls_cmd.py", "view_file": "cat_cmd.py",
      "code_ast_reader": "code_ast_reader_cmd.py", "result_list": "result_list_cmd.py", "result_grep": "result_grep_cmd.py",
      "result_view": "result_view_cmd.py", "code_defs": "code_defs_cmd.py"}
RESERVED = {"path", "line", "from", "to", "per_file", "id", "text"}   # 其他工具的收據不能用（用了核對回答的程式就拿它來判；第一百一十九次）
COMMON = {"version", "tool", "cwd", "status", "error_kind", "counts", "items", "truncated"}
SEEN = {}            # 腳本檔名 → [(參數, 給 AI 的字, 收據)]
_TMP = tempfile.mkdtemp(prefix="skills_rcpt_")
_N = [0]


@functools.lru_cache(None)
def writes_receipt(name):
    """這支腳本寫收據嗎（import _receipt_common 的 *_cmd.py）。"""
    path = os.path.join(SCRIPTS, name)
    if not name.endswith("_cmd.py") or not os.path.exists(path):
        return False
    with open(path, encoding="utf-8") as f:
        return "_receipt_common" in f.read()


def _new_path(prefix):
    _N[0] += 1
    return os.path.join(_TMP, f"{prefix}{_N[0]}.json")


def receipt_env(env):
    """run_script 的環境 → (環境, 收據的路徑或 None, 是不是小考自己指定的)。小考沒指定 AGENT_RECEIPT_PATH 時另外給一個。"""
    env = dict(env or {})
    if "AGENT_RECEIPT_PATH" in env:
        return env, env["AGENT_RECEIPT_PATH"] or None, True
    path = _new_path("r")
    env["AGENT_RECEIPT_PATH"] = path
    return env, path, False


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def watch(name, args, rc, text, path, own):
    """run_script 跑完：讀收據（小考自己指定的路徑只讀、不刪，小考自己還要讀）、核對、記下。"""
    if not path or not writes_receipt(name):
        return
    r = load(path)
    if not own and os.path.exists(path):
        os.remove(path)
    check(name, args, rc, text, r)


def check(name, args, rc, text, r):
    where = f"{name} {' '.join(map(str, args))[:120]}"
    assert r is not None, f"{where}：寫收據的腳本沒有留下收據（exit code {rc}）：{str(text)[:200]}"
    is_error = str(text).lstrip().startswith("[ERROR]")
    assert (r.get("status") == "error") == is_error, f"{where}：收據記 {r.get('status')}，跟給 AI 的字對不上：{str(text)[:200]}"
    if rc == 0:
        assert r.get("error_kind") != "parse", f"{where}：收據記成 parse（腳本漏了記收據或錯誤的種類）：{r}｜{str(text)[:200]}"
    SEEN.setdefault(name, []).append((list(args), text, r))


def run_main(module, tool, argv, path):
    """同一個程式裡跑一次腳本的進入點 _receipt_common.main(module.execute, tool)，收據寫到 path（None＝不寫）→ 給 AI 的字。
    未預期的例外（main 印到 stderr、exit code 1）變成 AssertionError：小考記這一題沒過，不會整個停掉。"""
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    import _receipt_common as rc
    old_argv, old_env = sys.argv, os.environ.get(rc.ENV)
    sys.argv = [tool] + [str(a) for a in argv]
    if path:
        os.environ[rc.ENV] = path
    else:
        os.environ.pop(rc.ENV, None)
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc.main(module.execute, tool)
    except SystemExit as e:
        raise AssertionError(f"{tool} {argv}：exit code {e.code}：{err.getvalue()[-600:]}") from None
    finally:
        sys.argv = old_argv
        if old_env is None:
            os.environ.pop(rc.ENV, None)
        else:
            os.environ[rc.ENV] = old_env
    return out.getvalue().rstrip("\n")


def once(module, tool, argv):
    """run_main 跑一次（寫收據）→ (字, 收據)；核對、記進 SEEN。外面的系統（docker、資料庫、網頁）由呼叫端先換成假的。"""
    path = _new_path("c")
    text = run_main(module, tool, argv, path)
    r = load(path)
    if os.path.exists(path):
        os.remove(path)
    check(os.path.basename(module.__file__), argv, 0, text, r)
    assert r["tool"] == tool, (tool, r)
    return text, r


def call(module, tool, argv):
    """once，再不寫收據跑一次：給 AI 的字要一樣 → (字, 收據)。"""
    text, r = once(module, tool, argv)
    plain = run_main(module, tool, argv, None)
    assert text == plain, f"{tool} 寫收據時給 AI 的字變了：\n{text[:300]}\n---\n{plain[:300]}"
    return text, r


def uncovered():
    """寫收據的腳本裡，這次沒有收到成功（pass）或失敗（error）收據的 → [說明]。"""
    out = []
    for fn in sorted(os.listdir(SCRIPTS)):
        if writes_receipt(fn):
            got = {r.get("status") for _args, _text, r in SEEN.get(fn, [])}
            miss = [s for s in ("pass", "error") if s not in got]
            if miss:
                out.append(f"{fn}：這次沒有收到 {'、'.join(miss)} 的收據（加一個小考）")
    return out


def specs():
    """規格寫了 receipt 的技能 → (腳本檔名, receipt)。規格照 skill_spec.spec_files 找（tools/，與領域資料夾裡自己帶腳本的技能檔）。
    在網頁背景跑的（background：追蹤、提醒）沒有腳本，收據是低階執行器照回來的文字記的最小那一份（edg.text_receipt），不算。"""
    if PROJECT not in sys.path:
        sys.path.insert(0, PROJECT)
    from agent_core.execution import skill_spec
    out = {}
    for name, path in sorted(skill_spec.spec_files(TOOLS).items()):     # tools/ 與領域資料夾裡自己帶腳本的技能檔
        with open(path, encoding="utf-8") as f:
            text = f.read()
        spec = skill_spec.contract(text)
        if "receipt" in spec and not spec.get("background"):
            out[name] = (skill_spec.script(text, name), spec["receipt"])
    return out


def _mismatch(got, declared):
    names = {x.rstrip("?") for x in declared}
    required = {x for x in declared if not x.endswith("?")}
    return sorted(set(got) - names), sorted(required - set(got))


def spec_problems():
    """這次收到的收據跟規格的 receipt 對不上的地方 → [問題的說明]：pass／empty 的收據裡規格沒寫的欄位、規格寫了一定有卻沒有的欄位；
    第一版領域以外的工具用了 RESERVED 的鍵。只看這次跑到的腳本。"""
    by_script = {script: (skill, want) for skill, (script, want) in specs().items()}
    problems = []
    for name, rows in sorted(SEEN.items()):
        if name not in by_script:
            problems.append(f"{name}：寫收據，但沒有規格寫 receipt:")
            continue
        skill, want = by_script[name]
        for args, _text, r in rows:
            if r.get("status") not in ("pass", "empty"):
                continue
            where = f"{skill} {' '.join(map(str, args))[:80]}"
            extra, missing = _mismatch(r.get("counts") or {}, want["counts"])
            fields = {k: v for k, v in r.items() if k not in COMMON}
            f_extra, f_missing = _mismatch(fields, want["fields"])
            if extra or missing or f_extra or f_missing:
                problems.append(f"{where}：counts 規格沒寫的 {extra}、少了 {missing}；欄位規格沒寫的 {f_extra}、少了 {f_missing}")
            for item in r.get("items") or []:
                i_extra, i_missing = _mismatch(item, want["items"])
                if i_extra or (i_missing and not any(x.endswith("?") for x in want["items"])):
                    problems.append(f"{where}：items 規格沒寫的 {i_extra}、少了 {i_missing}")
                    break
            if skill not in V1:
                used = (set(fields) | {k for item in r.get("items") or [] for k in item}) & RESERVED
                if used:
                    problems.append(f"{where}：用了核對回答的程式認得的鍵 {sorted(used)}")
    return problems
