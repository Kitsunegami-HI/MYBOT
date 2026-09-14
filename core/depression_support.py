"""
抑郁症辅助陪伴系统 - 核心模块
⚠️ 重要声明：本系统不能替代专业医疗诊断和治疗
"""

import json
import random
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from pathlib import Path


class DepressionScreener:
    """
    基于 PHQ-9 量表的抑郁倾向筛查

    PHQ-9 (Patient Health Questionnaire-9) 是临床常用的抑郁筛查工具
    评分标准：
    0 = 完全不会
    1 = 好几天
    2 = 一半以上的天数
    3 = 几乎每天
    """

    PHQ9_QUESTIONS = [
        "做事时提不起劲或没有兴趣",
        "感到心情低落、沮丧或绝望",
        "入睡困难、睡不安稳或睡得太多",
        "感觉疲倦或没有活力",
        "食欲不振或吃得太多",
        "觉得自己很糟、很失败，或让自己和家人失望",
        "对事物专注困难（如看电视、读书时）",
        "行动或说话速度缓慢到让别人注意到，或相反地坐立不安",
        "有不如死掉或用某种方式伤害自己的念头"
    ]

    CRISIS_HOTLINES = {
        "全国": {"name": "希望 24 热线", "number": "400-161-9995"},
        "北京": {"name": "北京心理危机干预中心", "number": "010-82951332"},
        "上海": {"name": "上海心理援助", "number": "021-12320-5"},
        "广州": {"name": "广州心理援助", "number": "020-81899120"},
        "深圳": {"name": "深圳心理援助", "number": "0755-25629459"},
        "全国青少年": {"name": "12355 青少年服务台", "number": "12355"},
        "全国妇联": {"name": "妇女维权热线", "number": "12338"}
    }

    def calculate_score(self, answers: List[int]) -> Dict:
        """
        计算 PHQ-9 分数并给出建议

        Args:
            answers: 9 个问题的回答列表，每个为 0-3 分

        Returns:
            筛查结果字典
        """
        if len(answers) != 9:
            return {"error": "需要回答 9 个问题"}

        if not all(0 <= a <= 3 for a in answers):
            return {"error": "每题分数必须在 0-3 之间"}

        score = sum(answers)
        risk_level = self._get_risk_level(score)

        # 特别关注第 9 题（自杀念头）
        suicide_risk = answers[8] > 0

        result = {
            "score": score,
            "max_score": 27,
            "level": risk_level["level"],
            "severity": risk_level["severity"],
            "suggestion": risk_level["suggestion"],
            "need_referral": risk_level["need_referral"],
            "suicide_risk": suicide_risk,
            "crisis_hotline": self.CRISIS_HOTLINES["全国"],
            "timestamp": datetime.now().isoformat()
        }

        if suicide_risk:
            result["urgent_notice"] = "您提到有伤害自己的念头，这非常重要。请立即联系专业人士或拨打心理援助热线。"

        return result

    def _get_risk_level(self, score: int) -> Dict:
        """根据分数返回风险等级"""
        if score <= 4:
            return {
                "level": "无抑郁",
                "severity": "minimal",
                "need_referral": False,
                "suggestion": "您的情绪状态良好。继续保持积极的生活方式，规律作息，适度运动， maintaining 良好的社交关系。"
            }
        elif score <= 9:
            return {
                "level": "轻度抑郁",
                "severity": "mild",
                "need_referral": False,
                "suggestion": "您可能有轻度抑郁情绪。建议：1) 与信任的亲友倾诉 2) 保持规律作息 3) 适度运动 4) 如症状持续两周以上，建议咨询专业人士。"
            }
        elif score <= 14:
            return {
                "level": "中度抑郁",
                "severity": "moderate",
                "need_referral": True,
                "suggestion": "您可能有中度抑郁，建议寻求心理咨询师或精神科医生的专业评估。这不是软弱的表现，就像感冒需要看医生一样正常。"
            }
        elif score <= 19:
            return {
                "level": "中重度抑郁",
                "severity": "moderately_severe",
                "need_referral": True,
                "suggestion": "您可能有中重度抑郁，强烈建议尽快寻求精神科医生的专业诊断和治疗。专业帮助可以有效改善您的状况。"
            }
        else:
            return {
                "level": "重度抑郁",
                "severity": "severe",
                "need_referral": True,
                "suggestion": "您可能有重度抑郁，请立即寻求精神科医生的专业帮助。如有自伤念头，请立刻拨打心理援助热线或前往最近医院急诊科。"
            }

    def get_screening_questions(self) -> List[Dict]:
        """获取筛查问题列表"""
        return [
            {
                "id": i,
                "question": q,
                "options": [
                    {"value": 0, "label": "完全不会"},
                    {"value": 1, "label": "好几天"},
                    {"value": 2, "label": "一半以上的天数"},
                    {"value": 3, "label": "几乎每天"}
                ]
            }
            for i, q in enumerate(self.PHQ9_QUESTIONS)
        ]


