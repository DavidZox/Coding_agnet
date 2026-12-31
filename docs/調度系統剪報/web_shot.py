"""調度系統剪報的網頁截圖（不是專案的程式；deck_data.py 叫它）：照模擬調度系統錄的一次 S1，用真的網頁——web_app 的伺服器與 index.html、
agent_core/background/track.py 的追蹤——照紀錄的時間重播（跟 sim.replay 一樣：資料庫換成錄下來的 sim.Recorded、系統的網頁換成那一秒錄的、時鐘是重播的），
在對話框打「/track <名字>」，停在給的幾個時間點，用無頭的 Chrome（evals/browser.py）拍網頁的對話那一欄。
--remind <時機>（提醒）：那一則列出這個時機時按「提醒我」、拍輸入框上面那一排按鈕、點這個時機；之後的幾張從追蹤那一則拍起。
--say（用說的設；那一次要是 sim.py run s1 --say 錄的）：照錄的時間在對話框打「/remind <那一句>」——AI 那一步換成錄的那一次存的回答
（挑哪一個、理由；程式列的時機要跟錄的對得上，不然停），拍對話裡那一則「對嗎？」與輸入框上面那一排、按「對」；到了另外那一則再拍一張（從追蹤那一則拍起）。

工作目錄要是一份複製的專案（deck_data.py 照 sim.WEB_COPY 複製）：網頁伺服器的存檔（logs/）寫在那一份，不動專案自己的 logs/。
    python -B web_shot.py <那一次的資料夾> <輸出的資料夾> [--remind <時機> | --say] <時間點（epoch 秒）> ...
寫 <輸出的資料夾>/web_<k>.png 與 shots.json（每一張：時間點、伺服器那時給的每一則、網頁上看到的每一則、追蹤那一則下面的提醒那幾行；
--remind 的第一張是那一排按鈕：kind 是 bar，多記按鈕上的字與伺服器列的時機；--say 的第一筆 kind 是 say：兩張圖（對話裡那一則、那一排）、
程式列給 AI 的每一行、按鈕上的字、網頁上那兩則，接著是到了的那一張）。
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
from web_app import server          # noqa: E402  先 import 複製的那一份（agent 的存檔寫在那一份）
from agent_core.background import track  # noqa: E402
from web_app.state import agent            # noqa: E402
from agent_core.background import tracking            # noqa: E402
from agent_core.retrieval import walker  # noqa: E402

if not Path(agent.script_dir).resolve().is_relative_to(COPY):
    sys.exit(f"[停下來] 網頁的存檔會寫在 {agent.script_dir}，不是複製的那一份（{COPY}）")
sys.path[1:1] = [str(PROJECT), str(PROJECT / "evals" / "rmf_sim")]
import sim                                 # noqa: E402  重播用它的（錄下來的資料庫、網頁）
from evals import browser                  # noqa: E402

WIDTH, HEIGHT, SCALE = 1900, 1000, 2       # 寬一點：對話那一欄少折幾行，放進簡報才放得下
ENTRIES = "[...chatLog.querySelectorAll('.entry')].filter(e => e.offsetParent).map(e => e.innerText)"
REMS = "[...chatLog.querySelectorAll('.entry.track .track-remind')].map(r => r.innerText)"
BUTTONS = "[...document.querySelectorAll('#remind-opts button')].map(b => b.textContent)"


def main(run_dir, out, moments, remind=None, say=False):
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    said = (meta.get("tracking_web") or {}).get("reminded") or {} if say else {}
    if say and not ((said.get("card") or {}).get("by") == "AI" and said["card"].get("pick")):
        sys.exit("[停下來] 這一次不是用說的設、叫了 AI 挑到的（要 sim.py run s1 --say 錄的那一次）")
    heard = {}
    if say:
        track._heard = recorded(said, heard)        # AI 那一步：錄的那一次存的回答（不叫模型）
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
    parts, bad = walker.setup(str(base), str(base / sim.SERVICE.relative_to(sim.SKILLS)))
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
    label = next(c for c, f, _ in parts["flow"]["label"] if f)   # 送出那一筆（名字是它的欄位）看得到之後才打「/track」，打一次就開始
    seen = next((v for r, v in zip(board.source.rows, board.source.vis)
                 if r["code"] == label and (r.get("fields") or {}).get("package") == meta["package"]), None)
    if seen is None:
        sys.exit(f"[停下來] 紀錄裡沒有這一包（{meta['package']}）送出的那一筆（流程卡的名字：{label}）")
    shots, todo, started, bar, arrived = [], sorted(moments), False, None, None
    page = browser.Page(chrome, str(COPY / "browser"), WIDTH, HEIGHT)
    try:
        page.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT, deviceScaleFactor=SCALE, mobile=False)   # 放進簡報：兩倍的像素
        page.go(f"http://127.0.0.1:{httpd.server_address[1]}", ready="typeof sendMessage === 'function'")
        for line in lines:
            while todo and todo[0] < line["at"]:
                shots.append(shoot(page, service, now, out, len(shots) + 1, todo.pop(0), from_track=bool(remind)))
            if not todo and (not say or arrived):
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
            if started and say and bar is None and line["at"] >= said["at"]:
                bar = spoken(page, service, now, out, said, heard)
            if bar and say and arrived is None and any(n["kind"] == tracking.REMIND for t in service.state()["trackings"] for n in t.get("notices") or []):
                arrived = shoot(page, service, now, out, len(shots) + 1, line["at"], last=True)
                shots.append(arrived)
        if todo:
            sys.exit(f"[停下來] 時間點在紀錄之後：{todo}")
        if remind and bar is None:
            sys.exit(f"[停下來] 一直沒有列出 {remind} 這個時機")
        if say and arrived is None:
            sys.exit("[停下來] 用說的設了，一直沒有等到那一則提醒" if bar else "[停下來] 一直沒有到錄的那一刻（打「/remind …」的時間）")
    finally:
        page.close()
        httpd.shutdown()
        httpd.server_close()
    (out / "shots.json").write_text(json.dumps(([bar] if bar else []) + shots, ensure_ascii=False, indent=1), encoding="utf-8")


def capture(page, box, path):
    png = page.call("Page.captureScreenshot", format="png", clip={"x": box[0], "y": box[1], "width": box[2], "height": box[3], "scale": 1})
    path.write_bytes(base64.b64decode(png["data"]))


def shoot(page, service, now, out, k, at, from_track=False, last=False):
    """停在 at（時鐘停住）：伺服器那時給的每一則進度與通知，等網頁讀到（每 1 秒讀一次）同一則，拍對話那一欄（from_track：從追蹤那一則拍起；
    last：只拍最後一則）。"""
    now["at"] = at
    views = service.state()["trackings"]
    want = [t["line"] for t in views] + [n["text"] for t in views for n in t.get("notices") or []]
    page.until(f"(texts => {json.dumps(want, ensure_ascii=False)}.every(w => texts.some(x => x.includes(w))))({ENTRIES})", timeout=15,
               what=f"網頁讀到 {at} 那時的每一則")
    top = ("[...chatLog.querySelectorAll('.entry')].filter(e => e.offsetParent).at(-1).getBoundingClientRect().y - 6" if last
           else "[...track.entries.values()][0].div.getBoundingClientRect().y - 6" if from_track else "r.y")
    box = page.js(f"(r => [r.x, {top}, r.width, Math.max(...[...chatLog.querySelectorAll('.entry')].map(e => e.getBoundingClientRect().bottom)) + 10 - ({top})])"
                  "(chatLog.getBoundingClientRect())")                # 對話那一欄，到最後一則的下緣
    path = out / f"web_{k}.png"
    capture(page, box, path)
    return {"at": at, "file": str(path), "lines": want, "page": page.js(ENTRIES), "rem": page.js(REMS), "size": [round(box[2]), round(box[3])]}


def ask(page, service, now, out, key):
    """提醒：按追蹤那一則的「提醒我」→ 等輸入框上面那一排按鈕跟伺服器列的一樣 → 拍那一排 → 點 key 那一個 → 等進度下面「等：…」那一行。"""
    options = next(t["options"] for t in service.state()["trackings"] if t.get("options"))
    text = next(o["text"] for o in options if o["key"] == key)
    page.until("(e => e && e.ask.style.display !== 'none')([...track.entries.values()][0])", timeout=15, what="「提醒我」出現")
    page.js("[...track.entries.values()][0].ask.click(); 1")
    page.until(f"remindBar.classList.contains('show') && JSON.stringify({BUTTONS}) === {json.dumps(json.dumps([o['text'] for o in options], ensure_ascii=False, separators=(',', ':')), ensure_ascii=False)}",
               timeout=15, what="那一排按鈕跟伺服器列的一樣")
    buttons = page.js(BUTTONS)
    box = page.js("(b => { const r = b.getBoundingClientRect(); const right = Math.max(...[...b.children].map(c => c.getBoundingClientRect().right));"
                  " return [r.x - 6, r.y - 6, right + 12 - r.x, r.height + 12]; })(remindBar)")
    path = out / "remind_bar.png"
    capture(page, box, path)
    page.js(f"[...document.querySelectorAll('#remind-opts button')].find(b => b.textContent === {json.dumps(text, ensure_ascii=False)}).click(); 1")
    page.until(f"({REMS}).some(x => x.startsWith({json.dumps('等：' + text, ensure_ascii=False)}))", timeout=15, what="進度下面「等：…」那一行")
    return {"kind": "bar", "at": now["at"], "file": str(path), "buttons": buttons, "options": options, "size": [round(box[2]), round(box[3])]}


def recorded(said, heard):
    """用說的設時 AI 那一步：錄的那一次存的回答——程式列的時機裡剛好一行是錄的那一次挑到的（字一樣）才回它與錄的理由，
    人說的那一句、列的時機不一樣就停（程式改了做法：換新的紀錄）。程式列的每一行記在 heard["lines"]。網頁伺服器交給 AI 那一步的參數跟真的一樣
    （track.Service.ask 叫 heard(said, lines, unused)：unused 是句子裡沒用上的數字，2.308）。"""
    card = said["card"]

    def pick(text, lines, unused=()):
        hits = [k for k, x in enumerate(lines) if x.endswith(card["pick"]["text"])]
        if text != said["said"] or len(hits) != 1:
            sys.exit(f"[停下來] 用說的那一句或程式列的時機跟錄的那一次不一樣：{text}／{lines}／沒用上的數字 {list(unused)}（錄的挑了「{card['pick']['text']}」）")
        heard["lines"] = list(lines)
        return {"pick": hits[0], "none": False, "reason": card["reason"], "model": "錄的那一次", "ms": said.get("ask_ms"), "error": None,
                "system": "", "user": "", "raw": ""}
    return pick


def spoken(page, service, now, out, said, heard):
    """用說的設：對話框打「/remind <那一句>」→ 等對話裡那一則「對嗎？」與輸入框上面那一排（對＋其他還沒到的，跟伺服器給的一樣）
    → 拍兩張（從人打的那一句到「對嗎？」那一則；那一排）→ 按「對」→ 等進度下面「等：…」那一行。"""
    card = said["card"]
    page.js(f"msgBox.value = {json.dumps('/remind ' + said['said'], ensure_ascii=False)}; sendMessage(); 1")
    want = ["對"] + [o["text"] for o in card["others"]]
    try:
        page.until(f"remindBar.classList.contains('show') && JSON.stringify({BUTTONS}) === {json.dumps(json.dumps(want, ensure_ascii=False, separators=(',', ':')), ensure_ascii=False)}",
                   timeout=15, what="「對嗎？」那一排跟錄的一樣")
    except AssertionError:
        shown = page.js(f"remindBar.classList.contains('show') ? {BUTTONS} : null")
        sys.exit(f"[停下來] 「對嗎？」那一排跟錄的不一樣：網頁 {shown}（null 是那一排沒出現）／錄的 {want}")
    typed = json.dumps("/remind " + said["said"], ensure_ascii=False)
    texts = page.js(f"(es => es.slice(es.findLastIndex(e => e.innerText.includes({typed}))).map(e => e.innerText))"
                    "([...chatLog.querySelectorAll('.entry')].filter(e => e.offsetParent))")     # 人打的那一句起（右側的進度不算）
    box = page.js(f"(es => {{ const a = es[es.findLastIndex(e => e.innerText.includes({typed}))].getBoundingClientRect();"
                  " const b = es[es.length - 1].getBoundingClientRect(), r = chatLog.getBoundingClientRect();"
                  " return [r.x, a.y - 6, r.width, b.bottom + 10 - (a.y - 6)]; })([...chatLog.querySelectorAll('.entry')].filter(e => e.offsetParent))")
    capture(page, box, out / "say_card.png")
    bar = page.js("(b => { const r = b.getBoundingClientRect(); const right = Math.max(...[...b.children].map(c => c.getBoundingClientRect().right));"
                  " return [r.x - 6, r.y - 6, right + 12 - r.x, r.height + 12]; })(remindBar)")
    capture(page, bar, out / "say_bar.png")
    head, buttons = page.js("document.getElementById('remind-head').textContent"), page.js(BUTTONS)
    page.js("[...document.querySelectorAll('#remind-opts button')].find(b => b.textContent === '對').click(); 1")
    page.until(f"({REMS}).some(x => x.startsWith({json.dumps('等：' + card['pick']['text'], ensure_ascii=False)}))", timeout=15, what="進度下面「等：…」那一行")
    return {"kind": "say", "at": now["at"], "said": said["said"], "lines": heard.get("lines"), "page": texts, "head": head, "buttons": buttons,
            "files": [str(out / "say_card.png"), str(out / "say_bar.png")], "sizes": [[round(box[2]), round(box[3])], [round(bar[2]), round(bar[3])]]}


if __name__ == "__main__":
    folder = Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    rest = sys.argv[3:]
    key = rest[1] if rest[:1] == ["--remind"] else None
    say = rest[:1] == ["--say"]
    main(Path(sys.argv[1]).expanduser(), folder, [float(x) for x in (rest[2:] if key else rest[1:] if say else rest)], key, say)
