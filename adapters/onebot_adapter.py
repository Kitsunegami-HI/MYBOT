import json
import re
import asyncio
import logging
import traceback
import websockets
from typing import Optional
from core.adapter import Adapter
from core.event import (
    BaseEvent, EventType,
    PrivateMessageEvent, GroupMessageEvent
)


logger = logging.getLogger(__name__)


def _at_cq_pattern(self_id: str) -> "re.Pattern":
    """只匹配 @ 机器人自己的 CQ 码：[CQ:at,qq=<self_id>] 或 [CQ:at,qq=<self_id>,name=xxx]，QQ 号整段匹配。"""
    return re.compile(rf"\[CQ:at,qq={re.escape(self_id)}(?:,[^\]]*)?\]")


class OneBotAdapter(Adapter):
    def __init__(self, ws_url: str = "ws://127.0.0.1:6700"):
        super().__init__(platform_name="onebot")
        self.ws_url = ws_url
        self.ws = None
        self._tails: dict = {}      # 每个会话最后一条消息的处理任务

    async def start(self):
        print(f"[OneBot] 连接 {self.ws_url} ...")
        while True:
            try:
                async with websockets.connect(self.ws_url) as ws:
                    self.ws = ws
                    print("[OneBot] 连接成功")
                    async for raw_msg in ws:
                        # 单条消息的任何错误（JSON 解析、插件异常、AI 接口超时、发送失败……）
                        # 只记日志并跳过这一条，不能冒泡到外层——否则会断开连接并等 30 秒重连
                        try:
                            data = json.loads(raw_msg)
                            event = self._build_event(data)
                            if event:
                                self._dispatch(event)
                        except asyncio.CancelledError:
                            raise
                        except websockets.ConnectionClosed:
                            raise
                        except Exception as e:
                            logger.error("[OneBot] 处理消息出错，已跳过该消息: %s\n%s",
                                         e, traceback.format_exc())
                            print(f"[OneBot] 处理消息出错，已跳过该消息: {e}")
                print("[OneBot] 连接已关闭，5 秒后重连...")
                await asyncio.sleep(5)
            except asyncio.CancelledError:
                raise
            except ConnectionRefusedError:
                print("[OneBot] 连接失败：NapCat 未运行，30秒后重试...")
                await asyncio.sleep(30)
            except websockets.ConnectionClosed as e:
                print(f"[OneBot] 连接断开: {e}，5 秒后重连...")
                await asyncio.sleep(5)
            except Exception as e:
                print(f"[OneBot] 连接错误: {e}，30秒后重试...")
                await asyncio.sleep(30)

    def _dispatch(self, event: BaseEvent):
        """同一个人的消息按顺序处理，不同人互不等待：有人在等联网搜索时，其他人照常得到回复。"""
        key = (getattr(event, "group_id", None), event.user_id)
        previous = self._tails.get(key)

        async def handle():
            if previous is not None:
                await asyncio.wait([previous])
            try:
                await self._emit_event(event)
            except Exception as e:
                logger.error("[OneBot] 处理消息出错，已跳过该消息: %s\n%s", e, traceback.format_exc())
                print(f"[OneBot] 处理消息出错，已跳过该消息: {e}")

        def finished(task):
            if self._tails.get(key) is task:
                del self._tails[key]

        task = asyncio.create_task(handle())
        self._tails[key] = task
        task.add_done_callback(finished)

    def _build_event(self, data: dict) -> Optional[BaseEvent]:
        if data.get("post_type") != "message":
            return None

        msg_type = data.get("message_type")
        sender = data.get("sender", {})
        user_id = str(sender.get("user_id", ""))
        user_name = sender.get("nickname", "")
        raw_msg = data.get("raw_message", "")
        msg_id = str(data.get("message_id", ""))

        if msg_type == "private":
            return PrivateMessageEvent(
                type=EventType.MESSAGE_PRIVATE,
                platform=self.platform_name,
                user_id=user_id,
                user_name=user_name,
                message=raw_msg,
                message_id=msg_id,
                adapter=self
            )
        elif msg_type == "group":
            group_id = str(data.get("group_id", ""))
            at_bot = self._is_at_bot(data, raw_msg)
            if at_bot:
                # 把 @机器人 这段从文本里去掉，插件 / 命令 / AI 拿到的是纯内容（如 "/help"）
                raw_msg = _at_cq_pattern(str(data.get("self_id"))).sub("", raw_msg).strip()
            return GroupMessageEvent(
                type=EventType.MESSAGE_GROUP,
                platform=self.platform_name,
                user_id=user_id,
                user_name=user_name,
                message=raw_msg,
                message_id=msg_id,
                group_id=group_id,
                at_bot=at_bot,
                adapter=self
            )
        return None

    @staticmethod
    def _is_at_bot(data: dict, raw_message: str) -> bool:
        """群消息是否 @ 了机器人自己。

        - 只认 QQ 号与本条事件的 self_id 完全相等的 @，@其他成员 / @全体成员 都不算；
        - 有结构化消息段（message 为数组）时以消息段为准，文本里形似 CQ 码的内容不算；
        - 只有字符串格式的消息才回退到 raw_message 里的 CQ 码匹配。
        """
        self_id = str(data.get("self_id") or "")
        if not self_id:
            return False
        segments = data.get("message")
        if isinstance(segments, list):
            return any(
                isinstance(segment, dict)
                and segment.get("type") == "at"
                and isinstance(segment.get("data"), dict)
                and str(segment["data"].get("qq", "")) == self_id
                for segment in segments
            )
        return bool(_at_cq_pattern(self_id).search(raw_message or ""))

    async def send_message(self, target: str, message: str):
        if target.startswith("private_"):
            user_id = int(target.split("_", 1)[1])
            payload = {
                "action": "send_private_msg",
                "params": {"user_id": user_id, "message": message}
            }
        elif target.startswith("group_"):
            group_id = int(target.split("_", 1)[1])
            payload = {
                "action": "send_group_msg",
                "params": {"group_id": group_id, "message": message}
            }
        else:
            print(f"[OneBot] 未知 target: {target}")
            return
        if self.ws:
            await self.ws.send(json.dumps(payload))

    async def stop(self):
        if self.ws:
            await self.ws.close()