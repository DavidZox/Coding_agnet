# 參考資料：業界的做法與論文

> 我們討論時查過的業界資料與論文（2026-10-23～12-23，103 份），跟我們的做法對照。資料寫在 `refs.py`；這一頁由 `build_index.py`
> 照它產生，不要手改。簡報 `docs/harness說明/harness系統說明.pptx` 的「業界對照」與最後的〈參考資料〉讀同一份；每一次查了什麼在
> `搜尋紀錄.md`（`extract_web.py` 從對話紀錄抽出來的）。
> 摘要照查的那天讀到的寫（搜尋結果與網頁），細節以原文為準；廠商的部落格多半是行銷、沒有獨立驗證；查的時候只用一般的字，沒有放專案的內容。
> 「要注意」是整理時沒把握的地方（只看了摘要、廠商自己說的、出處對不上…）。
> 以前放過的：`docs/手冊優先/`（12-07～12-17：〈04_業界與論文〉與 RCACopilot 的 PDF，全文在 git bbcfd1d）、`報告_框架還是模型/`
> （12-11 的報告，git 557077b），12-17 整理 repo 時濃縮進規劃書附錄 A、B 後刪掉；它們引用的資料都在這份清單裡。
> 原文：論文照授權——允許轉載的（CC BY、CC BY-SA）放一份在 `原文/`（31 份；作者、出處、版本、授權在 `原文/README.md`），arXiv 預設授權與限非商用的只留網址；網頁（官方文件、部落格、GitHub、模型卡）只留網址（多半沒有開放授權，內容也會更新）。

## 一覽：我們的每一塊、業界或論文怎麼做、一樣嗎

