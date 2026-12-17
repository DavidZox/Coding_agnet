"""模擬調度系統（evals/rmf_sim/sim.py）的離線自我測試：不用 docker、不用調度系統、幾秒。

- 讀部署腳本的地圖、robots.yaml 的車、挑出發點與兩站、平台格式的工作包、系統參數頁的值；
- 等車與等工作包結束：只認在線又閒著的那一台；查事件用唯讀帳號、只找這個工作包的結束代碼；
- 資料區照原本的路徑複製，金鑰、憑證與檔案鎖不複製。
- 錄到的事件照事件字典核對：代碼在不在、是不是使用中、欄位是不是那一種事件有的。

    python3 evals/rmf_sim/selftest.py
"""
import json
import sys
import tempfile
import traceback
import uuid
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim  # noqa: E402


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


def main():
    tests = [("讀部署腳本的地圖（各取第一個；改了寫法就停）、robots.yaml 的車（註解、數字開頭的不算）", t_deploy_and_roster),
             ("挑出發點與兩站：路網跟模擬車一樣（單行道、另一頭不在圖上的不算），只挑走得到也走得回的，兩站先挑工作站、出發點先挑停車位，"
              "不到 3 個就停；平台格式的工作包（schema 2.0、每次新的 UUID、每站一步、只給模擬的車）；"
              "送出的回應照 {\"results\": [...]} 看有沒有收下",
              t_pick_and_doc),
             ("系統參數頁照路徑找得到值；沒有就停", t_tuning_value),
             ("等車：只認看得到、在線、閒著的那一台，網頁還沒好算還沒有；等工作包：用唯讀帳號、只找這個工作包在送出之後的結束代碼", t_waits),
             ("資料區照原本的路徑複製，金鑰、憑證、檔案鎖不複製（名字只是開頭一樣的照樣複製）", t_appdata),
             ("錄到的事件照事件字典核對：字典沒有的代碼、已移除的代碼、那一種事件沒有的欄位各記下來（沒有代碼的也算）；"
              "都對上只有筆數；字典讀得到", t_dictionary)]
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
