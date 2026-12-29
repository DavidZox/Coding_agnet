"""ROS 2 技能共用的一層：在容器內訂閱、量測 Topic（ROS2_topic_echo）、Log 去重（docker_ctl 的 logs）、
容器 mount 與主機路徑的對照（image_inspect）、狀態變遷（api_query）。

移植自 diagnostics_package/toolkit 的人工工具（rosout_formatter.py 與 mcap_slicer.py 的 Log 去重、mcap_analyzer.py 的欄位維度、
mcap_feature_measure.py 的特徵量測），改成非互動、由 agent 呼叫、數字一律由程式算好。

分兩半：
1. 主機端（harness 執行的入口腳本）：run_in_container() 把入口腳本連同本模組（與附檔）打包，經 stdin 送進目標容器的
   暫存目錄，載入 ROS 2 環境（/opt/ros、Workspace overlay）後以 ROS2_TOOL_WORKER=1 執行、結束後刪掉暫存目錄——主機不需要
   ROS 2。worker 另外印一行收據（worker_receipt），主機拿掉那一行交給入口腳本記收據（take_receipt；給模型的字不變）。
   容器內的路徑依容器的 bind mount 換回主機路徑（to_host_path）。
2. 容器端（入口腳本的 worker_main）：ROS 型別與 Key 的分類（describe_keys：每個 Key 的型別、維度與資料類別）、
   Log 解析與去重、特徵量測。

資料類別（量測的方式）：
- text（自由文字）：只量訊息流，不量內容——字串裡的 JSON（抽樣八成以上是 JSON 物件或清單，JSON_MIN_SHARE）展開成 Key，
  跟一般欄位一樣量；
- numeric（純量）、vector（向量分量）：數值統計（極值與時間、均值、變異數、斜率）、只有幾種值的列每次切換、連續變化的找尖峰；
  array：長度與元素平均；matrix（共變異數）：不量；
- state（uint8／bool／列舉字串／代碼集合）、kv（DiagnosticStatus 的 key-value）：狀態變遷偵測（Edge Detection）；
- time（時間戳欄位）：不量測。
訊息流（rate_features）：發布方式由時間與內容判斷（固定頻率／狀態改變時才發布／不定期／只有一兩則），只有固定頻率的判斷中斷與
中途開始／停止發布。
"""
import base64
import functools
import io
import json
import math
import os
import re
import shlex
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORKER_ENV = "ROS2_TOOL_WORKER"
RECEIPT_TAG = "@@CAH_RECEIPT@@"           # worker 印的收據那一行的開頭（worker_receipt／take_receipt）
STATE_MAX_DISTINCT = 12                   # 字串欄位相異值不超過這個數、而且都很短 → 當列舉（state），否則是自由文字（text）
STATE_MAX_LEN = 64
STATE_FEW_DISTINCT = 8                    # 相異值只有這麼少的字串（即使是長句子，例如 winning_reason）也當狀態：變了就是一次狀態變遷
INT_STATE_MAX_DISTINCT = 10               # 整數欄位相異值不超過這個數 → 量測時當狀態跳轉（同 toolkit 的判斷）
STEP_MAX_LEVELS = 4                       # 浮點數只有這麼少種值（速度指令 0／0.1、設定值）→ 另外列每次切換的時間（像狀態跳轉）
SET_MAX_LEN = 16                          # 整數／字串序列平均長度不超過這個數 → 當集合狀態（例如 active_error_codes）
MAX_DEPTH = 4
NAME_FIELDS = ("name", "child_frame_id", "key", "id", "label", "frame_id")
TIME_TYPES = {"builtin_interfaces/msg/Time", "builtin_interfaces/msg/Duration"}
LEVEL_RANK = {"DEBUG": 0, "INFO": 1, "UNKNOWN": 1, "WARN": 2, "ERROR": 3, "FATAL": 4}
SCAN_CATEGORIES = ("numeric", "vector", "state", "kv", "array")   # 矩陣（共變異數）不量：多半是常數或濾波器內部的值


def in_worker():
    return os.environ.get(WORKER_ENV) == "1"


def worker_receipt(**data):
    """容器端：收據（status、error_kind、counts…，欄位同 _receipt_common）印成一行 RECEIPT_TAG＋JSON；主機端的 run_in_container
    拿掉這一行（take_receipt），給模型的字跟以前一樣。"""
    print(RECEIPT_TAG + json.dumps(data, ensure_ascii=False))


def take_receipt(text):
    """主機端：拿掉 worker 印的收據那一行 → (其餘的文字, 收據 dict；沒有就 None)。"""
    receipt, keep = None, []
    for ln in (text or "").splitlines(keepends=True):
        data = None
        if ln.startswith(RECEIPT_TAG):
            try:
                data = json.loads(ln[len(RECEIPT_TAG):])
            except ValueError:
                data = None
        if isinstance(data, dict):
            receipt = data
        else:
            keep.append(ln)
    return "".join(keep), receipt


# =====================================================================================================================
# 主機端
# =====================================================================================================================
def container_mounts(container):
    """容器的 bind mount：[(主機路徑, 容器路徑)]，主機路徑長的在前（最精確的先比對）。查不到回空清單。"""
    try:
        r = subprocess.run(["docker", "inspect", container, "--format", "{{json .Mounts}}"],
                           capture_output=True, text=True, timeout=15)
        data = json.loads(r.stdout or "[]") if r.returncode == 0 else []
    except Exception:   # noqa: BLE001
        data = []
    pairs = [(m.get("Source", ""), m.get("Destination", "")) for m in data or []
             if isinstance(m, dict) and m.get("Source") and m.get("Destination")]
    return sorted(pairs, key=lambda p: -len(p[0]))


def to_host_path(path, mounts):
    """容器內路徑 → 主機路徑（給人看、給主機上的技能用）；不在任何 mount 底下回 None。"""
    for src, dst in mounts:
        d = dst.rstrip("/")
        if path == d or path.startswith(d + "/"):
            return src.rstrip("/") + path[len(d):]
    return None


def run_in_container(script_file, worker_args, *, container=None, timeout=120, what="ROS 2 數據工具",
                     timeout_hint=None, extra_files=()):
    """在目標容器內執行 script_file 的 worker_main（ROS2_TOOL_WORKER=1），回傳 (輸出文字, worker 印的收據 dict 或 None)。
    腳本、本模組與 extra_files 打包成 tar.gz、base64 後經 stdin 送進容器的暫存目錄（不寫主機暫存檔、沒有參數長度限制），
    執行完一律刪掉暫存目錄。成功時輸出末行附目標容器標記（with_target_marker）。收據那一行先拿掉（take_receipt），給模型的字跟以前一樣；
    docker 的錯誤是共用層的 ToolError（帶收據的種類）。"""
    sys.path.insert(0, HERE)
    from _docker_common import docker_exec, resolve_container, ros2_env_prefix, with_target_marker
    from _receipt_common import extend
    container, err = resolve_container(container)
    if err:
        return err, None
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for f in (script_file, os.path.join(HERE, "_ros2_data_common.py"), *extra_files):
            tar.add(f, arcname=os.path.basename(f))
    payload = base64.b64encode(buf.getvalue()).decode("ascii")
    name = os.path.basename(script_file)
    # 環境跟其他 ROS 2 技能同一套（_docker_common.ros2_env_prefix）：/opt/ros → ROS2_workspace_env 確認過的 Workspace（沒有才找常見位置）
    # → 執行中節點的 ROS_DOMAIN_ID；自訂訊息型別才讀得到、domain 才對得上
    command = (ros2_env_prefix(container)
               + 'd=$(mktemp -d /tmp/agent_tool.XXXXXX) && base64 -d | tar -xz -C "$d" && '
               + f'{WORKER_ENV}=1 PYTHONDONTWRITEBYTECODE=1 python3 "$d/{name}" {shlex.join(worker_args)}'
               + '; rc=$?; rm -rf "$d"; exit $rc')
    ok, stdout, error_message = docker_exec(container, command, timeout, interactive=True, what=what,
                                            timeout_hint=timeout_hint, input_text=payload)
    stdout, receipt = take_receipt(stdout)
    if not ok:
        out = stdout.strip()
        if out.startswith("[ERROR]"):   # 工具自己判斷的錯誤（參數、找不到數據…）：原樣交回，不加 docker 的外框
            return out, receipt
        body = error_message
        if out and out not in body:
            body = extend(body, "\n--- 工具輸出 ---\n" + out[-4000:])
        return body, receipt
    return with_target_marker(stdout.strip() or "[PASS] 完成（沒有輸出）。", container), receipt


# =====================================================================================================================
# 容器端：時間
# =====================================================================================================================


def fmt_t(ns):
    """奈秒 → 「1791967507.720」（毫秒精度）。"""
    if ns is None:
        return "-"
    return f"{ns // 1_000_000_000}.{(ns % 1_000_000_000) // 1_000_000:03d}"


