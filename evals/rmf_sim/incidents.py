#!/usr/bin/env python3
"""推來的事件第 2 段（框架討論紀錄第八十五次）：讓評測自己的模擬車出事，錄調度系統真的記下的事件。

調度系統一個檔都不改：起、關、登入、送工作包都用 sim.py 的；車用 bad_fleet.py——沿用調度系統自己的模擬車（fleet_sim.py），只在外面包一層
出事的方式，主機這邊照劇本把指令寫進紀錄資料夾的 logs/bad_fleet_cmd.jsonl。劇本、錄成功要看到的事件寫在 incidents.json（跑之前寫）；
要改調度系統的開關時照現場的人一樣在網頁「自動調度」改（只改這一套模擬）：每一個劇本先照 incidents.json 的 _現場（扮演現場的設定，第八十七次），
劇本自己的再蓋上去。多加的車只擺在真的會停車、不擋路的點（place）。

用法：
  python3 evals/rmf_sim/incidents.py list                    每一個劇本出什麼事、對 Excel〈組合〉的哪一列
  python3 evals/rmf_sim/incidents.py run offline [fault …]    起一套、跑、錄、關（all＝全部，一個一個跑）；--keep 跑完不關（只能一個）
  python3 evals/rmf_sim/incidents.py check [紀錄的資料夾 …]   照現在的規則、事件字典、推來的事件表重新核對錄好的（預設最新的一次），寫回 meta.json
  python3 evals/rmf_sim/incidents.py watch [紀錄的資料夾 …]   推來的事件監看照錄好的重播（不用 docker、不叫 AI；預設每一個劇本最新的一次）：
                                                              合成幾件、每一件有哪幾筆、為什麼合在一起、怎麼結束；不漏不重複、通知的時間；--on-at 秒＝開關晚幾秒才打開；寫回 meta.json
  python3 evals/rmf_sim/incidents.py checks [紀錄的資料夾 …]  定期檢查照錄好的每秒清單（api/live.jsonl）重播，推來的事件監看一起（第八十九次）：清單每一筆的出現、解除都說到、
                                                              不說兩次、只是告知的不說；推來的一件在清單上沒有它的東西之後收起來、跟不接清單比早幾秒；開關全程關著、中途打開；
                                                              中途重新開；寫回 meta.json 的 checks（預設每一個劇本最新的、有錄清單的一次）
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
from agent_core.common.config import PUSHED_NAME  # noqa: E402
from agent_core.common.xlsx import read as read_xlsx  # noqa: E402
from agent_core.background import checks, watch  # noqa: E402  推來的事件監看、定期檢查（watch、checks 子指令照錄好的重播）
from agent_core.retrieval import pushtable, walker  # noqa: E402  推來的事件表：每一筆 WARN、ERROR 對到哪一列

SPEC_FILE = HERE / 'incidents.json'
FOLDER = 'incidents'                                   # ~/cah_eval/rmf_sim/incidents/<時間>_<劇本>/
FLEET_FILE = HERE / 'bad_fleet.py'                    # 會出事的模擬車：複製進這一次紀錄的 logs/，容器裡從那裡跑（紀錄留著用的那一份；不寫進調度系統的原始碼）
FLEET_IN = f'{sim.LOGS}/bad_fleet.py'                # 容器裡看到的位置（logs/ 掛在容器的 sim.LOGS）
DOMAIN_DIR = sim.SKILLS / 'rmf_dispatch'               # 推來的事件表（PUSHED.xlsx）在調度系統的領域資料夾
COMBO_SHEET = '組合（測試的重點）'                       # 推來的事件表裡〈組合〉那一張：規則的 combo 要是它的一列
STORM = [f'st{n:02d}' for n in range(1, 5)]             # 風暴的 4 台（開機前加進這一套的車隊清單，sim.fleet_list）：部署的地圖不擋路的停車點放得下這麼多（place）
SITE_KEY = '_現場'                                     # incidents.json 裡扮演現場的設定：每一個劇本都先照它改「自動調度」
PARK_KINDS = ('PARKING', 'TEMP_PARKING', 'CHARGING_STATION', 'WORKSTATION')   # 真的會停車的點（路口、路上的點、排隊位不停）；照這個順序先挑
BAD = ('warn', 'error')
LIVE_PATHS = ('/api/interruptions', '/api/resources')  # 劇本跑的時候每 1 秒錄的網頁路由（加上即時畫面的一幀；sim.Watch）：定期檢查與之後的現況題照它重播
AFTER_SEC = 120                                        # 車斷線、風暴：恢復之後再看多久工作包有沒有結束（沒結束記觀察，observe_end）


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


def combos(folder: Path = DOMAIN_DIR) -> list[str]:
    """推來的事件表〈組合〉那一張的第一欄（表頭不算）；讀不到時是空的。"""
    try:
        rows = read_xlsx(str(folder / PUSHED_NAME)).get(COMBO_SHEET) or []
    except (OSError, ValueError):
        return []
    return [str(r[0]).strip() for r in rows[1:] if r and str(r[0]).strip()]


def spec_problems(spec: dict, events: dict, combo_names: list[str]) -> list[str]:
    """規則本身寫錯的地方（跑之前就擋）：每一項都要有；core、chain 的代碼要在事件字典、現在的版本在用；core 的欄位要是那一種事件有的；
    each 要有一個欄位是 $muted；combo 要是〈組合〉的一列。"""
    out = []
    for name, sc in spec.items():
        missing = [k for k in ('title', 'combo', 'auto_dispatch', 'core', 'chain') if k not in sc]
        if missing:
            out.append(f'{name}：少了 {"、".join(missing)}')
            continue
        if sc['combo'] not in combo_names:
            out.append(f'{name}：推來的事件表〈{COMBO_SHEET}〉沒有「{sc["combo"]}」')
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
    """一筆事件符不符合 fields：$fault 換成出事的那台、$muted 是停發的那幾台之一、$package 是欄位裡有那個工作包的編號（工作的編號是「工作包::輪::站::…」）。"""
    got = row.get('fields') or {}
    for key, want in fields.items():
        value = str(got.get(key, ''))
        if want == '$package':
            ok = bool(who.get('package')) and who['package'] in value
        elif want == '$fault':
            ok = value == who.get('fault')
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
    """出事之後錄到、規則沒寫到的 WARN、ERROR：代碼 → 幾筆（觀察：Excel〈組合〉要不要補）。"""
    known = {c for alt in sc['chain'] for c in alt.split('|')} | {i['code'] for i in sc['core']}
    return dict(Counter(r['code'] for r in rows if epoch_of(r['ts']) >= since and r.get('level') in BAD and r['code'] not in known).most_common())


def classify(rows: list[dict], table: dict | None) -> dict:
    """每一筆 WARN、ERROR 照推來的事件表分（pushtable.match，第 3 段監看要用的同一個判法）→ 代碼：{level, count, rows: {列（否的標出來）: 筆數},
    unmatched: 代碼在表上、條件都不合的筆數, unlisted: 不在表上的筆數}。"""
    listed = {r['code'] for r in (table or {}).get('rows', [])}
    out = {}
    for r in rows:
        if r.get('level') not in BAD:
            continue
        e = out.setdefault(r['code'], {'level': r['level'], 'count': 0, 'rows': {}, 'unmatched': 0, 'unlisted': 0})
        e['count'] += 1
        hit = pushtable.match(table, r['code'], r.get('fields') or {})
        if hit:
            key = f"第 {hit['n']} 列" + ('' if hit['on'] else '（否）')
            e['rows'][key] = e['rows'].get(key, 0) + 1
        elif r['code'] in listed:
            e['unmatched'] += 1
        else:
            e['unlisted'] += 1
    return out


def injections(log_rows: list[dict]) -> list[dict]:
    """模擬車的紀錄裡出事的那幾筆（指令照做了的、擋下的授權、改回報 recovery、步驟失敗、停發時丟掉的完成回報），不含開始、結束與被拒的指令。"""
    return [r for r in log_rows if r.get('what') not in ('started', 'stopped', 'unreadable') and not r.get('refused')]


def report(rows: list[dict], log_rows: list[dict], sc: dict, who: dict, table: dict | None, events: dict) -> dict:
    """一次錄好的 → 核對的結果：core（錄成功要看到的）、chain（跟 Excel〈組合〉比）、others（規則沒寫到的 WARN、ERROR）、pushed（照推來的事件表分）、
    dictionary（照事件字典核對）；problems 是 core 沒找到的與字典對不上的。出事那一刻＝模擬車第一筆出事的紀錄。"""
    hurt = injections(log_rows)
    since = hurt[0]['at'] if hurt else (epoch_of(rows[0]['ts']) if rows else 0.0)
    core = core_check(rows, sc['core'], who)
    dic = sim.against_dictionary(rows, events)
    after = [r for r in rows if epoch_of(r['ts']) >= since]
    problems = list(core['problems'])
    if not hurt:
        problems.append('模擬車沒有出事的紀錄（logs/bad_fleet.jsonl）')
    problems += [f'事件字典沒有 {c}（{n} 筆）' for c, n in dic['unknown'].items()] + [f'已移除的代碼 {c}（{n} 筆）' for c, n in dic['retired'].items()]
    problems += [f'{c} 有字典沒寫的欄位 {"、".join(f)}' for c, f in dic['fields'].items()]
    return {'since': round(since, 3), 'injections': hurt, 'core': core,
            'chain': chain_report(rows, sc['chain'], since), 'others': others(rows, sc, since), 'pushed': classify(after, table),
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
            status, payload, _ = sim.http('PUT', '/api/auto_dispatch', {'values': self.switches}, cookie=admin)
            self.note('網頁「自動調度」改開關（admin01；現場的設定加這個劇本的）', values=self.switches, status=status)
            if status != 200:
                sim.fail(f'改自動調度失敗：HTTP {status} {str(payload)[:300]}')
            time.sleep(6)                               # 各部分最慢約 5 秒讀到新的值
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

    def send(self, candidates: list[str]) -> str:
        operator = sim.login('operator01', 'operator')
        doc = sim.platform_doc(self.map_id, self.stops, candidates[0])
        doc.update(task=f'評測 {self.name}：兩站', x_candidate_robots=candidates)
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


SCENARIOS = {'offline': (s_offline, []), 'fault': (s_fault, []), 'step_skip': (s_step_skip, []),
             'auth_skip': (lambda r: auth_then(r, 'skip', 'ORC_STATION_SKIPPED'), []),
             'auth_resend': (lambda r: auth_then(r, 'resend', 'ORC_STATION_RESENT'), []),
             'overtime': (s_overtime, []), 'storm': (s_storm, STORM)}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]


def table() -> dict | None:
    return pushtable.load(str(DOMAIN_DIR))


def check_dir(run_dir: Path) -> dict:
    """照現在的規則、事件字典、推來的事件表重新核對一次錄好的（不用 docker），寫回 meta.json 的 check。"""
    meta = json.loads((run_dir / 'meta.json').read_text(encoding='utf-8'))
    sc = load_spec()[meta['scenario']]
    meta['check'] = report(read_jsonl(run_dir / 'events.jsonl'), read_jsonl(run_dir / 'logs' / 'bad_fleet.jsonl'), sc, meta.get('who') or {},
                           table(), sim.dictionary_events())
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
    meta = {'scenario': run.name, 'title': run.sc['title'], 'combo': run.sc['combo'], 'error': error, 'repo_head': sim.git('rev-parse', '--short=9', 'HEAD'),
            'src': run.state['src'], 'image': run.state['image'], 'domain': sim.DOMAIN, 'started': run.state['started'], 'recorded': sim.now(),
            'robots': dict(zip(getattr(run, 'robots', []), getattr(run, 'starts', []))), 'stops': getattr(run, 'stops', []), 'who': run.who,
            'auto_dispatch': run.switches, 'steps': run.steps, 'events': sum(codes.values()), 'codes': dict(codes.most_common()),
            'live': {'paths': list(LIVE_PATHS) + ['/api/ws'], 'every': 1.0, 'rows': getattr(run, 'live', 0)}}
    (run.dir / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    return check_dir(run.dir)


def summary(meta: dict, run_dir: Path) -> str:
    ck = meta['check']
    pushed = ck['pushed']
    rows = sum(sum(e['rows'].values()) for e in pushed.values())
    ask = sum(n for e in pushed.values() for k, n in e['rows'].items() if '否' not in k)
    head = '[ERROR]' if meta['error'] or ck['problems'] else '[PASS]'
    return (f'{head} {meta["scenario"]}（{meta["title"]}）：{run_dir}；事件 {meta["events"]} 筆；'
            + (f'劇本停在：{meta["error"]}；' if meta['error'] else '')
            + (f'沒對上：{"；".join(ck["problems"])}；' if ck['problems'] else '要看到的都看到了；')
            + f'Excel〈組合〉的鏈：{"照順序" if ck["chain"]["in_order"] else "順序不一樣"}，沒出現 {"、".join(ck["chain"]["missing"]) or "（都有）"}；'
            + f'規則沒寫到的 WARN、ERROR：{json.dumps(ck["others"], ensure_ascii=False)}；'
            + f'出事之後的 WARN、ERROR 對推來的事件表：對到列 {rows} 筆（要問 AI {ask}）、代碼在表上條件不合 {sum(e["unmatched"] for e in pushed.values())}、'
              f'不在表上 {sum(e["unlisted"] for e in pushed.values())}')


def replay(rows: list[dict], on_at: float | None = None, each=None, nums: dict | None = None) -> dict:
    """推來的事件監看（agent_core/background/watch.py，第八十八次）照錄好的事件重播，不用 docker、不叫 AI：假的時鐘每秒一圈，從第一筆的前 1 秒
    到最後一筆之後 quiet＋60 秒（收起來的都收完）；假的資料庫照編號放出（寫進去的時間到了才看得到，前面的還沒到、後面的也看不到）。
    內容照現在的（推來的事件表、資料地圖、事件字典、流程卡）。on_at：開關第幾秒才打開（None＝一開始就開著）。each(監看, 那一秒)：每一圈之後叫
    （交給 AI 寫的評測 incident_ai.py 拿排出來的那幾次）。nums：監看的數字（同 watch.Watch；沒給的照 config，評測拿來寫明自動問 AI 幾件）。
    → {watch（重播完的那一個）, notices（每一件：[(第幾版, 幾點)]）}。"""
    parts, bad = walker.setup(str(sim.SKILLS), str(DOMAIN_DIR / 'rmf.service.json'))
    if not parts:
        raise ValueError('；'.join(bad))
    first, end = epoch_of(rows[0]['ts']), epoch_of(rows[-1]['ts'])
    now = [first - 1]

    class Source:                                       # 跟 walker.Source 一樣的三個讀法
        @staticmethod
        def latest():
            return 0

        @staticmethod
        def upto(ident):
            got = [r for r in rows if r['id'] <= ident]
            return {'id': got[-1]['id'], 'ts': got[-1]['ts']} if got else None

        @staticmethod
        def after(last):
            got = []
            for r in rows:
                if r['id'] <= last:
                    continue
                if epoch_of(r['ts']) > now[0]:
                    break
                got.append(r)
            return got, (got[-1]['id'] if got else last)
    notices = {}
    with tempfile.TemporaryDirectory(prefix='watch_replay_') as tmp:
        w = watch.Watch(str(DOMAIN_DIR), tmp, Source(), parts, on=lambda: on_at is None or now[0] - first >= on_at, clock=lambda: now[0], nums=nums)
        while now[0] <= end + w.nums['quiet'] + 60:
            w.tick()
            if each is not None:
                each(w, now[0])
            for i in w.state['incidents']:
                if i['version'] and notices.get(i['id'], [(0, 0)])[-1][0] != i['version']:
                    notices.setdefault(i['id'], []).append((i['version'], i['told_at']))
            now[0] += 1
    return {'watch': w, 'notices': notices}


def watch_check(rows: list[dict], got: dict) -> list[str]:
    """重播的核對（第八十八次寫在動程式之前的量法 A、C）：對到表的 WARN、ERROR 每一筆只在一件裡出現一次、表上「是」的都在某一件裡；
    開的時候開關開著的每一件：第一則在程式看到第一筆之後 wait～wait＋1 秒、兩則之間至少 update 秒、結束與收起來的最後一則是結束的樣子。→ 對不上的地方。"""
    w, out = got['watch'], []
    hit = {r['id']: pushtable.match(w.table, r['code'], r.get('fields') or {}) for r in rows if str(r.get('level', '')).upper() in pushtable.LEVELS}
    seen = Counter(s['id'] for i in w.state['incidents'] if i['status'] != watch.MERGED for s in i['rows'])
    twice = sorted(k for k, n in seen.items() if n > 1)
    lost = sorted(k for k, h in hit.items() if h is not None and h['on'] and k not in seen)
    out += ([f'算了兩次的紀錄：{twice}'] if twice else []) + ([f'表上「是」、沒進任何一件的紀錄：{lost}'] if lost else [])
    for i in w.state['incidents']:
        ns = got['notices'].get(i['id'], [])
        if i['status'] == watch.MERGED or not i['shown']:
            continue
        gaps = [b[1] - a[1] for a, b in zip(ns, ns[1:])]
        if not ns or not w.nums['wait'] <= ns[0][1] - i['seen'] <= w.nums['wait'] + 1:
            out.append(f'{i["id"]}：第一則' + (f'在看到第一筆之後 {ns[0][1] - i["seen"]:.0f} 秒' if ns else '沒有出'))
        elif min(gaps, default=w.nums['update']) < w.nums['update']:
            out.append(f'{i["id"]}：兩則只隔 {min(gaps):.0f} 秒')
        elif i['status'] != watch.OPEN and i['told']['status'] != i['status']:
            out.append(f'{i["id"]}：{i["status"]} 的那一則沒有出')
    return out


def live_fetch(live: list[dict], now: list[float]):
    """錄到的每秒那一份 → 定期檢查的 fetch(view)：照查法的來源（get／stream 的最後一段：interruptions、resources、ws）給時鐘之前（含）最新的那一份
    （還沒錄到、那一次不是 200、沒錄的來源——例：名稱表——照實說讀不到）。"""
    times = [x['at'] for x in live]

    def fetch(view):
        k = bisect.bisect_right(times, now[0]) - 1
        if k < 0:
            return None, '還沒有錄到'
        route = str(view.get('get') or view.get('stream') or '').rstrip('/').rsplit('/', 1)[-1]
        if route not in live[k]:
            return None, f'沒有錄 {route}'
        got = live[k][route] or {}
        return (got['body'], None) if got.get('status') == 200 else (None, f'HTTP {got.get("status")}：{str(got.get("body"))[:120]}')
    return fetch


def replay_checks(rows: list[dict], live: list[dict], linked: bool = True, on_at: float | None = None, restart_at: float | None = None,
                  mine: tuple = (), each=None, nums: dict | None = None) -> dict:
    """定期檢查（agent_core/background/checks.py，第八十九次）照錄好的每秒清單重播，推來的事件監看照錄好的事件一起（跟 replay 一樣的假時鐘與假資料庫；
    同一圈先定期檢查、再監看，跟 track.Service 一樣）。linked：監看接上定期檢查的清單（#185）與「系統推來時馬上看一次」（③b 後半），跟 Service 一樣；False＝都不接，拿來比；
    on_at：定期檢查的開關第幾秒才打開（None＝一開始就開著，-1＝全程關著）；restart_at：第幾秒重新開（同一個存檔建一個新的）；
    mine：重播之前先加的你加的幾項（checks.Checks.add 的那一份；在第一份錄到的那一秒加，名單讀得到）；each(監看, 那一秒)：每一圈監看讀完之後叫（同 replay）；nums：監看的數字（同 replay）。
    → {checks, watch, ended（每一件結束、收起來的時間）, every, wait, base（第一次讀到的那一份是幾點錄的）, first（重播從幾點開始）}。"""
    parts, bad = walker.setup(str(sim.SKILLS), str(DOMAIN_DIR / 'rmf.service.json'))
    if not parts:
        raise ValueError('；'.join(bad))
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]['rmf']
    first = min(epoch_of(rows[0]['ts']), live[0]['at'])
    end = max(epoch_of(rows[-1]['ts']), live[-1]['at'])
    now, times = [first - 1], [x['at'] for x in live]

    class Source:
        @staticmethod
        def latest():
            return 0

        @staticmethod
        def upto(ident):
            got = [r for r in rows if r['id'] <= ident]
            return {'id': got[-1]['id'], 'ts': got[-1]['ts']} if got else None

        @staticmethod
        def after(last):
            got = [r for r in rows if r['id'] > last and epoch_of(r['ts']) <= now[0]]
            return got, (got[-1]['id'] if got else last)
    on = (lambda: False) if on_at == -1 else (lambda: on_at is None or now[0] - first >= on_at)
    ended, base = {}, None
    with tempfile.TemporaryDirectory(prefix='checks_replay_') as tmp:
        w = watch.Watch(str(DOMAIN_DIR), str(Path(tmp) / 'pushed'), Source(), parts, on=lambda: True, clock=lambda: now[0], nums=nums)

        def make():
            c = checks.Checks(svc, 'http://replay', str(Path(tmp) / 'checks' / DOMAIN_DIR.name), fetch=live_fetch(live, now), on=on, clock=lambda: now[0])
            if linked:
                w.listed, w.wake, c.name = c.listed, c.wake, w.name_of
            return c
        c = make()
        now[0] = live[0]['at']
        for sp in mine:
            got = c.add(sp)
            if not got['ok']:
                raise ValueError(got['error'])
        now[0] = first - 1
        while now[0] <= end + w.nums['quiet'] + 60:
            if restart_at is not None and abs(now[0] - first - restart_at) < 0.5:
                c = make()
            c.tick()
            if base is None and not c.state['items'][c.items[0]['name']]['first']:
                base = times[bisect.bisect_right(times, now[0]) - 1]
            w.tick()
            if each is not None:
                each(w, now[0])
            for i in w.state['incidents']:
                if i['status'] in (watch.ENDED, watch.CLOSED) and i['id'] not in ended:
                    ended[i['id']] = now[0]
            now[0] += 1
    return {'checks': c, 'watch': w, 'ended': ended, 'every': c.items[0]['every'], 'wait': w.nums['wait'], 'base': base, 'first': first}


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
    同一筆不說兩次；只是告知的（等級 info）不說。列不到一個週期（兩次讀之間就變回去，定期看本來就看不到）的不算沒過，另外列成觀察，
    附推來的事件那邊有沒有一件說到同一個東西、而且有一筆在它前後一個週期內。→ (對不上的地方, 觀察)。"""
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
    w, paired = got['watch'], set()
    for n, (t, kind, key) in enumerate(missed):
        back = next((m for m in missed[n + 1:] if m[2] == key and m[1] != kind and m[0] - t < every), None)
        if back is None or (t, kind, key) in paired:
            if (t, kind, key) not in paired:
                out.append(f'沒說到：{key} {"出現" if kind == "new" else "解除"} {hms(t)}')
            continue
        paired.add(back)
        r = next(k[key] for _, k in lists if key in k)
        things = [[n_, str(r[f])] for n_, f in item['objects'].items() if r.get(f)]
        hit = next((i for i in w.state['incidents'] if i['status'] != watch.MERGED and any(th in i['things'] for th in things)
                    and any(t - every <= s['t'] <= back[0] + every for s in i['rows'])), None)
        short.append(f'{key} {"只列了" if kind == "new" else "中間不在清單上"} {back[0] - t:.0f} 秒（{hms(t)}～{hms(back[0])}），每 {every:g} 秒讀一次看不到；'
                     + (f'推來的事件有說到「{w.render(hit)["title"]}」' if hit else '推來的事件也沒有說到'))
    state = {}
    for _, kind, key in said:
        if state.get(key) == kind:
            out.append(f'說了兩次：{key} {"出現" if kind == "new" else "解除"}')
        state[key] = kind
    info = {r['key'] for x in live for r in ((x.get('interruptions') or {}).get('body') or {}).get('items') or [] if isinstance(r, dict) and r.get('level') == 'info'}
    out += [f'只是告知的說了：{sorted(info & {key for _, _, key in said})}'] if info & {key for _, _, key in said} else []
    return out, short


