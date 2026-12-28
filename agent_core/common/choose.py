"""選項路由的一站（待辦 #211；框架討論紀錄第一百零九、一百一十一次）：不帶對話、另外叫一次 AI，只給它要判的那一點點（system 與 user 兩則），從固定的幾個挑一個——
reason 先寫一句為什麼，再挑（格式只收那幾個：schemas.kind_schema）。叫不到、回的不能用：當成沒判（kind 是 None），叫的那一支照舊用程式的做法。
句型站（main_session/mood.py）、對不對站（main_session/agree.py）共用；每一站自己的字在 prompts/ 的一份（system、user 兩則）。"""
import hashlib
import json
import time

from .config import NUM_CTX
from .schemas import kind_schema


def version(*templates):
    """給模型的字的版本（那一站的 system 與 user 兩則範本，照順序接起來的雜湊）：每一筆都記著，改了提示看得出來是哪一版判的。"""
    return hashlib.sha1("\n".join(templates).encode("utf-8")).hexdigest()[:12]


def one(chat, model, system, user, kinds):
    """chat(**kwargs) → 模型的回應（照 ollama.chat 的參數）；kinds：可以挑的那幾個（照順序寫進格式）
    → {kind: kinds 其中一個或 None, reason, ms, error, raw}。"""
    t0, raw, err, got = time.time(), "", None, {}
    try:
        res = chat(model=model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                   format=kind_schema(kinds), options={"temperature": 0.2, "num_ctx": NUM_CTX}, think=False)
        raw = (res["message"]["content"] or "").strip()
        got = json.loads(raw)
        if not isinstance(got, dict) or got.get("kind") not in kinds:
            raise ValueError(f"kind 不是{'、'.join(kinds)}其中一個")
    except Exception as e:   # noqa: BLE001  判不出來：當成沒判，叫的那一支照舊用程式的做法（不重問）
        err, got = f"{type(e).__name__}: {e}", {}
    return {"kind": got.get("kind"), "reason": " ".join(str(got.get("reason") or "").split()), "ms": round((time.time() - t0) * 1000),
            "error": err, "raw": raw}
