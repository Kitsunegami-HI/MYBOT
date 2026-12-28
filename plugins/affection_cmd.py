__plugin__ = {
    "name": "好感度查询",
    "version": "1.0.0",
    "description": "让用户查看自己和机器人的好感度。",
    "author": "MyBot",
    "commands": {"/查询好感度": "查看自己的好感度"},
    "config_schema": {
        "type": "object",
        "properties": {
            "reply": {"type": "string", "title": "回复格式", "description": "{score} 会换成实际分数",
                      "default": "当前好感度：{score}", "maxLength": 200}
        },
        "required": ["reply"],
    },
}

from core.event import BaseEvent, GroupMessageEvent

async def cmd_affection(event: BaseEvent, args: str, plugin=None):
    from core.bot import Bot
    bot = Bot.get_instance()
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        score = agent.get_affection(event.user_id)
        await _reply(event, plugin.config["reply"].replace("{score}", str(score)))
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
