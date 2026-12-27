"""harness 說明簡報〈網頁怎麼用〉背景那兩張的截圖（不是專案的程式；做法照 docs/調度系統剪報/web_shot.py）：照 evals/rmf_sim/incidents.py 錄的一段
（例：車斷線；api/live.jsonl 是出事的時候每 1 秒錄的「要人處理」清單），用真的網頁——web_app 的伺服器與 index.html、agent_core/background 的
追蹤與定期檢查——照紀錄的時間重播（事件資料庫換成錄下來的 sim.Recorded、調度系統的清單換成那一秒錄的、時鐘是重播的；定期檢查的開關打開；
錄完之後照最後一份清單接著走），停在給的幾個時間點，用無頭的 Chrome 拍整個網頁（1500×950，跟 page_live.py 一樣大，簡報的標號照這個大小量）：
每一個時間點拍對話、定期檢查兩頁。不叫模型、不用 docker。（推來的事件 2026-12-27 收起來，那一頁不拍了；拍它的版本在 git 5a259be。）
每走一秒，對話裡該有的多了（told：定期檢查說了的每一則）就等網頁畫好再走下一秒（不等的話對話裡的順序可能跟真的跑不一樣）；
拍之前再等左側的項數讀到伺服器現在的（counts）。

工作目錄要是一份複製的專案（evals/rmf_sim/sim.py 的 WEB_COPY）：網頁伺服器的存檔（logs/）寫在那一份，不動專案自己的 logs/。
    python -B web_back.py <那一段的資料夾> <輸出的資料夾> <時間點（epoch 秒）> ...
寫 <輸出的資料夾>/<k>_對話.png、<k>_定期檢查.png 與 shots.json（每一個時間點：伺服器那時定期檢查說了的、兩頁網頁上看到的字）。
"""
import base64
import json
import os
import sys
import threading
import time
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

COPY = Path.cwd().resolve()
PROJECT = Path(__file__).resolve().parents[2]
if COPY == PROJECT or not (COPY / "web_app").is_dir():          # import 網頁之前先看：import 的時候就會建 agent、寫它的 logs/
    sys.exit(f"[停下來] 工作目錄要是一份複製的專案（現在是 {COPY}）")
sys.path.insert(0, str(COPY))
from web_app import server          # noqa: E402  先 import 複製的那一份（agent 的存檔寫在那一份）
from web_app.state import agent            # noqa: E402
from agent_core.background import checks, track, tracking  # noqa: E402
from agent_core.retrieval import walker  # noqa: E402
from skills_system.scripts import _api_common as api_common  # noqa: E402

if not Path(agent.script_dir).resolve().is_relative_to(COPY):
    sys.exit(f"[停下來] 網頁的存檔會寫在 {agent.script_dir}，不是複製的那一份（{COPY}）")
sys.path[1:1] = [str(PROJECT), str(PROJECT / "evals" / "rmf_sim")]
import incidents                           # noqa: E402  錄到的清單照時鐘給（live_fetch）
import sim                                 # noqa: E402  錄下來的資料庫（Recorded）、讀法檔在哪
from evals import browser                  # noqa: E402

SIZE = (1500, 950)
ENV = {"WEB_CONSOLE_MODEL": "gemma4:26b", "AGENT_AUTO": "on"}        # 跟 page_live.py 拍的那幾張一樣（上面那一排寫的模型、自動接續）；deck 叫的時候帶進環境變數
PAGES = (("chat", "對話"), ("checks", "定期檢查"))
TEXT = {"chat": "chatLog.innerText", "checks": "document.getElementById('page-checks').innerText"}
SIDE = "document.getElementById('checks-count').textContent"


