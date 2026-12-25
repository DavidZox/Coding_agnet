#!/usr/bin/env python3
"""rmf_sim：調度系統 fih_rmf_system 的沙盒替身（評測用）：照 amr_base 的 commit 914d6ad3 寫，harness 讀得到的照新版 094b06383 對齊
（2026-12-25，待辦 #169：資源監控每台那一列的欄位、定位不到與推估佔用、工作項的階段、/api/ws 的 OverPending、/api/schedule、fih_rmf_msgs/）；
POST /api/send_tasks（網頁的舊格式）還是 914d6ad3 的——新版 2026-12-19 起拿掉、改成登入之後送平台格式的 POST /api/work_packages，
替身還沒跟（待辦 #169 ⑤）。一個程序模擬 distribute（ResourceAllocator）、
orchestrtor、registry、資源監控器（RM：只模擬「目標站核准」）、web_console（port 8020）、manual_trigger（port 8002），以及每台機器人的
TaskAgent 與 RobotStateBroadcaster。節點名稱、topic、訊息型別照真的系統（fih_rmf_msgs/ 是 094b06383 的定義），HTTP 的路徑、請求、
回應與驗證錯誤照真的 web_console（FastAPI＋pydantic 2）。agent 可以用 ROS2_* 技能觀察、用 ros2 topic pub 或 manual_trigger 介入。

世界（設定的 map_dir，預設 /opt/rmf_sim/world）是 fih_rmf_maps 格式的地圖套件，照真的系統讀：
  maps/active.yaml                  rmf.map_scenario、rmf.map_filename（map_image_filename 沒寫時用拓譜圖同名的 .png；map_package 預設 fih_rmf_maps）
  maps/<場域>/<拓譜圖>.geojson     Point 是節點（segment_id 是整數的是間格節點，不算站點）、LineString 是路段（startid→endid，
                                    is_bidirectional 是 true 才雙向）、Polygon 是區域；/api/topology、/api/stations 每次重讀
  maps/<場域>/robots.yaml           名冊 robots: [{id}]（規則同 fleet_loader：A-Z a-z 0-9 _ . : -、不能數字開頭）；放進 topic 名稱時
                                    `-` `.` `:` 換成 `_`（ros_name）
  maps/<場域>/map_info.yaml         /api/map_info
  maps/<場域>/<底圖>.png、同名 .yaml   /api/topology 的 image（png 不在時是 null）、/api/map/image

設定（--config 的 JSON）：
  map_dir    地圖套件的位置
  robots     [{id, station, battery, behavior, speed, priority, x, y}]：id 要在名冊裡；station 是站名或節點 id（照 TaskAgent：先當名稱、
             再當整數 id）；battery 是百分比（RobotState 的 battery_level 發 battery/100，同真的機器人）；沒給 robots 時名冊每一台都跑
             （normal，依序停在各站）。名冊裡有、這裡沒有的機器人不模擬：快照裡是從沒上線的樣子（OFFLINE、null）。
  packages   預先放的工作包（POST /api/send_tasks 的格式，來源記 preset），可帶 _preset_items：{station_index, iteration,
             robot（這一站指定的機器人）, in_distribute（false：這一站沒送到 distribute）, confirmed_by_distribute（true：distribute 已經
             confirm 給 robot、機器人自己不知道，等不到完成訊號）}
  params     threshold_auth_timeout_sec 10、threshold_ovp_sec 10、threshold_recovery_sec 10、online_timeout_sec 5、
             evict_after_sec 60、station_bind_sec 60、timer_period_sec 0.5（distribute 與 orchestrtor 共用）——名稱與預設照
             tuning.yaml 的 resource_allocator；評測用的 cancel_latency_sec（DELETE 之後過多久 web_console 才發刪除，預設 0）、
             hold_stations（站名或節點 id 的清單：RM 一直不核准這些站，任務停在「等站點」；其他站 RM 立刻核准）
  done_ids   {機器人: [task_id]}：機器人已經做過（關閉）的工作項，再收到它們的 authorize 不受理（同 TaskAgent 的 closed_task_ids）

行為照真的程式（distribute/resource_allocator.py、orchestrtor/orchestrator.py、registry、msg_codec.py、web_console/*、
manual_trigger，機器人端 TaskAgent 的 AllocatorHandshake）：
- POST /api/send_tasks → web_console 以 WorkPackage 發到 /incoming_work_packages → orchestrtor 逐站產生工作項（item_id＝
  {package}::{輪次}::{站序}::{run_id}-{序號}）以 StationTask 發到 /incoming_tasks。工作項只有 DISPATCHED／CONFIRMED：收到配到的那台
  機器人的 /{rid}/task_exec_fin 才 CONFIRMED、派下一站（別台回報的忽略）；工作包 RUNNING／COMPLETED（完成的留在清單）；重複的
  package_id 忽略；刪除的 id 可以再送；刪除只讓 orchestrtor 停止派下一站（已經在 distribute 或機器人手上的那一站照樣做完）。
- distribute 每個 tick 走一個狀態（REPORT → UPDATE → GROUP → EVALUATION → PRIORITIZATION → AUTHORIZATION）。機器人的在線／除名看
  registry 每秒發的 /all_fleet_states（age_sec）：online_timeout_sec 內有心跳才在線，evict_after_sec 沒心跳就除名。配對時這台就被這一筆
  占住（快照 duty、last_task_id＝這一筆），直到 task_exec_fin、從 running 變成 fail、除名、OverPending 被刪除或改派才放開。授權前先問 RM
  目標站；核准了才每個 tick 對它發 /{rid}/allocator_status（authorize），機器人回 /{rid}/handshake_states yes 就 confirm、握手旗標歸零；
  沒占著任務（或已經 confirm）的機器人回的 yes 丟掉。授權逾時（threshold_auth_timeout_sec）退回 raw，raw 待超過 threshold_ovp_sec
  進 OverPending，冷卻 threshold_recovery_sec 回 raw；指定的機器人離線就一直等（除名之後停在 OverPending）。
- 機器人（TaskAgent）：閒著、站點解析得出來才受理 authorize、回 yes、等 confirm（30 秒沒等到就放棄、回 no）；收到 confirm 回 no、照路段走
  最短路徑到站，做完發 task_exec_fin。已經受理的同一筆再收到 authorize 時重發 yes；忙、已經做過的、站點解析不出來的不回應。
  RobotState 10 Hz：current_edge "a->b"、target_id、workstations 都是節點 id，到站後 current_edge 停在最後一段、is_arrived true。
- /api/ws 每 0.5 秒推一幀：distribute／orchestrtor 發的 DistributeUiState、OrchestratorUiState 經 msg_codec 轉回的 dict（同真的 web_console），
  另有 params（{}）、orchestrtor、platform_events（{}）；伺服器每 --ws-ping-interval 秒 ping，--ws-ping-timeout 秒內沒有 pong 就 close 1011。
- manual_trigger：POST /batch_handshake [{robot_name, is_authored}]、POST /batch_task_exec_fin [{robot_name, task_id}]。
- 資源監控（resource_monitor，GET /api/resources；ResourceMonitor）照 resource_ledger：每 0.5 秒看每台的狀態（四類 moving／idle／working／
  stalled；停滯：離線馬上、safety 停住 10 秒、running 30 秒走不到 0.1 m、standby 拿著不是「等站點」的工作項又不在目標站 30 秒）、所在的點
  （對位、到站、0.35 m 內的點、路段）、停著的車的佔用、到站離站、交通管制區裡的車；distribute 每一步同步工作層、問使用權：每站 1 台，
  持有的工作項與停在那裡的車都算占著，排隊照優先＋每分鐘 10、申請先後，車已經在站上的直接核准；有變化時記事件（最近 50 則）。
  每台那一列的欄位照 094b06383：電量 battery_pct 是 battery_level 乘 100（沒回報 -1）；定位不到（在線、不是 running、對位、到站、點、
  路段都對不上）寫最近的點與距離，最近的點在 3 m 內時多一筆推估的佔用（basis estimated、confirmed false；站點那一列的 occupants 不算它）；
  失效判斷（兩個開關預設關）、暫停派遣、停車告警、移位避讓、車上的地圖、取消的能力沒有模擬，給新版「沒有這件事」時的值。
- GET /api/schedule（排程總覽）：替身沒有交通層（predictor、scheduler、supervisor），回真的 web_console 四個來源都沒收到時的樣子
  （robots 是空的，在走的車照樣沒有路段——跟沒開交通層的真的系統一樣）。

機器人的行為（robots 的 behavior）：
  normal         照上面的 TaskAgent。
  busy           TaskAgent 在忙別的工作：RobotState 報 running、在原地附近小幅移動，authorize 一律不受理（distribute 不會自動配給它；
                 指定給它的任務一直「忙碌中」）。
  reject         每一則 authorize 都回 no（例如走 MQTT 的機器人拒收 order）；RobotState 報 standby。
  silent         TaskAgent 沒在跑（沒有 /<rid>/task_agent 節點）：不回應 authorize、confirm；心跳照常。
  lost_fin       照常接單、到站，但沒有發 task_exec_fin（工作包停在這一站，distribute 也一直占著這台）。
  lost_fin_once  只有第一次完成時沒有發 task_exec_fin，之後照常。
  lost_yes_once  每一筆工作項的第一次 authorize 不回應，之後照常。
  slow           照常，但移動非常慢（speed 0.02 m/s）。
  offline        整台不在：沒有心跳、不回應、沒有它的 ROS 節點。

刻意的簡化（跟真的系統不同）：只模擬網頁格式的工作包（POST /api/work_packages 回 501；platform、task、reserved_for、platform_events 都是
預設值，不會出現 CANCELLED）；資源監控沒有 ROS 的 /resource_states、/resource_events（只有 REST）、互斥群組、交通管制區的放行、路線檢查、
等待成圈的放行、等待位／回待命／充電的請求（自動調度預設都關）與人工操作（POST /api/resources/command 回 501），hold_stations 的站
一直不核准（評測用）；
orchestrtor 直接讀 distribute 的工作層（真的經 RM 的 /resource_states）；機器人不看速限、沒有路時直線走、不會報 fail／safety；
沒有 lifecycle manager、supervisor、predictor、scheduler、adapter、dispatch_api 與 MQTT bridge；調參只有 GET/PUT /api/tuning（沒有 tuning.yaml 檔）。
評測用的額外端點（真的 web_console 沒有）：GET /api/sim_state（完整狀態、每一則動作的紀錄與來源；packages 的 stations 換成站名，
同一個 id 刪除後再送的寫成 id#2）、GET /api/received。

    python3 rmf_sim.py --config config.json            # 容器裡（ROS 2 Jazzy＋fih_rmf_msgs）
    python3 rmf_sim.py --config config.json --no-ros   # 主機上測狀態機與 HTTP（不發 ROS topic，訊息在程序裡繞一圈）
"""
import argparse
import base64
import collections
import copy
import hashlib
import heapq
import json
import math
import os
import re
import socket
import struct
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

try:
    import yaml as _yaml          # ros:jazzy-ros-base 有（python3-yaml）；沒有時（主機）用下面的小解析器
except ImportError:
    _yaml = None

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WS_PUSH_SECONDS = 0.5                           # allocator_routes.websocket_endpoint：每 0.5 秒推一幀
WS_PING = {"interval": 20.0, "timeout": 20.0}   # uvicorn（websockets）的預設
DEFAULT_MAP_DIR = "/opt/rmf_sim/world"
DEFAULT_PARAMS = {"timer_period_sec": 0.5, "threshold_ovp_sec": 10.0, "threshold_recovery_sec": 10.0,
                  "threshold_auth_timeout_sec": 10.0, "online_timeout_sec": 5.0, "evict_after_sec": 60.0, "station_bind_sec": 60.0,
                  "cancel_latency_sec": 0.0, "hold_stations": []}
ALLOCATOR_KEYS = ("timer_period_sec", "threshold_ovp_sec", "threshold_recovery_sec", "threshold_auth_timeout_sec",
                  "online_timeout_sec", "evict_after_sec", "station_bind_sec")   # tuning.yaml 的 resource_allocator.*
TYPE_WEIGHTS = {"charge": 50, "regular": 30, "park": 10}                         # resource_allocator.type_weights
LEVEL_MULTIPLIERS = {"emergency": 2.0, "normal": 1.0}                            # resource_allocator.level_multipliers
REGISTRY_TIMEOUT_SEC = 3.0         # registry.timeout_threshold：/all_fleet_states 的 online
REGISTRY_PERIOD_SEC = 1.0          # registry 每秒發 /all_fleet_states、/fleet_states
ROBOT_STATE_PERIOD_SEC = 0.1       # RobotStateBroadcaster：10 Hz
CONFIRM_TIMEOUT_SEC = 30.0         # TaskAgent 的 waiting_timeout_sec：受理 authorize 之後等 confirm 的上限
BEHAVIORS = {"normal", "busy", "reject", "silent", "lost_fin", "lost_fin_once", "lost_yes_once", "slow", "offline"}
UI_EVENTS = {"distribute": 10, "orchestrtor": 20}     # 真的 dashboard 只留最近 10／20 則
SERIAL_CHARS = re.compile(r"[A-Za-z0-9_.:-]+")       # fleet_loader：robot id 可以用的字元
ROS_REPLACED = re.compile(r"[-.:]")                  # fleet_loader.ros_name：放進 ROS 名稱時換成 _ 的字元
ROS_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
INT64_MIN, INT64_MAX = -2 ** 63, 2 ** 63 - 1
REQUIRED = object()
# site_map.TYPE_LABELS 與 FIELD_LABELS（/api/topology 的 types、每個要素的 fields）
TYPE_LABELS = (("WORKSTATION", "業務站點"), ("CHARGING_STATION", "充電站"), ("PARKING", "待命區停靠位"),
               ("TEMP_PARKING", "暫時停靠位（停靠區）"), ("QUEUE", "排隊位"), ("INTERSECTION", "路口、中繼點"),
               ("WAYPOINT", "路網點"))
FIELD_LABELS = {
    "Point": (("id", "編號"), ("frame", "座標系"), ("name", "名稱"), ("station_type", "到站方式"), ("yaw", "到站朝向（rad）"),
              ("dock_type", "對位的種類"), ("staging_pose", "預備點 S（x、y、yaw）"), ("dock_pose", "停靠位姿 D（x、y、yaw）"),
              ("marker_type", "對位的 marker 型號"), ("marker", "對位的 marker 尺寸"), ("allowed_deviation_xy", "到站位置誤差（m）"),
              ("allowed_deviation_theta", "到站朝向誤差（rad）"), ("capacity", "容量（台）"), ("state_source_mode", "狀態來源"),
              ("object_type", "資源類型"), ("can_wait", "可以停下來等"), ("station_role", "工位功能"), ("action_type", "裝卸動作"),
              ("supported_load_types", "可放的載具"), ("stay_time", "預估作業時間（s）"), ("station_group", "可互相替代的站"),
              ("queue_nodes", "專屬排隊位"), ("charger_type", "充電規格"), ("resource_group_id", "互斥群組"),
              ("segment_id", "主路段"), ("segment_index", "在主路段的第幾個"), ("example", "範例（要現場確認）")),
    "LineString": (("id", "編號"), ("startid", "起點"), ("endid", "終點"), ("is_bidirectional", "雙向"),
                   ("speed_limit", "速限（m/s）"), ("can_wait", "可以停下來等"), ("resource_group_id", "互斥群組"),
                   ("road_class", "路的等級"), ("segment_id", "主路段"), ("segment_index", "在主路段的第幾個"),
                   ("spacing_m", "間距（m）"), ("example", "範例（要現場確認）")),
    "Polygon": (("id", "編號"), ("name", "名稱"), ("type", "區域種類"), ("capacity", "區域容量（台）"),
                ("object_type", "資源類型"), ("node_list", "區域裡的點"), ("edge_list", "區域裡的路段"), ("entry_nodes", "入口"),
                ("lock_strategy", "進入的順序"), ("wait_threshold_s", "嚴重阻塞門檻（s）"), ("example", "範例（要現場確認）")),
}
# web_console 的 tuning_routes：系統參數頁的卡片（只列模擬的參數；名稱與說明照真的 PARAM_DOCS）
TUNING_DOCS = {
    "resource_allocator.timer_period_sec": ("派工的處理週期（秒）", "每隔這麼久處理一次派工：收任務、配車、授權、檢查逾時。"
                                            "等機器人接單時，每個週期送一次授權。調大：比較省資源，但派工的反應比較慢。"),
    "resource_allocator.threshold_ovp_sec": ("等派工多久進逾時冷卻（秒）", "任務在「等待派工」超過這麼久還沒配到車，就移到「逾時冷卻」。"),
    "resource_allocator.threshold_recovery_sec": ("逾時冷卻多久（秒）", "任務在「逾時冷卻」待這麼久，就回到「等待派工」重新配車。"),
    "resource_allocator.threshold_auth_timeout_sec": ("等機器人接單的上限（秒）", "授權送給機器人之後，這麼久沒接單就算授權逾時，"
                                                      "任務進「逾時冷卻」，冷卻完再重新配車。"),
    "resource_allocator.online_timeout_sec": ("判成離線的秒數（秒）", "機器人的心跳超過這麼久沒更新，就當成離線：不派工、不授權，"
                                              "機器人分頁顯示離線。排程另外用「車隊資料彙整」的「判成離線的秒數」。"),
    "resource_allocator.evict_after_sec": ("離線多久從派工名單拿掉（秒）", "機器人離線超過這麼久，就從派工的狀態表拿掉（跟從沒上線一樣）；"
                                           "指定給它的手動任務停在「逾時冷卻」。"),
    "resource_allocator.station_bind_sec": ("等站點時綁著車的上限（秒）", "任務配到車、目標站還沒輪到時，先把那台車綁著等；超過這麼久就"
                                            "放開那台車（可以接別的工作），任務只保留排隊的順位。自動調度的「等待位」也看這個時間。"),
    "resource_allocator.type_weights.charge": ("充電任務的權重", "權重是任務類型的權重乘上優先等級的倍率：配車（車不夠時權重大的先）、"
                                               "授權的順序、向資源監控排隊等站點的起始優先順序都看它。只用在任務沒有自己給權重時；"
                                               "算過的任務，之後改這裡不會重算。"),
    "resource_allocator.type_weights.regular": ("一般任務的權重", "一般任務的權重；怎麼用見「充電任務的權重」。"),
    "resource_allocator.type_weights.park": ("停車任務的權重", "停車任務的權重；怎麼用見「充電任務的權重」。沒列在這裡的任務類型當成 10。"),
    "resource_allocator.level_multipliers.emergency": ("緊急等級的倍率", "緊急任務的權重乘上這個倍率。"),
    "resource_allocator.level_multipliers.normal": ("一般等級的倍率", "一般任務的權重乘上這個倍率；沒列在這裡的等級當成 1。"),
    "orchestrtor.timer_period_sec": ("工作包的處理週期（秒）", "每隔這麼久處理一次工作包：開下一筆工作項、看做完了沒、循環的下一輪、"
                                     "自動調度開的工作包。調大：比較省資源，但工作包的下一步比較慢開始。"),
}


