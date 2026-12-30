"""事件資料庫在一台主機上第一次設定（使用者 2026-12-30 第一百二十四次之十一「這部分可以幫我加入到部署署程中嗎」、之十二「可以」）：
`python3 web_console.py --setup-db`。README〈怎麼開〉原本手動的幾步做成一個指令：照每個領域讀法檔的 events_db，找資料庫的容器、建唯讀帳號、
寫連線設定檔與密碼檔，最後查一次（hostcheck.database：跟 --check、網頁〈這台主機〉的那一行同一份）。模擬的調度系統（evals/rmf_sim/sim.py）
建唯讀帳號、寫它那一套的兩個檔也用這裡的 reader_sql、psql、merge_service、merge_pgpass、write_private——每跑一次模擬就實際驗一次。

- 換一個系統只改讀法檔：唯讀帳號加進哪個群組、一次查詢最多幾秒、最多幾條連線寫在 events_db 的 reader（how 是給人看的一句，群組還沒建時照它說）；
  這裡只有通用的 PostgreSQL 做法。
- 先查、再問、列出要做的事，人打「對」才做：沒有資料庫的容器、群組還沒建、帳號是管理帳號這種查得出來的，問密碼之前就停；沒做的什麼都不改。
- 密碼：直接按 Enter 由程式產生（只寫進密碼檔，人不用記），或自己打兩次；都不顯示、不放在指令列（psql 從 stdin 讀），送到資料庫的是這裡算好的
  SCRAM-SHA-256（跟 psql 的 \\password 一樣在這一端算，資料庫的紀錄裡不會有原文）；只寫進密碼檔（權限 600）。
- 兩個檔：同一個名字的那一段、同一個位址＋port＋資料庫＋帳號的那一行換掉，其他不動；先寫到同一個資料夾的暫存檔再換上（寫到一半不會壞掉原本的）；
  環境變數 PGSERVICEFILE、PGPASSFILE 有設就寫那裡（libpq 也照它讀）。
"""
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess

from ..common.config import PROJECT_ROOT
from ..retrieval import eventdb
from . import hostcheck
from skills_system.scripts._api_common import service_files

ACCOUNT = "ai_agent"        # 唯讀帳號的預設名字（模擬的也是這個）
WAIT_SEC = 20               # docker、psql 一次最多等幾秒
PG_PORT = 5432              # 容器裡 PostgreSQL 的 port：沒有開到主機時連容器的位址＋這個
YES = ("對", "是", "y", "yes")
_IDENT = re.compile(r"[a-z_][a-z0-9_]{0,62}$")      # 帳號、群組的名字：小寫英文、數字、底線（加不加引號都是同一個名字）
_SECRET = re.compile(r"[!-~]{8,}$")                  # 自己打的密碼：8 個以上的英文字母、數字、符號（不含空白；SCRAM 的正規化對這些不改字）


def reader_of(path):
    """讀法檔 → (events_db 的讀法, reader, [寫錯的地方])；沒有 events_db 回 (None, None, [])。"""
    cfg, problems = eventdb.load(path)
    if cfg is None and not problems:
        return None, None, []
    with open(path, encoding="utf-8") as f:
        reader = ((json.load(f) or {}).get("events_db") or {}).get("reader")
    if not isinstance(reader, dict):
        problems = problems + ["events_db 少了 reader（唯讀帳號加進哪個群組 group、一次查詢最多幾秒 timeout_s、最多幾條連線 max_conn、給人看的 how）"]
    else:
        if not _IDENT.match(str(reader.get("group") or "")):
            problems = problems + [f"reader 的 group「{reader.get('group')}」要是小寫英文、數字、底線"]
        problems = problems + [f"reader 的 {k} 要是大於 0 的整數" for k in ("timeout_s", "max_conn")
                               if not isinstance(reader.get(k), int) or isinstance(reader.get(k), bool) or reader[k] <= 0]
    return (None, None, problems) if problems else (cfg, reader, [])


