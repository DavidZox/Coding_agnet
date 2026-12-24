第一關（agent_core/main_session/gate.py；框架討論紀錄第 5 節〈role〉第三版：主 session 是第一層）：人說的每一句，程式自己判得出來的（「/」開頭、按鈕、
在等「對嗎？」時回的對／不對）以外，主 session 在同一段對話裡第一次回覆時先從對話手冊的清單挑一種（system prompt 的 handbook：程式照對話手冊
skills_system/conversation/HANDBOOK.md 與領域的清單列），程式照那一種的做法接著做。動態區只有先前的東西的目錄（對話知識拓樸 skills_system/conversation/MAP.md
的每一節有幾行，不給內容；一行都沒有時只寫一句 index_none；state_tail.md 的 drawers）。主 session 看到這一句之前，程式先查裡面的名字在各領域現在的
名單上是什麼（agent_core/retrieval/roster.py；〈先查〉；沒有啟用的領域不查，清單上併成一行 off_title、off_why，每個領域 off_domain：說法與管的東西）：先前的東西裡沒有的，另外寫一則接在使用者那一句後面（look；一個名字一行 look_line）。名字是一個領域的、這一句又說到另一個領域管的東西（各領域「管的東西：」那一行）時，
那一則多一行寫那是哪個領域管的（look_thing；〈再確認〉）——兩邊各是什麼都看得到，AI 照舊從清單挑。挑了「問先前的」，程式先翻那幾節：都沒有、或人說的名字
那幾節都沒有，在同一段對話裡交回一次重挑（recheck_*；{kind} 是問先前的那一種的名稱，重挑時格式不給那一行）；那一則是查來的、會變的，背景也沒有正在追它，先問一題這一句跟前面的對話是什麼關係（back：回顧、往下；〈時效〉，
使用者 2026-12-23），往下的交給查它的那個領域查最新的；其他的載入那幾節，在同一段對話裡
再問一次，照那幾行回答（recall_ask、answer_*）。名單上查到的（roster_found）也寫進交回重挑的那一則（接 recheck_known、只收領域那幾行）、另外交給領域 session（prompts/domain/session.md 的 looked；說到兩個地方的東西時，兩邊各是什麼都交過去）；還是挑不出來、
只有一個領域有就交給它。人按了清單上的一個領域（goal_pressed）、或程式交給名單上有的那個領域
（goal_known），在同一段對話裡寫要交給它做什麼（goal_ask）。格式只允許清單的編號（再問的那一次 pick 填名稱）、載入的行的
編號、那兩種的名稱（schemas.first_schema、recall_schema、back_schema）；清單、目錄與載入的字是程式寫的。程式在對話中間寫的話（look、again、back、back_again、recheck_*、recall_ask、answer_again、
goal_ask、goal_again）角色是系統（protocol.program_message；使用者 2026-12-20：程式做的，角色都寫系統），不是使用者說的。
不要寫評測世界的名稱、系統的名字或例子（evals/integrity/selftest.py 會擋）。{名稱} 是程式填的值。

<!-- @handbook -->
## 對話手冊（每一句先挑是哪一種）
使用者說的每一句，回覆最前面先寫 reason 與 pick：從下面的清單挑一種，系統照那一種接著做（直接回答、照先前的回答、用你自己的技能、交給哪個領域查、列按鈕問使用者）。
- 每一行是一種，照那一行寫的判斷；括號裡的例是那一種常見的說法。接著前面的話問的（「那…呢」「它」），照前面的對話判斷是在問什麼。
- 動態區的「先前的東西」是系統寫的目錄：先前的東西有哪幾種、現在各有幾行（內容不在那裡，挑了問先前的那一行，系統才載入給你）。使用者問的是這些裡面的事，pick 填那一種前面的編號；要做新的事（設提醒、開始追蹤）或查先前沒有的，挑做那件事的那一行。
- reason 先寫一句：使用者要什麼、對到哪一行。
- pick 填那一行的編號；兩行都很像、分不出是哪一個，填兩個（最像的在前面）；看不出要做什麼，挑清單上給這種情況的那一行。
- 挑了交給領域的那一行：action 填交辦（Tasks 一節）。挑了問先前的：reply 留空、action 填 null（系統載入那幾行之後再問你）。

清單：
{options}

<!-- @off_title -->
沒有啟用的領域

<!-- @off_why -->
現在關著的：{domains}。說到這些東西挑這一行，系統會跟使用者說沒有啟用

<!-- @off_domain -->
{title}（{things}）

<!-- @index_line -->
{code} {name}：{n} 行——{what}

<!-- @index_empty -->
{code} {name}：沒有——{what}

<!-- @index_none -->
- 先前的東西：都還沒有

<!-- @state_result -->
#{rid}（{ts}）：{hint}

