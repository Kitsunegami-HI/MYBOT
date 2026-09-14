"""
口型同步系统
根据语音/文本生成自然的口型动画

参考 Neuro-sama 项目的口型同步逻辑
"""

import asyncio
import math
import random
import time
import re
from typing import Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum

import logging
logger = logging.getLogger(__name__)


class Phoneme(str, Enum):
    """音素/视素类型"""
    # 基础元音
    AA = "aa"  # 啊 (open)
    IH = "ih"  # 咿 (close)
    OU = "ou"  # 呜 (rounded)
    EE = "ee"  # 诶 (mid)
    OH = "oh"  # 哦 (round-mid)

    # 辅音相关口型
    NN = "nn"  # 嗯 (鼻音)
    PA = "pa"  # 双唇音 (p/b/m)
    FU = "fu"  # 唇齿音 (f/v)
    KA = "ka"  # 软腭音 (k/g)
    SA = "sa"  # 齿龈音 (s/z)
    TA = "ta"  # 齿龈塞音 (t/d)
    NA = "na"  # 鼻音 (n)
    HA = "ha"  # 声门音 (h)
    MA = "ma"  # 双唇鼻音 (m)
    YA = "ya"  # 硬腭音 (y)
    RA = "ra"  # 边音 (r/l)
    WA = "wa"  # 双唇近音 (w)

    # 特殊
    REST = "rest"  # 休息/闭合
    WIDE = "wide"  # 咧嘴


@dataclass
class PhonemeTiming:
    """音素时序"""
    phoneme: Phoneme
    start_time: float  # 开始时间 (秒)
    duration: float    # 持续时间 (秒)
    intensity: float = 1.0  # 强度


@dataclass
class LipSyncConfig:
    """口型同步配置"""
    # 基础
    frame_rate: float = 60.0  # 帧率
    update_interval: float = 0.016  # 更新间隔 (~60fps)

    # 音素持续
    default_phoneme_duration: float = 0.08  # 默认音素持续时间
    min_phoneme_duration: float = 0.03  # 最短音素
    max_phoneme_duration: float = 0.2  # 最长音素

    # 平滑
    smoothing_factor: float = 0.3  # 平滑因子 (0-1，越小越平滑)
    interpolation: str = "lerp"  # lerp 或 smoothstep

    # 口型强度
    mouth_open_base: float = 0.5  # 基础张嘴程度
    mouth_open_variance: float = 0.3  # 张嘴变化范围

    # 额外动作
    enable_tongue: bool = False  # 启用舌头
    enable_lips: bool = True     # 启用嘴唇细节
    enable_jaw: bool = True      # 启用下颌


