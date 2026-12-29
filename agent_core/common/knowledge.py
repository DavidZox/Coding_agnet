"""知識文件的通用讀法（框架討論紀錄第 5 節〈role〉格式統一的那一套，2026-12-19 定的）：給程式讀、也給 AI 看的文件——資料地圖（datamap.py）、
流程卡（flowcards.py）、主 session 的對話手冊（gate.py）——同一種寫法：
- 開頭：OKF 的 frontmatter（`---` 之間，一行一個 `key: value`：type、title、description（一句話）、version）。
- 內文：一件一節（`## 名稱`），每一節幾行「- 標籤：內容」；標籤是哪幾個由每一種文件自己定，寫錯的指出哪一節。需要時一張表（`|` 開頭的列）。
  一個標籤的內容寫一行；下面縮排的行是給人看的換行，程式不收——只有那一種文件說可以寫好幾行的標籤（sections 的 wrapped：例如手冊的「提示」）
  收下面縮排的行（去掉兩格縮排、換行留著；空行就結束），整段清單搬進來字不變。
- `# ` 開頭的節是給人看的（寫法），程式不讀。
- 放在哪裡（files）：一個領域一個資料夾（skills_system/<領域>/），檔名固定（config 的 HANDBOOK_NAME、MAP_NAME、FLOWS_NAME），程式在每個領域的資料夾
  找同一個檔名；新的領域放一樣的檔名就讀得到（使用者 2026-12-22 同意集中：框架討論紀錄〈領域手冊〉）。主 session 的對話手冊與拓樸也是這樣放
  （skills_system/<CONVERSATION_DIRNAME>/，待辦 #151），但它不是領域，files 不看那個資料夾。
這裡只有讀；每一種文件自己的標籤與核對寫在它自己的模組。
"""
import glob
import os

from .config import CONVERSATION_DIRNAME


def files(base, name):
    """每個領域的資料夾裡叫 name 的那一份 → [(「<領域>/<name>」：寫錯時指出是哪一份, 原文)]，照領域的名稱排；沒有這一份的領域就沒有。
    主 session 的資料夾（CONVERSATION_DIRNAME）不是領域，不算。"""
    out = []
    for path in sorted(glob.glob(os.path.join(base, "*", name))):
        if os.path.basename(os.path.dirname(path)) == CONVERSATION_DIRNAME:
            continue
        with open(path, encoding="utf-8") as f:
            out.append((f"{os.path.basename(os.path.dirname(path))}/{name}", f.read()))
    return out


def front(text):
    """原文 → ({開頭的 key: value}, 內文)。沒有開頭（不是 `---` 起頭、或沒有收尾的 `---`）時開頭是 {}、內文是整份。"""
    if not (text.startswith("---\n") and "\n---\n" in text):
        return {}, text
    head, body = text[4:].split("\n---\n", 1)
    meta = {}
    for ln in head.split("\n"):
        key, sep, value = ln.partition(":")
        if sep and key.strip():
            meta[key.strip()] = value.strip()
    return meta, body


def sections(text, labels, wrapped=()):
    """原文 → (開頭, [{name, lines: {標籤: 內容}, rows: [[表的一列的每一格]], bad: [這一節寫錯的地方]}])，照原文的順序。
    「- 」開頭、冒號前不是 labels 裡的標籤（或沒有內容）的行算寫錯，那一行不收。wrapped 的標籤可以寫好幾行：冒號後面可以空著，
    下面縮排兩格以上的行去掉兩格接在後面（換行留著），到空行或下一個「- 」為止。"""
    meta, body = front(text)
    out, cur, last = [], None, None
    for ln in body.split("\n"):
        if ln.startswith("## "):
            cur, last = {"name": ln[3:].strip(), "lines": {}, "rows": [], "bad": []}, None
            out.append(cur)
        elif ln.startswith("# "):
            cur, last = None, None                                 # 給人看的那幾節（寫法）
        elif cur is not None and ln.startswith("- "):
            label, sep, rest = ln[2:].partition("：")
            last = label if sep and label in wrapped else None
            if sep and label in labels and (rest.strip() or last):
                cur["lines"][label] = rest.strip()
            else:
                cur["bad"].append(f"「{ln}」看不懂（寫 - 標籤：內容，標籤是 {'、'.join(labels)}）")
        elif cur is not None and last and ln.startswith("  ") and ln.strip():
            cur["lines"][last] = (cur["lines"][last] + "\n" + ln[2:].rstrip()).strip("\n")
        elif cur is not None and ln.startswith("|"):
            cur["rows"].append([c.strip() for c in ln.strip().strip("|").split("|")])
        elif not ln.strip():
            last = None
    return meta, out