def fmt_rel(ns, base_ns):
    if ns is None or base_ns is None:
        return ""
    d = (ns - base_ns) / 1e9
    return f"{'+' if d >= 0 else '-'}{abs(d):.2f}s"


def sec(ns):
    return None if ns is None else round(ns / 1e9, 6)


def fmt_num(v):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v != v:
            return "nan"
        a = abs(v)
        if a != 0 and (a >= 1e6 or a < 1e-3):
            return f"{v:.4g}"
        return f"{v:.4f}".rstrip("0").rstrip(".") if "." in f"{v:.4f}" else f"{v:.4f}"
    return str(v)


def short(text, n=160):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


# =====================================================================================================================
# 容器端：ROS 型別
# =====================================================================================================================


_CLASS_CACHE = {}


def full_type(t):
    """'pkg/Name' → 'pkg/msg/Name'（get_fields_and_field_types 給的巢狀型別沒有 msg/）。"""
    parts = t.split("/")
    return t if len(parts) == 3 else (f"{parts[0]}/msg/{parts[1]}" if len(parts) == 2 else t)


def msg_class(type_name):
    """ROS 2 訊息類別（rosidl_runtime_py）；載入失敗回 (None, 原因)。"""
    type_name = full_type(type_name)
    if type_name not in _CLASS_CACHE:
        try:
            from rosidl_runtime_py.utilities import get_message
            _CLASS_CACHE[type_name] = (get_message(type_name), None)
        except Exception as e:   # noqa: BLE001
            _CLASS_CACHE[type_name] = (None, f"{type(e).__name__}: {e}")
    return _CLASS_CACHE[type_name]


_FLOATS = {"float", "double", "float32", "float64", "long double"}
_INTS = {"int8", "uint8", "int16", "uint16", "int32", "uint32", "int64", "uint64", "octet", "byte", "char", "wchar",
         "boolean", "bool"}
_STATE_INTS = {"uint8", "int8", "octet", "byte", "char", "wchar", "boolean", "bool"}


def parse_type(t):
    t = str(t).strip()
    m = re.match(r"^sequence<(.+?)(?:,\s*(\d+))?>$", t)
    if m:
        return {"kind": "sequence", "elem": m.group(1).strip(), "size": None}
    m = re.match(r"^(.+)\[(\d+)\]$", t)
    if m:
        return {"kind": "sequence", "elem": m.group(1).strip(), "size": int(m.group(2))}
    if t.startswith(("string", "wstring")):
        return {"kind": "string"}
    if t in _FLOATS:
        return {"kind": "float"}
    if t in _INTS:
        return {"kind": "int", "name": t}
    if "/" in t:
        return {"kind": "msg", "name": full_type(t)}
    return {"kind": "unknown", "name": t}


def _fields(cls):
    try:
        return dict(cls.get_fields_and_field_types())
    except Exception:   # noqa: BLE001
        return {}


def _is_vector_cls(cls):
    f = _fields(cls)
    return 2 <= len(f) <= 4 and all(parse_type(t)["kind"] == "float" for t in f.values())


def _is_kv_cls(cls):
    f = _fields(cls)
    return set(f) == {"key", "value"} and all(parse_type(t)["kind"] == "string" for t in f.values())


def _map_field(cls):
    f = _fields(cls)
    for n in NAME_FIELDS:
        if n in f and parse_type(f[n])["kind"] == "string":
            return n
    return None


class MapDict(dict):
    """序列裡的訊息依名稱（name／child_frame_id／key…）展開成的對照表（DiagnosticArray.status、TFMessage.transforms）。"""


def _is_msg(v):
    return hasattr(v, "get_fields_and_field_types")


def leaf_value(v):
    """ROS 值 → 純 Python：訊息→dict（Time→秒）、bytes(1)→int、numpy／array→tuple。"""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (bytes, bytearray)):
        return v[0] if len(v) == 1 else tuple(v)
    if _is_msg(v):
        f = list(v.get_fields_and_field_types())
        if set(f) == {"sec", "nanosec"}:
            return v.sec + v.nanosec * 1e-9
        return {n: leaf_value(getattr(v, n)) for n in f}
    if hasattr(v, "tolist"):
        v = v.tolist()
    if isinstance(v, (list, tuple)):
        return tuple(leaf_value(x) for x in v)
    return str(v)


def _seq_value(seq, rest):
    items = list(seq)
    if items and _is_msg(items[0]):
        cls = type(items[0])
        if _is_kv_cls(cls) and not rest:
            return MapDict((str(kv.key), str(kv.value)) for kv in items)
        mf = _map_field(cls)
        if mf:
            out = MapDict()
            for e in items:
                out[str(getattr(e, mf))] = _extract(e, rest)
            return out
        return tuple(_extract(e, rest) for e in items)
    if rest:
        raise KeyError(".".join(rest))
    return leaf_value(seq)


# ---- 字串裡的 JSON（std_msgs/String 常裝 JSON 的狀態：{"status": "OK", "code": ""}）--------------------------------------------
# 欄位展開成 Key（data.status、data.robots.battery 依 name 展開成對照表），跟 ROS 訊息的欄位一樣量測。ROS2_topic_echo 一直這樣做；
# 不展開的話整個字串只能當成「文字」、只量訊息流，狀態在 JSON 裡變了也看不到。
class _Absent(KeyError):
    """這一則訊息沒有這個 Key（JSON 字串是空的、不是 JSON、或少了這個欄位）：跳過這一則，不算取值錯誤。"""


@functools.lru_cache(maxsize=1024)
def json_value(text):
    """字串 → JSON 物件或清單（快取：同一則訊息的每個 Key 都要讀一次）；不是 JSON 物件／清單回 None。"""
    t = (text or "").strip()
    if not t or t[0] not in "{[":
        return None
    try:
        v = json.loads(t)
    except ValueError:
        return None
    return v if isinstance(v, (dict, list)) else None


def _plain_map_field(items):
    """JSON 清單裡每個元素都是物件、而且有名稱欄位（name、id…，值是字串或整數）→ 那個欄位（依它展開成對照表）；否則 None。"""
    if not items or not all(isinstance(e, dict) for e in items):
        return None
    for n in NAME_FIELDS:
        if all(isinstance(e.get(n), (str, int)) and not isinstance(e.get(n), bool) for e in items):
            return n
    return None


def _is_kv_list(items):
    return bool(items) and all(isinstance(e, dict) and set(e) == {"key", "value"} for e in items)


def _plain_leaf(v):
    if isinstance(v, list):
        if all(isinstance(x, (int, float, str, bool)) or x is None for x in v):
            return tuple(v)
        return ArrayPoint((len(v), None))
    return v


def _extract_plain(v, parts):
    """JSON 的值沿著 parts 往下取；經過「依名稱展開」的清單時回 MapDict（同 ROS 訊息的序列）。"""
    if isinstance(v, list):
        if _is_kv_list(v) and not parts:
            return MapDict((str(e["key"]), e["value"]) for e in v)
        mf = _plain_map_field(v)
        if mf and parts:
            out = MapDict()
            for e in v:
                try:
                    out[str(e[mf])] = _extract_plain(e, parts)
                except KeyError:
                    continue
            return out
        if parts:
            raise _Absent(".".join(parts))
        return _plain_leaf(v)
    if not parts:
        return _plain_leaf(v)
    if not isinstance(v, dict) or parts[0] not in v:
        raise _Absent(parts[0])
    return _extract_plain(v[parts[0]], parts[1:])


def _extract(obj, parts):
    if not parts:
        return leaf_value(obj)
    if isinstance(obj, str):   # 字串裡的 JSON 的欄位
        v = json_value(obj)
        if v is None:
            raise _Absent(".".join(parts))
        return _extract_plain(v, parts)
    head, rest = parts[0], parts[1:]
    m = re.fullmatch(r"([A-Za-z_]\w*)\[(\d+)\]", head)
    if m:
        v = getattr(obj, m.group(1))
        v = list(v.tolist() if hasattr(v, "tolist") else v)[int(m.group(2))]
        return _extract(v, rest)
    if not hasattr(obj, head):
        raise KeyError(head)
    v = getattr(obj, head)
    if isinstance(v, (list, tuple)) or (hasattr(v, "tolist") and not isinstance(v, (str, bytes))):
        if len(v) == 0:
            return _empty_seq(obj, head, rest)
        return _seq_value(v, rest)
    return _extract(v, rest)


