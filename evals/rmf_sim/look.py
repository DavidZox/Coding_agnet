"""看圖用現在的調度系統再看一次（框架討論紀錄第 5 節〈v1〉：做法與規則跑之前寫在那裡；不照結果改題目、答案或判法）。
看圖照第 26 步那一套（vision/zoom.py 的 run，凍結、不改），26b，4 輪（溫度 0 一次、預設的溫度三次），跟 docs/視覺模態說明.md 第 5 節一樣。

site　現在部署用的地圖（rmf_deploy.sh 寫的那一張，在 sim.py build 匯出的原始碼裡）的 site_map 局部圖（半徑 3 m）。8 個位置由程式挑：
      有名字的點照名稱排序，先挑第一個，之後每次挑離已經挑的最遠的。每個位置兩題：框站的紅點（0.3 m 以外、3 m 內最近的有名字的點）、
      框機器人（畫在這個位置、車頭朝它的第一條路段，第一張的中心偏開 1.1 m）。框的中心離答案 10 cm 內算中。
capture　起模擬的調度系統跑 S1（sim.py run s1 --keep，照常錄一次），無頭的 Chrome 開調度系統自己的網頁（1920×1080；沒登入時登入畫面
      蓋住整頁，用它自己的登入框登入）、「即時地圖」、「全圖」，每 2 秒拍一張整頁；拍之前、之後各讀一次頁面畫上去的車（topoRobots：網頁從
      /api/ws 收到的 x、y、朝向），兩次一樣、拍完沒有被登入畫面蓋住才留（沒留的幾張、為什麼，寫在 frames.json 的 dropped）。
web　照規則挑 capture 拍的幾張（停在站旁邊、在走的每一段的中間那一張），每一張三題（在哪一站旁邊、車頭朝哪、在哪一個交通管制區），
      答案由程式從同一刻的車與 /api/topology 算；切塊放大與一次看整張各 4 輪。

    python3 evals/rmf_sim/look.py site [--fake]
    python3 evals/rmf_sim/look.py capture                  # 要 docker 與 Chrome；同一時間不要跑別的模擬
    python3 evals/rmf_sim/look.py web [--shots <capture 的結果目錄>] [--fake]

--fake：不叫模型，照答案回（只驗證評測本身：出題、判分、報告；自我測試用）。結果寫到 evals/results/look_<時間>_<site｜capture｜web>/
（不進版控：有實際廠區的地圖）：questions.json、runs.jsonl（每一題每一次：回答、框、花多久、每一次叫模型的原文）、report.md、jobs/（每一張圖）。"""
from __future__ import annotations

import argparse
import base64
import json
import math
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path[:0] = [str(PROJECT), str(PROJECT / 'skills_system' / 'scripts'), str(HERE)]
import sim  # noqa: E402
from evals import browser  # noqa: E402

MODEL = 'gemma4:26b'
ROUNDS = (('t0', {'temperature': 0, 'num_ctx': 12288}), ('d1', None), ('d2', None), ('d3', None))   # 第 5 節的 4 輪
DEADLINE = 300            # 一題最多幾秒（zoom.run 的期限，同第 26 步的量測）
FOCI, RADIUS, SHIFT = 8, 3.0, 1.1    # site：幾個位置、局部圖的半徑、框機器人時第一張的中心偏開幾公尺
DOT_MIN, HIT_M = 0.3, 0.10           # site：框紅點的點離位置多遠以外；框的中心離答案幾公尺內算中
VIEW, EVERY = (1920, 1080), 2.0      # capture：網頁的大小、幾秒拍一張
STILL, MOVING = 0.1, 0.3             # web：4 秒內動不到幾公尺算停著、動幾公尺以上算在走
SPAN = 4.0
AT_M, AWAY_M = 1.0, 2.0              # web：停著且離最近的有名字的點幾公尺內、在走且幾公尺以上
DIAG, EDGE = 15.0, 0.3               # web：朝向離斜 45° 幾度以內不問、離交通管制區的邊幾公尺以內不問
RULE_DOT, RULE_MISS, RULE_BOX = 0.08, 0.2, 7 / 8     # site 的規則：紅點誤差的中位數、挑錯格、機器人有框的
RULE_RIGHT, RULE_SECONDS = 0.8, 20                   # web 的規則：切塊放大每一輪答對幾成以上；一題幾秒內
NOT_HERE = '不在站旁邊'
WORDS = ('右', '上', '左', '下')                        # 朝向 0°、90°、180°、270°（網頁的地圖 y 朝上）
NOT_DIRECTION = ('畫面上', '畫面中', '上下', '左右', '以上', '上述')   # 判方向時先拿掉（不是方向的寫法）
QUESTIONS = {
    'station': '畫面上的 {robot} 在哪一站旁邊？只寫站名；不在任何一站旁邊就寫「不在站旁邊」；看不清楚就寫「看不清楚」。',
    'heading': '畫面上的 {robot} 車頭朝畫面的哪一邊（上、下、左、右）？只寫一個；看不清楚就寫「看不清楚」。',
    'zone': '畫面上的 {robot} 在不在交通管制區（淺藍底、虛線框）裡？在的話寫那一區的名字，不在就寫「不在」；看不清楚就寫「看不清楚」。',
}
CONDS = (('zoom', None), ('full', 0))   # web 的兩種給法：切塊放大（預設的層數）、一次看整張


