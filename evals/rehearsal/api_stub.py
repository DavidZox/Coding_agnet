"""演練模擬調度系統的 API（第 28 步，框架討論紀錄第 2 節〈查證用的資料地圖（定案）〉第 0 步）：重播一件事時，用推來那一刻的資源快照
（剪好的資料夾裡的 resources.json）回答 GET /api/resources——查證的 AI 照技能說明問系統的 API（api_query rmf resources／robots／stations／
zones／events）時，演練裡跟上線時一樣問得到。其他端點（即時畫面的 WebSocket、拓樸、API 說明）演練沒有錄，回 404 與說明。只綁 127.0.0.1、空的 port。
"""
import http.server
import json
import os
import threading

PATH = "/api/resources"
SNAPSHOT = "resources.json"
NOT_RECORDED = "演練只錄了推來那一刻的資源監控（GET /api/resources）；這一種沒有錄"


def serve(folder):
    """→ (url, stop)：在另一條執行緒開一個只回這個資料夾快照的服務；stop() 關掉。資料夾沒有快照時 /api/resources 也回 404。"""
    path = os.path.join(folder, SNAPSHOT)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            code, body = 404, json.dumps({"detail": NOT_RECORDED}, ensure_ascii=False).encode("utf-8")
            if self.path.split("?")[0] == PATH and os.path.isfile(path):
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
