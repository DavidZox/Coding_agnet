"""狀態記憶（規劃書 14.5；框架討論紀錄第 5 節〈st4t〉）：有在追的時候，每秒把讀到的即時狀態（讀法檔 places 寫的：調度系統是資源監控＋排程）
交給它，它用 places.describe 記每一台最新的事實與簡短的位置、那份資料是幾點的（讀到的時間減掉資料多舊，讀法檔 places.state.age）；
問某一台時回位置那一段——資料太舊、讀不到、沒有這一台都照實說，不拿舊的當現在。
只在有追蹤的時候開（使用者 2026-12-18：「追蹤時就好，有需要在記感覺比較合理」）：開、停由追蹤那一組管（tracking.Board）。
不連線：讀網頁的由呼叫的人做；這裡沒有任何系統的名稱。"""
from agent_core.retrieval import places
from agent_core.common.config import LIVE_STALE_SEC


def _secs(sec):
    return f"{int(sec)} 秒"


class Memory:
    """一份拓樸＋最新的即時狀態：robots {車: places 的事實}、at（資料是幾點的，epoch 秒；還沒讀到是 None）、error（最近一次讀不到的原因）。"""

    def __init__(self, cfg, words, topo):
        self.cfg, self.words, self.topo = cfg, words or {}, topo or {}
        self.point = places.namer(cfg, self.topo)
        self.robots, self.at, self.error, self.problems = {}, None, "", []

    def update(self, at, state, moving=None):
        """at：讀的時間（epoch 秒）；state、moving：讀到的即時狀態與在走的（網頁的回應本體；讀不到給 None——記下讀不到，舊的留著、照樣會變舊）。"""
        if not isinstance(state, dict):
            self.error = "即時狀態讀不到"
            return
        facts, self.problems = places.describe(self.cfg, self.words, self.topo, state, moving if isinstance(moving, dict) else None)
        field = self.cfg["state"].get("age")
        age = state.get(field) if field else None
        old = age if isinstance(age, (int, float)) and not isinstance(age, bool) and age >= 0 else 0
        self.robots, self.at, self.error = {f["robot"]: f for f in facts}, at - old, ""

    def knows(self, value):
        """這個值是不是即時狀態列的車。"""
        return str(value) in self.robots

    def say(self, robot, now):
        """位置那一段：「<車> 在 <點> 往 <點> 的路上」；資料超過 LIVE_STALE_SEC 秒沒有新的、還沒讀到、即時狀態沒列這一台照實說。"""
        if self.at is None:
            return f"{robot} 的位置：還沒有讀到即時狀態" + (f"（{self.error}）" if self.error else "")
        if now - self.at > LIVE_STALE_SEC:
            return f"{robot} 的位置：{_secs(now - self.at)}沒有新的資料" + (f"（{self.error}）" if self.error else "")
        fact = self.robots.get(str(robot))
        if fact is None:
            return f"{robot}：即時狀態裡沒有這一台"
        return f"{robot}{'（離線）' if fact['offline'] else ''} {fact['place']}"

    def eta(self, robot, point, now):
        """這一台還要幾秒到 point（places._eta，照資料是幾點的扣到現在；過了還沒到是負的）；系統沒有排、不是去那一點、資料太舊、離線是 None。"""
        fact = self.robots.get(str(robot)) if self.at is not None and now - self.at <= LIVE_STALE_SEC else None
        got = fact["eta"] if fact and not fact["offline"] else None
        return got["sec"] - (now - self.at) if got and got["to"] == str(point) else None
