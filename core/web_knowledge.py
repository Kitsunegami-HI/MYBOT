import requests
import time
import threading
from .knowledge import KnowledgeBase


class WebKnowledgeCrawler:
    def __init__(self, kb: KnowledgeBase, sources: list, interval: int = 3600):
        self.kb = kb
        self.sources = sources
        self.interval = interval
        self.running = False

    def start(self):
        self.running = True
        thread = threading.Thread(target=self._run, daemon=True)
        thread.start()

    def _run(self):
        while self.running:
            for url in self.sources:
                try:
                    resp = requests.get(url.strip(), timeout=10)
                    text = resp.text[:2000]
                    title = url.split("/")[-1] or url
                    self.kb.add(title, text, ["网页", "自动抓取"])
                except:
                    pass
            time.sleep(self.interval)