import asyncio
import sys
from core.adapter import Adapter
from core.event import (
    BaseEvent, EventType,
    PrivateMessageEvent, GroupMessageEvent
)


class ConsoleAdapter(Adapter):
    def __init__(self):
        super().__init__(platform_name="console")

    async def start(self):
        print("[控制台适配器] 已启动，输入消息对话，输入 /exit 退出")
        loop = asyncio.get_running_loop()
        while True:
            try:
                text = await loop.run_in_executor(None, sys.stdin.readline)
            except EOFError:
                break
            if text == "":  # EOF when started without an interactive terminal
                break
            text = text.strip()
            if not text:
                continue
            if text == "/exit":
                print("[控制台适配器] 退出")
                break
            event = self._build_event(text)
            await self._emit_event(event)

    def _build_event(self, text: str) -> BaseEvent:
        if text.startswith("group:"):
            content = text[len("group:"):].strip()
            return GroupMessageEvent(
                type=EventType.MESSAGE_GROUP,
                platform=self.platform_name,
                user_id="console_user",
                user_name="控制台用户",
                message=content,
                group_id="g_console",
                at_bot=True,
                adapter=self
            )
        else:
            return PrivateMessageEvent(
                type=EventType.MESSAGE_PRIVATE,
                platform=self.platform_name,
                user_id="console_user",
                user_name="控制台用户",
                message=text,
                adapter=self
            )

    async def send_message(self, target: str, message: str):
        print(f"\n🤖 Bot: {message}\n> ", end="", flush=True)

    async def stop(self):
        pass
