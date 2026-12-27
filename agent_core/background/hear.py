"""聽懂人說的話（規劃書 0.1 的第 1 種；框架討論紀錄第 5 節〈st4r2〉用說的設提醒）：程式先對不出來時，AI 只從程式列的清單挑一個
（或說「沒有」），先寫一句為什麼。格式只允許程式給的編號（schemas.hear_schema），清單的字永遠是程式寫的。給模型的字在 prompts/harness/hear.md。
「是不是剛好那一刻」2026-12-18 拿掉（三個模型都判不準；人看得到挑的是哪一個，反正要按「對」）。
挑不出來（不是 JSON、呼叫失敗）當成沒有：程式照樣把時機列成按鈕，不擋、不重問。"""
import hashlib
import json
import time

from ..common import prompt_files
from ..common.config import NUM_CTX
from ..common.schemas import hear_schema

NONE = "沒有"          # 清單上都不是人說的那一刻（或不是這幾個在追的）


def _p(key, /, **fields):
    return prompt_files.load("harness/hear.md", key, **fields)


def version():
    """給模型的字的版本（system、user 與 unused 範本的雜湊）：每一筆都記著（規劃書第 0 節第 7 條），改了提示看得出來是哪一版挑的。"""
    return hashlib.sha1((_p("system") + "\n" + _p("user") + "\n" + _p("unused")).encode("utf-8")).hexdigest()[:12]


def pick(chat, model, said, lines, unused=()):
    """chat(**kwargs) → 模型的回應（照 ollama.chat 的參數）；said 是人的那一句；lines 是程式寫的每一個時機（照順序編號 1、2…）；
    unused 是句子裡的數字 lines 每一行都沒用上的（track.Service._unused；待辦 #197）：有才在清單後面照實附一行（程式對過的，不替 AI 判），沒有的送出去的字跟以前一樣
    → {pick: 第幾個（0 起；沒有、挑不出來是 None）, none: AI 說都不是, reason, model, ms, error, system, user, raw}。"""
    system = _p("system")
    user = _p("user", said=said, options="\n".join(f"{n}. {x}" for n, x in enumerate(lines, 1)))
    if unused:
        user += "\n\n" + _p("unused", numbers="、".join(f"{v:g}" for v in unused))
    ids = [str(n) for n in range(1, len(lines) + 1)]
    t0, raw, err, got = time.time(), "", None, {}
    try:
        res = chat(model=model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                   format=hear_schema(ids, NONE), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
        raw = (res["message"]["content"] or "").strip()
        got = json.loads(raw)
        if not isinstance(got, dict) or str(got.get("pick")) not in ids + [NONE]:
            raise ValueError(f"pick 不是給的編號或「{NONE}」")
    except Exception as e:   # noqa: BLE001  挑不出來：當成沒有，程式照樣列按鈕（不擋）
        err, got = f"{type(e).__name__}: {e}", {}
    p = str(got.get("pick") or "")
    return {"pick": int(p) - 1 if p in ids else None, "none": p == NONE,
            "reason": " ".join(str(got.get("reason") or "").split()), "model": model, "ms": round((time.time() - t0) * 1000),
            "error": err, "system": system, "user": user, "raw": raw}
