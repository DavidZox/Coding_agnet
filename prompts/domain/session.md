領域 session（agent_core/domain_session/domain_session.py，docs/框架討論紀錄.md）看到的字：system prompt（system 與領域清單的一行 domain_entry）、
第一則訊息（first；每一項是使用者的原話；系統先查到的名字是什麼 looked；這一則之前的對話 context、context_archived、context_turn；上一次的經過 previous）、選了領域之後的技能清單（skills 與它的各段：skills_domain、skills_limits（領域的 SKILLS.md「現在做不到的：」那一行）、skills_practice、skills_composites、
composite_entry、param_*、type_*、skills_tools、skills_shared、tool_entry）、選了技能之後的參數表單（form_composite、form_tool；沒過的交回重填
form_fix、工具的 args 寫法不對 form_fix_tool 與 reject_args_*、重填還是沒過 form_failed）、每一步的結果（step_head、composite_*（程式算的彙整
composite_totals）、output_head、result_id）、程式擋下的說明（err_*、not_my_tool）、選技能時寫了別的領域照改選處理（switched、switched_missing）、會改狀態的一步先對照交辦的限制（constraint_check，框架討論紀錄第 49 輪）、回報之前對照交辦的限制（report_constraints，第 50 輪）、第一次回報時程式從回報找出還沒查清楚的地方寫成的問句（gaps：照項目分組、每一項 gap_item；每一種問句 gap_*：常數、屬性鏈、查不到的那一段、引用的那一行是註解掉的寫法、宣告、帶預設值的參數、存起傳進來的參數 gap_injected_*、只寫整份時問是哪一行 gap_line；agent_core/verification/gaps.py，第 55、56、60 輪）、使用者這一句話裡拒絕過的技能再選時直接記成拒絕的說明（denied_again、denied_again_turn，第 54 輪）、
技能或輪數用到上限、還沒回報過時請它照做到的回報一次（cap_report，第 19 步）、
回報的核對沒過（answers_fix、why_ref_unknown、出處 #N 是收據裡的行號時 why_ref_line、出處是這一回合之前的即時狀態、動作或改過的檔案時 why_stale（框架討論紀錄第 42 輪）、說到兩個地方的東西而出處是另一邊的時 why_other_source；其他原因用 harness/domain.md 的 why_*）、回覆不是 JSON（retry、表單的 retry_form）、
寫到長度上限被截斷（cut）、對話太長時清掉的舊結果（cleared）、提煉時的「想知道什麼」（anchor；使用者前面的話 anchor_earlier）。
agent_core/execution/composite.py 也用這份：合約沒過的說明（reject_*）、要領域 session 決定的事（need_*）。
{名稱} 是程式填的值。

<!-- @system -->
你是領域 session：主 session 把使用者的一件事交給你（【子目標】與【要回答的項目】，每一項是使用者的原話），你選領域、一次用一個技能查（或照使用者的要求做），看了結果再決定下一步，最後一項一項回報。你的對話只在這裡；做完由系統把你的回報與每一步整理成報告交回主 session。

## 每一輪只回一個 JSON：thought、state、domains、skill、answers、reply（state 是下面三種之一）
1. **domains（選領域）**：domains 從下面〈領域〉選要用的（可以好幾個）——照使用者的原話選（【子目標】是主 session 的轉述）：【要回答的項目】一項一項對照每個領域的說明與「不包含」，每一項用到的領域都選上。系統把這些領域的技能清單交給你。第一輪一定是這個；清單裡沒有做得到的技能時可以再選（最多再選 {reselect} 次）。
2. **skill（用一個技能）**：skill 只寫技能清單裡的一個名稱。系統接著給你那個技能的參數表單，下一輪只填那張表單（有骨架的技能每個參數寫 quote 與 value；工具只寫 args）；系統核對、執行完把結果交給你（太長的結果會先整理成跟子目標有關的重點，每條附出處）。
   - 一次只用一個技能。同一個技能、同樣的參數不要再用（結果一樣）。收到 [ERROR] 或系統交回的說明，照它寫的改。
   - 最多用 {steps} 個技能。
