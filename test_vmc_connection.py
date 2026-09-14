"""
VMC 连接快速测试脚本
用于验证 Warudo/VSeeFace 是否正确连接

使用方法:
1. 先启动 Warudo 或 VSeeFace
2. 启用 VMC 协议 (端口 39539)
3. 运行此脚本: python test_vmc_connection.py
4. 观察皮套是否有反应
"""

import time
from core.vmc_client import EnhancedVMCClient


def test_connection():
    """测试 VMC 连接"""
    print("=" * 50)
    print("VMC 虚拟形象连接测试")
    print("=" * 50)
    print()
    print("请确保:")
    print("  [OK] Warudo 或 VSeeFace 已启动")
    print("  [OK] VMC 协议已启用 (端口 39539)")
    print("  [OK] 虚拟模型已加载")
    print()
    print("3 秒后开始测试...")
    time.sleep(3)

    try:
        # 创建客户端
        client = EnhancedVMCClient(
            ip="127.0.0.1",
            port=39539,
            enable_idle=True,
            enable_breathing=True,
            enable_blink=True,
            enable_saccade=True
        )

        print("[OK] VMC 连接成功!")
        print()

        # 测试 1: 基础表情
        print("-" * 30)
        print("测试 1: 基础表情序列")
        print("-" * 30)

        expressions = [
            ("neutral", "中性表情"),
            ("happy", "开心"),
            ("excited", "兴奋"),
            ("surprised", "惊讶"),
            ("love", "爱意"),
            ("embarrassed", "害羞"),
            ("angry", "生气"),
            ("sad", "难过"),
            ("neutral", "恢复中性"),
        ]

        for emo, desc in expressions:
            print(f"  -> {emo} ({desc})")
            client.set_expression(emo, 1.0, transition=0.3)
            time.sleep(1.5)

        print()

        # 测试 2: 口型同步
        print("-" * 30)
        print("测试 2: 口型同步")
        print("-" * 30)

        visemes = ["aa", "ih", "ou", "ee", "oh", "nn"]
        for v in visemes:
            print(f"  -> 口型：{v}")
            client.add_viseme(v, 0.8)
            time.sleep(0.3)

        print()

        # 测试 3: 说话状态
        print("-" * 30)
        print("测试 3: 说话状态 (呼吸加快)")
        print("-" * 30)

        print("  -> 开始说话")
        client.set_talking(True)
        time.sleep(3)

        print("  -> 结束说话")
        client.set_talking(False)
        time.sleep(2)

        print()

        # 测试 4: 强制眨眼
        print("-" * 30)
        print("测试 4: 强制眨眼")
        print("-" * 30)

        for i in range(3):
            print(f"  -> 眨眼 {i+1}/3")
            client.force_blink()
            time.sleep(1)

        print()

        # 测试 5: 手臂动作 (新增)
        print("-" * 30)
        print("测试 5: 手臂动作")
        print("-" * 30)

        gestures = [
            ("neutral", "中性姿势"),
            ("wave_right", "右手挥手"),
            ("wave_left", "左手挥手"),
            ("wave_both", "双手挥手"),
            ("pray", "双手合十"),
            ("point_right", "右手指引"),
            ("point_left", "左手指引"),
            ("heart_both", "双手比心"),
            ("arms_crossed", "交叉手臂"),
            ("neutral", "恢复中性"),
        ]

        for gesture, desc in gestures:
            print(f"  -> {gesture} ({desc})")
            client.set_gesture(gesture)
            time.sleep(2)

        print()

        # 测试完成
        print("=" * 50)
        print("所有测试完成!")
        print("=" * 50)
        print()
        print("如果皮套没有反应，请检查:")
        print("  1. Warudo/VSeeFace 是否已启动")
        print("  2. VMC 协议是否启用 (设置 -> OSC/VMC)")
        print("  3. 端口是否为 39539")
        print("  4. 防火墙是否阻止了 OSC 连接")
        print()

        print("5 秒后关闭客户端...")
        time.sleep(5)
        client.close()

    except Exception as e:
        print()
        print("=" * 50)
        print(f"[ERROR] 测试失败：{e}")
        print("=" * 50)
        print()
        print("常见错误排查:")
        print("  1. 如果看到 Connection refused: Warudo/VSeeFace 未启动或 VMC 未启用")
        print("  2. 如果皮套不动：检查模型是否有对应的 BlendShape")
        print("  3. 如果报错 unknown blendshape: 模型表情名称不匹配，需要调整别名映射")


if __name__ == "__main__":
    test_connection()
