"""真实联网检查，默认跳过。CI 里单独跑，结果只作参考。"""
import os
import unittest

from core import tools, web_tools


@unittest.skipUnless(os.environ.get("MYBOT_LIVE_WEB") == "1", "需要 MYBOT_LIVE_WEB=1")
class LiveWebTests(unittest.TestCase):
    def check(self, output):
        print("\n" + output[:500])
        self.assertFalse(tools.is_failure(output))

    def test_free_search(self):
        output = web_tools.web_search("Python 编程语言 官网")
        self.check(output)
        self.assertIn("http", output)

    def test_read_webpage(self):
        output = web_tools.read_webpage("https://www.python.org/about/")
        self.check(output)
        self.assertIn("Python", output)

    def test_weather(self):
        for city in ("北京市", "苏州"):
            self.check(tools.get_weather(city))


if __name__ == "__main__":
    unittest.main()