def scram(password, salt=None, rounds=4096):
    """密碼 → PostgreSQL 存的 SCRAM-SHA-256（RFC 5802、7677；psql 的 \\password 也是在用戶端這樣算）：資料庫只收到雜湊。"""
    salt = salt or secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    client, server = (hmac.new(key, label, "sha256").digest() for label in (b"Client Key", b"Server Key"))
    b64 = [base64.b64encode(x).decode("ascii") for x in (salt, hashlib.sha256(client).digest(), server)]
    return f"SCRAM-SHA-256${rounds}:{b64[0]}${b64[1]}:{b64[2]}"


def reader_sql(account, password, reader, exists=False):
    """建唯讀帳號的 SQL（exists：已經有了，改成一樣的設定、換密碼）：登入、加進群組、密碼（SCRAM，不是原文）、預設唯讀、一次查詢最多幾秒、最多幾條連線。
    名字先檢查過（小寫英文、數字、底線）才寫進去。"""
    for name in (account, reader["group"]):
        if not _IDENT.match(name):
            raise ValueError(f"名字要是小寫英文、數字、底線：{name}")
    a, g = f'"{account}"', f'"{reader["group"]}"'
    head = [f"ALTER ROLE {a} LOGIN;", f"GRANT {g} TO {a};"] if exists else [f"CREATE ROLE {a} LOGIN IN ROLE {g};"]
    return "\n".join(head + [f"ALTER ROLE {a} PASSWORD '{scram(password)}';",
                             f"ALTER ROLE {a} SET default_transaction_read_only = on;",
                             f"ALTER ROLE {a} SET statement_timeout = '{reader['timeout_s']}s';",
                             f"ALTER ROLE {a} CONNECTION LIMIT {reader['max_conn']};", ""])


def docker(*args, stdin=None):
    """跑一個 docker 指令 → (結束碼, 印的, 錯誤)；沒有 docker 是 127、等太久是 124（跟 shell 一樣）。"""
    exe = shutil.which("docker")
    if not exe:
        return 127, "", "沒有 docker 指令"
    try:
        r = subprocess.run([exe, *args], input=stdin, capture_output=True, text=True, timeout=WAIT_SEC)
    except subprocess.TimeoutExpired:
        return 124, "", f"{WAIT_SEC} 秒沒有回應"
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def psql(container, admin, db, sql):
    """在資料庫的容器裡用管理帳號跑 SQL → (成功, 印的或錯誤)：SQL 從 stdin 給（不會出現在指令列）、遇錯就停、整段一個交易、不讀 psqlrc、只印值。"""
    code, out, err = docker("exec", "-i", container, "psql", "-U", admin, "-d", db, "-X", "-q", "-At", "-1", "-v", "ON_ERROR_STOP=1", "-f", "-", stdin=sql)
    return code == 0, (out if code == 0 else (err or out or f"結束碼 {code}")[-600:])


def containers():
    """開著的、映像是 PostgreSQL 的容器 → ([(名字, 映像)], 錯誤)；docker 不能用時清單是 None。"""
    code, out, err = docker("ps", "--format", "{{.Names}}\t{{.Image}}")
    if code:
        return None, err or f"結束碼 {code}"
    rows = [ln.split("\t", 1) for ln in out.splitlines() if "\t" in ln]
    return [(n, i) for n, i in rows if "postgres" in i.lower()], ""


def admin_of(container):
    """資料庫的管理帳號與資料庫的名字 → (帳號, 資料庫, 錯誤)：官方映像的 POSTGRES_USER、POSTGRES_DB（沒設是 postgres、跟帳號同名）；只讀這兩個，不讀密碼。"""
    got = {}
    for key in ("POSTGRES_USER", "POSTGRES_DB"):
        code, out, err = docker("exec", container, "printenv", key)
        if code and err:            # docker 自己的錯（容器不在、沒有權限）；只是沒設這個變數，printenv 什麼都不印
            return None, None, err
        got[key] = "" if code else out
    user = got["POSTGRES_USER"] or "postgres"
    return user, got["POSTGRES_DB"] or user, ""


