"""
虚拟形象（口型 / 表情 / 动作）配置的统一入口。

读取顺序（后者覆盖前者）：
  1. 本文件里的 DEFAULTS（所有可调参数的默认值，都有注释说明）
  2. config/avatar_config.yaml（随仓库提供、带注释的虚拟形象配置文件）
  3. config/agents.yaml 里同名的 vmc / lipsync / expression / vrm 段（控制台保存的配置）

所有数值都会做类型和范围校验，非法值打印警告并回退默认值，不会让程序起不来。
旧版 avatar_config.yaml 的 `avatar:` 段（vmc_ip / enable_blink / stream_hz 等）会被自动换算。
"""
from __future__ import annotations

import copy
import logging
import math
import os
from typing import Any, Dict, Optional

import yaml

logger = logging.getLogger(__name__)
_warned = set()


def _warn_once(msg: str, *args):
    """配置每次重载都会校验，同一条警告只打印一次，避免刷屏"""
    text = msg % args if args else msg
    if text not in _warned:
        _warned.add(text)
        logger.warning(text)

AVATAR_CONFIG_PATH = os.path.join("config", "avatar_config.yaml")
SECTIONS = ("vmc", "lipsync", "expression", "vrm")

CDN_LIBS = {
    "three": "https://cdn.jsdelivr.net/npm/three@0.169.0/build/three.module.js",
    "three_addons": "https://cdn.jsdelivr.net/npm/three@0.169.0/examples/jsm/",
    "three_vrm": "https://cdn.jsdelivr.net/npm/@pixiv/three-vrm@3/lib/three-vrm.module.min.js",
    "three_vrm_animation": "https://cdn.jsdelivr.net/npm/@pixiv/three-vrm-animation@3/lib/three-vrm-animation.module.min.js",
}
# 离线用：把库文件放到这些位置就会自动改用本地文件（见 docs/AVATAR_CONFIG.md）
LOCAL_LIBS = {
    "three": "static/lib/three/build/three.module.js",
    "three_addons": "static/lib/three/examples/jsm/",
    "three_vrm": "static/lib/three-vrm/three-vrm.module.min.js",
    "three_vrm_animation": "static/lib/three-vrm-animation/three-vrm-animation.module.min.js",
}