def ending_check(live: list[dict], got: dict, old: dict) -> tuple[list[str], list[dict]]:
    """量法 C′（第八十九次，C 量了車斷線那一段之後改的）：推來的一件說到的東西在清單上出現過、後來都不在了 → 結束最晚在 max(清單沒有它之後下一次讀, 最後一筆)
    ＋merge＋1 秒；結束之後 merge 秒內不再開一件說到同一個東西的（同一個故事不拆成兩件）。old：不接清單的那一次（比每一件早幾秒）。
    → (對不上的地方, 每一件怎麼結束 [{rows, title, old, new, sooner}])。"""
    w, c, out, table = got['watch'], got['checks'], [], []
    item, every, merge = c.items[0], got['every'], w.nums['merge']
    lists = live_lists(live, item)
    olds = {i['rows'][0]['id']: i for i in old['watch'].state['incidents'] if i['status'] != watch.MERGED}
    incs = [i for i in w.state['incidents'] if i['status'] != watch.MERGED]
    for i in incs:
        o, t_end = olds.get(i['rows'][0]['id']), got['ended'].get(i['id'])
        row = {'rows': len(i['rows']), 'title': w.render(i)['title'], 'new': i['end'] or i['status'], 'old': (o or {}).get('end') or '（不接清單時沒有這一件）',
               'sooner': round(old['ended'][o['id']] - t_end) if o and t_end and o['id'] in old['ended'] else None}
        table.append(row)
        mark = i.get('listed')
        if not mark or mark.get('gone') is None or i['status'] != watch.ENDED:
            continue
        has = lambda k: any(str(r.get(item['objects'][n])) == v for r in k.values() for n, v in mark['things'] if n in item['objects'])
        last_on = max((t for t, k in lists if has(k)), default=None)
        gone = next((t for t, k in lists if last_on is not None and t > last_on and not has(k)), None)
        if gone is None:
            out.append(f'{row["title"]}：錄到的清單上找不到它的東西何時不在')
            continue
        bound = max(gone + every, i['quiet']) + merge + 1
        if t_end > bound:
            out.append(f'{row["title"]}：{datetime.fromtimestamp(t_end):%H:%M:%S} 才結束，最晚應該 {datetime.fromtimestamp(bound):%H:%M:%S}')
        split = [j for j in incs if j is not i and t_end < j['first'] <= t_end + merge and any(th in j['things'] for th in mark['things'])]
        out += [f'{row["title"]}：結束之後 {j["first"] - t_end:.0f} 秒又開了一件說到同一個東西的「{w.render(j)["title"]}」（拆成兩件）' for j in split]
    return out, table


