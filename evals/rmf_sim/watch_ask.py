"""用說的設定期檢查與追蹤合成一個入口的真模型評測（框架討論紀錄第一百次，量法 1、2、5、7）：句子與答案在 watch_ask.json（跑之前寫好、記在框架討論紀錄
第一百次；不照結果改句子、答案或提示）。世界是錄好的「車斷線」那一段（~/cah_eval/rmf_sim/incidents/<時間>_offline，不進版控）照紀錄的時間重播到那一包
剛送出、在追、時機都還沒到——追蹤（真的 tracking.Board）與定期檢查（真的 checks.Checks：讀法檔的 check_add 一節，名單照錄到的那一秒、事件照錄好的）都接上；
每一句走跟網頁同一條路（agent_core/background/track.py 的 Service.ask：程式先對兩邊一起，剩好幾個或一個都不剩才叫 AI——agent_core/background/hear.py，
用 --model 的模型）。每一次換無關的字（watch_ask.json 的 fillers：第 1 次原句、第 2 次前面加「麻煩」、第 3 次後面加「，謝謝」），不是同一段字重跑。
看挑到的（時機；條件比種類、東西、哪一個、欄位、低於、分鐘、等級，還少數字的比缺什麼）、該程式對到的有沒有叫 AI、盯不了的有沒有照實說並列可以盯的、
按「對」之前定期檢查有沒有變動（評測不按）。開始前先叫一次模型（載入的時間不算）；世界列的時機跟 watch_ask.json 寫的不一樣就停。

    python3 evals/rmf_sim/watch_ask.py --model gemma4:26b --runs 3
    python3 evals/rmf_sim/watch_ask.py --fake          # 假的 AI 照答案挑：只驗證評測本身（自我測試跑這個，幾秒）
    python3 evals/rmf_sim/watch_ask.py --no-model      # 叫不到模型（真的 hear.pick 連不到）：程式對到的照樣對，其他的列按鈕或可以盯的（量法 5）

結果寫到 evals/results/watch_ask_<時間>_<模型>/：runs.jsonl（每一句每一次：給人看的那一張、挑的是哪一個、AI 回的原文、花多久）、report.md、
jobs/（每一句存的那一筆，跟網頁一樣）。"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(HERE))
import incidents  # noqa: E402  錄好的那幾段（live_fetch、event_source）
import remind_ask  # noqa: E402  先叫一次模型、真的模型（同一套）
import sim  # noqa: E402
from agent_core.background import checks, hear, tracking  # noqa: E402
from agent_core.background import track as web_track  # noqa: E402

DATA = HERE / 'watch_ask.json'
CHECK_FIELDS = ('kind', 'thing', 'which', 'field', 'below', 'minutes', 'level')     # 條件的答案比 spec 的這幾欄（答案寫了的）


def segment(name: str, run_dir: Path | None) -> Path:
    """錄好的那一段：--run 給的，或那個劇本最新一次有錄清單與事件的。"""
    if run_dir:
        return run_dir
    found = sorted(p.parent.parent for p in (sim.ROOT / incidents.FOLDER).glob(f'*_{name}/api/live.jsonl') if (p.parent.parent / 'events.jsonl').exists())
    if not found:
        sim.fail(f'{sim.ROOT / incidents.FOLDER} 沒有錄好的 {name}（incidents.py run {name} 錄一次）')
    return found[-1]


def world(seg: Path, root: Path, jobs: Path, data: dict) -> web_track.Service:
    """錄好的那一段照紀錄的時間重播（時鐘、事件、網頁都照錄的那一秒；名稱表照開始前錄的，incidents.before_of），用名字開始追那一包——時機都列出來又都還沒到、
    名單上有 watch_ask.json 的 roster 寫的那幾個（站的名單是有車停、要來、排隊的：要等車配到、要去第 1 站）就停 → 兩邊都接上的 Service。"""
    rows = incidents.read_jsonl(seg / 'events.jsonl')
    lines = incidents.read_jsonl(seg / 'api' / 'live.jsonl')
    cfg = sim.place_cfg()
    topo = json.loads((seg / 'api' / 'before' / f'{sim.route_name(cfg["topology"]["get"])}.json').read_text(encoding='utf-8'))['body']
    now, tick = [lines[0]['at']], {'line': lines[0]}

    def clock() -> float:
        return now[0]

    def get(path: str):
        if path == cfg['topology']['get']:
            return topo
        got = tick['line'].get(sim.route_name(path)) or {}
        return got.get('body') if got.get('status') == 200 else None
    board = sim.track_board(root / 'tracking', sim.Recorded(rows, clock), get, clock)
    svc = sim.api_common.load_services(str(sim.SKILLS))[0]['rmf']
    c = checks.Checks(svc, 'http://replay', str(root / 'checks' / incidents.DOMAIN_DIR.name), fetch=incidents.live_fetch(lines, now, incidents.before_of(seg)),
                      clock=clock, events=incidents.event_source(rows, now))
    started = False
    for line in lines:
        now[0], tick['line'] = line['at'], line
        if board.trackers:
            board.tick()
        started = started or sim.begin(board, data['package'], clock) is not None
        occasions = board.asks()
        if not started or len(occasions) != len(data['occasions']) or any(o['ts'] for o in occasions):
            continue
        if any(key not in c.roster(thing)[0] for thing, keys in data['roster'].items() for key in keys):
            continue
        listed = [o['text'] for o in occasions]
        if listed != data['occasions']:
            sim.fail(f'列的時機跟 {DATA.name} 寫的不一樣（錄的那一次的站不一樣？）：{listed}')
        return web_track.Service([web_track.Group(board, 24, sim.FLOW)], str(jobs), checks=[c])
    sim.fail(f'{seg}：重播到最後都沒有「{data["package"]}」開始追、時機都列出來又都還沒到、名單上有 {data["roster"]}')


def matches(option: dict, want: dict) -> bool:
    """候選（job 存的那一個，或 Checks.asks 的）跟條件的答案對得上：還少數字的比東西、哪一個、缺什麼；其他的比 spec 寫了的那幾欄。"""
    if option.get('engine') != 'check':
        return False
    if want.get('need'):
        return (option['thing'], option['which'], option['need']) == (want['thing'], want['which'], want['need'])
    sp = option.get('spec') or {}
    return not option.get('need') and all(sp.get(k) == want[k] for k in CHECK_FIELDS if k in want)


def aim(want: dict) -> str:
    """答案寫成一句（報告與不對的原因）。"""
    if want.get('none'):
        return '盯不了'
    if 'key' in want:
        return f'追蹤 {want["key"]}'
    w = want['check']
    parts = [w['thing'], w['which'] or '全部'] + [f'{k}={w[k]}' for k in CHECK_FIELDS[2:] if w.get(k) not in (None, '')] + ([f'缺{w["need"]}'] if w.get('need') else [])
    return '條件 ' + ' '.join(str(p) for p in parts)


def grade(s: dict, card: dict, job: dict) -> str:
    """一句的結果 → 不對的原因（對了是空字串）：該程式對到的不能叫 AI；盯不了的要照實說並列可以盯的；時機要是那一個；條件比挑的那一個（job 的 chosen）。"""
    want, pick = s['want'], card.get('pick')
    if s.get('by') == '程式' and card.get('by') != '程式':
        return '該程式對到的叫了 AI'
    got = (pick or {}).get('text') or card.get('need') or card.get('none')
    if want.get('none'):
        if pick or card.get('need'):
            return f'該說盯不了，挑了「{got}」'
        return '' if card.get('menu') else f'說「{card.get("none")}」但沒有列可以盯的'
    if 'key' in want:
        ok = pick and not pick['id'].startswith(web_track.CHECK_ID) and pick['key'] == want['key']
        return '' if ok else f'該挑{aim(want)}，{"挑了「" + got + "」" if pick else "說「" + str(got) + "」"}'
    chosen = next((o for o in job['options'] if o['n'] == job.get('chosen')), None)
    if chosen is None or not matches(chosen, want['check']):
        return f'該挑{aim(want)}，{"挑了「" + chosen["text"] + "」" if chosen else "說「" + str(got) + "」"}'
    if want['check'].get('need'):
        return '' if card.get('need') and not pick else f'該照實問數字，卡片是「{got}」'
    return '' if pick else f'挑對了但沒有給人按「對」：「{got}」'


def evaluate(data: dict, service: web_track.Service, heard_of, runs: int, jobs: Path) -> list[dict]:
    """每一句跑 runs 次（每一次照 fillers 加無關的字）：heard_of(句子, 加了字的那一句, service) → 給 Service.ask 的 heard
    → [{run, n, kind, said, want, card, by, ms, chosen, hear, response, changed, wrong}]（changed：問完之後定期檢查你加的有沒有變動——評測不按，要是 0）。"""
    out, c = [], service.checks[0]
    for run in range(1, runs + 1):
        head, tail = data['fillers'][(run - 1) % len(data['fillers'])]
        for n, s in enumerate(data['sentences'], 1):
            said = f'{head}{s["said"]}{tail}'
            t0 = time.monotonic()
            card = service.ask(said, heard_of(s, said, service), lambda _note: None)
            ms = round((time.monotonic() - t0) * 1000)
            job = json.loads((jobs / card['ask'] / 'job.json').read_text(encoding='utf-8'))
            calls = jobs / card['ask'] / 'calls.jsonl'
            response = json.loads(calls.read_text(encoding='utf-8').splitlines()[0])['response'] if calls.exists() else ''
            chosen = next((o for o in job['options'] if o['n'] == job.get('chosen')), None)
            out.append({'run': run, 'n': n, 'kind': s['kind'], 'said': said, 'want': s['want'], 'card': card, 'by': card.get('by'), 'ms': ms,
                        'chosen': chosen, 'hear': job['hear'], 'response': response, 'changed': len(c.added), 'wrong': grade(s, card, job)})
            mark = '✓' if not out[-1]['wrong'] else f'✗ {out[-1]["wrong"]}'
            print(f'  第 {run} 次 #{n}（{s["kind"]}）「{said}」：{card.get("by")} {ms} ms {mark}', flush=True)
    return out


def fake_heard(s: dict, said: str, service: web_track.Service):
    """--fake：假的 AI 照答案挑（答案那一個的那一行：時機寫「名字」那個時機，條件寫「條件：」那一句；盯不了的說沒有）。"""
    want, line = s['want'], None
    if 'key' in want:
        line = next(web_track._line(o) for o in service.occasions() if o['key'] == want['key'])
    elif 'check' in want:
        drop = tracking.narrow(said, [dict(o, engine='track') for o in service.occasions()])[0]
        line = next((f'條件：{o["text"]}' for o in service.checks[0].asks(said, drop)[0] if matches(o, want['check'])), None)
    return sim.answer_key(line)


def dead_heard(_s: dict, said: str, _service: web_track.Service):
    """--no-model：真的 hear.pick，模型連不到（跟 OLLAMA 沒開一樣丟錯）。"""
    def chat(**_kw):
        raise ConnectionError('連不到模型（評測：--no-model）')
    return lambda text, lines: hear.pick(chat, '（沒有模型）', text, lines)


def no_model_problems(data: dict, got: list[dict]) -> list[str]:
    """量法 5：叫不到模型時，該程式對到的照樣對；其他的不能挑（沒有 AI），要列按鈕或可以盯的。"""
    out = []
    for r in got:
        if data['sentences'][r['n'] - 1].get('by') == '程式' or r['by'] == '程式':
            if r['wrong']:
                out.append(f'#{r["n"]} 程式對到的：{r["wrong"]}')
        elif not (r['card'].get('others') or r['card'].get('menu')):
            out.append(f'#{r["n"]} 叫不到模型時應該列按鈕或可以盯的：{r["card"].get("none")}')
    return out


def report(data: dict, got: list[dict], model: str, runs: int, seg: Path, warmed: float | None, extra: list[str]) -> str:
    """report.md：每一句每一次對不對（誰挑的、幾毫秒）、每一類、量法 7 的四條。"""
    rows = []
    for n, s in enumerate(data['sentences'], 1):
        mine = [r for r in got if r['n'] == n]
        cells = ' | '.join(('✓' if not r['wrong'] else f'✗ {r["wrong"]}') + f'（{r["by"]} {r["ms"]} ms）' for r in mine)
        rows.append(f'| {n} | {s["kind"]} | {s["said"]} | {aim(s["want"])}{"（程式）" if s.get("by") == "程式" else ""} | {cells} |')
    kinds = {}
    for r in got:
        kinds.setdefault(r['kind'], [0, 0])
        kinds[r['kind']][0] += not r['wrong']
        kinds[r['kind']][1] += 1
    every = all(not r['wrong'] for r in got)
    six = [r for r in got if r['want'].get('none')]
    program = [r for r in got if data['sentences'][r['n'] - 1].get('by') == '程式']
    ai = [r['ms'] for r in got if r['by'] == 'AI']
    return '\n'.join([
        f'# 用說的設定期檢查與追蹤（一個入口）：{model}（{runs} 次）', '',
        f'- 時間：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}；提示的版本 {hear.version()}；錄的那一段 {seg.name}；'
        f'開始前先叫一次模型：{warmed if warmed is not None else "（不叫）"} 秒',
        f'- 每一句每一次都對：{"達到" if every else "沒達到"}——{sum(not r["wrong"] for r in got)}/{len(got)}',
        '- 每一類：' + '；'.join(f'{k} {a}/{b}' for k, (a, b) in kinds.items()),
        f'- ⑥ 盯不了的每一句都照實說（列可以盯的）：{sum(not r["wrong"] for r in six)}/{len(six)}',
        f'- 程式對得到的叫 AI：{sum(r["by"] != "程式" for r in program)} 次（要 0）；按「對」之前定期檢查的變動：{max((r["changed"] for r in got), default=0)} 筆（要 0）',
        f'- 叫 AI 的最慢 {max(ai, default=0)} ms、中位數 {round(statistics.median(ai)) if ai else 0} ms', *extra, '',
        '| # | 類 | 說的（第 1 次的原句） | 答案 | ' + ' | '.join(f'第 {k} 次' for k in range(1, runs + 1)) + ' |',
        '|---|---|---|---|' + '---|' * runs, *rows, ''])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--model', default='gemma4:26b')
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--fake', action='store_true', help='假的 AI 照答案挑（只驗證評測本身）')
    ap.add_argument('--no-model', action='store_true', help='叫不到模型（量法 5）')
    ap.add_argument('--run', type=Path, help='錄好的那一段（預設最新一次）')
    ap.add_argument('--out', type=Path, help='結果放哪裡（預設 evals/results/watch_ask_<時間>_<模型>/）')
    args = ap.parse_args(argv)
    data = json.loads(DATA.read_text(encoding='utf-8'))
    seg = segment(data['segment'], args.run)
    name = '假的' if args.fake else '沒有模型' if args.no_model else args.model.replace(':', '_').replace('/', '_')
    out = args.out or PROJECT / 'evals' / 'results' / f'watch_ask_{datetime.now().strftime("%Y%m%d_%H%M%S")}_{name}'
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        service = world(seg, Path(tmp), out / 'jobs', data)
        warmed = None if args.fake or args.no_model else remind_ask.warm(args.model)
        heard_of = fake_heard if args.fake else dead_heard if args.no_model else (lambda s, said, sv: remind_ask.model_heard(args.model)(s, sv))
        got = evaluate(data, service, heard_of, args.runs, out / 'jobs')
    extra = []
    if args.no_model:
        bad = no_model_problems(data, got)
        extra = [f'- 量法 5（叫不到模型）：{"達到" if not bad else "沒達到——" + "；".join(bad)}']
    (out / 'runs.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in got), encoding='utf-8')
    label = '假的 AI（照答案挑）' if args.fake else '沒有模型（叫不到）' if args.no_model else args.model
    text = report(data, got, label, args.runs, seg, warmed, extra)
    (out / 'report.md').write_text(text, encoding='utf-8')
    print(text.split('\n\n| #')[0])
    print(f'結果：{out}')
    if args.no_model:
        return 1 if no_model_problems(data, got) else 0
    return 1 if any(r['wrong'] for r in got) else 0


if __name__ == '__main__':
    sys.exit(main())
