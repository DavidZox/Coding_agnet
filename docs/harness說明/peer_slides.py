"""「業界對照」與〈參考資料〉的投影片（build_deck.py 叫它，小工具用 build_deck.py 的）。
資料是 docs/參考資料/refs.py——跟那個資料夾的 README.md（build_index.py 產生）同一份：
- COMPARE 一項一張「業界對照」：各段講到時 build_deck.py 照 key 叫 slide() 先記下來，最後一段〈五、業界對照與參考資料〉照講到的順序產生（make）：左邊我們、中間業界或論文、右邊一樣嗎；
- REFS 是最後〈參考資料〉的清單（refs_section()）：編號點了跳過去，網址可以點。
編號、名稱、網址只寫在 refs.py；這裡只排版。"""
import os
import runpy

M = T = None
R = {}
COL_H = 5.35          # 〈參考資料〉一張兩欄、一欄的高度（吋）：照每一筆估的行數排，排不下換下一欄
COLW = [3.7, 6.0, 2.8]  # 業界對照的表：我們｜業界／論文｜一樣嗎


def load(m):
    """讀 refs.py、核對：編號不重複、對照引用的編號都在、每一筆的主題都在 TOPICS。"""
    global M, T, R
    M, T = m, m.T
    R = runpy.run_path(os.path.join(M.HERE, "..", "參考資料", "refs.py"))
    ids = [r["id"] for r in R["REFS"]]
    topics = {t["key"] for t in R["TOPICS"]}
    bad = [i for i in ids if ids.count(i) > 1] + [r["id"] for r in R["REFS"] if r["topic"] not in topics]
    bad += [f"{c['key']}→{x}" for c in R["COMPARE"] for row in c["rows"] for x in row["refs"] if x not in ids]
    if bad:
        raise SystemExit("[ERROR] docs/參考資料/refs.py：編號重複、主題不在 TOPICS、或對照引用了沒有的編號：" + "、".join(bad))


def ref(rid):
    return next(r for r in R["REFS"] if r["id"] == rid)


def lines_needed(text, w, size):
    mu, _ = M.capacity(w, 10, size, 0.06, 1.05)
    return sum(len(M.wrap(part, mu)) for part in text.split("\n"))


DEFERRED = []        # 各段講到業界也有在做的地方先記代號（slide），最後一段照這個順序一起產生（第一百零八次：使用者要整份簡報的敘述重新排過）


def slide(key):
    """講到業界或論文也有在做的地方：先記下來，最後一段〈五、業界對照與參考資料〉照講到的順序一張一張產生（make）。"""
    if key not in DEFERRED:
        DEFERRED.append(key)


def make(key):
    """一張「業界對照」：表（我們｜業界／論文｜一樣嗎）＋下面這一張用到的資料（編號點了跳到〈參考資料〉）。"""
    c = next((c for c in R["COMPARE"] if c["key"] == key), None)
    if c is None:
        raise SystemExit(f"[ERROR] docs/參考資料/refs.py 的 COMPARE 沒有「{key}」（build_deck.py 要在這裡放一張業界對照）")
    s = M.content("業界對照：" + c["title"], key=("peer", key),
                  sub=c.get("sub") or "左邊是前面講的我們的做法；中間是業界或論文怎麼做（[R..] 是最後〈參考資料〉的編號）；右邊一樣嗎")
    size = 11
    rows = [["我們（前面講的）", "業界／論文怎麼做", "一樣嗎"]]
    heights = [0.32]
    for row in c["rows"]:
        tag = "　" + "".join(f"[{x}]" for x in row["refs"])
        rows.append([row["ours"], [(row["peer"], {}), (tag, {"size": 9, "color": T.ACCENT_1})], row["same"]])
        need = max(lines_needed(row["ours"], COLW[0], size), lines_needed(row["peer"] + tag, COLW[1], size), lines_needed(row["same"], COLW[2], size))
        heights.append(need * size * 1.3 / 72 + 0.12)
    tb = M.table(s, 0.4, 1.45, 12.5, rows, COLW, size=size)
    for i, h in enumerate(heights):
        tb.table.rows[i].height = M.Inches(h)
    y = 1.45 + sum(heights) + 0.15
    used = list(dict.fromkeys(x for row in c["rows"] for x in row["refs"]))
    items = [[(f"[{x}] ", {"size": 9.5, "bold": True, "color": T.ACCENT_1, "link": ("ref", x)}),
              (ref(x)["short"], {"size": 9.5, "color": T.TEXT_2})] for x in used]
    half = (len(items) + 1) // 2
    room = 7.05 - y
    if room < 0.3:
        M.WARN.append(f"〈業界對照：{c['title']}〉表太長，下面的資料放不下（表 {sum(heights):.1f} 吋）")
    for k, part in enumerate((items[:half], items[half:])):
        if part:
            M.text(s, 0.4 + k * 6.3, y, 6.2, max(room, 0.3), part, size=9.5, margin=0.02, after=2, name="資料")
    return s


