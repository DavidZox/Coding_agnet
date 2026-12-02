"""site_map：調度系統的場域地圖——站、路口、分支（由路口往外的每一條支線）、窄的路段，與現在的標記（交通管制區、能不能停等）
哪裡不一致（多模態第二步 24-2a，框架討論紀錄第 2 節〈多模態第二步（定案）〉；設計筆記 2.125、2.126）。

讀地圖套件的檔案（GeoJSON 拓譜圖、占據地圖與它的 YAML、map_info.yaml），不連 web_console、不改任何檔案；給人看的圖寫在 harness 的
logs/site_map/（有 Pillow 才畫）。地圖套件的位置：環境變數 RMF_MAPS_DIR，沒有設定時用 DEFAULT_MAPS。地圖：不寫＝地圖庫選用的那一張
（maps/active.yaml 的 rmf.map_scenario 與 map_filename；map.dir 是容器裡的路徑，不用）；maps/ 底下的名稱（資料夾，或「資料夾/檔名」）；
或 .geojson 的路徑。

- 主要節點：拿掉路段上的間隔點（segment_id）與沒有連任何路段的點；主要路段＝兩個主要節點之間（經過間隔點）的那一串。
- 分支：路網有環時，環上的點是核心；沒有環時，核心是離每個點最遠距離最短的那一點（照路段長度）。由核心往外，核心或路口
  （連 3 條以上）往外的每一個鄰點開始的整棵子樹是一個分支，入口是那個核心點或路口；分支裡的路口再往外的寫在下一層。
- 寬度：占據地圖照 map_server 的規則分成空地與障礙（佔用、未知）；沿著路線往兩側（跟路線垂直）量到障礙的距離加起來，取最小＝最窄的
  通道寬（不用離最近障礙的距離：走到路的盡頭時，前方的牆會被算成窄）。
- 不一致：可以停等的點別台要經過；死巷型的管制區（等於一個分支）容量比裡面的站多；管制區的點沒有連在一起、入口沒有接到區域；
  窄、有兩個以上的站、站都不在管制區裡的分支；分支裡有單行道。通道或路口型的管制區（不是分支）不比站數。
純函式 load、facts 給核對與測試直接用（不印、不寫檔）。"""
import collections
import heapq
import json
import math
import os
import sys
import time

DEFAULT_MAPS = "~/fih_humanoid_amr/amr_base/src/fih_rmf_maps"
ROBOT_M = 0.6
# 站的種類的中文名稱：跟調度系統的畫面一樣（fih_rmf_system/site_map.py 的 TYPE_LABELS）
TYPE_LABELS = {"WORKSTATION": "業務站點", "CHARGING_STATION": "充電站", "PARKING": "待命區停靠位", "TEMP_PARKING": "暫時停靠位（停靠區）",
               "QUEUE": "排隊位", "INTERSECTION": "路口、中繼點", "WAYPOINT": "路網點"}
STATION_TYPES = ("WORKSTATION", "CHARGING_STATION", "PARKING", "TEMP_PARKING", "QUEUE")
MARGIN_M = 2.0                  # 量寬度時路網周圍要算的範圍
LIST_MAX = 60                   # 每一節最多列幾筆
NARROWEST = 10                  # 最窄的路段列幾段
USAGE = ("用法: scripts/site_map_cmd.py [地圖] [--robot 公尺]\n"
         "  地圖：不寫＝地圖庫選用的那一張；maps/ 底下的名稱（資料夾，或「資料夾/檔名」）；或 .geojson 的路徑\n"
         "  --robot：機器人的寬（公尺，預設 0.6；兩台並排要兩倍寬）")


def parse_args(argv):
    """→ (選項, 錯誤)。只解析，不讀檔。"""
    opts = {"map": None, "robot": ROBOT_M}
    i = 0
    while i < len(argv):
        a = argv[i]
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
    return opts, None


