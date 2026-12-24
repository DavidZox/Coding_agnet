"""場域地圖（site_map）的自我測試：不連調度系統、不用模型。

- 假的地圖套件（測試時在暫存目錄造：maps/active.yaml、maps/<場域>/ 的拓譜圖 GeoJSON、占據地圖 PGM 與它的 YAML、map_info.yaml），
  名稱都是編的；故意放幾個標錯的地方：別台要經過的點標成可以停、管制區的容量比站多、亂畫的管制區、窄的一排站沒有管制區、分支裡有單行道。
- 真的場域（使用者的地圖套件，不進版控）：照固定的 commit 從 git 取出選用的那一張，放在專案外的 ~/cah_eval/map_snapshots/<commit>/
  （跟真實專案評測的快照一樣）；取不到（這台沒有那個 repo）就略過。核對：人畫的每一個交通管制區都是程式算的一個分支（點與入口一樣）、
  人標的能不能停等跟「分支到底」一致、不一致的地方 0（多模態第一步量過的，設計筆記 2.125、2.126；之後不能變差）。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from selftest import SCRIPTS, Skip, assert_error, first_line, run_script

_MAIN = sys.modules.get("__main__")
SkipTest = getattr(_MAIN, "Skip", Skip) if os.path.basename(getattr(_MAIN, "__file__", "") or "") == "selftest.py" else Skip

RES = 0.05
W, H = 400, 200                     # 20 m × 10 m
REAL_REPO = os.path.expanduser("~/fih_humanoid_amr")
REAL_COMMIT = "914d6ad3"            # 多模態第一步量的那一版（fih_rmf_system、fih_rmf_maps 的 HEAD，2026-12-02）
REAL_MAPS = "amr_base/src/fih_rmf_maps/maps"


def _module():
    sys.path.insert(0, SCRIPTS)
    import site_map_cmd
    return site_map_cmd


# 假的場域：主幹 A(1)–J1(2)–J2(3)–J3(4)–E(5)，寬 2.0 m；J1 往北一排三個站（11、12、13，中間有一個間隔點 101），寬 0.9 m，有管制區；
# J1 往南一排兩個站（41、42），寬 0.9 m，沒有管制區；J2 往南到 K(6)，再分兩個充電站（21、22），寬 0.8 m，管制區的容量寫 3；
# J3 往北一個待命位（31），寬 1.5 m，單行道 J3→31。
NODES = {1: (2, 5), 2: (6, 5), 3: (12, 5), 4: (16, 5), 5: (18, 5), 101: (6, 5.75), 11: (6, 6.5), 12: (6, 7.5), 13: (6, 8.5),
         41: (6, 3.5), 42: (6, 2.5), 6: (12, 3), 21: (11, 3), 22: (13, 3), 31: (16, 7)}
NAMES = {11: "甲站1", 12: "甲站2", 13: "甲站3", 41: "乙站1", 42: "乙站2", 21: "充電甲", 22: "充電乙", 31: "待命甲"}
TYPES = {11: "WORKSTATION", 12: "WORKSTATION", 13: "WORKSTATION", 41: "WORKSTATION", 42: "WORKSTATION", 21: "CHARGING_STATION",
         22: "CHARGING_STATION", 31: "PARKING", 2: "INTERSECTION", 3: "INTERSECTION", 4: "INTERSECTION", 6: "INTERSECTION"}
CAN_WAIT = {13: True, 12: True, 11: False, 42: True, 41: False, 21: True, 22: True, 31: True}
LANES = [(1, 2, True), (2, 3, True), (3, 4, True), (4, 5, True), (2, 101, True), (101, 11, True), (11, 12, True), (12, 13, True),
         (2, 41, True), (41, 42, True), (3, 6, True), (6, 21, True), (6, 22, True), (4, 31, None)]
CORRIDORS = [(1.5, 4.0, 18.5, 6.0), (5.55, 5.0, 6.45, 9.0), (5.55, 1.5, 6.45, 5.0), (11.6, 3.0, 12.4, 5.0), (10.6, 2.6, 13.4, 3.4),
             (15.25, 5.0, 16.75, 7.5), (8.0, 6.0, 11.0, 9.0)]                  # 最後一個是主幹北邊的大廳（分塊的測試用）
PILLARS = [(8.8, 6.8, 9.0, 7.0), (9.1, 7.1, 9.3, 7.3), (10.0, 8.0, 10.2, 8.2)]   # 大廳裡的柱子：前兩根相距不到機器人寬（算同一塊），第三根自己一塊
ZONES = [("甲排", [101, 11, 12, 13], [2], 2), ("充電區", [6, 21, 22], [3], 3), ("亂畫的區", [1, 5], [3], 1)]
KEEPOUT = [[8.0, 6.2], [10.0, 6.2], [10.0, 7.0], [8.0, 7.0], [8.0, 6.2]]      # 主幹北邊的一塊禁行區（焦點的測試用）


def _scene(root, with_image=True, extra_geojson=False):
    d = os.path.join(root, "maps", "SceneA")
    os.makedirs(d)
    feats = []
    for i, (x, y) in NODES.items():
        q = {"id": i, "frame": "map", "name": NAMES.get(i, "")}
        if i == 101:
            q["segment_id"] = 900
        if i in TYPES:
            q["object_type"] = TYPES[i]
        if i in CAN_WAIT:
            q["can_wait"] = CAN_WAIT[i]
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [x, y]}, "properties": q})
    for k, (a, b, both) in enumerate(LANES):
        q = {"id": 500 + k, "startid": a, "endid": b, "speed_limit": 0}
        if both is not None:
            q["is_bidirectional"] = both
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [list(NODES[a]), list(NODES[b])]}, "properties": q})
    for k, (name, nodes, entry, cap) in enumerate(ZONES):
        xs, ys = [NODES[n][0] for n in nodes], [NODES[n][1] for n in nodes]
        ring = [[min(xs) - .5, min(ys) - .5], [max(xs) + .5, min(ys) - .5], [max(xs) + .5, max(ys) + .5], [min(xs) - .5, max(ys) + .5],
                [min(xs) - .5, min(ys) - .5]]
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                      "properties": {"id": 700 + k, "type": "traffic_zone", "name": name, "capacity": cap, "node_list": nodes,
                                     "entry_nodes": entry, "lock_strategy": "FIFO"}})
    feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [KEEPOUT]}, "properties": {"id": 800, "type": "keepout"}})
    with open(os.path.join(d, "SceneA.geojson"), "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, ensure_ascii=False)
    if extra_geojson:
        shutil.copy(os.path.join(d, "SceneA.geojson"), os.path.join(d, "SceneB.geojson"))
    if with_image:
        px = bytearray(W * H)                         # 0＝障礙；左下角一塊 205＝沒掃到
        for r in range(H - 20, H):
            for c in range(0, 20):
                px[r * W + c] = 205
        for x0, y0, x1, y1 in CORRIDORS:
            for r in range(H):
                y = (H - 1 - r) * RES
                if not (y0 <= y < y1):
                    continue
                for c in range(W):
                    if x0 <= c * RES < x1:
                        px[r * W + c] = 254
        for x0, y0, x1, y1 in PILLARS:
            for r in range(H):
                y = (H - 1 - r) * RES
                if not (y0 <= y < y1):
                    continue
                for c in range(W):
                    if x0 <= c * RES < x1:
                        px[r * W + c] = 0
        with open(os.path.join(d, "SceneA.pgm"), "wb") as f:
            f.write(b"P5\n%d %d\n255\n" % (W, H) + bytes(px))
        with open(os.path.join(d, "SceneA.yaml"), "w", encoding="utf-8") as f:
            f.write("image: SceneA.pgm\nmode: trinary\nresolution: 0.05\norigin: [0.0, 0.0, 0.0]\nnegate: 0\n"
                    "occupied_thresh: 0.65\nfree_thresh: 0.196\n")
    with open(os.path.join(d, "map_info.yaml"), "w", encoding="utf-8") as f:
        f.write("maps:\n  SceneA.geojson:\n    map_id: SceneA\n    name: 測試場域\n")
    with open(os.path.join(root, "maps", "active.yaml"), "w", encoding="utf-8") as f:
        f.write('map:\n  name: "SceneA"\n  dir: "/elsewhere/maps/SceneA"\nrmf:\n  map_scenario: "SceneA"\n  map_filename: "SceneA.geojson"\n')
    return root


def _run(root, *args):
    return run_script("site_map_cmd.py", *args, env={"RMF_MAPS_DIR": root})[1]


def t_site_map_facts():
    """純函式：分支（核心、入口、另含）、管制區對分支、寬度（沿路線兩側量）、不一致的五種都找到、跟現在的標記一致的不報"""
    sm = _module()
    with tempfile.TemporaryDirectory(prefix="site_map_") as root:
        _scene(root)
        # 這裡還沒設環境變數：用預設的位置（讀法檔的 maps，照 HOME 展開）。HOME 暫時指到暫存目錄，不看這台機器上地圖套件現在的樣子
        # （2026-12-04 使用者的工作區更新後，選用的地圖還沒產生 .geojson，「找到或說要設 RMF_MAPS_DIR」兩種都不是，這一句跟著不過）
        home = os.environ.get("HOME")
        os.environ["HOME"] = os.path.join(root, "no_home")
        try:
            path, err = sm.locate(None)
        finally:
            if home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = home
        assert path is None and "RMF_MAPS_DIR" in err, (path, err)
        os.environ["RMF_MAPS_DIR"] = root
        try:
            path, err = sm.locate(None)
        finally:
            os.environ.pop("RMF_MAPS_DIR", None)
        assert err is None and path.endswith("SceneA.geojson"), (path, err)
        m = sm.load(path)
        assert 101 not in m["main"] and {1, 2, 3, 4, 5, 11, 12, 13, 41, 42, 6, 21, 22, 31} == set(m["main"]), m["main"]
        f = sm.facts(m)
        assert f["core"] == [3], f["core"]                                 # 沒有環：離每個點最遠距離最短的是 J2
        regions = {(r["entry"], frozenset(r["nodes"])): r for r in f["regions"]}
        assert (2, frozenset({11, 12, 13})) in regions and (3, frozenset({6, 21, 22})) in regions, list(regions)
        assert (6, frozenset({21})) in regions and (4, frozenset({31})) in regions and (2, frozenset({41, 42})) in regions
        row = regions[(2, frozenset({11, 12, 13}))]
        assert row["zone"]["name"] == "甲排" and row["stations"] == [11, 12, 13] or sorted(row["stations"]) == [11, 12, 13], row
        assert row["parent"] is not None and regions[(6, frozenset({21}))]["parent"] == regions[(3, frozenset({6, 21, 22}))]["rid"]
        width = {frozenset((e["a"], e["b"])): e["width"] for e in m["edges"]}
        assert 0.85 <= width[frozenset((11, 12))] <= 0.95 and 0.75 <= width[frozenset((6, 21))] <= 0.85, width
        assert width[frozenset((1, 2))] >= 1.95 and 1.45 <= width[frozenset((4, 31))] <= 1.55, "主幹 2.0、待命 1.5（路的盡頭的牆不算）"
        cls = m["occ"]["cls"]
        assert cls.count(2) == 400 and cls.count(0) > 0 and cls.count(1) > 0 and sm._is_free(m["occ"], 0.1, 0.1) is False, \
            "沒掃到（205）跟障礙分開記（畫圖用），量寬度時一樣當障礙"
        issues = "\n".join(f["issues"])
        assert len(f["issues"]) == 5, f["issues"]
        for want in ("12 甲站2：標成可以停下來等，但它連 2 條路段——別台要經過", "管制區「充電區」：容量 3 台，比裡面的站（2 個）多",
                     "管制區「亂畫的區」：區域裡的點（1、5）沒有連在一起", "有 2 個站，站都不在管制區裡", "分支裡有單行道（4→31）"):
            assert want in issues, (want, issues)
        assert "甲排" not in issues and "13 甲站3" not in issues, "跟標記一致的不報"
        corridor = sm.facts(dict(m, polys=[{"props": {"type": "traffic_zone", "name": "主幹的窄段", "capacity": 1, "node_list": [2, 3],
                                                       "entry_nodes": [1]}, "ring": [(0, 0)]}]))
        assert not [x for x in corridor["issues"] if "主幹的窄段" in x], ("通道型的管制區不比站數、點連在一起、入口接到區域", corridor["issues"])


def t_site_map_report():
    """給模型的文字：第一行是程式算的數量、各節的標題與每一筆、圖畫在 logs/site_map/"""
    with tempfile.TemporaryDirectory(prefix="site_map_") as root:
        _scene(root)
        out = _run(root)
        head = first_line(out)
        assert head.startswith("[PASS] 場域地圖：測試場域（SceneA）——") and "跟現在的標記不一致 5" in head and "交通管制區 3" in head, head
        for want in ("## 跟現在的標記不一致的地方（5）", "## 分支（", "另含", "## 交通管制區（3）", "「甲排」：入口 2、容量 2、FIFO、點 11、12、13——跟 R",
                     "（死巷型）", "「亂畫的區」：入口 3、容量 1、FIFO、點 1、5——不是一個分支（通道或路口型）",
                     "## 路口（4；連 3 條以上的點）", "## 站（8；有名稱或是站的種類）", "- 13 甲站3（業務站點，可以停）｜分支到底",
                     "- 12 甲站2（業務站點，可以停）｜別台要經過", "## 最窄的路段", "（兩台並排不下）", "## 單行道與限速（單行道 1",
                     "- 單行道 4→31", "沿著路線量兩側障礙的距離"):
            assert want in out, (want, out[:3000])
        png = out.splitlines()[-1].rsplit("：", 1)[-1]
        assert png.endswith(".png") and os.path.isfile(png) and os.path.dirname(png) == _module().logs_path(_module()._PROJECT_ROOT, "site_map"), out.splitlines()[-1]
        os.remove(png)


def t_site_map_args_and_errors():
    """參數與每一種 [ERROR]：不認得的選項、多給一張、--robot、找不到地圖（附有的名稱）、一個資料夾好幾份、沒有 active.yaml、不是 GeoJSON、沒有路段；
    沒有占據地圖照樣列形狀（寬度量不到）"""
    sm = _module()
    assert sm.parse_args(["x", "--robot", "0.7"]) == ({"map": "x", "robot": 0.7, "at": None, "radius": 3.0, "zoom": None}, None)
    for bad, word in ((["--nope"], "不認得的選項"), (["a", "b"], "只能給一張地圖"), (["--robot"], "後面要接"), (["--robot", "x"], "要是數字"),
                      (["--robot", "9"], "0.1～3")):
        assert str(sm.parse_args(bad)[1]).startswith("[ERROR]") and word in sm.parse_args(bad)[1], bad
    with tempfile.TemporaryDirectory(prefix="site_map_") as root:
        _scene(root, extra_geojson=True)
        assert_error(_run(root, "nope"), "找不到地圖「nope」", "SceneA（2 份）", "下一步")
        assert_error(_run(root, "SceneA"), "有 2 份拓譜圖", "SceneA/SceneA", "SceneA/SceneB")
        for arg, what in (("SceneA/SceneB", "「資料夾/檔名」"), (os.path.join(root, "maps", "SceneA", "SceneA.geojson"), ".geojson 的路徑")):
            out = _run(root, arg)
            assert first_line(out).startswith("[PASS]"), what
            os.remove(out.splitlines()[-1].rsplit("：", 1)[-1])          # 這個測試畫的圖不留
        os.remove(os.path.join(root, "maps", "active.yaml"))
        assert_error(_run(root), "沒有選用的地圖", "RMF_MAPS_DIR")
    with tempfile.TemporaryDirectory(prefix="site_map_") as root:
        _scene(root, with_image=False)
        out = _run(root)
        assert first_line(out).startswith("[PASS]") and "沒有地圖 YAML" in out and "量不到" in out, out[:600]
        with open(os.path.join(root, "maps", "SceneA", "SceneA.geojson"), "w", encoding="utf-8") as f:
            f.write('{"type": "Feature"}')
        assert_error(_run(root), "拓譜圖讀不到", "下一步")
        with open(os.path.join(root, "maps", "SceneA", "SceneA.geojson"), "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": [
                {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": {"id": 1}}]}, f)
        assert_error(_run(root), "沒有任何路段", "下一步")


def _real_snapshot():
    """使用者的地圖套件在固定的 commit 選用的那一張 → 專案外的快照目錄（maps/active.yaml 與那個場域的檔案）；取不到回 None。"""
    snap = os.path.expanduser(os.path.join("~", "cah_eval", "map_snapshots", REAL_COMMIT))
    if os.path.isfile(os.path.join(snap, "maps", "active.yaml")):
        return snap
    if not os.path.isdir(os.path.join(REAL_REPO, ".git")):
        return None

    def show(rel):
        r = subprocess.run(["git", "-C", REAL_REPO, "show", f"{REAL_COMMIT}:{REAL_MAPS}/{rel}"], capture_output=True, timeout=60)
        return r.stdout if r.returncode == 0 else None
    active = show("active.yaml")
    if active is None:
        return None
    sys.path.insert(0, SCRIPTS)
    import site_map_cmd
    y = site_map_cmd._yaml_scalars(active.decode("utf-8"))
    scen = y.get("rmf.map_scenario")
    listing = subprocess.run(["git", "-C", REAL_REPO, "ls-tree", "--name-only", REAL_COMMIT, f"{REAL_MAPS}/{scen}/"],
                             capture_output=True, text=True, timeout=60).stdout.split()
    tmp = snap + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "maps", scen))
    with open(os.path.join(tmp, "maps", "active.yaml"), "wb") as f:
        f.write(active)
    for full in listing:
        name = os.path.basename(full)
        if name.endswith((".geojson", ".yaml", ".pgm", ".png")):
            data = show(f"{scen}/{name}")
            if data is not None:
                with open(os.path.join(tmp, "maps", scen, name), "wb") as f:
                    f.write(data)
    os.replace(tmp, snap)
    return snap


def t_site_map_real():
    """真的場域（使用者的地圖套件在固定的 commit，快照在專案外）：人畫的每一個交通管制區都是程式算的一個分支、能不能停等跟「分支到底」一致、不一致 0"""
    snap = _real_snapshot()
    if not snap:
        raise SkipTest(f"取不到使用者的地圖套件（{REAL_REPO} 的 {REAL_COMMIT}）")
    sm = _module()
    os.environ["RMF_MAPS_DIR"] = snap
    try:
        path, err = sm.locate(None)
    finally:
        os.environ.pop("RMF_MAPS_DIR", None)
    assert err is None, err
    m = sm.load(path)
    f = sm.facts(m)
    assert f["zones"] and all(any(r["zone"] is z for r in f["regions"]) for z in f["zones"]), \
        [z["name"] for z in f["zones"] if not any(r["zone"] is z for r in f["regions"])]
    labeled = [i for i in f["nodes"] if m["points"][i]["props"].get("can_wait") is not None]
    wrong = [i for i in labeled if (m["points"][i]["props"]["can_wait"] is True) != (f["deg"][i] == 1)]
    assert labeled and not wrong, ("能不能停等跟分支到底不一致", wrong)
    assert f["issues"] == [], f["issues"]


def t_site_map_focus():
    """焦點（--at）：座標與朝向——在哪條路段、離兩端多遠、朝哪一站、在哪個管制區、禁行區在哪一邊、前後左右到障礙、通道寬、分支、附近的點、局部圖；
    站的名稱與管制區的名稱也能當焦點；--at=值 的寫法；找不到焦點附這張圖的站與管制區"""
    sm = _module()
    with tempfile.TemporaryDirectory(prefix="site_map_") as root:
        _scene(root)
        os.environ["RMF_MAPS_DIR"] = root
        try:
            path, _ = sm.locate(None)
        finally:
            os.environ.pop("RMF_MAPS_DIR", None)
        m = sm.load(path)
        f = sm.facts(m)
        focus, err = sm.focus_point(m, f, "6,7.0,1.5708")                  # 甲排的通道裡、甲站1 與甲站2 中間、朝北
        assert err is None and focus["yaw"] == 1.5708, (focus, err)
        loc = sm.local(m, f, focus, 3.0)
        assert (loc["lane"]["a"], loc["lane"]["b"]) in ((11, 12), (12, 11)) and loc["lane"]["on"], loc["lane"]
        assert loc["lane"]["width"] == 0.85 and loc["heading"] == {"toward": 12}, (loc["lane"], loc.get("heading"))   # 0.9 m 的走道照半格量
        assert [z["name"] for z in loc["zones"]] == ["甲排"] and loc["branch"]["entry"] == 2, (loc["zones"], loc["branch"])
        keep = loc["keepouts"][0]
        assert not keep["inside"] and 1.95 <= keep["dist"] <= 2.05 and keep["side"] == "右邊", keep
        space = dict(loc["space"])
        assert 0.4 <= space["左邊"] <= 0.5 and 0.4 <= space["右邊"] <= 0.5 and space["前方"] >= 1.4, space
        assert [i for _, i, _ in loc["near"]][:2] == [11, 12] or [i for _, i, _ in loc["near"]][:2] == [12, 11], loc["near"]
        out = _run(root, "--at=6,7.0,1.5708")
        head = first_line(out)
        assert head.startswith("[PASS] 場域地圖的局部：測試場域 的位置 (6.0, 7.0)") and "朝 12 甲站2" in head and "在管制區「甲排」裡" in head, head
        for want in ("## 位置", "這裡的通道寬 0.85 m（兩台並排不下）", "## 區域", "- 在管制區「甲排」裡：容量 2、入口 2", "- 禁行區 1：2.0 m，在右邊",
                     "## 周圍的空間", "左邊 0.4", "## 所在的分支", "（入口 2）：站 3 個（11 甲站1、12 甲站2、13 甲站3）", "## 附近的點（半徑 3.0 m"):
            assert want in out, (want, out[:2000])
        png = out.splitlines()[-1].rsplit("：", 1)[-1]
        assert png.endswith(".png") and "-at-" in png and os.path.isfile(png), out.splitlines()[-1]
        os.remove(png)
        out = _run(root, "--at", "甲站3")
        assert "的點 13 甲站3" in first_line(out) and "在點 13 甲站3（業務站點，可以停） 上：在路網裡是分支到底" in out, out[:800]
        out = _run(root, "--at", "充電區", "--radius", "1")
        assert "的管制區「充電區」的中間" in first_line(out) and "半徑" in out, out[:600]
        assert_error(_run(root, "--at", "不存在"), "找不到焦點「不存在」", "甲站1", "充電區", "下一步")
        assert str(sm.parse_args(["--at"])[1]).startswith("[ERROR]") and str(sm.parse_args(["--at", "1,2", "--radius", "50"])[1]).startswith("[ERROR]")
        for left in [os.path.join(os.path.dirname(png), x) for x in os.listdir(os.path.dirname(png)) if x.startswith("SceneA-")]:
            os.remove(left)                                   # 這個測試畫的圖不留


MAP_PX = 800                        # 局部圖的地圖那一塊（site_map 的 render_local 預設的大小）
PURPLE, LANE, LABEL_BG = (150, 0, 150), (30, 90, 220), (210, 245, 250)     # render_local 畫焦點的紫色、路段的藍色、分塊編號的底色


def _count(png, color, box=None):
    """圖上這個顏色的像素數；box＝地圖那一塊裡的 (左, 上, 右, 下)，不給就是整塊地圖（不含邊上的座標）。"""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    pad = (im.size[0] - MAP_PX) // 2
    left, top, right, bottom = box or (0, 0, MAP_PX, MAP_PX)
    crop = im.crop((pad + int(left), pad + int(top), pad + int(right), pad + int(bottom)))
    return sum(1 for c in crop.getdata() if c == color)


def t_site_map_blocks():
    """障礙的分塊與放大（--zoom）：不能走的格子相距不到機器人寬的算同一塊（兩根靠近的柱子一塊、遠的那根自己一塊、大塊的牆碰到邊）、
    每一塊離哪一段路線、在哪一邊、多遠；報告的一節與圖上的編號；--zoom 放大那一塊（蓋到路段上最近的一處、格線變細；大塊的只放大對著路段的那一處；
    紫色的焦點照它真正的位置畫，在畫面外就沒有，不畫在畫面的中心）；編號不對、沒有 --at、寫法不對都回 [ERROR]"""
    sm = _module()
    with tempfile.TemporaryDirectory(prefix="site_map_") as root:
        _scene(root)
        os.environ["RMF_MAPS_DIR"] = root
        try:
            path, _ = sm.locate(None)
        finally:
            os.environ.pop("RMF_MAPS_DIR", None)
        m = sm.load(path)
        f = sm.facts(m)
        focus, _ = sm.focus_point(m, f, "9.5,5.0,1.5708")
        loc = sm.local(m, f, focus, 3.5)

        def holding(x, y):
            return [b for b in loc["blocks"] if b["box"][0] <= x <= b["box"][2] and b["box"][1] <= y <= b["box"][3]]
        ab, c = holding(8.9, 6.9), holding(10.1, 8.1)
        assert len(ab) == 1 and holding(9.2, 7.2) == ab and len(c) == 1 and c != ab, ("靠近的兩根一塊、遠的自己一塊", loc["blocks"])
        ab, c = ab[0], c[0]
        assert abs(ab["occupied"] - 0.08) < 0.011 and abs(c["occupied"] - 0.04) < 0.011 and not ab["edge"] and not c["edge"], (ab, c)
        assert ab["lane"]["side"] == "上" and (ab["lane"]["a"], ab["lane"]["b"]) in ((2, 3), (3, 2)) and 1.7 <= ab["lane"]["dist"] <= 1.85, ab
        assert 8.8 <= ab["lane"]["at"][0] <= 9.0 and 6.8 <= ab["lane"]["at"][1] <= 6.9, ("最靠近路段的一處：柱子 A 的下緣", ab["lane"])
        assert any(b["edge"] for b in loc["blocks"]) and [b["id"] for b in loc["blocks"]] == [f"B{k}" for k in range(1, len(loc["blocks"]) + 1)]
        out = _run(root, "--at", "9.5,5.0,1.5708", "--radius", "3.5")
        assert f"## 障礙的分塊（{len(loc['blocks'])}；" in out and f"- {ab['id']}：在路段 2–3 的上邊" in out and "障礙 0.08 m²" in out, out[-1500:]
        out = _run(root, "--at", "9.5,5.0,1.5708", "--radius", "3.5", "--zoom", ab["id"].lower())
        assert first_line(out).startswith(f"[PASS] 場域地圖的放大：{ab['id']}") and "在路段 2–3 的上邊" in first_line(out), out[:400]
        png = out.splitlines()[-1].rsplit("：", 1)[-1]
        assert png.endswith(".png") and "-zoom-" in png and os.path.isfile(png), out
        z = sm.zoom_view(m, f, focus, ab)

        def pix(x, y):                                  # 地圖座標 → 放大的圖（地圖那一塊）的像素
            sc = MAP_PX / (2 * z["radius"])
            return (x - (z["focus"]["x"] - z["radius"])) * sc, ((z["focus"]["y"] + z["radius"]) - y) * sc
        (fu, fv), (ru, rv), mid = pix(*ab["lane"]["foot"]), pix(focus["x"], focus["y"]), MAP_PX // 2
        assert _count(png, LANE, (fu - 6, fv - 6, fu + 7, fv + 7)) > 0, ("蓋到路段 2–3 上最近的一處（看得到跟路段之間的空間）", z["radius"])
        assert _count(png, PURPLE, (ru - 6, rv - 6, ru + 7, rv + 7)) > 0 and _count(png, PURPLE, (mid - 10, mid - 10, mid + 11, mid + 11)) == 0, \
            "紫色畫在焦點（在放大的範圍裡），不在畫面的中心"
        far = next(b for b in loc["blocks"] for zz in [sm.zoom_view(m, f, focus, b)]
                   if abs(focus["x"] - zz["focus"]["x"]) > zz["radius"] + 0.8 or abs(focus["y"] - zz["focus"]["y"]) > zz["radius"] + 0.8)
        out = _run(root, "--at", "9.5,5.0,1.5708", "--radius", "3.5", "--zoom", far["id"])
        assert _count(out.splitlines()[-1].rsplit("：", 1)[-1], PURPLE) == 0, ("焦點在放大的範圍外：圖上沒有紫色", far["id"])
        big = next(b for b in loc["blocks"] if b["edge"] and b.get("lane") and b["lane"]["dist"] >= 0.5)
        zb = sm.zoom_view(m, f, focus, big)
        assert zb["part"] and zb["radius"] <= sm.ZOOM_MAX_M and all(
            abs(x - zb["focus"]["x"]) < zb["radius"] and abs(y - zb["focus"]["y"]) < zb["radius"] for x, y in (big["lane"]["at"], big["lane"]["foot"])), \
            ("大塊的牆：只放大它對著路段的那一處（最靠近的一處與路段上對著它的一處）", big, zb["radius"])
        out = _run(root, "--at", "9.5,5.0,1.5708", "--radius", "3.5", "--zoom", big["id"])
        assert "這一塊太大，只放大它對著路段的那一處" in first_line(out), first_line(out)
        assert_error(_run(root, "--at", "9.5,5.0,1.5708", "--zoom", "B99"), "沒有障礙 B99", "有：B1", "下一步")
        assert str(sm.parse_args(["--zoom", "B1"])[1]).startswith("[ERROR]") and "要跟 --at" in sm.parse_args(["--zoom", "B1"])[1]
        assert str(sm.parse_args(["--at", "1,2", "--zoom", "x"])[1]).startswith("[ERROR]")
        for left in [os.path.join(os.path.dirname(png), x) for x in os.listdir(os.path.dirname(png)) if x.startswith("SceneA-")]:
            os.remove(left)


def t_site_map_view_record():
    """給 image_zoom 的：局部圖與放大的圖旁邊另存同名的 .json（重畫的參數、圖上的像素跟地圖座標的關係——圖上紫色十字的中心換回去就是焦點）；
    兩端不在畫面裡的路段標「路段 a–b」（放大之後也認得出是哪一段；兩端都在的不標）；放大的圖不把分塊的編號畫在畫面裡（寫在說明）"""
    sm = _module()
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="site_map_") as root:
        _scene(root)
        os.environ["RMF_MAPS_DIR"] = root
        try:
            path, _ = sm.locate(None)
        finally:
            os.environ.pop("RMF_MAPS_DIR", None)
        m = sm.load(path)
        f = sm.facts(m)
        focus, _ = sm.focus_point(m, f, "9.5,5.0,1.5708")
        loc = sm.local(m, f, focus, 3.5)
        ab = next(b for b in loc["blocks"] if b["box"][0] <= 8.9 <= b["box"][2] and b["box"][1] <= 6.9 <= b["box"][3])
        z = sm.zoom_view(m, f, focus, ab)
        assert [t for t, _, _ in sm.lane_tags(m, z)] == ["路段 2–3"] and [t for t, _, _ in sm.lane_tags(m, loc)] == ["路段 3–4"], \
            ("放大的圖：2–3 的兩端都在外面；局部圖：3–4 的一端在外面、2–3 兩端都在不標", sm.lane_tags(m, z), sm.lane_tags(m, loc))
        out = _run(root, "--at", "9.5,5.0", "--radius", "3.5")
        png = out.splitlines()[-1].rsplit("：", 1)[-1]
        with open(os.path.splitext(png)[0] + ".json", encoding="utf-8") as fh:
            rec = json.load(fh)
        assert rec["tool"] == "site_map" and rec["at"] == "9.5,5.0" and rec["radius"] == 3.5 and rec["zoom"] is None and rec["map"] == os.path.abspath(path), rec
        im = Image.open(png).convert("RGB")
        pts = [(x + 0.5, y + 0.5) for y in range(im.size[1]) for x in range(im.size[0]) if im.getpixel((x, y)) == PURPLE]
        u, v = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        fr = rec["frame"]
        wx, wy = fr["origin"][0] + (u - fr["area"][0]) * fr["scale"][0], fr["origin"][1] + (v - fr["area"][1]) * fr["scale"][1]
        assert abs(wx - 9.5) < 0.03 and abs(wy - 5.0) < 0.03, ("紫色十字的中心換回地圖座標", wx, wy, fr)
        assert _count(png, LABEL_BG) > 0, "局部圖：分塊的編號畫在框的角上"
        out = _run(root, "--at", "9.5,5.0", "--radius", "3.5", "--zoom", ab["id"])
        zpng = out.splitlines()[-1].rsplit("：", 1)[-1]
        with open(os.path.splitext(zpng)[0] + ".json", encoding="utf-8") as fh:
            zrec = json.load(fh)
        assert zrec["zoom"] == ab["id"] and zrec["frame"] == sm.local_frame(sm.zoom_view(m, f, sm.focus_point(m, f, "9.5,5.0")[0], ab)), zrec
        assert _count(zpng, LABEL_BG) == 0, "放大的圖：分塊的編號不畫在畫面裡（寫在下面的說明）"
        for left in [os.path.join(os.path.dirname(png), x) for x in os.listdir(os.path.dirname(png)) if x.startswith("SceneA-")]:
            os.remove(left)                                   # 這個測試畫的圖與 .json 不留
