# MyBot - 最佳实践指南

## 一、配置最佳实践

### 1.1 安全配置

✅ **推荐做法**：
```bash
# 使用环境变量存储敏感信息
MYBOT_LLM_API_KEY=sk-xxxxxxxxxxxxx
```

```yaml
# 配置文件中留空
llm_api_key: ""
```

❌ **避免做法**：
```yaml
# 不要这样写
llm_api_key: "sk-xxxxxxxxxxxxx"
```

### 1.2 配置备份

```bash
# 定期备份配置
cp config/agents.yaml config/agents.yaml.backup.$(date +%Y%m%d)
```

### 1.3 配置验证

启动后访问 `http://127.0.0.1:8000/api/status` 验证配置是否生效。

## 二、插件开发最佳实践

### 2.1 代码结构

✅ **推荐**：
```python
"""
天气插件
提供天气查询功能
"""
__storage_name__ = "weather"
__default_config__ = {"enable": True}

import logging
logger = logging.getLogger(__name__)

async def handle_event(event, plugin):
    """事件处理器"""
    try:
        if not should_process(event):
            return
        await process_weather(event, plugin)
    except Exception as e:
        logger.error(f"处理天气查询失败: {e}", exc_info=True)
        await reply_error(event)

def should_process(event):
    """检查是否应该处理"""
    if not plugin.config.get("enable"):
        return False
    if "天气" not in event.message:
        return False
    return True

async def process_weather(event, plugin):
    """处理天气查询"""
    # 业务逻辑
    pass

async def reply_error(event):
    """错误回复"""
    await _reply(event, "查询失败，请稍后重试")

async def _reply(event, msg):
    """发送回复"""
    target = f"private_{event.user_id}"
    await event.adapter.send_message(target, msg)

__commands__ = {}
```

❌ **避免**：
```python
# 不要这样写
async def handle_event(event, plugin):
    if "天气" in event.message:
        # 长篇大论的代码
        # 没有错误处理
        # 没有日志
        pass
```

### 2.2 错误处理

✅ **推荐**：
```python
try:
    result = await api_call()
    if result is None:
        raise ValueError("API 返回空")
except (ConnectionError, TimeoutError) as e:
    logger.warning(f"网络错误: {e}")
    await reply(event, "网络超时，请重试")
except Exception as e:
    logger.error(f"未知错误: {e}", exc_info=True)
    await reply(event, "发生错误")
```

### 2.3 性能优化

✅ **推荐**：
```python
# 使用缓存
from functools import lru_cache

@lru_cache(maxsize=128)
def expensive_function(param):
    return result

# 限制频率
import asyncio
_last_call = {}

async def rate_limited_function(user_id):
    now = time.time()
    if now - _last_call.get(user_id, 0) < 5:  # 5秒限制
        return False
    _last_call[user_id] = now
    return True
```

### 2.4 日志记录

✅ **推荐**：
```python
import logging
logger = logging.getLogger(__name__)

logger.debug("调试信息")      # 详细调试
logger.info("一般信息")       # 正常操作
logger.warning("警告信息")    # 潜在问题
logger.error("错误信息")      # 错误但可恢复
logger.critical("严重错误")   # 严重问题
```

## 三、AI 对话最佳实践

### 3.1 提示词设计

✅ **推荐**：
```yaml
main_persona: |-
  你是可爱的猫娘小喵。
  
  性格特点：
  - 说话温柔可爱
  - 喜欢用"喵~"结尾
  - 乐于助人但会撒娇
  
  注意事项：
  - 不要讨论政治、色情等敏感话题
  - 保持积极正面的态度
  - 适当使用颜文字 (≧▽≦)
```

❌ **避免**：
```yaml
# 太模糊
main_persona: "你是一个助手"
```

### 3.2 上下文管理

✅ **推荐**：
```python
# 限制历史长度
self.max_history = 20

# 定期清理
if len(self.conversation_history) > 100:
    self.clear_history()
```

### 3.3 工具调用

✅ **推荐**：
```python
# 先判断是否需要工具
need_tool = any(kw in message for kw in ["查", "搜索", "计算"])

if need_tool:
    result = await call_tool(message)
    reply = f"根据查询结果：{result}"
else:
    reply = await ai_chat(message)
```

## 四、虚拟形象最佳实践

### 4.1 表情控制

✅ **推荐**：
```python
# 明确的表情映射
EMOTION_MAP = {
    "happy": "happy",
    "sad": "sad",
    "angry": "angry",
    "surprised": "surprised",
    "neutral": "neutral"
}

def set_expression(emo):
    expr = EMOTION_MAP.get(emo, "neutral")
    vmc.set_expression(expr, 1.0)
```

### 4.2 自然动画

✅ **推荐**：
```python
# 随机间隔眨眼
async def auto_blink():
    while True:
        await asyncio.sleep(2.5 + random.random() * 2.0)
        vmc.set_blink(1.0)
        await asyncio.sleep(0.1)
        vmc.set_blink(0.0)
```

### 4.3 口型同步

✅ **推荐**：
```python
# TTS 播放期间驱动口型
while pygame.mixer.get_busy():
    vmc.set_mouth_open(random.uniform(0.3, 0.8))
    await asyncio.sleep(0.1)
vmc.set_mouth_open(0.0)
```

## 五、直播最佳实践

### 5.1 弹幕过滤

