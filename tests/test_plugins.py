"""插件清单、启停、配置，以及控制台的插件 / 工具 / 技能接口。"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import yaml

from core import plugin_manifest as spec
from core.event import EventType, PrivateMessageEvent
from core.plugin_manager import PluginError, PluginManager
from core.scaffold import create_plugin

FOLDER = "unit_plugins"


def package(**extra):
    return {"api_version": 1, "id": "demo", "name": "演示", "version": "1.0.0", "description": "测试", **extra}


def zipped(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return data.getvalue()


class PluginCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.base = self.root / FOLDER
        self.base.mkdir()
        sys.path.insert(0, str(self.root))
        self.addCleanup(self.forget)
        self.manager = self.new_manager()

    def forget(self):
        sys.path.remove(str(self.root))
        for name in [n for n in sys.modules if n.split(".")[0] == FOLDER]:
            del sys.modules[name]

    def new_manager(self):
        manager = PluginManager(FOLDER)
        manager.base_path = str(self.base)
        return manager


class ManagerTests(PluginCase):
    async def test_template_can_be_configured_enabled_and_stays_disabled_after_restart(self):
        create_plugin("demo", "说明", self.base)
        await self.manager.set_enabled("demo", False)
        self.manager.load_all()
        self.assertEqual(self.manager.get_plugin_info("demo")["status"], "disabled")
        self.assertNotIn(f"{FOLDER}.demo.main", sys.modules)
        await self.manager.update_config("demo", {"greeting": "早上好"})
        self.assertEqual((await self.manager.set_enabled("demo", True))["status"], "running")

        adapter = SimpleNamespace(send_message=AsyncMock())
        await self.manager.process_event(PrivateMessageEvent(
            type=EventType.MESSAGE_PRIVATE, platform="test", adapter=adapter, user_id="1", message="/demo"))
        adapter.send_message.assert_awaited_once_with("private_1", "早上好")

        await self.manager.set_enabled("demo", False)
        again = self.new_manager()
        again.load_all()
        self.assertNotIn("demo", again.plugins)

    async def test_reload_reads_new_code_and_calls_hooks(self):
        file = self.base / "demo.py"
        file.write_text("seen = []\ndef on_unload(plugin): seen.append('bye')\n"
                        "async def on_config_change(plugin): seen.append(plugin.config['a'])\n", encoding="utf-8")
        self.manager.load_all()
        old = self.manager.plugins["demo"].module
        await self.manager.update_config("demo", {"a": 1})
        file.write_text("__plugin__ = {'name': '新名字'}\n", encoding="utf-8")
        self.assertTrue(await self.manager.reload_plugin("demo"))
        self.assertEqual(old.seen, [1, "bye"])
        self.assertEqual(self.manager.get_plugin_info("demo")["display_name"], "新名字")

    async def test_broken_plugins_are_listed_with_a_reason(self):
        (self.base / "syntax.py").write_text("def (", encoding="utf-8")
        (self.base / "missing.py").write_text("import no_such_module_here", encoding="utf-8")
        (self.base / "demo").mkdir()
        (self.base / "demo" / "plugin.json").write_text(json.dumps(package(api_version=99)), encoding="utf-8")
        self.manager.load_all()
        rows = {p["id"]: p for p in self.manager.list_plugins()}
        self.assertEqual({p["status"] for p in rows.values()}, {"error"})
        self.assertIn("no_such_module_here", rows["missing"]["error"])
        self.assertIn("99", rows["demo"]["error"])

    async def test_core_plugin_cannot_be_disabled(self):
        (self.base / "agent_plugin.py").write_text("", encoding="utf-8")
        with self.assertRaises(PluginError):
            await self.manager.set_enabled("agent_plugin", False)
        with self.assertRaises(PluginError):
            await self.manager.reload_plugin("agent_plugin")

    async def test_zip_install_starts_disabled_and_never_overwrites(self):
        data = zipped({"any-name/plugin.json": json.dumps(package()), "any-name/main.py": ""})
        self.assertEqual(self.manager.install(data), "demo")
        self.assertEqual(self.manager.get_plugin_info("demo")["status"], "disabled")
        bad = [data, b"not a zip", zipped({"main.py": ""}),
               zipped({"plugin.json": json.dumps(package(id="other")), "main.py": "", "../evil.py": ""}),
               zipped({"plugin.json": json.dumps(package(id="../other")), "main.py": ""})]
        for item in bad:
            with self.subTest(item=item[:20]), self.assertRaises(PluginError):
                self.manager.install(item)
        self.assertEqual(spec.discover(self.base), ["demo"])


class ConfigTests(unittest.TestCase):
    schema = {"type": "object", "required": ["city"], "properties": {
        "city": {"type": "string", "default": "北京"}, "count": {"type": "integer", "minimum": 1, "maximum": 5},
        "api_key": {"type": "string"}, "mode": {"type": "string", "enum": ["a", "b"]}}}

    def test_values_are_checked_and_secrets_kept(self):
        spec.check_schema(self.schema)
        current = {"city": "北京", "api_key": "real"}
        self.assertEqual(spec.public_config(self.schema, current)["api_key"], spec.SECRET_MASK)
        merged = spec.merge_config(self.schema, current, {"api_key": spec.SECRET_MASK, "count": 3})
        self.assertEqual(merged, {"city": "北京", "api_key": "real", "count": 3})
        for bad in ({"city": ""}, {"count": 9}, {"count": "3"}, {"count": True}, {"mode": "c"}, {"nope": 1}, []):
            with self.subTest(bad=bad), self.assertRaises(PluginError):
                spec.merge_config(self.schema, current, bad)

    def test_bundled_plugins_follow_the_spec(self):
        base = Path(__file__).resolve().parent.parent / "plugins"
        for name in spec.discover(base):
            with self.subTest(name=name):
                self.assertEqual(spec.read_manifest(base, name).error, "")


class ApiTests(PluginCase):
    async def test_panel_api(self):
        import httpx
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN": "offline-test-only"}):
            from core import web_server as w
            from core.auth import get_admin_token
        from core import tools
        self.addCleanup(tools.configure, {})
        config = self.root / "agents.yaml"
        config.write_text("tools: {search_enabled: false}\nother: 1\n", encoding="utf-8")
        with patch.object(w, "bot", SimpleNamespace(plugin_manager=self.manager)), patch.object(w, "CONFIG_PATH", config):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=w.app), base_url="http://testserver") as client:
                self.assertEqual((await client.get("/api/plugins")).status_code, 401)
                client.headers["X-MyBot-Token"] = get_admin_token()

                async def post(path, data):
                    return await client.post("/api/" + path, json=data)
                self.assertEqual((await post("plugins/scaffold", {"name": "../x"})).status_code, 400)
                self.assertEqual((await post("plugins/scaffold", {"name": "demo"})).status_code, 200)
                self.assertEqual((await client.get("/api/plugins")).json()[0]["status"], "disabled")
                self.assertEqual((await post("plugins/demo/config", {"greeting": 1})).status_code, 400)
                self.assertEqual((await post("plugins/demo/enabled", {"enabled": True})).json()["status"], "running")
                self.assertEqual((await post("plugins/none/enabled", {"enabled": True})).status_code, 404)

                rows = {t["name"]: t for t in (await client.get("/api/tools")).json()["tools"]}
                self.assertFalse(rows["web_search"]["enabled"])
                self.assertTrue((await post("tools/web_search/enabled", {"enabled": True})).json()["enabled"])
                self.assertFalse((await post("tools/calculate/enabled", {"enabled": False})).json()["enabled"])
                self.assertNotIn("calculate", {m["function"]["name"] for m in tools.TOOLS_META})
                skills = (await post("skills/fact-check/enabled", {"enabled": False})).json()["skills"]
                self.assertFalse(next(s for s in skills if s["name"] == "fact-check")["enabled"])
                self.assertFalse((await post("skills/enabled", {"enabled": False})).json()["enabled"])
                self.assertTrue((await post("skills/enabled", {"enabled": True})).json()["enabled"])
                await self.manager.set_enabled("demo", False)
        saved = yaml.safe_load(config.read_text(encoding="utf-8"))
        self.assertEqual(saved["other"], 1)
        self.assertFalse(saved["tools"]["calculate"]["enabled"])


class FrontendTests(unittest.TestCase):
    def test_updated_scripts_are_not_served_from_a_stale_cache(self):
        from fastapi.testclient import TestClient
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN": "offline-test-only"}):
            from core import web_server as w
        client = TestClient(w.app)
        for path in ("/static/ui/personas.js", "/static/console/console.js"):
            first = client.get(path)
            self.assertEqual((first.status_code, first.headers["cache-control"]), (200, "no-cache"))
            again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
            self.assertEqual((again.status_code, again.headers["cache-control"]), (304, "no-cache"))

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_scripts_parse(self):
        root = Path(__file__).resolve().parent.parent
        for file in ("static/ui/plugin-panel.js", "static/ui/dashboard.js", "static/console/console.js"):
            result = subprocess.run(["node", "--check", str(root / file)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
