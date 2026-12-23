"""全域狀態：單一 SkillAgent 實例（在網頁背景跑的技能登記在它上面：track.register）、模式開關、待決策的工具結果、附件。
其他模組 import 這裡的物件（都是可變的 dict／物件、沒有重新賦值），所以大家看到的是同一份狀態。"""
import os
import threading
from vision import VisionSession
from agent_core.agent import SkillAgent
from agent_core.config import PARALLEL_CAL_DEFAULT, TOOL_SUMMARY_DEFAULT


# =========================================================
# Agent 狀態（單一使用者、單一 Agent 實例）
# =========================================================

agent = SkillAgent(model=os.environ.get("WEB_CONSOLE_MODEL", "gemma4:e4b"), max_history=None)  # 則數視窗停用，統一以 token 門檻壓縮


def _installed_models():
    try:
        import ollama
        res = ollama.list()
        models = res.get("models") if hasattr(res, "get") else getattr(res, "models", [])
        return {(m.get("model") or m.get("name")) if hasattr(m, "get") else getattr(m, "model", "") for m in models or []} - {None, ""}
    except Exception:   # noqa: BLE001  Ollama 沒開：先不檢查，用的時候再報錯
        return None


# 🧠 上次在「🧠 模型」設定的主對話模型與 thinking（logs/model_settings.json；比 WEB_CONSOLE_MODEL 優先）
_model_note = agent.load_model_settings(_installed_models())
if _model_note:
    print(f"🧠 {_model_note}")
agent.reset_conversation()
agent.stop_event = threading.Event()        # ⏹ 網頁可以中止正在做的事（agent_core/stopping.py）：每一回合換一個新的（server.do_POST），/api/stop 設它

from . import track  # noqa: E402  （track 要用的時候才讀 agent：不會循環）
track.register(agent)   # 追蹤、提醒這兩個技能在網頁的背景跑（〈mc1〉）；主對話的背景現況也從那裡讀

state = {
    "auto_mode": False,
    "hybrid_mode": False,
    "tool_summary_mode": TOOL_SUMMARY_DEFAULT,  # 超過門檻的工具回傳交給獨立 session 做任務導向摘要（預設開）
    "parallel_cal": PARALLEL_CAL_DEFAULT,  # 軟水位壓縮改在背景執行緒做（/parallel_cal on|off）
}
# 等待使用者決策的事項：mode＝hybrid／manual（已執行的工具結果要不要加入上下文，result／tokens），
# 或 guard（🛡️ 執行前關卡：會改變系統狀態的技能還沒執行，parsed＝這一輪的回覆、guard＝guard_check 的說明），
# 或 direct（對話框直接叫的技能要確認：parsed＝{said, job}，flows.direct_turn），或 domain（領域 session 停在確認關卡）
pending = {"result": None, "mode": None, "tokens": None, "parsed": None, "guard": None}


def clear_pending():
    pending.update(result=None, mode=None, tokens=None, parsed=None, guard=None)
vision_session = VisionSession()  # 📷 尚未送出的影像附件（框選截圖／上傳的檔案），送出新任務時一次消費
lock = threading.Lock()