class TextToPhoneme:
    """
    文本转音素 (简化版)
    基于规则和关键词匹配
    """

    # 日语假名到音素的映射
    KANA_TO_PHONEME = {
        "あ": Phoneme.AA, "ア": Phoneme.AA,
        "い": Phoneme.IH, "イ": Phoneme.IH,
        "う": Phoneme.OU, "ウ": Phoneme.OU,
        "え": Phoneme.EE, "エ": Phoneme.EE,
        "お": Phoneme.OH, "オ": Phoneme.OH,

        "か": Phoneme.KA, "き": Phoneme.KA, "く": Phoneme.KA, "け": Phoneme.KA, "こ": Phoneme.KA,
        "さ": Phoneme.SA, "し": Phoneme.SA, "す": Phoneme.SA, "せ": Phoneme.SA, "そ": Phoneme.SA,
        "た": Phoneme.TA, "ち": Phoneme.TA, "つ": Phoneme.FU, "て": Phoneme.TA, "と": Phoneme.TA,
        "な": Phoneme.NA, "に": Phoneme.NA, "ぬ": Phoneme.NA, "ね": Phoneme.NA, "の": Phoneme.NA,
        "は": Phoneme.HA, "ひ": Phoneme.HA, "ふ": Phoneme.FU, "へ": Phoneme.HA, "ほ": Phoneme.HA,
        "ま": Phoneme.MA, "み": Phoneme.MA, "む": Phoneme.MA, "め": Phoneme.MA, "も": Phoneme.MA,
        "や": Phoneme.YA, "ゆ": Phoneme.YA, "よ": Phoneme.YA,
        "ら": Phoneme.RA, "り": Phoneme.RA, "る": Phoneme.RA, "れ": Phoneme.RA, "ろ": Phoneme.RA,
        "わ": Phoneme.WA, "を": Phoneme.WA, "ん": Phoneme.NN,

        "が": Phoneme.KA, "ぎ": Phoneme.KA, "ぐ": Phoneme.KA, "げ": Phoneme.KA, "ご": Phoneme.KA,
        "ざ": Phoneme.SA, "じ": Phoneme.SA, "ず": Phoneme.SA, "ぜ": Phoneme.SA, "ぞ": Phoneme.SA,
        "だ": Phoneme.TA, "ぢ": Phoneme.TA, "づ": Phoneme.FU, "で": Phoneme.TA, "ど": Phoneme.TA,
        "ば": Phoneme.PA, "び": Phoneme.PA, "ぶ": Phoneme.PA, "べ": Phoneme.PA, "ぼ": Phoneme.PA,
        "ぱ": Phoneme.PA, "ぴ": Phoneme.PA, "ぷ": Phoneme.PA, "ぺ": Phoneme.PA, "ぽ": Phoneme.PA,

        "ワ": Phoneme.WA, "ヰ": Phoneme.IH, "ヱ": Phoneme.EE, "ヲ": Phoneme.OH, "ン": Phoneme.NN,
    }

    # 中文拼音简化映射 (基于韵母)
    PINYIN_TO_PHONEME = {
        # a 韵母
        "a": Phoneme.AA, "ai": Phoneme.AA, "an": Phoneme.NN, "ang": Phoneme.NN,
        # o 韵母
        "o": Phoneme.OH, "ou": Phoneme.OU, "ong": Phoneme.OU,
        # e 韵母
        "e": Phoneme.EE, "ei": Phoneme.EE, "en": Phoneme.NN, "eng": Phoneme.NN, "er": Phoneme.RA,
        # i 韵母
        "i": Phoneme.IH, "ia": Phoneme.YA, "iao": Phoneme.YA, "ie": Phoneme.EE,
        "iou": Phoneme.OU, "in": Phoneme.NN, "iang": Phoneme.YA, "ing": Phoneme.NN,
        # u 韵母
        "u": Phoneme.OU, "ua": Phoneme.WA, "uai": Phoneme.WA, "uei": Phoneme.OU,
        "uan": Phoneme.WA, "uen": Phoneme.OU, "uang": Phoneme.WA, "ueng": Phoneme.OU,
        # ü 韵母
        "v": Phoneme.OU, "ve": Phoneme.OU, "van": Phoneme.NN, "vn": Phoneme.NN,
    }

    # 英文字母/组合到音素
    ENGLISH_TO_PHONEME = {
        "a": Phoneme.AA, "e": Phoneme.EE, "i": Phoneme.IH, "o": Phoneme.OH, "u": Phoneme.OU,
        "y": Phoneme.IH, "w": Phoneme.WA,

        "ai": Phoneme.AA, "ay": Phoneme.AA, "au": Phoneme.OH, "aw": Phoneme.OH,
        "ea": Phoneme.EE, "ee": Phoneme.IH, "ei": Phoneme.IH, "ey": Phoneme.IH,
        "oa": Phoneme.OH, "oe": Phoneme.OH, "oo": Phoneme.OU, "ou": Phoneme.OU, "ow": Phoneme.OU,

        "m": Phoneme.MA, "n": Phoneme.NN, "ng": Phoneme.NN,
        "p": Phoneme.PA, "b": Phoneme.PA,
        "f": Phoneme.FU, "v": Phoneme.FU, "ph": Phoneme.FU,
        "k": Phoneme.KA, "c": Phoneme.KA, "q": Phoneme.KA, "ck": Phoneme.KA,
        "g": Phoneme.KA, "gh": Phoneme.KA,
        "s": Phoneme.SA, "z": Phoneme.SA, "sh": Phoneme.SA, "zh": Phoneme.SA, "ch": Phoneme.TA, "j": Phoneme.TA,
        "t": Phoneme.TA, "th": Phoneme.SA, "d": Phoneme.TA,
        "h": Phoneme.HA,
        "r": Phoneme.RA, "l": Phoneme.RA,
        "x": Phoneme.KA,  # 如 fox -> f-o-ck-s
    }

    def __init__(self):
        # 预编译正则
        self._kana_pattern = re.compile(r'[぀-ゟ゠-ヿ]')
        self._chinese_pattern = re.compile(r'[一-鿿]')

    def detect_language(self, text: str) -> str:
        """检测文本语言"""
        if self._kana_pattern.search(text):
            return "ja"
        if self._chinese_pattern.search(text):
            return "zh"
        # 默认英文
        return "en"

    def text_to_phonemes(self, text: str, language: str = None) -> List[Phoneme]:
        """
        将文本转换为音素序列

        Args:
            text: 输入文本
            language: 语言 (zh/ja/en)，自动检测如果不指定

        Returns:
            List[Phoneme]: 音素列表
        """
        if language is None:
            language = self.detect_language(text)

        phonemes = []

        if language == "ja":
            phonemes = self._japanese_to_phonemes(text)
        elif language == "zh":
            phonemes = self._chinese_to_phonemes(text)
        else:
            phonemes = self._english_to_phonemes(text)

        # 确保至少有一个音素
        if not phonemes:
            phonemes = [Phoneme.REST]

        return phonemes

    def _japanese_to_phonemes(self, text: str) -> List[Phoneme]:
        """日语转音素"""
        phonemes = []

        # 逐字符转换
        i = 0
        while i < len(text):
            # 尝试双字符 (如 きゃ)
            if i + 1 < len(text):
                double = text[i:i+2]
                if double in self.KANA_TO_PHONEME:
                    phonemes.append(self.KANA_TO_PHONEME[double])
                    i += 2
                    continue

            # 单字符
            char = text[i]
            if char in self.KANA_TO_PHONEME:
                phonemes.append(self.KANA_TO_PHONEME[char])
            elif char.isalpha():
                # 罗马字
                phonemes.extend(self._english_to_phonemes(char))
            i += 1

        return phonemes

    def _chinese_to_phonemes(self, text: str) -> List[Phoneme]:
        """
        中文转音素 (简化版)
        实际项目中应该使用 pypinyin 库
        """
        phonemes = []

        for char in text:
            if char.isalpha():
                # 拼音字母
                if char in "aeiou":
                    phonemes.append(self.PINYIN_TO_PHONEME.get(char, Phoneme.AA))
            elif char in self.PINYIN_TO_PHONEME:
                phonemes.append(self.PINYIN_TO_PHONEME[char])
            else:
                # 汉字 - 简化处理，根据韵母特征猜测
                # 实际应该用拼音库
                phonemes.append(Phoneme.AA)  # 默认

        return phonemes

    def _english_to_phonemes(self, text: str) -> List[Phoneme]:
        """英语转音素"""
        phonemes = []

        # 清理文本
        text = text.lower()
        text = re.sub(r'[^a-z\s]', '', text)

        # 按单词分割
        words = text.split()

        for word in words:
            word_phonemes = self._phoneticize_word(word)
            phonemes.extend(word_phonemes)

        return phonemes

    def _phoneticize_word(self, word: str) -> List[Phoneme]:
        """单词转音素"""
        phonemes = []
        i = 0

        while i < len(word):
            # 尝试最长匹配
            found = False
            for length in range(min(4, len(word) - i), 0, -1):
                substr = word[i:i+length]
                if substr in self.ENGLISH_TO_PHONEME:
                    phonemes.append(self.ENGLISH_TO_PHONEME[substr])
                    i += length
                    found = True
                    break

            if not found:
                i += 1

        return phonemes


