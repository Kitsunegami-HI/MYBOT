# MyBot - 测试指南

## 目录

- [概述](#概述)
- [测试环境](#测试环境)
- [单元测试](#单元测试)
- [集成测试](#集成测试)
- [性能测试](#性能测试)
- [测试用例](#测试用例)

---

## 概述

本指南介绍如何为 MyBot 编写和运行测试，确保代码质量和功能正确性。

---

## 测试环境

### 安装测试依赖

```bash
pip install pytest pytest-asyncio pytest-cov
```

### 目录结构

```
mybot/
├── tests/                    # 测试目录
│   ├── __init__.py
│   ├── conftest.py          # pytest 配置
│   ├── test_bot.py          # Bot 测试
│   ├── test_adapter.py      # 适配器测试
│   ├── test_plugin.py       # 插件测试
│   ├── test_agent.py        # Agent 测试
│   ├── test_event.py        # 事件测试
│   └── test_ai_backend.py   # AI 后端测试
└── .pytest.ini              # pytest 配置文件
```

---

## 单元测试

### pytest 配置

**`.pytest.ini`**:
```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = 
    -v
    --strict-markers
    --tb=short
    --cov=core
    --cov=adapters
    --cov=plugins
    --cov-report=html
    --cov-report=term-missing
asyncio_mode = auto
```

### conftest.py

```python
import pytest
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

@pytest.fixture
def mock_event():
    """模拟事件对象"""
    from core.event import PrivateMessageEvent, EventType
    return PrivateMessageEvent(
        type=EventType.MESSAGE_PRIVATE,
        platform="test",
        user_id="test_user",
        user_name="Test",
        message="测试消息"
    )

@pytest.fixture
def mock_config():
    """模拟配置"""
    return {
        "llm_provider": "deepseek",
        "llm_api_key": "test_key",
        "main_persona": "你是测试AI"
    }
```

### 测试示例

#### 测试 Bot 类

**`tests/test_bot.py`**:
```python
import pytest
from core.bot import Bot
from core.adapter import Adapter

class MockAdapter(Adapter):
    async def start(self):
        pass
    
    async def send_message(self, target, message):
        pass
    
    async def stop(self):
        pass

class TestBot:
    def test_bot_initialization(self):
        bot = Bot()
        assert bot.adapters == []
        assert bot.running == False
    
    def test_add_adapter(self):
        bot = Bot()
        adapter = MockAdapter("test")
        bot.add_adapter(adapter)
        assert len(bot.adapters) == 1
        assert bot.adapters[0] == adapter
    
    @pytest.mark.asyncio
    async def test_run(self):
        bot = Bot()
        adapter = MockAdapter("test")
        bot.add_adapter(adapter)
        # 测试运行逻辑
```

#### 测试插件系统

**`tests/test_plugin.py`**:
```python
import pytest
from core.plugin_manager import PluginManager, Plugin

class TestPluginManager:
    def test_load_all(self):
        manager = PluginManager("plugins")
        manager.load_all()
        assert len(manager.plugins) > 0
    
    def test_get_plugin(self):
        manager = PluginManager("plugins")
        manager.load_all()
        plugin = manager.get_plugin("ping")
        assert plugin is not None
        assert plugin.name == "ping"

class TestPlugin:
    def test_plugin_initialization(self, mock_config):
        import types
        module = types.ModuleType("test_module")
        module.__commands__ = {}
        
        from core.plugin_manager import PluginManager
        manager = PluginManager("plugins")
        plugin = Plugin("test", module, manager)
        
        assert plugin.name == "test"
        assert plugin.has_event_handler == False
    
    def test_storage(self, tmp_path):
        import types
        module = types.ModuleType("test_module")
        module.__storage_name__ = "test"
        
        from core.plugin_manager import PluginManager, PluginStorage
        manager = PluginManager("plugins")
        plugin = Plugin("test", module, manager)
        
        # 测试存储
        plugin.storage.set("key", "value")
        assert plugin.storage.get("key") == "value"
```

#### 测试事件系统

**`tests/test_event.py`**:
```python
import pytest
from core.event import (
    BaseEvent, MessageEvent, PrivateMessageEvent,
    GroupMessageEvent, EventType
)

class TestEvent:
    def test_base_event(self):
        event = BaseEvent(
            type=EventType.MESSAGE_PRIVATE,
            platform="test"
        )
        assert event.type == EventType.MESSAGE_PRIVATE
        assert event.platform == "test"
        assert event.is_cancelled() == False
    
    def test_cancel_event(self):
        event = BaseEvent(
            type=EventType.MESSAGE_PRIVATE,
            platform="test"
        )
        event.cancel()
        assert event.is_cancelled() == True
    
    def test_message_event(self):
        event = MessageEvent(
            type=EventType.MESSAGE_PRIVATE,
            platform="test",
            user_id="123",
            message="你好"
        )
        assert event.user_id == "123"
        assert event.get_text() == "你好"
```

#### 测试 AI 后端

**`tests/test_ai_backend.py`**:
```python
import pytest
from unittest.mock import Mock, AsyncMock, patch
from core.ai_backend import AIBackend

class TestAIBackend:
    @pytest.mark.asyncio
    async def test_chat(self, mock_config):
        with patch('core.ai_backend.AsyncOpenAI') as mock_client:
            mock_response = Mock()
            mock_response.choices = [Mock(
                message=Mock(
                    content="你好",
                    model_dump=lambda: {"role": "assistant", "content": "你好"}
                )
            )]
            mock_response.usage = Mock(total_tokens=10)
            
            mock_client.return_value.chat.completions.create = AsyncMock(
                return_value=mock_response
            )
            
            ai = AIBackend(
                api_key=mock_config["llm_api_key"],
                base_url="https://api.deepseek.com/v1",
                model="deepseek-chat",
                system_prompt=mock_config["main_persona"]
            )
            
            result = await ai.chat("你好")
            assert result["content"] == "你好"
            assert result["tokens"] == 10
    
    def test_remember(self, tmp_path):
        memory_file = tmp_path / "memory.json"
        ai = AIBackend(
            api_key="test",
            base_url="https://api.deepseek.com/v1",
            model="deepseek-chat",
            memory_file=str(memory_file)
        )
        
        ai.remember("name", "小喵")
        assert ai.recall("name") == "小喵"
```

---

## 集成测试

### 完整流程测试

**`tests/test_integration.py`**:
```python
import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch

class TestIntegration:
    @pytest.mark.asyncio
    async def test_full_message_flow(self):
        """测试完整的消息处理流程"""
        from core.bot import Bot
        from core.adapter import Adapter
        from core.event import PrivateMessageEvent, EventType
        
        # 创建 Mock 适配器
        class MockAdapter(Adapter):
            def __init__(self):
                super().__init__("test")
                self.sent_messages = []
            
            async def start(self):
                pass
            
            async def send_message(self, target, message):
                self.sent_messages.append((target, message))
            
            async def stop(self):
                pass
        
        # 创建 Bot 和适配器
        bot = Bot()
        adapter = MockAdapter()
        bot.add_adapter(adapter)
        
        # 模拟收到消息
        event = PrivateMessageEvent(
            type=EventType.MESSAGE_PRIVATE,
            platform="test",
            user_id="test_user",
            message="你好"
        )
        
        # 处理事件（需要实现插件逻辑）
        await bot._handle_event(event)
        
        # 验证是否发送了回复
        assert len(adapter.sent_messages) > 0
```

### 插件集成测试

**`tests/test_plugin_integration.py`**:
```python
import pytest
from unittest.mock import Mock, AsyncMock, patch

class TestPluginIntegration:
    @pytest.mark.asyncio
    async def test_ping_plugin(self):
        """测试 ping 插件"""
        import importlib
        from core.plugin_manager import PluginManager
        
        # 加载 ping 插件
        manager = PluginManager("plugins")
        mod = importlib.import_module("plugins.ping")
        plugin = manager.Plugin("ping", mod, manager)
        
        # 模拟事件
        from core.event import PrivateMessageEvent, EventType
        event = PrivateMessageEvent(
            type=EventType.MESSAGE_PRIVATE,
            platform="test",
            user_id="test",
            message="/ping"
        )
        
        # Mock adapter
        event.adapter = Mock()
        event.adapter.send_message = AsyncMock()
        
        # 处理事件
        await plugin.handle_event(event)
        
        # 验证
        event.adapter.send_message.assert_called_once()
        call_args = event.adapter.send_message.call_args
        assert call_args[0][1] == "pong!"
```

---

## 性能测试

### 使用 pytest-benchmark

```bash
pip install pytest-benchmark
```

**`tests/test_performance.py`**:
```python
import pytest
import asyncio
from core.ai_backend import AIBackend

class TestPerformance:
    def test_event_creation(self, benchmark):
        """测试事件创建性能"""
        from core.event import PrivateMessageEvent, EventType
        
        def create_event():
            return PrivateMessageEvent(
                type=EventType.MESSAGE_PRIVATE,
                platform="test",
                user_id="test",
                message="test"
            )
        
        event = benchmark(create_event)
        assert event is not None
    
    @pytest.mark.asyncio
    async def test_plugin_load(self, benchmark):
        """测试插件加载性能"""
        from core.plugin_manager import PluginManager
        
        def load_plugins():
            manager = PluginManager("plugins")
            manager.load_all()
            return manager
        
        manager = benchmark(load_plugins)
        assert manager is not None
```

### 使用 locust 进行压力测试

**`locustfile.py`**:
```python
from locust import HttpUser, task, between

class MyBotUser(HttpUser):
    wait_time = between(1, 3)
    
    @task
    def chat(self):
        self.client.post("/api/chat", json={
            "message": "你好"
        })
    
    @task(3)
    def get_status(self):
        self.client.get("/api/status")
    
    @task(2)
    def get_config(self):
        self.client.get("/api/config")
```

运行压力测试：
```bash
locust -f locustfile.py
```

访问 `http://localhost:8089` 进行测试。

---

## 测试用例

### 核心功能测试

#### Bot 功能

```python
# tests/test_bot.py
class TestBotCore:
    """Bot 核心功能测试"""
    
    def test_initialization(self):
        """测试初始化"""
        from core.bot import Bot
        bot = Bot()
        assert bot.adapters == []
        assert bot.plugin_manager is not None
    
    def test_adapter_registration(self):
        """测试适配器注册"""
        from core.bot import Bot
        from core.adapter import Adapter
        
        class TestAdapter(Adapter):
            async def start(self): pass
            async def send_message(self, t, m): pass
            async def stop(self): pass
        
        bot = Bot()
        adapter = TestAdapter("test")
        bot.add_adapter(adapter)
        assert len(bot.adapters) == 1
    
    @pytest.mark.asyncio
    async def test_event_dispatch(self):
        """测试事件分发"""
        from core.bot import Bot
        from core.event import PrivateMessageEvent, EventType
        
        bot = Bot()
        event = PrivateMessageEvent(
            type=EventType.MESSAGE_PRIVATE,
            platform="test",
            user_id="test",
            message="test"
        )
        
        # 处理事件
        await bot._handle_event(event)
        # 验证插件被调用
```

#### 适配器功能

```python
# tests/test_adapter.py
class TestAdapter:
    """适配器测试"""
    
    def test_base_adapter(self):
        """测试基础适配器"""
        from core.adapter import Adapter
        
        class TestAdapter(Adapter):
            async def start(self): pass
            async def send_message(self, t, m): pass
            async def stop(self): pass
        
        adapter = TestAdapter("test")
        assert adapter.platform_name == "test"
    
    def test_event_callback(self):
        """测试事件回调"""
        from core.adapter import Adapter
        from core.event import BaseEvent, EventType
        
        called = []
        async def callback(event):
            called.append(event)
        
        class TestAdapter(Adapter):
            async def start(self): pass
            async def send_message(self, t, m): pass
            async def stop(self): pass
        
        adapter = TestAdapter("test")
        adapter.register_event_handler(callback)
        
        import asyncio
        event = BaseEvent(EventType.MESSAGE_PRIVATE, "test")
        asyncio.run(adapter._emit_event(event))
        
        assert len(called) == 1
```

#### 插件功能

```python
# tests/test_plugin.py
class TestPluginFeatures:
    """插件功能测试"""
    
    def test_command_handler(self):
        """测试命令处理器"""
        import types
        from core.plugin_manager import Plugin, PluginManager
        
        # 创建插件模块
        module = types.ModuleType("test")
        async def handler(event, args):
            return f"收到: {args}"
        module.__commands__ = {"/test": handler}
        
        manager = PluginManager("plugins")
        plugin = Plugin("test", module, manager)
        
        assert "/test" in plugin.commands
    
    def test_session_management(self):
        """测试会话管理"""
        from core.plugin_manager import PluginSession
        
        session = PluginSession(timeout=1)
        session.set("user1", "key", "value")
        assert session.get("user1", "key") == "value"
        
        # 测试过期
        import asyncio
        asyncio.run(asyncio.sleep(1.1))
        assert session.get("user1", "key") is None
```

---

## 测试运行

### 运行所有测试

```bash
# 运行所有测试
pytest

# 详细输出
pytest -v

# 运行特定文件
pytest tests/test_bot.py

# 运行特定类
pytest tests/test_bot.py::TestBot

# 运行特定方法
pytest tests/test_bot.py::TestBot::test_initialization

# 生成覆盖率报告
pytest --cov=core --cov=adapters --cov=plugins --cov-report=html

# 查看覆盖率
open htmlcov/index.html
```

### CI/CD 集成

**`.github/workflows/test.yml`**:
```yaml
name: Run Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.9'
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-asyncio pytest-cov
    
    - name: Run tests
      run: |
        pytest --cov=core --cov=adapters --cov-report=xml
    
    - name: Upload coverage
      uses: codecov/codecov-action@v2
      with:
        file: ./coverage.xml
```

---

## 测试最佳实践

### 1. 测试覆盖

- ✅ 每个公共函数都要有测试
- ✅ 边界条件测试
- ✅ 异常情况测试
- ✅ 集成测试覆盖主要流程

### 2. 测试命名

```python
# 好的命名
def test_user_login_success():
def test_user_login_invalid_password():
def test_user_login_account_locked():

# 避免的命名
def test1():
def test_login():
```

### 3. 测试独立性

```python
# 每个测试应该是独立的
def test_feature_a():
    # 不依赖其他测试的状态
    pass

def test_feature_b():
    # 不依赖 test_feature_a 的结果
    pass
```

### 4. 使用 Mock

```python
from unittest.mock import Mock, patch

@patch('module.external_api')
def test_with_mock(mock_api):
    mock_api.return_value = {"data": "test"}
    # 测试逻辑
```

### 5. 清理资源

```python
@pytest.fixture
def temp_file():
    path = "temp_test.txt"
    yield path
    # 清理
    if os.path.exists(path):
        os.remove(path)
```

---

## 常见问题

### Q: 测试异步代码

**A**: 
```python
@pytest.mark.asyncio
async def test_async_function():
    result = await async_function()
    assert result == expected
```

### Q: Mock API 调用

**A**:
```python
from unittest.mock import AsyncMock, patch

@patch('core.ai_backend.AsyncOpenAI')
async def test_ai_chat(mock_client):
    mock_client.return_value.chat.completions.create = AsyncMock(
        return_value=mock_response
    )
    # 测试逻辑
```

### Q: 测试数据库操作

**A**:
```python
@pytest.fixture
def test_db(tmp_path):
    # 使用临时数据库
    db_path = tmp_path / "test.db"
    yield db_path
    # 自动清理
```

---

**提示**：持续完善测试是保证代码质量的关键。建议每次提交代码前都运行测试。
