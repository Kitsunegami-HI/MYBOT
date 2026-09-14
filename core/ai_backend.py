import json
import os
from openai import AsyncOpenAI

class AIBackend:
    def __init__(self, api_key: str = "", base_url: str = "", model: str = "",
                 system_prompt: str = "", memory_file: str = None):
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url) if api_key and base_url else None
        self.model = model
        self.system_prompt = system_prompt
        self.conversation_history: list[dict] = []
        self.max_history = 20
        self.total_tokens = 0
        self.memory_file = memory_file
        self.long_memory: dict = {}
        if memory_file:
            self._load_memory()

    def _load_memory(self):
        if os.path.exists(self.memory_file):
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.long_memory = data.get("facts", {})
                    self.conversation_history = data.get("history", [])[-self.max_history:]
            except:
                pass

    def _save_memory(self):
        if self.memory_file:
            os.makedirs(os.path.dirname(self.memory_file), exist_ok=True)
            with open(self.memory_file, "w", encoding="utf-8") as f:
                json.dump({"facts": self.long_memory, "history": self.conversation_history},
                          f, ensure_ascii=False, indent=2)

    def remember(self, key: str, value: str):
        self.long_memory[key] = value
        self._save_memory()

    def recall(self, key: str) -> str:
        return self.long_memory.get(key, "")

    async def chat(self, user_message: str, enable_tools: bool = False, tools: list = None) -> dict:
        if not self.client:
            return {"content": "未配置 API Key，请在仪表盘中填入 API Key", "tool_calls": None, "tokens": 0}

        memory_context = ""
        if self.long_memory:
            facts = "\n".join([f"- {k}: {v}" for k, v in self.long_memory.items()])
            memory_context = f"\n\n你对用户的了解：\n{facts}"

        messages = [{"role": "system", "content": self.system_prompt + memory_context}]
        messages.extend(self.conversation_history[-self.max_history:])
        messages.append({"role": "user", "content": user_message})

        kwargs = {"model": self.model, "messages": messages, "temperature": 0.7}
        if enable_tools and tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        response = await self.client.chat.completions.create(**kwargs)
        choice = response.choices[0]

        if response.usage:
            self.total_tokens += response.usage.total_tokens

        self.conversation_history.append({"role": "user", "content": user_message})
        self.conversation_history.append(choice.message.model_dump())
        self._save_memory()

        return {
            "content": choice.message.content or "",
            "tool_calls": choice.message.tool_calls,
            "tokens": response.usage.total_tokens if response.usage else 0
        }

    async def chat_stream(self, user_message: str, enable_tools: bool = False, tools: list = None):
        """流式对话，逐字返回"""
        if not self.client:
            yield "未配置 API Key"
            return

        memory_context = ""
        if self.long_memory:
            facts = "\n".join([f"- {k}: {v}" for k, v in self.long_memory.items()])
            memory_context = f"\n\n你对用户的了解：\n{facts}"

        messages = [{"role": "system", "content": self.system_prompt + memory_context}]
        messages.extend(self.conversation_history[-self.max_history:])
        messages.append({"role": "user", "content": user_message})

        kwargs = {"model": self.model, "messages": messages, "temperature": 0.7, "stream": True}
        if enable_tools and tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        full_content = ""
        response = await self.client.chat.completions.create(**kwargs)
        
        async for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                content = chunk.choices[0].delta.content
                full_content += content
                yield content

        # 保存历史
        self.conversation_history.append({"role": "user", "content": user_message})
        self.conversation_history.append({"role": "assistant", "content": full_content})
        self._save_memory()

    def clear_history(self):
        self.conversation_history.clear()
        self._save_memory()