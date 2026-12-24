"""平面幾何（通用的零件）：點到線段、點在不在多邊形裡、點離多邊形多遠。

地圖技能（skills_system/scripts/site_map_cmd.py）與位置（agent_core/retrieval/places.py）共用，不各寫一份（規劃書 13.5）。
座標是同一個平面的公尺；多邊形是 [(x, y), …]，頭尾重複一點也可以。"""
import math


def closest(px, py, x1, y1, x2, y2):
    """點到線段：(距離, 投影的比例 0～1, 最近的點 x, y)。"""
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    qx, qy = x1 + t * dx, y1 + t * dy
    return math.hypot(px - qx, py - qy), t, qx, qy


def in_poly(x, y, ring):
    """點在不在多邊形裡（射線法）。"""
    inside = False
    for k in range(len(ring)):
        (x1, y1), (x2, y2) = ring[k], ring[(k + 1) % len(ring)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def to_ring(x, y, ring):
    """點到多邊形：(在不在裡面, 離最近的邊多遠, 最近的點 x, y)；在裡面時距離是到邊。"""
    d, _, qx, qy = min((closest(x, y, *ring[k], *ring[(k + 1) % len(ring)]) for k in range(len(ring))), key=lambda c: c[0])
    return in_poly(x, y, ring), d, qx, qy
