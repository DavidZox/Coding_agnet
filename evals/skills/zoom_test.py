"""切塊、編號與放大（image_zoom、vision/zoom.py）的自我測試：不用真的模型——本機的假 Ollama 照寫好的動作一則一則回
（"dot"＝在收到的圖上找紅點、挑它所在的那一格；"box_dot"＝框紅點（從放得最大的那一張找起）；"rebox_dot"＝重框時框紅點；"find_dot"＝一定要找的：
每一張看得到紅點的都框成「人」、另外在第一張框一個「車輛」；"edge"＝框畫面的左上角（碰到邊）；"enough"＝夠清楚了；dict＝照寫的回；"garbage"＝不是 JSON），
記下每次收到的圖與提示詞。收到的圖直的補白成正方形、橫的照原樣：假模型跟真的一樣只看圖，自己找畫面在哪（_picture）。
照片是程式畫的圖（灰色的雜物＋一個紅點，答案程式知道），地圖用 map_test 的假場域（site_map --at 的局部圖與它的 .json）。
每個情境跑完刪掉自己的存檔（logs/image_zoom_jobs/<編號>/、logs/site_map/ 的圖）。"""
import base64
import io
import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading

from selftest import PROJECT, SCRIPTS, Skip, assert_error, first_line, run_script

DOT = (255, 0, 0)


def _need():
    try:
        import PIL  # noqa: F401
        import ollama  # noqa: F401
    except ImportError as e:
        raise Skip(f"缺少 {e.name}")


def _zoom():
    if PROJECT not in sys.path:
        sys.path.insert(0, PROJECT)
    from vision import zoom
    return zoom


def _photo(path, size, dot, radius=16, seed=7):
    """灰色的雜物（大小不一的方框）＋一個紅點（答案）→ PNG。"""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    im = Image.new("RGB", size, (235, 235, 230))
    dr = ImageDraw.Draw(im)
    for _ in range(60):
        x, y, w, h, g = rnd.randrange(size[0]), rnd.randrange(size[1]), rnd.randrange(20, 200), rnd.randrange(20, 200), rnd.randrange(80, 200)
        dr.rectangle([x, y, x + w, y + h], outline=(g, g, g), width=3)
    dr.ellipse([dot[0] - radius, dot[1] - radius, dot[0] + radius, dot[1] + radius], fill=DOT)
    im.save(path)


def _picture(im):
    """收到的圖上畫面那一塊 (x0, y0, x1, y1)：從上面第一列不是全白的開始，到下一列全白的為止（畫的照片底色不是白的；畫面跟下面那一條之間
    有全白的幾列，補的白邊也是全白）。"""
    W, H = im.size
    px = im.load()
    blank = [all(px[x, y] == (255, 255, 255) for x in range(0, W, 2)) for y in range(H)]
    y0 = blank.index(False)
    y1 = blank.index(True, y0) if True in blank[y0:] else H
    cols = [x for x in range(W) if any(px[x, y] != (255, 255, 255) for y in range(y0, y1, 3))]
    return cols[0], y0, cols[-1] + 1, y1


def _find_dot(im, box):
    """圖上 box（畫面那一塊）裡的紅點中心 → 整張圖上的 (u, v)；沒有回 None（灰掉的格子裡的紅點會變暗，找不到）。"""
    x0, y0, x1, y1 = box
    px = im.load()
    pts = [(x + 0.5, y + 0.5) for y in range(y0, y1) for x in range(x0, x1) if px[x, y][0] > 200 and px[x, y][1] < 70 and px[x, y][2] < 70]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else None


def _box_at(u, v, size, half=8):
    """(u, v) 附近 ±half 像素的框 → box_2d（0～1000，照整張圖）。"""
    W, H = size
    return [round((v - half) / H * 1000), round((u - half) / W * 1000), round((v + half) / H * 1000), round((u + half) / W * 1000)]


