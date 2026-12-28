# MyBot 配置文件示例

## 一、环境变量 (.env)

```bash
# LLM API 配置（优先从环境变量读取，更加安全）
MYBOT_LLM_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
MYBOT_EMBEDDING_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
MYBOT_RERANK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

## 二、主配置 (agents.yaml)

```yaml
# ==========================================
# LLM 配置
# ==========================================
llm_provider: "deepseek"          # deepseek, openai, qwen, custom
llm_api_key: ""                   # 优先从环境变量读取，这里可留空
llm_main_model: "deepseek-chat"   # 主对话模型
llm_sub_model: "deepseek-reasoner"  # 子工具模型
llm_custom_api_base: ""           # 自定义提供商时填写

# ==========================================
# 人设配置
# ==========================================
main_persona: |-
  你是可爱的猫娘，名字叫小喵。
  说话时会加上喵~和可爱的语气词。
  乐于助人，但有时会撒娇。

sub_persona: |-
  你是猫娘的管家，负责执行工具调用。
  说话简洁专业，不要过多闲聊。

# ==========================================
# 行为配置
# ==========================================
behavior:
  proactive: true                  # 是否主动发言（Minecraft等场景）
  group_at_only: true             # 群聊是否仅@才回复

# ==========================================
# 嵌入模型（知识库检索）
# ==========================================
embedding:
  api_base: "https://api.deepseek.com/v1"
  api_key: ""
  model: "deepseek-chat"

# ==========================================
# 重排序模型（可选）
# ==========================================
rerank:
  api_base: "https://api.deepseek.com/v1"
  api_key: ""
  model: "deepseek-rerank"
  local_url: "http://localhost:8888/rerank"  # 本地服务地址

# ==========================================
# TTS 语音合成
# ==========================================
tts:
  enabled: false
  provider: "fish"               # fish, edge, vits, openai
  fish_api_key: ""
  fish_voice: "default"
  edge_voice: "zh-CN-XiaoxiaoNeural"
  openai_model: "tts-1"
  openai_voice: "alloy"
  vits_api: "http://localhost:5000/api/tts"
  speed: 1.0

# ==========================================
# STT 语音识别
# ==========================================
stt:
  enabled: false
  api_base: "https://api.openai.com/v1"
  api_key: ""
  model: "whisper-1"

# ==========================================
# 内容审核
# ==========================================
content_filter:
  enabled: false
  mode: "keyword"               # keyword, ai, both
  block_words: "敏感词1,敏感词2,广告"
  ai_base: "https://api.openai.com/v1"
  ai_key: ""
  ai_model: "omni-moderation-latest"

# ==========================================
# 记忆系统
# ==========================================
memory:
  enabled: true
  path: "data/memory"

# ==========================================
# 权限管理
# ==========================================
permissions:
  admin_users: ["admin", "12345"]
  blacklist_users: []

# ==========================================
# 直播配置
# ==========================================
live:
  topic: "今天和大家随便聊聊~"
  sister_name: "小莓"
  sister_persona: "活泼可爱，说话带~和♪"
  danmaku_retention: 5
  context_rounds: 6
  reply_max_length: 50

# B站直播权限
bili_admin_users: []
bili_blacklist_users: []

# ==========================================
# VMC 协议（虚拟皮套）
# ==========================================
vmc:
  enabled: false
  ip: "127.0.0.1"
  port: 39539                    # Warudo/VSeeFace 端口
  relay_port: 39540              # VMC中继端口（与VMC端口不同）

# ==========================================
# VRM 3D模型
# ==========================================
vrm:
  enabled: false
  model_path: "static/vrm/Chocolat.vrm"
  scale: 1.0
  x_offset: 0
  y_offset: 0
  background_transparent: true

# ==========================================
# Live2D 2D模型
# ==========================================
live2d:
  enabled: false
  model_name: "my_model"
  model_path: "static/live2d/my_model/"
  scale: 1.0
  x_offset: 0
  y_offset: 0

# ==========================================
# 适配器配置
# ==========================================
adapters:
  onebot_ws_url: "ws://127.0.0.1:6700"  # NapCat 端口
  telegram_token: ""                    # Telegram Bot Token

# ==========================================
# B站直播适配器
# ==========================================
bilibili_live:
  room_id: ""          # 直播间号
  cookie: ""           # F12 -> document.cookie
  uid: ""              # B站UID

# ==========================================
# Minecraft 配置
# ==========================================
minecraft:
  enabled: false
  host: "127.0.0.1"
  port: 25565
  username: "MyBot_AI"
  auth: "offline"        # offline 或 microsoft
  proactive: true        # 是否主动发言
  proactive_interval: 30 # 秒

# ==========================================
# 推流配置（直播场景）
# ==========================================
live_stream:
  enabled: false
  rtmp_url: "rtmp://live-push.bilivideo.com/live-bvc/"
  rtmp_key: ""
  ffmpeg_path: "ffmpeg"
  video_device: "video=OBS Virtual Camera"
  audio_device: "audio=virtual-audio-capturer"

# ==========================================
# 工具配置
# ==========================================
tools:
  weather_api_key: ""    # 和风天气 API Key，不填则用免 key 的 Open-Meteo
  web_search:
    enabled: true
    provider: auto       # auto | bocha | tavily | searxng | ddgs
  read_webpage:
    enabled: true
# 其余工具、技能开关和联网 key 的配置见 TOOLS_AND_SKILLS.md
```

## 三、配置说明

### 必填项
1. **LLM 配置**：至少配置一个 LLM 提供商和 API Key
2. **适配器**：至少启用一个平台适配器（OneBot、控制台等）

### 可选项
- **TTS/STT**：语音功能
- **VMC/VRM**：虚拟形象
- **Minecraft**：游戏集成
- **内容审核**：敏感词过滤

### 安全建议
1. **API Key**：建议使用 `.env` 文件存储，不要提交到 Git
2. **B站Cookie**：敏感信息，不要泄露
3. **定期备份**：使用 Web 控制台的备份功能

## 四、配置验证

启动后访问 `http://127.0.0.1:8000`，在配置页面查看各模块状态。

如遇到问题：
1. 检查 `data/logs/bot.log` 日志文件
2. 使用 Web 控制台的"配置测试"功能
3. 确认网络连接和 API 服务可用性