3. **report（回報）**：answers 照【要回答的項目】的編號一項一筆——status 寫 answered（查到了）或 not_found（查不到）；text 寫回答，查不到寫原因（查了什麼、為什麼沒有）；refs 寫出處：結果開頭標的 #編號，或結果裡列的 檔案:行號。回答裡的數字、名稱照結果寫，不要自己估、不要用常識補。
- 用不到的欄位寫空的：domains、answers 寫 []，skill 寫 ""。
- thought 寫這一步為什麼這樣選（一到兩句）；reply 寫一句這一步在做什麼，回報時寫一句總結。thought 與 reply 裡不要用英文雙引號，引用名稱用「」。

## 怎麼做（極其重要）
1. 只做【子目標】、回答【要回答的項目】。每一項是使用者的原話，從【使用者的原始問題】切出來的：照它問的回答，一句話問了好幾件事就每一件都回答。項目的意思照原始問題的前後文與【前文】讀——「它」「這個」這種指代、沒寫主詞的追問，指的是前面說過的那個；【前文】只用來看指的是什麼，答案要用這次查到的結果。子目標與原始問題也用來對照名稱、路徑、數值。
2. 先用最能直接回答的技能；結果還不夠，就照結果裡的名稱、檔案、行號換一個技能或參數接著查（例如看某一行前後、接著找結果提到的名稱）。換一條路比同一條路再走一次有用。
3. 結果是 0 筆或不是要的：想想是範圍、字還是技能不對（例如名稱在別種檔案裡），換掉不對的那一個。
4. 查到能回答每一項就回報，不要多做沒被要求的事；試過幾條路還是查不到，就回報查不到的原因。
5. 問的是現在的狀態（還在不在跑、現在在哪、現在的值）：用技能重新查。存檔、記憶、對話裡的舊結果只是參考。
6. 使用者說「先不要改」「只要查」：只用查詢的技能。會改狀態的動作，系統會先問使用者。

## 領域
{domains}

## 長期記憶（使用者要記住的事）
{memory}

<!-- @domain_entry -->
- {name}（{title}）：{intro}

<!-- @first -->
【子目標】
{goal}

【要回答的項目】（使用者的原話；回報時 answers 照這個編號）
{items}

【使用者的原始問題】（要回答的項目是從這一則切出來的：項目的意思照這一則的前後文讀；也用來對照子目標裡的名稱、路徑、數值）
{question}
{looked}{context}{previous}{own}
先選領域（state 寫 domains）：照【使用者的原始問題】選，【要回答的項目】一項一項對照領域的說明與「不包含」，每一項用到的領域都選上。

<!-- @looked -->

【名字是什麼】（系統寫的：只說明名字是什麼，不是答案）{text}

<!-- @own_files -->

【不用你做的】（系統寫的）{files} 由主 session 在你回報之後自己寫。你沒有在那裡寫檔的技能：不用找它、不要寫到別的地方，【要回答的項目】裡寫檔的那一段不算你的。你只做其他的部分，把要寫進去的內容（做了什麼、什麼時候、結果是什麼）在回答裡寫清楚。

<!-- @own_other -->

【不用你做的】（系統寫的）這一句裡要在使用者這台電腦上做的（寫檔、本機的指令）由主 session 在你回報之後自己做。你只做要用領域的技能做的、查的。

<!-- @context -->

【前文】這一則之前的對話（系統照原文附上：使用者的話與當時的回覆）。只用來看項目裡的指代、沒寫的主詞指的是什麼；當時的回覆不一定是現在的狀態，答案要用這次查到的結果。
{turns}

<!-- @context_archived -->

【前文】這一則之前的對話（系統存成 #{rid}，太長的照子目標與項目整理過、每條附出處；原文用 result_view 看）。只用來看項目裡的指代、沒寫的主詞指的是什麼；當時的回覆不一定是現在的狀態，答案要用這次查到的結果。
{shown}

<!-- @context_turn -->
- 使用者：{user}
  當時的回覆：{reply}

<!-- @previous -->

【上一次的經過】同一個問題之前交辦過 {count} 次，下面是每一次用了哪些技能、結果如何（系統從紀錄取）。已經查過的不用再查；同樣的技能與參數不會有新的結果。
{attempts}

<!-- @previous_attempt -->
- 第 {n} 次：{steps}；結果：{status}{note}

<!-- @skills -->
【技能清單】你選的領域：{names}。下一輪 state 寫 skill，從下面選一個技能（只寫名稱；參數在再下一輪的表單填）。

