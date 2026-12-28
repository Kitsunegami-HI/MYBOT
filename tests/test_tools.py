import asyncio
import json
import os
import socket
import threading
import time
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
from openai import NotFoundError

from adapters.onebot_adapter import OneBotAdapter
from core import env_tools, skills, tools, web_tools
from core.agent_manager import AgentManager
from core.ai_backend import AIBackend
from core.personas import Persona, PersonaStore, TOOL_LABELS


def names():
    return {m["function"]["name"] for m in tools.TOOLS_META}


def response(data=None, status=200):
    return SimpleNamespace(status_code=status, json=lambda: data)


class ToolCase(unittest.TestCase):
    def setUp(self):
        web_tools._cache.clear()
        web_tools._usage.update(day=None, count=0)
        self.addCleanup(tools.configure, {})
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for key in ("MYBOT_TAVILY_API_KEY", "MYBOT_BOCHA_API_KEY", "MYBOT_JINA_API_KEY"):
            os.environ.pop(key, None)
        tools.configure({})


class SwitchTests(ToolCase):
    def test_every_tool_and_skill_has_its_own_switch(self):
        everything = names()
        for name in everything:
            with self.subTest(name=name):
                tools.configure({"tools": {name: {"enabled": False}}})
                self.assertEqual(names(), everything - {name})
        for name in skills.all_skills():
            tools.configure({"skills": {name: {"enabled": False}}})
            self.assertNotIn(name, skills.enabled_skills())
        tools.configure({"skills": {"enabled": False}})
        self.assertNotIn("use_skill", names())
        tools.configure({"tools": {"search_enabled": False}})
        self.assertNotIn("web_search", names())

    def test_status_report_and_bundled_skills(self):
        self.assertEqual(set(skills.enabled_skills()), {"web-research", "fact-check", "daily-brief", "file-digest"})
        self.assertIn("web_search", tools.use_skill("web-research"))
        os.environ["MYBOT_TAVILY_API_KEY"] = "secret-value"
        report = tools.status_report()
        self.assertIn("Tavily", report)
        self.assertNotIn("secret-value", report)

    def test_yaml_off_and_gate(self):
        tools.configure({"tools": {"chat": {"mode": False}}})
        self.assertEqual(tools.chat_mode(), "off")
        for text in ("帮我搜一下显卡", "看看 https://example.com", "明天天气怎么样", "12*7 是多少", "用google找找"):
            self.assertTrue(tools.wants_tools(text), text)
        for text in ("你好呀", "我今天好累", "喜欢你", "帮我去 mc 坐标查一下", "帮我查mc服务器",
                     "[CQ:image,file=a.jpg,url=https://multimedia.example/x]哈哈"):
            self.assertFalse(tools.wants_tools(text), text)


class SearchTests(ToolCase):
    def test_tavily_and_bocha_formats(self):
        os.environ["MYBOT_TAVILY_API_KEY"] = "t"
        with patch("core.web_tools.requests.post", return_value=response(
                {"results": [{"title": "失败学", "url": "https://a.example", "content": "正文"}]})) as post:
            result = tools.web_search("一")
            tools.web_search("一")
        post.assert_called_once()          # 第二次走缓存
        self.assertIn("https://a.example", result)
        self.assertFalse(tools.is_failure(result))
        os.environ["MYBOT_BOCHA_API_KEY"] = "b"
        with patch("core.web_tools.requests.post", return_value=response(
                {"data": {"webPages": {"value": [{"name": "标题", "url": "https://b.example", "summary": "摘要"}]}}})):
            self.assertIn("来源 博查", tools.web_search("二"))

    def test_missing_key_and_bad_key_are_explained(self):
        tools.configure({"tools": {"web_search": {"provider": "tavily", "fallback": False}}})
        self.assertIn("MYBOT_TAVILY_API_KEY", tools.web_search("一"))
        os.environ["MYBOT_TAVILY_API_KEY"] = "secret-value"
        with patch("core.web_tools.requests.post", return_value=response(status=401)):
            result = tools.web_search("一")
        self.assertIn("API Key 无效", result)
        self.assertNotIn("secret-value", result)

    def test_free_search_skips_broken_links_and_switches_source(self):
        broken = [{"title": "坏", "href": "/go/v1/abc", "body": ""}]
        good = broken + [{"title": "好", "href": "https://d.example", "body": "正文"}]
        client = Mock()
        client.text.side_effect = [broken, good]
        with patch.dict("sys.modules", {"ddgs": SimpleNamespace(DDGS=Mock(return_value=client))}):
            result = tools.web_search("一")
        self.assertIn("https://d.example", result)
        self.assertNotIn("/go/v1", result)

    def test_unreachable_free_search_explains_itself_in_time(self):
        client = Mock()
        client.text.side_effect = lambda *a, **k: time.sleep(1)
        started = time.monotonic()
        with patch.dict("sys.modules", {"ddgs": SimpleNamespace(DDGS=Mock(return_value=client))}):
            with self.assertRaises(web_tools.SearchError) as caught:
                web_tools._ddgs("一", 5, 0.1)
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertIn("超时", str(caught.exception))

    def test_missing_dependency_fallback_and_limit(self):
        with patch.dict("sys.modules", {"ddgs": None, "duckduckgo_search": None}):
            self.assertIn("pip install", tools.web_search("一"))
        os.environ["MYBOT_TAVILY_API_KEY"] = "t"
        with patch("core.web_tools.requests.post", return_value=response(status=432)), \
                patch.dict(web_tools.PROVIDERS, {"ddgs": ("免费", lambda q, n, s: [("题", "https://c.example", "")],
                                                          lambda: True, "")}):
            self.assertIn("https://c.example", tools.web_search("二"))
            tools.configure({"tools": {"web_search": {"daily_limit": 1}}})
            self.assertIn("daily_limit", tools.web_search("三"))


