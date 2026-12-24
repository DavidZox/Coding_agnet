"""使用者改過的設定。跟調度系統的「系統參數」一樣分兩層：出廠預設寫在程式裡（config.py，值的旁邊有為什麼），改過的只存在 logs/settings.json——
換版本時留著，換主機時帶著這一個檔就好。網頁的「模型」「系統參數」兩頁改的是這一份（web_app/params.py）。

程式開始的時候（web_console.py、Agent_Runner.py）先 load()：存的值放進環境變數。config.py、技能的腳本、Ollama 的套件本來就從環境變數讀，不用另外
教它們。先後：網頁上改的 → 啟動時給的環境變數 → 出廠預設。測試與評測直接 import 程式、不經過這兩個入口：不讀也不寫這一份，量到的是出廠預設。"""
import json
import os
import time

LOGS_DIRNAME = "logs"   # harness 自己的紀錄與記憶放在 harness 根目錄底下的這個資料夾；程式只有這裡寫這個名字（待辦 #151，完整性檢查擋），換名字改這裡與 .gitignore


def logs_path(root, *parts):
    """<root>/<LOGS_DIRNAME>/<parts…>：root 是那一份 harness 的根目錄（評測的複本各有自己的一份）。寫在這裡、不寫在 config.py：
    這個模組要在 config 之前載入（上面說的先後），不能反過來 import config。"""
    return os.path.join(root, LOGS_DIRNAME, *parts)


PATH = logs_path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "settings.json")   # 專案的根是 agent_core/common/ 往上兩層
_file = None                    # load() 之後才有：沒有經過入口的（測試、評測）不讀也不寫
START_ENV = dict(os.environ)    # 啟動時給的環境變數（還沒放進改過的）：重新啟動用這一份，恢復成預設的才不會留著舊的值（web_app/server.restart）


def read():
    """改過的：{鍵: {"value": 字串, "at": 什麼時候改的}}；還沒改過是空的；檔案讀不懂丟 ValueError（照實說，不當成沒改過）。"""
    if not _file:
        return {}
    try:
        with open(_file, encoding="utf-8") as f:
            return dict(json.load(f)["values"])
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ValueError(f"設定檔 {_file} 讀不懂（{e}）；把它改名或刪掉，就能重新存") from None


def load(path=PATH):
    """程式的入口叫一次：改過的放進環境變數；回傳要跟使用者說的（讀不懂時：這一次照沒改過的來），沒有是 None。"""
    global _file
    _file = path
    try:
        os.environ.update({key: v["value"] for key, v in read().items()})
    except ValueError as e:
        return f"⚠️ {e}。這一次照出廠預設"
    return None


def save(changes):
    """{鍵: 字串；None＝恢復成預設（從這一份拿掉）} 寫回去；其他改過的不動。"""
    if not _file:
        return
    values, now = read(), time.strftime("%Y-%m-%d %H:%M:%S")
    for key, value in changes.items():
        if value is None:
            values.pop(key, None)
        else:
            values[key] = {"value": value, "at": now}
    os.makedirs(os.path.dirname(_file), exist_ok=True)
    tmp = _file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "values": values}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _file)