class _Fake:
    """本機的假 Ollama（看的是收到的圖：畫面那一塊自己找）。"""

    def __init__(self, actions):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from PIL import Image
        fake, self.actions, self.seen = self, list(actions), []

        def reply(act, imgs):
            if act == "garbage":
                return "這不是 JSON"
            if isinstance(act, dict):
                return json.dumps(act, ensure_ascii=False)
            if act == "enough":
                return json.dumps({"picks": [], "enough": True, "not_here": False, "why": "看得夠清楚"})
            if act == "dot":
                im = imgs[0]
                x0, y0, x1, y1 = _picture(im)
                u, v = _find_dot(im, (x0, y0, x1, y1))
                cell = min(2, int((v - y0) * 3 / (y1 - y0))) * 3 + min(2, int((u - x0) * 3 / (x1 - x0))) + 1
                return json.dumps({"picks": [str(cell)], "enough": False, "not_here": False, "why": "紅點在這一格"})
            if act == "edge":
                x0, y0, _, _ = _picture(imgs[0])
                return json.dumps({"boxes": [{"image": 1, "label": "紅點", "box_2d": _box_at(x0 + 15, y0 + 15, imgs[0].size, 15)}]}, ensure_ascii=False)
            if act in ("rebox_dot", "find_dot"):
                boxes = []
                for k, im in enumerate(imgs, 1):
                    hit = _find_dot(im, _picture(im))
                    if hit:
                        boxes.append((k, _box_at(*hit, im.size)))
                if act == "rebox_dot":
                    return json.dumps({"box_2d": boxes[0][1] if boxes else [0, 0, 10, 10]})
                items = [{"kind": "人", "image": k, "box_2d": b} for k, b in boxes] + [{"kind": "車輛", "image": 1, "box_2d": [80, 80, 120, 120]}]
                return json.dumps({"items": items}, ensure_ascii=False)
            for k, im in reversed(list(enumerate(imgs, 1))):  # box_dot：從放得最大的那一張（最後一張）找起
                hit = _find_dot(im, _picture(im))
                if hit:
                    return json.dumps({"answer": "紅點在這裡", "boxes": [{"image": k, "label": "紅點", "box_2d": _box_at(*hit, im.size)}]}, ensure_ascii=False)
            return json.dumps({"answer": "看不到紅點", "boxes": []}, ensure_ascii=False)

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                msgs = body.get("messages") or [{}]
                imgs = [Image.open(io.BytesIO(base64.b64decode(b))).convert("RGB") for b in msgs[-1].get("images") or []]
                fake.seen.append({"system": msgs[0].get("content") if msgs[0].get("role") == "system" else "", "user": msgs[-1].get("content") or "",
                                  "sizes": [im.size for im in imgs], "model": body.get("model")})
                act = fake.actions.pop(0) if fake.actions else "enough"
                data = json.dumps({"model": body.get("model"), "created_at": "2026-12-02T00:00:00Z",
                                   "message": {"role": "assistant", "content": reply(act, imgs)}, "done": True}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _zoom_run(actions, *args, d=None, env=None):
    """假 Ollama 照 actions 回，執行 image_zoom（env＝另外的環境變數）→ (輸出, 假 Ollama, 存檔的目錄或 None)。"""
    fake = _Fake(actions)
    try:
        out = run_script("image_zoom_cmd.py", *args, cwd=d, env=dict(env or {}, OLLAMA_HOST=fake.url))[1]
    finally:
        fake.close()
    m = re.search(r"存檔：?(\S+?)）?$", out.strip().splitlines()[-1]) if out.strip() else None
    jdir = m.group(1) if m and os.path.isdir(m.group(1)) else None
    return out, fake, jdir


def _center(out):
    m = re.search(r"中心 (-?[\d.]+), (-?[\d.]+)", out)
    return (float(m.group(1)), float(m.group(2))) if m else None


def t_zoom_pure():
    """vision/zoom 的純函式：格子由左而右、由上而下編號；地圖的 frame（y 往上）換算來回一致；框換回原圖（中心在下面那一條的不算）；
    相鄰的（邊或角）合成一塊、離得遠的各自一塊；四邊多看、切在原圖裡；放大的範圍一律撐成正方形（到原圖的細度撐成最小的範圍）並移進原圖；
    照片從原圖重新截——給模型的圖直的補白成正方形、橫的照原樣（待辦 #93、設計筆記 2.237），在每一層的圖上找紅點、照 sent_frame 換回原圖，
    跟畫的位置對得上"""
    _need()
    zoom = _zoom()
    from PIL import Image
    f = {"origin": [-3.0, 4.0], "scale": [0.01, -0.01], "area": [56, 56, 600, 600]}
    cs = zoom.cells(f)
    near = lambda a, b, t=1e-6: all(abs(x - y) < t for x, y in zip(a, b))          # noqa: E731
    assert [c["id"] for c in cs] == [str(i) for i in range(1, 10)] and near(cs[0]["world"], [-3.0, 2.0, -1.0, 4.0]) and near(cs[8]["world"], [1.0, -2.0, 3.0, 0.0]), cs
    assert near(zoom.to_world(f, *zoom.to_canvas(f, 1.234, -0.5)), (1.234, -0.5)) and near(zoom.area_world(f), [-3.0, -2.0, 3.0, 4.0])
    size = (712, 712 + zoom.STRIP_PX)
    world, inside = zoom.box_to_world(f, size, [380, 380, 420, 420])
    assert inside and world[0] < world[2] and world[1] < world[3], world
    assert not zoom.box_to_world(f, size, [950, 100, 990, 200])[1], "框的中心在下面那一條：不算"
    r = [c["world"] for c in cs]
    assert [g[1] for g in zoom.groups([r[0], r[1]])] == [[0, 1]] and [g[1] for g in zoom.groups([r[0], r[4]])] == [[0, 1]], "邊、角碰在一起的合成一塊"
    assert [g[1] for g in zoom.groups([r[8], r[0]])] == [[0], [1]], "離得遠的各自一塊，照先挑的排"
    assert near(zoom.grow([0, 0, 100, 100], (15, 15)), [-15, -15, 115, 115]) and near(zoom.grow([0, 0, 100, 100], (15, 15), [0, 0, 1000, 1000]), [0, 0, 115, 115])
    assert near(zoom.margin(f), (0.3, 0.3)), "四邊多看一格（2 m）的 OVERLAP"
    two = zoom.grow(zoom.groups([r[1], r[4]])[0][0], zoom.margin(f))
    assert zoom.span(two) < zoom.NO_ZOOM * zoom.span(zoom.area_world(f)), ("挑相鄰的兩格要放大（以前照範圍多看，大到不放大）", two)
    assert zoom._ids([",5", " 2、6 ", "第3格", "b2", "[7]", ""]) == ["5", "2", "6", "3", "B2", "7"], "一個字串寫好幾個編號的拆開"
    assert zoom.fit([990, 10, 1000, 30], 128, [0, 0, 1000, 1000]) == ([872.0, 0, 1000, 128.0], True)
    assert zoom.fit([0, 0, 300, 200], 128) == ([0, -50.0, 300, 250.0], False) and zoom.fit([0, 0, 300, 200], 128, [0, 0, 1000, 1000]) == ([0, 0, 300, 300.0], False) \
        and zoom.fit([0, 0, 300, 200], 128, [0, 0, 300, 220]) == ([0, 0, 300, 220], False), \
        "放大的範圍撐成正方形、移進原圖，比原圖大的那一邊切成原圖（一直挑左右兩格不會越放越扁，設計筆記 2.237）"
    assert zoom.PICK_SCHEMA["properties"]["picks"]["items"] == {"type": ["integer", "string"]} and zoom._ids([5, "B1", ", 6"]) == ["5", "B1", "6"], \
        ("挑格子的編號數字或字串都收（待辦 #92）", zoom.PICK_SCHEMA["properties"]["picks"])
    d = tempfile.mkdtemp(prefix="zoom_")
    try:
        for size, (dx, dy) in (((3000, 2000), (2210, 1530)), ((1400, 3000), (380, 2450))):
            _photo(os.path.join(d, "p.png"), size, (dx, dy))
            img = Image.open(os.path.join(d, "p.png")).convert("RGB")
            rect = whole = [0, 0, *size]
            for level, tol in ((0, 4.0), (1, 2.0), (2, 1.0)):
                content, fr = zoom.photo_area(img, rect)
                canvas = zoom.compose(content, fr, ["經過"], overview=(img, {"origin": [0, 0], "scale": [1, 1], "area": [0, 0, *size]}, rect),
                                      picks=zoom.cells(fr))
                W, H = content.size[0], content.size[1] + zoom.STRIP_PX
                assert canvas.size == ((H, H) if H > W else (W, H)), ("直的補白成正方形、橫的照原樣（待辦 #93）", size, level, canvas.size, content.size)
                assert not level or abs(content.size[0] - content.size[1]) <= 0.01 * max(content.size), ("放大的是正方形（對齊到整數像素差一點）", size, level, content.size)
                sent = zoom.sent_frame(fr, content)
                ax, ay, aw, ah = sent["area"]
                x, y = zoom.to_world(sent, *_find_dot(canvas, (ax, ay, ax + aw, ay + ah)))
                assert abs(x - dx) < tol and abs(y - dy) < tol, (f"{size} 第 {level} 層的紅點換回原圖", x, y)
                world, inside = zoom.box_to_world(sent, canvas.size, _box_at(*zoom.to_canvas(sent, dx, dy), canvas.size))
                assert inside and abs((world[0] + world[2]) / 2 - dx) < tol and abs((world[1] + world[3]) / 2 - dy) < tol, ("框照送出去的那一張換回原圖", world)
                cell = next(c for c in zoom.cells(fr) if c["world"][0] <= dx <= c["world"][2] and c["world"][1] <= dy <= c["world"][3])
                rect, _ = zoom.fit(zoom.grow(cell["world"], zoom.margin(fr), whole), zoom.MIN_SRC_PX, whole)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_zoom_photo_flow():
    """image_zoom：模型（假的）在收到的圖上找紅點、挑那一格，程式從原圖重新截出來放大兩層，最後框紅點——位置換回原圖的像素跟畫的對得上；
    每一張圖長邊 1024 加下面一條：整張（橫的）照原樣 1024×833，放大的是正方形、加下面一條變直的，左右補白成 1174×1174；
    提示詞有問題與可以挑的編號；存檔有每一張圖（就是送給模型的那一張）、job.json、calls.jsonl（每次呼叫一行）"""
    _need()
    d = tempfile.mkdtemp(prefix="zoom_")
    jdir = None
    try:
        _photo(os.path.join(d, "shot.png"), (3000, 2000), (1500, 1700))
        out, fake, jdir = _zoom_run(["dot", "dot", "enough", "box_dot", "box_dot"], "shot.png", "紅點在哪", d=d)
        assert first_line(out).startswith("[PASS] 影像的放大：紅點在哪——紅點在這裡"), out
        assert "## 位置（1 個；程式從框換算成原圖的像素）" in out and "## 經過（放大 2 層、模型呼叫 5 次" in out, out
        assert "## 注意" not in out, ("模型說夠清楚了：不寫注意（以前寫成「沒有挑格子」）", out)
        cx, cy = _center(out)
        assert abs(cx - 1500) <= 3 and abs(cy - 1700) <= 3, ("紅點換回原圖", cx, cy, out)
        assert "- 整張圖（3000×2000 像素）：挑 8——紅點在這一格" in out and "整張 → 第 8 格 → 第 8 格" in out, out
        zoom = _zoom()
        assert [s["sizes"] for s in fake.seen] == [[(1024, 833)], [(1174, 1174)], [(1174, 1174)], [(1024, 833), (1174, 1174)], [(1174, 1174)]], \
            ("直的補白成正方形、橫的照原樣（待辦 #93）", fake.seen)
        assert "問題：紅點在哪" in fake.seen[0]["user"] and "可以挑的編號：1、2、3、4、5、6、7、8、9" in fake.seen[0]["user"], fake.seen[0]["user"]
        assert "黃色的格線" in fake.seen[0]["system"] and "圖 1：整張圖（全貌；細節看後面放大的圖）" in fake.seen[3]["user"] \
            and "圖 2：整張 → 第 8 格 → 第 8 格（放大" in fake.seen[3]["user"] and len(fake.seen[3]["sizes"]) == 2, ("回答時一定附上整張", fake.seen[3])
        assert len(fake.seen[4]["sizes"]) == 1 and "你剛才的回答：紅點在這裡" in fake.seen[4]["user"] \
            and "圖 1：整張 → 第 8 格 → 第 8 格（放大" in fake.seen[4]["user"], ("框另外問、只給放大的圖", fake.seen[4])
        assert "- 紅點：圖 2，原圖" in out and "## 一定要找的" not in out, out
        assert jdir and sorted(x for x in os.listdir(jdir) if x.endswith(".png")) == ["final1.png", "final2.png", "view0.png", "view1.png", "view2.png"], jdir
        with open(os.path.join(jdir, "calls.jsonl"), encoding="utf-8") as fh:
            assert [json.loads(line)["step"] for line in fh] == ["pick", "pick", "pick", "answer", "boxes"]
        with open(os.path.join(jdir, "job.json"), encoding="utf-8") as fh:
            job = json.load(fh)
        assert job["mode"] == "photo" and job["finals"] == [2] and [v["label"] for v in job["views"]] == ["整張", "第 8 格", "第 8 格"], job["views"]
        from PIL import Image
        assert Image.open(os.path.join(jdir, "view1.png")).size == (1174, 1174) and job["views"][1]["sent"]["area"] == [75, 0, 1024, 1024] \
            and job["views"][0]["sent"]["area"] == [0, 0, 1024, 683], ("存的圖就是送給模型的那一張；畫面那一塊在補白之後的位置", job["views"][1]["sent"])
    finally:
        shutil.rmtree(d, ignore_errors=True)
        if jdir:
            shutil.rmtree(jdir, ignore_errors=True)


def t_zoom_stops():
    """什麼時候停由程式決定：放大到第 3 層就回答（模型還想挑也不問）；範圍小到原圖的細度撐成最小的範圍、不再往下（寫「到原圖的細度」）；
    挑的範圍跟整張差不多大不放大；整張比最小的範圍還小直接回答"""
    _need()
    d = tempfile.mkdtemp(prefix="zoom_")
    jdirs = []
    try:
        _photo(os.path.join(d, "big.png"), (4000, 3000), (2900, 700))
        out, fake, jdir = _zoom_run(["dot", "dot", "dot", "box_dot", "box_dot"], "big.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "## 經過（放大 3 層、模型呼叫 5 次" in out and len(fake.seen) == 5 and abs(_center(out)[0] - 2900) <= 3, out
        _photo(os.path.join(d, "small.png"), (600, 400), (450, 120), radius=6)
        out, fake, jdir = _zoom_run(["dot", "dot", "box_dot", "box_dot"], "small.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "## 經過（放大 2 層、模型呼叫 4 次" in out and "（到原圖的細度）：回答" in out and len(fake.seen) == 4, out
        everything = {"picks": [str(i) for i in range(1, 10)], "enough": False, "not_here": False, "why": "全部都要看"}
        out, fake, jdir = _zoom_run([everything, "box_dot"], "small.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "## 經過（放大 0 層、模型呼叫 2 次" in out and "挑的範圍跟這一張差不多大，不放大" in out, out
        _photo(os.path.join(d, "tiny.png"), (100, 80), (50, 40), radius=5)
        out, fake, jdir = _zoom_run(["box_dot"], "tiny.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "## 經過（放大 0 層、模型呼叫 1 次" in out and "整張圖（到原圖的細度）：回答" in out, out
    finally:
        shutil.rmtree(d, ignore_errors=True)
        for j in jdirs:
            if j:
                shutil.rmtree(j, ignore_errors=True)


def t_zoom_merge_back_fix():
    """挑好幾格：相鄰的合成一塊放大、離得遠的各自放大並一起回答（兩張圖）；「這裡面沒有」退回上一張、看過的格子灰掉（紅點不在那裡）再挑；
    挑的編號不在圖上再問一次（附可以挑的編號），還是不在就照這一張回答；清單是空的、卻說還要放大也再問一次（待辦 #92；三種回法——要放大、
    夠清楚了、不在這裡——一行一種都列，以前漏了不在這裡），再問挑了數字（9）就照那一格放大、說不在這裡就退回上一張，還是空的才照這一張回答"""
    _need()
    d = tempfile.mkdtemp(prefix="zoom_")
    jdirs = []
    pick = lambda *ids: {"picks": list(ids), "enough": False, "not_here": False, "why": "要看"}      # noqa: E731
    try:
        _photo(os.path.join(d, "shot.png"), (3000, 2000), (2600, 1750))
        out, fake, jdir = _zoom_run([pick(", 1、2"), "enough", {"answer": "沒有"}, {"boxes": []}], "shot.png", "左上有什麼", d=d)
        jdirs.append(jdir)
        assert "挑 1、2——要看" in out and "整張 → 第 1、2 格（放大" in out and len(fake.seen[2]["sizes"]) == 2, out
        out, fake, jdir = _zoom_run([pick("1", "9"), "box_dot", "box_dot"], "shot.png", "兩個角落有什麼", d=d)
        jdirs.append(jdir)
        assert len(fake.seen) == 3 and len(fake.seen[1]["sizes"]) == 3 and "圖 1：整張圖（全貌" in fake.seen[1]["user"] \
            and "圖 2：整張 → 第 1 格" in fake.seen[1]["user"] and "圖 3：整張 → 第 9 格" in fake.seen[1]["user"], fake.seen
        assert len(fake.seen[2]["sizes"]) == 2 and "圖 1：整張 → 第 1 格" in fake.seen[2]["user"] and "圖 2：整張 → 第 9 格" in fake.seen[2]["user"], \
            ("框只給放大的兩張", fake.seen[2])
        assert "- 紅點：圖 3" in out and abs(_center(out)[0] - 2600) <= 3, out
        out, fake, jdir = _zoom_run([pick("1"), {"picks": [], "enough": False, "not_here": True, "why": "這裡沒有紅點"}, "dot", "enough", "box_dot",
                                     "box_dot"],
                                    "shot.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "灰掉的 1" in fake.seen[2]["user"] and "第 1 格（放大" in out and "不在這裡，退回上一張——這裡沒有紅點" in out, (fake.seen[2]["user"], out)
        assert "挑 9——紅點在這一格" in out and abs(_center(out)[1] - 1750) <= 3 and os.path.isfile(os.path.join(jdir, "view0b.png")), out
        out, fake, jdir = _zoom_run([pick("12"), pick("13"), {"answer": "看不清楚", "boxes": []}], "shot.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "沒有這幾個編號：12。可以挑的是：1、2、3" in fake.seen[1]["user"] and "挑的編號不在圖上（13）" in out \
            and "挑的編號都不在這張圖上（13），照這一張回答" in out and len(fake.seen) == 3, (fake.seen[1]["user"], out)
        empty = {"picks": [], "enough": False, "not_here": False, "why": "看不到"}
        out, fake, jdir = _zoom_run([empty, empty, {"answer": "看不到", "boxes": []}], "shot.png", "紫色的星形在哪", d=d)
        jdirs.append(jdir)
        assert "picks 是空的，可是 enough、not_here 都是 false" in fake.seen[1]["user"] and "可以挑的是：1、2、3" in fake.seen[1]["user"] \
            and "模型沒有挑格子（找不到或看不清楚），照這一張回答" in out and len(fake.seen) == 3, (fake.seen[1]["user"], out)
        fix = fake.seen[1]["user"].rsplit("picks 是空的", 1)[1]
        ways = [k for k in _zoom().PICK_SCHEMA["required"] if k != "why" and any(x.startswith("- ") and k in x for x in fix.splitlines())]
        assert ways == ["picks", "enough", "not_here"], ("再問時三種回法一行一種都列（以前漏了不在這裡）", fix)
        out, fake, jdir = _zoom_run([pick("1"), empty, dict(empty, not_here=True, why="這裡沒有紅點"), "dot", "enough", "box_dot", "box_dot"],
                                    "shot.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "picks 是空的" in fake.seen[2]["user"] and "灰掉的 1" in fake.seen[3]["user"] and "不在這裡，退回上一張——這裡沒有紅點" in out \
            and abs(_center(out)[0] - 2600) <= 3, ("再問時說不在這裡：退回上一張、看過的格子灰掉", out)
        out, fake, jdir = _zoom_run([dict(empty, why="要放大"), {"picks": [9], "enough": False, "not_here": False, "why": "紅點在第 9 格"},
                                     "enough", "box_dot", "box_dot"], "shot.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "挑 9——紅點在第 9 格" in out and "整張 → 第 9 格（放大" in out and abs(_center(out)[0] - 2600) <= 3, out
    finally:
        shutil.rmtree(d, ignore_errors=True)
        for j in jdirs:
            if j:
                shutil.rmtree(j, ignore_errors=True)


def t_zoom_answer_checks():
    """回答的框由程式核對：第幾張圖寫錯、框的中心在下面那一條的都略過並寫進〈注意〉；回答不是 JSON 回 [ERROR]（附存檔的目錄）"""
    _need()
    d = tempfile.mkdtemp(prefix="zoom_")
    jdirs = []
    try:
        _photo(os.path.join(d, "shot.png"), (1200, 900), (300, 300))
        boxes = [{"image": 1, "label": "好的", "box_2d": [100, 100, 200, 200]}, {"image": 3, "label": "第幾張錯", "box_2d": [1, 1, 2, 2]},
                 {"image": 1, "label": "說明那一條", "box_2d": [950, 100, 990, 200]}]
        out, fake, jdir = _zoom_run(["enough", {"answer": "有三樣", "boxes": boxes}], "shot.png", "有什麼", d=d)
        jdirs.append(jdir)
        assert "## 位置（1 個" in out and "- 好的：圖 1，原圖 x" in out and "略過一個框（第幾張錯）：第幾張圖或 box_2d 寫錯" in out \
            and "略過一個框（說明那一條）：框的中心不在畫面裡" in out, out
        out, fake, jdir = _zoom_run(["enough", "garbage"], "shot.png", "有什麼", d=d)
        jdirs.append(jdir)
        assert_error(out, "模型的回答不能用", "image_inspect", "存檔")
    finally:
        shutil.rmtree(d, ignore_errors=True)
        for j in jdirs:
            if j:
                shutil.rmtree(j, ignore_errors=True)


def t_zoom_errors():
    """參數與每一種 [ERROR]：沒給影像檔、沒給問題、不認得的選項、找不到（附相近的路徑）、不是影像、連不到 Ollama（不要重試）；
    問題有空白又沒加引號時，影像檔後面的全部當成問題"""
    _need()
    sys.path.insert(0, SCRIPTS)
    import image_zoom_cmd as iz
    assert iz.parse_args(["a.png", "紅點", "在哪"]) == ({"image": "a.png", "question": "紅點 在哪", "find": []}, None)
    assert iz.parse_args(["a.png", "--find", "人、車輛", "前方", "狀況"]) == ({"image": "a.png", "question": "前方 狀況", "find": ["人", "車輛"]}, None)
    assert iz.parse_args(["a.png", "狀況", "--find=人,人"])[0]["find"] == ["人"]
    for bad in (["a.png", "狀況", "--find"], ["a.png", "狀況", "--find="], ["a.png", "--find", "--x", "狀況"]):
        assert str(iz.parse_args(bad)[1]).startswith("[ERROR]"), bad
    d = tempfile.mkdtemp(prefix="zoom_")
    jdir = None
    try:
        _photo(os.path.join(d, "shot.png"), (300, 200), (100, 100), radius=5)
        with open(os.path.join(d, "notimg.png"), "w") as fh:
            fh.write("hello")
        assert_error(run_script("image_zoom_cmd.py", cwd=d)[1], "沒有給影像檔路徑", "用法")
        assert_error(run_script("image_zoom_cmd.py", "shot.png", cwd=d)[1], "沒有給問題", "用法")
        assert_error(run_script("image_zoom_cmd.py", "shot.png", "--depth", "2", cwd=d)[1], "不認得的選項 --depth")
        assert_error(run_script("image_zoom_cmd.py", "shor.png", "紅點在哪", cwd=d)[1], "找不到", "shot.png")
        assert_error(run_script("image_zoom_cmd.py", "notimg.png", "紅點在哪", cwd=d)[1], "不是可辨識的影像格式", "下一步")
        out = run_script("image_zoom_cmd.py", "shot.png", "紅點在哪", cwd=d, env={"OLLAMA_HOST": "http://127.0.0.1:9"})[1]
        assert_error(out, "Ollama", "不要重試", "存檔")
        jdir = out.rsplit("存檔：", 1)[-1].rstrip("）").strip()
    finally:
        shutil.rmtree(d, ignore_errors=True)
        if jdir and os.path.isdir(jdir):
            shutil.rmtree(jdir, ignore_errors=True)


def t_zoom_map():
    """site_map 的局部圖（旁邊有同名的 .json）當起點：可以挑障礙的分塊（只挑一塊照 site_map 的 --zoom 放大）、框換成地圖座標（公尺）與離焦點多遠——
    跟放大的那一張的 frame 換算的一致"""
    _need()
    import map_test
    sys.path.insert(0, SCRIPTS)
    if PROJECT not in sys.path:
        sys.path.insert(0, PROJECT)
    import site_map_cmd as sm
    from PIL import Image
    zoom = _zoom()
    root = tempfile.mkdtemp(prefix="zoom_map_")
    jdir = png = None
    try:
        map_test._scene(root)
        out = run_script("site_map_cmd.py", "--at", "9.5,5.0,1.5708", "--radius", "3.5", env={"RMF_MAPS_DIR": root})[1]
        png = out.splitlines()[-1].rsplit("：", 1)[-1]
        os.environ["RMF_MAPS_DIR"] = root
        try:
            path, _ = sm.locate(None)
        finally:
            os.environ.pop("RMF_MAPS_DIR", None)
        m = sm.load(path)
        f = sm.facts(m)
        loc = sm.local(m, f, sm.focus_point(m, f, "9.5,5.0,1.5708")[0], 3.5)
        ab = next(b for b in loc["blocks"] if b["box"][0] <= 8.9 <= b["box"][2] and b["box"][1] <= 6.9 <= b["box"][3])
        box = [450, 450, 520, 520]
        out, fake, jdir = _zoom_run([{"picks": [ab["id"]], "enough": False, "not_here": False, "why": "柱子"}, "enough",
                                     {"answer": "兩根柱子"}, {"boxes": [{"image": 1, "label": "柱子", "box_2d": box}]}], png, "柱子在哪")
        assert first_line(out).startswith("[PASS]") and "## 位置（1 個；程式從框換算成地圖座標（公尺））" in out and "離焦點" in out, out
        assert f"可以挑的編號：1、2、3、4、5、6、7、8、9、B1" in fake.seen[0]["user"] and f"挑 {ab['id']}——柱子" in out and "（7 m 見方）" in out, out
        with open(os.path.join(jdir, "job.json"), encoding="utf-8") as fh:
            job = json.load(fh)
        world, _ = zoom.box_to_world(job["views"][1]["sent"], Image.open(os.path.join(jdir, "final2.png")).size, box)
        cx, cy = _center(out)
        assert job["mode"] == "map" and abs(cx - (world[0] + world[2]) / 2) < 0.006 and abs(cy - (world[1] + world[3]) / 2) < 0.006, (cx, cy, world)
        assert job["views"][1]["frame"] == sm.local_frame(sm.zoom_view(m, f, sm.focus_point(m, f, "9.5,5.0,1.5708")[0], ab)), "只挑一塊：照 --zoom 放大"
        shutil.rmtree(jdir, ignore_errors=True)
        out, fake, jdir = _zoom_run([{"picks": ["2", "5"], "enough": False, "not_here": False, "why": "在兩格的交界"}, "enough",
                                     {"answer": "看到了"}, {"boxes": []}], png, "焦點的上方有什麼")
        assert "挑 2、5——在兩格的交界" in out and "整張 → 第 2、5 格（放大" in out and "差不多大" not in out, ("地圖上挑相鄰的兩格也放大", out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if jdir:
            shutil.rmtree(jdir, ignore_errors=True)
        if png:
            for x in os.listdir(os.path.dirname(png)):
                if x.startswith("SceneA-"):
                    os.remove(os.path.join(os.path.dirname(png), x))


def t_zoom_boxes_again():
    """有放大時框先只給放大的圖問；放大的圖上沒有可以用的框 → 整張＋放大的圖再問一次（框照整張＋放大的那一組換算，〈經過〉寫出來），
    還是沒有就寫沒有框。模型：沒設 VISION_MODEL 用 26b（ZOOM_MODEL），有設照設的"""
    _need()
    d = tempfile.mkdtemp(prefix="zoom_")
    jdirs = []
    try:
        _photo(os.path.join(d, "shot.png"), (3000, 2000), (1500, 1700))
        out, fake, jdir = _zoom_run(["dot", "enough", {"answer": "紅點在這裡"}, {"boxes": []}, "box_dot"], "shot.png", "紅點在哪", d=d,
                                    env={"VISION_MODEL": ""})
        jdirs.append(jdir)
        assert "## 位置（1 個；程式從框換算成原圖的像素）" in out and "- 紅點：圖 2，原圖" in out, out
        cx, cy = _center(out)
        assert abs(cx - 1500) <= 3 and abs(cy - 1700) <= 3, ("再問一次的框照整張＋放大的那一組換算", cx, cy, out)
        assert len(fake.seen) == 5 and len(fake.seen[3]["sizes"]) == 1 and len(fake.seen[4]["sizes"]) == 2, ("先只給放大的，再給整張＋放大的", fake.seen)
        assert "圖 1：整張圖（全貌；細節看後面放大的圖）" in fake.seen[4]["user"] and "你剛才的回答：紅點在這裡" in fake.seen[4]["user"] \
            and "圖 1 是整張" in fake.seen[4]["user"], fake.seen[4]["user"]
        assert "- 框：放大的圖上沒有框出東西，用整張＋放大的圖再框一次" in out and "秒、gemma4:26b）" in out, out
        assert {x["model"] for x in fake.seen} == {"gemma4:26b"}, ("沒設 VISION_MODEL 用 26b", fake.seen)
        with open(os.path.join(jdir, "calls.jsonl"), encoding="utf-8") as fh:
            assert [json.loads(line)["step"] for line in fh] == ["pick", "pick", "answer", "boxes", "boxes_all"]
        out, fake, jdir = _zoom_run(["dot", "enough", {"answer": "看不到"}, {"boxes": []}, {"boxes": []}], "shot.png", "紅點在哪", d=d,
                                    env={"VISION_MODEL": "gemma4:e4b"})
        jdirs.append(jdir)
        assert "## 位置（0 個" in out and "- 沒有框" in out and "再框一次" in out and len(fake.seen) == 5, ("兩次都沒有：照實寫沒有框", out)
        assert {x["model"] for x in fake.seen} == {"gemma4:e4b"} and "秒、gemma4:e4b）" in out, ("有設照設的", fake.seen)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        for j in jdirs:
            if j:
                shutil.rmtree(j, ignore_errors=True)


def t_zoom_rebox_find():
    """回答的框在放大的圖裡碰到邊：用上一層的圖重框（換成重框的位置，寫進〈注意〉；重框回來的框四邊都碰到＝框住整個畫面，不算、留原本的框）；--find 一定要找的：程式數（同一個東西在整張與放大的圖都框了只算一個）、
    列位置，回答說「沒有人、車輛」卻框出了的寫進〈注意〉；沒給 --find 不多問"""
    _need()
    d = tempfile.mkdtemp(prefix="zoom_")
    jdirs = []
    try:
        _photo(os.path.join(d, "shot.png"), (3000, 2000), (1500, 1700))
        out, fake, jdir = _zoom_run(["dot", "enough", {"answer": "紅點在這裡"}, "edge", "rebox_dot"], "shot.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "- 紅點：圖 2（碰到邊，用上一層的圖重框）" in out and "「紅點」在放大的圖裡碰到邊，用上一層的圖重框" in out, out
        assert len(fake.seen) == 5 and len(fake.seen[4]["sizes"]) == 1 and "碰到畫面的邊" in fake.seen[4]["user"], fake.seen[4]
        cx, cy = _center(out)
        assert abs(cx - 1500) <= 6 and abs(cy - 1700) <= 6, ("重框的位置換回原圖", cx, cy)
        out, fake, jdir = _zoom_run(["dot", "enough", {"answer": "紅點在這裡"}, "edge", {"box_2d": [0, 0, 1000, 1000]}], "shot.png", "紅點在哪", d=d)
        jdirs.append(jdir)
        assert "回來的框把整個畫面都框住了（不算框到），照原本的框" in out and "（碰到邊，用上一層的圖重框）" not in out, out
        with open(os.path.join(jdir, "job.json"), encoding="utf-8") as fh:
            r = json.load(fh)["views"][1]["rect"]
        cx, cy = _center(out)
        assert abs(cx - r[0]) < 0.05 * (r[2] - r[0]) and abs(cy - r[1]) < 0.05 * (r[3] - r[1]), ("留原本的框（放大的圖的左上角），不是整張的中心", cx, cy, r)
        out, fake, jdir = _zoom_run(["dot", "enough", {"answer": "前方沒有人、車輛或其他會動的東西。"}, {"boxes": []}, {"boxes": []}, "find_dot"],
                                    "shot.png", "前方通道的狀況", "--find", "人,車輛", d=d)
        jdirs.append(jdir)
        assert "## 一定要找的（程式數的：人 1 個、車輛 1 個）" in out and out.count("- 人：圖") == 1 and "- 車輛：圖 1" in out, out
        assert "回答說沒有「人」，但框出了 1 個" in out and "回答說沒有「車輛」，但框出了 1 個" in out, out
        assert "把圖上所有的「人、車輛」都框出來" in fake.seen[5]["user"] and len(fake.seen[5]["sizes"]) == 2, fake.seen[5]
        x, y = _center(out.split("## 一定要找的", 1)[1])
        assert abs(x - 1500) <= 6 and abs(y - 1700) <= 6, ("一定要找的位置換回原圖", x, y)
        out, fake, jdir = _zoom_run(["dot", "enough", {"answer": "左邊有一台機器人。"}, {"boxes": []}, {"boxes": []}, "find_dot"],
                                    "shot.png", "前方通道的狀況", "--find", "人", d=d)
        jdirs.append(jdir)
        assert "## 一定要找的（程式數的：人 1 個）" in out and "回答說沒有" not in out, ("「機器人」不算說沒有人", out)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        for j in jdirs:
            if j:
                shutil.rmtree(j, ignore_errors=True)