DEFAULTS: Dict[str, Dict[str, Any]] = {
    "vmc": {
        "enabled": True,
        "ip": "127.0.0.1",
        "port": 39539,
        "stream_hz": 60.0,
        "blendshape_style": "vrm0",          # vrm0 | vrm1 | all
        "send_bones": False,
        "auto_blink": True,
        "blink_interval": [2.0, 5.5],        # 两次眨眼的随机间隔（秒）
        "blink_duration": 0.16,              # 一次眨眼时长（秒）
        "double_blink_chance": 0.12,         # 连眨两下的概率
        "idle_motion": True,
        "breathing": True,
        "expression_hold": 4.0,
        "expression_tail": 1.5,
        "expression_switch_speed": 7.0,      # 表情切入速度（1/秒，越大越快）
        "expression_fade_speed": 3.0,        # 回落到中性的速度
        "talking_expression_scale": 0.7,
        "expression_weights": {},
        "expression_names": {},
        "viseme_attack_rate": 35.0,          # 口型张开速度
        "viseme_release_rate": 18.0,         # 口型闭合速度
        "viseme_timeout": 0.25,              # 多久收不到口型数据就自动闭嘴（秒）
        "full_refresh_interval": 1.0,        # 全量重发间隔（秒），Warudo 重启后能自动恢复
        "gesture_overrides": {},
        "error_log_interval": 30.0,          # 发送失败时日志的最短间隔（秒），避免刷屏
    },
    "lipsync": {
        "audio_latency": 0.06,
        "gain": 1.0,
        "min_open": 0.0,
        "noise_floor_db": -45.0,
        "dynamic_range_db": 30.0,
        "attack": 0.035,
        "release": 0.09,
        "use_vowels": True,
        "formant_scale": 1.0,
        "vowel_sharpness": 6.0,
        "vowel_smoothing": 0.05,             # 元音口型切换平滑（秒）
        "fps": 60.0,
        "push_to_web": True,
        "web_push_fps": 30.0,
        "fallback": "rhythm",                # 音频分析失败时：rhythm（按音节节奏开合）| off（不动嘴）
        "mixer_buffer": 1024,                # pygame 播放缓冲，小=延迟低，太小可能爆音
        "web_mode": "browser",               # 网页口型：browser（浏览器 Web Audio 五元音分析）| server（用服务端算好的权重）
        "browser_lead": 0.25,                # browser 模式下提前多久把音频发给网页（秒），给网页下载+解码留时间
    },
    "expression": {
        "prompt_hint": True,
        "detect": True,                      # 没有 {{expr}} 标签时是否用关键词识别
        "detect_threshold": 1.5,             # 识别门槛，越大越保守
        "hold": 4.0,                         # 网页端最短保持（秒）
        "tail": 1.5,                         # 网页端说完话后保持（秒）
        "default_intensity": 1.0,            # 标签没写强度时的默认强度
    },
    "vrm": {
        "enabled": False,
        "model_path": "static/vrm/Chocolat.vrm",
        "fallback_model": "",                # 主模型不存在时用哪个；留空则自动找 static/vrm 下第一个 .vrm
        "scale": 1.0,
        "x_offset": 0.0,
        "y_offset": 0.0,
        "background_transparent": True,
        "camera_fov": 30.0,
        "camera_position": [0.0, 1.3, 3.0],
        "camera_target": [0.0, 1.0, 0.0],
        "light_intensity": 1.0,
        "look_at": "auto",                   # auto（OBS 看镜头，调试页跟随鼠标）| camera | mouse | none
        "crossfade": 0.4,
        "idle_animation": "idle",
        "procedural_idle": True,             # 没有 idle 动作文件时用程序化待机
        "animations": {},
        "procedural_fallback": {             # 动作文件缺失/损坏时用哪个程序化动作代替
            "idle": "idle", "greet": "wave", "dance1": "dance", "dance2": "dance",
            "kami": "dance", "doodle": "dance", "wave": "wave", "nod": "nod", "shake": "shake",
            "think": "think",
        },
        "expression_names": {},
        "expression_fallback": {             # 模型缺某个表情时用哪个代替 [表情, 强度]
            "surprised": ["happy", 0.35],
            "relaxed": ["happy", 0.5],
        },
        "talking_expression_scale": 0.7,
        "relax_expression_overrides": True,
        "jaw_fallback": True,                # 模型没有口型表情时用下巴骨骼张嘴
        "jaw_max_angle": 0.25,               # 下巴最大张开角度（弧度）
        "blink_interval": [2.0, 5.5],
        "blink_duration": 0.16,
        "viseme_attack_rate": 35.0,
        "viseme_release_rate": 18.0,
        "viseme_timeout": 0.3,               # 多久收不到口型数据自动闭嘴（秒）
        "expression_switch_speed": 7.0,
        "expression_fade_speed": 4.0,
        "libs": {},                          # 覆盖 three.js / three-vrm 的加载地址
        # ---- 动作标签（AI 回复里的 [wave] 等）----
        "action_tags": {                     # 标签 → 动作 ID（动作 ID 见 animations / 内置表）
            "wave": "wave", "nod": "nod", "shake": "shake", "greet": "greet", "think": "think",
            "dance": "dance1", "挥手": "wave", "点头": "nod", "摇头": "shake",
        },
        "action_prompt_hint": True,          # 自动告诉主 AI 可用的动作标签
        "thinking_animation": "think",       # 等 AI 回复时播放的动作 ID；留空 = 不做思考动作
        # ---- 眨眼 / 视线 ----
        "auto_blink": True,
        "double_blink_chance": 0.12,         # 连眨两下的概率
        "saccade": True,                     # 待机眼动：视线在目标附近随机小跳动
        "saccade_interval": [0.6, 2.4],      # 眼动间隔范围（秒）
        "saccade_range": 0.06,               # 眼动幅度（米，视线目标点的偏移）
        "look_at_speed": 8.0,                # 视线跟随速度（越大越快）
        "mouse_idle_return": 3.0,            # 鼠标多少秒不动后视线回到镜头（0 = 一直跟鼠标）
        # ---- 浏览器端口型（lipsync.web_mode: browser 时生效）----
        "browser_audio_volume": 0.0,         # 网页里播放 TTS 的音量：0 = 只分析不出声（声音由本机播放），1 = 网页出声
        "lipsync_fft_size": 2048,            # 频谱分析窗口：1024 / 2048 / 4096，越大越准但反应略慢
    },
}

