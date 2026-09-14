import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional
from enum import Enum


class EventType(str, Enum):
    # 消息类
    MESSAGE_PRIVATE = "message.private"
    MESSAGE_GROUP   = "message.group"
    # 通知类
    NOTICE_GROUP_INCREASE = "notice.group_increase"
    NOTICE_FRIEND_ADD     = "notice.friend_add"
    # 元事件
    META_HEARTBEAT  = "meta.heartbeat"
    META_CONNECT    = "meta.connect"
    META_DISCONNECT = "meta.disconnect"


@dataclass
class BaseEvent:
    type: EventType
    platform: str                       # 适配器名称
    adapter: Optional[Any] = field(default=None, repr=False)
    time: float = field(default_factory=time.time)
    raw_data: Dict[str, Any] = field(default_factory=dict, repr=False)
    _cancelled: bool = field(default=False, init=False, repr=False)

    def cancel(self):
        self._cancelled = True

    def is_cancelled(self) -> bool:
        return self._cancelled


@dataclass
class MessageEvent(BaseEvent):
    message_id: str = ""
    user_id: str = ""
    user_name: str = ""
    message: str = ""               # 文本内容
    message_type: str = "text"      # text, image 等
    reply_to: Optional[str] = None

    def get_text(self) -> str:
        return self.message

    def get_user_id(self) -> str:
        return self.user_id


@dataclass
class PrivateMessageEvent(MessageEvent):
    pass


@dataclass
class GroupMessageEvent(MessageEvent):
    group_id: str = ""
    at_bot: bool = False