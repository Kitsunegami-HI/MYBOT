# MyBot - API 参考文档

## 目录

- [概述](#概述)
- [Web API](#web-api)
- [WebSocket API](#websocket-api)
- [Python API](#python-api)
- [事件系统](#事件系统)
- [插件接口](#插件接口)

---

## 概述

本文档详细说明 MyBot 提供的所有 API 接口，包括 Web API、WebSocket API 和 Python API。

---

## Web API

### 基础信息

- **基础 URL**: `http://localhost:8000`
- **认证**: 暂无（建议自行添加）
- **格式**: JSON

---

### 系统相关

#### 获取系统状态

**GET** `/api/status`

**响应**:
```json
{
  "system": {
    "python_version": "3.9.0",
    "system": "Windows",
    "uptime_seconds": 3600,
    "running": true
  },
  "adapters": [
    {
      "name": "onebot",
      "running": true
    }
  ],
  "plugins": [
    {
      "name": "agent_plugin",
      "has_command_handler": false,
      "has_event_handler": true
    }
  ],
  "stats": {
    "total_messages": 100,
    "tool_calls": 10,
    "start_time": "2024-12-31T00:00:00",
    "daily_messages": {
      "2024-12-31": 100
    },
    "total_tokens": 5000
  },
  "tokens": {
    "main_ai": 4000,
    "sub_ai": 1000,
    "total": 5000
  }
}
```

#### 获取性能数据

**GET** `/api/performance`

**响应**:
```json
{
  "cpu": 15.5,
  "memory": 45.2,
  "disk": 60.1,
  "process_memory": 125.3
}
```

---

### 配置管理

#### 获取配置

**GET** `/api/config`

**响应**:
```json
{
  "llm_provider": "deepseek",
  "llm_api_key": "",
  "main_persona": "...",
  "behavior": {
    "proactive": true,
    "group_at_only": true
  }
}
```

#### 更新配置

**POST** `/api/config`

**请求体**:
```json
{
  "llm_provider": "deepseek",
  "llm_api_key": "",
  "main_persona": "你是猫娘..."
}
```

**响应**:
```json
{
  "status": "ok"
}
```

#### 重载配置

**POST** `/api/config/reload`

**响应**:
```json
{
  "status": "ok"
}
```

---

### 插件管理

#### 获取插件列表

**GET** `/api/plugins`

**响应**:
```json
[
  {
    "name": "agent_plugin",
    "has_commands": false,
    "has_event_handler": true,
    "has_schedule": false,
    "config_schema": {...},
    "config": {...}
  }
]
```

#### 获取插件配置

**GET** `/api/plugins/{name}/config`

**响应**:
```json
{
  "name": "my_plugin",
  "config": {
    "enable": true,
    "setting1": "value1"
  },
  "schema": {
    "type": "object",
    "properties": {...}
  }
}
```

#### 更新插件配置

**POST** `/api/plugins/{name}/config`

**请求体**:
```json
{
  "enable": true,
  "setting1": "value1"
}
```

**响应**:
```json
{
  "status": "ok"
}
```

#### 创建插件模板

**POST** `/api/plugins/scaffold`

**请求体**:
```json
{
  "name": "my_plugin",
  "description": "我的插件"
}
```

**响应**:
```json
{
  "status": "ok",
  "path": "plugins/my_plugin.py"
}
```

#### 上传插件

**POST** `/api/plugins/upload` (multipart/form-data)

**参数**:
- `file`: ZIP 文件

**响应**:
```json
{
  "status": "ok",
  "plugin": "my_plugin",
  "message": "插件已安装并激活"
}
```

---

### 对话接口

#### 发送消息

**POST** `/api/chat`

**请求体**:
```json
{
  "message": "你好"
}
```

**响应**:
```json
{
  "reply": "你好喵~"
}
```

---

### 日志管理

#### 获取日志

**GET** `/api/logs`

**响应**:
```json
[
  {"role": "user", "content": "你好"},
  {"role": "bot", "content": "你好喵~"}
]
```

#### 获取日志文件

**GET** `/api/logs/file?lines=200`

**响应**:
```json
{
  "content": "日志内容..."
}
```

#### 清空日志

**POST** `/api/logs/clear`

**响应**:
```json
{
  "status": "ok"
}
```

---

### 知识库管理

#### 获取知识列表

**GET** `/api/knowledge`

**响应**:
```json
[
  {
    "title": "使用说明",
    "content": "...",
    "tags": ["帮助", "使用"],
    "file": "使用说明.json"
  }
]
```

#### 添加知识

**POST** `/api/knowledge`

**请求体**:
```json
{
  "title": "使用说明",
  "content": "详细内容...",
  "tags": "帮助,使用"
}
```

**响应**:
```json
{
  "status": "ok"
}
```

#### 删除知识

**DELETE** `/api/knowledge/{filename}`

**响应**:
```json
{
  "status": "ok"
}
```

---

### 直播控制

#### 开始直播

**POST** `/api/live/start`

**请求体**:
```json
{
  "topic": "今天聊聊天",
  "stream": false
}
```

**响应**:
```json
{
  "message": "大家好喵~欢迎来到直播间！今天聊聊天"
}
```

#### 结束直播

**POST** `/api/live/stop`

**响应**:
```json
{
  "message": "今天很开心~下次再见喵！共收到 100 个赞！"
}
```

#### 切换主播（妹妹）

**POST** `/api/live/switch_sis`

**响应**:
```json
{
  "message": "嗨嗨~我是小莓♪ 姐姐让我来陪大家玩一会儿~"
}
```

#### 切换主播（姐姐）

**POST** `/api/live/switch_sister`

**响应**:
```json
{
  "message": "喵~我回来了！刚才妹妹有没有好好表现？"
}
```

#### 获取直播状态

**GET** `/api/live/status`

**响应**:
```json
{
  "status": "sister",
  "viewers": 50,
  "likes": 100,
  "duration": 3600,
  "chat_count": 100,
  "history": [...]
}
```

---

### Minecraft 控制

#### 获取配置

**GET** `/api/minecraft/config`

**响应**:
```json
{
  "enabled": true,
  "host": "127.0.0.1",
  "port": 25565,
  "username": "MyBot_AI",
  "auth": "offline"
}
```

#### 更新配置

**POST** `/api/minecraft/config`

**请求体**:
```json
{
  "enabled": true,
  "host": "127.0.0.1",
  "port": 25565,
  "username": "MyBot_AI",
  "auth": "offline"
}
```

**响应**:
```json
{
  "status": "ok"
}
```

#### 获取状态

**GET** `/api/minecraft/status`

**响应**:
```json
{
  "username": "MyBot_AI",
  "position": [0, 0, 0],
  "yaw": 0.0,
  "pitch": 0.0,
  "health": 20,
  "food": 20,
  "game_mode": "survival",
  "inventory": [],
  "equipment": {},
  "nearby_players": [],
  "connected": true
}
```

#### 发送命令

**POST** `/api/minecraft/command`

**请求体**:
```json
{
  "command": "say 你好"
}
```

**响应**:
```json
{
  "status": "ok"
}
```

#### 上传整合包

**POST** `/api/minecraft/packs` (multipart/form-data)

**参数**:
- `file`: ZIP 文件

**响应**:
```json
{
  "status": "ok",
  "filename": "pack.zip"
}
```

#### 获取整合包列表

**GET** `/api/minecraft/packs`

**响应**:
```json
[
  {
    "name": "pack.zip",
    "size": 102400,
    "modified": "2024-12-31T00:00:00"
  }
]
```

#### 删除整合包

**DELETE** `/api/minecraft/packs/{filename}`

**响应**:
```json
{
  "status": "ok"
}
```

---

### 虚拟形象控制

#### 设置控制

**POST** `/api/avatar/control`

**请求体**:
```json
{
  "expression": "happy",
  "mouth_open": 0.5,
  "is_talking": true,
  "position_x": 0,
  "position_y": 0,
  "scale": 1.0,
  "animation": "idle"
}
```

**响应**:
```json
{
  "status": "ok"
}
```

#### 获取状态

**GET** `/api/avatar/state`

**响应**:
```json
{
  "expression": "happy",
  "mouth_open": 0.5,
  "is_talking": true,
  "position_x": 0,
  "position_y": 0,
  "scale": 1.0,
  "animation": "idle"
}
```

---

### VMC 测试

#### 测试连接

**POST** `/api/vmc/test`

**请求体**:
```json
{
  "ip": "127.0.0.1",
  "port": 39539
}
```

**响应**:
```json
{
  "success": true,
  "message": "已持续发送 3 秒开心表情到 127.0.0.1:39539"
}
```

---

## WebSocket API

### VMC 转发

**连接**: `ws://localhost:8000/ws/vmc`

**消息格式**:
```json
// 骨骼数据
{
  "type": "bone",
  "name": "Head",
  "position": [0, 0, 0],
  "rotation": [0, 0, 0, 1]
}

// BlendShape 数据
{
  "type": "blendshape",
  "name": "Blink",
  "weight": 1.0
}
```

---

### Minecraft 桥接

**连接**: `ws://localhost:8000/ws/minecraft`

**接收消息**:
```json
// 聊天消息
{
  "type": "chat",
  "username": "Player",
  "message": "你好"
}

// 玩家加入
{
  "type": "player_joined",
  "username": "Player"
}

// 玩家离开
{
  "type": "player_left",
  "username": "Player"
}

// 位置更新
{
  "type": "ai_position",
  "position": [0, 0, 0],
  "yaw": 0.0,
  "pitch": 0.0
}

// 附近玩家
{
  "type": "nearby_players",
  "players": [
    {"name": "Player1", "distance": 5.0},
    {"name": "Player2", "distance": 10.0}
  ]
}

// 血量更新
{
  "type": "health_update",
  "health": 20,
  "food": 20
}

// 物品栏更新
{
  "type": "inventory_update",
  "inventory": [...],
  "equipment": {...}
}

// 游戏模式
{
  "type": "gamemode_update",
  "gamemode": "survival"
}
```

**发送消息**:
```json
// 发送聊天
{
  "type": "send_chat",
  "message": "你好"
}

// 发送命令
{
  "type": "send_command",
  "command": "say 你好"
}
```

---

### TTS 流式

**连接**: `ws://localhost:8000/ws/tts`

**发送**:
```json
{
  "text": "你好，我是猫娘"
}
```

**接收**:
```json
// 状态
{
  "status": "done"
}

// 错误
{
  "error": "错误信息"
}

// 音频数据 (二进制)
<binary data>
```

---

## Python API

### 核心类

#### Bot

```python
from core.bot import Bot

bot = Bot()
bot.add_adapter(adapter)        # 添加适配器
await bot.run()                 # 运行
bot.get_system_info()           # 系统信息
bot.get_adapters_status()       # 适配器状态
bot.get_plugins_info()          # 插件信息
```

#### Adapter

```python
from core.adapter import Adapter

class MyAdapter(Adapter):
    async def start(self):
        """启动适配器"""
        pass
    
    async def send_message(self, target, message):
        """发送消息"""
        pass
    
    async def stop(self):
        """停止适配器"""
        pass
```

#### Plugin

```python
from core.plugin_manager import Plugin

plugin = Plugin(name, module, manager)
plugin.config                     # 配置字典
plugin.storage                    # 存储对象
plugin.session                    # 会话对象
plugin.schedule_task             # 定时任务
```

#### AgentManager

```python
from core.agent_manager import AgentManager

agent = AgentManager("config/agents.yaml")
await agent.process_message(msg, user_id)     # 处理消息
await agent.process_message_stream(msg, user_id)  # 流式处理
await agent.start_live()          # 开始直播
await agent.end_live()            # 结束直播
agent.reload()                    # 重载配置
agent.close()                     # 关闭
```

#### AIBackend

```python
from core.ai_backend import AIBackend

ai = AIBackend(
    api_key="xxx",
    base_url="https://api.deepseek.com/v1",
    model="deepseek-chat",
    system_prompt="你是猫娘"
)

# 非流式对话
result = await ai.chat("你好")
print(result["content"])

# 流式对话
async for chunk in ai.chat_stream("你好"):
    print(chunk, end="")

ai.clear_history()                # 清空历史
ai.total_tokens                   # 总 token 数
```

---

### 工具函数

#### PluginStorage

```python
storage = PluginStorage("plugins/storage", "my_plugin")
storage.set("key", "value")       # 设置值
value = storage.get("key", "default")  # 获取值
storage.delete("key")             # 删除键
storage.save()                    # 保存到文件
data = storage.get_all()          # 获取所有数据
```

#### PluginSession

```python
session = PluginSession(timeout=600)
session.set(user_id, "key", "value")  # 设置会话
value = session.get(user_id, "key")   # 获取会话
session.clear_user(user_id)           # 清除用户会话
data = session.get_all(user_id)       # 获取所有会话
```

---

### 事件类型

#### BaseEvent

```python
from core.event import BaseEvent, EventType

event = BaseEvent(
    type=EventType.MESSAGE_PRIVATE,
    platform="onebot",
    raw_data={"key": "value"}
)

event.type                        # 事件类型
event.platform                    # 平台名称
event.time                        # 时间戳
event.raw_data                    # 原始数据
event.cancel()                    # 取消事件
event.is_cancelled()              # 是否取消
```

#### MessageEvent

```python
from core.event import MessageEvent

event = MessageEvent(
    type=EventType.MESSAGE_PRIVATE,
    platform="onebot",
    message_id="123",
    user_id="456",
    user_name="张三",
    message="你好",
    message_type="text"
)

event.message                     # 消息内容
event.user_id                     # 用户ID
event.user_name                   # 用户名
event.message_id                  # 消息ID
event.get_text()                  # 获取文本
event.get_user_id()               # 获取用户ID
```

---

## 事件系统

### 事件类型枚举

```python
from core.event import EventType

EventType.MESSAGE_PRIVATE         # 私聊消息
EventType.MESSAGE_GROUP           # 群聊消息
EventType.NOTICE_GROUP_INCREASE   # 群成员增加
EventType.NOTICE_FRIEND_ADD       # 好友添加
EventType.META_HEARTBEAT          # 心跳
EventType.META_CONNECT            # 连接
EventType.META_DISCONNECT         # 断开连接
```

### 自定义事件

```python
from dataclasses import dataclass
from core.event import BaseEvent, EventType

@dataclass
class CustomEvent(BaseEvent):
    custom_field: str = ""
    custom_value: int = 0
```

---

## 插件接口

### 插件元数据

```python
__storage_name__ = "my_plugin"           # 存储文件名
__default_config__ = {"enable": True}    # 默认配置
__config_schema__ = {                    # 配置表单定义
    "type": "object",
    "properties": {
        "enable": {
            "type": "boolean",
            "title": "启用插件"
        }
    }
}
```

### 插件函数

```python
async def handle_event(event: BaseEvent, plugin=None):
    """
    事件处理器
    
    Args:
        event: 事件对象
        plugin: 插件实例（可选）
    """
    pass

async def schedule(plugin):
    """
    定时任务
    
    Args:
        plugin: 插件实例
    """
    while True:
        # 任务逻辑
        await asyncio.sleep(60)
```

### 命令定义

```python
async def command_handler(event, args, plugin=None):
    """
    命令处理器
    
    Args:
        event: 事件对象
        args: 命令参数
        plugin: 插件实例（可选）
    """
    pass

__commands__ = {
    "/cmd": command_handler
}
```

---

## 错误码

| 代码 | 含义 | 处理建议 |
|------|------|----------|
| 400 | 请求参数错误 | 检查请求格式 |
| 401 | 未授权 | 检查认证信息 |
| 404 | 资源不存在 | 检查路径 |
| 500 | 服务器错误 | 查看日志 |
| 503 | 服务不可用 | 检查服务状态 |

---

## 版本历史

- **v1.0.0** (2024-12-31) - 初始版本

---

**提示**：本文档会随版本更新。建议查看最新版本的文档。
