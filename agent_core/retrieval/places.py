"""位置（通用的零件；規劃書第 13 節、框架討論紀錄第 5 節〈st3p〉）：導航拓樸＋即時狀態 → 每一台車在哪、那裡是什麼、在哪一區、
附近的禁行區、手上的工作（兩站之間保留給哪一包）——結構化的事實與一句固定的話。

系統排好了每一台幾點到哪一點時（讀法檔 moving 的 steps），另外算這一台還要幾秒到要去的那一點（eta；框架討論紀錄〈再確認〉）。
系統另外記每一個可以占的點（站）給了誰、誰在排隊時（讀法檔 spots；可以沒有），spot 讀出這一點現在的事實（待辦 #138）。

讀法檔（skills_system/<領域>/<服務>.service.json）的 places 一節寫各欄位叫什麼、要說哪些屬性；欄位的名稱與值的說法照系統的字典
（topology 那一節：「幾何:欄位」→ 中文名稱、型別、值的說法、指到哪一種；從系統自己的欄位表產生）。這裡沒有任何系統的名稱，
只吃已經讀到的資料（網頁的回應），不連線。位置照這個順序判：還沒收過回報 → 定位不到 → 占著點 → 占著路段 → 在走的路段（到了沒）→
沒有位置的資料。
第一段（一台車、一個時間點）不說「在等什麼」（第二段）、不說狀態字。"""
import json
import re

from agent_core.retrieval import geometry

# 讀法檔 places 每一節要有的鍵：值是欄位名（字）；LISTS 是名稱的清單、NEAR 是 {區域種類: 公尺}（state.age 是狀態記憶 livestate.py 用的）
NEED = {
    "topology": ("get", "points", "edges", "zones", "id", "name", "x", "y", "ends", "ring", "kind", "fields", "key", "value",
                 "point", "zone"),
    "state": ("get", "robots", "robot", "seen", "online", "unlocated", "nearest", "nearest_m", "package", "target", "occupancies",
              "occupant", "occupied", "resource", "confirmed", "at_point", "at_edge", "areas", "area", "inside", "reserved", "age"),
    "moving": ("get", "robots", "robot", "under", "edge", "arrived", "steps", "step", "step_point", "step_in", "clock", "clock_unit"),
    "say": ("sep", "point", "zone", "inside", "near", "package"),
}
SPOTS = ("rows", "id", "here", "granted", "queue", "capacity", "jobs", "job", "job_robot", "job_package", "charging")     # spots 一節（可以整節沒有）：哪一個清單、
# 點的編號、停著的車、給了哪幾個工作、排隊的工作、容量；工作的清單、編號、配到的車、哪一包；那一台在不在充電（capacity、charging 系統沒有就寫空的）
LISTS = {("topology", "ends"), ("say", "point"), ("say", "zone"), ("say", "inside")}
OPTIONAL = {("moving", "under"),       # 空字串：在走的路段直接寫在那一台的那一筆上
            ("moving", "steps"),       # 空字串：系統沒有排每一步幾點到（不說還要多久）；有的話下面幾個也要寫
            ("moving", "step"), ("moving", "step_in"), ("moving", "clock"), ("moving", "clock_unit"),
            ("moving", "step_point"),  # 空字串：每一步的編號就是點的編號，前面沒有加字
            ("state", "seen"),         # 空字串：系統沒有「收過回報沒」這一欄（名冊上有、從沒回報過的車分不出來）
            ("state", "reserved"),     # 空字串：系統沒有「車保留給哪一包」這一欄（兩站之間只能說手上沒有工作）
            ("state", "age")}          # 空字串：系統沒有「這份資料多舊（秒）」這一欄（狀態記憶當成讀到的那一刻的資料）


