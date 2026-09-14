import random
from datetime import datetime
from enum import Enum


class LiveStatus(Enum):
    OFFLINE = "offline"
    LIVE_SISTER = "sister"
    LIVE_SIS = "sis"


class LiveEngine:
    def __init__(self, agent_manager=None):
        self.agent = agent_manager
        self.status = LiveStatus.OFFLINE
        self.start_time = None
        self.chat_history = []
        self.viewer_count = 0
        self.like_count = 0
        self.config = {}
        self.danmaku_callback = None

    def load_config(self, config: dict):
        self.config = config.get("live", {})

    @property
    def is_live(self):
        return self.status in (LiveStatus.LIVE_SISTER, LiveStatus.LIVE_SIS)

    async def start(self, topic: str = None, with_stream: bool = False) -> str:
        self.status = LiveStatus.LIVE_SISTER
        self.start_time = datetime.now()
        self.chat_history = []
        self.viewer_count = random.randint(1, 50)  # 初始观众数
        self.like_count = 0

        topic = topic or self.config.get("topic", "今天和大家随便聊聊~")
        opening = f"大家好喵~欢迎来到直播间！{topic}"
        self.chat_history.append({"role": "host", "name": "姐姐", "content": opening, "time": datetime.now().isoformat()})
        return opening

    async def stop(self) -> str:
        self.status = LiveStatus.OFFLINE
        closing = f"今天很开心~下次再见喵！共收到 {self.like_count} 个赞！"
        self.chat_history.append({"role": "host", "name": "姐姐", "content": closing, "time": datetime.now().isoformat()})
        return closing

    async def switch_to_sis(self) -> str:
        self.status = LiveStatus.LIVE_SIS
        name = self.config.get("sister_name", "妹妹")
        msg = f"嗨嗨~我是{name}♪ 姐姐让我来陪大家玩一会儿~"
        self.chat_history.append({"role": "host", "name": name, "content": msg, "time": datetime.now().isoformat()})
        return msg

    async def switch_to_sister(self) -> str:
        self.status = LiveStatus.LIVE_SISTER
        msg = "喵~我回来了！刚才妹妹有没有好好表现？"
        self.chat_history.append({"role": "host", "name": "姐姐", "content": msg, "time": datetime.now().isoformat()})
        return msg

    async def receive_danmaku(self, user_name: str, message: str, user_id: str = "") -> str:
        if not self.is_live or not self.agent:
            return None

        # 更新统计：每次收到弹幕，观众数和点赞数随机微调
        self.like_count += random.randint(0, 3)
        self.viewer_count = max(1, self.viewer_count + random.randint(-1, 5))

        self.chat_history.append({"role": "viewer", "user_name": user_name, "content": message, "time": datetime.now().isoformat()})

        current_name = "姐姐" if self.status == LiveStatus.LIVE_SISTER else self.config.get("sister_name", "妹妹")
        recent = self.chat_history[-6:]
        context = "\n".join([f"{d.get('name', d.get('user_name', ''))}: {d['content']}" for d in recent])

        prompt = f"你正在B站直播，名字是{current_name}。\n直播记录：\n{context}\n请用自然的口语回复这位观众（20字以内，可以说喵~），不要加前缀："
        result = await self.agent.main_ai.chat(prompt)
        reply = result["content"].strip()

        self.chat_history.append({"role": "host", "name": current_name, "content": reply, "time": datetime.now().isoformat()})

        return reply

    def get_status(self) -> dict:
        return {
            "status": self.status.value,
            "viewers": self.viewer_count,
            "likes": self.like_count,
            "duration": (datetime.now() - self.start_time).seconds if self.start_time else 0,
            "chat_count": len(self.chat_history),
            "history": self.chat_history[-20:]
        }