def cmd_list(_args) -> None:
    site = site_switches()
    say(f'每一個劇本先照現場的設定改「自動調度」：{json.dumps(site, ensure_ascii=False) if site else "沒有（照出廠）"}')
    for name, sc in load_spec().items():
        say(f'{name}：{sc["title"]}（Excel〈組合〉「{sc["combo"]}」；這個劇本另外改的開關 {json.dumps(sc["auto_dispatch"], ensure_ascii=False) if sc["auto_dispatch"] else "沒有"}）')


def cmd_run(args) -> None:
    names = list(SCENARIOS) if args.names == ['all'] else args.names
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        sim.fail(f'沒有這個劇本：{"、".join(unknown)}（有 {"、".join(SCENARIOS)}）')
    if args.keep and len(names) > 1:
        sim.fail('--keep 只能跑一個劇本')
    problems = spec_problems(load_spec(), sim.dictionary_events(), combos())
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


def cmd_watch(args) -> None:
    dirs = [Path(d) for d in args.runs] or latest_each()
    if not dirs:
        sim.fail(f'{sim.ROOT / FOLDER} 還沒有錄好的')
    for d in dirs:
        rows = read_jsonl(d / 'events.jsonl')
        got = replay(rows, args.on_at)
        problems, w = watch_check(rows, got), got['watch']
        incs = [w.render(i) for i in w.state['incidents'] if i['status'] != watch.MERGED]
        say(f'{"[ERROR]" if problems else "[PASS]"} {d.name}：合成 {len(incs)} 件；'
            + (f'對不上：{"；".join(problems)}' if problems else '不漏、不重複，通知的時間照設定')
            + ''.join(f'；{ln["text"]}' for ln in w.state['lines']))
        for v in incs:
            say(f'  {v["first"]}～{v["last"]} {v["title"]}（{v["count"]} 筆：{"、".join(map(str, v["rows"]))}）→ {v["end"] or v["status"]}')
            for why in v['why'][1:]:
                say(f'      {why}')
        meta = d / 'meta.json'
        if meta.exists():
            m = json.loads(meta.read_text(encoding='utf-8'))
            m['watch'] = {'at': sim.now(), 'on_at': args.on_at, 'problems': problems, 'incidents': incs}
            meta.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8')


