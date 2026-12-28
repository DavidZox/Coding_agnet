"""句型站（主 session 的第一步；框架討論紀錄第一百零七、一百零八次）：一句話進來、程式查名字之前，另外叫一次 AI（不帶對話，只有時間與那一句），
從五種挑一種——在問、現在就做、之後叫我、不要、告訴（使用者說的三種：疑問句＝在問；肯定句＝現在就做、之後叫我、告訴；否定句＝不要；ISO 24617-2 的用意：
參考資料 R197、R198）。程式照它決定接下來怎麼做（gate：說到名字又在問的不准直接回；手冊「要它做事」的那幾節的字只在判成在問、不要時不算——現在就做、之後叫我、告訴、判不出來都算；
交辦單把要不要做事帶給領域）。以前程式對字判（「哪、幾、什麼…」「嗎、呢」、要它做事的字不在問句裡才算），否定的字不看，「是否」「能否」不算問句。
給模型的字在 prompts/harness/mood.md；叫 AI 的那一段跟對不對站共用（common/choose.py：格式只允許這五個）。叫不到、回的不能用：當成沒判（None），程式不照句型擋，AI 第 1 次照舊挑。"""
import time

from ..common import choose, prompt_files

ASK, NOW, LATER, DONT, TELL = "在問", "現在就做", "之後叫我", "不要", "告訴"
MOODS = (ASK, NOW, LATER, DONT, TELL)
NOT_DOING = (ASK, DONT)                 # 不是要它做事的兩種：手冊「要它做事」的那幾節的字只在這兩種不算（第一百一十次，使用者：「確定他不是在問問題或是不要做某件事，剩下的都會問你或是交付系統」；
                                        # 以前只在現在就做、之後叫我才算，e4b 把「第二站到了跟我說」判成告訴，提醒交不出去）
GROUP = {ASK: "疑問句", NOW: "肯定句", LATER: "肯定句", TELL: "肯定句", DONT: "否定句"}       # 使用者說的三種（給人看、記錄用）


def _p(key, /, **fields):
    return prompt_files.load("harness/mood.md", key, **fields)


def version():
    """給模型的字的版本（system 與 user 範本的雜湊）：每一筆都記著，改了提示看得出來是哪一版判的。"""
    return choose.version(_p("system"), _p("user"))


def judge(chat, model, said, now=None):
    """chat(**kwargs) → 模型的回應（照 ollama.chat 的參數）；said 是人說的那一句；now：epoch 秒（「時間：時:分」那一行；沒給是現在）
    → {mood: 五種之一或 None, group: 使用者說的三種（沒判是空的）, reason, model, ms, error, version, system, user, raw}。"""
    system = _p("system")
    user = _p("user", time=time.strftime("%H:%M", time.localtime(time.time() if now is None else now)), said=said)
    got = choose.one(chat, model, system, user, MOODS)          # 判不出來：當成沒判，程式不照句型擋（不擋、不重問）
    return {"mood": got["kind"], "group": GROUP.get(got["kind"], ""), "reason": got["reason"], "model": model, "ms": got["ms"], "error": got["error"],
            "version": version(), "system": system, "user": user, "raw": got["raw"]}