def _empty_seq(obj, field, rest):
    """空的序列要看宣告的型別：訊息的序列（依名稱展開的對照表、key-value）是「沒有任何項目」，基本型別的序列（stop_reasons）
    是「空集合」這個狀態值。"""
    pt = parse_type(_fields(type(obj)).get(field, ""))
    if pt["kind"] == "sequence" and parse_type(pt["elem"])["kind"] == "msg":
        sub, _ = msg_class(parse_type(pt["elem"])["name"])
        if sub is not None and (_is_kv_cls(sub) or _map_field(sub)):
            return MapDict()
        if rest:
            return ()
    if rest:
        raise KeyError(".".join(rest))
    return ()


def extract(msg, key):
    """訊息裡某個 Key 的值：a.b.c、ranges[3]；經過「依名稱展開的序列」時回 MapDict（status.level → {名稱: level}）。"""
    return _extract(msg, [p for p in key.split(".") if p])


def flatten(v, label=""):
    """量測用：把一個 Key 的值攤平成 {項目: 純量或 tuple}——向量分量用 .x，依名稱展開的對照表用 » 串起名稱。"""
    out = {}
    if isinstance(v, MapDict):
        for k, sub in v.items():
            out.update(flatten(sub, f"{label} » {k}" if label else str(k)))
    elif isinstance(v, dict):
        for k, sub in v.items():
            out.update(flatten(sub, f"{label}.{k}" if label else k))
    else:
        out[label or "value"] = v
    return out


# =====================================================================================================================
# 容器端：Key 目錄（型別、維度、資料類別）
# =====================================================================================================================
def _leaf(key, t, category, dim="scalar", **extra):
    d = {"key": key, "type": t, "category": category, "dim": dim}
    d.update({k: v for k, v in extra.items() if v not in (None, [], "")})
    return d


def _walk(cls, prefix, depth, out, map_by=(), skip=None):
    for name, t in _fields(cls).items():
        if name == skip:
            continue
        key = prefix + name
        pt = parse_type(t)
        mb = list(map_by)
        if pt["kind"] == "string":
            out.append(_leaf(key, t, "string?", map_by=mb))
        elif pt["kind"] == "float":
            out.append(_leaf(key, t, "numeric", map_by=mb))
        elif pt["kind"] == "int":
            out.append(_leaf(key, t, "state" if pt["name"] in _STATE_INTS else "integer", map_by=mb))
        elif pt["kind"] == "msg":
            if pt["name"] in TIME_TYPES:
                out.append(_leaf(key, t, "time", map_by=mb))
                continue
            sub, _ = msg_class(pt["name"])
            if sub is None:
                out.append(_leaf(key, t, "unknown", map_by=mb))
            elif _is_vector_cls(sub):
                comps = list(_fields(sub))
                out.append(_leaf(key, t, "vector", f"vector [{len(comps)}]", components=comps, map_by=mb))
            elif _is_kv_cls(sub):
                out.append(_leaf(key, t, "kv", "map", map_by=mb))
            elif depth < MAX_DEPTH:
                _walk(sub, key + ".", depth + 1, out, map_by)
        elif pt["kind"] == "sequence":
            et = parse_type(pt["elem"])
            if et["kind"] == "msg":
                sub, _ = msg_class(et["name"])
                if sub is None:
                    out.append(_leaf(key, t, "unknown", map_by=mb))
                elif _is_kv_cls(sub):
                    out.append(_leaf(key, t, "kv", "map", map_by=mb))
                elif _map_field(sub) and depth < MAX_DEPTH:
                    mf = _map_field(sub)
                    _walk(sub, key + ".", depth + 1, out, tuple(map_by) + (f"{key}.{mf}",), skip=mf)
                else:
                    out.append(_leaf(key, t, "array", "sequence", map_by=mb, note="訊息的序列（量測長度）"))
            elif et["kind"] == "float":
                n = pt["size"]
                if n and "covariance" in name and int(math.isqrt(n)) ** 2 == n and n >= 4:
                    r = int(math.isqrt(n))
                    out.append(_leaf(key, t, "matrix", f"matrix [{r}x{r}]", map_by=mb))
                elif n and n <= 4:
                    out.append(_leaf(key, t, "vector", f"vector [{n}]", components=[f"[{i}]" for i in range(n)], map_by=mb))
                else:
                    out.append(_leaf(key, t, "array", f"vector [{n}]" if n else "vector [dynamic]", map_by=mb))
            elif et["kind"] in ("int", "string"):
                out.append(_leaf(key, t, "set?", f"vector [{pt['size']}]" if pt["size"] else "vector [dynamic]", map_by=mb))
            else:
                out.append(_leaf(key, t, "unknown", map_by=mb))
        else:
            out.append(_leaf(key, t, "unknown", map_by=mb))


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def to_number(v):
    if _is_num(v):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if re.fullmatch(r"[-+]?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?", s):
            return float(s)
    return None


JSON_MIN_SHARE = 0.8   # 抽樣的字串（不算空字串）八成以上是 JSON 物件／清單 → 欄位展開成 Key


def _json_walk(v, key, depth, out, map_by=()):
    """一個 JSON 值（一則樣本）→ out[Key] = {"vals", "map_by", "kind"}：巢狀的物件展開成 key.欄位；物件的清單有名稱欄位（name、id…）
    就依它展開成對照表（同 DiagnosticArray 的 status），key-value 的清單是鍵值；其他清單量長度。"""
    if depth > MAX_DEPTH + 2:
        return
    if isinstance(v, dict):
        for k, sub in v.items():
            if isinstance(k, str) and k and not any(c in k for c in ".[»"):
                _json_walk(sub, f"{key}.{k}", depth + 1, out, map_by)
        return
    if isinstance(v, list) and v and all(isinstance(e, dict) for e in v):
        if _is_kv_list(v):
            out.setdefault(key, {"vals": [], "map_by": map_by, "kind": "kv"})["vals"] += [e["value"] for e in v]
            return
        mf = _plain_map_field(v)
        if mf:
            for e in v:
                for k, sub in e.items():
                    if k != mf and isinstance(k, str) and k and not any(c in k for c in ".[»"):
                        _json_walk(sub, f"{key}.{k}", depth + 1, out, tuple(map_by) + (f"{key}.{mf}",))
            return
        out.setdefault(key, {"vals": [], "map_by": map_by, "kind": "list"})["vals"].append(ArrayPoint((len(v), None)))
        return
    out.setdefault(key, {"vals": [], "map_by": map_by, "kind": "value"})["vals"].append(_plain_leaf(v))


def _json_leaves(key, objs):
    """字串 Key 的 JSON 樣本 → 欄位的 Key 目錄（型別寫 json；類別依值：數字＝數值（整數而且相異值少＝狀態跳轉）、布林與短的字串＝狀態、
    長的自由文字＝文字、數字的清單＝陣列、短的字串或整數清單＝集合狀態）。"""
    paths = {}
    for o in objs:
        _json_walk(o, key, 0, paths)
    leaves = []
    for k, info in paths.items():
        vals = [v for v in info["vals"] if v is not None]
        if not vals:
            continue
        mb = list(info["map_by"])
        if info["kind"] == "kv":
            leaves.append(_leaf(k, "json", "kv", "map", map_by=mb, json=True))
        elif all(isinstance(v, ArrayPoint) for v in vals):
            leaves.append(_leaf(k, "json", "array", "sequence", map_by=mb, json=True, note="物件的清單（量測長度）"))
        elif all(isinstance(v, bool) for v in vals):
            leaves.append(_leaf(k, "json", "state", map_by=mb, json=True, values=[str(x) for x in _top_values(vals, 6)]))
        elif all(_is_num(v) for v in vals):
            if all(isinstance(v, int) for v in vals) and len(set(vals)) <= INT_STATE_MAX_DISTINCT:
                leaves.append(_leaf(k, "json", "numeric", map_by=mb, json=True, note="整數、相異值少：量測時當狀態跳轉",
                                    values=[str(x) for x in _top_values(vals, 6)]))
            else:
                leaves.append(_leaf(k, "json", "numeric", map_by=mb, json=True, range=[round(min(vals), 6), round(max(vals), 6)]))
        elif all(isinstance(v, tuple) for v in vals):
            if any(vals) and all(_is_num(x) for v in vals for x in v):
                leaves.append(_leaf(k, "json", "array", "vector [dynamic]", map_by=mb, json=True))
            else:
                items = [x for v in vals for x in v]
                leaves.append(_leaf(k, "json", "state", "set", map_by=mb, json=True, values=[short(str(x), 40) for x in _top_values(items, 6)]))
        else:
            texts = [str(v) for v in vals]
            distinct, maxlen = len(set(texts)), max(len(t) for t in texts)
            if distinct <= STATE_FEW_DISTINCT or (distinct <= STATE_MAX_DISTINCT and maxlen <= STATE_MAX_LEN):
                leaves.append(_leaf(k, "json", "state", map_by=mb, json=True, values=[short(t, 40) for t in _top_values(texts, 6)]))
            else:
                leaves.append(_leaf(k, "json", "text", map_by=mb, json=True, distinct=distinct))
    return leaves


