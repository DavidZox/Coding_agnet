"""打包（紀錄與記憶的一部分）：一整個紀錄資料夾（harness 的 logs/、調度系統的 log）遮掉名稱與位址，做成可以給外面的模型讀的複本；全部是程式、不叫 AI
（框架討論紀錄〈成長〉、第一百二十四次之十四；使用者 2026-12-22「真實場域的紀錄先不給外面的強模型看…先由程式遮掉名稱與位址」，2026-12-30「我給你原始log以後
你用這個腳本後在讀就看不到這些資訊了」）。
用法：原始的資料夾放在這台，python3 web_console.py --pack <資料夾>；外面的模型只讀印出來的「遮好的」資料夾。程式印的只有數量與路徑（沒有原名；出錯只印錯的種類），
有原名的檢查清單只給使用者看。
- 名字從紀錄自己找（在別台打包時連不到原來那一台的系統）：讀法檔的 mask 一節寫每一種名字在哪裡——程式記下的名單（list：第一關每一句記的 roster 的 listed 與
  hits；senders 是誰送的那一行，walker.SENT）、事件的 key=value 的欄位（fields；harness 的工具結果與調度系統的 ROS log 是同一種寫法）、「<字>「名字」」（after）；
  加上使用者的字表（logs/打包/字表.txt，第一次打包時寫好說明）與以前打包找到的（對照表）。JSON 的鍵不照著找（harness 自己的紀錄裡 task 是人問的那一句）。
- 位址照固定的樣式換：網址（主機、帳號、密碼）、信箱、user@主機、網卡、IP（本機的 127.x、0.0.0.0、::1 不換）、家目錄的使用者；密碼、金鑰、權杖的值換成 ＊遮掉＊。
- 代號照種類編號（車01），對照表 logs/打包/對照表.json 每一次沿用：同一個名字每一包都是同一個代號。名字有空白、開頭是英文加數字的（K7 測試：兩站）開頭那一段
  也換成同一個代號（人常只說開頭）。長的先換；英文數字開頭、結尾的名字前後不能再接英文數字（K1 不算 K10 的一部分）；純數字、只有一個字的不換（會換到
  不相干的字），列在檢查清單。中文寫成 \\u 碼的（JSON 的 ensure_ascii，兩層的也算）先還原成字再換（JSON 照樣讀得懂；不還原，英文名字的邊界會算錯）。
- 換完再查一次（程式）：每一個檔（連路徑）照原名與位址的樣式再找（\\u 碼還原了也找），還找得到的檔不放進「遮好的」（放在旁邊的 沒遮乾淨的/，只留在這台）。
- 輸出 logs/打包/<時間>/：遮好的/（只有這個給外面讀；檔名、資料夾名也換；遮名稱說明.md 寫換了哪幾種、各幾個、從哪裡找到的、沒放進來的檔與原因、還有哪些欄位
  沒換——不寫原名）與 檢查清單.md（原名→代號、從哪裡來、換了幾次——只留在這台）。原來的資料夾不改；捷徑不跟；讀不成文字的（圖片、壓縮檔）不放進去；
  叫「打包」的資料夾（打包出來的）不算進去。"""
import ipaddress
import json
import os
import re
import shutil
import sys
import time
import traceback