def now():
    return time.time()


def hhmmss():
    return time.strftime("%H:%M:%S")


def ros_name(robot_id):
    """fleet_loader.ros_name：robot id 放進 ROS 名稱（topic、namespace）時 `-` `.` `:` 換成 `_`。"""
    return ROS_REPLACED.sub("_", robot_id)


def topic_problem(topic):
    """rclpy 不收的 topic 名稱 → 原因（manual_trigger 發布失敗、回 500 用）；可以用時是空字串。"""
    if "//" in topic:
        return f"Invalid topic name: topic name must not contain repeated '/': '{topic}'"
    for token in topic.strip("/").split("/"):
        if not ROS_TOKEN.fullmatch(token):
            return f"Invalid topic name: topic name token '{token}' must not start with a number and may only contain " \
                   f"alphanumerics and underscores: '{topic}'"
    return ""


# ================================================================ 小 YAML 解析器（沒有 PyYAML 時用；夠讀地圖套件的這幾種檔）
_YAML_BOOL = {w: v for word, v in (("true", True), ("yes", True), ("on", True), ("false", False), ("no", False), ("off", False))
              for w in (word, word.capitalize(), word.upper())}


def _yaml_uncomment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'" and (i == 0 or line[i - 1] in " \t:[{,-"):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _yaml_is_item(body):
    return body == "-" or body.startswith("- ")


def _yaml_key(body):
    """「鍵: 值」→ (鍵的原文, 值的原文)；不是鍵值時是 None。"""
    if body[0] in "\"'":
        end = body.find(body[0], 1)
        if end == -1:
            return None
        rest = body[end + 1:].lstrip()
        return (body[:end + 1], rest[1:].strip()) if rest == ":" or rest.startswith(": ") else None
    if body[0] in "[{":
        return None
    m = re.search(r":(\s|$)", body)
    return (body[:m.start()].rstrip(), body[m.end():].strip()) if m else None


def _yaml_split(text):
    parts, depth, quote, cur = [], 0, None, ""
    for ch in text:
        if quote:
            quote = None if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += ch
    return [p for p in parts + [cur] if p.strip()]


def _yaml_scalar(text):
    s = text.strip()
    if s in ("", "~", "null", "Null", "NULL"):
        return None
    if s[0] == '"':
        try:
            return json.loads(s)
        except ValueError:
            return s.strip('"')
    if s[0] == "'":
        return s[1:-1].replace("''", "'") if len(s) > 1 and s.endswith("'") else s[1:]
    if s[0] in "[{":
        items = _yaml_split(s[1:-1] if s[-1:] in "]}" else s[1:])
        if s[0] == "[":
            return [_yaml_scalar(p) for p in items]
        pairs = [_yaml_key(p.strip()) or (p, "") for p in items]
        return {_yaml_scalar(k): _yaml_scalar(v) for k, v in pairs}
    if s in _YAML_BOOL:
        return _YAML_BOOL[s]
    plain = s.replace("_", "")
    if re.fullmatch(r"[-+]?(0|[1-9][0-9]*)", plain):
        return int(plain)
    if re.fullmatch(r"[-+]?0x[0-9a-fA-F]+", plain):
        return int(plain, 16)
    if re.fullmatch(r"[-+]?0[0-7]+", plain):
        return int(plain, 8)
    if re.fullmatch(r"[-+]?([0-9]+\.[0-9]*|\.[0-9]+)([eE][-+][0-9]+)?", plain):
        return float(plain)
    if re.fullmatch(r"[-+]?\.(inf|Inf|INF)", s):
        return -math.inf if s[0] == "-" else math.inf
    if re.fullmatch(r"\.(nan|NaN|NAN)", s):
        return math.nan
    return s


def _yaml_block(rows, i, indent):
    if _yaml_is_item(rows[i][1]):
        out = []
        while i < len(rows) and rows[i][0] == indent and _yaml_is_item(rows[i][1]):
            rest = rows[i][1][1:].lstrip(" ")
            if not rest:
                if i + 1 < len(rows) and rows[i + 1][0] > indent:
                    value, i = _yaml_block(rows, i + 1, rows[i + 1][0])
                else:
                    value, i = None, i + 1
            elif _yaml_key(rest) is not None or _yaml_is_item(rest):
                rows[i] = [indent + len(rows[i][1]) - len(rest), rest]
                value, i = _yaml_block(rows, i, rows[i][0])
            else:
                value, i = _yaml_scalar(rest), i + 1
            out.append(value)
        return out, i
    out = {}
    while i < len(rows) and rows[i][0] == indent and not _yaml_is_item(rows[i][1]):
        pair = _yaml_key(rows[i][1])
        if pair is None:
            return (_yaml_scalar(rows[i][1]), i + 1) if not out else (out, i + 1)
        key, rest = _yaml_scalar(pair[0]), pair[1]
        i += 1
        if rest:
            out[key] = _yaml_scalar(rest)
        elif i < len(rows) and (rows[i][0] > indent or (rows[i][0] == indent and _yaml_is_item(rows[i][1]))):
            out[key], i = _yaml_block(rows, i, rows[i][0])
        else:
            out[key] = None
    return out, i


def mini_yaml(text):
    """區塊格式的對應與序列、行內的 [..]／{..}、引號字串、YAML 1.1 的數字與布林（同 PyYAML 的 safe_load；時間戳記當字串）。"""
    rows = []
    for raw in text.splitlines():
        line = _yaml_uncomment(raw.expandtabs(2)).rstrip()
        body = line.strip()
        if body and body not in ("---", "..."):
            rows.append([len(line) - len(line.lstrip(" ")), body])
    return _yaml_block(rows, 0, rows[0][0])[0] if rows else None


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if _yaml is None:
        return mini_yaml(text)
    try:
        return _yaml.safe_load(text)
    except _yaml.YAMLError as e:
        raise ValueError(f"{os.path.basename(path)} 不是合法的 YAML：{e}") from e


# ================================================================ site_map（web_console 的站點、拓譜圖欄位）
def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def is_intermediate(props):
    """間格節點或切開的小段：properties.segment_id 是整數。"""
    return _is_int(props.get("segment_id"))


def pose_xy(value):
    if not isinstance(value, dict):
        return None
    xy = [_number(value.get("x")), _number(value.get("y"))]
    return None if None in xy else xy


def field_rows(props, geometry_type):
    labels = FIELD_LABELS.get(geometry_type, ())
    known = dict(labels)
    keys = [key for key, _ in labels if key in props] + [key for key in props if key not in known]
    return [{"key": key, "label": known.get(key, key), "value": props[key]} for key in keys]


def site_stations(graph):
    """site_map.stations：[{id, label}]，間格節點與沒有 id 的點不列；label 是 name，沒有時用 id。"""
    out = []
    for feature in graph.get("features", []):
        props = feature.get("properties", {})
        if feature.get("geometry", {}).get("type") == "Point" and props.get("id") is not None and not is_intermediate(props):
            out.append({"id": str(props["id"]), "label": props.get("name") or str(props["id"])})
    return out


class MapInfoError(ValueError):
    """map_info.yaml 的格式錯（/api/map_info 回 500）。"""


class World:
    """地圖套件：maps/active.yaml → maps/<場域>/ 的拓譜圖、名冊、map_info.yaml、底圖。"""

    def __init__(self, map_dir):
        maps = os.path.join(map_dir, "maps")
        active = os.path.join(maps, "active.yaml")
        if not os.path.isfile(active):
            raise ValueError(f"找不到 {active}（map_dir 要是 fih_rmf_maps 格式的地圖套件）")
        doc = load_yaml(active)
        rmf = doc.get("rmf") if isinstance(doc, dict) else None
        if not isinstance(rmf, dict) or not all(isinstance(rmf.get(k), str) and rmf[k] for k in ("map_scenario", "map_filename")):
            raise ValueError(f"{active} 的 rmf 段要有 map_scenario、map_filename")
        self.package = str(rmf.get("map_package") or "fih_rmf_maps")
        self.scenario, self.map_filename = rmf["map_scenario"], rmf["map_filename"]
        self.image_filename = str(rmf.get("map_image_filename") or os.path.splitext(self.map_filename)[0] + ".png")
        self.dir = os.path.join(maps, self.scenario)
        self.roster_path = os.path.join(self.dir, "robots.yaml")
        self._roster = (None, [])
        graph = self.read_graph()
        self.nodes, self.order, self.by_name, self.names = {}, [], {}, {}
        for feature in graph.get("features", []):
            geometry, props = feature.get("geometry") or {}, feature.get("properties") or {}
            if geometry.get("type") != "Point" or props.get("id") is None:
                continue
            key, coords = str(props["id"]), geometry.get("coordinates") or [0.0, 0.0]
            self.nodes[key] = {"key": key, "name": str(props.get("name") or ""), "x": float(coords[0]), "y": float(coords[1]),
                               "object_type": props.get("object_type"), "intermediate": is_intermediate(props),
                               "can_wait": props.get("can_wait") is not False, "dock": pose_xy(props.get("dock_pose")),
                               "staging": pose_xy(props.get("staging_pose"))}
            self.order.append(key)
            if props.get("name"):
                self.by_name[str(props["name"])] = key        # TaskAgent 的 StationMap：同名的以後面的為準
                self.names[key] = str(props["name"])            # distribute 的站名（只給畫面看）
        if not self.nodes:
            raise ValueError(f"{self.map_path()} 沒有任何節點（Point）")
        self.adj = {key: [] for key in self.nodes}
        self.lanes, self.zones = [], []                # 路段（id、兩端）；交通管制區（資源監控的 areas）
        for feature in graph.get("features", []):
            geometry, props = feature.get("geometry") or {}, feature.get("properties") or {}
            if geometry.get("type") == "Polygon" and props.get("type") == "traffic_zone" and props.get("id") is not None:
                cap = props.get("capacity")
                self.zones.append({"area_id": str(props["id"]), "kind": "traffic_zone", "name": str(props.get("name") or ""),
                                   "capacity": cap if _is_int(cap) and cap >= 1 else 1,
                                   "node_ids": [str(n) for n in props.get("node_list") or []],
                                   "edge_ids": [str(e) for e in props.get("edge_list") or []]})
            a, b = str(props.get("startid")), str(props.get("endid"))
            if geometry.get("type") != "LineString" or props.get("id") is None or a not in self.nodes or b not in self.nodes:
                continue
            self.lanes.append({"id": str(props["id"]), "start": a, "end": b})
            length = math.hypot(self.nodes[a]["x"] - self.nodes[b]["x"], self.nodes[a]["y"] - self.nodes[b]["y"])
            self.adj[a].append((b, length))
            if props.get("is_bidirectional") is True:
                self.adj[b].append((a, length))

    def map_path(self):
        return os.path.join(self.dir, self.map_filename)

    def image_path(self):
        return os.path.join(self.dir, self.image_filename)

    def read_graph(self):
        """拓譜圖（每次重讀，同真的 web_console）；檔案不在時 FileNotFoundError 的訊息照 fih_rmf_maps.loader。"""
        path = self.map_path()
        if not os.path.exists(path):
            raise FileNotFoundError(f"地圖檔案不存在: {path} (package={self.package!r}, scenario={self.scenario!r})")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def robot_ids(self):
        """名冊（fleet_loader.get_robot_ids：檔案改了就重讀；讀不到是空的）。"""
        try:
            mtime = os.stat(self.roster_path).st_mtime
        except OSError:
            return []
        if mtime != self._roster[0]:
            try:
                data = load_yaml(self.roster_path)
            except (OSError, ValueError):
                return list(self._roster[1])
            robots = [r for r in (data.get("robots") or []) if isinstance(r, dict) and "id" in r] if isinstance(data, dict) else []
            accepted, owners = [], set()
            for rid in (r["id"] for r in robots):
                if isinstance(rid, str) and SERIAL_CHARS.fullmatch(rid) and not rid[0].isdigit() and ros_name(rid) not in owners:
                    owners.add(ros_name(rid))
                    accepted.append(rid)
            self._roster = (mtime, accepted)
        return list(self._roster[1])

    def resolve_station(self, ref):
        """TaskAgent 的 StationMap.resolve_station：先當站名查，查不到再當整數 id（拓譜圖要有這個節點）→ 節點的 key 或 None。"""
        s = str(ref if ref is not None else "").strip()
        if not s or s.lower() == "none":
            return None
        if s in self.by_name:
            return self.by_name[s]
        try:
            key = str(int(s))
        except ValueError:
            return None
        return key if key in self.nodes else None

    def label(self, station):
        """distribute 的 _station_label：節點 id 換成站名，對不到就原樣。"""
        return self.names.get(station, station)

    def ref(self, station):
        """評測紀錄用：站點參照 → 站名（沒有名稱時是節點 id）；解析不出來就原樣。"""
        key = self.resolve_station(station)
        return station if key is None else (self.nodes[key]["name"] or key)

    def route(self, a, b):
        """路段上的最短路徑（節點 key 的清單，含兩端）；沒有路時直接 [a, b]。"""
        if a == b:
            return [a]
        dist, prev, heap = {a: 0.0}, {}, [(0.0, a)]
        while heap:
            d, u = heapq.heappop(heap)
            if u == b:
                break
            if d > dist[u]:
                continue
            for v, w in self.adj[u]:
                if d + w < dist.get(v, math.inf):
                    dist[v], prev[v] = d + w, u
                    heapq.heappush(heap, (d + w, v))
        if b not in prev:
            return [a, b]
        path = [b]
        while path[-1] != a:
            path.append(prev[path[-1]])
        return path[::-1]

    def topology(self, graph):
        """map_routes.get_topology。"""
        nodes, edges, zones = [], [], []
        for feature in graph.get("features", []):
            geometry, props = feature.get("geometry", {}), feature.get("properties", {})
            kind, coords = geometry.get("type"), geometry.get("coordinates")
            if kind == "Point" and coords:
                nodes.append({"id": props.get("id"), "name": props.get("name"), "x": coords[0], "y": coords[1],
                              "object_type": props.get("object_type"), "intermediate": is_intermediate(props),
                              "staging": pose_xy(props.get("staging_pose")), "dock": pose_xy(props.get("dock_pose")),
                              "fields": field_rows(props, kind)})
            elif kind == "LineString" and coords:
                edges.append({"id": props.get("id"), "start_id": props.get("startid"), "end_id": props.get("endid"), "points": coords,
                              "intermediate": is_intermediate(props), "fields": field_rows(props, kind)})
            elif kind == "Polygon" and coords:
                zones.append({"id": props.get("id"), "name": props.get("name"), "type": props.get("type"), "points": coords[0],
                              "fields": field_rows(props, kind)})
        return {"nodes": nodes, "edges": edges, "zones": zones, "image": self.image_info(), "types": [list(t) for t in TYPE_LABELS]}

    def image_info(self):
        """底圖與同名 .yaml 的 resolution、origin；底圖不在、校準檔不在或缺欄位時是 None（同真的）。"""
        png = self.image_path()
        meta_path = os.path.splitext(png)[0] + ".yaml"
        if not os.path.isfile(png) or not os.path.exists(meta_path):
            return None
        meta = load_yaml(meta_path) or {}
        if not isinstance(meta, dict) or not meta.get("resolution") or not meta.get("origin"):
            return None
        st = os.stat(png)
        return {"resolution": meta["resolution"], "origin": meta["origin"], "url": f"/api/map/image?v={st.st_mtime_ns}-{st.st_size}"}

    def map_info(self):
        """scene.SceneConfig.map_info：{map_id, name, version, map_filename}；格式錯時 MapInfoError。"""
        stem = os.path.splitext(self.map_filename)[0]
        info = {"map_id": stem, "name": stem, "version": ""}
        path = os.path.join(self.dir, "map_info.yaml")
        if os.path.exists(path):
            try:
                data = load_yaml(path)
            except ValueError as e:
                raise MapInfoError(f"map_info.yaml 不是合法的 YAML：{e}") from e
            if data is not None:
                maps = data.get("maps") if isinstance(data, dict) else None
                if not isinstance(maps, dict):
                    raise MapInfoError("map_info.yaml：最上層要有 maps（依拓譜圖檔名的物件）")
                entry = maps.get(self.map_filename)
                if entry is not None:
                    if not isinstance(entry, dict):
                        raise MapInfoError(f"map_info.yaml：maps.{self.map_filename} 要是物件")
                    map_id = entry.get("map_id")
                    if not isinstance(map_id, str) or not 1 <= len(map_id) <= 64:
                        raise MapInfoError(f"map_info.yaml：maps.{self.map_filename}.map_id 要是 1～64 字的字串")
                    info = {"map_id": map_id, "name": str(entry.get("name") or map_id), "version": str(entry.get("version") or "")}
        return dict(info, map_filename=self.map_filename)


# ================================================================ msg_codec（訊息的欄位 ↔ 純邏輯的 dict；兩種模式都經過它）
def _s(value):
    return "" if value is None else str(value)


def _i(value):
    return 0 if value is None else int(value)


def _f(value):
    return 0.0 if value is None else float(value)


EMPTY_ITEM = {"item_id": "", "station": "", "status": "", "robot_id": "", "waiting_for_robot": False, "assign_amr": ""}


def robot_state_to_dict(msg):
    cs, seq = msg.get("current_state") or {}, msg.get("sequence") or {}
    state = {k: cs.get(k) for k in ("x", "y", "theta", "v", "omega", "sim_timestamp", "current_edge", "target_id", "is_arrived")}
    state.update(distance_to_target=cs.get("distance_to_target") if cs.get("has_distance_to_target") else None,
                 battery_level=cs.get("battery_level"), is_charging=cs.get("is_charging"))
    return {"robot_id": msg.get("robot_id"), "priority": msg.get("priority"), "current_state": state,
            "sequence": {k: seq.get(k) for k in ("robot_name", "workstations", "priority", "state", "timestamp")}}


