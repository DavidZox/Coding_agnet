"""切塊、編號與放大的共用部分（image_zoom 技能用，設計筆記 2.130）：換算與畫圖是純函式；一層一層挑、放大、回答的流程（run）不直接呼叫模型，
模型由呼叫的一方給（ask），給模型的字在 prompts/vision/zoom.md。

一層一層的「視圖」：每一張給模型看的圖記它的 frame——畫面那一塊（area，圖上的像素）跟原圖座標（照片：原圖的像素；地圖：公尺）的關係：
原圖座標 = origin + (圖上的像素 − area 的左上角) × scale。模型框在哪一張圖上（box_2d：0～1000、[ymin, xmin, ymax, xmax]，照整張圖），
都換得回原圖座標（box_to_world）。
- 切法：格子——畫面那一塊平均切成 GRID×GRID（cells）；放大時四邊各多看一格的 OVERLAP（margin、grow；東西剛好壓在線上也會完整出現在放大的圖裡；
  照一格算，不照挑的範圍算——挑兩格時照範圍算會大到不放大）。
- 挑：相鄰的（邊或角碰在一起、或重疊）合成一塊，離得遠的各自一塊（groups）。
- 放大：照片每次從原圖重新截（photo_area，不是把縮過的圖再放大）；範圍一律以中心撐成正方形（一直挑左右兩格時不會越放越扁），
  小到原圖的細度（min_size）就撐到 min_size、不再往下（fit）。
- 給模型看的圖（compose）：格線與編號（挑的時候）＋下面一條——小的全圖（紅框是現在看的地方）與經過，不蓋到畫面；直的（高比寬大）最後
  左右補白成正方形、置中，橫的照原樣（square：直的不補框上下會錯開、橫的補了框整個往上偏，待辦 #93、設計筆記 2.237）。
  模型的框照送出去的那一張換回（每一張視圖的 sent＝sent_frame）。
- 流程（run）：挑 → 放大 → 再挑…；什麼時候停（原圖的細度、MAX_DEPTH、時間）由程式決定；「這裡面沒有」退回上一層一次（看過的格子灰掉）；
  挑的編號不在圖上再問一次（一個工作一次）；離得遠的幾塊各自放大、一起回答；回答時一定附上整張（要全貌的看它），框另外問、只給放大的圖
  （兩張一起給時框會跑到別的東西上，設計筆記 2.131）；回答的框由程式核對
  （第幾張圖、中心在畫面裡）並換回原圖座標，框在放大的圖裡碰到邊的用上一層的圖重框（重框回來的框四邊都碰到＝框住整個畫面，
  不算，留原本的框）；給了 find（一定要找的東西）再問一次，由程式數、去掉重複、核對回答的字（說「沒有」卻框出了）。
  來源（src）：Photo（一般的影像）或 image_zoom 技能裡 site_map 的局部圖——都有 first、view、overview、dist、min_size、bounds。
"""
import math
import os
import re
import time

from agent_core.common import prompt_files

GRID = 3              # 每一層切成 GRID×GRID 格
OVERLAP = 0.15        # 放大的範圍四邊各多看一格的幾成
VIEW_PX = 1024        # 照片：給模型看的畫面那一塊，長邊幾像素
MIN_SRC_PX = 128      # 照片：放大的範圍至少要有原圖的幾像素（再小就超過原圖的細度；最多放大 VIEW_PX / MIN_SRC_PX 倍）
MAX_DEPTH = 3         # 最多放大幾層
NO_ZOOM = 0.8         # 挑的範圍（加上 OVERLAP）長邊到這一張的幾成以上就不放大、直接回答
STRIP_PX = 150        # 圖下面那一條（小的全圖與經過）的高度
_YELLOW, _INK, _RED = (255, 205, 0), (20, 20, 20), (220, 30, 30)
_FONTS = ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc")


