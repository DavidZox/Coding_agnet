"""PromptMixin：組 system prompt 與每次送出時附在最尾端的動態區。

排列依「多久變一次」決定（Ollama 只重用跟上一次請求相同的開頭，從第一個不同的 token 開始全部重算）：
- system prompt（get_system_prompt）只放不常變的：AGENT.md、工具回傳怎麼進上下文的規則、長期記憶、滾動摘要、
  使用者原話、交辦（orchestrator.py）、技能索引（領域的工具不列）、工具使用檢索清單、對話手冊的清單（gate.handbook_block）。清單一千多 tokens、
  只在跑完獨立 session 時多一筆，留在這裡最划算。
- 動態區（build_state_tail）放小而常變的：工作目錄、Objective、檢索清單最新一筆、先前的東西的目錄（gate.drawer_index）。
  每次呼叫只接在送出快照的最後一則訊息後面（ask_ai），不寫進 self.messages——切目錄不再讓整段歷史重算，
  而且它們離生成點最近，小模型最看得到。目標容器與 ROS 2 Workspace 是領域的狀態，只接在領域 session（build_domain_tail）；
  主 session 管對話與存檔回想（〈role〉拆乾淨）。"""
import os
import re
from . import prompt_files
from .config import MEMORY_MAX_CHARS

# 摘要裡「看起來是技能」的名稱：反引號包住的 snake_case（可帶 scripts/ 前綴與 _cmd.py／.py 後綴），或 scripts/<x>_cmd.py
_SKILL_REF_RE = re.compile(r"`(?:scripts/)?([a-z][a-z0-9]*(?:_[a-z0-9]+)+?)(?:_cmd)?(?:\.py)?`|scripts/([a-z][a-z0-9_]*?)_cmd\.py")



def _sp(key, /, **fields):
    """prompts/harness/system_prompt.md 的一則：主對話 system prompt 裡程式組進去的部分。"""
    return prompt_files.load("harness/system_prompt.md", key, **fields)


def _st(key, /, **fields):
    """prompts/harness/state_tail.md 的一則：動態區（每次送出時接在最後）。"""
    return prompt_files.load("harness/state_tail.md", key, **fields)


def _an(key, /, **fields):
    """prompts/harness/anchor.md 的一則：交給獨立 session 的「使用者的目標」。"""
    return prompt_files.load("harness/anchor.md", key, **fields)