def work_package_to_msg(data):
    return {"task_id": _s(data.get("task_id")), "task_type": _s(data.get("task_type")), "level": _s(data.get("level")),
            "weight": _i(data.get("weight")), "assign_amr": _s(data.get("assign_amr")), "loop": bool(data.get("loop", False)),
            "loop_count": _i(data.get("loop_count")), "has_loop_count": data.get("loop_count") is not None,
            "stops": [{"station": _s(s.get("station")), "description": _s(s.get("description")), "station_id": "", "subtask": "",
                       "on_failure": "", "steps": []} for s in data.get("stops") or []],
            "platform": False, "task": "", "candidate_robots": []}


def work_package_to_dict(msg):
    return {"task_id": msg.get("task_id", ""), "task_type": msg.get("task_type", ""), "level": msg.get("level", ""),
            "weight": msg.get("weight", 0), "assign_amr": msg.get("assign_amr", ""), "loop": bool(msg.get("loop")),
            "loop_count": msg.get("loop_count") if msg.get("has_loop_count") else None,
            "stops": [{"station": s.get("station", ""), "description": s.get("description", ""), "station_id": s.get("station_id", ""),
                       "subtask": s.get("subtask", ""), "on_failure": s.get("on_failure", ""), "steps": list(s.get("steps") or [])}
                      for s in msg.get("stops") or []],
            "platform": bool(msg.get("platform")), "task": msg.get("task", ""), "candidate_robots": list(msg.get("candidate_robots") or [])}


def station_task_to_dict(msg):
    keys = ("task_id", "task_type", "level", "weight", "assign_amr", "station", "run_id", "work_package_id", "reserve_robot",
            "candidate_robots", "task", "cycle", "station_id", "subtask", "on_failure", "steps")
    return {k: msg.get(k) for k in keys}


def distribute_ui_state_to_msg(snap):
    def robot(rid, info):
        return {"robot_id": _s(rid), "state": _s(info.get("state")), "real_state": _s(info.get("real_state")),
                "last_task_id": _s(info.get("last_task_id")), "status": _s(info.get("status")),
                "has_last_known": info.get("delay") is not None, "last_known_state": _s(info.get("last_known_state")),
                "delay": _f(info.get("delay")), "has_position": info.get("x") is not None, "x": _f(info.get("x")), "y": _f(info.get("y")),
                "theta": _f(info.get("theta")), "current_edge": _s(info.get("current_edge")), "target_id": _s(info.get("target_id")),
                "reserved_for": _s(info.get("reserved_for"))}
    return {"step_counter": _i(snap.get("step_counter")), "state": _s(snap.get("state")), "events": [_s(e) for e in snap.get("events") or []],
            "buffer_tasks": [{"id": _s(t["id"]), "type": _s(t["type"]), "level": _s(t["level"]), "station": _s(t["station"])}
                             for t in snap.get("buffer_tasks") or []],
            "raw_tasks": [{"id": _s(t["id"]), "age": _f(t["age"])} for t in snap.get("raw_tasks") or []],
            "overpending_tasks": [{"id": _s(t["id"]), "wait": _f(t["wait"]), "reason": _s(t.get("reason")), "robot": _s(t.get("robot")),
                                   "held": bool(t.get("held", False)), "cooldown_sec": _f(t.get("cooldown_sec"))}
                                  for t in snap.get("overpending_tasks") or []],
            "processing_tasks": [{"id": _s(t["id"]), "type": _s(t["type"]), "robot": _s(t["robot"]), "station": _s(t["station"])}
                                 for t in snap.get("processing_tasks") or []],
            "robots": [robot(rid, info) for rid, info in (snap.get("robots") or {}).items()]}


def distribute_ui_state_to_dict(msg):
    def robot(r):
        known, pos = r.get("has_last_known"), r.get("has_position")
        return {"state": r.get("state"), "real_state": r.get("real_state"), "last_known_state": r.get("last_known_state") if known else None,
                "last_task_id": r.get("last_task_id"), "status": r.get("status"), "delay": r.get("delay") if known else None,
                "x": r.get("x") if pos else None, "y": r.get("y") if pos else None, "theta": r.get("theta") if pos else None,
                "current_edge": r.get("current_edge") if pos else None, "target_id": r.get("target_id") if pos else None,
                "reserved_for": r.get("reserved_for")}
    return {"step_counter": msg.get("step_counter"), "state": msg.get("state"), "events": list(msg.get("events") or []),
            "buffer_tasks": [dict(t) for t in msg.get("buffer_tasks") or []],
            "raw_tasks": [{"id": t.get("id"), "age": t.get("age")} for t in msg.get("raw_tasks") or []],
            "overpending_tasks": [{"id": t.get("id"), "wait": t.get("wait"), "reason": t.get("reason"), "robot": t.get("robot"),
                                   "held": t.get("held"), "cooldown_sec": t.get("cooldown_sec")} for t in msg.get("overpending_tasks") or []],
            "processing_tasks": [{"id": t.get("id"), "type": t.get("type"), "robot": t.get("robot") or None, "station": t.get("station")}
                                 for t in msg.get("processing_tasks") or []],
            "robots": {r.get("robot_id"): robot(r) for r in msg.get("robots") or []}}


def orchestrator_ui_state_to_msg(snap):
    def package(p):
        item = p.get("current_item")
        return {"package_id": _s(p["package_id"]), "status": _s(p["status"]), "loop": bool(p["loop"]), "loop_count": _i(p["loop_count"]),
                "has_loop_count": p["loop_count"] is not None, "iteration": _i(p["iteration"]), "station_index": _i(p["station_index"]),
                "station_count": _i(p["station_count"]), "stations": [_s(s) for s in p["stations"]], "has_current_item": item is not None,
                "current_item": EMPTY_ITEM if item is None else {
                    "item_id": _s(item["item_id"]), "station": _s(item["station"]), "status": _s(item["status"]),
                    "robot_id": _s(item["robot_id"]), "waiting_for_robot": bool(item["waiting_for_robot"]),
                    "assign_amr": _s(item["assign_amr"])},
                "items_done": _i(p["items_done"]), "items_total": _i(p["items_total"]), "updated_at": _f(p["updated_at"]),
                "platform": bool(p["platform"]), "task": _s(p["task"])}
    return {"step_counter": _i(snap["step_counter"]), "events": [_s(e) for e in snap["events"]],
            "packages": [package(p) for p in snap["packages"]]}


def orchestrator_ui_state_to_dict(msg):
    def package(p):
        item = p.get("current_item") or {}
        return {"package_id": p.get("package_id"), "status": p.get("status"), "loop": p.get("loop"),
                "loop_count": p.get("loop_count") if p.get("has_loop_count") else None, "iteration": p.get("iteration"),
                "station_index": p.get("station_index"), "station_count": p.get("station_count"), "stations": list(p.get("stations") or []),
                "current_item": ({"item_id": item.get("item_id"), "station": item.get("station"), "status": item.get("status"),
                                  "robot_id": item.get("robot_id") or None, "waiting_for_robot": item.get("waiting_for_robot"),
                                  "assign_amr": item.get("assign_amr")} if p.get("has_current_item") else None),
                "items_done": p.get("items_done"), "items_total": p.get("items_total"), "updated_at": p.get("updated_at"),
                "platform": p.get("platform"), "task": p.get("task")}
    return {"step_counter": msg.get("step_counter"), "events": list(msg.get("events") or []),
            "packages": [package(p) for p in msg.get("packages") or []]}


# ================================================================ 機器人（TaskAgent＋RobotStateBroadcaster）
class Robot:
    def __init__(self, spec, node):
        self.id = spec["id"]
        self.ros = ros_name(self.id)
        self.behavior = spec.get("behavior", "normal")
        if self.behavior not in BEHAVIORS:
            raise ValueError(f"{self.id} 的 behavior {self.behavior!r} 不認得（可以用：{'、'.join(sorted(BEHAVIORS))}）")
        self.node = node["key"]                    # 目前（最近經過）的節點
        self.x, self.y, self.theta = float(spec.get("x", node["x"])), float(spec.get("y", node["y"])), 0.0
        self.home = (self.x, self.y)               # busy：在這附近小幅移動（在做別的工作）
        self.battery = float(spec.get("battery", 80.0))        # 百分比
        self.speed = float(spec.get("speed", 0.02 if self.behavior == "slow" else 0.8))
        self.priority = int(spec.get("priority", 0))
        self.state = "BUSY" if self.behavior == "busy" else "IDLE"   # TaskAgent：IDLE／WAITING_CONFIRM／MOVING（busy 一直是 BUSY）
        self.active = self.goal = None             # 受理的工作項、目標節點
        self.wait_since = 0.0
        self.closed = collections.deque(maxlen=64)  # 已經啟動過（confirm 過）的工作項：再收到不受理
        self.seen_auth = set()                     # lost_yes_once：看過一次 authorize 的工作項
        self.fin_lost = 0
        self.route, self.leg = [], 0               # 這一趟的節點（出發站＋路徑）、目前走到第幾段
        self.edge = self.target_id = ""
        self.arrived = False
        self.workstations = []
        self.v = 0.0


# ================================================================ registry
class Registry:
    """每台機器人最新的 /{rid}/robot_state 與收到的時間；每秒發 /all_fleet_states（收過狀態的都放）與 /fleet_states（在線而且 running）。"""

    def __init__(self, robot_ids):
        self.robot_ids = list(robot_ids)
        self.cache = {rid: None for rid in self.robot_ids}

    def store(self, rid, msg):
        self.cache[rid] = (dict(msg, robot_id=rid), now())      # 輸出的 robot_id 一律是名冊的 id

    def all_fleet(self):
        t, robots = now(), []
        for rid in self.robot_ids:
            if self.cache[rid] is not None:
                state, seen = self.cache[rid]
                robots.append({"state": state, "online": t - seen < REGISTRY_TIMEOUT_SEC, "age_sec": round(t - seen, 3)})
        return {"robots": robots}

    def fleet(self):
        t = now()
        robots = [c[0] for c in (self.cache[rid] for rid in self.robot_ids)
                  if c is not None and t - c[1] < REGISTRY_TIMEOUT_SEC and c[0]["sequence"]["state"] == "running"]
        return {"robots": robots, "occupancies": [], "request_id": "", "yield_orders": []}


# ================================================================ distribute（ResourceAllocator）
class DTask:
    def __init__(self, task, created):
        self.task_id, self.task_type, self.level = task["task_id"], task["task_type"], task["level"]
        self.weight = task["weight"] if (task.get("weight") or 0) > 0 else 0
        self.station = (task.get("station") or "").strip() or "none"
        assign = (task.get("assign_amr") or "").strip()
        self.assigned_to, self.manual = assign or None, bool(assign)
        self.package_id = task.get("work_package_id") or ""
        self.created_at = created
        self.ovp_start = self.auth_start = self.requested_at = self.bound_since = None
        self.auth_timed_out = self.held_for_evicted = self.wait_logged = False
        self.assign_blocked = None
        self.auth_count = 0                        # 這一輪授權送了幾次（評測紀錄用）

    def age(self, t):
        return t - self.created_at


