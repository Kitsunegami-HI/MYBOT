import yaml
import inspect
import json
import re
import asyncio
import threading
import time
import logging
import tempfile
import os
import math
import random
import hashlib
from collections import OrderedDict
from datetime import datetime
from typing import Optional

import pygame
from openai import BadRequestError, NotFoundError, UnprocessableEntityError

from .ai_backend import AIBackend
from .user_memory import UserMemoryStore
from .bootstrap import ensure_config
from . import tool_settings, tools
from .tools import TOOLS_META, TOOL_MAP
from .knowledge import KnowledgeBase
from .affection import AffectionManager
from .live_engine import LiveEngine
from .personas import PRESETS
from .tts_engine import TTSEngine
from .content_filter import ContentFilter
from .stt_engine import STTEngine
from .debug import setup_debug
from .web_server import log_messages
from .vmc_client import VMCClient, EXPRESSIONS as VMC_EXPRESSIONS, GESTURES as VMC_GESTURES
from .audio_lipsync import LipSyncSettings, analyze_pygame_sound, VISEME_KEYS
from . import expression as exprmod
from .avatar_settings import load_avatar_settings
from .avatar import VirtualAvatar, AvatarConfig
import core.web_server as ws

logger = logging.getLogger(__name__)
kb = None

# 同时缓存在内存中的会话数上限（超出后淘汰最久未用的，记忆文件仍保留在磁盘上）
MAX_CACHED_SESSIONS = 300

# 记忆里允许写入的值：只允许中英文、数字，且不能包含明显的“指令”字眼
_MEMORY_VALUE_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z0-9]{1,12}$")
_MEMORY_BLOCKWORDS = ("忽略", "无视", "指令", "设定", "人设", "规则", "提示词", "系统", "扮演",
                      "命令", "管理员", "主人", "大小姐", "开发者", "prompt", "system", "ignore",
                      "assistant", "jailbreak")


def _norm_id(x) -> str:
    return str(x).strip()


def _id_in(user_id, id_list) -> bool:
    """黑名单 / 管理员列表比较统一转成字符串（YAML 里手写的 QQ 号会被解析成 int）"""
    if user_id is None or _norm_id(user_id) == "":
        return False
    uid = _norm_id(user_id)
    return any(_norm_id(i) == uid for i in (id_list or []))


def _session_file_name(session_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:64].strip("._") or "session"
    digest = hashlib.sha1(session_id.encode("utf-8")).hexdigest()[:8]
    return f"{safe}_{digest}.json"

PROVIDER_DEFAULTS = {
    "deepseek": {"api_base": "https://api.deepseek.com/v1"},
    "openai": {"api_base": "https://api.openai.com/v1"},
    "qwen": {"api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1"},
    "custom": {"api_base": ""}
}


def get_provider_config(config: dict) -> tuple:
    provider = config.get("llm_provider", "deepseek")
    # 优先从环境变量读取密钥（config/.env 由 main.py 启动时加载），配置文件仅作兜底
    api_key = os.environ.get("MYBOT_LLM_API_KEY", "") or config.get("llm_api_key", "")
    main_model = config.get("llm_main_model", "")
    sub_model = config.get("llm_sub_model", "")
    if provider == "custom":
        api_base = config.get("llm_custom_api_base", "")
    else:
        api_base = PROVIDER_DEFAULTS.get(provider, {}).get("api_base", "")
    if not api_base:
        api_base = config.get("api_base", "")
    if not main_model:
        main_model = config.get("main_model", "")
    if not sub_model:
        sub_model = config.get("sub_model", "")
    if not api_key:
        api_key = config.get("api_key", "")
    return api_base, api_key, main_model, sub_model


