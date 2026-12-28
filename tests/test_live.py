"""Offline tests. No public room, inference, or saved user configuration."""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from core.live_engine import LiveEngine


def make_agent():
    agent = SimpleNamespace(main_ai=object(), sub_ai=None, content_filter=None, bili_adapter=None,
                            is_user_blocked=Mock(return_value=False))
    agent.set_bili_adapter = lambda adapter: setattr(agent, "bili_adapter", adapter)
    engine = agent.live_engine = LiveEngine(agent)
    agent.get_live_status = engine.get_status
    agent.start_live = engine.start
    agent.end_live = engine.stop
    agent.live_switch_sis = engine.switch_to_sis
    agent.live_switch_sister = engine.switch_to_sister
    engine.load_config({"live": {"enabled": True, "sister_name": "小莓"},
                        "bilibili_live": {"room_id": "42", "uid": "101", "blacklist_users": [9],
                                          "cookie": "SESSDATA=fake; bili_jct=fake"}})
    return agent


class RehearsalTests(unittest.IsolatedAsyncioTestCase):
    async def test_activity_and_persona_change_keeps_conversation(self):
        engine = LiveEngine()
        await engine.start("搭积木")
        first = await engine.receive_danmaku("", "在做什么？")
        self.assertIn("搭积木", first)
        await engine.switch_to_sis()
        await engine.set_activity("给纸飞机设计一个机场", False)
        reply = await engine.receive_danmaku("观众", "现在在做什么？")
        self.assertIn("纸飞机", reply)
        self.assertEqual(engine.chat_history[-1]["name"], "妹妹")
        data = engine.get_status()
        self.assertEqual((data["chat_count"], data["reply_count"]), (2, 2))
        self.assertIsNone(data["popularity"])
        self.assertIsNone(data["likes"])
        self.assertIn(first, [h["content"] for h in data["history"]])

    async def test_boundary_and_frozen_clock(self):
        engine = LiveEngine()
        with self.assertRaises(ValueError):
            await engine.switch_to_sis()
        with self.assertRaises(ValueError):
            await engine.start(with_stream=True)
        with self.assertRaises(ValueError):
            await engine.start(auto_reply=True)
        with patch("core.live_engine.time") as clock:
            clock.monotonic.return_value = 100
            await engine.start()
            with self.assertRaises(ValueError):
                await engine.start()
            clock.monotonic.return_value = 90101
            await engine.stop()
            clock.monotonic.return_value = 120000
            self.assertEqual(engine.get_status()["duration"], 90001)
        with self.assertRaises(ValueError):
            await engine.receive_danmaku("", "不应处理")
        self.assertFalse(engine.is_live)

    async def test_bounded_history_counts_and_reset(self):
        engine = LiveEngine()
        await engine.start()
        for i in range(110):
            await engine.receive_danmaku("用户", str(i))
        self.assertEqual(len(engine.chat_history), 100)
        self.assertEqual(engine.get_status()["chat_count"], 110)
        await engine.stop()
        await engine.start()
        self.assertEqual(engine.chat_count, 0)
        self.assertEqual(len(engine.chat_history), 1)