def fail(msg: str) -> None:
    sys.exit(f'[ERROR] {msg}')


def out_dir(kind: str, given: Path | None = None) -> Path:
    out = given or PROJECT / 'evals' / 'results' / f'look_{datetime.now().strftime("%Y%m%d_%H%M%S")}_{kind}'
    out.mkdir(parents=True, exist_ok=True)
    return out


# ---------------------------------------------------------------- 幾何（答案由程式算）
def nearest(named: list[tuple[str, float, float]], x: float, y: float) -> tuple[str | None, float]:
    """有名字的點 [(名稱, x, y)] → 離 (x, y) 最近的 (名稱, 公尺)。"""
    best = min(named, key=lambda p: math.hypot(p[1] - x, p[2] - y), default=None)
    return (best[0], math.hypot(best[1] - x, best[2] - y)) if best else (None, math.inf)


def inside(ring: list, x: float, y: float) -> bool:
    c = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def to_edge(ring: list, x: float, y: float) -> float:
    """點到多邊形的邊最近幾公尺。"""
    def seg(a, b):
        (x1, y1), (x2, y2) = a, b
        L = (x2 - x1) ** 2 + (y2 - y1) ** 2
        t = 0 if L == 0 else max(0.0, min(1.0, ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / L))
        return math.hypot(x - x1 - t * (x2 - x1), y - y1 - t * (y2 - y1))
    return min(seg(a, b) for a, b in zip(ring, ring[1:] + ring[:1]))


