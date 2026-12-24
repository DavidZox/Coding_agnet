動態區（agent_core/main_session/prompt.py）：每次呼叫模型時接在最後一則訊息後面、不寫進對話歷史。主 session 的（build_state_tail）——目前狀態（main_state：
工作目錄）、Objective、檢索清單的最新一筆（tool_use_index.md 的 index_pointer）、先前的東西的目錄（drawers：對話知識拓樸每一節現在幾行，不給內容
——這段對話、存過的結果、網頁背景在追的與通知、在等人回的「對嗎？」；內容挑了「問先前的」才載入，agent_core/main_session/gate.py；〈role〉第三版）、照先前的找到
答案在哪一筆存過的結果（recall_open：挑了「問先前的」，答案在那一筆的內容裡）。領域 session 每一輪接的（build_domain_tail）——目前狀態（agent_state：
工作目錄、容器裡的目錄、目標容器；target_none；workspace_*：ROS 2 Workspace）、Objective、檢索清單的最新一筆、現在在背景追的（background，沒有是
background_none；只有選的領域有在背景跑的技能時；待辦 #112）；容器與 ROS 2 是領域的狀態，不給主 session（〈role〉拆乾淨）。{名稱} 是程式填的值。

<!-- @objective -->
## CURRENT PRIMARY OBJECTIVE
{objective}
規則：你必須始終以此任務為最高優先級；除非使用者明確清除 objective，不可自行移除或遺忘；上下文過長時優先維持此目標。

<!-- @main_state -->
## Current Agent State
- CURRENT_WORKING_DIRECTORY: {cwd}

<!-- @agent_state -->
## Current Agent State
- CURRENT_WORKING_DIRECTORY: {cwd}
- CURRENT_CONTAINER_DIRECTORY: {container_cwd}
- CURRENT_TARGET_CONTAINER: {target}

<!-- @workspace_ok -->
- CURRENT_ROS2_WORKSPACE: {path}
- ROS2_WORKSPACE_CONTAINER: {container}
- ROS 2 Workspace 已記錄；執行前仍須確認該容器內的 install/setup.bash 存在且可載入。

<!-- @workspace_other -->
- CURRENT_ROS2_WORKSPACE: （目前目標容器為 {target}，已記錄的 Workspace 屬於 {container}，不可直接沿用）

<!-- @workspace_none -->
- CURRENT_ROS2_WORKSPACE: （尚未設定；需要 ROS 2 Workspace 時，先確認容器及路徑）

<!-- @header -->
[harness state]
（以下是系統每次附上的目前狀態，不是使用者說的話；請回應上面那則訊息）

<!-- @target_none -->
（未設定：需要容器時先用 docker_containers 查、docker_open 選定）

<!-- @workspace_no_target -->
未設定

<!-- @drawers -->
## 先前的東西（目錄：系統寫的，每一種現在幾行；問的是其中一種，pick 就填它前面的編號，系統才載入內容）
{lines}

<!-- @drawers_none -->
## 先前的東西（目錄：系統寫的，每一種現在幾行；內容挑了「問先前的」才看得到）
{lines}

<!-- @background -->
## 現在在背景追的（系統寫的）
{lines}

<!-- @background_none -->
（現在沒有在追的）

<!-- @recall_open -->
## 照先前的找到的
使用者問的是先前的事，答案在存過的結果 {rids} 裡面：打開那一筆看了再回答，不用交辦去查。
