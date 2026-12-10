import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import httpx
from fastapi import FastAPI

from core.work_scene import unity_build_status, UnityWebStaticFiles


class BuildDiscoveryTests(unittest.TestCase):
    def test_missing_or_partial_build_uses_basic_scene(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertFalse(unity_build_status(root)["ready"])
            (root / "manifest.json").write_text('{"loader":"Build/missing.js"}')
            self.assertFalse(unity_build_status(root)["ready"])

    def test_complete_build_and_path_escape(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Build").mkdir()
            manifest = {}
            for name in ("loader", "data", "framework", "code"):
                relative = f"Build/{name}.bin"
                (root / relative).write_bytes(b"content")
                manifest[name] = relative
            (root / "manifest.json").write_text(json.dumps(manifest))
            self.assertTrue(unity_build_status(root)["ready"])
            manifest["code"] = "Build/../../outside.wasm"
            (root / "manifest.json").write_text(json.dumps(manifest))
            self.assertFalse(unity_build_status(root)["ready"])


class CompressedAssetTests(unittest.IsolatedAsyncioTestCase):
    async def test_wasm_and_javascript_gzip_headers(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("scene.wasm.gz", "scene.framework.js.gz", "scene.data.gz"):
                (root / name).write_bytes(gzip.compress(b"fixture"))
            app = FastAPI()
            app.mount("/scene", UnityWebStaticFiles(directory=str(root)))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                for filename, mime in (("scene.wasm.gz", "application/wasm"), ("scene.framework.js.gz", "application/javascript"), ("scene.data.gz", "application/octet-stream")):
                    response = await client.get("/scene/" + filename)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["content-encoding"], "gzip")
                    self.assertEqual(response.headers["content-type"], mime)
                    self.assertEqual(response.content, b"fixture")


class ScenePageTests(unittest.IsolatedAsyncioTestCase):
    async def test_authenticated_work_pages_keep_main_avatar_viewer(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"MYBOT_ADMIN_TOKEN": "offline-regression-test-token", "PYGAME_HIDE_SUPPORT_PROMPT": "1"}):
            from core import web_server
        from core.auth import get_admin_token
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web_server.app), base_url="http://testserver") as client:
            for path, script in (("/work-scene", "basic-work-scene.js"), ("/unity-scene", "unity-scene.js")):
                self.assertEqual((await client.get(path)).status_code, 401)
                response = await client.get(path, headers={"X-MyBot-Token": get_admin_token()})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertIn(script, response.text)
        avatar_viewer = Path("static/vrm_viewer.html").read_text(encoding="utf-8")
        self.assertIn("vowel-lipsync.js", avatar_viewer)
        self.assertIn("__MYBOT_VRM_CONFIG__", avatar_viewer)


if __name__ == "__main__":
    unittest.main()
