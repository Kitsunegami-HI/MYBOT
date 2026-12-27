"""Offline tests for actor attribution, scoped tools, and session boundaries."""
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from core.personas import PersonaStore


class PersonaTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = PersonaStore(Path(directory.name) / "test.db")
        self.a = self.store.save("人格 1", "说话带一点笑意", ["calculate"], True)
        self.b = self.store.save("人格 2", "喜欢讲故事", ["poll"], False)

    def test_shared_diary_individual_growth_and_undo(self):
        first = self.store.record(self.a, "adult", 2)
        second = self.store.record(self.a, "adult", 30)
        self.store.record(self.b, "puzzles", 5)
        self.assertEqual(PersonaStore(self.store.path).growth(self.a), {"adult": 100})
        self.assertEqual(self.store.growth(self.b), {"puzzles": 25})
        owner = self.store.context(self.store.resolve(self.a), "我想看看日记")
        other = self.store.context(self.store.resolve(self.b), "人格 1 看了什么")
        self.assertIn("明显倾向于", owner)
        self.assertIn("成人作品", owner)
        self.assertIn("人格 1", other)
        self.assertIn("私人作品", other)
        self.assertNotIn("成人作品", other)
        self.assertNotIn("调情", other)
        self.assertNotIn("人格 1", self.store.context(self.store.resolve(self.b), "聊聊天"))
        with self.assertRaises(ValueError):
            self.store.undo(self.b, first)
        self.store.undo(self.a, second)
        self.assertEqual(self.store.growth(self.a), {"adult": 10})
        self.store.undo(self.a, first)
        self.assertEqual(self.store.growth(self.a), {})

    def test_rename_does_not_move_history_or_escalate(self):
        self.store.record(self.a, "books", 3)
        self.store.save("小一", "喜欢安静", [], True, self.a)
        self.assertEqual(self.store.diary()[0]["name"], "小一")
        self.assertEqual(self.store.growth(self.a), {"books": 15})
        for tools in (["minecraft_command"], ["workspace_write"], ["update_affection"], ["unknown"]):
            with self.assertRaises(ValueError):
                self.store.save("私聊", "性格", tools, False)
        with self.assertRaises(ValueError):
            self.store.resolve(self.a, live=True)
        with self.assertRaises(ValueError):
            self.store.save("小一", "性格", [], False, self.a)
        with self.assertRaises(ValueError):
            self.store.record(self.b, "adult", 1)
        with self.assertRaises(ValueError):
            self.store.record(self.a, "books", -1)
        with self.assertRaises(ValueError):
            self.store.save("原设", "更改原设", [], False)
        self.assertEqual(self.store.resolve(self.b).chat, ())

    async def test_allowlist_checked_at_dispatch_before_side_effects(self):
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN":"offline-test-only"}):
            from core.agent_manager import AgentManager
        allowed = self.store.resolve(self.a).chat
        self.assertEqual([t["function"]["name"] for t in AgentManager._persona_tools(allowed)], ["calculate"])
        def call(name, arguments):
            return SimpleNamespace(function=SimpleNamespace(name=name, arguments=arguments))
        agent = SimpleNamespace(affection=Mock())
        blocked = Mock()
        with patch.dict("core.agent_manager.TOOL_MAP", {"minecraft_command":blocked}):
            out = await AgentManager._execute_tool_calls(agent, [
                call("update_affection", '{"delta":3}'), call("minecraft_command", "{}"),
                call("calculate", '{"expression":"9*7"}')], allowed=allowed)
        self.assertIn("63", out[-1])
        self.assertTrue(all("未授权" in item for item in out[:2]))
        agent.affection.update.assert_not_called()
        blocked.assert_not_called()

    async def test_private_profile_uses_own_session_and_has_no_public_side_effects(self):
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN":"offline-test-only"}):
            from core.agent_manager import AgentManager
        agent = AgentManager.__new__(AgentManager)
        agent.main_ai = SimpleNamespace(chat=AsyncMock(return_value={"content":"你好"}))
        agent.sub_ai = agent.user_memory = agent.content_filter = None
        agent._sub_active_sessions = set()
        agent.reload = Mock()
        agent._get_main_session = Mock(return_value=agent.main_ai)
        agent._get_sub_session = Mock()
        agent.is_user_blocked = Mock(return_value=False)
        agent.should_respond = Mock(return_value=True)
        agent._speak_with_expressions = AsyncMock()
        agent._set_thinking = Mock()
        agent._extract_memory = Mock()
        self.store.record(self.a, "adult", 10)
        p = self.store.resolve(self.a)
        with patch("core.agent_manager.log_messages", []) as log:
            await agent.process_message("你好", user_id="web_console", session_id="web_console",
                                        persona=p, diary_context=self.store.context(p, "你好"))
            self.assertEqual(log, [])
        agent._get_main_session.assert_called_with("web_console_persona_" + self.a)
        self.assertIn("调情", agent.main_ai.chat.await_args.kwargs["extra_context"])
        agent._speak_with_expressions.assert_not_awaited()
        agent._extract_memory.assert_not_called()
        agent._set_thinking.assert_not_called()

    async def test_admin_routes_no_unknown_or_private_live_persona(self):
        import httpx
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN":"offline-test-only"}):
            from core import web_server
            from core.auth import get_admin_token
        transport = httpx.ASGITransport(app=web_server.app)
        agent = SimpleNamespace(start_live=AsyncMock())
        with patch.object(web_server, "persona_store", self.store), patch.object(web_server, "_live_agent", return_value=agent):
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver/api/") as c:
                self.assertEqual((await c.get("personas")).status_code, 401)
                c.headers["X-MyBot-Token"] = get_admin_token()
                for key in (self.a, "absent"):
                    self.assertEqual((await c.post("live/start", json={"persona":key})).status_code, 409)
                agent.start_live.assert_not_awaited()
                self.assertEqual((await c.post("chat", json={"message":"test","persona":"invalid"})).status_code, 409)
                response = await c.post("personas/"+self.a+"/diary", json={"kind":"adult","amount":3})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.store.growth(self.a), {"adult":15})

    async def test_reading_requires_persona_permission_and_commits_only_on_success(self):
        import httpx
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN":"offline-test-only"}):
            from core import web_server
            from core.auth import get_admin_token
        transport = httpx.ASGITransport(app=web_server.app)
        chat = AsyncMock(side_effect=[TimeoutError(), {"content":"读完了。"}])
        agent = SimpleNamespace(main_ai=SimpleNamespace(chat=chat), content_filter=None)
        path = "personas/" + self.a + "/read"
        request = {"kind":"adult", "text":"仅用于共读的测试片段"}
        with patch.object(web_server, "persona_store", self.store), patch.object(web_server, "_live_agent", return_value=agent):
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver/api/") as c:
                c.headers["X-MyBot-Token"] = get_admin_token()
                self.assertEqual((await c.post(path, json=request)).status_code, 403)
                self.store.save("人格 2", "冷静", ["read"], False, self.b)
                self.assertEqual((await c.post("personas/"+self.b+"/read", json=request)).status_code, 403)
                chat.assert_not_awaited()
                self.store.save("人格 1", "热情", ["read"], True, self.a)
                self.assertEqual((await c.post(path, json=request)).status_code, 502)
                self.assertEqual(self.store.diary(), [])
                self.assertEqual((await c.post(path, json=request)).status_code, 200)
                self.assertEqual(self.store.growth(self.a), {"adult":5})
                self.assertNotIn(request["text"], str(self.store.diary()))
                other = (await c.get("personas/"+self.b+"/diary")).json()
                self.assertNotIn("adult", str(other))
                self.assertEqual(other["growth"], {})
                self.assertFalse(chat.await_args.kwargs["remember"])
                self.assertFalse(chat.await_args.kwargs["enable_tools"])
