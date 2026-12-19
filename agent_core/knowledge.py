"""知識文件的通用讀法（框架討論紀錄第 5 節〈role〉格式統一的那一套，2026-12-19 定的）：給程式讀、也給 AI 看的文件——資料地圖（datamap.py）、
流程卡（flowcards.py）、主 session 的對話手冊（gate.py）——同一種寫法：
- 開頭：OKF 的 frontmatter（`---` 之間，一行一個 `key: value`：type、title、description（一句話）、version）。
- 內文：一件一節（`## 名稱`），每一節幾行「- 標籤：內容」；標籤是哪幾個由每一種文件自己定，寫錯的指出哪一節。需要時一張表（`|` 開頭的列）。
- `# ` 開頭的節是給人看的（寫法），程式不讀。
這裡只有讀；每一種文件自己的標籤與核對寫在它自己的模組。
"""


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


def sections(text, labels):
    """原文 → (開頭, [{name, lines: {標籤: 內容}, rows: [[表的一列的每一格]], bad: [這一節寫錯的地方]}])，照原文的順序。
    「- 」開頭、冒號前不是 labels 裡的標籤（或沒有內容）的行算寫錯，那一行不收。"""
    meta, body = front(text)
    out, cur = [], None
    for ln in body.split("\n"):
        if ln.startswith("## "):
            cur = {"name": ln[3:].strip(), "lines": {}, "rows": [], "bad": []}
            out.append(cur)
        elif ln.startswith("# "):
            cur = None                                             # 給人看的那幾節（寫法）
        elif cur is not None and ln.startswith("- "):
            label, sep, rest = ln[2:].partition("：")
            if sep and label in labels and rest.strip():
                cur["lines"][label] = rest.strip()
            else:
                cur["bad"].append(f"「{ln}」看不懂（寫 - 標籤：內容，標籤是 {'、'.join(labels)}）")
        elif cur is not None and ln.startswith("|"):
            cur["rows"].append([c.strip() for c in ln.strip().strip("|").split("|")])
    return meta, out
