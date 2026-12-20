"""照 refs.py 重寫同一個資料夾的 README.md（一覽、簡報裡的每一張業界對照、照主題的清單、怎麼更新）。不是專案的程式。

用法：~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/build_index.py
編號、名稱、網址、摘要只寫在 refs.py；簡報（docs/harness說明/peer_slides.py）讀同一份。
"""
import os
import runpy

HERE = os.path.dirname(os.path.abspath(__file__))


def cell(text):
    return str(text).replace("|", "｜").replace("\n", "<br>")


def links(ids):
    """編號點了跳到清單的那一筆（清單每一列有同名的錨點）。"""
    return "、".join(f"[{i}](#{i})" for i in ids)


def main():
    r = runpy.run_path(os.path.join(HERE, "refs.py"))
    topics, refs, compare = r["TOPICS"], r["REFS"], r["COMPARE"]
    ids = [x["id"] for x in refs]
    keys = {t["key"] for t in topics}
    bad = [i for i in ids if ids.count(i) > 1] + [x["id"] for x in refs if x["topic"] not in keys]
    bad += [f"{c['key']}→{i}" for c in compare for row in c["rows"] for i in row["refs"] if i not in ids]
    if bad:
        raise SystemExit("[ERROR] refs.py：編號重複、主題不在 TOPICS、或對照引用了沒有的編號：" + "、".join(bad))
    used_in = {}
    for c in compare:
        for row in c["rows"]:
            for i in row["refs"]:
                used_in.setdefault(i, []).append(c["title"])
    out = [
        "# 參考資料：業界的做法與論文",
        "",
        f"> 我們討論時查過的業界資料與論文（{r['SPAN']}，{len(refs)} 份），跟我們的做法對照。資料寫在 `refs.py`；這一頁由 `build_index.py`",
        "> 照它產生，不要手改。簡報 `docs/harness說明/harness系統說明.pptx` 的「業界對照」與最後的〈參考資料〉讀同一份；每一次查了什麼在",
        "> `搜尋紀錄.md`（`extract_web.py` 從對話紀錄抽出來的）。",
        "> 摘要照查的那天讀到的寫（搜尋結果與網頁），細節以原文為準；廠商的部落格多半是行銷、沒有獨立驗證；查的時候只用一般的字，沒有放專案的內容。",
        "> 「要注意」是整理時沒把握的地方（只看了摘要、廠商自己說的、出處對不上…）。",
        "> 以前放過的：`docs/手冊優先/`（12-07～12-17：〈04_業界與論文〉與 RCACopilot 的 PDF，全文在 git bbcfd1d）、`報告_框架還是模型/`",
        "> （12-11 的報告，git 557077b），12-17 整理 repo 時濃縮進規劃書附錄 A、B 後刪掉；它們引用的資料都在這份清單裡。",
        "",
        "## 一覽：我們的每一塊、業界或論文怎麼做、一樣嗎",
        "",
        "| 我們的哪一塊 | 一句話 | 簡報 | 資料 |",
        "|---|---|---|---|",
    ]
    for c in compare:
        used = list(dict.fromkeys(i for row in c["rows"] for i in row["refs"]))
        out.append(f"| [{cell(c['title'])}](#{c['key']}) | {cell(c['gist'])} | {cell(c['where'])} | {links(used)} |")
    out += ["", "## 對照（簡報裡的每一張「業界對照」）", ""]
    for c in compare:
        out += [f'<a id="{c["key"]}"></a>', f"### {c['title']}（簡報：{c['where']}）", "", "| 我們 | 業界／論文怎麼做 | 一樣嗎 |", "|---|---|---|"]
        for row in c["rows"]:
            out.append(f"| {cell(row['ours'])} | {cell(row['peer'])}（{links(row['refs'])}） | {cell(row['same'])} |")
        out.append("")
    out += ["## 清單（照主題）", ""]
    for n, t in enumerate(topics, 1):
        rows = [x for x in refs if x["topic"] == t["key"]]
        if not rows:
            continue
        out += [f"### {n}. {t['title']}（{len(rows)} 份）", "", "| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |", "|---|---|---|---|"]
        for x in rows:
            meta = "，".join(v for v in (x["org"], x["year"], x["kind"]) if v) + (f"；查於 {x['found']}" if x.get("found") else "")
            ours = x["ours"] + (f"（簡報：{'、'.join(dict.fromkeys(used_in[x['id']]))}）" if x["id"] in used_in else "")
            more = "".join(f"<br>另見：<{u}>" for u in x.get("more", []))
            says = x["says"] + (f"<br>要注意：{x['note']}" if x.get("note") else "")
            out.append(f"| <a id=\"{x['id']}\"></a>{x['id']} | [{cell(x['title'])}]({x['url']})<br>{cell(meta)}{more} | {cell(says)} | {cell(ours)} |")
        out.append("")
    out += [
        "## 怎麼更新",
        "",
        "1. 查了新的：在 `refs.py` 的 `REFS` 加一筆（編號接著排，舊的編號不要改——簡報與文件照編號引用）；「說了什麼」只寫原文有的，沒把握的寫在 note。",
        "   要放進簡報的對照寫在 `COMPARE`（一項一張；放在哪一張後面由 `docs/harness說明/build_deck.py` 照 key 叫）。",
        "2. 重寫這一頁：`~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/build_index.py`",
        "3. 重產簡報：`docs/harness說明/README.md`〈重產〉的 2、3。",
        "4. 搜尋紀錄：`~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/extract_web.py`（讀這台的 Claude Code 對話紀錄；只抽網路搜尋與讀網頁）。",
        "",
    ]
    with open(os.path.join(HERE, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(os.path.join(HERE, "README.md"), len(refs), "份")


if __name__ == "__main__":
    main()
