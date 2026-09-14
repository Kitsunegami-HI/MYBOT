# MyBot 虚拟形象集成指南

## 🎯 完成的功能

现在你的 MyBot 框架已经完整集成了虚拟形象系统，支持：

### 1. 自动情绪驱动
- **表情**：15+ 情绪类型 (happy/excited/angry/sad/surprised/love/etc.)
- **手势**：15+ 手臂动作 (挥手/比心/合十/叉腰/etc.)
- **口型**：15+ 音素同步 (中文/日文/英文)
- **动画**：眨眼/呼吸/Idle/眼球微动

### 2. 子 AI 判定情绪
- 子 AI 回复时自动检测情绪
- 根据情绪自动匹配表情和手势
- 无需手动指定，完全自动化

---

## 🚀 使用方式

### 方式 1：配置文件集成

将以下内容添加到 `config/agents.yaml`：

```yaml
avatar:
  enabled: true
  vmc_ip: "127.0.0.1"
  vmc_port: 39539
  enable_idle: true
  enable_breathing: true
  enable_blink: true
  enable_saccade: true
  enable_lip_sync: true
  enable_emotion: true
  emotion_sensitivity: 0.7
  stream_hz: 60.0
```

### 方式 2：直接使用 API

```python
from core.avatar import VirtualAvatar, AvatarConfig

# 创建虚拟形象
config = AvatarConfig(
    vmc_ip="127.0.0.1",
    vmc_port=39539,
    enable_idle=True,
    enable_breathing=True,
    enable_blink=True,
    enable_saccade=True,
    enable_lip_sync=True,
    enable_emotion=True,
)
avatar = VirtualAvatar(config)
await avatar.initialize()
await avatar.start()

# 说话 + 自动情绪 + 手势
await avatar.say_with_gesture("哈哈，今天太开心了！")  # 挥手
await avatar.say_with_gesture("爱你哦！")              # 比心
await avatar.say_with_gesture("哼，生气了！")          # 抱胸

# 手动控制
avatar.vmc.set_gesture("wave_right")   # 右手挥手
avatar.vmc.set_gesture("heart_both")   # 双手比心
avatar.vmc.reset_gesture()             # 恢复

await avatar.shutdown()
```

---

## 📋 AgentManager 自动集成

现在 `AgentManager` 已自动集成虚拟形象系统：

### 对话流程

```
用户消息
    ↓
main_ai / sub_ai 处理
    ↓
生成回复内容
    ↓
_parse_ai_commands() 解析指令
    ↓
_drive_avatar_with_reply() 驱动虚拟形象  ← 新增
    ↓
  - 检测情绪
  - 匹配表情
  - 选择手势
  - 生成口型
    ↓
enqueue_tts() 播放语音
```

### 子 AI 判定逻辑

```python
# 在 process_message() 中自动调用
if self.avatar is not None:
    await self._drive_avatar_with_reply(reply, user_message)
```

### 情绪到手势映射

| 情绪 | 自动手势 | 效果 |
|------|---------|------|
| happy | wave_both | 双手挥手 + 开心表情 |
| excited | wave_both | 兴奋挥手 + 惊喜表情 |
| angry | arms_crossed | 交叉手臂 + 生气表情 |
| surprised | raise_hand | 举手惊讶 |
| embarrassed | pray | 双手合十 + 害羞 |
| proud | hands_on_hips | 双手叉腰 + 得意 |
| playful | wave_left | 调皮挥手 |
| love | heart_both | 双手比心 |
| determined | raise_hand | 举手决心 |
| neutral | 无 | 平静状态 |

---

## 🧪 测试脚本

### 1. 基础连接测试
```bash
python test_vmc_connection.py
```
测试：表情序列、口型同步、说话状态、眨眼、手臂动作

### 2. 情绪驱动手势测试
```bash
python test_emotion_gesture.py
```
测试：10 种情绪的自动表情 + 手势

### 3. 完整集成测试
```python
from core.agent_manager import AgentManager

async def test():
    agent = AgentManager()
    
    # 模拟对话
    reply = await agent.process_message("你好呀！")
    print(reply)  # 会自动驱动虚拟形象

asyncio.run(test())
```

---

## 🔧 自定义配置

### 调整情绪敏感度
```python
config.emotion_sensitivity = 0.3  # 降低敏感度 (0-1)
```