from ..common import settings
from ..common.config import PACK_DIRNAME
from ..retrieval import walker

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # 專案的根：agent_core/records/ 往上兩層
HIDE = "＊遮掉＊"
MASKED, ASIDE, CHECKLIST, README, CODES, WORDS, ERRORS = "遮好的", "沒遮乾淨的", "檢查清單.md", "遮名稱說明.md", "對照表.json", "字表.txt", "錯誤.txt"
WORDS_HELP = """# 打包時要遮的字（python3 web_console.py --pack）：一行一個，前面可以寫種類和一個空白（例：「帳號 王小明」「點 二號倉入口」），沒寫種類的叫「名稱」；
# 「不遮 <字>」是不換的（例：點的名字剛好是常用的字）。紀錄裡找得到的（第一關的名單、事件的欄位、位址的樣式）不用寫；檢查清單裡看到漏掉的再寫進來，重新打包一次。
"""
HIT_LISTS = {"car": "cars", "point": "points", "thing": "things"}       # 第一關對到的名字的種類（roster 的 kind）→ 名單的哪一份（讀法檔 mask 的 list）
OLD = "以前打包找到的"
_W = "A-Za-z0-9_"
_BEARER = re.compile(r"(?i)(?<![A-Za-z0-9])(bearer\s+)(?!＊)([A-Za-z0-9._~+/=-]{8,})")
_SECRET_KEYS = r"(?:pg)?passw(?:or)?d|pgpass|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|authorization"
_SECRET = re.compile(rf"(?i)(?<![A-Za-z0-9])({_SECRET_KEYS})(?![A-Za-z0-9])" r"(\\?\"?\s*[:=]\s*)(\\?\"?)(?!＊)([^\s\"'\\,;}\]\u0080-\U0010ffff]+)")
_SECRET_Q = re.compile(rf"(?i)(?<![A-Za-z0-9])({_SECRET_KEYS})(?![A-Za-z0-9])" r"(\\?\"?\s*[:=]\s*)(\\?\"|')(?!＊)([^\"'\\\n]{1,200})(?=\3)")
_SECRET_ZH = re.compile(r"(密碼|密鑰|金鑰|權杖)(\s*[:：=]\s*)(?!＊)([^\s\"'\\,;\u0080-\U0010ffff]+)")
_URL = re.compile(r"(?i)(?<![A-Za-z0-9+.-])([a-z][a-z0-9+.-]*://)(?:([^\s/:@\"'<>\\]+)(?::([^\s/@\"'<>\\]*))?@)?(\[[0-9a-f:.]+\]|[a-z0-9._~%-]+)")
_EMAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
_USER_AT = re.compile(r"(?<![\w.@-])([a-z_][a-z0-9_.-]{0,31})@([A-Za-z][A-Za-z0-9-]{1,62})(?![\w.@-])")
_MAC = re.compile(r"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])")
_IPV6 = re.compile(r"(?<![0-9A-Za-z:.])(?=(?:[0-9A-Fa-f]*:){2})[0-9A-Fa-f:]+(?![0-9A-Za-z:]|\.\d)")
_IPV4 = re.compile(r"(?<![0-9.])(?:\d{1,3}\.){3}\d{1,3}(?![0-9]|\.\d)")
_HOME = re.compile(r"(/home/|/Users/|[A-Za-z]:(?:\\\\|\\)Users(?:\\\\|\\))([^/\\\s\"'<>:]+)")
_FIELD = re.compile(r"(?<![\w.])([A-Za-z_]\w*)=(?:\"((?:[^\"\\]|\\.)*)\"|([^\s\"'=\\&|｜，。；、「」]+))")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_LEAD = re.compile(r"(?=[A-Za-z0-9_-]*[A-Za-z])(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{2,}")
_EXT = re.compile(r"([^\s./\\]+)\.[A-Za-z][A-Za-z0-9]{1,9}")
_UNI = re.compile(r"\\u([0-9a-fA-F]{4})")
_PAIR = re.compile(r"(?<!\\)(\\+)u([dD][89abAB][0-9a-fA-F]{2})\1u([dD][c-fC-F][0-9a-fA-F]{2})")
_ONE = re.compile(r"(?<!\\)(\\+)u([0-9a-fA-F]{4})")
_QUOTED = re.compile(r"「([^「」\n]{1,60})」")
_SENT = re.compile(re.escape(walker.SENT) + r"([^，。\n]{1,80})，")
_NOT_NAMES = {"-", "none", "null", "true", "false", "unknown", "n/a"}
_TAIL = ".,;:)]}）」』。，；："                                       # 句子裡接在值後面的標點（不算名字的一部分）


class Codes:
    """名字 → 代號（對照表.json，每一次打包沿用）：同一個名字只有一個代號（先登記的種類算）；這一次從哪裡找到的記在 source（「種類：細節」）。"""

    def __init__(self, path):
        self.path, self.source = path, {}
        try:
            with open(path, encoding="utf-8") as f:
                self.table = {k: dict(v) for k, v in (json.load(f).get("codes") or {}).items()}
        except FileNotFoundError:
            self.table = {}

    def of(self, name):
        return next((rows[name] for rows in self.table.values() if name in rows), None)

    def add(self, kind, name, source, code=None):
        """登記一個名字 → 代號（已經有的照舊；code 給了是開頭那一段跟整個名字用同一個）。"""
        have = self.of(name)
        if have is None:
            rows = self.table.setdefault(kind, {})
            used = [int(c[len(kind):]) for c in rows.values() if c.startswith(kind) and c[len(kind):].isdigit()]
            have = code or f"{kind}{max(used, default=0) + 1:02d}"
            rows[name] = have
        self.source.setdefault(name, source)
        return have

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"說明": "名字 → 代號（python3 web_console.py --pack 每一次沿用）；只留在這台，不要給外面", "codes": self.table}, f, ensure_ascii=False, indent=1)


