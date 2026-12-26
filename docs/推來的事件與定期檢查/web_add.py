"""推來的事件與定期檢查的白話簡報〈定期檢查你加的〉那三張截圖（不是專案的程式）：照 docs/harness說明/web_back.py 把錄好的一段重播進真的網頁
（伺服器、監看、定期檢查都是專案的程式），在第一份錄到的那一秒真的點「＋ 新增一項」，把 deck_data.py 的 MINE 那兩項點出來、存起來
（某個東西的現況：tb1 的電量低於 30；太久沒動：全部還沒做完的工作包——錄的一段只有幾分鐘，1 分鐘、每 5 秒，自訂的那兩格用填的），
存好的要跟 MINE 一樣（不一樣就停）；之後照重播走到給的時間點，拍卡片與對話。收網頁自己丟的錯（跟 evals/rmf_sim/page_live.py 一樣的收法），有就停。
不叫模型、不用 docker。工作目錄要是一份複製的專案（evals/rmf_sim/sim.py 的 WEB_COPY；web_back.py 會檢查），每拍一次先刪掉那一份的 logs/ 與 browser/。
    python -B web_add.py <那一段的資料夾> <輸出的資料夾> <時間點（epoch 秒）>
寫 <輸出的資料夾>/網頁_新增一項.png（存起來之前的表單）、網頁_你加的.png（時間點的「定期檢查」那一頁，捲到你加的兩張）、
網頁_推來時看一次.png（時間點的對話：推來的那一件寫了定期檢查看了的那一行、太久沒動說的那一則）與 shots.json（每一張那時網頁上的字）。
"""
import base64
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "harness說明"))
import web_back  # noqa: E402  先 import：它會檢查工作目錄、從複製的那一份 import 網頁

saved = list(sys.path)
sys.path.insert(0, str(HERE))
import deck_data  # noqa: E402  MINE（簡報的資料照同一份重播）
sys.path[:] = saved

ERRORS = ("window.__errs = []; window.addEventListener('error', e => window.__errs.push(`${e.message} @${e.lineno}:${e.colno}`));"
          "window.addEventListener('unhandledrejection', e => window.__errs.push('promise ' + e.reason));")
KEYS = ("kind", "thing", "which", "field", "below", "every", "minutes", "wake")
CHECKED = ("(s => { const p = checkForm.preview; if (!s || !p || !p.ok) return false;"      # 每點一下核對一次、回來的順序不一定：等最後一次核對的就是表單現在這一份
           " const keys = ['kind', 'thing', 'which', 'every', 'wake', ...(s.kind === 'now' ? ['field', 'below'] : ['minutes'])];"
           " return keys.every(k => JSON.stringify(p.spec[k] ?? null) === JSON.stringify(s[k] ?? null)); })(checkForm.spec)")
_go = web_back.browser.Page.go


def go(self, url, ready="true"):
    """打開網頁之前先裝收錯的那一段（page_live.py 的做法）。"""
    self.call("Page.enable")
    self.call("Page.addScriptToEvaluateOnNewDocument", source=ERRORS)
    return _go(self, url, ready=f"({ready}) && Array.isArray(window.__errs)")


def click(page, scope, text):
    """scope 裡字是 text 的那一個按鈕按一下；找不到、反灰就停。"""
    got = page.js(f"""(t => {{ const b = [...document.querySelectorAll({json.dumps(scope)})].find(b => b.textContent.trim() === t);
      if (!b) return 'missing'; if (b.disabled) return 'disabled'; b.click(); return 'ok'; }})({json.dumps(text, ensure_ascii=False)})""")
    if got != "ok":
        sys.exit(f"[停下來] 按不到「{text}」（{got}）")


def chip_on(page, text):
    page.until(f"(t => [...document.querySelectorAll('#checks-add .chip.on')].some(b => b.textContent.trim() === t))({json.dumps(text, ensure_ascii=False)})",
               timeout=10, what=f"「{text}」選起來")


def number(page, row, value):
    """那一列的自訂那一格填 value（觸發 change，跟人打完字離開一樣）。"""
    got = page.js(f"""(() => {{ const r = [...document.querySelectorAll('#checks-add .row')].find(r => r.querySelector('.name').textContent === {json.dumps(row)});
      const i = r && r.querySelector('input[type=number]'); if (!i) return 'missing';
      i.value = {json.dumps(str(value))}; i.dispatchEvent(new Event('change')); return 'ok'; }})()""")
    if got != "ok":
        sys.exit(f"[停下來] 填不到「{row}」")