def load(path):
    """讀法檔的 places 一節 → (設定, [寫錯的])；沒有這一節時 (None, [])，寫錯了 (None, [問題])。"""
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f).get("places")
    except (OSError, ValueError, AttributeError) as e:
        return None, [f"讀法檔讀不到：{e}"]
    if cfg is None:
        return None, []
    problems = []
    for part, keys in NEED.items():
        sec = cfg.get(part) if isinstance(cfg, dict) else None
        if not isinstance(sec, dict):
            problems.append(f"places 少了 {part}")
            continue
        for key in keys:
            value = sec.get(key)
            if (part, key) in LISTS:
                ok = isinstance(value, list) and value and all(isinstance(x, str) and x for x in value)
                ok = ok and (len(value) == 2 if key == "ends" else True)
            elif part == "say" and key == "near":
                ok = isinstance(value, dict) and all(isinstance(k, str) and k and isinstance(m, (int, float))
                                                     and not isinstance(m, bool) and m > 0 for k, m in value.items())
            else:
                ok = isinstance(value, str) and (value or (part, key) in OPTIONAL)
            if not ok:
                problems.append(f"places.{part}.{key} 沒寫或寫錯")
    spots = cfg.get("spots") if isinstance(cfg, dict) else None
    if spots is not None:
        problems += [f"places.spots.{k} 沒寫或寫錯" for k in SPOTS if not isinstance(spots, dict) or not isinstance(spots.get(k), str) or not (spots[k] or k in ("capacity", "charging"))]
    mv = (cfg.get("moving") if isinstance(cfg, dict) else None) or {}
    if not problems and mv["steps"] and not (mv["step"] and mv["step_in"] and mv["clock"] and mv["clock_unit"] in ("s", "ms")):
        problems.append("places.moving 寫了 steps（每一步幾點到），step、step_in、clock 也要寫、clock_unit 要是 s 或 ms")
    return (None if problems else cfg), problems


def _short(label):
    """「名稱（括號）」→ (名稱, 括號裡的)：欄位名稱的括號是單位，值的說法的括號是給編輯地圖的人的補充，句子裡不說。"""
    m = re.fullmatch(r"(.+?)（([^（）]*)）", label or "")
    return (m.group(1), m.group(2)) if m else (label or "", "")


def _number(v):
    return f"{v:g}" if isinstance(v, float) else str(v)


class _Map:
    """一份拓樸：點（座標、名字、屬性）、路段（兩端）、區域（種類、外框、屬性），編號一律當字。"""

    def __init__(self, cfg, words, topo):
        t, say = cfg["topology"], cfg["say"]
        self.cfg, self.words, self.problems = cfg, words or {}, []
        self.points = {str(p.get(t["id"])): p for p in topo.get(t["points"]) or []}
        a, b = t["ends"]
        self.edges = {frozenset((str(e.get(a)), str(e.get(b)))) for e in topo.get(t["edges"]) or []}
        self.zones = {str(z.get(t["id"])): z for z in topo.get(t["zones"]) or []}
        self.sep = say["sep"]

    def attrs(self, obj):
        t = self.cfg["topology"]
        return {r.get(t["key"]): r.get(t["value"]) for r in obj.get(t["fields"]) or [] if isinstance(r, dict)}

    def name(self, pid):
        return str((self.points.get(pid) or {}).get(self.cfg["topology"]["name"]) or "")

    def point(self, pid):
        """「N 號點「名字」」：名字是空的不寫。"""
        name = self.name(pid)
        return f"{pid} 號點" + (f"「{name}」" if name else "")

    def kind_word(self, kind):
        """區域種類的說法（字典的「區域:種類欄位」）。"""
        entry = self.words.get(f"{self.cfg['topology']['zone']}:{self.cfg['topology']['kind']}") or {}
        said = (entry.get("values") or {}).get(str(kind))
        if said is None:
            self.problems.append(f"字典沒有區域種類 {kind} 的說法")
            return str(kind)
        return _short(said)[0]

    def say(self, geometry_name, key, value):
        """一個屬性 → 一小段話（照字典的型別）；沒有值的不說。"""
        if value in (None, "", [], {}) or value is False:
            return None
        entry = self.words.get(f"{geometry_name}:{key}")
        if entry is None:
            self.problems.append(f"字典沒有 {geometry_name}:{key}")
            return f"{key}：{value}"
        label, unit = _short(entry.get("label") or key)
        kind = entry.get("type")
        if kind == "enum":
            said = (entry.get("values") or {}).get(str(value))
            if said is None:
                self.problems.append(f"字典沒有 {geometry_name}:{key} 的值 {value} 的說法")
                return str(value)
            return _short(said)[0]
        if kind in ("int", "number") and not isinstance(value, bool):
            return f"{label} {_number(value)}" + (f" {unit}" if unit else "")
        if entry.get("ref") == self.cfg["topology"]["point"] and isinstance(value, list):
            return f"{label} " + "、".join(self.point(str(v)) for v in value)
        if value is True:
            return label
        return f"{label}：{value}"

    def described(self, pid):
        """「N 號點「名字」（屬性，…）」：要說的屬性照讀法檔 say.point。"""
        t = self.cfg["topology"]
        props = self.attrs(self.points[pid])
        parts = [x for x in (self.say(t["point"], k, props.get(k)) for k in self.cfg["say"]["point"]) if x]
        return self.point(pid) + (f"（{'，'.join(parts)}）" if parts else "")

    def edge(self, text):
        """「a<sep>b」→ (a, b)：兩端都是拓樸上的點、拓樸上有這一段路（哪個方向都算）才算；不然 None。"""
        a, sep, b = str(text or "").partition(self.sep)
        if not sep or a not in self.points or b not in self.points or frozenset((a, b)) not in self.edges:
            if text:
                self.problems.append(f"路段 {text} 不在拓樸上")
            return None
        return a, b


