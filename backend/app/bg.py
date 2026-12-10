"""Fon vazifalari: javobni kutib turmasdan Telegram xabarlarini yuborish."""

import asyncio
import logging
from collections.abc import Coroutine

log = logging.getLogger("bg")
_tasks: set[asyncio.Task] = set()


async def _wrap(coro: Coroutine) -> None:
    try:
        await coro
    except Exception:
        log.exception("Fon vazifasida xato")


def spawn(coro: Coroutine) -> None:
    task = asyncio.create_task(_wrap(coro))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def drain() -> None:
    """Testlarda: barcha fon vazifalari tugashini kutish."""
    while _tasks:
        await asyncio.gather(*list(_tasks))