def usable(value, keep=()):
    """紀錄裡找到的值能不能當名字換：空的、純數字、只有一個字、太長、編號（UUID、工作項的 a::b）、路徑與網址、佔位的字（<名字>、…）、時間、不遮的都不換。"""
    v = value.strip()
    return bool(v) and v.lower() not in _NOT_NAMES and v not in keep and len(v) >= 2 and len(v) <= 80 and not re.fullmatch(r"[\d.:+-]+", v) \
        and not _UUID.search(v) and "::" not in v and not re.search(r"[/\\<>{}…]", v) and not re.match(r"\d{4}-\d{2}-\d{2}", v)


def _stem(value):
    """檔名的值（讀法檔寫 stem 的那一種，例：地圖的 .geojson、.png）換的是去掉副檔名的那一段：同一張地圖的幾個檔是同一個代號。"""
    m = _EXT.fullmatch(value)
    return m.group(1) if m else value


def _unescape(text):
    return _UNI.sub(lambda m: chr(int(m.group(1), 16)), text)


def _decode(text):
    """寫出去的字：\\u 碼寫的非英文字還原成字（前面的反斜線是單數的：一個是這一層的，其他是寫成字的反斜線，照留；兩個、四個、八個是一層包一層的 JSON）；
    英文範圍的不動（\\u0022 是引號，還原了 JSON 就壞了）。"""
    if "\\u" not in text:
        return text

    def put(n, ch, whole):
        return "\\" * (n - 1) + ch if n % 2 else ch if n in (2, 4, 8) else whole

    def pair(m):
        ch = chr(0x10000 + ((int(m.group(2), 16) - 0xD800) << 10) + int(m.group(3), 16) - 0xDC00)
        return ch if len(m.group(1)) in (1, 2, 4, 8) else m.group(0)

    def one(m):
        c = int(m.group(2), 16)
        return put(len(m.group(1)), chr(c), m.group(0)) if c >= 0x80 and not 0xD800 <= c < 0xE000 else m.group(0)
    return _ONE.sub(one, _PAIR.sub(pair, text))


def _view(text):
    """找名字用的字（不寫出去）：JSON 字串裡的 \\" \\n \\t 與 \\u 碼還原，事件的 key=value 與「」才找得到。"""
    return _unescape(text).replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t")


def _views(text):
    """再查一次用的字：原來的、\\u 碼還原一層、兩層（JSON 裡又包一層 JSON 的）。"""
    out = [text]
    if "\\u" in text:
        out.append(_unescape(text))
        twice = _unescape(out[1].replace("\\\\", "\\"))
        out += [twice] if twice != out[1] else []
    return out


def _ipv4(text):
    """像 IPv4 的那一段要不要換：合法、不是本機（127.x）或全零。"""
    try:
        ip = ipaddress.IPv4Address(text)
    except ValueError:
        return False
    return not (ip.is_loopback or ip.is_unspecified)


def _ipv6(text):
    """像 IPv6 的那一段要不要換：合法、不是本機或全零；沒有英文字母的至少要四段（1::1、12:30:45 這種是編號或時間）。"""
    try:
        ip = ipaddress.IPv6Address(text)
    except ValueError:
        return False
    return not (ip.is_loopback or ip.is_unspecified) and (bool(re.search("[a-fA-F]", text)) or text.count(":") >= 4)


def _local(host):
    """網址的主機是本機的（localhost、127.x、::1、0.0.0.0）：不換。"""
    h = host.strip("[]").rstrip(".").lower()
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return h in ("localhost", "localhost.localdomain")
    return ip.is_loopback or ip.is_unspecified


def _kept(m):
    """密碼那一類的鍵後面不用遮的值：JSON 的 true、false、null、數字（"password": null 不是密碼）。"""
    return '"' in m.group(2) and not m.group(3) and bool(re.fullmatch(r"true|false|null|-?\d+(?:\.\d+)?", m.group(4)))


def rules(skills_dir):
    """登記的系統的讀法檔（有 mask 一節的）→ ({種類: {"list", "fields", "not", "after"（每一格是 set）, "stem"}}, [讀不懂的讀法檔])：好幾個系統寫同一種的併起來。"""
    from skills_system.scripts._api_common import service_files
    out, bad = {}, []
    for svc, path in service_files(skills_dir).items():
        try:
            with open(path, encoding="utf-8") as f:
                mask = json.load(f).get("mask") or {}
        except (OSError, ValueError) as e:
            bad.append(f"{svc}：{type(e).__name__}")
            continue
        for kind, rule in mask.items():
            if kind.startswith("_") or not isinstance(rule, dict):
                continue
            r = out.setdefault(kind, {"list": set(), "fields": set(), "not": set(), "after": set(), "stem": False})
            r["list"] |= {rule["list"]} if rule.get("list") else set()
            r["stem"] = r["stem"] or bool(rule.get("stem"))
            for key in ("fields", "not", "after"):
                r[key] |= set(rule.get(key) or [])
    return out, bad


