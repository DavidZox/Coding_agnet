"""status_check：人問一台車現在在哪、一個工作（例：工作包）走到哪、一個站現在能不能用——程式對名字：是即時狀態裡的車，寫那一台的一句話（對象寫「全部」是每一台各一句）；
是地圖上的點，先寫能不能用、再寫誰停著、留給誰、誰在排隊（對象寫「全部的站」是有事的每一個各一句，空著的列名字；「站」是流程卡〈一輪〉叫的）；
對到流程卡的對象，從它的第一筆讀到現在、照卡走一次，寫進度那一行（agent_core/retrieval/status.py；框架討論紀錄〈問現況〉）。只讀：網頁只用 GET、資料庫的連線唯讀，
不改系統。讀法照服務的說明檔（<服務>.service.json 的 url、places、events_db、track）；流程卡、地圖、
字典跟它放在同一個領域的資料夾（那個目錄可以用環境變數 API_SKILLS_DIR 換）。網頁一個路由最多等 HTTP_TIMEOUT_SECONDS 秒；資料庫要用的時候才連，連線最多等 PGCONNECT_TIMEOUT 秒、每個查詢最多 STATEMENT_MS 毫秒
（環境變數有設照環境變數）。parse_args(argv) 是純函式；收據（_receipt_common）記服務、對象與對到的是什麼（matched：robot、point、thing…）。"""
import json
import os
import sys
import time
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(os.path.dirname(_HERE))
for _path in (_HERE, _PROJECT_ROOT):            # 當成模組 import 時（測試、評測的假世界）也找得到
    if _path not in sys.path:
        sys.path.insert(0, _path)
import _api_common as ac  # noqa: E402  說明檔在哪裡、網頁的逾時（跟 api_query 同一個）
from _receipt_common import fail, main, result  # noqa: E402
from agent_core.retrieval import status, walker  # noqa: E402

CONNECT_SEC = "10"
STATEMENT_MS = "10000"
USAGE = ("用法: scripts/status_check_cmd.py <服務> <對象>\n"
         "  服務：登記過、說明檔寫了追蹤讀法（track）的服務\n"
         "  對象：一台車的名字、一個工作的名字或編號的開頭、一個站的編號或名字（照使用者說的）；要每一台車時寫「全部」，要每一個站時寫「全部的站」，要還沒結束的每一個工作時寫「還沒做完的<工作叫什麼>」（例：還沒做完的工作包）")


def parse_args(argv):
    """純函式（只解析，不連線）：回傳 ({"service", "who"}, error)。"""
    flags = [a for a in argv if a.startswith("-")]
    if flags:
        return None, f"[ERROR] 不認得的選項 {flags[0]}（這個技能沒有選項）。\n{USAGE}"
    if len(argv) != 2 or not all(a.strip() for a in argv):
        return None, f"[ERROR] 要給兩個參數：服務與對象（收到 {len(argv)} 個）。\n{USAGE}"
    return {"service": argv[0].strip(), "who": argv[1].strip()}, None


def _with_track():
    """說明檔寫了追蹤讀法的服務（名稱）。"""
    names = []
    for name, path in ac.service_files().items():
        try:
            with open(path, encoding="utf-8") as f:
                if "track" in (json.load(f) or {}):
                    names.append(name)
        except (OSError, ValueError):
            continue
    return names


def web(url, timeout=ac.HTTP_TIMEOUT_SECONDS):
    """網頁的一個路由 → 回應本體；讀不到（連不上、逾時、不是 200、不是 JSON）丟 urllib、json 自己的例外（原因在訊息裡）。"""
    def get(path):
        with urllib.request.urlopen(url.rstrip("/") + path, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    return get


def execute(argv, source=None, get=None, now=None):
    """source、get、now 給測試與評測換成假的讀法、假的網頁與那一秒；沒給就照說明檔連事件資料庫、讀網頁、用現在的時間。"""
    p, err = parse_args(argv)
    if err:
        return fail(err, "args")
    path = ac.service_files().get(p["service"])
    parts, problems = walker.setup(ac.SKILLS_DIR, path) if path else (None, [])
    if parts is None:
        why = (f"說明檔的追蹤讀法寫錯了：{'；'.join(problems)}" if problems else
               "說明檔沒有追蹤的讀法（track）" if path else "沒有登記這個服務")
        return fail(f"[ERROR] 「{p['service']}」{why}；寫了讀法的服務：{'、'.join(_with_track()) or '（沒有）'}。"
                    f"下一步：照上面的名稱再查；都沒有時用 api_query 讀這個服務現在的狀態。", "env" if problems else "args")
    own = source is None
    if own:
        os.environ.setdefault("PGCONNECT_TIMEOUT", CONNECT_SEC)
        os.environ.setdefault("PGOPTIONS", f"-c statement_timeout={STATEMENT_MS}")
        source = walker.Source(parts["db"])
    try:
        res = status.ask(parts, p["who"], source, get or web(parts["url"]), time.time() if now is None else now)
    finally:
        if own:
            source.close()
    if res["kind"] is None:
        return fail(res["text"], res["error"])
    result("pass", service=p["service"], who=p["who"], matched=res["kind"])
    return res["text"]


if __name__ == "__main__":
    main(execute, "status_check")
