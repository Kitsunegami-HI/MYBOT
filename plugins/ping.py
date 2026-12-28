"""检查机器人是否在线"""
__plugin__ = {
    "name": "在线检查",
    "version": "1.0.0",
    "description": "发送 /ping，机器人在线就会回复。",
    "author": "MyBot",
    "commands": {"/ping": "检查机器人是否在线"},
    "config_schema": {
        "type": "object",
        "properties": {
            "reply": {"type": "string", "title": "回复内容", "description": "收到 /ping 时回复的文字",
                      "default": "pong!", "maxLength": 200}
        },
        "required": ["reply"],
    },
}


async def ping_handler(event, args, plugin):
    await plugin.reply(event, plugin.config["reply"])


__commands__ = {"/ping": ping_handler}