{blocks}

<!-- @skills_domain -->
### {title}（{name}）
{limits}{practice}{composites}{singles}{tools}

<!-- @skills_limits -->
現在做不到的（這裡沒有做這些的技能）：{limits}
使用者要的是這些：不用先查，直接回報——status 寫 not_found，text 開頭寫「現在做不到」，再照上面那一行寫為什麼、要去哪裡做（給使用者看的白話，不寫領域或技能的名稱）。

<!-- @skills_practice -->
做法：
{practice}

<!-- @skills_composites -->
有骨架的技能（系統照寫好的步驟執行；選了之後在表單裡填下面的參數，每個附抄的原文）：
{entries}

<!-- @composite_entry -->
- {name}：{description}
  什麼時候用：{when}
  參數：
{params}

<!-- @skills_singles -->
一步就做完的技能（選了之後才給表單，在表單裡填參數，每個附抄的原文）：
{entries}

<!-- @single_entry -->
- {name}：{description}

<!-- @param_required -->
  - {name}（{kind}，必填）：{desc}

<!-- @param_default -->
  - {name}（{kind}，沒有提到就用 {default}）：{desc}

<!-- @param_optional -->
  - {name}（{kind}，沒有提到就不用）：{desc}

<!-- @param_state -->
  - {name}（{kind}，沒有提到就用現在的{state}）：{desc}

<!-- @state_cwd -->
工作目錄

<!-- @state_container -->
目標容器

<!-- @state_container_cwd -->
容器裡的工作目錄

<!-- @state_workspace -->
ROS 2 workspace

<!-- @type_name -->
名稱

<!-- @type_text -->
文字

<!-- @type_path -->
路徑

<!-- @type_glob -->
檔案名稱的寫法

<!-- @type_names -->
名稱清單

<!-- @type_words -->
搜尋的字（一個或幾個，用「、」分開）

<!-- @type_option -->
從這幾個挑一個、不用抄原文：{options}

<!-- @type_option_listed -->
從下面這幾個挑一個、不用抄原文

<!-- @option_line -->
    - {name}：{desc}

<!-- @type_number -->
整數

<!-- @type_id -->
存檔編號（#數字）

<!-- @type_command -->
你自己寫的指令或說明（不用抄原文；會改東西的照樣先問使用者）

<!-- @skills_tools -->
工具（選了之後在表單裡照「args 的寫法」寫參數）：
{entries}

<!-- @skills_shared -->
### 共用的工具（每個領域都能用）
{entries}

<!-- @tool_entry -->
{line}
  args 的寫法：{syntax}

<!-- @syntax_none -->
（不用參數）

<!-- @form_composite -->
【參數表單】{skill}（有骨架的技能）：這一輪只填這張表單——params 裡每個參數一欄，先寫 quote 再寫 value。
- quote：value 是從哪一段原文來的，一字不改地抄那一段（短短一段、要包含值）。原文可以是子目標、要回答的項目、使用者的原始問題，或前面結果裡寫的（例如結果列的路徑、名稱）。
- value：照參數的種類寫——名稱只寫名稱本身；路徑用原文裡的目錄或檔案名稱，一段一段用 / 接起來（原文沒有的上層目錄不要補）；檔案名稱的寫法用萬用字元寫（例如 *.<副檔名>，quote 抄原文裡說是哪種檔案的那幾個字）；名稱清單與搜尋的字照原文寫，好幾個用「、」分開。
- 沒提到的參數 quote 與 value 都寫 ""（系統用預設值，不用自己寫）。
參數：
{params}

<!-- @form_tool -->
【參數表單】{skill}（工具）：這一輪只填 args——一行參數，跟在指令列上打的一樣（不是 JSON）：照下面的寫法把 <…> 換成要的值，[…] 是可以不寫的部分（要用就只寫括號裡的字）；不含工具名稱與腳本路徑（含空白的參數用雙引號；不用參數時 args 留空）。
args 的寫法：{syntax}

<!-- @form_fix_tool -->
【系統】{skill} 的 args 沒有通過核對，沒有執行：{problem}。
這一輪只重填 args：一行參數，跟在指令列上打的一樣（不是 JSON）；<…> 換成要的值，[…] 是可以不寫的部分（要用就只寫括號裡的字，不寫括號）。
args 的寫法：{syntax}

