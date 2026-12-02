# multimodal：音檔、影像檔

音檔轉成文字、對影像檔（截圖、相機快照）做視覺分析。Web 上附的圖照舊走附圖的視覺提取，不經過這個領域。
不包含：錄製的數據（data_analysis）、正在跑的系統（robotics_infra）。

## 做法
- **看影像檔選哪一個**：
  - 讀小字、編號、標籤，看遠處或很小的東西，或要知道東西在圖上的位置：`image_zoom`（問題寫清楚要找什麼）。
  - 整張在畫什麼、抄錄整段文字（終端機、錯誤訊息的截圖）：`image_inspect`。
  - 機器人前方的畫面、要知道有沒有人或車：`image_zoom` 加 `--find 人,車輛`，人和車照〈一定要找的〉回報；〈注意〉寫了對不上（回答說沒有卻框出了）時照實說——描述會漏掉人車。

## 複合技能
（還沒有：領域 session 直接用下面的工具）

## 工具
- [stt_engine](../tools/stt_engine.md)
- [image_inspect](../tools/image_inspect.md)
- [image_zoom](../tools/image_zoom.md)
