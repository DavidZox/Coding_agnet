"""網頁使用說明的三張圖（不是專案的程式，評測不會複製它）：沒有模型時的紅條、打「/」的選單、會改東西的先問你。
不用模型、不用 docker：複製一份專案起網頁（OLLAMA_HOST 指到沒有服務的位址），無頭的 Chrome 拍；存檔寫在複製的那一份，拍完整份刪掉。

    ~/aiagent_venv_env/.venv/bin/python -B docs/網頁使用說明/capture.py      # 約 30 秒
寫到同一個資料夾：網頁_沒有模型.png、網頁_斜線選單.png、網頁_先問你.png（1500×950，跟 evals/rmf_sim/page_live.py 拍的一樣大）。
其他的圖從 page_live.py 拍的挑（README.md）。「先問你」那一張：預設只開調度系統（只看不改）不會出現，這裡在複製的那一份打開全部的領域、
在輸入框直接叫寫檔案的技能，拍完按「拒絕」（沒有寫）。
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from evals import browser  # noqa: E402

COPY = ('agent_core', 'skills_system', 'prompts', 'web_app', 'vision', 'web_console.py', 'requirements.txt')   # 跟 evals/rmf_sim/sim.py 的 WEB_COPY 一樣
SIZE = (1500, 950)
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(url, body=None):
    """網頁的一個路由 → 回的 JSON（body 有給是 POST）。"""
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    with OPENER.open(urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'}), timeout=20) as r:
        return json.loads(r.read())


def shot(page, name):
    time.sleep(0.5)                                     # 動畫走完再拍
    png = page.call('Page.captureScreenshot', format='png')
    (HERE / name).write_bytes(base64.b64decode(png['data']))
    print('拍了', HERE / name)


def main():
    chrome = browser.chrome_path()
    if chrome is None:
        sys.exit('這台沒有 Chrome（google-chrome、chromium）')
    tmp = Path(tempfile.mkdtemp(prefix='cah_webdoc_'))
    for name in COPY:
        (shutil.copytree if (ROOT / name).is_dir() else shutil.copy2)(ROOT / name, tmp / name)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    env = {**os.environ, 'WEB_CONSOLE_HOST': '127.0.0.1', 'WEB_CONSOLE_PORT': str(port), 'OLLAMA_HOST': '127.0.0.1:9', 'PYTHONDONTWRITEBYTECODE': '1'}
    server = subprocess.Popen([sys.executable, '-B', 'web_console.py'], cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    page = None
    try:
        for _ in range(300):
            try:
                call(url + '/api/status')
                break
            except OSError:
                time.sleep(0.1)
        page = browser.Page(chrome, str(tmp / 'browser'), *SIZE)
        page.go(url, ready="typeof sendMessage === 'function'")
        page.until("document.getElementById('model-down').classList.contains('show')", timeout=30, what='沒有模型的紅條')
        shot(page, '網頁_沒有模型.png')
        page.js("msgBox.focus(); msgBox.value = '/'; msgBox.dispatchEvent(new Event('input')); 1")
        page.until("document.getElementById('slash-menu').classList.contains('show') && document.querySelectorAll('#slash-menu .slash-item').length > 3",
                   what='「/」的選單')
        shot(page, '網頁_斜線選單.png')
        page.js("msgBox.value = ''; msgBox.dispatchEvent(new Event('input')); 1")
        call(url + '/api/settings', {'AGENT_DOMAINS_ON': 'all'})          # 存在複製的那一份（logs/settings.json），拍完整份刪掉
        page.js("fetch('/api/status').then(r => r.json()).then(updateStatus); 1")
        page.js("msgBox.value = '/file_ops write 說明用.txt --text \"這一行不會寫進去\"'; sendBtn.click(); 1")
        page.until("document.getElementById('guard-bar').classList.contains('show')", timeout=30, what='會改東西的先問你')
        shot(page, '網頁_先問你.png')
        page.js("sendDecision('n'); 1")
        page.until("!document.getElementById('guard-bar').classList.contains('show')", what='按了拒絕')
        if (tmp / '說明用.txt').exists():
            sys.exit('按了拒絕還是寫了檔案')
    finally:
        if page is not None:
            page.close()
        server.terminate()
        server.wait(30)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
