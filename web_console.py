"""Web Console 入口：python3 web_console.py，然後瀏覽器打開 http://127.0.0.1:8765。實作在 web_app/。
python3 web_console.py --check：換主機的檢查——這台主機上要用的每一樣好了沒、沒好怎麼修（agent_core/interface/hostcheck.py；網頁「系統參數」最上面是同一份）。
python3 web_console.py --setup-db：事件資料庫在這台第一次設定——建唯讀帳號、寫連線設定檔與密碼檔，最後查一次（agent_core/interface/dbsetup.py；先列出要做的事，打「對」才做）。
python3 web_console.py --pack <資料夾>：一整個紀錄資料夾遮掉名稱與位址，做成可以拿給外面看的複本（agent_core/records/pack.py；放在 logs/打包/<時間>/，先看檢查清單再給）。"""
import sys

from agent_core.common import settings

if __name__ == "__main__":
    note = settings.load()      # 網頁上改過的設定先放進環境變數，下面的程式讀的時候才是改過的值
    if note:
        print(note)
    if sys.argv[1:] == ["--check"]:
        from agent_core.interface import hostcheck
        sys.exit(hostcheck.main())
    if sys.argv[1:] == ["--setup-db"]:
        from agent_core.interface import dbsetup
        sys.exit(dbsetup.main())
    if sys.argv[1:2] == ["--pack"]:
        from agent_core.records import pack
        sys.exit(pack.main(sys.argv[2:]))
    from web_app.server import main
    main()
