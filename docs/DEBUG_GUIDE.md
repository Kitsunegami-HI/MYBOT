# MyBot 错误处理与调试指南

## 一、查看日志

### 1.1 日志文件位置
```
data/logs/bot.log
```

### 1.2 日志级别
- **DEBUG**: 详细调试信息
- **INFO**: 一般信息
- **WARNING**: 警告信息
- **ERROR**: 错误信息
- **CRITICAL**: 严重错误

### 1.3 启用调试模式
在 `config/agents.yaml` 中设置：
```yaml
debug: true
```

或在 `config/.env` 中：
```bash
MYBOT_DEBUG=true
```

## 二、常见错误及解决

### 2.1 适配器连接失败

#### OneBot (NapCat) 无法连接
```python
# 错误信息
[OneBot] 连接失败：NapCat 未运行，30秒后重试...
```

**解决方案**：
1. 检查 NapCat 是否启动
2. 验证 `onebot_ws_url` 配置（默认 `ws://127.0.0.1:6700`）
3. 检查防火墙设置
4. 查看 NapCat 日志

#### B站直播适配器连接失败
```python
[B站直播] 连接异常: ...
```

**解决方案**：
1. 验证 `room_id`、`cookie`、`uid` 配置
2. 检查 B站 Cookie 是否过期
3. 确认直播间已开启
4. 检查网络连接

### 2.2 LLM API 调用失败

#### API Key 错误
```python
APIError: Authentication error
```

**解决方案**：
1. 检查 `llm_api_key` 配置
2. 验证 API Key 有效性
3. 检查网络连接
4. 确认提供商服务可用

#### 模型不存在
```python
APIError: Invalid model name
```

**解决方案**：
1. 检查 `llm_main_model` 配置
2. 查阅提供商文档确认模型名称
3. 使用正确的模型名称

### 2.3 插件加载失败

#### 语法错误
```python
[插件] 加载失败 xxx: SyntaxError: invalid syntax
```

**解决方案**：
1. 检查插件代码语法
2. 使用 Python IDE 的语法检查
3. 运行 `python -m py_compile plugins/xxx.py`

#### 模块导入错误
```python
[插件] 加载失败 xxx: ModuleNotFoundError: No module named 'xxx'
```

**解决方案**：
1. 安装缺失的依赖：`pip install xxx`
2. 检查依赖版本
3. 查看 `requirements.txt`

### 2.4 虚拟形象问题

#### VMC 连接失败
```python
[VMC] 连接失败: ...
```

**解决方案**：
1. 确认 Warudo/VSeeFace 已启动
2. 验证 `vmc.ip` 和 `vmc.port` 配置
3. 检查 VMC 服务端口占用
4. 使用 `/api/vmc/test` 测试连接

#### VRM 模型加载失败
```python
[VRM] 模型加载失败: ...
```

**解决方案**：
1. 检查模型文件路径
2. 验证模型文件完整性
3. 检查浏览器控制台错误
4. 确认 Three.js 和 three-vrm 版本兼容

### 2.5 Minecraft 桥接问题

#### WebSocket 连接失败
```python
[Minecraft] 连接断开: ...
```

**解决方案**：
1. 检查桥接器是否启动
2. 验证 WebSocket URL
3. 检查防火墙设置
4. 查看桥接器日志

#### 服务器连接失败
```python
MC连接错误: Connection refused
```

**解决方案**：
1. 检查 Minecraft 服务器是否启动
2. 验证 `mc_host` 和 `mc_port` 配置
3. 检查服务器白名单设置
4. 确认网络连接

### 2.6 数据库/存储问题

#### 存储文件损坏
```python
JSONDecodeError: Expecting value: line 1 column 1 (char 0)
```

**解决方案**：
1. 删除损坏的存储文件
2. 插件会自动重建默认配置
3. 备份重要数据

#### 权限不足
```python
PermissionError: [Errno 13] Permission denied
```

**解决方案**：
1. 检查文件/目录权限
2. 以管理员权限运行
3. 检查磁盘空间

## 三、调试技巧

### 3.1 添加日志

```python
import logging
logger = logging.getLogger(__name__)

def my_function():
    logger.debug("调试信息")
    logger.info("一般信息")
    try:
        # 代码逻辑
        pass
    except Exception as e:
        logger.error(f"错误信息: {e}", exc_info=True)
```

### 3.2 使用断点调试

```python
import pdb

def my_function():
    # 代码
    pdb.set_trace()  # 这里会暂停，可以交互式调试
    # 继续代码
```

