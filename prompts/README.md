# prompts/：給模型的文字

harness 送給模型的字都在這裡：改字不用改程式，存檔之後下一次呼叫就生效（看修改時間重讀，不用重新啟動）。讀法在
`agent_core/common/prompt_files.py`；每個檔案給哪一種 session、誰組進 prompt 在下面的表；一句話從頭到尾讀了哪幾份，看〈[harness 系統說明簡報](../docs/harness說明/README.md)〉第 0、1 章。

## 每個檔案給誰

| 檔案 | 給誰 | 程式 |
|---|---|---|
| `AGENT.md` | 主對話的 system prompt（角色、跨領域的做法、執行協議、溝通風格；只屬於一個領域的做法在那個領域 `SKILLS.md` 的〈做法〉，選了那個領域時列在領域 session 的技能清單裡。角色是通用的資訊整合助理：主 session 管對話與存檔回想，不寫哪一個領域的名稱（〈role〉拆乾淨，`evals/integrity/selftest.py` 擋；〈Operations〉一節還沒整理，待辦 #101）；角色那一句的 `{domains}` 由程式照領域清單填「這裡有這幾個領域：…」（`harness/system_prompt.md` 的 `domains_here`，每個領域的標題，後面接那個領域 `SKILLS.md` 的「管的東西」——`domain_things`；〈role〉第二十三次、寫法二）） | `prompt.get_system_prompt` |
| `harness/system_prompt.md` | 主對話 system prompt 裡程式組的部分：工具回傳怎麼進上下文的規則（`context_rules`，接在 AGENT.md 後面）、各節的標題、長期記憶開頭的說明（`memory_guide`：使用者按「記住」存的事怎麼用；第一百一十四次試過在那一節最後加一句「要記請他按記住、不要說記住了」，e4b 一句掉了、說記住了的次數也沒少，拿掉了：設計筆記 2.314）、接回舊摘要時的提醒、「交辦」一節（`tasks`：下面列的領域的事交給領域 session（不在這裡寫領域的名稱）；交辦的寫法——子目標與要回報的項目（每一項附使用者的原話 quote）、不指定領域；依報告回答的 answers、再交辦與次數的上限、Available Skills 列的你自己直接用；每個領域一行 `task_domain`） | `prompt.py`、`orchestrator.py` |
| `harness/domain.md` | 主 session 這一側的交辦：交辦之後程式交回主模型的文字（交辦的報告 `report`、停在確認關卡 `ask_waiting`、使用者回答之後接著做完、取消、依報告回答的說明 `answer_hint`），擋領域的工具與有骨架的技能（`tool_blocked`、`skill_blocked`）、交辦沒過核對的說明（`err_*`；原話不在使用者說過的話裡 `err_quote`）、依報告回答時 answers 沒有通過核對的說明（`answers_fix`、`why_*`，漏了報告的編號與數字 `why_dropped`；`why_*` 也用在領域 session 回報的核對） | `orchestrator.py`、`answers.py`、`domain_session.py` |
| `harness/hear.md` | 網頁上用說的設提醒（2026-12-18，〈st4r2〉）：技能 remind（「/remind …」或領域 session 交給它的原話）、程式對不出是哪一個時機時，AI 從程式列的時機挑一個或說「沒有」（`system`：只看人說的「什麼時候」、先寫一句 reason、系統沒有記的那一刻挑同一包同一個地方最接近的那一步；`user`：人說的話與程式列的時機；`unused`：句子裡的數字清單上每一行都沒用上時，程式在清單後面照實附的一行——`track.Service._unused`，待辦 #197） | `hear.pick`（`agent_core/background/track.py` 叫） |
| `harness/gate.md` | 第一關（〈role〉第三版：主 session 是第一層）：主 session 的 system prompt 裡對話手冊的清單（`handbook`）、動態區的目錄的每一行（`index_*`）、拓樸〈存過的結果〉的每一行（`state_result`）、先查到的名字是什麼（`look`、`look_line`；接在使用者那一句後面）、清單上沒有這個名字（`look_none`）、是哪個領域的手冊的哪一件事（`look_ask`）、又說到另一個領域管的東西時那是哪裡管的（`look_thing`）、pick 對不到或跟 action 對不上再問一次（`again`）、先前的東西沒有時交回重挑（`recheck_*`；重挑不能再挑問先前的）、照載入的那幾行答（`recall_ask`、`answer_*`）、按了領域寫 goal（`goal_*`）、程式寫好的那一則的 thought 與 reply（`program_*`）；程式在對話中間寫的話角色是系統（`protocol.program_message`） | `gate.py` |
| `harness/mood.md` | 句型站（第一百零八次，設計筆記 2.310）：每一句先另外叫一次 AI、不帶對話，從五種挑一種——在問、現在就做、之後叫我、不要、告訴（對使用者是三種大類：疑問句、肯定句、否定句）；`system`：五種的意思、一句有好幾件事看最主要的、照整句的意思不只看字、reason 先寫；`user`：現在幾點與人說的那一句。格式只收五種（`schemas.kind_schema`，叫 AI 的那一段跟對不對站共用：`choose.one`）；字跟第一百零八次小實驗的五種一字不差，提示的版本（兩段字的雜湊）記在第一關那一筆的 `mood_call` | `mood.judge`（`gate._gate_mood` 叫） |
| `harness/agree.md` | 對不對站（第一百一十一次，選項路由第 1 處，設計筆記 2.312）：網頁在等「對嗎？」（設提醒的那一張）、人打的整句又不是對話手冊〈回「對嗎？」〉的字時，另外叫一次 AI、不帶對話，從三種挑一種——對（同意系統問的那一題，沒有再要別的）、不對（不同意、不要系統那樣做，沒有再要別的）、說了別的（不是在回這一題；回了以後還要系統做別的、改成別的樣子；看不出是同意還是不同意）；`system`：三種的意思、照整句的意思不只看字、reason 先寫；`user`：系統問的那一句與人回的那一句；`cancelled`：判成不對、說了別的（整張取消）時系統寫進對話的那一句（角色是系統，之後每一次都看得到）。格式只收三種（`schemas.kind_schema`）；題目在 `evals/agree/sentences.json`（寫這份之前寫好），提示的版本記在第一關那一筆的 `agree_call` | `agree.judge`（`gate._gate_agree` 叫）、`agree.note`（`gate.start_turn`） |
| `harness/memory.md` | 記住（按鈕；第一百一十三、一百一十四次，設計筆記 2.314、2.315）：人在網頁輸入框旁按「記住」（命令列「/記住 <一段話>」）時另外叫一次 AI（不帶主 session 的對話與 system prompt）說人寫的那一段裡指著對話的字指的是什麼（使用者 12-29 定「第二種」）——`system`：要它寫指的是哪幾句的編號與換法（人寫的哪幾個字換成那幾句裡的哪幾個字，各照抄；只有一般的說法與一個例子，不照評測或某一次錯的句子加字）；`user`：程式從原始紀錄列的這段對話從頭到尾（`agent_core/records/transcript.py`；一句一行「第幾句. 誰：原文」，照原始紀錄的編號；還沒有話時是 `none`）與人寫的那一段（一字不改），整段放不下時標題後面接 `cut`（只列了最近幾句、整段幾句）；`again`：回的不能用時再問一次（附程式寫的原因，角色是系統）。AI 只寫這兩樣：要記的事由程式照換法換字做（人寫的其他字一字不改）、引用的句子由程式照編號抄、說到的東西由程式查名單、什麼時候用由程式定；換的字對不上（人寫的話裡沒有、填的那幾句裡沒有、重疊）或換掉了人寫的名字，程式再問一次、還是不行存原話。格式只收列出來的編號與換法（`schemas.memory_schema`：lines、swaps）；題目在 `evals/memory/sentences.json`（寫這份之前寫好） | `remember.py` |
| `harness/tool_use_index.md` | system prompt 尾端的工具使用檢索清單、過去的對話片段、動態區的最新一筆 | `tool_use_index.py` |
| `harness/state_tail.md` | 動態區。主 session 的：目前狀態（`main_state`：工作目錄）、Objective、先前的東西的目錄（`drawers`：對話知識拓樸每一節現在幾行，不給內容；〈role〉第三版）、問先前的答案要打開存過的結果時寫明哪幾筆（`recall_open`）。領域 session 每一輪接的：目前狀態（`agent_state`：工作目錄、容器裡的目錄、目標容器；`workspace_*`：ROS 2 Workspace）、Objective——容器與 ROS 2 是領域的狀態，不給主 session（〈role〉拆乾淨） | `prompt.build_state_tail`、`prompt.build_domain_tail` |
| `harness/direct.md` | 對話框直接叫技能（「/<技能名> <參數>」，〈mc1〉）跑了之後寫進主對話紀錄的那一則 | `direct.py` |
| `harness/tool_results.md` | 每一則工具結果的框架句、使用者捨棄結果的通知、沒有提煉時只給成功／失敗的那一則 | `protocol.tool_result_message`、`turn.py` |
| `harness/skill_docs.md` | 用技能名稱當 action 時，規格前面那句「這一輪只是載入規格、下一輪要做什麼」 | `dispatch.py` |
| `harness/reminders.md` | 程式核對後的提醒：同樣的動作一直失敗、沒動作卻說做了或說要做、空白回覆、寫到長度上限被截斷（`reply_cut`）；截斷的欄位後面接的說明（`cut_mark`）；使用者按了中止時留在對話裡的那一句（`stopped`） | `turn_guard.py`、`conversation.ask_ai`、`protocol.drop_cut`、`stopping.stopped` |
| `harness/followup.md` | 提煉結果最後的下一步建議（還要哪幾份存檔、沒讀到的段落、缺口、已經回答） | `tool_summary._followup_guidance` |
| `harness/extract_anchor.md` | 交給提煉的「使用者想知道什麼」：這一步的目的、recall 的問題與每份存檔的背景 | `tool_summary.py` |
| `harness/anchor.md` | 交給獨立 session 的「使用者的目標」（Objective、最新一句、任務線） | `prompt._build_task_anchor_text` |
| `harness/attachments.md` | Web：只附圖沒打字時的訊息、影像分析接在訊息後面的說明 | `web_app/flows.py` |
| `summary/rolling.md` | 滾動摘要 session | `compression._summary_prompts` |
| `extract/worker.md`、`merger.md` | 工具回傳的提煉：worker（每段摘事實；放得進一段時讀全部）、整合（事實由程式列，它只寫回答、未涵蓋、之後可能想知道的、檢索清單的描述、還需要的舊存檔） | `extract.py` |
| `extract/inputs.md` | 提煉的 user 訊息裡程式組的標籤、程式的說明、修一次的說明 | `extract.py` |
| `edg/fix.md` | 低階執行器（有骨架的技能的圖由它執行）：第 1 級修正（一個工具節點參數錯或逾時，只改字面參數；修不好就說修不好）的規則 | `edg.ModelFixer` |
| `edg/inputs.md` | 第 1 級修正的 user 訊息裡程式組的標籤（子目標、規格、參數、錯誤、逾時的縮小方式） | `edg.fix_message` |
| `domain/session.md` | 領域 session 看到的字：system prompt（三種狀態 domains／skill／report 的寫法、怎麼做、領域清單）、第一則訊息（子目標、項目（每一項是使用者的原話）、原始問題、上一次的經過）、選了領域之後的技能清單（〈做法〉、有骨架的技能與參數、工具與 args 的寫法、共用的工具）、選了技能之後的參數表單（`form_*`；工具的 args 寫成 JSON 或照抄佔位符 `reject_args_*`；重問 `retry_form`）、每一步的結果（步驟的標頭、有骨架的技能的狀態與回退、程式算的彙整 `composite_totals`、每個節點的結果、存檔編號）、擋下與交回改的說明（`err_*`）、回報的核對沒過（`answers_fix`）、回覆不是 JSON、截斷、清掉的舊結果、提煉的錨點（`anchor`）；有骨架的技能的合約沒過（`reject_*`）、要領域 session 決定的事（`need_*`） | `domain_session.py`、`composite.py`、`orchestrator.domain_gate`（`not_my_tool`） |
| `domain/handbook.md` | 照領域手冊「人問的事」做時領域 session 看到的字（兩次都很短、各自一份 system）：從目錄挑一節（`pick_system`、`pick`、名字是什麼 `name_line`、是哪一節的說法 `say_line`、再問一次 `pick_again`）、看著查到的結果用一兩句回答（`answer_system`、`answer`，使用者問的放最後；核對沒過交回一次 `answer_again`）；直接回給人的那一則的思考 `thought` | `domain_session._book_pick`、`_book_answer`、`orchestrator._task_finish` |
| `vision/extraction.md` | Web 附圖的影像提取（視覺模型的 system、純文字的退路、user 訊息） | `vision/extraction.py` |