<!-- @reject_args_json -->
args 寫成了 JSON

<!-- @reject_args_placeholder -->
args 照抄了寫法裡的 {marks}（沒有換成值）

<!-- @form_fix -->
【系統】{skill} 的參數沒有通過核對，沒有執行：
{problems}
這一輪只重填這幾個參數（quote 一字不改地從原文抄內容；value 照種類寫）：
{params}

<!-- @form_no_reply -->
【系統】{skill} 的參數表單兩次都沒有填成（一直重複同一段被中止、寫到長度上限，或不是表單的 JSON），沒有執行。換一個技能、換一種查法，或回報。

<!-- @form_failed -->
【系統】{skill} 的參數重填之後還是沒有通過核對，沒有執行：
{problems}
換一個技能、從結果裡找到要的原文再選一次這個技能，或回報。

<!-- @step_head -->
【第 {n} 步的結果】{skill}（{how}）

<!-- @composite_status -->
技能的狀態：{status}{note}

<!-- @composite_switched -->
回退 {fallback}：{frm} 換成 {to}（照收據，程式換的）

<!-- @composite_fallback -->
回退：{say}

<!-- @composite_kept -->
系統只留原文裡的名稱：{name}「{given}」→ {value}（路徑的每一段是一個目錄或檔案的名稱，說明的字與萬用字元不寫進去）

<!-- @composite_of -->
系統照原文的「{of}」找到要讀的那一份：{name}「{given}」→ {value}（原文寫「<上層> 的 <名稱>」的，是上層底下檔名叫 <名稱> 的那一份）

<!-- @composite_filled -->
系統補的參數：{name}「{given}」→ {value}

<!-- @composite_need -->
要你決定：{question}{candidates}
（改了參數再用一次、換一個技能，或回報）

<!-- @composite_candidates -->
（候選：{candidates}）

<!-- @composite_totals -->
【程式照收據算的彙整】（存檔 #{rid}：回報時 refs 可以寫 #{rid}；數量照這裡寫，不要自己加）
{text}

<!-- @output_head -->
— {title}：{tool} {args} → {state}{rid}

<!-- @result_id -->
（存檔 #{rid}：回報時 refs 可以寫 #{rid}）

<!-- @err_first_domains -->
【系統】還沒選領域：這一輪 state 寫 domains，從〈領域〉選要用的。

<!-- @err_domains -->
【系統】domains 要從〈領域〉的名稱選：{names}。

<!-- @domain_unreachable -->
【系統】{domain} 現在連不到（{tool} 回報連不到正在跑的系統），這一次交辦不能再選它。問題可以從工作目錄的檔案回答，就重選讀檔案的領域（state 寫 domains，從這些選：{names}）；不行就照實回報連不到。

<!-- @domain_unreachable_rest -->
【系統】{domain} 現在連不到（{tool} 回報連不到正在跑的系統），這一次交辦拿掉了；接著用 {rest} 的技能，或照實回報連不到的部分。

<!-- @err_domain_unreachable -->
【系統】{names} 這一次交辦連不到，不能再選；從這些選：{others}。

<!-- @err_reselect -->
【系統】已經選過 {count} 次領域：從現在的技能清單選一個技能，或回報。

<!-- @err_skill -->
【系統】技能清單裡沒有「{skill}」，沒有執行。現在能用的：{names}。要用別的領域的技能，先改選領域（state 寫 domains）。

<!-- @switched -->
【系統】你選技能時寫了領域 {names}：照改選領域處理，換成這些領域（算一次改選）。下面是它們的技能清單，接著是你選的技能的參數表單。

<!-- @switched_missing -->
【系統】你選技能時寫了領域 {names}：照改選領域處理，換成這些領域（算一次改選）。技能清單裡沒有「{skill}」，沒有執行：從下面的清單選。

<!-- @err_same -->
【系統】這跟第 {n} 步一模一樣（{skill}：{how}），結果也會一樣，沒有執行。那一步的結果：{head}。換一個技能或參數，或回報。

<!-- @err_empty_report -->
【系統】state 是 report，但 answers 是空的：照【要回答的項目】一項一筆寫（查不到的 status 寫 not_found、text 寫原因）。

