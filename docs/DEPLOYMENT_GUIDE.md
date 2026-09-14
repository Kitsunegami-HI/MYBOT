# MyBot - 部署指南

## 目录

- [环境要求](#环境要求)
- [安装步骤](#安装步骤)
- [配置说明](#配置说明)
- [启动方式](#启动方式)
- [生产部署](#生产部署)
- [监控和维护](#监控和维护)
- [备份和恢复](#备份和恢复)
- [故障排查](#故障排查)

---

## 环境要求

### 系统要求

- **操作系统**: Windows 10/11, Linux (Ubuntu/CentOS), macOS
- **Python 版本**: 3.9 或更高
- **内存**: 至少 2GB
- **磁盘空间**: 至少 500MB

### 依赖服务

- **LLM API**: DeepSeek/OpenAI/Qwen 等
- **可选服务**:
  - NapCat (QQ机器人)
  - Warudo/VSeeFace (虚拟形象)
  - Minecraft 服务器
  - Redis (缓存)
  - MongoDB (数据存储)

---

## 安装步骤

### 1. 获取代码

```bash
# 方式1: Git 克隆
git clone https://github.com/xxx/mybot.git
cd mybot

# 方式2: 下载 ZIP
# 解压到目标目录
```

### 2. 安装 Python

#### Windows
1. 访问 https://www.python.org/downloads/
2. 下载 Python 3.9+
3. 安装时勾选 "Add Python to PATH"

#### Linux (Ubuntu)
```bash
sudo apt update
sudo apt install python3.9 python3.9-venv python3-pip
```

#### macOS
```bash
brew install python@3.9
```

### 3. 创建虚拟环境（推荐）

```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate
```

### 4. 安装依赖

```bash
pip install -r requirements.txt
```

### 5. 配置文件

```bash
# 复制配置模板
cp config/agents.yaml.example config/agents.yaml

# 创建环境变量文件
cp config/.env.example config/.env

# 编辑配置文件
# Windows: notepad config/agents.yaml
# Linux/Mac: nano config/agents.yaml
```

---

## 配置说明

### 必填配置

**`config/agents.yaml`**:
```yaml
# LLM 配置（必须）
llm_provider: "deepseek"
llm_api_key: ""  # 从环境变量读取，或直接填写

# 适配器配置（至少选一个）
adapters:
  onebot_ws_url: "ws://127.0.0.1:6700"  # NapCat
```

**`config/.env`**:
```bash
MYBOT_LLM_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### 可选配置

#### 虚拟形象
```yaml
vmc:
  enabled: true
  ip: "127.0.0.1"
  port: 39539

vrm:
  enabled: true
  model_path: "static/vrm/Chocolat.vrm"
```

#### 语音功能
```yaml
tts:
  enabled: true
  provider: "fish"
  fish_api_key: "xxx"
```

#### Minecraft
```yaml
minecraft:
  enabled: true
  host: "127.0.0.1"
  port: 25565
```

---

## 启动方式

### 1. 直接启动（开发环境）

```bash
python main.py
```

### 2. 后台运行（Linux）

```bash
# 使用 nohup
nohup python main.py > output.log 2>&1 &

# 查看进程
ps aux | grep main.py

# 停止进程
pkill -f main.py
```

### 3. 使用 Screen

```bash
# 安装 screen
sudo apt install screen  # Ubuntu/Debian

# 启动 screen 会话
screen -S mybot

# 启动服务
python main.py

# 退出 screen (不关闭程序)
Ctrl + A, 然后按 D

# 恢复 screen
screen -r mybot

# 关闭 screen
exit
```

### 4. 使用 systemd（Linux 推荐）

创建服务文件 `/etc/systemd/system/mybot.service`:

```ini
[Unit]
Description=MyBot Service
After=network.target

[Service]
Type=simple
User=mybot
WorkingDirectory=/path/to/mybot
ExecStart=/path/to/mybot/venv/bin/python main.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal
SyslogIdentifier=mybot

[Install]
WantedBy=multi-user.target
```

启用和启动服务：

```bash
# 重载 systemd
sudo systemctl daemon-reload

# 启用开机自启
sudo systemctl enable mybot

# 启动服务
sudo systemctl start mybot

# 查看状态
sudo systemctl status mybot

# 查看日志
sudo journalctl -u mybot -f

# 停止服务
sudo systemctl stop mybot

# 重启服务
sudo systemctl restart mybot
```

### 5. 使用 pm2（跨平台）

```bash
# 安装 pm2
npm install -g pm2

# 启动
pm2 start main.py --name mybot

# 设置开机自启
pm2 startup
pm2 save

# 常用命令
pm2 status        # 状态
pm2 logs mybot    # 日志
pm2 restart mybot # 重启
pm2 stop mybot    # 停止
pm2 delete mybot  # 删除
```

### 6. 使用 Docker

详见 [DOCKER_GUIDE.md](./DOCKER_GUIDE.md)

---

## 生产部署

### 1. 安全配置

```yaml
# 生产环境配置
debug: false
log_level: WARNING

# 安全设置
content_filter:
  enabled: true
  mode: "both"

permissions:
  admin_users: ["admin_id"]
  blacklist_users: []
```

### 2. 性能优化

```yaml
# 性能优化
max_history: 20
cache_enabled: true

# 数据库
use_database: true
database_url: "mongodb://localhost:27017/mybot"
```

### 3. HTTPS 配置

使用 Nginx 反向代理：

**`/etc/nginx/sites-available/mybot`**:
```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    # 强制 HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;
    
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # WebSocket 支持
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

启用站点：
```bash
sudo ln -s /etc/nginx/sites-available/mybot /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 4. 使用 Let's Encrypt

```bash
# 安装 certbot
sudo apt install certbot python3-certbot-nginx

# 获取证书
sudo certbot --nginx -d your-domain.com

# 自动续期
sudo certbot renew --dry-run
```

---

## 监控和维护

### 1. 日志监控

```bash
# 实时查看日志
tail -f data/logs/bot.log

# 查看错误
grep "ERROR" data/logs/bot.log

# 日志轮转（Linux）
sudo nano /etc/logrotate.d/mybot
```

**`/etc/logrotate.d/mybot`**:
```bash
/path/to/mybot/data/logs/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 0644 mybot mybot
}
```

### 2. 性能监控

```bash
# 使用 htop
sudo apt install htop
htop

# 查看资源使用
ps aux | grep mybot
```

### 3. 健康检查

```bash
# 检查服务状态
curl http://localhost:8000/api/status

# 检查端口
netstat -tlnp | grep 8000

# 检查进程
ps aux | grep python
```

### 4. 自动重启

在 systemd 服务文件中添加：
```ini
[Service]
Restart=always
RestartSec=10
```

---

## 备份和恢复

### 1. 备份配置

```bash
# 备份配置文件
tar czf backup/config_$(date +%Y%m%d).tar.gz config/

# 备份数据
tar czf backup/data_$(date +%Y%m%d).tar.gz data/

# 备份全部
tar czf backup/full_$(date +%Y%m%d_%H%M%S).tar.gz config/ data/ plugins/
```

### 2. 定时备份（Cron）

```bash
# 编辑 crontab
crontab -e

# 每天凌晨2点备份
0 2 * * * cd /path/to/mybot && tar czf /backup/mybot_$(date +\%Y\%m\%d).tar.gz config/ data/ plugins/

# 每周清理旧备份
0 3 * * 0 find /backup -name "mybot_*.tar.gz" -mtime +30 -delete
```

### 3. 恢复数据

```bash
# 停止服务
sudo systemctl stop mybot

# 恢复备份
tar xzf backup/full_xxx.tar.gz -C /path/to/mybot/

# 启动服务
sudo systemctl start mybot
```

---

## 故障排查

### 1. 服务无法启动

```bash
# 检查 Python 版本
python --version

# 检查依赖
pip check

# 查看错误日志
python main.py 2>&1 | tail -50
```

### 2. 端口被占用

```bash
# 检查端口占用
# Windows
netstat -ano | findstr :8000
# Linux/Mac
lsof -i :8000

# 杀死进程
# Windows
taskkill /PID <pid> /F
# Linux/Mac
kill -9 <pid>
```

### 3. 内存不足

```bash
# 查看内存使用
free -h

# 限制 Python 内存
ulimit -v 2097152  # 限制为 2GB

# 优化配置
# 减少 max_history
# 启用缓存清理
```

### 4. 数据库连接失败

```bash
# 检查数据库服务
sudo systemctl status mongodb

# 检查连接
mongo --host localhost --port 27017

# 检查配置
cat config/agents.yaml | grep database
```

---

## 高级部署

### 1. 负载均衡

使用 Nginx 负载均衡：

```nginx
upstream mybot_backend {
    server 127.0.0.1:8000;
    server 127.0.0.1:8001;
    server 127.0.0.1:8002;
}

server {
    listen 80;
    server_name your-domain.com;
    
    location / {
        proxy_pass http://mybot_backend;
        proxy_set_header Host $host;
    }
}
```

### 2. 集群部署

```yaml
# config/agents.yaml
cluster:
  enabled: true
  node_id: "node-1"
  redis_url: "redis://localhost:6379"
  
  nodes:
    - id: "node-1"
      host: "192.168.1.101"
      port: 8000
    - id: "node-2"
      host: "192.168.1.102"
      port: 8000
```

### 3. CI/CD 部署

**`.github/workflows/deploy.yml`**:
```yaml
name: Deploy to Production

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Deploy via SSH
      uses: appleboy/ssh-action@master
      with:
        host: ${{ secrets.SERVER_HOST }}
        username: ${{ secrets.SERVER_USER }}
        key: ${{ secrets.SSH_PRIVATE_KEY }}
        script: |
          cd /path/to/mybot
          git pull origin main
          source venv/bin/activate
          pip install -r requirements.txt --upgrade
          sudo systemctl restart mybot
```

---

## 维护清单

### 每日检查
- [ ] 服务运行状态
- [ ] 日志错误
- [ ] 磁盘空间
- [ ] 内存使用

### 每周检查
- [ ] 备份完整性
- [ ] 依赖更新
- [ ] 安全扫描
- [ ] 性能指标

### 每月检查
- [ ] 配置审查
- [ ] 数据清理
- [ ] 文档更新
- [ ] 系统更新

---

## 常见问题

### Q: 如何升级版本？

**A**:
```bash
# 备份
tar czf backup_before_upgrade.tar.gz config/ data/

# 拉取更新
git pull origin main

# 更新依赖
pip install -r requirements.txt --upgrade

# 检查配置变更
diff config/agents.yaml.example config/agents.yaml

# 重启服务
sudo systemctl restart mybot
```

### Q: 如何迁移服务器？

**A**:
1. 在新服务器安装环境
2. 复制配置和数据
3. 更新配置中的 IP/域名
4. 测试运行
5. 切换 DNS 或负载均衡

### Q: 如何查看实时日志？

**A**:
```bash
# systemd
sudo journalctl -u mybot -f

# 直接查看
tail -f data/logs/bot.log

# 筛选错误
tail -f data/logs/bot.log | grep ERROR
```

---

**提示**：生产环境部署需要更加谨慎，建议先在测试环境验证后再上线。
