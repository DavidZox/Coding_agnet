"""第 8 章「看圖」的資料（deck_data.py 叫它；不是專案的程式）。

- 例子：docs/視覺模態說明.md 第 1 節「堆高機的車號」那一次（4512×3008 的照片，四站）——每一站的說明與模型回的照那份文件的原文，
  圖用文件附的那四張（照片_1～4：CC BY-SA 2.0 的改作，作者與授權寫在每張圖的下方）；程式的位置與給 AI 的字照現在的程式與
  prompts/vision/zoom.md 找（找不到就停）。
- 量到的數字：照那份文件的表與句子（4.3 真實照片、4.4 整個 agent、5 畫的圖與地圖、6 26b 與 e4b）；欄位或那幾句變了就停。
- 最新的格式：模擬錄的那一次的網頁 API（api/before/ 的 topology、map_info）與那一次建置用的地圖套件——site_map 照舊讀一次
  （在暫存的資料夾跑，畫的圖跟著刪），只取第一行的數字。
- 用現在的調度系統再看一次（〈v1〉，那份文件 5.1）：數字、規則、看起來與兩個例子照文件；圖用文件寫的結果目錄（evals/results/look_*，不進版控）裡存的——
  實際廠區的地圖與網頁截圖（使用者 2026-12-19 同意放進簡報）：A 的例子在模型重框時看的那一張局部圖上畫出它的框；B 只裁地圖那一塊、圈出車；
  B 的例子是模型第一眼看到的整頁，頁首寫地圖檔名的那一格塗掉（檔名不放進簡報與文件）。圖寫在 out 那個資料夾。
- 修了再量（那份文件 5.2 最後的「修四個之後量的」）：表與表後面的幾條照文件。"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
DOC = "docs/視覺模態說明.md"
FIG = "docs/images/視覺模態"
ZOOM_MD = "prompts/vision/zoom.md"
PY = os.path.expanduser("~/aiagent_venv_env/.venv/bin/python")
SIM = os.path.expanduser(os.environ.get("CAH_RMF_SIM", "~/cah_eval/rmf_sim"))
RESULTS = os.path.join(P, "evals", "results")
BADGE = (440, 84, 800, 122)   # 網頁截圖（1920×1080）頁首寫地圖檔名的那一格（「調度系統現在用：…」）：放進簡報前塗掉
ORANGE, RED = (255, 140, 0), (220, 30, 30)


def _read(rel):
    with open(os.path.join(P, rel), encoding="utf-8") as f:
        return f.read()


def _stop(say):
    sys.exit(f"[ERROR] {say}：vision_data.py 要跟著改")


def md_table(text, heading):
    """標題（那一行的開頭）後面的第一個表 → [[格子…]…]（含表頭，不含 |---| 那一行）。"""
    rows = text.split("\n")
    k = next((i for i, x in enumerate(rows) if x.startswith(heading)), None)
    if k is None:
        _stop(f"{DOC} 沒有「{heading}」這一節")
    out = []
    for x in rows[k + 1:]:
        if x.startswith("#"):
            break
        if x.startswith("|"):
            if not re.fullmatch(r"\|[-| ]+\|", x.strip()):
                out.append([c.strip() for c in x.strip().strip("|").split("|")])
        elif out:
            break
    if not out:
        _stop(f"{DOC}「{heading}」後面沒有表")
    return out


def pick_cols(table, names):
    """表 → 只留第一欄與這幾欄（照表頭的字找；找不到就停）。"""
    head = table[0]
    idx = [0] + [head.index(n) if n in head else _stop(f"{DOC} 的表沒有「{n}」這一欄（表頭：{head}）") for n in names]
    return [[row[i] for i in idx] for row in table]


def flat(text):
    """文件的一段 → 一行：換行的地方，前後有中文就直接接（英文、數字之間才補空格）；拿掉 markdown 的粗體與反引號。"""
    text = re.sub(r"(?<=(.))[ \t]*\n[ \t]*(?=(.))", lambda m: "" if max(m.group(1), m.group(2)) > "\x7f" else " ", text.strip())
    return re.sub(r"[ \t]{2,}", " ", text.replace("**", "").replace("`", ""))


def sentence(text, pattern):
    m = re.search(pattern, text)
    if not m:
        _stop(f"{DOC} 找不到「{pattern}」")
    return m.groups()


def sections(rel):
    """prompts 的檔案 → {段名: (第幾行, [那一段的字])}（<!-- @名 --> 那一行起到下一段之前）。"""
    out, cur = {}, None
    for n, line in enumerate(_read(rel).split("\n"), 1):
        m = re.match(r"<!-- @(\w+) -->", line)
        if m:
            cur = m.group(1)
            out[cur] = (n, [])
        elif cur:
            out[cur][1].append(line)
    return {k: (n, [x for x in body if x.strip()]) for k, (n, body) in out.items()}


def figure(name):
    path = os.path.join(P, FIG, name)
    if not os.path.exists(path):
        _stop(f"{FIG}/{name} 不在")
    return {"path": path, "rel": f"{FIG}/{name}", "size": list(Image.open(path).size)}


def stations(doc, ref, zp):
    """docs/視覺模態說明.md 第 1 節的四站：說明照原文、模型回的照原文；程式的位置與給 AI 的字照現在的程式找。"""
    paras = dict(re.findall(r"\*\*第 (\d) 站\*\*：(.+?)(?=\n\n)", doc, re.S))
    if sorted(paras) != ["1", "2", "3", "4"]:
        _stop(f"{DOC} 第 1 節要剛好有第 1～4 站（現在：{sorted(paras)}）")
    said = {k: flat(v) for k, v in paras.items()}

    def quote(k, pattern):
        return sentence(said[k], pattern)[0]

    def P_(name, say):
        if name not in zp:
            _stop(f"{ZOOM_MD} 沒有 @{name}")
        return [f"{ZOOM_MD}:{zp[name][0]}", f"@{name}：{say}"]
    z, cmd = "vision/zoom.py", "skills_system/scripts/image_zoom_cmd.py"
    return [
        {"n": 1, "short": "切格子、挑一格", "img": figure("照片_1_第1張_挑格子.jpg"), "doc": said["1"],
         "program": "整張縮小（長邊 1024 像素）、切 3×3、畫黃色的格線與編號；下面一條是小的整張（紅框是現在看的地方）與經過",
         "ai": f"「{quote('1', r'模型回：「([^」]+)」')}」",
         "calls": [[ref(cmd, "job = zoom.run("), "技能 image_zoom 交給切塊放大"], [ref(z, "def run("), "run：一層一層挑、放大、回答"],
                   [ref(z, "def cells("), "cells：切 3×3"], [ref(z, "def compose("), "compose：畫格線、編號、下面那一條"]],
         "prompts": [P_("pick_system", "黃色的格線、編號；看不清楚就挑格子"), P_("pick", "問題、這張圖、可以挑的編號 → picks／enough／not_here／why")],
         "out": "挑的第 9 格 → 程式從原圖重新截"},
        {"n": 2, "short": "從原圖截、再挑", "img": figure("照片_2_第2張_再挑.jpg"), "doc": said["2"],
         "program": "從原圖重新截出第 9 格，四邊各多看一成半（壓在格線上的也完整）；放大後再切、再編號。挑了相鄰的兩格，合成一塊",
         "ai": f"「{quote('2', r'模型回：「([^」]+)」')}」",
         "calls": [[ref(z, "OVERLAP = "), "四邊各多看一成半"], [ref(z, "def grow("), "grow：往外多看"],
                   [ref(z, "def groups("), "groups：相鄰的合成一塊"], [ref(z, "def photo_area("), "photo_area：從原圖截"]],
         "prompts": [P_("pick", "同一段：這張圖寫在整張的哪裡（經過）"), P_("excluded", "看過、不在那裡的灰掉")],
         "out": "第 3、6 格合成一塊 → 再截、放大"},
        {"n": 3, "short": "放大、附上整張", "img": figure("照片_3_回答用的圖.jpg"), "doc": said["3"],
         "program": f"第 3、6 格從原圖截出來，{sentence(said['3'], r'已經放大 ([0-9.]+) 倍')[0]} 倍；模型沒有挑新的格子，就用這一張回答。"
                    "回答用兩張：圖 1 是整張（看全貌）、圖 2 是放大的（看細節）",
         "ai": "沒有挑新的格子（這一張夠清楚）",
         "calls": [[ref(z, "MAX_DEPTH = "), "最多放大三層"], [ref(z, "NO_ZOOM = "), "範圍差不多大就不放大"],
                   [ref(z, "ANSWER_RESERVE = "), "時間剩不到 60 秒就直接回答"]],
         "prompts": [P_("answer_system", "只依據圖上看得到的；看不清楚就說看不清楚"), P_("answer_text", "問題、兩張圖 → answer（不要自己估距離或座標）")],
         "out": "兩張圖 → 先問回答的字，框另外問"},
        {"n": 4, "short": "回答、框回原圖", "img": figure("照片_4_框回原圖.jpg"), "doc": said["4"],
         "program": "框另外問一次、只給圖 2（一個可以用的框都沒有時，再給整張＋放大的問一次）；程式把框一路換回原圖的像素；框貼著邊的拿上一層重框",
         "ai": f"「{quote('4', r'模型回答「([^」]+)」')}」，框出車號與駕駛",
         "calls": [[ref(z, "def box_to_world("), "box_to_world：框換回原圖"], [ref(z, "def _touches("), "_touches：碰到邊"],
                   [ref(z, "MAX_REBOX = "), "一個工作最多重框 3 個"]],
         "prompts": [P_("boxes", "在放大的圖上框出要找的東西 → boxes（0～1000）"), P_("boxes_all", "沒有可以用的框：整張＋放大的再框一次"),
                     P_("rebox", "碰到邊：在上一層的圖框整個")],
         "out": "回答、框（原圖的像素）、經過 → 技能的報告（[PASS]、#編號）；每一張圖與每一次呼叫存在 logs/image_zoom_jobs/<編號>/"},
    ]


def numbers(doc):
    real = pick_cols(md_table(doc, "### 4.3 結果"), ["整張看", "切塊放大（現在）"])
    drawn = pick_cols(md_table(doc, "## 5. 有標準答案的量測"), ["一次看整張", "現在（第三次）"])
    models = md_table(doc, "## 6. 26b 與 e4b")
    t = " ".join(doc.split())
    agent = {"zoom": sentence(t, r"細節題 (\d+) 次都選了 `image_zoom`")[0], "right": sentence(t, r"答對的項目每一輪 (\d+～\d+)／15")[0],
             "find": sentence(t, r"現況題 (\d+) 次都用了 `--find 人,車輛`")[0], "inspect": sentence(t, r"只問整體的 (\d+) 次都選了 `image_inspect`")[0],
             "avg": sentence(t, r"一題（整個 agent）平均 (\d+) 秒")[0], "max": sentence(t, r"一題（整個 agent）平均 \d+ 秒、最長 (\d+) 秒")[0]}
    photos = {row[0]: f"「{row[1].split('：')[0]}」那張" for row in md_table(doc, "### 4.1 照片")[1:]}

    def plain(say):    # 照片的編號（r18）換成文件 4.1 的表寫的畫面（「卸貨口」那張）——簡報上沒有那張表
        return re.sub(r" ?\b(r\d\d)\b(?: (?=[^\x00-\x7f]))?", lambda m: photos.get(m.group(1), m.group(0)), flat(say))

    limits = [[plain(h), plain(say)]
              for h, say in re.findall(r"^\d+\. \*\*(.+?)\*\*[：:]?(.*?)(?=^\d+\. |\Z)", block(doc, "## 7. 已知的問題與下一步"), re.M | re.S)]
    if not limits:
        _stop(f"{DOC} 第 7 節沒有列出已知的問題")
    seen = [[h, plain(say)] for h, say in bullets(block(doc, "### 4.3 結果").split("看起來：", 1)[-1])]
    split = bullets(block(doc, "### 3.5 分工"))
    if len(seen) < 3 or len(split) < 3:
        _stop(f"{DOC} 4.3 的「看起來」或 3.5 的分工少於三條")
    return {"real": real, "drawn": drawn, "models": models, "agent": agent, "limits": limits, "seen": seen, "split": split,
            "conclusion": sentence(t, r"結論：(.+?。)")[0]}


def block(doc, heading):
    """標題那一行之後到下一個同一級或更上一級的標題之前。"""
    level = len(heading) - len(heading.lstrip("#"))
    parts = doc.split("\n" + heading, 1)
    if len(parts) < 2:
        _stop(f"{DOC} 沒有「{heading}」")
    out = []
    for x in parts[1].split("\n")[1:]:
        if re.match(r"#{1,%d} " % level, x):
            break
        out.append(x)
    return "\n".join(out)


def bullets(text):
    """「- **頭**：說明」與接在下面縮排的幾行 → [[頭, 說明]]（說明照 flat 接成一行）。"""
    out = []
    for x in text.split("\n"):
        m = re.match(r"- \*\*(.+?)\*\*[：:]?(.*)", x)
        if m:
            out.append([m.group(1), m.group(2).strip()])
        elif out and x.startswith("  ") and x.strip():
            out[-1][1] += "\n" + x.strip()
    return [[h, flat(say)] for h, say in out]


def latest(run):
    """模擬錄的那一次：網頁 API 的拓樸與地圖（api/before/），與那一次建置用的地圖套件給 site_map 讀一次的第一行。"""
    run = run if os.path.isabs(run) else os.path.join(SIM, "runs", run)
    before = os.path.join(run, "api", "before")
    try:
        topo = json.load(open(os.path.join(before, "topology.json"), encoding="utf-8"))["body"]
        info = json.load(open(os.path.join(before, "map_info.json"), encoding="utf-8"))["body"]
        meta = json.load(open(os.path.join(run, "meta.json"), encoding="utf-8"))
    except (OSError, KeyError, ValueError) as e:
        _stop(f"{run} 讀不到網頁 API 的拓樸或 meta.json（{e}）")
    kinds = {}
    for z in topo["zones"]:
        kinds[z["type"]] = kinds.get(z["type"], 0) + 1
    geo = os.path.join(SIM, "src", meta["src"], "src", "fih_rmf_maps", "maps", meta["map"])
    if not os.path.exists(geo):
        _stop(f"那一次建置用的地圖套件不在（{geo}）")
    tmp = tempfile.mkdtemp(prefix="vision_deck_")
    try:                                                   # site_map 的圖寫在專案的 logs/：複製一份到暫存的資料夾跑，圖跟著刪
        shutil.copytree(os.path.join(P, "agent_core"), os.path.join(tmp, "agent_core"))
        shutil.copytree(os.path.join(P, "skills_system", "scripts"), os.path.join(tmp, "skills_system", "scripts"))
        got = subprocess.run([PY, "-B", os.path.join(tmp, "skills_system", "scripts", "site_map_cmd.py"), geo], cwd=tmp,
                             capture_output=True, text=True, timeout=300)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    head = (got.stdout or "").split("\n", 1)[0]
    m = re.search(r"版本 (\w+)）——站 (\d+)、路口 (\d+)、分支 (\d+)、窄的路段 (\d+)、交通管制區 (\d+)、跟現在的標記不一致 (\d+)", head)
    if not head.startswith("[PASS]") or not m:
        _stop(f"site_map 讀現在的地圖套件沒有照舊的第一行：{head or got.stderr[-300:]}")
    keys = ("version", "stations", "junctions", "branches", "narrow", "zones", "mismatch")
    return {"run": os.path.basename(run), "src": meta["src"], "map_version": info.get("version"),
            "api": {"nodes": len(topo["nodes"]), "edges": len(topo["edges"]), "zones": kinds, "resolution": topo["image"]["resolution"],
                    "types": len(topo.get("types") or [])},
            "site_map": dict(zip(keys, m.groups()))}


def _jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def _row(rows, **want):
    got = [r for r in rows if all(r.get(k) == v for k, v in want.items())]
    if len(got) != 1:
        _stop(f"〈v1〉的結果裡 {want} 有 {len(got)} 筆（要剛好一筆）")
    return got[0]


def v1(doc, out):
    """文件 5.1（〈v1〉）→ 兩張表、規則、看起來、兩個例子與它們的圖（寫在 out）。"""
    sec = block(doc, "### 5.1 ")
    if "**B　網頁的即時地圖**" not in sec:
        _stop(f"{DOC} 5.1 沒有「**B　網頁的即時地圖**」")
    a, b = sec.split("**B　網頁的即時地圖**", 1)
    dirs = {}
    for kind in ("site", "capture", "web"):
        m = re.search(r"(look_\d+_\d+_%s)" % kind, sec)
        if not m or not os.path.isdir(os.path.join(RESULTS, m.group(1))):
            _stop(f"{DOC} 5.1 寫的 look_…_{kind} 不在 evals/results/（換機器時結果目錄沒有跟著搬）")
        dirs[kind] = os.path.join(RESULTS, m.group(1))
    rules = re.findall(r"^- 規則（跑之前寫）：(.+)$", sec, re.M)
    end = re.search(r"^- 結論：(.+?)(?=\n- |\n\n|\Z)", b, re.M | re.S)
    if len(rules) != 2 or not end:
        _stop(f"{DOC} 5.1 的「規則（跑之前寫）」不是兩條，或 B 沒有「結論」")
    os.makedirs(out, exist_ok=True)   # 規則的 ❌、✅ 換成字：簡報的字型沒有這兩個符號
    return {"site_table": md_table(sec, "**A　現在部署的地圖**"), "web_table": md_table(sec, "**B　網頁的即時地圖**"),
            "rules": [flat(x).replace(" ❌", "：沒達到").replace(" ✅", "：達到") for x in rules], "seen_site": bullets(a), "seen_web": bullets(b.split("\n- 結論：", 1)[0]), "end": flat(end.group(1)),
            "intro": flat(sentence(sec, r"(?s)\*\*B　網頁的即時地圖\*\*（[^）]+）：(.+?)\n\n")[0]),
            "site": _v1_site(a, dirs["site"], out), "web": _v1_web(b, dirs["capture"], dirs["web"], out),
            "dirs": {k: os.path.basename(v) for k, v in dirs.items()}}


def _v1_site(a, d, out):
    """A 的例子（「例：<位置>的機器人」）：溫度 0 那一輪，模型最後的框（框碰到邊、用上一層的圖重框的那一次）畫在它重框時看的那一張（rebox1.png）上。"""
    focus = sentence(a, r"例：(\S+?)的機器人")[0]
    with open(os.path.join(d, "questions.json"), encoding="utf-8") as f:
        q = next((q for q in json.load(f) if q["focus"] == focus and q["kind"] == "robot"), None)
    if q is None:
        _stop(f"{d} 沒有「{focus}」的機器人那一題")
    r = _row(_jsonl(os.path.join(d, "runs.jsonl")), id=q["id"], tag="t0")
    again = [c for c in r["calls"] if c["step"] == "rebox"]
    if len(again) != 1 or [f["depth"] for f in r["finals"]] != [1]:
        _stop(f"{d} {q['id']} 溫度 0 那一輪不是「放大一層、碰到邊用上一層重框一次」（例子換了）")
    y1, x1, y2, x2 = json.loads(again[0]["response"])["box_2d"]
    im = Image.open(os.path.join(d, "jobs", f"{q['id']}_t0", "rebox1.png")).convert("RGB")
    W, H = im.size
    ImageDraw.Draw(im).rectangle([x1 * W / 1000, y1 * H / 1000, x2 * W / 1000, y2 * H / 1000], outline=ORANGE, width=5)
    path = os.path.join(out, "v1_site.png")
    im.save(path)
    (cx, cy), (tx, ty) = r["boxes"][0]["center"], q["truth"]
    return {"png": path, "focus": focus, "question": q["question"], "answer": r["answer"], "dx": round(abs(cx - tx) * 100), "dy": round(abs(cy - ty) * 100),
            "size": [W, H]}


def _v1_web(b, cap, d, out):
    """B 的圖：例子那一張（「（第 N 張）」）只裁地圖那一塊、圈出車；車頭朝上與朝右各一張的車放大；例子那一題（在哪一站旁邊、溫度 0、切塊放大）
    模型第一眼看到的整頁（頁首的地圖檔名塗掉）、挑格子與回答的原文。"""
    k = int(sentence(b, r"（第 (\d+) 張）")[0])
    with open(os.path.join(cap, "frames.json"), encoding="utf-8") as f:
        meta = json.load(f)
    with open(os.path.join(d, "questions.json"), encoding="utf-8") as f:
        qs = json.load(f)
    robot, (sx, sy, sw, sh) = meta["robot"], meta["stage"]
    frame = {fr["k"]: fr for fr in meta["frames"]}

    def shot(n):
        im = Image.open(os.path.join(cap, "frames", f"{n:03d}.png")).convert("RGB")
        if im.size != (1920, 1080):
            _stop(f"{cap} 的第 {n} 張不是 1920×1080（頁首塗掉的位置是照這個大小量的）")
        return im, frame[n]["px"][robot]
    im, (u, v, w) = shot(k)
    page = im.crop((round(sx), round(sy), round(sx + sw), round(sy + sh)))
    ImageDraw.Draw(page).ellipse([u - sx - 3 * w, v - sy - 3 * w, u - sx + 3 * w, v - sy + 3 * w], outline=RED, width=4)
    paths = {"page": os.path.join(out, "v1_web.png")}
    page.save(paths["page"])
    heads = {}
    for want in ("上", "右"):
        p = next((p for p in qs["picked"] if p["keys"]["heading"] == want), None)
        if p is None:
            _stop(f"{d} 沒有車頭朝{want}的那一張")
        im2, (u2, v2, w2) = shot(p["k"])
        paths[want] = os.path.join(out, f"v1_head_{want}.png")
        box = (round(u2 - 5 * w2), round(v2 - 3 * w2), round(u2 + 5 * w2), round(v2 + 3 * w2))
        im2.crop(box).resize(((box[2] - box[0]) * 4, (box[3] - box[1]) * 4), Image.NEAREST).save(paths[want])
        heads[want] = p["k"]
    q = next((q for q in qs["questions"] if q["frame"] == k and q["kind"] == "station"), None)
    if q is None:
        _stop(f"{d} 第 {k} 張沒有「在哪一站旁邊」那一題")
    r = _row(_jsonl(os.path.join(d, "runs.jsonl")), id=q["id"], tag="t0", cond="zoom")
    steps = {c["step"]: c["response"] for c in r["calls"]}
    if set(steps) != {"pick", "answer"}:
        _stop(f"{d} {q['id']} 溫度 0 的切塊放大不是「挑格子、回答」兩次（例子換了）")
    view = Image.open(os.path.join(d, "jobs", f"{q['id']}_zoom_t0", "view0.png")).convert("RGB")
    s = view.size[0] / 1920
    ImageDraw.Draw(view).rectangle([BADGE[0] * s, BADGE[1] * s, BADGE[2] * s, BADGE[3] * s], fill=(205, 205, 205))
    paths["view"] = os.path.join(out, "v1_view.png")
    view.save(paths["view"])
    pick = json.loads(steps["pick"])
    return {"png": paths, "k": k, "heads": heads, "question": q["question"], "key": q["key"], "verdict": r["verdict"],
            "pick": {"picks": pick["picks"], "why": pick["why"], "raw": " ".join(steps["pick"].split())},
            "answer": json.loads(steps["answer"])["answer"], "view_size": list(view.size)}


def fixed(doc):
    """文件 5.2 最後的「修四個之後量的」→ 表（之前、#92＋#93、修四個、規則）與表後面的幾條（「- **頭**：說明」）。"""
    sec = block(doc, "### 5.2 ")
    head = "- **修四個之後量的**"
    if head not in sec:
        _stop(f"{DOC} 5.2 沒有「{head}」")
    table, points = md_table(sec, head), bullets(sec.split(head, 1)[1])
    if len(table[0]) != 5 or len(points) < 2:
        _stop(f"{DOC} 5.2「修四個之後量的」的表不是五欄（項目、之前、#92＋#93、修四個、規則），或表後面少於兩條")
    return {"table": table, "points": points}