def cmd_checks(args) -> None:
    dirs = [Path(d) for d in args.runs] or [d for d in latest_each(need='api/live.jsonl')]
    if not dirs:
        sim.fail(f'{sim.ROOT / FOLDER} 還沒有錄了清單（api/live.jsonl）的')
    for d in dirs:
        rows, live = read_jsonl(d / 'events.jsonl'), read_jsonl(d / 'api' / 'live.jsonl')
        if not rows or not live:
            say(f'[ERROR] {d.name}：沒有事件或沒有錄清單')
            continue
        got, old = replay_checks(rows, live), replay_checks(rows, live, linked=False)
        problems, short = checks_check(live, got)                       # short：列不到一個週期的（觀察，不算沒過）
        more, table = ending_check(live, got, old)
        problems += more
        lines = [(ln['check'], ln['new'], ln['gone']) for ln in got['checks'].state['lines']]
        span = live[-1]['at'] - got['first']
        off = replay_checks(rows, live, on_at=-1)                          # 量法 D：全程關著、中途打開
        if [(ln['check'], ln['new'], ln['gone']) for ln in off['checks'].state['lines']] != lines or any(ln['shown'] for ln in off['checks'].state['lines']):
            problems.append('全程關著：對話裡有出，或寫的跟開著的不一樣')
        mid = replay_checks(rows, live, on_at=round(span / 2))
        flip = [ln for ln in mid['checks'].state['lines'] if ln['check'] == '']
        early = [ln for ln in mid['checks'].state['lines'] if ln['check'] and ln['at'] < mid['first'] + round(span / 2)]
        n_new, n_gone = sum(len(ln['new']) for ln in early), sum(len(ln['gone']) for ln in early)
        want = f'新的 {n_new} 件、解除 {n_gone} 件' if early else '沒有變化'
        if len(flip) != 1 or want not in flip[0]['text'] or any(ln['shown'] for ln in early):
            problems.append(f'中途打開：{[ln["text"] for ln in flip]}（應該說一次「{want}」、之前的不補發）')
        first_new = next((ln['at'] for ln in got['checks'].state['lines'] if ln['new']), None)
        restart_at = (first_new - got['first'] + 3) if first_new else round(span / 2)
        again = replay_checks(rows, live, restart_at=restart_at)           # 量法 E：中途重新開（存檔還在）
        if [(ln['check'], ln['new'], ln['gone']) for ln in again['checks'].state['lines']] != lines:
            problems.append(f'重新開（第 {restart_at:.0f} 秒）之後寫的跟沒重新開的不一樣')
        said = [ln for ln in got['checks'].state['lines'] if ln['check']]
        say(f'{"[ERROR]" if problems else "[PASS]"} {d.name}：清單錄了 {len(live)} 份；對話裡 {len(said)} 則（出現 {sum(len(ln["new"]) for ln in said)}、解除 {sum(len(ln["gone"]) for ln in said)}）'
            + (f'；對不上：{"；".join(problems)}' if problems else '；都說到、不重複、只是告知的不說，關著、中途打開、重新開都對')
            + (f'；觀察 {len(short)} 筆（列不到一個週期）' if short else ''))
        for ln in said:
            say('  ' + ln['text'].replace('\n', '\n  '))
        for x in short:
            say(f'  觀察：{x}')
        for r in table:
            say(f'  推來的「{r["title"]}」（{r["rows"]} 筆）：{r["new"]}' + ('' if r['new'] == r['old'] else f'｜不接清單：{r["old"]}')
                + (f'｜早 {r["sooner"]} 秒' if r['sooner'] else ''))
        meta = d / 'meta.json'
        if meta.exists():
            m = json.loads(meta.read_text(encoding='utf-8'))
            m['checks'] = {'at': sim.now(), 'problems': problems, 'observed': short, 'lines': [ln['text'] for ln in said], 'incidents': table,
                           'restart_at': restart_at, 'on_at': round(span / 2)}
            meta.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8')


def latest_each(need: str = 'events.jsonl') -> list[Path]:
    """每一個劇本最新錄的那一次（watch 預設重播的那幾段；checks 要有錄清單的，need＝api/live.jsonl）。"""
    out = []
    for name in SCENARIOS:
        found = sorted((sim.ROOT / FOLDER).glob(f'*_{name}/{need}'))
        if found:
            out.append(found[-1].parent if need == 'events.jsonl' else found[-1].parent.parent)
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
    replay_ = sub.add_parser('watch', help='推來的事件監看照錄好的重播')
    replay_.add_argument('runs', nargs='*', help='紀錄的資料夾（預設每一個劇本最新的一次）')
    replay_.add_argument('--on-at', type=float, help='開關第幾秒才打開（預設一開始就開著）')
    replay_.set_defaults(func=cmd_watch)
    again = sub.add_parser('checks', help='定期檢查照錄好的每秒清單重播（推來的事件監看一起）')
    again.add_argument('runs', nargs='*', help='紀錄的資料夾（預設每一個劇本最新的、有錄清單的一次）')
    again.set_defaults(func=cmd_checks)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