def read_words(path):
    """字表 → ([(種類, 名字)], {不遮的字})；沒有這個檔就寫一份說明（下一次照它加）。"""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(WORDS_HELP)
        return [], set()
    items, keep = [], set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            kind, _, name = line.partition(" ")
            if not name.strip():
                kind, name = "名稱", line
            (keep.add(name.strip()) if kind == "不遮" else items.append((kind, name.strip())))
    return items, keep


def _walk(src, skip):
    """要打包的檔 → ([相對路徑], [(相對路徑, 為什麼不放)])：照名字排；捷徑不跟、不放；叫「打包」的資料夾與 skip（打包的資料夾自己）不算。"""
    files, left = [], []
    for here, dirs, names in os.walk(src):
        rel, keep = os.path.relpath(here, src), []
        for d in sorted(dirs):
            full, r = os.path.join(here, d), os.path.normpath(os.path.join(rel, d))
            if os.path.islink(full):
                left.append((r, "捷徑（不跟）"))
            elif d == PACK_DIRNAME or os.path.abspath(full) == skip:
                left.append((r, "打包出來的（不算）"))
            else:
                keep.append(d)
        dirs[:] = keep
        for n in sorted(names):
            r = os.path.normpath(os.path.join(rel, n))
            (left.append((r, "捷徑（不跟）")) if os.path.islink(os.path.join(here, n)) else files.append(r))
    return files, left


