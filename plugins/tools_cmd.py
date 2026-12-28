"""/tools：查看每个工具和技能是否可用、缺什么配置"""
__plugin__ = {
    "name": "工具状态",
    "version": "1.0.0",
    "description": "在聊天里查看每个工具和技能是否可用，只有管理员能用。",
    "author": "MyBot",
    "commands": {"/tools": "查看工具和技能的状态"},
}

from core.event import BaseEvent, GroupMessageEvent


async def cmd_tools(event: BaseEvent, args: str, plugin=None):
    from core import tools
    from plugins.agent_plugin import agent
    if agent.can_use_admin_tools(str(event.user_id)):
        agent.reload()          # 先读一遍配置，刚改的开关也能看到
        text = tools.status_report()
    else:
        text = "只有管理员能查看工具状态"
    target = f"group_{event.group_id}" if isinstance(event, GroupMessageEvent) else f"private_{event.user_id}"
    await event.adapter.send_message(target, text)

__commands__ = {
    "/tools": cmd_tools,
}
