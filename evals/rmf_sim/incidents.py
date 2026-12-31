#!/usr/bin/env python3
"""讓評測自己的模擬車出事，錄調度系統真的記下的事件（框架討論紀錄第八十五次；原本是推來的事件第 2 段，推來的事件 2026-12-27 收起來，
錄好的照舊拿來重播定期檢查，doc/收起來的部分.md 第 4 節）。

調度系統一個檔都不改：起、關、登入、送工作包都用 sim.py 的；車用 bad_fleet.py——沿用調度系統自己的模擬車（fleet_sim.py），只在外面包一層
出事的方式，主機這邊照劇本把指令寫進紀錄資料夾的 logs/bad_fleet_cmd.jsonl。劇本、錄成功要看到的事件寫在 incidents.json（跑之前寫）；
要改調度系統的開關時照現場的人一樣在網頁「自動調度」改（只改這一套模擬）：每一個劇本先照 incidents.json 的 _現場（扮演現場的設定，第八十七次），
劇本自己的再蓋上去。多加的車只擺在真的會停車、不擋路的點（place）。

用法：
  python3 evals/rmf_sim/incidents.py list                    每一個劇本出什麼事、另外改的開關
  python3 evals/rmf_sim/incidents.py run offline [fault …]    起一套、跑、錄、關（all＝全部，一個一個跑）；--keep 跑完不關（只能一個）
  python3 evals/rmf_sim/incidents.py check [紀錄的資料夾 …]   照現在的規則、事件字典重新核對錄好的（預設最新的一次），寫回 meta.json
  python3 evals/rmf_sim/incidents.py checks [紀錄的資料夾 …]  定期檢查照錄好的每秒清單（api/live.jsonl）重播（第八十九次）：清單每一筆的出現、解除都說到、
                                                              不說兩次、只是告知的不說；開關全程關著、中途打開；中途重新開；用說的設的（SAID，讀錄好的事件 events.jsonl）
                                                              跟用點的設的說的一樣（第一百次，量法 4）；寫回 meta.json 的 checks（預設每一個劇本最新的、有錄清單的一次）
錄在 ~/cah_eval/rmf_sim/incidents/<時間>_<劇本>/：events.jsonl（全部的事件，唯讀帳號讀）、logs/bad_fleet.jsonl（車做了什麼、什麼時候）、
logs/bad_fleet_cmd.jsonl（劇本下的指令）、logs/deploy.log、logs/fleet.log、api/before/、api/end/（網頁讀得到的）、
api/live.jsonl（劇本跑的時候每 1 秒一份：要人處理的清單、資源監控、即時畫面最新的一幀；第八十九次起，定期檢查照它重播）、meta.json（劇本每一步、核對的結果 check）。
"""
from __future__ import annotations

import argparse
import bisect
import json
import shutil
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sim  # noqa: E402  起、關、登入、送工作包、讀事件（sim 把專案的根加進了 sys.path）
from agent_core.background import checks, track  # noqa: E402  定期檢查（checks 子指令照錄好的重播）、用說的設（track.Service.ask）

SPEC_FILE = HERE / 'incidents.json'
FOLDER = 'incidents'                                   # ~/cah_eval/rmf_sim/incidents/<時間>_<劇本>/
FLEET_FILE = HERE / 'bad_fleet.py'                    # 會出事的模擬車：複製進這一次紀錄的 logs/，容器裡從那裡跑（紀錄留著用的那一份；不寫進調度系統的原始碼）
FLEET_IN = f'{sim.LOGS}/bad_fleet.py'                # 容器裡看到的位置（logs/ 掛在容器的 sim.LOGS）
DOMAIN_DIR = sim.SKILLS / 'rmf_dispatch'               # 調度系統的領域資料夾（定期檢查的存檔照它的名字）
STORM = [f'st{n:02d}' for n in range(1, 5)]             # 風暴的 4 台（開機前加進這一套的車隊清單，sim.fleet_list）：部署的地圖不擋路的停車點放得下這麼多（place）
SITE_KEY = '_現場'                                     # incidents.json 裡扮演現場的設定：每一個劇本都先照它改「自動調度」
PARK_KINDS = ('PARKING', 'TEMP_PARKING', 'CHARGING_STATION', 'WORKSTATION')   # 真的會停車的點（路口、路上的點、排隊位不停）；照這個順序先挑
BAD = ('warn', 'error')
LIVE_PATHS = ('/api/interruptions', '/api/resources')  # 劇本跑的時候每 1 秒錄的網頁路由（加上即時畫面的一幀；sim.Watch）：定期檢查與之後的現況題照它重播
AFTER_SEC = 120                                        # 車斷線、風暴：恢復之後再看多久工作包有沒有結束（沒結束記觀察，observe_end）
# 量法 4（框架討論紀錄第一百次）：用說的設的跟用點的設的重播出來一樣——每一段都用得上、程式對得到一個的句子（低於、變了、太久沒動、記了某一種事件都有；
# 錄到的電量一直是 85，「低於 90」第一次看就說、車斷線那一段 tb1 記了警告：每一種都有說出來的，比得到）
SAID = ('tb1 電量低於 30 叫我', 'tb2 電量低於 90 叫我', '任何一台車電量低於 15 都要叫我', '工作包的狀態有變就說', '還沒做完的工作包太久沒動超過 1 分鐘就叫我',
        'tb1 一出錯誤就叫我', 'tb1 有警告的時候跟我說', 'tb2 有警告的時候跟我說')
CLICK_KEYS = ('kind', 'thing', 'which', 'field', 'below', 'every', 'minutes', 'level', 'to')      # 網頁「新增一項」送的那幾欄


def say(text: str) -> None:
    print(text, flush=True)


# ---------- 規則（incidents.json）：純邏輯，自我測試測這幾個 ----------

def load_spec(path: Path = SPEC_FILE) -> dict:
    return {k: v for k, v in json.loads(path.read_text(encoding='utf-8')).items() if not k.startswith('_')}


def site_switches(path: Path = SPEC_FILE) -> dict:
    """扮演現場的「自動調度」開關（incidents.json 的 _現場）：每一個劇本都一樣。"""
    return (json.loads(path.read_text(encoding='utf-8')).get(SITE_KEY) or {}).get('auto_dispatch') or {}


def switches(site: dict, sc: dict) -> dict:
    """這個劇本跑之前在網頁「自動調度」改的：現場的設定，劇本自己的（只為了讓那一種事發生）蓋上去。"""
    return {**site, **sc['auto_dispatch']}