def to_world(frame, u, v):
    """圖上的像素 → 原圖座標。"""
    ax, ay = frame["area"][:2]
    return frame["origin"][0] + (u - ax) * frame["scale"][0], frame["origin"][1] + (v - ay) * frame["scale"][1]


def to_canvas(frame, x, y):
    """原圖座標 → 圖上的像素。"""
    ax, ay = frame["area"][:2]
    return ax + (x - frame["origin"][0]) / frame["scale"][0], ay + (y - frame["origin"][1]) / frame["scale"][1]


def norm(rect):
    """[x1, y1, x2, y2]，小的在前（地圖的 y 往上，換過來的兩個角上下會顛倒）。"""
    x1, y1, x2, y2 = rect
    return [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]


def area_world(frame):
    """畫面那一塊在原圖座標的範圍。"""
    ax, ay, aw, ah = frame["area"]
    return norm([*to_world(frame, ax, ay), *to_world(frame, ax + aw, ay + ah)])


def box_to_world(frame, size, box):
    """模型的框（0～1000、[ymin, xmin, ymax, xmax]，照整張圖；size＝圖的 (寬, 高)）→ (原圖座標的框, 框的中心在不在畫面那一塊裡)。"""
    W, H = size
    y1, x1, y2, x2 = [float(b) for b in box]
    u1, u2 = sorted((x1 * W / 1000, x2 * W / 1000))
    v1, v2 = sorted((y1 * H / 1000, y2 * H / 1000))
    ax, ay, aw, ah = frame["area"]
    cu, cv = (u1 + u2) / 2, (v1 + v2) / 2
    return norm([*to_world(frame, u1, v1), *to_world(frame, u2, v2)]), ax <= cu <= ax + aw and ay <= cv <= ay + ah


def cells(frame, n=GRID):
    """畫面那一塊平均切成 n×n 格，由左而右、由上而下編號 1、2…：每一格在圖上的像素（px）與原圖座標的範圍（world）。"""
    ax, ay, aw, ah = frame["area"]
    out = []
    for r in range(n):
        for c in range(n):
            px = [ax + aw * c / n, ay + ah * r / n, ax + aw * (c + 1) / n, ay + ah * (r + 1) / n]
            out.append({"id": str(r * n + c + 1), "px": px, "world": norm([*to_world(frame, px[0], px[1]), *to_world(frame, px[2], px[3])])})
    return out


def margin(frame, n=GRID):
    """這一張的一格的 OVERLAP（原圖座標的 (dx, dy)）：放大時四邊各多看這麼多。"""
    x1, y1, x2, y2 = area_world(frame)
    return (x2 - x1) / n * OVERLAP, (y2 - y1) / n * OVERLAP


def grow(rect, pad, bounds=None):
    """四邊各多看 pad＝(dx, dy)（原圖座標）；給了 bounds 就切在裡面。"""
    x1, y1, x2, y2 = rect
    dx, dy = pad
    out = [x1 - dx, y1 - dy, x2 + dx, y2 + dy]
    if bounds:
        out = [max(out[0], bounds[0]), max(out[1], bounds[1]), min(out[2], bounds[2]), min(out[3], bounds[3])]
    return out


def groups(rects):
    """挑的幾塊：邊或角碰在一起（或重疊）的合成一塊 → [(合起來的範圍, [是第幾塊…]), …]，照每一組最先挑的那一塊排。"""
    n = len(rects)
    root = list(range(n))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            a, b = rects[i], rects[j]
            tol = 1e-6 * max(a[2] - a[0], a[3] - a[1], b[2] - b[0], b[3] - b[1], 1e-9)
            if a[0] <= b[2] + tol and b[0] <= a[2] + tol and a[1] <= b[3] + tol and b[1] <= a[3] + tol:
                root[find(j)] = find(i)
    members = {}
    for i in range(n):
        members.setdefault(find(i), []).append(i)
    order = sorted(members.values(), key=min)
    return [([min(rects[i][0] for i in g), min(rects[i][1] for i in g), max(rects[i][2] for i in g), max(rects[i][3] for i in g)], g) for g in order]


