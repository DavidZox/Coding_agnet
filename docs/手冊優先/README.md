# 手冊優先：先照預設的做法，行不通才交給 AI

> 寫給：之後要照這個方向擴充 Coding_agnet 的人。這個資料夾放這個方向的由來、原則、在專案裡怎麼做、還沒做的延伸，
> 與參考的業界做法和論文。每一次的實作、決定與數字照舊記在 `docs/框架討論紀錄.md` 與 `doc/設計筆記與已知限制.md`，這裡只放基礎，
> 細節照連結去看，免得兩邊不一致。

## 一句話

**能固定的都寫進手冊、由程式照表跑；AI 只做判斷、整理與手冊之外的部分；我們主要維護手冊，再用評測確認兩邊都沒有退步。**

使用者的原話（2026-12-07）：「與其一直卡在什麼都想讓他做，不如先預設一些方法給他，不行再做，感覺比較合理，也不會一直在長框架，然後不穩定；
之前的其他問題我建議都朝這方向處理。」

## 這個資料夾

| 檔案 | 內容 |
|---|---|
| [01_方向與原則.md](01_方向與原則.md) | 為什麼這樣做、兩層加一個循環、AI 還做什麼、我們維護什麼、要避免的、跟三階層的關係 |
| [02_本專案的做法.md](02_本專案的做法.md) | 手冊（內容）與骨架（程式）怎麼分、手冊的寫法、推來的事件怎麼走、評測怎麼分開量、量到的數字 |
| [03_延伸與待討論.md](03_延伸與待討論.md) | 建議帶著 AI 去查與做（使用者要的方向）、凍結的工具也用手冊、改與做的手冊、舊問題改成預設做法、定好的順序 |
| [04_業界與論文.md](04_業界與論文.md) | Anthropic〈Building effective agents〉、微軟的 RCACopilot 與 Nissist；小模型怎麼用（NVIDIA 2025、Less is More、SOP-Agent、FrugalGPT）：重點與跟我們的對照 |
| [圖/](圖/) | 整個框架的流程、手冊跟技能書的關係：畫的是目標的樣子（實線＝現在已經有、虛線＝還沒做），03 的第 1 節引用；PlantUML 原始檔與 PNG，產生的做法照 `doc/README.md`〈圖〉 |
| [參考論文/](參考論文/) | 兩篇論文的 PDF（授權見下面） |

## 參考論文的授權

| 檔案 | 論文 | 授權 | 放進版控 |
|---|---|---|---|
| `參考論文/RCACopilot_2305.15778.pdf` | Chen et al., *Automatic Root Cause Analysis via Large Language Models for Cloud Incidents*, EuroSys '24（arXiv:2305.15778v4） | CC BY 4.0（註明出處可以轉載） | 可以 |
| `參考論文/Nissist_2402.17531.pdf` | An et al., *Nissist: An Incident Mitigation Copilot based on Troubleshooting Guides*（arXiv:2402.17531v2） | arXiv 的非專屬授權（只有 arXiv 能散布） | 不放（`參考論文/.gitignore` 擋掉，只留在本機；要的人到 arXiv 下載） |
| （網頁）Anthropic, *Building effective agents* | — | 一般的著作權 | 只放連結與我們自己的摘要，不複製原文 |

連結：<https://arxiv.org/abs/2305.15778>、<https://arxiv.org/abs/2402.17531>、<https://www.anthropic.com/research/building-effective-agents>