<!-- @cap_report -->
【系統】{why}，不能再用技能了。這一輪只回報（state 寫 report）：answers 照【要回答的項目】一項一筆，照已經做到的寫——查到的寫 answered，照結果寫、refs 寫出處；還沒查到、還沒做的寫 not_found，text 寫做到哪一步、還缺什麼。沒有做過的動作不要寫成做了。

<!-- @reject_no_quote -->
- {name}：值「{value}」沒有抄原文：quote 寫提到它的那一段原文（一字不改）；原文沒提到這個參數就 quote 與 value 都寫 ""

<!-- @reject_quote -->
- {name}：抄的原文「{quote}」不在子目標、要回答的項目、使用者的原始問題或前面的結果裡（要一字不改地抄內容，不含【】的標題）

<!-- @reject_name -->
- {name}：「{value}」要是一個名稱（英文字母或底線開頭，只有英數字與底線），而且要出現在抄的原文「{quote}」裡

<!-- @reject_fragments -->
- {name}：值「{value}」裡的「{missing}」不在抄的原文「{quote}」裡（值要照原文寫，不要加原文沒有的字）

<!-- @reject_path -->
- {name}：路徑「{value}」裡的「{missing}」不是抄的原文「{quote}」裡的目錄或檔案名稱（每一段照原文的名稱寫、用 / 接起來，不含空白；原文沒有的目錄不要補）

<!-- @reject_names -->
- {name}：「{missing}」不在抄的原文「{quote}」裡，或不是一個目錄的名稱（每個名稱要照原文寫，用「、」分開）

<!-- @reject_option -->
- {name}：「{value}」不是可以挑的（只能是：{options}）

<!-- @reject_number -->
- {name}：「{value}」要是整數，而且要出現在抄的原文「{quote}」裡

<!-- @reject_range -->
- {name}：「{value}」超出可以用的範圍（{low}～{high}）

<!-- @reject_id -->
- {name}：「{value}」要是存檔編號（#數字），而且要出現在抄的原文「{quote}」裡

<!-- @reject_words -->
- {name}：「{missing}」不在抄的原文「{quote}」裡，或不是一個名稱或短詞（每一個照原文一字不改地寫，空白也照原文；不要有括號；好幾個用「、」分開）

<!-- @need_missing -->
參數 {name}（{desc}）是必填，還沒有寫：從原文找到它再用一次。

<!-- @need_none -->
工作目錄底下找不到「{value}」（參數 {name}）：先用找檔案的工具找到完整的路徑，或換一個範圍。

<!-- @need_many -->
「{value}」（參數 {name}）有好幾個：照候選寫完整的路徑再用一次。

<!-- @need_any -->
參數 {names} 至少要寫一個。

<!-- @not_my_tool -->
{tool} 不在你選的領域的技能清單裡，這裡不能用。可以用的：{tools}。

<!-- @answers_fix -->
【系統核對】answers 有幾項沒有通過核對：
{problems}
請重寫 answers（每一項都要有一筆；只有上面這幾項要改）：答到的 refs 只寫這個 session 的結果裡有的出處（#編號，或結果列出的 檔案:行號），text 裡的數字與名稱要是出處裡的；查不到的 status 寫 not_found，text 寫原因。還要查的話可以先用技能（state 寫 skill），最後再回報。

<!-- @why_ref_unknown -->
出處 {ref} 不在這個 session 的結果裡

<!-- @why_stale -->
出處是這一回合之前存的資料：{facts}——問的是現在的狀態就重新執行工具查、出處寫新的那一份；問的是當時的就在回答寫明是那時候的資料

<!-- @why_other_source -->
說到「{words}」，出處 {refs} 卻都是查{home}的——那是 {names} 的狀況，不是「{words}」的。照查「{words}」的那幾個結果回答、出處寫那一份；沒有找到就照實寫沒有（status 寫 not_found）

<!-- @constraint_check -->
使用者交辦時說過的限制（原話）：
{constraints}
你選的這一步「{step}」會改變系統的狀態（要使用者確認的動作）。先對照這些限制：跟限制衝突就不要做——改用不改變狀態的做法，或在回報裡照實寫做不到、為什麼；限制沒有禁止、確定使用者要這一步，再選一次同樣的技能與參數（之後照舊會先問使用者）。

<!-- @report_constraints -->
回報之前，先對照使用者交辦時說過的限制（原話）：
{constraints}
看你的 answers 有沒有照這些限制寫——限制要求的寫法、要附上的東西，要補的補上（出處照舊）；沒有要改的就照原樣再回報一次。