def fit(rect, min_size, bounds=None):
    """放大的範圍以中心撐成正方形：邊長是長邊，不到 min_size（原圖的細度）時撐到 min_size；給了 bounds 就往裡面移、不縮（比 bounds 大的那一邊
    切成 bounds）→ (範圍, 到了原圖的細度沒)。以前照挑的格子的形狀放大，一直挑左右兩格時越放越扁（設計筆記 2.237）。"""
    x1, y1, x2, y2 = rect
    cx, cy, h = (x1 + x2) / 2, (y1 + y2) / 2, max(x2 - x1, y2 - y1, min_size) / 2
    out = [cx - h, cy - h, cx + h, cy + h]
    if bounds:
        for lo, hi in ((0, 2), (1, 3)):
            if out[lo] < bounds[lo]:
                out[hi] += bounds[lo] - out[lo]
                out[lo] = bounds[lo]
            if out[hi] > bounds[hi]:
                out[lo] = max(bounds[lo], out[lo] - (out[hi] - bounds[hi]))
                out[hi] = bounds[hi]
    return out, max(x2 - x1, y2 - y1) <= min_size


def photo_area(img, rect, view_px=VIEW_PX):
    """照片（PIL）的 rect（原圖的像素，先對齊到整數）→ (畫面那一塊的圖, frame)：每次從原圖重新截，長邊縮放到 view_px。"""
    from PIL import Image
    x1, y1 = max(0, math.floor(rect[0])), max(0, math.floor(rect[1]))
    x2, y2 = min(img.width, math.ceil(rect[2])), min(img.height, math.ceil(rect[3]))
    w, h = max(1, x2 - x1), max(1, y2 - y1)
    k = view_px / max(w, h)
    aw, ah = max(1, round(w * k)), max(1, round(h * k))
    area = img.crop((x1, y1, x1 + w, y1 + h)).resize((aw, ah), Image.LANCZOS)
    return area, {"origin": [x1, y1], "scale": [w / aw, h / ah], "area": [0, 0, aw, ah]}