def _where(m, robot, mine, move):
    """位置：{kind, at｜from、to, confirmed, m}。kind：unseen、unlocated、point、stopped_edge、arrived、on_edge、none。"""
    s, mv = m.cfg["state"], m.cfg["moving"]
    if s["seen"] and robot.get(s["seen"]) is False:
        return {"kind": "unseen"}
    if robot.get(s["unlocated"]):
        near = str(robot.get(s["nearest"]) or "")
        if near and near not in m.points:
            m.problems.append(f"最近的點 {near} 不在拓樸上")
        return {"kind": "unlocated", "at": near if near in m.points else None, "m": robot.get(s["nearest_m"])}
    for o in mine:
        if o.get(s["occupied"]) == s["at_point"]:
            pid = str(o.get(s["resource"]))
            if pid in m.points:
                return {"kind": "point", "at": pid, "confirmed": o.get(s["confirmed"]) is not False}
            m.problems.append(f"占著的點 {pid} 不在拓樸上")
    for o in mine:
        if o.get(s["occupied"]) == s["at_edge"]:
            ends = m.edge(o.get(s["resource"]))
            if ends:
                return {"kind": "stopped_edge", "from": ends[0], "to": ends[1], "confirmed": o.get(s["confirmed"]) is not False}
    if move:
        ends = m.edge(move.get(mv["edge"]))
        if ends:
            return {"kind": "arrived", "at": ends[1]} if move.get(mv["arrived"]) else {"kind": "on_edge", "from": ends[0], "to": ends[1]}
    return {"kind": "none"}


def _where_text(m, where, brief=False):
    """位置那一段；brief：點只寫名字、不帶屬性（追蹤的進度用）。"""
    kind = where["kind"]
    if kind == "unseen":
        return "還沒收過它的回報，不知道在哪"
    if kind == "unlocated":
        if where["at"] is None:
            return "定位不到"
        far = where.get("m")
        return f"定位不到，離 {m.point(where['at'])}最近" + (f"（{_number(far)} 公尺）" if isinstance(far, (int, float)) else "")
    sure = "" if where.get("confirmed", True) else "（未確認）"
    point = m.point if brief else m.described
    if kind == "point":
        return f"停在 {point(where['at'])}{sure}"
    if kind == "arrived":
        return f"到了 {point(where['at'])}"
    if kind == "stopped_edge":
        return f"停在 {m.point(where['from'])}與 {m.point(where['to'])}之間的路上{sure}"
    if kind == "on_edge":
        return f"在 {m.point(where['from'])}往 {m.point(where['to'])}的路上"
    return "沒有位置的資料（沒有占著點或路段，也沒有在走的路段）"


def _dig(obj, path):
    """「a.b」→ obj["a"]["b"]；中間沒有的是 None。"""
    for key in path.split("."):
        obj = obj.get(key) if isinstance(obj, dict) else None
    return obj


