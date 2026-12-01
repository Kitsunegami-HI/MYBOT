# -*- coding: utf-8 -*-
"""临时脚本：解析 Chocolat.vrm，列出模型支持的表情预设"""
import os, struct, json, sys

# 用法：python _inspect_vrm.py [vrm 文件路径]，默认解析项目内的 static/vrm/Chocolat.vrm
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "static", "vrm", "Chocolat.vrm")
data = open(path, "rb").read()
print("魔数:", data[:4], "大小:", len(data) // 1024, "KB")
version, total = struct.unpack_from("<II", data, 4)
print("glTF 版本:", version)

offset = 12
doc = None
while offset < len(data):
    length, ctype = struct.unpack_from("<II", data, offset)
    if ctype == 0x4E4F534A:  # JSON
        doc = json.loads(data[offset + 8: offset + 8 + length])
    offset += 8 + length

ext = doc.get("extensions", {})
vrm_keys = [k for k in ext if "vrm" in k.lower()]
print("VRM 相关扩展键:", vrm_keys)

if "VRM" in ext:
    print("=== VRM 0.x 模型 ===")
    groups = ext["VRM"].get("blendShapeMaster", {}).get("blendShapeGroups", [])
    for g in groups:
        binds = g.get("binds", [])
        print(f"  preset={g.get('presetName')!r:18} name={g.get('name')!r:24} binds数={len(binds)} isBinary={g.get('isBinary', False)}")
    # 顺带看 humanDescription 骨骼数，确认模型完整
    humanoid = ext["VRM"].get("humanoid", {}).get("humanBones", [])
    print(f"  人形骨骼数: {len(humanoid)}")
elif "VRMC_vrm" in ext:
    print("=== VRM 1.0 模型 ===")
    exprs = ext["VRMC_vrm"].get("expressions", {})
    presets = exprs.get("preset", {})
    custom = exprs.get("custom", {})
    for k, v in presets.items():
        print(f"  preset {k}: morphTargetBinds数={len(v.get('morphTargetBinds', []))}")
    for k, v in custom.items():
        print(f"  custom {k}: morphTargetBinds数={len(v.get('morphTargetBinds', []))}")

# 同时列出 mesh 里的原始 morph target 名称（VRM 0.x 存索引，需要从 meshes 查名字）
meshes = doc.get("meshes", [])
morph_names = set()
for m in meshes:
    for prim in m.get("primitives", []):
        tg = prim.get("targets", [])
        names = prim.get("extras", {}).get("targetNames", [])
        morph_names.update(names)
print("mesh extras 中的 morph target 名称:", sorted(morph_names) if morph_names else "（无 extras.targetNames）")