def square(size):
    """直的（高比寬大）左右補白成正方形、置中；橫的照原樣：(寬, 高) → ((送出去的寬, 高), 左邊補的, 上面補的)。
    四種都量過：直的不補框上下會錯開、補了準；橫的不補準、補了框整個往上偏（約高度的 2%）——待辦 #93、設計筆記 2.237。"""
    W, H = size
    return ((H, H), (H - W) // 2, 0) if H > W else ((W, H), 0, 0)


def sent_frame(frame, content):
    """frame 換成送給模型的那一張（compose 畫好、直的補成正方形）的像素：畫面那一塊照補的寬度移過去。"""
    _, ox, oy = square((content.width, content.height + STRIP_PX))
    ax, ay, aw, ah = frame["area"]
    return dict(frame, area=[ax + ox, ay + oy, aw, ah])


def _font(size):
    from PIL import ImageFont
    for fp in _FONTS:
        if os.path.isfile(fp):
            return ImageFont.truetype(fp, size, index=0)
    return ImageFont.load_default()


def _wrap(draw, text, font, width):
    """照像素寬度換行（中文沒有空白可以斷）。"""
    lines, cur = [], ""
    for ch in text:
        if ch == "\n" or (cur and draw.textlength(cur + ch, font=font) > width):
            lines.append(cur)
            cur = "" if ch == "\n" else ch
        else:
            cur += ch
    return lines + [cur] if cur else lines


def compose(content, frame, lines, overview=None, picks=None, excluded=()):
    """給模型看的一張圖：content（畫面那一塊在 frame["area"]）＋挑的時候的格線與編號（picks＝cells 的結果；excluded 裡的灰掉、不寫編號）
    ＋下面一條：小的全圖（overview＝(圖, 它的 frame, 現在看的範圍)，紅框是現在看的地方）與說明（lines，一行一句）
    → PIL 圖，直的補白成正方形、置中，橫的照原樣（square；frame 不變，這一張上的像素用 sent_frame）。"""
    from PIL import Image, ImageDraw
    W, H = content.size
    canvas = Image.new("RGB", (W, H + STRIP_PX), "white")
    canvas.paste(content.convert("RGB"), (0, 0))
    if picks:
        shade = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for c in picks:
            if c["id"] in excluded:
                sd.rectangle(c["px"], fill=(120, 120, 120, 150))
        canvas = Image.alpha_composite(canvas.convert("RGBA"), shade).convert("RGB")
        dr = ImageDraw.Draw(canvas)
        font = _font(28)
        for c in picks:
            dr.rectangle(c["px"], outline=_INK, width=5)
            dr.rectangle(c["px"], outline=_YELLOW, width=3)
        for c in picks:
            if c["id"] in excluded:
                continue
            x, y = c["px"][0] + 6, c["px"][1] + 6
            tw = dr.textlength(c["id"], font=font)
            dr.rectangle([x, y, x + tw + 12, y + 36], fill=_INK)
            dr.text((x + 6, y + 1), c["id"], fill=_YELLOW, font=font)
    dr = ImageDraw.Draw(canvas)
    left = 8
    if overview:
        base, bframe, rect = overview
        th = STRIP_PX - 16
        k = min(th / base.height, (W * 0.35) / base.width)
        thumb = base.convert("RGB").resize((max(1, round(base.width * k)), max(1, round(base.height * k))))
        td = ImageDraw.Draw(thumb)
        (u1, v1), (u2, v2) = to_canvas(bframe, rect[0], rect[1]), to_canvas(bframe, rect[2], rect[3])
        bx = [min(u1, u2) * k, min(v1, v2) * k, max(u1, u2) * k, max(v1, v2) * k]
        td.rectangle([bx[0], bx[1], max(bx[2], bx[0] + 3), max(bx[3], bx[1] + 3)], outline=_RED, width=3)
        canvas.paste(thumb, (8, H + 8))
        dr.rectangle([7, H + 7, 8 + thumb.width, H + 8 + thumb.height], outline=(120, 120, 120))
        left = thumb.width + 22
    font = _font(20)
    y = H + 10
    for text in lines:
        for row in _wrap(dr, text, font, W - left - 8):
            if y + 24 > H + STRIP_PX:
                break
            dr.text((left, y), row, fill="black", font=font)
            y += 26
    size, ox, oy = square(canvas.size)
    if size == canvas.size:
        return canvas
    out = Image.new("RGB", size, "white")
    out.paste(canvas, (ox, oy))
    return out



# ---------------------------------------------------------------- 一層一層挑、放大、回答（模型由呼叫的一方給 ask）
ANSWER_RESERVE = 60   # 留給最後回答的秒數：剩下不到這麼多就不再挑、直接回答
EDGE = 0.02           # 框離畫面那一塊的邊不到長邊的這麼多＝碰到邊（東西可能被切掉）
MAX_REBOX = 3         # 一個工作最多重框幾個
BOX_SCHEMA = {"type": "object", "properties": {"box_2d": {"type": "array", "items": {"type": "integer"}}}, "required": ["box_2d"]}
# picks 數字或字串都收：格子的編號是數字、障礙的分塊是 B1… ——只收字串時，模型想寫數字寫不出來，就吐空白、交出空的清單（待辦 #92）
PICK_SCHEMA = {"type": "object", "properties": {"picks": {"type": "array", "items": {"type": ["integer", "string"]}}, "enough": {"type": "boolean"},
                                                "not_here": {"type": "boolean"}, "why": {"type": "string"}},
               "required": ["picks", "enough", "not_here", "why"]}
ANSWER_SCHEMA = {"type": "object", "properties": {
    "answer": {"type": "string"},
    "boxes": {"type": "array", "items": {"type": "object", "properties": {
        "image": {"type": "integer"}, "label": {"type": "string"}, "box_2d": {"type": "array", "items": {"type": "integer"}}},
        "required": ["image", "label", "box_2d"]}}},
    "required": ["answer", "boxes"]}
TEXT_SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}
BOXES_SCHEMA = {"type": "object", "properties": {"boxes": ANSWER_SCHEMA["properties"]["boxes"]}, "required": ["boxes"]}