def spec_problems(spec: dict, events: dict) -> list[str]:
    """規則本身寫錯的地方（跑之前就擋）：每一項都要有；core、chain 的代碼要在事件字典、現在的版本在用；core 的欄位要是那一種事件有的；
    each 要有一個欄位是 $muted。"""
    out = []
    for name, sc in spec.items():
        missing = [k for k in ('title', 'auto_dispatch', 'core', 'chain') if k not in sc]
        if missing:
            out.append(f'{name}：少了 {"、".join(missing)}')
            continue
        for item in sc['core']:
            ev = events.get(item.get('code'))
            if not ev or not ev.get('in_use'):
                out.append(f'{name}：core 的 {item.get("code")} 不在事件字典、或現在的版本沒有在用')
                continue
            out += [f'{name}：{item["code"]} 沒有欄位 {f}' for f in item.get('fields') or {} if f not in (ev.get('fields') or [])]
            if item.get('each') and '$muted' not in (item.get('fields') or {}).values():
                out.append(f'{name}：{item["code"]} 寫了 each，欄位裡要有一個是 $muted')
        out += [f'{name}：chain 的 {c} 不在事件字典' for alt in sc['chain'] for c in alt.split('|') if c not in events]
    return out


def epoch_of(ts: str) -> float:
    return datetime.fromisoformat(ts).timestamp()


def fits(row: dict, fields: dict, who: dict) -> bool:
    """一筆事件符不符合 fields：$fault 換成出事的那台、$robot 是劇本記下要看的那台（沒出事的劇本）、$muted 是停發的那幾台之一、$package 是欄位裡有那個工作包的編號
    （工作的編號是「工作包::輪::站::…」）。"""
    got = row.get('fields') or {}
    for key, want in fields.items():
        value = str(got.get(key, ''))
        if want == '$package':
            ok = bool(who.get('package')) and who['package'] in value
        elif want in ('$fault', '$robot'):
            ok = bool(who.get(want[1:])) and value == who[want[1:]]
        elif want == '$muted':
            ok = value in (who.get('muted') or [])
        else:
            ok = value == str(want)
        if not ok:
            return False
    return True


def core_check(rows: list[dict], core: list[dict], who: dict) -> dict:
    """照順序找 core 的每一項（每一項從上一項找到的那一筆之後找）→ {items: 每一項找到的（id、時間、幾筆）, problems: 沒找到的}。"""
    pos, items, problems = -1, [], []
    for item in core:
        code, fields = item['code'], item.get('fields') or {}
        hits = [(i, r) for i, r in enumerate(rows) if i > pos and r.get('code') == code and fits(r, fields, who)]
        if item.get('each'):
            key = next(k for k, v in fields.items() if v == '$muted')
            first = {}
            for i, r in hits:
                first.setdefault(str(r['fields'].get(key)), (i, r))
            muted = who.get('muted') or []
            missing = [x for x in muted if x not in first]
            got = sorted(first.values(), key=lambda p: p[0])
            span = round(epoch_of(got[-1][1]['ts']) - epoch_of(got[0][1]['ts']), 2) if got else None
            items.append({'code': code, 'count': len(got), 'first': got[0][1]['ts'] if got else None, 'span_sec': span})
            if not muted:
                problems.append(f'{code}：沒有停發的車（劇本沒走到出事那一步）')
            elif missing:
                problems.append(f'{code}：{"、".join(missing)} 沒有')
            elif item.get('within_sec') is not None and span > item['within_sec']:
                problems.append(f'{code}：第一筆到最後一筆 {span} 秒，超過 {item["within_sec"]} 秒')
            if got and not missing:
                pos = got[-1][0]
            continue
        need = item.get('min', 1)
        if len(hits) < need:
            problems.append(f'{code}（{json.dumps(fields, ensure_ascii=False)}）：要 {need} 筆，只有 {len(hits)} 筆')
            items.append({'code': code, 'count': len(hits)})
            continue
        i, r = hits[need - 1]
        pos = i
        items.append({'code': code, 'id': r['id'], 'at': r['ts'], 'count': len(hits)})
    return {'items': items, 'problems': problems}


def chain_report(rows: list[dict], chain: list[str], since: float) -> dict:
    """Excel〈組合〉那一列寫的鏈跟錄到的比（從出事那一刻起）：每一種第一次出現在哪、幾筆；出現的照寫的順序嗎；沒出現的。只比對，不算錄壞。"""
    after = [r for r in rows if epoch_of(r['ts']) >= since]
    steps = []
    for alt in chain:
        hits = [r for r in after if r.get('code') in alt.split('|')]
        steps.append({'want': alt, 'count': len(hits), **({'code': hits[0]['code'], 'id': hits[0]['id'], 'at': hits[0]['ts']} if hits else {})})
    present = [s for s in steps if s['count']]
    return {'steps': steps, 'missing': [s['want'] for s in steps if not s['count']],
            'in_order': all(a['id'] < b['id'] for a, b in zip(present, present[1:]))}


def others(rows: list[dict], sc: dict, since: float) -> dict:
    """出事之後錄到、規則沒寫到的 WARN、ERROR：代碼 → 幾筆（觀察：規則的鏈要不要補）。"""
    known = {c for alt in sc['chain'] for c in alt.split('|')} | {i['code'] for i in sc['core']}
    return dict(Counter(r['code'] for r in rows if epoch_of(r['ts']) >= since and r.get('level') in BAD and r['code'] not in known).most_common())


def injections(log_rows: list[dict]) -> list[dict]:
    """模擬車的紀錄裡出事的那幾筆（指令照做了的、擋下的授權、改回報 recovery、步驟失敗、停發時丟掉的完成回報），不含開始、結束與被拒的指令。"""
    return [r for r in log_rows if r.get('what') not in ('started', 'stopped', 'unreadable') and not r.get('refused')]


def report(rows: list[dict], log_rows: list[dict], sc: dict, who: dict, events: dict) -> dict:
    """一次錄好的 → 核對的結果：core（錄成功要看到的）、chain（跟規則寫的鏈比）、others（規則沒寫到的 WARN、ERROR）、
    dictionary（照事件字典核對）；problems 是 core 沒找到的與字典對不上的。出事那一刻＝模擬車第一筆出事的紀錄。"""
    hurt = injections(log_rows)
    since = hurt[0]['at'] if hurt else (epoch_of(rows[0]['ts']) if rows else 0.0)
    core = core_check(rows, sc['core'], who)
    dic = sim.against_dictionary(rows, events)
    problems = list(core['problems'])
    if not hurt and sc.get('injected', True):                       # injected 寫 false 的（自動調度自己做的那幾種）不叫車出事
        problems.append('模擬車沒有出事的紀錄（logs/bad_fleet.jsonl）')
    problems += [f'事件字典沒有 {c}（{n} 筆）' for c, n in dic['unknown'].items()] + [f'已移除的代碼 {c}（{n} 筆）' for c, n in dic['retired'].items()]
    problems += [f'{c} 有字典沒寫的欄位 {"、".join(f)}' for c, f in dic['fields'].items()]
    return {'since': round(since, 3), 'injections': hurt, 'core': core,
            'chain': chain_report(rows, sc['chain'], since), 'others': others(rows, sc, since),
            'dictionary': dic, 'problems': problems}


def traffic_zones(geojson: dict) -> list[tuple[int, set[str]]]:
    """拓譜圖的交通管制區 → [(容量, 區裡的點)]（Polygon、object_type 是 TRAFFIC_ZONE；容量沒寫的當 1）。"""
    return [(int(f['properties'].get('capacity') or 1), {str(x) for x in f['properties'].get('node_list') or []})
            for f in geojson.get('features') or [] if f['properties'].get('object_type') == 'TRAFFIC_ZONE']


