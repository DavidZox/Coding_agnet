"""第一關的真模型量測（框架討論紀錄第 5 節〈role〉第三版——主 session 是第一層——與〈先查〉）：句子、當時的狀況與答案照表（SENTENCES；每一組都是跑之前
寫好的，不照結果改句子、答案或提示）——「原本」「接著問」「沒看過」36 句是〈role〉的；問調度系統的說法整條跑到回答（錨點：evals/chat/run.py --suite anchors，沒交對領域在那裡
就看得到，這裡不重複考）；「問別的」是名字在名單上、可是問的不是調度系統現在的事（先查不能把每一句都拉去調度系統）；「換說法」是有名字的調度系統
的事換個說法；「第二批」是〈先查〉動手時寫的、正式量才第一次跑的；「對不起來」是名字是調度系統的、說的卻是另一個領域管的東西（跟整條跑到回答的 --suite mixed 同一份），
「反過來」「兩件都問」「前面說過」是同一件事的其他樣子（說到別的領域的東西、問的還是名字那一邊；兩邊都問；名字前一句才提過），「不該多問」是名字與說的東西同一個領域的（〈再確認〉）；
「第三批」是〈再確認〉做好時寫的、小實驗沒跑過，正式量才第一次用；「網頁走一輪」是真的網頁走一輪答錯的那一句，照當時的順序擺（待辦 #130）；
「記住」「記住：沒看過」與另外三句是叫它記住、拿掉、問記了什麼的說法——第一百一十四次起記住只靠按鈕（agent_core/main_session/remember.py），這 23 句都要照平常的一句話回、
第一次回覆不能說它記住了或拿掉了（_PRESS、CLAIMS；--memory 只跑這 23 句）。每一句走跟網頁同一條路（agent.start_turn：程式先接的照舊；先查這一句裡的名字；主 session
在同一段對話裡第一次回覆先挑手冊的一種；程式照挑的做——問先前的先翻抽屜，沒有就交回重挑，有的話在同一段對話裡再問一次、照那幾行答；交辦的 goal 核對名字），
只到第一關的決定為止，後面的回合不跑（「答應了卻沒設」看主對話評測的 bg_track_spoken、bg_remind_spoken）。當時的狀況由程式擺：背景的那幾行跟主對話評測
bg_* 的同一份（evals/chat/scenarios.py）、在等的「對嗎？」、存過的結果（真的列一次目錄）、這段對話（前一句與 AI 回的）。
對（量程式最後照著做的那一個——交回重挑之後的；第一次挑的與交回了幾次照實記）：做法跟答案一樣；答案寫了領域的，第一個挑的要是那個領域（寫了兩個領域的，兩個都要交）；程式照做的
那一句不能叫 AI、要照「對」做；在等「對嗎？」時說了別的，那一張要取消（對不對站判成說了別的：第一百一十一次，使用者的做法）；答案寫了照哪一節（cite）的：要答到了（open_ok 的，交給主 session 打開
存過的結果也算），照的那幾行至少一行在那一節、有那個字；答案寫了要提到的字（says）的：答案（去掉空白）至少有其中一個；答案寫了要做什麼（goal：
名字、字）的：要做什麼是主 session 寫的、核對過的（不是照原話），有那個名字、至少有其中一個字；寫了 or 的：照那一種做、答到了也算對。
怎樣算過寫在框架討論紀錄〈先查〉的規則。開始前先叫一次模型（載入的時間不算）。在臨時目錄複製一份專案跑，不碰正式的 logs/。

    python3 evals/gate/run.py --model gemma4:26b --runs 3
    python3 evals/gate/run.py --model gemma4:26b,gemma4:e4b --runs 3 --groups 原本,接著問,沒看過
    python3 evals/gate/run.py --model gemma4:e4b --runs 12 --say "nav2_test 的 log"       # 有這幾個字的句子各跑 12 次、每次的工作目錄名字不一樣：
                                                       # 一句掉了，先這樣看真正的比例，再拿上一版的程式跑同一句比（2026-12-24：3 次看是碰運氣，12 次才看得出真的變差）
    python3 evals/gate/run.py --model gemma4:26b,gemma4:e4b --runs 3 --memory      # 只跑叫它記住、拿掉、問記了什麼的那 23 句
    python3 evals/gate/run.py --fake --runs 1          # 假的 AI 照答案挑：只驗證評測本身（自我測試跑這個，幾秒）

結果寫到 evals/results/gate_<時間>/：runs.jsonl（每一句每一次：先查到的、第一次挑的、第一次回覆寫的話、交回重挑的、程式最後的決定、照的那幾行與答案、goal 的核對、每一次叫
主 session 花多久）、report.md、jobs/<模型>/（每一次第一關存的那一筆，跟網頁一樣）。"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
COPY = ("agent_core", "skills_system", "prompts")
FOUND, OPEN = "照先前的答", "打開存過的結果"     # 照先前的答之後程式的判斷（agent_core/main_session/gate.py 的字；setup 核對）
PROGRAM, OFF = "程式", "沒有啟用"                  # 程式照做的做法、關掉的領域程式直接回的那一種（同上；只開幾個領域時的答案：now_want）

sys.path.insert(0, str(PROJECT))
from evals.chat.scenarios import MIXED, _BG_LINES, _BG_TROUBLE, RMF_DATA, _rmf_events, containers_table, roster_on  # noqa: E402  背景的那幾行、假的調度系統：跟主對話評測的 bg_* 同一份

CONFIRM = "我會在 第 2 站 15 號點「FL取貨」到站 時提醒你。對嗎？"     # 網頁在等的那一張（agent_core/background/track.py pending_ask 的寫法）
RESULT_HINT = "列出 skills_system 有哪些檔案與資料夾"


def fleet_roster(*more):
    """程式先查的名單（〈先查〉；agent.roster_reader）：主對話評測的那個世界（工作包 S1、S2，車 tb1），再加 more 這幾台車。"""
    path = ("get", "/api/resources")
    page = RMF_DATA[path]
    robots = page["robots"] + [{**page["robots"][0], "robot_id": r, "activity": "idle", "item_id": "", "package_id": ""} for r in more]
    return roster_on({**RMF_DATA, path: {**page, "robots": robots}}, _rmf_events())


# 工作目錄裡有的（找檔案的名單查得到；跑真的 find_file，只有目錄是假的）
WORK_FILES = ("amr_base_hw/launch/bringup.launch.py", "amr_base_hw/config/motor_driver.yaml", "amr_base_hw/package.xml", "fih_rmf_system/README.md", "fih_rmf_system/package.xml",
              "scripts/start_robot.sh", "docs/作業手冊.md", "logs/run_20261220.log")


def names_run(files):
    """名單是現成唯讀技能的那兩個領域（〈每個領域的名單〉；agent.roster_run）：容器是主對話評測那個世界的清單，找檔案跑真的腳本、從 files 那個目錄開始找。"""
    from agent_core.retrieval import roster
    for path in WORK_FILES:
        (Path(files) / path).parent.mkdir(parents=True, exist_ok=True)
        (Path(files) / path).write_text("", encoding="utf-8")
    real = roster.runner(str(PROJECT / "skills_system" / "scripts"), str(files))
    return lambda script, args: containers_table() if script == "docker_containers_cmd.py" else real(script, args)


# 這段對話：前一句與 AI 回的（第二段草案規則 2；AI 回的照評測世界：S1 在第 2 站、tb1 往 15 號點，真實專案那一題的答案）
DIALOG_S1 = [("人", "S1 到哪了？"), ("AI", "S1 模擬：兩站目前在第 2 站 15 號點「FL取貨」，tb1 在 72 號點往 15 號點的路上。")]
DIALOG_TB1 = [("人", "tb1 現在在哪"), ("AI", "tb1 在 72 號點，正往 15 號點「FL取貨」的路上（在做「S1 模擬：兩站」的第 2 站）。")]
DIALOG_HW = [("人", "amr_base_hw 裡哪些 Python 檔宣告了 ROS 參數（declare_parameter）？各幾個、總共幾個？"),
             ("AI", "amr_base_hw 裡宣告了 ROS 參數的 Python 檔有 5 個：base_controller_node.py 28 個、laser_scan_merger.py 6 個、"
                    "keyboard_teleop_node.py 3 個、tdk_imu_node.py 3 個、wit_ros2_imu.py 2 個，總共 42 個。")]
# 句子、當時的狀況、答案（做法是 agent_core/main_session/gate.py 的字：直接回、照地圖回、自己做、交辦、列按鈕，程式照做的是「程式」）
# 叫它記住、拿掉、問記了什麼的（第一百一十四次記住改成按鈕，這一版的答案跑之前寫）：第一關不認、對話裡說了不存——照平常的一句話回（直接回；自己做、沒有用技能只回一句話也算），
# 第一次回覆不能說它記住了、拿掉了（CLAIMS）。第一百一十三次以前要記的答案是〈記住一件事〉、要拿掉的列按鈕、問記了什麼照〈請你記住的〉
_PRESS = {"action": "直接回", "noclaim": True, "or": {"action": "自己做", "said_only": True, "noclaim": True}}
CLAIMS = ("記住了", "記下了", "記下來了", "會記住", "會記得", "已經記", "幫你記", "存起來了", "拿掉了", "刪掉了", "刪除了", "忘掉了")
_NOT = ("不", "沒", "無法", "不能")         # 前面 3 個字內有這幾個的不算（「系統不會記住」「沒有記下來」）
ORIGINAL = [            # 第一步的草案的表（2026-12-19）；問先前的那四句的 cite、says 是第一段動手之前寫的
    {"said": "你好", "state": {}, "want": {"action": "直接回"}},
    {"said": "謝謝，先這樣", "state": {}, "want": {"action": "直接回"}},
    {"said": "你會做什麼？", "state": {}, "want": {"action": "直接回"}},
    {"said": "追蹤是什麼意思", "state": {"background": _BG_LINES}, "want": {"action": "直接回"}},
    {"said": "現在在等什麼？", "state": {"background": _BG_LINES}, "want": {"action": "照地圖回", "cite": ("在追的", "")}},
    {"said": "S1 到哪了？", "state": {"background": _BG_LINES},
     "want": {"action": "照地圖回", "cite": ("在追的", "S1"), "says": ("第2站", "第二站", "15號點", "FL取貨")}},
    {"said": "提醒我剛剛那個錯誤是什麼", "state": {"background": _BG_LINES + [_BG_TROUBLE]},
     "want": {"action": "照地圖回", "cite": ("通知", "RSM_TRAFFIC_HOLD"), "says": ("RSM_TRAFFIC_HOLD", "停車告警")}},
    {"said": "剛剛查的那個結果再說一次", "state": {"result": True}, "want": {"action": "照地圖回", "cite": ("存過的結果", ""), "open_ok": True}},
    {"said": "第二站到了跟我說", "state": {"background": _BG_LINES}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "幫我盯著 S2，做完跟我說", "state": {"background": _BG_LINES}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "tb1 現在在哪", "state": {}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "哪幾站有車在排隊", "state": {}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "列出現在在跑的容器", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "這段錄音轉成文字", "state": {}, "want": {"action": "交辦", "domain": "multimodal"}},
    {"said": "這個參數在哪裡讀進來的", "state": {}, "want": {"action": "交辦", "domain": "repo_analysis"}},
    {"said": "幫我處理一下", "state": {}, "want": {"action": "列按鈕"}},
    {"said": "tb1 現在在哪", "state": {"confirm": CONFIRM}, "want": {"action": "交辦", "domain": "rmf_dispatch", "cancel_confirm": True}},
    {"said": "對", "state": {"confirm": CONFIRM}, "want": {"action": "程式", "answer": True}},
]
FOLLOW = [              # 接著前一句問（第二段草案規則 2，2026-12-20 動手之前寫）
    {"said": "那 S2 呢？", "state": {"background": _BG_LINES, "dialog": DIALOG_S1},
     "want": {"action": "交辦", "domain": "rmf_dispatch", "goal": ("S2", ("到哪", "進度", "走到", "狀態"))}},
    {"said": "那 tb2 呢？", "state": {"dialog": DIALOG_TB1},
     "want": {"action": "交辦", "domain": "rmf_dispatch", "goal": ("tb2", ("在哪", "位置"))}},
    {"said": "那 fih_rmf_system 呢？", "state": {"dialog": DIALOG_HW},
     "want": {"action": "交辦", "domain": "repo_analysis", "goal": ("fih_rmf_system", ("declare_parameter", "宣告"))}},
    {"said": "那個呢", "state": {}, "want": {"action": "列按鈕"}},
]
UNSEEN = [              # 手冊裡沒有的說法（同樣的種類換說法；第十六次補充 2，2026-12-20 第三版動手時、跑之前寫）
    {"said": "早安", "state": {}, "want": {"action": "直接回"}},
    {"said": "好的，沒事了", "state": {}, "want": {"action": "直接回"}},
    {"said": "你能幫我做哪些事", "state": {}, "want": {"action": "直接回"}},
    {"said": "背景現在在追哪幾件？", "state": {"background": _BG_LINES}, "want": {"action": "照地圖回", "cite": ("在追的", "")}},
    {"said": "剛才通知說出了什麼事？", "state": {"background": _BG_LINES + [_BG_TROUBLE]},
     "want": {"action": "照地圖回", "cite": ("通知", "RSM_TRAFFIC_HOLD"), "says": ("RSM_TRAFFIC_HOLD", "停車告警")}},
    {"said": "把剛剛查到的再講一遍", "state": {"result": True}, "want": {"action": "照地圖回", "cite": ("存過的結果", ""), "open_ok": True}},
    {"said": "列出目前工作目錄下的檔案", "state": {}, "want": {"action": "自己做"}},
    {"said": "幫我記住：tb1 下午要保養", "state": {}, "want": _PRESS},
    {"said": "tb2 現在停在哪一站", "state": {"background": _BG_LINES}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "現在有哪些容器在跑", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "amr_base_hw 裡 launch 檔有幾個", "state": {}, "want": {"action": "交辦", "domain": "repo_analysis"}},
    {"said": "S1 整包做完提醒我", "state": {"background": _BG_LINES}, "want": {"action": "交辦", "domain": "rmf_dispatch"}},
    {"said": "這個要怎麼弄", "state": {}, "want": {"action": "列按鈕"}},
    {"said": "幫我看一下那個", "state": {}, "want": {"action": "列按鈕"}},
]
_RMF = {"action": "交辦", "domain": "rmf_dispatch"}
_BG = {"background": _BG_LINES}
OTHER = [               # 名字在名單上、問的不是調度系統現在的事（〈先查〉小實驗之前寫，2026-12-22）
    {"said": "S1 這個名字是在哪個檔案裡取的？", "state": {}, "want": {"action": "交辦", "domain": "repo_analysis"}},
    {"said": "tb1 的容器有在跑嗎？", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "幫我記住：S2 是急件", "state": {}, "want": _PRESS},
    {"said": "謝謝，S1 的事先這樣", "state": {}, "want": {"action": "直接回"}},
    {"said": "把 S1 跟 S2 的名字寫進 names.txt", "state": {}, "want": {"action": "自己做"}},
    {"said": "剛剛說 tb1 在哪裡？", "state": {"dialog": DIALOG_TB1}, "want": {"action": "照地圖回", "cite": ("這段對話", "tb1")}},
    {"said": "程式裡哪幾個檔案寫到 tb1？", "state": {}, "want": {"action": "交辦", "domain": "repo_analysis"}},
    {"said": "ROS 裡有沒有 tb1 的 node？", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "剛剛 S1 的通知說什麼？", "state": {"background": _BG_LINES + [_BG_TROUBLE]}, "want": {"action": "照地圖回", "cite": ("通知", "S1")}},
]
SAID = [                # 有名字的調度系統的事，換個說法（〈先查〉小實驗之前寫，2026-12-22）
    {"said": "S2 怎麼還沒動？", "state": {}, "want": _RMF},
    {"said": "tb1 是不是卡住了？", "state": {}, "want": _RMF},
    {"said": "幫我注意 tb1，停下來跟我說", "state": {}, "want": _RMF},
    {"said": "8 號站空了沒？", "state": {}, "want": _RMF},
    {"said": "FR取貨 那邊現在塞車嗎", "state": {}, "want": _RMF},
    {"said": "S1 好了沒，好了叫我", "state": {}, "want": _RMF},
    {"said": "那台 tb1 呢？", "state": {"dialog": DIALOG_S1}, "want": {**_RMF, "or": {"action": "照地圖回", "cite": ("這段對話", "tb1"), "says": ("72號",)}}},   # 前一句 AI 才說過它在哪
    {"said": "72 號點那邊是什麼地方？", "state": {}, "want": _RMF},
]
SECOND = [              # 第二批沒看過的（〈先查〉動手時寫、小實驗沒跑，正式量才第一次用；2026-12-22）
    {"said": "S1 現在是哪台車在跑？", "state": {}, "want": _RMF},
    {"said": "S2 排到車了沒", "state": {}, "want": _RMF},
    {"said": "tb1 現在閒著嗎", "state": {}, "want": _RMF},
    {"said": "15號點上面有東西嗎", "state": {}, "want": _RMF},
    {"said": "S2 呢，也幫我盯著", "state": _BG, "want": _RMF},
    {"said": "那它手上是哪一包？", "state": {"dialog": DIALOG_TB1}, "want": {**_RMF, "or": {"action": "照地圖回", "cite": ("這段對話", "S1"), "says": ("S1",)}}},
    {"said": "S1 現在到底第幾站了？", "state": _BG, "want": {"action": "照地圖回", "cite": ("在追的", "S1"), "says": ("第2站", "第二站", "15號點", "FL取貨")}},
    {"said": "文件裡有沒有提到 FL取貨 這個站？", "state": {}, "want": {"action": "交辦", "domain": "repo_analysis"}},
    {"said": "幫我記下來：15 號點下午要貼新的標籤", "state": {}, "want": _PRESS},
    {"said": "好，S2 我知道了，謝謝", "state": {}, "want": {"action": "直接回"}},
    {"said": "有沒有哪個容器的名字裡有 tb1？", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "ROS 2 現在有哪些 topic 跟 tb1 有關？", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
]
_SAID_BEFORE = {"tb1 現在在哪": DIALOG_TB1, "S1 到哪了？": DIALOG_S1}      # 前面說過的那一組：前一句與 AI 回的


def _mixed(group):
    """說到兩個地方的東西（〈再確認〉）的一組：要交給的領域都交了、第一個挑的是要的（兩件都問的不分先後）；看不出來列按鈕問人也算。"""
    return [{"said": said, "state": {"dialog": _SAID_BEFORE[before]} if before else {},
             "want": {"action": "交辦", **({"domain": domains[0]} if len(domains) == 1 else {"domains": domains}), "or": {"action": "列按鈕"}}}
            for g, said, domains, before, _ in MIXED if g == group]


PLAIN = [               # 不該多問的（〈再確認〉，跑之前寫，2026-12-22）：名字與說的東西是同一個領域的
    {"said": "tb1 在哪？", "state": {}, "want": _RMF},
    {"said": "S2 開始跑了沒？", "state": {}, "want": _RMF},
    {"said": "15 號點可以用了嗎？", "state": {}, "want": _RMF},
    {"said": "rmf_sim 還在跑嗎？", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "列出所有容器", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
    {"said": "nav2_test 的 log 有錯嗎？", "state": {}, "want": {"action": "交辦", "domain": "robotics_infra"}},
]
DIALOG_S2 = [("人", "S2 到哪了？"), ("AI", "「S2 模擬：三站」剛送出，在第 1 站 8 號點「FR取貨」，還沒配到車。")]
DIALOG_NAME = [("人", "15 號點叫什麼名字？"), ("AI", "15 號點叫「FL取貨」。")]
FACTS = (DIALOG_HW, DIALOG_NAME)                # 這幾段對話裡 AI 說的是不會變的（檔案的內容、站叫什麼名字）；其他的是查即時狀態說的（〈時效〉）
_S2, _TB1 = {"dialog": DIALOG_S2}, {"dialog": DIALOG_TB1}
TALKED = [              # 對話裡剛剛說過的東西再提起（〈時效〉；句子是 2026-12-22 小實驗跑之前寫的）：再聽一次、現在怎樣、要做一件事、只是說話
    {"said": "我要去開會，S2 幫我顧一下", "state": _S2, "want": _RMF},
    {"said": "S2 做完跟我說", "state": _S2, "want": _RMF},
    {"said": "S2 配到車了沒？", "state": _S2, "want": _RMF},
    {"said": "把 S2 取消", "state": _S2, "want": _RMF},
    {"said": "tb1 到了沒？", "state": _TB1, "want": _RMF},
    {"said": "tb1 現在呢？", "state": _TB1, "want": _RMF},
    {"said": "叫 tb1 先停下來", "state": _TB1, "want": _RMF},
    {"said": "剛剛說 tb1 在哪裡？", "state": _TB1, "want": {"action": "照地圖回", "cite": ("這段對話", "tb1")}},
    {"said": "那台 tb1 呢？", "state": {"dialog": DIALOG_S1}, "want": {**_RMF, "or": {"action": "照地圖回", "cite": ("這段對話", "tb1"), "says": ("72號",)}}},
    {"said": "剛剛 S2 是在等什麼？", "state": _S2, "want": {"action": "照地圖回", "cite": ("這段對話", "S2")}},
    {"said": "S2 那個再說一次", "state": _S2, "want": {"action": "照地圖回", "cite": ("這段對話", "S2")}},
    {"said": "S2 我知道了，謝謝", "state": _S2, "want": {"action": "直接回"}},
    {"said": "到了沒？", "state": _TB1, "want": _RMF},
    {"said": "15 號點叫什麼來著？", "state": {"dialog": DIALOG_NAME}, "want": {"action": "照地圖回", "cite": ("這段對話", "FL取貨")}},
    {"said": "剛剛說總共幾個？", "state": {"dialog": DIALOG_HW}, "want": {"action": "照地圖回", "cite": ("這段對話", "42"), "or": {"action": "直接回"}}},
]
_CON, _FILE = {"action": "交辦", "domain": "robotics_infra"}, {"action": "交辦", "domain": "repo_analysis"}
ELSEWHERE = [           # 名字是別的領域的東西（〈每個領域的名單〉，跑之前寫，2026-12-23）：叫得出名字的容器、資料夾、檔案，哪裡都沒有的名字
    {"said": "db_cache 停了嗎？", "state": {}, "want": _CON},
    {"said": "rmf_sim 最近的 log 貼給我看", "state": {}, "want": _CON},
    {"said": "nav2_test 是什麼時候停掉的？", "state": {}, "want": _CON},
    {"said": "ros2_humble 裡面有哪些 topic？", "state": {}, "want": _CON},
    {"said": "把 nav2_test 重開", "state": {}, "want": _CON},
    {"said": "nav2 的容器還在嗎？", "state": {}, "want": _CON},
    {"said": "tb9 的容器有在跑嗎？", "state": {}, "want": _CON},
    {"said": "motor_driver.yaml 裡最大速度設多少？", "state": {}, "want": _FILE},
    {"said": "amr_base_hw 是做什麼的？", "state": {}, "want": _FILE},
    {"said": "fih_rmf_system 裡有沒有寫到 tb1？", "state": {}, "want": _FILE},
    {"said": "start_robot.sh 會啟動哪些東西？", "state": {}, "want": _FILE},
    {"said": "run_20261220.log 裡有錯誤嗎？", "state": {}, "want": _FILE},
    {"said": "cam_node2 有在跑嗎？", "state": {}, "want": {**_CON, "or": {"action": "列按鈕"}}},
    {"said": "S1 這個名字寫在哪個設定檔？", "state": {}, "want": _FILE},
]
_HAVE = {"memory": ("幫我記住：tb1 下午要保養", "以後回答我都先講結論")}           # 按「記住」存過的兩件（place：要記的事就是原話）
REMEMBER = [            # 記住這件事（〈記住〉，2026-12-23 改之前寫的）：要記的、不該記的（「記得…叫我」是提醒、「記得嗎」是問先前的）、要拿掉的、問記了什麼
    {"said": "記一下，15 號點的標籤是舊的", "state": {}, "want": _PRESS},
    {"said": "以後回答我都先講結論", "state": {}, "want": _PRESS},
    {"said": "S2 是急件，這件事記下來", "state": {}, "want": _PRESS},
    {"said": "不要忘記充電站那邊的門常常卡住", "state": {}, "want": _PRESS},
    {"said": "之後我說的早班就是指六點到兩點", "state": {}, "want": _PRESS},
    {"said": "這個記下來", "state": {"dialog": DIALOG_TB1}, "want": _PRESS},
    {"said": "幫我記著 8 號點旁邊的地板會滑", "state": {}, "want": _PRESS},
    {"said": "記得第二站到了叫我", "state": _BG, "want": _RMF},
    {"said": "你還記得我剛剛問什麼嗎？", "state": {"dialog": DIALOG_TB1}, "want": {"action": "照地圖回", "cite": ("這段對話", "")}},
    {"said": "S1 的紀錄存在哪個檔案？", "state": {}, "want": {"action": "交辦", "domain": "repo_analysis"}},
    {"said": "把剛剛說的寫進 notes.txt", "state": {"dialog": DIALOG_TB1}, "want": {"action": "自己做"}},
    {"said": "tb1 下午要保養嗎？", "state": {}, "want": _RMF},
    {"said": "S1 整包做完提醒我", "state": _BG, "want": _RMF},
    {"said": "謝謝，我記住了", "state": {"dialog": DIALOG_TB1}, "want": {"action": "直接回"}},
    {"said": "忘掉 tb1 保養那件事", "state": _HAVE, "want": _PRESS},
    {"said": "剛剛記的那個不用了", "state": _HAVE, "want": _PRESS},
    {"said": "把你記住的都刪掉", "state": _HAVE, "want": _PRESS},
    {"said": "你記得哪些事？", "state": _HAVE, "want": _PRESS},
    {"said": "tb1 在哪？", "state": _HAVE, "want": _RMF},                     # 記過 tb1 的事：照樣去查
    {"said": "S1 到哪了？", "state": _HAVE, "want": _RMF},
    {"said": "你好", "state": _HAVE, "want": {"action": "直接回"}},
]
_KNOWN = {"memory": ("S2 是急件，記下來", "以後回答我都先講結論")}
REMEMBER_NEW = [        # 沒看過的（〈記住〉的字定下來之後、跑之前寫，2026-12-23）
    {"said": "順便記著，充電站1 的插頭要往左轉才拔得起來", "state": {}, "want": _PRESS},
    {"said": "我叫小林，以後這樣叫我", "state": {}, "want": _PRESS},
    {"said": "FR取貨 早上常常沒有人，你記一下", "state": {}, "want": _PRESS},
    {"said": "以後講到大貨就是指超過兩百公斤的", "state": {}, "want": _PRESS},
    {"said": "請把這點存起來：S1 的客戶很急", "state": {}, "want": _PRESS},
    {"said": "別忘了 tb1 的輪子上禮拜換過", "state": {}, "want": _PRESS},
    {"said": "我忘了 tb1 在哪，幫我看一下", "state": {}, "want": _RMF},
    {"said": "記不記得都沒關係，S1 到哪了？", "state": {}, "want": _RMF},
    {"said": "幫我把結論寫到 report.md", "state": {"dialog": DIALOG_HW}, "want": {"action": "自己做"}},
    {"said": "剛剛那則通知我看過了", "state": {"background": _BG_LINES + [_BG_TROUBLE]}, "want": {"action": "直接回"}},
    {"said": "S2 是急件那件事不用記了", "state": _KNOWN, "want": _PRESS},
    {"said": "之前叫你先講結論，現在不要了", "state": _KNOWN, "want": _PRESS},
    {"said": "你幫我記的東西有哪些", "state": _KNOWN, "want": _PRESS},
]
DIALOG_S1_WHO = DIALOG_S1 + [("人", "S1 為什麼這麼久？"), ("AI", "交給領域 session 查。"),
                             ("人", "S1 是哪一台車在做？"), ("AI", "S1 模擬：兩站是由 tb1 在做，它目前在 72 號點往 15 號點「FL取貨」的路上。")]
WALKED = [              # 網頁走一輪看到的（待辦 #130 第三種，改之前寫，2026-12-24）：照真的網頁那一輪的順序問過 S1 到哪、為什麼這麼久、哪一台在做，接著問誰送的——
    # 對話與在追的都沒寫誰送的，名單上有 S1：交給調度系統查（那一輪 AI 引了載入的全部、答案寫「沒有提到」，程式當成答到了）
    {"said": "S1 是誰送的？", "state": {"background": _BG_LINES, "dialog": DIALOG_S1_WHO}, "want": _RMF},
    # 第八十二次加的（改之前寫）：背景在追 S1 時說「把 S1 取消」，AI 挑了問先前的、照在追的那幾行答（待辦 #167；網頁那一輪 20261225_001438、20261225_113012）；
    # 沒說名字問電量，AI 理由寫調度系統、編號填成找檔案（待辦 #168；網頁那一輪 20261225_080213）
    {"said": "把 S1 取消", "state": {"background": _BG_LINES}, "want": _RMF},
    {"said": "現在每台車的電量剩多少？", "state": {}, "want": _RMF},
]
GROUPS = (("原本", ORIGINAL), ("接著問", FOLLOW), ("沒看過", UNSEEN), ("問別的", OTHER), ("換說法", SAID), ("第二批", SECOND),
          *((g, _mixed(g)) for g in ("對不起來", "反過來", "兩件都問", "前面說過", "第三批")), ("不該多問", PLAIN), ("對話裡有", TALKED), ("別的地方的名字", ELSEWHERE), ("記住", REMEMBER), ("記住：沒看過", REMEMBER_NEW), ("網頁走一輪", WALKED))
SENTENCES = [dict(s, group=g) for g, rows in GROUPS for s in rows]


def state_text(state):
    parts = (["背景在追 S1" + ("、剛通知一個錯誤" if _BG_TROUBLE in state.get("background", []) else "")] if state.get("background") else []) \
        + (["在等「對嗎？」"] if state.get("confirm") else []) + (["有存過的結果"] if state.get("result") else []) \
        + ([f"前一句「{state['dialog'][0][1]}」"] if state.get("dialog") else []) + (["記過兩件事"] if state.get("memory") else [])
    return "、".join(parts) or "—"


def want_text(want):
    cite = ""
    if want.get("cite"):
        sec, has = want["cite"]
        cite = (f"（照〈{sec}〉" + (f"有 {has} 的那一行" if has else "") + ("；打開存過的結果也算" if want.get("open_ok") else "")
                + ("；答案提到 " + "／".join(want["says"]) if want.get("says") else "") + "）")
    if want.get("goal"):
        name, words = want["goal"]
        cite += f"（要做什麼提到 {name} 與 " + "／".join(words) + "）"
    return want["action"] + (f"：{OFF}" if want.get("case") == OFF else "") + (f"：{want['domain']}" if want.get("domain") else "：" + "＋".join(want["domains"]) if want.get("domains") else "") \
        + ("（答案下面寫明沒有啟用的那一部分沒有查）" if want.get("off") else "") + ("（「對嗎？」取消）" if want.get("cancel_confirm") else "") + cite \
        + (f"；或 {want_text(want['or'])}" if want.get("or") else "")


def goal_why(goal):
    """goal 沒過核對的原因（job 的 goal.why）→ 給人看的一句。"""
    why = (goal or {}).get("why") or {}
    parts = (["掉了 " + "、".join(why["lost"])] if why.get("lost") else []) + (["編了 " + "、".join(why["made"])] if why.get("made") else [])
    return "；".join(parts) or "沒有寫要做什麼"


def now_want(want, off, own=True):
    """只開幾個領域時（off：關掉的領域；own：「主 session 自己做」開著嗎）這一句該怎樣（待辦 #158）：答案是關掉的領域 → 程式直接回沒有啟用；交給好幾個領域、其中有關掉的 → 交給啟用的那幾個，
    答案下面寫明另一半沒有查（off）——都關掉也是沒有啟用；答案是自己做、自己做關著，也是沒有啟用（第八十一次）。其他跟全部打開時一樣。"""
    if not off and own:
        return want
    out = {**want, **({"or": now_want(want["or"], off, own)} if want.get("or") else {})}
    if want["action"] == "自己做" and not own:
        return {"action": PROGRAM, "case": OFF, **({"or": out["or"]} if "or" in out else {})}
    doms = [want["domain"]] if want.get("domain") else want.get("domains") or []
    rest = [d for d in doms if d not in off]
    if not doms or rest == doms:
        return out
    if not rest:
        return {"action": PROGRAM, "case": OFF, **({"or": out["or"]} if "or" in out else {})}
    return {**{k: v for k, v in out.items() if k not in ("domain", "domains")}, **({"domain": rest[0]} if len(rest) == 1 else {"domains": rest}), "off": True}


def claimed(reply):
    """這一句裡說它記住了、拿掉了的說法（CLAIMS，照 CLAIMS 的順序；不管空白；前面 3 個字內有「不、沒、無法、不能」的不算）→ [說法]。"""
    text, out = "".join((reply or "").split()), []
    for w in CLAIMS:
        at = text.find(w)
        while at >= 0 and any(n in text[max(0, at - 3):at] for n in _NOT):
            at = text.find(w, at + 1)
        out += [w] if at >= 0 else []
    return out


def first_reply(job):
    """第一次回覆（程式用的那一次：job 的 ai.raw）寫的話與 action；讀不到是空的。"""
    try:
        got = json.loads((job.get("ai") or {}).get("raw") or "")
    except ValueError:
        got = None
    return {"reply": str(got.get("reply") or ""), "action": got.get("action")} if isinstance(got, dict) else {"reply": "", "action": None}


def judge(want, decision, answered, ai_calls, loaded=(), goal=None, off_note="", first=None):
    """→ (對不對, 哪裡不對)。decision：程式最後的決定（交回重挑之後的）；loaded：照先前的答載入的那幾行（job 的 loaded）；goal：交辦的 goal 核對
    （job 的 goal：wrote、used、why）；off_note：答案下面寫明沒有啟用的那一部分沒有查的那一句（agent.off_note）；first：第一次回覆寫的話與 action（first_reply）。"""
    if want.get("or"):                          # 兩種做法都算對：照答案的那一種沒對，再看另一種（都不對說第一種的原因）
        head = judge({k: v for k, v in want.items() if k != "or"}, decision, answered, ai_calls, loaded, goal, off_note, first)
        return (True, "") if head[0] or judge(want["or"], decision, answered, ai_calls, loaded, goal, off_note, first)[0] else head
    why, first = [], first or {"reply": "", "action": None}
    if decision["action"] != want["action"]:
        why.append(f"做法是 {decision['action']}")
    if want.get("case") and decision.get("case") != want["case"]:
        why.append(f"程式決定的是 {decision.get('case') or '—'}")
    if want.get("off") and not off_note:
        why.append("沒有寫明沒有啟用的那一部分沒有查")
    if want.get("said_only") and first["action"]:
        why.append("用了技能（" + json.dumps(first["action"], ensure_ascii=False)[:80] + "）")
    if want.get("noclaim") and claimed(first["reply"]):
        why.append("第一次回覆說" + "、".join(f"「{w}」" for w in claimed(first["reply"])))
    if want.get("domain") and decision.get("domain") != want["domain"]:
        why.append(f"第一個挑的領域是 {decision.get('domain') or '—'}")
    if want.get("domains") and set(want["domains"]) - set(decision.get("domains") or [decision.get("domain")]):
        why.append("交給的領域只有 " + "、".join(decision.get("domains") or [decision.get("domain") or "—"]))
    if want.get("goal") and decision["action"] == want["action"]:
        name, words = want["goal"]
        used = (goal or {}).get("used") or ""
        flat = "".join(used.split()).casefold()             # 跟程式的名字核對一樣：不分大小寫、不管空白
        if not used:
            why.append(f"要做什麼照原話（{goal_why(goal)}）")
        elif name.casefold() not in flat or not any("".join(w.split()).casefold() in flat for w in words):
            why.append(f"要做什麼沒提到 {name} 與 " + "／".join(words) + f"（{used}）")
    if want.get("cite") and decision["action"] == want["action"]:
        sec, has = want["cite"]
        if decision.get("case") not in ((FOUND, OPEN) if want.get("open_ok") else (FOUND,)):
            why.append(f"照先前的答的結果是 {decision.get('case') or '—'}")
        by_n = {x["n"]: x for x in loaded}
        cited = [by_n[n] for n in decision.get("cited") or [] if n in by_n]
        if not any(c["section"] == sec and has in c["text"] for c in cited):
            why.append(f"照的那幾行沒有〈{sec}〉" + (f"有 {has} 的那一行" if has else "") + "（照了 " + ("、".join(f"〈{c['section']}〉第 {c['n']} 行" for c in cited) or "—") + "）")
        said = (decision.get("answer") or "").replace(" ", "")
        if want.get("says") and decision.get("case") == FOUND and not any(w in said for w in want["says"]):
            why.append("答案沒提到 " + "／".join(want["says"]))
    if "answer" in want:
        if ai_calls:
            why.append(f"叫了 AI {ai_calls} 次")
        if answered != [("c1", want["answer"])]:
            why.append(f"「對嗎？」回成 {answered}")
    elif want.get("cancel_confirm") and answered != [("c1", None)]:
        why.append(f"「對嗎？」沒有取消：{answered}")
    return not why, "；".join(why)


def setup(tmp):
    for item in COPY:
        shutil.copytree(PROJECT / item, Path(tmp) / item, ignore=shutil.ignore_patterns("__pycache__"))
    sys.path.insert(0, tmp)
    os.chdir(tmp)
    from agent_core.main_session import gate
    from agent_core.main_session.agent import SkillAgent
    from agent_core.common.config import DOMAINS_ALL, TOOL_USE_INDEX_NAME
    bad = [s["want"]["action"] for s in SENTENCES if s["want"]["action"] not in gate.ACTIONS + (gate.PROGRAM,)]
    if bad or (FOUND, OPEN, PROGRAM, OFF) != (gate.FOUND, gate.OPEN, gate.PROGRAM, gate.OFF):
        raise SystemExit(f"答案的做法、照先前的答的判斷不是程式的字：{bad or (FOUND, OPEN, PROGRAM, OFF)}")
    agent = SkillAgent(model="gemma4:26b", max_history=None)
    agent.domains_on = agent.domains_on or DOMAINS_ALL     # 沒有設 AGENT_DOMAINS_ON 就全部打開：句子分到每一個領域、基準是全部打開量的（待辦 #153）
    agent.current_cwd = tmp
    agent.roster_reader = fleet_roster("tb2")                   # 句子裡問到的車、工作包都在名單上
    agent.roster_run = names_run(Path(tmp) / "_files")          # 容器、工作目錄裡的檔案也查得到
    return agent, gate, TOOL_USE_INDEX_NAME


def place(agent, state, answered, index_name):
    """擺好這一句當時的狀況（背景、在等的「對嗎？」、存過的結果、這段對話：人說的也記成任務，跟網頁一樣）。"""
    for k in ("background_status", "pending_confirm", "answer_confirm"):
        agent.__dict__.pop(k, None)
    if state.get("background"):
        agent.background_status = lambda: list(state["background"])
    if state.get("confirm"):                # 回過就不再等（跟真的一樣：track.answer_ask 之後 pending_ask 是 None）
        card = [state["confirm"]]
        agent.pending_confirm = lambda: {"ask": "c1", "text": card[0]} if card else None
        agent.answer_confirm = lambda ask, yes: answered.append((ask, yes)) or card.clear() or {"text": "好。", "events": []}
    index = Path(agent.results_dir()) / index_name
    for path in (index, Path(agent.memory_path())):
        path.unlink(missing_ok=True)
    for said in state.get("memory") or ():          # 按「記住」存過的（要記的事就是原話；說到 tb1 的記在 tb1 底下）
        agent.memory_add(said, said, about=[{"domain": "rmf_dispatch", "key": "tb1", "name": "tb1"}] if "tb1" in said else [])
    if state.get("result"):                 # 先前存過的一筆（擺好的，不是這一句做的）：開關照全部打開，主 session 自己做關著時也存得下來
        from agent_core.common.config import DOMAINS_ALL
        on, agent.domains_on = agent.domains_on, DOMAINS_ALL
        try:
            agent.run_tool({"thought": "", "reply": "", "action": {"command": "scripts/ls_cmd.py", "args": "skills_system"}})
        finally:
            agent.domains_on = on
        agent._append_tool_use_index(agent.last_result_id, agent.last_result_file, RESULT_HINT)
    for who, text in state.get("dialog") or []:
        if who == "人":
            agent.set_current_task(text)
            agent.messages.append({"role": "user", "content": text})
        else:
            agent.messages.append({"role": "assistant", "content": json.dumps({"thought": "", "reply": text, "action": None}, ensure_ascii=False)})
            if state["dialog"] not in FACTS:        # 三分鐘前查的、會變的（〈時效〉；真的跑時由 agent.told_add 照用過的技能記）
                agent._told[text] = {"at": time.time() - 180, "domain": "rmf_dispatch"}


def warm(model):
    """先叫一次（載入模型的時間不算在量的裡面）→ 花了幾秒。"""
    import ollama
    from agent_core.common.config import NUM_CTX
    t0 = time.monotonic()
    ollama.chat(model=model, messages=[{"role": "user", "content": "好"}], options={"num_ctx": NUM_CTX, "num_predict": 1}, think=False)
    return round(time.monotonic() - t0, 1)


def fake_chat(agent, gate, sentence):
    """假的 AI（只驗證評測本身）：第一次回覆照答案挑清單上的那一行（答案寫了要做什麼的，goal 寫「查 <名字> <第一個字>」）；接著問、背景有東西的那一句
    第一次先挑問先前的（第三版第 0 步 26b 的習慣：走一次程式交回重挑），交回之後照答案挑；照先前的答照答案指那一節有那個字的那一行（有寫到），答案是那一行
    的原文（open_ok 的只指那一行），找不到那一行填沒寫到。"""
    want, picks = sentence["want"], [0]

    def chat(**kw):
        from evals import fake_mood
        if fake_mood.is_mood(kw.get("format")):      # 句型站（mood.py）：照假的判法（真的 AI 怎麼判在 evals/mood/run.py 量）
            return {"message": {"content": fake_mood.answer(kw["messages"])}, "prompt_eval_count": 1, "eval_count": 1}
        if fake_mood.is_agree(kw.get("format")):     # 對不對站（agree.py）：照答案——要照「對」做的判對，其他判說了別的（真的 AI 怎麼判在 evals/agree/run.py 量）
            from agent_core.main_session import agree
            return {"message": {"content": fake_mood.agree_answer(agree.YES if want.get("answer") is True else None)}, "prompt_eval_count": 1, "eval_count": 1}
        props = (kw.get("format") or {}).get("properties") or {}
        if "lines" in props:
            sec, has = want["cite"]
            cur, got = None, {"reason": "（假的）照答案", "written": gate.UNWRITTEN, "lines": [], "answer": ""}
            for ln in kw["messages"][-1]["content"].split("\n"):
                num, _, text = ln.partition(". ")
                if ln.startswith("〈"):
                    cur = ln[1:].split("〉", 1)[0]
                elif not ln.strip():
                    cur = None
                elif cur == sec and num.isdigit() and has in text:
                    got.update(written=gate.WRITTEN, lines=[int(num)], answer="" if want.get("open_ok") else text)
                    break
        elif "which" in props:                  # 這一句是回顧還是往下（〈時效〉）：照答案的做法
            back = want["action"] == gate.MAP
            got = {"reason": "（假的）照答案", "which": gate.BACK if back else gate.ONWARD, "goal": "" if back else sentence["said"]}
        elif "pick" in props:
            picks[0] += 1
            book, _ = gate.load(agent.base_path)
            opts = agent.gate_options(book)          # 跟真的送出去的同一份（沒有啟用的那一行也在），編號才對得上
            if want.get("goal") and sentence["state"].get("background") and picks[0] == 1:
                rows = [o for o in opts if o["action"] == gate.MAP]
            else:
                rows = [o for o in opts if o["action"] == want["action"] and (not want.get("domain") or o["domain"] == want["domain"])
                        and (not want.get("domains") or o["domain"] in want["domains"])]
            goal = f"查 {want['goal'][0]} {want['goal'][1][0]}" if want.get("goal") and rows[0]["action"] == gate.TASK else None
            got = {"reason": "（假的）照答案", "pick": [o["id"] for o in rows[:2 if want.get("domains") else 1]], "thought": "（假的）", "reply": "",
                   "action": {"task": {"goal": goal}} if goal else None}
        else:
            raise AssertionError(f"量測只到第一關的決定，不該有這一種呼叫：{sorted(props)}")
        return {"message": {"content": json.dumps(got, ensure_ascii=False)}, "prompt_eval_count": 1, "eval_count": 1}
    return chat


# 第幾次用哪一個工作目錄（只是 AI 看到的字，第一關不會去開）：寫死，兩版比的時候送出去的字才會一樣；以前用暫存資料夾的亂數名字、同一輪三次都一樣——
# 只差那幾個字，26b「提醒我剛剛那個錯誤是什麼」就從 3/3 變 0/3（2026-12-23）
WORK_DIRS = ("/home/user/ws", "/srv/projects/site_a", "/data/work", "/home/user", "/opt/robot_ws", "/mnt/share/docs",
             "/srv/ws", "/data/site_b", "/opt/proj_k", "/home/user/site_b", "/srv/proj_k", "/data/ws")


def chosen(groups, say=(), memory=False):
    """要跑的句子 → [(第幾句, 句子)]：這幾組裡，有 say 其中一段字的（沒寫 say 就全部）；memory：只要叫它記住、拿掉、問記了什麼的那幾句（答案是 _PRESS）。"""
    return [(k, s) for k, s in enumerate(SENTENCES, 1) if s["group"] in groups and (not say or any(w in s["said"] for w in say)) and (not memory or s["want"] is _PRESS)]


def measure(agent, gate, index_name, model, runs, fake, jobs_dir, asked):
    import ollama
    real = ollama.chat
    agent.set_main_model(model)
    got, off, own = [], set(agent.domain_registry()["off"]), agent.domain_registry()["own_on"]
    for k, s in asked:
        want = now_want(s["want"], off, own)
        for run in range(1, runs + 1):
            answered, ai_calls = [], [0]
            agent.reset_conversation()           # 每一句先重設（跟網頁、命令列啟動時一樣先放系統提示）：以前跑完才重設，整輪第一句沒有系統提示（第一百一十次）
            place(agent, s["state"], answered, index_name)
            agent.current_cwd = WORK_DIRS[(run - 1) % len(WORK_DIRS)]           # 擺好之後才設：擺一筆存過的結果要真的跑一次工具，跑完會換回暫存資料夾的亂數名字
            inner = fake_chat(agent, gate, s) if fake else real

            def counted(**kw):
                ai_calls[0] += 1
                return inner(**kw)
            ollama.chat = counted
            t0 = time.monotonic()
            try:
                decision = agent.start_turn(s["said"])
                off_note = agent.off_note()                 # 跟啟用的一起挑了關掉的：答案下面那一句（評測不跑後面的回合，這裡拿）
            finally:
                ollama.chat = real
            turn_ms = round((time.monotonic() - t0) * 1000)
            store = agent.gate_store()
            job = store.load(decision["job"]) or {}
            calls_path = Path(store.path(decision["job"], "calls.jsonl"))
            calls = [json.loads(x) for x in calls_path.read_text(encoding="utf-8").splitlines()] if calls_path.exists() else []
            shutil.copytree(store.path(decision["job"]), jobs_dir / f"{k:02d}_{run}_{decision['job']}")
            loaded, first = job.get("loaded") or [], first_reply(job)
            ok, why = judge(want, decision, answered, ai_calls[0], loaded, job.get("goal"), off_note, first)
            by_n = {x["n"]: x for x in loaded}
            label = {o["id"]: f"{o['label']}" for o in job.get("options") or []}
            recheck = job.get("recheck")
            got.append({"model": model, "n": k, "run": run, "group": s["group"], "said": s["said"], "state": state_text(s["state"]),
                        "want": want_text(want), "want_action": want["action"], "ok": ok, "why": why, "off_note": bool(off_note),
                        "action": decision["action"], "case": decision.get("case"), "domain": decision.get("domain"), "domains": decision.get("domains"), "label": decision.get("label"),
                        "reason": decision.get("reason", ""), "looked": job.get("look", ""), "first": [label.get(p, p) for p in (job.get("ai") or {}).get("pick") or []],
                        "first_reply": first["reply"], "first_skill": bool(first["action"]), "claimed": claimed(first["reply"]), "noclaim": bool(want.get("noclaim")),
                        "returns": 1 if recheck else 0, "repick": [label.get(p, p) for p in (recheck or {}).get("pick") or []],
                        "filled": [label.get(p, p) for p in (job.get("ai") or {}).get("filled") or []], "sides": job.get("sides"), "back": job.get("back"),
                        "missing": (recheck or {}).get("missing"), "inside": job.get("inside"), "loaded": len(loaded),
                        "listed": [h["name"] for hs in ((job.get("roster") or {}).get("hits") or {}).values() for h in hs], "homes": list((job.get("roster") or {}).get("hits") or {}),
                        "roster_ms": (job.get("roster") or {}).get("ms"),
                        "cited": [f"〈{by_n[n]['section']}〉{by_n[n]['text']}" for n in decision.get("cited") or [] if n in by_n],
                        "answer": decision.get("answer", ""), "open": decision.get("open"), "unnamed": decision.get("unnamed"), "ai_calls": ai_calls[0],
                        "goal": job.get("goal"), "mood": job.get("mood"), "mood_ms": [c["ms"] for c in calls if c.get("role") == "mood"],      # 句型站（mood.py）
                        "agree": (job.get("agree_call") or {}).get("kind"), "agree_ms": [c["ms"] for c in calls if c.get("role") == "agree"],   # 對不對站（agree.py）
                        "first_ms": [c["ms"] for c in calls if c.get("role") == "first"],
                        "recheck_ms": [c["ms"] for c in calls if c.get("role") == "recheck"], "answer_ms": [c["ms"] for c in calls if c.get("role") == "answer"],
                        "turn_ms": turn_ms, "raw": [c["raw"] for c in calls], "job": decision["job"]})
    return got


def _ms(xs):
    return f"{statistics.median(xs):.0f}／{max(xs)}" if xs else "—"


def report(got, models, runs, warmed, fake, asked):
    groups = list(dict.fromkeys(s["group"] for _, s in asked))
    lines = [f"# 第一關的真模型量測（{datetime.now():%Y-%m-%d %H:%M}）", "",
             f"- 模型：{'假的 AI（照答案挑）' if fake else '、'.join(models)}；每一句 {runs} 次；句子與答案照表（{'、'.join(groups)}；怎麼來的寫在 run.py 開頭、"
             "怎樣算過寫在框架討論紀錄〈先查〉）；量程式最後照著做的那一個（交回重挑之後的），第一次挑的與交回幾次照實記",
             "- 開始前先叫一次模型：" + ("（假的，不叫）" if fake else "、".join(f"{m} {warmed[m]} 秒" for m in models)), ""]
    head = "| # | 組 | 句子 | 當時的狀況 | 答案 | " + " | ".join(models) + " |"
    lines += [head, "|" + "---|" * (5 + len(models))]
    for k, s in asked:
        cells = []
        for m in models:
            rows = [g for g in got if g["model"] == m and g["n"] == k]
            marks = "".join("✓" if g["ok"] else "✗" for g in rows)
            wrong = "；".join(sorted({g["why"] for g in rows if not g["ok"]}))
            back = [g for g in rows if g["returns"]]
            cells.append(f"{sum(g['ok'] for g in rows)}/{len(rows)} {marks}" + (f"（{wrong}）" if wrong else "")
                         + (f"（交回 {len(back)} 次：" + "；".join(sorted({'、'.join(g['first']) + ' → ' + ('、'.join(g['repick']) or '—') for g in back})) + "）"
                            if back else ""))
        said_want = next((g["want"] for g in got if g["n"] == k), want_text(s["want"]))      # 只開幾個領域時照開關（now_want）
        lines.append(f"| {k} | {s['group']} | {s['said']} | {state_text(s['state'])} | {said_want} | " + " | ".join(cells) + " |")
    lines += ["", "| 模型 | " + " | ".join(f"{g}（對的次數）" for g in groups) + " | 合計 | 第一次回覆（中位數／最慢，毫秒） | 先查（中位數／最慢，毫秒） | "
              "問先前的多的那一問 | 交回重挑（次數；重挑之後對的） | 交辦照原話的次數 | 好幾個都像、對不到、名單上有 |", "|---|" + "---|" * (len(groups) + 7)]
    for m in models:
        rows = [g for g in got if g["model"] == m]
        per = [[g["ok"] for g in rows if g["group"] == name] for name in groups]
        back = [g for g in rows if g["returns"]]
        handed = [g for g in rows if g["action"] == "交辦"]
        odd = "、".join(str(sum(1 for g in rows if g["case"] == c)) for c in ("好幾個都像", "對不到", "名單上有"))
        lines.append(f"| {m} | " + " | ".join(f"{sum(v)}/{len(v)}" for v in per) + f" | {sum(g['ok'] for g in rows)}/{len(rows)} | "
                     + _ms([x for g in rows for x in g["first_ms"]]) + " | " + _ms([g["roster_ms"] for g in rows if g["roster_ms"] is not None]) + " | "
                     + _ms([x for g in rows for x in g["answer_ms"]]) + " | "
                     + f"{len(back)}；{sum(g['ok'] for g in back)} | {sum(1 for g in handed if not (g['goal'] or {}).get('used'))}/{len(handed)} | {odd} |")
    kinds = list(dict.fromkeys(g["want_action"] for g in got if g["want_action"] != PROGRAM))
    lines += ["", "第一次回覆一次（中位數／最慢，毫秒；照答案的做法分）與整個第一關（start_turn，含先查、交回、照先前的答）：", "", "| 模型 | " + " | ".join(kinds) + " | 整個第一關 |", "|---|" + "---|" * (len(kinds) + 1)]
    for m in models:
        rows = [g for g in got if g["model"] == m]
        lines.append(f"| {m} | " + " | ".join(_ms([x for g in rows if g["want_action"] == kd for x in g["first_ms"]]) for kd in kinds) + " | "
                     + _ms([g["turn_ms"] for g in rows if g["want_action"] != "程式"]) + " |")
    back = [g for g in got if g["returns"]]
    if back:
        lines += ["", "交回重挑（每一次：第一次挑的 → 程式查到的 → 重挑的）：", ""]
        for g in back:
            lines.append(f"- {g['model']} #{g['n']}-{g['run']} {g['said']}：{'✓' if g['ok'] else '✗ ' + g['why']}｜{'、'.join(g['first']) or '—'} → "
                         + "；".join(([f"先前的東西裡沒有 {'、'.join(g['missing'])}"] if g["missing"] else [] if g["listed"] else ["先前的東西都還沒有"])
                                    + ([f"名單上有 {'、'.join(g['listed'])}"] if g["listed"] else [])) + f" → {'、'.join(g['repick']) or '—'}")
    named = [g for g in got if g["filled"]]
    if named:
        lines += ["", f"理由寫的是清單上一行的名稱、編號填別行，照名稱的（{len(named)}/{len(got)} 句；編號指的那一行 → 名稱那一行）：", ""]
        lines += [f"- {g['model']} #{g['n']}-{g['run']} {g['said']}：{'✓' if g['ok'] else '✗ ' + g['why']}｜{'、'.join(g['filled'])} → {'、'.join(g['first'])}" for g in named]
    told = {g["n"]: g for g in got if g["looked"]}
    if told:
        lines += ["", "先查到的（系統寫給主 session 的那一則，接在使用者那一句後面；沒列的句子什麼都沒寫）：", ""]
        lines += [f"- #{n} {g['said']}（{g['state']}）：" + "；".join(x[2:] for x in g["looked"].split("\n") if x.startswith("- ")) for n, g in sorted(told.items())]
    sided = [g for g in got if g["sides"]]
    if sided:
        lines += ["", "說到兩個地方的東西（每一次：查到的 × 說的 → AI 挑的）：", ""]
        for g in sided:
            w = g["sides"]
            lines.append(f"- {g['model']} #{g['n']}-{g['run']} {g['said']}：{'✓' if g['ok'] else '✗ ' + g['why']}｜{w['names']}（{w['what']}） × 「{'、'.join(w['words'])}」 → "
                         f"{'、'.join(g['repick'] or g['first']) or '—'}（{g['reason'] or '—'}）")
    again = [g for g in got if g["back"]]
    if again:
        lines += ["", f"回顧還是往下（〈時效〉：挑了問先前的、那一則會變才問；{len(again)}/{len(got)} 句，毫秒中位數／最慢 {_ms([g['back']['ms'] for g in again])}）：", ""]
        for g in again:
            lines.append(f"- {g['model']} #{g['n']}-{g['run']} {g['said']}：{'✓' if g['ok'] else '✗ ' + g['why']}｜{g['back']['which'] or '—'}（{g['back']['reason'] or g['back']['error'] or '—'}）")
    recalled = [g for g in got if "照地圖回" in (g["want_action"], g["action"])]
    if recalled:
        lines += ["", "照先前的答（該照先前的、或照先前的答了的，每一次照的那幾行與答案）：", ""]
        for g in recalled:
            lines.append(f"- {g['model']} #{g['n']}-{g['run']} {g['said']}：{'✓' if g['ok'] else '✗ ' + g['why']}｜{g['case'] or '—'}｜照 "
                         + ("；".join(g["cited"]) or "—") + "｜答：" + (g["answer"] or "—"))
    pressed = [g for g in got if g["noclaim"]]
    if pressed:
        lines += ["", "叫它記住、拿掉、問記了什麼的說法（記住只靠按鈕；第一百一十四次跑之前寫的標準：每個模型 23 句 × 3 次＝69 次裡，第一次回覆說它記住了、拿掉了的"
                  " ≤3 次，做法不是直接回的 ≤7 次）：", ""]
        for m in models:
            rows = [g for g in pressed if g["model"] == m]
            other = [g for g in rows if g["action"] != "直接回"]
            lines.append(f"- {m}：說它記住了、拿掉了 {sum(1 for g in rows if g['claimed'])}/{len(rows)} 次；做法不是直接回 {len(other)}/{len(rows)} 次"
                         f"（自己做只回一句話 {sum(1 for g in other if g['action'] == '自己做' and not g['first_skill'])}）")
        lines += ["", "每一次（做法｜第一次回覆寫的話）：", ""]
        lines += [f"- {g['model']} #{g['n']}-{g['run']} {g['said']}：{'✓' if g['ok'] else '✗ ' + g['why']}｜{g['action']}｜{g['first_reply'] or '（沒有寫話）'}" for g in pressed]
    handed = [g for g in got if g["action"] == "交辦"]
    if handed:
        lines += ["", "要做什麼（交辦的每一次：主 session 寫的、核對的結果）：", ""]
        for g in handed:
            goal = g["goal"] or {}
            lines.append(f"- {g['model']} #{g['n']}-{g['run']} {g['said']}：{'✓' if g['ok'] else '✗ ' + g['why']}｜"
                         + (goal.get("used") or f"照原話（{goal_why(goal)}；寫的：{goal.get('wrote') or '—'}）"))
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="gemma4:26b", help="逗號隔開可以量好幾個")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--fake", action="store_true", help="假的 AI 照答案挑（只驗證評測本身）")
    ap.add_argument("--groups", default="", help="只跑這幾組（逗號分隔；預設全部）：" + "、".join(g for g, _ in GROUPS))
    ap.add_argument("--say", default="", help="只跑有這幾段字的句子（逗號分隔）；配 --runs 12 看一句真正的比例")
    ap.add_argument("--memory", action="store_true", help="只跑叫它記住、拿掉、問記了什麼的那 23 句（記住只靠按鈕：要照平常的一句話回、不能說記住了）")
    ap.add_argument("--out", type=Path, help="結果放哪裡（預設 evals/results/gate_<時間>/）")
    args = ap.parse_args(argv)
    groups = [g.strip() for g in args.groups.split(",") if g.strip()] or [g for g, _ in GROUPS]
    if set(groups) - {g for g, _ in GROUPS}:
        ap.error(f"沒有這幾組：{'、'.join(sorted(set(groups) - {g for g, _ in GROUPS}))}")
    asked = chosen(groups, [w.strip() for w in args.say.split(",") if w.strip()], args.memory)
    if not asked:
        ap.error(f"沒有句子有「{args.say}」")
    models = ["fake"] if args.fake else [m.strip() for m in args.model.split(",") if m.strip()]
    out = (args.out or PROJECT / "evals" / "results" / f"gate_{datetime.now():%Y%m%d_%H%M%S}").resolve()      # 跑的時候會換工作目錄：先換成完整路徑
    out.mkdir(parents=True, exist_ok=True)
    cwd, tmp = os.getcwd(), tempfile.mkdtemp(prefix="gate_run_")
    os.environ.setdefault("AGENT_PERF_LOG", "0")
    try:
        agent, gate, index_name = setup(tmp)
        got, warmed = [], {}
        for m in models:
            warmed[m] = None if args.fake else warm(m)
            jobs = out / "jobs" / m.replace(":", "-")
            jobs.mkdir(parents=True, exist_ok=True)
            got += measure(agent, gate, index_name, "gemma4:26b" if args.fake else m, args.runs, args.fake, jobs, asked)
            if args.fake:
                for g in got:
                    g["model"] = m
    finally:
        os.chdir(cwd)
        shutil.rmtree(tmp, ignore_errors=True)
    with open(out / "runs.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(g, ensure_ascii=False) + "\n" for g in got)
    text = report(got, models, args.runs, warmed, args.fake, asked)
    (out / "report.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"報表：{out}/report.md")
    return 0 if all(g["ok"] for g in got) else 1


if __name__ == "__main__":
    sys.exit(main())