def _p(key, **fields):
    return prompt_files.load("vision/zoom.md", key, **fields)


def span(rect):
    """範圍的長邊。"""
    return max(rect[2] - rect[0], rect[3] - rect[1])


class Photo:
    """一般的影像：原圖座標是原圖的像素；放大每次從原圖重新截。"""
    kind = "photo"

    def __init__(self, img):
        self.img, self.bounds, self.min_size = img, [0, 0, img.width, img.height], MIN_SRC_PX
        k = min(1.0, 480 / max(img.width, img.height))
        self.base = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))))
        self.base_frame = {"origin": [0, 0], "scale": [img.width / self.base.width, img.height / self.base.height],
                           "area": [0, 0, self.base.width, self.base.height]}

    def first(self):
        return self.view(self.bounds)

    def view(self, rect, block=None):
        content, frame = photo_area(self.img, rect)
        return {"content": content, "frame": frame, "rect": area_world(frame), "blocks": []}

    def overview(self, v):
        return self.base, self.base_frame, v["rect"]

    def dist(self, x, y):
        return None


def trail(v, views):
    """從整張到這一張的經過（整張 → 第 7、8 格 → 第 5 格）。"""
    out = []
    while v is not None:
        out.append(v["label"])
        v = views[v["parent"]] if v["parent"] is not None else None
    return " → ".join(reversed(out))


def where(v, views, w0):
    """這一張是什麼（整張圖，或經過與放大幾倍）。"""
    return _p("where_root") if not v["depth"] else _p("where_zoom", path=trail(v, views), mag=round(w0 / span(v["rect"]), 1))


def _strip(v, views, w0, pick):
    lines = [_p("strip_path", path=where(v, views, w0)), _p("strip_pick" if pick else "strip_answer")]
    return lines + ([_p("strip_limit")] if v["limit"] and not pick else [])


def _label(members):
    cells_ = [x for x in members if not x.startswith("B")]
    blocks = [x for x in members if x.startswith("B")]
    return "與".join(([_p("label_cells", ids="、".join(cells_))] if cells_ else []) + (["、".join(blocks)] if blocks else []))


def _ids(picks):
    """模型挑的編號 → 一個一個的編號：一個字串裡寫好幾個的（「, 2, 6」「2、5」）照逗號、頓號、空白拆開，拿掉「第」「格」與括號。"""
    out = []
    for x in picks or []:
        text = str(x).upper()
        for ch in "第格[](){}「」\"'，、,;；/":
            text = text.replace(ch, " ")
        out += text.split()
    return out


