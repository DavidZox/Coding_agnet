"""主 session（像機器人的全域規劃）：這一句是哪一種事、交給誰；缺資訊就先問人（gate 第一關、orchestrator 交辦）。AI 出手兩次：句型站不帶對話判一次（mood），第一次回覆挑一次；在等「對嗎？」時打的不是手冊的字，對不對站先判一次（agree）；人按「記住」時另外叫一次 AI 看整段對話，說人寫的那一段裡指著對話的字指的是什麼，程式照它說的換字（remember）。
只管對話與存檔回想，單一領域的事交給領域 session。內容是對話手冊、對話知識拓樸、領域清單（skills_system/conversation/ 的 HANDBOOK.md、MAP.md，與 DOMAIN.md）。"""
