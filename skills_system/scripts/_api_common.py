"""通用的唯讀 API 查詢的共用層：登記的服務（skills_system/<領域>/<名稱>.service.json）、參數、位址、HTTP GET、WebSocket 的推送（會回 pong）。

不寫任何一套系統的知識：服務的位址從哪裡來、連不上時怎麼說、有哪些查法，都寫在服務的說明檔（格式見 api_query_cmd.py 的檔頭）。
api_query 經過這裡讀服務：
  REST       只用 GET（http_get_json）
  推送       WebSocket（WsStream：一幀或一段時間；uvicorn 每 20 秒 ping、20 秒內沒有 pong 就斷線，這裡會回 pong）
位址：--url，沒給就用說明檔寫的環境變數、再沒有用說明檔的預設值；沒寫 http:// 自動補上。純標準庫（urllib＋迷你 WebSocket 客戶端）。
說明檔從每個領域的資料夾找；那個目錄（底下一個領域一個資料夾）可以用環境變數 API_SKILLS_DIR 換（自我測試用另一套假的服務，證明程式不綁某一套系統）。
回的錯誤是 ToolError（就是 [ERROR] 的文字，另外帶收據的種類，_receipt_common）：參數、位址、秒數不對 args；連不上、服務回錯、回應不是 JSON env；
等回應逾時 timeout。推送的 WsError 也帶種類（kind）。
"""
import base64
import difflib
import glob
import http.client
import json
import os
import re
import socket
import struct
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _receipt_common import ToolError  # noqa: E402

