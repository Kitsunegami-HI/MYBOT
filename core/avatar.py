"""
虚拟形象集成模块
将 VMC 客户端、动画引擎、情绪表情、口型同步集成到统一的接口

参考 Neuro-sama 项目的集成方式
"""

import asyncio
import random
import time
from typing import Optional, Callable, Awaitable
from dataclasses import dataclass

import logging
logger = logging.getLogger(__name__)


@dataclass
class AvatarConfig:
    """虚拟形象配置"""
    # VMC 连接
    vmc_ip: str = "127.0.0.1"
    vmc_port: int = 39539

    # 功能开关
    enable_idle: bool = True       # Idle 动画
    enable_breathing: bool = True   # 呼吸动画
    enable_blink: bool = True       # 自动眨眼
    enable_saccade: bool = True     # 眼球微动
    enable_lip_sync: bool = True    # 口型同步
    enable_emotion: bool = True     # 情绪表情

    # 动画参数
    idle_amount: float = 0.5        # Idle 强度
    breathing_speed: float = 0.5    # 呼吸速度
    blink_interval: tuple = (2.0, 5.0)  # 眨眼间隔
    emotion_sensitivity: float = 0.7    # 情绪敏感度

    # 性能
    stream_hz: float = 60.0         # VMC 刷新率


