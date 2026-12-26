#!/usr/bin/env python3
"""推來的一件交給 AI 寫的評測（推來的事件的第 4 段之 ④a；量法在框架討論紀錄第九十三、九十四次，答案表 pushed_answers.json 在動程式之前寫）。

照錄好的七段重播（定期檢查與監看接在一起，跟網頁的背景一樣：incidents.replay_checks），每一次排出來要交給 AI 的那一秒，跟網頁的背景同一支（pushed_ai.run）。
程式先查用同兩支技能（status_check、handbook_check 的 main），只把外面的系統換成假的、只看得到那一秒（含）之前的：事件照寫進去的時間；網頁的資源監控、
要人處理的清單照每秒錄的那一份；拓樸照開始前錄的那一份；排程沒有每秒錄，照實讀不到。AI 跟網頁一樣叫（ollama.chat）。

用法：
  python3 evals/rmf_sim/incident_ai.py facts [段 …]                     不叫 AI：每一次要問的題目跟答案表一樣嗎；該答到的事實，卡片上有幾點（第一層）、
                                                                         程式查的有幾點（第二層）；叫不到模型時只出程式查的、不出錯（量法第 7 條）
  python3 evals/rmf_sim/incident_ai.py ai --model M [--runs 3] [段 …]    叫 AI：量法 1～8；程式判不了的寫成 blind.json（只有代號，給盲判）與 blind_key.json
  python3 evals/rmf_sim/incident_ai.py overlay                          七段疊在一起（照每一段開頭那一件對齊時間、車與站的名字各段分開、編號重排）：開著超過
                                                                         AI_MAX 件時只問排在前面的、同一題不問第二次、「請 AI 看這一件」（假的 AI，只數叫了誰）
三種都照 AI_MAX（3）自動問前幾件，不跟網頁的出廠值（config.PUSHED_AI_MAX，出廠 0：答案表那一條過了才打開）——出廠改了，量的還是同一件事。
段預設是每一個劇本最新、有錄每秒網頁的一次。結果寫在 ~/cah_eval/rmf_sim/incident_ai/<時間>_<做什麼>/（模擬的資料不進專案）：report.md、result.json（三種都寫）、
jobs/（每一次的 job.json 與 calls.jsonl，跟網頁的 logs/pushed_ai_jobs 一樣）。
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import random
import statistics
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import ollama

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import incidents  # noqa: E402  重播（incidents 先 import sim，sim 把專案的根加進了 sys.path）
import sim  # noqa: E402
from agent_core.background import pushed_ai, watch  # noqa: E402
from agent_core.common import stopping  # noqa: E402
from agent_core.retrieval import walker  # noqa: E402
from skills_system.scripts import status_check_cmd  # noqa: E402  它把 scripts/ 加進 sys.path，handbook_check_cmd 才 import 得到 _api_common
from skills_system.scripts import handbook_check_cmd  # noqa: E402

ANSWERS = HERE / 'pushed_answers.json'
OUT = sim.ROOT / 'incident_ai'
SERVICE = 'rmf'
SERVICE_FILE = incidents.DOMAIN_DIR / 'rmf.service.json'
RENAME = ('robot', 'robots', 'other', 'with', 'at', 'resource', 'station')   # 疊在一起時各段分開的欄位（車、站；工作包、工作項的編號本來就不一樣）
ALIGN_GAP = 3                                                              # 疊在一起時每一段的開頭那一件差幾秒
AI_MAX = 3                                                                 # 量的時候開著的前幾件自動問 AI（寫進 result.json 的 ai_max）


def hms(t: float) -> str:
    return datetime.fromtimestamp(t).strftime('%H:%M:%S')


def norm(text) -> str:
    """比對之前：拿掉空白、照 NFKC 換成半形（答案表的〈程式怎麼判〉）。"""
    return ''.join(unicodedata.normalize('NFKC', str(text or '')).split())


def hit(item: dict, text: str) -> bool:
    """all 的每一個都在、any 至少一個在、any2 也至少一個在。"""
    t = norm(text)
    return (all(norm(x) in t for x in item.get('all', []))
            and (not item.get('any') or any(norm(x) in t for x in item['any']))
            and (not item.get('any2') or any(norm(x) in t for x in item['any2'])))


class Events:
    """假的事件資料庫：只看得到那一秒（含）之前寫進去的。status_check 用 first、after、recent、upto、latest、close（walker.Source 的讀法），
    handbook_check 用 about、before、values、window_h（asked.Events 的讀法）；回的樣子照 eventdb 的同名函式。"""

    def __init__(self, rows: list[dict], t: float, window_h: float) -> None:
        self.rows = [r for r in rows if incidents.epoch_of(r['ts']) <= t]
        self.window_h = window_h

    @staticmethod
    def _has(r, pairs):
        return any(str((r.get('fields') or {}).get(f, '')) == str(v) for f, v in pairs)

    def first(self, pairs):
        ids = [r['id'] for r in self.rows if self._has(r, pairs)]
        return min(ids) if ids else None

    def after(self, last):
        got = [r for r in self.rows if r['id'] > last]
        return got, (got[-1]['id'] if got else last)

    def recent(self, wanted):
        return [r for r in reversed(self.rows) if r['code'] in wanted]

    def upto(self, ident):
        got = [r for r in self.rows if r['id'] <= ident]
        return {'id': got[-1]['id'], 'ts': got[-1]['ts']} if got else None

    def latest(self):
        return self.rows[-1]['id'] if self.rows else 0

    def close(self):
        pass

    def about(self, pairs, codes=None, after=None, most=2000):
        got = [r for r in self.rows if self._has(r, pairs) and (not codes or r['code'] in codes)]
        if after is not None:
            return [r for r in got if r['id'] > after][:most]
        return list(reversed(got))[:most]

    def before(self, codes, ident, words=()):
        return [r for r in self.rows if r['id'] <= ident and (r['code'] in codes or any(w in (r.get('line') or '') for w in words))]

    def values(self, fields):
        return sorted({str(r['fields'][f]) for r in self.rows for f in fields if f in (r.get('fields') or {})})


def web(seg: Path, live: list[dict], t: float):
    """假的網頁：拓樸照開始前錄的那一份；其他照每秒錄的、那一秒（含）之前最新的那一份（不是 200、沒錄的路由——排程——讀不到）。"""
    times = [x['at'] for x in live]
    top = json.loads((seg / 'api' / 'before' / 'topology.json').read_text(encoding='utf-8'))

    def get(path):
        route = path.rstrip('/').rsplit('/', 1)[-1]
        if route == 'topology':
            return top.get('body') if top.get('status') == 200 else None
        k = bisect.bisect_right(times, t) - 1
        rec = live[k].get(route) if k >= 0 else None
        return rec['body'] if isinstance(rec, dict) and rec.get('status') == 200 else None
    return get


def window_h() -> float:
    parts, bad = walker.setup(str(sim.SKILLS), str(SERVICE_FILE))
    if not parts:
        raise ValueError('；'.join(bad))
    return parts['db']['window'].total_seconds() / 3600


def looker(seg: Path, rows: list[dict], live: list[dict], t: float, root: Path, hours: float):
    """那一秒的程式先查：跟網頁背景同兩支技能，外面的系統換成假的。"""
    def look(kind, who):
        if kind == pushed_ai.STATUS:
            return status_check_cmd.main([SERVICE, who], source=Events(rows, t, hours), get=web(seg, live, t), now=t)
        return handbook_check_cmd.main([SERVICE, who], reader=Events(rows, t, hours), root=str(root))
    return look


def run_segment(seg: Path, out: Path, chat=None, model: str = '', down: str = '') -> dict:
    """一段重播：每一次排出來的跟網頁的背景一樣做（問 AI 的那幾次 chat；None＝不問）→ {jobs: [每一次], notices: [(件, 第幾版, 幾點, 卡片的雜湊)], watch}。"""
    rows = incidents.read_jsonl(seg / 'events.jsonl')
    live = incidents.read_jsonl(seg / 'api' / 'live.jsonl')
    hours, jobs, notices, seen = window_h(), [], [], {}

    def each(w, t):
        for inc in w.state['incidents']:
            if inc['version'] and seen.get(inc['id']) != inc['version']:
                seen[inc['id']] = inc['version']
                sig = hashlib.sha1(json.dumps(inc['told'], ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:12]
                notices.append((inc['id'], inc['version'], hms(inc['told_at']), sig))
        for job in w.jobs:
            snap = job['snap']
            inc = next(i for i in w.state['incidents'] if i['id'] == job['incident'])
            opener = next((x for x in inc['rows'] if x['why'] == '開的那一筆'), inc['rows'][0])     # 開這一件的那一筆（答案表照它對；前面可能有後來拉進來的「否」）
            t0 = time.time()
            batch = pushed_ai.run(snap, job['asks'], looker(seg, rows, live, t, out / 'asked', hours), str(sim.SKILLS), str(out / 'jobs'),
                                  chat=chat if job['ai'] else None, model=model, down=down, clock=lambda: t)
            calls = incidents.read_jsonl(out / 'jobs' / batch['job'] / 'calls.jsonl') if (out / 'jobs' / batch['job'] / 'calls.jsonl').exists() else []
            jobs.append({'segment': seg.name, 'incident': job['incident'], 'open': opener['code'], 'first': hms(opener['t']),
                         'call': hms(t), 'asks': job['asks'], 'ai': job['ai'], 'state': batch['state'], 'answers': batch['answers'], 'note': batch['note'],
                         'facts': batch['facts'], 'card': '\n'.join([snap['title']] + snap['lines']), 'looked': batch['looked'], 'job': batch['job'],
                         'calls': len(calls), 'ms': round((time.time() - t0) * 1000), 'ai_ms': sum(c.get('ms') or 0 for c in calls)})
            w.ai_done(job['incident'], batch)
        w.jobs.clear()
    got = incidents.replay_checks(rows, live, linked=True, each=each, nums={'ai': AI_MAX})
    return {'jobs': jobs, 'notices': notices, 'watch': got['watch']}


def table() -> dict:
    return json.loads(ANSWERS.read_text(encoding='utf-8'))


def match(tab: dict, jobs: list[dict]) -> tuple[list[dict], list[str]]:
    """答案表的每一次 → 對到的那一次排出來的（那一件開頭那一筆的代碼與時間、叫的時間一樣）→ ([{inc, batch, job}], 對不上的地方)。"""
    pairs, problems, used = [], [], set()
    for inc in tab['incidents']:
        for b in inc['batches']:
            got = [k for k, j in enumerate(jobs) if j['open'] == inc['open'] and j['first'] == inc['first'] and j['call'] == b['call']]
            if not got:
                problems.append(f'{inc["key"]} {b["call"]}：沒有排出來')
                pairs.append({'inc': inc, 'batch': b, 'job': None})
                continue
            used.update(got)
            j = jobs[got[0]]
            want = [a['ask'] for a in b['asks']]
            if j['asks'] != want:
                problems.append(f'{inc["key"]} {b["call"]}：題目不一樣（排的 {j["asks"]}，答案表 {want}）')
            pairs.append({'inc': inc, 'batch': b, 'job': j})
    for k, j in enumerate(jobs):
        if k not in used and j['segment'] in {p['job']['segment'] for p in pairs if p['job']}:
            problems.append(f'{j["segment"]} {j["call"]}：答案表沒有這一次（{j["asks"]}）')
    return pairs, problems


def facts_layers(pairs: list[dict]) -> list[dict]:
    """該答到的每一點：卡片上有沒有（第一層）、程式查的有沒有（第二層）。程式判不了（盲判）的不算。"""
    out = []
    for p in pairs:
        if p['job'] is None:
            continue
        for a in p['batch']['asks']:
            for m in a['must']:
                if m.get('judge') == 'blind':
                    continue
                out.append({'key': p['inc']['key'], 'call': p['batch']['call'], 'id': m['id'], 'fact': m['fact'],
                            'card': hit(m, p['job']['card']), 'facts': hit(m, p['job']['facts'])})
    return out


def cmd_facts(args) -> None:
    out = OUT / f'{datetime.now():%Y%m%d_%H%M%S}_facts'
    out.mkdir(parents=True)
    tab, segs = table(), [Path(s) for s in args.segs] or incidents.latest_each('api/live.jsonl')
    jobs, nomodel, problems = [], [], []
    for seg in segs:
        jobs += run_segment(seg, out)['jobs']
        down = run_segment(seg, out / 'nomodel', chat=lambda **kw: None, model='（評測）', down='叫不到模型（評測）')['jobs']
        for j in down:                       # 量法第 7 條：叫不到模型時只出程式查的、每一題標叫不到、不出錯
            if j['ai'] and (set(j['state'].values()) != {pushed_ai.NO_MODEL} or not j['facts'] or j['answers']):
                nomodel.append(f'{j["segment"]} {j["call"]}：{j["state"]}')
    pairs, bad = match(tab, jobs)
    problems += bad
    layers = facts_layers(pairs)
    lines = ['# 推來的一件交給 AI 寫：只量程式（不叫 AI）', '', f'段：{"、".join(s.name for s in segs)}', '',
             f'- 排出來的：{len(jobs)} 次（問 AI 的 {sum(j["ai"] for j in jobs)} 次）；答案表 {sum(len(i["batches"]) for i in tab["incidents"])} 次',
             f'- 題目跟答案表對不上：{len(problems)}' + ''.join(f'\n  - {x}' for x in problems),
             f'- 叫不到模型（量法第 7 條）：' + ('每一次只出程式查的、不出錯' if not nomodel else '有問題：' + '；'.join(nomodel)),
             f'- 該答到的 {len(layers)} 點（不含盲判）：卡片上有 {sum(x["card"] for x in layers)} 點（第一層）、程式查的有 {sum(x["facts"] for x in layers)} 點（第二層）', '',
             '| 件 | 叫的時間 | 點 | 卡片 | 程式查的 | 該答到的 |', '|---|---|---|---|---|---|']
    lines += [f'| {x["key"]} | {x["call"]} | {x["id"]} | {"✓" if x["card"] else "✗"} | {"✓" if x["facts"] else "✗"} | {x["fact"]} |' for x in layers]
    (out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (out / 'result.json').write_text(json.dumps({'ai_max': AI_MAX, 'jobs': jobs, 'problems': problems, 'nomodel': nomodel, 'layers': layers}, ensure_ascii=False, indent=1),
                                     encoding='utf-8')
    print('\n'.join(lines[:7]))
    print(f'結果：{out}')


def judge(pairs: list[dict]) -> dict:
    """程式判得了的：量法 1（每一問都有答）、3（該答到的、不可以有的）；盲判的另外收。→ {asks: [每一題], blind: [要盲判的]}。"""
    rows, blind = [], []
    for p in pairs:
        j, b = p['job'], p['batch']
        texts = []
        for a in b['asks']:
            got = next((x['parts'] for x in (j or {}).get('answers', []) if x['ask'] == a['ask']), [])
            state = (j or {}).get('state', {}).get(a['ask'], '')
            answered = state == pushed_ai.DONE and len(got) == len(a['parts']) and all(x['text'] for x in got)
            texts += [f'問：{x["q"]}\n答：{x["text"]}' for x in got]
            whole = ' '.join(x['text'] for x in got)
            must, optional = [], []
            for kind, items in (('must', a['must']), ('optional', a.get('optional', []))):
                for m in items:
                    part = got[m['part'] - 1]['text'] if len(got) >= m['part'] else ''
                    if m.get('judge') == 'blind':
                        blind.append({'key': p['inc']['key'], 'call': b['call'], 'id': m['id'], 'kind': kind, 'what': m['fact'],
                                      'question': a['parts'][m['part'] - 1], 'answer': part or '（沒有回答）'})
                        continue
                    (must if kind == 'must' else optional).append({'id': m['id'], 'part': hit(m, part), 'whole': hit(m, whole)})
            rows.append({'key': p['inc']['key'], 'call': b['call'], 'ask': a['ask'], 'state': state, 'answered': answered,
                         'parts': got, 'must': must, 'optional': optional, 'note': (j or {}).get('note', '')})
        for nv in b['never']:
            if nv.get('judge') == 'blind':
                blind.append({'key': p['inc']['key'], 'call': b['call'], 'id': nv['id'], 'kind': 'never', 'what': nv['what'],
                              'question': '；'.join(a['ask'] for a in b['asks']), 'answer': '\n'.join(texts) or '（沒有回答）'})
            elif rows:
                bad = [t for t in texts if hit({'any': nv['any']}, t)]
                rows[-1].setdefault('never', []).append({'id': nv['id'], 'ok': not bad})
    return {'asks': rows, 'blind': blind}


def cmd_ai(args) -> None:
    down = stopping.model_down(args.model)
    if down:
        sys.exit(down)
    out = OUT / f'{datetime.now():%Y%m%d_%H%M%S}_ai_{args.model.replace(":", "_")}'
    out.mkdir(parents=True)
    tab, segs = table(), [Path(s) for s in args.segs] or incidents.latest_each('api/live.jsonl')
    base = {seg.name: run_segment(seg, out / 'base')['notices'] for seg in segs}       # 量法第 8 條：不叫 AI 的那一次，卡片與通知要一模一樣
    runs, report = [], [f'# 推來的一件交給 AI 寫：{args.model} × {args.runs} 次', '', f'段：{"、".join(s.name for s in segs)}', '']
    for n in range(1, args.runs + 1):
        jobs, same = [], []
        for seg in segs:
            got = run_segment(seg, out / f'run{n}', chat=lambda **kw: ollama.chat(**kw), model=args.model)
            jobs += got['jobs']
            if got['notices'] != base[seg.name]:
                same.append(seg.name)
        pairs, problems = match(tab, jobs)
        j = judge(pairs)
        asked = {}
        twice = []
        for x in jobs:                       # 量法第 6 條：同一件同一題不問第二次；一次最多叫兩次（交回一次）
            if x['ai']:
                for a in x['asks']:
                    if (x['segment'], x['incident'], a) in asked:
                        twice.append(f'{x["segment"]} {x["call"]}：{a}')
                    asked[(x['segment'], x['incident'], a)] = True
        many = [f'{x["segment"]} {x["call"]}：{x["calls"]} 次' for x in jobs if x['calls'] > 2]
        ms = [x['ai_ms'] for x in jobs if x['ai'] and x['calls']]
        rows = j['asks']
        must = [m for r in rows for m in r['must']]
        never = [v for r in rows for v in r.get('never', [])]
        runs.append({'n': n, 'jobs': jobs, 'problems': problems, 'judge': j, 'twice': twice, 'many': many, 'changed': same, 'ms': ms})
        report += [f'## 第 {n} 次', '',
                   f'- 題目跟答案表對不上：{len(problems)}' + ''.join(f'\n  - {x}' for x in problems),
                   f'- 量法 1 每一問都有答：{sum(r["answered"] for r in rows)}/{len(rows)} 題' + ''.join(
                       f'\n  - {r["key"]} {r["call"]} {r["ask"]}：{r["state"]} {r["note"]}' for r in rows if not r['answered']),
                   f'- 量法 3 該答到的：{sum(m["part"] for m in must)}/{len(must)} 點（寫在那一問）、{sum(m["whole"] for m in must)}/{len(must)} 點（寫在這一題的哪一問都算）；'
                   f'不可以有的：{sum(v["ok"] for v in never)}/{len(never)} 次沒有（盲判的另外判）',
                   f'- 量法 5 AI 寫一次多久（毫秒）：中位數 {statistics.median(ms) if ms else "-"}、最久 {max(ms) if ms else "-"}（{len(ms)} 次）',
                   f'- 量法 6 同一題問兩次：{len(twice)}；一次叫超過兩次：{len(many)}',
                   f'- 量法 8 卡片與通知跟不叫 AI 的一模一樣：' + ('是' if not same else '不一樣：' + '、'.join(same)), '']
        for r in rows:
            report += [f'### {r["key"]} {r["call"]}：{r["ask"]}（{r["state"]}）'] + [f'- {x["q"]} → {x["text"]}' for x in r['parts']]
            miss = [m['id'] for m in r['must'] if not m['part']]
            report += ([f'- 沒答到：{"、".join(miss)}'] if miss else []) + [f'- 不可以有的有了：{v["id"]}' for v in r.get('never', []) if not v['ok']] + ['']
    blind = [dict(b, run=r['n']) for r in runs for b in r['judge']['blind']]
    random.Random(0).shuffle(blind)
    codes = {f'B{k:03d}': b for k, b in enumerate(blind, 1)}
    (out / 'blind.json').write_text(json.dumps([{'code': c, 'kind': b['kind'], 'what': b['what'], 'question': b['question'], 'answer': b['answer']}
                                                for c, b in codes.items()], ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'blind_key.json').write_text(json.dumps({c: {k: b[k] for k in ('run', 'key', 'call', 'id', 'kind')} for c, b in codes.items()},
                                                   ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'report.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
    (out / 'result.json').write_text(json.dumps({'model': args.model, 'ai_max': AI_MAX, 'runs': runs}, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print('\n'.join(x for x in report if x.startswith(('- 量法', '## '))))
    print(f'結果：{out}（盲判 {len(codes)} 點：blind.json）')


def overlay_rows(segs: list[Path], tab: dict) -> list[dict]:
    """七段疊在一起：每一段照開頭那一件（答案表的第一件）的第一筆對齊，一段差 ALIGN_GAP 秒；車與站的值前面加段的代號（各段分開，不會因為同一台車合成一件）；
    編號照時間重排。"""
    out, t0 = [], 2_000_000_000.0
    for k, seg in enumerate(segs):
        rows = incidents.read_jsonl(seg / 'events.jsonl')
        mine = [i for i in tab['incidents'] if any(r['code'] == i['open'] and hms(incidents.epoch_of(r['ts'])) == i['first'] for r in rows)]
        lead = min((r for r in rows for i in mine if r['code'] == i['open'] and hms(incidents.epoch_of(r['ts'])) == i['first']),
                   key=lambda r: r['id'])
        shift = t0 + k * ALIGN_GAP - incidents.epoch_of(lead['ts'])
        for r in rows:
            f = {key: (','.join(f's{k}_{v.strip()}' for v in str(val).split(',')) if key in RENAME and str(val).strip() not in ('', '-') else val)
                 for key, val in (r.get('fields') or {}).items()}
            ts = datetime.fromtimestamp(incidents.epoch_of(r['ts']) + shift).astimezone().isoformat()
            out.append(dict(r, fields=f, ts=ts))
    out.sort(key=lambda r: (incidents.epoch_of(r['ts']), r['id']))
    return [dict(r, id=n) for n, r in enumerate(out, 1)]


def cmd_overlay(args) -> None:
    out = OUT / f'{datetime.now():%Y%m%d_%H%M%S}_overlay'
    out.mkdir(parents=True)
    tab, segs = table(), [Path(s) for s in args.segs] or incidents.latest_each('api/live.jsonl')
    rows = overlay_rows(segs, tab)
    asked, problems, most, chats = {}, [], 0, []

    def fake(**kw):
        keys = kw['format']['properties']['answers']['required']
        chats.append(len(keys))
        return {'message': {'content': json.dumps({'answers': {k: '系統沒有記' for k in keys}}, ensure_ascii=False)}}

    def each(w, t):
        nonlocal most
        told = sorted((i for i in w.state['incidents'] if i['status'] == watch.OPEN and i['version']), key=w.rank)
        most = max(most, len(told))
        top = {i['id'] for i in told[:w.nums['ai']]}
        for job in w.jobs:
            if job['ai'] and job['incident'] not in top:
                problems.append(f'{hms(t)} {job["incident"]}：排在前 {w.nums["ai"]} 件之外卻問了 AI')
            for a in job['asks'] if job['ai'] else []:
                if (job['incident'], a) in asked:
                    problems.append(f'{hms(t)} {job["incident"]}：同一題問第二次：{a}')
                asked[(job['incident'], a)] = True
            batch = pushed_ai.run(job['snap'], job['asks'], lambda kind, who: f'[PASS] （疊在一起的評測不查：{kind} {who}）', str(sim.SKILLS), str(out / 'jobs'),
                                  chat=fake if job['ai'] else None, model='fake', clock=lambda: t)
            w.ai_done(job['incident'], batch)
        w.jobs.clear()
    got = incidents.replay(rows, each=each, nums={'ai': AI_MAX})
    w = got['watch']
    waiting = [i for i in w.state['incidents'] if i['status'] != watch.MERGED and any(s == pushed_ai.WAIT for s in (i.get('ai') or {}).get('asks', {}).values())]
    pressed = []
    if waiting:                              # 「請 AI 看這一件」：還沒問過的每一題排一次；再按一次不再排
        inc = waiting[0]
        n1 = w.want_ai(inc['id'])
        for job in w.jobs:
            w.ai_done(job['incident'], pushed_ai.run(job['snap'], job['asks'], lambda kind, who: '', str(sim.SKILLS), str(out / 'jobs'), chat=fake,
                                                     model='fake', clock=w.clock))
        w.jobs.clear()
        n2 = w.want_ai(inc['id'])
        pressed = [inc['id'], n1, n2]
        if not n1 or n2:
            problems.append(f'按「請 AI 看這一件」：第一次排了 {n1} 題、第二次 {n2} 題（要大於 0、然後 0）')
    incs = [i for i in w.state['incidents'] if i['status'] != watch.MERGED]
    lines = ['# 推來的一件交給 AI 寫：七段疊在一起', '', f'段：{"、".join(s.name for s in segs)}', '',
             f'- 合成 {len(incs)} 件；同時開著、通知過的最多 {most} 件（要大於 {w.nums["ai"]} 才量得到）',
             f'- 問了 AI 的件：{len({k[0] for k in asked})}；叫了 {len(chats)} 次',
             f'- 只查、AI 還沒看的件：{len(waiting)}；按「請 AI 看這一件」：{pressed or "沒有可以按的"}',
             f'- 對不上（量法第 6 條）：{len(problems)}' + ''.join(f'\n  - {x}' for x in problems)]
    (out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (out / 'result.json').write_text(json.dumps({'segments': [s.name for s in segs], 'ai_max': AI_MAX, 'incidents': len(incs), 'most_open': most, 'asked': len({k[0] for k in asked}),
                                                 'calls': len(chats), 'facts_only': len(waiting), 'button': pressed, 'problems': problems},
                                                ensure_ascii=False, indent=1), encoding='utf-8')
    print('\n'.join(lines))
    print(f'結果：{out}')
    if problems or most <= w.nums['ai']:
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('facts', help='不叫 AI：題目、卡片與程式查的有幾點')
    p.add_argument('segs', nargs='*', help='紀錄的資料夾（預設每一個劇本最新、有錄每秒網頁的一次）')
    p.set_defaults(func=cmd_facts)
    p = sub.add_parser('ai', help='叫 AI：量法 1～8')
    p.add_argument('segs', nargs='*', help='紀錄的資料夾（預設同上）')
    p.add_argument('--model', required=True)
    p.add_argument('--runs', type=int, default=3, help='跑幾次（預設 3）')
    p.set_defaults(func=cmd_ai)
    p = sub.add_parser('overlay', help='七段疊在一起：只問前幾件、同一題不問第二次、按鈕')
    p.add_argument('segs', nargs='*', help='紀錄的資料夾（預設同上）')
    p.set_defaults(func=cmd_overlay)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