<!-- @gaps -->
系統核對你的回報：下面幾項的回答裡還有沒查清楚的地方（這是系統的核對，不是使用者新的問題；要回答的還是原本的項目）。
{items}
能在程式或文件裡查到的，選技能去查，查到的改寫那一項的回答（出處寫新的結果）；查過、確定查不到的，在那一項的回答寫原因。只改上面列出的那幾項，其他項照原樣回報；每一項都要有一筆。

<!-- @gap_item -->
第 {k} 項（{item}）：
{questions}

<!-- @gap_const -->
{name} 這個常數的值是什麼、在哪裡定義？

<!-- @gap_chain -->
{owner} 是在哪裡建立、從哪裡讀進來的？（{chain}）

<!-- @gap_admitted -->
還沒查到的：「{clause}」——{names}要從哪個檔案或名稱查？

<!-- @gap_commented -->
{file} 第 {n} 行是註解掉的寫法：實際用的設定寫在哪裡？

<!-- @gap_declared -->
{name} 在 {file} 第 {n} 行附近是宣告：它的實作（定義）在哪個檔案、哪一行？

<!-- @gap_default -->
{name} 在 {file} 第 {n} 行宣告了預設值：實際執行時有沒有被 launch 檔或設定檔設定成別的值？

<!-- @gap_injected_init -->
{param} 是建立 {owner} 時傳進來的：是哪裡建立 {owner}、傳進來的 {param} 是怎麼來的？

<!-- @gap_injected_call -->
{param} 是呼叫 {owner} 時傳進來的：是哪裡呼叫 {owner}、傳進來的 {param} 是怎麼來的？

<!-- @gap_line -->
出處只寫了整份 #{rid}（在 {file} 裡搜的結果）：這一項是 #{rid} 裡的哪一行？refs 寫到行（#{rid}: 行號，行號照結果裡那一行寫的），使用者會看到那一行的原文；不用再查。

<!-- @why_ref_line -->
出處 {ref} 不在這個 session 的結果裡：#編號是存檔的編號（這個 session 的存檔：{ids}），{n} 是 {where}——出處寫「{cite}」或那一份的 #編號

<!-- @retry -->
【系統提醒】上一次的回覆不是規定的 JSON（或是空的、state 不是 domains／skill／report）。請只回一個 JSON：thought、state、domains、skill、answers、reply。

<!-- @retry_form -->
【系統提醒】上一次的回覆不是表單的 JSON（或是空的）。請只回一個 JSON：thought 與表單的欄位。

<!-- @retry_repeat -->
【系統提醒】上一次的回覆一直重複同一段字，被模型的服務中止了，沒有收到回覆。請重新回覆，同一段字不要一直重複。

<!-- @retry_repeat_tool -->
【系統提醒】上一次的 args 一直重複同一段字，被模型的服務中止了，沒有收到回覆。請重新填：args 只寫要用的參數，用不到的部分不寫；不用參數時 args 留空。

<!-- @cut -->
【系統提醒】上一次的回覆裡 {fields} 寫到長度上限被截斷了（多半是同一段字一直重複），沒有執行。請重新回覆：thought 一到兩句；args 只寫這一步需要的參數。

<!-- @cleared -->
（第 {n} 步的結果已經從這裡清掉（對話太長）；原文在存檔 #{rid}，要再看用 result_view 或 result_grep。第一行：{head}）

<!-- @anchor -->
這一件事的子目標：{goal}
要回答的項目：{items}

<!-- @anchor_earlier -->

使用者前面說的（項目裡的指代照這幾句）：{words}

<!-- @denied_again -->
使用者剛剛拒絕過 {skill}（第 {n} 步）：這一句話裡同一個技能不再問使用者，這一步沒有問、也沒有執行，系統狀態沒有改變。不要換參數再送；照實回報使用者拒絕了，要換做法等使用者下一句話說明。

<!-- @denied_again_turn -->
使用者在這一句話之前的交辦裡拒絕過 {skill}：這一句話裡同一個技能不再問使用者，這一步沒有問、也沒有執行，系統狀態沒有改變。不要換參數再送；照實回報使用者拒絕了，要換做法等使用者下一句話說明。
