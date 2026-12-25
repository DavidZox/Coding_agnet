"""「原始文本」那一頁（框架討論紀錄〈先打通〉第 1 段的規則 3）：程式讀的每一份內容的原文，照模組分；只能看。
使用者第六十七次「網頁上我希望有分頁可以看的到目前所有對話手冊 對話知識拓譜等......原始文本」、第六十八次「原始文本的分頁先只能看，要改要到VS Code」。

- 列哪些：人改的那一半（CLAUDE.md〈系統框架〉的「內容」）——skills_system/ 底下除了腳本的每一份、prompts/ 的每一份。照資料夾自己列：
  多一個領域、多一份手冊，這裡不改。分成主 session（對話手冊、對話知識拓樸、領域的清單、技能清單）、每個領域一組（標題照它 SKILLS.md 的第一行）、
  技能說明（tools/）、給 AI 的字（prompts/）。
- Excel（推來的事件表）照每一格的字列出來（sheet_text；讀法 agent_core/common/xlsx.py）。
- 只能看：要看的路徑要跟清單上的一字不差（../ 這種跳出去的、腳本、清單外的都不給）；捷徑不列（指到哪裡都一樣），往下找也不跟著資料夾的捷徑走；沒有寫的路由。
"""
import os
import time

from agent_core.common import xlsx
from agent_core.common.config import CONVERSATION_DIRNAME, DOMAIN_INDEX_NAME, FLOWS_NAME, HANDBOOK_NAME, MAP_NAME, PROJECT_ROOT, PUSHED_NAME
from skills_system.scripts._api_common import SERVICE_SUFFIX

SKIP = {"scripts", "__pycache__"}       # skills_system/ 底下是程式的：不列
TOOLS = "tools"
SKILLS_NAME = "SKILLS.md"
KIND = {HANDBOOK_NAME: "手冊", MAP_NAME: "知識拓樸", FLOWS_NAME: "流程卡", SKILLS_NAME: "技能清單", DOMAIN_INDEX_NAME: "領域的清單", "dictionary.json": "字典",
        PUSHED_NAME: "推來的事件表"}


def _kind(name, conversation=False):
    if name.endswith(SERVICE_SUFFIX):
        return "讀法檔"
    kind = KIND.get(name, "")
    return f"對話{kind}" if conversation and kind in ("手冊", "知識拓樸") else kind


def _files(folder):
    """folder 底下的每一份（往下找；不看 . 開頭的、SKIP、捷徑；os.walk 本來就不跟著資料夾的捷徑走）→ 照路徑排的絕對路徑。"""
    out = []
    for here, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        out += [p for n in names if not n.startswith(".") and not os.path.islink(p := os.path.join(here, n))]
    return sorted(out)


def _entry(root, path, kind, folder):
    """一份 → {path（專案裡的相對路徑）, name（那一組的資料夾裡的相對路徑）, kind（手冊、讀法檔…；組的標題已經說了的空著）, mtime}。"""
    return {"path": os.path.relpath(path, root), "name": os.path.relpath(path, folder), "kind": kind,
            "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.stat(path).st_mtime))}


def heading(path):
    """SKILLS.md 的第一行（# 後面）；沒有就是 None。"""
    try:
        with open(path, encoding="utf-8") as f:
            first = f.readline().strip()
    except OSError:
        return None
    return first.lstrip("#").strip() if first.startswith("#") else None


def listing(root=PROJECT_ROOT):
    """→ [{title, files: [_entry]}]，照模組分。"""
    skills, prompts = os.path.join(root, "skills_system"), os.path.join(root, "prompts")
    top = sorted(n for n in os.listdir(skills) if os.path.isfile(os.path.join(skills, n))) if os.path.isdir(skills) else []
    conv = os.path.join(skills, CONVERSATION_DIRNAME)
    groups = [{"title": "主 session", "files": [_entry(root, p, _kind(os.path.basename(p), True), conv) for p in _files(conv)]
               + [_entry(root, os.path.join(skills, n), _kind(n), skills) for n in top]}]
    for name in sorted(os.listdir(skills)) if os.path.isdir(skills) else []:
        folder = os.path.join(skills, name)
        if not os.path.isdir(folder) or name in SKIP | {TOOLS, CONVERSATION_DIRNAME} or name.startswith("."):
            continue
        title = heading(os.path.join(folder, SKILLS_NAME)) or name
        groups.append({"title": f"領域 {title}", "files": [_entry(root, p, _kind(os.path.basename(p)), folder) for p in _files(folder)]})
    groups.append({"title": "技能說明（一個技能一份）", "files": [_entry(root, p, "", os.path.join(skills, TOOLS)) for p in _files(os.path.join(skills, TOOLS))]})
    groups.append({"title": "給 AI 的字（prompts/）", "files": [_entry(root, p, "", prompts) for p in _files(prompts)]})
    return [g for g in groups if g["files"]]


def read(path, root=PROJECT_ROOT):
    """清單上的那一份 → {path, name, kind, mtime, text}；不在清單上回 None。"""
    hit = next((f for g in listing(root) for f in g["files"] if f["path"] == path), None)
    if hit is None:
        return None
    full = os.path.join(root, path)
    if path.endswith(".xlsx"):
        return {**hit, "text": sheet_text(full)}
    with open(full, encoding="utf-8", errors="replace") as f:
        return {**hit, "text": f.read()}


def sheet_text(path):
    """Excel → 每一張照格子列出來的字（「〈表名〉」，一列一行、格子之間「 ｜ 」；空的列不列）；讀不了照實寫。"""
    try:
        book = xlsx.read(path)
    except (OSError, ValueError) as e:
        return f"（讀不到這個 Excel：{e}）"
    out = ["（Excel：這裡照每一格的字列出來；要改請用 Excel 打開這個檔）"]
    for name, rows in book.items():
        out += ["", f"〈{name}〉"] + [" ｜ ".join(cells) for cells in rows if any(c.strip() for c in cells)]
    return "\n".join(out)
