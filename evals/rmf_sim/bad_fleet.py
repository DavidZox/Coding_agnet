#!/usr/bin/env python3
"""評測自己的「會出事的模擬車」（推來的事件第 2 段；框架討論紀錄第八十五次）：在模擬調度系統的容器裡跑，沿用調度系統自己的模擬車
（fih_rmf_system 的 docs/hw_spec_analysis/scripts/load/fleet_sim.py 的 FleetSim、Robot，一個字都不改；這裡只在外面包一層），
每一台平常跟它一模一樣，被叫出事才不一樣；只多一件真的機器人端（amr_base_sw 的 TaskAgent，2026-12-21 起）開機就做的：報自己支援的即時動作
（/{車}/robot_capabilities：cancelOrder，TRANSIENT_LOCAL depth 1；fleet_sim 沒報，調度系統會當成不能取消，人取消執行中的工作包時跟真的車不一樣；第八十七次）。主機上的劇本（evals/rmf_sim/incidents.py）把指令一行一個寫進 --commands 那個檔，
這裡每 0.1 秒讀新的那幾行照做；做了什麼、擋了什麼寫進 --log（一行一筆，劇本照它核對出事的時間）。

出事的方式（一台車可以疊好幾種）：
- mute：停發，像斷線：不發 robot_state、收不到指令；手上那一站照樣開完，做完的回報送不出去（丟掉，記 fin_dropped；真的車也只發一次）；unmute 恢復，照那時候的樣子接著發。
- ignore_auth：收到授權不回（不發 handshake）；answer_auth 恢復。
- freeze：接下工作但走不動（照樣回報 running、速度 0）；unfreeze 恢復。
- fail：回報 fail（車壞了，停在原地）；調度系統送取消時照機器人端的約定（AllocatorCommand.msg 的 cancel：action 是 fault 時刪掉那一筆、
  切 recovery，等現場復位）改回報 recovery；reset：現場復位，回報 standby。
- fail_step：之後 times 次到站時不回做完，改回報那一站的第一步失敗（/{車}/step_states 先 RUNNING 再 FAILED，帶錯誤碼與能不能重試）；
  那一站沒有步驟（調度系統沒送 station_steps）時照平常回做完、記下來。

純邏輯（指令怎麼讀、這一刻要不要動、要不要發、收到指令怎麼處理）在 Plan 與 read_new，主機上的自我測試不用 ROS 就測得到；ROS 在 main() 裡才 import。
用法（在容器裡、source 過 ROS 與建置好的 install 之後）：
    python3 bad_fleet.py --fleet-dir <fleet_sim.py 的資料夾> --map <geojson> --robots a:12,b:57 --stats <json> --commands <jsonl> --log <jsonl>
"""
from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from pathlib import Path

DOES = ('mute', 'unmute', 'ignore_auth', 'answer_auth', 'freeze', 'unfreeze', 'fail', 'reset', 'fail_step')
INSTANT_ACTIONS = ('cancelOrder',)  # 跟真的 TaskAgent 報的一樣（_INSTANT_ACTIONS）：收到調度系統的取消會停下、刪掉手上那一筆（fleet_sim 的 cancel 就是這樣做）
STEP_ERROR = 'SIM_STEP_FAILED'     # fail_step 沒給錯誤碼時用的（評測的模擬車自己的，調度系統只轉送、不解析）


def read_new(path: Path, offset: int) -> tuple[list[dict], list[str], int]:
    """指令檔從 offset 往後的完整的行 → (讀得懂的指令, 讀不懂的那幾行, 新的 offset)；還沒寫完的最後一行留到下一次。檔案還沒有時什麼都沒有。"""
    try:
        with open(path, 'rb') as f:
            f.seek(offset)
            data = f.read()
    except FileNotFoundError:
        return [], [], offset
    end = data.rfind(b'\n') + 1
    good, bad = [], []
    for raw in data[:end].decode('utf-8').splitlines():
        if not raw.strip():
            continue
        try:
            cmd = json.loads(raw)
        except ValueError:
            bad.append(raw)
            continue
        (good if isinstance(cmd, dict) else bad).append(cmd if isinstance(cmd, dict) else raw)
    return good, bad, offset + end


