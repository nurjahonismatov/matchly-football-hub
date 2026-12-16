import asyncio
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.models import Broadcast, BroadcastDelivery


class BroadcastService:
    def __init__(self, bot: Bot, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.bot = bot
        self.session_factory = session_factory

    async def deliver(self, broadcast_id: int) -> None:
        async with self.session_factory() as session:
            broadcast = await session.get(Broadcast, broadcast_id)
            if broadcast is None:
                return
            broadcast.status = "sending"
            await session.commit()
            deliveries = list((await session.scalars(select(BroadcastDelivery).where(BroadcastDelivery.broadcast_id == broadcast_id, BroadcastDelivery.status == "pending"))).all())
            user_ids = [delivery.user_id for delivery in deliveries]
        keyboard = None
        if broadcast.button_text and broadcast.button_url:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=broadcast.button_text, url=broadcast.button_url)]])
        for user_id in user_ids:
            status = "sent"
            error = None
            async def send() -> None:
                if broadcast.image_url:
                    await self.bot.send_photo(user_id, broadcast.image_url, caption=broadcast.text, reply_markup=keyboard, parse_mode="HTML")
                else:
                    await self.bot.send_message(user_id, broadcast.text, reply_markup=keyboard, parse_mode="HTML")
            try:
                await send()
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after)
                try:
                    await send()
                except Exception as retry_exc:
                    status, error = "failed", str(retry_exc)[:1000]
            except TelegramForbiddenError:
                status, error = "failed", "User blocked the bot"
            except Exception as exc:
                status, error = "failed", str(exc)[:1000]
            async with self.session_factory() as session:
                current = await session.get(Broadcast, broadcast_id)
                delivery = await session.scalar(select(BroadcastDelivery).where(BroadcastDelivery.broadcast_id == broadcast_id, BroadcastDelivery.user_id == user_id))
                if delivery is None:
                    continue
                delivery.status = status
                delivery.error_message = error
                if current:
                    if status == "sent":
                        current.sent += 1
                    else:
                        current.failed += 1
                await session.commit()
            await asyncio.sleep(1 / 25)
        async with self.session_factory() as session:
            current = await session.get(Broadcast, broadcast_id)
            if current:
                current.status = "completed"
                current.completed_at = datetime.now(timezone.utc)
                await session.commit()