def place(stations: list[str], kinds: dict, adj: dict, n: int, zones: list[tuple[int, set[str]]]) -> tuple[list[str], list[str]]:
    """n 台車的出發點與兩站：出發點的第一個與兩站照 sim.pick（跟 S1 同一套）；其他的只擺在真的會停車、不擋路的點（第八十七次：以前照編號往下排，
    車擺到路口、擠進交通管制區，記下的「超過容量」「閒車擋路」是擺出來的）——走得到也走得回、種類是 PARK_KINDS、路網的盡頭（只連一個點：
    不在別台要走的路上）、不是那兩站；照種類（停車位先）再照編號挑；交通管制區裡的車不超過容量，有那兩站的那一區留一個位置給做工作包的車。
    放不下就停，不擠到路口或路上。"""
    start, stops = sim.pick(stations, kinds, adj)
    near = {}
    for a, nbrs in adj.items():
        for b in nbrs:
            near.setdefault(a, set()).add(b)
            near.setdefault(b, set()).add(a)
    room = [[cap - (1 if nodes & set(stops) else 0), nodes] for cap, nodes in zones]

    def take(spot: str) -> bool:
        mine = [z for z in room if spot in z[1]]
        if any(z[0] <= 0 for z in mine):
            return False
        for z in mine:
            z[0] -= 1
        return True
    take(start)
    rest = sorted((s for s in sim.round_trip(adj) if kinds.get(s) in PARK_KINDS and len(near.get(s, ())) == 1 and s not in stops and s != start),
                  key=lambda s: (PARK_KINDS.index(kinds[s]), not s.isdigit(), int(s) if s.isdigit() else 0, s))
    starts = [start]
    for spot in rest:
        if len(starts) == n:
            break
        if take(spot):
            starts.append(spot)
    if len(starts) < n:
        sim.fail(f'不擋路的停車點不夠 {n} 台車放（只有 {len(starts)} 個：{"、".join(starts)}）')
    return starts, stops


# ---------- 跑的時候 ----------

class Feed:
    """跑的時候照編號往後讀事件（唯讀帳號，跟 sim.package_end 一樣用 psql）：讀到的都留著；wait 等到第 n 筆符合的。"""

    def __init__(self) -> None:
        self.rows, self.last = [], 0

    def poll(self) -> None:
        out = sim.psql(f'SELECT row_to_json(e) FROM (SELECT * FROM analytics.events WHERE id > {self.last} ORDER BY id) e', reader=True, check=False)
        for line in out.stdout.splitlines():
            if line.strip():
                row = json.loads(line)
                self.rows.append(row)
                self.last = max(self.last, row['id'])

    def wait(self, what: str, code: str, timeout: float, since: int = 0, n: int = 1, who: dict | None = None, **fields) -> dict:
        end = time.monotonic() + timeout
        while True:
            self.poll()
            hits = [r for r in self.rows if r['id'] > since and r['code'] == code and fits(r, fields, who or {})]
            if len(hits) >= n:
                return hits[n - 1]
            if time.monotonic() > end:
                sim.fail(f'等「{what}」（{code}）超過 {timeout:.0f} 秒')
            time.sleep(0.5)


class Run:
    """一次劇本：起好的這一套、車、站、送的工作包、每一步（steps）。"""

    def __init__(self, state: dict, name: str) -> None:
        self.state, self.name, self.dir = state, name, Path(state['run_dir'])
        self.sc, self.steps, self.feed, self.who = load_spec()[name], [], Feed(), {}
        self.switches = switches(site_switches(), self.sc)

    def note(self, what: str, **detail) -> None:
        self.steps.append({'at': sim.now(), 'what': what, **detail})
        say(f'  {what} {json.dumps(detail, ensure_ascii=False) if detail else ""}')

    def tell(self, *cmds: dict) -> None:
        """寫給模擬車的指令（一次寫完，車每 0.1 秒讀新的那幾行）。"""
        with open(self.dir / 'logs' / 'bad_fleet_cmd.jsonl', 'a', encoding='utf-8') as f:
            f.write(''.join(json.dumps({**c, 'sent': round(time.time(), 3)}, ensure_ascii=False) + '\n' for c in cmds))
        self.note('叫模擬車出事' if cmds[0]['do'] not in ('unmute', 'answer_auth', 'unfreeze', 'reset') else '叫模擬車恢復',
                  robots=[c['robot'] for c in cmds], do=cmds[0]['do'])

    def setup(self, extra: list[str]) -> None:
        """名冊（robots.yaml 的；extra 是開機前多加進車隊清單的，sim.cmd_up 的 extra_robots）→ 網頁「自動調度」改現場的設定加這個劇本要的開關 → 模擬車開始回報、
        等每一台在線閒著 → 存一份網頁讀得到的（api/before）。"""
        src = sim.ROOT / 'src' / self.state['src']
        scenario, map_file = sim.deploy_map((src / 'src' / sim.DEPLOY / 'scripts' / 'rmf_deploy.sh').read_text(encoding='utf-8'))
        self.robots = sim.roster_ids((src / 'src' / 'fih_rmf_maps' / 'maps' / scenario / 'robots.yaml').read_text(encoding='utf-8'))[:2] + extra
        self.map_id = sim.get('/api/map_info').get('map_id') or sim.fail('GET /api/map_info 沒有 map_id')
        geo = json.loads((src / 'src' / 'fih_rmf_maps' / 'maps' / scenario / map_file).read_text(encoding='utf-8'))
        kinds, adj = sim.site_graph(geo)
        self.starts, self.stops = place([str(s.get('id')) for s in sim.get('/api/stations').get('stations') or []], kinds, adj, len(self.robots),
                                        traffic_zones(geo))
        admin = sim.login('admin01', 'admin')
        status, payload, _ = sim.http('POST', '/api/roster/from_robots_yaml', cookie=admin)
        self.note('名冊從 robots.yaml 帶入（admin01）', status=status)
        if status != 200:
            sim.fail(f'名冊帶入失敗：HTTP {status} {str(payload)[:200]}')
        if self.switches:
            self.switch(self.switches, '網頁「自動調度」改開關（admin01；現場的設定加這個劇本的）')
        shutil.copy2(FLEET_FILE, self.dir / 'logs' / FLEET_FILE.name)   # 不用 docker cp：開機前多掛了車隊清單時 docker cp 會失敗（唯讀的掛載）
        cars = ','.join(f'{rid}:{at}' for rid, at in zip(self.robots, self.starts))
        logs = sim.LOGS
        fleet = (f'source /opt/ros/jazzy/setup.bash && source {sim.BUILD}/install/setup.bash && exec python3 {FLEET_IN} '
                 f'--fleet-dir {sim.WS}/src/{sim.FLEET}/load --map {sim.WS}/src/fih_rmf_maps/maps/{scenario}/{map_file} --robots {cars} '
                 f'--stats {logs}/fleet_stats.json --commands {logs}/bad_fleet_cmd.jsonl --log {logs}/bad_fleet.jsonl > {logs}/fleet.log 2>&1')
        (self.dir / 'logs' / 'bad_fleet_cmd.jsonl').touch()
        sim.sh(['docker', 'exec', '-d', *sim.as_me(), sim.SIM, 'bash', '-c', fleet])
        self.note('模擬車開始回報（評測自己的會出事的模擬車）', robots=dict(zip(self.robots, self.starts)), stops=self.stops)
        for rid in self.robots:
            sim.wait(f'{rid} 在線、閒著', lambda r=rid: sim.robot_ready(r), 120)
        sim.snapshot(self.dir, 'before')

    def switch(self, values: dict, what: str) -> None:
        """扮演現場的人在網頁「自動調度」改開關與門檻（admin01，只改這一套模擬）：要回 200；各部分最慢約 5 秒讀到新的值。"""
        status, payload, _ = sim.http('PUT', '/api/auto_dispatch', {'values': values}, cookie=sim.login('admin01', 'admin'))
        self.note(what, values=values, status=status)
        if status != 200:
            sim.fail(f'改自動調度失敗：HTTP {status} {str(payload)[:300]}')
        time.sleep(6)

    def send(self, candidates: list[str], rounds: int = 1) -> str:
        """送一個兩站的工作包（operator01）；rounds 大於 1 是循環幾輪（平台格式的 repeat.count）。"""
        operator = sim.login('operator01', 'operator')
        doc = sim.platform_doc(self.map_id, self.stops, candidates[0])
        doc.update(task=f'評測 {self.name}：兩站' + (f'、{rounds} 輪' if rounds > 1 else ''), x_candidate_robots=candidates,
                   **({'repeat': {'count': rounds}} if rounds > 1 else {}))
        status, payload, _ = sim.http('POST', '/api/work_packages', doc, cookie=operator)
        self.note('送出工作包（operator01）', package=doc['work_package_id'], stops=self.stops, candidates=candidates, status=status)
        if status != 200 or not sim.sent(payload):
            sim.fail(f'工作包沒被收下：HTTP {status} {str(payload)[:300]}')
        self.who['package'] = doc['work_package_id']
        return doc['work_package_id']

    def press(self, path: str, body: dict, what: str) -> None:
        """扮演在網頁按處置的人（operator01）：要回 202。"""
        status, payload, _ = sim.http('POST', path, body, cookie=sim.login('operator01', 'operator'))
        self.note(what, body=body, status=status)
        if status != 202:
            sim.fail(f'{what}沒被收下：HTTP {status} {str(payload)[:300]}')