## 範本的寫法

- **一個檔案好幾則**：每一則用一行 `<!-- @名稱 -->` 開頭，到下一個 `<!-- @… -->` 或檔尾為止；那一則最後的換行不算（每則之間空幾行都一樣），
  開頭要空一行就在標記下面空一行。第一個標記之前的文字是給人看的說明，不會送給模型。整個檔案就是一則的（AGENT.md、worker.md…）照原樣讀。
- **`{名稱}`** 是程式填的值，每個檔案開頭的說明寫了各是什麼。只換程式給的名稱，其他大括號（JSON 的例子、給模型看的 `{名稱}` 寫法）照原樣。
  改字時不要改 `{名稱}`，也不要拿掉一則：`evals/integrity/selftest.py` 會檢查程式用到的每一則都在、程式填的名稱範本裡都有、沒有沒人用的一則。
- 有的開頭有空白（`harness/tool_use_index.md` 的兩則清單每行前面 12 個空白）：那是原本寫在程式碼裡時的縮排，模型收到的就是這樣，照留。

## 不在這裡的（留在程式裡）

- **程式的輸出**：工具與技能的結果（`[PASS]`／`[ERROR]`／`[DENIED]` 與下一步，照〈技能撰寫規範〉）、
  提煉結果的排版、檢查的證據——這些是程式算出來的結果，不是給模型的指示。
- **程式認的標記**：`[tool result]`、`【系統回傳】`、`[vision result]`、`📘 已載入技能`、`（完整原文存檔 #N，…）`——
  程式靠它們辨認訊息（壓縮、清除、核對），範本裡用 `{prefix}`、`{marker}` 這種名稱由程式填。
- 給使用者看的字（畫面上的提示、確認關卡的說明）、比對用的詞表（正規表示式）。

## 改了之後

改到這裡的字＝改到模型會讀的文字：跑對應的真模型評測跟基準比（`CLAUDE.md`〈每一次修改的測試〉第 3 條；主對話 `evals/chat/run.py`、
維運 `evals/ops/run.py`、提煉 `evals/extract/run.py`、低階執行器的修正 `evals/edg/run.py`、交辦與領域 session `evals/repo/run.py`）；範例不要用評測世界的名稱（`evals/integrity/selftest.py` 會擋）。
