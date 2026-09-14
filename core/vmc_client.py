"""
增强版 VMC 虚拟形象客户端
参考 Neuro-sama 项目，实现更生动、自然的虚拟形象控制

核心功能:
1. 丰富的表情系统 (50+ 预定义表情)
2. 自然的眨眼和眼神追踪
3. 呼吸和 idle 动画
4. 口型同步 (多种口型混合)
5. 身体微动和姿态
6. 情绪驱动的表情过渡
7. 平滑插值系统
"""

import socket
import struct
import threading
import time
import math
import random
import logging
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import asyncio

logger = logging.getLogger(__name__)


# ============= 表情定义 =============

class EmotionType(str, Enum):
    """基础情绪类型"""
    NEUTRAL = "neutral"      # 平静
    HAPPY = "happy"          # 开心
    EXCITED = "excited"      # 兴奋
    ANGRY = "angry"          # 生气
    SAD = "sad"              # 难过
    SURPRISED = "surprised"  # 惊讶
    CONFUSED = "confused"    # 困惑
    DISGUSTED = "disgusted"  # 厌恶
    FEARFUL = "fearful"      # 害怕
    EMBARRASSED = "embarrassed"  # 害羞
    PROUD = "proud"          # 得意
    SLEEPY = "sleepy"        # 困倦
    PLAYFUL = "playful"      # 调皮
    LOVE = "love"            # 爱意
    DETERMINED = "determined"  # 决心


# 完整的表情别名映射 (兼容 VRM0.x/1.0 和各种模型)
EXPRESSIONS: Dict[str, List[str]] = {
    # 基础表情
    "neutral":   ["neutral", "Neutral", "calm", "Calm"],
    "happy":     ["happy", "Happy", "Joy", "joy", "smile", "Smile"],
    "angry":     ["angry", "Angry", "mad", "Mad"],
    "sad":       ["sad", "Sad", "Sorrow", "sorrow", "cry", "Cry"],
    "surprised": ["surprised", "Surprised", "shock", "Shock", "wow", "Wow"],
    "relaxed":   ["relaxed", "Relaxed", "Fun", "fun", "放松", "开心"],

    # 扩展表情
    "excited":   ["excited", "Excited", "兴奋", "激动"],
    "confused":  ["confused", "Confused", "困惑", "疑问"],
    "disgusted": ["disgusted", "Disgusted", "厌恶", "讨厌"],
    "fearful":   ["fearful", "Fearful", "害怕", "恐惧"],
    "embarrassed": ["embarrassed", "Embarrassed", "害羞", "脸红", "blush", "Blush"],
    "proud":     ["proud", "Proud", "得意", "傲慢"],
    "sleepy":    ["sleepy", "Sleepy", "困倦", "瞌睡"],
    "playful":   ["playful", "Playful", "调皮", "恶作剧"],
    "love":      ["love", "Love", "爱意", "爱心", "heart"],
    "determined": ["determined", "Determined", "决心", "认真"],
}

# 口型/视素 (更丰富的口型支持)
VISEMES: Dict[str, List[str]] = {
    "aa": ["aa", "A", "あ", "ア"],           # 啊
    "ih": ["ih", "I", "い", "イ"],           # 咿
    "ou": ["ou", "U", "う", "ウ"],           # 呜
    "ee": ["ee", "E", "え", "エ"],           # 诶
    "oh": ["oh", "O", "お", "オ"],           # 哦
    "nn": ["nn", "N", "ん", "ン"],           # 嗯 (鼻音)
    "pa": ["pa", "P", "B"],                   # 双唇音
    "fu": ["fu", "F", "V"],                   # 唇齿音
    "ka": ["ka", "K", "G"],                   # 软腭音
    "sa": ["sa", "S", "Z"],                   # 齿龈音
    "rest": ["rest", "R"],                    # 休息/闭合
}

# 眨眼类型
BLINKS: Dict[str, List[str]] = {
    "blink":       ["blink", "Blink", "眨眼"],
    "blinkLeft":   ["blinkLeft", "Blink_L", "左眨眼"],
    "blinkRight":  ["blinkRight", "Blink_R", "右眨眼"],
    "blinkSmall":  ["blinkSmall", "小眨眼"],  # 微眨眼
    "wink":        ["wink", "Wink", " wink"],  # 单眼眨眼
}

# 特殊表情/效果
SPECIAL_EFFECTS: Dict[str, List[str]] = {
    "sparkle":  ["sparkle", "眼睛闪闪", "星星眼"],
    "sweat":    ["sweat", "Sweat", "汗", "冷汗"],
    "angry_mark": ["angry_mark", "青筋", "愤怒标记"],
    "sleepy":   ["zzz", "睡眠", "困"],
    "music":    ["music", "音符", "开心音符"],
    "heart":    ["heart", "爱心", "爱心眼"],
    "dizzy":    ["dizzy", "晕", "圈圈眼"],
}


# ============= 数据结构 =============

