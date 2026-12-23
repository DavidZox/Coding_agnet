"""假的第二個系統（倉庫的訂單與推車）：名字、代碼、欄位、讀法、編號、路段的寫法都跟調度系統不一樣——程式照同一份通用的跑，系統的東西只在資料。
交辦與領域 session 的自我測試（evals/domain/selftest.py：流程卡、位置、狀態記憶、追蹤、提醒）與用說的設提醒的真模型評測
（evals/rmf_sim/remind_ask.py）共用。收單那一筆的 sku 寫的是訂單的名字（跟調度系統送出那一筆的 task 一樣：欄位照地圖連到貨品，寫的卻是名字）、
bins 寫要去哪幾個架位（計畫）。"""

FC_MAP = ("## 事件\n- 是什麼：系統的事件\n- 查法：看紀錄\n- 資料：事件\n- 關係：order → 訂單；sku → 貨品；bin → 架位\n\n"
          "## 訂單\n- 是什麼：一張訂單\n- 查法：看訂單\n- 資料：orders\n\n## 貨品\n- 是什麼：一樣貨品\n- 查法：看貨品\n- 資料：skus\n\n"
          "## 架位\n- 是什麼：放貨品的格子\n- 查法：看架位\n- 資料：bins\n")
FC_CARD = ("---\ntype: Flow\ntitle: 測試\n---\n\n# 寫法\n\n- 對象：不是這裡的（給人看的那一節不讀）\n\n"
           "## 訂單\n- 是什麼：一張訂單從收單到出貨，一樣貨品揀一次、裝一次\n- 對象：訂單\n- 重複：貨品\n- 一輪：架位\n"
           "- 一輪的意思：這張訂單要去的架位，不是車現在的位置\n- 名字：Y_IN 的 sku\n"
           "- 計畫：Y_IN 的 bins\n"
           "- 結束：Y_DROP 取消\n- 依據：（測試）\n\n| 步驟 | 等哪一筆 | 重複 | 意思 |\n|---|---|---|---|\n| 收單 | Y_IN | | 訂單建好了，還沒開始揀 |\n"
           "| 揀貨 | Y_PICK | ✓ | 貨拿下來了，還沒裝箱 |\n| 裝箱 | Y_PACK、Y_BOX | ✓ | 這一架位的貨裝好了 |\n| 出貨 | Y_OUT | | 整張訂單送出去了 |\n")


WMS_CFG = {"topology": {"get": "/v1/layout", "points": "spots", "edges": "aisles", "zones": "areas", "id": "code", "name": "title",
                        "x": "px", "y": "py", "ends": ["a", "b"], "ring": "outline", "kind": "area_type", "fields": "props",
                        "key": "name", "value": "val", "point": "Spot", "zone": "Area"},
           "state": {"get": "/v1/fleet", "robots": "carts", "robot": "cart", "seen": "", "online": "connected", "unlocated": "lost",
                     "nearest": "near_spot", "nearest_m": "near_m", "package": "order", "target": "goal", "occupancies": "holds",
                     "occupant": "cart", "occupied": "on", "resource": "what", "confirmed": "sure", "at_point": "spot",
                     "at_edge": "aisle", "areas": "zones", "area": "zone", "inside": "carts", "reserved": "hold_for", "age": "stale_s"},
           "moving": {"get": "/v1/motion", "robots": "carts", "robot": "cart", "under": "", "edge": "leg", "arrived": "done",
                      "steps": "path", "step": "spot", "step_point": "", "step_in": "due", "clock": "reported", "clock_unit": "s"},
           "spots": {"rows": "slots", "id": "slot", "here": "parked", "granted": "given", "queue": "waiting", "capacity": "room", "jobs": "jobs", "job": "no", "job_robot": "by",
                     "job_package": "order", "charging": "plugged"},
           "say": {"sep": "~", "point": ["role", "slots", "buffer"], "zone": ["limit", "gate", "rule"], "inside": ["ONEWAY"],
                   "near": {"NOGO": 2.0}, "package": "訂單"}}
WMS_WORDS = {"Spot:role": {"label": "用途", "type": "enum", "values": {"SHELF": "貨架", "DOCK": "月台（卸貨口）"}},
             "Spot:slots": {"label": "車位（台）", "type": "int"},
             "Spot:buffer": {"label": "等候位", "type": "id_list", "ref": "Spot"},
             "Area:area_type": {"label": "區域種類", "type": "enum", "values": {"ONEWAY": "單行區（新）", "NOGO": "禁區", "SLOW": "慢行區"}},
             "Area:limit": {"label": "最多（台）", "type": "int"},
             "Area:gate": {"label": "入口", "type": "id_list", "ref": "Spot"},
             "Area:rule": {"label": "順序", "type": "enum", "values": {"FIFO": "先到先進"}}}


def _spot(code, title, x, y, **props):
    return {"code": code, "title": title, "px": x, "py": y, "props": [{"name": k, "val": v} for k, v in props.items()]}


def _area(code, title, kind, ring, **props):
    return {"code": code, "title": title, "area_type": kind, "outline": ring, "props": [{"name": k, "val": v} for k, v in props.items()]}


_SQUARE = [[-1, -1], [6, -1], [6, 1], [-1, 1]]
WMS_TOPO = {"spots": [_spot("A-1", "A 排貨架", 0.0, 0.0, role="SHELF", slots=1, buffer=["W-1"]),
                      _spot("W-1", "等候位", 0.0, 2.0, role="COLD"),
                      _spot("X-1", "", 5.0, 0.0), _spot("D-1", "月台", 10.0, 0.0, role="DOCK", slots=2.0, buffer=[])],
            "aisles": [{"a": "A-1", "b": "X-1"}, {"a": "X-1", "b": "D-1"}, {"a": "A-1", "b": "W-1"}],
            "areas": [_area(7, "A 走道", "ONEWAY", _SQUARE, limit=1, gate=["X-1"], rule="FIFO"),
                      _area(8, "", "NOGO", [[-1, -3], [1, -3], [1, -1.5], [-1, -1.5]]),
                      _area(9, "冷凍庫", "NOGO", [[9, -1], [11, -1], [11, 1], [9, 1]]),
                      _area(10, "慢行", "SLOW", _SQUARE)]}


# 追蹤、提醒用的：地圖多一節〈車〉（紀錄的 cart 連過去），卡寫「- 提醒：揀貨、裝箱」
CART_MAP = FC_MAP.replace("bin → 架位", "bin → 架位；cart → 車") + "\n## 車\n- 是什麼：一台推車\n- 查法：看推車\n- 資料：carts\n"
REMIND_CARD = FC_CARD.replace("- 結束：Y_DROP 取消\n", "- 結束：Y_DROP 取消\n- 整個的說法：整張單、全部\n- 提醒：揀貨、裝箱\n")
