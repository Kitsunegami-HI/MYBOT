# MyBot 插件开发指南

## 一、插件基础

### 1.1 插件结构

每个插件是一个 Python 文件，放在 `plugins/` 目录下。

**最小插件**：
```python
# plugins/hello.py
async def handle_event(event):
    if "hello" in event.message.lower():
        await event.adapter.send_message(f"private_{event.user_id}", "你好!")

__commands__ = {}
```

### 1.2 插件元数据

```python
"""
问候插件
向用户发送问候语
"""
__storage_name__ = "hello_plugin"      # 存储文件名
__default_config__ = {"enable": True}  # 默认配置
__config_schema__ = {                  # 配置表单定义（可选）
    "type": "object",
    "properties": {
        "enable": {"type": "boolean", "title": "启用插件"},
        "greeting": {"type": "string", "title": "问候语", "default": "你好"}
    }
}
```

## 二、插件能力

### 2.1 事件处理

```python
from core.event import BaseEvent, GroupMessageEvent

async def handle_event(event: BaseEvent, plugin=None):
    # 检查事件类型
    if not event.type.value.startswith("message"):
        return
    
    # 读取配置
    if not plugin.config.get("enable"):
        return
    
    # 处理消息
    msg = event.message
    if "测试" in msg:
        # 发送回复
        await _reply(event, plugin.config.get("greeting", "你好"))
```

### 2.2 命令处理

```python
async def ping_handler(event, args):
    """处理 /ping 命令"""
    await _reply(event, "pong!")

async def say_handler(event, args):
    """处理 /say 命令，带参数"""
    if args:
        await _reply(event, f"你说：{args}")
    else:
        await _reply(event, "请提供要说的内容")

__commands__ = {
    "/ping": ping_handler,
    "/say": say_handler
}
```

### 2.3 数据存储

```python
# 持久化存储（JSON文件）
plugin.storage.set("key", "value")
value = plugin.storage.get("key", "default")

# 批量存储
plugin.storage.save({
    "user_count": 100,
    "last_update": "2024-01-01"
})

# 获取全部
data = plugin.storage.get_all()

# 删除
plugin.storage.delete("key")
```

### 2.4 用户会话

```python
# 临时会话（自动过期）
plugin.session.set(event.user_id, "step", "waiting_input")
step = plugin.session.get(event.user_id, "step")

# 获取用户所有会话
session_data = plugin.session.get_all(event.user_id)

# 清除用户会话
plugin.session.clear_user(event.user_id)
```

### 2.5 定时任务

```python
import asyncio

async def schedule(plugin):
    """每分钟执行一次"""
    while True:
        # 执行任务
        print("定时任务执行中...")
        
        # 等待60秒
        await asyncio.sleep(60)
```

### 2.6 发送消息

```python
async def _reply(event, msg):
    """通用回复函数"""
    from core.event import GroupMessageEvent
    
    if isinstance(event, GroupMessageEvent):
        target = f"group_{event.group_id}"
    else:
        target = f"private_{event.user_id}"
    
    await event.adapter.send_message(target, msg)
```

## 三、完整示例

### 示例1：计数器插件

```python
"""
计数器插件
记录用户调用次数
"""
__storage_name__ = "counter"
__default_config__ = {"enable": True}

from core.event import BaseEvent

async def handle_event(event: BaseEvent, plugin=None):
    if not event.type.value.startswith("message"):
        return
    
    if not plugin.config.get("enable"):
        return
    
    # 初始化计数
    count = plugin.storage.get("count", 0)
    count += 1
    plugin.storage.set("count", count)
    
    # 回复当前次数
    await _reply(event, f"当前调用次数：{count}")

async def _reply(event, msg):
    target = f"private_{event.user_id}"
    if hasattr(event, "group_id"):
        target = f"group_{event.group_id}"
    await event.adapter.send_message(target, msg)

__commands__ = {}
```

### 示例2：天气查询插件

