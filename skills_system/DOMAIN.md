# DOMAIN：領域的清單（交辦用）

> 每個領域一行，連到它的 `SKILLS.md`（領域的說明、管的東西、不包含什麼、〈做法〉、有骨架的技能與工具都寫在那裡）。主 session 的 system prompt
> 的角色那一句（標題與管的東西）、「交辦」一節與領域 session 的領域清單由程式從那裡組（`agent_core/main_session/orchestrator.py`、`agent_core/domain_session/domain_session.py`），這份檔案不直接給模型讀。
> 主 session 把要用技能的事「交辦」給領域 session：它選領域、從那些領域的技能清單一次用一個技能做完；領域的工具（下面〈共用的工具〉與
> 〈主 session 自己的工具〉以外的）不給主 session 直接用。一個工具只歸一個地方（一個領域，或主 session 自己），開關的規則就一條：關掉了誰都不能用。

## 領域
- [repo_analysis](repo_analysis/SKILLS.md)
- [robotics_infra](robotics_infra/SKILLS.md)
- [rmf_dispatch](rmf_dispatch/SKILLS.md)
- [multimodal](multimodal/SKILLS.md)

## 共用的工具
> 每一層都直接用：回顧存檔（追問時看之前的結果）。
- [result_list](tools/result_list.md)
- [result_grep](tools/result_grep.md)
- [result_view](tools/result_view.md)

## 主 session 自己的工具
> 第一關「主 session 自己做」用的（對話手冊那一節）：本機的目錄與檔案、表格、指令。網頁「系統參數」的〈啟用的領域〉裡它關著時，主 session 也不能用這幾個
> （程式回沒有啟用）、網頁打「/」也不執行。列目錄、找檔案也在找檔案的領域的清單上：領域 session 裡照那個領域的清單，別的領域拿不到。
- [list_dir](tools/list_dir.md)
- [find_file](tools/find_file.md)
- [change_dir](tools/change_dir.md)
- [file_ops](tools/file_ops.md)
- [csv_query](tools/csv_query.md)
- [host_runcmd](tools/host_runcmd.md)

## 預設啟用
> 網頁「系統參數」的〈啟用的領域〉沒有改過時，只啟用這幾個（沒有這一節就全部啟用）；在網頁改了存在這台的設定（`logs/settings.json`），按「全部」就全部打開。
> 關掉的領域：主 session 看到的跟全部打開時一樣（第一關的清單、角色那一句、交辦一節都照全部的領域）；AI 挑了關掉的，程式直接回沒有啟用（不交給領域 session）；它的工具誰都不能用（網頁打「/」也不執行），它的名單不查。
> 「主 session 自己做」沒有列在這裡＝預設關（要預設打開，加一行 `- [own](conversation/HANDBOOK.md)`）；關著時第一關那一行跟關掉的領域一樣，〈主 session 自己的工具〉也不能用。
> 現在先把調度系統做穩（框架討論紀錄〈先只開放〉〈先打通〉）。測試與評測要量別的領域的自己打開（環境變數 `AGENT_DOMAINS_ON`，或程式裡設 `agent.domains_on`）：第一關、領域 session 的離線測試設 `all`；真模型評測沒有設就全部打開（基準是全部打開量的），要量只開幾個的跑之前設它；只有測預設的那一項（`evals/gate/selftest.py` 的 t_domains_on）照這一節。
- [rmf_dispatch](rmf_dispatch/SKILLS.md)
