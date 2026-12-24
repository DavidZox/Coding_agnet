"""維運技能的離線自我測試：不需要 Ollama、不需要 docker。

    python3 evals/ops/selftest.py

- file_ops（建目錄、寫入含引號的內容、附加、取代要剛好一次、複製不覆蓋——目的已經一模一樣算成功、移動、備份、系統目錄不能寫、不提供刪除）；
- 確認關卡：docker_ctl／ROS2_param 的唯讀用法不用問、會改變狀態的要問；
- 維運沙盒的 daemon：停著的容器刪掉重建（不用 docker start，舊的 containerd.pid 會讓 daemon 起不來），跑著的不動、沒有的直接建；
- 評測 worker 的家目錄：HOME 指到檔案沙盒旁邊的空目錄（`cd ~` 不會跑到主機的家目錄、在那裡寫檔案）；
- 回覆的檢查：比對前拿掉程式碼格式的反引號、交握的 topic 沒有發布者也算寫了沒回應；
- 模擬的調度系統（rmf_sim）本身：照真的系統的端點、交握與機器人的行為（sim_test.py，主機上跑 --no-ros，約 1 分鐘）。
每一個情境都在臨時目錄複製一份專案，不碰正式的 logs/。"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
COPY = ["agent_core", "skills_system", "prompts"]


def forget_copy():
    """忘掉已經載入的 agent_core、skills_system：情境開始時改讀複製的那一份；結束時那一份刪掉了，也要忘掉，
    不然後面同一個程序裡的測試（例：sim_test 載入的 site_map 用 agent_core.retrieval.geometry）會到刪掉的資料夾找。"""
    for m in [m for m in sys.modules if m.startswith(("agent_core", "skills_system"))]:
        del sys.modules[m]


def scenario(name, fn, results):
    tmp = tempfile.mkdtemp(prefix="ops_selftest_")
    for it in COPY:
        src = os.path.join(PROJECT, it)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(tmp, it), ignore=shutil.ignore_patterns("__pycache__"))
        elif os.path.exists(src):
            shutil.copy2(src, os.path.join(tmp, it))
    home = os.path.join(tmp, "ops_home")
    os.makedirs(os.path.join(home, "configs"))
    with open(os.path.join(home, "configs", "nav.yaml"), "w", encoding="utf-8") as f:
        f.write("controller:\n  max_vel_x: 0.26\n  min_vel_x: 0.0\n")
    os.environ["AGENT_PERF_LOG"] = "0"
    sys.path.insert(0, tmp)
    forget_copy()
    cwd = os.getcwd()
    os.chdir(tmp)
    try:
        import ollama
        from agent_core.main_session.agent import SkillAgent
        agent = SkillAgent(model="fake")
        agent.current_cwd = home
        fn(agent, ollama, tmp, home)
        results.append((name, True, ""))
        print(f"✅ {name}")
    except Exception as e:
        import traceback
        results.append((name, False, traceback.format_exc()))
        print(f"❌ {name}：{e}")
    finally:
        os.chdir(cwd)
        sys.path.remove(tmp)
        forget_copy()
        shutil.rmtree(tmp, ignore_errors=True)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- 新技能
def t_file_ops(agent, ollama, tmp, home):
    script = os.path.join(agent.script_dir, "skills_system", "scripts", "file_ops_cmd.py")

    def run(raw):
        import shlex
        r = subprocess.run([sys.executable, script] + shlex.split(raw), cwd=home, capture_output=True, text=True,
                           env=dict(os.environ, HARNESS_RAW_ARGS=raw), timeout=60)
        return (r.stdout + r.stderr).strip()

    assert run("mkdir notes/2026").startswith("[PASS] 已建立目錄")
    assert run("mkdir notes/2026").startswith("[PASS] 目錄已經存在")
    out = run('write notes/2026/a.md --text "第一行\\n含 \\"引號\\" 的第二行"')
    assert out.startswith("[PASS] 已建立 notes/2026/a.md（2 行）"), out
    assert read(os.path.join(home, "notes/2026/a.md")) == '第一行\n含 "引號" 的第二行\n'
    assert run('append notes/2026/a.md --text "第三行"').startswith("[PASS] 已附加")
    assert read(os.path.join(home, "notes/2026/a.md")).endswith("第二行\n第三行\n")
    out = run('replace configs/nav.yaml --old "max_vel_x: 0.3" --new "max_vel_x: 0.5"')
    assert out.startswith("[ERROR]") and "出現 0 次" in out and "max_vel_x: 0.26" in out, "找不到原文：列出相關的行"
    out = run('replace configs/nav.yaml --old "max_vel_x: 0.26" --new "max_vel_x: 0.5"')
    assert out.startswith("[PASS] 已修改 configs/nav.yaml 第 2 行附近") and "備份在" in out, out
    bk = out.rsplit("備份在 ", 1)[1].strip()
    assert os.path.exists(bk) and "0.26" in read(bk) and bk.startswith(os.path.join(agent.script_dir, "logs", "file_backups"))
    out = run('replace configs/nav.yaml --old "_vel_x" --new "_v"')
    assert out.startswith("[ERROR]") and "出現 2 次" in out, out
    assert run("copy notes/2026/a.md notes/b.md").startswith("[PASS] 已複製")
    out = run("copy notes/2026/a.md notes/b.md")
    assert out.startswith("[PASS] 沒有再複製：notes/b.md 已經存在，內容跟 notes/2026/a.md 一模一樣"), "重試時已經複製好了：不算失敗"
    assert run('append notes/b.md --text "x"').startswith("[PASS]")
    assert run("copy notes/2026/a.md notes/b.md").startswith("[ERROR] 目的已經存在"), "內容不一樣：不覆蓋"
    assert run("move notes/b.md notes/2026").startswith("[PASS] 已移動")
    assert os.path.exists(os.path.join(home, "notes/2026/b.md")) and not os.path.exists(os.path.join(home, "notes/b.md"))
    assert run('write /etc/agent_test.txt --text "x"').startswith("[ERROR] 不能在系統目錄操作")
    assert run("delete notes/b.md").startswith("[ERROR] 第一個參數要是動作"), "不提供刪除"


def t_guard_new_skills(agent, ollama, tmp, home):
    def info(cmd, args):
        return agent.state_change_info({"action": {"command": cmd, "args": args}})

    for cmd, args in [("scripts/docker_ctl_cmd.py", "status nav2"), ("scripts/docker_ctl_cmd.py", "logs nav2 --tail 20"),
                      ("scripts/docker_ctl_cmd.py", "env nav2 --grep ROS"), ("scripts/ROS2_param_cmd.py", "get /controller max_vel_x"),
                      ("scripts/ROS2_param_cmd.py", "list /controller"),
                      ("scripts/host_runcmd_cmd.py", '"ls -la"')]:
        assert info(cmd, args) is None, f"唯讀的用法不用確認：{cmd} {args}"
    for cmd, args, skill in [("scripts/docker_ctl_cmd.py", "restart nav2", "docker_ctl"), ("scripts/docker_ctl_cmd.py", "stop nav2", "docker_ctl"),
                             ("scripts/ROS2_param_cmd.py", "set /controller max_vel_x 0.5", "ROS2_param"),
                             ("scripts/ROS2_topic_pub_cmd.py", '/cmd_vel geometry_msgs/msg/Twist "{}"', "ROS2_topic_pub"),
                             ("scripts/file_ops_cmd.py", "mkdir x", "file_ops"), ("scripts/host_runcmd_cmd.py", '"touch x"', "host_runcmd")]:
        got = info(cmd, args)
        assert got and got["skill"] == skill, f"會改變狀態要確認：{cmd} {args} → {got}"


# ---------------------------------------------------------------- 寫測試
def t_sandbox_up():
    """sandbox.up() 照容器的狀態決定怎麼起 daemon（假的 docker，不碰主機）。"""
    sys.path.insert(0, os.path.join(HERE, "dataset", "sandbox"))
    import sandbox
    real = (sandbox.host_docker, sandbox.sd, sandbox.urls)
    try:
        for state, expect in (("false", ["rm", "run"]), ("true", []), (None, ["run"])):
            calls = []

            def host(*args, timeout=120, state=state, calls=calls):
                calls.append(args[0])
                ok = args[0] != "inspect" or state is not None
                return subprocess.CompletedProcess(args, 0 if ok else 1, stdout=(state or "") + "\n", stderr="")
            sandbox.host_docker = host
            sandbox.sd = lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=("src" if "inspect" in a else ""), stderr="")
            sandbox.urls = lambda: {}
            real_walk, sandbox.os.walk = sandbox.os.walk, (lambda d: iter(()))
            try:
                sandbox.up()
            finally:
                sandbox.os.walk = real_walk
            got = [c for c in calls if c != "inspect"]
            assert got == expect, (state, calls)
            assert "start" not in calls, "停著的容器不能直接 docker start"
    finally:
        sandbox.host_docker, sandbox.sd, sandbox.urls = real


def t_worker_home():
    """評測 worker 的家目錄（待辦 4f ③）：HOME 指到檔案沙盒旁邊的空目錄——真的跑一次 `cd ~`，停在那裡，不是主機的家目錄，也不在沙盒裡
    （工具在家目錄建的快取不會進沙盒的快照）。"""
    sys.path.insert(0, HERE)
    import run as ops_run
    base = tempfile.mkdtemp(prefix="ops_selftest_home_")
    try:
        fs_root = os.path.join(base, "ops_home")
        os.makedirs(fs_root)
        urls = {"docker_host": "tcp://127.0.0.1:9", "web_console": "http://127.0.0.1:9"}
        env = ops_run.worker_env("m", "/tmp/x", fs_root, urls)
        home = env["HOME"]
        assert home == os.path.join(base, "home") and not home.startswith(fs_root + os.sep), home
        assert os.path.realpath(home) != os.path.realpath(os.path.expanduser("~")), "不能是主機的家目錄"
        os.makedirs(home)
        r = subprocess.run([sys.executable, os.path.join(PROJECT, "skills_system", "scripts", "cd_cmd.py"), "~"], cwd=fs_root, env=env,
                           capture_output=True, text=True, timeout=60)
        assert f"[CWD_CHANGED] {home}" in r.stdout, r.stdout + r.stderr
    finally:
        shutil.rmtree(base, ignore_errors=True)


def t_worker_fs_root():
    """評測 worker 的可用範圍（HARNESS_FS_ROOT，設計筆記 2.143）：本機檔案技能能讀沙盒與它的家目錄，讀不到沙盒外（主機的家目錄、/）——
    以前評測裡的 agent 會列 /、家目錄，翻到之前評測的紀錄。用 worker 真的環境跑 list_dir。"""
    sys.path.insert(0, HERE)
    import run as ops_run
    base = tempfile.mkdtemp(prefix="ops_selftest_fsroot_")
    try:
        fs_root = os.path.join(base, "ops_home")
        os.makedirs(fs_root)
        urls = {"docker_host": "tcp://127.0.0.1:9", "web_console": "http://127.0.0.1:9"}
        env = ops_run.worker_env("m", "/tmp/x", fs_root, urls)
        os.makedirs(env["HOME"])
        ls = os.path.join(PROJECT, "skills_system", "scripts", "ls_cmd.py")

        def first(path):
            r = subprocess.run([sys.executable, ls, path], cwd=fs_root, env=env, capture_output=True, text=True, timeout=60)
            return (r.stdout.strip() or r.stderr.strip()).splitlines()[0]
        for path in (".", "~", ".."):            # .. 是 ops_fs_<編號>：沙盒與家目錄都在它底下
            assert first(path).startswith("[PASS]"), (path, first(path))
        for path in ("/", os.path.expanduser("~"), PROJECT, "../.."):
            got = first(path)
            assert got.startswith("[ERROR]") and "不在可以使用的範圍裡" in got and fs_root in got, (path, got)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def t_reply_checks():
    """回覆的檢查（dataset/checks.py）：比對前拿掉程式碼格式的反引號——「`a1` 到 `a5`」跟「a1 到 a5」一樣；交握的 topic 沒有發布者
    也算寫了沒回應（scenarios.NO_REPLY），「無 publisher」「無法回應」「沒有訊息發布」「收不到」「publisher 0 個」也是；電量的小數後面多寫的 0
    是同一個數（scenarios.pct：「0.20」＝「0.2」）。2026-12-03 第 3 步與之後再量：寫法對的回答被擋下。"""
    sys.path.insert(0, os.path.join(HERE, "dataset"))
    try:
        import checks
        import scenarios
    finally:
        sys.path.pop(0)
    ctx = {"replies": ["節點在 `/a1` 到 `/a5` 的命名空間下，各有 `node_x`。"]}
    assert checks.check(("reply_re_any", r"a1\s*[～~\-–—至到]\s*/?a5"), ctx) and checks.check(("reply_all", "/a1 到 /a5", "node_x"), ctx)
    said = {"replies": ["卡住是因為 /<機器人>/handshake_states 這個 topic 沒有任何 publisher，所以授權逾時。"]}
    assert checks.check(("reply_any", *scenarios.NO_REPLY), said)
    # 照「無＝沒有」補的寫法（第 3 步之後再量：意思對、寫法不同的 3 次，設計筆記 2.140）
    for text in ("交握的 topic 無 publisher，所以授權逾時。", "節點沒有運行，無法回應授權請求。", "交握的 topic 完全沒有訊息發布。"):
        assert checks.check(("reply_any", *scenarios.NO_REPLY), {"replies": [text]}), text
    # 照「沒有收到」與工具自己的寫法（「目前沒有 publisher（publisher 0 個…）」）補的（框架的三個修正之後再量，設計筆記 2.142）
    for text in ("調度系統因收不到回應而授權逾時。", "這段時間沒收到任何訊息。", "那個 topic 的 publisher 0 個。"):
        assert checks.check(("reply_any", *scenarios.NO_REPLY), {"replies": [text]}), text
    assert not checks.check(("reply_any", *scenarios.NO_REPLY), {"replies": ["正在前往目標站。"]})
    # 電量的小數寫法後面多寫的 0 是同一個數（「0.20」＝「0.2」；選領域…之後再量，門檻寫成 0.20 的那一次全對，設計筆記 2.144）；別的數不收
    for v, text in ((20.0, "門檻 0.20"), (64.0, "電量 0.640"), (18.5, "電量 0.1850"), (24.0, "電量 0.24。"), (20.0, "門檻 20%")):
        assert checks.check(("reply_re_any", *scenarios.pct(v)), {"replies": [text]}), (v, text)
    for v, text in ((20.0, "門檻 0.25"), (20.0, "0.205"), (64.0, "0.645"), (20.0, "1.20")):
        assert not checks.check(("reply_re_any", *scenarios.pct(v)), {"replies": [text]}), (v, text)


def main():
    results = []
    for name, fn in [("file_ops：建目錄、含引號的內容、附加、取代要剛好一次、複製不覆蓋、移動、備份、系統目錄、不提供刪除", t_file_ops),
                     ("新技能的確認關卡：唯讀的用法不用問、會改變狀態的要問", t_guard_new_skills)]:
        scenario(name, fn, results)
    sys.path.insert(0, HERE)
    import sim_test
    sim_tests = sorted((fn for n, fn in vars(sim_test).items() if n.startswith("t_") and callable(fn)), key=lambda fn: fn.__code__.co_firstlineno)
    for name, fn in [("維運沙盒的 daemon：停著的容器刪掉重建、跑著的不動、沒有的直接建（不用 docker start）", t_sandbox_up),
                     ("評測 worker 的家目錄：HOME 指到檔案沙盒旁邊的空目錄，`cd ~` 不會跑到主機的家目錄", t_worker_home),
                     ("評測 worker 的可用範圍：本機檔案技能能讀沙盒與它的家目錄，讀不到沙盒外", t_worker_fs_root),
                     ("回覆的檢查：比對前拿掉反引號（程式碼格式）；交握的 topic 沒有發布者、無 publisher、無法回應、收不到、publisher 0 個也算寫了沒回應；"
                      "電量的小數後面多寫的 0 是同一個數", t_reply_checks)] + \
            [(fn.__doc__.strip().splitlines()[0], fn) for fn in sim_tests]:
        try:
            fn()
            results.append((name, True, ""))
            print(f"✅ {name}")
        except Exception as e:
            import traceback
            results.append((name, False, traceback.format_exc()))
            print(f"❌ {name}：{e}")
    failed = [r for r in results if not r[1]]
    for name, _, tb in failed:
        print(f"\n---- {name} ----\n{tb}")
    print(f"\n{len(results) - len(failed)}/{len(results)} 通過")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
