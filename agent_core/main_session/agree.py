"""對不對站（主 session；選項路由第 1 處，待辦 #211、框架討論紀錄第一百一十一次）：網頁在等「對嗎？」（設提醒的那一張），人打的整句不是對話手冊〈回「對嗎？」〉
寫的字時，另外叫一次 AI（不帶對話，只有系統問的那一句與人回的那一句），從三種挑一種——對、不對、說了別的（不是在回這一題；回了以後還要別的、改成別的樣子；
看不出是同意還是不同意）。程式照它做（gate.start_turn；使用者的做法）：對跟按了「對」一樣；不對、說了別的整張取消，系統在對話裡寫一句（note，角色是系統），
這一句再照平常處理——卡片不會一直掛著等，AI 也知道那一張取消了；同意又順便問別的也會取消，要人再說一次（兩格分開填的做法記在待辦 #213）。
以前只認手冊的字（整句一模一樣），「對啊」「OK」都不認，提醒沒設。手冊的字照舊先對（程式確定的不叫 AI）；叫不到、回的不能用：沒有判（卡片留著，人還可以按）。
給模型的字在 prompts/harness/agree.md；叫 AI 的那一段跟句型站共用（common/choose.py：格式只允許這三個）。"""
from ..common import choose, prompt_files

YES, NO, OTHER = "對", "不對", "說了別的"
KINDS = (YES, NO, OTHER)
PROMPT = "harness/agree.md"


def _p(key, /, **fields):
    return prompt_files.load(PROMPT, key, **fields)


def version():
    """給模型的字的版本（system 與 user 範本的雜湊）：每一筆都記著，改了提示看得出來是哪一版判的。"""
    return choose.version(_p("system"), _p("user"))


def judge(chat, model, asked, said):
    """chat(**kwargs) → 模型的回應（照 ollama.chat 的參數）；asked：系統問的那一句（卡片上寫的），said：人回的那一句
    → {kind: 對／不對／說了別的，判不出來是 None, reason, model, ms, error, version, system, user, raw}。"""
    system, user = _p("system"), _p("user", asked=asked, said=said)
    got = choose.one(chat, model, system, user, KINDS)
    return {"kind": got["kind"], "reason": got["reason"], "model": model, "ms": got["ms"], "error": got["error"], "version": version(),
            "system": system, "user": user, "raw": got["raw"]}


def note(asked):
    """判成不對、說了別的、那一張取消了：系統寫進對話的那一句（gate 用 protocol.program_message 放進去，之後每一次都看得到）。"""
    return _p("cancelled", asked=asked)
