import os

PLUGIN_TEMPLATE = '''"""
{name} 插件
{description}
"""
__storage_name__ = "{name}"
__default_config__ = {{"enable": True}}
__config_schema__ = {{
    "type": "object",
    "properties": {{
        "enable": {{"type": "boolean", "title": "启用插件", "default": True}}
    }}
}}

from core.event import BaseEvent, GroupMessageEvent

async def _reply(event, msg):
    target = f"group_{{event.group_id}}" if isinstance(event, GroupMessageEvent) else f"private_{{event.user_id}}"
    await event.adapter.send_message(target, msg)

async def handle_event(event: BaseEvent, plugin=None):
    if not event.type.value.startswith("message"):
        return
    if not plugin.config.get("enable", True):
        return

__commands__ = {{}}
'''

def create_plugin(name: str, description: str = ""):
    path = f"plugins/{name}.py"
    if os.path.exists(path):
        return {"error": "插件已存在"}
    with open(path, "w", encoding="utf-8") as f:
        f.write(PLUGIN_TEMPLATE.format(name=name, description=description))
    return {"status": "ok", "path": path}