# -*- coding: utf-8 -*-
"""补丁 5：惊讶表情映射到模型的自定义表情 Star（模型无 Surprised 预设）"""
import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\shwsw\Desktop\mybot")


def patch(rel, subs):
    p = ROOT / rel
    raw = p.read_bytes().decode("utf-8")
    n_lf = raw.count("\n")
    n_crlf = raw.count("\r\n")
    if n_crlf > 0 and n_crlf != n_lf:
        sys.exit(f"FAIL {rel}: 混合换行符，中止以免破坏文件")
    use_crlf = n_crlf > 0
    text = raw.replace("\r\n", "\n")
    for i, (old, new) in enumerate(subs):
        n = text.count(old)
        if n != 1:
            sys.exit(f"FAIL {rel} sub#{i}: 期望命中 1 处，实际 {n} 处: {old[:60]!r}")
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if use_crlf else text
    p.write_bytes(out.encode("utf-8"))
    print(f"OK {rel}: 应用 {len(subs)} 处修改（{'CRLF' if use_crlf else 'LF'}）")


patch("core/vmc_client.py", [
    (
        """    "surprised": ["surprised", "Surprised"],""",
        """    # Chocolat.vrm（VRM 0.x）没有 Surprised 预设；"Star"（星目）是该模型的
    # 自定义表情，作为惊讶的视觉替代，其他模型无此键时会被忽略
    "surprised": ["surprised", "Surprised", "Star"],""",
    ),
])

# ---------- 自测 ----------
sys.path.insert(0, str(ROOT))
import importlib
import core.vmc_client as vc
importlib.reload(vc)

client = vc.VMCClient("127.0.0.1", 1)  # 端口 1 只用于构造，不发真实数据到 Warudo
client.set_expression("surprised", 1.0)
assert client.state.get("Star") == 1.0, "Star 键未被置位"
assert client.state.get("joy") == 0.0
assert client.state.get("Joy") == 0.0
client.set_expression("happy", 1.0)
assert client.state.get("Star") == 0.0, "切换后 Star 未清零"
assert client.state.get("Joy") == 1.0
client.close()
print("SELF-TEST OK")
