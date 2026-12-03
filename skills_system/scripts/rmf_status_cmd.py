"""rmf_status：調度系統的現況（唯讀，都走 web_console 的 RESTful API／WebSocket；不改任何東西）。

  rmf_status [工作包或工作項]          工作包的進度：WebSocket /api/ws 的一幀快照（"orchestrtor" 鍵＝工作包；其餘＝distribute 的佇列、機器人、
                                       事件；欄位同 msg_codec.py），站點以 /api/topology 寫成名稱（沒有名稱寫 id）。
  rmf_status [工作包] --watch 秒        一段時間的變化：每個工作包（狀態／第幾站／第幾輪／機器人）、每個工作項（在 distribute 的哪個佇列）、
                                       每台機器人（ONLINE／顯示狀態／自報狀態）各是一條狀態序列，用 _ros2_data_common.state_features 算出每次
                                       變遷、次數與時間占比，摘要在前；觀察提早結束（web_console 斷線、停止推送）寫在第一行。
  rmf_status --resources [機器人或站]   資源監控（GET /api/resources）已經算好的：每台在做什麼、停滯與原因、手上的工作項到哪一步、停在哪個點，
                                       每站停著誰、誰要來、誰持有、誰在排隊，交通管制區裡的車，最近的事件——照系統的欄位整理，不加自己的推論。
  rmf_status --api 路徑 [--select 欄位] [--where 欄位=值] [--limit N]
                                       其他的查詢（拓譜圖、調參、map_info、名冊、排程…）：GET /api/<路徑>，--select 選到裡面的清單或物件，
                                       --where 篩清單裡的每一筆，一筆一行。
REST 沒有的（電量在 /<機器人>/robot_state、機器人回的交握在 /<機器人>/handshake_states）用 ROS2_topic_echo。共用層見 _rmf_common.py。
parse_args(argv) 是純函式。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _rmf_common as rc   # noqa: E402
from _ros2_data_common import state_features, trim_changes   # noqa: E402

LIST_PACKAGES = 30        # 一幀最多列幾個 work package（RUNNING 一定全列）
LIST_QUEUE = 20           # 每個佇列最多列幾筆
LIST_EVENTS = 6           # 一幀列最近幾則事件（每個來源）
LIST_NEW_EVENTS = 40      # --watch 列期間新增事件的上限（最後 N 則）
LIST_UNCHANGED = 12
LIST_RM_EVENTS = 15       # --resources 列最近幾則事件
API_LIMIT, API_LIMIT_MAX = 30, 200
WHERE_VALUES = 12          # --where 篩不到時，每個欄位列出幾種值
GONE_PKG = "（從清單消失：被刪除）"
GONE_ITEM = "（離開 distribute）"
API_PATHS = ("resources", "schedule", "topology", "stations", "robots", "map_info", "tuning", "auto_dispatch", "dispatch/work_packages")
ACTIVITY = {"moving": "在動或拿著工作項", "idle": "閒著", "working": "在目標站作業", "stalled": "停滯"}
STALL = {"offline": "離線", "fail": "失敗", "safety_stopped": "安全停止", "no_progress": "走不動（30 秒沒前進 0.1 m）",
         "standby_with_item": "閒著拿著工作項、不在目標站（30 秒）"}
STAGE = {"waiting": "等站點", "authorizing": "授權中", "sent": "已送出", "confirmed": "已確認"}
BASIS = {"arrived": "到站", "docked": "對位", "staging": "預備點", "near_node": "在點上", "on_edge": "在路段上",
         "offline": "離線前的位置", "order_sent": "order 已送出", "safety_moving": "安全模式移動中"}

USAGE = (
    "用法: scripts/rmf_status_cmd.py [工作包或工作項] [--watch 秒] [--url 位址]\n"
    "      scripts/rmf_status_cmd.py --resources [機器人或站] [--url 位址]\n"
    "      scripts/rmf_status_cmd.py --api 路徑 [--select 欄位] [--where 欄位=值[,欄位=值]] [--limit N] [--url 位址]\n"
    "  不帶參數：全部工作包、distribute 佇列、機器人、最近事件的一幀快照；工作項 id 含 ::。\n"
    f"  --watch 秒（1～{rc.MAX_WATCH_SECONDS}）：持續收幀，整理這段時間每個工作包／工作項／機器人的狀態變遷。\n"
    "  --resources：資源監控（每台在做什麼、停滯與原因、工作項到哪一步、停在哪；每站的使用權與排隊；最近的事件）；帶機器人或站只看它。\n"
    f"  --api：其他的查詢，路徑是 {'、'.join(API_PATHS)}、work_packages/<工作包>；--select 用 . 分層（例如 nodes）、--where 篩清單、"
    f"--limit 最多列幾筆（預設 {API_LIMIT}，1～{API_LIMIT_MAX}）。"
)


def parse_args(argv):
    """純函式：回傳 dict（error、mode：snapshot／watch／resources／api、task_id、target、watch、api、select、where、limit、url）。"""
    pos, opts, err = rc.parse_cli(argv, values={"--watch": f"秒數（1～{rc.MAX_WATCH_SECONDS}）", "--url": "web_console 位址（例如 http://localhost:8020）",
                                                "--api": "查詢的路徑（例如 topology、tuning）", "--select": "欄位的路徑（例如 nodes）",
                                                "--where": "篩選（欄位=值，好幾個用逗號）", "--limit": f"最多列幾筆（1～{API_LIMIT_MAX}）"},
                                  flags=("--resources",), elsewhere={"--at": "site_map", "--zoom": "site_map"}, usage=USAGE)
    if err:
        return {"error": err}
    url, err = rc.resolve_url(opts.get("--url"))
    if err:
        return {"error": err}
    out = {"error": None, "mode": "snapshot", "task_id": None, "target": None, "watch": None, "api": None, "select": None, "where": [],
           "limit": API_LIMIT, "url": url}
    api_opts = [o for o in ("--select", "--where", "--limit") if o in opts]
    if "--api" in opts:
        if pos or "--resources" in opts or "--watch" in opts:
            return dict(out, error=f"[ERROR] --api 不能跟工作包、--resources、--watch 一起用（一次一種查法）。\n{USAGE}")
        path = str(opts["--api"]).strip().lstrip("/")
        path = path[4:] if path.startswith("api/") else path
        if path not in API_PATHS and not (path.startswith("work_packages/") and path.count("/") == 1 and len(path) > 14):
            return dict(out, error=f"[ERROR] --api 的路徑 {opts['--api']!r} 不在可以查的清單：{'、'.join(API_PATHS)}、work_packages/<工作包>"
                                   f"（只讀，GET）。下一步：照清單改路徑；工作包的進度用不帶參數的 rmf_status。")
        where = []
        for cond in [c.strip() for c in str(opts.get("--where") or "").split(",") if c.strip()]:
            key, eq, value = cond.partition("=")
            if not eq or not key.strip():
                return dict(out, error=f"[ERROR] --where 要寫成 欄位=值（好幾個用逗號），收到 {cond!r}。\n{USAGE}")
            where.append((key.strip(), value.strip()))
        limit = API_LIMIT
        if "--limit" in opts:
            limit, err = rc.parse_seconds(opts["--limit"], "--limit", 1, API_LIMIT_MAX)
            if err:
                return dict(out, error=err.replace("秒數", "筆數").replace("秒", "筆"))
        return dict(out, mode="api", api=path, select=(str(opts.get("--select") or "").strip() or None), where=where, limit=limit)
    if api_opts:
        return dict(out, error=f"[ERROR] {'、'.join(api_opts)} 只能跟 --api 一起用。\n{USAGE}")
    if len(pos) > 1:
        return dict(out, error=f"[ERROR] 只接受一個工作包、機器人或站，收到 {len(pos)} 個（{'、'.join(pos)}）；要看全部就不要帶。\n{USAGE}")
    if opts.get("--resources"):
        if "--watch" in opts:
            return dict(out, error=f"[ERROR] --resources 是一份快照，不能加 --watch；要看一段時間的變化用 rmf_status --watch 秒。\n{USAGE}")
        return dict(out, mode="resources", target=pos[0].strip() if pos else None)
    out["task_id"] = pos[0].strip() if pos else None
    if "--watch" in opts:
        watch, err = rc.parse_seconds(opts["--watch"], "--watch")
        if err:
            return dict(out, error=f"{err}要看一幀快照就不要加 --watch。")
        return dict(out, mode="watch", watch=watch)
    return out


# ---------------------------------------------------------------- 文字
def _station(ref, topo):
    return rc.station_text(ref, topo)


def item_text(cur, data, topo):
    """目前工作項：id、站點、狀態、在 distribute 的哪裡、機器人。"""
    if not cur:
        return "還沒派出工作項"
    label, t = rc.queue_of(data, cur.get("item_id"))
    rid = cur.get("robot_id")
    if cur.get("status") == "CONFIRMED":
        where = f"這站已由 {rid or '機器人'} 回報完成，下一個週期派下一站"
    elif label:
        where = f"distribute {rc.queue_text(label, t, data)}" + ("" if label == "processing" else "，⏳ 等待機器人" if cur.get("waiting_for_robot") else "")
    elif rid:
        where = f"distribute 已 confirm 給 {rid}（不在佇列），等 {rid} 回報完成（task_exec_fin）"
    else:
        where = "不在 distribute 佇列" + ("，⏳ 等待機器人" if cur.get("waiting_for_robot") else "")
    return f"工作項 {cur.get('item_id')} {cur.get('status')}（{where}）"


def package_line(p, data, topo):
    stations = p.get("stations") or []
    idx, total = p.get("station_index", 0) or 0, p.get("station_count") or len(stations)
    loop = f"｜循環 {p.get('loop_count') or '∞'} 輪，目前第 {(p.get('iteration') or 0) + 1} 輪" if p.get("loop") else ""
    if p.get("status") == "COMPLETED":
        progress = f"已完成（共 {p.get('iteration', 0)} 輪）"
        loop = ""
    else:
        cur = p.get("current_item") or {}
        progress = f"第 {idx + 1}/{total} 站 {_station(cur.get('station') or (stations[idx] if idx < len(stations) else '?'), topo)}，" \
                   f"{item_text(cur, data, topo)}"
    return (f"- {p.get('package_id')} {p.get('status')}：{progress}{loop}｜完成 {p.get('items_done', 0)} 項（已派 {p.get('items_total', 0)} 項）"
            f"｜路線 {route_text(stations, topo)}")


def route_text(stations, topo):
    """路線：站太多時只列前 4 站與最後 3 站（一行留在 300 字內），中間寫幾站。"""
    names = [_station(s, topo) for s in stations]
    if len(names) <= 8:
        return " → ".join(names)
    return " → ".join(names[:4]) + f" → …（中間 {len(names) - 7} 站，共 {len(names)} 站）→ " + " → ".join(names[-3:])


def robot_line(rid, info, topo):
    info = info or {}
    extra = []
    if info.get("last_task_id") not in (None, "", "None"):
        extra.append(f"手上 {info['last_task_id']}")
    if info.get("target_id"):
        extra.append(f"目標 {rc.station_text(info['target_id'], topo, True)}")
    if info.get("status") == "OFFLINE" and info.get("delay") is not None:
        extra.append(f"{info['delay']} 秒沒有心跳")
    return (f"- {rid} {info.get('status', '?')}｜顯示 {info.get('state', '?')}｜自報 {info.get('real_state') or '?'}"
            + (f"｜{'｜'.join(extra)}" if extra else ""))


def queue_lines(data, topo, only=None):
    lines = []
    for key, label in rc.QUEUES:
        entries = [t for t in data.get(key) or [] if isinstance(t, dict) and (only is None or only(t.get("id")))]
        for t in entries[:LIST_QUEUE]:
            extra = (f"已等 {t.get('age')}s" if label == "raw" else f"已在逾時區 {t.get('wait')}s（超過 recovery 秒數會回流 raw）"
                     if label == "OverPending" else f"→ {t.get('robot') or '?'}（站點 {_station(t.get('station'), topo)}）" if label == "processing"
                     else f"站點 {_station(t.get('station'), topo)}")
            lines.append(f"- {label} {t.get('id')} {extra}")
        if len(entries) > LIST_QUEUE:
            lines.append(f"- …{label} 另有 {len(entries) - LIST_QUEUE} 筆沒列出")
    return lines


def queue_counts(data):
    return "、".join(f"{label} {len(data.get(key) or [])}" for key, label in rc.QUEUES)


def event_lines(data, keyword=None):
    lines = []
    for src, evs in (("orchestrtor", ((data.get("orchestrtor") or {}).get("events") or [])), ("distribute", data.get("events") or [])):
        evs = [e for e in evs if keyword is None or keyword in str(e)]
        lines += [f"- {src}：{e}" for e in evs[-LIST_EVENTS:]]
    return lines


# ---------------------------------------------------------------- 一幀快照
def render_all(data, topo):
    pk = rc.packages(data)
    running = [p for p in pk if p.get("status") == "RUNNING"]
    others = sorted((p for p in pk if p.get("status") != "RUNNING"), key=lambda p: -(p.get("updated_at") or 0))
    shown = running + others[:max(0, LIST_PACKAGES - len(running))]
    hidden = len(pk) - len(shown)
    robots = data.get("robots") or {}
    online = sum(1 for r in robots.values() if (r or {}).get("status") == "ONLINE")
    by_status = {}
    for p in pk:
        by_status[p.get("status")] = by_status.get(p.get("status"), 0) + 1
    st_text = "、".join(f"{k} {v}" for k, v in sorted(by_status.items(), key=lambda kv: kv[0] != "RUNNING")) or "沒有"
    head = (f"[PASS] 目前狀態：work package {len(pk)} 個（{st_text}）"
            + (f"，列出 {len(shown)} 個（RUNNING 全列，另有 {hidden} 個已完成的沒列）" if hidden else "")
            + f"；distribute {queue_counts(data)}；機器人 {len(robots)} 台（ONLINE {online}）")
    lines = [head, f"## work package（{len(pk)} 個：{st_text}）"]
    if not rc.orchestrtor_alive(data):
        lines.append("- orchestrtor 沒有回報過狀態（step_counter 0）：orchestrtor 可能沒在跑，或 web_console 剛啟動。")
    lines += [package_line(p, data, topo) for p in shown]
    if hidden:
        lines.append(f"- …另有 {hidden} 個已完成（COMPLETED）的沒列出：帶 task_id 看單一個")
    lines.append(f"## distribute 佇列（{queue_counts(data)}；狀態 {data.get('state', '?')}）")
    if not rc.distribute_alive(data):
        lines.append("- distribute 沒有回報過狀態（step_counter 0）：distribute 可能沒在跑。")
    lines += queue_lines(data, topo) or ["- 四個佇列都是空的"]
    lines.append(f"## 機器人（{len(robots)} 台：ONLINE {online}、OFFLINE {len(robots) - online}）")
    lines += [robot_line(rid, info, topo) for rid, info in sorted(robots.items())] or ["- 快照裡沒有機器人"]
    if robots:
        lines.append(rc.BATTERY_NOTE)
    ev = event_lines(data)
    if ev:
        lines.append(f"## 最近事件（每個來源最後 {LIST_EVENTS} 則）")
        lines += ev
    return "\n".join(lines)


def _package_robots(data, p):
    rids = set()
    cur = p.get("current_item") or {}
    if cur.get("robot_id"):
        rids.add(cur["robot_id"])
    for t in data.get("processing_tasks") or []:
        if str(t.get("id", "")).startswith(f"{p.get('package_id')}::") and t.get("robot"):
            rids.add(t["robot"])
    return rids


def render_one(data, topo, task_id):
    pk = rc.packages(data)
    if "::" in task_id:                                   # 工作項 id
        label, t = rc.queue_of(data, task_id)
        owner = rc.item_package(data, task_id)
        pid = task_id.split("::", 1)[0]
        parent = rc.find_package(data, pid)
        if not label and not owner:
            close = rc.close_matches(task_id, rc.item_ids(data) + [(p.get("current_item") or {}).get("item_id") for p in pk])
            return (f"[ERROR] 找不到工作項 {task_id}：不在 distribute 的任何佇列，也不是任何 work package 目前的工作項"
                    + (f"（相近的：{'、'.join(close)}）" if close else "")
                    + (f"；它所屬的 {pid} 目前是 {parent.get('status')}、目前的工作項是 {(parent.get('current_item') or {}).get('item_id')}"
                       if parent else "")
                    + "。下一步：工作項 id 會隨站點推進改變，用 rmf_status <工作包> 查目前的。")
        where = f"distribute {rc.queue_text(label, t, data)}" if label else "已離開 distribute（distribute 已 confirm 給機器人，orchestrtor 在等它的 task_exec_fin）"
        lines = [f"[PASS] 工作項 {task_id}：{where}" + (f"；是 {owner.get('package_id')}（{owner.get('status')}）目前的工作項" if owner else
                                                      f"；不是 {pid} 目前的工作項（已經是舊的一站）" if parent else "")]
        if owner:
            lines += ["## 所屬的 work package", package_line(owner, data, topo)]
        return "\n".join(lines)
    p = rc.find_package(data, task_id)
    related = lambda i: str(i or "").startswith(f"{task_id}::")   # noqa: E731
    if not p:
        close = rc.close_matches(task_id, [x.get("package_id") for x in pk])
        stray = queue_lines(data, topo, only=related)
        return (f"[ERROR] orchestrtor 的清單裡沒有 work package {task_id}"
                + (f"（相近的：{'、'.join(close)}）" if close else "")
                + f"：可能還沒送達、已被刪除（刪除後就從清單消失），或 id 打錯；目前清單 {len(pk)} 個"
                + (f"：{'、'.join(str(x.get('package_id')) for x in pk[:15])}{'…' if len(pk) > 15 else ''}" if pk else "")
                + ("" if rc.orchestrtor_alive(data) else "（orchestrtor 沒有回報過狀態，可能沒在跑）")
                + "。下一步：用不帶參數的 rmf_status 看全部的 id。"
                + (f"\ndistribute 裡還有它的工作項（工作包刪除後，已送出的那一站還在 distribute）：\n" + "\n".join(stray) if stray else ""))
    cur = p.get("current_item") or {}
    lines = [f"[PASS] work package {task_id}：{p.get('status')}" +
             ("" if p.get("status") == "COMPLETED" else
              f"，第 {(p.get('station_index') or 0) + 1}/{p.get('station_count')} 站 {_station(cur.get('station'), topo)}，{item_text(cur, data, topo)}"),
             f"## {task_id}", package_line(p, data, topo)]
    robots = data.get("robots") or {}
    for rid in sorted(_package_robots(data, p)):
        lines.append(robot_line(rid, robots.get(rid), topo))
    q = queue_lines(data, topo, only=related)
    lines.append(f"## distribute 佇列裡 {task_id} 的工作項（{len(q)} 筆）")
    lines += q or ["- 沒有（目前的工作項不在 distribute：還沒派出、或已 confirm 給機器人）"]
    ev = event_lines(data, keyword=task_id)
    if ev:
        lines.append(f"## 最近提到 {task_id} 的事件")
        lines += ev
    return "\n".join(lines)


# ---------------------------------------------------------------- 一段時間的變化
def pkg_state(p, topo):
    if p.get("status") == "COMPLETED":
        return f"COMPLETED（共 {p.get('iteration', 0)} 輪）"
    cur = p.get("current_item") or {}
    idx = (p.get("station_index") or 0) + 1
    s = f"{p.get('status')} 第{idx}/{p.get('station_count')}站 {_station(cur.get('station'), topo)}"
    if p.get("loop"):
        s += f" 第{(p.get('iteration') or 0) + 1}輪"
    if cur.get("status") == "CONFIRMED":
        s += " 這站已完成"
    elif cur.get("robot_id"):
        s += f" {cur['robot_id']}"
    elif cur.get("waiting_for_robot"):
        s += " ⏳等待機器人"
    return s


def robot_state(info):
    info = info or {}
    return f"{info.get('status', '?')} {info.get('state', '?')} 自報{info.get('real_state') or '?'}"


class Series:
    """每個對象的 (t_ns, 值)；只記改變的那一刻（占比照樣算得對）。"""

    def __init__(self):
        self.points, self.first_t, self.last, self.t_start = {}, {}, {}, None

    def put(self, key, t_ns, value):
        if self.t_start is None:
            self.t_start = t_ns
        if self.last.get(key) != value:
            self.points.setdefault(key, []).append((t_ns, value))
            self.first_t.setdefault(key, t_ns)
            self.last[key] = value

    def late(self, key):
        """觀察開始之後才出現的對象：回傳出現的時間（奈秒），否則 0。"""
        t = self.first_t.get(key, 0)
        return t if self.t_start is not None and t > self.t_start else 0


def _features(series, end_ns):
    out = {}
    for key, pts in series.points.items():
        out[key] = trim_changes(state_features(pts, end_ns))
    return out


def _block(n, key, f, late):
    lines = [f"--- #{n} {key}：變化 {f['transition_count']} 次（首 {f['first']} → 末 {f['last']}）"
             + (f"｜觀察開始後才出現（{rc.fmt_s(late / 1e9)}）" if late else "")]
    shown = f["transitions"]
    total = f["transition_count"]
    for i, tr in enumerate(shown):
        if total > len(shown) and i == len(shown) - 10:
            lines.append(f"  …中間 {total - len(shown)} 次省略（只列前 {len(shown) - 10} 次與最後 10 次）")
        lines.append(f"  {rc.fmt_s(tr['t_ns'] / 1e9)} {tr['from']} → {tr['to']}")
    share = "、".join(f"{v} {round(p * 100)}%" for v, p in f["time_share"][:4])
    lines.append(f"  時間占比：{share}")
    return lines


def _section(title, feats, series, unchanged_label):
    changed = [(k, f) for k, f in feats.items() if f["transition_count"] or series.late(k)]
    keys = {k for k, _ in changed}
    still = [k for k in feats if k not in keys]
    lines = [f"## {title}（{len(changed)} 個有變化" + (f"、{len(still)} 個沒變" if still else "") + "）"]
    order = sorted(changed, key=lambda kf: series.late(kf[0]) or (kf[1]["transitions"][0]["t_ns"] if kf[1]["transitions"] else 0))
    for n, (k, f) in enumerate(order, 1):
        lines += _block(n, k, f, series.late(k))
    if still:
        lines.append(f"- {unchanged_label}：" + "、".join(f"{k}（{feats[k]['last']}）" for k in still[:LIST_UNCHANGED])
                     + (f"…另有 {len(still) - LIST_UNCHANGED} 個" if len(still) > LIST_UNCHANGED else ""))
    if not feats:
        lines.append("- 觀察期間沒有")
    return lines, len(changed)


def watch_mode(base, seconds, task_id):
    pk_s, it_s, rb_s = Series(), Series(), Series()
    seen_events, new_events = set(), []
    first = last = topo = None
    related_robots = set()
    t = 0.0
    try:
        with rc.WsStream(base) as ws:              # 先連上（web_console 有問題時最快知道），再拿拓譜圖
            topo, _ = rc.fetch_topology(base)
            for t, data in ws.frames(duration=seconds):
                tn = int(t * 1e9)
                if first is None:
                    first = data
                last = data
                pids = set()
                for p in rc.packages(data):
                    pid = p.get("package_id")
                    if task_id and pid != task_id:
                        continue
                    pids.add(pid)
                    pk_s.put(pid, tn, pkg_state(p, topo))
                    related_robots |= _package_robots(data, p)
                for pid in list(pk_s.last):
                    if pid not in pids:
                        pk_s.put(pid, tn, GONE_PKG)
                present = set()
                for key, label in rc.QUEUES:
                    for e in data.get(key) or []:
                        iid = e.get("id") if isinstance(e, dict) else None
                        if not iid or (task_id and not str(iid).startswith(f"{task_id}::")):
                            continue
                        present.add(iid)
                        it_s.put(iid, tn, f"processing→{e.get('robot') or '?'}" if label == "processing" else label)
                        if task_id and label == "processing" and e.get("robot"):
                            related_robots.add(e["robot"])
                for iid in list(it_s.last):
                    if iid not in present:
                        it_s.put(iid, tn, GONE_ITEM)
                for rid, info in (data.get("robots") or {}).items():
                    rb_s.put(rid, tn, robot_state(info))
                for src, evs in (("orchestrtor", (data.get("orchestrtor") or {}).get("events") or []), ("distribute", data.get("events") or [])):
                    for e in evs:
                        if e in seen_events:
                            continue
                        seen_events.add(e)
                        if data is not first and (not task_id or task_id in str(e)):
                            new_events.append((t, src, e))
            frames, pings, end_text, span = ws.count, ws.pings, ws.end_text(), ws.elapsed
    except rc._WsError as e:
        return str(e)
    end_ns = int(t * 1e9)
    if task_id and not pk_s.points and not it_s.points:
        pk = rc.packages(last)
        close = rc.close_matches(task_id, [x.get("package_id") for x in pk])
        return (f"[ERROR] 觀察 {span:.1f} 秒（{frames} 幀），orchestrtor 的清單與 distribute 佇列裡一直沒有 {task_id}"
                + (f"（相近的：{'、'.join(close)}）" if close else "")
                + f"。目前清單 {len(pk)} 個：{'、'.join(str(x.get('package_id')) for x in pk[:15]) or '（空的）'}。"
                + "下一步：確認 id（不帶參數的 rmf_status 看全部）；工作包剛送出就先等幾秒再看。")
    if task_id:                                    # 只留這個工作包相關的機器人
        for rid in list(rb_s.points):
            if rid not in related_robots:
                rb_s.points.pop(rid)
    pf, itf, rf = _features(pk_s, end_ns), _features(it_s, end_ns), _features(rb_s, end_ns)
    sec_p, n_p = _section("work package 的變化", pf, pk_s, "沒有變化")
    sec_i, n_i = _section("工作項（distribute 佇列）的變化", itf, it_s, "一直在同一個佇列")
    sec_r, n_r = _section("機器人的變化", rf, rb_s, "沒有變化")
    scope = f"{task_id}：" if task_id else ""
    counts = f"work package 有變化 {n_p} 個、工作項 {n_i} 個、機器人 {n_r} 台；期間新增事件 {len(new_events)} 則"
    if end_text:
        head = (f"[PASS] ⚠️ 只觀察到 {span:.1f} 秒就中斷（要求 {seconds} 秒；{end_text}），以下是中斷前 {frames} 幀的整理：{scope}{counts}\n"
                f"下一步：再執行一次 rmf_status{' ' + task_id if task_id else ''} --watch {seconds} 接著看；一直中斷就請使用者檢查 web_console。")
    else:
        head = (f"[PASS] 觀察 {span:.1f} 秒（要求 {seconds} 秒，收到 {frames} 幀；時間＝距觀察開始的秒數）：{scope}{counts}"
                + (f"（web_console ping {pings} 次，都已回應）" if pings else ""))
    lines = [head, f"## 結束時（{rc.fmt_s(t)}）"]
    final_pk = [p for p in rc.packages(last) if not task_id or p.get("package_id") == task_id]
    lines += [package_line(p, last, topo) for p in final_pk[:LIST_PACKAGES]] or [f"- 沒有 work package{'（' + task_id + ' 已不在清單）' if task_id else ''}"]
    if len(final_pk) > LIST_PACKAGES:
        lines.append(f"- …另有 {len(final_pk) - LIST_PACKAGES} 個沒列出")
    lines.append(f"- distribute：{queue_counts(last)}")
    lines += sec_p + sec_i + sec_r
    if new_events:
        shown = new_events[-LIST_NEW_EVENTS:]
        lines.append(f"## 期間新增的事件（{len(new_events)} 則" + (f"，列最後 {len(shown)} 則" if len(shown) < len(new_events) else "") + "）")
        lines += [f"- {rc.fmt_s(tt)} {src}：{e}" for tt, src, e in shown]
    return "\n".join(lines)


# ---------------------------------------------------------------- 資源監控（GET /api/resources）
def _ago(stamp, then):
    return f"{max(0.0, stamp - then):.0f} 秒" if then else "—"


def _resource_name(rid, topo, areas):
    """事件與佔用的 resource_id → 站名（點 id）、交通管制區的名稱、路段「a→b」。"""
    if not rid:
        return ""
    zone = next((a for a in areas if a.get("area_id") == rid), None)
    if zone is not None:
        return zone.get("name") or f"區域 {rid}"
    if "->" in rid:
        a, b = rid.split("->", 1)
        return f"{rc.station_text(a, topo, True)}→{rc.station_text(b, topo, True)}"
    return rc.station_text(rid, topo, True)


def _robot_row(r, occ, stamp, topo, areas):
    parts = [f"{ACTIVITY.get(r['activity'], r['activity'] or '沒有資料')}（{r['activity'] or '—'}）" if r.get("seen") else "從沒收到它的狀態"]
    if r.get("stall_reason"):
        parts.append(f"停滯：{STALL.get(r['stall_reason'], r['stall_reason'])}，{_ago(stamp, r.get('stalled_since'))}"
                     + ("，BLOCKED（沒有人處理）" if r.get("blocked") else ""))
    if r.get("seen"):
        parts.append(f"自報 {r.get('state') or '?'}｜{'在線' if r.get('online') else '離線'}")
    if r.get("item_id"):
        parts.append(f"手上 {r['item_id']}（{STAGE.get(r['item_stage'], r['item_stage'] or '還沒申請')}，目標 "
                     f"{rc.station_text(r.get('target_station'), topo, True)}）")
    if occ:
        parts.append(f"位置 {_resource_name(occ['resource_id'], topo, areas)}（{BASIS.get(occ['basis'], occ['basis'])}，{_ago(stamp, occ.get('since'))}）")
    for key, text in (("waiting", "在等待位停著"), ("is_charging", "充電中")):
        if r.get(key):
            parts.append(text)
    if r.get("reserved_for"):
        parts.append(f"保留給工作包 {r['reserved_for']}")
    return f"- {r['robot_id']}：" + "｜".join(parts)


def _station_row(st, item_robot, topo):
    queue = "、".join(f"{n}. {iid}（{item_robot.get(iid) or '還沒配車'}）" for n, iid in enumerate(st["queue"], start=1)) or "—"
    granted = "、".join(f"{iid}（{item_robot.get(iid) or '還沒配車'}）" for iid in st["granted"]) or "—"
    return (f"- {rc.station_text(st['station_id'], topo, True)}（id {st['station_id']}）：停著 {'、'.join(st['occupants']) or '—'}｜"
            f"要來 {'、'.join(st['users']) or '—'}｜持有使用權 {granted}｜排隊 {queue}")


def _event_row(e, stamp, topo, areas):
    who = [x for x in [e.get("robot_id")] if x]
    others = [x for x in e.get("robots") or [] if x not in who]
    return (f"- {_ago(stamp, e.get('stamp'))}前 {e.get('code')}" + (f" {_resource_name(e.get('resource_id'), topo, areas)}" if e.get("resource_id") else "")
            + (f"｜{'、'.join(who)}" if who else "") + (f"｜相關的車 {'、'.join(others)}" if others else "")
            + (f"｜{e['detail']}" if e.get("detail") else ""))


def resources_mode(base, target):
    status, data, err = rc.http_json("GET", base, "/api/resources")
    if err:
        return err
    if not isinstance(data, dict) or "available" not in data:
        return (f"[ERROR] /api/resources 的回應不像資源監控（{rc.clip(json.dumps(data, ensure_ascii=False), 120)}）：web_console 的版本可能太舊，"
                f"或位址不是 web_console。下一步：確認 --url；看工作包的進度用不帶參數的 rmf_status。")
    if not data["available"]:
        return ("[PASS] 資源監控還沒有資料（available false：web_console 啟動之後還沒收到 resource_monitor 的狀態）。下一步：稍等幾秒再看；"
                "一直沒有就請使用者確認 resource_monitor 節點有在跑。")
    topo, _ = rc.fetch_topology(base)
    stamp, areas = data.get("stamp") or 0.0, data.get("areas") or []
    robots, stations, events = data.get("robots") or [], data.get("stations") or [], data.get("events") or []
    occ = {}
    for o in data.get("occupancies") or []:
        occ.setdefault(o["robot_id"], o)
    item_robot = {i["item_id"]: i.get("robot_id") for i in data.get("items") or []}
    busy = [s for s in stations if s["occupants"] or s["users"] or s["granted"] or s["queue"]]
    scope = ""
    if target:
        ids = [r["robot_id"] for r in robots]
        node = rc.node_by_ref(target, topo) if topo else None
        sid = node["sid"] if node else target
        if target in ids:
            scope = target
            robots = [r for r in robots if r["robot_id"] == target]
            busy = [s for s in stations if target in s["occupants"] or target in s["users"]
                    or any(item_robot.get(i) == target for i in s["granted"] + s["queue"])]
            events = [e for e in events if e.get("robot_id") == target or target in (e.get("robots") or [])]
            areas = [a for a in areas if target in a.get("robots", [])]
        elif any(s["station_id"] == sid for s in stations):
            st = next(s for s in stations if s["station_id"] == sid)
            scope = rc.station_text(sid, topo, True)
            related = set(st["occupants"]) | set(st["users"]) | {item_robot.get(i) for i in st["granted"] + st["queue"]}
            robots = [r for r in robots if r["robot_id"] in related]
            busy = [st]
            events = [e for e in events if e.get("resource_id") == sid]
            areas = []
        else:
            close = rc.close_matches(target, ids + [s["name"] for s in stations if s["name"]])
            return (f"[ERROR] 資源監控裡沒有機器人或站點「{target}」" + (f"（相近的：{'、'.join(close)}）" if close else "")
                    + f"。機器人：{'、'.join(ids) or '（沒有）'}。下一步：改用名冊上的機器人 id、站名或站的 id；不帶參數看全部。")
    count = {}
    for r in robots:
        count[r["activity"] or "沒有資料"] = count.get(r["activity"] or "沒有資料", 0) + 1
    summary = "、".join(f"{ACTIVITY.get(k, k)} {v}" for k, v in sorted(count.items())) or "沒有"
    lines = [f"[PASS] 資源監控（{data.get('age_sec')} 秒前的快照）" + (f"：只看 {scope}" if scope else "")
             + f"：機器人 {len(robots)} 台（{summary}）；有車停著、要來、持有或排隊的站 {len(busy)} 個；事件 {len(events)} 則",
             f"## 機器人（{len(robots)} 台）"]
    lines += [_robot_row(r, occ.get(r["robot_id"]), stamp, topo, areas) for r in robots] or ["- 沒有"]
    lines.append(f"## 站點（有車停著、要來、持有使用權或排隊的，{len(busy)} 個）")
    lines += [_station_row(s, item_robot, topo) for s in busy] or ["- 都沒有"]
    crowded = [a for a in areas if a.get("robots")]
    if crowded:
        lines.append("## 交通管制區（有車的）")
        lines += [f"- {a.get('name') or a.get('area_id')}（容量 {a.get('capacity')}）：{'、'.join(a['robots'])}" for a in crowded]
    lines.append(f"## 最近的事件（新的在前，列 {min(len(events), LIST_RM_EVENTS)} 則" + (f"，另有 {len(events) - LIST_RM_EVENTS} 則" if len(events) > LIST_RM_EVENTS else "") + "）")
    lines += [_event_row(e, stamp, topo, areas) for e in events[:LIST_RM_EVENTS]] or ["- 沒有"]
    return "\n".join(lines)


# ---------------------------------------------------------------- 其他的查詢（GET /api/<路徑>）
def _as_text(value):
    """--where 比對與列值用的寫法：字串照原樣，其他照 JSON（true、false、null、數字）。"""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def api_mode(base, path, select, where, limit):
    status, data, err = rc.http_json("GET", base, f"/api/{path}")
    if err:
        return err
    node, trail = data, []
    for key in [k for k in (select or "").split(".") if k]:
        if isinstance(node, dict) and key in node:
            node = node[key]
        elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
            node = node[int(key)]
        else:
            keys = list(node) if isinstance(node, dict) else f"清單（{len(node)} 筆，用數字選一筆）" if isinstance(node, list) else "（不是物件）"
            return (f"[ERROR] /api/{path} 的 {'.'.join(trail) or '最上層'} 沒有「{key}」：有的是 {keys if isinstance(keys, str) else '、'.join(map(str, keys))}。"
                    f"下一步：照這些名稱改 --select。")
        trail.append(key)
    where_text = "，".join(f"{k}={v}" for k, v in where)
    label = f"GET /api/{path}" + (f"（{select}）" if select else "")
    if isinstance(node, list):
        rows = node
        if where:
            dicts = [r for r in node if isinstance(r, dict)]
            missing = [k for k, _ in where if not any(k in r for r in dicts)]
            if missing:
                fields = sorted({str(k) for r in dicts for k in r})
                return (f"[ERROR] {label} 的每一筆都沒有欄位「{'、'.join(missing)}」：有的是 {'、'.join(fields) or '（清單裡不是物件）'}。"
                        f"下一步：照這些名稱改 --where。")
            rows = [r for r in dicts if all(_as_text(r.get(k)) == v or str(r.get(k)) == v for k, v in where)]
            if not rows:
                lines = [f"[PASS] {label}：照 {where_text} 篩過沒有符合的（原本 {len(node)} 筆）"]
                for k, _ in where:
                    seen = list(dict.fromkeys(_as_text(r.get(k)) for r in dicts))
                    lines.append(f"- {k} 的值有：{'、'.join(seen[:WHERE_VALUES])}" + (f"…（共 {len(seen)} 種）" if len(seen) > WHERE_VALUES else ""))
                return "\n".join(lines)
        shown = rows[:limit]
        head = (f"[PASS] {label}：{len(rows)} 筆" + (f"（照 {where_text} 篩過，原本 {len(node)} 筆）" if where else "")
                + (f"，列前 {len(shown)} 筆（--limit 調整）" if len(rows) > len(shown) else "") + "；一筆一行")
        return "\n".join([head] + [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in shown])
    if where:
        return f"[ERROR] --where 只能篩清單，{label} 是{'物件' if isinstance(node, dict) else '單一的值'}。下一步：先用 --select 選到裡面的清單。"
    if isinstance(node, dict):
        lines = [f"[PASS] {label}：物件，{len(node)} 個欄位（清單與物件只寫筆數，用 --select 看裡面）"]
        for k, v in node.items():
            if isinstance(v, list):
                lines.append(f"- {k}：清單 {len(v)} 筆")
            elif isinstance(v, dict):
                lines.append(f"- {k}：物件（{'、'.join(map(str, list(v)[:8]))}{'…' if len(v) > 8 else ''}）")
            else:
                lines.append(f"- {k}：{json.dumps(v, ensure_ascii=False)}")
        return "\n".join(lines)
    return f"[PASS] {label}：{json.dumps(node, ensure_ascii=False)}"


def main(argv):
    p = parse_args(argv)
    if p["error"]:
        return p["error"]
    if p["mode"] == "api":
        return api_mode(p["url"], p["api"], p["select"], p["where"], p["limit"])
    if p["mode"] == "resources":
        return resources_mode(p["url"], p["target"])
    if p["mode"] == "watch":
        return watch_mode(p["url"], p["watch"], p["task_id"])
    data, err = rc.ws_read_json(p["url"])      # 先讀快照：web_console 有問題時最快知道（6 秒）
    if err:
        return err
    topo, _ = rc.fetch_topology(p["url"])     # 拿不到拓譜圖就只顯示代號
    if p["task_id"]:
        return render_one(data, topo, p["task_id"])
    return render_all(data, topo)


if __name__ == "__main__":
    try:
        print(main(sys.argv[1:]))
    except Exception as e:      # noqa: BLE001
        print(f"[ERROR] rmf_status 未預期的例外：{type(e).__name__}: {e}")
        sys.exit(1)
