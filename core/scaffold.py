"""生成符合 docs/PLUGIN_SPEC.md 的插件模板。"""
import json
from pathlib import Path

from .plugin_manifest import API_VERSION, PluginError, check_id

MAIN_TEMPLATE = '''"""插件入口。接口约定见 docs/PLUGIN_SPEC.md"""


async def hello(event, args, plugin):
    await plugin.reply(event, plugin.config["greeting"])


__commands__ = {"/__ID__": hello}
'''


def create_plugin(name: str, description: str = "", base="plugins") -> str:
    check_id(name)
    folder = Path(base) / name
    if folder.exists() or folder.with_suffix(".py").exists():
        raise PluginError(f"插件 {name} 已存在")
    manifest = {
        "api_version": API_VERSION, "id": name, "name": name, "version": "0.1.0",
        "description": description or "还没有写说明", "author": "",
        "commands": {f"/{name}": "发送问候语"},
        "config_schema": {
            "type": "object",
            "properties": {
                "greeting": {"type": "string", "title": "问候语", "description": f"发送 /{name} 时的回复",
                             "default": "你好！"}
            },
        },
    }
    folder.mkdir(parents=True)
    (folder / "plugin.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (folder / "main.py").write_text(MAIN_TEMPLATE.replace("__ID__", name), encoding="utf-8")
    return f"plugins/{name}"
