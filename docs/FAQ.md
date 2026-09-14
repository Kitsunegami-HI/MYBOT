# MyBot - FAQ 常见问题解答

## 一、安装与配置

### Q1: 如何安装 MyBot？

**A**: 
```bash
# 1. 克隆或下载项目
# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置 LLM API Key
# 编辑 config/.env 文件

# 4. 启动
python main.py
```

### Q2: 需要什么运行环境？

**A**: 
- Python 3.9 或更高版本
- 支持的操作系统：Windows、Linux、macOS
- 网络连接（用于 LLM API 调用）
- 至少 2GB 可用内存

### Q3: 如何配置 API Key？

**A**: 
有两种方式：

**方式1：环境变量（推荐）**
```bash
# config/.env
MYBOT_LLM_API_KEY=sk-xxxxxxxxxxxxxxxx
```

**方式2：配置文件**
```yaml
# config/agents.yaml
llm_api_key: "sk-xxxxxxxxxxxxxxxx"
```

### Q4: 支持哪些 LLM 服务？

**A**: 目前支持：
- DeepSeek（推荐）
- OpenAI (GPT-3.5/4)
- 通义千问 (Qwen)
- 自定义 API（兼容 OpenAI 协议）

## 二、功能使用

### Q5: 如何添加新的平台适配器？

**A**: 
1. 创建新的适配器类，继承 `core.adapter.Adapter`
2. 实现 `start()`, `send_message()`, `stop()` 方法
3. 在 `main.py` 的 `load_adapters()` 中注册
4. 在配置文件中添加相关配置

参考现有适配器：
- `adapters/onebot_adapter.py`
- `adapters/bilibili_live_adapter.py`

### Q6: 如何开发插件？

**A**: 
1. 在 `plugins/` 目录创建 `.py` 文件
2. 实现 `handle_event(event, plugin)` 函数
3. 或定义 `__commands__` 处理命令
4. 重启或在 Web 控制台重载插件

详细指南见 [PLUGIN_GUIDE.md](./PLUGIN_GUIDE.md)

### Q7: 虚拟形象不工作怎么办？

**A**: 检查以下几点：

1. **Warudo/VSeeFace 是否启动**
   - 启动虚拟摄像头软件
   - 确认选择了正确的模型

2. **VMC 配置是否正确**
   ```yaml
   vmc:
     enabled: true
     ip: "127.0.0.1"
     port: 39539
   ```

3. **测试连接**
   - 访问 `http://127.0.0.1:8000/api/vmc/test`
   - 查看返回结果

4. **查看日志**
   - 检查 `data/logs/bot.log`
   - 查看是否有错误信息

### Q8: 如何启用 TTS 语音？

**A**: 
1. 在配置文件中启用：
   ```yaml
   tts:
     enabled: true
     provider: "fish"  # fish, edge, openai, vits
     fish_api_key: "你的 API Key"
   ```

2. 重启服务

3. 测试：访问 `http://127.0.0.1:8000/tts`

### Q9: Minecraft 桥接器如何配置？

**A**: 
1. 启用 Minecraft 适配器：
   ```yaml
   minecraft:
     enabled: true
     host: "127.0.0.1"
     port: 25565
     username: "MyBot_AI"
   ```

2. 启动桥接器（Node.js）：
   ```bash
   cd mc_bridge
   npm install
   node index.js
   ```

3. 启动 Minecraft 服务器

4. 启动 MyBot

## 三、问题排查

### Q10: 启动失败，提示 "ModuleNotFoundError"

**A**: 
```bash
# 重新安装依赖
pip install -r requirements.txt --force-reinstall

# 或单独安装缺失的包
pip install 包名
```

### Q11: 连接 OneBot (NapCat) 失败

**A**: 
1. 检查 NapCat 是否运行
2. 验证端口配置（默认 6700）
3. 检查防火墙设置
4. 查看 NapCat 日志

### Q12: AI 不回复消息

**A**: 
1. 检查 API Key 是否正确
2. 验证网络连接
3. 查看日志中的错误信息
4. 检查插件是否加载成功

### Q13: 插件加载失败

**A**: 
1. 检查 Python 语法错误
2. 查看 `bot.log` 中的错误信息
3. 确保插件文件名是 `.py`
4. 检查插件依赖是否安装

### Q14: Web 控制台无法访问

**A**: 
1. 检查服务是否启动（端口 8000）
2. 查看是否有端口冲突
3. 检查防火墙设置
4. 尝试访问 `http://localhost:8000`

### Q15: 虚拟形象表情不变化

**A**: 
1. 确认 Warudo 的 VMC 接收已启用
2. 检查 VMC 端口配置
3. 查看 `bot.log` 是否有表情发送日志
4. 测试：访问 `/api/vmc/test`

## 四、性能优化

### Q16: 如何优化响应速度？

**A**: 
1. 使用流式响应（默认已启用）
2. 减少对话历史长度（修改 `max_history`）
3. 使用更快的模型（如 gpt-3.5 而非 gpt-4）
4. 启用缓存机制

### Q17: 内存占用过高怎么办？

**A**: 
1. 定期清理对话历史
2. 减少知识库大小
3. 限制并发请求数
4. 重启服务释放内存

### Q18: CPU 占用高怎么办？

