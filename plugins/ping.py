from core.event import BaseEvent, GroupMessageEvent

async def ping_handler(event: BaseEvent, args: str):
    if isinstance(event, GroupMessageEvent):
        target = f"group_{event.group_id}"
    else:
        target = f"private_{event.user_id}"
    await event.adapter.send_message(target, "pong!")

__commands__ = {
    "/ping": ping_handler,
}