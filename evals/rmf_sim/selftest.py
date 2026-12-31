"""模擬調度系統（evals/rmf_sim/sim.py）的離線自我測試：不用 docker、不用調度系統、幾秒。

- 讀部署腳本的地圖、robots.yaml 的車、挑出發點與兩站、平台格式的工作包、系統參數頁的值；
- 等車與等工作包結束：只認在線又閒著的那一台；查事件用唯讀帳號、只找這個工作包的結束代碼；
- 資料區照原本的路徑複製，金鑰、憑證與檔案鎖不複製。
- 錄到的事件照事件字典核對：代碼在不在、是不是使用中、欄位是不是那一種事件有的。
- 送的工作包照流程卡走；跟著讀（harness 的讀法 agent_core/retrieval/eventdb.py）跟整份匯出的比、斷線重連、唯讀的擋法（假的資料庫）。
- 位置（harness 的 agent_core/retrieval/places.py）：照流程卡走出來的每一輪切段、每秒的句子跟段對、從句子讀回來對拓樸與字典（假的一次錄的）。
- 追蹤（harness 的 agent_core/background/tracking.py、livestate.py）：照紀錄的時間重播、每一步的進度與通知跟整份紀錄照卡走的對、讀回來核對、
  存檔被改或句子寫錯各指出（假的一次錄的；本機有錄好的 S1 時也重播）。
- 網頁跟著跑（harness 網頁的追蹤 agent_core/background/track.py）：照紀錄的時間重播、每 0.2 秒讀的狀態跟網頁自己的存檔一樣、每一步多久看得到；
  狀態被改各指出；真的開一次網頁（離線：讀不到資料庫照實回、停得掉）。
- 問現況（harness 的 agent_core/retrieval/status.py、技能 status_check）：照紀錄的時間重播，每一秒問車與那一包，跟同一秒的位置那一句、
  背景的追蹤那一則一樣；答錯了各指出；實際跑時問的（sim.py 的 Ask）跟錄的、跟著跑的追蹤比（假的一次錄的）。
- 用說的設提醒的真模型評測（remind_ask.py）本身：再做一包、評分的每一種不對；本機有錄好的 S1 時用假的 AI 照答案整個跑一次。
- 看圖用現在的調度系統再看一次（look.py）本身：挑位置、朝向與區域、挑哪幾張、判分的每一種；不叫模型整個跑一次（網頁用假的拍的，
  地圖在這台有匯出的原始碼時用現在部署的那一張）；拍網頁那段用假的調度系統網頁（這台有 Chrome 時）：沒登入會登入、拍到的車的位置、
  登入畫面又跳出來的那一張不留。

    python3 evals/rmf_sim/selftest.py
"""
import json
import math
import os
import re
import sys
import tempfile
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim  # noqa: E402
from agent_core.background import track  # noqa: E402  網頁的追蹤（sim 把專案的根加進了 sys.path）


def stops_with_error(fn, *args) -> str:
    """fn(*args) 要停下來（sim.fail）；回傳停下來的訊息。"""
    try:
        fn(*args)
    except SystemExit as e:
        return str(e)
    raise AssertionError(f'{fn.__name__} 應該停下來')


def t_deploy_and_roster():
    text = '#!/bin/bash\nX=1\nMAP_SCENARIO=site_a\nMAP_FILENAME=p0_map.geojson\nMAP_FILENAME=later.geojson\n  MAP_SCENARIO=indented\n'
    assert sim.deploy_map(text) == ('site_a', 'p0_map.geojson'), sim.deploy_map(text)
    assert 'MAP_SCENARIO' in stops_with_error(sim.deploy_map, 'MAP_FILENAME=a.geojson\n')
    yaml = '# 機隊清單\nrobots:\n  - id: amr_07\n  - id: "rwfv2-a003"\n  # - id: amr_99\n  - id: 9bad\n'
    assert sim.roster_ids(yaml) == ['amr_07', 'rwfv2-a003'], sim.roster_ids(yaml)
    more = sim.fleet_list(['amr_07', 'rwfv2-a003', 'st01'])          # 出事的劇本開機前多加車的清單：照原本的寫法讀得回來
    assert sim.roster_ids(more) == ['amr_07', 'rwfv2-a003', 'st01'] and more.count('robots:') == 1, more


def lane(a, b, both: bool) -> dict:
    return {'geometry': {'type': 'LineString'}, 'properties': {'startid': a, 'endid': b, 'is_bidirectional': both}}


def t_pick_and_doc():
    points = ((4, 'WORKSTATION'), (10, 'WAYPOINT'), (12, 'WORKSTATION'), (13, 'PARKING'), (20, 'WORKSTATION'), (30, 'WORKSTATION'),
              (100, 'WORKSTATION'))
    geo = {'features': [{'geometry': {'type': 'Point'}, 'properties': {'id': i, 'object_type': k}} for i, k in points]
           + [lane(10, 12, True), lane(12, 13, True), lane(13, 100, True), lane(100, 10, True),
              lane(12, 20, False),        # 單行道：20 走得到、走不回
              lane(30, 99, True)]}        # 另一頭不在圖上：不算，30 沒接路
    kinds, adj = sim.site_graph(geo)
    assert kinds['13'] == 'PARKING' and '99' not in kinds and '30' not in adj and '12' not in adj.get('20', set()), adj
    assert sim.round_trip(adj) == {'10', '12', '13', '100'}, sim.round_trip(adj)
    stations = ['4', '10', '12', '13', '20', '30', '100', '12']
    assert sim.pick(stations, kinds, adj) == ('13', ['12', '100'])        # 沒接路的 4、走不回的 20 不挑；停車位當出發點
    plain = {k: 'WAYPOINT' for k in kinds}
    assert sim.pick(stations, plain, adj) == ('13', ['10', '12'])          # 沒有工作站：照編號
    assert '不到 3 個' in stops_with_error(sim.pick, ['10', '12', '20'], kinds, {'10': {'12'}, '12': {'10', '20'}})
    doc, again = sim.platform_doc('MAP-01', ['12', '100'], 'amr_07'), sim.platform_doc('MAP-01', ['12', '100'], 'amr_07')
    assert doc['schema_version'] == '2.0' and doc['target_map'] == 'MAP-01' and doc['x_candidate_robots'] == ['amr_07']
    assert uuid.UUID(doc['work_package_id']) and doc['work_package_id'] != again['work_package_id']
    assert [p['target_node'] for p in doc['process']] == ['12', '100']
    ids = [p['station_id'] for p in doc['process']] + [s['step_id'] for p in doc['process'] for s in p['steps']]
    assert len(set(ids)) == len(ids) and all(p['on_failure'] == 'pause' and p['steps'] for p in doc['process'])
    json.dumps(doc)
    wp = doc['work_package_id']
    assert sim.sent({'results': [{'work_package_id': wp, 'accepted': True}]})
    assert not sim.sent({'results': [{'work_package_id': wp, 'accepted': False, 'reason': 'target_map：不是目前的地圖：p0'}]})
    assert not sim.sent([{'work_package_id': wp, 'accepted': True}])      # 回應是 {"results": [...]}，不是清單
    assert not sim.sent({'error': {'code': 'WORK_PACKAGE_CONFLICT', 'message': 'x'}}) and not sim.sent({'results': []})


def t_tuning_value():
    page = {'sections': [{'groups': [{'params': [{'path': 'a.b', 'value': 1}]}]},
                         {'groups': [{'params': [{'path': sim.TUNING_KEY, 'value': 30000}]}]}]}
    assert sim.tuning_value(page, sim.TUNING_KEY) == 30000
    assert sim.TUNING_KEY in stops_with_error(sim.tuning_value, {'sections': []}, sim.TUNING_KEY)


def t_waits():
    old_http, old_psql = sim.http, sim.psql
    try:
        rows = [{'robot_id': 'amr_07', 'seen': True, 'online': True, 'activity': 'moving'},
                {'robot_id': 'amr_08', 'seen': True, 'online': True, 'activity': 'idle'}]
        sim.http = lambda method, path, *a, **k: (200, {'robots': rows}, '')
        assert not sim.robot_ready('amr_07') and sim.robot_ready('amr_08')
        rows[0]['activity'] = 'idle'
        rows[0]['online'] = False
        assert not sim.robot_ready('amr_07')
        sim.http = lambda method, path, *a, **k: (503, 'ROS 2 未就緒', '')
        assert not sim.robot_ready('amr_08')
        seen = []
        sim.psql = lambda sql, reader=False, check=True: seen.append((sql, reader)) or SimpleNamespace(stdout='ORC_PACKAGE_DONE\n')
        assert sim.package_end('WP_0815', 41) == 'ORC_PACKAGE_DONE'
        sql, reader = seen[0]
        assert reader and 'id > 41' in sql and "'WP_0815'" in sql and all(f"'{c}'" in sql for c in sim.END_CODES), sql
        assert sql.startswith('SELECT') and 'analytics.events' in sql
    finally:
        sim.http, sim.psql = old_http, old_psql


def t_appdata():
    assert sim.secret('credentials') and sim.secret('credentials/local/key.pem') and sim.secret('dispatch_api/keys/a')
    assert sim.secret('/dispatch_api/clients.yaml')
    assert not sim.secret('credentials_note.txt') and not sim.secret('dispatch_api/audit/2026-12-17.jsonl')
    assert not sim.secret('settings/overrides.yaml')
    with tempfile.TemporaryDirectory() as tmp:
        src, dest = Path(tmp, 'src'), Path(tmp, 'dest')
        for rel in ('settings/overrides.yaml', 'settings/.lock', 'startup/20261217-100000/record.json', 'fleet_roster.json',
                    'credentials/local/key.pem', 'dispatch_api/keys/k1', 'dispatch_api/clients.yaml', 'dispatch_api/audit/a.jsonl'):
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_text(rel, encoding='utf-8')
        copied = sim.copy_appdata(src, dest)
        assert copied == ['dispatch_api/audit/a.jsonl', 'fleet_roster.json', 'settings/overrides.yaml',
                          'startup/20261217-100000/record.json'], copied
        assert (dest / 'settings/overrides.yaml').read_text(encoding='utf-8') == 'settings/overrides.yaml'
        assert not (dest / 'credentials').exists() and not (dest / 'dispatch_api/keys').exists()
        assert sim.copy_appdata(Path(tmp, 'none'), dest) == []


def t_dictionary():
    events = {'X_GO': {'fields': ['robot', 'task'], 'in_use': True}, 'X_OLD': {'fields': ['robot'], 'in_use': False}}
    rows = [{'code': 'X_GO', 'fields': {'robot': 'amr_07', 'task': 'p0'}}, {'code': 'X_GO', 'fields': {'robot': 'amr_07', 'note': 'x'}},
            {'code': 'X_GO', 'fields': {'task': 'p0', 'eta': '3'}}, {'code': 'X_OLD', 'fields': {'robot': 'amr_07'}},
            {'code': 'X_NEW', 'fields': {}}, {'code': None, 'fields': {}}]
    got = sim.against_dictionary(rows, events)
    assert got == {'checked': 6, 'unknown': {'X_NEW': 1, '（沒有代碼）': 1}, 'retired': {'X_OLD': 1},
                   'fields': {'X_GO': ['eta', 'note']}}, got
    assert sim.against_dictionary(rows[:1], events) == {'checked': 1, 'unknown': {}, 'retired': {}, 'fields': {}}
    real = sim.dictionary_events()
    assert real and all(isinstance(e['fields'], list) and isinstance(e['in_use'], bool) for e in real.values())


def s1_rows(package: str, robot: str, stops: list[str]) -> list[dict]:
    """照 S1 錄到的樣子做的一包（代碼、欄位、先後跟 2026-12-17 錄的一樣；名字換成評測世界沒有的）。"""
    rows = []

    def add(code: str, level: str = 'info', **fields) -> None:
        rows.append({'id': len(rows) + 1, 'ts': f'2026-12-17T16:12:{len(rows) + 1:02d}.500000+08:00', 'level': level, 'code': code,
                     'fields': fields})
    add('RSM_STATION_ARRIVED', robot=robot, resource='park')        # 送之前停在停車位：不帶工作項，不算這一包
    add('WEB_PLATFORM_SENT', task='S1 模擬', package=package)
    add('ORC_PACKAGE_RECEIVED', package=package, stations=','.join(stops), loop='false', loop_count='1')
    for k, st in enumerate(stops):
        item = f'{package}::0::{k}::x-{k + 1}'
        add('ORC_ITEM_DISPATCHED', item=item, package=package, station=st)
        add('DST_TASK_RECEIVED', task=item, station=st)
        add('DST_TASK_ASSIGNED', mode='auto' if k == 0 else 'reserved', task=item, robot=robot)
        add('RSM_STATION_GRANTED', item=item, robot=robot, reason='free', resource=st)
        add('DST_AUTH_START', task=item, robot=robot, station=st)
        add('DST_HANDSHAKE', robot=robot)
        add('DST_TASK_CONFIRMED', task=item, robot=robot, station=st)
        add('RSM_STATION_LEFT', robot=robot, resource='park' if k == 0 else stops[k - 1])
        add('RSM_STATION_ARRIVED', item=item, robot=robot, resource=st)
        add('DST_TASK_FIN', task=item, robot=robot)
        add('ORC_ITEM_DONE', item=item, robot=robot, package=package, station=st)
    add('ORC_PACKAGE_DONE', package=package)
    add('DST_RESERVATION_RELEASED', robot=robot, reason='completed', package=package)
    return rows

AUTO_T0 = datetime(2026, 12, 31, 14, 31, tzinfo=timezone(timedelta(hours=8)))


def auto_rows() -> list[dict]:
    """照 2026-12-31 錄到的調度系統自己開的工作包（incidents.json 的 charge、idle_return；代碼、欄位、先後跟錄到的一樣，名字換成評測世界沒有的）：
    amr_07 去充電的路上失效、那一包收掉（ORC_FAULT_DROPPED），復位之後再開一包、做完；中間 amr_08 開回待命區的一包，交給派工了。
    → (紀錄, 第二包有車接下的那一筆的編號)。"""
    rows = []

    def add(sec: float, code: str, level: str = 'info', **fields) -> int:
        rows.append({'id': len(rows) + 1, 'ts': (AUTO_T0 + timedelta(seconds=sec)).isoformat(), 'level': level, 'code': code, 'fields': fields})
        return len(rows)
    first, second, idle = 'AUTO-CHARGE-amr_07-1a2b3c4d-1', 'AUTO-CHARGE-amr_07-1a2b3c4d-3', 'AUTO-IDLE-amr_08-1a2b3c4d-2'
    for sec, pkg, kind in ((17.045, first, 'charge'), (36.545, second, 'charge')):
        item = f'{pkg}::0::0::1a2b3c4d-{pkg[-1]}'
        add(sec, 'ORC_AUTO_CHARGE', robot='amr_07', package=pkg, station='c1')
        add(sec + 0.001, 'ORC_ITEM_DISPATCHED', item=item, package=pkg, station='c1', iteration='0')
        add(sec + 0.002, 'DST_TASK_RECEIVED', task=item, assign='amr_07', weight='0', station='c1', task_type=kind, task_level='normal')
        add(sec + 2, 'DST_TASK_ASSIGNED', mode='manual', task=item, robot='amr_07')
        add(sec + 2.001, 'RSM_STATION_GRANTED', item=item, robot='amr_07', reason='free', resource='c1', waited_sec='0')
        add(sec + 3, 'DST_AUTH_START', task=item, robot='amr_07', station='c1')
        taken = add(sec + 3.5, 'DST_TASK_CONFIRMED', task=item, robot='amr_07', station='c1')
        if pkg == first:
            add(22.393, 'DST_FAIL_KEPT', task=item, robot='amr_07')
            add(22.418, 'RSM_FAULT', 'warn', item=item, robot='amr_07', reason='fail')
            add(22.545, 'ORC_RELEASE_SENT', item=item, reason='fault')
            add(22.546, 'ORC_FAULT_DROPPED', 'warn', item=item, robot='amr_07', reason='fail', package=pkg)
            add(22.547, 'DST_ROBOT_RELEASED', task=item, robot='amr_07', reason='fault')
            add(22.548, 'DST_FAULT_CANCEL', 'warn', task=item, robot='amr_07', online='true')
            add(30.0, 'ORC_IDLE_RETURN', robot='amr_08', reason='idle', package=idle, station='k1')
            add(30.001, 'ORC_ITEM_DISPATCHED', item=f'{idle}::0::0::1a2b3c4d-2', package=idle, station='k1', iteration='0')
            add(30.002, 'DST_TASK_RECEIVED', task=f'{idle}::0::0::1a2b3c4d-2', assign='amr_08', weight='0', station='k1', task_type='park', task_level='normal')
            add(35.0, 'RSM_FAULT_RESET', robot='amr_07')
    cut = taken
    item = f'{second}::0::0::1a2b3c4d-3'
    add(81.418, 'RSM_STATION_ARRIVED', item=item, robot='amr_07', resource='c1')
    add(85.474, 'ORC_TASK_FIN_RECEIVED', task=item, robot='amr_07')
    add(85.475, 'DST_TASK_FIN', task=item, robot='amr_07')
    add(85.476, 'ORC_ITEM_DONE', item=item, index='1/1', robot='amr_07', station='c1', package=second)
    add(85.477, 'DST_ROBOT_RELEASED', task=item, robot='amr_07', reason='finished')
    add(85.545, 'ORC_PACKAGE_DONE', package=second, iterations='1')
    return rows, cut


