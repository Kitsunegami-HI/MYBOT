"""End-to-end local experiments, per-actor recall and optional speech without external calls."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from core.ai_backend import AIBackend
from core.autonomy import AutonomyRunner, AutonomyStore, load_settings
from core.local_studio import LocalStudio, experiment
from core.persona_mind import Mind, spontaneous_line, split_reply
from core.personas import Persona, PersonaStore, SPEECH, LINES
from plugins.jm_reader import install_persona


class StudioTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = PersonaStore(self.root / "actors.db")
        self.key = install_persona(self.store)
        self.owner = self.store.resolve(self.key)
        self.second = self.store.save("小北", "冷静", [], False)
        self.now = 1700000000
        self.one = AutonomyStore(str(self.root), lambda: self.now, self.key)
        self.two = AutonomyStore(str(self.root), lambda: self.now, self.second)

    def test_personality_and_permission(self):
        self.assertEqual(install_persona(self.store), self.key)
        self.assertTrue(self.owner.private)
        self.assertEqual(self.owner.chat, ())
        self.assertNotIn("jm", self.owner.context(live=True))
        self.assertEqual(self.owner.tone, "close")
        self.assertEqual(self.store.resolve(self.second).tone, "analyst")
        for event in LINES:
            for tone in SPEECH:
                speaker = Persona("test", "路人", "自然", (), (), speech=tone)
                self.assertTrue(speaker.say(event, topic="猫", name="燕"))
        with self.assertRaises(ValueError):
            self.store.resolve(self.key, live=True)
        with self.assertRaises(ValueError):
            self.store.save("测试", "自然", ["jm"], False)
        with self.assertRaises(ValueError):
            self.store.save("测试", "自然", [], False, speech="other")

    def test_virtual_notebook_cannot_modify_host(self):
        studio = LocalStudio(self.one)
        for name in ("../secrets", r"C:\test", "/home", ".env", ""):
            with self.assertRaises(ValueError):
                studio.apply(dict(action="write", title=name, content="test"))
        studio.apply(dict(action="write", title="故事", content="第一天。"))
        self.now += 86400
        next_day = LocalStudio(AutonomyStore(str(self.root), lambda: self.now, self.key))
        next_day.apply(dict(action="append", title="故事", content="第二天。"))
        self.assertEqual(studio.read("故事")["body"], "第一天。\n第二天。")
        with self.assertRaises(ValueError):
            studio.apply(dict(action="write", title="故事", content="覆盖"))
        with self.assertRaises(ValueError):
            studio.apply(dict(action="append", title="故事", content="长"*3001))
        self.assertEqual(LocalStudio(self.two).listing(), [])
        self.assertFalse((self.root / "故事").exists())

    def test_calculator_limits(self):
        self.assertEqual(experiment("sin(x*pi/8)")[4], 1.0)
        for expr in ("x.__class__", "open('test')", "1e99", "abs(x,1)", "x**4", "x=0", "[x]*3", "(lambda:1)()"):
            with self.subTest(expr=expr), self.assertRaises((ValueError, SyntaxError)):
                experiment(expr)
        with self.assertRaises(ZeroDivisionError):
            experiment("1/x")
        self.assertFalse(load_settings({"autonomy":{"enabled":True,"actor":"../"}})["enabled"])

    async def test_existing_heartbeat_create_review_and_ledger(self):
        settings = load_settings({"autonomy":dict(actor=self.key, enabled=True, workspace=True, path=str(self.root))})
        runner = AutonomyRunner(SimpleNamespace(), settings, clock=lambda:self.now, search=Mock())
        runner.store = self.one
        runner._ask = AsyncMock(side_effect=[
            {"action":"experiment", "title":"波形", "content":"sin(x*pi/8)", "new_goal":{"title":"学音乐"}},
            {"diary":"波峰在 4 附近。"},
            {"action":"search", "query":"irrelevant"},
        ])
        with patch("core.autonomy.PersonaStore", return_value=self.store):
            self.assertTrue(await runner.wake())
            self.assertFalse(await runner.wake())
        self.assertEqual(runner._ask.await_count, 3)
        self.assertIn("4 → 1.0", runner._ask.await_args_list[1].args[1])
        self.assertIn("波形", runner._ask.await_args_list[2].args[1])
        self.assertIn("绯音", runner._ask.await_args_list[0].args[0])
        runner.search.assert_not_called()
        self.assertEqual(len(self.one.active_goals()), 1)
        self.assertIn("波峰", self.one.recent_diary()[0]["text"])
        self.assertEqual(self.two.recent_diary(), [])
        self.one.add_usage(1, 100)
        self.assertEqual(self.two.usage(), {"wakes":1,"tokens":100})
        self.now += 86400
        self.assertEqual(self.one.usage(), {"wakes":0,"tokens":0})

    def test_recall_correct_and_forget(self):
        m = Mind(self.store, self.owner)
        msg = "我想下次一起聊星星。"
        data = {"kind":"open", "ref":0, "topic":"星星", "quote":msg}
        self.assertFalse(m.commit("没有说过。", data))
        self.assertTrue(m.commit(msg, data))
        self.assertEqual(Mind(self.store,self.store.resolve(self.second)).thoughts(), [])
        item = m.thoughts()[0]["id"]
        text = "下次我更想看月亮。"
        self.assertFalse(m.commit(text, dict(data, ref=item, quote=text)))
        self.assertIn(msg, m.context("星星"))
        self.assertTrue(m.commit(text, dict(data, ref=item, quote=text)))
        self.assertEqual(m.thoughts()[0]["previous"], msg)
        self.assertIsNone(m.occasion())
        self.assertIn(text, str(m.occasion(int(time.time()) + 200)))
        self.assertIsNone(m.occasion(int(time.time()) + 600))
        m.context("月亮")
        self.assertTrue(m.commit("好。", {"kind":"close", "ref":m.thoughts()[0]["id"]}))
        self.assertEqual(m.thoughts(), [])

    async def test_model_keeps_own_voice_and_never_saves_metadata_as_chat(self):
        backend = AIBackend(system_prompt="大小姐喵")
        def response(content):
            msg = SimpleNamespace(content=content, tool_calls=None)
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)],usage=None)
        ask = AsyncMock(side_effect=[response('我还是喜欢安静。<摘记>{"kind":"view","topic":"安静","quote":"我还是喜欢安静。","ref":0}'),
                                     response("WAIT")])
        backend.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=ask)))
        result = await backend.chat("聊聊", extra_context=self.owner.context(), persona_mode=True)
        self.assertNotIn("大小姐喵", ask.await_args.kwargs["messages"][0]["content"])
        self.assertEqual(result["note"]["kind"], "view")
        self.assertNotIn("摘记", str(backend.conversation_history))
        self.assertEqual(split_reply("你好<摘记>oops"), ("你好",None))
        agent = SimpleNamespace(_get_main_session=Mock(return_value=backend), content_filter=None)
        self.assertEqual(await spontaneous_line(agent, self.owner, {"事件":"测试"}), "")
        self.assertEqual(len(backend.conversation_history),2)

    async def test_console_heartbeat_result_becomes_one_optional_followup(self):
        import httpx
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN":"offline-test-only"}):
            from core import web_server as w
            from core.auth import get_admin_token
        config = self.root / "test.yaml"
        config.write_text(json.dumps({"autonomy":{"path":str(self.root)}}))
        backend = SimpleNamespace(chat=AsyncMock(return_value={"content":"我写了首小诗，你有空再看。"}),
                                  max_history=20, conversation_history=[])
        agent = SimpleNamespace(main_ai=object(), reload=Mock(), last_chat_at=0,
                                live_engine=SimpleNamespace(is_live=False), content_filter=None,
                                _get_main_session=Mock(return_value=backend))
        LocalStudio(self.one).apply(dict(action="write",title="夏夜",content="风吹湖面"))
        with patch.object(w,"CONFIG_PATH",config), patch.object(w,"persona_store",self.store), patch.object(
                w,"_live_agent",return_value=agent):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=w.app),
                    base_url="http://testserver/api/personas/",headers={"X-MyBot-Token":get_admin_token()}) as c:
                self.assertEqual((await c.post(self.key+"/studio",json={"enabled":True,"previous":"default"})).status_code,200)
                self.assertEqual((await c.get(self.key+"/studio")).json()["actor"],self.key)
                self.assertEqual((await c.get(self.second+"/studio")).json()["works"],[])
                self.assertEqual((await c.post(self.second+"/initiative")).json()["reply"],"")
                agent.live_engine.is_live=True
                self.assertEqual((await c.post(self.key+"/initiative")).json()["reply"],"")
                agent.live_engine.is_live=False
                line = (await c.post(self.key+"/initiative")).json()["reply"]
                self.assertIn("小诗",line)
                self.assertEqual((await c.post(self.key+"/initiative")).json()["reply"],"")
                backend.chat.assert_awaited_once()
                self.assertIn("风吹湖面",backend.chat.await_args.args[0])
                self.assertEqual(backend.conversation_history,[{"role":"assistant","content":line}])
                self.assertEqual((await c.post(self.key+"/studio",json={"enabled":False,"previous":self.key})).status_code,200)
                self.assertFalse((await c.get(self.key+"/studio")).json()["enabled"])

    async def test_console_authorization_and_local_trial(self):
        import httpx
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN":"offline-test-only"}):
            from core import web_server as w
            from core.auth import get_admin_token
        config = self.root / "test.yaml"
        config.write_text(json.dumps({"autonomy":{"path":str(self.root)}}))
        with patch.object(w, "CONFIG_PATH", config), patch.object(w, "persona_store", self.store), \
             patch.object(w,"_live_agent",return_value=None):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=w.app),
                    base_url="http://testserver/api/personas/") as client:
                self.assertEqual((await client.get(self.key+"/studio")).status_code,401)
                client.headers["X-MyBot-Token"]=get_admin_token()
                status = (await client.get(self.key+"/studio")).json()
                self.assertFalse(status["enabled"])
                r = await client.post(self.key+"/experiment",json={"formula":"x*x"})
                self.assertEqual(r.json()["samples"][-1],225)
                r = await client.post(self.key+"/studio",json={"enabled":True,"previous":"default"})
                self.assertEqual(r.status_code,409)
                self.assertEqual((await client.get(self.key+"/studio")).json()["works"],[])