class HostTests(unittest.IsolatedAsyncioTestCase):
    async def test_cost_ceiling_and_idle_pacing_survive_control_changes(self):
        agent = make_agent()
        agent.live_line = AsyncMock(return_value="WAIT")
        engine = agent.live_engine
        engine.config["max_ai_calls"] = 2
        await engine.start(use_ai=True)
        self.addAsyncCleanup(engine.stop)
        host = engine.director
        runtime = host.runtime
        runtime.clock = lambda: 100
        await host.pending
        self.assertGreaterEqual(host.deadline, 152)
        self.assertEqual(host.current["action"], "listen")
        self.assertTrue(engine.get_status()["host_waiting"])
        await engine.receive_danmaku("观众", "有新计划吗？")
        await host.pending
        await host.set_control("manual")
        await host.set_control("auto")
        engine.config["max_ai_calls"] = 800
        await engine.receive_danmaku("观众", "还有问题")
        self.assertEqual(engine.chat_history[-1]["state"], "paused")
        self.assertIsNone(host.pending)
        self.assertEqual(runtime.snapshot()["calls"], {"host": 1, "reply": 1})
        self.assertEqual(agent.live_line.await_count, 2)
        await engine.stop()
        self.assertEqual(engine.get_status()["runtime"]["used"], 2)
        await engine.start(control="together", use_ai=True)
        self.assertEqual(engine.get_status()["runtime"]["used"], 0)

    async def test_failed_model_cools_down_and_recovers(self):
        agent = make_agent()
        agent.live_line = AsyncMock(side_effect=[TimeoutError()] * 3 + ["恢复了"])
        engine = agent.live_engine
        await engine.start(use_ai=True, control="together")
        self.addAsyncCleanup(engine.stop)
        host = engine.director
        now = 100
        host.runtime.clock = lambda: now
        for i in range(3):
            await engine.receive_danmaku("小乙", f"测试{i}")
            await host.pending
        self.assertEqual(host.runtime.snapshot()["cooldown"], 60)
        await engine.receive_danmaku("小乙", "试试")
        self.assertEqual(agent.live_line.await_count, 3)
        self.assertEqual(engine.chat_history[-1]["state"], "paused")
        now += 61
        await engine.receive_danmaku("小乙", "再试试")
        await host.pending
        self.assertEqual(host.last_error, "")
        self.assertEqual(host.runtime.failures, 0)
        self.assertEqual(engine.reply_count, 1)

    async def test_queue_targets_selected_question_and_flushes_on_activity_change(self):
        agent = make_agent()
        agent.live_line = AsyncMock(return_value="好")
        engine = agent.live_engine
        await engine.start(use_ai=True, control="together")
        self.addAsyncCleanup(engine.stop)
        host = engine.director
        await engine.receive_danmaku("甲", "想看猫咪")
        await engine.receive_danmaku("乙", "怎么画猫？")
        await engine.receive_danmaku("丙", "画个翅膀")
        original, question, last = engine.chat_history
        await host.pending
        await host._tick()
        self.assertEqual(question["state"], "answered")
        self.assertEqual(engine.chat_history[-1]["reply_to"], question["id"])
        self.assertIn("怎么画猫", agent.live_line.await_args.args[1])
        self.assertNotIn("画个翅膀", agent.live_line.await_args.args[1])
        await engine.set_activity("折纸", False)
        self.assertEqual(last["state"], "cancelled")
        self.assertFalse(host.runtime.queue)
        self.assertEqual(original["state"], "answered")

    async def test_ai_chooses_gesture_independently_from_face(self):
        agent = make_agent()
        agent.live_line = AsyncMock(return_value="{{anim:nod}}{{expr:happy:0.6}}今天一起搭个小舞台。")
        engine = agent.live_engine
        await engine.start("手工", use_ai=True)
        self.addAsyncCleanup(engine.stop)
        await engine.director.pending
        self.assertEqual(engine.chat_history[-1]["content"], "今天一起搭个小舞台。")
        cue = engine.director.current
        self.assertEqual((cue["action"], cue["mood"], cue["weight"]), ("nod", "happy", .6))
        self.assertNotIn("舞台", str(cue))

    async def test_instant_takeover_does_not_leave_pending_turn(self):
        agent = make_agent()
        agent.live_line = AsyncMock(return_value="你好")
        engine = agent.live_engine
        await engine.start(use_ai=True)
        self.addAsyncCleanup(engine.stop)
        await engine.director.set_control("manual")
        self.assertIsNone(engine.director.pending)
        await engine.director.set_control("auto")
        await engine.receive_danmaku("朋友", "你好")
        await engine.director.pending
        self.assertEqual(engine.reply_count, 1)

    async def test_manual_and_together(self):
        engine = LiveEngine()
        await engine.start("折纸")
        self.addAsyncCleanup(engine.stop)
        director = engine.director
        await director.set_control("manual")
        await engine.receive_danmaku("小明", "你好")
        await director.join("这段我来讲")
        self.assertEqual(engine.reply_count, 0)
        self.assertIsNone(director.pending)
        await director.set_control("together")
        await director.join("下一步是什么？")
        await director.pending
        self.assertEqual(engine.chat_history[-1]["role"], "host")
        await director.set_control("auto")
        self.assertEqual(engine.get_status()["control"], "auto")

    async def test_autonomous_turn_and_cancel_on_takeover(self):
        agent = make_agent()
        agent.live_line = AsyncMock(return_value="今天要不要试试纸飞机？")
        engine = agent.live_engine
        await engine.start("手工", use_ai=True)
        self.addAsyncCleanup(engine.stop)
        await engine.director.pending
        self.assertIn("纸飞机", engine.chat_history[-1]["content"])
        entered = asyncio.Event()
        async def slow(*args):
            entered.set()
            await asyncio.Event().wait()
        agent.live_line = slow
        await engine.receive_danmaku("朋友", "新问题")
        await asyncio.wait_for(entered.wait(), 2)
        previous = engine.director.pending
        await engine.director.set_control("manual")
        await asyncio.gather(previous, return_exceptions=True)
        self.assertEqual(engine.chat_history[-1]["role"], "viewer")

    async def test_no_transcript_on_motion_socket_and_context_cues(self):
        agent = make_agent()
        agent._push_avatar = Mock()
        engine = agent.live_engine
        await engine.start("粘土雕塑")
        self.addAsyncCleanup(engine.stop)
        for line, cue in (("晚上好", "wave"), ("今天好可爱", "shy"), ("为什么？", "think"),
                          ("有点难过", "care"), ("哈哈哈", "laugh")):
            await engine.receive_danmaku("我的昵称", line)
            self.assertEqual(engine.director.current["action"], cue)
            self.assertNotIn("我的昵称", str(agent._push_avatar.call_args))
            self.assertNotIn(line, str(agent._push_avatar.call_args))

    async def test_rehearsal_without_model_never_calls_ai(self):
        agent = make_agent()
        agent.live_line = AsyncMock()
        engine = agent.live_engine
        await engine.start("读书")
        self.addAsyncCleanup(engine.stop)
        await engine.director._turn()
        self.assertIn("读书", engine.chat_history[-1]["content"])
        agent.live_line.assert_not_called()


class BiliTransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.agent = make_agent()
        self.engine = self.agent.live_engine
        from adapters.bilibili_live_adapter import BilibiliLiveAdapter
        self.start_patch = patch.object(BilibiliLiveAdapter, "start", new_callable=AsyncMock)
        self.start_patch.start()
        self.addCleanup(self.start_patch.stop)
        self.addAsyncCleanup(self.engine.stop)

    async def connect(self, auto=False):
        await self.engine.start("观众一起写推理故事", mode="bilibili", auto_reply=auto)
        self.adapter = self.agent.bili_adapter
        self.adapter.live_room.send_danmaku = AsyncMock()
        await self.adapter.handle_event("VERIFICATION_SUCCESSFUL", {})
        return self.adapter.live_room.send_danmaku

    async def chat(self, uid=7, text="你好"):
        await self.adapter.handle_event("DANMU_MSG", {"data": {"info": [[], text, [uid, "小甲"]]}})

    async def test_burst_queue_prioritizes_questions_and_expires(self):
        send = await self.connect(auto=True)
        host = self.engine.director
        now = 100
        host.runtime.clock = lambda: now
        host.runtime.next_reply = 102
        self.adapter._generate = AsyncMock(return_value="好呀")
        for i in range(6):
            await self.chat(uid=i + 30, text=f"建议画{i}朵花")
        await self.chat(uid=17, text="下一步干什么？")
        await self.chat(uid=17, text="又问一次？")
        self.assertEqual(len(host.runtime.queue), 6)
        self.assertEqual(self.engine.chat_history[0]["state"], "busy")
        self.assertEqual(self.engine.chat_history[-1]["state"], "busy")
        self.assertIsNone(host._tick())
        now = 102
        await host._tick()
        self.assertEqual(self.adapter._generate.await_args.args[0], "17")
        send.assert_awaited_once()
        now = 122
        self.assertIsNone(host._tick())
        self.assertEqual(host.runtime.outcomes["expired"], 5)
        self.assertNotIn("画", str(host.runtime.snapshot()))

    async def test_filter_and_reply_share_budget_and_keep_other_sessions_separate(self):
        self.engine.config["max_ai_calls"] = 2
        self.agent.sub_ai = SimpleNamespace(model="test", chat=AsyncMock(return_value={"content": "ANSWER"}))
        send = await self.connect(auto=True)
        self.adapter._generate = AsyncMock(return_value="谢谢")
        await self.chat(text="推荐个好看的故事")
        self.assertFalse(self.agent.sub_ai.chat.await_args.kwargs["remember"])
        await self.chat(text="下一步呢？")
        self.assertEqual(self.engine.chat_history[-1]["state"], "paused")
        self.assertEqual(self.engine.get_status()["runtime"]["calls"], {"filter": 1, "reply": 1})
        send.assert_awaited_once()

    async def test_cancel_resistant_reply_cannot_publish_on_reentry(self):
        send = await self.connect(auto=True)
        host = self.engine.director
        entered = asyncio.Event()

        async def late(*args):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return "迟到的旧回复"

        self.adapter._generate = late
        first = asyncio.create_task(self.chat())
        await asyncio.wait_for(entered.wait(), 2)
        await self.chat(uid=8, text="下一个问题？")
        await host.set_control("manual")
        await host.set_control("auto")
        await asyncio.gather(first, return_exceptions=True)
        self.assertEqual([r["state"] for r in self.engine.chat_history], ["cancelled", "cancelled"])
        self.assertFalse(host.runtime.queue)
        self.assertEqual(self.engine.reply_count, 0)
        send.assert_not_awaited()

    async def test_disconnect_discards_waiting_comments(self):
        send = await self.connect(auto=True)
        host = self.engine.director
        host.runtime.next_reply = host.runtime.clock() + 5
        await self.chat(text="怎么回事？")
        self.assertEqual(self.engine.chat_history[-1]["state"], "queued")
        await self.adapter.handle_event("DISCONNECT", {})
        await self.adapter.handle_event("VERIFICATION_SUCCESSFUL", {})
        self.assertFalse(host.runtime.queue)
        self.assertEqual(self.engine.chat_history[-1]["state"], "cancelled")
        send.assert_not_awaited()

    async def test_monitor_records_only_observed_events(self):
        send = await self.connect()
        await self.chat()
        await self.chat(9)
        await self.chat(101)
        await self.chat(text="[AI] 测试")
        await self.adapter.handle_event("DANMU_MSG", {"data": None})
        await self.adapter.handle_event("VIEW", {"data": 87})
        await self.adapter.handle_event("LIKE_INFO_V3_UPDATE", {"data": {"data": {"click_count": 8}}})
        data = self.engine.get_status()
        self.assertEqual((data["chat_count"], data["popularity"], data["likes"]), (1, 87, 8))
        self.assertNotIn("SESSDATA", str(data))
        with self.assertRaises(ValueError):
            await self.engine.receive_danmaku("试播", "测试")
        send.assert_not_awaited()

    async def test_public_context_rate_limit_and_stats(self):
        send = await self.connect(auto=True)
        calls = []

        async def generate(**kwargs):
            calls.append(kwargs)
            yield "线索来了。" * 10

        self.agent.process_message_stream = generate
        await self.chat()
        await self.chat(text="主播你好")
        self.assertTrue(calls[0]["is_group"])
        self.assertEqual(calls[0]["session_id"], "bilibili_live_room42_user7")
        self.assertIn("推理故事", calls[0]["live_context"])
        send.assert_awaited_once()
        self.assertLessEqual(len(send.await_args.args[0].text), 30)
        self.assertEqual(self.engine.get_status()["reply_count"], 1)
        self.assertEqual(self.engine.chat_history[-1]["state"], "busy")

    async def test_ai_can_host_without_posting(self):
        await self.engine.start("讨论模型", mode="bilibili", use_ai=True)
        self.adapter = self.agent.bili_adapter
        self.adapter.live_room.send_danmaku = AsyncMock()
        self.adapter._generate = AsyncMock(return_value="今天聊一聊模型")
        await self.adapter.handle_event("VERIFICATION_SUCCESSFUL", {})
        await self.chat()
        self.assertEqual(self.engine.reply_count, 1)
        self.adapter.live_room.send_danmaku.assert_not_awaited()

    async def test_failed_send_is_not_recorded_as_success(self):
        send = await self.connect(auto=True)
        self.adapter._generate = AsyncMock(return_value="嗨")
        send.side_effect = RuntimeError("offline")
        await self.chat()
        self.assertEqual(self.engine.reply_count, 0)
        self.assertEqual(self.engine.chat_history[-1]["state"], "failed")

    async def test_late_callbacks_cannot_reply_after_stop(self):
        send = await self.connect(auto=True)
        started = asyncio.Event()

        async def generate(*args):
            started.set()
            await asyncio.Event().wait()

        self.adapter._generate = generate
        task = asyncio.create_task(self.chat())
        await asyncio.wait_for(started.wait(), 2)
        await self.engine.stop()
        await asyncio.gather(task, return_exceptions=True)
        await self.engine.start()
        await self.chat()
        self.assertEqual(self.engine.chat_count, 0)
        send.assert_not_awaited()