def describe_keys(cls, samples):
    """訊息類別＋抽樣的訊息 → Key 目錄（每個 Key：型別、維度、類別、抽樣看到的值）。字串欄位裝的是 JSON 時，它的欄位另外展開成 Key
    （_json_leaves；字串本身記成文字、標 json）。"""
    leaves, extra = [], []
    _walk(cls, "", 0, leaves)
    for leaf in leaves:
        cat = leaf["category"]
        if cat in ("time", "unknown"):
            continue
        entries = {}
        for s in samples:
            try:
                flat = flatten(extract(s, leaf["key"]))
            except Exception:   # noqa: BLE001
                continue
            for k, v in flat.items():
                entries.setdefault(k, []).append(v)
        if leaf.get("map_by"):
            names = sorted({k.split(" » ")[0] for k in entries})
            leaf["entries"] = len(entries)
            if names:
                leaf["examples"] = [short(n, 60) for n in names[:3]]
        if cat == "string?":
            vals = [v for vs in entries.values() for v in vs if isinstance(v, str)]
            filled = [v for v in vals if v.strip()]
            objs = [o for o in (json_value(v) for v in filled) if o is not None]
            if not leaf.get("map_by") and filled and len(objs) >= JSON_MIN_SHARE * len(filled):
                leaf.update(category="text", json=True, note=f"JSON 字串：欄位展開成 {leaf['key']}.<欄位>")
                extra += _json_leaves(leaf["key"], objs)
                continue
            per_entry = max((len(set(vs)) for vs in entries.values()), default=0)
            maxlen = max((len(v) for v in vals), default=0)
            enum_like = per_entry <= STATE_FEW_DISTINCT or (per_entry <= STATE_MAX_DISTINCT and maxlen <= STATE_MAX_LEN)
            leaf["category"] = "state" if enum_like else "text"
            if leaf["category"] == "state":
                leaf["values"] = [short(v, 40) for v in _top_values(vals, 6)]
            else:
                leaf["distinct"] = len(set(vals))
        elif cat == "set?":
            lens = [len(v) for vs in entries.values() for v in vs if isinstance(v, tuple)]
            avg = sum(lens) / len(lens) if lens else 0
            leaf["category"] = "state" if avg <= SET_MAX_LEN else "array"
            if leaf["category"] == "state":
                leaf["dim"] = "set"
                items = [x for vs in entries.values() for v in vs if isinstance(v, tuple) for x in v]
                if items:
                    leaf["values"] = [short(x, 40) for x in _top_values(items, 6)]
        elif cat == "integer":
            nums = [v for vs in entries.values() for v in vs if _is_num(v)]
            leaf["category"] = "numeric"
            if nums and len(set(nums)) <= INT_STATE_MAX_DISTINCT:
                leaf["note"] = "整數、相異值少：量測時當狀態跳轉"
                leaf["values"] = [str(x) for x in _top_values(nums, 6)]
            elif nums:
                leaf["range"] = [min(nums), max(nums)]
        elif cat == "kv":
            nums = sum(1 for vs in entries.values() if vs and all(to_number(v) is not None for v in vs))
            leaf["numeric_entries"] = nums
        elif cat == "state":
            vals = [v for vs in entries.values() for v in vs]
            if vals:
                leaf["values"] = [str(x) for x in _top_values(vals, 6)]
        elif cat == "numeric":
            nums = [v for vs in entries.values() for v in vs if _is_num(v)]
            if nums:
                leaf["range"] = [round(min(nums), 6), round(max(nums), 6)]
    return [lf for lf in leaves + extra if lf["category"] != "unknown"]


def _top_values(vals, n):
    counts = {}
    for v in vals:
        try:
            counts[v] = counts.get(v, 0) + 1
        except TypeError:
            continue
    return [v for v, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:n]]


# =====================================================================================================================
# 容器端：rosout（Log 智慧過濾）
# =====================================================================================================================
_LINE_RE = re.compile(r"^\[(?P<level>DEBUG|INFO|WARN|WARNING|ERROR|FATAL)\]\s+\[(?P<sec>\d+)(?:\.(?P<frac>\d+))?\]\s+"
                      r"\[(?P<node>[^\]]*)\]:\s?(?P<msg>.*)$")


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_DOCKER_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})\s")
_PROC_PREFIX_RE = re.compile(r"^\[([A-Za-z0-9_./\-]+-\d+)\]\s")          # ros2 launch 的程序名稱：[talker-1]
_EXC_LINE_RE = re.compile(r"^([A-Za-z_][\w.]*(Error|Exception|Exit|Interrupt|Warning)|KeyboardInterrupt)\b")
_LEVEL_GUESS = ((re.compile(r"\b(FATAL|CRITICAL)\b"), "FATAL"), (re.compile(r"\bERROR\b|\bError:|Exception\b|Traceback"), "ERROR"),
                (re.compile(r"\bWARN(ING)?\b", re.I), "WARN"))
OTHER_NODE = "(非 ROS 格式)"


def _docker_ts_ns(m):
    """docker logs -t 的時間（RFC 3339，2026-10-23T04:15:30.123456789Z）→ epoch 奈秒。"""
    import calendar
    base = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S"))
    tz = m.group(3)
    off = 0 if tz == "Z" else (1 if tz[0] == "+" else -1) * (int(tz[1:3]) * 3600 + int(tz[-2:]) * 60)
    return (base - off) * 1_000_000_000 + int((m.group(2) or "")[:9].ljust(9, "0"))


def parse_log_lines(lines, glue_unmatched=False):
    """一行一行的 Log 文字（容器的 log、終端機的輸出）→ 事件 [{t_ns, level, node, msg, line}]（line＝第幾行，1-based），給 dedup_events 去重。
    認得：ROS 2 的格式 [LEVEL] [秒.奈秒] [node]: 訊息；前面多了 docker logs -t 的時間、ros2 launch 的程序名稱（[talker-1]，記在 proc）、
    終端機的顏色碼；Python 的 traceback（Traceback 到最後例外的那一行合成一則 ERROR，訊息是例外那一行，detail 是整段）。
    其他的行：glue_unmatched＝True 時接在前一則後面（多行訊息的續行）；False 時自己一則，層級依關鍵字（FATAL／ERROR、Traceback、Exception／
    WARN，其他 INFO），node 是程序名稱或 OTHER_NODE。時間：ROS 的時間戳優先，沒有就用 docker 的時間，都沒有就沿用前一則的（第一則是 0）。"""
    events, last_t, tb = [], 0, None
    for no, raw in enumerate(lines, 1):
        line = _ANSI_RE.sub("", str(raw).rstrip("\r\n"))
        dts = None
        m = _DOCKER_TS_RE.match(line)
        if m:
            dts, line = _docker_ts_ns(m), line[m.end():]
        proc = None
        m = _PROC_PREFIX_RE.match(line)
        if m:
            proc, line = m.group(1), line[m.end():]
        s = line.strip()
        if tb is not None:
            if not s or line[:1].isspace() or s.startswith(("Traceback", "During handling", "The above exception")):
                if s:
                    tb["detail"].append(s)
                continue
            tb = None
            if _EXC_LINE_RE.match(s):   # 例外的那一行：這一則 traceback 的訊息
                events[-1]["msg"] = s
                events[-1]["detail"].append(s)
                continue
        if not s:
            continue
        rm = _LINE_RE.match(s)
        if rm:
            t = int(rm.group("sec")) * 1_000_000_000 + int((rm.group("frac") or "")[:9].ljust(9, "0"))
            level = rm.group("level").upper()
            ev = {"t_ns": t, "level": "WARN" if level == "WARNING" else level, "node": rm.group("node"), "msg": rm.group("msg").strip(), "line": no}
            last_t = t
        elif s.startswith("Traceback (most recent call last)"):
            ev = tb = {"t_ns": dts if dts is not None else last_t, "level": "ERROR", "node": proc or OTHER_NODE, "msg": s, "line": no,
                       "detail": [s]}
        elif glue_unmatched and events:
            events[-1]["msg"] = (events[-1]["msg"] + " " + s).strip()
            continue
        else:
            level = "ERROR" if _EXC_LINE_RE.match(s) else next((lv for rx, lv in _LEVEL_GUESS if rx.search(s)), "INFO")
            ev = {"t_ns": dts if dts is not None else last_t, "level": level, "node": proc or OTHER_NODE, "msg": s, "line": no}
        if rm is None and dts is not None:
            last_t = dts
        if proc:
            ev["proc"] = proc
        events.append(ev)
    return events


_NUM_RE = re.compile(r"(?<![A-Za-z_])[-+]?\d+(?:\.\d+)?")