@dataclass
class ExpressionState:
    """表情状态"""
    name: str = "neutral"
    intensity: float = 0.0
    target_intensity: float = 0.0
    transition_time: float = 0.0  # 过渡时间 (秒)
    start_time: float = 0.0  # 开始时间


@dataclass
class VisemeState:
    """口型状态"""
    name: str = "aa"
    intensity: float = 0.0
    decay: float = 0.1  # 衰减速度


@dataclass
class BlinkState:
    """眨眼状态"""
    is_blinking: bool = False
    blink_intensity: float = 0.0
    blink_phase: float = 0.0  # 眨眼相位 0-1
    next_blink_time: float = 0.0
    blink_interval: Tuple[float, float] = (2.0, 5.0)  # 眨眼间隔范围


@dataclass
class BreathState:
    """呼吸状态"""
    phase: float = 0.0
    speed: float = 0.5  # 呼吸速度
    depth: float = 0.3  # 呼吸深度
    chest_expansion: float = 0.0
    shoulder_movement: float = 0.0


@dataclass
class IdleState:
    """Idle 动画状态"""
    sway_phase: float = 0.0
    sway_amount: float = 0.02  # 摇摆幅度
    head_tilt: float = 0.0
    body_tilt: float = 0.0
    eye_saccade_x: float = 0.0
    eye_saccade_y: float = 0.0
    last_saccade_time: float = 0.0
    saccade_interval: float = 1.0  # 眼球微动间隔


@dataclass
class BodyState:
    """身体姿态状态"""
    head_x: float = 0.0
    head_y: float = 0.0
    head_z: float = 0.0
    head_rot_x: float = 0.0
    head_rot_y: float = 0.0
    head_rot_z: float = 0.0
    chest_x: float = 0.0
    chest_y: float = 0.0
    chest_z: float = 0.0
    spine_rotation: float = 0.0


@dataclass
class ArmState:
    """手臂状态"""
    # 左臂
    left_shoulder_x: float = 0.0
    left_shoulder_y: float = 0.0
    left_shoulder_z: float = 0.0
    left_elbow: float = 0.0
    left_wrist: float = 0.0

    # 右臂
    right_shoulder_x: float = 0.0
    right_shoulder_y: float = 0.0
    right_shoulder_z: float = 0.0
    right_elbow: float = 0.0
    right_wrist: float = 0.0

    # 当前手势
    current_gesture: str = "neutral"
    gesture_phase: float = 0.0


# ============= 手势定义 =============

GESTURES: Dict[str, Dict[str, Tuple[float, ...]]] = {
    # 基础姿势
    "neutral": {
        "left_shoulder": (0.0, 0.0, 0.0),
        "left_elbow": (0.0,),
        "right_shoulder": (0.0, 0.0, 0.0),
        "right_elbow": (0.0,),
    },
    # 挥手
    "wave_left": {
        "left_shoulder": (0.3, 0.8, 0.0),  # 举起左手
        "left_elbow": (0.5,),
        "right_shoulder": (0.0, 0.0, 0.0),
        "right_elbow": (0.0,),
    },
    "wave_right": {
        "left_shoulder": (0.0, 0.0, 0.0),
        "left_elbow": (0.0,),
        "right_shoulder": (-0.3, 0.8, 0.0),  # 举起右手
        "right_elbow": (0.5,),
    },
    "wave_both": {
        "left_shoulder": (0.3, 0.8, 0.0),
        "left_elbow": (0.5,),
        "right_shoulder": (-0.3, 0.8, 0.0),
        "right_elbow": (0.5,),
    },
    # 双手叉腰
    "hands_on_hips": {
        "left_shoulder": (0.2, -0.3, 0.0),
        "left_elbow": (1.0,),
        "right_shoulder": (-0.2, -0.3, 0.0),
        "right_elbow": (1.0,),
    },
    # 双手合十
    "pray": {
        "left_shoulder": (0.1, 0.3, 0.0),
        "left_elbow": (0.8,),
        "right_shoulder": (-0.1, 0.3, 0.0),
        "right_elbow": (0.8,),
    },
    # 举手提问
    "raise_hand": {
        "left_shoulder": (0.0, 0.0, 0.0),
        "left_elbow": (0.0,),
        "right_shoulder": (-0.3, 1.0, 0.0),
        "right_elbow": (0.2,),
    },
    # 指向
    "point_left": {
        "left_shoulder": (0.3, 0.3, 0.0),
        "left_elbow": (0.3,),
        "right_shoulder": (0.0, 0.0, 0.0),
        "right_elbow": (0.0,),
    },
    "point_right": {
        "left_shoulder": (0.0, 0.0, 0.0),
        "left_elbow": (0.0,),
        "right_shoulder": (-0.3, 0.3, 0.0),
        "right_elbow": (0.3,),
    },
    # 交叉手臂
    "arms_crossed": {
        "left_shoulder": (0.15, -0.2, 0.0),
        "left_elbow": (1.0,),
        "right_shoulder": (-0.15, -0.2, 0.0),
        "right_elbow": (1.0,),
    },
    # 跳舞动作
    "dance_up_left": {
        "left_shoulder": (0.3, 1.0, 0.0),
        "left_elbow": (0.3,),
        "right_shoulder": (-0.1, -0.3, 0.0),
        "right_elbow": (0.8,),
    },
    "dance_up_right": {
        "left_shoulder": (0.1, -0.3, 0.0),
        "left_elbow": (0.8,),
        "right_shoulder": (-0.3, 1.0, 0.0),
        "right_elbow": (0.3,),
    },
    # 比心
    "heart_left": {
        "left_shoulder": (0.15, 0.4, 0.0),
        "left_elbow": (0.9,),
        "right_shoulder": (0.0, 0.0, 0.0),
        "right_elbow": (0.0,),
    },
    "heart_both": {
        "left_shoulder": (0.15, 0.4, 0.0),
        "left_elbow": (0.9,),
        "right_shoulder": (-0.15, 0.4, 0.0),
        "right_elbow": (0.9,),
    },
}