def _read(path):
    """讀成文字 → (字, "")；讀不成文字（有 NUL、不是 UTF-8）或讀不到的 → (None, 為什麼)。"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        return None, f"讀不到（{type(e).__name__}）"
    if b"\x00" in data[:8192]:
        return None, "讀不成文字（圖片、壓縮檔…）"
    try:
        return data.decode("utf-8"), ""
    except UnicodeDecodeError:
        return None, "讀不成文字（不是 UTF-8）"


class Masker:
    """換名字與位址：names 是 {名字: 代號}（長的先換；英文數字開頭、結尾的前後不能再接英文數字），位址照樣式、遇到新的當場登記代號。
    where（哪一個檔）給了才記換了幾次。"""

    def __init__(self, codes, names):
        self.codes, self.counts, self.files, self.lookup = codes, {}, {}, dict(names)
        parts = [(rf"(?<![{_W}])" if re.match(rf"[{_W}]", n) else "") + re.escape(n) + (rf"(?![{_W}])" if re.search(rf"[{_W}]$", n) else "")
                 for n in sorted(self.lookup, key=len, reverse=True)]
        self.names = re.compile("|".join(parts)) if parts else None

    def _code(self, kind, value, where, code=None):
        code = code or self.codes.add(kind, value, "位址的樣式：" + kind)
        if where is not None:
            self.counts[code] = self.counts.get(code, 0) + 1
            self.files.setdefault(code, set()).add(where)
        return code

    def _host(self, host, where):
        if _local(host):
            return host
        h = host.strip("[]").lower()
        try:
            ipaddress.ip_address(h)
        except ValueError:
            return self._code("主機", h, where)
        return self._code("位址", h, where)

    def _url(self, m, where):
        scheme, user, pw, host = m.groups()
        bare = host.rstrip(".")
        auth = (self._code("帳號", user, where) + (f":{HIDE}" if pw is not None else "") + "@") if user else ""
        return scheme + auth + self._host(bare, where) + host[len(bare):]

    def text(self, s, where=None):
        """一段字 → 換好的字。"""
        s = _BEARER.sub(lambda m: m.group(1) + HIDE, s)
        s = _SECRET_Q.sub(lambda m: m.group(1) + m.group(2) + m.group(3) + HIDE, s)
        s = _SECRET.sub(lambda m: m.group(0) if _kept(m) else m.group(1) + m.group(2) + m.group(3) + HIDE, s)
        s = _SECRET_ZH.sub(lambda m: m.group(1) + m.group(2) + HIDE, s)
        s = _URL.sub(lambda m: self._url(m, where), s)
        s = _EMAIL.sub(lambda m: self._code("信箱", m.group(0), where), s)
        s = _USER_AT.sub(lambda m: self._code("帳號", m.group(1), where) + "@" + self._host(m.group(2), where), s)
        s = _MAC.sub(lambda m: self._code("網卡", m.group(0).lower(), where), s)
        s = _IPV6.sub(lambda m: self._code("位址", m.group(0).lower(), where) if _ipv6(m.group(0)) else m.group(0), s)
        s = _IPV4.sub(lambda m: self._code("位址", m.group(0), where) if _ipv4(m.group(0)) else m.group(0), s)
        s = _HOME.sub(lambda m: m.group(1) + self._code("使用者", m.group(2), where), s)
        if self.names:
            s = self.names.sub(lambda m: self._code("", "", where, code=self.lookup[m.group(0)]), s)
        return s

    def path(self, rel, where=None):
        """相對路徑 → 每一段都換好的路徑。"""
        return os.path.join(*[self.text(p, where) for p in rel.split(os.sep)])


def collect(src, files, rules, keep):
    """第一遍：紀錄裡寫明是名字的 → ([(種類, 名字, 從哪裡來)], {沒換的欄位: {值: 次數}}, [(讀不成文字的相對路徑, 為什麼)])。"""
    found, other, unread = [], {}, []
    fields = {f: kind for kind, r in rules.items() for f in r["fields"]}
    lists = {name: kind for kind, r in rules.items() for name in r["list"]}
    after = [(re.compile(re.escape(w) + r"\s*「([^「」\n]{1,60})」"), kind, w) for kind, r in rules.items() for w in sorted(r["after"])]
    for rel in files:
        text, why = _read(os.path.join(src, rel))
        if text is None:
            unread.append((rel, why))
            continue
        view = _view(text)
        for m in _FIELD.finditer(view):
            key, value = m.group(1), m.group(2) if m.group(2) is not None else m.group(3)
            kind = fields.get(key)
            for v in (value.split(",") if kind else [value]):
                v = v.strip().rstrip(_TAIL)
                v = _stem(v) if kind and rules[kind]["stem"] else v
                if kind and usable(v, keep | rules[kind]["not"]):
                    found.append((kind, v, f"事件的欄位：{key}"))
                elif not kind and usable(v, keep) and _named(v) and not re.fullmatch(_SECRET_KEYS, key, re.I):
                    other.setdefault(key, {})
                    other[key][v] = other[key].get(v, 0) + 1
        for rx, kind, word in after:
            found += [(kind, m.group(1).strip(), f"固定說法：{word}「…」") for m in rx.finditer(view) if usable(m.group(1), keep)]
        if "senders" in lists:
            found += [(lists["senders"], m.group(1).strip(), "固定說法：誰送的") for m in _SENT.finditer(view)
                      if m.group(1).strip() != walker.NO_SENDER and usable(m.group(1), keep)]
        if '"hits"' in text:
            found += [x for doc in _docs(rel, text) for x in _roster(doc, lists)]
    return found, other, unread


def _docs(rel, text):
    """JSON 的檔（.json 整份、.jsonl 一行一份）→ 讀得懂的那幾份；別的檔沒有。"""
    out = []
    for line in [text] if rel.endswith(".json") else text.splitlines() if rel.endswith(".jsonl") else []:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _roster(doc, lists):
    """一份 JSON 裡第一關的名單紀錄（job 的 roster：有 hits 與 have 的那一層）→ [(種類, 名字, 從哪裡來)]：listed 是那一句讀到的整份名單；hits 是對到的
    （車是 key，點與工作是 what 的「」裡的名字）。種類照讀法檔 mask 的 list。"""
    out, stack = [], [doc]
    while stack:
        x = stack.pop()
        if isinstance(x, list):
            stack += x
            continue
        if not isinstance(x, dict):
            continue
        stack += list(x.values())
        if not (isinstance(x.get("hits"), dict) and isinstance(x.get("have"), dict)):
            continue
        for got in (x.get("listed") or {}).values():
            for name, items in (got.items() if isinstance(got, dict) else []):
                out += [(lists[name], str(i), f"第一關的名單：{name}") for i in (items if isinstance(items, list) else []) if name in lists and i]
        for hits in x["hits"].values():
            for h in (hits if isinstance(hits, list) else []):
                name = HIT_LISTS.get(h.get("kind")) if isinstance(h, dict) else None
                if name in lists:
                    said = [str(h.get("key") or "")] if name == "cars" else _QUOTED.findall(str(h.get("what") or ""))
                    out += [(lists[name], s, "第一關對到的名字") for s in said if s]
    return out


def _named(value):
    """沒寫是名字的欄位裡，像名字的值（列在檢查清單給人看）：有中文、英文夾數字、有大寫的；全小寫的英文字（free、auto 這種選項）不列。"""
    return bool(re.search(r"[\u3400-\u9fff]", value) or _LEAD.fullmatch(value) or re.search(r"[A-Z]", value))


def _names(codes, items, keep):
    """要換的名字 → ({名字: 代號}, [(種類, 名字, 從哪裡來)：太短或純數字、不換的])：對照表裡以前找到的也換；先到的種類算（字表放最前面）；
    名字有空白、開頭是英文加數字的，開頭那一段也換成同一個代號。"""
    names, skipped, seen = {}, [], set()
    old = [(kind, name, OLD) for kind, rows in codes.table.items() for name in rows]
    for kind, name, source in items + old:
        name = name.strip()
        if not name or name in keep or name in names or name in seen:
            continue
        if len(name) < 2 or re.fullmatch(r"[\d.]+", name):
            seen.add(name)
            skipped += [] if source == OLD else [(kind, name, source)]
            continue
        names[name] = codes.add(kind, name, source)
        lead = name.split()[0] if len(name.split()) > 1 else ""
        if _LEAD.fullmatch(lead) and lead not in keep and lead not in names:
            names[lead] = codes.add(kind, lead, f"開頭：{name}", code=names[name])
    return names, skipped


def _still(text, masker, codes):
    """換好的字裡還找得到的原名與位址 → [(什麼, 那一段)]（最多 5 段）：原來的、\\u 碼還原了的都找；代號本身不算。"""
    hits = []
    for view in _views(text):
        hits += [("名字", m.group(0)) for m in (masker.names.finditer(view) if masker.names else []) if m.group(0) not in codes]
        hits += [("信箱", m.group(0)) for m in _EMAIL.finditer(view)] + [("網卡", m.group(0)) for m in _MAC.finditer(view)]
        hits += [("位址", m.group(0)) for m in _IPV4.finditer(view) if _ipv4(m.group(0))] + [("位址", m.group(0)) for m in _IPV6.finditer(view) if _ipv6(m.group(0))]
        hits += [("網址", m.group(0)) for m in _URL.finditer(view) if not _local(m.group(4))] + [("帳號", m.group(0)) for m in _USER_AT.finditer(view)]
        hits += [("家目錄", m.group(0)) for m in _HOME.finditer(view) if m.group(2) not in codes]
        hits += [("密碼", m.group(0)) for m in _SECRET.finditer(view) if not _kept(m)] + [("密碼", m.group(0)) for m in _SECRET_ZH.finditer(view)]
        hits += [("密碼", m.group(0)) for m in _SECRET_Q.finditer(view)]
        hits += [("權杖", m.group(0)) for m in _BEARER.finditer(view)]
        if hits:
            break
    return hits[:5]


def recheck(masked, written, masker):
    """換完再查一次 → [(原來的相對路徑, 遮好的相對路徑, [(什麼, 那一段)])]：每一個寫好的檔與它的路徑還找得到原名或位址的。"""
    codes = {c for rows in masker.codes.table.values() for c in rows.values()}
    out = []
    for rel, out_rel in written:
        text, _ = _read(os.path.join(masked, out_rel))
        hits = _still(out_rel, masker, codes) + _still(text or "", masker, codes)
        out += [(rel, out_rel, hits[:5])] if hits else []
    return out


def pack(src, out_root, stamp, rules):
    """打包 src → 報告：rules 是 rules() 的第一個值（讀法檔的 mask 一節併起來的；測試換成假的）。中途出錯時遮好的那一份刪掉再丟出去（寫了一半的沒有再查過）。"""
    src, out_root = os.path.abspath(src), os.path.abspath(out_root)
    where = os.path.join(out_root, stamp)
    while os.path.exists(where):
        where += "_"
    masked, aside = os.path.join(where, MASKED), os.path.join(where, ASIDE)
    files, left = _walk(src, out_root)
    codes = Codes(os.path.join(out_root, CODES))
    words, keep = read_words(os.path.join(out_root, WORDS))
    found, other, unread = collect(src, files, rules, keep)
    names, skipped = _names(codes, [(k, n, "字表") for k, n in words] + found, keep)
    masker, gone, written, taken = Masker(codes, names), {rel for rel, _ in unread}, [], set()
    os.makedirs(masked)
    try:
        for rel in files:
            text, _ = _read(os.path.join(src, rel)) if rel not in gone else (None, "")
            if text is None:
                continue
            out_rel = masker.path(rel, rel)
            while out_rel in taken:
                out_rel += "_"
            taken.add(out_rel)
            target = os.path.join(masked, out_rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as f:
                f.write(masker.text(_decode(text), rel))
            written.append((rel, out_rel))
        dirty = recheck(masked, written, masker)
        for _, out_rel, _ in dirty:
            os.makedirs(os.path.dirname(os.path.join(aside, out_rel)), exist_ok=True)
            shutil.move(os.path.join(masked, out_rel), os.path.join(aside, out_rel))
        codes.save()
        every = {c for rows in codes.table.values() for c in rows.values()}
        shown = {rel: masker.path(rel) for rel in [r for r, _ in left + unread] + [r for r, _, _ in dirty]}
        report = {"src": src, "where": where, "masked": masked, "aside": aside, "checklist": os.path.join(where, CHECKLIST), "files": len(written) - len(dirty),
                  "left": left + unread, "dirty": dirty, "skipped": skipped, "other": other, "counts": masker.counts, "in": masker.files, "codes": codes,
                  "listed": sum(1 for _, _, how in found if how.startswith("第一關的名單")), "codes_file": codes.path, "words_file": os.path.join(out_root, WORDS),
                  "shown": {rel: "（這個檔的路徑換不乾淨，不寫）" if _still(p, masker, every) else p for rel, p in shown.items()}}
        with open(os.path.join(masked, README), "w", encoding="utf-8") as f:
            f.write(readme(report))
        with open(report["checklist"], "w", encoding="utf-8") as f:
            f.write(checklist(report))
    except BaseException:
        shutil.rmtree(masked, ignore_errors=True)
        raise
    return report


def _used(report):
    """這一次換到的 → [(種類, 代號, 原名)]（照對照表；代號一樣的原名都列）。"""
    return sorted(((kind, code, name) for kind, rows in report["codes"].table.items() for name, code in rows.items() if code in report["counts"]),
                  key=lambda x: (x[0], x[1], -len(x[2])))


def kinds(report):
    """這一次換到的代號 → {種類: 個數}。"""
    out = {}
    for kind, code, _ in _used(report):
        out.setdefault(kind, set()).add(code)
    return {k: len(v) for k, v in out.items()}


def _sources(report):
    """這一次換到的名字從哪裡找到的 → {哪一種來源: 幾個名字}（「種類：細節」的種類；細節可能有原名，不寫）。"""
    out = {}
    for _, _, name in _used(report):
        src = report["codes"].source.get(name, OLD).split("：")[0]
        out[src] = out.get(src, 0) + 1
    return out


def readme(report):
    """放在遮好的資料夾裡的說明（不寫原名：路徑也是換好的）。"""
    sizes = "、".join(f"{k} {n} 個" for k, n in kinds(report).items()) or "沒有"
    sources = "、".join(f"{k} {n} 個" for k, n in sorted(_sources(report).items(), key=lambda kv: -kv[1])) or "沒有"
    out = [f"# 遮名稱說明\n\n這一份是程式遮過名稱與位址的複本（python3 web_console.py --pack，{os.path.basename(report['where'])}）：",
           f"- 換成代號的：{sizes}。同一個名字整包都是同一個代號（例：「車01」），代號跟原名的對照只留在打包的那一台。",
           f"- 名字從哪裡找到的：{sources}。",
           f"- 密碼、金鑰、權杖的值換成「{HIDE}」；本機的位址（127.0.0.1、localhost）、編號（純數字）沒有換。",
           f"- 放進來的檔 {report['files']} 個；沒有放進來的 {len(report['left']) + len(report['dirty'])} 個（下面）。換完程式再查過一次，放進來的檔找不到原名與位址的樣式。"]
    if report["left"] or report["dirty"]:
        out += ["", "## 沒有放進來的（路徑也換過）\n"] + [f"- {report['shown'][r]}：{why}" for r, why in report["left"]]
        out += [f"- {report['shown'][r]}：換完還找得到原名或位址（只留在打包的那一台）" for r, _, _ in report["dirty"]]
    if report["other"]:
        out += ["", "## 沒有換的欄位（事件的 key=value 裡像名字、不在讀法檔 mask 一節的；只列欄位與次數）\n"]
        out += [f"- {k}：{sum(v.values())} 次" for k, v in sorted(report["other"].items(), key=lambda kv: -sum(kv[1].values()))[:30]]
    if report["skipped"]:
        out += ["", f"## 太短、純數字的名字\n\n- {len(report['skipped'])} 個沒有換（換了會換到不相干的字；檢查清單有寫）"]
    return "\n".join(out) + "\n"


def checklist(report):
    """給打包的人看的檢查清單（有原名：只留在這台）。"""
    src = report["codes"].source
    out = [f"# 檢查清單（只留在這台，不要給外面）\n", f"- 打包的：{report['src']}", f"- 遮好的（只有這個給外面讀）：{report['masked']}",
           f"- 對照表（每一次沿用）：{report['codes_file']}；漏掉的名字寫進字表：{report['words_file']}，再打包一次\n", "## 要你看的\n",
           "1. 下面「換了哪些」每一個是不是真的要換（名字、帳號、位址）；不該換的寫「不遮 <字>」進字表。",
           "2. 「紀錄裡還有、沒換的欄位」裡有沒有人名、場域的名字；有的話寫進字表。",
           "3. 「換完還找得到的」有寫的話：那幾個檔沒有放進遮好的；看是哪一段，寫進字表再打包一次。\n",
           "## 換了哪些\n", "| 種類 | 代號 | 原來的 | 從哪裡來 | 換了幾次 | 幾個檔 |", "|---|---|---|---|---|---|"]
    out += [f"| {kind} | {code} | {name} | {src.get(name, OLD)} | {report['counts'].get(code, 0)} | {len(report['in'].get(code, ()))} |"
            for kind, code, name in _used(report)] or ["| （沒有） | | | | | |"]
    if report["skipped"]:
        out += ["", "## 沒有換的名字（純數字、只有一個字：換了會換到不相干的字）\n"] + [f"- {k}：{n}（{s}）" for k, n, s in report["skipped"]]
    other = sorted(report["other"].items(), key=lambda kv: -sum(kv[1].values()))[:30]
    if other:
        out += ["", "## 紀錄裡還有、沒換的欄位（key=value；最多 30 個，每個列三個值）\n"]
        out += [f"- {k}（{sum(v.values())} 次）：{'、'.join(sorted(v, key=lambda x: -v[x])[:3])}" for k, v in other]
    if report["left"]:
        out += ["", "## 沒有放進去的檔\n"] + [f"- {r}：{why}" for r, why in report["left"]]
    out += ["", "## 換完還找得到的（這幾個檔放在旁邊，沒有放進遮好的）\n"]
    out += [f"- {r}：" + "；".join(f"{what}「{bit}」" for what, bit in hits) for r, _, hits in report["dirty"]] or ["- 沒有"]
    return "\n".join(out) + "\n"


def main(argv):
    """python3 web_console.py --pack <資料夾> → 結束碼（0 打包好了、1 沒有打包、2 用法不對）。印的只有數量與路徑：原名只寫在檢查清單（與出錯時的錯誤.txt）。"""
    out_root = settings.logs_path(ROOT, PACK_DIRNAME)
    if len(argv) != 1 or argv[0].startswith("-"):
        print(f"用法: python3 web_console.py --pack <資料夾>：把一整個紀錄資料夾遮掉名稱與位址，做成可以給外面讀的複本（放在 {out_root}/<時間>/{MASKED}/）")
        return 2
    src = os.path.abspath(os.path.expanduser(argv[0]))
    if not os.path.isdir(src):
        print(f"[ERROR] 找不到資料夾 {src}")
        return 1
    if os.path.commonpath([src, os.path.abspath(out_root)]) == os.path.abspath(out_root):
        print(f"[ERROR] {src} 是打包出來的資料夾，不再打包一次")
        return 1
    print("找紀錄裡的名字（讀法檔的 mask 一節：第一關記的名單、事件的欄位、程式寫的固定說法；加上字表與以前打包找到的）…")
    rule, bad = rules(os.path.join(ROOT, "skills_system"))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    try:
        r = pack(src, out_root, stamp, rule)
    except Exception as e:      # noqa: BLE001  原因裡可能有原名（檔名、內容）：寫在這台的檔，畫面只印種類
        os.makedirs(out_root, exist_ok=True)
        err = os.path.join(out_root, f"{stamp}_{ERRORS}")
        with open(err, "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        print(f"[ERROR] 打包到一半停了（{type(e).__name__}），遮好的那一份刪掉了；原因寫在 {err}（可能有原名，只給使用者看）")
        return 1
    sizes = "、".join(f"{k} {n}" for k, n in kinds(r).items()) or "沒有"
    print(f"[PASS] 打包好了：放進 {r['files']} 個檔，換成代號的 {sizes}；沒放進去 {len(r['left']) + len(r['dirty'])} 個（遮名稱說明.md 有寫原因）。")
    print(f"- 只有這個給外面讀：{r['masked']}")
    print(f"- 檢查清單（有原名，只給使用者看）：{r['checklist']}")
    if not r["listed"]:
        print("- 紀錄裡沒有第一關記的整份名單（2026-12-30 以前的紀錄沒有記）：只出現在句子裡的車名可能沒換到")
    if r["dirty"]:
        print(f"- 換完還找得到原名或位址的 {len(r['dirty'])} 個檔放在旁邊、沒有放進去（{r['aside']}，只留在這台）")
    if bad:
        print(f"- 讀法檔讀不懂 {len(bad)} 份（那幾份的 mask 一節沒用到）：{'、'.join(bad)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
