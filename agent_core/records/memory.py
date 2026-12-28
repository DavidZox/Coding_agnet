"""使用者請它記住的事（框架討論紀錄第一百一十三、一百一十四次；使用者 2026-12-28：「記得這個功能我建議先做成一個介面上的按鈕，讓我主動觸發他記憶，
我會寫一段話，讓他幫我進行結構化的撰寫」「先不讓他自己有記憶的理解」）。對話裡說「記住…」不會記（第一關不認、程式不看字）；人按「記住」才記——
另外叫的那一次 AI 看整段對話、說人寫的那一段裡指著對話的字指的是什麼，程式照它說的換字（agent_core/main_session/remember.py），這裡只管存、拿、寫成給人與 AI 看的那一句：
- 一件存：要記的事（what：人寫的原話，指著對話的字由程式照 AI 說的換成對話裡的字；核對沒過或叫不到模型時就是人寫的原話）、人寫的原話（said，一字不改）、引用的句子（quote：原始紀錄的那幾句，
  程式照編號抄的原文）、說到哪些東西（about：名單上查到的）、怎麼來的（how：AI 補了指的是什麼（換了什麼）、AI 看過沒有要換的，或存原話與為什麼）、時間。以前讓 26b 自己改寫成「種類 | 描述 | 結論」：
  說「我會記住」卻沒有存、把「急件」弄丟、加上人沒說的話（設計筆記 2.270），所以原話一起存、人看過才存。
- 取代（第一百一十四次，使用者 12-29 定「衝突時你勾取代」）：存的時候程式列出可能要取代的舊的（replaceable），不先勾；人勾了才取代——舊的留著，記下被哪一件取代
  （replaced_by）與時間（replaced_at），之後不附在答案下面、不給 AI 看；「記住的事」那一頁照樣列、標被取代，也可以拿掉。種類、到期日還沒做（待辦 #216、#217）。
- 說到東西的，之後說到同一個東西由程式把那一句附在答案下面（memory_note）——放進 AI 的上下文它有時看到了也不用（參考資料 R110），也會把不相關的問題帶偏。
- 沒說到任何東西的（例：以後都先講結論）每一次都給 AI 看（memory_always：prompt.load_long_term_memory、照領域手冊回答的那一則）。
存在 logs/<MEMORY_NAME>：只在這台、不進 git；網頁「記住的事」那一頁看、拿掉；之後跟一句話一份（cases.py）一起交給強的模型整理成手冊或知識拓樸（待辦 #146）。"""
import json
import os
import time

from ..common.config import MEMORY_NAME
from ..common.settings import logs_path

FIELDS = {"id", "at", "what", "said", "quote", "about", "how"}      # 一件要有的欄位（memory_add 寫的）


def when(at):
    """什麼時候（存的、被取代的；at 是時間）：月-日 時:分。"""
    return time.strftime("%m-%d %H:%M", time.localtime(at))


def told(items):
    """這幾件寫成附在答案下面的那一句；沒有是空的。"""
    return "你請我記住的：" + "；".join(line(x) for x in items) + "。" if items else ""


def scope(item):
    """之後什麼時候用得到（程式照說到的東西定）。"""
    what = "、".join(dict.fromkeys(a["name"] for a in item["about"]))
    return f"之後說到 {what}，會附在答案下面。" if what else "之後每一次回答都會先看它。"


def kept(item):
    """存好了的那一句：存的是哪一件、之後什麼時候看得到。"""
    return f"記住了：「{item['what']}」。" + scope(item)


def line(item):
    """一件寫成一句：「要記的事」（什麼時候存的）。"""
    return f"「{item['what']}」（{when(item['at'])} 記的）"


def replaceable(items, about):
    """存一件新的時可能要取代的舊的（程式列、不先勾，人勾了才取代：memory_add 的 replace）：還沒被取代的裡面，說到同一個東西的（照那是哪一個東西：domain、key，
    不照字）；新的這一件沒說到東西時，是其他沒說到東西的那幾件。"""
    keys = {(a["domain"], a["key"]) for a in about}
    return [x for x in items if not x.get("replaced_by") and (keys & {(a["domain"], a["key"]) for a in x["about"]} if keys else not x["about"])]


