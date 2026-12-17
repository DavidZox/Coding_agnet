#!/usr/bin/env python3
"""在這台用調度系統自己的模擬車跑一套調度系統，錄下真實的事件與資料區（docs/調度系統資訊統整規劃書.md 12.7）。

調度系統（fih_humanoid_amr 的 fih_rmf_system）一個檔都不改：
- 原始碼用 git archive 匯出一份（只讀 git），唯讀掛進容器；
- 映像照它的 Dockerfile 另建，名字 cah_rmf_sim:<Dockerfile 最後改的 commit>，不蓋掉 fih_rmf_system:latest；
- 建置、資料區、紀錄都寫在 ~/cah_eval/rmf_sim/（容器用自己的 uid 執行，檔案是自己的，不用 sudo 就能刪）。
主機上別人的東西不碰：自己的 docker 網路 cah-rmf-sim（不用主機的網路）、ROS_DOMAIN_ID 66（98、11 測試人員常用）、
port 只開在 127.0.0.1 的 18020（網頁）與 15432（資料庫），容器 cah_rmf_pg、cah_rmf_sim 用完就關。
帶起照部署的方式：deploy_manager 的 rmf_deploy.sh，開事件紀錄（RMF_ENABLE_EVENT_RECORDER）；車用 fih_rmf_system 自己的
fleet_sim.py（docs/hw_spec_analysis/scripts/load/）。劇本扮演在網頁按的人（登入、名冊、送工作包、改參數），只對這一套模擬。

用法（照順序；做過的會略過）：
  python3 evals/rmf_sim/sim.py image      建映像、下載 postgres:17（第一次要下載，約 10 分鐘）
  python3 evals/rmf_sim/sim.py build      匯出原始碼、建置 fih_rmf_msgs、fih_rmf_maps、fih_rmf_system
  python3 evals/rmf_sim/sim.py run s1     起一套、跑劇本 S1、錄下來（~/cah_eval/rmf_sim/runs/<時間>/），跑完關掉；--keep 留著。
                                          跑的時候 harness 的讀法（agent_core/eventdb.py）跟著讀事件資料庫，跑完跟整份匯出的比（meta.json 的 read）
  python3 evals/rmf_sim/sim.py up         只起一套（開發時讀它用），不跑劇本。harness 的讀法連這一套：
                                          PGSERVICEFILE=~/cah_eval/rmf_sim/pg_service.conf PGPASSFILE=~/cah_eval/rmf_sim/pgpass（up 寫、down 刪）
  python3 evals/rmf_sim/sim.py down       關掉、刪掉容器與網路（紀錄留著）
  python3 evals/rmf_sim/sim.py status     現在的狀態
  python3 evals/rmf_sim/sim.py check [紀錄]  錄到的事件照事件字典重新核對、送的工作包照流程卡再走一次（預設最新的一次；字典或卡改了之後用），
                                           寫進那一次的 meta.json
環境變數：CAH_RMF_REPO（fih_humanoid_amr 的位置，預設 ~/fih_humanoid_amr）、CAH_RMF_SIM（放資料的地方，預設 ~/cah_eval/rmf_sim）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2] / 'skills_system'
sys.path.insert(0, str(SKILLS.parent))
from agent_core import datamap, eventdb, flowcards, places  # noqa: E402  讀事件資料庫、照流程卡走、位置（通用的程式；讀法、卡與地圖在 skills_system）

REPO = Path(os.environ.get('CAH_RMF_REPO', '~/fih_humanoid_amr')).expanduser()
ROOT = Path(os.environ.get('CAH_RMF_SIM', '~/cah_eval/rmf_sim')).expanduser()
SRC = 'amr_base/src'
PACKAGES = ('fih_rmf_msgs', 'fih_rmf_maps', 'fih_rmf_system')   # 建置的（照 fih_rmf_system 的 test/run_ros2_tests.sh）
DEPLOY = 'deploy_manager'                                       # rmf_deploy.sh：照部署的方式帶起
FLEET = 'fih_rmf_system/docs/hw_spec_analysis/scripts'          # fleet_sim.py 與它 import 的 sites.py；docs 其他的不匯出
IMAGE_DIR, IMAGE_FILES = 'amr_base/rmf_env_deployment', ('Dockerfile', 'pip-constraints.txt')
PG_IMAGE = 'postgres:17'
NETWORK, PG, SIM = 'cah-rmf-sim', 'cah_rmf_pg', 'cah_rmf_sim'
DOMAIN = '66'
WEB_PORT, PG_PORT = 18020, 15432
WEB = f'http://127.0.0.1:{WEB_PORT}'
WS, BUILD, HOME, LOGS = '/sim/ws', '/sim/build', '/sim/home', '/sim/logs'   # 容器裡的位置（建置與執行用同一組，install 的路徑才對得上）
SECRETS = ('credentials', 'dispatch_api/keys', 'dispatch_api/clients.yaml')  # 資料區裡的金鑰、憑證：不匯出
SNAPSHOTS = ('/api/resources', '/api/interruptions', '/api/schedule', '/api/robots', '/api/stations', '/api/map_info', '/api/topology',
             '/api/tuning', '/api/auto_dispatch', '/api/roster', '/api/dispatch/work_packages')
END_CODES = ('ORC_PACKAGE_DONE', 'ORC_PACKAGE_ABORTED', 'ORC_PACKAGE_CANCELLED', 'ORC_PACKAGE_PAUSED')   # S1 等到其中一筆就往下
TUNING_KEY = 'scheduler.l2_window_ms'                           # S1 最後改的參數（資料區的 overrides.yaml 記誰改的）
STATE = ROOT / 'state.json'                                     # 起著的這一套：紀錄的位置、資料庫的密碼（權限 600，down 時刪）
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 只連本機，不走代理
DICTIONARY = SKILLS / 'maps' / 'rmf_dispatch_dictionary.json'   # 調度系統的事件字典
FLOW = '工作包'                                                  # 劇本送的工作包照流程卡的這一節走（skills_system/flows/rmf_dispatch.md）
SERVICE = SKILLS / 'services' / 'rmf.json'                       # 讀法檔：events_db 是 harness 讀事件資料庫的讀法
PG_SERVICE_FILE, PG_PASS_FILE = ROOT / 'pg_service.conf', ROOT / 'pgpass'   # 這一套的連線設定檔與密碼檔（權限 600，up 寫、down 刪）
FOLLOW_ROWS, FOLLOW_DROP = 5, 50                                  # 跟著讀：每次最多幾筆（故意小：S1 一秒最多約 20 筆，5 筆才會讀滿接著讀）、讀到幾筆之後斷線重連一次


def say(text: str) -> None:
    print(text, flush=True)


def fail(text: str):
    raise SystemExit(f'[ERROR] {text}')


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec='seconds')


def sh(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    """跑一個指令（不經 shell）；check 時失敗就停，附最後的輸出。"""
    done = subprocess.run(cmd, text=True, capture_output=True)
    if check and done.returncode:
        fail(f'{" ".join(cmd[:4])}… 結束碼 {done.returncode}：{(done.stderr or done.stdout)[-800:]}')
    return done


def private(path: Path, text: str) -> Path:
    """只有自己能讀的檔（權限 600）：密碼放這裡交給 docker 的 --env-file，不放在指令列。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(text)
    path.chmod(0o600)
    return path


# ---------- fih_humanoid_amr：只讀 git ----------

def git(*args: str) -> str:
    return sh(['git', '--no-optional-locks', '-C', str(REPO), *args]).stdout.strip()


def last_commit(paths: list[str]) -> str:
    """這幾個路徑最後一次改的 commit（短的）：映像、建置照它分開放，沒改就沿用。"""
    return git('log', '-1', '--format=%h', '--', *paths)


def src_key() -> str:
    return last_commit([f'{SRC}/{p}' for p in PACKAGES + (DEPLOY,)])


def image_name() -> str:
    return 'cah_rmf_sim:' + last_commit([f'{IMAGE_DIR}/{f}' for f in IMAGE_FILES])


