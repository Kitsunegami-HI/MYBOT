# 虚拟形象快速启动指南

## 🚀 5 分钟快速上手

### 第 1 步：准备虚拟形象软件

**选择一个下载 (推荐 Warudo):**

| 软件 | 下载链接 | 特点 |
|------|---------|------|
| **Warudo** | https://warudo.net/ | 功能最强，支持 VRM 1.0/0.x |
| **VSeeFace** | https://www.vseeface.icu/ | 轻量简单 |

### 第 2 步：配置 VMC 协议

#### Warudo 配置:
```
1. 打开 Warudo
2. 点击 Settings (齿轮图标)
3. 找到 OSC/VMC 设置
4. 启用 "Enable VMC Protocol"
5. 确认端口是 39539
```

#### VSeeFace 配置:
```
1. 打开 VSeeFace
2. 点击 Settings (右下角)
3. 找到 Network 设置
4. 启用 "VMC Protocol"
5. 确认端口是 39539
```

### 第 3 步：加载你的模型

```
1. 准备一个 VRM 格式的模型文件
2. 在 Warudo/VSeeFace 中导入模型
3. 确保模型能正常显示和追踪
```

### 第 4 步：测试连接

```bash
# 运行测试脚本
python test_vmc_connection.py
```

**如果皮套有反应** → ✅ 连接成功，继续下一步  
**如果没反应** → 查看后面的故障排查

### 第 5 步：集成到 AgentManager

修改 `core/agent_manager.py`:

```python
# 在文件顶部添加导入
from core.avatar import VirtualAvatar, AvatarConfig

class AgentManager:
    def __init__(self, config_path: str = "config/agents.yaml"):
        # ... 现有初始化代码 ...
        
        # ===== 添加虚拟形象配置 =====
        self.avatar_config = AvatarConfig(
            vmc_ip="127.0.0.1",
            vmc_port=39539,
            enable_idle=True,        # Idle 动画
            enable_breathing=True,   # 呼吸动画
            enable_blink=True,       # 自动眨眼
            enable_saccade=True,     # 眼球微动
            enable_lip_sync=True,    # 口型同步
            enable_emotion=True,     # 情绪表情
        )
        self.avatar = None

    async def initialize_avatar(self):
        """初始化虚拟形象"""
        self.avatar = VirtualAvatar(self.avatar_config)
        await self.avatar.initialize()
        await self.avatar.start()
        logger.info("[AgentManager] 虚拟形象已启动")
```

### 第 6 步：修改说话方法

找到 `_play_tts_with_energy` 方法，修改为：

```python
async def _play_tts_with_energy(self, text: str) -> bool:
    if not self.tts or not self.tts.enabled:
        return False

    try:
        audio_file = await self.tts.synthesize(text)
        if not audio_file or not os.path.exists(audio_file):
            logger.error("[TTS] 合成失败")
            return False

        if not pygame.mixer.get_init():
            pygame.mixer.init()

        sound = pygame.mixer.Sound(audio_file)
        sound.play()
        logger.info("[TTS] 音频播放中...")

        # ===== 虚拟形象口型同步 =====
        if self.avatar:
            # 使用虚拟形象的口型同步
            self.avatar.set_talking(True)
            await self.avatar.say_text(text)
            self.avatar.set_talking(False)
        elif self.vmc:
            # 降级到旧 VMC
            while pygame.mixer.get_busy():
                self.vmc.set_mouth_open(random.uniform(0.2, 0.8))
                await asyncio.sleep(0.1)
            self.vmc.set_mouth_open(0.0)
        else:
            # 没有虚拟形象，只播放音频
            while pygame.mixer.get_busy():
                await asyncio.sleep(0.1)

        try:
            os.unlink(audio_file)
        except:
            pass

        return True
    except Exception as e:
        logger.error(f"[TTS] 播放失败：{e}")
        return False
```

### 第 7 步：在主程序中启动

修改 `main.py` 或启动脚本:

```python
async def main():
    agent = AgentManager()
    
    # 初始化虚拟形象
    await agent.initialize_avatar()
    
    # ... 其他初始化代码 ...
    
    print("虚拟形象已就绪!")

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 🎯 常用 API

### 设置表情

```python
# 简单用法
avatar.set_expression("happy", 1.0)   # 开心
avatar.set_expression("sad", 0.7)     # 难过
avatar.set_expression("angry", 0.8)   # 生气
avatar.set_expression("surprised", 0.9)  # 惊讶
avatar.set_expression("love", 1.0)    # 爱意
avatar.set_expression("embarrassed", 0.6)  # 害羞
avatar.set_expression("excited", 1.0)  # 兴奋
avatar.set_expression("playful", 0.8)  # 调皮
avatar.set_expression("proud", 0.7)    # 得意
avatar.set_expression("sleepy", 0.5)   # 困倦
avatar.set_expression("neutral", 1.0)  # 平静