# 数值范围：(最小, 最大)
RANGES = {
    ("vmc", "port"): (1, 65535), ("vmc", "stream_hz"): (10, 120),
    ("vmc", "blink_duration"): (0.05, 1.0), ("vmc", "double_blink_chance"): (0, 1),
    ("vmc", "expression_hold"): (0, 600), ("vmc", "expression_tail"): (0, 60),
    ("vmc", "expression_switch_speed"): (0.5, 50), ("vmc", "expression_fade_speed"): (0.2, 50),
    ("vmc", "talking_expression_scale"): (0, 1), ("vmc", "viseme_attack_rate"): (1, 100),
    ("vmc", "viseme_release_rate"): (1, 100), ("vmc", "viseme_timeout"): (0.05, 5),
    ("vmc", "full_refresh_interval"): (0.2, 30), ("vmc", "error_log_interval"): (1, 3600),
    ("lipsync", "audio_latency"): (-1, 2), ("lipsync", "gain"): (0, 3), ("lipsync", "min_open"): (0, 1),
    ("lipsync", "noise_floor_db"): (-90, -10), ("lipsync", "dynamic_range_db"): (6, 80),
    ("lipsync", "attack"): (0.005, 1), ("lipsync", "release"): (0.005, 2),
    ("lipsync", "formant_scale"): (0.6, 1.6), ("lipsync", "vowel_sharpness"): (0.5, 30), ("lipsync", "vowel_smoothing"): (0.005, 0.5),
    ("lipsync", "fps"): (15, 120), ("lipsync", "web_push_fps"): (5, 60), ("lipsync", "mixer_buffer"): (256, 8192),
    ("expression", "detect_threshold"): (0, 20), ("expression", "hold"): (0, 600),
    ("expression", "tail"): (0, 60), ("expression", "default_intensity"): (0, 1),
    ("vrm", "scale"): (0.01, 100), ("vrm", "camera_fov"): (5, 120), ("vrm", "light_intensity"): (0, 10),
    ("vrm", "crossfade"): (0, 5), ("vrm", "talking_expression_scale"): (0, 1),
    ("vrm", "jaw_max_angle"): (0, 1.2), ("vrm", "blink_duration"): (0.05, 1.0),
    ("vrm", "viseme_attack_rate"): (1, 100), ("vrm", "viseme_release_rate"): (1, 100), ("vrm", "viseme_timeout"): (0.05, 5),
    ("vrm", "expression_switch_speed"): (0.5, 50), ("vrm", "expression_fade_speed"): (0.2, 50),
    ("lipsync", "browser_lead"): (0, 2),
    ("vrm", "double_blink_chance"): (0, 1), ("vrm", "saccade_range"): (0, 0.5),
    ("vrm", "look_at_speed"): (0.5, 50), ("vrm", "mouse_idle_return"): (0, 600),
    ("vrm", "browser_audio_volume"): (0, 1), ("vrm", "lipsync_fft_size"): (256, 8192),
}
CHOICES = {
    ("vmc", "blendshape_style"): ("vrm0", "vrm1", "all"),
    ("lipsync", "fallback"): ("rhythm", "off"),
    ("lipsync", "web_mode"): ("browser", "server"),
    ("vrm", "look_at"): ("auto", "camera", "mouse", "none"),
}

# 旧版 avatar_config.yaml 的 avatar: 段 → 新配置
_LEGACY_AVATAR_KEYS = {
    "vmc_ip": ("vmc", "ip"), "vmc_port": ("vmc", "port"), "stream_hz": ("vmc", "stream_hz"),
    "enable_idle": ("vmc", "idle_motion"), "enable_breathing": ("vmc", "breathing"),
    "enable_blink": ("vmc", "auto_blink"),
}