def export(commit: str, paths: list[str], dest: Path, strip: int, exclude: tuple = ()) -> None:
    """git archive 那個 commit 的這幾個路徑，解到 dest（去掉前 strip 層）；fih_humanoid_amr 的工作區不動。"""
    dest.mkdir(parents=True, exist_ok=True)
    spec = [*paths, *(f':(exclude){x}' for x in exclude)]
    archive = subprocess.Popen(['git', '--no-optional-locks', '-C', str(REPO), 'archive', '--format=tar', commit, '--', *spec],
                               stdout=subprocess.PIPE)
    untar = subprocess.run(['tar', '-x', f'--strip-components={strip}', '-C', str(dest)], stdin=archive.stdout)
    archive.stdout.close()
    if archive.wait() or untar.returncode:
        fail(f'匯出 {paths} 失敗')


# ---------- docker ----------

def exists(kind: str, name: str) -> bool:
    """docker 的 image、container、network 在不在。"""
    return sh(['docker', kind, 'inspect', name], check=False).returncode == 0


def as_me() -> list[str]:
    return ['-u', f'{os.getuid()}:{os.getgid()}']


def load_state() -> dict:
    if not STATE.exists():
        fail('還沒有起：先 python3 evals/rmf_sim/sim.py up（或 run s1）')
    return json.loads(STATE.read_text(encoding='utf-8'))


def psql(sql: str, reader: bool = False, check: bool = True) -> subprocess.CompletedProcess:
    """在資料庫的容器裡用 psql 執行（-At 只印值）。reader 時用唯讀帳號 ai_agent 經 TCP 連，跟 harness 之後的讀法一樣。"""
    if reader:
        cmd = ['docker', 'exec', '-e', f'PGPASSWORD={load_state()["ai_password"]}', PG, 'psql', '-h', '127.0.0.1', '-U', 'ai_agent']
    else:
        cmd = ['docker', 'exec', PG, 'psql', '-U', 'rmf']
    return sh([*cmd, '-d', 'rmf', '-v', 'ON_ERROR_STOP=1', '-At', '-c', sql], check=check)


# ---------- 網頁（扮演在網頁按的人） ----------

def http(method: str, path: str, body=None, cookie: str = '', timeout: float = 10.0) -> tuple[int, object, str]:
    """對模擬的網頁送一個請求 → (狀態碼, 內容（JSON 解得開就解）, 回來的 cookie)。"""
    data = None if body is None else json.dumps(body).encode('utf-8')
    headers = {**({'Content-Type': 'application/json'} if data else {}), **({'Cookie': cookie} if cookie else {})}
    request = urllib.request.Request(WEB + path, data=data, method=method, headers=headers)
    try:
        with OPENER.open(request, timeout=timeout) as res:
            raw, status, set_cookie = res.read().decode('utf-8'), res.status, res.headers.get('Set-Cookie', '')
    except urllib.error.HTTPError as e:
        raw, status, set_cookie = e.read().decode('utf-8'), e.code, ''
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = raw
    return status, payload, set_cookie.split(';', 1)[0]


def get(path: str) -> dict:
    status, payload, _ = http('GET', path)
    if status != 200 or not isinstance(payload, dict):
        fail(f'GET {path} → HTTP {status} {str(payload)[:200]}')
    return payload


def login(account: str, role: str) -> str:
    """網頁的簡化登入（POST /api/login，只帶帳號與角色）→ 之後要帶的 Cookie。"""
    status, payload, cookie = http('POST', '/api/login', {'account': account, 'role': role})
    if status != 200 or not cookie:
        fail(f'登入 {account}（{role}）失敗：HTTP {status} {str(payload)[:200]}')
    return cookie


def wait(what: str, check, timeout: float, every: float = 1.0):
    """每 every 秒問一次 check()，回傳第一個有值的結果；timeout 秒還沒有就停。連不上算還沒有。"""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            got = check()
        except OSError:
            got = None
        if got:
            return got
        time.sleep(every)
    fail(f'等「{what}」超過 {timeout:.0f} 秒')


def route_name(path: str) -> str:
    """路由 → 錄下來的名字（快照的檔名、api/live.jsonl 的鍵）。"""
    return path.removeprefix('/api/').replace('/', '_')


def snapshot(run_dir: Path, tag: str) -> None:
    """網頁 GET 讀得到的現在的狀態，存成 api/<tag>/<路由>.json（HTTP 狀態碼一起存）。"""
    out = run_dir / 'api' / tag
    out.mkdir(parents=True, exist_ok=True)
    for path in SNAPSHOTS:
        try:
            status, payload, _ = http('GET', path)
        except OSError as e:
            status, payload = None, str(e)
        (out / f'{route_name(path)}.json').write_text(json.dumps({'status': status, 'body': payload}, ensure_ascii=False, indent=1),
                                          encoding='utf-8')


# ---------- 劇本用的（純邏輯，自我測試測這幾個） ----------

def deploy_map(text: str) -> tuple[str, str]:
    """rmf_deploy.sh 裡部署用的地圖：(MAP_SCENARIO, MAP_FILENAME)，各取第一個。"""
    found = {}
    for key, value in re.findall(r'^(MAP_SCENARIO|MAP_FILENAME)=(\S+)\s*$', text, flags=re.M):
        found.setdefault(key, value)
    if set(found) != {'MAP_SCENARIO', 'MAP_FILENAME'}:
        fail('rmf_deploy.sh 裡找不到 MAP_SCENARIO、MAP_FILENAME（部署腳本改了寫法）')
    return found['MAP_SCENARIO'], found['MAP_FILENAME']


def roster_ids(text: str) -> list[str]:
    """robots.yaml 的 robot id（照檔案的順序）。"""
    return re.findall(r'^\s*-\s*id:\s*["\']?([A-Za-z][A-Za-z0-9_.:-]*)', text, flags=re.M)


def site_graph(geojson: dict) -> tuple[dict[str, str], dict[str, set[str]]]:
    """拓譜圖 → (每個點的種類 object_type, 路網)。路網跟模擬車（fleet_sim 用的 sites.load_site）一樣：LineString 的 startid → endid，
    is_bidirectional 為真的兩個方向都算；端點不在圖上的路段不算。"""
    kinds, adj = {}, {}
    for feature in geojson.get('features') or []:
        if feature['geometry']['type'] == 'Point':
            kinds[str(feature['properties']['id'])] = feature['properties'].get('object_type') or ''
    for feature in geojson.get('features') or []:
        props = feature['properties']
        if feature['geometry']['type'] == 'LineString' and 'startid' in props:
            a, b = str(props['startid']), str(props['endid'])
            if a in kinds and b in kinds:
                adj.setdefault(a, set()).add(b)
                if props.get('is_bidirectional'):
                    adj.setdefault(b, set()).add(a)
    return kinds, adj


def round_trip(adj: dict[str, set[str]]) -> set[str]:
    """走得到也走得回的最大一群點（強連通）：沒接路的點、單行道走進去出不來的點不在裡面。"""
    back = {}
    for a, nbrs in adj.items():
        for b in nbrs:
            back.setdefault(b, set()).add(a)

    def reach(graph, start):
        seen, todo = {start}, [start]
        while todo:
            for v in graph.get(todo.pop(), ()):
                if v not in seen:
                    seen.add(v)
                    todo.append(v)
        return seen
    return max((reach(adj, n) & reach(back, n) for n in adj), key=len, default=set())


def pick(stations: list[str], kinds: dict[str, str], adj: dict[str, set[str]]) -> tuple[str, list[str]]:
    """出發點與兩站，都在走得到也走得回的那一群（round_trip）裡、照編號排（數字照大小）：兩站先挑工作站（WORKSTATION），
    出發點挑剩下的、停車位（PARKING、TEMP_PARKING）優先。"""
    ok = round_trip(adj)
    ids = [s for s in sorted(dict.fromkeys(stations), key=lambda s: (not s.isdigit(), int(s) if s.isdigit() else 0, s))
           if s in ok]
    work = [s for s in ids if kinds.get(s) == 'WORKSTATION']
    stops = (work if len(work) >= 2 else ids)[:2]
    rest = sorted((s for s in ids if s not in stops), key=lambda s: kinds.get(s) not in ('PARKING', 'TEMP_PARKING'))
    if len(stops) < 2 or not rest:
        fail(f'走得到也走得回的站不到 3 個（{ids}）：S1 要一個出發點、兩站')
    return rest[0], stops