### 3.3 打印变量

```python
from pprint import pprint

def my_function(data):
    print("=== 调试信息 ===")
    pprint(data)
    print("===============")
```

### 3.4 性能分析

```python
import cProfile
import pstats

def profile_function():
    profiler = cProfile.Profile()
    profiler.enable()
    
    # 你的代码
    result = my_function()
    
    profiler.disable()
    stats = pstats.Stats(profiler)
    stats.sort_stats('cumulative')
    stats.print_stats(10)
```

## 四、故障排查流程

### 4.1 系统性排查

1. **检查日志**
   ```
   tail -f data/logs/bot.log
   ```

2. **验证配置**
   ```python
   python -c "import yaml; print(yaml.safe_load(open('config/agents.yaml')))"
   ```

3. **测试网络**
   ```bash
   ping api.deepseek.com
   curl -I https://api.deepseek.com/v1
   ```

4. **检查依赖**
   ```bash
   pip check
   ```

5. **验证端口**
   ```bash
   netstat -an | grep :8000
   ```

### 4.2 启动问题排查

```bash
# 1. 清理缓存
rm -rf core/__pycache__ adapters/__pycache__ plugins/__pycache__

# 2. 重新安装依赖
pip install -r requirements.txt --force-reinstall

# 3. 检查 Python 版本
python --version  # 需要 3.9+

# 4. 启动调试模式
python main.py 2>&1 | tee debug.log
```

### 4.3 Web 控制台排查

1. **打开浏览器开发者工具**
   - F12 打开 Console
   - 查看 Network 请求
   - 检查是否有 404/500 错误

2. **检查 API 响应**
   ```bash
   curl http://127.0.0.1:8000/api/status
   ```

3. **查看 WebSocket 连接**
   - Network → WS 标签
   - 检查连接状态

## 五、性能优化

### 5.1 内存优化

```python
# 定期清理历史
if len(agent.main_ai.conversation_history) > 100:
    agent.main_ai.clear_history()

# 限制存储大小
if plugin.storage.get_size() > 10 * 1024 * 1024:  # 10MB
    plugin.storage.cleanup()
```

### 5.2 并发优化

```python
# 使用 asyncio.gather 并行处理
tasks = [process_item(item) for item in items]
results = await asyncio.gather(*tasks, return_exceptions=True)

# 限制并发数
semaphore = asyncio.Semaphore(10)
async def limited_task():
    async with semaphore:
        await process_item()
```

### 5.3 缓存优化

```python
from functools import lru_cache

@lru_cache(maxsize=128)
def expensive_function(param):
    # 耗时计算
    return result
```

## 六、常见场景解决方案

### 场景1: CPU 占用过高
1. 检查是否有死循环
2. 限制并发任务数
3. 优化算法复杂度
4. 使用性能分析工具定位

### 场景2: 内存泄漏
1. 检查是否有对象未释放
2. 使用 `tracemalloc` 追踪内存
3. 定期清理缓存
4. 检查循环引用

### 场景3: 响应慢
1. 优化 LLM 调用（减少上下文）
2. 使用流式响应
3. 添加加载提示
4. 优化网络请求

### 场景4: 频繁崩溃
1. 检查是否有未捕获异常
2. 添加全局异常处理
3. 定期保存状态
4. 使用守护进程自动重启

## 七、紧急恢复

### 7.1 配置文件损坏

```bash
# 备份当前配置
cp config/agents.yaml config/agents.yaml.bak

# 重新生成配置
cp config/agents.yaml.example config/agents.yaml
```

### 7.2 数据库损坏

```bash
# 备份数据
cp -r data data_backup

# 清理损坏文件
find data -name "*.json" -size 0 -delete
```

### 7.3 重启系统

```bash
# 停止服务
# Windows
taskkill /F /IM python.exe

# Linux/Mac
pkill -f main.py

# 重新启动
python main.py
```

## 八、获取帮助

1. **查看文档**：阅读 `README.md` 和 `docs/` 目录
2. **搜索 Issues**：查看是否有类似问题
3. **提交 Issue**：提供详细错误信息和日志
4. **社区支持**：加入讨论群或论坛

## 九、调试检查清单

- [ ] 日志级别设置为 DEBUG
- [ ] 网络连接正常
- [ ] API Key 有效
- [ ] 端口未被占用
- [ ] 依赖已安装
- [ ] 配置文件格式正确
- [ ] 文件权限正确
- [ ] 磁盘空间充足
- [ ] 内存充足
