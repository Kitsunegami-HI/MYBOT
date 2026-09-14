import asyncio
from abc import ABC, abstractmethod
from typing import Callable, Coroutine, Any
from .event import BaseEvent

EventCallback = Callable[[BaseEvent], Coroutine[Any, Any, None]]


class Adapter(ABC):
    def __init__(self, platform_name: str):
        self.platform_name = platform_name
        self._event_callbacks: list[EventCallback] = []

    def register_event_handler(self, callback: EventCallback):
        self._event_callbacks.append(callback)

    async def _emit_event(self, event: BaseEvent):
        for callback in self._event_callbacks:
            if event.is_cancelled():
                break
            await callback(event)

    @abstractmethod
    async def start(self):
        ...

    @abstractmethod
    async def send_message(self, target: str, message: str):
        ...

    @abstractmethod
    async def stop(self):
        ...