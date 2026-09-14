from typing import Optional


class ContentFilter:
    def __init__(self, config: dict):
        self.config = config.get("content_filter", {})
        self.enabled = self.config.get("enabled", False)
        self.mode = self.config.get("mode", "keyword")
        self.block_words = self.config.get("block_words", [])
        self.ai_provider = self.config.get("ai_provider", "")
        self.ai_api_key = self.config.get("ai_api_key", "")
        self.ai_model = self.config.get("ai_model", "omni-moderation-latest")

    def reload_config(self, config: dict):
        self.config = config.get("content_filter", {})
        self.enabled = self.config.get("enabled", False)
        self.mode = self.config.get("mode", "keyword")
        self.block_words = self.config.get("block_words", [])
        self.ai_provider = self.config.get("ai_provider", "")
        self.ai_api_key = self.config.get("ai_api_key", "")
        self.ai_model = self.config.get("ai_model", "omni-moderation-latest")

    def check(self, text: str) -> bool:
        if not self.enabled:
            return True
        if self.mode in ("keyword", "both"):
            for word in self.block_words:
                if word and word in text:
                    return False
        if self.mode in ("ai", "both") and self.ai_api_key:
            try:
                import openai
                client = openai.OpenAI(api_key=self.ai_api_key,
                                       base_url=self.ai_provider or "https://api.openai.com/v1")
                response = client.moderations.create(input=text, model=self.ai_model)
                result = response.results[0]
                if result.flagged:
                    return False
            except Exception as e:
                print(f"[ContentFilter] AI moderation error: {e}")
                return True
        return True