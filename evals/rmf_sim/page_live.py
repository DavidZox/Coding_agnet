"""真的網頁走一輪：起一套模擬的調度系統跑 S1，開這份專案的網頁（複製一份，存檔不寫進專案），用無頭的 Chrome 打字、按按鈕，真的模型回答——
設追蹤與提醒（按「對」）、打一個對不到的名字追（照實說、列還沒做完的按鈕，按「都不是」）、輸入框寫一句按「記住」（卡片出來按「存」；之後問到同一包，附在答案下面）、照領域手冊的每一節問一句（sim.TALK_ASKS）、回答到一半按「中止」再接著問、
輸入框上面的狀態列（上下文的 % 跟伺服器算的一樣；點開細項、收起來各拍一張）、等到站與做完的通知、
開「記住的事」「模型」「系統參數」三頁、「原始文本」點一份、走完之後才打開定期檢查（出廠關：之前的不補發，只說一次關著的時候幾件）、
看「定期檢查」那一頁（內建的「要人處理」讀過、不是讀不到）、按〈這台主機〉的「檢查」（模擬開著，每一樣都要好）；
每一步拍一張，收網頁自己丟的錯。看的是人看得到的樣子；調度系統的資料對不對由 sim.py run 量。網頁有丟錯、停不下來、通知沒來、記住的沒有附上、狀態列的 % 跟伺服器不一樣都算失敗（結束碼 1）。

    python3 evals/rmf_sim/page_live.py --model gemma4:26b      # 約 4 分鐘；要 docker、Chrome、Ollama；模擬用完就關
寫 ~/cah_eval/rmf_sim/page/<時間>/：<序號>_<名稱>.png、report.md（每一句多久、回了什麼、網頁的錯）、logs/（那一份網頁的存檔）、server.log。
系統說明簡報的兩張網頁截圖從這裡挑（docs/harness說明/README.md）。"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
import sim  # noqa: E402
from evals import browser  # noqa: E402

SIZE = (1500, 950)                                      # 網頁的大小（像素）：跟人在筆電上看的差不多
FOLLOW = '幫我盯著 S1，第二站到了跟我說'
MISSING = 'S9'                                          # 「/track」對不到的名字（劇本只送 S1）：照實說、列還沒做完的（待辦 #232）
KEEP = 'S1 是急件'                                     # 輸入框寫這一句、按「記住」（對話裡說「記住…」不會記：第一百一十四次）
SLOW, STOP_AFTER = 'S1 為什麼這麼久？', 1.5              # 要想比較久的一句；送出後幾秒按「中止」
IDLE = "sendBtn.textContent === '送出' && !sendBtn.disabled"
NOTICES = "[...chatLog.querySelectorAll('.entry.notice')].map(e => e.innerText)"
ERRORS = ("window.__errs = []; window.addEventListener('error', e => window.__errs.push(`${e.message} @${e.lineno}:${e.colno}`));"
          "window.addEventListener('unhandledrejection', e => window.__errs.push('promise ' + e.reason));")


class Console:
    """那一份網頁：伺服器（複製的專案、另一個 port）與無頭的 Chrome。ask 打一句、等它答完；shot 拍一張；lines 是報告的每一行。"""

    def __init__(self, out: Path, model: str):
        self.out, self.count, self.lines, self.page = out, 0, [], None
        self.copy = Path(tempfile.mkdtemp(prefix='cah_page_'))
        for name in sim.WEB_COPY:
            (shutil.copytree if (sim.SKILLS.parent / name).is_dir() else shutil.copy2)(sim.SKILLS.parent / name, self.copy / name)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = {**os.environ, 'WEB_CONSOLE_HOST': '127.0.0.1', 'WEB_CONSOLE_PORT': str(port), 'WEB_CONSOLE_MODEL': model, 'AGENT_AUTO': 'on',
               'RMF_WEB_CONSOLE_URL': sim.WEB, 'PGSERVICEFILE': str(sim.PG_SERVICE_FILE), 'PGPASSFILE': str(sim.PG_PASS_FILE), 'PYTHONDONTWRITEBYTECODE': '1'}
        self.server = subprocess.Popen([sys.executable, '-B', 'web_console.py'], cwd=self.copy, env=env,
                                       stdout=(out / 'server.log').open('w', encoding='utf-8'), stderr=subprocess.STDOUT)
        self.url = f'http://127.0.0.1:{port}'

    def open(self) -> None:
        sim.wait('網頁開起來', lambda: sim.web_json(self.url + '/api/status'), 60)
        self.page = browser.Page(browser.chrome_path(), str(self.copy / 'browser'), *SIZE)
        self.page.call('Page.enable')                   # 沒有這一句，下面那一段不會裝進去、收不到錯
        self.page.call('Page.addScriptToEvaluateOnNewDocument', source=ERRORS)
        self.page.go(self.url, ready="typeof sendMessage === 'function' && Array.isArray(window.__errs)")

    def note(self, text: str) -> None:
        self.lines.append(f'- {datetime.now():%H:%M:%S} {text}')
        sim.say(self.lines[-1])

    def shot(self, name: str) -> None:
        self.count += 1
        time.sleep(0.5)                                 # 換顏色、捲動的動畫走完再拍
        png = self.page.call('Page.captureScreenshot', format='png')
        (self.out / f'{self.count:02d}_{name}.png').write_bytes(base64.b64decode(png['data']))

    def send(self, text: str) -> None:
        self.page.js(f'msgBox.value = {json.dumps(text, ensure_ascii=False)}; sendBtn.click(); 1')

    def last(self, kind: str) -> str:
        return ' '.join(self.page.js(f"[...chatLog.querySelectorAll('.entry.{kind}')].pop().innerText").split())[:200]

    def ask(self, text: str, name: str) -> None:
        t0 = time.monotonic()
        self.send(text)
        time.sleep(0.3)
        self.page.until(IDLE, timeout=sim.TALK_WAIT, what=text)
        self.note(f'「{text}」{time.monotonic() - t0:.1f} 秒：{self.last("assistant:not(.step)")}')
        self.shot(name)

    def remember(self, text: str, name: str) -> None:
        """輸入框寫 text、按「記住」：另外叫一次 AI 看整段對話整理好的卡片（還沒存）拍一張，按「存」、卡片上寫了存了什麼（對話不多一則）再拍一張。"""
        t0 = time.monotonic()
        self.page.js(f"msgBox.value = {json.dumps(text, ensure_ascii=False)}; document.getElementById('remember-btn').click(); 1")
        self.page.until("[...document.querySelectorAll('.skill-cands button')].some(b => b.textContent === '存')", timeout=sim.TALK_WAIT, what='記住的卡片')
        self.note(f'按「記住」（{text}）{time.monotonic() - t0:.1f} 秒：{self.last("system")}')
        self.shot(f'{name}_卡片')
        self.page.js("[...document.querySelectorAll('.skill-cands button')].find(b => b.textContent === '存').click(); 1")
        done = self.page.until("[...chatLog.querySelectorAll('.mem-done')].map(e => e.innerText).find(t => t.includes('記住了：'))", what='按了存')
        self.note(f'按「存」：{" ".join(done.split())[:200]}')
        self.shot(name)

    def notice(self, word: str, timeout: float) -> None:
        got = self.page.until(f'{NOTICES}.find(x => x.includes({json.dumps(word, ensure_ascii=False)}))', timeout=timeout, what=f'「{word}」的通知')
        self.note(f'通知：{" ".join(got.split())[:200]}')
        self.shot(f'通知_{word}')

    def close(self) -> None:
        if self.page is not None:
            self.page.close()
        self.server.terminate()
        self.server.wait(timeout=30)
        if (self.copy / 'logs').is_dir():
            shutil.copytree(self.copy / 'logs', self.out / 'logs', dirs_exist_ok=True)
        shutil.rmtree(self.copy, ignore_errors=True)


def walk(web: Console, sent: threading.Event) -> list:
    """照順序走一輪 → 網頁丟的錯。"""
    web.ask('你好', '開頭')
    if not sent.wait(300):
        sim.fail('等了 300 秒，S1 的工作包還沒送出')
    time.sleep(2)                                       # 事件寫進資料庫最多約 1 秒
    web.ask(FOLLOW, '追蹤')
    web.page.js("[...document.querySelectorAll('#remind-opts button')].find(b => b.textContent === '對').click(); 1")
    web.page.until("[...chatLog.querySelectorAll('.track-remind.waiting')].length", what='進度下面「等：…」那一行')
    web.shot('按了對')
    web.ask(f'/track {MISSING}', '追蹤_對不到')
    told = web.last('system')
    cands = web.page.js("[...document.querySelectorAll('#track-cands button')].map(b => b.textContent)")
    head = web.page.js("document.getElementById('track-head').textContent")
    if '還沒做完的列在下面' not in told or not any('S1' in c for c in cands) or '還沒做完' not in head:
        sim.fail(f'「/track {MISSING}」要照實說、把還沒做完的 S1 列成按鈕（那一條寫還沒做完的）：{told}｜{head}｜{cands}')
    web.note(f'對不到：{told}；{head}{"、".join(cands)}')
    web.page.js("[...document.querySelectorAll('#track-bar button')].find(b => b.textContent === '都不是').click(); 1")
    web.remember(KEEP, '記住')
    spot = web.page.js("[...chatLog.querySelectorAll('.track-remind')].pop().innerText.match(/\\S+ 號點/)[0]")
    for k, (section, text) in enumerate(sim.TALK_ASKS):
        web.ask(text.replace('{站}', spot), f'{k + 1}_{section}')
        if k == 1:
            web.send(SLOW)
            time.sleep(STOP_AFTER)
            word, t0 = web.page.js('sendBtn.textContent'), time.monotonic()
            web.page.js('sendBtn.click(); 1')
            web.page.until(IDLE, timeout=30, what='中止')
            web.note(f'「{SLOW}」送出後 {STOP_AFTER:g} 秒按「{word}」，{time.monotonic() - t0:.1f} 秒停下來：{web.last("system")}')
            web.shot('中止')
            if word != '中止':
                sim.fail(f'處理中的按鈕要是「中止」，是「{word}」')
    if not web.page.js("[...chatLog.querySelectorAll('.entry.system')].some(e => e.innerText.includes('你請我記住的：「') && e.innerText.includes('急件'))"):
        sim.fail(f'問到 S1 時沒有附上按「記住」存的「{KEEP}」')
    strip(web)
    web.notice('到站', 180)
    web.notice('完成', 180)
    web.page.js('toggleTheme(); 1')
    web.shot('深色')
    web.page.js('toggleTheme(); 1')
    for name, title, ready in (('memory', '記住的事', f"document.body.innerText.includes('說到 S1')"), ('models', '模型', 'inputs().length > 3'), ('params', '系統參數', 'inputs().length > 3')):
        web.page.js(f"showPage('{name}'); 1")
        web.page.until(ready, what=title)
        web.shot(title)
    web.page.js("showPage('texts'); 1")                 # 原始文本：清單照模組分，點對話手冊看全文
    web.page.until("document.querySelectorAll('#text-list .text-file').length > 10", what='原始文本的清單')
    web.page.js("document.querySelector('#text-list .text-file').click(); 1")
    web.page.until("document.getElementById('text-body').textContent.length > 100", what='原始文本的全文')
    web.shot('原始文本')
    web.page.js("showPage('chat'); document.getElementById('checks-switch').click(); 1")     # 定期檢查：走到這裡都關著（出廠）；打開不補發，說一次關著的時候幾件
    said = web.page.until("([...chatLog.querySelectorAll('.entry.system')].find(e => e.innerText.includes('定期檢查打開了')) || {}).innerText",
                          timeout=30, what='定期檢查打開了那一行')
    web.note(f'走完之後打開定期檢查：{said}')
    web.page.js("showPage('checks'); 1")                # 定期檢查那一頁：內建的「要人處理」一張，讀過、不是讀不到
    card = web.page.until("(document.querySelector('#checks-body .check-item') || {}).innerText", timeout=30, what='定期檢查那一頁')
    web.note(f'定期檢查那一頁：{card[:300]}')
    web.shot('定期檢查')
    if '要人處理' not in card or '讀不到' in card or '還沒讀過' in card:
        sim.fail(f'定期檢查那一頁：{card[:300]}')
    web.page.js("showPage('params'); 1")
    web.page.until('inputs().length > 3', what='系統參數')
    web.page.js('checkHost(); 1')                       # 〈這台主機〉（換主機的檢查）：模擬開著，每一樣都要好（選用的 ➖ 不算）
    bad = web.page.until("document.querySelectorAll('#host-rows .host-row').length > 3 && JSON.stringify([...document.querySelectorAll('#host-rows .host-row')]"
                         ".filter(r => r.querySelector('span').textContent === '❌').map(r => r.innerText))", timeout=30, what='這台主機的檢查')
    web.shot('這台主機')
    if json.loads(bad):
        sim.fail(f'這台主機有沒好的：{json.loads(bad)}')
    return web.page.js('window.__errs')


def strip(web: Console) -> None:
    """輸入框上面的狀態列（第一百一十五次）：回合結束後上下文的 % 跟伺服器（/api/status）算的一樣；點上下文打開細項拍一張、收起來拍一張，再打開。"""
    stats = sim.web_json(web.url + '/api/status')
    want = f"{'' if stats['context_exact'] else '約 '}{int(stats['context_tokens'] * 100 / stats['num_ctx'] + 0.5)}%"      # 網頁的 Math.round（.5 進位）
    try:
        web.page.until(f"document.getElementById('ctx-pct').textContent === {json.dumps(want, ensure_ascii=False)}", timeout=5, what='狀態列的 %')
    except AssertionError:
        shown = web.page.js("document.getElementById('ctx-pct').textContent")
        sim.fail(f'狀態列的上下文是 {shown}，伺服器算的是 {want}')
    cells = web.page.js("[...document.querySelectorAll('#status-strip > *')].map(e => e.innerText.trim()).join('｜')")
    web.note(f'狀態列：{cells}（伺服器：上下文 {stats["context_tokens"]} / {stats["num_ctx"]}）')
    web.page.js("document.getElementById('ctx-cell').click(); 1")
    detail = web.page.js("document.getElementById('ctx-detail').innerText")
    web.note(f"狀態列的細項：{' '.join(detail.split())}")
    web.shot('狀態列_細項')
    web.page.js("document.getElementById('ctx-cell').click(); document.getElementById('strip-toggle').click(); 1")
    web.shot('狀態列_收起來')
    web.page.js("document.getElementById('strip-toggle').click(); 1")


def main() -> int:
    parser = argparse.ArgumentParser(description='真的網頁走一輪（模擬的調度系統、真的模型、無頭的 Chrome）')
    parser.add_argument('--model', default='gemma4:26b')
    args = parser.parse_args()
    if browser.chrome_path() is None:
        sim.fail('這台沒有 Chrome（google-chrome、chromium）')
    out = sim.ROOT / 'page' / datetime.now().strftime('%Y%m%d_%H%M%S')
    out.mkdir(parents=True)
    state, sent, errors, stopped = sim.cmd_up(args), threading.Event(), None, ''
    story = threading.Thread(target=sim.s1, args=(state, sent.set), daemon=True)     # 送出之後叫 sent.set（它的回傳是 None：不重建資料庫）
    web = Console(out, args.model)
    try:
        web.open()
        story.start()
        errors = walk(web, sent)
        story.join(timeout=60)
    except (AssertionError, RuntimeError, SystemExit) as e:
        stopped = str(e)
    finally:
        web.close()
        sim.cmd_down(args)
        bad = stopped or (f'網頁丟的錯：{errors}' if errors else '')
        (out / 'report.md').write_text(f'# 真的網頁走一輪：{args.model}\n\n{bad or "都走完，網頁沒有丟錯。"}\n\n' + '\n'.join(web.lines) + '\n', encoding='utf-8')
    sim.say(f'[{"ERROR" if bad else "PASS"}] {bad or f"都走完，網頁沒有丟錯；拍了 {web.count} 張"}（{out}）')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
