"""知識拓樸的圖：讀資料地圖（skills_system/maps/，datamap.load）的每一節與連線，寫成同一個資料夾的 知識拓樸.puml，再用本機的 PlantUML 產生 知識拓樸.png。
不是專案的程式。

用法（專案的 Python；做法見同一個資料夾的 README.md）：
    ~/aiagent_venv_env/.venv/bin/python -B docs/流程剪報/topology.py
PlantUML 照 doc/README.md〈圖〉：~/tools/plantuml/ 的 Java 與 jar、字型換成 Noto Sans CJK TC（.puml 本身寫 Microsoft JhengHei）。
"""
import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, P)
from agent_core import datamap  # noqa: E402

PLANTUML = os.path.expanduser("~/tools/plantuml")
# 「影響」的例子：每一節管的事件裡挑一個好懂的（不在那一節的就用第一個）；deck_data.py 也用
EXAMPLE = {"系統參數": "SCH_TRAFFIC_HOLD", "自動調度的設定": "RSM_AUTO_CHARGE_NONE", "服務的啟停與重新啟動": "API_WP_ABORTED",
           "資料庫與外部連線": "API_WP_ABORTED", "車上的地圖與軟體": "RSM_UNLOCATED"}


def kind(n):
    """這一節的資料記在哪（一句話）。"""
    src = n["source"] or {}
    if "list" in src:
        return f"推來那一刻的快照（{src['list']}）"
    if src.get("events") and not src.get("codes"):
        return "紀錄裡的每一種事件"
    if src.get("codes"):
        return f"紀錄裡的 {len(src['codes'])} 種事件"
    if "words" in src:
        return "車的 log 裡含某些字的行"
    if "log" in src:
        return "每台車自己的 log"
    return ""


def example(n):
    ex = EXAMPLE.get(n["name"])
    return ex if ex in n["affects"] else (n["affects"][0] if n["affects"] else "")


def puml():
    maps, problems = datamap.load(os.path.join(P, "skills_system"))
    assert maps and not problems, problems
    version = re.search(r"^version:\s*(\S+)", open(os.path.join(P, "skills_system", "maps", "rmf_dispatch.md"), encoding="utf-8").read(), re.M).group(1)
    nodes = [n for _, ns in maps for n in ns]
    alias = {n["name"]: f"N{k}" for k, n in enumerate(nodes)}
    things = [n for n in nodes if not n["affects"] and n["name"] != "車自己的紀錄"] + [n for n in nodes if n["name"] == "車自己的紀錄"]
    changes = [n for n in nodes if n["affects"]]
    out = ["@startuml", f"' 知識拓樸（資料地圖 skills_system/maps/rmf_dispatch.md {version}）：由 datamap.load 讀出的 {len(nodes)} 節與連線產生；流程剪報說明用",
           "skinparam shadowing false", 'skinparam defaultFontName "Microsoft JhengHei"', "skinparam defaultFontSize 15",
           "skinparam roundCorner 12", "skinparam packageStyle rectangle", "left to right direction",
           f"title 知識拓樸（資料地圖 {version}）：一節一種東西；實線＝「關係」（欄位指到哪一節），虛線＝「影響」（這一節管哪幾種事件）",
           f'package "變更與設定（{len(changes)} 節：推來之前改了什麼）" #FFF4E0 {{']
    for n in changes:
        out.append(f'  rectangle "**{n["name"]}**\\n資料：{kind(n)}\\n影響 {len(n["affects"])} 種事件（例：{example(n)}）" as {alias[n["name"]]} #FFE6CC')
    out += ["}", f'package "東西（{len(things)} 節：推來那一刻的狀態與紀錄）" #EEF4FB {{']
    for n in things:
        out.append(f'  rectangle "**{n["name"]}**\\n資料：{kind(n)}" as {alias[n["name"]]} #DAE8FC')
    out.append("}")
    edges = collections.OrderedDict()
    for n in nodes:
        for field, target in n["relations"]:
            edges.setdefault((n["name"], target), []).append(field)
    out += [f'{alias[a]} --> {alias[b]} : {"、".join(fields)}' for (a, b), fields in edges.items()]
    out.append(f'{alias["車"]} --> {alias["車自己的紀錄"]} : 那台車自己的 log')
    out += [f'{alias[n["name"]]} ..> {alias["事件"]} : 影響' for n in changes]
    return "\n".join(out + ["@enduml"]) + "\n"


def main():
    src = os.path.join(HERE, "知識拓樸.puml")
    with open(src, "w", encoding="utf-8") as f:
        f.write(puml())
    tmp = tempfile.mkdtemp(prefix="topo_")
    try:
        with open(src, encoding="utf-8") as f, open(os.path.join(tmp, "知識拓樸.puml"), "w", encoding="utf-8") as g:
            g.write(f.read().replace('"Microsoft JhengHei"', '"Noto Sans CJK TC"'))
        subprocess.run([os.path.join(PLANTUML, "jre", "bin", "java"), "-Djava.awt.headless=true", "-DPLANTUML_LIMIT_SIZE=16384",
                        "-jar", os.path.join(PLANTUML, "plantuml.jar"), "-tpng", "-charset", "UTF-8", "-failfast2",
                        os.path.join(tmp, "知識拓樸.puml")], check=True)
        shutil.copy(os.path.join(tmp, "知識拓樸.png"), os.path.join(HERE, "知識拓樸.png"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(src, "與 知識拓樸.png")


if __name__ == "__main__":
    main()