def s_offline(run: Run) -> None:
    a = run.robots[0]
    run.who['fault'] = a
    pkg = run.send([a])
    got = run.feed.wait(f'{a} 接下第一站', 'DST_TASK_CONFIRMED', 120, robot=a, station=run.stops[0])
    time.sleep(2)
    run.tell({'robot': a, 'do': 'mute'})
    run.feed.wait(f'{a} 從狀態表除名', 'DST_ROBOT_EVICTED', 150, since=got['id'], robot=a)
    time.sleep(10)
    run.tell({'robot': a, 'do': 'unmute'})
    observe_end(run, pkg)


def observe_end(run: Run, pkg: str) -> None:
    """恢復之後再看 AFTER_SEC 秒工作包有沒有結束：要人處理的（例：前方受阻的停車告警）不會逾時往下走；自動調度 K 關著時（出廠），離線時做完、
    完成回報掉了的那一站也一直等（第八十七次查到，現場的設定打開 K）。沒結束記觀察，不算劇本錯（要看到的是 core 那幾筆）。"""
    end = time.monotonic() + AFTER_SEC
    while not (code := sim.package_end(pkg, 0)) and time.monotonic() < end:
        time.sleep(2)
    run.note('工作包結束' if code else f'恢復之後 {AFTER_SEC} 秒工作包還沒結束（觀察）', code=code)


def s_fault(run: Run) -> None:
    pkg = run.send(run.robots[:2])
    got = run.feed.wait('有車接下第一站', 'DST_TASK_CONFIRMED', 120, station=run.stops[0])
    x = got['fields']['robot']
    run.who['fault'] = x
    time.sleep(2)
    run.tell({'robot': x, 'do': 'fail'})
    run.feed.wait('換車重做', 'ORC_FAULT_RESTART', 90, since=got['id'], who=run.who, package='$package')
    run.feed.wait('工作包做完', 'ORC_PACKAGE_DONE', 300, since=got['id'], who=run.who, package='$package')
    run.tell({'robot': x, 'do': 'reset'})
    run.feed.wait(f'{x} 現場復位', 'RSM_FAULT_RESET', 60, since=got['id'], robot=x)
    run.note('工作包結束', code='ORC_PACKAGE_DONE', package=pkg)


def s_step_skip(run: Run) -> None:
    a = run.robots[0]
    run.who['fault'] = a
    run.tell({'robot': a, 'do': 'fail_step', 'times': 2})
    pkg = run.send([a])
    paused = run.feed.wait('工作包暫停', 'ORC_PACKAGE_PAUSED', 300, who=run.who, package='$package')
    time.sleep(3)
    run.press(f'/api/work_packages/{pkg}/resolve', {'decision': 'skip', 'station_id': paused['fields']['station_id'], 'reason': '評測：略過此站'},
              '網頁按略過（暫停中的處置）')
    run.feed.wait('工作包做完', 'ORC_PACKAGE_DONE', 300, since=paused['id'], who=run.who, package='$package')
    run.note('工作包結束', code='ORC_PACKAGE_DONE', package=pkg)


def auth_then(run: Run, decision: str, code: str) -> None:
    """車收到授權都不回 → 逾時兩次 → 網頁按略過此站或重送此站（執行中的處置）→ 等那一筆 → 車恢復 → 做完。"""
    a = run.robots[0]
    run.who['fault'] = a
    run.tell({'robot': a, 'do': 'ignore_auth'})
    pkg = run.send([a])
    late = run.feed.wait(f'{a} 授權逾時兩次', 'DST_AUTH_TIMEOUT', 150, n=2, robot=a)
    run.press(f'/api/work_packages/{pkg}/station', {'decision': decision, 'station': run.stops[0], 'reason': f'評測：{decision}'},
              '網頁按' + ('略過此站' if decision == 'skip' else '重送此站') + '（執行中的處置）')
    run.feed.wait(code, code, 90, since=late['id'], who=run.who, package='$package')
    run.tell({'robot': a, 'do': 'answer_auth'})
    run.feed.wait('工作包做完', 'ORC_PACKAGE_DONE', 300, since=late['id'], who=run.who, package='$package')
    run.note('工作包結束', code='ORC_PACKAGE_DONE', package=pkg)


def s_overtime(run: Run) -> None:
    a = run.robots[0]
    run.who['fault'] = a
    pkg = run.send([a])
    got = run.feed.wait(f'{a} 接下第一站', 'DST_TASK_CONFIRMED', 120, robot=a, station=run.stops[0])
    time.sleep(1)
    run.tell({'robot': a, 'do': 'freeze'})
    run.feed.wait('做太久轉暫停', 'ORC_OVERTIME_PAUSED', 120, since=got['id'], who=run.who, package='$package')
    run.feed.wait(f'對 {a} 送取消', 'DST_OVERTIME_CANCEL', 30, since=got['id'], robot=a)
    time.sleep(5)
    run.tell({'robot': a, 'do': 'unfreeze'})
    run.note('工作包停在暫停（等人處置）', package=pkg)


