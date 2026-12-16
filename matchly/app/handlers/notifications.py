from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.repositories.notifications import NotificationRepository
from app.handlers.helpers import render
from app.utils.localization import translate

router = Router(name="notifications")


def on_off(value: bool, language: str) -> str:
    return translate(language, "notifications.on" if value else "notifications.off")


def notification_keyboard(language: str, settings, preferences) -> InlineKeyboardMarkup:
    def toggle(label: str, key: str, value: bool) -> list[InlineKeyboardButton]:
        return [InlineKeyboardButton(text=f"{label}: {'✓' if value else '×'}", callback_data=f"notifications:toggle:{key}")]
    return InlineKeyboardMarkup(inline_keyboard=[
        toggle(translate(language, "notifications.toggle_all"), "all", settings.notifications_enabled),
        toggle(translate(language, "notifications.toggle_favorites"), "favorites", settings.favorite_notifications),
        [InlineKeyboardButton(text=translate(language, "notifications.reminder_option", minutes=minutes) + (" ✓" if minutes in (preferences.reminders or []) else ""), callback_data=f"notifications:reminder:{minutes}") for minutes in (15, 30, 60)],
        toggle(translate(language, "notifications.goals"), "goals", preferences.goals),
        toggle(translate(language, "notifications.halftime"), "halftime", preferences.halftime),
        toggle(translate(language, "notifications.fulltime"), "fulltime", preferences.fulltime),
        toggle(translate(language, "notifications.final_score"), "final_score", preferences.final_score),
        toggle(translate(language, "notifications.match_start"), "match_start", preferences.match_start),
        toggle(translate(language, "notifications.lineup"), "lineup", preferences.lineup),
        [InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:main")],
    ])


async def notification_view(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        repository = NotificationRepository(session)
        settings = await repository.settings(callback.from_user.id)
        preferences = await repository.preferences(callback.from_user.id)
        reminders = ", ".join(f"{value} min" for value in preferences.reminders or []) or "—"
        text = translate(language, "notifications.title", enabled=on_off(settings.notifications_enabled, language), favorites=on_off(settings.favorite_notifications, language), reminders=reminders, goals=on_off(preferences.goals, language), halftime=on_off(preferences.halftime, language), fulltime=on_off(preferences.fulltime, language), final_score=on_off(preferences.final_score, language), start=on_off(preferences.match_start, language), lineup=on_off(preferences.lineup, language))
        keyboard = notification_keyboard(language, settings, preferences)
    await render(callback, text, keyboard)


@router.callback_query(F.data == "menu:notifications")
async def notifications_home(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    await callback.answer()
    await notification_view(callback, session_factory, language)


@router.callback_query(F.data.startswith("notifications:toggle:"))
async def toggle_notification(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    key = (callback.data or "").rsplit(":", 1)[-1]
    async with session_factory() as session:
        repository = NotificationRepository(session)
        if key in {"all", "favorites"}:
            settings = await repository.settings(callback.from_user.id)
            attribute = "notifications_enabled" if key == "all" else "favorite_notifications"
            setattr(settings, attribute, not getattr(settings, attribute))
        else:
            preferences = await repository.preferences(callback.from_user.id)
            if key not in {"goals", "halftime", "fulltime", "final_score", "match_start", "lineup"}:
                await callback.answer(translate(language, "common.invalid"), show_alert=True)
                return
            setattr(preferences, key, not getattr(preferences, key))
        await session.commit()
    await callback.answer(translate(language, "notifications.saved"))
    await notification_view(callback, session_factory, language)


@router.callback_query(F.data.startswith("notifications:reminder:"))
async def toggle_reminder(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    raw = (callback.data or "").rsplit(":", 1)[-1]
    minutes = int(raw) if raw.isdigit() else 0
    if minutes not in {15, 30, 60}:
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    async with session_factory() as session:
        preferences = await NotificationRepository(session).preferences(callback.from_user.id)
        reminders = set(preferences.reminders or [])
        reminders.symmetric_difference_update({minutes})
        preferences.reminders = sorted(reminders)
        await session.commit()
    await callback.answer(translate(language, "notifications.saved"))
    await notification_view(callback, session_factory, language)
