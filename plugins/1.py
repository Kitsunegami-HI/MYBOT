"""
1 插件

"""
__storage_name__ = "1"
__default_config__ = {"enable": True}
__config_schema__ = {
    "type": "object",
    "properties": {
        "enable": {"type": "boolean", "title": "启用插件", "default": True}
    }
}

from core.event import BaseEvent, GroupMessageEvent

async def _reply(event, msg):
    target = f"group_{event.group_id}" if isinstance(event, GroupMessageEvent) else f"private_{event.user_id}"
    await event.adapter.send_message(target, msg)

async def handle_event(event: BaseEvent, plugin=None):
    if not event.type.value.startswith("message"):
        return
    if not plugin.config.get("enable", True):
        return

__commands__ = {}
