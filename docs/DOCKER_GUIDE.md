# MyBot - Docker 部署指南

## 快速开始

### 使用 Docker Compose（推荐）

1. **创建 `docker-compose.yml`**

```yaml
version: '3.8'

services:
  mybot:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: mybot
    restart: unless-stopped
    ports:
      - "8000:8000"  # Web 控制台
    volumes:
      - ./config:/app/config
      - ./data:/app/data
      - ./plugins:/app/plugins
      - ./static:/app/static
    environment:
      - PYTHONUNBUFFERED=1
    networks:
      - mybot-network

networks:
  mybot-network:
    driver: bridge
```

2. **创建 `Dockerfile`**

```dockerfile
FROM python:3.9-slim

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# 设置工作目录
WORKDIR /app

# 复制依赖文件
COPY requirements.txt .

# 安装 Python 依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目文件
COPY . .

# 创建必要目录
RUN mkdir -p /app/data/logs /app/data/memory /app/data/knowledge

# 暴露端口
EXPOSE 8000

# 启动命令
CMD ["python", "main.py"]
```

3. **构建并启动**

```bash
# 构建镜像
docker-compose build

# 启动服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

## 高级配置

### 多容器部署

```yaml
version: '3.8'

services:
  # MyBot 主服务
  mybot:
    build: .
    container_name: mybot
    restart: unless-stopped
    ports:
      - "8000:8000"
    volumes:
      - ./config:/app/config
      - ./data:/app/data
      - ./plugins:/app/plugins
    environment:
      - PYTHONUNBUFFERED=1
    depends_on:
      - redis
    networks:
      - mybot-network

  # Redis 缓存（可选）
  redis:
    image: redis:alpine
    container_name: mybot-redis
    restart: unless-stopped
    ports:
      - "6379:6379"
    networks:
      - mybot-network

  # MongoDB（可选，用于存储）
  mongo:
    image: mongo:latest
    container_name: mybot-mongo
    restart: unless-stopped
    ports:
      - "27017:27017"
    volumes:
      - mongo-data:/data/db
    networks:
      - mybot-network

  # Nginx 反向代理（可选）
  nginx:
    image: nginx:alpine
    container_name: mybot-nginx
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - ./ssl:/etc/nginx/ssl
    depends_on:
      - mybot
    networks:
      - mybot-network

volumes:
  mongo-data:

networks:
  mybot-network:
    driver: bridge
```

### 生产环境配置

**`.dockerignore`**
```
__pycache__/
*.pyc
*.pyo
*.pyd
.Python
env/
venv/
ENV/
.venv
*.egg-info/
dist/
build/
.vscode/
.idea/
.git/
.gitignore
docker-compose*.yml
Dockerfile
README.md
docs/
tests/
```

**优化的 Dockerfile**

```dockerfile
# 阶段1：构建
FROM python:3.9-slim as builder

WORKDIR /app
COPY requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

# 阶段2：运行
FROM python:3.9-slim

# 安装运行时依赖
RUN apt-get update && apt-get install -y \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 从构建阶段复制依赖
COPY --from=builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH

# 复制项目
COPY . .

# 创建非root用户
RUN useradd -m mybot && chown -R mybot:mybot /app
USER mybot

# 创建数据目录
RUN mkdir -p /app/data/logs /app/data/memory /app/data/knowledge

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/api/status')"

CMD ["python", "main.py"]
```

## 环境变量配置

创建 `.env.docker` 文件：

```bash
# LLM 配置
MYBOT_LLM_API_KEY=sk-xxxxxxxxxxxxxxxx
MYBOT_LLM_PROVIDER=deepseek
MYBOT_LLM_MAIN_MODEL=deepseek-chat

# 数据库配置（如有）
REDIS_HOST=redis
REDIS_PORT=6379

MONGO_HOST=mongo
MONGO_PORT=27017

# 日志
LOG_LEVEL=INFO

# 其他
DEBUG=false
```

在 `docker-compose.yml` 中引用：

```yaml
services:
  mybot:
    env_file:
      - .env.docker
    environment:
      - PYTHONUNBUFFERED=1
```

## 常用命令

### 查看运行状态
```bash
docker-compose ps
```

### 查看日志
```bash
# 实时日志
docker-compose logs -f mybot

# 最后100行
docker-compose logs --tail=100 mybot
```

### 进入容器
```bash
docker-compose exec mybot bash
```

### 重启服务
```bash
docker-compose restart mybot
```

### 更新镜像
```bash
# 重新构建
docker-compose build --no-cache

# 重启
docker-compose up -d
```

### 数据备份
```bash
# 备份数据目录
docker run --rm -v $(pwd)/data:/data -v $(pwd)/backup:/backup alpine \
    tar czf /backup/backup_$(date +%Y%m%d_%H%M%S).tar.gz /data

