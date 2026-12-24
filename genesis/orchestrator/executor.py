"""Bounded in-process build admission.

This protects a single API replica from unlimited concurrent LLM pipelines.
Production still needs a durable queue for cross-replica execution; the
diagnostics explicitly report this executor as process-local.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from genesis.config import settings


class BuildCapacityError(RuntimeError):
    """Raised when the bounded build queue is full."""


class BuildExecutor:
    def __init__(self, concurrency: int, capacity: int) -> None:
        self.concurrency = concurrency
        self.capacity = capacity
        self._semaphore: asyncio.Semaphore | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._tasks: set[asyncio.Task[Any]] = set()

    def _get_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        if self._semaphore is None or self._loop is not loop:
            self._loop = loop
            self._semaphore = asyncio.Semaphore(self.concurrency)
            self._tasks = set()
        return self._semaphore

    def submit(self, factory: Callable[[], Awaitable[None]]) -> None:
        """Submit a coroutine factory or reject it before work starts."""
        self._get_semaphore()
        if len(self._tasks) >= self.capacity:
            raise BuildCapacityError(
                f"Build queue is full ({self.capacity} active or queued builds)."
            )
        task = asyncio.create_task(self._run(factory))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _run(self, factory: Callable[[], Awaitable[None]]) -> None:
        semaphore = self._get_semaphore()
        async with semaphore:
            await factory()

    def snapshot(self) -> dict[str, int | str]:
        active = sum(1 for task in self._tasks if not task.done())
        return {
            "mode": "process_local",
            "active_or_queued": active,
            "capacity": self.capacity,
            "max_concurrent": self.concurrency,
        }


build_executor = BuildExecutor(
    concurrency=settings.max_concurrent_builds,
    capacity=settings.max_queued_builds,
)
