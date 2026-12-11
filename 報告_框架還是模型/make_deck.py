"""產生簡報「框架還是模型.pptx」。

    ~/report_venv/bin/python make_deck.py                      # 在這個資料夾裡跑，寫出 框架還是模型.pptx
    ~/report_venv/bin/python preview.py 框架還是模型.pptx <圖的資料夾>   # 畫成圖片、列出可能超出框的字（約略）

文字都在 CONTENT 這一段（之後改內容只改這裡）；模型的數字從 data.json 讀（collect.py 從評測結果算出來）。
版面的函式在後面：標題、卡片、表、圖都是同一套位置與字級，新增一頁照 slide_* 的寫法加一個函式、放進 SLIDES。
字型用微軟正黑體（Windows 的 Office 都有）；這台沒有的話，畫圖檢查時用 Noto Sans CJK TC 代替（中文字寬一樣）。
"""
import json
import os

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "框架還是模型.pptx")
DATA = json.load(open(os.path.join(HERE, "data.json"), encoding="utf-8"))

# ================================================================ 內容（改字改這裡）
DATE = "2026-12-11"
FOOTER = "框架還是模型 · 旁觀模式的演練 · " + DATE
GPU = {"gemma4:26b": "約 20 GB", "qwen3.6:27b": "約 21 GB", "gemma4:31b": "約 24 GB"}   # 跑的時候 nvidia-smi 看到的（num_ctx 32768）
ACTIVE = {"gemma4:26b": "約 3.8B", "qwen3.6:27b": "27B", "gemma4:31b": "31B"}           # 每寫一個字動用的大小
SHORT = {"gemma4:26b": "26b", "qwen3.6:27b": "qwen 27b", "gemma4:31b": "31b"}          # 窄的欄位用的短名字
# 31b 的完整評測（找檔案、程式分析、維運、主對話、第 1 級修正、提煉；跟 26b 的基準比）：結論頁與限制頁各用一句
FULL_EVAL = "31b 的完整評測：找檔案與程式分析比 26b 好（71 對 69/75），但維運有 2 個情境常錯、提煉少 2 個；每件慢 2–2.8 倍、顯示卡要 24 GB。"
FULL_EVAL_SHORT = "完整評測：維運 2 個情境常錯（複製放錯層、讀錯值）、提煉少 2 個"