class VirtualAvatar:
    """
    虚拟形象控制器
    集成 VMC、动画、表情、口型同步
    """

    def __init__(self, config: Optional[AvatarConfig] = None):
        self.config = config or AvatarConfig()

        # 组件 (延迟初始化)
        self._vmc = None
        self._animation_engine = None
        self._emotion_system = None
        self._lip_sync = None

        # 状态
        self._initialized = False
        self._running = False

        # 当前状态
        self._current_emotion = "neutral"
        self._is_talking = False
        self._mouth_open = 0.0

        logger.info("[VirtualAvatar] 虚拟形象控制器已创建")

    async def initialize(self):
        """初始化所有组件"""
        if self._initialized:
            return

        try:
            # 导入增强版 VMC 客户端
            from core.vmc_client import EnhancedVMCClient
            self._vmc = EnhancedVMCClient(
                ip=self.config.vmc_ip,
                port=self.config.vmc_port,
                stream_hz=self.config.stream_hz,
                enable_idle=self.config.enable_idle,
                enable_breathing=self.config.enable_breathing,
                enable_blink=self.config.enable_blink,
                enable_saccade=self.config.enable_saccade
            )
            logger.info("[VirtualAvatar] VMC 客户端已初始化")

            # 导入动画引擎
            from core.avatar_animation import AvatarAnimationEngine
            self._animation_engine = AvatarAnimationEngine(
                on_blink=self._on_blink,
                on_breath=self._on_breath,
                on_idle=self._on_idle,
                on_saccade=self._on_saccade,
                on_talking=self._on_talking
            )
            logger.info("[VirtualAvatar] 动画引擎已初始化")

            # 导入情绪系统
            from core.emotion_expression import EmotionDrivenExpression
            self._emotion_system = EmotionDrivenExpression(self._vmc)
            await self._emotion_system.start()
            logger.info("[VirtualAvatar] 情绪系统已初始化")

            # 导入口型同步
            from core.lip_sync import LipSyncEngine
            self._lip_sync = LipSyncEngine(
                on_mouth_open=self._on_mouth_open
            )
            await self._lip_sync.start()
            logger.info("[VirtualAvatar] 口型同步已初始化")

            self._initialized = True
            logger.info("[VirtualAvatar] 所有组件初始化完成")

        except Exception as e:
            logger.error(f"[VirtualAvatar] 初始化失败：{e}")
            raise

    async def start(self):
        """启动所有动画循环"""
        if not self._initialized:
            await self.initialize()

        if self._running:
            return

        self._running = True
        await self._animation_engine.start()
        logger.info("[VirtualAvatar] 虚拟形象已启动")

    async def stop(self):
        """停止所有动画循环"""
        if not self._running:
            return

        self._running = False
        await self._animation_engine.stop()
        await self._lip_sync.stop()
        logger.info("[VirtualAvatar] 虚拟形象已停止")

    async def shutdown(self):
        """完全关闭并释放资源"""
        await self.stop()
        if self._vmc:
            self._vmc.close()
        self._initialized = False
        logger.info("[VirtualAvatar] 虚拟形象已关闭")

    # ============= 回调函数 =============

    async def _on_blink(self, intensity: float):
        """眨眼回调"""
        if self._vmc:
            self._vmc.set_blink(intensity)

    async def _on_breath(self, current: float, factor: float):
        """呼吸回调"""
        # 可以通过 VMC 骨骼控制实现呼吸
        if self._vmc and factor > 0:
            # 胸部微扩
            self._vmc.send_bone("UpperChest", pos=(0, current * 0.01, 0))

    async def _on_idle(self, state: dict):
        """Idle 回调"""
        if self._vmc:
            # 头部微倾
            head_tilt = state.get("head_tilt", 0)
            body_tilt = state.get("body_tilt", 0)
            if abs(head_tilt) > 0.001 or abs(body_tilt) > 0.001:
                self._vmc.send_bone(
                    "Head",
                    pos=(head_tilt * 0.01, 0, 0),
                    rot=(0, head_tilt * 0.1, body_tilt * 0.1, 1)
                )

    async def _on_saccade(self, x: float, y: float):
        """眼球微动回调"""
        if self._vmc:
            # 控制眼球骨骼
            self._vmc.send_bone("LeftEye", pos=(x * 0.001, y * 0.001, 0))
            self._vmc.send_bone("RightEye", pos=(x * 0.001, y * 0.001, 0))

    async def _on_talking(self, talking: bool):
        """说话状态回调"""
        self._is_talking = talking
        if self._vmc:
            self._vmc.set_talking(talking)
        logger.debug(f"[VirtualAvatar] 说话状态：{talking}")

    async def _on_mouth_open(self, value: float):
        """张嘴程度回调"""
        self._mouth_open = value
        if self._vmc:
            self._vmc.set_mouth_open(value)

    # ============= 公开接口 =============

    def set_expression(self, emotion: str, intensity: float = 1.0, transition: float = 0.3):
        """
        设置表情

        Args:
            emotion: 情绪名称 (happy/sad/angry/surprised/love/etc.)
            intensity: 强度 (0-1)
            transition: 过渡时间 (秒)
        """
        if self._emotion_system and self._vmc:
            self._vmc.set_expression(emotion, intensity)
            self._current_emotion = emotion
            logger.info(f"[VirtualAvatar] 设置表情：{emotion} @ {intensity:.2f}")

    async def process_emotion(self, text: str):
        """
        从文本自动处理情绪表情

        Args:
            text: AI 回复的文本
        """
        if not self.config.enable_emotion:
            return

        if self._emotion_system:
            await self._emotion_system.apply_from_text(text)

    def set_talking(self, talking: bool):
        """
        设置说话状态

        Args:
            talking: 是否正在说话
        """
        if self._animation_engine:
            self._animation_engine.set_talking(talking)

    def set_mouth_open(self, value: float):
        """
        设置张嘴程度

        Args:
            value: 张嘴程度 (0-1)
        """
        if self._lip_sync:
            self._lip_sync.set_mouth_open(value)

    async def say_text(self, text: str, emotion: str = None):
        """
        说一段文本 (自动处理口型、情绪和手势)

        Args:
            text: 要说的文本
            emotion: 情绪 (可选，自动检测如果不指定)
        """
        if not text:
            return

        # 设置说话状态
        self.set_talking(True)

        # 检测情绪
        if emotion is None and self.config.enable_emotion:
            await self.process_emotion(text)

        # 生成口型
        if self.config.enable_lip_sync and self._lip_sync:
            self._lip_sync.set_text(text)

        # 估算持续时间
        duration = len(text) * 0.1
        await asyncio.sleep(duration)

        # 结束说话
        self.set_talking(False)

    async def say_with_gesture(self, text: str, gesture: str = None):
        """
        说话并配合手势 (增强版)

        Args:
            text: 要说的文本
            gesture: 手势名称 (可选，自动根据情绪选择如果不指定)
        """
        if not text:
            return

        # 设置说话状态
        self.set_talking(True)

        # 检测情绪并应用表情+手势
        if self.config.enable_emotion and self._emotion_system:
            emotion_data = self._emotion_system.process_text(text)
            if emotion_data:
                # 应用表情
                await self._emotion_system._expression_queue.put(emotion_data)

                # 应用手势 (优先使用传入的，其次使用自动检测的)
                if gesture:
                    self._vmc.set_gesture(gesture)
                elif emotion_data.get("gestures"):
                    # 从情绪映射中获取手势
                    gesture_name, intensity = emotion_data["gestures"][0]
                    self._vmc.set_gesture(gesture_name)

        # 生成口型
        if self.config.enable_lip_sync and self._lip_sync:
            self._lip_sync.set_text(text)

        # 估算持续时间
        duration = len(text) * 0.15  # 稍长一点，给手势时间
        await asyncio.sleep(duration)

        # 结束说话，恢复手势
        self.set_talking(False)
        if self._vmc:
            self._vmc.reset_gesture()

    def reset(self):
        """重置到中性状态"""
        if self._vmc:
            self._vmc.reset_all()
        self._current_emotion = "neutral"
        self._is_talking = False
        self._mouth_open = 0.0
        logger.info("[VirtualAvatar] 已重置到中性状态")

    def get_state(self) -> dict:
        """获取当前状态"""
        anim_state = self._animation_engine.get_state() if self._animation_engine else {}
        return {
            "initialized": self._initialized,
            "running": self._running,
            "current_emotion": self._current_emotion,
            "is_talking": self._is_talking,
            "mouth_open": self._mouth_open,
            "animation": anim_state,
        }

    @property
    def vmc(self):
        """获取 VMC 客户端"""
        return self._vmc

    @property
    def animation_engine(self):
        """获取动画引擎"""
        return self._animation_engine

    @property
    def emotion_system(self):
        """获取情绪系统"""
        return self._emotion_system

    @property
    def lip_sync(self):
        """获取口型同步"""
        return self._lip_sync