def address(container):
    """從這台連資料庫的位址 → (host, port, 錯誤)：有開到主機（docker port）連那個 port（0.0.0.0、:: 寫成 127.0.0.1）；沒開連容器的位址＋5432。"""
    code, out, _ = docker("port", container, f"{PG_PORT}/tcp")
    pairs = [ln.strip().rsplit(":", 1) for ln in out.splitlines() if ":" in ln] if not code else []
    for host, port in sorted(pairs, key=lambda hp: hp[0].startswith("[")):         # IPv4 的先
        host = host.strip("[]")
        return ("127.0.0.1" if host in ("0.0.0.0", "::", "") else host), int(port), ""
    code, out, err = docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", container)
    ips = out.split() if not code else []
    return (ips[0], PG_PORT, "") if ips else (None, None, err or "沒有開到主機，也沒有容器的位址")


def facts(container, admin, db, account, group):
    """問資料庫：群組在不在、帳號在不在、在的話有沒有管理的權限 → ({group: 在不在, role: None／"plain"／"admin"}, 錯誤)。名字先檢查過才放進 SQL。"""
    sql = (f"SELECT 'group', count(*) FROM pg_roles WHERE rolname = '{group}';\n"
           f"SELECT 'role', rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls FROM pg_roles WHERE rolname = '{account}';\n")
    ok, out = psql(container, admin, db, sql)
    if not ok:
        return None, out
    got = dict(ln.split("|", 1) for ln in out.splitlines() if "|" in ln)
    role = got.get("role")
    return {"group": got.get("group", "0") != "0", "role": None if role is None else ("admin" if role == "t" else "plain")}, ""


def files():
    """連線設定檔與密碼檔在哪（libpq 的規矩：環境變數 PGSERVICEFILE、PGPASSFILE 有設照它，沒有是家目錄的 .pg_service.conf、.pgpass）。"""
    home = os.path.expanduser("~")
    return os.environ.get("PGSERVICEFILE") or os.path.join(home, ".pg_service.conf"), os.environ.get("PGPASSFILE") or os.path.join(home, ".pgpass")


def _sections(text):
    return {m.group(1).strip() for m in re.finditer(r"^\s*\[([^\]]+)\]\s*$", text, re.M)}


def merge_service(text, name, values):
    """連線設定檔的內容 → 換掉（沒有就加上）[name] 那一段，寫在最後；其他段、註解不動。values：{host, port, dbname, user}，照順序寫。"""
    out, skip = [], False
    for ln in text.splitlines():
        head = re.match(r"\s*\[([^\]]+)\]\s*$", ln)
        if head:
            skip = head.group(1).strip() == name
        if not skip:
            out.append(ln)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out + [""] * bool(out) + [f"[{name}]"] + [f"{k}={v}" for k, v in values.items()]) + "\n"


def _fields(line):
    """密碼檔的一行 → 欄位（libpq 的規矩：\\ 後面那一個字照字面，: 分欄）。"""
    parts, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur, esc = cur + ch, False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            parts, cur = parts + [cur], ""
        else:
            cur += ch
    return parts + [cur]


def _logins(text):
    return {tuple(_fields(ln)[:4]) for ln in text.splitlines() if ln.strip() and not ln.startswith("#")}