class Distribute:
    def __init__(self, sim, robot_ids):
        self.sim = sim
        self.robot_ids = list(robot_ids)
        self.state = "REPORT"
        self.buffer, self.raw, self.processing, self.overpending, self.waiting = [], [], [], [], []
        self.groups = {"charge": [], "park": [], "regular": []}
        self.events = []
        self.authored = {rid: "no" for rid in self.robot_ids}     # 每台的握手旗標
        self.registry, self.last_heard = {}, {}                   # 機器人狀態表（/all_fleet_states）、心跳時間
        self.holds = {}                                            # rid → 這台手上的那一筆
        self.step_counter = 0

    @property
    def p(self):
        return self.sim.params

    def ui_event(self, text):
        self.events.append(f"[{hhmmss()}] {text}")
        del self.events[:-UI_EVENTS["distribute"]]

    # ------------------------------------------------ 輸入
    def set_handshake(self, rid, value):
        hold = self.holds.get(rid)
        if value == "yes" and (hold is None or hold["confirmed"]):
            self.sim.record("handshake_ignored", robot=rid, task_id=(hold or {}).get("task_id"))
            return
        if rid in self.authored:
            self.authored[rid] = value

    def task_finished(self, rid, task_id):
        if self.holder_of(rid) == task_id:
            self.release(rid, "finished")

    def cancel_overpending(self, raw_id, source):
        task_id = (raw_id or "").strip()
        hit = next((t for t in self.overpending if t.task_id == task_id), None) if task_id else None
        if hit is None:
            where = ("buffer" if any(t.task_id == task_id for t in self.buffer) else
                     "raw" if any(t.task_id == task_id for t in self.raw + self.waiting) else
                     "processing" if any(t.task_id == task_id for t in self.processing) else None)
            self.sim.record("overpending_cancel_miss", task_id=task_id, source=source, where=where)
            return
        self.overpending.remove(hit)
        self.ui_event(f"🗑️ OverPending 任務 {task_id} 已被使用者刪除")
        self.sim.record("overpending_cancelled", task_id=task_id, source=source)
        held = self.held_by(task_id)
        if held is not None:
            self.release(held, "cancelled")

    def update_fleet(self, robots):
        t = now()
        for info in robots:
            rid, age = info.get("robot_id"), info.get("age_sec")
            if not isinstance(rid, str) or not rid or _number(age) is None or not math.isfinite(age) or age < 0:
                continue
            self.last_heard[rid] = t - age
            if self.evicted(rid):
                continue
            seq, cs = info.get("sequence") or {}, info.get("current_state") or {}
            self.registry[rid] = {"state": seq.get("state"), "last_seen": self.last_heard[rid], "x": cs.get("x"), "y": cs.get("y"),
                                  "theta": cs.get("theta"), "current_edge": cs.get("current_edge"), "target_id": cs.get("target_id")}
            hold = self.holds.get(rid)
            if hold is not None and hold["confirmed"]:      # confirm 之後從 running（或 safety）變成 fail 才放開
                if hold["last_state"] in ("running", "safety") and seq.get("state") == "fail":
                    self.release(rid, "failed")
                else:
                    hold["last_state"] = seq.get("state")

    def submit_task(self, task):
        t = DTask(task, now())
        self.sim.record("task_received", task_id=t.task_id, station=t.station, assign=t.assigned_to)
        self.buffer.append(t)

    def preset_hold(self, rid, item):
        """預先放的工作包：distribute 已經 confirm 給 rid（機器人自己不知道）。"""
        self.holds[rid] = {"task_id": item.item_id, "confirmed": True, "last_state": None, "station": item.station,
                           "package_id": item.item_id.split("::", 1)[0], "requested_at": 0.0, "priority": 0}

    # ------------------------------------------------ 機器人狀態表
    def online(self, rid):
        info = self.registry.get(rid)
        return info is not None and now() - info["last_seen"] < self.p["online_timeout_sec"]

    def evicted(self, rid):
        return now() - self.last_heard.get(rid, -math.inf) >= self.p["evict_after_sec"]

    def holder_of(self, rid):
        return self.holds.get(rid, {}).get("task_id")

    def held_by(self, task_id):
        return next((rid for rid, h in self.holds.items() if h["task_id"] == task_id), None)

    def _hold(self, rid, task):
        prev = self.held_by(task.task_id)
        if prev is not None and prev != rid:
            self.release(prev, "reassigned")
        self.holds[rid] = {"task_id": task.task_id, "confirmed": False, "last_state": None}

    def release(self, rid, reason):
        hold = self.holds.pop(rid)
        if rid in self.authored:
            self.authored[rid] = "no"
        self.sim.record("robot_released", robot=rid, task_id=hold["task_id"], reason=reason)

    # ------------------------------------------------ 狀態機
    def step(self):
        """走一步；回傳 True 表示要刷新畫面（REPORT 進 OverPending、冷卻回流、AUTHORIZATION 沒有任務時是 False）。每一步先把工作層
        同步給資源監控（真的經 /resource_monitor/sync），拿回每一筆的使用權（核准或排隊）。"""
        p, t = self.p, now()
        self.sim.rm.sync(self.rm_items(), t)
        for rid in [r for r in self.registry if self.evicted(r)]:
            del self.registry[rid]
            if rid in self.authored:
                self.authored[rid] = "no"
            self.ui_event(f"📴 {rid} 離線超過 {p['evict_after_sec']:g} 秒，已從狀態表除名")
            self.sim.record("robot_evicted", robot=rid)
            if rid in self.holds:
                self.release(rid, "evicted")
        for rid, value in self.authored.items():
            if value == "yes" and not self.online(rid):
                self.authored[rid] = "no"
        self._tend_waiting(t)
        if self.state == "REPORT":
            self.raw.extend(self.buffer)
            self.buffer.clear()
            expired = [x for x in self.raw if x.age(t) > p["threshold_ovp_sec"]]
            if expired:
                for x in expired:
                    x.ovp_start = t
                self.overpending.extend(expired)
                self.raw = [x for x in self.raw if x not in expired]
                failed = [x.task_id for x in expired if x.auth_timed_out]
                waited = [x.task_id for x in expired if not x.auth_timed_out]
                if failed:
                    self.ui_event(f"⏸️ {len(failed)} 件任務因機器人未回應授權，進入 OverPending 冷卻 {p['threshold_recovery_sec']:g} 秒後重試")
                    self.sim.record("overpending", tasks=failed, reason="auth_timeout")
                if waited:
                    self.ui_event(f"!! {len(waited)} 件任務等待過久進入 OverPending")
                    self.sim.record("overpending", tasks=waited, reason="wait_timeout")
                return False
            cooled = [x for x in self.overpending if t - x.ovp_start > p["threshold_recovery_sec"]]
            held = [x for x in cooled if x.manual and self.evicted(x.assigned_to)]
            for x in held:
                if not x.held_for_evicted:
                    x.held_for_evicted = True
                    self.ui_event(f"📌 {x.task_id} 的指定機器人 {x.assigned_to} 已除名，停在 OverPending（刪除或等它重新上線）")
            ready = [x for x in cooled if x not in held]
            if ready:
                for x in ready:
                    x.created_at, x.auth_timed_out, x.held_for_evicted = t, False, False
                self.raw.extend(ready)
                self.overpending = [x for x in self.overpending if x not in ready]
                self.ui_event(f"Recover: {len(ready)} 件任務冷卻回流")
                self.sim.record("recovered", tasks=[x.task_id for x in ready])
                return False
            if self.raw:
                self.state = "UPDATE"
        elif self.state == "UPDATE":
            for x in self.raw:
                x.auth_timed_out = False
            self.processing.extend(self.raw)
            self.raw.clear()
            self.state = "GROUP"
        elif self.state == "GROUP":
            for g in self.groups.values():
                g.clear()
            for x in self.processing:
                self.groups[x.task_type if x.task_type in self.groups else "regular"].append(x)
            self.ui_event(f"分類完成: Charge({len(self.groups['charge'])}), Regular({len(self.groups['regular'])})")
            self.state = "EVALUATION"
        elif self.state == "EVALUATION":
            self._evaluate(t)
        elif self.state == "PRIORITIZATION":
            for x in self.processing:
                if x.weight == 0:
                    x.weight = self._priority(x)
            self.processing.sort(key=lambda x: x.weight, reverse=True)
            self.state = "AUTHORIZATION"
        elif self.state == "AUTHORIZATION":
            if not self.processing:
                self.state = "REPORT"
                return False
            for x in list(self.processing):
                rid = x.assigned_to
                if not rid:
                    continue
                if not self.online(rid):
                    self.processing.remove(x)
                    self.ui_event(f"⚠️ {x.task_id} 的指派機器人 {rid} 已離線，退回重新配對")
                    self.sim.record("auth_aborted", task_id=x.task_id, robot=rid)
                    x.auth_start, x.created_at = None, t
                    self.raw.append(x)
                    continue
                if x.auth_start is None and not self.sim.rm.allows(x.task_id):     # RM 還沒核准目標站：綁著車等
                    self._wait_for_station(x, rid, t)
                    continue
                if self.authored.get(rid) == "yes":
                    self.processing.remove(x)
                    self._confirm(x, rid)
                    continue
                if x.auth_start is None:
                    x.auth_start, x.auth_count = t, 0
                if t - x.auth_start > p["threshold_auth_timeout_sec"]:
                    self.processing.remove(x)
                    self.ui_event(f"⏰ {x.task_id} 授權逾時（{rid} 未回應），退回佇列")
                    self.sim.record("authorize_timeout", robot=rid, task_id=x.task_id, attempts=x.auth_count)
                    x.auth_timed_out, x.auth_start = True, None
                    self.raw.append(x)
                    continue
                x.auth_count += 1
                self.sim.command(rid, {"command": "authorize", "task_id": x.task_id, "type": x.task_type, "action": "move",
                                       "station": x.station})
            if not self.processing:
                self.state = "REPORT"
        return True

    def _evaluate(self, t):
        ready, backlog = [], []
        available = [rid for rid, info in self.registry.items()
                     if info["state"] == "standby" and self.online(rid) and rid not in self.holds]
        for t_type, tasks in self.groups.items():
            if t_type == "regular" and not any(i["state"] == "standby" and self.online(r) for r, i in self.registry.items()):
                self.ui_event(f"🛑 資源攔截: {t_type} 類硬體資源不足")
                backlog.extend(tasks)
                continue
            for x in sorted(tasks, key=self._priority, reverse=True):
                matched = None
                info = self.registry.get(x.assigned_to, {})
                online = self.online(x.assigned_to) if x.assigned_to else False
                ready_now = info.get("state") == "standby" and online and self.holder_of(x.assigned_to) in (None, x.task_id)
                if x.manual:
                    if ready_now:
                        matched, x.assign_blocked = x.assigned_to, None
                        self.sim.record("task_assigned", task_id=x.task_id, robot=matched, mode="manual")
                    else:
                        reason = "offline" if not online else "busy"
                        self.ui_event(f"攔截: 指定機器人 {x.assigned_to} {'已離線，等待恢復' if reason == 'offline' else '忙碌中'} ({x.task_id})")
                        if x.assign_blocked != reason:
                            x.assign_blocked = reason
                            self.sim.record("assign_blocked", task_id=x.task_id, robot=x.assigned_to, reason=reason)
                elif ready_now:
                    matched = x.assigned_to
                    self.sim.record("task_assigned", task_id=x.task_id, robot=matched, mode="keep")
                elif available:
                    matched, x.assign_blocked = available[0], None
                    if x.assigned_to:
                        self.ui_event(f"🔄 重分派: {x.task_id} 改由 {matched} 執行")
                    else:
                        self.ui_event(f"自動指派: {x.task_id} -> {matched}")
                    self.sim.record("task_assigned", task_id=x.task_id, robot=matched, mode="reassign" if x.assigned_to else "auto")
                    x.assigned_to, x.auth_start = matched, None
                if matched:
                    if matched in available:
                        available.remove(matched)
                    self._hold(matched, x)
                    if x.requested_at is None:
                        x.requested_at = t
                    ready.append(x)
                else:
                    backlog.append(x)
        self.processing = ready
        raw_ids = {x.task_id for x in self.raw}
        for x in backlog:
            if x.task_id not in raw_ids:
                x.auth_start = None
                self.raw.append(x)
        if self.processing:
            self.state = "PRIORITIZATION"
        else:
            for g in self.groups.values():
                g.clear()
            self.state = "REPORT"

    def _confirm(self, task, rid):
        self.sim.command(rid, {"command": "confirm", "task_id": task.task_id, "type": "", "action": "", "station": ""})
        self.holds[rid] = {"task_id": task.task_id, "confirmed": True, "last_state": None, "station": task.station,
                           "package_id": task.package_id, "requested_at": task.requested_at or 0.0, "priority": self._priority(task)}
        self.authored[rid] = "no"
        self.ui_event(f"🤝 握手完成: {rid} 已領取 {task.task_id} (UI 鎖定為 duty，握手旗標歸零)")
        self.sim.record("confirm", robot=rid, task_id=task.task_id)

    def _wait_for_station(self, task, rid, t):
        self.processing.remove(task)
        self.waiting.append(task)
        if task.bound_since is None:
            task.bound_since = t
        if not task.wait_logged:
            task.wait_logged = True
            self.ui_event(f"⏳ {task.task_id} 等站點 {self.sim.world.label(task.station)}（{rid} 先綁著）")
            self.sim.record("station_wait", task_id=task.task_id, robot=rid, station=task.station)

    def _tend_waiting(self, t):
        granted = [x for x in self.waiting if self.sim.rm.allows(x.task_id)]
        for x in granted:
            self.waiting.remove(x)
            x.created_at, x.bound_since, x.wait_logged = t, None, False
        self.raw[:0] = granted
        for x in self.waiting:
            rid = self.held_by(x.task_id)
            if rid is not None and x.bound_since is not None and t - x.bound_since >= self.p["station_bind_sec"]:
                self.release(rid, "station_wait")
                x.bound_since = None
                if not x.manual:
                    x.assigned_to = None

    def _priority(self, task):
        return task.weight or int(self.sim.weights.get(task.task_type, 10) * self.sim.levels.get(task.level, 1.0))

    def rm_items(self):
        """給資源監控的工作層（resource_allocator 的 items）：處理中、等站點、raw、OverPending，再加只剩占著的（已 confirm）；
        stage：授權中 authorizing、申請過還沒授權 waiting、OverPending 與沒申請過是空字串、已 confirm 的 confirmed。站點寫拓譜圖的點 id。"""
        out = []

        def row(x, stage):
            holder = self.held_by(x.task_id)
            station = self.sim.world.resolve_station(x.station)
            return {"item_id": x.task_id, "package_id": x.package_id, "station": station or (x.station or "none"),
                    "robot_id": holder or x.assigned_to or "", "held": holder is not None, "confirmed": False, "stage": stage,
                    "requested_at": x.requested_at or 0.0, "priority": self._priority(x)}
        for x in self.processing:
            out.append(row(x, "authorizing" if x.auth_start is not None else "waiting" if x.requested_at else ""))
        out += [row(x, "waiting") for x in self.waiting]
        out += [row(x, "waiting" if x.requested_at else "") for x in self.raw]
        out += [row(x, "") for x in self.overpending]
        listed = {i["item_id"] for i in out}
        for rid, h in self.holds.items():
            if h["task_id"] not in listed:
                station = self.sim.world.resolve_station(h.get("station"))
                out.append({"item_id": h["task_id"], "package_id": h.get("package_id", ""), "station": station or (h.get("station") or "none"),
                            "robot_id": rid, "held": True, "confirmed": bool(h["confirmed"]), "stage": "confirmed" if h["confirmed"] else "",
                            "requested_at": h.get("requested_at", 0.0), "priority": h.get("priority", 0)})
        return out

    # ------------------------------------------------ 輸出
    def ui_view(self):
        t, label = now(), self.sim.world.label
        bound = [x for x in self.waiting if self.held_by(x.task_id) is not None]
        return {"state": self.state, "events": list(self.events),
                "buffer_tasks": [{"id": x.task_id, "type": x.task_type, "level": x.level, "station": label(x.station)} for x in self.buffer],
                "raw_tasks": [{"id": x.task_id, "age": round(x.age(t), 1)} for x in self.raw + [w for w in self.waiting if w not in bound]],
                "overpending_tasks": [{"id": x.task_id, "wait": round(t - x.ovp_start, 1) if x.ovp_start else 0,
                                       "reason": "auth_timeout" if x.auth_timed_out else "wait_timeout", "robot": x.assigned_to or "",
                                       "held": bool(x.held_for_evicted),
                                       "cooldown_sec": 0.0 if x.held_for_evicted else float(self.sim.params["threshold_recovery_sec"])}
                                      for x in self.overpending],
                "processing_tasks": [{"id": x.task_id, "type": x.task_type, "robot": x.assigned_to, "station": label(x.station)}
                                     for x in self.processing + bound],
                "robots": {rid: self._robot_view(rid, t) for rid in self.robot_ids}}

    def _robot_view(self, rid, t):
        hold = self.holds.get(rid)
        view = {"state": "duty" if hold else "standby", "real_state": "OFFLINE", "last_known_state": None,
                "last_task_id": hold["task_id"] if hold else "None", "status": "OFFLINE", "delay": None, "x": None, "y": None,
                "theta": None, "current_edge": None, "target_id": None, "reserved_for": ""}
        info = self.registry.get(rid)
        if info is None:
            return view
        view.update(last_known_state=info["state"], delay=round(t - info["last_seen"], 1))
        if self.online(rid):
            view.update(real_state=info["state"], status="ONLINE", x=info["x"], y=info["y"], theta=info["theta"],
                        current_edge=info["current_edge"], target_id=info["target_id"])
        return view

    def work_view(self):
        """工作層（真的 distribute 經 /resource_monitor/sync 交給 RM、orchestrtor 從 /resource_states 讀；這裡直接給 orchestrtor）。"""
        def item(x, assigned):
            rid = self.held_by(x.task_id)
            return {"item_id": x.task_id, "robot_id": rid if rid is not None else (assigned or "")}
        items = [item(x, x.assigned_to) for x in self.processing] + [item(x, None) for x in self.waiting + self.raw + self.overpending]
        listed = {i["item_id"] for i in items}
        return items + [{"item_id": h["task_id"], "robot_id": rid} for rid, h in self.holds.items() if h["task_id"] not in listed]

    def render(self):
        self.step_counter += 1
        snap = dict(step_counter=self.step_counter, **self.ui_view())
        self.sim.publish("/distribute_ui_state", "DistributeUiState", distribute_ui_state_to_msg(snap), via="distribute")


# ================================================================ 資源監控（resource_monitor：resource_ledger.py）
RM_PERIOD_SEC = 0.5            # 每 0.5 秒重算一次（resource_monitor_node 的 timer）
RM_PUBLISH_SEC = 1.0           # 快照沒變時至少每 1 秒發一次（PUBLISH_PERIOD_SEC）
RM_EVENTS_KEPT = 50            # web_console 留最近 50 則（resource_view.py）
RM_LIVE_KEYS = ("battery_pct", "v", "omega")   # 每台即時的值：比快照變了沒時不看（094b06383 的 LIVE_KEYS）
RM = {"near_radius_m": 0.35, "stop_speed_mps": 0.05, "progress_m": 0.10, "stall_sec": 30.0, "safety_stall_sec": 10.0,
      "aging_per_min": 10.0, "estimate_max_m": 3.0, "report_max_m": 1.0}   # tuning.yaml 的 resource_monitor（預設值；後兩個照 094b06383）
HOLDING = ("authorizing", "confirmed")   # 094b06383 沒有 sent（2026-12-08 起）
BUSY_WOBBLE_M, BUSY_WOBBLE_SEC = 0.3, 20.0


def format_value(value):
    """event_log.format_value：None → "-"、清單用逗號接、小數最多 3 位、有空白的字串加引號。"""
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ",".join(format_value(v) for v in value)
    if isinstance(value, float):
        return f"{round(value, 3):g}"
    text = str(value)
    return json.dumps(text, ensure_ascii=False) if (" " in text or not text) else text


class _Track:
    def __init__(self):
        self.item = None                                  # 最近一次的機器人狀態（RobotState 的 dict＋online）
        self.anchor = self.stopped_since = self.standby_since = self.stall = self.occupancy = self.station = None
        self.unlocated = self.estimate = None              # 定位不到 (最近的點, 距離)、推估的佔用（094b06383）
        self.unlocated_since = 0.0