class Plan:
    """每一台車現在的出事方式（純邏輯；ROS 的部分照它決定）。"""

    def __init__(self, robots):
        self.state = {rid: {'mute': False, 'ignore_auth': False, 'freeze': False, 'broken': '',
                            'fail_steps': 0, 'error_code': STEP_ERROR, 'retryable': True} for rid in robots}

    def apply(self, cmd: dict) -> str | None:
        """一個指令（{robot, do, …}）→ None 是照做了；不然是為什麼不做。"""
        rid, do = cmd.get('robot'), cmd.get('do')
        if rid not in self.state:
            return f'沒有這台車：{rid}'
        if do not in DOES:
            return f'不認得的指令：{do}'
        st = self.state[rid]
        if do == 'fail_step':
            times = cmd.get('times', 1)
            if not isinstance(times, int) or isinstance(times, bool) or times < 1:
                return 'fail_step 的 times 要是 1 以上的整數'
            st.update(fail_steps=times, error_code=str(cmd.get('error_code') or STEP_ERROR), retryable=bool(cmd.get('retryable', True)))
        elif do in ('fail', 'reset'):
            st['broken'] = 'fail' if do == 'fail' else ''
        elif do in ('mute', 'ignore_auth', 'freeze'):
            st[do] = True
        else:
            st[{'unmute': 'mute', 'answer_auth': 'ignore_auth', 'unfreeze': 'freeze'}[do]] = False
        return None

    def moves(self, rid: str) -> bool:
        """這一刻照平常走嗎（走不動的停在原地；斷線的照走，只是收發不到；壞了的由回報的狀態擋，FleetSim 只在 running 時走）。"""
        return not self.state[rid]['freeze']

    def publishes(self, rid: str) -> bool:
        return not self.state[rid]['mute']

    def command(self, rid: str, command: str) -> str:
        """收到調度系統的一個指令 → 'drop'（收不到：停發）、'ignore'（授權不回：叫它不回的、壞了還沒復位的）、
        'recovery'（回報 fail 時收到取消：刪掉那一筆、改回報 recovery 等現場復位）、'pass'（照平常）。"""
        st = self.state[rid]
        if st['mute']:
            return 'drop'
        if command == 'authorize' and (st['ignore_auth'] or st['broken']):
            return 'ignore'
        if command == 'cancel' and st['broken'] == 'fail':
            st['broken'] = 'recovery'
            return 'recovery'
        return 'pass'

    def reported(self, rid: str) -> str:
        """壞了的車回報的 sequence.state（fail、recovery）；沒壞是空字串（照 FleetSim 的）。"""
        return self.state[rid]['broken']

    def take_step_failure(self, rid: str) -> dict | None:
        """這一次到站要回報失敗嗎：要的話用掉一次、回傳 {error_code, retryable}；不用時 None。"""
        st = self.state[rid]
        if st['fail_steps'] < 1:
            return None
        st['fail_steps'] -= 1
        return {'error_code': st['error_code'], 'retryable': st['retryable']}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--fleet-dir', required=True, help='fleet_sim.py 所在的資料夾（調度系統的原始碼，唯讀）')
    ap.add_argument('--map', required=True)
    ap.add_argument('--robots', required=True, help='rid:起點,rid:起點,...')
    ap.add_argument('--stats', required=True)
    ap.add_argument('--commands', required=True, help='主機的劇本寫指令的檔（一行一個 JSON）')
    ap.add_argument('--log', required=True, help='做了什麼寫在這裡（一行一筆 JSON）')
    ap.add_argument('--node-name', default='cah_bad_fleet')
    args = ap.parse_args()
    sys.path.insert(0, args.fleet_dir)
    import rclpy                                   # noqa: E402  容器裡才有
    import fleet_sim                               # noqa: E402  調度系統自己的模擬車（不改）
    from fih_rmf_msgs.msg import RobotCapabilities, StationSteps, StepState   # noqa: E402
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy   # noqa: E402

    robots = [tuple(x.split(':', 1)) for x in args.robots.split(',') if x]
    plan = Plan([rid for rid, _ in robots])
    log_file = open(args.log, 'a', encoding='utf-8')

    def note(rid: str, what: str, **detail) -> None:
        log_file.write(json.dumps({'at': round(time.time(), 3), 'robot': rid, 'what': what, **detail}, ensure_ascii=False) + '\n')
        log_file.flush()

    class Gate:
        """包住一個 publisher：停發時不送；做完的回報在 fail_step 時換成步驟失敗。"""

        def __init__(self, rid, real, kind):
            self.rid, self.real, self.kind = rid, real, kind

        def publish(self, msg):
            if not plan.publishes(self.rid):
                if self.kind == 'fin':                # 停發時做完的回報就丟了（真的車也只發一次），記下來
                    note(self.rid, 'fin_dropped', task=msg.task_id)
                return
            if self.kind == 'fin':
                failure = plan.take_step_failure(self.rid)
                if failure is not None:
                    steps = node.steps.get(msg.task_id)
                    if steps and steps[0]:
                        sid, attempt = steps[0][0], steps[1]
                        for status, extra in (('RUNNING', {}), ('FAILED', failure)):
                            node.pub_step[self.rid].publish(StepState(task_id=msg.task_id, step_id=sid, attempt=attempt, status=status,
                                                                      error_code=extra.get('error_code', ''), retryable=extra.get('retryable', False)))
                        note(self.rid, 'step_failed', task=msg.task_id, step=sid, attempt=attempt, **failure)
                        return
                    note(self.rid, 'no_steps', task=msg.task_id)
            self.real.publish(msg)

    class BadFleet(fleet_sim.FleetSim):
        def __init__(self):
            super().__init__(args.node_name, fleet_sim.load_site(Path(args.map)), robots)
            self.steps, self.pub_step, self.pub_cap, self.offset = {}, {}, {}, 0
            latched = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)
            for rid, r in self.robots.items():
                self.pub_cap[rid] = self.create_publisher(RobotCapabilities, f'/{rid}/robot_capabilities', latched)   # 開機一則，晚到的也收得到
                self.pub_cap[rid].publish(RobotCapabilities(robot_id=rid, instant_actions=list(INSTANT_ACTIONS)))
                self.pub_state[rid] = Gate(rid, self.pub_state[rid], 'state')
                self.pub_fin[rid] = Gate(rid, self.pub_fin[rid], 'fin')
                self.pub_step[rid] = self.create_publisher(StepState, f'/{rid}/step_states', 10)
                self.create_subscription(StationSteps, f'/{rid}/station_steps', lambda m, x=rid: self.on_steps(x, m), 10)
                r.step = self.gated_step(rid, r.step)

        def gated_step(self, rid, real):
            robot = self.robots[rid]

            def step(now, dt):
                if plan.moves(rid):
                    return real(now, dt)
                robot.v = robot.omega = 0.0          # 停在原地：狀態照舊（freeze 照樣回報 running）
                return False
            return step

        def on_steps(self, rid, msg):
            if plan.publishes(rid):
                self.steps[msg.task_id] = ([s.step_id for s in msg.steps], msg.attempt)

        def on_cmd(self, rid, msg):
            what = plan.command(rid, msg.command)
            if what == 'pass':
                return super().on_cmd(rid, msg)
            r = self.robots[rid]
            if what == 'recovery':
                r.active = None
                r.state, r.mode = 'recovery', 'done'
            note(rid, {'drop': 'dropped', 'ignore': 'ignored_auth', 'recovery': 'recovery'}[what],
                 command=msg.command, task=msg.task_id, action=msg.action, station=msg.station)

        def tick(self):
            cmds, bad, self.offset = read_new(Path(args.commands), self.offset)
            for raw in bad:
                note('', 'unreadable', line=str(raw)[:200])
            for cmd in cmds:
                why = plan.apply(cmd)
                rid = cmd.get('robot', '')
                if why is None and cmd['do'] in ('fail', 'reset'):
                    r = self.robots[rid]
                    r.state, r.mode = plan.reported(rid) or 'standby', 'done'   # 回報的 sequence.state：fail；復位回 standby
                    if cmd['do'] == 'reset':
                        r.active = None                    # 現場復位：手上沒有工作（調度系統沒送取消時也一樣）
                note(rid, cmd.get('do', ''), **({'refused': why} if why else {}), **{k: v for k, v in cmd.items() if k not in ('robot', 'do')})
            super().tick()

    rclpy.init()
    node = BadFleet()
    note('', 'started', robots=[rid for rid, _ in robots])
    stop = {'flag': False}

    def handler(signum, frame):
        stop['flag'] = True
    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)
    try:
        while rclpy.ok() and not stop['flag']:
            rclpy.spin_once(node, timeout_sec=0.05)
    finally:
        Path(args.stats).write_text(json.dumps(node.summary(), ensure_ascii=False), encoding='utf-8')
        note('', 'stopped')
        log_file.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
