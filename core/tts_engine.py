import asyncio
import tempfile
import os
import logging
from typing import Optional
import aiohttp

logger = logging.getLogger(__name__)


class TTSEngine:
    def __init__(self, config: dict):
        self.config = config.get("tts", {})
        self.enabled = self.config.get("enabled", False)
        self.provider = self.config.get("provider", "qwen")

        # Qwen3-TTS（阿里云）
        self.qwen_api_key = self.config.get("qwen_api_key", "")
        self.qwen_model = self.config.get("qwen_model", "qwen3-tts-flash-realtime")
        self.qwen_voice = self.config.get("qwen_voice", "Claire")
        self.qwen_speed = self.config.get("qwen_speed", 1.0)

        # 硅基流动（备选）
        self.siliconflow_api_key = self.config.get("siliconflow_api_key", "")
        self.siliconflow_model = self.config.get("siliconflow_model", "FunAudioLLM/CosyVoice2-0.5B")
        self.siliconflow_voice = self.config.get("siliconflow_voice", "FunAudioLLM/CosyVoice2-0.5B:claire")
        self.siliconflow_speed = self.config.get("siliconflow_speed", 1.0)

        # Edge TTS（备选）
        self.edge_voice = self.config.get("edge_voice", "zh-CN-XiaoxiaoNeural")
        self.speed = self.config.get("speed", 1.0)

    def reload_config(self, config: dict):
        self.config = config.get("tts", {})
        self.enabled = self.config.get("enabled", False)
        self.provider = self.config.get("provider", "qwen")
        self.qwen_api_key = self.config.get("qwen_api_key", "")
        self.qwen_model = self.config.get("qwen_model", "qwen3-tts-flash-realtime")
        self.qwen_voice = self.config.get("qwen_voice", "Claire")
        self.qwen_speed = self.config.get("qwen_speed", 1.0)
        self.siliconflow_api_key = self.config.get("siliconflow_api_key", "")
        self.siliconflow_model = self.config.get("siliconflow_model", "FunAudioLLM/CosyVoice2-0.5B")
        self.siliconflow_voice = self.config.get("siliconflow_voice", "FunAudioLLM/CosyVoice2-0.5B:claire")
        self.siliconflow_speed = self.config.get("siliconflow_speed", 1.0)
        self.edge_voice = self.config.get("edge_voice", "zh-CN-XiaoxiaoNeural")
        self.speed = self.config.get("speed", 1.0)

    async def synthesize(self, text: str) -> Optional[str]:
        if not self.enabled or not text.strip():
            return None

        if self.provider == "qwen":
            return await self._qwen_tts(text)
        elif self.provider == "siliconflow":
            return await self._siliconflow_tts(text)
        elif self.provider == "edge":
            return await self._edge_tts(text)
        else:
            logger.error(f"未知的 TTS provider: {self.provider}")
            return None

    async def _qwen_tts(self, text: str) -> Optional[str]:
        api_key = self.qwen_api_key
        if not api_key:
            logger.error("[Qwen TTS] 未配置 API Key")
            return await self._fallback_tts(text)

        url = "https://dashscope.aliyuncs.com/compatible-mode/v1/audio/speech"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.qwen_model,
            "input": text,
            "voice": self.qwen_voice,
            "response_format": "mp3",
            "speed": self.qwen_speed,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        logger.error(f"[Qwen TTS] API 失败 ({resp.status}): {error_text}")
                        return await self._fallback_tts(text)
                    audio_data = await resp.read()

            with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_file:
                tmp_file.write(audio_data)
                tmp_path = tmp_file.name

            logger.info(f"[Qwen TTS] ✅ 合成成功: {tmp_path}")
            return tmp_path

        except asyncio.TimeoutError:
            logger.error("[Qwen TTS] 请求超时")
            return await self._fallback_tts(text)
        except Exception as e:
            logger.error(f"[Qwen TTS] 异常: {e}")
            return await self._fallback_tts(text)

    async def _siliconflow_tts(self, text: str) -> Optional[str]:
        api_key = self.siliconflow_api_key
        if not api_key:
            logger.warning("[硅基流动] 未配置 API Key，跳过")
            return await self._fallback_tts(text)

        url = "https://api.siliconflow.cn/v1/audio/speech"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.siliconflow_model,
            "input": text,
            "voice": self.siliconflow_voice,
            "response_format": "mp3",
            "speed": self.siliconflow_speed,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=30) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        logger.error(f"[硅基流动] API 失败 ({resp.status}): {error_text}")
                        return await self._fallback_tts(text)
                    audio_data = await resp.read()

            with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_file:
                tmp_file.write(audio_data)
                tmp_path = tmp_file.name

            logger.info(f"[硅基流动] ✅ 合成成功: {tmp_path}")
            return tmp_path

        except Exception as e:
            logger.error(f"[硅基流动] 异常: {e}")
            return await self._fallback_tts(text)

    async def _edge_tts(self, text: str) -> Optional[str]:
        try:
            import edge_tts
            communicate = edge_tts.Communicate(
                text, self.edge_voice,
                rate=f"{int((self.speed - 1) * 100):+d}%"
            )
            tmpname = tempfile.mktemp(suffix=".mp3")
            await communicate.save(tmpname)
            logger.info(f"[Edge TTS] ✅ 合成成功: {tmpname}")
            return tmpname
        except ImportError:
            logger.error("[Edge TTS] edge-tts 未安装")
            return None
        except Exception as e:
            logger.error(f"[Edge TTS] 错误: {e}")
            return None

    async def _fallback_tts(self, text: str) -> Optional[str]:
        """依次尝试备选引擎"""
        if self.provider == "qwen":
            return await self._edge_tts(text)
        return await self._edge_tts(text)