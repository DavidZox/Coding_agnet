"""Web Console 入口：python3 web_console.py，然後瀏覽器打開 http://127.0.0.1:8765。實作在 web_app/。
python3 web_console.py --check：換主機的檢查——這台主機上要用的每一樣好了沒、沒好怎麼修（agent_core/interface/hostcheck.py；網頁「系統參數」最上面是同一份）。"""
import sys

from agent_core.common import settings

if __name__ == "__main__":
    note = settings.load()      # 網頁上改過的設定先放進環境變數，下面的程式讀的時候才是改過的值
    if note:
        print(note)
    if sys.argv[1:] == ["--check"]:
        from agent_core.interface import hostcheck
        sys.exit(hostcheck.main())
    from web_app.server import main
    main()
