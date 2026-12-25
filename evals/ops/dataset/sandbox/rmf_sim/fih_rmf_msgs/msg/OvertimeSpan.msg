# orchestrtor 記過的一段做太久（2026-12-07 新增，fail_safety 的 FS-2b-2），為 WorkPackageStatus.msg 的 overtime 的元素。
# 網頁「中斷」的 S13（做太久）照它列出來；只記執行中、目前這一站還沒做完的那一筆（換下一筆、R5 重試時從頭算）。

string kind          # 哪一段：queue（排隊：派給 distribute 到有車接下）、arrive（到站：有車接下到停在這一站）、work（站內：停在這一站起）、item（整筆：有車接下起）
float64 since        # 這一段的起點（orchestrtor 的 node clock，秒）
float64 limit_sec    # 記下時的門檻（秒；卡片 M 的「…多久算做太久」）
string station_id    # 平台格式是工站 id；自動開的工作包是那一站的點