# ---------------------------------------------------------------- 找地圖
def maps_root():
    return os.path.abspath(os.path.expanduser(os.environ.get("RMF_MAPS_DIR") or DEFAULT_MAPS))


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
    """地圖 YAML → {res, ox, oy, w, h, free: bytes（1＝空地）}；讀不到回 (None, 原因)。"""
    img = os.path.join(os.path.dirname(yaml_path), y["image"])
    if not os.path.isfile(img):
        return None, f"地圖 YAML 寫的占據地圖 {y['image']} 不在"
    try:
        w, h, vals = _read_image(img)
    except Exception as e:      # noqa: BLE001 —— 讀不到圖只是量不到寬度
        return None, f"占據地圖讀不到（{type(e).__name__}: {e}）"
    origin = [float(t) for t in y.get("origin", "[0, 0, 0]").strip("[]").split(",")[:2]]
    neg = y.get("negate", "0").strip() in ("1", "true", "True")
    fre = float(y.get("free_thresh", 0.196))
    free = bytearray(w * h)
    for k, v in enumerate(vals):
        p = v / 255.0 if neg else (255 - v) / 255.0
        free[k] = 1 if p < fre else 0      # 佔用與未知都當障礙
    return {"res": float(y["resolution"]), "ox": origin[0], "oy": origin[1], "w": w, "h": h, "free": bytes(free),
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
def _widths(m):
    """每條主要路段最窄的通道寬：沿著路線每半格取一點，往兩側（跟這一小段垂直）走到障礙（佔用、未知、圖外）為止，兩邊加起來取最小。
    量到 MARGIN_M 還沒碰到障礙就當作 MARGIN_M（很寬）。沒有占據地圖就不量（width 是 None）。"""
    occ = m["occ"]
    if not occ:
        return
    res, w, h, free = occ["res"], occ["w"], occ["h"], occ["free"]

    def is_free(x, y):
        c, r = int((x - occ["ox"]) / res), h - 1 - int((y - occ["oy"]) / res)
        return 0 <= c < w and 0 <= r < h and free[r * w + c] == 1

    def reach(x, y, nx, ny):
        t, step = 0.0, res / 2
        while t < MARGIN_M:
            if not is_free(x + nx * (t + step), y + ny * (t + step)):
                return t
            t += step
        return MARGIN_M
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
                if not is_free(x, y):
                    continue                     # 點本身在障礙上（畫圖的誤差）不算
                wd = reach(x, y, nx, ny) + reach(x, y, -nx, -ny)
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


# ---------------------------------------------------------------- 給人看的圖
def render(m, f, out):
    """占據地圖＋路網（窄的路段標橘色）＋點（id 與名稱）＋現在的管制區（綠框與名稱）→ PNG。沒有 Pillow 回 None。"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None
    occ, pts = m["occ"], m["points"]
    s = 4 if occ and max(occ["w"], occ["h"]) <= 500 else 2
    if occ:
        img = Image.frombytes("L", (occ["w"], occ["h"]), bytes(255 if v else 60 for v in occ["free"])).convert("RGB")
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
    font = None
    for fp in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.isfile(fp):
            font = ImageFont.truetype(fp, 20, index=0)
            break
    font = font or ImageFont.load_default()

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


def execute(argv):
    opts, err = parse_args(argv)
    if err:
        return err
    path, err = locate(opts["map"])
    if err:
        return err
    try:
        m = load(path)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return f"[ERROR] 拓譜圖讀不到：{path}（{type(e).__name__}: {e}）。下一步：確認是 GeoJSON（FeatureCollection）；換一張地圖。"
    if not m["edges"]:
        return f"[ERROR] {path} 沒有任何路段（LineString），算不出路網。下一步：換一張地圖，或請使用者確認拓譜圖。"
    f = facts(m, opts["robot"])
    text = report(m, f)
    logs = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "logs", "site_map")
    stem = os.path.splitext(os.path.basename(path))[0]
    png = render(m, f, os.path.join(logs, f"{stem}-{time.strftime('%Y%m%d_%H%M%S')}.png"))
    return text + (f"\n圖（地圖＋路網，窄的路段是橘色、管制區是綠框）：{png}" if png else "\n（沒有 Pillow，沒有畫圖）")


def main():
    print(execute(sys.argv[1:]))


if __name__ == "__main__":
    main()