def heading_word(theta: float | None) -> str | None:
    """朝向（弧度，地圖座標、逆時針）→ 畫面的上下左右；離斜 45° DIAG 度以內是 None（不問）。"""
    if theta is None:
        return None
    deg = math.degrees(theta) % 360
    if abs(deg % 90 - 45) < DIAG:
        return None
    return WORDS[int(((deg + 45) % 360) // 90)]


def pick_foci(named: list[tuple[str, float, float, object]], n: int = FOCI) -> list:
    """有名字的點 [(名稱, x, y, 索引)] → 照名稱排序，先挑第一個，之後每次挑離已經挑的最遠的（一樣遠的取名稱在前的）。"""
    pts = sorted(named, key=lambda p: p[0])
    chosen = pts[:1]
    while len(chosen) < min(n, len(pts)):
        rest = [p for p in pts if p not in chosen]
        chosen.append(max(rest, key=lambda p: (min(math.hypot(p[1] - c[1], p[2] - c[2]) for c in chosen), -pts.index(p))))
    return chosen


# ---------------------------------------------------------------- 判分
def mentioned(text: str, names: list[str], kind: set[str]) -> set[str]:
    """回答裡出現的名稱：所有名稱照長的先對、對到的字拿掉（「往FR取貨」是區名，不會再算成站名 FR取貨），只留 kind 裡的。"""
    t = re.sub(r'\s', '', text or '').casefold()
    got = set()
    for name in sorted(set(names), key=len, reverse=True):
        key = re.sub(r'\s', '', name).casefold()
        if key and key in t:
            t = t.replace(key, '\0')
            got.add(name)
    return got & kind


def judge(kind: str, answer: str, key: str, names: list[str], mine: set[str]) -> str:
    """→ 對｜看不清楚｜錯。names＝所有站名與區名（對名稱用）；mine＝這一題那一種的名稱（站名、區名或方向字）。"""
    text = re.sub(r'\s', '', answer or '')
    if kind == 'heading':
        for w in NOT_DIRECTION:
            text = text.replace(w, '')
        got = {w for w in WORDS if w in text}
    else:
        got = mentioned(text, names, mine)
    if key.startswith('不在'):
        if not got and '不在' in text:
            return '對'
    elif got == {key}:
        return '對'
    if not got and '看不清' in text:
        return '看不清楚'
    return '錯'


def judge_box(truth: list[float], r: dict) -> tuple[bool, float | None, bool]:
    """site：→ (中了沒, 差幾公尺或 None, 答案在不在最後那幾張圖裡)。同第 26 步的量測。"""
    tx, ty = truth
    within = any(f['rect'][0] <= tx <= f['rect'][2] and f['rect'][1] <= ty <= f['rect'][3] for f in r['finals'])
    if not r['boxes']:
        return False, None, within
    cx, cy = r['boxes'][0]['center']
    err = math.hypot(cx - tx, cy - ty)
    return err <= HIT_M, err, within


# ---------------------------------------------------------------- 看一次（zoom.run；--fake 不叫模型）
def look(src, question: str, opts, depth, jdir: Path, fake: dict | None = None) -> dict:
    """一題看一次 → {seconds, calls, answer, boxes, notes, finals}。fake＝{answer, center, rect}：不叫模型，照答案回。"""
    jdir.mkdir(parents=True, exist_ok=True)
    if fake is not None:
        return {'seconds': 0.0, 'calls': [], 'answer': fake['answer'], 'notes': [],
                'boxes': [{'center': fake['center']}] if fake.get('center') else [], 'finals': [{'rect': fake['rect'], 'depth': 0}]}
    from vision import zoom
    from vision.inference import analyze
    calls = []

    def ask(step, system, user, images, schema, timeout):
        t = time.time()
        raw = analyze(images, user, model=MODEL, system_prompt=system, format=schema, options=opts, timeout=int(timeout))
        calls.append({'step': step, 'seconds': round(time.time() - t, 2), 'response': raw})
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def save(name, im):
        p = jdir / name
        im.save(p)
        return str(p)
    t0 = time.time()
    job = zoom.run(src, question, ask, save, t0 + DEADLINE, depth)
    views = job['views']
    return {'seconds': round(time.time() - t0, 1), 'calls': calls, 'answer': job['answer'], 'boxes': job['boxes'], 'notes': job['notes'],
            'finals': [{'rect': views[n]['rect'], 'depth': views[n]['depth'], 'png': views[n]['final_png']} for n in job['finals']]}


# ---------------------------------------------------------------- site
def deployed_map() -> Path:
    """sim.py build 匯出的原始碼裡、部署用的那一張拓譜圖（rmf_deploy.sh 的 MAP_SCENARIO、MAP_FILENAME）。"""
    src = sim.ROOT / 'src' / sim.src_key()
    deploy = src / 'src' / sim.DEPLOY / 'scripts' / 'rmf_deploy.sh'
    if not deploy.exists():
        fail(f'{src} 沒有匯出的原始碼：先 python3 evals/rmf_sim/sim.py build')
    scenario, map_file = sim.deploy_map(deploy.read_text(encoding='utf-8'))
    return src / 'src' / 'fih_rmf_maps' / 'maps' / scenario / map_file


def first_heading(m: dict, i) -> float:
    """點 i 的第一條路段（照拓譜圖的順序）往外的方向（弧度）；沒有路段是 0。"""
    for e in m['edges']:
        if i in (e['a'], e['b']):
            path = e['path'] if e['a'] == i else e['path'][::-1]
            p, q = m['points'][path[0]], m['points'][path[1]]
            return math.atan2(q['y'] - p['y'], q['x'] - p['x'])
    return 0.0


def site_questions(path: Path) -> list[dict]:
    import site_map_cmd as sm
    m = sm.load(str(path))
    f = sm.facts(m)
    named = [(m['points'][i]['props']['name'], m['points'][i]['x'], m['points'][i]['y'], i) for i in f['nodes']
             if m['points'][i]['props'].get('name')]
    qs = []
    for k, (name, x, y, i) in enumerate(pick_foci(named), 1):
        at = f'{x},{y},{first_heading(m, i)}'
        focus, err = sm.focus_point(m, f, at)
        if err:
            fail(err)
        loc = sm.local(m, f, focus, RADIUS)
        rec = {'tool': 'site_map', 'map': str(path), 'robot': sm.ROBOT_M, 'at': at, 'radius': RADIUS, 'zoom': None}
        near = [j for d, j, _ in loc['near'] if m['points'][j]['props'].get('name') and d > DOT_MIN]
        if near:
            p = m['points'][near[0]]
            qs.append({'id': f'm{k}D', 'kind': 'dot', 'focus': name, 'rec': rec, 'shift': None, 'truth': [p['x'], p['y']],
                       'question': f'標著「{sm._label(p)}」的紅點在哪？請框出紅點本身。'})
        a = math.radians(137.5 * k)
        qs.append({'id': f'm{k}R', 'kind': 'robot', 'focus': name, 'rec': rec, 'shift': [SHIFT * math.cos(a), SHIFT * math.sin(a)],
                   'truth': [x, y], 'question': '紫色的機器人方框在哪？請框出整個方框。'})
    return qs


def map_source(q: dict, jdir: Path):
    """site_map 的局部圖（image_zoom 的 _Map）；給了 shift 時第一張的中心偏開（機器人照它真正的位置畫，不在正中間）。"""
    import image_zoom_cmd as iz
    src = iz._Map(q['rec'], str(jdir))
    if q['shift']:
        c = {'x': src.focus['x'] + q['shift'][0], 'y': src.focus['y'] + q['shift'][1], 'yaw': None, 'kind': 'zoom', 'label': '畫面'}
        src.loc = dict(src.sm.local(src.m, src.f, c, q['rec']['radius']), mark=src.focus)
    return src


def cmd_site(args) -> int:
    path = deployed_map()
    out = out_dir('site', args.out)
    qs = site_questions(path)
    (out / 'questions.json').write_text(json.dumps(qs, ensure_ascii=False, indent=1), encoding='utf-8')
    rows = []
    for tag, opts in ROUNDS:
        for q in qs:
            jdir = out / 'jobs' / f'{q["id"]}_{tag}'
            fake = {'answer': q['question'], 'center': q['truth'], 'rect': [q['truth'][0] - 1, q['truth'][1] - 1, q['truth'][0] + 1,
                                                                            q['truth'][1] + 1]} if args.fake else None
            src = None if args.fake else map_source(q, jdir)
            r = dict(look(src, q['question'], opts, None, jdir, fake), id=q['id'], kind=q['kind'], tag=tag)
            r['hit'], r['err'], r['within'] = judge_box(q['truth'], r)
            rows.append(r)
            if not args.fake:
                print(tag, q['id'], len(r['calls']), r['seconds'], 'hit' if r['hit'] else r['err'], flush=True)
    return finish(out, rows, site_report(qs, rows, path, args.fake), site_ok(rows))


def site_ok(rows: list[dict]) -> bool:
    dots = [r['err'] for r in rows if r['kind'] == 'dot' and r['err'] is not None]
    robots = [r for r in rows if r['kind'] == 'robot']
    return (bool(dots) and statistics.median(dots) <= RULE_DOT and sum(not r['within'] for r in rows) <= RULE_MISS * len(rows)
            and sum(bool(r['boxes']) for r in robots) >= RULE_BOX * len(robots))


def site_report(qs: list[dict], rows: list[dict], path: Path, fake: bool) -> str:
    lines = [f'# 看圖：現在的地圖套件（{"假的，不叫模型" if fake else MODEL}，{len(ROUNDS)} 輪）', '',
             f'- 時間：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}；地圖：{path.parent.name}/{path.name}；位置：' +
             '、'.join(dict.fromkeys(q['focus'] for q in qs)), '']
    for kind, title in (('dot', '框站的紅點'), ('robot', '框機器人')):
        got = [r for r in rows if r['kind'] == kind]
        errs = [r['err'] for r in got if r['err'] is not None]
        lines.append(f'- {title}：中 {sum(r["hit"] for r in got)}/{len(got)}、有框 {sum(bool(r["boxes"]) for r in got)}/{len(got)}、'
                     f'誤差的中位數 {statistics.median(errs) * 100:.1f} cm' if errs else f'- {title}：{len(got)} 次都沒有框')
    lines += [f'- 挑錯格（答案不在最後的圖裡）：{sum(not r["within"] for r in rows)}/{len(rows)}',
              f'- 一題最長 {max(r["seconds"] for r in rows):.1f} 秒', '',
              f'規則（框架討論紀錄〈v1〉）：紅點誤差的中位數 ≤ {RULE_DOT * 100:g} cm、挑錯格 ≤ {RULE_MISS:.0%}、機器人有框的 ≥ {RULE_BOX:.1%}——'
              f'{"達到" if site_ok(rows) else "沒達到"}', '',
              '| 題 | 位置 | ' + ' | '.join(t for t, _ in ROUNDS) + ' |', '|---|---|' + '---|' * len(ROUNDS)]
    for q in qs:
        cells = []
        for tag, _ in ROUNDS:
            r = next(r for r in rows if r['id'] == q['id'] and r['tag'] == tag)
            cells.append(('✓ ' if r['hit'] else '') + (f'{r["err"] * 100:.0f} cm' if r['err'] is not None else '沒有框')
                         + ('' if r['within'] else '（挑錯格）'))
        lines.append(f'| {q["id"]} {"紅點" if q["kind"] == "dot" else "機器人"} | {q["focus"]} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------- capture
def page_robots(page) -> dict:
    return json.loads(page.js('JSON.stringify(topoRobots)') or '{}')


PX = ("JSON.stringify(Object.fromEntries(Array.from(document.querySelectorAll('#robotLayer circle[data-robot]')).map(c => {"
      "const r = c.getBoundingClientRect(); return [c.dataset.robot, [r.x + r.width / 2, r.y + r.height / 2, r.width]]; })))")
STAGE = "JSON.stringify((r => [r.x, r.y, r.width, r.height])(document.getElementById('topoStage').getBoundingClientRect()))"
LOGGED_IN = "document.getElementById('userBox').classList.contains('show')"
ASKS_LOGIN = "document.getElementById('loginOverlay').style.display === 'flex'"   # 沒登入時這個登入畫面蓋住整頁


def same(a: dict, b: dict) -> bool:
    keys = set(a) | set(b)
    return all((a.get(k) or {}).get(c) == (b.get(k) or {}).get(c) for k in keys for c in ('x', 'y', 'theta'))


def login(page) -> None:
    """沒登入時用網頁自己的登入框登入（帳號、角色照它預設的，同模擬的操作員）。"""
    if not page.js(LOGGED_IN):
        page.js('submitLogin()')
        page.until(LOGGED_IN, 30, '登入')


def open_map(page, url: str) -> list[float]:
    """打開調度系統的網頁（等它問完登入了沒）、登入、切到「即時地圖」、全圖 → 地圖那一塊在畫面上的 [x, y, 寬, 高]。"""
    page.go(url, ready=f'{LOGGED_IN} || {ASKS_LOGIN}')
    login(page)
    page.js("document.querySelector('.tab-btn[data-tab=\"map\"]').click()")
    page.until("document.querySelectorAll('#topoSvg circle, #topoSvg text').length > 20", 60, '即時地圖畫好')
    time.sleep(1.0)
    page.js('fitTopo()')
    return json.loads(page.js(STAGE))


def shoot(page) -> tuple[bytes, dict | None, str | None]:
    """拍一張整頁 → (png, {at, robots, px} 或 None, 不留的原因)：拍之前、之後讀的車不一樣是「在動」；
    拍完登入畫面蓋著是「登入畫面」（重新登入，下一張照常拍）。"""
    before = page_robots(page)
    png = base64.b64decode(page.call('Page.captureScreenshot', format='png')['data'])
    at, after = time.time(), page_robots(page)
    if page.js(ASKS_LOGIN):
        login(page)
        return png, None, '登入畫面'
    if not same(before, after):
        return png, None, '在動'
    return png, {'at': round(at, 3), 'robots': after, 'px': json.loads(page.js(PX) or '{}')}, None


def cmd_capture(args) -> int:
    chrome = browser.chrome_path()
    if not chrome:
        fail('這台沒有 Chrome（google-chrome、chromium）')
    out = out_dir('capture', args.out)
    (out / 'frames').mkdir()
    log = open(out / 'sim.log', 'w', encoding='utf-8')
    proc = subprocess.Popen([sys.executable, '-B', str(HERE / 'sim.py'), 'run', 's1', '--keep'], cwd=PROJECT, stdout=log,
                            stderr=subprocess.STDOUT)
    page, frames, stage, dropped = None, [], None, {}
    try:
        end = time.time() + 900
        while not (topo := _topology()):
            if proc.poll() is not None or time.time() > end:
                fail(f'模擬沒有起來（{out}/sim.log）')
            time.sleep(1)
        (out / 'topology.json').write_text(json.dumps(topo, ensure_ascii=False), encoding='utf-8')
        page = browser.Page(chrome, str(out / 'browser'), *VIEW)
        stage = open_map(page, sim.WEB + '/')
        print(f'▶ 開始拍（每 {EVERY:g} 秒；{out}/frames）', flush=True)
        nxt = time.time()
        while proc.poll() is None:
            png, fr, why = shoot(page)
            if fr:
                (out / 'frames' / f'{len(frames):03d}.png').write_bytes(png)
                frames.append({'k': len(frames), **fr})
            else:
                dropped[why] = dropped.get(why, 0) + 1
            nxt += EVERY
            time.sleep(max(0.0, nxt - time.time()))
    finally:
        if page:
            page.close()
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=60)
        subprocess.run([sys.executable, '-B', str(HERE / 'sim.py'), 'down'], cwd=PROJECT, stdout=log, stderr=subprocess.STDOUT)
        log.close()
    run_dir = next((line.split('錄好了：', 1)[1].split('；', 1)[0].strip() for line in (out / 'sim.log').read_text(encoding='utf-8').splitlines()
                    if '錄好了：' in line), '')
    meta = json.loads((Path(run_dir) / 'meta.json').read_text(encoding='utf-8')) if run_dir else {}
    (out / 'frames.json').write_text(json.dumps({'run': run_dir, 'robot': meta.get('robot'), 'view': VIEW, 'every': EVERY, 'stage': stage,
                                                 'dropped': dropped, 'frames': frames},
                                                ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'[PASS] 拍了 {len(frames)} 張、沒留 {dropped or 0}（S1：{run_dir or "看 sim.log"}）：{out}')
    return 0


def _topology() -> dict | None:
    """模擬的網頁起來了、拓譜圖有點 → /api/topology 的內容；還沒是 None。"""
    try:
        status, body, _ = sim.http('GET', '/api/topology', timeout=3.0)
    except OSError:
        return None
    return body if status == 200 and isinstance(body, dict) and body.get('nodes') else None


# ---------------------------------------------------------------- web
def choose(frames: list[dict], robot: str, topo: dict) -> list[dict]:
    """capture 拍的 → 照規則挑的那幾張，每一張附三題的答案（None＝這一張不問這一題）。"""
    named = [(n['name'], n['x'], n['y']) for n in topo['nodes'] if n.get('name')]
    zones = [z for z in topo['zones'] if z.get('type') == 'traffic_zone']
    rows = [(fr, (fr['robots'].get(robot) or {})) for fr in frames]
    rows = [(fr, r) for fr, r in rows if r.get('x') is not None and r.get('y') is not None]
    segs = []
    for idx, (fr, r) in enumerate(rows):
        prev = [p for p, _ in rows[:idx] if fr['at'] - p['at'] >= SPAN - 0.5]
        if not prev:
            continue
        p = prev[-1]['robots'][robot]
        moved = math.hypot(r['x'] - p['x'], r['y'] - p['y'])
        name, d = nearest(named, r['x'], r['y'])
        kind = (('at', name) if moved < STILL and d <= AT_M else ('away', None) if moved >= MOVING and d >= AWAY_M else None)
        if kind and segs and segs[-1]['kind'] == kind and segs[-1]['last'] == idx - 1:
            segs[-1]['frames'].append(fr)
            segs[-1]['last'] = idx
        elif kind:
            segs.append({'kind': kind, 'frames': [fr], 'last': idx})
    picked = []
    for s in segs:
        fr = s['frames'][len(s['frames']) // 2]
        r = fr['robots'][robot]
        ring_in = [z['name'] for z in zones if inside(z['points'], r['x'], r['y'])]
        close = any(to_edge(z['points'], r['x'], r['y']) < EDGE for z in zones)
        picked.append({'k': fr['k'], 'at': fr['at'], 'x': r['x'], 'y': r['y'], 'theta': r.get('theta'),
                       'keys': {'station': s['kind'][1] if s['kind'][0] == 'at' else NOT_HERE,
                                'heading': heading_word(r.get('theta')),
                                'zone': None if close or len(ring_in) > 1 else (ring_in[0] if ring_in else '不在')}})
    return picked


def cmd_web(args) -> int:
    shots = args.shots or max((p for p in (PROJECT / 'evals' / 'results').glob('look_*_capture') if (p / 'frames.json').exists()),
                              default=None)
    if not shots:
        fail('沒有 capture 拍的：先 python3 evals/rmf_sim/look.py capture')
    meta = json.loads((shots / 'frames.json').read_text(encoding='utf-8'))
    topo = json.loads((shots / 'topology.json').read_text(encoding='utf-8'))
    robot = meta['robot']
    picked = choose(meta['frames'], robot, topo)
    if not picked:
        fail(f'{shots} 照規則一張都沒挑到')
    stations = sorted({n['name'] for n in topo['nodes'] if n.get('name')})
    zone_names = sorted({z['name'] for z in topo['zones'] if z.get('type') == 'traffic_zone' and z.get('name')})
    names = stations + zone_names
    mine = {'station': set(stations), 'zone': set(zone_names), 'heading': set(WORDS)}
    out = out_dir('web', args.out)
    qs = [{'id': f'f{p["k"]:03d}_{kind}', 'frame': p['k'], 'kind': kind, 'key': p['keys'][kind],
           'question': QUESTIONS[kind].format(robot=robot)} for p in picked for kind in QUESTIONS if p['keys'][kind] is not None]
    (out / 'questions.json').write_text(json.dumps({'shots': str(shots), 'robot': robot, 'picked': picked, 'questions': qs},
                                                   ensure_ascii=False, indent=1), encoding='utf-8')
    from PIL import Image
    from vision import zoom
    rows = []
    for tag, opts in ROUNDS:
        for q in qs:
            img = Image.open(shots / 'frames' / f'{q["frame"]:03d}.png').convert('RGB')
            for cond, depth in CONDS:
                jdir = out / 'jobs' / f'{q["id"]}_{cond}_{tag}'
                fake = {'answer': q['key'], 'rect': [0, 0, img.width, img.height]} if args.fake else None
                r = dict(look(zoom.Photo(img), q['question'], opts, depth, jdir, fake), id=q['id'], kind=q['kind'], cond=cond, tag=tag)
                r['verdict'] = judge(q['kind'], r['answer'], q['key'], names, mine[q['kind']])
                rows.append(r)
                if not args.fake:
                    print(tag, q['id'], cond, len(r['calls']), r['seconds'], r['verdict'], flush=True)
    return finish(out, rows, web_report(shots, picked, qs, rows, args.fake), web_ok(rows))


def web_ok(rows: list[dict]) -> bool:
    zoomed = [r for r in rows if r['cond'] == 'zoom']
    per = [[r for r in zoomed if r['tag'] == tag] for tag, _ in ROUNDS]
    return (all(sum(r['verdict'] == '對' for r in got) >= RULE_RIGHT * len(got) for got in per if got)
            and max((r['seconds'] for r in zoomed), default=0) <= RULE_SECONDS)


def web_report(shots: Path, picked: list[dict], qs: list[dict], rows: list[dict], fake: bool) -> str:
    lines = [f'# 看圖：網頁的即時地圖（{"假的，不叫模型" if fake else MODEL}，{len(ROUNDS)} 輪）', '',
             f'- 時間：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}；拍的：{shots.name}；挑到 {len(picked)} 張、{len(qs)} 題', '']
    for cond, title in (('zoom', '切塊放大'), ('full', '一次看整張')):
        got = [r for r in rows if r['cond'] == cond]
        per = []
        for tag, _ in ROUNDS:
            g = [r for r in got if r['tag'] == tag]
            per.append(f'{tag} {sum(r["verdict"] == "對" for r in g)}/{len(g)}')
        lines.append(f'- {title}：對 {sum(r["verdict"] == "對" for r in got)}/{len(got)}（' + '、'.join(per) + f'）、看不清楚 '
                     f'{sum(r["verdict"] == "看不清楚" for r in got)}、錯 {sum(r["verdict"] == "錯" for r in got)}；一題最長 '
                     f'{max((r["seconds"] for r in got), default=0):.1f} 秒')
        for kind in QUESTIONS:
            g = [r for r in got if r['kind'] == kind]
            if g:
                lines.append(f'  - {kind}：對 {sum(r["verdict"] == "對" for r in g)}/{len(g)}、看不清楚 {sum(r["verdict"] == "看不清楚" for r in g)}、'
                             f'錯 {sum(r["verdict"] == "錯" for r in g)}')
    lines += ['', f'規則（框架討論紀錄〈v1〉）：切塊放大每一輪答對 ≥ {RULE_RIGHT:.0%}、一題 ≤ {RULE_SECONDS} 秒——{"達到" if web_ok(rows) else "沒達到"}', '',
              '| 題 | 答案 | 給法 | ' + ' | '.join(t for t, _ in ROUNDS) + ' |', '|---|---|---|' + '---|' * len(ROUNDS)]
    for q in qs:
        for cond, _ in CONDS:
            cells = []
            for tag, _ in ROUNDS:
                r = next(r for r in rows if r['id'] == q['id'] and r['cond'] == cond and r['tag'] == tag)
                cells.append(('✓' if r['verdict'] == '對' else '？' if r['verdict'] == '看不清楚' else '✗') + ' '
                             + re.sub(r'[|\n]', ' ', (r['answer'] or '（空的）'))[:40])
            lines.append(f'| {q["id"]} | {q["key"]} | {cond} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines) + '\n'


def finish(out: Path, rows: list[dict], text: str, ok: bool) -> int:
    (out / 'runs.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    (out / 'report.md').write_text(text, encoding='utf-8')
    print(text.split('\n\n|')[0])
    print(f'結果：{out}')
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    site = sub.add_parser('site', help='現在部署用的地圖：框站的紅點、框機器人')
    site.add_argument('--fake', action='store_true', help='不叫模型，照答案回（只驗證評測本身）')
    site.add_argument('--out', type=Path)
    site.set_defaults(func=cmd_site)
    cap = sub.add_parser('capture', help='起模擬跑 S1，拍網頁的即時地圖')
    cap.add_argument('--out', type=Path)
    cap.set_defaults(func=cmd_capture)
    web = sub.add_parser('web', help='照規則挑 capture 拍的幾張，問三種題')
    web.add_argument('--shots', type=Path, help='capture 的結果目錄（預設最新的一次）')
    web.add_argument('--fake', action='store_true', help='不叫模型，照答案回（只驗證評測本身）')
    web.add_argument('--out', type=Path)
    web.set_defaults(func=cmd_web)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