class WebpageTests(ToolCase):
    def test_private_addresses_are_refused(self):
        for url in ("http://127.0.0.1:8000/api/config", "http://localhost/", "http://[::1]/", "http://192.168.1.1/",
                    "http://169.254.169.254/latest", "http://[::ffff:10.0.0.1]/", "file:///etc/passwd",
                    "http://user:pw@example.com/"):
            with self.subTest(url=url):
                self.assertTrue(tools.is_failure(tools.read_webpage(url)))

    def test_guard_checks_the_address_it_connects_to(self):
        # 前置检查放行后，域名再解析到内网也连不上
        with patch("core.web_tools._check_url"):
            self.assertIn("内网", tools.read_webpage("http://127.0.0.1:9/"))

    def test_text_is_extracted(self):
        html = "<html><head><title>标题</title><script>bad()</script></head><body><p>第一段内容</p></body></html>"
        with patch("core.web_tools._download", return_value=("https://a.example/", "text/html", html.encode("gb18030"))):
            result = tools.read_webpage("a.example")
        self.assertIn("第一段内容", result)
        self.assertIn("标题：标题", result)
        self.assertNotIn("bad()", result)

    def test_gb2312_page_keeps_rare_characters(self):
        self.assertIn("喆", web_tools._decode("陶喆".encode("gb18030"), "text/html; charset=gb2312"))

    def test_weather_finds_city_with_suffix_and_prefers_large_place(self):
        def get(url, params, **kwargs):
            if "geocoding" in url:
                rows = {"杭州": [{"name": "小杭州", "latitude": 1, "longitude": 1},
                               {"name": "杭州", "latitude": 30, "longitude": 120, "population": 9000000}]}
                return response({"results": rows.get(params["name"])})
            self.assertEqual(params["latitude"], 30)
            return response({"current": {"weather_code": 0, "temperature_2m": 9, "apparent_temperature": 8,
                                         "relative_humidity_2m": 50, "wind_speed_10m": 3},
                             "daily": {k: [] for k in ("time", "weather_code", "temperature_2m_min",
                                                       "temperature_2m_max", "precipitation_probability_max")}})
        for city in ("杭州市", "浙江省杭州市西湖区"):
            with patch("core.web_tools.requests.get", side_effect=get):
                self.assertIn("杭州 当前天气：晴", web_tools.open_meteo(city))

    def test_next_address_is_tried_when_the_first_is_down(self):
        server = socket.create_server(("127.0.0.1", 0))
        port = server.getsockname()[1]

        def serve():
            client, _ = server.accept()
            client.recv(4096)
            client.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 5\r\n\r\nhello")
            client.close()

        threading.Thread(target=serve, daemon=True).start()
        with patch("core.web_tools._public_addresses", return_value=["127.0.0.2", "127.0.0.1"]):
            result = tools.read_webpage(f"http://site.example:{port}/")
        server.close()
        self.assertIn("hello", result)

    def test_guarded_connection_can_fetch(self):
        server = socket.create_server(("127.0.0.1", 0))
        port = server.getsockname()[1]

        def serve():
            client, _ = server.accept()
            client.recv(4096)
            client.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 5\r\n\r\nhello")
            client.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        with patch("core.web_tools._is_private", return_value=False):
            result = tools.read_webpage(f"http://127.0.0.1:{port}/")
        thread.join(5)
        server.close()
        self.assertIn("hello", result)