CONTENT = {
    "title": {
        "kicker": "Coding_agnet · 第 28 步 · 旁觀模式",
        "title": "卡住的是框架，還是模型？",
        "sub": "同一套流程、同一批演練資料，只換模型：gemma4:26b、qwen3.6:27b、gemma4:31b",
        "foot": DATE + " · 測試報告",
        "notes": "這份報告回答一個問題：旁觀模式的 AI 在「手冊沒查到原因」的事件一直只對 4/15，是我們的框架管太多，還是模型不夠大。"
                 "做法是程式、手冊、資料都不動，只換模型。右邊三根柱子就是結果：手冊沒查到原因的 15 次裡說對幾次。",
    },
    "summary": {
        "title": "結論：已知的靠手冊全對，未知的卡在模型大小",
        "cards": [
            ("{base_open} → {best_open}", "未知的事件：15 次說對幾次",
             "同一套流程，只把 gemma4:26b 換成 gemma4:31b（Google）。開跑前寫好的門檻是 8。"),
            ("15/15", "已知的事件：三個模型都全對",
             "原因改由程式照手冊說（AI 只寫建議），B2 不會再被讀反；連 8 GB 設備用的 e4b 也全對。"),
            ("看模型", "不先列方向（兩種做法）",
             "26b 從 4 變 8～9、31b 從 11 變 9：AI 很會猜（對的原因在猜測裡 11～12/15），卡在查證與往下一層。"),
        ],
        "foot": "{full_eval}",
        "notes": "三個重點。第一，同一套流程只換模型，手冊沒查到原因的從 4/15 變 11/15，過了開跑前寫好的門檻；26b 每個字只動用約 3.8B，"
                 "31b 每個字都用上 31B。第二，手冊查到原因的改成程式照手冊說，三個模型都 15/15。第三，不先列方向對不同模型效果相反；"
                 "方向只留猜測、由程式查證也量了：猜得到，卡在查證與往下一層，所以預設照舊、留著當開關。",
    },
    "method": {
        "title": "測了什麼、怎麼測",
        "flow": ["系統推來一件事", "手冊查得到原因？", "已知：照手冊回答", "未知：AI 想方向、去查、下結論"],
        "flow_yes": "查得到", "flow_no": "查不到",
        "setup_title": "怎麼測",
        "setup": [
            "資料：演練第二輪的兩班（各約 40 分鐘、5 台車），共 10 件事——已知 5 件、未知 5 件（1 件是保留組）",
            "每個模型每件跑 3 次，共 30 個回答",
            "程式、手冊、資料都不動，只換模型；思考模式關、溫度 0.2",
            "開跑前先寫好門檻：未知 ≥ 8/15、已知 ≥ 11/15 才算有效",
            "判法：Claude 逐件判原因對、部分對、錯；自動評分對照（一致 {agree_min}–{agree_max}/30）",
        ],
        "notes": "旁觀模式是系統推來一件事，AI 要說出原因和處理建議。手冊查得到原因的，AI 照手冊說；查不到的，AI 要自己想方向去查。"
                 "這次只換模型，其他全部不動，門檻在跑之前就寫進框架討論紀錄第 5 節。",
    },
    "results": {
        "title": "結果：只換模型，未知的從 {base_open}/15 到 {best_open}/15",
        "chart_title": "手冊沒查到原因的：15 次說對幾次",
        "rows": ["已知（手冊查到原因）", "跑一次 10 件", "每件秒數（已知／未知）", "顯示卡", "每個字動用"],
        "foot": "門檻：未知 ≥ 8/15、已知 ≥ 11/15。如果模型其實跟 26b 一樣（約 27%），15 次對 11 次以上的機會約萬分之二。",
        "notes": "左邊是主要的結果。右邊是代價：31b 比 26b 慢，但比 qwen 快；顯示卡要約 24 GB，這台加上 Isaac Sim 剛好放得下。"
                 "已知的那一塊三個模型都差不多，因為原因是手冊查的，AI 只是轉述。",
    },
    "events": {
        "title": "每一件：大模型補上了，兩件三個都還錯",
        "head": ["事件", ""],
        "legend": "○ 對　△ 部分對　× 錯或查不到（各 3 次）",
        "callouts": [
            ("B2 confirm 沒送到（已知）",
             "手冊已經查到原因；AI 卻把「調度端送出 confirm」讀成「tb1 收到 confirm」，結論跟手冊相反。",
             "要解：原因由程式照手冊說，AI 不能推翻"),
            ("B5 充電站被占（未知）",
             "每一次都猜到「充電站被別台占著」；查的時候不知道哪幾站是充電站，把對的猜測否掉。",
             "只留猜測：6 次都猜到，31b 答對 1 次；證據常掛在別的猜測下"),
        ],
        "notes": "大模型把 A3、A4、B4 這種要多看一步的補上了。B2 和 B5 三個模型都錯，錯法也一樣：B2 是推翻手冊已經知道的，"
                 "B5 是猜到了卻查證失敗。這兩件正好對到下一步要做的兩個設計。",
    },
    "variants": {
        "title": "三個改法：已知照手冊說都有效，未知的看模型",
        "cols": ["模型", "現在的做法", "已知照手冊說", "再加上自由查看", "改成只留猜測"],
        "rows": [("gemma4:26b", "26b", None, "26b_KF", "26b_G"), ("gemma4:31b", "31b", "31b_K", "31b_KF", "31b_G"),
                 ("gemma4:e4b", None, "e4b_K", "e4b_KF", None)],
        "none": "（沒量）",
        "callouts": [
            ("已知照手冊說：三個模型都 15/15",
             "原因由程式照手冊寫（那一節的說明＋這一次對上的做法），AI 只寫處理建議。B2 的原因變成「confirm 沒有送到」，AI 的建議也照著說。"),
            ("不列方向：26b 變好、31b 變差",
             "26b 拿掉「去哪查」從 4 到 8～9；31b 靠方向的「往下一層」才去看 tb1 的紀錄（B3），拿掉就沒看。只留猜測時對的原因在猜測裡 11～12/15，"
             "說對 9/15——卡在查證。都快很多。"),
        ],
        "notes": "表裡每一格是手冊查到原因的與沒查到原因的各 15 次說對幾次，加上跑一次 10 件要幾分鐘。已知照手冊說對三個模型都有效；"
                 "自由查看與只留猜測的效果看模型：26b 變好、31b 變差、e4b 怎樣都查不出來。只留猜測 AI 很會猜，錯在拿證據判斷與往下一層。",
    },
    "small": {
        "title": "8 GB 設備（e4b）做得到哪些",
        "head": ["功能", "e4b（8 GB）", "26b（參考）"],
        "rows": [
            ("推來的事件：手冊查得到原因", "e4b_K:known", "26b_KF:known"),
            ("推來的事件：手冊查不到原因", "e4b_KF:open", "26b_KF:open"),
            ("找檔案、程式分析（真實專案，主要組）", "44/75", "69/75"),
            ("主對話（11 個情境）", "56/60", "—"),
            ("第 1 級修正（主要組）", "27/27", "27/27"),
            ("顯示卡（num_ctx 32768）", "約 5.9 GB", "約 20 GB"),
        ],
        "can_title": "可以交給 8 GB 設備的",
        "can": ["手冊查得到原因的事件：原因程式說、e4b 寫建議", "主對話、簡單的找檔案與程式問題", "照固定步驟的低階執行（第 1 級修正）"],
        "cannot_title": "不要交給它的",
        "cannot": ["手冊查不到原因的事件：直接交給值班的人或大模型，不讓它猜", "要跨好幾個檔案追的程式分析"],
        "foot": "e4b 的真實專案、主對話、第 1 級修正是上一次階段結束（2026-12-08）的基準；演練裡 e4b 常想連即時的系統（演練沒有連），實際上線時要再量。",
        "notes": "8 GB 設備用 e4b：手冊查得到原因的事件，原因由程式說，e4b 寫的建議也對，15/15；手冊查不到原因的幾乎做不到。"
                 "主對話與簡單的找檔案還可以，要自己追好幾步的就不行。",
    },
    "outside": {
        "title": "外面的觀察：找原因對所有 AI 都難",
        "left_title": "業界：Gemma 4 用在自己一步步做的 AI",
        "left": [
            "Ollama：有人回報 Gemma 4 一呼叫工具就整個當掉",
            "OpenCode：RTX 5090 上跑 Gemma 4 26B／31B，一用工具就一直重複",
            "EPAM 實測：本機的 Gemma 寫程式會當掉，26b 兩次都 0 分",
            "Google 自己的數字：31B 跟 26B 在呼叫工具的測驗只差約 1 分（86.4 對 85.5）",
            "比較文章：自己一步步做的工作多推薦 Qwen；Gemma 26B 的優點是快、省顯示卡",
        ],
        "right_title": "學界：讓 AI 當值班工程師找原因",
        "right": [
            "ORCA-bench：最好的 AI 中等題 25.3%、難題 10%；大模型也只在三成左右，7–40% 的答案編出不存在的原因",
            "OpenRCA：完全答對只有 3.9–12.5%",
            "Free to Look：程式規定每一步看什麼的 16–53%，讓 AI 自己翻的 65–77%——規定好的查法常漏掉關鍵那一筆",
            "Anthropic：步驟能事先寫好的照流程，事先不知道步驟的才讓 AI 自己走",
        ],
        "foot": "對到我們：26b 未知的說對約 25%，在學界的範圍裡；手冊做好的已知那一塊一直穩。",
        "notes": "別人也遇到 Gemma 4 在多步驟工作上不穩，我們的程式用固定格式讓 AI 填空、關掉思考模式，避開了大部分當掉和重複。"
                 "學界的測驗說明找原因本來就難；Free to Look 那篇的發現，跟我們 B5 被指定去錯的檔案查一模一樣。來源在最後一頁。",
    },
    "analysis": {
        "title": "分析：框架讓已知的穩，模型決定未知的上限",
        "evidence_title": "我們自己的兩組數字",
        "evidence": [
            ("e4b → 26b（12 月 8 日）", ["手冊做好的 29/30 → 30/30", "要 AI 自己查的 19/30 → 27/30", "沒看過的題目 11/30 → 25/30"]),
            ("26b → 31b（12 月 11 日）", ["已知 {k0} → {k2}", "未知 {o0} → {o2}"]),
        ],
        "evidence_foot": "程式做好的地方，模型大小幾乎沒差；要 AI 自己查的地方，模型大一級就差很多。",
        "cards": [
            ("框架有用的地方", "手冊把已知的原因先查好、程式照手冊說：三個模型都 15/15，連 e4b 也是。"),
            ("方向的兩半", "猜測有用（31b 猜 tb1 被推車擋，才去看 tb1 的紀錄）；規定去哪查會帶錯（B5）。26b 自己猜的常追到雜訊。"),
            ("只留猜測量完：猜是強項、查證是弱點", "對的原因在猜測裡 26b 12/15、31b 11/15，說對都是 9/15；B5 的證據掛錯猜測、B3 沒有往下一層。"),
        ],
        "notes": "結論分兩半。已知的那一塊，框架（手冊）是穩定的來源，模型大小影響很小。未知的那一塊，模型大小決定上限；"
                 "框架指定去哪查會限制 AI（26b 拿掉之後變好），可是往下一層的追問對 31b 有用；只留猜測證明 AI 很會猜，難在查證。",
    },
    "next": {
        "title": "代價、限制與下一步",
        "left_title": "代價與限制",
        "left": [
            "31b 慢：演練每件 1.3–2 倍，找檔案、維運這些評測 2–2.8 倍",
            "顯示卡約 24 GB；這台加上 Isaac Sim 用到約 30/32 GB",
            "只測了 10 件 × 3 次，資料是模擬的一段班",
            "判法：A2 有 5 次沒提「被取消」我判對（已知照手冊說之後不影響）",
            "{full_eval_short}",
        ],
        "right_title": "下一步",
        "right": [
            ("主要模型", "先留 26b；31b 看放在哪裡用（例如手冊查不到原因的事件）"),
            ("已知照手冊說", "三個模型都有效：已放進專案"),
            ("自由查看", "放進專案當開關（預設關）；26b 用它比較好、31b 不要"),
            ("只留猜測", "量完：26b、31b 都 9/15，留著當開關；改法在待辦 #72"),
            ("8 GB 設備", "e4b 只做手冊查得到的；查不到的交給值班的人"),
        ],
        "notes": "換模型不是免費的：慢、吃顯示卡，而且這次只測了 10 件。完整評測確認過了，主要模型先留 26b。"
                 "只留猜測量完：AI 很會猜，難在查證與往下一層；預設照舊，改法先記在待辦。",
    },
    "sources": {
        "title": "資料來源",
        "groups": [
            ("我們自己的紀錄（專案裡）", [
                ("設計筆記 2.181、2.190–2.196（doc/設計筆記與已知限制.md）", None),
                ("框架討論紀錄第 4、5 節（docs/框架討論紀錄.md）", None),
                ("這個資料夾的 data.json（collect.py 從評測結果算出）", None),
            ]),
            ("業界", [
                ("Ollama issue #17568：Gemma4 crashes on tool calling", "https://github.com/ollama/ollama/issues/17568"),
                ("OpenCode issue #21034：gemma-4-26b / 31b tool loops", "https://github.com/anomalyco/opencode/issues/21034"),
                ("EPAM：Qwen vs Gemma local coding agent test", "https://www.epam.com/insights/ai/blogs/qwen-vs-gemma-local-llm-coding-agent-test"),
                ("Google DeepMind：Gemma 4", "https://deepmind.google/models/gemma/gemma-4/"),
                ("MindStudio：Gemma 4 vs Qwen 3.5", "https://www.mindstudio.ai/blog/gemma-4-vs-qwen-3-5-open-weight-comparison"),
            ]),
            ("學界", [
                ("ORCA-bench（arXiv 2607.28545）", "https://arxiv.org/abs/2607.28545"),
                ("OpenRCA 的結果（arXiv 2602.09937）", "https://arxiv.org/html/2602.09937v2"),
                ("Free to Look, Free to Reason（arXiv 2610.35767）", "https://arxiv.org/abs/2610.35767"),
                ("Anthropic：Building effective agents", "https://www.anthropic.com/engineering/building-effective-agents"),
            ]),
        ],
        "notes": "外部來源都是公開的網頁與論文；我們自己的數字都在專案的文件與這個資料夾的 data.json。",
    },
}

