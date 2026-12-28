"""Offline attention, expression and media coordination with a controllable clock."""
import asyncio
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from core.live_engine import LiveEngine
from core.live_presence import LivePresence


class PresenceTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.state = LivePresence(lambda: self.now)

    def test_pleasant_reaction_outlives_gesture_then_returns_to_rest(self):
        self.state.react("shy")
        self.now += 8
        self.assertEqual(self.state.snapshot("auto")["mood"], "shy")
        self.now += 12
        self.assertEqual(self.state.snapshot("auto")["mood"], "warm")
        self.now += 150
        self.assertEqual(self.state.snapshot("auto")["mood"], "relaxed")

    def test_decay_independent_of_poll_frequency_and_burst_size(self):
        other = LivePresence(lambda: self.now)
        other.react("laugh")
        for _ in range(100):
            self.state.react("laugh")
        for _ in range(100):
            self.now += .1
            self.state.snapshot("auto")
        self.assertEqual(other.snapshot("auto"), self.state.snapshot("auto"))
        self.state.react("care")
        gentle = self.state.snapshot("auto")
        self.assertEqual((gentle["mood"], gentle["warmth"]), ("gentle", 0.))
        self.assertLess(gentle["energy"], .36)

    def test_attention_returns_to_media_and_manual_has_priority(self):
        self.state.scene("video_playing", 1)
        self.state.glance("chat", 2)
        self.assertEqual(self.state.snapshot("auto")["focus"], "chat")
        self.state.glance("partner", 4)
        self.assertEqual(self.state.snapshot("together")["focus"], "partner")
        self.now += 5
        self.assertEqual(self.state.snapshot("auto")["focus"], "screen")
        self.assertEqual(self.state.snapshot("manual")["focus"], "partner")

    def test_new_emotion_can_take_over_without_erasing_the_previous_one(self):
        self.state.react("care")
        self.state.react("think")
        data = self.state.snapshot("auto")
        self.assertGreater(data["care"], 0)
        self.assertEqual(data["mood"], "curious")
        self.state.react("laugh")
        self.assertEqual(self.state.snapshot("auto")["mood"], "bright")

    def test_duplicate_media_renews_lease_without_retriggering(self):
        self.state.scene("audio_playing", 1)
        self.now += 20
        self.assertFalse(self.state.scene("audio_playing", 2))
        self.now += 15
        self.assertFalse(self.state.expire())
        self.assertTrue(self.state.playing)
        self.now += 16
        self.assertTrue(self.state.expire())
        self.assertFalse(self.state.playing)
        self.assertFalse(self.state.scene("audio_playing", 1))

    def test_read_then_address_audience_then_return_to_video(self):
        self.state.scene("video_playing", 1)
        self.state.address(2.2, .63)
        self.assertEqual(self.state.snapshot("auto")["focus"], "chat")
        self.now += .7
        self.assertEqual(self.state.snapshot("auto")["focus"], "camera")
        self.now += 2.2
        self.assertEqual(self.state.snapshot("auto")["focus"], "screen")

    def test_change_of_scene_during_lead_clears_old_glance(self):
        self.state.address(2.2, .63)
        self.state.scene("audio_playing", 1)
        self.assertEqual(self.state.snapshot("auto")["focus"], "music")
        self.assertEqual(self.state.snapshot("manual")["focus"], "partner")


class SceneTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.agent = SimpleNamespace(main_ai=object(), content_filter=None, live_line=AsyncMock(return_value="好呀"),
                                     _push_avatar=Mock(), _play_tts_with_energy=AsyncMock())
        self.engine = LiveEngine(self.agent)
        self.host = self.engine.director
        self.addAsyncCleanup(self.engine.stop)

    async def test_media_at_start_blocks_opening_but_not_text_replies(self):
        await self.engine.start(use_ai=True, speak=True, media="audio_playing")
        self.host.deadline = 0
        self.assertIsNone(self.host._tick())
        self.agent.live_line.assert_not_awaited()
        await self.engine.receive_danmaku("观众", "你好漂亮")
        await self.host.pending
        self.assertEqual(self.engine.reply_count, 1)
        self.assertFalse(self.host.current["voice"])
        self.agent._play_tts_with_energy.assert_not_called()
        self.assertIn("不好意思", self.agent.live_line.await_args.args[0])
        self.assertNotIn("audio_playing", str(self.agent.live_line.await_args))
        self.host.set_media(self.host.presence.session, 2, "audio_ended")
        self.assertEqual(self.host.current["action"], "nod")
        self.host.deadline = 0
        await self.host._tick()
        await self.host.speech
        self.agent._play_tts_with_energy.assert_awaited_once()
        self.assertEqual(self.host.runtime.snapshot()["calls"], {"reply": 1, "host": 1})

    async def test_playback_cancels_late_warmup(self):
        entered = asyncio.Event()
        async def slow(*args):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return "旧暖场"

        self.agent.live_line = slow
        await self.engine.start(use_ai=True, speak=True)
        await asyncio.wait_for(entered.wait(), 1)
        task = self.host.pending
        self.host.set_media(self.host.presence.session, 2, "video_playing")
        await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(self.engine.chat_history, [])
        self.assertIsNone(self.host.pending)
        self.agent._play_tts_with_energy.assert_not_called()

    async def test_reconnecting_viewer_resumes_or_skips_the_last_action(self):
        await self.engine.start()
        now = 100.
        self.host.runtime.clock = lambda: now
        await self.engine.receive_danmaku("观众", "可爱")
        now += 1.5
        frame = self.host.current_frame()
        self.assertEqual((frame["action"], frame["offset"]), ("shy", 1.5))
        now += 8
        self.assertEqual(self.engine.get_status()["cue"]["action"], "idle")
        self.assertNotIn("voice", self.host.current_frame())
        self.assertEqual(self.host.current["action"], "shy")

    async def test_playback_stops_existing_voice_and_keeps_questions(self):
        entered = asyncio.Event()
        async def talk(*args):
            entered.set()
            await asyncio.Event().wait()

        self.agent._play_tts_with_energy = talk
        await self.engine.start(use_ai=True, speak=True)
        await asyncio.wait_for(entered.wait(), 1)
        await self.engine.receive_danmaku("观众", "下一个问题？")
        self.host.set_media(self.host.presence.session, 2, "audio_playing")
        await asyncio.gather(self.host.speech, return_exceptions=True)
        self.assertTrue(self.host.speech.cancelled())
        self.agent._push_avatar.assert_any_call({"type": "live_silence"})
        await self.host._tick()
        self.assertEqual(self.engine.reply_count, 1)

    async def test_filtered_and_manual_messages_do_not_steer_mood(self):
        await self.engine.start(use_ai=True, control="together")
        self.agent.content_filter = SimpleNamespace(check=lambda _: False)
        await self.engine.receive_danmaku("观众", "你好可爱")
        await self.host.set_control("manual")
        await self.engine.receive_danmaku("观众", "好难过")
        snapshot = self.engine.get_status()["presence"]
        self.assertEqual((snapshot["focus"], snapshot["mood"]), ("partner", "relaxed"))
        self.agent.live_line.assert_not_called()

    async def test_reading_a_burst_does_not_restart_gestures(self):
        await self.engine.start()
        for _ in range(14):
            self.host.observe("哈喽")
        gestures = [call.args[0] for call in self.agent._push_avatar.call_args_list
                    if call.args[0].get("action") == "read"]
        self.assertEqual(len(gestures), 1)
        await self.engine.receive_danmaku("观众", "你好漂亮")
        snapshot = self.engine.get_status()
        self.assertEqual(snapshot["cue"]["action"], "shy")
        self.assertEqual(snapshot["presence"]["focus"], "chat")
        self.assertEqual(snapshot["presence"]["mood"], "shy")
        self.assertGreater(snapshot["cue"]["lead_seconds"], 0)

    async def test_new_session_does_not_inherit_affect_or_old_signals(self):
        await self.engine.start()
        previous = self.engine.get_status()["session"]
        await self.engine.receive_danmaku("观众", "我好累")
        self.assertEqual(self.engine.get_status()["presence"]["mood"], "gentle")
        await self.engine.stop()
        self.assertIsNone(self.engine.get_status()["presence"])
        await self.engine.start()
        with self.assertRaises(ValueError):
            self.host.set_media(previous, 888, "window")
        self.assertEqual(self.engine.get_status()["presence"]["mood"], "relaxed")

    async def test_media_api_rejects_raw_content_and_stale_events(self):
        import httpx
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN": "offline-regression-test-token"}):
            from core import web_server
            from core.auth import get_admin_token
        await self.engine.start()
        self.agent.live_engine = self.engine
        transport = httpx.ASGITransport(app=web_server.app)
        data = dict(session=self.host.presence.session, revision=4, media="audio_playing")
        with patch.object(web_server, "_live_agent", return_value=self.agent):
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver/api/live/") as c:
                self.assertEqual((await c.post("media", json=data)).status_code, 401)
                c.headers["X-MyBot-Token"] = get_admin_token()
                for invalid in [dict(data, file="private.wav"), dict(data, media="private.wav")]:
                    self.assertEqual((await c.post("media", json=invalid)).status_code, 422)
                self.assertEqual((await c.post("media", json=data)).status_code, 200)
                await c.post("media", json=dict(data, revision=3, media="video_paused"))
                self.assertEqual(self.engine.get_status()["presence"]["focus"], "music")
                for call in self.agent._push_avatar.call_args_list:
                    self.assertNotIn(data["session"], str(call))
                    self.assertNotIn("audio_playing", str(call))
                await self.engine.stop()
                self.assertEqual((await c.post("media", json=data)).status_code, 409)