<!-- @again -->
上一次回的不能用（{why}）。pick 這一次填清單上的名稱，不填編號（只能是：{names}）；action 寫了交辦，pick 要填交給那個領域的名稱。

<!-- @look -->
系統先查過使用者剛剛那一句裡的名字（只說明名字是什麼，不是答案；要做什麼照使用者那一句判斷）：
{lines}

<!-- @look_line -->
- {name} 是{what}

<!-- @look_thing -->
「{words}」是{other}管的

<!-- @look_none -->
{what}裡沒有叫 {names} 的（現在有：{have}）

<!-- @look_down -->
- {names}：{domains}的名單現在讀不到或不完整，查不到是什麼

<!-- @look_ask -->
- 「{words}」：{domain}的手冊有這一件事——〈{names}〉

<!-- @back -->
{roster}使用者剛剛那一句，跟前面的對話是什麼關係？從下面挑一個：
- 回顧：要再聽一次說過、發生過的（剛剛說什麼、剛剛在等什麼、再說一次）
- 往下：接著問它現在怎樣、到了沒、好了沒，或問別的、做別的
reason 先寫一句：使用者那一句要什麼。which 照抄那一種的名稱。往下的，goal 寫一句要做什麼（照使用者的話，接著前面問的補完整；名稱一字不改）；回顧 goal 留空。

<!-- @back_again -->
上一次回的不能用（{why}）。

<!-- @recheck_none -->
系統翻過先前的東西：都還沒有，答案不在先前的東西裡。照使用者剛剛那一句重新挑一次（reason、pick 重寫；這一次不能再挑「{kind}」）。

<!-- @recheck_names -->
系統翻過先前的東西：沒有 {names}，答案不在先前的東西裡。照使用者剛剛那一句重新挑一次（reason、pick 重寫；這一次不能再挑「{kind}」）。

<!-- @roster_found -->
系統查過各領域現在的名單：{found}。

<!-- @recheck_known -->
{roster}這個答案要去領域查：照使用者剛剛那一句與前面的對話，挑交給哪個領域（這一次只能挑交給領域的那幾行，action 填交辦；真的看不出要做什麼，才挑清單上給這種情況的那一行）。

<!-- @recall_ask -->
你挑了「問先前的」。系統載入了先前的東西（每一行前面是編號，同一種的寫在〈〉那一行的下面）：
{lines}

只能照這幾行回答使用者剛剛那一句：
- reason 先寫一句：使用者問的是什麼、寫在哪一行。
- written 照抄一個：有寫到、沒寫到。那幾行（或那幾行說的存過的結果）寫著使用者問的，填有寫到；沒寫到就填沒寫到（系統會交給查得到的地方，或問使用者要交給哪裡查）。
- 有寫到、那幾行寫著答案：lines 填那幾行的編號，answer 照那幾行回答（白話、短，不加那幾行沒寫的）。
- 有寫到、問的在一筆存過的結果裡（那一行只是存檔時寫的一句，內容在那一筆裡面）：lines 填那一行，answer 留空（系統會打開那一筆讓你照內容回答）。
- 沒寫到：lines 與 answer 都留空。

<!-- @answer_section -->
〈{name}〉{what}

<!-- @answer_line -->
{n}. {text}

<!-- @answer_again -->
上一次回的不能用（{why}）。lines 只能填上面的編號；填了有寫到，lines 一定要填寫著的那幾行（問的在一筆存過的結果裡，填那一行）。

<!-- @goal_pressed -->
使用者按了「{label}」：把使用者剛剛那一句交給這個領域。

<!-- @goal_known -->
{roster}使用者剛剛那一句交給「{label}」。

<!-- @goal_ask -->
{lead}reason 先寫一句為什麼；goal 寫一句要它做什麼（照使用者的話寫要找什麼、要做什麼；接著前面的話問的照前面的對話補完整；使用者說的名稱一字不改；不要寫成步驟、工具或參數）。

<!-- @goal_again -->
上一次回的不能用（{why}）。goal 寫一句要做什麼，使用者說的名稱一字不改。

<!-- @program_task -->
挑了「{kind}」：程式照你寫的要做什麼寫交辦單交給領域 session（要回答的項目照使用者的原話），報告回來再照報告回答。

<!-- @program_task_raw -->
挑了「{kind}」：程式照使用者的原話寫交辦單交給領域 session，報告回來再照報告回答。

<!-- @program_task_reply -->
交給領域 session 查。

<!-- @program_keep -->
挑了「{kind}」：程式照使用者的原話存（不經過 AI 改寫），存好了才回這一則。

<!-- @memory_pressed -->
使用者按了「{label}」。{text}

<!-- @program_answer -->
挑了「問先前的」：程式載入對話知識拓樸的那幾節，照第 {lines} 行回答。