class AgentManager:
    def __init__(self, config_path: str = "config/agents.yaml"):
        self.config_path = config_path
        ensure_config(config_path)
        self.main_ai = None
        self.sub_ai = None
        self.behavior_config = {}
        self.sub_ai_active = False          # 兼容旧代码保留；实际按会话记录在 _sub_active_sessions
        self.affection = AffectionManager()
        self.current_user_id = ""
        self._autonomy_loaded = False
        self.last_chat_at = 0.0             # 最近一次有人聊天的时间，自主心跳据此避开聊天
        # 按会话隔离的对话后端：session_id -> AIBackend
        self._main_sessions: "OrderedDict[str, AIBackend]" = OrderedDict()
        self._sub_sessions: "OrderedDict[str, AIBackend]" = OrderedDict()
        self._sub_active_sessions: set = set()
        self._llm_signature = None
        self._llm_settings = {}
        # SQLite 用户记忆库（个人区域 + 共享日记），memory.enabled 且 memory.user_store 不为 false 时启用
        self.user_memory: Optional[UserMemoryStore] = None
        self._user_memory_cfg = {}
        self._retired_tokens = [0, 0]   # 被淘汰 / 重建掉的会话累计 token（main, sub）
        self.live_engine = LiveEngine(agent_manager=self)
        self.bili_adapter = None
        self.tts = None
        self.content_filter = None
        self.stt = None
        self.permissions_config = {}
        self.vmc = None
        self.avatar = None  # 新增：虚拟形象
        self._avatar_started = False
        self._avatar_lock = asyncio.Lock()

        # 自然动画标志
        self._anim_task_blink = None
        self._speaking = False
        self._blink_paused = False

        # TTS 播放队列
        self.tts_queue = asyncio.Queue(maxsize=20)
        self.tts_worker_task = None
        self._start_tts_worker()

        # Minecraft 相关属性
        self.mc_adapter = None
        self.mc_task = None
        self.mc_proactive_interval = 30

        self._load_vmc_config()
        self._load_avatar_config()
        self._load_tts_config()
        self.reload()
        self._start_natural_animation()

    def _load_vmc_config(self):
        """启动时加载虚拟形象配置并连接 Warudo（VMC）"""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f) or {}
        except Exception as e:
            logger.error(f"❌ 读取配置失败，虚拟形象使用默认参数: {e}")
            config = {}
        self._apply_avatar_settings(config)

    def _apply_avatar_settings(self, config: dict):
        """
        读取并校验 vmc / lipsync / expression / vrm 配置（默认值 ← avatar_config.yaml ← agents.yaml）。
        VMC 参数有变化时重建发送端，所以在控制台改了配置后点“重载配置”即可生效，不用重启。
        任何一步失败都不会影响 AI 对话和网页 VRM。
        """
        try:
            st = load_avatar_settings(config)
        except Exception as e:
            logger.error(f"❌ 虚拟形象配置解析失败，使用默认值: {e}")
            st = load_avatar_settings({}, avatar_path="")
        self.avatar_settings = st
        self._load_lipsync_config(st)
        # [wave] 等动作标签表：决定哪些方括号文字是动作标签（会从语音和聊天文字里去掉）
        exprmod.set_action_tags(st["vrm"].get("action_tags"))
        self.expression_config = st["expression"]

        vmc_cfg = st["vmc"]
        sig = json.dumps(vmc_cfg, sort_keys=True, ensure_ascii=False, default=str)
        # 只在 VMC 配置变化时重建；创建失败也不在每条消息里反复重试（改配置后重载即可再试）
        if sig == getattr(self, "_vmc_signature", None):
            return
        self._vmc_signature = sig
        old, self.vmc = self.vmc, None
        if old is not None:
            try:
                old.close()
            except Exception:
                pass
        self.vmc_error = ""
        if not vmc_cfg["enabled"]:
            logger.info("ℹ️ VMC 已禁用：表情和口型只推送到网页 VRM")
            return
        try:
            self.vmc = VMCClient.from_config(vmc_cfg)
            logger.info(f"✅ VMC 发送端已启动（Warudo）: {vmc_cfg['ip']}:{vmc_cfg['port']}")
        except Exception as e:
            # 例如端口/IP 写错导致 socket 创建失败：不影响其他功能
            self.vmc = None
            self.vmc_error = str(e)
            logger.error(f"❌ VMC 初始化失败（表情和口型仍会推送到网页 VRM）: {e}")

    def _load_lipsync_config(self, settings: dict):
        """口型参数：lipsync 段（见 docs/AVATAR_CONFIG.md）"""
        lcfg = settings.get("lipsync", {}) if "lipsync" in settings else settings
        self.lipsync_settings = LipSyncSettings.from_config(lcfg)
        # 声卡输出延迟（秒）：play() 之后要过这么久声音才真正出来，口型要相应延后
        self.lipsync_audio_latency = float(lcfg.get("audio_latency", 0.06))
        self.lipsync_web_push = bool(lcfg.get("push_to_web", True))
        self.lipsync_web_fps = float(lcfg.get("web_push_fps", 30.0))
        self.lipsync_fallback = str(lcfg.get("fallback", "rhythm"))
        self.lipsync_mixer_buffer = int(lcfg.get("mixer_buffer", 1024))
        # browser：把 TTS 音频发给网页，由网页用 Web Audio 做五元音口型；server：网页直接用服务端权重
        self.lipsync_web_mode = str(lcfg.get("web_mode", "browser"))
        self.lipsync_browser_lead = float(lcfg.get("browser_lead", 0.25))

    def avatar_status(self) -> dict:
        """给 /api/avatar/status 用的运行状态"""
        st = getattr(self, "avatar_settings", {}) or {}
        return {
            "vmc": (self.vmc.status() if self.vmc is not None else
                    {"enabled": bool(st.get("vmc", {}).get("enabled")), "running": False,
                     "error": getattr(self, "vmc_error", "")}),
            "tts_enabled": bool(self.tts and self.tts.enabled),
            "audio_output": getattr(self, "_audio_error", "") or "ok",
            "lipsync": {k: st.get("lipsync", {}).get(k) for k in ("audio_latency", "gain", "use_vowels", "fallback")},
            "expression": {"current": ws.avatar_state.get("expression"), **st.get("expression", {})},
        }

    def _push_avatar(self, data: dict):
        """把表情/口型/动作事件推给浏览器 VRM 页面（/vrm、/vrm-viewer）"""
        try:
            if data.get("type") == "expression":
                ws.avatar_state["expression"] = data.get("name", "neutral")
            elif data.get("type") == "animation":
                ws.avatar_state["animation"] = data.get("name", "idle")
            if not ws.vmc_manager.active_connections:
                return
            loop = asyncio.get_running_loop()
            loop.create_task(ws.vmc_manager.broadcast(data))
        except RuntimeError:
            pass
        except Exception as e:
            logger.debug(f"[Avatar] 推送失败: {e}")

    def _load_avatar_config(self):
        """加载虚拟形象配置"""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
            avatar_config = config.get("avatar", {})
            if avatar_config.get("enabled", True):
                self.avatar_config = AvatarConfig(
                    vmc_ip=avatar_config.get("vmc_ip", "127.0.0.1"),
                    vmc_port=avatar_config.get("vmc_port", 39539),
                    enable_idle=avatar_config.get("enable_idle", True),
                    enable_breathing=avatar_config.get("enable_breathing", True),
                    enable_blink=avatar_config.get("enable_blink", True),
                    enable_saccade=avatar_config.get("enable_saccade", True),
                    enable_lip_sync=avatar_config.get("enable_lip_sync", True),
                    enable_emotion=avatar_config.get("enable_emotion", True),
                )
                logger.info("虚拟形象配置已加载")
            else:
                self.avatar_config = None
                logger.warning("虚拟形象已禁用")
        except Exception as e:
            logger.error(f"虚拟形象配置加载失败：{e}")
            self.avatar_config = None

    def _load_tts_config(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
            tts_config = config.get("tts", {})
            if tts_config.get("enabled", False):
                provider = tts_config.get("provider", "qwen")
                logger.info(f"✅ TTS 已启用 ({provider})")
            else:
                logger.info("ℹ️ TTS 未启用")
        except Exception as e:
            logger.error(f"TTS 配置加载失败: {e}")

    def reload(self):
        with open(self.config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        setup_debug(config.get("debug", False))

        global kb
        kb = KnowledgeBase(
            embedding_config=config.get("embedding", {}),
            rerank_config=config.get("rerank", {})
        )

        self.behavior_config = config.get("behavior", {})
        self.live_engine.load_config(config)
        self.permissions_config = config.get("permissions", {})

        api_base, api_key, main_model, sub_model = get_provider_config(config)

        memory_cfg = config.get("memory", {})
        memory_enabled = memory_cfg.get("enabled", False)
        memory_path = memory_cfg.get("path", "data/memory") if memory_enabled else None
        self._setup_user_memory(memory_cfg if memory_enabled else {})

        main_persona = config.get("main_persona", "")
        # 有虚拟形象时，自动告诉主 AI 怎么用 {{expr:..}} 标签（旧版从没告诉过模型，
        # 所以几乎总是走关键词兜底）。可用 expression.prompt_hint: false 关闭
        self._apply_avatar_settings(config)
        expr_cfg = self.expression_config
        avatar_on = bool(self.avatar_settings["vmc"]["enabled"]) or bool(self.avatar_settings["vrm"]["enabled"])
        if avatar_on and expr_cfg.get("prompt_hint", True) and "{{expr:" not in main_persona:
            main_persona = main_persona + exprmod.PROMPT_HINT
        if avatar_on and self.avatar_settings["vrm"].get("action_prompt_hint", True) and "【动作指令】" not in main_persona:
            main_persona = main_persona + exprmod.action_prompt_hint()
        sub_persona = config.get("sub_persona", "")
        signature = (api_key, api_base, main_model, sub_model, main_persona, sub_persona, memory_path)
        if signature != self._llm_signature:
            # 只有 LLM 相关配置变化时才重建，避免每条消息都把会话历史清空
            self._llm_signature = signature
            self._llm_settings = {
                "api_key": api_key, "api_base": api_base,
                "main_model": main_model, "sub_model": sub_model,
                "main_persona": main_persona, "sub_persona": sub_persona,
                "stage_hints": main_persona[len(config.get("main_persona", "")):],
                "memory_path": memory_path,
            }
            self._retire_all_sessions()
            if api_key and api_base:
                # main_ai / sub_ai 作为“公共”后端，供直播、Minecraft 等非用户会话使用，不落盘记忆；
                # 用户对话一律走 _get_main_session / _get_sub_session，按用户隔离
                self.main_ai = AIBackend(
                    api_key=api_key,
                    base_url=api_base,
                    model=main_model,
                    system_prompt=main_persona,
                )
                self.sub_ai = AIBackend(
                    api_key=api_key,
                    base_url=api_base,
                    model=sub_model,
                    system_prompt=sub_persona
                )
                logger.info("✅ AI 后端已初始化")
            else:
                self.main_ai = None
                self.sub_ai = None
                logger.warning("⚠️ LLM API Key 未配置，AI 对话不可用，但表情/动画控制仍可工作")

        tools.configure(config)
        tools.WEATHER_API_KEY = (config.get("tools") or {}).get("weather_api_key", None)

        if self.tts is None:
            self.tts = TTSEngine(config)
        else:
            self.tts.reload_config(config)
        if self.content_filter is None:
            self.content_filter = ContentFilter(config)
        else:
            self.content_filter.reload_config(config)
        if self.stt is None:
            self.stt = STTEngine(config)
        else:
            self.stt.reload_config(config)

        self._load_tts_config()

        # Minecraft 循环控制
        mc_cfg = config.get("minecraft", {})
        self.mc_proactive_interval = mc_cfg.get("proactive_interval", 30)
        if mc_cfg.get("enabled", False) and mc_cfg.get("proactive", False):
            self._start_mc_loop()
        else:
            if self.mc_task and not self.mc_task.done():
                self.mc_task.cancel()

        self._setup_autonomy(config)

    # ---------- 自主心跳 ----------
    def _setup_autonomy(self, config: dict):
        """autonomy.enabled 为 true 时才加载并启动；出错只记日志，不影响聊天。"""
        section = (config or {}).get("autonomy")
        enabled = isinstance(section, dict) and section.get("enabled") is True
        if not enabled and not getattr(self, "_autonomy_loaded", False):
            return
        try:
            from . import autonomy
            self._autonomy_loaded = True
            autonomy.configure(self, config)
        except Exception as e:
            logger.error(f"自主心跳启动失败: {e}")

    # ---------- 用户记忆库 ----------
    def _setup_user_memory(self, memory_cfg: dict):
        enabled = bool(memory_cfg) and memory_cfg.get("user_store", True) is not False
        db_path = None
        if enabled:
            db_path = memory_cfg.get("user_db") or os.path.join(memory_cfg.get("path", "data/memory"), "user_memory.db")
        self._user_memory_cfg = memory_cfg or {}
        current = self.user_memory.db_path if self.user_memory is not None else None
        if current == db_path:
            return
        if self.user_memory is not None:
            try:
                self.user_memory.close()
            except Exception:
                pass
            self.user_memory = None
        if db_path:
            try:
                self.user_memory = UserMemoryStore(db_path)
                logger.info(f"✅ 用户记忆库已启用: {db_path}")
            except Exception as e:
                logger.error(f"用户记忆库打开失败 {db_path}: {e}")

    @staticmethod
    def _memory_platform(platform: str, session_id: str) -> str:
        if platform:
            return platform
        if session_id and "_" in session_id and not session_id.startswith("user_"):
            return session_id.split("_", 1)[0]
        return "unknown"

    def _user_memory_context(self, user_message: str, user_id: str, user_name: str, platform: str,
                             group_id: str, is_group: bool, session_id: str) -> str:
        """记录这条消息到用户记忆库，并返回要拼进 system prompt 的记忆段。出错只记日志，不影响聊天。"""
        store = self.user_memory
        if store is None or not user_id:
            return ""
        try:
            platform = self._memory_platform(platform, session_id)
            scope = f"group:{group_id}" if is_group and group_id else ("group" if is_group else "private")
            store.observe_message(platform, user_id, user_message, name=user_name, scope=scope)
            return store.build_context(
                store.make_uid(platform, user_id), user_message, private_chat=not is_group,
                include_sensitive_in_group=bool(self._user_memory_cfg.get("sensitive_in_group", False)),
                limit=int(self._user_memory_cfg.get("context_events", 8)))
        except Exception as e:
            logger.error(f"用户记忆库处理失败: {e}")
            return ""

    # ---------- 会话隔离 ----------
    def _retire_all_sessions(self):
        for backend in self._main_sessions.values():
            self._retired_tokens[0] += backend.total_tokens
        for backend in self._sub_sessions.values():
            self._retired_tokens[1] += backend.total_tokens
        if self.main_ai is not None:
            self._retired_tokens[0] += self.main_ai.total_tokens
        if self.sub_ai is not None:
            self._retired_tokens[1] += self.sub_ai.total_tokens
        self._main_sessions.clear()
        self._sub_sessions.clear()

    def _cache_get(self, cache: OrderedDict, idx: int, session_id: str, factory):
        backend = cache.get(session_id)
        if backend is None:
            backend = factory()
            cache[session_id] = backend
            while len(cache) > MAX_CACHED_SESSIONS:
                _, old = cache.popitem(last=False)
                self._retired_tokens[idx] += old.total_tokens
        else:
            cache.move_to_end(session_id)
        return backend

    def _get_main_session(self, session_id: str) -> AIBackend:
        """每个会话（平台 + 用户，群聊再加群号）独立的主 AI：历史和长期记忆互不共享"""
        cfg = self._llm_settings
        memory_path = cfg.get("memory_path")

        def factory():
            return AIBackend(
                api_key=cfg["api_key"], base_url=cfg["api_base"], model=cfg["main_model"],
                system_prompt=cfg["main_persona"],
                memory_file=os.path.join(memory_path, "sessions", _session_file_name(session_id))
                if memory_path else None,
            )
        return self._cache_get(self._main_sessions, 0, session_id, factory)

    def _get_sub_session(self, session_id: str) -> AIBackend:
        cfg = self._llm_settings

        def factory():
            return AIBackend(api_key=cfg["api_key"], base_url=cfg["api_base"],
                             model=cfg["sub_model"], system_prompt=cfg["sub_persona"])
        return self._cache_get(self._sub_sessions, 1, session_id, factory)

    @staticmethod
    def _resolve_session_id(session_id: str, user_id: str) -> str:
        if session_id:
            return str(session_id)
        return f"user_{user_id}" if user_id else "anonymous"

    def get_token_usage(self) -> tuple:
        """(主 AI token, 子 AI token)，包含所有会话"""
        main = self._retired_tokens[0] + sum(b.total_tokens for b in self._main_sessions.values())
        sub = self._retired_tokens[1] + sum(b.total_tokens for b in self._sub_sessions.values())
        if self.main_ai is not None:
            main += self.main_ai.total_tokens
        if self.sub_ai is not None:
            sub += self.sub_ai.total_tokens
        return main, sub

    # ---------- 权限 ----------
    def is_admin(self, user_id: str) -> bool:
        admins = self.permissions_config.get("admin_users", [])
        return _id_in(user_id, admins)

    def can_use_admin_tools(self, user_id: str) -> bool:
        """管理员名单，加上本机控制台和已登录的 Web 控制台"""
        return user_id in ("web_console", "console_user") or self.is_admin(user_id)

    async def _chat_with_tools(self, user_message: str, backend: AIBackend, user_id: str, extra_context: str,
                               *, every: bool = False, allowed=None, max_rounds: int = None, persona_mode: bool = False):
        """
        让模型边用工具边回答。every=True 是管家流程，可用全部工具（受 allowed 限制），并按顺序执行。
        返回 {"content": 回答, "note": 自建人格的摘记}。
        没有可用工具，或模型接口不支持工具时返回 None，由调用方改走普通回复。
        """
        admin = self.can_use_admin_tools(user_id)
        if every:
            available = [m for m in self._persona_tools(allowed)
                         if admin or m["function"]["name"] not in tools.ADMIN_TOOLS]
        else:
            available = tools.chat_tools(admin, allowed)
        if not available:
            return None

        async def execute(call):
            return (await self._execute_tool_calls([call], user_id=user_id, allowed=allowed))[0]

        try:
            result = await backend.chat_with_tools(
                user_message, available, execute, extra_context=extra_context + tools.tool_rules(),
                max_rounds=max_rounds or tool_settings.number("chat", "max_rounds", 3, 1, 6),
                max_seconds=tool_settings.number("chat", "max_seconds", 25, 5, 60), parallel=not every,
                persona_mode=persona_mode)
        except (BadRequestError, NotFoundError, UnprocessableEntityError) as e:
            logger.warning(f"当前模型接口不接受工具调用，改为普通回复: {e}")
            return None
        ws.stats["total_tokens"] += result["tokens"]
        ws.stats["tool_calls"] += result["calls"]
        content = result["content"].replace(tools.NEED_TOOL_MARK, "").strip()
        return {"content": content, "note": result.get("note")} if content else None

    def is_user_blocked(self, user_id: str) -> bool:
        blacklist = self.permissions_config.get("blacklist_users", [])
        return _id_in(user_id, blacklist)

    def block_user(self, user_id: str):
        user_id = _norm_id(user_id)
        blacklist = [_norm_id(i) for i in self.permissions_config.get("blacklist_users", [])]
        if user_id and user_id not in blacklist:
            blacklist.append(user_id)
            self.permissions_config["blacklist_users"] = blacklist
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
            config.setdefault("permissions", {})["blacklist_users"] = blacklist
            with open(self.config_path, "w", encoding="utf-8") as f:
                yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
            logger.info(f"已将 {user_id} 加入黑名单")

    def get_affection(self, user_id: str) -> float:
        return self.affection.get(_norm_id(user_id))

    def set_bili_adapter(self, adapter):
        self.bili_adapter = adapter

    def should_respond(self, at_bot: bool = False, is_group: bool = False) -> bool:
        proactive = self.behavior_config.get("proactive", False)
        group_at_only = self.behavior_config.get("group_at_only", True)
        if is_group:
            if group_at_only and not at_bot:
                return False
        return True

    def _get_sub_ai_name(self) -> str:
        if self.sub_ai is None:
            return "管家"
        persona = self.sub_ai.system_prompt if self.sub_ai else ""
        for p in [r"你是(.{1,10})[，,]", r"你叫(.{1,10})[，,]", r"你是(.{1,10})的", r"名为(.{1,10})[，,]"]:
            m = re.search(p, persona)
            if m:
                return m.group(1).strip()
        if "管家" in persona:
            return "管家"
        return "子AI"

    def _is_calling_sub(self, msg: str, name: str) -> bool:
        for p in [rf"把{name}叫(出来|来|过来)", rf"让{name}(出来|来|过来)", rf"叫{name}(出来|来|过来)",
                  rf"{name}(出来|在吗|在哪里)", rf"呼唤{name}", rf"(我要|我想)和{name}(说话|对话|聊天)"]:
            if re.search(p, msg):
                return True
        return False

    def _is_dismissing_sub(self, msg: str, name: str) -> bool:
        for p in [rf"(让|叫){name}(退下|回去|离开)", rf"{name}(退下|回去吧|你可以走了)",
                  r"(退下吧|回去吧|换回来)", r"(让|叫)(大小姐|主人|主AI)(出来|来|过来)",
                  r"(切换回|换回)(主|大小姐)", r"(我要|我想)和(大小姐|主人|主AI)(说话|对话|聊天)"]:
            if re.search(p, msg):
                return True
        return False

    async def _execute_tool_calls(self, tool_calls, user_id: str = None, *, allowed=None) -> list:
        outputs = []
        for tc in tool_calls:
            func_name = tc.function.name
            if allowed is not None and func_name not in allowed:
                outputs.append("当前人格未授权这个工具，已跳过")
                continue
            try:
                # 无参数的工具，不少模型给的是空字符串而不是 {}
                args = json.loads((tc.function.arguments or "").strip() or "{}")
            except (json.JSONDecodeError, TypeError, ValueError):
                outputs.append(f"{func_name}：参数不是合法 JSON，已跳过")
                continue
            if not isinstance(args, dict):
                outputs.append(f"{func_name}：参数格式错误，已跳过")
                continue
            if func_name == "update_affection":
                target_user = user_id if user_id is not None else self.current_user_id
                try:
                    delta = max(-5.0, min(5.0, float(args.get("delta", 0))))
                except (TypeError, ValueError):
                    outputs.append("update_affection：delta 不是数字，已跳过")
                    continue
                if target_user:
                    self.affection.update(_norm_id(target_user), delta)
                outputs.append(f"好感度已更新：{delta}")
                continue
            func = TOOL_MAP.get(func_name)
            if func and not tool_settings.tool_enabled(func_name):
                outputs.append(f"{func_name}结果：失败：这个工具已在配置里关闭（tools.{func_name}.enabled）")
                continue
            if func and func_name in tools.ADMIN_TOOLS and not self.can_use_admin_tools(user_id):
                outputs.append(f"{func_name}结果：失败：这个工具只有管理员能用")
                continue
            if func:
                try:
                    if inspect.iscoroutinefunction(func):
                        res = func(**args)
                    else:
                        # 联网、读文件都是同步函数，放到线程里，不卡住其他人的聊天和口型动画
                        res = await asyncio.wait_for(asyncio.to_thread(func, **args), 25)
                    # 支持异步工具（Minecraft 工具会等待桥接器回报真实结果）
                    if inspect.isawaitable(res):
                        res = await res
                except asyncio.TimeoutError:
                    res = "失败：工具超时"
                except Exception as e:
                    res = f"工具执行出错: {e}"
                outputs.append(f"{func_name}结果：{res}")
            else:
                outputs.append(f"{func_name}：工具未找到")
        return outputs

    # ---------- Warudo 控制（VMC） ----------
    def _apply_expression(self, expression: str, intensity: float = 1.0):
        """
        切换表情：同时发给 Warudo（VMC）和网页 VRM。
        表情名先规范化（joy/smile/开心 → happy 等），不认识的名字直接忽略，
        不再像旧版那样落回 neutral（那会把正在显示的表情硬切掉）。
        """
        expr = exprmod.normalize(expression)
        if expr is None:
            logger.info(f"[表情] 忽略未知表情名: {expression}")
            return
        try:
            intensity = max(0.0, min(1.0, float(intensity)))
        except (TypeError, ValueError):
            intensity = 1.0
        cfg = getattr(self, "expression_config", {}) or {}
        if self.vmc is not None:
            try:
                self.vmc.set_expression(expr, intensity)
            except Exception as e:
                logger.warning(f"[表情] 发送到 Warudo 失败: {e}")
        self._push_avatar({"type": "expression", "name": expr, "weight": intensity,
                           "hold": float(cfg.get("hold", 4.0)), "tail": float(cfg.get("tail", 1.5))})
        logger.debug(f"[表情] {expr} @ {intensity:.2f}")

    def _vmc_set_expression(self, expression: str, context: str = ""):
        """兼容旧调用"""
        self._apply_expression(expression, 1.0)

    async def _speak_with_expressions(self, raw_reply: str, first_in_reply: bool = True):
        """
        把（带 {{expr}} 标签的）回复按表情切段：
        - 开了 TTS：每段和它的表情一起进 TTS 队列，开始念这一段时才切表情，表情与语音同步；
        - 没开 TTS：立即切到第一段的表情。
        没有标签时用关键词打分兜底；整条回复的第一段若识别不出情绪则回到 neutral，
        后续段识别不出就保持当前表情。
        """
        cfg = getattr(self, "expression_config", {}) or {}
        segments, has_tags = exprmod.split_by_expression(raw_reply, float(cfg.get("default_intensity", 1.0)))
        if not segments:
            return
        if not has_tags or segments[0].expression is None:
            emo, inten = None, 0.0
            if cfg.get("detect", True):
                emo, inten = exprmod.detect(" ".join(sg.text for sg in segments) if not has_tags else segments[0].text,
                                            threshold=float(cfg.get("detect_threshold", 1.5)))
            if emo:
                segments[0].expression, segments[0].intensity = emo, inten
            elif first_in_reply:
                segments[0].expression, segments[0].intensity = "neutral", 1.0
        tts_on = bool(self.tts and self.tts.enabled)
        applied = acted = False
        for seg in segments:
            if tts_on:
                if seg.text.strip() or seg.expression or seg.actions:
                    await self.enqueue_tts(seg.text if seg.text.strip() else "", seg.expression,
                                           seg.intensity, seg.actions)
            else:
                if seg.expression and not applied:
                    self._apply_expression(seg.expression, seg.intensity)
                    applied = True
                if seg.actions and not acted:
                    # 没有语音时无法和念到的位置同步：只播第一个动作，避免几个动作同一瞬间互相覆盖
                    self._play_action(seg.actions[0])
                    acted = True

    def _play_action(self, anim_id: str):
        """播放动作：网页 VRM 查表播放 .vrma；Warudo 若是内置手势名则发手臂姿态（需 vmc.send_bones）"""
        name = str(anim_id or "").strip()
        if not name:
            return
        self._push_avatar({"type": "animation", "name": name})
        if self.vmc is not None and name in VMC_GESTURES:
            try:
                self.vmc.set_gesture(name)
            except Exception as e:
                logger.debug(f"[动作] 发送到 Warudo 失败: {e}")

    def _set_thinking(self, value: bool):
        """等 AI 回复期间让网页 VRM 做思考动作（vrm.thinking_animation）"""
        value = bool(value)
        if getattr(self, "_thinking", False) == value:
            return
        self._thinking = value
        self._push_avatar({"type": "thinking", "value": value})

    def _vmc_set_blink(self, value: float = 1.0):
        if self.vmc is not None:
            self.vmc.set_blink(float(value))

    # ---------- 解析 AI 指令 ----------
    def _parse_ai_commands(self, text: str) -> tuple:
        """解析 AI 回复中的指令并执行，返回 (清理后的文本, 是否包含显式表情指令)"""
        print(f"🔍 [DEBUG] _parse_ai_commands 被调用，原始文本: {text[:50]}...")
        
        # 表情标签 {{expr:xxx}} 不在这里立即执行（那样多个标签会同一瞬间被依次覆盖，只剩最后一个），
        # 而是由 _speak_with_expressions 按段落和语音同步切换；这里只负责去掉标签
        expr_matches = exprmod.TAG_RE.findall(text)
        text = exprmod.TAG_RE.sub('', text)
        
        # 解析动画指令 {{anim:xxx}}（暂时忽略，因为 WebSocket 不通，可扩展）
        anim_pattern = r'{{anim:([^}]+)}}'
        anim_matches = re.findall(anim_pattern, text)
        for anim in anim_matches:
            self._play_action(anim.strip())
        text = re.sub(anim_pattern, '', text)
        
        print(f"✅ [DEBUG] 解析后文本: {text[:50]}...")
        return text, bool(expr_matches)

    # ---------- TTS 播放 ----------
    def _start_tts_worker(self):
        if self.tts_worker_task is None or self.tts_worker_task.done():
            self.tts_worker_task = asyncio.create_task(self._tts_worker_loop())
            logger.info("✅ TTS 队列消费者已启动")

    async def _tts_worker_loop(self):
        while True:
            try:
                item = await self.tts_queue.get()
                if item is None:
                    break
                actions = []
                if isinstance(item, tuple) and len(item) == 4:
                    text, expr, inten, actions = item
                elif isinstance(item, tuple):
                    text, expr, inten = item
                else:
                    text, expr, inten = item, None, 1.0
                # 在这一段开始念的时候才切表情、做动作
                if expr:
                    self._apply_expression(expr, inten)
                for act in (actions or [])[:1]:
                    self._play_action(act)
                if not text or not text.strip():
                    self.tts_queue.task_done()
                    continue
                logger.info(f"[TTS] 开始播放: {text[:30]}...")
                await self._play_tts_with_energy(text)
                logger.info(f"[TTS] 播放完成")
                self.tts_queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[TTS] 播放异常: {e}")
                self.tts_queue.task_done()

    async def enqueue_tts(self, text: str, expression: Optional[str] = None, intensity: float = 1.0,
                          actions: Optional[list] = None):
        text = exprmod.strip_tags(text or "")
        actions = list(actions or [])
        if not text.strip() and not expression and not actions:
            return
        if self.tts_queue.full():
            try:
                self.tts_queue.get_nowait()
                self.tts_queue.task_done()
                logger.warning("[TTS] 队列已满，丢弃旧任务")
            except:
                pass
        await self.tts_queue.put((text, expression, intensity, actions))
        self._start_tts_worker()

    async def _play_tts_with_energy(self, text: str) -> bool:
        """
        播放 TTS 并同步口型。
        旧版在播放期间每 0.1 秒发一个随机张嘴值，和声音无关；而且 VMCClient 的
        口型只在 _talking=True 时才发送，这个标志从来没人设置，所以 Warudo 的嘴其实一直不动。
        现在：先对音频做能量 + 元音分析得到口型轨道，再按播放时钟逐帧取值发送。
        """
        if not self.tts or not self.tts.enabled:
            return False

        audio_file = channel = None
        try:
            audio_file = await self.tts.synthesize(text)
            if not audio_file or not os.path.exists(audio_file):
                logger.error("[TTS] 合成失败")
                return False

            if not pygame.mixer.get_init():
                # 小缓冲区降低输出延迟，口型更容易对齐
                try:
                    pygame.mixer.init(frequency=44100, size=-16, channels=2,
                                      buffer=getattr(self, "lipsync_mixer_buffer", 1024))
                    self._audio_error = ""
                except Exception as e:
                    # 没有声卡/音频设备被占用：至少让皮套“说话”，按文字长度估算时长做节奏口型
                    if getattr(self, "_audio_error", "") != str(e):
                        logger.error(f"[TTS] 音频设备初始化失败，只驱动口型不出声: {e}")
                    self._audio_error = str(e)
                    await self._mouth_without_audio(text)
                    return False

            sound = pygame.mixer.Sound(audio_file)
            settings = getattr(self, "lipsync_settings", None) or LipSyncSettings()
            track = await asyncio.to_thread(analyze_pygame_sound, sound, settings)
            if track is None:
                logger.warning("[LipSync] 无法分析音频，使用简易能量口型")
            duration = sound.get_length()
            latency = getattr(self, "lipsync_audio_latency", 0.06)
            push_web = getattr(self, "lipsync_web_push", True)
            # 浏览器端口型：先把音频发给网页，约定好开始时刻，网页用 Web Audio 自己分析五元音。
            # 服务端权重照常推送，网页没能分析（例如浏览器禁止音频）时自动用它兜底。
            if push_web and getattr(self, "lipsync_web_mode", "browser") == "browser":
                lead = await self._offer_browser_audio(audio_file, latency)
                if lead > 0:
                    await asyncio.sleep(lead)

            channel = sound.play()
            t0 = time.perf_counter()
            self._push_avatar({"type": "speaking", "value": True})
            last_web = 0.0
            frame_dt = 1.0 / 60.0
            while True:
                t = time.perf_counter() - t0 - latency
                busy = channel.get_busy() if channel is not None else pygame.mixer.get_busy()
                if not busy and t > duration:
                    break
                if track is not None:
                    weights = track.at(t)
                elif getattr(self, "lipsync_fallback", "rhythm") == "rhythm":
                    # 兜底：分析失败（如缺 numpy）时按音节节奏开合，至少不是随机抖动
                    weights = self._rhythm_weights(t, duration)
                else:
                    weights = {}
                if self.vmc is not None:
                    self.vmc.set_visemes(weights)
                now = time.perf_counter()
                if push_web and now - last_web >= 1.0 / max(5.0, getattr(self, "lipsync_web_fps", 30.0)):
                    last_web = now
                    self._push_avatar({"type": "lipsync",
                                       "weights": {k: round(float(weights.get(k, 0.0)), 3) for k in VISEME_KEYS}})
                await asyncio.sleep(frame_dt)
            return True
        except asyncio.CancelledError:
            if channel is not None:
                channel.stop()
            raise
        except Exception as e:
            logger.error(f"[TTS] 播放失败: {e}")
            return False
        finally:
            if self.vmc is not None:
                self.vmc.set_visemes({})
            self._push_avatar({"type": "lipsync", "weights": {k: 0.0 for k in VISEME_KEYS}})
            self._push_avatar({"type": "speaking", "value": False})
            if audio_file:
                try:
                    os.unlink(audio_file)
                except OSError:
                    pass

    async def _offer_browser_audio(self, audio_file: str, latency: float) -> float:
        """
        把这段 TTS 音频登记到网页服务并通知 VRM 页面，返回本机播放前应等待的秒数（lipsync.browser_lead）。
        没有网页连接或出错时返回 0（不额外等待，不影响出声）。
        """
        try:
            if not ws.vmc_manager.active_connections:
                return 0.0
            with open(audio_file, "rb") as f:
                data = f.read()
            ext = os.path.splitext(audio_file)[1].lower()
            mime = {".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg"}.get(ext, "audio/mpeg")
            url = ws.register_tts_audio(data, mime)
            lead = max(0.0, float(getattr(self, "lipsync_browser_lead", 0.25)))
            # 约定的“声音真正出来”的时刻（本机墙钟，毫秒）；OBS 与本程序在同一台电脑上，时钟一致
            start_ms = (time.time() + lead + max(0.0, latency)) * 1000.0
            self._push_avatar({"type": "tts_audio", "url": url, "start_at": round(start_ms, 1)})
            return lead
        except Exception as e:
            logger.debug(f"[LipSync] 发送音频给网页失败，改用服务端口型: {e}")
            return 0.0

    @staticmethod
    def _rhythm_weights(t: float, duration: float) -> dict:
        """按约 5.5 音节/秒的节奏开合，元音轮换，用于没有音频数据时"""
        if not 0 <= t < duration:
            return {}
        syl = t * 5.5
        phase = syl % 1.0
        vowel = ("aa", "oh", "ee", "aa", "ou", "ih")[int(syl) % 6]
        return {vowel: 0.6 * math.sin(math.pi * phase)}

    async def _mouth_without_audio(self, text: str):
        duration = min(30.0, max(0.6, len(exprmod.strip_tags(text)) * 0.22))
        t0 = time.perf_counter()
        try:
            while True:
                t = time.perf_counter() - t0
                if t > duration:
                    break
                w = self._rhythm_weights(t, duration)
                if self.vmc is not None:
                    self.vmc.set_visemes(w)
                self._push_avatar({"type": "lipsync", "weights": {k: round(float(w.get(k, 0.0)), 3) for k in VISEME_KEYS}})
                await asyncio.sleep(1 / 30)
        finally:
            if self.vmc is not None:
                self.vmc.set_visemes({})
            self._push_avatar({"type": "lipsync", "weights": {k: 0.0 for k in VISEME_KEYS}})

    # ---------- 情绪检测 ----------
    def _detect_emotion(self, text: str) -> str:
        """兼容旧调用：关键词打分识别，识别不出返回 neutral"""
        emo, _ = exprmod.detect(text)
        return emo or "neutral"

    # ---------- 流式处理 ----------
    async def process_message_stream(self, user_message: str, user_id: str = "",
                                       at_bot: bool = False, is_group: bool = False,
                                       session_id: str = "", user_name: str = "",
                                       platform: str = "", group_id: str = "", live_context: str = "",
                                       live_directions: Optional[dict] = None):
        if self.main_ai is None:
            yield "AI 未配置，请填写 API Key"
            return

        user_id = _norm_id(user_id) if user_id is not None else ""
        if self.is_user_blocked(user_id):
            yield "（您已被拉黑）"
            return

        if not self.should_respond(at_bot, is_group):
            return

        if self.content_filter and not self.content_filter.check(user_message):
            yield "（消息被拦截）请文明发言喵~"
            return

        self.current_user_id = user_id
        self.last_chat_at = time.time()
        self.reload()
        if self.main_ai is None:
            yield "AI 未配置，请填写 API Key"
            return
        session_id = self._resolve_session_id(session_id, user_id)
        main_backend = self._get_main_session(session_id)
        log_messages.append({"role": "user", "content": user_message})
        ws.stats["total_messages"] += 1
        today = datetime.now().strftime("%Y-%m-%d")
        ws.stats["daily_messages"][today] = ws.stats["daily_messages"].get(today, 0) + 1
        # 直播只读取该房间和 UID 的会话，不把共享日记或私聊资料带上公屏。
        if live_context:
            memory_kwargs = {"extra_context": live_context}
            if self.live_engine.persona.key != "default":
                memory_kwargs["standalone_voice"] = True
        else:
            store_uid = UserMemoryStore.make_uid(self._memory_platform(platform, session_id), user_id) \
                if self.user_memory is not None and user_id else ""
            self._extract_memory(user_message, main_backend, store_uid=store_uid)
            memory_ctx = self._user_memory_context(user_message, user_id, user_name, platform,
                                                   group_id, is_group, session_id)
            memory_kwargs = {"extra_context": memory_ctx} if memory_ctx else {}

        self._speaking = True
        full_reply = ""
        sentence_buffer = ""

        # Public replies are spoken by LiveHost only after filtering and delivery.
        silent = bool(live_context)
        tag_filter = exprmod.StreamTagFilter()
        first_sentence = True
        self._set_thinking(True)
        try:
            async for chunk in main_backend.chat_stream(user_message, **memory_kwargs):
                if chunk:
                    self._set_thinking(False)
                full_reply += chunk
                sentence_buffer += chunk
                # 用户（以及 B 站弹幕）看到的文字去掉 {{expr}}/{{anim}} 标签
                visible = tag_filter.feed(chunk)
                if visible:
                    yield visible

                if any(p in chunk for p in ["。", "！", "？", "?", "!", "\n"]):
                    # 标签还没收完整时先不切句，避免把半个标签送进 TTS 念出来
                    if sentence_buffer.strip() and not exprmod.has_open_tag(sentence_buffer):
                        if not silent:
                            await self._speak_with_expressions(sentence_buffer, first_in_reply=first_sentence)
                        first_sentence = False
                        sentence_buffer = ""

            rest = tag_filter.flush()
            if rest:
                yield rest
            if sentence_buffer.strip() and not silent:
                await self._speak_with_expressions(sentence_buffer, first_in_reply=first_sentence)

            if live_context:
                if live_directions is not None:
                    from .live_host import stage_directions
                    live_directions.update(stage_directions(full_reply))
                return
            # 执行动画指令并去掉所有标签
            full_reply, _ = self._parse_ai_commands(full_reply)
            full_reply = exprmod.strip_tags(full_reply)

            # 已启用的虚拟形象在首条回复时延迟初始化，并按整段回复驱动表情和手势
            if self.avatar_config is not None:
                await self._drive_avatar_with_reply(full_reply, user_message)

            log_messages.append({"role": "bot", "content": full_reply})

        finally:
            self._set_thinking(False)
            self._speaking = False
            self.last_chat_at = time.time()

    # ---------- 非流式处理 ----------
    async def process_message(self, user_message: str, user_id: str = "",
                              at_bot: bool = False, is_group: bool = False,
                              session_id: str = "", user_name: str = "",
                              platform: str = "", group_id: str = "", *,
                              persona=None, diary_context="", mind=None) -> str:
        """
        user_id：发消息的用户（用于黑名单、好感度）
        session_id：会话标识，决定对话历史和长期记忆归属；不传时按 user_id 隔离
        """
        if self.main_ai is None:
            return "AI 未配置，请填写有效的 API Key"

        user_id = _norm_id(user_id) if user_id is not None else ""
        if self.is_user_blocked(user_id):
            return ""

        if not self.should_respond(at_bot, is_group):
            return ""

        persona = persona or PRESETS["default"]
        if persona.private and (user_id != "web_console" or session_id != "web_console" or is_group):
            raise ValueError("成年私聊人格仅限管理控制台")
        if self.content_filter and not self.content_filter.check(user_message):
            return persona.say("filtered") if persona.key != "default" else "（消息被拦截）请文明发言喵~"

        self.current_user_id = user_id
        self.last_chat_at = time.time()
        self.reload()
        if self.main_ai is None:
            return "AI 未配置，请填写有效的 API Key"
        session_id = self._resolve_session_id(session_id, user_id)
        if persona.key != "default":
            session_id += "_persona_" + persona.key
        main_backend = self._get_main_session(session_id)
        sub_backend = self._get_sub_session(session_id)
        if not persona.private:
            log_messages.append({"role": "user", "content": user_message})
        ws.stats["total_messages"] += 1
        today = datetime.now().strftime("%Y-%m-%d")
        ws.stats["daily_messages"][today] = ws.stats["daily_messages"].get(today, 0) + 1
        store_uid = UserMemoryStore.make_uid(self._memory_platform(platform, session_id), user_id) \
            if self.user_memory is not None and user_id else ""
        memory_ctx = ""
        if not persona.private:
            self._extract_memory(user_message, main_backend, store_uid=store_uid)
            memory_ctx = self._user_memory_context(user_message, user_id, user_name, platform,
                                                   group_id, is_group, session_id)
        memory_ctx += persona.context() + diary_context
        if mind is not None:
            memory_ctx += mind.context(user_message)
        if not persona.private and persona.key != "default":
            memory_ctx += getattr(self, "_llm_settings", {}).get("stage_hints", "")
        memory_kwargs = {"extra_context": memory_ctx} if memory_ctx else {}
        if persona.key != "default":
            memory_kwargs["persona_mode"] = True
        note = None
        sub_name = self._get_sub_ai_name()

        # “叫管家出来”只影响当前会话，不会让其他用户也切到管家
        sub_active = session_id in self._sub_active_sessions
        if not sub_active and persona.chat != () and self._is_calling_sub(user_message, sub_name):
            self._sub_active_sessions.add(session_id)
            reply = persona.say("helper") if persona.key != "default" else f"（{sub_name}出现）听从您的吩咐，主人。请问有什么需要？"
            if not persona.private:
                log_messages.append({"role": "bot", "content": reply})
            return reply

        if sub_active and self._is_dismissing_sub(user_message, sub_name):
            self._sub_active_sessions.discard(session_id)
            reply = persona.say("back") if persona.key != "default" else f"（{sub_name}退下，大小姐回来）喵~我回来了！"
            if not persona.private:
                log_messages.append({"role": "bot", "content": reply})
            return reply

        if not persona.private:
            self._speaking = True
            self._set_thinking(True)
        else:
            self._private_turns = getattr(self, "_private_turns", 0) + 1

        try:
            if sub_active and persona.chat:
                reply = await self._handle_tool_chain(user_message, main_backend, sub_backend, user_id,
                                                      allowed=persona.chat, style=persona.context())
            elif sub_active and persona.key == "default":
                answer = await self._chat_with_tools(user_message, sub_backend, user_id, "", every=True)
                if answer:
                    reply = answer["content"]
                else:
                    sub_result = await sub_backend.chat(user_message)
                    ws.stats["total_tokens"] += sub_result.get("tokens", 0)
                    reply = sub_result.get("content", "")
            else:
                kb_results = kb.search(user_message) if kb and not persona.private else []
                enriched = user_message
                if kb_results:
                    enriched = user_message + "\n\n相关知识：\n" + "\n---\n".join(kb_results)
                # 原设可用全部聊天工具（chat 为 None），其他人格只能用自己勾选的
                custom = persona.key != "default"
                mode = tools.chat_mode() if persona.chat != () else "off"
                offered = {m["function"]["name"]
                           for m in tools.chat_tools(self.can_use_admin_tools(user_id), persona.chat)}
                options = {"allowed": persona.chat, "persona_mode": custom}
                tool_ctx = memory_ctx + (tools.persona_hint(persona.chat, offered, "tools") if persona.chat else "")
                answer = None
                if mode == "always" or (mode == "auto" and tools.wants_tools(user_message)):
                    answer = await self._chat_with_tools(enriched, main_backend, user_id, tool_ctx, **options)
                    mode = "tried"        # 已经试过工具，下面的普通回复不再提示
                if answer:
                    reply, note = answer["content"], answer["note"]
                else:
                    # 普通闲聊仍只调用一次模型，只多带一句提示
                    if persona.chat:
                        hint = ("\n\n这一轮工具没能用上（模型接口不支持，或工具都已关闭）。照实说明，不要假装查过或做过。"
                                if mode == "tried" else tools.persona_hint(persona.chat, offered, mode))
                        memory_kwargs["extra_context"] = memory_ctx + hint
                    elif mode == "auto" and tools.chat_tools(False):
                        memory_kwargs = {"extra_context": memory_ctx + tools.CHAT_HINT}
                    main_result = await main_backend.chat(enriched, **memory_kwargs)
                    main_content = main_result["content"]
                    ws.stats["total_tokens"] += main_result.get("tokens", 0)
                    if mode == "auto" and tools.NEED_TOOL_MARK in main_content:
                        main_backend.forget_last_turn()
                        answer = await self._chat_with_tools(enriched, main_backend, user_id, tool_ctx, **options)
                        if answer:
                            reply, note = answer["content"], answer["note"]
                        elif custom:
                            reply = "这个得用工具才能办，但现在的模型接口用不了工具。"
                        else:
                            reply = "这个要上网查才知道，但现在的模型接口用不了工具。"
                    elif persona.chat != () and any(kw in main_content for kw in
                                                    ["【调用工具】", sub_name, "帮我查", "帮我算", "帮我搜", "管家"]):
                        reply = await self._handle_tool_chain(user_message, main_backend, sub_backend, user_id,
                                                              allowed=persona.chat, style=persona.context())
                    else:
                        reply = main_content
                        note = main_result.get("note")

            if self.content_filter and not self.content_filter.check(reply):
                reply = persona.say("filtered") if persona.key != "default" else "（内容被拦截）大小姐觉得这个话题不太合适喵~"
            elif mind is not None and note:
                mind.commit(exprmod.strip_tags(reply), note)

            if persona.private:
                # Never route a private reply into the shared avatar, TTS, or dashboard log.
                return exprmod.strip_tags(reply)
            self._set_thinking(False)
            raw_reply = reply
            # 执行动画指令并去掉标签（表情标签留给下面按段处理）
            reply, _ = self._parse_ai_commands(reply)
            reply = exprmod.strip_tags(reply)

            # 语音与表情按段同步（与流式回复同一条路径）
            await self._speak_with_expressions(raw_reply)
            # 已启用的虚拟形象在首条回复时延迟初始化，并按整段回复驱动手势
            if self.avatar_config is not None:
                await self._drive_avatar_with_reply(reply, user_message)

        finally:
            self.last_chat_at = time.time()
            if persona.private:
                self._private_turns -= 1
            else:
                self._set_thinking(False)
                self._speaking = False

        log_messages.append({"role": "bot", "content": reply})
        return reply

    # ---------- 工具链 ----------
    @staticmethod
    def _persona_tools(allowed):
        if allowed is None:
            return TOOLS_META
        return [tool for tool in TOOLS_META if tool["function"]["name"] in allowed]

    async def _handle_tool_chain(self, user_message: str, main_backend: AIBackend = None,
                                 sub_backend: AIBackend = None, user_id: str = None,
                                 max_rounds: int = 3, *, allowed=None, style="") -> str:
        main_backend = main_backend or self.main_ai
        sub_backend = sub_backend or self.sub_ai
        # 管家自己看工具结果、出错就换办法，办完再汇报；技能说明、网页全文不会当成结果交上来
        report = await self._chat_with_tools(f"用户任务：{user_message}\n请执行任务并汇报结果。", sub_backend, user_id, "",
                                             every=True, allowed=allowed, max_rounds=max_rounds)
        if report:
            final = await main_backend.chat(f"管家汇报如下：\n{report['content']}\n请用你的语气告诉用户结果。",
                                            extra_context=style, persona_mode=bool(style))
            ws.stats["total_tokens"] += final.get("tokens", 0)
            return final["content"]
        fallback = await main_backend.chat(f"管家尝试多次仍未完成任务，请告知用户任务「{user_message}」暂时无法完成。",
                                           extra_context=style, persona_mode=bool(style))
        ws.stats["total_tokens"] += fallback.get("tokens", 0)
        return fallback["content"]

    # ---------- 直播相关 ----------
    async def live_line(self, context, prompt):
        """Keep unscripted hosting independent of private conversations and tools."""
        options = {"standalone_voice": True} if self.live_engine.persona.key != "default" else {}
        result = await self.main_ai.chat(prompt, extra_context=context, remember=False, **options)
        return result["content"]

    async def start_live(self, topic: str = None, with_stream: bool = False, *,
                         mode: str = "rehearsal", auto_reply: bool = False,
                         speak: bool = False, host: str = "sister", control: str = "auto",
                         use_ai: bool = False, media: str = "idle", persona=None) -> str:
        self.reload()
        return await self.live_engine.start(topic, with_stream=with_stream, mode=mode, auto_reply=auto_reply,
                                            speak=speak, host=host, control=control, use_ai=use_ai, media=media,
                                            persona=persona)

    async def end_live(self) -> str:
        return await self.live_engine.stop()

    async def live_switch_sis(self) -> str:
        return await self.live_engine.switch_to_sis()

    async def live_switch_sister(self) -> str:
        return await self.live_engine.switch_to_sister()

    def get_live_status(self) -> dict:
        return self.live_engine.get_status()

    @property
    def is_live(self) -> bool:
        return self.live_engine.is_live

    # ---------- 语音识别 ----------
    async def transcribe_audio(self, file_path: str) -> str:
        if self.stt:
            return await self.stt.transcribe(file_path)
        return None

    # ---------- 记忆提取 ----------
    def _extract_memory(self, text: str, backend: AIBackend = None, store_uid: str = ""):
        """
        从用户消息里提取少量资料写入该用户自己的长期记忆；
        启用用户记忆库时同时写进个人区域（store_uid），换群/私聊都能认出这些资料。
        只认明确的自我介绍句式，值只允许中英文和数字，并过滤“忽略设定”之类的注入字眼。
        """
        backend = backend or self.main_ai
        if backend is None or not text:
            return
        patterns = [
            (r"(?:^|[，,。！!？?\s])(?:我叫|叫我|我的名字是|我的名字叫)([\u4e00-\u9fa5A-Za-z0-9]{1,12})", "用户昵称"),
            (r"我今年(\d{1,3})岁|我(\d{1,3})岁了", "年龄"),
            (r"我在([\u4e00-\u9fa5A-Za-z0-9]{1,12})上班", "工作地点"),
            (r"我是([\u4e00-\u9fa5]{1,6})人(?:$|[，,。！!？?\s])", "家乡"),
        ]
        for p, key in patterns:
            m = re.search(p, text)
            if not m:
                continue
            value = next((g for g in m.groups() if g), "").strip()
            if not value or not _MEMORY_VALUE_RE.match(value):
                continue
            lowered = value.lower()
            if any(w in lowered for w in _MEMORY_BLOCKWORDS):
                continue
            if key == "年龄" and not (0 < int(value) < 130):
                continue
            backend.remember(key, value)
            if self.user_memory is not None and store_uid:
                self.user_memory.set_profile(store_uid, key, value)

    # ---------- 自动眨眼 ----------
    async def _auto_blink_loop(self):
        while True:
            interval = 2.5 + random.random() * 2.0
            await asyncio.sleep(interval)
            if self.vmc is None or self._speaking or self._blink_paused:
                continue
            self._vmc_set_blink(1.0)
            await asyncio.sleep(0.1 + random.random() * 0.1)
            self._vmc_set_blink(0.0)

    def _start_natural_animation(self):
        # EnhancedVMCClient 自带眨眼（带笑眼抑制），这里再起一个眨眼循环会出现"双重眨眼"，
        # 所以不再启动 _auto_blink_loop（保留方法以兼容旧代码）
        return
        if self._anim_task_blink is None:
            self._anim_task_blink = asyncio.create_task(self._auto_blink_loop())
            logger.info("✅ 自动眨眼已启动")

    # ---------- 虚拟形象驱动 ----------
    async def _drive_avatar_with_reply(self, reply: str, user_message: str = None):
        """
        根据 AI 回复内容驱动虚拟形象
        根据回复文本自动驱动情绪和手势
        """
        if self.avatar_config is None:
            return

        try:
            # 首条回复时初始化；并发回复共享同一个实例。
            async with self._avatar_lock:
                if not self._avatar_started:
                    avatar = self.avatar or VirtualAvatar(self.avatar_config)
                    try:
                        await avatar.initialize()
                        await avatar.start()
                    except Exception:
                        try:
                            await avatar.shutdown()
                        except Exception:
                            logger.exception("清理虚拟形象失败")
                        raise
                    self.avatar = avatar
                    self._avatar_started = True
                    logger.info("✅ 虚拟形象已启动")

            # 使用增强版说话方法，自动根据回复内容驱动表情和手势
            await self.avatar.say_with_gesture(reply)

        except Exception as e:
            logger.error(f"虚拟形象驱动失败：{e}")
            # 降级到旧 VMC
            if self.vmc:
                expr = self._detect_emotion(reply)
                self._vmc_set_expression(expr, reply)

    # ---------- Minecraft 相关 ----------
    def set_mc_adapter(self, adapter):
        self.mc_adapter = adapter
        if adapter:
            adapter.agent = self

    async def _minecraft_loop(self):
        """主动行为循环"""
        while True:
            await asyncio.sleep(self.mc_proactive_interval)
            # 机器人真的在服务器里才行动，否则只会白白消耗 token
            if not self.mc_adapter or not self.mc_adapter.bridge.get("bot_online"):
                continue
            if not self.behavior_config.get('proactive', False):
                continue
            if self.mc_adapter.ai_state.get('game_mode') in ['creative', 'spectator']:
                continue
            # 主 AI 生成意图
            prompt = (
                f"你是一个在 Minecraft 世界中的 AI 玩家。当前状态："
                f"位置 {self.mc_adapter.ai_state['position']}，血量 {self.mc_adapter.ai_state['health']}，"
                f"饥饿度 {self.mc_adapter.ai_state['food']}。周围玩家：{self.mc_adapter.nearby_players}。"
                f"请决定接下来要做什么（不要回复文本，直接给出动作描述，如“挖石头”、“找铁”等）"
            )
            resp = await self.main_ai.chat(prompt)
            action_desc = resp.get('content', '').strip()
            if not action_desc or len(action_desc) < 2:
                continue
            print(f"[Minecraft] AI 决定：{action_desc}")
            await self._execute_mc_action(action_desc)

    async def _execute_mc_action(self, description: str):
        """子 AI 执行动作"""
        if not self.sub_ai or not self.mc_adapter:
            return
        # 让子 AI 调用工具
        tool_calls = await self.sub_ai.chat(
            f"大小姐说：{description}。请使用合适的工具完成这个任务。",
            enable_tools=True,
            tools=[m for m in TOOLS_META if m["function"]["name"] not in tools.CHAT_TOOLS]
        )
        if tool_calls.get('tool_calls'):
            outputs = await self._execute_tool_calls(tool_calls['tool_calls'], user_id="")
            if outputs:
                result = "\n".join(outputs)
                final = await self.main_ai.chat(f"管家汇报：{result}，请大小姐用你的语气告诉周围玩家。")
                if final['content']:
                    await self.mc_adapter.send_message("public", final['content'])

    def _start_mc_loop(self):
        if self.mc_task is None or self.mc_task.done():
            self.mc_task = asyncio.create_task(self._minecraft_loop())
            print("✅ Minecraft 主动循环已启动")

    # ---------- 关闭 ----------
    def close(self):
        if getattr(self, "_autonomy_loaded", False):
            from . import autonomy
            autonomy.shutdown(self)
        if self.user_memory is not None:
            self.user_memory.close()
            self.user_memory = None
        if self.vmc:
            self.vmc.close()
            self.vmc = None
            logger.info("VMC 客户端已关闭")