def _eta(m, entry, target, where):
    """系統排好的路線（讀法檔 moving 的 steps）最後一步就是要去的那一點 → {to: 那一點, sec: 還要幾秒到（過了還沒到是負的）}；沒有排、已經在那一點、
    排的不是去那一點（上一趟的）是 None。時間用車自己回報的時刻（clock）減，跟這台電腦的時鐘對不對沒有關係。"""
    mv = m.cfg["moving"]
    steps = (entry.get(mv["steps"]) if entry and mv["steps"] else None) or []
    if not steps or not target or str(steps[-1].get(mv["step"])) != mv["step_point"] + target or (where.get("at") == target and where["kind"] in ("point", "arrived")):
        return None
    due, now = _dig(steps[-1], mv["step_in"]), _dig(entry, mv["clock"])
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (due, now)):
        return None
    return {"to": target, "sec": (due - now) / (1000 if mv["clock_unit"] == "ms" else 1)}


def _zones(m, rid, areas):
    """這一台在哪幾區（照即時狀態裡區域列的車）；只說讀法檔 say.inside 那幾種。"""
    t, s, say = m.cfg["topology"], m.cfg["state"], m.cfg["say"]
    out = []
    for area in areas:
        robots = [str(r) for r in area.get(s["inside"]) or []]
        if rid not in robots:
            continue
        zid = str(area.get(s["area"]))
        zone = m.zones.get(zid)
        if zone is None:
            m.problems.append(f"區域 {zid} 不在拓樸上")
            continue
        if zone.get(t["kind"]) not in say["inside"]:
            continue
        props = m.attrs(zone)
        parts = [x for x in (m.say(t["zone"], k, props.get(k)) for k in say["zone"]) if x]
        others = [r for r in robots if r != rid]
        parts.append("裡面現在只有它" if not others else f"裡面現在 {len(robots)} 台：{'、'.join(robots)}")
        name = str(zone.get(t["name"]) or "")
        out.append({"id": zid, "name": name, "robots": robots,
                    "text": f"在{m.kind_word(zone.get(t['kind']))}「{name or zid}」裡（{'，'.join(parts)}）"})
    return out


def _near(m, where):
    """停著（或到了）的那一點附近的區域：讀法檔 say.near 的種類、幾公尺內；在路上的不算（不知道在路段的哪裡）。"""
    if where["kind"] not in ("point", "arrived"):
        return []
    t = m.cfg["topology"]
    p = m.points[where["at"]]
    x, y = p.get(t["x"]), p.get(t["y"])
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return []
    out = []
    for zid, zone in m.zones.items():
        limit = m.cfg["say"]["near"].get(zone.get(t["kind"]))
        ring = [tuple(xy) for xy in zone.get(t["ring"]) or [] if isinstance(xy, (list, tuple)) and len(xy) >= 2]
        if limit is None or len(ring) < 3:
            continue
        inside, d, _, _ = geometry.to_ring(x, y, ring)
        if inside or d <= limit:
            name, word = str(zone.get(t["name"]) or ""), m.kind_word(zone.get(t["kind"]))
            what = f"{word}「{name}」" if name else f" {zid} 號{word}"
            out.append({"id": zid, "inside": inside, "m": round(d, 1),
                        "text": f"在{what}裡面" if inside else f"離{what} {round(d, 1):g} 公尺"})
    return sorted(out, key=lambda z: (not z["inside"], z["m"]))


def _work(m, robot, where):
    """手上的工作：手上有哪一包、要去哪一點；手上沒有、但車還保留給某一包（兩站之間：這一站做完了、下一站還沒派）照實說保留給哪一包。"""
    s, word = m.cfg["state"], m.cfg["say"]["package"]
    package, target = str(robot.get(s["package"]) or ""), str(robot.get(s["target"]) or "")
    held = str(robot.get(s["reserved"]) or "") if s["reserved"] else ""
    if not package and not target:
        if held:
            return {"package": "", "target": "", "reserved": held}, f"保留給{word} {held}，還沒有要去的點"
        return None, "手上沒有工作"
    text = f"手上有{word} {package}" if package else "手上有工作"
    if target and where.get("at") == target and where["kind"] in ("point", "arrived"):
        text += "，就在要去的這一點"
    elif target in m.points:
        text += f"，要去 {m.point(target)}"
    elif target:
        m.problems.append(f"要去的點 {target} 不在拓樸上")
        text += f"，要去的點寫 {target}（拓樸上沒有）"
    return {"package": package, "target": target, "reserved": held}, text