```python
"""
天气查询插件
"""
__storage_name__ = "weather"
__default_config__ = {"enable": True, "api_key": ""}

from core.event import BaseEvent
import requests

async def weather_handler(event, city, plugin):
    """处理 /天气 城市 命令"""
    if not plugin.config.get("enable"):
        return
    
    api_key = plugin.config.get("api_key", "")
    if not api_key:
        await _reply(event, "请先配置天气 API Key")
        return
    
    try:
        # 调用天气 API
        url = f"https://api.weather.com/xxx?key={api_key}&city={city}"
        resp = requests.get(url, timeout=5)
        data = resp.json()
        
        # 格式化回复
        weather = data.get("weather", "晴")
        temp = data.get("temperature", "20")
        msg = f"{city}天气：{weather}，温度：{temp}°C"
        await _reply(event, msg)
        
    except Exception as e:
        await _reply(event, f"查询失败：{str(e)}")

async def _reply(event, msg):
    target = f"private_{event.user_id}"
    await event.adapter.send_message(target, msg)

__commands__ = {
    "/天气": weather_handler
}
```

### 示例3：签到插件

```python
"""
签到插件
记录用户每日签到
"""
__storage_name__ = "sign_in"
__default_config__ = {"enable": True, "reward": 10}

from core.event import BaseEvent
from datetime import datetime

async def sign_handler(event, args, plugin):
    """处理 /签到 命令"""
    if not plugin.config.get("enable"):
        return
    
    user_id = event.user_id
    today = datetime.now().strftime("%Y-%m-%d")
    
    # 获取用户签到记录
    records = plugin.storage.get("records", {})
    user_record = records.get(user_id, {})
    
    # 检查是否已签到
    if user_record.get("date") == today:
        await _reply(event, "❌ 今天已经签到过了")
        return
    
    # 记录签到
    user_record = {
        "date": today,
        "count": user_record.get("count", 0) + 1
    }
    records[user_id] = user_record
    plugin.storage.set("records", records)
    
    # 计算奖励
    reward = plugin.config.get("reward", 10)
    msg = f"✅ 签到成功！获得 {reward} 积分\n" \
          f"累计签到：{user_record['count']} 天"
    await _reply(event, msg)

async def _reply(event, msg):
    target = f"private_{event.user_id}"
    await event.adapter.send_message(target, msg)

__commands__ = {
    "/签到": sign_handler
}
```

## 四、高级功能

### 4.1 调用 AI

```python
from plugins.agent_plugin import agent

async def handle_event(event, plugin):
    # 调用 AI 处理
    reply = await agent.process_message(
        "请用一句话介绍你自己",
        user_id=event.user_id
    )
    await _reply(event, reply)
```

### 4.2 使用工具

```python
from core.tools import get_weather

async def handle_event(event, plugin):
    weather = get_weather("北京")
    await _reply(event, f"北京天气：{weather}")
```

### 4.3 事件优先级

通过文件名控制加载顺序（字母序）：
- `plugins/_01_priority.py` - 高优先级
- `plugins/_02_normal.py` - 普通
- `plugins/_99_last.py` - 低优先级

### 4.4 插件间通信

通过存储共享数据：
```python
# plugin_a.py
plugin.storage.set("shared_data", {"key": "value"})

# plugin_b.py
data = plugin.storage.get("shared_data", {})
```

## 五、调试技巧

### 5.1 日志输出
```python
import logging
logger = logging.getLogger(__name__)

logger.info("信息日志")
logger.warning("警告日志")
logger.error("错误日志")
```

### 5.2 临时测试
```python
if __name__ == "__main__":
    # 测试代码
    pass
```

### 5.3 查看存储
访问 Web 控制台 → 插件 → 查看配置和存储

## 六、发布插件

### 6.1 打包插件
```
my_plugin/
├── my_plugin.py
├── README.md
├── LICENSE
└── requirements.txt (依赖)
```

### 6.2 上传到插件市场
1. 压缩为 ZIP
2. 上传到 Web 控制台
3. 填写插件信息

### 6.3 共享
直接分享 `.py` 文件，用户放入 `plugins/` 目录即可

## 七、最佳实践

1. **命名规范**：使用小写和下划线，如 `weather_checker.py`
2. **错误处理**：使用 try-except 捕获异常
3. **配置管理**：敏感信息放在配置中
4. **性能优化**：避免阻塞操作，使用异步
5. **代码注释**：添加必要的注释
6. **单元测试**：编写测试用例
7. **文档完整**：提供 README 说明

## 八、常见问题

### Q: 插件加载失败？
A: 检查 Python 语法错误，查看 `bot.log` 错误日志

### Q: 配置不生效？
A: 检查 `__default_config__` 和 `__config_schema__` 定义

### Q: 存储数据丢失？
A: 确保调用了 `plugin.storage.save()`，检查文件权限

### Q: 如何更新插件？
A: 修改代码后，在 Web 控制台点击"重载插件"
