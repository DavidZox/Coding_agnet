"""模型的硬限制（框架討論紀錄第 3 節第 23 步、第 2 節〈硬限制第二輪（定案）〉；設計筆記 2.122）：照模型分，看到超出這個模型界線的訊號就停下來問使用者。
訊號只用程式算得出來、同一句話每次都一樣的東西（使用者的話、用完步數），不看模型在執行時的選擇——照選擇擋，同一題有時擋、有時不擋，結果還是會晃。
哪個模型有哪幾條寫在 config.MODEL_LIMITS：
- multi_file_count：使用者要的是好幾個檔案裡的數量——要各檔的數（「各幾個／各幾次／各幾行」），或在檔案、目錄裡數（「有幾個測試檔」加上檔案的字）；
  只問一個數的（「容器裡有幾個 node」「總共有幾個 topic」）不算，工具會算好那一個數。交辦時不開領域 session，先問使用者（orchestrator.run_task）。
- cap_ask：領域 session 用完技能或輪數的上限、還沒回報過：不請它照做到的回報（domain_session._cap_report），照做到的收尾；主 session 照實說做到哪裡、
  請使用者縮小範圍或拆開，同一回合不再交辦。"""
import re

from ..common.config import MODEL_LIMITS

_EACH = re.compile(r"各\s*(有\s*)?幾")
_HOWMANY = re.compile(r"(總共|一共|共有|合計)(有)?\s*幾|有幾(個|次|份|筆|處|項)")
_FILES = re.compile(r"檔|\.(py|md|cpp|hpp|h|yaml|yml|launch|xml)\b|資料夾|目錄")


def applies(model, name):
    """這個模型有沒有這一條限制。"""
    return name in MODEL_LIMITS.get(model or "", ())


def multi_file_count(text):
    """使用者的話要的是不是好幾個檔案裡的數量（各檔的數，或在檔案、目錄裡數）。"""
    text = text or ""
    return bool(_EACH.search(text) or (_HOWMANY.search(text) and _FILES.search(text)))