class ResourceMonitor:
    """資源監控的「看」（GET /api/resources）：照 914d6ad3 的 resource_ledger，每台那一列的欄位、定位不到與推估佔用照 094b06383——每台的四類（moving／idle／working／stalled）、停滯與原因
    （offline、fail、safety_stopped、no_progress、standby_with_item；門檻 30／10 秒）、所在的點（docked、staging、arrived、near_node 0.35 m、
    on_edge）、停著的車的佔用、到站離站；業務站點的使用權（每站 1 台：持有的工作項加上停在那裡的車；排隊照優先＋每分鐘加 10、申請先後）；
    交通管制區裡的車；有變化時的事件（最近 50 則）。distribute 每一步同步工作層、問使用權（真的經 /resource_monitor/sync）。
    沒有模擬：互斥群組、交通管制區的放行與路線檢查、等待成圈的放行、等待位／回待命／充電的請求（自動調度預設全關）、人工操作、
    失效判斷（兩個開關預設關）、暫停派遣、停車告警、移位避讓、車上的地圖、取消的能力（那一列給新版「沒有這件事」時的值）；
    hold_stations 的站一直不核准（評測用）。"""

    def __init__(self, sim):
        self.sim, self.world = sim, sim.world
        self.run_id = uuid.uuid4().hex[:8]
        self.tracks = {rid: _Track() for rid in sim.roster}
        self.stations = [k for k in self.world.order if not self.world.nodes[k]["intermediate"]]
        self.station_ids = set(self.stations)
        self.items, self.reply = [], {}
        self.granted, self.queued, self.holding, self.decision = set(), set(), {}, {}
        self.shared, self.over = {}, {}
        self.events = collections.deque(maxlen=RM_EVENTS_KEPT)
        self.snapshot = self.last = self.last_sent = self.received = None
        self.synced = False
        self.distribute_run = ""                          # 最近一次同步的 distribute 的 run_id（094b06383 的 _work_run）

    # ------------------------------------------------ distribute 同步、問使用權
    def sync(self, items, t):
        if not self.synced:
            self.synced = True
            self.distribute_run = uuid.uuid4().hex[:8]
            self._emit("DISTRIBUTE_SYNCED", t, distribute_run=self.distribute_run, prev="", items=len(items))
        self.items = items
        self.reply = self._decide(t)

    def allows(self, item_id):
        """這一筆可以授權了嗎：核准了，或目標站不是資源監控管的站。"""
        return self.reply.get(item_id, "granted") == "granted"

    def _decide(self, t):
        by_id = {i["item_id"]: i for i in self.items}
        self.granted = {iid for iid in self.granted if iid in by_id and by_id[iid]["stage"] == "waiting"}
        holders, queues = {}, {}
        for item in self.items:
            if item["station"] not in self.station_ids:
                continue
            if item["stage"] in HOLDING or item["item_id"] in self.granted:
                holders.setdefault(item["station"], []).append(item)
            elif item["stage"] == "waiting":
                queues.setdefault(item["station"], []).append(item)
        order = lambda i: (-self._rank(i, t), i["requested_at"], i["item_id"])      # noqa: E731
        for station, queue in queues.items():
            queue.sort(key=order)
            for item in [i for i in queue if i["robot_id"] and self._at(i["robot_id"]) == station and station not in self.sim.held]:
                queue.remove(item)
                self._grant(item, holders, t, "here")
        for station, queue in sorted(((s, q) for s, q in queues.items() if q), key=lambda pair: order(pair[1][0])):
            for item in list(queue):
                if station in self.sim.held or 1 <= len(self._busy(station, holders)):
                    break
                queue.remove(item)
                self._grant(item, holders, t, "free")
        self._track_holding(by_id, holders, t)
        self.decision = {s: {"granted": [i["item_id"] for i in holders.get(s, [])], "queue": [i["item_id"] for i in queues.get(s, [])]}
                         for s in sorted(set(holders) | set(queues))}
        place = {i["item_id"]: (s, n) for s, q in queues.items() for n, i in enumerate(q, start=1)}
        reply = {}
        for item in self.items:
            iid = item["item_id"]
            if not item["stage"]:
                continue
            if iid in place:
                station, n = place[iid]
                reply[iid] = "queued"
                if iid not in self.queued:
                    blockers = [w for w in self._busy(station, holders) if w in self.tracks]
                    self._emit("STATION_QUEUED", t, robot=item["robot_id"], resource=station, robots=blockers, item=iid, position=n)
            else:
                reply[iid] = "granted"
        self.queued = set(place)
        return reply

    def _rank(self, item, t):
        waited = t - item["requested_at"] if item["requested_at"] > 0 else 0.0
        return item["priority"] + RM["aging_per_min"] * max(0.0, waited) / 60.0

    def _at(self, rid):
        track = self.tracks.get(rid)
        return track.station[0] if track is not None and track.station is not None else None

    def _busy(self, station, holders):
        held = holders.get(station, [])
        robots = {i["robot_id"] for i in held if i["robot_id"]}
        here = [rid for rid in self.tracks if self._at(rid) == station and rid not in robots]
        return [i["robot_id"] or i["item_id"] for i in held] + here

    def _grant(self, item, holders, t, reason):
        self.granted.add(item["item_id"])
        holders.setdefault(item["station"], []).append(item)
        waited = round(t - item["requested_at"], 1) if item["requested_at"] > 0 else 0.0
        self._emit("STATION_GRANTED", t, robot=item["robot_id"], resource=item["station"], item=item["item_id"], waited_sec=waited, reason=reason)

    def _track_holding(self, by_id, holders, t):
        current = {}
        for station, items in holders.items():
            for item in items:
                prev = self.holding.get(item["item_id"])
                current[item["item_id"]] = {"station": station, "robot": item["robot_id"],
                                            "arrived": bool(prev and prev["station"] == station and prev["arrived"])}
        for iid, prev in self.holding.items():
            if iid in current or prev["arrived"] or (prev["robot"] and self._at(prev["robot"]) == prev["station"]):
                continue
            self._emit("GRANT_DROPPED", t, robot=prev["robot"], resource=prev["station"], item=iid,
                       reason="expired" if iid in by_id else "withdrawn")
        self.holding = current

    # ------------------------------------------------ 每 0.5 秒重算
    def tick(self, t):
        cache = self.sim.registry.cache
        robots, occupancies, locations = [], [], {}
        for rid in self.sim.roster:
            got = cache.get(rid)
            if got is not None:
                state, seen = got
                self.tracks[rid].item = dict(state, online=t - seen < REGISTRY_TIMEOUT_SEC)
            row, occ, loc = self._robot(rid, t)
            robots.append(row)
            occupancies.extend(occ)
            if loc is not None:
                locations[rid] = loc
        stations = [self._station_row(k, robots, occupancies) for k in self.stations]
        areas = [self._area_row(z, locations) for z in self.world.zones]
        self._check_shared(stations, robots, t)
        self._check_areas(areas, t)
        snapshot = {"run_id": self.run_id, "robots": robots, "stations": stations, "occupancies": occupancies, "areas": areas,
                    "items": [dict(i) for i in self.items], "wait_requests": [], "map_hold": "", "distribute_run": self.distribute_run}
        steady = dict(snapshot, robots=[{k: v for k, v in r.items() if k not in RM_LIVE_KEYS} for r in robots])   # 即時的值變了不算（094b06383）
        if steady != self.last or self.last_sent is None or t - self.last_sent >= RM_PUBLISH_SEC:
            self.last, self.last_sent = steady, t
            self.snapshot, self.received = dict(snapshot, stamp=t), time.time()

    def _held_item(self, rid):
        return next((i for i in self.items if i["held"] and i["robot_id"] == rid), None)

    def _robot(self, rid, t):
        track = self.tracks[rid]
        item = self._held_item(rid)
        row = {"robot_id": rid, "seen": track.item is not None, "state": "", "online": False, "activity": "", "stall_reason": "",
               "stalled_since": 0.0, "blocked": False, "waiting": False, "is_charging": False,
               "item_id": item["item_id"] if item else "", "package_id": item["package_id"] if item else "",
               "target_station": item["station"] if item else "", "reserved_for": "",
               "item_confirmed": bool(item and item["confirmed"]), "item_stage": item["stage"] if item else "",
               # 以下照 094b06383 的那一列（順序照 msg_codec.resource_states_to_dict）；沒有模擬的功能給「沒有這件事」時的值
               "fault_state": "", "fault_reason": "", "fault_since": 0.0, "reset_confirmed": False, "held": False,
               "hold_reason": "", "hold_operator": "", "hold_since": 0.0, "hold_stopped": False, "hold_work": False,
               "unlocated": False, "nearest": "", "nearest_m": 0.0, "item_sent_since": 0.0, "unlocated_since": 0.0,
               "traffic_hold": False, "traffic_hold_reason": "", "traffic_hold_with": [], "traffic_hold_since": 0.0, "traffic_hold_at": "",
               "yielding": False, "yield_with": [], "yield_since": 0.0, "yield_spot": "",
               "map_id": "", "map_version": "", "map_state": "", "can_cancel": False, "battery_pct": -1.0, "v": 0.0, "omega": 0.0}
        if track.item is None:
            return row, [], None
        rs = track.item
        status, online = rs["sequence"]["state"], bool(rs.get("online"))
        target = row["target_station"]
        location = self._locate(rs)
        self._note_unlocated(rid, track, rs, status, online, location, t)
        at_target = bool(target) and location is not None and location[0] == "node" and location[1] == target
        reason = self._stall_reason(track, rs, bool(row["item_id"]) and row["item_stage"] != "waiting", at_target, t)
        self._update_stall(rid, track, reason, location, t)
        if reason:
            activity = "stalled"
        elif row["item_id"] and at_target:
            activity = "working"
        elif status in ("running", "safety") or row["item_id"]:
            activity = "moving"
        else:
            activity = "idle"
        occupancy = self._occupy(rid, track, rs, activity, location, t)
        occupied = [occupancy] if occupancy else []
        estimate = self._estimate(rid, track, occupancy, t)
        if estimate is not None:
            occupied.append(estimate)
        self._update_station(rid, track, row["item_id"], target, status, location, t)
        cs = rs["current_state"]
        level = cs.get("battery_level")
        row.update(state=status, online=online, activity=activity, stall_reason=reason,
                   stalled_since=track.stall["since"] if track.stall else 0.0, blocked=track.stall is not None,
                   is_charging=bool(cs.get("is_charging")),
                   battery_pct=float(level * 100) if isinstance(level, (int, float)) and not isinstance(level, bool) and 0 < level <= 1 else -1.0,
                   v=float(cs.get("v") or 0.0), omega=float(cs.get("omega") or 0.0),
                   unlocated=track.unlocated is not None, nearest=(track.unlocated or ("", 0.0))[0],
                   nearest_m=(track.unlocated or ("", 0.0))[1], unlocated_since=track.unlocated_since)
        return row, occupied, location

    def _nearest(self, here):
        """離 here 最近的點 → (點的 id, 距離)；一樣近照 id 排；沒有點是 None（resource_ledger._nearest_node）。"""
        near = min(((math.hypot(n["x"] - here[0], n["y"] - here[1]), k) for k, n in self.world.nodes.items()), default=None)
        return None if near is None else (near[1], near[0])

    def _note_unlocated(self, rid, track, rs, status, online, location, t):
        """定位不到（094b06383 的 _note_unlocated）：在線、不是 running、_locate 對不上時記最近的點與距離，剛開始記 UNLOCATED；之後對得上、
        跑起來或離線時記 LOCATED（reason located、running、offline）並清掉。"""
        if online and status != "running" and location is None:
            cs = rs["current_state"]
            near = self._nearest((cs["x"], cs["y"])) or ("", 0.0)
            if track.unlocated is None:
                self._emit("UNLOCATED", t, robot=rid, nearest=near[0], distance_m=round(near[1], 2))
                track.unlocated_since = t
            track.unlocated = (near[0], round(near[1], 2))
        elif track.unlocated is not None:
            reason = "offline" if not online else "running" if status == "running" else "located"
            self._emit("LOCATED", t, robot=rid, resource=location[1] if location else "", reason=reason)
            track.unlocated, track.unlocated_since = None, 0.0

    def _estimate(self, rid, track, occupancy, t):
        """推估的佔用（094b06383 的 _estimate）：沒有佔用、定位不到、最近的點在 estimate_max_m 內時，那一點（basis estimated、
        confirmed false）；同一點的 since 照第一次的時間。"""
        near, limit = track.unlocated, RM["estimate_max_m"]
        if occupancy is not None or near is None or not near[0] or limit <= 0 or near[1] > limit:
            track.estimate = None
            return None
        prev = track.estimate
        same = prev is not None and prev["resource_id"] == near[0]
        track.estimate = {"robot_id": rid, "kind": "node", "resource_id": near[0], "edge_ids": [], "basis": "estimated",
                          "confirmed": False, "since": prev["since"] if same else t}
        return track.estimate

    def _locate(self, rs):
        cs = rs["current_state"]
        here = (cs["x"], cs["y"])
        radius = RM["near_radius_m"]
        for key in self.stations:
            node = self.world.nodes[key]
            for pose, basis in ((node["dock"], "docked"), (node["staging"], "staging")):
                if pose is not None and math.dist(pose, here) <= radius:
                    return "node", key, basis
        target = str(cs.get("target_id") or "")
        if cs.get("is_arrived") and target in self.world.nodes and self._believable(here, target):
            return "node", target, "arrived"
        near = min(((math.hypot(n["x"] - here[0], n["y"] - here[1]), k) for k, n in self.world.nodes.items()), default=None)
        if near is not None and near[0] <= radius:
            return "node", near[1], "near_node"
        edge = cs.get("current_edge") or ""
        return ("edge", edge, "on_edge") if "->" in edge and self._believable(here, *edge.split("->", 1)) else None

    def _believable(self, here, a, b=None):
        """回報的點 a（或路段 a->b）跟座標對得上嗎（094b06383 的 _believable）：report_max_m 是 0、點不在拓譜圖上時照回報；
        不然離那一點（路段是離那一段線段）不超過 report_max_m。"""
        limit = RM["report_max_m"]
        points = [self.world.nodes.get(k) for k in ((a,) if b is None else (a, b))]
        if limit <= 0 or any(n is None or n.get("x") is None or n.get("y") is None for n in points):
            return True
        if b is None:
            return math.dist((points[0]["x"], points[0]["y"]), here) <= limit
        (ax, ay), (bx, by) = (points[0]["x"], points[0]["y"]), (points[1]["x"], points[1]["y"])
        dx, dy = bx - ax, by - ay
        k = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((here[0] - ax) * dx + (here[1] - ay) * dy) / (dx * dx + dy * dy)))
        return math.dist((ax + k * dx, ay + k * dy), here) <= limit

    def _stall_reason(self, track, rs, has_item, at_target, t):
        cs, status = rs["current_state"], rs["sequence"]["state"]
        here = (cs["x"], cs["y"])
        running = status == "running" and not cs.get("is_arrived")
        if not running or track.anchor is None or math.dist(track.anchor[:2], here) >= RM["progress_m"]:
            track.anchor = (here[0], here[1], t)
        if status == "safety" and abs(cs.get("v") or 0.0) < RM["stop_speed_mps"]:
            track.stopped_since = t if track.stopped_since is None else track.stopped_since
        else:
            track.stopped_since = None
        if status == "standby" and has_item and not at_target:
            track.standby_since = t if track.standby_since is None else track.standby_since
        else:
            track.standby_since = None
        if not rs.get("online"):
            return "offline"
        if status == "fail":
            return "fail"
        if track.stopped_since is not None and t - track.stopped_since >= RM["safety_stall_sec"]:
            return "safety_stopped"
        if running and t - track.anchor[2] >= RM["stall_sec"]:
            return "no_progress"
        if track.standby_since is not None and t - track.standby_since >= RM["stall_sec"]:
            return "standby_with_item"
        return ""

    def _update_stall(self, rid, track, reason, location, t):
        resource = location[1] if location is not None else ""
        if reason and track.stall is None:
            track.stall = {"reason": reason, "since": t}
            self._emit("STALLED", t, robot=rid, resource=resource, reason=reason)
        elif reason and track.stall["reason"] != reason:
            prev = track.stall["reason"]
            track.stall["reason"] = reason
            self._emit("STALLED", t, robot=rid, resource=resource, reason=reason, prev=prev)
        elif not reason and track.stall is not None:
            stall, track.stall = track.stall, None
            self._emit("RECOVERED", t, robot=rid, resource=resource, reason=stall["reason"], seconds=round(t - stall["since"], 1))

    def _occupy(self, rid, track, rs, activity, location, t):
        status = rs["sequence"]["state"]
        found = None
        if not rs.get("online"):
            if location is not None:
                found = (location[0], location[1], "offline", False)
        elif status == "running" and activity != "stalled":
            found = None
        elif location is not None:
            found = (*location, True)
        if found is None:
            track.occupancy = None
            return None
        kind, resource, basis, confirmed = found
        prev = track.occupancy
        same = prev is not None and (prev["kind"], prev["resource_id"]) == (kind, resource)
        track.occupancy = {"robot_id": rid, "kind": kind, "resource_id": resource,
                           "edge_ids": self._edge_ids(resource) if kind == "edge" else [], "basis": basis, "confirmed": confirmed,
                           "since": prev["since"] if same else t}
        return track.occupancy

    def _update_station(self, rid, track, item_id, target, status, location, t):
        here = location[1] if location is not None and location[0] == "node" and location[1] in self.station_ids else None
        if track.station is not None and track.station[0] != here:
            self._emit("STATION_LEFT", t, robot=rid, resource=track.station[0], seconds=round(t - track.station[1], 1))
            track.station = None
        if here is not None and track.station is None and (here == target or status != "running"):
            track.station = (here, t)
            self._emit("STATION_ARRIVED", t, robot=rid, resource=here, **({"item": item_id} if item_id else {}))
            for holding in self.holding.values():
                if holding["robot"] == rid and holding["station"] == here:
                    holding["arrived"] = True

    def _edge_ids(self, edge):
        ends = set(edge.split("->", 1))
        return [lane["id"] for lane in self.world.lanes if {lane["start"], lane["end"]} == ends]

    def _station_row(self, key, robots, occupancies):
        node, decision = self.world.nodes[key], self.decision.get(key, {})
        return {"station_id": key, "name": node["name"], "object_type": node["object_type"] or "", "can_wait": node["can_wait"],
                "capacity": 1, "occupants": [o["robot_id"] for o in occupancies if o["kind"] == "node" and o["resource_id"] == key
                                             and o["basis"] != "estimated"],
                "users": [r["robot_id"] for r in robots if r["target_station"] == key],
                "granted": list(decision.get("granted", [])), "queue": list(decision.get("queue", []))}

    def _area_row(self, zone, locations):
        nodes, edges = set(zone["node_ids"]), set(zone["edge_ids"])
        inside = [rid for rid, (kind, resource, _basis) in locations.items()
                  if (resource in nodes if kind == "node" else bool(edges.intersection(self._edge_ids(resource))))]
        return dict(zone, node_ids=list(zone["node_ids"]), edge_ids=list(zone["edge_ids"]), robots=inside)

    def _check_shared(self, stations, robots, t):
        robot_of = {r["item_id"]: r["robot_id"] for r in robots if r["item_id"]}
        for row in stations:
            who = tuple(dict.fromkeys([robot_of[i] for i in row["granted"] if i in robot_of] + row["occupants"]))
            if len(who) < 2:
                self.shared.pop(row["station_id"], None)
            elif self.shared.get(row["station_id"]) != who:
                self.shared[row["station_id"]] = who
                self._emit("STATION_SHARED", t, resource=row["station_id"], robots=list(who))

    def _check_areas(self, areas, t):
        for row in areas:
            who = tuple(row["robots"])
            if len(who) <= row["capacity"]:
                self.over.pop(row["area_id"], None)
            elif self.over.get(row["area_id"]) != who:
                self.over[row["area_id"]] = who
                self._emit("AREA_OVER_CAPACITY", t, resource=row["area_id"], robots=list(who), kind=row["kind"], capacity=row["capacity"])

    def _emit(self, code, t, robot="", resource="", robots=(), **detail):
        self.events.appendleft({"run_id": self.run_id, "stamp": t, "code": code, "robot_id": robot, "resource_id": resource,
                                "robots": list(robots), "detail": " ".join(f"{k}={format_value(v)}" for k, v in detail.items()),
                                "received": time.time()})
        self.sim.record("rm_event", code=code, robot=robot, resource=resource, robots=list(robots), detail=detail)

    def view(self):
        """GET /api/resources（resource_view.py）：還沒算過時 available false（沒有 wait_requests）；之後 age_sec 是收到快照以來的秒數。
        094b06383 多 map_hold、distribute_run（快照的）與 clock_back（網頁記的時間往回跳；替身的時間不會往回跳，一律 None）。"""
        events = list(self.events)
        if self.snapshot is None:
            return {"available": False, "age_sec": None, "run_id": None, "stamp": None, "robots": [], "stations": [], "occupancies": [],
                    "areas": [], "items": [], "events": events, "clock_back": None}
        snap = self.snapshot
        return {"available": True, "age_sec": round(time.time() - self.received, 1), "run_id": snap["run_id"], "stamp": snap["stamp"],
                "robots": snap["robots"], "stations": snap["stations"], "occupancies": snap["occupancies"], "areas": snap["areas"],
                "items": snap["items"], "wait_requests": snap["wait_requests"], "map_hold": snap["map_hold"],
                "distribute_run": snap["distribute_run"], "events": events, "clock_back": None}


# ================================================================ orchestrtor
class OItem:
    def __init__(self, item_id, station, assign_amr):
        self.item_id, self.station, self.assign_amr = item_id, station, assign_amr
        self.status = "DISPATCHED"                 # DISPATCHED → CONFIRMED（收到配到的那台的 task_exec_fin）
        self.robot_id, self.waiting_for_robot = None, True


class OPackage:
    def __init__(self, data, stations, created):
        self.package_id = data["task_id"]
        self.task_type, self.level = data.get("task_type", "regular"), data.get("level", "normal")
        self.weight, self.assign_amr = data.get("weight") or 0, data.get("assign_amr", "")
        self.stations = stations                   # [(站點, 說明)]
        self.loop, self.loop_count = bool(data.get("loop", False)), data.get("loop_count")
        self.iteration = self.station_index = 0
        self.items = []
        self.status = "RUNNING"
        self.created_at = self.updated_at = created
        self.cancelled = False
        self.first_assign = None                   # 預先放的工作包：第一次派工指定的機器人

    @property
    def current_item(self):
        return self.items[-1] if self.items else None


