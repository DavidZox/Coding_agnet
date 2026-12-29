"""docker_containers：列出主機上的每一個容器（docker ps -a），執行中的排前面，第一行算好總數與各狀態的數量。沒有「只列執行中的」：那樣停著的
只能寫在第一行，AI 只照表格的列抄、報告就漏了停著的（待辦 #119，2026-12-22）。

狀態以 docker 的 {{.State}} 判斷（running／paused／restarting／exited／created／dead）：暫停的容器 STATUS 也是「Up … (Paused)」，
不能用字頭 Up 當作執行中（暫停中不能執行指令）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _docker_common import format_table, run_docker  # noqa: E402
from _receipt_common import fail, main, result  # noqa: E402

TIMEOUT_SECONDS = 15   # docker ps 通常一秒內完成；超過代表 daemon 無回應
USAGE = (
    "用法: scripts/docker_containers_cmd.py [keyword]\n"
    "  keyword：以子字串過濾容器名稱（不分大小寫），只能給一個。沒有選項：一律全部列出，執行中的排前面。"
)
FORMAT = "{{.Names}}\t{{.Status}}\t{{.Image}}\t{{.ID}}\t{{.State}}"
HEADERS = ("NAME", "STATUS", "IMAGE", "CONTAINER ID")
STATE_LABELS = (("running", "運行中"), ("paused", "暫停"), ("restarting", "不斷重啟"), ("exited", "已停止"),
                ("created", "建立後沒啟動過"), ("dead", "dead"))
ALIVE = ("running", "paused", "restarting")     # 排在前面的


def parse_args(argv):
    """回傳 (keyword, error_message)。「-」開頭的略過、不報錯：AI 常照 docker ps 的習慣加 --running、-a、--filter，反正全部都列。"""
    words = [a for a in argv if not a.startswith("-")]
    if len(words) > 1:
        return None, f"[ERROR] 關鍵字只能有一個，收到: {words[0]!r} 與 {words[1]!r}\n{USAGE}"
    return (words[0] if words else ""), None


def summarize(states):
    """各狀態的數量 → 「運行中 2 個、暫停 1 個、已停止 3 個」（運行中一定列，其他有才列）。"""
    parts = [f"運行中 {states.count('running')} 個"]
    parts += [f"{label} {states.count(st)} 個" for st, label in STATE_LABELS[1:] if st in states]
    return "、".join(parts)


def execute(argv):
    keyword, err = parse_args(argv)
    if err:
        return fail(err, "args")
    ok, out, err = run_docker(["docker", "ps", "-a", "--format", FORMAT], TIMEOUT_SECONDS, what="查詢容器清單 (docker ps)")
    if not ok:
        return fail(err)
    rows = []
    for ln in out.splitlines():
        if not ln.strip():
            continue
        cols = ln.split("\t")
        cols += [""] * (len(HEADERS) + 1 - len(cols))
        if keyword.lower() in cols[0].lower():
            rows.append((cols[len(HEADERS)].strip().lower(), tuple(cols[:len(HEADERS)])))
    rows.sort(key=lambda r: r[0] not in ALIVE)          # 執行中的排前面，同一種照 docker 的順序
    states = [st for st, _ in rows]
    filt = f"，名稱含 '{keyword}'" if keyword else ""
    if not rows:
        result("empty", counts={"containers": 0}, keyword=keyword)
        return f"[PASS] 目前沒有任何容器（含已停止）{filt}{'（不加關鍵字可列出全部）' if keyword else ''}。"
    note = ""
    if "paused" in states:
        note = "\n（暫停的容器不能執行指令；使用者要恢復時才在主機上 docker unpause，會先請使用者確認）"
    result("pass", counts={"containers": len(rows), "running": states.count("running")},
           items=[{"name": r[0], "state": st, "image": r[2]} for st, r in rows], keyword=keyword)
    return f"[PASS] 容器（含已停止）{filt}：共 {len(rows)} 個，{summarize(states)}\n{format_table([r for _, r in rows], HEADERS)}{note}"


if __name__ == "__main__":
    main(execute, "docker_containers")
