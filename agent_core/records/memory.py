"""使用者請它記住的事（對話手冊〈記住一件事〉；使用者 2026-12-23：「先做成使用者可以叫AI記住使用者希望他記住的事情，這點可以用手冊去處理…以後他應該也是本機留存」）。
AI 只認出這一句是要記住（第一關挑那一種）；存什麼、什麼時候拿出來都是程式：
- 存人說的那一句，一字不改（memory_keep）。以前由 AI 寫成「種類 | 描述 | 結論」：26b 說「我會記住」卻沒有存、把「急件」弄丟、加上人沒說的話（設計筆記 2.270）。
- 說到哪些東西（第一關先查到的名字：車、工作包、站、容器…）記在旁邊；之後說到同一個東西，程式把那一句附在答案下面（memory_note）——放進 AI 的上下文它有時看到了也不用
  （參考資料 R110），也會把不相關的問題帶偏。
- 沒說到任何東西的（例：以後都先講結論）每一次都給 AI 看（memory_always：prompt.load_long_term_memory、照領域手冊回答的那一則）。
- 指著前面說的（「這個記下來」；哪幾個字算是手冊寫的）：那時候在說什麼跟著一起拿出來。每一筆都存著那時候的前後文（before）。
存在 logs/<MEMORY_NAME>：只在這台、不進 git；之後跟一句話一份（cases.py）一起交給強的模型整理成手冊或知識拓樸（待辦 #146）。"""
import json
import os
import time

from ..common.config import MEMORY_BEFORE_CHARS, MEMORY_NAME
from ..common.settings import logs_path


def when(item):
    """這一件是什麼時候說的：月-日 時:分。"""
    return time.strftime("%m-%d %H:%M", time.localtime(item["at"]))


def told(items):
    """這幾件寫成附在答案下面的那一句；沒有是空的。"""
    return "你請我記住的：" + "；".join(line(x) for x in items) + "。" if items else ""


def kept(item):
    """記住了的那一句：存的是哪一句、之後什麼時候看得到。"""
    what = "、".join(dict.fromkeys(a["name"] for a in item["about"]))
    return f"記住了：「{item['said']}」。" + (f"之後說到 {what}，會附在答案下面。" if what else "之後每一次回答都會先看它。")


def line(item):
    """一件寫成一句：「人說的原話」（什麼時候說的；指著前面的再寫那時候在說什麼）。"""
    before = f"；那時候在說：{'／'.join(item['before'])}" if item["points"] and item["before"] else ""
    return f"「{item['said']}」（{when(item)} 說的{before}）"


class MemoryMixin:
    _memory_said = ""           # 回合做完時程式要附在答案下面的那一句：這一句說到的東西使用者請它記住過什麼，或這一句順便記住了什麼（第一關設）

    def memory_path(self):
        return logs_path(self.script_dir, MEMORY_NAME)

    def memory_items(self):
        """記住的每一件，舊的在前：{id, at, said, about: [{domain, key, name}]（說到哪些東西）, before: [那時候在說的每一行], points: 是不是指著前面說的}；
        還沒有是空的；檔案讀不懂丟 ValueError（照實說，不當成沒有、也不蓋掉）。"""
        try:
            with open(self.memory_path(), encoding="utf-8") as f:
                return list(json.load(f)["items"])
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ValueError(f"記住的事讀不懂（{self.memory_path()}：{e}）；把它改名或刪掉，就能重新記") from None

    def _memory_write(self, items):
        path = self.memory_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "items": items}, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)

    def memory_keep(self, said, hits, before=(), points=False):
        """記住這一句（一字不改）→ 存下來的那一件。hits：第一關先查到的名字（{領域: [{name, key}]}）；同一句已經記過的換成這一次的。"""
        items, now = self.memory_items(), time.time()
        jid, n = time.strftime("%Y%m%d_%H%M%S", time.localtime(now)), 2
        while any(x["id"] == jid for x in items):
            jid, n = f"{jid[:15]}_{n}", n + 1
        item = {"id": jid, "at": now, "said": said, "about": [{"domain": d, "key": h["key"], "name": h["name"]} for d, hs in hits.items() for h in hs],
                "before": [x if len(x) <= MEMORY_BEFORE_CHARS else x[:MEMORY_BEFORE_CHARS - 1] + "…" for x in before], "points": points}
        self._memory_write([x for x in items if x["said"] != said] + [item])
        return item

    def memory_drop(self, ids):
        """拿掉這幾件 → 拿掉的那幾件。"""
        items = self.memory_items()
        gone = [x for x in items if x["id"] in ids]
        if gone:
            self._memory_write([x for x in items if x["id"] not in ids])
        return gone

    def memory_about(self, hits):
        """說到同一個東西的那幾件，舊的在前（hits：這一句先查到的名字；照那是哪一個東西對，不照字：<站名> 跟 <號碼> 號點是同一個）。"""
        keys = {(d, h["key"]) for d, hs in hits.items() for h in hs}
        return [x for x in self.memory_items() if keys & {(a["domain"], a["key"]) for a in x["about"]}] if keys else []

    def memory_always(self):
        """沒說到任何東西的那幾件：每一次都給 AI 看的。讀不懂的當成沒有（第一關已經照實說了）。"""
        try:
            return [x for x in self.memory_items() if not x["about"]]
        except ValueError:
            return []

    def memory_note(self):
        """回合做完：附在答案下面的那一句；沒有是空的。拿一次就清掉。"""
        text, self._memory_said = self._memory_said, ""
        return text