def dedup_events(events, merge_numbers=True):
    """Log 去重：同一個 Node、同一層級、同一句話（merge_numbers＝只差在數字也算同一句）合成一個「唯一訊號」，
    依第一次出現的時間排序編號 L1、L2…（過濾之前編號，所以 --level／--node 不會改變編號）。"""
    groups, order = {}, []
    for e in sorted(events, key=lambda x: x["t_ns"]):
        msg = e["msg"]
        k = (e["level"], e["node"], _NUM_RE.sub("#", msg) if merge_numbers else msg)
        g = groups.get(k)
        if g is None:
            g = groups[k] = {"level": e["level"], "node": e["node"], "message": msg, "count": 0, "times_ns": [],
                             "variants": [], "sources": []}
            order.append(g)
        g["count"] += 1
        g["times_ns"].append(e["t_ns"])
        if msg not in g["variants"] and len(g["variants"]) < 4:
            g["variants"].append(msg)
        if e.get("src") and tuple(e["src"]) not in g["sources"] and len(g["sources"]) < 3:
            g["sources"].append(tuple(e["src"]))
    for i, g in enumerate(order, 1):
        g["id"] = f"L{i}"
        g["first_ns"], g["last_ns"] = g["times_ns"][0], g["times_ns"][-1]
    return order


# =====================================================================================================================
# 容器端：特徵量測
# =====================================================================================================================
def _attr_path(obj, key):
    """沿著 a.b.c、a[3] 取到原始的值（不轉成 Python 的 tuple：影像、點雲的 data 動輒上百萬個位元組）。"""
    for part in [p for p in key.split(".") if p]:
        m = re.fullmatch(r"([A-Za-z_]\w*)\[(\d+)\]", part)
        if m:
            seq = getattr(obj, m.group(1))
            obj = list(seq.tolist() if hasattr(seq, "tolist") else seq)[int(m.group(2))]
        else:
            obj = getattr(obj, part)
    return obj


class ArrayPoint(tuple):
    """陣列 Key 的一則：(長度, 有限元素的平均或 None)。"""


def array_point(msg, desc):
    """陣列 Key（沒有依名稱展開的）的一則 → ArrayPoint。浮點數陣列（LaserScan 的 ranges）另外算有限元素的平均；
    位元組、整數陣列（影像、點雲的 data）只算長度——逐一轉成 Python 數字太慢，平均也沒有意義。"""
    seq = _attr_path(msg, desc["key"])
    n = len(seq)
    mean = None
    if n and parse_type(parse_type(desc.get("type", "")).get("elem", "") or "").get("kind") == "float":
        try:
            import numpy as np
            a = np.asarray(seq, dtype=float)
            a = a[np.isfinite(a)]
            mean = float(a.mean()) if a.size else None
        except ImportError:
            vals = [float(x) for x in seq if math.isfinite(float(x))]
            mean = sum(vals) / len(vals) if vals else None
    return ArrayPoint((n, mean))


def _fast_array(desc):
    return desc.get("category") == "array" and not desc.get("map_by") and not desc.get("json")


def _collect(msg, t, keys, descs, series, errors):
    for k in keys:
        try:
            d = descs.get(k)
            flat = {"value": array_point(msg, d)} if d and _fast_array(d) else flatten(extract(msg, k))
        except _Absent:   # 這一則沒有這個 JSON 欄位（空字串、不是 JSON）：跳過這一則
            continue
        except Exception as e:   # noqa: BLE001
            errors.setdefault(k, f"{type(e).__name__}: {e}")
            continue
        for entry, v in flat.items():
            series[k].setdefault(entry, []).append((t, v))


# ---- 發布方式與訊息流 -------------------------------------------------------------------------------------------------
# 「訊息中斷」「開始／停止發布」只對固定頻率的 Topic 有意義（有「應該要有訊息」的時候）。發布方式由數據本身判斷：
# 先看內容（每一則都帶著狀態改變＝只在狀態改變時才發布，例如 /system/safety_gate_status），再看時間（間隔大多接近同一個週期
# ＝固定頻率）。只看則數（舊版：10 則以上才判斷）會把低頻的固定頻率 Topic 漏掉；只看時間的規律會把剛好隔得差不多的狀態
# Topic 當成固定頻率（cmdgap 的 /system/safety_gate_status 5 則裡 3 個間隔約 2.7 秒，第 4 個 16.18 秒被算成中斷）。
PATTERN_ON_CHANGE_SHARE = 0.5   # 一半以上的訊息帶著狀態改變（狀態跳轉、數值切換）＝只在狀態改變時才發布
PATTERN_PERIODIC_SHARE = 0.75   # 四分之三以上的間隔落在中位數週期的 0.5～1.5 倍＝固定頻率
PATTERN_PERIODIC_BAND = (0.5, 1.5)
PATTERN_TEXT = {"periodic": "固定頻率", "on_change": "狀態改變時才發布", "irregular": "不定期", "few": "只有一兩則"}
GAP_PERIODS = 3                 # 固定頻率的 Topic：間隔超過週期 3 倍、而且 ≥ GAP_MIN_SEC 秒＝訊息中斷
GAP_MIN_SEC = 0.5
EDGE_SILENCE_PERIODS = 10       # 頭／尾沒有訊息超過「週期 × 這個倍數」（且 ≥1 秒）＝中途才開始／中途停止發布
RECORDING_WARMUP_SEC = 5.0      # 錄製開始後這麼久內才出現的第一筆，多半是 rosbag2 發現、訂閱 Topic 的延遲或節點剛啟動，不算「中途才開始」
LISTED_GAPS = 20                # 最多列幾次中斷（依時間；gap_count 是總數）
LISTED_TIMES = 20               # 不是固定頻率的 Topic：則數不超過這個數就列出每一則的時間（每一則都是事實）
KEEP_CHANGES = (30, 10)         # 跳轉、切換列前 30 次與最後 10 次（count 是總數；反覆切換的項目中間省略）


