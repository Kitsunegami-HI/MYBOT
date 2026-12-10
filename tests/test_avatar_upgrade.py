"""虚拟形象升级：动作标签、五元音口型配置、思考动作、TTS 音频托管。python -m unittest discover -s tests -v"""
import asyncio
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import yaml

with patch.dict(os.environ, {
    "MYBOT_ADMIN_TOKEN": "offline-regression-test-token",
    "PYGAME_HIDE_SUPPORT_PROMPT": "1",
}):
    from core.agent_manager import AgentManager
    import core.web_server as web

from core import expression as exprmod
from core import avatar_settings
from core.auth import _is_public

REPO = Path(__file__).resolve().parent.parent


class ActionTagTests(unittest.TestCase):
    def setUp(self):
        exprmod.set_action_tags(None)

    def tearDown(self):
        exprmod.set_action_tags(None)

    def test_strip_removes_registered_tags_only(self):
        text = "[wave]你好[OK]，第[1]条{{expr:happy}}[NOD]"
        self.assertEqual(exprmod.strip_tags(text), "你好[OK]，第[1]条")

    def test_chinese_and_custom_tags(self):
        exprmod.set_action_tags({"Bow": "bow_anim", "鞠躬": "bow_anim", "bad tag": "x", "empty": ""})
        self.assertEqual(exprmod.action_for_tag("[bow]"), "bow_anim")
        self.assertEqual(exprmod.find_actions("[鞠躬]好的[bow]"), ["bow_anim", "bow_anim"])
        self.assertIsNone(exprmod.action_for_tag("wave"))   # 表替换后不再识别旧标签
        self.assertEqual(exprmod.strip_tags("[wave]hi[鞠躬]"), "[wave]hi")

    def test_invalid_table_restores_default(self):
        exprmod.set_action_tags("not a dict")
        self.assertEqual(exprmod.action_for_tag("wave"), "wave")

    def test_split_attaches_actions_to_segment_start(self):
        segs, has_expr = exprmod.split_by_expression("[wave]你好！{{expr:happy}}今天很开心[nod]")
        self.assertTrue(has_expr)
        self.assertEqual([(s.text, s.expression, s.actions) for s in segs], [
            ("你好！", None, ["wave"]),
            ("今天很开心", "happy", []),
            ("", None, ["nod"]),               # 句末标签：前一段念完再点头
        ])

    def test_split_without_expression_tags(self):
        segs, has_expr = exprmod.split_by_expression("好的[nod]，马上来")
        self.assertFalse(has_expr)
        self.assertEqual([(s.text, s.actions) for s in segs], [("好的", []), ("，马上来", ["nod"])])

    def test_split_keeps_old_expression_behaviour(self):
        segs, has_expr = exprmod.split_by_expression("你好{{expr:happy}}")
        self.assertTrue(has_expr)
        self.assertEqual([(s.text, s.expression) for s in segs], [("你好", "happy")])
        segs, _ = exprmod.split_by_expression("没有标签[1]")
        self.assertEqual([(s.text, s.expression, s.actions) for s in segs], [("没有标签[1]", None, [])])

    def test_stream_filter_hides_split_tags(self):
        f = exprmod.StreamTagFilter()
        chunks = ["你[wa", "ve]好[1", "] [x", "]{{ex", "pr:happy}}ok[no", "d]！"]
        out = "".join(f.feed(c) for c in chunks) + f.flush()
        self.assertEqual(out, "你好[1] [x]ok！")

    def test_stream_filter_releases_long_brackets(self):
        f = exprmod.StreamTagFilter()
        out = f.feed("[这不是标签而是一段很长很长很长很长很长很长的方括号文字还没有结束")
        self.assertTrue(out.startswith("[这不是"))
        self.assertEqual(out + f.flush(), "[这不是标签而是一段很长很长很长很长很长很长的方括号文字还没有结束")

    def test_has_open_tag(self):
        self.assertTrue(exprmod.has_open_tag("你好！[wa"))
        self.assertTrue(exprmod.has_open_tag("你好！{{expr:ha"))
        self.assertFalse(exprmod.has_open_tag("你好！[wave]"))
        self.assertFalse(exprmod.has_open_tag("你好！"))

    def test_prompt_hint_lists_ascii_tags(self):
        hint = exprmod.action_prompt_hint()
        self.assertIn("[wave]", hint)
        self.assertNotIn("[挥手]", hint)


