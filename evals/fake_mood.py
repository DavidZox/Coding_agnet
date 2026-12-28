"""小考的假模型共用（evals/gate、evals/chat、evals/domain 的 selftest）：句型站（agent_core/main_session/mood.py）那一次呼叫的假回答。
真的 AI 怎麼判用真模型量（evals/mood/run.py）；這裡只讓舊的題目照常有意義——劇本沒寫這一句要判哪一種時，照一個簡單的寫法回
（「不要、別、不用」開頭→不要；問號、嗎、哪、幾、什麼、是否…→在問；叫我、通知我、提醒、盯著、追蹤→之後叫我；取消、派、改、停、拿掉…→現在就做；其他→告訴）。
劇本要測別的判法時照 is_mood 認出這一次呼叫、自己回。"""
import json
import re

_DONT = re.compile(r"^\s*(不要|別|不用|不必|先不要|先別|千萬別)")
_ASK = re.compile(r"[？?]\s*$|嗎|呢\s*$|哪|幾|什麼|誰|多少|多久|怎麼|有沒有|是不是|是否|能否|可否")
_LATER = re.compile(r"叫我|通知我|提醒我|跟我說|跟我講|告訴我|說一聲|讓我知道|盯|顧|看著|追|監|注意|留意")
_NOW = re.compile(r"取消|派|改|停|拿掉|刪|撤|送|記住|記下|設定|執行|重開|啟動")


def is_mood(fmt):
    """這一次呼叫是不是句型站（格式只有 reason 與 kind）。"""
    props = (fmt or {}).get("properties", {}) if isinstance(fmt, dict) else {}
    return set(props) == {"reason", "kind"}


def said_of(messages):
    """句型站送出去的那一則裡人說的那一句（「人說的話：…」）。"""
    text = (messages or [{}])[-1].get("content", "")
    m = re.search(r"人說的話：(.*)", text, re.S)
    return m.group(1).strip() if m else text


def kind_of(said):
    """劇本沒寫時的判法（假的，不是程式的規則）。"""
    for pattern, kind in ((_DONT, "不要"), (_ASK, "在問"), (_LATER, "之後叫我"), (_NOW, "現在就做")):
        if pattern.search(said or ""):
            return kind
    return "告訴"


def answer(messages, kind=None):
    """假的回覆原文（JSON 字串）：kind 沒給就照 kind_of。"""
    return json.dumps({"reason": "（測試）", "kind": kind or kind_of(said_of(messages))}, ensure_ascii=False)
