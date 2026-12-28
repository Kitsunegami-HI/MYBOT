"""
管理员插件：/ban, /unban, /admin
"""
__plugin__ = {
    "name": "管理员命令",
    "version": "1.0.0",
    "description": "封禁、解封用户和查看管理员名单，只有管理员能用。",
    "author": "MyBot",
    "commands": {"/ban": "封禁用户：/ban QQ号", "/unban": "解封用户：/unban QQ号", "/admin": "查看管理员和黑名单"},
}

from core.event import BaseEvent, GroupMessageEvent
from core.bot import Bot

async def _reply(event, msg):
    if isinstance(event, GroupMessageEvent):
        target = f"group_{event.group_id}"
    else:
        target = f"private_{event.user_id}"
    await event.adapter.send_message(target, msg)

async def cmd_ban(event, args, plugin=None):
    """封禁用户：/ban @用户"""
    bot = Bot.get_instance()
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if not agent_plugin:
        await _reply(event, "系统错误")
        return
    from plugins.agent_plugin import agent
    if not agent.is_admin(event.user_id):
        await _reply(event, "权限不足")
        return

    # 解析目标用户ID（简单支持 @提及 或直接输入QQ号）
    target_id = args.strip()
    if not target_id:
        await _reply(event, "用法：/ban QQ号")
        return

    # 更新黑名单
    import yaml
    config_path = "config/agents.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    perms = config.get("permissions", {})
    blacklist = [str(i).strip() for i in perms.get("blacklist_users", [])]
    if target_id not in blacklist:
        blacklist.append(target_id)
        perms["blacklist_users"] = blacklist
        config["permissions"] = perms
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
        # 重载配置使生效
        agent.reload()
        await _reply(event, f"已将 {target_id} 加入黑名单")
    else:
        await _reply(event, f"{target_id} 已在黑名单中")

async def cmd_unban(event, args, plugin=None):
    """解封：/unban QQ号"""
    bot = Bot.get_instance()
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if not agent_plugin:
        await _reply(event, "系统错误")
        return
    from plugins.agent_plugin import agent
    if not agent.is_admin(event.user_id):
        await _reply(event, "权限不足")
        return

    target_id = args.strip()
    if not target_id:
        await _reply(event, "用法：/unban QQ号")
        return

    import yaml
    config_path = "config/agents.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    perms = config.get("permissions", {})
    blacklist = [str(i).strip() for i in perms.get("blacklist_users", [])]
    if target_id in blacklist:
        blacklist.remove(target_id)
        perms["blacklist_users"] = blacklist
        config["permissions"] = perms
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
        agent.reload()
        await _reply(event, f"已将 {target_id} 移出黑名单")
    else:
        await _reply(event, f"{target_id} 不在黑名单中")

async def cmd_admin(event, args, plugin=None):
    """查看管理员列表"""
    bot = Bot.get_instance()
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if not agent_plugin:
        await _reply(event, "系统错误")
        return
    from plugins.agent_plugin import agent
    if not agent.is_admin(event.user_id):
        await _reply(event, "权限不足")
        return
    admins = [str(i) for i in agent.permissions_config.get("admin_users", [])]
    blacklist = [str(i) for i in agent.permissions_config.get("blacklist_users", [])]
    await _reply(event, f"管理员：{', '.join(admins) if admins else '未设置'}\n黑名单：{', '.join(blacklist) if blacklist else '无'}")

__commands__ = {
    "/ban": cmd_ban,
    "/unban": cmd_unban,
    "/admin": cmd_admin,
}