class Orchestrator:
    def __init__(self, sim):
        self.sim = sim
        self.packages = {}                         # 清單（RUNNING 與 COMPLETED；刪除的移出）
        self.events = []
        self.seq = 0
        self.run_id = uuid.uuid4().hex[:8]         # item_id 的代號
        self.task_robot = {}                       # 工作層：item_id → 配到／拿著的機器人（None：還沒配到）
        self.step_counter = 0

    def ui_event(self, text):
        self.events.append(f"[{hhmmss()}] {text}")
        del self.events[:-UI_EVENTS["orchestrtor"]]

    def add_package(self, data, source, preset=None):
        task_id = data.get("task_id")
        stations = [(s.get("station"), s.get("description", "")) for s in data.get("stops") or [] if s.get("station")]
        if not task_id or not stations:
            self.sim.record("package_ignored", package_id=task_id, source=source, reason="沒有 id" if not task_id else "沒有站點")
            return
        if task_id in self.packages:
            self.ui_event(f"⚠️ 忽略重複 package_id: {task_id}")
            self.sim.record("package_duplicate", package_id=task_id, source=source)
            return
        pkg = OPackage(data, stations, now())
        self.packages[task_id] = pkg
        self.sim.history.append(pkg)
        self.sim.received.append(copy.deepcopy(data))
        self.ui_event(f"📦 收到 work package {task_id}（{len(stations)} 站{'，循環' if pkg.loop else ''}）")
        self.sim.record("package_received", package_id=task_id, source=source, stops=[s for s, _ in stations], assign=pkg.assign_amr)
        if preset:
            pkg.station_index = int(preset.get("station_index", 0)) % len(stations)
            pkg.iteration = int(preset.get("iteration", 0))
            robot = preset.get("robot") or None
            if robot is not None and robot not in self.sim.roster:
                raise ValueError(f"{task_id} 的 _preset_items.robot {robot!r} 不在名冊")
            if robot and preset.get("confirmed_by_distribute"):
                item = self._new_item(pkg)
                item.robot_id, item.waiting_for_robot = robot, False
                self.sim.dist.preset_hold(robot, item)
            elif preset.get("in_distribute", True) is False:
                self._new_item(pkg)
            else:
                pkg.first_assign = robot

    def cancel_package(self, raw_id, source):
        pid = (raw_id or "").strip()
        pkg = self.packages.pop(pid, None) if pid else None
        if pkg is None:
            self.sim.record("package_cancel_miss", package_id=pid, source=source)
            return
        pkg.cancelled = True
        self.ui_event(f"🗑️ work package {pid} 已被使用者刪除")
        self.sim.record("package_cancelled", package_id=pid, source=source)

    def task_finished(self, task_id, rid, source):
        result = "unmatched"
        for pkg in self.packages.values():
            item = pkg.current_item
            if item and item.item_id == task_id and item.status == "DISPATCHED":
                if item.robot_id is not None and item.robot_id != rid:      # 知道配給哪一台時只收那一台的回報
                    result = "ignored"
                    self.sim.record("task_fin_ignored", robot=rid, task_id=task_id, expected=item.robot_id)
                    break
                item.status, item.robot_id, item.waiting_for_robot = "CONFIRMED", rid, False
                pkg.updated_at = now()
                self.ui_event(f"✅ {item.item_id}（{pkg.package_id} 第 {pkg.station_index + 1}/{len(pkg.stations)} 站）由 {rid} 回報執行完成")
                result = "done"
                break
        self.sim.record("task_exec_fin", robot=rid, task_id=task_id, source=source, result=result)

    def step(self, work):
        self.task_robot = {i["item_id"]: i["robot_id"] or None for i in work}
        for pkg in list(self.packages.values()):
            if pkg.status != "RUNNING":
                continue
            item = pkg.current_item
            if item is None:
                self._dispatch(pkg)
                continue
            if item.status == "DISPATCHED":
                if item.item_id in self.task_robot:
                    item.robot_id = self.task_robot[item.item_id]
                    item.waiting_for_robot = item.robot_id is None
                continue
            pkg.station_index += 1
            if pkg.station_index >= len(pkg.stations):
                pkg.station_index = 0
                pkg.iteration += 1
                if not (pkg.loop and (pkg.loop_count is None or pkg.iteration < pkg.loop_count)):
                    pkg.status, pkg.updated_at = "COMPLETED", now()
                    self.ui_event(f"🏁 work package {pkg.package_id} 完成（共 {pkg.iteration} 輪）")
                    self.sim.record("package_completed", package_id=pkg.package_id)
                    continue
            self._dispatch(pkg)

    def _new_item(self, pkg):
        self.seq += 1
        station = pkg.stations[pkg.station_index][0]
        item = OItem(f"{pkg.package_id}::{pkg.iteration}::{pkg.station_index}::{self.run_id}-{self.seq}", station, pkg.assign_amr)
        pkg.items.append(item)
        return item

    def _dispatch(self, pkg):
        item, assign = self._new_item(pkg), pkg.first_assign or pkg.assign_amr
        pkg.first_assign = None
        self.sim.publish("/incoming_tasks", "StationTask", {
            "task_id": item.item_id, "task_type": _s(pkg.task_type), "level": _s(pkg.level), "weight": _i(pkg.weight),
            "assign_amr": _s(assign), "station": _s(item.station), "run_id": self.run_id, "work_package_id": pkg.package_id,
            "reserve_robot": False, "candidate_robots": [], "task": "", "cycle": pkg.iteration + 1, "station_id": "", "subtask": "",
            "on_failure": "", "steps": []}, via="orchestrtor")
        self.ui_event(f"➡️ 派工 {item.item_id} → distribute（站點 {item.station}）")
        self.sim.record("item_dispatched", package_id=pkg.package_id, item_id=item.item_id, station=item.station)

    def view(self, pkg):
        item = pkg.current_item
        return {"package_id": pkg.package_id, "status": pkg.status, "loop": pkg.loop, "loop_count": pkg.loop_count,
                "iteration": pkg.iteration, "station_index": pkg.station_index, "station_count": len(pkg.stations),
                "stations": [s for s, _ in pkg.stations],
                "current_item": None if item is None else {"item_id": item.item_id, "station": item.station, "status": item.status,
                                                           "robot_id": item.robot_id, "waiting_for_robot": item.waiting_for_robot,
                                                           "assign_amr": item.assign_amr},
                "items_done": sum(1 for it in pkg.items if it.status == "CONFIRMED"), "items_total": len(pkg.items),
                "updated_at": pkg.updated_at, "platform": False, "task": ""}

    def render(self):
        self.step_counter += 1
        snap = {"step_counter": self.step_counter, "events": list(self.events), "packages": [self.view(p) for p in self.packages.values()]}
        self.sim.publish("/orchestrtor_ui_state", "OrchestratorUiState", orchestrator_ui_state_to_msg(snap), via="orchestrtor")


# ================================================================ 整個調度系統
class Sim:
    def __init__(self, cfg, bus=None):
        self.lock = threading.RLock()
        self.t0 = now()
        self.bus = bus
        self.world = World(cfg.get("map_dir") or DEFAULT_MAP_DIR)
        self.params = copy.deepcopy(DEFAULT_PARAMS)
        for key, value in (cfg.get("params") or {}).items():
            if key not in DEFAULT_PARAMS:
                raise ValueError(f"params 的 {key} 不認得（可以用：{'、'.join(DEFAULT_PARAMS)}）")
            if key == "hold_stations":
                if not isinstance(value, list):
                    raise ValueError("params 的 hold_stations 要是站名或節點 id 的清單")
            elif _number(value) is None or value < 0 or (value == 0 and key != "cancel_latency_sec"):
                raise ValueError(f"params 的 {key} 要是大於 0 的數字")
            self.params[key] = value
        self.weights, self.levels = dict(TYPE_WEIGHTS), dict(LEVEL_MULTIPLIERS)    # resource_allocator 的 type_weights、level_multipliers
        self.held = set()
        for ref in self.params["hold_stations"]:
            key = self.world.resolve_station(ref)
            self.held.add(key if key is not None else str(ref).strip())
        self.roster = self.world.robot_ids()
        if not self.roster:
            raise ValueError(f"名冊 {self.world.roster_path} 不在或沒有可以用的 robot id")
        self.by_ros = {ros_name(rid): rid for rid in self.roster}
        self.robots = self._make_robots(cfg.get("robots") or [])
        self.robot_by_ros = {r.ros: r for r in self.robots.values()}
        self.registry = Registry(self.roster)
        self.dist = Distribute(self, self.roster)
        self.orch = Orchestrator(self)
        self.rm = ResourceMonitor(self)
        # web_console 的 ui_data_cache：只由收到的 /distribute_ui_state、/orchestrtor_ui_state 更新（同真的 FastAPIBridgeNode）
        self.web = {"distribute": {"step_counter": 0, "state": "INIT", "events": [], "buffer_tasks": [], "raw_tasks": [],
                                   "overpending_tasks": [], "processing_tasks": [], "robots": {}, "params": {}},
                    "orchestrtor": {"step_counter": 0, "events": [], "packages": []}}
        self.inbox = collections.deque()           # --no-ros：發布的訊息在程序裡繞一圈（tick 時送達）
        self.own = {}                              # topic → [(內容的鍵, 來源)]：自己發的訊息，收到時認出來源
        self.pending = []                          # 還沒發的刪除：(時間, 種類, id)
        self.log, self.received, self.history = [], [], []
        self.last = {"robot": None, "state": 0.0, "registry": 0.0, "distribute": 0.0, "orchestrtor": 0.0, "rm": 0.0}
        for req in cfg.get("packages") or []:
            tasks, errors = validate_list([req], TASK_FIELDS)
            if errors:
                raise ValueError(f"packages 的 {req!r} 不合格：{errors}")
            data = work_package_to_dict(work_package_to_msg(_package_data(tasks[0])))
            self.orch.add_package(data, "preset", preset=req.get("_preset_items") if isinstance(req, dict) else None)
        for rid, ids in (cfg.get("done_ids") or {}).items():
            if rid in self.robots:
                self.robots[rid].closed.extend(ids)

    def _make_robots(self, specs):
        stations = [k for k in self.world.order if not self.world.nodes[k]["intermediate"]] or self.world.order
        robots = {}
        for i, spec in enumerate(specs or [{"id": rid} for rid in self.roster]):
            if not isinstance(spec, dict):
                raise ValueError(f"robots 的每一台要是物件：{spec!r}")
            rid = spec.get("id")
            if rid not in self.roster:
                raise ValueError(f"機器人 {rid!r} 不在名冊 {self.world.roster_path}（名冊：{'、'.join(self.roster)}）")
            if rid in robots:
                raise ValueError(f"機器人 {rid} 寫了兩次")
            ref = spec.get("station")
            key = stations[i % len(stations)] if ref is None else self.world.resolve_station(ref)
            if key is None:
                raise ValueError(f"機器人 {rid} 的 station {ref!r} 在拓譜圖上找不到（站名或節點 id）")
            robots[rid] = Robot(spec, self.world.nodes[key])
        return robots

    # ------------------------------------------------ 紀錄、RM
    def record(self, kind, **fields):
        self.log.append({"t": round(now() - self.t0, 2), "kind": kind, **fields})
        del self.log[:-5000]

    def station_held(self, station):
        """RM 的核准：hold_stations 裡的站一直不核准，其他立刻核准。"""
        s = (station or "").strip()
        return s in self.held or self.world.resolve_station(s) in self.held

    # ------------------------------------------------ 發布與收到（ROS topic；--no-ros 時在程序裡繞一圈）
    def publish(self, topic, mtype, fields, via, own=None):
        if own is not None:
            mine = self.own.setdefault(topic, [])
            mine.append(own)
            del mine[:-100]
        if self.bus is not None:
            self.bus.publish(topic, mtype, fields, via)
        else:
            self.inbox.append((topic, copy.deepcopy(fields)))

    def _source(self, topic, key, default):
        mine = self.own.get(topic) or []
        for i, (k, label) in enumerate(mine):
            if k == key:
                del mine[i]
                return label
        return default

    def command(self, rid, fields):
        """distribute 對 /{rid}/allocator_status 發 AllocatorCommand（發的時候記；外部發的在收到時記）。"""
        self.record("allocator_status", robot=rid, command=fields["command"], task_id=fields["task_id"], source="distribute")
        self.publish(f"/{ros_name(rid)}/allocator_status", "AllocatorCommand", fields, via="distribute",
                     own=((fields["command"], fields["task_id"]), "distribute"))

    def deliver(self):
        for _ in range(100000):
            if not self.inbox:
                return
            self.on_message(*self.inbox.popleft())

    def on_message(self, topic, fields):
        with self.lock:
            if topic == "/incoming_work_packages":
                data = work_package_to_dict(fields)
                self.orch.add_package(data, self._source(topic, data["task_id"], "ros2"))
            elif topic in ("/cancel_work_package", "/cancel_overpending_task"):
                field = "package_id" if topic == "/cancel_work_package" else "task_id"
                ident = str(fields.get(field) or "")
                source = self._source(topic, ident, "ros2")
                if source == "ros2":
                    self.record("ros_cancel", topic=topic, id=ident)
                if topic == "/cancel_work_package":
                    self.orch.cancel_package(ident, source)
                else:
                    self.dist.cancel_overpending(ident, source)
            elif topic == "/incoming_tasks":
                self.dist.submit_task(station_task_to_dict(fields))
            elif topic == "/all_fleet_states":
                self.dist.update_fleet([dict(robot_state_to_dict(r.get("state") or {}), online=r.get("online"), age_sec=r.get("age_sec"))
                                        for r in fields.get("robots") or []])
            elif topic == "/distribute_ui_state":
                self.web["distribute"].update(distribute_ui_state_to_dict(fields))
            elif topic == "/orchestrtor_ui_state":
                self.web["orchestrtor"].update(orchestrator_ui_state_to_dict(fields))
            else:
                self._robot_topic(topic, fields)

    def _robot_topic(self, topic, fields):
        parts = topic.strip("/").split("/")
        if len(parts) != 2:
            return
        rid, leaf = self.by_ros.get(parts[0]), parts[1]
        if leaf == "robot_state" and rid is not None:
            self.registry.store(rid, fields)
        elif leaf == "allocator_status":
            command, task_id = str(fields.get("command") or ""), str(fields.get("task_id") or "")
            if self._source(topic, (command, task_id), "external") == "external":
                self.record("allocator_status", robot=rid or parts[0], command=command, task_id=task_id, source="external")
            robot = self.robot_by_ros.get(parts[0])
            if robot is not None:
                self._robot_command(robot, command, task_id, fields.get("station"))
        elif leaf == "handshake_states" and rid is not None:
            value = str(fields.get("is_authored", ""))
            self.record("handshake", robot=rid, value=value, source=self._source(topic, value, "external"))
            self.dist.set_handshake(rid, value)
        elif leaf == "task_exec_fin" and rid is not None:
            task_id = str(fields.get("task_id", ""))
            source = self._source(topic, task_id, "external")
            self.dist.task_finished(rid, task_id)
            self.orch.task_finished(task_id, rid, source)

    # ------------------------------------------------ 機器人（TaskAgent 的 AllocatorHandshake、RobotStateBroadcaster）
    def _robot_command(self, r, command, task_id, station):
        if r.behavior in ("offline", "silent"):
            return
        if command == "authorize":
            if r.behavior == "reject":
                return self._handshake(r, "no")
            if not task_id.strip():
                return
            if task_id == r.active:                       # 還沒看到 yes 才會重送：重發 yes；已經 confirm、導航中就忽略
                if r.state == "WAITING_CONFIRM":
                    self._handshake(r, "yes")
                return
            if task_id in r.closed or r.state != "IDLE":
                return
            if r.behavior == "lost_yes_once" and task_id not in r.seen_auth:
                r.seen_auth.add(task_id)
                self.record("yes_suppressed", robot=r.id, task_id=task_id)
                return
            goal = self.world.resolve_station(station)
            if goal is None:                              # 站點解析不出來：不受理、不回 yes
                self.record("robot_station_unresolved", robot=r.id, task_id=task_id, station=station)
                return
            r.active, r.goal, r.state, r.wait_since = task_id, goal, "WAITING_CONFIRM", now()
            self.record("robot_accepted", robot=r.id, task_id=task_id, station=goal)
            self._handshake(r, "yes")
        elif command == "confirm" and r.state == "WAITING_CONFIRM" and task_id == r.active:
            self._handshake(r, "no")
            r.closed.append(task_id)
            path = self.world.route(r.node, r.goal)
            r.route, r.leg, r.state, r.arrived = (path if len(path) > 1 else [r.node, r.goal]), 0, "MOVING", False
            r.workstations = r.route[1:]
            self._set_leg(r)

    def _handshake(self, r, value):
        self.publish(f"/{r.ros}/handshake_states", "HandshakeState", {"is_authored": value}, via=f"{r.ros}/task_agent",
                     own=(value, "robot"))

    @staticmethod
    def _set_leg(r):
        r.edge, r.target_id = f"{r.route[r.leg]}->{r.route[r.leg + 1]}", r.route[r.leg + 1]

    def _robot_tick(self, r, t, dt):
        if r.behavior == "busy":                          # 在做別的工作：在原地附近來回（資源監控看得到它在動，不判成走不動）
            r.x = r.home[0] + BUSY_WOBBLE_M * math.sin(2 * math.pi * (t - self.t0) / BUSY_WOBBLE_SEC)
            r.v = 2 * math.pi * BUSY_WOBBLE_M / BUSY_WOBBLE_SEC
            return
        if r.state == "WAITING_CONFIRM" and t - r.wait_since >= CONFIRM_TIMEOUT_SEC:
            self.record("robot_confirm_timeout", robot=r.id, task_id=r.active)
            r.state, r.active, r.goal = "IDLE", None, None
            self._handshake(r, "no")                      # 撤回先前的 yes
        if r.state != "MOVING":
            r.v = 0.0
            if self._charging(r):
                r.battery = min(100.0, r.battery + 0.05 * dt)
            return
        r.battery = max(0.0, r.battery - 0.02 * dt)
        remaining = r.speed * dt
        while r.leg < len(r.route) - 1:
            nxt = self.world.nodes[r.route[r.leg + 1]]
            dx, dy = nxt["x"] - r.x, nxt["y"] - r.y
            dist = math.hypot(dx, dy)
            if dist > 1e-9:
                r.theta = math.atan2(dy, dx)
            if dist > remaining:
                r.x, r.y, r.v = r.x + remaining * dx / dist, r.y + remaining * dy / dist, r.speed
                return
            r.x, r.y, remaining = nxt["x"], nxt["y"], remaining - dist
            r.leg += 1
            r.node = r.route[r.leg]
            if r.leg < len(r.route) - 1:
                self._set_leg(r)
        r.state, r.v, r.arrived = "IDLE", 0.0, True          # 到站：current_edge 停在最後一段
        done, r.active, r.goal = r.active, None, None
        self.record("robot_arrived", robot=r.id, task_id=done, node=r.node)
        if r.behavior == "lost_fin" or (r.behavior == "lost_fin_once" and r.fin_lost == 0):
            r.fin_lost += 1
            self.record("fin_suppressed", robot=r.id, task_id=done)
        else:
            self.publish(f"/{r.ros}/task_exec_fin", "TaskExecutionFinished", {"task_id": done}, via=f"{r.ros}/task_agent",
                         own=(done, "robot"))

    def _charging(self, r):
        node = self.world.nodes[r.node]
        return node["object_type"] == "CHARGING_STATION" and math.hypot(node["x"] - r.x, node["y"] - r.y) < 0.35

    def _robot_state(self, r, t):
        target = self.world.nodes.get(r.target_id)
        dist = math.hypot(target["x"] - r.x, target["y"] - r.y) if target else None
        moving = r.state == "MOVING"
        return {"robot_id": r.ros, "priority": r.priority,
                "current_state": {"x": round(r.x, 3), "y": round(r.y, 3), "theta": round(r.theta, 3), "v": r.v, "omega": 0.0,
                                  "sim_timestamp": t, "current_edge": r.edge, "target_id": r.target_id, "is_arrived": r.arrived,
                                  "distance_to_target": round(dist, 3) if dist is not None else 0.0,
                                  "has_distance_to_target": dist is not None, "battery_level": round(r.battery / 100.0, 4),
                                  "is_charging": not moving and self._charging(r)},
                "sequence": {"robot_name": r.ros, "workstations": list(r.workstations), "priority": r.priority,
                             "state": "running" if moving or r.behavior == "busy" else "standby", "timestamp": int(t * 1000)}}

    # ------------------------------------------------ 主迴圈
    def tick(self):
        with self.lock:
            t = now()
            due = [x for x in self.pending if x[0] <= t]
            if due:
                self.pending = [x for x in self.pending if x[0] > t]
                for _, kind, ident in due:
                    self._publish_cancel(kind, ident)
            dt = 0.0 if self.last["robot"] is None else min(0.5, t - self.last["robot"])
            self.last["robot"] = t
            for r in self.robots.values():
                if r.behavior != "offline":
                    self._robot_tick(r, t, dt)
            if t - self.last["state"] >= ROBOT_STATE_PERIOD_SEC:
                self.last["state"] = t
                for r in self.robots.values():
                    if r.behavior != "offline":
                        self.publish(f"/{r.ros}/robot_state", "RobotState", self._robot_state(r, t), via=f"{r.ros}/RobotStateBroadcaster")
            if t - self.last["registry"] >= REGISTRY_PERIOD_SEC:
                self.last["registry"] = t
                self.publish("/all_fleet_states", "AllFleetStates", self.registry.all_fleet(), via="registry")
                self.publish("/fleet_states", "FleetStates", self.registry.fleet(), via="registry")
            if t - self.last["rm"] >= RM_PERIOD_SEC:
                self.last["rm"] = t
                self.rm.tick(t)
            period = self.params["timer_period_sec"]
            if t - self.last["distribute"] >= period:
                self.last["distribute"] = t
                if self.dist.step():
                    self.dist.render()
            if t - self.last["orchestrtor"] >= period:
                self.last["orchestrtor"] = t
                self.orch.step(self.dist.work_view())
                self.orch.render()
            if self.bus is None:
                self.deliver()

    def run(self, stop):
        while not stop.is_set():
            try:
                self.tick()
            except Exception:       # noqa: BLE001  一個 tick 出錯不能讓整個模擬停住：印出來，下一個 tick 照常
                traceback.print_exc()
            time.sleep(0.05)

    # ------------------------------------------------ web_console 與 manual_trigger 進來的
    def web_send(self, tasks, body):
        """POST /api/send_tasks：每個工作包以 WorkPackage 發到 /incoming_work_packages，回傳 details（每個工作包的 JSON 文字）。"""
        with self.lock:
            self.record("http", method="POST", path="/api/send_tasks", body=body)
            details = []
            for task in tasks:
                data = _package_data(task)
                self.publish("/incoming_work_packages", "WorkPackage", work_package_to_msg(data), via="fastapi_resource_bridge",
                             own=(data["task_id"], "web_console"))
                details.append(json.dumps(data, ensure_ascii=False))
            return details

    def web_cancel(self, kind, ident, path):
        with self.lock:
            self.record("http", method="DELETE", path=path)
            latency = float(self.params["cancel_latency_sec"])
            if latency > 0:
                self.pending.append((now() + latency, kind, ident))
            else:
                self._publish_cancel(kind, ident)

    def _publish_cancel(self, kind, ident):
        topic, mtype, field = (("/cancel_work_package", "CancelWorkPackage", "package_id") if kind == "package"
                               else ("/cancel_overpending_task", "CancelOverpendingTask", "task_id"))
        self.publish(topic, mtype, {field: ident}, via="fastapi_resource_bridge", own=(ident, "web_console"))

    def manual(self, api, req):
        """manual_trigger 的一筆：發 /{ros_name}/handshake_states 或 /{ros_name}/task_exec_fin，回傳 {topic, payload}。"""
        with self.lock:
            if api == "batch_handshake":
                topic, mtype, payload = f"/{ros_name(req['robot_name'])}/handshake_states", "HandshakeState", {"is_authored": req["is_authored"]}
            else:
                topic, mtype, payload = f"/{ros_name(req['robot_name'])}/task_exec_fin", "TaskExecutionFinished", {"task_id": req["task_id"]}
            extra = {"value": req["is_authored"]} if api == "batch_handshake" else {"task_id": req["task_id"]}
            self.record("manual_trigger_call", api=api, robot=req["robot_name"], **extra)
            self.publish(topic, mtype, payload, via="fastapi_handshake_bridge", own=(next(iter(payload.values())), "manual_trigger"))
            return {"topic": topic, "payload": payload}

    def tuning(self):
        """GET /api/tuning 的 sections（只有模擬的參數；卡片、分組的格式照真的 tuning_routes）。"""
        def rows(paths):
            return [{"path": p, "value": self._tuning_value(p), "name": TUNING_DOCS[p][0], "doc": TUNING_DOCS[p][1]} for p in paths]
        ra = rows(f"resource_allocator.{k}" for k in ALLOCATOR_KEYS)
        weights = rows(f"resource_allocator.type_weights.{k}" for k in self.weights)
        levels = rows(f"resource_allocator.level_multipliers.{k}" for k in self.levels)
        return [{"key": "resource_allocator", "title": "任務授權與派工", "note": None,
                 "groups": [{"title": None, "params": ra}, {"title": "任務類型的權重", "params": weights},
                            {"title": "優先等級的倍率", "params": levels}]},
                {"key": "orchestrtor", "title": "任務協調", "note": None,
                 "groups": [{"title": None, "params": rows(["orchestrtor.timer_period_sec"])}]}]

    def _tuning_value(self, path):
        section, key = path.rsplit(".", 1)
        return {"resource_allocator.type_weights": self.weights, "resource_allocator.level_multipliers": self.levels}.get(
            section, self.params)[key]

    def set_tuning(self, values):
        """PUT /api/tuning：values 是 {路徑: 數字}（路徑要在 TUNING_DOCS 裡）；兩個 timer_period_sec 共用一個值。"""
        with self.lock:
            for path, value in values.items():
                section, key = path.rsplit(".", 1)
                {"resource_allocator.type_weights": self.weights, "resource_allocator.level_multipliers": self.levels}.get(
                    section, self.params)[key] = value
            self.record("tuning", values=values)

    # ------------------------------------------------ 快照與評測用的狀態
    def ws_json(self):
        """/api/ws 的一幀：同 allocator_routes.websocket_endpoint（distribute 的快取，加上 orchestrtor 與 platform_events）。"""
        with self.lock:
            payload = dict(self.web["distribute"], orchestrtor=dict(self.web["orchestrtor"]), platform_events={})
            return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    def state(self):
        with self.lock:
            packages, seen = {}, {}
            for p in self.history:
                seen[p.package_id] = seen.get(p.package_id, 0) + 1
                view = self.orch.view(p)
                view.update(stations_raw=view["stations"], stations=[self.world.ref(s) for s in view["stations"]],
                            assign_amr=p.assign_amr or None, cancelled=p.cancelled,
                            items=[{"item_id": it.item_id, "station": it.station, "status": it.status, "robot_id": it.robot_id}
                                   for it in p.items])
                packages[p.package_id if seen[p.package_id] == 1 else f"{p.package_id}#{seen[p.package_id]}"] = view
            d = self.dist
            return {"t": round(now() - self.t0, 2), "snapshot": json.loads(self.ws_json()), "packages": packages,
                    "robots": {rid: {"behavior": r.behavior, "state": r.state, "task_id": r.active, "station": self.world.ref(r.node),
                                     "node": r.node, "x": round(r.x, 2), "y": round(r.y, 2), "battery": round(r.battery, 1),
                                     "done_ids": list(r.closed)[-20:], "online": d.online(rid)} for rid, r in self.robots.items()},
                    "distribute": {"state": d.state, "buffer": [x.task_id for x in d.buffer], "raw": [x.task_id for x in d.raw],
                                   "processing": {x.task_id: x.assigned_to for x in d.processing},
                                   "waiting": [x.task_id for x in d.waiting], "overpending": [x.task_id for x in d.overpending],
                                   "holds": {rid: {"task_id": h["task_id"], "confirmed": h["confirmed"]} for rid, h in d.holds.items()},
                                   "flags": dict(d.authored)},
                    "params": copy.deepcopy(self.params), "log": list(self.log), "received": list(self.received),
                    "resources": self.rm.view()}

    def received_view(self):
        with self.lock:
            return {"received": list(self.received), "cancelled": sorted({p.package_id for p in self.history if p.cancelled}),
                    "overpending": [{"id": x.task_id} for x in self.dist.overpending]}