def platform_doc(map_id: str, stops: list[str], robot: str) -> dict:
    """網頁「直接送」的平台格式（schema 2.0，照 fih_rmf_system 的 docs/design/RESTful_API_req/task_sample_V2.json）：
    每一站一個步驟；x_candidate_robots 只給模擬的那一台（網頁送的才接受延伸欄位）。"""
    return {'schema_version': '2.0', 'work_package_id': str(uuid.uuid4()), 'task': 'S1 模擬：兩站', 'target_map': map_id,
            'priority': 50, 'x_candidate_robots': [robot],
            'process': [{'station_id': f'sim-{i}', 'subtask': f'第 {i} 站', 'target_node': node, 'on_failure': 'pause',
                         'steps': [{'step_id': f'sim-{i}-s1', 'function': 'Pick', 'description': '模擬的一步',
                                    'pipelines': [{'name': 'SimPipeline', 'args': {}}]}]}
                        for i, node in enumerate(stops, 1)]}


def sent(payload) -> bool:
    """POST /api/work_packages 的回應（{"results": [{work_package_id, accepted, reason}]}，照送的順序）：送的那一個被收下了沒有。"""
    rows = payload.get('results') if isinstance(payload, dict) else None
    return bool(rows) and isinstance(rows[0], dict) and rows[0].get('accepted') is True


def tuning_value(payload: dict, key: str):
    """GET /api/tuning 的 sections → groups → params 裡 path 是 key 的值。"""
    for section in payload.get('sections') or []:
        for group in section.get('groups') or []:
            for param in group.get('params') or []:
                if param.get('path') == key:
                    return param.get('value')
    fail(f'系統參數頁沒有 {key}')


def robot_ready(robot: str) -> bool:
    """資源監控看得到這台、在線、閒著（GET /api/resources 的 robots；harness 的 rmf.json 也讀這裡）。"""
    status, payload, _ = http('GET', '/api/resources')
    rows = (payload.get('robots') or []) if status == 200 and isinstance(payload, dict) else []
    return any(r.get('robot_id') == robot and r.get('seen') and r.get('online') and r.get('activity') == 'idle' for r in rows)


def package_end(package: str, after: int) -> str:
    """事件資料庫裡這個工作包結束或暫停的那一筆的代碼（END_CODES；用唯讀帳號讀）；還沒有時是空字串。"""
    codes = ', '.join(f"'{c}'" for c in END_CODES)
    sql = (f"SELECT code FROM analytics.events WHERE id > {int(after)} AND code IN ({codes}) "
           f"AND (fields->>'package' = '{package}' OR line LIKE '%{package}%') ORDER BY id LIMIT 1")
    return psql(sql, reader=True).stdout.strip()


def secret(rel: str) -> bool:
    """資料區裡的金鑰、憑證（SECRETS 底下的）：不匯出。"""
    rel = rel.strip('/')
    return any(rel == s or rel.startswith(s + '/') for s in SECRETS)


def copy_appdata(src: Path, dest: Path) -> list[str]:
    """資料區照原本的路徑複製到 dest，金鑰、憑證與檔案鎖不複製；回傳複製了哪些（相對路徑）。"""
    copied = []
    for path in sorted(src.rglob('*')) if src.exists() else []:
        rel = path.relative_to(src).as_posix()
        if path.is_file() and not secret(rel) and path.name != '.lock':
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest / rel)
            copied.append(rel)
    return copied


# ---------- 指令 ----------

def cmd_image(_args) -> None:
    name = image_name()
    if exists('image', name):
        say(f'映像 {name} 已經有了')
    else:
        key = name.split(':', 1)[1]
        ctx = ROOT / 'image' / key
        shutil.rmtree(ctx, ignore_errors=True)
        export(key, [f'{IMAGE_DIR}/{f}' for f in IMAGE_FILES], ctx, strip=2)
        log = ROOT / 'image' / f'{key}.log'
        say(f'建映像 {name}（照 {IMAGE_DIR}/Dockerfile；log：{log}）')
        with open(log, 'w', encoding='utf-8') as out:
            code = subprocess.run(['docker', 'build', '-t', name, str(ctx)], stdout=out, stderr=subprocess.STDOUT).returncode
        if code:
            fail(f'建映像失敗，看 {log} 的最後幾行')
    if not exists('image', PG_IMAGE):
        say(f'下載 {PG_IMAGE}')
        sh(['docker', 'pull', PG_IMAGE])
    say(f'[PASS] 映像：{name}、{PG_IMAGE}')


def cmd_build(args) -> None:
    key, name = src_key(), image_name()
    if not exists('image', name):
        fail(f'還沒有映像 {name}：先 python3 evals/rmf_sim/sim.py image')
    src, out = ROOT / 'src' / key, ROOT / 'build' / key
    if not (src / '.exported').exists():
        shutil.rmtree(src, ignore_errors=True)
        export(key, [f'{SRC}/{p}' for p in PACKAGES + (DEPLOY,)], src, strip=1, exclude=(f'{SRC}/fih_rmf_system/docs',))
        export(key, [f'{SRC}/{FLEET}'], src, strip=1)
        (src / '.exported').write_text(key + '\n', encoding='utf-8')
    if (out / 'install' / 'setup.bash').exists() and not args.force:
        say(f'[PASS] 已經建置過：{out}（要重建加 --force）')
        return
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    script = ('source /opt/ros/jazzy/setup.bash && colcon --log-base {b}/log build --base-paths {paths} --packages-select {pkgs} '
              '--build-base {b}/build --install-base {b}/install > {b}/build.log 2>&1').format(
                  b=BUILD, paths=' '.join(f'{WS}/src/{p}' for p in PACKAGES), pkgs=' '.join(PACKAGES))
    say(f'建置 {"、".join(PACKAGES)}（{key}）→ {out}')
    code = subprocess.run(['docker', 'run', '--rm', '--network', 'none', *as_me(), '-e', 'HOME=/tmp',
                           '-v', f'{src}:{WS}:ro', '-v', f'{out}:{BUILD}', '--entrypoint', 'bash', name, '-c', script]).returncode
    if code:
        fail(f'建置失敗，看 {out}/build.log')
    say(f'[PASS] 建置好了：{out}')