| 我們的哪一塊 | 一句話 | 簡報 | 資料 |
|---|---|---|---|
| [程式先做、AI 只在需要的地方](#principles) | 一樣：業界也建議先用寫好的程式路徑，AI 只在需要彈性的地方；小模型做範圍窄的事、工具少給。不一樣：我們做不到的交給人，不是換大模型。 | 第 0 章最後 | [R01](#R01)、[R92](#R92)、[R94](#R94)、[R93](#R93)、[R96](#R96)、[R95](#R95)、[R02](#R02)、[R03](#R03)、[R04](#R04)、[R26](#R26)、[R44](#R44) |
| [整個骨架：跟 Claude Code 比](#harness) | 骨架一樣（主對話、各自上下文的子任務、技能先看清單、改東西先問、步驟由程式管）；我們多了程式核對與固定格式，因為用的是小模型。 | 第 0 章最後 | [R11](#R11)、[R22](#R22)、[R20](#R20)、[R07](#R07)、[R08](#R08)、[R06](#R06)、[R05](#R05)、[R68](#R68)、[R69](#R69) |
| [模型：本機的 Gemma 4](#models) | 業界多用雲端的大模型；我們用本機的 Gemma 4（26b 主力、e4b 快、31b 難的調查），靠程式核對、手冊與地圖補；別人遇到的毛病我們也遇到，由程式接住。 | 第 0 章最後 | [R45](#R45)、[R46](#R46)、[R47](#R47)、[R48](#R48)、[R49](#R49)、[R50](#R50)、[R66](#R66)、[R67](#R67)、[R33](#R33)、[R38](#R38) |
| [這一次的每一站，業界怎麼做](#walk) | 每一站都有對應的做法；我們多的是每一站都由程式核對、存檔。 | 第 1 章最後 | [R09](#R09)、[R10](#R10)、[R12](#R12)、[R20](#R20)、[R03](#R03)、[R16](#R16) |
| [先查再挑、知道資料是幾點的、查到了再確認](#lookup) | 一樣：先拿問題的字去對系統裡真的有的，再給模型；會變的資料照種類設時效；查到之後先看相不相關。不一樣：什麼時候要多問一題，我們由程式看，不叫小模型自己判斷。 | 第 0 章最前面四張之後 | [R72](#R72)、[R73](#R73)、[R74](#R74)、[R75](#R75)、[R86](#R86)、[R80](#R80)、[R78](#R78)、[R79](#R79)、[R77](#R77)、[R85](#R85)、[R81](#R81)、[R82](#R82)、[R83](#R83)、[R84](#R84) |
| [第一關：先分是哪一種話](#first_gate) | 一樣：先分類、AI 只挑、做法由程式；分不清就問；對話的事跟領域的事分開寫。不一樣：我們的選項少、全列，業界清單長的時候先篩。 | 第 4 章「對話手冊」之後 | [R01](#R01)、[R16](#R16)、[R17](#R17)、[R18](#R18)、[R12](#R12)、[R13](#R13)、[R100](#R100)、[R103](#R103)、[R101](#R101)、[R102](#R102) |
| [清單只放名字與一句說明，要用才載入](#lists) | 一樣：清單只放名字與說明、細節要用才載入；手冊、地圖、技能規格的開頭照 OKF 寫；第二張清單（人會怎麼說）就是 A2A 的例句。 | 第 4 章「領域清單與技能說明」之後 | [R20](#R20)、[R22](#R22)、[R21](#R21)、[R19](#R19) |
| [把系統的關係圖給 AI](#knowledge_map) | 一樣：業界也把服務的關係圖給 AI 當背景。不一樣：我們的地圖是人寫的，業界多半從系統自動產生。 | 第 4 章「知識拓樸」那張圖之後 | [R23](#R23)、[R24](#R24)、[R25](#R25) |
| [手冊（SOP）帶著查](#runbook) | 一樣：已知的照手冊由程式查，AI 只猜、程式查證、人確認；查法不寫死。不一樣：業界靠事件之後改進手冊，我們還全靠人寫（待辦 #78）。 | 第 4 章「排查手冊」之後 | [R26](#R26)、[R27](#R27)、[R29](#R29)、[R31](#R31)、[R34](#R34)、[R35](#R35)、[R28](#R28)、[R37](#R37)、[R30](#R30)、[R32](#R32)、[R36](#R36) |
| [背景替人等、到了說一聲](#background) | 一樣：AI 在背景等事件、有事通知人、會改東西的要人核准。不一樣：我們等的是調度系統的事件，只讀不改。 | 第 4 章「導航拓樸＋狀態記憶」之後 | [R41](#R41)、[R40](#R40)、[R43](#R43)、[R42](#R42)、[R11](#R11) |
| [分派的 AI 只看得到程式組進去的清單](#routing) | 一樣的問題、一樣的補法：負責分派的 AI 只看得到每個專門的名字與說明，由程式組；說明模糊會派錯，小模型常常該交出去卻自己答。 | 第 4 章「第一關（第三版）」之後 | [R09](#R09)、[R10](#R10)、[R11](#R11)、[R15](#R15)、[R12](#R12)、[R14](#R14)、[R13](#R13) |
| [看圖與聽](#vision) | 不一樣：業界多用會指座標的視覺模型或專門的偵測模型；我們用通用的 Gemma 4，加上程式切格子、放大、框回原圖。聽：一樣先轉文字。 | 第 8 章最後；視覺模態簡報〈接下來〉前面那一張 | [R51](#R51)、[R53](#R53)、[R59](#R59)、[R60](#R60)、[R52](#R52)、[R54](#R54)、[R55](#R55)、[R58](#R58)、[R56](#R56)、[R57](#R57)、[R61](#R61)、[R65](#R65)、[R62](#R62)、[R63](#R63)、[R64](#R64) |

## 對照（簡報裡的每一張「業界對照」）

<a id="principles"></a>
### 程式先做、AI 只在需要的地方（簡報：第 0 章最後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 程式能確定的程式說；AI 只在五種情況出手，什麼時候叫 AI 由程式判。 | Anthropic 分兩種：工作流程（照寫好的程式路徑跑）與 agent（AI 自己決定步驟）；先用最簡單、夠用的，真的需要才加複雜度。（[R01](#R01)） | 一樣。我們大部分是工作流程，挑選與寫理由才是 AI。 |
| 先照寫好的（手冊、程式），手冊沒有的才開放給 AI；AI 固定出手的只有聽懂人說什麼、把結果說清楚。 | Salesforce（2026 新版）：預設就該是固定的，對得上寫好的做法就不叫 AI。Rasa：AI 只聽懂人說什麼，做法寫在流程裡。微軟反過來：風險低的讓 AI 自己決定，重要的動作才走固定的（用的是雲端大模型）。（[R92](#R92)、[R94](#R94)、[R93](#R93)） | 跟前兩家一樣；跟微軟不一樣，因為我們用本機的小模型。 |
| 機制加了就量；AI 要做的步驟越少越好。 | 27 個小模型的論文：AI 的步驟越多，做得完的比例越低（99.67% → 72.01%）。Anthropic：多餘的機制只會變貴，改之前、改之後都要量。（[R96](#R96)、[R95](#R95)） | 一樣。Anthropic 量的是很強的模型，拿掉哪些要自己量。 |
| 本機的小模型（26b、e4b）；每次只給它要填的欄位，選了領域才給那個領域的技能。 | NVIDIA：agent 裡多數子工作重複、範圍窄、不用聊天，小模型夠用也更省。Less is More：每次只給少數幾個用得到的工具，小模型叫工具更準、更快、更省電。（[R02](#R02)、[R03](#R03)） | 一樣。 |
| 先程式，再小模型；做不到的照實說、交給人。 | FrugalGPT：逐級往上——便宜的先答，不夠可靠才問貴的。（[R04](#R04)） | 方向一樣；我們最後一級是人，不是更大的模型。 |
| 事實與做完了沒由程式判（照存檔核對、照事件資料庫判完成）；之後的最佳化也一樣：程式算，AI 解釋。 | 微軟 RCACopilot：收資料由程式（每一種警報一個處理程序），AI 只猜原因的類別、寫說明。OptiGuide：AI 把「如果…會怎樣」改成求解器的輸入，答案由求解器重算。（[R26](#R26)、[R44](#R44)） | 一樣：算的、查的交給程式，AI 只翻譯與解釋。 |

<a id="harness"></a>
### 整個骨架：跟 Claude Code 比（簡報：第 0 章最後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 主 session 把事交辦給領域 session；領域 session 有自己的上下文，做完只交回報告。 | Claude Code 的子 agent：各有自己的指示、工具與上下文；做完只把摘要交回主對話。（[R11](#R11)） | 一樣。 |
| 技能兩段：先看技能清單（名字＋一句），要用才讀規格。 | Claude Code 的技能／Agent Skills：一開始只放每一份的名字與說明，用到才載入內容與附檔。（[R22](#R22)、[R20](#R20)） | 一樣。 |
| 確認關卡：會改狀態的動作先問人；看不出會不會改的當成會改。 | Claude Code：工具執行前的 hook 可以直接擋下或要人確認；plan mode 先只讀、做計畫，人核准了才開始改。（[R07](#R07)、[R08](#R08)） | 一樣；「會不會改」由程式判斷。 |
| 有骨架的技能：步驟寫在程式裡，模型只填參數（10 月做過工作流引擎，後來拿掉）。 | Claude Code 的 workflows：一份程式指揮很多個子 agent，下一步做什麼由程式決定，中間結果放在程式裡。（[R06](#R06)） | 一樣的想法：步驟由程式管。 |
| 選了什麼、為什麼都記下來；同樣的判斷下次照樣再問 AI。 | HarnessMM（論文）：把決定好的步驟存成可以執行的決策圖，條件符合就由程式直接做、不再問模型；報告的例子每題用的字少了約 88%。（[R05](#R05)） | 不一樣：我們記下來給人查、給評測，還沒拿來重用（凍結的低階執行器做過類似的）。 |
| 誰說的：程式寫給 AI 的話（再問一次、交回重挑、核對後交回的提醒）角色寫系統；工具帶回來的外面的資料照舊放使用者的位置、開頭標明是系統回傳的。 | 指示的層級（論文）：開發者寫的系統提示最高，使用者與第三方的字較低，衝突時照層級、不理低層夾帶的指示；角色混淆（論文）：模型常照字的樣子、不照標示的角色判斷是誰說的。（[R68](#R68)、[R69](#R69)） | 一樣：照來源分高低，外面的字不升到系統。不一樣：我們靠角色加開頭的標記，沒有訓練模型。 |

<a id="models"></a>
### 模型：本機的 Gemma 4（簡報：第 0 章最後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 26b 主力、e4b 快（8 GB 的設備）、31b 在開放的調查好很多（11/15 比 4/15）。 | Google 的表：τ2-bench（agent 叫工具）31B 86.4%、26B 85.5%，差不到一點；寫程式 31B 高一些。也有人主張本機的 agent 該用 31B（每一步比較好預測）。（[R45](#R45)、[R46](#R46)） | 一樣的方向：單一的分數差不多，長的多步調查我們量到 31b 好很多。 |
| 模型的毛病（重複叫同一個工具、打轉）用程式擋：上限、重複偵測、照固定格式回。 | 別人用 Gemma 4 做 agent 也遇到：一叫工具 Ollama 就當掉、用到工具就無限迴圈、叫工具的資料寫進思考的欄位收不到；EPAM 的本機寫程式測試，gemma-26b 兩次都 0%。（[R47](#R47)、[R48](#R48)、[R49](#R49)、[R50](#R50)） | 一樣的毛病；我們讓 AI 只填程式給的固定格式，打轉由程式擋。 |
| Ollama 中止（同一個字一直重複）：改成截斷，重試時換一則提醒。 | Ollama 的 issue：0.32 起模型連續輸出同一個 token 30 次就中止，維護者說這通常代表模型已經亂了；別的模型也會。（[R66](#R66)、[R67](#R67)） | 一樣是模型的毛病，由程式接住。 |
| 找原因（根因分析）收起來了，改做資訊整合。 | ORCA-bench（1,079 題值班找原因）：五個最前面的 agent，中等題最好 25.3%、難題 10.0%；另一篇用五個模型重跑 OpenRCA，完全答對只有 3.9%～12.5%。（[R33](#R33)、[R38](#R38)） | 這是我們改做資訊整合的原因之一：找原因連大模型都難。 |

<a id="walk"></a>
### 這一次的每一站，業界怎麼做（簡報：第 1 章最後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 第 2 站 主 session 先挑這句是哪一種、要交給哪個領域。 | Google ADK：協調的 AI 看人說的話與每個子 agent 的名稱與說明，照說明決定轉給誰。OpenAI：每個 agent 一句 handoff_description，接在轉交工具的說明後面。（[R09](#R09)、[R10](#R10)） | 一樣。 |
| 第 4 站 選領域 → 第 6 站 選一個技能（兩段）。 | Salesforce Agentforce：先把話分到一個主題（現在叫 subagent），進了主題才用它的範圍、指示與動作。（[R12](#R12)） | 一樣：先分大類，再在那一類裡選。 |
| 第 5 站 只給選了的領域的技能清單（名字＋一句）。 | Agent Skills：一開始只載入名字與說明；Less is More：工具少給，小模型叫得更準。（[R20](#R20)、[R03](#R03)） | 一樣。 |
| 第 7 站 照固定格式填參數；第 9 站之後 程式核對回報（少一項就交回）與回答。 | Rasa CALM：AI 只輸出固定的幾種指令（開始流程、填欄位、問清楚），業務的規則由寫好的流程管。（[R16](#R16)） | 一樣：AI 只填格式，規則與核對在程式。 |

<a id="lookup"></a>
### 先查再挑、知道資料是幾點的、查到了再確認（簡報：第 0 章最前面四張之後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| （做了）AI 挑之前，程式先拿句子裡的名字去對系統的名單，只多寫一行「S2 是工作包」。 | CodeS：叫模型之前，先拿問題的字去對資料庫裡真的有的值，對到的寫進提示。Anthropic：放「最少、但最有用」的那幾行。（[R72](#R72)、[R73](#R73)） | 一樣。 |
| （做了）先前已經有的不寫、狀態不寫；範圍一圈一圈放大，量過才放下一圈。 | 兩篇論文：題目裡多一段無關的字，答對就明顯變少；查到但沒有用的段落會誤導模型。（[R74](#R74)、[R75](#R75)、[R86](#R86)） | 一樣：要過濾；一次也不要塞太多件事（R86：兩件還好，再往上加 Gemma 3 4B 會垮）。 |
| （要做）系統記每個回答是幾點查的；手冊寫哪些會變，會變的一律重查。 | AWS：照資料多容易變，給每個工具不同的有效時間。Zep：每一筆記憶記「發生的時間」與「記下來的時間」。FreshLLMs：問題分成不會變、慢慢變、很快變。（[R80](#R80)、[R78](#R78)、[R79](#R79)） | 一樣。 |
| （要做）要剛剛說過的還是現在的：AI 從四個選項挑。 | TicToc：只在系統提示提醒「注意時間過了多久」幾乎沒用；每一則都標時間，最好的也不到 65%。（[R77](#R77)） | 所以不靠提醒，改成給選項（小實驗兩個模型都 9/9）。 |
| （做了）tb1 是車，可是人說「tb1 的容器」：AI 看到之前，程式就把兩邊各是什麼都寫上，AI 從清單挑一次。 | Rasa：先篩出最像的幾件放進提示，一次回覆就挑好。CRAG：查到之後先評相不相關。IBM：只靠提示叫小模型自己判斷要不要問，3B 只抓到 17%。（[R85](#R85)、[R81](#R81)、[R82](#R82)、[R83](#R83)） | 一樣：一次挑好。不一樣：有沒有兩種可能由程式看，不叫小模型自己發現。 |
| （做了）現在做不到的（派工、取消）寫在領域文件最上面，能做了就拿掉。 | 把「可以做、要問清楚、缺權限、做不到」寫進提示、請它先挑一種：硬做的從 41.7% 降到 8.3%（一個大模型、32 題）。（[R84](#R84)） | 一樣。 |

<a id="first_gate"></a>
### 第一關：先分是哪一種話（簡報：第 4 章「對話手冊」之後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 對話手冊列五種：一般對話、問先前的、主 session 自己做、每個領域一行、不清楚；AI 先挑一種，程式照那一種做。 | Anthropic 的「分流」：先把輸入分類，再交給專門的處理（類別分得開時適合）。Rasa CALM：AI 只回固定的幾種指令（例：開始某個流程、問清楚是哪一個）。（[R01](#R01)、[R16](#R16)） | 一樣。 |
| 好幾個都像 → 只列那幾種；不清楚 → 列按鈕附理由。 | Copilot Studio：好幾個主題都像時問「你是指…」；都對不到時請人換句話說，兩次還不懂轉人工。（[R17](#R17)） | 一樣；我們列按鈕附理由，不轉人工。 |
| 對話本身的事（閒聊、問先前的、不清楚）寫在對話手冊，跟領域的事分開。 | Rasa 把閒聊這類對話裡固定會遇到的情況寫成 pattern，跟業務的流程分開、寫法一樣；Copilot Studio 的系統主題也跟業務的主題分開。（[R18](#R18)、[R17](#R17)） | 一樣：對話的事跟領域的事分開寫。 |
| 每個領域一行：標題＋開頭那一句。 | Salesforce Agentforce：照每個主題的「分類說明」把話分到一個主題。（[R12](#R12)） | 一樣：清單只看說明，進了領域才看細節。 |
| 領域只有四個，五種全列在提示裡。 | Rasa 不把每個流程都放進提示，只放最像的幾個；110 個 agent 的研究：先用相似度篩，分對的分數拉回 10～11 個百分點。（[R16](#R16)、[R13](#R13)） | 不一樣：我們還少，全列；領域多了再考慮先篩。 |
| 清單給 AI 填編號。e4b 字寫對（要交給調度系統）、編號填錯；再問一次時改填名稱，錯的從 24 次變 1 次（145 次重放）。 | 論文：要模型回代號，前提是它能把選項跟代號對在一起，小模型常常不行；它們還天生偏愛某幾個代號；選擇題用字母比用數字好；小模型先套格式、內容錯的會變多，先想完再套比較好。（[R100](#R100)、[R103](#R103)、[R101](#R101)、[R102](#R102)） | 一樣的毛病。下一步照論文再量兩種：編號換成字母、放到最後面填（待辦 #104）。 |

<a id="lists"></a>
### 清單只放名字與一句說明，要用才載入（簡報：第 4 章「領域清單與技能說明」之後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| DOMAIN.md 每個領域一行，連到它的 SKILLS.md；主 session 只看標題與開頭那一句。 | Agent Skills：SKILL.md 必填的只有名字與說明；啟動時只載入這兩個，內容用到才讀。（[R20](#R20)） | 一樣。 |
| 「/技能名」直接叫技能。 | Claude Code：技能也能用 /名稱 直接叫；舊的自訂指令已經併進技能。（[R22](#R22)） | 一樣。 |
| 第二張清單（每個領域「能幫人做的事」：人會怎麼說、對象、做法）——第二步才做。 | A2A 的 AgentCard：每個技能有 id、名字、說明，加上例句（examples）與關鍵字（tags）。（[R21](#R21)） | 一樣的方向：「人會怎麼說」就是例句。 |
| 文件的格式統一：手冊、知識拓樸、資料地圖、技能規格的開頭都是同一種 YAML（type、title、description、version），文件之間用一般的連結。 | OKF：一個概念一份 Markdown，開頭是 YAML（必填只有 type）；每一層可以有 index.md 先看總覽，文件之間用一般的連結。（[R19](#R19)） | 一樣，照它寫的；我們多寫版本與出處，連結斷掉由程式擋。 |

<a id="knowledge_map"></a>
### 把系統的關係圖給 AI（簡報：第 4 章「知識拓樸」那張圖之後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 資料地圖（知識拓樸）：系統有哪些東西、彼此怎麼關聯；程式照它串資料。 | Grafana 把服務的關係圖給 AI 當背景：重播的一件事，有圖 15 次找對原因、沒有圖只有 1 次（作者說是挑過的單一案例）。GALA（論文）：照服務的關係圖往下找證據。（[R23](#R23)、[R24](#R24)） | 一樣。 |
| 地圖由人寫、改了由程式核對；版本寫在開頭。 | PagerDuty：選 AI 值班工具時，要找會跟著程式變更一起更新的關係圖，而且要能說明為什麼認為兩個服務有關聯。（[R25](#R25)） | 不一樣：業界的圖多半從系統自動產生；我們的系統只有一套、地圖小，人寫還管得住。 |

<a id="runbook"></a>
### 手冊（SOP）帶著查（簡報：第 4 章「排查手冊」之後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 排查手冊：已知的情況由程式照表查，原因照手冊說。 | RCACopilot：每一種警報一個處理程序；Nissist：有排查手冊的事件修復時間短 60%；SOP-Agent：作業程序當成決策圖帶著 agent 走。（[R26](#R26)、[R27](#R27)、[R29](#R29)） | 一樣。 |
| 只留猜測、程式查證；會改狀態的要人確認。 | Meta 先用規則縮到幾百個候選，再讓模型排前五名；Google 把自主程度看成一段路：先輔助調查，再到人核准之後才做（PagerDuty 照它改成分級）。（[R31](#R31)、[R34](#R34)、[R35](#R35)） | 一樣。 |
| 查證時「去哪查」留給 AI，不寫死。 | Free to Look：讓 AI 自己看資料的簡單做法答對 65～77%，程式規定查法的 agent 只有 16～53%（規定的查法常漏掉關鍵證據）；為一個測驗專門做的 agent 換一套資料只剩 5.1%，通用的還有約 38%。（[R28](#R28)、[R37](#R37)） | 一樣：查法不寫死，之後換領域再量。 |
| 手冊全靠人寫；查證過的原因寫回手冊是待辦 #78。 | Google 讓 AI 從事件改進、產生 playbook；Nissist 用過去的處理紀錄補手冊；Diviner 的知識來自審過的事件與負責人的經驗。（[R30](#R30)、[R27](#R27)、[R32](#R32)） | 還沒做。 |
| 找原因的評測（已收起來）：模擬的事件、件數少。 | RCACopilot 預測原因類別的分數（Micro-F1）0.766；Meta 前五名裡有對的 42%；Diviner 完全說對 45%；OpenRCA 原論文最好的只有 11%。（[R26](#R26)、[R31](#R31)、[R32](#R32)、[R36](#R36)） | 不一樣：我們還沒有現場的真實事件，數字不能直接比。 |

<a id="background"></a>
### 背景替人等、到了說一聲（簡報：第 4 章「導航拓樸＋狀態記憶」之後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 追蹤：程式在背景等調度系統的事件，到了推一則；人可以繼續對話。 | LangChain 的 ambient agent：AI 等的是事件、不是人；要人的時候分三種：通知、問人、請人核准。（[R41](#R41)） | 一樣；我們現在只做「通知」，處置請人在調度系統的網頁按。 |
| 提醒：用說的設（「第二站到了跟我說」），程式對時機，對不出來才請 AI 挑。 | ChatGPT Tasks：在對話裡說要提醒，AI 排好排程、到了另外通知；也會照聊過的內容建議提醒，要人同意才設。（[R40](#R40)） | 一樣；我們的時機是事件（到站），不只是時間。 |
| 調度系統推來的事件：程式照手冊查（手冊沒查到原因時不叫 AI）。 | AI 值班工具：事件一觸發就開始查（PagerDuty 的 Paige 可以設成虛擬的值班者）；找到可能的原因後，把發現與證據貼回 Slack 的討論串（Datadog Bits AI SRE）。（[R43](#R43)、[R42](#R42)） | 方向一樣（事件一來就在背景查）；我們由程式照手冊查，只讀、不改調度系統。 |
| 背景做完回到同一段對話。 | Claude Code：子 agent 可以放到背景跑，對話照常；做完自動回報給主對話。（[R11](#R11)） | 一樣。 |

<a id="routing"></a>
### 分派的 AI 只看得到程式組進去的清單（簡報：第 4 章「第一關（第三版）」之後）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 12-20 拆乾淨後角色拿掉領域的字，主 session 看不出 S2 是調度系統的：「那 S2 呢？」26b 3/3 → 0/3。 | Google ADK：協調的 AI 看人說的話與每個子 agent 的名稱與說明，照說明決定轉給誰；說明越貼切越會被選到。（[R09](#R09)） | 一樣：看不到「這裡有調度系統」就分不對。 |
| 補法（12-20，量之前）：程式照領域清單把每個領域的標題填進角色那一句與交辦一節開頭。 | OpenAI Agents SDK：每個 agent 一句 handoff_description，程式接到轉交工具的說明；Claude Code：主 AI 靠每個子 agent 的 description 決定要不要交出去。（[R10](#R10)、[R11](#R11)） | 一樣：由程式從每個專門的自己的說明組。 |
| 寫法二（標題加「管的東西」）與之後的「人會怎麼說」。 | 實務文章：兩個說明幾乎一樣就會選得不穩，每個說明要寫出跟另一個差在哪；Agentforce：主題要清楚、不重疊才分得對；Claude Code：description 寫短，細節放在執行時才載入的指示。（[R15](#R15)、[R12](#R12)、[R11](#R11)） | 一樣的方向。 |
| 小模型的錯：該交辦卻自己答（拆乾淨之後的「那 S2 呢？」）。 | 小模型叫工具失敗，多半是該叫不叫、直接用文字答；110 個 agent 的研究：話說得不完整時，分對的分數掉 16～23 個百分點（量的是大模型）。（[R14](#R14)、[R13](#R13)） | 一樣的毛病；我們每一步都量。 |

<a id="vision"></a>
### 看圖與聽（簡報：第 8 章最後；視覺模態簡報〈接下來〉前面那一張）

| 我們 | 業界／論文怎麼做 | 一樣嗎 |
|---|---|---|
| 通用的 Gemma 4 看圖；程式切格子、放大，AI 只挑格子與框，框回原圖由程式算。 | Gemma 4 自己也能框：回 JSON 的 box_2d，座標是 1000×1000 的格子、要換回原圖的大小。（[R51](#R51)） | 一樣用模型自己框；我們多了程式切格子放大（小字、編號比整張準）。 |
| 只用本機 Ollama 跑得動的模型。 | 其他會指位置的模型：Molmo 2（Ai2，完全開放）回點與追蹤的像素座標；PaliGemma 2 把框寫成位置記號；Moondream 有 /detect、/point。多半要用 transformers 或雲端跑，沒找到在 Ollama 跑的來源。（[R53](#R53)、[R59](#R59)、[R60](#R60)） | 還沒試；Gemma 4 的框不夠時的候選。 |
| 送給模型的圖補白成正方形（待辦 #93：上下誤差的中位數 9.8 → 1.7 cm）。 | Gemma 4 的文件：每張圖可以選字數的預算（70～1120），決定圖縮多小；Keras 的實作照原比例縮放，雲端與 Ollama 怎麼前處理沒寫。（[R52](#R52)） | 文件沒寫的，我們照量到的定。 |
| 之後的用法（數人、看車號…）可能要專門的偵測模型。 | 專門的偵測模型先看授權：YOLO11 是 AGPL-3.0（不開放原始碼就要買企業授權）；RF-DETR 的 Nano～Large 是 Apache 2.0；YOLO-NAS 的預訓練權重限制商用；NVIDIA 的 PeopleNet AMR（機器人高度的相機）與倉庫版 RT-DETR（人、堆高機、棧板）標示可商用。（[R54](#R54)、[R55](#R55)、[R58](#R58)、[R56](#R56)、[R57](#R57)） | 還沒用；要用先看授權。 |
| 聽（凍結）：音檔先用 faster-whisper 轉成文字，再走文字的流程；Ollama 的 Gemma 不能直接聽。 | Gemma 3n 起可以直接聽（每秒 6.25 字、一段最長 30 秒），但要用 Hugging Face 那一類跑法；台灣華語有聯發科的 Breeze-ASR-25（Whisper 微調、Apache 2.0）；語音輸出有 BreezyVoice、Kokoro 中文版。（[R61](#R61)、[R65](#R65)、[R62](#R62)、[R63](#R63)、[R64](#R64)） | 一樣先轉文字；換台灣華語的模型、加語音輸出記在待辦 #37。 |

## 清單（照主題）

### 1. 程式先做、AI 只在需要的地方；小模型（9 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R01"></a>R01 | [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)<br>Anthropic，2024，業界部落格；查於 2026-10-23 | 把 AI 系統分成照寫好的程式路徑跑的「工作流程」，和 AI 自己決定步驟的「agent」；先用最簡單、夠用的做法，真的需要才加複雜度。其中的「分流」是先把輸入分類、再交給專門的處理，適合類別分得開、分得準的情況。<br>要注意：附錄 B 的網址是 /research/building-effective-agents，其他地方是 /engineering/，應是同一篇；頁面上註明 2024 年 12 月之後工具的發展變了很多。 | 手冊涵蓋的走工作流程、沒涵蓋的才交給 AI（調度系統資訊統整規劃書.md 附錄 B）；第一關先分是哪一種話，對照它的分流（框架討論紀錄.md〈role〉第二次）。（簡報：程式先做、AI 只在需要的地方、第一關：先分是哪一種話） |
| <a id="R02"></a>R02 | [Small Language Models are the Future of Agentic AI](https://arxiv.org/abs/2506.02153)<br>NVIDIA Research、Georgia Tech，2025，論文；查於 2026-12-08<br>授權：CC BY 4.0<br>原文：[原文/R02_arXiv-2506.02153v3.pdf](%E5%8E%9F%E6%96%87/R02_arXiv-2506.02153v3.pdf) | 立場論文：agent 裡多數子工作是重複、範圍窄、不用聊天的，小模型夠用、更合適也更省；需要通用對話的地方才用大模型。作者也承認小模型不是每個測驗都贏大模型。<br>要注意：網路上流傳的「最多省 30 倍運算」這類數字，摘要說不是出自論文本文，不要引用。 | 手冊涵蓋的由程式查，小模型只做挑選、寫理由（調度系統資訊統整規劃書.md 附錄 B）。（簡報：程式先做、AI 只在需要的地方） |
| <a id="R03"></a>R03 | [Less is More: Optimizing Function Calling for LLM Execution on Edge Devices](https://arxiv.org/abs/2411.15399)<br>Southern Illinois University、UT Austin，2025，論文；查於 2026-12-08<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 在邊緣裝置上，每次只給模型少數幾個用得到的工具（不用重新訓練），呼叫工具的成功率變好，執行時間最多少 70%、耗電最多少 40%。<br>要注意：數字是論文自己報的，摘要只看了搜尋片段，沒有工具數量與準確度的細節；2024-11 上 arXiv、DATE 2025 收錄，year 填收錄那年。 | 選了領域才載入那個領域的技能（調度系統資訊統整規劃書.md 附錄 B）。（簡報：程式先做、AI 只在需要的地方、這一次的每一站，業界怎麼做） |
| <a id="R04"></a>R04 | [FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance](https://arxiv.org/abs/2305.05176)<br>Chen、Zaharia、Zou，2023，論文；查於 2026-12-08<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 逐級往上：便宜的模型先答，不夠可靠才問貴的；學會每一題該叫哪幾個模型、照什麼順序，在跟最好的單一模型一樣好時，成本最多省 98%。 | 先程式、再小模型，做不到交給人（調度系統資訊統整規劃書.md 附錄 B）。（簡報：程式先做、AI 只在需要的地方） |
| <a id="R92"></a>R92 | [Hybrid Reasoning with Agentforce Builder and Agent Script](https://architect.salesforce.com/docs/architect/fundamentals/guide/hybrid-reasoning-agentforce-builder-agent-script)<br>Salesforce Architects，2026，官方文件；查於 2026-12-22<br>另見：<https://developer.salesforce.com/blogs/2025/10/introducing-hybrid-reasoning-with-agent-script.html> | 新版 Agentforce（2026 年 2 月正式上線）把每一句分成兩條路：對得上寫好的做法，就照做、完全不叫 AI；光靠寫好的做法判不出來，才走有 AI 的那一條。原則是「預設應該是固定的」：能寫成程式的決定就寫成程式，要判斷、要解讀、要把話說出來的才交給 AI。也提醒邊界畫得太死會變得僵硬、難維護、接不住真的對話。<br>要注意：讀了整頁；廠商自己的文件，沒有獨立的量測，頁面沒寫日期。要不要叫 AI 判斷意圖那一步，它自己也註明有時還是要叫。 | 跟我們的五步同一個方向：程式先查、先照手冊做，AI 聽懂話、把結果說清楚，手冊沒有的才開放。（簡報：程式先做、AI 只在需要的地方） |
| <a id="R93"></a>R93 | [Apply generative orchestration capabilities](https://learn.microsoft.com/en-us/microsoft-copilot-studio/guidance/generative-orchestration)<br>Microsoft，官方文件；查於 2026-12-22 | 分三層：不能出錯、不能復原的動作（付款、刪資料）走寫死的流程，不經過 AI 解讀；中間一層讓 AI 做、但人或規則可以攔下來；風險低的（查資料、簡單的多步驟）讓 AI 自己決定怎麼做，大部分的問題屬於這一層。<br>要注意：讀了這一頁的重點段落；它的預設是大的雲端模型，頁面沒有談小模型。 | 會改變狀態的動作一律先問人，跟它的第一、二層一樣；查資料那一層我們反過來——先照手冊，因為用的是本機的小模型。（簡報：程式先做、AI 只在需要的地方） |
| <a id="R94"></a>R94 | [Conversational AI with Language Models (CALM)](https://rasa.com/docs/learn/concepts/calm/)<br>Rasa，官方文件；查於 2026-12-22 | 每一句先由 AI 聽懂人要什麼、轉成幾種固定的指令，再由程式照寫好的流程一步一步做；做法寫在流程裡，AI 不猜。可以用小到 Llama 8B 的微調模型。它批評兩邊：把做法全寫在提示裡會每次決定不一樣，把對話全寫成樹狀圖則人一離題就壞、也難維護。<br>要注意：讀了整頁；廠商自己的說法，頁面沒寫日期。 | 主 session 從清單挑、領域照手冊做，就是這個分工；差別是我們的模型沒有微調。（簡報：程式先做、AI 只在需要的地方） |
| <a id="R96"></a>R96 | [Rethinking Scale: Deployment Trade-offs of Small Language Models under Agent Paradigms](https://aclanthology.org/2026.acl-industry.123/)<br>Proximus Luxembourg（Xinlin Wang），2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R96_2026.acl-industry.123.pdf](%E5%8E%9F%E6%96%87/R96_2026.acl-industry.123.pdf) | 27 個 100 億參數以下的模型、20 份金融資料。比三種做法：只問一次、一個 agent 加工具、好幾個 agent 分工。做得完的比例 99.67% → 79.92% → 72.01%；一個 agent 加工具最划算，好幾個 agent 分工多花很多、好處有限。失敗多半是工具的格式寫錯、挑錯工具、內容塞太長、交辦卡住。建議要有退路：卡住就退回簡單的做法。<br>要注意：讀了摘要、第 4、5 節。題目是金融的問答，不是查即時的系統；沒有比「照寫好的流程做」這一種。 | 支持兩件事：單一迴圈、AI 要做的步驟越少越好。我們的手冊就是把「選技能、填參數」從 AI 手上拿走。（簡報：程式先做、AI 只在需要的地方） |
| <a id="R98"></a>R98 | [Profile-Then-Reason: Bounded Semantic Complexity for Tool-Augmented Language Agents](https://arxiv.org/abs/2604.04131)<br>聖保羅大學（Paulo Akira F. Enabe），2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R98_arXiv-2604.04131v1.pdf](%E5%8E%9F%E6%96%87/R98_arXiv-2604.04131v1.pdf) | AI 先把整個流程寫出來，程式照著執行，核對過程，流程不能用了才請 AI 補一次；平常只叫 AI 兩次、最多三次。跟每一步都問 AI 的做法比，24 組裡 16 組比較準；查資料的題目特別有利，要一路看情況改變做法的題目還是每一步都問比較好。<br>要注意：讀了摘要與限制；四個都是雲端模型，每組 50 題、只跑一次，差不到 10 個百分點的不一定算數。 | 骨架一樣（流程先有、程式照做、真的不行才叫 AI）；差別是我們的流程是人先寫好的手冊，不是 AI 當場寫的。 |

### 2. harness 的骨架（跟 Claude Code 等工具比）（9 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R05"></a>R05 | [HarnessMinusMinus: A Technical Report on Efficient Agent Harnesses](https://arxiv.org/abs/2610.32813)<br>Jiang、Xu、Gao、Zhao，2026，論文；查於 2026-11-18<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 把已經決定好的動作、參數、依賴與守門條件存成「可執行的決策圖」，條件符合就由程式直接執行，需要新的判斷才交回模型，省掉每個工具回來都再問一次模型。論文報的：DeepSeek Harness 在 HumanEval 每題用的字數（token）從 96.28k 降到 11.62k，成功率從 71.43% 升到 85.71%。<br>要注意：11-18 讀的版本標題是〈HarnessMM: Recursive Self-Improvement for Harness Token Efficiency〉，之後的版本改了標題（12-20 對 arXiv）；數字是預印本自己報的、沒有獨立驗證；現在的文件沒有引用，只在 git 3475725。 | 11-18 三階層設計時使用者參考的論文（只當背景）；留下來的是低階執行器：照圖執行、照收據守門、對不上交回模型（agent_core/edg.py；架構說明.md 第 15 節）。（簡報：整個骨架：跟 Claude Code 比） |
| <a id="R06"></a>R06 | [Orchestrate subagents at scale with dynamic workflows（Claude Code 文件）](https://code.claude.com/docs/en/workflows.md)<br>Anthropic，官方文件；查於 2026-10-23 | 工作流程是一份程式（JavaScript）來指揮很多個子 agent：計畫寫在程式裡，下一步做什麼由程式決定、中間結果放在程式的變數，Claude 的上下文只留最後的答案。<br>要注意：文件沒有直接引用這一頁，跟工作流引擎的關係只看時間（10-23 讀、10-24 加）。 | 我們 10-24 也加過工作流引擎、11-17 拿掉（設計筆記與已知限制.md 2.25）；現在「計畫寫成程式、模型只填參數」在有骨架的技能與低階執行器（架構說明.md 第 15、16 節）。（簡報：整個骨架：跟 Claude Code 比） |
| <a id="R07"></a>R07 | [Automate actions with hooks；Hooks reference（Claude Code 文件）](https://code.claude.com/docs/en/hooks-guide.md)<br>Anthropic，官方文件；查於 2026-10-23<br>另見：<https://code.claude.com/docs/en/hooks.md> | hooks 是使用者自己寫的指令，在固定的時間點由 Claude Code 執行，讓某些事一定發生、不靠模型決定；工具執行前的 hook 可以直接擋下（deny）或要人確認（ask）。<br>要注意：是對照、不是來源：我們的確認關卡 10-12 就有（git d1be412），文件沒有引用這一頁。 | 跟我們的確認關卡同一個想法：會改狀態的動作擋不擋由程式決定、要人確認（架構說明.md 3.5 節，agent_core/guard.py）。（簡報：整個骨架：跟 Claude Code 比） |
| <a id="R08"></a>R08 | [Permission modes（Claude Code 文件，含 plan mode）](https://code.claude.com/docs/en/permission-modes.md)<br>Anthropic，官方文件；查於 2026-10-23 | plan mode 先只讀、只做計畫，改檔案要等人核准計畫才開始；核准後切到選的權限模式開始改。<br>要注意：文件沒有直接引用這一頁，跟 Plan 模式的關係只看時間。 | 我們 10 月底也做過 Plan 模式（使用者先看、改計畫，核准後照做），11-18 拿掉（設計筆記與已知限制.md 2.26）；現在會改狀態的單一動作照舊停在確認關卡。（簡報：整個骨架：跟 Claude Code 比） |
| <a id="R68"></a>R68 | [The Instruction Hierarchy: Training LLMs to Prioritize Privileged Instructions](https://arxiv.org/abs/2404.13208)<br>OpenAI（Wallace 等），2024，論文；查於 2026-12-21<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 摘要：模型容易被夾帶的指示與越獄帶走，主要原因之一是把系統提示（應用的開發者寫的）跟不可信的使用者、第三方的字看成一樣重；論文定一個「指示的層級」，衝突時照層級做，用產生的資料教模型不理低層的指示（GPT-3.5 上明顯變穩，一般能力幾乎沒掉）。<br>要注意：只讀了摘要頁；組織與「工具輸出在最低層」是搜尋結果的說法（摘要寫的是「第三方」），沒讀全文確認。 | 主 session 的工具結果帶著外面來的字（檔案、log、調度系統的紀錄）：照舊放在使用者的位置、開頭標【系統回傳】，不升到 system；程式自己寫的話（再問一次、交回重挑、核對的提醒）才用 system（〈role〉第三十一次定了，設計筆記 2.245）。（簡報：整個骨架：跟 Claude Code 比） |
| <a id="R69"></a>R69 | [Understanding and Mitigating Role Spoofing in LLMs](https://arxiv.org/abs/2610.40396)<br>Edelman、Edelman、Goel、Malach，2026，論文；查於 2026-12-21<br>授權：CC BY 4.0<br>原文：[原文/R69_arXiv-2610.40396v1.pdf](%E5%8E%9F%E6%96%87/R69_arXiv-2610.40396v1.pdf) | 摘要：模型常照文字的樣子（內容、寫法）判斷是誰說的，不是照標示的角色（「角色混淆」）；工具結果裡的惡意文字（例：代理讀到的網頁）可以靠這點冒充使用者。模型分辨「誰說的」同時用內容與結構（控制記號、格式）兩種線索；只訓練它不理內容上的夾帶，結構上的冒充還是擋不住；提出用探針（linear probe）偵測。<br>要注意：只讀了摘要頁；2026-10 的 v1。 | 跟「AI 說成使用者說的」是同一件事：程式的話放在使用者的位置，AI 照字的樣子當成人說的。我們用結構的線索（角色寫系統，protocol.program_message）加上開頭的標記（【系統回傳】、【系統核對】、[harness]）；工具結果裡外面的字不升到 system（上一筆）。（簡報：整個骨架：跟 Claude Code 比） |
| <a id="R91"></a>R91 | [Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working)<br>Cognition（Devin；Walden Yan），2026，業界部落格；查於 2026-12-22<br>另見：<https://cognition.ai/blog/multi-agents-working><br>另見：<https://cognition.ai/blog/dont-build-multi-agents> | 前一篇（10 個月前）主張多數人不要做多 agent 的系統；這一篇（2026-04-22）說真的有用的是：好幾個 agent 一起出主意，但動手寫的只有一個，不要好幾個同時寫。<br>要注意：讀了這一篇；前一篇沒有讀原文。 | 跟我們「誰的東西誰寫」一樣：領域 session 去查，本機的檔案只有主 session 寫（框架討論紀錄〈先查再問〉）。 |
| <a id="R95"></a>R95 | [Unhobbling Agent Harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/)<br>Anthropic（Lance Martin），2026，業界部落格；查於 2026-12-22<br>另見：<https://claude.com/resources/articles/harnessing-claudes-intelligence><br>另見：<https://infoq.com/news/2026/12/anthropic-agent-harnesses> | harness 的每一個機制都假設「模型自己做不到這件事」，模型變強之後假設會過期。用一個小的客服測試（Opus 5.5、44 張單）：叫它退款後再查一次訂單，每張單貴約 23%，沒有變好；另外叫一個 AI 檢查每一次用工具，貴約 89%，準確度也沒有變好。要多少機制每個模型不一樣，建議改之前、改之後各跑一次評測，比分數與成本。<br>要注意：2026-12-08；另一篇（2026-04-02）是同一位作者談「假設會過期」。讀了這兩篇與 InfoQ 的報導（12-10）；作者自己說測試是示意用的。The New Stack 那一篇擋住了，沒讀到。 | 提醒我們：機制要量過才留。它量的是很強的模型，我們用小模型，不能直接照搬；我們的核對多半是程式做的，不是再叫一個 AI 檢查。（簡報：程式先做、AI 只在需要的地方） |
| <a id="R99"></a>R99 | [AgentArch: A Benchmark for Evaluating Agent Architectures in Enterprise Workflows](https://aclanthology.org/2026.aacl-long.44/)<br>ServiceNow（Bogavelli 等 3 人），2026，論文；查於 2026-12-22<br>另見：<https://arxiv.org/abs/2509.10769><br>授權：CC BY 4.0<br>原文：[原文/R99_2026.aacl-long.44.pdf](%E5%8E%9F%E6%96%87/R99_2026.aacl-long.44.pdf) | 兩種企業流程、18 種 agent 的組法。簡單的（請假）最好 70.8%，複雜的（客服分派）最好 35.3%；同一件事連做 8 次都對的機會，最高只有 6.34%。最好的組法每個模型不一樣，沒有一種通吃。<br>要注意：讀了摘要與第 4 節；量的多半是大模型（GPT-4.1、Sonnet 4…），不是小模型。 | 說明為什麼要每一題量 3 次、為什麼固定的步驟交給程式：偶爾對不算穩。 |

### 3. 分派：主 session 把事交給哪一個（7 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R09"></a>R09 | [Agent Development Kit: Making it easy to build multi-agent applications；Developer's guide to multi-agent patterns in ADK](https://developers.googleblog.com/en/agent-development-kit-easy-to-build-multi-agent-applications/)<br>Google，2025，業界部落格；查於 2026-12-19<br>另見：<https://developers.googleblog.com/en/developers-guide-to-multi-agent-patterns-in-adk/> | 協調的 agent 看使用者的話、自己的指示，和每個子 agent 的名稱與說明，照說明決定轉給誰（transfer_to_agent），說明越貼切越會被選到。交出去之後由子 agent 回答、協調的就不在迴路裡了，多步驟的事建議把子 agent 包成工具來叫。<br>要注意：「協調者的指示要寫明主要工作是分派」出自第三方的 ADK 教學頁（mauripsale.github.io），不是 Google 原文；摘要說結果裡有 2025 年 4 月的舊文與 2025 年 12 月的指南，沒分清楚哪一句出自哪一篇。 | 主 session 只看程式從每個領域組進去的清單（標題），照它決定交給哪個領域（框架討論紀錄.md〈role〉第三次、第二十三次；設計筆記與已知限制.md 2.243）。（簡報：這一次的每一站，業界怎麼做、分派的 AI 只看得到程式組進去的清單） |
| <a id="R10"></a>R10 | [Handoffs（OpenAI Agents SDK 文件）](https://openai.github.io/openai-agents-python/handoffs)<br>OpenAI，官方文件；查於 2026-12-19 | 分派的 agent 把專門的 agent 放進 handoffs；每個專門的 agent 寫一句 handoff_description，接在轉交工具（transfer_to_<名稱>）的說明後面，告訴模型什麼時候交給它。分派的規則寫在分派 agent 自己的指示裡；預設接手的 agent 拿到整段對話。<br>要注意：搜尋只拿到片段，參數名稱與預設值以完整頁面為準。 | 每個領域一行「管什麼」就是它的 handoff_description，主 session 照它交辦（框架討論紀錄.md〈role〉第三次、第二十三次）。（簡報：這一次的每一站，業界怎麼做、分派的 AI 只看得到程式組進去的清單） |
| <a id="R11"></a>R11 | [Subagents（Claude Code 文件）](https://code.claude.com/docs/en/sub-agents)<br>Anthropic，官方文件；查於 2026-10-23 | 每個子 agent 用自己的指示、工具與上下文做事，做完只把摘要交回主對話，也可以放到背景、做完自動回報；Claude 靠每個子 agent 的 description 決定要不要交出去，建議 description 寫短、細節放在只有它執行時才載入的指示裡。<br>要注意：背景的快捷鍵與環境變數只在 12-18 搜尋到的第三方說明裡看到，官方文件沒確認；同一份文件 10-23 讀、12-18 與 12-20 再查。 | 領域 session 也是自己的上下文、做完把報告交回主 session（架構說明.md 第 17 節）；分派靠說明（框架討論紀錄〈role〉第二十三次）、背景做完另外通知（框架討論紀錄第 4 節的背景回報）都拿它對照。（簡報：整個骨架：跟 Claude Code 比、背景替人等、到了說一聲、分派的 AI 只看得到程式組進去的清單） |
| <a id="R12"></a>R12 | [Legacy Guide: Agentforce Reasoning, Subagents, Instructions, and Actions](https://www.salesforce.com/agentforce/legacy-guide/)<br>Salesforce，業界部落格；查於 2026-12-19<br>另見：<https://developer.salesforce.com/blogs/2025/01/how-to-write-effective-natural-language-instructions-for-agentforce> | 先用每個主題的「分類說明」把人的話分到一個主題（2026 年 4 月起主題改叫子 agent、分的那一步叫 Agent Router），再照那個主題的範圍、指示與動作回應；主題要清楚、不重疊才分得對。<br>要注意：廠商自己的說明頁與部落格，這份是舊版 builder 的說明；摘要提醒確切行為以 Agentforce 開發者文件為準。 | 第一關＝分類、領域的「能幫人做的事」＝主題，很像的兩項要寫出差在哪（框架討論紀錄.md〈role〉第二次）。（簡報：這一次的每一站，業界怎麼做、第一關：先分是哪一種話、分派的 AI 只看得到程式組進去的清單） |
| <a id="R13"></a>R13 | [Scaling Enterprise Agent Routing: Degradation, Diagnosis, and Recovery](https://arxiv.org/abs/2606.17519)<br>Kellen Gillespie 等，2026，論文；查於 2026-12-20<br>授權：CC BY 4.0<br>原文：[原文/R13_arXiv-2606.17519v1.pdf](%E5%8E%9F%E6%96%87/R13_arXiv-2606.17519v1.pdf) | 在 110 個 agent、584 個工具的企業目錄上量：使用者的話說得不完整時，各模型派對的分數（F1）掉 16–23 個百分點；先用向量相似度縮小候選，全規模時拉回 10–11 個百分點。量的是大模型、不是小模型。<br>要注意：預印本；摘要沒寫論文名稱，是照搜尋結果的標題（110 個 agent、企業目錄）對上的，只看了搜尋片段。 | 說明模糊或重疊會派錯、agent 越多越明顯，所以每個領域的那一行要寫清楚管什麼（框架討論紀錄.md〈role〉第二十三次）。（簡報：第一關：先分是哪一種話、分派的 AI 只看得到程式組進去的清單） |
| <a id="R14"></a>R14 | [When Agents Fail to Act: A Diagnostic Framework for Tool Invocation Reliability in Multi-Agent LLM Systems](https://arxiv.org/abs/2601.16280)<br>Donghao Huang 等，2026，論文；查於 2026-12-20<br>授權：CC BY 4.0<br>原文：[原文/R14_arXiv-2601.16280v1.pdf](%E5%8E%9F%E6%96%87/R14_arXiv-2601.16280v1.pdf) | 看 qwen2.5 3B、7B 與 Functionary-Small 這些小模型呼叫工具怎麼失敗：主要是沒去叫、或叫錯；抽樣的失敗多半是「該叫工具卻直接用文字回答」，3B 最明顯。<br>要注意：摘要沒寫論文名稱，是照搜尋結果的標題（Diagnostic Framework）對上的。 | 26b 對追問「該交出去卻自己用文字答」就是這一種（框架討論紀錄.md〈role〉第二十三次）。（簡報：分派的 AI 只看得到程式組進去的清單） |
| <a id="R15"></a>R15 | [Your agent picks the wrong tool…（Claude Code for Non-Coders，網址上的標題）](https://claudecodefornoncoders.substack.com/p/your-agent-picks-the-wrong-tool-its)<br>Claude Code for Non-Coders（Substack），實務文章；查於 2026-12-20 | 選錯工具常常出在說明本身：兩個工具的說明幾乎一樣就會選得不穩；建議每個說明寫出另一個是誰、什麼時候不要用自己。<br>要注意：實務建議，不是對照實驗。 | 每個領域的那一行寫成「管什麼、什麼時候用」，很像的兩項寫出差別（框架討論紀錄.md〈role〉第二次第 3 點、第二十三次）。（簡報：分派的 AI 只看得到程式組進去的清單） |

### 4. 第一關：先分是哪一種話（7 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R16"></a>R16 | [Command Generator；Dialogue Understanding（Rasa CALM 文件）](https://rasa.com/docs/pro/customize/command-generator)<br>Rasa，官方文件；查於 2026-12-19<br>另見：<https://rasa.com/docs/rasa-pro/concepts/dialogue-understanding> | 每件能做的事寫成一個流程；AI 只看對話和最像的幾個流程，回「開始哪個流程、填哪個值、取消、問清楚」這類指令，一個字對到好幾個流程時先問清楚。業務的邏輯寫在流程裡，AI 只能用已有的流程、不能自己編新的。<br>要注意：「collect」是我們文件寫的，搜尋摘要沒提到；摘要說找不到 KnowledgeAnswer 這個指令名稱（舊名是 SearchAndReply）。 | 第一關＝分類、「對嗎？」＝問清楚、清單外的照實說（框架討論紀錄.md〈role〉第二次）；先把要的資料收齊再交辦，對照流程的 collect（第七次）。（簡報：這一次的每一站，業界怎麼做、第一關：先分是哪一種話） |
| <a id="R17"></a>R17 | [System topics；Fallback topic（Microsoft Copilot Studio 文件）](https://learn.microsoft.com/microsoft-copilot-studio/authoring-system-topics)<br>Microsoft，官方文件；查於 2026-12-19<br>另見：<https://learn.microsoft.com/microsoft-copilot-studio/authoring-system-fallback-topic> | 系統主題跟業務主題分開、寫法一樣可以改：對不到時預設請人換句話說最多兩次，再不懂就轉人工；好幾個都像時問「你是說…」，人沒選就走對不到的那一條；出錯時的訊息建議改成白話。<br>要注意：有些頁面還用舊名（copilot、Power Virtual Agents），選單名稱可能不同。 | 對話手冊的非預期狀況：對不到、好幾個都像、在等「對嗎？」時人說了別的（框架討論紀錄.md〈role〉第三次）。（簡報：第一關：先分是哪一種話） |
| <a id="R18"></a>R18 | [Patterns（Rasa 文件）](https://www.rasa.com/docs/reference/primitives/patterns)<br>Rasa，官方文件；查於 2026-12-19 | 對話裡固定會遇到的情況寫成 pattern，例如閒聊是 pattern_chitchat，預設關閉、可以改寫成自由回答。<br>要注意：摘要只確認了閒聊的 pattern；取消、問清楚、做不到也是 pattern 是我們文件寫的，沒在摘要裡核對。 | 改口、取消、問清楚、閒聊、做不到這些「對話的修補」也用跟業務一樣的寫法、跟業務分開（框架討論紀錄.md〈role〉第三次）。（簡報：第一關：先分是哪一種話） |
| <a id="R100"></a>R100 | [Leveraging Large Language Models for Multiple Choice Question Answering](https://arxiv.org/abs/2210.12353)<br>楊百翰大學（Robinson、Rytting、Wingate），2023，論文；查於 2026-12-23<br>另見：<https://iclr.cc/virtual/2023/poster/10737><br>授權：arXiv 預設（不能轉載，只留網址） | 把問題跟選項一起給 AI、讓它只回代號（A、B、C），前提是它能把選項跟代號對在一起，作者叫 symbol binding。把同一題的選項順序換來換去，好的模型大多還是選同一個內容；小的（GPT-2、InstructGPT 的小號）跟亂猜差不多。模型越大、用程式碼或人的回饋訓練過的越好，先給幾個例子也會變好。<br>要注意：讀了第 3、4 節；量的是 2022 年的模型、四選一的科學題，沒有比「填名稱」。 | 我們第一關就是這種題目。26b 的文字跟編號從沒對不上（807 筆 0 次），e4b 807 筆有 28 次、其中 27 次是字對編號錯（待辦 #104）；所以再問一次時改填名稱（設計筆記 2.263）。（簡報：第一關：先分是哪一種話） |
| <a id="R101"></a>R101 | [Lost in Space: Finding the Right Tokens for Structured Output](https://arxiv.org/abs/2502.14969)<br>康乃爾大學（Hamilton、Mimno），2025，論文；查於 2026-12-23<br>授權：CC BY 4.0<br>原文：[原文/R101_arXiv-2502.14969v2.pdf](%E5%8E%9F%E6%96%87/R101_arXiv-2502.14969v2.pdf) | 限定輸出格式時，看起來意思一樣的幾種寫法，準不準差很多，模型越小差越多。選擇題（Llama 3.1 8b、七套題的平均）：回字母 49 分，回數字 1、2、3 只有 38 分；答案前面先換一行變 67 分。建議：每個模型自己量過再決定；用那一種題目慣用的寫法（選擇題用字母）。<br>要注意：讀了全文。八個模型裡沒有 Gemma 4；選擇題那張表只有一個模型；它的「As Word」是 Choice 1、Choice 2，不是有意思的名稱。 | 第一關的清單用的正是數字 1～8。待辦 #104 的下一個要量的：換成字母。我們自己量到的「第一次填名稱反而變差、再問時填名稱才好」也是同一個道理：要自己量，不能猜。（簡報：第一關：先分是哪一種話） |
| <a id="R102"></a>R102 | [The Constraint Tax: Measuring Validity-Correctness Tradeoffs in Structured Outputs for Small Language Models](https://arxiv.org/abs/2605.26128)<br>Jaideep Ray，2026，論文；查於 2026-12-23<br>授權：CC BY 4.0<br>原文：[原文/R102_arXiv-2605.26128v1.pdf](%E5%8E%9F%E6%96%87/R102_arXiv-2605.26128v1.pdf) | 30 億參數以下的小模型，硬性限定格式之後，格式對的從 61.5% 變 100%，答案對的卻從 19.7% 掉到 11.0%；「格式對、內容錯」49.5% → 88.9%。叫工具排行程的題目：只用文字要求格式 91.5%，硬性限定 48.0%。先讓它把題目做完、最後才套格式最好。作者的說法：reason free, constrain late（先自由想，最後才限定）。<br>要注意：讀了第 1～7 節。一個作者的預印本；題目是程式產生的；量的模型比 e4b 小。 | 第一次回覆的格式把編號排在「想法、要做什麼」前面，e4b 常常寫到後面才想清楚，編號已經填了——待辦 #104 的另一個候選：編號放到最後面填。也說明為什麼格式對還要由程式核對內容（`gate.check_pick`、出處的核對）。（簡報：第一關：先分是哪一種話） |
| <a id="R103"></a>R103 | [Large Language Models Are Not Robust Multiple Choice Selectors](https://arxiv.org/abs/2309.03882)<br>清華大學、騰訊（Zheng 等 5 人），2024，論文；查於 2026-12-23<br>另見：<https://github.com/chujiezheng/LLM-MCQ-Bias><br>授權：arXiv 預設（不能轉載，只留網址） | 20 個模型、三套選擇題：模型本來就比較愛選某幾個代號（正確答案平均分配時，llama-30B 選 A 34.6%、選 D 15.8%）；把正確答案都搬到同一個位置，分數差到十幾分。主因是代號那個字本身，不是排在第幾個；叫它一步一步想也修不好。<br>要注意：讀了摘要與第 1、2 節；只引用量到的結果，沒有用它的做法（要模型的機率）。 | e4b 編號對不上的 28 次裡 17 次填的是 1（一般對話）——第一行的代號本來就比較容易被選。所以不能只靠再問一次，要由程式核對，再換一種填法。（簡報：第一關：先分是哪一種話） |

### 5. 兩層、兩張清單、文件的格式（4 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R19"></a>R19 | [Open Knowledge Format（OKF）規格 v0.3](https://raw.githubusercontent.com/open-knowledge-format/open-knowledge-format/main/SPEC.md)<br>Google Cloud，2026，規格；查於 2026-11-18<br>另見：<https://raw.githubusercontent.com/GoogleCloudPlatform/open-knowledge-format/main/SPEC.md> | 給 agent 讀的知識的寫法：一個資料夾的 Markdown，一份一個概念，開頭是 YAML（只有 type 必填）；每一層可以有 index.md，讓 agent 先看總覽再打開要的那一份，文件之間用一般的連結。格式本身也要交代出處、可信度、是否過時、是否現行版本。<br>要注意：各來源對 v0.1 的發表日說法不一（6 月 12 日或 15 日）；v0.2 的原址（GoogleCloudPlatform/open-knowledge-format）已標示搬家、改用 v0.3。 | 技能的規格、資料地圖、排查手冊、對話手冊與對話知識拓樸的開頭都照它寫（YAML 的 type、title、description、version；設計筆記 2.3、框架討論紀錄〈role〉第四次）；不同處是我們多寫版本與出處（review），一個系統一份、一件一節，連結斷掉由程式擋。兩張清單（DOMAIN.md、每個領域的 SKILLS.md）是一般的 Markdown 清單。（簡報：清單只放名字與一句說明，要用才載入） |
| <a id="R20"></a>R20 | [Agent Skills 規格（SKILL.md）](https://agentskills.io/specification)<br>agentskills.io，規格；查於 2026-12-19 | 每個技能一份 SKILL.md，開頭只有 name、description 兩個必填；啟動時只載入每個技能的名稱與說明，用到才讀全文，附的檔案被提到才讀。沒有說明的技能應該略過，因為是說明決定什麼時候叫它。<br>要注意：長度上限、每個技能佔多少字（token）這些數字來自第三方或 Google 的頁面，摘要建議以 agentskills.io 的規格為準。 | 先給清單、挑了才載入全文（框架討論紀錄.md〈role〉第四次、第七次）；我們的 SKILLS.md 一行、tools/<名稱>.md 用到才載入是同一種做法。（簡報：整個骨架：跟 Claude Code 比、這一次的每一站，業界怎麼做、清單只放名字與一句說明，要用才載入） |
| <a id="R21"></a>R21 | [A2A protocol：Agent Card 與 skills（Google Cloud Agent Registry 文件）](https://docs.cloud.google.com/agent-registry/a2a-protocol)<br>Google Cloud，官方文件；查於 2026-12-19 | 每個 agent 用一張 Agent Card 公開自己會的 skills；每一項有 id、name、description，examples 是這一項能處理的範例說法或情境，tags 是關鍵字。<br>要注意：各版本對 tags 是否必填說法不一，摘要建議以 a2a-protocol.org 的規格為準。 | examples 就是「人可能怎麼說」，對照「能幫人做的事」每一件附人會怎麼說（框架討論紀錄.md〈role〉第四次）。（簡報：清單只放名字與一句說明，要用才載入） |
| <a id="R22"></a>R22 | [Skills（Claude Code 文件）](https://code.claude.com/docs/en/skills.md)<br>Anthropic，官方文件；查於 2026-10-23 | 技能是一個有 SKILL.md 的資料夾，附的說明檔用到才載入、腳本是執行而不是載入；舊的自訂指令（/名稱）已併進技能，同名時技能優先。<br>要注意：是對照：文件沒有引用這一頁。 | SKILLS.md 每個技能一行常駐、tools/<名稱>.md 用到才載入（設計筆記 2.3），/技能名 直接叫技能（README〈快速開始〉），是同一類做法。（簡報：整個骨架：跟 Claude Code 比、清單只放名字與一句說明，要用才載入） |

### 6. 資料地圖（知識拓樸）（3 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R23"></a>R23 | [Knowledge Graph as context for LLMs: demonstrating decisive RCA and faster production performance](https://grafana.com/blog/knowledge-graph-as-context-for-llms-demonstrating-decisive-rca-and-faster-production-performance)<br>Grafana，業界部落格；查於 2026-12-14 | 把服務之間的關係圖（知識圖）給 AI 當背景：重播的一件事裡，有圖的 AI 15 次找對原因，只給原始監控資料只有 1 次；作者自己說這是挑過、適合知識圖的單一案例。<br>要注意：廠商部落格、單一案例，沒有獨立驗證。 | 資料地圖（知識拓樸）同一個方向；差別是我們的地圖是人寫的文件，業界多半從系統自動產生（設計筆記與已知限制.md 2.204）。（簡報：把系統的關係圖給 AI） |
| <a id="R24"></a>R24 | [GALA: Graph-Augmented LLM Agents for Root Cause Analysis and Incident Response in Microservices](https://arxiv.org/abs/2608.08968)<br>Yifang Tian 等，2026，論文；查於 2026-12-14<br>另見：<https://arxiv.org/abs/2508.12472><br>授權：CC BY 4.0（早期版本是 CC BY-NC-SA 4.0，限非商用，沒放）<br>原文：[原文/R24_arXiv-2608.08968v1.pdf](%E5%8E%9F%E6%96%87/R24_arXiv-2608.08968v1.pdf) | 微服務的找原因：先用兩種訊號（含指標的排名）提出候選原因，再照服務的關係圖往下找局部的多種證據；作者說在兩個測驗上整體最好。早期版本（2025-08，另見的網址）說在一個公開的測驗上，準確度比之前最好的方法最多高 42.22%。<br>要注意：沒拿到新版的摘要與全文，只看了結論與別篇的引用（新版把系統叫 GALA+）；早期版本「最多高 42.22%」比的基準沒看原文。 | 資料地圖當背景、照圖往下一層查證，方向一樣（設計筆記與已知限制.md 2.204）。（簡報：把系統的關係圖給 AI） |
| <a id="R25"></a>R25 | [The SRE agent playbook](https://pagerduty.com/eng/the-sre-agent-playbook)<br>PagerDuty，業界部落格；查於 2026-12-14 | 選 AI 值班工具時要問它能不能說明為什麼認為兩個服務有關聯，並且找會跟著程式變更一起更新的關係圖。<br>要注意：廠商部落格；摘要只有這一句建議。 | 業界的圖跟著程式自動更新、我們的資料地圖是人寫的，2.204 記成差別（設計筆記與已知限制.md 2.204）。（簡報：把系統的關係圖給 AI） |

### 7. 手冊（SOP）與根因分析（14 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R26"></a>R26 | [Automatic Root Cause Analysis via Large Language Models for Cloud Incidents（RCACopilot）](https://arxiv.org/abs/2305.15778)<br>Microsoft，2024，論文；查於 2026-12-07<br>授權：CC BY 4.0<br>原文：[原文/R26_arXiv-2305.15778v4.pdf](%E5%8E%9F%E6%96%87/R26_arXiv-2305.15778v4.pdf) | 值班工程師替每一種警報寫好處理程序，事件進來先照警報的種類自動收集該看的診斷資料，再由 LLM 預測原因的類別、寫說明；用微軟一年的真實事件量，預測原因類別的分數（Micro-F1）0.766。收資料那一段已經用了四年以上，部署在 30 多個團隊。<br>要注意：作者自己說的限制：只接 OpenAI 的 GPT、評測的標籤是人標的；附錄 B 寫 EuroSys '24，摘要看到的是 arXiv v4（2023-11）。 | 處理程序約等於排查手冊的一節，穩定的部分先交給程式（調度系統資訊統整規劃書.md 附錄 B；設計筆記與已知限制.md 2.204）。（簡報：程式先做、AI 只在需要的地方、手冊（SOP）帶著查） |
| <a id="R27"></a>R27 | [Nissist: An Incident Mitigation Copilot based on Troubleshooting Guides](https://arxiv.org/abs/2402.17531)<br>Microsoft，2024，論文；查於 2026-12-07<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 用 LLM 把沒有結構的排查手冊和過去的處理紀錄整理成一個一個知識節點，值班時理解工程師要做什麼、找相關節點、排步驟；手冊會過時要用處理紀錄補，而且主張半自動、有些步驟由人決定。作者的分析：有排查手冊的事件，修復時間短 60%。<br>要注意：「短 60%」出自當時讀的 PDF（附錄 B 與 git 裡的 04 檔），搜尋摘要只說「明顯縮短」。 | 查法表與建議表、手冊的候選（待辦 #78）、會改狀態的經過確認關卡、沒涵蓋的照實交給人（調度系統資訊統整規劃書.md 附錄 B）。（簡報：手冊（SOP）帶著查） |
| <a id="R28"></a>R28 | [Free to Look, Free to Reason: Simple LLM Harnesses Outdiagnose Hand-Crafted Root Cause Analysis Agents](https://arxiv.org/abs/2610.35767)<br>Tingzhu Bi 等，2026，論文；查於 2026-12-11<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 在 8 個公開資料集挑出的 90 件案例上比：不規定 AI 每一步看什麼的簡單做法（整包資料給模型、讓它自己下 SQL、或用 Codex 自己翻）答對 65-77%，程式規定好查法的已發表 RCA agent 只有 16-53%，因為規定的查法常漏掉決定性的那一筆證據。換強模型主要是變穩；讓它想更久只多幾分，時間卻最多到 7 倍。<br>要注意：65-77% 是三個中等級模型上的數字（PR@1）。 | 查證時「去哪查」一直留給 AI 自己決定（設計筆記與已知限制.md 2.204 第 1 點）；12-11 的報告拿它解釋自由查看的實驗（git 557077b:報告_框架還是模型/報告.md 2.2）。（簡報：手冊（SOP）帶著查） |
| <a id="R29"></a>R29 | [SOP-Agent: Empower General Purpose AI Agent with Domain-Specific SOPs](https://arxiv.org/abs/2501.09316)<br>Anbang Ye 等，2025，論文；查於 2026-12-08<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 把領域的標準作業程序（SOP）用像虛擬碼的白話寫下來，當成決策圖帶著 agent 一步一步走；照好的 SOP，在 ALFWorld 不先給範例就比 AutoGPT 高 66.2%。<br>要注意：數字來自論文摘要與搜尋片段，沒看全文。 | 排查手冊就是一個系統的 SOP，表由程式照著跑（調度系統資訊統整規劃書.md 附錄 B）。（簡報：手冊（SOP）帶著查） |
| <a id="R30"></a>R30 | [AI in SRE: Where and how Google is deploying agentic AI to improve operations](https://cloud.google.com/blog/products/devops-sre/how-google-sre-is-using-agentic-ai-to-improve-operations)<br>Google，業界部落格；查於 2026-12-14 | Google SRE 把 AI 當放大人力的工具、同時保有控制：AI agent 依事件中的使用情況持續改進 playbook 與文件，也能從事件產生新的 playbook；調查與處理（找原因）是最明顯適合 agent 的地方。<br>要注意：部落格裡自主程度那一節的全文沒拿到，人核准的細節來自第三方摘要（InfoWorld、PagerDuty）。 | 手冊先查一樣；「從事件改進手冊」我們還沒做，記成待辦 #78（設計筆記與已知限制.md 2.204）。（簡報：手冊（SOP）帶著查） |
| <a id="R31"></a>R31 | [Leveraging AI for efficient incident response](https://engineering.fb.com/2024/06/24/data-infrastructure/leveraging-ai-for-efficient-incident-response/)<br>Meta，2024，業界部落格；查於 2026-12-14 | 先用規則從程式變更裡縮到幾百個候選，再用 LLM 排出最可能的前五名；用過去的調查回測、只給當時看得到的資料，42% 的調查真正原因在前五名裡。最大的進步來自用過去的事件微調一個 Llama 2（7B）。<br>要注意：公司自己的工程部落格；Meta 也提醒建議錯了會誤導工程師。 | 程式先縮小範圍、AI 只排猜測再查證，方向一樣；差在他們用真實事件回測、我們還是模擬事件（設計筆記與已知限制.md 2.204）。（簡報：手冊（SOP）帶著查） |
| <a id="R32"></a>R32 | [Diviner: Agentic RCA with Human-Governed Adaptation for Large-Scale Infrastructure](https://arxiv.org/abs/2610.21281)<br>Pradipta Ghosh 等，2026，論文；查於 2026-12-14<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 知識來自審過的事件與服務負責人的經驗，由一個主導的 agent 分派其他 agent 往下查；完全說對 45%、方向有用 60%、回答有根據平均 80%。作者強調知識要管、執行要有界線、會長期留下的改動由人控制。<br>要注意：摘要只看了結論那一節；採用後處理變快，作者說沒有證明因果。 | 我們的說對／猜到／證據對上它的三個指標；我們訂的「說對 70%」比它高，因為題目較容易、不能直接比（設計筆記與已知限制.md 2.204）。（簡報：手冊（SOP）帶著查） |
| <a id="R33"></a>R33 | [ORCA-bench: How Ready Are Language Model Agents for Oncall?](https://arxiv.org/abs/2607.28545)<br>Albert Gong 等，2026，論文；查於 2026-12-11<br>授權：CC BY 4.0<br>原文：[原文/R33_arXiv-2607.28545v3.pdf](%E5%8E%9F%E6%96%87/R33_arXiv-2607.28545v3.pdf) | 把通用的寫程式 AI 放進接近正式環境的值班情境：1,079 題找原因，附六天的指標、紀錄、追蹤與原始碼；五個最前沿的 agent 裡最好的，中等題 25.3%、難題 10.0%。7% 到 40% 的報告講出不合理的原因，拿掉讀原始碼的能力準確率會掉。<br>要注意：現在的文件沒有引用（報告 12-17 刪掉，只在 git）；「全部原因都說對」的嚴格指標，兩個來源寫 30.9% 與 30.6%。 | 12-11 用來判斷：我們沒涵蓋的事件說對約 25%，在學界的範圍裡，不是 Gemma 特別差（git 557077b:報告_框架還是模型/報告.md 2.2、2.3）。（簡報：模型：本機的 Gemma 4） |
| <a id="R34"></a>R34 | [AI in SRE: How Google is Engineering the Future of Reliable Operations](https://sre.google/resources/practices-and-processes/ai-engineering-reliable-operations/)<br>Google SRE，實務文章；查於 2026-12-14 | 白皮書把自主程度看成一段路，從人操作的工具一步一步到完全自動；第三方的整理說是先輔助監看與調查，再到人核准後才做的部分自主，長期證明安全才更自主。<br>要注意：分級的細節來自第三方摘要（InfoWorld），白皮書原文沒看。 | 建議只給人看、會改狀態的動作要人確認（設計筆記與已知限制.md 2.204；調度系統資訊統整規劃書.md 第 0 節第 5 條：不控制調度系統）。（簡報：手冊（SOP）帶著查） |
| <a id="R35"></a>R35 | [Understanding AI SRE Agent Autonomy Levels – A Practical Guide](https://www.pagerduty.com/resources/ai/learn/sre-agent-autonomy-levels/)<br>PagerDuty，業界部落格；查於 2026-12-14 | 從 Google SRE 的模型改出來的分級：例如 agent 可以自己調查、寫摘要，但改任何東西之前要等人核准；它也說這不是通用的認證標準。<br>要注意：廠商的說明頁，是第三方對 Google 分級的整理。 | 建議只給人看、會改狀態的動作要人確認（設計筆記與已知限制.md 2.204）。（簡報：手冊（SOP）帶著查） |
| <a id="R36"></a>R36 | [OpenRCA（ICLR 2025）](https://proceedings.iclr.cc/paper_files/paper/2025/file/d29b8d53678015079e1d245c023e49d2-Paper-Conference.pdf)<br>Junjielong Xu 等，2025，論文；查於 2026-12-14<br>授權：CC BY 4.0<br>原文：[原文/R36_OpenRCA_ICLR2025.pdf](%E5%8E%9F%E6%96%87/R36_OpenRCA_ICLR2025.pdf) | 量 LLM 在軟體維運情境找原因能力的公開測驗；原論文裡最好的是 Claude 3.5 搭它的 RCA-agent，只有 11.34%。<br>要注意：機構摘要沒寫（搜尋結果裡有 microsoft/OpenRCA 的 GitHub）。 | 公開測驗上最好只有 11%，所以我們的「說對 70%」不能直接比（設計筆記與已知限制.md 2.204）。（簡報：手冊（SOP）帶著查） |
| <a id="R37"></a>R37 | [From General Agents to RCA Experts: A Self-Evolving Harness for Root Cause Analysis](https://arxiv.org/abs/2608.25661)<br>Haiyu Huang 等，2026，論文；查於 2026-12-14<br>授權：CC BY 4.0<br>原文：[原文/R37_arXiv-2608.25661v1.pdf](%E5%8E%9F%E6%96%87/R37_arXiv-2608.25661v1.pdf) | 專門為 OpenRCA 做的 agent 換到 RCAEval 只剩 5.1%，通用的 agent 還有約 38%：太專用的做法換一套資料就掉很多。<br>要注意：摘要沒寫這兩個數字出自哪一篇，是我們的文件對到 2608.25661 的。 | 這是之後要換領域量、查證時「去哪查」留給 AI 的原因之一（設計筆記與已知限制.md 2.204 第 1 點）。（簡報：手冊（SOP）帶著查） |
| <a id="R38"></a>R38 | [Why Do AI Agents Systematically Fail at Cloud Root Cause Analysis?](https://arxiv.org/abs/2602.09937)<br>Taeyoon Kim 等，2026，論文；查於 2026-12-11<br>授權：CC BY-NC-SA 4.0（限非商用，只留網址） | 用五個模型重跑 OpenRCA，完全答對的只有 3.9% 到 12.5%，並把失敗分成 12 種。<br>要注意：12-14 的搜尋摘要說「之後一篇用五個 LLM 重跑、共 1,675 次」，是不是這一篇是照「五個模型」推的；現在的文件沒有引用。 | 12-11 報告引用，說明找原因對每個模型都難（git 557077b:報告_框架還是模型/報告.md 2.2）。（簡報：模型：本機的 Gemma 4） |
| <a id="R39"></a>R39 | [Best AI SRE tools](https://www.augmentcode.com/tools/best-ai-sre-tools)<br>Augment Code，業界部落格；查於 2026-12-14 | 比較 AI SRE 工具的廠商文章；其中說某家（Resolve）的知識圖設計看起來合理，但沒有獨立驗證。<br>要注意：廠商部落格；摘要只有這一句。 | 2.204 拿它當「廠商說法沒有獨立驗證」的提醒，數字以論文與公司自己的工程部落格為主（設計筆記與已知限制.md 2.204）。 |

### 8. 先查再挑：問題先接上資料，再給 AI（5 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R72"></a>R72 | [CodeS: Towards Building Open-source Language Models for Text-to-SQL](https://arxiv.org/abs/2402.16347)<br>Li 等 10 人，2024，論文；查於 2026-12-22<br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | SIGMOD 2024。把人的問題轉成資料庫查詢（text-to-SQL）。叫模型之前程式先做兩件：① 拿問題裡的字去對資料庫裡真的有的值（先用索引縮到幾百個，再比字），對到的寫進提示——例：問「Jesenik 分行有多少女性開戶」，先對到 district 表的一欄有「Jesenik」；② 只留跟問題有關的表與欄位，提示才不會太長。模型是 1B～15B 的小模型。<br>要注意：讀了引言與第 6 節的整理（細節是工具摘出來的，不是逐字讀）；它的對象是資料庫的欄位與值，我們是車、工作包、站。 | 跟〈先查再挑〉同一種做法：程式先拿句子裡的名字去對系統現在的名單（S2 是工作包），再讓 AI 挑手冊的一節；查到是哪一種，就只列跟它有關的那幾節。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R73"></a>R73 | [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)<br>Anthropic，2025，業界部落格；查於 2026-12-22 | 上下文是有限的，放得越多、能用上的比例越低；好的做法是找「最少、但最有用」的那幾行。資料可以先放好，也可以讓 AI 用到時再查；有些情況混著用最好——先拿一些求快，其他的讓它自己去找（例：Claude Code 先放好 CLAUDE.md，檔案用 glob、grep 找）。 | 先查好的只有「問題裡的名字是什麼」，一個名字一行；知識拓樸與紀錄照舊用到才載入。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R74"></a>R74 | [Large Language Models Can Be Easily Distracted by Irrelevant Context](https://arxiv.org/abs/2302.00093)<br>Shi 等 8 人，2023，論文；查於 2026-12-22<br>另見：<https://proceedings.mlr.press/v202/shi23a.html><br>授權：CC BY 4.0<br>原文：[原文/R74_arXiv-2302.00093v3.pdf](%E5%8E%9F%E6%96%87/R74_arXiv-2302.00093v3.pdf) | 摘要：在數學應用題裡加上無關的句子，模型的表現明顯變差；同一題多答幾次取多數、提示裡叫它不要理無關的話，可以補回一些。<br>要注意：只讀了摘要頁；量的是當時的大模型與數學題。 | 先查到的東西一定要過濾、一圈一圈放大；我們自己也踩過：主 session 看得到背景那幾行時，「第二站到了跟我說」被旁邊一則很像的提醒帶走（〈mc1〉、〈說提醒〉）。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R75"></a>R75 | [The Distracting Effect: Understanding Irrelevant Passages in RAG](https://arxiv.org/abs/2505.06914)<br>Amiraz 等 4 人，2025，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R75_arXiv-2505.06914v1.pdf](%E5%8E%9F%E6%96%87/R75_arXiv-2505.06914v1.pdf) | 摘要：先查再答（RAG）時，查到但沒有用的段落會誤導模型；提出一個量「一段有多會誤導」的方法，換不同的模型都成立；拿挑過的、會誤導的段落去訓練，答對率最多多 7.5%。<br>要注意：只讀了摘要頁。 | 同上一筆：查到的不是越多越好，之後放大範圍（專有名詞、過去的紀錄）時要量「多放了會不會被帶走」。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R76"></a>R76 | [Can Small Language Models Use What They Retrieve? An Empirical Study of Retrieval Utilization Across Model Scale](https://arxiv.org/abs/2603.11513)<br>Sanchit Pandey，2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R76_arXiv-2603.11513v1.pdf](%E5%8E%9F%E6%96%87/R76_arXiv-2603.11513v1.pdf) | 摘要：7B 以下的模型，自己不會的題目就算把有答案的那一段給它，還是有 85～100% 答不出來；問題在用不用得上，不在有沒有查到。<br>要注意：只讀了摘要頁；一個作者的預印本，還沒審查；量的是問答，跟我們的挑選不一樣。 | e4b 更要少給、給準：先查的結果由程式用掉（過濾要列的節、填是哪一個），不是全部丟給 AI 自己看。 |

### 9. 時間感：會變的資料用最新的，不會變的直接答（4 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R77"></a>R77 | [Your LLM Agents are Temporally Blind: The Misalignment Between Tool Use Decisions and Human Time Perception](https://arxiv.org/abs/2510.23853)<br>馬里蘭大學、RELAI.ai（Yize Cheng 等），2026，論文；查於 2026-12-22<br>另見：<https://aclanthology.org/2026.findings-acl.1848/><br>授權：CC BY 4.0<br>原文：[原文/R77_arXiv-2510.23853v2.pdf](%E5%8E%9F%E6%96%87/R77_arXiv-2510.23853v2.pdf) | 多輪對話裡，AI 不知道離上一句過了多久：該重查的拿舊的答，不會變的又一直重查。76 種情境分成變得慢、中、快三級，請人標「該查還是該直接答」：18 個模型沒有時間時跟亂猜差不多（最高 55% 出頭），每一則都標了時間，最好的也不到 65%；在系統提示加一句「注意時間過了多久」幾乎沒用，寫詳細的規則與例子只對很強的推理模型有用。<br>要注意：讀了全文的第 1～4 節（第 2 版）。量的是「該不該再叫工具」，情境是合成的；沒有量 Gemma。 | 「剛問過 S2，再問它現在怎樣」拿舊的話回答，就是它說的第一種毛病。使用者的想法（每個資訊有取得的時間、照種類分有沒有時效、從手冊觸發）裡，種類寫在手冊、由程式判最可靠；只在系統提示提醒，小模型靠不住（框架討論紀錄〈時效〉）。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R78"></a>R78 | [Zep: A Temporal Knowledge Graph Architecture for Agent Memory](https://arxiv.org/abs/2501.13956)<br>Zep AI（Preston Rasmussen 等），2025，論文；查於 2026-12-22<br>另見：<https://github.com/getzep/graphiti><br>授權：CC BY-NC-SA 4.0 | 給 AI agent 用的記憶：每一件事記兩條時間——事情什麼時候發生、什麼時候記進系統——與它在哪一段時間成立；新的跟舊的衝突時，舊的標成失效，不刪掉，所以「現在是什麼」「那時候是什麼」都答得出來。<br>要注意：讀了第 2 節（第 1 版）；公司自己寫的，量的也是自己的產品。授權不能商用，只放網址。 | 我們存過的結果有存的時間；缺的是 AI 自己說過的話是幾點查的、會不會變。先做「幾點查的＋會不會變」，不建知識圖譜。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R79"></a>R79 | [FreshLLMs: Refreshing Large Language Models with Search Engine Augmentation](https://arxiv.org/abs/2310.03214)<br>Google、麻州大學、OpenAI（Tu Vu 等），2023，論文；查於 2026-12-22<br>授權：arXiv.org perpetual non-exclusive license | 把問題照答案多久會變分成不會變、慢慢變（幾年）、很快變（一年以內）與前提就錯的；所有模型不管大小，遇到很快會變的都答不好；把搜尋到的最新資料放進提示，答對率大幅變好。<br>要注意：讀了摘要與第 1、2 節的分類；量的是世界知識，不是系統的即時狀態。 | 「照種類分」跟使用者想的一樣；我們的「很快變」是幾秒到幾分鐘（車在哪、工作包走到哪），不會變的是站名、地圖、文件。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R80"></a>R80 | [AGENTCOST04-BP03 Implement intelligent caching and failure handling for tool results（Agentic AI Lens）](https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentcost04-bp03.html)<br>AWS Well-Architected，2026，業界文件；查於 2026-12-22<br>另見：<https://tianpan.co/blog/2026-04-28-tool-result-cache-stale-data-contract> | 工具的結果要不要重用，照資料多容易變設有效時間：天氣是幾分鐘，不會變的參考資料可以幾小時、幾天。另一篇部落格（tianpan.co）：每個工具都要寫「多容易變」，結果附上是多久以前的，AI 才有機會重查或照實說。<br>要注意：讀了這一頁；它說的是省呼叫，不是答對。部落格是個人寫的，當參考。 | 我們的技能規格本來就有 live（這個技能查的是即時狀態），15 個技能標了；之後手冊每一節寫「時效」，同一件事由文件寫、程式照做。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |

### 10. 查到之後：問的是不是它；做不到的先講（6 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R81"></a>R81 | [Corrective Retrieval Augmented Generation](https://arxiv.org/abs/2401.15884)<br>Shi-Qi Yan、Jia-Chen Gu、Yun Zhu、Zhen-Hua Ling，2024，論文；查於 2026-12-22<br>另見：<https://github.com/HuskyInSalt/CRAG><br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 先查再答的時候，查到的不一定跟問題有關。在回答之前多一步：一個小的評分模型（0.77B，另外訓練的）看查到的每一段跟問題相不相關，分成三種——對：整理過再用；不對：丟掉，改去網路上找；看不準：兩邊都用。四份考題都比直接用查到的好（例：PopQA 多 7.0 個百分點）。<br>要注意：讀了摘要、第 4 節與第 5 節的主要結果（第 3 版）；量的是問答，不是分派。 | 跟使用者說的「找到之後，多確認問題跟檢索到的東西相不相關」同一步。不一樣：它另外訓練一個評分的模型、每一次都評；我們由程式看出兩邊對不起來才問，讓主 session 從選項挑，看不準的問人。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R82"></a>R82 | [A Small Model Asks Better: Fine-Tuning Query Clarification for Retrieval-Augmented Generation](https://arxiv.org/abs/2610.28686)<br>IBM Research（Lihong He、Lucian Popa、Marina Danilevsky），2026，論文；查於 2026-12-22<br>另見：<https://huggingface.co/datasets/ibm-research/ClariEdge><br>授權：CC BY-SA 4.0<br>原文：[原文/R82_arXiv-2610.28686v1.pdf](%E5%8E%9F%E6%96%87/R82_arXiv-2610.28686v1.pdf) | 一句話單獨看很清楚，查到資料之後才發現有好幾種可能，是常見的情況；好的問法是找出不清楚的那個名字，把查到的可能列出來（2～3 個時連各自的答案一起列）。只靠提示叫模型自己判斷「要不要問」很不準：3B 的小模型在查到資料之後只抓到 17%，GPT-4o 也只有 33%；GPT-5.6 Sol 反過來，不用問的也一直問。另外訓練過的 3B 到 96.6%。<br>要注意：讀了第 1、3～5 節（第 1 版）；多輪對話加查到的文件，沒有量 Gemma；訓練小模型是另一條路，我們現在不做。 | 兩件用得上：① 確認的時候列出可能的那幾個給選，不要空問「你是指什麼」；② 不叫 AI 自己判斷「清不清楚」，由程式看出兩邊對不起來（名字是這個領域的、可是句子說的是另一個領域管的東西）才問。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R83"></a>R83 | [Knowing but Not Showing: LLMs Recognize Ambiguity but Rarely Ask Clarifying Questions](https://arxiv.org/abs/2605.25284)<br>康乃爾大學（Jinyan Su、Claire Cardie），2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R83_arXiv-2605.25284v1.pdf](%E5%8E%9F%E6%96%87/R83_arXiv-2605.25284v1.pdf) | 10 個模型：直接問「這句清不清楚」，多半看得出來（不清楚的認出六到八成）；可是叫它回答時幾乎都直接答，不會主動問（最高也只有約 5% 會問）。把查到的資料放進去，答對變多，但更不會問清楚。<br>要注意：讀了摘要與第 1、4 節（第 1 版）；量的是一般知識的問答。 | 就是「tb1 的容器有在跑嗎？」那一句：多寫一行「tb1 是調度系統的車」，e4b 就直接去查車。所以查到之後要由程式另外問一題，不能等 AI 自己提出來。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R84"></a>R84 | [Don't Start What You Can't Finish: A Counterfactual Audit of Support-State Triage in LLM Agents](https://arxiv.org/abs/2604.16752)<br>Eren Unlu，2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R84_arXiv-2604.16752v1.pdf](%E5%8E%9F%E6%96%87/R84_arXiv-2604.16752v1.pdf) | 同一件事改成四種情況：可以做、要先問清楚、缺權限或工具、現在做不到。沒有特別說明時，不該直接做的有 41.7% AI 還是硬做；把這四種寫進提示、請它先挑一種，降到 8.3%。只請它說「多有把握」不夠：不硬做了，但分不出是哪一種。<br>要注意：讀了摘要、第 5 節與限制（第 1 版）；一個作者、一個大模型、32 題，都在同一段對話裡量（作者自己說是上限）。小模型要自己量。 | 支持使用者說的「先提醒它現在無法派送，未來有的時候再拿掉」：做不到的寫在領域文件最上面，之後變成手冊的一節（挑到就直接說做不到）。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R85"></a>R85 | [LLM Command Generators；Deprecated components（Rasa 文件）](https://rasa.com/docs/reference/config/components/llm-command-generators)<br>Rasa，官方文件；查於 2026-12-22<br>另見：<https://rasa.com/docs/reference/config/components/deprecated-components><br>另見：<https://rasa.com/docs/pro/customize/command-generator> | 叫 AI 之前，程式先拿人說的話去對每一件能做的事，只把最像的幾件放進提示；建議用的版本只叫一次 AI，回一串指令，其中一個是「一句話可能對到好幾件時，把可能的列成選項問清楚」。另一種分好幾步問的版本，當初是為了便宜、比較小的模型設計的，現在標成淘汰，4.0 會拿掉（沒寫原因）。<br>要注意：讀了這三頁；怎麼挑出「最像的幾件」那一節沒讀到，列出選項之後怎麼問人也沒寫。 | 就是使用者第五十三次說的順序：程式在 AI 看到之前先檢查、把選項給它，在主 session 一次處理完。我們多一層：選完由程式核對，選的跟挑的領域不一樣時照選的。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |
| <a id="R86"></a>R86 | [Degradation of Multi-Task Prompting Across Six NLP Tasks and LLM Families](https://www.mdpi.com/2079-9292/14/21/4349)<br>Federico Di Maio、Manuel Gozzi，2025，論文；查於 2026-12-22<br>另見：<https://doi.org/10.3390/electronics14214349><br>授權：CC BY 4.0<br>原文：[原文/R86_electronics-14-04349.pdf](%E5%8E%9F%E6%96%87/R86_electronics-14-04349.pdf) | 一個提示裡從一件事一件一件加到六件（整理成 JSON、翻譯、情感、情緒、主題、找名稱），看會掉多少。六個小模型不一樣，沒有通用的規則。Gemma 3 4B：兩件時，兩種順序都沒事；再往上加，要看懂意思的兩件（情緒、主題）會垮——照一種順序是加到第六件（情緒 31.1% → 1.5%、主題 38.4% → 3.2%），順序倒過來時情緒一加進去（第三件）就垮。作者說撐不撐得住跟模型的設計比較有關，不只是大小。<br>要注意：讀了摘要與 Gemma 3 4B 的兩節（數字對過原文與圖 9）；倒過來那一組，內文的數字跟圖 19 對不上（內文寫情緒 24.2% → 2.7%，圖上第三件時就是 0.2%），所以只寫趨勢。量的是 Gemma 3，不是我們用的 Gemma 4，也不是分派。 | 我們一次回覆只從一件判斷加到兩件，這篇的結果是還好的那一段；但 e4b 是別的模型，還是自己量（〈再確認〉的小實驗）。提醒的是不要一直往同一次回覆裡加。（簡報：先查再挑、知道資料是幾點的、查到了再確認） |

### 11. 背景替人等、提醒、主動回報（4 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R40"></a>R40 | [Scheduled tasks in ChatGPT（ChatGPT Tasks 說明頁）](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt)<br>OpenAI，2025，官方文件；查於 2026-12-18 | 在一般對話裡說要提醒、或要定期做的事，ChatGPT 就排一個排程，到了另外通知；也會依聊過的內容建議提醒，要人同意才設。排程可以暫停、改、刪。<br>要注意：說明頁有好幾個網址版本（都是 10291617）；同時能有幾個，各來源不同（25 或測試期的 10）；year 是 2025 年 1 月上線的報導，現在的介面可能變了。 | 用說的設提醒、到了另外通知、不打斷對話（框架討論紀錄第 4 節的背景回報）。（簡報：背景替人等、到了說一聲） |
| <a id="R41"></a>R41 | [Introducing ambient agents（含 Agent Inbox）](https://blog.langchain.com/introducing-ambient-agents)<br>LangChain，2025，業界部落格；查於 2026-12-18 | ambient agent 等的是事件、不是人：盯著事件在背景處理；要人的時候放進 Agent Inbox，分通知、問人、請人核准三種，因為全自動的背景 agent 不能保證不出錯。<br>要注意：摘要說 LangChain 2025 年 1 月的文章提出這三種，沒寫是哪個網址，這裡選結果裡的〈Introducing ambient agents〉；來源多是 LangChain 自己的部落格。 | 背景替人等、需要人時另外通知或問（框架討論紀錄第 4 節的背景回報）。（簡報：背景替人等、到了說一聲） |
| <a id="R42"></a>R42 | [Bits AI SRE（Datadog）](https://datadoghq.com/blog/bits-ai-sre/)<br>Datadog，業界部落格；查於 2026-12-18<br>另見：<https://docs.datadoghq.com/bits_ai/managing_incidents> | 找到可能的原因後，把發現與證據貼回 Slack；工程師也可以在事件的頻道叫它開始查，進度回在討論串。<br>要注意：摘要沒指出這段出自部落格還是文件頁。 | 警報一來在背景查、貼回那一件事自己的討論串、修不修由人定（框架討論紀錄第 4 節的背景回報）。（簡報：背景替人等、到了說一聲） |
| <a id="R43"></a>R43 | [Paige (SRE Agent)（PagerDuty 文件）](https://support.pagerduty.com/docs/sre-agent)<br>PagerDuty，官方文件；查於 2026-12-18 | 可以設成虛擬的值班者，事件一觸發就開始調查。<br>要注意：摘要只有一句。 | 警報一來就在背景開始查，對照我們推來的事件先在背景整理（框架討論紀錄第 4 節的背景回報）。（簡報：背景替人等、到了說一聲） |

### 12. 系統怎麼成長：留過程、整理經驗、改手冊（4 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R87"></a>R87 | [Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models](https://arxiv.org/abs/2510.04618)<br>史丹佛、SambaNova、柏克萊（Qizheng Zhang 等 13 人），2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R87_arXiv-2510.04618v3.pdf](%E5%8E%9F%E6%96%87/R87_arXiv-2510.04618v3.pdf) | 把給模型看的字當成會長大的手冊，分三個角色：做事的、檢討的、整理的。一次只加或改幾條，不整份重寫——每次整份重寫會越寫越短、把細節丟掉；另外有一步比對意思、把重複的合起來刪掉。<br>要注意：讀了摘要與第 3 節（第 3 版）。我們當時記的「缺點是只加不刪」是錯的：它有去掉重複的那一步。 | 〈成長〉：強模型整理出來的一次只改幾條、每一條附案件，定期合併與刪。 |
| <a id="R88"></a>R88 | [ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory](https://arxiv.org/abs/2509.25140)<br>Google 等（Siru Ouyang 等 17 人），2026，論文；查於 2026-12-22<br>另見：<https://research.google/blog/reasoningbank-enabling-agents-to-learn-from-experience/><br>授權：arXiv 預設授權（只有 arXiv 能散布，只留網址） | 從成功與失敗的經過都整理出通則，之後遇到類似的事拿來用；比存一長串原始過程、或只存成功的做法好。<br>要注意：讀了摘要（第 2 版）。 | 〈成長〉：失敗的一樣留；給模型看的是整理過的，不是原始過程。 |
| <a id="R89"></a>R89 | [MemCollab: Cross-Model Memory Collaboration via Contrastive Trajectory Distillation](https://arxiv.org/abs/2603.23234)<br>賓州州立大學等（Yurui Chang 等 4 人），2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R89_arXiv-2603.23234v2.pdf](%E5%8E%9F%E6%96%87/R89_arXiv-2603.23234v2.pdf) | 從一個模型整理出來的經驗，直接給另一個模型用，表現可能變差：裡面混著那個模型自己的習慣。它的做法是拿不同模型的經過對照，只留跟模型無關的。<br>要注意：讀了摘要（第 2 版）；論文頁沒有寫發表在哪裡，當預印本看。 | 強模型寫的手冊一定要用 Gemma 4 考過才算數。 |
| <a id="R90"></a>R90 | [Automations and annotation queues（Datadog LLM Observability）](https://www.datadoghq.com/blog/automations-annotation-queues/)<br>Datadog，2026，業界部落格；查於 2026-12-22<br>另見：<https://docs.datadoghq.com/llm_observability/investigate/annotation_queues/> | 用規則把要人看的紀錄自動挑出來——評分沒過、使用者按倒讚、出錯、太慢、固定抽幾成——放進要標註的清單；人標過的匯出成資料集，拿來測試。<br>要注意：讀了部落格（2026-03-23）與說明文件；廠商自己的產品。 | 〈成長〉的 👍／👎 與「有問題的不刪」：挑出來的之後變成評測的題目。 |

### 13. 最佳化（之後的基因演算法）（1 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R44"></a>R44 | [Large Language Models for Supply Chain Optimization（OptiGuide）](https://arxiv.org/abs/2307.03875)<br>Microsoft Research，2023，論文；查於 2026-12-18<br>授權：CC BY 4.0<br>原文：[原文/R44_arXiv-2307.03875v2.pdf](%E5%8E%9F%E6%96%87/R44_arXiv-2307.03875v2.pdf) | LLM 不自己算最佳化：把人問的「如果…會怎樣」改成最佳化程式的輸入、重跑求解器，再解釋結果；已用在 Azure 供應鏈的伺服器部署規劃，回答規劃人員的 what-if 問題。 | 之後的基因演算法最佳化照這個分工：算的是最佳化，AI 只說明、把「如果…」改成輸入請它重算（調度系統資訊統整規劃書.md 第 0 節第 7 條；待辦清單.md #33）。（簡報：程式先做、AI 只在需要的地方） |

### 14. 選模型與可靠度（9 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R45"></a>R45 | [Gemma 4（Google DeepMind 模型頁）](https://deepmind.google/models/gemma/gemma-4/)<br>Google DeepMind，官方文件；查於 2026-12-11 | Google 自己的表：呼叫工具的測驗 τ2-bench（Retail）31B 86.4%、26B A4B 85.5%，差不到一分；寫程式 LiveCodeBench v6 是 80.0% 對 77.1%。26B 每次只動用 3.8B 參數、主打快，31B 主打品質。<br>要注意：廠商自己報的單一測驗，看不出長的多步驟迴圈穩不穩。 | 26b 當主要模型；31b 放在哪裡用還在想（待辦清單.md #70：沒涵蓋的事件 31b 11/15、26b 4/15，但慢 2～2.8 倍）；12-11 報告 2.1 引用。（簡報：模型：本機的 Gemma 4） |
| <a id="R46"></a>R46 | [Gemma 4 dense by default: why your local agent doesn't want the MoE（網址上的標題）](https://dev.to/rome1/gemma-4-dense-by-default-why-your-local-agent-doesnt-want-the-moe-4pgd)<br>DEV Community（個人），實務文章；查於 2026-12-11 | 主張本機的互動 agent（多輪用工具、改程式）預設該用 31B dense、不是 26B MoE：MoE 每個字動用的參數不固定，長的工具迴圈裡每一步比較難預測；而且記憶體還是要放全部參數。<br>要注意：意見文章、沒有量測。 | 我們量到 31b 在要自己找原因的事件好很多（待辦清單.md #70），跟這個看法一致，但主要模型仍是 26b。（簡報：模型：本機的 Gemma 4） |
| <a id="R47"></a>R47 | [Gemma4 crashes on tool calling on x86（ollama/ollama issue #17568）](https://github.com/ollama/ollama/issues/17568)<br>Ollama（GitHub issue），實務文章；查於 2026-12-11 | 有人回報用 gemma4（試了 26b-a4b 與 e4b）跑 agent，一呼叫工具 Ollama 就當掉。<br>要注意：現在的文件沒有引用；摘要說這類問題多在 2026 年春天、Ollama 0.20 左右的版本，之後可能修好了。 | 我們不用 Ollama 的呼叫工具功能：AI 只在程式給的固定格式裡填空、思考模式關掉，所以看到的不穩是「同一件事時對時錯」（git 557077b:報告_框架還是模型/報告.md 2.1）。（簡報：模型：本機的 Gemma 4） |
| <a id="R48"></a>R48 | [gemma-4-26b and gemma-4-31b opencode interaction issues leading to tool loops/failures（anomalyco/opencode issue #21034）](https://github.com/anomalyco/opencode/issues/21034)<br>OpenCode（GitHub issue），實務文章；查於 2026-12-11 | 有人用 RTX 5090 跑 Gemma 4 26B／31B，只要用到工具就無限迴圈；另一人說聊天很好、用工具很不穩。<br>要注意：現在的文件沒有引用。 | 12-11 報告 2.1 拿它說明別人也遇到 Gemma 4 用工具不穩（git 557077b:報告_框架還是模型/報告.md）。（簡報：模型：本機的 Gemma 4） |
| <a id="R49"></a>R49 | [Running OpenCode with Gemma 4 26B on macOS via llama.cpp - fixing tool calling（GitHub gist）](https://gist.github.com/daniel-farina/87dc1c394b94e45bb700d27e9ea03193)<br>個人（GitHub gist），實務文章；查於 2026-12-11 | Gemma 4 把要呼叫工具的資料寫進思考的欄位、回覆內容是空的，程式收不到；換成 llama.cpp 才好。<br>要注意：個人經驗；現在的文件沒有引用。 | 我們把思考模式關掉、只讓 AI 填固定格式（git 557077b:報告_框架還是模型/報告.md 2.1）。（簡報：模型：本機的 Gemma 4） |
| <a id="R50"></a>R50 | [Qwen vs Gemma: local LLM coding agent test（網址上的標題）](https://www.epam.com/insights/ai/blogs/qwen-vs-gemma-local-llm-coding-agent-test)<br>EPAM，業界部落格；查於 2026-12-11 | 在一個 15k 行的應用上實測本機的寫程式 AI：本機的 Gemma 屬於「會整個當掉」那一級，gemma-26b 兩次都是 0.0%。<br>要注意：非正式的測試、硬體與 harness 不同；現在的文件沒有引用。 | 12-11 報告 2.1 引用，說明不是只有我們遇到（git 557077b:報告_框架還是模型/報告.md）。（簡報：模型：本機的 Gemma 4） |
| <a id="R70"></a>R70 | [RULER: What's the Real Context Size of Your Long-Context Language Models?](https://arxiv.org/abs/2404.06654)<br>NVIDIA（Hsieh 等 8 人），2024，論文；查於 2026-12-21<br>另見：<https://github.com/hsiehjackson/RULER><br>授權：CC BY 4.0<br>原文：[原文/R70_arXiv-2404.06654v3.pdf](%E5%8E%9F%E6%96%87/R70_arXiv-2404.06654v3.pdf) | COLM 2024。只在一長串字裡找一句話（大海撈針）的測法太淺，改用長度與難度都能控制的合成題（找好幾根針、多跳追蹤、彙整）。模型標的上限都在 32K 以上，17 個長上下文的模型只有一半在 32K 還守得住。「有效長度」：表現還高過一條固定門檻（Llama2-7B 在 4K 的分數 85.6）的最長長度；幾乎每個模型都在標的上限之前就掉到門檻以下。<br>要注意：讀了摘要頁與第 3 節的門檻；v3（2024-08）。 | 〈ctx〉（2026-12-21 的草案）照這個想法：題目不變、只改長度，找 e4b 開始掉之前的那一級（我們叫安全長度）；模型能放的上限（我們設的 32768）不能直接當成好用的長度。 |
| <a id="R71"></a>R71 | [Context Length Alone Hurts LLM Performance Despite Perfect Retrieval](https://arxiv.org/abs/2510.05381)<br>Du、Tian 等 10 人（UIUC、Amazon 等），2025，論文；查於 2026-12-21<br>授權：CC BY 4.0<br>原文：[原文/R71_arXiv-2510.05381v1.pdf](%E5%8E%9F%E6%96%87/R71_arXiv-2510.05381v1.pdf) | Findings of EMNLP 2025。5 個模型（兩個小的 Llama-3.1-8B、Mistral-7B，與 GPT-4o 等）做數學、問答、寫程式：就算該用的資料都找得到，輸入一變長，表現還是掉 13.9%～85%，長度都還在模型標的上限之內。墊的字換成空白、甚至全部遮住只讓模型看有用的字，照樣會掉；把有用的資料都放在問題正前面也一樣。建議先讓模型把要用的資料抄一遍再解題（長的變成短的）。<br>要注意：讀了摘要與第 3、4 節的做法；v1（2025-10）。 | 〈ctx〉（2026-12-21 的草案）：先用跟題目無關的文章墊長系統提示；e4b 在哪一級開始掉，那一級再用空白墊一次（這篇的對照做法），分得出是長度還是墊的內容。 |
| <a id="R97"></a>R97 | [Beyond Accuracy: A Qualitative Error Analysis of SLM Agents in Multi-Hop QA](https://ceur-ws.org/Vol-4307/paper12.pdf)<br>那不勒斯菲里德里克二世大學（Pelosi 等 4 人），2026，論文；查於 2026-12-22<br>授權：CC BY 4.0<br>原文：[原文/R97_CEUR-Vol-4307_paper12.pdf](%E5%8E%9F%E6%96%87/R97_CEUR-Vol-4307_paper12.pdf) | 三個小模型自己決定怎麼查維基百科來回答（邊想邊用工具）。Gemma 4 e4b 75 題對 39 題（52.0%）：簡單的 72%，難的 44%；雲端的大模型 73.3%。e4b 錯的方式最分散：查錯頁、兩步接不起來、編答案、說找不到（其實就在它讀到的內容裡）都有。<br>要注意：讀了結果與結論；只有 75 題，作者自己說是參考用，三個小模型之間的差多半不顯著；用 Q4 量化、另一個大陸的模型當裁判。 | 我們用的就是 e4b。它說明為什麼不能放著讓它自己一路查：先把要查什麼、查哪裡寫好，它只要挑與說。 |

### 15. 看圖（10 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R51"></a>R51 | [Image understanding（Gemma 文件）](https://ai.google.dev/gemma/docs/capabilities/vision/image)<br>Google，官方文件；查於 2026-12-02 | Gemma 4 可以做物體偵測，回 JSON：每個物體一個 box_2d 和名稱；座標是相對 1000×1000 格子的值，要換回原圖的大小。<br>要注意：印尼文版的同一頁是除以 1024，摘要沒確認哪個對；框的順序是我們實測的，摘要沒寫。 | 我們照它用 Gemma 4 自己的偵測框；實測 Ollama 的 Gemma 4 回 0～1000 的格子、順序 [ymin, xmin, ymax, xmax]（63 次，另一種順序 3 次）（設計筆記與已知限制.md 2.127；視覺模態說明.md 5.2）。（簡報：看圖與聽） |
| <a id="R52"></a>R52 | [Vision understanding（Gemma 文件）](https://ai.google.dev/gemma/docs/capabilities/vision)<br>Google，官方文件；查於 2026-12-19<br>另見：<https://keras.io/keras_hub/api/models/gemma4/gemma4_image_converter> | 圖片可以選用多少字（token）的預算：70、140、280、560、1120，決定圖縮放多少；Keras 的 Gemma 4 轉換器照原比例縮放到最近的合法大小。雲端版怎麼前處理、預設多少沒有公開。<br>要注意：「照比例縮放」出自 Keras 的實作頁；Ollama 這一端怎麼做沒查（視覺模態說明第 5 節也這樣寫）。 | 我們送給模型的圖一律補白成正方形、置中，框再換回原圖（視覺模態說明.md 5.2）。（簡報：看圖與聽） |
| <a id="R53"></a>R53 | [MolmoPoint；Molmo 2（Ai2）](https://allenai.org/blog/molmopoint)<br>Ai2，2026，業界部落格；查於 2026-12-02<br>另見：<https://arxiv.org/abs/2601.10611><br>另見：<https://arxiv.org/abs/2603.28069><br>授權：兩篇論文都是 CC BY 4.0（部落格只留網址）<br>原文：[原文/R53_arXiv-2601.10611v4.pdf](%E5%8E%9F%E6%96%87/R53_arXiv-2601.10611v4.pdf)<br>原文：[原文/R53_arXiv-2603.28069v1.pdf](%E5%8E%9F%E6%96%87/R53_arXiv-2603.28069v1.pdf) | Ai2 完全開放（模型、程式、資料）的看圖模型：Molmo 2（2026 年 1 月）能回像素的點與追蹤；MolmoPoint（2026 年 3 月）改成直接選出含有目標的影像區塊，不用寫座標文字，MolmoPoint-GUI-8B 在 ScreenSpot-Pro 61.1。<br>要注意：數字是 Ai2 自己報的；兩篇 arXiv 各對到哪個模型是照日期推的；我們沒有實際試。 | Gemma 4 自己的偵測框不夠時的候選之一（不是中國的模型；多半要用 transformers 跑、不是 Ollama）（框架討論紀錄 12-02：查了能指位置、不是中國的模型）。（簡報：看圖與聽） |
| <a id="R54"></a>R54 | [Ultralytics License（YOLO 的授權）](https://ultralytics.com/license)<br>Ultralytics，官方文件；查於 2026-12-02 | YOLO11 預設是 AGPL-3.0，連訓練出來的模型也是；不開放整個系統的原始碼，就要另外買企業授權。<br>要注意：來源多是 Ultralytics 自己或經銷商；價格與合約條款沒查。 | 專門的物體偵測模型跟 Gemma 分工時的授權比較（待辦清單.md #35）。（簡報：看圖與聽） |
| <a id="R55"></a>R55 | [RF-DETR Model Licensing and Pricing](https://roboflow.com/model-licenses/rf-detr)<br>Roboflow，官方文件；查於 2026-12-02 | RF-DETR 偵測模型的 Nano、Small、Medium、Large 與 rfdetr 套件是 Apache 2.0；其他大小（Roboflow 這頁說 Atto、Femto、Pico、XL、2XL）用 Roboflow 自己的 Platform Model License 1.0。<br>要注意：哪些大小是 Platform Model License，各來源說法不同（PyPI 只列 XL、2XL）。 | 可商用的候選：Nano～Large 是 Apache-2.0（待辦清單.md #35）。（簡報：看圖與聽） |
| <a id="R56"></a>R56 | [PeopleNet AMR（NVIDIA NGC 模型卡）](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/tao/models/peoplenet_amr)<br>NVIDIA，官方文件；查於 2026-12-02 | 給移動機器人用的人員偵測（人、包包、臉），相機通常裝在約 2 到 5 英尺高、90 度、廣角；TAO 的版本標示可商用。<br>要注意：授權條文本身沒讀；論壇對基礎權重能不能轉賣有不同說法。 | 機器人高度的相機、標示可商用（NVIDIA Open Model License，條款要讀原文）（待辦清單.md #35）。（簡報：看圖與聽） |
| <a id="R57"></a>R57 | [RT-DETR 2D Warehouse（NVIDIA NGC 模型卡）](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/tao/models/rtdetr_2d_warehouse)<br>NVIDIA，官方文件；查於 2026-12-02 | 倉庫用的偵測模型，類別有人、Nova_Carter、搬運車、堆高機、棧板；標示可商用，受 NVIDIA Open Model License 規範。<br>要注意：訓練資料含 OpenImage 的標註，那部分的條款也要看。 | 倉庫裡的人、搬運車、堆高機、棧板的候選（待辦清單.md #35）。（簡報：看圖與聽） |
| <a id="R58"></a>R58 | [YOLO-NAS Model Licensing and Pricing](https://roboflow.com/model-licenses/yolo-nas)<br>Roboflow（模型是 Deci 的），實務文章；查於 2026-12-02 | YOLO-NAS 的程式是 Apache 2.0，但 Deci 提供的預訓練權重是另外的授權、限制商用（要 Deci 同意）。<br>要注意：不是 Deci 的原文；有論壇引用授權檔說連架構都只限研究，跟 Apache 2.0 的說法衝突，要讀 SuperGradients 的 LICENSE.YOLONAS。 | YOLO-NAS 的預訓練權重限制商用，所以不是候選（待辦清單.md #35）。（簡報：看圖與聽） |
| <a id="R59"></a>R59 | [Object detection with the PaliGemma 2 model（PyImageSearch，網址上的標題）](https://pyimagesearch.com/2025/04/14/object-detection-with-the-paligemma-2-model/)<br>PyImageSearch，2025，教學；查於 2026-12-02 | PaliGemma 把偵測結果寫成文字：四個位置記號（正規化的框座標）再接物體的名稱；範例用 transformers 載入。<br>要注意：教學文章；搜尋沒找到在 Ollama 跑的來源。 | 候選之一，要用 transformers 跑、不是 Ollama（框架討論紀錄 12-02：查了能指位置、不是中國的模型）。（簡報：看圖與聽） |
| <a id="R60"></a>R60 | [Find objects in images（OpenRouter cookbook）](https://openrouter.ai/docs/cookbook/image-understanding/find-objects-in-images)<br>OpenRouter，教學；查於 2026-12-02 | Moondream 模型在一般的對話請求裡支援 /detect 與 /point 兩個指令，例如 /detect 一個物體名稱，回每個找到的框。<br>要注意：只看到透過 OpenRouter 或 Hugging Face 的用法，Ollama 能不能跑沒確認。 | 候選之一（框架討論紀錄 12-02：查了能指位置、不是中國的模型）。（簡報：看圖與聽） |

### 16. 語音（5 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R61"></a>R61 | [Audio understanding（Gemma 文件）](https://ai.google.dev/gemma/docs/capabilities/audio)<br>Google，官方文件；查於 2026-12-02 | 從 Gemma 3n 起可以直接把聲音放進提示，每秒 6.25 個字（token）、一段最長 30 秒；Gemma 4 的 E2B、E4B、12B 文件寫能做語音辨識與翻譯，但用的是 Hugging Face 那一類的跑法、不是 Ollama。 | 語音只當入口與出口，以後模型能直接聽也保留轉文字（待辦清單.md #37）。（簡報：看圖與聽） |
| <a id="R62"></a>R62 | [Breeze-ASR-25（MediaTek Research 的語音轉文字模型；Digitimes 報導）](https://www.digitimes.com/news/a20250701PD240.html)<br>MediaTek Research，2025，實務文章；查於 2026-12-02<br>另見：<https://huggingface.co/shdennlin/breeze-asr-25-ct2> | 聯發科的研究單位以 Apache 2.0 釋出的語音轉文字模型，從 Whisper-large-v2（1.55B 參數）微調；訓練資料各來源的授權不同（例如 CC0、MIT）。<br>要注意：這裡放的是新聞；官方模型卡的網址沒確認：搜尋結果裡標題是 Breeze ASR 25 的官方頁是 huggingface.co/MediaTek-Research/Twister，摘要說的 repo 是 MediaTek-Research/Breeze-ASR-25；官方卡上沒看到授權欄位；「台灣華語與中英夾雜」是待辦寫的，摘要沒提。 | 可以換掉現在的 faster-whisper：針對台灣華語與中英夾雜、有 faster-whisper 的格式（待辦清單.md #37）。（簡報：看圖與聽） |
| <a id="R63"></a>R63 | [BreezyVoice（MediaTek Research 的語音輸出模型）](https://huggingface.co/MediaTek-Research/BreezyVoice)<br>MediaTek Research，2025，官方文件；查於 2026-12-02<br>另見：<https://arxiv.org/abs/2501.17790><br>授權：論文是 CC BY 4.0（模型卡只留網址）<br>原文：[原文/R63_arXiv-2501.17790v1.pdf](%E5%8E%9F%E6%96%87/R63_arXiv-2501.17790v1.pdf) | 台灣華語的語音輸出模型，Hugging Face 模型卡寫 Apache-2.0；部分源自 CosyVoice，上游的授權也要看。別跟 Breeze TTS 2 搞混，那個是研究與非商用授權。<br>要注意：只看了模型卡的標頭、沒讀授權檔；待辦寫「源自阿里巴巴的 CosyVoice」，摘要只說源自 CosyVoice、沒查它的授權。 | 語音輸出的候選（待辦清單.md #37）。（簡報：看圖與聽） |
| <a id="R64"></a>R64 | [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)<br>hexgrad（Hugging Face），官方文件；查於 2026-12-02 | 82M 參數的開放語音輸出模型；基本版只有英文，v1.1-zh 加了 100 位中文說話者，Apache 2.0；中文資料由 LongMaoData 另外授權，而且不是 v1.0 的直接升級、少了很多聲音。<br>要注意：待辦寫的「偏大陸口音」摘要沒提；訓練資料的授權只有 LongMaoData 的聲明。 | 語音輸出的候選（待辦清單.md #37）。（簡報：看圖與聽） |
| <a id="R65"></a>R65 | [Gemma 3n 上線時的筆記（Simon Willison's Weblog）](https://simonwillison.net/b/8801)<br>Simon Willison（個人部落格），2025，實務文章；查於 2026-12-02 | Gemma 3n 剛推出時，Ollama 的版本看起來還不支援圖片與聲音輸入；mlx-vlm 的版本可以處理聲音。<br>要注意：2025 年的舊資料，現在的 Ollama 可能不同；沒找到 2026 年的確認。 | 跟使用者說的「Ollama 不支援 Gemma 的語音」一致（框架討論紀錄 12-02〈用語音做調度的調整〉；待辦清單 #37）。（簡報：看圖與聽） |

### 17. 工程問題（2 份）

| 編號 | 資料 | 說了什麼 | 我們哪裡用到、跟我們比 |
|---|---|---|---|
| <a id="R66"></a>R66 | [Regression in 0.32.1: /api/generate aborts with token repeat limit reached（ollama/ollama issue #17270）](https://github.com/ollama/ollama/issues/17270)<br>Ollama（GitHub issue），實務文章；查於 2026-12-03 | 從 0.20.7 升到 0.32.1 之後，請求會中止、回「prediction aborted, token repeat limit reached」；維護者說是模型連續輸出同一個 token 30 次，通常代表模型已經亂了，這個 issue 以不處理關閉。<br>要注意：修這個的 PR #17360 有沒有合併，摘要不確定。 | 我們遇到的 Ollama 中止就是這個：中止改成截斷、不帶參數的表單直接寫出 args、重試時換一則提醒（設計筆記與已知限制.md 2.147、2.148）。（簡報：模型：本機的 Gemma 4） |
| <a id="R67"></a>R67 | [Prediction aborted due to token repeat limit reached error in granite3.1-dense:8b（ollama/ollama issue #8786）](https://github.com/ollama/ollama/issues/8786)<br>Ollama（GitHub issue），2025，實務文章；查於 2026-12-03 | 2025 年另一個模型（granite3.1-dense）也出現同樣的錯；維護者說這個限制看的是輸出的 token，超過上下文的緩衝也可能觸發。 | 同上一筆，用來確認這是 Ollama 本身的機制（框架討論紀錄 12-03 查證 Ollama 的中止）。（簡報：模型：本機的 Gemma 4） |

## 怎麼更新

1. 查了新的：在 `refs.py` 的 `REFS` 加一筆（編號接著排，舊的編號不要改——簡報與文件照編號引用）；「說了什麼」只寫原文有的，沒把握的寫在 note。
   要放進簡報的對照寫在 `COMPARE`（一項一張；放在哪一張後面由 `docs/harness說明/build_deck.py` 照 key 叫）。
   新的論文先查授權（arXiv 的論文頁或 OAI-PMH 的 license；會議論文看 OpenReview）：CC BY 的下載固定版本放 `原文/`、在 `copies` 寫作者、出處、
   版本；arXiv 預設授權、限非商用、沒寫授權的只留網址。
2. 重寫這一頁與 `原文/README.md`：`~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/build_index.py`
3. 重產簡報：`docs/harness說明/README.md`〈重產〉的 2、3；改了 `COMPARE` 的「vision」再重做視覺模態簡報那一張：`~/tools/pptx_venv/bin/python docs/參考資料/vision_slide.py`（換掉舊的那一張，其他張不動；轉出來看一次版面）。
4. 搜尋紀錄：`~/aiagent_venv_env/.venv/bin/python -B docs/參考資料/extract_web.py`（讀這台的 Claude Code 對話紀錄；只抽網路搜尋與讀網頁）。
