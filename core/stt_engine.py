import asyncio
import tempfile
import os
from typing import Optional
from openai import OpenAI


class STTEngine:
    def __init__(self, config: dict):
        self.config = config.get("stt", {})
        self.enabled = self.config.get("enabled", False)
        self.provider = self.config.get("provider", "whisper_api")
        self.api_base = self.config.get("api_base", "")
        self.api_key = self.config.get("api_key", "")
        self.model = self.config.get("model", "whisper-1")

    def reload_config(self, config: dict):
        self.config = config.get("stt", {})
        self.enabled = self.config.get("enabled", False)
        self.provider = self.config.get("provider", "whisper_api")
        self.api_base = self.config.get("api_base", "")
        self.api_key = self.config.get("api_key", "")
        self.model = self.config.get("model", "whisper-1")

    async def transcribe(self, audio_file_path: str) -> Optional[str]:
        if not self.enabled:
            return None
        if self.provider == "whisper_api":
            return await self._whisper_api(audio_file_path)
        return None

    async def _whisper_api(self, file_path: str) -> Optional[str]:
        try:
            client = OpenAI(api_key=self.api_key, base_url=self.api_base or "https://api.openai.com/v1")
            with open(file_path, "rb") as f:
                result = client.audio.transcriptions.create(model=self.model, file=f)
            return result.text
        except Exception as e:
            print(f"[STT] Error: {e}")
            return None