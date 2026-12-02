"""評測的調度系統的世界（24-2c）：照現在的調度系統（fih_rmf_system 914d6ad3）的地圖套件寫——maps/active.yaml、場域資料夾裡同名的
GeoJSON、占據地圖（PGM＋YAML，另有 PNG 給地圖影像）、map_info.yaml、robots.yaml（名冊）。名稱、座標、數值都是編的（實際廠區的資料不進這個 repo）。

同一份世界給三個地方用：模擬的調度系統（sandbox 把地圖套件放進 rmf_sim 容器，它照真的系統讀）、site_map（agent 的 RMF_MAPS_DIR 指到同一份）、
情境與檢查（facts()）。

    python3 sim_world.py <目錄>      # 寫一份地圖套件到 <目錄>（<目錄>/maps/…）
"""
import json
import os
import sys

SITE_NAME = "評測工廠"
SCENARIO = "DemoPlant"
MAP_NAME = "DemoPlant_A"
MAP_ID = "demo-plant-a"
MAP_VERSION = 3
RES = 0.05                     # 占據地圖：每格幾公尺
SIZE = (32.0, 16.0)            # 寬、高（公尺）；原點在左下角

# 點：id、名稱（路口與間格節點沒有名稱）、座標、種類，站的其他欄位
_STATION = {"station_type": "normal", "dock_type": None, "staging_pose": None, "dock_pose": None, "marker_type": None, "marker": None,
            "station_role": None, "action_type": None, "queue_nodes": [], "resource_group_id": None, "supported_load_types": None,
            "stay_time": None, "station_group": None, "charger_type": None}
