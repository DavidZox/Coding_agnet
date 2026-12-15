"""演練模擬調度系統的 API（第 28 步，框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 0 步；設定頁是第 4 節〈補知識拓樸：變更與設定〉的量法）：
重播一件事時，用推來那一刻的資料回答——GET /api/resources（剪好的資料夾裡的 resources.json：資源監控的快照）、GET /api/tuning（tuning.json：
系統參數頁現在的值）、GET /api/auto_dispatch（auto_dispatch.json：自動調度分頁的開關、門檻與固定的點）。查證的 AI 照技能說明與資料地圖問系統的 API
（api_query rmf resources／robots／stations／zones／events、/api/tuning、/api/auto_dispatch）時，演練裡跟上線時一樣問得到；跟真的系統一樣公開
API 說明（/openapi.json，只列這個資料夾錄到的端點）。資料夾裡沒有那一份的端點、其他端點（即時畫面的 WebSocket、拓樸…）演練沒有錄，回 404 與說明。
只綁 127.0.0.1、空的 port。
"""
import http.server
import json
import os
import threading

FILES = {"/api/resources": "resources.json", "/api/tuning": "tuning.json", "/api/auto_dispatch": "auto_dispatch.json"}   # 端點 → 資料夾裡的檔名
SUMMARY = {"/api/resources": "資源監控的快照（車、站、占用、交通管制區、工作項、請求、最近的事件）", "/api/tuning": "系統參數（現在的值）",
           "/api/auto_dispatch": "自動調度的設定（開關、門檻、每台車固定的點）"}
PATH = "/api/resources"
SNAPSHOT = FILES[PATH]
OPENAPI = "/openapi.json"      # 跟真的系統（FastAPI）一樣公開 API 說明：只列這個資料夾錄到的端點（api_query 照它決定路徑能不能查）
NOT_RECORDED = "演練只錄了推來那一刻的資源監控（GET /api/resources）、系統參數（GET /api/tuning）與自動調度的設定（GET /api/auto_dispatch）；這一種沒有錄"


def openapi(folder):
    """這個資料夾錄到的端點寫成 OpenAPI 的 paths（每一個 GET、回 JSON）。"""
    paths = {p: {"get": {"summary": SUMMARY[p], "responses": {"200": {"content": {"application/json": {}}}}}}
             for p, name in FILES.items() if os.path.isfile(os.path.join(folder, name))}
    return {"openapi": "3.1.0", "info": {"title": "fih_rmf_system web_console（演練：推來那一刻錄到的）", "version": "rehearsal"}, "paths": paths}


def serve(folder):
    """→ (url, stop)：在另一條執行緒開一個只回這個資料夾那幾份的服務；stop() 關掉。資料夾沒有那一份時那個端點也回 404。"""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            code, body = 404, json.dumps({"detail": NOT_RECORDED}, ensure_ascii=False).encode("utf-8")
            route = self.path.split("?")[0]
            name = FILES.get(route)
            path = os.path.join(folder, name) if name else ""
            if route == OPENAPI:
                code, body = 200, json.dumps(openapi(folder), ensure_ascii=False).encode("utf-8")
            elif path and os.path.isfile(path):
                with open(path, "rb") as f:
                    code, body = 200, f.read()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):      # 不印每一次的請求
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop():
        server.shutdown()
        server.server_close()
    return f"http://127.0.0.1:{server.server_address[1]}", stop
