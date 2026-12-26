"""自主心跳（core/autonomy.py）离线测试：不联网、不调用真实模型。"""
import asyncio
import json
import os
import unittest
from datetime import datetime
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import yaml

from core import autonomy
from core.autonomy import AutonomyRunner, AutonomyStore, in_active_hours, load_settings, parse_json


def reply(data, tokens=100):
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                           usage=SimpleNamespace(total_tokens=tokens))


class SettingsTests(unittest.TestCase):
    def test_disabled_by_default_and_bad_values_fall_back(self):
        self.assertFalse(load_settings({})["enabled"])
        self.assertFalse(load_settings({"autonomy": {"enabled": "false"}})["enabled"])
        s = load_settings({"autonomy": {"interval_minutes": 0, "active_hours": "x", "max_wakes_per_day": "abc"}})
        self.assertEqual((s["interval_minutes"], s["active_hours"], s["max_wakes_per_day"]), (10, [9, 23], 12))

    def test_active_hours_and_json(self):
        self.assertTrue(in_active_hours(1, [20, 2]))
        self.assertFalse(in_active_hours(3, [20, 2]))
        self.assertFalse(in_active_hours(23, [9, 23]))
        self.assertEqual(parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        with self.assertRaises(ValueError):
            parse_json("没有")


class RunnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.now = datetime(2026, 12, 26, 12, 0).timestamp()
        self.config_path = os.path.join(self.tmp.name, "agents.yaml")
        self.config = {"autonomy": {"enabled": True, "path": os.path.join(self.tmp.name, "a")}}
        self.save()
        self.agent = SimpleNamespace(
            config_path=self.config_path, last_chat_at=0.0, _speaking=False,
            _llm_settings={"api_key": "k", "api_base": "https://api.deepseek.com/v1",
                           "sub_model": "sub"})
        self.search = Mock(return_value="搜索结果：猫会做梦")
        self.runner = AutonomyRunner(self.agent, load_settings(self.config),
                                     clock=lambda: self.now, search=self.search)
        self.runner.store = AutonomyStore(self.config["autonomy"]["path"], lambda: self.now)
        self.create = AsyncMock()
        self.runner._client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=self.create)), close=AsyncMock())
        self.runner._client_key = ("k", "https://api.deepseek.com/v1")

    def tearDown(self):
        self.tmp.cleanup()

    def save(self):
        with open(self.config_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(self.config, f, allow_unicode=True)

    def due(self):
        self.runner.store.set_meta("next_wake", self.now - 1)

    async def test_first_tick_only_schedules(self):
        self.assertTrue(await self.runner.tick())
        self.create.assert_not_awaited()

    async def test_goal_then_search_then_reflection(self):
        store = self.runner.store
        self.create.return_value = reply({"action": "none", "diary": "想了解梦", "new_goal": {"title": "弄懂猫做不做梦"}})
        self.due()
        await self.runner.tick()
        goal = store.active_goals()[0]
        self.assertEqual(goal["source"], "self")

        self.create.reset_mock()
        self.create.side_effect = [
            reply({"action": "search", "query": "猫 做梦", "expect": "不会", "goal_id": goal["id"]}),
            reply({"diary": "原来会做梦", "new_goal": {"title": "网页塞进来的目标"},
                   "goal_update": {"status": "done", "reason": "查清楚了", "progress": "会"}}),
        ]
        self.due()
        await self.runner.tick()
        self.search.assert_called_once_with("猫 做梦")
        self.assertEqual(self.create.await_count, 2)
        self.assertEqual(self.create.await_args.kwargs["model"], "deepseek-flash")
        self.assertEqual(self.create.await_args.kwargs["extra_body"], {"thinking": {"type": "disabled"}})
        self.assertEqual(store.active_goals(), [])
        self.assertEqual(store.recent_diary()[-1]["text"], "原来会做梦")
        self.assertEqual(store.usage(), {"wakes": 2, "tokens": 300})
        with open(store.view_path, encoding="utf-8") as f:
            self.assertIn("已完成", f.read())

    async def test_chat_and_limits_block_wake(self):
        self.due()
        self.agent.last_chat_at = self.now - 60
        await self.runner.tick()
        self.agent.last_chat_at, self.agent._speaking = 0.0, True
        await self.runner.tick()
        self.agent._speaking = False
        self.runner.store.add_usage(wakes=12)
        await self.runner.tick()
        self.create.assert_not_awaited()

    async def test_token_reserve_blocks_request(self):
        self.runner.store.add_usage(tokens=39900)
        self.due()
        await self.runner.tick()
        self.create.assert_not_awaited()

    async def test_errors_back_off_and_do_not_escape(self):
        self.create.side_effect = RuntimeError("boom")
        for _ in range(3):
            self.due()
            self.assertTrue(await self.runner.tick())
        self.assertEqual(self.runner.store.usage()["wakes"], 3)
        self.assertGreater(self.runner.store.get_meta("next_wake"), self.now + 3 * 3600)

    async def test_switch_off_in_file_stops_before_spending(self):
        self.config["autonomy"]["enabled"] = False
        self.save()
        self.due()
        self.assertFalse(await self.runner.tick())
        self.create.assert_not_awaited()

    async def test_shortened_interval_takes_effect(self):
        self.runner.store.set_meta("next_wake", self.now + 30 * 86400)
        await self.runner.tick()
        self.assertLessEqual(self.runner.store.get_meta("next_wake"), self.now + 4.8 * 3600)
        self.create.assert_not_awaited()

    async def test_goal_slots_and_reasons(self):
        store = self.runner.store
        self.assertEqual([store.add_goal({"title": t}) for t in "甲乙丙丁"], [True, True, True, False])
        first = store.active_goals()[0]["id"]
        store.update_goal(first, {"status": "dropped"})
        self.assertEqual(len(store.active_goals()), 3)
        store.update_goal(first, {"status": "dropped", "reason": "没兴趣了"})
        self.assertEqual(len(store.active_goals()), 2)

    async def test_configure_starts_once_and_stops(self):
        try:
            autonomy.configure(self.agent, self.config)
            task = autonomy._runner.task
            autonomy.configure(self.agent, self.config)
            self.assertIs(autonomy._runner.task, task)
            autonomy.configure(self.agent, {})
            self.assertIsNone(autonomy._runner)
            await asyncio.gather(task, return_exceptions=True)
            self.assertTrue(task.done())
        finally:
            autonomy.shutdown(self.agent)


if __name__ == "__main__":
    unittest.main()
