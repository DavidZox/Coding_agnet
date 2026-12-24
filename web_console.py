"""Web Console 入口：python3 web_console.py，然後瀏覽器打開 http://127.0.0.1:8765。
實作在 web_app/。"""
from agent_core.common import settings

if __name__ == "__main__":
    note = settings.load()      # 網頁上改過的設定先放進環境變數，下面的程式讀的時候才是改過的值
    from web_app.server import main
    if note:
        print(note)
    main()