def main(run_dir, out, moments):
    rows = [json.loads(x) for x in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    live = [json.loads(x) for x in (run_dir / "api" / "live.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    if not rows or not live:
        sys.exit(f"[停下來] {run_dir} 沒有事件或沒有錄清單（要 incidents.py run 錄的）")
    now, line = [live[0]["at"]], {"it": live[0]}
    cfg = sim.place_cfg()
    topo = json.loads((run_dir / "api" / "before" / f'{sim.route_name(cfg["topology"]["get"])}.json').read_text(encoding="utf-8"))["body"]

    def get(path):
        if path == cfg["topology"]["get"]:
            return topo
        got = line["it"].get(sim.route_name(path)) or {}
        return got.get("body") if got.get("status") == 200 else None
    base = COPY / "skills_system"
    reading = base / sim.SERVICE.relative_to(sim.SKILLS)
    parts, bad = walker.setup(str(base), str(reading))
    if parts is None:
        sys.exit(f"[停下來] 讀法檔的 track 一節：{'；'.join(bad) or '沒有'}")
    clock = lambda: now[0]                                                                       # noqa: E731
    logs = COPY / "logs"
    board = tracking.make(parts, str(logs / "tracking"), sim.Recorded(rows, clock), get, clock)
    svc = api_common.load_services(str(base))[0][reading.name.split(".")[0]]
    c = checks.Checks(svc, "http://replay", str(logs / "checks" / reading.parent.name), fetch=incidents.live_fetch(live, now), clock=clock)
    service = track._service["it"] = track.Service([track.Group(board, parts["db"]["window"].total_seconds() / 3600, parts["flow"]["object"])],
                                                   str(logs / "remind_jobs"), checks=[c], check_auto=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    chrome = browser.chrome_path()
    if chrome is None:
        sys.exit("[停下來] 這台沒有 Chrome（google-chrome、chromium）")
    shots, todo, drawn = [], sorted(moments), set()
    page = browser.Page(chrome, str(COPY / "browser"), *SIZE)
    try:
        page.go(f"http://127.0.0.1:{httpd.server_address[1]}", ready="typeof sendMessage === 'function'")
        steps = [(x["at"], x) for x in live]                 # 錄完之後照最後一份接著走，每秒一步、走到最後一個時間點
        while todo and steps[-1][0] <= todo[-1]:
            steps.append((steps[-1][0] + 1, live[-1]))
        for at, x in steps:
            while todo and todo[0] < at:
                shots.append(shoot(page, service, now, out, len(shots) + 1, todo.pop(0)))
            if not todo:
                break
            now[0], line["it"] = at, x
            service.tick()
            want = told(service)
            if not set(want) <= drawn:                   # 對話裡多了東西：等網頁畫好再走下一秒（重播一秒不等一秒，不等的話網頁兩個讀取誰先讀到誰先畫，順序跟真的不一樣）
                page.until(f"(t => {json.dumps(want, ensure_ascii=False)}.every(w => t.includes(w)))({TEXT['chat']})", timeout=20,
                           what=f"對話裡有 {at} 那時的每一則")
                drawn.update(want)
    finally:
        page.close()
        httpd.shutdown()
        httpd.server_close()
    (out / "shots.json").write_text(json.dumps(shots, ensure_ascii=False, indent=1), encoding="utf-8")


def told(service):
    """伺服器現在要對話裡有的字：定期檢查說了的每一則的第一行。"""
    return [ln["text"].split("\n")[0] for v in service.check_state()["checks"] for ln in v["lines"] if ln["shown"]]


def counts(service):
    """左側「定期檢查」下面那一行該寫的（網頁每 2 秒讀一次；拍之前等它讀到伺服器現在的；件數不算你加的，跟網頁一樣）。"""
    items = [it for c in service.check_state()["checks"] for it in c["items"]]
    return [f"{len(items)} 項・清單上 {sum(len(it['now']) for it in items if not it.get('mine'))} 件"] if items else []


def shoot(page, service, now, out, k, at):
    """停在 at（時鐘停住）：等網頁讀到伺服器那時定期檢查說了的每一則，兩頁各拍一張。"""
    now[0] = at
    check = service.check_state()
    said = told(service)
    got = {"at": at, "time": datetime.fromtimestamp(at).strftime("%H:%M:%S"), "said": said, "pages": {}}
    for name, label in PAGES:
        page.js(f"showPage('{name}'); 1")
        if name == "chat":
            page.until(f"(t => {json.dumps(told(service), ensure_ascii=False)}.every(w => t.includes(w)))({TEXT['chat']})", timeout=20,
                       what=f"對話裡有 {at} 那時的每一則")
            page.until(f"(t => {json.dumps(counts(service), ensure_ascii=False)}.every(w => t.includes(w)))({SIDE})", timeout=20,
                       what=f"左側「定期檢查」寫的是 {at} 那時的項數")
            page.js("chatLog.scrollTop = chatLog.scrollHeight; 1")
        else:
            want = [it["label"] for v in check["checks"] for it in v["items"]]
            page.until(f"(t => {json.dumps(want, ensure_ascii=False)}.every(w => t.includes(w)))({TEXT[name]})", timeout=20,
                       what=f"「{label}」那一頁讀到 {at} 那時的")
        time.sleep(0.5)                                 # 換頁、捲動的動畫走完再拍
        png = page.call("Page.captureScreenshot", format="png")
        path = out / f"{k}_{label}.png"
        path.write_bytes(base64.b64decode(png["data"]))
        got["pages"][label] = {"file": str(path), "text": page.js(TEXT[name])}
    page.js("showPage('chat'); 1")
    return got


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    if any(os.environ.get(k) != v for k, v in ENV.items()):
        sys.exit(f"[停下來] 環境變數要帶 {ENV}（模型與自動接續跟 page_live.py 拍的那幾張一樣）")
    target = Path(sys.argv[2]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    main(Path(sys.argv[1]).resolve(), target, [float(t) for t in sys.argv[3:]])