HTTP_TIMEOUT_SECONDS = 10
WS_TIMEOUT_SECONDS = 6           # 連線＋握手＋第一幀的上限
WS_IDLE_SECONDS = 10             # 收幀途中超過這麼久沒有新的一幀＝服務停止推送
MAX_WATCH_SECONDS = 300          # --watch 的上限（低於 harness 的 600 秒總逾時）
MAX_WS_FRAME_BYTES = 32 * 1024 * 1024
SKILLS_DIR = os.environ.get("API_SKILLS_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE_SUFFIX = ".service.json"


# ---------------------------------------------------------------- 登記的服務
class Service:
    """一個登記的服務：name（說明檔的檔名去掉 .service.json）、spec（說明檔的內容）、title、位址的環境變數與預設值、連不上時怎麼說（how）。"""

    def __init__(self, name, spec):
        self.name, self.spec = name, spec
        self.title = spec.get("title") or name
        url = spec.get("url") or {}
        self.env, self.default, self.how = url.get("env") or "", url.get("default") or "", url.get("how") or ""


def spec_problems(spec):
    """說明檔的格式（給自我測試與載入用）：回傳問題的清單，沒有問題是空的。"""
    out = []
    if not isinstance(spec, dict):
        return ["說明檔要是一個 JSON 物件"]
    for key in ("title", "url", "views"):
        if key not in spec:
            out.append(f"少了 {key}")
    url = spec.get("url") or {}
    for key in ("env", "default", "how"):
        if not str(url.get(key) or "").strip():
            out.append(f"url 少了 {key}")
    for table, t in (spec.get("names") or {}).items():
        missing = [k for k in ("get", "rows", "key", "name") if not t.get(k)]
        if missing:
            out.append(f"名稱表 {table} 少了 {missing}")
    views = spec.get("views") or {}
    for name, v in views.items():
        if "sections" in v:
            missing = [s for s in v["sections"] if s not in views or "sections" in views[s]]
            if missing:
                out.append(f"查法 {name} 的 sections 有不存在（或本身也是 sections）的查法 {missing}")
            elif len({bool(views[s].get("stream")) for s in v["sections"]}) > 1:
                out.append(f"查法 {name} 的 sections 要都是 REST 或都是推送（--watch 才讀得一致）")
            continue
        if not v.get("key") and not v.get("events"):
            out.append(f"查法 {name} 少了 key（每一筆的身分；事件寫 events: true）")
        if bool(v.get("get")) == bool(v.get("stream")):
            out.append(f"查法 {name} 要寫 get（REST 的路徑）或 stream（推送的路徑），只寫一個")
        if v.get("stream") and v["stream"] not in (spec.get("streams") or {}):
            out.append(f"查法 {name} 的 stream {v['stream']} 不在 streams")
        if not v.get("rows"):
            out.append(f"查法 {name} 少了 rows（清單在回應的哪裡）")
        for f in v.get("fields") or []:
            for table in ([f["name"]] if isinstance(f.get("name"), str) else f.get("name") or []):
                if table not in (spec.get("names") or {}):
                    out.append(f"查法 {name} 的欄位 {f.get('path')} 用了沒有的名稱表 {table}")
            if f.get("each") and f["each"] not in (v.get("lookup") or {}):
                out.append(f"查法 {name} 的欄位 {f.get('path')} 用了沒有的對照 {f['each']}")
    return out


def service_files(base=None):
    """每個領域的資料夾裡的說明檔（<領域>/<服務>.service.json）→ {服務的名稱: 路徑}，照名稱排。"""
    found = glob.glob(os.path.join(base or SKILLS_DIR, "*", "*" + SERVICE_SUFFIX))
    return dict(sorted((os.path.basename(p)[:-len(SERVICE_SUFFIX)], p) for p in found))


def load_services(base=None):
    """回傳 ({名稱: Service}, [說明檔的問題])。"""
    services, problems = {}, []
    for name, path in service_files(base).items():
        try:
            with open(path, encoding="utf-8") as f:
                spec = json.load(f)
        except (OSError, ValueError) as e:
            problems.append(f"{name}：讀不到或不是 JSON（{e}）")
            continue
        bad = spec_problems(spec)
        if bad:
            problems.append(f"{name}：" + "；".join(bad))
            continue
        services[name] = Service(name, spec)
    return services, problems


# ---------------------------------------------------------------- 參數
def parse_cli(argv, values=None, flags=(), usage=""):
    """嚴格的參數解析（純函式：不印、不結束程式）。回傳 (位置參數, {選項: 值或 True}, error)。
    values：{選項: 值的說明}，要接一個值；值不能以 -- 開頭（`--select --limit` 回錯，不會把 --limit 當成值吞掉）。
    flags：不接值的選項。也接受 `--選項=值`；同一個選項給兩次回錯。"""
    values = dict(values or {})
    tail = f"\n{usage}" if usage else ""
    pos, opts, i = [], {}, 0
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("--") and len(tok) > 2:
            name, eq, inline = tok.partition("=")
            if name in values:
                if eq:
                    val, i = inline, i + 1
                elif i + 1 >= len(argv):
                    return None, None, ToolError(f"[ERROR] {name} 後面要接{values[name]}。{tail}", "args")
                else:
                    val, i = argv[i + 1], i + 2
                if val.startswith("--"):
                    return None, None, ToolError(f"[ERROR] {name} 後面要接{values[name]}，收到的卻是另一個選項 {val}："
                                                 f"選項的值不能以 -- 開頭（{name} 漏了值？）。{tail}", "args")
                if name in opts:
                    return None, None, ToolError(f"[ERROR] {name} 給了兩次（{opts[name]!r} 與 {val!r}），只能給一次。{tail}", "args")
                opts[name] = val
                continue
            if name in flags and not eq:
                opts[name] = True
                i += 1
                continue
            return None, None, ToolError(f"[ERROR] 不認識的選項 {tok}。{tail}", "args")
        if re.match(r"^-[A-Za-z]", tok):
            return None, None, ToolError(f"[ERROR] 不認識的選項 {tok}（這個技能的選項都是 -- 開頭）。{tail}", "args")
        pos.append(tok)
        i += 1
    return pos, opts, None


def resolve_url(svc, raw=None):
    """--url 的值（沒給就用說明檔的環境變數、再沒有用說明檔的預設值）→ (url, error)。沒寫 http:// 自動補上；去掉結尾的 /。"""
    source = "--url"
    if raw is None:
        raw, source = os.environ.get(svc.env, ""), f"環境變數 {svc.env}"
        if not raw.strip():
            raw, source = svc.default, "說明檔的預設值"
    text = str(raw).strip()
    fix = f"下一步：--url 寫成 http://主機:port（例如 {svc.default}），或修正環境變數 {svc.env}。"
    if not text:
        return None, ToolError(f"[ERROR] {source} 的 {svc.title} 位址是空的。{fix}", "args")
    if "://" not in text:
        text = "http://" + text
    try:
        u = urlparse(text)
        port = u.port
    except ValueError as e:
        return None, ToolError(f"[ERROR] {source} 的 {svc.title} 位址 {raw!r} 不合法（{e}）。{fix}", "args")
    if u.scheme not in ("http", "https") or not u.hostname:
        return None, ToolError(f"[ERROR] {source} 的 {svc.title} 位址 {raw!r} 不合法（要 http://主機:port）。{fix}", "args")
    netloc = u.hostname if ":" not in u.hostname else f"[{u.hostname}]"
    if port:
        netloc += f":{port}"
    return f"{u.scheme}://{netloc}{u.path.rstrip('/')}", None


def parse_seconds(value, name, lo=1, hi=MAX_WATCH_SECONDS):
    """秒數選項：lo～hi 的整數。回傳 (秒, error)。"""
    try:
        val = int(str(value).strip())
    except (TypeError, ValueError):
        return None, ToolError(f"[ERROR] {name} 要接秒數（整數 {lo}～{hi}），收到 {value!r}。", "args")
    if not lo <= val <= hi:
        return None, ToolError(f"[ERROR] {name} 要介於 {lo}～{hi} 秒（上限低於系統總逾時 600 秒），收到 {val}。", "args")
    return val, None


def close_matches(word, candidates, n=3):
    return difflib.get_close_matches(str(word), list(dict.fromkeys(str(c) for c in candidates if c not in (None, ""))), n=n, cutoff=0.6)


def fmt_s(t):
    return f"+{t:.1f}s"


def clip(text, n):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n] + "…"


