from core.event import BaseEvent, GroupMessageEvent

async def cmd_affection(event: BaseEvent, args: str, plugin=None):
    from core.bot import Bot
    bot = Bot.get_instance()
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        score = agent.get_affection(event.user_id)
        await _reply(event, f"当前好感度：{score}")
    else:
        await _reply(event, "好感度系统暂未初始化")

async def _reply(event, msg):
    if isinstance(event, GroupMessageEvent):
        target = f"group_{event.group_id}"
    else:
        target = f"private_{event.user_id}"
    await event.adapter.send_message(target, msg)

__commands__ = {
    "/查询好感度": cmd_affection,
}