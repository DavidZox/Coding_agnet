"""用說的設提醒的真模型評測（框架討論紀錄第 5 節〈st4r2〉規則 3、4）：句子與答案在 remind_ask.json（跑之前寫好；不照結果改句子、答案或提示）。
三個世界：S1——錄過的一次 S1（~/cah_eval/rmf_sim/runs，不進版控），照紀錄的時間重播到剛收下（四個時機都還沒到）；two——同一份紀錄
再做一包（包的編號與名字換掉、緊接著原來那一筆），兩包同時在追；wms——假的倉庫訂單（evals/domain/wms_world.py，照它自己的卡）。
S1、two 也接上真的定期檢查（框架討論紀錄第一百零一次：網頁上條件跟時機一起列；名單照錄到的那一秒、事件照錄好的，同 watch_ask.py）；wms 的讀法檔沒有 check_add，只有時機。
挑到條件的，答案的 also 有寫那一個才算對（比 spec 的欄位，同 watch_ask.py）。
每一句走跟網頁同一條路（agent_core/background/track.py 的 Service.ask：程式先對，剩好幾個或一個都不剩才叫 AI——agent_core/background/hear.py，用 --model 的模型），
看挑到的時機（哪一包、哪一個）、該程式對到的有沒有叫 AI、花多久（規則 4：程式對到的 1 秒內；叫 AI 的看最慢的）。
開始前先叫一次模型（載入的時間不算）；世界列的時機跟 remind_ask.json 寫的不一樣（錄的那一次的站不一樣）就停。

    python3 evals/rmf_sim/remind_ask.py --model gemma4:26b --runs 3
    python3 evals/rmf_sim/remind_ask.py --fake          # 假的 AI 照答案挑：只驗證評測本身（自我測試跑這個，幾秒）

結果寫到 evals/results/remind_ask_<時間>_<模型>/：runs.jsonl（每一句每一次：給人看的那一張、AI 回的原文、花多久）、report.md、
jobs/（每一句存的那一筆，跟網頁一樣）。"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(HERE))
import incidents  # noqa: E402  錄好的網頁與事件照時鐘給定期檢查（live_fetch、event_source）
import sim  # noqa: E402
from agent_core.retrieval import datamap, flowcards  # noqa: E402
from agent_core.background import checks, hear, tracking  # noqa: E402
from agent_core.common.config import NUM_CTX  # noqa: E402
from evals.domain import wms_world  # noqa: E402
from agent_core.background import track as web_track  # noqa: E402

DATA = HERE / 'remind_ask.json'
PROGRAM_MS = 1000       # 規則 4：程式對到的，最慢幾毫秒
AI_MS = 10000           # 規則 4：叫 AI 的，最慢幾毫秒（主力 26b；其他模型照實記）
CHECK_FIELDS = ('kind', 'thing', 'which', 'field', 'below', 'minutes', 'level', 'to')     # 條件的答案比 spec 的這幾欄（答案寫了的；watch_ask.py 也用）


def recorded(run_dir: Path | None) -> Path:
    """錄過的 S1：--run 給的，或最新一次有每一秒網頁、有送出的那一次。"""
    if run_dir:
        return run_dir
    runs = sorted((sim.ROOT / 'runs').glob('*/meta.json'), reverse=True) if (sim.ROOT / 'runs').is_dir() else []
    got = next((p.parent for p in runs if (p.parent / 'api' / 'live.jsonl').exists()
                and json.loads(p.read_text(encoding='utf-8')).get('document')), None)
    if got is None:
        sim.fail(f'{sim.ROOT / "runs"} 沒有錄好的 S1（sim.py run 錄一次）')
    return got


def again(rows: list[dict], package: str, name: str, other: tuple[str, str]) -> list[dict]:
    """同一份紀錄再做一包（兩包同時在追）：帶著這一包的每一筆抄一份、包的編號與名字換成 other，緊接在原來那一筆後面，編號重排。"""
    out = []
    for r in sorted(rows, key=lambda r: r['id']):
        out.append(r)
        text = json.dumps(r, ensure_ascii=False)
        if package in text:
            out.append(json.loads(text.replace(package, other[0]).replace(name, other[1])))
    return [dict(r, id=k) for k, r in enumerate(out, 1)]


def s1_world(run_dir: Path, root: Path, jobs: Path, want: int, second: str = '') -> web_track.Service:
    """錄過的那一次照紀錄的時間重播（時鐘、資料庫、網頁同 sim.replay），在追的每一包都開始、時機都列出來（共 want 個）、都還沒到就停；
    second：再做一包（名字），兩包同時在追。定期檢查（真的 checks.Checks：讀法檔的 check_add 一節）照錄到的那一秒的網頁與錄好的事件讀（第一百零一次）。"""
    meta = json.loads((run_dir / 'meta.json').read_text(encoding='utf-8'))
    rows = [json.loads(x) for x in (run_dir / 'events.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    names = [meta['document']['task']] + ([second] if second else [])
    rows = again(rows, meta['package'], names[0], (str(uuid.uuid5(uuid.NAMESPACE_URL, meta['package'])), second)) if second else rows
    cfg = sim.place_cfg()
    lines = [json.loads(x) for x in (run_dir / 'api' / 'live.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    topo = json.loads((run_dir / 'api' / 'before' / f'{sim.route_name(cfg["topology"]["get"])}.json').read_text(encoding='utf-8'))['body']
    tick, now = {'at': lines[0]['at'], 'line': lines[0]}, [lines[0]['at']]

    def clock() -> float:
        return tick['at']

    def get(path: str):
        if path == cfg['topology']['get']:
            return topo
        got = tick['line'].get(sim.route_name(path)) or {}
        return got.get('body') if got.get('status') == 200 else None
    board, started = sim.track_board(root, sim.Recorded(rows, clock), get, clock), set()
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]['rmf']
    c = checks.Checks(svc, 'http://replay', str(root / 'checks' / incidents.DOMAIN_DIR.name), fetch=incidents.live_fetch(lines, now, incidents.before_of(run_dir)),
                      clock=clock, events=incidents.event_source(rows, now))
    for line in lines:
        tick.update(at=line['at'], line=line)
        now[0] = line['at']
        if board.trackers:
            board.tick()
        started |= {n for n in names if n not in started and sim.begin(board, n, clock) is not None}
        occasions = board.asks()
        if len(started) == len(names) and len(occasions) == want and not any(o['ts'] for o in occasions):
            return web_track.Service([web_track.Group(board, 24, sim.FLOW)], str(jobs), checks=[c])
    sim.fail(f'{run_dir}：重播到最後都沒有 {len(names)} 包都開始、{want} 個時機都列出來又都還沒到')


def wms_world_service(root: Path, jobs: Path) -> web_track.Service:
    """假的倉庫訂單「第一單」剛收單（架位 A-1、D-1）：照它自己的卡（wms_world.REMIND_CARD）與拓樸。"""
    tmap, bad = datamap.parse(wms_world.CART_MAP, 'wms.md')
    if bad:
        sim.fail(f'假的倉庫的地圖：{bad}')
    card = flowcards.parse(wms_world.REMIND_CARD, 'wms.md')[0][0]
    when = datetime(2026, 12, 18, 9, 0, 0).astimezone()
    rows = [{'id': 1, 'ts': when.isoformat(), 'node': 'wms', 'level': 'info', 'code': 'Y_IN', 'line': 'Y_IN',
             'fields': {'order': 'ord-0001', 'sku': '第一單', 'bins': 'A-1、D-1'}}]
    web = {wms_world.WMS_CFG['topology']['get']: wms_world.WMS_TOPO, '/v1/motion': {'carts': []},
           '/v1/fleet': {'carts': [], 'holds': [], 'zones': [], 'stale_s': 0.3}}

    def clock() -> float:
        return when.timestamp() + 5
    board = tracking.Board(str(root), card, [('wms.md', tmap)], sim.Recorded(rows, clock), web.get, wms_world.WMS_CFG, wms_world.WMS_WORDS, {}, clock)
    if not (board.start('第一單') or {}).get('started'):
        sim.fail('假的倉庫訂單「第一單」沒有開始追')
    return web_track.Service([web_track.Group(board, 2, '訂單')], str(jobs))


def worlds(data: dict, run_dir: Path, tmp: Path, jobs: Path) -> dict:
    """remind_ask.json 的每一個世界 → Service；列的時機（每一包照順序）要跟 json 寫的一樣，不一樣就停。"""
    out = {}
    for name, w in data['worlds'].items():
        n = 2 if w.get('second') else 1
        out[name] = (wms_world_service(tmp / name, jobs / name) if name == 'wms' else
                     s1_world(run_dir, tmp / name, jobs / name, n * len(w['occasions']), w.get('second', '')))
        listed = [o['text'] for o in out[name].occasions()]
        if listed != w['occasions'] * n:
            sim.fail(f'世界 {name} 列的時機跟 {DATA.name} 寫的不一樣（錄的那一次的站不一樣？）：{listed}')
    return out


def wanted(service: web_track.Service, want: dict) -> dict | None:
    """答案的那一個時機（照 key 與哪一包）；該說沒有的、說的是整個走完的是 None。"""
    if want.get('none') or want.get('whole'):
        return None
    return next(o for o in service.occasions() if o['key'] == want['key'] and o['name'] == want.get('name', o['name']))


def matches(option: dict, want: dict) -> bool:
    """候選（job 存的那一個，或 Checks.asks 的）跟條件的答案對得上：還少數字的比東西、哪一個、缺什麼；其他的比 spec 寫了的那幾欄。"""
    if option.get('engine') != 'check':
        return False
    if want.get('need'):
        return (option['thing'], option['which'], option['need']) == (want['thing'], want['which'], want['need'])
    sp = option.get('spec') or {}
    return not option.get('need') and all(sp.get(k) == want[k] for k in CHECK_FIELDS if k in want)


def grade(s: dict, card: dict, service: web_track.Service, chosen: dict | None = None) -> str:
    """一句的結果 → 不對的原因（對了是空字串）：該程式對到的不能叫 AI；說的是整個走完的要照實說本來就會通知；該說沒有的不能挑；挑的要是答案
    那一包的那一個。挑到條件（chosen：job 存的挑到的那一個；還少數字的也算挑了）：答案的 also 有寫那一個才算對。"""
    want, pick = s['want'], card.get('pick')
    if s.get('by') == '程式' and card.get('by') != '程式':
        return '該程式對到的叫了 AI'
    if (chosen or {}).get('engine') == 'check':
        ok = any(matches(chosen, a['check']) for a in want.get('also') or ())
        return '' if ok else f'挑了定期檢查的條件「{chosen["text"]}」'
    if want.get('whole'):
        return '' if card.get('whole') else f'該說走完本來就會通知，{"挑了「" + pick["text"] + "」" if pick else "說「" + str(card.get("none")) + "」"}'
    if want.get('none'):
        return '' if pick is None else f'該說沒有，挑了「{pick["text"]}」'
    aim = f'{want["name"]} {want["key"]}' if want.get('name') else want['key']
    if pick is None:
        return f'該挑 {aim}，說「{card.get("none")}」'
    target = wanted(service, want)
    return '' if (pick['id'], pick['key']) == (target['id'], target['key']) else f'該挑 {aim}，挑了「{pick["text"]}」'


def evaluate(data: dict, services: dict, heard_of, runs: int, jobs: Path) -> list[dict]:
    """每一句跑 runs 次：heard_of(句子, service) → 給 Service.ask 的 heard → [{run, n, kind, world, said, card, by, ms, hear, response, wrong}]。"""
    out = []
    for run in range(1, runs + 1):
        for n, s in enumerate(data['sentences'], 1):
            service = services[s['world']]
            t0 = time.monotonic()
            card = service.ask(s['said'], heard_of(s, service), lambda _note: None)
            ms = round((time.monotonic() - t0) * 1000)
            job = json.loads((jobs / s['world'] / card['ask'] / 'job.json').read_text(encoding='utf-8'))
            calls = jobs / s['world'] / card['ask'] / 'calls.jsonl'
            response = json.loads(calls.read_text(encoding='utf-8').splitlines()[0])['response'] if calls.exists() else ''
            chosen = next((o for o in job['options'] if o['n'] == job.get('chosen')), None)
            out.append({'run': run, 'n': n, 'kind': s['kind'], 'world': s['world'], 'said': s['said'], 'want': s['want'], 'card': card,
                        'by': card.get('by'), 'ms': ms, 'chosen': chosen, 'hear': job['hear'], 'response': response, 'wrong': grade(s, card, service, chosen)})
            mark = '✓' if not out[-1]['wrong'] else f'✗ {out[-1]["wrong"]}'
            print(f'  第 {run} 次 #{n}（{s["kind"]}）「{s["said"]}」：{card.get("by")} {ms} ms {mark}', flush=True)
    return out


def fake_heard(s: dict, service: web_track.Service):
    """--fake：假的 AI 照答案挑（答案那一個的那一行；該說沒有的說沒有）。"""
    target = wanted(service, s['want'])
    return sim.answer_key(f'「{target["name"]}」{target["text"]}' if target else None)


def model_heard(model: str):
    """真的模型（ollama.chat，OLLAMA_HOST 指的那一台）。"""
    import ollama
    return lambda _s, _service: (lambda said, lines, unused: hear.pick(ollama.chat, model, said, lines, unused))


def warm(model: str) -> float:
    """先叫一次（載入模型的時間不算在量的裡面）→ 花了幾秒。"""
    import ollama
    t0 = time.monotonic()
    ollama.chat(model=model, messages=[{'role': 'user', 'content': '好'}], options={'num_ctx': NUM_CTX, 'num_predict': 1}, think=False)
    return round(time.monotonic() - t0, 1)


def report(data: dict, got: list[dict], model: str, runs: int, run_dir: Path, warmed: float | None) -> str:
    """report.md：每一句每一次對不對（誰挑的、幾毫秒）、每一類、規則 3、4 達到了沒。"""
    rows, ok = [], not any(r['wrong'] for r in got)
    for n, s in enumerate(data['sentences'], 1):
        mine = [r for r in got if r['n'] == n]
        want = '沒有' if s['want'].get('none') else '本來就會通知' if s['want'].get('whole') else f'{s["want"].get("name", "")} {s["want"]["key"]}'.strip()
        cells = ' | '.join(('✓' if not r['wrong'] else f'✗ {r["wrong"]}') + f'（{r["by"]} {r["ms"]} ms）' for r in mine)
        rows.append(f'| {n} | {s["kind"]} | {s["world"]} | {s["said"]} | {want} | {cells} |')
    program = [r['ms'] for r in got if r['by'] == '程式']
    ai = [r['ms'] for r in got if r['by'] == 'AI']
    kinds = {}
    for r in got:
        kinds.setdefault(r['kind'], [0, 0])
        kinds[r['kind']][0] += not r['wrong']
        kinds[r['kind']][1] += 1
    return '\n'.join([
        f'# 用說的設提醒：{model}（{runs} 次）', '',
        f'- 時間：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}；提示的版本 {hear.version()}；錄的那一次 {run_dir.name}；'
        f'開始前先叫一次模型：{warmed if warmed is not None else "（假的，不叫）"} 秒',
        f'- 規則 3（每一句每一次都對）：{"達到" if ok else "沒達到"}——{sum(not r["wrong"] for r in got)}/{len(got)}',
        '- 每一類：' + '；'.join(f'{k} {a}/{b}' for k, (a, b) in kinds.items()),
        f'- 規則 4：程式對到的最慢 {max(program, default=0)} ms（要 ≤ {PROGRAM_MS}）；叫 AI 的最慢 {max(ai, default=0)} ms、中位數 '
        f'{round(statistics.median(ai)) if ai else 0} ms（主力 26b 要 ≤ {AI_MS}）', '',
        '| # | 類 | 世界 | 說的（「提醒」後面） | 答案 | ' + ' | '.join(f'第 {k} 次' for k in range(1, runs + 1)) + ' |',
        '|---|---|---|---|---|' + '---|' * runs, *rows, ''])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--model', default='gemma4:26b')
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--fake', action='store_true', help='假的 AI 照答案挑（只驗證評測本身）')
    ap.add_argument('--run', type=Path, help='錄過的那一次（預設最新一次）')
    ap.add_argument('--out', type=Path, help='結果放哪裡（預設 evals/results/remind_ask_<時間>_<模型>/）')
    args = ap.parse_args(argv)
    data, run_dir = json.loads(DATA.read_text(encoding='utf-8')), recorded(args.run)
    name = '假的' if args.fake else args.model.replace(':', '_').replace('/', '_')
    out = args.out or PROJECT / 'evals' / 'results' / f'remind_ask_{datetime.now().strftime("%Y%m%d_%H%M%S")}_{name}'
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        services = worlds(data, run_dir, Path(tmp), out / 'jobs')
        warmed = None if args.fake else warm(args.model)
        got = evaluate(data, services, fake_heard if args.fake else model_heard(args.model), args.runs, out / 'jobs')
    (out / 'runs.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in got), encoding='utf-8')
    text = report(data, got, '假的 AI（照答案挑）' if args.fake else args.model, args.runs, run_dir, warmed)
    (out / 'report.md').write_text(text, encoding='utf-8')
    print(text.split('\n\n| #')[0])
    print(f'結果：{out}')
    return 1 if any(r['wrong'] for r in got) else 0


if __name__ == '__main__':
    sys.exit(main())
