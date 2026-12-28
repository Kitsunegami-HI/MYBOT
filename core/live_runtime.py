"""Session-local admission control for live speech. No transcripts in diagnostics."""
from collections import Counter
from dataclasses import dataclass
import math
import time


@dataclass
class QueuedComment:
    viewer: dict
    uid: str
    expires: float
    question: bool


class LiveRuntime:
    CAPACITY = 6
    TTL = 20
    FAILURE_LIMIT = 3
    COOLDOWN = 60
    DEFAULT_CALLS = 60

    def __init__(self, config, clock=time.monotonic):
        self.clock = clock
        limit = config.get("max_ai_calls")
        self.limit = limit if type(limit) is int and 1 <= limit <= 3000 else self.DEFAULT_CALLS
        self.calls = Counter()
        self.outcomes = Counter()
        self.queue = []
        self.failures = 0
        self.retry_at = 0
        self.next_reply = 0
        self.idle_turns = 0

    @property
    def remaining(self):
        return self.limit - sum(self.calls.values())

    @property
    def blocked(self):
        return self.remaining <= 0 or self.clock() < self.retry_at

    def reserve(self, kind):
        # Reserve before the first await. A cancelled/failed call can still cost money.
        if self.blocked:
            return False
        self.calls[kind] += 1
        return True

    def finish(self, outcome, viewer=None):
        if viewer is not None:
            viewer["state"] = outcome
        self.outcomes[outcome] += 1
        if outcome == "failed":
            self.failures += 1
            if self.failures >= self.FAILURE_LIMIT:
                self.retry_at = self.clock() + self.COOLDOWN
                self.clear("paused")
        elif outcome in ("answered", "hosted", "wait", "ignored"):
            self.failures = 0
            self.retry_at = 0

    def clear(self, reason="cancelled"):
        for entry in self.queue:
            self.finish(reason, entry.viewer)
        self.queue.clear()

    def expire(self):
        now = self.clock()
        for entry in self.queue[:]:
            if entry.expires <= now:
                self.queue.remove(entry)
                self.finish("expired", entry.viewer)

    def enqueue(self, viewer, uid):
        self.expire()
        text = viewer["content"]
        question = any(word in text for word in ("?", "？", "为什么", "怎么", "哪", "能不能", "什么", "吗"))
        # Keep a single waiting slot per viewer. Questions may displace ordinary comments.
        previous = next((item for item in self.queue if item.uid == uid), None)
        if previous and (previous.question or not question):
            self.finish("busy", viewer)
            return
        if not previous and len(self.queue) >= self.CAPACITY:
            previous = next((item for item in self.queue if not item.question), None)
            if not question or not previous:
                self.finish("busy", viewer)
                return
        if previous:
            self.queue.remove(previous)
            self.finish("busy", previous.viewer)
        viewer["state"] = "queued"
        self.queue.append(QueuedComment(viewer, uid, self.clock() + self.TTL, question))
        self.queue.sort(key=lambda item: not item.question)

    def snapshot(self):
        return {
            "limit": self.limit, "used": self.limit - self.remaining, "calls": dict(self.calls),
            "queued": len(self.queue), "capacity": self.CAPACITY, "outcomes": dict(self.outcomes),
            "cooldown": max(0, math.ceil(self.retry_at - self.clock())),
        }