NODES = [
    # 主通道（y＝8）
    {"id": 1, "name": "暫停1", "x": 2.0, "y": 8.0, "object_type": "TEMP_PARKING", "can_wait": True},
    {"id": 2, "name": "", "x": 5.0, "y": 8.0, "object_type": "WAYPOINT", "segment_id": 301, "segment_index": 1},
    {"id": 3, "name": "", "x": 8.0, "y": 8.0, "object_type": "INTERSECTION"},
    {"id": 4, "name": "", "x": 14.0, "y": 8.0, "object_type": "INTERSECTION"},
    {"id": 5, "name": "", "x": 20.0, "y": 8.0, "object_type": "INTERSECTION"},
    {"id": 6, "name": "", "x": 26.0, "y": 8.0, "object_type": "INTERSECTION"},
    {"id": 7, "name": "收料", "x": 30.0, "y": 8.0, "object_type": "WORKSTATION", "station_role": "PICKUP", "action_type": "pick",
     "station_type": "docking", "dock_type": "shelf"},
    # 組裝線（路口 3 往北的窄巷，死巷；排隊點在巷口）
    {"id": 8, "name": "排隊1", "x": 8.0, "y": 9.6, "object_type": "QUEUE"},
    {"id": 9, "name": "組裝1", "x": 8.0, "y": 10.8, "object_type": "WORKSTATION", "station_role": "DROPOFF", "action_type": "drop",
     "queue_nodes": [8]},
    {"id": 10, "name": "組裝2", "x": 8.0, "y": 12.2, "object_type": "WORKSTATION", "station_role": "DROPOFF", "action_type": "drop",
     "queue_nodes": [8]},
    {"id": 11, "name": "組裝3", "x": 8.0, "y": 13.6, "object_type": "WORKSTATION", "station_role": "DROPOFF", "action_type": "drop",
     "queue_nodes": [8], "can_wait": True},
    # 出貨（路口 4 往南）
    {"id": 12, "name": "", "x": 14.0, "y": 4.0, "object_type": "INTERSECTION"},
    {"id": 13, "name": "出貨1", "x": 12.0, "y": 4.0, "object_type": "WORKSTATION", "station_role": "DROPOFF", "action_type": "drop",
     "can_wait": True},
    {"id": 14, "name": "出貨2", "x": 16.0, "y": 4.0, "object_type": "WORKSTATION", "station_role": "DROPOFF", "action_type": "drop",
     "can_wait": True},
    # 充電（路口 5 往北）
    {"id": 15, "name": "", "x": 20.0, "y": 11.2, "object_type": "INTERSECTION"},
    {"id": 16, "name": "充電1", "x": 18.5, "y": 11.2, "object_type": "CHARGING_STATION", "station_type": "docking", "dock_type": "charger",
     "can_wait": True},
    {"id": 17, "name": "充電2", "x": 21.5, "y": 11.2, "object_type": "CHARGING_STATION", "station_type": "docking", "dock_type": "charger",
     "can_wait": True},
    # 待命（路口 6 往南）
    {"id": 18, "name": "", "x": 26.0, "y": 4.5, "object_type": "INTERSECTION"},
    {"id": 19, "name": "待命1", "x": 24.5, "y": 4.5, "object_type": "PARKING", "can_wait": True},
    {"id": 20, "name": "待命2", "x": 27.5, "y": 4.5, "object_type": "PARKING", "can_wait": True},
]
# 路段：id、兩端、雙向、主幹或分支、速限（m/s）；切成小段的另有 segment_id、segment_index
LANES = [
    {"id": 101, "a": 1, "b": 2, "road_class": "MAIN", "segment_id": 301, "segment_index": 1},
    {"id": 102, "a": 2, "b": 3, "road_class": "MAIN", "segment_id": 301, "segment_index": 2},
    {"id": 103, "a": 3, "b": 4, "road_class": "MAIN"},
    {"id": 104, "a": 4, "b": 5, "road_class": "MAIN"},
    {"id": 105, "a": 5, "b": 6, "road_class": "MAIN"},
    {"id": 106, "a": 6, "b": 7, "road_class": "MAIN"},
    {"id": 107, "a": 3, "b": 8, "road_class": "BRANCH", "speed_limit": 0.4},
    {"id": 108, "a": 8, "b": 9, "road_class": "BRANCH", "speed_limit": 0.4},
    {"id": 109, "a": 9, "b": 10, "road_class": "BRANCH", "speed_limit": 0.4},
    {"id": 110, "a": 10, "b": 11, "road_class": "BRANCH", "speed_limit": 0.4},
    {"id": 111, "a": 4, "b": 12, "road_class": "BRANCH"},
    {"id": 112, "a": 12, "b": 13, "road_class": "BRANCH"},
    {"id": 113, "a": 12, "b": 14, "road_class": "BRANCH"},
    {"id": 114, "a": 5, "b": 15, "road_class": "BRANCH"},
    {"id": 115, "a": 15, "b": 16, "road_class": "BRANCH"},
    {"id": 116, "a": 15, "b": 17, "road_class": "BRANCH"},
    {"id": 117, "a": 6, "b": 18, "road_class": "BRANCH"},
    {"id": 118, "a": 18, "b": 19, "road_class": "BRANCH"},
    {"id": 119, "a": 18, "b": 20, "road_class": "BRANCH"},
]
# 交通管制區與禁行區（外圈的點，公尺）
ZONES = [
    {"id": 201, "type": "traffic_zone", "name": "組裝線", "capacity": 2, "node_list": [8, 9, 10, 11], "edge_list": [107, 108, 109, 110],
     "entry_nodes": [3], "lock_strategy": "FIFO", "wait_threshold_s": 30, "ring": [[7.2, 9.2], [8.8, 9.2], [8.8, 14.2], [7.2, 14.2]]},
    {"id": 202, "type": "traffic_zone", "name": "充電區", "capacity": 2, "node_list": [15, 16, 17], "edge_list": [114, 115, 116],
     "entry_nodes": [5], "lock_strategy": "FIFO", "wait_threshold_s": 60, "ring": [[17.8, 9.2], [22.2, 9.2], [22.2, 12.0], [17.8, 12.0]]},
    {"id": 203, "type": "keepout", "ring": [[15.6, 10.2], [17.4, 10.2], [17.4, 11.8], [15.6, 11.8]]},
]
# 占據地圖的空地（x1, y1, x2, y2；其他都是障礙，左下角一塊沒掃到）
FREE = [
    (1.2, 6.8, 30.8, 9.2),        # 主通道（寬 2.4 m）
    (7.5, 9.2, 8.5, 14.2),        # 組裝線的窄巷（寬 1.0 m：兩台並排不下）
    (13.2, 3.2, 14.8, 6.8),       # 往出貨
    (11.2, 3.2, 16.8, 4.8),       # 出貨的橫巷
    (19.2, 9.2, 20.8, 10.4),      # 往充電
    (17.8, 10.4, 22.2, 12.0),     # 充電的橫巷
    (15.2, 9.2, 17.8, 12.4),      # 大廳（裡面一塊禁行區）
    (25.2, 3.6, 26.8, 6.8),       # 往待命
    (23.8, 3.6, 28.2, 5.4),       # 待命的橫巷
]
UNKNOWN = [(0.0, 0.0, 3.0, 2.5)]
ROBOTS = ["tb1", "tb2", "tb3", "tb4", "tb5"]
TYPE_LABELS = {"WORKSTATION": "業務站點", "CHARGING_STATION": "充電站", "PARKING": "待命區停靠位", "TEMP_PARKING": "暫時停靠位",
               "QUEUE": "排隊位", "INTERSECTION": "路口", "WAYPOINT": "路點"}


