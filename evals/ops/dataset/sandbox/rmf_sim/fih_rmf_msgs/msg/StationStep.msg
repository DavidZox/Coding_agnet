# 工作站的一個步驟，為 WorkPackageStop.msg、StationTask.msg、StationSteps.msg 的元素（2026-11-16 起）。
# 調度系統只轉送、不解析內容（fih_rmf_system 的 docs/design/RESTful_API_req/README.md 6.6 節）。

string step_id       # 平台的步驟 id
string function      # 例如 Pick、Place
string description   # 給人看的說明；沒有時是空字串
string pipelines     # pipelines[] 的 JSON 字串（dispatch_api 檢查過、重新序列化；內容與鍵的順序不變）