**A**: 
1. 检查是否有死循环
2. 优化插件代码
3. 减少主动行为频率（Minecraft）
4. 使用性能分析工具定位

## 五、高级配置

### Q19: 如何自定义人设？

**A**: 
在 `agents.yaml` 中修改：
```yaml
main_persona: |-
  你是XXX，性格是XXX，喜欢XXX。
  说话方式是XXX。

sub_persona: |-
  你是管家，负责工具调用。
```

### Q20: 如何添加自定义工具？

**A**: 
1. 在 `core/tools.py` 中添加函数：
   ```python
   def my_tool(param1, param2):
       """工具描述"""
       # 实现逻辑
       return result
   ```

2. 在 `TOOLS_META` 中注册：
   ```python
   {
       "type": "function",
       "function": {
           "name": "my_tool",
           "parameters": {...}
       }
   }
   ```

3. 在 `TOOL_MAP` 中映射：
   ```python
   "my_tool": my_tool
   ```

### Q21: 如何实现定时任务？

**A**: 
在插件中定义：
```python
import asyncio

async def schedule(plugin):
    """每分钟执行一次"""
    while True:
        # 你的任务逻辑
        print("执行定时任务")
        await asyncio.sleep(60)
```

插件会自动检测并启动定时任务。

### Q22: 如何保存和读取数据？

**A**: 
使用插件提供的存储功能：
```python
# 持久化存储
plugin.storage.set("key", "value")
value = plugin.storage.get("key", "default")

# 临时会话
plugin.session.set(user_id, "key", "value")
value = plugin.session.get(user_id, "key")
```

### Q23: 如何实现多轮对话？

**A**: 
方法1：使用会话
```python
# 第一轮：保存状态
plugin.session.set(user_id, "state", "waiting_name")

# 第二轮：检查状态
state = plugin.session.get(user_id, "state")
if state == "waiting_name":
    # 处理逻辑
    pass
```

方法2：使用存储
```python
# 保存对话上下文
plugin.storage.set(f"dialog_{user_id}", context)
```

## 六、安全相关

### Q24: 如何保护 API Key？

**A**: 
1. 使用环境变量存储
2. 将 `.env` 添加到 `.gitignore`
3. 不要将配置文件提交到 Git
4. 定期更换 API Key

### Q25: 如何防止滥用？

**A**: 
1. 启用内容审核：
   ```yaml
   content_filter:
     enabled: true
     block_words: "敏感词1,敏感词2"
   ```

2. 设置黑名单：
   ```yaml
   permissions:
     blacklist_users: ["user1", "user2"]
   ```

3. 限制速率（需要自定义实现）

### Q26: 如何备份数据？

**A**: 
1. 使用 Web 控制台的备份功能
2. 手动备份 `data/` 目录
3. 定期导出配置文件

## 七、部署相关

### Q27: 如何在服务器上部署？

**A**: 
```bash
# 1. 安装 Python 3.9+
# 2. 上传项目文件
# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
nano config/.env

# 5. 使用进程管理器启动
# 方案1：screen
screen -S mybot
python main.py

# 方案2：systemd (Linux)
# 创建 systemd 服务文件

# 方案3：pm2 (Node.js)
pm2 start main.py --name mybot
```

### Q28: 如何实现开机自启动？

**A**: 
**Windows**:
1. 创建批处理文件 `start_mybot.bat`:
   ```batch
   @echo off
   cd /d "C:\path\to\mybot"
   python main.py
   ```
2. 放到 `启动` 文件夹或使用任务计划程序

**Linux**:
1. 创建 systemd 服务文件 `/etc/systemd/system/mybot.service`:
   ```ini
   [Unit]
   Description=MyBot Service
   After=network.target

   [Service]
   Type=simple
   User=your_user
   WorkingDirectory=/path/to/mybot
   ExecStart=/usr/bin/python3 /path/to/mybot/main.py
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```
2. 启用服务：
   ```bash
   sudo systemctl enable mybot
   sudo systemctl start mybot
   ```

### Q29: 如何使用 Docker 部署？

**A**: （待完善）
创建 `Dockerfile`:
```dockerfile
FROM python:3.9-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["python", "main.py"]
```

构建和运行：
```bash
docker build -t mybot .
docker run -p 8000:8000 mybot
```

## 八、其他问题

### Q30: 项目是开源的吗？

**A**: 是的，采用 MIT 许可证，可以自由使用和修改。

### Q31: 如何更新到最新版本？

**A**: 
```bash
# 1. 备份配置
cp config/agents.yaml config/agents.yaml.backup

# 2. 拉取更新
git pull

# 3. 更新依赖
pip install -r requirements.txt --upgrade

# 4. 重启服务
```

### Q32: 如何卸载？

**A**: 
```bash
# 1. 停止服务
# 2. 删除项目目录
# 3. 卸载依赖（可选）
pip uninstall -r requirements.txt
```

### Q33: 遇到问题如何求助？

**A**: 
1. 查看本文档和相关指南
2. 搜索 GitHub Issues
3. 创建新的 Issue（提供详细信息）
4. 加入讨论群（如有）

### Q34: 如何贡献代码？

**A**: 
请阅读 [CONTRIBUTING.md](./CONTRIBUTING.md)

---

**提示**：如果您的问题不在这里，请在 GitHub Issues 中提问，我们会尽快回复。