def cmd_up(_args) -> dict:
    if exists('container', SIM) or exists('container', PG):
        fail(f'已經有一套在跑（{SIM}、{PG}）：先 python3 evals/rmf_sim/sim.py down')
    key, name = src_key(), image_name()
    src, out = ROOT / 'src' / key, ROOT / 'build' / key
    if not (out / 'install' / 'setup.bash').exists() or not exists('image', PG_IMAGE):
        fail('還沒準備好：先 python3 evals/rmf_sim/sim.py image，再 build')
    run_dir = ROOT / 'runs' / datetime.now().strftime('%Y%m%d_%H%M%S')
    for sub in ('home', 'logs', 'api'):
        (run_dir / sub).mkdir(parents=True)
    state = {'run_dir': str(run_dir), 'image': name, 'src': key, 'started': now(),
             'pg_password': secrets.token_hex(16), 'ai_password': secrets.token_hex(16)}
    private(STATE, json.dumps(state, ensure_ascii=False, indent=1))
    if not exists('network', NETWORK):
        sh(['docker', 'network', 'create', NETWORK])
    pg_env = private(ROOT / 'pg.env', f'POSTGRES_PASSWORD={state["pg_password"]}\n')
    sh(['docker', 'run', '-d', '--name', PG, '--network', NETWORK, '-p', f'127.0.0.1:{PG_PORT}:5432', '-e', 'TZ=Asia/Taipei',
        '-e', 'POSTGRES_DB=rmf', '-e', 'POSTGRES_USER=rmf', '--env-file', str(pg_env), PG_IMAGE])
    wait('PostgreSQL', lambda: sh(['docker', 'exec', PG, 'pg_isready', '-h', '127.0.0.1', '-U', 'rmf', '-d', 'rmf'],
                                  check=False).returncode == 0, 60)
    env = {'HOME': HOME, 'TZ': 'Asia/Taipei', 'ROS_DOMAIN_ID': DOMAIN, 'RMW_IMPLEMENTATION': 'rmw_cyclonedds_cpp',
           'PYTHONDONTWRITEBYTECODE': '1', 'PGHOST': PG, 'PGPORT': '5432', 'PGDATABASE': 'rmf', 'PGUSER': 'rmf',
           'PGPASSWORD': state['pg_password'], 'RMF_ENABLE_EVENT_RECORDER': 'true', 'RMF_MIGRATE_WITHOUT_BACKUP': 'true'}
    sim_env = private(ROOT / 'sim.env', ''.join(f'{k}={v}\n' for k, v in env.items()))
    script = f'source /opt/ros/jazzy/setup.bash && source {BUILD}/install/setup.bash && exec bash {WS}/src/{DEPLOY}/scripts/rmf_deploy.sh'
    sh(['docker', 'run', '-d', '--name', SIM, '--network', NETWORK, '-p', f'127.0.0.1:{WEB_PORT}:8020', *as_me(),
        '--env-file', str(sim_env), '-v', f'{src}:{WS}:ro', '-v', f'{out}:{BUILD}:ro', '-v', f'{run_dir / "home"}:{HOME}',
        '-v', f'{run_dir / "logs"}:{LOGS}', '--entrypoint', 'bash', name, '-c', script])
    say(f'帶起調度系統（ROS_DOMAIN_ID {DOMAIN}；資料庫的 migration、event_recorder、RMF 的各部分，約 1～2 分鐘）')
    wait('網頁回應', lambda: http('GET', '/')[0] == 200, 240, every=2)
    wait('唯讀的群組 rmf_reader', lambda: psql("SELECT 1 FROM pg_roles WHERE rolname = 'rmf_reader'", check=False).stdout.strip(), 60)
    for sql in ('CREATE ROLE ai_agent LOGIN IN ROLE rmf_reader',            # fih_rmf_system 的 docs/design/postgresql/guide.md 第 4 節
                f"ALTER ROLE ai_agent PASSWORD '{state['ai_password']}'",   # 那裡用 \password 互動設定
                'ALTER ROLE ai_agent SET default_transaction_read_only = on',
                "ALTER ROLE ai_agent SET statement_timeout = '30s'",
                'ALTER ROLE ai_agent CONNECTION LIMIT 5'):
        psql(sql)
    cfg = reader_cfg()                # harness 的讀法照連線設定檔裡的名稱連（fih_rmf_system 的 guide.md 5.2）：這一套的放在 ROOT
    private(PG_SERVICE_FILE, f'[{cfg["service"]}]\nhost=127.0.0.1\nport={PG_PORT}\ndbname=rmf\nuser=ai_agent\n')
    private(PG_PASS_FILE, f'127.0.0.1:{PG_PORT}:rmf:ai_agent:{state["ai_password"]}\n')
    say(f'[PASS] 起好了：網頁 {WEB}、資料庫 127.0.0.1:{PG_PORT}（唯讀帳號 ai_agent，密碼在 {STATE}；harness 的讀法用 PGSERVICEFILE={PG_SERVICE_FILE}、'
        f'PGPASSFILE={PG_PASS_FILE}）；紀錄在 {run_dir}')
    return state


def s1(state: dict) -> dict:
    """劇本 S1：一台車、一個兩站的工作包、正常做完；最後在網頁改一個參數。回傳劇本做了什麼、什麼時候（之後寫答案用）。"""
    run_dir, src = Path(state['run_dir']), ROOT / 'src' / state['src']
    scenario, map_file = deploy_map((src / 'src' / DEPLOY / 'scripts' / 'rmf_deploy.sh').read_text(encoding='utf-8'))
    robot = roster_ids((src / 'src' / 'fih_rmf_maps' / 'maps' / scenario / 'robots.yaml').read_text(encoding='utf-8'))[0]
    map_id = get('/api/map_info').get('map_id')
    if not map_id:
        fail('GET /api/map_info 沒有 map_id：平台格式的 target_map 要它')
    kinds, adj = site_graph(json.loads((src / 'src' / 'fih_rmf_maps' / 'maps' / scenario / map_file).read_text(encoding='utf-8')))
    start, stops = pick([str(s.get('id')) for s in get('/api/stations').get('stations') or []], kinds, adj)
    steps = []

    def note(what: str, **detail) -> None:
        steps.append({'at': now(), 'what': what, **detail})
        say(f'  {what} {json.dumps(detail, ensure_ascii=False) if detail else ""}')

    admin = login('admin01', 'admin')
    status, payload, _ = http('POST', '/api/roster/from_robots_yaml', cookie=admin)
    note('名冊從 robots.yaml 帶入（admin01）', status=status)
    if status != 200:
        fail(f'名冊帶入失敗：HTTP {status} {str(payload)[:200]}')
    fleet = (f'source /opt/ros/jazzy/setup.bash && source {BUILD}/install/setup.bash && exec python3 {WS}/src/{FLEET}/load/fleet_sim.py '
             f'--map {WS}/src/fih_rmf_maps/maps/{scenario}/{map_file} --robots {robot}:{start} --stats {LOGS}/fleet_stats.json '
             f'> {LOGS}/fleet.log 2>&1')
    sh(['docker', 'exec', '-d', *as_me(), SIM, 'bash', '-c', fleet])
    note('模擬車開始回報', robot=robot, start=start)
    wait(f'{robot} 在線、閒著', lambda: robot_ready(robot), 90)
    snapshot(run_dir, 'before')
    first = int(psql('SELECT coalesce(max(id), 0) FROM analytics.events', reader=True).stdout.strip() or 0) + 1
    operator = login('operator01', 'operator')
    doc = platform_doc(map_id, stops, robot)
    status, payload, _ = http('POST', '/api/work_packages', doc, cookie=operator)
    note('送出工作包（operator01）', package=doc['work_package_id'], stops=stops, status=status)
    if status != 200 or not sent(payload):
        fail(f'工作包沒被收下：HTTP {status} {str(payload)[:300]}')
    end = wait('工作包結束', lambda: package_end(doc['work_package_id'], first - 1), 900, every=2)
    note('工作包結束', code=end)
    snapshot(run_dir, 'done')
    engineer = login('engineer01', 'engineer')
    old = tuning_value(get('/api/tuning'), TUNING_KEY)
    status, payload, _ = http('PUT', '/api/tuning', {'values': {TUNING_KEY: old + 1000}}, cookie=engineer)
    note('改參數（engineer01）', key=TUNING_KEY, old=old, new=old + 1000, status=status)
    if status != 200:
        fail(f'改參數失敗：HTTP {status} {str(payload)[:200]}')
    time.sleep(6)            # 各部分最慢約 5 秒讀到新值；event_recorder 一批最多等 1 秒
    snapshot(run_dir, 'after')
    return {'scenario': 's1', 'robot': robot, 'start': start, 'stops': stops, 'map': f'{scenario}/{map_file}', 'map_id': map_id,
            'package': doc['work_package_id'], 'document': doc, 'first_event_id': first, 'end': end, 'steps': steps}


def dictionary_events() -> dict:
    """事件字典的 events（代碼 → 欄位、使用中…；docs/調度系統文件/make_dictionary.py 從調度系統的參考表產生）。"""
    return json.loads(DICTIONARY.read_text(encoding='utf-8'))['events']


def against_dictionary(rows: list[dict], events: dict) -> dict:
    """錄到的事件（analytics.events 的每一列：code、fields）照事件字典核對 → {checked 幾筆、unknown 字典沒有的代碼：筆數、
    retired 已移除的代碼：筆數、fields 代碼 → 那一種事件沒有的欄位}（框架討論紀錄第 5 節〈st2a〉規則 4）。"""
    unknown, retired, fields = Counter(), Counter(), {}
    for r in rows:
        code = r.get('code') or '（沒有代碼）'
        entry = events.get(code)
        if entry is None:
            unknown[code] += 1
            continue
        if not entry['in_use']:
            retired[code] += 1
        extra = set(r.get('fields') or {}) - set(entry['fields'])
        if extra:
            fields[code] = sorted(extra | set(fields.get(code, [])))
    return {'checked': len(rows), 'unknown': dict(unknown), 'retired': dict(retired), 'fields': fields}


