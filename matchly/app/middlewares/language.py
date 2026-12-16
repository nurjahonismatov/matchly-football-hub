from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.database.repositories.users import UserRepository


class LanguageMiddleware(BaseMiddleware):
    def __init__(self, session_factory, default_language: str, default_timezone: str) -> None:
        self.session_factory = session_factory
        self.default_language = default_language
        self.default_timezone = default_timezone

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        telegram_user = data.get("event_from_user")
        if telegram_user is None:
            return await handler(event, data)
        async with self.session_factory() as session:
            user, created = await UserRepository(session).get_or_create(
                telegram_user.id,
                telegram_user.username,
                telegram_user.first_name,
                self.default_language,
                self.default_timezone,
            )
        if user.is_blocked:
            if isinstance(event, (Message, CallbackQuery)):
                text = "Your access to Matchly has been restricted. Contact the administrator."
                if isinstance(event, Message):
                    await event.answer(text)
                else:
                    await event.answer(text, show_alert=True)
            return None
        data["user"] = user
        data["is_new_user"] = created
        data["language"] = user.language_code
        data["timezone_name"] = user.timezone
        return await handler(event, data)
