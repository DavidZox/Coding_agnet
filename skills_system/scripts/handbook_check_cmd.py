"""handbook_check：人問一個對象（例如一台車）出了什麼事——程式把它在服務的事件資料庫裡的紀錄轉成跟系統推來的事件一樣的格式，照排查手冊查
（agent_core/asked.py；框架討論紀錄〈問轉推〉）：往前看的範圍裡手冊管的事件有幾次、每一次多久結束、最新的那一筆照手冊查到什麼、手冊寫的固定查法、
那一筆之後它的紀錄、原因照手冊寫。只讀：資料庫的連線唯讀，不改系統。讀法照服務的說明檔（<服務>.json 的 events_db；說明檔的目錄可以用
環境變數 API_SERVICES_DIR 換）；手冊與資料地圖在技能書。轉好的紀錄存在 harness 的 logs/<ASKED_JOBS_DIRNAME>/<編號>/。
連線最多等 PGCONNECT_TIMEOUT 秒、每個查詢最多 STATEMENT_MS 毫秒（環境變數有設照環境變數）。"""
import glob
import json
import os
import sys

_SKILLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_ROOT = os.path.dirname(_SKILLS)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
import _api_common as ac  # noqa: E402  說明檔的目錄（跟 api_query 同一個）
from agent_core import asked, eventdb  # noqa: E402
from agent_core.config import ASKED_JOBS_DIRNAME  # noqa: E402

CONNECT_SEC = "10"
STATEMENT_MS = "10000"
USAGE = ("用法: scripts/handbook_check_cmd.py <服務> <對象>\n"
         "  服務：登記過、說明檔寫了事件資料庫讀法（events_db）的服務\n"
         "  對象：名稱或編號，照系統紀錄裡的寫法（例：一台車的名字）")


def parse_args(argv):
    """→ {"service", "who", "error"}。只解析，不連線。"""
    out = {"service": None, "who": None, "error": None}
    flags = [a for a in argv if a.startswith("-")]
    if flags:
        out["error"] = f"[ERROR] 不認得的選項 {flags[0]}（這個技能沒有選項）。\n{USAGE}"
    elif len(argv) != 2 or not all(a.strip() for a in argv):
        out["error"] = f"[ERROR] 要給兩個參數：服務與對象（收到 {len(argv)} 個）。\n{USAGE}"
    else:
        out["service"], out["who"] = argv[0].strip(), argv[1].strip()
    return out


def _with_db():
    """說明檔寫了事件資料庫讀法的服務（名稱）。"""
    names = []
    for path in sorted(glob.glob(os.path.join(ac.SERVICES_DIR, "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                if "events_db" in (json.load(f) or {}):
                    names.append(os.path.splitext(os.path.basename(path))[0])
        except (OSError, ValueError):
            continue
    return names


def main(argv, reader=None, root=None):
    """reader、root 給測試換成假的讀法與暫存的資料夾；沒給就照說明檔連資料庫、存在 harness 的 logs/。"""
    p = parse_args(argv)
    if p["error"]:
        return p["error"]
    path = os.path.join(ac.SERVICES_DIR, f"{p['service']}.json")
    cfg, problems = eventdb.load(path) if os.path.isfile(path) else (None, [])
    if cfg is None:
        names = _with_db()
        why = (f"說明檔的事件資料庫讀法寫錯了：{'；'.join(problems)}" if problems else
               "說明檔沒有事件資料庫的讀法（events_db）" if os.path.isfile(path) else "沒有登記這個服務")
        return (f"[ERROR] 「{p['service']}」{why}；寫了讀法的服務：{'、'.join(names) or '（沒有）'}。"
                f"下一步：照上面的名稱再查；都沒有時用 api_query 讀這個服務現在的狀態。")
    conn = None
    try:
        if reader is None:
            os.environ.setdefault("PGCONNECT_TIMEOUT", CONNECT_SEC)
            os.environ.setdefault("PGOPTIONS", f"-c statement_timeout={STATEMENT_MS}")
            conn = eventdb.connect(cfg)
            reader = asked.Events(conn, cfg)
        res = asked.run(_SKILLS, p["who"], reader, root or os.path.join(_PROJECT_ROOT, "logs", ASKED_JOBS_DIRNAME))
    except Exception as e:      # noqa: BLE001  連不上、查詢出錯：照原因說
        msg = " ".join(str(e).split())[:300]
        return (f"[ERROR] 讀不到「{p['service']}」的事件資料庫：{type(e).__name__}: {msg}。下一步：把這個原因照實告訴使用者"
                f"（資料庫沒開、連線設定或帳號不對）；要看現在的狀態先用 api_query {p['service']}。")
    finally:
        if conn is not None:
            conn.close()
    return res["text"]


if __name__ == "__main__":
    try:
        print(main(sys.argv[1:]))
    except Exception as e:      # noqa: BLE001
        print(f"[ERROR] handbook_check 未預期的例外：{type(e).__name__}: {e}")
        sys.exit(1)