class MemoryMixin:
    _memory_said = ""           # 回合做完時程式要附在答案下面的那一句：這一句說到的東西使用者請它記住過什麼（第一關設）

    def memory_path(self):
        return logs_path(self.script_dir, MEMORY_NAME)

    def memory_items(self):
        """記住的每一件，舊的在前：{id, at, what, said, quote: [{n, text}], about: [{domain, key, name}]（說到哪些東西）, how}，被取代的多 replaced_by、replaced_at；
        還沒有是空的；檔案讀不懂丟 ValueError（照實說，不當成沒有、也不蓋掉）。"""
        try:
            with open(self.memory_path(), encoding="utf-8") as f:
                items = list(json.load(f)["items"])
            bad = next((f"第 {k} 件少了 {'、'.join(sorted(FIELDS - set(x)))}" for k, x in enumerate(items, 1) if FIELDS - set(x)), "")
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError) as e:
            bad = str(e)
        if bad:                 # 讀不懂、格式是舊的（第一百一十四次之前存的）：照實說，不當成沒有、也不蓋掉
            raise ValueError(f"記住的事讀不懂（{self.memory_path()}：{bad}）；把它改名或刪掉，就能重新記")
        return items

    def memory_read(self):
        """記住的每一件；讀不懂的放進通知、當成沒有（不蓋掉那一份）。不要在拿著對話的 lock 時叫（通知要拿另一把）。"""
        try:
            return self.memory_items()
        except ValueError as e:
            with self._compress_state_lock:
                self._notices.append(f"⚠️ {e}")
            return []

    def _memory_write(self, items):
        path = self.memory_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"schema": 2, "items": items}, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)

    def memory_add(self, what, said, quote=(), about=(), how="", replace=()):
        """存一件（人按了「存」；remember.py）→ 存下來的那一件。要記的事一樣的換成這一次的；replace：人勾了要取代的那幾件的編號（舊的留著，記下被這一件取代、
        什麼時候；已經被取代的不再改）。"""
        items, now = self.memory_items(), time.time()
        jid, n = time.strftime("%Y%m%d_%H%M%S", time.localtime(now)), 2
        while any(x["id"] == jid for x in items):
            jid, n = f"{jid[:15]}_{n}", n + 1
        item = {"id": jid, "at": now, "what": what, "said": said, "quote": list(quote), "about": list(about), "how": how}
        items = [x for x in items if x["what"] != what]
        for x in items:
            if x["id"] in replace and not x.get("replaced_by"):
                x.update(replaced_by=jid, replaced_at=now)
        self._memory_write(items + [item])
        return item

    def memory_drop(self, ids):
        """拿掉這幾件 → 拿掉的那幾件。"""
        items = self.memory_items()
        gone = [x for x in items if x["id"] in ids]
        if gone:
            self._memory_write([x for x in items if x["id"] not in ids])
        return gone

    def memory_about(self, hits):
        """說到同一個東西的那幾件（被取代的不算），舊的在前（hits：這一句先查到的名字；照那是哪一個東西對，不照字：<站名> 跟 <號碼> 號點是同一個）。每一句都讀一次：
        讀不懂的照實放進通知（沒說到東西的那幾件在 system prompt 裡，那裡不能寫通知：memory_always）。"""
        keys = {(d, h["key"]) for d, hs in hits.items() for h in hs}
        return [x for x in self.memory_read() if not x.get("replaced_by") and keys & {(a["domain"], a["key"]) for a in x["about"]}]

    def memory_always(self):
        """沒說到任何東西的那幾件（被取代的不算）：每一次都給 AI 看的。讀不懂的當成沒有（這裡可能拿著對話的 lock，不寫通知；說到東西時 memory_about 照實說）。"""
        try:
            return [x for x in self.memory_items() if not x["about"] and not x.get("replaced_by")]
        except ValueError:
            return []

    def memory_note(self):
        """回合做完：附在答案下面的那一句；沒有是空的。拿一次就清掉。"""
        text, self._memory_said = self._memory_said, ""
        return text
