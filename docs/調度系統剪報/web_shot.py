"""調度系統剪報的網頁截圖（不是專案的程式；deck_data.py 叫它）：照 12.7 錄的一次 S1，用真的網頁——web_app 的伺服器與 index.html、
web_app/track.py 的追蹤——照紀錄的時間重播（跟 sim.replay 一樣：資料庫換成錄下來的 sim.Recorded、系統的網頁換成那一秒錄的、時鐘是重播的），
在對話框打「/track <名字>」，停在給的幾個時間點，用無頭的 Chrome（evals/browser.py）拍網頁的對話那一欄。
--remind <時機>（提醒，〈st4r〉）：那一則列出這個時機時按「⏰ 提醒我」、拍輸入框上面那一排按鈕、點這個時機；之後的幾張從追蹤那一則拍起。

工作目錄要是一份複製的專案（deck_data.py 照 sim.WEB_COPY 複製）：網頁伺服器的存檔（logs/）寫在那一份，不動專案自己的 logs/。
    python -B web_shot.py <那一次的資料夾> <輸出的資料夾> [--remind <時機>] <時間點（epoch 秒）> ...
寫 <輸出的資料夾>/web_<k>.png 與 shots.json（每一張：時間點、伺服器那時給的每一則、網頁上看到的每一則、追蹤那一則下面的提醒那幾行；
--remind 的第一張是那一排按鈕：kind 是 bar，多記按鈕上的字與伺服器列的時機）。
"""
import base64
import json
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

COPY = Path.cwd().resolve()
PROJECT = Path(__file__).resolve().parents[2]
if COPY == PROJECT or not (COPY / "web_app").is_dir():          # import 網頁之前先看：import 的時候就會建 agent、寫它的 logs/
    sys.exit(f"[停下來] 工作目錄要是一份複製的專案（現在是 {COPY}）")
sys.path.insert(0, str(COPY))
from web_app import server, track          # noqa: E402  先 import 複製的那一份（agent 的存檔寫在那一份）
from web_app.state import agent            # noqa: E402
from agent_core import tracking            # noqa: E402

if not Path(agent.script_dir).resolve().is_relative_to(COPY):
    sys.exit(f"[停下來] 網頁的存檔會寫在 {agent.script_dir}，不是複製的那一份（{COPY}）")
sys.path[1:1] = [str(PROJECT), str(PROJECT / "evals" / "rmf_sim")]
import sim                                 # noqa: E402  重播用 12.7 的（錄下來的資料庫、網頁）
from evals import browser                  # noqa: E402

WIDTH, HEIGHT, SCALE = 1400, 900, 2
ENTRIES = "[...chatLog.querySelectorAll('.entry')].filter(e => e.offsetParent).map(e => e.innerText)"
REMS = "[...chatLog.querySelectorAll('.entry.track .track-remind')].map(r => r.innerText)"
BUTTONS = "[...document.querySelectorAll('#remind-opts button')].map(b => b.textContent)"


