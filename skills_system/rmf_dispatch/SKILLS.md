# rmf_dispatch：調度系統

調度系統的工作包、站點與機器人（唯讀）：工作包的進度、機器人在做什麼與停在哪、站點的占用與排隊、資源監控的判斷與事件，場域地圖（站點、路網、交通管制區）；在背景追蹤一個工作包、到了某個時機提醒使用者（網頁）。
管的東西：工作包、站點、機器人、場域地圖
現在做不到的：派工（叫機器人去某一站）、取消或改工作包、換一台機器人做、叫機器人停下、替機器人回交握或補發完成訊號——現在只能看調度系統，不能改；請使用者在調度系統的網頁操作
名單：[即時狀態的車、有名字的站、最近的工作包](rmf.service.json)
不包含：容器本身的狀態、log 與啟停，ROS 2 的 node、topic 與參數（robotics_infra）；工作目錄裡的檔案（repo_analysis）。

## 複合技能
- [status_check](status_check.md)
- [api_query](api_query.md)
- [site_map](site_map.md)
- [track](track.md)
- [remind](remind.md)

## 不給 AI 挑的
人在網頁打「/」叫、排查手冊與別的技能用程式叫的技能檔（不在 AI 挑的清單上）：
- [event_log](event_log.md)
- [handbook_check](handbook_check.md)
