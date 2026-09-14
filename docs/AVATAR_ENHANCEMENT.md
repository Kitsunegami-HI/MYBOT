# 虚拟形象增强指南

## 概述

本指南介绍如何让 MyBot 的虚拟形象（皮套）变得更加生动自然，参考 Neuro-sama 项目的设计思路。

## 核心改进

### 1. 增强的 VMC 客户端

**文件**: `core/vmc_client.py`

新的 `EnhancedVMCClient` 提供以下功能：

#### 丰富的表情系统
- **50+ 预定义表情**: happy, excited, sad, angry, surprised, love, embarrassed, sleepy, playful, proud, determined 等
- **平滑过渡**: 表情切换时自动平滑插值
- **表情强度**: 支持 0-1 的强度控制

#### 自然的眨眼系统
- **随机间隔**: 2-5 秒自然间隔
- **自然曲线**: 快速闭合，缓慢睁开
- **强制眨眼**: 可以手动触发

#### 呼吸动画
- **胸部扩张**: 呼吸时胸部微微起伏
- **肩膀微动**: 配合呼吸的肩部动作
- **可调节速度/深度**: 说话时呼吸加快

#### Idle 动画
- **身体摇摆**: 自然的重心微移
- **头部微倾**: 避免呆滞
- **身体倾斜**: 放松姿态

#### 眼球微动 (Saccade)
- **自动微动**: 0.8-2 秒间隔
- **自然追踪**: 避免"死眼"效果

### 2. 动画引擎

**文件**: `core/avatar_animation.py`

`AvatarAnimationEngine` 提供完整的动画循环：

```python
# 创建动画引擎
engine = AvatarAnimationEngine(
    on_blink=on_blink_callback,
    on_breath=on_breath_callback,
    on_idle=on_idle_callback,
    on_saccade=on_saccade_callback,
    on_talking=on_talking_callback
)

# 启动
await engine.start()

# 设置说话状态
engine.set_talking(True)

# 停止
await engine.stop()
```

#### 情绪驱动的动画参数

```python
from core.avatar_animation import EmotionDrivenAnimation

emotion_anim = EmotionDrivenAnimation()
emotion_anim.apply_to(engine, "happy")  # happy/excited/sad/angry/surprised/love/sleepy
```

不同情绪的动画参数：

| 情绪 | 眨眼间隔 | 呼吸速度 | 呼吸深度 | 摇摆幅度 |
|------|----------|----------|----------|----------|
| neutral | 2.5-5.0s | 0.5 | 0.3 | 0.02 |
| happy | 2.0-4.0s | 0.7 | 0.4 | 0.03 |
| excited | 1.0-2.5s | 1.0 | 0.5 | 0.05 |
| sad | 4.0-7.0s | 0.3 | 0.2 | 0.01 |
| angry | 1.5-3.0s | 0.9 | 0.4 | 0.02 |
| surprised | 0.5-1.5s | 1.2 | 0.6 | 0.02 |
| love | 2.0-4.0s | 0.6 | 0.4 | 0.03 |
| sleepy | 5.0-10.0s | 0.2 | 0.3 | 0.01 |

### 3. 情绪表情系统

**文件**: `core/emotion_expression.py`

#### 情绪检测

```python
from core.emotion_expression import EmotionDetector

detector = EmotionDetector()
result = detector.detect("哈哈，今天好开心！♪")

print(result.emotion)      # EmotionType.HAPPY
print(result.confidence)   # 置信度 0-1
print(result.intensity)    # 强度 0-1
print(result.keywords)     # 匹配的关键词
```

#### 表情映射

```python
from core.emotion_expression import EmotionDrivenExpression

expr_system = EmotionDrivenExpression(vmc_client)
await expr_system.start()

# 从文本自动应用表情
await expr_system.apply_from_text("呜呜呜，好难过...")
```

支持的情绪类型：
- neutral, happy, excited, angry, sad, surprised
- confused, disgusted, fearful, embarrassed
- proud, sleepy, playful, love, determined

### 4. 口型同步系统

**文件**: `core/lip_sync.py`

#### 文本到口型

```python
from core.lip_sync import LipSyncEngine

engine = LipSyncEngine(on_mouth_open=mouth_callback)
await engine.start()

# 设置文本，自动生成口型
engine.set_text("你好，我是你的虚拟助手。")
```

#### 支持的音素

- **元音**: aa(啊), ih(咿), ou(呜), ee(诶), oh(哦)
- **辅音**: nn(嗯), pa(双唇), fu(唇齿), ka(软腭), sa(齿龈), ta/se(齿塞), na(鼻音), ha(声门), ma(双唇鼻), ya(硬腭), ra(边音), wa(双唇近)

#### 多语言支持
- 中文 (拼音)
- 日语 (假名)
- 英语 (字母组合)

### 5. 虚拟形象集成

**文件**: `core/avatar.py`

统一的虚拟形象控制器：

```python
from core.avatar import VirtualAvatar, AvatarConfig

# 配置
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

# 创建
avatar = VirtualAvatar(config)
await avatar.initialize()
await avatar.start()

# 设置表情
avatar.set_expression("happy", 0.8)

# 说话 (自动口型 + 情绪)
await avatar.say_text("你好喵～今天很开心！")

# 重置
avatar.reset()

# 关闭
await avatar.shutdown()
```

## 集成到 AgentManager

修改 `core/agent_manager.py`:

```python
from core.avatar import VirtualAvatar, AvatarConfig

class AgentManager:
    def __init__(self, ...):
        # ... 现有初始化代码 ...
        
        # 虚拟形象
        self.avatar_config = AvatarConfig(
            vmc_ip=config.get("vmc", {}).get("ip", "127.0.0.1"),
            vmc_port=config.get("vmc", {}).get("port", 39539),
            enable_idle=True,
            enable_breathing=True,
            enable_blink=True,
            enable_saccade=True,
            enable_lip_sync=True,
            enable_emotion=True,
        )
        self.avatar = None

    async def initialize_avatar(self):
        """初始化虚拟形象"""
        self.avatar = VirtualAvatar(self.avatar_config)
        await self.avatar.initialize()
        await self.avatar.start()
        logger.info("[AgentManager] 虚拟形象已启动")

    async def speak(self, text: str):
        """说话并驱动虚拟形象"""
        if self.avatar:
            # 设置说话状态
            self.avatar.set_talking(True)
            
            # 自动情绪检测 + 口型同步
            await self.avatar.say_text(text)
            
            # 结束说话
            self.avatar.set_talking(False)
        else:
            # 降级到旧 VMC
            if self.vmc:
                self.vmc.set_mouth_open(0.5)
                await asyncio.sleep(len(text) * 0.1)
                self.vmc.set_mouth_open(0.0)
```

## 配置文件

修改 `config/agents.yaml`:

```yaml
# 虚拟形象增强配置
avatar:
  # VMC 连接
  vmc_ip: "127.0.0.1"
  vmc_port: 39539
  
  # 功能开关
  enable_idle: true          # Idle 动画
  enable_breathing: true     # 呼吸动画
  enable_blink: true         # 自动眨眼
  enable_saccade: true       # 眼球微动
  enable_lip_sync: true      # 口型同步
  enable_emotion: true       # 情绪表情
  
  # 动画参数
  idle_amount: 0.5           # Idle 强度 (0-1)
  breathing_speed: 0.5       # 呼吸速度
  blink_interval_min: 2.0    # 最小眨眼间隔 (秒)
  blink_interval_max: 5.0    # 最大眨眼间隔 (秒)
  emotion_sensitivity: 0.7   # 情绪敏感度 (0-1)
  
  # 性能
  stream_hz: 60.0            # VMC 刷新率
```

## 使用场景

### 1. 直播互动

```python
# 收到弹幕时
async def on_danmaku(user_name, message):
    if avatar:
        # 自动情绪检测并回复
        reply = await generate_reply(message)
        await avatar.say_text(reply)
```

### 2. 情绪驱动

```python
# AI 回复时自动应用情绪
async def process_ai_reply(text):
    if avatar:
        # 检测文本情绪并设置表情
        await avatar.process_emotion(text)
        await avatar.say_text(text)
```

### 3. 特殊事件

```python
# 被夸奖时
avatar.set_expression("embarrassed", 0.7)
await avatar.say_text("哎呀，没有啦～ (脸红)")

# 开心时
avatar.set_expression("excited", 1.0)
await avatar.say_text("太棒了！好开心！♪")

# 告别时
avatar.set_expression("sad", 0.5)
await avatar.say_text("要走了吗...下次再来哦～")
```

## 性能优化

### 1. 调整刷新率

```python
config.stream_hz = 30.0  # 降低到 30fps 节省性能
```

### 2. 关闭不需要的功能

```python
config.enable_saccade = False  # 关闭眼球微动
config.enable_lip_sync = False  # 关闭口型同步
```

### 3. 简化情绪检测

```python
# 使用简化版情绪检测
config.emotion_sensitivity = 0.3  # 降低敏感度
```

## 故障排查

### 虚拟形象没有反应

1. 检查 VMC 服务是否启动 (Warudo/VSeeFace)
2. 验证 IP 和端口配置
3. 查看日志中的错误信息

### 表情不自然

1. 调整 `emotion_sensitivity` 降低敏感度
2. 增加 `transition` 时间使过渡更平滑
3. 检查表情别名映射是否匹配模型

### 口型不同步

1. 检查 TTS 播放时长
2. 调整 `default_phoneme_duration`
3. 启用音频分析 (需要实现)

## 进阶用法

### 自定义表情映射

```python
from core.emotion_expression import EmotionDrivenExpression

# 扩展表情映射
EmotionDrivenExpression.EMOTION_TO_EXPRESSION["custom"] = [
    ("custom_expression", 1.0),
    ("happy", 0.3)
]
```

### 自定义动画

```python
async def custom_animation():
    # 复杂的动画序列
    vmc.set_expression("surprised", 1.0)
    await asyncio.sleep(0.5)
    vmc.set_expression("happy", 0.8)
    await asyncio.sleep(1.0)
```

### 与外部设备联动

```python
# 连接到 Philips Hue 灯光
async def on_emotion_change(emotion):
    if emotion == "happy":
        set_light_color("#FFD700")  # 金色
    elif emotion == "angry":
        set_light_color("#FF0000")  # 红色
    elif emotion == "sad":
        set_light_color("#0000FF")  # 蓝色
```

## 参考资源

- [VMC 协议规范](https://github.com/VMCProtocol)
- [Neuro-sama 项目](https://github.com/morettt/my-neuro.git)
- [VRM 规范](https://vrm.dev/)
- [VSeeFace 文档](https://www.vseeface.icu/)

## 更新历史

- **v2.0.0** (2024-12-31): 初始版本
  - EnhancedVMCClient
  - AvatarAnimationEngine
  - EmotionDrivenExpression
  - LipSyncEngine
  - VirtualAvatar 集成

---

**提示**: 本指南会持续更新，请关注最新版本。