def merge_pgpass(text, host, port, dbname, user, password):
    """密碼檔的內容 → 換掉（沒有就加上）同一個位址、port、資料庫、帳號的那一行，寫在最後（: 與 \\ 照 libpq 的規矩加 \\）；其他行、註解不動。"""
    key = [str(host), str(port), str(dbname), str(user)]
    keep = [ln for ln in text.splitlines() if ln.startswith("#") or _fields(ln)[:4] != key]
    while keep and not keep[-1].strip():
        keep.pop()
    return "\n".join(keep + [":".join(v.replace("\\", "\\\\").replace(":", "\\:") for v in key + [password])]) + "\n"


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def write_private(path, text):
    """只有自己能讀寫的檔（600）：先寫到同一個資料夾的暫存檔（600）再換上，寫到一半不會壞掉原本的；連結照它指到的那一個檔寫。"""
    path = os.path.realpath(path)
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def password(secret):
    """→ (密碼, 是不是程式產生的)：直接按 Enter 由程式產生；自己打的要合規則、打兩次一樣；三次都不行回 (None, False)。"""
    for _ in range(3):
        first = secret("唯讀帳號的密碼（直接按 Enter 由程式產生，只寫進密碼檔、不用記；自己打的不會顯示）：")
        if not first:
            return secrets.token_urlsafe(24), True
        if not _SECRET.match(first):
            print("密碼要 8 個以上的英文字母、數字或符號（不含空白、中文），再一次")
        elif secret("再打一次：") != first:
            print("兩次不一樣，再一次")
        else:
            return first, False
    return None, False


def choose(items, ask, what):
    """[(名字, 說明)] 編號給人挑（只有一個時直接按 Enter 就是它）→ 挑的名字；也可以直接打名字（不在清單上的照打的）；什麼都沒挑回 ""。"""
    for k, (name, note) in enumerate(items, 1):
        print(f"  {k}. {name}（{note}）")
    said = ask(f"{what}（打編號或名字" + ("，直接按 Enter 是 1" if len(items) == 1 else "") + "）：").strip()
    if not said and len(items) == 1:
        return items[0][0]
    return items[int(said) - 1][0] if said.isdigit() and 1 <= int(said) <= len(items) else said


