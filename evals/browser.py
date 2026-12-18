"""評測用：無頭的 Chrome 打開 harness 的網頁，照 DevTools 的通訊協定操作（看網頁上真的長什麼樣、按鈕點了會怎樣）。
不用另外裝套件：websocket 只寫用得到的那一小段（一個分頁、文字的訊框）。這台沒有 Chrome 時 chrome_path() 是 None，用的測試照實寫「略過」。
Chrome 用自己的設定檔資料夾（folder 底下）開、關的時候只關自己開的那一個。"""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import urllib.request

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 只連本機，不走代理


def chrome_path():
    """這台的 Chrome（google-chrome、chromium）→ 路徑；沒有是 None。"""
    return next((p for p in map(shutil.which, ("google-chrome", "chromium", "chromium-browser")) if p), None)


class Page:
    """開一個無頭的 Chrome、連它的第一個分頁：go 開網址、js 執行一段（回傳值）、until 等到一段的值成立、reload、close。"""

    def __init__(self, chrome, folder, width=1400, height=900):
        profile = os.path.join(folder, "chrome_profile")
        self.proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                                      f"--user-data-dir={profile}", "--remote-debugging-port=0", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.sock, self.n = None, 0
        try:
            port = self._port(os.path.join(profile, "DevToolsActivePort"))
            with OPENER.open(f"http://127.0.0.1:{port}/json/list", timeout=10) as r:
                tab = next(t for t in json.load(r) if t["type"] == "page")
            self._connect(tab["webSocketDebuggerUrl"])
            self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)
        except Exception:
            self.close()
            raise

    def _port(self, path, timeout=30):
        """Chrome 開好之後把 DevTools 的 port 寫在設定檔資料夾的 DevToolsActivePort 第一行。"""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Chrome 沒開起來（結束碼 {self.proc.returncode}）")
            try:
                with open(path, encoding="utf-8") as f:
                    port = f.readline().strip()
                if port:
                    return int(port)
            except OSError:
                pass
            time.sleep(0.1)
        raise RuntimeError("Chrome 開了 30 秒還沒有 DevTools 的 port")

    def _connect(self, url):
        host_port, path = url[len("ws://"):].split("/", 1)
        host, port = host_port.rsplit(":", 1)
        self.sock = socket.create_connection((host, int(port)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host_port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            got = self.sock.recv(4096)
            if not got:
                raise RuntimeError("DevTools 的 websocket 沒有回應")
            buf += got
        head, self.rest = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError(f"DevTools 的 websocket 沒接受：{head[:80]!r}")

    def _read(self, k):
        while len(self.rest) < k:
            got = self.sock.recv(65536)
            if not got:
                raise RuntimeError("DevTools 的 websocket 斷了")
            self.rest += got
        out, self.rest = self.rest[:k], self.rest[k:]
        return out

    def _send(self, obj):
        data = json.dumps(obj).encode()
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536
                                else bytes([0x80 | 127]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv(self):
        msg = b""
        while True:
            b1, b2 = self._read(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            msg += self._read(n)
            if b1 & 0x80:
                return json.loads(msg.decode())

    def call(self, method, **params):
        """送一個指令、等它的回覆（中間來的事件不管）→ result。"""
        self.n += 1
        self._send({"id": self.n, "method": method, "params": params})
        while True:
            m = self._recv()
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(f"{method}：{m['error']}")
                return m.get("result", {})

    def js(self, expr):
        """在網頁裡執行一段（可以是 Promise）→ 值；網頁丟錯就丟 RuntimeError。"""
        r = self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description") or r["exceptionDetails"].get("text"))
        return r["result"].get("value")

    def until(self, expr, timeout=10.0, what=""):
        """每 0.1 秒執行一次 expr，值成立（truthy）就回傳；網頁還在載入（丟錯）照樣再試；過了 timeout 秒丟 AssertionError（附最後的值）。"""
        end, last = time.monotonic() + timeout, None
        while True:
            try:
                last = self.js(expr)
                if last:
                    return last
            except RuntimeError as e:
                last = f"（丟錯）{e}"
            if time.monotonic() > end:
                raise AssertionError(f"等了 {timeout:g} 秒，{what or expr[:80]} 沒有成立：{last!r}")
            time.sleep(0.1)

    def go(self, url, ready="true"):
        """開網址，等到新的那一頁載入完、ready 這一段成立（舊的那一頁先做記號，才不會把還沒換掉的舊頁當成載入完）。"""
        self.js("window.__cah_old_page = true")
        self.call("Page.navigate", url=url)
        return self.until(f"!window.__cah_old_page && document.readyState === 'complete' && ({ready})", what="網頁載入完")

    def reload(self, ready="true"):
        """重新整理，等法同 go。"""
        self.js("window.__cah_old_page = true")
        self.call("Page.reload")
        return self.until(f"!window.__cah_old_page && document.readyState === 'complete' && ({ready})", what="網頁重新載入完")

    def close(self):
        """關掉連線與自己開的 Chrome（照 Popen，不用名字找）。"""
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(10)