def t_flow():
    meta = {'package': 'WP_0815', 'robot': 'amr_07', 'stops': ['p0', 'p1']}
    rows = s1_rows(**meta)
    got = sim.against_flow(rows, meta)
    assert got['problems'] == [] and got['name'] == 'S1 模擬' and got['ended']['say'] == '完成' and got['trouble'] == [], got
    assert [(r['values'], r['at'], r['again'], list(r['steps'])) for r in got['rounds']] == [
        ({'站': st, '車': 'amr_07'}, '做完', 0, ['交給派工', '配到車', '授權', '有車接下', '到站', '做完']) for st in ('p0', 'p1')], got['rounds']
    swapped = [dict(r) for r in rows]                                  # 送出與收下幾乎同時：收下的時間早一點
    swapped[1]['ts'], swapped[2]['ts'] = rows[2]['ts'], rows[1]['ts']
    got = sim.against_flow(swapped, meta)
    assert got['problems'] == [] and list(got['steps']) == ['送出', '收下', '完成'], ('晚到的前面的步驟只補時間', got)
    no_done = [r for r in rows if not (r['code'] == 'ORC_ITEM_DONE' and r['fields']['station'] == 'p1')]
    assert sim.against_flow(no_done, meta)['problems'] == ['第 2 站（p1）停在「到站」'], sim.against_flow(no_done, meta)['problems']
    assert sim.against_flow([r for r in rows if r['code'] != 'ORC_PACKAGE_DONE'], meta)['problems'] == ['沒有走完：停在「做完」']
    k = next(i for i, r in enumerate(rows) if r['code'] == 'ORC_ITEM_DONE')
    aborted = rows[:k + 1] + [{**rows[k], 'id': 99, 'code': 'ORC_PACKAGE_ABORTED', 'level': 'warn',
                               'fields': {'package': 'WP_0815', 'reason': 'x', 'by': 'resolve'}}]
    assert sim.against_flow(aborted, meta)['problems'] == ['沒有走完：停在「做完」，中止了', "站對不上：走到的是 ['p0']，送的是 ['p0', 'p1']"]
    j = next(i for i, r in enumerate(rows) if r['code'] == 'DST_AUTH_START' and r['fields']['station'] == 'p1')
    item = rows[j]['fields']['task']
    retry = rows[:j + 1] + [{**rows[j], 'code': 'DST_AUTH_TIMEOUT', 'level': 'warn', 'fields': {'task': item, 'robot': 'amr_07', 'timeout_sec': '10'}},
                            {**rows[j], 'code': 'DST_TASK_ASSIGNED', 'fields': {'mode': 'auto', 'task': item, 'robot': 'amr_08'}}] + rows[j + 1:]
    got = sim.against_flow(retry, meta)                                # 授權逾時、換一台配：退回配到車、記一次；出事記下來
    assert got['rounds'][1]['again'] == 1 and got['problems'] == ['出事：DST_AUTH_TIMEOUT'], got
    c = next(i for i, r in enumerate(rows) if r['code'] == 'DST_TASK_CONFIRMED' and r['fields']['station'] == 'p1')
    item = rows[c]['fields']['task']                                   # 做太久轉暫停（欄位照 12-26 錄到的；待辦 #189）：照卡暫停著，不是哪一步、沒有結束，出事照樣記
    held = rows[:c + 1] + [{**rows[c], 'id': 98, 'code': 'ORC_OVERTIME_PAUSED', 'level': 'warn',
                            'fields': {'item': item, 'step': '', 'robot': 'amr_07', 'package': 'WP_0815', 'error_code': 'ARRIVE_TIMEOUT', 'station_id': 'p1'}}]
    got = sim.against_flow(held, meta)
    assert (got['paused'] or {}).get('say') == '做太久' and got['ended'] is None and got['rounds'][1]['at'] == '有車接下' \
        and got['problems'][-1] == '出事：ORC_OVERTIME_PAUSED', got
    skipped = held + [{**rows[c], 'id': 99, 'code': 'ORC_PACKAGE_RESOLVED', 'fields': {'reason': 'x', 'package': 'WP_0815', 'decision': 'skip', 'station_id': 'p1'}}]
    got = sim.against_flow(skipped, meta)                              # 人選略過此站：那一站照卡結束（略過）、接著走，不再暫停
    assert got['paused'] is None and got['rounds'][1]['ended']['say'] == '略過', got
    runs = sorted((p for p in (sim.ROOT / 'runs').glob('*/meta.json')), reverse=True) if (sim.ROOT / 'runs').is_dir() else []
    run = next((p.parent for p in runs if json.loads(p.read_text(encoding='utf-8')).get('package')), None)
    if run:                                                            # 本機錄好的 S1（不進版控）：照卡也要走完
        real = [json.loads(line) for line in (run / 'events.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
        got = sim.against_flow(real, json.loads((run / 'meta.json').read_text(encoding='utf-8')))
        assert got['problems'] == [], (run, got['problems'])


def t_auto_package():
    flow, maps = sim.card()
    rows, cut = auto_rows()
    first, second, idle = 'AUTO-CHARGE-amr_07-1a2b3c4d-1', 'AUTO-CHARGE-amr_07-1a2b3c4d-3', 'AUTO-IDLE-amr_08-1a2b3c4d-2'
    got = sim.against_flow(rows, {'package': second, 'robot': 'amr_07', 'stops': ['c1']})
    assert got['problems'] == [] and list(got['steps']) == ['自己開', '完成'] and got['name'] == 'amr_07 去充電', \
        ('自己開的一包：沒有送出、收下，一站做完；名字照卡「叫」的（網頁上的 task 是「去充電」，前面加車）', got)
    dropped = sim.against_flow(rows, {'package': first, 'robot': 'amr_07', 'stops': ['c1']})
    assert dropped['ended']['say'] == '車失效收掉' and dropped['rounds'][0]['at'] == '有車接下' and [x['code'] for x in dropped['trouble']] == ['RSM_FAULT'] \
        and dropped['problems'] == ['沒有走完：停在「有車接下」，車失效收掉了', '第 1 站（c1）停在「有車接下」', '出事：RSM_FAULT'], \
        ('車失效收掉是結束（收掉的那一筆是結束、不另外算出事；車失效的那一筆照樣是出事）', dropped)
    end = sim.walker.line(flow, dropped, sim.walker._sec(rows[-1]['ts']))
    assert end.startswith('「amr_07 去充電」：自己開 ✓ → 第 1 站 c1：交給派工 ✓') and end.endswith('→ 車失效收掉 ✗'), end
    assert sim.walker.finished(flow, dropped, SimpleNamespace(knows=lambda v: v == 'amr_07')).startswith('做完了沒：沒有做完，車失效收掉了（14:31:22）'), \
        sim.walker.finished(flow, dropped, SimpleNamespace(knows=lambda v: v == 'amr_07'))
    seen = rows[:cut]                                                  # 第二包有車接下的那一刻：第一包收掉了、回待命區的那一包剛交給派工
    recent = [r for r in reversed(seen) if r['code'] in sim.walker.codes(flow)]
    running = sim.walker.find(flow, maps, recent, sim.walker.RUNNING + flow['object'])
    assert [c['key'] for c in running] == [second, idle], ('還沒做完的：自己開的也算、收掉的不算', running)
    assert [c['key'] for c in sim.walker.find(flow, maps, recent, 'AUTO-CHARGE-amr_07')] == [second], '編號的開頭：兩包都對到、還沒做完的只有一包就是它'
    assert [(c['key'], c['name']) for c in running] == [(second, 'amr_07 去充電'), (idle, 'amr_08 回待命區')], running
    assert [c['key'] for c in sim.walker.find(flow, maps, recent, '去充電')] == [second], '網頁上的名字（去充電）也對得到：名字裡有它、還沒做完的只有一包'
    now = sim.walker._sec(seen[-1]['ts']) + 6
    w = sim.flowcards.walk(flow, seen, second, maps)
    assert sim.walker.line(flow, w, now) == '「amr_07 去充電」：第 1 站 c1 還沒到站（已等 6 秒）。走過的：自己開 ✓ → 第 1 站：交給派工 ✓ → 配到車 ✓ → 授權 ✓ → 有車接下 ✓', \
        sim.walker.line(flow, w, now)
    s1 = s1_rows('WP_0815', 'amr_07', ['p0', 'p1'])                    # 停在目標站當成做完（自動調度 O）、重新啟動接回後當成做完（J）：一輪的結束，接著走下一站
    for code, say in (('ORC_STOPPED_DONE', '車停在目標站當成做完'), ('ORC_ITEM_ASSUMED_DONE', '重新啟動接回後當成做完')):
        k = next(i for i, r in enumerate(s1) if r['code'] == 'DST_TASK_CONFIRMED')
        item = s1[k]['fields']['task']
        cut_rows = [r for r in s1 if not (r['fields'].get('item', r['fields'].get('task')) == item and r['id'] > s1[k]['id'])]
        cut_rows.insert(k + 1, {**s1[k], 'id': 90, 'code': code, 'level': 'warn',
                                'fields': {'item': item, 'robot': 'amr_07', 'package': 'WP_0815', 'station': 'p0', 'index': '1/2'}})
        got = sim.against_flow(cut_rows, {'package': 'WP_0815', 'robot': 'amr_07', 'stops': ['p0', 'p1']})
        assert got['rounds'][0]['ended']['say'] == say and got['rounds'][1]['at'] == '做完' and got['ended']['say'] == '完成', (code, got)
    with tempfile.TemporaryDirectory() as tmp:                         # 說的名字對不到（待辦 #232）：照實說對不到，還沒做完的列成按鈕（不開始追）
        board = SimpleNamespace(source=SimpleNamespace(recent=lambda wanted: [r for r in reversed(seen) if r['code'] in wanted]),
                                start=lambda target: None, trackers=[], finished=[])
        board.running = lambda: sim.walker.find(flow, maps, board.source.recent(sim.walker.codes(flow)), sim.walker.RUNNING + flow['object'])
        svc = track.Service([track.Group(board, 24, flow['object'])], os.path.join(tmp, 'jobs'))
        miss = svc.start('S9')
        assert miss == {'none': '往前 24 小時的紀錄裡，沒有名字或編號對得到「S9」的工作包', 'more': 0,
                        'choices': [{'key': c['key'], 'text': sim.walker.choice(c)} for c in running]}, miss
        text = track.told('S9', miss)
        assert text.startswith('[ERROR] 往前 24 小時的紀錄裡，沒有名字或編號對得到「S9」的工作包。還沒做完的有 2 個，列成按鈕給使用者點一個') \
            and '- 「amr_07 去充電」' in text and text.endswith('下一步：照使用者說的名字或編號的開頭再試一次；不知道是哪一個就問使用者。'), text
        asked = svc.start(sim.walker.RUNNING + flow['object'])
        assert asked == {'none': '現在沒有還沒做完的工作包'}, ('問的就是「還沒做完的」本身：不再列一次', asked)
    real = sim.tracking.make({'flow': flow, 'maps': maps, 'places': {}, 'words': {}, 'events': {}}, '', SimpleNamespace(
        recent=lambda wanted: [r for r in reversed(seen) if r['code'] in wanted]), lambda path: None)
    assert [c['key'] for c in real.running()] == [second, idle], '真的 Board.running 跟上面一樣'


class FakeConn:
    """假的資料庫連線：查詢交給 src(sql, params) 回答；記下有沒有關掉。"""

    def __init__(self, src):
        self.src, self.closed = src, False

    def cursor(self):
        conn = self

        class Cur:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, sql, params=None):
                self.out = conn.src(sql, params)

            def fetchall(self):
                return self.out
        return Cur()

    def close(self):
        self.closed = True


def t_read():
    meta = {'package': 'WP_0815', 'robot': 'amr_07', 'stops': ['p0', 'p1']}
    rows = [{**r, 'node': 'orchestrtor', 'line': r['code']} for r in s1_rows(**meta)]
    # 跟著讀到的跟整份匯出的比（規則 1、2）：只比 start 之後、讀到的最後一筆以前；時間是同一個時間點就算一樣
    assert sim.against_read(rows, rows[3:], 3) == [] and sim.against_read(rows, rows[3:10], 3) == []
    assert sim.against_read(rows, rows[3:6] + rows[7:], 3) == ['漏了 1 筆：編號 [7]']
    assert sim.against_read(rows, rows[3:] + rows[-1:], 3) == [f'重複讀到：編號 [{rows[-1]["id"]}]']
    assert sim.against_read(rows, rows[4:5] + rows[3:4] + rows[5:], 3) == ['沒有照編號']
    other = [dict(r) for r in rows[3:]]
    other[0]['ts'] = '2026-12-17T08:12:04.5+00:00'                      # 同一個時間點，寫法不同
    assert sim.against_read(rows, other, 3) == []
    other[1]['fields'] = {'package': 'WP_0816'}
    assert sim.against_read(rows, other, 3) == ['內容不一樣 1 筆：編號 [5]']
    extra = {**rows[-1], 'id': 999}
    assert sim.against_read(rows, rows[3:] + [extra], 3) == ['多了 1 筆（整份匯出的沒有）：編號 [999]']
    # 照流程卡走的比：要比的部分一樣就算一樣（時間寫法不同也一樣），少了一筆就不一樣
    whole = sim.walk_view(sim.against_flow(rows, meta))
    assert sim.walk_view(sim.against_flow(rows[1:], meta)) == whole, '不是這一包的那一筆不影響'
    moved = [dict(r) for r in rows]
    moved[3]['ts'] = '2026-12-17T08:12:04.5+00:00'                       # 交給派工那一筆：同一個時間點，寫法不同
    assert sim.walk_view(sim.against_flow(moved, meta)) == whole
    assert sim.walk_view(sim.against_flow([r for r in rows if r['code'] != 'ORC_ITEM_DONE'], meta)) != whole
    # 跟著讀（假的資料庫：每問一次多寫進 4 筆；都寫完了叫它停）：每次最多 3 筆、讀滿了接著讀；讀到 10 筆斷線、從記下的編號重連；不漏、不重複
    cfg, _ = sim.eventdb.load(sim.SERVICE)
    arrived, connects = [], []

    def src(sql, params):
        if len(arrived) < len(rows):
            arrived.extend(rows[len(arrived):len(arrived) + 4])
        else:
            follow.done.set()
        last, _, n = params
        return [tuple(r[k] for k in sim.eventdb.COLUMNS) for r in arrived if r['id'] > last][:n]

    def connect(_cfg):
        connects.append(FakeConn(src))
        return connects[-1]

    follow = sim.Follow(cfg, connect, 0, size=3, every=0, drop=10)
    follow.run()
    assert follow.error == '' and [r['id'] for r in follow.rows] == [r['id'] for r in rows], (follow.error, [r['id'] for r in follow.rows])
    assert follow.restarts == 1 and len(connects) == 2 and all(c.closed for c in connects), (follow.restarts, len(connects))
    assert follow.most > 3 and follow.paged >= 1, ('一次讀到超過 3 筆＝讀滿了接著讀', follow.most, follow.paged)
    assert sim.against_read(rows, follow.rows, 0) == []

    def refuse(_cfg):
        raise OSError('連不上')
    broken = sim.Follow(cfg, refuse, 0, every=0)
    broken.run()
    assert broken.error == 'OSError: 連不上' and broken.rows == []
    # 唯讀（規則 4）：照錯誤訊息認是不是被擋；別的錯（例：斷線）不算擋住

    def says(text):
        def src(sql, params):
            raise RuntimeError(text(sql))
        return FakeConn(src)
    assert sim.blocked(says(lambda sql: 'cannot execute CREATE TABLE in a read-only transaction' if sql.startswith('CREATE')
                            else 'permission denied for schema rmf')) == {'write': True, 'internal': True}
    assert sim.blocked(says(lambda sql: 'server closed the connection unexpectedly')) == {'write': False, 'internal': False}
    assert sim.blocked(FakeConn(lambda sql, params: [])) == {'write': False, 'internal': False}


def place_topology() -> dict:
    """位置用的小拓樸（調度系統的寫法）：停車 p9 — m1 — 取貨甲 p0；m1 — 送貨乙 p1 — 排隊 q1；取貨區（交通管制區）圍著 p0，禁行區 z2 離 p0 1 公尺。"""
    def node(nid, name, x, y, **props):
        return {'id': nid, 'name': name, 'x': x, 'y': y, 'fields': [{'key': k, 'label': k, 'value': v} for k, v in props.items()]}

    def zone(zid, name, kind, ring, **props):
        return {'id': zid, 'name': name, 'type': kind, 'points': ring, 'fields': [{'key': k, 'label': k, 'value': v} for k, v in props.items()]}
    return {'nodes': [node('p9', '停車', 0.0, 0.0, object_type='TEMP_PARKING', capacity=1), node('m1', '', 5.0, 0.0, object_type='WAYPOINT'),
                      node('p0', '取貨甲', 10.0, 0.0, object_type='WORKSTATION', station_role='PICKUP', capacity=1),
                      node('p1', '送貨乙', 5.0, 5.0, object_type='WORKSTATION', station_role='DROPOFF', capacity=1, queue_nodes=['q1']),
                      node('q1', '排隊', 5.0, 7.0, object_type='QUEUE')],
            'edges': [{'id': n, 'start_id': a, 'end_id': b} for n, (a, b) in enumerate((('p9', 'm1'), ('m1', 'p0'), ('m1', 'p1'), ('p1', 'q1')))],
            'zones': [zone('z1', '取貨區', 'traffic_zone', [[8, -1], [12, -1], [12, 0.5], [8, 0.5]], capacity=1, entry_nodes=['m1'], lock_strategy='FIFO'),
                      zone('z2', None, 'keepout', [[9, 1], [11, 1], [11, 2], [9, 2]])]}


def place_line(base: datetime, at: float, occ: str = '', edge: tuple = (), target: str = '', package: str = '', inside: bool = False,
               robots: int = 1, held: str = '', due: float | None = None) -> dict:
    """一秒錄到的（資源監控與排程）：amr_07 占著 occ、在走 edge=(路段, 到了沒)、要去 target、手上的 package、在不在取貨區裡、
    保留給哪一包（held，兩站之間）、排程排的第幾秒到 target（due；沒有排是 None）；robots=0 是資源監控還沒列它、-1 是列了但還沒收過它的回報；名冊上另一台 amr_08 從沒回報過。"""
    robot = {'robot_id': 'amr_07', 'seen': robots > 0, 'online': robots > 0, 'unlocated': False, 'package_id': package, 'target_station': target,
             'reserved_for': held}
    quiet = {'robot_id': 'amr_08', 'seen': False, 'online': False, 'unlocated': False, 'package_id': '', 'target_station': ''}
    return {'at': (base + timedelta(seconds=at)).timestamp(),
            'resources': {'status': 200, 'body': {
                'robots': [robot, quiet] if robots else [], 'occupancies': [{'robot_id': 'amr_07', 'kind': 'node', 'resource_id': occ, 'confirmed': True}] if occ else [],
                'areas': [{'area_id': 'z1', 'robots': ['amr_07'] if inside else []}]}},
            'schedule': {'status': 200, 'body': {'robots': [
                {'robot_id': 'amr_07', 'supervisor': {'current_edge': edge[0], 'is_arrived': edge[1], 'sim_ms': (base.timestamp() + at) * 1000} if edge else None,
                 'rows': [] if due is None else [{'id': 'St_p9', 'scheduled': {'t_in': (base.timestamp() + 100) * 1000}},
                                                 {'id': f'St_{target}', 'scheduled': {'t_in': (base.timestamp() + due) * 1000}}]}]}}}


def t_place():
    cfg = sim.place_cfg()
    base = datetime(2026, 12, 17, 16, 12, tzinfo=timezone(timedelta(hours=8)))
    meta = {'package': 'WP_0815', 'robot': 'amr_07', 'stops': ['p0', 'p1'], 'start': 'p9'}
    rows = s1_rows(meta['package'], meta['robot'], meta['stops'])
    for n, r in enumerate(rows):                       # 每一筆隔 10 秒：車接下 100 秒、到站 120、下一輪車接下 210、到站 230、完成 260
        r['ts'] = (base + timedelta(seconds=10 * (n + 1))).isoformat()
    meta['flow'] = sim.against_flow(rows, meta)

    def at(sec: float) -> float:
        return (base + timedelta(seconds=sec)).timestamp()
    inf = float('inf')
    assert sim.place_plan(meta) == ([(-inf, at(100), ('at', 'p9')), (at(100), at(120), ('way', 'p0')), (at(120), at(210), ('at', 'p0')),
                                     (at(210), at(230), ('way', 'p1')), (at(230), inf, ('at', 'p1'))],
                                    [at(100), at(120), at(210), at(230)], [at(60), at(260)]), sim.place_plan(meta)
    owned = {'target': 'p0', 'package': 'WP_0815'}
    good = [place_line(base, 10, robots=0), place_line(base, 20, robots=-1),       # 車開始回報之前：不判
            place_line(base, 30, occ='p9'), place_line(base, 80, occ='p9', **owned),
            place_line(base, 105, edge=('p9->m1', False), due=122, **owned), place_line(base, 110, edge=('m1->p0', False), inside=True, due=122, **owned),
            place_line(base, 130, edge=('m1->p0', True), inside=True, **owned), place_line(base, 150, occ='p0', inside=True, held='WP_0815'),
            place_line(base, 220, edge=('m1->p1', False), target='p1', package='WP_0815', due=226),
            place_line(base, 240, edge=('m1->p1', True), target='p1', package='WP_0815'), place_line(base, 270, occ='p1')]

    def run(lines: list[dict]) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'api' / 'before').mkdir(parents=True)
            (Path(tmp) / 'api' / 'before' / 'topology.json').write_text(json.dumps({'status': 200, 'body': place_topology()}), encoding='utf-8')
            (Path(tmp) / 'api' / 'live.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in lines), encoding='utf-8')
            return sim.against_places(Path(tmp), meta, cfg)
    got = run(good)
    assert got['problems'] == [] and (got['snapshots'], got['judged'], got['skipped'], got['unseen']) == (11, 9, 0, 2), got
    assert got['eta'] == {'said': 3, 'ahead': 15.0, 'off': -4.0}, ('在路上說的到站時間跟真的比：第 105 秒說 122（真的 120）、第 220 秒說 226（真的 230）', got['eta'])
    off = run([dict(x) for x in good[:4]] + [place_line(base, 105, edge=('p9->m1', False), due=140, **owned)] + good[6:8]
              + [place_line(base, 220, edge=('m1->p1', False), target='p1', package='WP_0815')] + good[9:])['problems']
    assert off == ['往 p1 的路上一次都沒說還要多久到', '說的到站時間跟真的差 +20.0 秒（最多 10 秒）'], off
    assert [(x['expect'], x['judged']) for x in got['segments']] == [('at p9', 2), ('way p0', 2), ('at p0', 2), ('way p1', 1), ('at p1', 2)], got
    assert got['segments'][2]['example'].startswith('amr_07：到了 p0 號點「取貨甲」（業務站點，取貨，容量 1 台）；在交通管制區「取貨區」裡（區域容量 1 台，'
                                                    '入口 m1 號點，先到先進，裡面現在只有它）；離 z2 號禁行區 1 公尺；手上有工作包 WP_0815，就在要去的這一點'), got
    ok = ('amr_07：停在 p0 號點「取貨甲」（業務站點，取貨，容量 1 台）；在交通管制區「取貨區」裡（區域容量 1 台，入口 m1 號點，先到先進，裡面現在只有它）；'
          '離 z2 號禁行區 1 公尺；手上沒有工作。')
    lines = [dict(x) for x in good]
    lines[5] = place_line(base, 110, occ='p9', **owned)                  # 在路上的時候說還停在出發點
    gap = '往 p1 的路上一次都沒說還要多久到'                              # 那一段一秒都沒錄到：也沒有說的
    lines[7] = place_line(base, 150, occ='p0', inside=True)              # 兩站之間沒說保留給這一包（系統沒給、或句子漏了）
    lines[10] = place_line(base, 270, occ='p1', target='p1', package='WP_0815')   # 完成之後還說手上有工作
    bad = run(lines[:8] + lines[9:])                                      # 往 p1 的路上一秒都沒錄到
    assert bad['problems'] == [f'{at(110):.1f} 要在往 p0 的路上：amr_07：停在 p9 號點「停車」（暫時停靠位，容量 1 台）；手上有工作包 WP_0815，要去 p0 號點「取貨甲」。',
                               f'{at(150):.1f} 要說手上有工作包 WP_0815 或保留給它：{ok}',
                               f'{at(270):.1f} 要說手上沒有工作：amr_07：停在 p1 號點「送貨乙」（業務站點，送貨，容量 1 台，專屬排隊位 q1 號點「排隊」）；'
                               '手上有工作包 WP_0815，就在要去的這一點。', '第 4 段（way p1）一秒都沒判到', gap], bad['problems']
    real = sim.places.describe
    sim.places.describe = lambda *a, **k: ([], [])
    try:
        assert run(good[2:3])['problems'][0].endswith("有車沒有句子（['amr_07', 'amr_08']）"), '每一台都要有一句'
    finally:
        sim.places.describe = real
    gone = run(good[:7] + [place_line(base, 150, robots=0)] + good[8:])  # 回報過之後資源監控不列它了：照判、算錯
    assert gone['problems'] == [f'{at(150):.1f} 要說手上有工作包 WP_0815 或保留給它：', f'{at(150):.1f} 要在 p0：'], gone['problems']
    ix, words = sim.place_index(place_topology(), cfg), json.loads(sim.DICTIONARY.read_text(encoding='utf-8'))['topology']
    said = [f['text'] for f in sim.places.describe(cfg, words, place_topology(), good[2]['resources']['body'], good[2]['schedule']['body'])[0]]
    assert said[1] == 'amr_08：還沒收過它的回報，不知道在哪；手上沒有工作。', ('名冊上從沒回報過的那一台照實說（不說離線）', said)
    between = sim.places.describe(cfg, words, place_topology(), good[7]['resources']['body'], good[7]['schedule']['body'])[0][0]['text']
    assert between == ok.replace('手上沒有工作', '保留給工作包 WP_0815，還沒有要去的點'), ('兩站之間：保留給這一包', between)
    assert sim.read_back(ok, ['amr_07'], ix, words, cfg) == [] and sim.read_back(between, ['amr_07'], ix, words, cfg) == []
    for wrong, said in ((ok.replace('amr_07：', 'amr_08：'), '句子開頭不是資源監控列的車：amr_08：停在 p0 號點「取貨甲」（業務站點，取貨，容'),
                        (ok.replace('取貨甲', '取貨乙'), 'p0 號點的名字寫「取貨乙」，拓樸是「取貨甲」'),
                        (ok.replace('停在 p0', '停在 p7'), 'p7 號點不在拓樸上'),
                        (ok.replace('業務站點，取貨', '業務站點，送貨'), 'p0 號點的 station_role 沒照字典說（要「取貨」）'),
                        (ok.replace('在交通管制區', '在禁行區'), '區域「取貨區」的種類寫「禁行區」，字典是「交通管制區」'),
                        (ok.replace('先到先進，', ''), '區域「取貨區」的 lock_strategy 沒照字典說（要「先到先進」）'),
                        (ok.replace('離 z2 號禁行區 1 公尺', '離 z2 號禁行區 3.5 公尺'), 'z2 寫 3.5 公尺，超過 3 公尺'),
                        (ok.replace('離 z2 號禁行區', '離 z1 號交通管制區'), 'z1 不是讀法檔說要量距離的區域（寫「交通管制區」）'),
                        (ok.replace('停在 p0 號點「取貨甲」（業務站點，取貨，容量 1 台）', '在 p9 號點「停車」往 p0 號點「取貨甲」的路上'),
                         'p9、p0 之間拓樸上沒有路段')):
        assert sim.read_back(wrong, ['amr_07'], ix, words, cfg) == [said], (said, sim.read_back(wrong, ['amr_07'], ix, words, cfg))


def track_live(base: datetime, t: int) -> dict:
    """追蹤重播用的每一秒（照 t_place 那一包的時間：配到車 60 秒、車接下 100、到站 120、做完 140、下一輪車接下 210、到站 230、完成 260）。"""
    owned = {'target': 'p0', 'package': 'WP_0815'}
    if t < 100:
        return place_line(base, t, occ='p9', **(owned if t >= 60 else {}))
    if t < 120:
        return place_line(base, t, edge=('p9->m1', False) if t < 110 else ('m1->p0', False), inside=t >= 110, due=122, **owned)
    if t < 140:
        return place_line(base, t, edge=('m1->p0', True), inside=True, **owned)
    if t < 210:
        return place_line(base, t, occ='p0', inside=True, held='WP_0815')
    if t < 260:
        return place_line(base, t, edge=('m1->p1', t >= 230), target='p1', package='WP_0815', due=226)
    return place_line(base, t, occ='p1')


TRACK_BASE = datetime(2026, 12, 17, 16, 12, tzinfo=timezone(timedelta(hours=8)))   # 追蹤用的假的一次錄的從這一刻開始


def track_run(run: Path) -> dict:
    """追蹤用的假的一次錄的（t_track、t_web）寫進 run：照 S1 的樣子的一包，每一筆隔 10 秒（同 t_place：送出 20 秒、完成 260），
    每秒錄一次網頁（track_live）、拓樸（place_topology）→ meta（含照流程卡走的 flow）。"""
    meta = {'package': 'WP_0815', 'robot': 'amr_07', 'stops': ['p0', 'p1'], 'start': 'p9', 'document': {'task': 'S1 模擬'}}
    rows = s1_rows(meta['package'], meta['robot'], meta['stops'])
    for n, r in enumerate(rows):
        r['ts'] = (TRACK_BASE + timedelta(seconds=10 * (n + 1))).isoformat()
    meta['flow'] = sim.against_flow(rows, meta)
    (run / 'api' / 'before').mkdir(parents=True)
    (run / 'api' / 'before' / 'topology.json').write_text(json.dumps({'status': 200, 'body': place_topology()}), encoding='utf-8')
    (run / 'api' / 'live.jsonl').write_text(''.join(json.dumps(track_live(TRACK_BASE, t), ensure_ascii=False) + '\n' for t in range(281)),
                                            encoding='utf-8')
    (run / 'events.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    return meta


def t_track():
    base = TRACK_BASE

    def at(sec: float) -> float:
        return (base + timedelta(seconds=sec)).timestamp()

    def hms(sec: float) -> str:
        return (base + timedelta(seconds=sec)).astimezone().strftime('%H:%M:%S')
    done = f'「S1 模擬」完成 ✓ {hms(260)}，送出後 4 分（第 1 站 1 分 40 秒、第 2 站 1 分 40 秒）｜amr_07 停在 p1 號點「送貨乙」'
    p0, p1 = 'p0 號點「取貨甲」', 'p1 號點「送貨乙」'
    reminds = [f'「S1 模擬」第 1 站 {p0}到站 ✓ {hms(120)}｜amr_07 到了 {p0}', f'「S1 模擬」第 1 站 {p0}做完 ✓ {hms(140)}｜amr_07 停在 {p0}',
               f'「S1 模擬」第 2 站 {p1}到站 ✓ {hms(230)}｜amr_07 到了 {p1}', f'「S1 模擬」第 2 站 {p1}做完 ✓ {hms(250)}｜amr_07 到了 {p1}']
    keys = ['1:到站', '1:做完', '2:到站', '2:做完']
    last = ('「S1 模擬」（2 站）：送出 ✓ → 收下 ✓ → 第 1 站 p0 號點「取貨甲」 ✓ 花了 1 分 40 秒 → 第 2 站 p1 號點「送貨乙」 ✓ 花了 1 分 40 秒 → 完成 ✓'
            '｜amr_07 停在 p1 號點「送貨乙」')
    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp)
        meta = track_run(run)
        got = sim.track_report(run, meta)
        assert got['problems'] == [], got['problems']
        replay, restart, cancel = got['replay'], got['restart'], got['cancel']
        assert (replay['notices'], replay['last'], replay['seen'], replay['started'], replay['read_first'], replay['read_last']) == (
            reminds + [done], last, at(21), at(21), at(21), at(261)), replay
        assert replay['lags'] and all(v[:2] == [1.0, 1.0] for v in replay['lags'].values()), ('每一步：看得到之後的第一秒', replay['lags'])
        assert (replay['reminders'], replay['remind_lags']) == ({k: 'said' for k in keys}, {k: 1.0 for k in keys}), \
            ('提醒（〈st4r〉規則 1）：讀到計畫列出來就全部點，每一個在進度第一次有那一步的那一次讀說', replay['reminders'], replay['remind_lags'])
        assert (restart['resumed'], restart['notices'], restart['last']) == ([replay['folder']], reminds + [done], last), restart
        # 用說的設（〈st4r2〉規則 5）：每一個時機說一句、按「對」——照按鈕的字說的程式對到，只說那一步的假的 AI 照答案挑；通知跟點按鈕的同一次讀說、
        # 提醒多附那一句；中途重新開也一樣；每一句存一筆（人按了什麼也記著）；核對抓得到：沒附、挑錯、照按鈕的字說卻叫了 AI
        spoken, said_as = got['spoken'], [(f'第 1 站 {p0}到站', '程式'), ('取貨甲的時候叫我', 'AI'), (f'第 2 站 {p1}到站', '程式'), ('送貨乙的時候叫我', 'AI')]
        assert [(k, a['said'], a['by'], a['pick']) for k, a in spoken['asked'].items()] == [(k, s, b, k) for k, (s, b) in zip(keys, said_as)], spoken['asked']
        assert spoken['notices'] == [r + f'｜你說：「{s}」' for r, (s, _) in zip(reminds, said_as)] + [done], spoken['notices']
        assert (got['spoken_restart']['notices'], got['spoken_restart']['problems']) == (spoken['notices'], []), got['spoken_restart']
        jobs = [json.loads((d / 'job.json').read_text(encoding='utf-8')) for d in (run / 'tracking_spoken_asks').iterdir()]
        assert sorted((j['said'], j['pressed'][0]['key'], j['card']['by']) for j in jobs) == sorted((s, k, b) for k, (s, b) in zip(keys, said_as)), jobs
        told_file = next((run / 'tracking_spoken').iterdir()) / 'notices.jsonl'
        kept_told = told_file.read_text(encoding='utf-8')

        def spoken_problems(asked: dict, text: str = kept_told) -> list[str]:
            told_file.write_text(text, encoding='utf-8')
            return sim.against_spoken(run / 'tracking_replay', run / 'tracking_spoken', {'spoken': asked})['problems']
        assert spoken_problems(spoken['asked']) == []
        bare = spoken_problems(spoken['asked'], kept_told.replace('｜你說：「取貨甲的時候叫我」', '', 1))
        assert len(bare) == 1 and bare[0].startswith('通知要跟點按鈕的一樣、提醒多附你說的那一句：'), ('沒附那一句', bare)
        wrong = {**spoken['asked'], '2:到站': {**spoken['asked']['2:到站'], 'pick': '2:做完', 'by': 'AI'}}
        assert spoken_problems(wrong) == [f'2:到站：說「第 2 站 {p1}到站」，挑到的是 2:做完', f'2:到站：照按鈕的字說「第 2 站 {p1}到站」要程式對到，是 AI'], \
            spoken_problems(wrong)
        assert spoken_problems(spoken['asked']) == []
        gone, stop = f'取消 ✗ {hms(133)}，', f'停在第 1 站 {p0}的「到站」'
        heads = [n.split('｜')[0] for n in cancel['notices']]
        assert (heads[0], heads[2:], cancel['cut']) == (f'「S1 模擬」第 1 站 {p0}到站 ✓ {hms(120)}（點的時候已經到了）', [
            f'「S1 模擬」第 1 站 {p0}做完沒等到：{gone}{stop}', f'「S1 模擬」第 2 站 {p1}到站沒等到：{gone}{stop}'], at(130)), cancel
        assert heads[1].startswith(f'「S1 模擬」{gone}送出後 1 分 53 秒，{stop}：') and cancel['reminders'] == {
            '1:到站': 'said', '1:做完': 'missed', '2:到站': 'missed', '2:做完': 'cancelled'}, cancel
        assert cancel['late'] == {'at': at(121), 'answer': {'said': f'第 1 站 {p0}到站', 'ts': meta['flow']['rounds'][0]['steps']['到站'][0]}}, \
            ('過了才點：點的那一刻直接說幾點到（規則 4）', cancel['late'])
        again = sim.replay(run, meta, run / 'cancel_again', cancel=sim.cancel_cut(meta))
        said = next((run / 'cancel_again').iterdir()) / 'notices.jsonl'
        kept = said.read_text(encoding='utf-8')

        def cancel_problems(text: str | None = None, **changed) -> list[str]:
            said.write_text(kept if text is None else text, encoding='utf-8')
            return sim.against_cancel(run, run / 'cancel_again', meta, {**again, **changed}, at(130))['problems']
        assert cancel_problems() == [], cancel_problems()
        fewer = cancel_problems(''.join(x + '\n' for x in kept.splitlines() if '到站沒等到' not in x))
        assert any(x.startswith('通知要剛好是') for x in fewer) and '提醒 2:到站 要剛好說一次：到了 0 則、沒等到 0 則' in fewer, fewer
        assert any(x.startswith('提醒 1:做完 要寫') for x in cancel_problems(kept.replace(stop, f'停在第 1 站 {p0}的「做完」'))), '停在哪寫錯'
        assert any(x.startswith('過了才點的 1:到站 要直接說到了') for x in cancel_problems(late={})), '過了才點沒有直接說'
        assert any(x.startswith('點過的時機要是') for x in cancel_problems(reminded=keys[:2])), '列出來的沒有都點'
        rebuilt, down = got['rebuild'], got['rebuild_restart']        # 〈st4d〉規則 3：讀到第一站「到站」的那一次讀完資料庫就重建（121 秒）
        reset = rebuilt['reset']
        assert reset.startswith('「S1 模擬」⚠ 事件資料庫重建或還原過（讀到的第 ') and reset.endswith('號已經不是原來那一筆）：進度照已經記下的，之後照新的編號接著追')
        assert (rebuilt['cut'], rebuilt['reset_lag'], rebuilt['notices'], rebuilt['last']) == (at(121), 0.0, reminds[:1] + [reset] + reminds[1:] + [done], last), \
            ('重建之後第一筆（130 秒那一筆）看得到的那一次讀就說一次、之後的跟沒改號的一樣', rebuilt)
        assert (down['reset_lag'], down['notices'], down['last'], down['reminders']) == (0.0, rebuilt['notices'], last, {k: 'said' for k in keys}), \
            ('重建的時候沒在跑、123 秒才重新開：新的資料庫還沒有紀錄時看不出來，第一筆看得到時說一次', down)
        book = sim.Recorded([{'id': k, 'ts': (base + timedelta(seconds=10 * k)).isoformat()} for k in (1, 2, 3, 4)], lambda: now, at(21))
        seen = []
        for now in (at(21), at(22), at(31), at(41)):
            seen.append(([r['id'] for r in book.visible()], book.upto(2)))
        assert seen == [([1, 2], {'id': 2, 'ts': (base + timedelta(seconds=20)).isoformat()}), ([], None), ([1], {'id': 1, 'ts': (base + timedelta(seconds=30)).isoformat()}),
                        ([1, 2], {'id': 2, 'ts': (base + timedelta(seconds=40)).isoformat()})] and book.renumbered == at(31), \
            ('重建那一刻看得到的之後都不見，之後的從 1 重新編號', seen)
        folder = next((run / 'tracking_rebuild').iterdir())
        kept = {name: (folder / name).read_text(encoding='utf-8') for name in ('notices.jsonl', 'progress.jsonl', 'track.json')}
        notes = [json.loads(x) for x in kept['notices.jsonl'].splitlines()]

        def rebuild_problems(name: str = '', text: str = '') -> list[str]:
            for k, v in kept.items():
                (folder / k).write_text(text if k == name else v, encoding='utf-8')
            return sim.against_rebuild(run / 'tracking_replay', run / 'tracking_rebuild', {'renumbered': at(131)})['problems']

        def lines(rows: list[dict]) -> str:
            return ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in rows)
        first = next(n for n in notes if n['kind'] == sim.walker.RESET)
        assert rebuild_problems() == [], rebuild_problems()
        assert rebuild_problems('notices.jsonl', lines([n for n in notes if n is not first])) == [
            '「資料庫重建」在重新編號之後 None 秒說（要有、最慢 3.0 秒）'], '沒說'

        def counted(resets: int) -> list[str]:
            return [x for x in sim.against_tracking(run, run / 'tracking_rebuild', meta, {'started': at(21)}, False, resets=resets)['problems']
                    if '資料庫重建' in x]
        rebuild_problems('notices.jsonl', lines(notes + [first]))
        assert counted(1) == ['「資料庫重建」要說 1 次，說了 2 次'], '說了兩次'
        rebuild_problems()
        assert counted(1) == [] and counted(0) == ['「資料庫重建」要說 0 次，說了 1 次'], '沒有重建卻說了'
        assert rebuild_problems('notices.jsonl', lines([dict(n, at=n['at'] + 4) if n is first else n for n in notes])) == [
            '「資料庫重建」在重新編號之後 4.0 秒說（要有、最慢 3.0 秒）'], '說晚了'
        assert rebuild_problems('notices.jsonl', lines([dict(n, at=n['at'] + 2) if n['kind'] == '完成' else n for n in notes])) == [
            '完成 晚了 2.00 秒'], '之後的通知晚了'
        assert rebuild_problems('notices.jsonl', lines([dict(n, text=n['text'] + '！') if n['kind'] == '完成' else n for n in notes]))[0].startswith(
            '其他的通知跟沒改號的不一樣'), '之後的通知不一樣'
        steps = [json.loads(x) for x in kept['progress.jsonl'].splitlines()]
        assert rebuild_problems('progress.jsonl', lines(steps[:-1])) == ['最後一則進度跟沒改號的不一樣'], '進度沒走完'
        assert rebuild_problems('track.json', kept['track.json'].replace('"status": "said"', '"status": "missed"', 1)) == [
            '提醒的狀態跟沒改號的不一樣'], '提醒的狀態不一樣'
        assert rebuild_problems() == []
        assert (sim.late(10.0, 5.0, None), sim.late(10.0, 5.0, 8.0), sim.late(10.0, 9.0, 8.0)) == (5.0, 2.0, 1.0), '重建之前的事件從唯讀帳號建好算'
        window = {'at': 4.0, 'reader': 6.0}
        assert (sim.outage(None, None), sim.outage([[5.0, 'x']], None), sim.outage([[5.0, 'x'], [9.0, 'y'], [9.5, 'z']], window)) == (
            [], ['5.0 讀不到事件資料庫：x'], ['9.5 讀不到事件資料庫：z']), '讀不到：沒有重建的一次都不能有；重建的只能在刪掉到唯讀帳號建好之後 3 秒之間'
        old_rows = [{'id': k, 'ts': (base + timedelta(seconds=k)).isoformat(), 'node': 'n', 'line': f'L{k}'} for k in (1, 2, 3)]
        new_rows = [dict(old_rows[2], id=1, ts=(base + timedelta(seconds=3)).isoformat().replace('+08:00', '.000000+08:00')),
                    {'id': 2, 'ts': (base + timedelta(seconds=9)).isoformat(), 'node': 'n', 'line': 'L9'}]
        assert [(r['id'], r['line']) for r in sim.merged(old_rows, new_rows)] == [(1, 'L1'), (2, 'L2'), (3, 'L3'), (4, 'L9')], \
            '合起來：之前的照原本的編號、之後的接在後面，兩邊都寫到的同一筆（同一刻寫法不同也算）只留一次'
        here = {'rounds': [{'steps': {'到站': ['x']}}]}
        mine = SimpleNamespace(walked={'rounds': [{'steps': {'授權': ['x']}}]})
        track, page = SimpleNamespace(board=None), SimpleNamespace(last={})
        assert not sim.arrived(track, page), '還沒開始追'
        track.board = SimpleNamespace(trackers=[mine])
        page.last = {'trackings': [{'view': here}]}
        assert not sim.arrived(track, page), '跟著跑的還沒讀到第一站到站'
        mine.walked = here
        assert sim.arrived(track, page) and not sim.arrived(track, SimpleNamespace(last={'trackings': [{'view': None}]})), \
            '兩個讀法（跟著跑的、網頁）都讀到第一站到站才重建'
        ix = sim.place_index(place_topology(), sim.place_cfg())

        def back(text: str, notice: bool = False) -> list[str]:
            return sim.track_back(text, 0.0, meta, ix, ['amr_07'], notice)
        mid = ('「S1 模擬」（2 站，做完 1 站）：在等下一步的紀錄（已等 1 秒）｜amr_07 停在 p0 號點「取貨甲」。走過的：送出 ✓ → 收下 ✓ → '
               '第 1 站 p0 號點「取貨甲」 ✓ 花了 1 分 40 秒')
        way = ('「S1 模擬」（2 站，做完 1 站）：第 2 站 p1 號點「送貨乙」還沒到站（已等 9 秒）｜amr_07 停在 p0 號點「取貨甲」。走過的：送出 ✓ → 收下 ✓ → '
               '第 1 站 p0 號點「取貨甲」 ✓ 花了 1 分 40 秒 → 第 2 站：交給派工 ✓ → 配到車 ✓ → 授權 ✓ → 有車接下 ✓')
        assert back(last) == [] and back(done, True) == [] and back(mid) == [] and back(way) == [], (back(last), back(done, True), back(mid), back(way))
        assert back(last.replace('（2 站）', '')) == [], '還沒讀到計畫：不寫共幾站'
        for wrong, said in ((last.replace('（2 站）', '（3 站）'), '寫了 3 站，送的是 2 站：'),
                            (last.replace('「S1 模擬」', '「S2 模擬」'), '名字不是送出那一筆的「S1 模擬」'),
                            (last.replace('第 2 站 p1 號點「送貨乙」', '第 2 站 p0 號點「取貨甲」'), "第 2 站寫 p0，送的是 ['p0', 'p1']"),
                            (last.replace('p0 號點「取貨甲」', 'p0 號點「取貨乙」'), '第 1 站的 p0 號點「取貨乙」跟拓樸對不上'),
                            (last.replace('✓ 花了 1 分 40 秒 → 第 2', '✓ 花了 1 分 41 秒 → 第 2'), '第 1 站寫花了 1 分 41 秒，照紀錄是 1 分 40 秒'),
                            (last.replace('送出 ✓', '寄出 ✓'), '步驟「寄出」不是卡上的'),
                            (mid.replace('在等下一步的紀錄', '還沒配車'), '等的步驟「配車」不是卡上的'),
                            (way.replace('還沒到站', '還沒靠站'), '等的步驟「靠站」不是卡上的'), (way.replace('做完 1 站', '做完 2 站'), '寫做完 2 站，走過的列了 1 站'),
                            (way.replace('：交給派工 ✓', '：派出 ✓'), '步驟「派出」不是卡上的'),
                            (way.replace('第 2 站 p1 號點「送貨乙」還沒', '第 2 站 p0 號點「取貨甲」還沒'), "第 2 站寫 p0，送的是 ['p0', 'p1']"),
                            (way.replace('｜amr_07', '｜amr_08'), '位置那一段的車不是資源監控列的：amr_08'),
                            (last.replace('完成 ✓', '作廢 ✗'), '結束寫「作廢」，卡上沒有'),
                            (last.replace('｜amr_07', '｜amr_08'), '位置那一段的車不是資源監控列的：amr_08'),
                            (last.replace('停在 p1 號點「送貨乙」', '停在 p7 號點「送貨乙」'), 'p7 號點不在拓樸上'),
                            (last.replace('停在 p1 號點「送貨乙」', '在 p9 號點「停車」往 p0 號點「取貨甲」的路上'), 'p9、p0 之間拓樸上沒有路段')):
            assert any(x.startswith(said) for x in back(wrong)), (said, back(wrong))
        assert any(x.startswith(f'完成的通知要有「{hms(260)}，送出後 4 分（') for x in back(done.replace(hms(260), hms(259)), True))
        assert '通知的開頭看不懂：完成了' in back('完成了', True)
        root = run / 'mine'
        whole = sim.replay(run, meta, root)
        assert sim.against_tracking(run, root, meta, whole, True)['problems'] == [], '重播的時間也在實際跑要的 3 秒裡'
        folder = next(root.iterdir())
        prog, notes, track_file = folder / 'progress.jsonl', folder / 'notices.jsonl', folder / 'track.json'
        keep = (prog.read_text(encoding='utf-8'), notes.read_text(encoding='utf-8'), track_file.read_text(encoding='utf-8'))
        said = [json.loads(x) for x in keep[1].splitlines()]
        lines, end = [json.loads(x) for x in keep[0].splitlines()], next(n['at'] for n in said if n['kind'] == '完成')

        def problems(progress: list | None = None, notices: str | None = None, live: bool = False, status: dict | None = None, **changed) -> list[str]:
            prog.write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in progress) if progress is not None else keep[0], encoding='utf-8')
            notes.write_text(keep[1] if notices is None else notices, encoding='utf-8')
            saved = json.loads(keep[2])
            for r in saved['reminders']:
                r['status'] = (status or {}).get(r['key'], r['status'])
            track_file.write_text(json.dumps(saved, ensure_ascii=False), encoding='utf-8')
            return sim.against_tracking(run, root, meta, {**whole, **changed}, live)['problems']

        def told(add: dict | None = None, drop: str = '', change: tuple = ()) -> str:
            """通知改一下寫回去：add 多一則、drop 拿掉那一個 id、change＝(id, {欄位: 值}) 改那一則。"""
            out = [n for n in said if n['id'] != drop] + ([add] if add else [])
            return ''.join(json.dumps({**n, **change[1]} if change and n['id'] == change[0] else n, ensure_ascii=False) + '\n' for n in out)
        first = said[0]
        assert problems(notices=told(add=said[-1])) == ["通知要剛好是 ['完成']，是 ['完成', '完成']"], '完成說了兩次'
        assert any(x.startswith('提醒 1:到站 要剛好說一次：到了 2 則') for x in problems(notices=told(add=first))), '提醒說了兩次'
        assert any(x.startswith('提醒 1:到站 要剛好說一次：到了 0 則') for x in problems(notices=told(drop=first['id']))), '提醒沒說'
        wrong = told(change=(first['id'], {'text': first['text'].replace(f'第 1 站 {p0}', f'第 1 站 {p1}')}))
        assert any(x.startswith('提醒 1:到站 要寫「') for x in problems(notices=wrong)), '站寫錯（評測照送的站與拓樸自己寫）'
        assert any('要在進度第一次有它的那一次讀' in x for x in problems(notices=told(change=(first['id'], {'at': first['at'] + 1})))), '晚一次讀才說'
        assert '提醒 2:到站 是 cancelled，卻說了' in problems(status={'2:到站': 'cancelled'}), '取消的說了'
        assert '提醒 2:到站 走完了還在等' in problems(notices=told(drop='提醒 2:到站'), status={'2:到站': 'waiting'}), '走完了還在等'
        assert any(x.startswith('提醒 1:到站 從事件到說了 6.00 秒，超過 3.0 秒')
                   for x in problems(notices=told(change=(first['id'], {'at': first['at'] + 5})), live=True)), '實際跑：提醒慢了'
        assert problems(progress=lines + [{**lines[-1], 'at': end + 5}]) == [f'走完之後還有進度（{end + 5:.1f}）'], '走完之後還寫進度'
        fewer = lines[:2] + [{**lines[0], 'at': (lines[1]['at'] + lines[2]['at']) / 2}] + lines[2:]
        assert any('到過的步驟變少了' in x for x in problems(progress=fewer)), '到過的步驟變少了'
        assert any('進度裡沒有出現過' in x for x in problems(progress=[x for x in lines if '完成 ✓' not in x['line']])), '有一步沒出現在進度裡'
        bare = [{**x, 'line': re.sub(r'（2 站(，做完 \d 站)?）', '', x['line'])} for x in lines]
        assert any('已經讀到計畫，開頭沒寫共幾站' in x for x in problems(progress=bare)), '讀到計畫之後要寫共幾站'
        assert lines[0]['view']['plan'] is None and lines[0]['line'].startswith('「S1 模擬」：還沒收下（') and lines[0]['line'].endswith('。走過的：送出 ✓'), ('收下還沒看得到：還不知道幾站', lines[0])
        assert problems(read_first=whole['started'] - 1)[0].startswith('讀網頁要在開始追之後'), '開始追之前讀網頁'
        assert problems(read_last=whole['finished'] + 1)[0].startswith('走完之後還在讀網頁'), '走完之後還在讀網頁'
        assert any('超過 3.0 秒' in x for x in problems(progress=[{**x, 'at': x['at'] + 5} for x in lines], live=True)), '實際跑：慢了'
        respelled = [{**x, 'view': json.loads(json.dumps(x['view'], ensure_ascii=False).replace('+08:00"', '.000000+08:00"'))} for x in lines]
        assert respelled != lines and problems(progress=respelled) == [], '同一刻寫法不同（資料庫讀到的、整份匯出的）：算同一個'
        assert problems() == [] and sim.against_tracking(run, run / 'none', meta, whole, False)['problems'][0].startswith('追蹤的存檔要剛好一個')
    ticks = iter(range(100))

    class Board:                                                       # 開始時先讀網頁（跟 tracking.Board.start 一樣）
        read_first = None

        def start(self, target: str):
            self.read_first = next(ticks)
            return {'started': 'x'} if target == 'S1 模擬' else None
    board = Board()
    at = sim.begin(board, 'S1 模擬', lambda: next(ticks))
    assert at is not None and at < board.read_first and sim.begin(Board(), '別的', lambda: next(ticks)) is None, \
        '開始的時間是說的那一刻：開始時讀網頁在它之後'
    runs = sorted((sim.ROOT / 'runs').glob('*/meta.json'), reverse=True) if (sim.ROOT / 'runs').is_dir() else []
    real = next((p.parent for p in runs if (p.parent / 'api' / 'live.jsonl').exists()
                 and json.loads(p.read_text(encoding='utf-8')).get('document')), None)
    if real:                                                           # 本機錄好的 S1（不進版控）：重播追蹤也要每一步都對
        meta = json.loads((real / 'meta.json').read_text(encoding='utf-8'))
        meta['flow'] = sim.against_flow([json.loads(x) for x in (real / 'events.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()], meta)
        with tempfile.TemporaryDirectory() as tmp:
            got = sim.against_tracking(real, Path(tmp) / 'r', meta, sim.replay(real, meta, Path(tmp) / 'r'), False)
            spoken = sim.against_spoken(Path(tmp) / 'r', Path(tmp) / 's', sim.replay(real, meta, Path(tmp) / 's', spoken=True))
            cut = sim.cancel_cut(meta)
            gone = sim.against_cancel(real, Path(tmp) / 'c', meta, sim.replay(real, meta, Path(tmp) / 'c', cancel=cut), cut)
        assert got['problems'] == [] and len(got['notices']) == 5 and got['reminders'] == {k: 'said' for k in sim.occasion_keys(meta)}, \
            (real, got['problems'], got['reminders'])
        assert gone['problems'] == [], (real, gone['problems'])
        assert spoken['problems'] == [] and len(spoken['asked']) == len(got['reminders']), (real, spoken['problems'])


def t_status():
    base = TRACK_BASE

    def at(sec: float) -> float:
        return (base + timedelta(seconds=sec)).timestamp()

    def hms(sec: float) -> str:
        return (base + timedelta(seconds=sec)).astimezone().strftime('%H:%M:%S')
    road = 'amr_07：在 p9 號點「停車」往 m1 號點的路上；手上有工作包「S1 模擬」，要去 p0 號點「取貨甲」。'
    last = ('「S1 模擬」（2 站）：送出 ✓ → 收下 ✓ → 第 1 站 p0 號點「取貨甲」 ✓ 花了 1 分 40 秒 → 第 2 站 p1 號點「送貨乙」 ✓ 花了 1 分 40 秒 → 完成 ✓')
    done = f'- 通知：「S1 模擬」完成 ✓ {hms(260)}，送出後 4 分（第 1 站 1 分 40 秒、第 2 站 1 分 40 秒）'
    real = sim.status.ask

    def answered(change, run: Path, meta: dict) -> list[str]:
        """技能的回答被 change 改過（模擬寫錯的那一份）時，逐秒的核對指出的。"""
        sim.status.ask = lambda parts, target, source, get, now: change(real(parts, target, source, get, now), target)
        try:
            return sim.status_report(run, meta)['problems']
        finally:
            sim.status.ask = real
    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp)
        meta = track_run(run)
        # 規則 1：每一秒問車與那一包，跟同一秒的位置那一句、背景的追蹤那一則一樣（送出看得到之前 21 秒對不到那一包；走完之後 20 秒）
        got = sim.status_report(run, meta)
        assert got['problems'] == [], got['problems']
        assert {k: got[k] for k in ('seconds', 'robots', 'package', 'before', 'done', 'no_web', 'no_moving')} == {
            'seconds': 281, 'robots': 562, 'package': 260, 'before': 21, 'done': 20, 'no_web': 0, 'no_moving': 0}, got
        assert got['examples']['robot_on_road'] == f'[PASS] amr_07 現在在哪（網頁的資料是 {hms(100)} 的）\n{road}\n還要多久：照排程約 22 秒後到 p0 號點「取貨甲」（{hms(122)}）。\n連線：在線（系統收得到它的狀態）。', got['examples']
        assert got['examples']['package_done'] == f'[PASS] 「S1 模擬」已經走完（事件讀到 {hms(260)}）\n{last}\n做完了沒：做完了（{hms(260)}），做的車是 amr_07。\n誰送的、幾點送的：紀錄裡沒有寫是誰，{hms(20)}。\n{done}', got['examples']
        # 答錯了各指出：車的句子還是編號、開頭沒寫網頁的資料時間、背景還沒開始追就對到那一包、走完的通知少了、走著的那一行跟背景不一樣
        for change, want in ((lambda g, t: {**g, 'say': g['say'].replace('「S1 模擬」', 'WP_0815')} if g.get('say') else g, '問 amr_07：要'),
                             (lambda g, t: {**g, 'text': g['text'].replace('（網頁的資料是', '（')} if g['kind'] == 'robot' else g, '問 amr_07：要'),
                             (lambda g, t: {**g, 'robots': {'amr_07': g['robots']['amr_07']}} if g['kind'] == 'robots' else g, '問每一台：要'),
                             (lambda g, t: {**g, 'text': g['text'].rsplit('\n', 1)[0]} if g['kind'] == 'robots' else g, '問每一台：要'),
                             (lambda g, t: {**g, 'kind': 'thing'} if g['kind'] is None else g, '背景還沒開始追，問「S1 模擬」卻對到了'),
                             (lambda g, t: {**g, 'notices': []} if g.get('status') == 'done' else g, '問「S1 模擬」：背景是'),
                             (lambda g, t: {**g, 'line': g['line'].split('｜')[0]} if g.get('status') == sim.walker.TRACKING else g,
                              '問「S1 模擬」：背景是')):
            assert any(want in p for p in answered(change, run, meta)), want
        # 網頁沒錄到的那一秒：要說讀不到網頁（說了別的指出）
        lines = (run / 'api' / 'live.jsonl').read_text(encoding='utf-8').splitlines()
        cut = json.loads(lines[105])
        cut['resources'] = {'status': 503, 'error': 'HTTP Error 503'}
        (run / 'api' / 'live.jsonl').write_text('\n'.join(lines[:105] + [json.dumps(cut)] + lines[106:]) + '\n', encoding='utf-8')
        got = sim.status_report(run, meta)
        assert (got['problems'], got['no_web'], got['robots']) == ([], 1, 560), got
        assert any('網頁沒錄到，要說讀不到網頁' in p for p in answered(
            lambda g, t: {**g, 'text': g['text'].replace('[ERROR] 讀不到網頁', '[PASS] 看起來沒事')}, run, meta)), '網頁沒錄到'
        # 只有在走的（排程）沒錄到的那一秒：照樣答（位置只照即時狀態）、開頭寫那一頁讀不到（第四十三次）；沒寫、或沒缺卻寫了都指出
        cut = json.loads(lines[105])
        cut['schedule'] = {'status': 404, 'error': 'HTTP Error 404: Not Found'}
        (run / 'api' / 'live.jsonl').write_text('\n'.join(lines[:105] + [json.dumps(cut)] + lines[106:]) + '\n', encoding='utf-8')
        got = sim.status_report(run, meta)
        assert (got['problems'], got['no_web'], got['no_moving'], got['robots']) == ([], 0, 1, 562), got
        note, seen = '；在走的路段讀不到（/api/schedule：讀不到），位置只照即時狀態）', {}

        def keep(g, t):
            if note in g['text']:
                seen.setdefault(t, g['text'])
            return g
        assert answered(keep, run, meta) == [] and sorted(seen) == ['S1 模擬', 'amr_07', 'amr_08', '全部'], seen
        assert seen['amr_07'].split('\n')[0] == f'[PASS] amr_07 現在在哪（網頁的資料是 {hms(105)} 的{note}', seen
        assert seen['S1 模擬'].split('\n')[0].endswith(f'網頁的資料是 {hms(105)} 的{note}'), seen
        assert any('（在走的沒錄到，開頭要寫）' in p for p in answered(
            lambda g, t: {**g, 'text': g['text'].replace(note, '）')}, run, meta)), '沒寫在走的那一頁讀不到'
        assert any('問 amr_07：要' in p for p in answered(
            lambda g, t: {**g, 'text': g['text'].replace(' 的）', ' 的' + note, 1)} if g['kind'] == 'robot' else g, run, meta)), '沒缺卻寫了'
        (run / 'api' / 'live.jsonl').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        # 規則 9：實際跑時問的（每一站在路上一次、做完 STATUS_SETTLE 秒之後一次），跟那幾秒錄的與跟著跑的追蹤（tracking/）比
        parts, moments, asked = sim.status_parts(), {at(105): '1:路上', at(215): '2:路上', at(260 + sim.STATUS_SETTLE + 1): '完成'}, []

        def each(board, source, get, now: float) -> None:
            if now in moments:
                r, p = (real(parts, who, source, get, now) for who in ('amr_07', 'S1 模擬'))
                asked.append({'key': moments[now], 'at': now, 'robot': 'amr_07', 'robot_text': r['text'], 'robot_say': r.get('say'),
                              'package_text': p['text'], 'package_line': p.get('line'), 'package_status': p.get('status'),
                              'package_notices': p.get('notices'), 'script_at': now, 'script_sec': 0.5, 'script': r['text']})
        sim.replay(run, meta, run / 'tracking', each=each)
        good = sim.against_asked(run, meta, asked)
        assert good['problems'] == [] and [a['key'] for a in good['asked']] == ['1:路上', '2:路上', '完成'], good
        assert good['asked'][0]['robot'].split('\n')[1] == road, good['asked'][0]

        def bad(n: int, **changed) -> list[str]:
            return sim.against_asked(run, meta, [{**a, **changed} if i == n else a for i, a in enumerate(asked)])['problems']
        assert bad(0, robot_say=road.replace('p9 號點「停車」往 m1 號點', 'm1 號點往 p0 號點「取貨甲」')) == [
            f'1:路上（{at(105):.1f}）問 amr_07 跟錄的不一樣：{asked[0]["robot_text"]}'], bad(0, robot_say='x')
        assert bad(1, script=asked[0]['script']) == [f'2:路上（{at(215):.1f}）技能的腳本問 amr_07 跟錄的不一樣：{asked[0]["script"]}']
        assert bad(1, script='[ERROR] 讀不到網頁 http://127.0.0.1:9') and bad(0, robot_text=asked[0]['robot_text'].replace('[PASS] amr_07', '[PASS] amr_08'))
        assert bad(2, package_notices=[]) == [f'完成（{at(264):.1f}）問那一包跟跟著跑的追蹤不一樣：{asked[2]["package_text"]}']
        assert bad(0, package_line=asked[1]['package_line']) and bad(1, package_status='done') and bad(2, package_line=last + '｜amr_07 停在 p1 號點「送貨乙」')
        assert sim.against_asked(run, meta, asked[:2])['problems'] == ["要問的是 ['1:路上', '2:路上', '完成']，問了 ['1:路上', '2:路上']"]
        assert sim.against_asked(run, meta, asked, 'OperationalError: 連不上')['problems'] == ['OperationalError: 連不上']


def t_remind_ask():
    import remind_ask
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rows = [{'id': 1, 'ts': 't1', 'code': 'A', 'fields': {'package': 'pk-0001'}, 'line': 'A'},
                {'id': 2, 'ts': 't2', 'code': 'B', 'fields': {'task': '名字', 'package': 'pk-0001'}, 'line': 'B 名字'},
                {'id': 3, 'ts': 't3', 'code': 'C', 'fields': {'robot': 'r1'}, 'line': 'C'}]
        got = remind_ask.again(rows, 'pk-0001', '名字', ('pk-0002', '別的'))
        assert [(r['id'], r['code'], r['fields']) for r in got] == [
            (1, 'A', {'package': 'pk-0001'}), (2, 'A', {'package': 'pk-0002'}), (3, 'B', {'task': '名字', 'package': 'pk-0001'}),
            (4, 'B', {'task': '別的', 'package': 'pk-0002'}), (5, 'C', {'robot': 'r1'})] and got[3]['line'] == 'B 別的', \
            ('再做一包：帶著那一包的抄一份、緊接著原來那一筆、編號重排，包的編號與名字換掉；不帶的不抄', got)
        service = remind_ask.wms_world_service(tmp / 'w', tmp / 'j')
        occ = {o['key']: o for o in service.occasions()}

        def card(key: str | None = None, by: str = 'AI') -> dict:
            o = occ.get(key)
            return {'by': by, 'pick': {'id': o['id'], 'key': key, 'text': o['text']}} if o else {'by': by, 'none': '沒有對到'}
        s = {'want': {'key': '2:揀貨'}}
        assert remind_ask.grade(s, card('2:揀貨'), service) == '' and remind_ask.grade({'want': {'none': True}}, card(), service) == ''
        assert remind_ask.grade({**s, 'by': '程式'}, card('2:揀貨'), service) == '該程式對到的叫了 AI'
        assert remind_ask.grade(s, card('2:裝箱'), service) == f'該挑 2:揀貨，挑了「{occ["2:裝箱"]["text"]}」'
        assert remind_ask.grade(s, card(), service) == '該挑 2:揀貨，說「沒有對到」'
        assert remind_ask.grade({'want': {'none': True}}, card('1:揀貨'), service) == f'該說沒有，挑了「{occ["1:揀貨"]["text"]}」'
        whole = {'want': {'whole': True}}                       # 說的是整個走完：要照實說本來就會通知，說沒有、挑一個都不算
        assert remind_ask.grade(whole, {'by': '程式', 'none': '本來就會通知', 'whole': True}, service) == ''
        assert remind_ask.grade(whole, card(), service) == '該說走完本來就會通知，說「沒有對到」'
        assert remind_ask.grade(whole, card('1:揀貨'), service) == f'該說走完本來就會通知，挑了「{occ["1:揀貨"]["text"]}」'
        cond = {'engine': 'check', 'thing': '車', 'which': '', 'need': '', 'text': '全部的車的充電中變了',      # 接上定期檢查之後挑到條件（第一百零一次）
                'spec': {'kind': 'now', 'thing': '車', 'which': '', 'field': 'is_charging', 'below': None}}
        also = {'want': {'none': True, 'also': [{'check': {'thing': '車', 'which': '', 'kind': 'now', 'field': 'is_charging', 'below': None}}]}}
        picked = {'by': 'AI', 'pick': {'id': track.CHECK_ID + 'rmf_dispatch', 'key': '9', 'text': cond['text']}}
        assert remind_ask.grade(also, picked, service, cond) == '', '答案的 also 寫了這一個條件：算對'
        assert remind_ask.grade(s, picked, service, cond) == f'挑了定期檢查的條件「{cond["text"]}」', '答案沒寫條件：挑到條件就不對'
        other = dict(cond, spec=dict(cond['spec'], field='battery_pct'), text='全部的車的電量變了')
        assert remind_ask.grade(also, picked, service, other) == '挑了定期檢查的條件「全部的車的電量變了」', '條件不是答案寫的那一個（欄位不同）'
        need = dict(cond, spec=None, need='低於多少', text='全部的車的電量低於多少（還沒說數字）')
        assert remind_ask.grade(also, {'by': 'AI', 'need': '還少一個數字'}, service, need) == f'挑了定期檢查的條件「{need["text"]}」', '還少數字的也算挑了'
        try:
            code = remind_ask.main(['--fake', '--runs', '1', '--out', str(tmp / 'out')])
        except SystemExit as e:
            if '沒有錄好的 S1' not in str(e):
                raise
            print('   （這台沒有錄好的 S1：remind_ask 整個跑的那一段略過）')
            return
        n = len(json.loads(remind_ask.DATA.read_text(encoding='utf-8'))['sentences'])
        report = (tmp / 'out' / 'report.md').read_text(encoding='utf-8')
        assert code == 0 and f'規則 3（每一句每一次都對）：達到——{n}/{n}' in report, report


FAKE_CONSOLE = """<!doctype html><html><body style="margin:0">
<div id="userBox"></div><div id="loginOverlay" style="position:fixed;inset:0;background:#eee;z-index:9"></div>
<button class="tab-btn" data-tab="map" onclick="draw()">map</button>
<div id="topoStage" style="position:absolute;left:100px;top:50px;width:800px;height:600px">
<svg id="topoSvg" width="800" height="600" style="display:block"></svg></div>
<script>
let topoRobots = {};
function showLogin() { document.getElementById('userBox').classList.remove('show'); document.getElementById('loginOverlay').style.display = 'flex'; }
function submitLogin() { document.getElementById('userBox').classList.add('show'); document.getElementById('loginOverlay').style.display = 'none'; }
function fitTopo() {}
function draw() {
  let s = '';
  for (let i = 0; i < 21; i++) s += '<circle cx="' + (10 + 30 * i) + '" cy="20" r="3"></circle>';
  document.getElementById('topoSvg').innerHTML = s + '<g id="robotLayer"><circle cx="400" cy="300" r="8" data-robot="r1"></circle></g>';
  topoRobots = {r1: {x: 1.0, y: 2.0, theta: 0.5}};
}
setTimeout(showLogin, 300);
</script></body></html>"""   # look.py capture 的網頁那段用：跟調度系統的網頁同樣的元素與函式名稱，打開 0.3 秒後才知道沒登入（同它的 /api/me）


def t_look():
    import look
    # 挑位置：照名稱排序先挑第一個，之後每次挑離已經挑的最遠的（一樣遠的取名稱在前的）
    pts = [('B', 1.0, 0.0, 1), ('A', 0.0, 0.0, 0), ('C', 5.0, 0.0, 2), ('D', 2.0, 0.0, 3), ('E', 3.0, 0.0, 4)]
    assert [p[0] for p in look.pick_foci(pts, 3)] == ['A', 'C', 'D'], look.pick_foci(pts, 3)
    assert [p[0] for p in look.pick_foci(pts[:2], 8)] == ['A', 'B'], '點不夠時有幾個挑幾個'
    # 朝向 → 畫面的方向（網頁的地圖 y 朝上）；離斜 45° 15° 以內不問
    assert [look.heading_word(math.radians(d)) for d in (0, 89, 180, 270, -90, 20)] == ['右', '上', '左', '下', '下', '右']
    assert look.heading_word(math.radians(40)) is None and look.heading_word(math.radians(135 + 14)) is None and look.heading_word(None) is None
    # 在不在區域裡、離邊多遠
    sq = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]
    assert look.inside(sq, 2, 2) and not look.inside(sq, 5, 2) and abs(look.to_edge(sq, 2, 0.2) - 0.2) < 1e-9
    # 判分：名稱照最長的對（區名「往FR取貨」不會再算成站名 FR取貨）；只寫了答案的那一個才算對；說看不清楚、沒給答案的另算
    names = ['FR取貨', 'FL取貨', '往FR取貨', '站點那排']
    st, zn = {'FR取貨', 'FL取貨'}, {'往FR取貨', '站點那排'}
    cases = [('station', '15 FL取貨', 'FL取貨', st, '對'), ('station', 'fl取貨旁邊', 'FL取貨', st, '對'),
             ('station', 'FL取貨 或 FR取貨', 'FL取貨', st, '錯'), ('station', '在往FR取貨那一區', 'FR取貨', st, '錯'),
             ('station', '不在站旁邊', look.NOT_HERE, st, '對'), ('station', '不在站旁邊，靠近 FR取貨', look.NOT_HERE, st, '錯'),
             ('station', '看不清楚', 'FL取貨', st, '看不清楚'), ('station', '看不清楚，可能是 FR取貨', 'FL取貨', st, '錯'),
             ('station', '72', 'FL取貨', st, '錯'),
             ('zone', '在 64 站點那排 容量 2 裡', '站點那排', zn, '對'), ('zone', '不在', '不在', zn, '對'),
             ('zone', '往FR取貨', '站點那排', zn, '錯'),
             ('heading', '朝右', '右', set(look.WORDS), '對'), ('heading', '畫面上的 tb1 車頭朝右', '右', set(look.WORDS), '對'),
             ('heading', '右上', '右', set(look.WORDS), '錯'), ('heading', '看不清楚', '上', set(look.WORDS), '看不清楚')]
    for kind, said, key, mine, want in cases:
        assert look.judge(kind, said, key, names, mine) == want, (kind, said, key, look.judge(kind, said, key, names, mine))
    # 框：中心離答案 10 cm 內算中；答案不在最後的圖裡算挑錯格
    r = {'boxes': [{'center': [1.05, 2.0]}], 'finals': [{'rect': [0, 0, 3, 3]}]}
    assert look.judge_box([1.0, 2.0], r)[0] and look.judge_box([1.0, 2.2], r)[:1] == (False,) and \
        look.judge_box([5, 5], {'boxes': [], 'finals': [{'rect': [0, 0, 3, 3]}]}) == (False, None, False)
    # 挑哪幾張：停著（4 秒內動不到 0.1 m）而且離有名字的點 1 m 內、在走（動 0.3 m 以上）而且 2 m 以上，每一段的中間那一張
    topo = {'nodes': [{'name': 'S1', 'x': 0.0, 'y': 0.0}, {'name': '', 'x': 3.0, 'y': 0.0}, {'name': 'S2', 'x': 10.0, 'y': 0.0}],
            'zones': [{'type': 'traffic_zone', 'name': 'Z', 'points': [[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]},
                      {'type': 'keepout', 'name': None, 'points': [[4, 4], [5, 4], [5, 5], [4, 4]]}]}
    xs = [0.0] * 5 + [1.0, 2.5, 4.0, 5.5, 7.0, 8.5] + [10.0] * 5
    frames = [{'k': k, 'at': 2.0 * k, 'robots': {'r1': {'x': x, 'y': 0.0, 'theta': 0.0}, 'r2': {'x': None, 'y': None}}}
              for k, x in enumerate(xs)]
    got = look.choose(frames, 'r1', topo)
    assert [(p['k'], p['keys']['station'], p['keys']['zone']) for p in got] == [(3, 'S1', 'Z'), (8, look.NOT_HERE, '不在'), (14, 'S2', '不在')], got
    assert all(p['keys']['heading'] == '右' for p in got)
    near_edge = [{'k': k, 'at': 2.0 * k, 'robots': {'r1': {'x': 0.75, 'y': 0.0, 'theta': math.pi / 2}}} for k in range(4)]
    got = look.choose(near_edge, 'r1', topo)       # 停在管制區裡、離邊 0.25 m：這一張不問管制區
    assert [(p['k'], p['keys']['station'], p['keys']['zone'], p['keys']['heading']) for p in got] == [(3, 'S1', None, '上')], got
    # 整個跑一次（不叫模型，照答案回）：web 用假的拍的（三張）；site 在這台有匯出的地圖套件時跑
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shots = tmp / 'look_shots'
        (shots / 'frames').mkdir(parents=True)
        from PIL import Image
        for fr in frames:
            Image.new('RGB', (64, 36), (255, 255, 255)).save(shots / 'frames' / f'{fr["k"]:03d}.png')
        (shots / 'frames.json').write_text(json.dumps({'robot': 'r1', 'frames': frames}), encoding='utf-8')
        (shots / 'topology.json').write_text(json.dumps(topo), encoding='utf-8')
        assert look.main(['web', '--shots', str(shots), '--fake', '--out', str(tmp / 'web')]) == 0
        report = (tmp / 'web' / 'report.md').read_text(encoding='utf-8')
        n = 3 * 3 * len(look.ROUNDS)
        assert f'- 切塊放大：對 {n}/{n}' in report and '——達到' in report, report
        # capture 的網頁那段（這台有 Chrome 時）：假的調度系統網頁，打開時先問登入了沒、沒登入就用登入畫面蓋住整頁
        chrome = look.browser.chrome_path()
        if not chrome:
            print('   （這台沒有 Chrome：capture 的網頁那段略過）')
        else:
            (tmp / 'console.html').write_text(FAKE_CONSOLE, encoding='utf-8')
            page = look.browser.Page(chrome, str(tmp / 'browser'), 1000, 700)
            try:
                assert look.open_map(page, (tmp / 'console.html').as_uri()) == [100, 50, 800, 600]
                png, fr, why = look.shoot(page)
                assert why is None and png[:4] == b'\x89PNG' and fr['robots'] == {'r1': {'x': 1.0, 'y': 2.0, 'theta': 0.5}}, (why, fr)
                assert [round(v) for v in fr['px']['r1']] == [500, 350, 16], fr['px']
                page.js('showLogin()')       # 拍的時候登入畫面又跳出來（網頁重新啟動過）：那一張不留、重新登入
                png, fr, why = look.shoot(page)
                assert (fr, why) == (None, '登入畫面') and page.js(look.LOGGED_IN), (fr, why)
            finally:
                page.close()
        try:
            path = look.deployed_map()
        except SystemExit:
            print('   （這台沒有匯出的調度系統原始碼：site 整個跑的那一段略過）')
            return
        assert path.exists(), path
        assert look.main(['site', '--fake', '--out', str(tmp / 'site')]) == 0
        report = (tmp / 'site' / 'report.md').read_text(encoding='utf-8')
        assert '——達到' in report and '挑錯格（答案不在最後的圖裡）：0/' in report, report


def web_replay(run: Path, meta: dict, say: bool = False) -> tuple[list[dict], dict]:
    """網頁跟著跑、照紀錄的時間重播（時鐘、資料庫、網頁同 sim.replay）：真的網頁追蹤（agent_core/background/track.py——對話框的「/track <名字>」、背景的 tick、
    /api/tracking/state 給的狀態），像 sim.Page 那樣：還沒開始時每秒打一次，開始之後每秒 tick、每 TRACK_POLL 秒讀一次狀態，狀態裡列出
    sim.REMIND_AT 就點一次（網頁的按鈕走的 track.action；〈st4r〉規則 2；say：用說的設——Service.ask 說 sim.REMIND_SAY，假的 AI 照答案挑，
    按「對」帶那一筆的編號，〈st4r2〉規則 6），走完就停 → ([每一次讀到的 {at, **狀態}], {started, finished, answer, reminded})；
    網頁的存檔寫在 run/tracking_web/files。"""
    cfg = sim.place_cfg()
    rows = [json.loads(x) for x in (run / 'events.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    lines = [json.loads(x) for x in (run / 'api' / 'live.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    topo = json.loads((run / 'api' / 'before' / f'{sim.route_name(cfg["topology"]["get"])}.json').read_text(encoding='utf-8'))['body']
    now = {'at': lines[0]['at'], 'line': lines[0]}

    def clock() -> float:
        return now['at']

    def get(path: str):
        if path == cfg['topology']['get']:
            return topo
        got = now['line'].get(sim.route_name(path)) or {}
        return got.get('body') if got.get('status') == 200 else None
    board = sim.track_board(run / 'tracking_web' / 'files', sim.Recorded(rows, clock), get, clock)
    kept, service = dict(track._service), track.Service([track.Group(board, 24, '工作包')], str(run / 'tracking_web' / 'remind_jobs'))
    track._service['it'] = service
    states, page = [], {'started': None, 'finished': None, 'answer': {}, 'reminded': {}}
    try:
        for line in lines:
            now.update(at=line['at'], line=line)
            if page['started'] is None:
                _, stream = track.run_track(meta['document']['task'])     # 對話框的「/track <名字>」交給的那一段（〈mc1〉）
                page['answer'] = next((e for e in stream if e.get('channel') == 'track'), {})
                if not page['answer'].get('started'):
                    continue
                page['started'] = line['at']
            else:
                service.tick()
            for k in range(round(1 / sim.TRACK_POLL)):
                now['at'] = line['at'] + k * sim.TRACK_POLL
                states.append({'at': now['at'], **service.state()})
                listed = next((t for t in states[-1]['trackings'] if sim.REMIND_AT in {o['key'] for o in t['options'] or []}), None)
                if not page['reminded'] and listed and say:
                    aim = next(o for o in service.occasions() if o['key'] == sim.REMIND_AT)
                    card = service.ask(sim.REMIND_SAY, sim.answer_key(f'「{aim["name"]}」{aim["text"]}'), lambda _note: None)
                    page['reminded'] = {'at': now['at'], 'said': sim.REMIND_SAY, 'card': card, 'ask_ms': 0, 'answer': track.action(
                        'remind', {'id': card['pick']['id'], 'key': card['pick']['key'], 'ask': card['ask']})}
                elif not page['reminded'] and listed:
                    page['reminded'] = {'at': now['at'], 'answer': track.action('remind', {'id': listed['id'], 'key': sim.REMIND_AT})}
                if any(t['status'] != 'tracking' for t in states[-1]['trackings']):
                    page['finished'] = now['at']
                    return states, page
        return states, page
    finally:
        track._service.clear()
        track._service.update(kept)


def t_web():
    wait = sim.WAIT_RE
    t0 = TRACK_BASE.timestamp()
    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp)
        meta = track_run(run)
        states, page = web_replay(run, meta)
        folder = run / 'tracking_web'
        mine = next((folder / 'files').iterdir())
        saved = [json.loads(x) for x in (mine / 'progress.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
        notes = (mine / 'notices.jsonl').read_text(encoding='utf-8')

        def problems(changed: list | None = None, notices: str | None = None, **more) -> list[str]:
            (folder / 'states.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in (states if changed is None else changed)),
                                                 encoding='utf-8')
            (mine / 'notices.jsonl').write_text(notes if notices is None else notices, encoding='utf-8')
            return sim.against_web(run, meta, {**page, **more})['problems']

        def edited(change) -> list[dict]:
            out = json.loads(json.dumps(states, ensure_ascii=False))
            change(out)
            return out
        assert problems() == [], problems()
        got = sim.against_web(run, meta, page)
        assert (page['started'], page['finished'], got['polls'], got['done_lag']) == (t0 + 21, t0 + 261, len(states), 1.0), \
            ('送出看得到的那一秒就開始、完成看得到的那一秒狀態就走完', page, got['polls'], got['done_lag'])
        assert got['lags'] and all(v[:2] == [1.0, 1.0] for v in got['lags'].values()), ('每一步：看得到之後的那一次 tick、緊接著的那一次讀狀態', got['lags'])
        assert got['notices'] == [json.loads(x)['text'] for x in notes.splitlines()] and got['notices'][0].startswith(
            f'「S1 模擬」第 2 站 p1 號點「送貨乙」到站 ✓ ') and got['notices'][1].startswith('「S1 模擬」完成 ✓'), got['notices']
        assert (page['reminded']['answer'], got['remind_lag']) == ({'wait': '第 2 站 p1 號點「送貨乙」到站'}, 1.0), \
            ('〈st4r〉規則 2：列出來就點、看得到之後的那一次 tick 就說', page['reminded'], got['remind_lag'])
        assert got['last'] == saved[-1]['line'] and states[-1]['trackings'][0]['status'] == 'done', got['last']

        def latest(at: float) -> str:
            return [x for x in saved if x['at'] <= at][-1]['line']
        moved = [x['trackings'][0] for x in states if x['trackings'][0]['line'] != latest(x['trackings'][0]['at'])]
        assert moved and all(wait.sub('', t['line']) == wait.sub('', latest(t['at'])) for t in moved), \
            '狀態裡的「等了幾秒」照讀的時候算（存檔照舊是步驟或位置變了才寫一則），其他一樣'
        assert len(saved) < len({x['trackings'][0]['line'] for x in states}), '存檔的則數比狀態裡出現過的句子少（等了幾秒不寫存檔）'
        counts = [len(x['trackings'][0]['notices']) for x in states]
        assert counts == sorted(counts) and counts[-2:] == [1, 2] and states[counts.index(1)]['at'] == t0 + 231, \
            '提醒在第 2 站到站看得到的那一秒才有、完成的通知在走完的那一次才有'

        late = problems([{**x, 'at': x['at'] + 5} for x in states])
        assert any('超過 3.0 秒' in x for x in late) and any(x.startswith('完成的通知到網頁的狀態 6.0 秒') for x in late) \
            and any(x.startswith('提醒 2:到站 到網頁的狀態 6.0 秒') for x in late), late
        assert any(x.startswith('網頁跟著跑：沒有點到提醒 2:到站') for x in problems(reminded={'at': t0, 'answer': {'problem': 'x'}})), '沒有點到'
        change = next(i for i in range(1, len(states)) if wait.sub('', states[i]['trackings'][0]['line']) != wait.sub('', states[i - 1]['trackings'][0]['line']))

        def stale(out: list) -> None:
            out[change]['trackings'][0]['line'] = out[change - 1]['trackings'][0]['line']
        assert any('狀態的那一則跟存檔最新的一則不一樣' in x for x in problems(edited(stale))), '存檔已經有新的一則，狀態還是舊的'
        waiting = next(i for i, x in enumerate(states) if wait.search(x['trackings'][0]['line']))

        def longer(out: list) -> None:
            out[waiting]['trackings'][0]['line'] = wait.sub('（已等 99 秒）', out[waiting]['trackings'][0]['line'])
        assert problems(edited(longer)) == [], '只有「等了幾秒」不一樣不算錯'

        def twice(out: list) -> None:
            out[-1]['trackings'][0]['notices'] *= 2
        assert any('同一個通知出現兩次' in x for x in problems(edited(twice))), '同一個通知出現兩次'

        def silent(out: list) -> None:
            for x in out:
                x['trackings'][0]['notices'] = []
        quiet = problems(edited(silent))
        assert any(x.startswith('狀態裡的通知跟存檔不一樣') for x in quiet) and any(x.startswith('完成的通知到網頁的狀態 None 秒') for x in quiet), quiet

        def unfinished(out: list) -> None:
            out[-1]['trackings'][0]['status'] = 'tracking'
        assert '最後讀到的不是走完、或跟存檔最後一則不一樣' in problems(edited(unfinished)), '最後沒有走完'

        def double(out: list) -> None:
            out[50]['trackings'].append(dict(out[50]['trackings'][0]))
        assert any('狀態裡這一包要剛好一個，有 2 個' in x for x in problems(edited(double))), '同一包出現兩個'

        def unseen(out: list) -> None:
            for x in out:
                x['trackings'][0]['view']['steps'].pop('完成', None)
        assert any(x.startswith('狀態裡沒有出現過：完成') for x in problems(edited(unseen))), '有一步沒在狀態裡出現過'
        assert '網頁跟著跑：OSError: x' in problems(error='OSError: x'), '跟著跑的程式出錯'
        assert any(x.startswith('網頁跟著跑：沒有開始追（最後一次打「/track」回的：{"problem": "讀不到事件資料庫：x"}')
                   for x in problems(started=None, answer={'problem': '讀不到事件資料庫：x'})), '一直沒開始：寫出最後一次回的'
        assert any(x.startswith('網頁的存檔：通知要剛好是') for x in problems(notices=notes * 2)), '網頁自己的存檔照第一段的規則核對'
        none = problems([])
        assert '最後讀到的不是走完、或跟存檔最後一則不一樣' in none and any(x.startswith('狀態裡沒有出現過') for x in none), none
        assert problems() == []
    with tempfile.TemporaryDirectory() as tmp:          # 〈st4r2〉規則 6：用說的設（假的 AI 照答案挑、按「對」）——到了的那一則附上那一句
        run = Path(tmp)
        meta = track_run(run)
        states, page = web_replay(run, meta, say=True)
        (run / 'tracking_web' / 'states.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in states), encoding='utf-8')
        got = sim.against_web(run, meta, page)
        assert got['problems'] == [] and got['remind_lag'] == 1.0 and page['reminded']['card']['by'] == 'AI' \
            and got['notices'][0].endswith(f'｜你說：「{sim.REMIND_SAY}」'), (got['problems'], page['reminded'], got['notices'])
        other = {**page['reminded'], 'said': '別的話'}
        assert sim.against_web(run, meta, {**page, 'reminded': other})['problems'] == [f'提醒 2:到站 要附上你說的那一句：{got["notices"][0]}'], \
            '附的不是說的那一句'
        mine = {**page['reminded'], 'card': {**page['reminded']['card'], 'by': '程式'}}
        assert sim.against_web(run, meta, {**page, 'reminded': mine})['problems'][0].startswith(f'網頁跟著跑：說「{sim.REMIND_SAY}」要叫 AI、挑到 2:到站'), \
            '用說的那一句沒叫 AI'
        # 〈說提醒〉規則 5：用一般的話設（程式對到的也行）——對話欄的順序照網頁串流的事件：交辦那一則、「對嗎？」那一張、AI 的回覆、還沒按的那一句
        stream = [{'channel': 'chat', 'role': 'user', 'text': sim.TALK_SAY}, {'channel': 'chat', 'role': 'assistant', 'text': '交辦給領域 session。'},
                  {'channel': 'track', 'ask': {'ask': 'x'}}, {'channel': 'tool', 'text': '[PASS] …'}, {'channel': 'chat', 'role': 'assistant', 'text': '已經設好提醒了。'},
                  {'channel': 'track', 'note': '提醒還沒開始等。'}]
        assert sim.talk_shown(stream) == {'shown': ['reply', 'ask', 'reply', 'note'], 'reply': '已經設好提醒了。', 'note': '提醒還沒開始等。'}, sim.talk_shown(stream)
        talk = {**mine, 'talk': True, 'tracked': [meta['package']], **sim.talk_shown(stream)}
        cases = run / 'tracking_web' / 'logs' / 'cases'              # 網頁留下的一句話一份（agent_core/records/cases.py；Page 跑完複製過來）
        cases.mkdir(parents=True)
        line = {'id': '20261222_101500', 'kind': 'turn', 'said': sim.REMIND_SAY, 'reply': talk['reply'],
                'jobs': {'gate_jobs': ['a'], 'domain_jobs': ['b'], 'remind_jobs': ['c']}}
        kept = lambda *rows: (cases / '202612.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in rows), encoding='utf-8')
        kept({**line, 'said': f'/track {sim.S1_TASK}'}, line, {'id': line['id'], 'kind': 'feedback', 'good': True})
        assert sim.against_web(run, meta, {**page, 'reminded': talk})['problems'] == []
        for rows in ((), (line, line), ({**line, 'reply': '別的'},), ({**line, 'jobs': {'gate_jobs': ['a']}},)):
            kept(*rows)
            bad = sim.against_web(run, meta, {**page, 'reminded': talk})['problems']
            assert len(bad) == 1 and bad[0].startswith('用一般的話設提醒：一句話一份要剛好一行'), (rows, bad)
        kept(line)
        for change, want in (({'tracked': [meta['package'], 'pk-別的']}, '用一般的話設提醒：在追的要只有送的那一包'),
                             ({'shown': ['reply', 'ask', 'reply']}, '用一般的話設提醒：先有「對嗎？」、回覆裡或下面要說還沒按'),
                             ({'shown': ['reply', 'note']}, '用一般的話設提醒：先有「對嗎？」、回覆裡或下面要說還沒按')):
            bad = sim.against_web(run, meta, {**page, 'reminded': {**talk, **change}})['problems']
            assert len(bad) == 1 and bad[0].startswith(want), (change, bad)
        # 照領域手冊做的：還要按「對」寫在回覆裡，下面沒有另一句；接著每一節各問一句——照那一節做、記的跟回的一樣、做不到的直接說
        said = '問你：「我會在 第 2 站到站 時提醒你。對嗎？」——你在輸入框上面按了「對」才開始等。'
        asked = [{'section': s, 'said': q, 'reply': '現在做不到：只能看。' if s == '要改調度系統的' else f'（{q}的回答）', 'ms': 2000} for s, q in sim.TALK_ASKS]
        rows = [{'id': str(k), 'kind': 'turn', 'said': a['said'], 'reply': a['reply'], 'book': [a['section'] + '（那一節）'], 'flags': [], 'jobs': {}} for k, a in enumerate(asked)]
        whole = {**talk, 'shown': ['reply', 'ask', 'reply'], 'reply': said, 'note': '', 'asks': asked}
        kept({**line, 'reply': said}, *rows)
        assert sim.against_web(run, meta, {**page, 'reminded': whole})['problems'] == [] and len({s for s, _ in sim.TALK_ASKS}) == 5
        # 那一包正在追：問它到哪的照「在追的」那一則答也對；可是每一節至少有一句照手冊做
        for k, want in ((1, []), (0, ['真的網頁上問：〈車在哪〉沒有一句照手冊做'])):
            kept({**line, 'reply': said}, *[{**r, 'book': [], 'action': '照地圖回'} if n == k else r for n, r in enumerate(rows)])
            assert sim.against_web(run, meta, {**page, 'reminded': whole})['problems'] == want
        for k, change, want in ((1, {'book': ['手冊沒有']}, "手冊的節是 ['手冊沒有']"), (1, {'flags': ['查不到']}, "標了 ['查不到']"), (2, {'reply': '別的'}, '回覆跟記的不一樣')):
            kept({**line, 'reply': said}, *[{**r, **change} if n == k else r for n, r in enumerate(rows)])
            bad = sim.against_web(run, meta, {**page, 'reminded': whole})['problems']
            assert len(bad) == 1 and bad[0] == f'真的網頁上問：問「{asked[k]["said"]}」：{want}', bad
        kept({**line, 'reply': said}, *[{**r, 'reply': '取消好了。'} if r['said'] == '把 S1 取消' else r for n, r in enumerate(rows)])
        assert sim.talk_asked(run / 'tracking_web', [{**asked[-1], 'reply': '取消好了。'}]) == ['問「把 S1 取消」：沒有說做不到']
    with tempfile.TemporaryDirectory() as tmp:          # sim.Page 那一條線：複製的專案開得起網頁、打得進「/track」，讀不到資料庫照實回、停得掉
        keep = {k: os.environ.get(k) for k in ('PGSERVICEFILE', 'PGPASSFILE')}
        os.environ['PGSERVICEFILE'], os.environ['PGPASSFILE'] = str(Path(tmp) / 'none.conf'), str(Path(tmp) / 'none')   # 離線：連線設定檔不存在
        copies = set(Path(tempfile.gettempdir()).glob('cah_rmf_web_*'))
        try:
            page = sim.Page(Path(tmp), 'S1 模擬')
            page.start()
            deadline = time.time() + 60
            while not page.answer and page.is_alive() and time.time() < deadline:
                time.sleep(0.2)
            answer = page.answer
            page.finish()
        finally:
            for k, v in keep.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        log = Path(tmp) / 'tracking_web' / 'server.log'
        assert page.error == '' and not page.is_alive(), (page.error, log.read_text(encoding='utf-8')[-800:] if log.exists() else '')
        assert str(answer.get('problem', '')).startswith('讀不到事件資料庫：'), answer
        assert (page.started, page.polls, (Path(tmp) / 'tracking_web' / 'states.jsonl').read_text(encoding='utf-8')) == (None, 0, ''), \
            '沒開始就不讀狀態'
        assert set(Path(tempfile.gettempdir()).glob('cah_rmf_web_*')) == copies, '複製的專案跑完刪掉'


def t_watch_frames():
    """每秒錄的那一行帶著即時畫面最新的一幀（框架討論紀錄〈問現況〉第 0 步：錄下來的那一秒要答得出工作包的問題）：
    還沒收到照實寫原因；連線斷了等一下重連、接著收；Watch 每一行多一格（鍵是路由名 ws）。"""
    got = sim.Frames().take()
    assert got == {'status': None, 'body': '還沒收到即時畫面'}, got
    batches = [[{'n': 1}, {'n': 2}], [{'n': 3}]]

    class FakeWs:
        made = 0

        def __init__(self, svc, base, path):
            assert svc is not None and base == sim.WEB and path == '/api/ws', (base, path)
            self.batch = batches[FakeWs.made] if FakeWs.made < len(batches) else []
            FakeWs.made += 1

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def frames(self, duration=None):
            assert duration == sim.FRAMES_MAX_SEC, duration
            for data in self.batch:
                yield 0.0, data

        def end_text(self):
            return '那端關閉了連線'

    real = sim.api_common.WsStream
    sim.api_common.WsStream = FakeWs
    try:
        frames = sim.Frames()
        frames.start()
        deadline = time.time() + 6
        while time.time() < deadline and not (frames.count >= 3 and frames.take().get('error')):   # 第二條連線收完、結束的原因也記下了
            time.sleep(0.05)
        frames.finish()
    finally:
        sim.api_common.WsStream = real
    got = frames.take()
    assert frames.count == 3 and FakeWs.made >= 2 and got['status'] == 200 and got['body'] == {'n': 3} and got['age'] >= 0, \
        (frames.count, FakeWs.made, got)
    assert got.get('error') == '那端關閉了連線', ('斷了還在重連：照樣給最後那一幀、附原因', got)
    real_http = sim.http
    sim.http = lambda method, path, *a, **k: (200, {'path': path}, '')
    try:
        with tempfile.TemporaryDirectory() as d:
            fake = SimpleNamespace(path='/api/ws', take=lambda: {'status': 200, 'body': {'frame': 7}, 'age': 0.2})
            watch = sim.Watch(Path(d), ('/api/resources', '/api/schedule'), every=0.05, frames=fake)
            watch.start()
            time.sleep(0.4)
            watch.finish()
            lines = [json.loads(x) for x in (Path(d) / 'api' / 'live.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
            plain = sim.Watch(Path(d) / 'plain', ('/api/resources',), every=0.05)
            plain.start()
            time.sleep(0.2)
            plain.finish()
            old = [json.loads(x) for x in (Path(d) / 'plain' / 'api' / 'live.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    finally:
        sim.http = real_http
    assert lines and all(x['ws'] == {'status': 200, 'body': {'frame': 7}, 'age': 0.2} and x['resources']['body'] == {'path': '/api/resources'}
                         and x['schedule']['status'] == 200 for x in lines), lines[:2]
    assert old and all(set(x) == {'at', 'resources'} for x in old), ('沒有 frames 的照舊只錄路由', old[:2])


def t_bad_fleet():
    import bad_fleet
    plan = bad_fleet.Plan(['amr_07', 'p0'])
    assert plan.moves('amr_07') and plan.publishes('amr_07') and plan.command('amr_07', 'authorize') == 'pass'
    assert plan.apply({'robot': 'amr_07', 'do': 'mute'}) is None
    assert not plan.publishes('amr_07') and plan.moves('amr_07'), '斷線：照走（手上那一站開完），只是收發不到'
    assert [plan.command('amr_07', c) for c in ('authorize', 'cancel', 'confirm')] == ['drop'] * 3
    assert plan.apply({'robot': 'amr_07', 'do': 'unmute'}) is None and plan.publishes('amr_07')
    plan.apply({'robot': 'amr_07', 'do': 'ignore_auth'})
    assert plan.command('amr_07', 'authorize') == 'ignore' and plan.command('amr_07', 'cancel') == 'pass'
    plan.apply({'robot': 'amr_07', 'do': 'answer_auth'})
    plan.apply({'robot': 'amr_07', 'do': 'freeze'})
    assert not plan.moves('amr_07') and plan.publishes('amr_07'), '走不動：照樣回報'
    plan.apply({'robot': 'amr_07', 'do': 'unfreeze'})
    assert plan.moves('amr_07') and plan.reported('amr_07') == ''
    plan.apply({'robot': 'amr_07', 'do': 'fail'})
    assert plan.reported('amr_07') == 'fail' and plan.command('amr_07', 'authorize') == 'ignore', '壞了不接新的工作'
    assert plan.command('amr_07', 'cancel') == 'recovery' and plan.reported('amr_07') == 'recovery', '壞了收到取消：改回報 recovery 等現場復位'
    assert plan.command('amr_07', 'cancel') == 'pass' and plan.command('amr_07', 'authorize') == 'ignore'
    plan.apply({'robot': 'amr_07', 'do': 'reset'})
    assert plan.reported('amr_07') == '' and plan.command('amr_07', 'authorize') == 'pass'
    assert plan.take_step_failure('p0') is None
    assert plan.apply({'robot': 'p0', 'do': 'fail_step', 'times': 2, 'error_code': 'E_GRIP', 'retryable': False}) is None
    assert plan.take_step_failure('p0') == {'error_code': 'E_GRIP', 'retryable': False}
    assert plan.take_step_failure('p0') == {'error_code': 'E_GRIP', 'retryable': False} and plan.take_step_failure('p0') is None
    plan.apply({'robot': 'p0', 'do': 'fail_step'})
    assert plan.take_step_failure('p0') == {'error_code': bad_fleet.STEP_ERROR, 'retryable': True}, '沒給：一次、預設的錯誤碼、能重試'
    assert plan.apply({'robot': 'zz', 'do': 'mute'}).startswith('沒有這台車')
    assert plan.apply({'robot': 'p0', 'do': 'jump'}).startswith('不認得的指令')
    for bad in (0, -1, 1.5, True, '2'):
        assert '1 以上的整數' in plan.apply({'robot': 'p0', 'do': 'fail_step', 'times': bad}), bad
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'cmd.jsonl'
        assert bad_fleet.read_new(path, 0) == ([], [], 0), '還沒有檔案：什麼都沒有'
        path.write_text('{"robot": "p0", "do": "mute"}\nnot json\n[1]\n\n{"robot": "p0", "do": "unm', encoding='utf-8')
        good, bad, offset = bad_fleet.read_new(path, 0)
        assert good == [{'robot': 'p0', 'do': 'mute'}] and bad == ['not json', '[1]'], (good, bad)
        assert offset == len('{"robot": "p0", "do": "mute"}\nnot json\n[1]\n\n'.encode('utf-8')), '還沒寫完的最後一行留到下一次'
        with open(path, 'a', encoding='utf-8') as f:
            f.write('ute"}\n')
        assert bad_fleet.read_new(path, offset) == ([{'robot': 'p0', 'do': 'unmute'}], [], path.stat().st_size)


def t_checks_real():
    """定期檢查（agent_core/background/checks.py）照真的讀法檔（rmf.service.json 的 interruptions 查法、checks 與 check_add 兩節）：一筆寫成程式的一行
    （狀況的白話與編號、等級、車、工作包的名字、開始多久前；解除的寫列了多久）、只是告知的（S14 移位避讓中）不說、清單算不出來（available 是 false）
    不當成解除。工作包的名字照 check_add 一節寫的工作包清單（packages 查法、名字是 task）查（推來的事件收起來之前是監看學的）；工作包清單讀不到寫原樣。
    重播與核對用 incidents.py checks 那一段（replay_checks、checks_check），核對抓得到漏說的，兩次讀之間出現又消失的列成觀察（量法 B′）。"""
    import incidents
    base = datetime(2026, 12, 26, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))
    at = lambda t: (base + timedelta(seconds=t)).timestamp()                          # noqa: E731
    hms = lambda t: (base + timedelta(seconds=t)).astimezone().strftime('%H:%M:%S')    # noqa: E731
    pkg = 'a1b2c3d4-0000-4000-8000-000000000001'
    offline = {'key': 'robot:tb1:offline', 'situation': 'S2', 'kind': 'offline', 'level': 'warning', 'robot': 'tb1', 'package': pkg, 'since': at(10),
               'detail': {'held': ['62']}, 'actions': ['clear_offline']}
    yielding = {'key': 'robot:tb2:yielding', 'situation': 'S14', 'kind': 'yielding', 'level': 'info', 'robot': 'tb2', 'package': '', 'since': at(30),
                'detail': {'with': 'tb1', 'spot': '7'}, 'actions': []}
    package = {'package_id': pkg, 'task': 'S9 測試', 'status': 'RUNNING', 'station_index': 0, 'station_count': 2, 'stations': ['8', '9'],
               'current_item': {'item_id': pkg + '::0::0::e5f6a7b8-1', 'station': '8', 'status': 'DISPATCHED', 'robot_id': 'tb1', 'waiting_for_robot': False,
                                'assign_amr': ''}, 'updated_at': at(1), 'iteration': 0}
    live = [{'at': at(t), 'interruptions': {'status': 200, 'body': {'available': not 100 <= t < 107, 'stamp': at(t), 'ages': {},
                                                                     'items': ([offline] if 10 <= t < 80 else []) + ([yielding] if 30 <= t < 40 else [])}},
             'ws': {'status': 200, 'body': {'orchestrtor': {'step_counter': 100 + t, 'packages': [package]}, 'overpending_tasks': [], 'raw_tasks': [],
                                            'processing_tasks': [], 'buffer_tasks': [], 'robots': []}}}
            for t in range(-5, 200)]
    got = incidents.replay_checks(live)
    lines = [(round(ln['at'] - at(0)), ln['new'], ln['gone']) for ln in got['checks'].state['lines']]
    assert lines == [(14, ['robot:tb1:offline'], []), (84, [], ['robot:tb1:offline'])], lines
    assert got['checks'].state['lines'][0]['text'] == f'「要人處理」{hms(14)}：\n多了 1 件：\n- 車離線（S2）｜等級 注意｜車 tb1｜工作包「S9 測試」｜開始 4 秒前', got['checks'].state['lines'][0]
    assert got['checks'].state['lines'][1]['text'].endswith('- 車離線（S2）｜等級 注意｜車 tb1｜工作包「S9 測試」（列了 1 分 10 秒）'), got['checks'].state['lines'][1]
    assert incidents.checks_check(live, got) == ([], []), incidents.checks_check(live, got)
    assert got['checks'].state['items']['要人處理']['problem'] == '', '清單算不出來的那幾秒之後讀到了，不留讀不到'
    bare = incidents.replay_checks([{k: v for k, v in x.items() if k != 'ws'} for x in live])      # 工作包清單沒錄到（讀不到）：寫原樣
    assert f'｜工作包 {pkg}｜' in bare['checks'].state['lines'][0]['text'], bare['checks'].state['lines'][0]['text']
    gone = got['checks'].state['lines'].pop()             # 核對抓得到：漏說了解除
    assert incidents.checks_check(live, got)[0] == [f'沒說到：robot:tb1:offline 解除 {hms(80)}'], incidents.checks_check(live, got)
    got['checks'].state['lines'].append(gone)
    # 量法 B′（第九十次）：兩次讀之間出現又消失的（定期看本來就看不到）不算沒過、列成觀察
    blip = lambda key, t, **v: dict({'key': key, 'situation': 'S10', 'kind': 'x', 'level': 'warning', 'robot': '', 'package': '', 'since': at(t),   # noqa: E731
                                     'detail': {}, 'actions': []}, **v)
    live2 = [dict(x, interruptions={'status': 200, 'body': dict(x['interruptions']['body'], items=x['interruptions']['body']['items']
                                                                  + ([blip('robot:tb1:x', 11, robot='tb1')] if round(x['at'] - at(0)) == 11 else [])
                                                                  + ([blip('package:p9:x', 121, package='p9-other')] if round(x['at'] - at(0)) == 121 else []))})
             for x in live]
    got2 = incidents.replay_checks(live2)
    assert incidents.checks_check(live2, got2) == ([], [f'robot:tb1:x 只列了 1 秒（{hms(11)}～{hms(12)}），每 5 秒讀一次看不到',
                                                        f'package:p9:x 只列了 1 秒（{hms(121)}～{hms(122)}），每 5 秒讀一次看不到']), incidents.checks_check(live2, got2)


def t_checks_mine_real():
    """定期檢查你加的（③b 後半，設計筆記 2.299）照真的讀法檔（rmf.service.json 的 check_add 一節、robots 與 packages 兩個查法）與錄到的車斷線的樣子
    （量法 M3、M4 轉成的測試）：太久沒動（全部還沒做完的工作包、1 分鐘、每 5 秒）在「要人處理」的清單列著那台車的時候不說——車被除名之後清單上那一筆不再寫工作包，
    靠讀法檔寫的相關的東西（負責的車）認得出來（拿掉這個關係就在清單還列著的時候說）；清單拿掉之後第一次看說一次、寫從幾點起沒變；換了一步重算、做完不再看。
    內建那一項說的跟沒加的時候一樣。"""
    import incidents
    from agent_core.background import checks
    base = datetime(2026, 12, 26, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))
    at = lambda t: (base + timedelta(seconds=t)).timestamp()                          # noqa: E731
    hms = lambda t: (base + timedelta(seconds=t)).astimezone().strftime('%H:%M:%S')    # noqa: E731
    pkg = 'a1b2c3d4-0000-4000-8000-000000000001'                                       # 照錄到的車斷線（20261226 offline）：10 秒斷線、66 秒除名、80 秒回來
    item, item2 = pkg + '::0::0::e5f6a7b8-1', pkg + '::1::0::e5f6a7b8-1'

    def offline(t):                                      # 除名之後（66 起）清單上那一筆不再寫工作包，跟錄到的一樣
        return {'key': 'robot:tb1:offline', 'situation': 'S2', 'kind': 'offline', 'level': 'warning', 'robot': 'tb1', 'package': pkg if t < 66 else '',
                'since': at(10), 'detail': {'held': ['62']}, 'actions': ['clear_offline']}

    def package(t):
        first = t < 92
        return {'package_id': pkg, 'task': 'S9 測試', 'status': 'RUNNING' if t < 150 else 'COMPLETED', 'station_index': 0 if first else 1, 'station_count': 2,
                'stations': ['8', '9'], 'current_item': {'item_id': item if first else item2, 'station': '8' if first else '9', 'status': 'DISPATCHED', 'robot_id': 'tb1',
                                                         'waiting_for_robot': False, 'assign_amr': ''}, 'updated_at': at(1 if first else 92), 'iteration': 0}
    live = [{'at': at(t),
             'interruptions': {'status': 200, 'body': {'available': True, 'stamp': at(t), 'ages': {}, 'items': [offline(t)] if 10 <= t < 80 else []}},
             'resources': {'status': 200, 'body': {'available': True, 'age_sec': 0.0, 'stamp': at(t), 'occupancies': [], 'stations': [],
                                                    'robots': [{'robot_id': 'tb1', 'seen': True, 'online': not 10 <= t < 80, 'battery_pct': 85, 'is_charging': False}]}},
             'ws': {'status': 200, 'body': {'orchestrtor': {'step_counter': 100 + t, 'packages': [package(t)] if t >= 1 else []}, 'overpending_tasks': [], 'raw_tasks': [],
                                            'processing_tasks': [], 'buffer_tasks': [], 'robots': []}}}
            for t in range(-5, 200)]
    still = {'kind': 'still', 'thing': '工作包', 'which': '', 'minutes': 1, 'every': 5}
    power = {'kind': 'now', 'thing': '車', 'which': 'tb1', 'field': 'battery_pct', 'below': 30, 'every': 60}
    got = incidents.replay_checks(live, mine=(still, power))
    c = got['checks']
    assert [it['name'] for it in c.items] == ['要人處理', '工作包停超過 1 分鐘', 'tb1 的電量（%）低於 30'], [it['name'] for it in c.items]
    said = [(ln['check'], round(ln['at'] - at(0))) for ln in c.state['lines']]
    assert said == [('要人處理', 14), ('要人處理', 84), ('工作包停超過 1 分鐘', 84)], said
    text = c.state['lines'][-1]['text']
    assert text.startswith(f'「工作包停超過 1 分鐘」{hms(84)}：\n停在同一步超過 1 分鐘：\n- 工作包「S9 測試」｜') and text.endswith(f'負責的車 tb1｜{hms(4)} 起沒變'), text
    plain = incidents.replay_checks(live)
    assert [ln['text'] for ln in plain['checks'].state['lines']] == [ln['text'] for ln in c.state['lines'] if ln['check'] == '要人處理'], '內建那一項說的跟沒加的時候一樣'
    # 拿掉讀法檔寫的相關的東西（工作包的負責的車）：除名之後那一筆不再寫工作包，清單還列著車就說了（量法 M3 第一次沒過的樣子）
    real = checks.kinds_from
    checks.kinds_from = lambda spec: (lambda k, b: ({n: dict(v, **{'with': {}}) for n, v in k.items()}, b))(*real(spec))
    try:
        bare = incidents.replay_checks(live, mine=(still,))
    finally:
        checks.kinds_from = real
    assert [round(ln['at'] - at(0)) for ln in bare['checks'].state['lines'] if ln['check'] == '工作包停超過 1 分鐘'] == [69], bare['checks'].state['lines']


def t_checks_said_real():
    """用說的設定期檢查與記了某一種事件（框架討論紀錄第一百次）照真的讀法檔（rmf.service.json 的 check_add 一節寫的 events）、真的事件字典與資料地圖〈事件〉的關係
    （量法 4 轉成的測試）：句子交給背景監看的那一支（track.Service.ask），程式對到一個條件才收；按「對」存的跟用點的那幾欄重播出來一樣（則數、時間、字，用說的多最後一行
    「你說：…」）；記了警告、錯誤只說到那台車、等級對的那幾筆，寫字典的意思；第一次看之前記的不算；要 AI 才挑得出來的照實記成沒過。
    變成某個值（待辦 #205，讀法檔 check_add 的車寫的 becomes）：「tb1 離線就叫我」「任何一台車暫停派遣中就叫我」程式自己挑、按「對」存的跟用點的重播出來一樣。"""
    import incidents
    base = datetime(2026, 12, 27, 9, 0, 0, tzinfo=timezone(timedelta(hours=8)))
    at = lambda t: (base + timedelta(seconds=t)).timestamp()                          # noqa: E731
    hms = lambda t: (base + timedelta(seconds=t)).astimezone().strftime('%H:%M:%S')    # noqa: E731
    robots = lambda t: [{'robot_id': 'tb1', 'seen': True, 'online': t < 100, 'battery_pct': 85 if t < 90 else 25, 'is_charging': False},   # noqa: E731
                        {'robot_id': 'tb2', 'seen': True, 'online': True, 'battery_pct': 85, 'is_charging': False, 'held': t >= 100}]
    live = [{'at': at(t), 'interruptions': {'status': 200, 'body': {'available': True, 'stamp': at(t), 'ages': {}, 'items': []}},
             'resources': {'status': 200, 'body': {'available': True, 'age_sec': 0.0, 'stamp': at(t), 'occupancies': [], 'stations': [], 'robots': robots(t)}},
             'ws': {'status': 200, 'body': {'orchestrtor': {'step_counter': 100 + t, 'packages': []}, 'overpending_tasks': [], 'raw_tasks': [], 'processing_tasks': [],
                                            'buffer_tasks': [], 'robots': []}}}
            for t in range(0, 120)]

    def rec(i, t, code, level, **fields):
        return {'id': i, 'ts': (base + timedelta(seconds=t)).isoformat(), 'node': 'x', 'level': level, 'code': code, 'fields': fields, 'line': code}
    events = [rec(1, -10, 'REG_ROBOT_OFFLINE', 'warn', robot='tb1', prev='IDLE'),                 # 第一次看之前記的：不算
              rec(2, 20, 'REG_ROBOT_OFFLINE', 'warn', robot='tb1', prev='IDLE'), rec(3, 21, 'RSM_STALLED', 'warn', robot='tb2', resource='r', reason='offline'),
              rec(4, 22, 'PRD_ROBOT_FAILED', 'error', robot='tb1', err='x', detail='y'), rec(5, 23, 'REG_STARTED', 'info', robots='tb1,tb2')]
    got = incidents.said_vs_clicked(live, events, ('tb1 電量低於 30 叫我', 'tb1 有警告的時候跟我說', 'tb1 一出錯誤就叫我', 'tb1 離線就叫我', '任何一台車暫停派遣中就叫我'))
    assert got['problems'] == [] and [sp['name'] for sp in got['said']] == ['tb1 的電量（%）低於 30', 'tb1 記了警告', 'tb1 記了錯誤', 'tb1 的在線變成「離線」',
                                                                         '全部的車變成「暫停派遣中」'], got
    meaning = sim.dictionary_events()['REG_ROBOT_OFFLINE']['meaning'].split('。')[0]
    texts = [ln['text'] for ln in got['lines']]
    assert texts[0] == f'「tb1 記了警告」{hms(59)}：\n記了警告 1 筆：\n- {hms(20)} REG_ROBOT_OFFLINE｜車 tb1｜{meaning}\n你說：「tb1 有警告的時候跟我說」', texts
    assert texts[1].startswith(f'「tb1 記了錯誤」{hms(59)}：\n記了錯誤 1 筆：\n- {hms(22)} PRD_ROBOT_FAILED｜車 tb1｜') and texts[1].endswith('\n你說：「tb1 一出錯誤就叫我」'), texts
    assert texts[2:] == [f'「tb1 的電量（%）低於 30」{hms(119)}：\n低於 30 了：\n- 車 tb1｜電量（%） 25（上一次 85）\n你說：「tb1 電量低於 30 叫我」',
                         f'「tb1 的在線變成「離線」」{hms(119)}：\n變成「離線」了：\n- 車 tb1｜在線 離線（上一次 在線）\n你說：「tb1 離線就叫我」',
                         f'「全部的車變成「暫停派遣中」」{hms(119)}：\n變成「暫停派遣中」了：\n- 車 tb2｜暫停派遣中 是（上一次 沒有）\n你說：「任何一台車暫停派遣中就叫我」'], texts
    problems = incidents.said_specs(live, events, ('tb2 的狀態變了跟我說',))[1]
    assert len(problems) == 1 and problems[0].startswith('「tb2 的狀態變了跟我說」程式沒有對到一個條件'), problems


def t_incidents():
    import incidents
    events = sim.dictionary_events()
    spec = incidents.load_spec()
    assert incidents.spec_problems(spec, events) == [], incidents.spec_problems(spec, events)
    assert set(spec) == set(incidents.SCENARIOS), '每一個劇本都有規則、都有程式'
    wrong = {'a': {'title': 't', 'auto_dispatch': {}, 'chain': ['NO_SUCH_CODE|REG_ROBOT_OFFLINE'],
                   'core': [{'code': 'NO_SUCH_CODE'}, {'code': 'REG_ROBOT_OFFLINE', 'fields': {'robot': '$fault', 'colour': 'x'}},
                            {'code': 'DST_ROBOT_EVICTED', 'fields': {'robot': '$fault'}, 'each': True}]},
             'b': {'title': 't'}}
    got = incidents.spec_problems(wrong, events)
    for want in ('a：core 的 NO_SUCH_CODE', 'a：REG_ROBOT_OFFLINE 沒有欄位 colour', 'a：DST_ROBOT_EVICTED 寫了 each',
                 'a：chain 的 NO_SUCH_CODE', 'b：少了 auto_dispatch、core、chain'):
        assert any(g.startswith(want) for g in got), (want, got)
    assert len(got) == 5, got
    t0 = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(hours=8)))

    def ev(n, code, sec, level='warn', **fields):
        return {'id': n, 'ts': (t0 + timedelta(seconds=sec)).isoformat(), 'level': level, 'code': code, 'fields': {k: str(v) for k, v in fields.items()}}
    pkg = 'WP_0815'
    who = {'fault': 'amr_07', 'package': pkg, 'muted': ['m1', 'm2']}
    assert incidents.fits(ev(1, 'X', 0, task=f'{pkg}::0::1::ab'), {'task': '$package'}, who), '工作的編號帶著工作包'
    assert not incidents.fits(ev(1, 'X', 0, package='other'), {'package': '$package'}, who)
    assert not incidents.fits(ev(1, 'X', 0, package=pkg), {'package': '$package'}, {}), '還不知道工作包時不算'
    assert incidents.fits(ev(1, 'X', 0, robot='m2', prev='OFFLINE'), {'robot': '$muted', 'prev': 'OFFLINE'}, who)
    assert incidents.fits(ev(1, 'X', 0, robot='amr_07'), {'robot': '$robot'}, {'robot': 'amr_07'}), '沒出事的劇本記下要看的那台'
    assert not incidents.fits(ev(1, 'X', 0, robot='amr_07'), {'robot': '$robot'}, who), '還不知道是哪一台時不算'
    assert not incidents.fits(ev(1, 'X', 0, robot=''), {'robot': '$fault'}, {}), '還不知道出事的那台時不算（空的欄位也不算對到）'
    assert not incidents.fits(ev(1, 'X', 0, robot='amr_07'), {'robot': '$muted'}, who)
    rows = [ev(1, 'ERC_STARTED', 0, 'info'), ev(2, 'DST_ROBOT_EVICTED', 1, robot='amr_07'), ev(3, 'REG_ROBOT_OFFLINE', 2, robot='amr_07'),
            ev(4, 'REG_ROBOT_OFFLINE', 3, robot='p0'), ev(5, 'DST_ROBOT_EVICTED', 70, robot='amr_07'),
            ev(6, 'REG_ROBOT_STATUS', 80, 'info', robot='amr_07', prev='OFFLINE', next='IDLE')]
    core = spec['offline']['core']
    # 現場的設定打開 K（離線回來後重新確認）：離線之後記開始等它回來，回來停在那一站當成做完、整包做完（第八十七次）
    k_rows = (rows[:4] + [ev(41, 'ORC_RECONNECT_WATCH', 6, 'info', robot='amr_07', package=pkg, item=f'{pkg}::0::0::a', station='p0')] + rows[4:]
              + [ev(61, 'ORC_RECONNECT_ASSUMED_DONE', 91, robot='amr_07', package=pkg, station='p0'), ev(62, 'ORC_PACKAGE_DONE', 130, 'info', package=pkg)])
    ok = incidents.core_check(k_rows, core, who)
    assert ok['problems'] == [] and [i.get('id') for i in ok['items']] == [3, 41, 5, 6, 61, 62], ok
    late = incidents.core_check(k_rows[:6], core, who)
    assert late['problems'] and '只有 0 筆' in late['problems'][0] and 'REG_ROBOT_STATUS' in late['problems'][0], late
    k_off = incidents.core_check(rows, core, who)['problems']
    assert k_off[0].startswith('ORC_RECONNECT_WATCH') and any(p.startswith('ORC_RECONNECT_ASSUMED_DONE') for p in k_off), 'K 關著時錄的（第八十六次那一段）不算錄成'
    early = incidents.core_check([rows[1], rows[2]], core, who)
    assert any('DST_ROBOT_EVICTED' in p for p in early['problems']), '在上一項之前的那一筆不算'
    twice = [{'code': 'DST_AUTH_TIMEOUT', 'fields': {'robot': '$fault'}, 'min': 2}]
    assert incidents.core_check([ev(1, 'DST_AUTH_TIMEOUT', 0, robot='amr_07')], twice, who)['problems'], '要 2 筆只有 1 筆'
    assert incidents.core_check([ev(1, 'DST_AUTH_TIMEOUT', 0, robot='amr_07'), ev(2, 'DST_AUTH_TIMEOUT', 20, robot='amr_07')], twice, who)['items'][0]['id'] == 2
    each = [{'code': 'REG_ROBOT_OFFLINE', 'fields': {'robot': '$muted'}, 'each': True, 'within_sec': 10}]
    both = [ev(1, 'REG_ROBOT_OFFLINE', 0, robot='m1'), ev(2, 'REG_ROBOT_OFFLINE', 4, robot='m2'), ev(3, 'REG_ROBOT_OFFLINE', 5, robot='m1')]
    assert incidents.core_check(both, each, who) == {'items': [{'code': 'REG_ROBOT_OFFLINE', 'count': 2, 'first': both[0]['ts'], 'span_sec': 4.0}], 'problems': []}
    assert incidents.core_check(both[:1], each, who)['problems'] == ['REG_ROBOT_OFFLINE：m2 沒有']
    slow = [both[0], ev(2, 'REG_ROBOT_OFFLINE', 12, robot='m2')]
    assert '超過 10 秒' in incidents.core_check(slow, each, who)['problems'][0]
    assert incidents.core_check(both, each, {})['problems'] == ['REG_ROBOT_OFFLINE：沒有停發的車（劇本沒走到出事那一步）'], '劇本在出事之前就停了：照實說、不當掉'
    since = incidents.epoch_of(rows[2]['ts'])
    chain = incidents.chain_report(rows, ['REG_ROBOT_OFFLINE', 'RSM_STALLED', 'DST_AUTH_ABORTED|DST_ROBOT_EVICTED'], since)
    assert chain['missing'] == ['RSM_STALLED'] and chain['in_order'] and chain['steps'][2]['id'] == 5, chain
    assert not incidents.chain_report(rows, ['REG_ROBOT_STATUS', 'REG_ROBOT_OFFLINE'], 0)['in_order'], '回來（第 6 筆）寫在離線（第 3 筆）前面'
    assert incidents.others(rows + [ev(7, 'ORC_RECONNECT_ASSUMED_DONE', 90, package=pkg)], spec['offline'], since) == {}, '鏈與要看到的都不算'
    assert incidents.others(rows + [ev(7, 'SUP_WAIT_LONG', 90), ev(8, 'SUP_WAIT_LONG', 91), ev(9, 'SUP_INFO', 92, 'info')], spec['offline'], since) == {'SUP_WAIT_LONG': 2}
    logs = [{'at': since - 50, 'robot': '', 'what': 'started'}, {'at': since - 1, 'robot': 'zz', 'what': 'mute', 'refused': '沒有這台車：zz'},
            {'at': since, 'robot': 'amr_07', 'what': 'mute'}, {'at': since + 99, 'robot': '', 'what': 'stopped'}]
    assert incidents.injections(logs) == [logs[2]]
    done = incidents.report(k_rows, logs, spec['offline'], who, events)
    assert done['problems'] == [] and done['since'] == round(since, 3) and 'pushed' not in done, done
    assert '模擬車沒有出事的紀錄（logs/bad_fleet.jsonl）' in incidents.report(rows, logs[:2], spec['offline'], who, events)['problems']
    # 自動調度自己開工作包、插一筆的劇本（injected 寫 false，第一百二十四次之十八）：不叫車出事，沒有出事的紀錄不算錄壞；要看到的照樣核對
    auto = 'AUTO-IDLE-amr_07-3f2a-1'
    idle_rows = [ev(1, 'ORC_PACKAGE_DONE', 0, 'info', package=pkg), ev(2, 'ORC_IDLE_RETURN', 16, 'info', package=auto, robot='amr_07', station='p1', reason='idle'),
                 ev(3, 'ORC_ITEM_DISPATCHED', 16, 'info', item=f'{auto}::0::0::a', package=auto, station='p1'), ev(4, 'ORC_PACKAGE_DONE', 40, 'info', package=auto)]
    idle_who = {'robot': 'amr_07', 'package': auto}
    assert incidents.report(idle_rows, logs[:2], spec['idle_return'], idle_who, events)['problems'] == [], '沒叫車出事的劇本'
    assert incidents.report(idle_rows[:3], logs[:2], spec['idle_return'], idle_who, events)['problems'] == [
        'ORC_PACKAGE_DONE（{"package": "$package"}）：要 1 筆，只有 0 筆'], '自己開的那一張沒做完照樣指出'
    assert all(spec[n].get('injected') is False for n in ('idle_return', 'cycle_charge')) and spec['charge'].get('injected', True), spec
    odd = incidents.report(k_rows + [ev(9, 'NO_SUCH_CODE', 99)], logs, spec['offline'], who, events)['problems']
    assert odd == ['事件字典沒有 NO_SUCH_CODE（1 筆）'], odd
    # 擺車（第八十七次）：只擺在路網盡頭的停車位、充電站、工作站；路口、路上的點、排隊位、走道中間的不擺；交通管制區不超過容量，有那兩站的那一區留一個位置
    kinds = {'10': 'INTERSECTION', '11': 'PARKING', '12': 'PARKING', '13': 'QUEUE', '14': 'CHARGING_STATION', '15': 'CHARGING_STATION', '16': 'WAYPOINT',
             '17': 'WORKSTATION', '18': 'WORKSTATION', '19': 'WORKSTATION', '20': 'WORKSTATION', '21': 'CHARGING_STATION', '22': 'WORKSTATION'}
    roads = [('10', '11'), ('10', '12'), ('10', '13'), ('10', '14'), ('14', '15'), ('14', '21'), ('10', '16'), ('16', '17'), ('17', '18'),
             ('16', '19'), ('10', '20'), ('16', '22')]
    adj = {}
    for a, b in roads:                                  # 雙向的路
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    geo = {'features': [{'geometry': {'type': 'Polygon'}, 'properties': {'object_type': 'TRAFFIC_ZONE', 'capacity': 1, 'node_list': [14, 15, 21]}},
                        {'geometry': {'type': 'Polygon'}, 'properties': {'object_type': 'TRAFFIC_ZONE', 'capacity': 2, 'node_list': [17, 18, 19, 22]}},
                        {'geometry': {'type': 'Polygon'}, 'properties': {'object_type': 'TRAFFIC_ZONE', 'node_list': ['x']}},
                        {'geometry': {'type': 'Point'}, 'properties': {'id': 11, 'object_type': 'PARKING'}}]}
    zones = incidents.traffic_zones(geo)
    assert zones == [(1, {'14', '15', '21'}), (2, {'17', '18', '19', '22'}), (1, {'x'})], zones
    stations = sorted(kinds, key=int)
    starts, stops = incidents.place(stations, kinds, adj, 2, zones)
    assert stops == ['17', '18'] and starts == ['11', '12'], (starts, stops)          # 兩台的劇本：出發點照 sim.pick、第二台挑停車位（跟以前一樣）
    starts, _ = incidents.place(stations, kinds, adj, 5, zones)
    # 13 排隊位、14 走道中間的充電站、16 路上的點不擺；21 跟 15 同一區、容量 1 只能一台；22 跟 19 同一區、那一區有兩站，留一個位置給做工作包的車
    assert starts == ['11', '12', '15', '19', '20'], starts
    assert '不夠 6 台車放（只有 5 個：11、12、15、19、20）' in stops_with_error(incidents.place, stations, kinds, adj, 6, zones)
    ring_kinds = {'1': 'WORKSTATION', '2': 'WORKSTATION', '3': 'PARKING', '4': '', '5': 'TEMP_PARKING', '6': ''}
    ring = {'1': {'2'}, '2': {'3'}, '3': {'4'}, '4': {'5'}, '5': {'6'}, '6': {'1'}}
    assert '只有 1 個' in stops_with_error(incidents.place, ['1', '2', '3'], ring_kinds, ring, 2, []), '一圈的路上每一點都在別台要走的路上：不擺'
    # 現場的設定：每一個劇本都先套，劇本自己的蓋上去
    with tempfile.TemporaryDirectory() as tmp:
        spec_file = Path(tmp) / 'incidents.json'
        spec_file.write_text(json.dumps({'_說明': 'x', '_現場': {'auto_dispatch': {'reconnect_reconcile': True, 'k': 1}, '說明': 'y'},
                                         'a': {'auto_dispatch': {'k': 2, 'j': True}}}), encoding='utf-8')
        site = incidents.site_switches(spec_file)
        assert site == {'reconnect_reconcile': True, 'k': 1} and list(incidents.load_spec(spec_file)) == ['a'], site
        assert incidents.switches(site, incidents.load_spec(spec_file)['a']) == {'reconnect_reconcile': True, 'k': 2, 'j': True}
        spec_file.write_text(json.dumps({'a': {'auto_dispatch': {}}}), encoding='utf-8')
        assert incidents.site_switches(spec_file) == {} and incidents.switches({}, {'auto_dispatch': {}}) == {}
    assert incidents.site_switches().get('reconnect_reconcile') is True, '專案的劇本檔：現場的設定打開 K（離線回來後重新確認）'


def main():
    tests = [("讀部署腳本的地圖（各取第一個；改了寫法就停）、robots.yaml 的車（註解、數字開頭的不算）、出事的劇本多加車的清單讀得回來", t_deploy_and_roster),
             ("挑出發點與兩站：路網跟模擬車一樣（單行道、另一頭不在圖上的不算），只挑走得到也走得回的，兩站先挑工作站、出發點先挑停車位，"
              "不到 3 個就停；平台格式的工作包（schema 2.0、每次新的 UUID、每站一步、只給模擬的車）；"
              "送出的回應照 {\"results\": [...]} 看有沒有收下",
              t_pick_and_doc),
             ("系統參數頁照路徑找得到值；沒有就停", t_tuning_value),
             ("每秒錄的那一行帶著即時畫面最新的一幀（〈問現況〉第 0 步）：還沒收到照實寫原因、斷了重連接著收（最後那一幀附原因）、"
              "Watch 每一行多一格 ws；沒有 frames 的照舊只錄路由", t_watch_frames),
             ("等車：只認看得到、在線、閒著的那一台，網頁還沒好算還沒有；等工作包：用唯讀帳號、只找這個工作包在送出之後的結束代碼", t_waits),
             ("資料區照原本的路徑複製，金鑰、憑證、檔案鎖不複製（名字只是開頭一樣的照樣複製）", t_appdata),
             ("錄到的事件照事件字典核對：字典沒有的代碼、已移除的代碼、那一種事件沒有的欄位各記下來（沒有代碼的也算）；"
              "都對上只有筆數；字典讀得到", t_dictionary),
             ("會出事的模擬車（bad_fleet.py 的純邏輯）：停發＝收發不到但照走、授權不回、走不動照樣回報、壞了不接新的、"
              "壞了收到取消改回報 recovery、復位才接；步驟失敗用掉幾次就停、沒給用預設；沒有的車、不認得的指令、次數寫錯擋下；"
              "指令檔只讀寫完的行（讀不懂的另外列、還沒寫完的留到下一次、檔案還沒有）", t_bad_fleet),
             ("出事的劇本（incidents.py 的純邏輯）：規則（incidents.json）對得上事件字典、每一個劇本都有程式；寫錯的每一種指出；"
              "$fault、$package（工作的編號帶著工作包）、$muted；要看到的照順序找（在上一項之前的不算）、至少幾筆、每一台都要有與幾秒內；"
              "跟規則寫的鏈比（沒出現的、順序）；規則沒寫到的 WARN、ERROR；"
              "模擬車沒有出事的紀錄、字典沒有的代碼算沒對上；多加的車只擺在路網盡頭的停車位、充電站、工作站（路口、路上的點、排隊位、走道中間的不擺），"
              "交通管制區不超過容量、有那兩站的那一區留一個位置，不夠就停；現場的開關每一個劇本都先套、劇本自己的蓋上去", t_incidents),
             ("定期檢查照真的讀法檔（interruptions 查法、checks 與 check_add 兩節）：一筆一行（狀況白話與編號、等級、車、工作包的名字照工作包清單、開始多久前；解除的寫列了多久）、只是告知的不說、"
              "算不出來不當成解除；工作包清單讀不到寫原樣；核對抓得到漏說，兩次讀之間出現又消失的列成觀察（量法 B′）", t_checks_real),
             ("定期檢查你加的照真的讀法檔（check_add 一節）與錄到的車斷線：工作包太久沒動在清單列著那台車時不說（除名之後那一筆不寫工作包，靠讀法檔寫的負責的車認得；拿掉這個關係就早說）、"
              "清單拿掉之後說一次寫幾點起沒變、換一步重算、做完不看；內建那一項說的不變", t_checks_mine_real),
             ("用說的設定期檢查與記了某一種事件照真的讀法檔（check_add 的 events）、事件字典與資料地圖〈事件〉：程式對到一個條件才收；按「對」存的跟用點的重播出來一樣（用說的多附那一句）；"
              "只說到那台車、等級對的那幾筆、寫字典的意思；第一次看之前的不算；要 AI 才挑得出來的記成沒過（量法 4）；變成某個值（離線、暫停派遣中，待辦 #205）程式自己挑、跟用點的一樣", t_checks_said_real),
             ("送的工作包照流程卡〈工作包〉走（照 S1 的樣子做的一包）：走完、一站一輪、站照送的順序、車是那一台、沒有出事；照時間排（幾乎同時的晚到只補時間）；"
              "少一站的做完、少了完成、中途中止、授權逾時換車各指出哪裡；做太久轉暫停照卡暫停著、人選略過那一站接著走（待辦 #189）；本機有錄好的 S1 時也照卡走完", t_flow),
             ("調度系統自己開的工作包（照 12-31 錄到的去充電、回待命區）：照卡從「自己開」走、沒有送出與收下；車失效收掉是結束；還沒做完的、編號的開頭都找得到；"
              "停在目標站、重新啟動接回後當成做完是一輪的結束；說的名字對不到時照實說、還沒做完的列成按鈕（待辦 #232）", t_auto_package),
             ("跟著讀（harness 的讀法，假的資料庫一批一批寫進去）：每次最多幾筆、讀滿了接著讀，讀到一半斷線、從記下的編號重連，不漏、不重複；"
              "跟整份匯出的比（只比讀到的那一段，同一個時間點寫法不同也算一樣）：漏了、重複、沒照編號、內容不一樣、多了各指出；"
              "照流程卡走的結果比要比的部分；連不上記下錯；唯讀照錯誤訊息認（別的錯不算擋住）", t_read),
             ("位置（harness 的 places，假的一次錄的）：照流程卡走出來的每一輪切段（車接下、到站；第一輪配到車到完成之間手上有這一包、"
              "兩站之間保留給它，之前與之後沒有工作），每秒的句子跟段對；在路上說停著、兩站之間沒說這一包、完成之後還有工作、一段都沒錄到、"
              "有車沒有句子各指出；從句子讀回來：車、點、名字、路段、"
              "值與區域種類的字、禁行區的距離與種類對不上各指出", t_place),
             ("追蹤（harness 的 tracking，假的一次錄的照紀錄的時間重播）：送出看得到之後的第一秒就開始、每一步看得到之後的第一秒進度就有、"
              "完成說一次、最後一則與完成的寫法對、讀網頁只在追的時候、中途丟掉從存檔重新開也一樣；讀回來核對：名字、站數、第幾站、點與名字、"
              "花多久、步驟、等的步驟（走完一輪寫下一步）、結束、車、點、路段、通知的時間寫錯各指出；存檔被改：通知重複、走完還有進度、"
              "步驟變少、少了一步、讀到計畫之後沒寫共幾站、讀網頁在開始之前或走完之後、實際跑超過 3 秒各指出，同一刻寫法不同不算錯；"
              "開始的時間是說的那一刻（開始時讀網頁在它之後）；本機有錄好的 S1 時重播也每一步都對", t_track),
             ("網頁跟著跑（harness 網頁的追蹤 agent_core/background/track.py，假的一次錄的照紀錄的時間重播、每 0.2 秒讀一次狀態）：送出看得到的那一秒就開始、"
              "每一步看得到之後的那一次讀狀態就有、完成一次、每一次都跟存檔最新的一則一樣（等了幾秒照讀的時候算，不寫存檔）；狀態被改：慢了、"
              "存檔有新的一則狀態還是舊的、通知重複、通知沒出現、最後沒走完、同一包兩個、有一步沒出現過、跟著跑出錯、一直沒開始（寫出最後一次回的）、"
              "網頁自己的存檔不對各指出，只差等了幾秒不算錯；真的開一次網頁（複製的專案）：打得進 /track、讀不到資料庫照實回、"
              "沒開始不讀狀態、停得掉、複製的刪掉", t_web),
             ("問現況（harness 的 agent_core/retrieval/status.py、技能 status_check；假的一次錄的照紀錄的時間重播）：每一秒問每一台車，跟同一秒位置的那一句一樣"
              "（送出看得到之後編號換成名字）、開頭寫網頁的資料時間；問那一包：背景還沒開始追的時候對不到、開始之後跟背景同一秒的那一則一樣、"
              "走完的去掉車在哪、通知一樣；網頁沒錄到的那一秒說讀不到網頁；答錯了（句子還是編號、開頭沒寫資料時間、還沒開始就對到、通知少了、"
              "那一行跟背景不一樣、讀不到網頁沒說）各指出；實際跑時問的（每一站在路上一次、做完一次）：車、技能的腳本、那一包跟那幾秒錄的與"
              "跟著跑的追蹤比，句子不對、腳本不對、那一包不對、少問一次、跑的時候出錯各指出", t_status),
             ("用說的設提醒的真模型評測（remind_ask.py）本身：再做一包（抄一份、換編號與名字、緊接著原來那一筆）；評分：該程式對到的叫了 AI、"
              "挑錯、該挑說沒有、該說沒有卻挑各指出；本機有錄好的 S1 時假的 AI 照答案整個跑一次（世界列的時機跟句子清單一樣、"
              "該程式對到的沒叫 AI、每一句都對）", t_remind_ask),
             ("看圖用現在的調度系統再看一次（look.py，框架討論紀錄〈v1〉）本身：8 個位置照名稱排序再挑最遠的；朝向換成畫面的上下左右（離斜 45° 15° 以內不問）；"
              "在不在交通管制區與離邊多遠；挑哪幾張（停著而且在站旁邊、在走而且離站遠，每一段的中間那一張；離區域的邊太近不問區域）；"
              "判分：名稱照最長的對、只寫了答案的那一個才算對、寫了別的名稱或多寫一個都算錯、說看不清楚另算；框的中心 10 cm 內算中、"
              "答案不在最後的圖裡算挑錯格；不叫模型整個跑一次（網頁用假的拍的三張；這台有匯出的原始碼時地圖用現在部署的那一張）；"
              "拍網頁：假的調度系統網頁打開就被登入畫面蓋住→用它的登入框登入、拍到的車在畫面上的位置對、登入畫面又跳出來的那一張不留"
              "（這台有 Chrome 時）", t_look)]
    passed, failed = 0, []
    for name, fn in tests:
        try:
            fn()
            passed += 1
            print(f"✅ {name}")
        except Exception as e:      # noqa: BLE001
            failed.append((name, traceback.format_exc()))
            print(f"❌ {name}：{e}")
    for name, tb in failed:
        print(f"\n---- {name} ----\n{tb}")
    print(f"\n{passed}/{len(tests)} 通過")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
