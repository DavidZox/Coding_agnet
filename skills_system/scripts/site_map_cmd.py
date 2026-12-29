"""site_map：調度系統的場域地圖——站、路口、分支（由路口往外的每一條支線）、窄的路段，與現在的標記（交通管制區、能不能停等）
哪裡不一致（多模態第二步 24-2a，框架討論紀錄第 2 節〈多模態第二步（定案）〉；設計筆記 2.125、2.126）。

讀地圖套件的檔案（GeoJSON 拓譜圖、占據地圖與它的 YAML、map_info.yaml），不連 web_console、不改任何檔案；給人看的圖寫在 harness 的
logs/site_map/（有 Pillow 才畫）。地圖套件的位置：環境變數 RMF_MAPS_DIR，沒有設定時用讀法檔（rmf.service.json）的 maps 寫的。地圖：不寫＝地圖庫選用的那一張
（maps/active.yaml 的 rmf.map_scenario 與 map_filename；map.dir 是容器裡的路徑，不用）；maps/ 底下的名稱（資料夾，或「資料夾/檔名」）；
或 .geojson 的路徑。

- 主要節點：拿掉路段上的間隔點（segment_id）與沒有連任何路段的點；主要路段＝兩個主要節點之間（經過間隔點）的那一串。
- 分支：路網有環時，環上的點是核心；沒有環時，核心是離每個點最遠距離最短的那一點（照路段長度）。由核心往外，核心或路口
  （連 3 條以上）往外的每一個鄰點開始的整棵子樹是一個分支，入口是那個核心點或路口；分支裡的路口再往外的寫在下一層。
- 寬度：占據地圖照 map_server 的規則分成空地與障礙（佔用、未知）；沿著路線往兩側（跟路線垂直）量到障礙的距離加起來，取最小＝最窄的
  通道寬（不用離最近障礙的距離：走到路的盡頭時，前方的牆會被算成窄）。
- 不一致：可以停等的點別台要經過；死巷型的管制區（等於一個分支）容量比裡面的站多；管制區的點沒有連在一起、入口沒有接到區域；
  窄、有兩個以上的站、站都不在管制區裡的分支；分支裡有單行道。通道或路口型的管制區（不是分支）不比站數。
純函式 load、facts 給核對與測試直接用（不印、不寫檔）；parse_args(argv) 也是純函式。收據（_receipt_common）記看的是整張、局部還是放大、
哪一張地圖、圖存在哪裡與數量（整張：站、路口、分支；局部：障礙的分塊、附近的點、所在的管制區）。"""
import collections
import heapq
import json
import math
import os
import sys
import time

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
from agent_core.retrieval.geometry import closest as _closest, to_ring  # noqa: E402  點到線段、點到多邊形（跟位置共用）
from agent_core.common.settings import logs_path  # noqa: E402  圖存在 harness 的 logs/（名字只寫在那裡）
from skills_system.scripts._api_common import service_files  # noqa: E402
from skills_system.scripts._receipt_common import fail, main, result  # noqa: E402

ROBOT_M = 0.6
# 站的種類的中文名稱：跟調度系統的畫面一樣（fih_rmf_system/site_map.py 的 TYPE_LABELS）
TYPE_LABELS = {"WORKSTATION": "業務站點", "CHARGING_STATION": "充電站", "PARKING": "待命區停靠位", "TEMP_PARKING": "暫時停靠位（停靠區）",
               "QUEUE": "排隊位", "INTERSECTION": "路口、中繼點", "WAYPOINT": "路網點"}
STATION_TYPES = ("WORKSTATION", "CHARGING_STATION", "PARKING", "TEMP_PARKING", "QUEUE")
MARGIN_M = 2.0                  # 量寬度時路網周圍要算的範圍
LIST_MAX = 60                   # 每一節最多列幾筆
NARROWEST = 10                  # 最窄的路段列幾段
RADIUS_M = 3.0                  # 焦點的局部：半徑（公尺）
BLOCKS_MAX = 12                 # 焦點的局部：障礙的分塊最多列幾塊（照大小挑，其他寫「另有 N 塊小的」）
ZOOM_PAD_M = 0.3                # 放大一塊障礙：外框外面再多看幾公尺
ZOOM_MIN_M = 0.5                # 放大一塊障礙：半徑至少幾公尺
ZOOM_MAX_M = RADIUS_M / 2       # 放大一塊障礙：至少放大兩倍；一塊太大時只放大它對著路段的那一處
LOCAL_PX, PAD_PX = 800, 56      # 局部圖：地圖那一塊幾像素見方、四邊留白（寫座標）
USAGE = ("用法: scripts/site_map_cmd.py [地圖] [--robot 公尺] [--at 焦點 [--radius 公尺] [--zoom 編號]]\n"
         "  地圖：不寫＝地圖庫選用的那一張；maps/ 底下的名稱（資料夾，或「資料夾/檔名」）；或 .geojson 的路徑\n"
         "  --robot：機器人的寬（公尺，預設 0.6；兩台並排要兩倍寬）\n"
         "  --at：只看一個地方的附近——座標 x,y 或 x,y,朝向（地圖座標、公尺；朝向是弧度，0＝+x、逆時針為正）、站的 id 或名稱、管制區的名稱\n"
         "  --radius：--at 的半徑（公尺，預設 3，1～20）\n"
         "  --zoom：跟 --at 一起用，把那一塊障礙（B1、B2…，照 --at 列的編號）截出來放大")


def parse_args(argv):
    """→ (選項, 錯誤)。只解析，不讀檔。"""
    opts = {"map": None, "robot": ROBOT_M, "at": None, "radius": RADIUS_M, "zoom": None}
    i = 0
    argv = [x for a in argv for x in (a.split("=", 1) if a.startswith(("--at=", "--radius=", "--robot=", "--zoom=")) else [a])]
    while i < len(argv):
        a = argv[i]
        if a == "--zoom":
            if i + 1 >= len(argv) or not argv[i + 1].strip().upper().startswith("B") or not argv[i + 1].strip()[1:].isdigit():
                return opts, f"[ERROR] --zoom 後面要接障礙的編號（B1、B2…，照 --at 列的）。\n{USAGE}"
            opts["zoom"] = argv[i + 1].strip().upper()
            i += 2
            continue
        if a in ("--at", "--radius"):
            if i + 1 >= len(argv):
                return opts, f"[ERROR] {a} 後面要接{'焦點' if a == '--at' else '半徑（公尺）'}。\n{USAGE}"
            if a == "--at":
                opts["at"] = argv[i + 1].strip()
            else:
                try:
                    v = float(argv[i + 1])
                except ValueError:
                    return opts, f"[ERROR] --radius 要是數字（公尺），收到「{argv[i + 1]}」。\n{USAGE}"
                if not 1 <= v <= 20:
                    return opts, f"[ERROR] --radius 要在 1～20 m 之間，收到 {v}。\n{USAGE}"
                opts["radius"] = v
            i += 2
            continue
        if a == "--robot":
            if i + 1 >= len(argv):
                return opts, f"[ERROR] --robot 後面要接機器人的寬（公尺）。\n{USAGE}"
            try:
                v = float(argv[i + 1])
            except ValueError:
                return opts, f"[ERROR] --robot 要是數字（公尺），收到「{argv[i + 1]}」。\n{USAGE}"
            if not 0.1 <= v <= 3:
                return opts, f"[ERROR] --robot 要在 0.1～3 m 之間，收到 {v}。\n{USAGE}"
            opts["robot"] = v
            i += 2
            continue
        if a.startswith("--"):
            return opts, f"[ERROR] 不認得的選項 {a}。\n{USAGE}"
        if opts["map"] is not None:
            return opts, f"[ERROR] 只能給一張地圖，多了「{a}」。\n{USAGE}"
        opts["map"] = a
        i += 1
    if opts["zoom"] and not opts["at"]:
        return opts, f"[ERROR] --zoom 要跟 --at 一起用（編號是照 --at 那個位置附近分的）。\n{USAGE}"
    return opts, None


# ---------------------------------------------------------------- 找地圖
def maps_root():
    """地圖套件的位置：環境變數 RMF_MAPS_DIR，沒有設定時用讀法檔的 maps 寫的（哪一份寫了就用它）；都沒有是目前的目錄（locate 會說找不到、怎麼設）。"""
    root = os.environ.get("RMF_MAPS_DIR") or ""
    for path in () if root else service_files().values():
        with open(path, encoding="utf-8") as f:
            root = root or (json.load(f).get("maps") or {}).get("default") or ""
    return os.path.abspath(os.path.expanduser(root))


def _yaml_scalars(text):
    """不用 PyYAML：兩層的鍵（頂層 key: 值，或 section: 底下縮排的 key: 值）→ {"key" 或 "section.key": 去掉引號的值}。"""
    out, cur = {}, None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        k, _, v = line.strip().partition(":")
        v = v.split(" #")[0].strip().strip('"').strip("'")
        if not line.startswith((" ", "\t")):
            cur = k.strip()
            if v:
                out[cur] = v
        elif cur:
            out[f"{cur}.{k.strip()}"] = v
    return out


def _scenarios(maps):
    """maps/ 底下有拓譜圖的資料夾（相對路徑）→ [它的 .geojson…]。"""
    out = {}
    for dp, dirs, files in os.walk(maps):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        geo = sorted(f for f in files if f.endswith(".geojson"))
        if geo:
            out[os.path.relpath(dp, maps)] = geo
    return out


