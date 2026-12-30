"""handbook_check：人問一個對象（例如一台車）出了什麼事——程式照排查手冊查它在服務的事件資料庫裡的紀錄（agent_core/background/asked.py；
框架討論紀錄〈問轉推〉、第一百二十四次之十三）：往前看的範圍裡手冊管的事件有幾次、每一次多久結束、最新的那一筆照手冊查到什麼、手冊寫的固定查法、
那一筆之後它的紀錄、原因照手冊寫。每一步讀紀錄用技能 event_log 的讀法（event_log_cmd.Reader）；服務的檢查、連線、讀不到時的說法也跟 event_log 共用。
只讀：資料庫的連線唯讀，不改系統。讀法照服務的說明檔（<服務>.service.json 的 events_db）；手冊與資料地圖在每個領域的資料夾（那個目錄可以用環境變數
API_SKILLS_DIR 換）。存檔（job.json）在 harness 的 logs/<ASKED_JOBS_DIRNAME>/<編號>/。parse_args(argv) 是純函式；收據（_receipt_common）記服務、對象、
存檔的編號（job；手冊管的事件一筆都沒有時是 empty、沒有存檔）。"""
import os
import sys

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
import _api_common as ac  # noqa: E402  說明檔在哪裡（跟 api_query 同一個）
import event_log_cmd  # noqa: E402  讀事件紀錄的技能：讀法、服務的檢查、連線
from _receipt_common import fail, main, result  # noqa: E402
from agent_core.background import asked  # noqa: E402
from agent_core.common.config import ASKED_JOBS_DIRNAME  # noqa: E402
from agent_core.common.settings import logs_path  # noqa: E402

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


def execute(argv, reader=None, root=None):
    """reader、root 給測試換成假的讀法與暫存的資料夾；沒給就照說明檔連資料庫、存在 harness 的 logs/。"""
    p, err = parse_args(argv)
    if err:
        return fail(err, "args")
    cfg, _, bad = event_log_cmd.service(p["service"])
    if bad:
        return fail(*bad)
    conn = None
    try:
        if reader is None:
            conn = event_log_cmd.connect(cfg)
            reader = event_log_cmd.Reader(conn, cfg)
        res = asked.run(ac.SKILLS_DIR, p["who"], reader, root or logs_path(_PROJECT_ROOT, ASKED_JOBS_DIRNAME))
    except Exception as e:      # noqa: BLE001  連不上、查詢出錯：照原因說
        return fail(event_log_cmd.unreachable(p["service"], e), "env")
    finally:
        if conn is not None:
            conn.close()
    if not res["ok"]:
        return fail(res["text"], "args")
    result("pass" if res["job"] else "empty", service=p["service"], who=p["who"], job=res["job"])
    return res["text"]


if __name__ == "__main__":
    main(execute, "handbook_check")
