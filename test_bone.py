#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VMC 骨骼控制测试脚本
向 Warudo (VMC 端口 39539) 发送骨骼旋转命令，测试哪些骨骼名有效
"""

import socket
import struct
import time

# ==================== OSC 打包函数 ====================

def osc_string(s: str) -> bytes:
    """返回 OSC 字符串（4字节对齐）"""
    data = s.encode('utf-8') + b'\x00'
    pad = (4 - (len(data) % 4)) % 4
    return data + b'\x00' * pad

def osc_message(address: str, *args) -> bytes:
    """
    构建一条 OSC 消息
    支持参数类型：字符串(s)，浮点数(f)
    """
    # 地址
    msg = osc_string(address)
    # 类型标签
    type_tags = ',' + ''.join(['s' if isinstance(a, str) else 'f' for a in args])
    msg += osc_string(type_tags)
    # 参数
    for a in args:
        if isinstance(a, str):
            msg += osc_string(a)
        elif isinstance(a, (int, float)):
            msg += struct.pack('>f', float(a))
        else:
            raise TypeError(f"不支持的类型: {type(a)}")
    return msg

def osc_bundle(*messages: bytes) -> bytes:
    """打包成 OSC Bundle（立即执行）"""
    bundle = b'#bundle\x00' + struct.pack('>Q', 1)  # 时间戳=1 表示立即
    for m in messages:
        bundle += struct.pack('>I', len(m)) + m
    return bundle

# ==================== 发送骨骼命令 ====================

def send_bone_rotation(bone_name: str, qx: float, qy: float, qz: float, qw: float,
                       px: float = 0.0, py: float = 0.0, pz: float = 0.0):
    """
    发送单个骨骼的旋转（四元数）
    - bone_name: 骨骼名称（如 "Head"）
    - qx,qy,qz,qw: 四元数
    - px,py,pz: 位置（通常为0）
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # 构建 OSC 消息: /VMC/Ext/Bone/Pos 参数: (骨骼名, px, py, pz, qx, qy, qz, qw)
    msg = osc_message('/VMC/Ext/Bone/Pos', bone_name, px, py, pz, qx, qy, qz, qw)
    bundle = osc_bundle(msg)
    sock.sendto(bundle, ('127.0.0.1', 39539))
    sock.close()

# ==================== 测试动作 ====================

def test_gesture(gesture_name: str, bone: str, qx: float, qy: float, qz: float, qw: float,
                 duration: float = 0.8):
    """执行一个动作：发送旋转，等待 duration 秒，然后复位"""
    print(f"▶️ 测试 {gesture_name} 骨骼: {bone}")
    # 发送目标旋转
    send_bone_rotation(bone, qx, qy, qz, qw)
    time.sleep(duration)
    # 复位（四元数单位）
    send_bone_rotation(bone, 0.0, 0.0, 0.0, 1.0)
    time.sleep(0.2)

def main():
    print("=" * 50)
    print("VMC 骨骼测试 - 请观察 Warudo 皮套反应")
    print("=" * 50)
    
    # 定义要测试的骨骼和动作（骨骼名，四元数）
    # 绕 X 轴旋转 15 度（低头）
    # 绕 Y 轴旋转 20 度（转头）
    # 绕 Z 轴旋转 -20 度（歪头）
    tests = [
        # 头部相关
        ("Head 低头", "Head", 0.1305, 0.0, 0.0, 0.9914),   # 绕X轴 +15°
        ("Head 转头", "Head", 0.0, 0.1736, 0.0, 0.9848),   # 绕Y轴 +20°
        ("Head 歪头", "Head", 0.0, 0.0, -0.1736, 0.9848), # 绕Z轴 -20°
        # 颈部
        ("Neck 低头", "Neck", 0.1305, 0.0, 0.0, 0.9914),
        # 常见非标准名
        ("J_Bip_C_Head 低头", "J_Bip_C_Head", 0.1305, 0.0, 0.0, 0.9914),
        # 上半身
        ("Spine 前倾", "Spine", 0.0872, 0.0, 0.0, 0.9962),  # 绕X轴 +10°
        ("UpperChest 前倾", "UpperChest", 0.0872, 0.0, 0.0, 0.9962),
        # 右手臂
        ("RightUpperArm 上举", "RightUpperArm", 0.0, 0.0, -0.2588, 0.9659),  # 绕Z轴 -30°
        ("RightLowerArm 弯曲", "RightLowerArm", 0.0, 0.0, -0.2588, 0.9659),
        # 左手臂
        ("LeftUpperArm 上举", "LeftUpperArm", 0.0, 0.0, 0.2588, 0.9659),
    ]
    
    input("准备就绪，按 Enter 开始测试...")
    
    for name, bone, qx, qy, qz, qw in tests:
        test_gesture(name, bone, qx, qy, qz, qw, duration=1.0)
        print("---")
    
    # 最后所有骨骼复位
    print("🔄 全部复位")
    for _, bone, _, _, _, _ in tests:
        # 只复位用到的骨骼（去重）
        send_bone_rotation(bone, 0.0, 0.0, 0.0, 1.0)
    
    print("✅ 测试完成！请记录哪个骨骼动了（以及动作名称）")

if __name__ == "__main__":
    main()