class AvatarSettingsTests(unittest.TestCase):
    def setUp(self):
        avatar_settings._warned.clear()

    def test_repo_config_file_is_valid(self):
        with self.assertNoLogs("core.avatar_settings", level=logging.WARNING):
            st = avatar_settings.load_avatar_settings({}, avatar_path=str(REPO / "config" / "avatar_config.yaml"))
        self.assertEqual(st["lipsync"]["web_mode"], "browser")
        self.assertEqual(st["vrm"]["action_tags"]["挥手"], "wave")
        self.assertEqual(st["vrm"]["thinking_animation"], "think")
        self.assertEqual(st["vrm"]["saccade_interval"], [0.6, 2.4])
        self.assertEqual(st["vrm"]["lipsync_fft_size"], 2048)

    def test_every_new_key_is_documented_in_yaml(self):
        text = (REPO / "config" / "avatar_config.yaml").read_text(encoding="utf-8")
        for key in ("web_mode", "browser_lead", "action_tags", "action_prompt_hint", "thinking_animation",
                    "auto_blink", "double_blink_chance", "saccade", "saccade_interval", "saccade_range",
                    "look_at_speed", "mouse_idle_return", "browser_audio_volume", "lipsync_fft_size"):
            self.assertIn(key + ":", text)

    def test_bad_values_warn_and_fall_back(self):
        bad = {
            "lipsync": {"web_mode": "wasm", "browser_lead": 9},
            "vrm": {"action_tags": ["wave"], "double_blink_chance": "often", "saccade_interval": [3, 1],
                    "lipsync_fft_size": 3000, "browser_audio_volume": -1, "look_at_speed": "fast"},
        }
        with self.assertLogs("core.avatar_settings", level=logging.WARNING) as logs:
            st = avatar_settings.load_avatar_settings(bad, avatar_path="")
        self.assertEqual(st["lipsync"]["web_mode"], "browser")
        self.assertEqual(st["lipsync"]["browser_lead"], 2)
        self.assertEqual(st["vrm"]["action_tags"], avatar_settings.DEFAULTS["vrm"]["action_tags"])
        self.assertEqual(st["vrm"]["double_blink_chance"], 0.12)
        self.assertEqual(st["vrm"]["saccade_interval"], [1.0, 3.0])
        self.assertEqual(st["vrm"]["lipsync_fft_size"], 4096)     # 取最近的 2 的幂
        self.assertEqual(st["vrm"]["browser_audio_volume"], 0.0)
        self.assertEqual(st["vrm"]["look_at_speed"], 8.0)
        self.assertGreaterEqual(len(logs.output), 6)

    def test_action_tags_merge_and_delete(self):
        st = avatar_settings.load_avatar_settings(
            {"vrm": {"action_tags": {"Bow": "bow", "挥手": None, "bad tag": "x"}}}, avatar_path="")
        tags = st["vrm"]["action_tags"]
        self.assertEqual(tags["bow"], "bow")
        self.assertNotIn("挥手", tags)
        self.assertNotIn("bad tag", tags)
        self.assertEqual(tags["wave"], "wave")

    def test_page_config_exposes_new_options(self):
        with patch.object(web, "_avatar_settings",
                          return_value=avatar_settings.load_avatar_settings({}, avatar_path="")):
            cfg = web._vrm_page_config(for_obs=True)
        self.assertEqual(cfg["lipsync"]["mode"], "browser")
        self.assertIn("wave", cfg["actionTags"])
        self.assertEqual(cfg["thinkingAnimation"], "think")
        for key in ("autoBlink", "doubleBlinkChance", "saccade", "saccadeInterval", "lookAtSpeed", "mouseIdleReturn"):
            self.assertIn(key, cfg)

    def test_animation_table_has_procedural_think(self):
        table = web._animation_table(avatar_settings.load_avatar_settings({}, avatar_path="")["vrm"])
        self.assertEqual(table["think"]["procedural"], "think")
        self.assertTrue(table["think"]["loop"])


class TtsAudioStoreTests(unittest.TestCase):
    def setUp(self):
        web.tts_audio_store.clear()

    def test_register_and_fetch(self):
        url = web.register_tts_audio(b"ID3abc", "audio/mpeg")
        self.assertTrue(url.startswith("/api/avatar/tts_audio/"))
        self.assertTrue(_is_public("http", "GET", url))
        self.assertFalse(_is_public("http", "POST", url))
        resp = asyncio.run(web.get_tts_audio(url.rsplit("/", 1)[1]))
        self.assertEqual(resp.body, b"ID3abc")
        self.assertEqual(resp.media_type, "audio/mpeg")

    def test_unknown_and_bounded(self):
        resp = asyncio.run(web.get_tts_audio("nope"))
        self.assertEqual(resp.status_code, 404)
        for i in range(web.TTS_AUDIO_MAX + 5):
            web.register_tts_audio(bytes([i]))
        self.assertEqual(len(web.tts_audio_store), web.TTS_AUDIO_MAX)


class AgentActionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory()
        self.original_cwd = Path.cwd()
        os.chdir(self.directory.name)
        self.agent = AgentManager()
        self.pushed = []
        self.agent._push_avatar = lambda data: self.pushed.append(data)

    async def asyncTearDown(self):
        tasks = [self.agent.tts_worker_task, self.agent._anim_task_blink, self.agent.mc_task]
        for task in tasks:
            if task is not None:
                task.cancel()
        await asyncio.gather(*(t for t in tasks if t is not None), return_exceptions=True)
        self.agent.close()
        os.chdir(self.original_cwd)
        self.directory.cleanup()
        exprmod.set_action_tags(None)

    async def test_without_tts_first_action_plays_immediately(self):
        self.agent.tts = None
        await self.agent._speak_with_expressions("[wave]你好！[nod]")
        anims = [d["name"] for d in self.pushed if d["type"] == "animation"]
        self.assertEqual(anims, ["wave"])

    async def test_with_tts_actions_are_queued_with_segments(self):
        self.agent.tts = SimpleNamespace(enabled=True)
        self.agent._start_tts_worker = Mock()
        await self.agent._speak_with_expressions("[wave]你好！今天[nod]")
        items = []
        while not self.agent.tts_queue.empty():
            items.append(self.agent.tts_queue.get_nowait())
        self.assertEqual([(i[0], i[3]) for i in items], [("你好！今天", ["wave"]), ("", ["nod"])])
        for text, *_ in items:
            self.assertNotIn("[", text)

    async def test_tts_worker_plays_action_when_segment_starts(self):
        self.agent.tts = SimpleNamespace(enabled=True)
        self.agent._play_tts_with_energy = AsyncMock(return_value=True)
        await self.agent.enqueue_tts("你好", None, 1.0, ["wave"])
        await asyncio.wait_for(self.agent.tts_queue.join(), 2)
        self.assertIn({"type": "animation", "name": "wave"}, self.pushed)
        self.agent._play_tts_with_energy.assert_awaited_once_with("你好")

    async def test_reply_text_has_no_action_tags_and_thinking_toggles(self):
        backend = SimpleNamespace(chat=AsyncMock(return_value={"content": "[wave]你好[1]", "tokens": 0}))
        self.agent.main_ai = backend
        self.agent.reload = Mock()
        self.agent._get_main_session = Mock(return_value=backend)
        self.agent._get_sub_session = Mock(return_value=backend)
        reply = await self.agent.process_message("hi", user_id="1")
        self.assertEqual(reply, "你好[1]")
        thinking = [d["value"] for d in self.pushed if d["type"] == "thinking"]
        self.assertEqual(thinking, [True, False])

    async def test_stream_reply_hides_tags(self):
        backend = SimpleNamespace(chat=AsyncMock(return_value={"content": "", "tokens": 0}))

        async def chat_stream(message):
            for c in ["[wa", "ve]你", "好！[n", "od]"]:
                yield c

        backend.chat_stream = chat_stream
        self.agent.main_ai = backend
        self.agent.reload = Mock()
        self.agent._get_main_session = Mock(return_value=backend)
        reply = "".join([c async for c in self.agent.process_message_stream("hi", user_id="1")])
        self.assertEqual(reply, "你好！")
        self.assertEqual([d["value"] for d in self.pushed if d["type"] == "thinking"], [True, False])

    async def test_offer_browser_audio(self):
        path = Path("a.mp3")
        path.write_bytes(b"ID3")
        self.agent.lipsync_browser_lead = 0.3
        with patch.object(web.vmc_manager, "active_connections", [object()]):
            lead = await self.agent._offer_browser_audio(str(path), 0.06)
        self.assertAlmostEqual(lead, 0.3)
        msg = [d for d in self.pushed if d["type"] == "tts_audio"][0]
        self.assertTrue(msg["url"].startswith("/api/avatar/tts_audio/"))
        self.assertGreater(msg["start_at"], 0)
        self.pushed.clear()
        with patch.object(web.vmc_manager, "active_connections", []):
            self.assertEqual(await self.agent._offer_browser_audio(str(path), 0.06), 0.0)
        self.assertEqual(self.pushed, [])


@unittest.skipUnless(shutil.which("node"), "需要 Node.js 运行前端口型算法测试")
class BrowserVowelTests(unittest.TestCase):
    """用合成的共振峰频谱检验 static/ui/vowel-lipsync.js 的元音判定"""

    def run_node(self, code):
        script = "const L = require(%s);\n%s" % (json.dumps(str(REPO / "static" / "ui" / "vowel-lipsync.js")), code)
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_synthetic_vowels_are_recognised(self):
        result = self.run_node("""
const sr = 48000, n = 2048, res = {};
for (const [v, [f1, f2]] of Object.entries(L.VOWEL_FORMANTS)) {
  const db = new Float32Array(n / 2);
  for (let i = 0; i < db.length; i++) {
    const f = i * sr / n;
    const p = Math.exp(-(((f - f1) / 90) ** 2)) + 0.6 * Math.exp(-(((f - f2) / 120) ** 2)) + 1e-4;
    db[i] = 10 * Math.log10(p);
  }
  const w = L.estimateVowels(db, sr, n, {}).weights;
  res[v] = Object.keys(w).reduce((a, b) => (w[a] >= w[b] ? a : b));
}
console.log(JSON.stringify(res));
""")
        self.assertEqual(result, {k: k for k in ("aa", "ih", "ou", "ee", "oh")})

    def test_level_to_open(self):
        result = self.run_node("""
console.log(JSON.stringify([L.openFromLevel(-60, {}), L.openFromLevel(-15, {}), L.openFromLevel(-30, {})]));
""")
        self.assertEqual(result[0], 0)
        self.assertEqual(result[1], 1)
        self.assertAlmostEqual(result[2], 0.5, places=3)


if __name__ == "__main__":
    unittest.main()