# ---------------------------------------------------------------- HTTP（只有 GET）
def _unreachable(svc, url, reason):
    return ToolError(f"[ERROR] 連不上 {svc.title} {url}（{reason}）。{svc.how}。下一步：確認它有在跑，或用 --url 位址"
                     f"（環境變數 {svc.env}）指到正確的位址；連不上時不要原樣重試。", "env")


def http_get(svc, base_url, path, timeout=HTTP_TIMEOUT_SECONDS):
    """回傳 (status, text, error)。error 以 [ERROR] 開頭、寫原因與下一步：連線失敗、逾時、對方中途斷線、非 2xx 都接住。"""
    url = base_url.rstrip("/") + path
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace"), None
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", errors="replace")[:500]
        except Exception:   # noqa: BLE001
            detail = ""
        if e.code == 503:
            return e.code, detail, ToolError(f"[ERROR] {svc.title} 回應 HTTP 503：服務還沒就緒（剛啟動）。"
                                             f"下一步：等 5 秒再試一次；還是 503 就請使用者檢查 {svc.title}。{detail}", "env")
        if e.code in (404, 405):
            return e.code, detail, ToolError(f"[ERROR] {svc.title} 回應 HTTP {e.code}：{url} 沒有這個端點（位址指到別的服務，或這個版本沒有它）。"
                                             f"下一步：確認 --url（環境變數 {svc.env}）指的是 {svc.title}；api_query {svc.name} 看這個服務有哪些查詢。{detail}",
                                             "env")
        return e.code, detail, ToolError(f"[ERROR] {svc.title} 回應 HTTP {e.code}：{detail or e.reason}。下一步：稍後再試一次；持續發生請使用者檢查 {svc.title}。",
                                         "env")
    except urllib.error.URLError as e:
        reason = e.reason
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            return None, "", ToolError(f"[ERROR] 等 {svc.title} {url} 回應逾時（{timeout} 秒）：服務可能卡住或網路不通。"
                                       f"下一步：確認 {svc.title} 的狀態（主機能不能連到它）後再試一次。", "timeout")
        if isinstance(reason, ConnectionRefusedError):
            return None, "", _unreachable(svc, url, "連線被拒絕：這個 port 沒有服務在聽")
        if isinstance(reason, socket.gaierror):
            return None, "", _unreachable(svc, url, f"找不到主機：{reason}")
        return None, "", _unreachable(svc, url, reason)
    except (http.client.HTTPException, ConnectionError) as e:
        return None, "", _unreachable(svc, url, f"對方中途關閉連線（{type(e).__name__}）：那個 port 不是 {svc.title}，或服務當掉了")
    except (socket.timeout, TimeoutError):
        return None, "", ToolError(f"[ERROR] 等 {svc.title} {url} 回應逾時（{timeout} 秒）。下一步：確認 {svc.title} 的狀態後再試一次。", "timeout")
    except (OSError, ValueError) as e:
        return None, "", _unreachable(svc, url, f"{type(e).__name__}: {e}")


