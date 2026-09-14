# test_keypress.py
import pyautogui
import time
import pygetwindow as gw

print("=" * 50)
print("🧪 测试 Warudo 按键控制表情")
print("=" * 50)
print("请确保：")
print("1. Warudo 正在运行")
print("2. Warudo 已绑定按键：")
print("   Alt+1 → Joy")
print("   Alt+2 → Angry")
print("   Alt+3 → Sorrow")
print("   Alt+4 → Fun")
print("   Alt+5 → W")
print("   Alt+6 → Cat")
print("   Alt+7 → Star")
print("3. Warudo 窗口在前台（激活状态）")
print("=" * 50)

input("按 Enter 开始测试...")

# 激活 Warudo 窗口
print("\n🔍 正在激活 Warudo 窗口...")
try:
    warudo_windows = gw.getWindowsWithTitle("Warudo")
    if warudo_windows:
        warudo_windows[0].activate()
        time.sleep(0.3)
        print("✅ Warudo 窗口已激活")
    else:
        print("⚠️ 未找到 Warudo 窗口，请手动激活")
except Exception as e:
    print(f"⚠️ 激活失败: {e}，请手动激活 Warudo 窗口")

# 按键列表（表情名称，按键组合）
keys = [
    ("Joy", "1"),
    ("Angry", "2"),
    ("Sorrow", "3"),
    ("Fun", "4"),
    ("W", "5"),
    ("Cat", "6"),
    ("Star", "7"),
]

print("\n⏳ 开始依次按键...\n")
for i, (name, key) in enumerate(keys, 1):
    print(f"第 {i} 步: 触发 Alt+{key} → {name}")
    pyautogui.hotkey('alt', key)
    time.sleep(1.5)  # 每个表情间隔1.5秒

print("\n✅ 测试完成！")
print("观察 Warudo 皮套是否依次做了 Joy → Angry → Sorrow → Fun → W → Cat → Star 表情。")