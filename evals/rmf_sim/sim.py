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
                                          跑的時候 harness 的讀法（agent_core/retrieval/eventdb.py）跟著讀事件資料庫，跑完跟整份匯出的比（meta.json 的 read）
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
import socket
import subprocess
import sys
import tempfile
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
from agent_core.retrieval import datamap, eventdb, flowcards, places, status, walker  # noqa: E402  讀事件資料庫、照流程卡走、位置、追蹤、問現況（通用的程式；讀法、卡與地圖在 skills_system）
from agent_core.background import tracking  # noqa: E402
from agent_core.common.config import BACKGROUND_NOTICES  # noqa: E402  問現況的通知最多幾則（跟背景現況一樣）
from skills_system.scripts import _api_common as api_common  # noqa: E402  即時畫面（/api/ws）的連線：跟 api_query 同一份
from agent_core.background import track as web_track  # noqa: E402  網頁的追蹤（Service、Group：用說的設提醒的重播）
from agent_core.interface import dbsetup  # noqa: E402  唯讀帳號與兩個連線的檔：跟 python3 web_console.py --setup-db 同一份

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
SNAPSHOTS = ('/api/resources', '/api/interruptions', '/api/health', '/api/schedule', '/api/robots', '/api/stations', '/api/map_info', '/api/topology',
             '/api/tuning', '/api/auto_dispatch', '/api/roster', '/api/dispatch/work_packages')
END_CODES = ('ORC_PACKAGE_DONE', 'ORC_PACKAGE_ABORTED', 'ORC_PACKAGE_CANCELLED', 'ORC_PACKAGE_PAUSED')   # S1 等到其中一筆就往下
FRAMES_MAX_SEC = 3600                                           # 即時畫面一條連線最多收這麼久（之後重連；S1 一次約 2 分鐘）
S1_TASK = 'S1 模擬：兩站'                                       # S1 送的工作包的名字（平台格式的 task）；追蹤照這個名字開始
TUNING_KEY = 'scheduler.l2_window_ms'                           # S1 最後改的參數（資料區的 overrides.yaml 記誰改的）
STATE = ROOT / 'state.json'                                     # 起著的這一套：紀錄的位置、資料庫的密碼（權限 600，down 時刪）
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 只連本機，不走代理
DICTIONARY = SKILLS / 'rmf_dispatch' / 'dictionary.json'   # 調度系統的事件字典
FLOW = '工作包'                                                  # 劇本送的工作包照流程卡的這一節走（skills_system/rmf_dispatch/FLOWS.md）
SERVICE = SKILLS / 'rmf_dispatch' / 'rmf.service.json'                     # 讀法檔：events_db 是 harness 讀事件資料庫的讀法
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
        fail(f'{" ".join(x for x in cmd[:4] if "=" not in x)}… 結束碼 {done.returncode}：{(done.stderr or done.stdout)[-800:]}')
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


def fleet_list(robots: list[str]) -> str:
    """車隊清單（robots.yaml 的寫法，一行一台）：出事的劇本要比部署的多幾台時，開機前掛在建置好的那一份上面（只在這一套模擬容器裡，
    原始碼與建置的成品都不動；調度系統開機時才讀這份，網頁名冊加的車它不訂閱）。"""
    return '# 評測的出事劇本：部署的車隊清單多加幾台（只在這一套模擬容器裡）\nrobots:\n' + ''.join(f'  - id: {r}\n' for r in robots)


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
    return {'schema_version': '2.0', 'work_package_id': str(uuid.uuid4()), 'task': S1_TASK, 'target_map': map_id,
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


def cmd_up(_args, folder: str = 'runs', suffix: str = '', extra_robots: tuple[str, ...] = ()) -> dict:
    """起一套：紀錄寫在 ROOT/folder/<時間><suffix>/（出事的劇本 incidents.py 用 folder='incidents'，不跟 S1 的混在一起）。
    extra_robots：部署的車隊清單之外多加的車（fleet_list，清單也存在紀錄的資料夾 robots.yaml）。"""
    if exists('container', SIM) or exists('container', PG):
        fail(f'已經有一套在跑（{SIM}、{PG}）：先 python3 evals/rmf_sim/sim.py down')
    key, name = src_key(), image_name()
    src, out = ROOT / 'src' / key, ROOT / 'build' / key
    if not (out / 'install' / 'setup.bash').exists() or not exists('image', PG_IMAGE):
        fail('還沒準備好：先 python3 evals/rmf_sim/sim.py image，再 build')
    run_dir = ROOT / folder / (datetime.now().strftime('%Y%m%d_%H%M%S') + suffix)
    for sub in ('home', 'logs', 'api'):
        (run_dir / sub).mkdir(parents=True)
    state = {'run_dir': str(run_dir), 'image': name, 'src': key, 'started': now(),
             'pg_password': secrets.token_hex(16), 'ai_password': secrets.token_hex(16)}
    private(STATE, json.dumps(state, ensure_ascii=False, indent=1))
    if not exists('network', NETWORK):
        sh(['docker', 'network', 'create', NETWORK])
    pg_up(state)
    env = {'HOME': HOME, 'TZ': 'Asia/Taipei', 'ROS_DOMAIN_ID': DOMAIN, 'RMW_IMPLEMENTATION': 'rmw_cyclonedds_cpp',
           'PYTHONDONTWRITEBYTECODE': '1', 'PGHOST': PG, 'PGPORT': '5432', 'PGDATABASE': 'rmf', 'PGUSER': 'rmf',
           'PGPASSWORD': state['pg_password'], 'RMF_ENABLE_EVENT_RECORDER': 'true', 'RMF_MIGRATE_WITHOUT_BACKUP': 'true'}
    sim_env = private(ROOT / 'sim.env', ''.join(f'{k}={v}\n' for k, v in env.items()))
    script = f'source /opt/ros/jazzy/setup.bash && source {BUILD}/install/setup.bash && exec bash {WS}/src/{DEPLOY}/scripts/rmf_deploy.sh'
    fleet = []
    if extra_robots:
        scenario, _ = deploy_map((src / 'src' / DEPLOY / 'scripts' / 'rmf_deploy.sh').read_text(encoding='utf-8'))
        base = roster_ids((src / 'src' / 'fih_rmf_maps' / 'maps' / scenario / 'robots.yaml').read_text(encoding='utf-8'))
        (run_dir / 'robots.yaml').write_text(fleet_list(base + list(extra_robots)), encoding='utf-8')
        fleet = ['-v', f'{run_dir / "robots.yaml"}:{BUILD}/install/fih_rmf_maps/share/fih_rmf_maps/maps/{scenario}/robots.yaml:ro']
    sh(['docker', 'run', '-d', '--name', SIM, '--network', NETWORK, '-p', f'127.0.0.1:{WEB_PORT}:8020', *as_me(),
        '--env-file', str(sim_env), '-v', f'{src}:{WS}:ro', '-v', f'{out}:{BUILD}:ro', *fleet, '-v', f'{run_dir / "home"}:{HOME}',
        '-v', f'{run_dir / "logs"}:{LOGS}', '--entrypoint', 'bash', name, '-c', script])
    say(f'帶起調度系統（ROS_DOMAIN_ID {DOMAIN}；資料庫的 migration、event_recorder、RMF 的各部分，約 1～2 分鐘）')
    wait('網頁回應', lambda: http('GET', '/')[0] == 200, 240, every=2)
    reader_up(state)
    cfg = reader_cfg()                # harness 的讀法照連線設定檔裡的名稱連（fih_rmf_system 的 guide.md 5.2）：這一套的放在 ROOT
    values = {'host': '127.0.0.1', 'port': PG_PORT, 'dbname': 'rmf', 'user': 'ai_agent'}
    dbsetup.write_private(PG_SERVICE_FILE, dbsetup.merge_service('', cfg['service'], values))
    dbsetup.write_private(PG_PASS_FILE, dbsetup.merge_pgpass('', '127.0.0.1', PG_PORT, 'rmf', 'ai_agent', state['ai_password']))
    say(f'[PASS] 起好了：網頁 {WEB}、資料庫 127.0.0.1:{PG_PORT}（唯讀帳號 ai_agent，密碼在 {STATE}；harness 的讀法用 PGSERVICEFILE={PG_SERVICE_FILE}、'
        f'PGPASSFILE={PG_PASS_FILE}）；紀錄在 {run_dir}')
    return state


def pg_up(state: dict) -> None:
    """資料庫的容器：照這一套的密碼起、等它接受連線（up 與〈st4d〉規則 4 的重建用同一份）。"""
    pg_env = private(ROOT / 'pg.env', f'POSTGRES_PASSWORD={state["pg_password"]}\n')
    sh(['docker', 'run', '-d', '--name', PG, '--network', NETWORK, '-p', f'127.0.0.1:{PG_PORT}:5432', '-e', 'TZ=Asia/Taipei',
        '-e', 'POSTGRES_DB=rmf', '-e', 'POSTGRES_USER=rmf', '--env-file', str(pg_env), PG_IMAGE])
    wait('PostgreSQL', lambda: sh(['docker', 'exec', PG, 'pg_isready', '-h', '127.0.0.1', '-U', 'rmf', '-d', 'rmf'],
                                  check=False).returncode == 0, 60)


def reader_up(state: dict) -> None:
    """唯讀帳號：等調度系統建好唯讀的群組（讀法檔 events_db 的 reader；它連上資料庫時套用 migration），照部署的方式建 ai_agent（密碼照這一套的）。
    SQL 跟 python3 web_console.py --setup-db 同一份（dbsetup.reader_sql：fih_rmf_system 的 docs/design/postgresql/guide.md 第 4 節，密碼送 SCRAM）。"""
    _, reader, problems = dbsetup.reader_of(SERVICE)
    if problems:
        fail(f'讀法檔 {SERVICE} 的 events_db 寫錯了：{"；".join(problems)}')
    wait(f'唯讀的群組 {reader["group"]}', lambda: psql(f"SELECT 1 FROM pg_roles WHERE rolname = '{reader['group']}'", check=False).stdout.strip(), 120)
    ok, said = dbsetup.psql(PG, 'rmf', 'rmf', dbsetup.reader_sql('ai_agent', state['ai_password'], reader))
    if not ok:
        fail(f'唯讀帳號沒有建好：{said}')


def rebuild_db(state: dict) -> dict:
    """〈st4d〉規則 4：資料庫的容器連資料刪掉、照同樣的設定重建（調度系統的事件紀錄自己重連、建資料表），唯讀帳號照部署的方式重建（同一個密碼：
    harness 的連線設定不用改）。刪掉之前把整份事件匯出到 events_before.jsonl（record 合起來核對）→ {at（刪掉）, ready（新的接受連線）,
    reader（唯讀帳號建好）, before（匯出幾筆）}。"""
    rows = psql('SELECT row_to_json(e) FROM (SELECT * FROM analytics.events ORDER BY id) e', reader=True).stdout
    (Path(state['run_dir']) / 'events_before.jsonl').write_text(rows, encoding='utf-8')
    at = time.time()
    sh(['docker', 'rm', '-f', '-v', PG])
    pg_up(state)
    ready = time.time()
    reader_up(state)
    return {'at': at, 'ready': ready, 'reader': time.time(), 'before': len([x for x in rows.splitlines() if x.strip()])}


def arrived(track: 'Track', page: 'Page') -> bool:
    """〈st4d〉規則 4 什麼時候重建：harness 的兩個讀法（跟著跑的 Track、網頁）都讀到第一站「到站」了（之前寫進去的都讀到了）。"""
    def first(view: dict | None) -> bool:
        return bool((((view or {}).get('rounds') or [{}])[0].get('steps') or {}).get('到站'))
    mine = track.board.trackers if track.board else []
    return bool(mine) and first(mine[0].walked) and any(first(t.get('view')) for t in (page.last or {}).get('trackings') or [])


def s1(state: dict, rebuild=None) -> dict:
    """劇本 S1：一台車、一個兩站的工作包、正常做完；最後在網頁改一個參數。回傳劇本做了什麼、什麼時候（之後寫答案用）。
    rebuild：送出之後叫它（〈st4d〉規則 4：等讀到第一站到站、資料庫連資料重建；rebuild_db 的結果記在 rebuilt），之後新的資料庫從 1 編號。"""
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
    rebuilt = rebuild() if rebuild else None
    if rebuilt:
        note('資料庫連資料重建（〈st4d〉規則 4）', **rebuilt)
    end = wait('工作包結束', lambda: package_end(doc['work_package_id'], 0 if rebuilt else first - 1), 900, every=2)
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
            'package': doc['work_package_id'], 'document': doc, 'first_event_id': first, 'end': end, 'steps': steps,
            **({'rebuilt': rebuilt} if rebuilt else {})}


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
    """錄到的事件照流程卡〈工作包〉走劇本送的那一包（agent_core/retrieval/flowcards.py；框架討論紀錄第 5 節〈st2b〉規則 2）→ 走到哪（flowcards.walk 的結果）
    加 problems（對不上劇本的地方）：S1 是一般的一包——要走到最後一步、一站一輪而且站照送的順序、每一輪走到一輪的最後一步、車是模擬的那一台、沒有出事。"""
    flow, maps = card()
    if flow is None:
        return {'problems': [f'流程卡沒有〈{FLOW}〉這一節，或寫錯了（skills_system/rmf_dispatch/FLOWS.md；domain 的自我測試會指出哪裡）']}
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


