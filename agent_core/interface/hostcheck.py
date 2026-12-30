"""換主機的檢查（待辦 #147；框架討論紀錄〈先打通〉第 1 段的規則 2）：harness 在這台主機要用的每一樣好了沒、沒好怎麼修。
`python3 web_console.py --check` 印出來；網頁「系統參數」最上面的〈這台主機〉是同一份（GET /api/hostcheck）。
放在介面：它要讀每個領域的讀法檔、事件資料庫、模型，放在設定與共用會多幾條由下往上叫的線（待辦 #155）；它本來就是給人看的指令與網頁。

- 一樣一行 {name, ok, now, fix}：ok 是 True／False，選用的沒好是 None（用到那一樣時才要）；now 是現在的值或沒好的原因；fix 是沒好時怎麼修。
- 查哪些：Python 的版本；套件（專案根目錄 requirements.txt 的每一個，選用的在 OPTIONAL）；跑模型的程式在不在、要用的模型下載了沒（哪幾個由呼叫的人給：
  網頁照現在用的、指令照設定）；每個領域讀法檔寫的位址（url 的網頁連得到嗎、maps 的資料夾在嗎、events_db 的資料庫讀得到嗎——讀法檔有寫的才查，
  換一個系統只要寫它的讀法檔，這裡不改）；docker；紀錄的資料夾。
- 只讀：除了紀錄的資料夾不在時建一個，什麼都不寫；每一樣一起查，連不到的每一樣最多等 WAIT_SEC 秒。
- 剛換的主機多半還沒裝套件：這裡只用 Python 內建的；要用到某個套件才查得了的那一樣（模型要 ollama、資料庫要 psycopg2、看圖的模型名稱要 vision/ 的套件），
  套件沒裝就先不列——沒裝的是套件那一行（一次壞一樣，只有那一行說沒好），裝好再查一次就會列出來。
- 密碼不經過這裡：資料庫照連線設定檔裡的名稱連（~/.pg_service.conf、~/.pgpass），印的只有名稱與原因。還沒設定過的，修法是
  `python3 web_console.py --setup-db`（dbsetup.py：建唯讀帳號、寫這兩個檔，最後用這裡的 database 查一次）。
"""
import concurrent.futures
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import urllib.error
import urllib.request

from ..common.config import DOMAIN_MODEL, MAIN_MODEL, MOOD_MODEL, OLLAMA_DEFAULT, PROJECT_ROOT, SUMMARY_MODEL
from ..common.settings import logs_path
from ..retrieval import eventdb
from skills_system.scripts._api_common import service_files

WAIT_SEC = 3                    # 連不到的每一樣最多等幾秒（每一樣一起查，全部大約也是這麼久）
PY_MIN = (3, 10)
REQUIREMENTS = "requirements.txt"
OPTIONAL = (("faster-whisper", "語音轉文字"),)        # 選用的套件：沒裝只有那一樣不能用
WHERE = "「系統參數」的〈連線〉"
MARK = {True: "✅", False: "❌", None: "➖"}
_NAME = re.compile(r"[A-Za-z0-9._-]+")


def _row(name, ok, now, fix=""):
    return {"name": name, "ok": ok, "now": now, "fix": "" if ok is True else fix}


def _why(e):
    return f"{type(e).__name__}: {' '.join(str(e).split())[:200]}"


def _python():
    v = sys.version_info
    return [_row("Python", v[:2] >= PY_MIN, f"{v.major}.{v.minor}.{v.micro}（{sys.executable}）",
                 f"要 {PY_MIN[0]}.{PY_MIN[1]} 以上：裝新一點的 Python，重新開一個 venv")]


