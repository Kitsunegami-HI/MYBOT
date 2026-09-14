"""
情绪驱动的表情系统
根据 AI 回复内容自动分析和切换表情，让虚拟形象更生动

参考 Neuro-sama 项目的情感表达逻辑
"""

import re
import asyncio
from enum import Enum
from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass

import logging
logger = logging.getLogger(__name__)


class EmotionType(str, Enum):
    """情绪类型"""
    NEUTRAL = "neutral"        # 平静 (默认)
    HAPPY = "happy"            # 开心
    EXCITED = "excited"        # 兴奋
    ANGRY = "angry"            # 生气
    SAD = "sad"                # 难过
    SURPRISED = "surprised"    # 惊讶
    CONFUSED = "confused"      # 困惑
    DISGUSTED = "disgusted"    # 厌恶
    FEARFUL = "fearful"        # 害怕
    EMBARRASSED = "embarrassed"  # 害羞
    PROUD = "proud"            # 得意
    SLEEPY = "sleepy"          # 困倦
    PLAYFUL = "playful"        # 调皮
    LOVE = "love"              # 爱意
    DETERMINED = "determined"  # 决心


@dataclass
class EmotionMatch:
    """情绪匹配结果"""
    emotion: EmotionType
    confidence: float  # 置信度 0-1
    keywords: List[str]  # 匹配的关键词
    intensity: float  # 强度 0-1


