from core.event import BaseEvent, GroupMessageEvent
from core.agent_manager import AgentManager

agent = AgentManager()

async def handle_event(event: BaseEvent, plugin=None):
    if not event.type.value.startswith("message"):
        return

    user_msg = event.message if hasattr(event, "message") else ""
    is_group = isinstance(event, GroupMessageEvent)
    at_bot = event.at_bot if hasattr(event, "at_bot") else False

    reply = await agent.process_message(user_msg, at_bot=at_bot, is_group=is_group)

    if not reply:
        return

    if isinstance(event, GroupMessageEvent):
        target = f"group_{event.group_id}"
    else:
        target = f"private_{event.user_id}"
    await event.adapter.send_message(target, reply)

__commands__ = {}