def describe(cfg, words, topo, state, moving=None):
    """一個時間點：拓樸、即時狀態、在走的（可以沒有）→ ([每一台的事實與一句話], [對不上的])。
    words 是字典的 topology 一節；事實：robot、offline、where、zones、near、work、eta（還要幾秒到要去的那一點，_eta）、text、place（簡短的位置：點只寫名字，
    追蹤的進度用）。"""
    m = _Map(cfg, words, topo)
    s, mv = cfg["state"], cfg["moving"]
    occupancies = state.get(s["occupancies"]) or []
    areas = state.get(s["areas"]) or []
    runs = {str(entry.get(mv["robot"])): entry for entry in (moving or {}).get(mv["robots"]) or []}
    moves = {rid: (entry.get(mv["under"]) if mv["under"] else entry) or None for rid, entry in runs.items()}
    out = []
    for robot in state.get(s["robots"]) or []:
        rid = str(robot.get(s["robot"]))
        where = _where(m, robot, [o for o in occupancies if str(o.get(s["occupant"])) == rid], moves.get(rid))
        zones, near = _zones(m, rid, areas), _near(m, where)
        work, work_text = _work(m, robot, where)
        offline = robot.get(s["online"]) is False and where["kind"] != "unseen"
        parts = [_where_text(m, where)] + [z["text"] for z in zones] + [z["text"] for z in near] + [work_text]
        out.append({"robot": rid, "offline": offline, "where": where, "zones": zones, "near": near, "work": work,
                    "eta": _eta(m, runs.get(rid), (work or {}).get("target"), where),
                    "text": f"{rid}{'（離線）' if offline else ''}：{'；'.join(parts)}。", "place": _where_text(m, where, brief=True)})
    return out, list(dict.fromkeys(m.problems))


def spot(cfg, state, pid):
    """一個點現在的事實（照系統自己記的，不推論）→ {listed: 系統有沒有記這一點給了誰（沒有的只看得到誰停著）, here: [停著的車], charging: [停著、在充電的],
    held: [給了的 {robot（還沒配到是空的）, package}]（停著的不再列）, queue: [排隊的 {robot, package}], capacity}。"""
    s, sp = cfg["state"], cfg.get("spots") or {}
    row = next((r for r in state.get(sp["rows"]) or [] if str(r.get(sp["id"])) == pid), None) if sp else None
    if row is None:
        here = [str(o.get(s["occupant"])) for o in state.get(s["occupancies"]) or [] if o.get(s["occupied"]) == s["at_point"] and str(o.get(s["resource"])) == pid]
        return {"listed": False, "here": here, "charging": [], "held": [], "queue": [], "capacity": None}
    jobs = {str(j.get(sp["job"])): {"robot": str(j.get(sp["job_robot"]) or ""), "package": str(j.get(sp["job_package"]) or "")} for j in state.get(sp["jobs"]) or []}
    here = [str(r) for r in row.get(sp["here"]) or []]
    held, queue = ([jobs.get(str(k)) or {"robot": "", "package": ""} for k in row.get(sp[part]) or []] for part in ("granted", "queue"))
    power = {str(r.get(s["robot"])) for r in state.get(s["robots"]) or [] if sp["charging"] and r.get(sp["charging"]) is True}
    cap = row.get(sp["capacity"]) if sp["capacity"] else None
    return {"listed": True, "here": here, "charging": [r for r in here if r in power], "held": [h for h in held if h["robot"] not in here or not h["robot"]], "queue": queue,
            "capacity": cap if isinstance(cap, int) and not isinstance(cap, bool) else None}


def spots(cfg, state):
    """系統有記給了誰的那些點的編號（照系統列的順序）；沒有 spots 一節是 []。"""
    sp = cfg.get("spots") or {}
    return [str(r.get(sp["id"])) for r in state.get(sp["rows"]) or []] if sp else []


def points(cfg, topo):
    """拓樸上的點 → {編號: 名字（沒有名字的是空的）}（名單用，roster.py）。"""
    m = _Map(cfg, {}, topo)
    return {pid: m.name(pid) for pid in m.points}


def namer(cfg, topo):
    """拓樸 → 函式（點的編號 →「N 號點「名字」」，不在拓樸上回 None）：追蹤寫一站在哪一點用。"""
    m = _Map(cfg, {}, topo)
    return lambda pid: m.point(str(pid)) if str(pid) in m.points else None