def main(run_dir, out, moments, remind=None):
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    cfg = sim.place_cfg()
    rows = [json.loads(x) for x in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    lines = [json.loads(x) for x in (run_dir / "api" / "live.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    topo = json.loads((run_dir / "api" / "before" / f'{sim.route_name(cfg["topology"]["get"])}.json').read_text(encoding="utf-8"))["body"]
    now = {"at": lines[0]["at"], "line": lines[0]}

    def clock():
        return now["at"]

    def get(path):
        if path == cfg["topology"]["get"]:
            return topo
        got = now["line"].get(sim.route_name(path)) or {}
        return got.get("body") if got.get("status") == 200 else None
    base = COPY / "skills_system"
    parts, bad = tracking.setup(str(base), str(base / "services" / sim.SERVICE.name))
    if parts is None:
        sys.exit(f"[停下來] 讀法檔的 track 一節：{'；'.join(bad) or '沒有'}")
    board = tracking.make(parts, str(COPY / "logs" / "tracking"), sim.Recorded(rows, clock), get, clock)
    service = track._service["it"] = track.Service([track.Group(board, parts["db"]["window"].total_seconds() / 3600, parts["flow"]["object"])],
                                                   str(COPY / "logs" / "remind_jobs"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ConsoleHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    chrome = browser.chrome_path()
    if chrome is None:
        sys.exit("[停下來] 這台沒有 Chrome（google-chrome、chromium）")
    label = (parts["flow"]["label"] or [None])[0]        # 送出那一筆（名字在它上面）看得到之後才打「/track」，打一次就開始
    seen = next((v for r, v in zip(board.source.rows, board.source.vis)
                 if r["code"] == label and (r.get("fields") or {}).get("package") == meta["package"]), None)
    if seen is None:
        sys.exit(f"[停下來] 紀錄裡沒有這一包（{meta['package']}）送出的那一筆（流程卡的名字：{label}）")
    shots, todo, started, bar = [], sorted(moments), False, None
    page = browser.Page(chrome, str(COPY / "browser"), WIDTH, HEIGHT)
    try:
        page.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT, deviceScaleFactor=SCALE, mobile=False)   # 放進簡報：兩倍的像素
        page.go(f"http://127.0.0.1:{httpd.server_address[1]}", ready="typeof sendMessage === 'function'")
        for line in lines:
            while todo and todo[0] < line["at"]:
                shots.append(shoot(page, service, now, out, len(shots) + 1, todo.pop(0), from_track=bool(remind)))
            if not todo:
                break
            now.update(at=line["at"], line=line)
            if not started and line["at"] >= seen:
                page.js(f"msgBox.value = {json.dumps('/track ' + meta['document']['task'], ensure_ascii=False)}; sendMessage(); 1")
                page.until("track.entries.size === 1", what="「/track」之後網頁有那一則")
                started = True
            elif started:
                service.tick()
            if started and remind and bar is None and any(o["key"] == remind for t in service.state()["trackings"] for o in t.get("options") or []):
                bar = ask(page, service, now, out, remind)
        if todo:
            sys.exit(f"[停下來] 時間點在紀錄之後：{todo}")
        if remind and bar is None:
            sys.exit(f"[停下來] 一直沒有列出 {remind} 這個時機")
    finally:
        page.close()
        httpd.shutdown()
        httpd.server_close()
    (out / "shots.json").write_text(json.dumps(([bar] if bar else []) + shots, ensure_ascii=False, indent=1), encoding="utf-8")


def capture(page, box, path):
    png = page.call("Page.captureScreenshot", format="png", clip={"x": box[0], "y": box[1], "width": box[2], "height": box[3], "scale": 1})
    path.write_bytes(base64.b64decode(png["data"]))


def shoot(page, service, now, out, k, at, from_track=False):
    """停在 at（時鐘停住）：伺服器那時給的每一則進度與通知，等網頁讀到（每 1 秒讀一次）同一則，拍對話那一欄（from_track：從追蹤那一則拍起）。"""
    now["at"] = at
    views = service.state()["trackings"]
    want = [t["line"] for t in views] + [n["text"] for t in views for n in t.get("notices") or []]
    page.until(f"(texts => {json.dumps(want, ensure_ascii=False)}.every(w => texts.some(x => x.includes(w))))({ENTRIES})", timeout=15,
               what=f"網頁讀到 {at} 那時的每一則")
    top = "[...track.entries.values()][0].div.getBoundingClientRect().y - 6" if from_track else "r.y"
    box = page.js(f"(r => [r.x, {top}, r.width, Math.max(...[...chatLog.querySelectorAll('.entry')].map(e => e.getBoundingClientRect().bottom)) + 10 - ({top})])"
                  "(chatLog.getBoundingClientRect())")                # 對話那一欄，到最後一則的下緣
    path = out / f"web_{k}.png"
    capture(page, box, path)
    return {"at": at, "file": str(path), "lines": want, "page": page.js(ENTRIES), "rem": page.js(REMS), "size": [round(box[2]), round(box[3])]}


def ask(page, service, now, out, key):
    """提醒（〈st4r〉）：按追蹤那一則的「⏰ 提醒我」→ 等輸入框上面那一排按鈕跟伺服器列的一樣 → 拍那一排 → 點 key 那一個 → 等進度下面「⏰ 等」那一行。"""
    options = next(t["options"] for t in service.state()["trackings"] if t.get("options"))
    text = next(o["text"] for o in options if o["key"] == key)
    page.until("(e => e && e.ask.style.display !== 'none')([...track.entries.values()][0])", timeout=15, what="「⏰ 提醒我」出現")
    page.js("[...track.entries.values()][0].ask.click(); 1")
    page.until(f"remindBar.classList.contains('show') && JSON.stringify({BUTTONS}) === {json.dumps(json.dumps([o['text'] for o in options], ensure_ascii=False, separators=(',', ':')), ensure_ascii=False)}",
               timeout=15, what="那一排按鈕跟伺服器列的一樣")
    buttons = page.js(BUTTONS)
    box = page.js("(b => { const r = b.getBoundingClientRect(); const right = Math.max(...[...b.children].map(c => c.getBoundingClientRect().right));"
                  " return [r.x - 6, r.y - 6, right + 12 - r.x, r.height + 12]; })(remindBar)")
    path = out / "remind_bar.png"
    capture(page, box, path)
    page.js(f"[...document.querySelectorAll('#remind-opts button')].find(b => b.textContent === {json.dumps(text, ensure_ascii=False)}).click(); 1")
    page.until(f"({REMS}).some(x => x.startsWith({json.dumps('⏰ 等：' + text, ensure_ascii=False)}))", timeout=15, what="進度下面「⏰ 等」那一行")
    return {"kind": "bar", "at": now["at"], "file": str(path), "buttons": buttons, "options": options, "size": [round(box[2]), round(box[3])]}


if __name__ == "__main__":
    folder = Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    rest = sys.argv[3:]
    key = rest[1] if rest[:1] == ["--remind"] else None
    main(Path(sys.argv[1]).expanduser(), folder, [float(x) for x in (rest[2:] if key else rest)], key)