# ============= 工具函数 =============

def _osc_string(s: str) -> bytes:
    """OSC 字符串编码"""
    data = s.encode("utf-8") + b"\x00"
    pad = (4 - (len(data) % 4)) % 4
    return data + (b"\x00" * pad)


def _osc_message(address: str, *args) -> bytes:
    """编码单条 OSC 消息"""
    type_tags = ","
    payload = b""
    for a in args:
        if isinstance(a, (float, int)):
            type_tags += "f"
            payload += struct.pack(">f", float(a))
        elif isinstance(a, str):
            type_tags += "s"
            payload += _osc_string(a)
        else:
            raise TypeError(f"不支持的 OSC 参数类型：{type(a)}")
    return _osc_string(address) + _osc_string(type_tags) + payload


def _osc_bundle(*messages: bytes) -> bytes:
    """打包 OSC bundle"""
    out = b"#bundle\x00" + struct.pack(">Q", 1)  # 立即执行
    for m in messages:
        out += struct.pack(">i", len(m)) + m
    return out


def lerp(a: float, b: float, t: float) -> float:
    """线性插值"""
    return a + (b - a) * max(0.0, min(1.0, t))


def smoothstep(a: float, b: float, t: float) -> float:
    """平滑插值"""
    t = max(0.0, min(1.0, t))
    t = t * t * (3 - 2 * t)
    return a + (b - a) * t


def clamp(value: float, min_val: float, max_val: float) -> float:
    """限制值范围"""
    return max(min_val, min(max_val, value))


# ============= 增强版 VMC 客户端 =============