class PromptMixin:

    # ---------------------------------------------------------------- 長期記憶
    def _memory_entries(self):
        """Memory.md 的條目（非空、不是 # 標題或 > 說明的行）；檔案不在時回 None。"""
        try:
            with open(self.memory_file, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return None
        return [ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith(("#", ">"))]

    def load_long_term_memory(self, max_chars=None):
        """整份載入 Memory.md（以條目為單位，不再只讀最後 30 行——條目一多，最舊、往往最基礎的規則會無聲消失）。
        超過 MEMORY_MAX_CHARS 才丟最舊的條目，並在 system prompt 註明還有幾條沒載入、UI 提醒使用者整理。
        開頭一句說明寫入時間的意義：描述某個時間點狀態的條目只代表當時，回答現況前要重查。"""
        budget = MEMORY_MAX_CHARS if max_chars is None else max_chars
        entries = self._memory_entries()
        if not entries:
            self.memory_dropped = 0
            return _sp("memory_none")
        kept, used = [], 0
        for e in reversed(entries):
            if kept and used + len(e) > budget:
                break
            kept.append(e)
            used += len(e)
        kept.reverse()
        dropped = len(entries) - len(kept)
        if dropped and dropped != self.memory_dropped:
            # 不在這裡呼叫 _add_notice：這個方法可能在 messages_lock 裡被呼叫（壓縮完刷新 system prompt），
            # _add_notice 要拿另一把鎖，順序跟背景壓縮相反。改成留一個字串，pop_notices 取走時一起送出。
            self._memory_warning = (f"⚠️ 長期記憶有 {dropped} 條較舊的條目超過載入上限（{budget} 字，AGENT_MEMORY_MAX_CHARS）沒有載入，"
                                    f"AI 看不到它們；請整理 Memory.md（合併或刪除過時的條目）。")
        self.memory_dropped = dropped
        guide = (_sp("memory_guide"))
        note = "\n" + _sp("memory_dropped", count=dropped) if dropped else ""
        return guide + "\n" + "\n".join(kept) + note

    # ---------------------------------------------------------------- 各區塊
    def _build_objective_prompt(self):
        """若有設定 sticky objective，組成提醒 AI 優先遵守的區塊；否則回傳空字串。"""
        if not self.sticky_objective:
            return ""
        return (_st("objective", objective=self.sticky_objective))

    def _build_task_anchor_text(self):
        """獨立 session（summarize_tool_result、_result_recall）的「使用者的目標」，依序組合：
        - sticky_objective：使用者用 /objective set 設定的最高優先目標（有設定才有）
        - current_task：使用者最新的一句話（每次送出新訊息都由 set_current_task 更新，/clear 清空）
        - task_history：任務線，連同最新一句共最近 TASK_HISTORY_KEEP（3）句使用者的原話；最新一句常只是
          「第一個」這種短回答，原本要做什麼要看前幾句
        有幾層就給幾層，不互斥。「這一步的目的」（決策 AI 的 thought／reply／action）由 _last_assistant_step
        另外提供，這裡不夾帶 AI 的回覆。"""
        parts = []
        if self.sticky_objective:
            parts.append(_an("objective", objective=self.sticky_objective))
        if self.current_task:
            parts.append(_an("latest", task=self.current_task))
            earlier = [t for t in self.task_history[:-1] if t and t != self.current_task]
            if earlier:
                # 任務線：使用者回答追問時最新一句常只剩關鍵字（例如「看 motor_rear_left」），原本要做什麼在前幾句
                parts.append(_an("earlier") + "\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(earlier, 1)))
        return "\n".join(parts) if parts else _an("none")

    def _user_words_block(self):
        """被壓縮掉的對話裡使用者的原話（程式逐字保留，見 CompressionMixin._keep_user_words）。對話片段存檔的編號與描述
        另外列在「過去的對話片段」一節（ToolUseIndexMixin._conversation_index_block）。"""
        if not self.user_words:
            return ""
        lines = [_sp("user_words_header")]
        lines += [f"- [{w['ts']}] {w['text']}" if w.get("ts") else f"- {w['text']}" for w in self.user_words]
        if self.user_words_dropped:
            lines.append(_sp("user_words_more", count=self.user_words_dropped))
        return "\n".join(lines)

    # ---------------------------------------------------------------- 滾動摘要（可能是之前的 session 留下的）
    def stale_skill_names(self, text):
        """文字裡提到、但目前不存在的技能名稱（沒有 tools/<名稱>.md，也沒有 scripts/<名稱>_cmd.py）。
        滾動摘要跨啟動接回，裡面可能還寫著已經移除的技能（實測：plan_task 移除後，舊摘要的未完成事項寫著「指導系統
        執行 plan_task 技能」，新 session 的模型照著去叫，拿到的是一個不存在的技能）。只看同一行有「技能」或是
        scripts/ 路徑的名稱，避免把一般的識別字當成技能。"""
        names = set()
        for line in str(text or "").splitlines():
            for m in _SKILL_REF_RE.finditer(line):
                name = m.group(1) or m.group(2)
                if not name or (m.group(1) and "技能" not in line):
                    continue
                if os.path.exists(os.path.join(self.tools_dir, f"{name}.md")) or \
                        os.path.exists(os.path.join(self.base_path, "scripts", f"{name}_cmd.py")):
                    continue
                names.add(name)
        return sorted(names)

    def clean_summary(self, text):
        """把摘要裡提到「目前不存在的技能」的行拿掉（標題行留著）。不在 system prompt 點名說「X 不能用」：實測（e4b，
        舊摘要寫著 plan_task）點名之後 3 次有 3 次反而先去叫 plan_task——小模型看到名稱就被提醒，否定句沒什麼用；
        整行拿掉之後名稱不再出現。原本的摘要檔不改，下一次壓縮時交給摘要模型的也是清過的版本，新摘要自然就沒有了。"""
        stale = self.stale_skill_names(text)
        if not stale:
            return text
        pat = re.compile("|".join(re.escape(n) for n in stale))
        return "\n".join(ln for ln in str(text).splitlines() if ln.lstrip().startswith("#") or not pat.search(ln))

    def _summary_block(self):
        """system prompt 的滾動摘要一節（提到已不存在技能的行已拿掉，見 clean_summary）。摘要是之前的 session 留下的
        （啟動時接回、這次還沒壓縮過）就註明：裡面的進度與未完成事項可能已經過時，使用者沒提起就不要主動接續。"""
        if not self.rolling_summary:
            return _sp("summary_none")
        body = self.clean_summary(self.rolling_summary)
        if getattr(self, "summary_carried_from", None):
            body = _sp("summary_carried", source=self.summary_carried_from) + "\n" + body
        return body

    # ---------------------------------------------------------------- system prompt（不常變的部分）
    def get_system_prompt(self):
        titles = self.domain_titles(things=True)   # 這裡有哪些領域與各管什麼：程式照領域清單填進角色那一句（AGENT.md 的 {domains}；〈role〉第二十三次、寫法二）
        profile = prompt_files.load("AGENT.md", domains=_sp("domains_here", titles=titles) if titles else "").strip()
        skills = self.skills_index_text()      # 領域的工具交給領域做，不列（orchestrator.py）
        blocks = [
            profile,
            _sp("context_rules"),
            _sp("memory", memory=self.load_long_term_memory()),
            _sp("summary", summary=self._summary_block()),
            self._user_words_block(),
            self._conversation_index_block(),
            self.domain_block(),
            _sp("skills", skills=skills),
            self._tool_use_index_block().strip(),
            self.handbook_block(),       # 對話手冊的清單：每一句的第一次回覆先挑一種（gate.py；〈role〉第三版）
            self._actions_block(),       # 最近執行過的動作（框架討論紀錄第 42 輪）
        ]
        return "\n\n".join(b for b in blocks if b)

    # ---------------------------------------------------------------- 動態區（每次送出時附在最尾端）
    def build_state_tail(self):
        """主 session 每次呼叫主模型時附加的目前狀態（不寫進 self.messages）：工作目錄、Objective、檢索清單最新一筆、先前的東西的目錄、
        照先前的找到答案在哪幾筆（recall_open）。目標容器與 ROS 2 Workspace 只接在領域 session（build_domain_tail；〈role〉拆乾淨）。"""
        return self._tail([
            _st("main_state", cwd=self.current_cwd),
            self._build_objective_prompt(),
            self.tool_use_index_pointer(),
            self._drawers_block(),
            _st("recall_open", rids="、".join(f"#{r}" for r in self._gate_open)) if self._gate_open else "",
        ])

    def build_domain_tail(self, domains=()):
        """領域 session 每一輪接在最後的目前狀態（domain_session._fit）：工作目錄、容器裡的目錄、目標容器、ROS 2 Workspace、Objective、
        檢索清單最新一筆、現在在背景追的（domains：選的領域；_background_block）；不接主 session 的先前的東西的目錄與 recall_open（〈role〉拆乾淨）。"""
        return self._tail([
            _st("agent_state", cwd=self.current_cwd, container_cwd=self.container_cwd, target=self.target_container or _st("target_none")),
            self._workspace_line(),
            self._build_objective_prompt(),
            self.tool_use_index_pointer(),
            self._background_block(domains),
        ])

    def _background_block(self, domains):
        """現在在背景追的、在等的提醒（系統寫的那幾行；待辦 #112）：選的領域有在背景跑的技能（規格寫了 background，例：追蹤、提醒）、網頁登記了背景時才接。
        交辦單只有使用者的原話，領域 session 看不到這段對話的背景：不附的話它只能查了再猜使用者說的是哪一個。沒在追的照實寫。"""
        reg = self.domain_registry()["domains"]
        now = self.background_now() if any(self.background_spec(t) for d in domains if d in reg for t in reg[d]["tools"]) else None
        if now is None:
            return ""
        lines = "\n".join(("  " if x["text"].startswith("└") else "- ") + x["text"] for x in now[0])
        return _st("background", lines=lines or _st("background_none"))

    @staticmethod
    def _tail(blocks):
        return _st("header") + "\n" + "\n\n".join(b for b in blocks if b)

    def _workspace_line(self):
        """ROS 2 Workspace 那一行：Workspace 所屬的容器就是目前的目標容器時，才當成可以直接沿用的。"""
        ws = getattr(self, "current_ros2_workspace", None) or {}
        container, path = ws.get("container", ""), ws.get("path", "")
        if container and path and container == self.target_container:
            return _st("workspace_ok", path=path, container=container)
        if path:
            return _st("workspace_other", target=self.target_container or _st("workspace_no_target"), container=container)
        return _st("workspace_none")

    def _drawers_block(self):
        """先前的東西的目錄（〈role〉第三版：使用者的按需載入）：對話知識拓樸每一節現在幾行（gate.drawer_index：這段對話、存過的結果、網頁背景
        在追的與通知、在等人回的「對嗎？」），不給內容——內容挑了「問先前的」程式才載入（gate._gate_recall）；對話手冊或拓樸有問題時不寫。"""
        lines = self.drawer_index()
        return _st("drawers", lines="\n".join(lines)) if lines else ""