# ============= 全局实例 (方便集成) =============

_avatar_instance: Optional[VirtualAvatar] = None


def get_avatar() -> Optional[VirtualAvatar]:
    """获取全局虚拟形象实例"""
    return _avatar_instance


async def create_avatar(config: Optional[AvatarConfig] = None) -> VirtualAvatar:
    """创建并初始化全局虚拟形象实例"""
    global _avatar_instance
    _avatar_instance = VirtualAvatar(config)
    await _avatar_instance.initialize()
    await _avatar_instance.start()
    return _avatar_instance


async def shutdown_avatar():
    """关闭全局虚拟形象实例"""
    global _avatar_instance
    if _avatar_instance:
        await _avatar_instance.shutdown()
        _avatar_instance = None


# ============= 使用示例 =============

async def demo():
    """演示用法"""
    print("=== 虚拟形象集成演示 ===\n")

    # 创建配置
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

        # 测试表情
        print("\n1. 测试表情序列...")
        expressions = [
            ("neutral", 1.0),
            ("happy", 0.8),
            ("excited", 1.0),
            ("surprised", 0.7),
            ("love", 0.9),
        ]
        for emo, intensity in expressions:
            avatar.set_expression(emo, intensity)
            await asyncio.sleep(2)

        # 测试文本情绪
        print("\n2. 测试文本情绪检测...")
        test_texts = [
            "哈哈，今天真是太开心了！♪",
            "呜呜呜，我好难过...",
            "什么？！居然是真的吗？！",
            "爱你哦，么么哒 💕",
        ]
        for text in test_texts:
            print(f"  文本：{text}")
            await avatar.say_text(text)
            await asyncio.sleep(1)

        # 测试口型同步
        print("\n3. 测试口型同步...")
        avatar.set_talking(True)
        await avatar.say_text("这是一个口型同步测试，请观察虚拟形象的嘴部动作。")
        avatar.set_talking(False)

        # 获取状态
        print("\n4. 当前状态:")
        state = avatar.get_state()
        for key, value in state.items():
            print(f"  {key}: {value}")

        print("\n演示完成!")

    except Exception as e:
        print(f"错误：{e}")
    finally:
        await avatar.shutdown()


if __name__ == "__main__":
    asyncio.run(demo())