def run(src, question, ask, save, deadline, max_depth=None, find=None):
    """切塊、挑、放大、回答的整個過程。ask(step, system, user, images, schema, timeout) → dict 或 None；save(檔名, 圖) → 路徑；
    deadline＝time.time() 的期限；max_depth＝最多放大幾層（0＝一次看整張直接回答）；find＝一定要找的東西（種類的清單，給了才多問一次）。
    → {"views"（每一張：從哪一張來、怎麼來的、範圍、每一次挑了什麼；sent＝送給模型的那一張上的 frame）, "finals"（最後放大的是哪幾張）, "shown"（回答時給的圖：整張＋放大的）,
    "answer", "boxes"（換回原圖座標；重框的記 rebox）, "boxes_again"（放大的圖上沒有框，用整張＋放大的圖再問過）, "notes", "find",
    "found"（一定要找的：每一個的種類與位置）}。"""
    max_depth = MAX_DEPTH if max_depth is None else max_depth
    root = dict(src.first(), n=0, parent=None, depth=0, label=_p("label_root"), came_from=[], asks=[])
    root["sent"] = sent_frame(root["frame"], root["content"])
    root["limit"] = span(root["rect"]) <= src.min_size
    views, excluded, notes = [root], {}, []
    w0 = span(root["rect"])
    v, back_used, fix_used, finals = root, False, False, None
    while not (v["limit"] or v["depth"] >= max_depth):
        if deadline - time.time() < ANSWER_RESERVE:
            notes.append("時間快到了，不再放大，照這一張回答")
            break
        grid = cells(v["frame"])
        skip = excluded.get(v["n"], set())
        ids = [c["id"] for c in grid if c["id"] not in skip] + [b["id"] for b in v["blocks"] if b["id"] not in skip]
        img = compose(v["content"], v["frame"], _strip(v, views, w0, True), overview=src.overview(v), picks=grid, excluded=skip)
        png = save(f"view{v['n']}{'b' * len(v['asks'])}.png", img)
        user = _p("pick", question=question, where=where(v, views, w0), ids="、".join(ids),
                  excluded=_p("excluded", ids="、".join(sorted(skip))) if skip else "")
        timeout = max(10, deadline - time.time() - ANSWER_RESERVE)
        reply = ask("pick", _p("pick_system"), user, [img], PICK_SCHEMA, timeout)
        picks = _ids((reply or {}).get("picks"))
        # 再挑一次（一個工作一次）：挑的編號都不在圖上；或清單是空的、卻說還要放大（enough、not_here 都是 false）
        wrong = picks and not [x for x in picks if x in ids]
        empty = not picks and not (reply or {}).get("not_here")
        if reply is not None and (wrong or empty) and not reply.get("enough") and not fix_used:
            fix_used = True
            fix = _p("pick_fix", bad="、".join(picks), ids="、".join(ids)) if wrong else _p("pick_empty", ids="、".join(ids))
            reply = ask("pick_fix", _p("pick_system"), user + "\n" + fix, [img], PICK_SCHEMA, timeout)
            picks = _ids((reply or {}).get("picks"))
        if reply is None:
            notes.append("挑格子的回覆不能用（不是 JSON），照這一張回答")
            break
        good = [x for x in dict.fromkeys(picks) if x in ids]
        v["asks"].append({"png": png, "picks": picks, "good": good, "enough": bool(reply.get("enough")),
                          "not_here": bool(reply.get("not_here")), "why": str(reply.get("why") or "")})
        if reply.get("not_here") and v["parent"] is not None:
            parent = views[v["parent"]]
            if back_used:
                notes.append("放大的圖裡又說不在這裡，照上一張回答")
                finals = [parent]
                break
            back_used = True
            excluded.setdefault(parent["n"], set()).update(v["came_from"])
            v = parent
            continue
        if reply.get("enough") or not good:
            if reply.get("not_here"):
                notes.append("模型說要找的東西不在這張圖上")
            elif not reply.get("enough"):
                notes.append("模型沒有挑格子（找不到或看不清楚），照這一張回答" if not picks else
                             f"挑的編號都不在這張圖上（{'、'.join(picks)}），照這一張回答")
            break
        chosen = [c for c in grid if c["id"] in good]
        blocks = [b for b in v["blocks"] if b["id"] in good]
        if blocks and not chosen and len(blocks) == 1:
            child = src.view(None, block=blocks[0]["block"])
            kids = [(child, span(child["rect"]) <= src.min_size * 1.001, [blocks[0]["id"]])]
        else:
            rects = [c["world"] for c in chosen] + [b["window"] for b in blocks]
            names = [c["id"] for c in chosen] + [b["id"] for b in blocks]
            planned = []
            pad = margin(v["frame"])
            for rect, members in groups(rects):
                rect, limit = fit(grow(rect, pad, src.bounds), src.min_size, src.bounds)
                planned.append((rect, limit, [names[i] for i in members]))
            if len(planned) == 1 and span(planned[0][0]) >= NO_ZOOM * span(v["rect"]):
                notes.append("挑的範圍跟這一張差不多大，不放大，照這一張回答")
                break
            kids = [(src.view(rect), limit, members) for rect, limit, members in planned]
        made = []
        for child, limit, members in kids:
            child.update(n=len(views), parent=v["n"], depth=v["depth"] + 1, label=_label(members), limit=limit, came_from=members, asks=[],
                         sent=sent_frame(child["frame"], child["content"]))
            views.append(child)
            made.append(child)
        if len(made) > 1:
            finals = made
            break
        v = made[0]
    finals = finals or [v]
    shown = finals if finals == [root] else [root] + finals
    imgs, lines = [], []
    for k, fv in enumerate(shown, 1):
        img = compose(fv["content"], fv["frame"], _strip(fv, views, w0, False), overview=src.overview(fv))
        fv["final_png"] = save(f"final{k}.png", img)
        imgs.append(img)
        lines.append(_p("image_line", n=k, where=_p("where_whole") if fv is root and len(shown) > 1 else where(fv, views, w0)))
    one = len(shown) == 1
    reply = ask("answer", _p("answer_system"), _p("answer" if one else "answer_text", question=question, images="\n".join(lines)), imgs,
                ANSWER_SCHEMA if one else TEXT_SCHEMA, max(10, deadline - time.time()))

    def take(raw, box_views, box_imgs):
        """模型回的框 → 核對過、換回原圖座標的框（第幾張照回答用的圖 shown 算）。"""
        out = []
        for b in raw or []:
            name = str(b.get("label") or "").strip() or "（沒有名稱）"
            got = _box(b.get("image"), b.get("box_2d"), box_views, box_imgs, notes, name)
            if got:
                got["image"] += len(shown) - len(box_views)
                out.append(dict(got, label=name, box_2d=b["box_2d"], dist=src.dist(*got["center"])))
        return out
    boxes, boxes_again = take((reply or {}).get("boxes"), shown, imgs), False
    if not one and reply is not None:
        said = str(reply.get("answer") or "")
        zlines = [_p("image_line", n=k, where=where(fv, views, w0)) for k, fv in enumerate(finals, 1)]
        got_boxes = ask("boxes", _p("answer_system"), _p("boxes", question=question, answer=said, images="\n".join(zlines)),
                        imgs[1:], BOXES_SCHEMA, max(10, deadline - time.time()))
        boxes = take((got_boxes or {}).get("boxes"), finals, imgs[1:])
        if not boxes:      # 放大的圖上沒有可以用的框（回空的、不能用、都被略過）：整張＋放大的圖再問一次，一個工作一次
            boxes_again = True
            got_boxes = ask("boxes_all", _p("answer_system"), _p("boxes_all", question=question, answer=said, images="\n".join(lines)),
                            imgs, BOXES_SCHEMA, max(10, deadline - time.time()))
            boxes = take((got_boxes or {}).get("boxes"), shown, imgs)
    reboxed = 0
    for b in boxes:
        fv = shown[b["image"] - 1]
        if fv["parent"] is None or reboxed >= MAX_REBOX or not _touches(fv["sent"], imgs[b["image"] - 1].size, b["box_2d"]):
            continue
        reboxed += 1
        parent = views[fv["parent"]]
        pimg = compose(parent["content"], parent["frame"], _strip(parent, views, w0, False), overview=src.overview(parent))
        save(f"rebox{reboxed}.png", pimg)
        again = ask("rebox", _p("answer_system"), _p("rebox", label=b["label"]), [pimg], BOX_SCHEMA, max(10, deadline - time.time()))
        got = _box(1, (again or {}).get("box_2d"), [parent], [pimg], [], b["label"])
        if got and all(_sides(parent["sent"], pimg.size, again["box_2d"])):
            notes.append(f"「{b['label']}」在放大的圖裡碰到邊，用上一層重框，回來的框把整個畫面都框住了（不算框到），照原本的框")
        elif got:
            b.update(world=got["world"], center=got["center"], dist=src.dist(*got["center"]), rebox=parent["n"])
            notes.append(f"「{b['label']}」在放大的圖裡碰到邊，用上一層的圖重框")
        else:
            notes.append(f"「{b['label']}」在放大的圖裡碰到邊，用上一層重框沒有成功，照原本的框")
    found = []
    if find:
        schema = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": list(find)}, "image": {"type": "integer"}, "box_2d": {"type": "array", "items": {"type": "integer"}}},
            "required": ["kind", "image", "box_2d"]}}}, "required": ["items"]}
        got_all = ask("find", _p("find_system"), _p("find", kinds="、".join(find), images="\n".join(lines)), imgs, schema,
                      max(10, deadline - time.time()))
        for it in (got_all or {}).get("items") or []:
            kind = it.get("kind")
            got = _box(it.get("image"), it.get("box_2d"), shown, imgs, [], kind) if kind in find else None
            if not got:
                continue
            if any(f["kind"] == kind and (_inside(f["world"], got["center"]) or _inside(got["world"], f["center"])) for f in found):
                continue
            found.append(dict(got, kind=kind, dist=src.dist(*got["center"])))
        text = str((reply or {}).get("answer") or "")
        for kind in find:
            count = sum(1 for f in found if f["kind"] == kind)
            if count and _denies(text, kind):
                notes.append(f"回答說沒有「{kind}」，但框出了 {count} 個（見〈一定要找的〉）")
    return {"views": views, "finals": [fv["n"] for fv in finals], "shown": [fv["n"] for fv in shown],
            "answer": None if reply is None else str(reply.get("answer") or ""), "boxes": boxes, "boxes_again": boxes_again, "notes": notes,
            "find": list(find or []), "found": found}


