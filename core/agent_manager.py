import yaml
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
from datetime import datetime
from typing import Optional

import pygame

from .ai_backend import AIBackend
from .tools import TOOLS_META, TOOL_MAP
from .knowledge import KnowledgeBase
from .affection import AffectionManager
from .live_engine import LiveEngine
from .tts_engine import TTSEngine
from .content_filter import ContentFilter
from .stt_engine import STTEngine
from .debug import setup_debug
from .web_server import log_messages
from .vmc_client import VMCClient
from .avatar import VirtualAvatar, AvatarConfig
import core.web_server as ws

logger = logging.getLogger(__name__)
kb = None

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
        self.main_ai = None
        self.sub_ai = None
        self.behavior_config = {}
        self.sub_ai_active = False
        self.affection = AffectionManager()
        self.current_user_id = ""
        self.live_engine = LiveEngine(agent_manager=self)
        self.bili_adapter = None
        self.tts = None
        self.content_filter = None
        self.stt = None
        self.permissions_config = {}
        self.vmc = None
        self.avatar = None  # 新增：虚拟形象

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
        """加载 VMC 配置，用于 Warudo"""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
            vmc_config = config.get("vmc", {})
            if vmc_config.get("enabled", True):
                ip = vmc_config.get("ip", "127.0.0.1")
                port = vmc_config.get("port", 39539)
                self.vmc = VMCClient(ip=ip, port=port)
                logger.info(f"✅ VMC 客户端已初始化（Warudo）: {ip}:{port}")
            else:
                self.vmc = None
                logger.warning("⚠️ VMC 已禁用，Warudo 将无法接收指令")
        except Exception as e:
            logger.error(f"❌ VMC 初始化失败: {e}")
            self.vmc = None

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

        if api_key and api_base:
            self.main_ai = AIBackend(
                api_key=api_key,
                base_url=api_base,
                model=main_model,
                system_prompt=config.get("main_persona", ""),
                memory_file=f"{memory_path}/main.json" if memory_path else None
            )
            self.sub_ai = AIBackend(
                api_key=api_key,
                base_url=api_base,
                model=sub_model,
                system_prompt=config.get("sub_persona", "")
            )
            logger.info("✅ AI 后端已初始化")
        else:
            self.main_ai = None
            self.sub_ai = None
            logger.warning("⚠️ LLM API Key 未配置，AI 对话不可用，但表情/动画控制仍可工作")

        import core.tools as tools
        tools_config = config.get("tools", {})
        tools.WEATHER_API_KEY = tools_config.get("weather_api_key", None)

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

    # ---------- 权限 ----------
    def is_admin(self, user_id: str) -> bool:
        admins = self.permissions_config.get("admin_users", [])
        return user_id in admins

    def is_user_blocked(self, user_id: str) -> bool:
        blacklist = self.permissions_config.get("blacklist_users", [])
        return user_id in blacklist

    def block_user(self, user_id: str):
        blacklist = self.permissions_config.get("blacklist_users", [])
        if user_id not in blacklist:
            blacklist.append(user_id)
            self.permissions_config["blacklist_users"] = blacklist
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
            config.setdefault("permissions", {})["blacklist_users"] = blacklist
            with open(self.config_path, "w", encoding="utf-8") as f:
                yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
            logger.info(f"已将 {user_id} 加入黑名单")

    def get_affection(self, user_id: str) -> float:
        return self.affection.get(user_id)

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

    async def _execute_tool_calls(self, tool_calls) -> list:
        outputs = []
        for tc in tool_calls:
            func_name = tc.function.name
            try:
                args = json.loads(tc.function.arguments)
            except (json.JSONDecodeError, TypeError, ValueError):
                outputs.append(f"{func_name}：参数不是合法 JSON，已跳过")
                continue
            if not isinstance(args, dict):
                outputs.append(f"{func_name}：参数格式错误，已跳过")
                continue
            if func_name == "update_affection":
                if self.current_user_id:
                    self.affection.update(self.current_user_id, args.get("delta", 0))
                outputs.append(f"好感度已更新：{args.get('delta', 0)}")
                continue
            func = TOOL_MAP.get(func_name)
            if func:
                try:
                    res = func(**args)
                except Exception as e:
                    res = f"工具执行出错: {e}"
                outputs.append(f"{func_name}结果：{res}")
            else:
                outputs.append(f"{func_name}：工具未找到")
        return outputs

    # ---------- Warudo 控制（VMC） ----------
    def _vmc_set_expression(self, expression: str, context: str = ""):
        """设置表情（发送给 Warudo）"""
        print(f"🔍 [DEBUG] _vmc_set_expression 被调用: {expression}")  # 调试
        
        if self.vmc is None:
            print("❌ [DEBUG] self.vmc 为 None，请检查 vmc.enabled 配置")
            return

        self._blink_paused = True

        # 映射到 vmc_client 的逻辑表情名（neutral/happy/angry/sad/relaxed/surprised）
        # 旧映射写的 "joy"/"sorrow" 不在 VMCClient.EXPRESSIONS 中，会被静默落回 neutral
        emotion_map = {
            "neutral": "neutral",
            "happy": "happy",
            "joy": "happy",
            "angry": "angry",
            "sad": "sad",
            "sorrow": "sad",
            "surprised": "surprised",
            "fun": "relaxed",
            "relaxed": "relaxed"
        }
        expr = emotion_map.get(expression, "neutral")
        self.vmc.set_expression(expr, 1.0)
        print(f"✅ [DEBUG] 已发送 VMC 表情: {expr}")

        async def resume_blink():
            await asyncio.sleep(0.8)
            self._blink_paused = False

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(resume_blink())
            else:
                asyncio.run(resume_blink())
        except:
            self._blink_paused = False

    def _vmc_set_blink(self, value: float = 1.0):
        if self.vmc is not None:
            self.vmc.set_blink(float(value))

    # ---------- 解析 AI 指令 ----------
    def _parse_ai_commands(self, text: str) -> tuple:
        """解析 AI 回复中的指令并执行，返回 (清理后的文本, 是否包含显式表情指令)"""
        print(f"🔍 [DEBUG] _parse_ai_commands 被调用，原始文本: {text[:50]}...")
        
        # 解析表情指令 {{expr:xxx}}
        expr_pattern = r'{{expr:([^}]+)}}'
        expr_matches = re.findall(expr_pattern, text)
        for expr in expr_matches:
            print(f"😊 [DEBUG] 解析到表情指令: {expr}")
            self._vmc_set_expression(expr.strip(), text)
        text = re.sub(expr_pattern, '', text)
        
        # 解析动画指令 {{anim:xxx}}（暂时忽略，因为 WebSocket 不通，可扩展）
        anim_pattern = r'{{anim:([^}]+)}}'
        anim_matches = re.findall(anim_pattern, text)
        for anim in anim_matches:
            print(f"🎬 [DEBUG] 解析到动画指令: {anim}")
            # 这里可以调用未来的 VMC 骨骼动画实现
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
                text = await self.tts_queue.get()
                if text is None:
                    break
                logger.info(f"[TTS] 开始播放: {text[:30]}...")
                await self._play_tts_with_energy(text)
                logger.info(f"[TTS] 播放完成")
                self.tts_queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[TTS] 播放异常: {e}")
                self.tts_queue.task_done()

    async def enqueue_tts(self, text: str):
        if not text or not text.strip():
            return
        if self.tts_queue.full():
            try:
                self.tts_queue.get_nowait()
                self.tts_queue.task_done()
                logger.warning("[TTS] 队列已满，丢弃旧任务")
            except:
                pass
        await self.tts_queue.put(text)
        self._start_tts_worker()

    async def _play_tts_with_energy(self, text: str) -> bool:
        if not self.tts or not self.tts.enabled:
            return False

        try:
            audio_file = await self.tts.synthesize(text)
            if not audio_file or not os.path.exists(audio_file):
                logger.error("[TTS] 合成失败")
                return False

            if not pygame.mixer.get_init():
                pygame.mixer.init()

            sound = pygame.mixer.Sound(audio_file)
            sound.play()
            logger.info("[TTS] 音频播放中...")

            while pygame.mixer.get_busy():
                # 说话期间驱动口型，让 Warudo 皮套嘴部跟随语音
                if self.vmc is not None:
                    self.vmc.set_mouth_open(random.uniform(0.2, 0.8))
                await asyncio.sleep(0.1)
            if self.vmc is not None:
                self.vmc.set_mouth_open(0.0)

            try:
                os.unlink(audio_file)
            except:
                pass

            return True
        except Exception as e:
            logger.error(f"[TTS] 播放失败: {e}")
            return False

    # ---------- 情绪检测 ----------
    def _detect_emotion(self, text: str) -> str:
        emotion_map = {
            "happy": ["哈哈", "笑", "开心", "高兴", "耶", "好棒"],
            "angry": ["生气", "哼", "讨厌", "可恶", "烦", "气"],
            "sad": ["哭", "呜呜", "难过", "伤心", "可惜"],
            "surprised": ["哇", "天哪", "真的吗", "吓", "居然"]
        }
        for em, keywords in emotion_map.items():
            for kw in keywords:
                if kw in text:
                    return em
        return "neutral"

    # ---------- 流式处理 ----------
    async def process_message_stream(self, user_message: str, user_id: str = "",
                                       at_bot: bool = False, is_group: bool = False):
        if self.main_ai is None:
            yield "AI 未配置，请填写 API Key"
            return

        blacklist = self.permissions_config.get("blacklist_users", [])
        if user_id in blacklist:
            yield "（您已被拉黑）"
            return

        if not self.should_respond(at_bot, is_group):
            return

        if self.content_filter and not self.content_filter.check(user_message):
            yield "（消息被拦截）请文明发言喵~"
            return

        self.current_user_id = user_id
        self.reload()
        log_messages.append({"role": "user", "content": user_message})
        ws.stats["total_messages"] += 1
        today = datetime.now().strftime("%Y-%m-%d")
        ws.stats["daily_messages"][today] = ws.stats["daily_messages"].get(today, 0) + 1
        self._extract_memory(user_message)

        self._speaking = True
        full_reply = ""
        sentence_buffer = ""

        try:
            async for chunk in self.main_ai.chat_stream(user_message):
                full_reply += chunk
                sentence_buffer += chunk
                yield chunk

                if any(p in chunk for p in ["。", "！", "？", "?", "!", "\n"]):
                    if sentence_buffer.strip():
                        await self.enqueue_tts(sentence_buffer)
                        sentence_buffer = ""

            if sentence_buffer.strip():
                await self.enqueue_tts(sentence_buffer)

            # 解析并执行表情/动画指令
            full_reply, has_expr = self._parse_ai_commands(full_reply)

            # 情绪检测仅在 AI 未显式指定表情时作为兜底
            if not has_expr:
                expr = self._detect_emotion(full_reply)
                self._vmc_set_expression(expr, full_reply)

            log_messages.append({"role": "bot", "content": full_reply})

        finally:
            self._speaking = False

    # ---------- 非流式处理 ----------
    async def process_message(self, user_message: str, user_id: str = "",
                              at_bot: bool = False, is_group: bool = False) -> str:
        if self.main_ai is None:
            return "AI 未配置，请填写有效的 API Key"

        blacklist = self.permissions_config.get("blacklist_users", [])
        if user_id in blacklist:
            return ""

        if not self.should_respond(at_bot, is_group):
            return ""

        if self.content_filter and not self.content_filter.check(user_message):
            return "（消息被拦截）请文明发言喵~"

        self.current_user_id = user_id
        self.reload()
        log_messages.append({"role": "user", "content": user_message})
        ws.stats["total_messages"] += 1
        today = datetime.now().strftime("%Y-%m-%d")
        ws.stats["daily_messages"][today] = ws.stats["daily_messages"].get(today, 0) + 1
        self._extract_memory(user_message)
        sub_name = self._get_sub_ai_name()

        if not self.sub_ai_active and self._is_calling_sub(user_message, sub_name):
            self.sub_ai_active = True
            reply = f"（{sub_name}出现）听从您的吩咐，主人。请问有什么需要？"
            log_messages.append({"role": "bot", "content": reply})
            return reply

        if self.sub_ai_active and self._is_dismissing_sub(user_message, sub_name):
            self.sub_ai_active = False
            reply = f"（{sub_name}退下，大小姐回来）喵~我回来了！"
            log_messages.append({"role": "bot", "content": reply})
            return reply

        self._speaking = True

        try:
            if self.sub_ai_active:
                sub_result = await self.sub_ai.chat(user_message, enable_tools=True, tools=TOOLS_META)
                ws.stats["total_tokens"] += sub_result.get("tokens", 0)
                reply = sub_result.get("content", "")
                tool_calls = sub_result.get("tool_calls")
                if tool_calls:
                    ws.stats["tool_calls"] += 1
                    tool_outputs = await self._execute_tool_calls(tool_calls)
                    if tool_outputs:
                        reply += "\n\n" + "\n".join(tool_outputs)
            else:
                kb_results = kb.search(user_message) if kb else []
                enriched = user_message
                if kb_results:
                    enriched = user_message + "\n\n相关知识：\n" + "\n---\n".join(kb_results)
                main_result = await self.main_ai.chat(enriched)
                main_content = main_result["content"]
                ws.stats["total_tokens"] += main_result.get("tokens", 0)
                need_tool = any(kw in main_content for kw in ["【调用工具】", sub_name, "帮我查", "帮我算", "帮我搜", "管家"])
                if need_tool:
                    ws.stats["tool_calls"] += 1
                    reply = await self._handle_tool_chain(user_message)
                else:
                    reply = main_content

            if self.content_filter and not self.content_filter.check(reply):
                reply = "（内容被拦截）大小姐觉得这个话题不太合适喵~"

            # 解析并执行表情/动画指令
            reply, has_expr = self._parse_ai_commands(reply)

            # 使用虚拟形象系统（如果已初始化）
            if self.avatar is not None:
                # 由子 AI 回复时，让虚拟形象根据回复内容自动驱动
                await self._drive_avatar_with_reply(reply, user_message)
            elif not has_expr and self.vmc is not None:
                # 降级到旧 VMC 系统
                expr = self._detect_emotion(reply)
                self._vmc_set_expression(expr, reply)

            if self.tts and self.tts.enabled and reply:
                await self.enqueue_tts(reply)

        finally:
            self._speaking = False

        log_messages.append({"role": "bot", "content": reply})
        return reply

    # ---------- 工具链 ----------
    async def _handle_tool_chain(self, user_message: str, max_rounds: int = 3) -> str:
        current_task = f"大小姐吩咐：{user_message}\n请执行任务并将结果汇报给大小姐。"
        for _ in range(max_rounds):
            sub_result = await self.sub_ai.chat(current_task, enable_tools=True, tools=TOOLS_META)
            ws.stats["total_tokens"] += sub_result.get("tokens", 0)
            tool_calls = sub_result.get("tool_calls")
            if not tool_calls:
                content = sub_result.get("content", "")
                if "完成" in content or "结果" in content:
                    final = await self.main_ai.chat(f"管家汇报：\n{content}\n请大小姐用你的语气告诉用户结果。")
                    ws.stats["total_tokens"] += final.get("tokens", 0)
                    return final["content"]
                current_task = f"上一轮管家回复：{content}\n请继续完成任务"
                continue
            tool_outputs = await self._execute_tool_calls(tool_calls)
            combined = "\n".join(tool_outputs)
            if "出错" in combined or "失败" in combined:
                current_task = f"管家执行有误：{combined}\n请修正参数后重试，大小姐原始吩咐：{user_message}"
                continue
            final = await self.main_ai.chat(f"管家汇报如下：\n{combined}\n请大小姐用你的语气告诉用户结果。")
            ws.stats["total_tokens"] += final.get("tokens", 0)
            return final["content"]
        fallback = await self.main_ai.chat(f"管家尝试多次仍未完成任务，请大小姐告知用户：任务「{user_message}」暂时无法完成喵~")
        ws.stats["total_tokens"] += fallback.get("tokens", 0)
        return fallback["content"]

    # ---------- 直播相关 ----------
    async def start_live(self, topic: str = None, with_stream: bool = False) -> str:
        return await self.live_engine.start(topic, with_stream=with_stream)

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
    def _extract_memory(self, text: str):
        for p, key in [(r"[我叫是]+([\u4e00-\u9fa5a-zA-Z0-9]{1,10})", "用户昵称"),
                       (r"我(\d+)岁", "年龄"), (r"我在(.{1,20})上班", "工作地点"), (r"我是(.{1,10})人", "家乡")]:
            m = re.search(p, text)
            if m:
                self.main_ai.remember(key, m.group(1).strip())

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
        if self._anim_task_blink is None:
            self._anim_task_blink = asyncio.create_task(self._auto_blink_loop())
            logger.info("✅ 自动眨眼已启动")

    # ---------- 虚拟形象驱动 ----------
    async def _drive_avatar_with_reply(self, reply: str, user_message: str = None):
        """
        根据 AI 回复内容驱动虚拟形象
        由子 AI 判定情绪和手势
        """
        if not self.avatar:
            return

        try:
            # 先启动虚拟形象（如果还没启动）
            if not hasattr(self, '_avatar_started') or not self._avatar_started:
                if self.avatar_config:
                    self.avatar = VirtualAvatar(self.avatar_config)
                else:
                    self.avatar = VirtualAvatar()
                await self.avatar.initialize()
                await self.avatar.start()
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
            if not self.mc_adapter or not self.mc_adapter.websocket:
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
            tools=TOOLS_META
        )
        if tool_calls.get('tool_calls'):
            outputs = await self._execute_tool_calls(tool_calls['tool_calls'])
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
        if self.vmc:
            self.vmc.close()
            self.vmc = None
            logger.info("VMC 客户端已关闭")