def card() -> tuple:
    """流程卡〈FLOW〉那一節（沒有是 None）與資料地圖。"""
    maps, _ = datamap.load(str(SKILLS))
    return next((f for f in flowcards.load(str(SKILLS))[0] if f['name'] == FLOW), None), maps


def against_flow(rows: list[dict], meta: dict) -> dict:
    """錄到的事件照流程卡〈工作包〉走劇本送的那一包（agent_core/flowcards.py；框架討論紀錄第 5 節〈st2b〉規則 2）→ 走到哪（flowcards.walk 的結果）
    加 problems（對不上劇本的地方）：S1 是一般的一包——要走到最後一步、一站一輪而且站照送的順序、每一輪走到一輪的最後一步、車是模擬的那一台、沒有出事。"""
    flow, maps = card()
    if flow is None:
        return {'problems': [f'流程卡沒有〈{FLOW}〉這一節，或寫錯了（skills_system/flows/；domain 的自我測試會指出哪裡）']}
    got = flowcards.walk(flow, eventdb.ordered(rows), meta['package'], maps)
    last, round_end = flow['steps'][-1]['say'], [st['say'] for st in flow['steps'] if st['repeat']][-1]
    stops = [r['values'].get('站') for r in got['rounds']]
    cars = sorted({r['values'].get('車') or '（沒有）' for r in got['rounds']})
    problems = [f'沒有走完：停在「{got["at"]}」' + (f'，{got["ended"]["say"]}了' if got['ended'] else '')] \
        if (got['ended'] or {}).get('say') != last else []
    problems += [f'站對不上：走到的是 {stops}，送的是 {meta["stops"]}'] if stops != [str(s) for s in meta['stops']] else []
    problems += [f'第 {k} 站（{r["values"].get("站")}）停在「{r["at"]}」' for k, r in enumerate(got['rounds'], 1) if r['at'] != round_end]
    problems += [f'車對不上：{cars}，劇本只給 {meta["robot"]}'] if cars != [meta['robot']] else []
    problems += [f'出事：{"、".join(t["code"] for t in got["trouble"])}'] if got['trouble'] else []
    return {**got, 'problems': problems}


# ---------- 跟著讀（harness 的讀法 agent_core/eventdb.py；框架討論紀錄第 5 節〈st3r〉） ----------

def reader_cfg() -> dict:
    """讀法檔的 events_db；連線設定檔與密碼檔指到這一套的（這個程式自己的環境變數，libpq 照它找）。"""
    os.environ['PGSERVICEFILE'], os.environ['PGPASSFILE'] = str(PG_SERVICE_FILE), str(PG_PASS_FILE)
    cfg, problems = eventdb.load(SERVICE)
    if cfg is None:
        fail(f'讀法檔 {SERVICE} 沒有 events_db 或寫錯了：{"；".join(problems) or "沒有這一節"}')
    return cfg


class Follow(threading.Thread):
    """跟著讀（規則 1、2）：從編號 start 之後，每 every 秒讀到沒有新的（每次最多 size 筆，讀滿了接著讀）；讀到 drop 筆之後斷線一次、
    從記下的編號重連接著讀；finish 之後再讀一次就停。讀到的照讀的順序放在 rows；most 是一次讀到最多幾筆，paged 是幾次讀滿了接著讀。"""

    def __init__(self, cfg: dict, connect, start: int, size: int = FOLLOW_ROWS, every: float = 1.0, drop: int = FOLLOW_DROP):
        super().__init__(daemon=True)
        self.cfg, self.connect, self.start_id, self.last = cfg, connect, start, start
        self.size, self.every, self.drop = size, every, drop
        self.rows, self.polls, self.restarts, self.error, self.most, self.paged = [], 0, 0, '', 0, 0
        self.done = threading.Event()

    def run(self) -> None:
        conn = None
        try:
            conn = self.connect(self.cfg)
            while True:
                stopping = self.done.wait(self.every)
                got, self.last = eventdb.catch_up(conn, self.cfg, self.last, self.size)
                self.polls += 1
                self.rows += got
                self.most, self.paged = max(self.most, len(got)), self.paged + (len(got) >= self.size)
                if not self.restarts and len(self.rows) >= self.drop:
                    conn.close()
                    conn = self.connect(self.cfg)       # 重連：只帶著記下的編號（self.last）
                    self.restarts += 1
                if stopping:
                    return
        except Exception as e:                          # 讀不到就停；比的時候寫出來
            self.error = f'{type(e).__name__}: {e}'
        finally:
            if conn is not None:
                conn.close()

    def finish(self) -> None:
        self.done.set()
        self.join(timeout=120)


def against_read(dump: list[dict], got: list[dict], start: int) -> list[str]:
    """跟著讀到的（got）跟整份匯出的（dump）比（規則 1、2）：編號 start 之後、讀到的最後一筆以前要一模一樣——不漏、不重複、照編號，
    時間（同一個時間點就算）、哪個程式、等級、代碼、欄位、原文都一樣 → [對不上的地方]。"""
    ids = [r['id'] for r in got]
    seen = {r['id']: r for r in got}
    end = max(ids) if ids else start
    want = {r['id']: r for r in dump if start < r['id'] <= end}
    twice = sorted(i for i, n in Counter(ids).items() if n > 1)
    out = [f'重複讀到：編號 {twice[:10]}'] if twice else []
    out += ['沒有照編號'] if ids != sorted(ids) else []
    missing, extra = sorted(set(want) - set(seen)), sorted(set(seen) - set(want))
    out += [f'漏了 {len(missing)} 筆：編號 {missing[:10]}'] if missing else []
    out += [f'多了 {len(extra)} 筆（整份匯出的沒有）：編號 {extra[:10]}'] if extra else []
    differ = [i for i in sorted(set(want) & set(seen)) if datetime.fromisoformat(want[i]['ts']) != datetime.fromisoformat(seen[i]['ts'])
              or any(want[i].get(k) != seen[i].get(k) for k in ('node', 'level', 'code', 'fields', 'line'))]
    out += [f'內容不一樣 {len(differ)} 筆：編號 {differ[:10]}'] if differ else []
    return out


def walk_view(walked: dict) -> dict:
    """照流程卡走的結果裡要比的部分（時間換成時間點，寫法不同也算同一個）：走到哪、怎麼結束、出事、幾筆、每一步與每一輪。"""
    def times(steps: dict) -> dict:
        return {k: [datetime.fromisoformat(t) for t in v] for k, v in steps.items()}
    return {'at': walked.get('at'), 'ended': (walked.get('ended') or {}).get('code'), 'records': walked.get('records'),
            'trouble': [t['code'] for t in walked.get('trouble') or []], 'steps': times(walked.get('steps') or {}),
            'rounds': [{'at': r['at'], 'again': r['again'], 'values': r['values'], 'steps': times(r['steps'])} for r in walked.get('rounds') or []]}


def blocked(conn) -> dict:
    """同一個連線設定檔連的：寫入、讀系統內部的資料表都要被擋（規則 4）→ {write: 擋住了, internal: 擋住了}。"""
    out = {}
    for name, sql, said in (('write', 'CREATE TABLE analytics.cah_probe (i int)', 'read-only'),
                            ('internal', 'SELECT 1 FROM rmf.events LIMIT 1', 'permission denied')):
        try:
            with conn.cursor() as cur:
                cur.execute(sql)
            out[name] = False
        except Exception as e:                          # psycopg2 的錯：照錯誤訊息認是不是被擋
            out[name] = said in str(e)
    return out


