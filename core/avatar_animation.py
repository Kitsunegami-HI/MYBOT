"""
虚拟形象动画引擎
参考 Neuro-sama 项目，实现自然的 idle 动画、呼吸、眨眼、眼神追踪等

功能:
1. 自动眨眼 (随机间隔，自然的开合曲线)
2. 呼吸动画 (胸部扩张、肩膀微动)
3. Idle 摇摆 (身体自然微动)
4. 眼球微动 (Saccade，避免呆滞眼神)
5. 说话时的口型和头部动作
6. 情绪驱动的动画变化
"""

import asyncio
import math
import random
import time
from dataclasses import dataclass
from typing import Optional, Callable, Awaitable
from enum import Enum

import logging
logger = logging.getLogger(__name__)


class AnimationState(str, Enum):
    """动画状态"""
    IDLE = "idle"           # 待机
    TALKING = "talking"     # 说话中
    EXPRESSING = "expressing"  # 表达情绪
    GESTURING = "gesturing"    # 做手势
    SLEEPY = "sleepy"       # 困倦


@dataclass
class AnimationConfig:
    """动画配置"""
    # 眨眼
    blink_interval_min: float = 2.0
    blink_interval_max: float = 5.0
    blink_speed: float = 8.0

    # 呼吸
    breath_speed: float = 0.5
    breath_depth: float = 0.3
    breath_speed_talking: float = 0.8  # 说话时呼吸加快
    breath_depth_talking: float = 0.4

    # Idle
    idle_sway_amount: float = 0.02
    idle_sway_speed: float = 0.5
    idle_head_tilt_max: float = 0.1
    idle_body_tilt_max: float = 0.05

    # 眼球微动
    saccade_interval_min: float = 0.8
    saccade_interval_max: float = 2.0
    saccade_amount_x: float = 0.15
    saccade_amount_y: float = 0.1

    # 平滑
    lerp_speed: float = 3.0
    expression_transition: float = 0.3