# ================================================================ 版面
FONT = "Microsoft JhengHei"
COLOR = {"ink": "0B0B0B", "ink2": "52514E", "muted": "898781", "hair": "E1E0D9", "card": "F3F3F1", "white": "FFFFFF",
         "dark": "1A1A19", "dark2": "C3C2B7", "accent": "EB6834", "accent_soft": "FCE7DD", "aqua": "1BAF7A", "bar": "B9B7AE"}
W, H, M = 13.333, 7.5, 0.6          # 投影片的寬高、邊界（英吋）
TITLE_Y, TITLE_H, BODY_Y = 0.45, 0.8, 1.5


def rgb(name):
    return RGBColor.from_string(COLOR.get(name, name))


def _font(run, size, color="ink", bold=False):
    f = run.font
    f.name = FONT
    f.size = Pt(size)
    f.bold = bold
    f.color.rgb = rgb(color)
    rpr = run._r.get_or_add_rPr()
    rpr.set("lang", "zh-TW")
    latin = rpr.find(qn("a:latin"))
    prev = latin
    for tag in ("a:ea", "a:cs"):          # 中文字用的字型：緊接在 latin 後面（照 OOXML 的順序）
        el = rpr.find(qn(tag))
        if el is None:
            el = etree.Element(qn(tag))
            prev.addnext(el)
        el.set("typeface", FONT)
        prev = el


