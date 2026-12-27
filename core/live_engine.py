"""One local rehearsal or Bilibili chat session at a time. Video stays in OBS."""
import asyncio
import time
from datetime import datetime
from enum import Enum

from .live_host import ACTIONS, LiveHost, performance
from .live_presence import MediaSignal
from .live_program import Segment
from .personas import PRESETS


class LiveStatus(Enum):
    OFFLINE = "offline"
    LIVE_SISTER = "sister"
    LIVE_SIS = "sis"


class LiveEngine:
    def __init__(self, agent_manager=None):
        self.agent = agent_manager
        self.persona = PRESETS["default"]
        self.director = LiveHost(self)
        self.status = LiveStatus.OFFLINE
        self.mode = "rehearsal"
        self.config = {}
        self.use_ai = False
        self.room = {}
        self.topic = ""
        self.speak = False
        self.auto_reply = False
        self.chat_history = []
        self.started = None
        self.elapsed = 0
        self.popularity = self.likes = None
        self.chat_count = self.reply_count = 0
        self._serial = 0
        self._listener = None
        self._adapter = None

    def load_config(self, config: dict):
        self.config = config.get("live") or {}
        self.room = config.get("bilibili_live") or {}

    @property
    def is_live(self):
        return self.status != LiveStatus.OFFLINE

    @property
    def host(self):
        if self.persona.key != "default":
            return self.persona.name
        return (self.config.get("sister_name") or "妹妹") if self.status == LiveStatus.LIVE_SIS else "姐姐"

    def _append(self, role, name, content, **fields):
        self._serial += 1
        item = dict(id=self._serial, role=role, name=name, content=content,
                    time=datetime.now().isoformat(timespec="seconds"), **fields)
        self.chat_history.append(item)
        del self.chat_history[:-100]
        if role == "viewer":
            self.chat_count += 1
        elif fields.get("reply_to"):
            self.reply_count += 1
        return item

    def _make_adapter(self, auto_reply):
        if not self.config.get("enabled"):
            raise ValueError("请先在直播设置中启用 B 站互动")
        room_id = str(self.room.get("room_id") or "").strip()
        cookie = str(self.room.get("cookie") or "").strip()
        if not room_id.isdecimal() or int(room_id) <= 0 or not cookie:
            raise ValueError("请在直播设置中填写房间号和 Cookie")
        try:
            from adapters.bilibili_live_adapter import BilibiliLiveAdapter
        except ImportError as exc:
            raise ValueError("请安装项目依赖 bilibili-api-python") from exc
        adapter = BilibiliLiveAdapter(room_id, cookie, str(self.room.get("uid") or ""), self.agent)
        if auto_reply and not adapter.can_send:
            raise ValueError("自动回复需要包含 bili_jct 的 Cookie")
        return adapter

    async def start(self, topic=None, with_stream=False, *, mode="rehearsal", auto_reply=False,
                    speak=False, host="sister", control="auto", use_ai=False, media: MediaSignal = "idle",
                    persona=None):
        if with_stream:
            raise ValueError("此处只管理弹幕互动，请在 OBS 中开启视频推流")
        if self.is_live or self._listener or self.director.task:
            raise ValueError("请先结束当前场次")
        if mode not in ("rehearsal", "bilibili") or (mode == "rehearsal" and auto_reply):
            raise ValueError("彩排不能启用对外回复")
        if host not in ("sister", "sis") or control not in ("auto", "together", "manual"):
            raise ValueError("请选择有效的直播内容和主持")
        if (use_ai or auto_reply) and not getattr(self.agent, "main_ai", None):
            raise ValueError("主 AI 未配置，请先在系统配置中设置模型或关闭 AI 主持")
        if persona and persona.private:
            raise ValueError("私聊人格不能用于直播")
        adapter = self._make_adapter(auto_reply) if mode == "bilibili" else None
        self.persona = persona or PRESETS["default"]
        self.mode = mode
        self.auto_reply = auto_reply
        self.use_ai = use_ai or auto_reply
        self.speak = speak
        self.status = LiveStatus(host)
        self.started = time.monotonic()
        self.topic = (topic or "").strip() or self.config.get("topic") or "随便聊聊"
        self.chat_history.clear()
        self.popularity = self.likes = None
        self.chat_count = self.reply_count = 0
        self.director.start(control, media)
        self.director.cue("listen" if control == "manual" else "idle" if self.director.presence.playing else "wave")
        if adapter:
            self._adapter = adapter
            self.agent.set_bili_adapter(adapter)
            self._listener = asyncio.create_task(adapter.start())
            return "正在连接 B 站弹幕"
        if control == "manual" or self.use_ai or self.director.presence.playing:
            if self.use_ai and control == "auto":
                self.director._schedule()
            return "彩排已开始"
        opening = (self.persona.say("opening", topic=self.topic) if self.persona.key != "default"
                   else f"欢迎来坐坐。今天一起「{self.topic}」，你们想从哪儿开始？")
        if control == "auto":
            self.director.program.begin(Segment("talk", "开场闲聊", seconds=30, source="local"))
        self._append("host", self.host, opening)
        self.director.cue("wave", opening)
        return opening

    async def set_persona(self, session, persona):
        if not self.is_live or session != self.director.presence.session or persona.private:
            raise ValueError("场次已结束或人格不可用")
        self.director.interrupt()
        self.persona = persona
        self.director.reset_program()
        self.director.presence.reset_mood(persona.energy)
        self.director.cue("listen" if self.director.control != "auto" else "nod")
        self._append("system", "人格切换", persona.name)
        return "人格已切换"

    async def set_activity(self, topic, speak):
        if not self.is_live or not topic.strip():
            raise ValueError("请先开始一场互动并填写当前活动")
        self.director.interrupt()
        self.director.cue("nod")
        if self.topic != topic.strip():
            self.topic = topic.strip()
            self.director.reset_program()
            self._append("system", "活动更新", self.topic)
        self.speak = speak
        return "直播安排已更新"

    async def stop(self):
        if not self.is_live:
            return "场次已结束"
        self.elapsed = int(time.monotonic() - self.started)
        self.started = None
        self.status = LiveStatus.OFFLINE
        self.auto_reply = False
        await self.director.close()
        if self._adapter:
            adapter, self._adapter = self._adapter, None
            self.agent.set_bili_adapter(None)
            self._listener.cancel()
            try:
                await adapter.stop()
            finally:
                await asyncio.gather(self._listener, return_exceptions=True)
                self._listener = None
        return "场次已结束"

    def _switch(self, status):
        if not self.is_live:
            raise ValueError("请先开始彩排或连接弹幕")
        self.director.interrupt()
        self.director.reset_program()
        self.director.cue("wave")
        self.status = status
        msg = f"现在由{self.host}主持"
        if self.mode == "rehearsal" and self.director.allowed:
            self._append("host", self.host, f"换我啦，我是{self.host}，接下来想聊什么？")
        return msg

    async def switch_to_sis(self):
        return self._switch(LiveStatus.LIVE_SIS)

    async def switch_to_sister(self):
        return self._switch(LiveStatus.LIVE_SISTER)

    async def receive_danmaku(self, user_name, message, user_id=""):
        """Simulate local comments. Inference requires explicit AI hosting."""
        if not self.is_live or self.mode != "rehearsal":
            raise ValueError("只有本地彩排可以模拟弹幕")
        text = message.strip()
        name = user_name.strip() or "试播观众"
        if not text or len(text) > 120 or len(name) > 20:
            raise ValueError("请检查昵称和弹幕长度")
        item = self.on_viewer(name, text)
        if not self.director.allowed:
            return "已记录弹幕"
        if self.use_ai and self.agent.content_filter and not self.agent.content_filter.check(text):
            item["state"] = "filtered"
            return "已收到弹幕"
        if self.director.program.record(item, user_id or name):
            return "已处理投票"
        self.director.observe(text)
        if self.use_ai:
            self.director.submit(item, user_id or name)
            return "已收到弹幕"
        if any(word in text for word in ("主题", "话题", "聊什么", "播什么", "在做什么", "干嘛", "做啥")):
            event, reply = "topic", f"现在是「{self.topic}」。你有什么想法？"
        elif any(word in text for word in ("可爱", "喜欢", "漂亮", "好看")):
            reply = "……再夸一句，我就勉强当真了。" if self.status == LiveStatus.LIVE_SISTER else "诶嘿，今天的夸夸我收下啦！"
            event = "praise"
        elif any(word in text for word in ("你好", "晚上好", "早安", "来了", "打招呼")):
            event = "greet"
            reply = f"{name}，给你留了个前排。" if self.status == LiveStatus.LIVE_SISTER else f"欢迎{name}！快来和我击个掌～"
        elif "为什么" in text or "怎么" in text:
            event, reply = "think", "让我想想……换个角度会不会更有意思？"
        elif any(w in text for w in ("伤心", "难过", "累了", "好累", "有点累", "不开心")):
            event, reply = "care", "辛苦啦，来这边坐一会儿吧。"
        elif "哈哈" in text:
            event, reply = "laugh", "哈哈，看来笑点被你发现了。"
        elif "没错" in text or "同意" in text:
            event, reply = "agree", "嗯，没错！那就这么办。"
        elif "居然" in text or "惊喜" in text:
            event, reply = "surprise", "哇，这个我还真没想到！"
        else:
            event, reply = "reply", f"{name}，这个主意不错。再说说吧。"
        if self.persona.key != "default":
            reply = self.persona.say(event, name=name, topic=self.topic)
        self.on_reply(item, reply)
        self.director.runtime.finish("answered", item)
        return reply

    def on_viewer(self, name, text):
        self.director.defer()
        return self._append("viewer", name, text)

    def on_reply(self, viewer, text, directions=None):
        self.director.defer()
        action = performance(text, viewer["content"])
        if action == "present":
            action = {"mellow":"nod", "spark":"laugh", "analyst":"think"}.get(self.persona.tone, action)
        self.director.cue(action, text, lead=not self.use_ai, directions=directions)
        self.director.speak(text)
        return self._append("host", self.host, text, reply_to=viewer["id"])

    def prompt(self):
        persona = (self.config.get("sister_persona", "")
                   if self.status == LiveStatus.LIVE_SIS and self.persona.key == "default" else "")
        tone = self.director.presence.tone(self.director.control)
        segment = self.director.program.segment
        scene = f"当前环节为「{segment.title}」。" if segment else ""
        return (f"\n当前在{'本地直播彩排' if self.mode == 'rehearsal' else 'B 站公开直播'}，主播名为{self.host}。{persona}\n"
                f"{self.persona.context(live=True)}{scene}"
                f"延续现场语气，{tone}。以当前对方的情绪为先，不要念出状态。"
                f"当前活动和安排为「{self.topic}」。配合活动的节奏，用一句简短口语接住观众的话。"
                "不加名字前缀，不透露私人信息，不假装有画面、声音或操作能力。"
                "\n根据此刻的意图、情绪和对方语气，自主选择肢体动作和面部神态，避免重复。"
                "可以在正文前各写一个不朗读的标签，如 {{anim:nod}}{{expr:happy:0.6}}。"
                f"动作限于 {', '.join(ACTIONS)}。无合适动作时省略即可。")

    def get_status(self):
        adapter = self._adapter
        presence = self.director.presence
        duration = int(time.monotonic() - self.started) if self.started is not None else self.elapsed
        return {
            "status": self.status.value, "mode": self.mode, "topic": self.topic, "speak": self.speak,
            "use_ai": self.use_ai, "auto_reply": self.auto_reply, "host": self.host if self.is_live else "",
            "connection": adapter.connection if adapter else "offline",
            "room_id": str(adapter.room_id) if adapter else "",
            "viewers": None, "popularity": self.popularity, "likes": self.likes,
            "control": self.director.control, "cue": self.director.current_frame(),
            "host_error": self.director.last_error, "host_pending": bool(self.director.pending),
            "host_waiting": self.director.waiting,
            "session": presence.session if self.is_live else "",
            "media": presence.media if self.is_live else "idle", "media_revision": presence.revision,
            "presence": presence.snapshot(self.director.control) if self.is_live else None,
            "persona": self.persona.key, "program": self.director.program.snapshot() if self.is_live else None,
            "duration": duration, "chat_count": self.chat_count, "reply_count": self.reply_count,
            "history": self.chat_history[-60:], "runtime": self.director.runtime.snapshot(),
        }