class EmotionDetector:
    """
    情绪检测器
    通过关键词匹配和规则分析文本情绪
    """

    # 情绪关键词库 (中文 + 日文 + 英文)
    EMOTION_KEYWORDS: Dict[EmotionType, List[str]] = {
        EmotionType.HAPPY: [
            "哈哈", "呵呵", "嘻嘻", "嘿嘿", "笑", "开心", "高兴", "快乐",
            "好棒", "太好了", "耶", "好耶", "w",
            "happy", "joy", "excited", "haha", "lol", "xd",
            "嬉しい", "楽しい", "笑笑", "wwww",
        ],
        EmotionType.EXCITED: [
            "哇", "啊啊", "天哪", "太棒了", "超级", "非常", "特别",
            "好激动", "激动",
            "omg", "wow", "amazing", "awesome",
            "えええ", "やばい", "すごい",
        ],
        EmotionType.ANGRY: [
            "哼", "气", "烦", "讨厌", "可恶", "混蛋", "笨蛋",
            "生气", "愤怒", "不爽", "恼火", "怒",
            "angry", "mad", "annoyed", "hate",
            "むかつく", "怒",
        ],
        EmotionType.SAD: [
            "呜呜", "哭", "难过", "伤心", "悲伤", "心痛",
            "可惜", "遗憾", "失落", "好难过",
            "sad", "cry", "unhappy", "depressed",
            "泣き", "悲しい",
        ],
        EmotionType.SURPRISED: [
            "天哪", "真的吗", "吓", "居然", "竟然",
            "什么", "咦", "诶", "哈", "欸",
            "what", "really", "omg", "shocked",
            "ええ", "マジ", "嘘", "本当",
        ],
        EmotionType.EMBARRASSED: [
            "害羞", "脸红", "不好意思", "羞", "害臊",
            "blush", "shy", "embarrassed",
            "照れ", "恥ずかしい",
        ],
        EmotionType.LOVE: [
            "喜欢", "爱", "爱你", "么么哒", "亲亲", "抱抱",
            "love", "like", "affection", "kiss", "hug",
            "好き", "愛", "大好き", "love love",
        ],
        EmotionType.SLEEPY: [
            "困", "睡", "晚安", "zzz", "Zzz",
            "tired", "sleepy", "good night",
            "眠い", "おやすみ", "ねむねむ",
        ],
        EmotionType.PLAYFUL: [
            "调皮", "恶作剧", "逗你玩", "略略略", "吐舌",
            "playful", "tease", "joking",
            "いたずら",
        ],
        EmotionType.CONFUSED: [
            "什么", "不懂", "不明白",
            "confused", "what", "huh",
            "ん？", "えっと",
        ],
        EmotionType.DISGUSTED: [
            "恶心", "呕", "讨厌",
            "disgusted", "gross", "eww",
            "気持ち悪い", "キモい",
        ],
        EmotionType.FEARFUL: [
            "怕", "害怕", "恐惧", "吓死", "危险",
            "scared", "afraid", "fear", "help",
            "怖い", "恐ろしい", "助けて",
        ],
        EmotionType.PROUD: [
            "骄傲", "得意", "厉害", "棒", "强", "牛",
            "proud", "awesome", "great", "best",
            "すごい", "天才", "完璧",
        ],
        EmotionType.DETERMINED: [
            "一定", "必须", "决心", "努力", "加油", "坚持",
            "determined", "must", "will", "fight",
            "頑張る", "絶対", "決意",
        ],
    }

    # 语气词和语气模式 (修复后的正则)
    TONE_PATTERNS: Dict[EmotionType, List[str]] = {
        EmotionType.HAPPY: [r"～+", r"[!！]{2,}", r"\\^o\\^", r"≧▽≦"],
        EmotionType.EXCITED: [r"[!！]{3,}", r"[?？]{2,}"],
        EmotionType.SAD: [r"呜呜", r"T_T", r";_;", r"QAQ"],
        EmotionType.ANGRY: [r"哼", r"[!！]{3,}"],
        EmotionType.LOVE: [r"<3", r"love"],
    }

    # 情绪强度修饰词
    INTENSIFIERS = [
        "超级", "非常", "特别", "极其", "十分", "太", "好", "巨",
        "super", "very", "really", "extremely", "so",
        "めっちゃ", "すごく", "超",
    ]

    # 否定词 (会降低某些情绪的强度)
    NEGATORS = [
        "不", "没", "没有", "别", "不要", "不会",
        "not", "no", "dont", "wont", "never",
        "ない", "ぬ", "ん",
    ]

    def __init__(self):
        # 预编译正则
        self._compiled_patterns: Dict[EmotionType, List[re.Pattern]] = {}
        for emo, patterns in self.TONE_PATTERNS.items():
            self._compiled_patterns[emo] = [re.compile(p, re.IGNORECASE) for p in patterns]

    def detect(self, text: str) -> EmotionMatch:
        """
        检测文本情绪

        Args:
            text: 输入文本

        Returns:
            EmotionMatch: 情绪匹配结果
        """
        if not text:
            return EmotionMatch(
                emotion=EmotionType.NEUTRAL,
                confidence=0.5,
                keywords=[],
                intensity=0.5
            )

        text_lower = text.lower()

        # 统计每种情绪的匹配
        emotion_scores: Dict[EmotionType, Tuple[float, List[str]]] = {}

        for emo_type, keywords in self.EMOTION_KEYWORDS.items():
            score = 0.0
            matched_keywords = []

            for keyword in keywords:
                if keyword.lower() in text_lower:
                    score += 1.0
                    matched_keywords.append(keyword)

            # 检查语气模式
            if emo_type in self._compiled_patterns:
                for pattern in self._compiled_patterns[emo_type]:
                    try:
                        if pattern.search(text):
                            score += 0.5
                            matched_keywords.append(f"(pattern)")
                    except re.error:
                        pass  # 跳过无效正则

            if score > 0:
                # 检查强度修饰词
                intensifier_count = sum(1 for w in self.INTENSIFIERS if w in text_lower)
                if intensifier_count > 0:
                    score *= (1.0 + 0.2 * intensifier_count)

                # 检查否定词
                if any(neg in text_lower for neg in self.NEGATORS):
                    score *= 0.5

                emotion_scores[emo_type] = (score, matched_keywords)

        # 找出最高分的情绪
        if not emotion_scores:
            return EmotionMatch(
                emotion=EmotionType.NEUTRAL,
                confidence=0.5,
                keywords=[],
                intensity=0.5
            )

        best_emo = max(emotion_scores.keys(), key=lambda e: emotion_scores[e][0])
        best_score, best_keywords = emotion_scores[best_emo]

        # 计算置信度和强度
        total_score = sum(s for s, _ in emotion_scores.values())
        confidence = min(1.0, best_score / max(total_score, 1.0))
        intensity = min(1.0, best_score / 5.0)  # 归一化到 0-1

        return EmotionMatch(
            emotion=best_emo,
            confidence=confidence,
            keywords=best_keywords[:10],  # 限制关键词数量
            intensity=intensity
        )


