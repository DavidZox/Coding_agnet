程式核對後給主對話的提醒（agent_core/verification/turn_guard.py）：同樣的動作一直得到同樣的結果（接在那次工具結果後面）、沒有動作卻說已經做了或說要做
（接在對話後面、角色是系統：protocol.program_message，每回合最多一次）；回覆是空白的、寫到長度上限被截斷時重問一次的提醒
（agent_core/main_session/conversation.py 的 ask_ai，只放進那一次送出的快照）與截斷的欄位後面接的說明（cut_mark，protocol.drop_cut）。
使用者按了中止、叫不到模型時，留在對話裡的那一句（stopped、down；agent_core/common/stopping.py）也在這裡。什麼時候提醒由程式判斷，這裡只是說法。{名稱} 是程式填的值。

<!-- @repeat_hint -->
（系統提醒：你已經用同樣的動作得到同樣的結果了，不要再重複——換一個做法（例如先確認路徑、名稱或參數），或直接回覆使用者目前的狀況。{warn}）

<!-- @repeat_strong -->
（系統提醒：同樣的動作已經 {times} 次得到同樣的結果，這個做法行不通。現在就換：用另一個技能（例如在主機上操作 docker 用 host_runcmd、找檔案就交辦）、換參數或路徑，或直接回覆使用者目前的狀況與你的建議。{warn}）

<!-- @repeat_last_warning -->
再重複一次，這一回合就會停下來。

<!-- @repeat_stop -->
（系統：同樣的動作已經 {times} 次得到同樣的結果，這一回合停在這裡；使用者看得到上面的結果。等使用者的下一句話，不要再執行同一個動作。）

<!-- @claim_promise -->
[harness] 你說要「{said}」，但這一回合沒有執行任何工具（action 是 null），使用者看到的是還沒有結果的承諾。要做就現在在 action 填要執行的技能（不用先問使用者）；需要使用者先回答的，直接在 reply 問清楚。

<!-- @claim_done -->
[harness] 你在這一回合沒有執行任何工具（action 都是 null），但回覆說「{said}」。系統沒有執行過任何動作，使用者要求的事其實還沒有發生。如果要做，現在就在 action 填要執行的技能；如果只是說明或建議，請改口，不要說已經做了。

<!-- @own_missing -->
[harness] 系統看過了：使用者要寫的 {files}，這台電腦上現在沒有這個檔案。現在就用寫檔的技能寫（在 action 填要執行的技能），或照實說沒有寫成、為什麼；沒有寫成的不要說寫好了。

<!-- @empty_reply -->
[harness] 你剛才的回覆 reply 是空字串、action 是 null{cut}——很可能是文字裡的英文雙引號 " 提前結束了 JSON 字串。請針對同一個問題重新回覆：thought 一到兩句、不要使用英文雙引號（引用名稱用「」或反引號），reply 必須有內容；若需要執行技能就填 action。

<!-- @empty_reply_cut -->
，thought 在「{tail}」處中斷

<!-- @reply_cut -->
[harness] 你剛才的回覆裡 {fields} 寫到長度上限被截斷了（多半是同一段字一直重複），這一次沒有執行。請針對同一個問題重新回覆：thought 一到兩句；action 的參數只寫這一步需要的，不要重複。

<!-- @stopped -->
使用者按了中止：上面那一句沒有做完，{done}。不用接著做；使用者再說要做什麼。

<!-- @down -->
上面那一句沒有答到：那時候叫不到模型，{done}。

<!-- @cut_mark -->
……（寫到長度上限被截斷）