class LipSyncEngine:
    """
    口型同步引擎
    将文本/音频转换为口型动画
    """

    def __init__(
        self,
        config: Optional[LipSyncConfig] = None,
        on_mouth_open: Optional[callable] = None,
        on_viseme: Optional[callable] = None,
    ):
        self.config = config or LipSyncConfig()
        self.on_mouth_open = on_mouth_open
        self.on_viseme = on_viseme

        # 音素转换器
        self.text_to_phoneme = TextToPhoneme()

        # 状态
        self._is_talking = False
        self._current_phoneme: Optional[Phoneme] = None
        self._mouth_open: float = 0.0
        self._target_mouth_open: float = 0.0
        self._phoneme_index: int = 0
        self._phoneme_start_time: float = 0.0

        # 音素时序队列
        self._phoneme_queue: List[PhonemeTiming] = []
        self._phoneme_queue_lock = asyncio.Lock()

        # 运行状态
        self._running = False
        self._task: Optional[asyncio.Task] = None

        # 口型到张嘴程度的映射
        self._phoneme_mouth_map = {
            Phoneme.AA: 0.9,   # 啊 - 最大张嘴
            Phoneme.IH: 0.2,   # 咿 - 最小张嘴
            Phoneme.OU: 0.4,   # 呜 - 中等张嘴 (圆唇)
            Phoneme.EE: 0.4,   # 诶 - 中等张嘴
            Phoneme.OH: 0.6,   # 哦 - 中大型张嘴
            Phoneme.NN: 0.1,   # 嗯 - 闭合
            Phoneme.PA: 0.0,   # 双唇音 - 闭合
            Phoneme.FU: 0.2,   # 唇齿音 - 微张
            Phoneme.KA: 0.3,   # 软腭音 - 小型张嘴
            Phoneme.SA: 0.2,   # 齿龈音 - 微张
            Phoneme.TA: 0.2,   # 齿龈塞音 - 微张
            Phoneme.NA: 0.2,   # 鼻音 - 微张
            Phoneme.HA: 0.3,   # 声门音 - 小型张嘴
            Phoneme.MA: 0.0,   # 双唇鼻音 - 闭合
            Phoneme.YA: 0.3,   # 硬腭音 - 小型张嘴
            Phoneme.RA: 0.3,   # 边音 - 小型张嘴
            Phoneme.WA: 0.4,   # 双唇近音 - 中型张嘴
            Phoneme.REST: 0.0, # 休息 - 闭合
            Phoneme.WIDE: 0.5, # 咧嘴 - 中型张嘴
        }

        logger.info("[LipSync] 口型同步引擎初始化完成")

    async def start(self):
        """启动口型同步循环"""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._lip_sync_loop())
        logger.info(f"[LipSync] 口型同步循环已启动 @ {self.config.frame_rate}fps")

    async def stop(self):
        """停止口型同步"""
        self._running = False
        self._is_talking = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("[LipSync] 口型同步循环已停止")

    async def _lip_sync_loop(self):
        """口型同步主循环"""
        last_time = time.time()

        while self._running:
            try:
                current_time = time.time()
                delta = current_time - last_time
                last_time = current_time

                # 更新口型
                await self._update_mouth(delta, current_time)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[LipSync] 口型更新错误：{e}")

            # 控制帧率
            await asyncio.sleep(self.config.update_interval)

    async def _update_mouth(self, delta: float, current_time: float):
        """更新口型状态"""
        # 检查是否需要切换到下一个音素
        if self._phoneme_queue and not self._is_talking:
            # 没有正在说话，从队列获取新音素
            timing = self._phoneme_queue[0]
            if timing.start_time <= current_time:
                self._phoneme_queue.pop(0)
                self._set_phoneme(timing.phoneme, timing.intensity)
                self._is_talking = True

        # 更新当前音素的持续时间
        if self._is_talking and self._current_phoneme:
            phoneme_elapsed = current_time - self._phoneme_start_time

            # 检查是否需要切换到下一个音素
            if phoneme_elapsed > self._current_phoneme_duration:
                if self._phoneme_queue:
                    # 下一个音素
                    timing = self._phoneme_queue.pop(0)
                    self._set_phoneme(timing.phoneme, timing.intensity)
                else:
                    # 队列为空，逐渐闭合
                    self._target_mouth_open = 0.0
                    if abs(self._mouth_open) < 0.01:
                        self._is_talking = False
                        self._current_phoneme = None

        # 平滑插值
        if self._is_talking:
            if self.config.interpolation == "smoothstep":
                t = self._smoothstep(self._mouth_open, self._target_mouth_open,
                                     delta * (1.0 / self.config.smoothing_factor))
            else:
                t = self._lerp(self._mouth_open, self._target_mouth_open,
                               delta * (1.0 / self.config.smoothing_factor))
            self._mouth_open = t

        # 调用回调
        if self.on_mouth_open and self._mouth_open is not None:
            await self.on_mouth_open(self._mouth_open)

    def _set_phoneme(self, phoneme: Phoneme, intensity: float = 1.0):
        """设置当前音素"""
        self._current_phoneme = phoneme
        self._phoneme_start_time = time.time()

        # 随机化持续时间
        base_duration = self.config.default_phoneme_duration
        variance = random.uniform(0.7, 1.3)  # ±30% 变化
        self._current_phoneme_duration = base_duration * variance
        self._current_phoneme_duration = max(
            self.config.min_phoneme_duration,
            min(self.config.max_phoneme_duration, self._current_phoneme_duration)
        )

        # 计算目标张嘴程度
        base_open = self._phoneme_mouth_map.get(phoneme, 0.3)
        self._target_mouth_open = base_open * intensity * (
            self.config.mouth_open_base + random.uniform(-self.config.mouth_open_variance, self.config.mouth_open_variance)
        )
        self._target_mouth_open = max(0.0, min(1.0, self._target_mouth_open))

        # 调用回调
        if self.on_viseme:
            asyncio.create_task(self.on_viseme(phoneme, self._target_mouth_open))

    def _lerp(self, a: float, b: float, t: float) -> float:
        """线性插值"""
        return a + (b - a) * max(0.0, min(1.0, t))

    def _smoothstep(self, a: float, b: float, t: float) -> float:
        """平滑插值"""
        t = max(0.0, min(1.0, t))
        t = t * t * (3 - 2 * t)
        return a + (b - a) * t

    # ============= 公开接口 =============

    def set_text(self, text: str, duration: float = None):
        """
        设置文本，生成口型序列

        Args:
            text: 要说的文本
            duration: 预计持续时间 (秒)，自动计算如果不指定
        """
        # 转换为音素
        phonemes = self.text_to_phoneme.text_to_phonemes(text)

        # 计算总持续时间
        if duration is None:
            # 根据字符数和音素数估算
            duration = len(text) * 0.1 + len(phonemes) * 0.05

        # 计算每个音素的持续时间
        phoneme_duration = duration / max(len(phonemes), 1)

        # 创建时序
        current_time = time.time()
        timings = []
        for phoneme in phonemes:
            timings.append(PhonemeTiming(
                phoneme=phoneme,
                start_time=current_time,
                duration=phoneme_duration,
                intensity=1.0
            ))
            current_time += phoneme_duration

        # 添加到队列
        asyncio.create_task(self._add_to_queue(timings))

        logger.info(f"[LipSync] 设置文本：'{text[:20]}...' (duration={duration:.2f}s, phonemes={len(phonemes)})")

    async def _add_to_queue(self, timings: List[PhonemeTiming]):
        """添加音素到队列"""
        async with self._phoneme_queue_lock:
            # 如果队列为空，立即开始第一个音素
            if not self._phoneme_queue and not self._is_talking:
                self._phoneme_queue = timings
            else:
                # 排队到现有队列后面
                if self._phoneme_queue:
                    last_time = self._phoneme_queue[-1].start_time + self._phoneme_queue[-1].duration
                else:
                    last_time = self._phoneme_start_time + self._current_phoneme_duration

                for timing in timings:
                    timing.start_time = last_time
                    self._phoneme_queue.append(timing)
                    last_time += timing.duration

    def set_audio_data(self, audio_data: bytes, sample_rate: int = 44100):
        """
        设置音频数据，从音频提取口型
        (简化版 - 实际应该用音频分析)

        Args:
            audio_data: 原始音频数据
            sample_rate: 采样率
        """
        # TODO: 实现音频分析
        # 这里只是占位实现
        logger.warning("[LipSync] set_audio_data 暂未完全实现")

    def set_mouth_open(self, value: float):
        """
        直接设置张嘴程度

        Args:
            value: 张嘴程度 (0-1)
        """
        self._target_mouth_open = max(0.0, min(1.0, value))

    def get_mouth_open(self) -> float:
        """获取当前张嘴程度"""
        return self._mouth_open

    def is_talking(self) -> bool:
        """是否正在说话"""
        return self._is_talking

    def clear_queue(self):
        """清空口型队列"""
        self._phoneme_queue.clear()
        self._is_talking = False


# ============= 使用示例 =============

async def demo():
    """演示用法"""
    mouth_values = []

    async def on_mouth_open(value):
        mouth_values.append(value)
        if len(mouth_values) % 10 == 0:
            print(f"[回调] 张嘴程度：{value:.3f}")

    async def on_viseme(phoneme, intensity):
        print(f"[回调] 音素：{phoneme.value} @ {intensity:.2f}")

    # 创建引擎
    engine = LipSyncEngine(
        on_mouth_open=on_mouth_open,
        on_viseme=on_viseme
    )

    # 启动
    await engine.start()

    # 测试文本
    test_texts = [
        "你好，我是你的虚拟助手。",
        "今日は楽しい一日ですね！",
        "Hello, how are you today?",
        "这是一个测试，看看口型同步效果如何。",
    ]

    print("=== 口型同步演示 ===\n")

    for text in test_texts:
        print(f"文本：{text}")
        engine.set_text(text)
        # 等待说完
        await asyncio.sleep(len(text) * 0.15)
        print(f"  平均张嘴：{sum(mouth_values[-30:])/min(len(mouth_values[-30:]), 1):.3f}\n")

    # 停止
    await engine.stop()
    print("\n演示完成!")


if __name__ == "__main__":
    asyncio.run(demo())