def s_storm(run: Run) -> None:
    run.who['muted'] = STORM
    run.tell(*({'robot': rid, 'do': 'mute'} for rid in STORM))
    first = run.feed.wait('第一台離線', 'REG_ROBOT_OFFLINE', 30, who=run.who, robot='$muted')
    for rid in STORM:
        run.feed.wait(f'{rid} 離線', 'REG_ROBOT_OFFLINE', 30, since=first['id'] - 1, robot=rid)
    run.send(STORM)
    for rid in STORM:
        run.feed.wait(f'{rid} 從狀態表除名', 'DST_ROBOT_EVICTED', 150, since=first['id'], robot=rid)
    time.sleep(5)
    run.tell(*({'robot': rid, 'do': 'unmute'} for rid in STORM))
    for rid in STORM:
        run.feed.wait(f'{rid} 回來', 'REG_ROBOT_STATUS', 60, since=first['id'], robot=rid, prev='OFFLINE')
    observe_end(run, run.who['package'])


def s_charge(run: Run) -> None:
    """自動調度 D：車都閒著之後才打開（門檻 90，模擬車的電量一直是 85）→ 第一張去充電的工作包，車接下之後失效 → 那一張收掉 → 現場復位 → 再開一張、做完。"""
    run.switch(run.sc['auto_dispatch_mid'], '網頁「自動調度」打開自動充電（扮演現場的人中途打開）')
    first = run.feed.wait('調度系統自己開去充電的工作包', 'ORC_AUTO_CHARGE', 120)
    x = first['fields']['robot']
    run.who['fault'] = x
    got = run.feed.wait(f'{x} 接下去充電那一站', 'DST_TASK_CONFIRMED', 60, since=first['id'], robot=x)
    time.sleep(1)
    run.tell({'robot': x, 'do': 'fail'})
    run.feed.wait('車失效：自己開的工作包收掉', 'ORC_FAULT_DROPPED', 60, since=got['id'], robot=x)
    time.sleep(3)
    run.tell({'robot': x, 'do': 'reset'})
    reset = run.feed.wait(f'{x} 現場復位', 'RSM_FAULT_RESET', 60, since=got['id'], robot=x)
    again = run.feed.wait(f'{x} 再開一張去充電的工作包', 'ORC_AUTO_CHARGE', 120, since=reset['id'], robot=x)
    run.who['package'] = again['fields']['package']
    run.feed.wait('去充電的工作包做完', 'ORC_PACKAGE_DONE', 300, since=again['id'], who=run.who, package='$package')
    run.note('工作包結束', code='ORC_PACKAGE_DONE', package=run.who['package'])


def s_idle_return(run: Run) -> None:
    """自動調度 C：送一個兩站的工作包、做完 → 車停在最後一站閒著超過待命容忍時間 → 調度系統自己開回待命區的工作包、做完。"""
    x = run.robots[0]
    pkg = run.send([x])
    done = run.feed.wait('送的工作包做完', 'ORC_PACKAGE_DONE', 300, who=run.who, package='$package')
    run.note('送的工作包做完', code='ORC_PACKAGE_DONE', package=pkg)
    back = run.feed.wait(f'{x} 閒著太久：調度系統自己開回待命區的工作包', 'ORC_IDLE_RETURN', 120, since=done['id'], robot=x)
    run.who.update(robot=x, package=back['fields']['package'], sent=pkg)
    run.feed.wait('回待命區的工作包做完', 'ORC_PACKAGE_DONE', 300, since=back['id'], who=run.who, package='$package')
    run.note('工作包結束', code='ORC_PACKAGE_DONE', package=run.who['package'])


def s_cycle_charge(run: Run) -> None:
    """自動調度 E：循環兩輪的工作包 → 第 1 輪做完，同一包裡多派一筆去充電站 → 到了之後門檻調回 30（充夠了）→ 第 2 輪、做完。"""
    pkg = run.send([run.robots[0]], rounds=2)
    run.feed.wait('第 1 輪做完、先不派下一輪', 'ORC_CYCLE_HOLD', 300, who=run.who, package='$package')
    run.feed.wait('同一包裡多派一筆去充電站', 'ORC_CYCLE_CHARGE', 120, who=run.who, package='$package')
    arrived = run.feed.wait('到了充電站', 'ORC_CYCLE_CHARGE_DONE', 180, who=run.who, package='$package')
    run.switch(run.sc['auto_dispatch_mid'], '網頁「自動調度」把充電門檻調回來（扮演現場的人：充夠了）')
    run.feed.wait('接著派第 2 輪', 'ORC_CYCLE_RESUME', 60, since=arrived['id'], who=run.who, package='$package')
    run.feed.wait('工作包做完', 'ORC_PACKAGE_DONE', 300, since=arrived['id'], who=run.who, package='$package')
    run.note('工作包結束', code='ORC_PACKAGE_DONE', package=pkg)


SCENARIOS = {'offline': (s_offline, []), 'fault': (s_fault, []), 'step_skip': (s_step_skip, []),
             'auth_skip': (lambda r: auth_then(r, 'skip', 'ORC_STATION_SKIPPED'), []),
             'auth_resend': (lambda r: auth_then(r, 'resend', 'ORC_STATION_RESENT'), []),
             'overtime': (s_overtime, []), 'storm': (s_storm, STORM),
             'charge': (s_charge, []), 'idle_return': (s_idle_return, []), 'cycle_charge': (s_cycle_charge, [])}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]


