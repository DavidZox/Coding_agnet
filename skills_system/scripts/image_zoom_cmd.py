"""image_zoom：在影像檔上找東西、看清楚某一部分（設計筆記 2.130）。

程式把圖切成有編號的格子，模型挑要放大的（一格或好幾格），程式從原圖重新截出來放大、再切再編號，一層一層到模型說夠清楚、到原圖的細度或
MAX_DEPTH 層為止，最後把挑好的圖（一張或幾張，前面一定附上整張）和問題一起給模型回答，它框的東西由程式換回原圖的像素（碰到邊的用上一層重框）；
--find 給了一定要找的東西時另外框出每一個、由程式數與核對——流程與給模型的圖在 vision/zoom.py（run），
給模型的字在 prompts/vision/zoom.md。這裡是技能的外殼：參數、讀圖、來源（site_map 的局部圖——旁邊有同名的 .json——用 site_map 重畫、換成地圖座標
（公尺）與離焦點多遠，第一張另外可以挑障礙的分塊 B1、B2…）、呼叫模型（vision 的 analyze；VISION_MODEL，沒設用 ZOOM_MODEL）、存檔（logs/image_zoom_jobs/<編號>/：job.json、
calls.jsonl、view*.png、final*.png）與給模型的文字。整個技能 TIMEOUT_SECONDS 秒。
parse_args(argv) 是純函式；收據（_receipt_common）記框了幾個、一定要找的找到幾個、放大幾層、叫了模型幾次、存檔在哪。
"""
import json
import math
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(os.path.dirname(_HERE))
for _p in (_HERE, _PROJECT_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import _path_common as pc  # noqa: E402
from _receipt_common import fail, main, result  # noqa: E402

ZOOM_MODEL = "gemma4:26b"        # 沒設 VISION_MODEL 時用的視覺模型：切塊放大量過 e4b 只有 26b 的三到五成（設計筆記 2.131）；image_inspect、附圖的提取照舊
TIMEOUT_SECONDS = 300            # 整個技能（每一次呼叫的逾時照剩下的時間給）；必須低於 Agent_Runner.TOOL_EXEC_TIMEOUT (600)
JOBS = pc.harness_logs_dir("image_zoom_jobs")
USAGE = ("用法: scripts/image_zoom_cmd.py <影像檔> \"<問題>\" [--find 種類,種類]\n"
         "  影像檔：PNG／JPEG／WebP／BMP／GIF（相對於目前工作目錄或絕對路徑，可用 ~）；site_map 的局部圖（旁邊有同名的 .json）換成地圖座標\n"
         "  問題：要在圖上找什麼、看清楚什麼\n"
         "  --find：一定要找的東西（逗號分隔，例如「人,車輛」）：回答完另外框出每一個，由程式數、列位置，回答說沒有卻框出了的會寫出來")


def parse_args(argv):
    """→ (選項, 錯誤)。只解析，不讀檔。問題有空白又沒加引號時，影像檔後面的全部當成問題。"""
    opts = {"image": None, "question": None, "find": []}
    rest, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--find" or a.startswith("--find="):
            value = a.split("=", 1)[1] if "=" in a else (argv[i + 1] if i + 1 < len(argv) else "")
            i += 1 if "=" in a else 2
            kinds = [k.strip() for k in value.replace("，", ",").replace("、", ",").split(",") if k.strip()]
            if not kinds or value.startswith("--"):
                return opts, f"[ERROR] --find 後面要接一定要找的東西（逗號分隔，例如「人,車輛」）。\n{USAGE}"
            opts["find"] += [k for n, k in enumerate(kinds) if k not in opts["find"] and k not in kinds[:n]]
            continue
        if a.startswith("--"):
            return opts, f"[ERROR] 不認得的選項 {a}。\n{USAGE}"
        rest.append(a)
        i += 1
    if not rest or not rest[0].strip():
        return opts, f"[ERROR] 沒有給影像檔路徑。\n{USAGE}"
    question = " ".join(rest[1:]).strip()
    if not question:
        return opts, f"[ERROR] 沒有給問題（要在圖上找什麼、看清楚什麼）。\n{USAGE}"
    opts["image"], opts["question"] = rest[0].strip(), question
    return opts, None


class _Map:
    """site_map 的局部圖（旁邊有同名的 .json）：原圖座標是地圖座標（公尺）；放大用 site_map 重畫（標籤、座標都在，紫色的焦點畫在它真正的位置）；
    第一張另外可以挑障礙的分塊（只挑一塊時照 site_map 的 --zoom 放大）。"""
    kind = "map"

    def __init__(self, rec, workdir):
        import site_map_cmd as sm
        self.sm, self.workdir, self.count = sm, workdir, 0
        self.m = sm.load(rec["map"])
        self.f = sm.facts(self.m, rec["robot"])
        self.focus, err = sm.focus_point(self.m, self.f, rec["at"])
        if err:
            raise ValueError(err)
        self.loc = sm.local(self.m, self.f, self.focus, rec["radius"])
        self.start = next((b for b in self.loc["blocks"] if b["id"] == rec.get("zoom")), None) if rec.get("zoom") else None
        self.bounds, self.min_size = None, 2 * sm.ZOOM_MIN_M

    def _render(self, loc):
        from PIL import Image
        from vision import zoom
        self.count += 1
        out = self.sm.render_local(self.m, self.f, loc, os.path.join(self.workdir, f"map{self.count}.png"))
        frame = self.sm.local_frame(loc)
        return {"content": Image.open(out).convert("RGB"), "frame": frame, "rect": zoom.area_world(frame), "blocks": []}

    def _window(self, blk):
        z = self.sm.zoom_view(self.m, self.f, self.focus, blk)
        c, r = z["focus"], z["radius"]
        return [c["x"] - r, c["y"] - r, c["x"] + r, c["y"] + r]

    def first(self):
        v = self._render(self.sm.zoom_view(self.m, self.f, self.focus, self.start) if self.start else self.loc)
        ax, ay, aw, ah = v["frame"]["area"]
        self.base = v["content"].crop((ax, ay, ax + aw, ay + ah))
        self.base_frame = dict(v["frame"], area=[0, 0, aw, ah])
        v["blocks"] = [] if self.start else [{"id": b["id"], "block": b, "window": self._window(b)} for b in self.loc["blocks"]]
        return v

    def view(self, rect, block=None):
        from vision import zoom
        if block is not None:
            return self._render(self.sm.zoom_view(self.m, self.f, self.focus, block))
        center = {"x": (rect[0] + rect[2]) / 2, "y": (rect[1] + rect[3]) / 2, "yaw": None, "kind": "zoom", "label": "放大"}
        return self._render(dict(self.sm.local(self.m, self.f, center, zoom.span(rect) / 2), blocks=[], mark=self.focus))

    def overview(self, v):
        return self.base, self.base_frame, v["rect"]

    def dist(self, x, y):
        return round(math.hypot(x - self.focus["x"], y - self.focus["y"]), 2)


def _next(msg):
    """視覺模型的錯誤 → (下一步, 收據的種類)。"""
    if "無法連線" in msg or "connect" in msg.lower():
        return "請使用者啟動 Ollama（ollama serve）；不要重試", "env"
    if "模型不存在" in msg or "ollama pull" in msg:
        return "請使用者先下載視覺模型（訊息裡的 ollama pull 指令），或改用 image_inspect 看整張；不要重試", "env"
    if "逾時" in msg:
        return "改問更具體的問題，或請使用者先裁切出要看的那一部分", "timeout"
    if "超過上限" in msg:
        return "請使用者先縮小或裁切影像（20MB 以內）", "args"
    if "是目錄" in msg:
        return "給目錄裡的影像檔路徑（用 list_dir 或 find_file \"*.png\" 找）", "args"
    return "確認是影像檔（PNG／JPEG／WebP／BMP／GIF）；看不出原因就把錯誤告訴使用者", "args"


def _vision_error(e, tail=""):
    step, kind = _next(str(e))
    return fail(f"[ERROR] {e}。下一步：{step}。{tail}", kind)


def _fmt(src, rect):
    if src.kind == "map":
        return f"地圖 x {rect[0]:.2f}～{rect[2]:.2f}、y {rect[1]:.2f}～{rect[3]:.2f}"
    return f"原圖 x {round(rect[0])}～{round(rect[2])}、y {round(rect[1])}～{round(rect[3])}"


def _where_text(src, b):
    cx, cy = b["center"]
    center = f"{cx:.2f}, {cy:.2f}" if src.kind == "map" else f"{round(cx)}, {round(cy)}"
    return f"{_fmt(src, b['world'])}（中心 {center}" + (f"；離焦點 {b['dist']} m" if b["dist"] is not None else "") + "）"


def _report(src, job, jdir):
    from vision import zoom
    if job["answer"] is None:
        return fail(f"[ERROR] 模型的回答不能用（不是 JSON）。下一步：再試一次；還是不行改用 image_inspect 看整張圖。（存檔：{jdir}）", "env")
    views, ans = job["views"], job["answer"].strip() or "（沒有寫回答）"
    w0 = zoom.span(views[0]["rect"])
    head = ans.splitlines()[0]
    head = head[:80] + ("…" if len(head) > 80 or "\n" in ans else "")
    unit = "地圖座標（公尺）" if src.kind == "map" else "原圖的像素"
    size = f"{round(w0, 2):g} m 見方" if src.kind == "map" else f"{round(views[0]['rect'][2])}×{round(views[0]['rect'][3])} 像素"
    lines = [f"[PASS] 影像的放大：{job['question']}——{head}", "## 回答", ans, f"## 位置（{len(job['boxes'])} 個；程式從框換算成{unit}）"]
    for b in job["boxes"]:
        lines.append(f"- {b['label']}：圖 {b['image']}" + ("（碰到邊，用上一層的圖重框）" if "rebox" in b else "") + f"，{_where_text(src, b)}")
    if not job["boxes"]:
        lines.append("- 沒有框")
    if job["find"]:
        counts = "、".join(f"{k} {sum(1 for f in job['found'] if f['kind'] == k)} 個" for k in job["find"])
        lines.append(f"## 一定要找的（程式數的：{counts}）")
        lines += [f"- {f['kind']}：圖 {f['image']}，{_where_text(src, f)}" for f in job["found"]] or ["- 都沒有找到"]
    depth = max(views[n]["depth"] for n in job["finals"])
    lines.append(f"## 經過（放大 {depth} 層、模型呼叫 {job['calls']} 次、{job['seconds']} 秒、{job['model']}）")
    for v in views:
        where = zoom.where(v, views, w0) + ("" if v["depth"] else f"（{size}）")
        for a in v["asks"]:
            did = ("不在這裡，退回上一張" if a["not_here"] and v["parent"] is not None else
                   "夠清楚了" if a["enough"] else f"挑 {'、'.join(a['good'])}" if a["good"] else f"挑的編號不在圖上（{'、'.join(a['picks']) or '沒有挑'}）")
            lines.append(f"- {where}：{did}——{a['why']}")
    for k, n in enumerate(job["shown"], 1):
        lines.append(f"- {zoom.where(views[n], views, w0)}{'（到原圖的細度）' if views[n]['limit'] else ''}：回答（圖 {k}）")
    if job["boxes_again"]:
        lines.append("- 框：放大的圖上沒有框出東西，用整張＋放大的圖再框一次")
    if job["notes"]:
        lines += ["## 注意"] + [f"- {x}" for x in job["notes"]]
    lines += ["## 圖"] + [f"- 圖 {k}：{views[n]['final_png']}" for k, n in enumerate(job["shown"], 1)]
    result("pass", counts={"boxes": len(job["boxes"]), "depth": depth, "calls": job["calls"], **({"found": len(job["found"])} if job["find"] else {})},
           image=job["image"], job_dir=jdir, model=job["model"])
    return "\n".join(lines + [f"存檔：{jdir}"])


def _view_record(path):
    """site_map 的局部圖旁邊同名的 .json（tool＝site_map）→ 內容；不是就 None。"""
    rec = os.path.splitext(path)[0] + ".json"
    try:
        with open(rec, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("tool") == "site_map" else None


def zoom_job(image, question, options=None, max_depth=None, find=None):
    """跑一次（execute 用；options＝給模型的 options，max_depth＝最多放大幾層，find＝一定要找的東西）→ (給模型的文字, job 或 None)。"""
    from PIL import Image
    from agent_core.records.jobstore import JobStore
    from vision import VisionError, from_file, zoom
    from vision.inference import analyze
    path = os.path.abspath(pc.expand(image))
    if not os.path.exists(path):
        return fail(pc.not_found(image, "file", "影像檔")), None
    t0 = time.time()
    try:
        img = from_file(path)
    except Image.DecompressionBombError as e:
        return fail(f"[ERROR] 影像的像素太多，Pillow 拒絕開啟（防止解壓縮炸彈：{e}）。下一步：請使用者先縮小或裁切影像再看；不要重試同一個檔案。", "args"), None
    except VisionError as e:
        return _vision_error(e), None
    store = JobStore(JOBS)
    jid = store.new_id()
    rec = _view_record(path)
    try:
        src = _Map(rec, store.path(jid)) if rec else zoom.Photo(img)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return fail(f"[ERROR] {os.path.splitext(path)[0]}.json 是 site_map 的局部圖的紀錄，但照它重畫不了（{type(e).__name__}: {e}）。"
                    f"下一步：用 site_map --at 重新畫一張；或把 .json 移開，當成一般的圖看。", "args"), None
    calls, model = [], os.environ.get("VISION_MODEL") or ZOOM_MODEL

    def ask(step, system, user, images, schema, timeout):
        t = time.time()
        raw = analyze(images, user, model=model, system_prompt=system, format=schema, options=options, timeout=int(timeout))
        calls.append(step)
        store.append(jid, "calls.jsonl", {"step": step, "system": system, "user": user, "response": raw, "seconds": round(time.time() - t, 2)})
        try:
            data = json.loads(raw)
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def save(name, im):
        p = store.path(jid, name)
        im.save(p)
        return p
    try:
        job = zoom.run(src, question, ask, save, t0 + TIMEOUT_SECONDS, max_depth, find)
    except VisionError as e:
        store.save({"id": jid, "image": path, "question": question, "error": str(e)})
        return _vision_error(e, f"（存檔：{store.path(jid)}）"), None
    job.update(id=jid, image=path, question=question, mode=src.kind, model=model, calls=len(calls), seconds=round(time.time() - t0, 1))
    store.save(dict(job, views=[{k: x for k, x in v.items() if k not in ("content", "blocks")} for v in job["views"]]))
    return _report(src, job, store.path(jid)), job


def execute(argv):
    opts, err = parse_args(argv)
    if err:
        return fail(err, "args")
    return zoom_job(opts["image"], opts["question"], find=opts["find"])[0]


if __name__ == "__main__":
    main(execute, "image_zoom")