# ---------- 跟著讀（harness 的讀法 agent_core/retrieval/eventdb.py；框架討論紀錄第 5 節〈st3r〉） ----------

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
    """照流程卡走的結果裡要比的部分（時間換成時間點，寫法不同也算同一個）：名字、計畫、走到哪、怎麼結束、出事、幾筆、每一步與每一輪。"""
    def times(steps: dict) -> dict:
        return {k: [datetime.fromisoformat(t) for t in v] for k, v in steps.items()}
    return {'name': walked.get('name'), 'plan': walked.get('plan'), 'at': walked.get('at'), 'ended': (walked.get('ended') or {}).get('code'),
            'records': walked.get('records'),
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


# ---------- 位置（harness 的 agent_core/retrieval/places.py；框架討論紀錄第 5 節〈st3p〉） ----------

ETA_OFF = 10.0               # 「還要多久到」說的到站時間（harness 照排程算的）跟真的到站最多差幾秒（錄過的 52 次：+0.9～-4.3）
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


class Frames(threading.Thread):
    """跑的時候一直開著網頁的即時畫面（/api/ws，約每 0.5 秒一幀；api_query 的工作包、佇列那幾種查法讀它），記住最新的一幀與收到的時間，
    Watch 每一次錄的時候帶上（框架討論紀錄〈問現況〉第 0 步：錄下來的那一秒要答得出工作包的問題）。斷了等一秒重連；讀不到記下原因。"""

    def __init__(self, path: str = '/api/ws'):
        super().__init__(daemon=True)
        self.path, self.latest, self.at, self.error, self.count = path, None, None, '', 0
        self.done, self.lock = threading.Event(), threading.Lock()

    def run(self) -> None:
        svc = api_common.load_services()[0].get('rmf')
        while not self.done.is_set():
            try:
                with api_common.WsStream(svc, WEB, self.path) as ws:
                    for _, data in ws.frames(duration=FRAMES_MAX_SEC):
                        with self.lock:
                            self.latest, self.at, self.error = data, time.time(), ''
                            self.count += 1
                        if self.done.is_set():
                            return
                    end = ws.end_text()
                if end:
                    with self.lock:
                        self.error = end
            except api_common.WsError as e:
                with self.lock:
                    self.error = str(e)
            self.done.wait(1.0)

    def take(self) -> dict:
        """錄的那一刻：{status, body, age}——最新的一幀與收到之後過了幾秒；還沒收到時 status 是 None、body 寫原因。"""
        with self.lock:
            if self.latest is None:
                return {'status': None, 'body': self.error or '還沒收到即時畫面'}
            out = {'status': 200, 'body': self.latest, 'age': round(time.time() - self.at, 3)}
            if self.error:                  # 斷了、還在重連：照樣給最後那一幀（age 看得出多舊），附原因
                out['error'] = self.error
            return out

    def finish(self) -> None:
        self.done.set()
        self.join(timeout=10)


class Watch(threading.Thread):
    """跑的時候每 every 秒錄一次 paths 的路由（位置要的即時狀態，讀法檔的 places），一個時間點一行寫進 api/live.jsonl
    （at 是錄的時間，epoch 秒；鍵是 route_name）；有 frames 時同一行多一格即時畫面最新的一幀（鍵是它的路由名）。"""

    def __init__(self, run_dir: Path, paths: tuple, every: float = 1.0, frames: Frames | None = None):
        super().__init__(daemon=True)
        self.path, self.paths, self.every, self.count = Path(run_dir) / 'api' / 'live.jsonl', paths, every, 0
        self.frames = frames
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
                if self.frames is not None:
                    line[route_name(self.frames.path)] = self.frames.take()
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
        go, there, stop = take(r, '有車接下'), take(r, '到站'), str(r['values']['站'])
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
    """位置（規則 1～4）：跑的時候每秒錄的即時狀態，每一台寫一句（agent_core/retrieval/places.py），跟照流程卡走出來的段、拓樸、字典對 →
    meta.json 的 places（幾個時間點、判了幾個、每一段的例子、對不上的）。規則 1 從第一次收到劇本那一台的回報起才判（之前系統也不知道它在哪，
    記在 unseen）；之後每一秒都判，不見了算錯。
    eta：在路上每一秒說的「還要幾秒到」（places 的 eta）換成到站的時間，跟真的到站（流程卡走出來的）比 → 說了幾次、最早提前幾秒說的、差最多幾秒（說早了是負的）；
    超過 ETA_OFF 秒、在路上一次都沒說算對不上（〈再確認〉第五十九次）。"""
    words = json.loads(DICTIONARY.read_text(encoding='utf-8'))['topology']
    topo_file, live = run_dir / 'api' / 'before' / f'{route_name(cfg["topology"]["get"])}.json', run_dir / 'api' / 'live.jsonl'
    if not topo_file.exists() or not live.exists():
        return {'problems': ['沒有錄到拓樸或每秒的即時狀態（api/before、api/live.jsonl）']}
    topo = json.loads(topo_file.read_text(encoding='utf-8'))['body']
    ix, (where, moves, works) = place_index(topo, cfg), place_plan(meta)
    robot, word, package = meta['robot'], cfg['say']['package'], meta['package']
    owned, held = f'手上有{word} {package}', f'保留給{word} {package}'
    keys = (route_name(cfg['state']['get']), route_name(cfg['moving']['get']))
    judged, examples, problems, count, skipped, unseen, seen, due = Counter(), {}, [], 0, 0, 0, False, []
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
        eta = next((f['eta'] for f in facts if f['robot'] == robot), None)
        if eta:
            due.append((eta['to'], at, at - (state['body'].get(cfg['state']['age'] or '-') or 0) + eta['sec']))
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
    ways, told = [(t0, t1, node) for t0, t1, (kind, node) in where if kind == 'way'], []
    for t0, t1, node in ways:
        rows = [(t1 - at, when - t1) for to, at, when in due if to == node and at < t1 and at >= t0 - PLACE_SKIP[1]]
        told += rows
        if not rows:
            problems.append(f'往 {node} 的路上一次都沒說還要多久到')
    off = max((x for _, x in told), key=abs, default=None)
    if off is not None and abs(off) > ETA_OFF:
        problems.append(f'說的到站時間跟真的差 {off:+.1f} 秒（最多 {ETA_OFF:g} 秒）')
    problems = list(dict.fromkeys(problems))
    return {'snapshots': count, 'judged': sum(judged.values()), 'skipped': skipped, 'unseen': unseen, 'segments': segments,
            'eta': {'said': len(told), 'ahead': round(max((a for a, _ in told), default=0), 1), 'off': None if off is None else round(off, 1)},
            'problems': problems[:20] + ([f'另外還有 {len(problems) - 20} 個'] if len(problems) > 20 else [])}


# ---------- 追蹤（harness 的 agent_core/background/tracking.py、livestate.py；框架討論紀錄第 5 節〈st4t〉） ----------

TRACK_SEEN = 1.0      # 重播：一筆紀錄在事件的時間之後幾秒資料庫才看得到（事件紀錄每 1 秒寫一批，量過最慢 1.04 秒：設計筆記 2.227）
TRACK_LAG = 3.0       # 規則 2：實際跑時，事件的時間到進度裡第一次有這一步最慢幾秒
TRACK_RESTART = 2.0   # 規則 3：重播時第一站「到站」之後幾秒把追蹤丟掉、從存檔重新開
TRACK_POLL = 0.2      # 追蹤放進網頁（〈st4w〉規則 3）：網頁跟著跑時每幾秒問一次 /api/tracking/state
REMIND_AT = '2:到站'                      # 提醒（〈st4r〉規則 2）：網頁跟著跑時點的那一個時機（第 2 站「到站」；key 是追蹤列的「第幾輪:步驟」）
TALK_SAY = '第二站到了跟我說'               # 用一般的話設（〈說提醒〉規則 5，run --talk）：不打「/remind」，照平常說的話——主 session 交辦、領域 session 選 remind
TALK_ASKS = (('車在哪', '現在每台車都在什麼位置？'), ('工作包走到哪', 'S1 到哪了？'), ('工作包走到哪', 'S1 是哪一台車在做？'), ('工作包走到哪', 'S1 是誰送的？'), ('站能不能用', '{站}可以用了嗎？'),
             ('一直看著', '幫我盯著 S1，做完跟我說'), ('要改調度系統的', '把 S1 取消'))        # run --talk 設好提醒之後，真的網頁上再問這幾句：領域手冊的每一節一句（節的名稱開頭、那一句；{站} 是第 2 站）
TALK_LOOK = ('調度系統最近有什麼事件？', '現在每台車的電量剩多少？', '調度系統現在有哪裡不正常嗎？')   # 接著問幾句手冊沒有的（待辦 #136：考題當成系統沒有的，真的系統上會怎麼答；最後一句是健康檢查，2026-12-31）：只記下來給人讀，不判
REMIND_SAY = '第二站車一到就跟我說'        # 用說的設（〈st4r2〉規則 6，run --say）：打「/remind <這一句>」——程式對不出來（沒有按鈕上的字），AI 要挑 REMIND_AT
CANCEL_AFTER = 3.0                        # 規則 4：取消的那一次重播，切掉之後幾秒才取消（中間讀得到幾次：過了才點的那一個點得到）
CANCEL_DROP = ('1:到站', '2:做完')    # 規則 3、4：取消的那一次重播，點下去之後馬上取消這兩個（取消的不說）
CANCEL_LATE = '1:到站'                    # 規則 4：過了才點（點的時候已經到了：直接說幾點到）
WEB_COPY = ('agent_core', 'skills_system', 'prompts', 'web_app', 'vision', 'web_console.py', 'requirements.txt')   # 網頁跟著跑時複製的（存檔寫在複製的那一份；requirements.txt 給〈這台主機〉查套件）
TALK_WAIT = 400.0                         # 真的網頁上問的那幾句最多等多久（手冊沒有的一句可能要半分鐘以上）
WAIT_RE = re.compile(r'（(?:已等 |剛開始等|等了)[^）]*）')        # 已等幾秒那一段（2026-12-22 以前錄的寫「等了」）
SPAN_RE = r'(?:\d+ 小時(?: \d+ 分)?|\d+ 分(?: \d+ 秒)?|\d+ 秒)'


class Recorded:
    """錄下來的一次當成事件資料庫（重播用，跟 walker.Events 一樣的讀法）：每一筆在「到它為止最晚的事件時間＋TRACK_SEEN」之後才看得到
    （照編號不跳號：前面的還沒看得到，後面的也不給）；clock() 是重播的時鐘。rebuild（〈st4d〉規則 3）：資料庫在這個時間（那一次讀完）連資料
    重建——那時看得到的之後都不見了，之後才看得到的照原本的順序從 1 重新編號（renumbered 是重新編號的第一筆看得到的時間）。"""

    def __init__(self, rows: list[dict], clock, rebuild: float | None = None):
        self.rows, self.clock, self.vis, seen = sorted(rows, key=lambda r: r['id']), clock, [], float('-inf')
        for r in self.rows:
            seen = max(seen, datetime.fromisoformat(r['ts']).timestamp() + TRACK_SEEN)
            self.vis.append(seen)
        new = {k: n for n, k in enumerate((k for k, v in enumerate(self.vis) if rebuild is not None and v > rebuild), 1)}
        self.until = [rebuild if rebuild is not None and k not in new else float('inf') for k in range(len(self.rows))]
        self.rows = [dict(r, id=new[k]) if k in new else r for k, r in enumerate(self.rows)]
        self.renumbered = self.vis[min(new)] if new else None

    def visible(self) -> list[dict]:
        now = self.clock()
        return [r for r, v, u in zip(self.rows, self.vis, self.until) if v <= now <= u]

    def first(self, pairs: list) -> int | None:
        ids = [r['id'] for r in self.visible() if any(str((r.get('fields') or {}).get(f)) == str(v) for f, v in pairs)]
        return min(ids) if ids else None

    def after(self, last: int) -> tuple[list[dict], int]:
        got = [r for r in self.visible() if r['id'] > last]
        return got, (got[-1]['id'] if got else last)

    def recent(self, wanted: list[str]) -> list[dict]:
        return [r for r in reversed(self.visible()) if r['code'] in wanted]

    def upto(self, ident: int) -> dict | None:
        got = [r for r in self.visible() if r['id'] <= ident]
        return {'id': got[-1]['id'], 'ts': got[-1]['ts']} if got else None


class Seen(walker.Source):
    """harness 讀事件資料庫的讀法（網頁用的那一份：要用的時候才連、讀不到就斷開，下一次重連），再記下每一筆第一次讀到的時間
    （規則 2：meta 記資料庫看得到到程式拿到）。"""

    def __init__(self, cfg: dict, seen: dict):
        super().__init__(cfg)
        self.seen = seen

    def after(self, last: int) -> tuple[list[dict], int]:
        rows, last = super().after(last)
        at = time.time()
        for r in rows:
            self.seen.setdefault(r['id'], at)
        return rows, last


def track_board(root: Path, source, get, clock) -> tracking.Board:
    """一組追蹤：照讀法檔的 track 一節（流程卡〈FLOW〉、事件字典；網頁的追蹤用同一份：walker.setup）。"""
    parts, problems = walker.setup(str(SKILLS), str(SERVICE))
    if parts is None or parts['flow']['name'] != FLOW:
        fail(f'讀法檔 {SERVICE} 的 track 一節沒有、寫錯了或不是〈{FLOW}〉：{"；".join(problems) or "看 track 一節"}')
    return tracking.make(parts, str(root), source, get, clock)


def begin(board: tracking.Board, name: str, clock) -> float | None:
    """用名字試著開始（技能 track 的參數）→ 開始的時間（說的那一刻；開始時讀網頁在它之後，規則 7），還沒對到是 None。"""
    at = clock()
    return at if (board.start(name) or {}).get('started') else None


def web_body(path: str):
    """網頁的一個路由 → 回應本體（讀不到、不是 200 是 None）。"""
    try:
        status, payload, _ = http('GET', path)
    except OSError:
        return None
    return payload if status == 200 else None


class Track(threading.Thread):
    """追蹤跟著跑（規則 2、7）：每 every 秒一次——還沒開始時用名字試著開始（對到之前只讀事件資料庫），開始之後 tick，列出來的提醒的
    時機一列出來就點（〈st4r〉），走完了就停。seen 是每一筆第一次讀到的時間；started、finished 是開始追與走完的時間；reminded 是點過的時機；
    missed 是讀不到的那幾次 [時間, 原因]（跟網頁一樣下一次重連；〈st4d〉規則 4 的資料庫重建時才會有）。"""

    def __init__(self, cfg: dict, root: Path, name: str, every: float = 1.0):
        super().__init__(daemon=True)
        self.cfg, self.root, self.name, self.every = cfg, root, name, every
        self.seen, self.started, self.finished, self.error, self.board, self.reminded, self.missed = {}, None, None, '', None, [], []
        self.done = threading.Event()

    def run(self) -> None:
        source = Seen(self.cfg, self.seen)
        try:
            self.board = track_board(self.root, source, web_body, time.time)
            while not self.done.wait(self.every):
                try:
                    if self.started is None:
                        self.started = begin(self.board, self.name, time.time)
                    elif self.board.trackers:
                        self.board.tick()
                except Exception as e:                  # noqa: BLE001  讀不到：記下來，下一次重連（Seen 已經斷開）
                    self.missed.append([round(time.time(), 3), f'{type(e).__name__}: {e}'.strip()[:200]])
                    continue
                if self.board.trackers:
                    click_new(self.board, self.reminded)          # 提醒（〈st4r〉規則 1）：列出來就點
                if self.started is not None and not self.board.trackers:
                    self.finished = time.time()
                    return
        except Exception as e:                          # 開不起來就停；比的時候寫出來
            self.error = f'{type(e).__name__}: {e}'
        finally:
            source.close()

    def finish(self) -> None:
        self.done.set()
        self.join(timeout=60)


def shown(board: tracking.Board) -> list[tuple[str, str]]:
    """網頁會列的提醒的時機（Board.view 的 options）→ [(追蹤的編號, key)]（view 的 keep 給一天：走完的不拿掉）。"""
    return [(v['id'], o['key']) for v in board.view(86400) for o in v['options'] or []]


def click_new(board: tracking.Board, clicked: list[str]) -> None:
    """提醒（〈st4r〉規則 1）：列出來、還沒點過的時機全部點下去（點過的記在 clicked；讀到計畫之前列不出來，讀到了才點）。"""
    for tid, key in shown(board):
        if key not in clicked:
            clicked.append(key)
            board.remind(tid, key)


def answer_key(want: str | None):
    """假的 AI（〈st4r2〉規則 5「假的模型照答案挑」；remind_ask.py 的 --fake）：程式列的那幾行裡剛好是 want 的那一行（沒有、None 就說沒有）
    → hear.pick 的結果的樣子。"""
    def pick(_said: str, lines: list[str], _unused: list[float]) -> dict:
        k = lines.index(want) if want in lines else None
        return {'pick': k, 'none': k is None, 'reason': '（假的）照答案挑', 'model': '照答案', 'ms': 0, 'error': None,
                'system': '', 'user': '', 'raw': ''}
    return pick


def say_new(service: web_track.Service, clicked: list[str], spoken: dict) -> None:
    """用說的設提醒（〈st4r2〉規則 5）：列出來、還沒說過的時機每一個說一句、按「對」，跟網頁同一條路（Service.ask → Service.remind 帶那一筆的
    編號）——第 1、3…個照按鈕的字說（程式對到一個，不叫 AI），第 2、4…個只說那一站的名字（「<站名>的時候叫我」：到站、做完兩個都對得上，假的 AI 照答案挑）。
    說過的記在 clicked（跟點按鈕的一樣）與 spoken {key: {said, by, pick}}；挑到的不是那一個就不按。"""
    for o in service.occasions():
        if o['key'] in clicked or o['ts'] or o['waiting']:
            continue
        clicked.append(o['key'])
        said = o['text'] if len(spoken) % 2 == 0 else f'{o["words"][-1]}的時候叫我'
        card = service.ask(said, answer_key(f'「{o["name"]}」{o["text"]}'), lambda _note: None)
        got = (card.get('pick') or {}).get('key')
        spoken[o['key']] = {'said': said, 'by': card.get('by'), 'pick': got}
        if got == o['key']:
            service.remind(card['pick']['id'], got, card['ask'])


def cancelled(rows: list[dict], meta: dict, cut: float) -> list[dict]:
    """規則 4：錄到的紀錄改成這一包被取消（改紀錄，不動調度系統）——cut 之後的不要，cut＋CANCEL_AFTER 秒加一筆卡上說「取消」的那一種、帶著這一包。"""
    code = next(c for c, say in card()[0]['ends'].items() if say == '取消')
    kept = [r for r in rows if epoch(r['ts']) <= cut]
    when = datetime.fromtimestamp(cut + CANCEL_AFTER, datetime.fromisoformat(kept[-1]['ts']).tzinfo)
    return kept + [{'id': max(r['id'] for r in rows) + 1, 'ts': when.isoformat(), 'level': 'info', 'code': code,
                    'fields': {'package': meta['package'], 'reason': 'replay_cancel'}}]


def replay(run_dir: Path, meta: dict, root: Path, cut: float | None = None, cancel: float | None = None, rebuild: float | None = None,
           spoken: bool = False, each=None) -> dict:
    """照紀錄的時間重播（規則 1、3、4、7）：每一秒（api/live.jsonl 的時間點）照那時資料庫看得到的紀錄（Recorded）與那一秒錄的網頁，
    還沒開始時用名字開始、開始之後 tick，列出來的提醒的時機一列出來就點（〈st4r〉規則 1）；cut：過了這個時間把追蹤整個丟掉、
    只從存檔重新開（resume，像 harness 重新啟動）；cancel：紀錄改成這一包在那一刻之後被取消（cancelled；〈st4r〉規則 3、4：CANCEL_DROP
    點下去之後馬上取消，CANCEL_LATE 過了才點）；rebuild：資料庫在這個時間連資料重建（Recorded；〈st4d〉規則 3），跟 cut 一起給的是重建的時候
    harness 沒在跑、cut 才重新開；spoken：時機不用點的，用說的設（say_new；〈st4r2〉規則 5，每一句存在 root 旁邊的 <root>_asks/）；
    each(board, source, get, 時間)：每一秒追蹤做完之後叫一次（問現況的核對：status_report）。
    進度與通知寫在 root（先清掉）→ {started、finished（時間）, reads、read_first、read_last（讀網頁）,
    walked（走完的那一個照卡走的）, restarted（從存檔重新開的編號）, snapshots {時間: 那一秒錄的}, seen（送出那一筆看得到的時間）,
    reminded（點過、說過的時機）, late（過了才點的：{at, answer}）, renumbered（重建之後第一筆看得到的時間）, spoken（說的每一句：{key: {said, by, pick}}）}。"""
    cfg = place_cfg()
    rows = [json.loads(x) for x in (run_dir / 'events.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    rows = cancelled(rows, meta, cancel) if cancel is not None else rows
    lines = [json.loads(x) for x in (run_dir / 'api' / 'live.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    topo = json.loads((run_dir / 'api' / 'before' / f'{route_name(cfg["topology"]["get"])}.json').read_text(encoding='utf-8'))['body']
    asks = root.with_name(root.name + '_asks')
    for folder in (root, asks):
        shutil.rmtree(folder, ignore_errors=True)
    tick = {'at': lines[0]['at'], 'line': lines[0]}

    def clock() -> float:
        return tick['at']

    def get(path: str):
        if path == cfg['topology']['get']:
            return topo
        got = tick['line'].get(route_name(path)) or {}
        return got.get('body') if got.get('status') == 200 else None
    source = Recorded(rows, clock, rebuild)
    flow, _ = card()
    label = next((v for r, v in zip(source.rows, source.vis) if r['code'] in {c for c, _, _ in flow['label']}
                  and (r.get('fields') or {}).get('package') == meta['package']), None)
    boards, started, finished, restarted, clicked, late, said = [track_board(root, source, get, clock)], None, None, [], [], {}, {}
    for line in lines:
        tick.update(at=line['at'], line=line)
        if cut is not None and started is not None and finished is None and line['at'] > cut and not restarted:
            boards.append(track_board(root, source, get, clock))
            restarted = boards[-1].resume()
        elif cut is not None and rebuild is not None and not restarted and rebuild < line['at']:
            continue                                     # 重建的時候 harness 沒在跑（〈st4d〉規則 3），cut 才重新開
        board = boards[-1]
        if started is None:
            started = begin(board, meta['document']['task'], clock)
        elif board.trackers:
            board.tick()
        if board.trackers and spoken:
            say_new(web_track.Service([web_track.Group(board, 24, FLOW)], str(asks)), clicked, said)
        elif board.trackers:
            click_new(board, clicked)
            for key in CANCEL_DROP if cancel is not None else ():
                board.unremind(board.trackers[0].id, key)
            if cancel is not None and not late and key_reached(board, CANCEL_LATE, clicked):
                late = {'at': clock(), 'answer': board.remind(board.trackers[0].id, CANCEL_LATE)}
        if started is not None and finished is None and not board.trackers:
            finished = line['at']
        if each is not None:
            each(board, source, get, clock())
    done = [t for b in boards for t in b.finished]
    return {'started': started, 'finished': finished, 'reads': sum(b.reads for b in boards),
            'read_first': min((b.read_first for b in boards if b.read_first), default=None),
            'read_last': max((b.read_last for b in boards if b.read_last), default=None),
            'walked': done[-1].walked if done else None, 'restarted': restarted, 'seen': label,
            'snapshots': {x['at']: x for x in lines}, 'reminded': clicked, 'late': late, 'renumbered': source.renumbered, 'spoken': said}


def key_reached(board: tracking.Board, key: str, clicked: list[str]) -> bool:
    """點過（列出來過）、現在不列了（取消了又沒在等，不列＝到了）。"""
    return key in clicked and key not in {k for _, k in shown(board)}


def span_text(sec: float) -> str:
    """評測這邊自己寫的秒數說法（跟 tracking 的寫法核對）：「36 秒」「1 分 27 秒」「2 小時 5 分」（四捨五入：0.5 進位）。"""
    s = int(max(sec, 0) + 0.5)
    if s < 60:
        return f'{s} 秒'
    if s < 3600:
        return f'{s // 60} 分' + (f' {s % 60} 秒' if s % 60 else '')
    return f'{s // 3600} 小時' + (f' {s % 3600 // 60} 分' if s % 3600 // 60 else '')


def epoch(ts: str) -> float:
    return datetime.fromisoformat(ts).timestamp()


def occurrences(walked: dict) -> set:
    """照卡走出來的每一步的每一次 {(一輪的 key 或 None, 步驟, 時間點)}：時間換成時間點，同一刻寫法不同也算同一個
    （harness 從資料庫讀到的寫「.249600」、整份匯出的寫「.2496」）。"""
    return ({(None, s, datetime.fromisoformat(t)) for s, ts in (walked.get('steps') or {}).items() for t in ts}
            | {(r['key'], s, datetime.fromisoformat(t)) for r in walked.get('rounds') or [] for s, ts in r['steps'].items() for t in ts})


def occurrence_text(o: tuple) -> str:
    key, step, at = o
    return f'{step}（{key or "不重複的步驟"}，{at.isoformat()}）'


def place_back(part: str, robots: list[str], ix: dict) -> list[str]:
    """位置那一段讀回來（規則 4）：每一台是資源監控列的、點在拓樸上且名字一樣、路段在拓樸上。"""
    out = []
    for piece in part.split('；'):
        robot = re.match(r'(\S+?)(?:（離線）)?[ ：的]', piece + ' ')
        if not robot or robot.group(1) not in robots:
            out.append(f'位置那一段的車不是資源監控列的：{piece[:30]}')
    for pid, name in POINT_RE.findall(part):
        if pid not in ix['points']:
            out.append(f'{pid} 號點不在拓樸上')
        elif name != ix['points'][pid][0]:
            out.append(f'{pid} 號點的名字寫「{name}」，拓樸是「{ix["points"][pid][0]}」')
    out += [f'{a}、{b} 之間拓樸上沒有路段' for a, b in WAY_RE.findall(part) + BETWEEN_RE.findall(part) if frozenset((a, b)) not in ix['edges']]
    return out


def track_back(text: str, at: float, meta: dict, ix: dict, robots: list[str], notice: bool = False) -> list[str]:
    """一則進度或通知讀回來核對（規則 4，評測這邊自己讀，不經過 tracking）：名字是送出那一筆的、共幾站（有寫的話）是送的站數、「做完幾站」等於「走過的」裡收成一格的站數、
    第 k 站是送的第 k 站且是拓樸上的點、名字一樣；步驟名是卡上的；每一站花多久、送出後多久、幾點照紀錄的時間算得出來；「已等幾秒」對得上那一則的時間；位置那一段。"""
    flow = meta['flow']
    card_flow, _ = card()
    says, ends = [st['say'] for st in card_flow['steps']], set(card_flow['ends'].values())
    task, stops, word = meta['document']['task'], [str(s) for s in meta['stops']], card_flow['round']
    front, _, walked = text.partition(walker.PAST)                     # 還沒做完的：先說現在（位置接在後面），走過的在最後；走完的只有一段
    body, _, part = front.partition('｜')
    out = [] if body.startswith(f'「{task}」') else [f'名字不是送出那一筆的「{task}」：{text[:40]}']
    rounds = flow['rounds']
    spans = [span_text(epoch(r['since']) - min(epoch(t) for ts in r['steps'].values() for t in ts)) for r in rounds]
    for k, pid, name in re.findall(rf'第 (\d+) {word} (\S+?) 號點「([^」]*)」', body + ' ' + walked):
        k = int(k)
        if k > len(stops) or pid != stops[k - 1]:
            out.append(f'第 {k} {word}寫 {pid}，送的是 {stops}')
        if pid not in ix['points'] or ix['points'][pid][0] != name:
            out.append(f'第 {k} {word}的 {pid} 號點「{name}」跟拓樸對不上')
    if notice:
        head = re.match(rf'「[^」]*」(\S+) [✓✗⚠] (\d\d:\d\d:\d\d)', body)
        if not head:
            out.append(f'通知的開頭看不懂：{text[:40]}')
        elif head.group(1) == says[-1]:
            done = flow['steps'][says[-1]][-1]
            first, said = min(((t.timestamp(), s) for _, s, t in occurrences(flow)), key=lambda x: x[0])   # 從到過的最早那一步算（自己開的工作包沒有送出）
            want = (f'{datetime.fromisoformat(done).astimezone().strftime("%H:%M:%S")}，{said}後 {span_text(epoch(done) - first)}'
                    f'（{"、".join(f"第 {k} {word} {s}" for k, s in enumerate(spans, 1))}）')
            out += [] if want in body else [f'完成的通知要有「{want}」：{body}']
    else:
        head = re.match(rf'「{re.escape(task)}」(?:（(\d+) {word}(?:，做完 (\d+) {word})?）)?：', body)
        past = walked or (body.split('：', 1)[1] if '：' in body else '')
        spent = re.findall(rf'第 (\d+) {word} \S+ 號點「[^」]*」 ✓ 花了 ({SPAN_RE})', past)
        if not head:
            out.append(f'開頭要寫「{task}」：{body[:40]}')
        elif head.group(1) and int(head.group(1)) != len(stops):
            out.append(f'寫了 {head.group(1)} {word}，送的是 {len(stops)} {word}：{body[:40]}')
        if head and head.group(2) and int(head.group(2)) != len(spent):
            out.append(f'寫做完 {head.group(2)} {word}，走過的列了 {len(spent)} {word}')
        for k, said in spent:
            if int(k) > len(spans) or said != spans[int(k) - 1]:
                out.append(f'第 {k} {word}寫花了 {said}，照紀錄是 {spans[int(k) - 1] if int(k) <= len(spans) else "（沒有這一站）"}')
        for step in re.findall(r'(?:^|：| → )([^ →：…]+) ✓', past):
            if step not in says:
                out.append(f'步驟「{step}」不是卡上的')
        for step in re.findall(rf'{walker.NOT_YET}([^（→]*)（', body):
            if step not in says:
                out.append(f'等的步驟「{step}」不是卡上的')
        out += [f'結束寫「{x}」，卡上沒有' for x in re.findall(r' → (\S+) ✗', body) if x not in ends]
    return out + place_back(part, robots, ix) if part else out


def occasion_keys(meta: dict) -> set:
    """提醒的時機（〈st4r〉規則 1；評測這邊自己照卡與送的站數算）：卡寫的那幾步，打 ✓ 的每一站一個 → {「第幾站:步驟」}（不重複的步驟是 0）。"""
    flow = card()[0]
    rep = {st['say'] for st in flow['steps'] if st['repeat']}
    return {f'{k}:{s}' for s in flow['remind'] for k in (range(1, len(meta['stops']) + 1) if s in rep else [0])}


def first_time(flow: dict, k: int, step: str) -> str | None:
    """整份紀錄照卡走的：第 k 站（0 是不重複的步驟）那一步第一次的時間（沒有是 None）。"""
    steps = flow['steps'] if k == 0 else (flow['rounds'][k - 1]['steps'] if k <= len(flow['rounds']) else {})
    return (steps.get(step) or [None])[0]


def key_time(meta: dict, key: str) -> float | None:
    """一個時機（「第幾站:步驟」）在整份紀錄照卡走的裡第一次的時間點（沒有是 None）。"""
    k, step = key.split(':', 1)
    ts = first_time(meta['flow'], int(k), step)
    return epoch(ts) if ts else None


def round_said(meta: dict, ix: dict, k: int) -> str:
    """評測這邊自己寫的第 k 站：「第 k 站 <點> 號點「<名字>」」（站照送的第 k 站、名字照拓樸）。"""
    pid = str(meta['stops'][k - 1]) if 0 < k <= len(meta['stops']) else '?'
    name = (ix['points'].get(pid) or ('',))[0]
    return f'第 {k} {card()[0]["round"]} {pid} 號點' + (f'「{name}」' if name else '')


def occasion_said(meta: dict, ix: dict, k: int, step: str) -> str:
    """評測這邊自己寫的一個時機：「第 k 站 <點> 號點「<名字>」<步驟>」（不重複的步驟就是步驟）。"""
    title = round_said(meta, ix, k) if k else ''
    return title + ('' if not title or title.endswith('」') else ' ') + step


def clock_of(ts: str) -> str:
    return datetime.fromisoformat(ts).astimezone().strftime('%H:%M:%S')


def seen_in(progress: list[dict], k: int, step: str) -> float | None:
    """進度裡第一次有第 k 站（0 是不重複的步驟）那一步的那一則的時間。"""
    for p in progress:
        rounds = p['view'].get('rounds') or []
        if (k == 0 and step in (p['view'].get('steps') or {})) or (0 < k <= len(rounds) and step in rounds[k - 1]['steps']):
            return p['at']
    return None


def against_reminders(saved: dict, progress: list[dict], notes: list[dict], meta: dict, ix: dict, stop: dict | None = None) -> list[str]:
    """提醒（〈st4r〉規則 1～4；評測這邊自己照送的站、拓樸與整份紀錄照卡走的寫）：存檔裡設的每一個——說了的剛好一則「提醒 <key>」，
    字是「名字」<時機> ✓ <那一步第一次的時間>｜位置，在進度第一次有那一步的那一次讀說（點的時候進度裡已經有了：點的那一刻說、多一句
    「（點的時候已經到了）」）；沒等到的剛好一則「沒等到 <key>」，跟結束的通知同一次讀（stop：{say, k, step} 結束的說法與停在哪，寫的話照它核對）；
    取消的、收掉的、還在等的不說，走完了不能還在等。"""
    task, out = meta['document']['task'], []
    ended = next((n for n in notes if n['kind'] in (walker.DONE, walker.ENDED)), None)
    for r in saved.get('reminders') or []:
        k, step = int(r['key'].split(':', 1)[0]), r['key'].split(':', 1)[1]
        said = [n for n in notes if n['id'] == f'{tracking.REMIND} {r["key"]}']
        lost = [n for n in notes if n['id'] == f'{tracking.MISSED} {r["key"]}']
        if r['status'] not in (tracking.SAID, tracking.LOST):
            out += [f'提醒 {r["key"]} 是 {r["status"]}，卻說了'] if said or lost else []
            out += [f'提醒 {r["key"]} 走完了還在等'] if r['status'] == tracking.WAIT and ended else []
            continue
        got = said if r['status'] == tracking.SAID else lost
        if len(got) != 1 or (said and lost):
            out.append(f'提醒 {r["key"]} 要剛好說一次：到了 {len(said)} 則、沒等到 {len(lost)} 則')
            continue
        n, what = got[0], occasion_said(meta, ix, k, step)
        body, _, part = n['text'].partition('｜')
        out += [f'提醒 {r["key"]}：{x}' for x in (place_back(part, [meta['robot']], ix) if part else [])]
        if r['status'] == tracking.SAID:
            ts, at = first_time(meta['flow'], k, step), seen_in(progress, k, step)
            if ts is None or at is None:
                out.append(f'提醒 {r["key"]} 說到了，整份紀錄或進度裡沒有這一步')
                continue
            early = at <= r['set']
            want = f'「{task}」{what} ✓ {clock_of(ts)}' + ('（點的時候已經到了）' if early else '')
            out += [] if body == want else [f'提醒 {r["key"]} 要寫「{want}」，寫的是「{body}」']
            out += [] if n['at'] == (r['set'] if early else at) else [
                f'提醒 {r["key"]} 在 {n["at"]:.1f} 說，要在{"點的那一刻" if early else "進度第一次有它的那一次讀"}（{r["set"] if early else at:.1f}）']
        else:
            head = f'「{task}」{what}沒等到：'
            out += [] if body.startswith(head) else [f'提醒 {r["key"]} 沒等到要寫「{head}…」，寫的是「{body}」']
            out += [] if ended and n['at'] == ended['at'] else [f'提醒 {r["key"]} 的沒等到要跟結束的通知同一次讀']
            if stop and ended:
                where = f'{round_said(meta, ix, stop["k"])}的' if stop['k'] else ''
                want = f'{head}{stop["say"]} ✗ {clock_of(ended["ts"])}，停在{where}「{stop["step"]}」'
                out += [] if body == want else [f'提醒 {r["key"]} 要寫「{want}」，寫的是「{body}」']
    return out


def track_files(root: Path) -> tuple:
    """追蹤的存檔（root 底下要剛好一個）→ (問題, 資料夾, track.json, [進度], [通知])；不是剛好一個時問題有字、其他是空的。"""
    folders = [d for d in root.iterdir() if d.is_dir()] if root.is_dir() else []
    if len(folders) != 1:
        return f'追蹤的存檔要剛好一個，有 {len(folders)} 個（{root}）', None, {}, [], []
    f = folders[0]
    progress, notes = ([json.loads(x) for x in (f / name).read_text(encoding='utf-8').splitlines() if x.strip()]
                       if (f / name).exists() else [] for name in ('progress.jsonl', 'notices.jsonl'))
    return '', f, json.loads((f / 'track.json').read_text(encoding='utf-8')), progress, notes


def late(at: float, ts: float, since: float | None) -> float:
    """事件的時間（ts）到 at 幾秒；since 之前的事件從 since 算（〈st4d〉規則 4：資料庫重建、唯讀帳號建好之前讀不到）。"""
    return round(at - max(ts, since if since is not None else float('-inf')), 2)


def against_tracking(run_dir: Path, root: Path, meta: dict, run: dict, live: bool, since: float | None = None, resets: int = 0) -> dict:
    """追蹤的結果（規則 1～4、7）：root 底下的進度與通知、跑的時候的時間（run：replay 或 Track 給的）跟整份紀錄照卡走的（meta 的 flow）比
    → {started, lags（每一步：事件的時間到進度裡第一次有它的秒數）, notices, progress（幾則）, reads, reminders（設的提醒 {key: 狀態}）,
    remind_lags（說了的：事件的時間到說的秒數）, problems}。live：實際跑的（規則 2 要達到）。提醒的通知另外核對（against_reminders）。
    〈st4d〉：「資料庫重建」要剛好說 resets 次（沒有重建的是 0：重建以外不能說）；since 見 late。"""
    flow, problems = meta['flow'], []
    problem, folder, saved, progress, notes = track_files(root)
    if problem:
        return {'problems': [problem]}
    problems += [] if saved['status'] == 'done' else [f'追蹤沒有走完：{saved["status"]}']
    if run.get('walked') is not None and walk_view(run['walked']) != walk_view(flow):
        problems.append('追蹤照卡走的跟整份紀錄照卡走的不一樣')
    want = {f'出事 {t["ts"]} {t["code"]}' for t in flow['trouble']} | ({'完成'} if (flow.get('ended') or {}).get('say') == '完成' else {'結束'})
    own = [n for n in notes if n['kind'] not in (tracking.REMIND, tracking.MISSED, walker.RESET)]    # 提醒另外核對、資料庫重建另外比（against_rebuild）
    told = sum(n['kind'] == walker.RESET for n in notes)
    problems += [] if told == resets else [f'「{walker.RESET}」要說 {resets} 次，說了 {told} 次']
    ids = [n['id'] for n in own]
    problems += [] if sorted(ids) == sorted(want) else [f'通知要剛好是 {sorted(want)}，是 {ids}']
    end = max((n['at'] for n in own if n['kind'] in ('完成', '結束')), default=None)
    problems += [f'走完之後還有進度（{p["at"]:.1f}）' for p in progress if end is not None and p['at'] > end]
    occ, seen, lags, prev = occurrences(flow), {}, {}, set()
    for p in progress:
        now = occurrences(p['view'])
        if not prev <= now:
            problems.append(f'{p["at"]:.1f} 到過的步驟變少了：{"、".join(sorted(map(occurrence_text, prev - now))[:3])}')
        for o in now - prev:
            seen.setdefault(o, p['at'])
        prev = now
    problems += [f'進度裡沒有出現過：{x}' for x in sorted(map(occurrence_text, occ - set(seen)))]
    problems += [f'進度裡多了紀錄沒有的：{x}' for x in sorted(map(occurrence_text, prev - occ))]
    for (key, step, ts), at in seen.items():
        if (key, step, ts) in occ:
            lags.setdefault(step, []).append(late(at, ts.timestamp(), since))
    if live:
        problems += [f'「{s}」從事件到進度 {max(v):.2f} 秒，超過 {TRACK_LAG} 秒' for s, v in lags.items() if max(v) > TRACK_LAG]
        done = next((n for n in notes if n['kind'] == '完成'), None)
        if done and late(done['at'], epoch(done['ts']), since) > TRACK_LAG:
            problems.append(f'完成的通知晚了 {late(done["at"], epoch(done["ts"]), since):.2f} 秒')
    cfg = place_cfg()
    topo_file = run_dir / 'api' / 'before' / f'{route_name(cfg["topology"]["get"])}.json'
    ix = place_index(json.loads(topo_file.read_text(encoding='utf-8'))['body'], cfg)
    words = json.loads(DICTIONARY.read_text(encoding='utf-8'))['topology']
    word = card()[0]['round']
    for p in progress:
        problems += [f'{p["at"]:.1f} {x}' for x in track_back(p['line'], p['at'], meta, ix, [meta['robot']])]
        if p['view'].get('plan') and not re.match(rf'「[^」]*」（\d+ {word}(?:，做完 \d+ {word})?）：', p['line']):
            problems.append(f'{p["at"]:.1f} 已經讀到計畫，開頭沒寫共幾{word}：{p["line"][:40]}')
        body, _, part = p['line'].split(walker.PAST)[0].partition('｜')
        if part != '；'.join(p['place'].values()):
            problems.append(f'{p["at"]:.1f} 位置那一段跟存的記憶不一樣：{part}')
        waited = re.search(r'（已等 (\d+) 秒）', body)
        last = max((t.timestamp() for _, _, t in occurrences(p['view'])), default=None)
        if waited and last is not None and abs(int(waited.group(1)) - (p['at'] - last)) > 1:
            problems.append(f'{p["at"]:.1f} 寫已等 {waited.group(1)} 秒，照紀錄是 {p["at"] - last:.1f} 秒')
        snap = (run.get('snapshots') or {}).get(p['at'])
        if snap is not None:                             # 重播：跟那一秒餵進去的網頁寫出來的一樣
            facts = {f['robot']: f for f in places.describe(cfg, words, json.loads(topo_file.read_text(encoding='utf-8'))['body'],
                                                             snap['resources']['body'], snap['schedule']['body'])[0]}
            for robot, said in p['place'].items():
                f = facts.get(robot)
                if f is None or said != f'{robot}{"（離線）" if f["offline"] else ""} {f["place"]}':
                    problems.append(f'{p["at"]:.1f} {robot} 的位置跟那一秒的網頁不一樣：{said}')
    for n in own:
        problems += [f'{n["at"]:.1f} 通知：{x}' for x in track_back(n['text'], n['at'], meta, ix, [meta['robot']], notice=True)]
    problems += against_reminders(saved, progress, notes, meta, ix)
    reminds = {n['key']: late(n['at'], epoch(n['ts']), since) for n in notes if n['kind'] == tracking.REMIND and '（點的時候已經到了）' not in n['text']}
    if live:
        problems += [f'提醒 {k} 從事件到說了 {v:.2f} 秒，超過 {TRACK_LAG} 秒' for k, v in reminds.items() if v > TRACK_LAG]
    if run.get('started') is None or (run.get('read_first') is not None and run['read_first'] < run['started']):
        problems.append(f'讀網頁要在開始追之後（開始 {run.get("started")}、第一次讀 {run.get("read_first")}）')
    if run.get('read_last') is not None and run.get('finished') is not None and run['read_last'] > run['finished']:
        problems.append(f'走完之後還在讀網頁（走完 {run["finished"]}、最後一次讀 {run["read_last"]}）')
    problems = list(dict.fromkeys(problems))
    return {'folder': folder.name, 'started': run.get('started'), 'finished': run.get('finished'), 'progress': len(progress),
            'notices': [n['text'] for n in notes], 'lags': {s: [min(v), max(v), len(v)] for s, v in lags.items()},
            'reads': run.get('reads'), 'read_first': run.get('read_first'), 'read_last': run.get('read_last'),
            'last': progress[-1]['line'] if progress else '',
            'reminders': {r['key']: r['status'] for r in saved.get('reminders') or []}, 'remind_lags': reminds,
            'problems': problems[:20] + ([f'另外還有 {len(problems) - 20} 個'] if len(problems) > 20 else [])}


def cancel_cut(meta: dict) -> float:
    """規則 4 的紀錄從哪裡切：第一站「到站」與「做完」的中間（錄到的 S1 兩者隔 2.4～3.2 秒）。"""
    first = meta['flow']['rounds'][0]['steps']
    return (epoch(first['到站'][0]) + epoch(first['做完'][0])) / 2


def against_cancel(run_dir: Path, root: Path, meta: dict, run: dict, cut: float) -> dict:
    """取消的那一次重播（〈st4r〉規則 3、4；紀錄照 cancelled 改的）：結束（取消）說一次；點過、沒取消、到 cut 還沒到的各說一次「沒等到」——
    跟結束同一次讀、寫停在 cut 之前最後到的那一步；點下去馬上取消的（CANCEL_DROP）不說；過了才點的（CANCEL_LATE）點的那一刻直接說幾點到
    → {folder, cut, notices, late, reminders, problems}。"""
    problem, folder, saved, progress, notes = track_files(root)
    if problem:
        return {'problems': [problem]}
    keys = occasion_keys(meta)
    reached = {key for key in keys if (key_time(meta, key) or float('inf')) <= cut}
    want = {walker.ENDED, f'{tracking.REMIND} {CANCEL_LATE}'} | {f'{tracking.MISSED} {key}' for key in keys - set(CANCEL_DROP) - reached}
    ids = [n['id'] for n in notes]
    problems = [] if sorted(ids) == sorted(want) else [f'通知要剛好是 {sorted(want)}，是 {ids}']
    problems += [] if saved['status'] == 'ended' else [f'追蹤要是結束（取消），是 {saved["status"]}']
    problems += [] if set(run['reminded']) == keys else [f'點過的時機要是 {sorted(keys)}，是 {run["reminded"]}']
    problems += [] if 'said' in ((run.get('late') or {}).get('answer') or {}) else [f'過了才點的 {CANCEL_LATE} 要直接說到了：{run.get("late")}']
    last = max(((k, st, t) for k, r in enumerate(meta['flow']['rounds'], 1) for st, ts in r['steps'].items() for t in ts if epoch(t) <= cut),
               key=lambda x: epoch(x[2]), default=None)
    cfg = place_cfg()
    ix = place_index(json.loads((run_dir / 'api' / 'before' / f'{route_name(cfg["topology"]["get"])}.json').read_text(encoding='utf-8'))['body'], cfg)
    problems += [f'{n["at"]:.1f} 通知：{x}' for n in notes if n['kind'] == walker.ENDED
                 for x in track_back(n['text'], n['at'], meta, ix, [meta['robot']], notice=True)]
    problems += against_reminders(saved, progress, notes, meta, ix, {'say': '取消', 'k': last[0], 'step': last[1]} if last else None)
    return {'folder': folder.name, 'cut': cut, 'notices': [n['text'] for n in notes], 'late': run.get('late'),
            'reminders': {r['key']: r['status'] for r in saved.get('reminders') or []}, 'problems': problems}


def against_spoken(plain: Path, root: Path, run: dict) -> dict:
    """用說的設的那一次重播（〈st4r2〉規則 5；replay 的 spoken）跟點按鈕的同一種重播（plain：同一個 cut）比：每一個時機都說了一句、挑到的
    就是那一個（照按鈕的字說的程式對到、不叫 AI）；通知的 id、時間一樣，字也一樣——只有提醒（到了、沒等到）多附「｜你說：「那一句」」；
    最後一則進度、提醒的狀態一樣 → {asked（每一個時機說的那一句、誰挑的）, notices, problems}。"""
    problem, _, saved, progress, notes = track_files(root)
    if problem:
        return {'problems': [problem]}
    _, _, want_saved, want_progress, want_notes = track_files(plain)
    asked = run.get('spoken') or {}
    problems = [f'{key}：說「{a["said"]}」，挑到的是 {a["pick"]}' for key, a in asked.items() if a['pick'] != key]
    problems += [f'{key}：照按鈕的字說「{a["said"]}」要程式對到，是 {a["by"]}' for key, a in list(asked.items())[::2] if a['by'] != '程式']
    problems += [] if set(asked) == {r['key'] for r in want_saved.get('reminders') or []} else [
        f'說過的時機要跟點過的一樣：{sorted(asked)}、{sorted(r["key"] for r in want_saved.get("reminders") or [])}']
    yours = {f'{kind} {key}': f'｜你說：「{a["said"]}」' for key, a in asked.items() for kind in (tracking.REMIND, tracking.MISSED)}
    want = [(n['id'], n['at'], n['text'] + yours.get(n['id'], '')) for n in want_notes]
    got = [(n['id'], n['at'], n['text']) for n in notes]
    bad = next(((w, g) for w, g in zip(want, got) if w != g), None) if len(want) == len(got) else (len(want), len(got))
    problems += [] if bad is None else [f'通知要跟點按鈕的一樣、提醒多附你說的那一句：{bad}']
    problems += [] if progress and want_progress and progress[-1]['line'] == want_progress[-1]['line'] else ['最後一則進度跟點按鈕的不一樣']
    problems += [] if {r['key']: r['status'] for r in saved.get('reminders') or []} == {r['key']: r['status'] for r in want_saved.get('reminders') or []} \
        else ['提醒的狀態跟點按鈕的不一樣']
    return {'asked': asked, 'notices': [n['text'] for n in notes], 'problems': problems}


def rebuild_cut(plain: Path) -> float | None:
    """〈st4d〉規則 3 的重建時間：沒改號的那一次重播（plain），進度第一次有第一站「到站」的那一次讀（讀完就重建：之前寫進去的都讀到了；
    中間隔著沒讀到的，重建了就永遠少了——那是真的會少，不是這裡要量的）。"""
    return next((p['at'] for p in track_files(plain)[3] if ((p['view'].get('rounds') or [{}])[0].get('steps') or {}).get('到站')), None)


def outage(missed: list | None, rebuilt: dict | None) -> list[str]:
    """讀不到事件資料庫的那幾次（[時間, 原因]）：沒有重建的一次都不能有；重建的那一次只能在刪掉到唯讀帳號建好之後 TRACK_LAG 秒之間（〈st4d〉規則 4）。"""
    lo, hi = (rebuilt['at'], rebuilt['reader'] + TRACK_LAG) if rebuilt else (0.0, -1.0)
    return [f'{at:.1f} 讀不到事件資料庫：{why}' for at, why in missed or [] if not lo <= at <= hi]


def against_rebuild(plain: Path, root: Path, run: dict, restart: float | None = None) -> dict:
    """資料庫重建的那一次重播（〈st4d〉規則 3：Recorded 的 rebuild 改的紀錄；restart：重建的時候沒在跑、這時候才重新開）跟沒改號的那一次
    （plain）比：「資料庫重建」（第一則）在重新編號的第一筆看得到（重新開的：重新開）之後最慢 TRACK_LAG 秒；其他的通知（id、字）一樣、
    每一則最多晚 1 秒（重新開之前該說的：重新開之後 1 秒內）；最後一則進度、提醒的狀態一樣 → {reset（說的字）, reset_lag, problems}。"""
    problem, _, saved, progress, notes = track_files(root)
    bad, _, want_saved, want_progress, want_notes = track_files(plain)
    if problem or bad:
        return {'problems': [x for x in (problem, bad) if x]}
    resets = [n for n in notes if n['kind'] == walker.RESET]          # 說幾次：against_tracking 的 resets
    rest = [n for n in notes if n['kind'] != walker.RESET]
    problems = []
    since = max(run['renumbered'], restart or float('-inf')) if run.get('renumbered') is not None else None
    lag = round(resets[0]['at'] - since, 2) if resets and since is not None else None
    problems += [] if lag is not None and 0 <= lag <= TRACK_LAG else [f'「{walker.RESET}」在重新編號之後 {lag} 秒說（要有、最慢 {TRACK_LAG} 秒）']
    if [(n['id'], n['text']) for n in rest] != [(n['id'], n['text']) for n in want_notes]:
        problems.append(f'其他的通知跟沒改號的不一樣：{[n["id"] for n in rest]}、{[n["id"] for n in want_notes]}')
    else:
        problems += [f'{n["id"]} 晚了 {n["at"] - w["at"]:.2f} 秒' for n, w in zip(rest, want_notes)
                     if not w['at'] <= n['at'] <= max(w['at'], restart or float('-inf')) + 1]
    if not progress or not want_progress or progress[-1]['line'] != want_progress[-1]['line']:
        problems.append('最後一則進度跟沒改號的不一樣')
    if {r['key']: r['status'] for r in saved.get('reminders') or []} != {r['key']: r['status'] for r in want_saved.get('reminders') or []}:
        problems.append('提醒的狀態跟沒改號的不一樣')
    return {'reset': resets[0]['text'] if resets else '', 'reset_lag': lag, 'problems': problems}


def track_report(run_dir: Path, meta: dict, live: dict | None = None) -> dict:
    """追蹤寫進 meta.json 的 tracking（規則 1～4、7）：實際跑的（live：Track 跑的時間，進度在 tracking/；規則 2）、重播（tracking_replay/）、
    重播到第一站「到站」之後丟掉、從存檔重新開（tracking_restart/；規則 3：通知與最後一則跟沒停過的一樣、不重複）。提醒（〈st4r〉）：實際跑與重播
    列出來的時機都點了（點過的要是卡寫的那幾步×送的每一站），每一個說一次；用說的設（〈st4r2〉規則 5：tracking_spoken/、中途重新開的
    tracking_spoken_restart/，跟點按鈕的同一種比：against_spoken）；紀錄改成第一站到站之後被取消再重播一次（tracking_cancel/；
    規則 3、4：against_cancel）。資料庫重建（〈st4d〉規則 3）：同一刻（rebuild_cut）資料庫連資料重建、之後的紀錄從 1 重新編號再重播兩次——
    一直在跑的（tracking_rebuild/）、重建的時候沒在跑之後才重新開的（tracking_rebuild_restart/）：against_tracking 照舊、against_rebuild 跟沒改號的比。"""
    out, problems, keys = {}, [], occasion_keys(meta)
    rebuilt = meta.get('rebuilt')                       # 〈st4d〉規則 4：實際跑時資料庫重建過（rebuild_db）
    if live is not None:
        out['live'] = {**live, **against_tracking(run_dir, run_dir / 'tracking', meta, live, True, (rebuilt or {}).get('reader'), 1 if rebuilt else 0)}
        out['live']['problems'] += outage(live.get('missed'), rebuilt)
        if rebuilt:                                     # 唯讀帳號建好之後最慢 TRACK_LAG 秒說「資料庫重建」
            told = next((n for n in track_files(run_dir / 'tracking')[4] if n['kind'] == walker.RESET), None)
            lag = out['live']['reset_lag'] = round(told['at'] - rebuilt['reader'], 2) if told else None
            out['live']['problems'] += [] if lag is not None and lag <= TRACK_LAG else [f'「{walker.RESET}」在唯讀帳號建好之後 {lag} 秒說（最慢 {TRACK_LAG} 秒）']
        if live.get('reminded') is not None and set(live['reminded']) != keys:     # 加提醒之前錄的沒有這一項：不比
            out['live']['problems'].append(f'點過的時機要是 {sorted(keys)}，是 {live["reminded"]}')
        problems += [f'實際跑：{x}' for x in ([live['error']] if live.get('error') else []) + out['live']['problems']]
    whole = replay(run_dir, meta, run_dir / 'tracking_replay')
    out['replay'] = against_tracking(run_dir, run_dir / 'tracking_replay', meta, whole, False)
    if set(whole['reminded']) != keys:
        out['replay']['problems'].append(f'點過的時機要是 {sorted(keys)}，是 {whole["reminded"]}')
    first = min((at for at in whole['snapshots'] if whole['seen'] is not None and at >= whole['seen']), default=None)
    out['replay']['seen'] = whole['seen']
    if whole['started'] is None or whole['started'] != first:
        out['replay']['problems'].append(f'送出那一筆看得到之後的第一秒（{first}）就要對到，開始的是 {whole["started"]}')
    cut = epoch(meta['flow']['rounds'][0]['steps']['到站'][0]) + TRACK_RESTART
    again = replay(run_dir, meta, run_dir / 'tracking_restart', cut)
    out['restart'] = {**against_tracking(run_dir, run_dir / 'tracking_restart', meta, again, False), 'cut': cut, 'resumed': again['restarted']}
    notes = {name: track_files(run_dir / name)[4] for name in ('tracking_replay', 'tracking_restart')}
    if not again['restarted']:
        out['restart']['problems'].append('沒有從存檔重新開（到站之後追蹤已經停了？）')
    if [(n['id'], n['text']) for n in notes['tracking_replay']] != [(n['id'], n['text']) for n in notes['tracking_restart']]:
        out['restart']['problems'].append('中途重新開之後的通知跟沒停過的不一樣')
    if out['restart'].get('last') != out['replay'].get('last'):
        out['restart']['problems'].append('中途重新開之後最後一則進度跟沒停過的不一樣')
    for name, plain, at in (('spoken', 'tracking_replay', None), ('spoken_restart', 'tracking_restart', cut)):     # 〈st4r2〉規則 5
        got = replay(run_dir, meta, run_dir / f'tracking_{name}', at, spoken=True)
        out[name] = against_spoken(run_dir / plain, run_dir / f'tracking_{name}', got)
        out[name]['problems'] += [] if at is None or got['restarted'] else ['沒有從存檔重新開']
    cut = cancel_cut(meta)
    out['cancel'] = against_cancel(run_dir, run_dir / 'tracking_cancel', meta, replay(run_dir, meta, run_dir / 'tracking_cancel', cancel=cut), cut)
    cut = rebuild_cut(run_dir / 'tracking_replay')
    for name, restart in (('rebuild', None), ('rebuild_restart', cut + TRACK_RESTART if cut else None)):     # 〈st4d〉規則 3：同一刻資料庫重建
        if cut is None:
            out[name] = {'problems': ['沒改號的那一次進度裡沒有第一站「到站」：不知道在哪裡重建']}
            continue
        got = replay(run_dir, meta, run_dir / f'tracking_{name}', restart, rebuild=cut)
        found = against_tracking(run_dir, run_dir / f'tracking_{name}', meta, got, False, resets=1)
        more = against_rebuild(run_dir / 'tracking_replay', run_dir / f'tracking_{name}', got, restart)
        out[name] = {**found, **more, 'cut': cut, 'problems': found['problems'] + more['problems']}
    problems += ([f'重播：{x}' for x in out['replay']['problems']] + [f'中途重新開：{x}' for x in out['restart']['problems']]
                 + [f'用說的設的那一次：{x}' for x in out['spoken']['problems']] + [f'用說的設、中途重新開的那一次：{x}' for x in out['spoken_restart']['problems']]
                 + [f'取消的那一次：{x}' for x in out['cancel']['problems']] + [f'資料庫重建的那一次：{x}' for x in out['rebuild']['problems']]
                 + [f'資料庫重建、之後才重新開的那一次：{x}' for x in out['rebuild_restart']['problems']])
    return {**out, 'problems': problems}


# ---------- 問現況（harness 的 agent_core/retrieval/status.py、技能 status_check；框架討論紀錄〈問現況〉） ----------
STATUS_SETTLE = 3.0                       # 規則 9：做完之後幾秒才問（資源監控的占用回來；同 evals/chat/now_world.py 的 SETTLE_SEC）
STATUS_NEAR = 1.0                         # 規則 9：實際跑時問的那一刻，跟前後幾秒內錄的比（網頁每秒錄一次；車在走，句子會變）
STATUS_ASKS = 'status_asks.jsonl'         # 規則 9：實際跑時每一次問的（Ask）
STATUS_KINDS = (walker.TROUBLE, walker.DONE, walker.ENDED)   # 問現況會說的通知（提醒是點了才有，不算）


def status_parts() -> dict:
    """技能用的那一份（walker.setup：流程卡、地圖、字典、讀法）。"""
    parts, problems = walker.setup(str(SKILLS), str(SERVICE))
    if parts is None:
        fail(f'讀法檔 {SERVICE} 的 track 一節沒有或寫錯了：{"；".join(problems) or "看 track 一節"}')
    return parts


def status_said(parts: dict, meta: dict, topo: dict, state: dict, moving: dict | None, named: bool) -> dict:
    """那一秒每一台車要說的（規則 1）：places.describe 那一台的那一句，送的那一包的編號換成「名字」（送出那一筆看得到之後）→ {車: 那一句}。"""
    word = parts['places']['say']['package']
    facts, _ = places.describe(parts['places'], parts['words'], topo, state, moving)
    swap = (f'{word} {meta["package"]}', f'{word}「{meta["document"]["task"]}」')
    return {f['robot']: f['text'].replace(*swap) if named else f['text'] for f in facts}


def status_view(board: tracking.Board, package: str) -> dict | None:
    """背景的追蹤那一包現在的那一則（Board.view）：{line, notes（還要多久、字的意思）, status, notices（出事、完成、結束，去掉「｜車在哪」）}；還沒開始追是 None。"""
    v = next((x for x in board.view(float('inf')) if x['key'] == package), None)
    return None if v is None else {'line': v['line'], 'notes': v['notes'], 'status': v['status'],
                                   'notices': [n['text'].split('｜')[0] for n in v['notices'] if n['kind'] in STATUS_KINDS]}


def status_head(robot: str, data_at: float) -> str:
    return f'[PASS] {robot} 現在在哪（網頁的資料是 {datetime.fromtimestamp(data_at).strftime("%H:%M:%S")} 的'


def status_missing(cfg: dict) -> str:
    """在走的那一頁讀不到時開頭要有的那一段（agent_core/retrieval/status.py 的 _when）。"""
    return f'；在走的路段讀不到（{cfg["moving"]["get"]}：'


def data_time(parts: dict, state: dict, at: float) -> float:
    """網頁的資料是幾點的：讀的時間減掉資料多舊（讀法檔 state.age；沒有、不對當成剛讀的，同 livestate.Memory）。"""
    age = state.get(parts['places']['state']['age'] or '')
    return at - (age if isinstance(age, (int, float)) and not isinstance(age, bool) and age >= 0 else 0)


def status_report(run_dir: Path, meta: dict) -> dict:
    """問現況（〈問現況〉規則 1）：重播（replay；tracking_status/）的每一秒，用技能的那一份（agent_core/retrieval/status.py）問每一台車與送的那一包，
    跟同一秒比——車：status_said 那一句、開頭寫那一秒網頁的資料時間；那一包：背景的追蹤還沒開始時也對不到（不是 [PASS]），開始之後還沒做完的
    那一行等於背景同一秒的那一則（Board.view：同一份紀錄、同一份即時狀態），走完的那一行與通知等於背景最後那一則與通知去掉「｜車在哪」，
    通知最多 BACKGROUND_NOTICES 則。即時狀態沒錄到的那一秒要說讀不到網頁（no_web）；只有在走的沒錄到照樣答、開頭寫那一頁讀不到（no_moving；
    第四十三次）。→ {seconds, robots, package, before, done, no_web, no_moving, examples, problems}。"""
    parts = status_parts()
    cfg, name, package = parts['places'], meta['document']['task'], meta['package']
    fields = flowcards.fields_to(parts['maps'], parts['flow']['object'])
    count, problems, examples = Counter(), [], {}

    def each(board: tracking.Board, source, get, at: float) -> None:
        count['seconds'] += 1
        topo, state, moving = (get(cfg[k]['get']) for k in ('topology', 'state', 'moving'))
        if not isinstance(state, dict):
            count['no_web'] += 1
            got = status.ask(parts, meta['robot'], source, get, at)
            problems.extend([] if got['text'].startswith('[ERROR] 讀不到網頁') else [f'{at:.1f} 網頁沒錄到，要說讀不到網頁：{got["text"]}'])
            return
        if not isinstance(moving, dict):
            count['no_moving'] += 1
            moving = None
        named = any(r['code'] in {c for c, _, _ in parts['flow']['label']} and any(str((r.get('fields') or {}).get(f)) == package for f in fields)
                    for r in source.visible())
        for robot, want in status_said(parts, meta, topo, state, moving, named).items():
            got, head = status.ask(parts, robot, source, get, at), status_head(robot, data_time(parts, state, at))
            count['robots'] += 1
            missing = status_missing(cfg) in got['text'].split('\n')[0]
            if got.get('say') != want or not got['text'].startswith(head) or missing != (moving is None):
                problems.append(f'{at:.1f} 問 {robot}：要「{head}…」{"（在走的沒錄到，開頭要寫）" if moving is None else ""}「{want}」，'
                                f'是「{got["text"]}」')
            if robot == meta['robot'] and WAY_RE.search(want):
                examples.setdefault('robot_on_road', got['text'])
        every, want = status.ask(parts, status.ALL, source, get, at), status_said(parts, meta, topo, state, moving, named)
        if every.get('robots') != want or every['text'].split('\n')[1:] != [f'- {x}' for x in want.values()]:      # 對象寫「全部」：每一台各一句
            problems.append(f'{at:.1f} 問每一台：要「{want}」，是「{every["text"]}」')
        view, got = status_view(board, package), status.ask(parts, name, source, get, at)
        if view is None:
            count['before'] += 1
            problems.extend([f'{at:.1f} 背景還沒開始追，問「{name}」卻對到了：{got["text"]}'] if got['kind'] is not None else [])
            return
        count['package'] += 1
        live = view['status'] == walker.TRACKING
        count['done'] += 0 if live else 1
        want = view['line'] if live else view['line'].split('｜')[0]
        if (got.get('line'), got.get('notes'), got.get('notices'), got.get('status')) != (want, view['notes'], view['notices'][-BACKGROUND_NOTICES:], view['status']):
            problems.append(f'{at:.1f} 問「{name}」：背景是「{want}」{view["notices"]}（{view["status"]}），是「{got["text"]}」')
        examples.setdefault('package_running' if live else 'package_done', got['text'])
    replay(run_dir, meta, run_dir / 'tracking_status', each=each)
    problems += [] if count['robots'] and count['package'] and count['done'] else [f'有一種沒問到（{dict(count)}）']
    problems = list(dict.fromkeys(problems))
    return {**{k: count[k] for k in ('seconds', 'robots', 'package', 'before', 'done', 'no_web', 'no_moving')}, 'examples': examples,
            'problems': problems[:20] + ([f'另外還有 {len(problems) - 20} 個'] if len(problems) > 20 else [])}


class Ask(threading.Thread):
    """問現況跟著跑（〈問現況〉規則 9）：跟著跑的追蹤（track）每一站「有車接下」之後、「到站」之前問一次，做完 STATUS_SETTLE 秒之後問一次——
    這個行程裡用技能的那一份（agent_core/retrieval/status.py；讀真的網頁與事件資料庫）問那一台車與那一包，再用子行程跑一次技能的腳本問車
    （harness 叫技能的方式；環境變數指到這一套的網頁與資料庫）。每一次記在 asked（寫進 run_dir 的 STATUS_ASKS）；車是追蹤那一包的那一台。"""

    def __init__(self, cfg: dict, track: Track, run_dir: Path, name: str, every: float = 0.2):
        super().__init__(daemon=True)
        self.cfg, self.track, self.run_dir, self.name, self.every = cfg, track, run_dir, name, every
        self.asked, self.error, self.robot = [], '', None
        self.done = threading.Event()

    def moment(self, t: tracking.Tracker) -> str | None:
        """現在該問的：第 k 站在路上（「有車接下」之後、「到站」之前）是「k:路上」，做完 STATUS_SETTLE 秒之後是「完成」。"""
        if t.status == 'done':
            return '完成' if t.over and time.time() - t.over >= STATUS_SETTLE else None
        return next((f'{k}:路上' for k, r in enumerate(t.walked['rounds'], 1) if '有車接下' in r['steps'] and '到站' not in r['steps']), None)

    def run(self) -> None:
        parts, source = status_parts(), walker.Source(self.cfg)
        try:
            while not self.done.wait(self.every):
                board = self.track.board
                t = next(iter(list(board.trackers) + list(board.finished)), None) if board else None
                if t is None or t.walked is None:
                    continue
                memory = board.memory
                if self.robot is None and memory is not None:
                    self.robot = next((v for r in t.walked['rounds'] for v in r['values'].values() if memory.knows(v)), None)
                key = self.moment(t)
                if key and self.robot and key not in {a['key'] for a in self.asked}:
                    self.asked.append(self.ask(parts, source, key))
                if key == '完成' or t.status not in (walker.TRACKING, 'done'):
                    return
        except Exception as e:                          # 停下來；比的時候寫出來
            self.error = f'{type(e).__name__}: {e}'
        finally:
            source.close()
            (self.run_dir / STATUS_ASKS).write_text(''.join(json.dumps(a, ensure_ascii=False) + '\n' for a in self.asked), encoding='utf-8')

    def ask(self, parts: dict, source, key: str) -> dict:
        at = time.time()
        robot, package = (status.ask(parts, who, source, web_body, at) for who in (self.robot, self.name))
        env = {**os.environ, 'RMF_WEB_CONSOLE_URL': WEB, 'RMF_PG_SERVICE': self.cfg['service'], 'NO_PROXY': '127.0.0.1,localhost',
               'no_proxy': '127.0.0.1,localhost'}
        t0 = time.time()
        r = subprocess.run([sys.executable, str(SKILLS / 'scripts' / 'status_check_cmd.py'), SERVICE.name.split('.')[0], self.robot],
                           capture_output=True, text=True, env=env, timeout=120)
        return {'key': key, 'at': at, 'robot': self.robot, 'robot_text': robot['text'], 'robot_say': robot.get('say'),
                'package_text': package['text'], 'package_line': package.get('line'), 'package_status': package.get('status'),
                'package_notices': package.get('notices'), 'script_at': t0, 'script_sec': round(time.time() - t0, 3),
                'script': (r.stdout or r.stderr).strip()}

    def finish(self) -> None:
        """等它問完（做完 STATUS_SETTLE 秒之後那一次問完自己停；劇本中途失敗的最多再等 30 秒），再叫它停。"""
        self.join(timeout=STATUS_SETTLE + 30)
        self.done.set()
        self.join(timeout=180)


def near_lines(items: list[dict], at: float, lo: float, hi: float) -> list[dict]:
    """照時間（at）排好的錄的：at 前後 [lo, hi] 秒內的，加上 lo 之前最後一筆（那時還是它）。"""
    before = [x for x in items if x['at'] <= at + lo]
    return before[-1:] + [x for x in items if at + lo < x['at'] <= at + hi]


def against_asked(run_dir: Path, meta: dict, asked: list[dict], error: str = '') -> dict:
    """規則 9：實際跑時每一次問的，跟那一刻前後 STATUS_NEAR 秒內錄的比——車：那幾秒 status_said 的其中一句（這個行程裡的；子行程跑的腳本
    從它開始跑到跑完前後的那幾秒）、開頭寫網頁的資料時間；那一包：跟著跑的追蹤（tracking/）那幾秒的那一則（去掉「已等幾秒」），做完的
    那一行與通知等於最後那一則與通知去掉「｜車在哪」。→ {asked: [{key, at, robot, package, script}], problems}。"""
    parts = status_parts()
    cfg = parts['places']
    keys = (route_name(cfg['state']['get']), route_name(cfg['moving']['get']))
    topo = json.loads((run_dir / 'api' / 'before' / f'{route_name(cfg["topology"]["get"])}.json').read_text(encoding='utf-8'))['body']
    lines = [json.loads(x) for x in (run_dir / 'api' / 'live.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    bad, _, _, progress, notes = track_files(run_dir / 'tracking')
    problems = ([error] if error else []) + ([bad] if bad else [])
    done = [n['text'].split('｜')[0] for n in notes if n['kind'] in STATUS_KINDS]
    want_keys = {f'{k}:路上' for k in range(1, len(meta['flow']['rounds']) + 1)} | {'完成'}
    problems += [] if {a['key'] for a in asked} == want_keys else [f'要問的是 {sorted(want_keys)}，問了 {[a["key"] for a in asked]}']

    def sentences(robot: str, at: float, lo: float, hi: float) -> set:
        out = set()
        for line in near_lines(lines, at, lo, hi):
            state, moving = ((line.get(k) or {}) for k in keys)
            if state.get('status') == 200:
                out.add(status_said(parts, meta, topo, state['body'], moving.get('body') if moving.get('status') == 200 else None, True).get(robot))
        return out
    out = []
    for a in asked:
        robot, at, head = a['robot'], a['at'], f'[PASS] {a["robot"]} 現在在哪（網頁的資料是 '
        ok_robot = a['robot_text'].startswith(head) and a['robot_say'] in sentences(robot, at, -STATUS_NEAR, STATUS_NEAR)
        script = a['script'].split('\n')
        ok_script = (len(script) >= 2 and script[0].startswith(head)
                     and script[1] in sentences(robot, a['script_at'], -STATUS_NEAR, a['script_sec'] + STATUS_NEAR))
        if a['key'] == '完成':
            ok_package = (a['package_status'] == 'done' and progress and a['package_line'] == progress[-1]['line'].split('｜')[0]
                          and a['package_notices'] == done[-BACKGROUND_NOTICES:])
        else:
            near = {WAIT_RE.sub('', p['line']) for p in near_lines(progress, at, -STATUS_NEAR, STATUS_NEAR)}
            ok_package = a['package_status'] == walker.TRACKING and WAIT_RE.sub('', a['package_line'] or '') in near
        problems += [f'{a["key"]}（{at:.1f}）問 {robot} 跟錄的不一樣：{a["robot_text"]}'] if not ok_robot else []
        problems += [f'{a["key"]}（{a["script_at"]:.1f}）技能的腳本問 {robot} 跟錄的不一樣：{a["script"]}'] if not ok_script else []
        problems += [f'{a["key"]}（{at:.1f}）問那一包跟跟著跑的追蹤不一樣：{a["package_text"]}'] if not ok_package else []
        out.append({'key': a['key'], 'at': at, 'robot': a['robot_text'], 'package': a['package_text'], 'script_sec': a['script_sec']})
    return {'asked': out, 'problems': problems}


def web_send(base: str, message: str, timeout: float = 60) -> list[dict]:
    """harness 的網頁的對話框送一句 → 串流回來的事件（NDJSON 的 event）。"""
    request = urllib.request.Request(base + '/api/send', data=json.dumps({'message': message}).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=timeout) as res:
        lines = [json.loads(x) for x in res.read().decode('utf-8').splitlines() if x.strip()]
    return [m['event'] for m in lines if m.get('type') == 'event']


def talk_shown(events: list[dict]) -> dict:
    """用一般的話設提醒，對話欄照順序出現的（〈說提醒〉規則 5）→ {shown: ask（「對嗎？」那一張）／reply（AI 的回覆）／note（還沒按的那一句）的順序,
    reply: 最後那一則回覆, note: 那一句}。"""
    out = {'shown': [], 'reply': '', 'note': ''}
    for e in events:
        what = ('ask' if e.get('ask') else 'note' if e.get('note') else '') if e.get('channel') == 'track' else \
            'reply' if e.get('channel') == 'chat' and e.get('role') == 'assistant' else ''
        if what:
            out['shown'].append(what)
        if what in ('reply', 'note'):
            out[what] = e['text'] if what == 'reply' else e['note']
    return out


def talk_record(folder: Path, said: str) -> dict:
    """網頁留下的一句話一份（folder 的 logs/cases，agent_core/records/cases.py）裡說 said 的那一行；不是剛好一行回空的。"""
    rows = [json.loads(x) for f in sorted((folder / 'logs' / 'cases').glob('*.jsonl')) for x in f.read_text(encoding='utf-8').splitlines() if x.strip()]
    mine = [x for x in rows if x['kind'] == 'turn' and x['said'] == said]
    return mine[0] if len(mine) == 1 else {}


def talk_asked(folder: Path, asks: list[dict]) -> list[str]:
    """真的網頁上問的那幾句（TALK_ASKS；asks 是 [{section, said, reply, ms}]）→ [哪裡不對]：照手冊的那一節做、回覆跟一句話一份記的一樣、沒有有問題的標記；要改的那一節直接說做不到。那一包正在追，
    問它到哪的照「在追的」那一則答（每秒更新）、剛剛才答過的直接回，都可以（2026-12-23 真的跑到的）；可是每一節至少有一句照手冊做。答得對不對（數字、名字）程式核對過才給人看，回覆存著給人讀。"""
    bad, done = [], set()
    for a in asks:
        kept = talk_record(folder, a['said'])
        book = kept.get('book') or []
        by_book = any(b.startswith(a['section']) for b in book)
        done |= {a['section']} if by_book else set()
        why = [] if by_book or (not book and kept.get('action') in ('照地圖回', '直接回')) else [f'手冊的節是 {book}']
        why += [f'標了 {kept["flags"]}'] if kept.get('flags') else []
        why += ['回覆跟記的不一樣'] if not a['reply'] or a['reply'] != kept.get('reply') else []
        why += ['沒有說做不到'] if a['section'] == '要改調度系統的' and not a['reply'].startswith('現在做不到') else []
        bad += [f'問「{a["said"]}」：{"；".join(why)}'] if why else []
    return bad + [f'〈{s}〉沒有一句照手冊做' for s in dict.fromkeys(a['section'] for a in asks) if s not in done]


def web_json(url: str, body: dict | None = None):
    """harness 的網頁的一個路由 → 回的 JSON（body 有給是 POST）。"""
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    request = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=10) as res:
        return json.loads(res.read().decode('utf-8'))


class Page(threading.Thread):
    """網頁跟著跑（框架討論紀錄第 5 節〈st4w〉規則 2、3）：用一份複製的專案開 harness 的網頁（web_console.py；讀法照這一套：連線設定檔、
    網頁的位址；模型連不到也照樣追），還沒開始時每秒在對話框打「/track <名字>」（answer 是最後一次回的），開始之後每 TRACK_POLL 秒讀一次
    /api/tracking/state，讀到的每一次寫進 tracking_web/states.jsonl（at 是讀到的時間）；狀態裡列出 REMIND_AT 這個時機就點一次
    （/api/tracking/remind，〈st4r〉規則 2；reminded 是點的時間與回的）；model（〈st4r2〉規則 6）：網頁的模型設定選它，改成用說的設——
    對話框打「/remind REMIND_SAY」，回的那一張挑到 REMIND_AT 就按「對」（帶那一筆的編號；在背景做，等 AI 的時候照樣讀狀態；reminded 多記
    說的、那一張、從送出到那一張幾毫秒）；talk（〈說提醒〉規則 5）：改成打一般的一句 TALK_SAY（不打「/remind」：第一關、交辦、領域 session 選 remind），
    reminded 再多記對話欄出現的順序（talk_shown）與那時在追的；接著照領域手冊的每一節各問一句（TALK_ASKS；asks 記回覆與幾毫秒）、手冊沒有的幾句（TALK_LOOK；只記在 look）。走完、問完就停。網頁自己的存檔（logs/tracking）跑完複製到
    tracking_web/files（talk 時那一句的過程與一句話一份也複製到 tracking_web/logs：核對與簡報用），網頁的輸出在 tracking_web/server.log；last 是最後一次讀到的狀態（〈st4d〉規則 4：網頁也讀到第一站到站才重建資料庫）。"""

    def __init__(self, run_dir: Path, name: str, model: str = '', talk: bool = False):
        super().__init__(daemon=True)
        self.dir, self.name, self.model, self.talk = Path(run_dir) / 'tracking_web', name, model, talk
        self.started, self.finished, self.error, self.polls, self.slowest, self.answer, self.reminded = None, None, '', 0, 0.0, {}, {}
        self.last, self.saying = {}, None
        self.done = threading.Event()

    def run(self) -> None:
        copy, proc = Path(tempfile.mkdtemp(prefix='cah_rmf_web_')), None
        try:
            for name in WEB_COPY:
                (shutil.copytree if (SKILLS.parent / name).is_dir() else shutil.copy2)(SKILLS.parent / name, copy / name)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            env = {**os.environ, 'WEB_CONSOLE_HOST': '127.0.0.1', 'WEB_CONSOLE_PORT': str(port), 'RMF_WEB_CONSOLE_URL': WEB,
                   'OLLAMA_HOST': os.environ.get('OLLAMA_HOST', '127.0.0.1:11434') if self.model else '127.0.0.1:9', 'PYTHONDONTWRITEBYTECODE': '1'}
            self.dir.mkdir(parents=True, exist_ok=True)
            with (self.dir / 'server.log').open('w', encoding='utf-8') as log:
                proc = subprocess.Popen([sys.executable, '-B', 'web_console.py'], cwd=copy, env=env, stdout=log, stderr=subprocess.STDOUT)
                self._follow(f'http://127.0.0.1:{port}', proc)
        except Exception as e:                          # 讀不到就停；比的時候寫出來
            self.error = f'{type(e).__name__}: {e}'
        finally:
            if proc is not None:
                proc.terminate()
                proc.wait(timeout=30)
            if (copy / 'logs' / 'tracking').is_dir():
                shutil.copytree(copy / 'logs' / 'tracking', self.dir / 'files', dirs_exist_ok=True)
            for path in (copy / 'logs').iterdir() if self.talk and (copy / 'logs').is_dir() else ():
                if path.name in ('cases', 'tool_results') or path.name.endswith('_jobs'):
                    shutil.copytree(path, self.dir / 'logs' / path.name, dirs_exist_ok=True)
            shutil.rmtree(copy, ignore_errors=True)

    def _follow(self, base: str, proc: subprocess.Popen) -> None:
        for _ in range(120):
            if proc.poll() is not None:
                raise RuntimeError(f'網頁沒開起來（結束碼 {proc.returncode}，看 {self.dir / "server.log"}）')
            try:
                web_json(base + '/api/status')
                break
            except OSError:
                time.sleep(0.5)
        if self.model:
            web_json(base + '/api/settings', {'WEB_CONSOLE_MODEL': self.model})
        with (self.dir / 'states.jsonl').open('w', encoding='utf-8') as out:
            while not self.done.is_set():
                if self.started is None:
                    at = time.time()
                    self.answer = next((e for e in web_send(base, f'/track {self.name}') if e.get('channel') == 'track'), {})
                    if self.answer.get('started'):
                        self.started = at
                    else:
                        self.done.wait(1.0)
                    continue
                t0 = time.time()
                state = web_json(base + '/api/tracking/state')
                at = time.time()
                self.slowest, self.last = max(self.slowest, at - t0), state
                out.write(json.dumps({'at': at, **state}, ensure_ascii=False) + '\n')
                out.flush()
                self.polls += 1
                listed = next((t for t in state['trackings'] if REMIND_AT in {o['key'] for o in t.get('options') or []}), None)
                if not self.reminded and listed and self.model:    # 〈st4r2〉規則 6：列出來了就用說的設（背景）
                    self.reminded = {'at': time.time(), 'said': TALK_SAY if self.talk else REMIND_SAY, **({'talk': True} if self.talk else {})}
                    self.saying = threading.Thread(target=self._say, args=(base,), daemon=True)
                    self.saying.start()
                elif not self.reminded and listed:                 # 〈st4r〉規則 2：列出來了就點（網頁的按鈕走的路由）
                    self.reminded = {'at': time.time(), 'answer': web_json(base + '/api/tracking/remind', {'id': listed['id'], 'key': REMIND_AT})}
                if any(t['status'] != 'tracking' for t in state['trackings']):
                    self.finished = at
                    if self.saying:                                # 還在問的那幾句問完才關網頁
                        self.saying.join(timeout=TALK_WAIT)
                    return
                self.done.wait(TRACK_POLL)

    def _say(self, base: str) -> None:
        """打「/remind REMIND_SAY」（talk：一般的一句 TALK_SAY）→ 回的那一張（ask）；挑到 REMIND_AT 就按「對」（/api/tracking/remind 帶那一筆的編號）。"""
        try:
            if self.talk:
                web_send(base, '/auto on')              # 網頁預設技能的結果要人按了才接著回覆：這裡沒有人按
            t0, said = time.time(), self.reminded['said']
            events = web_send(base, said if self.talk else f'/remind {said}', 300 if self.talk else 60)
            card = next((e['ask'] for e in events if e.get('channel') == 'track' and e.get('ask')), {})
            self.reminded.update(card=card, ask_ms=round((time.time() - t0) * 1000))
            if self.talk:
                self.reminded.update(talk_shown(events), tracked=[t['key'] for t in web_json(base + '/api/tracking/state')['trackings']])
            pick = card.get('pick') or {}
            if pick.get('key') == REMIND_AT:
                self.reminded['answer'] = web_json(base + '/api/tracking/remind', {'id': pick['id'], 'key': REMIND_AT, 'ask': card.get('ask', '')})
            for section, ask in TALK_ASKS if self.talk else ():           # 手冊的每一節各問一句（框架討論紀錄〈領域手冊〉第二部分規則 7）
                spot = re.search(r'\S+ 號點', pick.get('text', ''))
                ask, t0 = ask.replace('{站}', spot.group(0) if spot else '這一站'), time.time()
                got = talk_shown(web_send(base, ask, 300))
                self.reminded.setdefault('asks', []).append({'section': section, 'said': ask, 'reply': got['reply'], 'ms': round((time.time() - t0) * 1000)})
            for ask in TALK_LOOK if self.talk else ():
                t0 = time.time()
                got = talk_shown(web_send(base, ask, 300))
                self.reminded.setdefault('look', []).append({'said': ask, 'reply': got['reply'], 'ms': round((time.time() - t0) * 1000)})
        except Exception as e:                          # noqa: BLE001  比的時候寫出來
            self.reminded['error'] = f'{type(e).__name__}: {e}'

    def finish(self) -> None:
        self.done.set()
        self.join(timeout=TALK_WAIT if self.talk else 90)
        if self.saying:
            self.saying.join(timeout=90)


def against_web(run_dir: Path, meta: dict, page: dict) -> dict:
    """網頁跟著跑的結果（〈st4w〉規則 2、3）：tracking_web/states.jsonl（每 TRACK_POLL 秒讀一次的 /api/tracking/state）跟網頁自己的存檔
    （tracking_web/files）與整份紀錄照卡走的（meta 的 flow）比 → {polls, lags（每一步：事件的時間到狀態裡第一次有它的秒數）, done, notices, problems}。
    規則 2：每一次讀到的那一則，跟那一份算的時候（at）存檔最新的一則一樣（拿掉「已等幾秒」那一段）；通知一個 id 一則、照存檔、最後跟存檔一樣。
    規則 3：每一步從事件到狀態裡有它最慢 TRACK_LAG 秒，完成的通知也是。網頁自己的存檔照第一段的規則再核對一次（against_tracking）。
    提醒（〈st4r〉規則 2）：跟著跑的點了 REMIND_AT（page 的 reminded；加提醒之前錄的沒有這一項，不比），那一步從事件到狀態裡有提醒最慢 TRACK_LAG 秒。
    用說的設的（reminded 有 said；〈st4r2〉規則 6）：那一句叫了 AI、挑到 REMIND_AT、按了；到了的那一則附上「｜你說：「那一句」」。
    資料庫重建過的（meta 的 rebuilt；〈st4d〉規則 4）：「資料庫重建」狀態裡、存檔裡都剛好一則（沒有重建的一則都不能有）；網頁說讀不到只能在刪掉到
    唯讀帳號建好之後 TRACK_LAG 秒之間（沒有重建的一次都不能有）；那之前的事件從唯讀帳號建好算慢了幾秒（late）。"""
    folder = run_dir / 'tracking_web'
    path = folder / 'states.jsonl'
    states = [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()] if path.exists() else []
    rebuilt = meta.get('rebuilt')
    since, resets = (rebuilt or {}).get('reader'), 1 if rebuilt else 0
    files = against_tracking(run_dir, folder / 'files', meta, {'started': page.get('started'), 'finished': page.get('finished')}, True, since, resets)
    problems = [f'網頁的存檔：{x}' for x in files['problems']] + ([f'網頁跟著跑：{page["error"]}'] if page.get('error') else [])
    blind = [[st['at'], st['problem']] for st in states if st.get('problem')]
    problems += [f'網頁：{x}' for x in outage(blind, rebuilt)]
    if page.get('started') is None:
        problems.append(f'網頁跟著跑：沒有開始追（最後一次打「/track」回的：{json.dumps(page.get("answer") or {}, ensure_ascii=False)[:160]}）')
    dirs = [d for d in (folder / 'files').iterdir() if d.is_dir()] if (folder / 'files').is_dir() else []
    saved = [json.loads(x) for x in (dirs[0] / 'progress.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()] if len(dirs) == 1 else []
    notes = [json.loads(x) for x in (dirs[0] / 'notices.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()] \
        if len(dirs) == 1 and (dirs[0] / 'notices.jsonl').exists() else []
    occ, seen, shown, last = occurrences(meta['flow']), {}, {}, None
    for st in states:
        mine = [t for t in st['trackings'] if t['key'] == meta['package']]
        if len(mine) != 1:
            problems.append(f'{st["at"]:.1f} 狀態裡這一包要剛好一個，有 {len(mine)} 個')
            continue
        t = last = mine[0]
        before = [p for p in saved if p['at'] <= t['at']]
        if not before or WAIT_RE.sub('', t['line']) != WAIT_RE.sub('', before[-1]['line']):
            problems.append(f'{st["at"]:.1f} 狀態的那一則跟存檔最新的一則不一樣：{t["line"][:60]}')
        for o in occurrences(t['view'] or {}):
            seen.setdefault(o, st['at'])
        ids = [n['id'] for n in t['notices']]
        if len(ids) != len(set(ids)):
            problems.append(f'{st["at"]:.1f} 同一個通知出現兩次：{ids}')
        for n in t['notices']:
            shown.setdefault(n['id'], (st['at'], n))
    problems += [f'狀態裡沒有出現過：{x}' for x in sorted(map(occurrence_text, occ - set(seen)))]
    lags = {}
    for (key, step, ts), at in seen.items():
        if (key, step, ts) in occ:
            lags.setdefault(step, []).append(late(at, ts.timestamp(), since))
    problems += [f'「{s}」從事件到網頁的狀態 {max(v):.2f} 秒，超過 {TRACK_LAG} 秒' for s, v in lags.items() if max(v) > TRACK_LAG]
    told = [at for at, n in shown.values() if n['kind'] == walker.RESET]
    problems += [] if len(told) == resets else [f'狀態裡「{walker.RESET}」要 {resets} 則，有 {len(told)} 則']
    reset_lag = round(told[0] - since, 2) if told and since is not None else None
    problems += [] if not rebuilt or (reset_lag is not None and reset_lag <= TRACK_LAG) else [
        f'「{walker.RESET}」在唯讀帳號建好之後 {reset_lag} 秒才到網頁的狀態（最慢 {TRACK_LAG} 秒）']
    if [n['id'] for n in notes] != list(shown) or any(shown[n['id']][1] != n for n in notes):
        problems.append(f'狀態裡的通知跟存檔不一樣：狀態 {list(shown)}、存檔 {[n["id"] for n in notes]}')
    done = shown.get('完成')
    done_lag = late(done[0], epoch(done[1]['ts']), since) if done else None
    problems += [] if done_lag is not None and done_lag <= TRACK_LAG else [f'完成的通知到網頁的狀態 {done_lag} 秒（要有、最慢 {TRACK_LAG} 秒）']
    reminded, said = page.get('reminded'), shown.get(f'{tracking.REMIND} {REMIND_AT}')
    remind_lag = late(said[0], epoch(said[1]['ts']), since) if said else None
    if reminded is not None:
        problems += [] if 'wait' in (reminded.get('answer') or {}) else [
            f'網頁跟著跑：沒有點到提醒 {REMIND_AT}（{json.dumps(reminded, ensure_ascii=False)[:120]}）']
        problems += [] if remind_lag is not None and remind_lag <= TRACK_LAG else [
            f'提醒 {REMIND_AT} 到網頁的狀態 {remind_lag} 秒（要有、最慢 {TRACK_LAG} 秒）']
    if reminded and reminded.get('said'):
        card, talk = reminded.get('card') or {}, reminded.get('talk')
        problems += [] if (talk or card.get('by') == 'AI') and (card.get('pick') or {}).get('key') == REMIND_AT else [
            f'網頁跟著跑：說「{reminded["said"]}」要{"" if talk else "叫 AI、"}挑到 {REMIND_AT}（{json.dumps(card or reminded, ensure_ascii=False)[:160]}）']
        if talk:                                          # 〈說提醒〉規則 5：設在在追的那一包、AI 回覆後面有還沒按的那一句
            problems += [] if reminded.get('tracked') == [meta['package']] else [f'用一般的話設提醒：在追的要只有送的那一包，是 {reminded.get("tracked")}']
            shown_to, told_so = reminded.get('shown') or [], '才開始等' in (reminded.get('reply') or '')          # 照手冊做的：還要按「對」寫在回覆裡；AI 自己回的，程式在下面補那一句
            problems += [] if 'ask' in shown_to and (shown_to[-2:] == ['reply', 'note'] or shown_to[-1] == 'reply' and told_so) else [
                f'用一般的話設提醒：先有「對嗎？」、回覆裡或下面要說還沒按，是 {shown_to}']
            kept = talk_record(folder, reminded['said'])      # 一句話一份（待辦 #114）：最後那一則回覆與這一句的每一筆過程串在同一行
            problems += [] if kept.get('reply') == reminded.get('reply') and {'gate_jobs', 'domain_jobs', 'remind_jobs'} <= set(kept.get('jobs') or {}) else [
                f'用一般的話設提醒：一句話一份要剛好一行、寫著最後那一則回覆與第一關、領域 session、提醒的編號，是 {json.dumps(kept, ensure_ascii=False)[:160]}']
            problems += [f'真的網頁上問：{x}' for x in talk_asked(folder, reminded.get('asks') or [])]
        problems += [] if said and said[1]['text'].endswith(f'｜你說：「{reminded["said"]}」') else [
            f'提醒 {REMIND_AT} 要附上你說的那一句：{said[1]["text"] if said else "沒有這一則"}']
    if last is None or last['status'] != 'done' or (saved and last['line'] != saved[-1]['line']):
        problems.append('最後讀到的不是走完、或跟存檔最後一則不一樣')
    problems = list(dict.fromkeys(problems))
    return {'polls': len(states), 'started': page.get('started'), 'finished': page.get('finished'), 'slowest_poll': page.get('slowest'),
            'error': page.get('error') or '', 'answer': page.get('answer') or {},
            'lags': {s: [min(v), max(v), len(v)] for s, v in lags.items()}, 'done_lag': done_lag, 'notices': [n['text'] for n in notes],
            'reminded': reminded, 'remind_lag': remind_lag, 'blind': [blind[0][0], blind[-1][0], len(blind)] if blind else None, 'reset_lag': reset_lag,
            'saved_lags': files.get('lags'), 'last': last['line'] if last else '',
            'problems': problems[:20] + ([f'另外還有 {len(problems) - 20} 個'] if len(problems) > 20 else [])}


def read_lags(events: list[dict], seen: dict, started: float | None) -> dict:
    """實際跑時每一筆第一次讀到的時間 → 開始追之後讀到的那些：資料庫看得到到程式拿到之前的總時間（事件的時間到讀到）中位、九成、最慢。"""
    lags = sorted(seen[e['id']] - epoch(e['ts']) for e in events if e['id'] in seen and started is not None and seen[e['id']] > started)
    pick = (lambda q: round(lags[min(len(lags) - 1, int(q * len(lags)))], 2)) if lags else (lambda q: None)
    return {'rows': len(lags), 'median': pick(0.5), 'p90': pick(0.9), 'max': round(lags[-1], 2) if lags else None}


def merged(before: list[dict], after: list[dict]) -> list[dict]:
    """〈st4d〉規則 4：重建之前匯出的與之後的合成一份「沒有重建的話」的紀錄——之前的照原本的編號，之後的編號接在後面；同一筆（時間、程式、原文
    都一樣：重建那一刻兩邊都寫到的）只留一次。"""
    def key(e: dict) -> tuple:
        return datetime.fromisoformat(e['ts']), e.get('node'), e.get('line')
    top, old = max((e['id'] for e in before), default=0), {key(e) for e in before}
    return before + [dict(e, id=top + k) for k, e in enumerate((e for e in after if key(e) not in old), 1)]


def record(state: dict, result: dict, error: str, follow: Follow | None, cfg: dict, watch: Watch, where: dict, track: Track, page: Page,
           ask: Ask | None) -> dict:
    """錄下來：全部的事件（唯讀帳號讀 analytics.events）、部署腳本的輸出、資料區（金鑰除外），寫 meta.json
    （跟著讀的在 read、每秒的位置在 places、追蹤在 tracking、網頁跟著跑的追蹤在 tracking_web、問現況在 status：重播每一秒與跑的時候問的）。資料庫重建過的（result 的 rebuilt；
    〈st4d〉規則 4）：重建之後的另存 events_after.jsonl，events.jsonl 是跟重建之前的合起來的（merged）；沒有跟著讀（follow 是 None）。"""
    run_dir = Path(state['run_dir'])
    rows = psql('SELECT row_to_json(e) FROM (SELECT * FROM analytics.events ORDER BY id) e', reader=True, check=False)
    events, rebuilt = [json.loads(line) for line in rows.stdout.splitlines() if line.strip()], result.get('rebuilt')
    if rebuilt:
        (run_dir / 'events_after.jsonl').write_text(rows.stdout, encoding='utf-8')
        before = [json.loads(x) for x in (run_dir / 'events_before.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
        rebuilt.update(after=len(events), merged=len(merged(before, events)))
        events = merged(before, events)
    (run_dir / 'events.jsonl').write_text(''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in events) if rebuilt else rows.stdout,
                                          encoding='utf-8')
    logs = sh(['docker', 'logs', SIM], check=False)
    (run_dir / 'logs' / 'deploy.log').write_text(logs.stdout + logs.stderr, encoding='utf-8')
    codes = Counter(e['code'] for e in events)
    meta = {'error': error, 'repo_head': git('rev-parse', '--short=9', 'HEAD'), 'src': state['src'], 'image': state['image'],
            'domain': DOMAIN, 'web': WEB, 'pg': f'127.0.0.1:{PG_PORT}', 'started': state['started'], 'recorded': now(),
            'events': sum(codes.values()), 'codes': dict(codes.most_common()), 'dictionary': against_dictionary(events, dictionary_events()),
            'appdata': copy_appdata(run_dir / 'home' / '.fih_rmf', run_dir / 'appdata'), **result}
    if result.get('package'):
        meta['flow'] = against_flow(events, meta)
    meta['read'] = read_report(events, follow, cfg, meta) if follow else {'skipped': '資料庫重建的那一次不跟著讀（編號重新算）', 'problems': []}
    if 'flow' in meta:
        meta['places'] = {'watched': watch.count, **against_places(run_dir, meta, where)}
        board = track.board
        live = {'started': track.started, 'finished': track.finished, 'error': track.error,
                'walked': board.finished[-1].walked if board and board.finished else None,
                'reads': board.reads if board else 0, 'read_first': board.read_first if board else None,
                'read_last': board.read_last if board else None,
                'sent_to_start': round(track.started - epoch(meta['flow']['steps']['送出'][0]), 2) if track.started else None,
                'read_lag': None if rebuilt else read_lags(events, track.seen, track.started), 'reminded': track.reminded, 'missed': track.missed}
        meta['tracking'] = track_report(run_dir, meta, live)
        meta['tracking']['live'].pop('walked', None)
        meta['tracking_web'] = against_web(run_dir, meta, {'started': page.started, 'finished': page.finished, 'error': page.error,
                                                           'slowest': round(page.slowest, 3), 'answer': page.answer, 'reminded': page.reminded})
        meta['status'] = {**status_report(run_dir, meta), 'live': {**against_asked(run_dir, meta, ask.asked, ask.error), 'error': ask.error} if ask else
                          {'skipped': '資料庫重建的那一次不問', 'asked': [], 'problems': [], 'error': ''}}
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
    follow = None if args.rebuild else Follow(cfg, eventdb.connect, start)     # 資料庫重建的那一次不跟著讀（編號重新算）
    frames = Frames()
    watch = Watch(Path(state['run_dir']), (where['state']['get'], where['moving']['get']), frames=frames)
    track = Track(cfg, Path(state['run_dir']) / 'tracking', S1_TASK)
    page = Page(Path(state['run_dir']), S1_TASK, args.talk or args.say, bool(args.talk))
    ask = None if args.rebuild else Ask(cfg, track, Path(state['run_dir']), S1_TASK)     # 資料庫重建的那一次不問：工作包的名字寫在被清掉的那一筆（待辦 #149）
    for thread in (follow, frames, watch, track, page, ask):
        if thread:
            thread.start()

    def rebuild() -> dict:
        wait('跟著跑的追蹤與網頁都讀到第一站「到站」', lambda: arrived(track, page), 600, every=0.2)
        return rebuild_db(state)
    result, error = {}, ''
    try:
        result = s1(state, rebuild if args.rebuild else None)
    except SystemExit as e:          # 劇本中途失敗：錄到的照樣留下來，方便查
        error = str(e)
    if follow:
        follow.finish()
    watch.finish()
    frames.finish()
    if ask:
        ask.finish()
    track.finish()
    page.finish()
    meta = record(state, result, error, follow, cfg, watch, where, track, page, ask)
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
    tr, tw = meta['tracking'], meta['tracking_web']
    if tr['problems']:
        fail(f'S1 錄好了，追蹤對不上（{state["run_dir"]} 的 meta.json 的 tracking）：{"；".join(tr["problems"][:10])}')
    if tw['problems']:
        fail(f'S1 錄好了，網頁的追蹤對不上（{state["run_dir"]} 的 meta.json 的 tracking_web）：{"；".join(tw["problems"][:10])}')
    st = meta['status']
    if st['problems'] or st['live']['problems']:
        fail(f'S1 錄好了，問現況對不上（{state["run_dir"]} 的 meta.json 的 status）：{"；".join((st["problems"] + st["live"]["problems"])[:10])}')
    worst = max(v[1] for v in tr['live']['lags'].values())
    web_worst = max(v[1] for v in tw['lags'].values())
    remind_worst = max(tr['live']['remind_lags'].values(), default=None)
    if args.rebuild:
        rb = meta['rebuilt']
        say(f'[PASS] S1（資料庫重建）錄好了：{state["run_dir"]}；第一站到站之後資料庫的容器連資料刪掉、重建：{rb["ready"] - rb["at"]:.1f} 秒接受連線、'
            f'{rb["reader"] - rb["at"]:.1f} 秒唯讀帳號建好（重建之前 {rb["before"]} 筆、之後 {rb["after"]} 筆，合起來 {rb["merged"]} 筆，照流程卡走到「{walked["at"]}」、'
            f'{len(walked["rounds"])} 站）；跟著跑的追蹤：讀不到 {len(tr["live"].get("missed") or [])} 次（都在重建的時候），「資料庫重建」說一次'
            f'（唯讀帳號建好之後 {tr["live"]["reset_lag"]} 秒），每一步最慢 {worst} 秒（重建之前的從唯讀帳號建好算），追到完成；重播與改紀錄的那幾次也一樣；'
            f'網頁：說讀不到 {(tw["blind"] or [0, 0, 0])[2]} 次（都在重建的時候），「資料庫重建」一則（{tw["reset_lag"]} 秒），每一步最慢 {web_worst} 秒，'
            f'每一次都跟存檔一樣、追到完成')
        return
    say(f'[PASS] S1 錄好了：{state["run_dir"]}；事件 {meta["events"]} 筆，工作包 {meta["end"]}，照流程卡走到「{walked["at"]}」、'
        f'{len(walked["rounds"])} 站；跟著讀 {read["rows"]} 筆（每秒讀一次、讀了 {read["polls"]} 次，一次最多讀到 {read["most"]} 筆，{read["paged"]} 次讀滿 {read["size"]} 筆接著讀；斷線重連 {read["restarts"]} 次）'
        f'跟整份匯出的一樣，照流程卡走的也一樣；從這一包的第一筆往後讀（{read["history"]["rows"]} 筆）也一樣；唯讀擋得住寫入與內部的資料表；'
        f'位置每秒錄了 {at["snapshots"]} 次、判了 {at["judged"]} 次（切換前後 {at["skipped"]} 次、車開始回報之前 {at["unseen"]} 次不判），每一段都跟流程卡走的對得上、'
        f'句子裡的點、路段、區域都在拓樸上、字照字典；追蹤：送出後 {tr["live"]["sent_to_start"]} 秒對到名字開始追，進度 {tr["live"]["progress"]} 則、'
        f'每一步從事件到進度最慢 {worst} 秒，完成說了一次，重播與中途重新開也一樣；提醒：列出來的 {len(tr["live"]["reminders"])} 個時機都點了、'
        f'各說一次（跟進度同一次讀，最慢 {remind_worst} 秒），重播、中途重新開也一樣，紀錄改成第一站到站之後取消的那一次：沒等到的各說一次、'
        f'取消的不說、過了才點的直接說幾點到；網頁跟著跑：每 {TRACK_POLL} 秒問一次、問了 {tw["polls"]} 次，'
        f'每一步從事件到網頁的狀態最慢 {web_worst} 秒、完成 {tw["done_lag"]} 秒、'
        + (f'用一般的話「{TALK_SAY}」（{args.talk}，從說到回覆完 {tw["reminded"].get("ask_ms")} ms；回覆：{tw["reminded"].get("reply")!r}，'
           f'接著：{tw["reminded"].get("note")!r}；再照手冊的每一節問：'
           + '｜'.join(f'「{a["said"]}」{a["ms"]} ms {a["reply"]!r}' for a in (tw['reminded'].get('asks') or []) + (tw['reminded'].get('look') or [])) + '）設的' if args.talk else
           f'用說的「{REMIND_SAY}」（{args.say}，{tw["reminded"].get("ask_ms")} ms 給「對嗎？」）設的' if args.say else '點的')
        + f'「{REMIND_AT}」提醒 {tw["remind_lag"]} 秒，每一次都跟存檔一樣；問現況：重播每一秒問車 {st["robots"]} 次、問那一包 {st["package"]} 次，'
        f'都跟同一秒的位置與追蹤一樣，跑的時候問了 {len(st["live"]["asked"])} 次（技能的腳本最慢 '
        f'{max((a["script_sec"] for a in st["live"]["asked"]), default=None)} 秒）都跟錄的一樣；資料區 {len(meta["appdata"])} 個檔')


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
        live = (meta.get('tracking') or {}).get('live')
        meta['tracking'] = track_report(run_dir, meta, {k: live.get(k) for k in ('started', 'finished', 'error', 'reads', 'read_first', 'read_last',
                                                                               'sent_to_start', 'read_lag', 'reminded', 'missed')} if live else None)
        old = (meta.get('status') or {}).get('live') or {}
        meta['status'] = status_report(run_dir, meta)
        if (run_dir / STATUS_ASKS).exists():           # 規則 9：跑的時候問的（Ask）重新比
            asked = [json.loads(x) for x in (run_dir / STATUS_ASKS).read_text(encoding='utf-8').splitlines() if x.strip()]
            meta['status']['live'] = {**against_asked(run_dir, meta, asked, old.get('error') or ''), 'error': old.get('error') or ''}
        if (run_dir / 'tracking_web').is_dir():
            web = meta.get('tracking_web') or {}
            meta['tracking_web'] = against_web(run_dir, meta, {'started': web.get('started'), 'finished': web.get('finished'),
                                                               'slowest': web.get('slowest_poll'), 'error': web.get('error'), 'answer': web.get('answer'),
                                                               'reminded': web.get('reminded')})
    (run_dir / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    bad = [f'{got["checked"]} 筆裡有對不上事件字典的（meta.json 的 dictionary）：字典沒有的 {got["unknown"]}、已移除的 {got["retired"]}、'
           f'欄位 {got["fields"]}'] if got['unknown'] or got['retired'] or got['fields'] else []
    bad += [f'照流程卡走對不上劇本（meta.json 的 flow）：{"；".join(meta["flow"]["problems"])}'] if meta.get('flow', {}).get('problems') else []
    bad += [f'位置對不上（meta.json 的 places）：{"；".join(meta["places"]["problems"])}'] if meta.get('places', {}).get('problems') else []
    bad += [f'追蹤對不上（meta.json 的 tracking）：{"；".join(meta["tracking"]["problems"][:10])}'] if meta.get('tracking', {}).get('problems') else []
    bad += [f'網頁的追蹤對不上（meta.json 的 tracking_web）：{"；".join(meta["tracking_web"]["problems"][:10])}'] \
        if meta.get('tracking_web', {}).get('problems') else []
    st = meta.get('status') or {}
    wrong = st.get('problems', []) + (st.get('live') or {}).get('problems', [])
    bad += [f'問現況對不上（meta.json 的 status）：{"；".join(wrong[:10])}'] if wrong else []
    if bad:
        fail(f'{run_dir}：' + '；'.join(bad))
    walked = f'；照流程卡走到「{meta["flow"]["at"]}」、{len(meta["flow"]["rounds"])} 站，都對上劇本（meta.json 的 flow）' if meta.get('flow') else ''
    where = (f'；位置 {meta["places"]["snapshots"]} 個時間點、判了 {meta["places"]["judged"]} 個都對得上（meta.json 的 places）'
             if meta.get('places') else '')
    where += (f'；追蹤重播進度 {meta["tracking"]["replay"]["progress"]} 則、每一步都對、完成說一次，中途重新開也一樣；提醒 '
              f'{len(meta["tracking"]["replay"]["reminders"])} 個各說一次（用說的設的也是、附上那一句，中途重新開也一樣），'
              f'紀錄改成取消的那一次沒等到的各說一次（meta.json 的 tracking）'
              if meta.get('tracking') else '')
    where += (f'；網頁跟著跑的 {meta["tracking_web"]["polls"]} 次狀態都跟存檔一樣、每一步最慢 '
              f'{max(v[1] for v in meta["tracking_web"]["lags"].values())} 秒（meta.json 的 tracking_web）' if meta.get('tracking_web') else '')
    where += (f'；問現況：重播每一秒問車 {st["robots"]} 次、問那一包 {st["package"]} 次（還沒開始追的 {st["before"]} 次也對不到、走完的 {st["done"]} 次），'
              f'都跟同一秒的位置與追蹤一樣' + (f'，跑的時候問的 {len(st["live"]["asked"])} 次也一樣' if st.get('live') else '') + '（meta.json 的 status）'
              if st else '')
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
    run.add_argument('--rebuild', action='store_true', help='第一站到站之後把資料庫的容器連資料刪掉、重建（〈st4d〉規則 4；這一次不跟著讀）')
    run.add_argument('--say', default='', metavar='模型', help='網頁跟著跑時用說的設提醒（〈st4r2〉規則 6）：網頁選這個模型、打一句要叫 AI 的、按「對」')
    run.add_argument('--talk', default='', metavar='模型', help='網頁跟著跑時用一般的話設提醒（〈說提醒〉規則 5）：打「第二站到了跟我說」（不打 /remind），AI 交辦、選技能；再按「對」')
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