def check_dir(run_dir: Path) -> dict:
    """照現在的規則、事件字典重新核對一次錄好的（不用 docker），寫回 meta.json 的 check。"""
    meta = json.loads((run_dir / 'meta.json').read_text(encoding='utf-8'))
    sc = load_spec()[meta['scenario']]
    meta['check'] = report(read_jsonl(run_dir / 'events.jsonl'), read_jsonl(run_dir / 'logs' / 'bad_fleet.jsonl'), sc, meta.get('who') or {},
                           sim.dictionary_events())
    (run_dir / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    return meta


def record(run: Run, error: str) -> dict:
    """錄下來：先停模擬車（寫統計），全部的事件、部署的輸出、網頁讀得到的（api/end），寫 meta.json，再照規則核對。"""
    sim.sh(['docker', 'exec', *sim.as_me(), sim.SIM, 'pkill', '-TERM', '-f', FLEET_IN], check=False)
    time.sleep(1.5)
    rows = sim.psql('SELECT row_to_json(e) FROM (SELECT * FROM analytics.events ORDER BY id) e', reader=True, check=False)
    (run.dir / 'events.jsonl').write_text(rows.stdout, encoding='utf-8')
    logs = sim.sh(['docker', 'logs', sim.SIM], check=False)
    (run.dir / 'logs' / 'deploy.log').write_text(logs.stdout + logs.stderr, encoding='utf-8')
    sim.snapshot(run.dir, 'end')
    codes = Counter(json.loads(x)['code'] for x in rows.stdout.splitlines() if x.strip())
    meta = {'scenario': run.name, 'title': run.sc['title'], 'error': error, 'repo_head': sim.git('rev-parse', '--short=9', 'HEAD'),
            'src': run.state['src'], 'image': run.state['image'], 'domain': sim.DOMAIN, 'started': run.state['started'], 'recorded': sim.now(),
            'robots': dict(zip(getattr(run, 'robots', []), getattr(run, 'starts', []))), 'stops': getattr(run, 'stops', []), 'who': run.who,
            'auto_dispatch': run.switches, 'steps': run.steps, 'events': sum(codes.values()), 'codes': dict(codes.most_common()),
            'live': {'paths': list(LIVE_PATHS) + ['/api/ws'], 'every': 1.0, 'rows': getattr(run, 'live', 0)}}
    (run.dir / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    return check_dir(run.dir)


def summary(meta: dict, run_dir: Path) -> str:
    ck = meta['check']
    head = '[ERROR]' if meta['error'] or ck['problems'] else '[PASS]'
    return (f'{head} {meta["scenario"]}（{meta["title"]}）：{run_dir}；事件 {meta["events"]} 筆；'
            + (f'劇本停在：{meta["error"]}；' if meta['error'] else '')
            + (f'沒對上：{"；".join(ck["problems"])}；' if ck['problems'] else '要看到的都看到了；')
            + f'規則寫的鏈：{"照順序" if ck["chain"]["in_order"] else "順序不一樣"}，沒出現 {"、".join(ck["chain"]["missing"]) or "（都有）"}；'
            + f'規則沒寫到的 WARN、ERROR：{json.dumps(ck["others"], ensure_ascii=False)}')


def before_of(run_dir: Path) -> dict:
    """劇本開始前錄的那幾份（api/before/<路由>.json：地圖的點與名字這種跑的時候不變的）→ {路由: 那一份}。"""
    return {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in sorted((run_dir / 'api' / 'before').glob('*.json'))}


def live_fetch(live: list[dict], now: list[float], before: dict | None = None):
    """錄到的每秒那一份 → 定期檢查的 fetch(view)：照查法的來源（get／stream 的最後一段：interruptions、resources、ws）給時鐘之前（含）最新的那一份；
    每秒沒錄的來源（例：名稱表讀的 topology）用開始前錄的那一份（before_of；跑的時候不變，真的系統每次讀到的也是它）；還沒錄到、那一次不是 200、
    兩邊都沒錄的照實說讀不到。"""
    times = [x['at'] for x in live]

    def fetch(view):
        k = bisect.bisect_right(times, now[0]) - 1
        if k < 0:
            return None, '還沒有錄到'
        route = str(view.get('get') or view.get('stream') or '').rstrip('/').rsplit('/', 1)[-1]
        got = live[k].get(route) if route in live[k] else (before or {}).get(route)
        if got is None:
            return None, f'沒有錄 {route}'
        return (got['body'], None) if got.get('status') == 200 else (None, f'HTTP {got.get("status")}：{str(got.get("body"))[:120]}')
    return fetch


class ReplayEvents:
    """錄好的事件（events.jsonl）→ 定期檢查「記了某一種事件」讀的（checks.Checks 的 events 的 source：latest、upto、after，跟 walker.Source 一樣）：
    只看得到時鐘之前（含）記下的。"""

    def __init__(self, rows: list[dict], now: list[float]):
        self.rows, self.now = sorted(rows, key=lambda r: r['id']), now

    def _seen(self) -> list[dict]:
        return [r for r in self.rows if epoch_of(r['ts']) <= self.now[0]]

    def latest(self) -> int:
        seen = self._seen()
        return seen[-1]['id'] if seen else 0

    def upto(self, ident: int) -> dict | None:
        got = [r for r in self._seen() if r['id'] <= ident]
        return {'id': got[-1]['id'], 'ts': got[-1]['ts']} if got else None

    def after(self, last: int) -> tuple[list[dict], int]:
        got = [r for r in self._seen() if r['id'] > last]
        return got, (got[-1]['id'] if got else last)


def event_source(rows: list[dict] | None, now: list[float]) -> dict | None:
    """checks.Checks 的 events（跟網頁背景的 track.checks_from 一樣照讀法檔與資料地圖〈事件〉的關係，讀的換成錄好的事件）；沒有錄事件是 None。"""
    if rows is None:
        return None
    parts, _ = sim.walker.setup(str(sim.SKILLS), sim.api_common.service_files(str(sim.SKILLS))['rmf'])
    return {'source': ReplayEvents(rows, now), 'links': sim.flowcards.related(parts['flow'], parts['maps'])[0], 'words': parts['events']}


def replay_checks(live: list[dict], on_at: float | None = None, restart_at: float | None = None, mine: tuple = (), events: list[dict] | None = None,
                  before: dict | None = None) -> dict:
    """定期檢查（agent_core/background/checks.py，第八十九次）照錄好的每秒清單重播，不用 docker、不叫 AI：假的時鐘每秒一圈，從錄到的第一份的前 1 秒
    到最後一份之後 60 秒；讀到的是時鐘之前（含）最新的那一份（live_fetch）。on_at：開關第幾秒才打開（None＝一開始就開著，-1＝全程關著）；
    restart_at：第幾秒重新開（同一個存檔建一個新的）；mine：重播之前先加的你加的幾項（checks.Checks.add 的那一份；在第一份錄到的那一秒加，名單讀得到）；
    events：錄好的事件（events.jsonl；記了某一種事件那一種讀它，event_source）；before：開始前錄的那幾份（before_of；名稱表照它）。
    → {checks, every, base（第一次讀到的那一份是幾點錄的）, first（重播從幾點開始）}。"""
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]['rmf']
    first, end = live[0]['at'], live[-1]['at']
    now, times = [first - 1], [x['at'] for x in live]
    on = (lambda: False) if on_at == -1 else (lambda: on_at is None or now[0] - first >= on_at)
    base, ev = None, event_source(events, now)
    with tempfile.TemporaryDirectory(prefix='checks_replay_') as tmp:
        def make():
            return checks.Checks(svc, 'http://replay', str(Path(tmp) / 'checks' / DOMAIN_DIR.name), fetch=live_fetch(live, now, before), on=on, clock=lambda: now[0],
                                 events=ev)
        c = make()
        now[0] = first
        for sp in mine:
            got = c.add(sp)
            if not got['ok']:
                raise ValueError(got['error'])
        now[0] = first - 1
        while now[0] <= end + 60:
            if restart_at is not None and abs(now[0] - first - restart_at) < 0.5:
                c = make()
            c.tick()
            if base is None and not c.state['items'][c.items[0]['name']]['first']:
                base = times[bisect.bisect_right(times, now[0]) - 1]
            now[0] += 1
    return {'checks': c, 'every': c.items[0]['every'], 'base': base, 'first': first}


def said_specs(live: list[dict], events: list[dict] | None, sentences: tuple = SAID, before: dict | None = None) -> tuple[list[dict], list[str]]:
    """量法 4（框架討論紀錄第一百次）用說的設：在錄到的第一份那一秒，每一句交給背景監看的那一支（track.Service.ask：程式對到一個條件的才收，叫了 AI 的算沒過），
    按「對」存的那幾份（checks.Checks.add，多存說的那一句）→ ([存的], [對不上的地方])。"""
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]['rmf']
    now, problems = [live[0]['at']], []
    refuse = {'pick': None, 'none': False, 'reason': '', 'model': '', 'ms': 0, 'error': '（量法 4）程式要自己對到、不叫 AI', 'system': '', 'user': '', 'raw': ''}
    with tempfile.TemporaryDirectory(prefix='checks_said_') as tmp:
        c = checks.Checks(svc, 'http://replay', str(Path(tmp) / 'checks' / DOMAIN_DIR.name), fetch=live_fetch(live, now, before), clock=lambda: now[0],
                          events=event_source(events, now))
        bg = track.Service([], str(Path(tmp) / 'jobs'), checks=[c])
        for said in sentences:
            card = bg.ask(said, lambda text, lines, unused: dict(refuse), lambda text: None)
            pick = card.get('pick') or {}
            if card.get('by') != '程式' or not str(pick.get('id', '')).startswith(track.CHECK_ID):
                problems.append(f'「{said}」程式沒有對到一個條件（{card.get("need") or card.get("none") or pick.get("text")}）')
                continue
            got = bg.remind(pick['id'], pick['key'], card['ask'])
            if 'added' not in got:
                problems.append(f'「{said}」按了「對」沒有加：{got.get("problem")}')
        return [dict(sp) for sp in c.added], problems