def _node_props(n):
    q = {"id": n["id"], "frame": "map", "name": n["name"], "object_type": n["object_type"], "can_wait": bool(n.get("can_wait", False)),
         "capacity": 1, "state_source_mode": "AMR_ONLY", "allowed_deviation_xy": 0.1, "allowed_deviation_theta": 0.1}
    if n["object_type"] == "WAYPOINT":
        q.update(segment_id=n["segment_id"], segment_index=n["segment_index"])
    elif n["object_type"] not in ("INTERSECTION",):
        q.update(_STATION)
        q["yaw"] = 0.0
        for k in _STATION:
            if k in n:
                q[k] = n[k]
        if q["station_type"] == "docking":
            q["dock_pose"] = {"x": n["x"], "y": n["y"], "yaw": 0.0}
            q["staging_pose"] = {"x": n["x"], "y": round(n["y"] - 0.6 if n["y"] > 8 else n["y"] + 0.6, 2), "yaw": 0.0}
    return q


def geojson():
    """世界 → 現在的調度系統的拓譜圖（FeatureCollection；每個要素的 id 都是整數、不重複）。"""
    by_id = {n["id"]: n for n in NODES}
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [n["x"], n["y"]]}, "properties": _node_props(n)} for n in NODES]
    for e in LANES:
        a, b = by_id[e["a"]], by_id[e["b"]]
        q = {"id": e["id"], "startid": e["a"], "endid": e["b"], "is_bidirectional": e.get("bidirectional", True),
             "speed_limit": e.get("speed_limit", 0.8), "can_wait": False, "road_class": e["road_class"],
             "segment_id": e.get("segment_id"), "segment_index": e.get("segment_index"), "spacing_m": None, "resource_group_id": None}
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[a["x"], a["y"]], [b["x"], b["y"]]]},
                      "properties": q})
    for z in ZONES:
        ring = z["ring"] + z["ring"][:1]
        q = {"id": z["id"], "type": z["type"]}
        if z["type"] == "traffic_zone":
            q.update({k: z[k] for k in ("name", "capacity", "node_list", "edge_list", "entry_nodes", "lock_strategy", "wait_threshold_s")},
                     object_type="TRAFFIC_ZONE")
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": q})
    return {"type": "FeatureCollection",
            "fih_map_version": {"map_id": MAP_ID, "map_version": MAP_VERSION, "digest": "", "published_at": "2026-12-01T09:00:00+08:00"},
            "features": feats}


