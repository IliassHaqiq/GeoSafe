"""Diffusion des mesures vers les navigateurs connectés.

Le consommateur Kafka appelle publish() depuis son thread.
Chaque WebSocket a sa propre file, déposée sur la boucle asyncio.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any


class LiveHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[asyncio.Queue] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish(self, event: dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or not loop.is_running():
            return
        with self._lock:
            subscribers = list(self._subscribers)
        for queue in subscribers:
            loop.call_soon_threadsafe(self._offer, queue, event)

    @staticmethod
    def _offer(queue: asyncio.Queue, event: dict[str, Any]) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass

    def attach(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        with self._lock:
            self._subscribers.add(queue)
        return queue

    def detach(self, queue: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers.discard(queue)


hub = LiveHub()