def _install(dist):
    """裝一個套件的指令。系統的 Python 多半不給 pip 裝（PEP 668 的 EXTERNALLY-MANAGED，例：Ubuntu 24.04；這種常常連 pip 都沒有）：先開一個 venv。"""
    if sys.prefix == sys.base_prefix and os.path.exists(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED")):
        return f"系統的 Python 不給 pip 裝：先開一個 venv（python3 -m venv <資料夾>），用 <資料夾>/bin/python -m pip install {dist}，之後都用這個 python 跑"
    return f"{sys.executable} -m pip install {dist}"


def _packages(root):
    """requirements.txt 的每一個（# 後面是說明）與選用的 → 一個一行。"""
    try:
        with open(os.path.join(root, REQUIREMENTS), encoding="utf-8") as f:
            need = [m.group(0) for ln in f if (m := _NAME.match(ln.split("#")[0].strip()))]
    except OSError as e:
        return [_row(f"套件清單 {REQUIREMENTS}", False, f"讀不到（{_why(e)}）", "從 git 取回這個檔案")]
    out = []
    for dist, use in [(d, "") for d in need] + list(OPTIONAL):
        name = f"套件 {dist}" + (f"（選用：{use}）" if use else "")
        try:
            out.append(_row(name, True, importlib.metadata.version(dist)))
        except importlib.metadata.PackageNotFoundError:
            out.append(_row(name, None if use else False, "沒裝", _install(dist) + ("" if use else "；裝好再查一次（用到它的那幾樣這次先沒查）")))
    return out


def configured(main=None):
    """要用的模型 → [(用在哪, 名稱)]：查資料、判句型、整理用的沒設就是跟對話用的同一個。main：網頁上換了馬上生效的那一個（沒給照設定）。
    看圖用的照 vision/ 的設定；vision/ 要的套件還沒裝就先不列（套件那幾行會說）。"""
    main = main or MAIN_MODEL
    out = [("對話用的模型", main), ("查資料用的模型", DOMAIN_MODEL or main), ("判句型用的模型", MOOD_MODEL or main), ("整理用的模型", SUMMARY_MODEL or main)]
    try:
        from vision.inference import DEFAULT_MODEL
    except ImportError:
        return out
    return out + [("看圖用的模型", DEFAULT_MODEL)]


def _models(models):
    """跑模型的程式在不在、models 的每一個下載了沒；同一個模型只列一行（寫是哪幾個用的）。ollama 套件沒裝先不查（套件那一行會說）。"""
    if importlib.util.find_spec("ollama") is None:
        return []
    host = os.environ.get("OLLAMA_HOST", "").strip() or OLLAMA_DEFAULT
    try:
        import ollama
        res = ollama.Client(timeout=WAIT_SEC).list()
    except Exception as e:      # noqa: BLE001  沒裝、連不到、回的看不懂：照原因說
        return [_row("跑模型的程式（Ollama）", False, f"{host} 連不到（{_why(e)}）",
                     f"確認 Ollama 開著（ollama serve）；位址不對在{WHERE}改「Ollama 的位址」")]
    items = res.get("models") if hasattr(res, "get") else getattr(res, "models", None)
    have = {(m.get("model") or m.get("name")) if hasattr(m, "get") else getattr(m, "model", None) for m in items or []} - {None, ""}
    out, uses = [_row("跑模型的程式（Ollama）", True, f"{host}，有 {len(have)} 個模型")], {}
    for use, name in models:
        uses.setdefault(name, []).append(use)
    for name, who in uses.items():
        ok = name in have or f"{name}:latest" in have
        out.append(_row("、".join(who), ok, f"{name}" + ("" if ok else " 沒有下載"), f"ollama pull {name}，或在「模型」那一頁換一個有的"))
    return out


def _http(name, label, url):
    fix = f"確認它開著；位址不對在{WHERE}改「{label}」"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # 不經過代理：位址多半在這台或內網
    try:
        with opener.open(url, timeout=WAIT_SEC) as r:
            return _row(name, True, f"{url} 連得到（HTTP {r.status}）")
    except urllib.error.HTTPError as e:     # 有回應就是開著（這一頁不給看也算）
        return _row(name, True, f"{url} 連得到（HTTP {e.code}）")
    except Exception as e:      # noqa: BLE001
        return _row(name, False, f"{url} 連不到（{_why(e)}）", fix)


def _folder(name, label, value):
    ok = os.path.isdir(os.path.expanduser(value))
    return _row(name, ok, value + ("" if ok else " 不在"), f"在{WHERE}改「{label}」，或把資料夾放到這裡")


def database(name, label, path):
    """→ [一行]；psycopg2 沒裝先不查（套件那一行會說），讀法檔寫錯照樣說。dbsetup 設定完也用這個查一次。"""
    cfg, problems = eventdb.load(path)
    if problems:
        return [_row(name, False, "讀法檔寫錯：" + "；".join(problems), f"照讀法檔的說明改 {os.path.basename(path)}")]
    if importlib.util.find_spec("psycopg2") is None:
        return []
    hours = f"{cfg['window'].total_seconds() / 3600:g}"
    conn = None
    try:
        conn = eventdb.connect(cfg, connect_timeout=WAIT_SEC, options=f"-c statement_timeout={WAIT_SEC * 1000}")
        last = eventdb.latest(conn, cfg)
        return [_row(name, True, f"{cfg['service']} 讀得到（" + (f"往前 {hours} 小時最後一筆的編號 {last}）" if last else f"往前 {hours} 小時沒有紀錄）"))]
    except Exception as e:      # noqa: BLE001  沒裝套件、連不上、帳號不對、沒有那個 view：照原因說
        return [_row(name, False, f"{cfg['service']} 讀不到（{_why(e)}）",
                     f"還沒設定過就跑 python3 web_console.py --setup-db（建唯讀帳號，寫好連線設定檔 ~/.pg_service.conf 的「{cfg['service']}」那一段與 ~/.pgpass）；"
                     f"設定過還是讀不到，照上面的原因看資料庫開著沒有；名稱不對在{WHERE}改「{label}」")]
    finally:
        if conn is not None:
            conn.close()


def _services(base):
    """每個領域的讀法檔 → [查一樣的函式]：url 的網頁、maps 的資料夾、events_db 的資料庫，寫了 env 的位址才查（值照環境變數，沒設是 default）。"""
    jobs = []
    for service, path in service_files(base).items():
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
        for key, check in (("url", _http), ("maps", _folder)):
            node = spec.get(key)
            if isinstance(node, dict) and node.get("env"):
                value = os.environ.get(node["env"], "").strip() or str(node.get("default") or "")
                jobs.append(lambda c=check, n=node, v=value, s=service: [c(f"{n.get('label') or n['env']}（{s}）", n.get("label") or n["env"], v)])
        node = (spec.get("events_db") or {}).get("service")
        if isinstance(node, dict) and node.get("env"):
            jobs.append(lambda n=node, p=path, s=service: database(f"{n.get('label') or n['env']}（{s}）", n.get("label") or n["env"], p))
    return jobs


def _docker():
    name, fix = "docker（選用：看容器、讀系統資料區的檔）", "裝 docker，並把這個帳號加進 docker 群組（sudo usermod -aG docker $USER，重新登入）"
    exe = shutil.which("docker")
    if not exe:
        return [_row(name, None, "沒有 docker 指令", fix)]
    try:
        r = subprocess.run([exe, "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True, timeout=WAIT_SEC)
    except subprocess.TimeoutExpired:
        return [_row(name, None, f"{WAIT_SEC} 秒沒有回應", fix)]
    if r.returncode == 0 and r.stdout.strip():
        return [_row(name, True, r.stdout.strip())]
    said = (r.stderr or r.stdout).strip().splitlines()
    return [_row(name, None, (said[-1][:200] if said else f"結束碼 {r.returncode}"), fix)]


def _logs(root):
    path = logs_path(root)
    made = not os.path.isdir(path)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as e:
        return [_row("紀錄的資料夾", False, f"{path} 建不了（{_why(e)}）", "把專案放在這個帳號能寫的地方")]
    ok = os.access(path, os.W_OK)
    return [_row("紀錄的資料夾", ok, path + ("（原本沒有，建好了）" if made else "") + ("" if ok else "（不能寫）"), "修資料夾的權限：這個帳號要能寫")]


def run(root, models):
    """→ [每一樣一行]：每一樣一起查，照固定的順序排（Python、套件、模型、各領域的位址、docker、紀錄的資料夾）。"""
    jobs = [_python, lambda: _packages(root), lambda: _models(models), *_services(os.path.join(root, "skills_system")), _docker, lambda: _logs(root)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(job) for job in jobs]
        return [row for f in futures for row in f.result()]


def summary(rows):
    """第一行：算好的數量（指令與網頁都印這一行）。"""
    bad, spare = sum(r["ok"] is False for r in rows), sum(r["ok"] is None for r in rows)
    return f"這台主機：{len(rows)} 項，{len(rows) - bad - spare} 項好了" + (f"、{bad} 項沒好" if bad else "") + (f"、{spare} 項選用的沒有" if spare else "")


def line(r):
    """一樣一行（沒好的下一行寫怎麼修）；dbsetup 設定完印它查的那一行也用這個。"""
    return f"{MARK[r['ok']]} {r['name']}：{r['now']}" + (f"\n   怎麼修：{r['fix']}" if r["fix"] else "")


def text(rows):
    """給人看的：第一行算好的數量，一樣一行，沒好的下一行寫怎麼修。"""
    return "\n".join([summary(rows)] + [line(r) for r in rows])


def main():
    """python3 web_console.py --check：照設定查（網頁上改過的設定，web_console 先載入了），印出來；有沒好的（選用的不算）結束碼是 1。"""
    rows = run(PROJECT_ROOT, configured())
    print(text(rows))
    return 1 if any(r["ok"] is False for r in rows) else 0