class FileTests(ToolCase):
    def test_files_stay_inside_shared_folder(self):
        with TemporaryDirectory() as folder:
            tools.configure({"tools": {"shared_dir": folder}})
            self.assertIn("已记到", tools.save_note("买猫粮"))
            self.assertIn("notes/", tools.list_files())
            note = next((env_tools.shared_root() / "notes").iterdir()).name
            self.assertIn("买猫粮", tools.read_file(f"notes/{note}"))
            for path in ("../x.txt", "/etc/passwd", "notes/../../x.txt"):
                self.assertTrue(tools.is_failure(tools.read_file(path)))
        self.assertIn("CPU", tools.system_status())
        with patch.dict("sys.modules", {"psutil": None}):
            self.assertIn("pip install", tools.system_status())


def message(content="", calls=None):
    return SimpleNamespace(usage=SimpleNamespace(total_tokens=5), choices=[SimpleNamespace(
        message=SimpleNamespace(content=content, tool_calls=calls))])


def tool_call(name, /, **args):
    return SimpleNamespace(id="c1", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


class ChatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tools.configure({})
        self.addCleanup(tools.configure, {})

    def backend(self, *replies):
        backend = AIBackend(model="offline")
        self.create = AsyncMock(side_effect=replies)
        backend.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=self.create)))
        return backend

    def agent(self, backend):
        agent = AgentManager.__new__(AgentManager)
        agent.permissions_config = {"admin_users": [1]}
        agent.behavior_config, agent.content_filter, agent.user_memory = {}, None, None
        agent.main_ai = agent.sub_ai = backend
        agent._sub_active_sessions, agent.avatar_config = set(), None
        agent.reload, agent._set_thinking = Mock(), Mock()
        agent._get_main_session = agent._get_sub_session = Mock(return_value=backend)
        agent._speak_with_expressions = AsyncMock()
        return agent

    async def test_small_talk_is_one_call_without_tools(self):
        agent = self.agent(self.backend(message("喵")))
        self.assertEqual(await agent.process_message("你好呀", user_id="5"), "喵")
        self.assertEqual(self.create.await_count, 1)
        self.assertNotIn("tools", self.create.await_args.kwargs)

    async def test_search_request_runs_tool_and_keeps_history_clean(self):
        backend = self.backend(message(calls=[tool_call("web_search", query="显卡")]), message("查到了"))
        agent = self.agent(backend)
        with patch.dict(tools.TOOL_MAP, {"web_search": lambda query: "搜索结果：" + query}):
            self.assertEqual(await agent.process_message("帮我搜一下显卡", user_id="5"), "查到了")
        sent = self.create.await_args.kwargs["messages"]
        self.assertIn("搜索结果：显卡", [m for m in sent if m["role"] == "tool"][0]["content"])
        self.assertEqual([m["role"] for m in backend.conversation_history], ["user", "assistant"])

    async def test_model_can_ask_for_tools_when_the_gate_misses(self):
        backend = self.backend(message(tools.NEED_TOOL_MARK), message("答案"))
        self.assertEqual(await self.agent(backend).process_message("现任联合国秘书长是谁", user_id="5"), "答案")
        self.assertIn("tools", self.create.await_args.kwargs)
        self.assertEqual(len(backend.conversation_history), 2)

    async def test_admin_tools_and_disabled_tools_are_refused(self):
        agent = self.agent(self.backend())
        self.assertIn("只有管理员", (await agent._execute_tool_calls([tool_call("system_status")], user_id="5"))[0])
        self.assertIn("CPU", (await agent._execute_tool_calls([tool_call("system_status")], user_id="1"))[0])
        tools.configure({"tools": {"calculate": False}})
        output = (await agent._execute_tool_calls([tool_call("calculate", expression="1+1")], user_id="1"))[0]
        self.assertIn("已在配置里关闭", output)

    async def test_empty_arguments_mean_no_arguments(self):
        agent = self.agent(self.backend())
        call = tool_call("get_current_time")
        for arguments in ("", None):
            call.function.arguments = arguments
            self.assertIn("当前时间", (await agent._execute_tool_calls([call], user_id="5"))[0])

    async def test_butler_reads_skill_and_page_before_reporting(self):
        backend = self.backend(message("【调用工具】"), message(calls=[tool_call("use_skill", name="web-research")]),
                               message(calls=[tool_call("read_webpage", url="https://a.example")]),
                               message("报告"), message("转述"))
        with patch.dict(tools.TOOL_MAP, {"read_webpage": lambda url: "网页正文\n很长"}):
            reply = await self.agent(backend).process_message("交给你了", user_id="5")
        self.assertEqual(reply, "转述")
        self.assertIn("报告", self.create.await_args.kwargs["messages"][-1]["content"])

    async def test_active_butler_does_not_dump_raw_page(self):
        backend = self.backend(message(calls=[tool_call("read_webpage", url="https://a.example")]), message("总结"))
        agent = self.agent(backend)
        agent._sub_active_sessions.add("s")
        with patch.dict(tools.TOOL_MAP, {"read_webpage": lambda url: "网页正文\n很长"}):
            self.assertEqual(await agent.process_message("读一下", user_id="5", session_id="s"), "总结")

    async def test_persona_permissions_still_apply(self):
        persona = Persona("custom", "测试", "冷静", ("calculate",), ())
        blocked = Mock()
        for mode, replies, offer in (
                ("auto", (message(calls=[tool_call("web_search", query="x")]), message("办不了")), 0),
                ("off", (message("【调用工具】"), message(calls=[tool_call("web_search", query="x")]),
                         message("办不了"), message("好")), 1)):
            tools.configure({"tools": {"chat": {"mode": mode}}})
            with self.subTest(mode=mode), patch.dict(tools.TOOL_MAP, {"web_search": blocked}):
                agent = self.agent(self.backend(*replies))
                await agent.process_message("帮我搜一下显卡", user_id="5", persona=persona)
                offered = self.create.await_args_list[offer].kwargs["tools"]
                self.assertEqual([m["function"]["name"] for m in offered], ["calculate"])
        blocked.assert_not_called()

    async def test_saved_persona_uses_ticked_tools_in_private_web_chat(self):
        with TemporaryDirectory() as folder:
            path = os.path.join(folder, "personas.db")
            key = PersonaStore(path).save("绯音", "亲近、直白，偶尔嘴硬", ["get_weather", "web_search"], True)
            persona = PersonaStore(path).resolve(key)       # 重新打开，相当于重启
        web = dict(user_id="web_console", session_id="web_console", persona=persona)
        with patch.dict(tools.TOOL_MAP, {"get_weather": lambda city: city + "晴"}):
            # 看得出要用工具：第一次请求就带上
            agent = self.agent(self.backend(message(calls=[tool_call("get_weather", city="苏州")]), message("苏州是晴天")))
            self.assertEqual(await agent.process_message("苏州天气怎么样", **web), "苏州是晴天")
            sent = self.create.await_args.kwargs
            self.assertEqual({m["function"]["name"] for m in sent["tools"]}, {"get_weather", "web_search"})
            self.assertIn("苏州晴", str([m for m in sent["messages"] if m["role"] == "tool"]))
            self.assertIn("绯音", sent["messages"][0]["content"])

            # 看不出来：模型知道自己有什么，可以要求调用
            agent = self.agent(self.backend(message(tools.NEED_TOOL_MARK), message("试过了")))
            self.assertEqual(await agent.process_message("我真装了，你尝试调用一下", **web), "试过了")
            first, second = (c.kwargs for c in self.create.await_args_list)
            self.assertIn("天气、联网搜索", first["messages"][0]["content"])
            self.assertIn("tools", second)

    async def test_persona_is_told_when_a_ticked_tool_is_closed(self):
        tools.configure({"tools": {"web_search": False}})
        persona = Persona("custom", "测试", "冷静", ("web_search",), ())
        await self.agent(self.backend(message("关了"))).process_message("在吗", user_id="5", persona=persona)
        self.assertIn("联网搜索已在工具设置里关闭", self.create.await_args.kwargs["messages"][0]["content"])

    def test_every_chat_tool_can_be_ticked(self):
        self.assertLessEqual(tools.CHAT_TOOLS, TOOL_LABELS.keys())

    async def test_model_without_tool_support_falls_back(self):
        request = httpx.Request("POST", "https://llm.example")
        error = NotFoundError("no tools", response=httpx.Response(404, request=request), body=None)
        self.assertEqual(await self.agent(self.backend(error, message("喵"))).process_message("帮我搜一下", user_id="5"), "喵")

    async def test_rounds_are_limited(self):
        backend = self.backend(message(calls=[tool_call("x")]), message("停"))
        result = await backend.chat_with_tools("问", [{}], AsyncMock(return_value="ok"), max_rounds=1)
        self.assertEqual(result["content"], "停")
        self.assertEqual(self.create.await_args.kwargs["tool_choice"], "none")

    async def test_slow_user_does_not_block_others(self):
        adapter, order, release = OneBotAdapter(), [], asyncio.Event()

        async def handler(event):
            if event.message == "慢":
                await release.wait()
            order.append(event.message)

        adapter.register_event_handler(handler)
        for user, text in (("1", "慢"), ("1", "慢之后"), ("2", "快")):
            adapter._dispatch(SimpleNamespace(user_id=user, message=text, is_cancelled=lambda: False))
        await asyncio.sleep(0.02)
        self.assertEqual(order, ["快"])
        release.set()
        await asyncio.sleep(0.02)
        self.assertEqual(order, ["快", "慢", "慢之后"])


if __name__ == "__main__":
    unittest.main()