def read_report(events: list[dict], follow: Follow, cfg: dict, meta: dict) -> dict:
    """跟著讀的結果寫進 meta.json 的 read（規則 1～4）：跟整份匯出的比、照流程卡走的比、從這一包的第一筆往後讀、唯讀。"""
    out = {'start': follow.start_id, 'size': follow.size, 'polls': follow.polls, 'rows': len(follow.rows), 'most': follow.most,
           'paged': follow.paged, 'restarts': follow.restarts}
    problems = [f'跟著讀的時候出錯：{follow.error}'] if follow.error else []
    problems += against_read(events, follow.rows, follow.start_id)
    problems += [] if follow.restarts else [f'沒有斷線重連過（讀到 {len(follow.rows)} 筆，不到 {follow.drop} 筆）']
    conn = eventdb.connect(cfg)
    try:
        flow, maps = card()
        if meta.get('package') and flow is not None and 'flow' in meta:
            same = walk_view(against_flow(follow.rows, meta)) == walk_view(meta['flow'])
            problems += [] if same else ['跟著讀到的照流程卡走，跟用整份匯出的走的不一樣']
            fields = sorted({f for _, ns in maps for n in ns if (n['source'] or {}).get('events')
                             for f, to in n['relations'] if to == flow['object']})
            start = eventdb.first(conn, cfg, [(f, meta['package']) for f in fields])
            rows = eventdb.catch_up(conn, cfg, start - 1)[0] if start else []
            out['history'] = {'fields': fields, 'first': start, 'rows': len(rows)}
            if not start or walk_view(against_flow(rows, meta)) != walk_view(meta['flow']):
                problems.append(f'從這一包的第一筆（{start}）往後讀，照流程卡走的跟用整份匯出的走的不一樣')
        out['blocked'] = blocked(conn)
        problems += [f'唯讀沒擋住：{k}' for k, v in out['blocked'].items() if not v]
    finally:
        conn.close()
    return {**out, 'problems': problems}


# ---------- 位置（harness 的 agent_core/places.py；框架討論紀錄第 5 節〈st3p〉） ----------

PLACE_SKIP = (1.0, 3.0)      # 切換的前 1 秒到後 3 秒不判（規則 1：網頁的快照比事件晚 1～3.5 秒，探路那一次 runs/20261217_223924 量的）
POINT_RE = re.compile(r'(\S+?) 號點(?:「([^」]*)」)?')
WAY_RE = re.compile(r'在 (\S+?) 號點(?:「[^」]*」)?往 (\S+?) 號點(?:「[^」]*」)?的路上')
BETWEEN_RE = re.compile(r'停在 (\S+?) 號點(?:「[^」]*」)?與 (\S+?) 號點(?:「[^」]*」)?之間的路上')
ATTRS_RE = re.compile(r'(?:停在|到了) (\S+?) 號點(?:「[^」]*」)?（([^）]*)）')
ZONE_RE = re.compile(r'在([^「 ]+)「([^」]+)」裡（(.*)）')                                      # 一段：在哪一區
NEAR_RE = re.compile(r'(?:離(?: (\S+) 號(\S+?)|([^「 ]+)「([^」]+)」) ([\d.]+) 公尺|在(?: (\S+) 號(\S+?)|([^「 ]+)「([^」]+)」)裡面)')


def place_cfg() -> dict:
    """讀法檔的 places：每秒錄哪幾個路由、各欄位叫什麼、句子要說哪些。"""
    cfg, problems = places.load(SERVICE)
    if cfg is None:
        fail(f'讀法檔 {SERVICE} 沒有 places 或寫錯了：{"；".join(problems) or "沒有這一節"}')
    return cfg