class EnhancedVMCClient:
    """
    增强版 VMC 客户端
    参考 Neuro-sama 项目，实现更生动自然的虚拟形象控制
    """

    def __init__(
        self,
        ip: str = "127.0.0.1",
        port: int = 39539,
        stream_hz: float = 60.0,  # 更高的刷新率
        enable_idle: bool = True,
        enable_breathing: bool = True,
        enable_blink: bool = True,
        enable_saccade: bool = True,
    ):
        self.ip = ip
        self.port = port
        self.stream_hz = stream_hz

        # 功能开关
        self.enable_idle = enable_idle
        self.enable_breathing = enable_breathing
        self.enable_blink = enable_blink
        self.enable_saccade = enable_saccade

        # OSC Socket
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        # 状态管理
        self.state: Dict[str, float] = {}
        self._init_blendshapes()

        # 动画状态
        self.expression_state = ExpressionState()
        self.viseme_state = VisemeState()
        self.blink_state = BlinkState()
        self.breath_state = BreathState()
        self.idle_state = IdleState()
        self.body_state = BodyState()
        self.arm_state = ArmState()  # 新增：手臂状态

        # 情绪历史 (用于平滑过渡)
        self.emotion_history: List[EmotionType] = []
        self.max_emotion_history = 5

        # 口型队列 (用于平滑口型)
        self.viseme_queue: List[Tuple[str, float]] = []  # (viseme, timestamp)
        self.viseme_duration = 0.15  # 口型持续时间

        # 线程同步
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._stream_thread: Optional[threading.Thread] = None

        # 额外特性
        self._talking = False  # 是否在说话
        self._emotion_intensity = 1.0  # 情绪强度
        self._custom_blendshapes: Dict[str, float] = {}  # 自定义形态键
        self._arm_animations_enabled = True  # 手臂动画开关

        # 初始化
        self._reset_to_neutral()
        self._start_stream()

        print(f"[EnhancedVMC] 已连接到 {ip}:{port} @ {stream_hz}Hz")
        print(f"[EnhancedVMC] 功能：idle={enable_idle}, breathing={enable_breathing}, blink={enable_blink}, saccade={enable_saccade}")

    def _init_blendshapes(self):
        """初始化所有 BlendShape"""
        # 表情
        for group in EXPRESSIONS.values():
            for alias in group:
                if alias not in self.state:
                    self.state[alias] = 0.0

        # 口型
        for group in VISEMES.values():
            for alias in group:
                if alias not in self.state:
                    self.state[alias] = 0.0

        # 眨眼
        for group in BLINKS.values():
            for alias in group:
                if alias not in self.state:
                    self.state[alias] = 0.0

        # 特殊效果
        for group in SPECIAL_EFFECTS.values():
            for alias in group:
                if alias not in self.state:
                    self.state[alias] = 0.0

        # 设置中性表情为默认
        for alias in EXPRESSIONS.get("neutral", []):
            self.state[alias] = 1.0

    def _reset_to_neutral(self):
        """重置到中性状态"""
        with self._lock:
            for key in self.state:
                self.state[key] = 0.0
            for alias in EXPRESSIONS.get("neutral", []):
                self.state[alias] = 1.0

        # 重置动画状态
        self.expression_state = ExpressionState(name="neutral", intensity=1.0, target_intensity=1.0)
        self.viseme_state = VisemeState()
        self.blink_state = BlinkState()
        self.blink_state.next_blink_time = time.time() + random.uniform(0.5, 2.0)
        self.breath_state = BreathState()
        self.idle_state = IdleState()
        self.body_state = BodyState()

        self._flush()

    def _start_stream(self):
        """启动流式发送线程"""
        if self._stream_thread and self._stream_thread.is_alive():
            return
        self._stop_event.clear()
        self._stream_thread = threading.Thread(
            target=self._stream_loop,
            daemon=True,
            name="EnhancedVMCStream"
        )
        self._stream_thread.start()

    def _stream_loop(self):
        """主循环：持续发送状态"""
        interval = 1.0 / max(1.0, self.stream_hz)
        last_time = time.time()

        while not self._stop_event.is_set():
            current_time = time.time()
            delta = current_time - last_time
            last_time = current_time

            try:
                self._update(delta, current_time)
                self._flush()
            except Exception as e:
                print(f"[EnhancedVMC] 更新错误：{e}")

            # 精确休眠
            elapsed = time.time() - current_time
            sleep_time = max(0, interval - elapsed)
            if sleep_time > 0:
                self._stop_event.wait(sleep_time)

    def _update(self, delta: float, current_time: float):
        """更新所有动画状态"""
        with self._lock:
            # 1. 更新表情过渡
            self._update_expression(delta)

            # 2. 更新口型
            self._update_viseme(delta, current_time)

            # 3. 更新眨眼
            if self.enable_blink:
                self._update_blink(delta, current_time)

            # 4. 更新呼吸
            if self.enable_breathing:
                self._update_breath(delta, current_time)

            # 5. 更新 idle 动画
            if self.enable_idle:
                self._update_idle(delta, current_time)

            # 6. 更新眼球微动
            if self.enable_saccade:
                self._update_saccade(delta, current_time)

            # 7. 更新自定义形态键
            self._update_custom_blendshapes(delta)

            # 8. 更新手臂动画 (新增)
            if self._arm_animations_enabled:
                self._update_arm(delta, current_time)

    def _update_expression(self, delta: float):
        """更新表情过渡"""
        state = self.expression_state
        if state.intensity != state.target_intensity:
            # 平滑过渡
            transition_speed = 5.0 * delta  # 过渡速度
            if state.target_intensity > state.intensity:
                state.intensity = min(state.intensity + transition_speed, state.target_intensity)
            else:
                state.intensity = max(state.intensity - transition_speed, state.target_intensity)

        # 检查表情持续时间，超过时间后自动淡出
        current_time = time.time()
        if state.start_time > 0 and current_time - state.start_time > 3.0:  # 3 秒后自动淡出
            # 逐渐恢复到中性表情
            if state.target_intensity > 0:
                state.target_intensity = max(0, state.target_intensity - delta * 0.3)
                state.intensity = max(0, state.intensity - delta * 0.3)
                if state.target_intensity <= 0.05:
                    state.name = "neutral"
                    state.target_intensity = 1.0
                    state.start_time = 0  # 重置计时器

        # 应用表情 - 先清零所有表情，再应用当前表情
        # 避免多个表情同时作用导致模型变形
        for logical, aliases in EXPRESSIONS.items():
            value = state.intensity if logical == state.name else 0.0
            for alias in aliases:
                if alias in self.state:
                    self.state[alias] = value

    def _update_viseme(self, delta: float, current_time: float):
        """更新口型"""
        # 检查口型队列
        while self.viseme_queue and self.viseme_queue[0][1] + self.viseme_duration < current_time:
            self.viseme_queue.pop(0)

        # 应用当前口型
        viseme_state = self.viseme_state
        if viseme_state.name and self._talking:
            # 只有在说话时才应用口型
            if viseme_state.name in VISEMES:
                for alias in VISEMES[viseme_state.name]:
                    if alias in self.state:
                        self.state[alias] = viseme_state.intensity
        else:
            # 不说话时，口型逐渐闭合
            if viseme_state.intensity > 0:
                viseme_state.intensity = max(0, viseme_state.intensity - delta * 2.0)
                # 清除所有口型
                for group in VISEMES.values():
                    for alias in group:
                        if alias in self.state:
                            self.state[alias] = 0.0

    def _update_blink(self, delta: float, current_time: float):
        """更新眨眼"""
        state = self.blink_state

        if state.is_blinking:
            # 眨眼进行中
            state.blink_phase += delta * 8.0  # 眨眼速度
            if state.blink_phase >= 1.0:
                state.is_blinking = False
                state.blink_phase = 0.0
                state.blink_intensity = 0.0
                # 设置下次眨眼时间
                state.next_blink_time = current_time + random.uniform(*state.blink_interval)
            else:
                # 眨眼曲线：快速闭合，缓慢睁开
                if state.blink_phase < 0.3:
                    state.blink_intensity = state.blink_phase / 0.3  # 闭合
                else:
                    state.blink_intensity = 1.0 - (state.blink_phase - 0.3) / 0.7  # 睁开
        else:
            # 检查是否需要眨眼
            if current_time >= state.next_blink_time:
                state.is_blinking = True
                state.blink_phase = 0.0

        # 应用眨眼 - 只应用到眨眼相关的形态键，不影响其他表情
        if state.blink_intensity > 0:
            for logical, aliases in BLINKS.items():
                value = state.blink_intensity if logical == "blink" else 0.0
                for alias in aliases:
                    if alias in self.state and alias not in EXPRESSIONS.get("neutral", []):
                        self.state[alias] = value

    def _update_breath(self, delta: float, current_time: float):
        """更新呼吸动画"""
        state = self.breath_state

        # 呼吸相位
        state.phase += delta * state.speed * math.pi * 2
        if state.phase > math.pi * 2:
            state.phase -= math.pi * 2

        # 计算呼吸幅度 (正弦波)
        breath_factor = math.sin(state.phase) * 0.5 + 0.5  # 0-1

        # 胸部扩张
        state.chest_expansion = breath_factor * state.depth * 0.3

        # 肩膀微动
        state.shoulder_movement = math.sin(state.phase * 2) * state.depth * 0.1

        # 应用到骨骼
        self._update_bone_from_breath()

    def _update_idle(self, delta: float, current_time: float):
        """更新 idle 动画"""
        state = self.idle_state

        # 身体摇摆
        state.sway_phase += delta * 0.5
        sway_sin = math.sin(state.sway_phase) * state.sway_amount
        sway_cos = math.cos(state.sway_phase * 0.7) * state.sway_amount

        # 头部微倾
        state.head_tilt = lerp(state.head_tilt, sway_sin * 0.3, delta * 2)

        # 身体倾斜
        state.body_tilt = lerp(state.body_tilt, sway_cos * 0.2, delta * 2)

        # 应用到骨骼
        self._update_bone_from_idle()

    def _update_saccade(self, delta: float, current_time: float):
        """更新眼球微动"""
        state = self.idle_state

        # 定期改变眼球位置
        if current_time - state.last_saccade_time > state.saccade_interval:
            state.last_saccade_time = current_time
            state.saccade_interval = random.uniform(0.8, 2.0)

            # 随机微动目标
            target_x = random.uniform(-0.15, 0.15)
            target_y = random.uniform(-0.1, 0.1)

            # 平滑过渡
            state.eye_saccade_x = lerp(state.eye_saccade_x, target_x, 0.3)
            state.eye_saccade_y = lerp(state.eye_saccade_y, target_y, 0.3)

    def _update_custom_blendshapes(self, delta: float):
        """更新自定义形态键"""
        for key, value in self._custom_blendshapes.items():
            if key in self.state:
                self.state[key] = value

    def _update_arm(self, delta: float, current_time: float):
        """更新手臂动画"""
        state = self.arm_state

        # 检查手势持续时间，超过时间后自动恢复中性
        if state.current_gesture != "neutral" and state.current_gesture in GESTURES:
            # 如果手势持续超过 3 秒，自动淡出到中性
            if not hasattr(state, 'gesture_start_time'):
                state.gesture_start_time = current_time

            if current_time - state.gesture_start_time > 3.0:
                # 逐渐恢复到中性姿势
                neutral_pose = GESTURES["neutral"]
                lerp_factor = 2.0 * delta  # 恢复速度

                # 左臂恢复到中性
                if "left_shoulder" in neutral_pose:
                    target = neutral_pose["left_shoulder"]
                    state.left_shoulder_x = lerp(state.left_shoulder_x, target[0], lerp_factor)
                    state.left_shoulder_y = lerp(state.left_shoulder_y, target[1], lerp_factor)
                    state.left_shoulder_z = lerp(state.left_shoulder_z, target[2] if len(target) > 2 else 0, lerp_factor)
                if "left_elbow" in neutral_pose:
                    state.left_elbow = lerp(state.left_elbow, neutral_pose["left_elbow"][0], lerp_factor)

                # 右臂恢复到中性
                if "right_shoulder" in neutral_pose:
                    target = neutral_pose["right_shoulder"]
                    state.right_shoulder_x = lerp(state.right_shoulder_x, target[0], lerp_factor)
                    state.right_shoulder_y = lerp(state.right_shoulder_y, target[1], lerp_factor)
                    state.right_shoulder_z = lerp(state.right_shoulder_z, target[2] if len(target) > 2 else 0, lerp_factor)
                if "right_elbow" in neutral_pose:
                    state.right_elbow = lerp(state.right_elbow, neutral_pose["right_elbow"][0], lerp_factor)

                # 检查是否已完全恢复
                if (abs(state.left_shoulder_x) < 0.01 and abs(state.left_shoulder_y) < 0.01 and
                    abs(state.left_elbow) < 0.01 and abs(state.right_shoulder_x) < 0.01 and
                    abs(state.right_shoulder_y) < 0.01 and abs(state.right_elbow) < 0.01):
                    state.current_gesture = "neutral"
                    state.gesture_start_time = 0
                    logger.debug("[EnhancedVMC] 手臂已恢复中性姿势")
            else:
                # 手势持续中，保持当前手势
                self._apply_gesture(state, GESTURES[state.current_gesture], delta)
        elif state.current_gesture in GESTURES:
            # 新手势，记录开始时间
            state.gesture_start_time = current_time
            self._apply_gesture(state, GESTURES[state.current_gesture], delta)

        # 应用手臂骨骼
        self._update_arm_bones()

    def _apply_gesture(self, state, gesture_data, delta):
        """应用手势到手臂状态"""
        lerp_factor = 3.0 * delta

        # 左臂
        if "left_shoulder" in gesture_data:
            target = gesture_data["left_shoulder"]
            state.left_shoulder_x = lerp(state.left_shoulder_x, target[0], lerp_factor)
            state.left_shoulder_y = lerp(state.left_shoulder_y, target[1], lerp_factor)
            state.left_shoulder_z = lerp(state.left_shoulder_z, target[2] if len(target) > 2 else 0, lerp_factor)

        if "left_elbow" in gesture_data:
            state.left_elbow = lerp(state.left_elbow, gesture_data["left_elbow"][0], lerp_factor)

        # 右臂
        if "right_shoulder" in gesture_data:
            target = gesture_data["right_shoulder"]
            state.right_shoulder_x = lerp(state.right_shoulder_x, target[0], lerp_factor)
            state.right_shoulder_y = lerp(state.right_shoulder_y, target[1], lerp_factor)
            state.right_shoulder_z = lerp(state.right_shoulder_z, target[2] if len(target) > 2 else 0, lerp_factor)

        if "right_elbow" in gesture_data:
            state.right_elbow = lerp(state.right_elbow, gesture_data["right_elbow"][0], lerp_factor)

    def _update_arm_bones(self):
        """发送手臂骨骼控制"""
        state = self.arm_state

        # 仅在非中性姿势时发送骨骼控制
        # 避免持续发送导致性能问题和模型变形
        if state.current_gesture != "neutral":
            # 左臂骨骼
            self.send_bone("LeftUpperArm",
                          rot=(state.left_shoulder_x, state.left_shoulder_y, state.left_shoulder_z, 1.0))
            self.send_bone("LeftLowerArm",
                          rot=(0, state.left_elbow, 0, 1.0))

            # 右臂骨骼
            self.send_bone("RightUpperArm",
                          rot=(state.right_shoulder_x, state.right_shoulder_y, state.right_shoulder_z, 1.0))
            self.send_bone("RightLowerArm",
                          rot=(0, state.right_elbow, 0, 1.0))
            self.send_bone("RightHand",
                          rot=(0, state.right_wrist, 0, 1.0))

    def _update_bone_from_breath(self):
        """根据呼吸更新骨骼"""
        state = self.breath_state

        # 胸部骨骼
        self.send_bone("Chest", pos=(0, state.chest_expansion * 0.01, 0))

        # 肩膀
        self.send_bone("LeftShoulder", pos=(0, state.shoulder_movement * 0.005, 0))
        self.send_bone("RightShoulder", pos=(0, state.shoulder_movement * 0.005, 0))

    def _update_bone_from_idle(self):
        """根据 idle 更新骨骼"""
        state = self.idle_state

        # 头部
        self.send_bone("Head",
                      pos=(state.head_tilt * 0.01, 0, 0),
                      rot=(0, state.head_tilt * 0.1, state.body_tilt * 0.1, 1))

        # 上半身
        self.send_bone("UpperChest",
                      rot=(0, state.body_tilt * 0.05, 0, 1))

    def _flush(self):
        """发送当前状态"""
        with self._lock:
            # 确保中性表情始终有值 (VRM 模型需要)
            neutral_aliases = EXPRESSIONS.get("neutral", [])
            has_neutral = any(abs(self.state.get(a, 0)) > 0 for a in neutral_aliases)
            if not has_neutral:
                for alias in neutral_aliases:
                    if alias in self.state:
                        self.state[alias] = 1.0

            snapshot = dict(self.state)

        # 构建所有 Val 消息 - 发送所有值，包括 0
        messages = []
        for name, value in snapshot.items():
            # 跳过非常接近零的值以减少数据量
            if abs(value) > 0.0001:
                messages.append(_osc_message("/VMC/Ext/Blend/Val", name, max(0.0, min(1.0, float(value)))))

        # 应用
        if messages:
            messages.append(_osc_message("/VMC/Ext/Blend/Apply"))
            self._send(_osc_bundle(*messages))

    def _send(self, packet: bytes):
        """发送数据包"""
        try:
            self.sock.sendto(packet, (self.ip, self.port))
        except Exception as e:
            print(f"[EnhancedVMC] 发送失败：{e}")

    def _set_group(self, group: Dict[str, List[str]], target: str, value: float):
        """设置一组形态键"""
        for logical, aliases in group.items():
            v = value if logical == target else 0.0
            for alias in aliases:
                if alias in self.state:
                    self.state[alias] = max(0.0, min(1.0, v))

    # ============= 公开接口 =============

    def set_expression(self, emotion: str, intensity: float = 1.0, transition: float = 0.3):
        """
        设置表情

        Args:
            emotion: 情绪名称 (EmotionType 或字符串)
            intensity: 强度 (0-1)
            transition: 过渡时间 (秒)
        """
        if isinstance(emotion, EmotionType):
            emotion = emotion.value

        # 检查是否是有效表情
        if emotion not in EXPRESSIONS:
            print(f"[EnhancedVMC] 未知表情：{emotion}，使用 neutral")
            emotion = "neutral"

        with self._lock:
            state = self.expression_state
            state.name = emotion
            state.target_intensity = clamp(intensity, 0.0, 1.0)
            state.transition_time = max(0.0, transition)
            state.start_time = time.time()

        print(f"[EnhancedVMC] 设置表情：{emotion} @ {intensity}")

    def set_viseme(self, viseme: str, intensity: float = 1.0):
        """
        设置口型

        Args:
            viseme: 口型名称 (aa/ih/ou/ee/oh/nn/...)
            intensity: 强度 (0-1)
        """
        if viseme not in VISEMES:
            print(f"[EnhancedVMC] 未知口型：{viseme}")
            return

        with self._lock:
            state = self.viseme_state
            state.name = viseme
            state.intensity = clamp(intensity, 0.0, 1.0)

    def set_mouth_open(self, value: float):
        """
        设置张嘴程度 (兼容旧 API 和 LipSync)

        Args:
            value: 张嘴程度 (0-1)
        """
        # 根据张嘴程度选择合适的口型
        if value < 0.1:
            self.set_viseme("rest", 0.0)
        elif value < 0.3:
            self.set_viseme("ih", value * 3)  # 微张
        elif value < 0.6:
            self.set_viseme("ee", value)  # 中等
        elif value < 0.8:
            self.set_viseme("oh", value)  # 较张
        else:
            self.set_viseme("aa", value)  # 最大张

    def add_viseme(self, viseme: str, intensity: float = 1.0):
        """
        添加口型到队列 (用于口型同步)

        Args:
            viseme: 口型名称
            intensity: 强度
        """
        current_time = time.time()
        with self._lock:
            self.viseme_queue.append((viseme, current_time))
            # 立即应用
            self.set_viseme(viseme, intensity)

    def force_blink(self):
        """强制眨眼"""
        with self._lock:
            state = self.blink_state
            state.is_blinking = True
            state.blink_phase = 0.0

    def set_blink(self, intensity: float):
        """
        设置眨眼强度 (用于动画引擎回调)

        Args:
            intensity: 眨眼强度 (0-1)
        """
        if not self.enable_blink:
            return

        with self._lock:
            # 应用眨眼到所有眨眼相关的形态键
            for logical, aliases in BLINKS.items():
                value = intensity if logical == "blink" else 0.0
                for alias in aliases:
                    if alias in self.state:
                        self.state[alias] = value

    def set_talking(self, talking: bool):
        """设置说话状态"""
        self._talking = talking
        if talking:
            # 说话时呼吸加快
            self.breath_state.speed = 0.8
            self.breath_state.depth = 0.4
        else:
            # 恢复平静
            self.breath_state.speed = 0.5
            self.breath_state.depth = 0.3

    def set_emotion_intensity(self, intensity: float):
        """设置情绪强度"""
        self._emotion_intensity = clamp(intensity, 0.0, 1.0)

    def set_custom_blendshape(self, name: str, value: float):
        """设置自定义形态键"""
        with self._lock:
            self._custom_blendshapes[name] = clamp(value, 0.0, 1.0)

    # ============= 手臂控制接口 =============

    def set_gesture(self, gesture: str, intensity: float = 1.0):
        """
        设置手臂手势

        Args:
            gesture: 手势名称 (wave_left/wave_right/wave_both/pray/point_left/point_right/arms_crossed/heart_left/heart_both/etc.)
            intensity: 强度 (0-1)
        """
        if gesture not in GESTURES:
            print(f"[EnhancedVMC] 未知手势：{gesture}")
            return

        with self._lock:
            state = self.arm_state
            state.current_gesture = gesture
            # 强度会影响手臂抬起的高度
            if intensity < 1.0:
                # 可以根据强度调整手势幅度
                pass

        print(f"[EnhancedVMC] 设置手势：{gesture} @ {intensity}")

    def reset_gesture(self):
        """重置手势到中性位置"""
        with self._lock:
            state = self.arm_state
            state.current_gesture = "neutral"
            state.left_shoulder_x = 0.0
            state.left_shoulder_y = 0.0
            state.left_shoulder_z = 0.0
            state.left_elbow = 0.0
            state.right_shoulder_x = 0.0
            state.right_shoulder_y = 0.0
            state.right_shoulder_z = 0.0
            state.right_elbow = 0.0
            state.gesture_start_time = 0  # 重置计时器

        logger.info("[EnhancedVMC] 手势已重置")

    def set_arm_animation_enabled(self, enabled: bool):
        """启用/禁用手臂动画"""
        self._arm_animations_enabled = enabled
        if not enabled:
            self.reset_gesture()

    def animate_gesture(self, gesture: str, duration: float = 2.0):
        """
        自动做手势（持续一段时间后自动恢复）

        Args:
            gesture: 手势名称
            duration: 持续时间（秒）
        """
        import threading

        def do_gesture():
            self.set_gesture(gesture)
            time.sleep(duration)
            self.reset_gesture()

        thread = threading.Thread(target=do_gesture, daemon=True)
        thread.start()

    def send_bone(self, bone_name: str,
                  pos: Optional[Tuple[float, float, float]] = None,
                  rot: Optional[Tuple[float, float, float, float]] = None):
        """
        发送骨骼控制

        Args:
            bone_name: 骨骼名称 (如 "Head", "Chest", "LeftEye" 等)
            pos: 位置 (x, y, z) 单位：米
            rot: 旋转四元数 (qx, qy, qz, qw)
        """
        args = [bone_name]
        if pos is not None:
            args.extend(pos)
        else:
            args.extend([0.0, 0.0, 0.0])
        if rot is not None:
            args.extend(rot)
        else:
            args.extend([0.0, 0.0, 0.0, 1.0])

        msg = _osc_message("/VMC/Ext/Bone/Pos", *args)
        self._send(msg)

    def reset_all(self):
        """重置所有状态到中性"""
        self._reset_to_neutral()

    def close(self):
        """关闭客户端"""
        self._stop_event.set()
        if self._stream_thread:
            self._stream_thread.join(timeout=2.0)
        self.sock.close()
        print("[EnhancedVMC] 已关闭")


