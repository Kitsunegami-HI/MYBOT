"""
情绪驱动手势测试
演示根据文本情绪自动做手势的功能

使用方法:
1. 先启动 Warudo 或 VSeeFace
2. 启用 VMC 协议 (端口 39539)
3. 运行此脚本：python test_emotion_gesture.py
"""

import asyncio
from core.avatar import VirtualAvatar, AvatarConfig


async def test_emotion_gestures():
    """测试情绪驱动的手势"""
    print("=" * 50)
    print("情绪驱动手势测试")
    print("=" * 50)
    print()
    print("请确保:")
    print("  [OK] Warudo 或 VSeeFace 已启动")
    print("  [OK] VMC 协议已启用 (端口 39539)")
    print()
    print("3 秒后开始测试...")
    await asyncio.sleep(3)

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
        print("[OK] 虚拟形象已启动")
        print()

        # 测试用例
        test_cases = [
            # (文本，预期情绪，预期手势)
            ("哈哈，今天真是太开心了！", "happy", "挥手/比心"),
            ("哇！太棒了！超级激动！", "excited", "兴奋挥手"),
            ("哼，我生气了！", "angry", "交叉手臂"),
            ("什么？！居然是真的吗？！", "surprised", "举手惊讶"),
            ("哎呀，好害羞呀 (脸红)", "embarrassed", "双手合十"),
            ("我可是很厉害的哦！", "proud", "双手叉腰"),
            ("来跟我一起玩吧～", "playful", "挥手/比心"),
            ("爱你哦，么么哒", "love", "双手比心"),
            ("我决定了，一定要做到！", "determined", "举手决心"),
            ("你好，我是你的虚拟助手。", "neutral", "无手势"),
        ]

        print("-" * 50)
        print("开始测试情绪驱动手势...")
        print("-" * 50)

        for i, (text, expected_emotion, expected_gesture) in enumerate(test_cases, 1):
            print()
            print(f"[{i}/10] 文本：{text}")
            print(f"       预期情绪：{expected_emotion}")
            print(f"       预期手势：{expected_gesture}")

            # 使用增强版说话方法
            await avatar.say_with_gesture(text)

            print(f"       [完成] 等待 1 秒...")
            await asyncio.sleep(1)

        print()
        print("-" * 50)
        print("测试完成!")
        print("-" * 50)
        print()
        print("如果手势没有反应，请检查:")
        print("  1. 模型是否支持手臂骨骼控制")
        print("  2. VMC 协议是否正确启用")
        print("  3. 手臂动画是否被禁用")
        print()

        print("5 秒后关闭...")
        await asyncio.sleep(5)

    except Exception as e:
        print()
        print("=" * 50)
        print(f"[ERROR] 测试失败：{e}")
        print("=" * 50)
        import traceback
        traceback.print_exc()

    finally:
        await avatar.shutdown()
        print("[INFO] 虚拟形象已关闭")


async def test_manual_gestures():
    """测试手动控制手势"""
    print("=" * 50)
    print("手动控制手势测试")
    print("=" * 50)
    print()
    print("3 秒后开始测试...")
    await asyncio.sleep(3)

    config = AvatarConfig()
    avatar = VirtualAvatar(config)

    try:
        await avatar.initialize()
        await avatar.start()
        print("[OK] 虚拟形象已启动")
        print()

        # 手动控制测试
        gestures = [
            ("wave_right", "右手挥手"),
            ("wave_left", "左手挥手"),
            ("wave_both", "双手挥手"),
            ("heart_both", "双手比心"),
            ("heart_left", "左手比心"),
            ("pray", "双手合十"),
            ("point_right", "右手指引"),
            ("point_left", "左手指引"),
            ("raise_hand", "举手提问"),
            ("arms_crossed", "交叉手臂"),
            ("hands_on_hips", "双手叉腰"),
            ("neutral", "恢复中性"),
        ]

        print("-" * 50)
        print("开始测试手动控制...")
        print("-" * 50)

        for gesture, desc in gestures:
            print(f"  -> {gesture} ({desc})")
            avatar.vmc.set_gesture(gesture)
            await asyncio.sleep(2)

        print()
        print("测试完成!")
        print()

        print("5 秒后关闭...")
        await asyncio.sleep(5)

    except Exception as e:
        print()
        print("=" * 50)
        print(f"[ERROR] 测试失败：{e}")
        print("=" * 50)

    finally:
        await avatar.shutdown()
        print("[INFO] 虚拟形象已关闭")


if __name__ == "__main__":
    print("请选择测试模式:")
    print("  1. 情绪驱动手势 (自动根据文本情绪做手势)")
    print("  2. 手动控制手势 (按顺序展示所有手势)")
    print()

    try:
        choice = input("请输入选项 (1/2): ").strip()
    except EOFError:
        choice = "1"  # 默认情绪驱动测试

    if choice == "2":
        asyncio.run(test_manual_gestures())
    else:
        asyncio.run(test_emotion_gestures())
