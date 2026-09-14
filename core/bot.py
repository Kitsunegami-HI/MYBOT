import asyncio
from .adapter import Adapter
from .event import BaseEvent
from .plugin_manager import PluginManager

_bot_instance = None


class Bot:
    def __init__(self):
        global _bot_instance
        _bot_instance = self
        self.adapters: list[Adapter] = []
        self.plugin_manager = PluginManager()
        self.start_time = None
        self.running = False

    @classmethod
    def get_instance(cls):
        return _bot_instance

    def add_adapter(self, adapter: Adapter):
        adapter.register_event_handler(self._handle_event)
        self.adapters.append(adapter)

    async def _handle_event(self, event: BaseEvent):
        await self.plugin_manager.process_event(event)

    async def run(self):
        import time
        print("[Bot] 启动中...")
        self.start_time = time.time()
        self.running = True
        self.plugin_manager.load_all()

        # 安全启动每个适配器，单个失败不影响整体
        async def safe_start(adapter):
            try:
                await adapter.start()
            except Exception as e:
                print(f"[Bot] 适配器 {adapter.platform_name} 异常退出: {e}")

        tasks = [asyncio.create_task(safe_start(adapter)) for adapter in self.adapters]
        await asyncio.gather(*tasks, return_exceptions=True)

    def get_adapters_status(self):
        return [
            {
                "name": adp.platform_name,
                "running": True
            }
            for adp in self.adapters
        ]

    def get_plugins_info(self):
        return [
            {
                "name": name,
                "has_command_handler": bool(p.commands),
                "has_event_handler": p.has_event_handler
            }
            for name, p in self.plugin_manager.plugins.items()
        ]

    def get_system_info(self):
        import time, platform, sys
        uptime = 0
        if self.start_time:
            uptime = int(time.time() - self.start_time)
        return {
            "python_version": platform.python_version(),
            "system": platform.system(),
            "uptime_seconds": uptime,
            "running": self.running
        }