def locate(arg):
    """→ (GeoJSON 的路徑, 錯誤)。"""
    root = maps_root()
    maps = os.path.join(root, "maps")
    if arg is None:
        active = os.path.join(maps, "active.yaml")
        if not os.path.isfile(active):
            return None, (f"[ERROR] 地圖套件裡沒有選用的地圖（{active} 不在）。下一步：給地圖的名稱或 .geojson 的路徑；"
                          f"地圖套件在別的地方時設定環境變數 RMF_MAPS_DIR。")
        with open(active, encoding="utf-8") as f:
            y = _yaml_scalars(f.read())
        scen, fn = y.get("rmf.map_scenario"), y.get("rmf.map_filename")
        if not scen or not fn:
            return None, f"[ERROR] {active} 沒有 rmf.map_scenario 或 rmf.map_filename。下一步：給地圖的名稱或 .geojson 的路徑。"
        path = os.path.join(maps, scen, fn)
        if os.path.isfile(path):
            return path, None
        return None, f"[ERROR] 選用的地圖 {scen}/{fn} 不在 {maps}。下一步：給地圖的名稱或 .geojson 的路徑。"
    p = os.path.abspath(os.path.expanduser(arg))
    if p.endswith(".geojson") and os.path.isfile(p):
        return p, None
    for cand in (os.path.join(maps, arg + ".geojson"), os.path.join(maps, arg) if arg.endswith(".geojson") else ""):
        if cand and os.path.isfile(cand):
            return cand, None
    for d in (p, os.path.join(maps, arg)):
        if os.path.isdir(d):
            files = sorted(f for f in os.listdir(d) if f.endswith(".geojson"))
            if len(files) == 1:
                return os.path.join(d, files[0]), None
            if files:
                rel = os.path.relpath(d, maps) if d.startswith(maps) else d
                return None, (f"[ERROR] {d} 有 {len(files)} 份拓譜圖。下一步：指定其中一份，例如 "
                              + "、".join(f"{rel}/{f[:-8]}" for f in files) + "。")
            return None, f"[ERROR] {d} 沒有拓譜圖（.geojson）。下一步：換一張地圖；有哪些看 [ERROR] 列的或 list_dir {maps}。"
    have = _scenarios(maps) if os.path.isdir(maps) else {}
    listing = "、".join(f"{k}（{len(v)} 份）" if len(v) > 1 else k for k, v in have.items()) or "（沒有）"
    return None, (f"[ERROR] 找不到地圖「{arg}」。{maps} 裡有：{listing}。下一步：照這些名稱再給一次；"
                  f"地圖套件在別的地方時設定環境變數 RMF_MAPS_DIR，或直接給 .geojson 的路徑。")