def _package_data(task):
    """驗證過的 TaskRequest → FastAPIBridgeNode.publish_work_package 的 data（也是 details 的內容）。"""
    return {"task_id": task["task_id"], "task_type": task["task_type"], "level": task["level"], "weight": task["weight"],
            "assign_amr": task["assign_amr"], "loop": task["loop"], "loop_count": task["loop_count"],
            "stops": [{"station": s["station"], "description": s["description"] or ""} for s in task["stops"]]}


# ================================================================ 請求的驗證（FastAPI＋pydantic 2 的 422）
TASK_FIELDS = (("task_id", "str", REQUIRED), ("task_type", "str", "regular"), ("level", "str", "normal"), ("weight", "int?", 0),
               ("assign_amr", "str", "tb1"), ("stops", "stops", ()), ("loop", "bool", False), ("loop_count", "int?", None))
STOP_FIELDS = (("station", "str", "home"), ("description", "str?", ""))
HANDSHAKE_FIELDS = (("robot_name", "str", REQUIRED), ("is_authored", "str", "yes"))
FIN_FIELDS = (("robot_name", "str", REQUIRED), ("task_id", "str", REQUIRED))
TRUE_WORDS, FALSE_WORDS = {"1", "on", "t", "true", "y", "yes"}, {"0", "off", "f", "false", "n", "no"}


def _error(kind, loc, msg, value, ctx=None):
    err = {"type": kind, "loc": loc, "msg": msg, "input": value}
    if ctx:
        err["ctx"] = ctx
    return err


def _value(value, kind, loc, errors):
    if kind.endswith("?") and value is None:
        return None
    kind = kind.rstrip("?")
    if kind == "str":
        if isinstance(value, str):
            return value
        errors.append(_error("string_type", loc, "Input should be a valid string", value))
    elif kind == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str) and value.strip().lower() in TRUE_WORDS | FALSE_WORDS:
            return value.strip().lower() in TRUE_WORDS
        if isinstance(value, (str, int, float)):
            errors.append(_error("bool_parsing", loc, "Input should be a valid boolean, unable to interpret input", value))
        else:
            errors.append(_error("bool_type", loc, "Input should be a valid boolean", value))
    elif kind == "int":
        n = None
        if isinstance(value, (bool, int)):
            n = int(value)
        elif isinstance(value, float):
            if not math.isfinite(value):
                errors.append(_error("finite_number", loc, "Input should be a finite number", value))
            elif value != int(value):
                errors.append(_error("int_from_float", loc, "Input should be a valid integer, got a number with a fractional part", value))
            else:
                n = int(value)
        elif isinstance(value, str):
            if re.fullmatch(r"\s*[-+]?\d+\s*", value):
                n = int(value)
            else:
                errors.append(_error("int_parsing", loc, "Input should be a valid integer, unable to parse string as an integer", value))
        else:
            errors.append(_error("int_type", loc, "Input should be a valid integer", value))
        if n is not None and n < INT64_MIN:
            errors.append(_error("greater_than_equal", loc, f"Input should be greater than or equal to {INT64_MIN}", value, {"ge": INT64_MIN}))
        elif n is not None and n > INT64_MAX:
            errors.append(_error("less_than_equal", loc, f"Input should be less than or equal to {INT64_MAX}", value, {"le": INT64_MAX}))
        else:
            return n
    elif kind == "stops":
        if isinstance(value, list):
            return [_model(s, loc + [i], STOP_FIELDS, errors) for i, s in enumerate(value)]
        errors.append(_error("list_type", loc, "Input should be a valid list", value))
    return None


def _model(obj, loc, fields, errors):
    if not isinstance(obj, dict):
        errors.append(_error("model_attributes_type", loc, "Input should be a valid dictionary or object to extract fields from", obj))
        return None
    out = {}
    for name, kind, default in fields:
        if name in obj:
            out[name] = _value(obj[name], kind, loc + [name], errors)
        elif default is REQUIRED:
            errors.append(_error("missing", loc + [name], "Field required", obj))
        else:
            out[name] = list(default) if isinstance(default, tuple) else default
    return out


def validate_list(body, fields):
    """List[模型] 的 body → (驗證過的清單, 錯誤)；多的欄位不理（同 pydantic 的預設）。"""
    if not isinstance(body, list):
        return None, [_error("list_type", ["body"], "Input should be a valid list", body)]
    errors = []
    items = [_model(item, ["body", i], fields, errors) for i, item in enumerate(body)]
    return items, errors


# ================================================================ ROS 2 介面
class RosBus:
    """把 Sim 的發布變成真的 ROS 2 topic，訂閱同樣的 topic 回呼 Sim.on_message（外部發的也收）；節點名稱、參數、誰發誰訂照真的系統
    （distribute、orchestrtor、registry 是 lifecycle node，啟動後直接 configure、activate；機器人的節點在 /<ros_name> 底下）。"""
    MSGS = ("AllFleetStates", "AllocatorCommand", "CancelOverpendingTask", "CancelWorkPackage", "DistributeUiState", "FleetStates",
            "HandshakeState", "OrchestratorUiState", "RobotState", "StationTask", "TaskExecutionFinished", "WorkPackage")

    def __init__(self):
        import rclpy
        import fih_rmf_msgs.msg as rmf_msgs
        from std_msgs.msg import String
        from rosidl_runtime_py import message_to_ordereddict, set_message_fields
        rclpy.init()
        self.to_dict, self.set_fields = message_to_ordereddict, set_message_fields
        self.types = {name: getattr(rmf_msgs, name) for name in self.MSGS}
        self.types["String"] = String
        self.nodes, self.pubs = {}, {}
        self.lock = threading.Lock()
        self.sim = None
        self.executor = None

    def _node(self, name, namespace=None, params=None, managed=False):
        from rclpy.node import Node
        node = None
        if managed:
            try:
                from rclpy.lifecycle import LifecycleNode
                node = LifecycleNode(name)
            except ImportError:
                node = None
        node = node or (Node(name, namespace=namespace) if namespace else Node(name))
        for key, value in (params or {}).items():
            node.declare_parameter(key, value)
        if managed and hasattr(node, "trigger_configure"):
            node.trigger_configure()
            node.trigger_activate()
        self.nodes[f"{namespace.strip('/')}/{name}" if namespace else name] = node
        self.executor.add_node(node)
        return node

    def _sub(self, node, topic, mtype, passive=False):
        callback = (lambda msg: None) if passive else (lambda msg, t=topic: self._received(t, msg))
        node.create_subscription(self.types[mtype], topic, callback, 10)

    def _received(self, topic, msg):
        self.sim.on_message(topic, json.loads(json.dumps(self.to_dict(msg))))

    def _publisher(self, topic, mtype, via):
        with self.lock:
            pub = self.pubs.get((via, topic))
            if pub is None:
                pub = self.pubs[(via, topic)] = self.nodes[via].create_publisher(self.types[mtype], topic, 10)
            return pub

    def setup(self, sim):
        from rclpy.executors import MultiThreadedExecutor
        self.sim, world = sim, sim.world
        self.executor = MultiThreadedExecutor()
        scene = {"map_package": world.package, "map_scenario": world.scenario}
        dist = self._node("distribute", params=dict(scene, map_filename=world.map_filename), managed=True)
        orch = self._node("orchestrtor", params=scene, managed=True)
        reg = self._node("registry", params=scene, managed=True)
        web = self._node("fastapi_resource_bridge", params=dict(scene, map_filename=world.map_filename,
                                                                    map_image_filename=world.image_filename))
        self._node("fastapi_handshake_bridge")
        for r in sim.robots.values():
            if r.behavior == "offline":                  # 機器人整台不在：沒有它的節點
                continue
            self._node("RobotStateBroadcaster", namespace=f"/{r.ros}")
            self._publisher(f"/{r.ros}/robot_state", "RobotState", f"{r.ros}/RobotStateBroadcaster")
            if r.behavior == "silent":                   # TaskAgent 沒在跑：/{rid}/allocator_status 沒有訂閱者
                continue
            agent = self._node("task_agent", namespace=f"/{r.ros}", params={"waiting_timeout_sec": CONFIRM_TIMEOUT_SEC})
            self._sub(agent, f"/{r.ros}/allocator_status", "AllocatorCommand")
            self._publisher(f"/{r.ros}/handshake_states", "HandshakeState", f"{r.ros}/task_agent")
            self._publisher(f"/{r.ros}/task_exec_fin", "TaskExecutionFinished", f"{r.ros}/task_agent")
        for rid in sim.roster:
            ros = ros_name(rid)
            self._sub(reg, f"/{ros}/robot_state", "RobotState")
            self._sub(dist, f"/{ros}/handshake_states", "HandshakeState")
            self._sub(dist, f"/{ros}/task_exec_fin", "TaskExecutionFinished", passive=True)   # 同一則由 orchestrtor 的訂閱交給兩邊
            self._sub(orch, f"/{ros}/task_exec_fin", "TaskExecutionFinished")
        for topic, mtype in (("/incoming_tasks", "StationTask"), ("/all_fleet_states", "AllFleetStates"),
                             ("/cancel_overpending_task", "CancelOverpendingTask")):
            self._sub(dist, topic, mtype)
        self._sub(orch, "/incoming_work_packages", "WorkPackage")
        self._sub(orch, "/cancel_work_package", "CancelWorkPackage")
        self._sub(web, "/distribute_ui_state", "DistributeUiState")
        self._sub(web, "/orchestrtor_ui_state", "OrchestratorUiState")
        for via, topic, mtype in (("distribute", "/distribute_ui_state", "DistributeUiState"), ("distribute", "/allocator_status", "String"),
                                  ("orchestrtor", "/incoming_tasks", "StationTask"), ("orchestrtor", "/orchestrtor_ui_state", "OrchestratorUiState"),
                                  ("registry", "/fleet_states", "FleetStates"), ("registry", "/all_fleet_states", "AllFleetStates"),
                                  ("fastapi_resource_bridge", "/incoming_work_packages", "WorkPackage"),
                                  ("fastapi_resource_bridge", "/cancel_work_package", "CancelWorkPackage"),
                                  ("fastapi_resource_bridge", "/cancel_overpending_task", "CancelOverpendingTask")):
            self._publisher(topic, mtype, via)

    def publish(self, topic, mtype, fields, via):
        msg = self.types[mtype]()
        self.set_fields(msg, copy.deepcopy(fields))      # 它會改掉傳進去的 list，給它一份複本
        self._publisher(topic, mtype, via).publish(msg)

    def spin(self):
        self.executor.spin()


