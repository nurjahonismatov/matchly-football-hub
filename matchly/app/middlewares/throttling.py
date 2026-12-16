import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject


class ThrottlingMiddleware(BaseMiddleware):
    """Small per-user guard against accidental callback and command floods."""

    def __init__(self, interval: float = 0.35) -> None:
        self.interval = interval
        self._last_seen: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)
        now = time.monotonic()
        previous = self._last_seen.get(user.id, 0)
        self._last_seen[user.id] = now
        if now - previous < self.interval:
            if isinstance(event, CallbackQuery):
                await event.answer("Please wait a moment.")
            return None
        if len(self._last_seen) > 10_000:
            self._last_seen = {key: value for key, value in self._last_seen.items() if now - value < 60}
        return await handler(event, data)
