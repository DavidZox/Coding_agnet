"""照 refs.py 重寫同一個資料夾的 README.md（一覽、簡報裡的每一張業界對照、照主題的清單、怎麼更新）。不是專案的程式。

用法：~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/build_index.py
編號、名稱、網址、摘要只寫在 refs.py；簡報（docs/harness說明/peer_slides.py、視覺模態簡報那一張的 vision_slide.py）讀同一份。
"""
import os
import runpy
from urllib.parse import quote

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
    n_copies = sum(len(x.get("copies", [])) for x in refs)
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
        f"> 原文：論文照授權——允許轉載的（CC BY、CC BY-SA）放一份在 `原文/`（{n_copies} 份；作者、出處、版本、授權在 `原文/README.md`），"
        "arXiv 預設授權與限非商用的只留網址；網頁（官方文件、部落格、GitHub、模型卡）只留網址（多半沒有開放授權，內容也會更新）。",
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
            lic = (f"<br>授權：{x['license']}" if x.get("license") else "") + "".join(
                f"<br>原文：[{c['file']}]({quote(c['file'])})" for c in x.get("copies", []))
            out.append(f"| <a id=\"{x['id']}\"></a>{x['id']} | [{cell(x['title'])}]({x['url']})<br>{cell(meta)}{more}{lic} | {cell(says)} | {cell(ours)} |")
        out.append("")
    out += [
        "## 怎麼更新",
        "",
        "1. 查了新的：在 `refs.py` 的 `REFS` 加一筆（編號接著排，舊的編號不要改——簡報與文件照編號引用）；「說了什麼」只寫原文有的，沒把握的寫在 note。",
        "   要放進簡報的對照寫在 `COMPARE`（一項一張；放在哪一張後面由 `docs/harness說明/build_deck.py` 照 key 叫）。",
        "   新的論文先查授權（arXiv 的論文頁或 OAI-PMH 的 license；會議論文看 OpenReview）：CC BY 的下載固定版本放 `原文/`、在 `copies` 寫作者、出處、",
        "   版本；arXiv 預設授權、限非商用、沒寫授權的只留網址。",
        "2. 重寫這一頁與 `原文/README.md`：`~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/build_index.py`",
        "3. 重產簡報：`docs/harness說明/README.md`〈重產〉的 2、3；改了 `COMPARE` 的「vision」再重做視覺模態簡報那一張："
        "`~/tools/pptx_venv/bin/python docs/參考資料/vision_slide.py`（換掉舊的那一張，其他張不動；轉出來看一次版面）。",
        "4. 搜尋紀錄：`~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/extract_web.py`（讀這台的 Claude Code 對話紀錄；只抽網路搜尋與讀網頁）。",
        "",
    ]
    with open(os.path.join(HERE, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(os.path.join(HERE, "README.md"), len(refs), "份")
    copies(refs)


def copies(refs):
    """原文/README.md：每一份副本的作者、出處、版本、授權（CC BY 要寫出處）；檔案要在、副本以外的檔案要列進來。"""
    rows = [(x, c) for x in refs for c in x.get("copies", [])]
    d = os.path.join(HERE, "原文")
    missing = [c["file"] for _, c in rows if not os.path.exists(os.path.join(HERE, c["file"]))]
    extra = sorted(set(f for f in os.listdir(d) if f.endswith(".pdf")) - {os.path.basename(c["file"]) for _, c in rows}) if os.path.isdir(d) else []
    if missing or extra:
        raise SystemExit(f"[ERROR] 原文/ 跟 refs.py 的 copies 對不上：少了 {missing}；沒列的 {extra}")
    out = ["# 原文：允許轉載的論文", "",
           "> 授權允許轉載（CC BY 4.0、CC BY-SA 4.0）的論文放一份在這裡，原樣沒改；其他的只留網址（`../README.md`）。這一頁由 `../build_index.py` 照 `../refs.py` 產生。",
           f"> {len(rows)} 份；授權是收進來那天查的（arXiv 的論文頁或 OAI-PMH、OpenReview）。CC BY 4.0：<https://creativecommons.org/licenses/by/4.0/>；CC BY-SA 4.0：<https://creativecommons.org/licenses/by-sa/4.0/>。", "",
           "| 檔案 | 清單 | 論文 | 作者 | 出處與版本 | 授權 |", "|---|---|---|---|---|---|"]
    for x, c in rows:
        name = os.path.basename(c["file"])
        out.append(f"| [{name}]({quote(name)}) | [{x['id']}](../README.md#{x['id']}) | {cell(c['title'])} | {cell(c['authors'])} | "
                   f"[{c['version']}]({c['source']}) | {c['license']} |")
    out.append("")
    with open(os.path.join(d, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(os.path.join(d, "README.md"), len(rows), "份")


if __name__ == "__main__":
    main()