class EmotionDrivenExpression:
    """
    情绪驱动的表情系统
    将情绪转换为 VMC 表情控制
    """

    # 情绪到表情的映射 (支持多表情组合)
    EMOTION_TO_EXPRESSION: Dict[EmotionType, List[Tuple[str, float]]] = {
        EmotionType.NEUTRAL: [("neutral", 1.0)],
        EmotionType.HAPPY: [("happy", 0.8), ("relaxed", 0.3)],
        EmotionType.EXCITED: [("happy", 1.0), ("surprised", 0.5)],
        EmotionType.ANGRY: [("angry", 0.9), ("disgusted", 0.3)],
        EmotionType.SAD: [("sad", 0.8), ("angry", 0.2)],
        EmotionType.SURPRISED: [("surprised", 1.0)],
        EmotionType.CONFUSED: [("surprised", 0.4), ("neutral", 0.3)],
        EmotionType.DISGUSTED: [("disgusted", 0.9), ("angry", 0.4)],
        EmotionType.FEARFUL: [("surprised", 0.6), ("sad", 0.4)],
        EmotionType.EMBARRASSED: [("embarrassed", 1.0), ("relaxed", 0.2)],
        EmotionType.PROUD: [("proud", 0.9), ("happy", 0.4)],
        EmotionType.SLEEPY: [("sleepy", 1.0), ("relaxed", 0.5)],
        EmotionType.PLAYFUL: [("playful", 1.0), ("happy", 0.5)],
        EmotionType.LOVE: [("love", 1.0), ("happy", 0.6)],
        EmotionType.DETERMINED: [("determined", 0.9), ("neutral", 0.3)],
    }

    # 情绪到手势的映射 (新增)
    EMOTION_TO_GESTURE: Dict[EmotionType, List[Tuple[str, float]]] = {
        EmotionType.NEUTRAL: [],  # 不做手势
        EmotionType.HAPPY: [("wave_both", 0.5), ("heart_both", 0.3)],  # 挥手/比心
        EmotionType.EXCITED: [("wave_both", 0.8), ("raise_hand", 0.5)],  # 兴奋挥手
        EmotionType.ANGRY: [("arms_crossed", 0.6)],  # 抱胸
        EmotionType.SAD: [],  # 悲伤不做手势
        EmotionType.SURPRISED: [("raise_hand", 0.4)],  # 举手惊讶
        EmotionType.EMBARRASSED: [("pray", 0.5)],  # 合十害羞
        EmotionType.PROUD: [("hands_on_hips", 0.6)],  # 叉腰得意
        EmotionType.PLAYFUL: [("wave_left", 0.4), ("heart_left", 0.5)],  # 调皮挥手/比心
        EmotionType.LOVE: [("heart_both", 0.8), ("pray", 0.4)],  # 比心/合十
        EmotionType.DETERMINED: [("raise_hand", 0.5)],  # 举手决心
    }

    # 特殊效果 (根据情绪触发)
    EMOTION_TO_SPECIAL: Dict[EmotionType, List[Tuple[str, float]]] = {
        EmotionType.HAPPY: [("sparkle", 0.7), ("music", 0.3)],
        EmotionType.EXCITED: [("sparkle", 1.0), ("music", 0.8)],
        EmotionType.LOVE: [("heart", 1.0), ("sparkle", 0.5)],
        EmotionType.ANGRY: [("angry_mark", 0.8), ("sweat", 0.3)],
        EmotionType.EMBARRASSED: [("sweat", 0.7), ("heart", 0.3)],
        EmotionType.SAD: [("tear", 0.5)],
        EmotionType.SLEEPY: [("zzz", 1.0)],
        EmotionType.SURPRISED: [("sparkle", 0.3)],
    }

    def __init__(self, vmc_client=None):
        self.vmc = vmc_client
        self.current_emotion = EmotionType.NEUTRAL
        self.current_intensity = 0.0
        self._expression_queue: asyncio.Queue = None

        # 表情过渡配置
        self.transition_time = 0.3  # 秒
        self.min_intensity_threshold = 0.3  # 最小强度阈值

        # 手势控制 (新增)
        self.current_gesture = None
        self.gesture_duration = 2.0  # 手势持续时间 (秒)
        self.enable_gestures = True  # 是否启用手势

    async def start(self):
        """启动表情队列处理"""
        self._expression_queue = asyncio.Queue()
        asyncio.create_task(self._process_expression_queue())

    async def _process_expression_queue(self):
        """处理表情队列"""
        while True:
            try:
                expression_data = await self._expression_queue.get()
                await self._apply_expression(expression_data)
                self._expression_queue.task_done()
            except Exception as e:
                logger.error(f"[EmotionExpression] 表情处理错误：{e}")

    async def _apply_expression(self, expression_data: dict):
        """应用表情到 VMC"""
        if not self.vmc:
            logger.warning("[EmotionExpression] VMC 客户端未初始化")
            return

        expressions = expression_data.get("expressions", [])
        transition = expression_data.get("transition", self.transition_time)

        for expr_name, intensity in expressions:
            self.vmc.set_expression(expr_name, intensity)

    async def _apply_gesture(self, expression_data: dict):
        """应用手势到 VMC (新增)"""
        if not self.vmc or not self.enable_gestures:
            return

        gestures = expression_data.get("gestures", [])
        if not gestures:
            return

        # 选择一个手势 (第一个或随机)
        gesture_name, intensity = gestures[0]  # 可以改为 random.choice(gestures)

        # 设置手势
        self.vmc.set_gesture(gesture_name)
        self.current_gesture = gesture_name

        # 自动恢复中性姿势
        await asyncio.sleep(self.gesture_duration)
        self.vmc.reset_gesture()
        self.current_gesture = None

    def process_text(self, text: str) -> Optional[dict]:
        """
        处理文本，返回表情数据

        Args:
            text: 输入文本

        Returns:
            dict: 表情数据 {"emotion": ..., "expressions": [...], "specials": [...], "gestures": [...]}
        """
        # 检测情绪
        detector = EmotionDetector()
        match = detector.detect(text)

        if match.emotion == EmotionType.NEUTRAL and match.confidence < 0.3:
            return None  # 无明显情绪

        # 获取表情映射
        expr_list = self.EMOTION_TO_EXPRESSION.get(match.emotion, [("neutral", 1.0)])
        special_list = self.EMOTION_TO_SPECIAL.get(match.emotion, [])

        # 获取手势映射 (新增)
        gesture_list = self.EMOTION_TO_GESTURE.get(match.emotion, [])

        # 调整强度
        final_intensity = match.intensity * match.confidence
        expressions = [(name, min(1.0, intensity * final_intensity)) for name, intensity in expr_list]
        specials = [(name, min(1.0, intensity * final_intensity)) for name, intensity in special_list]
        gestures = [(name, min(1.0, intensity * final_intensity)) for name, intensity in gesture_list]

        result = {
            "emotion": match.emotion.value,
            "confidence": match.confidence,
            "intensity": final_intensity,
            "expressions": expressions,
            "specials": specials,
            "gestures": gestures,  # 新增
            "keywords": match.keywords,
        }

        logger.info(f"[EmotionExpression] 检测到情绪：{match.emotion.value} (confidence={match.confidence:.2f}, intensity={final_intensity:.2f})")
        return result

    async def apply_from_text(self, text: str):
        """
        从文本自动应用表情和手势

        Args:
            text: AI 回复的文本
        """
        expression_data = self.process_text(text)
        if expression_data:
            await self._expression_queue.put(expression_data)
            # 如果有手势，异步应用
            if expression_data.get("gestures"):
                asyncio.create_task(self._apply_gesture(expression_data))

    def set_vmc_client(self, vmc_client):
        """设置 VMC 客户端"""
        self.vmc = vmc_client


