"""從這台的 Claude Code 對話紀錄（jsonl）抽出每一次網路搜尋與讀網頁，寫成同一個資料夾的 搜尋紀錄.md（時間、查的字或網址、找到的連結）。
只讀紀錄、不送任何東西出去；摘要不抄（整理過的在 refs.py → README.md）。不是專案的程式。

用法：~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/extract_web.py [紀錄的資料夾或檔案 ...]
沒給就讀 ~/.claude/projects/-home-amr-base（底下的 *.jsonl，含分身的紀錄）。同一次呼叫在紀錄裡出現好幾次只算一次。
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.expanduser("~/.claude/projects/-home-amr-base")
LOCAL = timezone(timedelta(hours=8))
WEB_TOOLS = {"WebSearch", "WebFetch"}
URL = re.compile(r"https?://[^\s)\]>\"'，。、；]+")


def files(paths):
    for p in paths:
        if os.path.isdir(p):
            for root, _, names in os.walk(p):
                for n in sorted(names):
                    if n.endswith(".jsonl"):
                        yield os.path.join(root, n)
        elif p.endswith(".jsonl"):
            yield p


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") if c.get("type") == "text" else text_of(c.get("content")) for c in content if isinstance(c, dict))
    return ""


def calls(paths):
    """{tool_use_id: {ts, tool, query, links}}：WebSearch／WebFetch，與讀網頁的分身（web-fetch）。"""
    uses, results = {}, {}
    for path in files(paths):
        pending = set()
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not ('"WebSearch"' in line or '"WebFetch"' in line or '"web-fetch"' in line or (pending and any(i in line for i in pending))):
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                content = (obj.get("message") or {}).get("content")
                if not isinstance(content, list):
                    continue
                for c in content:
                    if not isinstance(c, dict):
                        continue
                    if c.get("type") == "tool_use":
                        inp = c.get("input") or {}
                        name = c.get("name")
                        if name in WEB_TOOLS or (name == "Agent" and inp.get("subagent_type") == "web-fetch"):
                            uid = c.get("id")
                            pending.add(uid)
                            uses.setdefault(uid, {"ts": obj.get("timestamp", ""), "tool": name,
                                                  "query": inp.get("query") or inp.get("url") or " ".join(URL.findall(inp.get("prompt") or ""))})
                    elif c.get("type") == "tool_result" and c.get("tool_use_id") in pending:
                        pending.discard(c["tool_use_id"])
                        results.setdefault(c["tool_use_id"], text_of(c.get("content")))
    for uid, u in uses.items():
        res = results.get(uid, "")
        m = re.search(r"Links: (\[.*?\])\n", res, re.S)
        links = []
        if m:
            try:
                links = [(x.get("title", ""), x.get("url", "")) for x in json.loads(m.group(1))]
            except ValueError:
                links = re.findall(r'"title":"(.*?)","url":"(.*?)"', m.group(1))
        u["links"] = links
    return uses


def main():
    uses = calls(sys.argv[1:] or [DEFAULT])
    rows, seen = [], set()
    for u in sorted(uses.values(), key=lambda u: u["ts"]):
        when = datetime.fromisoformat(u["ts"].replace("Z", "+00:00")).astimezone(LOCAL) if u["ts"] else None
        sig = (u["tool"], u["query"], when.strftime("%Y-%m-%d %H") if when else "")
        if sig in seen:
            continue
        seen.add(sig)
        rows.append((when, u))
    kind = {"WebSearch": "搜尋", "WebFetch": "讀網頁", "Agent": "讀網頁（分身）"}
    out = ["# 搜尋紀錄：討論時查了什麼", "",
           "> `extract_web.py` 從這台的 Claude Code 對話紀錄抽出來的：每一次網路搜尋與讀網頁的時間（台灣時間）、查的字或網址、找到的連結。",
           "> 查的時候只用一般的字，沒有放專案的內容。整理過的（說了什麼、我們哪裡用到、跟我們比）在 `README.md`。", ""]
    day = None
    for when, u in rows:
        d = when.strftime("%Y-%m-%d") if when else "（沒有時間）"
        if d != day:
            out += ["", f"## {d}", ""]
            day = d
        q = u["query"].replace("|", "｜") or "（沒有寫）"
        out.append(f"- {when.strftime('%H:%M') if when else ''} {kind[u['tool']]}：{q}")
        for title, url in u["links"][:8]:
            out.append(f"  - [{(title or url).replace('[', '［').replace(']', '］')}]({url})")
    out.append("")
    with open(os.path.join(HERE, "搜尋紀錄.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(os.path.join(HERE, "搜尋紀錄.md"), len(rows), "次")


if __name__ == "__main__":
    main()
