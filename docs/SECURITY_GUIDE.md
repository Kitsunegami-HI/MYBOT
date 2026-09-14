# MyBot 安全最佳实践

## 一、API Key 安全

### 1.1 不要提交到 Git

```bash
# .gitignore 中添加
config/.env
*.key
*.secret

# 错误示例
llm_api_key: "sk-xxx"  # ❌ 不要这样写在 agents.yaml 中

# 正确示例
llm_api_key: ""  # ✅ 从环境变量读取
```

### 1.2 使用环境变量

```bash
# config/.env
MYBOT_LLM_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
MYBOT_EMBEDDING_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# main.py 会自动加载
```

### 1.3 定期更换 Key

建议每 3-6 个月更换一次 API Key。

### 1.4 限制 Key 权限

在提供商控制台：
- 限制 IP 白名单
- 设置调用频率限制
- 启用访问日志监控

## 二、配置文件安全

### 2.1 敏感信息保护

```yaml
# ❌ 危险：明文存储敏感信息
bilibili_live:
  cookie: "SESSDATA=xxx;buvid3=xxx"  # 危险！

# ✅ 推荐：手动输入或加密存储
bilibili_live:
  cookie: ""
```

### 2.2 配置文件权限

```bash
# Linux/Mac
chmod 600 config/agents.yaml
chmod 600 config/.env

# Windows (PowerShell)
icacls config\agents.yaml /grant:r "$env:USERNAME:R"
icacls config\.env /grant:r "$env:USERNAME:R"
```

### 2.3 备份加密

```bash
# 使用加密工具备份
gpg -c backup.zip  # 创建加密备份
gpg backup.zip.gpg  # 解密
```

## 三、内容安全

### 3.1 启用内容审核

```yaml
content_filter:
  enabled: true
  mode: "both"  # keyword + ai
  block_words: "色情,暴力,广告,诈骗"
```

### 3.2 防止注入攻击

```python
# ✅ 使用参数化查询
await event.adapter.send_message(target, user_input)

# ❌ 避免字符串拼接执行
eval(user_input)  # 危险！
exec(user_input)  # 危险！
```

### 3.3 输入验证

```python
import re

def validate_input(text):
    # 过滤特殊字符
    if re.search(r'[<>`$]', text):
        return False
    
    # 限制长度
    if len(text) > 1000:
        return False
    
    return True
```

## 四、网络安全

### 4.1 Web 控制台保护

```python
# 添加基本认证
from fastapi.security import HTTPBasic, HTTPBasicCredentials

security = HTTPBasic()

@app.get("/api/protected")
async def protected(credentials: HTTPBasicCredentials = Depends(security)):
    # 验证用户名密码
    pass
```

### 4.2 HTTPS 配置

```python
# 使用 HTTPS
ssl_keyfile = "ssl/key.pem"
ssl_certfile = "ssl/cert.pem"

uvicorn.run(
    app,
    host="0.0.0.0",
    port=8000,
    ssl_keyfile=ssl_keyfile,
    ssl_certfile=ssl_certfile
)
```

### 4.3 CORS 配置

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-domain.com"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### 4.4 速率限制

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@app.post("/api/chat")
@limiter.limit("10/minute")
async def chat(request: Request):
    # 处理请求
    pass
```

## 五、数据安全

### 5.1 数据加密存储

```python
from cryptography.fernet import Fernet

# 生成密钥
key = Fernet.generate_key()
cipher = Fernet(key)

# 加密
encrypted = cipher.encrypt(b"敏感数据")

# 解密
decrypted = cipher.decrypt(encrypted)
```

### 5.2 数据备份

```python
import shutil
import datetime

def backup_data():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    src = "data/"
    dst = f"backups/backup_{timestamp}/"
    shutil.copytree(src, dst)
```

### 5.3 数据清理

```python
import os
from datetime import datetime, timedelta

def cleanup_old_logs(days=30):
    cutoff = datetime.now() - timedelta(days=days)
    for log_file in os.listdir("data/logs"):
        path = os.path.join("data/logs", log_file)
        if os.path.getmtime(path) < cutoff.timestamp():
            os.remove(path)
```