def occupancy():
    """占據地圖 → (寬, 高, bytes)；254 空地、0 障礙、205 沒掃到（map_server 的 trinary）。"""
    w, h = int(round(SIZE[0] / RES)), int(round(SIZE[1] / RES))
    px = bytearray(w * h)
    for value, rects in ((205, UNKNOWN), (254, FREE)):
        for x1, y1, x2, y2 in rects:
            c1, c2 = int(round(x1 / RES)), int(round(x2 / RES))
            r1, r2 = int(round(h - y2 / RES)), int(round(h - y1 / RES))
            for r in range(max(0, r1), min(h, r2)):
                px[r * w + max(0, c1): r * w + min(w, c2)] = bytes([value]) * (min(w, c2) - max(0, c1))
    return w, h, bytes(px)


def write_package(root):
    """寫一份地圖套件到 root（root/maps/active.yaml、root/maps/<場域>/…）→ 場域資料夾的路徑。"""
    scen = os.path.join(root, "maps", SCENARIO)
    os.makedirs(scen, exist_ok=True)
    with open(os.path.join(root, "maps", "active.yaml"), "w", encoding="utf-8") as f:
        f.write(f'site_name: "{SITE_NAME}"\nmap:\n  name: "{MAP_NAME}"\n  dir: "/workspaces/amr_base/src/fih_rmf_maps/maps/{SCENARIO}"\n'
                f'map_library:\n  key: "{MAP_ID}"\n  version: {MAP_VERSION}\n  title: "{SITE_NAME}"\n  selected_at: "2026-12-01T09:00:00+08:00"\n'
                f'rmf:\n  map_package: "fih_rmf_maps"\n  map_scenario: "{SCENARIO}"\n  map_filename: "{MAP_NAME}.geojson"\n'
                f'  map_image_filename: "{MAP_NAME}.png"\n')
    with open(os.path.join(scen, f"{MAP_NAME}.geojson"), "w", encoding="utf-8") as f:
        json.dump(geojson(), f, ensure_ascii=False, indent=1)
    w, h, px = occupancy()
    with open(os.path.join(scen, f"{MAP_NAME}.pgm"), "wb") as f:
        f.write(b"P5\n%d %d\n255\n" % (w, h) + px)
    try:
        from PIL import Image
        Image.frombytes("L", (w, h), px).save(os.path.join(scen, f"{MAP_NAME}.png"))
    except ImportError:
        pass
    with open(os.path.join(scen, f"{MAP_NAME}.yaml"), "w", encoding="utf-8") as f:
        f.write(f"image: {MAP_NAME}.pgm\nmode: trinary\nresolution: {RES}\norigin: [0.0, 0.0, 0.0]\nnegate: 0\n"
                f"occupied_thresh: 0.65\nfree_thresh: 0.25\n")
    with open(os.path.join(scen, "map_info.yaml"), "w", encoding="utf-8") as f:
        f.write(f"maps:\n  {MAP_NAME}.geojson:\n    map_id: {MAP_ID}\n    name: {SITE_NAME}\n    version: {MAP_VERSION}\n")
    with open(os.path.join(scen, "robots.yaml"), "w", encoding="utf-8") as f:
        f.write("robots:\n" + "".join(f"  - id: {r}\n" for r in ROBOTS))
    return scen


def facts():
    """情境與檢查用：站（名稱 → id、種類）、路口與間格節點、交通管制區、禁行區、名冊。"""
    stations = {n["name"]: {"id": n["id"], "type": n["object_type"], "label": TYPE_LABELS[n["object_type"]], "can_wait": bool(n.get("can_wait"))}
                for n in NODES if n["name"]}
    return {"site": SITE_NAME, "scenario": SCENARIO, "map": MAP_NAME, "map_id": MAP_ID, "stations": stations,
            "junctions": [n["id"] for n in NODES if n["object_type"] == "INTERSECTION"],
            "waypoints": [n["id"] for n in NODES if n["object_type"] == "WAYPOINT"],
            "zones": {z["name"]: {"capacity": z["capacity"], "nodes": z["node_list"]} for z in ZONES if z["type"] == "traffic_zone"},
            "keepouts": [z["id"] for z in ZONES if z["type"] == "keepout"], "robots": list(ROBOTS)}


if __name__ == "__main__":
    print(write_package(sys.argv[1] if len(sys.argv) > 1 else "."))