def collect(run, ref, out):
    doc = _read(DOC)
    zp = sections(ZOOM_MD)
    z, cmd, sm = "vision/zoom.py", "skills_system/scripts/image_zoom_cmd.py", "skills_system/scripts/site_map_cmd.py"
    skills = [
        {"name": "image_zoom", "say": "切塊放大：小字、編號、遠處的東西；框出位置（程式換回原圖或地圖的公尺）", "who": "程式＋AI",
         "refs": [[ref(z, "def run("), "切塊放大"], [ref(cmd, "def execute("), "技能"]]},
        {"name": "image_inspect", "say": "看整張：整張的描述、抄文字", "who": "AI",
         "refs": [[ref("vision/inference.py", "def analyze("), "整張問一次"]]},
        {"name": "site_map", "say": "場域地圖：佔據地圖與拓樸疊在一起，程式算通道寬、分支、不一致、局部圖", "who": "程式",
         "refs": [[ref(sm, "def load("), "讀地圖套件"], [ref(sm, "def execute("), "技能"], [ref("agent_core/retrieval/geometry.py", "def closest("), "點到線段（跟位置共用）"]]},
    ]
    how = [[ref("skills_system/multimodal/SKILLS.md", "`image_zoom`（問題寫清楚要找什麼）"), "交辦：領域 session 選多模態的領域，照〈做法〉選 image_zoom"],
           [ref("agent_core/execution/direct.py", "def run_direct"), "人自己打「/image_zoom <圖> <問題>」：程式照規格直接叫，不叫 AI"],
           [ref("web_app/flows.py", "from vision import ("), "網頁附圖：附圖的那一句先交給看圖"]]
    figs = {k: figure(v) for k, v in (("overlay", "地圖_佔據加拓撲.png"), ("local", "地圖_局部圖.png"))}
    q, size = sentence(" ".join(doc.split()), r"問題：「([^」]+)」照片是 (\d+×\d+) 像素")
    return {"stations": stations(doc, ref, zp), "skills": skills, "how": how, "numbers": numbers(doc), "figs": figs,
            "latest": latest(run), "v1": v1(doc, out), "fixed": fixed(doc), "doc": DOC, "ask": {"question": q, "size": size}}