def overview(per=10):
    """〈業界對照與參考資料〉的第一張：每一張業界對照一句話（點了跳過去）；一張 per 列，多的接下一張（第一百零八次：16 列一張放不下；第一百零九次 18 項，一張 9 列、兩張；第一百二十二次 19 項，一張 10 列、還是兩張）。"""
    pages = [R["COMPARE"][i:i + per] for i in range(0, len(R["COMPARE"]), per)]
    for n, part in enumerate(pages, 1):
        tag = f"（{n}／{len(pages)}）" if len(pages) > 1 else ""
        s = M.content("業界對照一覽" + tag + "：每一塊業界怎麼做、一樣嗎", key="peer_all" if n == 1 else None,
                      sub=f"點左邊跳到那一張；資料一共 {len(R['REFS'])} 份（{R['SPAN']} 討論時查的，後面幾張）；摘要照查的那天讀到的寫，細節以原文為準")
        rows = [["我們的哪一塊", "一句話", "資料"]]
        for c in part:
            used = list(dict.fromkeys(x for row in c["rows"] for x in row["refs"]))
            rows.append([[(c["title"], {"bold": True, "color": T.ACCENT_1})], c["gist"], [(" ".join(used), {"size": 8, "color": T.ACCENT_1})]])
        tb = M.table(s, 0.4, 1.45, 12.5, rows, [3.4, 6.9, 2.2], size=9.5, h_row=min(0.5, 5.0 / len(rows)))   # 10 列時一列 0.45 吋：三行的列會撐高，留給它們
        for k, c in enumerate(part):
            for p in tb.table.cell(k + 1, 0).text_frame.paragraphs:
                for r in p.runs:
                    r.font.underline = True
                    M.LINKS.append((r, ("peer", c["key"])))


def refs_section():
    """最後一段：一覽＋每一張業界對照（照前面講到的順序）＋參考資料（一張兩欄；每一筆：編號、名稱、誰／哪一年／哪一種、網址、用在哪一張）。"""
    M.section_mark("五、業界對照與參考資料")
    M.divider("五、業界對照與參考資料", ["前面講到業界或論文也有在做的地方，對照都集中在這一段：左邊我們、中間業界或論文、右邊一樣嗎",
                                       "第一張是一覽，點了跳到那一張；最後是參考資料的清單",
                                       "資料夾 docs/參考資料/：每一份說了什麼、我們哪裡用到（README.md）、查了什麼（搜尋紀錄.md）"], key="refs")
    overview()
    for key in DEFERRED:
        make(key)
    where = {}
    for c in R["COMPARE"]:
        for row in c["rows"]:
            for x in row["refs"]:
                where.setdefault(x, []).append(c["title"])
    titles = {t["key"]: t["title"] for t in R["TOPICS"]}
    cols, h = [[]], 0.0
    for r in R["REFS"]:
        meta = "，".join(x for x in (r["org"], r["year"], r["kind"]) if x) + (f"；查於 {r['found'][5:]}" if r.get("found") else "") + \
            ("；資料夾有原文" if r.get("copies") else "")
        use = "用在：" + "、".join(dict.fromkeys(where[r["id"]])) if r["id"] in where else "主題：" + titles[r["topic"]]
        need = (lines_needed(f"[{r['id']}] {r['title']}（{meta}）", 6.2, 8.5) * 8.5 + lines_needed(r["url"], 6.2, 7) * 7
                + lines_needed(use, 6.2, 7) * 7) * 1.1 / 72 + 0.03
        if h + need > COL_H and cols[-1]:
            cols.append([])
            h = 0.0
        cols[-1].append((r, meta, use))
        h += need
    pages = [cols[i:i + 2] for i in range(0, len(cols), 2)]
    for k, page in enumerate(pages, 1):
        s = M.content(f"參考資料（{k}/{len(pages)}）", sub="編號｜名稱（誰，哪一年，哪一種；查的那天）｜網址（可以點）｜用在哪一張業界對照（沒有的是只在文件裡用到）")
        for j, col in enumerate(page):
            items = []
            for r, meta, use in col:
                M.TARGET[("ref", r["id"])] = s
                items.append([(f"[{r['id']}] ", {"size": 8.5, "bold": True, "color": T.ACCENT_1}), (r["title"], {"size": 8.5, "bold": True}),
                              (f"（{meta}）", {"size": 7.5, "color": T.TEXT_2})])
                items.append([(r["url"], {"size": 7, "color": T.ACCENT_1, "url": r["url"]})])
                items.append([(use, {"size": 7, "color": T.TEXT_2})])
            M.text(s, 0.4 + j * 6.3, 1.45, 6.2, COL_H + 0.1, items, size=8, margin=0.02, after=0, check=False)
