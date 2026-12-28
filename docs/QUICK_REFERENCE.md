# MyBot - 快速参考手册

## 目录

- [常用命令](#常用命令)
- [配置速查](#配置速查)
- [API 速查](#api-速查)
- [插件开发速查](#插件开发速查)
- [故障排查速查](#故障排查速查)

---

## 常用命令

### 启动和停止

```bash
# 启动
python main.py

# 重启（Linux/Mac）
pkill -f main.py && python main.py

# 后台运行（Linux）
nohup python main.py > output.log 2>&1 &

# 使用 screen
screen -S mybot
python main.py
# Ctrl+A, D 退出 screen
# screen -r mybot 恢复
```

### 日志查看

```bash
# 实时查看日志
tail -f data/logs/bot.log

# 查看最后100行
tail -n 100 data/logs/bot.log

# 搜索关键词
grep "ERROR" data/logs/bot.log
```

### 依赖管理

```bash
# 安装依赖
pip install -r requirements.txt

# 更新依赖
pip install -r requirements.txt --upgrade

# 导出依赖
pip freeze > requirements.txt
```

---

## 配置速查

### LLM 配置

```yaml
llm_provider: "deepseek"       # deepseek, openai, qwen, custom
llm_api_key: ""                # API Key
llm_main_model: "deepseek-chat"
llm_sub_model: "deepseek-reasoner"
```

### 平台配置

```yaml
# OneBot (QQ)
adapters:
  onebot_ws_url: "ws://127.0.0.1:6700"

# B站直播
bilibili_live:
  room_id: "1234567"
  cookie: "SESSDATA=xxx;buvid3=xxx"
  uid: "1234567"

# Minecraft
minecraft:
  enabled: true
  host: "127.0.0.1"
  port: 25565
  username: "MyBot_AI"
```

### 虚拟形象

```yaml
vmc:
  enabled: true
  ip: "127.0.0.1"
  port: 39539

vrm:
  enabled: true
  model_path: "static/vrm/Chocolat.vrm"
```

### 语音配置

```yaml
tts:
  enabled: true
  provider: "fish"
  fish_api_key: "xxx"
  fish_voice: "default"

stt:
  enabled: true
  api_base: "https://api.openai.com/v1"
  api_key: "xxx"
  model: "whisper-1"
```

---

## API 速查

### Web API

#### 系统状态
```
GET /api/status
```

#### 配置管理
```
GET /api/config          # 获取配置
POST /api/config         # 更新配置
POST /api/config/reload  # 重载配置
```

#### 插件管理
```
GET /api/plugins                  # 列出插件
GET /api/plugins/{name}/config    # 获取插件配置
POST /api/plugins/{name}/config   # 更新插件配置
POST /api/plugins/scaffold        # 创建插件模板
POST /api/plugins/upload          # 上传插件
```

#### 对话接口
```
POST /api/chat
{
  "message": "你好"
}
```

#### 知识库
```
GET /api/knowledge        # 列出知识
POST /api/knowledge       # 添加知识
DELETE /api/knowledge/{filename}  # 删除知识
```

#### 直播控制
```
POST /api/live/start      # 开播
POST /api/live/stop       # 下播
POST /api/live/switch_sis     # 换妹妹
POST /api/live/switch_sister  # 换姐姐
GET /api/live/status      # 直播状态
```

#### Minecraft
```
GET /api/minecraft/config     # 配置
POST /api/minecraft/config    # 更新配置
GET /api/minecraft/status     # 状态
POST /api/minecraft/command   # 发送命令
```

### WebSocket

#### VMC 转发
```
ws://127.0.0.1:8000/ws/vmc
```

#### Minecraft 桥接
```
ws://127.0.0.1:8000/ws/minecraft
```

#### TTS 流式
```
ws://127.0.0.1:8000/ws/tts
```

---

## 插件开发速查

正式约定见 [PLUGIN_SPEC.md](PLUGIN_SPEC.md)。

### 基础模板

```python
"""
插件名称
插件描述
"""
__storage_name__ = "plugin_name"
__default_config__ = {"enable": True}

from core.event import BaseEvent

async def handle_event(event: BaseEvent, plugin=None):
    """事件处理器"""
    if not event.type.value.startswith("message"):
        return
    
    if not plugin.config.get("enable"):
        return
    
    # 处理逻辑
    pass

__commands__ = {}
```

### 命令处理器

```python
async def command_handler(event, args, plugin=None):
    """处理 /cmd 命令"""
    # args 是命令参数
    await _reply(event, f"参数: {args}")

__commands__ = {
    "/cmd": command_handler
}
```

### 数据存储

```python
# 持久化存储
plugin.storage.set("key", "value")
value = plugin.storage.get("key", "default")
all_data = plugin.storage.get_all()

# 用户会话
plugin.session.set(user_id, "key", "value")
value = plugin.session.get(user_id, "key")
plugin.session.clear_user(user_id)
```

### 发送消息

```python
async def _reply(event, msg):
    """发送回复"""
    from core.event import GroupMessageEvent
    
    if isinstance(event, GroupMessageEvent):
        target = f"group_{event.group_id}"
    else:
        target = f"private_{event.user_id}"
    
    await event.adapter.send_message(target, msg)
```

### 调用 AI

```python
from plugins.agent_plugin import agent

reply = await agent.process_message("你好", user_id=event.user_id)
```

### 定时任务

```python
import asyncio

async def schedule(plugin):
    """每60秒执行一次"""
    while True:
        # 任务逻辑
        await asyncio.sleep(60)
```

---

## 故障排查速查

### 连接问题

| 问题 | 检查点 | 解决方案 |
|------|--------|----------|
| OneBot 连接失败 | NapCat 是否运行 | 启动 NapCat |
| 端口被占用 | `netstat -an \| grep 8000` | 修改端口 |
| B站连接失败 | Cookie 是否有效 | 更新 Cookie |

### AI 问题

| 问题 | 检查点 | 解决方案 |
|------|--------|----------|
| 不回复 | API Key 是否正确 | 检查配置 |
| 回复慢 | 网络连接 | 检查网络 |
| 错误信息 | 查看日志 | `tail -f data/logs/bot.log` |

### 虚拟形象问题

| 问题 | 检查点 | 解决方案 |
|------|--------|----------|
| 表情不变化 | Warudo 是否启动 | 启动 Warudo |
| VMC 连接失败 | 端口配置 | 检查 vmc.port |
| 模型加载失败 | 文件路径 | 检查 model_path |

### 插件问题

| 问题 | 检查点 | 解决方案 |
|------|--------|----------|
| 加载失败 | 语法错误 | 检查代码 |
| 配置不生效 | 重载插件 | 在 Web 控制台重载 |
| 存储异常 | 文件权限 | 检查权限 |

### 性能问题

| 问题 | 检查点 | 解决方案 |
|------|--------|----------|
| 内存高 | 对话历史 | 减少 max_history |
| CPU 高 | 死循环 | 检查插件代码 |
| 响应慢 | 模型速度 | 使用更快的模型 |

---

## 快捷键（Web 控制台）

| 操作 | 快捷键 |
|------|--------|
| 搜索 | Ctrl+F |
| 刷新 | F5 |
| 开发者工具 | F12 |

---

## 常用路径

```
配置文件:     config/agents.yaml
环境变量:     config/.env
日志文件:     data/logs/bot.log
记忆文件:     data/memory/main.json
知识库:       data/knowledge/
插件目录:     plugins/
静态资源:     static/
```

---

## 环境变量

```bash
# LLM 配置
MYBOT_LLM_API_KEY=sk-xxx
MYBOT_EMBEDDING_API_KEY=sk-xxx

# 调试模式
MYBOT_DEBUG=true

# 其他
MYBOT_LOG_LEVEL=INFO
```

---

## 调试技巧

### 打印变量
```python
from pprint import pprint
pprint(variable)
```

### 性能分析
```python
import cProfile
cProfile.run('function()', 'stats.prof')
```

### 内存分析
```python
import tracemalloc
tracemalloc.start()
# ... 代码 ...
snapshot = tracemalloc.take_snapshot()
```

---

## 常见错误代码

| 代码 | 含义 | 处理 |
|------|------|------|
| 400 | 请求错误 | 检查参数 |
| 401 | 未授权 | 检查 API Key |
| 404 | 未找到 | 检查路径 |
| 500 | 服务器错误 | 查看日志 |
| 503 | 服务不可用 | 检查服务状态 |

---

**提示**：更多详细信息请参考完整文档：
- [README.md](../README.md) - 项目介绍
- [CONFIG_GUIDE.md](../docs/CONFIG_GUIDE.md) - 配置指南
- [PLUGIN_GUIDE.md](../docs/PLUGIN_GUIDE.md) - 插件开发
- [DEBUG_GUIDE.md](../docs/DEBUG_GUIDE.md) - 调试指南