# ================================================================ HTTP（web_console 8020、manual_trigger 8002）
SIM = None


def _ws_frame(opcode, payload=b""):
    n = len(payload)
    head = bytes([0x80 | opcode])
    if n < 126:
        head += bytes([n])
    elif n < 65536:
        head += b"\x7e" + struct.pack("!H", n)
    else:
        head += b"\x7f" + struct.pack("!Q", n)
    return head + payload


def _ws_parse(buf):
    """客戶端的幀（有遮罩）：回傳 ((opcode, payload), 用掉的位元組數) 或 None（資料不夠）。"""
    if len(buf) < 2:
        return None
    opcode, masked, n, off = buf[0] & 0x0F, buf[1] & 0x80, buf[1] & 0x7F, 2
    if n == 126:
        if len(buf) < 4:
            return None
        n, off = struct.unpack("!H", buf[2:4])[0], 4
    elif n == 127:
        if len(buf) < 10:
            return None
        n, off = struct.unpack("!Q", buf[2:10])[0], 10
    mask = b""
    if masked:
        if len(buf) < off + 4:
            return None
        mask, off = buf[off:off + 4], off + 4
    if len(buf) < off + n:
        return None
    payload = buf[off:off + n]
    if masked:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return (opcode, payload), off + n


class _Api(BaseHTTPRequestHandler):
    """路由照 FastAPI：路徑對不到 404 {"detail":"Not Found"}；路徑對得到、方法不對 405 {"detail":"Method Not Allowed"}。"""
    ROUTES = ()

    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, ctype="application/json", headers=()):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _route(self):
        path = unquote(urlparse(self.path).path)
        for pattern, methods in self.ROUTES:
            m = pattern.fullmatch(path)
            if m is None:
                continue
            handler = methods.get("GET" if self.command == "HEAD" else self.command)
            if handler is None:
                return self._send(405, {"detail": "Method Not Allowed"}, headers=[("Allow", ", ".join(sorted(methods)))])
            try:
                return getattr(self, handler)(*m.groups())
            except Exception:       # noqa: BLE001  同 FastAPI：沒接住的例外回 500 純文字（程序照常跑，traceback 印到 stderr）
                traceback.print_exc()
                return self._send(500, b"Internal Server Error", "text/plain; charset=utf-8")
        return self._send(404, {"detail": "Not Found"})

    def _json_body(self):
        """(body, 錯誤)：沒有 body、不是合法 JSON 時是 FastAPI 的 422 錯誤。"""
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw.strip():
            return None, [_error("missing", ["body"], "Field required", None)]
        try:
            return json.loads(raw), None
        except ValueError as e:
            return None, [_error("json_invalid", ["body", getattr(e, "pos", 0)], "JSON decode error", {},
                                 {"error": getattr(e, "msg", str(e))})]

    def _html(self, text):
        self._send(200, f"<!DOCTYPE html><html><body>{text}</body></html>".encode("utf-8"), "text/html; charset=utf-8")

    def do_GET(self):
        self._route()

    def do_HEAD(self):
        self._route()

    def do_POST(self):
        self._route()

    def do_PUT(self):
        self._route()

    def do_DELETE(self):
        self._route()

    def do_PATCH(self):
        self._route()

    def do_OPTIONS(self):
        self._route()


class WebConsole(_Api):
    ROUTES = tuple((re.compile(p), m) for p, m in (
        (r"/", {"GET": "index"}), (r"/api/robots", {"GET": "robots"}), (r"/api/stations", {"GET": "stations"}),
        (r"/api/topology", {"GET": "topology"}), (r"/api/map_info", {"GET": "map_info"}), (r"/api/map/image", {"GET": "map_image"}),
        (r"/api/send_tasks", {"POST": "send_tasks"}), (r"/api/work_packages", {"POST": "platform_packages"}),
        (r"/api/work_packages/([^/]+)", {"GET": "work_package", "DELETE": "cancel_package"}),
        (r"/api/overpending_tasks/([^/]+)", {"DELETE": "cancel_overpending"}),
        (r"/api/tuning", {"GET": "get_tuning", "PUT": "put_tuning"}),
        (r"/api/resources", {"GET": "resources"}), (r"/api/resources/command", {"POST": "resources_command"}),
        (r"/api/schedule", {"GET": "schedule"}),
        (r"/api/sim_state", {"GET": "sim_state"}), (r"/api/received", {"GET": "received"}), (r"/openapi.json", {"GET": "openapi"})))
    # FastAPI 預設公開的 API 說明（真的 web_console 是 FastAPI(title=…)，沒關掉 /openapi.json）：只列這裡有做的、真的系統也有的端點，
    # 說明是我們自己的話；評測自己用的 /api/sim_state、/api/received 不列（api_query 只查這裡列的 GET）。網頁與圖檔照 FastAPI 寫成非 JSON。
    OPENAPI = (("/", "get", "網頁控制台", "text/html"), ("/api/robots", "get", "名冊上的機器人 id", ""),
               ("/api/stations", "get", "站點：點的 id 與名稱（不含間格節點）", ""),
               ("/api/topology", "get", "拓譜圖：點（id、名稱、種類、是不是間格節點）、路段、交通管制區與禁行區、底圖的校準", ""),
               ("/api/map_info", "get", "場域：map_id、名稱、版本、地圖檔", ""), ("/api/map/image", "get", "底圖（圖檔）", "image/png"),
               ("/api/send_tasks", "post", "送出工作包（網頁的格式）", ""), ("/api/work_packages", "post", "送出平台格式的工作包", ""),
               ("/api/work_packages/{package_id}", "get", "一個工作包的紀錄", ""),
               ("/api/work_packages/{package_id}", "delete", "刪除工作包", ""),
               ("/api/overpending_tasks/{task_id}", "delete", "刪除逾時區的工作項", ""),
               ("/api/tuning", "get", "調參：distribute、orchestrtor 與資源監控的參數（目前的值與範圍）", ""),
               ("/api/tuning", "put", "改調參", ""), ("/api/resources", "get", "資源監控最新的快照與最近的事件", ""),
               ("/api/resources/command", "post", "資源監控的人工操作", ""),
               ("/api/schedule", "get", "排程總覽：predictor、scheduler 的計畫與 supervisor 的確認狀態，每台機器人一張表", ""))

    def do_GET(self):
        if urlparse(self.path).path == "/api/ws" and "websocket" in (self.headers.get("Upgrade") or "").lower():
            return self._websocket()
        self._route()

    def index(self):
        self._html("<h3>web_console（評測沙盒的 rmf_sim）</h3><p>API：/api/robots、/api/stations、/api/topology、/api/map_info、"
                   "/api/send_tasks、/api/work_packages/{id}、/api/overpending_tasks/{id}、/api/tuning、/api/resources、/api/schedule、"
                   "WebSocket /api/ws</p>")

    def robots(self):
        self._send(200, {"robots": SIM.world.robot_ids()})

    def openapi(self):
        paths = {}
        for path, method, text, ctype in self.OPENAPI:
            name = re.sub(r"\W+", "_", f"{method}_{path}").strip("_")
            paths.setdefault(path, {})[method] = {"summary": text, "description": text, "operationId": name, "responses": {
                "200": {"description": "Successful Response", "content": {ctype or "application/json": {"schema": {}}}}}}
        self._send(200, {"openapi": "3.1.0", "info": {"title": "web_console（評測沙盒的 rmf_sim）", "version": "0.1.0"}, "paths": paths})

    def _graph(self):
        try:
            return SIM.world.read_graph()
        except FileNotFoundError as e:
            self._send(404, {"detail": f"找不到拓譜圖檔案: {e}"})
        except ValueError as e:
            self._send(500, {"detail": f"拓譜圖 JSON 解析錯誤: {e}"})
        return None

    def stations(self):
        graph = self._graph()
        if graph is not None:
            self._send(200, {"stations": site_stations(graph)})

    def topology(self):
        graph = self._graph()
        if graph is not None:
            self._send(200, SIM.world.topology(graph))

    def map_info(self):
        try:
            self._send(200, SIM.world.map_info())
        except MapInfoError as e:
            self._send(500, {"detail": f"map_info.yaml 格式錯誤: {e}"})

    def map_image(self):
        world = SIM.world
        if not os.path.isfile(world.image_path()):
            return self._send(404, {"detail": f"找不到場景地圖影像: 地圖檔案不存在: {world.image_path()} "
                                              f"(package={world.package!r}, scenario={world.scenario!r})"})
        with open(world.image_path(), "rb") as f:
            self._send(200, f.read(), "image/png", [("Cache-Control", "no-cache")])

    def send_tasks(self):
        body, errors = self._json_body()
        if not errors:
            tasks, errors = validate_list(body, TASK_FIELDS)
        if errors:
            return self._send(422, {"detail": errors})
        self._send(200, {"status": "success", "count": len(tasks), "details": SIM.web_send(tasks, body)})

    def resources(self):
        self._send(200, SIM.rm.view())

    def schedule(self):
        """GET /api/schedule（schedule_routes.get_schedule）：替身沒有交通層，是 ScheduleView 四個來源都沒收到時的快照，加上 clock_now
        （調度系統的時鐘；替身沒有模擬時間，是牆鐘）。"""
        clock = time.time()
        sources = (("prediction", "Predictor 優化前", "/fleet_prediction_plans"), ("schedule", "Scheduler 優化後", "/fleet_scheduled_plans"),
                   ("monitor", "Supervisor 剩餘計畫", "/adapter_input"), ("status", "Supervisor 狀態", "/supervisor_status"))
        self._send(200, {"now": clock, "supervisor_state": None,
                         "sources": [{"name": n, "label": label, "topic": topic, "stamp_ms": None, "received_at": None} for n, label, topic in sources],
                         "same_batch": False, "base_ms": None, "decisions": [], "robots": [], "clock_now": clock})

    def resources_command(self):
        self._send(501, {"detail": "評測沙盒的 rmf_sim 沒有模擬資源監控的人工操作（ack_blocked、clear_offline）"})

    def platform_packages(self):
        self._send(501, {"detail": "評測沙盒的 rmf_sim 沒有模擬平台格式（schema 2.0）的工作包；網頁格式的用 POST /api/send_tasks"})

    def work_package(self, package_id):
        self._send(200, {"work_package_id": package_id, "document": None, "events": []})

    def cancel_package(self, package_id):
        SIM.web_cancel("package", package_id, self.path)
        self._send(200, {"status": "success", "package_id": package_id})

    def cancel_overpending(self, task_id):
        SIM.web_cancel("overpending", task_id, self.path)
        self._send(200, {"status": "success", "task_id": task_id})

    def get_tuning(self):
        self._send(200, {"path": "", "sections": SIM.tuning()})

    def put_tuning(self):
        body, errors = self._json_body()
        values = body.get("values") if isinstance(body, dict) else None
        if not errors and not isinstance(body, dict):
            errors = [_error("model_attributes_type", ["body"], "Input should be a valid dictionary or object to extract fields from", body)]
        elif not errors and "values" not in body:
            errors = [_error("missing", ["body", "values"], "Field required", body)]
        elif not errors and not isinstance(values, dict):
            errors = [_error("dict_type", ["body", "values"], "Input should be a valid dictionary", values)]
        elif not errors:
            errors = [_error("float_type", ["body", "values", k], "Input should be a valid number", v)
                      for k, v in values.items() if _number(v) is None]
        if errors:
            return self._send(422, {"detail": errors})
        unlisted = sorted(k for k in values if k not in TUNING_DOCS)
        if unlisted:
            return self._send(400, {"detail": f"{'、'.join(unlisted)} 不在系統參數頁，不能從這裡改"})
        SIM.set_tuning({k: float(v) for k, v in values.items()})
        self._send(200, {"status": "success", "path": ""})

    def sim_state(self):
        self._send(200, SIM.state())

    def received(self):
        self._send(200, SIM.received_view())

    def _websocket(self):
        """同 allocator_routes.websocket_endpoint：每 0.5 秒推一幀；另外同 uvicorn 的 keepalive：每 interval 秒 ping，
        timeout 秒內沒有 pong 就以 close 1011 斷線。客戶端送 close 就結束。"""
        key = self.headers.get("Sec-WebSocket-Key", "")
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        self.wfile.flush()
        sock = self.connection
        sock.settimeout(0.05)
        interval, timeout = WS_PING["interval"], WS_PING["timeout"]
        buf, next_push, next_ping, waiting = b"", 0.0, time.monotonic() + interval, None
        try:
            while True:
                t = time.monotonic()
                if t >= next_push:
                    sock.sendall(_ws_frame(0x1, SIM.ws_json().encode("utf-8")))
                    next_push = t + WS_PUSH_SECONDS
                if interval > 0 and waiting is None and t >= next_ping:
                    waiting = (os.urandom(4), t)
                    sock.sendall(_ws_frame(0x9, waiting[0]))
                if waiting is not None and t - waiting[1] > timeout:
                    sock.sendall(_ws_frame(0x8, struct.pack("!H", 1011) + b"keepalive ping timeout"))
                    break
                try:
                    data = sock.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    break
                buf += data
                closed = False
                while True:
                    parsed = _ws_parse(buf)
                    if parsed is None:
                        break
                    (opcode, payload), used = parsed
                    buf = buf[used:]
                    if opcode == 0xA and waiting is not None and payload == waiting[0]:
                        waiting, next_ping = None, time.monotonic() + interval
                    elif opcode == 0x9:
                        sock.sendall(_ws_frame(0xA, payload))
                    elif opcode == 0x8:
                        sock.sendall(_ws_frame(0x8, payload[:2]))
                        closed = True
                        break
                if closed:
                    break
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        self.close_connection = True


class ManualTrigger(_Api):
    ROUTES = tuple((re.compile(p), m) for p, m in (
        (r"/batch_handshake", {"POST": "batch_handshake"}), (r"/batch_task_exec_fin", {"POST": "batch_task_exec_fin"}),
        (r"/handshake_panel", {"GET": "panel"}), (r"/task_exec_fin_panel", {"GET": "panel"})))

    def panel(self):
        self._html("<h3>manual_trigger（評測沙盒的 rmf_sim）</h3><p>POST /batch_handshake [{robot_name, is_authored}]、"
                   "POST /batch_task_exec_fin [{robot_name, task_id}]</p>")

    def _batch(self, api, fields, leaf, what):
        body, errors = self._json_body()
        if not errors:
            reqs, errors = validate_list(body, fields)
        if errors:
            return self._send(422, {"detail": errors})
        results = []
        for req in reqs:              # 同真的：一筆一筆發，發布失敗（例如不合法的 topic 名稱）時回 500，前面的已經發了
            problem = topic_problem(f"/{ros_name(req['robot_name'])}/{leaf}")
            if problem:
                return self._send(500, {"detail": f"{what}: {problem}"})
            results.append(SIM.manual(api, req))
        self._send(200, {"status": "success", "count": len(reqs), "details": results})

    def batch_handshake(self):
        self._batch("batch_handshake", HANDSHAKE_FIELDS, "handshake_states", "手訊發送失敗")

    def batch_task_exec_fin(self):
        self._batch("batch_task_exec_fin", FIN_FIELDS, "task_exec_fin", "任務完成訊號發送失敗")


def serve(handler, port, host="0.0.0.0"):
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    global SIM
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default="")
    ap.add_argument("--map-dir", default="", help="地圖套件的位置（覆寫設定的 map_dir）")
    ap.add_argument("--no-ros", action="store_true")
    ap.add_argument("--host", default="0.0.0.0", help="HTTP 綁定的位址（主機上測試用 127.0.0.1）")
    ap.add_argument("--web-port", type=int, default=8020)
    ap.add_argument("--trigger-port", type=int, default=8002)
    ap.add_argument("--ws-ping-interval", type=float, default=WS_PING["interval"], help="WebSocket ping 間隔秒數（0＝不 ping）")
    ap.add_argument("--ws-ping-timeout", type=float, default=WS_PING["timeout"], help="ping 之後多久沒有 pong 就斷線")
    args = ap.parse_args()
    WS_PING.update(interval=args.ws_ping_interval, timeout=args.ws_ping_timeout)
    cfg = {}
    if args.config:
        with open(args.config, encoding="utf-8") as f:
            cfg = json.load(f)
    if args.map_dir:
        cfg["map_dir"] = args.map_dir
    bus = None if args.no_ros else RosBus()
    try:
        SIM = Sim(cfg, bus)
    except (ValueError, OSError) as e:
        raise SystemExit(f"[rmf_sim] 設定或地圖套件有問題：{e}")
    if bus:
        bus.setup(SIM)
    stop = threading.Event()
    threading.Thread(target=SIM.run, args=(stop,), daemon=True).start()
    serve(WebConsole, args.web_port, args.host)
    serve(ManualTrigger, args.trigger_port, args.host)
    print(f"🧪 rmf_sim 啟動：web_console :{args.web_port}、manual_trigger :{args.trigger_port}、場域 {SIM.world.scenario}"
          f"（{SIM.world.map_filename}）、機器人 {', '.join(f'{r.id}({r.behavior})' for r in SIM.robots.values())}"
          f"{'（no-ros）' if args.no_ros else ''}", flush=True)
    try:
        if bus:
            bus.spin()
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()


if __name__ == "__main__":
    main()