def publish_pattern(times, change_times=None):
    """發布方式 → (pattern, 週期 ns 或 None)：
    - few：不到 3 則（只有 0～1 個間隔，看不出規律）；
    - on_change：第一則之後，一半以上的訊息帶著狀態改變（change_times：狀態跳轉、數值切換的時間）——每一則就是一次改變，
      隔很久沒有訊息＝狀態沒變，不是中斷；
    - periodic：四分之三以上的間隔落在中位數週期的 0.5～1.5 倍；
    - irregular：其他（多個節點發布同一個 Topic、事件觸發）。"""
    n = len(times)
    if n < 3:
        return "few", None
    if change_times:
        carried = sum(1 for t in times[1:] if t in change_times)
        if carried >= PATTERN_ON_CHANGE_SHARE * (n - 1):
            return "on_change", None
    iv = sorted(times[i + 1] - times[i] for i in range(n - 1))
    period = iv[len(iv) // 2]
    if period <= 0:
        return "irregular", None
    lo, hi = PATTERN_PERIODIC_BAND[0] * period, PATTERN_PERIODIC_BAND[1] * period
    share = sum(1 for x in iv if lo <= x <= hi) / len(iv)
    return ("periodic", period) if share >= PATTERN_PERIODIC_SHARE else ("irregular", None)


def rate_features(times, window, data_start_ns=None, change_times=None):
    """訊息流：則數、平均 Hz、最大間隔、發布方式（publish_pattern）。固定頻率的 Topic 才判斷中斷（間隔超過週期 GAP_PERIODS 倍、
    且 ≥GAP_MIN_SEC 秒）與時間窗的頭尾：started_late＝中途才開始發布、stopped_early＝中途停止發布、single_session＝中途開始又中途
    停止、中間沒有中斷（一段完整的發布）。其他發布方式：則數不多時列出每一則的時間（times_sec）。
    data_start_ns：時間窗從數據開頭起算、第一筆在錄製開始 RECORDING_WARMUP_SEC 秒內＝錄製剛開始（warmup_start），不算中途才開始
    （實測開機的範例：/cmd_vel 在 +1.15s 才有第一筆，被當成「速度指令缺失」的證據）。"""
    n = len(times)
    out = {"messages": n}
    if n == 0:
        return out
    out["first_sec"], out["last_sec"] = sec(times[0]), sec(times[-1])
    out["starts_after_window_sec"] = round((times[0] - window["start_ns"]) / 1e9, 3)
    out["ends_before_window_sec"] = round((window["end_ns"] - times[-1]) / 1e9, 3)
    pattern, period = publish_pattern(times, change_times)
    out["pattern"] = pattern
    if n >= 2:
        span = (times[-1] - times[0]) / 1e9
        out["avg_hz"] = round((n - 1) / span, 3) if span > 0 else None
        out["max_gap_sec"] = round(max(times[i + 1] - times[i] for i in range(n - 1)) / 1e9, 3)
    if pattern != "periodic":
        if n <= LISTED_TIMES:
            out["times_sec"] = [sec(t) for t in times]
        if data_start_ns is not None:   # 第一則在錄製剛開始之後才出現（例如節點中途才啟動、第一次狀態改變）：事實裡列成一個事件
            out["late_first"] = times[0] - data_start_ns > RECORDING_WARMUP_SEC * 1e9
        return out
    out["period_sec"] = round(period / 1e9, 4)
    thr = max(GAP_PERIODS * period, GAP_MIN_SEC * 1e9)
    gaps = [(times[i], times[i + 1] - times[i]) for i in range(n - 1) if times[i + 1] - times[i] > thr]
    out["gap_count"] = len(gaps)
    out["gaps"] = [{"start_sec": sec(t), "duration_sec": round(g / 1e9, 3)} for t, g in gaps[:LISTED_GAPS]]
    edge = max(EDGE_SILENCE_PERIODS * period, 1_000_000_000)
    out["started_late"] = times[0] - window["start_ns"] > edge
    if (out["started_late"] and data_start_ns is not None and window["start_ns"] - data_start_ns < 1_000_000_000
            and times[0] - data_start_ns <= RECORDING_WARMUP_SEC * 1e9):
        out["started_late"], out["warmup_start"] = False, True
    out["stopped_early"] = window["end_ns"] - times[-1] > edge
    # 中途開始又中途停止、中間沒有中斷＝一段連續的發布（實測 e4b 把分開的兩個指標讀成「間歇性」）
    out["single_session"] = out["started_late"] and out["stopped_early"] and not gaps
    return out


# ---- 數值 -------------------------------------------------------------------------------------------------------------
SPIKE_K = 6.0                   # 尖峰（Hampel）：跟前後幾筆的中位數差超過「殘差的典型值（MAD）」的 6 倍＝單獨一兩筆跳出去又回來
SPIKE_HALF_WINDOW = 4           # 前後各看 4 筆（9 筆的中位數當基準）；不到 9 筆看不出「前後」，不判斷尖峰


def _rolling_median(arr, h):
    try:
        import numpy as np
        from numpy.lib.stride_tricks import sliding_window_view
        a = np.asarray(arr, dtype=float)
        return np.median(sliding_window_view(np.pad(a, h, mode="edge"), 2 * h + 1), axis=1).tolist()
    except ImportError:
        pad = [arr[0]] * h + list(arr) + [arr[-1]] * h
        return [sorted(pad[i:i + 2 * h + 1])[h] for i in range(len(arr))]


def find_spikes(ts, arr):
    """尖峰：跳出去又回來的幾筆。三個條件都要：
    1. 跟前後 SPIKE_HALF_WINDOW 筆的中位數差太多：差多少才算用全部殘差的 MAD 當尺度，雜訊大的訊號不會因為雜訊被列成尖峰（舊版
       「離均值 2.5σ」在 3 分鐘的感測器數據裡每個 Key 都量得到幾百個）；整段同一個值的訊號（MAD＝0），任何偏離都算（數值本身的
       1e-9 以內當成計算誤差）。
    2. 回到原來的水準：那一段前一筆與後一筆的差，不到偏離的一半。一路往上走後停住、從斜坡換成定值這種「換了水準」的地方，中位數
       跟不上也會偏離，但不是尖峰（實測 RobotState 的 sequence.timestamp：running 時一直加、standby 時歸零）。
    3. 夠陡：跳進去、跳出來的幅度都超過前後幾筆之間一步的典型值（中位數）的 SPIKE_K 倍。平滑的山頂也會跟中位數差一點、也會「回來」，
       但每一步都很小（實測旋轉時四元數的 z 在 yaw 經過 180° 時到頂）；前後都是同一個值時任何跳出去的都算。
    一段連續標記的取偏離最大的一筆。"""
    n = len(arr)
    if n < 2 * SPIKE_HALF_WINDOW + 1:
        return []
    base = _rolling_median(arr, SPIKE_HALF_WINDOW)
    res = [a - b for a, b in zip(arr, base)]
    absr = sorted(abs(r) for r in res)
    scale = SPIKE_K * 1.4826 * absr[len(absr) // 2]
    flag = [abs(r) > max(scale, 1e-9 * max(1.0, abs(a))) for r, a in zip(res, arr)]
    out, i = [], 0
    while i < n:
        if not flag[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and flag[j + 1]:
            j += 1
        if 0 < i and j + 1 < n:
            before, after = arr[i - 1], arr[j + 1]
            k = max(range(i, j + 1), key=lambda x: abs(res[x]))
            peak = max(abs(arr[x] - before) for x in range(i, j + 1))
            h = SPIKE_HALF_WINDOW
            steps = [abs(arr[x + 1] - arr[x]) for x in range(max(0, i - 1 - h), i - 1)] + \
                    [abs(arr[x + 1] - arr[x]) for x in range(j + 1, min(n - 1, j + 1 + h))]
            steps.sort()
            local = steps[len(steps) // 2] if steps else 0.0
            sharp = min(abs(arr[k] - before), abs(arr[k] - after)) > max(SPIKE_K * local, 1e-9 * max(1.0, abs(arr[k])))
            if abs(after - before) <= 0.5 * peak and sharp:
                out.append({"t_ns": ts[k], "value": arr[k], "baseline": base[k]})
        i = j + 1
    return out


def numeric_features(points):
    """數值：筆數、最小／最大（與它們的時間）、平均、標準差、斜率、開頭與最後的值。只有幾種值的（速度指令 0／0.1、設定值）
    列每次切換的時間；連續變化的找尖峰（find_spikes）與最大跳變。"""
    ts = [t for t, _ in points]
    arr = [float(v) for _, v in points]
    n = len(arr)
    i_min = min(range(n), key=arr.__getitem__)
    i_max = max(range(n), key=arr.__getitem__)
    mean = sum(arr) / n
    var = sum((x - mean) ** 2 for x in arr) / n
    std = math.sqrt(var)
    slope = 0.0
    if n > 1:
        t0 = ts[0]
        tn = [(t - t0) / 1e9 for t in ts]
        st, sv = sum(tn), sum(arr)
        stv = sum(a * b for a, b in zip(tn, arr))
        stt = sum(a * a for a in tn)
        den = n * stt - st * st
        slope = (n * stv - st * sv) / den if den else 0.0
    constant = std <= 1e-9 * max(1.0, abs(mean))
    out = {"kind": "numeric", "samples": n, "min": arr[i_min], "min_t_ns": ts[i_min], "max": arr[i_max], "max_t_ns": ts[i_max],
           "mean": mean, "variance": var, "std": std, "slope_per_sec": slope, "first": arr[0], "last": arr[-1], "constant": constant,
           "first_t_ns": ts[0], "spike_count": 0, "spikes": [], "max_jump": None}
    if constant:
        return out
    levels = len(set(arr))
    if levels <= STEP_MAX_LEVELS:   # 只有幾種值（實測 /cmd_vel 的 linear.x：0 → 0.1 → 0）：每次切換都是事件，不另外找尖峰
        steps = [{"t_ns": ts[i], "from": arr[i - 1], "to": arr[i]} for i in range(1, n) if arr[i] != arr[i - 1]]
        out.update(levels=levels, step_count=len(steps), steps=steps)
        return out
    spikes = find_spikes(ts, arr)
    i = max(range(n - 1), key=lambda k: abs(arr[k + 1] - arr[k]))
    out.update(spike_count=len(spikes), spikes=spikes,
               max_jump={"t_ns": ts[i + 1], "from": arr[i], "to": arr[i + 1], "delta": arr[i + 1] - arr[i]})
    return out


def _state_key(v):
    if isinstance(v, tuple):
        return tuple(sorted(str(x) for x in v))
    return v


def state_text(v):
    """一個狀態值給人看的寫法（集合寫成 [a, b]、空字串寫成 ""），跟狀態跳轉的寫法一致。"""
    return _state_str(_state_key(v))


def state_features(points, window_end_ns):
    """狀態的跳轉與占比（跳轉全部列出；輸出前用 trim_changes 只留頭尾）。"""
    ts = [t for t, _ in points]
    vals = [_state_key(v) for _, v in points]
    transitions, dwell = [], {}
    seg_start, cur = ts[0], vals[0]
    for t, v in zip(ts[1:], vals[1:]):
        if v != cur:
            tr = {"t_ns": t, "from": _state_str(cur), "to": _state_str(v)}
            if isinstance(v, tuple) and isinstance(cur, tuple):
                tr["added"] = sorted(set(v) - set(cur))
                tr["removed"] = sorted(set(cur) - set(v))
            transitions.append(tr)
            dwell[cur] = dwell.get(cur, 0) + (t - seg_start)
            seg_start, cur = t, v
    end = max(window_end_ns, ts[-1])
    dwell[cur] = dwell.get(cur, 0) + (end - seg_start)
    total = sum(dwell.values()) or 1
    share = sorted(((_state_str(k), round(v / total, 3)) for k, v in dwell.items()), key=lambda x: -x[1])
    return {"kind": "state", "samples": len(vals), "first": _state_str(vals[0]),
            "last": _state_str(vals[-1]), "distinct": len(dwell), "transition_count": len(transitions),
            "transitions": transitions, "time_share": share[:6], "first_t_ns": ts[0]}


def _state_str(v):
    if isinstance(v, tuple):
        return "[" + ", ".join(str(x) for x in v) + "]"
    return '""' if v == "" else str(v)


def array_features(points):
    """陣列：長度的範圍；浮點數陣列另外量「每一則的元素平均」的數值特徵。points 的值是 ArrayPoint（array_point）或 tuple。"""
    lens, means = [], []
    for t, v in points:
        if isinstance(v, ArrayPoint):
            lens.append(v[0])
            if v[1] is not None:
                means.append((t, v[1]))
        elif isinstance(v, tuple):
            lens.append(len(v))
            nums = [float(x) for x in v if _is_num(x) and math.isfinite(float(x))]
            if nums:
                means.append((t, sum(nums) / len(nums)))
    out = {"kind": "array", "samples": len(points)}
    if lens:
        out["length_min"], out["length_max"] = min(lens), max(lens)
    if means:
        out["element_mean"] = numeric_features(means)
    return out


def entry_kind(values, hint):
    """一個項目的值序列 → numeric／state／array（同 toolkit：整數而且相異值 ≤10 當狀態跳轉）。"""
    if hint == "array" or any(isinstance(v, ArrayPoint) for v in values):
        return "array"
    if any(isinstance(v, tuple) for v in values):
        return "state" if hint in ("state", "set") or all(len(v) <= SET_MAX_LEN for v in values if isinstance(v, tuple)) else "array"
    if hint == "state" or any(isinstance(v, bool) for v in values):
        return "state"
    nums = [to_number(v) for v in values]
    if all(x is not None for x in nums):
        if hint in ("numeric", "vector", "matrix") and not all(_is_num(v) and isinstance(v, int) for v in values):
            return "numeric"
        if all(float(x).is_integer() for x in nums) and len(set(nums)) <= INT_STATE_MAX_DISTINCT:
            return "state"
        return "numeric"
    return "state"


def entry_name(key, label, desc):
    """項目的完整名稱：value → Key 本身；對照表的項目 → key[名稱]；向量分量 → key.x。"""
    if label == "value":
        return key
    if desc and (desc.get("map_by") or desc.get("category") == "kv"):
        return f"{key}[{label}]"
    return f"{key}.{label}"


def measure_key(entries, desc, window, key=""):
    """一個 Key 在一個時間窗的特徵：每個項目各自量（向量分量、對照表的每個名稱）。flags 是量到的變化的文字。
    特徵裡的跳轉、切換是完整的（發布方式要用全部的時間）；輸出前用 trim_changes。"""
    hint = desc.get("category") if desc else None
    out, flags = {}, []
    for label, points in entries.items():
        if not points:
            continue
        values = [v for _, v in points]
        kind = entry_kind(values, hint)
        name = entry_name(key, label, desc)
        if kind == "numeric":
            f = numeric_features([(t, to_number(v)) for t, v in points])
            if f["spike_count"]:
                flags.append(f"{name} 尖峰 {f['spike_count']} 個")
            if f.get("step_count"):
                flags.append(f"{name} 數值切換 {f['step_count']} 次（只有 {f['levels']} 種值）")
        elif kind == "array":
            f = array_features(points)
        else:
            f = state_features(points, window["end_ns"])
            if f["transition_count"]:
                flags.append(f"{name} 狀態跳轉 {f['transition_count']} 次")
        out[label] = f
    return out, flags


def change_times(features):
    """一個 Topic 量到的特徵裡，狀態跳轉與數值切換的時間（publish_pattern 判斷「每一則都帶著改變」用）。"""
    out = set()
    for f in features:
        out.update(tr["t_ns"] for tr in f.get("transitions") or ())
        out.update(s["t_ns"] for s in f.get("steps") or ())
    return out


def _keep(seq):
    head, tail = KEEP_CHANGES
    return list(seq) if len(seq) <= head + tail else list(seq[:head]) + list(seq[-tail:])


def trim_changes(f):
    """輸出用：跳轉、切換只留前 KEEP_CHANGES[0] 次與最後 KEEP_CHANGES[1] 次（transition_count、step_count 仍是總數）。"""
    if f.get("kind") == "state" and len(f.get("transitions") or ()) > sum(KEEP_CHANGES):
        return dict(f, transitions=_keep(f["transitions"]))
    if f.get("kind") == "numeric" and len(f.get("steps") or ()) > sum(KEEP_CHANGES):
        return dict(f, steps=_keep(f["steps"]))
    return f


def changed(f):
    """這個項目在時間窗內有沒有變化（有變化的才列在文字輸出裡；對照表常有幾十個不變的項目）。"""
    if f["kind"] == "state":
        return f["transition_count"] > 0
    if f["kind"] == "numeric":
        return not f["constant"]
    return True


def pattern_text(rate):
    """發布方式的一句話：「固定頻率（週期 0.1 秒）」「狀態改變時才發布」「不定期」。"""
    p = rate.get("pattern")
    if p == "periodic" and rate.get("period_sec"):
        return f"固定頻率（週期 {fmt_num(rate['period_sec'])} 秒）"
    return PATTERN_TEXT.get(p, p or "")


# ---- 門檻條件（--where）：「電壓有沒有低於 24、第一次是什麼時候、低於多久」由程式判斷，模型照抄 ----------------------------------------
_WHERE_OPS = {"<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b, "==": lambda a, b: a == b,
              "!=": lambda a, b: a != b, "<": lambda a, b: a < b, ">": lambda a, b: a > b}
_WHERE_RE = re.compile(r"^\s*([^\s<>=!]+)\s*(<=|>=|==|!=|<|>|=)\s*(.+?)\s*$")
_BOOL_WORDS = {"true": True, "false": False}


def parse_where(expr):
    """「voltage<24」「status.level[motor_left]>=2」「data.mode==RUNNING」→ ({field, op, value, text}, None)；看不懂回 (None, 錯誤說明)。
    大小比較的值要是數字；== 與 != 的值可以是數字、true／false 或文字（單一個 = 當成 ==）。"""
    m = _WHERE_RE.match(str(expr or ""))
    if not m:
        return None, (f"條件要寫成 欄位<值、欄位>=值、欄位==值（例如 voltage<24、data.mode==RUNNING），收到 {expr!r}；"
                      f"只是想看欄位有沒有變化不需要 --where，量測結果本來就列出每個欄位的變化")
    field, op, raw = m.groups()
    op = "==" if op == "=" else op
    raw = raw.strip().strip('"').strip("'")
    num = to_number(raw)
    if op in ("<", "<=", ">", ">=") and num is None:
        return None, f"條件 {expr!r}：大小比較要數字，收到 {raw!r}"
    value = num if num is not None else _BOOL_WORDS.get(raw.lower(), raw)
    return {"field": field, "op": op, "value": value, "text": f"{field}{op}{raw}"}, None


def _where_match(v, cond):
    """一筆的值符不符合條件：True／False；比不了（文字跟數字比大小、沒有值）回 None。陣列（ranges 這種）任一個元素符合就算符合。"""
    op, want = cond["op"], cond["value"]
    if isinstance(v, ArrayPoint):
        return None
    if isinstance(v, tuple):
        if op in ("==", "!=") and not isinstance(want, (int, float)):
            hit = _WHERE_OPS["=="](state_text(v), str(want))
            return hit if op == "==" else not hit
        res = [r for r in (_where_match(x, cond) for x in v) if r is not None]
        return any(res) if res else None
    if isinstance(want, bool):
        if not isinstance(v, bool):
            low = str(v).strip().lower()
            if low not in _BOOL_WORDS:
                return None
            v = _BOOL_WORDS[low]
        return _WHERE_OPS[op](v, want)
    if isinstance(want, (int, float)):
        x = None if isinstance(v, bool) else to_number(v)
        return None if x is None else _WHERE_OPS[op](x, float(want))
    return _WHERE_OPS[op](state_text(v), str(want))


def condition_features(points, cond, window_end_ns=None):
    """一個項目的值序列 [(t, v)] 跟一個條件 → 幾筆符合、第一筆符合（時間、值、第幾筆）與它的前一筆、符合的時段（連續符合的幾筆算一段：
    從第一筆到最後一筆）、符合的時間共幾秒（每一筆的值維持到下一筆，最後一筆到 window_end_ns）、第一筆符合之後是不是一直符合。"""
    total, matched, unknown, intervals, first, prev = len(points), 0, 0, [], None, None
    held_ns, cur = 0, None
    for i, (t, v) in enumerate(points):
        ok = _where_match(v, cond)
        nxt = points[i + 1][0] if i + 1 < total else (window_end_ns if window_end_ns is not None else t)
        if ok is None:
            unknown += 1
            cur = None
            continue
        if ok:
            matched += 1
            held_ns += max(0, nxt - t)
            if first is None:
                first = {"t_ns": t, "value": v, "index": i + 1}
                if i > 0:
                    prev = {"t_ns": points[i - 1][0], "value": points[i - 1][1], "index": i}
            if cur is None:
                cur = [t, t]
                intervals.append(cur)
            cur[1] = t
        else:
            cur = None
    after = first is not None and all(_where_match(v, cond) for _, v in points[first["index"] - 1:])
    return {"kind": "where", "cond": cond["text"], "total": total, "matched": matched, "uncomparable": unknown, "first": first,
            "prev": prev, "intervals": [tuple(x) for x in intervals], "held_sec": round(held_ns / 1e9, 3), "stays_after_first": after}


def where_on_series(cond, keys, descs, series, end_ns, base_ns, index_of=None):
    """一個 --where 條件 → condition_features 的結果＋line（給人看的一行）。條件的欄位對到量到的項目：Key 本身、Key[名稱]（依名稱展開的）、
    向量分量（linear.x），大小寫不同也認；對不到時 line 列出可以用的名稱。index_of＝{時間: 第幾則}（ROS2_topic_echo 的 #序號）。"""
    names = {}
    for k, d in zip(keys, descs):
        for lab, pts in series.get(k, {}).items():
            names[entry_name(k, lab, d)] = pts
            if lab == "value":
                names[k] = pts
    pts = names.get(cond["field"])
    if pts is None:
        pts = {n.lower(): p for n, p in names.items()}.get(cond["field"].lower())
    if pts is None:
        avail = sorted(names)
        return {"kind": "where", "cond": cond["text"], "found": False,
                "line": f"條件 {cond['text']}：找不到欄位「{cond['field']}」（可以用的名稱：{'、'.join(avail[:20])}"
                        + (f"…共 {len(avail)} 個" if len(avail) > 20 else "") + "）"}
    res = condition_features(pts, cond, end_ns)
    if index_of:
        for r in (res["first"], res["prev"]):
            if r:
                r["index"] = index_of.get(r["t_ns"], r["index"])
    res["line"] = condition_line(cond["field"], res, base_ns, with_index=bool(index_of))
    return res


def _value_text(v):
    """條件結論裡一筆的值：陣列照原本的順序列（前 6 個），其他同 state_text。"""
    if isinstance(v, tuple):
        return "[" + ", ".join(fmt_num(x) if _is_num(x) else str(x) for x in v[:6]) + (", …" if len(v) > 6 else "") + "]"
    return state_text(v)


def condition_line(name, res, base_ns, with_index=False):
    """condition_features → 一行結論（[+秒]＝距離 base_ns；with_index：附第幾筆，ROS2_topic_echo 的原始訊息以 #序號 標記）。"""
    head = f"條件 {res['cond']}（{name}）：{res['total']} 筆中 {res['matched']} 筆符合"
    if res["uncomparable"]:
        head += f"（{res['uncomparable']} 筆比不了：值不是數字、或沒有這個欄位）"
    if not res["first"]:
        return head
    f, p = res["first"], res["prev"]
    idx = (lambda r: f" #{r['index']}") if with_index else (lambda r: "")
    parts = [head, f"第一筆符合{idx(f)} {fmt_rel(f['t_ns'], base_ns)}（值 {short(_value_text(f['value']), 60)}）"]
    if p:
        parts.append(f"前一筆{idx(p)} {fmt_rel(p['t_ns'], base_ns)} 不符合（值 {short(_value_text(p['value']), 60)}）")
    if res["stays_after_first"]:
        parts.append("之後一直符合到最後一筆")
    else:
        iv = "、".join(f"{fmt_rel(a, base_ns)}～{fmt_rel(b, base_ns)}" if a != b else fmt_rel(a, base_ns) for a, b in res["intervals"][:8])
        parts.append(f"符合的時段 {len(res['intervals'])} 段：{iv}" + ("…" if len(res["intervals"]) > 8 else ""))
    parts.append(f"符合的時間共 {res['held_sec']} 秒")
    return "；".join(parts)


def feature_lines(label, f, base_ns, indent="     ", more="見 --json"):
    """一個項目的特徵 → 給人或模型看的一兩行（數字由程式算好）。"""
    if f["kind"] == "numeric":
        if f["constant"]:
            return [f"{indent}{label}：常數 {fmt_num(f['first'])}（{f['samples']} 筆）"]
        line = (f"{indent}{label}：min {fmt_num(f['min'])}（{fmt_rel(f['min_t_ns'], base_ns)}）  max {fmt_num(f['max'])}"
                f"（{fmt_rel(f['max_t_ns'], base_ns)}）  mean {fmt_num(f['mean'])}  std {fmt_num(f['std'])}  "
                f"slope {fmt_num(f['slope_per_sec'])}/s  首 {fmt_num(f['first'])}→末 {fmt_num(f['last'])}（{f['samples']} 筆）")
        lines = [line]
        if f["spike_count"]:
            sp = "、".join(f"{fmt_t(s['t_ns'])}[{fmt_rel(s['t_ns'], base_ns)}]={fmt_num(s['value'])}（前後約 {fmt_num(s['baseline'])}）"
                          for s in f["spikes"][:4])
            lines.append(f"{indent}  尖峰（單獨幾筆跳出去又回來）{f['spike_count']} 個：{sp}")
        j = f.get("max_jump")
        if f.get("step_count"):
            st = "、".join(f"{fmt_t(s['t_ns'])}[{fmt_rel(s['t_ns'], base_ns)}] {fmt_num(s['from'])}→{fmt_num(s['to'])}"
                          for s in f["steps"][:6])
            lines.append(f"{indent}  數值切換 {f['step_count']} 次（只有 {f['levels']} 種值）：{st}"
                         + (f"…其餘 {f['step_count'] - 6} 次{more}" if f["step_count"] > 6 else ""))
        elif j and abs(j["delta"]) > 0:
            lines.append(f"{indent}  最大跳變 {fmt_num(j['from'])}→{fmt_num(j['to'])} @ {fmt_t(j['t_ns'])}[{fmt_rel(j['t_ns'], base_ns)}]")
        return lines
    if f["kind"] == "array":
        s = f"{indent}{label}：陣列（{f['samples']} 筆"
        if "length_min" in f:
            s += f"，長度 {f['length_min']}～{f['length_max']}"
        s += "）"
        lines = [s]
        if f.get("element_mean"):
            em = f["element_mean"]
            lines.append(f"{indent}  元素平均：min {fmt_num(em['min'])} max {fmt_num(em['max'])} mean {fmt_num(em['mean'])} "
                         f"std {fmt_num(em['std'])}" + (f"，尖峰 {em['spike_count']} 個" if em["spike_count"] else ""))
        return lines
    share = "、".join(f"{v} {round(p * 100)}%" for v, p in f["time_share"][:4])
    if not f["transition_count"]:
        return [f"{indent}{label}：狀態不變 = {short(f['first'], 80)}（{f['samples']} 筆）"]
    lines = [f"{indent}{label}：狀態跳轉 {f['transition_count']} 次（首 {short(f['first'], 60)} → 末 {short(f['last'], 60)}；"
             f"占比 {share}）"]
    for tr in f["transitions"][:6]:
        extra = ""
        if "added" in tr:
            extra = "（" + "；".join(x for x in (f"+{', '.join(tr['added'])}" if tr["added"] else "",
                                                 f"-{', '.join(tr['removed'])}" if tr["removed"] else "") if x) + "）"
        lines.append(f"{indent}  {fmt_t(tr['t_ns'])}[{fmt_rel(tr['t_ns'], base_ns)}] {short(tr['from'], 50)} → {short(tr['to'], 50)}{extra}")
    if f["transition_count"] > 6:
        lines.append(f"{indent}  …其餘 {f['transition_count'] - 6} 次{more}")
    return lines


# =====================================================================================================================
# 主機端：輸出的收尾
# =====================================================================================================================


def finalize_output(text, note=""):
    """主機端：note（略過的參數…）放在最後的狀態標記之前——harness 只認輸出最後連續的標記行。"""
    out = text.rstrip().splitlines()
    k = len(out)
    while k > 0 and out[k - 1].startswith("[TARGET_CONTAINER]"):
        k -= 1
    body, markers = out[:k], out[k:]
    if note.strip():
        body.append(note.strip())
    return "\n".join(body + markers)