class LiveAPITests(unittest.IsolatedAsyncioTestCase):
    async def test_authenticated_rehearsal(self):
        import httpx
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN": "offline-regression-test-token"}):
            from core import web_server
            from core.auth import get_admin_token
        agent = make_agent()
        transport = httpx.ASGITransport(app=web_server.app)
        with patch.object(web_server, "_live_agent", return_value=agent):
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver/api/live/") as c:
                self.assertEqual((await c.post("start", json={})).status_code, 401)
                c.headers["X-MyBot-Token"] = get_admin_token()
                self.assertEqual((await c.post("start", json={"mode": "wrong"})).status_code, 422)
                self.assertEqual((await c.post("rehearse", json={"text": "测试"})).status_code, 409)
                self.assertEqual((await c.post("start", json={})).status_code, 200)
                self.assertEqual((await c.post("activity", json={"topic": "读童话"})).status_code, 200)
                self.assertEqual((await c.post("switch_sis")).status_code, 200)
                data = (await c.post("rehearse", json={"text": "在做什么？"})).json()["live"]
                self.assertIn("读童话", data["history"][-1]["content"])
                self.assertEqual(data["host"], "小莓")
                self.assertEqual((await c.post("stop")).status_code, 200)
                self.assertEqual((await c.get("status")).json()["status"], "offline")
