"""Lifecycle regression tests with no adapters connected to real services."""
import asyncio
import io
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from core.bot import Bot
from core.plugin_manager import PluginManager


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_adapter_failure_and_cancellation_are_visible(self):
        with patch("core.bot._bot_instance", None):
            bot = Bot()
        bot.plugin_manager.load_all = Mock()
        started = asyncio.Event()

        async def wait():
            started.set()
            await asyncio.Event().wait()

        for name, effect in [("bad", ValueError("private detail")), ("once", None), ("worker", wait)]:
            bot.add_adapter(SimpleNamespace(platform_name=name, register_event_handler=Mock(),
                                            start=AsyncMock(side_effect=effect), stop=AsyncMock()))
        self.assertEqual([row["state"] for row in bot.get_adapters_status()], ["ready"] * 3)
        task = asyncio.create_task(bot.run())
        await asyncio.wait_for(started.wait(), 2)
        rows = bot.get_adapters_status()
        self.assertEqual([row["state"] for row in rows], ["failed", "stopped", "running"])
        self.assertEqual([row["running"] for row in rows], [False, False, True])
        self.assertNotIn("private detail", str(rows))
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await bot.shutdown()
        self.assertEqual(bot.get_adapters_status()[-1]["state"], "stopped")
        for adapter in bot.adapters:
            adapter.stop.assert_awaited_once()

    async def test_duplicate_discovery_keeps_one_scheduled_task(self):
        manager = PluginManager()
        started = asyncio.Event()
        async def schedule(plugin):
            started.set()
            await asyncio.Event().wait()

        mod = SimpleNamespace(schedule=AsyncMock(side_effect=schedule))
        with patch("core.plugin_manager.os.listdir", return_value=["unit_timer.py"]), \
             patch("core.plugin_manager.importlib.import_module", return_value=mod):
            manager.load_all()
            timer = manager.plugins["unit_timer"].schedule_task
            manager.load_all()
            self.assertIs(timer, manager.plugins["unit_timer"].schedule_task)
        await asyncio.wait_for(started.wait(), 2)
        await manager.plugins["unit_timer"].stop()
        self.assertTrue(timer.done())
        mod.schedule.assert_awaited_once()

    async def test_console_stops_at_eof(self):
        from adapters.console_adapter import ConsoleAdapter
        with patch("sys.stdin", io.StringIO("")):
            await asyncio.wait_for(ConsoleAdapter().start(), timeout=2)