def said_vs_clicked(live: list[dict], events: list[dict] | None, sentences: tuple = SAID, before: dict | None = None) -> dict:
    """量法 4：用說的設的（said_specs）跟用點的設的（同樣的那幾欄，網頁「新增一項」送的）各重播一次 → {said（存的那幾份）, lines（用說的那一次對話裡你加的說的）,
    problems：說的則數、時間、字（拿掉最後一行「你說：…」）不一樣，或用說的沒有附上那一句}。"""
    said, problems = said_specs(live, events, sentences, before)
    clicked = [{k: sp[k] for k in CLICK_KEYS} for sp in said]
    mine = {sp['name'] for sp in said}
    a = [ln for ln in replay_checks(live, mine=tuple(said), events=events, before=before)['checks'].state['lines'] if ln['check'] in mine]
    b = [ln for ln in replay_checks(live, mine=tuple(clicked), events=events, before=before)['checks'].state['lines'] if ln['check'] in mine]
    yours = {sp['name']: f'\n你說：「{sp["said"]}」' for sp in said}
    if any(not ln['text'].endswith(yours[ln['check']]) for ln in a):
        problems.append('用說的設的說的時候沒有附上那一句')
    plain = [(ln['check'], ln['at'], ln['text'].removesuffix(yours[ln['check']])) for ln in a]
    if plain != [(ln['check'], ln['at'], ln['text']) for ln in b]:
        problems.append(f'用說的 {len(a)} 則、用點的 {len(b)} 則：則數、時間或字不一樣')
    return {'said': said, 'lines': a, 'problems': problems}


def live_lists(live: list[dict], item: dict) -> list[tuple[float, dict]]:
    """錄到的每秒那一份 → [(幾點錄的, {key: 那一筆})]：照定期檢查那一項的 skip 拿掉不算的；只留錄到 200、清單算得出來的那幾份。"""
    out = []
    for x in live:
        got = x.get('interruptions') or {}
        if got.get('status') == 200 and (got.get('body') or {}).get('available'):
            out.append((x['at'], {r['key']: r for r in got['body'].get('items') or [] if not any(checks._hit(r, cond) for cond in item['skip'])}))
    return out


def checks_check(live: list[dict], got: dict) -> tuple[list[str], list[str]]:
    """量法 B′（第九十次改寫，B 是第八十九次之二寫在動程式之前的）：錄到的清單在第一次讀到之後，列了一個週期以上的每一個出現、解除都說到、最晚週期＋1 秒；
    同一筆不說兩次；只是告知的（等級 info）不說。列不到一個週期（兩次讀之間就變回去，定期看本來就看不到）的不算沒過，另外列成觀察。
    → (對不上的地方, 觀察)。"""
    c, every, out, short = got['checks'], got['every'], [], []
    item = c.items[0]
    hms = lambda t: f'{datetime.fromtimestamp(t):%H:%M:%S}'                     # noqa: E731
    said = [(ln['at'], kind, key) for ln in c.state['lines'] if ln['check'] == item['name'] for kind in ('new', 'gone') for key in ln[kind]]
    lists = live_lists(live, item)
    seq = [(t, k) for t, k in lists if got['base'] is not None and t >= got['base']]
    changes = []
    for (_, before), (t, k) in zip(seq, seq[1:]):
        changes += [(t, 'new', key) for key in k if key not in before] + [(t, 'gone', key) for key in before if key not in k]
    missed = [(t, kind, key) for t, kind, key in changes if not any(s[1] == kind and s[2] == key and t <= s[0] <= t + every + 1 for s in said)]
    paired = set()
    for n, (t, kind, key) in enumerate(missed):
        back = next((m for m in missed[n + 1:] if m[2] == key and m[1] != kind and m[0] - t < every), None)
        if back is None or (t, kind, key) in paired:
            if (t, kind, key) not in paired:
                out.append(f'沒說到：{key} {"出現" if kind == "new" else "解除"} {hms(t)}')
            continue
        paired.add(back)
        short.append(f'{key} {"只列了" if kind == "new" else "中間不在清單上"} {back[0] - t:.0f} 秒（{hms(t)}～{hms(back[0])}），每 {every:g} 秒讀一次看不到')
    state = {}
    for _, kind, key in said:
        if state.get(key) == kind:
            out.append(f'說了兩次：{key} {"出現" if kind == "new" else "解除"}')
        state[key] = kind
    info = {r['key'] for x in live for r in ((x.get('interruptions') or {}).get('body') or {}).get('items') or [] if isinstance(r, dict) and r.get('level') == 'info'}
    out += [f'只是告知的說了：{sorted(info & {key for _, _, key in said})}'] if info & {key for _, _, key in said} else []
    return out, short


def cmd_list(_args) -> None:
    site = site_switches()
    say(f'每一個劇本先照現場的設定改「自動調度」：{json.dumps(site, ensure_ascii=False) if site else "沒有（照出廠）"}')
    for name, sc in load_spec().items():
        say(f'{name}：{sc["title"]}（這個劇本另外改的開關 {json.dumps(sc["auto_dispatch"], ensure_ascii=False) if sc["auto_dispatch"] else "沒有"}'
            + (f'；跑到一半再改 {json.dumps(sc["auto_dispatch_mid"], ensure_ascii=False)}' if sc.get('auto_dispatch_mid') else '') + '）')


