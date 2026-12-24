"""CLI 入口：python3 Agent_Runner.py。實作在 agent_core/。"""
from agent_core.common import settings

if __name__ == "__main__":
    note = settings.load()      # 網頁上改過的設定（logs/settings.json）命令列也用
    from agent_core.interface.cli import main
    if note:
        print(note)
    main()