# 恢复数据
docker run --rm -v $(pwd)/data:/data -v $(pwd)/backup:/backup alpine \
    tar xzf /backup/backup_xxx.tar.gz -C /
```

## 性能优化

### 资源限制

```yaml
services:
  mybot:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 1G
```

### 启用缓存

```yaml
services:
  mybot:
    environment:
      - MYBOT_CACHE_ENABLED=true
    volumes:
      - cache:/app/.cache

volumes:
  cache:
```

### 日志轮转

```yaml
services:
  mybot:
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

## 监控和维护

### 使用 Portainer 管理

```bash
# 安装 Portainer
docker volume create portainer_data
docker run -d -p 8000:8000 -p 9443:9443 --name portainer \
    --restart=always \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v portainer_data:/data \
    portainer/portainer-ce:latest
```

访问 `https://localhost:9443` 管理容器。

### 使用 cAdvisor 监控

```yaml
services:
  cadvisor:
    image: gcr.io/cadvisor/cadvisor:v0.47.0
    container_name: cadvisor
    privileged: true
    devices:
      - /dev/kmsg
    volumes:
      - /:/rootfs:ro
      - /var/run:/var/run:rw
      - /sys:/sys:ro
      - /var/lib/docker/:/var/lib/docker:ro
    ports:
      - "8080:8080"
    networks:
      - mybot-network
```

访问 `http://localhost:8080` 查看容器资源使用情况。

## 故障排查

### 容器无法启动

```bash
# 检查日志
docker-compose logs mybot

# 检查端口占用
docker-compose ps
netstat -tlnp | grep 8000

# 检查磁盘空间
docker system df
```

### 网络连接问题

```bash
# 测试容器内网络
docker-compose exec mybot ping api.deepseek.com

# 检查 DNS
docker-compose exec mybot cat /etc/resolv.conf
```

### 权限问题

```bash
# 修复数据目录权限
sudo chown -R 1000:1000 data/

# 在 Dockerfile 中确保正确用户
USER mybot
```

## 生产部署建议

1. **使用 Docker Swarm 或 Kubernetes**
   - 实现高可用
   - 自动扩缩容
   - 滚动更新

2. **配置 HTTPS**
   - 使用 Let's Encrypt
   - Nginx 反向代理
   - 证书自动续期

3. **日志集中管理**
   - ELK Stack
   - Loki + Grafana

4. **监控告警**
   - Prometheus + Grafana
   - 健康检查
   - 异常告警

5. **数据备份**
   - 定期备份
   - 异地容灾
   - 快速恢复

6. **安全加固**
   - 非 root 用户运行
   - 最小权限原则
   - 网络隔离
   - 定期更新镜像

## 示例：完整生产环境

**`docker-compose.prod.yml`**

```yaml
version: '3.8'

services:
  mybot:
    image: mybot:latest
    build:
      context: .
      dockerfile: Dockerfile.prod
    container_name: mybot
    restart: always
    ports:
      - "8000:8000"
    volumes:
      - ./config:/app/config:ro
      - ./data:/app/data
      - ./plugins:/app/plugins
    environment:
      - PYTHONUNBUFFERED=1
      - LOG_LEVEL=WARNING
    deploy:
      replicas: 2
      update_config:
        parallelism: 1
        delay: 10s
      restart_policy:
        condition: on-failure
    healthcheck:
      test: ["CMD", "python", "-c", "import requests; requests.get('http://localhost:8000/api/status')"]
      interval: 30s
      timeout: 10s
      retries: 3
    networks:
      - backend
      - frontend

  nginx:
    image: nginx:alpine
    container_name: mybot-nginx
    restart: always
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
      - ./ssl:/etc/nginx/ssl:ro
      - ./logs/nginx:/var/log/nginx
    depends_on:
      - mybot
    networks:
      - frontend

  redis:
    image: redis:alpine
    container_name: mybot-redis
    restart: always
    volumes:
      - redis-data:/data
    networks:
      - backend

  mongo:
    image: mongo:latest
    container_name: mybot-mongo
    restart: always
    volumes:
      - mongo-data:/data/db
    networks:
      - backend

  prometheus:
    image: prom/prometheus:latest
    container_name: mybot-prometheus
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml
      - prometheus-data:/prometheus
    command:
      - '--config.file=/etc/prometheus/prometheus.yml'
      - '--storage.tsdb.path=/prometheus'
    ports:
      - "9090:9090"
    networks:
      - monitoring

  grafana:
    image: grafana/grafana:latest
    container_name: mybot-grafana
    ports:
      - "3000:3000"
    volumes:
      - grafana-data:/var/lib/grafana
    networks:
      - monitoring

volumes:
  redis-data:
  mongo-data:
  prometheus-data:
  grafana-data:

networks:
  frontend:
    driver: bridge
  backend:
    driver: bridge
  monitoring:
    driver: bridge
```

---

**提示**：根据实际需求调整配置。测试环境可以简化，生产环境建议使用完整的监控和备份方案。