def _bullet(p, on):
    ppr = p._p.get_or_add_pPr()
    if on:
        ppr.set("marL", str(Inches(0.22)))
        ppr.set("indent", str(-Inches(0.22)))
        bu = etree.SubElement(ppr, qn("a:buChar"))
        bu.set("char", "•")
    else:
        etree.SubElement(ppr, qn("a:buNone"))


def text(slide, x, y, w, h, paras, size=16, color="ink", bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         bullets=False, after=6, line=None, margin=0.0):
    """paras：每一段是字串，或 [(字, {size, color, bold, link})] 的一串。"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, Inches(margin))
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(after)
        if line:
            p.line_spacing = line
        _bullet(p, bullets)
        for s, opt in ([(para, {})] if isinstance(para, str) else para):
            r = p.add_run()
            r.text = s
            _font(r, opt.get("size", size), opt.get("color", color), opt.get("bold", bold))
            if opt.get("link"):
                r.hyperlink.address = opt["link"]
    return tb


def box(slide, x, y, w, h, fill="card", line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(1)
    else:
        s.line.fill.background()
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.shadow.inherit = False
    return s


def arrow(slide, x1, y1, x2, y2, color="muted"):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(1.75)
    tail = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))
    tail.set("type", "triangle")
    return c


def badge(slide, x, y, d, label, fill="accent", color="white", size=14):
    s = box(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    text(slide, x, y, d, d, [label], size=size, color=color, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, after=0)
    return s


def frame(prs, n, title):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    text(s, M, TITLE_Y, W - 2 * M, TITLE_H, [title], size=30, bold=True, anchor=MSO_ANCHOR.MIDDLE, after=0)
    text(s, M, H - 0.45, 8, 0.3, [FOOTER], size=10, color="muted", after=0)
    text(s, W - M - 1.5, H - 0.45, 1.5, 0.3, [f"{n} / {len(SLIDES)}"], size=10, color="muted", align=PP_ALIGN.RIGHT, after=0)
    return s


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


# ---------------------------------------------------------------- 數字
SETS = DATA["sets"]
COMPARE = ("26b", "qwen27", "31b")              # 換模型的比較（結果、每一件那兩頁）
MODELS = [SETS[k] for k in COMPARE]
BASE, BEST = MODELS[0], max(MODELS, key=lambda m: m["open"][0])
NUM = {"base_open": BASE["open"][0], "best_open": BEST["open"][0],
       "agree_min": min(m["auto_agree"][0] for m in MODELS), "agree_max": max(m["auto_agree"][0] for m in MODELS),
       "k0": f"{BASE['known'][0]}/15", "k2": f"{BEST['known'][0]}/15", "o0": f"{BASE['open'][0]}/15", "o2": f"{BEST['open'][0]}/15",
       "ms0k": BASE["median_seconds"]["known"], "ms0o": BASE["median_seconds"]["open"],
       "ms2k": BEST["median_seconds"]["known"], "ms2o": BEST["median_seconds"]["open"], "full_eval": FULL_EVAL, "full_eval_short": FULL_EVAL_SHORT}


def f(s):
    return s.format(**NUM)


# ---------------------------------------------------------------- 每一頁
def slide_title(prs, n):
    c = CONTENT["title"]
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb("dark")
    text(s, M + 0.1, 1.55, 7.6, 0.4, [c["kicker"]], size=14, color="accent", bold=True)
    text(s, M + 0.1, 2.05, 7.6, 1.0, [c["title"]], size=40, color="white", bold=True, line=1.1)
    text(s, M + 0.1, 3.25, 7.2, 1.1, [c["sub"]], size=17, color="dark2", line=1.2)
    text(s, M + 0.1, 6.35, 6, 0.35, [c["foot"]], size=12, color="muted")
    # 右邊：未知的說對次數（每個模型一根）
    x0, base_y, unit, bw, gap = 8.75, 5.9, 0.27, 0.95, 0.45
    for i, m in enumerate(MODELS):
        v = m["open"][0]
        x = x0 + i * (bw + gap)
        box(s, x, base_y - v * unit, bw, v * unit, fill="accent" if m is BEST else "bar", shape=MSO_SHAPE.RECTANGLE)
        text(s, x - 0.2, base_y - v * unit - 0.5, bw + 0.4, 0.45, [f"{v}/15"], size=18, color="white", bold=True, align=PP_ALIGN.CENTER)
        text(s, x - 0.25, base_y + 0.1, bw + 0.5, 0.35, [m["label"]], size=11, color="dark2", align=PP_ALIGN.CENTER)
    text(s, x0 - 0.25, base_y + 0.5, 3 * bw + 2 * gap + 0.5, 0.35, ["手冊沒查到原因的：15 次說對幾次"], size=11, color="muted",
         align=PP_ALIGN.CENTER)
    notes(s, c["notes"])


def slide_summary(prs, n):
    c = CONTENT["summary"]
    s = frame(prs, n, c["title"])
    cw, gap, y, h = 3.85, 0.3, BODY_Y + 0.15, 3.7
    for i, (big, label, body) in enumerate(c["cards"]):
        x = M + i * (cw + gap)
        box(s, x, y, cw, h)
        text(s, x + 0.3, y + 0.3, cw - 0.6, 1.0, [f(big)], size=36, color="accent", bold=True)
        text(s, x + 0.3, y + 1.35, cw - 0.6, 0.45, [label], size=15, color="ink2", bold=True)
        text(s, x + 0.3, y + 1.95, cw - 0.6, 2.2, [body], size=15, line=1.25)
    text(s, M, y + h + 0.3, W - 2 * M, 0.6, [f(c["foot"])], size=14, color="ink2")
    notes(s, c["notes"])


def slide_method(prs, n):
    c = CONTENT["method"]
    s = frame(prs, n, c["title"])
    fx, fw = M, 4.6
    steps = [(fx, BODY_Y + 0.2, fw, 0.75, c["flow"][0], "card"), (fx, BODY_Y + 1.45, fw, 0.75, c["flow"][1], "card")]
    for x, y, w, h, label, fill in steps:
        box(s, x, y, w, h, fill=fill)
        text(s, x, y, w, h, [label], size=16, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, after=0)
    arrow(s, fx + fw / 2, BODY_Y + 0.95, fx + fw / 2, BODY_Y + 1.43)
    bw, by = 2.15, BODY_Y + 2.95
    box(s, fx, by, bw, 1.35, fill="accent_soft")
    text(s, fx + 0.15, by, bw - 0.3, 1.35, [c["flow"][2]], size=15, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, after=0)
    box(s, fx + fw - bw, by, bw, 1.35, fill="accent_soft")
    text(s, fx + fw - bw + 0.15, by, bw - 0.3, 1.35, [c["flow"][3]], size=15, bold=True, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE, after=0)
    arrow(s, fx + 1.4, BODY_Y + 2.2, fx + bw / 2, by - 0.02)
    arrow(s, fx + fw - 1.4, BODY_Y + 2.2, fx + fw - bw / 2, by - 0.02)
    text(s, fx, BODY_Y + 2.35, 1.3, 0.35, [c["flow_yes"]], size=12, color="muted", after=0)
    text(s, fx + fw - 1.3, BODY_Y + 2.35, 1.3, 0.35, [c["flow_no"]], size=12, color="muted", align=PP_ALIGN.RIGHT, after=0)
    rx = fx + fw + 0.7
    text(s, rx, BODY_Y + 0.1, W - M - rx, 0.45, [c["setup_title"]], size=18, bold=True)
    text(s, rx, BODY_Y + 0.7, W - M - rx, 4.6, [f(x) for x in c["setup"]], size=15, bullets=True, after=10, line=1.2)
    notes(s, c["notes"])


def slide_results(prs, n):
    c = CONTENT["results"]
    s = frame(prs, n, f(c["title"]))
    cx, cy, cw, ch = M, BODY_Y + 0.2, 6.0, 4.6
    text(s, cx, cy, cw, 0.4, [c["chart_title"]], size=15, color="ink2", bold=True)
    cd = CategoryChartData()
    cd.categories = [m["label"] for m in MODELS]
    cd.add_series("說對的次數", [m["open"][0] for m in MODELS])
    chart = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(cx), Inches(cy + 0.45), Inches(cw), Inches(ch - 0.45), cd).chart
    chart.has_legend = False
    chart.has_title = False
    chart.font.name = FONT
    plot = chart.plots[0]
    plot.gap_width = 70
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.size, dl.font.bold, dl.font.color.rgb = Pt(18), True, rgb("ink")
    dl.number_format, dl.number_format_is_linked = '0"/15"', False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    for i, m in enumerate(MODELS):
        pt = plot.series[0].points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb("accent" if m is BEST else "bar")
    va = chart.value_axis
    va.minimum_scale, va.maximum_scale, va.major_unit = 0, 15, 5
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb("hair")
    va.format.line.fill.background()
    va.tick_labels.font.size, va.tick_labels.font.color.rgb = Pt(12), rgb("muted")
    ca = chart.category_axis
    ca.tick_labels.font.size, ca.tick_labels.font.color.rgb = Pt(14), rgb("ink2")
    ca.format.line.color.rgb = rgb("dark2")
    # 右邊：代價的表
    tx, ty, tw = cx + cw + 0.5, cy + 0.45, W - M - (cx + cw + 0.5)
    rows = c["rows"]
    tbl = _table(s, tx, ty, tw, len(rows) + 1, len(MODELS) + 1, first_w=2.3)
    _cell(tbl.cell(0, 0), "", head=True)
    for j, m in enumerate(MODELS):
        _cell(tbl.cell(0, j + 1), SHORT.get(m["model"], m["label"]), head=True, align=PP_ALIGN.CENTER, accent=m is BEST)
    for i, label in enumerate(rows):
        _cell(tbl.cell(i + 1, 0), label, color="ink2")
        for j, m in enumerate(MODELS):
            mins = m["minutes_per_run"]
            val = [f"{m['known'][0]}/15", f"{int(min(mins) + 0.5)}–{int(max(mins) + 0.5)} 分",
                   f"{m['median_seconds']['known']}／{m['median_seconds']['open']}", GPU.get(m["model"], "—"),
                   ACTIVE.get(m["model"], "—")][i]
            _cell(tbl.cell(i + 1, j + 1), val, align=PP_ALIGN.CENTER, accent=m is BEST)
    text(s, tx, cy + ch - 0.85, tw, 0.9, [c["foot"]], size=12, color="muted", line=1.15)
    notes(s, c["notes"])


def _table(slide, x, y, w, rows, cols, first_w, row_h=0.46):
    gf = slide.shapes.add_table(rows, cols, Inches(x), Inches(y), Inches(w), Inches(row_h * rows))
    tpr = gf._element.graphic.graphicData.tbl.tblPr
    tpr.set("firstRow", "0")
    tpr.set("bandRow", "0")
    tbl = gf.table
    tbl.columns[0].width = Inches(first_w)
    for j in range(1, cols):
        tbl.columns[j].width = Inches((w - first_w) / (cols - 1))
    for i in range(rows):
        tbl.rows[i].height = Inches(row_h)
    return tbl


def _cell(cell, s, head=False, align=PP_ALIGN.LEFT, color="ink", accent=False, fill=None, size=13, bold_label=False):
    cell.fill.solid()
    cell.fill.fore_color.rgb = rgb(fill or ("card" if head else "white"))
    cell.margin_left = cell.margin_right = Inches(0.08)
    cell.margin_top = cell.margin_bottom = Inches(0.03)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = cell.text_frame
    tf.word_wrap = True
    for k, line in enumerate(s.split("\n")):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        _font(r, size, "accent" if accent and head else color, bold=head or accent or bold_label)


def slide_events(prs, n):
    c = CONTENT["events"]
    s = frame(prs, n, c["title"])
    kinds = DATA["event_kind"]
    order = [e for e in DATA["events"] if kinds[e] == "known"] + [e for e in DATA["events"] if kinds[e] == "open"]
    tx, ty, tw = M, BODY_Y + 0.1, 7.6
    tbl = _table(s, tx, ty, tw, len(order) + 1, len(MODELS) + 2, first_w=3.6, row_h=0.4)
    tbl.columns[1].width = Inches(0.7)
    rest = (tw - 3.6 - 0.7) / len(MODELS)
    for j in range(len(MODELS)):
        tbl.columns[j + 2].width = Inches(rest)
    head = c["head"] + [SHORT.get(m["model"], m["label"]) for m in MODELS]
    for j, h in enumerate(head):
        _cell(tbl.cell(0, j), h, head=True, align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER, accent=j >= 2 and MODELS[j - 2] is BEST)
    hot = {"B2", "B5"}
    for i, e in enumerate(order):
        fill = "accent_soft" if e in hot else None
        _cell(tbl.cell(i + 1, 0), f"{e} {DATA['events'][e]}", fill=fill, size=12)
        _cell(tbl.cell(i + 1, 1), "已知" if kinds[e] == "known" else "未知", fill=fill, color="ink2", align=PP_ALIGN.CENTER, size=12)
        for j, m in enumerate(MODELS):
            _cell(tbl.cell(i + 1, j + 2), m["events"][e], fill=fill, align=PP_ALIGN.CENTER, size=14)
    text(s, tx, ty + 0.4 * (len(order) + 1) + 0.12, tw, 0.35, [c["legend"]], size=12, color="muted")
    rx, rw = tx + tw + 0.45, W - M - (tx + tw + 0.45)
    y = ty
    for title, body, fix in c["callouts"]:
        box(s, rx, y, rw, 2.35)
        text(s, rx + 0.25, y + 0.18, rw - 0.5, 0.4, [title], size=15, bold=True, color="accent")
        text(s, rx + 0.25, y + 0.62, rw - 0.5, 1.15, [body], size=13, line=1.2, after=0)
        text(s, rx + 0.25, y + 1.8, rw - 0.5, 0.45, [fix], size=13, bold=True, color="ink2", after=0)
        y += 2.55
    notes(s, c["notes"])


def _rng(mins):
    a, b = int(min(mins) + 0.5), int(max(mins) + 0.5)
    return f"{a}" if a == b else f"{a}–{b}"


def slide_variants(prs, n):
    c = CONTENT["variants"]
    s = frame(prs, n, c["title"])
    tx, ty, widths = M, BODY_Y + 0.1, [1.5, 1.6, 1.6, 1.6, 1.6]
    tbl = _table(s, tx, ty, sum(widths), len(c["rows"]) + 1, len(c["cols"]), first_w=widths[0], row_h=1.05)
    tbl.rows[0].height = Inches(0.45)
    for j, h in enumerate(c["cols"]):
        _cell(tbl.cell(0, j), h, head=True, align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER)
    for i, (label, *keys) in enumerate(c["rows"], 1):
        _cell(tbl.cell(i, 0), label, bold_label=True)
        for j, key in enumerate(keys, 1):
            if key is None:
                _cell(tbl.cell(i, j), c["none"], align=PP_ALIGN.CENTER, color="muted")
                continue
            m = SETS[key]
            body = f"已知 {m['known'][0]}/15\n未知 {m['open'][0]}/15\n每次 {_rng(m['minutes_per_run'])} 分"
            _cell(tbl.cell(i, j), body, align=PP_ALIGN.CENTER, fill="accent_soft" if j == 2 else None, size=13)
    text(s, tx, ty + 0.45 + 1.05 * len(c["rows"]) + 0.1, sum(widths), 0.4,
         ["每一格：手冊查到原因的、沒查到原因的各 15 次說對幾次；跑一次 10 件要幾分鐘"], size=11, color="muted")
    rx = tx + sum(widths) + 0.4
    rw, y = W - M - rx, ty
    for title, body in c["callouts"]:
        box(s, rx, y, rw, 2.2)
        text(s, rx + 0.25, y + 0.18, rw - 0.5, 0.45, [title], size=15, bold=True, color="accent")
        text(s, rx + 0.25, y + 0.68, rw - 0.5, 1.45, [body], size=13, line=1.2, after=0)
        y += 2.4
    notes(s, c["notes"])


def slide_small(prs, n):
    c = CONTENT["small"]
    s = frame(prs, n, c["title"])
    tx, ty, widths = M, BODY_Y + 0.1, [4.1, 1.85, 1.85]
    tbl = _table(s, tx, ty, sum(widths), len(c["rows"]) + 1, 3, first_w=widths[0], row_h=0.52)
    for j, h in enumerate(c["head"]):
        _cell(tbl.cell(0, j), h, head=True, align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER, accent=j == 1)

    def val(v):
        if ":" in v and v.split(":")[0] in SETS:
            key, part = v.split(":")
            return f"{SETS[key][part][0]}/15"
        return v
    for i, (label, a, b) in enumerate(c["rows"], 1):
        _cell(tbl.cell(i, 0), label, size=13)
        _cell(tbl.cell(i, 1), val(a), align=PP_ALIGN.CENTER, accent=True, size=13)
        _cell(tbl.cell(i, 2), val(b), align=PP_ALIGN.CENTER, color="ink2", size=13)
    rx = tx + sum(widths) + 0.4
    rw = W - M - rx
    box(s, rx, ty, rw, 2.15, fill="accent_soft")
    text(s, rx + 0.25, ty + 0.15, rw - 0.5, 0.4, [c["can_title"]], size=15, bold=True, color="accent")
    text(s, rx + 0.25, ty + 0.6, rw - 0.5, 1.5, c["can"], size=13, bullets=True, after=4, line=1.15)
    box(s, rx, ty + 2.35, rw, 1.55)
    text(s, rx + 0.25, ty + 2.5, rw - 0.5, 0.4, [c["cannot_title"]], size=15, bold=True, color="ink2")
    text(s, rx + 0.25, ty + 2.95, rw - 0.5, 0.95, c["cannot"], size=13, bullets=True, after=4, line=1.15)
    text(s, M, ty + 0.52 * (len(c["rows"]) + 1) + 0.6, W - 2 * M, 0.7, [c["foot"]], size=11, color="muted", line=1.15)
    notes(s, c["notes"])


def slide_outside(prs, n):
    c = CONTENT["outside"]
    s = frame(prs, n, c["title"])
    cw, gap, y = (W - 2 * M - 0.4) / 2, 0.4, BODY_Y + 0.1
    for i, (head, items, mark) in enumerate(((c["left_title"], c["left"], "業"), (c["right_title"], c["right"], "學"))):
        x = M + i * (cw + gap)
        box(s, x, y, cw, 4.05)
        badge(s, x + 0.25, y + 0.22, 0.5, mark, size=15)
        text(s, x + 0.9, y + 0.22, cw - 1.1, 0.5, [head], size=16, bold=True, anchor=MSO_ANCHOR.MIDDLE, after=0)
        text(s, x + 0.3, y + 0.95, cw - 0.55, 3.5, items, size=13, bullets=True, after=7, line=1.15)
    text(s, M, y + 4.3, W - 2 * M, 0.5, [c["foot"]], size=14, color="ink2", bold=True)
    notes(s, c["notes"])


def slide_analysis(prs, n):
    c = CONTENT["analysis"]
    s = frame(prs, n, c["title"])
    lx, lw, y = M, 5.3, BODY_Y + 0.1
    box(s, lx, y, lw, 4.7)
    text(s, lx + 0.3, y + 0.2, lw - 0.6, 0.45, [c["evidence_title"]], size=16, bold=True)
    yy = y + 0.8
    for head, items in c["evidence"]:
        text(s, lx + 0.3, yy, lw - 0.6, 0.4, [head], size=14, bold=True, color="accent", after=0)
        text(s, lx + 0.3, yy + 0.42, lw - 0.6, 0.35 * len(items) + 0.1, [f(x) for x in items], size=14, bullets=True, after=2)
        yy += 0.42 + 0.35 * len(items) + 0.3
    text(s, lx + 0.3, yy - 0.05, lw - 0.6, 0.75, [c["evidence_foot"]], size=14, bold=True, color="ink2", line=1.2)
    rx, rw = lx + lw + 0.4, W - M - (lx + lw + 0.4)
    ch = 1.45
    for i, (head, body) in enumerate(c["cards"]):
        cy = y + i * (ch + 0.18)
        box(s, rx, cy, rw, ch, fill="white", line="hair")
        badge(s, rx + 0.22, cy + 0.22, 0.45, str(i + 1), size=14)
        text(s, rx + 0.85, cy + 0.17, rw - 1.05, 0.45, [head], size=15, bold=True, anchor=MSO_ANCHOR.MIDDLE, after=0)
        text(s, rx + 0.85, cy + 0.62, rw - 1.05, 0.8, [body], size=13, line=1.15, after=0)
    notes(s, c["notes"])


def slide_next(prs, n):
    c = CONTENT["next"]
    s = frame(prs, n, c["title"])
    lw, y = 5.6, BODY_Y + 0.1
    box(s, M, y, lw, 4.7)
    text(s, M + 0.3, y + 0.2, lw - 0.6, 0.45, [c["left_title"]], size=16, bold=True)
    text(s, M + 0.3, y + 0.8, lw - 0.6, 3.8, [f(x) for x in c["left"]], size=14, bullets=True, after=9, line=1.15)
    rx, rw = M + lw + 0.4, W - M - (M + lw + 0.4)
    text(s, rx, y + 0.2, rw, 0.45, [c["right_title"]], size=16, bold=True)
    for i, (head, body) in enumerate(c["right"]):
        ry = y + 0.8 + i * 0.78
        badge(s, rx, ry + 0.135, 0.45, str(i + 1), fill="accent" if i == 0 else "ink2", size=13)
        text(s, rx + 0.6, ry, rw - 0.6, 0.72, [[(head + "　", {"bold": True}), (body, {"color": "ink2"})]], size=14, line=1.15,
             anchor=MSO_ANCHOR.MIDDLE, after=0)
    notes(s, c["notes"])


def slide_sources(prs, n):
    c = CONTENT["sources"]
    s = frame(prs, n, c["title"])
    y = BODY_Y + 0.05
    for head, items in c["groups"]:
        text(s, M, y, W - 2 * M, 0.38, [head], size=14, bold=True, color="accent", after=0)
        y += 0.4
        paras = [[(label + "　", {}), (url, {"link": url, "color": "muted", "size": 11})] if url else label for label, url in items]
        text(s, M + 0.2, y, W - 2 * M - 0.2, 0.3 * len(items), paras, size=12, bullets=True, after=2)
        y += 0.3 * len(items) + 0.25
    notes(s, c["notes"])


SLIDES = [slide_title, slide_summary, slide_method, slide_results, slide_events, slide_variants, slide_small, slide_outside, slide_analysis,
          slide_next, slide_sources]


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    for n, make in enumerate(SLIDES, 1):
        make(prs, n)
    prs.save(OUT)
    print(f"寫好 {OUT}（{len(SLIDES)} 頁）")


if __name__ == "__main__":
    main()