def _box(i, box, shown, imgs, notes, name):
    """模型的一個框（第幾張圖、box_2d，照送出去的那一張）→ {"image", "world", "center"}；寫錯、中心不在畫面裡（補的白邊、下面那一條）的回 None（寫進 notes）。"""
    if not isinstance(i, int) or not 1 <= i <= len(shown) or not isinstance(box, list) or len(box) != 4 \
            or not all(isinstance(x, (int, float)) for x in box):
        notes.append(f"略過一個框（{name}）：第幾張圖或 box_2d 寫錯")
        return None
    world, inside = box_to_world(shown[i - 1]["sent"], imgs[i - 1].size, box)
    if not inside:
        notes.append(f"略過一個框（{name}）：框的中心不在畫面裡（框到下面的說明或邊上）")
        return None
    return {"image": i, "world": world, "center": [(world[0] + world[2]) / 2, (world[1] + world[3]) / 2]}


def _sides(frame, size, box):
    """框（0～1000）碰到畫面那一塊的哪幾邊（離邊不到 EDGE＝長邊的比例）→ [左, 上, 右, 下]：四邊都碰到＝框住了整個畫面，沒有指出東西在哪。"""
    W, H = size
    y1, x1, y2, x2 = [float(b) for b in box]
    u1, u2 = sorted((x1 * W / 1000, x2 * W / 1000))
    v1, v2 = sorted((y1 * H / 1000, y2 * H / 1000))
    ax, ay, aw, ah = frame["area"]
    m = EDGE * max(aw, ah)
    return [u1 <= ax + m, v1 <= ay + m, u2 >= ax + aw - m, v2 >= ay + ah - m]


def _touches(frame, size, box):
    """框碰到畫面那一塊的任何一邊＝東西可能被切掉（用上一層的圖重框）。"""
    return any(_sides(frame, size, box))


def _inside(rect, pt):
    return rect[0] <= pt[0] <= rect[2] and rect[1] <= pt[1] <= rect[3]


def _denies(text, kind):
    """回答的字在同一句（到逗號、句號為止）裡說「沒有…<種類>」。"""
    return any(kind in frag for frag in re.findall(r"沒有[^。；;，,！!？?\n]*", text))