## 六、插件安全

### 6.1 插件审核

```python
# 检查插件是否包含危险代码
DANGEROUS_PATTERNS = [
    r'eval\(',
    r'exec\(',
    r'os\.system\(',
    r'subprocess\.call\(',
    r'__import__\('
]

def check_plugin_safety(plugin_code):
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, plugin_code):
            return False
    return True
```

### 6.2 沙箱运行

```python
import RestrictedPython

def run_in_sandbox(code):
    """在受限环境中运行插件代码"""
    result = RestrictedPython.compile_restricted(code, '<inline>', 'exec')
    exec(result.code, {})
```

### 6.3 权限控制

```python
def check_permission(user_id, required_role="user"):
    """检查用户权限"""
    if required_role == "admin":
        return user_id in config.get("admin_users", [])
    return True
```

## 七、运行时安全

### 7.1 异常处理

```python
try:
    # 可能出错的代码
    result = await some_operation()
except Exception as e:
    logger.error(f"操作失败: {e}", exc_info=True)
    # 不要暴露详细错误给用户
    return {"error": "操作失败，请稍后重试"}
```

### 7.2 超时控制

```python
async def with_timeout(coro, timeout=30):
    """带超时的异步操作"""
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        logger.warning("操作超时")
        return None
```

### 7.3 资源限制

```python
import resource

# 限制内存使用 (Linux)
resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, -1))  # 1GB
```

## 八、审计与监控

### 8.1 操作日志

```python
def log_operation(user_id, operation, details):
    """记录操作日志"""
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "user_id": user_id,
        "operation": operation,
        "details": details
    }
    with open("data/audit.log", "a") as f:
        f.write(json.dumps(log_entry) + "\n")
```

### 8.2 异常监控

```python
import sentry_sdk

sentry_sdk.init(
    dsn="your-sentry-dsn",
    traces_sample_rate=1.0
)

# 异常会自动上报到 Sentry
```

### 8.3 性能监控

```python
import psutil

def get_system_stats():
    """获取系统资源使用情况"""
    return {
        "cpu_percent": psutil.cpu_percent(),
        "memory_percent": psutil.virtual_memory().percent,
        "disk_usage": psutil.disk_usage('/').percent
    }
```

## 九、安全检查清单

### 启动前检查
- [ ] API Key 已配置且有效
- [ ] 内容审核已启用
- [ ] 配置文件权限正确
- [ ] 敏感信息未提交到 Git
- [ ] 备份策略已配置

### 运行中检查
- [ ] 定期查看日志
- [ ] 监控资源使用
- [ ] 检查异常请求
- [ ] 更新依赖包
- [ ] 定期更换 API Key

### 安全更新
- [ ] 定期更新 Python 依赖
- [ ] 关注安全公告
- [ ] 及时修复漏洞
- [ ] 定期安全审计

## 十、应急响应

### 10.1 发现漏洞

1. 立即隔离受影响系统
2. 评估影响范围
3. 修复漏洞
4. 通知受影响用户
5. 记录事件

### 10.2 数据泄露

1. 立即停止服务
2. 更换所有 API Key
3. 重置用户密码
4. 通知相关方
5. 配合调查

### 10.3 恶意攻击

1. 记录攻击证据
2. 封禁攻击源 IP
3. 加强防护措施
4. 报告相关部门
5. 事后复盘

## 十一、推荐工具

### 安全扫描
- `bandit` - Python 代码安全扫描
- `safety` - 依赖包漏洞检查
- `trivy` - 容器镜像扫描

### 密钥管理
- `vault` - HashiCorp Vault
- `aws-secrets-manager` - AWS 密钥管理
- `azure-key-vault` - Azure 密钥保险库

### 监控告警
- `sentry` - 错误跟踪
- `datadog` - 性能监控
- `prometheus` - 指标监控

---

**重要提示**：安全是一个持续的过程，需要定期评估和改进。建议建立安全审查流程，定期进行安全审计。
