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
        self._adapter_states = {}
        self.plugin_manager = PluginManager()
        self.start_time = None
        self.running = False

    @classmethod
    def get_instance(cls):
        return _bot_instance

    def add_adapter(self, adapter: Adapter):
        adapter.register_event_handler(self._handle_event)
        self.adapters.append(adapter)
        self._adapter_states[id(adapter)] = "ready"

    async def _handle_event(self, event: BaseEvent):
        await self.plugin_manager.process_event(event)

    async def run(self):
        import time
        print("[Bot] 启动中...")
        self.start_time = time.time()
        self.running = True
        self.plugin_manager.load_all()
        print(f"[插件] 已加载: {list(self.plugin_manager.plugins)}")

        # 安全启动每个适配器，单个失败不影响整体
        async def safe_start(adapter):
            self._adapter_states[id(adapter)] = "running"
            try:
                await adapter.start()
            except asyncio.CancelledError:
                self._adapter_states[id(adapter)] = "stopped"
                raise
            except Exception as exc:
                self._adapter_states[id(adapter)] = "failed"
                print(f"[Bot] 适配器 {adapter.platform_name} 异常退出 ({type(exc).__name__})")
            else:
                self._adapter_states[id(adapter)] = "stopped"

        await asyncio.gather(*(safe_start(adapter) for adapter in self.adapters), return_exceptions=True)

    async def shutdown(self):
        self.running = False
        await asyncio.gather(*(adp.stop() for adp in self.adapters),
                             *(plugin.stop() for plugin in self.plugin_manager.plugins.values()),
                             return_exceptions=True)

    def get_adapters_status(self):
        """Report the adapter task's lifecycle, independent of transport connectivity."""
        result = []
        for adapter in self.adapters:
            state = self._adapter_states.get(id(adapter), "ready")
            result.append({"name": adapter.platform_name, "running": state == "running", "state": state})
        return result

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