def pick(page, sp):
    """表單照 sp 點：看什麼、哪一種東西、哪一個、看哪一樣與什麼時候說（現況）或多久算太久（太久沒動）、多久看一次、系統推來時；每點一下等伺服器核對完。"""
    opts = lambda: page.js("checkForm.opts")                                              # noqa: E731
    kinds = opts()["kinds"]
    click(page, "#checks-add .chip", kinds[sp["kind"]])
    chip_on(page, kinds[sp["kind"]])
    if page.js("checkForm.spec.thing") != sp["thing"]:
        click(page, "#checks-add .chip", sp["thing"])
    chip_on(page, sp["thing"])
    if sp["which"]:
        label = next(x["label"] for x in opts()["roster"] if x["key"] == sp["which"])
        click(page, "#checks-add .chip", label)
        chip_on(page, label)
    if sp["kind"] == "now":
        field = next(f["label"] for f in opts()["fields"] if f["path"] == sp.get("field", ""))
        click(page, "#checks-add .chip", field)
        chip_on(page, field)
        if sp.get("below") is not None:
            click(page, "#checks-add .chip", "低於")
            chip_on(page, "低於")
            number(page, "什麼時候說", sp["below"])
    elif sp["minutes"] in opts()["still_min"]:
        click(page, "#checks-add .chip", f"{sp['minutes']} 分")
    else:
        number(page, "多久算太久", sp["minutes"])
    if sp["every"] in opts()["every"]:
        click(page, "#checks-add .chip", page.js(f"EVERY_TEXT({sp['every']})"))
    else:
        number(page, "多久看一次", sp["every"])
    if bool(page.js("checkForm.spec.wake")) != bool(sp["wake"]):
        page.js("document.querySelector('#checks-add .row label input[type=checkbox]').click(); 1")
    page.until(CHECKED, timeout=10, what="伺服器核對的是現在這一份（程式寫的那一句）")


def shot(page, out, name, top=True):
    if top:
        page.js("document.querySelectorAll('main, .page').forEach(e => e.scrollTop = 0); window.scrollTo(0, 0); 1")
    time.sleep(0.6)                                       # 捲動、重畫走完再拍
    path = out / name
    path.write_bytes(base64.b64decode(page.call("Page.captureScreenshot", format="png")["data"]))
    print(path)
    return str(path)


def shoot(page, service, now, out, k, at):
    """第一個時間點（第一份錄到的那一秒）：點兩項、拍存起來之前的表單；第二個時間點：拍卡片與對話。"""
    now[0] = at
    got = {"at": at, "texts": {}}
    if k == 1:
        page.js("showPage('checks'); 1")
        page.until("document.getElementById('page-checks').innerText.includes('最後一次')", timeout=20, what="定期檢查那一頁")
        for n, sp in enumerate(deck_data.MINE):
            click(page, "#page-checks .page-head button", "＋ 新增一項")
            page.until("!document.getElementById('checks-add').hidden && !!document.querySelector('#checks-add .say')", timeout=10, what="新增一項打開")
            pick(page, sp)
            if n == 0:
                got["texts"]["form"] = page.js("document.getElementById('checks-add').innerText")
                got["form"] = shot(page, out, "網頁_新增一項.png")
            click(page, "#checks-add .chip", "存起來")
            page.until(f"document.getElementById('checks-add').hidden && document.querySelectorAll('#checks-body .check-item').length === {n + 2}",
                       timeout=10, what="存好、多一張")
        added = json.loads((Path.cwd() / "logs" / "checks" / "rmf_dispatch" / "added.json").read_text(encoding="utf-8"))
        want = [{key: sp.get(key, "" if key in ("which", "field") else None) for key in KEYS} for sp in deck_data.MINE]
        if [{key: x[key] for key in KEYS} for x in added] != want:
            sys.exit(f"[停下來] 存好的跟 deck_data.MINE 不一樣：{added}")
    else:
        page.js("showPage('checks'); 1")
        want = [ln["text"].split("\n")[0] for v in service.check_state()["checks"] for ln in v["lines"]]
        page.until(f"(t => {json.dumps(want, ensure_ascii=False)}.every(w => t.includes(w)))(document.getElementById('page-checks').innerText)",
                   timeout=20, what="定期檢查那一頁讀到現在的")
        page.js("document.querySelector('#checks-body .check-item:last-child').scrollIntoView(); 1")
        got["texts"]["checks"] = page.js("document.getElementById('page-checks').innerText")
        got["checks"] = shot(page, out, "網頁_你加的.png", top=False)
        page.js("showPage('chat'); 1")
        page.until(f"(t => {json.dumps(web_back.told(service), ensure_ascii=False)}.every(w => t.includes(w)))(chatLog.innerText)", timeout=20, what="對話讀到現在的")
        page.until("[...document.querySelectorAll('#chat-log .push-looked')].some(e => e.textContent.includes('看了'))", timeout=20, what="卡片上看了的那一行")
        page.js("chatLog.scrollTop = chatLog.scrollHeight; 1")
        got["texts"]["chat"] = page.js("chatLog.innerText")
        got["chat"] = shot(page, out, "網頁_推來時看一次.png", top=False)
    errors = page.js("window.__errs")
    if errors:
        sys.exit(f"[停下來] 網頁丟的錯：{errors}")
    page.js("showPage('chat'); 1")
    return got


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    if any(os.environ.get(k) != v for k, v in web_back.ENV.items()):
        sys.exit(f"[停下來] 環境變數要帶 {web_back.ENV}（跟 web_back.py 拍的那幾張一樣）")
    web_back.browser.Page.go = go
    web_back.shoot = shoot
    run = Path(sys.argv[1]).resolve()
    live = [json.loads(x) for x in (run / "api" / "live.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    target = Path(sys.argv[2]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    web_back.main(run, target, [live[0]["at"], float(sys.argv[3])])