def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _read_yaml(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return data if isinstance(data, dict) else {}
    except Exception as e:
        _warn_once("读取 %s 失败，忽略：%s", path, e)
        return {}


def _coerce(section: str, key: str, value: Any, default: Any) -> Any:
    """按默认值的类型做转换 + 范围/取值校验，失败回退默认值"""
    try:
        if isinstance(default, bool):
            if isinstance(value, str):
                v = value.strip().lower() in ("1", "true", "yes", "on")
            else:
                v = bool(value)
        elif isinstance(default, int) and not isinstance(default, bool):
            v = int(float(value))
        elif isinstance(default, float):
            v = float(value)
        elif isinstance(default, list):
            v = [float(x) for x in value]
            if len(v) != len(default):
                raise ValueError("长度应为 %d" % len(default))
            if key in ("blink_interval", "saccade_interval"):
                lo, hi = sorted(max(0.2, x) for x in v)
                v = [lo, max(hi, lo + 0.1)]
        elif isinstance(default, dict):
            if value is None:
                v = {}
            elif not isinstance(value, dict):
                raise ValueError("应为键值对")
            else:
                v = value
            if key == "action_tags":
                v = _clean_action_tags(section, v, default)
        else:
            v = "" if value is None else str(value)
    except (TypeError, ValueError) as e:
        _warn_once("[虚拟形象配置] %s.%s=%r 无效（%s），使用默认值 %r", section, key, value, e, default)
        return copy.deepcopy(default)
    if key == "lipsync_fft_size" and isinstance(v, int):
        # AnalyserNode 只接受 2 的幂：取最接近的
        p = 1 << max(8, min(13, round(math.log2(max(1, v)))))
        if p != v:
            _warn_once("[虚拟形象配置] %s.%s=%r 必须是 2 的幂，已改为 %r", section, key, v, p)
        v = p
    rng = RANGES.get((section, key))
    if rng and isinstance(v, (int, float)) and not isinstance(v, bool):
        lo, hi = rng
        if not lo <= v <= hi:
            clamped = max(lo, min(hi, v))
            _warn_once("[虚拟形象配置] %s.%s=%r 超出范围 [%s, %s]，已改为 %r", section, key, v, lo, hi, clamped)
            v = type(v)(clamped)
    ch = CHOICES.get((section, key))
    if ch and str(v).lower() not in ch:
        _warn_once("[虚拟形象配置] %s.%s=%r 只能是 %s，使用默认值 %r", section, key, v, "/".join(ch), default)
        v = default
    elif ch:
        v = str(v).lower()
    return v


def _clean_action_tags(section: str, value: dict, default: dict) -> dict:
    """动作标签表：键是标签名（不含方括号，不能有空格/方括号/花括号，最长 24 字），值是动作 ID。坏项警告后丢弃"""
    out = {}
    for k, v in value.items():
        name = str(k if k is not None else "").strip().lower()
        target = str(v if v is not None else "").strip()
        if name and not target:
            continue          # 值留空 / null = 删除这个标签（包括内置标签）
        if not name or not target or len(name) > 24 or any(c in name for c in "[]{} \t\n"):
            _warn_once("[虚拟形象配置] %s.action_tags 里的 %r: %r 无效，已忽略", section, k, v)
            continue
        out[name] = target
    return out


def load_avatar_settings(main_config: Optional[dict] = None, avatar_path: str = AVATAR_CONFIG_PATH) -> Dict[str, dict]:
    """返回校验后的 {vmc, lipsync, expression, vrm} 配置"""
    layered = copy.deepcopy(DEFAULTS)
    file_cfg = _read_yaml(avatar_path)

    legacy = file_cfg.get("avatar") if isinstance(file_cfg.get("avatar"), dict) else {}
    for old, (sec, key) in _LEGACY_AVATAR_KEYS.items():
        if old in legacy:
            layered[sec][key] = legacy[old]
    if "blink_interval_min" in legacy or "blink_interval_max" in legacy:
        layered["vmc"]["blink_interval"] = [legacy.get("blink_interval_min", 2.0),
                                            legacy.get("blink_interval_max", 5.5)]

    for src in (file_cfg, main_config or {}):
        for sec in SECTIONS:
            part = src.get(sec)
            if isinstance(part, dict):
                layered[sec] = _deep_merge(layered[sec], part)

    out: Dict[str, dict] = {}
    for sec in SECTIONS:
        result = {}
        for key, value in layered[sec].items():
            if key in DEFAULTS[sec]:
                result[key] = _coerce(sec, key, value, DEFAULTS[sec][key])
            else:
                result[key] = value   # 未知键原样保留（向前兼容）
        out[sec] = result
    return out


def resolve_vrm_model(vrm_cfg: dict) -> Optional[str]:
    """返回实际可用的模型路径（相对项目根，正斜杠）。主模型不存在时依次尝试 fallback_model、static/vrm 下第一个 .vrm"""
    def ok(p: str) -> Optional[str]:
        p = str(p or "").replace("\\", "/").lstrip("/")
        if p and ".." not in p and p.startswith("static/") and p.lower().endswith(".vrm") and os.path.isfile(p):
            return p
        return None
    found = ok(vrm_cfg.get("model_path")) or ok(vrm_cfg.get("fallback_model"))
    if found:
        return found
    try:
        for name in sorted(os.listdir("static/vrm")):
            if name.lower().endswith(".vrm"):
                _warn_once("[VRM] 配置的模型 %s 不存在，改用 static/vrm/%s", vrm_cfg.get("model_path"), name)
                return "static/vrm/" + name
    except OSError:
        pass
    return None


def resolve_libs(vrm_cfg: dict) -> Dict[str, str]:
    """前端库地址：配置覆盖 > 本地 static/lib > CDN"""
    libs = {}
    custom = vrm_cfg.get("libs") or {}
    for key, cdn in CDN_LIBS.items():
        if custom.get(key):
            libs[key] = str(custom[key])
        elif os.path.exists(LOCAL_LIBS[key]):
            libs[key] = "/" + LOCAL_LIBS[key]
        else:
            libs[key] = cdn
    return libs