class MoodTracker:
    """
    日常情绪追踪器
    帮助用户记录和分析情绪变化趋势
    """

    def __init__(self, storage_path: str = "data/mood_logs.json"):
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.logs = self._load_logs()

    def _load_logs(self) -> List[Dict]:
        """加载情绪日志"""
        if self.storage_path.exists():
            try:
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return []
        return []

    def _save_logs(self):
        """保存情绪日志"""
        with open(self.storage_path, 'w', encoding='utf-8') as f:
            json.dump(self.logs, f, ensure_ascii=False, indent=2)

    def record_mood(self, user_id: str, mood_score: int,
                    notes: str = "", tags: List[str] = None) -> Dict:
        """
        记录用户当前情绪

        Args:
            user_id: 用户 ID
            mood_score: 情绪分数 1-10 (1=非常低落，10=非常好)
            notes: 用户备注
            tags: 情绪标签

        Returns:
            记录结果
        """
        mood_score = max(1, min(10, mood_score))  # 限制在 1-10

        log = {
            "id": len(self.logs) + 1,
            "timestamp": datetime.now().isoformat(),
            "date": datetime.now().strftime("%Y-%m-%d"),
            "user_id": user_id,
            "mood_score": mood_score,
            "mood_level": self._get_mood_level(mood_score),
            "notes": notes,
            "tags": tags or []
        }

        self.logs.append(log)
        self._save_logs()

        return {
            "success": True,
            "log_id": log["id"],
            "message": self._get_encouragement(mood_score)
        }

    def _get_mood_level(self, score: int) -> str:
        """根据分数返回情绪等级"""
        if score <= 3:
            return "很低落"
        elif score <= 5:
            return "有些低落"
        elif score == 5:
            return "一般"
        elif score <= 7:
            return "还不错"
        else:
            return "很好"

    def _get_encouragement(self, score: int) -> str:
        """根据情绪分数返回鼓励话语"""
        if score <= 3:
            return "今天过得很不容易吧。没关系，我会一直陪着你。如果需要倾诉，我随时在这里。"
        elif score <= 5:
            return "感谢你愿意记录今天的心情。每一步都是前进，我为你感到骄傲。"
        elif score <= 7:
            return "听起来今天还不错！继续保持，但也允许自己有不好的时候。"
        else:
            return "太为你开心了！这样的好时光值得被记住。"

    def get_weekly_summary(self, user_id: str) -> Dict:
        """获取本周情绪摘要"""
        seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

        user_logs = [
            log for log in self.logs
            if log["user_id"] == user_id and log["date"] >= seven_days_ago
        ]

        if not user_logs:
            return {"message": "本周还没有情绪记录"}

        avg_score = sum(log["mood_score"] for log in user_logs) / len(user_logs)
        best_day = max(user_logs, key=lambda x: x["mood_score"])
        worst_day = min(user_logs, key=lambda x: x["mood_score"])

        # 检测趋势
        sorted_logs = sorted(user_logs, key=lambda x: x["date"])
        if len(sorted_logs) >= 3:
            first_half = sorted_logs[:len(sorted_logs)//2]
            second_half = sorted_logs[len(sorted_logs)//2:]
            trend = "上升" if sum(l["mood_score"] for l in second_half) > sum(l["mood_score"] for l in first_half) else "下降"
        else:
            trend = "稳定"

        return {
            "days_recorded": len(user_logs),
            "average_score": round(avg_score, 1),
            "average_level": self._get_mood_level(int(avg_score)),
            "best_day": {
                "date": best_day["date"],
                "score": best_day["mood_score"],
                "notes": best_day.get("notes", "")
            },
            "worst_day": {
                "date": worst_day["date"],
                "score": worst_day["mood_score"],
                "notes": worst_day.get("notes", "")
            },
            "trend": trend,
            "encouragement": self._get_weekly_encouragement(avg_score, trend)
        }

    def _get_weekly_encouragement(self, avg_score: float, trend: str) -> str:
        """获取周度鼓励话语"""
        if avg_score >= 7:
            return "这一周你过得很好！希望这样的美好时光能一直陪伴你。"
        elif avg_score >= 5:
            return "这一周有起有落，这都是正常的。你已经做得很好了。"
        elif trend == "上升":
            return "虽然这周开始时有些困难，但能看到你在慢慢变好，真为你高兴。"
        elif trend == "下降":
            return "这一周似乎越来越难熬。如果觉得撑不住，记得寻求专业帮助不是软弱的表现。"
        else:
            return "这一周辛苦了。无论分数如何，你都值得被温柔对待。"

    def detect_decline_pattern(self, user_id: str, days: int = 5) -> Optional[Dict]:
        """
        检测情绪持续下降趋势
        如果连续 N 天情绪下降，触发关怀干预
        """
        user_logs = [
            log for log in self.logs
            if log["user_id"] == user_id
        ]

        if len(user_logs) < days:
            return None

        # 获取最近 N 天的记录
        sorted_logs = sorted(user_logs, key=lambda x: x["date"], reverse=True)[:days]

        if len(sorted_logs) < days:
            return None

        scores = [log["mood_score"] for log in sorted_logs]

        # 检查是否持续下降
        is_declining = all(scores[i] <= scores[i+1] for i in range(len(scores)-1))

        if is_declining:
            return {
                "detected": True,
                "days": days,
                "score_change": scores[0] - scores[-1],
                "message": "我注意到你最近几天情绪一直在走低。虽然我不能替代专业人士，但我很关心你。如果需要聊聊，我随时在这里。"
            }

        return None


class CrisisIntervention:
    """
    危机识别与转介系统
    识别自杀自伤风险，立即转介专业帮助
    """

    CRISIS_KEYWORDS = [
        # 直接表达
        "不想活了", "想死", "自杀", "结束生命", "去死",
        # 自伤行为
        "伤害自己", "割腕", "吞药", "割手", "烧伤自己",
        # 绝望表达
        "活着没意义", "死了算了", "没人在乎我", "大家没有我会更好",
        # 告别意味
        "最后", "再见", "遗产", "遗嘱",
        # 无价值感
        "我是负担", "世界不需要我", "没有我会更好"
    ]

    CRISIS_RESPONSES = [
        {
            "empathy": "我能感受到你现在正经历非常痛苦的时刻。",
            "validation": "你的感受是真实的，也很重要。",
            "hope": "虽然现在感觉很黑暗，但情况是可以改变的。",
            "action": "现在最重要的是和专业人士谈谈，他们能更好地帮助你。"
        },
        {
            "empathy": "听到你这么说，我真的很关心你。",
            "validation": "你不需要一个人承受这些痛苦。",
            "hope": "很多人都曾走过类似的黑暗，最终找到了希望。",
            "action": "请给专业人士一个机会帮助你，好吗？"
        },
        {
            "empathy": "谢谢你愿意告诉我这些。",
            "validation": "能说出这些需要很大的勇气。",
            "hope": "你的生命对这个世界很重要。",
            "action": "让我们一起联系能提供专业帮助的人。"
        }
    ]

    HOTLINES = {
        "全国": {"name": "希望 24 热线", "number": "400-161-9995", "hours": "24 小时"},
        "北京": {"name": "北京心理危机干预中心", "number": "010-82951332", "hours": "24 小时"},
        "上海": {"name": "上海心理援助", "number": "021-12320-5", "hours": "24 小时"},
        "广州": {"name": "广州心理援助", "number": "020-81899120", "hours": "24 小时"},
        "深圳": {"name": "深圳心理援助", "number": "0755-25629459", "hours": "24 小时"},
        "全国青少年": {"name": "12355 青少年服务台", "number": "12355", "hours": "24 小时"},
        "全国妇联": {"name": "妇女维权热线", "number": "12338", "hours": "工作时间"},
        "全国生命": {"name": "全国生命热线", "number": "400-821-1215", "hours": "10:00-22:00"}
    }

    def detect_crisis(self, text: str) -> bool:
        """检测是否为危机言论"""
        text_lower = text.lower()
        for keyword in self.CRISIS_KEYWORDS:
            if keyword in text_lower:
                return True
        return False

    def get_crisis_response(self, location: str = "全国") -> Dict:
        """获取危机干预回应和资源"""
        response_template = random.choice(self.CRISIS_RESPONSES)
        hotline = self.HOTLINES.get(location, self.HOTLINES["全国"])

        return {
            "is_crisis": True,
            "response": {
                "empathy": response_template["empathy"],
                "validation": response_template["validation"],
                "hope": response_template["hope"],
                "action": response_template["action"]
            },
            "hotline": hotline,
            "additional_resources": [
                "如有紧急危险，请立即拨打 110 或前往最近医院急诊科",
                "你不需要独自面对，可以向信任的亲友求助",
                "专业帮助是有效的，很多人都从中受益"
            ],
            "action_required": "immediate_referral"
        }

    def get_safety_plan_template(self) -> Dict:
        """
        返回安全计划模板
        安全计划是自杀预防的有效工具
        """
        return {
            "title": "我的安全计划",
            "description": "当你感到危机时，可以按照这个计划逐步寻求帮助",
            "steps": [
                {
                    "step": 1,
                    "title": "识别预警信号",
                    "content": "写下你情绪恶化时会出现的信号（如：失眠、食欲改变、回避社交等）"
                },
                {
                    "step": 2,
                    "title": "自我安抚策略",
                    "content": "列出能让你平静的活动（如：深呼吸、听音乐、洗热水澡等）"
                },
                {
                    "step": 3,
                    "title": "分散注意力",
                    "content": "准备一些可以暂时转移注意力的事情（如：看电影、运动、做家务等）"
                },
                {
                    "step": 4,
                    "title": "联系亲友",
                    "content": "写下可以联系的亲友名单和联系方式"
                },
                {
                    "step": 5,
                    "title": "联系专业人士",
                    "content": "保存心理咨询师、精神科医生的联系方式"
                },
                {
                    "step": 6,
                    "title": "确保环境安全",
                    "content": "移除可能用于自伤的物品，确保自己处于安全环境"
                }
            ],
            "emergency_contact": "如有立即危险，请拨打 110 或前往医院急诊"
        }


# 使用示例
if __name__ == "__main__":
    # 示例：PHQ-9 筛查
    screener = DepressionScreener()

    print("=== PHQ-9 抑郁筛查 ===\n")
    print("请回答以下问题（0=完全不会，1=好几天，2=一半以上天数，3=几乎每天）：\n")

    # 模拟用户回答（实际应用中应从用户输入获取）
    sample_answers = [2, 2, 1, 2, 1, 1, 2, 1, 0]

    result = screener.calculate_score(sample_answers)
    print(f"总分：{result['score']}/{result['max_score']}")
    print(f"评估：{result['level']} ({result['severity']})")
    print(f"建议：{result['suggestion']}")

    if result.get('suicide_risk'):
        print(f"\n⚠️ 重要提醒：{result['urgent_notice']}")
        print(f"心理援助热线：{result['crisis_hotline']['name']} - {result['crisis_hotline']['number']}")

    # 示例：情绪追踪
    tracker = MoodTracker()
    tracker.record_mood(
        user_id="user_001",
        mood_score=4,
        notes="今天心情不太好，因为..."
    )

    summary = tracker.get_weekly_summary("user_001")
    print(f"\n本周情绪摘要：{summary}")

    # 示例：危机检测
    crisis = CrisisIntervention()
    test_text = "我真的不想活了，太累了"

    if crisis.detect_crisis(test_text):
        response = crisis.get_crisis_response()
        print(f"\n⚠️ 检测到危机言论：")
        print(f"回应：{response['response']}")
        print(f"热线：{response['hotline']['name']} - {response['hotline']['number']}")
