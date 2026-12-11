"""旁觀模式的演練（evals/rehearsal/）的離線自我測試：不用模型、幾秒。

- 重播工具從資料夾的 rosout.log 照觸發規則挑出的推的內容，跟評測的（answers 的 trigger.push）逐字相同——從原始紀錄開始的整條路是通的；
- 只有例行警告的資料夾不推；
- 判定只收判法裡的值、要寫理由、同一件換掉舊的；總表照事件的組與設定列，算得出跟自動評分一致的件數；印出來是 markdown 的表格。

    python3 evals/rehearsal/selftest.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replay  # noqa: E402
import review  # noqa: E402

incidents = replay.incidents


def t_pushes_match_eval():
    """重播從 19 件的觸發版本挑出的推的內容，跟評測的逐字相同。"""
    out = tempfile.mkdtemp(prefix="rehearsal_p_")
    try:
        incidents.build(out)
        for name, _, _ in incidents.INCIDENTS:
            with open(os.path.join(out, "answers", f"{name}.json"), encoding="utf-8") as f:
                want = json.load(f)["trigger"]["push"]
            got = replay.pushes(os.path.join(out, "trigger", name), incidents.TZ)
            assert got == [want], (name, got[:1], want)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def t_routine_no_push():
    """只有例行的警告（車隊組成改變、重排、離開車隊的保底速度、忙碌時派不出去）：不推；沒有 rosout.log：不推。"""
    d = tempfile.mkdtemp(prefix="rehearsal_r_")
    try:
        assert replay.pushes(d, incidents.TZ) == []
        with open(os.path.join(d, "rosout.log"), "w", encoding="utf-8") as f:
            f.write("[WARN] [100.000000000] [supervisor.event]: SUP_COMPOSITION_CHANGED requested=[tb1] current=[tb1,tb2]\n"
                    "[INFO] [101.000000000] [adapter.event]: ADP_FALLBACK_START robot=tb1 reason=left pct=50.0\n"
                    "[INFO] [102.000000000] [distribute.event]: DST_ASSIGN_BLOCKED task=a robot=tb1 reason=busy\n")
        assert replay.pushes(d, incidents.TZ) == []
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_review():
    """判定與總表：值要是判法裡的、要寫理由、同一件換掉舊的；總表照組與設定列、算一致的件數。"""
    d = tempfile.mkdtemp(prefix="rehearsal_v_")
    try:
        rows = [{"id": "a", "pushed": True, "set": "main", "playbook": {"titles": ["x"], "settled": True}, "score": {"passed": True},
                 "wall_seconds": 10, "setup": {"model": "m1"}},
                {"id": "b", "pushed": True, "set": "main", "playbook": None, "score": {"passed": False}, "wall_seconds": 30,
                 "setup": {"model": "m1"}},
                {"id": "c", "pushed": True, "set": "holdout", "playbook": None, "score": {"passed": True}, "wall_seconds": 20,
                 "setup": {"model": "m1"}},
                {"id": "d", "pushed": False}]
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        for bad in (dict(cause="大致對", evidence="有", advice="可行", why="x"), dict(cause="對", evidence="有", advice="可行", why=" ")):
            try:
                review.add(d, "a", **bad)
                raise AssertionError(f"應該擋下：{bad}")
            except ValueError:
                pass
        review.add(d, "a", "錯", "沒有", "沒有", "先判錯")
        review.add(d, "a", "對", "有", "可行", "原因與證據都對", "rosout.log:3")      # 同一件換掉
        review.add(d, "b", "部分對", "有", "有風險", "只說到一半")
        review.add(d, "c", "錯", "沒有", "沒有", "答成別的")
        assert len(review.verdicts(d)) == 3 and review.verdicts(d)["a"]["cause"] == "對"
        table = {x["group"]: x for x in review.summary([d])}
        assert set(table) == {"手冊查到原因", "沒對上手冊", "保留組"}, table
        assert table["手冊查到原因"]["對"] == 1 and table["手冊查到原因"]["agree"] == 1
        assert table["沒對上手冊"]["部分對"] == 1 and table["沒對上手冊"]["agree"] == 1      # 部分對算「不是對」，自動評分沒過：一致
        assert table["保留組"]["錯"] == 1 and table["保留組"]["agree"] == 0                  # 判錯、自動評分過：不一致
        assert table["手冊查到原因"]["setup"] == "m1", table["手冊查到原因"]["setup"]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_summary_print():
    """印出來的總表是 markdown 的表格：分隔線跟表頭一樣多欄、每一列也一樣（之前分隔線印成 |---||---|…，表格顯示不出來）。"""
    d = tempfile.mkdtemp(prefix="rehearsal_s_")
    try:
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": "a", "pushed": True, "set": "main", "playbook": None, "score": {"passed": True},
                                "wall_seconds": 10, "setup": {"model": "m1"}}) + "\n")
        review.add(d, "a", "對", "有", "可行", "原因與證據都對")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            review.main(["summary", d])
        head, sep, row = out.getvalue().strip().splitlines()
        cells = head.count("|") - 1
        assert sep == "|" + "---|" * cells, sep
        assert row.count("|") - 1 == cells and row.startswith("| m1 | 沒對上手冊 | 1 | 1 | 1 |"), row
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    tests = [("重播從資料夾的 rosout.log 照觸發規則挑出的推的內容，跟評測的逐字相同（19 件）", t_pushes_match_eval),
             ("只有例行的警告、沒有 rosout.log 的資料夾不推", t_routine_no_push),
             ("值班的人的判定：只收判法裡的值、要寫理由、同一件換掉舊的；總表照組與設定列、算跟自動評分一致的", t_review),
             ("印出來的總表是 markdown 的表格（分隔線、每一列跟表頭一樣多欄）", t_summary_print)]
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