# ============= 与现有代码兼容的包装器 =============

class VMCClient:
    """
    兼容旧 API 的包装器
    内部使用 EnhancedVMCClient
    """

    def __init__(self, ip="127.0.0.1", port=39539):
        self._enhanced = EnhancedVMCClient(ip=ip, port=port)

    def set_expression(self, expression: str, value: float = 1.0):
        """设置表情 (兼容旧 API)"""
        self._enhanced.set_expression(expression, value)

    def set_mouth_open(self, value: float):
        """设置张嘴 (兼容旧 API)"""
        self._enhanced.set_viseme("aa", value)

    def set_blink(self, value: float):
        """设置眨眼 (兼容旧 API)"""
        if value > 0.5:
            self._enhanced.force_blink()

    def send_bone(self, bone_name: str, pos=None, rot=None):
        """发送骨骼控制 (兼容旧 API)"""
        self._enhanced.send_bone(bone_name, pos, rot)

    def reset_all(self):
        """重置 (兼容旧 API)"""
        self._enhanced.reset_all()

    def close(self):
        """关闭 (兼容旧 API)"""
        self._enhanced.close()


# ============= 使用示例 =============

if __name__ == "__main__":
    import time

    # 创建客户端
    client = EnhancedVMCClient(
        ip="127.0.0.1",
        port=39539,
        enable_idle=True,
        enable_breathing=True,
        enable_blink=True,
        enable_saccade=True
    )

    print("测试表情序列...")

    # 测试表情
    expressions = ["happy", "excited", "surprised", "love", "neutral"]
    for emo in expressions:
        client.set_expression(emo, 1.0, transition=0.5)
        time.sleep(2)

    print("测试口型...")

    # 测试口型
    visemes = ["aa", "ih", "ou", "ee", "oh"]
    for v in visemes:
        client.add_viseme(v, 0.8)
        time.sleep(0.2)

    print("测试自定义形态键...")

    # 测试自定义
    client.set_custom_blendshape("sparkle", 1.0)
    time.sleep(2)
    client.set_custom_blendshape("sparkle", 0.0)

    print("测试完成，关闭客户端...")
    client.close()