def http_get_json(svc, base_url, path, timeout=HTTP_TIMEOUT_SECONDS):
    """回傳 (status, data, error)；回應不是 JSON 也是 error。"""
    status, text, err = http_get(svc, base_url, path, timeout=timeout)
    if err:
        return status, None, err
    try:
        return status, json.loads(text or "null"), None
    except ValueError:
        return status, None, ToolError(f"[ERROR] {svc.title} {path} 的回應不是 JSON（{clip(text, 120)}）：位址可能指到別的服務。"
                                       f"下一步：確認 --url（環境變數 {svc.env}）指的是 {svc.title}。", "env")


# ---------------------------------------------------------------- 迷你 WebSocket 客戶端（推送）
class WsError(Exception):
    """推送連不上、斷了：str(e) 是 [ERROR] 的文字，kind 是收據的種類（沒給用文字帶的，再沒有是 env）。"""

    def __init__(self, text, kind=None):
        super().__init__(text)
        self.kind = kind or getattr(text, "kind", None) or "env"


class _WsEnd(Exception):
    pass


def _ws_connect(svc, base_url, path, timeout=WS_TIMEOUT_SECONDS):
    """連線並完成 WebSocket 握手，回傳 (socket, 握手後已收到的資料)；失敗 raise WsError（訊息含原因與下一步）。"""
    u = urlparse(base_url)
    where = f"{base_url}{path}"
    if u.scheme == "https":
        raise WsError("[ERROR] 推送（WebSocket）只支援 http:// 的位址（沒有實作 TLS）。下一步：--url 改用 http:// 位址。", "args")
    host, port = u.hostname or "localhost", u.port or 80
    full_path = (u.path.rstrip("/") + path) or "/"
    key = base64.b64encode(os.urandom(16)).decode()
    handshake = (f"GET {full_path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                 f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode()
    deadline = time.monotonic() + timeout
    try:
        s = socket.create_connection((host, port), timeout=timeout)
    except socket.timeout:
        raise WsError(_unreachable(svc, where, f"{timeout} 秒內連不上")) from None
    except ConnectionRefusedError:
        raise WsError(_unreachable(svc, where, "連線被拒絕：這個 port 沒有服務在聽")) from None
    except OSError as e:
        raise WsError(_unreachable(svc, where, e)) from None
    buf = b""
    try:
        s.sendall(handshake)
        while b"\r\n\r\n" not in buf:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout()
            s.settimeout(remaining)
            chunk = s.recv(4096)
            if not chunk:
                raise WsError(_unreachable(svc, where, f"WebSocket 握手時對方關閉了連線：那個 port 不是 {svc.title}"))
            buf += chunk
            if len(buf) > 65536:
                raise WsError(_unreachable(svc, where, f"握手的回應不是 HTTP：那個 port 不是 {svc.title}"))
    except socket.timeout:
        s.close()
        raise WsError(f"[ERROR] {where} 接受了連線，但 {timeout} 秒內沒有完成 WebSocket 握手：那個 port 不是 {svc.title}，或服務卡住了。"
                      f"下一步：確認 --url（環境變數 {svc.env}）指的是 {svc.title}；位址正確就請使用者檢查 {svc.title}。", "timeout") from None
    except WsError:
        s.close()
        raise
    except OSError as e:
        s.close()
        raise WsError(_unreachable(svc, where, f"握手時連線中斷：{e}")) from None
    head, rest = buf.split(b"\r\n\r\n", 1)
    status_line = head.split(b"\r\n", 1)[0].decode(errors="replace")
    if " 101 " not in f"{status_line} ":
        s.close()
        raise WsError(f"[ERROR] {where} 拒絕 WebSocket 升級（{status_line}）：位址不是 {svc.title}，或這個版本沒有 {path}。"
                      f"下一步：確認 --url（環境變數 {svc.env}）指的是 {svc.title}。")
    return s, rest


def _parse_frame(buf):
    """從 buf 解析一個完整的幀：回傳 ((fin, opcode, payload), 用掉的位元組數)，資料不夠回傳 None。"""
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    fin, opcode, masked, length = bool(b0 & 0x80), b0 & 0x0F, b1 & 0x80, b1 & 0x7F
    off = 2
    if length == 126:
        if len(buf) < 4:
            return None
        length, off = struct.unpack("!H", buf[2:4])[0], 4
    elif length == 127:
        if len(buf) < 10:
            return None
        length, off = struct.unpack("!Q", buf[2:10])[0], 10
    if length > MAX_WS_FRAME_BYTES:
        raise _WsEnd(f"收到超過 {MAX_WS_FRAME_BYTES // 1048576} MB 的幀，不像這個服務的推送")
    mask = b""
    if masked:
        if len(buf) < off + 4:
            return None
        mask, off = buf[off:off + 4], off + 4
    if len(buf) < off + length:
        return None
    payload = buf[off:off + length]
    if masked:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return (fin, opcode, payload), off + length


class WsStream:
    """一條推送的連線：frames() 逐幀產生 (距連線的秒數, JSON 物件)，收到 ping 回 pong（uvicorn 每 20 秒 ping，沒回就在 40 秒左右斷線）；
    結束後 end／end_text() 說明怎麼結束的：first（只要一幀）、duration（收滿要求的秒數）、close（服務關閉連線，close_code）、
    eof（連線中斷）、silent（太久沒有新的一幀）。建立失敗 raise WsError（訊息含原因與下一步）。"""

    def __init__(self, svc, base_url, path, timeout=WS_TIMEOUT_SECONDS):
        self.svc, self.path, self.timeout = svc, path, timeout
        self.sock, self.buf = _ws_connect(svc, base_url, path, timeout)
        self.t0 = time.monotonic()
        self.pings, self.count, self.skipped, self.elapsed = 0, 0, 0, 0.0
        self.end, self.end_detail, self.close_code = None, "", None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _send(self, opcode, payload=b""):
        mask = os.urandom(4)
        n = len(payload)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack("!H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack("!Q", n)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _next_message(self, deadline):
        """下一則文字訊息（bytes）；deadline 到了回傳 None；連線結束 raise _WsEnd。ping 回 pong、pong 忽略、close 回 close。"""
        message = b""
        while True:
            parsed = _parse_frame(self.buf)
            if parsed is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self.sock.settimeout(min(remaining, 1.0))
                try:
                    chunk = self.sock.recv(65536)
                except socket.timeout:
                    continue
                except OSError as e:
                    self.end, self.end_detail = "eof", f"連線中斷（{type(e).__name__}）"
                    raise _WsEnd() from None
                if not chunk:
                    self.end, self.end_detail = "eof", f"{self.svc.title} 那端關閉了 TCP 連線（沒有送 close 幀）"
                    raise _WsEnd()
                self.buf += chunk
                continue
            (fin, opcode, payload), used = parsed
            self.buf = self.buf[used:]
            if opcode == 0x9:                       # ping → pong（同樣的內容）
                self.pings += 1
                try:
                    self._send(0xA, payload)
                except OSError:
                    pass
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x8:
                code = struct.unpack("!H", payload[:2])[0] if len(payload) >= 2 else None
                reason = payload[2:].decode("utf-8", errors="replace") if len(payload) > 2 else ""
                self.close_code = code
                self.end, self.end_detail = "close", f"{self.svc.title} 關閉了連線（close code {code}{'：' + reason if reason else ''}）"
                try:
                    self._send(0x8, payload[:2])
                except OSError:
                    pass
                raise _WsEnd()
            if opcode in (0x1, 0x2, 0x0):
                message += payload
                if fin:
                    if opcode == 0x2:
                        self.skipped += 1
                        message = b""
                        continue
                    return message

    def frames(self, duration=None, idle=WS_IDLE_SECONDS):
        """duration=None：只取第一幀；否則收到 duration 秒。第一幀 timeout 秒內沒來 raise WsError；之後中斷就結束產生。"""
        first_deadline = self.t0 + self.timeout
        end_at = None if duration is None else self.t0 + duration
        last = None
        where = f"{self.svc.title} 的 {self.path}"
        try:
            while True:
                now = time.monotonic()
                if end_at is not None and now >= end_at and self.count:
                    self.end = "duration"
                    return
                if last is None:                    # 第一幀：不管 duration 多短，都等到 timeout
                    deadline = first_deadline
                else:
                    deadline = last + idle if end_at is None else min(last + idle, end_at)
                try:
                    raw = self._next_message(deadline)
                except _WsEnd as e:
                    if str(e):
                        self.end, self.end_detail = "eof", str(e)
                    if not self.count:
                        raise WsError(f"[ERROR] {where} 還沒送出任何一幀就結束了：{self.end_detail}。"
                                      f"下一步：稍等幾秒再試一次；持續發生請使用者檢查 {self.svc.title}。") from None
                    return
                now = time.monotonic()
                self.elapsed = now - self.t0
                if raw is None:
                    if not self.count:
                        raise WsError(f"[ERROR] {where} 接受了連線，但 {self.timeout} 秒內沒有送出任何一幀（推送異常或卡住）。"
                                      f"下一步：稍等幾秒再試一次；持續發生請使用者檢查 {self.svc.title}。", "timeout")
                    if end_at is not None and now >= end_at:
                        self.end = "duration"
                    else:
                        self.end, self.end_detail = "silent", f"{self.svc.title} 超過 {idle} 秒沒有推送新的一幀"
                    return
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    self.skipped += 1
                    continue
                if not isinstance(data, dict):
                    self.skipped += 1
                    continue
                self.count += 1
                last = now
                yield now - self.t0, data
                if duration is None:
                    self.end = "first"
                    return
        finally:
            self.elapsed = time.monotonic() - self.t0

    def end_text(self):
        """提早結束時的說明（正常結束回空字串）。"""
        if self.end in (None, "first", "duration"):
            return ""
        return self.end_detail or self.end

    def close(self):
        if self.sock is None:
            return
        try:
            if self.end not in ("close", "eof"):
                self._send(0x8, struct.pack("!H", 1000))
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
        self.sock = None


def ws_first(svc, base_url, path):
    """讀推送的第一幀，回傳 (data, error)。"""
    try:
        with WsStream(svc, base_url, path) as ws:
            for _, data in ws.frames():
                return data, None
    except WsError as e:
        return None, ToolError(str(e), e.kind)
    return None, ToolError(f"[ERROR] {svc.title} 的 {path} 沒有送出任何一幀。下一步：稍等幾秒再試一次；持續發生請使用者檢查 {svc.title}。", "env")
