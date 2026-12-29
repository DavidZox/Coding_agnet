"""HTTP 伺服器：路由（/、/api/*、/static/vision/*）、NDJSON 串流（EventStream）與主程式 main()（追蹤的背景在這裡開：track.py）。"""
import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from vision import VisionError
from vision.web import static_file as vision_static_file
from agent_core.interface import hostcheck
from agent_core.common.config import PROJECT_ROOT
from agent_core.records import memory
from agent_core.common import settings
from agent_core.common.stopping import ModelDown, Stopped, model_down
from agent_core.common.turn import after_turn_compression
from . import params, texts
from agent_core.background import track
from .commands import handle_slash_command, SLASH_COMMANDS
from .flows import (
    answer_domain_turn,
    _run_vision_subsession,
    _ui,
    apply_decision,
    build_stats,
    DEFAULT_VISION_PROMPT,
    direct_turn,
    gate_choose_turn,
    gate_turn,
    model_state,
    run_turn,
)
from .state import (
    agent,
    clear_pending,
    lock,
    pending,
    state,
    vision_session,
)


# =========================================================
# 前端頁面（純 HTML / CSS / JS，無外部依賴、可離線使用）
# =========================================================

# 網頁本身（HTML／CSS／JS 都在一個檔案，無外部依賴、可離線使用）放在 static/index.html，啟動時讀一次
HTML_PAGE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html"),
                 encoding="utf-8").read()


# =========================================================
# HTTP Server（純標準庫，無外部依賴）
# =========================================================

class EventStream:
    """取代原本累積用的 events list：介面同樣只有 append()，但每 append
    一筆就立刻以 NDJSON（一行一個 JSON）寫回 HTTP 回應並 flush，讓瀏覽器
    在每次推論／工具執行完成的當下就看到結果，而不是等整回合結束。

    每筆事件後面會順帶推一筆最新 stats，讓 header 的 token 計數也即時更新。

    若使用者中途關掉分頁導致寫入失敗，不往外拋例外，只標記 client_gone
    並靜默略過之後的寫入——讓 run_turn 等流程照原本的方式跑完，Agent 的
    狀態（messages、pending、token 計數）才不會停在半途，跟改成串流前
    「請求一送出，後端一定跑完整回合」的行為一致。
    """

    def __init__(self, handler):
        self._handler = handler
        self.client_gone = False

    def _write(self, payload):
        if self.client_gone:
            return
        try:
            line = json.dumps(payload, ensure_ascii=False) + "\n"
            self._handler.wfile.write(line.encode("utf-8"))
            self._handler.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            self.client_gone = True

    def append(self, event):
        self._write({"type": "event", "event": event})
        self._write({"type": "stats", "stats": build_stats()})

    def error(self, text):
        self._write({"type": "error", "error": text})

    def done(self, **fields):
        self._write({"type": "done", "stats": build_stats(), **fields})


class ConsoleHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # 安靜一點，避免洗版終端機

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw or b"{}")

    def _begin_stream(self):
        """送出串流回應的 header 並回傳 EventStream。不帶 Content-Length，
        以 HTTP/1.0 的「連線關閉」作為回應結尾，瀏覽器的 fetch 會邊收邊給。"""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        return EventStream(self)

    def _finish(self, stream, awaiting_decision):
        """推出最後一行 done：帶前端收尾要用的旗標與最新 stats。"""
        stream.done(
            awaiting_decision=awaiting_decision,
            pending_mode=pending["mode"] if awaiting_decision else None,
        )

    def _finish_turn(self, stream, awaiting_decision):
        """回合真正結束（不在等決策）時的收尾：先做軟水位檢查再送 done。
        AI 的最終回覆事件早已串流到前端，這裡的壓縮不影響使用者看到答案的時間；
        /parallel_cal on 時壓縮在背景執行緒進行，done 會立刻送出。"""
        if not awaiting_decision:
            note = agent.memory_note()      # 這一句說到的東西，使用者請它記住過的（agent_core/records/memory.py）：附在答案下面
            if note:
                stream.append({"channel": "memory", "text": note})
            off = agent.off_note()          # 也說到沒有啟用的領域：那一部分沒有查（agent_core/main_session/gate.py）
            if off:
                stream.append({"channel": "notice", "title": "沒有啟用", "text": off})
            case = agent.case_end()         # 一句話一份（agent_core/records/cases.py）：記一行；有回覆的在下面放 👍／👎
            if case:
                stream.append({"channel": "case", "id": case})
            after_turn_compression(
                agent, state["parallel_cal"],
                lambda text: stream.append({"channel": "system", "text": text}),
            )
        self._finish(stream, awaiting_decision)

    def _stopped(self, stream, down=""):
        """使用者按了中止，或叫不到模型（down 是原因）（agent_core/common/stopping.py）：收好這一回合，寫做到哪裡；在等的決策一起取消，接著可以問下一句。"""
        text = agent.stopped(down)
        clear_pending()
        _ui(stream)                         # 停之前在背景開始的（追蹤、提醒）照樣畫出來：已經做了
        stream.append({"channel": "notice", "title": "叫不到 AI" if down else "中止", "text": text})
        agent.case_end()
        self._finish(stream, False)

    def do_GET(self):
        if self.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/status":
            self._send_json(build_stats())
            return
        if self.path == "/api/model":
            # 叫不叫得到對話用的模型（A①）：網頁每 5 秒讀一次，上面那一條「沒有模型」照它；不進對話的 lock（AI 在回答時照樣讀得到）
            self._send_json({"model": agent.model, "down": model_state(ask=True)})
            return
        if self.path == "/api/commands":
            # 「/」選單的內容：功能開關／指令 + 可以直接叫的技能（direct_catalog：技能索引的分類、有骨架的照領域；每個附用法）
            self._send_json({"commands": SLASH_COMMANDS, "skills": agent.direct_catalog()})
            return
        if self.path == "/api/tracking/state":
            # 📍 追蹤：網頁每 1 秒讀一次（背景在追的、剛走完的；不進對話的 lock，AI 在回答時照樣讀得到）
            self._send_json(track.service().state())
            return
        if self.path == "/api/settings":
            # 「模型」「系統參數」兩頁要畫的（params.py）
            self._send_json(params.view())
            return
        if self.path == "/api/memory":
            self._send_json(memory_view())
            return
        if self.path == "/api/hostcheck":
            # 換主機的檢查（agent_core/interface/hostcheck.py）：「系統參數」最上面〈這台主機〉按了才查；對話用的模型照現在用的（網頁上換了馬上生效）
            rows = hostcheck.run(PROJECT_ROOT, hostcheck.configured(agent.model))
            self._send_json({"rows": rows, "head": hostcheck.summary(rows), "at": time.strftime("%H:%M:%S")})
            return
        if self.path == "/api/checks/state":
            # 定期檢查（agent_core/background/checks.py）：網頁每 2 秒讀一次（每一項、最後一次的結果、對話裡的那幾則、開關；不進對話的 lock）
            self._send_json(track.service().check_state())
            return
        if self.path == "/api/texts":
            # 「原始文本」那一頁（web_app/texts.py）：程式讀的每一份內容的清單，照模組分；只能看
            self._send_json({"groups": texts.listing()})
            return
        if self.path.startswith("/api/text?"):
            from urllib.parse import parse_qs, urlsplit
            got = texts.read((parse_qs(urlsplit(self.path).query).get("path") or [""])[0])
            if got is None:
                self.send_error(404, "not on the list")
                return
            self._send_json(got)
            return
        if self.path.startswith("/api/results/"):
            # 📄 工具結果存檔原文：/api/results/<編號|latest|index|檔名>（純文字；讓使用者點卡片上的編號就能看整份原文）
            from urllib.parse import unquote
            path = agent.result_file_path(unquote(self.path[len("/api/results/"):]))
            if not path:
                self.send_error(404, "no such tool result")
                return
            with open(path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        static = vision_static_file(self.path)
        if static:
            body, content_type = static
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        origin = self.headers.get("Origin")         # 瀏覽器才會帶（是哪一個網站開的頁面）：不是這個網頁自己的不收，不然開到壞的網站，它就能改這裡的設定、下指令
        if origin and origin.split("://", 1)[-1] != self.headers.get("Host"):
            self._send_json({"error": "只有這個網頁自己可以用"}, status=403)
            return
        if self.path.startswith("/api/tracking/"):
            # 📍 追蹤的按鈕：點對到的那一個開始追、停止追蹤、設提醒與取消（不串流、不進對話的 lock）
            try:
                self._send_json(track.action(self.path[len("/api/tracking/"):], self._read_json()))
            except ValueError as e:
                self._send_json({"error": str(e)}, status=404)
            except Exception as e:
                traceback.print_exc()
                self._send_json({"error": f"伺服器處理追蹤時發生錯誤：{e}"}, status=500)
            return
        if self.path == "/api/checks/now":
            # 定期檢查那一頁的「現在看」：{name}，那一項馬上讀一次（程式，不叫 AI）
            self._send_json(track.service().check_now(str(self._read_json().get("name") or "")))
            return
        if self.path.startswith("/api/checks/"):
            # 定期檢查你加的（③b 後半）：options（新增一項的按鈕）、add（新增或改；dry 只核對、取名字與程式寫的那一句）、remove、switch（程式，不叫 AI）
            try:
                self._send_json(track.service().check_change(self.path[len("/api/checks/"):], self._read_json()))
            except ValueError as e:
                self._send_json({"error": str(e)}, status=404)
            return
        if self.path == "/api/settings":
            try:
                self._send_json({"message": params.update(self._read_json()), "settings": params.view()})
            except ValueError as e:
                self._send_json({"error": str(e)}, status=400)
            except Exception as e:
                traceback.print_exc()
                self._send_json({"error": f"伺服器存設定時發生錯誤：{e}"}, status=500)
            return
        if self.path == "/api/memory":
            # 「記住的事」那一頁的「拿掉」：{drop: 編號}
            agent.memory_drop([str(self._read_json().get("drop") or "")])
            self._send_json(memory_view())
            return
        if self.path in ("/api/memory/draft", "/api/memory/save"):
            # 輸入框旁的「記住」（agent_core/main_session/remember.py）：draft {text} → 另外叫一次 AI 看原始紀錄整理成一張卡（還沒存）；save {job, keep, replace}
            # → 卡片上按了「存」（勾了要取代的那幾件）或「取消」。整理時看原始紀錄（AI 回答到一半的那一則還沒寫進去），所以跟對話用同一把 lock：AI 在回答的時候不收
            if not lock.acquire(blocking=False):
                self._send_json({"error": "AI 還在回答，等它答完（或按中止）再按「記住」"}, status=409)
                return
            try:
                data = self._read_json()
                agent.stop_event = threading.Event()        # 這一次的：上一回合按的中止不算到這裡
                if self.path == "/api/memory/draft":
                    self._send_json({"card": agent.memory_draft(str(data.get("text") or ""))})
                else:
                    self._send_json(agent.memory_save(str(data.get("job") or ""), bool(data.get("keep")), [str(x) for x in data.get("replace") or []]))
            except ValueError as e:
                self._send_json({"error": str(e)}, status=400)
            except Stopped:
                self._send_json({"error": "中止了，沒有整理"}, status=409)
            except Exception as e:
                traceback.print_exc()
                self._send_json({"error": f"伺服器處理「記住」時發生錯誤：{e}"}, status=500)
            finally:
                lock.release()
            return
        if self.path == "/api/restart":
            # 存了的設定要重新啟動才用新的值：AI 在回答的時候不做（那一回合拿著對話的 lock）
            if not lock.acquire(blocking=False):
                self._send_json({"error": "AI 還在回答，等它答完（或按中止）再重新啟動"}, status=409)
                return
            self._send_json({"ok": True})
            try:
                restart()
            finally:                                # 換成功就是另一支程式了；走到這裡是沒換成：放開，才還能對話
                lock.release()
            return
        if self.path == "/api/feedback":
            # 👍／👎（待辦 #114）：記在那一句的編號下（不串流、不進對話的 lock、AI 看不到）
            data = self._read_json()
            ok = agent.case_feedback(str(data.get("id") or ""), bool(data.get("good")), str(data.get("text") or ""))
            self._send_json({"ok": True} if ok else {"error": "找不到這一句的紀錄"}, status=200 if ok else 404)
            return
        if self.path == "/api/stop":
            # ⏹ 中止（待辦 #144）：正在做的那一回合拿著對話的 lock，這裡不進 lock、只設旗子，那一回合自己停下來收尾
            agent.stop_event.set()
            self._send_json({"ok": True})
            return
        if self.path.startswith("/api/vision/"):
            self._handle_vision(self.path[len("/api/vision/"):])
            return
        if self.path not in ("/api/send", "/api/decision", "/api/gate"):
            self.send_error(404)
            return
        data = self._read_json()
        with lock:
            agent.stop_event = threading.Event()        # 這一回合的：上一回合按的中止不算到這一回合
            stream = self._begin_stream()
            # ⏳ 執行中的進度（提煉、領域 session、低階執行器）：推到右欄
            agent.progress_callback = lambda text: stream.append({"channel": "progress", "text": text})
            try:
                if self.path == "/api/send":
                    self._handle_send(data, stream)
                elif self.path == "/api/gate":
                    self._handle_gate(data, stream)
                else:
                    self._handle_decision(data, stream)
            except Stopped:
                self._stopped(stream)
            except ModelDown as e:
                self._stopped(stream, str(e))
            except Exception as e:
                # 串流 header 已送出，無法再改 HTTP 狀態碼，改以 error 訊息
                # 告知前端；同時把 traceback 印在伺服器端方便除錯。
                traceback.print_exc()
                stream.error(f"伺服器處理時發生錯誤：{e}")
                self._finish(stream, bool(pending["mode"]))
            finally:
                agent.progress_callback = None

    def _handle_vision(self, action):
        """📷 影像附件的一般 JSON 端點（不串流）。附件狀態在 vision_session 自己的 lock 裡，
        不進 agent 的 lock：擷取畫面（PowerShell）可能要幾秒，不該卡住其他請求。"""
        data = self._read_json()
        try:
            if action == "screens":
                payload = vision_session.screens()
            elif action == "capture":
                payload = vision_session.capture(data.get("screen_index"))
            elif action == "crop":
                payload = vision_session.crop(
                    data.get("x1"), data.get("y1"), data.get("x2"), data.get("y2"),
                    data.get("preview_width"), data.get("preview_height"),
                )
            elif action == "upload":
                payload = vision_session.add_data_url(data.get("data"), data.get("name") or "上傳的影像")
            elif action == "remove":
                payload = vision_session.remove(data.get("id"))
            elif action == "clear":
                payload = vision_session.clear()
            elif action == "status":
                payload = vision_session.status()
            else:
                self.send_error(404)
                return
        except VisionError as e:
            self._send_json({"error": str(e)}, status=400)
            return
        except Exception as e:
            traceback.print_exc()
            self._send_json({"error": f"伺服器處理影像時發生錯誤：{e}"}, status=500)
            return
        self._send_json(payload)

    def _handle_send(self, data, stream):
        message = (data.get("message") or "").strip()

        if pending["mode"] == "domain" and message and not message.startswith("/"):
            # 🗺️ 領域 session 在等使用者確認：這一句就是回答（程式交給領域 session 接回同一步，不經過主模型）
            stream.append({"channel": "chat", "role": "user", "text": message, "tokens": agent.count_tokens(message)})
            self._finish_turn(stream, answer_domain_turn(message, stream))
            return
        if pending["mode"] and not (pending["mode"] == "domain" and message.lower() == "/clear"):
            stream.error("尚有待決策的事項（領域 session 要確認的事請回答或按取消），請先回應再繼續。" if pending["mode"] == "domain"
                         else "尚有待決策的工具結果，請先回應決策再繼續。")
            self._finish(stream, True)
            return

        if not message:
            if vision_session.count() == 0:
                self._finish(stream, False)
                return
            message = DEFAULT_VISION_PROMPT     # 只附圖不打字：用預設提示詞

        if handle_slash_command(message, stream):
            self._finish(stream, False)  # 內建的指令（/skills、/model…）不消耗附件
            return

        got = direct_turn(message, stream)
        if got is not None:
            self._finish(stream, got)    # 「/<技能名> <參數>」：程式直接叫、不叫 AI（〈mc1〉）；要確認的等按鈕；不消耗附件
            return

        # 📷 只有「新任務」才消費附件（指令與直接叫的技能不會）
        attachments = vision_session.take_all_items()

        user_tokens = agent.count_tokens(message)
        agent.total_user_tokens += user_tokens
        stream.append({
            "channel": "chat", "role": "user", "text": message,
            "tokens": user_tokens, "attachments": len(attachments),
        })

        # 有附加影像：先跑獨立視覺 sub-session，把分析結果以文字併入這次的使用者訊息，
        # 主 Agent 拿到的是「原文 + 影像分析」的純文字
        content = _run_vision_subsession(message, attachments, stream) if attachments else message

        # 第一關（agent_core/main_session/gate.py，〈role〉）：記下這句話（任務線，跟 CLI、評測一致）→ 程式先判、AI 從清單挑一種 → 照做法接著做
        self._finish_turn(stream, gate_turn(message, content, stream))

    def _handle_gate(self, data, stream):
        """人按了第一關列的按鈕（不清楚、好幾個都像）：照那一種接著做。"""
        if pending["mode"]:
            stream.error("尚有待決策的事項，請先回應再繼續。")
            self._finish(stream, True)
            return
        self._finish_turn(stream, gate_choose_turn(str(data.get("job") or ""), str(data.get("id") or ""), stream))

    def _handle_decision(self, data, stream):
        action = (data.get("action") or "").strip().lower()

        if not pending["mode"]:
            stream.error("目前沒有待決策的工具結果。")
            self._finish(stream, False)
            return
        if pending["mode"] == "domain":   # 🗺️ 領域 session 的確認關卡：按了是／否（answer）或取消（cancel）
            answer = str(data.get("answer") or "").strip()
            if answer:
                stream.append({"channel": "chat", "role": "user", "text": answer, "tokens": agent.count_tokens(answer)})
            self._finish_turn(stream, answer_domain_turn(answer, stream, cancel=(action == "cancel")))
            return

        outcome = apply_decision(action, stream)   # continue／await／stop（見 flows.apply_decision）
        awaiting = run_turn(stream) if outcome == "continue" else outcome == "await"
        self._finish_turn(stream, awaiting)


def memory_view():
    """「記住的事」那一頁要畫的（新的在前）：{items: [{id, what（要記的事）, said（人寫的原話）, quote: [引用的句子], when, about（說到哪些東西；沒有是每一次都看）,
    how（AI 整理的、AI 看過沒有指著對話照原話存，或存原話與為什麼）, replaced（被取代的：什麼時候、被哪一件；沒有是空的）}], problem: 讀不懂的原因}。"""
    try:
        items = agent.memory_items()
    except ValueError as e:
        return {"items": [], "problem": str(e)}
    whats = {x["id"]: x["what"] for x in items}
    by = lambda x: f"{memory.when(x['replaced_at'])} 被「{whats[x['replaced_by']]}」取代" if x["replaced_by"] in whats else f"{memory.when(x['replaced_at'])} 被取代（取代它的那一件拿掉了）"
    return {"problem": "", "items": [{"id": x["id"], "what": x["what"], "said": x["said"], "quote": [q["text"] for q in x["quote"]], "when": memory.when(x["at"]),
                                      "about": list(dict.fromkeys(a["name"] for a in x["about"])), "how": x["how"], "replaced": by(x) if x.get("replaced_by") else ""}
                                     for x in reversed(items)]}


def restart():
    """整支程式換成新的（同一個行程編號、同一個終端機）：照開始時的指令再跑一次，環境變數用啟動時給的那一份（改過的設定由入口再放進去）。
    現在這段對話沒有了（紀錄都在 logs/）；在追的從存檔接著追。"""
    track.service().end()
    os.execve(sys.executable, [sys.executable, *sys.orig_argv[1:]], settings.START_ENV)


def main():
    host = os.environ.get("WEB_CONSOLE_HOST", "127.0.0.1")
    port = int(os.environ.get("WEB_CONSOLE_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), ConsoleHandler)
    track.service().begin()   # 📍 追蹤的背景：先從存檔接著追，之後每秒讀一次（沒有在追的時候不讀）
    agent.model_check = model_down      # 叫 AI 之前先問叫不叫得到（A①）：叫不到時第一關由程式照手冊列按鈕、網頁上面寫「沒有模型」（測試不接，照舊直接叫）

    print("\n" + "=" * 50)
    print(f"🌐 FIH RMF 調度系統 AI Agent 已啟動: http://{host}:{port}")
    print("按 Ctrl+C 停止。")
    print("=" * 50)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Bye")
        track.service().end()
        server.shutdown()
