"""handbook_check：人問一個對象（例如一台車）出了什麼事——程式把它在服務的事件資料庫裡的紀錄轉成跟系統推來的事件一樣的格式，照排查手冊查
（agent_core/background/asked.py；框架討論紀錄〈問轉推〉）：往前看的範圍裡手冊管的事件有幾次、每一次多久結束、最新的那一筆照手冊查到什麼、手冊寫的固定查法、
那一筆之後它的紀錄、原因照手冊寫。只讀：資料庫的連線唯讀，不改系統。讀法照服務的說明檔（<服務>.service.json 的 events_db）；手冊與資料地圖在每個領域的
資料夾（那個目錄可以用環境變數 API_SKILLS_DIR 換）。轉好的紀錄存在 harness 的 logs/<ASKED_JOBS_DIRNAME>/<編號>/。
連線最多等 PGCONNECT_TIMEOUT 秒、每個查詢最多 STATEMENT_MS 毫秒（環境變數有設照環境變數）。parse_args(argv) 是純函式；收據（_receipt_common）記服務、對象、
存檔的編號（job；手冊管的事件一筆都沒有時是 empty、沒有存檔）。"""
import json
import os
import sys

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
import _api_common as ac  # noqa: E402  說明檔在哪裡（跟 api_query 同一個）
from _receipt_common import fail, main, result  # noqa: E402
from agent_core.background import asked  # noqa: E402
from agent_core.retrieval import eventdb  # noqa: E402
from agent_core.common.config import ASKED_JOBS_DIRNAME  # noqa: E402
from agent_core.common.settings import logs_path  # noqa: E402

CONNECT_SEC = "10"
STATEMENT_MS = "10000"
USAGE = ("用法: scripts/handbook_check_cmd.py <服務> <對象>\n"
         "  服務：登記過、說明檔寫了事件資料庫讀法（events_db）的服務\n"
         "  對象：名稱或編號，照系統紀錄裡的寫法（例：一台車的名字）")


def parse_args(argv):
    """純函式（只解析，不連線）：回傳 ({"service", "who"}, error)。"""
    flags = [a for a in argv if a.startswith("-")]
    if flags:
        return None, f"[ERROR] 不認得的選項 {flags[0]}（這個技能沒有選項）。\n{USAGE}"
    if len(argv) != 2 or not all(a.strip() for a in argv):
        return None, f"[ERROR] 要給兩個參數：服務與對象（收到 {len(argv)} 個）。\n{USAGE}"
    return {"service": argv[0].strip(), "who": argv[1].strip()}, None


def _with_db():
    """說明檔寫了事件資料庫讀法的服務（名稱）。"""
    names = []
    for name, path in ac.service_files().items():
        try:
            with open(path, encoding="utf-8") as f:
                if "events_db" in (json.load(f) or {}):
                    names.append(name)
        except (OSError, ValueError):
            continue
    return names


def execute(argv, reader=None, root=None):
    """reader、root 給測試換成假的讀法與暫存的資料夾；沒給就照說明檔連資料庫、存在 harness 的 logs/。"""
    p, err = parse_args(argv)
    if err:
        return fail(err, "args")
    path = ac.service_files().get(p["service"])
    cfg, problems = eventdb.load(path) if path else (None, [])
    if cfg is None:
        names = _with_db()
        why = (f"說明檔的事件資料庫讀法寫錯了：{'；'.join(problems)}" if problems else
               "說明檔沒有事件資料庫的讀法（events_db）" if path else "沒有登記這個服務")
        return fail(f"[ERROR] 「{p['service']}」{why}；寫了讀法的服務：{'、'.join(names) or '（沒有）'}。"
                    f"下一步：照上面的名稱再查；都沒有時用 api_query 讀這個服務現在的狀態。", "env" if problems else "args")
    conn = None
    try:
        if reader is None:
            os.environ.setdefault("PGCONNECT_TIMEOUT", CONNECT_SEC)
            os.environ.setdefault("PGOPTIONS", f"-c statement_timeout={STATEMENT_MS}")
            conn = eventdb.connect(cfg)
            reader = asked.Events(conn, cfg)
        res = asked.run(ac.SKILLS_DIR, p["who"], reader, root or logs_path(_PROJECT_ROOT, ASKED_JOBS_DIRNAME))
    except Exception as e:      # noqa: BLE001  連不上、查詢出錯：照原因說
        msg = " ".join(str(e).split())[:300]
        return fail(f"[ERROR] 讀不到「{p['service']}」的事件資料庫：{type(e).__name__}: {msg}。下一步：把這個原因照實告訴使用者"
                    f"（資料庫沒開、連線設定或帳號不對）；要看現在的狀態先用 api_query {p['service']}。", "env")
    finally:
        if conn is not None:
            conn.close()
    if not res["ok"]:
        return fail(res["text"], "args")
    result("pass" if res["job"] else "empty", service=p["service"], who=p["who"], job=res["job"])
    return res["text"]


if __name__ == "__main__":
    main(execute, "handbook_check")