def cmd_run(args) -> None:
    names = list(SCENARIOS) if args.names == ['all'] else args.names
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        sim.fail(f'沒有這個劇本：{"、".join(unknown)}（有 {"、".join(SCENARIOS)}）')
    if args.keep and len(names) > 1:
        sim.fail('--keep 只能跑一個劇本')
    problems = spec_problems(load_spec(), sim.dictionary_events())
    if problems:
        sim.fail('規則寫錯了（incidents.json）：' + '；'.join(problems))
    failed = []
    for name in names:
        say(f'== {name}')
        state = sim.cmd_up(args, folder=FOLDER, suffix='_' + name, extra_robots=tuple(SCENARIOS[name][1]))
        run, error, live = Run(state, name), '', ()
        try:
            run.setup(SCENARIOS[name][1])
            frames = sim.Frames()
            live = (sim.Watch(run.dir, LIVE_PATHS, 1.0, frames=frames), frames)
            for t in live:
                t.start()
            SCENARIOS[name][0](run)
        except SystemExit as e:                    # 劇本中途停了：錄到的照樣留下來，方便查
            error = str(e)
        for t in live:
            t.finish()
        run.live = live[0].count if live else 0
        meta = record(run, error)
        if not args.keep:
            sim.cmd_down(args)
        line = summary(meta, run.dir)
        say(line)
        if line.startswith('[ERROR]'):
            failed.append(name)
    if failed:
        sim.fail(f'沒錄成的劇本：{"、".join(failed)}（看各自的 meta.json）')


def cmd_check(args) -> None:
    dirs = [Path(d) for d in args.runs]
    if not dirs:
        found = sorted((sim.ROOT / FOLDER).glob('*/meta.json'))
        if not found:
            sim.fail(f'{sim.ROOT / FOLDER} 還沒有錄好的')
        dirs = [found[-1].parent]
    for d in dirs:
        say(summary(check_dir(d), d))


def cmd_checks(args) -> None:
    dirs = [Path(d) for d in args.runs] or latest_each()
    if not dirs:
        sim.fail(f'{sim.ROOT / FOLDER} 還沒有錄了清單（api/live.jsonl）的')
    for d in dirs:
        live = read_jsonl(d / 'api' / 'live.jsonl')
        if not live:
            say(f'[ERROR] {d.name}：沒有錄清單')
            continue
        before = before_of(d)
        got = replay_checks(live, before=before)
        problems, short = checks_check(live, got)                       # short：列不到一個週期的（觀察，不算沒過）
        lines = [(ln['check'], ln['new'], ln['gone']) for ln in got['checks'].state['lines']]
        span = live[-1]['at'] - got['first']
        off = replay_checks(live, on_at=-1, before=before)                                # 量法 D：全程關著、中途打開
        if [(ln['check'], ln['new'], ln['gone']) for ln in off['checks'].state['lines']] != lines or any(ln['shown'] for ln in off['checks'].state['lines']):
            problems.append('全程關著：對話裡有出，或寫的跟開著的不一樣')
        mid = replay_checks(live, on_at=round(span / 2), before=before)
        flip = [ln for ln in mid['checks'].state['lines'] if ln['check'] == '']
        early = [ln for ln in mid['checks'].state['lines'] if ln['check'] and ln['at'] < mid['first'] + round(span / 2)]
        n_new, n_gone = sum(len(ln['new']) for ln in early), sum(len(ln['gone']) for ln in early)
        want = f'新的 {n_new} 件、解除 {n_gone} 件' if early else '沒有變化'
        if len(flip) != 1 or want not in flip[0]['text'] or any(ln['shown'] for ln in early):
            problems.append(f'中途打開：{[ln["text"] for ln in flip]}（應該說一次「{want}」、之前的不補發）')
        first_new = next((ln['at'] for ln in got['checks'].state['lines'] if ln['new']), None)
        restart_at = (first_new - got['first'] + 3) if first_new else round(span / 2)
        again = replay_checks(live, restart_at=restart_at, before=before)                 # 量法 E：中途重新開（存檔還在）
        if [(ln['check'], ln['new'], ln['gone']) for ln in again['checks'].state['lines']] != lines:
            problems.append(f'重新開（第 {restart_at:.0f} 秒）之後寫的跟沒重新開的不一樣')
        said = [ln for ln in got['checks'].state['lines'] if ln['check']]
        events = read_jsonl(d / 'events.jsonl') if (d / 'events.jsonl').exists() else None
        spoken = said_vs_clicked(live, events, before=before)                             # 量法 4（第一百次）：用說的設的跟用點的設的一樣
        problems += spoken['problems']
        say(f'{"[ERROR]" if problems else "[PASS]"} {d.name}：清單錄了 {len(live)} 份；對話裡 {len(said)} 則（出現 {sum(len(ln["new"]) for ln in said)}、解除 {sum(len(ln["gone"]) for ln in said)}）'
            + f'；用說的設的 {len(spoken["said"])} 項說了 {len(spoken["lines"])} 則'
            + (f'；對不上：{"；".join(problems)}' if problems else '；都說到、不重複、只是告知的不說，關著、中途打開、重新開都對，用說的跟用點的一樣')
            + (f'；觀察 {len(short)} 筆（列不到一個週期）' if short else ''))
        for ln in said + spoken['lines']:
            say('  ' + ln['text'].replace('\n', '\n  '))
        for x in short:
            say(f'  觀察：{x}')
        meta = d / 'meta.json'
        if meta.exists():
            m = json.loads(meta.read_text(encoding='utf-8'))
            m['checks'] = {'at': sim.now(), 'problems': problems, 'observed': short, 'lines': [ln['text'] for ln in said],
                           'said': {'rules': [sp['name'] for sp in spoken['said']], 'lines': [ln['text'] for ln in spoken['lines']]},
                           'restart_at': restart_at, 'on_at': round(span / 2)}
            meta.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8')


def latest_each() -> list[Path]:
    """每一個劇本最新錄的、有錄清單（api/live.jsonl）的那一次（checks 預設重播的那幾段）。"""
    out = []
    for name in SCENARIOS:
        found = sorted((sim.ROOT / FOLDER).glob(f'*_{name}/api/live.jsonl'))
        if found:
            out.append(found[-1].parent.parent)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='每一個劇本').set_defaults(func=cmd_list)
    run = sub.add_parser('run', help='起一套、跑劇本、錄下來、關')
    run.add_argument('names', nargs='+', help='劇本的名字（all＝全部）')
    run.add_argument('--keep', action='store_true', help='跑完不關（只能一個劇本）')
    run.set_defaults(func=cmd_run)
    check = sub.add_parser('check', help='照現在的規則重新核對錄好的')
    check.add_argument('runs', nargs='*', help='紀錄的資料夾（預設最新的一次）')
    check.set_defaults(func=cmd_check)
    again = sub.add_parser('checks', help='定期檢查照錄好的每秒清單重播')
    again.add_argument('runs', nargs='*', help='紀錄的資料夾（預設每一個劇本最新的、有錄清單的一次）')
    again.set_defaults(func=cmd_checks)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