def main(ask=input, secret=getpass.getpass, root=PROJECT_ROOT):
    """python3 web_console.py --setup-db → 結束碼（0：最後查的那一次讀得到）。ask、secret 是問人的兩個函式（自我測試換成假的）。"""
    found, broken = [], []
    for svc, path in service_files(os.path.join(root, "skills_system")).items():
        cfg, reader, problems = reader_of(path)
        if problems:
            broken.append(f"[ERROR] 讀法檔寫錯（{os.path.relpath(path, root)}）：" + "；".join(problems))
        elif cfg:
            found.append((svc, path, cfg, reader))
    if broken:
        print("\n".join(broken + ["照讀法檔的說明改好再跑一次：什麼都沒做"]))
        return 1
    if not found:
        print("沒有一個領域的讀法檔寫了事件資料庫（events_db）：不用設定")
        return 0
    if len(found) > 1:
        pick = choose([(f[0], f"連線名稱 {f[2]['service']}") for f in found], ask, "設定哪一個領域的事件資料庫")
        found = [f for f in found if f[0] == pick]
        if not found:
            print(f"[ERROR] 沒有「{pick}」這個領域：什麼都沒做")
            return 1
    svc, path, cfg, reader = found[0]
    print(f"事件資料庫的設定：{svc} 的讀法檔（{os.path.relpath(path, root)}），連線名稱 {cfg['service']}")

    cands, why = containers()
    if cands is None:
        print(f"[ERROR] docker 不能用（{why}）：資料庫的容器要在這台、這個帳號要能用 docker（sudo usermod -aG docker $USER，重新登入）；什麼都沒做")
        return 1
    if not cands:
        print("[ERROR] 沒有開著的 PostgreSQL 容器（docker ps 裡映像是 postgres 的）：先把資料庫開起來；資料庫不在這台的話照 README〈怎麼開〉手動設定。什麼都沒做")
        return 1
    print("開著的 PostgreSQL 容器：")
    container = choose(cands, ask, "資料庫是哪一個")
    if not container:
        print("[ERROR] 沒有挑容器：什麼都沒做")
        return 1
    admin, db, err = admin_of(container)
    if err:
        print(f"[ERROR] 讀不到容器「{container}」的設定（{err}）：什麼都沒做")
        return 1
    host, port, err = address(container)
    if err:
        print(f"[ERROR] 不知道從這台怎麼連容器 {container} 的資料庫（{err}）：什麼都沒做")
        return 1
    account = ask(f"唯讀帳號的名字（直接按 Enter 用 {ACCOUNT}）：").strip() or ACCOUNT
    if not _IDENT.match(account) or account in (admin, reader["group"]):
        why = "名字要是小寫英文、數字、底線" if not _IDENT.match(account) else ("是資料庫的管理帳號" if account == admin else "是唯讀的群組")
        print(f"[ERROR] 帳號「{account}」不能用（{why}）：什麼都沒做")
        return 1
    got, err = facts(container, admin, db, account, reader["group"])
    if err:
        print(f"[ERROR] 問不到資料庫（{err}）：什麼都沒做")
        return 1
    if not got["group"]:
        print(f"[ERROR] 資料庫 {db} 還沒有唯讀的群組 {reader['group']}（讀法檔寫的）：{reader.get('how') or ''}。什麼都沒做")
        return 1
    if got["role"] == "admin":
        print(f"[ERROR] 帳號 {account} 已經有了、而且有管理的權限，不能改成唯讀帳號：換一個名字。什麼都沒做")
        return 1
    pw, made = password(secret)
    if pw is None:
        print("[ERROR] 密碼沒有設好：什麼都沒做")
        return 1

    service_file, pass_file = files()
    old_service, old_pass = _read(service_file), _read(pass_file)
    values = {"host": host, "port": port, "dbname": db, "user": account}
    limits = f"加進 {reader['group']}、預設唯讀、一次查詢最多 {reader['timeout_s']} 秒、最多 {reader['max_conn']} 條連線、設新的密碼"
    print("\n要做的事（還沒做）：\n"
          f"1. 容器 {container} 的資料庫 {db}（管理帳號 {admin}）：" + (f"帳號 {account} 已經有了，改成" if got["role"] else f"建唯讀帳號 {account}，") + limits + "\n"
          f"2. {service_file}：[{cfg['service']}] " + " ".join(f"{k}={v}" for k, v in values.items())
          + ("（換掉原本的這一段）" if cfg["service"] in _sections(old_service) else "（新加）") + "\n"
          f"3. {pass_file}：{host}:{port}:{db}:{account}:（密碼不顯示" + ("，程式產生的" if made else "") + "）"
          + ("（換掉原本的這一行）" if (str(host), str(port), db, account) in _logins(old_pass) else "（新加）") + "\n"
          "   兩個檔權限 600，其他段、其他行不動\n"
          "4. 最後查一次讀不讀得到")
    if ask("照這樣做嗎？打「對」才做，其他就不做：").strip().lower() not in YES:
        print("沒有做，什麼都沒改")
        return 1
    ok, said = psql(container, admin, db, reader_sql(account, pw, reader, exists=got["role"] is not None))
    if not ok:
        print(f"[ERROR] 帳號沒有設好（{said}）：兩個檔沒有寫")
        return 1
    write_private(service_file, merge_service(old_service, cfg["service"], values))
    write_private(pass_file, merge_pgpass(old_pass, host, port, db, account, pw))
    print(f"[PASS] 帳號 {account} 設好了；{service_file}、{pass_file} 寫好了")
    with open(path, encoding="utf-8") as f:
        node = (json.load(f).get("events_db") or {}).get("service") or {}
    label = node.get("label") or node.get("env") or cfg["service"]
    rows = hostcheck.database(f"{label}（{svc}）", label, path)
    if not rows:
        print("查不了：psycopg2 還沒裝（python3 web_console.py --check 會說怎麼裝），裝好再查一次")
        return 1
    print("\n".join(hostcheck.line(r) for r in rows))
    return 0 if rows[0]["ok"] else 1
