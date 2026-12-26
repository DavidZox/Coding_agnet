"""「推來的事件」那一頁（使用者第八十三次之三「這部分可以的話，我希望可以在網頁分頁上也可以看到這個資訊」）：每個放了推來的事件表的領域——
表頭（程式讀的是哪幾欄）、每一列（啟用、類別、哪裡寫錯、今天推來幾次）、整張的問題、字典裡還沒選的 WARN／ERROR，加上背景監看（agent_core/background/watch.py）
現在的與今天結束的每一件。讀法與檢查在 agent_core/retrieval/pushtable.py，這裡只整理成網頁要畫的樣子；每一次都重新讀檔（「重新讀取」就是再讀一次，不用重新啟動）。
只能看：要改用 Excel 打開那個檔，存檔之後按「重新讀取」（背景監看每一圈看檔案改了沒，改了也重新讀）。"""
import os
import time

from agent_core.background import watch
from agent_core.common.config import PROJECT_ROOT
from agent_core.retrieval import pushtable
from .texts import heading


def view(root=PROJECT_ROOT, live=None):
    """→ [{domain, title（領域 SKILLS.md 的第一行）, file（專案裡的相對路徑）, mtime, head, used, rows: [{n, cells, on, category, problems, key（記次數的鍵）}],
    problems, unselected, live（那個領域的監看：Watch.view；沒有在看是 None）}]。live：{領域: Watch.view}。"""
    skills, out = os.path.join(root, "skills_system"), []
    for name, t in pushtable.tables(skills):
        out.append({"domain": name, "title": heading(os.path.join(skills, name, "SKILLS.md")) or name, "file": os.path.relpath(t["file"], root),
                    "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.stat(t["file"]).st_mtime)), "head": t["head"], "used": t["used"],
                    "rows": [dict({k: r[k] for k in ("n", "cells", "on", "category", "problems")}, key=watch.key(r)) for r in t["rows"]],
                    "problems": t["problems"], "unselected": t["unselected"], "live": (live or {}).get(name)})
    return out