class AvatarAnimationEngine:
    """
    虚拟形象动画引擎
    提供自然的动画效果，让虚拟形象更生动
    """

    def __init__(
        self,
        config: Optional[AnimationConfig] = None,
        on_blink: Optional[Callable[[float], Awaitable[None]]] = None,
        on_breath: Optional[Callable[[float, float], Awaitable[None]]] = None,
        on_idle: Optional[Callable[[dict], Awaitable[None]]] = None,
        on_saccade: Optional[Callable[[float, float], Awaitable[None]]] = None,
        on_talking: Optional[Callable[[bool], Awaitable[None]]] = None,
    ):
        self.config = config or AnimationConfig()
        self.state = AnimationState.IDLE

        # 回调函数
        self.on_blink = on_blink
        self.on_breath = on_breath
        self.on_idle = on_idle
        self.on_saccade = on_saccade
        self.on_talking = on_talking

        # 眨眼状态
        self._is_blinking = False
        self._blink_phase = 0.0
        self._blink_intensity = 0.0
        self._next_blink_time = time.time() + random.uniform(
            self.config.blink_interval_min,
            self.config.blink_interval_max
        )

        # 呼吸状态
        self._breath_phase = 0.0
        self._breath_current = 0.0

        # Idle 状态
        self._idle_sway_phase = 0.0
        self._idle_head_tilt = 0.0
        self._idle_body_tilt = 0.0

        # 眼球微动状态
        self._saccade_x = 0.0
        self._saccade_y = 0.0
        self._last_saccade_time = 0.0
        self._current_saccade_interval = random.uniform(
            self.config.saccade_interval_min,
            self.config.saccade_interval_max
        )

        # 说话状态
        self._is_talking = False
        self._mouth_open = 0.0
        self._head_motion_x = 0.0
        self._head_motion_y = 0.0

        # 运行标志
        self._running = False
        self._task: Optional[asyncio.Task] = None

        logger.info("[AvatarAnimation] 动画引擎初始化完成")

    async def start(self):
        """启动动画循环"""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._animation_loop())
        logger.info("[AvatarAnimation] 动画循环已启动")

    async def stop(self):
        """停止动画循环"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("[AvatarAnimation] 动画循环已停止")

    async def _animation_loop(self):
        """主动画循环"""
        last_time = time.time()

        while self._running:
            try:
                current_time = time.time()
                delta = current_time - last_time
                last_time = current_time

                # 更新所有动画
                await self._update(delta, current_time)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[AvatarAnimation] 动画更新错误：{e}")

            # 控制帧率 (~60fps)
            await asyncio.sleep(1/60)

    async def _update(self, delta: float, current_time: float):
        """更新所有动画状态"""
        # 1. 更新眨眼
        await self._update_blink(delta, current_time)

        # 2. 更新呼吸
        await self._update_breath(delta, current_time)

        # 3. 更新 Idle
        await self._update_idle(delta, current_time)

        # 4. 更新眼球微动
        await self._update_saccade(delta, current_time)

        # 5. 更新说话动作
        if self._is_talking:
            await self._update_talking(delta, current_time)

    async def _update_blink(self, delta: float, current_time: float):
        """更新眨眼"""
        if self._is_blinking:
            # 眨眼进行中
            self._blink_phase += delta * self.config.blink_speed
            if self._blink_phase >= 1.0:
                self._is_blinking = False
                self._blink_phase = 0.0
                self._blink_intensity = 0.0
                # 设置下次眨眼时间
                self._next_blink_time = current_time + random.uniform(
                    self.config.blink_interval_min,
                    self.config.blink_interval_max
                )
            else:
                # 自然的眨眼曲线：快速闭合，缓慢睁开
                if self._blink_phase < 0.3:
                    # 闭合阶段
                    self._blink_intensity = self._blink_phase / 0.3
                else:
                    # 睁开阶段
                    self._blink_intensity = 1.0 - (self._blink_phase - 0.3) / 0.7

            # 调用回调
            if self.on_blink:
                await self.on_blink(self._blink_intensity)

        else:
            # 检查是否需要眨眼
            if current_time >= self._next_blink_time:
                self._is_blinking = True
                self._blink_phase = 0.0

    async def _update_breath(self, delta: float, current_time: float):
        """更新呼吸"""
        # 根据状态调整呼吸参数
        speed = self.config.breath_speed_talking if self._is_talking else self.config.breath_speed
        depth = self.config.breath_depth_talking if self._is_talking else self.config.breath_depth

        # 更新相位
        self._breath_phase += delta * speed * math.pi * 2
        if self._breath_phase > math.pi * 2:
            self._breath_phase -= math.pi * 2

        # 计算当前呼吸幅度 (正弦波)
        breath_factor = math.sin(self._breath_phase) * 0.5 + 0.5
        self._breath_current = breath_factor * depth

        # 调用回调
        if self.on_breath:
            await self.on_breath(self._breath_current, breath_factor)

    async def _update_idle(self, delta: float, current_time: float):
        """更新 Idle 动画"""
        # 身体摇摆
        self._idle_sway_phase += delta * self.config.idle_sway_speed
        sway_sin = math.sin(self._idle_sway_phase) * self.config.idle_sway_amount
        sway_cos = math.cos(self._idle_sway_phase * 0.7) * self.config.idle_sway_amount

        # 平滑头部倾斜
        target_head_tilt = sway_sin * self.config.idle_head_tilt_max
        self._idle_head_tilt = self._lerp(self._idle_head_tilt, target_head_tilt, delta * self.config.lerp_speed)

        # 平滑身体倾斜
        target_body_tilt = sway_cos * self.config.idle_body_tilt_max
        self._idle_body_tilt = self._lerp(self._idle_body_tilt, target_body_tilt, delta * self.config.lerp_speed)

        # 调用回调
        if self.on_idle:
            await self.on_idle({
                "head_tilt": self._idle_head_tilt,
                "body_tilt": self._idle_body_tilt,
                "sway_phase": self._idle_sway_phase,
            })

    async def _update_saccade(self, delta: float, current_time: float):
        """更新眼球微动"""
        # 检查是否需要改变微动目标
        if current_time - self._last_saccade_time > self._current_saccade_interval:
            self._last_saccade_time = current_time
            self._current_saccade_interval = random.uniform(
                self.config.saccade_interval_min,
                self.config.saccade_interval_max
            )

            # 随机微动目标
            target_x = random.uniform(-self.config.saccade_amount_x, self.config.saccade_amount_x)
            target_y = random.uniform(-self.config.saccade_amount_y, self.config.saccade_amount_y)

            # 平滑过渡
            self._saccade_x = self._lerp(self._saccade_x, target_x, 0.3)
            self._saccade_y = self._lerp(self._saccade_y, target_y, 0.3)

            # 调用回调
            if self.on_saccade:
                await self.on_saccade(self._saccade_x, self._saccade_y)

    async def _update_talking(self, delta: float, current_time: float):
        """更新说话动作"""
        # 说话时头部微动
        target_head_x = math.sin(time.time() * 2) * 0.05
        target_head_y = math.cos(time.time() * 1.5) * 0.03

        self._head_motion_x = self._lerp(self._head_motion_x, target_head_x, delta * 2)
        self._head_motion_y = self._lerp(self._head_motion_y, target_head_y, delta * 2)

    def _lerp(self, a: float, b: float, t: float) -> float:
        """线性插值"""
        t = max(0.0, min(1.0, t))
        return a + (b - a) * t

    # ============= 公开接口 =============

    def set_state(self, state: AnimationState):
        """设置动画状态"""
        old_state = self.state
        self.state = state

        if state != old_state:
            logger.info(f"[AvatarAnimation] 状态变更：{old_state} -> {state}")

            # 状态变更时的特殊处理
            if state == AnimationState.TALKING and old_state != AnimationState.TALKING:
                self._is_talking = True
                if self.on_talking:
                    asyncio.create_task(self.on_talking(True))
            elif state != AnimationState.TALKING and old_state == AnimationState.TALKING:
                self._is_talking = False
                if self.on_talking:
                    asyncio.create_task(self.on_talking(False))

    def set_talking(self, talking: bool):
        """设置说话状态"""
        if talking:
            self.set_state(AnimationState.TALKING)
        else:
            self.set_state(AnimationState.IDLE)

    def set_mouth_open(self, value: float):
        """设置张嘴程度 (0-1)"""
        self._mouth_open = max(0.0, min(1.0, value))

    def force_blink(self):
        """强制眨眼"""
        self._is_blinking = True
        self._blink_phase = 0.0

    def set_blink_interval(self, min_sec: float, max_sec: float):
        """设置眨眼间隔"""
        self.config.blink_interval_min = min_sec
        self.config.blink_interval_max = max_sec
        self._next_blink_time = time.time() + random.uniform(min_sec, max_sec)

    def set_breath_params(self, speed: float = None, depth: float = None):
        """设置呼吸参数"""
        if speed is not None:
            self.config.breath_speed = speed
            self.config.breath_speed_talking = speed * 1.6
        if depth is not None:
            self.config.breath_depth = depth
            self.config.breath_depth_talking = depth * 1.3

    def set_idle_params(self, sway_amount: float = None, sway_speed: float = None):
        """设置 Idle 参数"""
        if sway_amount is not None:
            self.config.idle_sway_amount = sway_amount
        if sway_speed is not None:
            self.config.idle_sway_speed = sway_speed

    def get_state(self) -> dict:
        """获取当前状态"""
        return {
            "state": self.state.value,
            "is_blinking": self._is_blinking,
            "blink_intensity": self._blink_intensity,
            "breath_current": self._breath_current,
            "head_tilt": self._idle_head_tilt,
            "body_tilt": self._idle_body_tilt,
            "saccade_x": self._saccade_x,
            "saccade_y": self._saccade_y,
            "is_talking": self._is_talking,
            "mouth_open": self._mouth_open,
        }


@dataclass
class EmotionDrivenAnimation:
    """
    情绪驱动的动画
    根据当前情绪自动调整动画参数
    """

    # 各情绪对应的动画参数
    EMOTION_PARAMS = {
        "neutral": {
            "blink_interval": (2.5, 5.0),
            "breath_speed": 0.5,
            "breath_depth": 0.3,
            "sway_amount": 0.02,
        },
        "happy": {
            "blink_interval": (2.0, 4.0),
            "breath_speed": 0.7,
            "breath_depth": 0.4,
            "sway_amount": 0.03,
        },
        "excited": {
            "blink_interval": (1.0, 2.5),
            "breath_speed": 1.0,
            "breath_depth": 0.5,
            "sway_amount": 0.05,
        },
        "sad": {
            "blink_interval": (4.0, 7.0),
            "breath_speed": 0.3,
            "breath_depth": 0.2,
            "sway_amount": 0.01,
        },
        "angry": {
            "blink_interval": (1.5, 3.0),
            "breath_speed": 0.9,
            "breath_depth": 0.4,
            "sway_amount": 0.02,
        },
        "surprised": {
            "blink_interval": (0.5, 1.5),
            "breath_speed": 1.2,
            "breath_depth": 0.6,
            "sway_amount": 0.02,
        },
        "sleepy": {
            "blink_interval": (5.0, 10.0),
            "breath_speed": 0.2,
            "breath_depth": 0.3,
            "sway_amount": 0.01,
        },
        "love": {
            "blink_interval": (2.0, 4.0),
            "breath_speed": 0.6,
            "breath_depth": 0.4,
            "sway_amount": 0.03,
        },
    }

    def apply_to(self, engine: AvatarAnimationEngine, emotion: str):
        """将情绪参数应用到动画引擎"""
        params = self.EMOTION_PARAMS.get(emotion, self.EMOTION_PARAMS["neutral"])

        engine.set_blink_interval(*params["blink_interval"])
        engine.set_breath_params(
            speed=params["breath_speed"],
            depth=params["breath_depth"]
        )
        engine.set_idle_params(
            sway_amount=params["sway_amount"]
        )

        logger.info(f"[EmotionAnimation] 应用情绪 '{emotion}' 的动画参数")


# ============= 使用示例 =============

async def demo():
    """演示用法"""

    # 定义回调
    async def on_blink(intensity):
        print(f"[回调] 眨眼：{intensity:.2f}")

    async def on_breath(current, factor):
        print(f"[回调] 呼吸：{current:.2f}, factor={factor:.2f}")

    async def on_idle(state):
        print(f"[回调] Idle: head={state['head_tilt']:.3f}, body={state['body_tilt']:.3f}")

    async def on_saccade(x, y):
        print(f"[回调] 眼球微动：x={x:.3f}, y={y:.3f}")

    async def on_talking(talking):
        print(f"[回调] 说话：{talking}")

    # 创建引擎
    engine = AvatarAnimationEngine(
        on_blink=on_blink,
        on_breath=on_breath,
        on_idle=on_idle,
        on_saccade=on_saccade,
        on_talking=on_talking
    )

    # 启动
    await engine.start()

    # 运行演示
    print("=== Idle 状态演示 (5 秒) ===")
    await asyncio.sleep(5)

    print("\n=== 说话状态演示 (5 秒) ===")
    engine.set_talking(True)
    engine.set_mouth_open(0.5)
    await asyncio.sleep(5)

    print("\n=== 情绪变更演示 ===")
    emotion_anim = EmotionDrivenAnimation()

    for emotion in ["happy", "excited", "sad", "surprised", "love"]:
        print(f"\n应用情绪：{emotion}")
        emotion_anim.apply_to(engine, emotion)
        await asyncio.sleep(3)

    # 停止
    await engine.stop()
    print("\n演示完成!")


if __name__ == "__main__":
    asyncio.run(demo())