### 修改手势映射
编辑 `core/emotion_expression.py`:
```python
EMOTION_TO_GESTURE = {
    EmotionType.HAPPY: [("wave_both", 0.8)],  # 80% 强度挥手
    EmotionType.LOVE: [("heart_both", 1.0)],  # 100% 强度比心
    # 添加自定义映射
    EmotionType.ANGRY: [("point_right", 0.9)],  # 改为右手指引
}
```

### 关闭特定功能
```python
config.enable_saccade = False      # 关闭眼球微动
config.enable_idle = False         # 关闭 Idle 动画
config.enable_emotion = False      # 关闭情绪表情
expression_system.enable_gestures = False  # 关闭手势
```

---

## 📺 直播集成

### B 站直播适配器
```python
# adapters/bilibili_live_adapter.py
async def on_danmaku(self, user_name, message):
    reply = await self.agent.process_message(message)
    # 虚拟形象会自动驱动！
```

### 特殊事件处理
```python
async def on_gift(self, gift_name):
    if self.agent.avatar:
        # 感谢礼物时比心
        await self.agent.avatar.say_with_gesture(
            f"哇！谢谢 {user_name} 送的{gift_name}！爱你！"
        )

async def on_welcome(self, user_name):
    if self.agent.avatar:
        # 欢迎时挥手
        await self.agent.avatar.say_with_gesture(
            f"欢迎 {user_name} 来到直播间！"
        )
```

---

## 🐛 故障排查

### Q1: 虚拟形象没反应
```bash
# 检查 Warudo/VSeeFace 是否启动
# 检查 VMC 协议是否启用（端口 39539）
# 运行测试脚本
python test_vmc_connection.py
```

### Q2: 手臂不动
```bash
# 检查模型是否支持手臂骨骼
# Warudo 中查看骨骼列表
# 确认 VMC 协议正确启用
```

### Q3: 表情不匹配
```python
# 调整情绪敏感度
config.emotion_sensitivity = 0.3

# 或修改表情映射
# core/emotion_expression.py
EMOTION_TO_EXPRESSION["happy"] = [("happy", 0.8)]
```

### Q4: 口型不同步
```python
# 调整音素持续时间
from core.lip_sync import LipSyncEngine
engine.default_phoneme_duration = 0.1  # 默认 0.08
```

---

## 📚 相关文件

| 文件 | 说明 |
|------|------|
| `core/avatar.py` | 虚拟形象主控制器 |
| `core/vmc_client.py` | 增强版 VMC 客户端 |
| `core/avatar_animation.py` | 动画引擎（眨眼/呼吸/Idle） |
| `core/emotion_expression.py` | 情绪检测与映射 |
| `core/lip_sync.py` | 口型同步引擎 |
| `core/agent_manager.py` | AgentManager 集成 |
| `config/avatar_config.yaml` | 配置示例 |
| `test_vmc_connection.py` | 基础测试 |
| `test_emotion_gesture.py` | 情绪手势测试 |

---

## 🎮 使用示例

### 完整对话流程
```python
import asyncio
from core.agent_manager import AgentManager

async def main():
    agent = AgentManager()
    
    # 模拟对话 - 虚拟形象会自动驱动
    test_messages = [
        "你好呀！",
        "今天好开心！",
        "什么？！真的吗？",
        "哼，我生气了",
        "爱你哦！",
    ]
    
    for msg in test_messages:
        print(f"用户：{msg}")
        reply = await agent.process_message(msg)
        print(f"AI: {reply}")
        await asyncio.sleep(1)

asyncio.run(main())
```

### 输出效果
```
用户：你好呀！
AI: 你好喵～今天心情怎么样？(挥手欢迎)

用户：今天好开心！
AI: 哈哈，那真是太好了！♪(双手挥手 + 开心表情)

用户：什么？！真的吗？
AI: 对吧对吧！我也很惊讶呢！(举手惊讶)

用户：哼，我生气了
AI: 哎呀，别生气嘛～(交叉手臂 + 安慰表情)

用户：爱你哦！
AI: 我也爱你！么么哒💕(双手比心)
```

---

## 🔗 资源链接

- [Warudo 官网](https://warudo.net/)
- [VSeeFace 官网](https://www.vseeface.icu/)
- [VMC 协议规范](https://github.com/VMCProtocol)
- [Neuro-sama 原项目](https://github.com/morettt/my-neuro.git)

---

**提示**: 如果遇到问题，查看控制台日志获取更多错误信息。