class Watch(threading.Thread):
    """跑的時候每 every 秒錄一次 paths 的路由（位置要的即時狀態，讀法檔的 places），一個時間點一行寫進 api/live.jsonl
    （at 是錄的時間，epoch 秒；鍵是 route_name）。"""

    def __init__(self, run_dir: Path, paths: tuple, every: float = 1.0):
        super().__init__(daemon=True)
        self.path, self.paths, self.every, self.count = Path(run_dir) / 'api' / 'live.jsonl', paths, every, 0
        self.done = threading.Event()

    def run(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('w', encoding='utf-8') as out:
            while not self.done.wait(self.every):
                line = {'at': time.time()}
                for path in self.paths:
                    try:
                        status, payload, _ = http('GET', path)
                    except OSError as e:
                        status, payload = None, str(e)
                    line[route_name(path)] = {'status': status, 'body': payload}
                out.write(json.dumps(line, ensure_ascii=False) + '\n')
                out.flush()
                self.count += 1

    def finish(self) -> None:
        self.done.set()
        self.join(timeout=30)


def place_plan(meta: dict) -> tuple[list, list, list]:
    """照流程卡走出來的每一輪切段（規則 1）→ (位置的段 [(開始, 結束, ('at'｜'way', 點))], 位置切換的時間（車接下、到站）,
    工作切換的時間 [第一輪配到車, 完成])：第一輪車接下之前停在出發的點；每一輪車接下到到站在路上、要去這一輪的站；
    到站到下一輪車接下（最後一輪到錄完）在這一輪的站。第一輪配到車到完成之間手上有這一包或保留給它，之前與之後沒有工作。時間是 epoch 秒。"""
    rounds = meta['flow']['rounds']

    def take(walked: dict, step: str) -> float:
        return datetime.fromisoformat(walked['steps'][step][0]).timestamp()

    where, cuts, begin, here = [], [], float('-inf'), str(meta['start'])
    for r in rounds:
        go, there, stop = take(r, '車接下'), take(r, '到站'), str(r['values']['站'])
        where += [(begin, go, ('at', here)), (go, there, ('way', stop))]
        cuts += [go, there]
        begin, here = there, stop
    where.append((begin, float('inf'), ('at', here)))
    return where, cuts, [take(rounds[0], '配到車'), take(meta['flow'], '完成')]


def place_index(topo: dict, cfg: dict) -> dict:
    """評測這邊自己讀拓樸（不經過 places）：點 {編號: (名字, 屬性)}、路段 {兩端}、區域 {編號: (名字, 種類, 屬性)}。"""
    t = cfg['topology']
    a, b = t['ends']

    def props(obj: dict) -> dict:
        return {r.get(t['key']): r.get(t['value']) for r in obj.get(t['fields']) or []}
    return {'points': {str(p[t['id']]): (str(p.get(t['name']) or ''), props(p)) for p in topo.get(t['points']) or []},
            'edges': {frozenset((str(e[a]), str(e[b]))) for e in topo.get(t['edges']) or []},
            'zones': {str(z[t['id']]): (str(z.get(t['name']) or ''), z.get(t['kind']), props(z)) for z in topo.get(t['zones']) or []}}


def plain(words: dict, geometry: str, key: str, value) -> str | None:
    """字典裡那個值的說法（括號裡的補充不算）；字典沒有的 None。"""
    said = ((words.get(f'{geometry}:{key}') or {}).get('values') or {}).get(str(value))
    return re.sub(r'（[^（）]*）$', '', said) if said else None


def read_back(text: str, robots: list[str], ix: dict, words: dict, cfg: dict) -> list[str]:
    """從句子讀回來核對（規則 2、4）：車是資源監控列的；點的編號在拓樸、名字一樣；路段在拓樸上；區域的名字、種類的字對得上；
    禁行區是拓樸上的、在讀法檔說的距離內；點與區域的屬性用的是字典裡那個值的說法。"""
    t, say = cfg['topology'], cfg['say']
    out = []
    head = re.match(r'(\S+?)(?:（離線）)?：', text)
    if not head or head.group(1) not in robots:
        out.append(f'句子開頭不是資源監控列的車：{text[:30]}')
    for pid, name in POINT_RE.findall(text):
        if pid not in ix['points']:
            out.append(f'{pid} 號點不在拓樸上')
        elif name != ix['points'][pid][0]:
            out.append(f'{pid} 號點的名字寫「{name}」，拓樸是「{ix["points"][pid][0]}」')
    for a, b in WAY_RE.findall(text) + BETWEEN_RE.findall(text):
        if frozenset((a, b)) not in ix['edges']:
            out.append(f'{a}、{b} 之間拓樸上沒有路段')
    for pid, attrs in ATTRS_RE.findall(text):
        props = (ix['points'].get(pid) or ('', {}))[1]
        for key in say['point']:
            want = plain(words, t['point'], key, props.get(key)) if props.get(key) is not None else None
            if want and want not in attrs.split('，'):
                out.append(f'{pid} 號點的 {key} 沒照字典說（要「{want}」）')
    for part in text.partition('：')[2].rstrip('。').split('；'):
        zone = ZONE_RE.fullmatch(part)
        if zone:
            out += zone_back(*zone.groups(), ix, words, cfg)
            continue
        near = NEAR_RE.fullmatch(part)
        if near:
            zid, word, nword, name, far, inid, inword, inname_word, inname = near.groups()
            out += near_back(zid or inid, name or inname, word or nword or inword or inname_word, float(far) if far else 0.0, ix, words, cfg)
    return out


def zone_back(word: str, name: str, attrs: str, ix: dict, words: dict, cfg: dict) -> list[str]:
    """「在<種類>「名字」裡（屬性，…）」：名字是拓樸上的區域、種類與屬性的字照字典。"""
    t = cfg['topology']
    found = [z for z in ix['zones'].values() if z[0] == name]
    if not found:
        return [f'區域「{name}」不在拓樸上']
    _, kind, props = found[0]
    out = [] if word == plain(words, t['zone'], t['kind'], kind) else [f'區域「{name}」的種類寫「{word}」，字典是「{plain(words, t["zone"], t["kind"], kind)}」']
    for key in cfg['say']['zone']:
        want = plain(words, t['zone'], key, props.get(key)) if props.get(key) is not None else None
        if want and want not in attrs.split('，'):
            out.append(f'區域「{name}」的 {key} 沒照字典說（要「{want}」）')
    return out


def near_back(zid: str | None, name: str | None, word: str, far: float, ix: dict, words: dict, cfg: dict) -> list[str]:
    """「離 N 號<種類> d 公尺」「在<種類>「名字」裡面」：是拓樸上的區域、種類是讀法檔說要量距離的、距離在那個公尺內。"""
    t = cfg['topology']
    zone = ix['zones'].get(zid) if zid else next((z for z in ix['zones'].values() if z[0] == name), None)
    if zone is None:
        return [f'{zid or name} 不在拓樸上']
    if zone[1] not in cfg['say']['near'] or word != plain(words, t['zone'], t['kind'], zone[1]):
        return [f'{zid or name} 不是讀法檔說要量距離的區域（寫「{word}」）']
    return [f'{zid or name} 寫 {far:g} 公尺，超過 {cfg["say"]["near"][zone[1]]} 公尺'] if far > cfg['say']['near'][zone[1]] else []


def near(at: float, cuts: list[float]) -> bool:
    """在某一個切換的前 PLACE_SKIP[0] 秒到後 PLACE_SKIP[1] 秒裡（不判）。"""
    return any(c - PLACE_SKIP[0] <= at <= c + PLACE_SKIP[1] for c in cuts)


def against_places(run_dir: Path, meta: dict, cfg: dict) -> dict:
    """位置（規則 1～4）：跑的時候每秒錄的即時狀態，每一台寫一句（agent_core/places.py），跟照流程卡走出來的段、拓樸、字典對 →
    meta.json 的 places（幾個時間點、判了幾個、每一段的例子、對不上的）。規則 1 從第一次收到劇本那一台的回報起才判（之前系統也不知道它在哪，
    記在 unseen）；之後每一秒都判，不見了算錯。"""
    words = json.loads(DICTIONARY.read_text(encoding='utf-8'))['topology']
    topo_file, live = run_dir / 'api' / 'before' / f'{route_name(cfg["topology"]["get"])}.json', run_dir / 'api' / 'live.jsonl'
    if not topo_file.exists() or not live.exists():
        return {'problems': ['沒有錄到拓樸或每秒的即時狀態（api/before、api/live.jsonl）']}
    topo = json.loads(topo_file.read_text(encoding='utf-8'))['body']
    ix, (where, moves, works) = place_index(topo, cfg), place_plan(meta)
    robot, word, package = meta['robot'], cfg['say']['package'], meta['package']
    owned, held = f'手上有{word} {package}', f'保留給{word} {package}'
    keys = (route_name(cfg['state']['get']), route_name(cfg['moving']['get']))
    judged, examples, problems, count, skipped, unseen, seen = Counter(), {}, [], 0, 0, 0, False
    for line in (json.loads(x) for x in live.read_text(encoding='utf-8').splitlines() if x.strip()):
        count += 1
        state, moving = (line.get(k) or {} for k in keys)
        if state.get('status') != 200:
            problems.append(f'{line["at"]:.1f} 資源監控讀不到（{state.get("status")}）')
            continue
        facts, said = places.describe(cfg, words, topo, state['body'], moving['body'] if moving.get('status') == 200 else None)
        robots = [str(r.get(cfg['state']['robot'])) for r in state['body'].get(cfg['state']['robots']) or []]
        problems += said + ([f'{line["at"]:.1f} 有車沒有句子（{robots}）'] if sorted(f['robot'] for f in facts) != sorted(robots) else [])
        problems += [p for f in facts for p in read_back(f['text'], robots, ix, words, cfg)]
        mine = next((f['text'] for f in facts if f['robot'] == robot), '')
        at = line['at']
        seen = seen or any(str(r.get(cfg['state']['robot'])) == robot and r.get(cfg['state']['seen']) is not False
                           for r in state['body'].get(cfg['state']['robots']) or [])
        if not seen:
            unseen += 1
            continue
        busy = works[0] <= at < works[1]
        if not near(at, works) and not busy and '手上沒有工作' not in mine:
            problems.append(f'{at:.1f} 要說手上沒有工作：{mine}')
        if not near(at, works) and busy and owned not in mine and held not in mine:
            problems.append(f'{at:.1f} 要說手上有{word} {package} 或保留給它：{mine}')
        if near(at, moves):
            skipped += 1
            continue
        n = next(i for i, (t0, t1, _) in enumerate(where) if t0 <= at < t1)
        kind, node = where[n][2]
        judged[n] += 1
        examples.setdefault(n, mine)
        if kind == 'at' and not re.match(rf'{re.escape(robot)}：(停在|到了) {re.escape(node)} 號點', mine):
            problems.append(f'{at:.1f} 要在 {node}：{mine}')
        if kind == 'way' and not (WAY_RE.match(mine.split('：', 1)[-1]) and f'{owned}，要去 {node} 號點' in mine):
            problems.append(f'{at:.1f} 要在往 {node} 的路上：{mine}')
    segments = [{'expect': f'{kind} {node}', 'judged': judged[n], 'example': examples.get(n, '')} for n, (_, _, (kind, node)) in enumerate(where)]
    problems += [f'第 {n + 1} 段（{s["expect"]}）一秒都沒判到' for n, s in enumerate(segments) if not s['judged']]
    problems = list(dict.fromkeys(problems))
    return {'snapshots': count, 'judged': sum(judged.values()), 'skipped': skipped, 'unseen': unseen, 'segments': segments,
            'problems': problems[:20] + ([f'另外還有 {len(problems) - 20} 個'] if len(problems) > 20 else [])}


def record(state: dict, result: dict, error: str, follow: Follow, cfg: dict, watch: Watch, where: dict) -> dict:
    """錄下來：全部的事件（唯讀帳號讀 analytics.events）、部署腳本的輸出、資料區（金鑰除外），寫 meta.json
    （跟著讀的在 read、每秒的位置在 places）。"""
    run_dir = Path(state['run_dir'])
    rows = psql('SELECT row_to_json(e) FROM (SELECT * FROM analytics.events ORDER BY id) e', reader=True, check=False)
    (run_dir / 'events.jsonl').write_text(rows.stdout, encoding='utf-8')
    logs = sh(['docker', 'logs', SIM], check=False)
    (run_dir / 'logs' / 'deploy.log').write_text(logs.stdout + logs.stderr, encoding='utf-8')
    events = [json.loads(line) for line in rows.stdout.splitlines() if line.strip()]
    codes = Counter(e['code'] for e in events)
    meta = {'error': error, 'repo_head': git('rev-parse', '--short=9', 'HEAD'), 'src': state['src'], 'image': state['image'],
            'domain': DOMAIN, 'web': WEB, 'pg': f'127.0.0.1:{PG_PORT}', 'started': state['started'], 'recorded': now(),
            'events': sum(codes.values()), 'codes': dict(codes.most_common()), 'dictionary': against_dictionary(events, dictionary_events()),
            'appdata': copy_appdata(run_dir / 'home' / '.fih_rmf', run_dir / 'appdata'), **result}
    if result.get('package'):
        meta['flow'] = against_flow(events, meta)
    meta['read'] = read_report(events, follow, cfg, meta)
    if 'flow' in meta:
        meta['places'] = {'watched': watch.count, **against_places(run_dir, meta, where)}
    (run_dir / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    return meta


def cmd_run(args) -> None:
    state = cmd_up(args)
    cfg, where = reader_cfg(), place_cfg()
    conn = eventdb.connect(cfg)
    try:
        start = eventdb.latest(conn, cfg)                # 從現在開始跟著讀，之前的不算
    finally:
        conn.close()
    follow, watch = Follow(cfg, eventdb.connect, start), Watch(Path(state['run_dir']), (where['state']['get'], where['moving']['get']))
    follow.start()
    watch.start()
    result, error = {}, ''
    try:
        result = s1(state)
    except SystemExit as e:          # 劇本中途失敗：錄到的照樣留下來，方便查
        error = str(e)
    follow.finish()
    watch.finish()
    meta = record(state, result, error, follow, cfg, watch, where)
    if not args.keep:
        cmd_down(args)
    if error:
        fail(f'{error.removeprefix("[ERROR] ")}（錄到的在 {state["run_dir"]}）')
    walked, read, at = meta['flow'], meta['read'], meta['places']
    if walked['problems']:
        fail(f'S1 錄好了，照流程卡走對不上劇本（{state["run_dir"]} 的 meta.json 的 flow）：{"；".join(walked["problems"])}')
    if read['problems']:
        fail(f'S1 錄好了，跟著讀的對不上（{state["run_dir"]} 的 meta.json 的 read）：{"；".join(read["problems"])}')
    if at['problems']:
        fail(f'S1 錄好了，位置對不上（{state["run_dir"]} 的 meta.json 的 places）：{"；".join(at["problems"])}')
    say(f'[PASS] S1 錄好了：{state["run_dir"]}；事件 {meta["events"]} 筆，工作包 {meta["end"]}，照流程卡走到「{walked["at"]}」、'
        f'{len(walked["rounds"])} 站；跟著讀 {read["rows"]} 筆（每秒讀一次、讀了 {read["polls"]} 次，一次最多讀到 {read["most"]} 筆，{read["paged"]} 次讀滿 {read["size"]} 筆接著讀；斷線重連 {read["restarts"]} 次）'
        f'跟整份匯出的一樣，照流程卡走的也一樣；從這一包的第一筆往後讀（{read["history"]["rows"]} 筆）也一樣；唯讀擋得住寫入與內部的資料表；'
        f'位置每秒錄了 {at["snapshots"]} 次、判了 {at["judged"]} 次（切換前後 {at["skipped"]} 次、車開始回報之前 {at["unseen"]} 次不判），每一段都跟流程卡走的對得上、'
        f'句子裡的點、路段、區域都在拓樸上、字照字典；資料區 {len(meta["appdata"])} 個檔')


def cmd_down(_args) -> None:
    for name in (SIM, PG):
        if exists('container', name):
            sh(['docker', 'rm', '-f', '-v', name])
    if exists('network', NETWORK):
        sh(['docker', 'network', 'rm', NETWORK])
    for path in (STATE, ROOT / 'pg.env', ROOT / 'sim.env', PG_SERVICE_FILE, PG_PASS_FILE):
        path.unlink(missing_ok=True)
    say(f'[PASS] 關掉了：{SIM}、{PG} 與網路 {NETWORK} 都刪了（紀錄留在 {ROOT / "runs"}）')


def cmd_status(_args) -> None:
    name = image_name()
    say(f'fih_humanoid_amr：{REPO}（原始碼 {src_key()}，HEAD {git("rev-parse", "--short=9", "HEAD")}）')
    say(f'映像 {name}：{"有" if exists("image", name) else "沒有"}；{PG_IMAGE}：{"有" if exists("image", PG_IMAGE) else "沒有"}；'
        f'建置：{"有" if (ROOT / "build" / src_key() / "install" / "setup.bash").exists() else "沒有"}')
    for container in (PG, SIM):
        running = sh(['docker', 'inspect', '-f', '{{.State.Status}}', container], check=False).stdout.strip()
        say(f'{container}：{running or "沒有"}')
    if STATE.exists():
        say(f'起著的這一套：網頁 {WEB}、資料庫 127.0.0.1:{PG_PORT}；紀錄 {load_state()["run_dir"]}')


def cmd_check(args) -> None:
    run_dir = Path(args.run) if args.run else max(p for p in (ROOT / 'runs').iterdir() if p.is_dir())
    rows = [json.loads(line) for line in (run_dir / 'events.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    meta = json.loads((run_dir / 'meta.json').read_text(encoding='utf-8'))
    meta['dictionary'] = got = against_dictionary(rows, dictionary_events())
    if meta.get('package'):
        meta['flow'] = against_flow(rows, meta)
    if meta.get('flow') and (run_dir / 'api' / 'live.jsonl').exists():
        meta['places'] = {**meta.get('places', {}), **against_places(run_dir, meta, place_cfg())}
    (run_dir / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    bad = [f'{got["checked"]} 筆裡有對不上事件字典的（meta.json 的 dictionary）：字典沒有的 {got["unknown"]}、已移除的 {got["retired"]}、'
           f'欄位 {got["fields"]}'] if got['unknown'] or got['retired'] or got['fields'] else []
    bad += [f'照流程卡走對不上劇本（meta.json 的 flow）：{"；".join(meta["flow"]["problems"])}'] if meta.get('flow', {}).get('problems') else []
    bad += [f'位置對不上（meta.json 的 places）：{"；".join(meta["places"]["problems"])}'] if meta.get('places', {}).get('problems') else []
    if bad:
        fail(f'{run_dir}：' + '；'.join(bad))
    walked = f'；照流程卡走到「{meta["flow"]["at"]}」、{len(meta["flow"]["rounds"])} 站，都對上劇本（meta.json 的 flow）' if meta.get('flow') else ''
    where = (f'；位置 {meta["places"]["snapshots"]} 個時間點、判了 {meta["places"]["judged"]} 個都對得上（meta.json 的 places）'
             if meta.get('places') else '')
    say(f'[PASS] {run_dir}：{got["checked"]} 筆都對上事件字典（代碼都在、都使用中、欄位都是那一種事件有的；meta.json 的 dictionary）{walked}{where}')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('image', help='建映像、下載 postgres:17').set_defaults(func=cmd_image)
    build = sub.add_parser('build', help='匯出原始碼、建置')
    build.add_argument('--force', action='store_true', help='已經建置過也重建')
    build.set_defaults(func=cmd_build)
    sub.add_parser('up', help='只起一套，不跑劇本').set_defaults(func=cmd_up)
    run = sub.add_parser('run', help='起一套、跑劇本、錄下來')
    run.add_argument('scenario', choices=['s1'])
    run.add_argument('--keep', action='store_true', help='跑完不關（開發時接著讀它）')
    run.set_defaults(func=cmd_run)
    sub.add_parser('down', help='關掉、刪掉容器與網路').set_defaults(func=cmd_down)
    sub.add_parser('status', help='現在的狀態').set_defaults(func=cmd_status)
    check = sub.add_parser('check', help='錄到的事件照事件字典重新核對、送的工作包照流程卡再走一次、每秒的位置重寫重對，寫進 meta.json')
    check.add_argument('run', nargs='?', help='紀錄的資料夾（預設最新的一次）')
    check.set_defaults(func=cmd_check)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