# ---------------------------------------------------------------- 讀地圖
def _read_pnm(path):
    """PGM（P5、P2）→ (寬, 高, 每格 0～255 的 list)。"""
    with open(path, "rb") as f:
        raw = f.read()
    tokens, i = [], 0
    while len(tokens) < 4:
        while i < len(raw) and raw[i:i + 1].isspace():
            i += 1
        if raw[i:i + 1] == b"#":
            while i < len(raw) and raw[i:i + 1] != b"\n":
                i += 1
            continue
        j = i
        while j < len(raw) and not raw[j:j + 1].isspace():
            j += 1
        tokens.append(raw[i:j])
        i = j
    magic, w, h, mx = tokens[0], int(tokens[1]), int(tokens[2]), int(tokens[3])
    if magic == b"P5":
        data = raw[i + 1:i + 1 + w * h]
        vals = list(data) if mx < 256 else [0] * (w * h)
    elif magic == b"P2":
        vals = [int(t) for t in raw[i:].split()[:w * h]]
    else:
        raise ValueError(f"不是 PGM（{magic!r}）")
    if mx != 255 and mx > 0:
        vals = [v * 255 // mx for v in vals]
    return w, h, vals


def _read_image(path):
    if path.lower().endswith(".pgm"):
        return _read_pnm(path)
    from PIL import Image                # PNG 等：要 Pillow
    im = Image.open(path).convert("L")
    return im.size[0], im.size[1], list(im.getdata())


def _map_yaml(geojson):
    """GeoJSON 旁邊的地圖 YAML（map_server 的格式，有 image 與 resolution）：同名的優先，其次資料夾裡唯一的一份。"""
    d, stem = os.path.dirname(geojson), os.path.splitext(os.path.basename(geojson))[0]
    found = []
    for fn in sorted(os.listdir(d)):
        if fn.endswith((".yaml", ".yml")) and fn not in ("map_info.yaml", "active.yaml", "robots.yaml"):
            try:
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    y = _yaml_scalars(f.read())
            except (OSError, UnicodeDecodeError):
                continue
            if "image" in y and "resolution" in y:
                found.append((os.path.splitext(fn)[0] != stem, fn, y))
    if not found:
        return None, None
    _, fn, y = min(found)
    return os.path.join(d, fn), y


def _occupancy(yaml_path, y):
    """地圖 YAML → {res, ox, oy, w, h, free: bytes（1＝空地）, cls: bytes（0 空地、1 障礙、2 沒掃到；畫圖用）}；讀不到回 (None, 原因)。"""
    img = os.path.join(os.path.dirname(yaml_path), y["image"])
    if not os.path.isfile(img):
        return None, f"地圖 YAML 寫的占據地圖 {y['image']} 不在"
    try:
        w, h, vals = _read_image(img)
    except Exception as e:      # noqa: BLE001 —— 讀不到圖只是量不到寬度
        return None, f"占據地圖讀不到（{type(e).__name__}: {e}）"
    origin = [float(t) for t in y.get("origin", "[0, 0, 0]").strip("[]").split(",")[:2]]
    neg = y.get("negate", "0").strip() in ("1", "true", "True")
    occ_t, fre = float(y.get("occupied_thresh", 0.65)), float(y.get("free_thresh", 0.196))
    free, cls = bytearray(w * h), bytearray(w * h)
    for k, v in enumerate(vals):
        p = v / 255.0 if neg else (255 - v) / 255.0
        free[k] = 1 if p < fre else 0      # 量寬度：佔用與未知都當障礙
        cls[k] = 0 if p < fre else (1 if p > occ_t else 2)
    return {"res": float(y["resolution"]), "ox": origin[0], "oy": origin[1], "w": w, "h": h, "free": bytes(free), "cls": bytes(cls),
            "image": os.path.basename(img)}, None


def load(geojson):
    """GeoJSON（＋旁邊的地圖 YAML 與占據地圖、map_info.yaml）→ 地圖的 dict（主要節點、主要路段、區域、占據地圖）。"""
    with open(geojson, encoding="utf-8") as f:
        g = json.load(f)
    if not isinstance(g, dict) or not isinstance(g.get("features"), list):
        raise ValueError("不是 GeoJSON 的 FeatureCollection（沒有 features）")
    pts, lanes, polys = {}, [], []
    for feat in g["features"]:
        geom, q = feat.get("geometry") or {}, feat.get("properties") or {}
        t, c = geom.get("type"), geom.get("coordinates")
        if t == "Point" and q.get("id") is not None:
            pts[q["id"]] = {"id": q["id"], "x": float(c[0]), "y": float(c[1]), "props": q}
        elif t == "LineString" and q.get("startid") is not None and q.get("endid") is not None:
            lanes.append(q)
        elif t == "Polygon" and c:
            polys.append({"props": q, "ring": [(float(x), float(y)) for x, y in [p[:2] for p in c[0]]]})
    interval = {i for i, p in pts.items() if p["props"].get("segment_id") is not None}
    adj = collections.defaultdict(dict)          # 相鄰的點 → 這一段（雙向、從這一點出發的方向能不能走、速限）
    for q in lanes:
        a, b = q["startid"], q["endid"]
        if a not in pts or b not in pts:
            continue
        both = q.get("is_bidirectional") is True        # 沒寫＝從起點往終點的單行道（調度系統的寫法）
        info = {"both": both, "speed": q.get("speed_limit"), "road": q.get("road_class")}
        adj[a][b] = dict(info, forward=True)
        adj[b][a] = dict(info, forward=both)
    main = sorted((i for i in pts if i not in interval and i in adj), key=_key)
    edges, seen = [], set()
    for a in main:
        for nb in adj[a]:
            path, prev, cur, ok_fwd, ok_back, speeds, roads = [a], a, nb, True, True, [], set()
            while True:
                link = adj[prev][cur]
                ok_fwd &= link["forward"]
                ok_back &= adj[cur][prev]["forward"]
                if link["speed"]:
                    speeds.append(float(link["speed"]))
                if link["road"]:
                    roads.add(link["road"])
                path.append(cur)
                if cur not in interval:
                    break
                nxt = [x for x in adj[cur] if x != prev]
                if len(nxt) != 1:
                    break
                prev, cur = cur, nxt[0]
            if path[-1] in interval:
                continue
            key = frozenset((path[0], path[-1]))
            if key in seen or path[0] == path[-1]:
                continue
            seen.add(key)
            length = sum(math.hypot(pts[p]["x"] - pts[q]["x"], pts[p]["y"] - pts[q]["y"]) for p, q in zip(path, path[1:]))
            edges.append({"a": path[0], "b": path[-1], "path": path, "length": length, "a_to_b": ok_fwd, "b_to_a": ok_back,
                          "speed": min(speeds) if speeds else 0, "road": "、".join(sorted(roads))})
    yaml_path, y = _map_yaml(geojson)
    occ, occ_err = (_occupancy(yaml_path, y) if y else (None, "沒有地圖 YAML（image、resolution）"))
    d = os.path.dirname(geojson)
    info = {}
    if os.path.isfile(os.path.join(d, "map_info.yaml")):
        with open(os.path.join(d, "map_info.yaml"), encoding="utf-8") as f:
            text = f.read()
        fn = os.path.basename(geojson)
        lines = text.splitlines()
        for k, line in enumerate(lines):
            if line.strip().rstrip(":") == fn:
                for sub in lines[k + 1:k + 5]:
                    key, _, v = sub.strip().partition(":")
                    if key in ("map_id", "name", "version"):
                        info[key] = v.strip().strip('"').strip("'")
    version = (g.get("fih_map_version") or {}).get("map_version")
    return {"path": geojson, "points": pts, "main": main, "edges": edges, "polys": polys, "occ": occ, "occ_err": occ_err,
            "info": info, "version": version}


# ---------------------------------------------------------------- 算事實
def _is_free(occ, x, y):
    """地圖座標 (x, y) 在佔據地圖上是不是空地（佔用、未知、圖外都不是）。"""
    c, r = int((x - occ["ox"]) / occ["res"]), occ["h"] - 1 - int((y - occ["oy"]) / occ["res"])
    return 0 <= c < occ["w"] and 0 <= r < occ["h"] and occ["free"][r * occ["w"] + c] == 1


def _reach(occ, x, y, nx, ny, limit=MARGIN_M):
    """從 (x, y) 往方向 (nx, ny) 走到障礙為止的距離（公尺）；量到 limit 還沒碰到就回 limit。"""
    t, step = 0.0, occ["res"] / 2
    while t < limit:
        if not _is_free(occ, x + nx * (t + step), y + ny * (t + step)):
            return t
        t += step
    return limit


def _widths(m):
    """每條主要路段最窄的通道寬：沿著路線每半格取一點，往兩側（跟這一小段垂直）走到障礙（佔用、未知、圖外）為止，兩邊加起來取最小。
    量到 MARGIN_M 還沒碰到障礙就當作 MARGIN_M（很寬）。沒有占據地圖就不量（width 是 None）。"""
    occ = m["occ"]
    if not occ:
        return
    res = occ["res"]
    pts = m["points"]
    for e in m["edges"]:
        narrow = None
        for p, q in zip(e["path"], e["path"][1:]):
            (x1, y1), (x2, y2) = (pts[p]["x"], pts[p]["y"]), (pts[q]["x"], pts[q]["y"])
            seg = math.hypot(x2 - x1, y2 - y1)
            if seg == 0:
                continue
            nx, ny = -(y2 - y1) / seg, (x2 - x1) / seg
            n = max(1, int(seg / (res / 2)))
            for t in range(n + 1):
                x, y = x1 + (x2 - x1) * t / n, y1 + (y2 - y1) * t / n
                if not _is_free(occ, x, y):
                    continue                     # 點本身在障礙上（畫圖的誤差）不算
                wd = _reach(occ, x, y, nx, ny) + _reach(occ, x, y, -nx, -ny)
                narrow = wd if narrow is None else min(narrow, wd)
        e["width"] = round(narrow, 2) if narrow is not None else None


def _bridges(nodes, nb):
    """無向圖的橋（不在任何環上的路段）→ {frozenset((a, b))}；疊代版的 Tarjan。"""
    disc, low, out, t = {}, {}, set(), 0
    for s in nodes:
        if s in disc:
            continue
        disc[s] = low[s] = t
        t += 1
        stack = [(s, None, iter(sorted(nb[s], key=str)))]
        while stack:
            v, parent, it = stack[-1]
            for u in it:
                if u == parent:
                    continue
                if u in disc:
                    low[v] = min(low[v], disc[u])
                else:
                    disc[u] = low[u] = t
                    t += 1
                    stack.append((u, v, iter(sorted(nb[u], key=str))))
                    break
            else:
                stack.pop()
                if parent is not None:
                    low[parent] = min(low[parent], low[v])
                    if low[v] > disc[parent]:
                        out.add(frozenset((parent, v)))
    return out


def _key(v):
    """點的編號照數字排（數字在前），其他照文字。"""
    return (0, v, "") if isinstance(v, (int, float)) else (1, 0, str(v))


def _station(p):
    q = p["props"]
    return bool(q.get("name")) or q.get("object_type") in STATION_TYPES


def facts(m, robot=ROBOT_M):
    """地圖 → 事實：每個點的連接數與角色、路口、分支（入口、裡面的點、站、長度、最窄、裡面有沒有路口、跟管制區的對應）、窄的路段、
    管制區、跟現在的標記不一致的地方。純函式（不印、不寫檔）。"""
    _widths(m)
    pts, main = m["points"], m["main"]
    nb = collections.defaultdict(set)
    elen = {}
    for e in m["edges"]:
        nb[e["a"]].add(e["b"])
        nb[e["b"]].add(e["a"])
        elen[frozenset((e["a"], e["b"]))] = e
    nodes = [i for i in main if nb[i]]
    deg = {i: len(nb[i]) for i in nodes}
    bridges = _bridges(nodes, nb)
    core = {i for i in nodes if any(frozenset((i, j)) not in bridges for j in nb[i])}
    nodes.sort(key=_key)
    if not core and nodes:                        # 沒有環：核心是離每個點最遠距離最短的那一點
        def ecc(s):
            dist, heap = {s: 0.0}, [(0.0, str(s), s)]
            while heap:
                dd, _, v = heapq.heappop(heap)
                if dd > dist[v]:
                    continue
                for u in nb[v]:
                    nd = dd + elen[frozenset((v, u))]["length"]
                    if nd < dist.get(u, math.inf):
                        dist[u] = nd
                        heapq.heappush(heap, (nd, str(u), u))
            return max(dist.values())
        core = {min(nodes, key=lambda s: (ecc(s), -deg[s], str(s)))}
    parent, order, q = {}, [], collections.deque(sorted(core, key=str))
    seen = set(core)
    while q:
        v = q.popleft()
        for u in sorted(nb[v], key=str):
            if u not in seen and u not in core:
                seen.add(u)
                parent[u] = v
                order.append(u)
                q.append(u)
    children = collections.defaultdict(list)
    for u, v in parent.items():
        children[v].append(u)

    def subtree(r):
        out, st = [], [r]
        while st:
            v = st.pop()
            out.append(v)
            st.extend(children[v])
        return out
    zones = []
    for p in m["polys"]:
        q2 = p["props"]
        if q2.get("type") == "traffic_zone":
            zn = [n for n in q2.get("node_list") or [] if n in deg]
            zones.append({"id": q2.get("id"), "name": q2.get("name") or "", "capacity": q2.get("capacity"),
                          "entry": (q2.get("entry_nodes") or [None])[0], "nodes": zn, "lock": q2.get("lock_strategy")})
    regions = []
    for root in order:
        e = parent[root]
        if e not in core and deg[e] < 3:
            continue
        sub = subtree(root)
        inner = [elen[frozenset((v, parent[v]))] for v in sub]
        widths = [x["width"] for x in inner if x.get("width") is not None]
        regions.append({"root": root, "entry": e, "nodes": sub, "stations": [v for v in sub if _station(pts[v])],
                        "leaves": [v for v in sub if deg[v] == 1], "junction": any(deg[v] >= 3 for v in sub),
                        "length": round(sum(x["length"] for x in inner), 2), "width": min(widths) if widths else None,
                        "oneway": [f"{x['a']}→{x['b']}" if x["a_to_b"] else f"{x['b']}→{x['a']}"
                                   for x in inner if not (x["a_to_b"] and x["b_to_a"])]})
    for k, r in enumerate(regions, 1):
        r["rid"] = f"R{k}"
    for r in regions:
        outer = [o for o in regions if r["entry"] in o["nodes"] and o is not r]
        r["parent"] = min(outer, key=lambda o: len(o["nodes"]))["rid"] if outer else None
    for r in regions:
        r["children"] = [o["rid"] for o in regions if o["parent"] == r["rid"]]
        nested = {v for o in regions if o["parent"] == r["rid"] for v in o["nodes"]}
        r["own"] = sorted((v for v in r["nodes"] if v not in nested), key=_key)
        r["zone"] = next((z for z in zones if set(z["nodes"]) == set(r["nodes"]) and z["entry"] == r["entry"]), None)
    in_zone = {n for z in zones for n in z["nodes"]}
    issues = []
    for i in nodes:
        if pts[i]["props"].get("can_wait") is True and deg[i] >= 2:
            issues.append(f"{_label(pts[i])}：標成可以停下來等，但它連 {deg[i]} 條路段——別台要經過")
    for z in zones:
        zn = set(z["nodes"])
        z["branch"] = next((r["rid"] for r in regions if r["zone"] is z), None)
        if z["branch"]:                           # 死巷型：車進去是到裡面的站，容量比站多＝有車要在死巷裡等
            n_st = sum(1 for n in zn if _station(pts[n]))
            if isinstance(z["capacity"], int) and z["capacity"] > n_st:
                issues.append(f"管制區「{z['name']}」：容量 {z['capacity']} 台，比裡面的站（{n_st} 個）多")
            continue
        if zn:                                    # 通道或路口型的不比站數；點要連在一起、入口要接到區域裡的點
            seen_z, st = set(), [next(iter(zn))]
            while st:
                v = st.pop()
                if v not in seen_z:
                    seen_z.add(v)
                    st.extend(u for u in nb[v] if u in zn)
            if seen_z != zn:
                issues.append(f"管制區「{z['name']}」：區域裡的點（{'、'.join(str(n) for n in sorted(zn, key=_key))}）沒有連在一起")
            elif z["entry"] is not None and not (nb.get(z["entry"], set()) & zn) and z["entry"] not in zn:
                issues.append(f"管制區「{z['name']}」：入口 {z['entry']} 沒有接到區域裡的點")
    flagged = set()
    for r in regions:
        if (r["width"] is not None and r["width"] < 2 * robot and len(r["stations"]) >= 2 and not (set(r["stations"]) & in_zone)
                and not (r["parent"] in flagged)):
            flagged.add(r["rid"])
            issues.append(f"{r['rid']}（入口 {r['entry']}）：最窄 {r['width']} m、兩台並排不下，有 {len(r['stations'])} 個站，站都不在管制區裡")
        if r["oneway"] and not r["junction"]:
            issues.append(f"{r['rid']}（入口 {r['entry']}）：分支裡有單行道（{'、'.join(r['oneway'])}），進去之後出不來或進不去")
    measured = sorted((e for e in m["edges"] if e.get("width") is not None), key=lambda e: e["width"])
    narrow = [e for e in measured if e["width"] < 2 * robot]
    return {"nodes": nodes, "deg": deg, "core": sorted(core, key=str), "junctions": [i for i in nodes if deg[i] >= 3],
            "regions": regions, "zones": zones, "narrow": narrow, "narrowest": measured[:NARROWEST], "issues": issues, "robot": robot,
            "stations": [i for i in nodes if _station(pts[i])],
            "keepouts": sum(1 for p in m["polys"] if p["props"].get("type") == "keepout")}


def _label(p):
    name = p["props"].get("name")
    return f"{p['id']} {name}" if name else str(p["id"])


def _role(f, i):
    d = f["deg"][i]
    return "路口" if d >= 3 else ("分支到底" if d == 1 else "別台要經過")


def _point_text(m, i):
    q = m["points"][i]["props"]
    parts = [TYPE_LABELS.get(q.get("object_type"), q.get("object_type") or "")]
    if q.get("can_wait") is not None:
        parts.append("可以停" if q.get("can_wait") else "不能停")
    parts = [x for x in parts if x]
    return _label(m["points"][i]) + (f"（{'，'.join(parts)}）" if parts else "")


# ---------------------------------------------------------------- 焦點的局部（--at）
def _side(angle_deg, yaw):
    """方位：有朝向時照機器人（前方、左邊、後方、右邊），沒有時照圖（圖的右邊是 +x、上方是 +y）。angle_deg 是地圖座標的角度。"""
    rel = angle_deg - (math.degrees(yaw) if yaw is not None else 0.0)
    rel = (rel + 180) % 360 - 180
    k = 0 if -45 <= rel < 45 else (1 if 45 <= rel < 135 else (3 if -135 <= rel < -45 else 2))
    return (("前方", "左邊", "後方", "右邊") if yaw is not None else ("圖的右邊", "圖的上方", "圖的左邊", "圖的下方"))[k]


def focus_point(m, f, at):
    """--at 的值 → (焦點, 錯誤)。座標 x,y 或 x,y,朝向（弧度）、主要節點的 id 或名稱、交通管制區的名稱。"""
    try:
        vals = [float(v) for v in at.replace("，", ",").split(",")]
    except ValueError:
        vals = None
    if vals is not None and len(vals) in (2, 3):
        return {"x": vals[0], "y": vals[1], "yaw": vals[2] if len(vals) == 3 else None, "kind": "pose",
                "label": f"位置 ({vals[0]}, {vals[1]})"}, None
    pts = m["points"]
    for i in f["nodes"]:
        if str(i) == at or (pts[i]["props"].get("name") or "") == at:
            return {"x": pts[i]["x"], "y": pts[i]["y"], "yaw": None, "kind": "node", "label": f"點 {_label(pts[i])}"}, None
    for z in m["polys"]:
        q = z["props"]
        if q.get("type") == "traffic_zone" and (q.get("name") or "") == at:
            xs, ys = [p[0] for p in z["ring"]], [p[1] for p in z["ring"]]
            return {"x": (min(xs) + max(xs)) / 2, "y": (min(ys) + max(ys)) / 2, "yaw": None, "kind": "zone",
                    "label": f"管制區「{q.get('name')}」的中間", "extent": max(max(xs) - min(xs), max(ys) - min(ys)) / 2}, None
    names = [pts[i]["props"].get("name") for i in f["stations"] if pts[i]["props"].get("name")]
    zones = [z["name"] for z in f["zones"]]
    return None, (f"[ERROR] 找不到焦點「{at}」：--at 寫座標 x,y 或 x,y,朝向（地圖座標、公尺、弧度）、站的 id 或名稱、管制區的名稱。"
                  f"這張圖的站：{'、'.join(names[:20]) or '（沒有名稱）'}；管制區：{'、'.join(zones) or '（沒有）'}。"
                  f"下一步：照這些名稱再給一次，或先不加 --at 看整張圖。")


def blocks(m, f, focus, radius=RADIUS_M):
    """焦點附近的障礙分塊（純函式）：不能走的格子（障礙、沒掃到；圖外當沒掃到）相距不到機器人寬的算同一塊（照機器人的大小，不另外訂門檻）。
    每一塊：外框（地圖座標）、障礙與沒掃到的面積、碰不碰到這一圈的邊、離哪一段路線最近（最靠近的一處 at、路段上對著它的一處 foot）
    與在它的哪一邊（照圖的上下左右）、離焦點多遠與在焦點的哪一邊。
    → (照大小挑出的 BLOCKS_MAX 塊、照離焦點的距離排並編號 B1、B2…；其他的 (塊數, 面積))。"""
    occ = m["occ"]
    if not occ:
        return [], (0, 0.0)
    res, pts = occ["res"], m["points"]
    x0, y0, yaw = focus["x"], focus["y"], focus["yaw"]
    c0 = int(math.floor((x0 - radius - occ["ox"]) / res))
    r0 = occ["h"] - 1 - int(math.floor((y0 + radius - occ["oy"]) / res))
    n = int(round(2 * radius / res))

    def cls_at(i, j):                              # 視窗裡第 i 欄、第 j 列
        c, r = c0 + i, r0 + j
        return occ["cls"][r * occ["w"] + c] if 0 <= c < occ["w"] and 0 <= r < occ["h"] else 2
    grid = [[cls_at(i, j) for i in range(n)] for j in range(n)]
    INF = 1 << 30
    d = [[0 if grid[j][i] else INF for i in range(n)] for j in range(n)]
    for j in range(n):                             # 到最近的不能走的格子的距離（3-4 chamfer），用來把相距不到機器人寬的連起來
        for i in range(n):
            if d[j][i]:
                v = d[j][i]
                if i:
                    v = min(v, d[j][i - 1] + 3)
                if j:
                    v = min(v, d[j - 1][i] + 3, d[j - 1][i - 1] + 4 if i else INF, d[j - 1][i + 1] + 4 if i < n - 1 else INF)
                d[j][i] = v
    for j in range(n - 1, -1, -1):
        for i in range(n - 1, -1, -1):
            if d[j][i]:
                v = d[j][i]
                if i < n - 1:
                    v = min(v, d[j][i + 1] + 3)
                if j < n - 1:
                    v = min(v, d[j + 1][i] + 3, d[j + 1][i + 1] + 4 if i < n - 1 else INF, d[j + 1][i - 1] + 4 if i else INF)
                d[j][i] = v
    reach = 3 * (f["robot"] / 2) / res
    label = [[0] * n for _ in range(n)]
    comps = []
    for j in range(n):
        for i in range(n):
            if d[j][i] <= reach and not label[j][i]:
                comps.append([])
                stack = [(i, j)]
                label[j][i] = len(comps)
                while stack:
                    a, b = stack.pop()
                    if grid[b][a]:
                        comps[-1].append((a, b))
                    for da in (-1, 0, 1):
                        for db in (-1, 0, 1):
                            u, v = a + da, b + db
                            if 0 <= u < n and 0 <= v < n and not label[v][u] and d[v][u] <= reach:
                                label[v][u] = len(comps)
                                stack.append((u, v))
    comps = [c for c in comps if c]
    comps.sort(key=len, reverse=True)
    kept, rest = comps[:BLOCKS_MAX], comps[BLOCKS_MAX:]
    segs = [(e, pts[p]["x"], pts[p]["y"], pts[q]["x"], pts[q]["y"]) for e in m["edges"] for p, q in zip(e["path"], e["path"][1:])]
    out = []
    for cells in kept:
        xs = [occ["ox"] + (c0 + a + 0.5) * res for a, _ in cells]
        ys = [occ["oy"] + (occ["h"] - 1 - (r0 + b) + 0.5) * res for _, b in cells]
        blk = {"box": [round(min(xs) - res / 2, 2), round(min(ys) - res / 2, 2), round(max(xs) + res / 2, 2), round(max(ys) + res / 2, 2)],
               "occupied": round(sum(1 for a, b in cells if grid[b][a] == 1) * res * res, 2),
               "unknown": round(sum(1 for a, b in cells if grid[b][a] == 2) * res * res, 2),
               "edge": any(a in (0, n - 1) or b in (0, n - 1) for a, b in cells)}
        near_lane = None
        for x, y in zip(xs, ys):
            for e, x1, y1, x2, y2 in segs:
                dd, _, qx, qy = _closest(x, y, x1, y1, x2, y2)
                if near_lane is None or dd < near_lane[0]:
                    near_lane = (dd, e, x - qx, y - qy, x, y)
        if near_lane:
            dd, e, dx, dy, nx_, ny_ = near_lane
            blk["lane"] = {"a": e["a"], "b": e["b"], "dist": round(max(0.0, dd - res / 2), 2), "at": [round(nx_, 2), round(ny_, 2)],
                           "foot": [round(nx_ - dx, 2), round(ny_ - dy, 2)],
                           "side": ("右" if dx > 0 else "左") if abs(dx) >= abs(dy) else ("上" if dy > 0 else "下")}
        k = min(range(len(xs)), key=lambda t: math.hypot(xs[t] - x0, ys[t] - y0))
        blk["focus_dist"] = round(max(0.0, math.hypot(xs[k] - x0, ys[k] - y0) - res / 2), 2)
        blk["focus_side"] = _side(math.degrees(math.atan2(ys[k] - y0, xs[k] - x0)), yaw)
        out.append(blk)
    out.sort(key=lambda b: b["focus_dist"])
    for t, blk in enumerate(out, 1):
        blk["id"] = f"B{t}"
    return out, (len(rest), round(sum(len(c) for c in rest) * res * res, 2))


def local(m, f, focus, radius=RADIUS_M):
    """焦點附近的事實（純函式）：在哪一點上、最近的路段（離兩端多遠、偏離多少、這裡的通道寬）、朝哪裡、在哪些管制區裡、禁行區（在不在裡面、
    多遠、在哪一邊）、前後左右到障礙的距離、在哪個分支、半徑內的點。"""
    pts, occ = m["points"], m["occ"]
    x, y, yaw = focus["x"], focus["y"], focus["yaw"]
    out = {"focus": focus, "radius": radius}
    near_node = min(f["nodes"], key=lambda i: math.hypot(pts[i]["x"] - x, pts[i]["y"] - y))
    if math.hypot(pts[near_node]["x"] - x, pts[near_node]["y"] - y) <= 0.3:
        out["at_node"] = near_node
    best = None
    for e in m["edges"]:
        along = 0.0
        for p, q in zip(e["path"], e["path"][1:]):
            x1, y1, x2, y2 = pts[p]["x"], pts[p]["y"], pts[q]["x"], pts[q]["y"]
            d, t, _, _ = _closest(x, y, x1, y1, x2, y2)
            seg = math.hypot(x2 - x1, y2 - y1)
            if best is None or d < best["off"]:
                best = {"edge": e, "off": d, "from_a": along + t * seg, "dir": math.degrees(math.atan2(y2 - y1, x2 - x1))}
            along += seg
    if best:
        e = best["edge"]
        lane = {"a": e["a"], "b": e["b"], "from_a": round(best["from_a"], 2), "from_b": round(e["length"] - best["from_a"], 2),
                "off": round(best["off"], 2), "on": best["off"] <= 0.5, "width": None}
        if occ and _is_free(occ, x, y):
            nx, ny = -math.sin(math.radians(best["dir"])), math.cos(math.radians(best["dir"]))
            lane["width"] = round(_reach(occ, x, y, nx, ny) + _reach(occ, x, y, -nx, -ny), 2)
        out["lane"] = lane
        if yaw is not None:
            diff = (math.degrees(yaw) - best["dir"] + 180) % 360 - 180
            out["heading"] = ({"toward": e["b"]} if abs(diff) <= 45 else {"toward": e["a"]} if abs(diff) >= 135 else {"across": round(abs(diff))})
        a, b = e["a"], e["b"]
        cands = [r for r in f["regions"] if (a in r["nodes"] or b in r["nodes"]) and {a, b} <= set(r["nodes"]) | {r["entry"]}]
        out["branch"] = min(cands, key=lambda r: len(r["nodes"])) if cands else None
    out["zones"], out["zone_near"], out["keepouts"] = [], [], []
    keep_n = 0
    for p in m["polys"]:
        q, ring = p["props"], p["ring"]
        if len(ring) < 3:
            continue
        inside, d, qx, qy = to_ring(x, y, ring)
        side = _side(math.degrees(math.atan2(qy - y, qx - x)), yaw) if d > 0.01 else "這裡"
        if q.get("type") == "traffic_zone":
            z = next((z for z in f["zones"] if z["id"] == q.get("id") and z["name"] == (q.get("name") or "")), None)
            if z and inside:
                out["zones"].append(z)
            elif z and d <= radius:
                out["zone_near"].append({"zone": z, "dist": round(d, 2), "side": side})
        elif q.get("type") == "keepout":
            keep_n += 1
            if inside or d <= radius:
                out["keepouts"].append({"n": keep_n, "inside": inside, "dist": round(d, 2), "side": side})
    if occ and _is_free(occ, x, y):
        base = math.degrees(yaw) if yaw is not None else 0.0
        out["space"] = [(_side(base + a, yaw), round(_reach(occ, x, y, math.cos(math.radians(base + a)), math.sin(math.radians(base + a)), radius), 2))
                        for a in (0, 90, 180, 270)]
    elif occ:
        out["space_err"] = "這個位置在佔據地圖上不是空地（障礙或沒有掃到的地方）"
    else:
        out["space_err"] = m["occ_err"]
    near = []
    for i in f["nodes"]:
        d = math.hypot(pts[i]["x"] - x, pts[i]["y"] - y)
        if d <= radius:
            near.append((round(d, 2), _key(i), i, _side(math.degrees(math.atan2(pts[i]["y"] - y, pts[i]["x"] - x)), yaw) if d > 0.05 else "這裡"))
    out["near"] = [(d, i, side) for d, _, i, side in sorted(near)]
    out["blocks"], out["blocks_more"] = blocks(m, f, focus, radius)
    return out


def zoom_view(m, f, focus, blk):
    """一塊障礙的放大（純函式）：畫面蓋住那一塊的外框與路段上最近的一處（看得到這一塊跟路段之間的空間），再多 ZOOM_PAD_M（半徑至少 ZOOM_MIN_M）；
    蓋不進 ZOOM_MAX_M 的半徑（一塊太大）時只蓋它對著路段的那一處（最靠近的一處與路段上對著它的一處；part）。
    紫色的標記還是原本的焦點（mark；在畫面外就看不到），不畫在畫面的中心。"""
    x1, y1, x2, y2 = blk["box"]
    part = False
    if blk.get("lane"):
        (ax, ay), (fx, fy) = blk["lane"]["at"], blk["lane"]["foot"]
        x1, y1, x2, y2 = min(x1, fx), min(y1, fy), max(x2, fx), max(y2, fy)
        if max(x2 - x1, y2 - y1) / 2 + ZOOM_PAD_M > ZOOM_MAX_M:
            x1, y1, x2, y2, part = min(ax, fx), min(ay, fy), max(ax, fx), max(ay, fy), True
    center = {"x": (x1 + x2) / 2, "y": (y1 + y2) / 2, "yaw": None, "kind": "zoom", "label": f"障礙 {blk['id']}"}
    rad = max(ZOOM_MIN_M, max(x2 - x1, y2 - y1) / 2 + ZOOM_PAD_M)
    return dict(local(m, f, center, rad), blocks=[blk], blocks_more=(0, 0.0), mark=focus, part=part, label_blocks=False)


def local_frame(loc, size=LOCAL_PX):
    """局部圖（render_local）上的像素跟地圖座標的關係（vision/zoom 的 frame）：地圖座標 = origin + (像素 − 地圖那一塊的左上角) × scale。"""
    x0, y0, rad = loc["focus"]["x"], loc["focus"]["y"], loc["radius"]
    return {"origin": [x0 - rad, y0 + rad], "scale": [2 * rad / size, -2 * rad / size], "area": [PAD_PX, PAD_PX, size, size]}


def lane_tags(m, loc, size=LOCAL_PX):
    """局部圖上兩端沒有都在畫面裡的路段：在看得到的那一段的中間標「路段 a–b」（放大之後看不到兩端的點，模型認不出是哪一段）
    → [(文字, x, y)]（地圖那一塊的像素）。"""
    x0, y0, rad = loc["focus"]["x"], loc["focus"]["y"], loc["radius"]
    scale, pts, out = size / (2 * rad), m["points"], []

    def px(i):
        return (pts[i]["x"] - (x0 - rad)) * scale, ((y0 + rad) - pts[i]["y"]) * scale
    for e in m["edges"]:
        if all(0 <= u <= size and 0 <= v <= size for u, v in (px(e["a"]), px(e["b"]))):
            continue
        seen = []
        path = [px(i) for i in e["path"]]
        for (u1, v1), (u2, v2) in zip(path, path[1:]):
            n = max(1, int(math.hypot(u2 - u1, v2 - v1) // 8))
            seen += [(u1 + (u2 - u1) * k / n, v1 + (v2 - v1) * k / n) for k in range(n + 1)]
        seen = [(u, v) for u, v in seen if 12 <= u <= size - 12 and 12 <= v <= size - 12]
        if seen:
            out.append((f"路段 {e['a']}–{e['b']}", *seen[len(seen) // 2]))
    return out


# ---------------------------------------------------------------- 給人看的圖
_TONES = (255, 50, 175)          # 畫圖：空地白、障礙深、沒掃到淺灰（地圖外也是沒掃到）


def _font(size):
    from PIL import ImageFont
    for fp in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.isfile(fp):
            return ImageFont.truetype(fp, size, index=0)
    return ImageFont.load_default()


def render(m, f, out):
    """占據地圖＋路網（窄的路段標橘色）＋點（id 與名稱）＋現在的管制區（綠框與名稱）→ PNG。沒有 Pillow 回 None。"""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    occ, pts = m["occ"], m["points"]
    s = 4 if occ and max(occ["w"], occ["h"]) <= 500 else 2
    if occ:
        img = Image.frombytes("L", (occ["w"], occ["h"]), bytes(_TONES[v] for v in occ["cls"])).convert("RGB")
        img = img.resize((occ["w"] * s, occ["h"] * s), Image.NEAREST)
        res, ox, oy, h = occ["res"], occ["ox"], occ["oy"], occ["h"]
    else:
        xs, ys = [p["x"] for p in pts.values()], [p["y"] for p in pts.values()]
        res, ox, oy = 0.05, min(xs) - 1, min(ys) - 1
        h = int((max(ys) - oy + 1) / res)
        img = Image.new("RGB", (int((max(xs) - ox + 1) / res) * s, h * s), "white")
    pad = 40
    canvas = Image.new("RGB", (img.size[0] + 2 * pad, img.size[1] + 2 * pad), "white")
    canvas.paste(img, (pad, pad))
    dr = ImageDraw.Draw(canvas)
    font = _font(20)

    def px(x, y):
        return pad + (x - ox) / res * s, pad + (h - (y - oy) / res) * s
    boxes = []

    def place(text, cands, fill, bg):
        """標籤放在第一個不跟別的標籤重疊的位置（都重疊就放第一個）。"""
        tw = dr.textlength(text, font=font)
        for x0, y0 in cands:
            b = [x0, y0, x0 + tw + 4, y0 + 24]
            if all(b[2] < o[0] or b[0] > o[2] or b[3] < o[1] or b[1] > o[3] for o in boxes):
                break
        else:
            x0, y0 = cands[0]
            b = [x0, y0, x0 + tw + 4, y0 + 24]
        boxes.append(b)
        dr.rectangle(b, fill=bg)
        dr.text((b[0] + 2, b[1]), text, fill=fill, font=font)
    zone_labels = []
    for z in m["polys"]:
        if z["props"].get("type") == "traffic_zone":
            ring = [px(x, y) for x, y in z["ring"]]
            dr.line(ring + ring[:1], fill=(30, 150, 60), width=3)
            zone_labels.append((z["props"].get("name") or "", min(x for x, _ in ring), max(y for _, y in ring)))
    narrow = {frozenset((e["a"], e["b"])) for e in f["narrow"]}
    for e in m["edges"]:
        color = (240, 140, 20) if frozenset((e["a"], e["b"])) in narrow else (30, 90, 220)
        dr.line([px(pts[i]["x"], pts[i]["y"]) for i in e["path"]], fill=color, width=4)
    for i in f["nodes"]:
        x, y = px(pts[i]["x"], pts[i]["y"])
        dr.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(220, 60, 30), outline="black", width=3 if f["deg"][i] >= 3 else 1)
    for i in sorted(f["nodes"], key=lambda i: -pts[i]["x"]):       # 右邊的先放，左邊的碰到就換位置
        x, y = px(pts[i]["x"], pts[i]["y"])
        label = _label(pts[i])
        tw = dr.textlength(label, font=font)
        place(label, [(x + 9, y - 28), (x - 13 - tw, y - 28), (x + 9, y + 6), (x - 13 - tw, y + 6)], "black", (255, 255, 225))
    for name, x0, y1 in zone_labels:
        place(name, [(x0 + 2, y1 + 2), (x0 + 2, y1 - 26)], (20, 110, 40), (235, 250, 235))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    canvas.save(out)
    return out


def render_local(m, f, loc, out, size=LOCAL_PX):
    """焦點附近放大：佔據地圖、1 m 的座標格線（邊上寫座標）、路網（窄的橘色）、點（id 與名稱）、管制區（綠框與名稱）、禁行區（紅色半透明）、
    焦點（有朝向時是機器人的大小與朝向的箭頭；loc 有 mark 時畫在 mark，畫面的中心照舊是 focus）、兩端不在畫面裡的路段的編號（lane_tags）、比例尺 → PNG。
    分塊的編號畫在框的角上；放大的圖（label_blocks 為假）改寫在下面的說明，不擠在畫面的角落。先畫在地圖那一塊上（超出的自動切掉），再貼進有邊的底圖。
    沒有 Pillow 回 None。"""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    occ, pts = m["occ"], m["points"]
    x0, y0, rad = loc["focus"]["x"], loc["focus"]["y"], loc["radius"]
    scale = size / (2 * rad)
    layer = Image.new("RGB", (size, size), (110, 110, 110))
    if occ:
        full = Image.frombytes("L", (occ["w"], occ["h"]), bytes(_TONES[v] for v in occ["cls"]))
        cells = max(1, int(round(2 * rad / occ["res"])))
        c0 = int((x0 - rad - occ["ox"]) / occ["res"])
        r0 = occ["h"] - 1 - int((y0 + rad - occ["oy"]) / occ["res"])
        region = Image.new("L", (cells, cells), _TONES[2])
        region.paste(full, (-c0, -r0))
        layer = region.resize((size, size), Image.NEAREST).convert("RGB")
    font, small = _font(22), _font(18)

    def px(x, y):
        return (x - (x0 - rad)) * scale, ((y0 + rad) - y) * scale
    tint = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    td = ImageDraw.Draw(tint)
    for z in m["polys"]:
        if z["props"].get("type") == "keepout" and len(z["ring"]) >= 3:
            td.polygon([px(x, y) for x, y in z["ring"]], fill=(230, 50, 50, 70), outline=(200, 30, 30, 255))
    layer = Image.alpha_composite(layer.convert("RGBA"), tint).convert("RGB")
    dr = ImageDraw.Draw(layer)
    step = 1.0 if rad >= 2 else (0.5 if rad >= 1 else 0.25)       # 放大的時候格線變細
    xs_grid = [round(k * step, 2) for k in range(math.ceil((x0 - rad) / step), math.floor((x0 + rad) / step) + 1)]
    ys_grid = [round(k * step, 2) for k in range(math.ceil((y0 - rad) / step), math.floor((y0 + rad) / step) + 1)]
    for k in xs_grid:
        dr.line([px(k, 0)[0], 0, px(k, 0)[0], size], fill=(170, 185, 225), width=1)
    for k in ys_grid:
        dr.line([0, px(0, k)[1], size, px(0, k)[1]], fill=(170, 185, 225), width=1)
    for blk in loc.get("blocks") or []:                               # 障礙的分塊：外框（青色）
        bx0, by1 = px(blk["box"][0], blk["box"][1])
        bx1, by0 = px(blk["box"][2], blk["box"][3])
        dr.rectangle([bx0, by0, bx1, by1], outline=(0, 140, 160), width=2)
    boxes = []

    def place(text, cands, fill, bg, fnt):
        tw = dr.textlength(text, font=fnt)
        cands = [(min(max(cx, 2), size - tw - 6), min(max(cy, 2), size - 28)) for cx, cy in cands]    # 留在圖裡
        for cx, cy in cands:
            b = [cx, cy, cx + tw + 4, cy + 26]
            if all(b[2] < o[0] or b[0] > o[2] or b[3] < o[1] or b[1] > o[3] for o in boxes):
                break
        else:
            cx, cy = cands[0]
            b = [cx, cy, cx + tw + 4, cy + 26]
        boxes.append(b)
        dr.rectangle(b, fill=bg)
        dr.text((b[0] + 2, b[1]), text, fill=fill, font=fnt)
    zone_labels = []
    for z in m["polys"]:
        if z["props"].get("type") == "traffic_zone" and len(z["ring"]) >= 3:
            ring = [px(x, y) for x, y in z["ring"]]
            dr.line(ring + ring[:1], fill=(30, 150, 60), width=3)
            vx0, vx1 = max(0, min(p[0] for p in ring)), min(size, max(p[0] for p in ring))
            vy0, vy1 = max(0, min(p[1] for p in ring)), min(size, max(p[1] for p in ring))
            if vx1 - vx0 > 20 and vy1 - vy0 > 10:          # 只標看得到的區域，名稱放在看得到的那一塊的左下角
                zone_labels.append((z["props"].get("name") or "", vx0, vy1))
    narrow = {frozenset((e["a"], e["b"])) for e in f["narrow"]}
    for e in m["edges"]:
        color = (240, 140, 20) if frozenset((e["a"], e["b"])) in narrow else (30, 90, 220)
        dr.line([px(pts[i]["x"], pts[i]["y"]) for i in e["path"]], fill=color, width=5)
    shown = [i for i in f["nodes"] if -30 <= px(pts[i]["x"], pts[i]["y"])[0] <= size + 30 and -30 <= px(pts[i]["x"], pts[i]["y"])[1] <= size + 30]
    for i in shown:
        x, y = px(pts[i]["x"], pts[i]["y"])
        dr.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(220, 60, 30), outline="black", width=3 if f["deg"][i] >= 3 else 1)
    mark = loc.get("mark") or loc["focus"]
    mx, my, yaw = mark["x"], mark["y"], mark["yaw"]
    fx, fy = px(mx, my)
    if yaw is not None:
        half = f["robot"] / 2
        corners = [(mx + dx * math.cos(yaw) - dy * math.sin(yaw), my + dx * math.sin(yaw) + dy * math.cos(yaw))
                   for dx, dy in ((half, half), (-half, half), (-half, -half), (half, -half))]
        dr.polygon([px(*c) for c in corners], outline=(150, 0, 150), width=4)
        tip = px(mx + math.cos(yaw) * f["robot"] * 1.2, my + math.sin(yaw) * f["robot"] * 1.2)
        dr.line([fx, fy, tip[0], tip[1]], fill=(150, 0, 150), width=5)
        dr.ellipse([tip[0] - 6, tip[1] - 6, tip[0] + 6, tip[1] + 6], fill=(150, 0, 150))
    else:
        dr.line([fx - 14, fy, fx + 14, fy], fill=(150, 0, 150), width=4)
        dr.line([fx, fy - 14, fx, fy + 14], fill=(150, 0, 150), width=4)
    boxes.append([fx - 18, fy - 18, fx + 18, fy + 18])
    for i in sorted(shown, key=lambda i: -pts[i]["x"]):
        x, y = px(pts[i]["x"], pts[i]["y"])
        label = _label(pts[i])
        tw = dr.textlength(label, font=font)
        place(label, [(x + 11, y - 32), (x - 15 - tw, y - 32), (x + 11, y + 8), (x - 15 - tw, y + 8)], "black", (255, 255, 225), font)
    for text, u, v in lane_tags(m, loc, size):
        tw = dr.textlength(text, font=small)
        place(text, [(u + 8, v - 30), (u - tw - 12, v - 30), (u + 8, v + 6), (u - tw - 12, v + 6)], (30, 90, 220), (255, 255, 255), small)
    for name, zx, zy in zone_labels:
        place(name, [(zx + 4, zy + 2), (zx + 4, zy - 28)], (20, 110, 40), (235, 250, 235), small)
    for blk in (loc.get("blocks") or []) if loc.get("label_blocks", True) else []:
        bx0, by1 = px(blk["box"][0], blk["box"][1])
        bx1, by0 = px(blk["box"][2], blk["box"][3])
        tw = dr.textlength(blk["id"], font=font)
        place(blk["id"], [(bx0 + 3, by0 + 3), (bx1 - tw - 7, by0 + 3), (bx0 + 3, by1 - 29), (bx1 - tw - 7, by1 - 29)], (0, 90, 110), (210, 245, 250), font)
    pad = PAD_PX
    canvas = Image.new("RGB", (size + 2 * pad, size + 2 * pad + 56), "white")
    canvas.paste(layer, (pad, pad))
    cd = ImageDraw.Draw(canvas)
    cd.rectangle([pad - 1, pad - 1, pad + size, pad + size], outline=(120, 120, 120))
    for k in xs_grid:
        gx = pad + px(k, 0)[0]
        cd.text((gx - 10, pad - 28), f"{k:g}", fill=(60, 70, 130), font=small)
        cd.text((gx - 10, pad + size + 4), f"{k:g}", fill=(60, 70, 130), font=small)
    for k in ys_grid:
        gy = pad + px(0, k)[1]
        cd.text((4, gy - 12), f"{k:g}", fill=(60, 70, 130), font=small)
    bx, by = pad, pad + size + 44
    cd.line([bx, by, bx + scale * step, by], fill="black", width=4)
    cd.text((bx + scale * step + 8, by - 13), f"{step:g} m（格線一格）", fill="black", font=small)
    ids = [b["id"] for b in loc.get("blocks") or []]
    which = f"青色框是 {'、'.join(ids)}" if ids and not loc.get("label_blocks", True) else "青色框是障礙的分塊"
    cd.text((bx, by + 12), f"邊上是地圖座標（上下是 x、左邊是 y）；{which}", fill="black", font=small)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    canvas.save(out)
    return out


# ---------------------------------------------------------------- 給模型的文字
def _cap(rows, what):
    if len(rows) <= LIST_MAX:
        return rows
    return rows[:LIST_MAX] + [f"- （另有 {len(rows) - LIST_MAX} 個{what}沒有列；看圖）"]


def report(m, f):
    pts = m["points"]
    info = m["info"]
    title = info.get("name") or os.path.splitext(os.path.basename(m["path"]))[0]
    ident = "，".join(x for x in (info.get("map_id") or os.path.splitext(os.path.basename(m["path"]))[0],
                                   f"版本 {m['version']}" if m["version"] is not None else "") if x)
    head = (f"[PASS] 場域地圖：{title}（{ident}）——站 {len(f['stations'])}、路口 {len(f['junctions'])}、分支 {len(f['regions'])}、"
            f"窄的路段 {len(f['narrow'])}、交通管制區 {len(f['zones'])}、跟現在的標記不一致 {len(f['issues'])}")
    rob = f["robot"]
    lines = [head, f"（{m['path']}；寬度照占據地圖 {m['occ']['image']} 沿著路線量兩側障礙的距離，機器人寬 {rob} m、兩台並排要 {round(2 * rob, 2)} m）"
             if m["occ"] else f"（{m['path']}；{m['occ_err']}，量不到寬度）"]
    lines += [f"## 跟現在的標記不一致的地方（{len(f['issues'])}）"] + ([f"- {x}" for x in f["issues"]] or ["- 沒有"])
    lines += [f"## 分支（{len(f['regions'])}；由路口往外的每一條支線；分支裡的路口再往外的是另一個分支，寫「另含」）",
              "編號｜入口｜這個分支自己的點（名稱、種類、能不能停等）；另含的分支｜整個分支的站數｜路段總長｜最窄｜現在的管制區"]
    rows = []
    for r in f["regions"]:
        zone = (f"「{r['zone']['name']}」（容量 {r['zone']['capacity']}）" if r["zone"] else "沒有")
        width = f"{r['width']} m" + ("（兩台並排不下）" if r["width"] < 2 * rob else "") if r["width"] is not None else "量不到"
        inside = "、".join(_point_text(m, v) for v in r["own"]) + (f"；另含 {'、'.join(r['children'])}" if r["children"] else "")
        under = f"（在 {r['parent']} 裡）" if r["parent"] else ""
        rows.append(f"- {r['rid']}{under}｜入口 {r['entry']}｜{inside}｜站 {len(r['stations'])}｜{r['length']} m｜{width}｜{zone}")
    lines += _cap(rows, "分支")
    lines += [f"## 交通管制區（{len(f['zones'])}）"] + ([
        f"- 「{z['name']}」：入口 {z['entry']}、容量 {z['capacity']}、{z['lock'] or '—'}、點 " + "、".join(str(n) for n in z["nodes"])
        + (f"——跟 {z['branch']} 一樣（死巷型）" if z.get("branch") else "——不是一個分支（通道或路口型）")
        for z in f["zones"]] or ["- 沒有"])
    lines += [f"## 路口（{len(f['junctions'])}；連 3 條以上的點）"]
    lines += _cap([f"- {_point_text(m, i)}：連 {f['deg'][i]} 條（往 " + "、".join(str(j) for j in sorted(
        (e["b"] if e["a"] == i else e["a"] for e in m["edges"] if i in (e["a"], e["b"])), key=_key)) + "）"
        for i in f["junctions"]], "路口") or ["- 沒有"]
    lines += [f"## 站（{len(f['stations'])}；有名稱或是站的種類）", "點（名稱、種類、能不能停等）｜在路網裡"]
    lines += _cap([f"- {_point_text(m, i)}｜{_role(f, i)}" for i in f["stations"]], "站") or ["- 沒有"]
    lines += [f"## 最窄的路段（照最窄的寬排、前 {len(f['narrowest'])} 段；不到 {round(2 * rob, 2)} m 的有 {len(f['narrow'])} 段，標「兩台並排不下」）"]
    lines += [f"- {e['a']}–{e['b']}：最窄 {e['width']} m" + ("（兩台並排不下）" if e["width"] < 2 * rob else "") + f"、長 {round(e['length'], 2)} m"
              for e in f["narrowest"]] or ["- 量不到（沒有占據地圖）"]
    oneway = [e for e in m["edges"] if not (e["a_to_b"] and e["b_to_a"])]
    speeds = collections.Counter(e["speed"] for e in m["edges"] if e["speed"])
    lines += [f"## 單行道與限速（單行道 {len(oneway)}、有限速 {sum(speeds.values())}）"]
    lines += _cap([f"- 單行道 {e['a']}→{e['b']}" if e["a_to_b"] else f"- 單行道 {e['b']}→{e['a']}" for e in oneway], "單行道")
    lines += [f"- 限速 {v} m/s：{n} 段" for v, n in sorted(speeds.items())] or ["- 沒有限速"]
    if f["keepouts"]:
        lines.append(f"（另有禁行區 {f['keepouts']} 個，看圖）")
    return "\n".join(lines)


def local_report(m, f, loc):
    pts, foc, rob = m["points"], loc["focus"], f["robot"]
    info = m["info"]
    title = info.get("name") or os.path.splitext(os.path.basename(m["path"]))[0]
    bits = []
    lane = loc.get("lane")
    if loc.get("at_node") is not None:
        bits.append(f"在點 {_label(pts[loc['at_node']])} 上")
    elif lane:
        bits.append(f"在路段 {lane['a']}–{lane['b']} 上" if lane["on"] else f"不在路段上（離 {lane['a']}–{lane['b']} {lane['off']} m）")
    head = loc.get("heading")
    if head:
        bits.append(f"朝 {_label(pts[head['toward']])}" if "toward" in head else f"橫向（跟路段差 {head['across']}°）")
    if loc["zones"]:
        bits.append("在管制區" + "、".join(f"「{z['name']}」" for z in loc["zones"]) + "裡")
    if any(k["inside"] for k in loc["keepouts"]):
        bits.append("在禁行區裡")
    yaw = foc["yaw"]
    where = f"x {round(foc['x'], 2)}、y {round(foc['y'], 2)}" + (f"、朝向 {round(math.degrees(yaw))}°" if yaw is not None else "")
    lines = [f"[PASS] 場域地圖的局部：{title} 的{foc['label']}（{where}）——" + ("、".join(bits) or "附近沒有路網"),
             f"（地圖座標、公尺；方位" + ("照機器人的朝向：前方、左邊、後方、右邊" if yaw is not None else "照圖：圖的右邊是 +x、上方是 +y")
             + f"；半徑 {loc['radius']} m；機器人寬 {rob} m、兩台並排要 {round(2 * rob, 2)} m）"]
    lines.append("## 位置")
    if loc.get("at_node") is not None:
        i = loc["at_node"]
        lines.append(f"- 在點 {_point_text(m, i)} 上：在路網裡是{_role(f, i)}")
    if lane:
        ends = f"離 {_label(pts[lane['a']])} {lane['from_a']} m、離 {_label(pts[lane['b']])} {lane['from_b']} m"
        wide = lane["width"] is not None and lane["width"] >= 2 * MARGIN_M - 0.01
        width = (f"；這裡的通道寬 {lane['width']} m" + ("以上" if wide else "") + ("（兩台並排不下）" if lane["width"] < 2 * rob else "")
                 if lane["width"] is not None else "")
        lines.append(f"- 最近的路段 {lane['a']}–{lane['b']}：{ends}，偏離路線 {lane['off']} m{width}")
    if head:
        lines.append(f"- 朝向：沿著路段往 {_label(pts[head['toward']])}" if "toward" in head else f"- 朝向：跟路段差 {head['across']}°（橫向）")
    lines.append("## 區域")
    if loc["zones"]:
        lines += [f"- 在管制區「{z['name']}」裡：容量 {z['capacity']}、入口 {z['entry']}、{z['lock'] or '—'}" for z in loc["zones"]]
    else:
        lines.append("- 不在任何管制區裡")
    lines += [f"- 管制區「{n['zone']['name']}」：{n['dist']} m，在{n['side']}（入口 {n['zone']['entry']}）" for n in loc["zone_near"]]
    lines += [f"- 禁行區 {k['n']}：" + ("在裡面" if k["inside"] else f"{k['dist']} m，在{k['side']}") for k in loc["keepouts"]] or [f"- 半徑 {loc['radius']} m 內沒有禁行區"]
    lines.append("## 周圍的空間（到障礙的距離，照佔據地圖；量到半徑為止）")
    if loc.get("space"):
        lines.append("- " + "、".join(f"{name} {d} m" + ("以上" if d >= loc["radius"] else "") for name, d in loc["space"]))
    else:
        lines.append(f"- 量不到：{loc.get('space_err')}")
    lines.append("## 所在的分支")
    br = loc.get("branch")
    if br:
        zone = f"、管制區「{br['zone']['name']}」" if br["zone"] else "、沒有管制區"
        st = "、".join(_label(pts[v]) for v in br["stations"]) or "沒有站"
        lines.append(f"- {br['rid']}（入口 {br['entry']}）：站 {len(br['stations'])} 個（{st}）、總長 {br['length']} m、最窄 {br['width']} m{zone}")
    else:
        lines.append("- 不在分支裡（在路網的核心，或不在路段上）")
    lines.append(f"## 障礙的分塊（{len(loc['blocks'])}；不能走的格子相距不到機器人寬的算同一塊，照離焦點的距離排；青色框）")
    for blk in loc["blocks"]:
        x1, y1, x2, y2 = blk["box"]
        lane = blk.get("lane")
        where = (f"在路段 {lane['a']}–{lane['b']} 的{lane['side']}邊 {lane['dist']} m（最靠近的一處在 x {lane['at'][0]}、y {lane['at'][1]}）"
                 if lane else "附近沒有路段")
        kind = "、".join(x for x in (f"障礙 {blk['occupied']} m²" if blk["occupied"] else "", f"沒掃到 {blk['unknown']} m²" if blk["unknown"] else "") if x)
        lines.append(f"- {blk['id']}：{where}；離焦點 {blk['focus_dist']} m、在{blk['focus_side']}；外框 x {x1}～{x2}、y {y1}～{y2}"
                     f"（{round(x2 - x1, 2)}×{round(y2 - y1, 2)} m）；{kind}" + ("；碰到這一圈的邊（還延伸到外面）" if blk["edge"] else ""))
    more, area = loc["blocks_more"]
    if more:
        lines.append(f"- 另有 {more} 塊小的（合計 {area} m²）")
    if not loc["blocks"]:
        lines.append("- 沒有（或沒有佔據地圖）")
    lines.append(f"## 附近的點（半徑 {loc['radius']} m，照距離）")
    lines += [f"- {_point_text(m, i)}：{d} m，{side}（{_role(f, i)}）" for d, i, side in loc["near"]] or ["- 沒有"]
    return "\n".join(lines)


def _view_record(png, path, opts, radius, loc):
    """局部圖旁邊另存同名的 .json：重畫這張圖要的參數與圖上的像素跟地圖座標的關係（image_zoom 拿這張圖當起點時用）。"""
    if png:
        with open(os.path.splitext(png)[0] + ".json", "w", encoding="utf-8") as fh:
            json.dump({"tool": "site_map", "map": os.path.abspath(path), "robot": opts["robot"], "at": opts["at"], "radius": radius,
                       "zoom": opts["zoom"], "frame": local_frame(loc)}, fh, ensure_ascii=False)


def execute(argv):
    opts, err = parse_args(argv)
    if err:
        return fail(err, "args")
    path, err = locate(opts["map"])
    if err:
        return fail(err, "args")
    try:
        m = load(path)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return fail(f"[ERROR] 拓譜圖讀不到：{path}（{type(e).__name__}: {e}）。下一步：確認是 GeoJSON（FeatureCollection）；換一張地圖。", "args")
    if not m["edges"]:
        return fail(f"[ERROR] {path} 沒有任何路段（LineString），算不出路網。下一步：換一張地圖，或請使用者確認拓譜圖。", "args")
    f = facts(m, opts["robot"])
    logs = logs_path(_PROJECT_ROOT, "site_map")
    stem = os.path.splitext(os.path.basename(path))[0]
    stamp = time.strftime('%Y%m%d_%H%M%S')
    if opts["at"]:
        focus, err = focus_point(m, f, opts["at"])
        if err:
            return fail(err, "args")
        radius = min(20.0, max(opts["radius"], focus.get("extent", 0) + 1))
        loc = local(m, f, focus, radius)
        if opts["zoom"]:
            blk = next((b for b in loc["blocks"] if b["id"] == opts["zoom"]), None)
            if not blk:
                have = "、".join(b["id"] for b in loc["blocks"]) or "（沒有）"
                return fail(f"[ERROR] 這個位置附近沒有障礙 {opts['zoom']}（有：{have}）。下一步：先用同樣的 --at（不加 --zoom）看分塊的編號。", "args")
            x1, y1, x2, y2 = blk["box"]
            zloc = zoom_view(m, f, focus, blk)
            png = render_local(m, f, zloc, os.path.join(logs, f"{stem}-zoom-{blk['id']}-{stamp}.png"))
            _view_record(png, path, opts, radius, zloc)
            result("pass", view="zoom", map=path, image=png, block=blk["id"])
            lane = blk.get("lane")
            head = (f"[PASS] 場域地圖的放大：{blk['id']}（{opts['at']} 附近）——外框 x {x1}～{x2}、y {y1}～{y2}、放大的半徑 {round(zloc['radius'], 2)} m"
                    + (f"；在路段 {lane['a']}–{lane['b']} 的{lane['side']}邊 {lane['dist']} m" if lane else "")
                    + ("；這一塊太大，只放大它對著路段的那一處" if zloc["part"] else ""))
            return head + (f"\n圖（放大：白是空地、深色是障礙、淺灰是沒掃到；青色框是 {blk['id']}；紫色是焦點（在這一塊附近才看得到）；格線變細，邊上的數字是地圖座標）：{png}" if png
                           else "\n（沒有 Pillow，沒有畫圖）")
        png = render_local(m, f, loc, os.path.join(logs, f"{stem}-at-{stamp}.png"))
        _view_record(png, path, opts, radius, loc)
        result("pass", counts={"blocks": len(loc["blocks"]), "points": len(loc["near"]), "zones": len(loc["zones"])}, view="local", map=path, image=png)
        return local_report(m, f, loc) + (f"\n圖（焦點附近放大：白是空地、深色是障礙、淺灰是沒掃到；紫色是焦點與朝向、窄的路段橘色、管制區綠框、禁行區紅色、青色框是障礙的分塊）：{png}" if png
                                          else "\n（沒有 Pillow，沒有畫圖）")
    text = report(m, f)
    png = render(m, f, os.path.join(logs, f"{stem}-{stamp}.png"))
    result("pass", counts={"stations": len(f["stations"]), "junctions": len(f["junctions"]), "branches": len(f["regions"])}, view="whole", map=path,
           image=png)
    return text + (f"\n圖（地圖＋路網；白是空地、深色是障礙、淺灰是沒掃到；窄的路段是橘色、管制區是綠框）：{png}" if png else "\n（沒有 Pillow，沒有畫圖）")


if __name__ == "__main__":
    main(execute, "site_map")
