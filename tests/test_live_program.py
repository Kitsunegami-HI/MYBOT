"""Director and worker regression tests. No accounts, external calls or published messages."""
import asyncio
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from core.live_engine import LiveEngine
from core.live_program import parse_segment
from core.personas import PRESETS


def proposal(kind="poll"):
    return json.dumps(dict(kind=kind, title="下一幕会发生什么", seconds=30,
                           line="{{anim:nod}}想听听大家的看法。"), ensure_ascii=False)


class DirectorTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.worker = AsyncMock(return_value={"content":'{"options":["森林","海边"]}'})
        self.main = AsyncMock(return_value=proposal())
        self.agent = SimpleNamespace(main_ai=object(), sub_ai=SimpleNamespace(chat=self.worker),
                                     live_line=self.main, content_filter=None, _push_avatar=Mock())
        self.engine = LiveEngine(self.agent)
        self.host = self.engine.director
        self.addAsyncCleanup(self.engine.stop)

    async def start(self, **options):
        await self.engine.start("编故事", use_ai=True, **options)
        await self.host.pending

    async def advance(self):
        await self.host.advance(self.host.presence.session, self.host.program.number)
        await self.host.pending

    async def test_vote_change_and_result_flow_into_following_turn(self):
        await self.start()
        self.assertEqual(self.host.current["action"], "nod")
        self.assertEqual(self.host.program.segment.source, "sub")
        self.assertEqual(self.worker.await_args.kwargs, {"remember":False,"enable_tools":False})
        self.assertEqual(self.host.runtime.snapshot()["calls"], {"host":1,"prepare":1})
        for name, text in (("甲", "A"), ("甲", "选 B"), ("乙", "ｂ")):
            await self.engine.receive_danmaku(name, text)
        self.assertEqual(self.main.await_count, 1)
        self.assertEqual(self.host.program.counts(), [0, 2])
        self.main.return_value = "我们就从海边开始吧。"
        await self.advance()
        self.assertIn("0 比 2 · 海边", self.main.await_args.args[1])
        self.assertNotIn("甲", self.main.await_args.args[1])
        self.assertNotIn("海边", str(self.agent._push_avatar.call_args_list))
        self.assertEqual(self.engine.get_status()["program"]["previous_result"], "0 比 2 · 海边")
        self.assertFalse(self.host.program.votes)

    async def test_clock_pauses_for_partner_and_media_and_resumes_once(self):
        await self.engine.start()
        now = 10.
        self.host.runtime.clock = lambda: now
        await self.advance()
        now += 3
        await self.host.set_control("manual")
        session = self.host.presence.session
        now += 80
        self.assertIsNone(self.host._tick())
        self.assertEqual(self.host.program.remaining, 32)
        with self.assertRaises(ValueError):
            await self.advance()
        await self.host.set_control("auto")
        self.host.set_media(session, 2, "video_playing")
        now += 10
        self.assertIsNone(self.host._tick())
        self.host.set_media(session, 3, "video_ended")
        now += 31
        self.assertIsNone(self.host._tick())
        now += 2
        await self.host._tick()
        self.assertIn("无人投票", self.host.program.previous_result)
        self.main.assert_not_called()
        self.worker.assert_not_called()

    async def test_director_cannot_invoke_disabled_worker_or_consume_last_call(self):
        await self.start(persona=PRESETS["mellow"])
        self.assertEqual(self.host.program.segment.source, "fallback")
        self.assertNotIn("可用 poll", self.main.await_args.args[1])
        await self.engine.stop()
        self.engine.config["max_ai_calls"] = 2
        await self.start()
        self.assertEqual(self.host.runtime.remaining, 1)
        self.worker.assert_not_awaited()

    async def test_rejected_worker_content_never_reaches_chat(self):
        self.agent.content_filter=SimpleNamespace(check=lambda text: "森林" not in text)
        await self.start()
        self.assertEqual(self.engine.chat_history, [])
        self.assertFalse(self.host.program.segment)
        self.assertEqual(self.host.runtime.outcomes["filtered"], 1)

    async def test_stale_commands_and_bad_json(self):
        self.assertIsNone(parse_segment('{"kind":"poll"'))
        self.assertIsNone(parse_segment('{"kind":"talk","title":"标题","line":"你好","tool":"exec"}'))
        self.assertEqual(parse_segment("WAIT").kind, "rest")
        self.worker.return_value = {"content":'{"options":["a","A"]}'}
        await self.start()
        self.assertEqual(self.host.program.segment.source, "fallback")
        with self.assertRaises(ValueError):
            await self.host.advance(self.host.presence.session, 0)
        with self.assertRaises(ValueError):
            await self.host.advance("old", self.host.program.number)

    async def test_persona_switch_invalidates_late_worker(self):
        entered = asyncio.Event()
        async def slow(*args, **kwargs):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return {"content":'{"options":["旧内容","不应出现"]}'}
        self.worker.side_effect = slow
        await self.engine.start(use_ai=True)
        old = self.host.pending
        await asyncio.wait_for(entered.wait(), 2)
        await self.engine.set_persona(self.host.presence.session, PRESETS["analyst"])
        await asyncio.gather(old, return_exceptions=True)
        self.assertEqual(self.host.runtime.snapshot()["used"], 2)
        self.assertNotIn("旧内容", str(self.engine.get_status()))
        self.assertEqual(self.engine.get_status()["persona"], "analyst")
        self.assertFalse(self.host.program.segment)
        self.assertFalse(self.host.program.preparing)

    async def test_new_show_has_no_previous_votes_or_persona(self):
        await self.start(persona=PRESETS["spark"])
        await self.engine.receive_danmaku("小甲", "A")
        await self.engine.stop()
        await self.engine.start()
        self.assertEqual(self.host.program.votes, {})
        self.assertEqual(self.engine.persona.key, "default")
