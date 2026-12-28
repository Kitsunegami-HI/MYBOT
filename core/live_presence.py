"""Short-lived attention and affect for a single broadcast. No media or identity storage."""
from typing import Literal, get_args
import math
import time
import uuid

MediaSignal = Literal["idle", "window", "audio_playing", "audio_paused", "audio_ended",
                      "video_playing", "video_paused", "video_ended"]


class LivePresence:
    # Only these hints can be included in an already requested model turn.
    TONE = {
        "relaxed": "语气松弛，允许留白",
        "warm": "还带着一点笑意，自然地接话",
        "shy": "有点不好意思，轻轻地回应，别反复说害羞",
        "bright": "兴致不错，语气轻快，别过度热情",
        "gentle": "放慢语速，先倾听和关心，避免调侃",
        "curious": "带一点好奇，留意对方真正想问的事",
    }
    MEDIA_TTL = 30

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.session = uuid.uuid4().hex
        self.revision = 0
        self.media = "idle"
        self.expires = 0
        self.last = clock()
        self.attention = "camera"
        self.until = self.partner_until = self.read_until = 0
        self.reset_mood()

    def reset_mood(self, energy=.36):
        self.warmth = self.care = self.shy = self.interest = 0.
        self.last = self.clock()
        self.baseline = self.energy = energy
        self.last_reaction = -math.inf
        self.last_kind = ""

    @property
    def playing(self):
        return self.media in ("audio_playing", "video_playing")

    def scene(self, value, revision):
        if value not in get_args(MediaSignal):
            raise ValueError("不支持的媒体状态")
        if revision <= self.revision:
            return False
        self.revision = revision
        now = self.clock()
        self.expires = now + self.MEDIA_TTL
        if value == self.media:
            return False
        self.media = value
        self.until = self.read_until = 0
        if value.endswith("_ended"):
            self.attention, self.until = "camera", now + 3
        return True

    def expire(self):
        if self.media != "idle" and self.clock() >= self.expires:
            self.media = "idle"
            return True
        return False

    def _ease(self):
        now = self.clock()
        dt = max(0., now - self.last)
        self.last = now
        # Surprise fades quickly, kindness lingers. No frame-count dependence.
        self.interest *= math.exp(-dt / 12)
        self.shy *= math.exp(-dt / 18)
        self.warmth *= math.exp(-dt / 55)
        self.care *= math.exp(-dt / 42)
        self.energy = self.baseline + (self.energy - self.baseline) * math.exp(-dt / 35)
        return now

    def glance(self, target, duration):
        if target == "partner":
            self.partner_until = self.clock() + duration
        else:
            self.attention, self.until = target, self.clock() + duration

    def address(self, duration, lead):
        """An immediate local reply looks at the comment before facing the audience."""
        now = self.clock()
        self.read_until = now + lead
        self.attention, self.until = "camera", self.read_until + duration

    def reset_attention(self):
        self.partner_until = self.until = self.read_until = 0

    def react(self, action, mood=None):
        now = self._ease()
        # Repeated comments during a burst must not amplify a gesture indefinitely.
        if mood in ("sad", "angry") or action == "care":
            kind = "care"
        elif action == "shy":
            kind = "shy"
        elif mood == "happy" or action in ("wave", "laugh"):
            kind = "laugh" if action == "laugh" else "warm"
        elif action in ("think", "surprise") or mood == "surprised":
            kind = "curious"
        else:
            return
        if self.last_kind == kind and now - self.last_reaction < 2:
            return
        self.last_kind, self.last_reaction = kind, now
        if kind == "care":
            self.care = .9
            self.shy = self.warmth = self.interest = 0.
            self.energy = .21
        elif kind == "curious":
            self.care *= .32
            self.shy *= .35
            self.interest = .8
            self.energy += .15
        else:
            self.care *= .3
            self.interest *= .32
            if kind == "laugh":
                self.shy *= .35
            self.warmth = min(1., self.warmth + (.68 if kind == "laugh" else .41))
            self.energy += {"shy": .05, "warm": .13, "laugh": .4}[kind]
            if kind == "shy":
                self.shy = .82
        self.energy = min(.92, self.energy)

    def snapshot(self, control):
        now = self._ease()
        if control == "manual" or self.partner_until > now:
            focus = "partner"
        elif self.read_until > now:
            focus = "chat"
        elif self.until > now:
            focus = self.attention
        elif self.media in ("window", "video_playing"):
            focus = "screen"
        elif self.media == "audio_playing":
            focus = "music"
        else:
            focus = "camera"
        mood = ("gentle" if self.care > .35 else "shy" if self.shy > .34 else
                "curious" if self.interest > .36 else "bright" if self.energy > .58 else
                "warm" if self.warmth > .18 else "relaxed")
        return dict(focus=focus, mood=mood, energy=round(self.energy, 2),
                    warmth=round(self.warmth, 2), care=round(self.care, 2), shy=round(self.shy, 2),
                    interest=round(self.interest, 2))

    def tone(self, control):
        return self.TONE[self.snapshot(control)["mood"]]