# ============= 使用示例 =============

async def demo():
    """演示用法"""
    # 创建检测器
    detector = EmotionDetector()

    # 测试文本
    test_texts = [
        "哈哈，今天真是太开心了！",
        "呜呜呜，我好难过...",
        "什么？！居然是真的吗？！",
        "哼，我生气了！",
        "爱你哦，么么哒",
        "困死了，晚安 zzz",
        "我决定了，一定要做到！",
    ]

    print("=== 情绪检测演示 ===\n")

    for text in test_texts:
        result = detector.detect(text)
        print(f"文本：{text}")
        print(f"  情绪：{result.emotion.value}")
        print(f"  置信度：{result.confidence:.2f}")
        print(f"  强度：{result.intensity:.2f}")
        print(f"  关键词：{result.keywords[:5]}")
        print()

    # 表情系统演示
    print("=== 表情映射演示 ===\n")

    expression_system = EmotionDrivenExpression()

    for text in test_texts:
        expr_data = expression_system.process_text(text)
        if expr_data:
            print(f"文本：{text}")
            print(f"  情绪：{expr_data['emotion']}")
            print(f"  表情：{expr_data['expressions']}")
            print(f"  手势：{expr_data.get('gestures', [])}")
            print()


if __name__ == "__main__":
    asyncio.run(demo())