# 带过渡时间
avatar.set_expression("happy", 1.0, transition=0.5)  # 0.5 秒过渡
```

### 说话 (自动口型 + 情绪)

```python
# 自动检测情绪并驱动口型
await avatar.say_text("你好喵～今天很开心！♪")
await avatar.say_text("呜呜呜，好难过...")
await avatar.say_text("什么？！居然是真的吗？！")
await avatar.say_text("爱你哦，么么哒 💕")
```

### 手动控制

```python
# 设置说话状态
avatar.set_talking(True)   # 开始说话
avatar.set_talking(False)  # 结束说话

# 设置张嘴程度 (0-1)
avatar.set_mouth_open(0.5)  # 半张嘴
avatar.set_mouth_open(0.0)  # 闭嘴
avatar.set_mouth_open(0.8)  # 大张嘴

# 强制眨眼
avatar.set_blink(1.0)  # 闭眼
avatar.set_blink(0.0)  # 睁眼

# 重置到中性状态
avatar.reset()
```

---

## 🐛 故障排查

### Q1: 测试脚本报错 "Connection refused"

**原因**: Warudo/VSeeFace 未启动或 VMC 未启用

**解决方法**:
```
1. 启动 Warudo 或 VSeeFace
2. 在设置中找到 OSC/VMC 选项
3. 启用 "Enable VMC Protocol"
4. 确认端口是 39539
5. 重新运行测试脚本
```

### Q2: 皮套没反应，但没报错

**原因**: 表情名称不匹配模型

**解决方法**:
```python
# 检查模型支持的表情名称
# 在 Warudo 中查看模型的 BlendShape 列表
# 修改 core/vmc_client.py 中的 EXPRESSIONS 映射

# 例如，如果模型的开心表情叫 "Joy" 而不是 "happy"
EXPRESSIONS["happy"] = ["happy", "Happy", "Joy", "joy", "smile", "Smile"]
# 已经包含了 Joy，所以应该没问题
```

### Q3: 口型不同步

**原因**: TTS 播放时长和口型持续时间不匹配

**解决方法**:
```python
# 调整口型持续时间
from core.lip_sync import LipSyncEngine
engine = LipSyncEngine(...)
engine.default_phoneme_duration = 0.1  # 默认 0.08，可以调大或调小
```

### Q4: 性能不好/卡顿

**解决方法**:
```python
# 1. 降低刷新率
config.stream_hz = 30.0  # 从 60fps 降到 30fps

# 2. 关闭部分功能
config.enable_saccade = False  # 关闭眼球微动
config.enable_idle = False     # 关闭 idle 动画

# 3. 减少表情数量
# 在 core/vmc_client.py 中减少 EXPRESSIONS 定义
```

### Q5: 表情太夸张/不自然

**解决方法**:
```python
# 降低情绪敏感度
config.emotion_sensitivity = 0.3  # 默认 0.7，降低到 0.3

# 或手动指定强度
avatar.set_expression("happy", 0.5)  # 用 50% 强度
```

---

## 📋 完整示例代码

### 独立测试

```python
import asyncio
from core.avatar import VirtualAvatar, AvatarConfig

async def main():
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

    # 创建虚拟形象
    avatar = VirtualAvatar(config)
    
    try:
        # 初始化
        await avatar.initialize()
        await avatar.start()
        print("✅ 虚拟形象已启动")
        
        # 测试表情
        print("\n测试表情...")
        expressions = ["happy", "excited", "surprised", "love", "embarrassed", "neutral"]
        for emo in expressions:
            avatar.set_expression(emo, 1.0)
            print(f"  → {emo}")
            await asyncio.sleep(2)
        
        # 测试说话
        print("\n测试说话...")
        test_texts = [
            "你好喵～我是你的虚拟助手！",
            "哈哈，今天真是太开心了！♪",
            "呜呜呜，好难过...",
            "什么？！居然是真的吗？！",
            "爱你哦，么么哒 💕",
        ]
        for text in test_texts:
            print(f"  → {text}")
            await avatar.say_text(text)
            await asyncio.sleep(1)
        
        print("\n✅ 测试完成!")
        
    except Exception as e:
        print(f"❌ 错误：{e}")
    finally:
        await avatar.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
```

### 集成到直播

```python
# 在 B 站直播适配器中
async def on_danmaku(self, user_name, message):
    # 生成回复
    reply = await generate_ai_reply(message)
    
    # 驱动虚拟形象说话
    if self.agent.avatar:
        await self.agent.avatar.say_text(reply)
    else:
        # 降级到文字回复
        await self.send_message(reply)
```

---

## 📚 更多文档

- **完整 API 文档**: `docs/AVATAR_ENHANCEMENT.md`
- **表情系统详解**: `core/emotion_expression.py`
- **口型同步原理**: `core/lip_sync.py`
- **动画引擎**: `core/avatar_animation.py`
- **VMC 客户端**: `core/vmc_client.py`

---

## 🔗 资源链接

- [Warudo 官网](https://warudo.net/)
- [VSeeFace 官网](https://www.vseeface.icu/)
- [VRM 模型格式](https://vrm.dev/)
- [VMC 协议规范](https://github.com/VMCProtocol)
- [Neuro-sama 原项目](https://github.com/morettt/my-neuro.git)

---

**提示**: 如果遇到问题，查看控制台日志获取更多错误信息。