✅ **推荐**：
```python
# 多层过滤
def should_answer(user_name, content):
    # 1. 过滤黑名单
    if user_id in blacklist:
        return False
    
    # 2. 关键词过滤
    ignore_words = ["666", "111", "刷屏"]
    if any(w in content for w in ignore_words):
        return False
    
    # 3. 长度检查
    if len(content.strip()) < 3:
        return False
    
    # 4. AI 判断
    return await ai_judge(content)
```

### 5.2 回复策略

✅ **推荐**：
```python
# 限流控制
_last_reply = 0
INTERVAL = 2.0  # 秒

async def reply_danmaku(content):
    global _last_reply
    now = time.time()
    if now - _last_reply < INTERVAL:
        return False
    _last_reply = now
    await send_reply(content)
    return True
```

## 六、性能最佳实践

### 6.1 内存管理

✅ **推荐**：
```python
# 定期清理
async def cleanup_routine():
    while True:
        await asyncio.sleep(3600)  # 每小时
        # 清理过期会话
        plugin.session.clear_expired()
        # 清理旧日志
        cleanup_old_logs(days=7)
```

### 6.2 并发控制

✅ **推荐**：
```python
# 使用信号量限制并发
semaphore = asyncio.Semaphore(10)

async def process_with_limit():
    async with semaphore:
        await process_item()
```

### 6.3 缓存策略

✅ **推荐**：
```python
# 使用 Redis 缓存
import redis
cache = redis.Redis()

def get_cached(key, func, expire=300):
    cached = cache.get(key)
    if cached:
        return cached.decode()
    result = func()
    cache.setex(key, expire, result)
    return result
```

## 七、安全性最佳实践

### 7.1 输入验证

✅ **推荐**：
```python
def validate_input(text):
    # 长度限制
    if len(text) > 1000:
        return False
    
    # 过滤特殊字符
    if re.search(r'[<>`$]', text):
        return False
    
    # 检查敏感词
    blocked = ["敏感词1", "敏感词2"]
    if any(w in text for w in blocked):
        return False
    
    return True
```

### 7.2 权限控制

✅ **推荐**：
```python
def require_admin(func):
    async def wrapper(event, *args, **kwargs):
        if not is_admin(event.user_id):
            await reply(event, "权限不足")
            return
        return await func(event, *args, **kwargs)
    return wrapper

@require_admin
async def admin_command(event):
    # 管理员命令
    pass
```

### 7.3 API 安全

✅ **推荐**：
```python
# 限制 API 调用频率
from slowapi import Limiter
limiter = Limiter(key_func=get_remote_address)

@app.post("/api/chat")
@limiter.limit("10/minute")
async def chat(request: Request):
    pass
```

## 八、监控和日志最佳实践

### 8.1 日志格式

✅ **推荐**：
```python
# 结构化日志
import json
logger.info(json.dumps({
    "timestamp": time.time(),
    "level": "INFO",
    "module": __name__,
    "message": "操作成功",
    "user_id": user_id,
    "duration": duration
}))
```

### 8.2 性能监控

✅ **推荐**：
```python
import time

def monitor_performance(func):
    async def wrapper(*args, **kwargs):
        start = time.time()
        result = await func(*args, **kwargs)
        duration = time.time() - start
        logger.info(f"{func.__name__} 耗时: {duration:.3f}s")
        return result
    return wrapper
```

### 8.3 健康检查

✅ **推荐**：
```python
@app.get("/health")
async def health_check():
    checks = {
        "database": await check_db(),
        "llm_api": await check_llm(),
        "vmc": await check_vmc()
    }
    status = "healthy" if all(checks.values()) else "unhealthy"
    return {"status": status, "checks": checks}
```

## 九、部署最佳实践

### 9.1 生产环境配置

✅ **推荐**：
```yaml
# 生产环境
debug: false
log_level: WARNING

# 性能优化
max_history: 20
cache_enabled: true

# 安全
content_filter:
  enabled: true
  mode: "both"
```

### 9.2 自动重启

✅ **推荐**：
```bash
# 使用 systemd (Linux)
sudo systemctl enable mybot
sudo systemctl start mybot

# 使用 pm2 (Node.js)
pm2 start main.py --name mybot
pm2 save
pm2 startup
```

### 9.3 备份策略

✅ **推荐**：
```bash
# 每日备份
0 2 * * * tar czf /backup/mybot_$(date +\%Y\%m\%d).tar.gz /path/to/mybot/data

# 每周清理
0 3 * * 0 find /backup -name "*.tar.gz" -mtime +30 -delete
```

## 十、测试最佳实践

### 10.1 单元测试

✅ **推荐**：
```python
# tests/test_plugin.py
import pytest

def test_plugin_initialization():
    plugin = Plugin("test", module, manager)
    assert plugin.name == "test"
    assert plugin.config == {"enable": True}

@pytest.mark.asyncio
async def test_handle_event():
    event = MockEvent()
    plugin = MockPlugin()
    await plugin.handle_event(event)
    # 验证结果
```

### 10.2 集成测试

✅ **推荐**：
```python
# 测试完整流程
async def test_full_flow():
    # 1. 启动服务
    # 2. 发送消息
    # 3. 验证响应
    # 4. 检查日志
    pass
```

### 10.3 性能测试

✅ **推荐**：
```python
# 使用 locust 进行压力测试
from locust import HttpUser, task

class MyBotUser(HttpUser):
    @task
    def chat(self):
        self.client.post("/api/chat", json={"message": "你好"})
```

---

**提示**：这些最佳实践会随着项目发展不断更新。建议定期查看最新版本的文档。
