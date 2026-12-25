"""「推來的事件」那一頁（使用者第八十三次之三「這部分可以的話，我希望可以在網頁分頁上也可以看到這個資訊」）：每個放了推來的事件表的領域——
表頭（程式讀的是哪幾欄）、每一列（啟用、類別、哪裡寫錯）、整張的問題、字典裡還沒選的 WARN／ERROR。讀法與檢查在 agent_core/retrieval/pushtable.py，
這裡只整理成網頁要畫的樣子；每一次都重新讀檔（「重新讀取」就是再讀一次，不用重新啟動）。
只能看：要改用 Excel 打開那個檔，存檔之後按「重新讀取」。現在發生的事件與推來幾次，要等背景監看接上（規劃的第 3 段）才有。"""
import os
import time

from agent_core.common.config import PROJECT_ROOT
from agent_core.retrieval import pushtable
from .texts import heading


def view(root=PROJECT_ROOT):
    """→ [{domain, title（領域 SKILLS.md 的第一行）, file（專案裡的相對路徑）, mtime, head, used, rows: [{n, cells, on, category, problems}], problems, unselected}]。"""
    skills, out = os.path.join(root, "skills_system"), []
    for name, t in pushtable.tables(skills):
        out.append({"domain": name, "title": heading(os.path.join(skills, name, "SKILLS.md")) or name, "file": os.path.relpath(t["file"], root),
                    "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.stat(t["file"]).st_mtime)), "head": t["head"], "used": t["used"],
                    "rows": [{k: r[k] for k in ("n", "cells", "on", "category", "problems")} for r in t["rows"]],
                    "problems": t["problems"], "unselected": t["unselected"]})
    return out
