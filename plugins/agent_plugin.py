from core.event import BaseEvent, GroupMessageEvent
from core.agent_manager import AgentManager

agent = AgentManager()

async def handle_event(event: BaseEvent, plugin=None):
    if not event.type.value.startswith("message"):
        return

    user_msg = event.message if hasattr(event, "message") else ""
    is_group = isinstance(event, GroupMessageEvent)
    at_bot = event.at_bot if hasattr(event, "at_bot") else False

    user_id = str(getattr(event, "user_id", "") or "")
    platform = getattr(event, "platform", "") or "unknown"
    # 会话按“平台 + 用户”隔离；群聊再加上群号，避免私聊内容被带到群里
    if is_group:
        session_id = f"{platform}_group{event.group_id}_user{user_id}"
    else:
        session_id = f"{platform}_private_user{user_id}"

    reply = await agent.process_message(user_msg, user_id=user_id, at_bot=at_bot,
                                        is_group=is_group, session_id=session_id)

    if not reply:
        return

    if isinstance(event, GroupMessageEvent):
        target = f"group_{event.group_id}"
    else:
        target = f"private_{event.user_id}"
    await event.adapter.send_message(target, reply)

__commands__ = {}